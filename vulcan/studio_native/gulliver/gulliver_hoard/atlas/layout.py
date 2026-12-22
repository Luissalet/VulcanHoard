"""Where the names go. Every name looks for the calmest ground near what it names: level, clear of rivers, roads and other names,
wholly on land or wholly at sea, never across a coast."""

from __future__ import annotations

import math
from typing import Any, Optional

import numpy as np
import shapely
from shapely import affinity

from . import text as T

SEA = {"ocean", "sea", "bay", "strait"}
# kind -> (how much it matters, size against the smallest legible letter, how far it may wander in mm). A town is on the map to be named:
# it chooses before a delta or a pass does.
KINDS = {
    "ocean": (5.0, 1.75, 90), "sea": (4.6, 1.55, 70), "bay": (3.2, 1.15, 24), "strait": (3.0, 1.1, 22), "continent": (0.0, 1.5, 40),
    "range": (4.0, 1.25, 36), "realm": (3.4, 1.3, 26), "forest": (2.9, 1.1, 16), "desert": (3.0, 1.15, 18), "isle": (2.2, 1.0, 12),
    "lake": (1.7, 1.0, 12), "marsh": (2.0, 1.0, 12), "plain": (1.8, 1.05, 16), "valley": (1.6, 1.0, 12), "cape": (1.3, 1.0, 10), "peak": (1.5, 1.0, 9),
    "volcano": (1.9, 1.0, 9), "painted:water": (4.8, 1.4, 16), "painted:range": (4.5, 1.25, 26), "painted:region": (4.5, 1.3, 26),
    "painted:settlement": (4.0, 1.0, 4), "painted:note": (3.0, 1.0, 4), "capital": (5.2, 1.12, 0), "city": (4.7, 1.0, 0), "town": (3.3, 1.0, 0),
    "village": (0.9, 1.0, 0),
}


class Canvas:
    """A grid of how good each spot is for letters: 0 free, higher worse, ``inf`` never."""

    def __init__(self, width: float, height: float, cell: float = 0.5):
        self.cell = cell
        self.nx, self.ny = int(width / cell) + 2, int(height / cell) + 2
        self.x = (np.arange(self.nx) + 0.5) * cell
        self.y = (np.arange(self.ny) + 0.5) * cell
        self.X, self.Y = np.meshgrid(self.x, self.y)
        self.cost = np.zeros((self.ny, self.nx))

    def mask(self, geom: Any) -> np.ndarray:
        out = np.zeros(self.cost.shape, dtype=bool)
        if geom is None or geom.is_empty:
            return out
        minx, miny, maxx, maxy = geom.bounds
        j0, j1 = np.searchsorted(self.x, [minx, maxx])
        i0, i1 = np.searchsorted(self.y, [miny, maxy])
        if j1 > j0 and i1 > i0:
            shapely.prepare(geom)
            out[i0:i1, j0:j1] = shapely.contains_xy(geom, self.X[i0:i1, j0:j1], self.Y[i0:i1, j0:j1])
        return out

    def add(self, geom: Any, cost: float) -> None:
        m = self.mask(geom)
        if cost == math.inf:
            self.cost[m] = math.inf
        else:
            self.cost[m] += cost

    def score(self, x: float, y: float, w: float, h: float, angle: float) -> float:
        nx, ny = max(2, int(w / 0.8) + 1), max(2, int(h / 0.8) + 1)
        u, v = np.meshgrid(np.linspace(-w / 2, w / 2, nx), np.linspace(-h / 2, h / 2, ny))
        c, s = math.cos(angle), math.sin(angle)
        j = ((x + u * c - v * s) / self.cell).astype(int)
        i = ((y + u * s + v * c) / self.cell).astype(int)
        if j.min() < 0 or i.min() < 0 or j.max() >= self.nx or i.max() >= self.ny:
            return math.inf
        return float(self.cost[i, j].mean())


def tidy(angle: float, limit: float = 0.62) -> float:
    """A reading angle: never upside down, never steep."""
    a = (angle + math.pi / 2) % math.pi - math.pi / 2
    return max(-limit, min(limit, a))


