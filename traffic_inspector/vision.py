"""Single-source video analysis pipeline."""
import json
import math
import os
import queue
import threading
import time
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_SOURCE = "data/traffic-highway.mp4"
DEFAULT_CONFIG = {
    "source": DEFAULT_SOURCE,
    "model": "yolo26n.pt",
    "confidence": 0.25,
    "image_size": 640,
    "frame_step": 1,
    "roi": [[0.35, 0.14], [0.495, 0.14], [0.495, 0.98], [0, 0.98], [0, 0.50]],
    "start_line": [[0.185, 0.3115], [0.4435, 0.328]],
    "counting_line": [[0.185, 0.3115], [0.4435, 0.328]],
    "finish_line": [[0.145, 0.373], [0.422, 0.395]],
    "direction": 1,
    "calibration": None,
}
LABELS = {2: "Mobil", 3: "Motor", 5: "Bus", 7: "Truk"}
# avfoundation defaults to 29.97 fps and yuv420p, which Mac cameras reject.
AVFOUNDATION_OPTIONS = {"framerate": "30", "video_size": "1280x720", "pixel_format": "nv12"}


def decode_frames(container):
    """Decode video frames, retrying when a live device has no frame ready yet."""
    while True:
        try:
            for packet in container.demux(video=0):
                yield from packet.decode()
            return
        except BlockingIOError:
            time.sleep(0.005)


def in_polygon(point, polygon):
    x, y = point
    inside = False
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        cross = (x - a[0]) * (b[1] - a[1]) - (y - a[1]) * (b[0] - a[0])
        if abs(cross) < 1e-9 and min(a[0], b[0]) <= x <= max(a[0], b[0]) and min(a[1], b[1]) <= y <= max(a[1], b[1]):
            return True
        if (a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]:
            inside = not inside
    return inside


def line_side(point, line):
    (x1, y1), (x2, y2) = line
    return (x2 - x1) * (point[1] - y1) - (y2 - y1) * (point[0] - x1)


def line_crossing(previous, current, line, direction):
    a, b = line
    before, after = line_side(previous, line), line_side(current, line)
    if not (before * direction < 0 <= after * direction):
        return None
    fraction = before / (before - after)
    point = (previous[0] + fraction * (current[0] - previous[0]),
             previous[1] + fraction * (current[1] - previous[1]))
    if not (min(a[0], b[0]) - 1e-9 <= point[0] <= max(a[0], b[0]) + 1e-9 and
            min(a[1], b[1]) - 1e-9 <= point[1] <= max(a[1], b[1]) + 1e-9):
        return None
    return fraction, point


def crossed(previous, current, line, direction):
    return line_crossing(previous, current, line, direction) is not None


def load_config():
    path = os.environ.get("TRAFFIC_CONFIG", "config.json")
    config = dict(DEFAULT_CONFIG)
    if Path(path).exists():
        with open(path, encoding="utf-8") as file:
            config.update(json.load(file))
    config["source"] = os.environ.get("TRAFFIC_SOURCE", config["source"])
    return validate_config(config)


def validate_config(config):
    if type(config["frame_step"]) is not int or config["frame_step"] < 1:
        raise ValueError("frame_step harus bilangan bulat positif")
    for name, minimum in (("roi", 3), ("start_line", 2), ("counting_line", 2), ("finish_line", 2)):
        points = config[name]
        if not isinstance(points, list) or not minimum <= len(points) <= 64 or (name != "roi" and len(points) != 2) or any(not isinstance(p, list) or len(p) != 2 or any(type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 1 for v in p) for p in points):
            raise ValueError(f"{name} harus berisi koordinat normalisasi [0, 1]")
    if any(config[name][0] == config[name][1] for name in ("start_line", "counting_line", "finish_line")) or config["direction"] not in (-1, 1):
        raise ValueError("Garis penghitung atau arah tidak valid")
    return config


