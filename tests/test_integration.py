import csv
import io
import json
import re
import sqlite3
import sys
import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from traffic_inspector.auth import write_credentials
from traffic_inspector.settings import Settings
from traffic_inspector.store import Store
from traffic_inspector.vision import Pipeline
from traffic_inspector.web import create_app
from traffic_inspector.worker import Worker


TEST_USERNAME = 'qa-operator'
TEST_PASSWORD = 'fixture-only-password'


@pytest.fixture(autouse=True)
def isolated_runtime(monkeypatch):
    for key in ('TRAFFIC_AUTH_FILE', 'TRAFFIC_SOURCE', 'TRAFFIC_SECURE_COOKIES', 'TRAFFIC_LOCAL_WORKER'):
        monkeypatch.delenv(key, raising=False)


def settings_for(tmp_path, **overrides):
    settings = Settings(database_path=tmp_path / 'traffic.db', runtime_dir=tmp_path / 'runtime',
                        config_path=tmp_path / 'config.json', **overrides)
    write_credentials(settings.runtime_dir / 'auth.json', TEST_USERNAME, TEST_PASSWORD)
    return settings


def login(client, *, password=TEST_PASSWORD, destination='/beranda'):
    page = client.get('/masuk', params={'next': destination})
    assert page.status_code == 200
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    return client.post('/masuk', data={'username': TEST_USERNAME, 'password': password,
                                      'csrf_token': token, 'next': destination}, follow_redirects=False)


def csrf_header(client):
    page = client.get('/beranda')
    assert page.status_code == 200
    token = re.search(r'name="csrf-token" content="([^"]+)"', page.text).group(1)
    return {'X-CSRF-Token': token}


def wait_for_end(client, previous_id=None):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        status = client.get('/api/status').json()
        if status['pipeline'] == 'ended' and status['session_id'] != previous_id:
            return status
        if status['pipeline'] == 'error':
            pytest.fail(f'Pipeline returned an error: {status}')
        time.sleep(0.05)
    pytest.fail(f'Pipeline did not finish: {status}')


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
        names = {0: 'person', 2: 'car'}
        def __init__(self, name): self.n = 0
        def track(self, frame, **kwargs):
            self.n += 1
            y = 30 + self.n * 10
            return [SimpleNamespace(boxes=SimpleNamespace(xyxy=Tensor([[40, y - 10, 60, y]]),
                                                          id=Tensor([1]), cls=Tensor([2])))]

    monkeypatch.setitem(sys.modules, 'ultralytics', SimpleNamespace(YOLO=Model))
    (tmp_path / 'models').mkdir()
    (tmp_path / 'models' / 'custom.pt').touch()
    settings = settings_for(tmp_path, demo_input=str(path))
    prior_store = Store(settings.database_path)
    interrupted_session = prior_store.start_session('live', 'camera', 'Kamera uji')
    worker = Worker(settings)
    assert worker.start()
    try:
        assert prior_store.session(interrupted_session)['stop_reason'] == 'interrupted'
        with TestClient(create_app(settings, local_worker=False)) as client:
            assert login(client).status_code == 303
            assert client.get('/api/dashboard?start_date=2026-02-02&end_date=2026-02-01').status_code == 422
            headers = csrf_header(client)
            assert client.post('/api/source', json={'source_id': 'demo'}, headers=headers).status_code == 202
            first = wait_for_end(client)
            for annotations in (True, False):
                frame = client.get('/api/frame', params={'annotations': annotations})
                assert frame.headers['content-type'] == 'image/jpeg'
                assert frame.content.startswith(b'\xff\xd8')
            assert client.get('/api/dashboard').json()['total'] == 0
            assert client.get('/api/dashboard?kind=demo').json()['total'] == 1
            assert client.post('/api/replay', headers=headers).status_code == 202
            last = wait_for_end(client, first['session_id'])
            assert client.get('/api/dashboard?kind=demo').json()['total'] == 2
            assert client.get('/api/dashboard').json()['total'] == 0
        assert worker.alive()
        with TestClient(create_app(settings, local_worker=False)) as client:
            assert login(client).status_code == 303
            status = client.get('/api/status').json()
            assert status['worker_online'] and status['session_id'] == last['session_id']
            events = client.get('/api/events?kind=demo').json()['items']
            assert len(events) == 2
            assert all(event['speed_km_h'] is None for event in events)
    finally:
        worker.stop()
    assert Store(settings.database_path).dashboard(kind='demo')['total'] == 2


