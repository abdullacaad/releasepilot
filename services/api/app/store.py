"""SQLite persistence using only the standard library."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime

from .models import CanaryStep, MetricSample, Release, ReleaseStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS releases (
    id TEXT PRIMARY KEY,
    service TEXT NOT NULL,
    version TEXT NOT NULL,
    stable_version TEXT NOT NULL,
    status TEXT NOT NULL,
    current_step INTEGER NOT NULL,
    steps TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS samples (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    release_id TEXT NOT NULL REFERENCES releases(id),
    step INTEGER NOT NULL,
    version TEXT NOT NULL,
    requests INTEGER NOT NULL,
    errors INTEGER NOT NULL,
    p95_ms REAL NOT NULL,
    timestamp TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: str) -> None:
        self.path = path
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:  # commits, or rolls back on error
                yield db
        finally:
            db.close()

    def create_release(self, release: Release) -> None:
        steps = json.dumps([asdict(step) for step in release.steps])
        with self._connect() as db:
            db.execute(
                "INSERT INTO releases VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    release.id,
                    release.service,
                    release.version,
                    release.stable_version,
                    release.status,
                    release.current_step,
                    steps,
                    release.created_at.isoformat(),
                ),
            )

    def get_release(self, release_id: str) -> Release | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM releases WHERE id = ?", (release_id,)).fetchone()
        return self._to_release(row) if row else None

    def list_releases(self) -> list[Release]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM releases ORDER BY created_at, id").fetchall()
        return [self._to_release(row) for row in rows]

    def save_release(self, release: Release) -> None:
        """Persist the mutable fields of an existing release."""
        with self._connect() as db:
            db.execute(
                "UPDATE releases SET status = ?, current_step = ? WHERE id = ?",
                (release.status, release.current_step, release.id),
            )

    def add_sample(self, sample: MetricSample, step: int = 0) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO samples (release_id, step, version, requests, errors, p95_ms, "
                "timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    sample.release_id,
                    step,
                    sample.version,
                    sample.requests,
                    sample.errors,
                    sample.p95_ms,
                    sample.timestamp.isoformat(),
                ),
            )

    def samples_for(self, release_id: str, step: int | None = None) -> list[MetricSample]:
        query = "SELECT * FROM samples WHERE release_id = ?"
        params: list[str | int] = [release_id]
        if step is not None:
            query += " AND step = ?"
            params.append(step)
        with self._connect() as db:
            rows = db.execute(query + " ORDER BY seq", params).fetchall()
        return [
            MetricSample(
                release_id=row["release_id"],
                version=row["version"],
                requests=row["requests"],
                errors=row["errors"],
                p95_ms=row["p95_ms"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
            )
            for row in rows
        ]

    @staticmethod
    def _to_release(row: sqlite3.Row) -> Release:
        return Release(
            id=row["id"],
            service=row["service"],
            version=row["version"],
            stable_version=row["stable_version"],
            status=ReleaseStatus(row["status"]),
            current_step=row["current_step"],
            steps=[CanaryStep(**step) for step in json.loads(row["steps"])],
            created_at=datetime.fromisoformat(row["created_at"]),
        )
