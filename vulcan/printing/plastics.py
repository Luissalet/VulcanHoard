"""What the bench knows of filaments: names, densities, usual temperatures, and how far apart two colours are."""

from __future__ import annotations

import math
import re
from typing import Any

from ..print_weight import DENSITY

#: nozzle and bed in degrees, how much it warps (0 to 1), how much it strings, how well supports come off, dry before use.
PLASTICS: dict[str, dict[str, Any]] = {
    "PLA": {"density": DENSITY["pla"], "nozzle_c": 215, "bed_c": 60, "warp": 0.15, "strings": 0.35, "eur_kg": 20},
    "PETG": {"density": DENSITY["petg"], "nozzle_c": 240, "bed_c": 75, "warp": 0.35, "strings": 0.7, "eur_kg": 22, "dry": True},
    "ABS": {"density": DENSITY["abs"], "nozzle_c": 250, "bed_c": 100, "warp": 0.9, "strings": 0.4, "eur_kg": 22, "closed": True},
    "ASA": {"density": DENSITY["asa"], "nozzle_c": 255, "bed_c": 100, "warp": 0.8, "strings": 0.4, "eur_kg": 28, "closed": True},
    "TPU": {"density": DENSITY["tpu"], "nozzle_c": 225, "bed_c": 45, "warp": 0.1, "strings": 0.9, "eur_kg": 32, "slow": 0.35, "dry": True},
    "PA": {"density": DENSITY["pa"], "nozzle_c": 265, "bed_c": 90, "warp": 0.9, "strings": 0.7, "eur_kg": 45, "closed": True, "dry": True},
    "PC": {"density": DENSITY["pc"], "nozzle_c": 275, "bed_c": 110, "warp": 0.9, "strings": 0.5, "eur_kg": 40, "closed": True, "dry": True},
    "PLA-CF": {"density": DENSITY["pla-cf"], "nozzle_c": 225, "bed_c": 60, "warp": 0.1, "strings": 0.3, "eur_kg": 32},
    "PETG-CF": {"density": DENSITY["petg-cf"], "nozzle_c": 250, "bed_c": 75, "warp": 0.25, "strings": 0.5, "eur_kg": 34, "dry": True},
    "PVA": {"density": 1.23, "nozzle_c": 210, "bed_c": 55, "warp": 0.2, "strings": 0.6, "eur_kg": 60, "dry": True},
}
_ALIAS = {"PLA+": "PLA", "NYLON": "PA", "PA6": "PA", "PA12": "PA", "PET": "PETG", "PET-G": "PETG", "FLEX": "TPU", "TPE": "TPU"}


def plastic(name: Any, default: str = "PLA") -> str:
    """The family of a filament name: ``PLA Matte`` and ``pla+`` are PLA, ``PETG CF`` is PETG-CF."""
    text = re.sub(r"[\s_]+", "-", str(name or "").strip().upper())
    if not text:
        return default
    if text in PLASTICS:
        return text
    if text in _ALIAS:
        return _ALIAS[text]
    for known in sorted(PLASTICS, key=len, reverse=True):
        if text.startswith(known):
            return known
    for alias, known in _ALIAS.items():
        if text.startswith(alias):
            return known
    raise ValueError(f"Unknown material '{name}'. Use one of: {', '.join(PLASTICS)}.")


def about(material: str) -> dict[str, Any]:
    return PLASTICS.get(material) or PLASTICS["PLA"]


# ---------------------------------------------------------------- colours
NAMES = {
    "#111111": ("negro", "black"), "#ffffff": ("blanco", "white"), "#8c8c8c": ("gris", "grey"), "#c8c8c8": ("gris claro", "light grey"), "#4a4a4a": ("gris oscuro", "dark grey"),
    "#c62828": ("rojo", "red"), "#7f1d1d": ("granate", "maroon"), "#e8710a": ("naranja", "orange"), "#f2c200": ("amarillo", "yellow"), "#2e7d32": ("verde", "green"),
    "#8bc34a": ("verde claro", "light green"), "#1565c0": ("azul", "blue"), "#0d2a5c": ("azul marino", "navy"), "#64b5f6": ("azul claro", "light blue"), "#6a1b9a": ("morado", "purple"),
    "#ec6a9c": ("rosa", "pink"), "#6d4c41": ("marrón", "brown"), "#d8c3a5": ("beis", "beige"), "#b8860b": ("dorado", "gold"), "#b0b4b8": ("plata", "silver"), "#00897b": ("turquesa", "teal"),
}
_BY_NAME = {word: value for value, words in NAMES.items() for word in words}


def colour(value: Any) -> str | None:
    """``#rrggbb`` in lower case from a hex value or a common name; None when there is none (any colour will do)."""
    text = str(value or "").strip().lower()
    if not text or text in ("any", "cualquiera", "*"):
        return None
    if text in _BY_NAME:
        return _BY_NAME[text]
    found = re.fullmatch(r"#?([0-9a-f]{6})(?:[0-9a-f]{2})?", text)
    if found:
        return "#" + found[1]
    short = re.fullmatch(r"#([0-9a-f]{3})", text)
    if short:
        return "#" + "".join(c * 2 for c in short[1])
    raise ValueError(f"'{value}' is not a colour: use #rrggbb or a common name.")


def _oklab(value: str) -> tuple[float, float, float]:
    rgb = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
    long, mid, short = (math.cbrt(x) for x in (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
                                              0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b))
    return (0.2104542553 * long + 0.7936177850 * mid - 0.0040720468 * short, 1.9779984951 * long - 2.4285922050 * mid + 0.4505937099 * short,
            0.0259040371 * long + 0.7827717662 * mid - 0.8086757660 * short)


def apart(a: str | None, b: str | None) -> float:
    """Distance between two colours: under 0.06 they pass for the same filament, over 0.2 nobody would confuse them."""
    if not a or not b:
        return 0.0
    if a == b:
        return 0.0
    return math.dist(_oklab(a), _oklab(b))


SAME = 0.07


def name_of(value: str | None) -> tuple[str, str]:
    if not value:
        return ("cualquier color", "any colour")
    return NAMES[min(NAMES, key=lambda known: apart(known, value))]


def flush_mm3(before: str | None, after: str | None) -> float:
    """What a single-nozzle printer pours away to go from one colour to the next: little from light to dark, a lot from dark
    to light. The range is that of the slicers' own table (about 100 to 700 mm3)."""
    if not before or not after:
        return 280.0
    first, second = _oklab(before), _oklab(after)
    lighter = max(0.0, second[0] - first[0])
    hue = math.dist(first[1:], second[1:])
    return round(min(700.0, 120 + 620 * lighter + 420 * hue), 1)
