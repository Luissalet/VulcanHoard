"""Organisers: drawer dividers and trays, the 42 mm grid, and racks for round things."""
from __future__ import annotations

import math

from ..catalog import count, choice, mm, recipe, yes
from ..kit import cq, METRIC, join, move, need, prism, rect, rod, slab, soften, take, turn, wire


def _strip(length, height, t, notches, wide, from_top, z=0.0):
    """A divider lying in XZ, with half-height notches to cross the others."""
    pts = [(0, 0), (length, 0), (length, height), (0, height)]
    shape = prism([(0, 0, 0.6), (length, 0, 0.6), (length, height, 2.5), (0, height, 2.5)], t, "XZ", -t / 2)
    cuts = []
    for at in notches:
        lead = 0.7                                                       # a mouth, so that they find each other
        if from_top:
            cuts.append(prism([(at - wide / 2, height / 2 - 0.15), (at + wide / 2, height / 2 - 0.15), (at + wide / 2, height - 1.2), (at + wide / 2 + lead, height + 0.1), (at - wide / 2 - lead, height + 0.1), (at - wide / 2, height - 1.2)], t + 2, "XZ", -t / 2 - 1))
        else:
            cuts.append(prism([(at - wide / 2 - lead, -0.1), (at + wide / 2 + lead, -0.1), (at + wide / 2, 1.2), (at + wide / 2, height / 2 + 0.15), (at - wide / 2, height / 2 + 0.15), (at - wide / 2, 1.2)], t + 2, "XZ", -t / 2 - 1))
    return move(take(shape, *cuts), z=z) if pts else shape


def _split(shape, length, limit, t, height, notches, gap):
    """A strip longer than the bed, in two or more parts with a dovetail that locks them in the plane."""
    n = math.ceil(length / limit)
    if n <= 1:
        return [shape]
    seams = []
    for i in range(1, n):
        at = length * i / n
        close = min(notches, key=lambda q: abs(q - at), default=None)
        if close is not None and abs(close - at) < 14:                   # never through a crossing
            at = close + (15 if at >= close else -15)
        seams.append(at)
    out, rest = [], shape
    for at in seams:
        neck, wide, long_ = height * 0.22, height * 0.36, min(11, height * 0.35)

        def tail(extra):
            m = height * (0.5)
            return prism([(at - 0.01, m - neck / 2 - extra), (at + long_ + extra, m - wide / 2 - extra), (at + long_ + extra, m + wide / 2 + extra), (at - 0.01, m + neck / 2 + extra)], t + 2, "XZ", -t / 2 - 1)

        far = slab(at, length + 5, -t, t, -5, height + 5)
        near = slab(-5, at, -t, t, -5, height + 5)
        out.append(join(take(rest, far), rest.intersect(tail(0.0))))
        rest = take(rest, near, tail(gap))
    return [*out, rest]


@recipe("drawer_divider", "organizers", "Separador de cajón", "Drawer divider",
        "separador de cajón, separador cajón, separador cajon, separadores de cajón, dividir cajón, divisor, cubertero, calcetines, rejilla cajón, drawer divider, drawer organizer, drawer organiser",
        [mm("width", 300, 30, 900, "Ancho del cajón por dentro", "Inner width of the drawer", "ancho anchura width"), mm("depth", 200, 30, 900, "Fondo del cajón por dentro", "Inner depth of the drawer", "fondo largo profundidad depth"), mm("height", 50, 10, 200, "Alto", "Height", "alto altura height"),
         count("cols", 3, 1, 12, "Huecos a lo ancho", "Cells across", "huecos columnas compartimentos cells columns"), count("rows", 2, 1, 12, "Huecos a lo largo", "Cells along", "filas rows"), mm("thick", 1.8, 0.8, 6, "Grosor", "Thickness", "grosor thick", step=0.1)],
        ask=[("size", "¿Cuánto mide el cajón por dentro? Ancho, fondo y alto", "How big is the drawer inside? Width, depth and height", ("width", "depth", "height")), ("cells", "¿Cuántos huecos a lo ancho y a lo largo?", "How many cells across and along?", ("cols", "rows"))],
        order=("width", "depth", "height"), stronger=("thick",), sample={"width": 180, "depth": 140, "height": 40})
