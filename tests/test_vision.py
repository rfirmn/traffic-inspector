import unittest
from traffic_inspector.vision import crossed, in_polygon, line_crossing, speed_between_crossings


class VisionGeometryTests(unittest.TestCase):
    def test_roi_and_boundary(self):
        roi = [[0.5, 0], [1, 0], [1, 1], [0.5, 1]]
        self.assertTrue(in_polygon((0.75, 0.5), roi))
        self.assertTrue(in_polygon((0.5, 0.5), roi))
        self.assertFalse(in_polygon((0.25, 0.5), roi))

    def test_crossing_requires_direction_and_segment(self):
        line = [[0.5, 0.5], [1, 0.5]]
        self.assertTrue(crossed((0.75, 0.4), (0.75, 0.6), line, 1))
        self.assertFalse(crossed((0.75, 0.6), (0.75, 0.4), line, 1))
        self.assertFalse(crossed((0.25, 0.4), (0.25, 0.6), line, 1))

    def test_speed_and_stopped(self):
        self.assertAlmostEqual(speed_between_crossings((0, (0, 0)), (1.2, (10, 0))), 30)
        self.assertEqual(speed_between_crossings((0, (2, 2)), (1, (2, 2))), 0)
        self.assertIsNone(speed_between_crossings((1, (0, 0)), (1, (1, 0))))
        fraction, point = line_crossing((0.5, 0.3), (0.5, 0.7), [[0, 0.4], [1, 0.4]], 1)
        self.assertAlmostEqual(fraction, 0.25)
        self.assertAlmostEqual(point[1], 0.4)


if __name__ == '__main__':
    unittest.main()


def test_calibration_maps_known_points():
    import pytest
    from traffic_inspector.vision import calibration_matrix, world_point
    matrix = calibration_matrix({'calibration': {'image_points': [[0, 0], [1, 0], [1, 1], [0, 1]],
                                                   'ground_points_m': [[0, 0], [10, 0], [10, 20], [0, 20]]}})
    assert world_point((0.5, 0.5), matrix) == pytest.approx((5, 10))
    with pytest.raises(ValueError):
        calibration_matrix({'calibration': {'image_points': [[0, 0]] * 4, 'ground_points_m': [[0, 0]] * 4}})


def test_sample_config_counts_approaching_traffic_only(monkeypatch):
    from traffic_inspector.vision import load_config
    monkeypatch.delenv('TRAFFIC_CONFIG', raising=False)
    monkeypatch.delenv('TRAFFIC_SOURCE', raising=False)
    config = load_config()
    before, after = (0.4, 0.31), (0.4, 0.35)
    assert in_polygon(before, config['roi']) and in_polygon(after, config['roi'])
    assert crossed(before, after, config['counting_line'], config['direction'])
    assert not crossed(after, before, config['counting_line'], config['direction'])
    assert not in_polygon((0.75, 0.44), config['roi'])
    left_before, left_after = (0.235, 0.31), (0.225, 0.35)
    assert in_polygon(left_before, config['roi']) and in_polygon(left_after, config['roi'])
    assert crossed(left_before, left_after, config['start_line'], config['direction'])
    assert config['start_line'] == config['counting_line']
    assert config['start_line'][0][1] < config['finish_line'][0][1]
    for line in ('start_line', 'counting_line', 'finish_line'):
        assert all(in_polygon(tuple(point), config['calibration']['area']) for point in config[line])
    assert config['calibration']['quality'] == 'estimated'
    from traffic_inspector.vision import calibration_matrix
    assert calibration_matrix(config) is not None
    config['source'] = 'another-video.mp4'
    assert calibration_matrix(config) is None


def test_only_estimated_calibration_can_expand_beyond_reference():
    import pytest
    from traffic_inspector.vision import calibration_matrix
    calibration = {'quality': 'estimated',
                   'image_points': [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]],
                   'ground_points_m': [[0, 0], [6, 0], [6, 6], [0, 6]],
                   'area': [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]}
    assert calibration_matrix({'calibration': calibration}) is not None
    calibration['quality'] = 'measured'
    with pytest.raises(ValueError):
        calibration_matrix({'calibration': calibration})


def test_estimate_area_cannot_cross_perspective_horizon(monkeypatch):
    import pytest
    from traffic_inspector.vision import calibration_matrix, load_config
    monkeypatch.delenv('TRAFFIC_CONFIG', raising=False)
    monkeypatch.delenv('TRAFFIC_SOURCE', raising=False)
    config = load_config()
    config['calibration']['area'] = [[0.35, 0.01], [0.49, 0.01], [0.43, 0.405], [0.085, 0.405]]
    with pytest.raises(ValueError, match='horizon'):
        calibration_matrix(config)


