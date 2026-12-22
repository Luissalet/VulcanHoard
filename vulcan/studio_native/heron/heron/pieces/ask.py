"""Reads what a person asks for: which solution of the library it is, which dimensions came with it and what is left to ask.

No model is needed for the ordinary: «un soporte para un router de 23 x 15 x 4 cm, sin taladrar» says it all. When the sentence matches nothing the
answer says so, and ``guide`` may ask the language model to choose with the same catalogue in its hands."""
from __future__ import annotations

import json
import re
import unicodedata

from . import catalog

UNITS = {"mm": 1.0, "milimetros": 1.0, "milimetro": 1.0, "millimetres": 1.0, "millimeters": 1.0, "cm": 10.0, "centimetros": 10.0, "centimetro": 10.0, "centimetres": 10.0, "centimeters": 10.0,
         "m": 1000.0, "metros": 1000.0, "metro": 1000.0, "pulgadas": 25.4, "pulgada": 25.4, "inches": 25.4, "inch": 25.4, "in": 25.4, '"': 25.4, "''": 25.4}
WEIGHTS = {"kg": 1.0, "kilo": 1.0, "kilos": 1.0, "kilogramos": 1.0, "g": 0.001, "gr": 0.001, "gramos": 0.001, "grams": 0.001, "lb": 0.4536, "lbs": 0.4536}
NUMBER_WORDS = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "doce": 12, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                "six": 6, "eight": 8, "ten": 10, "twelve": 12}
#: Things whose size everybody shares: the words, and what they fill in when the recipe has that dimension.
THINGS = [
    ("pilas? aaa|aaa", "Pila AAA, 10,5 mm", "AAA battery, 10.5 mm", {"diameter": 10.5, "deep": 25}), ("pilas? aa|aa", "Pila AA, 14,5 mm", "AA battery, 14.5 mm", {"diameter": 14.5, "deep": 28}),
    ("18650", "Celda 18650, 18,6 mm", "18650 cell, 18.6 mm", {"diameter": 18.6, "deep": 36}), ("cr2032", "CR2032, 20 × 3,2 mm", "CR2032, 20 × 3.2 mm", {"diameter": 20, "deep": 14}),
    ("latas? de (refresco|cerveza|coca)|soda can|beer can", "Lata de 330 ml, 66 mm", "330 ml can, 66 mm", {"diameter": 66, "deep": 60}), ("raspberry pi [345]b?|raspberry", "Raspberry Pi, 85 × 56 mm", "Raspberry Pi, 85 × 56 mm", {"length": 85, "width": 56, "height": 22, "inset": 3.5, "board_screw": 2.5, "port": 52, "port_height": 17}),
    ("arduino uno|arduino", "Arduino Uno, 69 × 54 mm", "Arduino Uno, 69 × 54 mm", {"length": 69, "width": 54, "height": 18, "inset": 2.5, "board_screw": 3.0}), ("esp32", "ESP32 DevKit, 52 × 28 mm", "ESP32 DevKit, 52 × 28 mm", {"length": 52, "width": 28, "height": 14, "inset": 2.5, "board_screw": 2.5}),
    ("cartas|naipes|playing cards", "Baraja, 63 × 88 × 20 mm", "Deck of cards, 63 × 88 × 20 mm", {"length": 92, "width": 67, "height": 22}), ("tablet|tableta|ipad", "Tableta, 9 mm con funda", "Tablet, 9 mm with its case", {"thick_device": 10, "width": 130, "tall": 130}),
    ("lapices|lapiz|rotuladores|boligrafos|pencils?|pens?", "Lápiz o bolígrafo, 11 mm", "Pencil or pen, 11 mm", {"diameter": 11.5}), ("cepillos? de dientes|toothbrush(es)?", "Cepillo de dientes, 13 mm", "Toothbrush, 13 mm", {"diameter": 13.5}), ("destornilladores|screwdrivers?", "Destornillador, 8 mm de varilla", "Screwdriver, 8 mm shaft", {"diameter": 9}),
    ("cable usb|usb|cargador|charger", "Cable USB, 4 mm", "USB cable, 4 mm", {"diameter": 4}), ("cable hdmi|hdmi", "Cable HDMI, 7 mm", "HDMI cable, 7 mm", {"diameter": 7}), ("cable de red|ethernet|network cable", "Cable de red, 6 mm", "Network cable, 6 mm", {"diameter": 6}),
    ("mando del horno|mando de la cocina|vitro|oven knob|stove knob", "Eje de cocina, 6 mm con cara plana", "Cooker shaft, 6 mm with a flat", {"shaft": "d", "shaft_d": 6, "flat": 4.6, "diameter": 40, "height": 22}), ("potenciometro|potentiometer", "Potenciómetro, eje de 6 mm", "Potentiometer, 6 mm shaft", {"shaft": "d", "shaft_d": 6, "flat": 4.5}),
    ("puertas? de (casa|interior|la habitacion|el bano|habitacion)|gancho para la puerta|interior door", "Puerta de interior, 35 mm", "Interior door, 35 mm", {"edge": 35}), ("bobinas? de filamento|filamento|filament", "Bobina de filamento de 1 kg", "1 kg filament spool", {"core": 52, "roll": 200, "height": 72}), ("papel higienico|toilet paper", "Rollo de papel higiénico", "Toilet paper roll", {"core": 40, "roll": 110, "height": 100}), ("papel de cocina|rollo de cocina|kitchen roll|paper towels?", "Rollo de cocina, 23 cm", "Kitchen roll, 23 cm", {"core": 40, "roll": 120, "height": 220}),
    ("taladros?|atornillador(es)?|cordless drill|drill holder", "Taladro de batería", "Cordless drill", {"opening": 48, "reach": 90}), ("guitarras?|guitars?|bajo electrico", "Mástil de guitarra, 50 mm", "Guitar neck, 50 mm", {"opening": 54, "reach": 80}), ("martillos?|hammers?", "Mango de martillo, 32 mm", "Hammer handle, 32 mm", {"opening": 34, "reach": 45}),
    ("cuadros?", "Un cuadro va pegado a la pared", "A picture sits close to the wall", {"reach": 12}), ("mesa|escritorio|desk|table", "", "", {}),
]
LOADS = [("abrigos?|chaquetas?|coats?|jackets?", 3), ("mochilas?|backpacks?", 8), ("cascos?|helmets?", 2), ("bici|bicicleta|bicycle|bike", 16), ("auriculares|headphones?|headset", 0.6), ("toallas?|towels?", 1.5), ("llaves|keys", 0.4), ("bolsos?|bolsas?|bags?", 5), ("libros|books", 20), ("macetas?|plantas?|plants?", 5),
         ("ollas?|sarten(es)?|pans?|pots?", 3), ("escobas?|fregonas?|brooms?|mops?", 1), ("guitarras?|guitars?", 5), ("trapos?|delantal", 0.5), ("microondas|microwave", 15), ("cama|bed", 120), ("router|modem|switch", 0.6), ("portatil|laptop", 2.5), ("regleta|power strip", 0.8), ("cuadros?|pictures?", 4), ("taladros?|atornillador(es)?|drills?", 2.5), ("martillos?|hammers?", 1), ("patinetes?|scooters?", 15), ("rastrillos?|palas?|azadas?|rakes?|shovels?", 2.5)]
