"""Models of invented maps: the file another app hands over, the solid that comes out of it and what is measured on it."""
from __future__ import annotations

import base64
import json
import math
import zipfile

import numpy as np
import pytest

from vulcan.studio_native.gulliver.gulliver_hoard.agent_tools import call_tool
from vulcan.studio_native.gulliver.gulliver_hoard.atlas import package, text
from vulcan.studio_native.gulliver.gulliver_hoard.atlas.build import build
from vulcan.studio_native.gulliver.gulliver_hoard.atlas.files import overhangs
from vulcan.studio_native.gulliver.gulliver_hoard.atlas.params import THEMES, WorldParams, filaments
from vulcan.studio_native.gulliver.gulliver_hoard.config import Config
from vulcan.studio_native.gulliver.gulliver_hoard.errors import GulliverError
from vulcan.studio_native.gulliver.gulliver_hoard.mesh import solids as S
from vulcan.studio_native.gulliver.gulliver_hoard.services import Services


def grid(a):
    return {"type": "int16" if a.dtype == np.int16 else "uint8", "data": base64.b64encode(a.astype("<i2" if a.dtype == np.int16 else "u1").tobytes()).decode()}


def island(cols=150, rows=120, **changes):
    """An island 300 km wide: a range in the north, a lake, a river to the south, a walled capital and a port."""
    y, x = np.mgrid[0:rows, 0:cols]
    u, v = (x + 0.5) / cols * 2 - 1, (y + 0.5) / rows * 2 - 1
    r = np.hypot(u, v) + 0.07 * np.sin(6 * np.arctan2(v, u)) + 0.03 * np.sin(11 * np.arctan2(v, u))
    peaks = sum(np.exp(-((u - a) ** 2 / 0.012 + (v + 0.35) ** 2 / 0.02)) for a in (-0.35, -0.1, 0.18, 0.4))
    height = np.where(r < 0.8, 60 + 260 * (0.8 - r) + 2300 * peaks, -900)
    water = np.where(r < 0.8, 0, 1).astype(np.uint8)
    lake = ((u - 0.25) ** 2 + (v - 0.15) ** 2) < 0.012
    water[lake] = 2
    ground = np.where((u < -0.1) & (v > 0.05) & (r < 0.7), package.WOOD, package.OPEN).astype(np.uint8)
    km = 2.0
    at = lambda a, b: [round((a + 1) / 2 * cols * km, 2), round((b + 1) / 2 * rows * km, 2)]                      # noqa: E731
    place = lambda name, kind, a, b, **k: dict(zip(("x", "y"), at(a, b)), name=name, kind=kind, size=k.pop("size", 0.6), walls=k.pop("walls", False), port=k.pop("port", False))  # noqa: E731
    data = {
        "format": "hoard-relief-map", "v": 1, "title": "Isla de Prueba", "subtitle": "Mar Interior", "lang": "es",
        "source": {"uri": "hoard://writer/relief/abc", "revision": "r-1", "world": "Prueba"},
        "frame": {"widthKm": cols * km, "heightKm": rows * km, "cols": cols, "rows": rows, "coarseKm": 2.0},
        "crop": {"shape": "island", "rings": [], "seed": at(0, 0.3), "marginKm": 9},
        "elevationM": grid(height.astype(np.int16)), "water": grid(water), "ground": grid(ground),
        "rivers": [{"points": [at(0.0, -0.3), at(0.03, 0.0), at(-0.02, 0.4), at(0.0, 0.95)], "flow": 0.8, "name": "Río Sil"}],
        "roads": [{"points": [at(-0.45, 0.1), at(-0.2, 0.3), at(0.1, 0.5), at(0.45, 0.45)], "major": True}], "borders": [],
        "places": [place("Corona", "capital", 0.42, 0.38, size=1, walls=True), place("Puerto Sal", "town", -0.55, 0.05, port=True), place("Aldea", "village", -0.1, 0.62, size=0.28)],
        "labels": [{"text": "Mar Interior", "kind": "sea", "x": at(0.0, 0.93)[0], "y": at(0, 0.93)[1], "angle": 0, "extentKm": 60, "weight": 1},
                   {"text": "Los Colmillos", "kind": "range", "x": at(0, -0.3)[0], "y": at(0, -0.3)[1], "angle": 0, "extentKm": 90, "weight": 1}],
    }
    data.update(changes)
    return data


SMALL = {"size_mm": 110, "detail_mm": 0.6}


