"""Tiny SQLite layer (stdlib): print history + scan library metadata."""
import sqlite3
from contextlib import contextmanager

from ..config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS print_jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cups_job TEXT NOT NULL,
  upload_id TEXT NOT NULL,
  title TEXT NOT NULL,
  color INTEGER NOT NULL,
  copies INTEGER NOT NULL,
  pages TEXT NOT NULL DEFAULT '',
  options TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS scans (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  path TEXT NOT NULL,          -- relative to DATA_DIR
  fmt TEXT NOT NULL,           -- pdf | jpg | png | zip
  pages INTEGER NOT NULL,
  dpi INTEGER NOT NULL,
  mode TEXT NOT NULL,
  size INTEGER NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS duplex (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  upload_id TEXT NOT NULL,
  title TEXT NOT NULL,
  color INTEGER NOT NULL,
  sheets INTEGER NOT NULL,
  back_pages TEXT NOT NULL,     -- original page numbers, for the on-screen text
  front_job TEXT NOT NULL,
  back_job TEXT,
  dismissed INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS api_tokens (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  hash TEXT NOT NULL UNIQUE,    -- SHA-256 of the token; the token itself is never stored
  scopes TEXT NOT NULL,         -- "print", "scan" or "print,scan"
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  last_used TEXT
);
CREATE TABLE IF NOT EXISTS ai_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  actor TEXT NOT NULL,          -- name of the access token
  client TEXT NOT NULL,         -- User-Agent of the assistant
  action TEXT NOT NULL,         -- print | scan
  title TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '{}',
  job TEXT,
  state TEXT,                   -- final CUPS state once known
  error TEXT,
  file TEXT,                    -- copy kept in DATA_DIR/ai, never expires
  deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS uploads (
  id TEXT PRIMARY KEY,          -- the upload id; file kept in DATA_DIR/history
  at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  name TEXT NOT NULL,
  kind TEXT NOT NULL,
  pages INTEGER NOT NULL,
  actor TEXT NOT NULL DEFAULT '',  -- access token name, empty for the web app
  error TEXT,
  deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, expires INTEGER NOT NULL);
"""


@contextmanager
def conn():
    c = sqlite3.connect(get_settings().data_path / "db" / "printhub.sqlite")
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    # lightweight migration: remember final job states so history doesn't re-query CUPS
    if "final_state" not in [r[1] for r in c.execute("PRAGMA table_info(print_jobs)")]:
        c.execute("ALTER TABLE print_jobs ADD COLUMN final_state TEXT")
    cols = [r[1] for r in c.execute("PRAGMA table_info(print_jobs)")]
    for col in ("total", "seconds"):  # sheets in the job / how long it took (for estimates)
        if col not in cols:
            c.execute(f"ALTER TABLE print_jobs ADD COLUMN {col} INTEGER")
    try:
        yield c
        c.commit()
    finally:
        c.close()