NOISE = set("de del la el los las un una unos unas para por con sin que en al a y o mi me se lo su the for with and an of to my que quiero necesito hazme haz quisiera pieza una algo i need want make".split())


def plain(text: str) -> str:
    """Lower case with no accents, the same length as the original wherever a letter stays a letter."""
    out = "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")
    return out.replace("×", "x").replace("ø", " diametro ").replace("⌀", " diametro ").replace("″", '"')


def _stem(word: str) -> str:
    for end in ("es", "s"):
        if len(word) > 4 and word.endswith(end):
            return word[: -len(end)]
    return word


def _phrases(words: str):
    return [p.strip() for p in plain(words).split(",") if p.strip()]


def match(text: str) -> list[tuple[str, float]]:
    """The recipes a sentence may mean, the best first."""
    said = f" {re.sub(r'[^a-z0-9ñ. ]+', ' ', plain(text))} "
    stems = {_stem(w) for w in said.split()}
    head = next((_stem(w) for w in said.split() if w not in NOISE), "")    # «bisagra para la tapa de una caja» is a hinge
    scores = []
    for found in catalog.load().values():
        score = 0.0
        for phrase in dict.fromkeys(_phrases(found.words) + [plain(found.es), plain(found.en)]):
            tokens = [w for w in phrase.split() if w not in NOISE]
            if not tokens:
                continue
            if f" {phrase} " in said or f" {phrase}s " in said:
                score = max(score, 0) + 2.0 * len(tokens) + len(phrase) / 14
            elif len(tokens) > 1 and all(_stem(t) in stems for t in tokens):
                score += 1.4 * len(tokens)
        if score and any(_stem(p.split()[0]) == head for p in _phrases(found.words) if p):
            score += 3.0
        if score:
            scores.append((found.id, round(score, 2)))
    scores.sort(key=lambda s: -s[1])
    return _settle(said, scores)


