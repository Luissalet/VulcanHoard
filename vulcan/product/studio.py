"""From a piece, or a folder of pieces, to what a shop asks for: the check of each file, its hours and grams, photos, a turning
video and files ready to print. Long work goes in a queue that keeps what is done and goes on where it stopped."""

from __future__ import annotations

import logging
import re
import threading
import time
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from .. import print_weight
from ..hoard_link import atomic, paths, proc
from . import check as checks
from . import kinds, photos, shape

log = logging.getLogger("vulcan.product")
VERSION = 3
MAX_PRODUCTS = 400
SKIP = {"3mf", "print", "multicolor", "thumbs", "renders", "soportes", "supports", "backup", "old", "viejo"}


def find_blender() -> str | None:
    from ..blender_render import find_blender as find

    return find()


def _numbers(name: str) -> list[Any]:
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", name.lower())]


def title_of(name: str) -> str:
    """A readable name out of a file name."""
    text = re.sub(r"[_\-]+", " ", name).strip()
    text = re.sub(r"\s+(v|ver|version|rev)\s?\d+$", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text)
    return (text[:1].upper() + text[1:]) if text else name


def products_in(folder: Path, group: str = "auto") -> list[dict[str, Any]]:
    """The products of a folder: each file on its own, and each folder inside as one product with its parts. A folder whose
    files are all different things (``group="files"``) gives one product for each."""
    if group not in ("auto", "files", "folders"):
        raise ValueError("group: auto, files, folders")
    if not folder.is_dir():
        raise ValueError(f"There is no folder {folder}")
    found: list[dict[str, Any]] = []

    def meshes(where: Path) -> list[Path]:
        files = sorted((p for p in where.iterdir() if p.is_file() and p.suffix.lower() in photos.SUFFIXES and not p.name.startswith(".")), key=lambda p: _numbers(p.name))
        by_name: dict[str, Path] = {}
        for p in files:                                                  # the same piece in several formats counts once
            known = by_name.get(p.stem.lower())
            if known is None or photos.SUFFIXES.index(p.suffix.lower()) < photos.SUFFIXES.index(known.suffix.lower()):
                by_name[p.stem.lower()] = p
        return list(by_name.values())

    def visit(where: Path, depth: int) -> None:
        files = meshes(where)
        if files and group != "files" and (depth > 0 or group == "folders"):
            found.append({"name": title_of(where.name), "folder": str(where), "files": [str(p) for p in files]})
        else:
            found.extend({"name": title_of(p.stem), "folder": str(where), "files": [str(p)]} for p in files)
        if depth < 3:
            for inner in sorted((d for d in where.iterdir() if d.is_dir() and not d.name.startswith(".") and d.name.lower() not in SKIP), key=lambda d: _numbers(d.name)):
                visit(inner, depth + 1)

    visit(folder, 0)
    return found[:MAX_PRODUCTS]


# ---------------------------------------------------------------- one product

_silent_until = 0.0


def sliced(path: Path, material: str, settings: dict[str, Any]) -> dict[str, Any] | None:
    """What the print module says of a file with the person's printer and prices, or None when nobody answers. After one silence it
    is not asked again for a minute: a folder of forty pieces does not wait forty times."""
    global _silent_until
    if time.monotonic() < _silent_until:
        return None
    from ..hoard_link import family

    try:
        answer = family.call("vulcan", "print_estimate", {"path": str(path), "material": material, "settings": settings, "slice": True}, timeout=600)
        got = answer.get("result") if isinstance(answer.get("result"), dict) else answer
        if not answer.get("ok") or got.get("ok") is False or not got.get("grams") or not got.get("seconds"):
            raise RuntimeError(str(got.get("error") or answer.get("error") or "no answer")[:200])
    except Exception as error:  # noqa: BLE001 - the figures from the mesh are still useful
        log.info("no slicing of %s: %s", path.name, error)
        _silent_until = time.monotonic() + 60
        return None
    return {"grams": round(float(got["grams"]), 1), "seconds": int(got["seconds"]), "layers": got.get("layers"), "source": "slicer" if got.get("source") == "slicer" else "model",
            "support_g": round(sum(f.get("support_g") or 0 for f in got.get("filaments") or []), 1), "warnings": got.get("warnings") or [], "cost": got.get("cost")}


