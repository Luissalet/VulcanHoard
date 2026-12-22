"""Product photos and a turning video of a piece, rendered by Blender in the background: from every side, up close, next to
something of a known size, in use, in several filaments, with its measures and laid out as it is printed.

``gather`` reads the files of a product and stands them up, ``plan`` decides the photos and ``shoot`` makes them."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..hoard_link import atomic, proc
from . import kinds, shape

WORKER = Path(__file__).parent / "blender" / "shoot.py"
SUFFIXES = (".stl", ".3mf", ".obj", ".glb", ".gltf")
LOOKS = ("studio", "oak", "walnut", "stone", "night")
SHOTS = ("hero", "side", "back", "detail", "use", "scale", "colors", "measures", "parts", "bed")
SIZE, VIDEO = (1600, 1200), (1080, 1080)
EXPOSURE, CONTRAST, COLOUR = 0.15, 0.22, 0.86
FILAMENTS = {"bone": ("#e6dfd0", "Hueso", "Bone white"), "white": ("#f0efeb", "Blanco", "White"), "black": ("#232427", "Negro", "Black"), "grey": ("#8b8f92", "Gris piedra", "Stone grey"),
             "terracotta": ("#b8593a", "Terracota", "Terracotta"), "sage": ("#8c9a7b", "Verde salvia", "Sage green"), "navy": ("#2c3e57", "Azul noche", "Midnight blue"),
             "mustard": ("#cf9a2b", "Mostaza", "Mustard"), "rose": ("#d4a39b", "Rosa palo", "Dusty pink"), "red": ("#a92d2a", "Rojo", "Red"), "forest": ("#2f5143", "Verde bosque", "Forest green"),
             "sky": ("#8fb2c4", "Azul claro", "Light blue")}
PALETTE = ("bone", "terracotta", "sage", "navy", "mustard")


def color_of(value: str) -> str:
    """``#rrggbb`` of a filament by its name here or as given."""
    if value in FILAMENTS:
        return FILAMENTS[value][0]
    text = str(value or "").strip().lower()
    if len(text) == 7 and text[0] == "#" and all(c in "0123456789abcdef" for c in text[1:]):
        return text
    raise ValueError(f"Unknown colour {value!r}. Use #rrggbb or one of: {', '.join(FILAMENTS)}.")


def backdrop_for(color: str) -> str:
    """The paper behind a piece: far from it in tone, near nothing in colour."""
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    light = 0.3 * r + 0.59 * g + 0.11 * b
    strength = max(r, g, b) - min(r, g, b)
    if light > 0.72:
        return "#a5a69a" if strength < 0.2 else "#8e9a9c"
    return "#ded8cc" if light > 0.3 or strength > 0.25 else "#cfcac0"


@dataclass
class Look:
    """What makes a series look like one: the same set, light, filament and marks in every piece."""
    style: str = "studio"
    colors: tuple[str, ...] = ("bone",)
    palette: tuple[str, ...] = PALETTE
    finish: str = "matte"
    layer: float = 0.2
    line: float = 0.42
    backdrop: str = ""

    @classmethod
    def of(cls, data: dict[str, Any] | None) -> "Look":
        data = {k: v for k, v in (data or {}).items() if v not in (None, "", [], ())}
        unknown = set(data) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError("Unknown look settings: " + ", ".join(sorted(unknown)))
        for key in ("colors", "palette"):
            if key in data:
                data[key] = tuple([data[key]] if isinstance(data[key], str) else data[key])
                [color_of(c) for c in data[key]]
        if data.get("style", "studio") not in LOOKS:
            raise ValueError("style: " + ", ".join(LOOKS))
        if data.get("backdrop"):
            data["backdrop"] = color_of(data["backdrop"])
        return cls(**data)


@dataclass
class Product:
    name: str
    kind: str
    parts: list[shape.Part]
    mount: str = "table"
    assembled: bool = False
    hollows: list[dict[str, float]] = field(default_factory=list)

    @property
    def points(self) -> np.ndarray:
        return np.concatenate([p.v + np.array(p.at) for p in self.parts])

    @property
    def size(self) -> list[float]:
        v = self.points
        return [round(float(x), 1) for x in v.max(axis=0) - v.min(axis=0)]


# ---------------------------------------------------------------- the piece

