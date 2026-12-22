"""Hooks: on the wall, over a door or an edge, and hanging from a bar."""
from __future__ import annotations

import math

from ..catalog import count, fixing, kg, mm, recipe, screw_size
from ..kit import SCREWS, need, prism, ribbon, slab, soften, take


def _arm(load, reach, width, strong=22.0):
    """The thickness a hook needs at its root for the bending of its load, with room to spare."""
    t = math.sqrt(6 * load * 9.81 * reach * 3.8 / (width * strong))
    return t * (1 + 0.045 * max(0.0, t - 7))                             # a thick arm is mostly infill inside, which helps little


@recipe("wall_hook", "hooks", "Gancho de pared", "Wall hook",
        "gancho, colgador, percha, perchero, colgar, colgar abrigo, mochila, casco, auriculares, llaves, toalla, trapo, bolsa, alcayata, escarpia, colgar un cuadro, wall hook, coat hook, hanger",
        [mm("reach", 32, 8, 160, "Vuelo", "Reach", "vuelo saliente sale sobresale fondo reach"), kg(3, 40), fixing(hidden=False),
         mm("width", lambda v: 16 if v.load < 2 else 22 if v.load < 8 else 30 if v.load < 15 else 40, 8, 90, "Ancho", "Width", "ancho anchura width"),
         mm("thick", lambda v: min(18, max(4.5, _arm(v.load, v.reach, v.width))), 2.4, 30, "Grosor del brazo", "Arm thickness", "grosor grueso thick", step=0.2),
         mm("tip", lambda v: max(10, v.reach * 0.45), 3, 90, "Alto de la punta", "Height of the tip", detail=True), screw_size(when=("fix", ("screws",))), count("copies", 1, 1, 20, "Unidades", "Units", "unidades ganchos iguales")],
        ask=[("load", "¿Qué vas a colgar, o cuánto pesa?", "What will hang from it, or how heavy is it?", ("load",)), ("fix", "¿Con tornillos o pegado?", "Screws or adhesive?", ("fix",))],
        order=("reach", "width"), stronger=("thick", "width"), sample={"load": 5})
def wall_hook(k, v):
    t, w, reach = v.thick, v.width, v.reach
    head = SCREWS[v.screw][0]
    plate = max(4.0, min(7.0, t * 0.75))
    root = max(t * 1.55, 12)                                             # the arm grows towards the wall: that is where it bends most
    room = (head + 4) * 2 + 10 if v.fix == "screws" else max(38, 9 + v.load * 9)
    top = root + room
    end = plate + reach + t * 0.8
    outline = [(0, 0, 1.5), (0, top, 1.5), (-plate, top, plate * 0.6), (-plate, root, min(7, room / 4)), (-(end - t * 0.8), root, min(reach * 0.35, 9)), (-(end - t * 0.8), root + v.tip, t * 0.35),
               (-end, root + v.tip, t * 0.4), (-end, root - t, min(reach * 0.6, 16)), (-plate - reach * 0.12, 0, 8)]
    shape = prism(outline, w, "YZ", -w / 2)
    shape = soften(shape, min(1.6, t * 0.22), lambda c, d, e: abs(abs(c[0]) - w / 2) < 0.01 and c[1] < -plate * 0.9 and c[2] > root * 0.6)
    if v.fix == "screws":
        need(w > head + 3, "Con ese ancho no cabe la cabeza del tornillo", "The head of the screw does not fit in that width", "width")
        spots = [root + head / 2 + 9, top - head / 2 - 3.5]
        shape = take(shape, *[k.screw(v.screw, (0, -plate, z), (0, 1, 0), plate + 1) for z in spots])
        for z in spots:
            k.hold(-6, 6, -plate - 0.5, 0.5, z - 6, z + 6)
        k.hold(-w, w, -0.6, 0.6, 0, root * 0.35)
        k.needs(f"Tornillo de {v.screw:g} × 40 mm con taco".replace(".", ","), f"{v.screw:g} × 40 mm screw with plug", 2 * v.copies)
    else:
        k.hold(-w, w, -0.6, 0.6, 0, top)
        k.needs("Adhesivo de montaje o cinta de doble cara", "Mounting tape or adhesive", v.copies)
    k.body("main", shape, "Gancho", "Hook", down=(-1, 0, 0), copies=v.copies)
    k.dim("reach", (w / 2, -plate, root), (w / 2, -plate - reach, root), out=(1, 0, 0), gap=12)
    k.dim("width", (-w / 2, 0, top), (w / 2, 0, top), out=(0, 0, 1), gap=9, both=True)
    k.dim("tip", (w / 2, -end, root), (w / 2, -end, root + v.tip), out=(0, -1, 0), gap=9)
    k.load(-w, w, -plate - reach - 0.1, -plate - reach * 0.6, root - 0.6, root + 0.9, (0, 0, -1), v.load, "Peso colgado", "Hanging weight")


