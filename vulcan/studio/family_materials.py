"""What the studio holds, takes and gives for the rest of the family (docs/commons/materials.md of the Hub).

Seven kinds: library models, parts to measure, figures with relief, generated meshes, silhouettes, measured CAD parts and map
models, plus the shared projects. Everything here reads the stores on disk (read-only), so the family sees them with the engines off."""

from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import struct
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .. import print_weight
from ..printing import colours, family as print_family
from ..hoard_link import fam_materials as fm
from ..hoard_link.atomic import write_bytes_atomic

APP = "vulcan"
MESHES = {"mesh/stl": "stl", "mesh/3mf": "3mf", "mesh/obj": "obj", "mesh/glb": "glb"}
LIGHT_BYTES = 8_000_000


def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _day(ts) -> str:
    try:
        return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


def _size(values) -> str:
    if not isinstance(values, list) or not all(isinstance(v, (int, float)) for v in values):
        return ""
    return " × ".join(f"{float(v):.1f}".removesuffix(".0").replace(".", ",") for v in values) + " mm"


def _digest(*parts) -> str:
    return "r-" + hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:16]


def _text_match(query, *texts) -> bool:
    return not query.text or all(word in fm._fold(" ".join(str(t or "") for t in texts)) for word in fm._fold(query.text).split())


def _bytes(value) -> bytes:
    return value.encode("utf-8") if isinstance(value, str) else bytes(value)


class Things:
    """The stores behind the kinds. ``paths`` gives the data folder of each module (the studio may keep them elsewhere)."""

    def __init__(self, data_dir, paths, projects):
        self.data_dir, self.paths, self.projects = Path(data_dir), paths, projects
        self.kinds = {"model": Models(self), "figure": Figures(self), "generation": Generations(self), "silhouette": Silhouettes(self),
                      "part": Parts(self), "piece": Pieces(self), "terrain": Terrains(self), "project": Shared(self),
                      "print": print_family.Beds(self), "print-item": print_family.Pieces(self)}

    def folder(self, module: str) -> Path:
        return Path(self.paths(module))

    def open(self, path: Path):
        """A read-only connection, or None when the store does not exist yet."""
        if not path.is_file():
            return None
        db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
        db.row_factory = sqlite3.Row
        return closing(db)

    def exports(self) -> Path:
        return self.data_dir / "exports" / "family"

    # ---- the three functions of the contract
    def things(self, query):
        found = []
        for name, kind in self.kinds.items():
            if query.wants(name):
                found += kind.rows(query)
        return found

    def preview(self, ref):
        kind = self.kinds.get(ref.kind)
        return kind.preview(ref.id) if kind else None

    def material(self, ref, type_):
        kind = self.kinds.get(ref.kind)
        return kind.material(ref.id, type_) if kind else None

    # ---- meshes
    def converted(self, source: Path, type_: str, stem: str) -> Path:
        """``source`` in another mesh format, in millimetres with Z up (GLB: metres with Y up). Kept per version of the file."""
        suffix = MESHES[type_]
        if source.suffix.lower() == "." + suffix:
            return source
        info = source.stat()
        name = re.sub(r"[^\w-]+", "-", stem).strip("-")[:60] or "model"
        target = self.exports() / f"{name}-{hashlib.sha256(f'{source}|{info.st_mtime_ns}|{info.st_size}'.encode()).hexdigest()[:10]}.{suffix}"
        if target.is_file():
            return target
        from ..geometry import _load

        if suffix == "glb" and source.suffix.lower() == ".3mf":
            from .. import figure

            skin = figure.read(source)
            if skin.colours is not None:
                write_bytes_atomic(target, figure.as_glb(skin))
                return target
        mesh = _load(source).copy()
        if suffix == "glb":
            mesh.apply_transform([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]])
            mesh.apply_scale(0.001)
        elif suffix == "3mf":
            mesh.units = "mm"
        write_bytes_atomic(target, _bytes(mesh.export(file_type=suffix)))
        return target

    def poster(self, source: Path, stem: str):
        """A small picture of a mesh in its colours, or None when it cannot be drawn. Kept per version of the file."""
        info = source.stat()
        name = re.sub(r"[^\w-]+", "-", stem).strip("-")[:60] or "model"
        version = hashlib.sha256(f"{source}|{info.st_mtime_ns}|{info.st_size}".encode()).hexdigest()[:10]
        target = self.exports() / f"{name}-{version}.webp"
        if not target.is_file():
            from ..figure import poster

            try:
                poster(source, target)
            except Exception:  # noqa: BLE001 - the picture it was made from does as well
                return None
        return target

    def shown(self, source: Path, stem: str, *, size=None, image=None):
        """The mesh block of a preview: the GLB as it is when it is light, a painted 3MF in its colours, else a light STL."""
        try:
            as_is = source.suffix.lower() == ".glb" and source.stat().st_size <= LIGHT_BYTES
            path = source if as_is else self.converted(source, "mesh/glb" if len(colours.read(source)) > 1 else "mesh/stl", stem)
        except Exception:  # noqa: BLE001 - a mesh that cannot be read still shows its picture and its facts
            return fm.image(image) if image else None
        return fm.mesh(path, size_mm=size, image=image)