def closed(result):
    assert len(S.open_edges(result.single)) == 0 and len(result.single.decompose()) == 1
    for name, part in result.parts.items():
        assert len(S.open_edges(part)) == 0, name


def test_an_island_is_one_closed_piece_split_by_colour():
    result = build(package.load(island()), WorldParams(**SMALL))
    closed(result)
    s = result.stats
    assert s["towns"] == 3 and s["lakes"] == 1 and s["rivers"] >= 1 and s["trees"] > 40 and s["names"] >= 3
    assert {"land", "water", "woods", "towns", "names", "base", "title"} <= set(result.parts) and len(set(result.colors[n] for n in result.parts)) <= 5
    # the colours share the same solid: together they weigh what the single body does
    assert sum(m.volume() for m in result.parts.values()) == pytest.approx(result.single.volume(), rel=0.01)
    assert result.single.volume() < 110 * 110 * 40
    # mountains stand up, and the report says by how much
    assert 5 <= s["relief_mm"] <= 20 and s["exaggeration"] > 5
    lean = overhangs(result.single)
    assert lean["leaning_mm2"] < 0.002 * result.single.surface_area() and lean["ceilings_mm2"] < 60


def test_names_can_be_cut_in_and_one_colour_is_one_part():
    raised = build(package.load(island()), WorldParams(**SMALL, color="mono", base="frame"))
    cut = build(package.load(island()), WorldParams(**SMALL, color="mono", base="frame", names="engraved", compass=False))
    closed(raised), closed(cut)
    assert set(raised.parts) == {"land"} and cut.single.volume() < raised.single.volume()


def test_letters_are_never_thinner_than_the_nozzle():
    for nozzle in (0.25, 0.4, 0.6):
        shape = text.shape("Sierra de Ávila", round(text.min_cap(nozzle), 2))
        lost = 1 - shape.buffer(-nozzle * 0.45).buffer(nozzle * 0.46).area / shape.area
        assert lost < 0.05


def test_the_journey_the_flags_and_the_clouds():
    data = island()
    rows, cols = data["frame"]["rows"], data["frame"]["cols"]
    fog = np.full((rows, cols), 2, dtype=np.uint8)
    fog[:, int(cols * 0.62):] = 0
    route = data["roads"][0]["points"][:3]
    data["story"] = {"chapter": 2, "legs": [{"points": route, "chapter": 2}], "fog": grid(fog),
                     "events": [{"title": "Salida", "type": "journey", "chapter": 1, "x": route[0][0], "y": route[0][1]}, {"title": "El vado", "type": "find", "chapter": 2, "x": route[2][0], "y": route[2][1]}]}
    cord = build(package.load(data), WorldParams(**SMALL))
    closed(cord)
    assert cord.stats["chapters"] == [1, 2] and 0.1 < cord.stats["fog_share"] < 0.6 and cord.parts["fog"].volume() > 500
    assert cord.stats["towns"] == 2                                     # the capital is still under the clouds
    pins = build(package.load(data), WorldParams(**SMALL, trail="pins", fog=False))
    closed(pins)
    assert pins.stats["flags"] == 2 and pins.extras["flags"]["count"] == 2 and "fog" not in pins.parts
    assert len(S.open_edges(pins.extras["flags"]["solid"])) == 0


def test_hexagons_fit_together_and_a_big_model_comes_in_pieces():
    data = island()
    w = 70.0
    ring = lambda cx, cy: [[cx + w / math.sqrt(3) * math.cos(math.pi / 6 + k * math.pi / 3), cy + w / math.sqrt(3) * math.sin(math.pi / 6 + k * math.pi / 3)] for k in range(6)]  # noqa: E731
    data["crop"] = {"shape": "hexes", "rings": [ring(110, 120), ring(180, 120), ring(145, 120 + w * math.sqrt(3) / 2)]}
    hexes = build(package.load(data), WorldParams(size_mm=100, detail_mm=0.6))
    assert len(hexes.tiles) == 3 and hexes.stats["keys"] == 3 and "nameplate" in hexes.extras
    side = 100 * w / (w * math.sqrt(3) / 2 + 2 * w / math.sqrt(3))          # the three together are taller than wide
    for tile in hexes.tiles:
        assert len(S.open_edges(tile["single"])) == 0
        x0, y0, _z0, x1, y1, _z1 = tile["single"].bounding_box()
        assert x1 - x0 == pytest.approx(side, abs=0.25) and y1 - y0 == pytest.approx(side * 2 / math.sqrt(3), abs=0.25)
    big = build(package.load(island()), WorldParams(size_mm=170, detail_mm=0.8), bed=(130.0, 130.0))
    assert len(big.tiles) >= 4 and big.stats["keys"] >= 3
    for tile in big.tiles:
        x0, y0, _z0, x1, y1, _z1 = tile["single"].bounding_box()
        assert max(x1 - x0, y1 - y0) <= 130 and len(S.open_edges(tile["single"])) == 0


