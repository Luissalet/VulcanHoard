"""Printers behind OctoPrint. https://docs.octoprint.org/en/main/api/index.html"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from .base import Away, Http, State, number


class OctoPrint(Http):
    kind = "octoprint"

    def headers(self):
        key = self.settings.get("key")                             # the older releases only read the second one
        return {"Authorization": f"Bearer {key}", "X-Api-Key": key} if key else {}

    def status(self) -> State:
        try:
            job = self.ask("GET", "/api/job").json()
            printer = self.ask("GET", "/api/printer", params={"exclude": "sd"}, ok=(200, 409))
        except Away as error:
            return State("away", message=str(error))
        text, progress = str(job.get("state") or ""), job.get("progress") or {}
        flags = temps = {}
        if printer.status_code == 200:                               # 409: the printer behind it is not connected
            body = printer.json()
            flags, temps = (body.get("state") or {}).get("flags") or {}, body.get("temperature") or {}
        done = number(progress.get("completion"))
        done = None if done is None else done / 100
        file = ((job.get("job") or {}).get("file") or {}).get("path") or ((job.get("job") or {}).get("file") or {}).get("name") or ""
        if flags.get("error") or flags.get("closedOrError") and "rror" in text:
            state = "error"
        elif printer.status_code == 409 or "Offline" in text:
            return State("away", message=text or "OctoPrint is not connected to the printer.")
        elif flags.get("paused") or flags.get("pausing"):
            state = "paused"
        elif flags.get("cancelling"):
            state = "stopped"
        elif flags.get("printing") or flags.get("resuming"):
            state = "printing"
        else:
            state = "finished" if done is not None and done >= 0.9999 else "stopped" if done else "idle"
        tool, bed = temps.get("tool0") or {}, temps.get("bed") or {}
        lengths = [number((t or {}).get("length")) or 0 for t in ((job.get("job") or {}).get("filament") or {}).values()]
        used = sum(lengths) * done if lengths and done else None
        return State(state, done, number(progress.get("printTime")), number(progress.get("printTimeLeft")), file, number(tool.get("actual")), number(tool.get("target")), number(bed.get("actual")),
                     number(bed.get("target")), used, "" if state in ("idle", "printing", "finished") else text)

    def send(self, path: Path, name: str) -> str:
        with Path(path).open("rb") as stream:
            answer = self.ask("POST", "/api/files/local", files={"file": (name, stream, "application/octet-stream")}, data={"select": "false", "print": "false"}, timeout=300).json()
        found = ((answer.get("files") or {}).get("local") or answer.get("file") or {})
        return found.get("path") or found.get("name") or name

    def start(self, name: str) -> None:
        self.ask("POST", f"/api/files/local/{quote(name)}", json={"command": "select", "print": True})

    def pause(self) -> None:
        self.ask("POST", "/api/job", json={"command": "pause", "action": "pause"})

    def resume(self) -> None:
        self.ask("POST", "/api/job", json={"command": "pause", "action": "resume"})

    def cancel(self) -> None:
        self.ask("POST", "/api/job", json={"command": "cancel"})

    def picture(self) -> bytes | None:
        address = self.settings.get("camera")
        if not address:
            try:
                address = (self.ask("GET", "/api/settings").json().get("webcam") or {}).get("snapshotUrl")
            except (Away, ValueError):
                address = None
        return self.image(address or "/webcam/?action=snapshot")