def _settle(said, scores):
    """What the words mean together when each one alone points to several recipes."""
    boost = {}

    def when(pattern, ident, points):
        if re.search(pattern, said):
            boost[ident] = boost.get(ident, 0) + points

    when(r"\btapa.*(rosca|enrosc)|threaded lid", "screw_lid", 8)
    when(r"\btapa.*(mando|pilas|juguete)|(mando|pilas).*\btapa", "battery_cover", 8)
    when(r"\bcaja.*(placa|sensor|raspberry|arduino|esp32|circuito)", "electronics_box", 8)
    when(r"\b(tubos?|mangueras?|aspiradora)\b.*\b(a|y|con|to|and)\b.*\d", "tube_adapter", 3)
    when(r"(de|from) \d+([.,]\d+)?( ?mm)? (a|to) \d+", "tube_adapter", 2)
    when(r"\b(gancho|percha|colgador|toallero)s?\b.*\b(puerta|canto|tablero|mesa)\b|door hook", "over_hook", 6)
    when(r"\btapa\b.*\btubo\b", "round_cap", 6)
    when(r"\bgancho.*\bbarra|barra.*\bgancho", "s_hook", 5)
    when(r"\bbarra\b.*(armario|cortina|ropero)", "rod_socket", 6)
    when(r"\bcajon\b.*(separador|dividir|divisor)|(separador|dividir|divisor).*\bcajon", "drawer_divider", 6)
    when(r"\bpata\b.*\bsilla|\bsilla\b.*(pata|taco|contera)", "leg_cap", 7)
    when(r"(bajo|debajo) (de )?(la |el )?(mesa|escritorio)", "under_desk", 7)
    when(r"(elevar|subir|levantar|alzar)", "riser", 5)
    when(r"\bagujero.*(cables?)|cables?.*agujero", "grommet", 5)
    when(r"\btap(a|ar|on)\b.*\bagujero", "hole_plug", 5)
    when(r"\btapa\b.*\b(registro|llave de paso|arqueta|trampilla|hueco de la pared|caja de (la|los|empalmes|registro))", "blank_plate", 8)
    when(r"\bpalo\b|\bmango (de|del) (la |el )?(escoba|fregona|rastrillo|pala|azada)", "pipe_clip", 6)
    when(r"\b(sujet\w+|sujecion|soporte|clip|fijar|colgar|holder)\b.*\b(tubo|tuberia|manguera|hose|pipe)\b", "pipe_clip", 5)
    when(r"\b(boligrafos?|lapiz|lapices|rotuladores?|pens?|pencils?)\b", "cell_rack", 5)
    when(r"\bescuadras?\b", "shelf_bracket", 5)
    when(r"\bmandos?\b.*\b(xbox|consola|playstation|ps[345]|nintendo|switch|videojuegos)\b|\b(soporte|colgar|guardar|sujetar|holder)\b.*\bmandos?\b(?!.*\b(horno|cocina|vitro|radiador))", "knob", -20)     # to hold it, not to turn it
    when(r"\b(pilas?|batteries)\b", "cell_rack", 2)
    when(r"\bmando\b.*(horno|cocina|vitro|radiador)", "knob", 7)
    when(r"\bpuerta\b.*(sujet|tope|cierre|no se cierre)", "wedge", 6)
    when(r"\b(hook|gancho).*\b(rail|riel|bar|rod|pole)\b", "s_hook", 5)
    when(r"\b(brocas?|drill bits?)\b", "cell_rack", 5)
    when(r"\b(union|unir|empalm\w+|juntar|join|joining|connect)\b.*\b(tubos?|pipes?|tubes?|mangueras?|hoses?)\b", "tube_adapter", 6)
    when(r"\b(ruedas?|wheels?)\b(?! dentada).*\b(eje|axle|carr\w+|juguete|mueble|silla|maleta|cart|toy|chair)\b|\b(poleas?|roldanas?|pulleys?)\b", "wheel", 4)
    when(r"\b(cerrar|cierre|closer|close|seal\w*)\b.*\b(bolsas?|bags?)\b", "bag_clip", 5)
    when(r"\b(cuadros?|fotos?|photos?|pictures?)\b.*\bmarcos?\b|\bmarcos?\b.*\b(cuadros?|fotos?|photos?|laminas?)\b|\b(photo|picture) frame", "photo_frame", 5)
    total = dict(scores)
    for ident, points in boost.items():
        total[ident] = round(total.get(ident, 0) + points, 2)
    return sorted(((i, points) for i, points in total.items() if points > 0), key=lambda s: -s[1])


