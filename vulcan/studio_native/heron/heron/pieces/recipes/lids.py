"""Lids: a battery cover, caps for tubes, plugs for holes, a screw lid and a blank plate."""
from __future__ import annotations

import math

from ..catalog import choice, count, mm, recipe, screw_size, yes
from ..kit import cq, SCREWS, circle, common, join, move, need, prism, rect, rod, sector, slab, soften, take, thread, tube, turn, turned


@recipe("battery_cover", "lids", "Tapa con pestañas", "Cover with tabs",
        "tapa del mando, tapa mando, tapa de las pilas, tapa pilas, tapa de pilas, compartimento de pilas, mando a distancia, juguete, tapa con pestaña, tapa con pestañas, tapa rota, tapa de registro, trampilla, battery cover, battery door, remote cover",
        [mm("length", 60, 12, 220, "Largo del hueco", "Length of the opening", "largo alto longitud length long"), mm("width", 40, 8, 160, "Ancho del hueco", "Width of the opening", "ancho anchura width wide"),
         mm("thick", 2.0, 1.0, 6, "Grosor", "Thickness", "grosor grueso espesor thick", step=0.1), count("tabs", lambda v: 2 if v.width >= 24 else 1, 1, 4, "Pestañas", "Tabs", "pestañas pestaña tabs"),
         mm("tab_width", lambda v: min(8, v.width / (2.6 * v.tabs)), 2, 40, "Ancho de la pestaña", "Tab width", step=0.1), mm("tab_length", 2.6, 0.8, 14, "Largo de la pestaña", "Tab length", step=0.1), mm("tab_drop", 0.0, 0, 8, "Bajada de la pestaña", "Tab drop", step=0.1, detail=True),
         choice("latch", "spring", [("spring", "Muelle con uña", "Spring latch", "cierre clip uña muelle"), ("tabs", "Otra pestaña", "Another tab", ""), ("none", "Nada", "Nothing", "sin cierre")], "Cierre", "Latch"),
         mm("latch_width", lambda v: min(12, v.width * 0.34), 3, 60, "Ancho del cierre", "Latch width", step=0.1, detail=True), mm("latch_height", 7, 3, 24, "Alto del cierre", "Latch height", step=0.1, detail=True),
         mm("corner", 2.0, 0, 30, "Radio de las esquinas", "Corner radius", "radio esquinas corner radius", detail=True), yes("grip", True, "Rayas para el dedo", "Finger ridges", detail=True)],
        ask=[("size", "¿Cuánto mide el hueco que hay que tapar? Largo y ancho", "How big is the opening? Length and width", ("length", "width")), ("tabs", "¿Cuántas pestañas llevaba?", "How many tabs did it have?", ("tabs",)),
             ("thick", "¿Qué grosor tenía la tapa?", "How thick was the cover?", ("thick",))],
        order=("length", "width", "thick"), stronger=("thick", "tab_width"), material="petg")
