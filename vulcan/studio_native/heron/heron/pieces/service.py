"""Routes and agent tools of the pieces: the page, REST and MCP go through the same functions."""
from __future__ import annotations

import base64
import json
import logging
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from fastapi import File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from . import ask, catalog, fit, photo
from .client import Workers, WorkerError
from .kit import PieceError
from .store import Store

log = logging.getLogger("heron.pieces")
UI = Path(__file__).resolve().parents[2] / "ui" / "pieces"
ID = {"type": "string", "pattern": "^[a-f0-9]{12}$", "description": "Id of the piece."}
VALUES = {"type": "object", "additionalProperties": True, "description": "Dimensions in millimetres by the names of heron_piece_catalog; what is left out follows the recipe."}
SETUP = {"type": "object", "additionalProperties": False, "description": "How it is printed. What is left out is the person's default.",
         "properties": {"printer": {"type": "string"}, "material": {"type": "string", "enum": list(fit.MATERIALS)}, "nozzle": {"type": "number"}, "layer": {"type": "number"}, "walls": {"type": "integer"},
                        "infill": {"type": "number", "description": "0 to 1"}, "bed": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}, "pace": {"type": "string", "enum": list(fit.PACE)}}}
READ, WRITE = {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}, {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}


def _tool(name, description, properties, required=(), notes=WRITE, timeout=None):
    schema = {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}
    if timeout:
        schema["x-timeout-s"] = timeout
    return {"name": name, "description": description, "inputSchema": schema, "annotations": notes}


