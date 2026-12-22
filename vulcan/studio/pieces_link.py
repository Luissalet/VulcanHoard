"""The pieces of the CAD module joined to the rest of the studio and to the home.

Their proposals live in the library's store with the ones of the models. A finished piece goes to the library with the settings it was
made for, to the thing of the home it repairs, to its place there, to its label and to the print queue, through the studio's own tools."""
from __future__ import annotations

import asyncio
import hashlib
import re
import shutil
import threading
from pathlib import Path

import httpx

from ..hoard_link import family
from ..hoard_link.fam_proposals import MISSING, rehearsing, split_path

URI = "hoard://vulcan/piece/"
ITEM = "hoard://homehoard/item/"
GROUPS = {"params": "", "setup": "Impresión", "orient": "Cómo va en la cama"}
SETUP = {"material": "Plástico", "nozzle": "Boquilla", "layer": "Capa", "walls": "Paredes", "infill": "Relleno", "printer": "Impresora", "bed": "Cama", "pace": "Velocidad"}


def _inner(answer) -> dict:
    """What a tool of another app said, out of the envelopes of the way; its refusal, as an error."""
    while isinstance(answer, dict):
        if answer.get("ok") is False:
            told = answer.get("error") or answer.get("detail") or ""
            if not told or re.search(r"not reachable|not running|not installed|refused", str(told)):
                break
            raise ValueError(str(told.get("message") if isinstance(told, dict) else told)[:300])
        if not isinstance(answer.get("result"), dict):
            return answer
        answer = answer["result"]
    from ..studio_native.heron.heron.pieces.kit import PieceError

    raise PieceError("Home no contesta: ábrelo y repite", "Home does not answer: open it and try again")


