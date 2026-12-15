"""SQLite storage."""

import os
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    requested   TEXT PRIMARY KEY,   -- the word we asked for
    title       TEXT,               -- page title after redirects
    page_id     INTEGER,            -- NULL when the wiki has no such page
    revision_id INTEGER,
    wikitext    TEXT,
    fetched_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Words waiting to be published, in a fixed random order so the next ones can be reviewed.
CREATE TABLE IF NOT EXISTS vocabulary (
    id                INTEGER PRIMARY KEY,
    english_word      TEXT NOT NULL,
    normalized_word   TEXT NOT NULL UNIQUE,
    tamil_equivalents TEXT NOT NULL,            -- JSON list
    source_url        TEXT NOT NULL,
    source_page_id    INTEGER NOT NULL UNIQUE,
    source_revision_id INTEGER NOT NULL,
    source_license    TEXT NOT NULL DEFAULT 'CC BY-SA 4.0',
    position          REAL NOT NULL,
    status            TEXT NOT NULL DEFAULT 'ready'
                      CHECK (status IN ('ready', 'published', 'rejected')),
    reason            TEXT,                     -- why it was rejected
    created_at        TEXT NOT NULL DEFAULT (datetime('now'))
);

-- One row per channel and day: the database itself forbids a second daily post.
CREATE TABLE IF NOT EXISTS history (
    id              INTEGER PRIMARY KEY,
    vocabulary_id   INTEGER NOT NULL REFERENCES vocabulary(id),
    publishing_date TEXT NOT NULL,
    channel_id      TEXT NOT NULL,
    message_content TEXT NOT NULL,
    message_id      TEXT,
    status          TEXT NOT NULL CHECK (status IN
                    ('PENDING', 'PROCESSING', 'PUBLISHED', 'FAILED', 'UNKNOWN', 'SKIPPED')),
    retry_count     INTEGER NOT NULL DEFAULT 0,
    error_message   TEXT,
    published_at    TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (channel_id, publishing_date)
);
CREATE INDEX IF NOT EXISTS history_word ON history(vocabulary_id);
"""


def connect(path: Path) -> sqlite3.Connection:
    os.umask(0o077)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA journal_mode = WAL")  # survives power loss without corrupting
    db.execute("PRAGMA synchronous = FULL")
    db.executescript(SCHEMA)
    return db
