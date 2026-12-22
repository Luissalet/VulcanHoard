"""A printer that prints on the clock. It heats, moves on, pauses, can be told to fail, and draws what its camera would see."""

from __future__ import annotations

import io
import threading
from pathlib import Path

from ...hoard_link import fam_gcode
from .base import Away, Link, State

_WORLD: dict[str, dict] = {}
_LOCK = threading.RLock()


class Simulated(Link):
    kind = "simulated"
    has_camera = True

    @property
    def world(self) -> dict:
        with _LOCK:
            return _WORLD.setdefault(str(self.printer.get("id") or self.printer.get("name")), {"files": {}, "job": None, "away": False, "fails": []})

    def _now(self) -> float:
        return float(self.clock())

    def _advance(self) -> dict | None:
        with _LOCK:
            job = self.world["job"]
            if job and job["state"] == "printing":
                now = self._now()
                job["elapsed"] = min(job["elapsed"] + max(0.0, now - job["at"]), job["seconds"])
                job["at"] = now
                for fail in list(job["fails"]):
                    if job["elapsed"] >= fail["after"] * job["seconds"]:
                        job["fails"].remove(fail)
                        job.update(state=fail.get("state", "error"), message=fail.get("message", ""), elapsed=fail["after"] * job["seconds"])
                        return job
                if job["elapsed"] >= job["seconds"]:
                    job["state"] = "finished"
            return job

    def status(self) -> State:
        if self.world["away"]:
            return State("away", message=f"{self.printer.get('name')} does not answer.")
        job = self._advance()
        if job is None:
            return State("idle", nozzle=24.0, bed=23.0)
        done, hot = job["elapsed"] / job["seconds"], job["state"] in ("printing", "paused")
        return State(job["state"], done, job["elapsed"], job["seconds"] - job["elapsed"] if hot else None, job["name"], 215.0 if hot else 60.0, 215.0 if hot else 0.0, 60.0 if hot else 40.0, 60.0 if hot else 0.0,
                     job["mm"] * done, job.get("message") or "")

    def send(self, path: Path, name: str) -> str:
        if self.world["away"]:
            raise Away(f"{self.printer.get('name')} does not answer.")
        found = fam_gcode.measure(Path(path))
        self.world["files"][name] = {"seconds": max(60.0, float(found["estimated_seconds"] or 3600) * float(self.settings.get("pace") or 1.0)), "mm": sum(f["material_mm"] or 0 for f in found["filaments"])}
        return name

    def start(self, name: str) -> None:
        if self.world["away"]:
            raise Away(f"{self.printer.get('name')} does not answer.")
        with _LOCK:
            self._advance()
            if self.world["job"] and self.world["job"]["state"] in ("printing", "paused"):
                raise Away("It is already printing.")
            if name not in self.world["files"]:
                raise Away(f"There is no file called {name}.")
            fails, self.world["fails"] = self.world["fails"], []
            self.world["job"] = {"name": name, "state": "printing", "elapsed": 0.0, "at": self._now(), "fails": fails, **self.world["files"][name]}

    def _set(self, allowed: str, state: str) -> None:
        with _LOCK:
            job = self._advance()
            if job is None or job["state"] not in allowed.split():
                raise Away("Nothing is being printed.")
            job.update(state=state, at=self._now())

    def pause(self) -> None:
        self._set("printing", "paused")

    def resume(self) -> None:
        self._set("paused", "printing")

    def cancel(self) -> None:
        self._set("printing paused", "stopped")

    # ------- for whoever tests
    def will_fail(self, after: float, message: str = "", state: str = "error") -> None:
        self.world["fails"].append({"after": after, "message": message, "state": state})

    def unplug(self, away: bool = True) -> None:
        self.world["away"] = away

    def picture(self) -> bytes | None:
        from PIL import Image, ImageDraw

        job = self._advance()
        image = Image.new("RGB", (640, 360), "#23262a")
        draw = ImageDraw.Draw(image)
        draw.rectangle((90, 300, 550, 312), fill="#50555b")
        if job:
            done = job["elapsed"] / job["seconds"]
            top = 300 - 210 * done
            draw.rectangle((230, top, 410, 300), fill="#c9c2b4")
            for y in range(int(top), 300, 5):
                draw.line((230, y, 410, y), fill="#b3ab9b")
            draw.polygon([(310, top - 26), (330, top - 26), (322, top - 2), (318, top - 2)], fill="#8d8f92")
        out = io.BytesIO()
        image.save(out, "JPEG", quality=85)
        return out.getvalue()
