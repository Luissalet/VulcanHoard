"""Printed labels: closed bodies a phone can read, plates a slicer understands, and parts printed again the same way."""
import json
import re
import zipfile

import numpy as np
import pytest
import trimesh

from vulcan import label3d, print3mf, print_recipes, slicers
from vulcan.hoard_link import codes

BASE = "https://desktop-abc1234.tail12ab34.ts.net:5196"


def label(code="7KQ2M", title="Cajón de los cables", place="Despacho, Mesa"):
    return {"code": code, "link": codes.label_link(BASE, code), "title": title, "lines": [place] if place else []}


@pytest.fixture
def fake_slicer(services, tmp_path):
    """Two slicers that exist and note what they were asked to open."""
    opened = []
    paths = {}
    for key in ("prusaslicer", "orcaslicer"):
        paths[key] = tmp_path / key
        paths[key].write_text("")
    slicers.save_settings(services.config.data_dir, {k: str(v) for k, v in paths.items()}, "prusaslicer")
    return opened


@pytest.mark.parametrize("style", label3d.STYLES)
@pytest.mark.parametrize("mount", label3d.MOUNTS)
def test_every_body_is_closed_and_the_code_can_be_laid(style, mount):
    opt = label3d.options({"style": style, "mount": mount})
    for item in (label(), label(title="", place=""), label(title="Transformador del árbol de Navidad (balcón)")):
        face = label3d.design(item, opt)
        made = label3d.bodies(face, opt)
        report = label3d.check(face, made, opt)
        assert report["closed"], report
        assert report["printable_pct"] > 97 and report["gaps_pct"] > 97 and report["module_mm"] >= 0.8
        together = trimesh.util.concatenate([trimesh.Trimesh(*made[k], process=False) for k in ("base", "code")])
        assert together.is_watertight, "programs that merge equal corners still see closed bodies"
        assert together.bounds[1][2] == pytest.approx(made["height"]) and together.bounds[0][2] == 0


def test_the_drawn_label_is_the_code():
    """The dark squares of the finished face, read back square by square."""
    from shapely.geometry import Point

    face = label3d.design(label(), label3d.options({}))
    code, m = face["code"], face["code"]["module_mm"]
    top = (face["height"] + code["height_mm"]) / 2
    for y, row in enumerate(code["matrix"]):
        for x, cell in enumerate(row):
            assert face["dark"].contains(Point((code["quiet"] + x + 0.5) * m, top - (code["quiet"] + y + 0.5) * m)) == cell


def test_a_small_label_carries_only_the_code():
    shown = label3d.preview([label()], {"width_mm": 34, "height_mm": 13})["labels"][0]
    assert (shown["symbol"], shown["opens"]) == ("datamatrix", False) and shown["size_mm"][:2] == [34, 13]
    with pytest.raises(ValueError, match="too small"):
        label3d.preview([label()], {"width_mm": 9, "height_mm": 9})
    for wrong in ({"module_mm": 0.5}, {"colour_code": "#ffffff"}, {"style": "x"}, {"copies": 400}):
        with pytest.raises(ValueError):
            label3d.preview([label()], wrong)


def test_a_run_of_labels_fills_plates_without_touching():
    many = [label(codes.mint(lambda c: False), f"Caja {i}") for i in range(30)]
    plan = label3d.plan(many, {"copies": 2, "bed_x_mm": 180, "bed_y_mm": 180})
    assert plan["count"] == 60 and sum(map(len, plan["plates"])) == 60 and len(plan["plates"]) > 1
    for plate in plan["plates"]:
        boxes = [(x, y, x + plan["faces"][i]["width"], y + plan["faces"][i]["height"]) for i, x, y in plate]
        assert all(x0 >= 4.99 and y0 >= 4.99 and x1 <= 175.01 and y1 <= 175.01 for x0, y0, x1, y1 in boxes)
        for n, a in enumerate(boxes):
            assert all(a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1] for b in boxes[n + 1:])


