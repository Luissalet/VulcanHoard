"""Boxes: with a lid that clicks, for a circuit board, and with a sliding lid."""
from __future__ import annotations

from ..catalog import choice, count, metric, mm, recipe, yes
from ..kit import METRIC, common, join, move, need, prism, rect, rod, slab, soften, take, turn
from .mounts import slots


def _shell(x, y, h, w, floor, r):
    """An open box: inner half sizes, inner height, wall, floor and inner corner radius. The floor meets the walls with a round."""
    outer = soften(slab(-x - w, x + w, -y - w, y + w, 0, h + floor, r + w), min(1.0, floor * 0.5), lambda c, d, e: abs(c[2]) < 0.01, chamfer=True)
    inner = slab(-x, x, -y, y, floor, h + floor + 1, max(0.4, r))
    inner = soften(inner, min(1.6, x * 0.3, y * 0.3, max(0.1, r * 0.8)), lambda c, d, e: abs(c[2] - floor) < 0.01)
    return take(outer, inner)


def _dividers(x, y, h, floor, cols, rows, t):
    out = [slab(-x + 2 * x * i / cols - t / 2, -x + 2 * x * i / cols + t / 2, -y - 0.2, y + 0.2, floor - 0.2, floor + h) for i in range(1, cols)]
    return out + [slab(-x - 0.2, x + 0.2, -y + 2 * y * i / rows - t / 2, -y + 2 * y * i / rows + t / 2, floor - 0.2, floor + h) for i in range(1, rows)]


SIZE_ASK = ("size", "¿Qué tiene que caber dentro? Largo, ancho y alto", "What has to fit inside? Length, width and height", ("length", "width", "height"))


@recipe("snap_box", "boxes", "Caja con tapa que hace clic", "Box with a snap lid",
        "caja con tapa, caja, cajita, estuche, caja a presión, caja encaje, caja para tornillos, caja para guardar, pastillero, box with lid, snap box, case",
        [mm("length", 80, 12, 300, "Largo por dentro", "Inner length", "largo longitud length long"), mm("width", 50, 12, 300, "Ancho por dentro", "Inner width", "ancho anchura width"), mm("height", 30, 6, 250, "Alto por dentro", "Inner height", "alto altura height tall"),
         mm("wall", 1.7, 0.8, 8, "Pared", "Wall", "pared wall", step=0.1), mm("corner", 4, 0.5, 60, "Radio de las esquinas", "Corner radius", "radio esquinas corner", detail=True), count("cols", 1, 1, 10, "Compartimentos a lo largo", "Compartments along", "compartimentos huecos divisiones compartments"),
         count("rows", 1, 1, 10, "Compartimentos a lo ancho", "Compartments across"), yes("lid", True, "Tapa", "Lid", detail=True), mm("snap", 0.45, 0.1, 1.5, "Fuerza del clic", "Strength of the click", step=0.05, detail=True)],
        ask=[SIZE_ASK, ("cols", "¿Cuántos compartimentos?", "How many compartments?", ("cols",))],
        order=("length", "width", "height"), stronger=("wall",), sample={"length": 70, "width": 45, "height": 24})
