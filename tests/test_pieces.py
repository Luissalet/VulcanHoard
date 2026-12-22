"""The pieces of Heron: every solution of the library gives a closed solid of the size it says, sentences are read, and what the workshop
says is what mechanics says."""
import io
import math

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

pytest.importorskip("cadquery")

from vulcan.studio_native.heron.heron.pieces import ask, catalog, engine, fit, photo, strength  # noqa: E402
from vulcan.studio_native.heron.heron.pieces.kit import PieceError, slab  # noqa: E402
from vulcan.studio_native.heron.heron.pieces.store import Store  # noqa: E402

SETUP = fit.clean_setup(None)


@pytest.mark.parametrize("ident", list(catalog.load()))
def test_every_recipe_is_a_closed_solid(ident):
    found, values, kit = engine.make(ident, catalog.get(ident).sample, SETUP)
    assert kit.made.bodies and kit.made.dims
    shown = {p.name for p in found.params}
    for dim in kit.made.dims:                                            # a dimension measures what it says
        assert dim["param"] in shown
        if dim["kind"] != "count" and found.param(dim["param"]).kind == "mm":
            assert math.dist(dim["a"], dim["b"]) * dim["scale"] == pytest.approx(values[dim["param"]], abs=0.06), dim["param"]
    for body in kit.made.bodies:
        assert body.shape.isValid()
        measured = engine.measures(*engine.mesh_of(body.shape, "final"))
        assert measured["closed"], body.name
        assert measured["volume_mm3"] == pytest.approx(body.shape.Volume(), rel=0.01)
    for zone in kit.made.critical:
        assert {zone["body"], *([zone["against"]] if zone["against"] else [])} <= {b.name for b in kit.made.bodies}


@pytest.mark.parametrize("ident", list(catalog.load()))
def test_every_question_and_word_belongs_to_the_recipe(ident):
    found = catalog.get(ident)
    names = {p.name for p in found.params}
    assert {n for q in found.ask for n in q.params} | set(found.order) | set(found.stronger) <= names
    assert 1 <= len(found.ask) <= 3


def test_a_value_out_of_its_limits_says_which():
    with pytest.raises(PieceError) as told:
        catalog.resolve(catalog.get("wall_hook"), {"reach": 3000})
    assert told.value.param == "reach" and "160" in told.value.es


@pytest.mark.parametrize("text, recipe, values", [
    ("un soporte para colgar el router en la pared, mide 23 x 16 x 4 cm, sin taladrar", "device_mount", {"width": 230, "depth": 160, "height": 40, "fix": "adhesive"}),
    ("la tapa de las pilas del mando de la tele, el hueco mide 62 x 38 mm y tenía dos pestañas", "battery_cover", {"length": 62, "width": 38, "tabs": 2}),
    ("un separador para un cajón de 40 x 35 cm y 6 de alto, con 3 huecos a lo ancho y 2 filas", "drawer_divider", {"width": 400, "depth": 350, "height": 60, "cols": 3, "rows": 2}),
    ("necesito unir un tubo de 40 mm con una manguera de 19", "tube_adapter", {"first": 40, "second": 19, "second_way": "barb"}),
    ("engranaje de 32 dientes módulo 1 con eje de 5 mm", "gear", {"teeth": 32, "module": 1, "bore": 5}),
    ("organizador para 12 pilas AA", "cell_rack", {"cols": 4, "rows": 3, "diameter": 14.5}),
    ("escuadra para una balda de 25 cm que aguante 20 kg", "shelf_bracket", {"depth": 250, "load": 20}),
    ("a wall mount for a 120 x 80 x 30 mm switch, no drilling", "device_mount", {"width": 120, "fix": "adhesive"}),
])
def test_a_sentence_becomes_a_part(text, recipe, values):
    found = ask.understand(text)
    assert found["recipe"] == recipe
    assert {k: found["values"].get(k) for k in values} == values
    assert len(found["questions"]) <= 3


def test_what_the_library_lacks_is_said_and_a_model_may_choose():
    assert ask.understand("algo para que no se me caigan los libros")["recipe"] is None
    asked = []

    def model(messages, **_):
        asked.append(messages)
        return '{"recipe": "shelf_bracket", "values": {"depth": 180, "colour": "red", "load": 9999}, "why": "Sujeta la balda"}'

    found = ask.guide("algo para que no se me caigan los libros", model)
    assert found["recipe"] == "shelf_bracket" and found["values"]["depth"] == 180 and "colour" not in found["values"]
    assert found["values"]["load"] == 20                                 # out of its limits from the model: the weight of the books instead


def test_a_beam_breaks_where_and_when_mechanics_says():
    long, wide, tall, newtons = 80, 12, 6, 10
    v, f = engine.mesh_of(slab(0, long, 0, wide, 0, tall))
    solid = {**SETUP, "infill": 1.0}
    found = strength.judge(v, f, solid, fit.MATERIALS["pla"], [(-0.1, 0.1, -1, 13, -1, 7)], [((79.9, 80.1, -1, 13, -1, 7), (0, 0, -1), newtons)], [(0, 0, 1), (1, 0, 0)], most=6000)
    stress = 6 * newtons * (long - 3) / (wide * tall ** 2)
    assert found["use"] == pytest.approx(stress / fit.MATERIALS["pla"]["strong"], rel=0.2)
    assert found["spot"][0] < 8                                          # at the root
    assert found["sag_mm"] == pytest.approx(newtons * long ** 3 / (3 * 3000 * wide * tall ** 3 / 12), rel=0.2)
    assert found["margins"][1] < 0.75 * found["margins"][0]              # printed standing, the layers open first


