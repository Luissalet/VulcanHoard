"""Around the house: bags, rolls, plants, photographs, tools on the wall and the corners one bumps into."""
from __future__ import annotations

import math

from ..catalog import choice, count, kg, mm, recipe, screw_size, yes
from ..kit import SCREWS, arc_points, common, join, move, need, prism, rect, rod, slab, soften, take, turned


@recipe("bag_clip", "house", "Pinza para cerrar bolsas", "Bag clip",
        "pinza bolsa, pinza para bolsas, cerrar bolsas, cierre de bolsa, cerrar una bolsa, cierrabolsas, pinza para cerrar, bolsa de patatas, bag clip, bag closer, bag sealer, chip clip",
        [mm("length", 120, 30, 300, "Ancho de la bolsa", "Width of the bag", "largo longitud ancho bolsa length width"), mm("diameter", 6, 4, 14, "Grosor de la varilla", "Thickness of the bar", "grosor varilla bar thick", detail=True),
         mm("film", 0.3, 0.1, 2, "Grosor de la bolsa doblada", "Thickness of the folded bag", step=0.05, detail=True), count("copies", 2, 1, 20, "Unidades", "Units", "unidades pinzas clips")],
        ask=[("length", "¿Cuánto mide la bolsa de ancho?", "How wide is the bag?", ("length",))], order=("length",), stronger=("diameter",), material="petg")
def bag_clip(k, v):
    r, wall = v.diameter / 2, max(1.6, v.diameter * 0.28)
    inner = r + v.film + k.gap("snug")
    outer, half = inner + wall, v.length / 2
    z = outer                                                            # the axis of both
    mouth = 48                                                           # degrees open on each side of the top: the bar clicks through it
    ring = arc_points(0, z, outer, 90 - mouth, -270 + mouth, 6)
    pts = ring + arc_points(0, z, inner, -270 + mouth, 90 - mouth, 6)
    channel = prism(pts, v.length, "YZ", -half)
    foot = slab(-half, half, -outer * 0.62, outer * 0.62, 0, wall)
    tab = slab(-9, 9, outer * 0.6, outer + 9, 0, 2.4, 3)                 # to hold it while the bar goes in
    channel = join(channel, common(foot, rod(outer, v.length, (-half, 0, z), (1, 0, 0))), tab)
    k.body("channel", channel, "Canal", "Channel", copies=v.copies)
    flat = z - r * 0.82
    bar = common(rod(r, v.length + 12, (-half, 0, z), (1, 0, 0)), slab(-half - 1, half + 13, -r - 1, r + 1, flat, z + r + 1))
    knob = common(rod(r + 2.4, 5, (half + 7, 0, z), (1, 0, 0)), slab(half, half + 13, -20, 20, flat, z + 20))
    k.body("bar", join(bar, knob), "Varilla", "Bar", apart=(0, 0, outer + 14), copies=v.copies)
    k.dim("length", (-half, -outer, 0), (half, -outer, 0), out=(0, -1, 0), gap=10, both=True, body="channel")
    k.dim("diameter", (half + 12, -r, z), (half + 12, r, z), out=(1, 0, 0), gap=8, both=True, body="bar")
    k.must_fit("bar", "snug", (-half - 1, -half + 24, -outer - 1, outer + 1, -1, z + outer), "Cierre de la varilla", "Grip on the bar", "channel", "bar")


@recipe("roll_stand", "house", "Portarrollos de pie", "Roll stand",
        "portarrollos, rollo de papel, papel de cocina, rollo de cocina, soporte para rollo, soporte de rollo, rollo de cinta, rollo de cuerda, bobina de hilo, roll holder, paper towel holder, paper roll, tape holder",
        [mm("core", 40, 8, 120, "Hueco del rollo", "Hole of the roll", "hueco agujero interior core inner hole"), mm("roll", 120, 20, 260, "Diámetro del rollo", "Diameter of the roll", "diámetro diametro ø exterior diameter outer"), mm("height", 200, 20, 330, "Alto del poste", "Height of the post", "alto altura largo height"),
         mm("base", lambda v: min(200, max(v.roll * 0.95, v.height * 0.6)), 30, 250, "Diámetro de la base", "Diameter of the base", "base", detail=True), mm("foot", lambda v: 8 if v.height > 120 else 5, 3, 30, "Grosor de la base", "Thickness of the base", step=0.2, detail=True)],
        ask=[("core", "¿Cuánto mide el hueco del rollo?", "How wide is the hole of the roll?", ("core",)), ("height", "¿Cuánto mide el rollo de alto?", "How tall is the roll?", ("height",))],
        order=("core", "roll", "height"), sample={"height": 110, "roll": 90})
