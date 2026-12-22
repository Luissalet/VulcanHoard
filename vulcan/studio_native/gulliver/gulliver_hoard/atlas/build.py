"""An invented map made solid: relief whose mountains stand up and whose plains lie down, coasts and rivers cut as wide as they
print, woods, walled cities, names, the journey so far and clouds over what nobody has seen, on a base with its title.

Everything is a surface seen from above or stands on one, so no part hangs. In colour the same solid is split into one part per
filament; the parts fit each other exactly and ``single`` is always the whole model as one closed body."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import numpy as np
import shapely
import shapely.ops
from scipy import ndimage as ndi
from shapely import affinity
from shapely.geometry import LineString, Polygon, box

from ..errors import Cancelled, GulliverError
from ..geo import nice_scale
from ..mesh import solids as S
from ..mesh.build import _below, _inside, _sample, _unpinch
from . import miniatures as M
from . import package as P
from . import stand
from . import text as T
from .layout import KINDS, Canvas, place_names
from .params import WorldParams, filaments
from .stand import tidy

SHORE = 0.9                # the land stands this much over the water at the coast
SKIN = 0.8                 # thickness of a colour laid into the ground
SEA_SKIN = 1.0             # depth to which the sea is its own colour
RIVER_DEPTH = 0.75         # a river in one colour is a groove; with its own colour it lies just under its banks
RIVER_SHALLOW = 0.32
PLINTH = 3.2
SINK_IN = 0.4
SETTLED = ("capital", "city", "town", "village")


@dataclass
class WorldResult:
    params: WorldParams
    parts: dict[str, Any]
    single: Any
    colors: dict[str, str]
    tiles: list[dict[str, Any]] = field(default_factory=list)
    extras: dict[str, dict[str, Any]] = field(default_factory=dict)       # name -> {solid, count, part}
    stats: dict[str, Any] = field(default_factory=dict)
    notes: list[dict[str, str]] = field(default_factory=list)
    footprints: dict[str, Any] = field(default_factory=dict)
    Z: Optional[np.ndarray] = None
    xs: Optional[np.ndarray] = None
    ys: Optional[np.ndarray] = None


class _Clock:
    def __init__(self, progress: Optional[Callable[[float, str], None]], cancelled: Optional[Callable[[], bool]]):
        self.progress, self.cancelled, self.times, self._last, self._name = progress, cancelled, {}, time.monotonic(), ""

    def step(self, fraction: float, message: str) -> None:
        if self.cancelled and self.cancelled():
            raise Cancelled()
        now = time.monotonic()
        if self._name:
            self.times[self._name] = round(now - self._last, 2)
        self._last, self._name = now, message
        if self.progress:
            self.progress(fraction, message)


def _union(geoms: list[Any]) -> Any:
    gs = [g for g in geoms if g is not None and not g.is_empty]
    return shapely.union_all(np.array(gs, dtype=object)) if gs else Polygon()


def _big(geom: Any, least: float, holes: float = 0.0) -> Any:
    """Only the pieces of at least ``least`` mm², their holes under ``holes`` mm² filled."""
    out = []
    for g in S.polygons(geom):
        if g.area >= least:
            out.append(Polygon(g.exterior, [h for h in g.interiors if Polygon(h).area >= holes]))
    return _union(out)


def _smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _talus(Z: np.ndarray, cell: float, slope: float) -> np.ndarray:
    """No face steeper than about ``slope``: a cliff of the map gets at its foot the spurs and gullies a real one has."""
    rng = np.random.default_rng(7)
    grain = sum(w * (lambda g: g / max(1e-9, float(g.std())))(ndi.gaussian_filter(rng.standard_normal(Z.shape), size / cell)) for w, size in ((1.0, 1.15), (0.55, 0.45)))
    step = slope * cell * np.clip(1.0 + 0.42 * grain, 0.42, 2.4)
    out = Z.copy()
    for _ in range(int(min(110, (Z.max() - Z.min()) / (slope * cell * 0.5) + 1))):
        before = out
        side, corner = out - step, out - step * math.sqrt(2)
        out = out.copy()
        np.maximum(out[1:], side[:-1], out=out[1:])
        np.maximum(out[:-1], side[1:], out=out[:-1])
        np.maximum(out[:, 1:], side[:, :-1], out=out[:, 1:])
        np.maximum(out[:, :-1], side[:, 1:], out=out[:, :-1])
        np.maximum(out[1:, 1:], corner[:-1, :-1], out=out[1:, 1:])
        np.maximum(out[:-1, :-1], corner[1:, 1:], out=out[:-1, :-1])
        np.maximum(out[1:, :-1], corner[:-1, 1:], out=out[1:, :-1])
        np.maximum(out[:-1, 1:], corner[1:, :-1], out=out[:-1, 1:])
        if float(np.max(out - before)) < 1e-3:
            break
    raised = np.clip((out - Z) / 0.6, 0, 1)
    return out * (1 - raised) + ndi.gaussian_filter(out, 0.24 / cell) * raised


def _chaikin(line: np.ndarray, passes: int = 2) -> np.ndarray:
    for _ in range(passes):
        if len(line) < 3:
            break
        a, b = line[:-1], line[1:]
        mid = np.empty((2 * len(a), 2))
        mid[0::2], mid[1::2] = a * 0.75 + b * 0.25, a * 0.25 + b * 0.75
        line = np.vstack([line[:1], mid, line[-1:]])
    return line


def _dashes(line: Any, on: float, off: float) -> list[Any]:
    out, at = [], 0.0
    n = max(1, round((line.length + off) / (on + off)))
    k = (line.length + off) / (n * (on + off))
    on, off = on * k, off * k
    while at < line.length - 0.2:
        out.append(shapely.ops.substring(line, at, min(line.length, at + on)))
        at += on + off
    return out


def _island(rm: P.ReliefMap) -> Any:
    """The land under the seed, in km."""
    ny, nx = rm.water.shape
    dx, dy = rm.width_km / nx, rm.height_km / ny
    F = ndi.gaussian_filter((rm.water == 1).astype(float), 0.8)
    land = _below(F, (np.arange(nx) + 0.5) * dx, (np.arange(ny) + 0.5) * dy, 0.5)
    pieces = S.polygons(land)
    if not pieces:
        raise GulliverError("empty", "There is no land in this piece of the map.", "Move the piece over an island.")
    seed = shapely.Point(rm.seed) if rm.seed else max(pieces, key=lambda g: g.area).representative_point()
    return min(pieces, key=lambda g: (round(g.distance(seed), 3), -g.area))


def _outline(rm: P.ReliefMap) -> list[Any]:
    if rm.shape == "island":
        land = _island(rm)
        span = max(land.bounds[2] - land.bounds[0], land.bounds[3] - land.bounds[1])
        # the coast in broad strokes: headlands stay, a hundred inlets would only make a ragged edge
        soft = span * 0.02
        out = Polygon(land.exterior).buffer(soft * 1.6 + rm.margin_km, quad_segs=12).buffer(-soft * 1.6, quad_segs=12)
        out = out.intersection(box(0, 0, rm.width_km, rm.height_km))
        return [max(S.polygons(out), key=lambda g: g.area).simplify(span * 0.0006)]
    rings = [Polygon(r).buffer(0) for r in rm.rings]
    rings = [r for r in rings if not r.is_empty]
    return rings or [box(0, 0, rm.width_km, rm.height_km)]


def build(rm: P.ReliefMap, params: WorldParams, *, progress: Optional[Callable[[float, str], None]] = None,
          cancelled: Optional[Callable[[], bool]] = None, bed: tuple[float, float] = (256.0, 256.0), name: str = "") -> WorldResult:
    p = params
    clock = _Clock(progress, cancelled)
    clock.step(0.02, "Outline")
    notes: list[dict[str, str]] = []

    def note(es: str, en: str) -> None:
        notes.append({"es": es, "en": en})

    es = rm.lang == "es"
    nozzle, two = p.nozzle_mm, 2 * p.nozzle_mm
    pieces_km = _outline(rm)
    hexes = rm.shape == "hexes"
    whole_km = _union(pieces_km)
    kx0, ky0, kx1, ky1 = whole_km.bounds
    k = p.size_mm / max(kx1 - kx0, ky1 - ky0)
    W, H = (kx1 - kx0) * k, (ky1 - ky0) * k
    s = min(1.5, max(0.8, math.sqrt(p.size_mm / 180.0)))         # size of the miniatures: grows slower than the map

    def mm(geom: Any) -> Any:
        return affinity.affine_transform(geom, [k, 0, 0, k, -kx0 * k, -ky0 * k])

    def pts_mm(a: np.ndarray) -> np.ndarray:
        return (a - (kx0, ky0)) * k

    pieces = [mm(g) for g in pieces_km]
    outline = _union(pieces) if not hexes else _union([g.buffer(0.01, join_style="mitre") for g in pieces]).buffer(-0.01, join_style="mitre")
    base_style = "none" if hexes else p.base
    foot = 0.0 if base_style == "none" else PLINTH
    under = max(p.base_mm, stand.KEY_DEPTH + 1.8) if foot == 0 and p.joint == "keys" else p.base_mm
    sea_z = foot + under

    # 1. the ground ---------------------------------------------------------------------------------------------------------------
    clock.step(0.06, "Ground")
    cell = max(p.detail_mm, math.sqrt(W * H / 1_600_000))
    if cell > p.detail_mm * 1.01:
        note(f"Terreno a {cell:.2f} mm por celda para no pasar de tamaño.", f"Ground at {cell:.2f} mm a cell to keep the size in hand.")
    nx, ny = max(24, int(W / cell) + 3), max(24, int(H / cell) + 3)
    xs, ys = np.linspace(-1.0, W + 1.0, nx), np.linspace(-1.0, H + 1.0, ny)
    cell = float(xs[1] - xs[0])
    X, Y = np.meshgrid(xs, ys)
    rows, cols = rm.elevation.shape
    gi = (Y / k + ky0) / rm.height_km * rows - 0.5
    gj = (X / k + kx0) / rm.width_km * cols - 0.5

    def sample(grid: np.ndarray, order: int = 1) -> np.ndarray:
        return ndi.map_coordinates(grid.astype(np.float64), [gi, gj], order=order, mode="nearest")

    src = k * rm.width_km / cols                                  # mm of model per cell of the map
    soft = max(0.30, 0.55 * src, min(1.2, 0.55 * rm.coarse_km * k))      # the map's own cells never show as steps on a coast
    wet = ndi.gaussian_filter(sample((rm.water == 1).astype(float)), soft / cell)
    land = _below(wet, xs, ys, 0.5)
    land = Polygon() if land is None else land.buffer(0.45, quad_segs=6).buffer(-0.80, quad_segs=6).buffer(0.35, quad_segs=6)
    town_spots = [shapely.Point(*pts_mm(np.array([[q["x"], q["y"]]]))[0]) for q in rm.places if q["kind"] in SETTLED]
    land = _union([g for g in S.polygons(land) if g.area >= 3.0 or any(g.distance(t) < 0.5 for t in town_spots)]).simplify(0.03)
    if rm.shape == "island" and rm.margin_km <= 0:
        land = land.union(outline.buffer(1.0).difference(outline.buffer(-0.9))).buffer(0.3).buffer(-0.3)
    frame_box = box(-1, -1, W + 1, H + 1)
    land = land.intersection(frame_box)
    sea = frame_box.difference(land)
    has_sea = sea.intersection(outline).area > 2.0
    lakes = _below(-ndi.gaussian_filter(sample((rm.water == 2).astype(float)), soft / cell), xs, ys, -0.5)
    lakes = _big(lakes.buffer(-0.3).buffer(0.3).intersection(land.buffer(-1.0)), 3.5) if lakes is not None else Polygon()

    E = np.where(rm.water == 1, 0.0, np.maximum(rm.elevation, 0.0))
    Eg = np.maximum(sample(E, 1), 0.0)
    on_land = _inside(land, X, Y)
    inside = _inside(outline, X, Y)
    heights = Eg[on_land & inside]
    top_m = float(np.percentile(heights, 99.6)) if len(heights) else 1.0
    top_m = max(top_m, 1.0)
    relief = p.relief_mm or min(34.0, max(5.0, p.size_mm * 0.098 * min(1.25, max(0.42, (top_m / 2400.0) ** 0.4))))
    # a plain drawn at this height would be all bumps; a range smoothed like a plain would be a dune
    broad = ndi.gaussian_filter(Eg, 1.3 / cell)
    fine = ndi.gaussian_filter(Eg, max(0.22, 0.45 * src) / cell)
    window = max(3, int(5.0 / cell))
    rough = ndi.gaussian_filter(ndi.maximum_filter(broad, window) - ndi.minimum_filter(broad, window), 1.6 / cell) / top_m
    steep = _smoothstep(0.07, 0.26, rough)
    G = steep * fine + (1 - steep) * broad
    G = G + 0.55 * steep * (G - ndi.gaussian_filter(G, 1.7 / cell))          # crests a little sharper, valleys a little deeper
    t = np.maximum(G, 0.0) / top_m
    Z = _talus(relief * np.where(t > 1, 1 + (t - 1) * 0.6, t ** 0.92), cell, 1.75) + sea_z + SHORE

    # 2. lakes and rivers -------------------------------------------------------------------------------------------------------------
    clock.step(0.14, "Water")
    lake_parts: list[tuple[Any, float]] = []
    for lake in S.polygons(lakes):
        rim = _inside(lake.buffer(2.2 * cell + 0.5), X, Y)
        inner = _inside(lake, X, Y)
        ring = rim & ~inner
        if not ring.any():
            continue
        level = max(sea_z + 0.35, float(np.percentile(Z[ring], 12)) - 0.55)
        # the shore comes down to the water and never dips under it
        near = np.clip(1 - ndi.distance_transform_edt(~inner) * cell / 2.4, 0, 1) if inner.any() else np.zeros_like(Z)
        Z = Z * (1 - 0.75 * near) + np.maximum(np.minimum(Z, level + 1.4), level + 0.6) * 0.75 * near
        Z = np.where(rim, np.maximum(Z, level + 0.55), Z)
        lake_parts.append((lake, level))
    dry = land.difference(lakes) if not lakes.is_empty else land
    river_shape = Polygon()
    river_n = 0
    if p.rivers and rm.rivers:
        rivers = []
        for r in rm.rivers:
            line = LineString(_chaikin(pts_mm(r["points"]))).intersection(outline)
            for g in getattr(line, "geoms", [line]):
                if g.geom_type == "LineString" and g.length > 1.5:
                    rivers.append((float(r.get("flow") or 0.1), g))
        rivers.sort(key=lambda r: (-r[0], -r[1].length))
        area = max(1.0, dry.intersection(outline).area)
        budget = area * (0.006 + 0.044 * p.river_detail)
        chosen, used, kept = [], 0.0, []
        for flow, line in rivers:
            if used > budget:
                break
            if flow < 0.35 and (line.length < 7 or p.river_detail <= 0):
                continue
            # streams that run beside one already drawn only thicken it
            if flow < 0.35 and kept and line.buffer(1.3).intersection(shapely.union_all(kept[-60:])).length > 0.45 * line.length:
                continue
            wide = min(2.6, max(1.6 * nozzle, (0.55 + 1.7 * flow ** 1.1) * s))
            chosen.append(line.buffer(wide / 2, quad_segs=4))
            kept.append(line)
            used += line.length
            river_n += 1
        river_shape = _union(chosen)
        if not river_shape.is_empty:
            river_shape = river_shape.intersection(dry.buffer(0.25)).buffer(0.12).buffer(-0.12)
            river_shape = _big(river_shape, 1.2, 0.8)
            channel = _inside(river_shape, X, Y)
            if channel.any():
                d = ndi.distance_transform_edt(~channel) * cell
                Z = np.maximum(Z - 0.75 * np.exp(-(d / 1.5) ** 2), np.minimum(Z, sea_z + SHORE * 0.8))
    if not p.rivers:
        river_shape = Polygon()
    river_deep = RIVER_SHALLOW if p.color == "color" else RIVER_DEPTH

    # 3. towns, on ground made level for them -----------------------------------------------------------------------------------------
    clock.step(0.22, "Towns")
    fog_area = Polygon()
    if p.fog and rm.fog is not None:
        hidden = _below(ndi.gaussian_filter(sample((rm.fog != 0).astype(float)), 1.2 / cell), xs, ys, 0.5)
        if hidden is not None:
            fog_area = _big(hidden.buffer(-0.8).buffer(0.8).intersection(outline), 30.0)
    room = max(1.0, land.intersection(outline).area)
    allowed = {"auto": SETTLED, "all": SETTLED + ("hamlet", "abbey", "tower", "mill", "inn"), "towns": ("capital", "city", "town"), "cities": ("capital", "city"), "none": ()}[p.places]
    found = []
    for q in sorted(rm.places, key=lambda d: -d["size"]):
        x, y = pts_mm(np.array([[q["x"], q["y"]]]))[0]
        kind = q["kind"]
        old = kind.startswith("ruin:") or kind.startswith("stamp:") or kind in ("tower", "abbey")
        if p.places == "none" or not (kind in allowed or (old and p.places not in ("cities", "towns"))):
            continue
        reach = {"capital": 7.3, "city": 5.8, "town": 3.7, "village": 2.6}.get(kind, 2.4) * s
        here = shapely.Point(x, y)
        if not outline.buffer(-reach * 0.75).contains(here) or fog_area.distance(here) < reach * 0.6:
            continue
        if any(math.hypot(x - o["x"], y - o["y"]) < (reach + o["reach"]) * 0.98 for o in found):
            continue
        if land.distance(here) > 1.5 * s or lakes.contains(here):
            continue
        if len(found) >= max(3, room / (620 if p.places == "all" else 900)):
            break
        found.append({**q, "x": float(x), "y": float(y), "reach": reach, "old": old})
    towns = []
    level_ground = dry.buffer(-0.2).difference(river_shape.buffer(0.35)) if not river_shape.is_empty else dry.buffer(-0.2)
    for q in found:
        d = np.hypot(X - q["x"], Y - q["y"])
        disc = (d < q["reach"]) & on_land
        if disc.sum() < 6:
            continue
        z = max(sea_z + SHORE * 0.8, float(np.percentile(Z[disc], 42)))
        blend = 1 - _smoothstep(q["reach"] * 0.98, q["reach"] * 1.5, d)
        Z = Z * (1 - blend) + z * blend
        q["z"] = z
    for q in found:
        if "z" not in q:
            continue
        made = (M.ruin(q["kind"], name=q["name"], x=q["x"], y=q["y"], z=q["z"], s=s, nozzle=nozzle) if q["old"] else
                M.town(q["kind"], name=q["name"], walls=q["walls"], land=level_ground, x=q["x"], y=q["y"], z=q["z"], s=s, nozzle=nozzle, port=q["port"],
                       sea=sea if has_sea else None))
        if made["stone"].is_empty():
            continue
        towns.append({**q, **made})

    # 4. names and the rose ------------------------------------------------------------------------------------------------------------
    clock.step(0.32, "Names")
    ground = lambda x, y: _sample(Z, xs, ys, np.asarray(x), np.asarray(y))                                    # noqa: E731
    legs = []
    story = rm.story if p.trail != "none" else None
    if story:
        for line in story["legs"]:
            g = LineString(_chaikin(pts_mm(line), 1)).intersection(outline.buffer(-0.9))
            legs += [q for q in getattr(g, "geoms", [g]) if q.geom_type == "LineString" and q.length > 0.8]
    cord_w = max(two, 1.05 * s)
    town_rings = _union([q["ring"] for q in towns])
    cord = _union([g.buffer(cord_w / 2, quad_segs=4) for g in legs]).difference(town_rings.buffer(-0.35))
    cord = _big(cord, 1.5)
    marks = _marks(rm.story, pts_mm, outline, towns, cord, s) if story else []
    mark_area = _union([shapely.Point(m["x"], m["y"]).buffer(m["r"]) for m in marks])
    floor_cap = T.min_cap(nozzle)
    cap = max(floor_cap, p.name_size_mm or max(floor_cap, 2.75 * s ** 0.6))
    if p.name_size_mm and p.name_size_mm < floor_cap - 1e-6:
        note(f"Nombres a {floor_cap:.1f} mm: con esta boquilla no salen más pequeños.", f"Names at {floor_cap:.1f} mm: this nozzle prints none smaller.")
    slope = np.hypot(*np.gradient(ndi.gaussian_filter(Z, 0.5 / cell), cell))
    edges = _union([g.exterior.buffer(0.02) for g in pieces]).intersection(outline.buffer(-1.0)) if hexes else Polygon()
    canvases = []
    for wet_side in (False, True):
        c = Canvas(W, H)
        area_ok = (sea if wet_side else dry).intersection(outline.buffer(-1.2)).buffer(-0.75)
        c.cost[~c.mask(area_ok)] = math.inf
        if not wet_side:
            local = ndi.map_coordinates(slope, [np.clip((c.Y - ys[0]) / (ys[1] - ys[0]), 0, ny - 1), np.clip((c.X - xs[0]) / cell, 0, nx - 1)], order=1)
            c.cost += 3.2 * _smoothstep(0.10, 0.6, local)
            if not river_shape.is_empty:
                c.add(river_shape.buffer(0.3), 2.2)
        c.add(town_rings.buffer(0.55), math.inf)
        c.add(fog_area.buffer(2.5), math.inf)
        c.add(edges.buffer(0.9), math.inf)
        c.add(_union([cord.buffer(0.8), mark_area.buffer(0.9)]), math.inf)
        canvases.append(c)
    land_c, sea_c = canvases
    items = []
    title = " ".join((p.title or rm.title or name).split())
    if p.names != "none":
        for q in towns:
            if q["name"]:
                items.append({"text": q["name"], "kind": q["kind"] if q["kind"] in KINDS else "village", "x": q["x"], "y": q["y"], "angle": 0.0,
                              "weight": q["size"], "radius": q["radius"]})
        for q in rm.labels:
            x, y = pts_mm(np.array([[q["x"], q["y"]]]))[0]
            if q["text"].lower() != title.lower():
                items.append({"text": q["text"], "kind": q["kind"], "x": float(x), "y": float(y), "angle": q["angle"], "weight": q["weight"] * min(1.0, q["extent_km"] * k / 40.0 + 0.2)})
    most = int(max(6, min(60, outline.area / 1150)))
    wide_names = [i for i in items if i["kind"] in ("ocean", "sea", "painted:water")]
    placed = place_names(wide_names, land_c, sea_c, cap=cap, floor=floor_cap, most=4)
    rose = S.EMPTY
    rose_foot = Polygon()
    if p.compass and has_sea:
        free = np.isfinite(sea_c.cost)
        reach = ndi.distance_transform_edt(np.pad(free, 1))[1:-1, 1:-1] * sea_c.cell
        i, j = np.unravel_index(int(np.argmax(reach)), reach.shape)
        clear = float(reach[i, j])
        if clear >= 7.0:
            size = min(30.0 * s, clear * 1.62)
            cx, cy = float(sea_c.x[j]), float(sea_c.y[i]) - size * 0.06
            rose, rose_foot = M.rose(size, cx, cy, sea_z, nozzle, "N")
            for c in canvases:
                c.add(rose_foot.buffer(1.4), math.inf)
    placed += place_names([i for i in items if i not in wide_names], land_c, sea_c, cap=cap, floor=floor_cap, most=most - len(placed))
    for q in placed:                                                   # the ground under a name is combed, not flattened
        if q["wet"]:
            continue
        near = _inside(q["frame"].buffer(1.3), X, Y)
        weight = np.where(_inside(q["frame"].buffer(0.2), X, Y), 1.0, 0.0)
        weight = ndi.gaussian_filter(weight, 0.45 / cell) * near
        i0, i1 = np.flatnonzero(near.any(1))[[0, -1]] if near.any() else (0, 0)
        j0, j1 = np.flatnonzero(near.any(0))[[0, -1]] if near.any() else (0, 0)
        pad = int(8 / cell)
        win = (slice(max(0, i0 - pad), i1 + pad), slice(max(0, j0 - pad), j1 + pad))
        Z[win] = Z[win] * (1 - weight[win]) + ndi.gaussian_filter(Z[win], 2.6 / cell) * weight[win]
    names_shape = _union([q["shape"] for q in placed]).intersection(outline.buffer(-0.5)) if placed else Polygon()

    # 5. roads, borders, the way travelled -----------------------------------------------------------------------------------------------
    clock.step(0.42, "Roads")
    keep_off = _union([town_rings.buffer(-0.2), mark_area.buffer(0.3), _union([q["frame"] for q in placed]), fog_area.buffer(0.3)])
    road_shape, border_shape = Polygon(), Polygon()
    clear_land = dry.buffer(-0.55).intersection(outline.buffer(-0.5)).difference(keep_off)
    if p.roads and rm.roads:
        lines = []
        for r in rm.roads:
            g = LineString(_chaikin(np.asarray(LineString(pts_mm(r["points"])).simplify(0.35).coords), 3)).intersection(clear_land)
            lines += [(bool(r.get("major")), q) for q in getattr(g, "geoms", [g]) if q.geom_type == "LineString" and q.length > 3.0]
        lines.sort(key=lambda r: (not r[0], -r[1].length))
        budget, used, out, drawn = room * 0.016, 0.0, [], []
        for major, line in lines:
            if used > budget or (not major and used > budget * 0.7):
                break
            if drawn and line.buffer(1.2).intersection(shapely.union_all(drawn[-80:])).length > 0.4 * line.length:
                continue
            drawn.append(line)
            used += line.length
            half = max(1.35 * nozzle, 0.55) * (1.15 if major else 1.0) / 2
            out += [d.buffer(half, cap_style="flat", quad_segs=3) for d in ([line] if major else _dashes(line, 2.2, 1.1))]
        road_shape = _big(_union(out).difference(cord.buffer(0.5)), 0.8)
    if p.borders and rm.borders:
        out = []
        for r in rm.borders:
            g = LineString(_chaikin(pts_mm(r["points"]), 1)).intersection(clear_land)
            out += [d.buffer(max(1.35 * nozzle, 0.55) / 2, cap_style="round", quad_segs=3) for q in getattr(g, "geoms", [g])
                    if q.geom_type == "LineString" and q.length > 3 for d in _dashes(q, 1.1, 1.0)]
        border_shape = _big(_union(out).difference(_union([cord, road_shape, river_shape]).buffer(0.4)), 0.6)
    use_cord, use_pins = p.trail in ("cord", "both"), p.trail in ("pins", "both")

    # 6. woods ---------------------------------------------------------------------------------------------------------------------------
    clock.step(0.50, "Woods")
    ground = lambda x, y: _sample(Z, xs, ys, np.asarray(x), np.asarray(y))                                    # noqa: E731
    woods_solid, woods_shape, tree_n = S.EMPTY, Polygon(), 0
    tree_mm = max(p.tree_mm, 2.6 * nozzle) * s ** 0.7
    if p.forests:
        conifer = sample((rm.ground == P.CONIFER).astype(float))
        anywood = sample(np.isin(rm.ground, (P.WOOD, P.CONIFER, P.JUNGLE)).astype(float))
        dense = ndi.gaussian_filter(anywood, 1.0 / cell)
        # where everything is wood the map shows its thickest woods, so there is still land to see
        here = on_land & inside
        cutoff = max(0.5, float(np.percentile(dense[here], 70))) if here.any() else 0.5
        area = _below(-dense, xs, ys, -min(cutoff, 0.985))
        if area is not None:
            gone = [river_shape.buffer(tree_mm * 0.42), lakes.buffer(tree_mm * 0.5), road_shape.buffer(tree_mm * 0.42), border_shape.buffer(tree_mm * 0.4),
                    town_rings.buffer(tree_mm * 0.55), _union([q["frame"] for q in placed]).buffer(tree_mm * 0.35), fog_area.buffer(tree_mm * 0.2), edges.buffer(tree_mm * 0.55),
                    cord.buffer(tree_mm * 0.45) if story else None, mark_area.buffer(tree_mm * 0.5)]
            area = _big(area.buffer(-0.7).buffer(0.7), 9.0)
            area = area.intersection(dry.buffer(-tree_mm * 0.55)).intersection(outline.buffer(-tree_mm * 0.6)).difference(_union(gone))
            rng = M.rng_for(title, "woods")
            spacing = tree_mm * 0.86
            count = area.area / (spacing * spacing * 0.866)
            if count > 9000:
                spacing *= math.sqrt(count / 9000)
            pts = M.scatter(area, spacing, rng)
            if len(pts):
                radii = tree_mm / 2 * rng.uniform(0.82, 1.18, len(pts))
                kinds = (_sample(conifer, xs, ys, pts[:, 0], pts[:, 1]) > 0.5 * _sample(anywood, xs, ys, pts[:, 0], pts[:, 1])).astype(int)
                # a crown never leans over an edge it was meant to keep off
                woods_solid = M.trees(pts, radii, kinds, ground)
                tree_n = len(pts)
                woods_shape = _union([shapely.union_all(shapely.buffer(shapely.points(pts), radii, quad_segs=2))])

    # 7. solids ------------------------------------------------------------------------------------------------------------------------------
    clock.step(0.60, "Solid ground")
    top = float(Z.max()) + 12.0
    field_ = S.heightfield(Z, xs, ys).simplify(0.02)
    gw, gh = xs[-1] - xs[0], ys[-1] - ys[0]

    def lifted(dz: float) -> Any:
        """The ground moved up or down, a hair wider so its walls never lie on the original's."""
        return field_.translate((-(xs[0] + gw / 2), -(ys[0] + gh / 2), 0)).scale(((gw + 0.2) / gw, (gh + 0.2) / gh, 1.0)).translate(
            (xs[0] + gw / 2, ys[0] + gh / 2, dz))

    def on_ground(shape: Any, up: float, down: float = SINK_IN) -> Any:
        """``shape`` as a strip that follows the ground, from ``down`` under it to ``up`` over it."""
        shape = _unpinch(shape)
        if shape is None or shape.is_empty:
            return S.EMPTY
        return S.subtract(S.intersect(S.prism(shape, foot + 0.4, top), lifted(up)), [lifted(-down)])

    land_in = _unpinch(land.intersection(outline)) or Polygon()
    slab = S.prism(outline, foot, sea_z)
    ground_solid = S.intersect(field_, S.prism(land_in, foot + 0.2, top)) if not land_in.is_empty else S.EMPTY
    body = S.union([slab, ground_solid])
    cuts = []
    for lake, level in lake_parts:
        cuts.append(S.prism(lake.intersection(outline.buffer(1)), level, top))
    river_cut = S.EMPTY
    if not river_shape.is_empty:
        river_cut = S.subtract(S.prism(_unpinch(river_shape), foot + 0.4, top), [lifted(-river_deep)])
        # at the coast the bed runs out level with the sea, not under it
        river_cut = S.intersect(river_cut, S.prism(frame_box.buffer(2), sea_z, top + 1))
        cuts.append(river_cut)
    wave_shape = Polygon()
    if p.sea_lines and has_sea:
        lines = []
        shore = land_in if not land_in.is_empty else None
        if shore is not None:
            for d in (1.0, 2.15, 3.55):
                lines.append(shore.buffer(d + 0.27 * (nozzle / 0.4), quad_segs=8).difference(shore.buffer(d - 0.27 * (nozzle / 0.4), quad_segs=8)))
            off = _union([rose_foot.buffer(0.8), _union([q["frame"] for q in placed if q["wet"]]), fog_area.buffer(1.0), cord.buffer(0.7),
                          _union([q["jetty"].buffer(0.7) for q in towns if q["jetty"] is not None]),
                          mark_area.buffer(0.7)])
            wave_shape = _big(_union(lines).intersection(outline.buffer(-0.9)).difference(off), 1.4)
            if not wave_shape.is_empty:
                cuts.append(S.prism(_unpinch(wave_shape), sea_z - 0.4, sea_z + 1))
    body = S.subtract(body, cuts)

    clock.step(0.68, "Miniatures")
    added: dict[str, list[Any]] = {n: [] for n in ("towns", "roofs", "names", "numbers", "trail", "roads", "borders", "woods")}
    for q in towns:
        added["towns"].append(q["stone"])
        added["roofs"].append(q["roofs"])
        if q["jetty"] is not None:
            jetty = _unpinch(q["jetty"].intersection(outline.buffer(-0.4)))
            if jetty is not None and not jetty.is_empty:
                added["towns"].append(S.prism(jetty, sea_z - 0.4, sea_z + SHORE))
    raised = p.names == "raised"
    engraved = S.EMPTY
    for q in placed:
        shape = q["shape"].intersection(outline.buffer(-0.5))
        if shape.is_empty:
            continue
        if raised:
            added["names"].append(S.prism(_unpinch(shape), sea_z - 0.4, sea_z + 0.8) if q["wet"] else on_ground(shape, 0.75))
        else:
            engraved = S.union([engraved, S.prism(_unpinch(shape), sea_z - 0.6, sea_z + 2) if q["wet"] else on_ground(shape, 2.0, 0.6)])
    if not rose.is_empty():
        added["names"].append(rose)
    added["roads"].append(on_ground(road_shape, 0.28))
    added["borders"].append(on_ground(border_shape, 0.4))
    holes = []
    flags: list[Any] = []
    if story:
        wet_cord = cord.intersection(sea) if has_sea else Polygon()
        lakes_cord = cord.intersection(lakes)
        if use_cord and not cord.is_empty:
            added["trail"].append(on_ground(cord.difference(_union([sea, lakes])), 0.95))
            for g, z in [(wet_cord, sea_z)] + [(lakes_cord.intersection(lake), level) for lake, level in lake_parts]:
                g = _unpinch(g)
                if g is not None and not g.is_empty:
                    added["trail"].append(S.prism(g, z - 0.4, z + SHORE + 0.95))
        side = max(1.9, 4 * nozzle)
        for m in marks:
            z = max(sea_z, float(ground(m["x"], m["y"]))) if land.contains(shapely.Point(m["x"], m["y"])) else sea_z
            disc = shapely.Point(m["x"], m["y"]).buffer(m["r"], quad_segs=12)
            ring_z = float(max(z, (Z[_inside(disc, X, Y) & on_land].max() if (_inside(disc, X, Y) & on_land).any() else z)))
            if use_pins and m["chapter"] is not None:
                a = side / 2 + p.fit_mm
                added["trail"].append(S.prism(disc, z - 1.2, ring_z + 0.8))
                holes.append(S.prism(box(m["x"] - a, m["y"] - a, m["x"] + a, m["y"] + a), max(1.2, ring_z - 4.2), top))
                flags.append(M.flag(str(m["chapter"]), nozzle, p.fit_mm))
            elif use_cord:
                h = 1.25 if m["chapter"] is not None else 1.1
                mark = S.prism(disc, z - 1.2, ring_z + h)
                if m["chapter"] is not None:
                    letters, _c = T.fit(str(m["chapter"]), 1.28 * m["r"], m["r"] * 1.5, floor_cap * 0.75)
                    if not letters.is_empty:
                        added["numbers"].append(S.prism(affinity.translate(letters, m["x"], m["y"]), ring_z + h - 0.3, ring_z + h + 0.6))
                added["trail"].append(mark)
    added["woods"].append(woods_solid)

    fog_solid = S.EMPTY
    if not fog_area.is_empty:
        clock.step(0.74, "Clouds")
        under_fog = np.where(on_land, Z, sea_z)
        shape, bank = M.clouds(fog_area, outline.buffer(-0.02), xs, ys, under_fog, puff=max(3.2, 4.4 * s), lift=1.0)
        shape = _big(shape, 14.0) if not shape.is_empty else shape
        if not shape.is_empty:
            fog_solid = S.intersect(S.heightfield(bank, xs, ys).simplify(0.02), S.prism(_unpinch(shape), sea_z - 0.6, top + 30))
            if not land_in.is_empty:
                fog_solid = S.subtract(fog_solid, [S.intersect(lifted(-0.5), S.prism(land_in.buffer(-0.02), 0, top))])
            fog_area = shape

    # 8. the base --------------------------------------------------------------------------------------------------------------------------------
    clock.step(0.78, "Base")
    subtitle = p.subtitle if p.subtitle is not None else rm.subtitle
    base_solid, title_solid, base_foot = S.EMPTY, S.EMPTY, outline
    plate = None
    if base_style != "none":
        base_solid, title_solid, base_foot = stand.pedestal(outline, base_style, sea_z, title, subtitle, k if p.scale_bar else 0.0, nozzle, floor_cap, PLINTH)
    elif title:
        plate = stand.plate(title, subtitle, k if p.scale_bar else 0.0, nozzle, floor_cap, max(70.0, min(W * 0.95, 160.0)), big=min(11.0, max(5.0, W * 0.05)))

    # 9. parts: every colour owns its own piece of the same solid -----------------------------------------------------------------------------------
    clock.step(0.82, "Parts")
    if not engraved.is_empty():
        body = S.subtract(body, [engraved])
    order = ("numbers", "trail", "names", "roofs", "towns", "roads", "borders", "woods")
    solids: dict[str, Any] = {}
    done: list[Any] = []
    limit = S.prism(outline.buffer(-0.02), 0, top + 40)
    if not fog_solid.is_empty():
        solids["fog"] = fog_solid
        done.append(fog_solid)
    for n in order:
        part = S.intersect(S.union(added[n]), limit)
        if part.is_empty():
            continue
        part = S.subtract(part, done + holes)
        if not part.is_empty():
            solids[n] = part
            done.append(part)
    if holes:
        body = S.subtract(body, holes)
    everything = S.union([body, base_solid, title_solid, *solids.values()])
    parts: dict[str, Any] = {}
    if p.color == "color":
        rest = S.subtract(body, list(solids.values()))
        # the colours of the ground: laid into it, thick enough to hide what is underneath
        water = [S.prism(outline.buffer(0.5), foot - 0.1, sea_z - 0.0 if land_in.is_empty else foot + max(0.8, under - SEA_SKIN))]
        if has_sea:
            water.append(S.prism(_unpinch(sea.intersection(outline.buffer(0.5))) or Polygon(), foot, sea_z + 0.01))
        for lake, level in lake_parts:
            water.append(S.prism(lake.buffer(0.02), level - 0.8, level + 0.01))
        if not river_shape.is_empty:
            stream = S.subtract(S.intersect(S.prism(_unpinch(river_shape.buffer(0.02)), sea_z - 0.2, top), lifted(-river_deep + 0.01)), [lifted(-river_deep - 0.8)])
            water.append(stream)
        w = S.intersect(rest, S.union(water))
        parts["water"] = w
        rest = S.subtract(rest, [w])
        for n, codes in (("snow", (P.SNOW,)), ("rock", (P.ROCK,)), ("sand", (P.SAND,))):
            patch = _patch(sample(np.isin(rm.ground, codes).astype(float)), xs, ys, cell, land_in.buffer(-0.02), 14.0)
            if n == "snow" and patch.area < 14.0:
                patch = _caps(Z, xs, ys, cell, sea_z + SHORE + relief * 0.80, land_in) if p.theme in ("natural", "winter", "antique") and top_m > 1600 else patch
            if patch.is_empty:
                continue
            skin = S.subtract(S.intersect(rest, S.prism(_unpinch(patch), sea_z, top)), [lifted(-SKIN)])
            if not skin.is_empty():
                parts[n] = skin
                rest = S.subtract(rest, [skin])
        parts["land"] = rest
        parts.update(solids)
        if not base_solid.is_empty():
            parts["base"] = base_solid
        if not title_solid.is_empty():
            parts["title"] = title_solid
    else:
        parts["land"] = everything

    # 10. pieces for the bed, and what holds them together ---------------------------------------------------------------------------------------------
    clock.step(0.88, "Pieces")
    extras: dict[str, dict[str, Any]] = {}
    tiles, tile_info, parts, everything = stand.cut(
        parts, everything, base_foot, hexes=pieces if hexes else None, bed=bed, split=p.tiles == "auto", joint=p.joint, fit=p.fit_mm,
        keep_whole=_union([town_rings, rose_foot] + [q["frame"] for q in placed]), roads=road_shape, height=sea_z, expand=p.expand)
    if tile_info["keys"]:
        key = S.prism(M.key_shape(*(v - 2 * p.fit_mm for v in stand.KEY)), 0.0, stand.KEY_DEPTH - 0.3)
        extras["keys"] = {"solid": _grid_of([key] * tile_info["keys"], 15.0, 10.0), "count": tile_info["keys"], "part": "base" if "base" in parts else "land"}
    if flags:
        extras["flags"] = {"solid": _grid_of(flags, 14.0, 21.0), "count": len(flags), "part": "trail"}
    if plate is not None:
        extras["nameplate"] = {"solid": S.union([plate[0], plate[1]]), "count": 1, "part": "base", "parts": {"base": plate[0], "title": plate[1]}}
    if not tiles:
        mark = _underside(title, subtitle, base_foot, floor_cap)
        if not mark.is_empty():
            everything = S.subtract(everything, [mark])
            low = next(n for n in ("base", "water", "land") if n in parts)
            parts[low] = S.subtract(parts[low], [mark])

    clock.step(0.93, "Checks")
    parts = {n: tidy(m) for n, m in parts.items()}
    parts = {n: m for n, m in parts.items() if not m.is_empty()}
    single = tidy(everything)
    weights = {n: m.volume() for n, m in parts.items()}
    for e in extras.values():
        for n in e.get("parts") or {e["part"]: None}:
            weights.setdefault(n, 1.0)
    colors = filaments(p.theme, weights, p.max_colors)
    if p.print_profile:
        colors.update({n: f.color for n, f in p.print_profile.filaments.items() if f.color and n in colors})
    bb = single.bounding_box()
    peak = float(heights.max()) if len(heights) else 0.0
    exag = relief / (top_m / 1000.0 * k) if top_m > 1 else 1.0
    stats = {
        "kind": "world", "title": title, "subtitle": subtitle, "source": rm.source, "shape": rm.shape,
        "scale": nice_scale(1e6 / k), "scale_denominator": round(1e6 / k, 1), "size_mm": [round(bb[3] - bb[0], 1), round(bb[4] - bb[1], 1), round(bb[5] - bb[2], 1)],
        "map_mm": [round(W, 1), round(H, 1)], "ground_m": [round((kx1 - kx0) * 1000), round((ky1 - ky0) * 1000)], "relief_m": [0, round(peak)],
        "relief_mm": round(relief, 1), "exaggeration": round(exag, 1), "grid": [nx, ny],
        "volume_cm3": round(single.volume() / 1000, 2), "surface_mm2": round(single.surface_area(), 1), "triangles": int(sum(m.num_tri() for m in parts.values())),
        "towns": sum(1 for q in towns if not q["old"]), "ruins": sum(1 for q in towns if q["old"]), "names": len(placed), "trees": tree_n, "rivers": river_n,
        "roads_mm": round(road_shape.area / max(0.55, 1.35 * nozzle)), "lakes": len(lake_parts), "compass": not rose.is_empty(),
        "chapters": sorted({m["chapter"] for m in marks if m["chapter"] is not None}), "fog_share": round(fog_area.area / outline.area, 3) if not fog_area.is_empty else 0.0,
        "pieces": len(tiles) or 1, "keys": tile_info["keys"], "flags": len(flags), "colours": len(set(colors[n] for n in parts)),
        "listed": [{"text": q["text"], "kind": q["kind"], "cap_mm": round(q["cap"], 2), "at": [round(q["at"][0], 1), round(q["at"][1], 1)]} for q in placed],
        "timings_s": clock.times,
    }
    dropped = len([1 for i in items if KINDS.get(i["kind"], (1,))[0] > 0]) - len(placed)
    if dropped > 0 and p.names != "none":
        note(f"{len(placed)} nombres en el mapa; {dropped} no caben a este tamaño.", f"{len(placed)} names on the map; {dropped} do not fit at this size.")
    clock.step(0.95, "Done")
    footprints = {"outline": base_foot, "map": outline, "land": land_in, "rivers": river_shape, "roads": road_shape, "names": names_shape, "cord": cord if story else None,
                  "waves": wave_shape, "woods": woods_shape, "borders": border_shape}
    return WorldResult(p, parts, single, {n: colors.get(n, "#CCCCCC") for n in set(parts) | set(weights)}, tiles, extras, stats, notes, footprints, Z, xs, ys)




