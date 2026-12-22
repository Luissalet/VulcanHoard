"""Klipper printers through Moonraker. https://moonraker.readthedocs.io/en/latest/external_api/introduction/"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from .base import Away, Http, State, number

_STATES = {"standby": "idle", "printing": "printing", "paused": "paused", "complete": "finished", "cancelled": "stopped", "error": "error"}


class Moonraker(Http):
    kind = "moonraker"

    def headers(self):
        return {"X-Api-Key": self.settings["key"]} if self.settings.get("key") else {}

    def status(self) -> State:
        try:
            info = self.ask("GET", "/printer/objects/query?webhooks&print_stats&virtual_sdcard&display_status&extruder&heater_bed").json()["result"]["status"]
        except Away as error:
            return State("away", message=str(error))
        hooks, stats = info.get("webhooks") or {}, info.get("print_stats") or {}
        if hooks.get("state") in ("shutdown", "error"):
            return State("error", message=str(hooks.get("state_message") or "").strip()[:200])
        disk, nozzle, bed = info.get("virtual_sdcard") or {}, info.get("extruder") or {}, info.get("heater_bed") or {}
        state = _STATES.get(stats.get("state"), "idle")
        done, elapsed = number(disk.get("progress")), number(stats.get("print_duration"))
        if state == "finished":
            done = 1.0
        remaining = None
        if state in ("printing", "paused") and done and elapsed and done > 0.02:
            estimate = self._estimate(stats.get("filename"))
            by_file = elapsed / done - elapsed
            remaining = max(0.0, (1 - done) * by_file + done * max(0.0, estimate - elapsed)) if estimate else by_file
        return State(state, done if state != "idle" else None, number(stats.get("total_duration")) if state != "idle" else None, remaining, stats.get("filename") or "" if state != "idle" else "",
                     number(nozzle.get("temperature")), number(nozzle.get("target")), number(bed.get("temperature")), number(bed.get("target")),
                     number(stats.get("filament_used")) if state != "idle" else None, str(stats.get("message") or "")[:200])

    def _estimate(self, name) -> float | None:
        if not name:
            return None
        if getattr(self, "_known", (None,))[0] != name:
            try:
                self._known = (name, number(self.ask("GET", "/server/files/metadata?filename=" + quote(name)).json()["result"].get("estimated_time")))
            except (Away, KeyError, ValueError):
                self._known = (name, None)
        return self._known[1]

    def send(self, path: Path, name: str) -> str:
        with Path(path).open("rb") as stream:
            answer = self.ask("POST", "/server/files/upload", files={"file": (name, stream, "application/octet-stream")}, data={"root": "gcodes", "print": "false"}, timeout=300).json()
        return ((answer.get("result") or answer).get("item") or {}).get("path") or name

    def start(self, name: str) -> None:
        self.ask("POST", "/printer/print/start?filename=" + quote(name), timeout=60)

    def pause(self) -> None:
        self.ask("POST", "/printer/print/pause", timeout=60)

    def resume(self) -> None:
        self.ask("POST", "/printer/print/resume", timeout=60)

    def cancel(self) -> None:
        self.ask("POST", "/printer/print/cancel", timeout=60)

    def picture(self) -> bytes | None:
        if self.settings.get("camera"):
            return self.image(self.settings["camera"])
        try:
            cameras = self.ask("GET", "/server/webcams/list").json()["result"]["webcams"]
        except (Away, KeyError, ValueError):
            return None
        for camera in cameras:
            if camera.get("enabled", True) and camera.get("snapshot_url"):
                found = self.image(camera["snapshot_url"])                # relative to the address of the printer
                return _straight(found, camera) if found else None
        return None


def _straight(data: bytes, camera: dict) -> bytes:
    turn, flip, mirror = int(camera.get("rotation") or 0), camera.get("flip_vertical"), camera.get("flip_horizontal")
    if not (turn or flip or mirror):
        return data
    import io

    from PIL import Image, ImageOps

    image = Image.open(io.BytesIO(data))
    if mirror:
        image = ImageOps.mirror(image)
    if flip:
        image = ImageOps.flip(image)
    if turn:
        image = image.rotate(-turn, expand=True)
    out = io.BytesIO()
    image.convert("RGB").save(out, "JPEG", quality=88)
    return out.getvalue()
