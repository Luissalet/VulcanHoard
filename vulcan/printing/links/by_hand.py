"""Any printer without a connection: the G-code goes to a folder (a card, a USB stick, the slicer's own list) when there is
one, and the person says when it starts and how it ended. In between, the clock tells how it goes."""

from __future__ import annotations

import shutil
from pathlib import Path

from .base import Link, State


class ByHand(Link):
    kind = "by_hand"
    remote = False

    def status(self) -> State:
        return State("idle")

    def send(self, path: Path, name: str) -> str:
        folder = self.settings.get("folder")
        if not folder:
            return str(path)
        target = Path(folder).expanduser()
        if not target.is_dir():
            raise ValueError(f"The folder is not there: {folder}. Put the card in, or choose another one.")
        shutil.copyfile(path, target / name)
        return str(target / name)

    def start(self, name: str) -> None:
        pass

    pause = resume = cancel = lambda self: None

    def picture(self) -> bytes | None:
        return None
