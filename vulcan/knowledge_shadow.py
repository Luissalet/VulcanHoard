"""Optional background comparison of a saved model address against central memory."""

from __future__ import annotations

import os
import threading
import time

from .hoard_link import fam_know


class KnowledgeShadow:
    def __init__(self):
        self.enabled = os.getenv("VULCAN_KNOWLEDGE_BACKEND", "").strip().lower() == "shadow"
        self._lock = threading.Lock()
        self._active = False
        self._next = 0.0
        self._result = {"found": 0, "missing": 0, "unavailable": 0}

    def observe(self, uri):
        if not self.enabled:
            return
        with self._lock:
            if self._active or time.monotonic() < self._next:
                return
            self._active = True
        threading.Thread(target=self._compare, args=(uri,), name="vulcan-knowledge-shadow", daemon=True).start()

    def _compare(self, uri):
        state = "unavailable"
        try:
            answer = fam_know.where(uri, timeout_s=2.5)
            result = answer.get("result")
            if answer.get("ok") and isinstance(result, dict):
                if result.get("ok") and result.get("uri") == uri:
                    state = "found"
                elif result.get("reason") == "not_found":
                    state = "missing"
        except (OSError, RuntimeError, TypeError, AttributeError):
            pass
        finally:
            with self._lock:
                self._result[state] += 1
                self._active = False
                self._next = time.monotonic() + 10

    def summary(self):
        with self._lock:
            return {"backend": "shadow" if self.enabled else "local", **self._result}