def _marks(story: dict[str, Any], pts_mm: Any, outline: Any, towns: list[dict[str, Any]], cord: Any, s: float) -> list[dict[str, Any]]:
    """Where each chapter of the journey is marked: at the spot, or beside the town it happens in, off the road that leaves it."""
    out: list[dict[str, Any]] = []
    seen: set[int] = set()
    inner = outline.buffer(-0.6)
    for e in story["events"]:
        x, y = (float(v) for v in pts_mm(np.array([[e["x"], e["y"]]]))[0])
        if not inner.contains(shapely.Point(x, y)):
            continue
        first = e["chapter"] is not None and e["chapter"] not in seen
        r = 2.9 * s ** 0.5 if first else 1.25 * s
        home = next((q for q in towns if math.hypot(x - q["x"], y - q["y"]) < q["radius"]), None)
        spots = [(x, y)]
        if home:
            d = home["radius"] + r + 0.5
            spots = [(home["x"] + d * math.cos(a), home["y"] + d * math.sin(a)) for a in np.arange(0, 2 * math.pi, math.pi / 8)]
        best = None
        for sx, sy in spots:
            disc = shapely.Point(sx, sy).buffer(r)
            if not inner.contains(disc) or any(math.hypot(sx - o["x"], sy - o["y"]) < r + o["r"] + 0.3 for o in out):
                continue
            if home and any(q is not home and math.hypot(sx - q["x"], sy - q["y"]) < q["radius"] + r for q in towns):
                continue
            score = disc.intersection(cord).area + 0.02 * abs(sx - home["x"]) + 0.02 * (home["y"] - sy) if home else 0.0
            if best is None or score < best[0]:
                best = (score, sx, sy)
        if best is None:
            continue
        if first:
            seen.add(e["chapter"])
        out.append({"x": best[1], "y": best[2], "r": r, "chapter": e["chapter"] if first else None, "title": e["title"]})
    return out


