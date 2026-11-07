import json
import sys
import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from database import Store
from vision import Pipeline


def test_local_video_pipeline_and_api(tmp_path, monkeypatch):
    path = tmp_path / 'fixture.avi'
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), 10, (100, 100))
    assert writer.isOpened()
    for _ in range(4):
        writer.write(np.zeros((100, 100, 3), dtype=np.uint8))
    writer.release()
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'source': str(path), 'roi': [[0, 0], [1, 0], [1, 1], [0, 1]],
                                  'counting_line': [[0, 0.5], [1, 0.5]], 'direction': 1}))
    monkeypatch.setenv('TRAFFIC_CONFIG', str(config))

    class Tensor:
        def __init__(self, value): self.value = value
        def cpu(self): return self
        def tolist(self): return self.value

    class Model:
        def __init__(self, name): self.n = 0
        def track(self, frame, **kwargs):
            self.n += 1
            y = 30 + self.n * 10
            return [SimpleNamespace(boxes=SimpleNamespace(xyxy=Tensor([[40, y - 10, 60, y]]),
                                                          id=Tensor([1]), cls=Tensor([2])))]

    monkeypatch.setitem(sys.modules, 'ultralytics', SimpleNamespace(YOLO=Model))
    store = Store(tmp_path / 'traffic.db')
    pipeline = Pipeline(store)
    pipeline._run()
    assert pipeline.status()['pipeline'] == 'ended'
    assert pipeline.latest_frame and pipeline.latest_frame.startswith(b'\xff\xd8')
    assert store.query()[0]['total'] == 1
    assert store.query()[1][0]['speed_km_h'] is None
    assert Store(tmp_path / 'traffic.db').query()[0]['total'] == 1

    import app
    monkeypatch.setattr(app, 'store', store)
    monkeypatch.setattr(app, 'pipeline', pipeline)
    with TestClient(app.app) as client:
        assert client.get('/').status_code == 200
        assert client.get('/api/status').status_code == 200
        assert client.get('/api/dashboard?start_date=2026-02-02&end_date=2026-02-01').status_code == 422
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and pipeline.status()['pipeline'] != 'ended':
            time.sleep(0.01)
        assert pipeline.status()['pipeline'] == 'ended'
        assert client.get('/api/dashboard').json()['total'] == 2
        assert len(client.get('/api/events').json()) == 2
        assert client.post('/api/replay').status_code == 200
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and pipeline.status()['pipeline'] != 'ended':
            time.sleep(0.01)
        assert pipeline.status()['pipeline'] == 'ended'
        assert client.get('/api/dashboard').json()['total'] == 3


@pytest.mark.parametrize("bottom, expected_count, quality, frames, step, minimum, combined", [(1, 1, "measured", 10, 1, 8, False), (1, 1, "estimated", 10, 1, 8, False), (0.45, 0, "measured", 10, 1, 8, False), (1, 0, "measured", 6, 1, 8, False), (1, 1, "estimated", 18, 2, 8, False), (1, 0, "estimated", 10, 1, 10, False), (1, 1, "estimated", 10, 1, 8, True)])
def test_speed_updates_event_after_crossing(tmp_path, monkeypatch, bottom, expected_count, quality, frames, step, minimum, combined):
    path = tmp_path / 'calibrated.avi'
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), 10, (100, 100))
    assert writer.isOpened()
    for _ in range(frames):
        writer.write(np.zeros((100, 100, 3), dtype=np.uint8))
    writer.release()
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({
        'source': str(path), 'roi': [[0, 0], [1, 0], [1, 1], [0, 1]], 'frame_step': step,
        'start_line': [[0, 0.4], [1, 0.4]], 'counting_line': [[0, 0.4 if combined else 0.5], [1, 0.4 if combined else 0.5]],
        'finish_line': [[0, 0.7], [1, 0.7]], 'direction': 1,
        'calibration': {'quality': quality, 'min_longitudinal_m': minimum, 'image_points': [[0, 0], [1, 0], [1, bottom], [0, bottom]],
                        'ground_points_m': [[0, 0], [30, 0], [30, 30 * bottom], [0, 30 * bottom]]},
    }))
    monkeypatch.setenv('TRAFFIC_CONFIG', str(config))
    monkeypatch.delenv('TRAFFIC_SOURCE', raising=False)

    class Tensor:
        def __init__(self, value): self.value = value
        def cpu(self): return self
        def tolist(self): return self.value

    class Model:
        def __init__(self, name): self.n = 0
        def track(self, frame, **kwargs):
            self.n += 1
            y = 30 + self.n * 5
            return [SimpleNamespace(boxes=SimpleNamespace(xyxy=Tensor([[40, y - 10, 60, y]]),
                                                          id=Tensor([1]), cls=Tensor([2])))]

    monkeypatch.setitem(sys.modules, 'ultralytics', SimpleNamespace(YOLO=Model))
    store = Store(tmp_path / 'traffic.db')
    pipeline = Pipeline(store)
    pipeline._run()
    dashboard, events = store.query()
    assert pipeline.status()['pipeline'] == 'ended'
    assert dashboard['total'] == 1
    key = 'estimated_speed_count' if quality == 'estimated' else 'valid_speed_count'
    assert dashboard[key] == expected_count
    if expected_count:
        assert events[0]['speed_status'] == ('estimated' if quality == 'estimated' else 'valid')
        assert events[0]['speed_km_h'] == pytest.approx(54 / step, abs=0.01)
    else:
        assert events[0]['speed_km_h'] is None