def battery_cover(k, v):
    c = k.gap("slide")
    l, w, t = v.length / 2 - c, v.width / 2 - c, v.thick
    shape = slab(-w, w, -l, l, 0, t, v.corner)
    shape = soften(shape, min(0.6, t * 0.3), lambda p, d, e: abs(p[2] - t) < 0.01)
    thin = min(max(k.walls(3), 1.2), t)
    # the tabs go in first, at +Y; under each one, a ramp at 45 degrees so that it prints with the outer face on the bed
    parts = []
    for i in range(v.tabs):
        cx = (i - (v.tabs - 1) / 2) * (2 * w / v.tabs)
        low = -v.tab_drop
        parts.append(prism([(l - 2.5, low), (l, low), (l + v.tab_length - 0.4, low), (l + v.tab_length, low + 0.4), (l + v.tab_length, low + thin * 0.55), (l + max(0.0, v.tab_length - thin * 0.45), low + thin), (l - 2.5, low + thin)],
                           v.tab_width, "YZ", cx - v.tab_width / 2))
        if v.tab_drop > 0.05:
            parts.append(slab(cx - v.tab_width / 2, cx + v.tab_width / 2, l - 2.5, l, low, thin))
    if v.latch == "tabs":
        parts.append(prism([(-l + 2.5, 0), (-l - v.tab_length + 0.4, 0), (-l - v.tab_length, 0.4), (-l - v.tab_length, thin * 0.55), (-l, thin), (-l + 2.5, thin)], v.latch_width, "YZ", -v.latch_width / 2))
    elif v.latch == "spring":
        lw, h, arm = v.latch_width / 2, v.latch_height, max(k.walls(3), 1.2)
        gap = 2.2                                                        # the arm bends towards the inside when it is pressed
        inner = -l + 0.3 + arm
        need(2 * l > gap + arm + 6, "Con ese largo no cabe el cierre", "The latch does not fit in that length", "length")
        outer = -l + 0.3
        # a U: down from the cover, round, and up behind the edge with a nail that catches the frame
        u = [(inner + gap, 0.2), (inner + gap, -h, (gap + 2 * arm) / 2), (outer, -h, (gap + 2 * arm) / 2), (outer, -1.2 - 1.6), (outer - 1.0, -1.2 - 0.7), (outer - 1.0, -1.2 - 0.2), (outer, -1.2 + 0.4), (outer, t), (outer + arm, t),
             (outer + arm, -h + arm, gap / 2), (inner + gap - arm + arm * 0 - 0.0, -h + arm, gap / 2), (inner + gap - 0.0, 0.2)]
        u = [(inner + gap + arm, 0.2), (inner + gap + arm, -h, (gap + 2 * arm) / 2 - 0.05), (outer, -h, (gap + 2 * arm) / 2 - 0.05), (outer, -2.8), (outer - 1.0, -1.9), (outer - 1.0, -1.4), (outer, -0.8), (outer, t), (inner, t),
             (inner, -h + arm, gap / 2 - 0.05), (inner + gap, -h + arm, gap / 2 - 0.05), (inner + gap, 0.2)]
        shape = take(shape, slab(-lw - 0.6, lw + 0.6, -l - 1, inner + gap, -1, t + 1))
        parts.append(prism(u, 2 * lw, "YZ", -lw))
        parts.append(slab(-lw, lw, inner + gap, inner + gap + arm, -0.5, t))
    shape = join(shape, *parts)
    if v.grip and l > 10:
        shape = take(shape, *[slab(-w * 0.45, w * 0.45, -l * 0.55 + i * 2.0, -l * 0.55 + i * 2.0 + 0.8, t - 0.4, t + 1, 0.39) for i in range(4)])
    k.body("main", shape, "Tapa", "Cover", down=(0, 0, 1))
    k.dim("length", (w + c, -v.length / 2, t), (w + c, v.length / 2, t), out=(1, 0, 0), gap=10, both=True)
    k.dim("width", (-v.width / 2, -l, t), (v.width / 2, -l, t), out=(0, -1, 0), gap=10, both=True)
    k.dim("thick", (-w, -l * 0.5, 0), (-w, -l * 0.5, t), out=(-1, 0, 0), gap=8)
    cx = (0 - (v.tabs - 1) / 2) * (2 * w / v.tabs)
    k.dim("tab_width", (cx - v.tab_width / 2, l + v.tab_length, t), (cx + v.tab_width / 2, l + v.tab_length, t), out=(0, 1, 0), gap=8, both=True)
    k.dim("tab_length", (cx + v.tab_width / 2, l, t), (cx + v.tab_width / 2, l + v.tab_length, t), out=(0, 0, 1), gap=8)
    k.must_fit("frame", "slide", (-w - 1, w + 1, l - 7, l + v.tab_length + 1, -v.tab_drop - 1, t + 1), "Ajuste en el hueco", "Fit in the opening", "main")
    k.hold(-w, w, l + v.tab_length * 0.4, l + v.tab_length + 1, -9, t + 1)
    k.hold(-w, w, -l - 1, -l + 1.0, -9, t + 1)
    k.load(-6, 6, -6, 6, t - 0.6, t + 0.6, (0, 0, -1), 2.0, "Un dedo apretando", "A finger pressing", brief=True)