TOOLS = [
    _tool("piece_catalog", "The library of printable solutions: mounts, hooks, lids, boxes, hinges, clips, inserts, organisers, adapters, feet, grommets, gears. Keywords: piezas, soporte, tapa, gancho.\n"
          "With `recipe`, every dimension it takes with its limits; without it, the names. Dimensions follow each other until they are set.\nSinónimos: qué piezas sabe hacer, catálogo de soluciones.", {"recipe": {"type": "string"}, "q": {"type": "string", "description": "What it is for."}}, notes=READ),
    _tool("piece_from_text", "Design the printable part a sentence asks for, with editable dimensions (write). Keywords: hazme un soporte, tapa del mando, separador de cajón.\n"
          "«Soporte para un router de 23 x 15 x 4 cm, sin taladrar». Reads objects of known size (batteries, boards, cables). Returns the piece, what it still would ask (`questions`: answer with piece_set) and what it supposed.\nSinónimos: diseña una pieza, necesito un adaptador, imprime un gancho.",
          {"text": {"type": "string", "minLength": 2, "maxLength": 1500}, "title": {"type": "string", "maxLength": 200}, "origin": {"type": "string", "description": "hoard:// address of what it is for, e.g. the thing that broke."}, "origin_title": {"type": "string", "maxLength": 200, "description": "Its name."}, "model": {"type": "boolean", "default": True, "description": "Let the language model choose when the words are not in the library."}}, ["text"], timeout=180),
    _tool("piece_from_photo", "Copy a flat part from a photograph with a coin, a bank card, an A4 sheet or a ruler next to it, or a sketch drawn by hand (write). Keywords: pieza rota, foto, medir, boceto.\n"
          "Measures the outline, the corners and the holes, and returns an editable part. `complete` mirrors the good side over the one that is missing. A sketch has no scale: say its width.\nSinónimos: copia esta pieza, repuesto desde una foto, mide con la moneda.",
          {"path": {"type": "string", "description": "Absolute path of the picture."}, "kind": {"type": "string", "enum": ["part", "sketch"], "default": "part"}, "reference": {"type": "string", "enum": ["auto", *photo.REFERENCES], "default": "auto"},
           "points": {"type": "array", "description": "For a ruler: two points as shares of the picture, [[x, y], [x, y]].", "items": {"type": "array", "items": {"type": "number"}}}, "known_mm": {"type": "number", "description": "What the two points are apart, or the width of a sketch."},
           "thick": {"type": "number", "description": "Thickness in mm: a picture cannot tell."}, "complete": {"type": "string", "enum": ["no", "auto", "x", "y"], "default": "no"}, "whole_mm": {"type": "number", "description": "What the whole part measured along the side that broke off, when an end is missing."}, "title": {"type": "string"}, "origin": {"type": "string"}, "origin_title": {"type": "string"}}, ["path"], timeout=120),
    _tool("piece_create", "Make a part from a recipe of the library and its dimensions (write). Keywords: crear pieza, receta, medidas.\nSinónimos: haz esta pieza con estas medidas.",
          {"recipe": {"type": "string"}, "params": VALUES, "setup": SETUP, "title": {"type": "string", "maxLength": 200}, "origin": {"type": "string"}, "origin_title": {"type": "string"}}, ["recipe"], timeout=90),
    _tool("piece_list", "The pieces made to measure, the latest first. Keywords: mis piezas, soportes hechos.\nSinónimos: qué piezas tengo, busca la tapa del mando.", {"q": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 40}}, notes=READ),
    _tool("piece_get", "One piece: dimensions, weight, printing time, hardware it needs, fits, files and the last workshop report. Keywords: medidas de la pieza, gramos, STL.\nSinónimos: abre la pieza, dame el STL, el STEP o el 3MF.", {"id": ID, "image": {"type": "boolean", "default": False, "description": "Return its picture."}}, ["id"], notes=READ, timeout=180),
    _tool("piece_set", "Change dimensions, plastic, how it lies on the bed or the name of a piece (write). It can be undone. Keywords: más ancho, en PETG, cambia la medida.\n"
          "null takes a dimension back to what the recipe says. `propose: true` leaves the change for the person to keep or discard over the part.\nSinónimos: hazla más alta, ponle dos tornillos, deshaz.",
          {"id": ID, "params": VALUES, "setup": SETUP, "orient": {"type": "object", "description": "By body, the direction [x, y, z] that goes on the bed.", "additionalProperties": {"type": "array", "items": {"type": "number"}}}, "title": {"type": "string"}, "undo": {"type": "boolean"}, "redo": {"type": "boolean"},
           "propose": {"type": "boolean", "default": False}, "reason": {"type": "string", "maxLength": 300}}, ["id"], timeout=90),
    _tool("piece_check", "What a workshop would say before printing: where it breaks and with how many kilos, how to lay it on the bed, short walls, supports, plastic for the place, grams and hours; with the fixes already computed. Keywords: ¿aguanta?, dónde se rompe, orientación.\n"
          "Computes the stress of the real shape with its walls and infill. `apply: \"propose\"` leaves the fixes on the piece for the person to keep or discard.\nSinónimos: revisa la pieza, cuánto peso aguanta, cómo la imprimo.",
          {"id": ID, "apply": {"type": "string", "enum": ["no", "propose"], "default": "no"}}, ["id"], timeout=330),
    _tool("piece_fit_test", "A ten-minute print of only the zone that has to fit, at several clearances, each with its number (write). Keywords: prueba de encaje, holgura, tolerancia.\n"
          "Then tell piece_fit_result which one went in well.\nSinónimos: probar el ajuste antes de imprimir, calibrar holguras.", {"id": ID, "zone": {"type": "string", "description": "From `critical` of piece_get; the first by default."}, "clearances": {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 2}, "maxItems": 9}}, ["id"], timeout=260),
    _tool("piece_fit_result", "Keep the clearance that fitted for this printer, plastic and nozzle (write): from then on every piece uses it. Keywords: entró bien, holgura buena.\n"
          "Give the test and its mark, or \"tight\" / \"loose\" when none did, to print another one further on.\nSinónimos: la del 20 encaja, todas aprietan.", {"test": {"type": "string"}, "mark": {"type": "string", "description": "The number on the sample, or tight, or loose."}, "kind": {"type": "string", "enum": list(fit.KINDS)}, "clearance": {"type": "number"}, "setup": SETUP}, timeout=260),
    _tool("piece_finish", "Where a finished piece goes: the library with its print settings, its place at home, its printed label, the print queue or the slicer (write). Keywords: guardar la pieza, etiqueta, a imprimir.\n"
          "A piece made for a thing of the home (`origin`) is linked to it. `place` is a drawer, a room or a path of Home. Only what the user asks for.\nSinónimos: guárdala en el cajón, hazle una etiqueta, mándala a imprimir.",
          {"id": ID, "library": {"type": "boolean", "default": True}, "place": {"type": "string", "maxLength": 200}, "label": {"type": "string", "enum": ["no", "relief", "engraved", "inlay"], "default": "no"},
           "send": {"type": "string", "enum": ["no", "queue", "slicer"], "default": "no"}, "copies": {"type": "integer", "minimum": 1, "maximum": 100, "default": 1}}, ["id"], timeout=330),
]
#: What the studio does with a finished piece; the names are the actions of the page too.
GOES = {"library": lambda studio, pieces, piece, body: studio.keep(pieces, piece), "queue": lambda studio, pieces, piece, body: studio.queue(pieces, piece, int(body.get("copies") or 1)),
        "slicer": lambda studio, pieces, piece, body: studio.slicer(pieces, piece, int(body.get("copies") or 1)), "label": lambda studio, pieces, piece, body: studio.tag(pieces, piece, body.get("style") or "relief", body.get("mount") or "none"),
        "settle": lambda studio, pieces, piece, body: studio.settle(pieces, piece, str(body.get("location") or "").strip())}


