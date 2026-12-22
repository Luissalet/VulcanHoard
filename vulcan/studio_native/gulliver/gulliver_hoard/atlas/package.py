"""The map file another app hands over: heights, water and cover as grids, and everything with a name or a line as vectors in
kilometres from the north-west corner. ``load`` checks it and turns it into arrays with rows from the south, like the rest of
the mesh code."""

from __future__ import annotations

import base64
import binascii
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ..errors import GulliverError

FORMAT = "hoard-relief-map"
MAX_BYTES = 40_000_000
MAX_SIDE = 2400
OPEN, WOOD, CONIFER, JUNGLE, MARSH, SAND, ROCK, SNOW, FIELD = range(9)


@dataclass
class ReliefMap:
    title: str
    subtitle: str
    lang: str
    source: dict[str, str]
    width_km: float
    height_km: float
    elevation: np.ndarray                    # metres; row 0 is the south edge
    water: np.ndarray                        # 0 land, 1 sea, 2 lake
    ground: np.ndarray                       # what covers the land (OPEN…FIELD)
    shape: str = "rect"
    rings: list[np.ndarray] = field(default_factory=list)     # km, y up from the south edge
    seed: Optional[tuple[float, float]] = None
    margin_km: float = 0.0
    coarse_km: float = 0.0                   # size of the cells the map was first drawn on
    rivers: list[dict[str, Any]] = field(default_factory=list)
    roads: list[dict[str, Any]] = field(default_factory=list)
    borders: list[dict[str, Any]] = field(default_factory=list)
    places: list[dict[str, Any]] = field(default_factory=list)
    labels: list[dict[str, Any]] = field(default_factory=list)
    story: Optional[dict[str, Any]] = None
    fog: Optional[np.ndarray] = None         # 0 unknown, 1 heard of, 2 seen


def _bad(message: str) -> GulliverError:
    return GulliverError("invalid", message, "Ask the app that owns the map to export it again.")


