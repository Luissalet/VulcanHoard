"""Read-only inspection of the raw first UV set in embedded GLB triangle meshes."""

import base64
import io

import numpy as np
from PIL import Image

from .asset_animation import Doc
from .asset_inspection import resolve_source
from .asset_texts import language

GRID = 128
MAX_TRIANGLES = 1_000_000


def _raster(triangles, counts):
    """Count centre samples. Half-open spans assign shared edges to one triangle only."""
    # Compute each edge from the lower endpoint, including when a neighbour reversed it.
    ordered = triangles[np.arange(len(triangles))[:, None], triangles[:, :, 1].argsort(axis=1)]
    a, b, c = ordered.transpose(1, 0, 2)
    first, middle, last = np.clip(np.ceil(ordered[:, :, 1] * GRID - 0.5), 0, GRID).astype(int).T
    for start, stop, lo, hi in ((first, middle, a, b), (middle, last, b, c)):
        lengths = stop - start
        idx = np.repeat(np.arange(len(lengths)), lengths)
        if not len(idx):
            continue
        row = np.arange(len(idx)) + (stop - np.cumsum(lengths))[idx]
        y = (row + 0.5) / GRID

        def column(left, right):
            x0, y0 = left[idx].T
            x1, y1 = right[idx].T
            x = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            return np.clip(np.ceil(GRID * x - 0.5), 0, GRID).astype(int)

        u, v = column(a, c), column(lo, hi)
        np.add.at(counts, (row, np.minimum(u, v)), 1)
        np.add.at(counts, (row, np.maximum(u, v)), -1)


def _preview(hits):
    """PNG of the very same samples as the two reported percentages, glTF origin at top left."""
    colours = np.array([[243, 238, 234], [61, 110, 97], [180, 71, 31]], dtype=np.uint8)
    out = io.BytesIO()
    Image.fromarray(colours[np.minimum(hits, 2)]).save(out, format="PNG")
    return base64.b64encode(out.getvalue()).decode("ascii")


def _read(doc, index, kind, components):
    if type(index) is not int or index < 0:
        raise ValueError
    acc = doc.gltf["accessors"][index]
    if (acc["type"] != kind or acc["componentType"] not in components
            or not 0 < acc["count"] <= MAX_TRIANGLES * 3 or "_data" in acc):
        raise ValueError
    if kind == "VEC2" and acc["componentType"] != 5126 and not acc.get("normalized"):
        raise ValueError
    data = doc.read(index)
    if len(data) != acc["count"] or not np.isfinite(data).all():
        raise ValueError
    return data


def _inspect(doc):
    group = {}
    total = 0
    gltf = doc.gltf
    if doc.compressed() or len(gltf["buffers"]) != 1 or "uri" in gltf["buffers"][0]:
        raise ValueError
    for mesh_id, mesh in enumerate(gltf["meshes"]):
        for primitive, part in enumerate(mesh["primitives"]):
            if part.get("mode", 4) != 4:
                raise ValueError
            mid = part.get("material")
            if mid is not None and (type(mid) is not int or mid < 0):
                raise ValueError
            group.setdefault(mid, []).append((mesh_id, primitive, part))
    if not group or len(group) > 128 or sum(map(len, group.values())) > 2048:
        raise ValueError

    reports = []
    for mid, parts in group.items():
        name = gltf["materials"][mid].get("name") if mid is not None else None
        counts = np.zeros((GRID, GRID + 1), dtype=np.int32)
        pieces = []
        mapped = 0
        for mesh, primitive, part in parts:
            attrs = part["attributes"]
            position = attrs["POSITION"]
            if type(position) is not int or position < 0:
                raise ValueError
            vertices = gltf["accessors"][position]["count"]
            if not 0 < vertices <= MAX_TRIANGLES * 3:
                raise ValueError
            indices = None
            if "indices" in part:
                indices = _read(doc, part["indices"], "SCALAR", (5121, 5123, 5125))
                if indices.max() >= vertices or gltf["accessors"][part["indices"]].get("normalized"):
                    raise ValueError
                indices = indices.astype(int)
            n = len(indices) if indices is not None else vertices
            total += n // 3
            if n % 3 or total > MAX_TRIANGLES:
                raise ValueError
            piece = {"mesh": mesh, "name": gltf["meshes"][mesh].get("name"), "primitive": primitive,
                     "triangles": n // 3, "has_uv": "TEXCOORD_0" in attrs}
            pieces.append(piece)
            if not piece["has_uv"]:
                continue
            uv = _read(doc, attrs["TEXCOORD_0"], "VEC2", (5121, 5123, 5126))
            if len(uv) != vertices:
                raise ValueError
            faces = (uv if indices is None else uv[indices]).reshape(-1, 3, 2)
            mapped += len(faces)
            outside = ((faces < 0) | (faces > 1)).any(axis=(1, 2))
            u, v = faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]
            flat = u[:, 0] * v[:, 1] == u[:, 1] * v[:, 0]
            piece.update(outside=int(outside.sum()), degenerate=int(flat.sum()),
                         outside_examples=np.flatnonzero(outside)[:5].tolist(),
                         degenerate_examples=np.flatnonzero(flat)[:5].tolist())
            for start in range(0, len(faces), 4096):
                chunk = slice(start, start + 4096)
                _raster(faces[chunk][~flat[chunk]], counts)

        hits = counts[:, :-1].cumsum(axis=1)
        reports.append({"material": mid, "name": name, "pieces": pieces, "mapped_triangles": mapped,
                        "coverage_pct": round(float((hits > 0).mean() * 100), 3) if mapped else None,
                        "overlap_pct": round(float((hits > 1).mean() * 100), 3) if mapped else None,
                        "preview_png": _preview(hits) if mapped else None})
    return {"uv_set": "TEXCOORD_0", "grid": GRID, "triangles": total, "materials": reports}


def inspect_uv(services, model_id=None, path=None, lang="en"):
    with language(lang):
        source, _ = resolve_source(services, model_id, path)
        try:
            if source.suffix.lower() != ".glb":
                raise ValueError
            report = _inspect(Doc.load(source))
            if model_id is not None:
                from .uv_layout import saved_layout
                saved = saved_layout(services, model_id)
                if saved:
                    report["layout"] = saved
            return report
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, OverflowError) as exc:
            raise ValueError(
                "Se necesita un GLB válido sin compresión, con triángulos y datos internos "
                "(máx. 1 millón de triángulos, 128 materiales y 2048 primitivas)." if lang == "es" else
                "Use a valid uncompressed GLB with embedded triangle meshes "
                "(up to 1 million triangles, 128 materials and 2048 primitives)."
            ) from exc