class Pieces:
    """Everything the pieces do, over the store and the workers."""

    def __init__(self, directory, chat=None):
        self.store, self.workers, self.chat = Store(directory), Workers(), chat
        self.folder = self.store.directory
        self.propose = None                                              # set by the studio: (piece id, changes, request, summary) -> proposal
        self.studio = None                                               # set by the studio: the library, the labels, the queue and the home (studio/pieces_link.py)
        self._timers, self._lock, self._making = {}, threading.Lock(), threading.Lock()
        self.store.changed.append(self._later)

    def close(self):
        with self._lock:
            for timer in self._timers.values():
                timer.cancel()
            self._timers.clear()
        self.workers.close()

    @staticmethod
    def material_name(material) -> str:
        return fit.MATERIALS[material]["name"]

    def go(self, where, piece, body=None) -> dict:
        """Take a finished piece somewhere: library, queue, slicer, label, settle."""
        if self.studio is None:
            raise ValueError("Esto necesita el estudio entero")
        if where == "settle" and not str((body or {}).get("location") or "").strip():
            raise ValueError("Di en qué cajón, mueble o habitación")
        return GOES[where](self.studio, self, piece, body or {})

    # ---- the files are made on their own, a moment after the last change
    def _later(self, ident):
        with self._lock:
            old = self._timers.pop(ident, None)
            if old:
                old.cancel()
            timer = threading.Timer(2.5, self._make_quietly, (ident,))
            timer.daemon = True
            self._timers[ident] = timer
            timer.start()

    def _make_quietly(self, ident):
        with self._lock:
            self._timers.pop(ident, None)
        try:
            self.files(self.store.get(ident))
        except (LookupError, ValueError, WorkerError, OSError) as error:
            log.info("files of piece %s not made: %s", ident, error)

    def _job(self, piece):
        return {"recipe": piece["recipe"], "params": piece["params"], "setup": piece["setup"], "results": piece["results"], "orient": piece["orient"], "title": piece["title"]}

    def files(self, piece) -> dict:
        """The files of a piece as it is now: ``{folder, files, bodies, plates, figures}``."""
        home = self.folder / "files" / piece["id"]
        folder = home / piece["digest"]
        kept = folder / "made.json"
        if not kept.is_file():
            with self._making:                                           # asked for while they are being made on their own: once, or one would write over what the other is sending
                if not kept.is_file():
                    made = self.workers.call("files", {**self._job(piece), "folder": str(folder)})
                    made["bbox_mm"] = _bounds(folder / "whole.stl")
                    part = kept.with_suffix(".part")
                    part.write_text(json.dumps({**made, "at": time.time(), "step": piece["step"]}), encoding="utf-8")
                    part.replace(kept)
                    old = sorted((p for p in home.iterdir() if p.is_dir() and p != folder), key=lambda p: p.stat().st_mtime, reverse=True)
                    for extra in old[4:]:
                        shutil.rmtree(extra, ignore_errors=True)
        return {**json.loads(kept.read_text(encoding="utf-8")), "folder": str(folder)}

    def view(self, recipe, params=None, setup=None, orient=None) -> tuple[bytes, dict]:
        """What the page draws, without keeping anything."""
        own = fit.clean_setup(setup, self.store.default_setup())
        name = self.folder / f"view-{threading.get_ident()}.bin"
        try:
            found = self.workers.call("view", {"recipe": recipe, "params": params or {}, "setup": own, "results": self.store.results(own), "orient": orient or {}, "out": str(name)})
            return name.read_bytes(), found
        finally:
            name.unlink(missing_ok=True)

    def shown(self, piece, *, full=True) -> dict:
        """A piece for the page and the agents."""
        found = catalog.get(piece["recipe"])
        out = {k: piece[k] for k in ("id", "uri", "title", "recipe", "asked", "origin", "place", "kept", "params", "setup", "own_setup", "orient", "step", "steps", "note", "created", "updated", "digest")}
        out.update(recipe_es=found.es, recipe_en=found.en, url=f"/heron/piezas/#/pieza/{piece['id']}")
        kept = self.folder / "files" / piece["id"] / piece["digest"] / "made.json"
        if kept.is_file():
            made = json.loads(kept.read_text(encoding="utf-8"))
            out.update(figures=made["figures"], values=made["values"], bbox_mm=made.get("bbox_mm"), plates=made["plates"], files={name: f"/api/pieces/{piece['id']}/files/{name}?v={piece['digest'][:8]}" for name in made["files"]}, folder=str(kept.parent))
        if full:
            out["questions"] = ask.questions(piece["recipe"], piece["params"])
            out["check"] = self.store.last_check(piece["id"], piece["digest"])
            out["tests"] = self.store.tests(piece["id"])
        return out

    # ---- from a sentence
    def understand(self, text, model=True) -> dict:
        found = ask.understand(text)
        if found["recipe"] is None and model and self.chat is not None:
            try:
                found = ask.guide(text, self.chat)
            except Exception as error:  # noqa: BLE001 - no model, no network or a bad answer: the library is still there
                log.info("the model did not choose a recipe: %s", error)
                found["model"] = "unavailable"
        return found

    def from_text(self, text, title="", origin=None, model=True) -> dict:
        found = self.understand(text, model)
        if found["recipe"] is None:
            names = [{"id": r, "es": catalog.get(r).es, "en": catalog.get(r).en} for r in found["others"]]
            return {"ok": True, "found": False, "others": names, "why": found.get("why", ""), "model": found.get("model", "")}
        piece = self.store.create(found["recipe"], found["values"], title=title or self.name(text, found["recipe"]), asked=text, setup=found["setup"], origin=origin)
        problem = {}
        try:
            self.view(piece["recipe"], piece["params"], piece["own_setup"])
        except PieceError as error:                                      # what was asked for cannot be built as it was said: the piece stays, with what is wrong
            problem = {"problem": {"es": error.es, "en": error.en, "param": error.param}}
        return {"ok": True, "found": True, **problem, "piece": self.shown(piece), "questions": found["questions"], "notes": found["notes"], "others": found["others"], "by": found["by"], "why": found.get("why", "")}

    @staticmethod
    def name(text, recipe) -> str:
        """A short name out of what was asked: the words before the first number or comma."""
        head = re.split(r"[,.;:]|\s(?:de|para|con|a)?\s*\d", " ".join(str(text).split()))[0]
        head = re.sub(r"^(?:quiero|necesito|hazme|haz|diséñame|me hace falta|i need|make me|i want)\s+", "", head.strip(), flags=re.I)
        head = re.sub(r"^(?:un|una|unos|unas|el|la|los|las|an?|the)\s+", "", head, flags=re.I)
        head = re.sub(r"\s+(?:que|that|which)\s+\w+$", "", head.strip(), flags=re.I)
        head = re.sub(r"\s+(?:de|para|con|en|y|a|que|del|la|el|un|una|of|for|with|to)$", "", head.strip(), flags=re.I)
        found = catalog.get(recipe)
        return (head[:1].upper() + head[1:])[:60] if 6 <= len(head) <= 60 and not re.match(r"(?:algo|cosa|something)\b", head, re.I) else found.es

    # ---- from a photograph
    def from_photo(self, data, *, kind="part", reference="auto", points=None, known_mm=None, level=0.0, pick=None, complete="no", vision=True, thick=None, whole_mm=None) -> dict:
        if kind == "sketch":
            read = self._read_sketch(data) if vision and self.chat is not None else {}
            if read.get("recipe"):
                return {"ok": True, "kind": "sketch", "recipe": read["recipe"], "values": read["values"], "by": "model", "notes": [], "questions": ask.questions(read["recipe"], read["values"])}
            width = known_mm or (read.get("values") or {}).get("width")
            seen = photo.measure_sketch(data, float(width or 60.0))
            values = {"shape": seen["shape"], "width": round(seen["size_mm"][0], 1)}
            values.update({k: v for k, v in (read.get("values") or {}).items() if k in ("height", "thick")})
            if "height" not in values and not width:
                values.pop("width")
            asks = ask.questions("outline", values)
            if not width:
                asks.insert(0, {"id": "width", "es": "¿Cuánto mide de ancho?", "en": "How wide is it?", "params": ["width"], "missing": ["width"]})
            return {"ok": True, "kind": "sketch", "recipe": "outline", "values": values, "seen": seen, "by": read.get("by", "lines"), "notes": [], "questions": asks}
        seen = photo.measure_part(data, reference, points, known_mm, level, pick, thick)
        shape = seen["shape"]
        if complete != "no" or whole_mm:
            done = photo.complete(shape, "auto" if complete == "no" else complete, whole_mm)
            shape, seen["completed"] = done["shape"], {k: done[k] for k in ("axis", "agrees", "added")}
            seen["whole_mm"] = [round(v, 1) for v in photo.size_of(shape)]
        values = {"shape": shape}
        return {"ok": True, "kind": "part", "recipe": "outline", "values": values, "seen": seen, "by": "photo", "notes": [], "questions": ask.questions("outline", values)}

    def _read_sketch(self, data) -> dict:
        """The dimensions written on a sketch, by the vision model; nothing when there is none."""
        rules = ('This is a hand sketch of a part to print. Reply with one JSON object and nothing else: {"recipe": id or null, "width": mm or null, "height": mm or null, "thick": mm or null, "values": {param: value}}. '
                 "recipe: only if the drawing is clearly one of these and not a free outline: " + ", ".join(f"{r.id} ({r.es})" for r in catalog.load().values() if r.id != "outline")
                 + ". width and height are the overall dimensions written next to the drawing. Read the numbers as they are written; null when they are not there.")
        try:
            answer = ask.parse(self.chat([{"role": "user", "content": rules}], images=[data]))
        except Exception as error:  # noqa: BLE001 - the drawing is measured anyway
            log.info("the sketch was not read by a model: %s", error)
            return {}
        out = {k: float(answer[k]) for k in ("width", "height", "thick") if isinstance(answer.get(k), (int, float)) and 0.5 <= answer[k] <= 500}
        if answer.get("recipe") in catalog.load() and answer["recipe"] != "outline":
            values = ask.keep_valid(answer["recipe"], {**out, **(answer.get("values") if isinstance(answer.get("values"), dict) else {})})
            return {"recipe": answer["recipe"], "values": values, "by": "model"}
        return {"values": out, "by": "model"} if out else {}

    # ---- the workshop
    def check(self, piece) -> dict:
        kept = self.store.last_check(piece["id"], piece["digest"])
        heat = self.folder / "files" / piece["id"] / f"heat-{piece['digest']}.bin"
        if kept is None or (kept.get("heat") and not heat.is_file()):
            heat.parent.mkdir(parents=True, exist_ok=True)
            for old in heat.parent.glob("heat-*.bin"):
                old.unlink(missing_ok=True)
            kept = self.workers.call("check", {**self._job(piece), "about": f"{piece['asked']} {piece['title']}", "out": str(heat)})
            self.store.keep_check(piece["id"], piece["digest"], kept)
        return kept

    def fixes_as_changes(self, piece, report) -> list[dict]:
        """The best fix of every remark, as changes of a proposal."""
        changes, taken = [], set()
        for remark in report["remarks"]:
            for one in [f for f in remark["fixes"] if f.get("changes")][:1]:
                for change in one["changes"]:
                    if change["path"] not in taken:
                        taken.add(change["path"])
                        changes.append({"path": change["path"], "after": change["after"], "reason": remark["es"]})
        return changes

    def fit_test(self, piece, zone=None, clearances=None) -> dict:
        ident = uuid.uuid4().hex[:12]
        if not zone:
            head = _head(self.view(piece["recipe"], piece["params"], piece["own_setup"], piece["orient"])[0])
            if not head["critical"]:
                raise PieceError("Esta pieza no tiene que encajar con nada", "This piece does not have to fit anything")
            zone = head["critical"][0]["id"]
        made = self.workers.call("test", {**self._job(piece), "zone": zone, "clearances": clearances, "folder": str(self.folder / "tests" / ident)})
        self.store.keep_test(ident, piece["id"], zone, made["kind"], piece["setup"], made)
        return {**self.store.test(ident), "files": {n: f"/api/pieces/tests/{ident}/{n}" for n in ("test.stl", "test.3mf")}, "folder": str(self.folder / "tests" / ident)}

    def fit_result(self, test=None, mark=None, kind=None, clearance=None, setup=None) -> dict:
        if test:
            row = self.store.test(test)
            if mark in ("tight", "loose"):
                values = sorted(s["clearance"] for s in row["samples"])
                step = values[1] - values[0] if len(values) > 1 else 0.1
                again = [round(values[-1] + step * (i + 1), 2) for i in range(len(values))] if mark == "tight" else [round(max(0.0, values[0] - step * (i + 1)), 2) for i in range(len(values))][::-1]
                self.store.choose(test, {"mark": mark})
                return {"ok": True, "again": sorted(set(again)), "zone": row["zone"], "piece_id": row["piece_id"], "test": self.fit_test(self.store.get(row["piece_id"]), row["zone"], sorted(set(again))) if row["piece_id"] else None}
            sample = next((s for s in row["samples"] if str(s["mark"]).lstrip("0") == str(mark or "").lstrip("0")), None)
            if sample is None:
                raise ValueError(f"mark must be one of {', '.join(s['mark'] for s in row['samples'])}, tight or loose")
            self.store.choose(test, sample)
            kept = self.store.keep_fit(row["setup"], row["kind"], sample["clearance"], test)
            if self.studio is not None:
                self.studio.told_fit(row["setup"], row["kind"], sample["clearance"], self.material_name(row["setup"]["material"]))
        else:
            if kind is None or clearance is None:
                raise ValueError("Give a test and its mark, or kind and clearance")
            kept = self.store.keep_fit(fit.clean_setup(setup, self.store.default_setup()), kind, clearance)
        return {"ok": True, "kept": kept, "fits": self.store.fits()}


