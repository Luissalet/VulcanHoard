"""Turns a recipe and its values into solids, meshes and files. Runs inside the piece worker, which keeps the kernel warm."""
from __future__ import annotations

import math

import numpy as np

from . import catalog, fit
from .kit import Kit, PieceError, cq

SMOOTH = {"draft": (0.08, 0.24), "final": (0.03, 0.18)}        # chord error in mm, angle in radians
SHARP = math.radians(24)


def make(ident: str, given: dict, setup: dict, results=(), override: dict | None = None):
    """``(recipe, values, kit)``. ``override`` forces the clearance of a kind of fit: the fit test prints several."""
    found = catalog.get(ident)
    values = catalog.resolve(found, given)
    kit = Kit(setup, lambda kind: override[kind] if override and kind in override else fit.clearance(kind, setup, results)[0])
    try:
        found.build(kit, values)
    except PieceError:
        raise
    except Exception as exc:  # noqa: BLE001 - the kernel raises its own types when the numbers do not close
        raise PieceError("Con esas medidas la pieza no cierra. Vuelve a la anterior o cambia la última", "The part does not close with those dimensions. Go back or change the last one") from exc
    for body in kit.made.bodies:
        if body.shape.Volume() < 1.0:
            raise PieceError("Con esas medidas no queda pieza", "Nothing is left of the part with those dimensions")
    return found, values, kit


# ---------------------------------------------------------------------------------------------------- meshes
def mesh_of(shape, quality="draft"):
    """Vertices and faces of a solid, welded: the faces of a CAD solid share the points of their edges."""
    chord, angle = SMOOTH[quality]
    points, faces = shape.tessellate(chord, angle)
    v = np.array([(p.x, p.y, p.z) for p in points], dtype=np.float64).reshape(-1, 3)
    f = np.array(faces, dtype=np.int64).reshape(-1, 3)
    return weld(v, f)


def weld(v, f, digits=5):
    keys, first, back = np.unique(np.round(v, digits), axis=0, return_index=True, return_inverse=True)
    f = back.reshape(-1)[f]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
    return v[first], f


