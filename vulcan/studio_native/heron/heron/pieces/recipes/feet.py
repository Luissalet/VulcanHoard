"""Feet: a furniture foot, risers, caps for chair legs and wedges."""
from __future__ import annotations

from ..catalog import choice, count, kg, metric, mm, recipe, screw_size, yes
from ..kit import cq, METRIC, SCREWS, hexagon, join, need, prism, rect, rod, slab, soften, take, turned, wire


def _loft(a, za, b, zb):
    """A tapered block between two rounded rectangles ``(half x, half y, radius)``."""
    return cq.Solid.makeLoft([wire(rect(-a[0], a[0], -a[1], a[1], a[2]), "XY", za), wire(rect(-b[0], b[0], -b[1], b[1], b[2]), "XY", zb)], True)


@recipe("foot", "feet", "Pata para mueble o aparato", "Foot",
        "pata, patas, pie, pata de mueble, pata para altavoz, pata sofá, pata de sofá, apoyo, taco, nivelador, foot, feet, furniture leg, bumper",
        [mm("height", 30, 4, 250, "Alto", "Height", "alto altura height"), mm("top", 40, 8, 160, "Diámetro de arriba", "Top diameter", "diámetro diametro ancho ø arriba top diameter"), mm("bottom", lambda v: v.top * 0.72, 6, 160, "Diámetro de abajo", "Bottom diameter", "abajo bottom"),
         choice("fix", "screw", [("screw", "Un tornillo por dentro", "One screw inside", "tornillo atornillada screw"), ("insert", "Inserto roscado", "Threaded insert", "inserto"), ("stud", "Espárrago o tornillo con tuerca", "Stud or captive nut", "espárrago esparrago tuerca rosca"), ("adhesive", "Adhesivo", "Adhesive", "adhesivo pegada pegar adhesive")], "Fijación", "Fixing"),
         screw_size(4.0, when=("fix", ("screw",))), metric(default=8.0, when=("fix", ("insert", "stud"))), kg(20, 400), count("copies", 4, 1, 40, "Unidades", "Units", "unidades patas"), mm("pad", 1.5, 0, 10, "Hueco para fieltro o goma", "Recess for felt or rubber", detail=True)],
        ask=[("height", "¿Qué altura?", "How high?", ("height",)), ("fix", "¿Cómo se sujeta al mueble?", "How is it fixed to the furniture?", ("fix",)), ("top", "¿Qué diámetro arriba?", "How wide at the top?", ("top",))],
        order=("height", "top", "bottom"), stronger=("top",))
def foot(k, v):
    r, s, h = v.top / 2, v.bottom / 2, v.height
    body = turned([(0, 0), (s, 0, min(1.5, h * 0.15)), (r, h - min(4, h * 0.25), 3), (r, h, 0.6), (0, h)])
    cuts = []
    if v.pad > 0 and s > 6:
        cuts.append(rod(s - 2.4, v.pad, (0, 0, 0)))
    if v.fix == "screw":
        head = SCREWS[v.screw][0] / 2 + 1.2
        need(s > head + 1.6, "La cabeza del tornillo no cabe por abajo", "The head of the screw does not fit from below", "bottom")
        meat = min(12, h * 0.55)
        cuts += [rod(head, h - meat, (0, 0, 0)), rod(k.hole(v.screw + 0.5) / 2, h + 2, (0, 0, -1))]
        k.needs(f"Tornillo de {v.screw:g} × {int(meat) + 16} mm".replace(".", ","), f"{v.screw:g} × {int(meat) + 16} mm screw", v.copies)
    elif v.fix == "insert":
        hole, deep = METRIC[v.size]["insert"]
        cuts += [rod(hole / 2, min(deep + 2, h - 2) + 1, (0, 0, h - min(deep + 2, h - 2))), turned([(0, h - 1), (hole / 2, h - 1), (hole / 2 + 0.5, h + 0.01), (0, h + 0.01)])]
        k.needs(f"Inserto roscado M{v.size:g}".replace(".", ","), f"M{v.size:g} threaded insert", v.copies)
    elif v.fix == "stud":
        across, tall = METRIC[v.size]["nut"]
        meat = min(8, h * 0.4)
        need(s > across * 0.62 + 1.5, "La tuerca no cabe por abajo", "The nut does not fit from below", "bottom")
        cuts += [hexagon(across + 2 * k.gap("snug"), h - meat, (0, 0, 0)), rod(k.hole(METRIC[v.size]["clear"]) / 2, h + 2, (0, 0, -1))]
        k.needs(f"Tuerca M{v.size:g}".replace(".", ","), f"M{v.size:g} nut", v.copies)
    else:
        k.needs("Adhesivo de montaje", "Mounting adhesive", v.copies)
    k.body("main", take(body, *cuts), "Pata", "Foot", down=(0, 0, 1), copies=v.copies)
    k.dim("height", (r, 0, 0), (r, 0, h), out=(1, 0, 0), gap=10)
    k.dim("top", (-r, 0, h), (r, 0, h), out=(0, 0, 1), gap=9, both=True, kind="diameter")
    k.dim("bottom", (-s, 0, 0), (s, 0, 0), out=(0, 0, -1), gap=9, both=True, kind="diameter")
    k.hold(-s, s, -s, s, -0.6, max(0.6, v.pad + 0.3))
    k.load(-r, r, -r, r, h - 0.6, h + 0.6, (0.12, 0, -0.99), v.load, "Peso que cae en esta pata", "Weight on this foot")


