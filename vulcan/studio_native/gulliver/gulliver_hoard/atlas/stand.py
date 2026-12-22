"""What the map stands on and how it comes apart: the stepped base with its sloping title, a loose nameplate, and the pieces that fit
a print bed with the printed keys that hold them together."""

from __future__ import annotations

import math
from typing import Any, Optional

import manifold3d as mf
import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import Polygon, box

from ..mesh import plaque as plaque_mod
from ..mesh import seams as seams_mod
from ..mesh import solids as S
from ..mesh.build import _seam_pins, _unpinch
from . import miniatures as M
from . import text as T

FLANGE = 4.4               # how far the base reaches out
LIP = 1.3                  # the flat ledge right around the map
FOOT = 1.4                 # height of the straight edge at the bottom
LETTER = 0.8
KEY = (13.0, 4.2, 8.0)     # a printed bow tie: length, waist, ends
KEY_DEPTH = 2.4


def _union(geoms: list[Any]) -> Any:
    gs = [g for g in geoms if g is not None and not g.is_empty]
    return shapely.union_all(np.array(gs, dtype=object)) if gs else Polygon()


def tidy(solid: Any) -> Any:
    """What a slicer would print and nothing else: no slivers without volume, no edge where two bodies only touch once the
    corners are rounded to the precision of a file."""
    for attempt in range(5):
        solid = S.clean(solid)
        if solid.is_empty():
            return solid
        bodies = solid.decompose()
        real = [b for b in bodies if b.volume() > 0.02]
        if len(real) < len(bodies):
            solid = mf.Manifold.compose(real) if real else S.EMPTY
        if solid.is_empty() or not len(S.open_edges(solid)):
            return solid
        solid = S.unpinch(solid.simplify(0.002 * (attempt + 1)), r=0.035 + 0.02 * attempt)
    return solid


def _wedge(x0: float, y0: float, x1: float, y1: float, low: float, high: float, lift: float = 0.0) -> Any:
    """A desk: ``low`` at the front (y0), ``high`` at the back, its corners rounded in plan by the caller."""
    pts = [(x, y, 0.0) for x in (x0, x1) for y in (y0, y1)] + [(x, y0, low + lift) for x in (x0, x1)] + [(x, y1, high + lift) for x in (x0, x1)]
    return mf.Manifold.hull_points(np.asarray(pts, dtype=np.float64))


def _writing(title: str, subtitle: str, mm_per_km: float, room: float, nozzle: float, floor: float, big: float) -> tuple[Any, float, float]:
    """The two lines of a plate centred on x = 0 with their base at y = 0: the title over the subtitle and the scale bar."""
    head, cap = T.fit(title, big, room, floor)
    if head.is_empty and title:
        words = title
        while head.is_empty and len(words) > 3:
            words = words[:-2].rstrip()
            head, cap = T.fit(words + "…", floor, room, floor)
    small = max(floor, min(cap * 0.52, 4.2)) if cap else floor
    rows: list[Any] = []
    if subtitle:
        sub, small = T.fit(subtitle, small, room, floor)
        if not sub.is_empty:
            rows.append(sub)
    if mm_per_km > 0:
        bar, label = plaque_mod.scale_bar(mm_per_km / 1000.0, min(46.0, room * 0.42), max(1.9, 2 * nozzle + 0.9), wall_mm=max(0.45, nozzle * 1.05))
        if label:
            letters = T.shape(label, round(max(floor, small if rows else floor), 2))
            bx0, by0, bx1, by1 = bar.bounds
            lw = letters.bounds[2] - letters.bounds[0]
            bar = affinity.translate(bar, -bx0, -(by0 + by1) / 2)
            row = _union([bar, affinity.translate(letters, bx1 - bx0 + 1.8 + lw / 2, 0)])
            if row.bounds[2] - row.bounds[0] <= room:
                rows.append(affinity.translate(row, -(row.bounds[0] + row.bounds[2]) / 2, 0))
    # one line when both fit side by side
    if len(rows) == 2:
        w0, w1 = (r.bounds[2] - r.bounds[0] for r in rows)
        if w0 + w1 + 7 <= room:
            left = affinity.translate(rows[0], -(w0 + w1 + 7) / 2 + w0 / 2, 0)
            right = affinity.translate(rows[1], (w0 + w1 + 7) / 2 - w1 / 2, 0)
            rows = [_union([left, right])]
    out, y = [], 0.0
    line = max(small, floor) * 1.15
    for row in reversed(rows):
        out.append(affinity.translate(row, 0, y + line / 2))
        y += line + 1.5
    if not head.is_empty:
        out.append(affinity.translate(head, 0, y + cap * 0.56))
        y += cap * 1.14
    else:
        y -= 1.5
    art = _union(out)
    width = art.bounds[2] - art.bounds[0] if not art.is_empty else 0.0
    return art, width, y