def roll_stand(k, v):
    need(v.roll > v.core + 4, "El rollo tiene que ser más ancho que su hueco", "The roll has to be wider than its hole", "roll")
    post = v.core / 2 - max(1.0, v.core * 0.05)
    need(v.base / 2 > post + 8, "La base tiene que ser bastante más ancha que el poste", "The base has to be a good deal wider than the post", "base")
    seat = max(4.5, v.foot - 1.6)
    c, wall = k.gap("snug"), max(1.8, k.walls(4))
    tall = v.foot - seat                                                 # where the post stands inside the base
    key = post * 0.42                                                    # a flat on one side: the post does not turn when the paper is torn
    base = turned([(0, 0), (v.base / 2, 0, 0.8), (v.base / 2, v.foot, min(3, v.foot * 0.45)), (0, v.foot)])
    seat_hole = common(rod(post + c, seat + 5, (0, 0, tall)), slab(-200, 200, -200, post - key + c, tall - 1, tall + seat + 8))
    k.body("base", take(base, seat_hole), "Base", "Base")
    top = v.foot + v.height
    shell = turned([(0, tall), (post, tall), (post, top, min(6, post * 0.6)), (0, top)])
    hollow = [turned([(0, tall - 1), (post - wall, tall - 1), (post - wall, top - post * 0.9 - 2), (0.4, top - 2.4), (0, top - 2.4)])] if post - wall > 3 else []
    lower = common(shell, slab(-200, 200, -200, post - key, tall - 1, v.foot + 0.01))
    solid = take(join(common(shell, slab(-200, 200, -200, 200, v.foot, top + 1)), lower), *hollow)
    if hollow:                                                           # the flat needs its own wall inside
        solid = join(solid, common(turned([(0, tall), (post, tall), (post, v.foot + 3), (0, v.foot + 3)]), slab(-200, 200, post - key - wall, post - key, tall, v.foot + 3)))
    k.body("post", solid, "Poste", "Post", apart=(0, 0, seat + 20))
    k.ghost(take(rod(v.roll / 2, v.height * 1.02, (0, 0, v.foot + 0.2)), rod(v.core / 2, v.height * 1.1, (0, 0, v.foot))))
    k.dim("core", (-v.core / 2, 0, top + 2), (v.core / 2, 0, top + 2), out=(0, 0, 1), gap=8, both=True, kind="diameter")
    k.dim("roll", (-v.roll / 2, 0, top + 2), (v.roll / 2, 0, top + 2), out=(0, 0, 1), gap=22, both=True, kind="diameter")
    k.dim("height", (v.roll / 2, 0, v.foot), (v.roll / 2, 0, top), out=(1, 0, 0), gap=14)
    k.dim("base", (-v.base / 2, 0, 0), (v.base / 2, 0, 0), out=(0, -1, 0), gap=v.base / 2 + 12, both=True, kind="diameter")
    k.hold(-v.base, v.base, -v.base, v.base, -0.5, 0.6)
    k.load(-post, post, -post - 1, post + 1, top - 12, top, (1, 0, 0), 1.0, "Un tirón al arrancar", "A pull when tearing", brief=True, body="post")
    k.must_fit("seat", "snug", (-post - 7, post + 7, -post - 7, post + 7, tall - 0.6, v.foot + 5), "Poste en la base", "Post in the base", "base", "post")


@recipe("funnel", "house", "Embudo", "Funnel",
        "embudo, trasvasar, rellenar botella, funnel",
        [mm("diameter", 90, 20, 240, "Diámetro de la boca", "Diameter of the mouth", "diámetro diametro ø boca mouth diameter"), mm("spout", 14, 5, 80, "Diámetro del caño por fuera", "Outer diameter of the spout", "caño salida botella cuello spout"),
         mm("long", 40, 5, 150, "Largo del caño", "Length of the spout", "largo longitud length"), mm("wall", lambda v: min(1.6, max(0.8, v.spout * 0.15)), 0.8, 5, "Pared", "Wall", "pared wall", step=0.1, detail=True), yes("tab", True, "Lengüeta para colgarlo", "Tab to hang it", "colgar hang", detail=True)],
        ask=[("spout", "¿Por qué agujero tiene que entrar? Su diámetro", "What hole does it go in? Its diameter", ("spout",)), ("diameter", "¿Cómo de ancha la boca?", "How wide is the mouth?", ("diameter",))],
        order=("diameter", "spout", "long"), material="petg")
