"""Cuts and additions over any part of the library, without touching its file.

A part keeps an ordered list of edits; the part with all of them applied is one variant that Vulcan writes and rewrites.
Edits come from the person (the part's page) or from an agent, whose edits wait as a proposal (``piece_proposals``). The
same functions compare two states of a part, so both sides see the material that goes and the material that comes."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import numpy as np

from . import cad, print_weight, solids
from .family_related import model_uri
from .hoard_link import atomic

ENGINE = 2                    # part of the cache key: raise it when the geometry of an edit changes
KEPT_VIEWS = 80
MAX_EDITS = 60
_views = threading.Lock()


def new_id() -> str:
    return "e" + uuid.uuid4().hex[:11]


def clean(edit: dict, *, known: str = "") -> dict:
    """One edit as it is kept: ``{id, op, shape, label}``."""
    op = str(edit.get("op") or "")
    label = " ".join(str(edit.get("label") or "").split())[:120]
    ident = str(edit.get("id") or known or new_id())
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", ident):
        raise ValueError("The id of an edit is letters, digits, - and _.")
    return {"id": ident, "op": op, "shape": solids.check(op, edit.get("shape")), "label": label}


# ---------------------------------------------------------------------------------------------------- the kept list
def listed(services, model_id: int) -> list[dict]:
    with services.db.lock:
        rows = services.db.conn.execute("SELECT * FROM piece_edits WHERE model_id = ? ORDER BY position, created_at", (model_id,)).fetchall()
    return [{"id": r["id"], "op": r["op"], "shape": json.loads(r["shape"]), "label": r["label"]} for r in rows]


def output_id(services, model_id: int) -> int | None:
    with services.db.lock:
        row = services.db.conn.execute("SELECT output_id FROM piece_edit_output WHERE model_id = ?", (model_id,)).fetchone()
    return row["output_id"] if row else None


def source_id(services, model_id: int) -> int:
    """The part whose edits made this model, or the model itself."""
    with services.db.lock:
        row = services.db.conn.execute("SELECT model_id FROM piece_edit_output WHERE output_id = ?", (model_id,)).fetchone()
    return row["model_id"] if row else model_id


#: ``after`` for a new edit: behind every other, whatever they are when it is kept.
END = "end"


def insert(services, model_id: int, edit: dict, after: str | None = None) -> str:
    edit = clean(edit)
    now = listed(services, model_id)
    if len(now) >= MAX_EDITS:
        raise ValueError(f"A part keeps up to {MAX_EDITS} edits.")
    with services.db.transaction() as conn:
        spots = {r["id"]: r["position"] for r in conn.execute("SELECT id, position FROM piece_edits WHERE model_id = ?", (model_id,))}
        ordered = sorted(spots.values())
        if after is None:
            position = (ordered[0] - 1) if ordered else 1.0
        else:
            low = spots.get(after, ordered[-1] if ordered else 0.0)
            high = next((p for p in ordered if p > low), None)
            position = low + 1 if high is None else (low + high) / 2
        conn.execute("INSERT INTO piece_edits(id, model_id, position, op, shape, label, created_at) VALUES (?,?,?,?,?,?,?)",
                     (edit["id"], model_id, position, edit["op"], json.dumps(edit["shape"]), edit["label"], time.time()))
    return edit["id"]


def replace(services, model_id: int, edit_id: str, edit: dict) -> None:
    edit = clean({**edit, "id": edit_id})
    with services.db.transaction() as conn:
        if not conn.execute("UPDATE piece_edits SET op = ?, shape = ?, label = ? WHERE id = ? AND model_id = ?",
                            (edit["op"], json.dumps(edit["shape"]), edit["label"], edit_id, model_id)).rowcount:
            raise LookupError(f"The part has no edit {edit_id}.")


def remove(services, model_id: int, edit_id: str) -> None:
    with services.db.transaction() as conn:
        if not conn.execute("DELETE FROM piece_edits WHERE id = ? AND model_id = ?", (edit_id, model_id)).rowcount:
            raise LookupError(f"The part has no edit {edit_id}.")


# ---------------------------------------------------------------------------------------------------- geometry
def _file_solid(services, model_id: int):
    from .geometry import _load

    model = services.models.get(model_id)
    if model is None:
        raise LookupError(f"Model {model_id} does not exist.")
    path = Path(model["path"])
    if not path.is_file():
        raise ValueError("The file of this part is not in its place.")
    cache = services.__dict__.setdefault("_solids", {})
    key = (model_id, model["sha256"])
    if key not in cache:
        mesh = _load(path)
        solid = solids.part(mesh.vertices, mesh.faces)
        while len(cache) >= 6:
            cache.pop(next(iter(cache)))
        cache[key] = solid
    return cache[key]


def spec_solid(spec: dict, placed_as: dict | None = None):
    """A CAD recipe as a solid. With ``placed_as`` (the recipe it changes) the part keeps that recipe's place on the bed, so
    a wall that gets thicker does not move the rest of the drawing."""
    compiled = cad.compile_spec({**spec, "origin": "keep"})
    vertices = compiled.vertices
    anchor = placed_as or spec
    if anchor.get("origin", "bed") == "bed":
        first = vertices if placed_as is None else cad.compile_spec({**placed_as, "origin": "keep"}).vertices
        low, high = first.min(axis=0), first.max(axis=0)
        vertices = vertices - np.array([(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]])
    return solids.part(vertices, compiled.faces)


def recipe_of(services, model_id: int) -> dict | None:
    from . import cad_service

    try:
        return cad_service.get(services)._load(model_id)[1]["spec"]
    except (LookupError, ValueError):
        return None


def state(services, model_id: int, edits: list[dict], *, spec: dict | None = None, placed_as: dict | None = None):
    base = _file_solid(services, model_id) if spec is None else spec_solid(spec, placed_as)
    return solids.apply(base, edits, lambda other: _file_solid(services, other)) if edits else base


def compared(services, model_id: int, before: dict, after: dict) -> dict:
    """What changes between two states ``{edits, spec}`` of a part: measures, weight and three meshes for the viewer."""
    model = services.models.get(model_id)
    if model is None:
        raise LookupError(f"Model {model_id} does not exist.")
    recipe = recipe_of(services, model_id) if after.get("spec") is not None or before.get("spec") is not None else None
    if after.get("spec") is not None and before.get("spec") is None:
        before = {**before, "spec": recipe}
    others = {e["shape"]["model_id"]: (services.models.get(e["shape"]["model_id"]) or {}).get("sha256") for s in (before, after) for e in s["edits"]
              if e["shape"].get("type") == "model"}
    slim = [{"spec": s.get("spec"), "edits": [{"op": e["op"], "shape": e["shape"]} for e in s["edits"]]} for s in (before, after)]
    digest = hashlib.sha256(json.dumps([ENGINE, model["sha256"], slim, sorted(others.items())], sort_keys=True).encode()).hexdigest()[:24]
    folder = views_dir(services) / digest
    kept = atomic.read_json(folder / "change.json", default=None)
    if not isinstance(kept, dict):
        first = state(services, model_id, before["edits"], spec=before.get("spec"))
        second = state(services, model_id, after["edits"], spec=after.get("spec"), placed_as=before.get("spec"))
        difference = solids.change(first, second)
        kept = {"digest": digest, "before": solids.measures(first), "after": solids.measures(second),
                "removed_mm3": round(difference.removed.volume(), 2), "added_mm3": round(difference.added.volume(), 2)}
        folder.mkdir(parents=True, exist_ok=True)
        parts = []
        for name in ("common", "added", "removed"):
            solid = getattr(difference, name)
            if solid.num_tri() and (name == "common" or solid.volume() > solids.NOISE_MM3):
                atomic.write_bytes_atomic(folder / f"{name}.stl", cad.stl_bytes(*solids.arrays(solid)))
                parts.append(name)
        kept["parts"] = parts
        atomic.write_json_atomic(folder / "change.json", kept)
        _trim_views(services)
    settings = print_weight.load(services.db)
    for side in ("before", "after"):
        kept[side]["weight"] = print_weight.grams(kept[side]["volume_mm3"], kept[side]["surface_mm2"], settings)
    kept["weight_change_g"] = round(kept["after"]["weight"]["grams"] - kept["before"]["weight"]["grams"], 2)
    kept["meshes"] = {name: f"/api/part-changes/{digest}/{name}.stl" for name in kept["parts"]}
    return kept


def views_dir(services) -> Path:
    return services.config.data_dir / "edits" / "views"


def _trim_views(services) -> None:
    with _views:
        folders = sorted((p for p in views_dir(services).iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in folders[KEPT_VIEWS:]:
            shutil.rmtree(old, ignore_errors=True)


# ---------------------------------------------------------------------------------------------------- the variant with the edits
def sync(services, model_id: int) -> dict | None:
    """Write (or take away) the variant that carries the edits of a part. Returns its library row."""
    from .family_tools import import_file
    from .model_delete import delete_model

    edits, made = listed(services, model_id), output_id(services, model_id)
    model = services.models.get(model_id)
    if model is None:
        return None
    if not edits:
        if made is not None and services.models.get(made) is not None:
            delete_model(services, made)
        return None
    solid = state(services, model_id, edits)
    folder = services.config.data_dir / "edits"
    stem = re.sub(r"[^a-z0-9]+", "-", Path(model["path"]).stem.lower()).strip("-")[:40] or "part"
    path = folder / f"{stem}-m{model_id}.stl"
    atomic.write_bytes_atomic(path, cad.stl_bytes(*solids.arrays(solid)))
    result = import_file(services, str(path), model_uri(model_id))
    if made != result["id"]:
        services.models.patch(result["id"], {"name": f"{model['name']}, con cambios"[:200], "collection": model["collection"]})
        with services.db.transaction() as conn:
            conn.execute("INSERT OR REPLACE INTO piece_edit_output(model_id, output_id) VALUES (?, ?)", (model_id, result["id"]))
    return services.models.get(result["id"])


ROW = "id, model_id, position, op, shape, label, created_at"


def change_list(services, model_id: int, change) -> dict:
    """Apply ``change(services, model_id)`` to the kept list and rebuild; a list that cannot be built is left as it was."""
    with services.db.lock:
        before = [tuple(row) for row in services.db.conn.execute(f"SELECT {ROW} FROM piece_edits WHERE model_id = ?", (model_id,))]
    with services.db.transaction():
        change()
        state(services, model_id, listed(services, model_id))      # raises before anything is kept
    try:
        output = sync(services, model_id)
    except Exception:                                              # the file could not be written or listed: the list goes back too
        with services.db.transaction() as conn:
            conn.execute("DELETE FROM piece_edits WHERE model_id = ?", (model_id,))
            conn.executemany(f"INSERT INTO piece_edits({ROW}) VALUES ({', '.join('?' * len(ROW.split(', ')))})", before)
        raise
    return {"edits": listed(services, model_id), "output": output}
