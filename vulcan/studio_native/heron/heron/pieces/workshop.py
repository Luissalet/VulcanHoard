"""What a workshop would say before printing: where it breaks and with how much weight, how to lay it on the bed, which wall is short, how many
grams and hours. Every remark that can be fixed carries the change that fixes it, already computed."""
from __future__ import annotations

import math
import unicodedata

import numpy as np

from . import engine, fit, strength

ENOUGH, TARGET = 2.0, 2.3                         # times the load: what is accepted, and what a fix aims at
AXES = [(0, 0, -1), (0, 0, 1), (0, 1, 0), (0, -1, 0), (1, 0, 0), (-1, 0, 0)]
WARM = "coche automóvil salpicadero horno cocina radiador calefacción lavavajillas motor car dashboard oven kitchen radiator engine".split()
OUTSIDE = "exterior terraza jardín balcón sol lluvia intemperie calle outdoor garden balcony sun rain".split()


def _plain(text):
    return "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")


def es_number(value, digits=1):
    text = f"{value:.{digits}f}"
    return (text.rstrip("0").rstrip(".") if "." in text else text).replace(".", ",")


def en_number(value, digits=1):
    text = f"{value:.{digits}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def lay(kit, orient):
    """The side of every body that goes on the bed."""
    return {b.name: tuple(float(q) for q in ((orient or {}).get(b.name) or b.down)) for b in kit.made.bodies}


def plate(kit, meshes, down, setup):
    """Grams, minutes and what hangs, with every body and copy."""
    parts, hang = [], {}
    for body in kit.made.bodies:
        v, f = meshes[body.name]
        m = engine.measures(v, f)
        o = engine.overhang(v, f, down[body.name], setup["layer"])
        hang[body.name] = o
        parts.append({"volume_mm3": m["volume_mm3"], "side_mm2": o["side_mm2"], "flat_mm2": o["flat_mm2"], "height": o["height_mm"], "copies": body.copies, "support_mm3": o["support_mm3"]})
    return engine.estimate(parts, setup), hang


def strain(ident, given, setup, results, orient, *, most=9000, ups=None):
    """The weakest loaded body: ``(judgement, body, load)`` or None. Weights that stay count against the strength that is left with time."""
    _found, _values, kit = engine.make(ident, given, setup, results)
    down = lay(kit, orient)
    material = fit.MATERIALS[setup["material"]]
    worst = None
    for body in kit.made.bodies:
        loads = [l for l in kit.made.loads if l["body"] in (None, body.name)]
        held = [h["box"] for h in kit.made.held if h["body"] in (None, body.name)]
        if not loads or not held or (loads[0]["body"] is None and body is not kit.made.bodies[0]):
            continue
        v, f = engine.mesh_of(body.shape, "draft")
        up = tuple(-q for q in down[body.name])
        found = strength.judge(v, f, setup, material, held, [(l["box"], l["direction"], l["kg"] * strength.G) for l in loads], [up, *(ups or [])], most=most)
        if found is None:
            continue
        left = 1.0 if all(l["brief"] for l in loads) else material["creep"]
        found["margin"] *= left
        found["margins"] = [q * left for q in found["margins"]]
        if worst is None or found["margin"] < worst[0]["margin"]:
            worst = (found, body, loads[0])
    return worst


def _step_up(param, value):
    step = param.step or 0.5
    return round(min(param.high, math.ceil(value / step - 1e-6) * step), 3)


def _strengthen(found, given, values, setup, results, orient, margin, tell):
    """The cheapest change that makes it hold, trying what the recipe says a workshop would touch."""
    def cost(params, use):
        _f, _v, kit = engine.make(found.id, params, use, results)
        meshes = {b.name: engine.mesh_of(b.shape) for b in kit.made.bodies}
        return plate(kit, meshes, lay(kit, orient), use)[0]

    before = cost(given, setup)
    ways, ratio = [], TARGET / max(margin, 0.02)
    for name in found.stronger[:3]:
        param = found.param(name)
        now = values[name]
        power = 0.5 if name in ("thick", "wall") else 1.0
        value = now * min(ratio ** power, 2.2)
        for _ in range(2):                                               # one guess and one correction
            value = _step_up(param, value)
            if value <= now:
                break
            tell()
            try:
                judged = strain(found.id, {**given, name: value}, setup, results, orient)
            except ValueError:
                break
            if judged is None:
                break
            if judged[0]["margin"] >= ENOUGH:
                after = cost({**given, name: value}, setup)
                ways.append({"changes": [{"path": f"params/{name}", "before": now, "after": value}], "margin": judged[0]["margin"], "grams": round(after["grams"] - before["grams"], 1), "minutes": after["minutes"] - before["minutes"],
                             "es": f"{param.es}: {es_number(now)} → {es_number(value)}", "en": f"{param.en}: {en_number(now)} → {en_number(value)}"})
                break
            value *= min(1.6, (TARGET / max(judged[0]["margin"], 0.05)) ** power)
            if value > param.high:
                break
    if setup["walls"] < 6 and margin > 0.5:                              # the same shape with more plastic where it works
        more = {**setup, "walls": min(8, setup["walls"] + (2 if margin > 1.2 else 3)), "infill": max(setup["infill"], 0.25)}
        tell()
        judged = strain(found.id, given, more, results, orient)
        if judged and judged[0]["margin"] >= ENOUGH:
            after = cost(given, more)
            changes = [{"path": f"setup/{q}", "before": setup[q], "after": more[q]} for q in ("walls", "infill") if more[q] != setup[q]]
            ways.append({"changes": changes, "margin": judged[0]["margin"], "grams": round(after["grams"] - before["grams"], 1), "minutes": after["minutes"] - before["minutes"],
                         "es": f"{more['walls']} paredes y {round(more['infill'] * 100)} % de relleno", "en": f"{more['walls']} walls and {round(more['infill'] * 100)} % infill"})
    return sorted(ways, key=lambda w: (w["minutes"], w["grams"]))


