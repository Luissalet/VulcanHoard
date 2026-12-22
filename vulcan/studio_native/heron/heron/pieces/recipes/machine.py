"""Mechanical parts: gears, a drawer pull, a vent grille and a mending plate."""
from __future__ import annotations

import math

from ..catalog import choice, count, kg, metric, mm, number, recipe, screw_size, yes
from ..kit import cq, METRIC, SCREWS, common, circle, hexagon, join, move, need, prism, rect, ribbon, rod, slab, soften, take, turn


def tooth_outline(m, z, backlash=0.0, pressure=20.0, shift=0.0):
    """The outline of an involute spur gear as one wire. ``backlash`` is taken from both flanks of every tooth."""
    a = math.radians(pressure)
    rp = m * z / 2
    rb = rp * math.cos(a)
    ra, rf = rp + m * (1 + shift), rp - m * (1.25 - shift)
    inv = math.tan(a) - a
    half = math.pi / (2 * z) + 2 * shift * math.tan(a) / z - backlash / (2 * rp)     # half of the tooth, as an angle at the pitch circle

    def flank(r):
        t = math.acos(min(1.0, rb / r))
        return half + inv - (math.tan(t) - t)

    while flank(ra) * ra < 0.12 * m:                                                 # never a pointed tooth
        ra -= 0.02 * m
    start = max(rb, rf)
    radii = [start + (ra - start) * (i / 6) ** 1.0 for i in range(7)]

    def at(r, angle):
        return cq.Vector(r * math.cos(angle), r * math.sin(angle), 0)

    edges = []
    for i in range(z):
        c, nxt = 2 * math.pi * i / z, 2 * math.pi * (i + 1) / z
        left = [at(r, c - flank(r)) for r in radii]
        right = [at(r, c + flank(r)) for r in reversed(radii)]
        foot_in, foot_out = c - flank(start), c + flank(start)
        if rf < start - 1e-6:
            edges.append(cq.Edge.makeLine(at(rf, foot_in), left[0]))
        edges.append(cq.Edge.makeSpline(left))
        edges.append(cq.Edge.makeThreePointArc(left[-1], at(ra, c), right[0]))
        edges.append(cq.Edge.makeSpline(right))
        if rf < start - 1e-6:
            edges.append(cq.Edge.makeLine(right[-1], at(rf, foot_out)))
        next_in = nxt - flank(start)
        edges.append(cq.Edge.makeThreePointArc(at(min(rf, start), foot_out), at(min(rf, start), (foot_out + next_in) / 2), at(min(rf, start), next_in)))
    return cq.Wire.assembleEdges(edges), rp, ra, rf


@recipe("gear", "machine", "Engranaje", "Gear",
        "engranaje, engranajes, piñón, pinon, rueda dentada, corona dentada, dientes, gear, spur gear, pinion, cog",
        [count("teeth", 24, 8, 160, "Dientes", "Teeth", "dientes teeth"), number("module", 1.5, 0.4, 8, "Módulo", "Module", "módulo modulo module", step=0.05), count("mate", 0, 0, 160, "Dientes de la pareja", "Teeth of its mate", "pareja otro mate second"), mm("width", 8, 2, 80, "Ancho", "Width", "ancho grosor espesor width thick"),
         mm("bore", 5, 0, 120, "Diámetro del eje", "Shaft diameter", "eje agujero interior bore shaft", step=0.05), choice("shaft", "round", [("round", "Redondo", "Round", "redondo"), ("d", "Con cara plana", "D shape", "plano d"), ("hex", "Hexagonal", "Hexagonal", "hexagonal")], "Eje", "Shaft"), mm("hub", 0, 0, 80, "Alto del cubo", "Hub height", "cubo hub", detail=True),
         yes("holes", True, "Aligerado", "Lightened", "aligerado huecos", detail=True)],
        ask=[("teeth", "¿Cuántos dientes?", "How many teeth?", ("teeth",)), ("module", "¿Qué módulo? Es el diámetro entre los dientes más dos", "Which module? It is the diameter divided by the teeth plus two", ("module",)), ("bore", "¿Qué diámetro tiene el eje?", "What is the diameter of the shaft?", ("bore",))],
        order=("teeth", "module", "width", "bore"), stronger=("width",), material="petg", sample={"teeth": 28, "mate": 14, "module": 2, "width": 10})