@recipe("over_hook", "hooks", "Gancho para puerta o canto", "Over-the-door hook",
        "gancho puerta, colgador de puerta, gancho para la puerta, encima de la puerta, canto, tablero, mesa, escritorio, mampara, radiador, balcón, over the door hook, desk hook, door hanger",
        [mm("edge", 40, 2, 120, "Grosor de la puerta o el canto", "Thickness of the door or edge", "grosor espesor puerta canto tablero mesa thickness door"), kg(3, 30), mm("reach", 36, 10, 140, "Vuelo del gancho", "Reach of the hook", "vuelo reach"),
         mm("drop", lambda v: max(45, v.reach * 1.3), 15, 260, "Caída por delante", "Drop at the front", "caída bajada drop"), mm("back", lambda v: max(28, v.edge * 0.8), 8, 200, "Caída por detrás", "Drop at the back", detail=True),
         mm("width", lambda v: 20 if v.load < 5 else 32, 8, 90, "Ancho", "Width", "ancho anchura width"), mm("thick", lambda v: min(12, max(3.2, _arm(v.load, v.reach, v.width) * 0.92)), 1.6, 20, "Grosor", "Thickness", step=0.2)],
        ask=[("edge", "¿Qué grosor tiene la puerta o el tablero?", "How thick is the door or the board?", ("edge",)), ("load", "¿Cuánto peso va a colgar?", "How much weight will hang from it?", ("load",))],
        order=("edge", "drop", "reach"), stronger=("thick", "width"), material="petg")
def over_hook(k, v):
    c = k.gap("slide")
    t, w, inside = v.thick, v.width, v.edge + 2 * c
    r = min(t * 1.2, inside * 0.45)
    path = [(inside + t / 2, -v.back), (inside + t / 2, t / 2, r), (-t / 2, t / 2, r), (-t / 2, -v.drop - t / 2, min(v.reach * 0.48, 16)),
            (-t / 2 - v.reach - t, -v.drop - t / 2, min(v.reach * 0.48, 16)), (-t / 2 - v.reach - t, -v.drop + v.reach * 0.5)]
    shape = prism(ribbon(path, t, "YZ"), w, "YZ", -w / 2)
    shape = soften(shape, min(1.0, t * 0.22), lambda p, d, e: abs(abs(p[0]) - w / 2) < 0.01)
    k.body("main", shape, "Gancho", "Hook", down=(-1, 0, 0))
    k.ghost(slab(-w * 1.6, w * 1.6, c, inside - c, -max(v.back, v.drop) * 1.5, 0))
    k.dim("edge", (w / 2, c, 0), (w / 2, inside - c, 0), out=(0, 0, 1), gap=t + 12)
    k.dim("drop", (w / 2, -t, 0), (w / 2, -t, -v.drop), out=(1, 0, 0), gap=12)
    k.dim("reach", (w / 2, -t, -v.drop), (w / 2, -t - v.reach, -v.drop), out=(0, 0, -1), gap=t + 9)
    k.dim("width", (-w / 2, -t, -v.drop * 0.45), (w / 2, -t, -v.drop * 0.45), out=(0, -1, 0), gap=v.reach + 6, both=True)
    k.hold(-w, w, 0, inside, -0.6, 0.6)
    k.hold(-w, w, inside - 0.6, inside + 0.6, -v.back, -v.back * 0.6)
    k.hold(-w, w, -0.6, 0.6, -v.drop, -v.drop * 0.8)
    k.load(-w, w, -t - v.reach * 0.75, -t - v.reach * 0.25, -v.drop - 0.6, -v.drop + 1.2, (0, 0, -1), v.load, "Peso colgado", "Hanging weight")
    k.must_fit("edge", "slide", (-w / 2 - 1, -w / 2 + 5, -t - 1, inside + t + 1, -12, t + 1), "Ajuste en el canto", "Fit on the edge", "main")


