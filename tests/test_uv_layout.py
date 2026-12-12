"""Planar atlas variants, pixel guides and data preservation."""
import io
from pathlib import Path

import numpy as np
from PIL import Image
import pytest
import trimesh

from vulcan.agent_tools import call_tool
from vulcan.asset_animation import Doc
from vulcan.family_tools import import_file
from vulcan.uv_layout import _unfold


def panels(path, modify=None):
    doc = Doc({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0, 1, 2]}],
               "materials": [{"name": "Stone"}, {"name": "Wood"}], "meshes": [], "nodes": []}, b"")
    for i, size in enumerate((2, 1, 2)):
        position = doc.add([[0, 0, 0], [size, 0, 0], [size, size, 0], [0, size, 0]], "VEC3", minmax=True)
        attrs = {"POSITION": position, "NORMAL": doc.add([[0, 0, 1]] * 4, "VEC3"),
                 "COLOR_0": doc.add([[1, 0, 0, 1], [1, 1, 0, 1], [0, 0, 1, 1], [1, 1, 1, 1]], "VEC4")}
        if i != 1:
            attrs["TEXCOORD_0"] = doc.add([[0, 0], [1, 0], [1, 1], [0, 1]], "VEC2")
        primitive = {"attributes": attrs, "indices": doc.add([0, 1, 2, 0, 2, 3], "SCALAR", component=5123),
                     "material": int(i == 2)}
        doc.gltf["meshes"].append({"name": f"Panel {i}", "primitives": [primitive]})
        doc.gltf["nodes"].append({"mesh": i, "translation": [i * 3, 0, 0]})
    if modify:
        modify(doc)
    path.write_bytes(doc.to_glb())
    return path


def expanded(doc, index, name):
    part = doc.gltf["meshes"][index]["primitives"][0]
    return doc.read(part["attributes"][name])[doc.read(part["indices"]).astype(int)]


def test_variant_and_templates_match_glb(client, tmp_path):
    (tmp_path / "sources").mkdir()
    path = panels(tmp_path / "sources" / "boards.glb")
    original = path.read_bytes()
    source = import_file(client.services, str(path))
    report = call_tool(client.services, "asset_uv_layout", {"id": source["id"], "resolution": 512}, cap=False)
    assert source["id"] != report["id"]
    record = client.services.models.get(report["id"])
    assert record["source_ref"] == source["ref"] and record["name"].endswith("UV 512")
    assert path.read_bytes() == original
    assert [g["islands"] for g in report["materials"]] == [2, 1]
    assert all(g["overlap_pct"] == 0 for g in report["materials"])
    again = client.get(f"/api/models/{report['id']}/uv-inspection").json()
    assert again["layout"] == report
    assert all(p["has_uv"] and not p["outside"] and not p["degenerate"]
               for g in again["materials"] for p in g["pieces"])
    variant = Doc.load(Path(client.services.models.get(report["id"])["path"]))
    before = Doc.load(path)
    assert variant.gltf["nodes"] == before.gltf["nodes"]
    assert client.get(report["glb_url"]).content.startswith(b"glTF")
    for i, size in enumerate((2, 1, 2)):
        for name in ("POSITION", "NORMAL", "COLOR_0"):
            np.testing.assert_array_equal(expanded(variant, i, name), expanded(before, i, name))
        uv = expanded(variant, i, "TEXCOORD_0")
        assert uv[0][1] > uv[2][1]  # PNG rows point down.
        assert np.linalg.norm(uv[1] - uv[0]) * 512 / size == pytest.approx(report["texels_per_m"], abs=.001)
        image = Image.open(io.BytesIO(client.get(report["materials"][int(i == 2)]["template_url"]).content))
        assert image.size == (512, 512) and image.mode == "RGBA"
        assert image.getpixel((0, 0))[3] == 0
        for x, y in (uv * 512).astype(int):
            assert image.getpixel((int(x), int(y)))[3] == 255
    assert client.get(f"/api/models/{source['id']}/uv-layout/0.png").status_code == 404
    # A replacement made outside the library must not be paired with stale wireframes.
    Path(client.services.models.get(report["id"])["path"]).write_bytes(original)
    assert client.get(report["materials"][0]["template_url"]).status_code == 404
    assert "layout" not in client.get(f"/api/models/{report['id']}/uv-inspection").json()


def test_faceted_model_has_one_density_and_no_foldover(tmp_path):
    from shapely import polygons, union_all

    mesh = trimesh.creation.icosphere(subdivisions=2)
    path = tmp_path / "facets.glb"
    mesh.export(path)
    doc = Doc.load(path)
    before = expanded(doc, 0, "POSITION")
    density, islands = _unfold(doc, 1024)
    assert sum(islands.values()) == len(mesh.faces)
    path.write_bytes(doc.to_glb())
    variant = Doc.load(path)
    np.testing.assert_array_equal(expanded(variant, 0, "POSITION"), before)
    uv = expanded(variant, 0, "TEXCOORD_0").reshape(-1, 3, 2)
    areas = np.array([face.area for face in polygons(uv)])
    assert areas.sum() == pytest.approx(union_all(polygons(uv)).area, abs=1e-10)
    np.testing.assert_allclose(np.sqrt(areas / mesh.area_faces) * 1024, density, rtol=2e-5)
    assert uv.min() >= 2 / 1024 and uv.max() <= 1 - 2 / 1024


def test_cube_seams_and_repeated_builds(client, tmp_path):
    (tmp_path / "sources").mkdir()
    path = tmp_path / "sources" / "cube.glb"
    trimesh.creation.box(extents=(1, 2, 3)).export(path)
    source = import_file(client.services, str(path))
    url = f"/api/models/{source['id']}/uv-layout"
    first = client.post(url)
    assert first.status_code == 200, first.text
    report = first.json()
    assert report["materials"][0]["islands"] == 6
    assert report["materials"][0]["overlap_pct"] == 0
    second = client.post(url).json()
    assert second["sha256"] == report["sha256"]
    assert client.post(url + "?resolution=777").status_code == 400
    assert client.post("/api/models/999999/uv-layout").status_code == 404


@pytest.mark.parametrize("change", [
    lambda g: g.update(textures=[{"source": 0}]),
    lambda g: g.update(animations=[{}]),
    lambda g: g.update(extensionsUsed=["EXT_meshopt_compression"]),
    lambda g: g["nodes"][0].update(scale=[2, 1, 1]),
    lambda g: g["nodes"].append({"mesh": 1}),
    lambda g: g["meshes"][0]["primitives"][0]["attributes"].update(TANGENT=0),
    lambda g: g["meshes"][0]["primitives"][0]["attributes"].update(TEXCOORD_1=0),
])
def test_reject_unsupported_data_without_changing_original(tmp_path, change):
    path = panels(tmp_path / "complex.glb")
    before = path.read_bytes()
    doc = Doc.load(path)
    change(doc.gltf)
    with pytest.raises(ValueError):
        _unfold(doc, 1024)
    assert path.read_bytes() == before
