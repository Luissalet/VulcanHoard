"""Planar UV charts for rigid, untextured GLBs. All tiles share one texel density."""
from __future__ import annotations

import io
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from .asset_animation import Doc
from .asset_uv import _inspect, _read
from .hoard_link import atomic

PADDING = 2


def _check_geometry(gltf):
    if any(gltf.get(k) for k in ("skins", "animations", "textures", "images", "extensionsUsed", "extensions")):
        raise ValueError("Se necesita un GLB sin texturas, extensiones, esqueletos ni animación.")
    refs = []
    for node in gltf.get("nodes", []):
        if "mesh" in node:
            refs.append(node["mesh"])
        matrix = np.asarray(node.get("matrix", np.eye(4)), dtype=float).reshape(4, 4)[:3, :3]
        if (not np.allclose(node.get("scale", [1, 1, 1]), 1) or
                not np.allclose(matrix @ matrix.T, np.eye(3), atol=1e-6) or np.linalg.det(matrix) < 0):
            raise ValueError("Aplica la escala y los reflejos antes de desplegar la malla.")
    if sorted(refs) != list(range(len(gltf["meshes"]))):
        raise ValueError("Cada malla debe tener una única instancia.")
    for mesh in gltf["meshes"]:
        for part in mesh["primitives"]:
            extras = set(part["attributes"]) - {"POSITION", "NORMAL", "COLOR_0", "TEXCOORD_0"}
            if extras or part.get("targets") or part.get("extensions"):
                raise ValueError("Solo se admiten posición, normal, color de vértice y UV0 sin deformaciones.")


