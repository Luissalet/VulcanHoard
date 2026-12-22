"""A bed written the way the slicer keeps its own projects: every piece where the plan put it, turned, with its filaments,
its painted triangles and its own settings, and the settings of the bed for the program to open ready to slice."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

import numpy as np

from ..hoard_link.atomic import write_bytes_atomic
from . import colours

CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PRODUCTION = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n'
MODEL_TYPE = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
TYPES = (HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
         '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="config" ContentType="text/xml"/></Types>')
RELS = (HEAD + f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="{MODEL_TYPE}"/></Relationships>')


@dataclass
class Placed:
    """One copy on the bed: its file, the corner of its turned box, the turn in degrees, and which filament of the bed each of
    its own filaments becomes."""

    name: str
    path: Path
    x: float = 0.0
    y: float = 0.0
    turn: float = 0.0
    slots: dict[int, int] = field(default_factory=dict)
    settings: dict[str, str] = field(default_factory=dict)          # in the slicer's words
    matrix: Any = None                                              # an orientation before the turn, 4×4


def repaint(code: str, slots: dict[int, int]) -> str:
    """A painted triangle with its filaments renamed. The plain triangles of a body carry no code and keep the body's."""
    digits, out, at = [int(c, 16) for c in reversed(code)], [], 0
    while at < len(digits):
        value = digits[at]
        at += 1
        if value & 3:
            out.append(value)
            continue
        state = value >> 2
        if state == 3:
            state = 3 + (digits[at] if at < len(digits) else 0)
            at += 1
        state = slots.get(state, state)
        out += [state << 2] if state < 3 else [12, state - 3]
    return "".join(f"{d:X}" for d in reversed(out))


def mesh_of(path: Path) -> tuple[np.ndarray, np.ndarray, list[str | None], np.ndarray]:
    """Points, faces, paint codes and the filament of the body each face belongs to."""
    from ..geometry import _load

    path = Path(path)
    if path.suffix.lower() == ".3mf":
        found = colours.faces(path)
        if found is not None:
            return found
    mesh = _load(path)
    faces = np.asarray(mesh.faces)
    return np.asarray(mesh.vertices, dtype=float), faces, [None] * len(faces), np.ones(len(faces), dtype=int)


def _turned(points: np.ndarray, piece: Placed) -> np.ndarray:
    if piece.matrix is not None:
        m = np.asarray(piece.matrix, dtype=float).reshape(4, 4)
        points = points @ m[:3, :3].T + m[:3, 3]
    angle = np.radians(piece.turn)
    spin = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    out = points.copy()
    out[:, :2] = points[:, :2] @ spin.T
    return out - out.min(axis=0) + [piece.x, piece.y, 0.0]


def _xml(points: np.ndarray, faces: np.ndarray, paints: list[str | None], attribute: str) -> str:
    vertices = "".join('<vertex x="%.6g" y="%.6g" z="%.6g"/>' % tuple(p) for p in points.tolist())
    triangles = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"' + (f' {attribute}="{paint}"/>' if paint else "/>") for (a, b, c), paint in zip(faces.tolist(), paints))
    return f"<mesh><vertices>{vertices}</vertices><triangles>{triangles}</triangles></mesh>"


def _bodies(piece: Placed):
    points, faces, paints, base = mesh_of(piece.path)
    points = _turned(points, piece)
    for slot in sorted(set(base.tolist())):
        chosen = np.flatnonzero(base == slot)
        used, index = np.unique(faces[chosen], return_inverse=True)
        yield (piece.slots.get(slot, slot if not piece.slots else min(piece.slots.values())), points[used], index.reshape(-1, 3),
               [repaint(paints[i], piece.slots) if paints[i] else None for i in chosen])


def _meta(name: str, value: str) -> str:
    return f"<metadata name={quoteattr(name)}>{escape(value)}</metadata>\n"