def funnel(k, v):
    R, r, w = v.diameter / 2, v.spout / 2 - k.gap("loose"), v.wall
    need(R > r + 6, "La boca tiene que ser más ancha que el caño", "The mouth has to be wider than the spout", "diameter")
    need(r - w > 0.8, "Con esa pared no queda paso por el caño", "That wall leaves no way through the spout", "wall")
    drop, rim = (R - r) * 1.05, 4.0                                      # a little over 45 degrees: it prints mouth down with no supports
    top = v.long + drop + rim
    tip = min(r - w * 0.7 - 0.6, 1.6)
    body = turned([(0, 0), (r - max(0.4, min(tip, r * 0.18)), 0), (r, min(6, v.long * 0.5)), (r, v.long, 4), (R, v.long + drop), (R, top), (0, top)])
    inner = turned([(0, -1), (max(0.6, r - w - max(0.2, min(tip, r * 0.18))), -1), (r - w, min(6, v.long * 0.5)), (r - w, v.long + w * 0.4, 4), (R - w, v.long + drop + w * 0.4), (R - w, top + 1), (0, top + 1)])
    if v.tab:
        plate = take(join(slab(-8, 8, R - 3, R + 7, top - 2.4, top), rod(8, 2.4, (0, R + 7, top - 2.4))), rod(3.2, 6, (0, R + 7.5, top - 4)))
        body = join(body, plate)
    k.body("main", take(body, inner), "Embudo", "Funnel", down=(0, 0, 1))
    k.dim("diameter", (-R, 0, top), (R, 0, top), out=(0, 0, 1), gap=10, both=True, kind="diameter")
    k.dim("spout", (-v.spout / 2, 0, 0), (v.spout / 2, 0, 0), out=(0, 0, -1), gap=10, both=True, kind="diameter")
    k.dim("long", (r, 0, 0), (r, 0, v.long), out=(1, 0, 0), gap=12)


@recipe("plant_pot", "house", "Maceta con plato", "Plant pot with saucer",
        "maceta, tiesto, macetero, jardinera, maceta con plato, suculenta, cactus, plant pot, planter, flower pot, succulent pot",
        [mm("diameter", 100, 30, 240, "Diámetro de arriba", "Diameter at the top", "diámetro diametro ø ancho diameter wide"), mm("height", lambda v: v.diameter * 0.9, 20, 280, "Alto", "Height", "alto altura height"), mm("base", lambda v: v.diameter * 0.72, 20, 240, "Diámetro de abajo", "Diameter at the bottom", "abajo base bottom", detail=True),
         mm("wall", 2.4, 1.2, 8, "Pared", "Wall", "pared wall", step=0.1, detail=True), yes("drain", True, "Agujeros de drenaje", "Drain holes", "drenaje agujeros drain"), yes("saucer", True, "Plato", "Saucer", "plato saucer")],
        ask=[("diameter", "¿Qué diámetro tiene la maceta de arriba?", "How wide is the pot at the top?", ("diameter",)), ("drain", "¿Con agujeros de drenaje?", "With drain holes?", ("drain",))],
        order=("diameter", "height"), material="petg")