def snap_box(k, v):
    x, y, h, w = v.length / 2, v.width / 2, v.height, v.wall
    floor = max(1.2, w * 0.9)
    lip = min(6.0, max(3.6, h * 0.25))                                   # the rim of the lid that goes inside
    r = min(v.corner, x * 0.9, y * 0.9)
    box = _shell(x, y, h, w, floor, r)
    parts = _dividers(x, y, h - lip - 0.4, floor, v.cols, v.rows, max(1.0, w * 0.7))
    if parts:
        box = join(box, *parts)
    top = floor + h
    c = k.gap("snug")
    bead, z = min(v.snap, w * 0.45), top - lip * 0.62
    long_x = x >= y
    span, side = min(max(x, y) * 1.1, 24), y if long_x else x

    def ridges(depth, grow, distance):
        """A rounded ridge on the two long sides, seen from the middle of the box."""
        one = prism([(-0.6, z - depth - grow - 0.6), (0, z - depth - grow), (depth + grow, z), (0, z + depth + grow), (-0.6, z + depth + grow + 0.6)], span + 2 * grow, "XZ", -span / 2 - grow)
        return [turn(move(one, x=distance), a) for a in ((90, 270) if long_x else (0, 180))]

    if not v.lid:
        k.body("box", box, "Caja", "Box")
    else:
        thumb = slab(-7, 7, -y - w - 1, -y - w + 0.9, top - 1.4, top + 1) if long_x else slab(-x - w - 1, -x - w + 0.9, -7, 7, top - 1.4, top + 1)
        k.body("box", take(box, *ridges(bead, 0.12, side), thumb), "Caja", "Box")          # with a notch for the nail under the lid
        t = max(1.4, w * 0.9)
        plate = soften(slab(-x - w, x + w, -y - w, y + w, top, top + t, r + w), min(1.0, t * 0.5), lambda p, d, e: abs(p[2] - top - t) < 0.01)
        rim_w = max(k.walls(3), 1.2)
        rim = prism(rect(-x + c, x - c, -y + c, y - c, max(0.3, r - c)), lip, "XY", top - lip, holes=[rect(-x + c + rim_w, x - c - rim_w, -y + c + rim_w, y - c - rim_w, max(0.2, r - c - rim_w))])
        rim = soften(rim, 0.5, lambda p, d, e: abs(p[2] - top + lip) < 0.01, chamfer=True)
        k.body("lid", join(plate, rim, *ridges(bead, 0.0, side - c)), "Tapa", "Lid", down=(0, 0, 1), apart=(0, 0, h * 0.7 + 12))
        crop = (-12, 12, -y - w - 1, -y + rim_w + c + 1.5, top - lip - 2.5, top + t) if long_x else (-x - w - 1, -x + rim_w + c + 1.5, -12, 12, top - lip - 2.5, top + t)
        k.must_fit("lid", "snug", crop, "Clic de la tapa", "Click of the lid", "lid", "box")
    k.dim("length", (-x, -y - w, floor), (x, -y - w, floor), out=(0, -1, 0), gap=12, both=True, body="box")
    k.dim("width", (x + w, -y, floor), (x + w, y, floor), out=(1, 0, 0), gap=12, both=True, body="box")
    k.dim("height", (-x - w, -y, floor), (-x - w, -y, top), out=(-1, 0, 0), gap=10, body="box")
    k.dim("wall", (x, y, top), (x + w, y, top), out=(0, 1, 0), gap=w + 8, body="box")


@recipe("electronics_box", "boxes", "Caja para una placa", "Circuit board box",
        "caja para placa, caja electrónica, caja para sensor, raspberry, arduino, esp32, placa electrónica, circuito, carcasa, caja con tornillos, enclosure, electronics box, pcb case, raspberry pi case",
        [mm("length", 85, 15, 260, "Largo de la placa", "Board length", "largo longitud length"), mm("width", 56, 12, 220, "Ancho de la placa", "Board width", "ancho anchura width"), mm("height", 24, 6, 160, "Alto sobre la placa", "Height over the board", "alto altura height"),
         mm("inset", 3.5, 1, 40, "Del borde al agujero", "Edge to hole", "borde agujero inset", step=0.1), metric("board_screw", 2.5, "Tornillo de la placa", "Board screw", detail=True), mm("standoff", 5, 2, 40, "Separación por debajo", "Room underneath", "separación debajo", detail=True),
         mm("wall", 2.0, 1.2, 8, "Pared", "Wall", "pared wall", step=0.1), choice("close", "tap", [("tap", "Tornillo directo", "Screw into plastic", "tornillo directo"), ("insert", "Inserto roscado", "Threaded insert", "inserto insertos insert")], "Cierre", "Closing"),
         mm("port", 12, 0, 80, "Ancho de la salida de cables", "Cable opening width", "cable salida conector usb port opening"), mm("port_height", 8, 2, 60, "Alto de la salida", "Opening height", detail=True), yes("vents", True, "Ranuras de ventilación", "Air slots", "ventilación ranuras vents"),
         yes("ears", False, "Orejas para la pared", "Wall ears", "pared orejas atornillar ears wall")],
        ask=[("size", "¿Cuánto mide la placa? Largo, ancho y alto de lo que lleva encima", "How big is the board? Length, width and the height of what sits on it", ("length", "width", "height")), ("inset", "¿A cuánto del borde están sus agujeros?", "How far from the edge are its holes?", ("inset",)),
             ("port", "¿Qué ancho necesita la salida de cables?", "How wide is the cable opening?", ("port",))],
        order=("length", "width", "height"), stronger=("wall",), sample={"length": 70, "width": 50, "height": 18})