class Models:
    """The library: ``vulcan-hoard.db``."""

    COLUMNS = ("m.id, m.name, m.path, m.format, m.sha256, m.bbox_x, m.bbox_y, m.bbox_z, m.volume_cm3, m.surface_cm2, m.triangles, m.watertight, m.bodies, "
               "m.thumb_path, m.notes, m.tags, m.collection, m.file_modified_at, m.file_created_at, m.scanned_at, m.status")

    def __init__(self, home: Things):
        self.home = home

    def _db(self):
        return self.home.open(self.home.folder("library") / "vulcan-hoard.db")

    def rows(self, query):
        db = self._db()
        if db is None:
            return []
        where, args = ["m.status != 'error'"], []
        if query.id is not None:
            where, args = ["m.id = ?"], [int(query.id) if str(query.id).isdigit() else 0]
        for word in query.text.split() if query.id is None else []:
            where.append("(m.name LIKE ? OR m.tags LIKE ? OR m.notes LIKE ? OR m.collection LIKE ?)")
            args += [f"%{word}%"] * 4
        if query.since is not None and query.id is None:
            where.append("COALESCE(m.file_modified_at, m.scanned_at) >= ?")
            args.append(query.since.timestamp())
        with db as conn:
            rows = conn.execute(f"SELECT {self.COLUMNS} FROM models m WHERE {' AND '.join(where)} ORDER BY COALESCE(m.file_modified_at, m.scanned_at) DESC LIMIT ?",
                                (*args, query.limit)).fetchall()
            settings = _print_settings(conn)
        return [self._thing(row, settings, matched=bool(query.text)) for row in rows]

    def _thing(self, row, settings, matched=False):
        size = [row["bbox_x"], row["bbox_y"], row["bbox_z"]] if row["bbox_x"] is not None else None
        weight = _weight(row, settings)
        facts = [_size(size), f"{weight['grams']:.0f} g {weight['name']}" if weight else "", row["collection"] or ""]
        original = f"mesh/{row['format']}"
        formats = [f for f in dict.fromkeys([original, "mesh/stl", "mesh/3mf", "mesh/glb", "mesh/obj"]) if f in MESHES] + ["image/png"]
        return fm.thing("model", row["id"], row["name"], updated=row["file_modified_at"] or row["scanned_at"], created=row["file_created_at"],
                        revision=(row["sha256"] or "")[:32] or None, summary=", ".join(f for f in facts if f), matched=matched, formats=formats)

    def _row(self, ident):
        db = self._db()
        if db is None or not str(ident).isdigit():
            return None, None
        with db as conn:
            return conn.execute(f"SELECT {self.COLUMNS} FROM models m WHERE m.id = ?", (int(ident),)).fetchone(), _print_settings(conn)

    def preview(self, ident):
        row, settings = self._row(ident)
        if row is None:
            return None
        path, thumb = Path(row["path"]), Path(row["thumb_path"] or "")
        size = [row["bbox_x"], row["bbox_y"], row["bbox_z"]] if row["bbox_x"] is not None else None
        picture = thumb if row["thumb_path"] and thumb.is_file() else None
        weight = _weight(row, settings)
        blocks = [self.home.shown(path, row["name"], size=size, image=picture) if path.is_file() else picture and fm.image(picture, row["name"]),
                  fm.facts([(("Medidas", "Size"), _size(size)), (("Peso impreso", "Printed weight"), weight and f"≈ {weight['grams']:.0f} g {weight['name']}"),
                            (("Volumen", "Volume"), row["volume_cm3"] and f"{row['volume_cm3']:.1f} cm³"), (("Malla", "Mesh"), _mesh_words(row["watertight"], row["bodies"])),
                            (("Triángulos", "Triangles"), row["triangles"]), (("Archivo", "File"), path.name),
                            (("Etiquetas", "Tags"), ", ".join(json.loads(row["tags"] or "[]")))])]
        if row["notes"]:
            blocks.append(fm.text(row["notes"]))
        return [b for b in blocks if b]

    def material(self, ident, type_):
        row, _ = self._row(ident)
        if row is None or not Path(row["path"]).is_file():
            return None
        if type_ == "image/png":
            return fm.file(self._picture(row), type_, name=f"{row['name']}.png")
        path = self.home.converted(Path(row["path"]), type_, row["name"])
        return fm.file(path, type_, name=f"{row['name']}{path.suffix}")

    def _picture(self, row):
        target = self.home.exports() / f"model-{row['id']}-{(row['sha256'] or '0')[:10]}.png"
        if not target.is_file():
            from ..geometry import _load
            from ..thumbnail import render

            mesh, buffer = _load(Path(row["path"])), io.BytesIO()
            render(mesh.vertices, mesh.faces, 1024, adaptive=False).save(buffer, "PNG")
            write_bytes_atomic(target, buffer.getvalue())
        return target