def _charts(triangles):
    """Join coplanar neighbours. A folded or overlapping group falls back to separate faces."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from shapely import polygons, union_all
    from trimesh.graph import face_adjacency

    edges = triangles[:, 1:] - triangles[:, :1]
    normal = np.cross(edges[:, 0], edges[:, 1])
    area2 = np.linalg.norm(normal, axis=1)
    if np.any(area2 == 0):
        raise ValueError("Hay triángulos sin área en la geometría 3D.")
    normal /= area2[:, None]
    # Weld only for adjacency. Original vertex attributes remain independent.
    _, welded = np.unique(triangles.reshape(-1, 3), axis=0, return_inverse=True)
    links = face_adjacency(faces=welded.reshape(-1, 3))
    paired = np.linalg.norm(normal[links[:, 0]] - normal[links[:, 1]], axis=1) < 1e-6
    graph = coo_matrix((np.ones(int(paired.sum())), links[paired].T), shape=(len(normal), len(normal)))
    _, labels = connected_components(graph, directed=False)
    order = np.argsort(labels, kind="stable")
    for group in np.split(order, np.flatnonzero(np.diff(labels[order])) + 1):
        n = normal[group[0]]
        u = np.eye(3)[np.argmin(np.abs(n))]
        u -= n * np.dot(n, u)
        u /= np.linalg.norm(u)
        # The glTF and PNG origins are the upper left. V increases down the image.
        local = triangles[group] @ np.stack((u, np.cross(u, n)), axis=1)
        if len(group) > 1:
            area = union_all(polygons(local)).area
            if not np.isclose(area * 2, area2[group].sum(), rtol=1e-7, atol=0):
                for index in group:
                    for _, isolated in _charts(triangles[index:index + 1]):
                        yield np.array([index]), isolated
                continue
        yield group, local - local.min(axis=(0, 1))


def _place(charts, resolution, scale, *, write=False):
    """Pack non-intersecting rectangles on shelves with a gutter on every side."""
    x = y = height = 0
    for extent, local, faces, output in charts:
        w, h = extent * scale + 2 * PADDING
        if w > resolution or h > resolution:
            return False
        if x + w > resolution:
            x, y, height = 0, y + height, 0
        if y + h > resolution:
            return False
        if write:
            output[faces] = (local * scale + [x + PADDING, y + PADDING]) / resolution
        x += w
        height = max(height, h)
    return True


def _unfold(doc: Doc, resolution: int):
    _check_geometry(doc.gltf)
    _inspect(doc)  # validates triangle counts, topology and existing UV accessors
    tiles, pieces = {}, []
    for mesh in doc.gltf["meshes"]:
        for part in mesh["primitives"]:
            attrs = part["attributes"]
            positions = _read(doc, attrs["POSITION"], "VEC3", (5126,))
            indices = (doc.read(part["indices"]).astype(int) if "indices" in part else np.arange(len(positions)))
            triangles = positions[indices].reshape(-1, 3, 3)
            uv = np.empty((len(indices) // 3, 3, 2), dtype=np.float32)
            charts = tiles.setdefault(part.get("material"), [])
            for faces, local in _charts(triangles):
                if len(charts) >= (resolution // (2 * PADDING)) ** 2:
                    raise ValueError("Los márgenes no caben en la plantilla. Aumenta la resolución o simplifica la malla.")
                extent = local.max(axis=(0, 1))
                if extent[0] > extent[1]:
                    local = np.stack((extent[1] - local[:, :, 1], local[:, :, 0]), axis=-1)
                    extent = extent[::-1]
                charts.append((extent, local, faces, uv))
            pieces.append((part, positions, indices, uv))

    high = resolution / max(c[0][1] for charts in tiles.values() for c in charts)
    for charts in tiles.values():
        charts.sort(key=lambda c: -c[0][1])
    low = 0
    for _ in range(32):
        scale = (high + low) / 2
        if all(_place(charts, resolution, scale) for charts in tiles.values()):
            low = scale
        else:
            high = scale
    if not low:
        raise ValueError("No caben todas las islas con margen. Aumenta la resolución o simplifica la malla.")
    for charts in tiles.values():
        _place(charts, resolution, low, write=True)

    for part, positions, indices, uv in pieces:
        # Split vertices only at seams. Keep triangle order and source attributes.
        pairs = np.column_stack((indices, uv.reshape(-1, 2)))
        unique, remap = np.unique(pairs, axis=0, return_inverse=True)
        vertices = unique[:, 0].astype(int)
        attrs = part["attributes"]
        for name in ("NORMAL", "COLOR_0"):
            if name in attrs:
                acc = doc.gltf["accessors"][attrs[name]]
                kind = acc["type"] if name == "COLOR_0" else "VEC3"
                if kind not in ("VEC3", "VEC4"):
                    raise ValueError("El color de vértice debe tener tres o cuatro componentes.")
                data = _read(doc, attrs[name], kind, (5126, 5123, 5121))
                if len(data) != len(positions):
                    raise ValueError("Los atributos deben compartir el recuento de vértices.")
                attrs[name] = doc.add(data[vertices], kind)
        attrs["POSITION"] = doc.add(positions[vertices], "VEC3", minmax=True)
        attrs["TEXCOORD_0"] = doc.add(unique[:, 1:], "VEC2")
        part["indices"] = doc.add(remap.reshape(-1), "SCALAR", component=5125)
    return low, {key: len(charts) for key, charts in tiles.items()}


def _template(doc, group, resolution):
    image = Image.new("RGBA", (resolution, resolution))
    draw = ImageDraw.Draw(image)
    for p in group["pieces"]:
        part = doc.gltf["meshes"][p["mesh"]]["primitives"][p["primitive"]]
        uv = doc.read(part["attributes"]["TEXCOORD_0"])
        faces = uv[doc.read(part["indices"]).astype(int)].reshape(-1, 3, 2)
        for points in np.floor(faces * resolution).astype(int):
            draw.polygon([tuple(pt) for pt in points.tolist()], outline=(14, 21, 28, 255))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def _folder(services, model_id):
    return services.config.data_dir / "uv-layout" / "templates" / str(model_id)


def saved_layout(services, model_id):
    from .gltf_validate import sha256_of

    path = _folder(services, model_id) / "layout.json"
    if path.is_file():
        report = atomic.read_json(path)
        model = services.models.get(model_id)
        if (model and model["sha256"] == report["sha256"] and Path(model["path"]).is_file()
                and sha256_of(Path(model["path"])) == report["sha256"]):
            return report
    return None


def template_path(services, model_id, tile):
    path = _folder(services, model_id) / f"uv-{tile}.png"
    receipt = saved_layout(services, model_id)
    if not receipt or not 0 <= tile < len(receipt["materials"]) or not path.is_file():
        raise LookupError("Plantilla UV no disponible.")
    return path


def layout(services, model_id, resolution):
    from .asset_inspection import resolve_source
    from .family_tools import import_file, model_ref
    from .gltf_validate import validate_export

    source, original = resolve_source(services, model_id, None)
    if source.suffix.lower() != ".glb" or resolution not in (512, 1024, 2048, 4096):
        raise ValueError("Elige un GLB y una resolución de 512, 1024, 2048 o 4096.")
    try:
        doc = Doc.load(source)
        density, islands = _unfold(doc, resolution)
        binary = doc.to_glb()
    except ValueError as exc:
        if str(exc):
            raise
        raise ValueError("El GLB debe contener triángulos válidos y datos internos sin compresión.") from exc
    except (KeyError, TypeError, IndexError, AttributeError, OSError, OverflowError) as exc:
        raise ValueError("Se necesita un GLB estático sin compresión y con triángulos válidos.") from exc

    parent = services.config.data_dir / "uv-layout"
    parent.mkdir(parents=True, exist_ok=True)
    # Validate the serialized mesh and draw all templates before indexing a variant.
    with TemporaryDirectory(dir=parent) as staging:
        staged = Path(staging)
        path = staged / "atlas.glb"
        atomic.write_bytes_atomic(path, binary)
        output = Doc.load(path)
        report = _inspect(output)
        if any(g["overlap_pct"] or any(p["outside"] or p["degenerate"] for p in g["pieces"])
               for g in report["materials"]):
            raise ValueError("No se pudo verificar el atlas sin solapes ni caras degeneradas.")
        for i, group in enumerate(report["materials"]):
            atomic.write_bytes_atomic(staged / f"uv-{i}.png", _template(output, group, resolution))
        folder = parent / uuid.uuid4().hex
        folder.mkdir()
        final = folder / path.name
        path.replace(final)
        try:
            validation = validate_export(services, final, label="UV layout")
            if validation and validation.get("errors"):
                raise ValueError("La variante no superó la validación GLB.")
            model = import_file(services, str(final), model_ref(model_id))
        except ValueError:
            final.unlink(missing_ok=True)
            raise
        identity = model["id"]
        services.models.patch(identity, {"name": f"{original['name']} · UV {resolution}"})
        assets = _folder(services, identity)
        assets.mkdir(parents=True, exist_ok=True)
        for i in range(len(report["materials"])):
            (staged / f"uv-{i}.png").replace(assets / f"uv-{i}.png")
    materials = []
    for i, group in enumerate(report["materials"]):
        materials.append({"material": group["material"], "name": group["name"],
                          "islands": islands[group["material"]], "coverage_pct": group["coverage_pct"],
                          "overlap_pct": group["overlap_pct"], "template_url": f"/api/models/{identity}/uv-layout/{i}.png"})
    receipt = {"id": identity, "source_id": model_id, "resolution": resolution, "sha256": model["sha256"],
               "texels_per_m": round(float(density), 4), "padding_px": PADDING, "materials": materials,
               "glb_url": f"/api/models/{identity}/file", "validation": validation}
    atomic.write_json_atomic(assets / "layout.json", receipt)
    return receipt
