"""A finished model as files: the whole piece (STL and 3MF with one part per filament), each piece for the bed, the keys, flags and
nameplate, a preview and a picture, and a report with what was measured on them."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any, Callable, Optional

from .. import printing
from ..hoard_link.atomic import write_bytes_atomic, write_json_atomic
from ..mesh import export as E
from ..mesh import solids as S
from ..mesh.build import PART_LABELS
from ..outputs import _check, _slug
from . import picture
from .build import WorldResult

EXTRA = {"keys": ("llaves", "keys", "Llaves para unir las piezas", "Keys that join the pieces"), "flags": ("banderas", "flags", "Banderas de los capítulos", "Chapter flags"),
         "nameplate": ("cartela", "nameplate", "Cartela con el título", "Nameplate with the title")}


def _measured(path: Path, nozzle: float, bed: tuple[float, float]) -> Optional[dict[str, Any]]:
    """The studio's own print check on a file: closed, one body, wall thickness by rays. None in a standalone Gulliver."""
    try:
        from vulcan import asset_inspection, asset_targets
    except ImportError:
        return None
    try:
        facts = asset_inspection.inspect_file(path, with_walls=True)
        profile = {**asset_targets.BUILTINS["fdm-print"]}
        profile["rules"] = {**profile["rules"], "min_wall_mm": round(2 * nozzle, 2), "max_triangles": None, "max_extent_mm": [bed[0], bed[1], 256.0]}
        measured = facts["measurements"]
        checks = [c for c in asset_inspection.evaluate(profile, measured) if c["rule"] in ("require_watertight", "max_bodies", "min_wall_mm")]
        wall = (measured.get("geometry.wall_thickness") or {}).get("value") or {}
        if not wall:                                    # finer than a page may wait for; a build can
            wall = _walls(path)
            for c in checks:
                if wall and c["rule"] == "min_wall_mm":
                    c.update(status="pass" if wall["p5_mm"] >= c["limit"] else "fail", observed=wall["p5_mm"], reason="")
        return {"checks": [{k: c.get(k) for k in ("rule", "status", "observed", "limit", "reason")} for c in checks],
                "walls_mm": {k: wall.get(k) for k in ("min_mm", "p5_mm", "median_mm", "samples")} if wall else None}
    except Exception as exc:  # noqa: BLE001 - a check that cannot run never loses the model
        return {"error": str(exc)[:200]}


def _walls(path: Path) -> dict[str, Any]:
    import trimesh
    from vulcan import asset_walls

    found = asset_walls.wall_thickness(trimesh.load(path, force="mesh"), 1.0, limit=900_000)
    return found if found["status"] == "ok" else {}


def overhangs(solid: Any, limit_deg: float = 50.0) -> dict[str, float]:
    """The surface that leans out further than ``limit_deg`` from the vertical, and the flat ceilings a printer has to bridge (the
    letters cut into the underside, two layers deep, are not one)."""
    import numpy as np

    verts, tris = S.mesh_arrays(solid)
    v = verts.astype(np.float64)[tris]
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    size = np.linalg.norm(n, axis=1)
    ok = size > 1e-12
    v, n, size = v[ok], n[ok] / size[ok, None], size[ok]
    floor = float(verts[:, 2].min())
    down = (n[:, 2] < -np.cos(np.radians(90 - limit_deg))) & (v[:, :, 2].min(1) > floor + 0.05)
    flat = down & (n[:, 2] < -0.985) & (v[:, :, 2].min(1) > floor + 0.6)
    down &= flat | (n[:, 2] >= -0.985)
    return {"leaning_mm2": round(float(size[down & ~flat].sum() / 2), 2), "ceilings_mm2": round(float(size[flat].sum() / 2), 2)}


