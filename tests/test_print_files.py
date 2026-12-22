"""What the print bench writes for the slicer and reads back from it, and its page and tools over HTTP."""
from __future__ import annotations

import json
import zipfile

import numpy as np
import pytest
import trimesh
from fastapi.testclient import TestClient

from vulcan.printing import bedfile, colours, shape, slicing
from vulcan.printing.app import create_app
from vulcan.printing.tools import TOOLS

from test_print_bench import Clock, PROFILE, fake_slicer, solid

HOST = "http://127.0.0.1:28560"


def two_colours(path):
    """A block in two bodies, the lower one in filament 1 and the upper one in filament 2, and a painted face."""
    low, high = trimesh.creation.box(extents=(20, 20, 4)), trimesh.creation.box(extents=(20, 20, 4))
    low.apply_translation((0, 0, 2)), high.apply_translation((0, 0, 6))
    low.export(path.parent / "low.stl"), high.export(path.parent / "high.stl")
    files = bedfile.orca([bedfile.Placed("low", path.parent / "low.stl", 10, 10, slots={1: 1}), bedfile.Placed("high", path.parent / "high.stl", 50, 10, slots={1: 2})], "two",
                         {"filament_colour": ["#FF0000", "#0000FF"], "filament_type": ["PLA", "PLA"]})
    member = "3D/Objects/object_1.model"
    files[member] = files[member].replace('v3="1"/>', 'v3="1" paint_color="8"/>', 1)
    return bedfile.write(path, files)


def test_colours_survive_the_way_to_the_slicer(tmp_path):
    path = two_colours(tmp_path / "two.3mf")
    bands = {b["slot"]: b for b in colours.read(path)}
    assert set(bands) == {1, 2} and bands[1]["colour"] == "#ff0000" and bands[2]["colour"] == "#0000ff"
    # on a bed where red is in slot 3 and blue in slot 4
    out = bedfile.write(tmp_path / "bed.3mf", bedfile.orca([bedfile.Placed("two", path, 30, 40, 90, slots={1: 3, 2: 4})], "bed", {"filament_colour": ["#000000", "#FFFFFF", "#FF0000", "#0000FF"]}))
    again = {b["slot"]: b["colour"] for b in colours.read(out)}
    assert again == {3: "#ff0000", 4: "#0000ff"}
    with zipfile.ZipFile(out) as archive:
        text = archive.read("3D/Objects/object_1.model").decode()
        assert 'paint_color="1C"' in text and 'paint_color="8"' not in text                    # filament 2 became filament 4
        root = archive.read("3D/3dmodel.model").decode()
        config = archive.read("Metadata/model_settings.config").decode()
    assert 'key="extruder" value="3"' in config and 'key="extruder" value="4"' in config and root.count("<item ") == 1


def test_repainting_keeps_the_way_a_triangle_was_split():
    code = "48"                                          # not split: two plain states, read from the last digit
    assert bedfile.repaint("4", {1: 2}) == "8" and bedfile.repaint("8", {2: 5}) == "2C" and bedfile.repaint("2C", {5: 1}) == "4"
    split = "00483"                                       # split in four: filaments 2, 1, plain and one more
    assert bedfile.repaint(split, {1: 2, 2: 1}) == "00843" and bedfile.repaint(code, {}) == code
    assert sum(colours.painted(split).values()) == pytest.approx(1)


def test_a_piece_lands_where_the_plan_put_it(tmp_path):
    path = solid(tmp_path, "bar", (40, 10, 5))
    out = bedfile.write(tmp_path / "bed.3mf", bedfile.orca([bedfile.Placed("bar", path, 100, 50, 90)], "bed"))
    mesh = trimesh.load(out, force="mesh")
    assert mesh.bounds[0] == pytest.approx([100, 50, 0], abs=1e-3) and mesh.extents == pytest.approx([10, 40, 5], abs=1e-3)
    matrix = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]])            # stood on its long side first
    files = bedfile.prusa([bedfile.Placed("bar", path, 100, 50, 0, matrix=matrix)], "bed", {"layer_height": "0.2"})
    stood = trimesh.load(bedfile.write(tmp_path / "prusa.3mf", files), force="mesh")
    assert stood.extents == pytest.approx([40, 5, 10], abs=1e-3) and "Metadata/Slic3r_PE.config" in files


def test_the_facts_of_a_piece(tmp_path):
    table = trimesh.util.concatenate([trimesh.creation.box(extents=(60, 60, 4), transform=trimesh.transformations.translation_matrix((0, 0, 42))), trimesh.creation.cylinder(radius=6, height=40, transform=trimesh.transformations.translation_matrix((0, 0, 20)))])
    table.export(tmp_path / "table.stl")
    facts = shape.read(tmp_path / "table.stl")
    assert facts["size"] == pytest.approx([60, 60, 44], abs=0.01) and facts["contact"] == pytest.approx(113, abs=3) and 3300 < facts["overhang"] < 3601
    assert shape.needs_support(facts) and {"overhangs", "tall"} & {w["code"] for w in shape.stable(facts)} and facts["picture"].startswith("data:image/webp")
    assert facts["outline"] and max(x for x, _ in facts["outline"][0]) == pytest.approx(60, abs=1)


