"""Mounts: a device on the wall, a bracket for a shelf, pipes, rods, a stand, tools and things under a desk."""
from __future__ import annotations

import math

from ..catalog import count, choice, deg, fixing, kg, mm, recipe, screw_size, yes
from ..kit import SCREWS, circle, join, move, need, prism, rect, ribbon, rod, slab, soften, take, tube, turn, cone


def slots(u0, u1, v0, v1, wide, web, depth, plane, at, point=False):
    """A row of rounded slots inside a rectangle, to let air through and to save plastic."""
    n = int((u1 - u0 + web) // (wide + web))
    if n < 1 or v1 - v0 < wide:
        return []
    first = (u0 + u1) / 2 - (n * wide + (n - 1) * web) / 2
    out = []
    for i in range(n):
        a = first + i * (wide + web)
        if point:                                                        # a roof at 45 degrees prints with nothing under it
            out.append(prism([(a, v0, wide * 0.3), (a + wide, v0, wide * 0.3), (a + wide, v1 - wide / 2), (a + wide / 2, v1, 0.6), (a, v1 - wide / 2)], depth, plane, at))
        else:
            out.append(prism(rect(a, a + wide, v0, v1, wide / 2 - 0.01), depth, plane, at))
    return out


@recipe("device_mount", "mounts", "Soporte de pared para un aparato", "Wall mount for a device",
        "soporte router, router, módem, modem, switch, disco duro, mini pc, decodificador, descodificador, consola, altavoz, hub, repetidor, fuente de alimentación, transformador, aparato, wall mount router, device holder",
        [mm("width", 180, 20, 420, "Ancho", "Width", "ancho anchura largo wide width"), mm("depth", 40, 8, 260, "Fondo", "Depth", "fondo grosor grueso profundo profundidad espesor deep depth thick"),
         mm("height", 130, 10, 400, "Alto", "Height", "alto altura high height tall"), fixing(), kg(lambda v: max(0.5, round(v.width * v.depth * v.height * 0.4e-6, 1)), 25),
         mm("cradle", lambda v: min(max(36 if v.fix == "hidden" else 24, 0.42 * v.height), 75), 12, 250, "Alto del soporte", "Height of the mount", detail=True),
         mm("wall", lambda v: 2.8 if v.load < 1.5 else 3.4 if v.load < 4 else 4.4, 1.6, 10, "Pared", "Wall", step=0.2, words="pared grosor de pared wall"),
         mm("lip", lambda v: min(16, max(8, v.cradle * 0.4)), 4, 80, "Alto del borde", "Height of the lip", detail=True),
         yes("open_front", True, "Frente abierto", "Open front", detail=True), yes("air", True, "Ranuras de ventilación", "Air slots", "ventilación ranuras aire air vents"), screw_size(when=("fix", ("screws", "hidden")))],
        ask=[("size", "¿Cuánto mide, tal como va en la pared? Ancho, fondo y alto", "How big is it, the way it goes on the wall? Width, depth and height", ("width", "depth", "height")),
             ("fix", "¿Con tornillos o pegado?", "Screws or adhesive?", ("fix",))],
        order=("width", "depth", "height"), stronger=("wall", "cradle"), sample={"width": 150, "depth": 45, "height": 110})
def device_mount(k, v):
    c, w = k.gap("loose") + 0.4, v.wall
    x, d, h = v.width / 2 + c, v.depth + 2 * c, v.cradle
    front = -(w + d + w)
    lip = min(v.lip, h)
    floor = slab(-x - w, x + w, front, 0, 0, w, 3)
    back = slab(-x - w, x + w, -w, 0, 0, h)
    cheek = [(0, 0), (front, 0), (front, lip, 4), (front + w + 2, lip, min(d, h - lip) * 0.5), (-w - min(6, d * 0.2), h, 4), (0, h)] if d > 14 else [(0, 0), (front, 0), (front, lip, 2), (0, h, 2)]
    shape = join(floor, back, prism(cheek, w, "YZ", -x - w), prism(cheek, w, "YZ", x))
    if v.open_front and 2 * x > 60:
        side = min(34, x * 0.55)
        fronts = [prism([(-x - w, 0), (-x + side, 0), (-x + side, lip * 0.35, 3), (-x + side - lip * 0.5, lip, 5), (-x - w, lip)], w, "XZ", front)]
        fronts.append(fronts[0].mirror("YZ"))
    else:
        fronts = [slab(-x - w, x + w, front, front + w, 0, lip)]
    shape = join(shape, *fronts)
    shape = soften(shape, w * 0.9, lambda p, t, e: t[2] > 0.99 and abs(p[1] - front) < 0.01 and abs(abs(p[0]) - x - w) < 0.01)
    cuts = []
    margin = 9 + w
    if v.air and d > 24:
        cuts += slots(-x + 6, x - 6, front + margin + 2, -margin, 6, 5, w + 2, "XY", -1)
    top_room = SCREWS[v.screw][0] + 9 if v.fix != "adhesive" else 6
    if v.air and h - top_room - w - 4 > 14:
        cuts += slots(-x + 8, x - 8, w + 5, h - top_room, 7, 6, w + 2, "XZ", -w - 1, point=True)
    at = max(12, min(x - 10, x * 0.62)) if x > 22 else 0
    spots = [-at, at] if at else [0]
    z = h - SCREWS[v.screw][0] / 2 - 4.5
    if v.fix == "screws":
        cuts += [k.screw(v.screw, (s, -w, z), (0, 1, 0), w + 1) for s in spots]
        k.needs(f"Tornillo de {v.screw:g} × 30 mm con taco".replace(".", ","), f"{v.screw:g} × 30 mm screw with plug", len(spots))
    elif v.fix == "hidden":
        need(h > 30, "Para colgarlo con el tornillo oculto hace falta un soporte de más de 30 mm de alto", "A hidden screw needs a mount over 30 mm high", "cradle")
        cuts += [k.keyhole(v.screw, s, z, w) for s in spots]
        k.needs(f"Tornillo de {v.screw:g} × 30 mm con taco".replace(".", ","), f"{v.screw:g} × 30 mm screw with plug", len(spots))
    else:
        k.needs("Cinta de doble cara de espuma, 25 mm de ancho", "Double-sided foam tape, 25 mm wide", 1)
        k.note("Limpia la pared con alcohol y deja la cinta 24 horas antes de cargarla", "Clean the wall with alcohol and leave the tape 24 hours before loading it")
    k.body("main", take(shape, *cuts), "Soporte", "Mount", down=(0, 0, -1))
    k.ghost(slab(-v.width / 2, v.width / 2, -w - c - v.depth, -w - c, w, w + v.height, min(4, v.depth / 4)))
    k.dim("width", (-v.width / 2, front, w), (v.width / 2, front, w), out=(0, -1, 0), gap=16, both=True)
    k.dim("depth", (x + w, -w - c, 0), (x + w, -w - c - v.depth, 0), out=(1, 0, 0), gap=12)
    k.dim("height", (-x - w, -w - c - v.depth, w), (-x - w, -w - c - v.depth, w + v.height), out=(-1, 0, 0), gap=12)
    k.dim("cradle", (x + w, 0, 0), (x + w, 0, h), out=(1, 0, 0), gap=24)
    if v.fix == "adhesive":
        k.hold(-x, x, -0.6, 0.6, 0, h)
    else:
        for s in spots:
            k.hold(s - 6, s + 6, -w - 0.5, 0.5, z - 6, z + 6)
        k.hold(-x, x, -0.6, 0.6, 0, h * 0.25)
    k.load(-x, x, front + w, -w, w - 0.6, w + 0.6, (0, 0, -1), v.load, "Peso del aparato", "Weight of the device")


@recipe("shelf_bracket", "mounts", "Escuadra para balda", "Shelf bracket",
        "escuadra, balda, estante, estantería, repisa, ménsula, palomilla, shelf bracket, bracket",
        [mm("depth", 150, 30, 400, "Brazo", "Arm", "fondo largo brazo profundidad balda depth arm long"), mm("height", lambda v: v.depth * 0.7, 25, 400, "Alto", "Height", "alto altura height"),
         kg(8, 80), mm("width", lambda v: 26 if v.load < 15 else 32, 14, 80, "Ancho", "Width", "ancho anchura width"),
         mm("thick", lambda v: min(18, max(3.6, 2.2 + 0.088 * math.sqrt(v.load * v.depth * 10))), 2.4, 20, "Grosor", "Thickness", "grosor grueso espesor thick", step=0.2), screw_size(4.0),
         yes("pair", True, "Pareja izquierda y derecha", "Left and right pair", "pareja par pair")],
        ask=[("depth", "¿Cuánto fondo tiene la balda?", "How deep is the shelf?", ("depth",)), ("load", "¿Cuánto peso va encima de cada escuadra?", "How much weight goes on each bracket?", ("load",))],
        order=("depth", "height", "width"), stronger=("thick", "height", "width"), sample={"depth": 130})
def shelf_bracket(k, v):
    a, b, t, w = v.depth, v.height, v.thick, v.width
    rib = max(k.walls(5), t * 0.62)
    need(w - rib > SCREWS[v.screw][0] + 2, "Con ese ancho no cabe la cabeza del tornillo", "The head of the screw does not fit in that width", "width")
    flange = prism([(0, 0, 0.8), (0, -b, 3), (-t, -b, 3), (-t, -t, 9), (-a, -t, 3), (-a, 0, 3)], w, "YZ", 0)
    foot, tip = b * 0.93, a * 0.93
    web = prism([(-0.5, -0.5), (-0.5, -foot), (-t, -foot, 2), (-tip, -t, 2), (-tip, -0.5)], rib, "YZ", 0)
    cuts = []
    # the window follows the three sides of the gusset
    margin = max(9.0, t * 1.5)
    slope = math.hypot(foot - t, tip - t)
    inset = margin * (1 + (tip - t) / (foot - t) * 0) * slope / (foot - t)
    ya, zb = t + margin * 0.8, t + margin * 0.8
    y_end = tip - t - inset - (zb - t) * (tip - t) / (foot - t)
    z_end = foot - t - margin * slope / (tip - t) - (ya - t) * (foot - t) / (tip - t)
    if y_end - ya > 14 and z_end - zb > 14:
        cuts.append(prism([(-ya, -zb, 6), (-ya, -zb - (z_end - zb) * 0.98, 5), (-ya - (y_end - ya) * 0.98, -zb, 5)], rib + 2, "YZ", -1))
    x = rib + SCREWS[v.screw][0] / 2 + 1.2                              # close to the gusset: far from it the pull of the screw opens the layers
    down_spots = [-(t + 11), -(b - 9)] + ([-(t + 11 + max(16, b * 0.14))] if b > 95 else [])             # two near the top, where the wall has to hold the pull
    along = [-(t + 16), -(a - 10)] + ([-(a * 0.52)] if a > 140 else [])
    cuts += [k.screw(v.screw, (x, -t, z), (0, 1, 0), t + 1) for z in down_spots]
    cuts += [k.screw(v.screw, (x, y, -t), (0, 0, 1), t + 1) for y in along]
    shape = take(join(flange, web), *cuts)
    k.body("right", shape, "Escuadra", "Bracket", down=(-1, 0, 0))
    if v.pair:
        k.body("left", move(shape.mirror("YZ"), x=-40), "Escuadra, simétrica", "Bracket, mirrored", down=(1, 0, 0), apart=(-20, 0, 0))
    k.needs(f"Tornillo de {v.screw:g} × 40 mm con taco, a la pared".replace(".", ","), f"{v.screw:g} × 40 mm screw with plug, to the wall", len(down_spots) * (2 if v.pair else 1))
    k.needs(f"Tornillo de {v.screw:g} × 16 mm, a la balda".replace(".", ","), f"{v.screw:g} × 16 mm screw, to the shelf", len(along) * (2 if v.pair else 1))
    k.dim("depth", (w, 0, 0), (w, -a, 0), out=(0, 0, 1), gap=14)
    k.dim("height", (w, 0, 0), (w, 0, -b), out=(1, 0, 0), gap=14)
    k.dim("width", (0, -a, 0), (w, -a, 0), out=(0, -1, 0), gap=10)
    k.dim("thick", (w, -a, 0), (w, -a, -t), out=(0, -1, 0), gap=10)
    for z in down_spots:
        k.hold(x - 6, x + 6, -t - 0.5, 0.5, z - 6, z + 6, "right")
    k.hold(0, w, -0.6, 0.6, -b, -b * 0.75, "right")
    k.load(0, w, -a, -a * 0.55, -0.6, 0.6, (0, 0, -1), v.load, "Peso sobre la balda", "Weight on the shelf", "right")


@recipe("pipe_clip", "mounts", "Abrazadera de tubo", "Pipe clip",
        "abrazadera, sujetar tubo, sujeción tubo, grapa tubo, tubería, soporte tubo, clip tubo, manguera a la pared, palo de escoba, mango, pipe clip, pipe clamp, tube holder",
        [mm("diameter", 25, 4, 160, "Diámetro del tubo", "Tube diameter", "diámetro diametro tubo tubería ø diameter pipe tube"),
         choice("style", "snap", [("snap", "A presión", "Snap-in", "presión clip pinza quitar poner snap"), ("saddle", "Con dos tornillos", "Two screws", "fijo fija dos tornillos saddle")], "Tipo", "Type"),
         mm("width", lambda v: min(40, max(12, v.diameter * 0.55)), 6, 80, "Ancho", "Width", "ancho width"), mm("standoff", 3, 0, 60, "Separación de la pared", "Distance to the wall", "separación separado distancia pared", detail=True),
         mm("thick", lambda v: min(6, max(2.2, 1.6 + v.diameter * 0.045)), 1.2, 12, "Grosor", "Thickness", "grosor thick", step=0.2), screw_size(4.0), kg(2, 40)],
        ask=[("diameter", "¿Qué diámetro tiene el tubo por fuera?", "What is the outer diameter of the tube?", ("diameter",)), ("style", "¿Para quitar y poner, o fijo?", "To take in and out, or fixed?", ("style",))],
        order=("diameter", "width"), stronger=("thick", "width"), material="petg", sample={"diameter": 32})
def pipe_clip(k, v):
    r = v.diameter / 2 + (k.gap("snug") if v.style == "snap" else k.gap("slide"))
    t, w = v.thick, v.width
    head = SCREWS[v.screw][0]
    if v.style == "snap":
        base = max(3.2, v.standoff + t)
        cy = -(base + r)
        half = 42 if v.diameter > 14 else 48                            # half the opening, in degrees from the front
        ring = tube(r + t, r, w, (0, cy, 0))
        a = math.radians(half)
        far = 2.2 * (r + t)
        mouth = prism([(0, cy), (far * math.sin(a), cy - far * math.cos(a)), (-far * math.sin(a), cy - far * math.cos(a))], w + 2, "XY", -1)
        ring = take(ring, mouth)
        lips = []
        for side in (1, -1):                                             # rounded lips that lead the tube in
            px, py = side * (r + t / 2) * math.sin(a), cy - (r + t / 2) * math.cos(a)
            lips.append(rod(t * 0.72, w, (px + side * t * 0.3, py - t * 0.1, 0)))
        wide = max(head + 7, min(2 * r + 2 * t, r * 1.5))
        foot = prism([(-wide / 2, 0, 1), (wide / 2, 0, 1), (wide / 2, -base * 0.6, 1), (min(wide / 2, r * 0.75), -(base + r * 0.45)), (-min(wide / 2, r * 0.75), -(base + r * 0.45)), (-wide / 2, -base * 0.6, 1)], w, "XY", 0)
        shape = take(join(foot, ring, *lips), rod(r, w + 2, (0, cy, -1)))
        need(w > head + 1.5, "El tornillo no cabe en ese ancho", "The screw does not fit in that width", "width")
        shape = take(shape, k.screw(v.screw, (0, -base, w / 2), (0, 1, 0), base + 1, sunk=0.2), rod((head + 1) / 2, r, (0, -base, w / 2), (0, -1, 0)))
        spots = [0]
        k.must_fit("grip", "snug", (-r - t - 2, r + t + 2, cy - r - t - 2, 0, 0, 5), "Agarre del tubo", "Grip on the tube", "main")
    else:
        cy = -(v.standoff + r)
        ear = head + 6
        outer = r + t
        foot = max(3.0, t)
        strap = join(rod(outer, w, (0, cy, 0)), slab(-outer, outer, cy, 0, 0, w))
        ears = prism([(-outer - ear, 0, 1), (outer + ear, 0, 1), (outer + ear, -foot, 2), (outer, -foot, 3), (outer, -foot - 6), (-outer, -foot - 6), (-outer, -foot, 3), (-outer - ear, -foot, 2)], w, "XY", 0)
        shape = take(join(strap, ears), rod(r, w + 2, (0, cy, -1)), slab(-r, r, cy, 1 if v.standoff < 1 else -v.standoff, -1, w + 1))
        spots = [-(outer + ear / 2), outer + ear / 2]
        shape = take(shape, *[k.screw(v.screw, (s, -foot, w / 2), (0, 1, 0), foot + 1) for s in spots])
        k.must_fit("grip", "slide", (-r - t - 2, r + t + 2, cy - r - t - 2, 0, 0, 5), "Paso del tubo", "Room for the tube", "main")
    k.body("main", shape, "Abrazadera", "Clip", down=(0, 0, -1))
    k.ghost(rod(v.diameter / 2, w * 3, (0, cy, -w)))
    k.needs(f"Tornillo de {v.screw:g} × 30 mm con taco".replace(".", ","), f"{v.screw:g} × 30 mm screw with plug", len(spots))
    k.dim("diameter", (-v.diameter / 2, cy, w), (v.diameter / 2, cy, w), out=(0, 0, 1), gap=max(6, w * 0.4), both=True, kind="diameter")
    k.dim("width", (r + t, cy, 0), (r + t, cy, w), out=(1, 0, 0), gap=10)
    k.dim("thick", (0, cy + r, w), (0, cy + r + t, w), out=(1, 0, 0), gap=r + t + 6) if v.style == "saddle" else None
    for s in spots:
        k.hold(s - 6, s + 6, -4, 0.5, w / 2 - 6, w / 2 + 6)
    k.load(-r, r, cy - r - 0.5, cy + r + 0.5, 0, w, (0, -1, 0) if v.style == "saddle" else (0, 0, -1), v.load, "Peso del tubo", "Weight of the tube")


@recipe("rod_socket", "mounts", "Soporte de barra", "Rod socket",
        "barra de armario, barra de cortina, soporte de barra, soporte barra, barra ropero, perchero barra, closet rod, curtain rod, rod holder",
        [mm("diameter", 25, 6, 80, "Diámetro de la barra", "Rod diameter", "diámetro diametro barra ø diameter rod"), choice("top", "open", [("open", "Abierto por arriba", "Open on top", "abierto quitar"), ("closed", "Cerrado", "Closed", "cerrado")], "Forma", "Shape"),
         mm("depth", 18, 8, 80, "Fondo", "Depth", "fondo profundidad depth"), kg(15, 80), mm("wall", lambda v: 4 if v.load < 20 else 5.5, 2, 14, "Pared", "Wall", "pared wall", step=0.2), screw_size(4.0), count("copies", 2, 1, 10, "Unidades", "Units")],
        ask=[("diameter", "¿Qué diámetro tiene la barra?", "What is the diameter of the rod?", ("diameter",)), ("load", "¿Cuánta ropa o peso colgará en total?", "How much weight will hang from it?", ("load",))],
        order=("diameter", "depth"), stronger=("wall", "depth"), sample={})
def rod_socket(k, v):
    r = v.diameter / 2 + k.gap("slide")
    w, d, head = v.wall, v.depth, SCREWS[v.screw][0]
    plate, ring = max(4.0, w * 0.9), r + w
    big = ring + head + 7
    base = rod(big, plate, (0, 0, 0), (0, -1, 0))
    base = soften(base, 1.4, lambda p, t, e: abs(p[1] + plate) < 0.01)
    cup = rod(ring, d, (0, -plate + 0.01, 0), (0, -1, 0))
    flare = cone(ring + min(w, 5), ring, min(w, 5), (0, -plate + 0.01, 0), (0, -1, 0))   # the root is where it breaks: it is thicker there
    shape = join(base, cup, flare)
    cuts = [rod(r, d + 2, (0, -plate, 0), (0, -1, 0))]
    if v.top == "open":
        cuts.append(slab(-r, r, -plate - d - 2, -plate, 0, big + 2))
        cuts.append(prism([(-r - 0.01, ring + 2), (r + 0.01, ring + 2), (r + w * 0.8 + 2, ring * 1.0 + 2 + w), (-r - w * 0.8 - 2, ring + 2 + w)], d + 2, "XZ", -plate - d - 2))
    at = ring + (big - ring) / 2 + 0.6
    angles = (-90, 20, 160) if v.top == "open" else (-90, 30, 150)
    spots = [(at * math.cos(math.radians(g)), at * math.sin(math.radians(g))) for g in angles]
    cuts += [k.screw(v.screw, (x, -plate, z), (0, 1, 0), plate + 1) for x, z in spots]
    shape = take(shape, *cuts)
    shape = soften(shape, 1.0, lambda p, t, e: abs(p[1] + plate + d) < 0.01)
    k.body("main", shape, "Soporte", "Socket", down=(0, 1, 0), copies=v.copies)
    k.ghost(rod(v.diameter / 2, 120, (0, -plate - 0.5, 0), (0, -1, 0)))
    k.needs(f"Tornillo de {v.screw:g} × 30 mm".replace(".", ","), f"{v.screw:g} × 30 mm screw", 3 * v.copies)
    k.dim("diameter", (-v.diameter / 2, -plate - d, 0), (v.diameter / 2, -plate - d, 0), out=(0, -1, 0), gap=8, both=True, kind="diameter")
    k.dim("depth", (ring, -plate, 0), (ring, -plate - d, 0), out=(1, 0, 0), gap=12)
    k.dim("wall", (0, -plate - d, -r), (0, -plate - d, -r - w), out=(1, 0, 0), gap=ring + 8)
    for x, z in spots:
        k.hold(x - 6, x + 6, -plate - 0.5, 0.5, z - 6, z + 6)
    k.load(-r, r, -plate - d, -plate - d * 0.3, -r - 0.8, -r * 0.6, (0, 0, -1), v.load / 2, "Peso en este extremo", "Weight on this end")
    k.must_fit("rod", "slide", (-ring - 1, ring + 1, -plate - d - 1, -plate - d + 5, -ring - 1, ring + 1), "Paso de la barra", "Room for the rod", "main")


@recipe("phone_stand", "mounts", "Atril para móvil o tableta", "Phone or tablet stand",
        "móvil, movil, teléfono, telefono, tableta, tablet, atril, soporte móvil, soporte para el móvil, soporte tablet, libro de cocina, ipad, phone stand, tablet stand, book stand",
        [mm("thick_device", 11, 4, 45, "Grosor con funda", "Thickness with its case", "grosor grueso funda espesor thick case"), mm("tall", 95, 40, 260, "Alto del respaldo", "Height of the back", "alto altura respaldo height"),
         mm("width", 72, 25, 240, "Ancho del atril", "Width of the stand", "ancho anchura width"), deg("angle", 66, 40, 82, "Inclinación", "Tilt", "ángulo angulo inclinación inclinacion grados angle tilt"),
         yes("cable", True, "Paso para el cable", "Cable slot", "cable cargar carga cargador charge"), mm("lip", 13, 5, 50, "Alto del borde", "Height of the lip", detail=True), mm("thick", 4.4, 2.4, 12, "Grosor", "Thickness", step=0.2, detail=True)],
        ask=[("thick_device", "¿Qué grosor tiene con la funda?", "How thick is it with its case?", ("thick_device",)), ("cable", "¿Lo vas a cargar mientras está puesto?", "Will it charge while it stands there?", ("cable",))],
        order=("thick_device", "width", "tall"), stronger=("thick",))
def phone_stand(k, v):
    a, t, w = math.radians(v.angle), v.thick, v.width
    room = v.thick_device + 2 * k.gap("loose") + 0.8
    up, seat = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    b = (0.0, t * 1.15)
    c = (b[0] + seat[0] * (room + t), b[1] + seat[1] * (room + t))
    tip = (c[0] + up[0] * v.lip, c[1] + up[1] * v.lip)
    top = (b[0] + up[0] * v.tall, b[1] + up[1] * v.tall)
    rear = (top[0] + v.tall * 0.30, t / 2)
    front = (min(c[0] - 2, -v.tall * 0.12), t / 2)
    half = (b[0] + up[0] * v.tall * 0.5, b[1] + up[1] * v.tall * 0.5)
    strip = join(prism(ribbon([tip, (*c, t * 0.9), (*b, t * 0.75), half], t, "YZ", round_ends=False), w, "YZ", -w / 2),
                 prism(ribbon([half, (*top, t * 1.7), (*rear, t * 1.7), front], t, "YZ", round_ends=False), w, "YZ", -w / 2))
    wedge = prism([(c[0] + 1, c[1]), (b[0], b[1]), (b[0], 0.4), (front[0] + t * 0.4, 0.4)], w, "YZ", -w / 2)
    shape = join(strip, wedge)
    if v.cable:                                                          # through the lip and the seat, down to the foot
        shape = take(shape, prism(rect(-7, 7, t, c[1] + v.lip + t, 2.5), b[0] + t * 0.4 - (c[0] - v.lip - 2 * t), "XZ", c[0] - v.lip - 2 * t))
    k.body("main", shape, "Atril", "Stand", down=(-1, 0, 0))
    s = room / 2 + t / 2
    mid = (b[0] + seat[0] * s + up[0] * (t / 2), b[1] + seat[1] * s + up[1] * (t / 2))
    tall = v.tall * 1.45
    half = v.thick_device / 2
    device = prism([(mid[0] + seat[0] * half, mid[1] + seat[1] * half, 1), (mid[0] - seat[0] * half, mid[1] - seat[1] * half, 1), (mid[0] - seat[0] * half + up[0] * tall, mid[1] - seat[1] * half + up[1] * tall, 1),
                    (mid[0] + seat[0] * half + up[0] * tall, mid[1] + seat[1] * half + up[1] * tall, 1)], max(w * 0.98, 70), "YZ", -max(w * 0.98, 70) / 2)
    k.ghost(device)
    e = (mid[0] + up[0] * v.lip * 1.1, mid[1] + up[1] * v.lip * 1.1)
    k.dim("thick_device", (w / 2, e[0] - seat[0] * half, e[1] - seat[1] * half), (w / 2, e[0] + seat[0] * half, e[1] + seat[1] * half), out=(1, 0, 0), gap=10)
    k.dim("tall", (-w / 2, *b), (-w / 2, *top), out=(-1, 0, 0), gap=10)
    k.dim("width", (-w / 2, front[0], 0), (w / 2, front[0], 0), out=(0, -1, 0), gap=12, both=True)
    k.hold(-w / 2, w / 2, front[0] - t, rear[0] + t, -0.6, 0.6)
    m = 0.62
    k.load(-w / 2, w / 2, b[0] + up[0] * v.tall * m - 6, b[0] + up[0] * v.tall * m + 6, b[1] + up[1] * v.tall * m - 6, b[1] + up[1] * v.tall * m + 6, (0, 0.5, -0.86), 1.5, "Un dedo apretando la pantalla", "A finger pressing the screen", brief=True)


@recipe("tool_rack", "mounts", "Colgador de herramientas", "Tool rack",
        "colgador de herramientas, destornilladores, alicates, brochas, pinceles, cepillos de dientes, cepillo, gubias, portaherramientas, tool rack, toothbrush, screwdriver holder, brush holder",
        [mm("diameter", 12, 3, 60, "Diámetro del hueco", "Hole diameter", "diámetro diametro ø hueco agujero diameter hole"), count("holes", 6, 1, 30, "Huecos", "Holes", "huecos agujeros herramientas unidades destornilladores cepillos pinceles brochas holes tools"),
         mm("pitch", lambda v: max(v.diameter + 8, 24), 8, 120, "Separación", "Spacing", "separación distancia entre spacing"), yes("open", False, "Abiertos por delante", "Open at the front", "abierto abiertos ranura open slot"),
         fixing(hidden=False), mm("thick", 5, 2.4, 14, "Grosor", "Thickness", step=0.2), kg(3, 30), screw_size(when=("fix", ("screws",)))],
        ask=[("holes", "¿Cuántas herramientas?", "How many tools?", ("holes",)), ("diameter", "¿Qué diámetro tiene el mango más grueso que debe pasar?", "What is the widest shaft that has to go in?", ("diameter",)), ("fix", "¿Con tornillos o pegado?", "Screws or adhesive?", ("fix",))],
        order=("holes", "diameter", "pitch"), stronger=("thick",))
def tool_rack(k, v):
    t, n, d = v.thick, v.holes, v.diameter + 2 * k.gap("loose")
    need(v.pitch >= d + 3, "Los huecos se tocan: sepáralos más", "The holes touch: space them out", "pitch")
    length = v.pitch * n + 6
    deep = d + 9 + 7
    back = max(34, d * 1.3)
    x = length / 2
    shelf = slab(-x, x, -t - deep, 0, 0, t)
    shelf = soften(shelf, min(9, deep / 3), lambda p, g, e: g[2] > 0.99 and p[1] < -t)
    shape = join(shelf, slab(-x, x, -t, 0, 0, back, 7, "y"), slab(-x, x, -t, 0, 0, back / 2))
    gusset = min(back - t - 14, deep - 6)
    if gusset > 6:
        spots = [-x + 1.6, x - 1.6] + [(-n / 2 + i) * v.pitch for i in range(2, n - 1, 2)]
        shape = join(shape, *[prism([(-t + 0.5, t - 0.5), (-t - gusset, t - 0.5), (-t - gusset, t + 0.6), (-t, t + gusset), (-t + 0.5, t + gusset)], 3.2, "YZ", s - 1.6) for s in spots])
    cuts = []
    cy = -t - 7 - d / 2
    for i in range(n):
        cx = (-(n - 1) / 2 + i) * v.pitch
        cuts.append(rod(d / 2, back, (cx, cy, -1)))
        if v.open:
            mouth = d * 0.72
            cuts.append(slab(cx - mouth / 2, cx + mouth / 2, -t - deep - 1, cy, -1, back))
    if v.fix == "screws":
        z = back - SCREWS[v.screw][0] / 2 - 4
        spots = [-x + v.pitch * 0.5 + 3, x - v.pitch * 0.5 - 3] + ([0] if length > 260 else [])
        spots = [min(max(s, -x + 9), x - 9) for s in spots] if n > 1 else [0]
        cuts += [k.screw(v.screw, (s, -t, z), (0, 1, 0), t + 1) for s in spots]
        k.needs(f"Tornillo de {v.screw:g} × 30 mm con taco".replace(".", ","), f"{v.screw:g} × 30 mm screw with plug", len(spots))
        for s in spots:
            k.hold(s - 6, s + 6, -t - 0.5, 0.5, z - 6, z + 6)
        k.hold(-x, x, -0.6, 0.6, 0, back * 0.2)
    else:
        k.needs("Cinta de doble cara de espuma", "Double-sided foam tape")
        k.hold(-x, x, -0.6, 0.6, 0, back)
    k.body("main", take(shape, *cuts), "Colgador", "Rack", down=(0, 0, -1))
    first = -(n - 1) / 2 * v.pitch
    k.dim("diameter", (first - v.diameter / 2, cy, 0), (first + v.diameter / 2, cy, 0), out=(0, -1, 0), gap=d / 2 + 14, both=True, kind="diameter")
    if n > 1:
        k.dim("pitch", (first + v.pitch, cy, 0), (first + 2 * v.pitch if n > 2 else first, cy, 0), out=(0, -1, 0), gap=d / 2 + 26)
    k.dim("thick", (x, -t - deep, 0), (x, -t - deep, t), out=(1, 0, 0), gap=9)
    k.load(-x, x, -t - deep, cy + d / 2, t - 0.6, t + 0.6, (0, 0, -1), v.load, "Peso de las herramientas", "Weight of the tools")
    k.must_fit("hole", "loose", (first - d / 2 - 3, first + d / 2 + 3, cy - d / 2 - 3, cy + d / 2 + 3, 0, 4), "Hueco de la herramienta", "Tool hole", "main")


@recipe("under_desk", "mounts", "Soporte bajo la mesa", "Under-desk holder",
        "bajo la mesa, debajo de la mesa, bajo mesa, debajo del escritorio, regleta, portátil debajo, cargador del portátil, under desk, power strip holder",
        [mm("width", 60, 10, 380, "Ancho", "Width", "ancho anchura width"), mm("height", 45, 5, 200, "Alto", "Height", "alto altura grosor height thick"), mm("length", 40, 12, 200, "Largo del soporte", "Length of the holder", "largo longitud length"),
         kg(2, 30), mm("thick", lambda v: min(8, max(3, 2.4 + v.width * 0.014 + v.load * 0.12)), 2, 14, "Grosor", "Thickness", step=0.2), count("copies", 2, 1, 8, "Unidades", "Units"), screw_size(3.5)],
        ask=[("size", "¿Cuánto mide lo que va colgado? Ancho y alto", "How big is what hangs there? Width and height", ("width", "height")), ("load", "¿Cuánto pesa?", "How heavy is it?", ("load",))],
        order=("width", "height", "length"), stronger=("thick", "length"))
def under_desk(k, v):
    c, t, ear = k.gap("loose") + 0.3, v.thick, SCREWS[v.screw][0] + 8
    x, h, y = v.width / 2 + c, v.height + 2 * c, v.length
    out = [(-x - t - ear, 0, 1), (-x - 0, 0, 3), (-x, -h, 3), (x, -h, 3), (x, 0, 3), (x + t + ear, 0, 1), (x + t + ear, -t, 2.5), (x + t, -t, 4), (x + t, -h - t, 3 + t), (-x - t, -h - t, 3 + t), (-x - t, -t, 4), (-x - t - ear, -t, 2.5)]
    shape = prism(out, y, "XZ", 0)
    spots = [(s * (x + t + ear / 2 + 0.6), q) for s in (1, -1) for q in ([y / 2] if y < 45 else [10, y - 10])]
    cuts = [k.screw(v.screw, (sx, sy, -t), (0, 0, 1), t + 1) for sx, sy in spots]
    if v.width > 70 and y > 30:
        cuts += slots(-x + 8, x - 8, 7, y - 7, 9, 7, t + 2, "XY", -h - t - 1)
    k.body("main", take(shape, *cuts), "Soporte", "Holder", down=(0, 1, 0), copies=v.copies)
    k.ghost(slab(-v.width / 2, v.width / 2, -y * 0.6, y * 1.6, -h + 0.01, -h + v.height, 3, "y"))
    k.needs(f"Tornillo de {v.screw:g} × 16 mm".replace(".", ","), f"{v.screw:g} × 16 mm screw", len(spots) * v.copies)
    k.dim("width", (-v.width / 2, 0, -h - t), (v.width / 2, 0, -h - t), out=(0, 0, -1), gap=10, both=True)
    k.dim("height", (x + t, 0, -h), (x + t, 0, -h + v.height), out=(1, 0, 0), gap=ear + 8)
    k.dim("length", (-x - t, 0, -h - t), (-x - t, y, -h - t), out=(-1, 0, 0), gap=10)
    for sx, sy in spots:
        k.hold(sx - 6, sx + 6, sy - 6, sy + 6, -t - 0.5, 0.5)
    k.load(-x, x, 0, y, -h - 0.6, -h + 0.6, (0, 0, -1), v.load / v.copies, "Peso colgado", "Hanging weight")
