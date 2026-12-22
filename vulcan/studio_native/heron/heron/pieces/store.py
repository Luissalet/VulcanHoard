"""The pieces a person keeps: every change is a step that can be undone, and the fits their printer has taught.

One SQLite file in Heron's data folder. A step holds only what was set by hand; the rest follows the recipe, so a fit that is tested later
reaches every piece."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import catalog, fit

SCHEMA = """
CREATE TABLE IF NOT EXISTS pieces(id TEXT PRIMARY KEY, title TEXT NOT NULL, recipe TEXT NOT NULL, asked TEXT NOT NULL DEFAULT '', origin TEXT, place TEXT, kept TEXT, head INTEGER NOT NULL DEFAULT 1,
  created REAL NOT NULL, updated REAL NOT NULL, deleted REAL);
CREATE TABLE IF NOT EXISTS steps(piece_id TEXT NOT NULL, n INTEGER NOT NULL, params TEXT NOT NULL, setup TEXT NOT NULL, orient TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', created REAL NOT NULL, PRIMARY KEY(piece_id, n));
CREATE TABLE IF NOT EXISTS checks(piece_id TEXT PRIMARY KEY, digest TEXT NOT NULL, result TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tests(id TEXT PRIMARY KEY, piece_id TEXT, zone TEXT NOT NULL, kind TEXT NOT NULL, setup TEXT NOT NULL, result TEXT NOT NULL, chosen TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS fits(id INTEGER PRIMARY KEY AUTOINCREMENT, printer TEXT NOT NULL, material TEXT NOT NULL, nozzle REAL NOT NULL, kind TEXT NOT NULL, clearance REAL NOT NULL, test_id TEXT, note TEXT NOT NULL DEFAULT '', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Store:
    def __init__(self, directory):
        self.directory = Path(directory).resolve() / "pieces"
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "pieces.sqlite3"
        self.lock = threading.RLock()
        self.changed = []                                                # callables(piece_id) after a step
        with self.db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def db(self):
        with self.lock:
            conn = sqlite3.connect(self.path, timeout=20)
            conn.row_factory = sqlite3.Row
            try:
                with conn:
                    yield conn
            finally:
                conn.close()

    # ---- the printer and its fits
    def default_setup(self) -> dict:
        with self.db() as db:
            row = db.execute("SELECT value FROM settings WHERE key = 'setup'").fetchone()
        return fit.clean_setup(json.loads(row["value"]) if row else None)

    def save_setup(self, values: dict) -> dict:
        kept = fit.clean_setup(values, self.default_setup())
        with self.db() as db:
            db.execute("INSERT INTO settings(key, value) VALUES('setup', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (json.dumps(kept),))
        return kept

    def results(self, setup: dict) -> list[dict]:
        """The fit tests of this printer with this material and nozzle, the newest first."""
        with self.db() as db:
            rows = db.execute("SELECT kind, clearance FROM fits WHERE printer = ? AND material = ? AND ABS(nozzle - ?) < 0.001 ORDER BY id DESC LIMIT 40", (setup["printer"], setup["material"], setup["nozzle"])).fetchall()
        return [dict(r) for r in rows]

    def keep_fit(self, setup, kind, clearance, test_id=None, note="") -> dict:
        if kind not in fit.KINDS:
            raise ValueError(f"kind must be one of {', '.join(fit.KINDS)}")
        value = round(float(clearance), 3)
        if not 0 <= value <= 2:
            raise ValueError("clearance must be between 0 and 2 mm per side")
        with self.db() as db:
            db.execute("INSERT INTO fits(printer, material, nozzle, kind, clearance, test_id, note, created) VALUES(?,?,?,?,?,?,?,?)", (setup["printer"], setup["material"], setup["nozzle"], kind, value, test_id, note[:300], time.time()))
        return {"printer": setup["printer"], "material": setup["material"], "nozzle": setup["nozzle"], "kind": kind, "clearance": value}

    def fits(self) -> list[dict]:
        """What is known of every printer and material: the last result of each kind of fit."""
        with self.db() as db:
            rows = db.execute("SELECT * FROM fits WHERE id IN (SELECT MAX(id) FROM fits GROUP BY printer, material, nozzle, kind) ORDER BY id DESC").fetchall()
        return [{k: r[k] for k in ("id", "printer", "material", "nozzle", "kind", "clearance", "note", "created")} for r in rows]

    def forget_fit(self, ident: int) -> bool:
        with self.db() as db:
            row = db.execute("SELECT * FROM fits WHERE id = ?", (int(ident),)).fetchone()
            if row is None:
                return False
            db.execute("DELETE FROM fits WHERE printer = ? AND material = ? AND nozzle = ? AND kind = ?", (row["printer"], row["material"], row["nozzle"], row["kind"]))
        return True

    # ---- pieces
    @staticmethod
    def _clean(recipe, params):
        found = catalog.get(recipe)
        known = {k: catalog.coerce(found.param(k), v) for k, v in (params or {}).items() if found.param(k) is not None and v is not None}
        unknown = set(params or {}) - {p.name for p in found.params}
        if unknown:
            raise ValueError(f"{recipe} has no {', '.join(sorted(unknown))}. It has: {', '.join(p.name for p in found.params)}.")
        return known

    def create(self, recipe, params=None, *, title="", asked="", setup=None, origin=None, orient=None) -> dict:
        found, now = catalog.get(recipe), time.time()
        ident = uuid.uuid4().hex[:12]
        params = self._clean(recipe, params)
        fit.clean_setup(setup)
        with self.db() as db:
            db.execute("INSERT INTO pieces(id, title, recipe, asked, origin, head, created, updated) VALUES(?,?,?,?,?,1,?,?)", (ident, (title or found.es).strip()[:200], recipe, str(asked or "")[:2000], json.dumps(origin) if origin else None, now, now))
            db.execute("INSERT INTO steps(piece_id, n, params, setup, orient, note, created) VALUES(?,1,?,?,?,?,?)", (ident, json.dumps(params), json.dumps(setup or {}), json.dumps(orient or {}), "", now))
        self._tell(ident)
        return self.get(ident)

    def _tell(self, ident):
        for listener in list(self.changed):
            listener(ident)

    def get(self, ident) -> dict:
        with self.db() as db:
            row = db.execute("SELECT * FROM pieces WHERE id = ?", (str(ident),)).fetchone()
            if row is None or row["deleted"]:
                raise LookupError(f"There is no piece {ident}")
            step = db.execute("SELECT * FROM steps WHERE piece_id = ? AND n = ?", (row["id"], row["head"])).fetchone()
            last = db.execute("SELECT MAX(n) AS n FROM steps WHERE piece_id = ?", (row["id"],)).fetchone()["n"]
        return self._piece(row, step, last)

    def _piece(self, row, step, last):
        own = json.loads(step["setup"])
        setup = fit.clean_setup(own, self.default_setup())
        results = self.results(setup)
        piece = {"id": row["id"], "uri": f"hoard://vulcan/piece/{row['id']}", "title": row["title"], "recipe": row["recipe"], "asked": row["asked"], "origin": json.loads(row["origin"]) if row["origin"] else None,
                 "place": json.loads(row["place"]) if row["place"] else None, "kept": json.loads(row["kept"]) if row["kept"] else {}, "params": json.loads(step["params"]), "setup": setup, "own_setup": own, "orient": json.loads(step["orient"]), "step": row["head"], "steps": last,
                 "note": step["note"], "created": row["created"], "updated": row["updated"], "results": results}
        piece["digest"] = hashlib.sha256(json.dumps([row["recipe"], piece["params"], setup, piece["orient"], results], sort_keys=True).encode()).hexdigest()[:20]
        return piece

    def list(self, q="", limit=200, since=None) -> list[dict]:
        with self.db() as db:
            rows = db.execute("SELECT p.*, s.params, s.setup, s.orient, s.note FROM pieces p JOIN steps s ON s.piece_id = p.id AND s.n = p.head WHERE p.deleted IS NULL AND p.updated >= ? ORDER BY p.updated DESC LIMIT ?", (since or 0, int(limit))).fetchall()
        words = [w for w in str(q or "").lower().split() if w]
        return [self._piece(r, r, r["head"]) for r in rows if all(w in f"{r['title']} {r['asked']} {r['recipe']}".lower() for w in words)]

    def change(self, ident, *, params=None, setup=None, orient=None, note="", replace=False) -> dict:
        """A new step. ``params`` are merged with the ones set by hand; None takes one back to what the recipe says."""
        piece = self.get(ident)
        merged = {} if replace else dict(piece["params"])
        for key, value in (params or {}).items():
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
        merged = self._clean(piece["recipe"], merged)
        own = {k: v for k, v in {**piece["own_setup"], **(setup or {})}.items() if v is not None}
        fit.clean_setup(own)
        sides = {k: v for k, v in {**piece["orient"], **(orient or {})}.items() if v}
        for side in sides.values():
            if len(side) != 3 or not any(side):
                raise ValueError("orient is a direction [x, y, z] per body")
        if merged == piece["params"] and own == piece["own_setup"] and sides == piece["orient"]:
            return piece
        now = time.time()
        with self.db() as db:
            db.execute("DELETE FROM steps WHERE piece_id = ? AND n > ?", (piece["id"], piece["step"]))
            db.execute("INSERT INTO steps(piece_id, n, params, setup, orient, note, created) VALUES(?,?,?,?,?,?,?)", (piece["id"], piece["step"] + 1, json.dumps(merged), json.dumps(own), json.dumps(sides), note[:300], now))
            db.execute("UPDATE pieces SET head = ?, updated = ? WHERE id = ?", (piece["step"] + 1, now, piece["id"]))
        self._tell(piece["id"])
        return self.get(ident)

    def move(self, ident, by: int) -> dict:
        """Undo (-1) or redo (+1)."""
        piece = self.get(ident)
        to = min(max(1, piece["step"] + by), piece["steps"])
        if to != piece["step"]:
            with self.db() as db:
                db.execute("UPDATE pieces SET head = ?, updated = ? WHERE id = ?", (to, time.time(), piece["id"]))
            self._tell(piece["id"])
        return self.get(ident)

    def describe(self, ident, *, title=None, origin=None, place=None) -> dict:
        self.get(ident)
        with self.db() as db:
            for column, value in (("title", title.strip()[:200] if title and title.strip() else None), ("origin", json.dumps(origin) if origin else None), ("place", json.dumps(place) if place else None)):
                if value is not None:
                    db.execute(f"UPDATE pieces SET {column} = ?, updated = ? WHERE id = ?", (value, time.time(), str(ident)))
        return self.get(ident)

    def keep(self, ident, where, what: dict) -> None:
        """Where a copy of the piece went: the model of the library, its label."""
        kept = {**self.get(ident)["kept"], where: what}
        with self.db() as db:
            db.execute("UPDATE pieces SET kept = ? WHERE id = ?", (json.dumps(kept), str(ident)))

    def remove(self, ident, back=False) -> None:
        """Out of the list, or back into it. The steps and the files stay."""
        with self.db() as db:
            if not db.execute("UPDATE pieces SET deleted = ? WHERE id = ?", (None if back else time.time(), str(ident))).rowcount:
                raise LookupError(f"There is no piece {ident}")

    def copy(self, ident) -> dict:
        piece = self.get(ident)
        return self.create(piece["recipe"], piece["params"], title=piece["title"], asked=piece["asked"], setup=piece["own_setup"], origin=piece["origin"], orient=piece["orient"])

    # ---- what was computed
    def keep_check(self, ident, digest, result):
        with self.db() as db:
            db.execute("INSERT INTO checks(piece_id, digest, result, created) VALUES(?,?,?,?) ON CONFLICT(piece_id) DO UPDATE SET digest = excluded.digest, result = excluded.result, created = excluded.created", (ident, digest, json.dumps(result), time.time()))

    def last_check(self, ident, digest):
        with self.db() as db:
            row = db.execute("SELECT * FROM checks WHERE piece_id = ?", (ident,)).fetchone()
        return json.loads(row["result"]) if row and row["digest"] == digest else None

    def keep_test(self, ident, piece_id, zone, kind, setup, result):
        with self.db() as db:
            db.execute("INSERT INTO tests(id, piece_id, zone, kind, setup, result, created) VALUES(?,?,?,?,?,?,?)", (ident, piece_id, zone, kind, json.dumps(setup), json.dumps(result), time.time()))

    def test(self, ident) -> dict:
        with self.db() as db:
            row = db.execute("SELECT * FROM tests WHERE id = ?", (str(ident),)).fetchone()
        if row is None:
            raise LookupError(f"There is no fit test {ident}")
        return {**json.loads(row["result"]), "id": row["id"], "piece_id": row["piece_id"], "zone": row["zone"], "kind": row["kind"], "setup": json.loads(row["setup"]), "chosen": json.loads(row["chosen"]) if row["chosen"] else None, "created": row["created"]}

    def tests(self, piece_id) -> list[dict]:
        with self.db() as db:
            rows = db.execute("SELECT id FROM tests WHERE piece_id = ? ORDER BY created DESC LIMIT 20", (str(piece_id),)).fetchall()
        return [self.test(r["id"]) for r in rows]

    def choose(self, ident, chosen: dict) -> None:
        with self.db() as db:
            db.execute("UPDATE tests SET chosen = ? WHERE id = ?", (json.dumps(chosen), str(ident)))
