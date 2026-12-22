"""The workbench the pieces are made on: 2D outlines with rounded corners, solids, holes for real hardware, and what every
piece says about itself besides its shape (the dimensions drawn over it, where it is held, where it is loaded, which zone
has to fit). Millimetres, Z up. A part for the wall has the wall at Y = 0 and comes out towards -Y.

CadQuery is only a thin layer over the kernel here: outlines are built with their arcs already in place, because an arc in
an outline never fails and a fillet on a solid sometimes does."""
from __future__ import annotations

import importlib
import math
from dataclasses import dataclass, field


class _Kernel:
    """CadQuery, imported when the first solid is made: the server reads the recipes and never needs the kernel."""

    def __getattr__(self, name):
        return getattr(importlib.import_module("cadquery"), name)


cq = _Kernel()

#: Wood and sheet-metal screws by thread diameter: head diameter and height (countersunk, 90 degrees).
SCREWS = {3.0: (6.0, 1.7), 3.5: (7.0, 2.0), 4.0: (8.0, 2.3), 4.5: (9.0, 2.6), 5.0: (10.0, 2.9), 6.0: (12.0, 3.4)}
#: Machine screws: clearance hole, hole for self-forming in plastic, heat-set insert (hole, length), hexagon nut (across flats, height)
#: and socket cap head (diameter, height).
METRIC = {2.0: dict(clear=2.4, tap=1.7, insert=(3.2, 4.0), nut=(4.0, 1.6), cap=(3.8, 2.0)),
          2.5: dict(clear=2.9, tap=2.1, insert=(3.6, 5.0), nut=(5.0, 2.0), cap=(4.5, 2.5)),
          3.0: dict(clear=3.4, tap=2.6, insert=(4.2, 5.7), nut=(5.5, 2.4), cap=(5.5, 3.0)),
          4.0: dict(clear=4.5, tap=3.5, insert=(5.6, 8.1), nut=(7.0, 3.2), cap=(7.0, 4.0)),
          5.0: dict(clear=5.5, tap=4.4, insert=(6.4, 9.5), nut=(8.0, 4.7), cap=(8.5, 5.0)),
          6.0: dict(clear=6.6, tap=5.3, insert=(8.0, 12.7), nut=(10.0, 5.2), cap=(10.0, 6.0)),
          8.0: dict(clear=9.0, tap=7.2, insert=(9.7, 12.7), nut=(13.0, 6.8), cap=(13.0, 8.0))}


class PieceError(ValueError):
    """The dimensions asked for do not give a part; the message says what would work and ``param`` names the one to change."""

    def __init__(self, es: str, en: str, param: str = ""):
        super().__init__(es)
        self.es, self.en, self.param = es, en, param


def need(condition, es, en, param=""):
    if not condition:
        raise PieceError(es, en, param)


# ---------------------------------------------------------------------------------------------------- outlines
def _corner(prev, here, after, r):
    ax, ay = prev[0] - here[0], prev[1] - here[1]
    bx, by = after[0] - here[0], after[1] - here[1]
    la, lb = math.hypot(ax, ay), math.hypot(bx, by)
    if la < 1e-9 or lb < 1e-9 or r <= 1e-6:
        return None
    ax, ay, bx, by = ax / la, ay / la, bx / lb, by / lb
    angle = math.acos(max(-1.0, min(1.0, ax * bx + ay * by)))
    if angle < 1e-3 or math.pi - angle < 1e-3:
        return None
    back = min(r / math.tan(angle / 2), 0.499 * la, 0.499 * lb)
    r = back * math.tan(angle / 2)
    start, end = (here[0] + ax * back, here[1] + ay * back), (here[0] + bx * back, here[1] + by * back)
    mx, my = ax + bx, ay + by
    lm = math.hypot(mx, my)
    centre = (here[0] + mx / lm * r / math.sin(angle / 2), here[1] + my / lm * r / math.sin(angle / 2))
    middle = (centre[0] - mx / lm * r, centre[1] - my / lm * r)
    return start, middle, end


