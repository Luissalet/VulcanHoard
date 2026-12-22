"""What was learnt from each print: which pieces fail, of what, and what put it right. Only counting, no model.

Two prints are alike when the pieces have a similar height, footprint, support and thickness, and count more with the same
plastic and the same printer. A fault followed by a good print of the same piece with other settings leaves a lesson: that
change worked there. The next piece like it is offered the change that has worked most, and without any, the usual first
step for that fault."""

from __future__ import annotations

import json
import math
from typing import Any

FAULTS = {
    "loose": ("Se despegó", "Came loose"), "warped": ("Esquinas levantadas", "Lifted corners"), "strings": ("Hilos", "Strings"), "shifted": ("Capa corrida", "Shifted layer"),
    "support_stuck": ("Soporte pegado", "Support stuck"), "sagging": ("Se descolgó", "Sagged"), "weak": ("Se rompe por las capas", "Splits along the layers"),
    "under": ("Le falta plástico", "Under-extruded"), "clogged": ("Atasco", "Clog"), "tight": ("No encaja, justa", "Too tight"), "marks": ("Marcas en la pared", "Marks on the wall"),
    "colour": ("Color equivocado o mezclado", "Wrong or mixed colour"), "ran_out": ("Se acabó el filamento", "Ran out of filament"), "power": ("Se fue la luz", "Power cut"), "other": ("Otra cosa", "Something else"),
}
#: The first things to try for each fault, in order: a change relative to what was used.
FIRST_STEPS: dict[str, list[dict[str, Any]]] = {
    "loose": [{"brim_mm": 6}, {"bed_c": "+5"}, {"first_layer_speed_pct": 60}, {"raft_layers": 2}],
    "warped": [{"brim_mm": 8}, {"bed_c": "+10", "fan_pct": 30}, {"infill_pct": "-5"}],
    "strings": [{"nozzle_c": "-10"}, {"retract_mm": "+0.4"}, {"dry": True}],
    "shifted": [{"speed_pct": 70}, {"brim_mm": 5}],
    "support_stuck": [{"support_gap_mm": 0.24}, {"support_type": "tree"}, {"support_gap_mm": 0.3}],
    "sagging": [{"supports": True}, {"fan_pct": 100, "nozzle_c": "-5"}, {"speed_pct": 70}],
    "weak": [{"nozzle_c": "+10"}, {"walls": "+2"}, {"fan_pct": 40}],
    "under": [{"nozzle_c": "+10", "speed_pct": 80}, {"dry": True}],
    "clogged": [{"nozzle_c": "+5"}, {"retract_mm": "-0.3"}],
    "marks": [{"speed_pct": 80}, {"walls": "+1"}],
    "tight": [], "colour": [], "ran_out": [], "power": [], "other": [],
}
SETTINGS = ("layer_mm", "walls", "infill_pct", "top_layers", "bottom_layers", "supports", "support_type", "support_gap_mm", "support_angle", "brim_mm", "raft_layers", "nozzle_c", "bed_c", "speed_pct",
            "first_layer_speed_pct", "fan_pct", "retract_mm", "dry")
LIMITS = {"nozzle_c": (180, 320), "bed_c": (0, 120), "infill_pct": (0, 100), "walls": (1, 12), "retract_mm": (0, 8), "speed_pct": (20, 150), "fan_pct": (0, 100)}
#: What a printer does when a setting is not named, to speak of a change with its number.
SILENT = {"brim_mm": 0, "raft_layers": 0, "speed_pct": 100, "first_layer_speed_pct": 100, "support_gap_mm": 0.2, "retract_mm": 0.8, "supports": False, "support_type": "normal", "dry": False}
#: Faults of the moment and not of the piece: they never raise the odds of the next one.
CHANCE = {"power", "ran_out", "other", "colour"}


def features(facts: dict[str, Any]) -> dict[str, float]:
    size, foot = facts["size"], max(facts["footprint"], 1.0)
    return {"height": math.log(max(size[2], 0.2)), "foot": math.log(foot), "slender": min(facts["slender"], 6.0), "base": min(1.0, facts["contact"] / foot),
            "air": min(1.5, facts["overhang"] / foot), "thick": math.log(max(facts["thickness"], 0.2)), "corners": min(1.0, foot / max(size[0] * size[1], 1.0))}


