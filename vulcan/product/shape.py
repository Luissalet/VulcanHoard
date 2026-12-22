"""What the photos need to know about a piece: how it stands, its outline, where something can be put in it, which corner of it
deserves a close-up and how several pieces go together. numpy, scipy and trimesh; no Blender."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

CELL = 220          # cells of a height map along the longest side
POSES = {"file": (), "front": (("x", 90),), "back": (("x", -90),), "left": (("y", 90),), "right": (("y", -90),), "over": (("x", 180),)}


@dataclass
class Part:
    """One file of a product. ``v`` is where it is shown, ``bed`` where the same points were in the file; both in millimetres."""
    path: str
    name: str
    v: np.ndarray
    f: np.ndarray
    bed: np.ndarray
    turn: np.ndarray                                    # file -> shown, 3x3
    at: tuple[float, float, float] = (0.0, 0.0, 0.0)    # its place in the whole
    facts: dict[str, Any] = field(default_factory=dict)

    @property
    def size(self) -> np.ndarray:
        return self.v.max(axis=0) - self.v.min(axis=0)


def turn_of(pose: str = "file", spin: float = 0.0) -> np.ndarray:
    """The rotation of a named pose, then ``spin`` degrees around the vertical."""
    out = np.eye(3)
    for axis, degrees in (*POSES.get(pose, ()), ("z", spin)):
        a = math.radians(degrees)
        c, s = math.cos(a), math.sin(a)
        out = {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]), "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis] @ out
    return np.where(np.abs(out) < 1e-12, 0.0, out)


def rest(v: np.ndarray) -> np.ndarray:
    """Centred over the origin, its lowest point on the table."""
    low, high = v.min(axis=0), v.max(axis=0)
    return v - np.array([(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]])


def load(path: Path, pose: str = "file", spin: float = 0.0, max_faces: int = 900_000) -> Part:
    from ..geometry import _load
    from ..thumbnail import thumb_mesh

    mesh = _load(Path(path))
    v, f = thumb_mesh(np.asarray(mesh.vertices, dtype=np.float64), np.asarray(mesh.faces, dtype=np.int64), max_faces)
    used = np.unique(f)                                 # points no triangle uses would count in every measure
    if len(used) != len(v):
        back = np.zeros(len(v), dtype=np.int64)
        back[used] = np.arange(len(used))
        v, f = v[used], back[f]
    bed, turn = rest(v), turn_of(pose, spin)
    return Part(str(path), Path(path).stem, rest(bed @ turn.T), f, bed, turn)


def outline(v: np.ndarray, count: int = 180) -> np.ndarray:
    """The outermost points in ``count`` directions spread over the sphere: enough to frame a photo."""
    i = np.arange(count) + 0.5
    phi, theta = np.arccos(1 - 2 * i / count), math.pi * (1 + 5 ** 0.5) * i
    ways = np.stack([np.cos(theta) * np.sin(phi), np.sin(theta) * np.sin(phi), np.cos(phi)], axis=1)
    return v[np.unique(np.argmax(v @ ways.T, axis=0))]


def is_round(v: np.ndarray) -> bool:
    """Whether walking around the piece shows the same all the time."""
    low, high = v.min(axis=0), v.max(axis=0)
    x, y = (v[:, :2] - (low[:2] + high[:2]) / 2).T
    turn, r = ((np.arctan2(y, x) / (2 * math.pi) + 0.5) * 24).astype(int) % 24, np.hypot(x, y)
    slices = np.minimum(((v[:, 2] - low[2]) / max(high[2] - low[2], 1e-9) * 4).astype(int), 3)
    for k in range(4):
        reach = np.zeros(24)
        np.maximum.at(reach, turn[slices == k], r[slices == k])
        if (reach > 0).all() and reach.min() < 0.86 * reach.max():
            return False
    return True


def triangles(v: np.ndarray, f: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Normals, areas and centres of the triangles."""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    n = np.cross(b - a, c - a)
    size = np.linalg.norm(n, axis=1)
    return n / np.maximum(size, 1e-12)[:, None], size / 2, (a + b + c) / 3


