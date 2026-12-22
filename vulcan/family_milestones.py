"""What was printed between two dates, for the Hub's yearbook (``hoard_link/fam_milestones.py``).

Prints are the ones sent to the slicer from here (``print_jobs``), each model once a month; a piece with variants is told by its
first and its latest shape. Files that only arrived in a folder are not milestones: a library may hold thousands."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterator

from . import print_recipes
from .hoard_link import fam_milestones as ms


def milestones(services: Any, q: ms.Span) -> Iterator[dict[str, Any]]:
    db = print_recipes._db(services)
    with db.lock:
        jobs = [dict(r) for r in db.conn.execute("SELECT j.id, j.model_id, j.at, j.copies, m.name, m.thumb_path FROM print_jobs j JOIN models m ON m.id=j.model_id ORDER BY j.at")]
        shapes = [dict(r) for r in db.conn.execute("SELECT v.parent_model_id AS root, v.updated_at AS at, m.id, m.name, m.thumb_path, v.preview_path FROM piece_variants v JOIN models m ON m.id=v.model_id "
                                                   "WHERE v.parent_model_id IS NOT NULL AND v.detached=0 ORDER BY v.updated_at")]
        roots = {r["id"]: dict(r) for r in db.conn.execute("SELECT id, name, thumb_path, file_created_at AS at FROM models WHERE id IN (SELECT parent_model_id FROM piece_variants WHERE parent_model_id IS NOT NULL)")}
    monthly: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    for job in jobs:
        monthly[(job["model_id"], ms.month_of(job["at"]) or "")].append(job)
    for group in monthly.values():
        first, copies = group[0], sum(max(1, int(j["copies"] or 1)) for j in group)
        yield ms.milestone("made", "model", first["model_id"], _title(first["name"]), at=first["at"], first=first is jobs[0], rank=5 if first is jobs[0] else 3, type="mesh", picture=first["thumb_path"],
                           note=(f"{copies} copias", f"{copies} copies") if copies > 1 else None)
    by_root: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for shape in shapes:
        by_root[shape["root"]].append(shape)
    for root, group in by_root.items():
        base = roots.get(root)
        if base is None or not base["at"] or len(group) < 2:
            continue
        yield ms.thread("model", root, _title(base["name"]), unit="versions", months=ms.by_month([base["at"], *(s["at"] for s in group)]), started=base["at"], last=group[-1]["at"], total=len(group) + 1, type="mesh",
                        first=ms.version(base["at"], picture=base["thumb_path"]), latest=ms.version(group[-1]["at"], picture=group[-1]["preview_path"] or group[-1]["thumb_path"], uri=f"hoard://vulcan/model/{group[-1]['id']}"))


def _title(name: str) -> str:
    """«carcasa_sensor-v2.stl» as a person would write it."""
    text = " ".join(str(name or "").rsplit(".", 1)[0].replace("_", " ").replace("-", " ").split())
    return text[:1].upper() + text[1:]


def install(app: Any) -> None:
    ms.install_fastapi(app, "vulcan", lambda q: milestones(app.state.services, q))
