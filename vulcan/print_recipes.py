"""What a model was made for, how it was printed, and printing it again the same way.

* A **link** says which thing of the home a model is a part of: ``hoard://homehoard/item/<id>``. HomeHoard keeps the same
  link on its side; whichever app makes it tells the other, and either works while the other is closed.
* A **recipe** is how the last good print was sliced: slicer, material, layer, walls, infill, supports, temperatures. It is
  typed, or read from the project or the G-code the slicer saved.
* **Print again** opens the part in the slicer with that recipe. If the recipe has the project the slicer saved, that very
  file is opened; otherwise a 3MF is written with the settings on the object, so they win over the profile in use."""

from __future__ import annotations

import base64
import io
import json
import re
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

from .family_related import model_uri
from .hoard_link import fam_refs, family

ITEM_REF = re.compile(r"^hoard://homehoard/(item|fault)/[A-Za-z0-9._:~%-]{1,200}$")
MATERIALS = ("PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC", "PVA", "HIPS", "PP")
NUMBERS = {"nozzle_mm": (0.1, 2.0), "layer_mm": (0.04, 1.2), "walls": (0, 50), "infill_pct": (0, 100), "top_layers": (0, 200), "bottom_layers": (0, 200),
           "nozzle_c": (120, 400), "bed_c": (0, 150)}
WHOLE = ("walls", "top_layers", "bottom_layers", "nozzle_c", "bed_c")
FLAGS = ("supports", "brim")
TEXTS = {"slicer": 20, "material": 40, "colour": 60, "printer": 80, "orientation": 160, "note": 600, "project_path": 1000}
_TABLES = """
CREATE TABLE IF NOT EXISTS part_links (
  model_id INTEGER NOT NULL REFERENCES models(id) ON DELETE CASCADE,
  ref TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', label TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL,
  PRIMARY KEY (model_id, ref));
CREATE INDEX IF NOT EXISTS part_links_ref ON part_links(ref);
CREATE TABLE IF NOT EXISTS print_recipes (
  model_id INTEGER PRIMARY KEY REFERENCES models(id) ON DELETE CASCADE, recipe TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS print_jobs (
  id TEXT PRIMARY KEY, model_id INTEGER NOT NULL REFERENCES models(id) ON DELETE CASCADE, at REAL NOT NULL, copies INTEGER NOT NULL,
  for_ref TEXT, recipe TEXT NOT NULL, file TEXT NOT NULL, slicer TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS print_jobs_model ON print_jobs(model_id, at);
"""
_ready_lock = threading.Lock()


def _db(services):
    with _ready_lock:
        if not getattr(services.db, "print_tables", False):
            with services.db.lock:
                for statement in _TABLES.split(";"):
                    if statement.strip():
                        services.db.conn.execute(statement)
            services.db.print_tables = True
    return services.db


def _model(services, model_id: int) -> dict[str, Any]:
    model = services.models.get(int(model_id))
    if model is None:
        raise LookupError(f"Model {model_id} does not exist.")
    return model


def _day(ts: Any) -> str | None:
    return time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else None