def write(result: WorldResult, folder: Path, *, name: str, bed: tuple[float, float], lang: int = 0,
          progress: Optional[Callable[[float, str], None]] = None) -> dict[str, Any]:
    p = result.params
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    slug = _slug(name)
    files: dict[str, str] = {}

    def step(f: float, m: str) -> None:
        if progress:
            progress(f, m)

    def put(key: str, file: str, data: bytes) -> None:
        write_bytes_atomic(out / file, data, fsync=False)
        files[key] = file

    step(0.955, "Picture")
    put("thumb", "thumb.png", picture.png(result.parts, result.colors, 960))
    small = picture.png(result.parts, result.colors, 320)
    step(0.965, "Files")
    meta = {"Description": f"{name}. {result.stats['scale']}", "Designer": "Gulliver's Hoard"}
    put("stl", f"{slug}.stl", E.stl_bytes(result.single, name))
    put("3mf", f"{slug}.3mf", E.threemf_bytes(result.parts, title=name, lang=lang, thumbnail=small, metadata=meta, colors=result.colors))
    parts = {n: {"label": PART_LABELS.get(n, (n, n))[lang], "color": result.colors.get(n, "#CCCCCC"), "volume_cm3": round(m.volume() / 1000.0, 3), "triangles": m.num_tri(),
                 **_check(m)} for n, m in result.parts.items()}
    bodies = len(result.single.decompose())
    tiles, tile_paths = [], []
    if result.tiles:
        (out / "tiles").mkdir(exist_ok=True)
        for t in result.tiles:
            bb = t["single"].bounding_box()
            size = [bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]]
            stl, mf = f"tiles/{slug}-{t['id']}.stl", f"tiles/{slug}-{t['id']}.3mf"
            write_bytes_atomic(out / stl, E.stl_bytes(t["single"], f"{name} {t['id']}"), fsync=False)
            write_bytes_atomic(out / mf, E.threemf_bytes(t["parts"], title=f"{name} {t['id']}", lang=lang, metadata=meta, colors=result.colors), fsync=False)
            tile_paths += [stl, mf]
            tiles.append({"id": t["id"], "row": t["row"], "col": t["col"], "stl": stl, "3mf": mf, "size_mm": [round(v, 1) for v in size],
                          "fits_bed": (size[0] <= bed[0] and size[1] <= bed[1]) or (size[1] <= bed[0] and size[0] <= bed[1]),
                          "volume_cm3": round(t["single"].volume() / 1000, 2), "parts": sorted(t["parts"]), **_check(t["single"])})
    extras = []
    for n, e in result.extras.items():
        file = f"{slug}-{EXTRA[n][lang]}"
        own = e.get("parts") or {e["part"]: e["solid"]}
        put(n, f"{file}.3mf", E.threemf_bytes(own, title=EXTRA[n][2 + lang], lang=lang, metadata=meta, colors=result.colors))
        write_bytes_atomic(out / f"{file}.stl", E.stl_bytes(e["solid"], EXTRA[n][2 + lang]), fsync=False)
        tile_paths += [f"{file}.3mf", f"{file}.stl"]
        extras.append({"id": n, "label": EXTRA[n][2 + lang], "count": e["count"], "3mf": f"{file}.3mf", "stl": f"{file}.stl", "volume_cm3": round(e["solid"].volume() / 1000, 2),
                       **_check(e["solid"])})
    if tile_paths:
        zpath = out / f"{slug}-{'piezas' if lang == 0 else 'pieces'}.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for file in tile_paths:
                z.write(out / file, Path(file).name)
        files["tiles_zip"] = zpath.name
    step(0.985, "Preview")
    groups = [(t["id"], t["parts"]) for t in result.tiles] or [("model", result.parts)]
    put("glb", "preview.glb", E.glb_bytes(groups, max_triangles=700_000, colors=result.colors))
    step(0.99, "Checks")
    check = _check(result.single)
    size = result.stats["size_mm"]
    lean = overhangs(result.single)
    profile = p.print_profile or printing.PrintProfile(nozzle_mm=p.nozzle_mm, shell_mm=round(2.2 * p.nozzle_mm, 2))
    report = {
        **result.stats, "name": name, "files": files, "parts": parts, "tiles": tiles, "extras": extras, "check": {**check, "bodies": bodies}, "overhangs": lean,
        "fits_bed": all(t["fits_bed"] for t in tiles) if tiles else (size[0] <= bed[0] and size[1] <= bed[1]) or (size[1] <= bed[0] and size[0] <= bed[1]),
        "bed_mm": list(bed), "notes": [n["es" if lang == 0 else "en"] for n in result.notes], "attribution": [],
        "bytes": {k: (out / v).stat().st_size for k, v in files.items()}, "print_check": _measured(out / files["stl"], p.nozzle_mm, bed),
    }
    report["material_estimate"] = printing.estimate(report, profile)
    report["weight_g_pla"] = round(report["material_estimate"]["estimated_g"])
    write_json_atomic(out / "report.json", report)
    return report
