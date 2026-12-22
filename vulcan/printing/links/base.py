"""What the bench asks of a printer."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import httpx

STATES = ("idle", "printing", "paused", "finished", "stopped", "error", "away")


class Away(RuntimeError):
    """The printer does not answer, or it refused what was asked."""


@dataclass
class State:
    state: str = "away"
    progress: float | None = None        # 0 to 1
    elapsed: float | None = None         # seconds
    remaining: float | None = None
    file: str = ""
    nozzle: float | None = None
    nozzle_target: float | None = None
    bed: float | None = None
    bed_target: float | None = None
    filament_mm: float | None = None     # used so far, when the printer counts it
    message: str = ""

    def json(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v not in (None, "")}


class Link:
    kind = ""
    remote = True                        # it can be started from here
    has_camera = False

    def __init__(self, printer: dict[str, Any], settings: dict[str, Any], clock=None):
        self.printer, self.settings, self.clock = printer, settings, clock or time.time

    def status(self) -> State:
        raise NotImplementedError

    def send(self, path: Path, name: str) -> str:
        """Leave a G-code in the printer, without starting it. Returns the name it has there."""
        raise NotImplementedError

    def start(self, name: str) -> None:
        raise NotImplementedError

    def pause(self) -> None:
        raise NotImplementedError

    def resume(self) -> None:
        raise NotImplementedError

    def cancel(self) -> None:
        raise NotImplementedError

    def picture(self) -> bytes | None:
        return None

    def close(self) -> None:
        pass


class Http(Link):
    """The common part of the printers that speak HTTP on the local network."""

    has_camera = True

    def __init__(self, printer, settings, clock=None):
        super().__init__(printer, settings, clock)
        url = str(settings.get("url") or "").strip().rstrip("/")
        if not url:
            raise ValueError("Give the address of the printer, for example http://192.168.1.40.")
        self.url = url if "://" in url else "http://" + url
        self.client = httpx.Client(timeout=httpx.Timeout(8.0, connect=3.0), headers=self.headers(), auth=self.auth(), follow_redirects=True, trust_env=False)

    def headers(self) -> dict[str, str]:
        return {}

    def auth(self):
        return None

    def ask(self, method: str, path: str, *, ok: tuple[int, ...] = (200, 201, 202, 204), **options: Any) -> httpx.Response:
        try:
            response = self.client.request(method, self.url + path, **options)
        except httpx.HTTPError as error:
            raise Away(f"{self.printer.get('name') or 'The printer'} does not answer at {self.url} ({type(error).__name__}).") from error
        if response.status_code not in ok:
            said = ""
            if "json" in response.headers.get("content-type", ""):
                body = response.json()
                error = body.get("error") if isinstance(body, dict) else None
                said = str(error.get("message") if isinstance(error, dict) else error or body.get("message") or body.get("text") or "")[:200] if isinstance(body, dict) else ""
            if response.status_code in (401, 403):
                raise Away(f"{self.printer.get('name') or 'The printer'} asks for its key or password.")
            raise Away(f"{self.printer.get('name') or 'The printer'} refused it: {said or 'HTTP ' + str(response.status_code)}.")
        return response

    def image(self, address: str) -> bytes | None:
        if not address:
            return None
        try:
            response = self.client.get(urljoin(self.url + "/", address))
        except httpx.HTTPError:
            return None
        kind = response.headers.get("content-type", "")
        return response.content if response.status_code == 200 and kind.startswith("image/") and len(response.content) < 12_000_000 else None

    def close(self) -> None:
        self.client.close()


def number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
