"""Hinges that print already assembled, clips for cables and clips for the edge of a board."""
from __future__ import annotations

import math

from ..catalog import choice, count, fixing, mm, recipe, screw_size
from ..kit import cq, SCREWS, join, need, prism, rect, ribbon, rod, slab, soften, take


@recipe("hinge", "hinges", "Bisagra impresa de una pieza", "Print-in-place hinge",
        "bisagra, bisagras, charnela, gozne, bisagra de armario, tapa abatible, hinge, hinges",
        [mm("length", 50, 16, 220, "Largo", "Length", "largo longitud alto length"), mm("leaf", 24, 8, 120, "Ancho de cada pala", "Width of each leaf", "ancho pala hoja width leaf"), mm("thick", 3.2, 1.8, 10, "Grosor", "Thickness", "grosor grueso thick", step=0.1),
         count("holes", lambda v: 2 if v.length < 90 else 3, 0, 8, "Tornillos por pala", "Screws per leaf", "tornillos agujeros screws holes"), screw_size(3.0), count("knuckles", lambda v: 5 if v.length < 90 else 7, 3, 21, "Nudillos", "Knuckles", detail=True)],
        ask=[("length", "¿Qué largo de bisagra?", "How long is the hinge?", ("length",)), ("leaf", "¿Cuánto sitio tiene cada pala?", "How much room does each leaf have?", ("leaf",)), ("holes", "¿Cuántos tornillos por pala?", "How many screws per leaf?", ("holes",))],
        order=("length", "leaf", "thick"), stronger=("thick",), material="petg")
def hinge(k, v):
    c, t, l = k.gap("hinge"), v.thick, v.length
    n = v.knuckles + (v.knuckles + 1) % 2                                # an odd number: the outer ones belong to the same leaf
    pin = max(1.9, t * 0.62)
    r = max(t, pin + c + max(1.3, k.walls(3)))
    each = l / n
    need(each > 2.6 + c, "Con ese largo salen nudillos demasiado finos: pon menos", "The knuckles are too thin for that length: use fewer", "knuckles")
    up = r * 0.94                                                        # the barrel is cut a little flat so that it holds on to the bed
    away = r + c * 1.6
    head = SCREWS[v.screw][0]
    cutter = slab(-r - 1, r + 1, -1, l + 1, -r, 0)

    def knuckle(i, side):
        a, b = i * each + (c / 2 if i else 0), (i + 1) * each - (c / 2 if i < n - 1 else 0)
        arm = prism([(0, 0), (side * (away + 1), 0), (side * (away + 1), t), (side * r * 0.55, up + r * 0.80), (0, up + r * 0.9)], b - a, "XZ", a)
        return join(rod(r, b - a, (0, a, up), (0, 1, 0)), arm)

    def leaf(side):
        sheet = slab(min(side * away, side * v.leaf), max(side * away, side * v.leaf), 0, l, 0, t)
        sheet = soften(sheet, min(4, v.leaf / 5), lambda p, d, e: d[2] > 0.99 and abs(p[0]) > v.leaf - 0.1)
        if not v.holes:
            return sheet, []
        need(v.leaf - away > head + 1.5, "El tornillo no cabe en esa pala", "The screw does not fit in that leaf", "leaf")
        x, gap = side * (away + (v.leaf - away) / 2 + 0.4), l / v.holes
        return sheet, [k.screw(v.screw, (x, gap * (j + 0.5), t), (0, 0, -1), t + 1) for j in range(v.holes)]

    (sheet_a, holes_a), (sheet_b, holes_b) = leaf(1), leaf(-1)
    first = join(take(join(*[knuckle(i, 1) for i in range(0, n, 2)], sheet_a), cutter, *holes_a), rod(pin, l - 0.8, (0, 0.4, up), (0, 1, 0)))
    second = take(join(*[knuckle(i, -1) for i in range(1, n, 2)], sheet_b), cutter, *holes_b, rod(pin + c, l + 2, (0, -1, up), (0, 1, 0)))
    k.body("main", cq.Compound.makeCompound([*first.Solids(), *second.Solids()]), "Bisagra", "Hinge")
    if v.holes:
        k.needs(f"Tornillo de {v.screw:g} × 16 mm".replace(".", ","), f"{v.screw:g} × 16 mm screw", 2 * v.holes)
    k.note("Muévela con cuidado al sacarla de la cama: las primeras veces suelta las hebras", "Work it gently when it comes off the bed: the first turns free the strands")
    k.dim("length", (v.leaf, 0, 0), (v.leaf, l, 0), out=(1, 0, 0), gap=10)
    k.dim("leaf", (0, 0, 0), (v.leaf, 0, 0), out=(0, -1, 0), gap=10)
    k.dim("thick", (-v.leaf, 0, 0), (-v.leaf, 0, t), out=(-1, 0, 0), gap=8)
    k.must_fit("turn", "hinge", (-away - 9, away + 9, each * 0.35, each * 2.65, -0.1, 3 * r), "Giro de la bisagra", "How the hinge turns", "main")
    k.hold(-v.leaf, -away, 0, l, -0.6, 0.6)
    k.hold(-r, r, 0, l, 0, 2 * r)
    k.load(away, v.leaf, 0, l, t - 0.6, t + 0.6, (0, -1, 0), 3.0, "Peso de la puerta", "Weight of the door")


