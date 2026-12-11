"""Synthetic GLBs with known UV coverage and overlap."""

import base64
import io

import numpy as np
import pytest
from PIL import Image

from vulcan.agent_tools import TOOLS_BY_NAME, call_tool
from vulcan.asset_animation import Doc
from vulcan.asset_uv import GRID, _raster, inspect_uv
from vulcan.family_tools import import_file

SQUARE = [[0, 0], [1, 0], [1, 1], [0, 1]]


def atlas(path, parts):
    """One primitive per mesh. Shared edges run through grid centres by design."""
    doc = Doc({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(parts)))}],
               "materials": [{"name": "Lino"}, {"name": "Marfil"}], "meshes": [], "nodes": []}, b"")
    position = doc.add([[x, y, 0] for x, y in SQUARE], "VEC3", minmax=True)
    indices = doc.add([0, 1, 2, 0, 2, 3], "SCALAR", component=5123)
    for i, (material, uv) in enumerate(parts):
        attrs = {"POSITION": position}
        if uv is not None:
            attrs["TEXCOORD_0"] = doc.add(uv, "VEC2")
        primitive = {"attributes": attrs, "indices": indices, "material": material}
        doc.gltf["meshes"].append({"name": f"Panel {i}", "primitives": [primitive]})
        doc.gltf["nodes"].append({"mesh": i, "translation": [i * 1.25, 0, 0]})
    path.write_bytes(doc.to_glb())
    return path


def test_material_boundaries_and_shared_edges(services, tmp_path):
    path = atlas(tmp_path / "atlas.glb", [(0, SQUARE), (1, SQUARE), (0, SQUARE)])
    original = path.read_bytes()
    assert TOOLS_BY_NAME["asset_uv_inspect"].annotations["readOnlyHint"]
    result = call_tool(services, "asset_uv_inspect", {"path": str(path)})
    a, b = result["materials"]
    assert a["coverage_pct"] == a["overlap_pct"] == b["coverage_pct"] == 100
    assert b["overlap_pct"] == 0 and result["triangles"] == 6
    assert [p["mesh"] for p in a["pieces"]] == [0, 2]
    preview = Image.open(io.BytesIO(base64.b64decode(a["preview_png"])))
    assert preview.size == (GRID, GRID) and preview.getpixel((0, 0)) == (180, 71, 31)
    assert path.read_bytes() == original


def test_missing_outside_and_flat_uv(client, tmp_path):
    path = atlas(tmp_path / "sheet.glb", [(0, None), (1, [[0, 0], [2, 0], [0, 1], [0, 1]])])
    model = import_file(client.services, str(path))
    response = client.get(f"/api/models/{model['id']}/uv-inspection")
    assert response.status_code == 200
    assert response.json() == call_tool(client.services, "asset_uv_inspect", {"id": model["id"]})
    a, b = response.json()["materials"]
    assert a["coverage_pct"] is a["overlap_pct"] is a["preview_png"] is None
    assert not a["pieces"][0]["has_uv"]
    assert b["pieces"][0]["outside_examples"] == [0]
    assert b["pieces"][0]["degenerate_examples"] == [1]
    assert b["coverage_pct"] == 75 and b["overlap_pct"] == 0
    assert client.get("/api/models/1000000/uv-inspection").status_code == 404


def test_raster_matches_independent_point_test():
    triangles = np.random.default_rng(42).uniform(-0.4, 1.4, (17, 3, 2))
    counts = np.zeros((GRID, GRID + 1), dtype=np.int32)
    _raster(triangles, counts)
    y, x = (np.indices((GRID, GRID)) + .5) / GRID
    expected = np.zeros_like(y)
    for triangle in triangles:
        signs = [(x - a[0]) * (b[1] - a[1]) > (y - a[1]) * (b[0] - a[0])
                 for a, b in zip(triangle, np.roll(triangle, 1, axis=0))]
        expected += np.all(signs, axis=0) | ~np.any(signs, axis=0)
    np.testing.assert_array_equal(counts.cumsum(axis=1)[:, :-1], expected)


def test_invalid_uv_and_unsupported_source(services, tmp_path):
    path = atlas(tmp_path / "invalid.glb", [(0, SQUARE[:3])])
    with pytest.raises(ValueError, match="GLB"):
        inspect_uv(services, path=str(path))
    other = tmp_path / "none.stl"
    other.write_bytes(b"")
    with pytest.raises(ValueError, match="GLB"):
        inspect_uv(services, path=str(other))