def fluted(r, h, z0=0.0, deep=0.6) -> object:
    """A round bar with grooves to grip it, drawn as one outline: cutting forty grooves out of a cylinder takes the kernel half a minute."""
    n = min(26, max(12, int(2 * math.pi * r / 10)))
    groove, off = deep * 3.2, r + deep * 2.2
    flat = (r * r - groove * groove + off * off) / (2 * off)
    half = math.atan2(math.sqrt(max(0.01, r * r - flat * flat)), flat)

    def at(radius, angle):
        return cq.Vector(radius * math.cos(angle), radius * math.sin(angle), z0)

    edges = []
    for i in range(n):
        a, b = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        edges.append(cq.Edge.makeThreePointArc(at(r, a - half), at(off - groove, a), at(r, a + half)))
        edges.append(cq.Edge.makeThreePointArc(at(r, a + half), at(r, (a + b) / 2), at(r, b - half)))
    return cq.Solid.extrudeLinear(cq.Wire.assembleEdges(edges), [], cq.Vector(0, 0, h))


def gripped(r, h, top, grooves=True, deep=0.6):
    """The outside of a lid: a rounded cap over a body with grooves."""
    if not grooves:
        return turned([(0, 0), (r, 0, 0.4), (r, h + top, min(1.8, top * 0.9)), (0, h + top)])
    crown = turned([(0, h - 1.2), (r - deep, h - 1.2), (r + 0.12, h - 0.4 + 0.0), (r + 0.12, h + top, min(1.8, top * 0.9)), (0, h + top)])
    return join(fluted(r, h - 0.6, 0.0, deep), crown)


@recipe("round_cap", "lids", "Tapa redonda a presión", "Round push-on cap",
        "tapa redonda, tapa para un tubo, tapa tubo, tapa bote, tapa lata, tapa vaso, tapa para lata, capuchón, tapar tubo, tapa de presión, tapa del bote, round cap, tube cap, can lid, jar lid without thread",
        [mm("diameter", 66, 5, 230, "Diámetro", "Diameter", "diámetro diametro ø diameter"), choice("side", "outside", [("outside", "Por fuera", "Goes outside", "fuera exterior por fuera outside"), ("inside", "Por dentro", "Goes inside", "dentro interior por dentro inside")], "Encaja", "It goes"),
         mm("height", lambda v: min(16, max(7, v.diameter * 0.2)), 3, 80, "Alto", "Height", "alto altura height"), mm("wall", lambda v: 1.6 if v.diameter < 90 else 2.0, 0.8, 8, "Pared", "Wall", "pared wall", step=0.1), mm("top", 1.8, 0.8, 10, "Grosor de arriba", "Top thickness", step=0.1, detail=True),
         yes("bead", True, "Reborde que hace clic", "Bead that clicks", "clic click", detail=True), yes("ridges", True, "Estrías", "Ridges", detail=True)],
        ask=[("diameter", "¿Qué diámetro tiene, medido donde encaja?", "What is the diameter where it fits?", ("diameter",)), ("side", "¿La tapa abraza por fuera o entra por dentro?", "Does the cap go outside or inside?", ("side",))],
        order=("diameter", "height"), material="petg")
def round_cap(k, v):
    c, w, h, top = k.gap("snug"), v.wall, v.height, v.top
    if v.side == "outside":
        r = v.diameter / 2 + c
        hollow = [(0, -1), (r + 0.5, -1), (r + 0.5, 0), (r, 0.8)]
        if v.bead:
            z = min(3.2, h * 0.35)
            hollow += [(r, z - 0.9), (r - 0.35, z), (r, z + 0.9)]
        hollow += [(r, h, min(0.8, w * 0.4)), (0, h)]
        shape = take(gripped(r + w, h, top, v.ridges, min(0.6, w * 0.35)), turned(hollow))
        crop, seat = (r + w, 0, min(5.5, h)), h
        k.ghost(tube(v.diameter / 2, max(1, v.diameter / 2 - 1.2), h * 3, (0, 0, -2 * h)))
        k.dim("wall", (r, 0, 0), (r + w, 0, 0), out=(0, 0, -1), gap=8)
    else:
        r = v.diameter / 2 - c
        flange = v.diameter / 2 + max(2.2, w)
        ring = [(0, h), (0, h + top), (flange, h + top, 1.2), (flange, h), (r, h)]
        if v.bead:
            z = h * 0.4
            ring += [(r, z + 0.9), (r + 0.3, z), (r, z - 0.9)]
        ring += [(r, 1.2), (r - 0.8, 0), (r - w - 0.4, 0), (r - w, 0.6), (r - w, h, 1.2)]
        shape = turned(ring)
        crop, seat = (flange, 0, min(5.5, h)), h
        k.ghost(tube(v.diameter / 2 + 1.5, v.diameter / 2, h * 3, (0, 0, -2 * h)))
        k.dim("wall", (r - w, 0, 0), (r, 0, 0), out=(0, 0, -1), gap=8)
    k.body("main", shape, "Tapa", "Cap", down=(0, 0, 1))
    k.dim("diameter", (-v.diameter / 2, 0, 0), (v.diameter / 2, 0, 0), out=(0, 0, -1), gap=16, both=True, kind="diameter")
    k.dim("height", (crop[0] + 0.5, 0, 0), (crop[0] + 0.5, 0, seat), out=(1, 0, 0), gap=10)
    k.must_fit("rim", "snug", (-crop[0] - 1, crop[0] + 1, -crop[0] - 1, crop[0] + 1, 0, crop[2]), "Ajuste en la boca", "Fit on the rim", "main")