@recipe("riser", "feet", "Elevador de mueble", "Furniture riser",
        "elevador, elevar, subir la cama, elevar la cama, levantar la mesa, alzador, elevador de cama, elevador de mesa, bed riser, desk riser, raise",
        [mm("lift", 60, 8, 220, "Cuánto sube", "How much it lifts", "sube subir elevar levantar alto altura lift raise height"), choice("shape", "square", [("square", "Pata cuadrada", "Square leg", "cuadrada rectangular square"), ("round", "Pata redonda", "Round leg", "redonda diámetro round")], "Pata", "Leg"),
         mm("leg", 50, 8, 160, "Lado o diámetro de la pata", "Side or diameter of the leg", "lado diámetro diametro pata ancho leg side"), mm("recess", 20, 5, 80, "Cuánto entra la pata", "How deep the leg sits", "entra hueco recess", detail=True), kg(80, 400), mm("spread", lambda v: max(10, v.lift * 0.18), 2, 60, "Cuánto se abre la base", "How much the base spreads", detail=True), count("copies", 4, 1, 12, "Unidades", "Units", "unidades")],
        ask=[("lift", "¿Cuánto hay que subirlo?", "How much does it have to rise?", ("lift",)), ("leg", "¿Cuánto mide la pata del mueble?", "How big is the leg?", ("leg",)), ("shape", "¿La pata es cuadrada o redonda?", "Is the leg square or round?", ("shape",))],
        order=("lift", "leg"), stronger=("spread",))
def riser(k, v):
    c = k.gap("loose") + 0.4
    q, w, h = v.leg / 2 + c, 6.0, v.lift + v.recess
    top, base = q + w, q + w + v.spread
    if v.shape == "round":
        body = turned([(0, 0), (base, 0, 1.5), (top, h, 2.5), (0, h)])
        hole = turned([(0, v.lift), (q, v.lift, 0.6), (q, h - 1.5), (q + 1.5, h + 0.01), (0, h + 0.01)])
        cave = turned([(0, -0.01), (base - 9, -0.01), (max(4, q * 0.45), v.lift - 12, 3), (0, v.lift - 7)]) if v.lift > 34 else None
    else:
        body = join(_loft((base - 1, base - 1, 7), 0, (base, base, 8), 1), _loft((base, base, 8), 1, (top, top, 6), h - 1.4), _loft((top, top, 6), h - 1.4, (top - 1.2, top - 1.2, 5), h))
        hole = join(slab(-q, q, -q, q, v.lift, h + 1, 1.5), _loft((q, q, 1.5), h - 1.5, (q + 1.5, q + 1.5, 2.5), h + 0.01))
        cave = _loft((base - 9, base - 9, 6), -0.01, (max(3, q * 0.4), max(3, q * 0.4), 2.5), v.lift - 9) if v.lift > 34 else None
    k.body("main", take(body, hole, cave), "Elevador", "Riser", copies=v.copies)
    k.ghost(rod(v.leg / 2, v.recess * 3, (0, 0, v.lift)) if v.shape == "round" else slab(-v.leg / 2, v.leg / 2, -v.leg / 2, v.leg / 2, v.lift, v.lift + v.recess * 3))
    k.dim("lift", (top, -top, 0), (top, -top, v.lift), out=(1, 0, 0), gap=12 + v.spread)
    k.dim("leg", (-v.leg / 2, 0, h), (v.leg / 2, 0, h), out=(0, 0, 1), gap=10, both=True, kind="diameter" if v.shape == "round" else "linear")
    k.dim("recess", (-top, -top, v.lift), (-top, -top, h), out=(-1, 0, 0), gap=12)
    k.hold(-base, base, -base, base, -0.6, 0.6)
    k.load(-q, q, -q, q, v.lift - 0.8, v.lift + 0.8, (0.08, 0, -1), v.load, "Peso que cae en esta pata", "Weight on this leg")
    k.must_fit("leg", "loose", (-q - w - 1, q + w + 1, -q - w - 1, q + w + 1, h - 5, h), "Hueco de la pata", "Room for the leg", "main")