def drawer_divider(k, v):
    t, h, g = v.thick, v.height, k.gap("slide")
    play = k.gap("loose") + 0.3                                          # with the walls of the drawer
    lx, ly = v.width - 2 * play, v.depth - 2 * play
    need(v.cols > 1 or v.rows > 1, "Con un solo hueco no hay nada que separar", "One cell needs no divider", "cols")
    limit = max(v_ for v_ in k.setup["bed"][:2]) - 10
    xs = [v.width * i / v.cols - play for i in range(1, v.cols)]
    ys = [v.depth * i / v.rows - play for i in range(1, v.rows)]
    if not ys or not xs:                                                 # a single wall needs feet to stand
        length, cuts, along_y = (ly, xs, True) if xs else (lx, ys, False)
        for i, at in enumerate(cuts):
            foot = min(34, 0.7 * h)
            wall = join(prism([(0, 0), (length, 0), (length, h, 3), (0, h, 3)], t, "XZ", -t / 2), *[slab(s, s + t, -foot / 2, foot / 2, 0, h * 0.8, 0) for s in (0, length - t)], slab(0, length, -foot / 2.6, foot / 2.6, 0, max(1.0, t * 0.7)))
            wall = move(turn(wall, 90), x=at, y=0) if along_y else move(wall, y=at)
            k.body(f"wall{i + 1}", wall, "Separador", "Divider")
    else:
        for name, length, notches, spots, top, es, en in (("across", lx, xs, ys, True, "Separador a lo ancho", "Divider across"), ("along", ly, ys, xs, False, "Separador a lo largo", "Divider along")):
            strip = _strip(length, h, t, notches, t + 2 * g, top)
            for j, part in enumerate(_split(strip, length, limit, t, h, notches, k.gap("snug"))):
                placed = move(part, y=spots[0]) if name == "across" else move(turn(part, 90), x=spots[0])
                k.body(name if j == 0 else f"{name}_{j + 1}", placed, es, en, down=(0, 1, 0) if name == "across" else (1, 0, 0), apart=(0, 0, h * 0.8 if name == "along" else 0), copies=len(spots))
        first = (xs[0], ys[0])
        k.must_fit("cross", "slide", (first[0] - 9, first[0] + 9, first[1] - 9, first[1] + 9, h / 2 - 8, h / 2 + 8), "Cruce de los separadores", "Crossing of the dividers", "along", "across")
        for name, spots in (("across", ys), ("along", xs)):              # the repeated ones, drawn where they go
            k.made.ghosts += [move(b.shape, **({"y": s - spots[0]} if name == "across" else {"x": s - spots[0]})) for b in k.made.bodies if b.name.startswith(name) for s in spots[1:]]
    k.dim("width", (-play, 0, 0), (lx + play, 0, 0), out=(0, -1, 0), gap=14)
    k.dim("depth", (lx, -play, 0), (lx, ly + play, 0), out=(1, 0, 0), gap=14)
    k.dim("height", (0, ys[0] if ys else 0, 0), (0, ys[0] if ys else 0, h), out=(-1, 0, 0), gap=10)


@recipe("drawer_tray", "organizers", "Bandeja con compartimentos", "Tray with compartments",
        "bandeja, organizador, organizador de cajón, organizador con compartimentos, cubeta, bandeja para tornillos, tornillero, joyero, cubiertos, tray, organizer tray, sorting tray",
        [mm("width", 120, 20, 400, "Ancho", "Width", "ancho anchura largo width"), mm("depth", 80, 20, 400, "Fondo", "Depth", "fondo profundidad depth"), mm("height", 30, 6, 200, "Alto", "Height", "alto altura height"), count("cols", 3, 1, 12, "Compartimentos a lo ancho", "Compartments across", "compartimentos huecos columnas compartments"),
         count("rows", 1, 1, 12, "Compartimentos a lo largo", "Compartments along", "filas rows"), mm("wall", 1.4, 0.8, 6, "Pared", "Wall", "pared wall", step=0.1), yes("scoop", True, "Fondo curvo para coger piezas", "Scooped front", "curvo cuchara scoop", detail=True)],
        ask=[("size", "¿Cuánto espacio tiene? Ancho, fondo y alto", "How much room is there? Width, depth and height", ("width", "depth", "height")), ("cells", "¿Cuántos compartimentos a lo ancho y a lo largo?", "How many compartments across and along?", ("cols", "rows"))],
        order=("width", "depth", "height"), stronger=("wall",))
