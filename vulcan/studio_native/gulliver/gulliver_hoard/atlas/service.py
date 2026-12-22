"""Projects whose map was invented: made from a map file, changed, rebuilt with a newer map, and built in the same queue as the rest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Optional

from .. import printing
from ..errors import GulliverError
from ..hoard_link import family
from ..hoard_link.atomic import write_bytes_atomic
from ..projects import new_id
from . import package
from .params import WorldParams


def _values(services: Any, values: Optional[dict[str, Any]], base: Optional[dict[str, Any]] = None) -> WorldParams:
    merged = {**(base or {}), **{k: v for k, v in (values or {}).items() if v is not None or k in ("subtitle", "print_profile")}}
    if "nozzle_mm" not in (values or {}):
        profile = (values or {}).get("print_profile")
        if profile:
            merged["nozzle_mm"] = printing.PrintProfile(**profile).nozzle_mm
        elif not base:
            merged["nozzle_mm"] = services.settings["nozzle_mm"]
    return WorldParams(**merged)


def _source(data: dict[str, Any]) -> dict[str, str]:
    return {k: str(v)[:300] for k, v in (data.get("source") or {}).items() if isinstance(v, (str, int))}


def _map(path: str = "", data: Any = None) -> tuple[bytes, dict[str, Any]]:
    raw = data if data is not None else package.read(path)
    package.load(raw)                                              # refused here, not half an hour into the queue
    return json.dumps(raw, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), raw


def create(services: Any, *, path: str = "", data: Any = None, name: str = "", values: Optional[dict[str, Any]] = None, build_now: bool = True) -> dict[str, Any]:
    blob, raw = _map(path, data)
    params = _values(services, values)
    title = " ".join((name or params.title or str(raw.get("title") or "")).split())[:120] or "Maqueta"
    rec = services.projects.create_world(title, params.model_dump(), blob, source=_source(raw), place=" ".join(str(raw.get("subtitle") or "").split())[:200])
    family.emit("gulliver.model.created", {"model_id": rec["id"], "ref": f"hoard://gulliver/model/{rec['id']}", "name": rec["name"]})
    job = start(services, rec) if build_now else None
    out = services.describe(services.projects.get(rec["id"]))
    return {**out, "job": job or out.get("job")}


def update(services: Any, rec: dict[str, Any], *, name: Optional[str] = None, values: Optional[dict[str, Any]] = None, path: str = "", data: Any = None,
           build_now: bool = False) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    if name and name.strip():
        changes["name"] = name.strip()[:120]
    if values:
        changes["params"] = _values(services, values, rec["params"]).model_dump()
    if path or data is not None:
        blob, raw = _map(path, data)
        write_bytes_atomic(services.projects.dir(rec["id"]) / "map.json", blob)
        changes["source"] = _source(raw)
    if changes:
        services.projects.update(rec["id"], keep_previous=True, **changes)
    job = start(services, services.projects.get(rec["id"])) if build_now else None
    out = services.describe(services.projects.get(rec["id"]))
    return {**out, "job": job or out.get("job")}


def make(args: dict[str, Any], *, progress: Optional[Callable[[float, str], None]] = None, cancelled: Optional[Callable[[], bool]] = None) -> dict[str, Any]:
    """From the map file and the parameters to the files of a build (also the body of the separate build process)."""
    from .build import build
    from .files import write

    bed = tuple(args["bed"])
    params = WorldParams(**args["params"])
    bed = printing.bed(params, bed)
    result = build(package.load(package.read(args["map"])), params, progress=progress, cancelled=cancelled, bed=bed, name=args["name"])
    return write(result, Path(args["folder"]), name=args["name"], bed=bed, lang=args["lang"], progress=progress)


def start(services: Any, rec: dict[str, Any]) -> dict[str, Any]:
    pid = rec["id"]
    if not (services.projects.dir(pid) / "map.json").is_file():
        raise GulliverError("not_found", "The map of this model is missing.", "Make it again from the app that owns the map.")
    services.projects.update(pid, status="queued", error="")

    def work(job: Any) -> dict[str, Any]:
        services.projects.update(pid, status="building", job=job.id)
        current = services.projects.get(pid)
        job.inputs = current["params"]
        settings = services.settings.get()
        build_id = new_id()
        folder = services.projects.build_dir(pid, build_id)
        args = {"kind": "world", "params": current["params"], "name": current["name"], "folder": str(folder), "map": str(services.projects.dir(pid) / "map.json"),
                "bed": [settings["bed_x_mm"], settings["bed_y_mm"]], "lang": 0 if settings["language"] == "es" else 1}
        if services.config.isolate:
            from ..worker import run_isolated
            report = run_isolated(job, args)
        else:
            report = make(args, progress=job.report, cancelled=job.cancelled)
        report["build_id"] = build_id
        keep = max(settings["keep_builds"], 2) if current.get("keep_previous") else settings["keep_builds"]
        services.projects.finish_build(pid, build_id, report, keep, params=current["params"])
        services.projects.update(pid, keep_previous=False, job=None, built_from=current.get("source") or {})
        services._announce(pid, current["name"], folder, report, settings)
        job.report(1.0, f"Ready: {report['size_mm'][0]:.0f} × {report['size_mm'][1]:.0f} mm")
        return {"build_id": build_id, "scale": report["scale"], "size_mm": report["size_mm"]}

    return services.jobs.submit("build", pid, rec["name"], work).to_dict(log=False)


def options() -> dict[str, Any]:
    """What a form needs to offer: every parameter with its range, and the themes with their colours."""
    from .params import THEMES
    return {"parameters": WorldParams.model_json_schema()["properties"], "defaults": WorldParams().model_dump(), "themes": THEMES}