#: Where the two axes of an outline and the axis it is pushed along go.
PLANES = {"XY": lambda u, v, w: (u, v, w), "XZ": lambda u, v, w: (u, w, v), "YZ": lambda u, v, w: (w, u, v)}


def wire(points, plane="XY", at=0.0) -> "Wire":
    """A closed outline. Each point is ``(u, v)`` or ``(u, v, corner radius)``."""
    put = PLANES[plane]
    pts = [tuple(map(float, p)) for p in points]
    n = len(pts)
    edges, first, last = [], None, None

    def line(a, b):
        if math.hypot(a[0] - b[0], a[1] - b[1]) > 1e-6:
            edges.append(cq.Edge.makeLine(cq.Vector(*put(a[0], a[1], at)), cq.Vector(*put(b[0], b[1], at))))

    for i, p in enumerate(pts):
        arc = _corner(pts[i - 1], p, pts[(i + 1) % n], p[2] if len(p) > 2 else 0.0)
        start, end = (arc[0], arc[2]) if arc else (p[:2], p[:2])
        if last is not None:
            line(last, start)
        else:
            first = start
        if arc:
            edges.append(cq.Edge.makeThreePointArc(*[cq.Vector(*put(q[0], q[1], at)) for q in arc]))
        last = end
    line(last, first)
    return cq.Wire.assembleEdges(edges)


def circle(cu, cv, r, plane="XY", at=0.0) -> "Wire":
    put = PLANES[plane]
    return cq.Wire.makeCircle(float(r), cq.Vector(*put(cu, cv, at)), cq.Vector(*put(0, 0, 1)))


def prism(outline, length, plane="XY", at=0.0, holes=()) -> "Shape":
    """An outline pushed along the axis its plane leaves out, from ``at`` to ``at + length``. A ready-made wire is one drawn at 0."""
    lift = cq.Vector(*PLANES[plane](0, 0, at))
    outer, *inner = [o.translate(lift) if isinstance(o, cq.Wire) else wire(o, plane, at) for o in (outline, *holes)]
    return cq.Solid.extrudeLinear(outer, inner, cq.Vector(*PLANES[plane](0, 0, length)))