def calibration_matrix(config):
    calibration = config.get("calibration")
    if not calibration:
        return None
    source = calibration.get("source")
    if source and config.get("source") != source:
        current = str(config.get("source", ""))
        if current.startswith(("http://", "https://", "rtsp://")) or Path(current).resolve() != Path(source).resolve():
            return None
    if calibration.get("quality", "measured") not in ("measured", "estimated"):
        raise ValueError("Jenis kalibrasi tidak valid")
    minimum = calibration.get("min_longitudinal_m", 8)
    if type(minimum) not in (int, float) or not math.isfinite(minimum) or minimum < 8:
        raise ValueError("Jarak longitudinal minimum harus minimal 8 meter")
    import cv2
    import numpy as np
    image = np.asarray(calibration.get("image_points", []), dtype=np.float32)
    ground = np.asarray(calibration.get("ground_points_m", []), dtype=np.float32)
    if image.shape != (4, 2) or ground.shape != (4, 2) or not np.isfinite(image).all() or not np.isfinite(ground).all() or (image < 0).any() or (image > 1).any():
        raise ValueError("Kalibrasi membutuhkan empat pasangan titik valid")
    if not cv2.isContourConvex(image) or not cv2.isContourConvex(ground) or abs(cv2.contourArea(image)) < 1e-7 or abs(cv2.contourArea(ground)) < 1e-7:
        raise ValueError("Titik kalibrasi harus membentuk bidang")
    area = np.asarray(calibration.get("area", calibration["image_points"]), dtype=np.float32)
    if area.shape != (4, 2) or not np.isfinite(area).all() or (area < 0).any() or (area > 1).any() or not cv2.isContourConvex(area):
        raise ValueError("Area kecepatan harus berupa empat titik bidang yang valid")
    if calibration.get("quality", "measured") != "estimated" and any(not in_polygon(tuple(p), calibration["image_points"]) for p in area):
        raise ValueError("Area kalibrasi terukur tidak boleh melewati bidang yang diukur")
    matrix = cv2.getPerspectiveTransform(image, ground)
    if not np.isfinite(matrix).all() or abs(np.linalg.det(matrix)) < 1e-12:
        raise ValueError("Transformasi kalibrasi tidak valid")
    denominators = area @ matrix[2, :2] + matrix[2, 2]
    if (abs(denominators) < 1e-6).any() or denominators.min() * denominators.max() <= 0:
        raise ValueError("Area kecepatan melewati horizon transformasi")
    return matrix


def world_point(point, matrix):
    import numpy as np
    mapped = matrix @ np.array([point[0], point[1], 1.0])
    if abs(mapped[2]) < 1e-9:
        return None
    result = mapped[:2] / mapped[2]
    return tuple(result) if np.isfinite(result).all() else None


def speed_between_crossings(start, finish, min_longitudinal_m=0):
    elapsed = finish[0] - start[0]
    if not math.isfinite(elapsed) or elapsed <= 0 or abs(finish[1][1] - start[1][1]) < min_longitudinal_m:
        return None
    return math.dist(start[1], finish[1]) / elapsed * 3.6


