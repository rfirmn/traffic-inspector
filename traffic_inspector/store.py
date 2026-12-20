"""SQLite persistence for sessions, counts, and continuously observed intervals."""

from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

JAKARTA = ZoneInfo("Asia/Jakarta")
CLASSES = {"Mobil": "car", "Motor": "motorcycle", "Bus": "bus", "Truk": "truck"}
KINDS = ("live", "demo", "legacy")
EVENT_FIELDS = """e.id, e.session_id, e.track_id, e.vehicle_type, e.timestamp,
    e.speed_km_h, e.speed_status, e.video_position_seconds, s.kind, s.source_id, s.source_name"""


def now():
    return datetime.now(timezone.utc).isoformat()


def blank_counts():
    return dict.fromkeys(CLASSES.values(), 0)


def date_bounds(start_date, end_date, *, today_if_unspecified=False):
    today = datetime.now(JAKARTA).date()
    start_day = date.fromisoformat(start_date) if isinstance(start_date, str) else start_date
    end_day = date.fromisoformat(end_date) if isinstance(end_date, str) else end_date
    if today_if_unspecified:
        start_day = start_day or end_day or today
        end_day = end_day or today
    if start_day and end_day and start_day > end_day:
        raise ValueError("Tanggal mulai harus sebelum atau sama dengan tanggal akhir.")
    if end_day == date.max:
        raise ValueError("Tanggal akhir melebihi rentang yang didukung.")
    start = (datetime.combine(start_day, time.min, JAKARTA).astimezone(timezone.utc)
             if start_day else None)
    end = (datetime.combine(end_day + timedelta(days=1), time.min, JAKARTA).astimezone(timezone.utc)
           if end_day else None)
    return start, end


def event_bounds(start_date, end_date, start_at, end_at):
    start, end = date_bounds(start_date, end_date)
    if start_at is not None:
        start_at = start_at.astimezone(timezone.utc)
        start = max(start, start_at) if start is not None else start_at
    if end_at is not None:
        end_at = end_at.astimezone(timezone.utc)
        end = min(end, end_at) if end is not None else end_at
    return start, end


def filters(start=None, end=None, kind=None, vehicle_type=None, session_id=None, source=None):
    clauses, values = [], []
    if kind not in (None, "", "all", *KINDS):
        raise ValueError("Jenis sesi tidak dikenal.")
    if vehicle_type in CLASSES.values():
        vehicle_type = next(name for name, identifier in CLASSES.items() if identifier == vehicle_type)
    if vehicle_type not in (None, "", "all", *CLASSES):
        raise ValueError("Jenis kendaraan tidak dikenal.")
    for field, value in (
        ("e.timestamp >= ?", start.isoformat() if start else None),
        ("e.timestamp < ?", end.isoformat() if end else None),
        ("s.kind = ?", kind if kind in KINDS else None),
        ("e.vehicle_type = ?", vehicle_type if vehicle_type in CLASSES else None),
        ("e.session_id = ?", session_id),
        ("s.source_id = ?", source if source not in ("", "all") else None),
    ):
        if value is not None:
            clauses.append(field)
            values.append(value)
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), values


def overlap_seconds(intervals, start, end):
    seconds = 0.0
    previous_end = start
    for left, right in intervals:
        left, right = max(left, previous_end), min(right, end)
        if right > left:
            seconds += (right - left).total_seconds()
            previous_end = right
    return round(seconds, 3)


