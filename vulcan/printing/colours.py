"""The colours painted or assigned inside a 3MF, with the share of the surface and the heights where each one shows.

Reads the dialects the family and the usual slicers write: triangle painting (``paint_color`` / ``mmu_segmentation``),
one filament per body (Bambu, Orca and Prusa settings files) and the colour groups and base materials of the standard."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import numpy as np

_HEX = re.compile(r"#[0-9a-fA-F]{6}")
MAX_BYTES = 900_000_000


def _tag(element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _attribute(element, name: str) -> str | None:
    """An attribute by its local name, whatever its namespace."""
    value = element.get(name)
    if value is not None:
        return value
    return next((v for k, v in element.attrib.items() if k.rsplit("}", 1)[-1] == name), None)


def painted(code: str) -> dict[int, float]:
    """The filaments of a painted triangle and the part of it each one covers. Codes are read from the last digit, four bits
    at a time: the low two say into how many it was split, the high two the filament (3: it is in the next digit)."""
    digits = [int(c, 16) for c in reversed(code)]
    out: dict[int, float] = {}
    at = 0

    def read(share: float) -> None:
        nonlocal at
        if at >= len(digits):
            return
        value = digits[at]
        at += 1
        sides = value & 3
        if sides:
            for _ in range(sides + 1):
                read(share / (sides + 1))
            return
        state = value >> 2
        if state == 3:
            state = 0
            while at < len(digits) and digits[at] == 15:
                state += 15
                at += 1
            state += 3 + (digits[at] if at < len(digits) else 0)
            at += 1
        out[state] = out.get(state, 0.0) + share

    read(1.0)
    return out


def _matrix(text: str | None) -> np.ndarray:
    out = np.eye(4)
    if text:
        values = [float(v) for v in text.split()]
        if len(values) == 12:
            out[:3, :3] = np.array(values[:9]).reshape(3, 3).T
            out[:3, 3] = values[9:]
    return out


def _bodies(archive: zipfile.ZipFile) -> dict[int | str, int]:
    """Object (or part) id -> filament, from the settings files of the slicers."""
    names, out = set(archive.namelist()), {}
    if "Metadata/model_settings.config" in names:
        for obj in ET.fromstring(archive.read("Metadata/model_settings.config")).iter("object"):
            base = next((m.get("value") for m in obj.findall("metadata") if m.get("key") == "extruder"), None)
            if base and base.isdigit():
                out[obj.get("id")] = int(base)
            for part in obj.iter("part"):
                own = next((m.get("value") for m in part.findall("metadata") if m.get("key") == "extruder"), base)
                if own and own.isdigit():
                    out[f"part:{part.get('id')}"] = int(own)
    if "Metadata/Slic3r_PE_model.config" in names:
        for obj in ET.fromstring(archive.read("Metadata/Slic3r_PE_model.config")).iter("object"):
            for volume in obj.iter("volume"):
                own = next((m.get("value") for m in volume.findall("metadata") if m.get("key") == "extruder"), None)
                if own and own.isdigit():
                    out[f"range:{obj.get('id')}:{volume.get('firstid')}:{volume.get('lastid')}"] = int(own)
    return out


def _palette(archive: zipfile.ZipFile) -> list[str]:
    """The filament colours the file was saved with, in slot order."""
    names = set(archive.namelist())
    if "Metadata/project_settings.config" in names:
        try:
            values = json.loads(archive.read("Metadata/project_settings.config")).get("filament_colour") or []
        except ValueError:
            values = []
        return [m[0].lower() if (m := _HEX.search(str(v))) else "#c8c8c8" for v in values]
    if "Metadata/Slic3r_PE.config" in names:
        text = archive.read("Metadata/Slic3r_PE.config").decode("utf-8", "replace")
        for key in ("extruder_colour", "filament_colour"):
            line = re.search(rf"^; {key} = (.*)$", text, re.M)
            if line:
                found = [m[0].lower() if (m := _HEX.search(v)) else "" for v in line[1].split(";")]
                if any(found):
                    return [v or "#c8c8c8" for v in found]
    return []


def read(path: Path) -> list[dict[str, Any]]:
    """``[{slot, colour, share, z0, z1}]`` (heights in mm over the lowest point); empty when the file says nothing of colour."""
    path = Path(path)
    if path.suffix.lower() != ".3mf":
        return []
    try:
        with zipfile.ZipFile(path) as archive:
            if sum(i.file_size for i in archive.infolist()) > MAX_BYTES:
                return []
            return _read(archive)
    except (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError, OSError):
        return []


def _parse(archive: zipfile.ZipFile):
    """Every mesh of the build in place: ``(points, faces, paints, filament per face, groups)``, and the scale to millimetres."""
    bodies = _bodies(archive)
    meshes: dict[tuple[str, str], tuple] = {}
    parts: dict[tuple[str, str], list] = {}
    builds: list[tuple[str, str, np.ndarray]] = []
    groups: dict[tuple[str, str], list[str]] = {}
    named: dict[int, str] = {}
    scale = 1.0
    main = "3D/3dmodel.model"
    for member in [n for n in archive.namelist() if n.lower().endswith(".model")]:
        with archive.open(member) as stream:
            vertices: list = []
            triangles: list = []
            paints: list = []
            current: tuple = (None, None, None)
            for event, element in ET.iterparse(stream, events=("start", "end")):
                tag = _tag(element)
                if event == "start":
                    if tag == "model" and member == main:
                        scale = {"micron": 0.001, "centimeter": 10.0, "inch": 25.4, "foot": 304.8, "meter": 1000.0}.get(element.get("unit") or "", 1.0)
                    elif tag == "object":
                        current = (element.get("id"), element.get("pid"), element.get("pindex"))
                        vertices, triangles, paints = [], [], []
                    continue
                if tag == "vertex":
                    vertices.append((float(element.get("x")), float(element.get("y")), float(element.get("z"))))
                    element.clear()
                elif tag == "triangle":
                    triangles.append((int(element.get("v1")), int(element.get("v2")), int(element.get("v3"))))
                    paint = _attribute(element, "paint_color") or _attribute(element, "mmu_segmentation")
                    pid = element.get("pid") or current[1]
                    paints.append(("p", paint) if paint else ("g", pid, int(element.get("p1") or current[2] or 0)) if pid else None)
                    element.clear()
                elif tag in ("vertices", "triangles"):
                    element.clear()
                elif tag == "component":
                    where = (_attribute(element, "path") or "/" + member).lstrip("/")
                    parts.setdefault((member, current[0]), []).append((where, element.get("objectid"), _matrix(element.get("transform"))))
                elif tag == "object":
                    if triangles:
                        meshes[(member, current[0])] = (np.array(vertices), np.array(triangles), paints)
                    element.clear()
                elif tag == "base":
                    groups.setdefault((member, "open"), []).append((element.get("displaycolor") or "#c8c8c8")[:7].lower())
                elif tag == "color":
                    groups.setdefault((member, "open"), []).append((element.get("color") or "#c8c8c8")[:7].lower())
                elif tag in ("basematerials", "colorgroup"):
                    groups[(member, element.get("id"))] = groups.pop((member, "open"), [])
                elif tag == "item" and member == main:
                    builds.append((_attribute(element, "path") or main, element.get("objectid"), _matrix(element.get("transform"))))
                elif tag == "metadata" and element.get("name") == "nikias:PaintedSlots":
                    try:
                        named = {int(row["slot"]): str(row["colour"]).lower() for row in json.loads(element.text or "[]")}
                    except (ValueError, KeyError, TypeError):
                        named = {}
    placed: list[tuple] = []

    def visit(member: str, ident: str, matrix: np.ndarray, inherited: int | None, depth: int = 0) -> None:
        own = bodies.get(ident) if member == main else None
        for where, child, inner in parts.get((member, ident), []) if depth < 8 else []:
            visit(where, child, matrix @ inner, bodies.get(f"part:{child}", own or inherited), depth + 1)
        mesh = meshes.get((member, ident))
        if mesh is None:
            return
        base = np.full(len(mesh[1]), own or inherited or 1, dtype=int)
        for key, slot in bodies.items():
            if isinstance(key, str) and key.startswith(f"range:{ident}:") and member == main:
                first, last = (int(v) for v in key.split(":")[2:])
                base[first:last + 1] = slot
        placed.append((mesh[0] @ matrix[:3, :3].T + matrix[:3, 3], mesh[1], mesh[2], base, member))

    for member, ident, matrix in builds:
        visit(member.lstrip("/"), ident, matrix, None)
    return placed, groups, named, scale


def _read(archive: zipfile.ZipFile) -> list[dict[str, Any]]:
    palette = _palette(archive)
    placed, groups, named, scale = _parse(archive)
    if not placed:
        return []
    low = min(float(p[0][:, 2].min()) for p in placed)
    totals: dict[Any, list[float]] = {}

    def add(key, area: float, z0: float, z1: float) -> None:
        row = totals.setdefault(key, [0.0, np.inf, -np.inf])
        row[0] += area
        row[1], row[2] = min(row[1], z0), max(row[2], z1)

    for points, faces, paints, base, member in placed:
        corners = points[faces]
        areas = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) / 2
        lows, highs = corners[:, :, 2].min(axis=1), corners[:, :, 2].max(axis=1)
        plain = np.array([p is None for p in paints])
        for slot in np.unique(base[plain]).tolist() if plain.any() else []:
            chosen = plain & (base == slot)
            add(slot, float(areas[chosen].sum()), float(lows[chosen].min()), float(highs[chosen].max()))
        for i in np.flatnonzero(~plain).tolist():
            kind = paints[i]
            if kind[0] == "p":
                for slot, part in painted(kind[1]).items():
                    add(slot or int(base[i]), float(areas[i]) * part, float(lows[i]), float(highs[i]))
            else:
                table = groups.get((member, kind[1])) or []
                add(("c", table[kind[2]]) if kind[2] < len(table) else int(base[i]), float(areas[i]), float(lows[i]), float(highs[i]))
    if not totals:
        return []
    whole = sum(row[0] for row in totals.values()) or 1.0
    explicit = bool(palette or named or any(isinstance(k, tuple) for k in totals))
    if len(totals) == 1 and not explicit:
        return []
    out = []
    order = sorted(totals.items(), key=lambda kv: (1, 0, kv[0][1]) if isinstance(kv[0], tuple) else (0, kv[0], ""))
    for n, (key, row) in enumerate(order, 1):
        slot = n if isinstance(key, tuple) else int(key)
        value = key[1] if isinstance(key, tuple) else named.get(slot) or (palette[slot - 1] if slot <= len(palette) else None)
        out.append({"slot": slot, "colour": value, "share": round(row[0] / whole, 4), "z0": round((row[1] - low) * scale, 2), "z1": round((row[2] - low) * scale, 2)})
    return [row for row in out if row["share"] > 0.0005] or out[:1]


def faces(path: Path):
    """The mesh of a 3MF as a slicer needs it: points in mm, faces, a paint code or None for each, and the filament of its body.

    Faces coloured with the groups of the standard get the paint code of their colour, numbered as :func:`read` does."""
    try:
        with zipfile.ZipFile(path) as archive:
            placed, groups, _named, scale = _parse(archive)
    except (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError, OSError):
        return None
    if not placed:
        return None
    slots = {row["colour"]: row["slot"] for row in read(path)}
    points, index, codes, bases, offset = [], [], [], [], 0
    for p, f, paints, base, member in placed:
        points.append(p * scale)
        index.append(f + offset)
        offset += len(p)
        base = base.copy()
        for i, kind in enumerate(paints):
            if kind is None or kind[0] == "p":
                codes.append(kind[1] if kind else None)
                continue
            table = groups.get((member, kind[1])) or []
            slot = slots.get(table[kind[2]]) if kind[2] < len(table) else None
            codes.append(code(slot) if slot else None)
        bases.append(base)
    return np.vstack(points), np.vstack(index), codes, np.concatenate(bases)


def code(slot: int) -> str:
    """The paint code of a triangle all of one filament."""
    return f"{slot << 2:X}" if slot < 3 else f"{slot - 3:X}C"