def plant_pot(k, v):
    R, b, h, w = v.diameter / 2, v.base / 2, v.height, v.wall
    need(b <= R + 0.01, "Más ancha abajo que arriba no deja sacar la planta", "Wider at the bottom, the plant does not come out", "base")
    need(R - b <= h * 0.9, "Con esa diferencia la pared queda demasiado tumbada: sube el alto o el diámetro de abajo", "The wall leans too much for that height: make it taller or the bottom wider", "height")
    rim = max(3.0, w * 1.3)
    lift = 3.2 if v.saucer else 0.0                                      # it stands on the ribs of the saucer
    body = turned([(0, lift), (b, lift, 1.2), (R - rim * 0.5, lift + h - 12), (R, lift + h - 12 + rim * 0.5), (R, lift + h, 1.2), (0, lift + h)] if h > 26 else [(0, lift), (b, lift, 1.2), (R, lift + h, 1.0), (0, lift + h)])
    floor = max(2.0, w)
    inside = turned([(0, lift + floor), (b - w, lift + floor, 2.5), (R - (rim if h > 26 else w) - 0.2, lift + h + 0.1), (0, lift + h + 0.1)])
    cuts = [inside]
    if v.drain:
        n = 5 if b > 22 else 3
        cuts += [rod(min(4.0, b * 0.14), floor + 4, (b * 0.52 * math.cos(2 * math.pi * i / n), b * 0.52 * math.sin(2 * math.pi * i / n), lift - 2)) for i in range(n)]
    k.body("pot", take(body, *cuts), "Maceta", "Pot", apart=(0, 0, 26 if v.saucer else 0))
    litres = math.pi * (h - floor) / 3 * ((R - w) ** 2 + (R - w) * (b - w) + (b - w) ** 2) / 1e6
    said = f"{litres:.1f}" if litres >= 0.95 else f"{litres * 1000:.0f}"
    k.note(f"Le caben {said.replace('.', ',')} {'litros' if litres >= 0.95 else 'ml'}", f"It holds {said} {'litres' if litres >= 0.95 else 'ml'}")
    if v.saucer:
        s, tall = b + 7 + v.diameter * 0.05, max(10, min(20, h * 0.16))
        plate = turned([(0, 0), (s, 0, 1.2), (s + tall * 0.35, tall, 0.8), (s + tall * 0.35 - w, tall, 0.8), (s - w * 0.6, 1.8, 1.0), (0, 1.8)])
        ribs = [slab(b * 0.25, b * 0.98, -1.0, 1.0, 1.0, lift, 0) for _ in range(1)]
        ribs = [ribs[0].rotate(_vector(0, 0, 0), _vector(0, 0, 1), a) for a in range(0, 360, 60)]
        k.body("saucer", join(plate, *ribs), "Plato", "Saucer")
    k.dim("diameter", (-R, 0, lift + h), (R, 0, lift + h), out=(0, 0, 1), gap=10, both=True, kind="diameter")
    k.dim("height", (R, 0, lift), (R, 0, lift + h), out=(1, 0, 0), gap=14)
    k.dim("base", (-b, 0, lift), (b, 0, lift), out=(0, -1, 0), gap=b + 22, both=True, kind="diameter")


def _vector(x, y, z):
    from ..kit import cq
    return cq.Vector(x, y, z)


@recipe("photo_frame", "house", "Marco de fotos", "Photo frame",
        "marco, marco de fotos, marco para foto, marco foto, portarretratos, portafotos, marco de cuadro, lámina, photo frame, picture frame",
        [mm("width", 100, 20, 420, "Ancho de la foto", "Width of the photo", "ancho anchura width"), mm("height", 150, 20, 420, "Alto de la foto", "Height of the photo", "alto altura height"), mm("border", lambda v: 12 if max(v.width, v.height) < 180 else 16, 6, 60, "Marco", "Border", "marco borde border"),
         mm("glass", 0, 0, 6, "Grosor del cristal", "Glass thickness", "cristal metacrilato glass", detail=True), choice("use", "wall", [("wall", "Colgado", "On the wall", "pared colgar colgado cuadro wall hang"), ("table", "De pie", "Standing", "mesa pie sobremesa estantería table desk standing")], "Va", "It goes")],
        ask=[("size", "¿Cuánto mide la foto? Ancho y alto", "How big is the photo? Width and height", ("width", "height")), ("use", "¿Colgado o de pie?", "On the wall or standing?", ("use",))],
        order=("width", "height"), sample={"width": 60, "height": 80, "use": "table"})