@recipe("cable_clip", "hinges", "Clip para cables", "Cable clip",
        "clip cable, clip para cables, sujetacables, grapa cable, sujetar cables, cables por la pared, guiar cable, cable del cargador, cable clip, cable holder, cord holder",
        [mm("diameter", 6, 1.5, 40, "Diámetro del cable", "Cable diameter", "diámetro diametro cable ø grosor diameter", step=0.1), count("cables", 1, 1, 12, "Cables", "Cables", "cables cable juntos"), fixing("adhesive", hidden=False), mm("width", 12, 4, 60, "Ancho", "Width", "ancho width"),
         mm("thick", lambda v: min(4, max(1.7, 1.3 + v.diameter * 0.06)), 1, 8, "Grosor", "Thickness", step=0.1, detail=True), screw_size(3.0, when=("fix", ("screws",))), count("copies", 4, 1, 60, "Unidades", "Units", "unidades clips")],
        ask=[("diameter", "¿Qué grosor tiene el cable?", "How thick is the cable?", ("diameter",)), ("cables", "¿Cuántos cables van juntos?", "How many cables go together?", ("cables",)), ("fix", "¿Pegado o con tornillo?", "Adhesive or screw?", ("fix",))],
        order=("diameter",), material="petg", sample={"cables": 2})
def cable_clip(k, v):
    r, t, w = v.diameter / 2 + k.gap("snug"), v.thick, v.width
    n, pitch = v.cables, 2 * r + t + max(1.2, r * 0.5)
    base = max(2.0, t)
    cz, half = base + r, math.radians(40)                                # half the opening on top
    ear = SCREWS[v.screw][0] + 6 if v.fix == "screws" else 0
    span = (n - 1) * pitch / 2
    wide = span + r + t + 1.5
    centres = [-span + i * pitch for i in range(n)]
    parts, cuts, far = [slab(-wide, wide + ear, 0, w, 0, base, 0.9, "y")], [], 2.4 * (r + t)
    for x in centres:
        parts += [rod(r + t, w, (x, 0, cz), (0, 1, 0)), prism([(x - r - t, 0.2), (x + r + t, 0.2), (x + r + t, cz), (x - r - t, cz)], w, "XZ", 0)]
        cuts += [rod(r, w + 2, (x, -1, cz), (0, 1, 0)), prism([(x, cz), (x + far * math.sin(half), cz + far * math.cos(half)), (x - far * math.sin(half), cz + far * math.cos(half))], w + 2, "XZ", -1)]
    tips = [rod(t * 0.62, w, (x + s * (r + t / 2) * math.sin(half), 0, cz + (r + t / 2) * math.cos(half)), (0, 1, 0)) for x in centres for s in (1, -1)]
    shape = join(take(join(*parts), *cuts), *tips)
    if v.fix == "screws":
        at = (wide + ear / 2 - 0.5, w / 2, base)
        need(w > SCREWS[v.screw][0] + 1.5, "El tornillo no cabe en ese ancho", "The screw does not fit in that width", "width")
        shape = take(shape, k.screw(v.screw, at, (0, 0, -1), base + 1))
        k.needs(f"Tornillo de {v.screw:g} × 20 mm".replace(".", ","), f"{v.screw:g} × 20 mm screw", v.copies)
    else:
        k.needs("Cinta de doble cara", "Double-sided tape", v.copies)
    k.body("main", shape, "Clip", "Clip", down=(0, 1, 0), copies=v.copies)
    k.ghost([rod(v.diameter / 2, w * 4, (x, -w * 1.5, cz), (0, 1, 0)) for x in centres])
    k.dim("diameter", (-span - v.diameter / 2, 0, cz), (-span + v.diameter / 2, 0, cz), out=(0, -1, 0), gap=8, both=True, kind="diameter")
    k.dim("width", (-wide, 0, 0), (-wide, w, 0), out=(-1, 0, 0), gap=8)
    k.must_fit("grip", "snug", (-span - r - t - 2, -span + r + t + 1.0, -0.1, 5, -0.1, cz + 2 * r), "Agarre del cable", "Grip on the cable", "main")