def gear(k, v):
    m, play = v.module, k.gap("snug") * 1.2
    need(m >= k.nozzle * 2, f"Con una boquilla de {k.nozzle:g} el módulo mínimo es {2 * k.nozzle:g}".replace(".", ","), f"A {k.nozzle:g} nozzle needs a module of at least {2 * k.nozzle:g}", "module")

    def wheel(z, bore, name, es, en, centre, spin):
        shift = max(0.0, (17 - z) / 17)                                  # few teeth would undercut: they are moved out
        outline, rp, ra, rf = tooth_outline(m, z, play, shift=shift * 0.6)
        body = prism(outline, v.width)
        r = bore / 2 + (k.gap("snug") if bore else 0)
        need(rf > r + 1.6, "El eje no deja material bajo los dientes", "The shaft leaves no material under the teeth", "bore")
        if v.hub > 0:
            body = join(body, rod(min(rf - 0.5, r + max(3, bore * 0.5)), v.hub + v.width, (0, 0, 0)))
        cuts, tall = [], v.width + v.hub + 2
        if bore:
            if v.shaft == "hex":
                cuts.append(hexagon(bore + 2 * k.gap("snug"), tall, (0, 0, -1)))
            elif v.shaft == "d":
                cuts.append(common(rod(r, tall, (0, 0, -1)), slab(-r - 1, r + 1, -r - 1, bore * 0.25 + k.gap("snug"), -1, tall)))
            else:
                cuts.append(rod(r, tall, (0, 0, -1)))
        inner, outer = r + max(3.0, bore * 0.45), rf - max(2.4, m * 1.3)
        if v.holes and outer - inner > 7:
            n, mid, hole = (6 if outer > 30 else 5), (inner + outer) / 2, (outer - inner) / 2
            hole = min(hole, mid * math.sin(math.pi / n) - 1.6)
            cuts += [rod(hole, v.width + 2, (mid * math.cos(2 * math.pi * i / n), mid * math.sin(2 * math.pi * i / n), -1)) for i in range(n)]
        body = turn(take(body, *cuts), spin)
        k.body(name, move(body, x=centre), es, en, apart=(centre * 0.25, 0, 0))
        return rp, ra, r, shift * 0.6

    rp, ra, r, s1 = wheel(v.teeth, v.bore, "gear", "Engranaje", "Gear", 0.0, 0.0)
    if v.mate:
        need(v.mate >= 8, "La pareja necesita 8 dientes o más", "The mate needs 8 teeth or more", "mate")
        s2 = max(0.0, (17 - v.mate) / 17) * 0.6
        a = math.radians(20)                                             # centre distance of two shifted gears with no play
        inv = 2 * math.tan(a) * (s1 + s2) / (v.teeth + v.mate) + math.tan(a) - a
        work = a
        for _ in range(30):
            work -= (math.tan(work) - work - inv) / (math.tan(work) ** 2)
        centre = m * (v.teeth + v.mate) / 2 * math.cos(a) / math.cos(work)
        wheel(v.mate, min(v.bore, m * v.mate * 0.45), "mate", "Su pareja", "Its mate", centre, 180.0 + (180.0 / v.mate if v.mate % 2 == 0 else 0.0))
        k.note(f"Entre los dos ejes tiene que haber {centre:.2f} mm".replace(".", ","), f"The two shafts have to be {centre:.2f} mm apart")
        k.made.facts = {"centre_mm": round(centre, 3)}
    k.dim("bore", (-v.bore / 2, 0, v.width + v.hub), (v.bore / 2, 0, v.width + v.hub), out=(0, 0, 1), gap=9, both=True, kind="diameter") if v.bore else None
    k.dim("width", (-ra, 0, 0), (-ra, 0, v.width), out=(-1, 0, 0), gap=9)
    k.dim("teeth", (-rp, 0, 0), (rp, 0, 0), out=(0, 0, -1), gap=10, both=True, scale=1 / m, kind="count")
    if v.bore:
        ring = r + 3
        k.must_fit("bore", "snug", (-ring, ring, -ring, ring, 0, min(5, v.width)), "Agujero del eje", "Shaft hole", "gear")


@recipe("handle", "machine", "Tirador", "Drawer pull",
        "tirador, tiradores, tirador de cajón, tirador de puerta, asa, manija, handle, drawer pull, door pull, cabinet handle",
        [mm("spacing", 96, 20, 400, "Entre tornillos", "Between screws", "entre tornillos separación distancia agujeros spacing centres"), mm("reach", 28, 12, 80, "Cuánto sale", "How far it stands out", "sale fondo saliente alto reach"), mm("width", 14, 7, 50, "Ancho", "Width", "ancho grosor width"), choice("form", "arc", [("arc", "Arco", "Arc", "arco curvo"), ("bar", "Recto", "Straight", "recto barra bar")], "Forma", "Shape"),
         choice("thread", "insert", [("insert", "Inserto M4", "M4 insert", "inserto"), ("tap", "Tornillo directo", "Screw into plastic", "directo")], "Rosca", "Thread"), kg(6, 60), count("copies", 1, 1, 30, "Unidades", "Units", "unidades tiradores")],
        ask=[("spacing", "¿Qué distancia hay entre los dos agujeros?", "What is the distance between the two holes?", ("spacing",)), ("form", "¿Curvo o recto?", "Curved or straight?", ("form",))],
        order=("spacing", "reach", "width"), stronger=("width", "reach"))
