"""Whether a piece prints, how it should lie on the bed and what a buyer has to know before starting: walls, overhangs, what
touches the bed, holes in the mesh and loose bodies. An estimate from the mesh; grams and hours come from the slicer."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import shape

STEEP = math.cos(math.radians(45))          # a wall leaning more than this needs something under it
LEVELS = ("stop", "fix", "note")


def _hang(n: np.ndarray, area: np.ndarray, center: np.ndarray, down: np.ndarray) -> dict[str, float]:
    """How a piece prints with ``down`` to the bed: what hangs in the air, how much support that takes, what touches."""
    lift = -(center @ down)
    floor = float(lift.min())
    face = n @ down
    touch = (face > 0.985) & (lift - floor < 0.35)
    hanging = (face > STEEP + 0.01) & ~touch
    flat = area[hanging] * face[hanging]
    volume = float((flat * (lift[hanging] - floor)).sum())
    return {"touch": float(area[touch].sum()), "hang": float(area[hanging].sum()), "under": volume, "tall": float(lift.max() - floor)}


def directions(v: np.ndarray, f: np.ndarray) -> list[np.ndarray]:
    """The ways a piece can lie: as it is, on each side and on the big flat faces of its hull."""
    from scipy.spatial import ConvexHull

    ways = [np.array(w, dtype=float) for w in ((0, 0, -1), (0, 0, 1), (0, -1, 0), (0, 1, 0), (-1, 0, 0), (1, 0, 0))]
    try:
        hull = ConvexHull(shape.outline(v, 600))
        normals = hull.equations[:, :3]
        keys, where = np.unique(np.round(normals * 14).astype(int), axis=0, return_inverse=True)
        points = hull.points[hull.simplices]
        areas = np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1) / 2
        sums = np.bincount(where.ravel(), weights=areas, minlength=len(keys))
        for k in np.argsort(-sums)[:14]:
            way = (normals[where.ravel() == k] * areas[where.ravel() == k][:, None]).sum(axis=0)
            way /= np.linalg.norm(way)
            if all(way @ w < 0.999 for w in ways):
                ways.append(way)
    except Exception:  # noqa: BLE001 - a flat or broken outline has no hull: the six sides are enough
        pass
    return ways


def turn_to(down: np.ndarray) -> np.ndarray:
    """The rotation that takes ``down`` to the bed."""
    a, b = down / np.linalg.norm(down), np.array([0.0, 0.0, -1.0])
    c = float(a @ b)
    if c > 0.999999:
        return np.eye(3)
    if c < -0.999999:
        return np.diag([1.0, -1.0, -1.0])
    w = np.cross(a, b)
    k = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def lay(v: np.ndarray, f: np.ndarray, bed: tuple[float, float, float] | None = None) -> dict[str, Any]:
    """The best way to print it, next to the way the file comes. ``better`` only when it is worth turning it."""
    n, area, center = shape.triangles(v, f)
    total = float(area.sum()) or 1.0
    size = float(np.linalg.norm(v.max(axis=0) - v.min(axis=0))) or 1.0

    def cost(h: dict[str, float]) -> float:                 # support first, then losing grip on the bed, then height
        grip = h["touch"] / max(h["tall"] ** 2, 1.0)
        return h["under"] / (total * size) * 6 + max(0.0, 0.05 - grip) * 9 + h["tall"] / size * 0.12

    tried = []
    for way in directions(v, f):
        h = _hang(n, area, center, way)
        extent = np.ptp(shape.outline(v @ turn_to(way).T, 120), axis=0)
        fits = not bed or (max(extent[0], extent[1]) <= max(bed[0], bed[1]) and min(extent[0], extent[1]) <= min(bed[0], bed[1]) and extent[2] <= bed[2])
        tried.append({"down": way, "cost": cost(h) + (0 if fits else 50), "fits": bool(fits), **h})
    now, best = tried[0], min(tried, key=lambda t: t["cost"])
    saves = now["under"] - best["under"]
    better = best is not now and (not now["fits"] or now["cost"] - best["cost"] > 0.12) and (saves > 400 or best["touch"] > now["touch"] * 1.5 or not now["fits"])
    return {"now": _said(now), "best": _said(best), "better": bool(better), "turn": turn_to(best["down"] if better else now["down"]).round(6).tolist()}


def _said(t: dict[str, Any]) -> dict[str, Any]:
    return {"down": [round(float(x), 4) for x in t["down"]], "fits": t["fits"], "bed_mm2": round(t["touch"], 1), "overhang_mm2": round(t["hang"], 1),
            "support_cm3": round(t["under"] / 1000 * 0.18, 2), "height_mm": round(t["tall"], 1)}


def side_name(down: list[float]) -> dict[str, str]:
    """The side that goes on the bed, in words."""
    names = (((0, 0, -1), "tal como viene", "as it comes"), ((0, 0, 1), "boca abajo", "upside down"), ((0, -1, 0), "sobre su cara delantera", "on its front face"),
             ((0, 1, 0), "sobre su cara trasera", "on its back"), ((-1, 0, 0), "sobre su lado izquierdo", "on its left side"), ((1, 0, 0), "sobre su lado derecho", "on its right side"))
    for way, es, en in names:
        if np.dot(way, down) > 0.985:
            return {"es": es, "en": en}
    return {"es": "apoyada en una cara inclinada", "en": "lying on a slanted face"}


def walls(v: np.ndarray, f: np.ndarray, samples: int = 1400) -> dict[str, Any]:
    """Thickness seen from inside at points spread over the surface; the thin share leaves out sharp edges."""
    import trimesh

    from ..asset_walls import wall_thickness

    if len(f) > 240_000:
        from ..thumbnail import thumb_mesh
        v, f = thumb_mesh(v, f, 200_000)
    mesh = trimesh.Trimesh(v, f, process=False)
    points, face = shape.sample(v, f, samples, 5)
    try:
        from trimesh.ray.ray_triangle import RayMeshIntersector
        n = np.asarray(mesh.face_normals)[face]
        origins = points - n * 1e-3
        hits, rays, tri = RayMeshIntersector(mesh).intersects_location(origins, -n, multiple_hits=False)
    except Exception:  # noqa: BLE001 - without a ray index the coarser measure still answers
        found = wall_thickness(mesh, 1.0)
        return {"min_mm": found.get("min_mm"), "p5_mm": found.get("p5_mm"), "median_mm": found.get("median_mm"), "thin_share": None, "at": None}
    if not len(rays):
        return {"min_mm": None, "p5_mm": None, "median_mm": None, "thin_share": None, "at": None}
    away = np.linalg.norm(hits - points[rays], axis=1)
    facing = (np.asarray(mesh.face_normals)[tri] * -n[rays]).sum(axis=1) > 0.55         # the two sides of a wall look away from each other
    if facing.sum() < 20:
        facing[:] = True
    away, where = away[facing], points[rays][facing]
    k = int(away.argmin())
    return {"min_mm": round(float(away[k]), 2), "p5_mm": round(float(np.quantile(away, 0.05)), 2), "median_mm": round(float(np.median(away)), 2), "at": where[k].round(1).tolist(),
            "values": away, "thin_share": None}


def bodies(v: np.ndarray, f: np.ndarray) -> tuple[int, int]:
    """Loose bodies and open edges."""
    from ..asset_walls import _components

    side = np.roll(f, -1, axis=1)
    keys, counts = np.unique((np.minimum(f, side) * len(v) + np.maximum(f, side)).ravel(), return_counts=True)
    _, label = _components(len(v), np.column_stack(np.divmod(keys, len(v))))
    return len(np.unique(label[f[:, 0]])), int((counts == 1).sum())


def check(part: shape.Part, nozzle: float = 0.4, bed: tuple[float, float, float] | None = None) -> dict[str, Any]:
    """Everything about printing one file, in figures and in words. ``verdict``: ``ready``, ``care`` or ``no``."""
    v, f = part.bed, part.f
    size = np.ptp(v, axis=0)
    laid = lay(v, f, bed)
    use = laid["best"] if laid["better"] else laid["now"]
    wall = walls(v, f)
    values = wall.pop("values", None)
    if values is not None:
        wall["thin_share"] = round(float((values < nozzle * 1.9).mean()), 3)
    loose, holes = bodies(v, f)
    found: list[dict[str, Any]] = []

    def say(level: str, key: str, es: str, en: str, **more: Any) -> None:
        found.append({"level": level, "id": key, "es": es, "en": en, **more})

    comma = lambda x: f"{x:g}".replace(".", ",")  # noqa: E731
    if max(size) < 3:
        say("stop", "tiny", f"Mide {comma(round(float(max(size)), 2))} mm: el archivo estará en otra unidad", f"It measures {max(size):.2f} mm: the file is probably in another unit")
    elif bed and not use["fits"]:
        say("stop", "bed", f"No cabe en una cama de {bed[0]:.0f} × {bed[1]:.0f} × {bed[2]:.0f} mm", f"It does not fit a {bed[0]:.0f} × {bed[1]:.0f} × {bed[2]:.0f} mm printer")
    if holes:
        say("fix", "open", f"La malla está abierta: {holes} aristas sin cerrar", f"The mesh is open: {holes} loose edges")
    if loose > 1:
        say("note" if loose < 4 else "fix", "bodies", f"Son {loose} cuerpos sueltos", f"It is {loose} separate bodies")
    thin = wall.get("thin_share") or 0
    if wall.get("p5_mm") is not None and wall["p5_mm"] < nozzle * 0.9 and thin > 0.2:
        say("stop", "thin", f"La pared mide {comma(wall['p5_mm'])} mm y la boquilla {comma(nozzle)}: no se imprime", f"The wall is {wall['p5_mm']:g} mm and the nozzle {nozzle:g}: it will not print", at=wall["at"])
    elif thin > 0.03:
        say("fix" if thin > 0.2 else "note", "thin", f"Hay paredes de {comma(wall['p5_mm'])} mm, de una sola pasada" if thin > 0.2 else f"Un {thin * 100:.0f} % de la superficie tiene menos de {comma(round(nozzle * 1.9, 2))} mm de pared",
            f"Some walls are {wall['p5_mm']:g} mm, a single line" if thin > 0.2 else f"{thin * 100:.0f}% of the surface has walls under {nozzle * 1.9:.2g} mm", at=wall["at"])
    needs = use["support_cm3"] > 0.35 and use["overhang_mm2"] > 40
    if laid["better"]:
        name = side_name(laid["best"]["down"])
        gain = laid["now"]["support_cm3"] - laid["best"]["support_cm3"]
        say("note", "turn", f"Mejor {name['es']}" + (f": ahorra {comma(round(gain, 1))} cm³ de soportes" if gain > 0.4 else ": agarra mejor"),
            f"Better {name['en']}" + (f": it saves {gain:.1f} cm³ of support" if gain > 0.4 else ": it holds better"))
    if needs:
        say("note", "supports", f"Necesita soportes: {comma(use['overhang_mm2'] / 100 // 0.1 / 10)} cm² en voladizo", f"It needs supports: {use['overhang_mm2'] / 100:.1f} cm² of overhang")
    grip = use["bed_mm2"] / max(use["height_mm"] ** 2, 1)
    brim = grip < 0.03 and use["height_mm"] > 25
    if brim:
        say("note", "brim", f"Apoya poco para lo alta que es ({comma(round(use['bed_mm2'] / 100, 1))} cm²): ponle borde", f"It stands on little for its height ({use['bed_mm2'] / 100:.1f} cm²): add a brim")
    verdict = "no" if any(x["level"] == "stop" for x in found) else "care" if any(x["level"] == "fix" for x in found) else "ready"
    return {"verdict": verdict, "size_mm": [round(float(x), 1) for x in size], "wall": wall, "bodies": loose, "open_edges": holes, "lay": laid, "supports": bool(needs), "brim": bool(brim),
            "findings": found}
