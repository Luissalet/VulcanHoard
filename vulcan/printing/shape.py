"""What the planner needs to know of a piece: its size and weight, what it covers on the bed seen from above, where it touches
the plate, how much hangs in the air and which colours show at which height."""

from __future__ import annotations

import base64
import io
import math
import re
import zlib
from pathlib import Path
from typing import Any

import numpy as np

from . import colours
from .plastics import colour

MESHES = (".stl", ".3mf", ".obj", ".glb", ".gltf", ".ply")
GCODE = (".gcode", ".gco", ".g", ".bgcode")
PIXEL = 0.5                     # millimetres of the outline
MAX_PIXELS = 1200
LINE_MM, WALLS, INFILL = 0.42, 3, 0.15


def read(path: Path) -> dict[str, Any]:
    """The facts of a mesh file, ready for JSON. ``mask`` is the shadow on the plate; ``picture`` the piece from above."""
    from ..geometry import _load, inspect_mesh

    path = Path(path)
    mesh = _load(path)
    info = inspect_mesh(mesh)
    points, faces = np.asarray(mesh.vertices, dtype=float), np.asarray(mesh.faces)
    low = points.min(axis=0)
    points = points - low
    size = points.max(axis=0)
    if max(size) > 1500 or max(size) < 1:
        raise ValueError(f"It measures {size[0]:.4g} × {size[1]:.4g} × {size[2]:.4g}: the file is not in millimetres.")
    corners = points[faces]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    area = np.linalg.norm(normal, axis=1) / 2
    nz = np.divide(normal[:, 2], 2 * area, out=np.zeros(len(area)), where=area > 0)
    if info.watertight and mesh.volume < 0:
        nz = -nz
    top = corners[:, :, 2].max(axis=1)
    down = nz < -0.7072
    contact = float(area[(nz < -0.95) & (top < 0.25)].sum())
    hanging = down & (top > 0.4)
    if hanging.any() and info.bodies > 1:                                 # a colour that lies on another hangs from nothing
        area = area * (1 - _carried(corners, area, nz, hanging))
    air = area[hanging] * -nz[hanging]
    mask, picture = _above(points, faces)
    footprint = float(mask.sum()) * _pixel(size) ** 2
    height = float(size[2])
    volume, surface = float(info.volume_cm3) * 1000, float(info.surface_cm2) * 100
    return {"size": [round(float(v), 3) for v in size], "volume": round(volume, 2), "surface": round(surface, 2), "triangles": info.triangles, "watertight": info.watertight,
            "bodies": info.bodies, "footprint": round(footprint, 1), "contact": round(contact, 1), "overhang": round(float(air.sum()), 1),
            "support_space": round(float((air * corners[hanging][:, :, 2].mean(axis=1)).sum()), 1) if hanging.any() else 0.0,
            "thickness": round(2 * volume / surface, 3) if surface else 0.0, "slender": round(height / math.sqrt(max(footprint, 1.0)), 3),
            "bands": colours.read(path), "mask": pack_mask(mask), "pixel": _pixel(size), "outline": outline(mask, _pixel(size)), "picture": picture}


def _carried(corners: np.ndarray, area: np.ndarray, nz: np.ndarray, hanging: np.ndarray) -> np.ndarray:
    """How much of each hanging face, from 0 to 1, lies on the top of another body: a map printed in colours is land on sea on base."""
    from scipy.spatial import cKDTree

    rng = np.random.default_rng(7)

    def scatter(which: np.ndarray, each: float, most: int) -> tuple[np.ndarray, np.ndarray]:
        many = np.maximum(1, np.ceil(area[which] * min(1 / each, most / max(area[which].sum(), 1e-9)))).astype(int)
        of = np.repeat(np.flatnonzero(which), many)
        u, v = rng.random(len(of)), rng.random(len(of))
        out = u + v > 1
        u[out], v[out] = 1 - u[out], 1 - v[out]
        p = corners[of]
        return of, p[:, 0] + u[:, None] * (p[:, 1] - p[:, 0]) + v[:, None] * (p[:, 2] - p[:, 0])

    up = nz > 0.5
    if not up.any():
        return np.zeros(len(area))
    _, tops = scatter(up, 0.08, 800_000)
    of, under = scatter(hanging, 0.5, 250_000)
    near, _ = cKDTree(tops).query(under, distance_upper_bound=0.5)
    return np.bincount(of, np.isfinite(near), len(area)) / np.maximum(1, np.bincount(of, minlength=len(area)))


def _pixel(size) -> float:
    return max(PIXEL, float(max(size[0], size[1])) / MAX_PIXELS)