@pytest.mark.parametrize("slicer,style", [("prusaslicer", "relief"), ("prusaslicer", "inlay"), ("orcaslicer", "relief"), ("orcaslicer", "engraved"), ("cura", "relief")])
def test_the_plate_is_in_the_library_with_its_colours(services, slicer, style):
    made = label3d.make(services, [label(), label("0Z3FK", "Taladro")], {"style": style, "colour_code": "#aa2200"}, slicer=slicer)
    plate = made["plates"][0]
    model = services.models.get(plate["model_id"])
    assert model["watertight"] is True and model["format"] == "3mf" and "etiquetas" in model["tags"]
    assert all(trimesh.load(path).is_watertight for path in plate["stl"].values())
    with zipfile.ZipFile(plate["path"]) as archive:
        names = archive.namelist()
        if slicer == "prusaslicer" and style == "relief":
            change = archive.read("Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml").decode()
            assert float(re.search(r'print_z="([\d.]+)"', change)[1]) == pytest.approx(made["colour_change_mm"]) and "#AA2200" in change
            assert archive.read("Metadata/Slic3r_PE_model.config").decode().count("<volume ") == 2
        elif slicer == "orcaslicer":
            config = archive.read("Metadata/model_settings.config").decode()
            assert config.count('key="extruder" value="2"') == 2 and config.count('key="layer_height" value="0.2"') == 2
        elif slicer == "cura":
            assert "Metadata/model_settings.config" not in names and b"#AA2200FF" in archive.read("3D/3dmodel.model")
        else:
            assert archive.read("Metadata/Slic3r_PE_model.config").decode().count('key="extruder" value="2"') == 2


# ================================================================ made for, and printed again
def a_part(services, tmp_path, name="pestillo"):
    from vulcan.family_tools import import_file

    folder = tmp_path / "piezas"
    folder.mkdir(exist_ok=True)
    trimesh.creation.box((20, 10, 5)).export(folder / f"{name}.stl")
    return import_file(services, str(folder / f"{name}.stl"))["id"]


def test_a_part_is_linked_to_a_thing_and_found_from_it(services, tmp_path):
    part, calls = a_part(services, tmp_path), []
    ref = "hoard://homehoard/item/0b7c1f0e-1111-4222-8333-944455556666"
    told = print_recipes.link(services, part, ref, name="Lavadora", label="Pestillo", call=lambda *a, **k: calls.append(a) or {"ok": True})
    assert told["told"] is True and calls[0][2] == {"action": "link", "item": ref.rsplit("/", 1)[1], "part": f"hoard://vulcan/model/{part}", "label": "Pestillo", "tell": False}
    found = print_recipes.made_for(services, ref, thumbs=True)["models"]
    assert [(m["id"], m["label"], m["linked"]) for m in found] == [(part, "Pestillo", True)] and found[0]["size_mm"] == [20, 10, 5]
    print_recipes.link(services, part, ref, remove=True, tell=False)
    assert print_recipes.made_for(services, ref)["models"] == []
    with pytest.raises(ValueError):
        print_recipes.link(services, part, "https://example.com", tell=False)


def test_printing_again_keeps_the_settings(services, tmp_path, fake_slicer):
    part = a_part(services, tmp_path)
    saved = print_recipes.set_recipe(services, part, {"slicer": "orcaslicer", "material": "PETG", "layer_mm": 0.24, "walls": 4, "infill_pct": 40, "supports": True})
    assert saved["recipe_text"] == "PETG, capa 0,24 mm, 4 paredes, relleno 40 %, con soportes"
    out = print_recipes.print_again(services, part, copies=3, for_ref="hoard://homehoard/item/x", launch=fake_slicer.append)
    assert (out["slicer"], out["opened"], out["opened_as"]) == ("orcaslicer", True, "settings") and fake_slicer[0][1] == out["file"]
    with zipfile.ZipFile(out["file"]) as archive:
        config = archive.read("Metadata/model_settings.config").decode()
    for key, value in (("layer_height", "0.24"), ("wall_loops", "4"), ("sparse_infill_density", "40%"), ("enable_support", "1")):
        assert config.count(f'<metadata key="{key}" value="{value}"/>') == 3
    assert trimesh.load(out["file"], force="mesh").volume == pytest.approx(3000, rel=1e-3)
    about = print_recipes.get_recipe(services, part)
    assert (about["jobs"][0]["copies"], about["jobs"][0]["for_ref"]) == (3, "hoard://homehoard/item/x")
    prusa = print_recipes.print_again(services, part, slicer="prusaslicer", dry_run=True)
    assert prusa["opened"] is False and len(fake_slicer) == 1
    with zipfile.ZipFile(prusa["file"]) as archive:
        assert 'key="fill_density" value="40%"' in archive.read("Metadata/Slic3r_PE_model.config").decode()