class Pipeline:
    def __init__(self, store, config=None, source=None, config_version=None, preview_fps=6, preview_width=960):
        self.store = store
        self.config = config
        self.source = source
        self.config_version = config_version
        self.preview_period = 1 / preview_fps
        self.preview_width = preview_width
        self.latest_frame = None
        self.latest_preview = None
        self._stop = threading.Event()
        self._thread = None
        self._start_lock = threading.Lock()
        self._status = {"source": "disconnected", "pipeline": "starting", "model": "loading", "calibration": "missing", "timestamp": "unavailable", "speed_available": False, "database": "ok", "frame_at": None, "session_id": None}

    def status(self):
        return dict(self._status)

    def start(self, replay=False):
        with self._start_lock:
            if replay:
                if self._status["pipeline"] != "ended":
                    return False
                if self._thread:
                    self._thread.join(timeout=1)
            if self._thread and self._thread.is_alive():
                return False
            self._stop.clear()
            self._status.update(pipeline="starting", source="disconnected")
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
            return True

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=12)
        return not self._thread or not self._thread.is_alive()

    def _run(self):
        try:
            import av
            import cv2
            from ultralytics import YOLO
            config = self.config if self.config is not None else load_config()
            matrix = calibration_matrix(config)
            quality = config.get("calibration", {}).get("quality", "measured") if matrix is not None else None
            area = config["calibration"].get("area", config["calibration"]["image_points"]) if matrix is not None else None
            self._status.update(calibration=("estimated" if quality == "estimated" else "active") if matrix is not None else "missing", model="loading")
            model = YOLO(config["model"])
            model_label = Path(config["model"]).name if self.source is not None else config["model"]
            self._status.update(model=model_label, pipeline="running")
        except Exception:
            self._status.update(pipeline="error", model="error", error="Model deteksi tidak dapat dimuat.")
            return
        source = str(config["source"])
        remote = self.source.live if self.source is not None else source.startswith(("http://", "https://", "rtsp://"))
        while not self._stop.is_set():
            session = None
            reader = None
            coverage = None
            container = None
            reader_failed = threading.Event()
            session_stop = threading.Event()
            frames = queue.Queue(maxsize=1)
            try:
                options = {"rtsp_transport": "tcp"} if source.startswith(("rtsp://", "rtsps://")) else None
                if config.get("input_format") == "avfoundation":
                    options = AVFOUNDATION_OPTIONS
                container = av.open(source, format=config.get("input_format"), timeout=(5, 5), options=options)
                if self.source is None:
                    session = self.store.start_session()
                else:
                    session = self.store.start_session(
                        "demo" if self.source.demo else "live", self.source.id, self.source.name, self.config_version)
                    coverage = CoverageWindow(self.store, session)
                self._status.update(source="disconnected", pipeline="running", timestamp="unavailable",
                                    speed_available=False, session_id=session, frame_at=None, source_error=None)
                self.latest_frame = None
                self.latest_preview = None
                # Persisted tracker state must not cross source sessions.
                predictor = getattr(model, "predictor", None)
                for tracker in getattr(predictor, "trackers", []):
                    tracker.reset()

                def read_frames(container=container):
                    try:
                        for frame_index, frame in enumerate(decode_frames(container)):
                            if session_stop.is_set() or self._stop.is_set():
                                break
                            # shortcut: skipped frames can lose tracks; use frame_step=1 when accuracy matters.
                            if not remote and frame_index % config["frame_step"]:
                                continue
                            item = (frame.to_ndarray(format="bgr24"), float(frame.pts * frame.time_base) if frame.pts is not None and frame.time_base is not None else None, datetime.now(timezone.utc))
                            if remote:
                                try:
                                    frames.put_nowait(item)
                                except queue.Full:
                                    try:
                                        frames.get_nowait()
                                    except queue.Empty:
                                        pass
                                    frames.put_nowait(item)
                            else:
                                while not session_stop.is_set() and not self._stop.is_set():
                                    try:
                                        frames.put(item, timeout=0.5)
                                        break
                                    except queue.Full:
                                        pass
                    except Exception:
                        reader_failed.set()
                        self._status["source_error"] = "Pembacaan sumber terhenti."
                    finally:
                        container.close()
                        session_stop.set()

                reader = threading.Thread(target=read_frames, daemon=True)
                reader.start()
                tracks = {}
                counted = set()
                last_seen = {}
                next_prune = time.monotonic() + 10
                last_timestamp = None
                playback_origin = None
                next_preview = 0
                while not self._stop.is_set() and (not session_stop.is_set() or not frames.empty()):
                    try:
                        frame, timestamp, captured_at = frames.get(timeout=0.5)
                    except queue.Empty:
                        continue
                    timestamp_valid = timestamp is not None and math.isfinite(timestamp) and (last_timestamp is None or 0 < timestamp - last_timestamp <= 2)
                    if not timestamp_valid:
                        for track in tracks.values():
                            track["start"] = None
                            track["previous_time"] = None
                    self._status["timestamp"] = "valid" if timestamp_valid else "invalid"
                    self._status["speed_available"] = bool(timestamp_valid and matrix is not None)
                    last_timestamp = timestamp if timestamp is not None and math.isfinite(timestamp) else None
                    if not remote and last_timestamp is not None:
                        if playback_origin is None or not timestamp_valid:
                            playback_origin = (timestamp, time.monotonic())
                        delay = timestamp - playback_origin[0] - (time.monotonic() - playback_origin[1])
                        if delay > 0 and self._stop.wait(delay):
                            break
                    try:
                        results = model.track(frame, persist=True, tracker="bytetrack.yaml", classes=list(LABELS), conf=config["confidence"], imgsz=config["image_size"], verbose=False)
                    except Exception:
                        self._status.update(pipeline="error", error="Model gagal menganalisis frame.")
                        break
                    observed_at = captured_at if remote else datetime.now(timezone.utc)
                    observed_iso = observed_at.isoformat()
                    self._status.update(source="connected", frame_at=observed_iso)
                    if coverage is not None:
                        try:
                            coverage.observe(observed_at)
                        except Exception:
                            self._status.update(database="error", database_error="Cakupan tidak dapat disimpan.")
                    tick = time.monotonic()
                    if tick >= next_prune:
                        expired = [identifier for identifier, seen in last_seen.items() if tick - seen > 10]
                        for identifier in expired:
                            last_seen.pop(identifier)
                            tracks.pop(identifier, None)
                            counted.discard(identifier)
                        next_prune = tick + 10
                    preview_due = self.source is None or tick >= next_preview
                    h, w = frame.shape[:2]
                    points = lambda seq: [(int(x * w), int(y * h)) for x, y in seq]
                    plain_frame = None
                    if preview_due:
                        if self.source is not None:
                            plain_frame = encode_preview(cv2, frame, self.preview_width)
                        draw_guides(cv2, frame, config, points, matrix is not None)
                    boxes = results[0].boxes
                    if boxes is not None and boxes.id is not None:
                        for xyxy, identifier, cls in zip(boxes.xyxy.cpu().tolist(), boxes.id.cpu().tolist(), boxes.cls.cpu().tolist()):
                            track_id, cls = int(identifier), int(cls)
                            if cls not in LABELS:
                                continue
                            last_seen[track_id] = tick
                            x1, y1, x2, y2 = xyxy
                            point = ((x1 + x2) / (2 * w), y2 / h)
                            if not in_polygon(point, config["roi"]):
                                tracks.pop(track_id, None)
                                continue
                            track = tracks.setdefault(track_id, {"previous": None, "previous_time": None,
                                      "start": None, "speed": None, "finished": False, "labels": deque(maxlen=15), "speed_saved": False})
                            track["labels"].append(LABELS[cls])
                            label = Counter(track["labels"]).most_common(1)[0][0]
                            previous, previous_time = track["previous"], track["previous_time"]
                            if previous_time is not None and timestamp_valid and timestamp - previous_time > 2:
                                track["start"], previous, previous_time = None, None, None
                            inside_calibration = matrix is not None and in_polygon(point, area)
                            if not inside_calibration and track["speed"] is None:
                                track["start"] = None
                            if previous is not None and previous_time is not None and timestamp_valid and inside_calibration:
                                if track["start"] is not None and crossed(previous, point, config["start_line"], -config["direction"]):
                                    track["start"] = None
                                start_crossing = line_crossing(previous, point, config["start_line"], config["direction"])
                                if start_crossing and track["start"] is None and track["speed"] is None:
                                    fraction, crossing_point = start_crossing
                                    if in_polygon(crossing_point, area):
                                        world = world_point(crossing_point, matrix)
                                        if world is not None:
                                            track["start"] = (previous_time + fraction * (timestamp - previous_time), world)
                                            track["finished"] = False
                                finish_crossing = line_crossing(previous, point, config["finish_line"], config["direction"])
                                if finish_crossing and track["start"] is not None and track["speed"] is None:
                                    fraction, crossing_point = finish_crossing
                                    if in_polygon(crossing_point, area):
                                        world = world_point(crossing_point, matrix)
                                        if world is not None:
                                            finish = (previous_time + fraction * (timestamp - previous_time), world)
                                            track["speed"] = speed_between_crossings(track["start"], finish, config["calibration"].get("min_longitudinal_m", 8))
                                            track["finished"] = True
                                            track["start"] = None
                            speed = track["speed"]
                            speed_status = ("estimated" if quality == "estimated" else "valid") if speed is not None else ("missing" if matrix is None else "calculating" if track["start"] is not None else "unavailable")
                            if previous is not None and track_id not in counted and crossed(previous, point, config["counting_line"], config["direction"]):
                                try:
                                    if self.source is None:
                                        self.store.add_event(session, track_id, label, speed, speed_status)
                                    else:
                                        self.store.add_event(session, track_id, label, speed, speed_status,
                                            video_position_seconds=timestamp if timestamp_valid and not remote else None,
                                            timestamp=observed_iso)
                                    counted.add(track_id)
                                    track["speed_saved"] = speed is not None
                                    self._status["database"] = "ok"
                                except Exception:
                                    self._status.update(database="error", database_error="Hitungan kendaraan tidak dapat disimpan.")
                            if track_id in counted and speed is not None and not track["speed_saved"]:
                                try:
                                    self.store.update_event_speed(session, track_id, speed, speed_status)
                                    track["speed_saved"] = True
                                    self._status["database"] = "ok"
                                except Exception:
                                    self._status.update(database="error", database_error="Estimasi kecepatan tidak dapat disimpan.")
                            track["previous"] = point
                            track["previous_time"] = timestamp if timestamp_valid else None
                            if preview_due:
                                cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 220, 130), 2)
                                cv2.putText(frame, f"{label} #{track_id}", (int(x1), max(18, int(y1) - 7)),
                                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 180), 2, cv2.LINE_AA)
                                if speed is not None:
                                    speed_text = f"{'Est. ' if quality == 'estimated' else ''}{speed:.0f} km/jam"
                                    cv2.putText(frame, speed_text, (int(x1), min(h - 4, int(y2) + 16)),
                                                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 180), 1, cv2.LINE_AA)
                    if preview_due:
                        encoded = encode_preview(cv2, frame, self.preview_width)
                        if encoded is not None:
                            self.latest_frame = encoded
                            self.latest_preview = (encoded, plain_frame)
                        next_preview = tick + self.preview_period
            except Exception:
                reader_failed.set()
                self._status["source_error"] = "Sumber video tidak dapat dibuka."
            finally:
                session_stop.set()
                if reader:
                    reader.join(timeout=6)
                elif container is not None:
                    container.close()
                if session is not None:
                    try:
                        if coverage is None:
                            self.store.end_session(session)
                        else:
                            coverage.flush()
                            if self._stop.is_set():
                                reason = "stopped"
                            elif self._status["pipeline"] == "error" or reader_failed.is_set():
                                reason = "error"
                            else:
                                reason = "disconnected" if remote else "finished"
                            self.store.end_session(session, reason)
                    except Exception:
                        self._status.update(database="error", database_error="Sesi pemantauan tidak dapat ditutup.")
                self._status.update(source="disconnected", timestamp="unavailable", speed_available=False)
                if remote:
                    self.latest_frame = None
                    self.latest_preview = None
            if self._status["pipeline"] == "error":
                return
            if not remote and not self._stop.is_set():
                if reader_failed.is_set():
                    self._status.update(pipeline="error", error="Video tidak dapat diputar.")
                else:
                    self._status["pipeline"] = "ended"
                return
            if self._stop.is_set():
                break
            self._status["pipeline"] = "reconnecting"
            self._stop.wait(3)
        self._status["pipeline"] = "stopped"