def ribbon(path, thick, plane="XY", at=0.0, round_ends=True) -> "Wire":
    """The outline of a bent strip: ``path`` is its centre line, ``(u, v[, bend radius])``, and ``thick`` its thickness. Both faces of every
    bend are concentric arcs, so the strip keeps its thickness all along."""
    put, half = PLANES[plane], thick / 2
    pts = [tuple(map(float, p)) for p in path]
    sides = {1: [], -1: []}                      # each: ("line", a, b) or ("arc", a, m, b)
    here = pts[0][:2]
    for i in range(1, len(pts)):
        p = pts[i]
        arc = _corner(pts[i - 1], p, pts[i + 1], p[2]) if i < len(pts) - 1 and len(p) > 2 else None
        to = arc[0] if arc else p[:2]
        dx, dy = to[0] - here[0], to[1] - here[1]
        size = math.hypot(dx, dy)
        if size > 1e-6:
            nx, ny = -dy / size, dx / size
            for side in (1, -1):
                sides[side].append(("line", (here[0] + nx * half * side, here[1] + ny * half * side), (to[0] + nx * half * side, to[1] + ny * half * side)))
        if arc:
            a, m, b = arc
            d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]))
            ux = ((a[0] ** 2 + a[1] ** 2) * (m[1] - b[1]) + (m[0] ** 2 + m[1] ** 2) * (b[1] - a[1]) + (b[0] ** 2 + b[1] ** 2) * (a[1] - m[1])) / d
            uy = ((a[0] ** 2 + a[1] ** 2) * (b[0] - m[0]) + (m[0] ** 2 + m[1] ** 2) * (a[0] - b[0]) + (b[0] ** 2 + b[1] ** 2) * (m[0] - a[0])) / d
            radius = math.hypot(a[0] - ux, a[1] - uy)
            left = (b[0] - a[0]) * (uy - a[1]) - (b[1] - a[1]) * (ux - a[0]) > 0     # the centre is on the left of the way
            for side in (1, -1):
                grown = radius - half * side if left else radius + half * side
                grown = max(grown, 0.05)
                sides[side].append(("arc", *[(ux + (q[0] - ux) * grown / radius, uy + (q[1] - uy) * grown / radius) for q in (a, m, b)]))
            here = b
        else:
            here = to
    edges = []

    def add(piece):
        points = [cq.Vector(*put(q[0], q[1], at)) for q in piece[1:]]
        if (points[-1] - points[0]).Length < 1e-6:
            return
        edges.append(cq.Edge.makeLine(*points) if piece[0] == "line" else cq.Edge.makeThreePointArc(*points))

    def cap(a, b, along):
        if round_ends:
            add(("arc", a, ((a[0] + b[0]) / 2 + along[0] * half, (a[1] + b[1]) / 2 + along[1] * half), b))
        else:
            add(("line", a, b))

    def way(piece):
        a, b = piece[1], piece[-1]
        if piece[0] == "arc":
            a = piece[2]
        size = math.hypot(b[0] - a[0], b[1] - a[1])
        return ((b[0] - a[0]) / size, (b[1] - a[1]) / size)

    for piece in sides[1]:
        add(piece)
    end = way(sides[1][-1]) if sides[1][-1][0] == "line" else way(("line", pts[-2][:2], pts[-1][:2]))
    cap(sides[1][-1][-1], sides[-1][-1][-1], end)
    for piece in reversed(sides[-1]):
        add((piece[0], *reversed(piece[1:])))
    start = way(("line", pts[1][:2], pts[0][:2]))
    cap(sides[-1][0][1], sides[1][0][1], start)
    return cq.Wire.assembleEdges(edges)


def rect(u0, u1, v0, v1, r=0.0):
    r = max(0.0, min(r, abs(u1 - u0) / 2 - 1e-3, abs(v1 - v0) / 2 - 1e-3))
    return [(u0, v0, r), (u1, v0, r), (u1, v1, r), (u0, v1, r)]


def slab(x0, x1, y0, y1, z0, z1, r=0.0, axis="z") -> "Shape":
    """A box; ``r`` rounds the four edges parallel to ``axis``."""
    if axis == "z":
        return prism(rect(x0, x1, y0, y1, r), z1 - z0, "XY", z0)
    if axis == "y":
        return prism(rect(x0, x1, z0, z1, r), y1 - y0, "XZ", y0)
    return prism(rect(y0, y1, z0, z1, r), x1 - x0, "YZ", x0)


def rod(r, h, base=(0, 0, 0), axis=(0, 0, 1)) -> "Shape":
    return cq.Solid.makeCylinder(float(r), float(h), cq.Vector(*base), cq.Vector(*axis))


def cone(r1, r2, h, base=(0, 0, 0), axis=(0, 0, 1)) -> "Shape":
    if abs(r1 - r2) < 1e-6:
        return rod(r1, h, base, axis)
    return cq.Solid.makeCone(float(r1), float(r2), float(h), cq.Vector(*base), cq.Vector(*axis))


def tube(r_out, r_in, h, base=(0, 0, 0), axis=(0, 0, 1)) -> "Shape":
    a = cq.Vector(*axis).normalized()
    return rod(r_out, h, base, axis).cut(rod(r_in, h + 2.0, (cq.Vector(*base) - a).toTuple(), axis))


