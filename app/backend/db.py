"""
SQLite-backed multi-user storage. Replaces the single global JSON file --
every table is keyed by phone_number, so each person's profile, decision
history, and Drive connection are actually isolated from each other, not
just different snapshots of one shared file.
"""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "chronicle.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    phone_number TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    agent_name TEXT,
    age INTEGER,
    gender TEXT,
    current_role TEXT,
    location TEXT,
    stated_goals TEXT NOT NULL  -- JSON array
);

CREATE TABLE IF NOT EXISTS decisions (
    phone_number TEXT NOT NULL,
    id TEXT NOT NULL,
    year INTEGER,
    situation TEXT,
    choice TEXT,
    reasoning_at_time TEXT,
    outcome TEXT,
    satisfaction TEXT,
    reflection TEXT,
    source TEXT,
    PRIMARY KEY (phone_number, id)
);

CREATE TABLE IF NOT EXISTS drive_tokens (
    phone_number TEXT PRIMARY KEY,
    token_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingested_drive_files (
    phone_number TEXT NOT NULL,
    file_id TEXT NOT NULL,
    PRIMARY KEY (phone_number, file_id)
);

-- Every recommendation Chronicle gives is stored, not thrown away after the
-- SSE stream ends. This is what makes the outcome feedback loop possible:
-- without a persisted record of "what was recommended and when," there is
-- nothing for a later follow-up to close the loop against.
CREATE TABLE IF NOT EXISTS recommendations (
    phone_number TEXT NOT NULL,
    id TEXT NOT NULL,
    dilemma TEXT NOT NULL,
    recommendation TEXT NOT NULL,
    citations TEXT,          -- JSON array
    created_at TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (phone_number, id)
);
"""


@contextmanager
def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)


init_db()