# ---------------------------------------------------------------------------------------------------- numbers
NUMBER = r"(\d+(?:[.,]\d+)?)"
UNIT = r"(?:(mm|milimetros?|millimet(?:re|er)s?|cm|centimetros?|centimet(?:re|er)s?|metros?|m|pulgadas?|inch(?:es)?|in|\"|'')(?![a-z]))"


def numbers(said: str) -> list[dict]:
    """Every number of a sentence with its unit, its place and the group it came in (``10 x 20 x 30 cm`` is one group)."""
    out, taken, group = [], [], 0

    def add(start, end, value, unit=None, kind="", which=None):
        out.append({"at": start, "end": end, "value": value, "unit": unit, "kind": kind, "group": which})
        taken.append((start, end))

    def used(start, end):
        return any(a < end and start < b for a, b in taken)

    for m in re.finditer(r"\bdel? ?(?:n[uo]\.? ?)?\d+ al \d+\b(?! ?(?:mm|cm))|\bfrom \d+ to \d+\b(?! ?(?:mm|cm))", said):
        taken.append((m.start(), m.end()))                               # «brocas del 1 al 10»: which ones, not how big
    for m in re.finditer(rf"\bm ?(2[.,]5|2|3|4|5|6|8)(?![\d.,]*\d| ?(?:mm|cm|x))\b", said):
        add(m.start(), m.end(), float(m[1].replace(",", ".")), None, "metric")
    for m in re.finditer(rf"{NUMBER}\s*{UNIT}?(?=\s*(?:a|to)\s*{NUMBER}\s*{UNIT}?\s*(?:x|por|by)\s*\d)(?:\s*(?:a|to|x|por|by)\s*{NUMBER}\s*{UNIT}?)+|{NUMBER}\s*{UNIT}?(?:\s*(?:x|por|by)\s*{NUMBER}\s*{UNIT}?)+", said):
        if used(m.start(), m.end()):
            continue
        group += 1
        parts = list(re.finditer(rf"{NUMBER}\s*{UNIT}?", m[0]))
        last = next((p[2] for p in reversed(parts) if p[2]), None)
        for p in parts:
            unit = p[2] or last
            add(m.start() + p.start(), m.start() + p.end(), float(p[1].replace(",", ".")) * UNITS.get(unit or "mm", 1.0), unit or "mm?", "", group)
    for m in re.finditer(rf"{NUMBER}\s*(kg|kilos?|kilogramos|gramos|grams|gr|g|lbs?)\b", said):
        if not used(m.start(), m.end()):
            add(m.start(), m.end(), float(m[1].replace(",", ".")) * WEIGHTS[m[2]], "kg", "load")
    for m in re.finditer(rf"{NUMBER}\s*(?:°|º|grados|degrees)", said):
        if not used(m.start(), m.end()):
            add(m.start(), m.end(), float(m[1].replace(",", ".")), "deg", "deg")
    for m in re.finditer(r"(?<![\d.,/])(?:(\d) )?(\d)/(\d{1,2})\s*(?:\"|''|pulgadas?|inch(?:es)?|in\b)", said):
        if not used(m.start(), m.end()):
            add(m.start(), m.end(), (float(m[1] or 0) + float(m[2]) / float(m[3])) * 25.4, "in")
    for m in re.finditer(rf"(?<![a-z\d.,]){NUMBER}\s*{UNIT}?", said):
        if not used(m.start(), m.end()):
            add(m.start(), m.end(), float(m[1].replace(",", ".")) * UNITS.get(m[2] or "mm", 1.0), m[2], "" if m[2] or "." in m[1] or "," in m[1] else "bare")
    for m in re.finditer(r"\b(" + "|".join(NUMBER_WORDS) + r")\b(?= aa | [a-z]{3,}| \d[\d.,]* ?(?:mm|cm) [a-z]{3,})", said):
        if not used(m.start(), m.end()):
            add(m.start(), m.end(), float(NUMBER_WORDS[m[1]]), None, "word")
    # «de 32 a 40 mm»: the unit of the last one is of both
    out.sort(key=lambda n: n["at"])
    for a, b in zip(out, out[1:]):
        if a["unit"] is None and a["kind"] == "bare" and b["unit"] in UNITS and re.fullmatch(r"\s*(a|y|hasta|to|and|-)\s*", said[a["end"]:b["at"]]):
            a["value"], a["unit"], a["kind"] = a["value"] * UNITS[b["unit"]], b["unit"], ""
    return out