def plate(title: str, subtitle: str, mm_per_km: float, nozzle: float, floor: float, room: float, *, big: float, low: float = 2.2,
          high: Optional[float] = None) -> Optional[tuple[Any, Any, Any, float]]:
    """A desk-shaped nameplate with its back edge on y = 0: (body, letters, footprint, height at the back)."""
    art, width, tall = _writing(title, subtitle, mm_per_km, room - 10, nozzle, floor, big)
    if art.is_empty:
        return None
    w, d = max(width + 11, 40.0), tall + 5.0
    high = high or low + d * math.tan(math.radians(20))
    foot = box(-w / 2, -d, w / 2, 0).buffer(-2.2).buffer(2.2, quad_segs=8)
    desk = S.intersect(_wedge(-w, -d, w, 0, low, high), S.prism(foot, 0, high + 5))
    art = _unpinch(affinity.translate(art, 0, -d + 2.4))
    up = _wedge(-w, -d, w, 0, low, high, LETTER)
    down = _wedge(-w, -d, w, 0, low, high, -0.45)
    letters = S.subtract(S.intersect(S.prism(art, 0.3, high + 5), up), [down])
    return S.subtract(desk, [letters]), letters, foot, high


def pedestal(outline: Any, style: str, sea_z: float, title: str, subtitle: str, mm_per_km: float, nozzle: float, floor: float,
             plinth: float) -> tuple[Any, Any, Any]:
    """The base under and around the map: (solid, letters, footprint). The map itself fills ``outline`` from ``plinth`` up."""
    def out(d: float) -> Any:
        g = outline.buffer(d, quad_segs=12)
        return _union([Polygon(q.exterior) for q in S.polygons(g)])

    minx, miny, maxx, maxy = outline.bounds
    W, H = maxx - minx, maxy - miny
    frame_w = max(5.0, min(9.0, W * 0.032))
    reach = frame_w if style == "frame" else FLANGE
    flange = out(reach)
    layers = [S.prism(flange, 0.0, FOOT), S.prism(outline.buffer(0.01), 0.0, plinth)]
    if style == "frame":
        rim = sea_z + 1.6
        ring = out(reach)
        layers.append(S.subtract(S.prism(ring, 0.0, rim - 1.4), [S.prism(outline, plinth, rim)]))
        for i in range(7):                                          # the outer edge eased layer by layer
            z = rim - 1.4 + i * 0.2
            layers.append(S.subtract(S.prism(out(reach - 0.10 - 1.5 * (1 - math.cos(i / 6 * math.pi / 2))), z - 0.01, z + 0.2), [S.prism(outline, plinth, rim + 1)]))
    else:
        steps = max(2, int(round((plinth - FOOT) / 0.2)))
        for i in range(steps):                                      # a cove from the foot up to the ledge around the map
            u = (i + 1) / steps
            layers.append(S.prism(out(LIP + (FLANGE - LIP) * (1 - u) ** 1.8), FOOT - 0.01, FOOT + (plinth - FOOT) * u))
    base, letters, foot = S.union(layers), S.EMPTY, flange
    if title:
        made = plate(title, subtitle, mm_per_km, nozzle, floor, min(W * 0.66, 170.0) if W > 90 else min(W * 0.94, 60.0) if W > 60 else W + 8, big=min(10.0, max(4.2, W * 0.037)),
                     high=None)
        if made:
            desk, art, desk_foot, high = made
            pw = desk_foot.bounds[2] - desk_foot.bounds[0]
            # where the front of the base is straightest under the plate, and near the middle
            fx = np.linspace(flange.bounds[0], flange.bounds[2], 160)
            low = []
            for x in fx:
                cut = flange.intersection(shapely.LineString([(x, miny - 50), (x, maxy + 50)]))
                low.append(cut.bounds[1] if not cut.is_empty else np.nan)
            low_y = np.asarray(low)
            best = None
            for cx in np.linspace(flange.bounds[0] + pw / 2, flange.bounds[2] - pw / 2, 61) if flange.bounds[2] - flange.bounds[0] > pw else [(minx + maxx) / 2]:
                under = low_y[(fx >= cx - pw / 2) & (fx <= cx + pw / 2)]
                under = under[np.isfinite(under)]
                if not len(under):
                    continue
                score = (under.max() - under.min()) * 1.0 + (under.min() - np.nanmin(low_y)) * 0.35 + abs(cx - (minx + maxx) / 2) * 0.05
                if best is None or score < best[0]:
                    best = (score, float(cx), float(under.min()), float(under.max()))
            if best:
                _s, cx, near, far = best
                y = near + (reach if style == "frame" else FLANGE) * 0.55
                here = affinity.translate(desk_foot, cx, y)
                fill = box(cx - pw / 2, y - 3, cx + pw / 2, far + 1.5).difference(out(0.0))
                apron = _union([flange, here, fill])
                apron = apron.buffer(3.0, quad_segs=8).buffer(-3.0, quad_segs=8)
                apron = Polygon(max(S.polygons(apron), key=lambda g: g.area).exterior)
                clear = S.prism(out(0.02), plinth, high + 30)
                body = S.subtract(desk.translate((cx, y, 0)), [clear])
                letters = S.subtract(art.translate((cx, y, 0)), [clear])
                base = S.union([base, S.prism(apron, 0, FOOT), body])
                base = S.subtract(base, [letters])
                foot = apron
    return base, letters, foot