def _number(value: Any, name: str, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not lo <= value <= hi:
        raise _bad(f"The map file has no valid {name}.")
    return float(value)


def _grid(raw: Any, rows: int, cols: int, name: str) -> np.ndarray:
    kinds = {"int16": "<i2", "uint8": "u1"}
    if not isinstance(raw, dict) or raw.get("type") not in kinds:
        raise _bad(f"The map file has no {name} grid.")
    try:
        data = np.frombuffer(base64.b64decode(raw.get("data") or "", validate=True), dtype=kinds[raw["type"]])
    except (binascii.Error, ValueError) as exc:
        raise _bad(f"The {name} grid cannot be read.") from exc
    if data.size != rows * cols:
        raise _bad(f"The {name} grid does not match the size of the map.")
    return data.reshape(rows, cols)[::-1].copy()


def _line(raw: Any, height: float) -> Optional[np.ndarray]:
    try:
        pts = np.asarray(raw, dtype=float)
    except (TypeError, ValueError):
        return None
    if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 2 or not np.isfinite(pts).all():
        return None
    return np.column_stack([pts[:, 0], height - pts[:, 1]])


def _text(raw: Any, limit: int) -> str:
    return " ".join(str(raw or "").split())[:limit]


def _clip(raw: Any, lo: float, hi: float, default: float) -> float:
    ok = isinstance(raw, (int, float)) and not isinstance(raw, bool) and math.isfinite(raw)
    return min(hi, max(lo, float(raw))) if ok else default


def read(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise GulliverError("not_found", "The map file is not there.", "Export it again from the app that owns the map.")
    if p.stat().st_size > MAX_BYTES:
        raise GulliverError("too_large", "The map file is too big.", "Export a smaller piece or fewer cells.")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise _bad("The map file is not valid JSON.") from exc
    return data


def load(data: Any) -> ReliefMap:
    if not isinstance(data, dict) or data.get("format") != FORMAT or data.get("v") != 1:
        raise _bad("This is not a relief map file.")
    fr = data.get("frame") or {}
    w, h = _number(fr.get("widthKm"), "width", 0.05, 1e5), _number(fr.get("heightKm"), "height", 0.05, 1e5)
    cols, rows = int(_number(fr.get("cols"), "grid size", 16, MAX_SIDE)), int(_number(fr.get("rows"), "grid size", 16, MAX_SIDE))
    crop = data.get("crop") or {}

    def point(raw: Any) -> Optional[tuple[float, float]]:
        if isinstance(raw, dict):
            raw = (raw.get("x"), raw.get("y"))
        try:
            x, y = float(raw[0]), float(raw[1])
        except (TypeError, ValueError, IndexError):
            return None
        return (x, h - y) if math.isfinite(x) and math.isfinite(y) else None

    out = ReliefMap(
        title=_text(data.get("title"), 80), subtitle=_text(data.get("subtitle"), 120), lang="en" if data.get("lang") == "en" else "es",
        source={k: _text(v, 300) for k, v in (data.get("source") or {}).items() if isinstance(v, str)},
        width_km=w, height_km=h, elevation=_grid(data.get("elevationM"), rows, cols, "height").astype(np.float64),
        water=_grid(data.get("water"), rows, cols, "water").astype(np.uint8), ground=_grid(data.get("ground"), rows, cols, "ground").astype(np.uint8),
        shape=crop.get("shape") if crop.get("shape") in ("rect", "circle", "hexes", "island") else "rect")
    for ring in (crop.get("rings") or [])[:64]:
        line = _line(ring, h)
        if line is not None and len(line) >= 3:
            out.rings.append(line)
    out.seed = point(crop["seed"]) if crop.get("seed") else None
    out.coarse_km = _clip(fr.get("coarseKm"), 0.0, 1e4, 0.0)
    out.margin_km = _clip(crop.get("marginKm"), 0.0, 1e4, 0.0)
    for name, keep in (("rivers", ("flow", "name")), ("roads", ("major",)), ("borders", ())):
        rows_ = []
        for raw in (data.get(name) or [])[:20000]:
            line = _line((raw or {}).get("points"), h)
            if line is not None:
                rows_.append({"points": line, **{k: raw.get(k) for k in keep}})
        setattr(out, name, rows_)
    for raw in (data.get("places") or [])[:20000]:
        at = point(raw)
        if at:
            out.places.append({"x": at[0], "y": at[1], "name": _text(raw.get("name"), 60), "kind": _text(raw.get("kind"), 40),
                               "size": _clip(raw.get("size"), 0.0, 1.0, 0.2), "walls": bool(raw.get("walls")), "port": bool(raw.get("port"))})
    for raw in (data.get("labels") or [])[:4000]:
        at = point(raw)
        if at and _text(raw.get("text"), 60):
            out.labels.append({"x": at[0], "y": at[1], "text": _text(raw.get("text"), 60), "kind": _text(raw.get("kind"), 40),
                               "angle": -_clip(raw.get("angle"), -7.0, 7.0, 0.0), "extent_km": _clip(raw.get("extentKm"), 0.0, 1e5, 0.0),
                               "weight": _clip(raw.get("weight"), 0.0, 5.0, 0.5)})
    story = data.get("story")
    if isinstance(story, dict):
        chapter = story.get("chapter")
        events = []
        for raw in (story.get("events") or [])[:400]:
            at = point(raw)
            if at:
                events.append({"x": at[0], "y": at[1], "title": _text(raw.get("title"), 80), "type": _text(raw.get("type"), 20),
                               "chapter": raw.get("chapter") if isinstance(raw.get("chapter"), int) else None})
        legs = [line for line in (_line((raw or {}).get("points"), h) for raw in (story.get("legs") or [])[:400]) if line is not None]
        out.story = {"chapter": chapter if isinstance(chapter, int) else None, "events": events, "legs": legs}
        if story.get("fog"):
            out.fog = _grid(story["fog"], rows, cols, "fog")
    return out