@recipe("s_hook", "hooks", "Gancho en S", "S hook",
        "gancho en s, gancho s, ese, colgar de una barra, colgar de la barra, cocina utensilios, ollas, sartenes, macetas, s hook, hang from a bar, pan hook, rail hook, gancho para barra",
        [mm("bar", 20, 3, 90, "Diámetro de la barra", "Bar diameter", "barra diámetro diametro ø bar rod diameter"), mm("opening", 30, 5, 120, "Hueco de abajo", "Lower opening", "hueco abajo gancho opening"),
         kg(3, 40), mm("width", lambda v: 10 if v.load < 5 else 16 if v.load < 12 else 24, 4, 50, "Ancho", "Width", "ancho width"), mm("thick", lambda v: min(16, max(4.5, _arm(v.load, max(v.opening, v.bar) / 2 + 5, v.width, 15))), 2.4, 24, "Grosor", "Thickness", "grosor thick", step=0.2),
         mm("length", lambda v: max(80, math.ceil(v.bar + v.opening + 3 * v.thick + 8)), 25, 360, "Largo", "Length", "largo alto longitud length"), count("copies", 2, 1, 30, "Unidades", "Units", "unidades ganchos")],
        ask=[("bar", "¿Qué diámetro tiene la barra de la que cuelga?", "What is the diameter of the bar it hangs from?", ("bar",)), ("load", "¿Cuánto peso va a colgar?", "How much weight will hang from it?", ("load",))],
        order=("bar", "length", "opening"), stronger=("thick", "width"))
def s_hook(k, v):
    t, w = v.thick, v.width
    a, b = (v.bar / 2 + k.gap("loose")) + t / 2, v.opening / 2 + t / 2
    length = v.length
    need(length >= a + b + t + 2, f"Con esa barra y ese hueco, el gancho mide al menos {math.ceil(a + b + t + 2)} mm", f"With that bar and that opening, the hook is at least {math.ceil(a + b + t + 2)} mm long", "length")
    top, low = length - t / 2, t / 2
    path = [(2 * a, top - a * 1.45), (2 * a, top, a), (0, top, a), (0, low, b), (-2 * b, low, b), (-2 * b, low + b * 1.55)]
    shape = prism(ribbon(path, t, "XZ"), w, "XZ", -w / 2)
    shape = soften(shape, min(1.4, t * 0.25, w * 0.2), lambda p, d, e: abs(abs(p[1]) - w / 2) < 0.01)
    k.body("main", shape, "Gancho", "Hook", down=(0, 1, 0), copies=v.copies)
    k.ghost(_bar(v.bar / 2, a, top - t / 2 - v.bar / 2 - k.gap("loose"), w))
    k.dim("bar", (a - v.bar / 2, -w / 2, top - a), (a + v.bar / 2, -w / 2, top - a), out=(0, -1, 0), gap=8, both=True, kind="diameter")
    k.dim("opening", (-b - v.opening / 2, -w / 2, low + b), (-b + v.opening / 2, -w / 2, low + b), out=(0, -1, 0), gap=8, both=True)
    k.dim("length", (2 * a + t / 2, -w / 2, 0), (2 * a + t / 2, -w / 2, length), out=(1, 0, 0), gap=10)
    k.hold(a - t * 0.8, a + t * 0.8, -w, w, top - t / 2 - 0.8, top - t / 2 + 0.6)
    k.load(-b - t * 0.6, -b + t * 0.6, -w, w, low + t / 2 - 0.6, low + t / 2 + 0.9, (0, 0, -1), v.load, "Peso colgado", "Hanging weight")


def _bar(r, x, z, w):
    from ..kit import rod
    return rod(r, w * 9, (x, -w * 4.5, z), (0, 1, 0))