def _pose(kind: str, path: Path) -> str:
    """The way up of a piece that is not modelled as it is used: standing things stand and what hangs shows its front."""
    how = kinds.stance(kind)
    if kind == "phone_stand":                                               # the way up that leaves somewhere to lean
        good = [(shape.standing(part), name) for name in shape.POSES if name != "over" and shape.backrest(part := shape.load(path, name, max_faces=60_000))]
        return max(good)[1] if good else "file"
    if kind == "cable_clip":                                                # on its base, with the cable running through
        good = [(shape.standing(part), name) for name in shape.POSES if name != "over" and shape.bore(part := shape.load(path, name, max_faces=60_000))]
        return max(good)[1] if good else "file"
    if how not in ("tall", "wall"):
        return "file"
    part = shape.load(path, max_faces=60_000)
    x, y, z = part.size
    if how == "tall":
        n, area, center = shape.triangles(part.v, part.f)

        def base(axis: int, sign: int) -> float:                        # flat surface on that side, to stand on
            limit = center[:, axis].min() + 0.6 if sign < 0 else center[:, axis].max() - 0.6
            return float(area[(n[:, axis] * sign > 0.98) & ((center[:, axis] - limit) * sign > 0)].sum())
        return max((("file", base(2, -1) * z), ("front", base(1, -1) * y), ("back", base(1, 1) * y), ("left", base(0, 1) * x), ("right", base(0, -1) * x)), key=lambda c: c[1])[0]
    return "front" if z < max(x, y) * 1.2 else "file"


def gather(files: Iterable[Path], name: str = "", folder: str = "", kind: str = "", pose: str = "", spin: float = 0.0) -> Product:
    """Load the files of a product, stand them up and put them together."""
    files = [Path(p) for p in files if Path(p).suffix.lower() in SUFFIXES]
    if not files:
        raise ValueError("There is no STL, 3MF, OBJ or GLB file to photograph.")
    name = name or files[0].stem
    known = kind if kind in kinds.KINDS else kinds.guess(name, folder, [p.stem for p in files])
    pose = pose if pose in shape.POSES else _pose(known, files[0])
    parts = [shape.load(p, pose, spin) for p in files[:12]]
    main = max(parts, key=lambda p: float(np.prod(np.maximum(p.size, 1))))
    hollows = shape.pockets(main)
    if not kind:
        known = kinds.by_shape(known, main.size, hollows)
    product = Product(name, known, parts, "wall" if kinds.stance(known) == "wall" else "table", hollows=hollows)
    if len(parts) > 1:
        _together(product, main)
    v = product.points
    middle = np.array([(v[:, 0].max() + v[:, 0].min()) / 2, (v[:, 1].max() + v[:, 1].min()) / 2, v[:, 2].min()])
    if product.mount == "wall":
        middle = np.array([middle[0], v[:, 1].max(), (v[:, 2].max() + v[:, 2].min()) / 2])       # its back on the wall
    for part in parts:
        part.at = tuple(float(a) for a in np.array(part.at) - middle)
    return product


def _together(product: Product, main: shape.Part) -> None:
    """A lid on its box, a saucer under its pot; anything else side by side."""
    lids = [p for p in product.parts if p is not main and set(kinds.words(p.name)) & kinds.LID]
    under = [p for p in product.parts if p is not main and set(kinds.words(p.name)) & kinds.UNDER]
    if len(product.parts) == 2 and (lids or under):
        product.assembled = True
        if lids:
            lid = lids[0]
            other = shape.Part(lid.path, lid.name, shape.rest(lid.v * np.array([1, -1, -1])), lid.f, lid.bed, np.diag([1.0, -1.0, -1.0]) @ lid.turn)
            here, there = shape.on_top(main, lid) + lid.size[2], shape.on_top(main, other) + other.size[2]
            chosen = other if there < here - 0.3 else lid                                          # printed upside down more often than not
            lid.v, lid.turn = chosen.v, chosen.turn
            lid.at = (0.0, 0.0, shape.on_top(main, lid))
        else:
            main.at = (0.0, 0.0, shape.on_top(under[0], main))
        return
    for part, (x, y) in zip(product.parts, shape.row([p.size for p in product.parts])):
        part.at = (x, y, 0.0)


# ---------------------------------------------------------------- which photos

def compare_with(size: list[float]) -> str:
    """The everyday thing that says best how big a piece is."""
    longest = max(size)
    return "coin" if longest < 40 else "battery" if longest < 88 else "pencil" if longest < 170 else "mug" if longest < 260 else "book"