_SCALE = {"height": 0.9, "foot": 1.1, "slender": 1.0, "base": 0.3, "air": 0.3, "thick": 0.6, "corners": 0.35}


def likeness(a: dict[str, float], b: dict[str, float]) -> float:
    """1 for the same piece, about 0.3 for one of the kind, near 0 for another thing altogether."""
    return math.exp(-0.5 * sum(((a[k] - b[k]) / s) ** 2 for k, s in _SCALE.items() if k in a and k in b))


def weight(row: dict[str, Any], sha: str, traits: dict[str, float], material: str, printer: str) -> float:
    if row["sha256"] == sha:
        near = 1.0
    else:
        near = 0.8 * likeness(row["features"], traits)
    return near * (1.0 if row["material"] == material else 0.25) * (1.0 if row["printer_id"] == printer or not printer else 0.6)


def difference(before: dict[str, Any], after: dict[str, Any]) -> dict[str, tuple[Any, Any]]:
    out = {}
    for key in SETTINGS:
        a, b = before.get(key, SILENT.get(key)), after.get(key, SILENT.get(key))
        if a != b and b is not None:
            out[key] = (a, b)
    return out


def apply_step(step: dict[str, Any], used: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for key, value in step.items():
        if isinstance(value, str) and value[:1] in "+-":
            base = used.get(key, SILENT.get(key))
            if base is None:
                continue
            value = round(float(base) + float(value), 3)
            low, high = LIMITS.get(key, (None, None))
            value = value if low is None else min(high, max(low, value))
            value = int(value) if float(value).is_integer() else value
        if used.get(key, SILENT.get(key)) != value:
            out[key] = value
    return out


_last: list[Any] = [None, []]


def pairs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every fault that a later print of the same piece put right by changing something, and the tries that did not."""
    if _last[0] is rows:                                    # the whole queue is looked at with the same results
        return _last[1]
    out, by_piece = [], {}
    for row in sorted(rows, key=lambda r: r["at"]):
        by_piece.setdefault((row["sha256"], row["material"]), []).append(row)
    for tries in by_piece.values():
        for n, bad in enumerate(tries):
            for fault in bad["faults"]:
                if fault in CHANCE:
                    continue
                for later in tries[n + 1:]:
                    change = difference(bad["settings"], later["settings"])
                    if not change:
                        continue
                    if fault in later["faults"] or later["result"] == "ok":
                        out.append({"fault": fault, "change": {k: v[1] for k, v in change.items()}, "worked": fault not in later["faults"], "row": later, "at": later["at"]})
                        break
    _last[:] = [rows, out]
    return out


def advise(rows: list[dict[str, Any]], *, sha: str, traits: dict[str, float], material: str, printer: str, settings: dict[str, Any], base: dict[str, Any] | None = None) -> dict[str, Any]:
    """The odds of failing and what to change. ``base`` are the numbers of the printer and the plastic (temperatures).

    ``{risk, seen, faults: [{fault, odds, times}], advice: [{change, fault, source: worked|usual, times, of, pieces, last}]}``"""
    used = {**(base or {}), **settings}
    weights = [(weight(r, sha, traits, material, printer), r) for r in rows]
    weights = [(w, r) for w, r in weights if w > 0.12]
    total = sum(w for w, _ in weights)
    odds: dict[str, float] = {}
    times: dict[str, int] = {}
    for w, r in weights:
        for fault in r["faults"]:
            if fault not in CHANCE:
                same = not difference(r["settings"], settings) if r["sha256"] == sha else True
                odds[fault] = odds.get(fault, 0.0) + w * (1.0 if same else 0.35)      # it failed with other settings: it says less of these
                times[fault] = times.get(fault, 0) + 1
    good = sum(w for w, r in weights if r["result"] == "ok")
    risk = sum(odds.values()) / (sum(odds.values()) + good + 1.5) if odds else 0.0
    known, advice = pairs(rows), []
    for fault in sorted(odds, key=odds.get, reverse=True):
        share = odds[fault] / (total + 1.0)
        if share < 0.15:
            continue
        tried: dict[str, dict[str, Any]] = {}
        for p in known:
            if p["fault"] != fault:
                continue
            w = weight(p["row"], sha, traits, material, printer)
            if w < 0.12:
                continue
            row = tried.setdefault(json.dumps(p["change"], sort_keys=True), {"change": p["change"], "good": 0.0, "bad": 0.0, "times": 0, "of": 0, "last": p})
            row["good" if p["worked"] else "bad"] += w
            row["of"] += 1
            row["times"] += p["worked"]
            row["last"] = max(row["last"], p, key=lambda x: x["at"])
        worked = [r for r in tried.values() if r["good"] > r["bad"] and any(used.get(k, SILENT.get(k)) != v for k, v in r["change"].items())]
        if worked:
            top = max(worked, key=lambda r: (r["good"] - r["bad"]) / (r["good"] + r["bad"] + 0.5) + 0.05 * r["good"])
            last = top["last"]["row"]
            advice.append({"fault": fault, "change": {k: v for k, v in top["change"].items() if used.get(k, SILENT.get(k)) != v}, "source": "worked", "times": top["times"], "of": top["of"],
                           "piece": last["title"], "same_piece": last["sha256"] == sha, "at": top["last"]["at"]})
            continue
        if any(p["fault"] == fault and p["worked"] and p["row"]["sha256"] == sha and not difference(settings, p["row"]["settings"]) for p in known):
            continue                                        # it already goes with what put it right
        failed = [r["change"] for r in tried.values() if r["bad"] >= r["good"]]
        for step in FIRST_STEPS.get(fault) or []:
            change = apply_step(step, used)
            if change and not any(all(f.get(k) == v for k, v in change.items()) for f in failed):
                advice.append({"fault": fault, "change": change, "source": "usual", "times": 0, "of": 0})
                break
    merged: dict[str, Any] = {}
    kept = []
    for row in advice:                                      # two faults may ask for opposite things: the likelier one wins
        change = {k: v for k, v in row["change"].items() if k not in merged}
        if change:
            merged.update(change)
            kept.append({**row, "change": change})
    return {"risk": round(risk, 3), "seen": len(weights), "faults": [{"fault": f, "odds": round(odds[f] / (total + 1.0), 3), "times": times[f]} for f in sorted(odds, key=odds.get, reverse=True)], "advice": kept[:3]}


UNITS = {"brim_mm": ("borde de {} mm", "{} mm brim"), "nozzle_c": ("boquilla a {} °C", "nozzle at {} °C"), "bed_c": ("cama a {} °C", "bed at {} °C"), "speed_pct": ("velocidad al {} %", "speed at {} %"),
         "first_layer_speed_pct": ("primera capa al {} %", "first layer at {} %"), "fan_pct": ("ventilador al {} %", "fan at {} %"), "retract_mm": ("retracción de {} mm", "{} mm retraction"),
         "support_gap_mm": ("soportes a {} mm de la pieza", "supports {} mm away"), "raft_layers": ("balsa de {} capas", "{}-layer raft"), "walls": ("{} paredes", "{} walls"),
         "infill_pct": ("relleno del {} %", "{} % infill"), "layer_mm": ("capa de {} mm", "{} mm layers"), "top_layers": ("{} capas arriba", "{} top layers"), "bottom_layers": ("{} capas abajo", "{} bottom layers"),
         "support_angle": ("soportes desde {}°", "supports from {}°")}


def words(change: dict[str, Any]) -> dict[str, str]:
    """A change as a person says it, in both languages."""
    es, en = [], []
    for key, value in change.items():
        if key == "supports":
            es.append("con soportes" if value else "sin soportes")
            en.append("with supports" if value else "no supports")
        elif key == "support_type":
            es.append("soportes de árbol" if value == "tree" else "soportes normales")
            en.append("tree supports" if value == "tree" else "normal supports")
        elif key == "dry":
            if value:
                es.append("secar antes el filamento")
                en.append("dry the filament first")
        elif key in UNITS:
            if value == 0 and key in ("brim_mm", "raft_layers"):
                es.append("sin borde" if key == "brim_mm" else "sin balsa")
                en.append("no brim" if key == "brim_mm" else "no raft")
                continue
            text = f"{value:g}" if isinstance(value, (int, float)) else str(value)
            es.append(UNITS[key][0].format(text.replace(".", ",")))
            en.append(UNITS[key][1].format(text))
    return {"es": ", ".join(es), "en": ", ".join(en)}
