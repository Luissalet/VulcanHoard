"""Printed plastic labels: a plate with a code a phone reads, a name a person reads and a way to fix it.

Three finishes:

* ``relief``: the code stands on the plate and starts exactly where a layer starts, so one change of filament colours it.
* ``engraved``: the plate is laid over a thin floor of the code's colour and leaves it in sight; also one change.
* ``inlay``: both colours flush on the face, which is printed against the bed; needs a printer with several filaments.

Squares of the code are 0.8 mm or more (two lines of a 0.4 mm nozzle) and touching corners are parted or joined by a few
hundredths, so every body is closed and no edge belongs to more than two faces. Text strokes are thickened to the same
two lines. Everything is millimetres; a label's own corner is its origin and z = 0 is the bed."""

from __future__ import annotations

import functools
import math
import re
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any

import numpy as np

from . import print3mf
from .hoard_link import codes

FONT = Path(__file__).resolve().parent / "fonts" / "label-bold.ttf"
NOZZLE = 0.4
LINE = 0.84                       # two lines of a 0.4 nozzle, as slicers lay them
LAYER = 0.2
MIN_MODULE = 0.8
STYLES = ("relief", "inlay", "engraved")
MOUNTS = ("none", "hole", "tape")
EDGE = 1.6                        # plate left around text and code
CORNER = 2.0
CHANGE = 0.05                     # the filament changes at the first layer that ends this much over the boundary, whatever the first layer measures
APART = 0.01                      # between two bodies that would share a wall: programs that merge equal corners still see two closed bodies
GAP = 4.0                         # between labels on the bed
BED_MARGIN = 5.0
EMS = (8.0, 7.0, 6.2, 5.5, 5.0, 4.6)
PX = 24                           # pixels per millimetre when a glyph is traced
MAX_LABELS = 300
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

DEFAULTS: dict[str, Any] = {"style": "relief", "mount": "none", "width_mm": None, "height_mm": None, "thickness_mm": None, "raise_mm": 0.6,
                            "module_mm": MIN_MODULE, "symbol": "auto", "hole_mm": 4.0, "tape_width_mm": 12.0, "colour_base": "#ffffff",
                            "colour_code": "#111111", "copies": 1, "bed_x_mm": 256.0, "bed_y_mm": 256.0, "text": True, "name": ""}


def options(given: dict[str, Any]) -> dict[str, Any]:
    """The request with its defaults, in whole layers."""
    opt = {**DEFAULTS, **{k: v for k, v in given.items() if v is not None and k in DEFAULTS}}
    if opt["style"] not in STYLES or opt["mount"] not in MOUNTS:
        raise ValueError(f"style is one of {', '.join(STYLES)}; mount is one of {', '.join(MOUNTS)}.")
    if opt["symbol"] not in ("auto", "qr", "datamatrix", "short"):
        raise ValueError("symbol is auto, qr, datamatrix or short.")
    for key in ("colour_base", "colour_code"):
        if not HEX.match(str(opt[key])):
            raise ValueError(f"{key} is a colour such as #1A2B3C.")
    if opt["colour_base"].lower() == opt["colour_code"].lower():
        raise ValueError("The code and the plate need different colours to be read.")
    if opt["module_mm"] < MIN_MODULE - 1e-9:
        raise ValueError(f"A 0.4 mm nozzle cannot print squares under {MIN_MODULE} mm.")
    layers = lambda v: max(1, round(float(v) / LAYER)) * LAYER  # noqa: E731
    opt["raise_mm"] = layers(min(max(opt["raise_mm"], 2 * LAYER), 3.0))
    pocket = 0.6 if opt["mount"] == "tape" else 0.0
    least = pocket + (1.0 if opt["style"] == "relief" else opt["raise_mm"] + 0.6)
    opt["thickness_mm"] = layers(max(opt["thickness_mm"] or (2.0 if pocket else 1.6), least))
    opt["pocket_mm"] = pocket
    if not 2 <= opt["hole_mm"] <= 12 or not 6 <= opt["tape_width_mm"] <= 50:
        raise ValueError("The hole goes from 2 to 12 mm and the adhesive strip from 6 to 50 mm.")
    if not 1 <= int(opt["copies"]) <= 50 or min(opt["bed_x_mm"], opt["bed_y_mm"]) < 60:
        raise ValueError("copies goes from 1 to 50 and the bed is at least 60 mm.")
    return opt