def orca(pieces: list[Placed], title: str, project: dict[str, Any] | None = None, app: str = "BambuStudio-2.3.1", bodies=None) -> dict[str, str]:
    """The project of OrcaSlicer and Bambu Studio. ``project`` is every setting of the bed, so nothing has to be chosen.
    ``bodies`` gives the bodies of a piece that is not in a file yet."""
    head = f'<model unit="millimeter" xml:lang="en-US" xmlns="{CORE}" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" xmlns:p="{PRODUCTION}" requiredextensions="p">\n'
    files, tops, items, settings, instances, assembly, rels, ident = {}, "", "", "", "", "", "", 0
    loaded = [(piece, list((bodies or _bodies)(piece))) for piece in pieces]
    first = sum(len(bodies) for _, bodies in loaded) + 1
    for n, (piece, bodies) in enumerate(loaded, 1):
        top, member, meshes, components = first + n - 1, f"3D/Objects/object_{n}.model", "", ""
        low = np.min([b[1].min(axis=0) for b in bodies], axis=0)
        high = np.max([b[1].max(axis=0) for b in bodies], axis=0)
        middle = (low + high) / 2                                  # these programs keep every object around its own centre
        place = f"1 0 0 0 1 0 0 0 1 {middle[0]:.6g} {middle[1]:.6g} {middle[2]:.6g}"
        settings += f'  <object id="{top}">\n    <metadata key="name" value={quoteattr(piece.name)}/>\n    <metadata key="extruder" value="{bodies[0][0]}"/>\n'
        settings += "".join(f'    <metadata key="{k}" value={quoteattr(str(v))}/>\n' for k, v in piece.settings.items())
        for slot, points, faces, paints in bodies:
            ident += 1
            meshes += f'<object id="{ident}" p:UUID="{ident:08x}-81cb-4c03-9d28-80fed5dfa1dc" type="model">{_xml(points - middle, faces, paints, "paint_color")}</object>\n'
            components += f'<component p:path="/{member}" objectid="{ident}" p:UUID="{ident:08x}-b206-40ff-9872-83e8017abed1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
            settings += (f'    <part id="{ident}" subtype="normal_part">\n      <metadata key="name" value={quoteattr(piece.name)}/>\n'
                         f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n      <metadata key="extruder" value="{slot}"/>\n    </part>\n')
        settings += "  </object>\n"
        tops += f'<object id="{top}" p:UUID="{n:08x}-61cb-4c03-9d28-80fed5dfa1dc" type="model">\n<components>\n{components}</components>\n</object>\n'
        items += f'<item objectid="{top}" p:UUID="{n:08x}-b1ec-4553-aec9-835e5b724bb4" transform="{place}" printable="1"/>\n'
        instances += (f'    <model_instance>\n      <metadata key="object_id" value="{top}"/>\n      <metadata key="instance_id" value="0"/>\n'
                      f'      <metadata key="identify_id" value="{100 + n}"/>\n    </model_instance>\n')
        assembly += f'   <assemble_item object_id="{top}" instance_id="0" transform="{place}" offset="0 0 0" />\n'
        rels += f' <Relationship Target="/{member}" Id="rel-{n}" Type="{MODEL_TYPE}"/>\n'
        files[member] = HEAD + head + _meta("BambuStudio:3mfVersion", "1") + f"<resources>\n{meshes}</resources>\n<build/>\n</model>\n"
    files["3D/3dmodel.model"] = (HEAD + head + _meta("Application", app) + _meta("BambuStudio:3mfVersion", "1") + _meta("Title", title)
                                 + f'<resources>\n{tops}</resources>\n<build p:UUID="2c7c17d8-22b5-4d84-8835-1976022ea369">\n{items}</build>\n</model>\n')
    files["3D/_rels/3dmodel.model.rels"] = HEAD + f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n{rels}</Relationships>\n'
    files["Metadata/model_settings.config"] = (HEAD + f'<config>\n{settings}  <plate>\n    <metadata key="plater_id" value="1"/>\n    <metadata key="plater_name" value=""/>\n'
                                               f'    <metadata key="locked" value="false"/>\n{instances}  </plate>\n  <assemble>\n{assembly}  </assemble>\n</config>\n')
    if project:
        files["Metadata/project_settings.config"] = json.dumps(project, indent=1, ensure_ascii=False)
    return files


def prusa(pieces: list[Placed], title: str, project: dict[str, str] | None = None, bodies=None) -> dict[str, str]:
    """The project of PrusaSlicer."""
    shapes, items, config = "", "", ""
    for n, piece in enumerate(pieces, 1):
        points, faces, paints, volumes, offset, first = [], [], [], "", 0, 0
        own = list((bodies or _bodies)(piece))
        for slot, p, f, codes in own:
            points.append(p)
            faces.append(f + offset)
            paints += codes
            volumes += (f'  <volume firstid="{first}" lastid="{first + len(f) - 1}">\n   <metadata type="volume" key="name" value={quoteattr(piece.name)}/>\n'
                        f'   <metadata type="volume" key="volume_type" value="ModelPart"/>\n   <metadata type="volume" key="extruder" value="{slot}"/>\n  </volume>\n')
            offset += len(p)
            first += len(f)
        whole = np.vstack(points)
        middle = np.append((whole.min(axis=0)[:2] + whole.max(axis=0)[:2]) / 2, 0.0)
        shapes += f'<object id="{n}" name={quoteattr(piece.name)} type="model">{_xml(whole - middle, np.vstack(faces), paints, "slic3rpe:mmu_segmentation")}</object>\n'
        items += f'<item objectid="{n}" transform="1 0 0 0 1 0 0 0 1 {middle[0]:.6g} {middle[1]:.6g} 0" printable="1"/>\n'
        config += (f' <object id="{n}" instances_count="1">\n  <metadata type="object" key="name" value={quoteattr(piece.name)}/>\n  <metadata type="object" key="extruder" value="{own[0][0]}"/>\n'
                   + "".join(f'  <metadata type="object" key="{k}" value={quoteattr(str(v))}/>\n' for k, v in piece.settings.items()) + volumes + " </object>\n")
    files = {"3D/3dmodel.model": HEAD + f'<model unit="millimeter" xml:lang="en-US" xmlns="{CORE}" xmlns:slic3rpe="http://schemas.slic3r.org/3mf/2017/06">\n' + _meta("slic3rpe:Version3mf", "1")
             + _meta("slic3rpe:MmPaintingVersion", "1") + _meta("Title", title) + _meta("Application", "Vulcan's Hoard") + f"<resources>\n{shapes}</resources>\n<build>\n{items}</build>\n</model>\n",
             "Metadata/Slic3r_PE_model.config": HEAD + f"<config>\n{config}</config>\n"}
    if project:
        files["Metadata/Slic3r_PE.config"] = "".join(f"; {k} = {v}\n" for k, v in project.items())
    return files


def write(path: Path, files: dict[str, str]) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
        archive.writestr("[Content_Types].xml", TYPES)
        archive.writestr("_rels/.rels", RELS)
        for member, text in files.items():
            archive.writestr(member, text)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes_atomic(path, buffer.getvalue())
    return path
