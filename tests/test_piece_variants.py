"""Variants of one piece: grouping, comparison, reception from other apps and delivery to them."""
import hashlib
import io

import numpy as np
import pytest
import trimesh
from PIL import Image

from fixtures import cube
from vulcan import variants
from vulcan.agent_tools import call_tool

ATLAS = "hoard://atlas/project/demo"


def painted_3mf(size=(20, 20, 20), unit="millimeter", colours=("#C04020", "#2050A0")):
    mesh = cube(size)
    vertices = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in mesh.vertices)
    triangles = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}" pid="1" p1="{i % 2}"/>' for i, (a, b, c) in enumerate(mesh.faces))
    bases = "".join(f'<base name="{c}" displaycolor="{c}"/>' for c in colours)
    model = (f'<?xml version="1.0" encoding="UTF-8"?><model unit="{unit}" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<resources><basematerials id="1">{bases}</basematerials><object id="2" type="model"><mesh><vertices>{vertices}</vertices>'
             f'<triangles>{triangles}</triangles></mesh></object></resources><build><item objectid="2"/></build></model>')
    out = io.BytesIO()
    import zipfile
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        archive.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                         '<Relationship Target="/3D/3dmodel.model" Id="r" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        archive.writestr("3D/3dmodel.model", model)
    return out.getvalue()


