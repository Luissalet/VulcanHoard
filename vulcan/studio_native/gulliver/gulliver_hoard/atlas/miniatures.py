"""The little things that stand on the map: walled cities, villages, ruins, trees, clouds, flags, the compass rose. All of them are
closed solids that widen downwards, so nothing needs supports, and nothing is thinner than two passes of the nozzle."""

from __future__ import annotations

import math
import zlib
from typing import Any, Callable, Optional

import manifold3d as mf
import numpy as np
import shapely
import shapely.ops
from shapely import affinity
from shapely.geometry import Polygon

from ..mesh import solids as S
from . import text as T

Manifold = mf.Manifold
SINK = 0.35                 # how far a foot goes into the ground


def rng_for(*parts: Any) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32("|".join(str(p) for p in parts).encode()))


def _place(solid: Manifold, x: float, y: float, z: float, angle: float = 0.0) -> Manifold:
    return solid.rotate((0.0, 0.0, math.degrees(angle))).translate((x, y, z))


def _box(w: float, d: float, h: float) -> Manifold:
    return Manifold.cube((w, d, h)).translate((-w / 2, -d / 2, 0.0))


def _hull(points: list[tuple[float, float, float]]) -> Manifold:
    return Manifold.hull_points(np.asarray(points, dtype=np.float64))


def _gable(w: float, d: float, h: float) -> Manifold:
    """A roof with its ridge along the longer side ``d``."""
    return _hull([(-w / 2, -d / 2, 0), (w / 2, -d / 2, 0), (w / 2, d / 2, 0), (-w / 2, d / 2, 0), (0, -d / 2, h), (0, d / 2, h)])


def _spire(w: float, h: float) -> Manifold:
    return _hull([(-w / 2, -w / 2, 0), (w / 2, -w / 2, 0), (w / 2, w / 2, 0), (-w / 2, w / 2, 0), (0, 0, h)])


def _tower(r: float, h: float, cap: float) -> tuple[Manifold, Manifold]:
    return Manifold.cylinder(h, r, r, 12), Manifold.cylinder(cap, r * 1.0, 0.0, 12).translate((0, 0, h))


