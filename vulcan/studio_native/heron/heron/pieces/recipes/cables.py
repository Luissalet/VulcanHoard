"""Cables: a grommet for a desk and combs that keep them in order."""
from __future__ import annotations

import math

from ..catalog import count, fixing, mm, recipe, screw_size, yes
from ..kit import SCREWS, circle, join, move, need, prism, rect, rod, slab, soften, take, tube, turn, turned


@recipe("grommet", "cables", "Pasacables de mesa", "Desk grommet",
        "pasacables, pasacable, pasa cables, pasamuros, agujero para cables, agujero cables mesa, tapa pasacables, grommet, desk grommet, cable grommet, cable pass",
        [mm("diameter", 60, 12, 160, "Diámetro del agujero", "Hole diameter", "diámetro diametro agujero ø diameter hole"), mm("depth", lambda v: 18.0, 3, 80, "Grosor de la mesa", "Desk thickness", "grosor tablero mesa espesor fondo thickness"), mm("cable", lambda v: min(22, v.diameter * 0.36), 3, 90, "Ancho de la salida", "Cable opening", "salida cable cables ranura opening"),
         mm("flange", 6, 2, 30, "Ala", "Flange", "ala borde flange", detail=True), yes("lid", True, "Tapa que gira", "Turning lid", "tapa lid")],
        ask=[("diameter", "¿Qué diámetro tiene el agujero de la mesa?", "What is the diameter of the hole in the desk?", ("diameter",)), ("cable", "¿Cuánto hueco necesitan los cables?", "How much room do the cables need?", ("cable",)), ("depth", "¿Qué grosor tiene la mesa?", "How thick is the desk?", ("depth",))],
        order=("diameter", "depth", "cable"))
def grommet(k, v):
    c, top, w = k.gap("slide"), 3.0, 2.0
    r = v.diameter / 2 - c
    big, deep = v.diameter / 2 + v.flange, min(v.depth, 26)
    seat = r - w - 0.8                                                   # the lid sits in here, flush with the flange
    body = turned([(r - w, -deep), (r - 0.8, -deep), (r, -deep + 1.5), (r, 0), (big, 0, 0.4), (big, top, 1.6), (seat + 0.8, top), (seat + 0.8, top - 1.8), (seat - 1.2, top - 1.8), (r - w, -2.5)])
    ribs = [turn(prism([(r - 0.3, -deep + 2), (r + 0.28, -deep + 4), (r + 0.28, -2), (r - 0.3, -0.5)], 1.2, "XZ", -0.6), 360 / 8 * i) for i in range(8)]
    body = join(body, *ribs)
    half = v.cable / 2
    need(half < seat - 4, "La salida de cables no cabe en ese agujero", "The cable opening does not fit in that hole", "cable")
    k.body("ring", body, "Aro", "Ring", down=(0, 0, 1))
    if v.lid:
        g = k.gap("loose")
        lid = turned([(0, top - 1.8 + 0.01), (seat + 0.8 - g, top - 1.8 + 0.01), (seat + 0.8 - g, top, 0.3), (0, top)])
        skirt = tube(seat - 1.2 - g, seat - 3.0 - g, 5.0, (0, 0, top - 6.79))
        mouth = join(rod(half, 14, (0, -seat + half + 3.5, -8)), slab(-half, half, -seat - 5, -seat + half + 3.5, -8, 6))
        lid = take(join(lid, skirt), mouth)
        lid = soften(lid, 0.6, lambda p, d, e: abs(p[2] - top) < 0.01 and p[1] < -seat + half * 2 + 4 and abs(p[0]) <= half + 0.5)
        k.body("lid", lid, "Tapa", "Lid", down=(0, 0, 1), apart=(0, 0, 22))
    k.ghost(prism(rect(-big * 1.5, big * 1.5, -big * 1.5, big * 1.5, 2), v.depth, "XY", -v.depth, holes=[circle(0, 0, v.diameter / 2)]))
    k.dim("diameter", (-v.diameter / 2, 0, -deep), (v.diameter / 2, 0, -deep), out=(0, 0, -1), gap=10, both=True, kind="diameter")
    k.dim("depth", (big, 0, 0), (big, 0, -v.depth), out=(1, 0, 0), gap=12)
    k.dim("cable", (-half, -seat, top), (half, -seat, top), out=(0, -1, 0), gap=v.flange + 12, both=True)
    k.must_fit("hole", "slide", (-big - 1, big + 1, -big - 1, big + 1, -deep, -deep + 7), "Ajuste en el agujero", "Fit in the hole", "ring")


