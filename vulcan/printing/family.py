"""The beds and the queue as things of the family. Read from the store on disk, so they show with the module off."""

from __future__ import annotations

import json
import time
import zlib
from datetime import datetime
from pathlib import Path

from ..hoard_link import fam_materials as fm
from .plastics import name_of

WORDS = {"planned": ("Por laminar", "To slice"), "ready": ("Lista", "Ready"), "printing": ("Imprimiendo", "Printing"), "paused": ("En pausa", "Paused"), "finished": ("Terminada, sin quitar", "Finished, still on"),
         "failed": ("Se ha parado", "Stopped"), "closed": ("Hecha", "Done")}


def lasts(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60:02d} min" if minutes < 600 else f"{round(minutes / 60)} h"


def when(at: float | None) -> str:
    if not at:
        return ""
    day = datetime.fromtimestamp(at)
    names = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
    return day.strftime("%H:%M") if day.date() == datetime.now().date() else f"{names[day.weekday()]} {day.day}, {day:%H:%M}"


class Store:
    def __init__(self, home):
        self.home = home

    @property
    def folder(self) -> Path:
        return self.home.folder("print")

    def read(self, sql: str, args=()):
        db = self.home.open(self.folder / "prints.db")
        if db is None:
            return []
        with db as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]


class Beds(Store):
    """What is on the printers, what comes next and what has been printed."""

    def _rows(self, ident=None, limit=200):
        where, args = ("WHERE b.id = ?", (str(ident),)) if ident is not None else ("WHERE b.status != 'planned' OR b.fixed = 1", ())
        rows = self.read(f"SELECT b.*, p.data AS printer FROM beds b LEFT JOIN printers p ON p.id = b.printer_id {where} ORDER BY b.updated_at DESC LIMIT ?", (*args, limit))
        for r in rows:
            r["data"], r["printer"] = json.loads(r["data"]), json.loads(r["printer"] or "{}")
            r["items"] = self.read("SELECT i.title, i.material, COUNT(*) AS n FROM placements p JOIN items i ON i.id = p.item_id WHERE p.bed_id = ? GROUP BY i.id ORDER BY n DESC", (r["id"],))
        return rows

    @staticmethod
    def title(r) -> str:
        names = [f"{i['n']} × {i['title']}" if i["n"] > 1 else i["title"] for i in r["items"]]
        return ", ".join(names[:2]) + (f" +{len(names) - 2}" if len(names) > 2 else "") or "Cama"

    @staticmethod
    def left(r) -> float:
        whole, done = float(r["data"].get("figures", {}).get("seconds") or 0), float(r["data"].get("progress") or 0)
        if r["data"].get("by_hand") and r["started_at"]:
            return max(0.0, r["started_at"] + whole - time.time())
        said, since = r["data"].get("remaining"), time.time() - float(r["data"].get("seen") or time.time())
        return max(0.0, (float(said) if said is not None else whole * (1 - done)) - (0.0 if r["status"] == "paused" else since))

    def summary(self, r) -> str:
        name, figures = r["printer"].get("name", ""), r["data"].get("figures", {})
        if r["status"] == "printing":
            left = self.left(r)
            return f"{name}, quedan {lasts(left)}, acaba {when(time.time() + left)}"
        if r["status"] in ("finished", "failed", "paused"):
            return f"{name}, {WORDS[r['status']][0].lower()}"
        if r["status"] == "closed":
            return f"{name}, {lasts(r['data'].get('real_s') or figures.get('seconds') or 60)}, {sum(r['data'].get('spent') or [figures.get('grams') or 0]):.0f} g"
        return f"{name}, {lasts(figures.get('seconds') or 60)}, {figures.get('grams') or 0:.0f} g"

    def formats(self, r) -> list[str]:
        return [f for f, p in (("print/gcode", r["data"].get("gcode")), ("mesh/3mf", r["data"].get("project"))) if p and Path(p).is_file()] + ["image/png"]

    def rows(self, query):
        out = []
        for r in self._rows(query.id, query.limit):
            title = self.title(r)
            if query.text and not all(w in title.casefold() for w in query.text.casefold().split()):
                continue
            step = round(float(r["data"].get("progress") or 0) * 20)                  # a new revision every 5 %
            out.append(fm.thing("print", r["id"], title, updated=r["updated_at"], created=r["created_at"], revision=f"{r['status']}-{step}-{r['data'].get('moved') or 0}-{int(r['data'].get('live_at') or 0)}", summary=self.summary(r), formats=self.formats(r)))
        return out

    def _picture(self, r) -> Path | None:
        photo = r["data"].get("photo")
        if photo and (self.folder / "pictures" / photo).is_file():
            return self.folder / "pictures" / photo
        live = self.folder / "live" / f"{r['id']}.jpg"
        return live if r["status"] in ("printing", "paused") and live.is_file() else None

    def _drawn(self, r) -> Path:
        """The bed from above, drawn again when its pieces move."""
        from ..hoard_link.atomic import write_bytes_atomic
        from . import drawing

        spots = self.read("SELECT p.id, p.x, p.y, p.turn, s.facts, i.data, i.kind FROM placements p JOIN items i ON i.id = p.item_id JOIN shapes s ON s.sha256 = i.sha256 WHERE p.bed_id = ?", (r["id"],))
        target = self.folder / "drawn" / f"{r['id']}-{zlib.crc32(repr(sorted((s['id'], s['x'], s['y'], s['turn']) for s in spots)).encode()):x}.png"
        if not target.is_file():
            pieces = []
            for s in spots:
                facts, data = json.loads(s["facts"]), json.loads(s["data"])
                if s["kind"] == "mesh":
                    shown = (data.get("colours") or [None])[0] or next((b["colour"] for b in facts.get("bands") or []), None)
                    pieces.append({"id": s["id"], "x": s["x"], "y": s["y"], "turn": s["turn"], "size": facts["size"], "picture": facts["picture"], "colour": shown})
            write_bytes_atomic(target, drawing.bed({"bed": r["printer"].get("bed") or [220, 220, 220]}, pieces))
        return target

    def preview(self, ident):
        for r in self._rows(ident):
            figures, photo = r["data"].get("figures", {}), self._picture(r)
            facts = [(("Estado", "State"), WORDS[r["status"]][0]), (("Impresora", "Printer"), r["printer"].get("name"))]
            if r["status"] in ("printing", "paused"):
                done = float(r["data"].get("progress") or 0)
                if r["data"].get("by_hand") and r["started_at"]:
                    done = min(0.99, (time.time() - r["started_at"]) / max(1.0, float(figures.get("seconds") or 1)))
                facts += [(("Va por", "Progress"), f"{done * 100:.0f} %"), (("Queda", "Left"), lasts(self.left(r))), (("Acaba", "Ends"), when(time.time() + self.left(r)))]
            else:
                facts += [(("Dura", "Takes"), lasts(r["data"].get("real_s") or figures.get("seconds") or 60))]
            facts += [(("Filamento", "Filament"), ", ".join(f"{f['grams']:.0f} g {f['material']} {name_of(f.get('colour'))[0] if f.get('colour') else ''}".strip() for f in figures.get("filaments") or []))]
            table = fm.table(["Pieza", "Copias"], [[i["title"], i["n"]] for i in r["items"]])
            return [b for b in (fm.image(photo, self.title(r)) if photo else None, fm.image(self._drawn(r), self.title(r)), fm.facts([f for f in facts if f[1]]), table) if b]
        return None

    def material(self, ident, type_):
        for r in self._rows(ident):
            path = {"print/gcode": r["data"].get("gcode"), "mesh/3mf": r["data"].get("project")}.get(type_) if type_ != "image/png" else self._drawn(r)
            return fm.file(path, type_, name=f"{self.title(r)}{Path(path).suffix}") if path and Path(path).is_file() else None
        return None


