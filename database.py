from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone
import sqlite3
from zoneinfo import ZoneInfo

JAKARTA = ZoneInfo('Asia/Jakarta')
CLASSES = {'Mobil': 'car', 'Motor': 'motorcycle', 'Bus': 'bus', 'Truk': 'truck'}


def now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path='traffic.db'):
        self.path = str(path)
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES sessions(id),
                    track_id INTEGER NOT NULL, vehicle_type TEXT NOT NULL,
                    timestamp TEXT NOT NULL, speed_km_h REAL, speed_status TEXT NOT NULL,
                    UNIQUE(session_id, track_id)
                );
                CREATE INDEX IF NOT EXISTS events_timestamp ON events(timestamp);
            ''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            with db:
                yield db
        finally:
            db.close()

    def start_session(self):
        with self.connect() as db:
            return db.execute('INSERT INTO sessions(started_at) VALUES (?)', (now(),)).lastrowid

    def end_session(self, session_id):
        with self.connect() as db:
            db.execute('UPDATE sessions SET ended_at=? WHERE id=?', (now(), session_id))

    def add_event(self, session_id, track_id, vehicle_type, speed_kmh, speed_status):
        if vehicle_type not in CLASSES:
            raise ValueError('Unknown vehicle type')
        if speed_status not in ('valid', 'estimated'):
            speed_kmh = None
        with self.connect() as db:
            cursor = db.execute('''INSERT OR IGNORE INTO events
                (session_id, track_id, vehicle_type, timestamp, speed_km_h, speed_status)
                VALUES (?, ?, ?, ?, ?, ?)''',
                (session_id, track_id, vehicle_type, now(), speed_kmh, speed_status))
            return cursor.rowcount == 1

    def update_event_speed(self, session_id, track_id, speed_kmh, speed_status='valid'):
        if speed_status not in ('valid', 'estimated'):
            raise ValueError('Invalid speed status')
        with self.connect() as db:
            db.execute("""UPDATE events SET speed_km_h=?, speed_status=?
                          WHERE session_id=? AND track_id=? AND speed_km_h IS NULL""",
                       (speed_kmh, speed_status, session_id, track_id))

    def query(self, start_date=None, end_date=None, limit=20):
        today = datetime.now(JAKARTA).date()
        start_date = start_date or today
        end_date = end_date or today
        if start_date > end_date:
            raise ValueError('start_date must not be after end_date')
        start = datetime.combine(start_date, time.min, JAKARTA).astimezone(timezone.utc).isoformat()
        end = datetime.combine(end_date + timedelta(days=1), time.min, JAKARTA).astimezone(timezone.utc).isoformat()
        with self.connect() as db:
            counts = {value: 0 for value in CLASSES.values()}
            rows = db.execute('''SELECT vehicle_type, COUNT(*) count FROM events
                                 WHERE timestamp >= ? AND timestamp < ? GROUP BY vehicle_type''', (start, end))
            for row in rows:
                counts[CLASSES[row['vehicle_type']]] = row['count']
            speed = db.execute('''SELECT AVG(speed_km_h) average_speed, COUNT(speed_km_h) valid_speed_count
                                  FROM events WHERE timestamp >= ? AND timestamp < ?
                                  AND speed_status = 'valid' ''', (start, end)).fetchone()
            estimated = db.execute("""SELECT AVG(speed_km_h) average_speed, COUNT(speed_km_h) speed_count
                                      FROM events WHERE timestamp >= ? AND timestamp < ?
                                      AND speed_status = 'estimated'""", (start, end)).fetchone()
            latest_session_id = db.execute("""SELECT MAX(session_id) FROM events
                                               WHERE timestamp >= ? AND timestamp < ?""", (start, end)).fetchone()[0]
            latest_estimated = db.execute("""SELECT AVG(speed_km_h) average_speed, COUNT(speed_km_h) speed_count
                                             FROM events WHERE timestamp >= ? AND timestamp < ?
                                             AND speed_status = 'estimated' AND session_id = ?""",
                                          (start, end, latest_session_id)).fetchone()
            events = [dict(row) for row in db.execute('''SELECT id, session_id, track_id, vehicle_type,
                        timestamp, speed_km_h, speed_status FROM events
                        WHERE timestamp >= ? AND timestamp < ? ORDER BY timestamp DESC, id DESC LIMIT ?''',
                        (start, end, limit))]
        return {'total': sum(counts.values()), 'counts': counts,
                'average_speed': speed['average_speed'], 'valid_speed_count': speed['valid_speed_count'],
                'estimated_average_speed': estimated['average_speed'], 'estimated_speed_count': estimated['speed_count'],
                'latest_session_id': latest_session_id, 'latest_session_estimated_average_speed': latest_estimated['average_speed'],
                'latest_session_estimated_speed_count': latest_estimated['speed_count']}, events
