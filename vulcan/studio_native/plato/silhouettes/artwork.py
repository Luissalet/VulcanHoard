"""Any flat SVG drawing (icons, logos, exports of a vector editor) -> the plain black outline the silhouette engine reads.

Shapes are painted in document order: a colour adds material, white takes it away, so a white background or a white eye
does what it looks like. Strokes become solid bands of their width. Text, embedded pictures and symbols are not outlines:
they are skipped, and a drawing with nothing else is refused."""
import math
import re
import xml.etree.ElementTree as ET

import numpy as np
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from .vector import PathRings, _clean_ring, _fill_group, _numbers, _transform

STYLED = ("fill", "fill-rule", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "display", "visibility", "opacity", "fill-opacity", "stroke-opacity")
SKIPPED = {"defs", "clipPath", "mask", "pattern", "marker", "symbol", "linearGradient", "radialGradient", "filter", "title", "desc", "metadata", "style",
           "text", "image", "foreignObject", "script"}
WHITE = {"white", "#fff", "#ffffff", "snow", "ivory", "ghostwhite", "whitesmoke"}


def _length(text, base=0.0):
    match = re.match(r"\s*([+-]?[\d.]+(?:[eE][+-]?\d+)?)\s*(%|[a-z]*)", str(text or ""))
    if not match:
        return 0.0
    return float(match[1]) * (base / 100 if match[2] == "%" else 1)


def _clear(colour):
    """True for a colour that reads as white."""
    colour = colour.strip().lower()
    if colour in WHITE:
        return True
    if re.fullmatch(r"#[0-9a-f]{3}|#[0-9a-f]{6}", colour):
        digits = colour[1:] if len(colour) == 7 else "".join(c * 2 for c in colour[1:])
        return min(int(digits[i:i + 2], 16) for i in (0, 2, 4)) >= 240
    match = re.fullmatch(r"rgba?\(([^)]*)\)", colour)
    if match:
        parts = [float(p.strip().rstrip("%")) for p in re.split(r"[,\s/]+", match[1].strip())[:3]]
        return len(parts) == 3 and min(parts) >= (94 if "%" in match[1] else 240)
    return False


def _sampled(d, step):
    """The subpaths of a path as point lists: ``[(points, closed)]``; curves sampled every ``step`` units at most."""
    from svg.path import Close, Line, Move, parse_path

    parts, points, closed = [], [], False

    def flush():
        nonlocal points, closed
        if len(points) > 1:
            parts.append((points, closed))
        points, closed = [], False

    for segment in parse_path(d):
        if isinstance(segment, Move):
            flush()
            points = [segment.end]
            continue
        if not points:
            points = [segment.start]
        if isinstance(segment, Close):
            closed = True
            points.append(segment.end)
            flush()
            continue
        if isinstance(segment, Line):
            points.append(segment.end)
            continue
        size = segment.length(error=1e-2) if hasattr(segment, "length") else abs(segment.end - segment.start)
        count = max(8, min(400, math.ceil(size / step)))
        points += [segment.point(i / count) for i in range(1, count + 1)]
        if sum(len(p) for p, _ in parts) + len(points) > 200_000:
            raise ValueError("The drawing has too many points")
    flush()
    return [([(z.real, z.imag) for z in p], c) for p, c in parts]


def _oval(cx, cy, rx, ry):
    return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 97)[:-1]]


def _subpaths(tag, element, step, width, height):
    """``[(points, closed)]`` of one shape in its own coordinates."""
    get = lambda key, base=0.0: _length(element.get(key), base)  # noqa: E731
    if tag == "path":
        return _sampled(element.get("d") or "", step)
    if tag == "rect":
        x, y, w, h = get("x", width), get("y", height), get("width", width), get("height", height)
        if w <= 0 or h <= 0:
            return []
        rx = min(get("rx", width) or get("ry", height), w / 2)
        ry = min(get("ry", height) or get("rx", width), h / 2)
        if not rx or not ry:
            return [([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True)]
        corners = ((x + w - rx, y + ry, -90), (x + w - rx, y + h - ry, 0), (x + rx, y + h - ry, 90), (x + rx, y + ry, 180))
        return [([(cx + rx * math.cos(math.radians(start + t)), cy + ry * math.sin(math.radians(start + t))) for cx, cy, start in corners for t in range(0, 91, 6)], True)]
    if tag == "circle":
        return [(_oval(get("cx", width), get("cy", height), get("r", width), get("r", width)), True)] if get("r", width) > 0 else []
    if tag == "ellipse":
        rx, ry = get("rx", width), get("ry", height)
        return [(_oval(get("cx", width), get("cy", height), rx, ry), True)] if rx > 0 and ry > 0 else []
    if tag in ("polygon", "polyline"):
        values = _numbers(element.get("points") or "")
        points = list(zip(values[::2], values[1::2]))
        return [(points, tag == "polygon")] if len(points) > 1 else []
    if tag == "line":
        return [([(get("x1", width), get("y1", height)), (get("x2", width), get("y2", height))], False)]
    return []


def _rules(root):
    """The class, id and tag rules of the ``<style>`` blocks: ``{selector: {property: value}}``."""
    rules = {}
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] == "style":
            text = re.sub(r"/\*.*?\*/", "", node.text or "", flags=re.S)
            for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
                values = {k.strip(): v.strip() for k, v in (d.split(":", 1) for d in body.split(";") if ":" in d)}
                for selector in selectors.split(","):
                    rules.setdefault(selector.strip(), {}).update(values)
    return rules


