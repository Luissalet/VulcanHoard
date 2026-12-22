"""Cuts and additions over a part: the file stays, the result is one variant, an agent's edits wait as a proposal."""
import math

import pytest
import trimesh
from fastapi.testclient import TestClient

from vulcan import solids
from vulcan.config import Config
from vulcan.main import create_app

HOLE = {"op": "cut", "shape": {"type": "drill", "at": [0, 0, 20], "direction": [0, 0, 1], "diameter": 6}, "label": "Agujero"}
FOOT = {"op": "add", "shape": {"type": "translate", "offset": [30, 0, -5], "child": {"type": "box", "size": [20, 40, 10]}}, "label": "Pestaña"}


@pytest.fixture
def client(tmp_path):
    folder = tmp_path / "piezas"
    folder.mkdir()
    trimesh.creation.box((40, 40, 40)).apply_translation((0, 0, 0)).export(folder / "taco.stl")
    app = create_app(Config(data_dir=tmp_path / "data", scan_workers=1, watch=False, autostart=False))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.services.token
        client.services = app.state.services
        client.file = folder / "taco.stl"
        client.model = client.post("/api/agent/call", json={"name": "model_import_file", "arguments": {"path": str(client.file)}}).json()["id"]
        yield client


def call(client, tool, _status=200, _headers=None, **arguments):
    answer = client.post("/api/agent/call", json={"name": tool, "arguments": arguments}, headers=_headers)
    assert answer.status_code == _status, answer.text
    return answer.json()


def test_a_person_cuts_a_hole_and_takes_it_back(client):
    before = client.file.read_bytes()
    seen = client.post(f"/api/models/{client.model}/edits/preview", json={"edits": [HOLE]}).json()
    assert seen["removed_mm3"] == pytest.approx(math.pi * 9 * 40, rel=0.02) and seen["added_mm3"] == 0
    assert seen["weight_change_g"] < 0 or seen["after"]["surface_mm2"] > seen["before"]["surface_mm2"]
    assert set(seen["meshes"]) == {"common", "removed"} and client.get(seen["meshes"]["removed"]).status_code == 200
    kept = client.post(f"/api/models/{client.model}/edits", json=HOLE).json()
    result = client.services.models.get(kept["output_id"])
    assert result["volume_cm3"] == pytest.approx(64 - math.pi * 9 * 40 / 1000, rel=0.01) and result["watertight"]
    assert client.file.read_bytes() == before
    piece = client.get(f"/api/models/{client.model}/piece").json()
    assert {v["id"] for v in piece["variants"]} == {client.model, kept["output_id"]}
    # the page of the result speaks of the same list
    assert client.get(f"/api/models/{kept['output_id']}/edits").json()["model_id"] == client.model
    gone = client.delete(f"/api/models/{client.model}/edits/{kept['added']}").json()
    assert gone["edits"] == [] and client.services.models.get(kept["output_id"]) is None


def test_an_agent_proposes_three_edits_and_the_person_keeps_two(client):
    made = call(client, "piece_edit", id=client.model, request="Que se pueda atornillar", image=True,
                edits=[HOLE, FOOT, {"op": "trim", "shape": {"axis": "z", "at": 15, "keep": "below"}}])
    assert made["applied"] is False and len(made["changes"]) == 3 and made["_image"]["mime"] == "image/png"
    assert made["after"]["bbox_mm"] == [60, 40, 35]
    assert client.services.models.get(client.model)["volume_cm3"] == 64 and client.get(f"/api/models/{client.model}/edits").json()["edits"] == []
    proposal = client.get(f"/api/family/proposals/{made['proposal']}").json()
    hole, foot, trim = proposal["changes"]
    assert trim["label"] == "Corte plano en Z = 15 mm" and proposal["status"] == "ready"
    only = client.get(f"/api/models/{client.model}/part-changes", params={"only": hole["id"]}).json()
    assert only["shown"] == [hole["id"]] and only["added_mm3"] == 0
    done = client.post(f"/api/family/proposals/{made['proposal']}/decide", json={"keep": [hole["id"], foot["id"]], "discard": [trim["id"]]}).json()
    assert len(done["kept"]) == 2 and done["failed"] == []
    state = client.get(f"/api/models/{client.model}/edits").json()
    assert [e["label"] for e in state["edits"]] == ["Agujero", "Pestaña"]
    assert client.services.models.get(state["output_id"])["bbox"] == pytest.approx([60, 40, 40], abs=0.01)
    client.post(f"/api/family/proposals/{made['proposal']}/undo", json={"changes": [hole["id"]]})
    assert [e["label"] for e in client.get(f"/api/models/{client.model}/edits").json()["edits"]] == ["Pestaña"]


