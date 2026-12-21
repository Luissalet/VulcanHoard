"""A silhouette document as an SVG drawing and as the solid it prints as. Reads the document only; imports the geometry
code of the silhouette module, never its server."""

from __future__ import annotations

import io


def shapes_of(document) -> dict:
    from ..studio_native.plato.silhouettes.editor.composition import compose_document

    found = compose_document(document, list(document["layers"]), "normal", lenient=True)
    return {key: shape for key, shape in found.items() if shape is not None and not shape.is_empty}


def _outline(shape) -> str:
    rings = []
    for polygon in getattr(shape, "geoms", [shape]):
        if polygon.geom_type == "Polygon":
            rings += [polygon.exterior, *polygon.interiors]
    return " ".join("M" + " L".join(f"{x:.3f} {y:.3f}" for x, y in list(ring.coords)[:-1]) + " Z" for ring in rings)


def svg_of(document) -> str:
    from shapely.ops import unary_union

    shapes, canvas = shapes_of(document), document["canvas"]
    x0, y0, x1, y1 = unary_union(list(shapes.values())).bounds if shapes else (0, 0, canvas["width_mm"], canvas["height_mm"])
    pad = max(x1 - x0, y1 - y0) * 0.03
    width, height = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
    paths = "".join(f'<path d="{_outline(shape)}"/>' for shape in shapes.values())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - pad:.3f} {y0 - pad:.3f} {width:.3f} {height:.3f}" width="{width:.2f}mm" height="{height:.2f}mm">'
            f'<g fill="#8a8178" fill-rule="evenodd">{paths}</g></svg>')


def stl_of(document) -> bytes:
    import trimesh

    from ..studio_native.plato.silhouettes.editor.mesh_adapter import export_stl

    pieces = []
    for key, shape in shapes_of(document).items():
        height = float(document["layers"][key].get("extrusion_mm") or document.get("default_extrusion_mm") or 3)
        pieces.append(trimesh.load(io.BytesIO(export_stl(shape, height, document["canvas"]["height_mm"])), file_type="stl"))
    if not pieces:
        raise ValueError("The drawing has no shapes to extrude.")
    return trimesh.util.concatenate(pieces).export(file_type="stl")