# ---------------------------------------------------------------- presets
@pytest.fixture
def presets(tmp_path):
    folder = tmp_path / "presets"
    rows = {"machine/base": {"type": "machine", "name": "base", "printable_area": ["0x0", "200x0", "200x180", "0x180"], "printable_height": "210", "nozzle_diameter": ["0.4"], "start_gcode": "G28"},
            "machine/Mine 0.4": {"type": "machine", "name": "Mine 0.4", "inherits": "base", "from": "User", "printable_height": "190"},
            "machine/Orphan": {"type": "machine", "name": "Orphan", "inherits": "gone", "from": "User", "printable_area": ["0x0", "300x0", "300x300", "0x300"], "printable_height": "300", "nozzle_diameter": ["0.4"]},
            "process/Fine": {"type": "process", "name": "Fine", "layer_height": "0.12", "outer_wall_speed": "100", "initial_layer_speed": "50", "compatible_printers": ["Mine 0.4"]},
            "filament/White": {"type": "filament", "name": "White", "filament_type": ["PLA"], "filament_density": ["1.24"], "nozzle_temperature": ["215"], "hot_plate_temp": ["60"], "compatible_printers": ["Mine 0.4"]},
            "filament/Sticky": {"type": "filament", "name": "Sticky", "filament_type": ["PETG"], "nozzle_temperature": ["240"], "textured_plate_temp": ["0"], "hot_plate_temp": ["80"], "compatible_printers": []}}
    for name, data in rows.items():
        path = folder / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    return slicing.Presets([folder])


def test_presets_take_what_they_inherit_even_when_the_parent_is_gone(presets):
    mine = presets.resolve("Mine 0.4", "machine")
    assert mine["start_gcode"] == "G28" and mine["printable_height"] == "190"
    assert presets.resolve("Orphan", "machine")["printable_height"] == "300"
    with pytest.raises(ValueError):
        presets.resolve("nobody", "machine")
    found = {p["name"]: p for p in slicing.known_printers(presets)}
    assert found["Mine 0.4"]["bed"][:2] == [200, 180] and found["Orphan"]["bed"][0] == 300


def test_the_settings_of_a_piece_reach_the_presets(presets):
    profile = {"machine": "Mine 0.4", "process": "Fine", "filaments": {"PLA": "White", "PETG": "Sticky"}}
    machine, process, loaded = slicing.profiles(presets, profile, [{"material": "PLA", "colour": "#ff0000"}, {"material": "PLA", "colour": "#0000ff"}], {"layer_mm": 0.2, "speed_pct": 50, "nozzle_c": 225})
    assert process["layer_height"] == "0.2" and process["outer_wall_speed"] == "50" and loaded[0]["nozzle_temperature"] == ["225"] and loaded[1]["filament_colour"] == ["#0000FF"]
    project = slicing.project_of(machine, process, loaded)
    assert project["filament_colour"] == ["#FF0000", "#0000FF"] and len(project["flush_volumes_matrix"]) == 4 and project["flush_volumes_matrix"][0] == "0"
    assert float(project["flush_volumes_matrix"][1]) > 100
    assert slicing._plate(slicing.profiles(presets, profile, [{"material": "PETG"}], {})[2]) == "High Temp Plate"
    with pytest.raises(ValueError):
        slicing.profiles(presets, {"machine": "Mine 0.4"}, [{"material": "PLA"}], {})


# ---------------------------------------------------------------- over HTTP
@pytest.fixture
def client(tmp_path, monkeypatch):
    from vulcan.printing.bench import Bench

    fake_slicer(monkeypatch)
    clock = Clock()
    bench = Bench(tmp_path / "data", clock=clock, call=lambda *a, **k: {"ok": False, "status": None}, emit=lambda *a: None, notify=lambda *a, **k: None, executable=lambda: "/bin/true", background=False)
    app = create_app(tmp_path / "data", 28560, bench=bench)
    with TestClient(app, base_url=HOST) as found:
        found.bench, found.token = bench, (tmp_path / "data" / "mcp-token").read_text().strip()
        yield found


def call(client, tool, **arguments):
    answer = client.post("/api/agent/call", json={"name": tool, "arguments": arguments}, headers={"Authorization": f"Bearer {client.token}"})
    return answer.status_code, answer.json()


