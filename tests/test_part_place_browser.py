"""A part says where it is left (sheet, point of view, what was made of it) and goes back there: the page of the library with
a stand-in for the family's place.js that shows what it was told."""

from __future__ import annotations

import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from test_piece_edits import HOLE
from vulcan.main import create_app

from conftest import make_config
from fixtures import cube

ROOT = Path(__file__).resolve().parents[1]
PLACE = """export function track(uri, options) { window.told = { uri, options, over: false }; return () => { window.told.over = true; }; }"""


def test_a_part_is_left_and_taken_up_again(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    if not (ROOT / "vulcan/static/index.html").is_file():
        pytest.skip("Build the library client with npm run build")
    folder = tmp_path / "parts"
    folder.mkdir()
    cube((40, 40, 40)).export(folder / "block.stl")
    app = create_app(make_config(tmp_path))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            end = time.monotonic() + 30
            while not server.started and time.monotonic() < end:
                time.sleep(.05)
            assert server.started
            services = app.state.services
            services.add_root("Parts", str(folder), None, None, False)
            assert services.worker.wait_idle(120)
            with playwright.sync_playwright() as pw:
                browser = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                try:
                    page = browser.new_page(viewport={"width": 1280, "height": 800}, locale="es-ES")
                    model = page.request.get(f"http://127.0.0.1:{port}/api/models").json()["models"][0]["id"]
                    page.route("**/api/family/place.js", lambda route: route.fulfill(content_type="application/javascript", body=PLACE))
                    page.goto(f"http://127.0.0.1:{port}/#/modelo/{model}")
                    page.wait_for_function("window.told && window.told.options.view().look")
                    told = page.evaluate("({uri: told.uri, title: told.options.title(), did: told.options.did(), view: told.options.view()})")
                    assert told["uri"] == f"hoard://vulcan/model/{model}" and told["did"] is None and told["view"]["tab"] == "pieza"
                    near = lambda a, b: all(abs(x - y) < .02 for x, y in zip(a, b))

                    # going back: the sheet and the point of view, and the same view can be read again
                    page.evaluate("told.options.restore({tab: 'preparar', look: {target: [0.1, 0, 0.2], offset: [0, -3, 1]}})")
                    page.wait_for_function("told.options.view().tab === 'preparar'")
                    look = page.evaluate("told.options.view().look")
                    assert near(look["target"], [.1, 0, .2]) and near(look["offset"], [0, -3, 1])
                    # once the person has moved to another sheet, opening does not take them away; asking for it does
                    page.evaluate("told.options.restore({tab: 'ficha', look: null})")
                    assert page.evaluate("told.options.view().tab") == "preparar"
                    page.evaluate("told.options.restore({tab: 'ficha', look: null}, {}, true)")
                    page.wait_for_function("told.options.view().tab === 'ficha'")
                    page.evaluate("told.options.restore({tab: 'pieza', look: {target: 'nonsense'}}, {}, true)")

                    # what was made of it, in a sentence
                    page.request.post(f"http://127.0.0.1:{port}/api/models/{model}/edits", data=HOLE)
                    page.evaluate("window.dispatchEvent(new Event('vulcan:part'))")
                    name = page.locator(".pieza-nombre")
                    name.fill("Bloque con agujero")
                    page.wait_for_function("told.options.did()")
                    assert page.evaluate("told.options.did().text.es") == "Cambiaste el nombre"
                    page.wait_for_function("told.options.title() === 'Bloque con agujero'")
                    page.evaluate("location.hash = '#/galeria'")
                    page.wait_for_function("told.over")
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(20)


def test_the_sentence_names_what_was_made():
    node = pytest.importorskip("shutil").which("node")
    if not node:
        pytest.skip("node is not here")
    import json
    import re
    import subprocess
    source = (ROOT / "client/src/partPlace.js").read_text(encoding="utf-8")
    source = re.sub(r"^import .*\n", "", source, flags=re.M).split("/** `came`")[0]
    script = source + """
const edits = [{id: 1, label: 'Agujero'}, {id: 2, label: 'Agujero de 8 mm'}, {id: 3, label: 'A 40 mm de alto'}];
console.log(JSON.stringify([whatWasDone([1], edits, new Set()), whatWasDone([1, 2], edits, new Set(['notes'])), whatWasDone([1, 2, 3], edits, new Set(['notes', 'listing'])), whatWasDone(null, edits, new Set())]));"""
    done = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    two, one, words, none = json.loads(done.stdout)
    assert two["es"] == "Le hiciste 2 cambios: Agujero de 8 mm; A 40 mm de alto" and one["en"] == "You made a change to it: A 40 mm de alto"
    assert words["es"] == "Cambiaste las notas y la ficha" and none is None
