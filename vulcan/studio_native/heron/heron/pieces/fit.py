"""How much play a fit needs, for a material and a nozzle, and what the person's own fit tests have said about it."""
from __future__ import annotations

#: Clearance per side in mm for PLA with a 0.4 nozzle.
BASE = {"press": 0.05, "snug": 0.12, "slide": 0.20, "loose": 0.35, "hinge": 0.32}
KINDS = {"press": ("A presión", "Pressed in"), "snug": ("Justo", "Snug"), "slide": ("Entra y sale", "Slides"), "loose": ("Holgado", "Loose"),
         "hinge": ("Gira", "Turns")}
#: Material: what it adds per side, how much it shrinks, strength within a layer and between layers (MPa), stiffness (MPa), softening (C), and
#: how much of the strength is left under a load that never goes away.
MATERIALS = {
    "pla": dict(name="PLA", add=0.00, density=1.24, strong=50.0, layers=30.0, stiff=3000.0, heat=55, creep=0.40, cost=20.0),
    "petg": dict(name="PETG", add=0.05, density=1.27, strong=46.0, layers=30.0, stiff=2000.0, heat=75, creep=0.50, cost=20.0),
    "abs": dict(name="ABS", add=0.05, density=1.04, strong=36.0, layers=20.0, stiff=2000.0, heat=95, creep=0.50, cost=21.0),
    "asa": dict(name="ASA", add=0.05, density=1.07, strong=42.0, layers=24.0, stiff=2000.0, heat=95, creep=0.50, cost=27.0),
    "tpu": dict(name="TPU", add=0.10, density=1.21, strong=30.0, layers=22.0, stiff=60.0, heat=70, creep=0.50, cost=30.0),
    "pa": dict(name="Nylon", add=0.10, density=1.14, strong=48.0, layers=32.0, stiff=1500.0, heat=110, creep=0.45, cost=45.0),
    "pc": dict(name="PC", add=0.08, density=1.20, strong=60.0, layers=36.0, stiff=2200.0, heat=115, creep=0.50, cost=38.0),
    "pla-cf": dict(name="PLA-CF", add=0.03, density=1.29, strong=48.0, layers=24.0, stiff=4500.0, heat=58, creep=0.45, cost=35.0),
    "petg-cf": dict(name="PETG-CF", add=0.05, density=1.30, strong=52.0, layers=26.0, stiff=4000.0, heat=78, creep=0.50, cost=35.0),
}
#: How a printer moves: the plastic it really lays per second (mm3/s, walls and turns included), seconds lost in every layer of every body, minutes
#: before the first line, and the floors and ceilings of its profiles (mm on each face). Adjusted with a dozen parts sliced for one of each kind.
PACE = {"fast": dict(flow=9.4, layer=1.1, start=4.0, flat=0.53, es="Rápida", en="Fast"), "classic": dict(flow=2.65, layer=0.45, start=6.0, flat=1.0, es="Clásica", en="Classic")}
DEFAULTS = {"printer": "", "material": "pla", "nozzle": 0.4, "layer": 0.2, "walls": 3, "infill": 0.15, "bed": [220, 220, 250], "pace": "fast"}
LIMITS = {"nozzle": (0.15, 1.2), "layer": (0.05, 0.8), "walls": (1, 12), "infill": (0.0, 1.0)}


def clean_setup(values: dict | None, base: dict | None = None) -> dict:
    out = {**DEFAULTS, **(base or {})}
    for key, value in (values or {}).items():
        if key not in DEFAULTS or value is None:
            continue
        if key == "material":
            value = str(value).strip().lower().replace("nylon", "pa")
            if value not in MATERIALS:
                raise ValueError(f"material must be one of {', '.join(MATERIALS)}")
        elif key == "pace":
            if value not in PACE:
                raise ValueError(f"pace must be one of {', '.join(PACE)}")
        elif key == "bed":
            value = [float(v) for v in value]
            if len(value) != 3 or not all(40 <= v <= 1200 for v in value):
                raise ValueError("bed is [x, y, z] in mm")
        elif key == "printer":
            value = " ".join(str(value).split())[:60]
        else:
            low, high = LIMITS[key]
            value = float(value)
            if not low <= value <= high:
                raise ValueError(f"{key} must be between {low:g} and {high:g}")
            value = int(value) if key == "walls" else value
        out[key] = value
    return out


def expected(kind: str, material: str, nozzle: float) -> float:
    """The clearance per side before anybody has tested anything."""
    value = BASE[kind] + MATERIALS[material]["add"] * (0.6 if kind == "press" else 1.0)
    value += (nozzle - 0.4) * 0.25
    return round(max(0.0, value), 3)


def clearance(kind: str, setup: dict, results: list[dict]) -> tuple[float, str]:
    """``(mm per side, source)``. ``results`` are the person's fit tests for this printer, material and nozzle, the newest first:
    a test of the same kind of fit decides; tests of other kinds move this one by what they missed."""
    base = expected(kind, setup["material"], setup["nozzle"])
    for row in results:
        if row["kind"] == kind:
            return round(row["clearance"], 3), "tested"
    seen, moved = set(), []
    for row in results:
        if row["kind"] not in seen:
            seen.add(row["kind"])
            moved.append(row["clearance"] - expected(row["kind"], setup["material"], setup["nozzle"]))
    if moved:
        return round(max(0.0, base + sum(moved) / len(moved)), 3), "moved"
    return base, "table"


def ladder(kind: str, centre: float, steps: int = 5) -> list[float]:
    """The clearances a fit test tries, around the one that is expected."""
    step = 0.05 if kind in ("press", "snug") else 0.07 if kind == "slide" else 0.08
    first = max(0.0, centre - step * (steps // 2))
    return [round(first + step * i, 2) for i in range(steps)]