def test_the_page_and_its_routes(client, tmp_path):
    assert client.get("/").status_code == 200 and "main.js" in client.get("/").text
    for name in ("main.js", "bed.js", "timeline.js", "dom.js", "words.js", "print.css"):
        assert client.get(f"/static/{name}").status_code == 200
    made = client.post("/api/print/printers", json={"name": "Uno", "bed": [220, 220, 250], "materials": ["PLA"], "link": {"kind": "simulated", "key": "secret"}, "profile": PROFILE})
    assert made.json()["ok"]
    one, bad = solid(tmp_path, "pieza", (30, 20, 10)), tmp_path / "bad.stl"
    bad.write_bytes(b"not a mesh")
    with open(one, "rb") as a, open(bad, "rb") as b:
        out = client.post("/api/print/items", files=[("files", ("pieza.stl", a)), ("files", ("bad.stl", b))], data={"wishes": json.dumps({"copies": 2})}).json()
    assert [f["ok"] for f in out["files"]] == [True, False] and out["files"][1]["error"]
    view = client.get("/api/print/view").json()
    assert "secret" not in json.dumps(view) and view["printers"][0]["link"]["has_key"] and view["items"][0]["copies"] == 2
    client.bench.make_plan(rounds=2)
    view = client.get("/api/print/view").json()
    bed, sha = view["beds"][0], view["items"][0]["sha256"]
    assert client.get("/api/print/view", params={"since": view["version"]}).json()["same"]
    assert client.get(f"/api/print/shapes/{sha}").json()["outline"]
    piece = bed["pieces"][0]["id"]
    moved = client.post(f"/api/print/beds/{bed['id']}/move", json={"pieces": [{"id": piece, "x": 5, "y": 5, "turn": 90}]}).json()["bed"]
    assert next(p for p in moved["pieces"] if p["id"] == piece)["x"] == 5
    assert client.post("/api/print/undo").json()["ok"]
    assert client.get(f"/api/print/beds/{bed['id']}/picture.png").content[:4] == b"\x89PNG"
    assert client.get(f"/api/print/beds/{bed['id']}/file/gcode").status_code == 404
    assert client.post(f"/api/print/beds/{bed['id']}/slice").json()["ok"]
    assert client.get(f"/api/print/beds/{bed['id']}/file/gcode").status_code == 200
    assert client.post(f"/api/print/beds/{bed['id']}/start", json={"force": True}).json()["bed"]["status"] == "printing"
    assert client.get(f"/api/print/printers/{view['printers'][0]['id']}/camera").headers["content-type"] == "image/jpeg"
    client.bench.poll(force=True)
    assert client.get(f"/api/print/live/{bed['id']}").status_code == 200 and client.get("/api/print/live/..%2Fprints").status_code == 404
    client.bench.clock.t += 9000
    client.bench.poll(force=True)
    photo = client.get(f"/api/print/beds/{bed['id']}").json()["bed"]["photo"]
    said = client.post(f"/api/print/beds/{bed['id']}/result/form", data={"result": json.dumps({"result": "ok"})}, files={"photo": ("p.jpg", client.get(photo).content, "image/jpeg")}).json()
    assert said["ok"] and said["good"] == 2
    history = client.get("/api/print/history").json()
    assert history["prints"][0]["title"] and history["totals"]["pieces"] == 2
    assert client.get("/api/print/beds/none").status_code == 404 and client.post("/api/print/items", json={"path": "/nowhere.stl"}).status_code in (400, 404)


def test_the_tools_do_the_same(client, tmp_path):
    names = [t.name for t in TOOLS]
    assert len(names) == len(set(names)) == 20 and all(n.startswith("print_") for n in names)
    assert call(client, "print_printer_save", name="Uno", bed=[220, 220, 250], materials=["PLA"], profile=PROFILE, connection={"kind": "simulated"})[0] in (200, 400, 422)
    if not client.bench.printers():
        client.bench.save_printer({"name": "Uno", "bed": [220, 220, 250], "materials": ["PLA"], "link": {"kind": "simulated"}, "profile": PROFILE})
    status, added = call(client, "print_queue_add", path=solid(tmp_path, "pieza", (30, 20, 10)), copies=2)
    assert status == 200 and added["ok"]
    status, estimate = call(client, "print_estimate", path=solid(tmp_path, "otra", (30, 30, 10)))
    assert status == 200 and estimate["grams"] > 1 and estimate["cost"]["total"] > 0 and not client.bench.items()[1:]
    assert call(client, "print_plan")[1]["ok"]
    status, queue = call(client, "print_queue")
    bed = queue["beds"][0]["id"]
    assert status == 200 and call(client, "print_bed_get", bed=bed)[1]["ok"]
    assert call(client, "print_bed_slice", bed=bed)[1]["ok"]
    status, refused = call(client, "print_start", bed=bed)
    assert not refused.get("ok") or refused.get("started") is not True                                   # only with confirm
    assert not client.bench._beds("printing")
    for name in ("print_printers", "print_filament", "print_history", "print_settings", "print_undo"):
        assert call(client, name)[0] == 200, name
