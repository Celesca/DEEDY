"""Append-only SQLite action ledger. A committed row precedes public visibility."""

import json
from pathlib import Path
import sqlite3
from uuid import uuid4


def json_record(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class TraceStore:
    def __init__(self, path, *, readonly=False):
        if readonly:
            self.db = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
            return
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS rollouts (
                id TEXT PRIMARY KEY,
                manifest TEXT NOT NULL,
                complete INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS decisions (
                rollout_id TEXT NOT NULL REFERENCES rollouts(id),
                position INTEGER NOT NULL,
                entry TEXT NOT NULL,
                PRIMARY KEY (rollout_id, position)
            );
        """)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    def begin(self, manifest):
        identifier = uuid4().hex
        with self.db:
            self.db.execute("INSERT INTO rollouts(id, manifest) VALUES (?, ?)",
                            (identifier, json_record(manifest)))
        return identifier

    def append(self, identifier, position, entry):
        with self.db:
            self.db.execute("INSERT INTO decisions VALUES (?, ?, ?)",
                            (identifier, position, json_record(entry)))

    def finish(self, identifier):
        with self.db:
            self.db.execute("UPDATE rollouts SET complete = 1 WHERE id = ?", (identifier,))

    def read(self, identifier):
        row = self.db.execute("SELECT manifest, complete FROM rollouts WHERE id = ?",
                              (identifier,)).fetchone()
        if row is None:
            raise ValueError(f"unknown rollout {identifier}")
        entries = [json.loads(entry) for (entry,) in self.db.execute(
            "SELECT entry FROM decisions WHERE rollout_id = ? ORDER BY position", (identifier,)
        )]
        return json.loads(row[0]), bool(row[1]), entries