def test_a_cad_part_changes_by_parameters_without_moving(client):
    spec = {"name": "Placa", "params": {"grosor": {"value": 4, "min": 2, "max": 12}, "ancho": 30},
            "root": {"type": "box", "size": [50, "$ancho", "$grosor"], "center": False}}
    part = call(client, "cad_from_text", spec=spec)
    assert client.services.models.get(part["id"])["name"] == "Placa"
    out = call(client, "cad_regenerate", id=part["id"], params={"grosor": 6, "ancho": 40}, _headers={"X-Hoard-Mode": "propose", "X-Agent-Session": "s1"})
    assert out["proposal"]["pending"] == 2 and client.get(f"/api/cad/{part['id']}").json()["measures"]["bbox_mm"] == [50, 30, 4]
    seen = client.get(f"/api/models/{part['id']}/part-changes").json()
    assert seen["added_mm3"] == pytest.approx(50 * 40 * 6 - 50 * 30 * 4) and seen["removed_mm3"] == 0
    proposal = client.get(f"/api/family/proposals/{out['proposal']['id']}").json()
    client.post(f"/api/family/proposals/{proposal['id']}/decide", json={"keep": [next(c["id"] for c in proposal["changes"] if c["path"] == "params/grosor")]})
    assert client.get(f"/api/cad/{part['id']}").json()["measures"]["bbox_mm"] == [50, 30, 6]
    bad = client.post("/api/agent/call", json={"name": "cad_regenerate", "arguments": {"id": part["id"], "params": {"grosor": 40}}}, headers={"X-Hoard-Mode": "propose"})
    assert bad.status_code == 400 and "outside the allowed range" in bad.text


def test_words_and_geometry_go_in_the_same_proposal(client):
    headers = {"X-Agent-Session": "s2"}
    call(client, "proposal_open", uri=f"hoard://vulcan/model/{client.model}", request="Prepárala", _headers=headers)
    call(client, "model_note", id=client.model, notes="Imprimir tumbada.", _headers=headers)
    call(client, "piece_edit", id=client.model, edits=[HOLE], _headers=headers)
    proposal = client.get("/api/family/proposals", params={"uri": f"hoard://vulcan/model/{client.model}"}).json()["proposals"][0]
    assert proposal["counts"]["pending"] == 2 and client.services.models.get(client.model)["notes"] == ""
    client.post(f"/api/family/proposals/{proposal['id']}/decide", json={"keep": "all"})
    assert client.services.models.get(client.model)["notes"] == "Imprimir tumbada." and len(client.get(f"/api/models/{client.model}/edits").json()["edits"]) == 1


def test_what_cannot_be_built_is_said_and_nothing_is_kept(client):
    everything = {"op": "cut", "shape": {"type": "box", "size": [100, 100, 100]}}
    answer = client.post(f"/api/models/{client.model}/edits", json=everything)
    assert answer.status_code == 400 and "leaves nothing" in answer.text
    assert client.get(f"/api/models/{client.model}/edits").json()["edits"] == []
    assert client.post(f"/api/models/{client.model}/edits", json={"op": "cut", "shape": {"type": "fillet"}}).status_code == 400
    call(client, "piece_edit", 400, id=client.model, edits=[everything])
    assert client.get("/api/family/proposals").json()["proposals"] == []


def test_small_defects_are_closed_and_large_holes_refused():
    mesh = trimesh.creation.icosphere(subdivisions=3, radius=10)
    mesh.update_faces([i != 5 for i in range(len(mesh.faces))])
    assert solids.part(mesh.vertices, mesh.faces).volume() > 4000
    half = mesh.slice_plane((0, 0, 0), (0, 0, 1))
    half.update_faces([i % 9 != 0 for i in range(len(half.faces))])
    with pytest.raises(solids.SolidError):
        solids.part(half.vertices, half.faces)


