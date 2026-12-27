"""SQLite storage for the content engine.

One file, no ORM. Every table is created on import so a fresh Replit
checkout works with no migration step.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Any, Iterable

DB_PATH = os.environ.get(
    "CONTENT_ENGINE_DB",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "engine.db"),
)

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    source TEXT NOT NULL,              -- upload | url | descript
    source_url TEXT,
    local_path TEXT,
    submagic_project_id TEXT,
    submagic_status TEXT,
    duration_s REAL,
    transcript TEXT,
    words_json TEXT,
    analysed_at TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    source TEXT NOT NULL DEFAULT 'magic_clips',  -- magic_clips | claude | manual
    title TEXT,
    start_s REAL,
    end_s REAL,
    score REAL,
    scores_json TEXT,
    analysis TEXT,
    transcript TEXT,
    preview_url TEXT,
    download_url TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    clip_id INTEGER REFERENCES clips(id) ON DELETE CASCADE,
    headline TEXT NOT NULL,
    rationale TEXT,
    platforms_json TEXT,               -- ["tiktok","instagram",...]
    edits_json TEXT,                   -- the Submagic render settings this suggestion applies
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | approved | skipped | applied | failed
    render_id INTEGER,
    error TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT
);

CREATE TABLE IF NOT EXISTS renders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    suggestion_id INTEGER REFERENCES suggestions(id) ON DELETE CASCADE,
    clip_id INTEGER REFERENCES clips(id) ON DELETE CASCADE,
    submagic_project_id TEXT,
    settings_json TEXT,
    status TEXT NOT NULL DEFAULT 'queued',    -- queued | processing | completed | failed
    download_url TEXT,
    preview_url TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER REFERENCES assets(id) ON DELETE SET NULL,
    clip_id INTEGER REFERENCES clips(id) ON DELETE SET NULL,
    render_id INTEGER REFERENCES renders(id) ON DELETE SET NULL,
    platform TEXT NOT NULL,            -- youtube | facebook | instagram | tiktok | linkedin
    account_id TEXT,
    account_name TEXT,
    post_type TEXT DEFAULT 'reel',     -- post | reel | story | short | video
    title TEXT,
    caption TEXT,
    hashtags TEXT,
    media_url TEXT,
    thumbnail_url TEXT,
    scheduled_at TEXT,                 -- ISO 8601 UTC
    status TEXT NOT NULL DEFAULT 'draft',  -- draft | approved | scheduled | published | failed
    ghl_post_id TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS trends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,              -- youtube | tiktok | manual
    category TEXT NOT NULL,            -- overall | finance
    kind TEXT NOT NULL,                -- video | audio | hashtag
    title TEXT NOT NULL,
    author TEXT,
    url TEXT,
    metric TEXT,
    rank INTEGER,
    raw_json TEXT,
    captured_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    week TEXT NOT NULL,
    title TEXT NOT NULL,
    hook TEXT,
    body TEXT,
    why TEXT,
    format TEXT,
    platforms_json TEXT,
    status TEXT NOT NULL DEFAULT 'new',   -- new | filming | filmed | skipped
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    film_date TEXT NOT NULL,           -- YYYY-MM-DD, the batch filming day
    label TEXT,
    status TEXT NOT NULL DEFAULT 'planned',  -- planned | filming | filmed | done
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    block TEXT NOT NULL,               -- A | B | C
    kind TEXT NOT NULL,                -- long_form | education | entertainment | proof
    position INTEGER NOT NULL DEFAULT 0,
    title TEXT,
    hook TEXT,
    notes TEXT,
    idea_id INTEGER REFERENCES ideas(id) ON DELETE SET NULL,
    asset_id INTEGER REFERENCES assets(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'empty',   -- empty | planned | filmed | published
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_slots_batch ON slots(batch_id);

CREATE INDEX IF NOT EXISTS idx_clips_asset ON clips(asset_id);
CREATE INDEX IF NOT EXISTS idx_sugg_asset ON suggestions(asset_id);
CREATE INDEX IF NOT EXISTS idx_posts_sched ON posts(scheduled_at);
CREATE INDEX IF NOT EXISTS idx_trends_cap ON trends(captured_at);
"""


def connect() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        _local.conn = conn
    return conn


def init() -> None:
    conn = connect()
    conn.executescript(SCHEMA)
    conn.commit()


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def insert(table: str, **fields: Any) -> int:
    fields.setdefault("created_at", now())
    cols = ", ".join(fields)
    marks = ", ".join("?" for _ in fields)
    conn = connect()
    cur = conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(fields.values()))
    conn.commit()
    return int(cur.lastrowid)


def update(table: str, row_id: int, **fields: Any) -> None:
    if not fields:
        return
    sets = ", ".join(f"{k} = ?" for k in fields)
    conn = connect()
    conn.execute(f"UPDATE {table} SET {sets} WHERE id = ?", (*fields.values(), row_id))
    conn.commit()


def one(sql: str, params: Iterable[Any] = ()) -> dict | None:
    row = connect().execute(sql, tuple(params)).fetchone()
    return dict(row) if row else None


def many(sql: str, params: Iterable[Any] = ()) -> list[dict]:
    return [dict(r) for r in connect().execute(sql, tuple(params)).fetchall()]


def execute(sql: str, params: Iterable[Any] = ()) -> None:
    conn = connect()
    conn.execute(sql, tuple(params))
    conn.commit()


def jloads(value: Any, default: Any = None) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return default


def jdumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def get_setting(key: str, default: str | None = None) -> str | None:
    row = one("SELECT value FROM settings WHERE key = ?", (key,))
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