def place_names(items: list[dict[str, Any]], land: Canvas, sea: Canvas, *, cap: float, floor: float, most: int) -> list[dict[str, Any]]:
    """``items``: {text, kind, x, y, angle, weight, radius} in mm. Returns the ones that found a place, with shape and position."""
    todo = sorted(items, key=lambda d: -(KINDS.get(d["kind"], (1.0, 1.0, 8))[0] + min(1.0, d.get("weight", 0.5))))
    done: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in todo:
        if len(done) >= most:
            break
        rank, scale, roam = KINDS.get(item["kind"], (1.0, 1.0, 8))
        if rank <= 0 or not item["text"] or item["text"].lower() in seen:
            continue
        at_sea = item["kind"] in SEA or item["kind"] == "painted:water"
        best: Optional[tuple[float, float, float, float, Any, float, bool]] = None
        for size in (scale, max(1.0, scale * 0.82), 1.0):
            this = max(floor, cap * size)
            shape = T.shape(item["text"], round(this, 2))
            if shape.is_empty:
                break
            w = shape.bounds[2] - shape.bounds[0]
            h = this * 1.12
            r = item.get("radius")
            if r is not None:                                    # a settlement: beside it, the nearest side that is free
                spots = []
                for d in (r + 0.9, r + 2.0, r + 3.6):
                    spots += [(item["x"] + d + w / 2, item["y"], 0.0), (item["x"] - d - w / 2, item["y"], 0.12), (item["x"], item["y"] + d + h / 2, 0.08),
                              (item["x"], item["y"] - d - h / 2, 0.10), (item["x"] + d * 0.7 + w / 2, item["y"] + d * 0.7 + h / 3, 0.05),
                              (item["x"] + d * 0.7 + w / 2, item["y"] - d * 0.7 - h / 3, 0.05), (item["x"] - d * 0.7 - w / 2, item["y"] + d * 0.7 + h / 3, 0.15),
                              (item["x"] - d * 0.7 - w / 2, item["y"] - d * 0.7 - h / 3, 0.15)]
                angles: tuple[float, ...] = (0.0,)
            else:
                step = max(1.6, roam / 9)
                rings = [(rr, a) for rr in np.arange(0, roam + 0.1, step) for a in (np.arange(0, 2 * math.pi, step / rr) if rr else (0.0,))]
                spots = [(item["x"] + rr * math.cos(a), item["y"] + rr * math.sin(a), 0.55 * rr / max(roam, 1)) for rr, a in rings]
                a0 = tidy(item.get("angle", 0.0))
                angles = (a0,) if item["kind"].startswith("painted") else tuple({round(a0, 2), round(a0 / 2, 2), 0.0})
            for x, y, off in spots:
                for angle in angles:
                    for canvas, wet in ((sea, True),) if at_sea else ((land, False), (sea, True)) if r is not None else ((land, False),):
                        c = canvas.score(x, y, w + 1.1, h + 1.0, angle)
                        if c == math.inf:
                            continue
                        total = c + off + (0.10 if wet and r is not None else 0.0) + (0.05 if angle and at_sea else 0.0)
                        if best is None or total < best[0]:
                            best = (total, x, y, angle, shape, this, wet)
            if best is not None and best[0] < 1.0:
                break
            best = None
        if best is None:
            continue
        _c, x, y, angle, shape, size_, wet = best
        geom = affinity.translate(affinity.rotate(shape, math.degrees(angle), origin=(0, 0)), x, y)
        w = shape.bounds[2] - shape.bounds[0]
        frame = affinity.translate(affinity.rotate(shapely.box(-w / 2 - 0.6, -size_ * 0.62 - 0.5, w / 2 + 0.6, size_ * 0.62 + 0.5), math.degrees(angle), origin=(0, 0)), x, y)
        land.add(frame.buffer(1.5), math.inf)
        sea.add(frame.buffer(1.5), math.inf)
        seen.add(item["text"].lower())
        done.append({**item, "shape": geom, "frame": frame, "wet": wet, "cap": size_, "at": (x, y), "turn": angle})
    return done