def _weight(row, settings):
    """The printed weight, unless the size says that the file is not in millimetres."""
    sides = [row["bbox_x"] or 0, row["bbox_y"] or 0, row["bbox_z"] or 0]
    return print_weight.of_model(dict(row), settings) if 1 <= max(sides) <= 1500 else None


def _mesh_words(watertight, bodies) -> str:
    closed = "" if watertight is None else "cerrada" if watertight else "abierta"
    return closed + (f", {bodies} cuerpos" if bodies and bodies > 1 else "")


def _print_settings(conn):
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (print_weight.KEY,)).fetchone()
        return print_weight.clean(json.loads(row["value"])) if row else None
    except (sqlite3.Error, ValueError, TypeError):
        return None


class Figures:
    """Figures and reliefs (Gepetto): one folder per project with ``project.json``."""

    def __init__(self, home: Things):
        self.home = home

    def _all(self, ident=None):
        root = self.home.folder("gepetto")
        if ident is not None:
            files = [root / ident / "project.json"] if re.fullmatch(r"[a-f0-9]{12}", str(ident)) else []
        else:
            files = root.glob("*/project.json") if root.is_dir() else []
        for file in files:
            project = _json(file)
            if isinstance(project, dict) and project.get("id"):
                yield file.parent, project

    @staticmethod
    def _pictures(folder, project):
        found = [(folder / f"{a.get('id')}_preview.png", a.get("name") or "") for a in project.get("assets") or []]
        return [(path, name) for path, name in found if path.is_file()]

    @staticmethod
    def _mesh(folder, project):
        for model in reversed(project.get("models") or []):
            path = folder / "sources" / str(model.get("file") or "")
            if path.suffix.lower() == ".glb" and path.is_file():
                return path
        return None

    def rows(self, query):
        out = []
        for folder, p in self._all(query.id):
            if not _text_match(query, p.get("name")):
                continue
            count = len(p.get("assets") or [])
            words = [f"{count} {'textura' if count == 1 else 'texturas'}", "relieve aprobado" if p.get("approved") else ""]
            formats = [f for f, there in (("mesh/glb", self._mesh(folder, p)), ("image/png", self._pictures(folder, p))) if there]
            out.append(fm.thing("figure", p["id"], p.get("name"), updated=p.get("updated"), revision=f"r{p.get('revision', 0)}",
                                summary=", ".join(w for w in words if w), formats=formats))
        return out

    def preview(self, ident):
        for folder, p in self._all(ident):
            mesh, pictures = self._mesh(folder, p), self._pictures(folder, p)
            blocks = [self.home.shown(mesh, p.get("name") or ident, image=pictures[0][0] if pictures else None) if mesh else None,
                      fm.gallery([fm.image(*one) for one in pictures]) if pictures else None,
                      fm.facts([(("Texturas", "Textures"), len(p.get("assets") or [])), (("Mallas", "Meshes"), len(p.get("models") or [])),
                                (("Revisión", "Revision"), p.get("revision"))])]
            return [b for b in blocks if b]
        return None

    def material(self, ident, type_):
        for folder, p in self._all(ident):
            pictures = self._pictures(folder, p)
            path = self._mesh(folder, p) if type_ == "mesh/glb" else pictures[0][0] if type_ == "image/png" and pictures else None
            return fm.file(path, type_, name=f"{p.get('name')}{path.suffix}") if path else None
        return None