def drawing(svg, tolerance=0.1):
    """``(geometry, width, height)`` of the drawing, its corner at 0, 0. Raises ValueError when nothing can be cut out."""
    if "<!ENTITY" in svg.upper():
        raise ValueError("Entity declarations are not accepted")
    try:
        root = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", svg, flags=re.I))
    except ET.ParseError as error:
        raise ValueError(f"The SVG cannot be read: {error}") from error
    if root.tag.rsplit("}", 1)[-1] != "svg":
        raise ValueError("Expected SVG root")
    view = _numbers(root.get("viewBox", ""))
    if len(view) != 4 or min(view[2:]) <= 0:
        view = [0.0, 0.0, _length(root.get("width")), _length(root.get("height"))]
    vx, vy, width, height = view
    known = width > 0 and height > 0
    step = max(max(width, height, 1.0) / 400, tolerance)
    rules, layers = _rules(root), []

    def visit(element, matrix, inherited):
        tag = element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""
        if not tag or tag in SKIPPED:
            return
        style = dict(inherited)
        own = {key: element.attrib[key] for key in STYLED if key in element.attrib}
        for selector in (tag, *("." + name for name in (element.get("class") or "").split()), "#" + (element.get("id") or "")):
            own.update({k: v for k, v in rules.get(selector, {}).items() if k in STYLED})
        own.update({k.strip(): v.strip() for k, v in (d.split(":", 1) for d in (element.get("style") or "").split(";") if ":" in d) if k.strip() in STYLED})
        style.update({k: v for k, v in own.items() if v != "inherit"})
        if style.get("display") == "none" or style.get("visibility") == "hidden" or _length(own.get("opacity", "1"), 1) == 0:
            return
        matrix = matrix @ _transform(element.get("transform") or "")
        parts = _subpaths(tag, element, step, width, height)
        if parts:
            layers.extend(_painted(parts, style, matrix))
        for child in element:
            visit(child, matrix, style)

    visit(root, np.array([[1.0, 0, -vx], [0, 1.0, -vy], [0, 0, 1.0]]), {})
    material = Polygon()
    for shape, adds in layers:
        material = material.union(shape) if adds else material.difference(shape)
    if known:
        material = material.intersection(box(0, 0, width, height))
    solid = [g for g in getattr(material, "geoms", [material]) if g.geom_type == "Polygon" and g.area > 0]
    if not solid:
        raise ValueError("The drawing has no filled or stroked shapes to cut out")
    material = unary_union(solid)
    if not known:
        x0, y0, x1, y1 = material.bounds
        from shapely.affinity import translate
        material, width, height = translate(material, -x0, -y0), x1 - x0, y1 - y0
    return material.simplify(tolerance / 4), width, height


def _painted(parts, style, matrix):
    """The fill and the stroke of one shape as ``(geometry, adds material)``."""
    moved = [([tuple((matrix @ np.array([x, y, 1.0]))[:2]) for x, y in points], closed) for points, closed in parts]
    fill, stroke = style.get("fill", "black"), style.get("stroke", "none")
    if fill not in ("none", "transparent") and _length(style.get("fill-opacity", "1"), 1) > 0:
        rings = [r for r in (_clean_ring(points) for points, _ in moved) if r]
        shape = _fill_group(PathRings(rings, style.get("fill-rule", "nonzero"))) if rings else Polygon()
        if not shape.is_empty:
            yield shape, not _clear(fill)
    if stroke not in ("none", "transparent") and _length(style.get("stroke-opacity", "1"), 1) > 0:
        wide = _length(style.get("stroke-width", "1")) * math.sqrt(abs(np.linalg.det(matrix[:2, :2])))
        if wide > 0:
            cap = {"round": 1, "square": 3}.get(style.get("stroke-linecap"), 2)
            join = {"round": 1, "bevel": 3}.get(style.get("stroke-linejoin"), 2)
            bands = [LineString(points + [points[0]] if closed and points[0] != points[-1] else points).buffer(wide / 2, cap_style=1 if closed and join == 1 else cap, join_style=join)
                     for points, closed in moved if len(set(points)) > 1]
            if bands:
                yield unary_union(bands), not _clear(stroke)


def _ring(ring):
    return "M" + "L".join(f"{x:.4f} {y:.4f}" for x, y in list(ring.coords)[:-1]) + "Z"


def outline_svg(svg, tolerance=0.1):
    """The drawing as one black path, ready for :func:`silhouettes.vector.parse_vector`."""
    material, width, height = drawing(svg, tolerance)
    path = "".join(_ring(r) for p in getattr(material, "geoms", [material]) for r in (p.exterior, *p.interiors))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.4f} {height:.4f}" width="{width:.4f}" height="{height:.4f}">'
            f'<path fill="#000000" fill-rule="evenodd" d="{path}"/></svg>')
