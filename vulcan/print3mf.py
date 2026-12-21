"""3MF print jobs: several objects on a plate, each with its colours and its own print settings.

Settings and colours have no standard place in 3MF, so the file is written the way the slicer that will open it saves its own:

* ``prusa``: ``Metadata/Slic3r_PE_model.config`` (volumes, extruders, per-object settings) and, for a colour change by
  height, ``Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml``.
* ``bambu`` (Bambu Studio and OrcaSlicer): objects as components, ``Metadata/model_settings.config``.
* ``standard``: base materials of the core specification; any other program sees the bodies and their colours.

Only the settings the job names are written. The printer, the filament and everything else stay as the person has them."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

import numpy as np

from .hoard_link.atomic import write_bytes_atomic

CORE_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PRODUCTION_NS = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
SLIC3R_NS = "http://schemas.slic3r.org/3mf/2017/06"
BAMBU_NS = "http://schemas.bambulab.com/package/2021"
BAMBU_APP = "BambuStudio-2.3.1"      # the generator tag both slicers look for to read the object settings
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n'
CONTENT_TYPES = (HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                 '<Default Extension="config" ContentType="text/xml"/><Default Extension="xml" ContentType="text/xml"/></Types>')
MODEL_TYPE = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
RELS = (HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="{MODEL_TYPE}"/></Relationships>')
DIALECTS = ("prusa", "bambu", "standard")
DIALECT_OF = {"prusaslicer": "prusa", "bambustudio": "bambu", "orcaslicer": "bambu", "cura": "standard"}

# our name -> (PrusaSlicer, Bambu Studio / OrcaSlicer)
_KEYS = {"layer_mm": ("layer_height", "layer_height"), "walls": ("perimeters", "wall_loops"), "infill_pct": ("fill_density", "sparse_infill_density"),
         "top_layers": ("top_solid_layers", "top_shell_layers"), "bottom_layers": ("bottom_solid_layers", "bottom_shell_layers"),
         "supports": ("support_material", "enable_support"), "brim": ("brim_width", "brim_type")}


@dataclass
class Part:
    colour: int                      # index in the palette; the extruder is this + 1
    points: np.ndarray
    faces: np.ndarray
    name: str = ""


@dataclass
class Object:
    name: str
    parts: list[Part]
    at: tuple[float, float] = (0.0, 0.0)              # where its origin goes on the plate
    settings: dict[str, Any] = field(default_factory=dict)


def slicer_settings(settings: dict[str, Any], dialect: str) -> dict[str, str]:
    """The settings of a job in the words of a slicer; what it has no word for is left out."""
    if dialect not in ("prusa", "bambu"):
        return {}
    prusa, out = dialect == "prusa", {}
    for key, names in _KEYS.items():
        value = settings.get(key)
        if value is None:
            continue
        name = names[0 if prusa else 1]
        if key == "infill_pct":
            out[name] = f"{value:g}%"
        elif key == "supports":
            out[name] = "1" if value else "0"
        elif key == "brim":
            out[name] = ("3" if value else "0") if prusa else ("outer_only" if value else "no_brim")
        else:
            out[name] = f"{value:g}"
    return out


def _mesh(points: np.ndarray, faces: np.ndarray) -> str:
    vertices = "".join('<vertex x="%.6g" y="%.6g" z="%.6g"/>' % tuple(p) for p in np.asarray(points, np.float32).tolist())
    triangles = "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(f) for f in np.asarray(faces).tolist())
    return f"<mesh><vertices>{vertices}</vertices><triangles>{triangles}</triangles></mesh>"


def _meta(name: str, value: str) -> str:
    return f"<metadata name={quoteattr(name)}>{escape(value)}</metadata>\n"


def _place(at: tuple[float, float], z: float = 0.0) -> str:
    return f"1 0 0 0 1 0 0 0 1 {at[0]:.6g} {at[1]:.6g} {z:.6g}"


def _prusa(objects: list[Object], palette: list[dict], title: str, notes: str, change: dict | None) -> dict[str, str]:
    shapes, items, config = "", "", ""
    for oid, obj in enumerate(objects, 1):
        points, faces, volumes, offset, first = [], [], "", 0, 0
        for part in obj.parts:
            points.append(part.points)
            faces.append(part.faces + offset)
            volumes += (f'  <volume firstid="{first}" lastid="{first + len(part.faces) - 1}">\n'
                        f'   <metadata type="volume" key="name" value={quoteattr(part.name or obj.name)}/>\n'
                        '   <metadata type="volume" key="volume_type" value="ModelPart"/>\n'
                        f'   <metadata type="volume" key="extruder" value="{part.colour + 1}"/>\n  </volume>\n')
            offset += len(part.points)
            first += len(part.faces)
        shapes += f'<object id="{oid}" name={quoteattr(obj.name)} type="model">{_mesh(np.vstack(points), np.vstack(faces))}</object>\n'
        items += f'<item objectid="{oid}" transform="{_place(obj.at)}" printable="1"/>\n'
        wanted = {"extruder": "1", **slicer_settings(obj.settings, "prusa")}
        config += (f' <object id="{oid}" instances_count="1">\n  <metadata type="object" key="name" value={quoteattr(obj.name)}/>\n'
                   + "".join(f'  <metadata type="object" key="{k}" value={quoteattr(v)}/>\n' for k, v in wanted.items()) + volumes + " </object>\n")
    files = {"3D/3dmodel.model": HEAD + f'<model unit="millimeter" xml:lang="en-US" xmlns="{CORE_NS}" xmlns:slic3rpe="{SLIC3R_NS}">\n'
             + _meta("slic3rpe:Version3mf", "1") + _meta("Title", title) + _meta("Description", notes) + _meta("Application", "Vulcan's Hoard")
             + f"<resources>\n{shapes}</resources>\n<build>\n{items}</build>\n</model>\n",
             "Metadata/Slic3r_PE_model.config": HEAD + f"<config>\n{config}</config>\n"}
    if change:
        files["Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml"] = (
            HEAD + f'<custom_gcodes_per_print_z>\n<code print_z="{change["z"]:.6g}" type="0" extruder="1" color="{palette[change["colour"]]["hex"].upper()}" '
            'extra="" gcode="M600"/>\n<mode value="SingleExtruder"/>\n</custom_gcodes_per_print_z>\n')
    return files


def _uuid(n: int, kind: int) -> str:
    return f"{kind:04x}{n:04x}-61cb-4c03-9d28-80fed5dfa1dc"


def _bambu(objects: list[Object], palette: list[dict], title: str, notes: str) -> dict[str, str]:
    files: dict[str, str] = {}
    head = (f'<model unit="millimeter" xml:lang="en-US" xmlns="{CORE_NS}" xmlns:BambuStudio="{BAMBU_NS}" xmlns:p="{PRODUCTION_NS}" '
            'requiredextensions="p">\n')
    pid, tops, items, settings, instances, assembly, rels = 0, "", "", "", "", "", ""
    first_top = sum(len(o.parts) for o in objects) + 1
    for n, obj in enumerate(objects, 1):
        top = first_top + n - 1
        height = max(float(p.points[:, 2].max()) for p in obj.parts)
        half = height / 2                                            # these slicers keep every mesh centred in height
        member, meshes, components = f"3D/Objects/object_{n}.model", "", ""
        wanted = slicer_settings(obj.settings, "bambu")
        settings += (f'  <object id="{top}">\n    <metadata key="name" value={quoteattr(obj.name)}/>\n    <metadata key="extruder" value="1"/>\n'
                     + "".join(f'    <metadata key="{k}" value={quoteattr(v)}/>\n' for k, v in wanted.items()))
        for part in obj.parts:
            pid += 1
            meshes += f'<object id="{pid}" p:UUID="{_uuid(pid, 1)}" type="model">{_mesh(part.points - np.array([0, 0, half]), part.faces)}</object>\n'
            components += f'<component p:path="/{member}" objectid="{pid}" p:UUID="{_uuid(pid, 3)}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
            settings += (f'    <part id="{pid}" subtype="normal_part">\n      <metadata key="name" value={quoteattr(part.name or obj.name)}/>\n'
                         '      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                         f'      <metadata key="extruder" value="{part.colour + 1}"/>\n'
                         '      <mesh_stat edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n    </part>\n')
        settings += "  </object>\n"
        tops += f'<object id="{top}" p:UUID="{_uuid(n, 0)}" type="model">\n<components>\n{components}</components>\n</object>\n'
        items += f'<item objectid="{top}" p:UUID="{_uuid(n, 4)}" transform="{_place(obj.at, half)}" printable="1"/>\n'
        instances += (f'    <model_instance>\n      <metadata key="object_id" value="{top}"/>\n      <metadata key="instance_id" value="0"/>\n    </model_instance>\n')
        assembly += f'   <assemble_item object_id="{top}" instance_id="0" transform="{_place(obj.at, half)}" offset="0 0 0" />\n'
        rels += f' <Relationship Target="/{member}" Id="rel-{n}" Type="{MODEL_TYPE}"/>\n'
        files[member] = HEAD + head + _meta("BambuStudio:3mfVersion", "1") + f"<resources>\n{meshes}</resources>\n<build/>\n</model>\n"
    files["3D/3dmodel.model"] = (HEAD + head + _meta("Application", BAMBU_APP) + _meta("BambuStudio:3mfVersion", "1") + _meta("Title", title)
                                 + _meta("Description", notes) + f'<resources>\n{tops}</resources>\n<build p:UUID="{_uuid(1, 2)}">\n{items}</build>\n</model>\n')
    files["3D/_rels/3dmodel.model.rels"] = HEAD + f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n{rels}</Relationships>\n'
    files["Metadata/model_settings.config"] = (HEAD + f'<config>\n{settings}  <plate>\n    <metadata key="plater_id" value="1"/>\n'
                                               '    <metadata key="plater_name" value=""/>\n    <metadata key="locked" value="false"/>\n'
                                               f"{instances}  </plate>\n  <assemble>\n{assembly}  </assemble>\n</config>\n")
    return files


def _standard(objects: list[Object], palette: list[dict], title: str, notes: str) -> dict[str, str]:
    base = "".join(f'<base name={quoteattr(c["name"])} displaycolor="{c["hex"].upper()}FF"/>' for c in palette)
    shapes, items, oid = "", "", 1
    for obj in objects:
        ids = []
        for part in obj.parts:
            oid += 1
            ids.append(oid)
            shapes += f'<object id="{oid}" name={quoteattr(part.name or obj.name)} type="model" pid="1" pindex="{part.colour}">{_mesh(part.points, part.faces)}</object>\n'
        oid += 1
        shapes += f'<object id="{oid}" name={quoteattr(obj.name)} type="model"><components>' + "".join(f'<component objectid="{i}"/>' for i in ids) + "</components></object>\n"
        items += f'<item objectid="{oid}" transform="{_place(obj.at)}"/>\n'
    return {"3D/3dmodel.model": HEAD + f'<model unit="millimeter" xml:lang="en-US" xmlns="{CORE_NS}">\n' + _meta("Title", title) + _meta("Description", notes)
            + _meta("Application", "Vulcan's Hoard") + f'<resources>\n<basematerials id="1">{base}</basematerials>\n{shapes}</resources>\n<build>\n{items}</build>\n</model>\n'}


def write_job(path: Path, objects: list[Object], *, title: str, dialect: str, palette: list[dict] | None = None, change: dict | None = None) -> Path:
    """``palette`` is ``[{name, hex}]``, first printed first. ``change`` is ``{z, colour}``: stop there for that filament
    (PrusaSlicer; the other dialects give each colour its own filament instead, which needs separate parts)."""
    if dialect not in DIALECTS:
        raise ValueError(f"Unknown 3MF dialect '{dialect}'.")
    if not objects or not all(o.parts for o in objects):
        raise ValueError("Nothing to print.")
    palette = palette or [{"name": "1", "hex": "#C8C8C8"}]
    notes = "; ".join(f"{i} = {c['name']} {c['hex']}" for i, c in enumerate(palette, 1)) + (f"; {palette[change['colour']]['name']} from z {change['z']:g} mm" if change else "")
    if dialect == "prusa":
        files = _prusa(objects, palette, title, notes, change)
    else:
        files = (_bambu if dialect == "bambu" else _standard)(objects, palette, title, notes)
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", RELS)
        for member, text in files.items():
            archive.writestr(member, text)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes_atomic(path, buffer.getvalue())
    return path
