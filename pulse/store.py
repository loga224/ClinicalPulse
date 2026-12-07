import os
import time
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event

ROOT = Path(os.getenv("PULSE_RUNTIME", "runtime")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{(ROOT / 'pulse.sqlite').as_posix()}")


@event.listens_for(engine, "connect")
def configure(connection, _):
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA busy_timeout=5000")


@contextmanager
def db(write=False):
    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        yield connection


def run(connection, statement, *parameters):
    return connection.exec_driver_sql(statement, parameters)


def rows(connection, statement, *parameters):
    return [dict(item) for item in run(connection, statement, *parameters).mappings()]


def now():
    return time.time()


def initialize():
    with db(True) as c:
        for statement in SCHEMA.split(";"):
            if statement.strip():
                run(c, statement)
        if "monitor_since" not in {row["name"] for row in rows(c, "PRAGMA table_info(interfaces)")}:
            run(c, "ALTER TABLE interfaces ADD COLUMN monitor_since REAL NOT NULL DEFAULT 0")
        run(c, "UPDATE interfaces SET monitor_since=? WHERE monitor_since=0", now())


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 name TEXT PRIMARY KEY, password TEXT NOT NULL, role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
 token TEXT PRIMARY KEY, name TEXT NOT NULL REFERENCES users(name), expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS keys (
 name TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE, source TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS interfaces (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, source TEXT NOT NULL, destination TEXT NOT NULL,
 description TEXT NOT NULL, owner TEXT NOT NULL, kind TEXT NOT NULL, endpoint TEXT NOT NULL,
 ae_title TEXT NOT NULL, interval INTEGER NOT NULL, timeout REAL NOT NULL, enabled INTEGER NOT NULL,
 origin TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'unknown', checked REAL, last_ok REAL,
 last_failure REAL, reason TEXT, streak INTEGER NOT NULL DEFAULT 0,
 monitor_since REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS checks (
 seq INTEGER PRIMARY KEY, interface TEXT NOT NULL REFERENCES interfaces(id),
 ts REAL NOT NULL, state TEXT NOT NULL, duration REAL NOT NULL, reason TEXT
);
CREATE INDEX IF NOT EXISTS check_window ON checks(interface, ts);
CREATE TABLE IF NOT EXISTS connector_snapshots (
 interface TEXT PRIMARY KEY REFERENCES interfaces(id), ts REAL NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
 seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, correlation TEXT NOT NULL,
 interface TEXT NOT NULL REFERENCES interfaces(id), source TEXT NOT NULL, destination TEXT NOT NULL,
 protocol TEXT NOT NULL, operation TEXT NOT NULL, stage TEXT NOT NULL, ts REAL NOT NULL,
 ingested REAL NOT NULL, status TEXT NOT NULL, duration REAL, failure TEXT, attempt INTEGER NOT NULL,
 origin TEXT NOT NULL, details TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS event_window ON events(ts);
CREATE INDEX IF NOT EXISTS event_retention ON events(ingested);
CREATE INDEX IF NOT EXISTS event_trace ON events(correlation, ts, seq);
CREATE INDEX IF NOT EXISTS event_interface ON events(interface, ts);
CREATE TABLE IF NOT EXISTS quality (kind TEXT PRIMARY KEY, count INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS rules (
 id TEXT PRIMARY KEY, interface TEXT NOT NULL REFERENCES interfaces(id), condition TEXT NOT NULL,
 severity TEXT NOT NULL, threshold REAL NOT NULL, window INTEGER NOT NULL, minimum INTEGER NOT NULL,
 consecutive INTEGER NOT NULL, cooldown INTEGER NOT NULL, enabled INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
 id INTEGER PRIMARY KEY AUTOINCREMENT, rule TEXT NOT NULL REFERENCES rules(id),
 interface TEXT NOT NULL, severity TEXT NOT NULL, observed REAL NOT NULL, started REAL NOT NULL,
 ack_at REAL, ack_by TEXT, resolved REAL, cause TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS active_rule ON alerts(rule) WHERE resolved IS NULL;
CREATE TABLE IF NOT EXISTS incidents (
 id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, interface TEXT NOT NULL REFERENCES interfaces(id),
 severity TEXT NOT NULL, engineer TEXT NOT NULL, state TEXT NOT NULL, opened REAL NOT NULL,
 onset REAL, detected REAL, alert INTEGER REFERENCES alerts(id), resolved REAL, summary TEXT, root TEXT
);
CREATE TABLE IF NOT EXISTS timeline (
 id INTEGER PRIMARY KEY AUTOINCREMENT, incident INTEGER NOT NULL REFERENCES incidents(id),
 ts REAL NOT NULL, actor TEXT NOT NULL, state TEXT NOT NULL, note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
 event TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE, state TEXT NOT NULL, actor TEXT NOT NULL, ts REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS retries (
 event TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE, attempt INTEGER NOT NULL,
 due REAL NOT NULL, state TEXT NOT NULL, outcome TEXT
);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
 target TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS changes (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL)
;
CREATE TABLE IF NOT EXISTS simulator_state (
 id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL, prefix TEXT NOT NULL, counter INTEGER NOT NULL
)
"""


def audit(c, actor, action, target):
    run(c, "INSERT INTO audit(ts,actor,action,target) VALUES(?,?,?,?)", now(), actor, action, str(target))


def change(c, kind):
    run(c, "INSERT INTO changes(kind) VALUES(?)", kind)


def quality(c, kind):
    run(c, """INSERT INTO quality VALUES(?,1)
              ON CONFLICT(kind) DO UPDATE SET count=count+1""", kind)