def photo_frame(k, v):
    c, fit = 0.6, k.gap("snug")
    back, lip, front = 2.2, 3.0, 2.4
    x, z, m = v.width / 2 + c, v.height / 2 + c, v.border
    need(m >= lip + 3, "El marco tiene que tapar el borde de la foto", "The border has to cover the edge of the photo", "border")
    deep = front + v.glass + 0.6 + back                                  # front face, glass, photo, back
    frame = prism(rect(-x - m + lip, x + m - lip, -z - m + lip, z + m - lip, 2.5), deep, "XZ", -deep, holes=[rect(-x + lip, x - lip, -z + lip, z - lip, 0.4)])
    frame = soften(frame, 1.6, lambda p, d, e: abs(p[1] + deep) < 0.01 and (abs(p[0]) > x or abs(p[2]) > z))
    frame = soften(frame, 1.0, lambda p, d, e: abs(p[1] + deep) < 0.01 and abs(p[0]) <= x and abs(p[2]) <= z, chamfer=True)
    cuts = [prism(rect(-x, x, -z, z, 0.6), deep, "XZ", -deep + front)]
    if v.use == "wall":                                                  # a nail goes in and up behind the top of the frame, whichever way it hangs
        room = m - lip
        need(room >= 7, "Para colgarlo, el marco tiene que ser de 10 mm o más", "To hang it, the border has to be 10 mm or more", "border")
        cuts += [rod(2.4, deep - 1.6, (0, 0.01, z + room * 0.42), (0, -1, 0)), rod(2.4, deep - 1.6, (x + room * 0.42, 0.01, 0), (0, -1, 0))]
        k.needs("Clavo o alcayata de hasta 4 mm", "Nail or hook up to 4 mm")
    k.body("frame", take(frame, *cuts), "Marco", "Frame", down=(0, -1, 0))
    panel = prism(rect(-x + fit, x - fit, -z + fit, z - fit, 0.6), back, "XZ", -back)
    panel = take(panel, rod(7, back + 2, (x - fit, 1, -z + 22), (0, -1, 0)))          # room for a nail to lift it
    k.body("back", panel, "Trasera", "Back", down=(0, 1, 0), apart=(0, 24, 0))
    low = -z - m + lip
    if v.use == "table":
        lean, w = math.radians(12), min(2 * x * 0.6, 90)
        t = deep + 2 * k.gap("slide")
        foot = prism([(-t / 2 - 12, 0, 2), (t / 2 + 34, 0, 2), (t / 2 + 34, 5, 2), (t / 2 + 7, 15, 3), (-t / 2 - 5, 15, 3), (-t / 2 - 12, 6, 2)], w, "YZ", -w / 2)
        slot = slab(-w, w, -t / 2, t / 2, 4.0, 60).rotate(_vector(0, 0, 4), _vector(1, 0, 4), -math.degrees(lean))
        k.body("foot", move(take(foot, slot), 0, -deep / 2, low - 4), "Pie", "Foot", down=(1, 0, 0), apart=(0, 0, -30))
    k.dim("width", (-v.width / 2, -deep, z + m - lip), (v.width / 2, -deep, z + m - lip), out=(0, 0, 1), gap=10, both=True)
    k.dim("height", (x + m - lip, -deep, -v.height / 2), (x + m - lip, -deep, v.height / 2), out=(1, 0, 0), gap=12, both=True)
    k.dim("border", (-x + lip, -deep, 0), (-x + lip - m, -deep, 0), out=(0, -1, 0), gap=6)
    k.must_fit("back", "snug", (x - 14, x + m, -deep - 1, 1, z - 14, z + m), "Trasera en el marco", "Back in the frame", "back", "frame")


@recipe("tool_fork", "house", "Horquilla de pared", "Wall fork",
        "horquilla, taladro, atornillador, martillo, rastrillo, pala, azada, guitarra, bajo eléctrico, ukelele, patinete, raqueta, plancha, secador, soporte taladro, colgar taladro, tool fork, drill holder, hammer holder, guitar hanger, wall fork, scooter",
        [mm("opening", 42, 6, 160, "Hueco entre los brazos", "Gap between the arms", "hueco entre ancho paso opening gap wide"), mm("reach", 60, 15, 200, "Vuelo", "Reach", "vuelo fondo saliente largo reach"), kg(3, 40),
         mm("arm", lambda v: 9 if v.load < 6 else 12 if v.load < 20 else 16, 5, 40, "Grosor de los brazos", "Thickness of the arms", "grosor brazo arm thick"), mm("tall", lambda v: min(70, max(24, 1.75 * math.sqrt(6 * v.load * 9.81 * v.reach * 0.7 * 3.8 / (2 * v.arm * 22)) + 6)), 12, 90, "Canto", "Depth of the arms", "canto alto height", step=0.2),
         mm("tip", 8, 0, 40, "Alto de las puntas", "Height of the tips", "punta tope tip", detail=True), screw_size(4.0)],
        ask=[("opening", "¿Cuánto mide lo que pasa entre los brazos?", "How wide is what goes between the arms?", ("opening",)), ("load", "¿Cuánto pesa?", "How heavy is it?", ("load",))],
        order=("opening", "reach"), stronger=("tall", "arm"))
