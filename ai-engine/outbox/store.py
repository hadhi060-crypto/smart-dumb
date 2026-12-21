"""Durable AI-side outbox (SQLite). Every message is written here BEFORE any network attempt, so a backend
outage or an AI restart never loses an event. Delivery order is FIFO (a run must be registered before its events)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,                 -- model | run | run_finish | event | health
  path TEXT NOT NULL,                 -- API path relative to /api/v1
  body TEXT NOT NULL,                 -- JSON
  dedupe_key TEXT UNIQUE,             -- e.g. idempotency_key for events (NULL = no dedupe)
  status TEXT NOT NULL DEFAULT 'pending',   -- pending | sent | dead
  attempts INTEGER NOT NULL DEFAULT 0,
  next_attempt_at REAL NOT NULL DEFAULT 0,
  last_error TEXT,
  created_at REAL NOT NULL,
  sent_at REAL
);
"""


@dataclass
class Row:
    id: int
    kind: str
    path: str
    body: dict
    attempts: int
    next_attempt_at: float


class Outbox:
    def __init__(self, path: str | Path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)
        self._lock = threading.Lock()

    def enqueue(self, kind: str, path: str, body: dict, dedupe_key: str | None = None) -> int | None:
        with self._lock:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO outbox(kind,path,body,dedupe_key,created_at) VALUES (?,?,?,?,?)",
                (kind, path, json.dumps(body), dedupe_key, time.time()))
            return cur.lastrowid if cur.rowcount else None

    def head(self) -> Row | None:
        """Oldest pending message (head-of-line: later messages wait behind it)."""
        with self._lock:
            r = self._db.execute("SELECT id,kind,path,body,attempts,next_attempt_at FROM outbox "
                                 "WHERE status='pending' ORDER BY id LIMIT 1").fetchone()
        return Row(r[0], r[1], r[2], json.loads(r[3]), r[4], r[5]) if r else None

    def mark_sent(self, row_id: int) -> None:
        with self._lock:
            self._db.execute("UPDATE outbox SET status='sent', sent_at=?, last_error=NULL WHERE id=?", (time.time(), row_id))

    def mark_retry(self, row_id: int, error: str, delay: float) -> None:
        with self._lock:
            self._db.execute("UPDATE outbox SET attempts=attempts+1, last_error=?, next_attempt_at=? WHERE id=?",
                             (error[:500], time.time() + delay, row_id))

    def mark_dead(self, row_id: int, error: str) -> None:
        with self._lock:
            self._db.execute("UPDATE outbox SET status='dead', attempts=attempts+1, last_error=? WHERE id=?", (error[:500], row_id))

    def counts(self) -> dict[str, int]:
        with self._lock:
            rows = self._db.execute("SELECT status, COUNT(*) FROM outbox GROUP BY status").fetchall()
        return {"pending": 0, "sent": 0, "dead": 0, **dict(rows)}

    def dead_letters(self) -> list[tuple[int, str, str]]:
        with self._lock:
            return self._db.execute("SELECT id, kind, last_error FROM outbox WHERE status='dead'").fetchall()

    def close(self) -> None:
        self._db.close()
