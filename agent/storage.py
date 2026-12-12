"""Remembers every event seen, what was already sent, and how each source did."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .config import ROOT
from .models import Event

DB_PATH = ROOT / "data" / "events.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, first_seen TEXT, last_seen TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS sent (id TEXT, run_date TEXT, PRIMARY KEY (id, run_date));
CREATE TABLE IF NOT EXISTS runs (run_date TEXT, source TEXT, events INTEGER, error TEXT);
"""


class Store:
    def __init__(self, path: Path = DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def first_seen(self, event_id: str) -> str | None:
        row = self.db.execute("SELECT first_seen FROM events WHERE id=?", (event_id,)).fetchone()
        return row[0] if row else None

    def save_events(self, events: list[Event], run_date: str) -> None:
        for ev in events:
            self.db.execute(
                "INSERT INTO events (id, first_seen, last_seen, data) VALUES (?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET last_seen=excluded.last_seen, data=excluded.data",
                (ev.id, run_date, run_date, ev.model_dump_json()),
            )
        self.db.commit()

    def mark_sent(self, ids: list[str], run_date: str) -> None:
        self.db.executemany("INSERT OR IGNORE INTO sent VALUES (?,?)", [(i, run_date) for i in ids])
        self.db.commit()

    def already_sent(self, event_id: str, before: str) -> bool:
        return self.db.execute("SELECT 1 FROM sent WHERE id=? AND run_date<?", (event_id, before)).fetchone() is not None

    def log_source(self, run_date: str, source: str, count: int, error: str = "") -> None:
        self.db.execute("INSERT INTO runs VALUES (?,?,?,?)", (run_date, source, count, error))
        self.db.commit()

    def zero_streak(self, source: str) -> int:
        """How many runs in a row this source returned nothing (latest first)."""
        rows = self.db.execute("SELECT events FROM runs WHERE source=? ORDER BY run_date DESC", (source,)).fetchall()
        n = 0
        for (count,) in rows:
            if count:
                break
            n += 1
        return n
