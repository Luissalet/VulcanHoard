"""The server's side of the piece worker: two of them, one for what is on the screen and one for what takes long, each with its line of requests."""
from __future__ import annotations

import json
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from ..hoard_link.proc import kill_tree, popen
from .kit import PieceError

LIMITS = {"view": 45, "warm": 90, "files": 180, "sample": 90, "check": 300, "test": 240}
IDLE_S = 20 * 60


class WorkerError(ValueError):
    """The kernel did not answer; it has been started again."""


class Lane:
    """One worker process. Started by the first request, started again when it dies, closed after twenty idle minutes."""

    def __init__(self, name):
        self.name, self.lock, self.process, self.lines, self.used, self.log = name, threading.Lock(), None, None, 0.0, None

    def _start(self):
        self.log = tempfile.TemporaryFile()
        self.process = popen([sys.executable, str(Path(__file__).with_name("worker.py"))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, text=True, encoding="utf-8", bufsize=1)
        self.lines = queue.Queue()

        def read(stream, out):
            for line in stream:
                out.put(line)
            out.put(None)

        threading.Thread(target=read, args=(self.process.stdout, self.lines), name=f"pieces-{self.name}", daemon=True).start()

    def stop(self):
        process, self.process = self.process, None
        if process is not None:
            try:
                process.stdin.close()
                process.wait(timeout=1.5)
            except (OSError, subprocess.TimeoutExpired):
                kill_tree(process)

    def call(self, op, job, timeout=None):
        with self.lock:
            self.used = time.time()
            for attempt in (0, 1):
                if self.process is None or self.process.poll() is not None:
                    self._start()
                try:
                    self.process.stdin.write(json.dumps({"op": op, **job}) + "\n")
                    self.process.stdin.flush()
                    line = self.lines.get(timeout=timeout or LIMITS[op])
                except queue.Empty:
                    self.stop()
                    raise PieceError("Esas medidas tardan demasiado en calcularse", "Those dimensions take too long to compute") from None
                except OSError:
                    line = None
                if line is not None:
                    break
                self.stop()                                              # it died: once more with a fresh one
                if attempt:
                    raise WorkerError("The CAD process does not start; check that cadquery is installed")
            self.used = time.time()
        answer = json.loads(line)
        if answer["ok"]:
            return {**answer["result"], "ms": answer["ms"]}
        if answer["kind"] == "piece":
            raise PieceError(answer["es"], answer["en"], answer["param"])
        if answer["kind"] == "value":
            raise ValueError(answer["es"])
        raise PieceError(answer["es"], answer["en"])


class Workers:
    def __init__(self):
        self.live, self.slow = Lane("live"), Lane("slow")
        self._closing = threading.Event()
        threading.Thread(target=self._tidy, name="pieces-idle", daemon=True).start()

    def call(self, op, job, timeout=None):
        lane = self.slow if op in ("files", "sample", "check", "test") else self.live
        return lane.call(op, job, timeout)

    def _tidy(self):
        while not self._closing.wait(60):
            for lane in (self.live, self.slow):
                if lane.process is not None and time.time() - lane.used > IDLE_S and lane.lock.acquire(blocking=False):
                    try:
                        lane.stop()
                    finally:
                        lane.lock.release()

    def close(self):
        self._closing.set()
        for lane in (self.live, self.slow):
            lane.stop()