# ================================================================ recipe
def clean_recipe(values: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in values.items():
        if value is None or value == "":
            continue
        if key in NUMBERS:
            low, high = NUMBERS[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{key} goes from {low:g} to {high:g}.")
            out[key] = int(round(value)) if key in WHOLE else round(float(value), 3)
        elif key in FLAGS:
            out[key] = bool(value)
        elif key in TEXTS:
            out[key] = str(value).strip()[:TEXTS[key]]
        else:
            raise ValueError(f"Unknown setting '{key}'.")
    if out.get("slicer") and out["slicer"] not in ("prusaslicer", "bambustudio", "orcaslicer", "cura"):
        raise ValueError("slicer is prusaslicer, bambustudio, orcaslicer or cura.")
    return out


def recipe_text(recipe: dict[str, Any], lang: str = "es") -> str:
    """The recipe in a line, as a person would say it."""
    es = lang != "en"
    num = lambda v: f"{v:g}".replace(".", ",") if es else f"{v:g}"  # noqa: E731
    bits = [" ".join(x for x in (recipe.get("material"), recipe.get("colour")) if x)]
    if recipe.get("layer_mm"):
        bits.append(f"{'capa' if es else 'layer'} {num(recipe['layer_mm'])} mm")
    if recipe.get("walls") is not None:
        bits.append(f"{recipe['walls']} {'paredes' if es else 'walls'}")
    if recipe.get("infill_pct") is not None:
        bits.append(f"{'relleno' if es else 'infill'} {num(recipe['infill_pct'])} %")
    if recipe.get("supports") is not None:
        bits.append(("con soportes" if es else "with supports") if recipe["supports"] else ("sin soportes" if es else "no supports"))
    return ", ".join(b for b in bits if b)


def _first(value: Any) -> str:
    """Slicers keep one value per extruder: the first one is the part's."""
    if isinstance(value, list):
        value = value[0] if value else ""
    return re.split(r"[;,]", str(value))[0].strip().strip('"')


def _number(value: Any) -> float | None:
    found = re.match(r"^-?\d+(?:\.\d+)?", _first(value))
    return float(found.group()) if found else None


def read_slicer_file(path: str) -> dict[str, Any]:
    """The recipe inside a project (3MF) or a G-code that PrusaSlicer, Bambu Studio or OrcaSlicer saved."""
    file = Path(str(path).strip().strip('"')).expanduser()
    if not file.is_absolute() or not file.is_file():
        raise ValueError(f"The file does not exist: {path}")
    config: dict[str, Any] = {}
    slicer = ""
    if file.suffix.lower() == ".3mf":
        try:
            with zipfile.ZipFile(file) as archive:
                names = set(archive.namelist())
                if "Metadata/Slic3r_PE.config" in names:
                    slicer, config = "prusaslicer", _lines(archive.read("Metadata/Slic3r_PE.config").decode("utf-8", "replace"))
                elif "Metadata/project_settings.config" in names:
                    config = json.loads(archive.read("Metadata/project_settings.config"))
                    main = archive.read("3D/3dmodel.model")[:4000].decode("utf-8", "replace") if "3D/3dmodel.model" in names else ""
                    slicer = "orcaslicer" if "orcaslicer" in main.lower() else "bambustudio"
        except (zipfile.BadZipFile, ValueError, KeyError) as exc:
            raise ValueError("That 3MF cannot be read.") from exc
    elif file.suffix.lower() in (".gcode", ".gco", ".g"):
        size = file.stat().st_size
        with file.open("rb") as stream:
            head = stream.read(200_000)
            stream.seek(max(0, size - 400_000))
            text = (head + b"\n" + stream.read()).decode("utf-8", "replace")
        config = _lines(text, comment=True)
        low = text[:4000].lower()
        slicer = "orcaslicer" if "orcaslicer" in low else "bambustudio" if "bambustudio" in low else "prusaslicer" if "prusaslicer" in low else ""
    else:
        raise ValueError("Give the project (.3mf) or the G-code the slicer saved.")
    get = lambda *names: next((config[n] for n in names if config.get(n) not in (None, "", [])), None)  # noqa: E731
    recipe = {"slicer": slicer, "material": _first(get("filament_type") or ""), "nozzle_mm": _number(get("nozzle_diameter")), "layer_mm": _number(get("layer_height")),
              "walls": _number(get("perimeters", "wall_loops")), "infill_pct": _number(get("fill_density", "sparse_infill_density")),
              "top_layers": _number(get("top_solid_layers", "top_shell_layers")), "bottom_layers": _number(get("bottom_solid_layers", "bottom_shell_layers")),
              "nozzle_c": _number(get("temperature", "nozzle_temperature")), "bed_c": _number(get("bed_temperature", "hot_plate_temp", "textured_plate_temp")),
              "printer": _first(get("printer_settings_id", "printer_model") or "")}
    supports = get("support_material", "enable_support")
    if supports is not None:
        recipe["supports"] = _first(supports) == "1"
    brim_type, brim_width = get("brim_type"), get("brim_width")
    if brim_type is not None or brim_width is not None:
        recipe["brim"] = _first(brim_type) not in ("no_brim", "auto_brim") if brim_type is not None and slicer != "prusaslicer" else (_number(brim_width) or 0) > 0
    recipe = {k: v for k, v in recipe.items() if v not in (None, "")}
    if len(recipe) < 3:
        raise ValueError("There are no print settings in that file: save the project or the G-code from the slicer.")
    for key, (low, high) in NUMBERS.items():
        if key in recipe and not low <= recipe[key] <= high:
            del recipe[key]
    return clean_recipe({**recipe, "project_path": str(file) if file.suffix.lower() == ".3mf" else None})


def _lines(text: str, comment: bool = False) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if comment and not line.startswith(";"):
            continue
        key, sep, value = line.lstrip("; ").partition("=")
        if sep and re.fullmatch(r"[a-z0-9_]+", key.strip()):
            out[key.strip()] = value.strip()
    return out


def get_recipe(services, model_id: int) -> dict[str, Any]:
    model, db = _model(services, model_id), _db(services)
    with db.lock:
        row = db.conn.execute("SELECT recipe, updated_at FROM print_recipes WHERE model_id = ?", (model["id"],)).fetchone()
        jobs = db.conn.execute("SELECT * FROM print_jobs WHERE model_id = ? ORDER BY at DESC LIMIT 20", (model["id"],)).fetchall()
    recipe = json.loads(row["recipe"]) if row else {}
    project = recipe.get("project_path")
    return {"ok": True, "id": model["id"], "ref": model_uri(model["id"]), "name": model["name"], "recipe": recipe, "recipe_text": recipe_text(recipe),
            "recipe_text_en": recipe_text(recipe, "en"), "updated": _day(row["updated_at"]) if row else None, "project_found": bool(project and Path(project).is_file()),
            "jobs": [{"id": j["id"], "day": _day(j["at"]), "copies": j["copies"], "for_ref": j["for_ref"], "recipe_text": recipe_text(json.loads(j["recipe"])),
                      "recipe_text_en": recipe_text(json.loads(j["recipe"]), "en"), "slicer": j["slicer"], "file": j["file"]} for j in jobs],
            "links": links(services, model["id"])}


def set_recipe(services, model_id: int, values: dict[str, Any] | None = None, *, from_file: str | None = None, replace: bool = False) -> dict[str, Any]:
    """Change the named settings (``None`` clears one). ``from_file`` reads them from the slicer's file first."""
    model, db = _model(services, model_id), _db(services)
    current = {} if replace else get_recipe(services, model["id"])["recipe"]
    if from_file:
        current = {**{k: v for k, v in current.items() if k in ("colour", "orientation", "note")}, **read_slicer_file(from_file)}
    for key, value in (values or {}).items():
        if value is None or value == "":
            if key not in NUMBERS and key not in FLAGS and key not in TEXTS:
                raise ValueError(f"Unknown setting '{key}'.")
            current.pop(key, None)
        else:
            current.update(clean_recipe({key: value}))
    if current.get("project_path") and not Path(current["project_path"]).suffix.lower() == ".3mf":
        raise ValueError("project_path is the .3mf project the slicer saved.")
    with db.lock:
        if current:
            db.conn.execute("INSERT INTO print_recipes(model_id, recipe, updated_at) VALUES (?,?,?) ON CONFLICT(model_id) DO UPDATE SET recipe = excluded.recipe, "
                            "updated_at = excluded.updated_at", (model["id"], json.dumps(current, ensure_ascii=False), time.time()))
        else:
            db.conn.execute("DELETE FROM print_recipes WHERE model_id = ?", (model["id"],))
    return get_recipe(services, model["id"])


# ================================================================ what it was made for
def links(services, model_id: int) -> list[dict[str, Any]]:
    db = _db(services)
    with db.lock:
        rows = db.conn.execute("SELECT ref, name, label, created_at FROM part_links WHERE model_id = ? ORDER BY created_at", (model_id,)).fetchall()
    return [{"ref": r["ref"], "name": r["name"], "label": r["label"], "since": _day(r["created_at"])} for r in rows]


def link(services, model_id: int, ref: str, *, name: str = "", label: str = "", remove: bool = False, tell: bool = True, call=None) -> dict[str, Any]:
    model, db = _model(services, model_id), _db(services)
    if not ITEM_REF.match(ref or ""):
        raise ValueError("ref is a thing of the home: hoard://homehoard/item/<id>.")
    told: dict[str, Any] = {}
    if tell:
        try:
            told = (call or family.call)("homehoard", "home_item_parts", {"action": "unlink" if remove else "link", "item": ref.rsplit("/", 1)[1], "part": model_uri(model["id"]),
                                                                         **({} if remove else {"label": label}), "tell": False}, timeout=15)
        except Exception as exc:  # noqa: BLE001 - the link is kept here and HomeHoard reads it when it opens the thing
            told = {"ok": False, "error": str(exc)}
    with db.lock:
        if remove:
            db.conn.execute("DELETE FROM part_links WHERE model_id = ? AND ref = ?", (model["id"], ref))
        else:
            db.conn.execute("INSERT INTO part_links(model_id, ref, name, label, created_at) VALUES (?,?,?,?,?) ON CONFLICT(model_id, ref) DO UPDATE SET "
                            "name = CASE WHEN excluded.name != '' THEN excluded.name ELSE name END, label = CASE WHEN excluded.label != '' THEN excluded.label ELSE label END",
                            (model["id"], ref, name.strip()[:160], label.strip()[:120], time.time()))
    if tell and not remove:
        threading.Thread(target=_relate, args=(model_uri(model["id"]), ref, model["name"], name), name="vulcan-ref", daemon=True).start()
    return {"ok": True, "id": model["id"], "ref": model_uri(model["id"]), "links": links(services, model["id"]), **({"told": bool(told.get("ok"))} if tell else {})}


def _relate(model_ref: str, ref: str, label: str, name: str) -> None:
    try:
        fam_refs.link(model_ref, ref, "made_for", from_label=label, to_label=name)
    except Exception:  # noqa: BLE001 - references are hints
        pass


def _thumb(model: dict[str, Any], size: int = 160) -> str | None:
    """A small picture inside the answer: the app that asks may be showing it on a phone that cannot reach this one."""
    path = Path(model.get("thumb_path") or "")
    if not model.get("thumb_path") or not path.is_file():
        return None
    from PIL import Image

    with Image.open(path) as image:
        image = image.convert("RGBA")
        image.thumbnail((size, size))
        out = io.BytesIO()
        image.save(out, "WEBP", quality=78)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def made_for(services, ref: str = "", models: list[int] | None = None, thumbs: bool = False) -> dict[str, Any]:
    """The models linked to a thing, plus the ones named in ``models``, with their recipe and last print."""
    db = _db(services)
    if ref and not ITEM_REF.match(ref):
        raise ValueError("ref is a thing of the home: hoard://homehoard/item/<id>.")
    with db.lock:
        rows = db.conn.execute("SELECT model_id, label FROM part_links WHERE ref = ? ORDER BY created_at", (ref,)).fetchall() if ref else []
    labels = {r["model_id"]: r["label"] for r in rows}
    out = []
    for model_id in dict.fromkeys([*labels, *(models or [])]):
        model = services.models.get(model_id)
        if model is None:
            continue
        about = get_recipe(services, model_id)
        box = [model.get(k) for k in ("bbox_x", "bbox_y", "bbox_z")] if "bbox_x" in model else model.get("bbox")
        out.append({"id": model_id, "ref": model_uri(model_id), "name": model["name"], "label": labels.get(model_id, ""), "linked": model_id in labels,
                    "size_mm": [round(v, 2) for v in box] if box and all(v is not None for v in box) else None, "watertight": model.get("watertight"),
                    "available": Path(model["path"]).is_file(), "recipe": about["recipe"], "recipe_text": about["recipe_text"],
                    "recipe_text_en": about["recipe_text_en"], "last_print": about["jobs"][0]["day"] if about["jobs"] else None,
                    **({"thumb": _thumb(model)} if thumbs else {})})
    return {"ok": True, "ref": ref or None, "models": out}


# ================================================================ print again
def _own_setup(path: Path) -> bool:
    """A 3MF with parts, colours or settings of its own, which a file written from its bare mesh would lose."""
    if path.suffix.lower() != ".3mf":
        return False
    try:
        with zipfile.ZipFile(path) as archive:
            if any(n.startswith("Metadata/") and n.endswith((".config", ".xml")) for n in archive.namelist()):
                return True
            return any(tag in archive.read(n) for n in archive.namelist() if n.endswith(".model") for tag in (b"<basematerials", b":colorgroup", b"paint_color", b"mmu_segmentation"))
    except (zipfile.BadZipFile, OSError):
        return False


def _job_file(services, model: dict[str, Any], recipe: dict[str, Any], copies: int, slicer: str) -> Path | None:
    """The 3MF that carries the recipe, or None when the model's own file says it all."""
    from . import label3d, print3mf
    from .geometry import _load

    dialect = print3mf.DIALECT_OF.get(slicer, "standard")
    wanted = print3mf.slicer_settings(recipe, dialect)
    if not wanted and copies == 1:
        return None
    if _own_setup(Path(model["path"])):
        return None
    mesh = _load(Path(model["path"]))
    points, faces = mesh.vertices - mesh.bounds[0], mesh.faces
    size = mesh.bounds[1] - mesh.bounds[0]
    plates = label3d.arrange([(float(size[0]), float(size[1]))] * copies, (256.0, 256.0))
    if len(plates) > 1:
        raise ValueError(f"{copies} copies do not fit on one plate: {len(plates[0])} do.")
    objects = [print3mf.Object(model["name"], [print3mf.Part(0, points, faces, model["name"])], (x, y), recipe) for _, x, y in plates[0]]
    target = services.config.data_dir / "print_jobs" / f"{label3d._slug(model['name'])}-{model['id']}-{uuid.uuid4().hex[:6]}.3mf"
    return print3mf.write_job(target, objects, title=model["name"], dialect=dialect)


def print_again(services, model_id: int, *, copies: int = 1, slicer: str | None = None, for_ref: str | None = None, dry_run: bool = False, launch=None) -> dict[str, Any]:
    from . import slicers

    model = _model(services, model_id)
    if not Path(model["path"]).is_file():
        raise ValueError(f"The file of '{model['name']}' is not on disk any more.")
    if not 1 <= copies <= 100:
        raise ValueError("copies goes from 1 to 100.")
    recipe = get_recipe(services, model_id)["recipe"]
    available = slicers.list_slicers(services.config.data_dir)
    row = next((r for key in (slicer, recipe.get("slicer"), available["default"]) if key for r in available["slicers"] if r["id"] == key and r["available"]), None)
    if row is None:
        raise ValueError("No slicer is installed or configured: set its path in Settings.")
    project = recipe.get("project_path")
    if project and copies == 1 and Path(project).is_file():
        file, how = Path(project), "project"
    else:
        job = _job_file(services, model, recipe, copies, row["id"])
        file, how = (job, "settings") if job else (Path(model["path"]), "model")
    command = slicers.command_for(row["path"], [str(file)])
    out = {"ok": True, "id": model["id"], "ref": model_uri(model["id"]), "name": model["name"], "copies": copies, "slicer": row["id"], "slicer_name": row["name"], "file": str(file),
           "opened_as": how, "copies_laid": copies if how == "settings" else 1, "settings_applied": how != "model" or not recipe, "recipe": recipe,
           "recipe_text": recipe_text(recipe), "recipe_text_en": recipe_text(recipe, "en"), "dry_run": dry_run, "opened": False}
    if dry_run:
        return {**out, "command": command}
    (launch or slicers.launch)(command)
    db = _db(services)
    with db.lock:
        db.conn.execute("INSERT INTO print_jobs(id, model_id, at, copies, for_ref, recipe, file, slicer) VALUES (?,?,?,?,?,?,?,?)",
                        (uuid.uuid4().hex, model["id"], time.time(), copies, for_ref, json.dumps(recipe, ensure_ascii=False), str(file), row["id"]))
    family.emit("vulcan.print.opened", {"model_id": model["id"], "ref": out["ref"], "name": model["name"], "copies": copies, "for_ref": for_ref or ""})
    return {**out, "opened": True}
