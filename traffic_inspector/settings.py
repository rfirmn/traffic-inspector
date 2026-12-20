"""Installation-managed runtime and camera settings."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import platform
from urllib.parse import urlsplit

from .vision import DEFAULT_CONFIG, DEFAULT_SOURCE, validate_config

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    kind: str
    input: str
    input_format: str | None = None
    demo: bool = False

    @property
    def live(self):
        return not self.demo


@dataclass(frozen=True)
class Settings:
    database_path: Path = ROOT / "traffic.db"
    runtime_dir: Path = ROOT / ".runtime"
    config_path: Path = ROOT / "config.json"
    source_input: str | None = None
    source_name: str = "Kamera utama"
    demo_input: str | None = None
    model: str | None = None
    preview_fps: float = 6
    preview_width: int = 960

    @classmethod
    def from_env(cls):
        return cls(
            database_path=Path(os.getenv("TRAFFIC_DB", ROOT / "traffic.db")).resolve(),
            runtime_dir=Path(os.getenv("TRAFFIC_RUNTIME_DIR", ROOT / ".runtime")).resolve(),
            config_path=Path(os.getenv("TRAFFIC_CONFIG", ROOT / "config.json")).resolve(),
            source_input=os.getenv("TRAFFIC_SOURCE") or None,
            source_name=os.getenv("TRAFFIC_SOURCE_NAME", "Kamera utama").strip() or "Kamera utama",
            demo_input=os.getenv("TRAFFIC_DEMO_VIDEO") or None,
            model=os.getenv("TRAFFIC_MODEL") or None,
            preview_fps=float(os.getenv("TRAFFIC_PREVIEW_FPS", "6")),
            preview_width=int(os.getenv("TRAFFIC_PREVIEW_WIDTH", "960")),
        )

    def configuration(self):
        if not self.config_path.is_file():
            return {}
        with self.config_path.open(encoding="utf-8") as handle:
            config = json.load(handle)
        if not isinstance(config, dict):
            raise ValueError("Konfigurasi pengamatan harus berupa objek JSON.")
        return config

    def sources(self):
        config = self.configuration()
        named = config.get("camera") or {}
        camera_input = self.source_input or named.get("source")
        demo_input = self.demo_input or config.get("demo_source")
        if not camera_input and config.get("source") not in (None, DEFAULT_SOURCE):
            candidate = config["source"]
            if classify_camera(candidate):
                camera_input = candidate
            elif demo_input is None:
                demo_input = candidate
        if camera_input and not classify_camera(camera_input):
            demo_input = demo_input or camera_input
            camera_input = None
        demo = self.path_for(str(demo_input or DEFAULT_SOURCE))
        sources = {}
        if camera_input:
            kind, endpoint, input_format = classify_camera(camera_input)
            camera_name = str(named.get("name") or self.source_name)[:100]
            sources["camera"] = Source("camera", camera_name, kind, endpoint, input_format)
        if demo.is_file():
            sources["demo"] = Source("demo", "Video contoh", "video", str(demo), demo=True)
        return sources

    def path_for(self, value):
        path = Path(value).expanduser()
        if path.is_absolute():
            return path
        beside_config = self.config_path.parent / path
        return beside_config if beside_config.exists() else ROOT / path

    def pipeline_config(self, source, geometry=None):
        installed = self.configuration()
        camera = installed.get("camera") or {}
        if source.demo:
            config = {**DEFAULT_CONFIG, **installed}
        else:
            defaults = {
                "roi": [[0, 0.1], [1, 0.1], [1, 0.98], [0, 0.98]],
                "counting_line": [[0.05, 0.6], [0.95, 0.6]],
                "start_line": [[0.05, 0.6], [0.95, 0.6]],
                "finish_line": [[0.05, 0.75], [0.95, 0.75]],
                "calibration": None,
            }
            config = {**DEFAULT_CONFIG, **defaults, **camera}
            for key in ("model", "confidence", "image_size"):
                config[key] = camera.get(key, installed.get(key, config[key]))
            if geometry:
                changed = any(config[key] != value for key, value in geometry.items())
                config.update(geometry)
                if changed:
                    # Calibration only applies to matching observation geometry.
                    config["calibration"] = None
        config["source"] = source.input
        config["input_format"] = source.input_format
        config["model"] = self.model or config["model"]
        model_path = self.path_for(str(config["model"]))
        if model_path.exists():
            config["model"] = str(model_path)
        calibration = config.get("calibration")
        if source.demo and calibration and calibration.get("source"):
            config["calibration"] = {**calibration, "source": str(self.path_for(calibration["source"]))}
        return validate_config(config)


def classify_camera(value):
    if not isinstance(value, str):
        return None
    if value.startswith("/dev/video") and value[10:].isdigit():
        return "webcam", value, "v4l2"
    if value.startswith("webcam:") and value[7:].isdigit():
        index = value[7:]
        if platform.system() == "Darwin":
            return "webcam", f"{index}:none", "avfoundation"
        return "webcam", f"/dev/video{index}", "v4l2"
    if value.startswith(("rtsp://", "rtsps://", "http://", "https://")) and urlsplit(value).hostname:
        return ("rtsp" if value.startswith(("rtsp://", "rtsps://")) else "stream"), value, None
    return None