def _bounds(path):
    import numpy as np

    data = path.read_bytes()
    tri = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("t", "<f4", (3, 3)), ("a", "<u2")]), offset=84)["t"].reshape(-1, 3)
    return [round(float(v), 2) for v in tri.max(axis=0) - tri.min(axis=0)]


def _head(blob) -> dict:
    size = int.from_bytes(blob[:4], "little")
    return json.loads(blob[4:4 + size])


def public_catalog(recipe=None, q="") -> dict:
    found = catalog.load()
    if recipe:
        return {"recipe": catalog.get(recipe).public()}
    rows = [found[i] for i, _s in ask.match(q)][:8] if q else list(found.values())
    return {"categories": [{"id": c, "es": es, "en": en} for c, es, en in catalog.CATEGORIES], "recipes": [{"id": r.id, "category": r.category, "es": r.es, "en": r.en, "params": [p.name for p in r.params if p.kind != "data"]} for r in rows]}


def execute(pieces: Pieces, name: str, args: dict) -> dict:
    """An agent's call."""
    store = pieces.store
    if name == "piece_catalog":
        return public_catalog(args.get("recipe"), args.get("q") or "")
    if name == "piece_from_text":
        return pieces.from_text(args["text"], args.get("title") or "", _origin(args.get("origin"), args.get("origin_title")), args.get("model", True))
    if name == "piece_from_photo":
        path = Path(str(args["path"])).expanduser()
        if not path.is_absolute() or not path.is_file():
            raise ValueError(f"The file does not exist: {path}")
        found = pieces.from_photo(path.read_bytes(), kind=args.get("kind", "part"), reference=args.get("reference", "auto"), points=args.get("points"), known_mm=args.get("known_mm"), complete=args.get("complete", "no"), thick=args.get("thick"), whole_mm=args.get("whole_mm"))
        values = {**found["values"], **({"thick": args["thick"]} if args.get("thick") and found["recipe"] == "outline" else {})}
        piece = store.create(found["recipe"], values, title=args.get("title") or path.stem.replace("_", " "), origin=_origin(args.get("origin"), args.get("origin_title")))
        seen = {k: v for k, v in (found.get("seen") or {}).items() if k not in ("contour", "holes_px", "reference_px")}
        return {"ok": True, "piece": pieces.shown(piece), "questions": ask.questions(found["recipe"], values), "seen": seen}
    if name == "piece_create":
        pieces.view(args["recipe"], args.get("params"), args.get("setup"))          # refused now if it cannot be built
        return {"ok": True, "piece": pieces.shown(store.create(args["recipe"], args.get("params"), title=args.get("title") or "", setup=args.get("setup"), origin=_origin(args.get("origin"), args.get("origin_title"))))}
    if name == "piece_list":
        return {"pieces": [pieces.shown(p, full=False) for p in store.list(args.get("q") or "", args.get("limit") or 40)]}
    if name == "piece_fit_result":
        return pieces.fit_result(args.get("test"), args.get("mark"), args.get("kind"), args.get("clearance"), args.get("setup"))
    piece = store.get(args["id"])
    if name == "piece_get":
        made = pieces.files(piece)
        head = _head(pieces.view(piece["recipe"], piece["params"], piece["own_setup"], piece["orient"])[0])
        out = {**pieces.shown(piece), **{k: head[k] for k in ("critical", "fits", "hardware", "notes", "facts")}, "bodies": made["bodies"], "ok": True}
        if args.get("image"):
            out["_image"] = {"data": base64.b64encode((Path(made["folder"]) / "picture.png").read_bytes()).decode("ascii"), "mime": "image/png"}
        return out
    if name == "piece_set":
        if args.get("undo") or args.get("redo"):
            return {"ok": True, "piece": pieces.shown(store.move(piece["id"], -1 if args.get("undo") else 1))}
        if args.get("propose"):
            changes = [{"path": f"{group}/{key}", "after": value, "reason": args.get("reason") or ""} for group in ("params", "setup", "orient") for key, value in (args.get(group) or {}).items()]
            if pieces.propose is None:
                raise ValueError("Proposals need the studio")
            pieces.view(piece["recipe"], {**piece["params"], **(args.get("params") or {})}, {**piece["own_setup"], **(args.get("setup") or {})}, piece["orient"])
            return {"ok": True, "applied": False, "proposal": pieces.propose(piece["id"], changes, args.get("reason") or "Cambios en la pieza", "")}
        if args.get("params") or args.get("setup") or args.get("orient"):
            merged = {k: v for k, v in {**piece["params"], **(args.get("params") or {})}.items() if v is not None}
            pieces.view(piece["recipe"], merged, {k: v for k, v in {**piece["own_setup"], **(args.get("setup") or {})}.items() if v is not None}, {**piece["orient"], **(args.get("orient") or {})})
            piece = store.change(piece["id"], params=args.get("params"), setup=args.get("setup"), orient=args.get("orient"), note=args.get("reason") or "")
        if args.get("title"):
            piece = store.describe(piece["id"], title=args["title"])
        return {"ok": True, "piece": pieces.shown(piece)}
    if name == "piece_check":
        report = pieces.check(piece)
        out = {"ok": True, "id": piece["id"], **{k: v for k, v in report.items() if k != "heat"}}
        if args.get("apply") == "propose":
            changes = pieces.fixes_as_changes(piece, report)
            if changes and pieces.propose is not None:
                out["proposal"] = pieces.propose(piece["id"], changes, "Lo que cambiaría un taller", "")
        return out
    if name == "piece_finish":
        out = {"ok": True, "id": piece["id"]}
        if args.get("library", True) or args.get("send", "no") != "no":
            out["library"] = pieces.go("library", piece)
        if args.get("place"):
            out["place"] = pieces.go("settle", store.get(piece["id"]), {"location": args["place"]})["place"]
        if args.get("label", "no") != "no":
            out["label"] = pieces.go("label", store.get(piece["id"]), {"style": args["label"]})
        if args.get("send", "no") != "no":
            out["sent"] = pieces.go(args["send"], store.get(piece["id"]), {"copies": args.get("copies") or 1})
        return out
    if name == "piece_fit_test":
        return {"ok": True, **pieces.fit_test(piece, args.get("zone"), args.get("clearances"))}
    raise LookupError("Unknown piece tool")