def _aliases(param) -> set[str]:
    return {w for w in plain(param.words).split() if len(w) > 1 or w == "ø"}


def _near(said, item, params) -> str | None:
    """The param a number is named after: «120 de ancho», «ancho 120», «6 dientes»."""
    stop = r"[,;](?!\d)"                                                 # a comma ends what is said of a number
    after = re.findall(r"[a-zñ]+", re.split(stop, said[item["end"]:item["end"] + 34])[0])[:4]
    before = re.findall(r"[a-zñ]+|[\d.,]+", re.split(stop, said[max(0, item["at"] - 34):item["at"]])[-1])[::-1][:4]
    own = not re.match(r"\s*(?:mm|cm|m)?\s*[a-zñ]+ (?:de |del |of )?\d", said[item["end"]:item["end"] + 34])      # «módulo 2 eje 6»: the word after is of the next number
    best, points = None, 0.0
    for param in params:
        words = _aliases(param)
        if param.kind == "count":
            if item["unit"] or item["value"] != int(item["value"]) or (item["kind"] == "word" and item["value"] == 1):
                continue
            for i, w in enumerate(after[:2]):
                if (w in words or _stem(w) in {_stem(x) for x in words}) and 5 - i > points:
                    best, points = param.name, 5 - i
        elif param.kind in ("mm", "number", "deg", "kg"):
            if item["kind"] == "word":
                continue
            if after[:1] and after[0] in ("de", "of") and len(after) > 1 and after[1] in words and 4.5 > points:
                best, points = param.name, 4.5
            elif after[:1] and after[0] in words and (4 if own else 2.9) > points:
                best, points = param.name, 4 if own else 2.9
            elif after[1:2] and len(after[0]) == 1 and after[1] in words and 3.9 > points:
                best, points = param.name, 3.9
            for i, w in enumerate(before):
                if re.match(r"[\d.,]", w):                               # another number is in between: the word is its own
                    break
                # «agujero de mesa de 60 mm»: the number is of the hole, the first of the two
                over = [x for x in before[i + 1:i + 4] if x not in ("de", "del", "la", "el", "en", "una", "un")][:1] if before[i + 1:i + 2] and before[i + 1] in ("de", "del", "en", "la", "el") else []
                if w in words and over and any(over[0] in _aliases(p) for p in params if p is not param):
                    break
                if w in words and 3.6 - i * 0.5 > points:
                    best, points = param.name, 3.6 - i * 0.5
    return best