@recipe("cable_comb", "cables", "Peine de cables", "Cable comb",
        "peine de cables, organizador de cables, ordenar cables, cables del escritorio, cables de carga, varios cables, cable comb, cable organizer, cable management",
        [count("cables", 6, 2, 24, "Cables", "Cables", "cables ranuras huecos"), mm("diameter", 5, 1.5, 30, "Diámetro del cable", "Cable diameter", "diámetro diametro cable ø grosor diameter", step=0.1), mm("depth", 14, 6, 60, "Fondo", "Depth", "fondo ancho depth"), fixing("adhesive", hidden=False), screw_size(3.5, when=("fix", ("screws",)))],
        ask=[("cables", "¿Cuántos cables?", "How many cables?", ("cables",)), ("diameter", "¿Qué grosor tiene el cable más gordo?", "How thick is the thickest cable?", ("diameter",)), ("fix", "¿Pegado o con tornillos?", "Adhesive or screws?", ("fix",))],
        order=("cables", "diameter"), material="petg")
def cable_comb(k, v):
    r, n = v.diameter / 2 + k.gap("slide"), v.cables
    pitch = 2 * r + max(4.0, r * 1.1)
    ear = SCREWS[v.screw][0] + 7 if v.fix == "screws" else 0
    x, base = pitch * n / 2 + 1.5, 3.0
    h = base + 2 * r + max(3.0, r * 0.9)
    body = slab(-x, x, 0, v.depth, 0, h, 2.0, "y")
    neck = r * 0.74
    cuts = []
    for i in range(n):
        cx = (i - (n - 1) / 2) * pitch
        cuts.append(join(rod(r, v.depth + 2, (cx, -1, base + r), (0, 1, 0)), prism([(cx - neck, base + r), (cx + neck, base + r), (cx + neck, h - 2.0), (cx + neck + 1.6, h + 0.1), (cx - neck - 1.6, h + 0.1), (cx - neck, h - 2.0)], v.depth + 2, "XZ", -1)))
    body = take(body, *cuts)
    if ear:
        plate = take(slab(-x - ear, x + ear, 0, v.depth, 0, base, 1.0, "y"), *[k.screw(v.screw, (s * (x + ear / 2 + 0.6), v.depth / 2, base), (0, 0, -1), base + 1) for s in (1, -1)])
        body = join(body, plate)
        k.needs(f"Tornillo de {v.screw:g} × 16 mm".replace(".", ","), f"{v.screw:g} × 16 mm screw", 2)
    else:
        k.needs("Cinta de doble cara", "Double-sided tape")
    k.body("main", body, "Peine", "Comb", down=(0, 1, 0))
    first = -(n - 1) / 2 * pitch
    k.ghost([rod(v.diameter / 2, v.depth * 3, (first + i * pitch, -v.depth, base + r), (0, 1, 0)) for i in range(n)])
    k.dim("diameter", (first - v.diameter / 2, 0, base + r), (first + v.diameter / 2, 0, base + r), out=(0, -1, 0), gap=8, both=True, kind="diameter")
    k.dim("depth", (x + ear, 0, 0), (x + ear, v.depth, 0), out=(1, 0, 0), gap=8)
    k.dim("cables", (-x, 0, 0), (x, 0, 0), out=(0, 0, -1), gap=10, both=True, scale=1 / pitch, kind="count")
    k.must_fit("cable", "slide", (-x - 0.1, first + r + 2, -0.1, 5, -0.1, h), "Paso del cable", "Room for the cable", "main")