class Generations:
    """Meshes made from pictures (Daedalus): finished jobs of ``daedalus.db``."""

    def __init__(self, home: Things):
        self.home = home

    def _rows(self, ident=None, limit=500):
        db = self.home.open(self.home.folder("daedalus") / "daedalus.db")
        if db is None:
            return []
        with db as conn:
            sql = "SELECT j.*, i.path AS image_path FROM jobs j LEFT JOIN images i ON i.id = j.image_id WHERE j.status = 'complete'"
            rows = conn.execute(sql + " AND j.id = ?", (str(ident),)).fetchall() if ident is not None else \
                conn.execute(sql + " ORDER BY j.updated DESC LIMIT ?", (limit,)).fetchall()
        return [{**dict(r), "result": json.loads(r["result"] or "{}")} for r in rows]

    def _mesh(self, job):
        folder = self.home.folder("daedalus") / "jobs" / job["id"]
        for name in (job["result"].get("files") or {}).values():
            if isinstance(name, str) and name.lower().endswith(".glb") and (folder / name).is_file():
                return folder / name
        return None

    @staticmethod
    def _picture(job):
        return Path(job["image_path"]) if job["image_path"] and Path(job["image_path"]).is_file() else None

    def rows(self, query):
        out = []
        for job in self._rows(query.id, query.limit):
            if not _text_match(query, job["title"]):
                continue
            faces = job["result"].get("faces") or job["result"].get("triangles")
            formats = ["mesh/glb", "mesh/stl"] if self._mesh(job) else []
            out.append(fm.thing("generation", job["id"], job["title"], updated=job["updated"], created=job["created"], revision=_digest(job["id"], job["updated"]),
                                summary=f"{faces:,} triángulos".replace(",", ".") if isinstance(faces, int) else "",
                                formats=[*formats, "image/png"] if self._picture(job) else formats))
        return out

    def preview(self, ident):
        for job in self._rows(ident):
            mesh, picture = self._mesh(job), self._picture(job)
            return [b for b in (self.home.shown(mesh, job["title"], image=self.home.poster(mesh, job["title"]) or picture) if mesh else None,
                                fm.image(picture, job["title"]) if picture else None,
                                fm.facts([(("Creado", "Created"), _day(job["created"])), (("Origen", "Made from"), job["kind"])])) if b]
        return None

    def material(self, ident, type_):
        for job in self._rows(ident):
            path = self._picture(job) if type_ == "image/png" else self._mesh(job)
            if path is None:
                return None
            if type_ != "image/png":
                path = self.home.converted(path, type_, job["title"])
            return fm.file(path, type_, name=f"{job['title']}{path.suffix}")
        return None


