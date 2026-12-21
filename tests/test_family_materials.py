"""What the studio tells the family it has: read from disk with every engine off."""
import asyncio
import json

import httpx
import pytest
import trimesh

from vulcan import print_weight
from vulcan.studio.app import create_app
from vulcan.studio.family_tools import read_place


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
            assert thing["uri"] == uri and thing["type"] == "mesh" and thing["summary"].startswith("20 × 10 × 30 mm · ")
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