def town(kind: str, *, name: str, walls: bool, land: Any, x: float, y: float, z: float, s: float, nozzle: float,
         port: bool = False, sea: Any = None) -> dict[str, Any]:
    """A settlement at (x, y) on ground flattened to ``z``. Returns its walls and roofs as solids, its footprint and its radius."""
    rng = rng_for(name, kind, round(x, 1), round(y, 1))
    least = max(2.6 * nozzle, 1.0)
    big = {"capital": 6.3, "city": 4.8, "town": 3.5, "village": 2.4}.get(kind, 1.6) * s
    stone: list[Manifold] = []
    roofs: list[Manifold] = []
    taken: list[Any] = []
    foot = land.buffer(-0.25) if land is not None else None

    def dry(shape: Any) -> bool:
        return foot is None or foot.contains(shape)

    def stand(body: Manifold, top: Optional[Manifold], px: float, py: float, angle: float = 0.0) -> None:
        stone.append(_place(body, px, py, z - SINK, angle))
        if top is not None:
            roofs.append(_place(top, px, py, z - SINK, angle))

    def turned(w: float, d: float, px: float, py: float, angle: float) -> Any:
        return affinity.translate(affinity.rotate(shapely.box(-w / 2, -d / 2, w / 2, d / 2), math.degrees(angle), origin=(0, 0)), px, py)

    if kind == "capital":
        w = max(2.3 * s, 2 * least)
        if dry(shapely.Point(x, y).buffer(w * 0.75)):
            stand(_box(w, w, 4.4 * s + SINK), _spire(w * 0.98, 2.0 * s).translate((0, 0, 4.4 * s + SINK)), x, y, math.pi / 4)
            for i in range(4):
                tx, ty = x + w * 0.70 * math.cos(i * math.pi / 2), y + w * 0.70 * math.sin(i * math.pi / 2)
                body, cap = _tower(max(0.7 * s, 1.5 * nozzle), 5.0 * s + SINK, 1.5 * s)
                stand(body, cap, tx, ty)
            taken.append(shapely.Point(x, y).buffer(w * 0.70 + 0.85 * s))
    elif kind in ("city", "town"):
        w, d = max(1.45 * s, least), max(2.3 * s, 1.6 * least)
        a = rng.uniform(0, math.pi)
        plan = turned(w, d + w, x, y, a)
        if dry(plan):
            body = _box(w, d, 1.7 * s + SINK) + _box(w, w, 3.3 * s + SINK).translate((0, d / 2, 0))
            top = _gable(w, d, 0.9 * s).translate((0, 0, 1.7 * s + SINK)) + _spire(w, 2.3 * s).translate((0, d / 2, 3.3 * s + SINK))
            top = top - _box(w, w, 3.3 * s + SINK).translate((0, d / 2, 0))
            stand(body, top, x, y, a)
            taken.append(plan)
    ring = shapely.Point(x, y).buffer(big, quad_segs=12)
    inner = big - (0.75 * s if walls else 0.2)
    if walls:
        # a wall with a gate and towers, only where there is dry ground to stand on
        t = max(2 * nozzle, 0.9)
        n = 9 if kind == "capital" else 7
        turn = rng.uniform(0, 2 * math.pi)
        corners = [(x + big * math.cos(turn + 2 * math.pi * i / n), y + big * math.sin(turn + 2 * math.pi * i / n)) for i in range(n)]
        line = Polygon(corners)
        curtain = line.buffer(t / 2, join_style="mitre").difference(line.buffer(-t / 2, join_style="mitre"))
        gx, gy = (corners[0][0] + corners[1][0]) / 2, (corners[0][1] + corners[1][1]) / 2
        curtain = curtain.difference(shapely.Point(gx, gy).buffer(0.85 * s))
        if foot is not None:
            curtain = curtain.intersection(foot)
        curtain = shapely.union_all([g for g in S.polygons(curtain) if g.area > 1.2] or [Polygon()])
        if not curtain.is_empty:
            stone.append(S.prism(curtain, z - SINK, z + 1.4 * s))
        for cx, cy in corners:
            if dry(shapely.Point(cx, cy).buffer(0.85 * s)):
                body, cap = _tower(max(0.85 * s, 2.1 * nozzle), 2.2 * s + SINK, 1.0 * s)
                stand(body, cap, cx, cy)
        ring = shapely.Point(x, y).buffer(big + 1.0 * s, quad_segs=12)
        taken.append(line.exterior.buffer(t / 2 + 0.1))
    # houses from the centre out, turned round it, as close as streets allow
    want = {"capital": 30, "city": 17, "town": 9, "village": 5, "hamlet": 2}.get(kind, 0)
    if want:
        step = 0.9 * s
        spots = [(math.hypot(u, v), u, v) for u in np.arange(-inner, inner + 0.01, step) for v in np.arange(-inner, inner + 0.01, step)]
        built = 0
        for r, u, v in sorted(spots, key=lambda q: q[0] + 0.35 * step * math.sin(q[1] * 5.1 + q[2] * 3.7)):
            if built >= want:
                break
            if r > inner:
                continue
            a = math.atan2(v, u)
            w, d = max(least, rng.uniform(1.05, 1.3) * s), max(least * 1.15, rng.uniform(1.35, 1.8) * s)
            angle = a + (math.pi / 2 if rng.random() < 0.35 else 0.0) + rng.uniform(-0.18, 0.18)
            shape = turned(w, d, x + u, y + v, angle)
            if not dry(shape) or any(shape.distance(o) < 0.40 for o in taken):
                continue
            taken.append(shape)
            built += 1
            h = rng.uniform(0.8, 1.35) * s
            stand(_box(w, d, h + SINK), _gable(w, d, 0.7 * s).translate((0, 0, h + SINK)), x + u, y + v, angle)
    if port and sea is not None and not sea.is_empty:
        # a jetty from the shore straight out to sea
        near = shapely.ops.nearest_points(sea, shapely.Point(x, y))[0]
        dx, dy = near.x - x, near.y - y
        d = math.hypot(dx, dy)
        if 0.05 < d < big + 6 * s:
            ux, uy = dx / d, dy / d
            line = shapely.LineString([(near.x - ux * 0.8, near.y - uy * 0.8), (near.x + ux * 3.4 * s, near.y + uy * 3.4 * s)])
            pier = line.buffer(max(nozzle, 0.45), cap_style="flat")
            head = shapely.LineString([(near.x + ux * 3.2 * s - uy * 1.3 * s, near.y + uy * 3.2 * s + ux * 1.3 * s),
                                       (near.x + ux * 3.2 * s + uy * 1.3 * s, near.y + uy * 3.2 * s - ux * 1.3 * s)]).buffer(max(nozzle, 0.45), cap_style="flat")
            jetty = pier.union(head)
        else:
            jetty = None
    else:
        jetty = None
    return {"stone": S.union(stone), "roofs": S.union(roofs), "ring": ring, "radius": big + (1.0 * s if walls else 0.3), "jetty": jetty}