class Silhouettes:
    """Drawings to extrude (Plato): one JSON per document."""

    def __init__(self, home: Things):
        self.home = home

    def _all(self, ident=None):
        folder = self.home.folder("plato") / "documents" / "documents"
        if ident is not None:
            files = [folder / f"{ident}.json"] if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", str(ident)) else []
        else:
            files = folder.glob("*.json") if folder.is_dir() else []
        for file in files:
            document = (_json(file) or {}).get("document")
            if isinstance(document, dict):
                yield file, document

    def _file(self, file, document, suffix) -> Path:
        from .silhouette_files import stl_of, svg_of

        target = self.home.exports() / f"{document['id']}-{file.stat().st_mtime_ns:x}.{suffix}"
        if not target.is_file():
            write_bytes_atomic(target, svg_of(document).encode("utf-8") if suffix == "svg" else stl_of(document))
        return target

    def rows(self, query):
        out = []
        for file, d in self._all(query.id):
            count = len(d.get("layers") or {})
            if not count or not _text_match(query, d.get("name")):          # a blank canvas is not a drawing yet
                continue
            out.append(fm.thing("silhouette", d["id"], d.get("name"), updated=file.stat().st_mtime, revision=f"r{d.get('revision', 0)}",
                                summary=f"{count} {'capa' if count == 1 else 'capas'}, {_thickness(d)}"))
        return out

    def preview(self, ident):
        for file, d in self._all(ident):
            facts = fm.facts([(("Capas", "Layers"), len(d.get("layers") or {})),
                              (("Lienzo", "Canvas"), f"{d['canvas']['width_mm']:g} × {d['canvas']['height_mm']:g} mm"),
                              (("Grosor", "Thickness"), _thickness(d))])
            if not d.get("layers"):
                return [facts]
            return [fm.image(self._file(file, d, "svg"), d.get("name") or ""), fm.mesh(self._file(file, d, "stl")), facts]
        return None

    def material(self, ident, type_):
        for file, d in self._all(ident):
            if not d.get("layers"):
                return None
            suffix = "svg" if type_ == "design/svg" else "stl"
            return fm.file(self._file(file, d, suffix), type_, name=f"{d.get('name')}.{suffix}")
        return None


def _thickness(document) -> str:
    base = float(document.get("default_extrusion_mm") or 3)
    found = sorted({float(layer.get("extrusion_mm") or base) for layer in (document.get("layers") or {}).values()} or {base})
    return (f"{found[0]:g} mm" if len(found) == 1 else f"{found[0]:g} a {found[-1]:g} mm").replace(".", ",")