def tool_fork(k, v):
    a, half, plate = v.arm, v.opening / 2, 6.0
    head = SCREWS[v.screw][0]
    ear = head + 9
    wide, end = half + a + ear, plate + v.reach
    root = min(10, ear * 0.6)
    outline = [(-wide, 0, 1.5), (wide, 0, 1.5), (wide, -plate, 2.5), (half + a, -plate, root), (half + a, -end, a * 0.45), (half, -end, a * 0.45), (half, -plate, min(half * 0.9, 14)),
               (-half, -plate, min(half * 0.9, 14)), (-half, -end, a * 0.45), (-half - a, -end, a * 0.45), (-half - a, -plate, root), (-wide, -plate, 2.5)]
    shape = prism(outline, v.tall, "XY", 0)
    if v.tip > 0:
        long = min(max(8.0, a), v.reach * 0.3)
        tips = [prism([(s * half, -end, a * 0.45), (s * (half + a), -end, a * 0.45), (s * (half + a), -end + long), (s * half, -end + long)], v.tall + v.tip, "XY", 0) for s in (1, -1)]
        slope = prism([(-end - 1, v.tall + v.tip + 1), (-end + long * 0.55, v.tall + v.tip + 1), (-end + long * 0.55, v.tall + v.tip), (-end + long + 0.01, v.tall), (-end + long + 2, v.tall), (-end + long + 2, v.tall + v.tip + 1)], 2 * wide, "YZ", -wide)
        shape = join(shape, *[take(t, slope) for t in tips])
    need(v.tall > head + 8, "Con ese canto no cabe la cabeza del tornillo", "The head of the screw does not fit in that depth", "tall")
    spots = [v.tall - head / 2 - 3, head / 2 + 3] if v.tall > 2 * head + 12 else [v.tall / 2]
    x = half + a + root * 0.35 + head / 2 + 2.5
    shape = take(shape, *[k.screw(v.screw, (s * x, -plate, z), (0, 1, 0), plate + 1) for s in (1, -1) for z in spots])
    k.body("main", shape, "Horquilla", "Fork")
    for s in (1, -1):
        for z in spots:
            k.hold(s * x - 6, s * x + 6, -plate - 0.5, 0.5, z - 6, z + 6)
    k.hold(-wide, wide, -0.6, 0.6, 0, v.tall * 0.3)
    k.needs(f"Tornillo de {v.screw:g} × 40 mm con taco".replace(".", ","), f"{v.screw:g} × 40 mm screw with plug", 2 * len(spots))
    k.dim("opening", (-half, -end, v.tall + v.tip), (half, -end, v.tall + v.tip), out=(0, 0, 1), gap=10, both=True)
    k.dim("reach", (half + a, -plate, v.tall), (half + a, -end, v.tall), out=(1, 0, 0), gap=ear + 10)
    k.dim("tall", (-half - a, -end, 0), (-half - a, -end, v.tall), out=(0, -1, 0), gap=9)
    k.dim("arm", (half, -end, 0), (half + a, -end, 0), out=(0, -1, 0), gap=9)
    k.load(-half - a - 1, half + a + 1, -plate - v.reach * 0.85, -plate - v.reach * 0.45, v.tall - 0.6, v.tall + 0.9, (0, 0, -1), v.load, "Peso colgado", "Hanging weight")


@recipe("corner_guard", "house", "Protector de esquina", "Corner guard",
        "esquinera, esquinero, protector de esquina, protector esquina, protector de esquinas, cantonera, cantoneras, esquina de la mesa, esquina de mesa, esquinas mesa, bebé, corner guard, corner protector, table corner, baby proof",
        [mm("edge", 25, 4, 80, "Grosor del tablero", "Thickness of the board", "grosor canto tablero mesa thickness"), mm("reach", 35, 12, 120, "Cuánto cubre", "How much it covers", "largo cubre lado reach"), mm("wall", 4.5, 1.6, 15, "Grosor del protector", "Thickness of the guard", "pared wall", step=0.1, detail=True),
         count("copies", 4, 1, 20, "Unidades", "Units", "unidades esquinas corners")],
        ask=[("edge", "¿Qué grosor tiene el tablero?", "How thick is the board?", ("edge",))], order=("edge", "reach"), material="tpu")
