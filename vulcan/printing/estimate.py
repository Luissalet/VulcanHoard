"""How long a bed takes and what it spends, before slicing it.

A model of the printer with few numbers: how fast it lays plastic, what each layer costs, what a change of colour costs.
Every bed sliced or printed corrects those numbers for that printer and plastic (:mod:`calibrate` keeps the ratios)."""

from __future__ import annotations

import math
from typing import Any

from .plastics import about, flush_mm3

LINE = 0.42
SKIN_MM = 0.8                    # solid layers over and under
DEFAULTS = {"layer_mm": 0.2, "walls": 2, "infill_pct": 15}
#: how fast the nozzle goes on average (mm/s), what each layer and each piece of a layer add, and heating and levelling (s).
#: Fitted on forty everyday pieces sliced for four printers: one in ten is more than 15 % off, and slicing corrects it.
SPEEDS = {"slow": {"mm_s": 42.0, "layer_s": 2.6, "piece_layer_s": 0.9, "start_s": 420}, "normal": {"mm_s": 71.0, "layer_s": 1.6, "piece_layer_s": 0.6, "start_s": 400},
          "fast": {"mm_s": 139.0, "layer_s": 3.4, "piece_layer_s": 0.5, "start_s": 440}}
FLUSH_FLOW = 14.0                # mm3/s while pouring a colour away
LEAST_PURGE = 95.0               # mm3 of tower at each change, whatever the colours


def settings_of(item: dict[str, Any], printer: dict[str, Any] | None = None) -> dict[str, Any]:
    """The settings of a piece over those of the printer's own profile."""
    return {**DEFAULTS, **((printer or {}).get("defaults") or {}), **{k: v for k, v in (item.get("settings") or {}).items() if v is not None}}


def supported(item: dict[str, Any]) -> bool:
    from .shape import needs_support

    wanted = settings_of(item).get("supports")
    return bool(wanted) if wanted is not None else bool(item.get("shape")) and needs_support(item["shape"])


def piece(item: dict[str, Any], printer: dict[str, Any] | None = None) -> dict[str, float]:
    """Cubic millimetres of plastic in one copy: the model with its walls and infill, and its supports."""
    facts, use = item["shape"], settings_of(item, printer)
    volume, surface = facts["volume"], facts["surface"]
    flat = min(surface * 0.5, 2 * facts["footprint"])
    shell = min(volume, max(0.0, surface - flat) * use["walls"] * LINE * 0.96 + flat * SKIN_MM)
    model = shell + (volume - shell) * use["infill_pct"] / 100
    support = facts["support_space"] * 0.16 * 0.8 if supported(item) else 0.0
    brim = 4 * math.sqrt(facts["footprint"]) * float(use.get("brim_mm") or (5 if use.get("brim") else 0)) * use["layer_mm"]
    return {"model": model, "support": support, "brim": brim, "height": facts["size"][2]}


def speed(printer: dict[str, Any], material: str) -> dict[str, float]:
    out = dict(SPEEDS.get(printer.get("speed") or "normal", SPEEDS["normal"]))
    out.update({k: v for k, v in (printer.get("speeds") or {}).items() if k in out and v})
    slow = about(material).get("slow")
    if slow:
        out["mm_s"] *= slow
    return out


def changes(bands: list[dict[str, Any]], layer: float) -> list[dict[str, Any]]:
    """The colour changes of a bed as stretches of height with the colours that show there. Each layer uses each of its
    colours once and starts with the one the last ended with."""
    edges = sorted({0.0, *(b["z0"] for b in bands), *(b["z1"] for b in bands)})
    out, last = [], None
    for low, high in zip(edges, edges[1:]):
        if high - low < layer / 2:
            continue
        here = sorted({b["key"] for b in bands if b["z0"] < high - 1e-6 and b["z1"] > low + 1e-6})
        if not here:
            continue
        layers = max(1, round((high - low) / layer))
        count = (len(here) - 1) * layers + (1 if last is not None and last not in here else 0)
        if count:
            out.append({"z0": low, "z1": high, "colours": here, "changes": count})
        last = here[-1] if len(here) == 1 else last if last in here else here[0]
    return out


def bed(printer: dict[str, Any], material: str, layer: float, pieces: list[dict[str, Any]], ratio: dict[str, float] | None = None) -> dict[str, Any]:
    """The estimate of a bed. ``pieces``: ``{item, bands: [{colour, share, z0, z1}]}``, one per copy on it."""
    pace, density = speed(printer, material), about(material)["density"] / 1000
    colours: dict[str, dict[str, float]] = {}
    keyed, plastic, top, support_total = [], 0.0, 0.0, 0.0
    for p in pieces:
        amount = p.get("amount") or piece(p["item"], printer)
        top = max(top, amount["height"])
        plastic += amount["model"] + amount["support"] + amount["brim"]
        support_total += amount["support"]
        for n, band in enumerate(p["bands"]):
            key = band["colour"] or ""
            row = colours.setdefault(key, {"model": 0.0, "support": 0.0, "purge": 0.0})
            row["model"] += (amount["model"] + (amount["brim"] if n == 0 else 0)) * band["share"]
            if n == 0:
                row["support"] += amount["support"]
            keyed.append({"key": key, "z0": band["z0"], "z1": band["z1"]})
    if len([c for c in colours if c]) >= 1 and "" in colours and len(colours) > 1:       # any colour will do: the one already on the bed does
        chosen = max((c for c in colours if c), key=lambda c: colours[c]["model"])
        for field, value in colours.pop("").items():
            colours[chosen][field] += value
        keyed = [{**k, "key": k["key"] or chosen} for k in keyed]
    stretches, count, purge = changes(keyed, layer), 0, 0.0
    factor = float(printer.get("purge_factor") if printer.get("purge_factor") is not None else 1.0)
    for s in stretches:
        names = s["colours"]
        for name in names:                                         # what is poured to reach a colour is of that colour
            before = [other for other in (names if len(names) > 1 else colours) if other != name] or [name]
            each = max(sum(flush_mm3(other or None, name or None) for other in before) / len(before) * factor, LEAST_PURGE if factor > 0 else 0.0)
            colours[name]["purge"] += each * s["changes"] / len(names)
            purge += each * s["changes"] / len(names)
        count += s["changes"]
    layers = max(1, round(top / layer)) if top else 0
    ratio = ratio or {}
    more = sum(p["item"]["shape"]["size"][2] / layer for p in pieces) - top / layer
    speed_pct = float((pieces[0]["item"].get("settings") or {}).get("speed_pct") or 100) / 100 if pieces else 1.0
    seconds = (pace["start_s"] + (plastic / (LINE * layer * pace["mm_s"] * speed_pct) + layers * pace["layer_s"] + max(0.0, more) * pace["piece_layer_s"]) * float(ratio.get("time") or 1.0)
               + count * float(printer.get("change_s") or 75) + purge / FLUSH_FLOW)
    weigh = density * float(ratio.get("grams") or 1.0)
    rows = [{"colour": c or None, "material": material, "grams": round((v["model"] + v["support"] + v["purge"]) * weigh, 2), "support_g": round(v["support"] * weigh, 2),
             "purge_g": round(v["purge"] * weigh, 2)} for c, v in colours.items()]
    return {"source": "model", "seconds": int(round(seconds)), "layers": layers, "height": round(top, 2), "changes": count, "filaments": rows,
            "grams": round(sum(r["grams"] for r in rows), 2), "support_g": round(sum(r["support_g"] for r in rows), 2), "purge_g": round(sum(r["purge_g"] for r in rows), 2)}
