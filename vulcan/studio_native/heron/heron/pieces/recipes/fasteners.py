"""What joins and adjusts: threaded standoffs, spacers and knobs."""
from __future__ import annotations

import math

from ..catalog import choice, count, metric, mm, recipe, yes
from ..kit import METRIC, common, hexagon, join, need, prism, rod, slab, take, tube, turned
from .lids import gripped


@recipe("standoff", "fasteners", "Separador con rosca", "Threaded standoff",
        "separador roscado, inserto roscado, inserto, poste roscado, torreta, standoff, separador m3, separador de placa, threaded insert, heat set insert, spacer with thread",
        [metric(default=3.0), mm("height", 12, 3, 150, "Alto", "Height", "alto altura largo height long"), choice("thread", "insert", [("insert", "Inserto con calor", "Heat-set insert", "inserto calor insertos insert"), ("tap", "Tornillo directo", "Screw into plastic", "directo autorroscante"), ("through", "Paso libre", "Clear through", "pasante paso libre through")], "Rosca", "Thread"),
         mm("diameter", lambda v: METRIC[v.size]["insert"][0] + 2 * max(1.8, v.size * 0.55), 4, 60, "Diámetro exterior", "Outer diameter", "diámetro diametro exterior ø diameter", step=0.1), yes("flange", False, "Base ancha", "Wide base", "base ancha brida pie flange"), count("copies", 4, 1, 100, "Unidades", "Units", "unidades separadores")],
        ask=[("size", "¿Qué tornillo lleva?", "Which screw does it take?", ("size",)), ("height", "¿Qué altura tiene que salvar?", "How high is it?", ("height",)), ("thread", "¿Con inserto metálico o tornillo directo al plástico?", "Metal insert, or screw straight into the plastic?", ("thread",))],
        order=("height", "diameter"), sample={"flange": True})
def standoff(k, v):
    m, r, h = METRIC[v.size], v.diameter / 2, v.height
    hole = {"insert": m["insert"][0], "tap": k.hole(m["tap"]), "through": k.hole(m["clear"])}[v.thread]
    need(r - hole / 2 >= 1.1, "Queda poca pared alrededor de la rosca: sube el diámetro", "Too little wall around the thread: use a larger diameter", "diameter")
    body = turned([(0, 0), (r + 5 if v.flange else r, 0, 0.6), *([(r + 5, 2.4, 0.8), (r, 2.4, 2.0)] if v.flange else []), (r, h, 0.5), (0, h)])
    if v.thread == "through":
        body = take(body, rod(hole / 2, h + 2, (0, 0, -1)))
    elif v.thread == "insert":
        deep = m["insert"][1] + 1.2
        both = h > 2 * deep + 2
        cut = [turned([(0, h - deep), (hole / 2 - 0.15, h - deep), (hole / 2, h - deep + 1.5), (hole / 2, h - 0.8), (hole / 2 + 0.35, h + 0.01), (0, h + 0.01)])]
        if both or v.flange:
            cut.append(rod(hole / 2 if both else k.hole(m["clear"]) / 2, deep + 1, (0, 0, -1)))
        if not both:
            cut.append(rod(k.hole(m["clear"]) / 2, h + 1, (0, 0, -1)))
        body = take(body, *cut)
        k.needs(f"Inserto roscado M{v.size:g} de {m['insert'][1]:g} mm".replace(".", ","), f"M{v.size:g} threaded insert, {m['insert'][1]:g} mm", v.copies * (2 if both else 1))
        k.note("Mete el inserto con el soldador a 220 °C, despacio, y déjalo enrasado", "Push the insert in with the iron at 220 °C, slowly, until it is flush")
    else:
        body = take(body, rod(hole / 2, h + 2, (0, 0, -1)))
    k.body("main", body, "Separador", "Standoff", copies=v.copies)
    k.dim("height", (r, 0, 0), (r, 0, h), out=(1, 0, 0), gap=8 + (5 if v.flange else 0))
    k.dim("diameter", (-r, 0, h), (r, 0, h), out=(0, 0, 1), gap=7, both=True, kind="diameter")