def electronics_box(k, v):
    c, w, m3, post = k.gap("loose"), v.wall, METRIC[3.0], 4.4              # post: radius of the corner posts of the lid
    x, y = v.length / 2 + c + 0.4 + post * 1.15, v.width / 2 + c + 0.4
    floor, board = max(1.8, w * 0.9), 1.6
    h = v.standoff + board + v.height
    top = floor + h
    need(v.inset < min(v.length, v.width) / 2, "Los agujeros quedan fuera de la placa", "The holes fall outside the board", "inset")
    spots = [(a * (x - post * 0.55), b * (y - post * 0.55)) for a in (1, -1) for b in (1, -1)]
    holes = [(a * (v.length / 2 - v.inset), b * (v.width / 2 - v.inset)) for a in (1, -1) for b in (1, -1)]
    bs = METRIC[v.board_screw]
    r_stand = max(v.board_screw * 0.5 + 1.6, bs["tap"] / 2 + k.walls(3))
    inside = slab(-x - w * 0.5, x + w * 0.5, -y - w * 0.5, y + w * 0.5, 0.4, top, 3)
    box = join(_shell(x, y, h, w, floor, 2.5), *[common(rod(post, h, (px, py, floor)), inside) for px, py in spots], *[rod(r_stand, v.standoff, (px, py, floor - 0.01)) for px, py in holes])
    cuts = [rod(k.hole(bs["tap"]) / 2, v.standoff + floor, (px, py, 1.0)) for px, py in holes]
    drill, deep = (m3["insert"][0], m3["insert"][1] + 1.5) if v.close == "insert" else (k.hole(m3["tap"]), 12.0)
    deep = min(deep, h - 1)
    cuts += [rod(drill / 2, deep + 1, (px, py, top - deep)) for px, py in spots]
    if v.port > 0:
        z0 = floor + v.standoff + board - 1.0
        cuts.append(prism(rect(-v.port / 2, v.port / 2, z0, min(z0 + v.port_height, top - 2), 1.5), w + 3, "XZ", -y - w - 1.5))
    box = take(box, *cuts)
    if v.ears:
        ear = take(prism([(x + w - 0.5, -9), (x + w + 14, -9, 5), (x + w + 14, 9, 5), (x + w - 0.5, 9)], 3.4), k.screw(4.0, (x + w + 7.5, 0, 3.4), (0, 0, -1), 5))
        box = join(box, ear, turn(ear, 180))
        k.needs("Tornillo de 4 mm, a la pared", "4 mm screw, to the wall", 2)
    k.body("box", box, "Caja", "Box")
    t, g = max(2.4, w), k.gap("slide")
    lid = soften(slab(-x - w, x + w, -y - w, y + w, top, top + t, 2.5 + w), 1.0, lambda p, d, e: abs(p[2] - top - t) < 0.01)
    rim = prism(rect(-x + g, x - g, -y + g, y - g, 2.4), 2.0, "XY", top - 2.0, holes=[rect(-x + g + 1.4, x - g - 1.4, -y + g + 1.4, y - g - 1.4, 1.2)])
    lid = join(lid, take(rim, *[rod(post + 0.6, 4, (px, py, top - 3)) for px, py in spots]))
    cuts = [k.screw(3.0, (px, py, top + t), (0, 0, -1), t + 1) for px, py in spots]
    if v.vents:
        cuts += slots(-v.length * 0.32, v.length * 0.32, -v.width * 0.27, v.width * 0.27, 2.4, 3.2, t + 2, "XY", top - 1)
    k.body("lid", take(lid, *cuts), "Tapa", "Lid", down=(0, 0, 1), apart=(0, 0, h * 0.8 + 14))
    k.ghost(slab(-v.length / 2, v.length / 2, -v.width / 2, v.width / 2, floor + v.standoff, floor + v.standoff + board, 2))
    k.needs("Tornillo M3 × 10 mm, para la tapa", "M3 × 10 mm screw, for the lid", 4)
    k.needs(f"Tornillo M{v.board_screw:g} × 6 mm, para la placa".replace(".", ","), f"M{v.board_screw:g} × 6 mm screw, for the board", 4)
    if v.close == "insert":
        k.needs("Inserto roscado M3 de 5,7 mm", "M3 threaded insert, 5.7 mm", 4)
    z = floor + v.standoff + board
    k.dim("length", (-v.length / 2, -y - w, 0), (v.length / 2, -y - w, 0), out=(0, -1, 0), gap=14, both=True, body="box")
    k.dim("width", (x + w, -v.width / 2, 0), (x + w, v.width / 2, 0), out=(1, 0, 0), gap=14, both=True, body="box")
    k.dim("height", (-x - w, -y, z), (-x - w, -y, z + v.height), out=(-1, 0, 0), gap=10, body="box")
    if v.port > 0:
        k.dim("port", (-v.port / 2, -y - w, z + v.port_height), (v.port / 2, -y - w, z + v.port_height), out=(0, 0, 1), gap=6, both=True, body="box")
    px, py = spots[3]
    k.must_fit("lid", "slide", (px - post - w - 2, px + post + 9, py - post - w - 2, py + post + 9, top - 7, top + t), "Encaje de la tapa", "Fit of the lid", "lid", "box")