@recipe("edge_clip", "hinges", "Clip para el canto de un tablero", "Clip for the edge of a board",
        "clip canto, pinza para tablero, pinza balda, sujetar al borde, clip mesa, abrazar canto, etiqueta de balda, clip de cristal, edge clip, shelf clip, board clip",
        [mm("edge", 18, 0.8, 60, "Grosor del tablero", "Board thickness", "grosor tablero canto espesor balda cristal thickness", step=0.1), mm("depth", lambda v: max(16, v.edge * 1.1), 6, 90, "Cuánto entra", "How far it goes in", "entra fondo depth"), mm("width", 16, 5, 120, "Ancho", "Width", "ancho width"),
         mm("thick", lambda v: min(7, max(2.4, 1.8 + v.edge * 0.08)), 1.2, 12, "Grosor", "Thickness", step=0.1, detail=True), choice("extra", "none", [("none", "Nada", "Nothing", "nada"), ("hook", "Un gancho", "A hook", "gancho colgar hook"), ("cable", "Paso de cable", "Cable loop", "cable")], "Lleva además", "It also has")],
        ask=[("edge", "¿Qué grosor tiene el tablero?", "How thick is the board?", ("edge",)), ("extra", "¿Tiene que sujetar algo más?", "Does it have to hold something else?", ("extra",))],
        order=("edge", "width", "depth"), stronger=("thick",), material="petg", sample={"extra": "hook"})
def edge_clip(k, v):
    c, t, w = k.gap("snug"), v.thick, v.width
    inside, d = v.edge + 2 * c, v.depth
    pinch = min(0.9, 0.25 + v.edge * 0.03)                               # the tips close in and hold by themselves
    z0, z1, r = -t / 2, inside + t / 2, t * 0.9
    shape = prism(ribbon([(d + 3, z0 - 1.2 + pinch), (d - 2, z0 + pinch, 4), (-t / 2, z0, r), (-t / 2, z1, r), (d - 2, z1 - pinch, 4), (d + 3, z1 + 1.2 - pinch)], t, "YZ"), w, "YZ", -w / 2)
    if v.extra == "hook":
        arm = max(10, v.edge * 0.6)
        shape = join(shape, prism(ribbon([(-t / 2, z0 + t), (-t / 2, z0 - arm, arm * 0.45), (-t / 2 - arm, z0 - arm, arm * 0.45), (-t / 2 - arm, z0 - arm * 0.3)], t, "YZ"), w, "YZ", -w / 2))
        k.load(-w, w, -t - arm * 0.7, -t - arm * 0.2, z0 - arm + t / 2 - 0.6, z0 - arm + t / 2 + 1, (0, 0, -1), 1.5, "Peso colgado", "Hanging weight")
    elif v.extra == "cable":
        loop = prism(rect(-t - 9, -t * 0.4, z0 - t / 2, z0 + 9.4, 3), w, "YZ", -w / 2)
        shape = join(shape, take(loop, prism(rect(-t - 6.6, -t - 0.8, z0 + 1.4, z0 + 7.2, 2.2), w + 2, "YZ", -w / 2 - 1), slab(-w, w, -t - 10, -t - 4, z0 + 3.6, z0 + 5.0)))
    k.body("main", shape, "Clip", "Clip", down=(-1, 0, 0))
    k.ghost(slab(-w * 1.6, w * 1.6, 0, d * 2.4, c, inside - c))
    k.dim("edge", (w / 2, d + 2, c), (w / 2, d + 2, c + v.edge), out=(0, 1, 0), gap=9)
    k.dim("depth", (w / 2, 0, inside + t), (w / 2, d, inside + t), out=(0, 0, 1), gap=9)
    k.dim("width", (-w / 2, -t, inside), (w / 2, -t, inside), out=(0, -1, 0), gap=8, both=True)
    k.hold(-w, w, 0, d, inside - 0.6, inside + 0.6)
    k.must_fit("edge", "snug", (-w / 2 - 1, -w / 2 + 5, -t - 1, d + 5, -t - 2, inside + t + 2), "Agarre en el canto", "Grip on the edge", "main")