class Parts:
    """Measured CAD parts (Heron): finished builds and the latest revision of each constrained part."""

    def __init__(self, home: Things):
        self.home = home

    def _all(self, ident=None):
        root = self.home.folder("heron")
        db = self.home.open(root / "cad.sqlite3")
        if db is not None:
            with db as conn:
                rows = conn.execute("SELECT id, recipe, result FROM builds WHERE state = 'finished' ORDER BY rowid DESC").fetchall()
            for r in rows:
                if ident in (None, r["id"]):
                    result = json.loads(r["result"] or "{}")
                    yield r["id"], json.loads(r["recipe"]).get("title"), root / r["id"], 1, result.get("volume_mm3"), result.get("bounds_mm")
        db = self.home.open(root / "parts.sqlite3")
        if db is not None:
            with db as conn:
                rows = conn.execute("SELECT part_id, MAX(revision) AS revision, spec, result FROM revisions GROUP BY part_id").fetchall()
            for r in rows:
                if ident in (None, f"part-{r['part_id']}"):
                    result = json.loads(r["result"] or "{}")
                    checks = result.get("checks") if isinstance(result.get("checks"), dict) else {}
                    yield (f"part-{r['part_id']}", json.loads(r["spec"]).get("title"), root / "parts" / r["part_id"] / f"r{r['revision']}", r["revision"],
                           result.get("volume_mm3") or checks.get("volume_mm3"), result.get("bounds_mm") or checks.get("bounds_mm"))

    def rows(self, query):
        out = []
        for ident, title, folder, revision, _volume, size in self._all(query.id):
            stl = folder / "model.stl"
            if not stl.is_file() or not _text_match(query, title):
                continue
            info = stl.stat()
            out.append(fm.thing("part", ident, _one_language(title), updated=info.st_mtime, revision=_digest(ident, revision, info.st_size, info.st_mtime_ns),
                                summary=_size(size or fm.stl_size(str(stl)))))
        return out

    def preview(self, ident):
        for _id, _title, folder, revision, volume, _size_mm in self._all(ident):
            stl = folder / "model.stl"
            if not stl.is_file():
                return None
            drawings = [fm.image(folder / f"{name}.svg", label) for name, label in (("isometric", "Isométrica"), ("front", "Alzado"), ("top", "Planta"), ("sketch", "Boceto"))
                        if (folder / f"{name}.svg").is_file()]
            return [fm.mesh(stl), *([fm.gallery(drawings)] if drawings else []),
                    fm.facts([(("Volumen", "Volume"), f"{volume / 1000:.1f} cm³" if isinstance(volume, (int, float)) else ""), (("Revisión", "Revision"), revision)])]
        return None

    def material(self, ident, type_):
        for _id, title, folder, *_rest in self._all(ident):
            path = folder / ("model.step" if type_ == "mesh/step" else "model.stl")
            return fm.file(path, type_, name=f"{_one_language(title)}{path.suffix}") if path.is_file() else None
        return None