def _use(product: Product) -> dict[str, Any] | None:
    """The set for the use of the piece and the places in it, or None when its shape does not fit."""
    scene = kinds.scene(product.kind)
    main = max(product.parts, key=lambda p: float(np.prod(np.maximum(p.size, 1))))
    shift = np.array(main.at)

    def moved(place: dict[str, float], keys: tuple[str, ...] = ("floor", "top")) -> dict[str, float]:
        return {**place, "x": place["x"] + shift[0], "y": place["y"] + shift[1], **{k: place[k] + shift[2] for k in keys if k in place}}

    if not scene:
        return None
    if scene in ("planter", "candle", "fill"):
        good = [p for p in product.hollows if p["r"] > (16 if scene != "fill" else 8)]
        if not good or (product.assembled and scene == "fill"):
            return {"scene": "desk"}
        return {"scene": scene, "place": moved(good[0])}
    if scene == "pens":
        return {"scene": scene, "places": [moved(p) for p in product.hollows]} if product.hollows else {"scene": "desk"}
    if scene == "coaster":
        top = shape.plateau(main)
        return {"scene": scene, "place": moved(top, ("z",))} if top else {"scene": "desk"}
    if scene == "phone":
        lean = shape.backrest(main)
        return {"scene": scene, "place": {**lean, "foot": [a + b for a, b in zip(lean["foot"], shift.tolist())]}} if lean else {"scene": "desk"}
    if scene == "cable":
        ring = shape.bore(main)
        return {"scene": scene, "place": {"x": ring["x"] + shift[0], "z": ring["z"] + shift[2], "r": ring["r"]}} if ring else {"scene": "desk"}
    if scene == "headphones":
        return {"scene": scene, "place": moved(shape.saddle(main), ("z",))}
    if scene == "hook":
        return {"scene": scene, "place": moved(shape.tip(main), ("z",))}
    return {"scene": scene}


