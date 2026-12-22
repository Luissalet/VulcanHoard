"""Check code modelling labels and diagnostics in the built library."""
import json
import re
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from test_code_model import VALIDATION, fake_engine
from vulcan import code_model as cm
from vulcan.studio.app import create_app

ROOT = Path(__file__).resolve().parents[1]


def test_code_model_locales(tmp_path, monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")
    if not (ROOT / "vulcan/static/index.html").is_file():
        pytest.skip("Build the library client with npm run build")
    monkeypatch.setenv("HOARD_HUB_AUTOSTART", "0")
    monkeypatch.setenv("VULCAN_BRIDGE_AUTOSTART", "0")
    engine_installed = False
    monkeypatch.setattr(cm, "find_engine", lambda *_: Path("fake-python") if engine_installed else None)
    monkeypatch.setattr(cm, "engine_info", lambda *_: {"installed": engine_installed, "sand3d": "test", "bpy": "test"})
    monkeypatch.setattr(cm, "llm_status", lambda *_: {"available": True, "model": "test"})
    monkeypatch.setattr(cm, "run_engine", fake_engine)
    monkeypatch.setattr(cm, "validate_export", lambda *_, **__: dict(VALIDATION))

    def timeout(*_):
        raise TimeoutError

    monkeypatch.setattr(cm, "_ask", timeout)
    data = tmp_path / "data"
    data.mkdir()
    (data / "studio-modules.json").write_text(json.dumps({"enabled": ["library"]}), encoding="utf-8")
    description = "Test plate 80 x 40 mm"

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(create_app(data_dir=data, port=port), log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while thread.is_alive() and not server.started and time.monotonic() < deadline:
                time.sleep(0.05)
            assert server.started, "Vulcan did not start"

            with playwright.sync_playwright() as pw:
                options = {"headless": True, "args": ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]}
                try:
                    browser = pw.chromium.launch(channel="chrome", **options)
                except playwright.Error:                      # no installed browser: the one that comes with the test library
                    browser = pw.chromium.launch(**options)
                try:
                    for locale, labels in (
                        ("en-US", {
                            "title": "Model with code", "nav": "Code", "install": "Install engine", "editor": "sand3d code",
                            "description": "What it is, with its sizes", "register": "Log", "attempt": "attempt 1 of",
                            "error": "Vulcan timed out waiting for the global language model",
                            "example_select": "Load a tested example", "example": "Box with lid", "run": "Run this code", "measure": "Measure only",
                            "parameter": "Parameter t", "apply": "Apply parameters (1)", "badge": "Valid glTF",
                            "dimensions": "Size 80 × 40 mm: measured", "history": "Previous code versions (1)",
                            "viewer": "3D viewer", "view_hint": "Front", "edit": "Edit by instruction",
                            "library": "Library", "studio": "Studio", "sections": "Sections",
                            "writing": "Writing the program", "failed": "Failed",
                            "links": ["Gallery", "Collections", "3D Table", "Folders", "Design", "Code", "Room", "Animations",
                                      "Spatial Analysis", "Listings", "Organize", "Statistics", "Settings"],
                        }),
                        ("es-ES", {
                            "title": "Modelar con código", "nav": "Código", "install": "Instalar el motor", "editor": "Código sand3d",
                            "description": "Qué es, con sus medidas", "register": "Registro", "attempt": "intento 1 de",
                            "error": "Vulcan agotó el tiempo de espera del modelo de lenguaje global",
                            "example_select": "Cargar un ejemplo probado", "example": "Caja con tapa", "run": "Ejecutar este código", "measure": "Solo medir",
                            "parameter": "Parámetro t", "apply": "Aplicar parámetros (1)", "badge": "glTF válido",
                            "dimensions": "Tamaño 80 × 40 mm: medida", "history": "Versiones anteriores del código (1)",
                            "viewer": "Visor 3D", "view_hint": "Alzado", "edit": "Cambiar hablando",
                            "library": "Biblioteca", "studio": "Estudio", "sections": "Secciones",
                            "writing": "Escritura del programa", "failed": "Falló",
                            "links": ["Galería", "Colecciones", "Mesa 3D", "Carpetas", "Diseñar", "Código", "Habitación", "Animaciones",
                                      "Espacial", "Fichas", "Organizar", "Estadísticas", "Ajustes"],
                        }),
                    ):
                        engine_installed = False
                        page = browser.new_page(locale=locale, viewport={"width": 1280, "height": 900})
                        errors = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        page.goto(f"http://127.0.0.1:{port}/library/#/codigo", wait_until="domcontentloaded")
                        expect = playwright.expect
                        bar = page.get_by_role("banner")
                        expect(bar.get_by_role("link", name=labels["library"], exact=True)).to_be_visible()
                        expect(bar.get_by_role("link", name=labels["studio"], exact=True)).to_have_attribute("href", re.compile("/estudio$"))
                        expect(page).to_have_title("Vulcan")
                        navigation = page.get_by_role("navigation", name=labels["sections"], exact=True)
                        expect(navigation.get_by_role("link")).to_have_text(labels["links"])
                        expect(page.get_by_role("heading", name=labels["title"], exact=True)).to_be_visible()
                        expect(page.get_by_role("link", name=labels["nav"], exact=True)).to_have_attribute("aria-current", "true")
                        expect(page.get_by_role("button", name=labels["install"], exact=True)).to_be_visible()
                        expect(page.get_by_role("textbox", name=labels["editor"], exact=True)).to_be_visible()
                        examples = page.get_by_label(labels["example_select"])
                        expect(examples.locator('option[value="box_with_lid"]')).to_have_text(labels["example"])
                        page.screenshot(path=str(tmp_path / f"code-missing-{locale}.png"), full_page=True)

                        engine_installed = True
                        page.reload(wait_until="domcontentloaded")
                        page.get_by_label(labels["description"]).fill(description)
                        page.get_by_role("button", name=labels["title"], exact=True).click()
                        expect(page.get_by_role("alert")).to_contain_text(labels["error"])
                        stages = page.locator("ol")
                        failed_stage = stages.get_by_role("listitem").filter(has_text=labels["writing"])
                        expect(failed_stage).to_contain_text(labels["attempt"])
                        expect(failed_stage).to_contain_text(labels["failed"])
                        expect(stages.locator('[aria-current="step"]')).to_have_count(0)
                        page.get_by_text(labels["register"], exact=True).click()
                        expect(page.locator("details[open] pre")).to_contain_text("model_timeout")
                        page.screenshot(path=str(tmp_path / f"code-job-{locale}.png"), full_page=True)

                        page.get_by_role("button", name=labels["measure"], exact=True).click()
                        check = page.locator("[data-requirements]")
                        expect(check).to_contain_text(labels["dimensions"])
                        measured = check.inner_text()
                        page.get_by_role("button", name=labels["run"], exact=True).click()
                        saved_check = page.locator('section[aria-labelledby="code-result"] [data-requirements]')
                        expect(saved_check).to_be_visible()
                        assert saved_check.inner_text() == measured
                        expect(page.get_by_text(labels["badge"], exact=True)).to_be_visible()
                        expect(page.get_by_label(labels["viewer"], exact=True)).to_contain_text(labels["view_hint"], timeout=15000)
                        expect(page.get_by_role("heading", name=labels["edit"], exact=True)).to_be_visible()
                        page.get_by_label(labels["parameter"], exact=True).fill("8")
                        page.get_by_role("button", name=labels["apply"], exact=True).click()
                        expect(page.get_by_text(labels["history"], exact=True)).to_be_visible()
                        page.screenshot(path=str(tmp_path / f"code-result-{locale}.png"), full_page=True)
                        assert not errors, errors
                        page.close()
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=15)
            assert not thread.is_alive(), "Vulcan did not stop"