@recipe("spacer", "fasteners", "Casquillo o arandela", "Spacer or washer",
        "casquillo, arandela, distanciador, separador cilíndrico, espaciador, suplemento, buje, junta, bushing, washer, spacer, shim ring",
        [mm("inner", 8, 0.8, 200, "Diámetro interior", "Inner diameter", "interior dentro agujero inner hole", step=0.1), mm("outer", 16, 2, 260, "Diámetro exterior", "Outer diameter", "exterior fuera outer", step=0.1), mm("height", 10, 0.4, 200, "Alto", "Height", "alto altura grosor espesor height thick", step=0.1),
         yes("flange", False, "Con ala", "Flanged", "ala brida flange"), choice("inside", "slide", [("slide", "Entra y sale", "Slides", "holgado eje"), ("press", "A presión", "Pressed", "presión apretado")], "Ajuste interior", "Inner fit", detail=True), count("copies", 1, 1, 100, "Unidades", "Units", "unidades arandelas casquillos")],
        ask=[("inner", "¿Qué diámetro pasa por dentro?", "What diameter goes through it?", ("inner",)), ("outer", "¿Y por fuera?", "And outside?", ("outer",)), ("height", "¿Qué alto?", "How high?", ("height",))],
        order=("inner", "outer", "height"))
def spacer(k, v):
    r, big, h = v.inner / 2 + k.gap(v.inside), v.outer / 2, v.height
    need(big - r >= 0.8, "El diámetro exterior tiene que ser mayor que el interior", "The outer diameter has to be larger than the inner one", "outer")
    soft = min(0.5, h * 0.2, (big - r) * 0.3)
    ring = [(r, 0, soft), (big + 4, 0, soft), (big + 4, min(2, h * 0.4), 0.4), (big, min(2, h * 0.4), 0.6), (big, h, soft), (r, h, soft)] if v.flange else [(r, 0, soft), (big, 0, soft), (big, h, soft), (r, h, soft)]
    k.body("main", turned(ring), "Casquillo", "Spacer", copies=v.copies)
    k.ghost(rod(v.inner / 2, h * 2.6, (0, 0, -h * 0.8)))
    k.dim("inner", (-v.inner / 2, 0, h), (v.inner / 2, 0, h), out=(0, 0, 1), gap=8, both=True, kind="diameter")
    k.dim("outer", (-big, 0, 0), (big, 0, 0), out=(0, 0, -1), gap=8, both=True, kind="diameter")
    k.dim("height", (big, 0, 0), (big, 0, h), out=(1, 0, 0), gap=8)
    k.must_fit("hole", v.inside, (-big - 5, big + 5, -big - 5, big + 5, 0, min(h, 5)), "Paso del eje", "Room for the shaft", "main")


@recipe("knob", "fasteners", "Pomo o mando", "Knob",
        "pomo, mando, botón, boton, ruedecilla, ruleta, mando del horno, mando de la cocina, mando de radiador, potenciómetro, tirador redondo, knob, dial, oven knob, potentiometer",
        [mm("diameter", 36, 8, 140, "Diámetro", "Diameter", "diámetro diametro ø diameter"), mm("height", 18, 6, 90, "Alto", "Height", "alto altura height"),
         choice("shaft", "d", [("d", "Eje con cara plana", "D shaft", "eje plano d potenciómetro horno cocina"), ("round", "Eje redondo con prisionero", "Round shaft, set screw", "eje redondo prisionero"), ("nut", "Tuerca hexagonal", "Hexagon nut", "tuerca nut"), ("insert", "Inserto roscado", "Threaded insert", "inserto"), ("bolt", "Cabeza de tornillo dentro", "Captive bolt", "tornillo cabeza bolt")], "Se une a", "It goes on"),
         mm("shaft_d", 6, 2, 30, "Diámetro del eje", "Shaft diameter", "eje shaft", step=0.05, when=("shaft", ("d", "round"))), mm("flat", lambda v: v.shaft_d * 0.75, 1, 29, "Del plano al otro lado", "Across the flat", "plano flat", step=0.05, when=("shaft", ("d",))),
         mm("depth", lambda v: min(12, v.height - 3), 3, 80, "Cuánto entra el eje", "Shaft depth", "entra fondo depth", detail=True), metric(default=5.0, es="Tornillo", en="Bolt", when=("shaft", ("nut", "insert", "bolt"))), choice("form", "fluted", [("fluted", "Estriado", "Fluted", "estriado redondo"), ("star", "De lóbulos", "Lobed", "lóbulos lobulos estrella star")], "Forma", "Shape"),
         yes("mark", True, "Marca", "Pointer", "marca flecha indicador pointer")],
        ask=[("shaft", "¿A qué se une?", "What does it go on?", ("shaft",)), ("shaft_d", "¿Qué diámetro tiene el eje, y cuánto mide por la cara plana?", "What is the shaft diameter, and across the flat?", ("shaft_d", "flat")), ("diameter", "¿Qué diámetro quieres para el mando?", "How wide do you want the knob?", ("diameter",))],
        order=("diameter", "height"), material="petg")