def estimate(services: Any, part: shape.Part, turn: list[list[float]], work: Path, supports: bool, want: dict[str, Any]) -> dict[str, Any]:
    """Grams and hours of one file as it is best printed: from the slicer when there is one, from the mesh otherwise."""
    import trimesh

    v = shape.rest(part.bed @ np.array(turn).T)
    mesh = trimesh.Trimesh(v, part.f, process=False)
    if want.get("slice", True):
        path = work / (re.sub(r"[^\w.-]+", "_", part.name)[:40] + ".stl")
        mesh.export(path)
        got = sliced(path, want.get("material") or "PLA", {"supports": supports, **{k: want[k] for k in ("layer_mm", "infill_pct", "walls") if want.get(k)}})
        path.unlink(missing_ok=True)
        if got:
            return got
    settings = {"material": (want.get("material") or "pla").lower(), "walls": want.get("walls"), "infill": want["infill_pct"] / 100 if want.get("infill_pct") else None}
    weight = print_weight.grams(abs(float(mesh.volume)), float(mesh.area), settings) or {"grams": 0.0}
    height, layer = float(v[:, 2].max()), want.get("layer_mm") or 0.2
    seconds = weight["grams"] / 1.24 * 1000 / 9.0 + height / layer * 7 + 240                  # nine cubic millimetres a second and seven seconds a layer
    return {"grams": round(weight["grams"], 1), "seconds": int(seconds), "layers": int(round(height / layer)), "source": "model", "support_g": 0.0, "warnings": [], "cost": None}


def ready_file(product: photos.Product, turns: list[list[list[float]]], target: Path) -> Path:
    """One 3MF with every part lying as it is best printed and side by side, for any slicer."""
    import trimesh

    laid = [shape.rest(p.bed @ np.array(t).T) for p, t in zip(product.parts, turns)]
    scene = trimesh.Scene()
    for part, v, (x, y) in zip(product.parts, laid, shape.tidy([(float(np.ptp(v[:, 0])), float(np.ptp(v[:, 1]))) for v in laid], 6.0)):
        mesh = trimesh.Trimesh(v + np.array([x, y, 0.0]), part.f, process=False)
        scene.add_geometry(mesh, geom_name=part.name, node_name=part.name)
    scene.units = "mm"
    tmp = target.with_name(target.stem + ".part.3mf")
    scene.export(tmp)
    atomic.replace_with_retry(tmp, target)
    return target


def facts_of(services: Any, item: dict[str, Any], options: dict[str, Any], work: Path) -> tuple[photos.Product, dict[str, Any]]:
    """Everything that is known of a product without a single photo."""
    bed = tuple(options.get("bed_mm") or (256, 256, 256))
    product = photos.gather([Path(p) for p in item["files"]], item["name"], Path(item["folder"]).name if len(item["files"]) > 1 else "", options.get("kind") or item.get("kind") or "",
                            item.get("pose") or "", float(item.get("spin") or 0))
    files, turns = [], []
    for part in product.parts:
        found = checks.check(part, options.get("nozzle_mm") or 0.4, bed)
        turns.append(found["lay"]["turn"])
        printed = estimate(services, part, found["lay"]["turn"], work, found["supports"], options)
        files.append({"path": part.path, "name": Path(part.path).name, "format": Path(part.path).suffix.lstrip(".").lower(), "bytes": Path(part.path).stat().st_size, "check": found, "print": printed,
                      "laid": checks.side_name(found["lay"]["best"]["down"]) if found["lay"]["better"] else checks.side_name([0, 0, -1]), "turned": found["lay"]["better"]})
    order = {"no": 2, "care": 1, "ready": 0}
    worst = max((f["check"]["verdict"] for f in files), key=order.get)
    return product, {"v": VERSION, "name": item["name"], "folder": item["folder"], "kind": kinds.label(product.kind), "size_mm": product.size, "assembled": product.assembled, "mount": product.mount, "hollows": product.hollows[:24],
                     "files": files, "turns": turns, "verdict": worst, "supports": any(f["check"]["supports"] for f in files), "grams": round(sum(f["print"]["grams"] for f in files), 1),
                     "seconds": sum(f["print"]["seconds"] for f in files), "source": "slicer" if all(f["print"]["source"] == "slicer" for f in files) else "model",
                     "settings": {"material": (options.get("material") or "PLA").upper(), "layer_mm": options.get("layer_mm") or 0.2, "infill_pct": options.get("infill_pct") or 15, "walls": options.get("walls") or 3,
                                  "nozzle_mm": options.get("nozzle_mm") or 0.4}}