def test_sample_marking_cycle_is_twelve_metres(monkeypatch):
    import pytest
    from traffic_inspector.vision import calibration_matrix, load_config, world_point
    monkeypatch.delenv('TRAFFIC_CONFIG', raising=False)
    monkeypatch.delenv('TRAFFIC_SOURCE', raising=False)
    config = load_config()
    matrix = calibration_matrix(config)
    near = world_point((178 / 1280, 394 / 720), matrix)
    far = world_point((342 / 1280, 287 / 720), matrix)
    assert far[1] - near[1] == pytest.approx(3 + 9, abs=0.5)
    assert config['frame_step'] == 2


def test_sample_measurement_spans_at_least_two_thirds_of_marking_cycle(monkeypatch):
    import numpy as np
    from traffic_inspector.vision import calibration_matrix, load_config, world_point
    monkeypatch.delenv('TRAFFIC_CONFIG', raising=False)
    monkeypatch.delenv('TRAFFIC_SOURCE', raising=False)
    config = load_config()
    matrix = calibration_matrix(config)
    lines = [config[name] for name in ('start_line', 'counting_line', 'finish_line')]
    ground_lines = [[world_point(point, matrix) for point in line] for line in lines]
    # A projective segment has endpoint extrema when its denominator never changes sign.
    denominators = [matrix[2] @ np.array([*point, 1]) for line in lines for point in line]
    assert min(denominators) * max(denominators) > 0
    longitudinal_ranges = [(min(p[1] for p in line), max(p[1] for p in line))
                           for line in ground_lines]
    start, count, finish = longitudinal_ranges
    assert start == count and count[0] > finish[1]
    minimum_m = (3 + 9) * 2 / 3
    assert config['calibration']['min_longitudinal_m'] == minimum_m
    assert start[0] - finish[1] >= minimum_m
    # Constant ground-x trajectories cover the overlapping left/right lane range.
    left = max(min(p[0] for p in line) for line in ground_lines)
    right = min(max(p[0] for p in line) for line in ground_lines)
    assert left < right
    inverse = np.linalg.inv(matrix)
    for x in np.linspace(left, right, 11)[1:-1]:
        before = world_point((x, start[1] + 1), inverse)
        after = world_point((x, finish[0] - 1), inverse)
        assert all(crossed(before, after, line, config['direction']) for line in lines)
        assert all(not crossed(after, before, line, config['direction']) for line in lines)


def test_calibration_rejects_minimum_below_eight_metres(monkeypatch):
    import pytest
    from traffic_inspector.vision import calibration_matrix, load_config
    monkeypatch.delenv('TRAFFIC_CONFIG', raising=False)
    monkeypatch.delenv('TRAFFIC_SOURCE', raising=False)
    config = load_config()
    config['calibration']['min_longitudinal_m'] = 7.99
    with pytest.raises(ValueError, match='minimal 8 meter'):
        calibration_matrix(config)


def test_speed_requires_eight_metres_along_road():
    import pytest
    start = (0, (0, 0))
    assert speed_between_crossings(start, (1, (100, 7.99)), 8) is None
    assert speed_between_crossings(start, (1, (0, 8)), 8) == pytest.approx(28.8)


def test_decode_frames_retries_when_live_device_is_not_ready():
    from traffic_inspector.vision import decode_frames

    class Packet:
        def __init__(self, value): self.value = value
        def decode(self): return [self.value]

    class Container:
        def __init__(self): self.calls = 0
        def demux(self, video):
            self.calls += 1
            yield Packet(self.calls)
            if self.calls == 1:
                raise BlockingIOError(35, "Resource temporarily unavailable")

    assert list(decode_frames(Container())) == [1, 2]


def test_named_webcam_from_config_is_a_live_source(tmp_path, monkeypatch):
    import json
    from traffic_inspector import settings as settings_module
    from traffic_inspector.settings import Settings

    monkeypatch.setattr(settings_module.platform, "system", lambda: "Darwin")
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"camera": {"source": "webcam:0", "name": "Webcam"}}))
    settings = Settings(config_path=config_path)
    camera = settings.sources()["camera"]
    assert (camera.name, camera.input, camera.input_format, camera.live) == ("Webcam", "0:none", "avfoundation", True)
    assert settings.pipeline_config(camera)["input_format"] == "avfoundation"
