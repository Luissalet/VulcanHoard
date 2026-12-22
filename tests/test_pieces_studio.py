"""The pieces inside the studio: their proposals, the library, their place at home, their label and what the family sees."""
import asyncio

import httpx
import pytest

from vulcan.hoard_link import family
from vulcan.studio import pieces_link
from vulcan.studio.app import create_app

HOME = {"calls": []}


def home(app, tool, arguments=None, timeout=0):
    """HomeHoard, answering as it does through the Hub."""
    HOME["calls"].append((tool, arguments))
    if tool == "home_add_item" and arguments["location"] == "Marte":
        return {"ok": True, "result": {"ok": False, "error": {"code": "not_found", "message": "No hay ningún sitio que se llame Marte."}}}
    answers = {"home_add_item": {"ok": True, "item": {"id": "it-9", "name": "x", "path": "Taller / Cajón 3"}}, "home_move_item": {"ok": True, "item": {"id": "it-9", "path": "Trastero"}},
               "home_labels": {"ok": True, "labels": [{"code": "K7Q4M", "url": "https://casa.example/t/K7Q4M"}]}, "home_item_parts": {"ok": True}}
    return {"ok": True, "app": app, "tool": tool, "result": answers[tool]}


@pytest.fixture
def studio(tmp_path, monkeypatch):
    HOME["calls"].clear()
    monkeypatch.setattr(family, "call", home)
    monkeypatch.setattr(pieces_link.PiecesLink, "chat", lambda self, *a, **k: (_ for _ in ()).throw(RuntimeError("no model")))
    return create_app(tmp_path / "data", port=5186)


def run(app, story):
    async def go():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:5186", timeout=240) as client:
                headers = {"Authorization": "Bearer " + app.state.token}

                async def tool(name, **arguments):
                    answer = await client.post("/api/agent/call", headers=headers, json={"name": name, "arguments": arguments})
                    assert answer.is_success, answer.text
                    data = answer.json()
                    return data.get("result", data)

                await story(client, tool)
    asyncio.run(go())


def test_what_an_agent_changes_waits_over_the_piece(studio):
    async def story(client, tool):
        assert (await client.get("/heron/piezas/", headers={"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "none"})).status_code == 200      # opening the page is asking for it
        made = await tool("heron_piece_from_text", text="escuadra para una balda de 20 cm, que aguante 10 kg", model=False)
        piece = made["piece"]
        asked = await tool("heron_piece_set", id=piece["id"], params={"thick": 9}, setup={"walls": 5}, propose=True, reason="Más rígida")
        assert asked["applied"] is False
        waiting = (await client.get("/heron/api/family/proposals", params={"uri": piece["uri"], "status": "ready"})).json()["proposals"]
        assert len(waiting) == 1 and waiting[0]["url"].endswith(f"#/pieza/{piece['id']}")
        full = (await client.get(f"/heron/api/family/proposals/{waiting[0]['id']}")).json()
        full = full.get("proposal") or full
        changes = {c["path"]: c for c in full["changes"]}
        assert changes["params/thick"]["after"] == 9 and changes["params/thick"]["before"] not in (None, 9) and changes["setup/walls"]["before"] == 3
        assert (await client.get(f"/heron/api/pieces/{piece['id']}")).json()["params"].get("thick") != 9       # nothing has changed yet
        await client.post(f"/heron/api/family/proposals/{full['id']}/decide", json={"keep": [changes["params/thick"]["id"]], "discard": [changes["setup/walls"]["id"]]})
        now = (await client.get(f"/heron/api/pieces/{piece['id']}")).json()
        assert now["params"]["thick"] == 9 and now["setup"]["walls"] == 3
        back = (await client.post(f"/heron/api/pieces/{piece['id']}/undo")).json()
        assert "thick" not in back["params"]
    run(studio, story)


def test_a_finished_piece_goes_to_the_library_its_place_and_its_label(studio):
    async def story(client, tool):
        made = await tool("heron_piece_create", recipe="spacer", params={"inner": 5, "outer": 12, "height": 8}, title="Casquillo del tendedero", origin="hoard://homehoard/item/abc-1")
        ident = made["piece"]["id"]
        done = await tool("heron_piece_finish", id=ident, place="Cajón 3", label="relief")
        model = await tool("model_info", id=done["library"]["id"])
        assert model["name"] == "Casquillo del tendedero" and sorted(round(v, 1) for v in model["bbox"]) == [8.0, 12.0, 12.0] and model["watertight"]
        kept = await tool("print_recipe", id=done["library"]["id"])
        assert kept["recipe"]["material"] == "PLA" and kept["recipe"]["walls"] == 3 and kept["links"][0]["ref"] == "hoard://homehoard/item/abc-1"
        assert done["place"]["title"] == "Taller / Cajón 3" and done["label"]["code"] == "K7Q4M" and done["label"]["opens"] is True
        again = await tool("heron_piece_finish", id=ident)                                      # the same model, brought up to date
        assert again["library"]["id"] == done["library"]["id"]
        moved = (await client.post(f"/heron/api/pieces/{ident}/settle", json={"location": "Trastero"})).json()
        assert moved["place"]["title"] == "Trastero" and HOME["calls"][-1][0] == "home_move_item"
        other = await tool("heron_piece_create", recipe="spacer", title="Otro")
        refused = await client.post(f"/heron/api/pieces/{other['piece']['id']}/settle", json={"location": "Marte"})
        assert refused.status_code == 400 and "Marte" in refused.json()["detail"]["es"]
        await client.post(f"/heron/api/pieces/{ident}/files")
        things = (await client.get("/api/family/things", params={"q": "casquillo", "kinds": "piece"})).json()["things"]
        mine = next(t for t in things if t["uri"] == f"hoard://vulcan/piece/{ident}")
        assert "mesh/step" in mine["formats"] and "12 × 12 × 8 mm" in mine["summary"]
        seen = (await client.get("/api/family/things/preview", params={"uri": mine["uri"]})).json()
        assert [b["as"] for b in seen["blocks"]] == ["mesh", "facts"]
    run(studio, story)


def test_a_piece_that_takes_two_beds_is_queued_whole(studio):
    async def story(client, tool):
        made = await tool("heron_piece_create", recipe="shelf_bracket", params={"depth": 200, "load": 5}, title="Escuadras")
        done = await tool("heron_piece_finish", id=made["piece"]["id"], send="queue")
        assert len(done["library"]["beds"]) == 2 and [i["title"] for i in done["sent"]["items"]] == ["Escuadras (1/2)", "Escuadras (2/2)"]
        assert len((await tool("print_queue"))["queue"]) == 2
        for bed in done["library"]["beds"]:
            assert (await tool("print_recipe", id=bed["id"]))["recipe"]["walls"] == 3
    run(studio, story)


def test_without_a_model_the_sentence_that_is_not_in_the_library_says_what_is(studio):
    async def story(client, tool):
        made = await tool("heron_piece_from_text", text="una nave espacial con motores de plasma")
        assert made["found"] is False and made["model"] == "unavailable"
    run(studio, story)