@recipe("hole_plug", "lids", "Tapón para un agujero", "Hole plug",
        "tapón, tapon, tapar un agujero, tapar agujero, agujero de la mesa, agujero del mueble, embellecedor agujero, hole plug, plug, cover a hole",
        [mm("diameter", 35, 3, 160, "Diámetro del agujero", "Hole diameter", "diámetro diametro agujero ø hole diameter"), mm("sheet", 2, 0, 60, "Grosor del tablero o la chapa", "Thickness of the board or sheet", "grosor chapa tablero espesor sheet board thickness", step=0.1),
         mm("flange", lambda v: max(2.5, v.diameter * 0.12), 0.6, 40, "Reborde", "Flange", "reborde ala borde flange"), mm("top", 1.6, 0.8, 8, "Grosor de arriba", "Top thickness", step=0.1, detail=True)],
        ask=[("diameter", "¿Qué diámetro tiene el agujero?", "What is the diameter of the hole?", ("diameter",)), ("sheet", "¿Qué grosor tiene la chapa? Pon 0 si el agujero no la atraviesa", "How thick is the sheet? 0 if the hole does not go through", ("sheet",))],
        order=("diameter", "sheet"), material="petg")
def hole_plug(k, v):
    r = v.diameter / 2 - k.gap("snug")
    big = v.diameter / 2 + v.flange
    head = turned([(0, 0), (big - min(1.2, v.top * 0.6), 0, 0.4), (big, v.top * 0.55, 0.6), (big, v.top), (0, v.top)])
    clips = 0 < v.sheet <= 8 and v.diameter >= 9
    if clips:                                                            # fingers with a barb that opens behind the sheet
        wall = min(max(1.4, v.diameter * 0.045), 2.6)
        z = v.top + v.sheet + 0.25
        leg = z + max(3.2, v.diameter * 0.1)
        ring = turned([(r - wall, v.top - 0.1), (r - 0.15, v.top - 0.1), (r - 0.15, z), (r + 0.75, z + 0.75), (r + 0.75, z + 1.2), (r - 0.9, leg), (r - wall, leg)])
        n = 4 if v.diameter < 40 else 6
        gap = min(3.0, v.diameter * 0.12)
        cuts = [turn(slab(0, big + 5, -gap / 2, gap / 2, v.top + 0.8, leg + 1), 360 / n * (i + 0.5)) for i in range(n)]
        shape = join(head, take(ring, *cuts))
        crop_top = leg
    else:                                                                # crushed ribs: they give until it holds
        deep = min(max(8, v.diameter * 0.35), 22)
        stem = turned([(0, v.top - 0.1), (r - 0.5, v.top - 0.1), (r - 0.5, v.top + deep - 1.5), (r - 1.6, v.top + deep), (max(0.5, r - 3.4), v.top + deep), (max(0.5, r - 3.4), v.top + 1.2, 0.8), (0, v.top + 1.2)]) if r > 5 else rod(r - 0.4, v.top + deep)
        n = max(6, int(v.diameter / 5))
        ribs = [turn(prism([(r - 1.0, v.top), (r + 0.18, v.top), (r + 0.18, v.top + deep * 0.7), (r - 0.7, v.top + deep - 1.4), (r - 1.0, v.top + deep - 1.4)], 1.0, "XZ", -0.5), 360 / n * i) for i in range(n)]
        shape = join(head, stem, *ribs)
        crop_top = v.top + deep
    k.body("main", turn(shape, 180, (1, 0, 0)), "Tapón", "Plug", down=(0, 0, 1))
    k.dim("diameter", (-v.diameter / 2, 0, -crop_top), (v.diameter / 2, 0, -crop_top), out=(0, 0, -1), gap=8, both=True, kind="diameter")
    k.dim("flange", (v.diameter / 2, 0, 0), (big, 0, 0), out=(0, 0, 1), gap=8)
    if v.sheet > 0:
        k.dim("sheet", (big, 0, -v.top), (big, 0, -v.top - v.sheet), out=(1, 0, 0), gap=10)
        k.ghost(take(slab(-big * 1.5, big * 1.5, -big * 1.5, big * 1.5, -v.top - v.sheet, -v.top - 0.01), rod(v.diameter / 2, v.sheet + 2, (0, 0, -v.top - v.sheet - 1))))
    k.must_fit("hole", "snug", (-big - 1, big + 1, -big - 1, big + 1, -crop_top, -v.top - 0.05), "Ajuste en el agujero", "Fit in the hole", "main")