def sample(v: np.ndarray, f: np.ndarray, count: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Points spread evenly over the surface, with the triangle each one is on."""
    rng = np.random.default_rng(seed)
    _, area, _ = triangles(v, f)
    total = np.cumsum(area)
    face = np.minimum(np.searchsorted(total, rng.random(count) * total[-1]), len(f) - 1)
    r1, r2 = np.sqrt(rng.random(count)), rng.random(count)
    a, b, c = v[f[face, 0]], v[f[face, 1]], v[f[face, 2]]
    return (1 - r1)[:, None] * a + (r1 * (1 - r2))[:, None] * b + (r1 * r2)[:, None] * c, face


@dataclass
class Heights:
    """The piece seen from above (or from below): the height of the first surface in each cell; NaN where there is nothing."""
    z: np.ndarray
    step: float
    x0: float
    y0: float

    def place(self, i: float, j: float) -> tuple[float, float]:
        return self.x0 + (i + 0.5) * self.step, self.y0 + (j + 0.5) * self.step


def _cover(v: np.ndarray, f: np.ndarray, step: float, most: int = 3_000_000) -> np.ndarray:
    """Points that leave no cell of ``step`` empty under any triangle, spread evenly and as many as its shadow needs."""
    n, area, _ = triangles(v, f)
    shadow = area * np.abs(n[:, 2]) / step ** 2 * 7
    shadow *= min(1.0, most / max(shadow.sum(), 1.0))
    count = np.ceil(shadow).astype(int)
    face = np.repeat(np.arange(len(f)), count)
    k = np.arange(len(face)) - np.repeat(np.cumsum(count) - count, count)
    r, s = (k * 0.7548776662466927 + face * 0.381966) % 1.0, (k * 0.5698402909980532 + face * 0.618034) % 1.0
    over = r + s > 1
    r, s = np.where(over, 1 - r, r), np.where(over, 1 - s, s)
    a, b, c = v[f[face, 0]], v[f[face, 1]], v[f[face, 2]]
    return a + r[:, None] * (b - a) + s[:, None] * (c - a)


def heights(v: np.ndarray, f: np.ndarray, below: bool = False, step: float | None = None) -> Heights:
    from scipy import ndimage

    low, high = v.min(axis=0), v.max(axis=0)
    step = step or max(high[0] - low[0], high[1] - low[1], 1e-6) / CELL
    shape = (int((high[0] - low[0]) / step) + 1, int((high[1] - low[1]) / step) + 1)
    p = np.concatenate([_cover(v, f, step), v])
    i = np.clip(((p[:, 0] - low[0]) / step).astype(int), 0, shape[0] - 1)
    j = np.clip(((p[:, 1] - low[1]) / step).astype(int), 0, shape[1] - 1)
    z = np.full(shape, np.inf if below else -np.inf)
    (np.minimum if below else np.maximum).at(z, (i, j), p[:, 2])
    empty = ~np.isfinite(z)
    if empty.any() and not empty.all():                 # single cells nobody hit take their neighbour
        gaps = empty & ndimage.binary_closing(~empty, iterations=1)
        where = ndimage.distance_transform_edt(empty, return_distances=False, return_indices=True)
        z = np.where(gaps, z[tuple(where)], z)
    return Heights(np.where(np.isfinite(z), z, np.nan), step, float(low[0]), float(low[1]))


def pockets(part: Part, depth: float = 9.0, width: float = 7.0) -> list[dict[str, float]]:
    """The hollows open upwards: ``{x, y, r, floor, top}``, where a circle of radius ``r`` fits, the widest first."""
    from scipy import ndimage

    map_ = heights(part.v, part.f)
    z = np.nan_to_num(map_.z, nan=-1.0)
    padded = np.pad(z, 1, constant_values=-1.0)
    found: list[dict[str, Any]] = []
    top = float(z.max())
    for level in np.linspace(top * 0.03, top * 0.995, 36):      # filling it with water: a hollow holds until it spills or joins another
        labels, _ = ndimage.label(padded < level)
        outside, sizes = labels[0, 0], np.bincount(labels.ravel())
        for k in np.flatnonzero(sizes >= 0.6 * (width / map_.step) ** 2):
            if k in (0, outside):
                continue
            area = labels == k
            if (padded[area] < 0).mean() > 0.5:                 # a hole right through
                continue
            known = [p for p in found if area[p["cell"]]]
            if len(known) > 1:
                continue
            inside = ndimage.distance_transform_edt(area)
            r = float(inside.max() * map_.step)
            if not known:
                cell = tuple(int(c) for c in np.unravel_index(int(inside.argmax()), inside.shape))
                known = [{"cell": cell, "floor": float(np.median(padded[area])), "r": r}]
                found.append(known[0])
            best = np.argwhere(inside >= inside.max() * 0.985).mean(axis=0) - 1
            spread = np.argwhere(area)
            known[0].update(r=min(r, known[0]["r"] * 1.6) if r < known[0]["r"] * 2.5 else known[0]["r"], top=float(level), at=map_.place(*best), w=float(np.ptp(spread[:, 0]) * map_.step),
                            d=float(np.ptp(spread[:, 1]) * map_.step))
    good = [p for p in found if p["r"] * 2 >= width and p["top"] - p["floor"] >= depth]
    return sorted(({"x": round(float(p["at"][0]), 2), "y": round(float(p["at"][1]), 2), "r": round(p["r"], 2), "floor": round(p["floor"], 2), "top": round(p["top"], 2), "w": round(p["w"], 1), "d": round(p["d"], 1)} for p in good),
                  key=lambda p: -p["r"])


def screw_holes(part: Part) -> list[dict[str, float]]:
    """The holes right through a piece that hangs on a wall behind it, seen from the front: ``{x, y, z, r}``."""
    from scipy import ndimage

    front = np.stack([part.v[:, 0], part.v[:, 2], -part.v[:, 1]], axis=1)       # what looked to -Y now looks up
    map_ = heights(front, part.f, step=max(0.25, float(max(np.ptp(front[:, 0]), np.ptp(front[:, 1]))) / 400))
    empty = np.pad(~np.isfinite(map_.z), 1, constant_values=True)
    labels, count = ndimage.label(empty)
    found = []
    for k in range(1, count + 1):
        if k == labels[0, 0]:
            continue
        area = labels == k
        r = math.sqrt(area.sum() / math.pi) * map_.step
        if not 1.3 <= r <= 4.5:
            continue
        rim = ndimage.binary_dilation(area, iterations=2) & ~area
        i, j = np.argwhere(area).mean(axis=0) - 1
        x, z = map_.place(i, j)
        depth = float(np.nanmedian(np.pad(map_.z, 1, constant_values=np.nan)[rim]))
        found.append({"x": round(float(x), 2), "y": round(-depth, 2), "z": round(float(z), 2), "r": round(r, 2)})
    return found[:6]


def plateau(part: Part) -> dict[str, float] | None:
    """The widest flat place on top, for something that stands on the piece: ``{x, y, z, r}``."""
    from scipy import ndimage

    map_ = heights(part.v, part.f)
    z = np.nan_to_num(map_.z, nan=-99.0)
    top = float(np.nanmax(map_.z))
    solid = ndimage.binary_closing(z > top - 1.0, iterations=max(1, int(6 / map_.step)))
    if not solid.any():
        return None
    inside = ndimage.distance_transform_edt(np.pad(solid, 1))[1:-1, 1:-1]
    x, y = map_.place(*np.argwhere(inside >= inside.max() * 0.985).mean(axis=0))
    return {"x": round(float(x), 2), "y": round(float(y), 2), "z": round(top, 2), "r": round(float(inside.max() * map_.step), 2)}


def backrest(part: Part) -> dict[str, Any] | None:
    """Where a telephone leans: a plane that looks to the front and up, and the point where its lower edge stops."""
    n, area, center = triangles(part.v, part.f)
    slope = np.degrees(np.arcsin(np.clip(n[:, 2], -1, 1)))
    best = None
    for side in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        faces = (n[:, 0] * side[0] + n[:, 1] * side[1] > 0.55) & (slope > 8) & (slope < 50)
        if not faces.any():
            continue
        key = np.round(np.column_stack([n[faces] * 12, (n[faces] * center[faces]).sum(axis=1, keepdims=True) / 2.0])).astype(int)
        planes, where = np.unique(key, axis=0, return_inverse=True)
        sums = np.bincount(where.ravel(), weights=area[faces])
        k = int(sums.argmax())
        if best is None or sums[k] > best[0]:
            chosen = np.flatnonzero(faces)[where.ravel() == k]
            best = (float(sums[k]), chosen, side)
    if best is None or best[0] < 250:
        return None
    chosen = best[1]
    normal = (n[chosen] * area[chosen][:, None]).sum(axis=0)
    normal /= np.linalg.norm(normal)
    offset = float(np.median((part.v[part.f[chosen]].reshape(-1, 3) * normal).sum(axis=1)))
    across = np.array([-best[2][1], best[2][0], 0.0], dtype=float)
    up = np.cross(normal, across)
    up = up if up[2] > 0 else -up
    middle = (center[chosen] * area[chosen][:, None]).sum(axis=0) / area[chosen].sum()
    points, _ = sample(part.v, part.f, 200_000)
    lift, along, side_ = points @ normal - offset, (points - middle) @ up, (points - middle) @ across
    ledge = (lift > 0.8) & (lift < 7.5) & (along < 0) & (np.abs(side_) < 20)     # what the telephone would touch on its way down
    if not ledge.any():
        return None
    stop = float(along[ledge].max())
    wide = part.v @ across
    foot = middle + up * stop + across * float((wide.max() + wide.min()) / 2 - middle @ across)     # centred on the piece
    foot = foot + normal * (offset - foot @ normal)
    return {"foot": [round(float(x), 2) for x in foot], "up": [round(float(x), 4) for x in up], "normal": [round(float(x), 4) for x in normal]}


def bore(part: Part) -> dict[str, float] | None:
    """The channel that crosses a piece from front to back, open or closed, where a cable goes: ``{x, z, r}``."""
    from scipy import ndimage

    front = np.stack([part.v[:, 0], part.v[:, 2], -part.v[:, 1]], axis=1)
    map_ = heights(front, part.f)
    solid = np.isfinite(map_.z)
    # what is empty and has material on both sides and below it
    left, right, below = np.maximum.accumulate(solid, 0), np.maximum.accumulate(solid[::-1], 0)[::-1], np.maximum.accumulate(solid, 1)
    inside = ~solid & left & right & below
    if not inside.any():
        return None
    room = ndimage.distance_transform_edt(np.pad(~solid, 1, constant_values=True))[1:-1, 1:-1] * inside
    i, j = np.unravel_index(int(room.argmax()), room.shape)
    r = float(room[i, j] * map_.step)
    x, z = map_.place(i, j)
    return {"x": round(float(x), 2), "z": round(float(z), 2), "r": round(r, 2)} if r > 1.2 else None


def standing(part: Part) -> float:
    """The flat surface a piece stands on as it is shown."""
    n, area, center = triangles(part.v, part.f)
    return float(area[(n[:, 2] < -0.98) & (center[:, 2] < 0.6)].sum())


def saddle(part: Part) -> dict[str, float]:
    """The top of the piece, for what hangs from it: the highest ridge, its middle and the way it runs."""
    top = part.v[:, 2].max()
    crown = part.v[part.v[:, 2] > top - 3.0]
    spread = crown[:, :2].max(axis=0) - crown[:, :2].min(axis=0)
    x, y = (crown[:, :2].max(axis=0) + crown[:, :2].min(axis=0)) / 2
    return {"x": round(float(x), 2), "y": round(float(y), 2), "z": round(float(top), 2), "along": "x" if spread[0] > spread[1] else "y"}


def tip(part: Part) -> dict[str, float]:
    """Where keys would hang from a hook fixed to a wall behind it (+Y): the lowest seat of the arm in front."""
    map_ = heights(part.v, part.f)
    xs = map_.z.shape[0] // 2
    band = map_.z[max(0, xs - 2):xs + 3]
    line = np.nanmax(band, axis=0) if np.isfinite(band).any() else np.full(map_.z.shape[1], np.nan)
    ys = np.arange(len(line)) * map_.step + map_.y0
    good = np.isfinite(line) & (ys < part.v[:, 1].max() - 8) & (ys > part.v[:, 1].min() + 2)
    if not good.any():
        return {"x": 0.0, "y": float(part.v[:, 1].min() / 2), "z": float(part.v[:, 2].max() / 2)}
    k = int(np.flatnonzero(good)[np.argmin(line[good])])
    return {"x": round(float((part.v[:, 0].max() + part.v[:, 0].min()) / 2), 2), "y": round(float(ys[k]), 2), "z": round(float(line[k]), 2)}


def closeups(v: np.ndarray, f: np.ndarray, count: int = 2, front: float = 0.0) -> list[dict[str, Any]]:
    """The places with most going on that a camera at the front sees: ``{at, normal, width, az}``."""
    from scipy.spatial import cKDTree

    size = v.max(axis=0) - v.min(axis=0)
    wide = float(np.clip(np.linalg.norm(size) * 0.3, 14, 70))
    points, face = sample(v, f, 9_000, 3)
    n, _, _ = triangles(v, f)
    normal = n[face]
    a = math.radians(front)
    eye = np.array([math.sin(a), -math.cos(a), 0.42])
    eye /= np.linalg.norm(eye)
    facing = normal @ eye
    seen = facing > 0.25
    points, normal, facing = points[seen], normal[seen], facing[seen]
    if len(points) < 50:
        return []
    order = np.argsort(-(points @ eye))                 # nothing hidden behind something nearer
    right = np.cross([0, 0, 1.0], eye)
    right /= np.linalg.norm(right)
    up = np.cross(eye, right)
    cell = np.round(np.column_stack([points @ right, points @ up]) / (wide * 0.06)).astype(int)
    depth: dict[tuple[int, int], float] = {}
    clear = np.zeros(len(points), dtype=bool)
    for k in order:
        key = (int(cell[k, 0]), int(cell[k, 1]))
        d = float(points[k] @ eye)
        clear[k] = d > depth.setdefault(key, d) - wide * 0.12
    points, normal = points[clear], normal[clear]
    tree = cKDTree(points)
    centers = points[np.random.default_rng(1).choice(len(points), min(260, len(points)), replace=False)]
    score, mean = np.zeros(len(centers)), np.zeros((len(centers), 3))
    for k, near in enumerate(tree.query_ball_point(centers, wide * 0.36)):
        if len(near) < 12:
            continue
        m = normal[near].mean(axis=0)
        mean[k] = m / max(np.linalg.norm(m), 1e-9)
        fine = normal[tree.query_ball_point(centers[k], wide * 0.13)]
        full = min(1.0, len(near) / (len(points) * (wide * 0.36) ** 2 * math.pi / max(np.prod(np.ptp(np.column_stack([points @ right, points @ up]), axis=0)), 1)))
        height = (centers[k][2] - v[:, 2].min()) / max(size[2], 1e-6)
        toward = max(0.0, float(mean[k] @ eye))
        score[k] = ((1 - np.linalg.norm(m)) + 0.8 * (1 - np.linalg.norm(fine.mean(axis=0)))) * (0.3 + 0.7 * full) * (0.35 + 0.65 * min(1.0, height * 1.8)) * (0.25 + 0.75 * toward)
    found: list[dict[str, Any]] = []
    for k in np.argsort(-score):
        if len(found) >= count or score[k] <= 0:
            break
        if all(np.linalg.norm(centers[k] - np.array(o["at"])) > wide * 0.9 for o in found):
            found.append({"at": [round(float(x), 2) for x in centers[k]], "normal": [round(float(x), 3) for x in mean[k]], "width": round(wide, 1), "az": front})
    return found


# ---------------------------------------------------------------- several pieces together

def on_top(lower: Part, upper: Part) -> float:
    """How high ``upper`` stays when it is lowered straight onto ``lower``, both centred."""
    step = max(*lower.size[:2], *upper.size[:2]) / CELL
    a, b = heights(lower.v, lower.f, step=step), heights(upper.v, upper.f, below=True, step=step)
    di, dj = round((b.x0 - a.x0) / step), round((b.y0 - a.y0) / step)
    best = 0.0
    i0, i1 = max(0, di), min(a.z.shape[0], di + b.z.shape[0])
    j0, j1 = max(0, dj), min(a.z.shape[1], dj + b.z.shape[1])
    if i1 > i0 and j1 > j0:
        gap = a.z[i0:i1, j0:j1] - b.z[i0 - di:i1 - di, j0 - dj:j1 - dj]
        if np.isfinite(gap).any():
            best = float(np.nanquantile(gap, 0.998))
    return max(0.0, best)


def row(sizes: list[np.ndarray], gap: float = 0.16) -> list[tuple[float, float]]:
    """Places side by side, the tallest behind, in one row or in two."""
    order = sorted(range(len(sizes)), key=lambda i: -float(sizes[i][2]))
    behind = order if len(order) <= 3 else order[: math.ceil(len(order) / 2)]
    places: dict[int, tuple[float, float]] = {}
    back = max(float(sizes[i][1]) for i in behind)
    for line, y in ((behind, 0.0), ([i for i in order if i not in behind], None)):
        if not line:
            continue
        air = gap * max(float(sizes[i][0]) for i in line) + 4
        total, x = sum(float(sizes[i][0]) for i in line) + air * (len(line) - 1), 0.0
        deep = max(float(sizes[i][1]) for i in line)
        for i in line:
            places[i] = (x + float(sizes[i][0]) / 2 - total / 2, 0.0 if y is not None else -(back / 2 + deep / 2 + 8))
            x += float(sizes[i][0]) + air
    return [places[i] for i in range(len(sizes))]


def tidy(sizes: list[tuple[float, float]], air: float = 10.0) -> list[tuple[float, float]]:
    """Places on a table seen from above, in rows of a similar width."""
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i][1])
    area = sum((w + air) * (d + air) for w, d in sizes)
    limit = max(math.sqrt(area * 2.7), max(w for w, _ in sizes) + air)
    rows: list[list[int]] = [[]]
    used = 0.0
    for i in order:
        if rows[-1] and used + sizes[i][0] > limit:
            rows.append([])
            used = 0.0
        rows[-1].append(i)
        used += sizes[i][0] + air
    places, y = {}, 0.0
    for line in rows:
        deep, total, x = max(sizes[i][1] for i in line), sum(sizes[i][0] for i in line) + air * (len(line) - 1), 0.0
        for i in line:
            places[i] = (x + sizes[i][0] / 2 - total / 2, y - deep / 2)
            x += sizes[i][0] + air
        y -= deep + air
    middle = (y + air) / 2
    return [(places[i][0], places[i][1] - middle) for i in range(len(sizes))]
