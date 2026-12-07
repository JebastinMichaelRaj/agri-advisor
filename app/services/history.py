"""SQLite storage for past recommendations (standard library only)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    location    TEXT NOT NULL,
    soil_type   TEXT NOT NULL,
    season      TEXT NOT NULL,
    rainfall_mm REAL NOT NULL,
    top_crop    TEXT,
    top_score   REAL,
    report_json TEXT NOT NULL
)
"""


class HistoryRepository:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(SCHEMA)

    @contextmanager
    def _connect(self):
        # A short-lived connection per operation keeps this thread-safe.
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:  # commits on success, rolls back on error
                yield db
        finally:
            db.close()

    def add(self, report: dict) -> int:
        field = report["input"]
        top = report["recommendations"][0] if report["recommendations"] else None
        created = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO history (created_at, location, soil_type, season, rainfall_mm,"
                " top_crop, top_score, report_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (created, field["location"], field["soil_type"], field["season"],
                 field["rainfall_mm"], top["name"] if top else None,
                 top["score"] if top else None, json.dumps(report)),
            )
            return cursor.lastrowid

    def list(self, page: int = 1, per_page: int = 10) -> tuple[list[dict], int]:
        with self._connect() as db:
            total = db.execute("SELECT COUNT(*) FROM history").fetchone()[0]
            rows = db.execute(
                "SELECT id, created_at, location, soil_type, season, rainfall_mm, top_crop, top_score"
                " FROM history ORDER BY id DESC LIMIT ? OFFSET ?",
                (per_page, (page - 1) * per_page),
            ).fetchall()
        return [dict(row) for row in rows], total

    def get(self, record_id: int) -> dict | None:
        if not 0 < record_id < 2**63:  # outside SQLite's integer range
            return None
        with self._connect() as db:
            row = db.execute("SELECT * FROM history WHERE id = ?", (record_id,)).fetchone()
        if row is None:
            return None
        report = json.loads(row["report_json"])
        report["id"] = row["id"]
        report["created_at"] = row["created_at"]
        return report

    def delete(self, record_id: int) -> bool:
        if not 0 < record_id < 2**63:
            return False
        with self._connect() as db:
            return db.execute("DELETE FROM history WHERE id = ?", (record_id,)).rowcount > 0

    def clear(self) -> int:
        with self._connect() as db:
            return db.execute("DELETE FROM history").rowcount