# -- pieces --------------------------------------------------------------------------------------------------------------------------
def _fits(w: float, h: float, bed: tuple[float, float]) -> bool:
    return (w <= bed[0] and h <= bed[1]) or (h <= bed[0] and w <= bed[1])


def _grid(w: float, h: float, bed: tuple[float, float], slack: float) -> tuple[int, int]:
    best = None
    for nx in range(1, 13):
        for ny in range(1, 13):
            tw, th = w / nx + (slack if nx > 1 else 0), h / ny + (slack if ny > 1 else 0)
            if _fits(tw, th, bed) and (best is None or (nx * ny, abs(w / nx - h / ny)) < best[0]):
                best = ((nx * ny, abs(w / nx - h / ny)), (nx, ny))
    return best[1] if best else (12, 12)


def cut(parts: dict[str, Any], single: Any, foot: Any, *, hexes: Optional[list[Any]], bed: tuple[float, float], split: bool, joint: str,
        fit: float, keep_whole: Any, roads: Any, height: float, expand: bool = False) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any], Any]:
    """Cut the model into pieces. Returns (pieces, what was used, parts, single): the parts come back with their pockets cut."""
    minx, miny, maxx, maxy = foot.bounds
    info: dict[str, Any] = {"keys": 0, "pins": 0, "grid": [1, 1]}
    margin = 4.0
    tiles: list[dict[str, Any]] = []
    joints: list[tuple[float, float, float]] = []
    if hexes:
        order = sorted(range(len(hexes)), key=lambda i: (-round(hexes[i].centroid.y, 1), hexes[i].centroid.x))
        edges: dict[tuple[float, float], int] = {}
        for n, i in enumerate(order):
            ring = list(hexes[i].exterior.coords)[:-1]
            for a, b in zip(ring, ring[1:] + ring[:1]):
                mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                known = next((q for q in edges if math.hypot(q[0] - mid[0], q[1] - mid[1]) < 0.2), None)
                if known:
                    edges[known] += 1
                else:
                    edges[mid] = 1
                    joints.append((*mid, math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))))
            tiles.append({"id": str(n + 1), "row": 0, "col": n, "poly": hexes[i].buffer(-0.08, join_style="mitre"), "box": hexes[i].bounds})
        info["shared"] = sum(1 for v in edges.values() if v > 1)
        if not expand:
            joints = [j for j in joints if edges[(j[0], j[1])] > 1]
        info["grid"] = [len(hexes), 1]
    elif split and not _fits(maxx - minx, maxy - miny, (bed[0] - margin, bed[1] - margin)):
        room = (bed[0] - margin, bed[1] - margin)
        nx, ny = _grid(maxx - minx, maxy - miny, room, 13.0)
        info["grid"] = [nx, ny]
        tiles = seams_mod.street_tiles((minx - 0.5, miny - 0.5, maxx + 0.5, maxy + 0.5), nx, ny, keep_whole, roads, band_mm=6.0)
        solid = foot.buffer(-(KEY[0] / 2 + 1.5))
        for seam in seams_mod.seam_lines(tiles):
            inside = seam.intersection(solid)
            for run in [g for g in getattr(inside, "geoms", [inside]) if g.geom_type == "LineString" and g.length > KEY[2] + 1]:
                joints += seams_mod.pin_points(run, spacing_mm=55.0, margin_mm=KEY[2] / 2 + 0.5)
        info["shared"] = len(joints)
    if not tiles:
        return [], info, parts, single
    cuts: list[Any] = []
    if joint == "keys":
        shape = M.key_shape(*KEY)
        for x, y, angle in joints:
            cuts.append(S.prism(affinity.translate(affinity.rotate(shape, angle + 90, origin=(0, 0)), x, y), -1.0, KEY_DEPTH))
        info["keys"] = info["shared"]
    elif joint == "pins":
        r = 1.75 / 2 + fit
        for x, y, angle in joints:
            cuts.append(mf.Manifold.cylinder(12.0, r, r, 20, True).rotate((0, 90, 0)).rotate((0, 0, angle + 90)).translate((x, y, min(height * 0.5, 2.2))))
        info["pins"] = info["shared"]
    if cuts:
        tool = S.union(cuts)
        parts = {n: S.subtract(m, [tool]) for n, m in parts.items()}
        single = S.subtract(single, [tool])
    out = []
    for t in tiles:
        poly = t["poly"] if hexes else t["poly"].buffer(-0.05, join_style="mitre")
        mine = poly.intersection(foot)
        if mine.is_empty or mine.area < 20:
            continue
        cutter = S.prism(poly, -2.0, 1000.0)
        sub = {n: tidy(S.intersect(m, cutter)) for n, m in parts.items()}
        sub = {n: m for n, m in sub.items() if not m.is_empty()}
        one = tidy(S.intersect(single, cutter))
        biggest = max(S.polygons(mine), key=lambda g: g.area)
        spot = biggest.centroid if biggest.buffer(-6).contains(biggest.centroid) else biggest.representative_point()
        letters, _cap = T.fit(t["id"], 7.0, 24.0, 3.0)
        mark = S.prism(affinity.translate(affinity.scale(letters, -1, 1, origin=(0, 0)), spot.x, spot.y), -1.0, 0.45)
        one = S.subtract(one, [mark])
        low = min(sub, key=lambda n: (round(sub[n].bounding_box()[2], 2), -sub[n].volume()))
        sub[low] = S.subtract(sub[low], [mark])
        out.append({**t, "parts": sub, "single": one, "foot": mine})
    return out, info, parts, single


__all__ = ["pedestal", "plate", "cut", "_seam_pins"]