@pytest.fixture
def family(monkeypatch):
    """The shared files and the receiving apps, in memory."""
    files, calls, answers = {}, [], {}
    monkeypatch.setattr(variants.fam_open, "apps", lambda *a, **k: {"atlas": {"name": "Atlas", "url": "http://atlas.test"}})

    class Opener:
        def open(self, url, timeout=None):
            return io.BytesIO(files[url.rsplit("/", 1)[-1]][0])

    monkeypatch.setattr(variants.urllib.request, "build_opener", lambda *a: Opener())

    def put(name, data):
        identity = f"f{len(files) + 1}"
        files[identity] = (data, name)
        return {"file": {"uri": f"hoard://atlas/file/{identity}", "revision": "1"}, "mime": "application/octet-stream",
                "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)}

    uploads = {}

    def call(app, tool, arguments=None, *, timeout=0):
        calls.append((app, tool, arguments))
        if tool == "atlas_projects":
            return {"ok": True, "result": {"projects": [{"id": "demo", "name": "Demo", "sphere": "work", "created": 7}]}}
        if tool == "atlas_file_download":
            data, name = files[arguments["file_id"]]
            return {"ok": True, "result": {"download_url": f"/files/{arguments['file_id']}", "filename": name}}
        if tool == "atlas_file_upload":
            import base64
            buffer = uploads.setdefault(arguments["upload_id"], bytearray())
            assert arguments["offset"] == len(buffer)
            buffer += base64.b64decode(arguments["data"])
            if len(buffer) < arguments["size"]:
                return {"ok": True, "result": {"written": len(buffer)}}
            return {"ok": True, "result": {"file": put(arguments["name"], bytes(buffer))["file"]}}
        return answers[(app, tool)](arguments)

    monkeypatch.setattr(variants.family, "call", call)
    return type("Family", (), {"put": staticmethod(put), "calls": calls, "answers": answers, "files": files})


def library_cube(services, tmp_path, name="bracket", size=(20, 20, 20)):
    folder = tmp_path / "parts"
    folder.mkdir(exist_ok=True)
    path = folder / f"{name}.stl"
    cube(size).export(path)
    return call_tool(services, "model_import_file", {"path": str(path)})["id"]


def deliver(services, family, data, name, **payload):
    request = {"v": 1, "request_id": payload.pop("request_id", "r1"), "flow_id": "f",
               "origin": {"uri": payload.pop("origin", "hoard://nikias/project/p1"), "revision": "a"}, "scope": {"sphere": "work"},
               "project": {"uri": ATLAS, "revision": "7"}, "payload": {"geometry": family.put(name, data), "unit": "mm", **payload}}
    return request, call_tool(services, "catalogue_variant", request)


def test_a_coloured_variant_is_catalogued_next_to_its_original_once(services, tmp_path, family):
    base = library_cube(services, tmp_path)
    picture = io.BytesIO()
    Image.new("RGB", (32, 32), (192, 64, 32)).save(picture, "PNG")
    request, answer = deliver(services, family, painted_3mf(), "bracket-variant.3mf", preview=family.put("look.png", picture.getvalue()),
                              variant_of={"uri": f"hoard://vulcan/model/{base}", "revision": "x"})
    assert answer["status"] == "done" and answer["details"]["kind"] == "colour" and answer["details"]["linked"]
    variant = variants.model_id_of(answer["result"]["uri"])
    stored = services.models.get(variant)
    assert stored["name"] == "Bracket variant"
    assert answer["result"]["revision"] == stored["sha256"] and stored["volume_cm3"] == pytest.approx(8)
    assert call_tool(services, "catalogue_variant", request) == answer
    assert call_tool(services, "family_delivery_get", {"request_id": "r1"}) == answer
    changed = {**request, "flow_id": "other"}
    assert call_tool(services, "catalogue_variant", changed)["code"] == "request_mismatch"

    piece = call_tool(services, "piece_get", {"uri": answer["result"]["uri"]})
    assert [row["id"] for row in piece["variants"]] == [base, variant] and piece["base_id"] == base
    row = piece["variants"][1]
    assert row["kind"] == "colour" and row["palette"] == ["#C04020", "#2050A0"] and row["preview_url"]
    assert row["origin"]["uri"] == "hoard://nikias/project/p1" and piece["project"]["uri"] == ATLAS
    difference = call_tool(services, "piece_compare", {"a": base, "b": variant, "surface": True})
    assert difference["same_shape"] and difference["colours"]["only_b"] == row["palette"]
    assert difference["surface"]["within_tolerance"] and all(m["delta"] == 0 for m in difference["measures"] if m["key"] != "triangles")


@pytest.mark.parametrize(("unit", "name"), [("cm", "part.stl"), ("cm", "part.3mf"), ("cm", "part.obj"), ("m", "part.glb"), ("mm", "part.glb")])
def test_received_geometry_is_stored_at_its_real_size(services, tmp_path, family, unit, name):
    side = {"cm": 2, "m": 0.02, "mm": 20}[unit]
    data = painted_3mf((side,) * 3) if name.endswith("3mf") else cube((side,) * 3).export(file_type=name[-3:])
    _, answer = deliver(services, family, data if isinstance(data, bytes) else data.encode(), name, unit=unit)
    assert answer["status"] == "done", answer
    assert answer["details"]["bbox_mm"] == pytest.approx([20, 20, 20], abs=0.01) and answer["details"]["watertight"]


def test_tampered_bytes_are_refused_and_a_second_revision_joins_the_piece(services, tmp_path, family):
    data = cube((10, 10, 10)).export(file_type="stl")
    broken = family.put("a.stl", data) | {"sha256": "0" * 64}
    request = {"v": 1, "request_id": "bad", "origin": {"uri": "hoard://phidias/project/q", "revision": "1"},
               "payload": {"geometry": broken, "unit": "mm"}}
    assert call_tool(services, "catalogue_variant", request)["code"] == "revision_unavailable"
    _, first = deliver(services, family, data, "q.stl", request_id="one", origin="hoard://phidias/project/q")
    _, second = deliver(services, family, cube((10, 10, 14)).export(file_type="stl"), "q.stl", request_id="two", origin="hoard://phidias/project/q")
    ids = [variants.model_id_of(item["result"]["uri"]) for item in (first, second)]
    piece = variants.piece(services, ids[1])
    assert [row["id"] for row in piece["variants"]] == ids
    assert piece["variants"][1]["kind"] == "geometry" and piece["variants"][1]["changes"]["volume_pct"] == pytest.approx(40)


def test_linking_by_hand_and_taking_a_variant_out(services, tmp_path, family):
    a, b = library_cube(services, tmp_path), library_cube(services, tmp_path, "tall", (20, 20, 30))
    linked = call_tool(services, "piece_link", {"id": b, "variant_of": a, "label": "tall"})
    assert linked["count"] == 2 and linked["variants"][1]["label"] == "tall"
    with pytest.raises(ValueError):
        call_tool(services, "piece_link", {"id": a, "variant_of": b})
    assert call_tool(services, "piece_link", {"id": b})["count"] == 1
    call_tool(services, "model_simplify", {"id": a, "ratio": 1.0, "mode": "attribute"})
    group = variants.piece(services, a)     # the variants Vulcan writes join on their own
    assert group["count"] == 2 and variants.unlink(services, group["variants"][1]["id"])["count"] == 1


def test_a_variant_is_sent_with_its_exact_geometry_and_the_answer_stays_on_the_piece(services, tmp_path, family):
    model = library_cube(services, tmp_path, size=(10, 20, 30))
    seen = []

    def done(app, kind):
        def answer(arguments):
            seen.append(arguments)
            return {"ok": True, "result": {"status": "done", "request_id": arguments["request_id"], "outputs": [], "details": {},
                                           "result": {"uri": f"hoard://{app}/{kind}/1", "revision": "1"}}}
        return answer

    family.answers.update({("maxwell", "maxwell_from_variant"): done("maxwell", "record"), ("phidias", "remodel_mesh"): done("phidias", "project"),
                           ("dantzig", "plan_from_parts"): done("dantzig", "problem"), ("nikias", "colour_mesh"): done("nikias", "project")})
    thermal = {"id": model, "to": "thermal", "project": ATLAS, "material": "PETG", "ambient_c": 35}
    answer = call_tool(services, "variant_send", thermal)
    assert answer["status"] == "done" and call_tool(services, "variant_send", thermal)["repeated"] and len(seen) == 1
    sha = services.models.get(model)["sha256"]
    assert seen[0]["origin"] == {"uri": f"hoard://vulcan/model/{model}", "revision": sha} and seen[0]["scope"] == {"sphere": "work"}
    sent, _ = family.files[seen[0]["payload"]["mesh"]["file"]["uri"].rsplit("/", 1)[-1]]
    assert trimesh.load(io.BytesIO(sent), file_type="stl").extents == pytest.approx([10, 20, 30])

    call_tool(services, "variant_send", {"id": model, "to": "remodel"})     # the project is remembered
    sent, name = family.files[seen[1]["payload"]["mesh"]["file"]["uri"].rsplit("/", 1)[-1]]
    assert name.endswith(".obj") and trimesh.load(io.BytesIO(sent), file_type="obj").extents == pytest.approx([10, 20, 30])
    call_tool(services, "variant_send", {"id": model, "to": "batch", "quantity": 4, "requested_by": "2027-01-15"})
    assert seen[2]["payload"]["parts"][0]["part_ref"]["revision"] == sha and seen[2]["payload"]["quantity"] == 4
    results = variants.piece(services, model)["variants"][0]["results"]
    assert {row["to"]: row["result"]["uri"] for row in results} == {
        "thermal": "hoard://maxwell/record/1", "remodel": "hoard://phidias/project/1", "batch": "hoard://dantzig/problem/1"}


def test_separate_bodies_travel_as_regions(services, tmp_path, family):
    both = trimesh.util.concatenate([cube((10, 10, 10)), cube((4, 4, 4)).apply_translation([20, 0, 0])])
    regions = variants.body_regions(both)
    assert [len(row["face_indices"]) for row in regions] == [12, 12]
    assert sorted(i for row in regions for i in row["face_indices"]) == list(range(24))


def test_a_lost_answer_is_recovered_before_sending_again(services, tmp_path, family):
    model = library_cube(services, tmp_path)
    family.answers[("shannon", "attach_enclosure")] = lambda arguments: {"ok": False, "error": "timeout"}
    args = {"id": model, "to": "enclosure", "project": ATLAS, "design": "hoard://shannon/record/s1"}
    first = call_tool(services, "variant_send", args)
    assert (first["status"], first["code"], first["retryable"]) == ("failed", "destination_unavailable", True)
    kept = {"status": "done", "request_id": first["request_id"], "result": {"uri": "hoard://shannon/record/s1", "revision": "2"}, "outputs": [], "details": {}}
    family.answers[("shannon", "family_delivery_get")] = lambda arguments: {"ok": True, "result": kept}
    assert call_tool(services, "variant_send", args)["result"]["revision"] == "2"
    assert [tool for _, tool, _ in family.calls].count("attach_enclosure") == 1