@recipe("sliding_box", "boxes", "Caja con tapa corredera", "Box with a sliding lid",
        "caja corredera, tapa corredera, tapa deslizante, plumier, caja de dominó, caja para dados, caja para cartas, sliding box, sliding lid, pencil case, card box, dice box",
        [mm("length", 90, 15, 300, "Largo por dentro", "Inner length", "largo longitud length"), mm("width", 55, 12, 240, "Ancho por dentro", "Inner width", "ancho anchura width"), mm("height", 25, 5, 200, "Alto por dentro", "Inner height", "alto altura height"),
         mm("wall", 2.4, 1.6, 8, "Pared", "Wall", "pared wall", step=0.1), count("cols", 1, 1, 10, "Compartimentos", "Compartments", "compartimentos huecos divisiones compartments"), mm("lid", 2.8, 2, 8, "Grosor de la tapa", "Lid thickness", step=0.1, detail=True)],
        ask=[SIZE_ASK, ("cols", "¿Cuántos compartimentos?", "How many compartments?", ("cols",))],
        order=("length", "width", "height"), stronger=("wall",), sample={"length": 80, "width": 48, "height": 20})
def sliding_box(k, v):
    x, y, h, w, t = v.length / 2, v.width / 2, v.height, v.wall, v.lid
    floor = max(1.4, w * 0.7)
    lean, rail = t * 0.55, min(w * 0.62, 1.6)                            # the sides of the lid lean in: it cannot come out upwards
    top = floor + h
    full = top + t
    box = soften(slab(-x - w, x + w, -y - w, y + w, 0, full, 3.0), 0.8, lambda p, d, e: abs(p[2]) < 0.01, chamfer=True)
    pocket = soften(slab(-x, x, -y, y, floor, top + 0.01, 1.5), 1.2, lambda p, d, e: abs(p[2] - floor) < 0.01)
    groove = prism([(-y - rail, top), (y + rail, top), (y + rail - lean, full + 0.01), (y + rail - lean, full + 1), (-y - rail + lean, full + 1), (-y - rail + lean, full + 0.01)], 2 * x + w + rail + 2, "YZ", -x - rail)
    c = k.gap("slide")
    half = min(12, y) / 2                                                # the bump that keeps it shut, near the mouth
    dent = rod(1.0, 2 * half + 1, (x + w * 0.45, -half - 0.5, top + 0.3), (0, 1, 0))
    box = take(box, pocket, groove, dent)
    parts = [slab(-x + 2 * x * i / v.cols - 0.7, -x + 2 * x * i / v.cols + 0.7, -y - 0.2, y + 0.2, floor - 0.2, top - 0.4) for i in range(1, v.cols)]
    k.body("box", join(box, *parts), "Caja", "Box")
    lid = prism([(-y - rail + c, top + c * 0.5), (y + rail - c, top + c * 0.5), (y + rail - lean - c, full), (-y - rail + lean + c, full)], 2 * x + w + rail - c, "YZ", -x - rail + c)
    lid = take(lid, *[slab(x - 4 - i * 2.4, x - 3.2 - i * 2.4, -y * 0.4, y * 0.4, full - 0.7, full + 1, 0.39) for i in range(5)])
    bump = common(rod(0.9, 2 * half, (x + w * 0.45, -half, top + c * 0.5 + 0.35), (0, 1, 0)), slab(-500, 500, -500, 500, top - 5, top + t * 0.5))
    k.body("lid", join(lid, bump), "Tapa", "Lid", down=(0, 0, 1), apart=(x * 1.1, 0, 0))
    k.dim("length", (-x, -y - w, 0), (x, -y - w, 0), out=(0, -1, 0), gap=12, both=True, body="box")
    k.dim("width", (-x - w, -y, 0), (-x - w, y, 0), out=(-1, 0, 0), gap=12, both=True, body="box")
    k.dim("height", (-x - w, y + w, floor), (-x - w, y + w, top), out=(-1, 0, 0), gap=8, body="box")
    k.dim("wall", (x, -y - w, floor), (x + w, -y - w, floor), out=(0, -1, 0), gap=8, body="box")
    near = y + w + 1 if 2 * y < 45 else -y + 14
    k.must_fit("rail", "slide", (x - 15, x + w + 1, -y - w - 1, near, top - 3, full + 0.5), "Guía de la tapa", "Rail of the lid", "lid", "box")