def handle(k, v):
    s, w, d = v.spacing / 2, v.width, v.reach
    bar = max(7.0, w * 0.72)
    foot = max(12.0, METRIC[4.0]["insert"][0] + 6)
    if v.form == "bar":
        path = [(-s, 0), (-s, -d + bar / 2, min(d * 0.45, 14)), (s, -d + bar / 2, min(d * 0.45, 14)), (s, 0)]
        body = prism(ribbon(path, bar, "XY", round_ends=False), w, "XY", -w / 2)
        feet = [slab(x - foot / 2, x + foot / 2, -min(10, d * 0.4), 0, -w / 2, w / 2, 0) for x in (-s, s)]
        body = join(body, *feet)
    else:
        end = s + foot / 2 + 2
        lift = d - bar
        r_out = (end * end + d * d) / (2 * d)
        r_in = ((s - foot / 2) ** 2 + lift * lift) / (2 * lift)
        outer = common(rod(r_out, w, (0, r_out - d, -w / 2)), slab(-end, end, -d - 1, 0, -w / 2, w / 2))
        body = take(outer, common(rod(r_in, w + 2, (0, r_in - lift, -w / 2 - 1)), slab(-end, end, -d, 1, -w / 2 - 1, w / 2 + 1)))
    body = soften(body, min(2.2, w * 0.2, bar * 0.25), lambda p, t, e: abs(abs(p[2]) - w / 2) < 0.01 and p[1] < -1.0)
    hole, deep = (METRIC[4.0]["insert"][0], METRIC[4.0]["insert"][1] + 2) if v.thread == "insert" else (k.hole(METRIC[4.0]["tap"]), 14)
    deep = min(deep, d - 3) if v.form == "bar" else min(deep, d * 0.62)
    body = take(body, *[rod(hole / 2, deep + 1, (x, 1, 0), (0, -1, 0)) for x in (-s, s)])
    need(w > hole + 2.4, "El tirador es demasiado estrecho para la rosca", "The pull is too narrow for the thread", "width")
    k.body("main", body, "Tirador", "Pull", down=(0, 0, -1), copies=v.copies)
    k.needs("Tornillo M4 con el largo del frente más 8 mm", "M4 screw, as long as the front plus 8 mm", 2 * v.copies)
    if v.thread == "insert":
        k.needs("Inserto roscado M4 de 8,1 mm", "M4 threaded insert, 8.1 mm", 2 * v.copies)
    k.dim("spacing", (-s, 0, w / 2), (s, 0, w / 2), out=(0, 1, 0), gap=12, both=True)
    k.dim("reach", (s + foot / 2, 0, 0), (s + foot / 2, -d, 0), out=(1, 0, 0), gap=12)
    k.dim("width", (0, -d, -w / 2), (0, -d, w / 2), out=(0, -1, 0), gap=9, both=True)
    k.hold(-s - foot, -s + foot, -0.6, 0.6, -w, w)
    k.hold(s - foot, s + foot, -0.6, 0.6, -w, w)
    k.load(-s * 0.35, s * 0.35, -d + bar - 0.8, -d + bar + 0.8, -w, w, (0, -1, 0), v.load, "Un tirón fuerte", "A hard pull", brief=True)


@recipe("vent_grille", "machine", "Rejilla de ventilación", "Vent grille",
        "rejilla de ventilación, rejilla ventilación, rejilla ventilacion, rejilla de aire, rejilla de baño, rejilla para el baño, respiradero, rejilla para el aire, ventilador, vent grille, air vent, vent cover, fan grille",
        [mm("width", 120, 20, 400, "Ancho del hueco", "Opening width", "ancho anchura largo width"), mm("height", 80, 20, 400, "Alto del hueco", "Opening height", "alto altura height"), mm("border", 13, 4, 60, "Marco", "Border", "marco borde border"), mm("thick", 4, 2, 20, "Grosor", "Thickness", "grosor thick"), mm("gap", 7, 2, 30, "Entre lamas", "Between slats", "lamas separación gap"),
         choice("form", "slats", [("slats", "Lamas inclinadas", "Slanted slats", "lamas inclinadas"), ("hex", "Panal", "Honeycomb", "panal hexágonos hexagonal honeycomb")], "Dibujo", "Pattern"), mm("sleeve", 0, 0, 80, "Cuánto entra en el hueco", "Sleeve into the opening", "entra manguito sleeve"), yes("holes", True, "Agujeros para tornillos", "Screw holes", "tornillos agujeros screws"), screw_size(3.5, when=("holes", (True,)))],
        ask=[("size", "¿Cuánto mide el hueco? Ancho y alto", "How big is the opening? Width and height", ("width", "height")), ("form", "¿Lamas o panal?", "Slats or honeycomb?", ("form",))],
        order=("width", "height"), stronger=("thick",))