class PiecesLink:
    """``wake(key)`` turns a module on; ``catalog`` is the set of tool names the studio has."""

    def __init__(self, modules, wake, port, token, catalog):
        self.modules, self.wake, self.port, self.token, self.catalog = modules, wake, port, token, catalog
        self.app = self.loop = self._link = None
        self._lock = threading.Lock()

    # ---- joined when a module starts
    def attach(self, key, app):
        if key == "heron" and getattr(app.state, "pieces", None) is not None:
            app.state.pieces.propose, app.state.pieces.studio = self.propose, self
        if key == "library" and getattr(app.state, "proposals", None) is not None:
            app.state.proposals.kind("piece", load=self.load, apply=self.apply, label=self.label_of, title=lambda _svc, ident: (self.load(None, ident) or {}).get("title", ""),
                                     url=lambda ident, path: f"/heron/piezas/#/pieza/{ident}")

    def on(self, key):
        """A module's application, turned on if it was off. Called from a worker thread."""
        module = self.modules[key]
        if module.app is None:
            self._run(self.wake(key), 90)
        return module.app

    def _run(self, work, timeout):
        return asyncio.run_coroutine_threadsafe(work, self.loop).result(timeout)

    def has(self, tool) -> bool:
        return tool in self.catalog

    def tool(self, name, arguments, timeout=120):
        """One of the studio's own tools, as an agent would call it."""
        async def call():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=f"http://127.0.0.1:{self.port}", timeout=timeout) as client:
                return await client.post("/api/agent/call", headers={"Authorization": f"Bearer {self.token}"}, json={"name": name, "arguments": arguments})

        response = self._run(call(), timeout)
        data = response.json()
        failed = not response.is_success or (isinstance(data, dict) and data.get("ok") is False)
        if failed:
            told = (data.get("error") or data.get("detail")) if isinstance(data, dict) else data
            raise ValueError(str((told.get("message") or told.get("error")) if isinstance(told, dict) else told)[:300])
        return data["result"] if isinstance(data, dict) and "result" in data else data

    # ---- proposals
    def store(self):
        """The pieces, also with the CAD module off: reading them starts no engine."""
        from ..studio_native.heron.heron.pieces.store import Store

        module = self.modules["heron"]
        return module.app.state.pieces.store if module.app is not None else Store(module.data_dir)

    def load(self, _services, ident):
        from ..studio_native.heron.heron.pieces import catalog

        try:
            piece = self.store().get(ident)
        except LookupError:
            return None
        found = catalog.get(piece["recipe"])
        return {"title": piece["title"], "recipe": piece["recipe"], "params": dict(catalog.resolve(found, piece["params"])), "setup": piece["setup"], "orient": piece["orient"]}

    def apply(self, _services, ref, value):
        from ..studio_native.heron.heron.pieces import catalog, engine

        group, name = ref.parts[0], ref.parts[1] if len(ref.parts) == 2 else ""
        if group == "title" and not name:
            if not rehearsing():
                self.store().describe(ref.id, title=value)
            return None
        if group not in GROUPS or not name:
            raise ValueError(f"{ref.path} cannot be changed.")
        if rehearsing():
            return None
        store, value = self.store(), None if value is MISSING else value
        if group == "params" and value is not None:                      # what the recipe would say on its own is left to follow it
            piece = store.get(ref.id)
            found = catalog.get(piece["recipe"])
            alone = catalog.resolve(found, {k: v for k, v in piece["params"].items() if k != name})
            if name in alone and alone[name] == catalog.coerce(found.param(name), value):
                value = None
        store.change(ref.id, **{group: {name: value}}, note="Propuesta conservada")
        return None

    def label_of(self, doc, path):
        from ..studio_native.heron.heron.pieces import catalog

        group, name = (*split_path(path), "")[:2]
        if group == "params":
            param = catalog.get(doc["recipe"]).param(name)
            return param.es if param else name
        return SETUP.get(name, name) if group == "setup" else GROUPS.get(group) or "Nombre"

    def propose(self, ident, changes, request, summary=""):
        """Leave changes for the person to keep or discard over the piece. One proposal at a time per piece: the new one takes its place."""
        proposals = self.on("library").state.proposals
        uri = URI + ident
        for old in proposals.list(uri=uri, status=("open", "ready"))["proposals"]:
            proposals.withdraw(old["id"])
        made = proposals.open(uri, request, agent="", bind=False, changes=[{"path": c["path"], "after": c["after"], "reason": str(c.get("reason") or "")[:300]} for c in changes])
        proposals.ready(made["id"], summary)
        return proposals.get(made["id"])

    # ---- the language model of the house
    def chat(self, messages, images=None):
        """The answer of the shared model, as text. Raises when there is none; the pieces work without it."""
        from ..model_backend import load_link_config
        from .global_link import GlobalLink

        with self._lock:
            if self._link is None:
                self._link = GlobalLink(load_link_config(self.modules["library"].data_dir))
        answer = self._link.sync.chat(messages, images=images, max_tokens=3000, response_format={"type": "json_object"}, effort="low", capability="vision" if images else "llm",
                                      task="part-sketch" if images else "part-recipe", timeout=90)
        return answer.text

    def close(self):
        with self._lock:
            link, self._link = self._link, None
        if link is not None:
            link.sync.close()

    # ---- where a finished piece goes
    def keep(self, pieces, piece) -> dict:
        """In the library, as one 3MF laid out for printing with the settings it was made for. Keeping it again brings the same model up to date."""
        made = pieces.files(piece)
        folder = pieces.folder.parent / "Piezas a medida"
        folder.mkdir(parents=True, exist_ok=True)
        kept = (piece.get("kept") or {}).get("library") or {}
        name = re.sub(r"[^\w\- ]+", "", piece["title"]).strip()[:60] or "Pieza"
        path = Path(kept["path"]) if kept.get("path") else folder / f"{name}.3mf"
        if not kept.get("path") and path.exists():
            path = folder / f"{name} {piece['id'][:4]}.3mf"
        self.on("library")
        beds = []
        for number, plate in enumerate(n for n in made["files"] if n.startswith("plate") and n.endswith(".3mf")):
            into = path if number == 0 else path.with_name(f"{path.stem} {number + 1}.3mf")
            shutil.copyfile(Path(made["folder"]) / plate, into)
            found = self.tool("model_import_file", {"path": str(into), "source_ref": piece["uri"], **({"variant_of": model["id"]} if number else {})})
            model = found if number == 0 else model
            beds.append({"id": found["id"], "path": str(into)})
        setup, ident = piece["setup"], model["id"]
        for bed in beds:
            self.tool("print_recipe", {"id": bed["id"], "set": {"material": pieces.material_name(setup["material"]), "nozzle_mm": setup["nozzle"], "layer_mm": setup["layer"], "walls": setup["walls"],
                                                                "infill_pct": round(setup["infill"] * 100), **({"printer": setup["printer"]} if setup["printer"] else {})}})
        out = {"id": ident, "path": str(path), "beds": beds, "digest": piece["digest"], "url": f"/library/#/modelo/{ident}",
               "size_mm": model.get("bbox"), "grams": made["figures"]["grams"], "minutes": made["figures"]["minutes"]}
        origin = piece.get("origin") or {}
        if str(origin.get("uri") or "").startswith(ITEM):
            told = self.tool("made_for_link", {"id": ident, "ref": origin["uri"], "name": origin.get("title") or "", "label": piece["title"]})
            out["made_for"] = origin["uri"]
            out["told"] = bool(told.get("told"))
        pieces.store.keep(piece["id"], "library", out)
        return {"ok": True, **out}

    def slicer(self, pieces, piece, copies=1) -> dict:
        """Open it in the slicer of this computer."""
        kept = self.keep(pieces, piece)
        opened = [self.tool("print_again", {"id": bed["id"], "copies": copies, **({"for_ref": kept["made_for"]} if kept.get("made_for") else {})}) for bed in kept["beds"]]
        return {"ok": True, **opened[0], "beds": len(opened), "url": kept["url"]}

    def queue(self, pieces, piece, copies=1) -> dict:
        """In the print queue, when the studio has one: a line for each bed it takes."""
        if not self.has("print_queue_add"):
            raise ValueError("Este estudio no tiene cola de impresión")
        kept, setup = self.keep(pieces, piece), piece["setup"]
        beds, items = kept["beds"], []
        for number, bed in enumerate(beds, 1):
            title = piece["title"] if len(beds) == 1 else f"{piece['title']} ({number}/{len(beds)})"
            made = self.tool("print_queue_add", {"path": bed["path"], "uri": piece["uri"], "title": title, "copies": copies, "material": pieces.material_name(setup["material"]),
                                                 "settings": {"layer_mm": setup["layer"], "walls": setup["walls"], "infill_pct": round(setup["infill"] * 100)}})
            items.append(made.get("item"))
        return {"ok": True, "item": items[0], **({"items": items} if len(items) > 1 else {}), "url": "/print/"}

    def settle(self, pieces, piece, location) -> dict:
        """Its place at home: a thing in that drawer or room, or the same thing moved there."""
        place = piece.get("place") or {}
        if str(place.get("item") or "").startswith(ITEM):
            answer = _inner(family.call("homehoard", "home_move_item", {"item": place["item"][len(ITEM):], "location": location}, timeout=30))
        else:
            origin = piece.get("origin") or {}
            note = f"Pieza impresa en {pieces.material_name(piece['setup']['material'])}" + (f" para {origin['title']}" if origin.get("title") else "")
            answer = _inner(family.call("homehoard", "home_add_item", {"name": piece["title"], "location": location, "note": note}, timeout=30))
        item = answer.get("item") if isinstance(answer.get("item"), dict) else answer
        ident = item.get("id") or str(place.get("item") or "")[len(ITEM):]
        if not ident:
            raise ValueError(f"No se ha podido guardar en «{location}»")
        where = item.get("path") or item.get("location") or location
        kept = {"item": ITEM + str(ident), "uri": ITEM + str(ident), "title": where if isinstance(where, str) else location}
        pieces.store.describe(piece["id"], place=kept)
        return {"ok": True, "place": kept}

    def tag(self, pieces, piece, style="relief", mount="none") -> dict:
        """Its printed label: with the code of its place when it has one, so that a phone opens it."""
        place, code, link = piece.get("place") or {}, "", ""
        if place.get("item"):
            try:
                found = _inner(family.call("homehoard", "home_labels", {"action": "get", "targets": [place["item"][len(ITEM):]]}, timeout=20))
                mine = (found.get("labels") or [{}])[0]
                code, link = str(mine.get("code") or ""), str(mine.get("url") or mine.get("link") or "")
            except Exception:  # noqa: BLE001 - without the home the label carries the piece's own code
                pass
        label = {"code": code or "P-" + hashlib.sha256(piece["id"].encode()).hexdigest()[:5].upper(), "title": piece["title"], "ref": place.get("item") or piece["uri"], "lines": [str(place["title"])[:60]] if place.get("title") else []}
        if link:
            label["link"] = link
        self.on("library")
        made = self.tool("label3d_make", {"labels": [label], "style": style, "mount": mount, "name": f"Etiqueta {piece['title']}"[:80]}, 300)
        ident = (made.get("plates") or [{}])[0].get("model_id")
        out = {"id": ident, "code": label["code"], "opens": bool(link), "url": f"/library/#/modelo/{ident}" if ident else "/library/"}
        pieces.store.keep(piece["id"], "label", out)
        return {"ok": True, **out}

    def _printing(self) -> bool:
        return "print" in self.modules and self.modules["print"].app is not None

    def printers(self) -> list[dict]:
        """The printers of the print queue, when it is on: looking at a piece does not turn it on."""
        if not self._printing():
            return []
        try:
            return [{"name": p.get("name"), "bed": p.get("bed_mm"), "nozzle": p.get("nozzle_mm"), "materials": p.get("materials") or []} for p in self.tool("print_printers", {}, 20).get("printers") or [] if p.get("name")]
        except Exception:  # noqa: BLE001 - the setup is typed by hand
            return []

    def told_fit(self, setup, kind, clearance, name) -> None:
        """What a fit test said, also for the print queue, which keeps one gap per printer and plastic."""
        if self._printing() and setup["printer"] and kind in ("snug", "slide"):
            try:
                self.tool("print_fit", {"printer": setup["printer"], "material": name, "clearance_mm": clearance, "note": kind}, 20)
            except Exception:  # noqa: BLE001 - it is kept here
                pass
