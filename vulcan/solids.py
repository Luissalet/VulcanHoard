"""Exact solid operations over any mesh of the library: manifold3d in, manifold3d out, in the file's millimetres.

``part`` turns a mesh into a solid (repairing small defects), ``tool`` builds the shape an edit cuts or adds, ``change``
compares two states of a part: what stays, what goes and what comes, each as its own solid."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from . import cad

AXES = {"x": 0, "y": 1, "z": 2}
OPS = ("cut", "add", "trim", "scale")
OWN_SHAPES = ("drill", "model")
NOISE_MM3 = 0.05            # slivers of the arithmetic, not material


class SolidError(ValueError):
    """The mesh or the shape cannot take part in a solid operation."""


def _kernel():
    try:
        import manifold3d
    except ImportError as error:
        raise SolidError("The solid engine (manifold3d) is not installed: run scripts/build_studio.py again.") from error
    return manifold3d


def _made(vertices, faces):
    m3 = _kernel()
    solid = m3.Manifold(m3.Mesh64(vert_properties=np.asarray(vertices, dtype=np.float64), tri_verts=np.asarray(faces, dtype=np.uint64)))
    return solid if solid.status() == m3.Error.NoError and solid.num_tri() else None


def part(vertices, faces):
    """The mesh as a solid. An open or crossed mesh is welded and its small holes closed; what still does not close is refused."""
    import trimesh

    mesh = trimesh.Trimesh(np.asarray(vertices), np.asarray(faces), process=True)
    solid = _made(mesh.vertices, mesh.faces) if mesh.is_watertight and mesh.is_winding_consistent else None
    if solid is None:
        for digits in (5, 4, 3):
            fixed = mesh.copy()
            fixed.merge_vertices(digits_vertex=digits)
            fixed.update_faces(fixed.nondegenerate_faces())
            fixed.update_faces(fixed.unique_faces())
            trimesh.repair.fix_winding(fixed)
            trimesh.repair.fill_holes(fixed)
            trimesh.repair.fix_normals(fixed, multibody=True)
            solid = _made(fixed.vertices, fixed.faces) if fixed.is_watertight else None
            if solid is not None:
                break
    if solid is None:
        raise SolidError("The mesh is open: it has holes too large to close by itself, so it cannot be cut or added to.")
    if solid.volume() < 0:
        raise SolidError("The mesh is inside out.")
    return solid


def arrays(solid) -> tuple[np.ndarray, np.ndarray]:
    mesh = solid.to_mesh64()
    return np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts).astype(np.int64)


def box_of(solid) -> list[list[float]]:
    b = solid.bounding_box()
    return [list(b[:3]), list(b[3:])]


# ---------- the shape of an edit
def _vector(value, name: str) -> np.ndarray:
    if not (isinstance(value, (list, tuple)) and len(value) == 3 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in value)):
        raise SolidError(f"{name} must be [x, y, z] in millimetres.")
    return np.array(value, dtype=np.float64)


def _positive(value, name: str, high: float = 5000.0) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or not 0 < value <= high:
        raise SolidError(f"{name} must be a number of millimetres greater than 0.")
    return float(value)


def check(op: str, shape: Any) -> dict:
    """The shape of an edit, validated; raises SolidError with what is wrong."""
    if op not in OPS:
        raise SolidError(f"op must be one of {', '.join(OPS)}.")
    if not isinstance(shape, dict):
        raise SolidError("shape must be an object.")
    if op == "trim":
        if shape.get("axis") not in AXES or not isinstance(shape.get("at"), (int, float)) or shape.get("keep") not in ("below", "above"):
            raise SolidError("trim needs {axis: x|y|z, at: millimetres, keep: below|above}.")
        return {"axis": shape["axis"], "at": float(shape["at"]), "keep": shape["keep"]}
    if op == "scale":
        factor = shape.get("factor")
        if isinstance(factor, (int, float)):
            factor = [factor] * 3
        factor = _vector(factor, "factor")
        if not np.all((factor > 0.001) & (factor < 1000)):
            raise SolidError("factor must be between 0.001 and 1000.")
        return {"factor": [float(f) for f in factor]}
    kind = shape.get("type")
    if kind == "drill":
        out = {"type": "drill", "at": [float(v) for v in _vector(shape.get("at"), "at")], "diameter": _positive(shape.get("diameter"), "diameter")}
        direction = _vector(shape.get("direction") or [0, 0, 1], "direction")
        if np.linalg.norm(direction) < 1e-9:
            raise SolidError("direction cannot be zero.")
        out["direction"] = [round(float(v), 9) for v in direction / np.linalg.norm(direction)]
        if shape.get("depth") is not None:
            out["depth"] = _positive(shape["depth"], "depth")
        if shape.get("countersink") is not None:
            out["countersink"] = _positive(shape["countersink"], "countersink")
        return out
    if kind == "model":
        if not isinstance(shape.get("model_id"), int) or shape["model_id"] < 1:
            raise SolidError("model_id must be a library model.")
        out = {"type": "model", "model_id": shape["model_id"], "at": [float(v) for v in _vector(shape.get("at") or [0, 0, 0], "at")]}
        if shape.get("angles"):
            out["angles"] = [float(v) for v in _vector(shape["angles"], "angles")]
        if shape.get("scale") is not None:
            out["scale"] = _positive(shape["scale"], "scale", 1000)
        return out
    errors: list[str] = []
    cad._check_node(shape, "shape", errors, [0], in_cuts=op == "cut")
    if errors:
        raise SolidError("; ".join(errors[:6]))
    return shape


def _along(direction) -> np.ndarray:
    """The rotation that takes +Z to ``direction``."""
    z = np.asarray(direction, dtype=np.float64)
    side = np.array([1.0, 0, 0]) if abs(z[0]) < 0.9 else np.array([0, 1.0, 0])
    x = np.cross(side, z)
    x /= np.linalg.norm(x)
    return np.column_stack([x, np.cross(z, x), z])


def _drill(shape: dict, base) -> Any:
    """A cylinder that enters at ``at`` against ``direction`` (the outward normal), ``depth`` deep or right through."""
    m3 = _kernel()
    low, high = (np.array(v) for v in box_of(base))
    radius, reach = shape["diameter"] / 2, float(np.linalg.norm(high - low)) + 2
    segments = int(min(128, max(24, round(radius * 12))))
    if "depth" in shape:
        solid = m3.Manifold.cylinder(shape["depth"] + 1, radius, radius, segments).translate([0, 0, -shape["depth"]])
    else:
        solid = m3.Manifold.cylinder(2 * reach, radius, radius, segments, center=True)
    if shape.get("countersink", 0) > shape["diameter"]:        # a 90 degree cone for the head of the screw
        wide = shape["countersink"] / 2
        solid = solid + m3.Manifold.cylinder(wide - radius, radius, wide, segments).translate([0, 0, -(wide - radius)]) + m3.Manifold.cylinder(1, wide, wide, segments)
    return solid.transform(np.column_stack([_along(shape["direction"]), shape["at"]]))


def tool(op: str, shape: dict, base, model: Callable[[int], Any]):
    """The solid an edit cuts away or adds. ``model`` gives the solid of a library model."""
    if shape["type"] == "drill":
        return _drill(shape, base)
    if shape["type"] == "model":
        solid = model(shape["model_id"])
        low, high = (np.array(v) for v in box_of(solid))
        solid = solid.translate([float(v) for v in (-(low[0] + high[0]) / 2, -(low[1] + high[1]) / 2, -low[2])])
        if "scale" in shape:
            solid = solid.scale([shape["scale"]] * 3)
        if "angles" in shape:
            solid = solid.rotate(shape["angles"])
        return solid.translate(shape["at"])
    around = arrays(base)
    vertices, faces = cad._build(shape, "shape", cad.Build(values={}), base=around)
    solid = _made(*cad._orient(np.asarray(vertices), np.asarray(faces)))
    if solid is None:
        raise SolidError("The shape does not make a closed solid.")
    return solid


def apply(base, edits: list[dict], model: Callable[[int], Any]):
    """The part after its edits, one after another."""
    m3 = _kernel()
    solid = base
    for edit in edits:
        op, shape = edit["op"], edit["shape"]
        if op == "trim":
            axis = np.zeros(3)
            axis[AXES[shape["axis"]]] = -1.0 if shape["keep"] == "below" else 1.0
            solid = solid.trim_by_plane([float(v) for v in axis], float(axis[AXES[shape["axis"]]] * shape["at"]))
        elif op == "scale":
            low, high = (np.array(v) for v in box_of(base))
            foot = np.array([(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]])       # it grows on the bed, from its own foot
            solid = solid.translate([float(-v) for v in foot]).scale(shape["factor"]).translate([float(v) for v in foot])
        else:
            other = tool(op, shape, solid, model)
            solid = solid - other if op == "cut" else solid + other
        if solid.status() != m3.Error.NoError or solid.num_tri() == 0:
            raise SolidError(f"«{edit.get('label') or op}» leaves nothing of the part.")
    return solid


# ---------- what changes
@dataclass
class Change:
    common: Any
    added: Any
    removed: Any


def change(before, after) -> Change:
    return Change(before ^ after, after - before, before - after)


def measures(solid) -> dict:
    low, high = box_of(solid) if solid.num_tri() else ([0, 0, 0], [0, 0, 0])
    return {"bbox_mm": [round(b - a, 3) for a, b in zip(low, high)], "min_mm": [round(v, 3) for v in low], "max_mm": [round(v, 3) for v in high],
            "volume_mm3": round(solid.volume(), 2), "surface_mm2": round(solid.surface_area(), 2), "triangles": int(solid.num_tri()),
            "bodies": len(solid.decompose()) if solid.num_tri() < 400_000 else None}