def read(text: str, ident: str) -> tuple[dict, list[dict]]:
    """The values a sentence gives to a recipe, and what was supposed: ``(values, notes)``."""
    found = catalog.get(ident)
    said = f" {plain(text)} "
    values, notes = {}, []
    items = numbers(said)
    screw_said = re.search(r"tornillos? (?:de )?(\d(?:[.,]\d)?)(?! ?(?:cm|x|tornill))|(\d(?:[.,]\d)?) ?mm screws?", said) if found.param("screw") is not None else None
    if screw_said:
        items = [i for i in items if not screw_said.start() <= i["at"] < screw_said.end()]
    measures = [p for p in found.params if p.kind in ("mm", "number", "deg", "kg", "count")]
    size = next((q for q in found.ask if len(q.params) > 1), None)

    def put(name, value):
        param = found.param(name)
        if param is None or name in values:
            return False
        if param.kind == "count":
            value = int(round(value))
        if param.kind in ("mm", "count", "number", "deg", "kg") and not param.low <= value <= param.high:
            return False
        values[name] = round(value, 2) if isinstance(value, float) else value
        return True

    left = []
    for item in items:
        if item["kind"] == "metric":
            target = next((p for p in found.params if p.kind == "choice" and p.options and str(p.options[0][1]).startswith("M")), None)
            screw = found.param("screw")
            if target is not None:
                put(target.name, item["value"])
            elif screw is not None:
                near = min((o[0] for o in screw.options), key=lambda s: abs(s - item["value"]))
                put("screw", near)
        elif item["kind"] == "load":
            put("load", item["value"])
        elif item["kind"] == "deg":
            target = next((p.name for p in found.params if p.kind == "deg"), None)
            if target:
                put(target, item["value"])
        else:
            left.append(item)
    groups = {}
    for item in left:
        if item["group"]:
            groups.setdefault(item["group"], []).append(item)
    for members in groups.values():
        counts = [p for p in ("cols", "rows") if found.param(p)]
        small = all(m["unit"] == "mm?" and m["value"] == int(m["value"]) and m["value"] <= 12 for m in members)
        names = counts if small and len(members) == 2 and len(counts) == 2 else list(size.params if size and found.param(size.params[0]).kind == "mm" and size.params[0] in found.order[:1] else found.order)
        free = [n for n in names if n not in values]
        pairs = [(item, found.param(name)) for item, name in zip(members, free)]
        if all(m["unit"] == "mm?" for m in members) and any(p.kind == "mm" and m["value"] < (45 if ident == "photo_frame" else p.low) for m, p in pairs) and all(p.kind == "mm" and p.low <= m["value"] * 10 <= p.high for m, p in pairs):
            for m, _p in pairs:                                          # «una foto de 10 x 15» is in centimetres
                m["value"] *= 10
            notes.append({"es": "Medidas en centímetros", "en": "Sizes in centimetres"})
        for item, name in zip(members, free):
            put(name, item["value"])
        left = [i for i in left if i["group"] != members[0]["group"]]
    rest = []
    for name, way in (("cols", r"\s*(?:[a-z]+ )?a lo ancho|\s*(?:columnas?|columns?)\b"), ("rows", r"\s*(?:[a-z]+ )?a lo largo|\s*(?:filas?|rows?)\b")):
        own = next((i for i in left if not i["unit"] and i["value"] == int(i["value"]) and re.match(way, said[i["end"]:])), None) if found.param(name) else None
        if own and put(name, own["value"]):
            left.remove(own)
    if found.param("cols") and found.param("rows"):                      # «12 pilas», «4 compartimentos»: how many in all
        total = next((i for i in left if not i["unit"] and i["value"] == int(i["value"]) and re.match(r"\s*(?:aaa? |18650 |cr2032 )?(?:huecos|compartimentos|divisiones|casillas|celdas|compartments|cells|pilas|botes|tarros|brocas|fresas|puntas|tubos|rotuladores|lapices|baterias|batteries|jars|bits)\b(?! a lo)", said[i["end"]:])), None)
        if total and not re.search(r"a lo (ancho|largo)|columnas|filas|columns|rows", said):
            wide = 1.0
            if size and all(p in values for p in size.params[:2]) and size.params[0] in ("length", "width"):
                wide = max(0.2, values[size.params[0]] / values[size.params[1]])
            n = int(total["value"])
            pairs = [(a, n // a) for a in range(1, n + 1) if n % a == 0] or [(n, 1)]
            cols, rows = min(pairs, key=lambda q: abs((q[0] / q[1]) / (wide if size and size.params[0] in ("length", "width") else 1.6) - 1) + (0.4 if q[0] < q[1] else 0))
            if put("cols", cols) and put("rows", rows):
                left.remove(total)
    big = next((UNITS[i["unit"]] for i in items if i["unit"] in UNITS and UNITS[i["unit"]] > 1), 1.0)
    for item in left:
        name = _near(said, item, [p for p in measures if p.name not in values])
        placed = name and (put(name, item["value"]) or (not item["unit"] and found.param(name).kind == "mm" and put(name, item["value"] * big)))
        if not placed and item["kind"] != "word":
            rest.append(item)
    for item in rest:
        kinds = ("count", "mm") if item["kind"] == "bare" else ("mm", "number")
        for name in found.order:
            param = found.param(name)
            if name in values or param.kind not in kinds or (param.kind == "count" and item["unit"]):
                continue
            if put(name, item["value"]):
                break
    for param in found.params:
        if param.name in values:
            continue
        if param.name.endswith("_way"):                                  # each end of an adapter: the words next to its own number
            spots = [i for i in items if i["kind"] in ("", "bare")][:2]
            place = 0 if param.name == "first_way" else 1
            if len(spots) == 2:
                before = said[spots[0]["end"] if place else 0:spots[place]["at"]]
                if place:                                                # «35 mm exterior a 32 interior»: what comes before the «a» is of the first
                    before = re.split(r"\b(?:con|y|a|al|to|and|with)\b", before)[-1]
                after = re.split(r"\b(?:con|y|a|al|to|and|with)\b", said[spots[place]["end"]:spots[1]["at"]] if place == 0 else said[spots[1]["end"]:])[0]
                for text_ in (before, after):
                    hits = [(text_.rfind(w), o[0]) for o in param.options for w in ("manguera", "espiga", "hose", "barb", "fuera", "exterior", "outside", "dentro", "interior", "inside") if w in plain(o[3]).split() and w in text_]
                    if hits:
                        values[param.name] = max(hits)[1]
                        break
            continue
        if param.name == "screw":                                        # «con tornillos de 4»: a size, not the word
            if screw_said:
                near = min((o[0] for o in param.options), key=lambda o: abs(o - float((screw_said[1] or screw_said[2]).replace(",", "."))))
                values["screw"] = near
            continue
        if param.kind == "choice":
            best, points = None, 0
            for option in param.options:
                for word in plain(option[3] if len(option) > 3 else "").split():
                    if len(word) > 1 and re.search(rf"\b{re.escape(word)}s?\b", said) and word not in NOISE and len(word) > points:
                        best, points = option[0], len(word)
            if best is not None:
                values[param.name] = best
        elif param.kind == "bool":
            words = [w for w in plain(param.words).split() if len(w) > 2]
            hit = next((w for w in words if re.search(rf"\b{re.escape(w)}", said)), None)
            if hit:
                values[param.name] = not re.search(rf"\b(sin|no|without)\b[a-z ]{{0,12}}\b{re.escape(hit)}", said)
    if ident == "tube_adapter" and "first" in values and "second" not in values and re.search(r"\b(dos|two|union|unir|empalm\w+|juntar|join)\b", said):
        values["second"] = values["first"]
    fix = found.param("fix")
    if fix is not None and re.search(r"\b(sin (hacer )?(taladr|agujere|tornill)|no (quiero|puedo) (taladr|agujere)|without drilling|no drill)", said) and any(o[0] == "adhesive" for o in fix.options):
        values["fix"] = "adhesive"
    if fix is not None and re.search(r"sin que se vean?|no se vean?|sin ver|\bocult|\bescondid|\bhidden", said) and any(o[0] == "hidden" for o in fix.options):
        values["fix"] = "hidden"
    # what everybody knows: the size of a battery, the weight of a coat
    for pattern, es, en, sizes in THINGS:
        if sizes and re.search(rf"\b({pattern})\b", said):
            used = {k: v for k, v in sizes.items() if found.param(k) is not None and k not in values}
            if any(k in values for k in ("diameter", "length") if k in sizes):
                used = {k: v for k, v in used.items() if k not in ("diameter", "length", "width", "height", "deep")}
            if used and all(_fits(found.param(k), v) for k, v in used.items()):
                values.update(used)
                notes.append({"es": es, "en": en})
                break
    if found.param("load") is not None and "load" not in values:
        for pattern, kilos in LOADS:
            hit = re.search(rf"\b({pattern})\b", said)
            if hit and _fits(found.param("load"), kilos):
                values["load"] = kilos
                notes.append({"es": f"{hit[1].capitalize()}: {str(kilos).replace('.', ',')} kg", "en": f"{hit[1].capitalize()}: {kilos} kg"})
                break
    return values, notes


def _fits(param, value):
    return param.kind in ("choice", "bool", "data") or param.low <= value <= param.high


def questions(ident: str, values: dict) -> list[dict]:
    """What is left to ask, three at most: the ones the recipe says that change the part."""
    found, out = catalog.get(ident), []
    try:
        now = catalog.resolve(found, values)
        shown = set(catalog.shown(found, now))
    except ValueError:
        now, shown = {}, {p.name for p in found.params}
    for q in found.ask:
        missing = [p for p in q.params if p not in values and p in shown]
        if missing:
            fields = [found.param(p) for p in q.params if p in shown]
            out.append({"id": q.id, "es": q.es, "en": q.en, "params": list(q.params), "missing": missing,
                        "fields": [{**{k: v for k, v in f.public().items() if k in ("name", "kind", "es", "en", "options")}, "now": now.get(f.name)} for f in fields]})
    return out[:3]


SETUP_WORDS = [("pla", r"\bpla\b"), ("petg", r"\bpetg\b"), ("abs", r"\babs\b"), ("asa", r"\ben asa\b|\basa\b(?= plastic)"), ("tpu", r"\btpu\b|\bflexible\b|\bgoma\b"), ("pa", r"\bnylon\b|\bnailon\b"), ("pc", r"\bpolicarbonato\b|\bpolycarbonate\b")]


def setup_in(text: str) -> dict:
    """The material or the nozzle, when the sentence says them."""
    said, out = plain(text), {}
    for name, pattern in SETUP_WORDS:
        if re.search(pattern, said) and not (name == "tpu" and "junta" in said):
            out["material"] = name
            break
    nozzle = re.search(r"boquilla (?:de )?(0[.,]\d+)|(0[.,]\d+) nozzle", said)
    if nozzle:
        out["nozzle"] = float((nozzle[1] or nozzle[2]).replace(",", "."))
    return out


def understand(text: str) -> dict:
    """``{recipe, values, questions, notes, others, setup}``; ``recipe`` is None when nothing in the library sounds like it."""
    ranked = match(text)
    sure = ranked and ranked[0][1] >= 2.0
    if not sure:
        return {"recipe": None, "values": {}, "questions": [], "notes": [], "others": [r[0] for r in ranked[:4]], "setup": setup_in(text), "by": "words"}
    ident = ranked[0][0]
    values, notes = read(text, ident)
    others = [r[0] for r in ranked[1:5] if r[1] >= max(2.0, 0.35 * ranked[0][1])]
    return {"recipe": ident, "values": values, "questions": questions(ident, values), "notes": notes, "others": others, "setup": setup_in(text), "by": "words"}


# ---------------------------------------------------------------------------------------------------- with a language model
def _card(found) -> dict:
    params = {}
    for p in found.params:
        if p.kind == "data":
            continue
        entry = {"is": p.es}
        if p.kind == "choice":
            entry["one_of"] = {str(o[0]): o[1] for o in p.options}
        elif p.kind == "bool":
            entry["yes_or_no"] = True
        else:
            entry.update(unit={"mm": "mm", "deg": "degrees", "kg": "kg"}.get(p.kind, "number"), range=[p.low, p.high])
        params[p.name] = entry
    return {"id": found.id, "name": found.es, "params": params}


def prompt(text: str) -> list[dict]:
    menu = [{"id": f.id, "name": f.es, "for": ", ".join(_phrases(f.words)[:6])} for f in catalog.load().values() if f.id != "outline"]
    rules = ("You choose a printable part from a library for what a person asks, and read its dimensions in millimetres. Reply with one JSON object and nothing else: "
             '{"recipe": id or null, "values": {param: value}, "why": one short sentence in the language of the person}. '
             "Use only ids of the list. Leave out every dimension the person did not say or that does not follow from an object of known size: they will be asked. null when nothing in the list does the job.")
    return [{"role": "system", "content": rules}, {"role": "user", "content": json.dumps({"asked": text, "library": menu}, ensure_ascii=False)}]


def details_prompt(text: str, ident: str) -> list[dict]:
    rules = ('You read the dimensions of a part from what a person says. Reply with one JSON object and nothing else: {"values": {param: value}}. Millimetres, kilograms and degrees. '
             "Only params of the card, inside their range, and only what the person said or what follows from an object of known size.")
    return [{"role": "system", "content": rules}, {"role": "user", "content": json.dumps({"asked": text, "part": _card(catalog.get(ident))}, ensure_ascii=False)}]


def parse(answer: str) -> dict:
    start, end = answer.find("{"), answer.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("The model did not answer with JSON")
    data = json.loads(answer[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("The model did not answer with an object")
    return data


def keep_valid(ident: str, values: dict) -> dict:
    """The values of a model's answer that the recipe can take."""
    found, out = catalog.get(ident), {}
    for name, value in (values or {}).items():
        param = found.param(name)
        if param is None or value is None or param.kind == "data":
            continue
        try:
            clean = catalog.coerce(param, value)
        except ValueError:
            continue
        if _fits(param, clean):
            out[name] = clean
    return out


def guide(text: str, chat) -> dict:
    """``understand`` with a language model behind: ``chat(messages) -> str``. Used when the words of the sentence are not in the library."""
    first = parse(chat(prompt(text)))
    ident = first.get("recipe")
    if ident not in catalog.load():
        return {"recipe": None, "values": {}, "questions": [], "notes": [], "others": [r[0] for r in match(text)[:4]], "setup": setup_in(text), "by": "model", "why": str(first.get("why") or "")[:300]}
    values, notes = read(text, ident)
    said = keep_valid(ident, first.get("values") if isinstance(first.get("values"), dict) else {})
    if not said:
        try:
            said = keep_valid(ident, parse(chat(details_prompt(text, ident))).get("values") or {})
        except (ValueError, KeyError):
            said = {}
    values = {**said, **values}
    return {"recipe": ident, "values": values, "questions": questions(ident, values), "notes": notes, "others": [], "setup": setup_in(text), "by": "model", "why": str(first.get("why") or "")[:300]}