@recipe("leg_cap", "feet", "Contera para pata de silla", "Chair leg cap",
        "contera, conteras, taco de silla, tacos de silla, pata de silla, silla, pata de mesa, protector de suelo, capuchón de pata, tapa de tubo cuadrado, bastón, muleta, chair leg cap, chair foot, furniture tip",
        [choice("shape", "round", [("round", "Redonda", "Round", "redonda redondo round"), ("square", "Rectangular", "Rectangular", "cuadrada cuadrado rectangular square")], "Forma de la pata", "Leg shape"), mm("size", 22, 5, 120, "Diámetro o ancho", "Diameter or width", "diámetro diametro ancho ø lado size", step=0.1), mm("size_y", lambda v: v["size"], 5, 120, "Fondo", "Depth", "fondo", step=0.1, when=("shape", ("square",))),
         choice("side", "outside", [("outside", "Por fuera", "Goes outside", "fuera exterior outside"), ("inside", "Por dentro del tubo", "Goes inside the tube", "dentro interior inside")], "Encaja", "It goes"), mm("grip", lambda v: max(16, v["size"] * 0.9), 5, 90, "Cuánto encaja", "How deep it goes", "encaja alto entra depth"), mm("sole", 4, 1.2, 40, "Suela", "Sole", "suela grosor sole"), mm("wall", 2.4, 1.2, 8, "Pared", "Wall", step=0.1, detail=True),
         count("copies", 4, 1, 40, "Unidades", "Units", "unidades conteras")],
        ask=[("size", "¿Cuánto mide la pata, donde encaja?", "How big is the leg where it fits?", ("size",)), ("side", "¿Abraza la pata por fuera o entra en el tubo?", "Does it go over the leg or into the tube?", ("side",)), ("shape", "¿La pata es redonda o rectangular?", "Is the leg round or rectangular?", ("shape",))],
        order=("size", "size_y"), stronger=("wall",), material="tpu")
def leg_cap(k, v):
    c, w, sole, g = k.gap("snug"), v.wall, v.sole, v.grip
    a, b = v["size"] / 2, (v.size_y if v.shape == "square" else v["size"]) / 2
    h = sole + g
    if v.side == "outside":
        if v.shape == "round":
            q = a + c
            body = turned([(0, 0), (q + w, 0, 2.0), (q + w, h, 0.8), (q + 0.5, h), (q, h - 1), (q, sole + 0.01, 0.8), (0, sole)])
        else:
            body = soften(slab(-a - c - w, a + c + w, -b - c - w, b + c + w, 0, h, 2.5 + w), 1.6, lambda p, d, e: abs(p[2]) < 0.01)
            body = take(body, slab(-a - c, a + c, -b - c, b + c, sole, h + 1, 2.0))
        k.ghost(rod(a, g * 2.2, (0, 0, sole)) if v.shape == "round" else slab(-a, a, -b, b, sole, sole + g * 2.2, 2))
        reach = (a + c + w, b + c + w)
    else:                                                                # fins that give: they hold in a tube that is never quite round
        q, p = a - c, b - c
        over = 1.8
        n = max(3, int(g / 5))
        if v.shape == "round":
            pts = [(0, 0), (a + over, 0, 1.8), (a + over, sole, 0.8), (q - 1.4, sole)]
            for i in range(n):
                z = sole + g * (i + 0.35) / n
                pts += [(q - 1.4, z), (q + 0.25, z + 1.2), (q + 0.25, z + 1.8), (q - 1.4, z + 2.6)]
            pts += [(q - 1.4, h - 1), (q - 2.6, h), (max(0.6, q - 1.4 - w), h), (max(0.6, q - 1.4 - w), sole + 0.6, 0.8), (0, sole + 0.6)]
            body = turned(pts)
        else:
            body = join(soften(slab(-a - over, a + over, -b - over, b + over, 0, sole, 3), 1.4, lambda e_, d, e: abs(e_[2]) < 0.01), take(slab(-q + 1.4, q - 1.4, -p + 1.4, p - 1.4, sole - 0.01, h, 1.5), slab(-q + 1.4 + w, q - 1.4 - w, -p + 1.4 + w, p - 1.4 - w, sole + 0.5, h + 1, 1)),
                        *[_loft((q - 1.4, p - 1.4, 1.5), sole + g * (i + 0.3) / n, (q + 0.2, p + 0.2, 2), sole + g * (i + 0.3) / n + 1.6) for i in range(n)])
        reach = (a + over, b + over)
    k.body("main", body, "Contera", "Cap", copies=v.copies)
    k.note("En TPU agarra y no raya el suelo; en PETG o PLA, pega un fieltro debajo", "In TPU it grips and does not scratch; in PETG or PLA, stick felt underneath")
    k.dim("size", (-a, 0, h), (a, 0, h), out=(0, 0, 1), gap=9, both=True, kind="diameter" if v.shape == "round" else "linear")
    if v.shape == "square":
        k.dim("size_y", (0, -b, h), (0, b, h), out=(0, 0, 1), gap=18, both=True)
    k.dim("grip", (reach[0], 0, sole), (reach[0], 0, h), out=(1, 0, 0), gap=9)
    k.dim("sole", (reach[0], 0, 0), (reach[0], 0, sole), out=(1, 0, 0), gap=9)
    k.must_fit("leg", "snug", (-reach[0] - 1, reach[0] + 1, -reach[1] - 1, reach[1] + 1, h - 6, h) if v.side == "outside" else (-reach[0] - 1, reach[0] + 1, -reach[1] - 1, reach[1] + 1, sole + 0.02, sole + min(g, 9)), "Ajuste en la pata", "Fit on the leg", "main")