def ruin(kind: str, *, name: str, x: float, y: float, z: float, s: float, nozzle: float) -> dict[str, Any]:
    rng = rng_for(name, kind, round(x, 1))
    t = max(2.2 * nozzle, 0.95)
    out = []
    if kind in ("tower", "ruin:tower", "ruin:fort"):
        out.append(Manifold.cylinder(3.4 * s + SINK, 1.15 * s, 1.0 * s, 14).translate((x, y, z - SINK)) -
                   _box(4, 4, 3).rotate((24.0, 0.0, float(rng.uniform(0, 360)))).translate((x, y, z + 2.7 * s)))
    else:
        for i in range(6):
            a = i * math.pi / 3 + rng.uniform(-0.15, 0.15)
            h = float(rng.choice([0.9, 1.6, 2.4])) * s
            out.append(_place(_box(t, t, h + SINK), x + 1.7 * s * math.cos(a), y + 1.7 * s * math.sin(a), z - SINK, a))
    return {"stone": S.union(out), "roofs": S.EMPTY, "ring": shapely.Point(x, y).buffer(2.4 * s), "radius": 2.4 * s, "jetty": None}


# -- woods -----------------------------------------------------------------------------------------------------------------------
def _crown(kind: int) -> Manifold:
    """A unit tree: radius 1, foot at z = 0. Conifers are cones; the others a gumdrop with straight sides, so no crown hangs."""
    if kind == 1:
        return Manifold.cylinder(2.5, 1.0, 0.0, 8)
    ring = [(math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, 9)[:-1]]
    pts = [(cx, cy, 0.0) for cx, cy in ring] + [(cx, cy, 0.45) for cx, cy in ring]
    pts += [(0.74 * cx, 0.74 * cy, 1.12) for cx, cy in ring] + [(0.30 * cx, 0.30 * cy, 1.42) for cx, cy in ring]
    return _hull(pts)


def trees(points: np.ndarray, radii: np.ndarray, kinds: np.ndarray, ground: Callable[[np.ndarray, np.ndarray], np.ndarray]) -> Manifold:
    if not len(points):
        return S.EMPTY
    # the foot goes down to the lowest ground under the crown, so no crown hangs over a slope; on a cliff nothing grows
    round_ = [ground(points[:, 0] + radii * dx, points[:, 1] + radii * dy) for dx, dy in ((0, 0), (0.9, 0), (-0.9, 0), (0, 0.9), (0, -0.9))]
    low, high = np.min(round_, axis=0), np.max(round_, axis=0)
    keep = high - low < 1.5 * radii
    units = {k: _crown(k) for k in (0, 1)}
    out = []
    for (x, y), r, k, lo, hi in zip(points[keep], radii[keep], kinds[keep], low[keep], ground(points[:, 0], points[:, 1])[keep]):
        r = float(r) * (1.0 - 0.22 * min(1.0, (float(hi) - float(lo)) / float(r)))
        foot = min(float(hi), float(lo) + 0.55 * r)
        out.append(units[1 if k == 1 else 0].scale((r, r, r)).translate((float(x), float(y), foot - 0.05)))
        out.append(Manifold.cylinder(foot - float(lo) + 0.3, r, r, 8).translate((float(x), float(y), float(lo) - 0.3)))
    return S.union(out)


def scatter(area: Any, spacing: float, rng: np.random.Generator) -> np.ndarray:
    from ..mesh.detail import scatter as spread
    return spread(area, spacing, rng, 1.0, 0.34)