def vent_grille(k, v):
    x, z, t, b = v.width / 2, v.height / 2, v.thick, v.border
    frame = prism(rect(-x - b, x + b, -z - b, z + b, min(8, b)), t, "XZ", -t, holes=[rect(-x + 1.5, x - 1.5, -z + 1.5, z - 1.5, 2)])
    frame = soften(frame, min(1.2, t * 0.3), lambda p, d, e: abs(p[1] + t) < 0.01 and (abs(p[0]) > x or abs(p[2]) > z))
    inner = []
    if v.form == "slats":
        blade = max(1.6, k.walls(4))
        step = v.gap + blade * math.sqrt(2)
        n = int((2 * z + t) / step) + 1
        for i in range(-1, n + 1):
            low = -z - t + i * step + (2 * z + t - (n - 1) * step) / 2
            inner.append(prism([(-t, low), (0, low + t), (0, low + t + blade * math.sqrt(2)), (-t, low + blade * math.sqrt(2))], 2 * x, "YZ", -x))
        inner = [common(join(*inner) if len(inner) > 1 else inner[0], slab(-x + 1, x - 1, -t, 0, -z + 1, z - 1))]
        for s in ([0] if 2 * x > 90 else []) + ([-x * 0.5, x * 0.5] if 2 * x > 200 else []):
            inner.append(slab(s - 1.2, s + 1.2, -t * 0.6, 0, -z + 1, z - 1))
    else:
        web, across = max(1.6, k.walls(4)), v.gap
        px, pz = (across + web), (across + web) * math.sqrt(3) / 2
        sheet, r = [], across / math.sqrt(3)
        cells = []
        for j in range(-int(z / pz) - 1, int(z / pz) + 2):
            for i in range(-int(x / px) - 1, int(x / px) + 2):
                cx, cz = i * px + (px / 2 if j % 2 else 0), j * pz
                if abs(cx) + across / 2 < x - 1.8 and abs(cz) + r < z - 1.8:
                    cells.append([(cx + r * math.cos(math.radians(60 * q + 30)), cz + r * math.sin(math.radians(60 * q + 30))) for q in range(6)])
        need(cells, "En ese hueco no cabe el panal: usa una separación menor", "The honeycomb does not fit: use a smaller gap", "gap")
        inner = [prism(rect(-x + 1, x - 1, -z + 1, z - 1), t * 0.75, "XZ", -t * 0.75, holes=cells)]
    parts = [frame, *inner]
    if v.sleeve > 0:
        c = k.gap("loose")
        parts.append(prism(rect(-x + c, x - c, -z + c, z - c, 1.5), v.sleeve + 0.2, "XZ", -0.2, holes=[rect(-x + c + 1.6, x - c - 1.6, -z + c + 1.6, z - c - 1.6, 1)]))
    body = join(*parts)
    if v.holes:
        need(b > SCREWS[v.screw][0] + 1.5, "El tornillo no cabe en el marco", "The screw does not fit in the border", "border")
        body = take(body, *[k.screw(v.screw, (a * (x + b / 2), -t, c * (z + b / 2) if 2 * z > 60 else 0), (0, 1, 0), t + 1) for a in (1, -1) for c in ((1, -1) if 2 * z > 60 else (1,))])
        k.needs(f"Tornillo de {v.screw:g} mm".replace(".", ","), f"{v.screw:g} mm screw", 4 if 2 * z > 60 else 2)
    k.body("main", body, "Rejilla", "Grille", down=(0, -1, 0) if v.sleeve > 0 else (0, 1, 0))
    k.dim("width", (-x, -t, -z - b), (x, -t, -z - b), out=(0, 0, -1), gap=10, both=True)
    k.dim("height", (x + b, -t, -z), (x + b, -t, z), out=(1, 0, 0), gap=10, both=True)
    k.dim("border", (-x - b, -t, z + b), (-x, -t, z + b), out=(0, 0, 1), gap=8)
    k.dim("thick", (-x - b, 0, z), (-x - b, -t, z), out=(-1, 0, 0), gap=8)


