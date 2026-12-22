"""The ways to reach a printer. Each one answers the same few questions, so the bench does not know which it is speaking to.

``moonraker`` (Klipper), ``octoprint`` and ``prusalink`` speak the documented local interface of those programs; ``by_hand``
is for any other printer: the G-code is left in a folder or opened in the slicer and the person says when it starts and
ends; ``simulated`` prints on the clock, to try the bench without a printer."""

from __future__ import annotations

from typing import Any

from .base import Away, Link, State

KINDS = ("by_hand", "moonraker", "octoprint", "prusalink", "simulated")


def connect(printer: dict[str, Any], clock=None) -> Link:
    settings = printer.get("link") or {}
    kind = settings.get("kind") or "by_hand"
    if kind == "moonraker":
        from .moonraker import Moonraker as Kind
    elif kind == "octoprint":
        from .octoprint import OctoPrint as Kind
    elif kind == "prusalink":
        from .prusalink import PrusaLink as Kind
    elif kind == "simulated":
        from .simulated import Simulated as Kind
    elif kind == "by_hand":
        from .by_hand import ByHand as Kind
    else:
        raise ValueError(f"Unknown connection '{kind}'. Use one of: {', '.join(KINDS)}.")
    return Kind(printer, settings, clock)


__all__ = ["KINDS", "Away", "Link", "State", "connect"]