def _origin(value, title=""):
    if not value:
        return None
    if isinstance(value, str) and title:
        value = {"uri": value, "title": title}
    if isinstance(value, dict):
        return {k: str(v)[:400] for k, v in value.items() if k in ("uri", "title") and v}
    return {"uri": str(value)[:400]}


def _told(error) -> HTTPException:
    """The answer to a request that cannot be done, in both languages and naming the dimension."""
    if isinstance(error, (PieceError, photo.PhotoError)):
        return HTTPException(422, {"es": error.es, "en": error.en, "param": getattr(error, "param", "")})
    if isinstance(error, LookupError):
        return HTTPException(404, {"es": str(error).strip("'\""), "en": str(error).strip("'\""), "param": ""})
    if isinstance(error, WorkerError):
        return HTTPException(503, {"es": "El motor CAD no arranca", "en": "The CAD kernel does not start", "param": ""})
    return HTTPException(400, {"es": str(error), "en": str(error), "param": ""})


KNOWN = (PieceError, photo.PhotoError, LookupError, ValueError, TypeError, KeyError, WorkerError)


def install_routes(app, pieces: Pieces, unlock=lambda request, response: response):
    """The page at ``/piezas/`` and ``/api/pieces``. ``unlock`` gives the page its session, as Heron's own first page has it."""
    store = pieces.store

    async def do(work, *args, **kwargs):
        try:
            return await run_in_threadpool(work, *args, **kwargs)
        except KNOWN as error:
            raise _told(error) from error

    @app.get("/api/pieces/catalog")
    def pieces_catalog():
        found = catalog.load()
        return {"categories": [{"id": c, "es": es, "en": en} for c, es, en in catalog.CATEGORIES], "recipes": [r.public() for r in found.values()], "setup": store.default_setup(),
                "materials": [{"id": k, "name": m["name"], "heat": m["heat"]} for k, m in fit.MATERIALS.items()], "paces": [{"id": k, "es": p["es"], "en": p["en"]} for k, p in fit.PACE.items()],
                "kinds": {k: {"es": v[0], "en": v[1]} for k, v in fit.KINDS.items()}, "references": [{"id": k, "es": v[0], "en": v[1]} for k, v in photo.REFERENCES.items()], "fits": store.fits(), "printers": sorted(({f["printer"] for f in store.fits()} | {store.default_setup()["printer"]}) - {""}),
                "goes": {} if pieces.studio is None else {"library": True, "slicer": True, "label": True, "settle": True, "queue": pieces.studio.has("print_queue_add")}}

    @app.get("/api/pieces/printers")
    def printers():
        return {"printers": pieces.studio.printers() if pieces.studio is not None else []}

    @app.post("/api/pieces/warm")
    async def warm():
        threading.Thread(target=lambda: _quiet(pieces.workers.call, "warm", {}), daemon=True).start()
        return {"ok": True}

    @app.post("/api/pieces/ask")
    async def understand(body: dict):
        found = await do(pieces.understand, str(body.get("text") or "")[:1500], body.get("model", True) is not False)
        return {**found, "title": pieces.name(body.get("text") or "", found["recipe"]) if found["recipe"] else ""}

    @app.post("/api/pieces/view")
    async def view(body: dict):
        blob, _found = await do(pieces.view, body.get("recipe"), body.get("params"), body.get("setup"), body.get("orient"))
        return Response(blob, media_type="application/octet-stream", headers={"Cache-Control": "no-store"})

    @app.post("/api/pieces/photo")
    async def from_photo(file: UploadFile = File(...), options: str = Form("{}")):
        data = await file.read()
        if len(data) > 40_000_000:
            raise HTTPException(413, {"es": "La foto pesa más de 40 MB", "en": "The picture is over 40 MB", "param": ""})
        try:
            wanted = {k: v for k, v in json.loads(options).items() if k in ("kind", "reference", "points", "known_mm", "level", "pick", "complete", "vision", "thick", "whole_mm")}
        except (ValueError, AttributeError) as error:
            raise HTTPException(400, {"es": "Opciones no válidas", "en": "Invalid options", "param": ""}) from error
        return await do(pieces.from_photo, data, **wanted)

    @app.post("/api/pieces/photo/complete")
    async def complete(body: dict):
        return await do(photo.complete, body["shape"], body.get("axis") or "auto", body.get("whole_mm"))

    @app.get("/api/pieces/setup")
    def setup():
        return {"setup": store.default_setup(), "fits": store.fits()}

    @app.put("/api/pieces/setup")
    async def save_setup(body: dict):
        return {"setup": await do(store.save_setup, body), "fits": store.fits()}

    @app.post("/api/pieces/fits")
    async def keep_fit(body: dict):
        return await do(pieces.fit_result, body.get("test"), body.get("mark"), body.get("kind"), body.get("clearance"), body.get("setup"))

    @app.delete("/api/pieces/fits/{ident}")
    def forget_fit(ident: int):
        return {"ok": store.forget_fit(ident), "fits": store.fits()}

    @app.get("/api/pieces/tests/{ident}/{name}")
    def test_file(ident: str, name: str):
        path = pieces.folder / "tests" / ident / name
        if not re.fullmatch(r"[a-f0-9]{12}", ident) or name not in ("test.stl", "test.3mf", "test.bin") or not path.is_file():
            raise HTTPException(404, {"es": "Esa prueba ya no está", "en": "That test is gone", "param": ""})
        return FileResponse(path, filename=None if name == "test.bin" else name, media_type="application/octet-stream")

    @app.get("/api/pieces")
    async def pieces_list(q: str = "", limit: int = 200):
        return {"pieces": [pieces.shown(p, full=False) for p in await do(store.list, q, min(max(limit, 1), 500))]}

    @app.post("/api/pieces")
    async def create(body: dict):
        piece = await do(lambda: store.create(body.get("recipe"), body.get("params"), title=body.get("title") or "", asked=body.get("asked") or "", setup=body.get("setup"), origin=_origin(body.get("origin")), orient=body.get("orient")))
        return pieces.shown(piece)

    @app.get("/api/pieces/{ident}")
    async def one(ident: str):
        return pieces.shown(await do(store.get, ident))

    @app.patch("/api/pieces/{ident}")
    async def change(ident: str, body: dict):
        def work():
            if any(k in body for k in ("title", "origin", "place")):
                store.describe(ident, title=body.get("title"), origin=_origin(body.get("origin")), place=body.get("place"))
            if any(k in body for k in ("params", "setup", "orient")):
                store.change(ident, params=body.get("params"), setup=body.get("setup"), orient=body.get("orient"), note=body.get("note") or "", replace=bool(body.get("replace")))
            return pieces.shown(store.get(ident))
        return await do(work)

    @app.post("/api/pieces/{ident}/{action}")
    async def act(ident: str, action: str, request: Request):
        body = await request.json() if int(request.headers.get("content-length") or 0) else {}

        def work():
            if action in ("undo", "redo"):
                return pieces.shown(store.move(ident, -1 if action == "undo" else 1))
            if action == "copy":
                return pieces.shown(store.copy(ident))
            if action == "restore":
                store.remove(ident, back=True)
                return pieces.shown(store.get(ident))
            piece = store.get(ident)
            if action == "check":
                return pieces.check(piece)
            if action == "test":
                return pieces.fit_test(piece, body.get("zone"), body.get("clearances"))
            if action == "files":
                pieces.files(piece)
                return pieces.shown(piece)
            if action in GOES:
                return pieces.go(action, piece, body)
            if action == "propose":
                if pieces.propose is None:
                    raise ValueError("Proposals need the studio")
                return {"ok": True, "proposal": pieces.propose(ident, body.get("changes") or [], str(body.get("request") or "Cambios en la pieza")[:300], str(body.get("summary") or "")[:300])}
            raise LookupError(f"Unknown action {action}")
        return await do(work)

    @app.delete("/api/pieces/{ident}")
    async def remove(ident: str):
        await do(store.remove, ident)
        return {"ok": True}

    @app.get("/api/pieces/{ident}/heat")
    async def heat(ident: str):
        piece = await do(store.get, ident)
        path = pieces.folder / "files" / piece["id"] / f"heat-{piece['digest']}.bin"
        if not path.is_file():
            raise HTTPException(404, {"es": "Aún no se ha calculado", "en": "Not computed yet", "param": ""})
        return Response(path.read_bytes(), media_type="application/octet-stream", headers={"Cache-Control": "no-store"})

    @app.get("/api/pieces/{ident}/files/{name}")
    async def file(ident: str, name: str):
        piece = await do(store.get, ident)
        made = await do(pieces.files, piece)
        if name not in made["files"]:
            raise HTTPException(404, {"es": "Ese archivo no es de esta pieza", "en": "That file is not of this piece", "param": ""})
        path = Path(made["folder"]) / name
        if name == "picture.png":
            return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, max-age=31536000"})
        stem = re.sub(r"[^\w\- ]+", "", piece["title"]).strip()[:60] or "pieza"
        label = {"whole.stl": "", "part.step": "", "plate.3mf": ""}.get(name, "-" + Path(name).stem) if len(made["bodies"]) > 1 or name != "main.stl" else ""
        media = {".stl": "model/stl", ".step": "model/step", ".3mf": "model/3mf"}[path.suffix]
        return FileResponse(path, filename=f"{stem}{label}{path.suffix}", media_type=media)

    # ---- the page
    @app.get("/api/pieces-ui/samples/{name}")
    async def sample(name: str):
        ident = name.removesuffix(".webp")
        if ident not in catalog.load():
            raise HTTPException(404, "Unknown recipe")
        path = UI / "samples" / f"{ident}.webp"
        if not path.is_file():
            path = pieces.folder / "samples" / f"{ident}.webp"
            if not path.is_file():
                path.parent.mkdir(parents=True, exist_ok=True)
                await do(pieces.workers.call, "sample", {"recipe": ident, "out": str(path)})
        return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/piezas")
    @app.get("/piezas/")
    def page(request: Request):
        return unlock(request, HTMLResponse((UI / "index.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"}))

    app.mount("/pieces-ui", StaticFiles(directory=UI, check_dir=False), name="pieces-ui")


def _quiet(work, *args):
    try:
        work(*args)
    except Exception as error:  # noqa: BLE001 - warming up is a favour
        log.info("the CAD kernel did not warm up: %s", error)