def test_colours_are_shared_out_when_there_are_fewer_filaments():
    parts = dict.fromkeys(("land", "water", "woods", "towns", "roofs", "roads", "names", "trail", "base", "snow", "rock"), 100.0)
    assert len(set(filaments("natural", parts, 16).values())) == len({THEMES["natural"][n] for n in parts})
    for limit in (5, 4, 2):
        colours = filaments("natural", parts, limit)
        assert len(set(colours.values())) <= limit and colours["land"] != colours["water"]
    assert filaments("natural", parts, 4)["trail"] == THEMES["natural"]["trail"]


@pytest.mark.parametrize("broken", [{"format": "other"}, {"frame": {"widthKm": 0, "heightKm": 1, "cols": 10, "rows": 10}}, {"water": {"type": "uint8", "data": "AAAA"}}, {"elevationM": None}])
def test_a_file_that_is_not_a_map_is_refused(broken):
    with pytest.raises(GulliverError):
        package.load(island(**broken))


@pytest.fixture()
def svc(tmp_path):
    s = Services(Config(data_dir=tmp_path / "gulliver", fake=True, background=False, isolate=False))
    yield s
    s.stop()


def test_from_the_file_to_the_printer_and_again_when_the_map_changes(svc, tmp_path):
    path = tmp_path / "isla.json"
    path.write_text(json.dumps(island()), encoding="utf-8")
    made = call_tool(svc, "world_model_create", {"path": str(path), "params": SMALL})
    assert made["job"]["state"] == "done" and made["kind"] == "world" and made["source"]["revision"] == "r-1"
    model = call_tool(svc, "model_get", {"model_id": made["id"]})
    report = model["report"]
    assert report["check"]["watertight"] and report["check"]["bodies"] == 1 and report["fits_bed"] and report["weight_g_pla"] > 20
    assert {c["rule"]: c["status"] for c in report["print_check"]["checks"]}["require_watertight"] == "pass"
    files = {f["kind"]: f for f in call_tool(svc, "model_files", {"model_id": made["id"]})["files"]}
    assert {"stl", "3mf", "glb", "thumb"} <= set(files)
    with zipfile.ZipFile(files["3mf"]["path"]) as z:
        xml = z.read("3D/3dmodel.model").decode()
    assert 'name="Agua"' in xml and 'name="Peana"' in xml and xml.count("<object ") == len(report["parts"]) + 1
    newer = island(source={"uri": "hoard://writer/relief/abc", "revision": "r-2", "world": "Prueba"})
    again = call_tool(svc, "world_model_update", {"model_id": made["id"], "map": newer, "params": {"theme": "antique"}})
    assert again["id"] == made["id"] and again["source"]["revision"] == "r-2" and svc.projects.get(made["id"])["built_from"]["revision"] == "r-2"
    assert len(call_tool(svc, "model_builds", {"model_id": made["id"]})["builds"]) == 2
    copy = call_tool(svc, "model_duplicate", {"model_id": made["id"]})
    assert copy["kind"] == "world" and copy["status"] == "draft"


def test_the_walls_of_a_fine_model_are_measured_too(tmp_path):
    import trimesh

    from vulcan.studio_native.gulliver.gulliver_hoard.atlas.files import _measured
    path = tmp_path / "fine.stl"
    trimesh.creation.icosphere(subdivisions=7, radius=20).export(path)
    seen = _measured(path, 0.4, (256, 256))
    wall = next(c for c in seen["checks"] if c["rule"] == "min_wall_mm")
    assert wall["status"] == "pass" and seen["walls_mm"]["median_mm"] == pytest.approx(40, rel=0.02)


def test_the_walls_are_the_same_measured_all_at_once_or_a_few_at_a_time(monkeypatch):
    import trimesh

    from vulcan import asset_walls
    mesh = trimesh.creation.annulus(r_min=8, r_max=10, height=5, sections=40)
    whole = asset_walls.wall_thickness(mesh, 1.0)
    monkeypatch.setattr(asset_walls, "RAY_TRIANGLES", 3 * len(mesh.faces))
    assert whole["status"] == "ok" and asset_walls.wall_thickness(mesh, 1.0) == whole
