"""Letters for a printed map: a sturdy small-caps book face with smooth outlines, sized so its thin strokes still print."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import Polygon

FONT = Path(__file__).parent / "fonts" / "alegreya-sc-black.ttf"
CAP = 0.644                # height of a capital as a share of the type size
THIN = 0.135               # its thinnest strokes as a share of the height of a capital


def min_cap(nozzle: float) -> float:
    """The smallest capital whose thin strokes are still one pass of the nozzle."""
    return nozzle * 0.95 / THIN


@lru_cache(maxsize=24)
def _font(px: int) -> Any:
    return ImageFont.truetype(str(FONT), px)


@lru_cache(maxsize=512)
def shape(text: str, cap: float, spacing: float = 0.02) -> Any:
    """``text`` in one line, capitals ``cap`` mm tall, centred on the origin (by its width and the middle of its capitals)."""
    import contourpy

    text = " ".join(text.split())
    if not text:
        return Polygon()
    px = 160
    k = cap / (CAP * px)
    font = _font(px)
    gap = spacing * px
    advances = [font.getlength(c) for c in text]
    width = int(sum(advances) + gap * len(text)) + 80
    height = int(px * 1.7)
    base = int(px * 1.2)
    img = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(img)
    x = 40.0
    for i, c in enumerate(text):
        draw.text((x, base), c, fill=255, font=font, anchor="ls")
        # the pair's own fit, not just each letter's advance
        x += (font.getlength(text[i:i + 2]) - font.getlength(text[i + 1:i + 2]) if i + 1 < len(text) else advances[i]) + gap
    F = np.asarray(img, dtype=float)
    gen = contourpy.contour_generator(np.arange(width), -np.arange(height, dtype=float), F, fill_type=contourpy.FillType.OuterOffset)
    polys = []
    for pts, offs in zip(*gen.filled(127.5, 1e9)):
        rings = [pts[offs[i]:offs[i + 1]] for i in range(len(offs) - 1)]
        rings = [r for r in rings if len(r) >= 4]
        if rings:
            polys.append(Polygon(rings[0], rings[1:]).buffer(0))
    if not polys:
        return Polygon()
    out = shapely.union_all(np.array(polys, dtype=object))
    minx, _a, maxx, _b = out.bounds
    out = affinity.translate(out, -(minx + maxx) / 2.0, base - CAP * px / 2.0)
    return affinity.scale(out, k, k, origin=(0, 0)).simplify(0.012)


def fit(text: str, cap: float, max_width: float, floor: float) -> tuple[Any, float]:
    """The text at ``cap`` or as large as fits in ``max_width``; empty when even ``floor`` is too wide."""
    s = shape(text, round(cap, 2))
    if s.is_empty:
        return s, 0.0
    w = s.bounds[2] - s.bounds[0]
    if w > max_width:
        cap = math.floor(cap * max_width / w * 100) / 100
        if cap < floor - 1e-6:
            return Polygon(), 0.0
        s = shape(text, cap)
    return s, cap


def compass(size: float, *, nozzle: float = 0.4, north: str = "N") -> dict[str, Any]:
    """The flat outlines of a compass rose ``size`` mm across: its ring, the eight points (each split in two halves that become
    facets) and the north letter."""
    r = size / 2.0
    ring_w = max(nozzle * 1.8, size * 0.035)
    points = []
    for i in range(8):
        long_ = i % 2 == 0
        tip, waist = r * (0.82 if long_ else 0.50), r * (0.20 if long_ else 0.17)
        a = math.pi / 2 - i * math.pi / 4
        turn = math.pi / 4
        points.append({"long": long_, "tip": (tip * math.cos(a), tip * math.sin(a)),
                       "sides": [(waist * math.cos(a + s * turn), waist * math.sin(a + s * turn)) for s in (-1, 1)]})
    disc = shapely.Point(0, 0)
    ring = disc.buffer(r * 0.62, quad_segs=48).difference(disc.buffer(r * 0.62 - ring_w, quad_segs=48))
    letter = shape(north, max(min_cap(nozzle), size * 0.17))
    h = letter.bounds[3] - letter.bounds[1]
    return {"ring": ring, "points": points, "north": affinity.translate(letter, 0.0, r * 0.82 + h / 2.0 + max(0.5, size * 0.03)),
            "footprint": disc.buffer(r * 0.86).union(affinity.translate(shapely.box(-h, 0, h, h * 1.3), 0.0, r * 0.82))}