class Pieces:
    """Parts to measure (the page of the pieces in the CAD module): the files made for each one's last change."""

    FILES = {"mesh/3mf": "plate.3mf", "mesh/stl": "whole.stl", "mesh/step": "part.step", "image/png": "picture.png"}
    PLASTIC = {"pla": "PLA", "petg": "PETG", "abs": "ABS", "asa": "ASA", "tpu": "TPU", "pa": "Nylon", "pc": "PC", "pla-cf": "PLA-CF", "petg-cf": "PETG-CF"}

    def __init__(self, home: Things):
        self.home = home

    def _all(self, ident=None, limit=500):
        """``(row, folder, made)`` of each piece; ``folder`` is None while its files are being made."""
        root = self.home.folder("heron") / "pieces"
        db = self.home.open(root / "pieces.sqlite3")
        if db is None:
            return
        with db as conn:
            sql = "SELECT id, title, asked, place, head, created, updated FROM pieces WHERE deleted IS NULL"
            rows = conn.execute(sql + " AND id = ?", (str(ident),)).fetchall() if ident is not None else conn.execute(sql + " ORDER BY updated DESC LIMIT ?", (limit,)).fetchall()
        for row in rows:
            kept = sorted((root / "files" / row["id"]).glob("*/made.json"), key=lambda p: p.stat().st_mtime, reverse=True)
            made = [(p.parent, _json(p) or {}) for p in kept]
            now = next((one for one in made if one[1].get("step") == row["head"]), made[0] if made else (None, {}))
            yield row, *now

    def rows(self, query):
        out = []
        for row, folder, made in self._all(query.id, query.limit):
            if not _text_match(query, row["title"], row["asked"]):
                continue
            figures = made.get("figures") or {}
            words = [_size(made.get("bbox_mm")), f"{figures['grams']:.0f} g" if figures.get("grams") else ""]
            out.append(fm.thing("piece", row["id"], row["title"], updated=row["updated"], created=row["created"], revision=_digest(row["id"], row["head"], folder and folder.name),
                                summary=", ".join(w for w in words if w), matched=bool(query.text), formats=[t for t, name in self.FILES.items() if folder and (folder / name).is_file()]))
        return out

    def preview(self, ident):
        for row, folder, made in self._all(ident):
            figures, place = made.get("figures") or {}, json.loads(row["place"] or "{}")
            minutes = figures.get("minutes")
            facts = fm.facts([(("Medidas", "Size"), _size(made.get("bbox_mm"))), (("Peso", "Weight"), figures.get("grams") and f"{figures['grams']:.0f} g"),
                              (("Tiempo de impresión", "Printing time"), minutes and (f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60:02d} min")),
                              (("Se guarda en", "Kept in"), place.get("title")), (("Se pidió", "Asked for"), row["asked"])])
            if folder is None:
                return [facts]
            picture = folder / "picture.png"
            return [fm.mesh(folder / "whole.stl", size_mm=made.get("bbox_mm"), image=picture if picture.is_file() else None), facts]
        return None

    def material(self, ident, type_):
        for row, folder, _made in self._all(ident):
            path = folder / self.FILES[type_] if folder and type_ in self.FILES else None
            return fm.file(path, type_, name=f"{row['title']}{path.suffix}") if path and path.is_file() else None
        return None


def _one_language(title) -> str:
    """The Spanish half of a bilingual template title (``Bracket / Soporte``: the half with the words of the interface)."""
    halves = [h.strip() for h in str(title or "").split(" / ")]
    if len(halves) != 2:
        return str(title or "")
    spanish = [h for h in halves if re.search(r"[áéíóúñ]|\b(de|con|en|y|para|del|la|el)\b", h.lower())]
    chosen = spanish[0] if len(spanish) == 1 else halves[0]
    return chosen[:1].upper() + chosen[1:]


def standing_glb(raw: bytes) -> bytes:
    """A GLB drawn in millimetres with Z up, as others read one: metres with Y up. The meshes are not touched: a node above them turns them."""
    magic, version, _length, size, kind = struct.unpack_from("<4sIIII", raw)
    if magic != b"glTF" or kind != 0x4E4F534A:
        return raw
    scene = json.loads(raw[20:20 + size])
    nodes, k = scene.setdefault("nodes", []), 0.001
    for one in scene.get("scenes") or []:
        nodes.append({"name": "standing", "children": one.get("nodes") or [], "matrix": [k, 0, 0, 0, 0, 0, -k, 0, 0, k, 0, 0, 0, 0, 0, 1]})
        one["nodes"] = [len(nodes) - 1]
    text = json.dumps(scene, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    rest = raw[20 + size:]
    return struct.pack("<4sIIII", magic, version, 20 + len(text) + len(rest), len(text), kind) + text + rest


class Terrains:
    """Maps and cities to print (Gulliver): ``projects/<id>/project.json`` with its current build."""

    def __init__(self, home: Things):
        self.home = home

    def _all(self, ident=None):
        root = self.home.folder("gulliver") / "projects"
        if ident is not None:
            files = [root / ident / "project.json"] if re.fullmatch(r"[a-z0-9]{6,32}", str(ident)) else []
        else:
            files = root.glob("*/project.json") if root.is_dir() else []
        for file in files:
            record = _json(file)
            if isinstance(record, dict) and record.get("id"):
                build = record.get("build") or {}
                yield record, file.parent / "builds" / str(build.get("id") or "-"), build.get("report") or {}

    def rows(self, query):
        out = []
        for r, folder, report in self._all(query.id):
            if not _text_match(query, r.get("name"), r.get("place")):
                continue
            formats = [f for f, k in (("mesh/3mf", "3mf"), ("mesh/stl", "stl"), ("mesh/glb", "glb"), ("image/png", "thumb")) if self._path(folder, report, k)]
            if not formats:                                                 # being built, or never built
                continue
            words = [report.get("scale") or "", _size(report.get("size_mm")), f"{report['pieces']} piezas" if (report.get("pieces") or 1) > 1 else ""]
            out.append(fm.thing("terrain", r["id"], r.get("name"), updated=r.get("updated"), created=r.get("created"), formats=formats,
                                revision=_digest(r["id"], (r.get("build") or {}).get("id")), summary=", ".join(w for w in words if w)))
        return out

    @staticmethod
    def _path(folder, report, key):
        name = (report.get("files") or {}).get(key)
        return folder / name if name and (folder / name).is_file() else None

    def preview(self, ident):
        for r, folder, report in self._all(ident):
            picture, stl, glb = (self._path(folder, report, k) for k in ("thumb", "stl", "glb"))
            source = self._standing(glb) if glb and glb.stat().st_size <= LIGHT_BYTES else stl or glb
            weight = report.get("weight_g_pla")
            return [b for b in (fm.image(picture, r.get("name") or "") if picture else None,
                                fm.mesh(source, size_mm=report.get("size_mm"), image=picture) if source else None,
                                fm.facts([(("Lugar", "Place"), r.get("place")), (("Escala", "Scale"), report.get("scale")), (("Medidas", "Size"), _size(report.get("size_mm"))),
                                          (("Piezas", "Pieces"), report.get("pieces") if (report.get("pieces") or 1) > 1 else None),
                                          (("Relieve", "Relief"), report.get("exaggeration") and f"× {report['exaggeration']:g}".replace(".", ",")),
                                          (("Peso impreso", "Printed weight"), weight and f"≈ {weight:.0f} g PLA")])) if b]
        return None

    def material(self, ident, type_):
        key = {"mesh/3mf": "3mf", "mesh/stl": "stl", "mesh/glb": "glb", "image/png": "thumb"}.get(type_, "")
        for r, folder, report in self._all(ident):
            path = self._path(folder, report, key)
            return fm.file(self._standing(path) if key == "glb" else path, type_, name=f"{r.get('name')}{path.suffix}") if path else None
        return None

    def _standing(self, path: Path) -> Path:
        """The screen of maps draws its own GLB, in millimetres with Z up; every other reader gets the usual one."""
        target = self.home.exports() / f"terrain-{path.parent.name}-{path.stat().st_mtime_ns:x}.glb"
        if not target.is_file():
            write_bytes_atomic(target, standing_glb(path.read_bytes()))
        return target


class Shared:
    """The studio's shared projects: what each one gathers."""

    def __init__(self, home: Things):
        self.home = home

    def rows(self, query):
        out = []
        for p in self.home.projects.list():
            if (query.id is not None and p["id"] != query.id) or not _text_match(query, p["title"]):
                continue
            last = max([p["created_at"], *(a.get("recorded_at") or 0 for a in p["artifacts"])])
            out.append(fm.thing("project", p["id"], p["title"], updated=last, created=p["created_at"], revision=_digest(json.dumps(p, sort_keys=True)),
                                summary=f"{len(p['links'])} piezas, {len(p['artifacts'])} archivos"))
        return out

    def _one(self, ident):
        return next((p for p in self.home.projects.list() if p["id"] == ident), None)

    def preview(self, ident):
        p = self._one(ident)
        if p is None:
            return None
        rows = [[link.get("title") or link["native_id"], link["module"]] for link in p["links"]] + [[Path(a["path"]).name, a["module"]] for a in p["artifacts"]]
        return [fm.table(["Pieza", "Módulo"], rows)]

    def material(self, ident, type_):
        p = self._one(ident)
        return fm.data(p, type_) if p else None


def install(app, data_dir, paths, projects):
    home = Things(data_dir, paths, projects)
    fm.install_fastapi(app, APP, things=home.things, preview=home.preview, material=home.material)
    return home
