"""Prusa printers on the local network. https://github.com/prusa3d/Prusa-Link-Web/blob/master/spec/openapi.yaml"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import httpx

from .base import Away, Http, State, number

_STATES = {"IDLE": "idle", "READY": "idle", "BUSY": "idle", "PRINTING": "printing", "PAUSED": "paused", "FINISHED": "finished", "STOPPED": "stopped", "ERROR": "error", "ATTENTION": "paused"}


class PrusaLink(Http):
    kind = "prusalink"

    def auth(self):
        return httpx.DigestAuth(self.settings.get("user") or "maker", self.settings["password"]) if self.settings.get("password") else None

    def headers(self):
        return {"X-Api-Key": self.settings["key"]} if self.settings.get("key") else {}

    @property
    def storage(self) -> str:
        return str(self.settings.get("storage") or "usb").strip("/")

    def status(self) -> State:
        try:
            info = self.ask("GET", "/api/v1/status").json()
        except Away as error:
            return State("away", message=str(error))
        printer, job = info.get("printer") or {}, info.get("job") or {}
        state, file, said = _STATES.get(printer.get("state"), "idle"), "", ""
        if job.get("id") is not None:
            self._job = job["id"]
            try:
                whole = self.ask("GET", "/api/v1/job")
                if whole.status_code == 200:
                    entry = whole.json().get("file") or {}
                    file = entry.get("display_name") or entry.get("name") or ""
            except (Away, ValueError):
                pass
        if printer.get("state") == "ATTENTION":
            said = str((printer.get("status_printer") or {}).get("message") or "The printer is waiting for you.")
        done = number(job.get("progress"))
        return State(state, 1.0 if state == "finished" else None if done is None else done / 100, number(job.get("time_printing")), number(job.get("time_remaining")), file, number(printer.get("temp_nozzle")),
                     number(printer.get("target_nozzle")), number(printer.get("temp_bed")), number(printer.get("target_bed")), None, said)

    def send(self, path: Path, name: str) -> str:
        data = Path(path).read_bytes()
        self.ask("PUT", f"/api/v1/files/{self.storage}/{quote(name)}", content=data, headers={"Content-Type": "application/octet-stream", "Print-After-Upload": "?0", "Overwrite": "?1"}, timeout=300)
        return name

    def start(self, name: str) -> None:
        self.ask("POST", f"/api/v1/files/{self.storage}/{quote(name)}")

    def _current(self) -> int:
        answer = self.ask("GET", "/api/v1/job")
        if answer.status_code == 204:
            raise Away("Nothing is being printed.")
        return answer.json()["id"]

    def pause(self) -> None:
        self.ask("PUT", f"/api/v1/job/{self._current()}/pause")

    def resume(self) -> None:
        self.ask("PUT", f"/api/v1/job/{self._current()}/resume")

    def cancel(self) -> None:
        self.ask("DELETE", f"/api/v1/job/{self._current()}")

    def picture(self) -> bytes | None:
        return self.image(self.settings.get("camera") or "/api/v1/cameras/snap")
