"""What the studio tells the family it has: read from disk with every engine off."""
import asyncio
import io
import json

import httpx
import pytest
from fastapi import HTTPException
import trimesh

from vulcan import print_weight
from vulcan.studio.app import create_app
from vulcan.studio.family_tools import read_place, read_route


def ask(app, method, path, **kw):
    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            return await client.request(method, path, **kw)
    return asyncio.run(go())


@pytest.fixture
def studio(tmp_path):
    files = tmp_path / "piezas"
    files.mkdir()
    trimesh.creation.box((20, 10, 30)).export(files / "taco.stl")
    return create_app(tmp_path / "data", port=5186), files


def test_a_model_is_listed_seen_and_exported_with_the_library_off(studio):
    app, files = studio

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1", timeout=60) as client:
            headers = {"Authorization": "Bearer " + app.state.token}
            # the tools another app may call turn their module on
            made = (await client.post("/api/agent/call", headers=headers, json={"name": "model_import_file", "arguments": {"path": str(files / "taco.stl")}})).json()
            assert app.state.modules["library"].app is not None and app.state.modules["library"].desired is False
            await app.state.modules["library"].set_enabled(False)
            uri = f"hoard://vulcan/model/{made['id']}"
            thing = (await client.get("/api/family/things", params={"q": "taco"})).json()["things"][0]
            assert thing["uri"] == uri and thing["type"] == "mesh" and thing["summary"].startswith("20 × 10 × 30 mm, ")
            blocks = (await client.get("/api/family/things/preview", params={"uri": uri})).json()["blocks"]
            assert blocks[0]["as"] == "mesh" and blocks[0]["size_mm"] == [20, 10, 30]
            assert (await client.get(blocks[0]["src"])).status_code == 200
            for kind in ("stl", "3mf", "glb", "obj"):
                got = (await client.get("/api/family/material", params={"uri": uri, "type": f"mesh/{kind}"})).json()
                assert got["type"] == f"mesh/{kind}" and got["bytes"] > 0
            glb = trimesh.load((await client.get("/api/family/material", params={"uri": uri, "type": "mesh/glb"})).json()["path"], force="mesh")
            assert sorted(round(v, 4) for v in glb.extents) == [0.01, 0.02, 0.03] and round(glb.extents[1], 4) == 0.03      # metres, Y up
            assert (await client.get("/api/family/things/preview", params={"uri": "hoard://vulcan/model/999"})).status_code == 404
    asyncio.run(go())


def test_the_declared_tools_exist_and_take_those_arguments():
    from pathlib import Path

    from vulcan.hoard_link import fam_materials as fm
    from vulcan.studio.catalog import tool_catalog

    declaration = fm.read_declaration(json.loads((Path(__file__).resolve().parents[1] / "faustus-plugin.json").read_text(encoding="utf-8")))
    assert not declaration["errors"]
    assert fm.check_tools(declaration, tool_catalog()) == []


def test_weight_is_walls_plus_infill():
    solid = print_weight.grams(1000, 600, {"infill": 1})
    assert solid["grams"] == solid["solid_g"] == 1.24
    light = print_weight.grams(1_000_000, 60_000, {"infill": 0.1, "walls": 2, "line_mm": 0.5, "material": "petg"})
    assert light["grams"] == pytest.approx((60_000 + 940_000 * 0.1) * 0.00127, rel=1e-3)
    with pytest.raises(ValueError):
        print_weight.clean({"material": "wood"})


def test_places_come_in_several_shapes():
    line = {"type": "Feature", "properties": {"name": "Ruta"}, "geometry": {"type": "LineString", "coordinates": [[-3.96, 40.84], [-3.94, 40.86]]}}
    found = read_place(line)
    assert found["name"] == "Ruta" and found["lat"] == pytest.approx(40.85) and 2000 < found["span_m"] < 2400
    assert read_place({"title": "Peñalara", "lat": 40.85, "lon": -3.95})["lon"] == -3.95
    assert read_place("Madrid") == {"name": "Madrid", "lon": None, "lat": None, "span_m": 0.0}


def test_a_route_file_frames_the_model_and_a_marked_point_is_a_place(tmp_path):
    gpx = tmp_path / "salida.gpx"
    gpx.write_text('<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><wpt lat="40.8" lon="-3.9"><name>Fuente</name></wpt><trk><name>Ruta del pico</name>'
                   '<trkseg><trkpt lat="40.84" lon="-3.96"/><trkpt lat="40.86" lon="-3.94"/></trkseg></trk></gpx>', encoding="utf-8")
    found, route = read_route(gpx)
    assert found["name"] == "Ruta del pico" and found["lat"] == pytest.approx(40.83) and route.startswith("<?xml")
    kml = tmp_path / "sitio.kml"
    kml.write_text('<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Mirador</name><Point><coordinates>-3.95,40.85,0</coordinates></Point></Placemark></Document></kml>',
                   encoding="utf-8")
    found, route = read_route(kml)
    assert found["name"] == "sitio" and found["lon"] == -3.95 and not route
    line = tmp_path / "linea.geojson"
    line.write_text('{"type": "LineString", "coordinates": [[-3.96, 40.84], [-3.94, 40.86]]}', encoding="utf-8")
    assert read_route(line)[1] and read_route(line)[0]["name"] == "linea"
    broken = tmp_path / "roto.gpx"
    broken.write_text("no es nada", encoding="utf-8")
    with pytest.raises(HTTPException):
        read_route(broken)


def test_a_map_model_goes_out_lying_on_the_table(studio):
    """The screen of maps draws in millimetres with Z up; whoever asks for a GLB gets metres with Y up, in its colours."""
    app, _files = studio
    folder = app.state.modules["gulliver"].data_dir / "projects" / "isla01"
    build = folder / "builds" / "b1"
    build.mkdir(parents=True)
    scene = trimesh.Scene()
    for name, tall, tone in (("ground", 20, (190, 170, 120, 255)), ("water", 5, (40, 100, 130, 255))):
        part = trimesh.creation.box((180, 140, tall))
        part.visual.face_colors = tone
        scene.add_geometry(part, geom_name=name)
    scene.export(build / "preview.glb")
    (folder / "project.json").write_text(json.dumps({"id": "isla01", "name": "Isla", "build": {"id": "b1", "report": {"files": {"glb": "preview.glb"}, "size_mm": [180, 140, 20]}}}), encoding="utf-8")
    uri = "hoard://vulcan/terrain/isla01"
    got = ask(app, "GET", "/api/family/material", params={"uri": uri, "type": "mesh/glb"}).json()
    glb = trimesh.load(got["path"])
    assert [round(v, 4) for v in glb.extents] == [0.18, 0.02, 0.14] and len(glb.geometry) == 2
    shown = ask(app, "GET", "/api/family/things/preview", params={"uri": uri}).json()["blocks"]
    seen = ask(app, "GET", next(b["src"] for b in shown if b["as"] == "mesh"))
    assert trimesh.load(io.BytesIO(seen.content), file_type="glb").extents[1] == pytest.approx(0.02)
    assert trimesh.load(build / "preview.glb").extents[2] == pytest.approx(20)               # its own screen keeps the one it draws
