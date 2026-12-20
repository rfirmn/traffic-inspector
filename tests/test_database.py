import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from traffic_inspector.store import Store


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'test.db')

    def test_sessions_deduplication_and_persistence(self):
        session = self.store.start_session()
        self.assertTrue(self.store.add_event(session, 1, 'Mobil', 30, 'valid'))
        self.assertFalse(self.store.add_event(session, 1, 'Mobil', 40, 'valid'))
        self.store.add_event(session, 2, 'Motor', 99, 'unavailable')
        self.store.end_session(session)
        second = self.store.start_session()
        self.store.add_event(second, 1, 'Mobil', 0, 'valid')
        reopened = Store(self.store.path)
        dashboard = reopened.dashboard(kind='legacy')
        events = reopened.events(kind='legacy')['items']
        self.assertEqual(dashboard['total'], 3)
        self.assertEqual(dashboard['counts']['car'], 2)
        self.assertEqual(dashboard['average_speed'], 15)
        self.assertEqual(dashboard['valid_speed_count'], 2)
        self.assertIsNone(next(e for e in events if e['vehicle_type'] == 'Motor')['speed_km_h'])

    def test_estimates_are_separate_from_measured_speeds(self):
        session = self.store.start_session()
        self.store.add_event(session, 1, 'Mobil', 30, 'valid')
        self.store.add_event(session, 2, 'Mobil', 60, 'estimated')
        self.store.add_event(session, 3, 'Mobil', None, 'calculating')
        self.store.update_event_speed(session, 3, 0, 'estimated')
        self.store.update_event_speed(session, 1, 99, 'estimated')
        summary = self.store.dashboard(kind='legacy')
        events = self.store.events(kind='legacy')['items']
        self.assertEqual(summary['average_speed'], 30)
        self.assertEqual(summary['valid_speed_count'], 1)
        self.assertEqual(summary['estimated_average_speed'], 30)
        self.assertEqual(summary['estimated_speed_count'], 2)
        self.assertEqual(next(event for event in events if event['track_id'] == 3)['speed_status'], 'estimated')

    def test_latest_session_average_keeps_history_without_mixing_it(self):
        first = self.store.start_session()
        self.store.add_event(first, 1, 'Mobil', 200, 'estimated')
        second = self.store.start_session()
        self.store.add_event(second, 1, 'Mobil', 60, 'estimated')
        self.store.add_event(second, 2, 'Mobil', 80, 'estimated')
        summary = self.store.dashboard(kind='legacy')
        events = self.store.events(kind='legacy')['items']
        self.assertEqual(summary['latest_session_id'], second)
        current = self.store.events(session_id=second)['items']
        self.assertEqual(len(current), 2)
        self.assertEqual(sum(event['speed_km_h'] for event in current) / len(current), 70)
        self.assertEqual(summary['estimated_speed_count'], 3)
        self.assertEqual(len(events), 3)

    def test_jakarta_date_range(self):
        session = self.store.start_session()
        self.store.add_event(session, 1, 'Bus', None, 'missing')
        with self.store.connect() as db:
            db.execute("UPDATE events SET timestamp=?", ('2026-01-01T17:30:00+00:00',))
        self.assertEqual(self.store.dashboard(date(2026, 1, 2), date(2026, 1, 2), kind='legacy')['total'], 1)
        self.assertEqual(self.store.dashboard(date(2026, 1, 1), date(2026, 1, 1), kind='legacy')['total'], 0)
        with self.assertRaises(ValueError):
            self.store.dashboard(date(2026, 1, 2), date(2026, 1, 1), kind='legacy')


if __name__ == '__main__':
    unittest.main()