def turned(points, at=(0, 0)) -> "Shape":
    """An outline of ``(radius, height[, corner radius])`` turned about the vertical axis through ``at``."""
    solid = cq.Solid.revolve(wire(points, "XZ", 0.0), [], 360.0, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    return solid.translate(cq.Vector(at[0], at[1], 0)) if tuple(at) != (0, 0) else solid


def hexagon(across, h, base=(0, 0, 0), turned_by=0.0) -> "Shape":
    r = across / math.sqrt(3)
    return prism([(base[0] + r * math.cos(math.radians(60 * i + turned_by)), base[1] + r * math.sin(math.radians(60 * i + turned_by))) for i in range(6)],
                 h, "XY", base[2])


def arc_points(cx, cy, r, a0, a1, step=8.0):
    """Points along an arc in degrees, for outlines that need one."""
    count = max(2, int(abs(a1 - a0) / step) + 1)
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / count)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / count))) for i in range(count + 1)]


def sector(r, a0, a1, h, z0=0.0, centre=(0, 0), r0=0.0) -> "Shape":
    """A slice of a disc, or of a ring, between two angles in degrees."""
    pts = arc_points(*centre, r, a0, a1, 6.0)
    pts += arc_points(*centre, r0, a1, a0, 6.0) if r0 > 0 else [centre]
    return prism(pts, h, "XY", z0)


# ---------------------------------------------------------------------------------------------------- joining
def _flat(items):
    for item in items:
        if isinstance(item, (list, tuple)):
            yield from _flat(item)
        elif item is not None:
            yield item


def join(*shapes) -> "Shape":
    """One body out of several, with the faces that continue each other merged."""
    shapes = list(_flat(shapes))
    return shapes[0] if len(shapes) == 1 else shapes[0].fuse(*shapes[1:]).clean()


def take(base, *cutters) -> "Shape":
    cutters = list(_flat(cutters))
    return base.cut(*cutters).clean() if cutters else base


def common(a, b) -> "Shape":
    return a.intersect(b).clean()


def move(shape, x=0.0, y=0.0, z=0.0) -> "Shape":
    return shape.translate(cq.Vector(x, y, z))


def turn(shape, degrees, axis=(0, 0, 1), about=(0, 0, 0)) -> "Shape":
    return shape.rotate(cq.Vector(*about), cq.Vector(*about) + cq.Vector(*axis), degrees)


def flip(shape, plane="YZ") -> "Shape":
    return shape.mirror(plane)


def soften(shape, r, pick, chamfer=False) -> "Shape":
    """Round (or chamfer) the edges ``pick(centre, direction, edge)`` chooses. If the kernel refuses, a smaller radius is tried and in the
    end the edge stays sharp: a part with a sharp edge is a part, an error is not."""
    chosen = []
    for edge in shape.Edges():
        try:
            c, d = edge.Center(), edge.tangentAt(0.5)
        except Exception:  # noqa: BLE001 - a degenerate edge (the tip of a cone) has no tangent
            continue
        if pick((c.x, c.y, c.z), (abs(d.x), abs(d.y), abs(d.z)), edge):
            chosen.append(edge)
    if not chosen or r <= 0.05:
        return shape
    volume = shape.Volume()
    for factor in (1.0, 0.7, 0.45, 0.25):
        try:
            done = shape.chamfer(r * factor, None, chosen) if chamfer else shape.fillet(r * factor, chosen)
            if done.isValid() and 0 < done.Volume() and abs(done.Volume() - volume) < 0.3 * volume:
                return done
        except Exception:  # noqa: BLE001 - the kernel raises its own types
            continue
    return shape


def lying_at(z, tol=1e-3):
    """Picks the edges that lie flat at a height."""
    def pick(c, _d, edge):
        if abs(c[2] - z) > tol:
            return False
        box = edge.BoundingBox()
        return abs(box.zmax - z) < 0.02 and abs(box.zmin - z) < 0.02
    return pick


# ---------------------------------------------------------------------------------------------------- numbers in relief
SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g"}