@recipe("mending_plate", "machine", "Pletina de unión", "Mending plate",
        "pletina, pletina de unión, placa de unión, unir dos tablas, unir maderas, reforzar, refuerzo, angular plano, chapa con agujeros, mending plate, joining plate, flat bracket",
        [choice("form", "line", [("line", "Recta", "Straight", "recta"), ("corner", "En L", "L shape", "l esquina ángulo angulo corner"), ("tee", "En T", "T shape", "t te")], "Forma", "Shape"), mm("length", 100, 20, 300, "Largo", "Length", "largo longitud length"), mm("width", 24, 8, 100, "Ancho", "Width", "ancho width"), mm("thick", 4, 1.6, 16, "Grosor", "Thickness", "grosor thick", step=0.2),
         count("holes", 4, 1, 16, "Agujeros", "Holes", "agujeros tornillos holes"), screw_size(4.0), kg(5, 60)],
        ask=[("length", "¿Qué largo?", "How long?", ("length",)), ("form", "¿Recta, en L o en T?", "Straight, L or T?", ("form",)), ("holes", "¿Cuántos agujeros?", "How many holes?", ("holes",))],
        order=("length", "width", "thick"), stronger=("thick", "width"), sample={"form": "corner", "length": 80})
def mending_plate(k, v):
    l, w, t = v.length, v.width, v.thick
    n = v.holes
    if v.form == "line":
        body = slab(0, l, -w / 2, w / 2, 0, t, w / 2 - 0.1 if w < 40 else 8)
        end = max(w / 2, SCREWS[v.screw][0])
        spots = [(end + (l - 2 * end) * (i / (n - 1) if n > 1 else 0.5), 0) for i in range(n)]
    elif v.form == "corner":
        body = prism([(-w / 2, -w / 2, 4), (l - w / 2, -w / 2, 6), (l - w / 2, w / 2, 6), (w / 2, w / 2, 8), (w / 2, l - w / 2, 6), (-w / 2, l - w / 2, 6)], t)
        each = max(1, n // 2)
        arm = [w / 2 + (l - 1.5 * w - 1) * (i + 1) / each for i in range(each)]
        spots = [(q, 0) for q in arm] + [(0, q) for q in arm]
    else:
        body = prism([(-l / 2, -w / 2, 6), (l / 2, -w / 2, 6), (l / 2, w / 2, 6), (w / 2, w / 2, 8), (w / 2, l * 0.75, 6), (-w / 2, l * 0.75, 6), (-w / 2, w / 2, 8), (-l / 2, w / 2, 6)], t)
        side = max(1, n // 3)
        spots = [(s * (l / 2 - w / 2) * (i + 1) / side, 0) for s in (1, -1) for i in range(side)] + [(0, w / 2 + (l * 0.75 - w) * (i + 1) / side) for i in range(side)]
    gaps = [math.dist(a, b) for i, a in enumerate(spots) for b in spots[i + 1:]]
    need(not gaps or min(gaps) > SCREWS[v.screw][0] + 2, "Los agujeros se tocan: pon menos o alarga la pletina", "The holes touch: use fewer or a longer plate", "holes")
    body = soften(body, min(1.0, t * 0.25), lambda p, d, e: abs(p[2] - t) < 0.01)
    k.body("main", take(body, *[k.screw(v.screw, (px, py, t), (0, 0, -1), t + 1) for px, py in spots]), "Pletina", "Plate")
    k.needs(f"Tornillo de {v.screw:g} × 16 mm".replace(".", ","), f"{v.screw:g} × 16 mm screw", len(spots))
    x0 = 0 if v.form == "line" else -w / 2 if v.form == "corner" else -l / 2
    k.dim("length", (x0, -w / 2, 0), (x0 + l, -w / 2, 0), out=(0, -1, 0), gap=12)
    k.dim("width", (x0 + l, -w / 2, 0), (x0 + l, w / 2, 0), out=(1, 0, 0), gap=10, both=True)
    k.dim("thick", (x0, -w / 2, 0), (x0, -w / 2, t), out=(-1, 0, 0), gap=8)
    mid = l / 2
    if v.form == "line":
        k.hold(0, mid - 4, -w, w, -0.6, 0.6)
        k.load(l - w, l, -w, w, t - 0.6, t + 0.6, (0, 0, -1), v.load, "Peso en el extremo", "Weight at the end")