def plan(product: Product, look: Look, want: Iterable[str] = (), spin_frames: int = 0, size: tuple[int, int] = SIZE, samples: int = 64) -> list[dict[str, Any]]:
    """The photos that say something about this piece, the cover first."""
    wide, deep, tall = product.size
    flat = tall / max(wide, deep, 1e-6)
    wall = product.mount == "wall"
    el = 8 if wall else 44 if flat < 0.12 else 32 if flat < 0.35 else 22 if flat < 0.9 else 13
    want = [w for w in (want or SHOTS)]
    unknown = [w for w in want if w not in (*SHOTS, "spin")]
    if unknown:
        raise ValueError(f"Unknown photo(s) {', '.join(unknown)}. Use: {', '.join((*SHOTS, 'spin'))}.")
    side = 28 if product.kind != "phone_stand" else 34
    shots: list[dict[str, Any]] = []
    whole = np.concatenate([p.v + np.array(p.at) for p in product.parts])
    offsets, faces = 0, []
    for p in product.parts:
        faces.append(p.f + offsets)
        offsets += len(p.v)
    turned = shape.is_round(shape.sample(whole, np.concatenate(faces), 40_000)[0])       # the same from every side: seen from above instead
    for name in want:
        if name == "hero":
            shots.append({"id": "hero", "kind": "view", "az": -side, "el": el})
        elif name == "side":
            shots.append({"id": "side", "kind": "view", "az": side + (24 if not turned else 0), "el": max(6, el - 6) if flat >= 0.12 and not turned else 26 if flat < 0.12 else 58})
        elif name == "back" and not wall and flat >= 0.12 and not turned:
            shots.append({"id": "back", "kind": "view", "az": 180 - side, "el": el + 4})
        elif name == "detail":
            for i, spot in enumerate(shape.closeups(whole, np.concatenate(faces), 2, 0.0 if wall else -side)):
                shots.append({"id": f"detail-{i + 1}", "kind": "detail", **spot})
        elif name == "use":
            use = _use(product)
            if use:
                shots.append({"id": "use", "kind": "use", **use})
        elif name == "scale" and not wall:
            shots.append({"id": "scale", "kind": "scale", "az": -14, "el": max(18, min(el, 34)), "object": compare_with(product.size)})
        elif name == "colors" and not wall and len(look.palette) > 1:
            shots.append({"id": "colors", "kind": "colors", "az": -16, "el": max(18, min(el + 4, 44)), "tones": [color_of(c) for c in look.palette[:6]]})
        elif name == "measures":
            shots.append({"id": "measures", "kind": "measures", "az": 20 if wall else -32, "el": 14 if wall else max(24, min(el, 36))})
        elif name == "parts" and len(product.parts) > 1:
            places = shape.tidy([(float(p.bed[:, 0].max() * 2), float(p.bed[:, 1].max() * 2)) for p in product.parts])
            shots.append({"id": "parts", "kind": "parts", "az": 0, "el": 56, "places": _printed(product, places)})
        elif name == "spin" and not wall and spin_frames:
            shots.append({"id": "spin", "kind": "spin", "az": 0, "el": max(10, min(el, 30)), "frames": spin_frames, "size": [int(min(VIDEO[0], size[1])) // 2 * 2] * 2, "samples": max(12, samples // 3)})
    return shots


def _printed(product: Product, places: list[tuple[float, float]]) -> list[dict[str, Any]]:
    return [{"part": i, "at": [x, y, 0.0], "size": [float(v) for v in p.size]} for i, (p, (x, y)) in enumerate(zip(product.parts, places))]


# ---------------------------------------------------------------- the session

def write_part(folder: Path, part: shape.Part) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    part.v.astype("<f4").tofile(folder / "co.f32")
    part.bed.astype("<f4").tofile(folder / "print.f32")
    part.f.astype("<i4").tofile(folder / "tri.i32")


def recipe(product: Product, look: Look, shots: list[dict[str, Any]], samples: int, size: tuple[int, int]) -> str:
    """The same piece with the same look gives the same photos: their key."""
    digest = hashlib.sha256()
    for part in product.parts:
        for block in (part.v, part.f):
            digest.update(np.ascontiguousarray(block).tobytes())
        digest.update(repr(part.at).encode())
    digest.update(json.dumps([look.__dict__, samples, size, WORKER.stat().st_size], sort_keys=True, default=list).encode())
    return digest.hexdigest()[:16]


def spec_of(product: Product, look: Look, shots: list[dict[str, Any]], work: Path, samples: int, size: tuple[int, int], device: str, threads: int = 0) -> dict[str, Any]:
    parts = []
    for i, part in enumerate(product.parts):
        write_part(work / f"part{i}", part)
        parts.append({"dir": str(work / f"part{i}"), "name": part.name[:60], "up": [float(x) for x in part.turn @ np.array([0.0, 0.0, 1.0])]})
    v = product.points
    paper = look.backdrop or (backdrop_for(color_of(look.colors[0])) if look.style == "studio" else "")
    screws = [{**h, "x": h["x"] + p.at[0], "y": h["y"] + p.at[1], "z": h["z"] + p.at[2]} for p in product.parts for h in shape.screw_holes(p)] if product.mount == "wall" else []
    return {"work": str(work), "size": list(size), "samples": samples, "device": device, "threads": threads, "screws": screws, "denoiser": os.environ.get("VULCAN_DENOISER", ""), "style": look.style, "backdrop": paper,
            "finish": look.finish, "layer": look.layer, "line": look.line, "mount": product.mount, "parts": parts, "colors": [color_of(c) for c in look.colors],
            "layout": [{"part": i, "at": [float(x) for x in p.at]} for i, p in enumerate(product.parts)], "hull": shape.outline(v).round(3).tolist(),
            "bounds": [v.min(axis=0).round(3).tolist(), v.max(axis=0).round(3).tolist()], "shots": shots}


def shoot(product: Product, look: Look, out: Path, *, shots: list[dict[str, Any]], blender: str, samples: int = 64, size: tuple[int, int] = SIZE, device: str = "cpu", threads: int = 0,
          fps: int = 24, on_step: Callable[[dict[str, Any]], None] | None = None, cancel: threading.Event | None = None) -> dict[str, Any]:
    """Make the photos in ``out`` as JPEG, and the video as MP4; one Blender process for all. What was already there is kept."""
    out.mkdir(parents=True, exist_ok=True)
    said: dict[str, dict[str, Any]] = {}
    session: dict[str, Any] = {}
    tail: list[str] = []
    done = [s["id"] for s in shots if (out / f"{s['id']}{'.mp4' if s['kind'] == 'spin' else '.jpg'}").is_file()]
    todo = [dict(s) for s in shots if s["id"] not in done]
    if todo:
        with tempfile.TemporaryDirectory(prefix="photo-", dir=out) as tmp:
            work, sizes = Path(tmp), {s["id"]: s.get("size") or size for s in todo}
            for shot in todo:
                shot["out"] = str(work / (shot["id"] if shot["kind"] == "spin" else shot["id"] + ".f32"))
                if shot["kind"] == "spin":
                    (work / shot["id"]).mkdir()
            (work / "spec.json").write_text(json.dumps(spec_of(product, look, todo, work, samples, size, device, threads)), encoding="utf-8")

            def line(text: str) -> None:
                word, _, rest = text.partition(" ")
                if word not in ("SHOT", "FRAME", "SESSION"):
                    tail.append(text)
                    del tail[:-30]
                    return
                data = json.loads(rest)
                if word == "SESSION":
                    session.update(data)
                    return
                if word == "FRAME":
                    raw = work / data["id"] / f"{data['frame'] - 1:04d}.f32"
                    develop(raw, tuple(sizes[data["id"]]), 0.0).save(raw.with_suffix(".png"), compress_level=1)
                    raw.unlink()
                if word == "SHOT":
                    said[data["id"]] = data
                    if data["ok"] and data["id"] != "spin":
                        raw = work / f"{data['id']}.f32"
                        try:
                            finish(develop(raw, tuple(sizes[data["id"]]), data.get("exposure") or 0.0), out / f"{data['id']}.jpg", product, data.get("points"))
                        except Exception as error:  # noqa: BLE001 - said with the rest instead of a photo that is simply not there
                            data |= {"ok": False, "error": f"{type(error).__name__}: {error}"[:400]}
                        raw.unlink(missing_ok=True)
                if on_step:
                    on_step(data)

            proc.run_streaming([blender, "-b", "--factory-startup", "--python-exit-code", "3", "--python", str(WORKER), "--", str(work / "spec.json")], line, env=proc.build_env(), cancel=cancel)
            if said.get("spin", {}).get("ok"):
                video(work / "spin", out / "spin.mp4", fps)
    failed = {k: v.get("error", "") for k, v in said.items() if not v.get("ok")}
    if todo and not session:
        why = next((t.strip() for t in reversed(tail) if re.match(r"\w*(Error|Exception|Interrupt)\b", t.strip()) and not t.startswith("Error: script")), "") or " / ".join(t for t in tail[-4:] if t.strip())
        raise RuntimeError("Blender stopped before the end: " + why[-300:])
    made = [{"id": s["id"], "kind": s["kind"], "path": str(p), "seconds": said.get(s["id"], {}).get("seconds")} for s in shots
            if (p := out / f"{s['id']}{'.mp4' if s['kind'] == 'spin' else '.jpg'}").is_file()]
    return {"folder": str(out), "photos": made, "failed": failed, "session": session, "kept": done}


# ---------------------------------------------------------------- after the render

def _font(size: int) -> Any:
    return ImageFont.load_default(size)


def develop(raw: Path, size: tuple[int, int], exposure: float = 0.0, seed: int = 0) -> Image.Image:
    """From the light of the scene to a picture: the colour of the filament stays what it is, the highlights roll off as in a
    camera (Khronos PBR neutral curve), with a little contrast and the faint grain of a sensor."""
    light = np.fromfile(raw, dtype="<f4").reshape(size[1], size[0], 3)[::-1]
    light = np.maximum(light * 2.0 ** (exposure + EXPOSURE), 0.0)
    y, x = np.mgrid[-1:1:size[1] * 1j, -1:1:size[0] * 1j]
    light = light * (1.0 - 0.09 * np.clip((x * x + y * y) / 2, 0, 1) ** 1.5)[..., None].astype(np.float32)
    low = light.min(axis=2, keepdims=True)
    light = light - np.where(low < 0.08, low - 6.25 * low * low, 0.04)
    peak = np.maximum(light.max(axis=2, keepdims=True), 1e-6)
    start, room = 0.76, 0.24
    top = 1.0 - room * room / (peak + room - start)
    squeezed = light * top / peak
    fade = 1.0 - 1.0 / (0.15 * (peak - top) + 1.0)
    light = np.maximum(np.where(peak < start, light, squeezed * (1 - fade) + top * fade), 0.0)
    shown = np.where(light <= 0.0031308, light * 12.92, 1.055 * np.power(np.maximum(light, 1e-9), 1 / 2.4) - 0.055)
    grey = (shown @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32))[..., None]
    deep = grey + CONTRAST * (grey - 0.5) * grey * (1 - grey) * 4
    shown = deep + (shown - grey) * COLOUR              # contrast in the light alone: in the colour it would change the filament
    grain = np.random.default_rng(seed).normal(0.0, 0.0038, shown.shape[:2]).astype(np.float32)
    return Image.fromarray((np.clip(shown + grain[..., None], 0, 1) * 255 + 0.5).astype(np.uint8))


def finish(image: Image.Image, target: Path, product: Product, points: dict[str, list[float]] | None) -> None:
    """The last hand on a photo: the measures when it carries them, and JPEG with full colour."""
    if points:
        measures(image, points, product.size)
    tmp = target.with_suffix(".part")
    image.save(tmp, "JPEG", quality=93, subsampling=0, optimize=True)
    atomic.replace_with_retry(tmp, target)


def millimetres(value: float) -> str:
    return f"{value:.0f} mm" if value >= 20 or abs(value - round(value)) < 0.05 else f"{value:.1f} mm"


def measures(image: Image.Image, points: dict[str, list[float]], size: list[float]) -> None:
    """Width, depth and height along the edges of the piece that the camera sees nearest."""
    scale = 3
    sheet = Image.new("RGBA", (image.width * scale, image.height * scale), (0, 0, 0, 0))
    draw, ink, font = ImageDraw.Draw(sheet), (38, 40, 44, 255), _font(int(image.height * 0.034 * scale))
    p = {k: np.array(v, dtype=float) * scale for k, v in points.items()}
    middle = np.mean(list(p.values()), axis=0)
    lowest = max(("000", "100", "010", "110"), key=lambda k: p[k][1])          # the corner on the table nearest to the camera
    i, j = lowest[0], lowest[1]
    other = {"0": "1", "1": "0"}
    lines = [(size[0], lowest, other[i] + j + "0"), (size[1], lowest, i + other[j] + "0")]
    ends = [other[i] + j, i + other[j]]
    left = max(ends, key=lambda k: abs(p[k + "0"][0] - middle[0]))
    lines.append((size[2], left + "0", left + "1"))
    for value, a, b in lines:
        a, b = p[a], p[b]
        along = b - a
        length = float(np.linalg.norm(along))
        if length < 30:
            continue
        along /= length
        away = np.array([-along[1], along[0]])
        away = away if (a + b) / 2 @ away > middle @ away else -away
        gap, arm = image.height * 0.045 * scale, image.height * 0.012 * scale
        s, e = a + away * gap, b + away * gap
        draw.line([tuple(a + away * arm), tuple(s + away * arm)], fill=(38, 40, 44, 130), width=scale)
        draw.line([tuple(b + away * arm), tuple(e + away * arm)], fill=(38, 40, 44, 130), width=scale)
        draw.line([tuple(s), tuple(e)], fill=ink, width=2 * scale)
        for tip, way in ((s, along), (e, -along)):
            q = np.array([-way[1], way[0]])
            draw.polygon([tuple(tip), tuple(tip + way * arm * 1.3 + q * arm * 0.38), tuple(tip + way * arm * 1.3 - q * arm * 0.38)], fill=ink)
        text = millimetres(value)
        box = draw.textbbox((0, 0), text, font=font)
        w, h = box[2] - box[0], box[3] - box[1]
        spot = (s + e) / 2 + away * (abs(away[0]) * w / 2 + abs(away[1]) * h / 2 + arm * 1.9)
        draw.text((spot[0] - w / 2 - box[0], spot[1] - h / 2 - box[1]), text, font=font, fill=ink)
    small = sheet.resize(image.size, Image.LANCZOS)
    image.paste(small, (0, 0), small)


def video(frames: Path, target: Path, fps: int = 24, turns: int = 1) -> Path:
    """The frames of one turn as an MP4 that any shop and any network plays, without a jump where it starts again."""
    from ..hoard_link.media import bins

    tool = bins.find("ffmpeg")
    argv = tool.argv if getattr(tool, "argv", None) else [tool.path] if getattr(tool, "path", None) else None
    if not argv:
        raise RuntimeError("ffmpeg is missing: the frames of the video are ready but cannot be joined.")
    tmp = target.with_name(target.stem + ".part.mp4")
    proc.run([*argv, "-hide_banner", "-loglevel", "error", "-y", "-stream_loop", str(max(0, turns - 1)), "-framerate", str(fps), "-i", str(frames / "%04d.png"), "-c:v", "libx264",
              "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(tmp)], check=True, timeout=600)
    atomic.replace_with_retry(tmp, target)
    return target
