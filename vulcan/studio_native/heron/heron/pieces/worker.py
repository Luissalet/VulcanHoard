"""The process that owns the CAD kernel. It reads one JSON request per line and answers one JSON line; big results go to files.

It stays open, so the kernel is imported once and a dimension that is dragged comes back in a fraction of a second. When the kernel hangs or
dies the server starts another one: nothing is kept here that is not on disk."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import traceback
from collections import OrderedDict
from pathlib import Path


def _package():
    """This file is started by its path: put the repository on the path and return the package it belongs to."""
    here = Path(__file__).resolve()
    if not __package__:
        root = here.parents[5]                                           # .../vulcan/studio_native/heron/heron/pieces/worker.py
        if (root / "vulcan" / "studio_native").is_dir():
            sys.path[0] = str(root)
            return "vulcan.studio_native.heron.heron.pieces"
        sys.path[0] = str(here.parents[2])
        return "heron.pieces"
    return __package__


PACKAGE = _package()


def load(name):
    import importlib

    return importlib.import_module(f"{PACKAGE}.{name}")


class Shop:
    def __init__(self):
        self.engine, self.workshop, self.fit = load("engine"), load("workshop"), load("fit")
        self.made = OrderedDict()                                        # the last parts, for undo and for the files

    def _key(self, job, quality):
        return hashlib.sha256(json.dumps([job["recipe"], job["params"], job["setup"], job.get("results") or [], quality], sort_keys=True).encode()).hexdigest()

    def part(self, job, quality="draft"):
        key = self._key(job, quality)
        if key not in self.made:
            found, values, kit = self.engine.make(job["recipe"], job["params"], job["setup"], job.get("results") or [])
            meshes = {b.name: self.engine.mesh_of(b.shape, quality) for b in kit.made.bodies}
            self.made[key] = (found, values, kit, meshes)
            while len(self.made) > 24:
                self.made.popitem(last=False)
        self.made.move_to_end(key)
        return self.made[key]

    # ---- operations
    def warm(self, job):
        import cadquery  # noqa: F401
        return {}

    def view(self, job):
        """The part as the page draws it: one file with the numbers of every body, and everything written over it."""
        engine = self.engine
        found, values, kit, meshes = self.part(job)
        down = self.workshop.lay(kit, job.get("orient"))
        chunks, bodies, at = [], [], 0
        laid, _sizes, plates = self.lie(kit, meshes, down, job["setup"])
        for body in kit.made.bodies:
            v, f = meshes[body.name]
            data, sizes = engine.buffers(v, f)
            m = engine.measures(v, f)
            bodies.append({"name": body.name, "es": body.es, "en": body.en, "apart": list(body.apart), "copies": body.copies, "down": list(down[body.name]), "at": at, **sizes, **m, **laid[body.name],
                           "low": [round(float(q), 3) for q in v.min(axis=0)], "high": [round(float(q), 3) for q in v.max(axis=0)]})
            chunks.append(data)
            at += len(data)
        ghosts = []
        for shape in kit.made.ghosts:
            v, f = engine.mesh_of(shape)
            data, sizes = engine.buffers(v, f)
            ghosts.append({"at": at, **sizes})
            chunks.append(data)
            at += len(data)
        figures, _hang = self.workshop.plate(kit, meshes, down, job["setup"])
        catalog = load("catalog")
        used = {kind: dict(zip(("mm", "source"), self.fit.clearance(kind, job["setup"], job.get("results") or []))) for kind in kit.used}
        shown = catalog.shown(found, values)
        head = {"recipe": found.id, "values": dict(values), "shown": shown, "bodies": bodies, "ghosts": ghosts, "dims": [d for d in kit.made.dims if d["param"] in shown],
                "critical": kit.made.critical, "fits": used, "hardware": kit.made.hardware, "notes": kit.made.notes, "facts": kit.made.facts, "figures": figures, "plates": plates}
        blob = b"".join(chunks)
        out = Path(job["out"])
        text = json.dumps(head).encode()
        text += b" " * (-(len(text) + 4) % 4)
        out.write_bytes(len(text).to_bytes(4, "little") + text + blob)
        return {"values": dict(values), "figures": figures}

    def lie(self, kit, meshes, down, setup):
        """How everything goes on the bed: per body its turn, the shift that puts it on z = 0 round its middle, and the place of each copy."""
        laid, sizes, owners = {}, [], []
        for body in kit.made.bodies:
            turned = self.engine.rotation_down(down[body.name])
            w = meshes[body.name][0] @ turned.T
            low, high = w.min(axis=0), w.max(axis=0)
            laid[body.name] = {"turn": [round(float(q), 6) for q in turned.reshape(-1)], "shift": [-float(low[0] + high[0]) / 2, -float(low[1] + high[1]) / 2, -float(low[2])], "places": []}
            sizes += [(float(high[0] - low[0]), float(high[1] - low[1]))] * body.copies
            owners += [body.name] * body.copies
        spots = self.engine.arrange(sizes, setup["bed"])
        for owner, (plate, x, y) in zip(owners, spots):
            laid[owner]["places"].append([plate, round(x, 3), round(y, 3)])
        return laid, sizes, 1 + max(p for p, _x, _y in spots)

    def files(self, job):
        """STL of every body as it goes on the bed, the plate as 3MF, the solids as STEP and a picture."""
        engine = self.engine
        found, values, kit, meshes = self.part(job, "final")
        down = self.workshop.lay(kit, job.get("orient"))
        folder = Path(job["folder"])
        folder.mkdir(parents=True, exist_ok=True)
        title, wanted = job.get("title") or found.es, job.get("only")
        report, laid, plates = [], [], {}
        spots, _sizes, _count = self.lie(kit, meshes, down, job["setup"])
        for body in kit.made.bodies:
            v, f = meshes[body.name]
            w = v @ engine.rotation_down(down[body.name]).T + spots[body.name]["shift"]
            m = engine.measures(w, f)
            m["kernel_mm3"] = round(body.shape.Volume(), 2)
            report.append({"name": body.name, "copies": body.copies, **m})
            laid.append({"name": body.es if job.get("lang", "es") == "es" else body.en, "v": w, "f": f, "places": [], "body": body})
            for number, x, y in spots[body.name]["places"]:
                plates.setdefault(number, {}).setdefault(body.name, []).append((x, y))
        names = {}
        if not wanted or "stl" in wanted:
            for item in laid:
                name = f"{item['body'].name}.stl"
                (folder / name).write_bytes(engine.stl_bytes(item["v"], item["f"]))
                names[name] = item["name"]
        if not wanted or "3mf" in wanted:
            for number, where in plates.items():
                name = "plate.3mf" if number == 0 else f"plate-{number + 1}.3mf"
                (folder / name).write_bytes(engine.three_mf([{**item, "places": where[item["body"].name]} for item in laid if item["body"].name in where], title))
                names[name] = title
        if not wanted or "step" in wanted:
            (folder / "part.step").write_bytes(engine.step_bytes([(b.name, b.shape) for b in kit.made.bodies]))
            names["part.step"] = title
        if not wanted or "png" in wanted:
            (folder / "picture.png").write_bytes(self.picture(kit, meshes, job.get("size", 640)))
            names["picture.png"] = title
        # everything in its place of use, as one mesh: what the library and the other apps take
        if not wanted or "whole" in wanted:
            import numpy as np
            vs, fs, n = [], [], 0
            for body in kit.made.bodies:
                v, f = meshes[body.name]
                vs.append(v)
                fs.append(f + n)
                n += len(v)
            (folder / "whole.stl").write_bytes(engine.stl_bytes(np.vstack(vs), np.vstack(fs)))
            names["whole.stl"] = title
        figures, _ = self.workshop.plate(kit, meshes, down, job["setup"])
        return {"files": names, "bodies": report, "plates": len(plates), "figures": figures, "values": dict(values)}

    def picture(self, kit, meshes, size, azimuth=-58.0, elevation=27.0, clear=False):
        """A drawing of the part, open if it has a lid."""
        import io

        import numpy as np
        from PIL import Image

        t = _thumbnail()
        basis = t.camera_basis(azimuth, elevation)
        tints = [(214, 209, 200), (176, 184, 192), (196, 186, 168)]
        vs, fs, cs, n = [], [], [], 0
        for i, body in enumerate(kit.made.bodies):
            v, f = meshes[body.name]
            v = v + np.array(body.apart, float)
            shade = t.shade(v, f, t.face_normals(v, f, basis)).astype(float)
            tint = np.array(tints[i % 3], float)
            c = np.clip(shade[:, :3].mean(axis=1, keepdims=True) / 205 * tint, 0, 255)
            vs.append(v)
            fs.append(f + n)
            cs.append(c)
            n += len(v)
        v, f, c = np.vstack(vs), np.vstack(fs), np.vstack(cs).astype(np.uint8)
        pixels = t.rasterise(t.project(v, size * 2, basis=basis, margin=0.06), f, c, size * 2)
        picture = Image.fromarray(pixels, "RGBA").resize((size, size), Image.LANCZOS)
        if not clear:
            paper = Image.new("RGBA", (size, size), (38, 38, 37, 255))
            paper.alpha_composite(picture)
            picture = paper.convert("RGB")
        out = io.BytesIO()
        picture.save(out, "PNG", optimize=True)
        return out.getvalue()

    def sample(self, job):
        """The picture of a recipe for the library, with a clear background."""
        import io

        from PIL import Image

        found = load("catalog").get(job["recipe"])
        kit, meshes = self.part({"recipe": found.id, "params": found.sample, "setup": self.fit.clean_setup(None)})[2:]
        Image.open(io.BytesIO(self.picture(kit, meshes, job.get("size", 320), clear=True))).save(job["out"], "WEBP", quality=82, method=6)
        return {}

    def check(self, job):
        seen = self.workshop.check(job["recipe"], job["params"], job["setup"], job.get("results") or [], job.get("orient"), job.get("about", ""))
        field = seen.pop("_field", None)
        if field and job.get("out"):
            _found, _values, _kit, meshes = self.part(job)
            v, f = meshes[field[0]]
            Path(job["out"]).write_bytes(self.workshop.heat(field[1], field[2], v)[f.reshape(-1)].tobytes())
            seen["heat"] = {"body": field[0]}
        return seen

    def test(self, job):
        """The fit test of a zone: its files, and what it weighs."""
        engine, fit = self.engine, self.fit
        setup, results = job["setup"], job.get("results") or []
        kit = self.part(job)[2]
        zone = next((c for c in kit.made.critical if c["id"] == job["zone"]), None)
        if zone is None:
            raise LookupError(f"The part has no zone {job['zone']!r} to test")
        ladder = job.get("clearances") or fit.ladder(zone["kind"], fit.clearance(zone["kind"], setup, results)[0])
        zone, items, against = engine.fit_test(job["recipe"], job["params"], setup, results, job["zone"], ladder, job.get("orient"))
        laid, parts, sizes = [], [], []
        for name, shape, value in [*items, *([("base", against, None)] if against is not None else [])]:
            v, f = engine.mesh_of(shape, "final")
            m = engine.measures(v, f)
            laid.append({"name": name, "v": v, "f": f, "places": [], "clearance": value, "closed": m["closed"]})
            sizes.append((m["size_mm"][0], m["size_mm"][1]))
            o = engine.overhang(v, f, (0, 0, -1), setup["layer"])
            parts.append({"volume_mm3": m["volume_mm3"], "side_mm2": o["side_mm2"], "flat_mm2": o["flat_mm2"], "height": m["size_mm"][2], "copies": 1, "support_mm3": o["support_mm3"]})
        for item, (_plate, x, y) in zip(laid, engine.arrange(sizes, setup["bed"], 4.0)):
            item["places"] = [(x, y)]
        folder = Path(job["folder"])
        folder.mkdir(parents=True, exist_ok=True)
        import numpy as np
        moved = [(i["v"] + [i["places"][0][0], i["places"][0][1], 0], i["f"]) for i in laid]
        counts = np.cumsum([0] + [len(v) for v, _ in moved])
        v, f = np.vstack([m[0] for m in moved]), np.vstack([m[1] + n for m, n in zip(moved, counts)])
        (folder / "test.stl").write_bytes(engine.stl_bytes(v, f))
        (folder / "test.3mf").write_bytes(engine.three_mf(laid, zone["es"]))
        data, sizes_ = engine.buffers(v, f)
        head = json.dumps({"bodies": [{"name": "test", "at": 0, **sizes_, "low": [float(q) for q in v.min(axis=0)], "high": [float(q) for q in v.max(axis=0)], "apart": [0, 0, 0], "copies": 1, **engine.measures(v, f)}], "ghosts": [], "dims": []}).encode()
        head += b" " * (-(len(head) + 4) % 4)
        (folder / "test.bin").write_bytes(len(head).to_bytes(4, "little") + head + data)
        return {"zone": zone["id"], "kind": zone["kind"], "es": zone["es"], "en": zone["en"], "samples": [{"mark": name, "clearance": value} for name, _s, value in items], "against": against is not None,
                "closed": all(i["closed"] for i in laid), "figures": engine.estimate(parts, setup)}


def _thumbnail():
    """The renderer of the library when this runs inside the studio."""
    import importlib

    return importlib.import_module("vulcan.thumbnail")


def main():
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")  # the kernel writes to stdout on its own: it goes to stderr
    os.dup2(2, 1)
    shop = Shop()
    kit = load("kit")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        job, started = json.loads(line), time.time()
        try:
            answer = {"ok": True, "result": getattr(shop, job["op"])(job)}
        except kit.PieceError as error:
            answer = {"ok": False, "kind": "piece", "es": error.es, "en": error.en, "param": error.param}
        except (ValueError, LookupError) as error:
            answer = {"ok": False, "kind": "value", "es": str(error), "en": str(error)}
        except Exception as error:  # noqa: BLE001 - a failure of one part must not take the kernel away from the next
            traceback.print_exc()
            answer = {"ok": False, "kind": "error", "es": f"El motor CAD ha fallado: {type(error).__name__}", "en": f"The CAD kernel failed: {type(error).__name__}"}
        answer["ms"] = round((time.time() - started) * 1000)
        answers.write(json.dumps(answer) + "\n")
        answers.flush()


if __name__ == "__main__":
    main()