@recipe("screw_lid", "lids", "Tapa a rosca", "Screw lid",
        "tapa a rosca, tapa de rosca, tapa roscada, tarro, frasco, bote con rosca, tapón de rosca, botella, garrafa, bidón, screw lid, threaded lid, jar lid, bottle cap",
        [mm("diameter", 48, 10, 160, "Diámetro de la rosca, por fuera", "Outer diameter of the thread", "diámetro diametro ø rosca diameter thread"), mm("pitch", 4, 1, 12, "Paso de la rosca", "Thread pitch", "paso pitch", step=0.1), mm("height", 14, 5, 60, "Alto por dentro", "Inner height", "alto altura height"),
         mm("ridge", lambda v: min(1.6, max(0.6, v.pitch * 0.32)), 0.3, 4, "Relieve de la rosca", "Thread depth", "relieve", step=0.05, detail=True), count("starts", 1, 1, 4, "Entradas", "Starts", "entradas starts", detail=True), mm("wall", 2.2, 1.2, 8, "Pared", "Wall", step=0.1, detail=True),
         mm("top", 2.0, 1, 10, "Grosor de arriba", "Top thickness", step=0.1, detail=True), yes("liner", False, "Hueco para junta", "Room for a gasket", "junta goma estanca hermética gasket")],
        ask=[("diameter", "¿Qué diámetro tiene la rosca del tarro, de cresta a cresta?", "What is the diameter of the jar thread, crest to crest?", ("diameter",)), ("pitch", "¿Cuánto sube la rosca en una vuelta?", "How much does the thread climb in one turn?", ("pitch",))],
        order=("diameter", "pitch", "height"), material="petg")
def screw_lid(k, v):
    c = k.gap("slide")
    core = v.diameter / 2 + c                                            # clears the crests of the jar
    crest = core - v.ridge
    r = core + v.wall
    h, top = v.height, v.top + (1.2 if v.liner else 0)
    shell = take(gripped(r, h, top, True, min(0.8, v.wall * 0.3)), turned([(0, -1), (core + 0.5, -1), (core + 0.5, 0), (core, 0.6), (core, h), (0, h)]))
    if v.liner:
        shell = take(shell, tube(core - 0.2, max(1, core - 4.5), 1.2, (0, 0, h - 0.01)))
    ridge = thread(core, crest, v.pitch, h - 1.0, 0.5, v.starts)
    shape = join(shell, common(ridge, rod(core + 0.5, h - 0.4, (0, 0, 0.2))))
    k.body("main", shape, "Tapa", "Lid", down=(0, 0, 1))
    neck = v.diameter / 2 - v.ridge
    k.ghost(tube(neck, max(2, neck - 2.5), h * 2.4, (0, 0, -h * 1.4)))
    k.dim("diameter", (-v.diameter / 2, 0, 0), (v.diameter / 2, 0, 0), out=(0, 0, -1), gap=12, both=True, kind="diameter")
    k.dim("height", (r, 0, 0), (r, 0, h), out=(1, 0, 0), gap=10)
    k.dim("pitch", (-r, 0, 1), (-r, 0, 1 + v.pitch), out=(-1, 0, 0), gap=8)
    k.must_fit("thread", "slide", (-r - 1, r + 1, -r - 1, r + 1, 0, min(h, v.pitch * 1.5 + 1)), "Rosca", "Thread", "main")


