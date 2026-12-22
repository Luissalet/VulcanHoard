"""What a print costs: filament, electricity, the wear of the machine, the minutes of a person and the prints that fail."""

from __future__ import annotations

from typing import Any

from .plastics import about

MONEY = {"currency": "EUR", "kwh": 0.16, "labour_h": 0.0, "minutes_bed": 8.0, "minutes_piece": 1.0}


def clean(values: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(MONEY)
    for key, value in (values or {}).items():
        if key == "currency":
            out[key] = str(value).strip().upper()[:3] or "EUR"
        elif key in out and value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0 or value > 10000:
                raise ValueError(f"{key} is an amount, 0 or more.")
            out[key] = float(value)
    return out


def machine_hour(printer: dict[str, Any]) -> float:
    """The price of the printer spread over the hours it will last, plus its nozzles, plates and belts."""
    return float(printer.get("price") or 0) / max(1.0, float(printer.get("life_h") or 4000)) + float(printer.get("upkeep_h") or 0.03)


def of(figures: dict[str, Any], printer: dict[str, Any], money: dict[str, Any], *, pieces: int = 1, prices: dict[tuple[str, str | None], float] | None = None, failure: float = 0.0) -> dict[str, Any]:
    """The cost of a bed or of a piece alone. ``prices``: euros per kilo by (material, colour); ``failure``: the odds of repeating it."""
    hours = figures["seconds"] / 3600
    material = support = purge = 0.0
    for row in figures["filaments"]:
        kilo = (prices or {}).get((row["material"], row["colour"])) or (prices or {}).get((row["material"], None)) or about(row["material"])["eur_kg"]
        material += row["grams"] * kilo / 1000
        support += row.get("support_g", 0) * kilo / 1000
        purge += row.get("purge_g", 0) * kilo / 1000
    electricity = hours * float(printer.get("watts") or 120) / 1000 * money["kwh"]
    machine = hours * machine_hour(printer)
    labour = (money["minutes_bed"] + money["minutes_piece"] * pieces) / 60 * money["labour_h"]
    once = material + electricity + machine + labour
    odds = min(0.6, max(0.0, failure))
    failures = once * odds / (1 - odds)
    total = once + failures
    say = lambda v: round(v, 3)  # noqa: E731
    return {"total": round(total, 2), "each": round(total / max(1, pieces), 2), "material": say(material), "supports": say(support), "purge": say(purge), "electricity": say(electricity), "machine": say(machine),
            "labour": say(labour), "failures": say(failures), "currency": money["currency"]}


def shares(pieces: list[dict[str, float]]) -> list[float]:
    """The part of a bed each piece pays: half by the time it would take alone, half by its plastic."""
    seconds, grams = sum(p["seconds"] for p in pieces) or 1.0, sum(p["grams"] for p in pieces) or 1.0
    return [0.5 * p["seconds"] / seconds + 0.5 * p["grams"] / grams for p in pieces]