def test_the_settings_come_out_of_what_the_slicer_saved(services, tmp_path, fake_slicer):
    part = a_part(services, tmp_path)
    gcode = tmp_path / "pestillo.gcode"
    gcode.write_text("; generated by PrusaSlicer 2.8.1\nG28\n" + "G1 X1\n" * 40 + "; layer_height = 0.15\n; perimeters = 3\n; fill_density = 25%\n; filament_type = PETG;PLA\n"
                     "; nozzle_diameter = 0.4,0.4\n; support_material = 0\n; temperature = 245\n; brim_width = 0\n")
    read = print_recipes.set_recipe(services, part, {"note": "de canto"}, from_file=str(gcode))["recipe"]
    assert {k: read[k] for k in ("slicer", "material", "layer_mm", "walls", "infill_pct", "supports", "nozzle_c", "note")} == {
        "slicer": "prusaslicer", "material": "PETG", "layer_mm": 0.15, "walls": 3, "infill_pct": 25, "supports": False, "nozzle_c": 245, "note": "de canto"}
    project = tmp_path / "pestillo.3mf"
    with zipfile.ZipFile(project, "w") as archive:
        archive.writestr("3D/3dmodel.model", '<model><metadata name="Application">OrcaSlicer-2.3.1</metadata></model>')
        archive.writestr("Metadata/project_settings.config", json.dumps({"layer_height": "0.2", "wall_loops": "2", "sparse_infill_density": "15%", "filament_type": ["PLA"], "enable_support": "1"}))
    read = print_recipes.set_recipe(services, part, from_file=str(project))
    assert (read["recipe"]["slicer"], read["recipe"]["supports"], read["recipe"]["note"], read["project_found"]) == ("orcaslicer", True, "de canto", True)
    again = print_recipes.print_again(services, part, launch=fake_slicer.append)
    assert (again["file"], again["opened_as"]) == (str(project), "project"), "the very project is opened when it is still there"
    empty = tmp_path / "x.gcode"
    empty.write_text("G28\n")
    with pytest.raises(ValueError):
        print_recipes.set_recipe(services, part, from_file=str(empty))


def test_over_http(client, monkeypatch):
    body = {"labels": [label()], "mount": "hole"}
    shown = client.post("/api/labels3d/plan", json=body).json()
    assert shown["count"] == 1 and shown["plates"][0]["svg"].startswith("<svg")
    made = client.post("/api/labels3d", json=body).json()
    model = made["plates"][0]["model_id"]
    name = made["plates"][0]["stl"]["whole"].replace("\\", "/").rsplit("/", 1)[1]
    assert client.get(f"/api/labels3d/stl/{name}").status_code == 200 and client.get("/api/labels3d/stl/..%2Fmcp-token").status_code == 404
    assert client.put(f"/api/models/{model}/print", json={"set": {"material": "PLA", "walls": 3}}).json()["recipe"] == {"material": "PLA", "walls": 3}
    assert client.put(f"/api/models/{model}/print", json={"set": {"walls": 900}}).status_code == 400
    assert client.get("/api/models/999/print").status_code == 404
    monkeypatch.setattr("vulcan.api.labels.family.call", lambda *a, **k: {"ok": True, "result": {"matches": [{"id": "lav", "name": "Lavadora", "location": "Cocina"}]}})
    assert client.get("/api/home-things?q=lava").json()["things"] == [{"ref": "hoard://homehoard/item/lav", "name": "Lavadora", "where": "Cocina"}]


def test_stacked_outlines_make_one_closed_body():
    from shapely.geometry import box

    points, faces = label3d.solid([(0, 1, box(0, 0, 10, 10).difference(box(2, 2, 8, 8))), (1, 2, box(0, 0, 10, 10)), (2, 3, box(3, 3, 5, 5))])
    mesh = trimesh.Trimesh(points, faces, process=False)
    assert mesh.is_watertight and mesh.volume == pytest.approx(64 + 100 + 4) and np.isfinite(points).all()
    assert print3mf.slicer_settings({"infill_pct": 15, "brim": False}, "bambu") == {"sparse_infill_density": "15%", "brim_type": "no_brim"}