# ================================================================ text
@functools.lru_cache(maxsize=16)
def _font(em_px: int):
    from PIL import ImageFont

    return ImageFont.truetype(str(FONT), em_px)


@functools.lru_cache(maxsize=1)
def _stroke_ratio() -> float:
    """Thickness of a stem, as a share of the em."""
    box = _font(1000).getbbox("l")
    return (box[2] - box[0]) / 1000


def printable(text: Any) -> str:
    """Only characters the label font has; others lose their marks, and what is left over is dropped."""
    known = _glyphs()
    out = []
    for char in " ".join(str(text or "").split()):
        if char in known:
            out.append(char)
        else:
            out += [c for c in unicodedata.normalize("NFKD", char) if c in known]
    return " ".join("".join(out).split())


@functools.lru_cache(maxsize=1)
def _glyphs() -> frozenset[str]:
    font = _font(64)
    missing = bytes(font.getmask("\uffff"))
    ranges = [*range(0x20, 0x7F), *range(0xA1, 0x180), 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026, 0x20AC]
    return frozenset(chr(c) for c in ranges if c == 0x20 or bytes(font.getmask(chr(c))) != missing)


def _tracking(em: float) -> float:
    """Extra space between letters: what thickening takes from the gaps, and a little more so they do not fuse."""
    return max(0.0, LINE - _stroke_ratio() * em) + 0.03 * em


def text_width(text: str, em: float) -> float:
    font = _font(1000)
    return sum(font.getlength(c) for c in text) * em / 1000 + _tracking(em) * max(0, len(text) - 1)


def text_shape(text: str, em: float):
    """The outline of a line of text with its baseline at y = 0 and strokes a 0.4 mm nozzle can lay."""
    from contourpy import FillType, contour_generator
    from PIL import Image, ImageDraw
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    font, track = _font(round(em * PX)), _tracking(em) * PX
    ascent = round(em * PX * 1.2)
    image = Image.new("L", (math.ceil(text_width(text, em) * PX) + 4 * PX, round(em * PX * 1.7)), 0)
    draw, x = ImageDraw.Draw(image), 2.0 * PX
    for char in text:
        draw.text((x, ascent), char, fill=255, font=font, anchor="ls")
        x += font.getlength(char) + track
    polygons = []
    points, offsets = contour_generator(z=np.asarray(image, float), fill_type=FillType.OuterOffset).filled(127.5, 1e9)
    for ring, cuts in zip(points, offsets):
        rings = [ring[a:b] for a, b in zip(cuts[:-1], cuts[1:])]
        shape = Polygon(rings[0], rings[1:])
        polygons.append(shape if shape.is_valid else shape.buffer(0))
    if not polygons:
        return Polygon()
    from shapely.affinity import affine_transform

    shape = affine_transform(unary_union(polygons), [1 / PX, 0, 0, -1 / PX, -2.0, (ascent - 0.5) / PX])
    grow = max(0.0, (LINE - _stroke_ratio() * em) / 2)
    return _drop_pinholes(shape.simplify(0.02).buffer(grow, quad_segs=2).simplify(0.02))