def drawer_tray(k, v):
    c, w, h = k.gap("loose"), v.wall, v.height
    x, y = v.width / 2 - c, v.depth / 2 - c
    floor = max(1.2, w * 0.8)
    body = soften(slab(-x, x, -y, y, 0, h, 3.5), 0.8, lambda p, d, e: abs(p[2]) < 0.01, chamfer=True)
    cw, cd = (2 * x - w * (v.cols + 1)) / v.cols, (2 * y - w * (v.rows + 1)) / v.rows
    need(cw > 5 and cd > 5, "Salen compartimentos de menos de 5 mm", "The compartments come out under 5 mm", "cols" if cw <= 5 else "rows")
    r = min(2.4, cw * 0.3, cd * 0.3)
    bend = min(h * 0.55, cd * 0.45, 14) if v.scoop else 0
    if bend > 3:
        cell = prism([(0, floor, bend), (cd, floor, 1.2), (cd, h + 1), (0, h + 1)], cw, "YZ", 0)
        cell = soften(cell, r, lambda p, d, e: d[2] > 0.99)
    else:
        cell = soften(slab(0, cw, 0, cd, floor, h + 1, r), 1.2, lambda p, d, e: abs(p[2] - floor) < 0.01)
    k.body("main", take(body, *[move(cell, x=-x + w + i * (cw + w), y=-y + w + j * (cd + w)) for i in range(v.cols) for j in range(v.rows)]), "Bandeja", "Tray")
    k.dim("width", (-v.width / 2, -y, 0), (v.width / 2, -y, 0), out=(0, -1, 0), gap=12, both=True)
    k.dim("depth", (x, -v.depth / 2, 0), (x, v.depth / 2, 0), out=(1, 0, 0), gap=12, both=True)
    k.dim("height", (-x, -y, 0), (-x, -y, h), out=(-1, 0, 0), gap=10)
    k.dim("wall", (-x, -y, h), (-x + w, -y, h), out=(0, 0, 1), gap=8)


def _loft(sizes):
    """A stack of rounded rectangles ``(half x, half y, radius, z)`` joined with straight sides."""
    parts = []
    for a, b in zip(sizes, sizes[1:]):
        rings = [wire(rect(-s[0], s[0], -s[1], s[1], s[2]), "XY", s[3]) for s in (a, b)]
        parts.append(cq.Solid.makeLoft(rings, True))
    return join(*parts)


@recipe("grid_base", "organizers", "Base de rejilla de 42 mm", "42 mm grid base",
        "base de rejilla, base rejilla, rejilla 42, gridfinity base, base gridfinity, rejilla para cajón, cajón con rejilla, grid base, baseplate",
        [count("cols", 4, 1, 10, "Casillas a lo ancho", "Cells across", "ancho columnas casillas cells"), count("rows", 3, 1, 10, "Casillas a lo largo", "Cells along", "largo filas fondo rows"), mm("space_x", 0, 0, 900, "Ancho del cajón", "Drawer width", "cajón drawer", detail=True), mm("space_y", 0, 0, 900, "Fondo del cajón", "Drawer depth", detail=True),
         yes("magnets", False, "Hueco para imanes de 6 × 2", "Room for 6 × 2 magnets", "imanes imán magnets")],
        ask=[("cells", "¿Cuántas casillas de 42 mm, a lo ancho y a lo largo?", "How many 42 mm cells, across and along?", ("cols", "rows"))], order=("space_x", "space_y"), sample={"cols": 3, "rows": 2})