def corner_guard(k, v):
    w, c, s, h = v.wall, k.gap("slide"), v.reach, v.edge
    side = s + w
    round_ = min(side * 0.5, max(w * 0.9, (0.75 * w - 0.9) / 0.414))     # any rounder and the corner of the board shows through
    block = prism([(-w, -w, round_), (s, -w, 1.5), (s, s * 0.35, 4), (s * 0.35, s, 4), (-w, s, 1.5)], h + w, "XY", 0)
    block = soften(block, min(2.6, w * 0.55), lambda p, d, e: abs(p[2] - h - w) < 0.01 and p[0] + p[1] < s * 0.62)
    board = slab(-c, 400, -c, 400, -1, h)
    relief = rod(1.2, h + 2, (-c + 0.6, -c + 0.6, -1))                   # room for the corner itself, which is never perfectly square
    k.body("main", take(block, board, relief), "Protector", "Guard", down=(0, 0, 1), copies=v.copies)
    k.ghost(slab(0, s * 2.4, 0, s * 2.4, 0, h - 0.2))
    k.dim("edge", (s, -w, 0), (s, -w, h), out=(1, 0, 0), gap=8)
    k.dim("reach", (0, -w, h + w), (s, -w, h + w), out=(0, -1, 0), gap=9)
    k.dim("wall", (s * 0.6, -w, 0), (s * 0.6, 0, 0), out=(0, 0, -1), gap=8)
    k.needs("Cinta de doble cara", "Double-sided tape", v.copies)


@recipe("cable_winder", "house", "Recogecables", "Cable winder",
        "recogecables, recoge cables, enrollar cable, enrollador, enrollar auriculares, recoger cable, bobina de cable, carrete, cable winder, cord winder, cable wrap, earphone holder",
        [mm("length", 80, 30, 220, "Largo", "Length", "largo longitud length"), mm("width", 45, 20, 160, "Ancho", "Width", "ancho anchura width"), mm("diameter", 4, 1, 12, "Diámetro del cable", "Cable diameter", "diámetro diametro ø cable diameter"), mm("thick", 4, 2, 12, "Grosor", "Thickness", "grosor grueso thick", step=0.2, detail=True),
         count("copies", 1, 1, 20, "Unidades", "Units", "unidades")],
        ask=[("diameter", "¿Qué grosor tiene el cable?", "How thick is the cable?", ("diameter",))], order=("length", "width"), sample={"length": 70})
def cable_winder(k, v):
    x, y = v.length / 2, v.width / 2
    slit = v.diameter * 0.86                                             # it holds the end by pressing it
    deep, bay = min(y * 0.58, 22), x * 0.62
    need(y - deep > 4, "Muy estrecho para que aguante el cable", "Too narrow to hold the cable", "width")
    plate = prism(rect(-x, x, -y, y, min(9, x * 0.25)), v.thick, "XY", 0)
    bays = [prism([(-bay, s * (y + 1)), (bay, s * (y + 1)), (bay - deep * 0.18, s * (y - deep), 5), (-bay + deep * 0.18, s * (y - deep), 5)], v.thick + 2, "XY", -1) for s in (1, -1)]
    edge = (x + bay) / 2 + 0.5
    cuts = []
    for sx, sy in ((1, 1), (-1, -1)):
        cuts += [slab(min(sx * (x - 7), sx * (x + 1)), max(sx * (x - 7), sx * (x + 1)), sy * y * 0.45 - slit / 2, sy * y * 0.45 + slit / 2, -1, v.thick + 1),
                 rod(max(v.diameter / 2, slit / 2 + 0.1), v.thick + 2, (sx * (x - 7), sy * y * 0.45, -1))] if v.diameter < y * 0.7 and x - bay > v.diameter + 5 else []
    shape = soften(take(plate, *bays, *cuts), min(1.0, v.thick * 0.24), lambda p, d, e: (abs(p[2]) < 0.01 or abs(p[2] - v.thick) < 0.01) and abs(p[0]) <= bay + 0.6)
    k.body("main", shape, "Recogecables", "Winder", copies=v.copies)
    k.dim("length", (-x, -y, 0), (x, -y, 0), out=(0, -1, 0), gap=10, both=True)
    k.dim("width", (edge, -y, 0), (edge, y, 0), out=(1, 0, 0), gap=x - edge + 10, both=True)


