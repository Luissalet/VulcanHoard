"""The spools. They belong to Home Hoard, with their place, their label and what is left; the bench keeps a copy so it can
plan with Home closed, and what a print spends is told to Home once, now or when it opens again."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from .db import Database, dumps, new_id
from .plastics import SAME, about, apart, colour, name_of, plastic

HOME = "homehoard"
TOOL = "home_filament"
FRESH = 45.0
log = logging.getLogger("vulcan.print.filament")


class Stock:
    def __init__(self, db: Database, call, clock=time.time):
        self.db, self.call, self.clock = db, call, clock
        self._asked, self._lock, self.home = 0.0, threading.Lock(), {"ok": False, "reason": "not_asked"}

    # ------------------------------------------------ the copy
    def _row(self, r) -> dict[str, Any]:
        import json

        data = json.loads(r["data"])
        return {**data, "id": r["id"], "home_id": r["home_id"], "left_g": round(r["left_g"], 1), "colour_name": dict(zip(("es", "en"), name_of(data.get("colour"))))}

    def list(self, refresh: bool = True) -> list[dict[str, Any]]:
        if refresh:
            self.refresh()
        return sorted((self._row(r) for r in self.db.query("SELECT * FROM spools WHERE gone = 0")), key=lambda s: (s["material"], s.get("colour") or "", s["left_g"]))

    def get(self, ident: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM spools WHERE id = ? OR home_id = ?", (ident, ident))
        return self._row(row) if row else None

    def refresh(self, force: bool = False) -> dict[str, Any]:
        """Bring the spools of Home and tell it what is still untold. Quiet when Home or the Hub are away."""
        now = time.monotonic()
        if not force and now - self._asked < FRESH:
            return self.home
        if not self._lock.acquire(blocking=force):
            return self.home
        try:
            self._asked = time.monotonic()
            answer = self._home({"action": "list"}, timeout=6)
            if not answer["ok"]:
                self.home = {"ok": False, "reason": answer["reason"], "message": answer.get("message", "")}
                return self.home
            self._settle()
            answer = self._home({"action": "list"}, timeout=6)
            if answer["ok"]:
                self._mirror(answer.get("spools") or [])
                self.home = {"ok": True}
            return self.home
        finally:
            self._lock.release()

    def _home(self, arguments: dict[str, Any], timeout: float = 15) -> dict[str, Any]:
        try:
            found = self.call(HOME, TOOL, arguments, timeout=timeout)
        except Exception as error:  # noqa: BLE001 - another app never stops a print
            found = {"ok": False, "status": None, "error": str(error)}
        found = found if isinstance(found, dict) else {}
        result = found.get("result")
        if found.get("ok") and isinstance(result, dict) and result.get("ok", True):
            return {"ok": True, **result}
        text = str((result or {}).get("error") if isinstance(result, dict) else found.get("error") or "")
        status = found.get("status")
        reason = "no_hub" if status is None else "old_home" if status == 404 and "tool" in text.lower() else "no_home" if status in (404, 502, 503) else "error"
        return {"ok": False, "reason": reason, "message": text[:200]}

    def _mirror(self, spools: list[dict[str, Any]]) -> None:
        with self.db.tx():
            pending: dict[str, float] = {}
            import json

            for row in self.db.query("SELECT uses FROM spool_uses WHERE sent = 0"):
                for use in json.loads(row["uses"]):
                    pending[use["spool"]] = pending.get(use["spool"], 0.0) + use["grams"]
            seen = set()
            for s in spools:
                try:
                    data = {"material": plastic(s.get("material")), "colour": colour(s.get("colour"))}
                except ValueError:
                    continue
                data.update({k: s[k] for k in ("name", "brand", "price", "total_g", "location", "uri", "opened", "dried", "code", "photo", "finish", "nozzle_c", "bed_c") if s.get(k) is not None})
                if str(data.get("name") or "").startswith("Filamento "):       # the name Home gives by itself: here it goes without saying
                    data.pop("name")
                row = self.db.one("SELECT id FROM spools WHERE home_id = ?", (s["id"],))
                ident = row["id"] if row else s["id"]
                seen.add(ident)
                left = max(0.0, float(s.get("left_g") or 0) - pending.get(ident, 0.0))
                self.db.execute("INSERT INTO spools(id, home_id, data, left_g, gone, updated_at) VALUES (?,?,?,?,0,?) ON CONFLICT(id) DO UPDATE SET home_id = excluded.home_id, data = excluded.data, "
                                "left_g = excluded.left_g, gone = 0, updated_at = excluded.updated_at", (ident, s["id"], dumps(data), left, self.clock()))
            for row in self.db.query("SELECT id FROM spools WHERE home_id IS NOT NULL AND gone = 0"):
                if row["id"] not in seen:
                    self.db.execute("UPDATE spools SET gone = 1 WHERE id = ?", (row["id"],))

    def _settle(self) -> None:
        """The spools written down here while Home was closed, and the filament spent since."""
        import json

        for row in self.db.query("SELECT * FROM spools WHERE home_id IS NULL AND gone = 0"):
            told = self._home({"action": "save", "request_id": f"spool-{row['id']}", "spool": {**json.loads(row["data"]), "left_g": self._before(row["id"], row["left_g"])}})
            if told["ok"] and (told.get("spool") or {}).get("id"):
                self.db.execute("UPDATE spools SET home_id = ? WHERE id = ?", (told["spool"]["id"], row["id"]))
        for row in self.db.query("SELECT * FROM spool_uses WHERE sent = 0 ORDER BY at"):
            uses = []
            for use in json.loads(row["uses"]):
                spool = self.db.one("SELECT home_id FROM spools WHERE id = ?", (use["spool"],))
                if spool and spool["home_id"]:
                    uses.append({"spool": spool["home_id"], "grams": use["grams"]})
            told = self._home({"action": "use", "request_id": row["id"], "uses": uses, "what": row["what"], "ref": f"hoard://vulcan/print/{row['bed_id']}", "at": row["at"]}) if uses else {"ok": True}
            if told["ok"]:
                self.db.execute("UPDATE spool_uses SET sent = 1 WHERE id = ?", (row["id"],))
            else:
                break

    def _before(self, ident: str, left: float) -> float:
        import json

        return left + sum(u["grams"] for r in self.db.query("SELECT uses FROM spool_uses WHERE sent = 0") for u in json.loads(r["uses"]) if u["spool"] == ident)

    # ------------------------------------------------ changes
    def save(self, values: dict[str, Any]) -> dict[str, Any]:
        """Write down a spool, new or known. ``weighed_g`` is the spool on the scales: its empty weight comes off."""
        old = self.get(values["id"]) if values.get("id") else None
        if values.get("id") and old is None:
            raise LookupError("That spool is not here.")
        data = {k: old[k] for k in ("material", "colour", "name", "brand", "price", "total_g", "tare_g", "location", "uri", "finish", "nozzle_c", "bed_c", "min_g") if old and old.get(k) is not None}
        for key in ("name", "brand", "price", "total_g", "tare_g", "location", "finish", "nozzle_c", "bed_c", "min_g"):
            if values.get(key) is not None:
                data[key] = values[key]
        if "material" in values or not old:
            data["material"] = plastic(values.get("material"))
        if "colour" in values:
            data["colour"] = colour(values["colour"])
        left = values.get("left_g")
        if values.get("weighed_g") is not None:
            left = max(0.0, float(values["weighed_g"]) - float(data.get("tare_g") or 220))
        if left is None:
            left = old["left_g"] if old else float(data.get("total_g") or 1000)
        data.setdefault("total_g", max(1000.0, float(left)))
        told = self._home({"action": "save", "spool": {**data, "left_g": left, **({"id": old["home_id"]} if old and old["home_id"] else {})}})
        ident = old["id"] if old else (told.get("spool") or {}).get("id") if told["ok"] else new_id()
        home_id = (told.get("spool") or {}).get("id") if told["ok"] else old["home_id"] if old else None
        self.db.execute("INSERT INTO spools(id, home_id, data, left_g, gone, updated_at) VALUES (?,?,?,?,0,?) ON CONFLICT(id) DO UPDATE SET home_id = excluded.home_id, data = excluded.data, left_g = excluded.left_g, "
                        "gone = 0, updated_at = excluded.updated_at", (ident, home_id, dumps(data), float(left), self.clock()))
        if told["ok"]:
            self.home = {"ok": True}
        return {**self.get(ident), "in_home": told["ok"]}

    def remove(self, ident: str) -> dict[str, Any]:
        spool = self.get(ident)
        if spool is None:
            raise LookupError("That spool is not here.")
        told = self._home({"action": "finish", "spool": {"id": spool["home_id"]}}) if spool["home_id"] else {"ok": True}
        self.db.execute("UPDATE spools SET gone = 1, left_g = 0 WHERE id = ?", (spool["id"],))
        return {"ok": True, "spool": spool, "in_home": told["ok"]}

    def spend(self, bed_id: str, uses: list[dict[str, Any]], what: str) -> dict[str, Any]:
        """Take what a print used off its spools, once. Returns the spools and what Home put on the shopping list."""
        ident = f"print-{bed_id}"
        uses = [{"spool": u["spool"], "grams": round(float(u["grams"]), 2)} for u in uses if u.get("spool") and u.get("grams")]
        with self.db.tx():
            if not uses or self.db.one("SELECT 1 FROM spool_uses WHERE id = ?", (ident,)):
                return {"ok": True, "repeated": bool(uses), "bought": []}
            self.db.execute("INSERT INTO spool_uses(id, bed_id, uses, what, at, sent) VALUES (?,?,?,?,?,0)", (ident, bed_id, dumps(uses), what[:200], self.clock()))
            for use in uses:
                self.db.execute("UPDATE spools SET left_g = MAX(0, left_g - ?), updated_at = ? WHERE id = ?", (use["grams"], self.clock(), use["spool"]))
        homes = [{"spool": h["home_id"], "grams": u["grams"]} for u in uses if (h := self.get(u["spool"])) and h["home_id"]]
        told = self._home({"action": "use", "request_id": ident, "uses": homes, "what": what[:200], "ref": f"hoard://vulcan/print/{bed_id}", "at": self.clock()}) if len(homes) == len(uses) else {"ok": False}
        if told["ok"]:
            self.db.execute("UPDATE spool_uses SET sent = 1 WHERE id = ?", (ident,))
        return {"ok": True, "told": told["ok"], "bought": told.get("bought") or [], "spools": [self.get(u["spool"]) for u in uses]}

    def buy(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        """Put filament on the shopping list, through Home."""
        return self._home({"action": "order", "lines": [{"material": r["material"], "colour": r.get("colour"), "grams": r.get("grams") or 0} for r in rows]})

    def prices(self, spools: list[dict[str, Any]] | None = None) -> dict[tuple[str, str | None], float]:
        """Euros per kilo by plastic and colour, and by plastic alone, from what the spools cost."""
        sums: dict[tuple[str, str | None], list[float]] = {}
        for s in self.list(False) if spools is None else spools:
            if s.get("price") and s.get("total_g"):
                kilo = float(s["price"]) / float(s["total_g"]) * 1000
                for key in ((s["material"], s.get("colour")), (s["material"], None)):
                    sums.setdefault(key, []).append(kilo)
        return {k: sum(v) / len(v) for k, v in sums.items()}


def suits(spool: dict[str, Any], material: str, value: str | None) -> bool:
    return spool["material"] == material and (not value or apart(spool.get("colour"), value) < 2 * SAME)


def assign(beds: list[dict[str, Any]], spools: list[dict[str, Any]], loaded: dict[str, list[str]]) -> dict[str, Any]:
    """Which spool each bed takes, in the order they will be printed, counting what the beds before it leave.

    ``beds``: ``{id, printer_id, filaments: [{material, colour, grams, spool?}]}``. Each filament gets ``{spool, before, after, enough,
    others}``: ``others`` are the spools that would reach when the first choice does not. Adds what is missing to buy."""
    left = {s["id"]: float(s["left_g"]) for s in spools}
    by_id = {s["id"]: s for s in spools}
    out, short = {}, {}
    for bed in beds:
        rows, used = [], set()
        for f in bed["filaments"]:
            fits = [s for s in spools if suits(s, f["material"], f.get("colour")) and s["id"] not in used]
            need = f["grams"]
            in_printer = loaded.get(bed["printer_id"]) or []
            order = sorted(fits, key=lambda s: (s["id"] != f.get("spool"), left[s["id"]] < need, apart(s.get("colour"), f.get("colour")) > SAME, s["id"] not in in_printer, left[s["id"]] if left[s["id"]] >= need else -left[s["id"]]))
            if f.get("colour") is None and in_printer:              # any colour: what the printer already has on
                order.sort(key=lambda s: (s["id"] != f.get("spool"), left[s["id"]] < need, s["id"] not in in_printer))
            pick = order[0] if order else None
            row = {"material": f["material"], "colour": f.get("colour"), "grams": need, "spool": pick["id"] if pick else None}
            if pick:
                used.add(pick["id"])
                before = left[pick["id"]]
                after = before - need
                row.update(before=round(before, 1), after=round(max(0.0, after), 1), enough=after >= 0, name=pick.get("name") or "", colour_shown=pick.get("colour"), loaded=pick["id"] in in_printer)
                if after < 0:
                    row["others"] = [s["id"] for s in order[1:] if left[s["id"]] >= need][:4]
                    row["together"] = round(sum(left[s["id"]] for s in fits), 1) >= need and not row["others"]
                    if not row["others"] and not row["together"]:
                        key = (f["material"], f.get("colour") or pick.get("colour"))
                        short[key] = short.get(key, 0.0) + need - sum(left[s["id"]] for s in fits)
                left[pick["id"]] = max(0.0, after)
            else:
                row.update(enough=not spools, before=None, after=None)
                if spools:
                    key = (f["material"], f.get("colour"))
                    short[key] = short.get(key, 0.0) + need
            rows.append(row)
        out[bed["id"]] = rows
    return {"beds": out, "left": {k: round(v, 1) for k, v in left.items()}, "buy": [{"material": m, "colour": c, "grams": round(g), "colour_name": dict(zip(("es", "en"), name_of(c)))} for (m, c), g in short.items() if g > 0.5],
            "known": {s: by_id[s] for s in by_id}}


def lengths_to_grams(mm: float, material: str) -> float:
    return mm * 2.405 * about(material)["density"] / 1000