class Store:
    def __init__(self, path="traffic.db"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES sessions(id),
                    track_id INTEGER NOT NULL, vehicle_type TEXT NOT NULL,
                    timestamp TEXT NOT NULL, speed_km_h REAL, speed_status TEXT NOT NULL,
                    UNIQUE(session_id, track_id))""")
            self._add_columns(db, "sessions", {
                "kind": "TEXT NOT NULL DEFAULT 'legacy'",
                "source_id": "TEXT",
                "source_name": "TEXT NOT NULL DEFAULT 'Data lama'",
                "config_version": "TEXT",
                "last_frame_at": "TEXT",
                "stop_reason": "TEXT",
            })
            self._add_columns(db, "events", {"video_position_seconds": "REAL"})
            db.execute("""CREATE TABLE IF NOT EXISTS coverage (
                    id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES sessions(id),
                    started_at TEXT NOT NULL, ended_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS worker_control (
                    id INTEGER PRIMARY KEY CHECK(id = 1),
                    source_id TEXT NOT NULL DEFAULT 'none', generation INTEGER NOT NULL DEFAULT 0,
                    geometry TEXT)""")
            db.execute("INSERT OR IGNORE INTO worker_control (id) VALUES (1)")
            db.execute("CREATE INDEX IF NOT EXISTS events_timestamp ON events(timestamp)")
            db.execute("CREATE INDEX IF NOT EXISTS sessions_kind_source ON sessions(kind, source_id)")
            db.execute("CREATE INDEX IF NOT EXISTS coverage_time ON coverage(started_at, ended_at)")
            db.execute("CREATE INDEX IF NOT EXISTS coverage_session ON coverage(session_id)")

    @staticmethod
    def _add_columns(db, table, definitions):
        present = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
        for name, definition in definitions.items():
            if name not in present:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

    @contextmanager
    def connect(self, *, shared_thread=False):
        db = sqlite3.connect(self.path, timeout=10, check_same_thread=not shared_thread)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def start_session(self, kind="legacy", source_id=None, source_name="Data lama", config_version=None):
        if kind not in KINDS:
            raise ValueError("Jenis sesi tidak dikenal.")
        with self.connect() as db:
            return db.execute("""INSERT INTO sessions(started_at, kind, source_id, source_name,
                                 config_version) VALUES (?,?,?,?,?)""",
                              (now(), kind, source_id, source_name, config_version)).lastrowid

    def end_session(self, session_id, reason="stopped"):
        with self.connect() as db:
            db.execute("""UPDATE sessions SET ended_at = ?, stop_reason = ?
                          WHERE id = ? AND ended_at IS NULL""", (now(), reason, session_id))

    def recover_sessions(self):
        with self.connect() as db:
            db.execute("""UPDATE sessions
                          SET ended_at = COALESCE(last_frame_at, started_at), stop_reason = 'interrupted'
                          WHERE ended_at IS NULL AND kind != 'legacy'""")

    def record_coverage(self, session_id, coverage_id, start, end):
        with self.connect() as db:
            if coverage_id is None:
                coverage_id = db.execute("""INSERT INTO coverage(session_id, started_at, ended_at)
                                            VALUES (?,?,?)""", (session_id, start, end)).lastrowid
            else:
                db.execute("UPDATE coverage SET ended_at = ? WHERE id = ?", (end, coverage_id))
            db.execute("UPDATE sessions SET last_frame_at = ? WHERE id = ?", (end, session_id))
            return coverage_id

    def add_event(self, session_id, track_id, vehicle_type, speed_kmh, speed_status,
                  video_position_seconds=None, timestamp=None):
        if vehicle_type not in CLASSES:
            raise ValueError("Jenis kendaraan tidak dikenal.")
        if speed_status not in ("valid", "estimated"):
            speed_kmh = None
        with self.connect() as db:
            cursor = db.execute("""INSERT OR IGNORE INTO events
                (session_id, track_id, vehicle_type, timestamp, speed_km_h, speed_status,
                 video_position_seconds) VALUES (?,?,?,?,?,?,?)""",
                (session_id, track_id, vehicle_type, timestamp or now(), speed_kmh, speed_status,
                 video_position_seconds))
            return cursor.rowcount == 1

    def update_event_speed(self, session_id, track_id, speed_kmh, speed_status="valid"):
        if speed_status not in ("valid", "estimated"):
            raise ValueError("Status pengukuran tidak dikenal.")
        with self.connect() as db:
            db.execute("""UPDATE events SET speed_km_h=?, speed_status=?
                          WHERE session_id=? AND track_id=? AND speed_km_h IS NULL""",
                       (speed_kmh, speed_status, session_id, track_id))

    def dashboard(self, start_date=None, end_date=None, kind="live", source=None):
        start, end = date_bounds(start_date, end_date, today_if_unspecified=True)
        if (end - start).days > 366:
            raise ValueError("Periode dashboard maksimal 366 hari.")
        hourly = end - start == timedelta(days=1)
        interval = timedelta(hours=1) if hourly else timedelta(days=1)
        sql, values = filters(start, end, kind, source=source)
        bucket_format = "%Y-%m-%dT%H" if hourly else "%Y-%m-%d"
        with self.connect() as db:
            db.execute("BEGIN")
            counts = blank_counts()
            for row in db.execute("""SELECT e.vehicle_type, COUNT(*) AS total
                                      FROM events e JOIN sessions s ON s.id=e.session_id"""
                                  + sql + " GROUP BY e.vehicle_type", values):
                if row["vehicle_type"] in CLASSES:
                    counts[CLASSES[row["vehicle_type"]]] = row["total"]
            stats = db.execute("""SELECT
                      AVG(CASE WHEN e.speed_status='valid' THEN e.speed_km_h END) AS average_speed,
                      COUNT(CASE WHEN e.speed_status='valid' THEN e.speed_km_h END) AS valid_speed_count,
                      AVG(CASE WHEN e.speed_status='estimated' THEN e.speed_km_h END) AS estimated_average_speed,
                      COUNT(CASE WHEN e.speed_status='estimated' THEN e.speed_km_h END) AS estimated_speed_count,
                      MAX(e.session_id) AS latest_session_id
                      FROM events e JOIN sessions s ON s.id=e.session_id""" + sql, values).fetchone()
            latest_time = db.execute("""SELECT MAX(e.timestamp) FROM events e
                                      JOIN sessions s ON s.id=e.session_id""" + sql, values).fetchone()[0]
            # UTC instants are converted to WIB before grouping onto the chart's buckets.
            buckets = dict(db.execute("""SELECT strftime(?,e.timestamp,'+7 hours'),COUNT(*)
                                         FROM events e JOIN sessions s ON s.id=e.session_id"""
                                      + sql + " GROUP BY 1", (bucket_format, *values)))
            coverage_sql = """SELECT c.started_at,c.ended_at FROM coverage c
                               JOIN sessions s ON s.id=c.session_id
                               WHERE c.started_at < ? AND c.ended_at > ?"""
            coverage_args = [end.isoformat(), start.isoformat()]
            if kind in KINDS:
                coverage_sql += " AND s.kind = ?"
                coverage_args.append(kind)
            if source not in (None, "", "all"):
                coverage_sql += " AND s.source_id = ?"
                coverage_args.append(source)
            observed = [(datetime.fromisoformat(row[0]), datetime.fromisoformat(row[1]))
                        for row in db.execute(coverage_sql + " ORDER BY c.started_at", coverage_args)]
        trend = []
        cursor = start
        active = 0
        while cursor < end:
            next_cursor = cursor + interval
            while active < len(observed) and observed[active][1] <= cursor:
                active += 1
            relevant = []
            index = active
            while index < len(observed) and observed[index][0] < next_cursor:
                relevant.append(observed[index])
                index += 1
            coverage_seconds = overlap_seconds(relevant, cursor, next_cursor)
            total = buckets.get(cursor.astimezone(JAKARTA).strftime(bucket_format))
            trend.append({"start": cursor.isoformat(), "end": next_cursor.isoformat(),
                          "coverage_seconds": coverage_seconds,
                          "total": total if total is not None else (0 if coverage_seconds else None)})
            cursor = next_cursor
        return {"total": sum(counts.values()), "counts": counts, **dict(stats),
                "latest_event_at": latest_time, "coverage_seconds": overlap_seconds(observed, start, end),
                "start_date": start.astimezone(JAKARTA).date().isoformat(),
                "end_date": (end.astimezone(JAKARTA).date() - timedelta(days=1)).isoformat(),
                "timezone": "Asia/Jakarta", "granularity": "hour" if hourly else "day", "trend": trend}

    def events(self, start_date=None, end_date=None, kind=None, vehicle_type=None,
               session_id=None, limit=25, offset=0, source=None, start_at=None, end_at=None):
        start, end = event_bounds(start_date, end_date, start_at, end_at)
        sql, values = filters(start, end, kind, vehicle_type, session_id, source)
        layout = " FROM events e JOIN sessions s ON s.id=e.session_id" + sql
        with self.connect() as db:
            db.execute("BEGIN")
            total = db.execute("SELECT COUNT(*)" + layout, values).fetchone()[0]
            rows = [dict(row) for row in db.execute("SELECT " + EVENT_FIELDS + layout
                    + " ORDER BY e.timestamp DESC,e.id DESC LIMIT ? OFFSET ?", (*values, limit, offset))]
        return {"items": rows, "total": total, "limit": limit, "offset": offset}

    def iter_events(self, start_date=None, end_date=None, kind=None, vehicle_type=None,
                    session_id=None, source=None, start_at=None, end_at=None):
        start, end = event_bounds(start_date, end_date, start_at, end_at)
        sql, values = filters(start, end, kind, vehicle_type, session_id, source)
        # StreamingResponse advances one generator sequentially on its thread pool.
        with self.connect(shared_thread=True) as db:
            for row in db.execute("SELECT " + EVENT_FIELDS + " FROM events e JOIN sessions s ON s.id=e.session_id"
                                  + sql + " ORDER BY e.timestamp DESC,e.id DESC", values):
                yield dict(row)

    def sessions(self, kind=None, limit=25):
        if kind not in (None, "", "all", *KINDS):
            raise ValueError("Jenis sesi tidak dikenal.")
        where, args = (" WHERE kind = ?", [kind]) if kind in KINDS else ("", [])
        with self.connect() as db:
            db.execute("BEGIN")
            return [self._session_row(db, row) for row in db.execute(
                "SELECT * FROM sessions" + where + " ORDER BY id DESC LIMIT ?", (*args, limit))]

    def session(self, session_id):
        with self.connect() as db:
            db.execute("BEGIN")
            row = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            return self._session_row(db, row) if row else None

    @staticmethod
    def _session_row(db, row):
        counts = blank_counts()
        for item in db.execute("""SELECT vehicle_type, COUNT(*) AS total FROM events
                                  WHERE session_id = ? GROUP BY vehicle_type""", (row["id"],)):
            if item["vehicle_type"] in CLASSES:
                counts[CLASSES[item["vehicle_type"]]] = item["total"]
        intervals = db.execute("SELECT started_at,ended_at FROM coverage WHERE session_id = ?",
                               (row["id"],))
        seconds = sum((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
                      for start, end in intervals)
        return {**dict(row), "counts": counts, "total": sum(counts.values()),
                "coverage_seconds": round(seconds, 3)}