def sharp_edges(v, f):
    """The edges a drawing would show, as pairs of points: where two faces meet at an angle."""
    if not len(f):
        return np.zeros((0, 2, 3))
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    size = np.linalg.norm(n, axis=1)
    n = n / np.where(size > 0, size, 1)[:, None]
    e = np.sort(np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    owner = np.tile(np.arange(len(f)), 3)
    order = np.lexsort((e[:, 1], e[:, 0]))
    e, owner = e[order], owner[order]
    same = np.all(e[1:] == e[:-1], axis=1)
    i = np.nonzero(same)[0]
    cos = np.einsum("ij,ij->i", n[owner[i]], n[owner[i + 1]])
    keep = (cos < math.cos(SHARP)) & (size[owner[i]] > 1e-7) & (size[owner[i + 1]] > 1e-7)
    return v[e[i[keep]]]


def rotation_down(down):
    """The rotation that puts the side ``down`` of a part on the bed."""
    a = np.asarray(down, float)
    a = a / np.linalg.norm(a)
    b = np.array([0.0, 0.0, -1.0])
    c = float(a @ b)
    if c > 1 - 1e-9:
        return np.eye(3)
    if c < -1 + 1e-9:
        return np.diag([1.0, -1.0, -1.0])
    x = np.cross(a, b)
    k = np.array([[0, -x[2], x[1]], [x[2], 0, -x[0]], [-x[1], x[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def turned_shape(shape, down):
    """The solid itself with ``down`` on the bed (z = 0), centred on x and y."""
    a = cq.Vector(*down).normalized()
    b = cq.Vector(0, 0, -1)
    c = a.dot(b)
    if c < -1 + 1e-9:
        shape = shape.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 180)
    elif c < 1 - 1e-9:
        shape = shape.rotate(cq.Vector(0, 0, 0), a.cross(b), math.degrees(math.acos(max(-1, min(1, c)))))
    box = shape.BoundingBox()
    return shape.translate(cq.Vector(-(box.xmin + box.xmax) / 2, -(box.ymin + box.ymax) / 2, -box.zmin))


def measures(v, f) -> dict:
    """Size, volume, surface and whether the mesh is closed, from the triangles that will be printed."""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    cross = np.cross(b - a, c - a)
    volume = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)
    e = np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    code = e[:, 0] * (len(v) + 1) + e[:, 1]
    back = e[:, 1] * (len(v) + 1) + e[:, 0]
    unique, counts = np.unique(code, return_counts=True)
    closed = bool(np.all(counts == 1) and np.array_equal(unique, np.unique(back)))
    return {"size_mm": [round(float(x), 3) for x in v.max(axis=0) - v.min(axis=0)], "volume_mm3": round(volume, 2),
            "surface_mm2": round(float(np.linalg.norm(cross, axis=1).sum() / 2), 2), "closed": closed, "triangles": int(len(f))}


# ---------------------------------------------------------------------------------------------------- what the page draws
def corner_normals(v, f, crease=0.8):
    """One normal per corner of every triangle: round where the surface goes on, sharp where it turns."""
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    size = np.linalg.norm(n, axis=1)
    unit = n / np.where(size > 0, size, 1)[:, None]
    corner_vertex = f.reshape(-1)
    order = np.argsort(corner_vertex, kind="stable")
    owner = order // 3
    starts = np.searchsorted(corner_vertex[order], np.arange(len(v) + 1))
    count = np.diff(starts)
    # every pair (corner, face around its vertex)
    reps = count[corner_vertex]
    pair_corner = np.repeat(np.arange(len(corner_vertex)), reps)
    offset = np.arange(len(pair_corner)) - np.repeat(np.cumsum(reps) - reps, reps)
    pair_face = owner[starts[corner_vertex[pair_corner]] + offset]
    same = np.einsum("ij,ij->i", unit[pair_corner // 3], unit[pair_face]) > crease
    out = np.zeros((len(corner_vertex), 3))
    weight = n[pair_face[same]]
    for axis in range(3):
        out[:, axis] = np.bincount(pair_corner[same], weights=weight[:, axis], minlength=len(corner_vertex))
    size = np.linalg.norm(out, axis=1)
    return np.where(size[:, None] > 0, out / np.where(size > 0, size, 1)[:, None], unit[np.arange(len(corner_vertex)) // 3])


def buffers(v, f) -> tuple[bytes, dict]:
    """Positions and normals for the page, and the lines of the drawing."""
    corners = v[f.reshape(-1)].astype("<f4")
    normals = corner_normals(v, f).astype("<f4")
    lines = sharp_edges(v, f).reshape(-1, 3).astype("<f4")
    return corners.tobytes() + normals.tobytes() + lines.tobytes(), {"corners": int(len(corners)), "lines": int(len(lines))}


# ---------------------------------------------------------------------------------------------------- grams and hours
def estimate(parts: list[dict], setup: dict) -> dict:
    """Grams, minutes and cost of a plate. ``parts``: ``{volume_mm3, side_mm2, flat_mm2, height, copies, support_mm3}``. Against a real
    slicer, grams come out within a tenth and minutes within a quarter, more in parts made of many small loops."""
    material, pace = fit.MATERIALS[setup["material"]], fit.PACE[setup["pace"]]
    line = setup["nozzle"] * 1.05
    laid, seconds, tallest = 0.0, 0.0, 0.0
    for part in parts:
        volume = part["volume_mm3"]
        shell = min(volume, part["side_mm2"] * setup["walls"] * line * 0.87 + part["flat_mm2"] * pace["flat"] * max(1.0, setup["layer"] / 0.2))      # walls, floors and ceilings
        plastic = shell + (volume - shell) * min(1.0, setup["infill"] + 0.04 * (setup["infill"] < 1)) + part.get("support_mm3", 0.0)
        laid += plastic * part["copies"]
        seconds += pace["layer"] * part["height"] / setup["layer"] * part["copies"]
        tallest = max(tallest, part["height"])
    flow = pace["flow"] * min(2.2, (setup["nozzle"] / 0.4) * (setup["layer"] / 0.2) ** 0.7)
    seconds += laid / flow + pace["start"] * 60
    grams = laid * material["density"] / 1000
    return {"grams": round(grams, 1), "minutes": int(round(seconds / 60)), "cost": round(grams / 1000 * material["cost"], 2), "height_mm": round(tallest, 1)}


def overhang(v, f, down, layer=0.2, angle=46.0) -> dict:
    """What hangs with nothing under it when ``down`` goes on the bed: its area, the plastic of its supports, and the area that touches the bed."""
    w = v @ rotation_down(down).T
    low = w[:, 2].min()
    a, b, c = w[f[:, 0]], w[f[:, 1]], w[f[:, 2]]
    n = np.cross(b - a, c - a)
    size = np.linalg.norm(n, axis=1)
    area = size / 2
    nz = n[:, 2] / np.where(size > 0, size, 1)
    z = (a[:, 2] + b[:, 2] + c[:, 2]) / 3
    bed = (nz < -0.999) & (z - low < layer * 0.75)
    hangs = (nz < -math.sin(math.radians(angle))) & (z - low > layer * 1.5)
    flat = hangs & (nz < -0.985)
    # a flat ceiling narrower than a bridge prints alone: what counts is how far it is from a wall
    span = np.zeros(len(f))
    if flat.any():
        from collections import defaultdict
        groups = defaultdict(list)
        for i in np.nonzero(flat)[0]:
            groups[round(float(z[i]), 1)].append(i)
        for members in groups.values():
            for part in _patches(f, np.array(members)):
                points = w[f[part].reshape(-1)][:, :2]
                sides = points.max(axis=0) - points.min(axis=0)
                span[part] = min(float(sides.min()), 2 * float(area[part].sum()) / max(1e-6, float(sides.max())))
    needs = hangs & ~(flat & (span < 14.0))
    support = float((area[needs] * (z[needs] - low)).sum()) * 0.13
    spot = None
    if needs.any():
        worst = np.nonzero(needs)[0]
        centre = np.average((v[f[worst, 0]] + v[f[worst, 1]] + v[f[worst, 2]]) / 3, axis=0, weights=area[worst])
        near = worst[np.argmin(np.linalg.norm((v[f[worst, 0]] + v[f[worst, 1]] + v[f[worst, 2]]) / 3 - centre, axis=1))]
        spot = [round(float(q), 2) for q in v[f[near]].mean(axis=0)]
    return {"side_mm2": round(float((area * np.sqrt(np.maximum(0.0, 1 - nz**2))).sum()), 1), "flat_mm2": round(float((area * np.abs(nz)).sum()), 1), "area_mm2": round(float(area[needs].sum()), 1), "support_mm3": round(support, 1), "bed_mm2": round(float(area[bed].sum()), 1), "height_mm": round(float(w[:, 2].max() - low), 2), "spot": spot,
            "footprint": [round(float(q), 2) for q in (w[:, :2].max(axis=0) - w[:, :2].min(axis=0))]}


def _patches(f, members):
    """The connected groups of some triangles."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    ids = f[members].reshape(-1)
    _, back = np.unique(ids, return_inverse=True)
    rows = np.repeat(np.arange(len(members)), 3)
    graph = coo_matrix((np.ones(len(rows)), (rows, back + len(members))), shape=(len(members) + back.max() + 1,) * 2)
    _, label = connected_components(graph, directed=False)
    label = label[:len(members)]
    return [members[label == q] for q in np.unique(label)]


# ---------------------------------------------------------------------------------------------------- the plate and the files
def arrange(sizes: list[tuple[float, float]], bed: list[float], gap=5.0) -> list[tuple[int, float, float]]:
    """Rows of parts on plates: ``(plate, x, y)`` of the centre of each, the widest first."""
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i][1])
    places, plate, x, y, row = [None] * len(sizes), 0, gap, gap, 0.0
    for i in order:
        w, d = sizes[i]
        if x + w + gap > bed[0] and x > gap:
            x, y, row = gap, y + row + gap, 0.0
        if y + d + gap > bed[1] and y > gap:
            plate, x, y, row = plate + 1, gap, gap, 0.0
        places[i] = (plate, x + w / 2, y + d / 2)
        x, row = x + w + gap, max(row, d)
    return places


def stl_bytes(v, f) -> bytes:
    tri = v[f].astype("<f4")
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    size = np.linalg.norm(n, axis=1)
    n = (n / np.where(size > 0, size, 1)[:, None]).astype("<f4")
    rows = np.zeros(len(f), dtype=np.dtype([("n", "<f4", 3), ("t", "<f4", (3, 3)), ("a", "<u2")]))
    rows["n"], rows["t"] = n, tri
    return b"Heron, millimetres".ljust(80, b" ") + len(f).to_bytes(4, "little") + rows.tobytes()


def three_mf(items: list[dict], title: str) -> bytes:
    """A 3MF with every part as an object. ``items``: ``{name, v, f, places: [(x, y)]}`` in print orientation, on z = 0."""
    import io
    import zipfile
    from xml.sax.saxutils import quoteattr

    objects, build = [], []
    for number, item in enumerate(items, 1):
        points = "".join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in item["v"])
        faces = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in item["f"])
        objects.append(f'<object id="{number}" type="model" name={quoteattr(item["name"])}><mesh><vertices>{points}</vertices><triangles>{faces}</triangles></mesh></object>')
        build += [f'<item objectid="{number}" transform="1 0 0 0 1 0 0 0 1 {x:.3f} {y:.3f} 0"/>' for x, y in item["places"]]
    model = ('<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<metadata name="Title">{quoteattr(title)[1:-1]}</metadata><resources>{"".join(objects)}</resources><build>{"".join(build)}</build></model>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
                   'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" '
                   'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", model)
    return out.getvalue()


def step_bytes(shapes: list[tuple[str, object]]) -> bytes:
    """The solids where they are used, with their names, in one STEP file."""
    import tempfile
    from pathlib import Path

    whole = cq.Assembly()
    for name, shape in shapes:
        whole.add(shape, name=name)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "part.step"
        whole.export(str(path), "STEP") if hasattr(whole, "export") else whole.save(str(path), "STEP")
        return path.read_bytes()


# ---------------------------------------------------------------------------------------------------- the fit test
def fit_test(ident, given, setup, results, key, clearances, orient=None):
    """Only the zone that has to fit, once per clearance, each with its number. Returns ``(items, against)`` with solids on z = 0."""
    from .kit import digits, join as weld_solids, move, slab

    _found, _values, kit = make(ident, given, setup, results)
    zone = next((c for c in kit.made.critical if c["id"] == key), None)
    if zone is None:
        raise LookupError(f"The part has no zone {key!r} to test")
    x0, x1, y0, y1, z0, z1 = zone["box"]
    crop = slab(x0, x1, y0, y1, z0, z1)
    down = {b.name: tuple((orient or {}).get(b.name) or b.down) for b in kit.made.bodies}

    def cut(made, name):
        body = next(b for b in made.bodies if b.name == name)
        piece = body.shape.intersect(crop)
        if piece.Volume() < 1:
            raise PieceError("La zona de prueba ha quedado vacía", "The test zone came out empty")
        return turned_shape(piece, down[name])

    def flag(piece, text):
        """The tab with the number, on the side where it holds best."""
        box = piece.BoundingBox()
        figures, wide = digits(text, 0, 0, 0, height=5.0)
        w, d, thick = wide + 3.0, 8.0, 1.2
        best, most = None, -1.0
        for side in range(4):
            if side == 0:
                tab, at = slab(box.xmax - 1.2, box.xmax + w, -d / 2, d / 2, 0, thick), (box.xmax + 1.5, -2.5)
            elif side == 1:
                tab, at = slab(box.xmin - w, box.xmin + 1.2, -d / 2, d / 2, 0, thick), (box.xmin - w + 1.5, -2.5)
            elif side == 2:
                tab, at = slab(-w / 2, w / 2, box.ymin - d, box.ymin + 1.2, 0, thick), (-w / 2 + 1.5, box.ymin - d + 1.5)
            else:
                tab, at = slab(-w / 2, w / 2, box.ymax - 1.2, box.ymax + d, 0, thick), (-w / 2 + 1.5, box.ymax + 1.5)
            holds = tab.intersect(piece).Volume()
            if holds > most * 1.05:
                best, most = (tab, at), holds
        tab, at = best
        return weld_solids(piece, tab, *[move(q, x=at[0], y=at[1], z=thick - 0.01) for q in figures])

    items = []
    for value in clearances:
        _f, _v, one = make(ident, given, setup, results, override={zone["kind"]: value})
        items.append((f"{round(value * 100):02d}", flag(cut(one.made, zone["body"]), f"{round(value * 100):02d}"), value))
    against = cut(kit.made, zone["against"]) if zone["against"] else None
    return zone, items, against