CAPTIONS = {"hero": ("Portada", "Cover"), "side": ("Desde el otro lado", "From the other side"), "back": ("Por detrás", "From behind"), "detail-1": ("De cerca", "Close up"),
            "detail-2": ("Otro detalle", "Another detail"), "use": ("En uso", "In use"), "scale": ("Tamaño real", "Real size"), "colors": ("En otros colores", "In other colours"),
            "measures": ("Medidas", "Measures"), "parts": ("Lo que se imprime", "What is printed"), "spin": ("Vuelta completa", "Full turn")}
ORDER = ("hero", "use", "side", "detail-1", "scale", "colors", "parts", "measures", "detail-2", "back")


def make(services: Any, item: dict[str, Any], options: dict[str, Any], root: Path, *, on_step: Any = None, cancel: threading.Event | None = None) -> dict[str, Any]:
    """Everything of one product in its own folder, with ``product.json`` beside it."""
    look = photos.Look.of(options.get("look"))
    say = on_step or (lambda **_: None)
    say(step="check")
    work = root / ".work"
    work.mkdir(parents=True, exist_ok=True)
    product, facts = facts_of(services, item, options, work)
    frames = int(options.get("video_seconds") or 0) * 24
    size, samples = tuple(options.get("size") or photos.SIZE), int(options.get("samples") or 64)
    shots = photos.plan(product, look, options.get("photos") or ())
    if frames and product.mount != "wall":
        shots += photos.plan(product, look, ["spin"], frames, size, samples)
    key = photos.recipe(product, look, shots, samples, size)
    out = root / f"{re.sub(r'[^a-z0-9]+', '-', ' '.join(kinds.words(item['name'])))[:40].strip('-') or 'pieza'}-{key}"
    blender = options.get("blender") or find_blender()
    result: dict[str, Any] = {"photos": [], "failed": {}, "session": {}}
    if options.get("photos") != [] or frames:
        if not blender:
            raise RuntimeError("Blender not found: install it or set VULCAN_BLENDER to its executable.")
        total = len(shots)
        done = {s["id"] for s in shots if (out / f"{s['id']}{'.mp4' if s['kind'] == 'spin' else '.jpg'}").is_file()}      # left from a run that stopped

        def step(data: dict[str, Any]) -> None:
            if "frame" in data:
                say(step="video", done=data["frame"], total=data["of"])
            else:
                done.add(data["id"])
                say(step="photos", done=len(done), total=total)
        say(step="photos", done=len(done), total=total)
        result = photos.shoot(product, look, out, shots=shots, blender=blender, samples=samples, size=size, device=options.get("device") or "cpu", threads=int(options.get("threads") or 0), on_step=step, cancel=cancel)
    out.mkdir(parents=True, exist_ok=True)
    say(step="files")
    name = re.sub(r'[\\/:*?"<>|]+', " ", item["name"]).strip() or "pieza"
    ready = out / f"{name}.3mf"
    if not ready.is_file():
        ready_file(product, facts["turns"], ready)
    rank = {k: i for i, k in enumerate(ORDER)}
    made = sorted((p for p in result["photos"] if p["kind"] != "spin"), key=lambda p: rank.get(p["id"], 99))
    facts |= {"photos": [{"id": p["id"], "path": p["path"], "es": CAPTIONS[p["id"]][0], "en": CAPTIONS[p["id"]][1]} for p in made],
              "video": next((p["path"] for p in result["photos"] if p["kind"] == "spin"), None), "ready_file": str(ready), "output": str(out), "look": look.__dict__ | {"colors": list(look.colors), "palette": list(look.palette)},
              "render": {k: result["session"].get(k) for k in ("device", "blender", "seconds")}, "failed": result["failed"]}
    atomic.write_json_atomic(out / "product.json", facts, indent=1)
    return facts


# ---------------------------------------------------------------- the queue

