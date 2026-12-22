import sys
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
import torch

from traffic_inspector.settings import Source
from traffic_inspector.store import Store
from traffic_inspector.vision import (
    DEFAULT_CONFIG, ModelError, Pipeline, RateMeter, detection_area, exported_size, find_model, flexible_size,
    open_source, vehicle_labels,
)


def test_models_folder_uses_its_only_model(tmp_path):
    (tmp_path / '.gitkeep').touch()
    with pytest.raises(ModelError):
        find_model(tmp_path)
    weights = tmp_path / 'any-name.pt'
    weights.touch()
    assert find_model(tmp_path) == find_model(weights) == weights
    export = tmp_path / 'other_ncnn_model'
    export.mkdir()
    with pytest.raises(ModelError, match='any-name.pt, other_ncnn_model'):
        find_model(tmp_path)
    weights.unlink()
    assert find_model(tmp_path) == find_model(export) == export


def test_vehicle_classes_follow_model_names():
    assert vehicle_labels({0: 'person', 2: 'car', 3: 'motorcycle', 5: 'bus', 7: 'truck'}) == {
        2: 'Mobil', 3: 'Motor', 5: 'Bus', 7: 'Truk'}
    assert vehicle_labels({0: 'Truk', 1: 'Mobil'}) == {0: 'Truk', 1: 'Mobil'}
    with pytest.raises(ModelError):
        vehicle_labels({0: 'person'})


def test_detection_area_covers_roi_with_margin_inside_frame():
    assert detection_area([[0.25, 0.5], [0.5, 0.5], [0.5, 1]], 1000, 500) == (200, 225, 550, 500)
    assert detection_area([[0, 0], [1, 0], [1, 1], [0, 1]], 1280, 720) == (0, 0, 1280, 720)


def test_model_size_follows_export_or_keeps_full_frame_scale(tmp_path):
    assert exported_size(tmp_path / 'weights.pt') is None
    (tmp_path / 'metadata.yaml').write_text('imgsz:\n- 384\n- 640\n')
    assert exported_size(tmp_path) == [384, 640]
    assert flexible_size(640, (0, 0, 1280, 720), 1280, 720) == 640
    assert flexible_size(640, (0, 0, 640, 600), 1280, 720) == 320


def test_rate_meter_reports_recent_rate():
    meter = RateMeter(window=2)
    assert meter.tick(0) is None
    assert [meter.tick(step / 10) for step in range(1, 21)][-1] == 10
    assert meter.tick(60) is None


def test_pipeline_detects_in_roi_and_counts_in_frame_coordinates(tmp_path, monkeypatch):
    video = tmp_path / 'video.avi'
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'MJPG'), 10, (200, 100))
    for _ in range(6):
        writer.write(np.zeros((100, 200, 3), dtype=np.uint8))
    writer.release()
    shapes = []

    class Model:
        names = {9: 'car'}

        def __init__(self, name): self.n = 0

        def track(self, frame, **kwargs):
            shapes.append((frame.shape[:2], kwargs['imgsz'], kwargs['classes']))
            self.n += 1
            # Crop starts at x=90, y=35: these boxes cross y=0.7 of the full frame only after the offset.
            bottom = 20 + self.n * 5
            boxes = {'xyxy': [[50, bottom - 10, 70, bottom]], 'id': [1], 'cls': [9]}
            return [SimpleNamespace(boxes=SimpleNamespace(**{key: torch.tensor(value) for key, value in boxes.items()}))]

    monkeypatch.setitem(sys.modules, 'ultralytics', SimpleNamespace(YOLO=Model))
    config = {**DEFAULT_CONFIG, 'source': str(video), 'model': 'any.pt', 'calibration': None,
              'roi': [[0.5, 0.4], [1, 0.4], [1, 1], [0.5, 1]], 'counting_line': [[0.5, 0.7], [1, 0.7]]}
    store = Store(tmp_path / 'traffic.db')
    pipeline = Pipeline(store, config, Source('demo', 'Uji', 'video', str(video), demo=True), 'v1')
    pipeline._run()
    assert set(map(str, shapes)) == {str(((65, 110), 352, [9]))}
    assert store.events(kind='demo')['total'] == 1
    assert pipeline.status()['detection_area'] == [110, 65]
    assert pipeline.latest_preview[0].startswith(b'\xff\xd8')


def test_webcam_asks_for_mjpeg_and_falls_back():
    calls = []

    def fake_av(rejected):
        def open(source, **kwargs):
            calls.append(kwargs['options'])
            if len(calls) <= rejected:
                raise OSError('unsupported')
            context = SimpleNamespace(name='mjpeg', width=1280, height=720)
            return SimpleNamespace(streams=SimpleNamespace(video=[SimpleNamespace(codec_context=context, average_rate=30)]))
        return SimpleNamespace(open=open)

    open_source(fake_av(0), '/dev/video0', 'v4l2')
    assert calls == [{'input_format': 'mjpeg', 'video_size': '1280x720', 'framerate': '30'}]
    calls.clear()
    open_source(fake_av(2), '/dev/video0', 'v4l2')
    assert calls[-1] == {}
    with pytest.raises(OSError):
        calls.clear()
        open_source(fake_av(3), '/dev/video0', 'v4l2')
    calls.clear()
    open_source(fake_av(0), 'rtsp://camera.invalid/live')
    assert calls == [{'rtsp_transport': 'tcp'}]