def grid_base(k, v):
    cols, rows = v.cols, v.rows
    if v.space_x > 0:
        cols = max(1, int(v.space_x // 42))
    if v.space_y > 0:
        rows = max(1, int(v.space_y // 42))
    x, y = max(cols * 42, v.space_x - 0.6 if v.space_x else 0) / 2, max(rows * 42, v.space_y - 0.6 if v.space_y else 0) / 2
    under = 2.6 if v.magnets else 0.0
    h = 4.65 + under
    plate = slab(-x, x, -y, y, 0, h, 4.0)
    cell = _loft([(18.15, 18.15, 1.15, under), (18.85, 18.85, 1.85, under + 0.7), (18.85, 18.85, 1.85, under + 2.5), (21.0 - 0.01, 21.0 - 0.01, 4.0, under + 4.65), (21.0 - 0.01, 21.0 - 0.01, 4.0, under + 5)])
    cell = join(cell, slab(-18.1, 18.1, -18.1, 18.1, under - 0.01, under + 0.3, 1.1)) if under else join(cell, slab(-18.1, 18.1, -18.1, 18.1, -1, 0.3, 1.1))
    if v.magnets:
        cell = join(cell, *[rod(3.1, 2.3, (a * 13, b * 13, under - 2.2)) for a in (1, -1) for b in (1, -1)], slab(-9, 9, -9, 9, -1, under + 0.1, 3))
        k.needs("Imán de 6 × 2 mm", "6 × 2 mm magnet", 4 * cols * rows)
    cells = [move(cell, x=(i - (cols - 1) / 2) * 42, y=(j - (rows - 1) / 2) * 42) for i in range(cols) for j in range(rows)]
    k.body("main", take(plate, *cells), "Base", "Base")
    k.dim("cols", (-21 * cols, -y, 0), (21 * cols, -y, 0), out=(0, -1, 0), gap=12, both=True, scale=1 / 42, kind="count")
    k.dim("rows", (x, -21 * rows, 0), (x, 21 * rows, 0), out=(1, 0, 0), gap=12, both=True, scale=1 / 42, kind="count")


@recipe("grid_bin", "organizers", "Cubeta para rejilla de 42 mm", "Bin for the 42 mm grid",
        "cubeta de rejilla, cubeta rejilla, cubeta gridfinity, gridfinity, caja gridfinity, módulo gridfinity, grid bin, gridfinity bin",
        [count("cols", 2, 1, 6, "Casillas a lo ancho", "Cells across", "ancho columnas casillas"), count("rows", 1, 1, 6, "Casillas a lo largo", "Cells along", "largo filas fondo"), count("units", 4, 2, 20, "Alto en unidades de 7 mm", "Height in 7 mm units", "alto altura unidades height units"), count("parts", 2, 1, 10, "Compartimentos", "Compartments", "compartimentos huecos divisiones"),
         mm("wall", 1.2, 0.8, 4, "Pared", "Wall", step=0.1, detail=True), yes("label", True, "Repisa para la etiqueta", "Label shelf", "etiqueta label"), yes("scoop", True, "Fondo curvo para coger piezas", "Scooped front", "curvo scoop", detail=True)],
        ask=[("cells", "¿Cuántas casillas ocupa, a lo ancho y a lo largo?", "How many cells, across and along?", ("cols", "rows")), ("parts", "¿Cuántos compartimentos?", "How many compartments?", ("parts",)), ("units", "¿Qué alto, en unidades de 7 mm?", "How high, in 7 mm units?", ("units",))],
        order=("cols", "rows", "units"))
def grid_bin(k, v):
    x, y, h, w = v.cols * 21 - 0.25, v.rows * 21 - 0.25, v.units * 7.0, v.wall
    foot = _loft([(17.8, 17.8, 0.8, 0), (18.6, 18.6, 1.6, 0.8), (18.6, 18.6, 1.6, 2.6), (20.75, 20.75, 3.75, 4.75)])
    feet = [move(foot, x=(i - (v.cols - 1) / 2) * 42, y=(j - (v.rows - 1) / 2) * 42) for i in range(v.cols) for j in range(v.rows)]
    body = join(*feet, slab(-x, x, -y, y, 4.74, h, 3.75))
    floor, n = 6.0, v.parts
    cw, cd = (2 * x - w * (n + 1)) / n, 2 * y - 2 * w
    need(cw > 6, "Salen compartimentos de menos de 6 mm", "The compartments come out under 6 mm", "parts")
    bend = min(h * 0.4, 12) if v.scoop else 1.2
    cell = soften(prism([(0, floor, bend), (cd, floor, 1.2), (cd, h + 1), (0, h + 1)], cw, "YZ", 0), min(2.6, cw * 0.3), lambda p, d, e: d[2] > 0.99)
    body = take(body, *[move(cell, x=-x + w + i * (cw + w), y=-y + w) for i in range(n)])
    if v.label and h > 18:
        deep = min(12, cd * 0.35)
        body = join(body, prism([(y - w + 0.1, h - 1.2 - deep - 0.6), (y - w + 0.1, h), (y - w - deep, h), (y - w - deep, h - 1.2)], 2 * x - 2 * w, "YZ", -x + w))
    k.body("main", body, "Cubeta", "Bin")
    k.dim("cols", (-21 * v.cols, -y, 0), (21 * v.cols, -y, 0), out=(0, -1, 0), gap=12, both=True, scale=1 / 42, kind="count")
    k.dim("rows", (x, -21 * v.rows, 0), (x, 21 * v.rows, 0), out=(1, 0, 0), gap=12, both=True, scale=1 / 42, kind="count")
    k.dim("units", (-x, -y, 0), (-x, -y, h), out=(-1, 0, 0), gap=10, scale=1 / 7, kind="count")


@recipe("cell_rack", "organizers", "Soporte de pilas, botes o brocas", "Rack for batteries, jars or bits",
        "soporte de pilas, organizador de pilas, pilas aa, pilas aaa, 18650, soporte de brocas, brocas, fresas, puntas, especias, botes de pintura, pintura, tubos, rotuladores, lápices, tinteros, battery holder, batteries, aa batteries, battery organizer, bit holder, drill bits, spice rack, paint rack",
        [mm("diameter", 14.8, 2, 120, "Diámetro de cada uno", "Diameter of each", "diámetro diametro ø diameter", step=0.1), count("cols", 5, 1, 24, "A lo ancho", "Across", "ancho columnas columns"), count("rows", 2, 1, 16, "A lo largo", "Along", "filas fondo rows"),
         mm("deep", lambda v: min(45, max(12, v.diameter * 1.4)), 3, 160, "Cuánto entra", "How deep they go", "entra profundidad fondo alto deep"), choice("pattern", "honey", [("honey", "Al tresbolillo", "Staggered", "tresbolillo panal"), ("square", "En cuadrícula", "Square", "cuadrícula square")], "Reparto", "Layout", detail=True), mm("wall", 1.6, 0.8, 12, "Entre huecos", "Between holes", step=0.1), mm("floor", 1.6, 0.8, 10, "Suelo", "Floor", step=0.1, detail=True)],
        ask=[("diameter", "¿Qué diámetro tienen?", "What is their diameter?", ("diameter",)), ("cells", "¿Cuántos caben a lo ancho y a lo largo?", "How many across and along?", ("cols", "rows"))],
        order=("diameter", "deep"), stronger=("wall",))
def cell_rack(k, v):
    d = v.diameter + 2 * k.gap("slide")
    pitch, w = d + v.wall, max(2.0, v.wall)
    honey = v.pattern == "honey" and v.rows > 1
    row = pitch * (math.sqrt(3) / 2 if honey else 1)
    x = ((v.cols - 1) * pitch + (pitch / 2 if honey else 0) + d) / 2 + w
    y = ((v.rows - 1) * row + d) / 2 + w
    h = v.deep + v.floor
    block = soften(slab(-x, x, -y, y, 0, h, min(d / 2 + w, 9)), 0.8, lambda p, q, e: abs(p[2]) < 0.01 or abs(p[2] - h) < 0.01, chamfer=True)
    spots = [(-x + w + d / 2 + i * pitch + (pitch / 2 if honey and j % 2 else 0), -y + w + d / 2 + j * row) for j in range(v.rows) for i in range(v.cols)]
    k.body("main", take(block, *[rod(d / 2, h, (px, py, v.floor)) for px, py in spots]), "Soporte", "Rack")
    px, py = spots[0]
    k.dim("diameter", (px - v.diameter / 2, py, h), (px + v.diameter / 2, py, h), out=(0, 0, 1), gap=10, both=True, kind="diameter")
    k.dim("deep", (x, -y, v.floor), (x, -y, h), out=(1, 0, 0), gap=10)
    if v.cols > 1:
        k.dim("cols", (-x, -y, 0), (x, -y, 0), out=(0, -1, 0), gap=12, both=True, scale=1 / pitch, kind="count")
    if v.rows > 1:
        k.dim("rows", (-x, -y, 0), (-x, y, 0), out=(-1, 0, 0), gap=12, both=True, scale=1 / row, kind="count")
    k.must_fit("cell", "slide", (px - d / 2 - w - 1, px + d / 2 + v.wall / 2, py - d / 2 - w - 1, py + d / 2 + v.wall / 2, h - 5, h), "Hueco", "Hole", "main")
