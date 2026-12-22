"""A part from an outline: what the photograph of a broken piece or a drawn shape gives, with its holes and its thickness."""
from __future__ import annotations

from ..catalog import Param, choice, mm, number, recipe
from ..kit import PieceError, need, prism, rod, soften, take, wire


@recipe("outline", "outline", "Pieza por contorno", "Part from an outline",
        "contorno, silueta, pieza rota, copiar pieza, foto de la pieza, outline, silhouette, broken part, copy a part",
        [Param("shape", "data", {"outer": [[-30, -15, 3], [30, -15, 3], [30, 15, 3], [-30, 15, 3]], "inner": [], "holes": [{"x": -20, "y": 0, "d": 4.5}, {"x": 20, "y": 0, "d": 4.5}]}, es="Contorno", en="Outline", detail=True),
         mm("width", lambda v: outline_size(v["shape"])[0], 2, 500, "Ancho", "Width", "ancho anchura width", step=0.1), mm("height", lambda v: v.width * outline_size(v["shape"])[1] / max(0.01, outline_size(v["shape"])[0]), 2, 500, "Alto", "Height", "alto altura height", step=0.1),
         mm("thick", 4, 0.6, 120, "Grosor", "Thickness", "grosor grueso espesor thick", step=0.1), number("hole_scale", 0, -5, 20, "Agujeros, más o menos", "Holes, plus or minus", detail=True), mm("edge", 0.6, 0, 10, "Canto redondeado", "Rounded edge", step=0.1, detail=True), choice("fit", "same", [("same", "Igual que el original", "Same as the original", "igual"), ("loose", "Entra en un hueco", "Goes into a gap", "hueco entra")], "Ajuste", "Fit", detail=True)],
        ask=[("thick", "¿Qué grosor tiene?", "How thick is it?", ("thick",))],
        order=("thick", "width", "height"), stronger=("thick",), sample={"shape": {"outer": [[-34, -14, 6], [4, -14, 4], [22, -7, 8], [34, -7, 7], [34, 7, 7], [22, 7, 8], [4, 14, 4], [-34, 14, 6]], "inner": [[[-8, -5, 4], [6, -5, 4], [6, 5, 4], [-8, 5, 4]]], "holes": [{"x": -24, "y": 0, "d": 8}, {"x": 27, "y": 0, "d": 5}]}})
def outline(k, v):
    shape = v["shape"]
    w0, h0 = outline_size(shape)
    fx, fy = v.width / max(0.01, w0), v.height / max(0.01, h0)
    cx, cy = _centre(shape["outer"])
    lift = -k.gap("slide") if v.fit == "loose" else 0.0
    grow_x, grow_y = 1 + 2 * lift / v.width, 1 + 2 * lift / v.height

    def place(points, gx=1.0, gy=1.0):
        return [((p[0] - cx) * fx * gx, (p[1] - cy) * fy * gy, (p[2] if len(p) > 2 else 0) * min(fx, fy)) for p in points]

    try:
        body = prism(place(shape["outer"], grow_x, grow_y), v.thick, "XY", 0.0, holes=[wire(place(i)) for i in shape.get("inner") or []])
        if not body.isValid() or body.Volume() <= 0:
            raise ValueError("open")
    except PieceError:
        raise
    except Exception as exc:  # noqa: BLE001 - a crossed outline fails in the kernel with its own types
        raise PieceError("El contorno se cruza consigo mismo", "The outline crosses itself", "shape") from exc
    if v.edge > 0:
        body = soften(body, min(v.edge, v.thick * 0.4), lambda p, d, e: abs(p[2] - v.thick) < 0.01 or abs(p[2]) < 0.01, chamfer=True)
    holes = []
    for hole in shape.get("holes") or []:
        d = k.hole(max(0.6, hole["d"] + v.hole_scale))
        holes.append(rod(d / 2, v.thick + 2, ((hole["x"] - cx) * fx, (hole["y"] - cy) * fy, -1)))
    body = take(body, *holes)
    need(body.Volume() > 1, "No queda material", "No material is left", "shape")
    k.body("main", body, "Pieza", "Part")
    x, y = v.width / 2, v.height / 2
    k.dim("width", (-x, -y, 0), (x, -y, 0), out=(0, -1, 0), gap=12, both=True)
    k.dim("height", (x, -y, 0), (x, y, 0), out=(1, 0, 0), gap=12, both=True)
    k.dim("thick", (-x, -y, 0), (-x, -y, v.thick), out=(-1, 0, 0), gap=9)


def _box(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), max(xs), min(ys), max(ys)


def _centre(points):
    a, b, c, d = _box(points)
    return (a + b) / 2, (c + d) / 2


def outline_size(shape):
    a, b, c, d = _box(shape["outer"])
    return b - a, d - c