@recipe("wheel", "house", "Rueda o polea", "Wheel or pulley",
        "rueda, ruedas, rueda de carrito, rueda de juguete, polea, roldana, polea para cuerda, rueda de cajón, wheel, pulley, caster wheel, roller, toy wheel",
        [mm("diameter", 60, 8, 240, "Diámetro", "Diameter", "diámetro diametro ø diameter"), mm("bore", 8, 1.5, 60, "Eje", "Axle", "eje agujero axle bore"),
         choice("form", "flat", [("flat", "Rueda", "Wheel", "rueda wheel lisa"), ("groove", "Polea con canal", "Pulley with a groove", "polea roldana cuerda canal cordel pulley groove rope")], "Forma", "Shape"),
         mm("cord", 6, 1, 40, "Diámetro de la cuerda", "Rope diameter", "cuerda cordel cordon cable rope", when=("form", ("groove",))),
         mm("width", lambda v: max(6, v.diameter * 0.25, v.cord + 4 if v.form == "groove" else 0), 3, 120, "Ancho", "Width", "ancho anchura grueso width"), yes("spokes", True, "Aligerada", "Lightened", "radios spokes", detail=True), count("copies", 1, 1, 20, "Unidades", "Units", "unidades ruedas wheels poleas")],
        ask=[("bore", "¿Qué diámetro tiene el eje?", "What is the diameter of the axle?", ("bore",)), ("form", "¿Rueda lisa o polea para una cuerda?", "A plain wheel or a pulley for a rope?", ("form",))],
        order=("diameter", "bore", "width"), stronger=("width",))
def wheel(k, v):
    R, w = v.diameter / 2, v.width
    r = v.bore / 2 + k.gap("slide")
    hub = r + max(3.2, v.bore * 0.35)
    if v.form == "groove":
        c = v.cord / 2 + 0.3
        need(w > 2 * c + 2, f"Para esa cuerda la polea tiene que medir más de {2 * c + 2:.3g} mm de ancho".replace(".", ","), f"For that rope the pulley has to be over {2 * c + 2:.3g} mm wide", "width")
        deep = v.cord * 1.05
        need(R - deep > hub + 1.5, "La cuerda se come el cubo: sube el diámetro", "The rope reaches the hub: use a larger diameter", "diameter")
        flank = min(w / 2 - 1.0, c + deep * 0.55)                        # the sides open towards the rope at more than 45 degrees, so nothing hangs
        shape = turned([(0, 0), (R, 0, 0.5), (R, w / 2 - flank), (R - deep + c * 0.4, w / 2 - c * 0.75), (R - deep, w / 2 - c * 0.3), (R - deep, w / 2 + c * 0.3), (R - deep + c * 0.4, w / 2 + c * 0.75), (R, w / 2 + flank), (R, w, 0.5), (0, w)])
        rim = R - deep - 3.0
    else:
        shape = turned([(0, 0), (R, 0, min(1.6, w * 0.2)), (R, w, min(1.6, w * 0.2)), (0, w)])
        rim = R - max(3.4, R * 0.14)
    cuts = [rod(r, w + 2, (0, 0, -1)), turned([(0, -1), (r + 0.7, -1), (r + 0.7, 0), (r, 0.7), (0, 0.7)])]
    room = rim - hub
    if v.spokes and room > 7:
        n = 5 if R < 60 else 6
        mid, hole = (rim + hub) / 2, min(room / 2 - 0.6, math.pi * (rim + hub) / 2 / n * 0.72)
        cuts += [rod(hole, w + 2, (mid * math.cos(2 * math.pi * i / n), mid * math.sin(2 * math.pi * i / n), -1)) for i in range(n)]
    k.body("main", take(shape, *cuts), "Polea" if v.form == "groove" else "Rueda", "Pulley" if v.form == "groove" else "Wheel", copies=v.copies)
    k.ghost(rod(v.bore / 2, w + 24, (0, 0, -12)))
    k.dim("diameter", (-R, 0, w), (R, 0, w), out=(0, 0, 1), gap=12, both=True, kind="diameter")
    k.dim("bore", (-v.bore / 2, 0, 0), (v.bore / 2, 0, 0), out=(0, 0, -1), gap=14, both=True, kind="diameter")
    k.dim("width", (R, 0, 0), (R, 0, w), out=(1, 0, 0), gap=10)
    k.must_fit("bore", "slide", (-hub, hub, -hub, hub, -1, min(w, 8)), "Paso del eje", "Room for the axle", "main")