class CoverageWindow:
    """Persist a run of observed frames, splitting it when the source stops advancing."""

    def __init__(self, store, session):
        self.store = store
        self.session = session
        self.start = self.end = self.saved = None
        self.coverage_id = None

    def observe(self, observed):
        if self.end is not None and not 0 <= (observed - self.end).total_seconds() <= 5:
            self.flush()
            self.start = self.end = self.saved = None
            self.coverage_id = None
        self.start = self.start or observed
        self.end = observed
        if self.saved is None or (observed - self.saved).total_seconds() >= 2:
            self.flush()

    def flush(self):
        if self.end is not None and self.end != self.saved:
            self.coverage_id = self.store.record_coverage(self.session, self.coverage_id,
                self.start.isoformat(), self.end.isoformat())
            self.saved = self.end


def encode_preview(cv2, frame, max_width):
    h, w = frame.shape[:2]
    if w > max_width:
        frame = cv2.resize(frame, (max_width, round(h * max_width / w)), interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return encoded.tobytes() if ok else None


def draw_guides(cv2, frame, config, points, has_speed_calibration):
    import numpy as np

    cv2.polylines(frame, [np.array(points(config["roi"]), dtype=np.int32)], True, (0, 210, 255), 2)
    shared_line = config["start_line"] == config["counting_line"]
    lines = [("counting_line", (255, 180, 0), "START / COUNT" if shared_line and has_speed_calibration else "COUNT")]
    if has_speed_calibration:
        if not shared_line:
            lines.append(("start_line", (80, 220, 80), "START"))
        lines.append(("finish_line", (130, 145, 255), "FINISH"))
    for name, color, title in lines:
        a, b = points(config[name])
        cv2.line(frame, a, b, color, 2)
        cv2.putText(frame, title, (a[0], max(14, a[1] - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
