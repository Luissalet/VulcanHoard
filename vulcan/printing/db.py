"""Where the bench keeps what it knows: ``prints.db`` in the data folder of the module."""

from __future__ import annotations

import json
import uuid
from typing import Any

from ..hoard_link import sqlkit

MIGRATIONS = [
    """
    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE shapes (sha256 TEXT PRIMARY KEY, facts TEXT NOT NULL);
    CREATE TABLE printers (id TEXT PRIMARY KEY, position REAL NOT NULL, data TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);
    CREATE TABLE items (
      id TEXT PRIMARY KEY, title TEXT NOT NULL, uri TEXT NOT NULL DEFAULT '', origin TEXT NOT NULL DEFAULT '', path TEXT NOT NULL, sha256 TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'mesh',
      copies INTEGER NOT NULL DEFAULT 1, done INTEGER NOT NULL DEFAULT 0, due REAL, priority INTEGER NOT NULL DEFAULT 0, material TEXT NOT NULL, data TEXT NOT NULL DEFAULT '{}',
      status TEXT NOT NULL DEFAULT 'queued', created_at REAL NOT NULL, updated_at REAL NOT NULL
    );
    CREATE INDEX items_status ON items(status, created_at);
    CREATE INDEX items_uri ON items(uri);
    CREATE TABLE beds (
      id TEXT PRIMARY KEY, printer_id TEXT NOT NULL, position REAL NOT NULL, status TEXT NOT NULL DEFAULT 'planned', fixed INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL DEFAULT '{}',
      started_at REAL, ended_at REAL, closed_at REAL, created_at REAL NOT NULL, updated_at REAL NOT NULL
    );
    CREATE INDEX beds_status ON beds(status, position);
    CREATE TABLE placements (
      id TEXT PRIMARY KEY, bed_id TEXT NOT NULL REFERENCES beds(id) ON DELETE CASCADE, item_id TEXT NOT NULL, x REAL NOT NULL, y REAL NOT NULL, turn REAL NOT NULL DEFAULT 0, result TEXT
    );
    CREATE INDEX placements_bed ON placements(bed_id);
    CREATE INDEX placements_item ON placements(item_id);
    CREATE TABLE outcomes (
      id TEXT PRIMARY KEY, bed_id TEXT NOT NULL, placement_id TEXT, item_id TEXT NOT NULL, sha256 TEXT NOT NULL, uri TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, at REAL NOT NULL,
      printer_id TEXT NOT NULL, material TEXT NOT NULL, result TEXT NOT NULL, faults TEXT NOT NULL DEFAULT '[]', settings TEXT NOT NULL DEFAULT '{}', features TEXT NOT NULL DEFAULT '{}',
      note TEXT NOT NULL DEFAULT '', photo TEXT, figures TEXT NOT NULL DEFAULT '{}'
    );
    CREATE INDEX outcomes_sha ON outcomes(sha256, at);
    CREATE INDEX outcomes_bed ON outcomes(bed_id);
    CREATE TABLE ratios (printer_id TEXT NOT NULL, material TEXT NOT NULL, kind TEXT NOT NULL, value REAL NOT NULL, count INTEGER NOT NULL, updated_at REAL NOT NULL, PRIMARY KEY (printer_id, material, kind));
    CREATE TABLE fits (printer_id TEXT NOT NULL, material TEXT NOT NULL, clearance_mm REAL NOT NULL, note TEXT NOT NULL DEFAULT '', at REAL NOT NULL, PRIMARY KEY (printer_id, material));
    CREATE TABLE spools (id TEXT PRIMARY KEY, home_id TEXT, data TEXT NOT NULL, left_g REAL NOT NULL, gone INTEGER NOT NULL DEFAULT 0, updated_at REAL NOT NULL);
    CREATE TABLE spool_uses (id TEXT PRIMARY KEY, bed_id TEXT NOT NULL, uses TEXT NOT NULL, what TEXT NOT NULL, at REAL NOT NULL, sent INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE undo (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, what TEXT NOT NULL, state TEXT NOT NULL);
    """,
]


class Database(sqlkit.Database):
    def __init__(self, path, **options):
        super().__init__(path, migrations=MIGRATIONS, **options)

    def setting(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM settings WHERE key = ?", (key,))
        return json.loads(row["value"]) if row else default

    def keep_setting(self, key: str, value: Any) -> None:
        self.execute("INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value, ensure_ascii=False)))


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
