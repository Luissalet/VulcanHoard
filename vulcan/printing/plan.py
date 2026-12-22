"""Share the queue out between the printers: what goes together on each bed, in which order, and when each one starts.

A bed holds pieces of one plastic and one layer height. Pieces that share colours go together, because every extra colour on
a layer is plastic poured away; pieces of like height too. A bed starts and is taken off when there is somebody at home, so
what ends at four in the morning wastes the rest of the night and the long beds go there.

The beds are built one at a time for the printer that is free first, choosing among several fillings the one that makes the
most of the time it takes. The whole plan is then built again with other preferences and the best one stays."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field
from typing import Any

from . import estimate, packing
from .plastics import SAME, apart
from .presence import Presence
from .shape import colour_bands

HANDLING = 600.0                 # seconds to take a bed off and leave the next one running
WEEKS = 21 * 86400.0
WIDE = ("nozzle_c", "bed_c", "speed_pct", "fan_pct", "retract_mm", "first_layer_speed_pct")       # settings the whole bed shares
ROUNDS = 14
SUPPORT_REACH = 3.0              # how far the foot of the supports comes out of the shadow of the piece


@dataclass
class Unit:
    """One copy of a piece still to be printed."""

    item: dict[str, Any]
    copy: int
    key: tuple
    bands: list[dict[str, Any]]
    amount: dict[str, float]     # with the usual settings; each printer has its own (:meth:`Planner.amount`)
    outline: packing.Outline
    seconds: float = 0.0
    grams: float = 0.0
    missing: bool = False

    @property
    def colours(self) -> frozenset:
        return frozenset(b["colour"] for b in self.bands if b["colour"])

    @property
    def height(self) -> float:
        return self.amount["height"]


@dataclass
class BedPlan:
    printer: dict[str, Any]
    units: list[Unit]
    spots: list[tuple[float, float, float]]
    start: float
    end: float
    clear: float                 # when somebody takes it off
    figures: dict[str, Any]
    score: float = 0.0
    fixed: str | None = None     # id of the bed it was, for those the person arranged


@dataclass
class Likes:
    """The preferences of one attempt. Each new attempt tries slightly different ones."""

    purge: float = 0.35          # grams poured away accepted per gram of the piece added
    height: float = 0.45         # the lowest piece must reach this share of the tallest
    urgency: float = 5.0
    purge_cost: float = 90.0     # seconds each gram poured away is worth
    noise: float = 0.0


@dataclass
class Plan:
    beds: list[BedPlan]
    left: list[dict[str, Any]]
    cost: float = field(default=0.0)


def bed_key(item: dict[str, Any]) -> tuple:
    use = estimate.settings_of(item)
    return (item["material"], round(float(use["layer_mm"]), 3), *(use.get(k) for k in WIDE))


def outline_of(item: dict[str, Any]) -> packing.Outline:
    facts, use = item["shape"], estimate.settings_of(item)
    turns = (float(item["turn"]),) if item.get("turn") is not None else packing.TURNS
    size = facts["size"]
    if len(turns) > 1 and facts["footprint"] > 0.985 * size[0] * size[1]:           # a plain rectangle: the rest of the turns say the same
        turns = (0, 90, 45, 135)
    reach = float(use.get("brim_mm") or (5 if use.get("brim") else 0)) + (SUPPORT_REACH if estimate.supported(item) else 0.0)
    return packing.Outline(facts["mask"], facts["pixel"], reach, tuple(turns))


def units_of(items: list[dict[str, Any]], stock: list[dict[str, Any]] | None = None) -> list[Unit]:
    out = []
    for item in items:
        bands, amount, outline = colour_bands(item["shape"], item.get("colours")), estimate.piece(item), outline_of(item)
        missing = bool(stock) and any(not any(s["material"] == item["material"] and (not b["colour"] or apart(s["colour"], b["colour"]) < 2 * SAME) for s in stock) for b in bands)
        for n in range(item["pending"]):
            out.append(Unit(item, n, bed_key(item), bands, amount, outline, missing=missing))
    return out


def tower(printer: dict[str, Any]) -> tuple[float, float, float, float] | None:
    """Where the printer pours the changes of colour: the back right corner."""
    if (printer.get("purge_factor") or 1) <= 0 or (printer.get("slots") or 1) < 2:
        return None
    side = float(printer.get("tower_mm") or 38)
    return (printer["bed"][0] - side - 8, printer["bed"][1] - side - 8, side, side)


def empty_bed(printer: dict[str, Any], coloured: bool, grid: float = packing.GRID) -> packing.Bed:
    blocked = [tuple(b) for b in printer.get("blocked") or []]
    if coloured and tower(printer):
        blocked.append(tower(printer))
    return packing.Bed(printer["bed"][0], printer["bed"][1], float(printer.get("gap") or packing.GAP), float(printer.get("edge") or packing.EDGE), bool(printer.get("round")), tuple(blocked), grid)


def why_not(unit: Unit, printer: dict[str, Any]) -> str | None:
    """Why a piece cannot go on a printer, or None."""
    if printer.get("materials") and unit.item["material"] not in printer["materials"]:
        return "material"
    if len(unit.colours) > (printer.get("slots") or 1):
        return "colours"
    wide, deep, tall = printer["bed"]
    if unit.height > tall:
        return "height"
    if unit.item.get("nozzle_mm") and abs(unit.item["nozzle_mm"] - (printer.get("nozzle_mm") or 0.4)) > 1e-6:
        return "nozzle"
    if unit.item.get("printers") and printer["id"] not in unit.item["printers"]:
        return "chosen"
    if empty_bed(printer, len(unit.colours) > 1).place(unit.outline) is None:
        return "size"
    return None


class Planner:
    def __init__(self, units: list[Unit], printers: list[dict[str, Any]], presence: Presence, now: float, ratios=None, fixed: list[dict[str, Any]] | None = None):
        self.units, self.presence, self.now = units, presence, now
        self.printers = [p for p in printers if p.get("enabled", True)]
        self.ratios = ratios or (lambda printer, material: None)
        self.fixed = fixed or []
        self.fits: dict[tuple[str, int], str | None] = {}
        self.cache: dict[tuple, Any] = {}

    # ------------------------------------------------ figures
    def figures(self, printer: dict[str, Any], units: list[Unit]) -> dict[str, Any]:
        material, layer = units[0].key[0], units[0].key[1]
        return estimate.bed(printer, material, layer, [{"item": u.item, "bands": u.bands, "amount": self.amount(printer, u)} for u in units], self.ratios(printer, material))

    def amount(self, printer: dict[str, Any], unit: Unit) -> dict[str, float]:
        key = (printer["id"], unit.item["id"], "amount", 0)
        if key not in self.cache:
            self.cache[key] = estimate.piece(unit.item, printer)
        return self.cache[key]

    def allowed(self, unit: Unit, printer: dict[str, Any]) -> bool:
        key = (unit.item["id"], printer["id"])
        if key not in self.fits:
            self.fits[key] = why_not(unit, printer)
        return self.fits[key] is None

    def window(self, printer: dict[str, Any], start: float) -> float:
        """When this printer has to be quiet, if it has hours of silence."""
        quiet = printer.get("quiet")
        if not quiet:
            return math.inf
        spans = Presence({"week": {d: quiet for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}}, start=start, days=4).spans
        return next((a for a, b in spans if b > start), math.inf)

    # ------------------------------------------------ one bed
    def urgency(self, unit: Unit, at: float, likes: Likes) -> float:
        weight = 1.0 + 0.8 * (unit.item.get("priority") or 0)
        due = unit.item.get("due")
        if due:
            weight += likes.urgency * (1.4 if due < at else math.exp(-(due - at) / 129600))
        if unit.missing:
            weight *= 0.25
        return max(0.05, weight)

    def fill(self, printer: dict[str, Any], seed: Unit, pool: list[Unit], start: float, limit: float, likes: Likes, coloured: bool, rng: random.Random) -> BedPlan | None:
        """A bed that begins with ``seed`` and takes what goes well with it, ending before ``limit``."""
        slots = printer.get("slots") or 1
        bed = empty_bed(printer, coloured)
        spot = bed.place(seed.outline)
        if spot is None:
            return None
        chosen, spots, colours = [seed], [spot], set(seed.colours)
        figures = self.figures(printer, chosen)
        if start + figures["seconds"] > limit:
            return None
        weight = {id(u): self.urgency(u, start, likes) for u in pool}

        def affinity(u: Unit) -> float:
            near = min(u.height, seed.height) / max(u.height, seed.height, 1e-6)
            new = len(u.colours - colours) if colours or not u.colours else 0
            same = 0.6 if u.item["id"] == seed.item["id"] else 0.0
            return weight[id(u)] * (0.5 + near) * (1.0 + same) / (1 + 1.5 * new) * (1 + likes.noise * rng.random())

        failed: set[str] = set()
        misses = 0
        for u in sorted((u for u in pool if u is not seed), key=affinity, reverse=True):
            if u.item["id"] in failed:
                continue
            union = colours | u.colours
            if len(union) > (slots if coloured else 1):
                continue
            if min(u.height, *(c.height for c in chosen)) < likes.height * max(u.height, *(c.height for c in chosen)) and weight[id(u)] < 3:
                failed.add(u.item["id"])
                continue
            trial = self.figures(printer, [*chosen, u])
            if start + trial["seconds"] > limit:
                failed.add(u.item["id"])
                continue
            added = trial["purge_g"] - figures["purge_g"]
            if added > likes.purge * max(trial["grams"] - trial["purge_g"] - figures["grams"] + figures["purge_g"], 0.1) + 0.5 and weight[id(u)] < 4:
                failed.add(u.item["id"])
                continue
            spot = bed.place(u.outline)
            if spot is None:
                failed.add(u.item["id"])
                misses += 1
                if misses >= 7:
                    break
                continue
            chosen.append(u)
            spots.append(spot)
            colours, figures = union, trial
        return self.scored(printer, chosen, spots, start, figures, likes)

    def scored(self, printer, units, spots, start, figures, likes: Likes) -> BedPlan | None:
        end = start + figures["seconds"]
        back = self.presence.next(end)
        clear = (back if back is not None else end + 86400) + HANDLING
        value = sum(self.urgency(u, start, likes) * self.solo(printer, u) for u in units)
        late = sum(max(0.0, end - u.item["due"]) for u in units if u.item.get("due") and u.item["due"] > start)
        loaded = {s.get("colour") for s in printer.get("loaded") or [] if s.get("material") == units[0].key[0]}
        swaps = sum(1 for r in figures["filaments"] if r["colour"] and not any(apart(r["colour"], c) < SAME for c in loaded if c))
        score = (value - likes.purge_cost * figures["purge_g"] - 0.5 * late - 240 * swaps) / max(clear - start, 900)
        return BedPlan(printer, units, spots, start, end, clear, figures, score)

    def solo(self, printer: dict[str, Any], unit: Unit) -> float:
        key = (printer["id"], unit.item["id"])
        if key not in self.cache:
            found = self.figures(printer, [unit])
            self.cache[key] = max(300.0, found["seconds"] - estimate.speed(printer, unit.item["material"])["start_s"])
        return self.cache[key]

    def best(self, printer: dict[str, Any], pool: list[Unit], start: float, likes: Likes, rng: random.Random) -> BedPlan | None:
        able = [u for u in pool if self.allowed(u, printer)]
        if not able:
            return None
        silence = self.window(printer, start)
        limits = [math.inf]
        for a, b in self.presence.ends(start, 2.2 * 86400)[:4]:
            limits.append(b - 120)
        limits = sorted({min(x, silence) for x in limits if x - start > 1500}) or [silence]
        ranked = sorted(able, key=lambda u: (-self.urgency(u, start, likes) * (1 + likes.noise * rng.random()), -u.amount["model"]))
        seeds, seen = [], set()
        for u in ranked + sorted(able, key=lambda u: -self.solo(printer, u))[:2]:
            if u.item["id"] not in seen:
                seen.add(u.item["id"])
                seeds.append(u)
            if len(seeds) >= 5:
                break
        found = None
        for seed in seeds:
            mates = [u for u in able if u.key == seed.key]
            for coloured in ((True,) if len(seed.colours) > 1 else (False, True) if (printer.get("slots") or 1) > 1 and len({c for u in mates for c in u.colours}) > 1 else (False,)):
                end = math.inf
                for limit in reversed(limits):                     # the freest first: a bed that already ends in time needs no second try
                    if end <= limit:
                        continue
                    trial = self.fill(printer, seed, mates, start, limit, likes, coloured, rng)
                    end = trial.end if trial else end
                    if trial and (found is None or trial.score > found.score):
                        found = trial
        return found

    # ------------------------------------------------ the whole plan
    def attempt(self, likes: Likes, rng: random.Random) -> Plan:
        pool, beds = list(self.units), []
        free = {p["id"]: max(self.now, float(p.get("free_at") or 0)) for p in self.printers}
        by_id = {p["id"]: p for p in self.printers}
        for bed in self.fixed:                                     # what the person arranged keeps its pieces and its turn
            printer = by_id.get(bed["printer_id"])
            if printer is None:
                continue
            start = self.presence.next(free[printer["id"]])
            start = free[printer["id"]] if start is None else start
            end = start + bed["figures"]["seconds"]
            back = self.presence.next(end)
            clear = (end if back is None else back) + HANDLING
            beds.append(BedPlan(printer, bed["units"], bed["spots"], start, end, clear, bed["figures"], fixed=bed["id"]))
            free[printer["id"]] = clear
        idle: set[str] = set()
        while pool and len(idle) < len(self.printers):
            printer = min((p for p in self.printers if p["id"] not in idle), key=lambda p: free[p["id"]])
            start = self.presence.next(free[printer["id"]])
            if start is None or start > self.now + WEEKS:
                idle.add(printer["id"])
                continue
            bed = self.best(printer, pool, start, likes, rng)
            if bed is None:
                quiet = self.window(printer, start)
                able = any(self.allowed(u, printer) for u in pool)
                if able and quiet < math.inf:                      # nothing ends before the silence: try when it is over
                    spans = Presence({"week": {d: printer["quiet"] for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}}, start=start, days=4).spans
                    after = next((b for a, b in spans if b > start), start + 86400) + 60
                    if after > free[printer["id"]] and after < self.now + WEEKS and (printer["id"], "waited", round(after)) not in self.cache:
                        self.cache[(printer["id"], "waited", round(after))] = True
                        free[printer["id"]] = after
                        continue
                idle.add(printer["id"])
                continue
            beds.append(bed)
            gone = {id(u) for u in bed.units}
            pool = [u for u in pool if id(u) not in gone]
            free[printer["id"]] = bed.clear
        for key in [k for k in self.cache if len(k) == 3 and k[1] == "waited"]:
            del self.cache[key]
        return Plan(beds, self.leftovers(pool), self.cost(beds, pool))

    def cost(self, beds: list[BedPlan], pool: list[Unit]) -> float:
        """Hours a plan costs: lateness first, then when it all ends, what it pours away and how many times it needs hands."""
        late = sum(max(0.0, b.clear - HANDLING - u.item["due"]) * (1 + (u.item.get("priority") or 0)) for b in beds for u in b.units if u.item.get("due")) / 3600
        missed = sum(1 for b in beds for u in b.units if u.item.get("due") and b.clear - HANDLING > u.item["due"])
        ends = max((b.end for b in beds), default=self.now)
        waits = sum(b.clear - HANDLING - b.end for b in beds) / 3600
        mean = sum((b.end - self.now) * len(b.units) for b in beds) / 3600 / max(1, sum(len(b.units) for b in beds))
        return 6 * missed + 0.6 * late + (ends - self.now) / 3600 + 0.6 * mean + 0.12 * sum(b.figures["purge_g"] for b in beds) + 1.2 * len(beds) + 0.15 * waits + 40 * len(pool)

    def leftovers(self, pool: list[Unit]) -> list[dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for u in pool:
            row = out.setdefault(u.item["id"], {"item": u.item["id"], "title": u.item["title"], "material": u.item["material"], "copies": 0, "reasons": {}})
            row["copies"] += 1
            for p in self.printers:
                row["reasons"][p["id"]] = self.fits.get((u.item["id"], p["id"])) or ("later" if self.allowed(u, p) else self.fits[(u.item["id"], p["id"])])
        return list(out.values())

    def run(self, rounds: int = ROUNDS, seed: int = 7, seconds: float = 8.0, stop=lambda: False) -> Plan:
        """The best of several ways of sharing out. It ends at the first round once the time is up or ``stop`` says so."""
        rng, best, begun = random.Random(seed), None, time.monotonic()
        for n in range(max(1, rounds)):
            if best is not None and (time.monotonic() - begun > seconds or stop()):
                break
            likes = Likes() if n == 0 else Likes(purge=rng.choice((0.1, 0.2, 0.35, 0.8)), height=rng.choice((0.0, 0.3, 0.45, 0.65)), urgency=rng.choice((3.0, 5.0, 9.0)),
                                                 purge_cost=rng.choice((40.0, 90.0, 200.0)), noise=rng.choice((0.0, 0.3, 0.8)))
            plan = self.attempt(likes, rng)
            if best is None or plan.cost < best.cost - 1e-9:
                best = plan
        for bed in best.beds:
            if bed.fixed is None:
                shapes = [u.outline for u in bed.units]
                bed.spots = packing.centred(empty_bed(bed.printer, len({r["colour"] for r in bed.figures["filaments"]}) > 1), shapes, bed.spots)
        best.beds.sort(key=lambda b: (b.start, b.printer["name"]))
        return best