@recipe("blank_plate", "lids", "Placa embellecedora", "Cover plate",
        "placa ciega, embellecedor, tapa ciega, tapa de enchufe, caja de mecanismos, tapar un hueco de la pared, placa, tapa rectangular, chapa, cover plate, blank plate, wall plate",
        [mm("width", 85, 10, 300, "Ancho", "Width", "ancho anchura largo width"), mm("height", 85, 10, 300, "Alto", "Height", "alto altura height"), mm("thick", 3, 1.2, 12, "Grosor", "Thickness", "grosor thick", step=0.1),
         choice("holes", "two", [("none", "Sin agujeros", "No holes", "sin agujeros sin tornillos pegada"), ("two", "Dos tornillos", "Two screws", "dos tornillos"), ("four", "Cuatro esquinas", "Four corners", "cuatro tornillos cuatro esquinas")], "Tornillos", "Screws"),
         mm("spacing", 60, 5, 280, "Entre tornillos", "Between screws", "entre tornillos separación spacing", when=("holes", ("two", "four"))), screw_size(3.5, when=("holes", ("two", "four"))),
         mm("opening", 0, 0, 200, "Agujero central", "Centre hole", "agujero central cable paso centre hole"), mm("corner", 6, 0, 80, "Radio de las esquinas", "Corner radius", "radio esquinas corner", detail=True), mm("rim", 0, 0, 40, "Faldón detrás", "Skirt behind", "faldón canto profundidad skirt", detail=True)],
        ask=[("size", "¿Cuánto tiene que medir? Ancho y alto", "How big does it have to be? Width and height", ("width", "height")), ("holes", "¿Cómo va sujeta?", "How is it held?", ("holes",))],
        order=("width", "height", "thick", "spacing"), sample={"opening": 0})
def blank_plate(k, v):
    x, z, t = v.width / 2, v.height / 2, v.thick
    shape = slab(-x, x, -t, 0, -z, z, v.corner, "y")
    shape = soften(shape, min(1.4, t * 0.45), lambda p, d, e: abs(p[1] + t) < 0.01)
    if v.rim > 0:
        skirt = prism(rect(-x, x, -z, z, v.corner), v.rim, "XZ", -0.01, holes=[rect(-x + 1.8, x - 1.8, -z + 1.8, z - 1.8, max(0, v.corner - 1.8))])
        shape = join(shape, skirt)
    if v.holes != "none":
        s = v.spacing / 2
        if v.holes == "two":
            need(s + SCREWS[v.screw][0] / 2 + 1 < x, "Los tornillos caen fuera de la placa", "The screws fall outside the plate", "spacing")
            spots = [(-s, 0), (s, 0)]
        else:
            inset = min(max(9, v.corner * 0.6 + 5), x * 0.6, z * 0.6)
            spots = [(a * (x - inset), b * (z - inset)) for a in (1, -1) for b in (1, -1)]
        shape = take(shape, *[k.screw(v.screw, (a, -t, b), (0, 1, 0), t + 1) for a, b in spots])
        k.needs(f"Tornillo de {v.screw:g} mm".replace(".", ","), f"{v.screw:g} mm screw", len(spots))
        if v.holes == "two":
            k.dim("spacing", (-s, -t, 0), (s, -t, 0), out=(0, -1, 0), gap=12, both=True)
    if v.opening > 0:
        need(v.opening < 2 * min(x, z) - 4, "El agujero no cabe en la placa", "The hole does not fit in the plate", "opening")
        shape = take(shape, rod(v.opening / 2, t + v.rim + 4, (0, v.rim + 2, 0), (0, -1, 0)))
        k.dim("opening", (0, -t, -v.opening / 2), (0, -t, v.opening / 2), out=(0, -1, 0), gap=20, both=True, kind="diameter")
    k.body("main", shape, "Placa", "Plate", down=(0, -1, 0))
    k.dim("width", (-x, -t, -z), (x, -t, -z), out=(0, 0, -1), gap=10, both=True)
    k.dim("height", (x, -t, -z), (x, -t, z), out=(1, 0, 0), gap=10, both=True)
    k.dim("thick", (-x, 0, z), (-x, -t, z), out=(0, 0, 1), gap=8)