def test_another_part_joins_and_the_scale_grows_on_the_bed(client):
    grown = client.post(f"/api/models/{client.model}/edits/preview", json={"edits": [{"op": "scale", "shape": {"factor": 1.5}}]}).json()
    assert grown["after"]["bbox_mm"] == [60, 60, 60] and grown["after"]["min_mm"][2] == grown["before"]["min_mm"][2]
    joined = client.post(f"/api/models/{client.model}/edits/preview", json={"edits": [
        {"op": "add", "shape": {"type": "model", "model_id": client.model, "at": [0, 0, 20], "scale": 0.5}}]}).json()
    assert joined["added_mm3"] == pytest.approx(8000, rel=0.001) and joined["after"]["bbox_mm"] == [40, 40, 60]


def test_calls_of_one_session_are_kept_in_the_order_they_were_said(client):
    slab = {"op": "trim", "shape": {"axis": "z", "at": 15, "keep": "below"}, "label": "Rebaje"}
    for edit in (HOLE, FOOT, slab):
        out = call(client, "piece_edit", id=client.model, edits=[edit], _headers={"X-Hoard-Mode": "propose", "X-Agent-Session": "s"})
    proposal = client.get(f"/api/family/proposals/{out['proposal']['id']}").json()
    client.post(f"/api/family/proposals/{proposal['id']}/decide", json={"keep": [c["id"] for c in proposal["changes"]]})
    kept = client.get(f"/api/models/{client.model}/edits").json()
    assert [e["label"] for e in kept["edits"]] == ["Agujero", "Pestaña", "Rebaje"] and kept["output_id"]


def test_an_import_from_a_folder_above_does_not_block_the_part_with_its_changes(client, tmp_path):
    trimesh.creation.box((5, 5, 5)).export(tmp_path / "suelto.stl")
    call(client, "model_import_file", path=str(tmp_path / "suelto.stl"))
    assert client.post(f"/api/models/{client.model}/edits", json=HOLE).json()["output_id"]


def test_an_edit_whose_file_cannot_be_written_is_not_left_in_the_list(client, monkeypatch):
    from vulcan import piece_edits

    def broken(*_):
        raise OSError("disco lleno")
    monkeypatch.setattr(piece_edits.atomic, "write_bytes_atomic", broken)
    with pytest.raises(OSError):
        client.post(f"/api/models/{client.model}/edits", json=HOLE)
    assert client.get(f"/api/models/{client.model}/edits").json()["edits"] == []


def test_other_numbers_of_a_recipe_are_seen_before_they_are_kept(client):
    spec = {"name": "Taco", "units": "mm", "params": {"ancho": 20}, "root": {"type": "box", "size": ["ancho", 20, 10]}}
    part = call(client, "cad_from_text", spec=spec)
    seen = client.post(f"/api/models/{part['id']}/edits/preview", json={"params": {"ancho": 30}}).json()
    assert seen["after"]["bbox_mm"] == [30, 20, 10] and seen["added_mm3"] == pytest.approx(2000)
    assert client.get(f"/api/models/{part['id']}").json()["bbox"] == [20, 20, 10]
    assert client.get(f"/api/models/{part['id']}").json()["has_recipe"] and not client.get(f"/api/models/{client.model}").json()["has_recipe"]
    assert client.post(f"/api/models/{part['id']}/edits/preview", json={"params": {"alto": 3}}).status_code == 400


def test_a_hole_is_understood_as_it_is_said():
    from vulcan.piece_edit_tools import PieceEditArgs
    said = PieceEditArgs(id="hoard://vulcan/model/7", edits=[{"op": "hole", "at": [1, 2, 3], "direction": [0, 0, 1], "diameter_mm": 4}])
    assert said.id == 7 and said.edits[0].op == "cut" and said.edits[0].shape == {"type": "drill", "at": [1, 2, 3], "direction": [0, 0, 1], "diameter": 4}
    strict = PieceEditArgs(id=7, edits=[{"op": "cut", "shape": {"type": "box", "size": [1, 1, 1]}, "label": "Hueco"}])
    assert strict.edits[0].shape == {"type": "box", "size": [1, 1, 1]} and strict.edits[0].label == "Hueco"
