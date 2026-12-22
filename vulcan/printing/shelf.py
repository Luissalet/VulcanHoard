"""What the library knows of a model that is printed: how it was printed the last good time, and that it was printed again.

The library may be off, so its store is opened here for a moment. Its tables are the ones of ``print_recipes``."""

from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any

from ..print_recipes import _TABLES, clean_recipe

MODEL = re.compile(r"^hoard://vulcan/model/(\d+)(?:#.*)?$")
KEPT = ("layer_mm", "walls", "infill_pct", "top_layers", "bottom_layers", "supports", "nozzle_c", "bed_c")


def model_of(uri: str | None) -> int | None:
    found = MODEL.match(uri or "")
    return int(found[1]) if found else None


def _store(folder: Path) -> Path | None:
    path = Path(folder) / "vulcan-hoard.db"
    return path if path.is_file() else None


def model(folder: Path, ident: int) -> dict[str, Any] | None:
    """``{name, path, recipe}`` of a model whose file is on disk."""
    store = _store(folder)
    if store is None:
        return None
    with closing(sqlite3.connect(f"{store.resolve().as_uri()}?mode=ro", uri=True, timeout=10)) as db:
        row = db.execute("SELECT name, path FROM models WHERE id = ?", (ident,)).fetchone()
        try:
            kept = db.execute("SELECT recipe FROM print_recipes WHERE model_id = ?", (ident,)).fetchone()
        except sqlite3.OperationalError:                                # nobody has kept a recipe yet
            kept = None
    if row is None or not Path(row[1]).is_file():
        return None
    return {"name": row[0], "path": Path(row[1]), "recipe": json.loads(kept[0]) if kept else {}}


def printed(folder: Path, ident: int, copies: int, recipe: dict[str, Any], file: str, at: float | None = None) -> bool:
    """Note a good print. Its settings become the recipe of the model, unless the person keeps a project of their own for it."""
    store, at = _store(folder), at or time.time()
    if store is None:
        return False
    recipe = clean_recipe({k: v for k, v in recipe.items() if v not in (None, "")})
    with closing(sqlite3.connect(store, timeout=10)) as db, db:
        if db.execute("SELECT 1 FROM models WHERE id = ?", (ident,)).fetchone() is None:
            return False
        if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'print_jobs'").fetchone() is None:
            for statement in filter(str.strip, _TABLES.split(";")):
                db.execute(statement)
        old = db.execute("SELECT recipe FROM print_recipes WHERE model_id = ?", (ident,)).fetchone()
        old = json.loads(old[0]) if old else {}
        if not old.get("project_path"):
            recipe = {**{k: v for k, v in old.items() if k in ("orientation", "note")}, **recipe}
            db.execute("INSERT INTO print_recipes(model_id, recipe, updated_at) VALUES (?,?,?) ON CONFLICT(model_id) DO UPDATE SET recipe = excluded.recipe, updated_at = excluded.updated_at",
                       (ident, json.dumps(recipe, ensure_ascii=False), at))
        db.execute("INSERT INTO print_jobs(id, model_id, at, copies, for_ref, recipe, file, slicer) VALUES (?,?,?,?,NULL,?,?,?)",
                   (uuid.uuid4().hex, ident, at, copies, json.dumps(recipe, ensure_ascii=False), file, recipe.get("slicer") or ""))
    return True