def digits(text, x, y, z, height=6.0, depth=0.6, stroke=1.0):
    """A number in seven-segment figures lying at height z: no font to install, and it reads well at 0.4 mm. Returns (shapes, width)."""
    w, h, s = height * 0.52, height, stroke
    half, out, at = h / 2, [], x
    boxes = {"a": (0, w, h - s, h), "g": (0, w, half - s / 2, half + s / 2), "d": (0, w, 0, s), "f": (0, s, half - s / 2, h), "e": (0, s, 0, half + s / 2),
             "b": (w - s, w, half - s / 2, h), "c": (w - s, w, 0, half + s / 2)}
    for char in str(text):
        if char in ".,":
            out.append(slab(at, at + s * 1.2, y, y + s * 1.2, z, z + depth))
            at += s * 2.1
            continue
        lit = SEGMENTS.get(char, "")
        if char == "1":
            at -= w - s
        for name in lit:
            u0, u1, v0, v1 = boxes[name]
            out.append(slab(at + u0, at + u1, y + v0, y + v1, z, z + depth))
        at += w + s * 1.1
    return out, at - x - s * 1.1


# ---------------------------------------------------------------------------------------------------- threads
def thread(r_root, r_crest, pitch, length, z0=0.0, starts=1) -> "Shape":
    """The ridge of a screw thread that prints without support (a trapezoid with 45 degree flanks), a little sunk into its core so that
    ``join`` welds them. With ``r_crest < r_root`` it is the ridge of a nut. Its ends run out inside ``length``."""
    out, inwards = [], r_crest < r_root
    depth, sink = abs(r_crest - r_root), 0.2
    tip = max(0.35, pitch * 0.24)
    foot = min(pitch * 0.9, tip + 2 * (depth + sink) * 0.62)
    r0 = r_root + sink if inwards else r_root - sink
    lead = pitch * starts
    run = max(lead * 0.6, length - foot)
    for i in range(starts):
        helix = cq.Wire.makeHelix(lead, run, r_root)
        profile = cq.Wire.makePolygon([cq.Vector(r0, 0, -foot / 2), cq.Vector(r_crest, 0, -tip / 2), cq.Vector(r_crest, 0, tip / 2), cq.Vector(r0, 0, foot / 2)], close=True)
        ridge = cq.Solid.sweep(profile, [], helix, True, True)
        out.append(turn(move(ridge, z=z0 + foot / 2), 360.0 * i / starts))
    return out[0] if len(out) == 1 else out[0].fuse(*out[1:])


# ---------------------------------------------------------------------------------------------------- what a piece says about itself
@dataclass
class Body:
    name: str
    shape: "Shape"
    es: str
    en: str
    down: tuple = (0, 0, -1)          # the side that goes on the bed
    apart: tuple = (0, 0, 0)          # where it goes in the exploded view
    copies: int = 1


@dataclass
class Made:
    """The result of a recipe: its bodies where they are used, and everything drawn or computed over them."""
    bodies: list = field(default_factory=list)
    dims: list = field(default_factory=list)
    critical: list = field(default_factory=list)
    held: list = field(default_factory=list)
    loads: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    hardware: list = field(default_factory=list)
    ghosts: list = field(default_factory=list)
    facts: dict = field(default_factory=dict)