def test_operator_pages_and_private_sources(tmp_path):
    settings = settings_for(tmp_path, source_input='rtsp://fixture:camera-test-secret@camera.invalid/live')
    pages = {'/beranda': 'Beranda', '/dashboard': 'Dashboard', '/monitor': 'Monitor',
             '/riwayat': 'Riwayat', '/sumber': 'Sumber', '/akun': 'Akun'}
    with TestClient(create_app(settings, local_worker=False)) as client:
        for public_path in ('/', '/tentang'):
            landing = client.get(public_path, follow_redirects=False)
            assert landing.status_code == 200
            assert 'Hitung arus kendaraan dari satu kamera' in landing.text
            assert 'href="/masuk"' in landing.text
            assert 'camera-test-secret' not in landing.text
            assert landing.headers['cache-control'] == 'no-store'
        for path in pages:
            redirect = client.get(path, follow_redirects=False)
            assert redirect.status_code == 303
            assert redirect.headers['location'].startswith('/masuk?next=')
        for path in ('/api/status', '/api/dashboard', '/api/events', '/api/events.csv', '/api/stream',
                     '/api/frame', '/api/sessions', '/api/sessions/1', '/api/sources'):
            assert client.get(path).status_code == 401
        assert client.post('/api/source', json={'source_id': 'camera'}).status_code == 401
        assert client.post('/masuk', data={'username': TEST_USERNAME, 'password': TEST_PASSWORD}).status_code == 403
        assert login(client, password='fixture-wrong-password').status_code == 401
        response = login(client, destination='/dashboard?period=last7')
        assert response.status_code == 303
        assert response.headers['location'] == '/dashboard?period=last7'
        assert 'httponly' in response.headers['set-cookie'].lower()
        for path, page in pages.items():
            response = client.get(path)
            assert response.status_code == 200 and page in response.text
            assert 'camera-test-secret' not in response.text
            assert response.headers['cache-control'] == 'no-store'
        for public_path in ('/', '/tentang'):
            landing = client.get(public_path, follow_redirects=False)
            assert landing.status_code == 200
            assert 'Hitung arus kendaraan dari satu kamera' in landing.text
            assert 'href="/beranda"' in landing.text
            assert 'camera-test-secret' not in landing.text
        assert client.get('/static/landing.css').status_code == 200
        assert client.get('/static/img/demo-highway-frame.webp').status_code == 200
        assert client.get('/static/style.css').status_code == 200
        sources = client.get('/api/sources')
        assert any(source['id'] == 'camera' for source in sources.json()['sources'])
        assert 'camera-test-secret' not in sources.text
        assert 'camera-test-secret' not in client.get('/api/status').text
        assert client.get('/api/frame').status_code == 404
        assert client.post('/api/replay').status_code == 403
        assert client.post('/api/source', json={'source_id': 'camera'}).status_code == 403
        headers = csrf_header(client)
        assert client.post('/api/source', json={'source_id': 'camera'}, headers=headers).status_code == 202
        assert client.post('/keluar', data={'csrf_token': 'invalid'}).status_code == 403
        assert client.post('/keluar', data={'csrf_token': headers['X-CSRF-Token']}, follow_redirects=False).status_code == 303
        assert client.get('/api/dashboard').status_code == 401
        assert login(client, destination='https://camera.invalid/').headers['location'] == '/beranda'