def check(ident, given, setup, results, orient=None, about="", tell=lambda *_: None):
    """The whole report of a part. ``about`` is what the person asked for: it says if the part will be in the heat or in the sun."""
    found, values, kit = engine.make(ident, given, setup, results)
    down = lay(kit, orient)
    meshes = {b.name: engine.mesh_of(b.shape, "draft") for b in kit.made.bodies}
    figures, hang = plate(kit, meshes, down, setup)
    material = fit.MATERIALS[setup["material"]]
    remarks, seen = [], {"figures": figures, "remarks": []}

    def say(key, level, es, en, spot=None, body=None, fixes=()):
        remarks.append({"id": key, "level": level, "es": es, "en": en, "spot": spot, "body": body, "fixes": list(fixes)})

    # ---- does it hold
    tell()
    judged = strain(ident, given, setup, results, orient, ups=[tuple(-q for q in a) for a in AXES]) if kit.made.loads else None
    if judged:
        result, body, load = judged
        margin, breaks = result["margin"], load["kg"] * result["margin"]
        seen["strength"] = {"margin": round(margin, 2), "breaks_kg": round(breaks, 1), "asked_kg": load["kg"], "spot": result["spot"], "between_layers": result["between"], "sag_mm": result["sag_mm"], "body": body.name,
                            "cube_mm": result["cube_mm"], "load": {"es": load["es"], "en": load["en"]}}
        seen["_field"] = (body.name, result["points"], result["field"] / max(1e-9, material["creep"] if not load["brief"] else 1.0))
        how_es = "se abre entre capas" if result["between"] else "se dobla hasta romper"
        how_en = "the layers come apart" if result["between"] else "it bends until it snaps"
        if margin < ENOUGH:
            fixes = _strengthen(found, given, values, setup, results, orient, margin, tell)
            best = max(range(len(AXES)), key=lambda i: result["margins"][i + 1])
            if result["margins"][best + 1] > 1.35 * margin and tuple(AXES[best]) != tuple(down[body.name]):
                side = AXES[best]
                flat = engine.overhang(*meshes[body.name], side, setup["layer"])
                if flat["support_mm3"] < 0.12 * engine.measures(*meshes[body.name])["volume_mm3"] and flat["bed_mm2"] > 40 and flat["height_mm"] <= setup["bed"][2] and result["margins"][best + 1] >= ENOUGH:
                    other = plate(kit, meshes, {**down, body.name: side}, setup)[0]
                    fixes.insert(0, {"changes": [{"path": f"orient/{body.name}", "before": list(down[body.name]), "after": list(side)}], "margin": result["margins"][best + 1], "grams": round(other["grams"] - figures["grams"], 1), "minutes": other["minutes"] - figures["minutes"],
                                     "es": "Imprimirla de lado: las capas quedan a lo largo del esfuerzo", "en": "Print it on its side: the layers run along the pull"})
            say("strength", "bad" if margin < 1.2 else "warn",
                f"Se parte aquí con unos {es_number(breaks, 1 if breaks < 10 else 0)} kg: {how_es}. Has pedido {es_number(load['kg'])} kg y conviene que aguante el doble",
                f"It breaks here at about {en_number(breaks, 1 if breaks < 10 else 0)} kg: {how_en}. You asked for {en_number(load['kg'])} kg and it should hold twice that", result["spot"], body.name, fixes)
        else:
            say("strength", "good", f"Aguanta unos {es_number(breaks, 0)} kg antes de partirse, y has pedido {es_number(load['kg'])} kg. Cuando se rompa será aquí: {how_es}",
                f"It holds about {en_number(breaks, 0)} kg before it breaks, and you asked for {en_number(load['kg'])} kg. When it does break it will be here: {how_en}", result["spot"], body.name)
        if result["sag_mm"] > 1.5 and margin >= ENOUGH and setup["material"] != "tpu":
            say("sag", "warn", f"Con ese peso cede {es_number(result['sag_mm'])} mm", f"It gives {en_number(result['sag_mm'])} mm under that weight", result["spot"], body.name)

    # ---- how it lies on the bed
    seen["lay"] = {}
    for body in kit.made.bodies:
        o, side = hang[body.name], down[body.name]
        volume = engine.measures(*meshes[body.name])["volume_mm3"]
        seen["lay"][body.name] = {"down": list(side), **o}
        need_support = o["support_mm3"] > max(60.0, 0.02 * volume)
        if need_support:
            others = []
            for axis in AXES:
                t = engine.overhang(*meshes[body.name], axis, setup["layer"])
                if t["support_mm3"] < 0.4 * o["support_mm3"] and t["bed_mm2"] > 30 and t["height_mm"] <= setup["bed"][2]:
                    others.append((t["support_mm3"], t["height_mm"], axis))
            fixes = []
            if others:
                axis = min(others)[2]
                other = plate(kit, meshes, {**down, body.name: axis}, setup)[0]
                fixes = [{"changes": [{"path": f"orient/{body.name}", "before": list(side), "after": list(axis)}], "grams": round(other["grams"] - figures["grams"], 1), "minutes": other["minutes"] - figures["minutes"], "es": "Darle la vuelta en la cama", "en": "Turn it over on the bed"}]
            say(f"overhang-{body.name}", "warn", f"Hay {es_number(o['area_mm2'] / 100)} cm² en el aire: necesita soportes", f"{en_number(o['area_mm2'] / 100)} cm² hang in the air: it needs supports", o["spot"], body.name, fixes)
        w, d = sorted(o["footprint"], reverse=True)
        bw, bd = sorted(setup["bed"][:2], reverse=True)
        if w > bw or d > bd or o["height_mm"] > setup["bed"][2]:
            diagonal = w * math.cos(math.pi / 4) + d * math.sin(math.pi / 4) <= min(bw, bd) and o["height_mm"] <= setup["bed"][2]
            if diagonal:
                say(f"bed-{body.name}", "note", f"No cabe recta en la cama de {es_number(bw, 0)} × {es_number(bd, 0)} mm, pero sí en diagonal", f"It does not fit straight on the {en_number(bw, 0)} × {en_number(bd, 0)} mm bed, but it does across", None, body.name)
            else:
                ways = []
                for axis in AXES:
                    t = engine.overhang(*meshes[body.name], axis, setup["layer"])
                    tw, td = sorted(t["footprint"], reverse=True)
                    if tw <= bw and td <= bd and t["height_mm"] <= setup["bed"][2]:
                        ways.append((t["support_mm3"], -t["bed_mm2"], axis))
                fixes = []
                if ways:
                    axis = min(ways)[2]
                    other = plate(kit, meshes, {**down, body.name: axis}, setup)[0]
                    fixes = [{"changes": [{"path": f"orient/{body.name}", "before": list(side), "after": list(axis)}], "grams": round(other["grams"] - figures["grams"], 1), "minutes": other["minutes"] - figures["minutes"],
                              "es": "Imprimirla de pie, que así sí cabe", "en": "Print it standing, which does fit"}]
                say(f"bed-{body.name}", "bad", f"Mide {es_number(w, 0)} × {es_number(d, 0)} × {es_number(o['height_mm'], 0)} mm y no cabe en la cama de {es_number(bw, 0)} × {es_number(bd, 0)}", f"It is {en_number(w, 0)} × {en_number(d, 0)} × {en_number(o['height_mm'], 0)} mm and does not fit on the {en_number(bw, 0)} × {en_number(bd, 0)} bed", None, body.name, fixes)
        if o["height_mm"] > 3.2 * math.sqrt(max(1.0, o["bed_mm2"])) and o["height_mm"] > 25:
            say(f"brim-{body.name}", "note", "Es alta para lo poco que pisa: ponle un borde de 5 mm en la primera capa", "It is tall for how little it stands on: give it a 5 mm brim", None, body.name)

    # ---- walls
    line = setup["nozzle"] * 1.05
    for name in ("wall", "thick"):
        param = found.param(name)
        if param is None:
            continue
        lines = values[name] / line
        if values[name] < 2 * line - 0.02:
            value = _step_up(param, 2 * line)
            say(f"wall-{name}", "bad", f"{param.es} de {es_number(values[name])} mm con boquilla de {es_number(setup['nozzle'])}: es una sola línea y se raja", f"{param.en} of {en_number(values[name])} mm with a {en_number(setup['nozzle'])} nozzle: it is a single line and it will split", None, None,
                [{"changes": [{"path": f"params/{name}", "before": values[name], "after": value}], "es": f"{param.es}: {es_number(values[name])} → {es_number(value)}", "en": f"{param.en}: {en_number(values[name])} → {en_number(value)}"}])
        elif lines < 4 and abs(lines - round(lines)) > 0.3:
            value = round(math.ceil(lines) * line, 2)
            say(f"wall-{name}", "note", f"{param.es} de {es_number(values[name])} mm son {es_number(lines)} líneas: queda un hueco dentro", f"{param.en} of {en_number(values[name])} mm is {en_number(lines)} lines: it leaves a gap inside", None, None,
                [{"changes": [{"path": f"params/{name}", "before": values[name], "after": value}], "es": f"{param.es}: {es_number(values[name])} → {es_number(value, 2)}, {math.ceil(lines)} líneas justas", "en": f"{param.en}: {en_number(values[name])} → {en_number(value, 2)}, exactly {math.ceil(lines)} lines"}])

    # ---- the plastic for the place
    words = set(_plain(about).replace(",", " ").split())
    swaps = lambda to: [{"changes": [{"path": "setup/material", "before": setup["material"], "after": to}], "es": f"Imprimirla en {fit.MATERIALS[to]['name']}", "en": f"Print it in {fit.MATERIALS[to]['name']}"}]  # noqa: E731
    if material["heat"] < 70 and words & {_plain(w) for w in WARM}:
        say("heat", "warn", f"{material['name']} se ablanda a {material['heat']} °C, y ahí se alcanzan", f"{material['name']} softens at {material['heat']} °C, and it gets that hot there", None, None, swaps("petg"))
    elif setup["material"] in ("pla", "pla-cf", "abs") and words & {_plain(w) for w in OUTSIDE}:
        say("sun", "warn", f"{material['name']} al sol se deforma o se pone quebradizo", f"{material['name']} warps or turns brittle in the sun", None, None, swaps("asa"))
    elif found.material and setup["material"] == "pla" and found.material != "pla":
        why = {"petg": ("Tiene que ceder un poco sin partirse, y el PLA es rígido", "It has to give a little without snapping, and PLA is stiff"), "tpu": ("Tiene que agarrar y el PLA resbala", "It has to grip, and PLA slides")}[found.material]
        why = {"gear": ("Los dientes se gastan con el uso, y el PLA antes que el PETG", "The teeth wear with use, and PLA sooner than PETG"),
               "funnel": ("Se lava con agua caliente, y ahí el PLA se deforma", "It is washed in hot water, and PLA warps there"),
               "plant_pot": ("Va a estar siempre húmeda, y el PETG lo lleva mejor", "It will always be damp, and PETG copes better"),
               "corner_guard": ("Para que amortigüe tiene que ser blanda", "It has to be soft to cushion a knock")}.get(found.id, why)
        say("material", "note", why[0], why[1], None, None, swaps(found.material))

    # ---- the fits
    for kind, value in kit.used.items():
        got, source = fit.clearance(kind, setup, results)
        zone = next((z for z in kit.made.critical if z["kind"] == kind), None)
        if zone and source == "table":
            say(f"fit-{zone['id']}", "note", f"{zone['es']}: {es_number(got, 2)} mm de holgura, de tabla. Con tu impresora no la ha probado nadie", f"{zone['en']}: {en_number(got, 2)} mm of play, from the table. Nobody has tried it on your printer", [round((zone["box"][0] + zone["box"][1]) / 2, 2), round((zone["box"][2] + zone["box"][3]) / 2, 2), round((zone["box"][4] + zone["box"][5]) / 2, 2)], zone["body"], [{"test": zone["id"], "es": "Imprimir la prueba de encaje", "en": "Print the fit test"}])
    rank = {"bad": 0, "warn": 1, "good": 2, "note": 3}
    seen["remarks"] = sorted(remarks, key=lambda r: rank[r["level"]])
    seen["hardware"], seen["notes"] = kit.made.hardware, kit.made.notes
    return seen


def heat(points, field, corners):
    """The share of the strength used at every corner the page draws, from the nearest node of the grid (0..255, 255 is broken)."""
    from scipy.spatial import cKDTree

    good = field > 0
    distance, near = cKDTree(points[good]).query(corners, k=3)
    weight = 1 / np.maximum(distance, 1e-3)
    value = (field[good][near] * weight).sum(axis=1) / weight.sum(axis=1)
    return np.clip(value * 255, 0, 255).astype(np.uint8)