def test_the_fit_test_prints_only_the_zone(tmp_path):
    zone, items, against = engine.fit_test("snap_box", {"length": 60, "width": 40, "height": 20}, SETUP, [], "lid", [0.05, 0.15])
    whole = sum(b.shape.Volume() for b in engine.make("snap_box", {"length": 60, "width": 40, "height": 20}, SETUP)[2].made.bodies)
    assert against is not None and [i[0] for i in items] == ["05", "15"]
    assert sum(s.Volume() for _n, s, _c in items) + against.Volume() < 0.4 * whole
    assert abs(items[0][1].BoundingBox().zmin) < 1e-6


def test_the_clearance_that_fitted_reaches_every_piece(tmp_path):
    store = Store(tmp_path)
    piece = store.create("round_cap", {"diameter": 50})
    before = engine.make("round_cap", piece["params"], piece["setup"], piece["results"])[2].used["snug"]
    store.keep_fit(piece["setup"], "snug", before + 0.1)
    again = store.get(piece["id"])
    assert again["digest"] != piece["digest"]
    assert engine.make("round_cap", again["params"], again["setup"], again["results"])[2].used["snug"] == pytest.approx(before + 0.1)
    slide = fit.clearance("slide", again["setup"], again["results"])
    assert slide == (pytest.approx(fit.expected("slide", "pla", 0.4) + 0.1), "moved")
    other = store.create("round_cap", {"diameter": 50}, setup={"material": "petg"})
    assert other["results"] == []


def test_a_step_can_be_undone_and_a_dimension_given_back(tmp_path):
    store = Store(tmp_path)
    ident = store.create("wall_hook", {"reach": 30})["id"]
    store.change(ident, params={"reach": 40, "thick": 9})
    assert store.change(ident, params={"thick": None})["params"] == {"reach": 40}
    assert store.move(ident, -2)["params"] == {"reach": 30}
    assert store.move(ident, 1)["params"]["thick"] == 9
    with pytest.raises(ValueError):
        store.change(ident, params={"nothing": 1})


def picture(draw, tint, wood=False):
    mm, w, h = 8, 1360, 960
    y, x = np.mgrid[0:h, 0:w]
    base = np.stack([np.full((h, w), c) for c in ((150, 105, 66) if wood else (226, 224, 218))], -1) + (12 * np.sin(y / 9 + 3 * np.sin(x / 170)))[..., None] * wood

    def mask(paint):
        m = Image.new("L", (w * 2, h * 2), 0)
        paint(ImageDraw.Draw(m), mm * 2)
        return np.asarray(m.resize((w, h), Image.LANCZOS)) / 255.0

    part, coin = mask(draw), mask(lambda d, k: d.ellipse([(28 - 11.625) * k, (30 - 11.625) * k, (28 + 11.625) * k, (30 + 11.625) * k], fill=255))
    shade = np.asarray(Image.fromarray((np.maximum(part, coin) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9))) / 255.0
    image = base * (1 - 0.35 * np.roll(shade, (8, 10), (0, 1)))[..., None]
    image = image * (1 - part[..., None]) + np.array(tint) * part[..., None]
    image = image * (1 - coin[..., None]) + np.array([205, 172, 96]) * coin[..., None]
    out = io.BytesIO()
    Image.fromarray(np.clip(image + np.random.default_rng(3).normal(0, 3, image.shape), 0, 255).astype(np.uint8)).save(out, "JPEG", quality=88)
    return out.getvalue()


def plate(d, k, broken=False):
    def at(x, y):
        return (60 + x) * k, (50 + y) * k

    d.rounded_rectangle([*at(0, 0), *at(78, 34)], radius=5 * k, fill=255)
    for hole in (9, 69):
        d.ellipse([*at(hole - 2.5, 14.5), *at(hole + 2.5, 19.5)], fill=0)
    if broken:
        d.polygon([at(60, -2), at(80, -2), at(80, 14), at(72, 9), at(66, 11), at(63, 4)], fill=0)


@pytest.mark.parametrize("tint, wood", [((60, 62, 66), False), ((225, 225, 222), True)])
def test_a_photograph_with_a_coin_gives_millimetres(tint, wood):
    seen = photo.measure_part(picture(plate, tint, wood))
    assert seen["size_mm"] == [pytest.approx(78, abs=0.4), pytest.approx(34, abs=0.4)]
    assert sorted(round(h["d"], 1) for h in seen["shape"]["holes"]) == [pytest.approx(5, abs=0.3)] * 2
    assert [p[2] for p in seen["shape"]["outer"]] == [pytest.approx(5, abs=0.6)] * 4


def test_the_broken_corner_is_copied_from_the_good_side():
    seen = photo.measure_part(picture(lambda d, k: plate(d, k, broken=True), (60, 62, 66)))
    assert len(seen["shape"]["outer"]) > 4
    done = photo.complete(seen["shape"])
    assert len(done["shape"]["outer"]) == 4 and len(done["shape"]["holes"]) == 2
    _f, _v, kit = engine.make("outline", {"shape": done["shape"], "thick": 3}, SETUP)
    box = kit.made.bodies[0].shape.BoundingBox()
    assert (box.xlen, box.ylen, box.zlen) == (pytest.approx(78, abs=0.4), pytest.approx(34, abs=0.4), pytest.approx(3))