@recipe("wedge", "feet", "Cuña o tope de puerta", "Wedge or door stop",
        "cuña, cuna, tope de puerta, tope puerta, sujetapuertas, calzo, calzar, calzar mueble, mueble que cojea, nivelar, wedge, door stop, doorstop, shim",
        [mm("height", 28, 2, 120, "Alto máximo", "Largest height", "alto altura grosor height"), mm("length", 110, 15, 300, "Largo", "Length", "largo longitud length"), mm("width", 38, 8, 160, "Ancho", "Width", "ancho anchura width"), mm("low", 3, 0.8, 60, "Alto de la punta", "Height of the tip", "punta tip", step=0.1, detail=True), yes("hang", True, "Agujero para colgarla", "Hole to hang it", "colgar agujero hang")],
        ask=[("height", "¿Qué hueco queda bajo la puerta o el mueble?", "How big is the gap under the door or the furniture?", ("height",)), ("length", "¿Cuánto puede medir de largo?", "How long can it be?", ("length",))],
        order=("height", "length", "width"), material="tpu")
def wedge(k, v):
    l, h, w, low = v.length, v.height, v.width / 2, v.low
    need(h > low + 1, "La punta es más alta que el otro lado", "The tip is higher than the other end", "low")
    pts = [(0, 0, 1.2), (l, 0, 1.2), (l, h, min(8, h * 0.4)), (l * 0.86, h, 12), (0, low, 0.4)]
    teeth = int(l / 14)
    base = [(0, 0)]
    for i in range(1, teeth):                                            # grooves across the sole, so that it does not slip
        x = l * i / teeth
        base += [(x - 1.2, 0), (x - 0.7, 0.9), (x + 0.7, 0.9), (x + 1.2, 0)]
    body = prism([*base, *pts[1:]], 2 * w, "XZ", -w)
    body = soften(body, 1.2, lambda p, d, e: abs(abs(p[1]) - w) < 0.01 and p[2] > max(1.6, low * 0.8))
    if v.hang and h > 14 and l > 40:
        body = take(body, rod(min(h * 0.22, 7), 2 * w + 2, (l - max(12, h * 0.42), -w - 1, h * 0.48), (0, 1, 0)))
    k.body("main", body, "Cuña", "Wedge", down=(0, 1, 0))
    k.dim("length", (0, -w, 0), (l, -w, 0), out=(0, -1, 0), gap=12)
    k.dim("height", (l, -w, 0), (l, -w, h), out=(1, 0, 0), gap=10)
    k.dim("width", (l, -w, 0), (l, w, 0), out=(1, 0, 0), gap=20, both=True)
    k.dim("low", (0, -w, 0), (0, -w, low), out=(-1, 0, 0), gap=9)
