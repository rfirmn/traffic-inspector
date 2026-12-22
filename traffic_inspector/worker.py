"""Run camera processing independently of the HTTP service."""

from datetime import datetime, timezone
import fcntl
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import signal
from tempfile import NamedTemporaryFile
import threading
import time

from .settings import Settings
from .store import Store, now
from .vision import ModelError, Pipeline, find_model

LOGGER = logging.getLogger(__name__)
FRESHNESS_SECONDS = 8


def default_status():
    return {
        "source_id": None, "source_name": None, "source_type": None,
        "source": "disconnected", "pipeline": "idle", "session_id": None,
        "frame_at": None, "updated_at": None, "model": None,
        "calibration": "missing", "timestamp": "unavailable", "speed_available": False,
        "database": "ok", "source_error": None, "error": None, "database_error": None,
        "worker_online": False, "analysis_fps": None, "source_fps": None,
        "detection_area": None, "model_input": None,
    }


def age(value):
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(value)).total_seconds()
    except (TypeError, ValueError):
        return float("inf")


def atomic_write(path, content):
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}-", delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(content)
            output.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


class Runtime:
    """Web-side view and control of the independent worker."""

    def __init__(self, settings, store=None):
        self.settings = settings
        self.store = store if store is not None else Store(settings.database_path)
        self.directory = Path(settings.runtime_dir)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o750)
        self.status_file = self.directory / "status.json"
        self.annotated_file = self.directory / "annotated.jpg"
        self.clean_file = self.directory / "preview.jpg"

    def control(self):
        with self.store.connect() as db:
            row = dict(db.execute("SELECT source_id,generation,geometry FROM worker_control WHERE id=1").fetchone())
        row["geometry"] = json.loads(row["geometry"]) if row["geometry"] else None
        return row

    def sources(self):
        desired = self.control()
        status = self.status()
        entries = []
        for source in self.settings.sources().values():
            config = self.settings.pipeline_config(source, desired["geometry"] if source.live else None)
            entries.append({"id": source.id, "name": source.name, "kind": source.kind,
                            "demo": source.demo, "enabled": True, "roi": config["roi"],
                            "counting_line": config["counting_line"], "direction": config["direction"]})
        return {"sources": entries, "active_source_id": status["source_id"],
                "desired_source_id": desired["source_id"], "worker_online": status["worker_online"]}

    def status(self):
        status = default_status()
        try:
            status.update(json.loads(self.status_file.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return status
        if age(status["updated_at"]) > FRESHNESS_SECONDS:
            return {**status, "worker_online": False, "source": "disconnected",
                    "pipeline": "offline", "timestamp": "unavailable", "speed_available": False,
                    "analysis_fps": None, "source_fps": None}
        if status["source"] == "connected" and age(status["frame_at"]) > FRESHNESS_SECONDS:
            status.update(source="disconnected", pipeline="reconnecting", timestamp="unavailable",
                          speed_available=False, analysis_fps=None, source_fps=None)
        return status

    def frame(self, annotations=True):
        status = self.status()
        if not status["worker_online"] or (status["source"] != "connected" and status["pipeline"] != "ended"):
            return None
        path = self.annotated_file if annotations else self.clean_file
        try:
            with path.open("rb") as handle:
                token = os.fstat(handle.fileno()).st_mtime_ns
                return token, handle.read()
        except OSError:
            return None

    def request_source(self, source_id):
        if source_id != "none" and source_id not in self.settings.sources():
            return False
        status = self.status()
        with self.store.connect() as db:
            db.execute("""UPDATE worker_control SET source_id=?,generation=generation+1 WHERE id=1
                          AND (source_id!=? OR ?)""",
                       (source_id, source_id, status["pipeline"] in ("ended", "error", "offline")))
        return True

    def request_replay(self):
        status = self.status()
        if (not status["worker_online"] or status["source_id"] != "demo"
                or status["pipeline"] not in ("ended", "error")):
            return False
        with self.store.connect() as db:
            changed = db.execute("""UPDATE worker_control SET generation=generation+1 WHERE id=1
                                    AND source_id='demo' AND generation=?""",
                                 (status.get("generation", -1),)).rowcount
        return bool(changed)

    def save_geometry(self, source_id, roi, counting_line, direction):
        source = self.settings.sources().get(source_id)
        if source is None or not source.live:
            return False
        geometry = {"roi": roi, "counting_line": counting_line, "direction": direction}
        self.settings.pipeline_config(source, geometry)
        # A polygon with zero area cannot contain crossings.
        signed_area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(roi, roi[1:] + roi[:1]))
        if abs(signed_area) < 1e-6:
            raise ValueError("Area pengamatan harus mencakup bidang yang valid.")
        with self.store.connect() as db:
            db.execute("""UPDATE worker_control SET geometry=?,
                          generation=generation+CASE WHEN source_id=? THEN 1 ELSE 0 END WHERE id=1""",
                       (json.dumps(geometry, separators=(",", ":")), source_id))
        return True


class Worker:
    def __init__(self, settings):
        if not 0 < settings.preview_fps <= 30 or not 160 <= settings.preview_width <= 1920:
            raise ValueError("Pratinjau membutuhkan FPS antara 0 dan 30 dan lebar antara 160 dan 1920.")
        self.settings = settings
        self.store = Store(settings.database_path)
        self.runtime = Runtime(settings, self.store)
        self._stop = threading.Event()
        self._thread = None
        self._lock = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return False
        lock = (self.runtime.directory / "worker.lock").open("a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            return False
        self._lock = lock
        try:
            self.store.recover_sessions()
            if "camera" in self.settings.sources():
                with self.store.connect() as db:
                    db.execute("""UPDATE worker_control SET source_id='camera',generation=1
                                  WHERE id=1 AND source_id='none' AND generation=0""")
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="traffic-worker", daemon=True)
            self._thread.start()
        except BaseException:
            lock.close()
            self._lock = None
            raise
        return True

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=15)

    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def _clear_frames(self):
        self.runtime.annotated_file.unlink(missing_ok=True)
        self.runtime.clean_file.unlink(missing_ok=True)

    def _publish(self, status):
        message = {**status, "updated_at": now()}
        atomic_write(self.runtime.status_file, json.dumps(message).encode())

    def _run(self):
        generation = -1
        pipeline = None
        active = default_status()
        preview_version = None
        heartbeat = 0.0
        try:
            while not self._stop.is_set():
                control = self.runtime.control()
                if control["generation"] != generation:
                    if pipeline is not None and not pipeline.stop():
                        self._publish({**active, "worker_online": True, "source": "disconnected",
                                       "pipeline": "reconnecting", "error": "Menunggu sumber sebelumnya berhenti."})
                        continue
                    pipeline = None
                    self._clear_frames()
                    preview_version = None
                    generation = control["generation"]
                    active = {**default_status(), "worker_online": True, "generation": generation}
                    active["desired_source_id"] = control["source_id"]
                    heartbeat = 0.0
                    if control["source_id"] != "none":
                        try:
                            source = self.settings.sources()[control["source_id"]]
                            active.update(source_id=source.id, source_name=source.name, source_type=source.kind)
                            config = self.settings.pipeline_config(source, control["geometry"] if source.live else None)
                            config["model"] = str(find_model(config["model"]))
                            tracked_config = {key: config[key] for key in (
                                "model", "confidence", "image_size", "roi", "counting_line", "direction",
                                "start_line", "finish_line", "calibration")}
                            if tracked_config["calibration"]:
                                tracked_config["calibration"] = {key: value for key, value in
                                    tracked_config["calibration"].items() if key != "source"}
                            version = sha256(json.dumps(tracked_config, sort_keys=True).encode()).hexdigest()[:12]
                            pipeline = Pipeline(self.store, config, source, version,
                                                self.settings.preview_fps, self.settings.preview_width)
                            pipeline.start()
                        except ModelError as error:
                            active.update(pipeline="error", model="error", error=str(error))
                        except (KeyError, TypeError, ValueError, OSError):
                            active.update(pipeline="error", error="Konfigurasi sumber tidak dapat digunakan.")
                status = {**active, **(pipeline.status() if pipeline is not None else {})}
                preview = pipeline.latest_preview if pipeline is not None else None
                if preview is not preview_version:
                    if preview is None:
                        self._clear_frames()
                    else:
                        annotated, plain = preview
                        atomic_write(self.runtime.annotated_file, annotated)
                        if plain is not None:
                            atomic_write(self.runtime.clean_file, plain)
                    preview_version = preview
                if time.monotonic() >= heartbeat:
                    self._publish(status)
                    heartbeat = time.monotonic() + 0.5
                self._stop.wait(0.1)
        except Exception:
            LOGGER.exception("Layanan pemantauan berhenti.")
            self._publish({**active, "pipeline": "offline", "error": "Layanan pemantauan berhenti."})
        finally:
            stopped = pipeline is None or pipeline.stop()
            try:
                self._clear_frames()
                self._publish({**default_status(), "pipeline": "offline"})
            finally:
                if stopped and self._lock is not None:
                    self._lock.close()
                    self._lock = None


def main():
    logging.basicConfig(level=logging.INFO)
    worker = Worker(Settings.from_env())
    stopping = threading.Event()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signal_number, lambda *_: stopping.set())
    if not worker.start():
        raise SystemExit("Layanan pemantauan sudah berjalan pada direktori runtime ini.")
    try:
        while worker.alive() and not stopping.wait(1):
            pass
        if not stopping.is_set():
            raise SystemExit("Layanan pemantauan berhenti tak terduga.")
    finally:
        worker.stop()


if __name__ == "__main__":
    main()
