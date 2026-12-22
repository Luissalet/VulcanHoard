"""The bench: the queue, the beds, the printers and what came of it. Everything the page and the tools do goes through here."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Callable

from ..hoard_link import atomic, fam_notify, family
from . import cost, estimate, filament, lessons, packing, plan, shape, shelf, slicing
from .db import Database, dumps, new_id
from .links import KINDS, Away, connect
from .plastics import PLASTICS, about, colour, name_of, plastic
from .presence import Presence, clean as clean_presence, stamp
from .said import in_spanish

log = logging.getLogger("vulcan.print")
OPEN = ("planned", "ready")                                   # beds still to start
RUNNING = ("printing", "paused")
WAITING = ("finished", "failed")                              # over, still on the printer
SETTINGS = {"layer_mm": (0.04, 1.2), "walls": (0, 20), "infill_pct": (0, 100), "top_layers": (0, 50), "bottom_layers": (0, 50), "brim_mm": (0, 40), "raft_layers": (0, 10), "support_gap_mm": (0, 2),
            "support_angle": (0, 90), "nozzle_c": (150, 350), "bed_c": (0, 130), "speed_pct": (10, 200), "first_layer_speed_pct": (10, 200), "fan_pct": (0, 100), "retract_mm": (0, 15)}
WHOLE = {"walls", "infill_pct", "top_layers", "bottom_layers", "raft_layers", "nozzle_c", "bed_c", "speed_pct", "first_layer_speed_pct", "fan_pct"}
FLAGS = ("supports", "dry")


def clean_settings(values: dict[str, Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in (values or {}).items():
        if value is None or value == "":
            continue
        if key == "brim" and isinstance(value, bool):                      # the recipe of a model says yes or no
            out["brim_mm"] = 5.0 if value else 0
        elif key in FLAGS:
            out[key] = bool(value)
        elif key == "support_type":
            if value not in ("tree", "normal"):
                raise ValueError("support_type is tree or normal.")
            out[key] = value
        elif key in SETTINGS:
            low, high = SETTINGS[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{key} goes from {low:g} to {high:g}.")
            out[key] = int(round(value)) if key in WHOLE else round(float(value), 3)
        elif key in ("material", "colour", "slicer", "printer", "nozzle_mm", "orientation", "note", "project_path"):
            continue                                                       # a print_recipe carries them too; they go elsewhere
        else:
            raise ValueError(f"Unknown setting '{key}'. Use: {', '.join([*SETTINGS, *FLAGS, 'support_type'])}.")
    return out


class Bench:
    def __init__(self, data_dir: str | Path, *, clock: Callable[[], float] = time.time, call=None, emit=None, notify=None, library: Callable[[], Path] | None = None,
                 executable: Callable[[], str | None] | None = None, presets: slicing.Presets | None = None, background: bool = True, url: str = ""):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db = Database(self.data_dir / "prints.db")
        self.clock, self.url = clock, url
        self.call, self.emit, self.notify = call or family.call, emit or family.emit, notify or fam_notify.notify
        self.library, self._executable, self._presets = library, executable or (lambda: None), presets
        self._results: tuple[Any, list[dict[str, Any]]] = (None, [])
        self.stock = filament.Stock(self.db, lambda *a, **k: self.call(*a, **k), clock)
        self.lock = threading.RLock()
        self.links: dict[str, Any] = {}
        self.states: dict[str, dict[str, Any]] = {}
        self.version, self.planning, self._dirty, self._stop = 1, False, threading.Event(), threading.Event()
        self._shapes: dict[str, dict[str, Any]] = {}
        self._threads: list[threading.Thread] = []
        self.slicing: dict[str, dict[str, Any]] = {}
        if background:
            for name, work in (("plan", self._plan_loop), ("watch", self._watch_loop)):
                thread = threading.Thread(target=work, name=f"vulcan-print-{name}", daemon=True)
                thread.start()
                self._threads.append(thread)

    def close(self) -> None:
        self._stop.set()
        self._dirty.set()
        for thread in self._threads:
            thread.join(timeout=20)
        for link in self.links.values():
            link.close()
        self.db.close()

    def touch(self, replan: bool = False) -> None:
        with self.lock:
            self.version += 1
        if replan:
            self._dirty.set()

    # ================================================================ preferences
    def preferences(self) -> dict[str, Any]:
        return {"presence": clean_presence(self.db.setting("presence")), "money": cost.clean(self.db.setting("money")), "material": self.db.setting("material", "PLA"),
                "automatic": self.db.setting("automatic", True)}

    def set_preferences(self, values: dict[str, Any]) -> dict[str, Any]:
        checked = {}
        if values.get("presence") is not None:
            checked["presence"] = clean_presence({**self.preferences()["presence"], **values["presence"]})
        if values.get("money") is not None:
            checked["money"] = cost.clean({**self.preferences()["money"], **values["money"]})
        if values.get("material") is not None:
            checked["material"] = plastic(values["material"])
        if values.get("automatic") is not None:
            checked["automatic"] = bool(values["automatic"])
        for key, value in checked.items():
            self.db.keep_setting(key, value)
        self.touch(replan="presence" in checked)
        return self.preferences()

    def presence(self) -> Presence:
        return Presence(self.preferences()["presence"], start=self.clock())

    # ================================================================ printers
    def printers(self) -> list[dict[str, Any]]:
        return [{**json.loads(r["data"]), "id": r["id"]} for r in self.db.query("SELECT * FROM printers ORDER BY position, created_at")]

    def printer(self, ident: str) -> dict[str, Any]:
        for p in self.printers():
            if p["id"] == ident or p["name"].casefold() == str(ident).casefold():
                return p
        raise LookupError(f"There is no printer '{ident}'.")

    def save_printer(self, values: dict[str, Any]) -> dict[str, Any]:
        old = self.printer(values["id"]) if values.get("id") else {}
        data = {**{"name": "", "bed": [220, 220, 220], "nozzle_mm": 0.4, "slots": 1, "materials": ["PLA", "PETG", "TPU"], "speed": "normal", "enabled": True, "loaded": [], "link": {"kind": "by_hand"}, "watts": 120,
                   "price": 400, "life_h": 4000, "upkeep_h": 0.03}, **{k: v for k, v in old.items() if k != "id"}}
        numbers = {"nozzle_mm": (0.1, 2), "watts": (0, 5000), "price": (0, 100000), "life_h": (100, 100000), "upkeep_h": (0, 100), "gap": (0, 50), "edge": (0, 50), "change_s": (0, 1800), "purge_factor": (0, 3), "tower_mm": (0, 120)}
        for key, value in values.items():
            if key == "id" or value is None:
                continue
            if key == "name":
                data["name"] = str(value).strip()[:80]
            elif key == "bed":
                size = [float(v) for v in value]
                if len(size) != 3 or not all(30 <= v <= 2000 for v in size):
                    raise ValueError("bed is [width, depth, height] in millimetres.")
                data["bed"] = size
            elif key in numbers:
                low, high = numbers[key]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                    raise ValueError(f"{key} goes from {low:g} to {high:g}.")
                data[key] = float(value)
            elif key == "slots":
                if not 1 <= int(value) <= 32:
                    raise ValueError("slots goes from 1 to 32.")
                data["slots"] = int(value)
            elif key == "materials":
                data["materials"] = list(dict.fromkeys(plastic(m) for m in value))
            elif key == "speed":
                if value not in estimate.SPEEDS:
                    raise ValueError(f"speed is one of: {', '.join(estimate.SPEEDS)}.")
                data["speed"] = value
            elif key in ("enabled", "round", "by_hand_change"):
                data[key] = bool(value)
            elif key == "quiet":
                data["quiet"] = clean_presence({"week": {d: value for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}})["week"]["mon"] if value else []
            elif key == "blocked":
                data["blocked"] = [[float(v) for v in b] for b in value]
            elif key == "loaded":
                data["loaded"] = self._loaded(value, int(values.get("slots") or data["slots"]))
            elif key == "link":
                kept = data.get("link") or {}
                link = {k: v for k, v in dict(value).items() if v not in (None, "")}
                if link.get("kind") not in KINDS:
                    raise ValueError(f"The connection is one of: {', '.join(KINDS)}.")
                for secret in ("key", "password"):                         # the page never gets them back: an empty one keeps what there is
                    if kept.get("kind") == link["kind"] and secret not in link and kept.get(secret) and not value.get("forget"):
                        link[secret] = kept[secret]
                link.pop("forget", None)
                data["link"] = link
            elif key == "profile":
                data["profile"] = {k: v for k, v in dict(value).items() if k in ("slicer", "machine", "process", "filaments", "plate", "version", "purge_factor")} or None
            elif key in ("defaults", "speeds"):
                data[key] = {k: v for k, v in dict(value).items() if isinstance(v, (int, float))}
            elif key == "model":
                data["model"] = str(value)[:80]
            else:
                raise ValueError(f"Unknown field '{key}' for a printer.")
        if not data["name"]:
            raise ValueError("Give the printer a name.")
        if any(p["name"].casefold() == data["name"].casefold() and p["id"] != old.get("id") for p in self.printers()):
            raise ValueError(f"There is already a printer called {data['name']}.")
        if data["link"]["kind"] not in ("by_hand", "simulated"):
            connect({**data, "id": old.get("id") or "-"}).close()          # a wrong address is refused now, not when printing
        if values.get("profile") and "defaults" not in values:
            data["defaults"] = self._profile_defaults(data["profile"])
        now, ident = self.clock(), old.get("id") or new_id()
        self.db.execute("INSERT INTO printers(id, position, data, created_at, updated_at) VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
                        (ident, now, dumps(data), now, now))
        with self.lock:
            link = self.links.pop(ident, None)
        if link:
            link.close()
        self.touch(replan=True)
        return self.printer(ident)

    def _loaded(self, value: Any, slots: int) -> list[dict[str, Any]]:
        out = []
        for n, row in enumerate(value or [], 1):
            if not row:
                continue
            row = {"spool": row} if isinstance(row, str) else dict(row)
            spool = self.stock.get(row["spool"]) if row.get("spool") else None
            if row.get("spool") and spool is None:
                raise LookupError("That spool is not here.")
            slot = int(row.get("slot") or n)
            if not 1 <= slot <= slots:
                raise ValueError(f"This printer has {slots} slot{'s' if slots > 1 else ''}.")
            out.append({"slot": slot, "spool": spool["id"] if spool else None, "material": spool["material"] if spool else plastic(row.get("material")), "colour": spool.get("colour") if spool else colour(row.get("colour"))})
        return sorted(out, key=lambda r: r["slot"])

    def _profile_defaults(self, profile: dict[str, Any] | None) -> dict[str, Any]:
        try:
            process = self.presets().resolve(profile["process"], "process")
        except (ValueError, KeyError, TypeError):
            return {}
        found = {"walls": slicing._number(process.get("wall_loops")), "infill_pct": slicing._number(process.get("sparse_infill_density")), "layer_mm": slicing._number(process.get("layer_height"))}
        return {k: v for k, v in found.items() if v}

    def remove_printer(self, ident: str) -> dict[str, Any]:
        printer = self.printer(ident)
        if self.db.one("SELECT 1 FROM beds WHERE printer_id = ? AND status IN ('printing','paused')", (printer["id"],)):
            raise ValueError(f"{printer['name']} is printing.")
        if self.db.one("SELECT 1 FROM beds WHERE printer_id = ? AND status IN ('finished','failed')", (printer["id"],)):
            raise ValueError(f"{printer['name']} still has a bed on it: say first how it came out.")   # without its printer nobody could, and its pieces would never come back
        self.remember({"es": f"Quitar {printer['name']}", "en": f"Remove {printer['name']}"})
        with self.db.tx():
            self.db.execute("DELETE FROM beds WHERE printer_id = ? AND status IN ('planned','ready')", (printer["id"],))
            self.db.execute("DELETE FROM printers WHERE id = ?", (printer["id"],))
        self.touch(replan=True)
        return {"ok": True, "removed": printer["name"]}

    def link(self, printer: dict[str, Any]):
        with self.lock:
            if printer["id"] not in self.links:
                self.links[printer["id"]] = connect(printer, self.clock)
            return self.links[printer["id"]]

    def executable(self) -> str | None:
        return self._executable()

    def presets(self) -> slicing.Presets:
        if self._presets is None:
            self._presets = slicing.Presets(executable=self.executable())
        return self._presets

    def known_printers(self) -> list[dict[str, Any]]:
        """The printers set up in the slicer of this computer, to declare one without typing."""
        mine = {(p.get("profile") or {}).get("machine") for p in self.printers()}
        return [{**p, "declared": p["name"] in mine} for p in slicing.known_printers(self.presets())]

    # ================================================================ pieces of the queue
    def _facts(self, sha: str) -> dict[str, Any]:
        if sha not in self._shapes:
            row = self.db.one("SELECT facts FROM shapes WHERE sha256 = ?", (sha,))
            if row is None:
                raise LookupError("The measures of that piece are gone.")
            self._shapes[sha] = json.loads(row["facts"])
        return self._shapes[sha]

    def _keep_file(self, path: Path) -> tuple[str, Path]:
        with path.open("rb") as stream:
            sha = hashlib.file_digest(stream, "sha256").hexdigest()
        target = self.data_dir / "pieces" / f"{sha[:20]}{path.suffix.lower()}"
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_suffix(target.suffix + ".part")
            shutil.copyfile(path, part)
            atomic.replace_with_retry(part, target)
        return sha, target

    def source(self, *, path: str = "", uri: str = "", model: int | None = None) -> dict[str, Any]:
        """The file behind what somebody names: a path, a library model or a thing of another app."""
        uri = (uri or "").strip()
        if model:
            uri = f"hoard://vulcan/model/{int(model)}"
        if path:
            file = Path(str(path).strip().strip('"')).expanduser()
            if not file.is_absolute() or not file.is_file():
                raise ValueError(f"The file does not exist: {path}")
            return {"path": file, "uri": uri, "title": shape.title_of(file)}
        found = shelf.model_of(uri)
        if found and self.library is not None:
            row = shelf.model(self.library(), found)
            if row is None:
                raise LookupError(f"Model {found} is not in the library, or its file is gone.")
            return {"path": row["path"], "uri": f"hoard://vulcan/model/{found}", "title": row["name"], "recipe": row["recipe"]}
        if uri.startswith("hoard://"):
            from ..hoard_link._hubclient import fetch
            from urllib.parse import quote

            _, body = fetch(f"{family._hub()}/api/things/material?uri={quote(uri, safe='')}&type=mesh/3mf,mesh/stl,mesh/obj,print/gcode", headers=family._headers(), timeout=60) or (None, None)
            if isinstance(body, dict) and body.get("ok") and body.get("path") and Path(body["path"]).is_file():
                return {"path": Path(body["path"]), "uri": uri, "title": body.get("title") or shape.title_of(Path(body["path"]))}
            raise LookupError(f"No printable file came out of {uri}.")
        raise ValueError("Say what to print: an absolute path, a library model or a hoard:// address.")

    def measure(self, path: Path) -> tuple[str, Path, str, dict[str, Any]]:
        suffix = Path(path).suffix.lower()
        if suffix not in shape.MESHES + shape.GCODE:
            raise ValueError(f"'{suffix or path}' cannot be printed: use STL, 3MF, OBJ, GLB or a G-code already sliced.")
        sha, kept = self._keep_file(Path(path))
        kind = "gcode" if suffix in shape.GCODE else "mesh"
        row = self.db.one("SELECT facts FROM shapes WHERE sha256 = ?", (sha,))
        if row is None:
            facts = shape.read_gcode(kept) if kind == "gcode" else shape.read(kept)
            self.db.execute("INSERT OR REPLACE INTO shapes(sha256, facts) VALUES (?, ?)", (sha, dumps(facts)))
        return sha, kept, kind, self._facts(sha)

    def add(self, *, path: str = "", uri: str = "", model: int | None = None, title: str = "", copies: int = 1, due: Any = None, priority: int = 0, material: str | None = None, colours: list[Any] | None = None,
            settings: dict[str, Any] | None = None, note: str = "", printers: list[str] | None = None, again: bool = False) -> dict[str, Any]:
        """Put a piece in the queue. The same file with the same wishes adds copies to the line that is already there."""
        if not 1 <= int(copies) <= 500:
            raise ValueError("copies goes from 1 to 500.")
        source = self.source(path=path, uri=uri, model=model)
        sha, kept, kind, facts = self.measure(source["path"])
        recipe = source.get("recipe") or {}                                  # how it came out well the last time
        if not material and str(recipe.get("material") or "").upper() in PLASTICS:
            material = recipe["material"]
        data = {"colours": [colour(c) for c in colours or []], "settings": {**clean_settings({k: recipe.get(k) for k in shelf.KEPT}), **clean_settings(settings)}, "note": note.strip()[:600], "printers": [self.printer(p)["id"] for p in printers or []], "source": str(source["path"])}
        chosen = plastic(material or (facts["filaments"][0].get("material") if kind == "gcode" and facts.get("filaments") else None), self.preferences()["material"])
        when = None if due in (None, "") else stamp(due)
        now = self.clock()
        if not again:
            for row in self.db.query("SELECT * FROM items WHERE sha256 = ? AND status = 'queued' AND material = ? AND priority = ?", (sha, chosen, priority)):
                same = json.loads(row["data"])
                if all(same.get(k) == data[k] for k in ("colours", "settings", "printers")) and row["due"] == when:
                    self.remember({"es": f"Añadir {copies} de {row['title']}", "en": f"Add {copies} of {row['title']}"})
                    self.db.execute("UPDATE items SET copies = copies + ?, updated_at = ? WHERE id = ?", (copies, now, row["id"]))
                    self.touch(replan=True)
                    return self.item(row["id"])
        self.remember({"es": f"Añadir {title or source['title']}", "en": f"Add {title or source['title']}"})
        ident = new_id()
        self.db.execute("INSERT INTO items(id, title, uri, origin, path, sha256, kind, copies, done, due, priority, material, data, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,0,?,?,?,?,'queued',?,?)",
                        (ident, (title or source["title"]).strip()[:160], source["uri"], self._origin(source["uri"]), str(kept), sha, kind, int(copies), when, max(-1, min(2, int(priority))), chosen, dumps(data), now, now))
        self.touch(replan=True)
        return self.item(ident)

    @staticmethod
    def _origin(uri: str) -> str:
        found = re.match(r"hoard://([a-z0-9_-]+)/", uri or "")
        return found[1] if found else ""

    def _item(self, row, *, whole: bool = False) -> dict[str, Any]:
        data, facts = json.loads(row["data"]), self._facts(row["sha256"])
        busy = {r["status"]: r["n"] for r in self.db.query("SELECT b.status, COUNT(*) AS n FROM placements p JOIN beds b ON b.id = p.bed_id WHERE p.item_id = ? AND p.result IS NULL GROUP BY b.status", (row["id"],))}
        running = sum(busy.get(s, 0) for s in (*RUNNING, *WAITING))
        out = {"id": row["id"], "uri": f"hoard://vulcan/print-item/{row['id']}", "title": row["title"], "source_uri": row["uri"], "origin": row["origin"], "kind": row["kind"], "copies": row["copies"], "done": row["done"],
               "pending": max(0, row["copies"] - row["done"] - running) if row["status"] == "queued" else 0, "printing": running, "due": row["due"], "priority": row["priority"], "material": row["material"], "status": row["status"],
               "sha256": row["sha256"], "created_at": row["created_at"], **{k: data.get(k) for k in ("colours", "settings", "note", "printers", "turn", "source")}}
        out["shape"] = facts if whole else None
        if not whole:
            out.pop("shape")
        return out

    def item(self, ident: str, *, whole: bool = False) -> dict[str, Any]:
        """One line of the queue with its figures and what to watch for."""
        row = self.db.one("SELECT * FROM items WHERE id = ?", (str(ident).removeprefix("hoard://vulcan/print-item/"),))
        if row is None:
            raise LookupError("That piece is not in the queue.")
        full = self._item(row, whole=True)
        figures = self.figures_of(full)
        out = {**full, "grams": figures["grams"], "seconds": figures["seconds"], "figures": figures, "warnings": self.warnings(full), "advice": self.advice(full)}
        if not whole:
            facts = full["shape"]
            out["size"] = facts.get("size")
            out["colours_shown"] = [{"slot": b["slot"], "colour": b["colour"], "name": dict(zip(("es", "en"), name_of(b["colour"])))} for b in self.bands(full)]
            out.pop("shape")
        return out

    def bands(self, item: dict[str, Any]) -> list[dict[str, Any]]:
        if item["kind"] == "gcode":
            return [{"slot": f["slot"], "colour": f["colour"], "share": 1.0, "z0": 0.0, "z1": item["shape"]["height"] or 1.0} for f in item["shape"]["filaments"]]
        return shape.colour_bands(item["shape"], item.get("colours"))

    def figures_of(self, item: dict[str, Any], printer: dict[str, Any] | None = None) -> dict[str, Any]:
        """What one copy alone takes, on the printer that would print it (or the first that can)."""
        if item["kind"] == "gcode":
            return {k: v for k, v in item["shape"].items() if k != "engine"}
        use = printer or next((p for p in self.printers() if p.get("enabled", True) and (not p.get("materials") or item["material"] in p["materials"])), None) or {"speed": "normal", "slots": 4}
        return estimate.bed(use, item["material"], estimate.settings_of(item, use)["layer_mm"], [{"item": item, "bands": self.bands(item)}], self.ratio(use, item["material"]))

    def warnings(self, item: dict[str, Any]) -> list[dict[str, str]]:
        if item["kind"] == "gcode":
            return []
        out = [w for w in shape.stable(item["shape"]) if not (w["code"] == "overhangs" and item["settings"].get("supports")) and not (w["code"] == "no_base" and item["settings"].get("brim_mm"))]
        if about(item["material"]).get("dry"):
            out.append({"code": "dry", "es": f"{item['material']} coge humedad: sécalo si lleva días fuera", "en": f"{item['material']} takes in moisture: dry it if it has been out for days"})
        return out

    def items(self, status: str = "queued") -> list[dict[str, Any]]:
        where = "" if status == "all" else " WHERE status = 'queued'" if status == "queued" else " WHERE status = ?"
        return [self._item(r, whole=True) for r in self.db.query(f"SELECT * FROM items{where} ORDER BY priority DESC, due IS NULL, due, created_at", () if status in ("all", "queued") else (status,))]

    def change(self, ident: str, values: dict[str, Any]) -> dict[str, Any]:
        """Change a line of the queue: ``title, copies, due, priority, material, colours, settings, note, printers, turn, status``."""
        now = self.item(ident)
        row = self.db.one("SELECT * FROM items WHERE id = ?", (now["id"],))
        data, fields = json.loads(row["data"]), {}
        for key, value in values.items():
            if key == "title" and str(value or "").strip():
                fields["title"] = str(value).strip()[:160]
            elif key == "copies":
                if not isinstance(value, int) or not 1 <= value <= 500 or value < row["done"]:
                    raise ValueError(f"copies goes from {max(1, row['done'])} to 500.")
                fields["copies"] = value
            elif key == "due":
                fields["due"] = None if value in (None, "") else stamp(value)
            elif key == "priority":
                fields["priority"] = max(-1, min(2, int(value or 0)))
            elif key == "material":
                fields["material"] = plastic(value)
            elif key == "colours":
                data["colours"] = [colour(c) for c in value or []]
            elif key == "settings":
                merged = {**data.get("settings", {}), **{k: v for k, v in (value or {}).items()}}
                data["settings"] = clean_settings(merged)
            elif key == "note":
                data["note"] = str(value or "").strip()[:600]
            elif key == "printers":
                data["printers"] = [self.printer(p)["id"] for p in value or []]
            elif key == "turn":
                data["turn"] = None if value is None else float(value) % 360
            elif key == "status":
                if value not in ("queued", "held", "removed"):
                    raise ValueError("status is queued, held or removed.")
                fields["status"] = value
            else:
                raise ValueError(f"Unknown field '{key}'.")
        self.remember({"es": f"Cambiar {row['title']}", "en": f"Change {row['title']}"})
        fields.update(data=dumps(data), updated_at=self.clock())
        with self.db.tx():
            self.db.execute(f"UPDATE items SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), row["id"]))
            if fields.get("status") in ("held", "removed") or {"material", "settings", "colours", "turn"} & set(values):
                for bed in self.db.query("SELECT DISTINCT b.id FROM beds b JOIN placements p ON p.bed_id = b.id WHERE p.item_id = ? AND b.status IN ('planned','ready')", (row["id"],)):
                    if fields.get("status") in ("held", "removed"):
                        self.db.execute("DELETE FROM placements WHERE bed_id = ? AND item_id = ?", (bed["id"], row["id"]))
                    self._refigure(bed["id"])
        self.touch(replan=True)
        return self.item(row["id"])

    def order(self, idents: list[str]) -> dict[str, Any]:
        """Put these first, in this order, by priority."""
        for ident in idents:
            self.item(ident)
        self.remember({"es": "Cambiar el orden", "en": "Change the order"})
        now = self.clock()
        for n, ident in enumerate(idents):
            self.db.execute("UPDATE items SET created_at = ?, updated_at = ? WHERE id = ?", (now - 1e6 + n, now, ident))
        self.touch(replan=True)
        return {"ok": True}

    # ================================================================ beds
    def ratio(self, printer: dict[str, Any], material: str) -> dict[str, float]:
        rows = self.db.query("SELECT kind, material, value, count FROM ratios WHERE printer_id = ?", (printer.get("id") or "-",))
        out = {}
        for kind in ("time", "grams"):
            own = [r for r in rows if r["kind"] == kind and r["material"] == material] or [r for r in rows if r["kind"] == kind]
            if own:
                n = sum(r["count"] for r in own)
                out[kind] = (1.0 + sum(r["value"] * r["count"] for r in own)) / (1 + n)          # one doubtful sample does not decide
        return out

    def learn_ratio(self, printer_id: str, material: str, kind: str, value: float) -> None:
        if not 0.2 < value < 5:
            return
        row = self.db.one("SELECT value, count FROM ratios WHERE printer_id = ? AND material = ? AND kind = ?", (printer_id, material, kind))
        count = min((row["count"] if row else 0) + 1, 12)
        value = value if row is None else row["value"] + (value - row["value"]) / count
        self.db.execute("INSERT OR REPLACE INTO ratios(printer_id, material, kind, value, count, updated_at) VALUES (?,?,?,?,?,?)", (printer_id, material, kind, value, count, self.clock()))

    def _beds(self, *statuses: str) -> list[dict[str, Any]]:
        marks = ",".join("?" * len(statuses))
        rows = self.db.query(f"SELECT * FROM beds WHERE status IN ({marks}) ORDER BY position", statuses)
        placed: dict[str, list] = {}
        for p in self.db.query(f"SELECT p.* FROM placements p JOIN beds b ON b.id = p.bed_id WHERE b.status IN ({marks}) ORDER BY p.rowid", statuses):
            placed.setdefault(p["bed_id"], []).append(dict(p))
        return [{**json.loads(r["data"]), **{k: r[k] for k in ("id", "printer_id", "position", "status", "started_at", "ended_at", "closed_at")}, "fixed": bool(r["fixed"]), "pieces": placed.get(r["id"], [])} for r in rows]

    def _bed(self, ident: str) -> dict[str, Any]:
        ident = str(ident).removeprefix("hoard://vulcan/print/")
        row = self.db.one("SELECT status FROM beds WHERE id = ?", (ident,))
        found = next((b for b in self._beds(row["status"]) if b["id"] == ident), None) if row else None
        if found is None:
            raise LookupError("That bed is not here any more: the plan has changed.")
        return found

    def _set_bed(self, ident: str, *, data: dict[str, Any] | None = None, **fields: Any) -> None:
        if data:
            row = self.db.one("SELECT data FROM beds WHERE id = ?", (ident,))
            fields["data"] = dumps({**json.loads(row["data"]), **data})
        fields["updated_at"] = self.clock()
        self.db.execute(f"UPDATE beds SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), ident))

    def _units(self, bed: dict[str, Any], items: dict[str, dict[str, Any]] | None = None) -> list[plan.Unit]:
        out = []
        for n, p in enumerate(bed["pieces"]):
            item = (items or {}).get(p["item_id"]) or self._item(self.db.one("SELECT * FROM items WHERE id = ?", (p["item_id"],)), whole=True)
            out.append(plan.Unit(item, n, plan.bed_key(item), self.bands(item), estimate.piece(item), plan.outline_of(item)))
        return out

    def _refigure(self, ident: str) -> dict[str, Any] | None:
        """Work a bed out again after its pieces changed. An empty bed goes away."""
        bed = self._bed(ident)
        if not bed["pieces"]:
            self.db.execute("DELETE FROM beds WHERE id = ?", (ident,))
            return None
        printer, units = self.printer(bed["printer_id"]), self._units(bed)
        if units[0].item["kind"] == "gcode":
            return bed
        figures = plan.Planner(units, [printer], self.presence(), self.clock(), self.ratio).figures(printer, units)
        old = bed.get("figures") or {}
        moved = [(p["item_id"], p["x"], p["y"], p["turn"]) for p in bed["pieces"]]
        self._set_bed(ident, data={"figures": figures, "material": units[0].key[0], "layer_mm": units[0].key[1], "gcode": None, "sliced": None, "slice_error": None, "moved": hash(tuple(moved)) & 0xffffffff}, status="planned")
        return {**bed, "figures": figures, "was": old}

    # ---------------------------------------------------------------- the plan
    def _plan_loop(self) -> None:
        while not self._stop.is_set():
            self._dirty.wait()
            if self._stop.wait(0.8):
                return
            self._dirty.clear()
            if not self.preferences()["automatic"]:
                continue
            try:
                self.make_plan(give_way=True)
            except Exception:  # noqa: BLE001 - the queue stays as it was and the page says when it was planned
                log.exception("the plan could not be made")

    def make_plan(self, rounds: int | None = None, keep: bool = True, give_way: bool = False) -> dict[str, Any]:
        """Share the queue out again. The beds the person arranged, those already sliced and those on a printer stay.

        ``give_way``: when something changes meanwhile, what was being worked out is left, and the bench plans again."""
        with self.lock:
            self.planning = True
            self.version += 1
        late = self._dirty.is_set if give_way else lambda: False
        try:
            now, printers, items = self.clock(), self.printers(), {i["id"]: i for i in self.items()}
            if not keep:
                self.remember({"es": "Repartir de nuevo", "en": "Share out again"})
                self.db.execute("DELETE FROM beds WHERE status IN ('planned','ready')")
            held = [b for b in self._beds(*OPEN) if (b["fixed"] or b["status"] == "ready") and b["pieces"]]
            taken: dict[str, int] = {}
            fixed = []
            for bed in held:
                if not any(p["id"] == bed["printer_id"] for p in printers):
                    continue
                for p in bed["pieces"]:
                    taken[p["item_id"]] = taken.get(p["item_id"], 0) + 1
                fixed.append({"id": bed["id"], "printer_id": bed["printer_id"], "units": self._units(bed, items), "spots": [(p["x"], p["y"], p["turn"]) for p in bed["pieces"]], "figures": bed["figures"]})
            free = self._free(now)
            for p in printers:
                p["free_at"] = free.get(p["id"], now)
            meshes = [{**i, "pending": max(0, i["pending"] - taken.get(i["id"], 0))} for i in items.values() if i["kind"] == "mesh"]
            units = plan.units_of(meshes, self.stock.list(False))
            presence = self.presence()
            found = plan.Planner(units, printers, presence, now, self.ratio, fixed).run(rounds or (plan.ROUNDS if len(units) < 90 else 7), stop=late)
            if late():
                return {"ok": True, "again": True}
            whole = [(i, max(0, i["pending"] - taken.get(i["id"], 0))) for i in items.values() if i["kind"] == "gcode"]
            with self.db.tx():
                self.db.execute("DELETE FROM beds WHERE status = 'planned' AND fixed = 0")
                for n, bed in enumerate(found.beds):
                    if bed.fixed:
                        self.db.execute("UPDATE beds SET position = ? WHERE id = ?", (n, bed.fixed))
                        continue
                    ident = new_id()
                    self.db.execute("INSERT INTO beds(id, printer_id, position, status, fixed, data, created_at, updated_at) VALUES (?,?,?,'planned',0,?,?,?)",
                                    (ident, bed.printer["id"], n, dumps({"figures": bed.figures, "material": bed.units[0].key[0], "layer_mm": bed.units[0].key[1]}), now, now))
                    for unit, (x, y, turn) in zip(bed.units, bed.spots):
                        self.db.execute("INSERT INTO placements(id, bed_id, item_id, x, y, turn) VALUES (?,?,?,?,?,?)", (new_id(), ident, unit.item["id"], x, y, turn))
                self._place_gcode(whole, printers, len(found.beds), now)
                self.db.keep_setting("left", found.left)
                self.db.keep_setting("planned_at", now)
        finally:
            with self.lock:
                self.planning = False
                self.version += 1
        return self.view()

    def _place_gcode(self, whole: list[tuple[dict[str, Any], int]], printers: list[dict[str, Any]], n: int, now: float) -> None:
        """A file already sliced takes a bed of its own, on the printer chosen for it or the first one with its plastic."""
        for item, count in whole:
            able = [p for p in printers if p.get("enabled", True) and (not item.get("printers") or p["id"] in item["printers"]) and (not p.get("materials") or item["material"] in p["materials"])]
            for _ in range(count if able else 0):
                ident, n = new_id(), n + 1
                self.db.execute("INSERT INTO beds(id, printer_id, position, status, fixed, data, created_at, updated_at) VALUES (?,?,?,'ready',0,?,?,?)",
                                (ident, able[0]["id"], n, dumps({"figures": self.figures_of(item), "material": item["material"], "gcode": item_path(self, item), "sliced": now, "whole": True}), now, now))
                self.db.execute("INSERT INTO placements(id, bed_id, item_id, x, y, turn) VALUES (?,?,?,0,0,0)", (new_id(), ident, item["id"]))

    def _free(self, now: float) -> dict[str, float]:
        """When each printer can take another bed."""
        out = {}
        for bed in self._beds(*RUNNING, *WAITING):
            if bed["status"] in RUNNING:
                left = self.progress(bed)["remaining"]
                out[bed["printer_id"]] = max(out.get(bed["printer_id"], now), now + left)
            else:
                out[bed["printer_id"]] = max(out.get(bed["printer_id"], now), now + 60)
        presence = self.presence()
        return {k: (presence.next(v) or v) + plan.HANDLING for k, v in out.items()}

    def timeline(self) -> list[dict[str, Any]]:
        """The beds to come with their hours, from the order they have and what is running now."""
        now, presence, free = self.clock(), self.presence(), self._free(self.clock())
        out = []
        for bed in self._beds(*OPEN):
            begin = max(now, free.get(bed["printer_id"], now))
            start = presence.next(begin)
            start = begin if start is None else start
            end = start + bed["figures"]["seconds"]
            back = presence.next(end)
            free[bed["printer_id"]] = (end if back is None else back) + plan.HANDLING
            out.append({**bed, "start": start, "end": end, "clear": free[bed["printer_id"]] - plan.HANDLING, "attended": back is not None and back - end < 60})
        return sorted(out, key=lambda b: b["start"])

    def filament_plan(self, beds: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        beds = self.timeline() if beds is None else beds
        chosen = {b["id"]: b.get("spools") or {} for b in beds}
        rows = [{"id": b["id"], "printer_id": b["printer_id"], "filaments": [{**f, "spool": chosen[b["id"]].get(str(n))} for n, f in enumerate(b["figures"]["filaments"])]} for b in beds]
        loaded = {p["id"]: [s["spool"] for s in p.get("loaded") or [] if s.get("spool")] for p in self.printers()}
        return filament.assign(rows, self.stock.list(False), loaded)

    # ---------------------------------------------------------------- by hand
    def move(self, ident: str, pieces: list[dict[str, Any]]) -> dict[str, Any]:
        """Move pieces on a bed: ``[{id, x?, y?, turn?}]``. The bed is kept as it is left, also in the next plans."""
        bed = self._open(ident)
        known = {p["id"]: p for p in bed["pieces"]}
        self.remember({"es": "Mover en la cama", "en": "Move on the bed"})
        with self.db.tx():
            for piece in pieces:
                old = known.get(piece.get("id"))
                if old is None:
                    raise LookupError("That piece is not on this bed.")
                self.db.execute("UPDATE placements SET x = ?, y = ?, turn = ? WHERE id = ?", (round(float(piece.get("x", old["x"])), 2), round(float(piece.get("y", old["y"])), 2), float(piece.get("turn", old["turn"])) % 360, old["id"]))
            self._set_bed(bed["id"], fixed=1)
            self._refigure(bed["id"])
        self.touch()
        return self.bed(bed["id"])

    def _open(self, ident: str) -> dict[str, Any]:
        bed = self._bed(ident)
        if bed["status"] not in OPEN:
            raise ValueError("That bed has already started.")
        if bed.get("whole"):
            raise ValueError("It is a file already sliced: its pieces cannot be moved.")
        return bed

    def put(self, ident: str, *, item: str | None = None, piece: str | None = None, copies: int = 1, x: float | None = None, y: float | None = None, turn: float | None = None) -> dict[str, Any]:
        """Put copies of a queued piece on a bed, or bring one from another bed. Without a place it goes where it fits."""
        bed = self._open(ident)
        self.remember({"es": "Poner en la cama", "en": "Put on the bed"})
        came = None
        if piece:
            row = self.db.one("SELECT p.*, b.status AS bed_status FROM placements p JOIN beds b ON b.id = p.bed_id WHERE p.id = ?", (piece,))
            if row is None or row["bed_status"] not in OPEN:
                raise LookupError("That piece is not on a bed that can change.")
            came, item, copies = row["bed_id"], row["item_id"], 1
            if came == bed["id"]:
                return self.move(ident, [{"id": piece, **{k: v for k, v in (("x", x), ("y", y), ("turn", turn)) if v is not None}}])
        wanted = self._item(self.db.one("SELECT * FROM items WHERE id = ?", (item,)) or _missing(), whole=True)
        printer, units = self.printer(bed["printer_id"]), self._units(bed)
        unit = plan.Unit(wanted, 0, plan.bed_key(wanted), self.bands(wanted), estimate.piece(wanted), plan.outline_of(wanted))
        if units and unit.key != units[0].key:
            raise ValueError(f"This bed is {units[0].key[0]} with {units[0].key[1]:g} mm layers, and {wanted['title']} is {unit.key[0]} with {unit.key[1]:g} mm.")
        every = {c for u in [*units, unit] for c in u.colours}
        if len(every) > (printer.get("slots") or 1):
            raise ValueError(f"{printer['name']} takes {printer.get('slots') or 1} colour{'s' if (printer.get('slots') or 1) > 1 else ''} at a time, and this bed would have {len(every)}.")
        with self.db.tx():
            placed = 0
            field = plan.empty_bed(printer, len(every) > 1)
            for u, p in zip(units, bed["pieces"]):
                field.put(u.outline, p["x"], p["y"], p["turn"])
            for _ in range(copies):
                spot = (x, y, turn or 0.0) if x is not None and y is not None else field.place(unit.outline)
                if spot is None:
                    break
                if placed == 0 and not piece and self._pending(wanted) < copies:       # they were on beds of the plan: those give them up
                    self._release(wanted["id"], copies - self._pending(wanted), bed["id"])
                if piece:
                    self.db.execute("UPDATE placements SET bed_id = ?, x = ?, y = ?, turn = ? WHERE id = ?", (bed["id"], *spot, piece))
                else:
                    self.db.execute("INSERT INTO placements(id, bed_id, item_id, x, y, turn) VALUES (?,?,?,?,?,?)", (new_id(), bed["id"], wanted["id"], *spot))
                placed += 1
            if not placed:
                raise ValueError(f"{wanted['title']} does not fit on this bed any more.")
            self._set_bed(bed["id"], fixed=1)
            self._refigure(bed["id"])
            if came:
                self._set_bed(came, fixed=1)
                self._refigure(came)
        self.touch(replan=True)
        return {**self.bed(bed["id"]), "placed": placed}

    def _pending(self, item: dict[str, Any]) -> int:
        held = self.db.one("SELECT COUNT(*) AS n FROM placements p JOIN beds b ON b.id = p.bed_id WHERE p.item_id = ? AND b.status IN ('planned','ready')", (item["id"],))["n"]
        return item["pending"] - held

    def _release(self, item: str, count: int, keep: str) -> None:
        rows = self.db.query("SELECT p.id, p.bed_id FROM placements p JOIN beds b ON b.id = p.bed_id WHERE p.item_id = ? AND b.status = 'planned' AND b.id != ? ORDER BY b.fixed, b.position DESC LIMIT ?", (item, keep, count))
        for row in rows:
            self.db.execute("DELETE FROM placements WHERE id = ?", (row["id"],))
        for bed in {r["bed_id"] for r in rows}:
            self._refigure(bed)
        if len(rows) < count:                                                  # more than the queue asked for: it asks for more
            self.db.execute("UPDATE items SET copies = copies + ? WHERE id = ?", (count - len(rows), item))

    def take_off(self, pieces: list[str]) -> dict[str, Any]:
        """Send pieces back to the queue from the beds they are on."""
        rows = [r for r in self.db.query("SELECT p.id, p.bed_id, b.status FROM placements p JOIN beds b ON b.id = p.bed_id") if r["id"] in set(pieces)]
        if len(rows) != len(set(pieces)) or any(r["status"] not in OPEN for r in rows):
            raise LookupError("Some of those pieces are not on a bed that can change.")
        self.remember({"es": "Quitar de la cama", "en": "Take off the bed"})
        with self.db.tx():
            self.db.executemany("DELETE FROM placements WHERE id = ?", [(r["id"],) for r in rows])
            for bed in {r["bed_id"] for r in rows}:
                self._set_bed(bed, fixed=1)
                self._refigure(bed)
        self.touch(replan=True)
        return {"ok": True, "taken": len(rows)}

    def new_bed(self, printer: str, item: str, copies: int = 1) -> dict[str, Any]:
        """A bed of the person's own, with some copies of a piece, ahead of the plan."""
        chosen, wanted = self.printer(printer), self._item(self.db.one("SELECT * FROM items WHERE id = ?", (item,)) or _missing(), whole=True)
        unit = plan.Unit(wanted, 0, plan.bed_key(wanted), self.bands(wanted), estimate.piece(wanted), plan.outline_of(wanted))
        reason = plan.why_not(unit, chosen)
        if reason:
            raise ValueError(REASONS[reason][1].format(title=wanted["title"], material=wanted["material"], printer=chosen["name"]))
        self.remember({"es": "Cama nueva", "en": "New bed"})
        ident, now = new_id(), self.clock()
        first = self.db.one("SELECT MIN(position) AS p FROM beds WHERE status IN ('planned','ready') AND printer_id = ?", (chosen["id"],))["p"]
        self.db.execute("INSERT INTO beds(id, printer_id, position, status, fixed, data, created_at, updated_at) VALUES (?,?,?,'planned',1,?,?,?)", (ident, chosen["id"], (first or 0) - 1, dumps({"figures": {"seconds": 0, "filaments": []}}), now, now))
        try:
            return self.put(ident, item=wanted["id"], copies=copies)
        except Exception:
            self.db.execute("DELETE FROM beds WHERE id = ?", (ident,))
            raise

    def keep(self, ident: str, fixed: bool | None = None, printer: str | None = None, before: str | None = None, spools: dict[str, str] | None = None) -> dict[str, Any]:
        """Keep a bed as it is (or let the plan change it), send it to another printer, move it ahead of another, choose its spools."""
        bed = self._bed(ident)
        if bed["status"] not in OPEN:
            raise ValueError("That bed has already started.")
        self.remember({"es": "Cambiar la cama", "en": "Change the bed"})
        with self.db.tx():
            if printer:
                chosen, units = self.printer(printer), self._units(bed)
                for unit in units:
                    reason = plan.why_not(unit, chosen)
                    if reason:
                        raise ValueError(REASONS[reason][1].format(title=unit.item["title"], material=unit.item["material"], printer=chosen["name"]))
                spots = packing.pack(plan.empty_bed(chosen, len({c for u in units for c in u.colours}) > 1), [u.outline for u in units])
                if not all(spots):
                    raise ValueError(f"{sum(s is None for s in spots)} of its pieces do not fit on {chosen['name']}.")
                self._set_bed(bed["id"], printer_id=chosen["id"], fixed=1)
                for p, (x, y, turn) in zip(bed["pieces"], spots):
                    self.db.execute("UPDATE placements SET x = ?, y = ?, turn = ? WHERE id = ?", (x, y, turn, p["id"]))
                self._refigure(bed["id"])
            if before is not None:
                others = [b for b in self._beds(*OPEN) if b["printer_id"] == self._bed(ident)["printer_id"] and b["id"] != bed["id"]]
                place = next((n for n, b in enumerate(others) if b["id"] == before), len(others) if before == "" else 0)
                for n, b in enumerate([*others[:place], bed, *others[place:]]):
                    self.db.execute("UPDATE beds SET position = ? WHERE id = ?", (n - 0.5 if b is bed else n, b["id"]))
                self._set_bed(bed["id"], fixed=1)
            if spools is not None:
                for spool in spools.values():
                    if spool and self.stock.get(spool) is None:
                        raise LookupError("That spool is not here.")
                self._set_bed(bed["id"], data={"spools": {**(bed.get("spools") or {}), **spools}})
            if fixed is not None:
                self._set_bed(bed["id"], fixed=int(fixed))
        self.touch(replan=fixed is False or bool(printer) or before is not None)
        return self.bed(bed["id"])

    # ---------------------------------------------------------------- undo
    def remember(self, what: dict[str, str]) -> None:
        """Keep how the queue and the beds to come are now, to come back to it."""
        state = {"printers": [dict(r) for r in self.db.query("SELECT * FROM printers")], "items": [dict(r) for r in self.db.query("SELECT * FROM items")], "beds": [dict(r) for r in self.db.query("SELECT * FROM beds WHERE status IN ('planned','ready')")],
                 "placements": [dict(r) for r in self.db.query("SELECT p.* FROM placements p JOIN beds b ON b.id = p.bed_id WHERE b.status IN ('planned','ready')")]}
        with self.db.tx():
            self.db.execute("INSERT INTO undo(at, what, state) VALUES (?,?,?)", (self.clock(), dumps(what), dumps(state)))
            self.db.execute("DELETE FROM undo WHERE id <= (SELECT MAX(id) FROM undo) - 40")

    def undo(self) -> dict[str, Any]:
        """Take back the last change of the queue or the beds. What has started since stays started."""
        row = self.db.one("SELECT * FROM undo ORDER BY id DESC LIMIT 1")
        if row is None:
            raise ValueError("There is nothing to undo.")
        state = json.loads(row["state"])
        with self.db.tx():
            here = {r["id"] for r in self.db.query("SELECT id FROM printers")}
            for printer in state.get("printers") or []:                      # one that was removed comes back as it was
                if printer["id"] not in here:
                    self.db.insert("printers", printer)
                    here.add(printer["id"])
            gone = {r["id"] for r in self.db.query("SELECT id FROM beds WHERE status NOT IN ('planned','ready')")} | {b["id"] for b in state["beds"] if b["printer_id"] not in here}
            made = {r["id"]: r["done"] for r in self.db.query("SELECT id, done FROM items")}
            self.db.execute("DELETE FROM beds WHERE status IN ('planned','ready')")
            self.db.execute("DELETE FROM items WHERE id NOT IN (SELECT item_id FROM placements) AND id NOT IN (SELECT item_id FROM outcomes)")
            for item in state["items"]:
                item["done"] = max(item["done"], made.get(item["id"], 0))
                self.db.insert("items", item, on_conflict="replace")
            for bed in state["beds"]:
                if bed["id"] not in gone:
                    self.db.insert("beds", bed, on_conflict="replace")
            for p in state["placements"]:
                if p["bed_id"] not in gone:
                    self.db.insert("placements", p, on_conflict="replace")
            self.db.execute("DELETE FROM undo WHERE id = ?", (row["id"],))
        self.touch()
        return {"ok": True, "undone": json.loads(row["what"])}

    # ================================================================ slicing
    def _spread(self, ident: str, more: float = 7.0) -> bool:
        """Leave more room between the pieces of a bed the plan made: their supports or brims ran into each other. What does
        not fit any more goes back to the queue."""
        bed = self._bed(ident)
        printer, units = self.printer(bed["printer_id"]), self._units(bed)
        wider = {**printer, "gap": float(printer.get("gap") or packing.GAP) + more}
        field = plan.empty_bed(wider, len({r["colour"] for r in bed["figures"]["filaments"]}) > 1)
        spots = packing.pack(field, [u.outline for u in units])
        if not any(spots) or len(units) < 2:
            return False
        with self.db.tx():
            for p, spot in zip(bed["pieces"], spots):
                if spot is None:
                    self.db.execute("DELETE FROM placements WHERE id = ?", (p["id"],))
                else:
                    self.db.execute("UPDATE placements SET x = ?, y = ?, turn = ? WHERE id = ?", (*spot, p["id"]))
        self._refigure(ident)
        self.touch(replan=not all(spots))
        return True

    def slice(self, ident: str, timeout: float = 900, spread: bool = True) -> dict[str, Any]:
        """Slice a bed as it is, to know what it really takes and to have what to send. When the supports of two pieces of a
        bed made by the plan run into each other, it is spread out and sliced once more."""
        bed = self._open(ident)
        printer, units = self.printer(bed["printer_id"]), self._units(bed)
        self.slicing[bed["id"]] = {"since": self.clock()}
        self.touch()
        try:
            order, filaments, slots = self._slots(printer, bed, units)
            presets = [self.stock.get(s) for s in order["spools"]]
            pieces = [slicing.Piece(item_path(self, u.item), settings={**estimate.settings_of(u.item, printer), "supports": estimate.supported(u.item), **u.item["settings"]}, x=p["x"], y=p["y"], turn=p["turn"], slots=slots[n], name=u.item["title"])
                      for n, (u, p) in enumerate(zip(units, bed["pieces"]))]
            wide = {k: v for k, v in units[0].item["settings"].items() if k in plan.WIDE}
            if len({json.dumps(pl.settings.get("dry")) for pl in pieces}) and presets:
                wide = {**{k: s[k] for s in presets[:1] if s for k in ("nozzle_c", "bed_c") if s.get(k)}, **wide}
            profile = {**(printer.get("profile") or {}), "purge_factor": printer.get("purge_factor", 1)}
            found = slicing.slice_files(self.executable() or "", pieces, profile, self.data_dir / "beds" / bed["id"], filaments=filaments, settings={"layer_mm": units[0].key[1], **wide}, presets=self.presets(),
                                        title=self.title(bed), timeout=timeout)
        except (ValueError, LookupError, OSError) as error:
            found = {"ok": False, "code": "cannot_slice", "error": str(error)}
        finally:
            self.slicing.pop(bed["id"], None)
        if self._bed(bed["id"])["pieces"] != bed["pieces"]:
            self.touch()
            return {"ok": False, "code": "changed", "error": "The bed changed while it was being sliced."}
        if not found["ok"] and spread and not bed["fixed"] and "conflict" in found["error"].lower() and self._spread(bed["id"]):
            return self.slice(ident, timeout, spread=False)
        if not found["ok"]:
            self._set_bed(bed["id"], data={"slice_error": found["error"], "project": found.get("project")})
            self.touch()
            return {**found, "bed": self.bed(bed["id"])}
        model = plan.Planner(units, [printer], self.presence(), self.clock(), None).figures(printer, units)
        figures = {k: found[k] for k in ("source", "engine", "seconds", "layers", "height", "changes", "grams", "support_g", "purge_g")}
        figures["filaments"] = [{**f, "material": order["rows"][f["slot"] - 1]["material"], "colour": order["rows"][f["slot"] - 1]["colour"]} for f in found["filaments"] if f["slot"] <= len(order["rows"])]
        pace = estimate.speed(printer, units[0].key[0])["start_s"]
        if model["changes"] == 0 and found["changes"] == 0:
            self.learn_ratio(printer["id"], units[0].key[0], "time", (figures["seconds"] - pace) / max(60.0, model["seconds"] - pace))
        self.learn_ratio(printer["id"], units[0].key[0], "grams", (figures["grams"] - figures["purge_g"]) / max(0.1, model["grams"] - model["purge_g"]))
        self._set_bed(bed["id"], status="ready", data={"figures": figures, "gcode": found["gcode"], "project": found["project"], "sliced": self.clock(), "slice_error": None, "warnings": found["warnings"]})
        self.touch()
        return {"ok": True, "warnings": found["warnings"], "bed": self.bed(bed["id"])}

    def _slots(self, printer: dict[str, Any], bed: dict[str, Any], units: list[plan.Unit]):
        """The filament of each slot, where the printer already has it when it can be, and what each piece calls them."""
        rows = [dict(f) for f in bed["figures"]["filaments"]]
        spools = self.filament_plan([b for b in self.timeline() if b["id"] == bed["id"]] or [{**bed}])["beds"].get(bed["id"]) or []
        for row, chosen in zip(rows, spools):
            row["spool"] = chosen.get("spool")
            spool = self.stock.get(row["spool"]) if row["spool"] else None
            row["shown"] = row["colour"] or (spool or {}).get("colour") or "#c8c8c8"
        if (printer.get("slots") or 1) > 1:
            at = {s["spool"]: s["slot"] for s in printer.get("loaded") or [] if s.get("spool")}
            rows.sort(key=lambda r: at.get(r.get("spool"), 99))
        filaments = [{"material": r["material"], "colour": r["shown"]} for r in rows]
        index = {r["colour"]: n for n, r in enumerate(rows, 1)}
        slots = [{b["slot"]: index.get(b["colour"], 1) for b in u.bands} for u in units]
        return {"rows": rows, "spools": [r.get("spool") for r in rows]}, filaments, slots

    def project(self, ident: str) -> Path:
        """The bed as a file to open in the slicer, with every piece in its place."""
        bed = self._open(ident)
        printer, units = self.printer(bed["printer_id"]), self._units(bed)
        order, filaments, slots = self._slots(printer, bed, units)
        out = self.data_dir / "beds" / bed["id"]
        pieces = [slicing.Piece(item_path(self, u.item), settings={"supports": estimate.supported(u.item), **u.item["settings"]}, x=p["x"], y=p["y"], turn=p["turn"], slots=slots[n], name=u.item["title"]) for n, (u, p) in enumerate(zip(units, bed["pieces"]))]
        if printer.get("profile"):
            return Path(slicing.slice_files("", pieces, printer["profile"], out, filaments=filaments, settings={"layer_mm": units[0].key[1]}, presets=self.presets(), title=self.title(bed), write_only=True)["project"])
        from . import bedfile

        return bedfile.write(out / "bed.3mf", bedfile.orca([bedfile.Placed(p.name, Path(p.path), p.x, p.y, p.turn, p.slots, slicing.own_words(p.settings)) for p in pieces], self.title(bed)))

    # ================================================================ printing
    def title(self, bed: dict[str, Any]) -> str:
        names: dict[str, int] = {}
        for p in bed["pieces"]:
            row = self.db.one("SELECT title FROM items WHERE id = ?", (p["item_id"],))
            name = row["title"] if row else "?"
            names[name] = names.get(name, 0) + 1
        parts = [f"{n} × {name}" if n > 1 else name for name, n in names.items()]
        return ", ".join(parts[:2]) + (f" +{len(parts) - 2}" if len(parts) > 2 else "")

    def check(self, ident: str) -> dict[str, Any]:
        """What stands between a bed and printing it: ``{ok, blocks: [...], notes: [...]}``."""
        bed = self._bed(ident)
        printer = self.printer(bed["printer_id"])
        blocks, notes = [], []
        say = lambda where, code, es, en, **more: where.append({"code": code, "es": es, "en": en, **more})  # noqa: E731
        if bed["status"] not in OPEN:
            say(blocks, "started", "Esa cama ya ha empezado", "That bed has already started")
        busy = next((b for b in self._beds(*RUNNING, *WAITING) if b["printer_id"] == printer["id"]), None)
        if busy:
            waiting = busy["status"] in WAITING
            say(blocks, "busy", f"{printer['name']} tiene puesta {self.title(busy)}" + (": di cómo ha salido" if waiting else ""), f"{printer['name']} has {self.title(busy)} on it" + (": say how it came out" if waiting else ""), bed=busy["id"])
        clash = self.clashes(bed) if not bed.get("whole") else []
        if clash:
            say(blocks, "clash", f"{len(clash)} piezas se tocan o se salen de la cama", f"{len(clash)} pieces touch each other or leave the bed", pieces=clash)
        link = self.link(printer)
        if link.remote and not bed.get("gcode"):
            say(blocks, "not_sliced", "Falta laminarla", "It has not been sliced")
        spools = {s["id"]: s for s in self.stock.list(False)}
        loaded = {s["spool"] for s in printer.get("loaded") or []}
        for row in self.filament_plan([b for b in self.timeline() if b["id"] == bed["id"]])["beds"].get(bed["id"]) or []:
            what = f"{row['material']} {name_of(row.get('colour_shown') or row['colour'])[0]}"
            what_en = f"{name_of(row.get('colour_shown') or row['colour'])[1]} {row['material']}"
            if not row["enough"]:
                others = [spools[s] for s in row.get("others") or []]
                more = f" Con {others[0].get('name') or 'otro rollo'} sí ({others[0]['left_g']:.0f} g)." if others else " Entre los que hay sí: tendrás que cambiar de rollo a mitad." if row.get("together") else ""
                more_en = f" {others[0].get('name') or 'Another spool'} would do ({others[0]['left_g']:.0f} g)." if others else " All of them together would do: you will have to change spools halfway." if row.get("together") else ""
                say(notes if row.get("together") else blocks, "filament", f"No llega: hacen falta {row['grams']:.0f} g de {what} y quedan {row['before'] or 0:.0f}.{more}", f"Not enough: it takes {row['grams']:.0f} g of {what_en} and there are {row['before'] or 0:.0f}.{more_en}",
                    others=[s["id"] for s in others], row=row)
            elif row.get("spool") and row["spool"] not in loaded:
                say(notes, "load", f"Pon {spools[row['spool']].get('name') or what}", f"Load {spools[row['spool']].get('name') or what_en}", spool=row["spool"])
        end = self.clock() + bed["figures"]["seconds"]
        if not self.presence().here(end):
            back = self.presence().next(end)
            say(notes, "alone", "Si empieza ahora, acaba sin nadie en casa" + (f": se quita a las {_hour(back)}" if back else ""), "Started now, it ends with nobody home" + (f": it comes off at {_hour(back)}" if back else ""))
        return {"ok": not blocks, "blocks": blocks, "notes": notes}

    def clashes(self, bed: dict[str, Any]) -> list[str]:
        printer, units = self.printer(bed["printer_id"]), self._units(bed)
        field = plan.empty_bed(printer, len({r["colour"] for r in bed["figures"]["filaments"]}) > 1)
        return [bed["pieces"][i]["id"] for i in packing.clashes(field, [u.outline for u in units], [(p["x"], p["y"], p["turn"]) for p in bed["pieces"]])]

    def start(self, ident: str, *, force: bool = False) -> dict[str, Any]:
        """Send a bed to its printer and start it, or note that the person has started it by hand."""
        bed = self._bed(ident)
        printer, link = self.printer(bed["printer_id"]), None
        ready = self.check(bed["id"])
        stops = [b for b in ready["blocks"] if not (force and b["code"] == "filament")]
        if stops:
            return {"ok": False, "code": stops[0]["code"], "error": stops[0]["en"], "blocks": ready["blocks"], "notes": ready["notes"]}
        link = self.link(printer)
        remote = ""
        if bed.get("gcode"):
            remote = link.send(Path(bed["gcode"]), f"{_slug(self.title(bed))}-{bed['id'][:4]}.gcode")
        link.start(remote)
        now = self.clock()
        spools = [r.get("spool") for r in self.filament_plan([b for b in self.timeline() if b["id"] == bed["id"]])["beds"].get(bed["id"]) or []]
        self._set_bed(bed["id"], status="printing", started_at=now, fixed=1, data={"remote": remote, "spools_used": spools, "progress": 0.0, "seen": now, "held_s": 0.0, "by_hand": not link.remote})
        if spools and any(spools):
            self._note_loaded(printer, bed, spools)
        self.db.execute("DELETE FROM undo")
        self.touch(replan=True)
        self.emit("vulcan.print.started", {"print": bed["id"], "uri": f"hoard://vulcan/print/{bed['id']}", "title": self.title(bed), "printer": printer["name"], "seconds": bed["figures"]["seconds"], "pieces": len(bed["pieces"])})
        return {"ok": True, "bed": self.bed(bed["id"]), "notes": ready["notes"]}

    def _note_loaded(self, printer: dict[str, Any], bed: dict[str, Any], spools: list[str | None]) -> None:
        """What the bed uses is what the printer has on now."""
        slots, kept = printer.get("slots") or 1, [s for s in printer.get("loaded") or [] if s.get("spool") not in spools]
        rows, used = [s for s in printer.get("loaded") or [] if s.get("spool") in spools], {s["slot"] for s in printer.get("loaded") or [] if s.get("spool") in spools}
        for spool in spools:
            if spool and spool not in {r["spool"] for r in rows}:
                free = next((n for n in range(1, slots + 1) if n not in used), 1)
                used.add(free)
                kept = [s for s in kept if s["slot"] != free]
                rows.append({"slot": free, "spool": spool})
        with self.lock:
            data = json.loads(self.db.one("SELECT data FROM printers WHERE id = ?", (printer["id"],))["data"])
            data["loaded"] = self._loaded([*rows, *kept], slots)
            self.db.execute("UPDATE printers SET data = ?, updated_at = ? WHERE id = ?", (dumps(data), self.clock(), printer["id"]))

    def control(self, ident: str, action: str) -> dict[str, Any]:
        """Pause, resume or cancel a bed that is printing; ``finish`` says that one started by hand is over."""
        bed = self._bed(ident)
        if bed["status"] not in RUNNING:
            raise ValueError("That bed is not printing.")
        link = self.link(self.printer(bed["printer_id"]))
        now = self.clock()
        if action == "pause":
            link.pause()
            self._set_bed(bed["id"], status="paused", data={"held_at": now})
        elif action == "resume":
            link.resume()
            self._set_bed(bed["id"], status="printing", data={"held_s": (bed.get("held_s") or 0) + max(0.0, now - (bed.get("held_at") or now)), "held_at": None})
        elif action == "cancel":
            done = self.progress(bed)["progress"]
            link.cancel()
            self._over(bed, "failed", done, "cancelled")
        elif action == "finish":
            if link.remote:
                raise ValueError("The printer says by itself when it ends.")
            self._over(bed, "finished", 1.0)
        else:
            raise ValueError("action is pause, resume, cancel or finish.")
        self.touch(replan=True)
        return self.bed(bed["id"])

    def progress(self, bed: dict[str, Any]) -> dict[str, Any]:
        """How a running bed goes: ``{progress, elapsed, remaining, ends}`` (the printer's word, or the clock)."""
        now, whole = self.clock(), float(bed["figures"]["seconds"] or 1)
        seen = self.states.get(bed["printer_id"]) or {}
        held = float(bed.get("held_s") or 0) + (max(0.0, now - bed["held_at"]) if bed.get("held_at") else 0.0)
        elapsed = max(0.0, now - (bed["started_at"] or now) - held)
        if bed.get("by_hand"):
            done = min(0.99, elapsed / whole)
            return {"progress": round(done, 4), "elapsed": elapsed, "remaining": max(0.0, whole - elapsed), "ends": now + max(0.0, whole - elapsed), "over": elapsed > whole * 1.05}
        done = seen.get("progress") if seen.get("bed_id") == bed["id"] and seen.get("progress") is not None else bed.get("progress") or 0.0
        remaining = seen.get("remaining") if seen.get("bed_id") == bed["id"] and seen.get("remaining") is not None else max(0.0, whole * (1 - done))
        if seen.get("at") and bed["status"] == "printing":
            remaining = max(0.0, remaining - (now - seen["at"]))
        return {"progress": round(float(done), 4), "elapsed": elapsed, "remaining": remaining, "ends": now + remaining, "over": False}

    # ---------------------------------------------------------------- watching
    def _watch_loop(self) -> None:
        while not self._stop.wait(5.0):
            try:
                self.poll()
            except Exception:  # noqa: BLE001
                log.exception("the printers could not be read")

    def poll(self, force: bool = False) -> None:
        """Ask the printers how they are: often while they print, now and then when they do not."""
        running = {b["printer_id"]: b for b in self._beds(*RUNNING)}
        for printer in self.printers():
            link = self.link(printer)
            if not link.remote:
                continue
            last, bed = self.states.get(printer["id"]) or {}, running.get(printer["id"])
            wait = 10 if bed else 60 if last.get("state") != "away" else 120
            if not force and time.monotonic() - last.get("asked", -1e9) < wait:
                continue
            state = link.status()
            row = {**state.json(), "state": state.state, "at": self.clock(), "asked": time.monotonic(), "bed_id": bed["id"] if bed else None}
            with self.lock:
                self.states[printer["id"]] = row
            if bed:
                self._follow(printer, bed, state, link)
            elif (last.get("state"), last.get("message")) != (state.state, state.message or None):
                self.touch()

    def _follow(self, printer: dict[str, Any], bed: dict[str, Any], state, link) -> None:
        now, before = self.clock(), bed.get("progress") or 0.0
        if state.state == "away":
            if now - (bed.get("seen") or now) > 600 and not bed.get("told_away"):
                self._set_bed(bed["id"], data={"told_away": True})
                self.tell(f"{printer['name']} no contesta", f"Estaba con {self.title(bed)}", bed, now=True)
            self.touch()
            return
        if state.file and bed.get("remote") and Path(state.file).name != Path(bed["remote"]).name and state.state in ("printing", "paused"):
            self._over(bed, "failed", before, "other_file")
            return
        if state.state in ("finished", "stopped", "error") or (state.state == "idle" and before > 0.01):
            ended = state.state == "finished" or (state.state == "idle" and before > 0.97)
            self._over(bed, "finished" if ended else "failed", 1.0 if ended else max(before, state.progress or 0.0), state.message or ("" if ended else state.state), state.filament_mm)
            return
        data = {"progress": state.progress if state.progress is not None else before, "seen": now, "told_away": False, "remaining": state.remaining}
        if now - (bed.get("live_at") or 0) >= 60 and self._live(bed["id"], link):
            data["live_at"] = now
        if state.state == "paused" and bed["status"] == "printing":
            self._set_bed(bed["id"], status="paused", data={**data, "held_at": now})
            self.tell(f"{printer['name']} está en pausa", state.message or self.title(bed), bed, now=True)
        elif state.state == "printing" and bed["status"] == "paused":
            self._set_bed(bed["id"], status="printing", data={**data, "held_s": (bed.get("held_s") or 0) + max(0.0, now - (bed.get("held_at") or now)), "held_at": None})
        else:
            self._set_bed(bed["id"], data=data)
        self.touch()

    def _over(self, bed: dict[str, Any], status: str, done: float, message: str = "", used_mm: float | None = None) -> None:
        """A bed has ended: take the filament off its spools, keep its last picture and say so."""
        now, printer = self.clock(), self.printer(bed["printer_id"])
        figures, link = bed["figures"], self.link(printer)
        done = min(1.0, max(0.0, float(done)))
        rows = figures["filaments"]
        spent = [r["grams"] * done for r in rows]
        if used_mm and len(rows) == 1:                                       # the printer counted it
            counted = filament.lengths_to_grams(used_mm, rows[0]["material"])
            if 0.5 < counted / max(0.1, spent[0]) < 2:
                spent = [counted]
        photo = None
        (self.data_dir / "live" / f"{bed['id']}.jpg").unlink(missing_ok=True)
        try:
            picture = link.picture()
            if picture:
                photo = self._keep_picture(bed["id"], picture)
        except Exception:  # noqa: BLE001 - a camera never spoils the end of a print
            log.info("no picture of %s", printer["name"])
        held = float(bed.get("held_s") or 0) + (max(0.0, now - bed["held_at"]) if bed.get("held_at") else 0.0)
        real = max(0.0, now - (bed["started_at"] or now) - held)
        seen = self.states.get(printer["id"]) or {}
        if link.remote and seen.get("elapsed"):
            real = float(seen["elapsed"])
        told = self.stock.spend(bed["id"], [{"spool": s, "grams": g} for s, g in zip(bed.get("spools_used") or [], spent)], f"{self.title(bed)} en {printer['name']}")
        self._set_bed(bed["id"], status=status, ended_at=now, data={"progress": done, "message": message, "spent": [round(g, 2) for g in spent], "real_s": round(real), "photo": photo, "bought": told.get("bought") or []})
        if status == "finished" and link.remote and figures.get("source") == "slicer" and real > 300:
            self.learn_ratio(printer["id"], bed.get("material") or rows[0]["material"], "time", real / max(60.0, figures["seconds"]))
        title = self.title(bed)
        body = {"print": bed["id"], "uri": f"hoard://vulcan/print/{bed['id']}", "title": title, "printer": printer["name"], "seconds": round(real), "grams": round(sum(spent), 1)}
        if status == "finished":
            self.emit("vulcan.print.finished", body)
            waiting = any(b["printer_id"] == printer["id"] for b in self._beds(*OPEN))
            self.tell(f"{title}: terminado en {printer['name']}", "Quítalo y sigue la cama siguiente" if waiting else "", bed)
        elif message != "cancelled":
            self.emit("vulcan.print.failed", {**body, "progress": done, "message": message})
            self.tell(f"{printer['name']} se ha parado al {done * 100:.0f} %", f"{title}. {message}".strip(), bed, now=True)
        self.touch(replan=True)

    def tell(self, title: str, body: str, bed: dict[str, Any], now: bool = False) -> None:
        def work():
            try:
                self.notify(title, body, priority="high" if now else "normal", url=f"{self.url}/print/#/cama/{bed['id']}", group="print", dedupe_key=f"print:{bed['id']}:{title[:40]}")
            except Exception:  # noqa: BLE001 - a notice never stops the bench
                log.info("the notice could not be sent")
        threading.Thread(target=work, name="vulcan-print-notice", daemon=True).start()

    def _live(self, bed_id: str, link) -> bool:
        """What the camera sees now, for whoever looks at the bed from another app."""
        try:
            picture = link.picture()
            if picture:
                (self.data_dir / "live").mkdir(parents=True, exist_ok=True)
                atomic.write_bytes_atomic(self.data_dir / "live" / f"{bed_id}.jpg", _jpeg(picture, 960))
        except Exception:  # noqa: BLE001 - a print goes on without its camera
            return False
        return bool(picture)

    def _keep_picture(self, bed_id: str, data: bytes) -> str:
        name = f"{bed_id}-{int(self.clock() * 1000):x}.jpg"
        (self.data_dir / "pictures").mkdir(parents=True, exist_ok=True)
        atomic.write_bytes_atomic(self.data_dir / "pictures" / name, _jpeg(data, 1600))
        return name

    def camera(self, printer: str) -> bytes | None:
        return self.link(self.printer(printer)).picture()

    # ================================================================ how it came out
    def result(self, ident: str, *, result: str = "ok", faults: list[str] | None = None, pieces: dict[str, Any] | None = None, note: str = "", photo: bytes | None = None, ended: bool = True) -> dict[str, Any]:
        """Say how a bed came out, whole or piece by piece (``pieces``: ``{placement id: "ok" | [faults]}``), and clear the printer.

        What failed goes back to the queue. Returns the lessons it leaves for what is still to be printed."""
        bed = self._bed(ident)
        if bed["status"] in RUNNING and self.link(self.printer(bed["printer_id"])).remote:
            raise ValueError("It is still printing.")
        if bed["status"] in RUNNING:
            self._over(bed, "finished" if result == "ok" else "failed", 1.0 if result == "ok" else self.progress(bed)["progress"])
            bed = self._bed(ident)
        if bed["status"] not in WAITING:
            raise ValueError("That bed is not waiting for its result." if bed["status"] in OPEN else "The result of that bed is already written down.")
        for fault in [*(faults or []), *(f for v in (pieces or {}).values() if isinstance(v, list) for f in v)]:
            if fault not in lessons.FAULTS:
                raise ValueError(f"Unknown fault '{fault}'. Use: {', '.join(lessons.FAULTS)}.")
        if result not in ("ok", "failed", "partly"):
            raise ValueError("result is ok, failed or partly.")
        if result == "failed" and not faults and not pieces:
            faults = ["other"]
        printer, units = self.printer(bed["printer_id"]), self._units(bed)
        picture = self._keep_picture(bed["id"], photo) if photo else bed.get("photo")
        now, good, again = self.clock(), 0, {}
        planner = plan.Planner(units, [printer], self.presence(), now, self.ratio)
        alone = [{"seconds": planner.solo(printer, u) if u.item["kind"] == "mesh" else 1.0, "grams": estimate.piece(u.item, printer)["model"] if u.item["kind"] == "mesh" else 1.0} for u in units]
        parts = cost.shares(alone)
        grams, real = sum(bed.get("spent") or [r["grams"] for r in bed["figures"]["filaments"]]), bed.get("real_s") or bed["figures"]["seconds"]
        with self.db.tx():
            for unit, p, part in zip(units, bed["pieces"], parts):
                said = (pieces or {}).get(p["id"], "ok" if result in ("ok", "partly") else faults)
                failed = said != "ok"
                kinds = list(said) if isinstance(said, list) and said else ["other"] if failed else []
                self.db.execute("UPDATE placements SET result = ? WHERE id = ?", ("failed" if failed else "ok", p["id"]))
                used = {**{k: v for k, v in estimate.settings_of(unit.item, printer).items() if k in lessons.SETTINGS}, "supports": estimate.supported(unit.item) if unit.item["kind"] == "mesh" else False,
                        **{k: about(unit.item["material"])[k] for k in ("nozzle_c", "bed_c")}, **unit.item["settings"]}
                self.db.insert("outcomes", {"id": new_id(), "bed_id": bed["id"], "placement_id": p["id"], "item_id": unit.item["id"], "sha256": unit.item["sha256"], "uri": unit.item["source_uri"], "title": unit.item["title"],
                                            "at": now, "printer_id": printer["id"], "material": unit.item["material"], "result": "failed" if failed else "ok", "faults": dumps(kinds), "settings": dumps(used),
                                            "features": dumps(lessons.features(unit.item["shape"]) if unit.item["kind"] == "mesh" else {}), "note": note.strip()[:600], "photo": picture,
                                            "figures": dumps({"seconds": round(real * part), "grams": round(grams * part, 2), "part": round(part, 4)})})
                if failed:
                    again[unit.item["id"]] = again.get(unit.item["id"], 0) + 1
                else:
                    good += 1
                    self.db.execute("UPDATE items SET done = done + 1, updated_at = ? WHERE id = ?", (now, unit.item["id"]))
            self.db.execute("UPDATE items SET status = 'done', updated_at = ? WHERE status = 'queued' AND done >= copies", (now,))
            self._set_bed(bed["id"], status="closed", closed_at=now, data={"result": "ok" if not again else "failed" if not good else "partly", "note": note.strip()[:600], "photo": picture})
        self._shelve(bed, printer, units, pieces, result)
        self.touch(replan=True)
        self.emit("vulcan.print.result", {"print": bed["id"], "uri": f"hoard://vulcan/print/{bed['id']}", "title": self.title(bed), "printer": printer["name"], "result": "ok" if not again else "failed" if not good else "partly",
                                          "faults": sorted({f for v in [faults or [], *(v for v in (pieces or {}).values() if isinstance(v, list))] for f in v}), "good": good, "failed": sum(again.values()),
                                          "items": [{"uri": u.item["source_uri"], "title": u.item["title"]} for u in {x.item["id"]: x for x in units}.values()]})
        return {"ok": True, "good": good, "again": sum(again.values()), "advice": [{"item": i, "title": self.item(i)["title"], **self.item(i)["advice"]} for i in again], "cost": self.bed_cost(self._bed(bed["id"]))}

    # ---------------------------------------------------------------- what was learnt
    def _shelve(self, bed: dict[str, Any], printer: dict[str, Any], units: list[plan.Unit], pieces: dict[str, Any] | None, result: str) -> None:
        """The models of the library that came out well remember it, with the settings of this time."""
        if self.library is None:
            return
        good: dict[str, list] = {}
        for unit, p in zip(units, bed["pieces"]):
            if (pieces or {}).get(p["id"], "ok" if result in ("ok", "partly") else "failed") == "ok" and shelf.model_of(unit.item["source_uri"]):
                good.setdefault(unit.item["id"], []).append(unit)
        for same in good.values():
            item = same[0].item
            used = {**estimate.settings_of(item, printer), **item["settings"], "supports": estimate.supported(item)} if item["kind"] == "mesh" else {}
            recipe = {**{k: used.get(k) for k in shelf.KEPT}, "slicer": (printer.get("profile") or {}).get("slicer"), "material": item["material"], "printer": printer["name"]}
            try:
                shelf.printed(self.library(), shelf.model_of(item["source_uri"]), len(same), recipe, str(bed.get("gcode") or item_path(self, item)), self.clock())
            except Exception:  # noqa: BLE001 - the result is already written down here
                log.exception("the library could not note the print of %s", item["title"])

    def _outcomes(self, limit: int = 1500) -> list[dict[str, Any]]:
        """The latest results, read once until there is another."""
        last = self.db.one("SELECT COUNT(*) AS n, MAX(at) AS at FROM outcomes")
        if self._results[0] != (last["n"], last["at"], limit):
            self._results = ((last["n"], last["at"], limit), self._read_outcomes(limit))
        return self._results[1]

    def _read_outcomes(self, limit: int) -> list[dict[str, Any]]:
        return [{**dict(r), **{k: json.loads(r[k]) for k in ("faults", "settings", "features", "figures")}} for r in self.db.query("SELECT * FROM outcomes ORDER BY at DESC LIMIT ?", (limit,))]

    def advice(self, item: dict[str, Any], printer: dict[str, Any] | None = None, rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """The odds of a piece and the change that would help, from what came out before. A change the person turned down is not offered again."""
        if item["kind"] != "mesh":
            return {"risk": 0.0, "seen": 0, "faults": [], "advice": []}
        rows = self._outcomes() if rows is None else rows
        if not rows:
            return {"risk": 0.0, "seen": 0, "faults": [], "advice": []}
        use = {k: v for k, v in estimate.settings_of(item, printer).items() if k in lessons.SETTINGS}
        found = lessons.advise(rows, sha=item["sha256"], traits=lessons.features(item["shape"]), material=item["material"], printer=(printer or {}).get("id", ""), settings={**use, "supports": estimate.supported(item), **item["settings"]},
                               base={k: about(item["material"])[k] for k in ("nozzle_c", "bed_c")})
        refused = self.db.setting(f"refused:{item['sha256'][:20]}", [])
        found["advice"] = [{**a, "words": lessons.words(a["change"]), "fault_name": dict(zip(("es", "en"), lessons.FAULTS[a["fault"]]))} for a in found["advice"] if dumps(a["change"]) not in refused]
        for f in found["faults"]:
            f["name"] = dict(zip(("es", "en"), lessons.FAULTS[f["fault"]]))
        return found

    def take_advice(self, ident: str, change: dict[str, Any], accept: bool = True) -> dict[str, Any]:
        item = self.item(ident)
        if accept:
            return self.change(ident, {"settings": change})
        key = f"refused:{item['sha256'][:20]}"
        self.db.keep_setting(key, [*self.db.setting(key, []), dumps(change)][-20:])
        self.touch()
        return self.item(ident)

    def fit(self, printer: str, material: str, clearance_mm: float | None = None, note: str = "") -> dict[str, Any]:
        """The gap two parts need to go together, tried on that printer and plastic."""
        chosen, kind = self.printer(printer), plastic(material)
        if clearance_mm is not None:
            if not 0 <= clearance_mm <= 2:
                raise ValueError("clearance_mm goes from 0 to 2.")
            self.db.execute("INSERT OR REPLACE INTO fits(printer_id, material, clearance_mm, note, at) VALUES (?,?,?,?,?)", (chosen["id"], kind, float(clearance_mm), note.strip()[:200], self.clock()))
        row = self.db.one("SELECT * FROM fits WHERE printer_id = ? AND material = ?", (chosen["id"], kind))
        return {"ok": True, "printer": chosen["id"], "printer_name": chosen["name"], "material": kind, "clearance_mm": row["clearance_mm"] if row else None, "note": row["note"] if row else "", "at": row["at"] if row else None}

    # ================================================================ money
    def failure_rate(self, item: dict[str, Any], rows: list[dict[str, Any]] | None = None) -> float:
        """The odds a print is lost, for the price: what pieces like it did, leaning on how everything has gone."""
        rows = self._outcomes() if rows is None else rows
        if not rows:
            return 0.05
        together: dict[str, int] = {}                             # what fails on one bed fails at once: a bed counts as one try
        for r in rows:
            together[r["bed_id"]] = together.get(r["bed_id"], 0) + 1
        everything = (sum((r["result"] != "ok") / together[r["bed_id"]] for r in rows) + 1) / (len(together) + 12)
        traits = lessons.features(item["shape"]) if item["kind"] == "mesh" else {}
        near = [(lessons.weight(r, item["sha256"], traits, item["material"], "") / together[r["bed_id"]], r["result"] != "ok") for r in rows]
        total = sum(w for w, _ in near)
        return (sum(w for w, bad in near if bad) + 3 * everything) / (total + 3)

    def bed_cost(self, bed: dict[str, Any], prices=None, rows=None) -> dict[str, Any]:
        printer = next((p for p in self.printers() if p["id"] == bed["printer_id"]), {})
        figures = dict(bed["figures"])
        if bed.get("spent"):                                              # what it really took
            figures["seconds"] = bed.get("real_s") or figures["seconds"]
            figures["filaments"] = [{**f, "grams": g, "support_g": f.get("support_g", 0) * g / max(f["grams"], 0.01), "purge_g": f.get("purge_g", 0) * g / max(f["grams"], 0.01)} for f, g in zip(figures["filaments"], bed["spent"])]
        prices = self.stock.prices(self.stock.list(False)) if prices is None else prices
        rates = [self.failure_rate(u.item, rows) for u in self._units(bed)] if bed["status"] in OPEN else []
        return cost.of(figures, printer, self.preferences()["money"], pieces=len(bed["pieces"]), prices=prices, failure=sum(rates) / len(rates) if rates else 0.0)

    def quote(self, *, path: str = "", uri: str = "", model: int | None = None, copies: int = 1, material: str | None = None, colours: list[Any] | None = None, printer: str | None = None, settings: dict[str, Any] | None = None,
              slice: bool = False, matrix: Any = None) -> dict[str, Any]:
        """What some copies of a piece take and cost, without putting them in the queue."""
        source = self.source(path=path, uri=uri, model=model)
        sha, kept, kind, facts = self.measure(source["path"])
        item = {"id": "quote", "title": source["title"], "kind": kind, "shape": facts, "sha256": sha, "path": str(kept), "material": plastic(material, self.preferences()["material"]), "colours": [colour(c) for c in colours or []],
                "settings": clean_settings(settings), "pending": copies, "source_uri": source["uri"]}
        chosen = self.printer(printer) if printer else None
        unit = plan.Unit(item, 0, plan.bed_key(item), self.bands(item), estimate.piece(item), plan.outline_of(item)) if kind == "mesh" else None
        able = [p for p in ([chosen] if chosen else self.printers()) if unit is None or plan.why_not(unit, p) is None]
        use = able[0] if able else chosen or {"id": "", "name": "", "speed": "normal", "slots": 4, "bed": [256, 256, 256]}
        if not use["id"] and not self.printers():                             # none declared yet: the one the slicer used last
            seen = next(iter(self.known_printers()), None)
            use = {**use, "speed": "fast", "slots": 16, **{k: seen[k] for k in ("name", "bed", "nozzle_mm", "round", "profile")}} if seen else use
        warnings = self.warnings(item)
        if not able and self.printers():
            reason = plan.why_not(unit, use if chosen else self.printers()[0]) or "size"
            told = {"title": item["title"], "material": item["material"], "printer": use["name"] or self.printers()[0]["name"]}
            warnings.append({"code": "does_not_fit", **{lang: words.format(**told) for lang, words in zip(("es", "en"), REASONS[reason])}})
        figures, extra = self.figures_of(item, use if use["id"] else None), {}
        if slice and kind == "mesh":
            profile, out = {**(use.get("profile") or {}), "purge_factor": use.get("purge_factor", 1)}, self.data_dir / "quotes" / f"{sha[:12]}-{hashlib.sha256(dumps([item['settings'], item['colours'], use['id'], item['material'], copies, matrix]).encode()).hexdigest()[:8]}"
            index = {c: n for n, c in enumerate(dict.fromkeys(b["colour"] for b in self.bands(item)), 1)}
            try:
                made = slicing.slice_files(self.executable() or "", [slicing.Piece(kept, copies=copies, settings={"supports": estimate.supported(item), **item["settings"]}, slots={b["slot"]: index[b["colour"]] for b in self.bands(item)}, name=item["title"], matrix=matrix)],
                                           profile, out, filaments=[{"material": item["material"], "colour": c or "#c8c8c8"} for c in index], settings={"layer_mm": estimate.settings_of(item, use)["layer_mm"], **{k: v for k, v in item["settings"].items() if k in plan.WIDE}},
                                           presets=self.presets(), title=item["title"])
            except (ValueError, OSError) as error:
                made = {"ok": False, "error": str(error)}
            for old in sorted(out.parent.glob("*"), key=lambda p: p.stat().st_mtime)[:-40]:
                shutil.rmtree(old, ignore_errors=True)
            if made["ok"]:
                names = list(index)
                figures = {**{k: made[k] for k in ("source", "engine", "seconds", "layers", "height", "changes", "grams", "support_g", "purge_g")}, "filaments": [{**f, "material": item["material"], "colour": names[f["slot"] - 1] if f["slot"] <= len(names) else f["colour"]} for f in made["filaments"]]}
                extra = {"gcode": made["gcode"], "project": made["project"]}
                warnings += made["warnings"]
            else:
                extra = {"slice_error": made["error"]}
        elif copies > 1:
            figures = estimate.bed(use, item["material"], estimate.settings_of(item, use)["layer_mm"], [{"item": item, "bands": self.bands(item)}] * copies, self.ratio(use, item["material"])) if kind == "mesh" else figures
        odds = self.failure_rate(item)
        return {"ok": True, "title": item["title"], "uri": source["uri"], "sha256": sha, "copies": copies, "material": item["material"], "printer": use["id"] or None, "printer_name": use["name"], "size_mm": facts.get("size"), **figures, **extra,
                "cost": cost.of(figures, use, self.preferences()["money"], pieces=copies, prices=self.stock.prices(), failure=odds), "failure_odds": round(odds, 3), "warnings": warnings, "advice": self.advice(item, use if use["id"] else None)["advice"]}

    def spent_on(self, *, uri: str = "", item: str = "", sha: str = "") -> dict[str, Any]:
        """What the prints of a piece have cost for real, the failed ones among the good."""
        rows = [r for r in self._outcomes() if (uri and r["uri"] == uri) or (item and r["item_id"] == item) or (sha and r["sha256"] == sha)]
        beds: dict[str, dict[str, Any]] = {}
        total = grams = seconds = 0.0
        for r in rows:
            if r["bed_id"] not in beds:
                beds[r["bed_id"]] = self.bed_cost(self._bed(r["bed_id"]))
            total += beds[r["bed_id"]]["total"] * r["figures"].get("part", 1.0)
            grams += r["figures"].get("grams", 0)
            seconds += r["figures"].get("seconds", 0)
        good = sum(r["result"] == "ok" for r in rows)
        return {"ok": True, "printed": len(rows), "good": good, "failed": len(rows) - good, "grams": round(grams, 1), "seconds": round(seconds), "total": round(total, 2), "each": round(total / good, 2) if good else None,
                "currency": self.preferences()["money"]["currency"], "last": max((r["at"] for r in rows), default=None)}

    # ================================================================ what the page shows
    def bed(self, ident: str) -> dict[str, Any]:
        bed = self._bed(ident)
        found = next((b for b in self.view()["beds"] if b["id"] == bed["id"]), None)
        return found or self._bed_view(bed, {}, {}, None, None)

    def _bed_view(self, bed, printers, items, stock, prices, rows=None) -> dict[str, Any]:
        pieces = [{"id": p["id"], "item": p["item_id"], "x": p["x"], "y": p["y"], "turn": p["turn"], "result": p["result"]} for p in bed["pieces"]]
        out = {k: bed.get(k) for k in ("id", "status", "fixed", "printer_id", "material", "layer_mm", "figures", "start", "end", "clear", "attended", "started_at", "ended_at", "closed_at", "sliced", "slice_error", "warnings", "message", "result", "note",
                                      "spent", "real_s", "whole", "by_hand", "bought")}
        out.update(uri=f"hoard://vulcan/print/{bed['id']}", title=self.title(bed), pieces=pieces, project=bool(bed.get("project")), photo=f"/api/print/pictures/{bed['photo']}" if bed.get("photo") else None, filament=(stock or {}).get("beds", {}).get(bed["id"]),
                   slicing=bed["id"] in self.slicing, cost=self.bed_cost(bed, prices, rows))
        if bed["status"] not in OPEN:                                      # what is on the printer, not what the plan would choose now
            used = [self.stock.get(s) if s else None for s in bed.get("spools_used") or []]
            out["filament"] = [{**f, "spool": s["id"] if s else None, "colour_shown": (s or {}).get("colour") or f.get("colour")} for f, s in zip(bed["figures"].get("filaments") or [], [*used, *[None] * 32])]
        if bed["status"] in RUNNING:
            out["progress"] = self.progress(bed)
            out["live_photo"] = f"/api/print/live/{bed['id']}?at={int(bed['live_at'])}" if bed.get("live_at") else None
        elif bed["status"] in WAITING:
            out["progress"] = {"progress": bed.get("progress") or 0, "elapsed": bed.get("real_s"), "remaining": 0, "ends": bed["ended_at"], "over": True}
        if bed.get("slice_error"):
            out["slice_said"] = {"es": in_spanish(bed["slice_error"]), "en": bed["slice_error"]}
        if bed["status"] in OPEN and not bed.get("whole"):
            out["clashes"] = self.clashes(bed) if bed["fixed"] else []
        return out

    def view(self) -> dict[str, Any]:
        """The whole bench as it is now."""
        self.stock.refresh()
        beds = self.timeline()
        stock, prices, outcomes = self.filament_plan(beds), self.stock.prices(self.stock.list(False)), self._outcomes()
        live = self._beds(*RUNNING, *WAITING)
        shown = [self._bed_view(b, None, None, stock, prices, outcomes) for b in [*live, *beds]]
        items = []
        held: dict[str, int] = {}
        for b in beds:
            for p in b["pieces"]:
                held[p["item_id"]] = held.get(p["item_id"], 0) + 1
        ends: dict[str, float] = {}
        for b in beds:
            for p in b["pieces"]:
                ends[p["item_id"]] = max(ends.get(p["item_id"], 0), b["clear"])
        for item in self.items():
            facts, figures = item.pop("shape"), None
            whole = {**item, "shape": facts}
            figures = self.figures_of(whole)
            items.append({**item, "sha256": item["sha256"], "size": facts.get("size"), "grams": figures["grams"], "seconds": figures["seconds"], "planned": held.get(item["id"], 0), "ready_at": ends.get(item["id"]),
                          "late": bool(item["due"] and (ends.get(item["id"]) or 0) > item["due"]), "colours_shown": [b["colour"] for b in self.bands(whole)], "warnings": self.warnings(whole), "advice": self.advice(whole, rows=outcomes)})
        printers = []
        for p in self.printers():
            state = {k: v for k, v in (self.states.get(p["id"]) or {}).items() if k != "asked"}
            link = {k: v for k, v in (p.get("link") or {}).items() if k not in ("key", "password")}
            link["has_key"] = bool((p.get("link") or {}).get("key") or (p.get("link") or {}).get("password"))
            busy = next((b for b in live if b["printer_id"] == p["id"]), None)
            printers.append({**p, "link": link, "live": state, "remote": link["kind"] != "by_hand", "camera": link["kind"] != "by_hand", "bed_now": busy["id"] if busy else None, "tower": plan.tower(p)})
        spools = self.stock.list(False)
        last = self.db.one("SELECT what FROM undo ORDER BY id DESC LIMIT 1")
        left = [r for r in self.db.setting("left", []) if any(i["id"] == r["item"] and i["pending"] for i in items)]
        for r in left:
            r["words"] = _left_words(r, printers)
        return {"ok": True, "version": self.version, "now": self.clock(), "planning": self.planning, "planned_at": self.db.setting("planned_at"), "printers": printers, "items": items, "beds": shown, "left": left, "spools": spools,
                "home": self.stock.home, "buy": stock["buy"], "undo": json.loads(last["what"]) if last else None, "preferences": self.preferences(), "presence": self.presence().spans[:20], "slicer": bool(self.executable()),
                "materials": list(PLASTICS), "faults": {k: dict(zip(("es", "en"), v)) for k, v in lessons.FAULTS.items()}}

    def shape_of(self, sha: str) -> dict[str, Any]:
        facts = self._facts(sha)
        return {k: facts.get(k) for k in ("size", "outline", "picture", "bands", "footprint", "overhang", "contact", "volume")}

    def history(self, limit: int = 60, q: str = "") -> list[dict[str, Any]]:
        out = []
        for bed in sorted(self._beds("closed"), key=lambda b: -(b["closed_at"] or 0)):
            title = self.title(bed)
            if q and q.casefold() not in title.casefold():
                continue
            rows = self.db.query("SELECT title, result, faults FROM outcomes WHERE bed_id = ?", (bed["id"],))
            printer = next((p["name"] for p in self.printers() if p["id"] == bed["printer_id"]), "")
            out.append({"id": bed["id"], "title": title, "printer": printer, "printer_id": bed["printer_id"], "started_at": bed["started_at"], "ended_at": bed["ended_at"], "result": bed.get("result"), "note": bed.get("note"),
                        "photo": f"/api/print/pictures/{bed['photo']}" if bed.get("photo") else None, "seconds": bed.get("real_s"), "planned_s": bed["figures"]["seconds"], "grams": round(sum(bed.get("spent") or []), 1), "cost": self.bed_cost(bed),
                        "good": sum(r["result"] == "ok" for r in rows), "failed": sum(r["result"] != "ok" for r in rows), "faults": sorted({f for r in rows for f in json.loads(r["faults"])})})
            if len(out) >= limit:
                break
        return out

    def totals(self, days: int = 30) -> dict[str, Any]:
        """Figures of the last days: prints, grams, hours, money, and what fails most by plastic and printer."""
        since = self.clock() - days * 86400
        beds = [b for b in self._beds("closed") if (b["ended_at"] or 0) >= since]
        rows = [r for r in self._outcomes() if r["at"] >= since]
        names = {p["id"]: p["name"] for p in self.printers()}
        groups: dict[tuple[str, str], list[int]] = {}
        faults: dict[str, int] = {}
        for r in rows:
            row = groups.setdefault((names.get(r["printer_id"], ""), r["material"]), [0, 0])
            row[0] += 1
            row[1] += r["result"] != "ok"
            for f in r["faults"]:
                faults[f] = faults.get(f, 0) + 1
        costs = [self.bed_cost(b) for b in beds]
        return {"days": days, "beds": len(beds), "pieces": len(rows), "failed": sum(r["result"] != "ok" for r in rows), "grams": round(sum(sum(b.get("spent") or []) for b in beds)), "hours": round(sum(b.get("real_s") or 0 for b in beds) / 3600, 1),
                "cost": round(sum(c["total"] for c in costs), 2), "by_printer": [{"printer": k[0], "material": k[1], "pieces": v[0], "failed": v[1]} for k, v in sorted(groups.items())], "faults": dict(sorted(faults.items(), key=lambda kv: -kv[1]))}


REASONS = {
    "material": ("{title}: {printer} no imprime {material}", "{title}: {printer} does not print {material}"), "colours": ("{title} lleva más colores de los que admite {printer}", "{title} has more colours than {printer} takes"),
    "height": ("{title} es más alta que {printer}", "{title} is taller than {printer}"), "size": ("{title} no cabe en la cama de {printer}", "{title} does not fit on the bed of {printer}"),
    "nozzle": ("{title} pide otra boquilla que la de {printer}", "{title} asks for another nozzle than the one of {printer}"), "chosen": ("{title} está pedida para otra impresora", "{title} is meant for another printer"),
    "later": ("{title} no cabe en las próximas semanas", "{title} does not fit in the coming weeks"),
}


def _left_words(row: dict[str, Any], printers: list[dict[str, Any]]) -> dict[str, str]:
    names = {p["id"]: p["name"] for p in printers}
    said = [(REASONS.get(why, REASONS["size"]), names.get(p, "")) for p, why in (row.get("reasons") or {}).items()]
    if not said:
        return {"es": "No hay ninguna impresora encendida para el plan", "en": "No printer is available to the plan"}
    (es, en), name = said[0]
    whole = " y ".join(names.values()) if len({w for w in (row.get("reasons") or {}).values()}) == 1 and len(names) > 1 else name
    more = {"title": row["title"], "material": row.get("material") or ""}
    return {"es": es.format(printer=whole, **more), "en": en.format(printer=whole.replace(" y ", " and "), **more)}


def _jpeg(data: bytes, side: int) -> bytes:
    import io

    from PIL import Image, ImageOps

    image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    image.thumbnail((side, side))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=86)
    return out.getvalue()


def _missing():
    raise LookupError("That piece is not in the queue.")


def item_path(bench: Bench, item: dict[str, Any]) -> str:
    if item.get("path"):
        return item["path"]
    return bench.db.one("SELECT path FROM items WHERE id = ?", (item["id"],))["path"]


def _slug(text: str) -> str:
    import unicodedata

    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-")[:48] or "cama"


def _hour(at: float) -> str:
    from datetime import datetime

    return datetime.fromtimestamp(at).strftime("%H:%M")

