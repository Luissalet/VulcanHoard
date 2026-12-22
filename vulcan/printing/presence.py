"""When there is somebody at home to take a bed off and start the next one."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEK = {**{d: [["07:30", "09:00"], ["18:00", "23:30"]] for d in DAYS[:5]}, **{d: [["09:30", "23:59"]] for d in DAYS[5:]}}
HORIZON = 40                     # days


def _clock(text: Any) -> int:
    try:
        hours, minutes = (int(v) for v in str(text).split(":"))
    except ValueError:
        raise ValueError(f"'{text}' is not an hour: use 18:30.") from None
    if not (0 <= hours <= 24 and 0 <= minutes < 60 and hours * 60 + minutes <= 1440):
        raise ValueError(f"'{text}' is not an hour of the day.")
    return hours * 60 + minutes


def stamp(value: Any) -> float:
    """Seconds since 1970 from a number or a date (local time unless it says otherwise)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value).strip()
    if len(text) == 10:
        text += "T23:59"
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        raise ValueError(f"'{value}' is not a date: use 2026-12-24T18:00.") from None


def clean(values: dict[str, Any] | None) -> dict[str, Any]:
    """``{week: {mon: [["18:00", "23:30"]]...}, away: [{from, to}], home: [{from, to}]}`` checked and in order."""
    values = values or {}
    week = {}
    for day in DAYS:
        spans = (values.get("week") or WEEK).get(day, [])
        rows = sorted(([_clock(a), _clock(b)] for a, b in spans), key=lambda r: r[0])
        if any(b <= a for a, b in rows):
            raise ValueError("An hour ends before it starts: split a span that crosses midnight in two.")
        week[day] = [[f"{a // 60:02d}:{a % 60:02d}", f"{b // 60:02d}:{b % 60:02d}"] for a, b in rows]
    spans = {}
    for key in ("away", "home"):
        spans[key] = sorted(({"from": stamp(r["from"]), "to": stamp(r["to"])} for r in values.get(key) or []), key=lambda r: r["from"])
        if any(r["to"] <= r["from"] for r in spans[key]):
            raise ValueError("It ends before it starts.")
    return {"week": week, **spans}


class Presence:
    """The hours of a person as spans of time, from ``start`` on."""

    def __init__(self, values: dict[str, Any] | None = None, start: float | None = None, days: int = HORIZON):
        self.values = clean(values)
        begin = datetime.fromtimestamp(time.time() if start is None else start).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
        spans: list[list[float]] = []
        for n in range(days + 2):
            day = begin + timedelta(days=n)
            for a, b in self.values["week"][DAYS[day.weekday()]]:
                first, last = _clock(a), _clock(b)
                spans.append([(day + timedelta(minutes=first)).timestamp(), (day + timedelta(minutes=1440 if last == 1439 else last)).timestamp()])
        spans += [[r["from"], r["to"]] for r in self.values["home"]]
        for gone in self.values["away"]:
            cut = []
            for a, b in spans:
                if b <= gone["from"] or a >= gone["to"]:
                    cut.append([a, b])
                    continue
                if a < gone["from"]:
                    cut.append([a, gone["from"]])
                if b > gone["to"]:
                    cut.append([gone["to"], b])
            spans = cut
        spans.sort()
        self.spans: list[tuple[float, float]] = []
        for a, b in spans:
            if self.spans and a <= self.spans[-1][1] + 60:
                self.spans[-1] = (self.spans[-1][0], max(b, self.spans[-1][1]))
            else:
                self.spans.append((a, b))

    def here(self, at: float) -> bool:
        return any(a <= at < b for a, b in self.spans)

    def next(self, at: float) -> float | None:
        """The first moment from ``at`` on with somebody there; None when nobody comes back in the horizon."""
        return next((max(a, at) for a, b in self.spans if b > at), None)

    def until(self, at: float) -> float | None:
        """When whoever is there at ``at`` leaves."""
        return next((b for a, b in self.spans if a <= at < b), None)

    def ends(self, at: float, reach: float) -> list[tuple[float, float]]:
        """The spans still to come before ``at + reach``."""
        return [(max(a, at), b) for a, b in self.spans if b > at and a < at + reach]
