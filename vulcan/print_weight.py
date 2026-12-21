"""How much a part weighs once printed: a shell of walls plus the infill, in the filament the person uses.

An estimate from the volume and the surface of the mesh, before any slicer: the walls take ``walls * line_mm`` under the
whole surface and the rest is filled at ``infill``. ``solid_g`` is the same part with no gaps."""

from __future__ import annotations

import json
from typing import Any

#: g/cm3 of the usual filaments and resins.
DENSITY = {"pla": 1.24, "petg": 1.27, "abs": 1.04, "asa": 1.07, "tpu": 1.21, "pa": 1.14, "pc": 1.20, "pla-cf": 1.29, "petg-cf": 1.30, "resin": 1.18}
NAMES = {"pla": "PLA", "petg": "PETG", "abs": "ABS", "asa": "ASA", "tpu": "TPU", "pa": "Nylon", "pc": "PC", "pla-cf": "PLA-CF", "petg-cf": "PETG-CF",
         "resin": "Resin"}
DEFAULTS = {"material": "pla", "infill": 0.15, "walls": 3, "line_mm": 0.42}
LIMITS = {"infill": (0.0, 1.0), "walls": (0, 20), "line_mm": (0.1, 2.0)}
KEY = "print"


def clean(values: dict[str, Any] | None) -> dict[str, Any]:
    """The four settings, with the default for anything missing. Raises ValueError for a value that cannot be used."""
    out = dict(DEFAULTS)
    for key, value in (values or {}).items():
        if key not in DEFAULTS or value is None:
            continue
        if key == "material":
            value = str(value).strip().lower()
            if value not in DENSITY:
                raise ValueError(f"material must be one of {', '.join(DENSITY)}")
        else:
            low, high = LIMITS[key]
            value = float(value)
            if not low <= value <= high:
                raise ValueError(f"{key} must be between {low:g} and {high:g}")
            value = int(value) if key == "walls" else value
        out[key] = value
    return out


def load(db) -> dict[str, Any]:
    with db.lock:
        row = db.conn.execute("SELECT value FROM settings WHERE key = ?", (KEY,)).fetchone()
    try:
        return clean(json.loads(row["value"])) if row else dict(DEFAULTS)
    except (ValueError, TypeError):
        return dict(DEFAULTS)


def save(db, values: dict[str, Any]) -> dict[str, Any]:
    kept = clean({**load(db), **values})
    with db.transaction() as conn:
        conn.execute("INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (KEY, json.dumps(kept)))
    return kept


def grams(volume_mm3: float | None, surface_mm2: float | None, settings: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """``{grams, solid_g, material, infill, walls}`` or None when the volume is not known."""
    if volume_mm3 is None:
        return None
    use = clean(settings)
    volume = abs(float(volume_mm3))
    shell = min(volume, float(surface_mm2 or 0) * use["walls"] * use["line_mm"])
    density = DENSITY[use["material"]] / 1000.0
    return {"grams": round((shell + (volume - shell) * use["infill"]) * density, 2), "solid_g": round(volume * density, 2),
            "material": use["material"], "name": NAMES[use["material"]], "infill": use["infill"], "walls": use["walls"]}


def of_model(model: dict[str, Any], settings: dict[str, Any] | None = None) -> dict[str, Any] | None:
    volume, surface = model.get("volume_cm3"), model.get("surface_cm2")
    return grams(None if volume is None else volume * 1000, None if surface is None else surface * 100, settings)