class Pieces(Store):
    """The lines of the queue."""

    def _rows(self, ident=None, limit=200):
        where, args = ("i.id = ?", (str(ident),)) if ident is not None else ("i.status = 'queued'", ())
        rows = self.read(f"SELECT i.*, s.facts FROM items i JOIN shapes s ON s.sha256 = i.sha256 WHERE {where} ORDER BY i.updated_at DESC LIMIT ?", (*args, limit))
        for r in rows:
            r["data"], r["facts"] = json.loads(r["data"]), json.loads(r["facts"])
        return rows

    def rows(self, query):
        out = []
        for r in self._rows(query.id, query.limit):
            if query.text and not all(w in r["title"].casefold() for w in query.text.casefold().split()):
                continue
            words = [f"{r['done']} de {r['copies']}" if r["copies"] > 1 else "", r["material"], f"para {when(r['due'])}" if r["due"] else ""]
            out.append(fm.thing("print-item", r["id"], r["title"], updated=r["updated_at"], created=r["created_at"], revision=f"{r['sha256'][:12]}-{r['done']}-{r['copies']}", summary=", ".join(w for w in words if w),
                                formats=["print/gcode"] if r["kind"] == "gcode" else ["mesh/" + Path(r["path"]).suffix.lstrip(".").lower()]))
        return out

    def preview(self, ident):
        for r in self._rows(ident):
            facts = fm.facts([(("Hechas", "Printed"), f"{r['done']} de {r['copies']}"), (("Material", "Plastic"), r["material"]), (("Para", "Due"), when(r["due"])),
                              (("Medidas", "Size"), " × ".join(f"{v:.0f}" for v in r["facts"].get("size") or []) + " mm" if r["facts"].get("size") else "")])
            return [b for b in (fm.mesh(r["path"], size_mm=r["facts"].get("size")) if r["kind"] == "mesh" and Path(r["path"]).suffix.lower() in (".stl", ".glb") and Path(r["path"]).is_file() else None, facts) if b]
        return None

    def material(self, ident, type_):
        for r in self._rows(ident):
            path = Path(r["path"])
            return fm.file(path, type_, name=r["title"] + path.suffix) if path.is_file() else None
        return None