def _patch(field_: np.ndarray, xs: np.ndarray, ys: np.ndarray, cell: float, land: Any, least: float) -> Any:
    area = _below(-ndi.gaussian_filter(field_, 0.7 / cell), xs, ys, -0.5)
    if area is None:
        return Polygon()
    return _big(area.buffer(-0.5).buffer(0.5).intersection(land), least, 3.0).simplify(0.03)


def _caps(Z: np.ndarray, xs: np.ndarray, ys: np.ndarray, cell: float, line: float, land: Any) -> Any:
    area = _below(-ndi.gaussian_filter(Z, 0.3 / cell), xs, ys, -line)
    return _big(area.buffer(-0.3).buffer(0.3).intersection(land), 2.0, 1.0).simplify(0.03) if area is not None else Polygon()


def _grid_of(solids: list[Any], dx: float, dy: float) -> Any:
    n = max(1, math.ceil(math.sqrt(len(solids) * dy / dx)))
    return S.union([m.translate(((i % n) * dx, (i // n) * dy, 0)) for i, m in enumerate(solids)])


def _underside(title: str, subtitle: str, foot: Any, floor: float) -> Any:
    inner = foot.buffer(-6)
    if inner.is_empty or not title:
        return S.EMPTY
    c = inner.representative_point() if not inner.contains(foot.centroid) else foot.centroid
    room = min(c.distance(inner.exterior if hasattr(inner, "exterior") else inner.boundary) * 1.7, 120.0)
    letters, cap = T.fit(title, 6.0, room, floor)
    if letters.is_empty:
        return S.EMPTY
    return S.prism(affinity.translate(affinity.scale(letters, -1, 1, origin=(0, 0)), c.x, c.y), -1.0, 0.45)