def _above(points: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, str]:
    """The shadow (rows from the back of the bed to the front) and a small shaded picture, both seen from above."""
    from PIL import Image

    from ..thumbnail import rasterise, shade, view_basis

    size = points.max(axis=0)
    from ..thumbnail import face_normals

    light = shade(points, faces, face_normals(points, faces, view_basis("top")))

    def seen(pixel: float) -> np.ndarray:
        wide, deep = max(1, math.ceil(size[0] / pixel)), max(1, math.ceil(size[1] / pixel))
        screen = np.column_stack([points[:, 0] / pixel, deep - points[:, 1] / pixel, points[:, 2] / pixel])
        return rasterise(screen, faces, light, max(wide, deep))[:deep, :wide]

    image = seen(_pixel(size))
    mask = image[:, :, 3] > 0
    if not mask.any():
        mask[:] = True
    small = Image.fromarray(image if max(image.shape[:2]) >= 420 else seen(max(float(max(size[0], size[1])) / 480, 1e-3)))
    small.thumbnail((240, 240), Image.LANCZOS)
    out = io.BytesIO()
    small.save(out, "WEBP", quality=80)
    return mask, "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def pack_mask(mask: np.ndarray) -> str:
    return f"{mask.shape[1]}x{mask.shape[0]}:" + base64.b64encode(zlib.compress(np.packbits(mask).tobytes(), 9)).decode("ascii")


def unpack_mask(text: str) -> np.ndarray:
    size, _, data = text.partition(":")
    wide, deep = (int(v) for v in size.split("x"))
    return np.unpackbits(np.frombuffer(zlib.decompress(base64.b64decode(data)), dtype=np.uint8), count=wide * deep).reshape(deep, wide).astype(bool)


def outline(mask: np.ndarray, pixel: float, tolerance: float = 0.35) -> list[list[list[float]]]:
    """The edge of the shadow as closed lines in millimetres from the front left corner of the piece."""
    try:
        from skimage.measure import approximate_polygon, find_contours
    except ImportError:
        wide, deep = mask.shape[1] * pixel, mask.shape[0] * pixel
        return [[[0, 0], [wide, 0], [wide, deep], [0, deep]]]
    padded = np.pad(mask, 1).astype(float)
    lines = []
    for line in find_contours(padded, 0.5):
        line = approximate_polygon(line, tolerance / pixel)
        if len(line) >= 4:
            lines.append([[round(float(x - 0.5) * pixel, 2), round(float(mask.shape[0] - (y - 0.5)) * pixel, 2)] for y, x in line[:-1]])
    return sorted(lines, key=len, reverse=True)[:40]


def read_gcode(path: Path) -> dict[str, Any]:
    """A file already sliced: its time, filament and height as the slicer wrote them. It takes the whole bed."""
    from . import slicing

    found = slicing.measure(Path(path))
    if not found["seconds"]:
        raise ValueError("The G-code does not say how long it takes: slice it with OrcaSlicer, Bambu Studio or PrusaSlicer.")
    return found


def stable(facts: dict[str, Any]) -> list[dict[str, str]]:
    """What a person at the printer would say on seeing the piece, before spending filament on it."""
    size, out = facts["size"], []

    def say(code: str, es: str, en: str) -> None:
        out.append({"code": code, "es": es, "en": en})

    num = lambda v: f"{v:.0f}" if v >= 10 else f"{v:.1f}"  # noqa: E731
    if not facts["watertight"]:
        say("open_mesh", "La malla está abierta: el laminador la cerrará a su manera", "The mesh is open: the slicer will close it its own way")
    if facts["contact"] < 25 and size[2] > 3:
        say("no_base", f"Apoya {num(facts['contact'])} mm² en la cama: gírala o ponle borde".replace(".", ","), f"It rests on {num(facts['contact'])} mm² of the bed: turn it or give it a brim")
    elif facts["slender"] > 3.2 or size[2] > 9 * math.sqrt(max(facts["contact"], 1)):
        say("tall", "Es alta para lo que apoya: puede soltarse o temblar arriba", "It is tall for its base: it may come loose or wobble at the top")
    if facts["overhang"] > max(60.0, 0.06 * facts["footprint"]):
        say("overhangs", f"Tiene {num(facts['overhang'] / 100)} cm² en el aire: necesita soportes".replace(".", ","), f"It has {num(facts['overhang'] / 100)} cm² hanging in the air: it needs supports")
    if 0 < facts["thickness"] < 0.9:
        say("thin", f"Es muy fina, {facts['thickness']:.1f} mm de media".replace(".", ","), f"It is very thin, {facts['thickness']:.1f} mm on average")
    return out


def needs_support(facts: dict[str, Any]) -> bool:
    return any(w["code"] == "overhangs" for w in stable(facts))


def colour_bands(facts: dict[str, Any], wanted: list[str | None] | None) -> list[dict[str, Any]]:
    """The colours of a piece with their heights. What the person chose replaces what the file says, slot by slot; a piece of
    one colour shows it from the bottom to the top."""
    height = facts["size"][2]
    bands = [dict(b) for b in facts.get("bands") or []]
    wanted = [colour(c) for c in wanted or []]
    if not bands:
        return [{"slot": 1, "colour": wanted[0] if wanted else None, "share": 1.0, "z0": 0.0, "z1": height}]
    if len(wanted) == 1 and len(bands) > 1:                         # printed all in one colour, whatever the file says
        return [{"slot": 1, "colour": wanted[0], "share": 1.0, "z0": 0.0, "z1": height}]
    for band, value in zip(bands, wanted):
        band["colour"] = value
    return bands


def title_of(path: Path) -> str:
    from ..geometry import prettify_name

    return prettify_name(re.sub(r"\.(gcode|3mf)$", "", Path(path).stem, flags=re.I))