class Kit:
    """What a recipe receives: the material and the nozzle turned into millimetres, and the place to leave its result."""

    def __init__(self, setup, clearance):
        self.setup = setup
        self.nozzle, self.layer = float(setup["nozzle"]), float(setup["layer"])
        self.line = round(self.nozzle * 1.05, 3)
        self._clearance = clearance               # callable(kind) -> mm per side
        self.used = {}
        self.made = Made()

    # ---- millimetres that depend on the printer
    def walls(self, n) -> float:
        """The thickness of ``n`` printed lines."""
        return round(n * self.line, 2)

    def gap(self, kind: str) -> float:
        """Clearance per side: press, snug, slide, loose or hinge."""
        value = float(self._clearance(kind))
        self.used[kind] = value
        return value

    def hole(self, d) -> float:
        """The diameter to draw so that a hole prints at ``d``: small holes close a little."""
        return d + max(0.0, 0.22 * self.nozzle / 0.4 - 0.004 * d)

    # ---- hardware
    def screw(self, size, at, axis, length, sunk=0.0, countersunk=True) -> "Shape":
        """The hole of a wood screw. ``at`` is on the outer face and ``axis`` goes into the material; ``sunk`` buries the head."""
        head, _tall = SCREWS[float(size)]
        a, p = cq.Vector(*axis).normalized(), cq.Vector(*at)
        r = self.hole(size + 0.5) / 2
        body = rod(r, length + 2, (p - a).toTuple(), a.toTuple())
        if not countersunk:
            return body
        top = (head + 0.6) / 2
        return body.fuse(cone(top, r, top - r, (p + a * sunk).toTuple(), a.toTuple()), rod(top, 1.0 + sunk, (p - a).toTuple(), a.toTuple()))

    def keyhole(self, size, x, z, depth) -> "Shape":
        """A keyhole in a back plate: the head of the screw goes in below and the part hangs from the neck, with the head hidden."""
        head, tall = SCREWS[float(size)]
        neck, wide, drop = self.hole(size + 0.6) / 2, (head + 1.4) / 2, head + 2.0
        return join(rod(wide, depth + 2, (x, 1, z - drop), (0, -1, 0)), slab(x - neck, x + neck, -depth - 1, 1, z - drop, z), rod(neck, depth + 2, (x, 1, z), (0, -1, 0)))

    # ---- what is written over the part
    def body(self, name, shape, es, en, down=(0, 0, -1), apart=(0, 0, 0), copies=1):
        self.made.bodies.append(Body(name, shape, es, en, tuple(down), tuple(apart), copies))
        return shape

    def dim(self, param, a, b, out=(0, 0, 1), gap=8.0, both=False, kind="linear", scale=1.0, body=None):
        """A dimension over the part between two points, moved ``gap`` along ``out`` to stay clear of it. ``both``: the part grows to both sides
        when it changes; ``scale``: how many millimetres of the parameter are one of the drawing."""
        self.made.dims.append({"param": param, "a": [float(v) for v in a], "b": [float(v) for v in b], "out": [float(v) for v in out], "gap": float(gap),
                               "both": bool(both), "kind": kind, "scale": float(scale), "body": body})

    def hold(self, x0, x1, y0, y1, z0, z1, body=None):
        self.made.held.append({"box": [float(v) for v in (x0, x1, y0, y1, z0, z1)], "body": body})

    def load(self, x0, x1, y0, y1, z0, z1, direction, kg, es, en, body=None, brief=False):
        """Weight or force on a zone. ``brief``: a pull or a push now and then, not a weight that stays."""
        self.made.loads.append({"brief": brief, "box": [float(v) for v in (x0, x1, y0, y1, z0, z1)], "direction": [float(v) for v in direction], "kg": float(kg), "es": es, "en": en, "body": body})

    def must_fit(self, key, kind, box, es, en, body, against=None):
        """The zone that decides whether the part works: the fit test prints only that. ``body`` carries the clearance; ``against`` is the other
        body of the part, or None when it goes into something that already exists."""
        self.made.critical.append({"id": key, "kind": kind, "box": [float(v) for v in box], "es": es, "en": en, "body": body, "against": against})

    def note(self, es, en):
        self.made.notes.append({"es": es, "en": en})

    def needs(self, es, en, count=1):
        self.made.hardware.append({"es": es, "en": en, "count": int(count)})

    def ghost(self, shape):
        """Something that is not printed, drawn as a shadow to see the use: the router on its shelf, the tube in its clip."""
        self.made.ghosts.extend(_flat([shape]))