class ProductStudio:
    """One worker for the long work. A job is a file: ``<data>/products/jobs/<id>.json``."""

    def __init__(self, services: Any):
        self.services = services
        self.root = Path(services.config.data_dir) / "products"
        self._lock, self._wake, self._stop = threading.RLock(), threading.Event(), threading.Event()
        self._cancel: dict[str, threading.Event] = {}
        self._thread: threading.Thread | None = None

    # ---- what to do
    def items(self, folder: str = "", files: Iterable[str] = (), ids: Iterable[int] = (), group: str = "auto", names: Iterable[str] = ()) -> list[dict[str, Any]]:
        names = list(names or ())
        found: list[dict[str, Any]] = []
        for model_id in ids or ():
            model = self.services.models.get(int(model_id))
            if model is None:
                raise LookupError(f"Model {model_id} does not exist.")
            found.append({"name": title_of(model["name"]), "folder": str(Path(model["path"]).parent), "files": [model["path"]], "model_id": int(model_id)})
        for n, path in enumerate(files or ()):
            p = Path(paths.clean_user_path(str(path)))
            if not p.is_file() or p.suffix.lower() not in photos.SUFFIXES:
                raise ValueError(f"Not a mesh file: {path}")
            found.append({"name": (names[n].strip()[:160] if n < len(names) else "") or title_of(p.stem), "folder": str(p.parent), "files": [str(p)]})
        if folder:
            found += products_in(Path(paths.clean_user_path(folder)), group)
        if not found:
            raise ValueError("There is no STL, 3MF, OBJ or GLB file there.")
        return found

    def start(self, items: list[dict[str, Any]], options: dict[str, Any], title: str = "") -> dict[str, Any]:
        photos.Look.of(options.get("look"))
        stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000:03d}"
        job = {"id": stamp, "title": title or (items[0]["name"] if len(items) == 1 else Path(items[0]["folder"]).name), "state": "waiting", "created": time.time(), "options": options,
               "items": [{**item, "n": n, "state": "waiting"} for n, item in enumerate(items, start=1)]}
        self._save(job)
        self._go()
        return self.view(job)

    def resume(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._load(job_id)
            for item in job["items"]:
                if item["state"] in ("failed", "running", "cancelled"):
                    item.update(state="waiting", error=None)
            job["state"] = "waiting" if any(i["state"] == "waiting" for i in job["items"]) else "done"
            self._save(job)
        self._go()
        return self.view(job)

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._load(job_id)
            if job["state"] in ("waiting", "running"):
                job["state"] = "cancelled"
                self._save(job)
            if job_id in self._cancel:
                self._cancel[job_id].set()
        return self.view(job)

    # ---- how it goes
    def _path(self, job_id: str) -> Path:
        if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9]{3}", str(job_id)):
            raise LookupError("That job does not exist.")
        return self.root / "jobs" / f"{job_id}.json"

    def _load(self, job_id: str) -> dict[str, Any]:
        job = atomic.read_json(self._path(job_id), None)
        if not isinstance(job, dict):
            raise LookupError("That job does not exist.")
        return job

    def _save(self, job: dict[str, Any]) -> None:
        self._path(job["id"]).parent.mkdir(parents=True, exist_ok=True)
        job["updated"] = time.time()
        atomic.write_json_atomic(self._path(job["id"]), job)

    def view(self, job: dict[str, Any] | str, full: bool = True) -> dict[str, Any]:
        """A job with its products; each one that is finished brings what was made."""
        if isinstance(job, str):
            job = self._load(job)
            if job["state"] in ("waiting", "running") and not self._stop.is_set():
                self._go()                                               # left half done when the app closed
        count = {s: sum(i["state"] == s for i in job["items"]) for s in ("waiting", "running", "done", "failed", "cancelled")}
        out = {k: job.get(k) for k in ("id", "title", "state", "created", "updated")} | {"total": len(job["items"]), "count": count}
        spent = [i["seconds"] for i in job["items"] if i.get("seconds")]
        out["left_s"] = round(sum(spent) / len(spent) * (count["waiting"] + count["running"])) if spent and job["state"] in ("waiting", "running") else None
        if full:
            out["items"] = []
            for item in job["items"]:
                row = {k: item.get(k) for k in ("n", "name", "state", "step", "done", "total", "error", "output", "model_id")}
                if item["state"] == "done" and item.get("output"):
                    row["product"] = atomic.read_json(Path(item["output"]) / "product.json", None)
                out["items"].append(row)
        return out

    def list(self, limit: int = 20) -> list[dict[str, Any]]:
        folder = self.root / "jobs"
        files = sorted(folder.glob("*.json"), reverse=True)[: max(1, min(limit, 200))] if folder.is_dir() else []
        return [self.view(job, full=False) for p in files if isinstance(job := atomic.read_json(p, None), dict)]

    # ---- the worker
    def _go(self) -> None:
        with self._lock:
            self._stop.clear()
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="vulcan-products", daemon=True)
                self._thread.start()
            self._wake.set()

    def _next(self) -> tuple[dict[str, Any], dict[str, Any]] | None:
        with self._lock:
            for p in sorted((self.root / "jobs").glob("*.json")):
                job = atomic.read_json(p, None)
                if not isinstance(job, dict) or job.get("state") not in ("waiting", "running"):
                    continue
                item = next((i for i in job["items"] if i["state"] in ("waiting", "running")), None)
                if item is None:
                    job["state"] = "failed" if all(i["state"] == "failed" for i in job["items"]) else "done"
                    self._save(job)
                    continue
                job["state"], item["state"] = "running", "running"
                self._save(job)
                return job, item
        return None

    def _update(self, job_id: str, n: int, **fields: Any) -> None:
        with self._lock:
            job = self._load(job_id)
            next(i for i in job["items"] if i["n"] == n).update(fields)
            self._save(job)

    def _run(self) -> None:
        while not self._stop.is_set():
            found = self._next()
            if found is None:
                self._wake.clear()
                if not self._wake.wait(30):
                    with self._lock:
                        if not self._wake.is_set():
                            self._thread = None
                            return
                continue
            job, item = found
            stop = self._cancel[job["id"]] = threading.Event()
            began, last = time.time(), [0.0]

            def step(**fields: Any) -> None:
                if time.time() - last[0] > 0.5 or fields.get("done") in (0, fields.get("total")):
                    last[0] = time.time()
                    self._update(job["id"], item["n"], **{"done": None, "total": None, **fields})
            try:
                facts = make(self.services, item, job["options"], self.root / "made", on_step=step, cancel=stop)
                self._update(job["id"], item["n"], state="done", step=None, done=None, total=None, output=facts["output"], seconds=round(time.time() - began, 1))
                self._tell("vulcan.product.ready", job, item, facts)
            except proc.Cancelled:
                self._update(job["id"], item["n"], state="cancelled" if not self._stop.is_set() else "waiting", step=None)
            except Exception as error:  # noqa: BLE001 - one piece that cannot be done does not stop the rest
                log.exception("product %s", item["name"])
                self._update(job["id"], item["n"], state="failed", step=None, error=str(error)[:400])
            finally:
                self._cancel.pop(job["id"], None)

    def _tell(self, kind: str, job: dict[str, Any], item: dict[str, Any], facts: dict[str, Any]) -> None:
        try:
            from ..hoard_link import family
            family.emit(kind, {"job": job["id"], "n": item["n"], "of": len(job["items"]), "name": item["name"][:120], "verdict": facts["verdict"], "output": facts["output"]})
        except Exception:  # noqa: BLE001 - nobody listening
            log.debug("event %s not sent", kind)

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        for event in list(self._cancel.values()):
            event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=20)

    # ---- its files
    def file(self, output: str, name: str) -> Path:
        base = (self.root / "made").resolve()
        path = (base / output / name).resolve()
        if base not in path.parents or not path.is_file():
            raise LookupError("No such file.")
        return path


def looks() -> dict[str, Any]:
    """The sets, the filaments and the photos that can be asked for."""
    names = {"studio": ("Papel de estudio", "Studio paper"), "oak": ("Mesa clara", "Light table"), "walnut": ("Mesa de nogal", "Walnut table"), "stone": ("Piedra", "Stone"), "night": ("Fondo oscuro", "Dark set")}
    return {"styles": [{"id": k, "es": names[k][0], "en": names[k][1]} for k in photos.LOOKS],
            "colors": [{"id": k, "hex": v[0], "es": v[1], "en": v[2]} for k, v in photos.FILAMENTS.items()], "finishes": ["matte", "satin", "silk"],
            "photos": [{"id": k, "es": CAPTIONS.get(k, CAPTIONS["detail-1"])[0], "en": CAPTIONS.get(k, CAPTIONS["detail-1"])[1]} for k in photos.SHOTS if k != "bed"],
            "kinds": [kinds.label(k) for k in kinds.KINDS], "blender": find_blender()}