def knob(k, v):
    r, h = v.diameter / 2, v.height
    if v.form == "star":
        n = 6 if r < 24 else 7
        base = turned([(0, 0), (r * 0.92, 0, 1.0), (r * 0.92, h, min(2.4, h / 5)), (0, h)])
        ring = r * 1.18
        bite = ring * math.sin(math.pi / n) * 0.62
        body = join(take(base, *[rod(bite, h + 2, (ring * math.cos(2 * math.pi * i / n), ring * math.sin(2 * math.pi * i / n), -1)) for i in range(n)]))
    else:
        body = gripped(r, h - 2.2, 2.2, True, min(0.9, r * 0.04))
    if v.mark:
        body = take(body, slab(-0.9, 0.9, r * 0.35, r * 0.86, h - 0.8, h + 1, 0.85))
    cuts, m = [], METRIC[v.size]
    deep = v.depth
    need(v.shaft not in ("d", "round") or deep <= h - 1.6, f"El eje asomaría por arriba: con ese alto entra {h - 1.6:.4g} mm como mucho".replace(".", ","), f"The shaft would come out at the top: with that height it goes in {h - 1.6:.4g} mm at most", "depth")
    if v.shaft == "d":
        need(v.flat <= v.shaft_d, "La cara plana no puede medir más que el eje", "The flat cannot be larger than the shaft", "flat")
        c = k.gap("snug")
        c2 = v.shaft_d / 2 + c
        cuts.append(common(rod(c2, deep + 1, (0, 0, -1)), slab(-c2 - 1, c2 + 1, -c2 - 1, v.flat - v.shaft_d / 2 + c, -1, deep)))
        cuts.append(turned([(0, -1), (c2 + 0.6, -1), (c2 + 0.6, 0), (c2, 0.6), (0, 0.6)]) if v.flat > v.shaft_d * 0.6 else None)
        seat = c2
    elif v.shaft == "round":
        seat = v.shaft_d / 2 + k.gap("slide")
        cuts += [rod(seat, deep + 1, (0, 0, -1)), rod(k.hole(2.6) / 2, r + 5, (0, 0, min(h * 0.3, 5)), (0, -1, 0))]
        k.needs("Prisionero M3 × 8 mm", "M3 × 8 mm set screw")
    elif v.shaft == "insert":
        seat = m["insert"][0] / 2
        cuts.append(rod(seat, m["insert"][1] + 2.5, (0, 0, -1)))
        k.needs(f"Inserto roscado M{v.size:g}".replace(".", ","), f"M{v.size:g} threaded insert")
    else:
        flats, tall = (m["nut"][0] + 2 * k.gap("snug"), m["nut"][1] + 0.4) if v.shaft == "nut" else (m["nut"][0] + 2 * k.gap("snug"), v.size * 0.7 + 0.4)
        seat = flats / 2
        need(r > flats * 0.62 + 2, "La tuerca no cabe en ese diámetro", "The nut does not fit in that diameter", "diameter")
        pocket = max(tall, h - 6 if v.shaft == "bolt" else tall)
        cuts += [hexagon(flats, tall + 1, (0, 0, -1)), rod(k.hole(m["clear"]) / 2, min(h - 1.6, 14), (0, 0, 0))] if v.shaft == "nut" else [hexagon(flats, pocket, (0, 0, h - pocket + 0.01)), rod(k.hole(m["clear"]) / 2, h + 2, (0, 0, -1))]
        k.needs(f"{'Tuerca' if v.shaft == 'nut' else 'Tornillo hexagonal'} M{v.size:g}".replace(".", ","), f"M{v.size:g} {'nut' if v.shaft == 'nut' else 'hexagon bolt'}")
    body = take(body, *cuts)
    k.body("main", body, "Mando", "Knob", down=(0, 0, 1) if v.shaft != "bolt" and not v.mark else (0, 0, -1) if v.shaft == "bolt" else (0, 0, 1))
    k.dim("diameter", (-r, 0, h), (r, 0, h), out=(0, 0, 1), gap=10, both=True, kind="diameter")
    k.dim("height", (r, 0, 0), (r, 0, h), out=(1, 0, 0), gap=9)
    if v.shaft in ("d", "round"):
        s = v.shaft_d / 2
        k.dim("shaft_d", (-s, 0, 0), (s, 0, 0), out=(0, 0, -1), gap=8, both=True, kind="diameter")
        k.dim("depth", (-s, 0, 0), (-s, 0, deep), out=(-1, 0, 0), gap=r + 8)
        if v.shaft == "d":
            k.dim("flat", (0, -s, 0), (0, v.flat - s, 0), out=(0, 0, -1), gap=18)
    top = max(4.0, min(5.0, deep))
    ring = seat + 3.2
    k.must_fit("shaft", "snug" if v.shaft == "d" else "slide" if v.shaft == "round" else "snug", (-ring, ring, -ring, ring, 0, top), "Agujero del eje", "Shaft hole", "main")