def test_dashboard_coverage_history_and_filtered_csv(tmp_path):
    settings = settings_for(tmp_path)
    store = Store(settings.database_path)
    camera = store.start_session('live', 'camera', '= QA camera')
    demo = store.start_session('demo', 'demo', 'Video contoh')
    store.record_coverage(camera, None, '2026-01-01T17:10:00+00:00', '2026-01-01T19:05:00+00:00')
    store.add_event(camera, 1, 'Mobil', None, 'missing', timestamp='2026-01-01T17:20:00+00:00')
    store.add_event(camera, 2, 'Mobil', None, 'missing', timestamp='2026-01-01T18:20:00+00:00')
    store.add_event(camera, 3, 'Motor', None, 'missing', timestamp='2026-01-01T17:30:00+00:00')
    store.add_event(demo, 1, 'Mobil', None, 'missing', timestamp='2026-01-01T17:30:00+00:00')
    filters = {'start_date': '2026-01-02', 'end_date': '2026-01-02'}
    with TestClient(create_app(settings, local_worker=False)) as client:
        assert login(client).status_code == 303
        dashboard = client.get('/api/dashboard', params=filters).json()
        assert dashboard['total'] == 3
        assert dashboard['counts']['car'] == 2
        assert [item['total'] for item in dashboard['trend'][:4]] == [2, 1, 0, None]
        interval = dashboard['trend'][0]
        history = {**filters, 'kind': 'live', 'vehicle_type': 'car',
                   'start_at': interval['start'], 'end_at': interval['end']}
        events = client.get('/api/events', params=history).json()
        assert events['total'] == 1
        event = events['items'][0]
        assert event['track_id'] == 1 and event['session_id'] == camera
        export = client.get('/api/events.csv', params=history)
        assert export.status_code == 200
        rows = list(csv.DictReader(io.StringIO(export.text.lstrip('\ufeff'))))
        assert [row['id'] for row in rows] == [str(event['id'])]
        assert rows[0]['source_name'] == "'= QA camera"
        assert client.get(f'/api/sessions/{camera}').json()['total'] == 3
        assert client.get('/api/events', params={'kind': 'demo'}).json()['total'] == 1


def test_legacy_database_migrates_without_counting_unclassified_events_as_live(tmp_path):
    database = tmp_path / 'existing.db'
    with sqlite3.connect(database) as conn:
        conn.executescript('''
            CREATE TABLE sessions (id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT);
            CREATE TABLE events (id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES sessions(id),
                                 track_id INTEGER NOT NULL, vehicle_type TEXT NOT NULL, timestamp TEXT NOT NULL,
                                 speed_km_h REAL, speed_status TEXT NOT NULL, UNIQUE(session_id, track_id));
            INSERT INTO sessions VALUES (7,'2026-01-01T17:10:00+00:00','2026-01-01T17:40:00+00:00');
            INSERT INTO events VALUES (8,7,1,'Bus','2026-01-01T17:30:00+00:00',30,'estimated');
        ''')
    store = Store(database)
    assert store.session(7)['kind'] == 'legacy'
    assert store.events(kind='legacy')['items'][0]['speed_km_h'] == 30
    assert store.dashboard('2026-01-02', '2026-01-02', kind='legacy')['total'] == 1
    assert store.dashboard('2026-01-02', '2026-01-02')['total'] == 0
    assert Store(database).events(kind='legacy')['total'] == 1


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
        names = {0: 'person', 2: 'car'}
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
    dashboard = store.dashboard(kind='legacy')
    events = store.events(kind='legacy')['items']
    assert pipeline.status()['pipeline'] == 'ended'
    assert dashboard['total'] == 1
    key = 'estimated_speed_count' if quality == 'estimated' else 'valid_speed_count'
    assert dashboard[key] == expected_count
    if expected_count:
        assert events[0]['speed_status'] == ('estimated' if quality == 'estimated' else 'valid')
        assert events[0]['speed_km_h'] == pytest.approx(54 / step, abs=0.01)
    else:
        assert events[0]['speed_km_h'] is None
