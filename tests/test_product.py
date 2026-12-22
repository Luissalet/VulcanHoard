"""Pieces for sale: what a folder gives, whether a piece prints, which photos it gets and the queue that makes them."""

import json
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import trimesh

from vulcan.agent_tools import TOOLS_BY_NAME
from vulcan.hoard_link import family, proc
from vulcan.product import check, kinds, photos, shape, studio


def box(path: Path, size, at=(0, 0, 0)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    mesh = trimesh.creation.box(size)
    mesh.apply_translation(np.array(at) + [0, 0, size[2] / 2])
    mesh.export(path)
    return path


def cup(path: Path, outer=40.0, wall=3.0, height=80.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = [[0, 0], [outer, 0], [outer, height], [outer - wall, height], [outer - wall, wall], [0, wall]]
    trimesh.creation.revolve(np.array(profile), sections=96).export(path)
    return path


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "piezas"
    box(root / "Bandeja_v2.stl", (60, 40, 20))
    cup(root / "maceta duna" / "maceta.stl")
    box(root / "maceta duna" / "plato.stl", (90, 90, 6))
    box(root / "renders" / "no.stl", (5, 5, 5))
    (root / "notas.txt").write_text("nada")
    return root


def test_the_video_is_as_big_as_the_photos_not_as_the_piece(tmp_path):
    piece = photos.gather([box(tmp_path / "pieza.stl", (41.5, 92.4, 30))])
    spin = next(s for s in photos.plan(piece, photos.Look(), ["spin"], 24, (1600, 1201)) if s["id"] == "spin")
    assert spin["size"] == [photos.VIDEO[0]] * 2 or spin["size"] == [1200, 1200]
    small = photos.plan(piece, photos.Look(), ["spin"], 24, (640, 481))[0]["size"]
    assert small == [480, 480] and all(isinstance(n, int) for n in small)


def test_a_file_is_called_as_it_is_told(tmp_path):
    files = [str(box(tmp_path / f"{n}.stl", (20, 20, 10))) for n in ("489cd4801b854cd0", "caja_v2")]
    queue = studio.ProductStudio(SimpleNamespace(config=SimpleNamespace(data_dir=tmp_path)))
    assert [i["name"] for i in queue.items(files=files, names=["Clip de mesa"])] == ["Clip de mesa", "Caja"]
    assert photos.gather([Path(files[0])], "Clip cable de mesa").kind == photos.gather([box(tmp_path / "clip cable.stl", (20, 20, 10))]).kind


@pytest.fixture
def blender(monkeypatch):
    """A Blender that answers at once: a flat grey picture for every photo asked for."""
    asked = []

    def run(argv, on_line, **_):
        spec = json.loads(Path(argv[-1]).read_text(encoding="utf-8"))
        asked.append(spec)
        for shot in spec["shots"]:
            w, h = shot.get("size") or spec["size"]
            if shot["id"] == "side" and getattr(run, "broken", False):
                on_line("SHOT " + json.dumps({"id": "side", "ok": False, "error": "no light"}))
                continue
            np.full((h, w, 3), 0.4, dtype="<f4").tofile(shot["out"])
            points = {f"{x}{y}{z}": [40 + 60 * x + 20 * y, 90 - 50 * z - 10 * y] for x in (0, 1) for y in (0, 1) for z in (0, 1)} if shot["kind"] == "measures" else None
            on_line("SHOT " + json.dumps({"id": shot["id"], "ok": True, "seconds": 0.1, "points": points, "exposure": 0.0}))
        on_line("SESSION " + json.dumps({"ok": True, "device": "cpu", "blender": "test", "seconds": 0.1}))
        return 0

    monkeypatch.setattr(photos.proc, "run_streaming", run)
    monkeypatch.setattr(studio, "find_blender", lambda: "blender")
    monkeypatch.setattr(studio, "_silent_until", 0.0)
    run.asked = asked
    return run


def wait(products, job_id, seconds=60):
    until = time.time() + seconds
    while (job := products.view(job_id))["state"] in ("waiting", "running"):
        assert time.time() < until, job
        time.sleep(0.05)
    return job


def test_a_folder_gives_a_product_for_each_file_and_each_folder(folder):
    found = studio.products_in(folder)
    assert [(p["name"], len(p["files"])) for p in found] == [("Bandeja", 1), ("Maceta duna", 2)]
    assert [p["name"] for p in studio.products_in(folder, "files")] == ["Bandeja", "Maceta", "Plato"]
    with pytest.raises(ValueError):
        studio.products_in(folder / "nada")


def test_the_same_piece_in_two_formats_counts_once(tmp_path):
    mesh = trimesh.creation.box((10, 10, 10))
    mesh.export(tmp_path / "cubo.stl")
    mesh.export(tmp_path / "cubo.glb")
    assert [Path(p["files"][0]).name for p in studio.products_in(tmp_path)] == ["cubo.stl"]


def test_the_check_sees_thin_walls_overhangs_and_size(tmp_path):
    good = check.check(shape.load(box(tmp_path / "a.stl", (30, 30, 20))))
    assert good["verdict"] == "ready" and not good["supports"]
    thin = check.check(shape.load(cup(tmp_path / "b.stl", wall=0.25)))
    assert thin["verdict"] != "ready" and all(f["es"] and f["en"] for f in thin["findings"])
    big = check.check(shape.load(box(tmp_path / "c.stl", (400, 20, 20))), bed=(256, 256, 256))
    assert big["verdict"] == "no"


def test_the_names_say_what_a_piece_is_for():
    assert kinds.guess("Maceta Duna") == "planter"
    assert kinds.guess("headphone stand v3") == "headphone_stand"
    assert kinds.label("planter")["es"].lower().startswith("maceta")


def test_a_saucer_goes_under_its_pot_and_the_plan_shows_the_parts(folder):
    product = photos.gather([folder / "maceta duna" / "maceta.stl", folder / "maceta duna" / "plato.stl"], "Maceta duna")
    assert product.assembled and product.kind == "planter"
    ids = [s["id"] for s in photos.plan(product, photos.Look())]
    assert ids[0] == "hero" and {"use", "scale", "colors", "measures", "parts"} <= set(ids)
    assert next(s for s in photos.plan(product, photos.Look()) if s["id"] == "use")["scene"] == "planter"
    with pytest.raises(ValueError):
        photos.plan(product, photos.Look(), ["selfie"])


def test_the_colour_of_the_filament_survives_the_development(tmp_path):
    raw = tmp_path / "x.f32"
    grey = np.array([0.42, 0.30, 0.18], dtype="<f4")
    np.broadcast_to(grey, (30, 40, 3)).astype("<f4").tofile(raw)
    r, g, b = np.asarray(photos.develop(raw, (40, 30)))[15, 20]
    assert r > g > b and 120 < r < 235


def test_the_queue_makes_everything_and_keeps_going_after_a_bad_piece(services, folder, blender):
    (folder / "rota.stl").write_text("solid nada\nendsolid nada\n")
    svc = services.products
    job = svc.start(svc.items(str(folder)), {"size": [160, 120], "samples": 8, "video_seconds": 0})
    job = wait(svc, job["id"])
    assert job["state"] == "done" and job["count"] == {"waiting": 0, "running": 0, "done": 2, "failed": 1, "cancelled": 0}
    pot = next(i for i in job["items"] if i["name"] == "Maceta duna")["product"]
    assert [p["id"] for p in pot["photos"]][0] == "hero" and all(Path(p["path"]).is_file() and p["es"] and p["en"] for p in pot["photos"])
    assert pot["grams"] > 0 and pot["seconds"] > 0 and pot["source"] == "model" and len(pot["files"]) == 2
    laid = trimesh.load(pot["ready_file"])
    assert len(laid.geometry) == 2 and abs(laid.bounds[0][2]) < 1e-3
    before = len(blender.asked)
    again = wait(svc, svc.start(svc.items(files=[str(folder / "Bandeja_v2.stl")]), {"size": [160, 120], "samples": 8, "video_seconds": 0})["id"])
    assert again["state"] == "done" and len(blender.asked) == before                       # same piece, same look: nothing to render


def test_a_photo_that_fails_is_said_and_done_on_the_next_try(services, folder, blender):
    blender.broken = True
    svc, only = services.products, {"size": [160, 120], "samples": 8, "video_seconds": 0, "photos": ["hero", "side"]}
    first = wait(svc, svc.start(svc.items(files=[str(folder / "Bandeja_v2.stl")]), only)["id"])["items"][0]["product"]
    assert first["failed"] == {"side": "no light"} and [p["id"] for p in first["photos"]] == ["hero"]
    blender.broken = False
    second = wait(svc, svc.start(svc.items(files=[str(folder / "Bandeja_v2.stl")]), only)["id"])["items"][0]["product"]
    assert not second["failed"] and [s["id"] for s in blender.asked[-1]["shots"]] == ["side"]


def test_a_stopped_job_goes_on_where_it_was(services, folder, blender, monkeypatch):
    svc = services.products

    def slow(argv, on_line, cancel=None, **_):
        assert cancel.wait(20)
        raise proc.Cancelled()

    monkeypatch.setattr(photos.proc, "run_streaming", slow)
    job = svc.start(svc.items(str(folder)), {"size": [160, 120], "samples": 8, "video_seconds": 0})
    until = time.time() + 20
    while svc.view(job["id"])["count"]["running"] == 0 and time.time() < until:
        time.sleep(0.02)
    assert svc.cancel(job["id"])["state"] == "cancelled"
    monkeypatch.setattr(photos.proc, "run_streaming", blender)
    until = time.time() + 20
    while svc.view(job["id"])["count"]["running"] and time.time() < until:
        time.sleep(0.02)
    svc.resume(job["id"])
    assert wait(svc, job["id"])["count"]["done"] == 2


def test_the_slicer_gives_the_figures_when_it_answers(services, folder, blender, monkeypatch):
    calls = []

    def call(app, tool, arguments, timeout=0):
        calls.append((app, tool, arguments))
        assert Path(arguments["path"]).is_file()
        return {"ok": True, "result": {"ok": True, "source": "slicer", "seconds": 4000, "layers": 100, "grams": 31.4, "filaments": [{"support_g": 2.5}], "warnings": [], "cost": {"total": 1.1, "currency": "EUR"}}}

    monkeypatch.setattr(family, "call", call)
    svc = services.products
    done = wait(svc, svc.start(svc.items(files=[str(folder / "Bandeja_v2.stl")]), {"photos": [], "video_seconds": 0, "infill_pct": 20})["id"])["items"][0]["product"]
    assert calls[0][:2] == ("vulcan", "print_estimate") and calls[0][2]["settings"]["infill_pct"] == 20 and calls[0][2]["slice"] is True
    assert (done["grams"], done["seconds"], done["source"], done["files"][0]["print"]["support_g"]) == (31.4, 4000, "slicer", 2.5)


def test_without_a_slicer_it_asks_only_once(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(studio, "_silent_until", 0.0)
    monkeypatch.setattr(family, "call", lambda *a, **k: calls.append(a) or {"ok": False, "error": "off"})
    part = shape.load(box(tmp_path / "a.stl", (30, 30, 20)))
    got = [studio.estimate(None, part, np.eye(3).tolist(), tmp_path, False, {}) for _ in range(3)]
    assert len(calls) == 1 and all(g["source"] == "model" and g["grams"] > 0 for g in got)


def test_the_tools_and_the_routes_say_the_same(client, folder, blender):
    call = lambda name, **a: TOOLS_BY_NAME[name].run(client.services, TOOLS_BY_NAME[name].input_model(**a))  # noqa: E731
    assert [p["name"] for p in call("product_scan", folder=str(folder))["products"]] == [p["name"] for p in client.get("/api/products/scan", params={"folder": str(folder)}).json()["products"]]
    assert call("product_check", path=str(folder / "Bandeja_v2.stl"))["verdict"] == "ready"
    started = client.post("/api/products/jobs", json={"folder": str(folder), "size": [160, 120], "samples": 8, "video_seconds": 0, "slice": False}).json()
    assert "id" in started, started
    job = wait(client.services.products, started["id"])
    out = Path(job["items"][0]["product"]["output"]).name
    assert client.get(f"/api/products/files/{out}/hero.jpg").headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/products/files/{out}/..%2F..%2Fx").status_code == 404
    assert client.get("/api/products/jobs/nada").status_code == 404
    assert client.get("/api/products/scan", params={"folder": str(folder / "nada")}).status_code == 400
    assert client.post("/api/products/jobs", json={"folder": str(folder), "size": [10, 10]}).status_code == 400
    assert call("product_looks")["styles"] and call("product_jobs")["jobs"][0]["id"] == started["id"]