# -- clouds ----------------------------------------------------------------------------------------------------------------------
def clouds(area: Any, outline: Any, xs: np.ndarray, ys: np.ndarray, under: np.ndarray, puff: float, lift: float) -> tuple[Any, np.ndarray]:
    """Banks of cloud over ``area``: overlapping puffs of several sizes on a smooth base. Returns the scalloped outline and the
    top of the bank as a grid (a surface, so it never hangs)."""
    from scipy import ndimage as ndi

    rng = rng_for("fog", round(area.area, 1))
    pts = scatter(area.buffer(-puff * 0.25), puff * 1.15, rng)
    if not len(pts):
        return Polygon(), under
    r = puff * rng.uniform(0.72, 1.35, len(pts))
    shape = shapely.union_all(shapely.buffer(shapely.points(pts), r * 0.96, quad_segs=10)).buffer(-0.15).buffer(0.15)
    # small gaps between puffs close; the outer edge keeps its scallops
    shape = shapely.union_all([Polygon(g.exterior, [h for h in g.interiors if Polygon(h).area > 40]) for g in S.polygons(shape)] or [Polygon()])
    shape = shape.intersection(outline)
    cell = xs[1] - xs[0]
    floor = ndi.gaussian_filter(ndi.maximum_filter(under, size=max(3, int(puff * 1.2 / cell))), puff * 0.7 / cell) + lift
    top = floor.copy()
    for (x, y), radius in zip(pts, r):
        j0, j1 = np.searchsorted(xs, [x - radius, x + radius])
        i0, i1 = np.searchsorted(ys, [y - radius, y + radius])
        if j1 <= j0 or i1 <= i0:
            continue
        X, Y = np.meshgrid(xs[j0:j1], ys[i0:i1])
        q = radius * radius - (X - x) ** 2 - (Y - y) ** 2
        dome = floor[i0:i1, j0:j1] + 0.62 * np.sqrt(np.maximum(q, 0.0))
        sub = top[i0:i1, j0:j1]
        np.maximum(sub, np.where(q > 0, dome, -1e9), out=sub)
    return shape, ndi.gaussian_filter(top, 0.22 / cell)


# -- the rose, the flags and the keys ----------------------------------------------------------------------------------------------
def rose(size: float, x: float, y: float, z: float, nozzle: float, north: str = "N") -> tuple[Manifold, Any]:
    """A compass rose standing on a flat surface at ``z``: eight ridged points, a ring and the letter."""
    flat = T.compass(size, nozzle=nozzle, north=north)
    low = 0.6
    parts = [S.prism(flat["ring"], -SINK, low), S.prism(flat["north"], -SINK, low)]
    height = max(1.6, size * 0.085)
    for p in flat["points"]:
        top = height if p["long"] else height * 0.72
        tx, ty = p["tip"]
        for sx, sy in p["sides"]:
            parts.append(_hull([(0, 0, -SINK), (sx, sy, -SINK), (tx, ty, -SINK), (0, 0, top), (tx, ty, 0.25), (sx, sy, 0.25)]))
    return S.union(parts).translate((x, y, z)), affinity.translate(flat["footprint"], x, y)


def flag(label: str, nozzle: float, fit: float) -> Manifold:
    """A pennant printed lying down: a square pole that goes into a square hole and a flag with its chapter cut into it."""
    side = max(1.9, 4 * nozzle)
    height = 17.0
    pole = shapely.box(0, 0, side, height)
    cloth = Polygon([(side * 0.5, height), (side + 9.5, height), (side + 7.4, height - 3.1), (side + 9.5, height - 6.2), (side * 0.5, height - 6.2)])
    body = S.prism(pole.union(cloth), 0.0, side)
    letters, _cap = T.fit(label, 3.6, 6.6, T.min_cap(nozzle))
    if not letters.is_empty:
        body = body - S.prism(affinity.translate(letters, side + 3.6, height - 3.1), side - 0.6, side + 1)
    # a small bevel leads the pole into its hole
    tip = _hull([(0.35, -1.0, 0.35), (side - 0.35, -1.0, 0.35), (0.35, -1.0, side - 0.35), (side - 0.35, -1.0, side - 0.35),
                 (0, 0.2, 0), (side, 0.2, 0), (0, 0.2, side), (side, 0.2, side)])
    return body + (tip ^ Manifold.cube((side, 3, side)).translate((0, -1.0, 0)))


def key_shape(length: float, waist: float, end: float) -> Any:
    """A bow tie centred on the origin, its long side along x."""
    h = length / 2
    return Polygon([(-h, -end / 2), (-h, end / 2), (0, waist / 2), (h, end / 2), (h, -end / 2), (0, -waist / 2)])