def _drop_pinholes(shape):
    """Counters too narrow for the nozzle would close anyway, badly."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    return unary_union([Polygon(p.exterior, [r for r in p.interiors if not Polygon(r).buffer(-0.14).is_empty]) for p in _polygons(shape)])


def _polygons(shape) -> list:
    if shape.is_empty:
        return []
    return [g for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon" and g.area > 1e-6]


def _tidy(shape):
    """The same shape on a grid of a thousandth of a millimetre and without needless points along straight edges."""
    import shapely
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    def ring(coords) -> list[tuple[float, float]]:
        line = list(coords)[:-1]
        changed = True
        while changed and len(line) > 3:
            changed, kept = False, []
            for i, (x, y) in enumerate(line):
                (ax, ay), (bx, by) = kept[-1] if kept else line[-1], line[(i + 1) % len(line)]
                span = math.hypot(bx - ax, by - ay)
                off = abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / span if span > 1e-9 else 0.0
                if off < 5e-4 and len(line) - i + len(kept) > 3:
                    changed = True
                else:
                    kept.append((x, y))
            line = kept
        return line

    snapped = shapely.set_precision(shape, 1e-3)
    out = []
    for polygon in _polygons(snapped):
        if polygon.area > 0.02:
            out.append(Polygon(ring(polygon.exterior.coords), [ring(r.coords) for r in polygon.interiors if Polygon(r).area > 0.02]))
    return unary_union(out) if len(out) != 1 else out[0]


def _wrap(text: str, width: float, em: float, most: int) -> tuple[list[str], bool]:
    """Lines and whether the whole text is in them. Words are not broken."""
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if text_width(trial, em) <= width:
            line = trial
        elif not line:
            return [], False
        else:
            lines.append(line)
            line = word
            if text_width(word, em) > width:
                return [], False
    lines += [line] if line else []
    return lines[:most], len(lines) <= most


def _cut(text: str, width: float, em: float) -> str:
    if text_width(text, em) <= width:
        return text
    while text and text_width(text + "…", em) > width:
        text = text[:-1].rstrip(" ,")
    return text + "…" if len(text) > 1 else ""


# ================================================================ one label
def design(label: dict[str, Any], opt: dict[str, Any]) -> dict[str, Any]:
    """The face of a label, seen from the front: ``{width, height, plate, dark, code, texts}`` with shapely shapes."""
    from shapely.affinity import translate
    from shapely.geometry import Point, box
    from shapely.ops import unary_union

    ear = opt["hole_mm"] + 2 * 2.4 if opt["mount"] == "hole" else 0.0
    width, height = opt["width_mm"], opt["height_mm"]
    title = printable(label.get("title")) if opt["text"] else ""
    lines = [printable(x) for x in label.get("lines") or [] if printable(x)][:1] if opt["text"] else []
    code_text = str(label.get("code") or "")
    small = 4.6

    def words(room_w: float, room_h: float) -> list[tuple[str, float]]:
        """Name, place and code in letters, as large as they fit; the place goes first when there is no room."""
        if room_w < 8 or room_h < small:
            return []
        for extra in ([lines, []] if lines else [[]]):
            for em in EMS:
                tail = [(line, small) for line in [_cut(x, room_w, small) for x in extra] + ([code_text] if code_text else []) if line]
                rows = int((room_h - len(tail) * small * 1.2) / (em * 1.12))
                wrapped, whole = _wrap(title, room_w, em, min(rows, 4)) if rows > 0 else ([], not title)
                if whole and all(text_width(t, s) <= room_w for t, s in tail):
                    return [(t, em) for t in wrapped] + tail
        rows = [(_cut(title, room_w, small), small), (code_text, small)] if title else [(code_text, small)]
        rows = [r for r in rows if r[0] and text_width(*r) <= room_w]
        return rows if len(rows) * small * 1.2 <= room_h else rows[-1:]

    if height is None and width is None:
        code = codes.fit_code(label.get("link") or "", code_text, 80, 80, opt["module_mm"], prefer=opt["symbol"], max_module_mm=opt["module_mm"])
        rows = []
        if opt["text"]:
            tall = max(code["height_mm"], 3 * small * 1.2 + 2 * EDGE)
            wish = max([text_width(title, EMS[2]) if len(title) < 12 else 0, *(text_width(w, EMS[3]) for w in title.split() or [""]), *(text_width(x, small) for x in [*lines, code_text] if x)])
            rows = words(min(max(wish + 0.1, 16.0), 46.0), tall - 2 * EDGE)
        room = max((text_width(t, s) for t, s in rows), default=0.0)
        height = max(code["height_mm"], sum(s * 1.2 for _, s in rows) + 2 * EDGE)
        width = ear + code["width_mm"] + (room + EDGE if rows else 0)
    else:
        inner_w = (width or 400.0) - ear
        height = height or min(inner_w, 80.0)
        if inner_w < 8 or height < 8:
            raise ValueError("The label is too small for a code.")
        beside = opt["text"] and inner_w > height * 1.2
        code = None
        for share in ([min(height, inner_w * 0.62)] if beside else []) + [min(height, inner_w)]:
            try:
                code = codes.fit_code(label.get("link") or "", code_text, share, share, opt["module_mm"], prefer=opt["symbol"], max_module_mm=1.6)
                break
            except codes.CodeError:
                continue
        if code is None:
            code = codes.fit_code(label.get("link") or "", code_text, inner_w, height, opt["module_mm"], prefer=opt["symbol"], max_module_mm=1.6)
        rows = words(inner_w - code["width_mm"] - EDGE, height - 2 * EDGE) if opt["text"] else []
        if width is None:
            width = ear + code["width_mm"] + (max(text_width(t, s) for t, s in rows) + EDGE if rows else 0)
    corner = min(CORNER, height / 4)
    plate = box(0, 0, width, height).buffer(-corner).buffer(corner, quad_segs=6)
    if ear:
        plate = plate.difference(Point(ear / 2, height / 2).buffer(opt["hole_mm"] / 2, quad_segs=10))
    m, quiet = code["module_mm"], code["quiet"]
    # the code sits against the left; the free space goes to the right of the text
    cx, cy = ear + (0 if rows else (width - ear - code["width_mm"]) / 2), (height - code["height_mm"]) / 2
    top = cy + code["height_mm"]
    squares = unary_union([box(cx + (quiet + x) * m, top - (quiet + y + b) * m, cx + (quiet + x + a) * m, top - (quiet + y) * m)
                           for x, y, a, b in codes.runs(code["matrix"])])
    # raised lines spread, so raised squares are drawn a little smaller and sunken ones a little larger; corners that only touch come apart or join
    trim = {"relief": -0.05, "inlay": -0.03, "engraved": 0.05}[opt["style"]]
    squares = squares.buffer(trim, join_style="mitre")
    shapes, texts = [squares], []
    y = height / 2 + sum(s * 1.2 for _, s in rows) / 2
    for text, em in rows:
        baseline = y - em * 0.86
        shapes.append(translate(text_shape(text, em), cx + code["width_mm"], baseline))
        texts.append({"text": text, "em_mm": em})
        y -= em * 1.2
    dark = unary_union([s for s in shapes if not s.is_empty])
    dark, plate = _tidy(dark.intersection(plate.buffer(-0.6))), _tidy(plate)
    return {"width": float(width), "height": float(height), "plate": plate, "dark": dark, "code": code, "texts": texts, "ear": ear, "squares": squares}


# ================================================================ closed bodies from stacked outlines
def _triangulate(polygon) -> tuple[np.ndarray, np.ndarray]:
    """Triangles over every corner of the outline and no other. The squares of a code line up with each other, and a
    triangulation that drops a corner lying on a line between two others leaves a slit against the wall."""
    import manifold3d

    rings = [np.asarray(r.coords)[:-1] for r in (polygon.exterior, *polygon.interiors)]
    rings = [r if (k == 0) == _turns_left(r) else r[::-1] for k, r in enumerate(rings)]
    points = np.vstack(rings).astype(np.float64)
    faces = np.asarray(manifold3d.triangulate([r.astype(np.float64) for r in rings], 1e-6), np.int64)
    if len(faces) != len(points) + 2 * (len(rings) - 1) - 2:
        raise RuntimeError("The outline of the label could not be filled.")
    return points, faces


def _turns_left(ring: np.ndarray) -> bool:
    x, y = ring[:, 0], ring[:, 1]
    return float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) > 0


def solid(layers: list[tuple[float, float, Any]]) -> tuple[np.ndarray, np.ndarray]:
    """One closed body from outlines stacked without gaps: ``(z0, z1, shape)`` from the bed up. Outlines of neighbouring layers
    either share a ring or do not touch, which is how :func:`bodies` cuts them."""
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient

    index: dict[tuple[float, float, float], int] = {}
    points: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []

    def at(x: float, y: float, z: float) -> int:
        key = (round(float(x), 5), round(float(y), 5), round(float(z), 5))
        if key not in index:
            index[key] = len(points)
            points.append(key)
        return index[key]

    def cap(shape, z: float, up: bool) -> None:
        for polygon in _polygons(shape):
            flat, triangles = _triangulate(polygon)
            ids = [at(x, y, z) for x, y in flat]
            faces.extend((ids[a], ids[b], ids[c]) if up else (ids[c], ids[b], ids[a]) for a, b, c in triangles)

    empty = Polygon()
    for i, (z0, z1, shape) in enumerate(layers):
        for polygon in _polygons(shape):
            polygon = orient(polygon)
            for ring in (polygon.exterior, *polygon.interiors):
                line = list(ring.coords)
                for (ax, ay), (bx, by) in zip(line[:-1], line[1:]):
                    a0, b0, a1, b1 = at(ax, ay, z0), at(bx, by, z0), at(ax, ay, z1), at(bx, by, z1)
                    if a0 != b0:
                        faces += [(a0, b0, b1), (a0, b1, a1)]
        below = layers[i - 1][2] if i else empty
        cap(shape.difference(below) if i else shape, z0, False)
        if i:
            cap(below.difference(shape), z0, True)
        if i == len(layers) - 1:
            cap(shape, z1, True)
    return np.asarray(points, float), np.asarray(faces, np.int64)


def bodies(face: dict[str, Any], opt: dict[str, Any]) -> dict[str, Any]:
    """``{base, code, whole}`` as ``(points, faces)``, standing as they are printed; ``whole`` is one body for relief and engraved."""
    from shapely.affinity import scale
    from shapely.geometry import box

    plate, dark, w, h = face["plate"], face["dark"], face["width"], face["height"]
    t, r, pocket = opt["thickness_mm"], opt["raise_mm"], opt["pocket_mm"]
    hollow = None
    if pocket:
        tall = min(opt["tape_width_mm"], h - 5.0)
        if tall < 5 or w < 14:
            raise ValueError("There is no room for the adhesive on so small a label.")
        hollow = box(2.5, (h - tall) / 2, w - 2.5, (h + tall) / 2)
    if opt["style"] == "relief":
        base = ([(0, pocket, plate.difference(hollow)), (pocket, t, plate)] if hollow else [(0, t, plate)])
        return {"base": solid(base), "code": solid([(t, t + r, dark)]), "whole": solid([*base, (t, t + r, dark)]), "height": t + r, "change": t + CHANGE}
    if opt["style"] == "engraved":
        floor = ([(0, pocket, plate.difference(hollow)), (pocket, t - r, plate)] if hollow else [(0, t - r, plate)])
        over = (t - r, t, plate.difference(dark))
        apart = _tidy(plate.buffer(-APART, join_style="mitre")).difference(dark)
        return {"base": solid([(t - r, t, apart)]), "code": solid(floor), "whole": solid([*floor, over]), "height": t, "change": t - r + CHANGE}
    # printed face down: what is read from the front is mirrored on the bed
    mirror = lambda s: scale(s, xfact=-1, yfact=1, origin=(w / 2, 0))  # noqa: E731
    plate, dark = mirror(plate), mirror(dark)
    rest = [(r, t - pocket, plate), (t - pocket, t, plate.difference(mirror(hollow)))] if hollow else [(r, t, plate)]
    return {"base": solid([(0, r, plate.difference(dark)), *rest]), "code": solid([(0, r, dark.buffer(-APART, join_style="mitre"))]), "whole": None,
            "height": t, "change": None}


def check(face: dict[str, Any], made: dict[str, Any], opt: dict[str, Any]) -> dict[str, Any]:
    """Measured on the finished bodies: closed, facing out, and how much of the dark shape a 0.4 mm nozzle can lay."""
    import trimesh

    closed = {}
    for name in ("base", "code", "whole"):
        if made[name] is not None:
            mesh = trimesh.Trimesh(*made[name], process=False)
            closed[name] = bool(mesh.is_watertight and mesh.is_winding_consistent and mesh.volume > 0)
    reach = NOZZLE / 2 * 0.98
    drawn = face["dark"].buffer(-reach).buffer(reach)
    light = face["plate"].difference(face["dark"])
    gaps = light.buffer(-reach).buffer(reach)
    return {"closed": all(closed.values()), "bodies": closed, "printable_pct": round(100 * drawn.area / face["dark"].area, 1),
            "gaps_pct": round(100 * gaps.area / light.area, 1), "module_mm": round(face["code"]["module_mm"], 3)}


# ================================================================ plates
def arrange(sizes: list[tuple[float, float]], bed: tuple[float, float]) -> list[list[tuple[int, float, float]]]:
    """Labels in rows, tallest first, on as many plates as needed: ``[[(which, x, y)]]`` with x, y of each lower left corner."""
    room_x, room_y = bed[0] - 2 * BED_MARGIN, bed[1] - 2 * BED_MARGIN
    plates: list[list[tuple[int, float, float]]] = []
    x = y = row = 0.0
    for i in sorted(range(len(sizes)), key=lambda i: (-round(sizes[i][1], 2), i)):
        w, h = sizes[i]
        if w > room_x or h > room_y:
            raise ValueError(f"A label of {w:.0f} x {h:.0f} mm does not fit on the bed.")
        if x and x + w > room_x:
            x, y, row = 0.0, y + row + GAP, 0.0
        if not plates or y + h > room_y:
            plates.append([])
            x = y = row = 0.0
        plates[-1].append((i, BED_MARGIN + x, BED_MARGIN + y))
        x += w + GAP
        row = max(row, h)
    return plates


def _path(shape, dx: float, dy: float, total: float) -> str:
    out = []
    for polygon in _polygons(shape):
        for ring in (polygon.exterior, *polygon.interiors):
            out.append("M" + "L".join(f"{x + dx:.2f} {total - y - dy:.2f}" for x, y in list(ring.coords)[:-1]) + "z")
    return "".join(out)


def _svg(placed: list[tuple[dict[str, Any], float, float]], opt: dict[str, Any], bed: tuple[float, float] | None) -> str:
    """The labels as they will look from the front. With ``bed`` the whole plate is drawn, otherwise the first label."""
    if bed:
        w, h = bed
        back = f'<rect width="{w:g}" height="{h:g}" fill="#55575a"/>'
    else:
        placed = [(placed[0][0], 0.0, 0.0)]
        w, h, back = placed[0][0]["width"], placed[0][0]["height"], ""
    body = "".join(f'<path fill-rule="evenodd" fill="{opt["colour_base"]}" d="{_path(f["plate"], x, y, h)}"/>'
                   f'<path fill-rule="evenodd" fill="{opt["colour_code"]}" d="{_path(f["dark"], x, y, h)}"/>' for f, x, y in placed)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}">{back}{body}</svg>'


def _slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-").lower()[:40] or "etiquetas"


def plan(labels: list[dict[str, Any]], given: dict[str, Any]) -> dict[str, Any]:
    """Faces and plates, without writing anything."""
    opt = options(given)
    if not labels:
        raise ValueError("Give at least one label.")
    if len(labels) * int(opt["copies"]) > MAX_LABELS:
        raise ValueError(f"At most {MAX_LABELS} labels at a time.")
    faces = []
    for label in labels:
        if not str(label.get("code") or label.get("link") or "").strip():
            raise ValueError("Every label needs a code or a link.")
        try:
            faces.append(design(label, opt))
        except codes.CodeError as exc:
            raise ValueError(f"The label is too small: {exc}.") from exc
    which = [i for i in range(len(labels)) for _ in range(int(opt["copies"]))]
    bed = (float(opt["bed_x_mm"]), float(opt["bed_y_mm"]))
    plates = [[(which[i], x, y) for i, x, y in plate] for plate in arrange([(faces[i]["width"], faces[i]["height"]) for i in which], bed)]
    rows = [{"code": label.get("code") or "", "title": label.get("title") or "", "ref": label.get("ref") or "", "symbol": face["code"]["kind"], "opens": face["code"]["opens"],
             "size_mm": [round(face["width"], 1), round(face["height"], 1), round(opt["thickness_mm"] + (opt["raise_mm"] if opt["style"] == "relief" else 0), 2)],
             "module_mm": round(face["code"]["module_mm"], 2), "texts": [t["text"] for t in face["texts"]]} for label, face in zip(labels, faces)]
    return {"options": opt, "faces": faces, "plates": plates, "labels": rows, "count": len(which), "bed": bed}


def _public(result: dict[str, Any]) -> dict[str, Any]:
    opt = result["options"]
    placed = [[(result["faces"][i], x, y) for i, x, y in plate] for plate in result["plates"]]
    return {"ok": True, "count": result["count"], "style": opt["style"], "labels": result["labels"],
            "plates": [{"count": len(plate), "codes": [result["labels"][i]["code"] for i, _, _ in plate],
                        "svg": _svg(placed[n], opt, result["bed"] if result["count"] > 1 else None)} for n, plate in enumerate(result["plates"])]}


def preview(labels: list[dict[str, Any]], given: dict[str, Any]) -> dict[str, Any]:
    return _public(plan(labels, given))


def make(services, labels: list[dict[str, Any]], given: dict[str, Any], *, slicer: str | None = None) -> dict[str, Any]:
    """Build the plates, check them, write 3MF and STL in ``<data>/labels3d`` and add each 3MF to the library."""
    import trimesh

    from .family_tools import import_file
    from .slicers import list_slicers

    result = plan(labels, given)
    opt = result["options"]
    slicer = slicer or list_slicers(services.config.data_dir)["default"] or ""
    dialect = print3mf.DIALECT_OF.get(slicer, "prusa")
    made, checks = [], []
    for row, face in zip(result["labels"], result["faces"]):
        body = bodies(face, opt)
        report = check(face, body, opt)
        if not report["closed"]:
            raise RuntimeError(f"The label {row['code']} did not come out closed: {report['bodies']}")
        made.append(body)
        checks.append(report)
    base = {"name": "Base", "hex": opt["colour_base"]}
    code = {"name": "Code", "hex": opt["colour_code"]}
    palette = [code, base] if opt["style"] == "engraved" else [base, code]         # in the order they are printed
    single = dialect == "prusa" and opt["style"] != "inlay"                        # one filament at a time, changed by height
    folder = services.config.data_dir / "labels3d"
    folder.mkdir(parents=True, exist_ok=True)
    title = str(opt["name"] or "").strip()[:80] or (labels[0].get("title") or labels[0].get("code") or "Etiquetas") + (f" +{len(labels) - 1}" if len(labels) > 1 else "")
    stem = f"{_slug(title)}-{time.strftime('%y%m%d')}-{uuid.uuid4().hex[:6]}"
    out = _public(result)
    for n, plate in enumerate(result["plates"]):
        objects = []
        for i, x, y in plate:
            name = result["labels"][i]["title"] or result["labels"][i]["code"] or f"Label {i + 1}"
            body = made[i]
            if single:
                parts = [print3mf.Part(0, *body["whole"], name)]
            else:
                order = (("code", 0), ("base", 1)) if opt["style"] == "engraved" else (("base", 0), ("code", 1))
                parts = [print3mf.Part(colour, *body[key], key) for key, colour in order]
            objects.append(print3mf.Object(name, parts, (x, y), {"layer_mm": LAYER}))
        file = stem + (f"-{n + 1}" if len(result["plates"]) > 1 else "")
        path = print3mf.write_job(folder / f"{file}.3mf", objects, title=title, dialect=dialect, palette=palette,
                                  change={"z": made[plate[0][0]]["change"], "colour": 1} if single else None)
        stl = {}
        for key in ("whole",) if opt["style"] != "inlay" else ("base", "code"):
            merged = trimesh.util.concatenate([trimesh.Trimesh(made[i][key][0] + np.array([x, y, 0]), made[i][key][1], process=False) for i, x, y in plate])
            target = folder / (f"{file}.stl" if key == "whole" else f"{file}-{key}.stl")
            merged.export(target)
            stl[key] = str(target)
        model = import_file(services, str(path))
        services.models.patch(model["id"], {"name": title + (f" {n + 1}" if len(result["plates"]) > 1 else ""), "tags": ["etiquetas"]})
        out["plates"][n].update(model_id=model["id"], ref=model["ref"], path=str(path), stl=stl, size_mm=model["bbox"], watertight=model["watertight"])
    first = checks[0]
    return {**out, "slicer": slicer or None, "dialect": dialect, "checks": [{"code": row["code"], **report} for row, report in zip(result["labels"], checks)],
            "colour_change_mm": made[0]["change"] if single else None, "filaments": [c["hex"] for c in palette],
            "face_down": opt["style"] == "inlay", "note": f"Smallest square {min(c['module_mm'] for c in checks):g} mm; {first['printable_pct']:g} % of the code can be laid by a 0.4 mm nozzle."}
