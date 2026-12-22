"""The pieces of Heron: every solution of the library gives a closed solid of the size it says, sentences are read, and what the workshop
says is what mechanics says."""
import io
import math
import re

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

pytest.importorskip("cadquery")

from vulcan.studio_native.heron.heron.pieces import ask, camera, catalog, engine, fit, photo, strength, workshop  # noqa: E402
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
    ("Soporte de pared para un router de 23 x 15 x 4 cm, sin que se vea el tornillo", "device_mount", {"width": 230, "fix": "hidden"}),
    ("Bisagra de 60 mm para la tapa de una caja de madera", "hinge", {"length": 60}),
    ("Engranaje de 24 dientes, módulo 1,5, eje de 5 mm", "gear", {"teeth": 24, "module": 1.5, "bore": 5}),
    ("Separador para un cajón de 32 x 26 x 7 cm con 4 huecos a lo ancho y 3 a lo largo", "drawer_divider", {"cols": 4, "rows": 3}),
    ("Pasacables para un agujero de mesa de 60 mm", "grommet", {"diameter": 60, "depth": None}),
    ("a wall mount for a 120 x 80 x 30 mm switch, no drilling", "device_mount", {"width": 120, "fix": "adhesive"}),
    ("casquillo de 10 a 12 mm por 15 de largo", "spacer", {"inner": 10, "outer": 12, "height": 15}),
    ("bisagra pequeña de 30 mm con tornillos de 3", "hinge", {"length": 30, "screw": 3, "thick": None}),
    ("knob for a 6 mm D shaft, 35 mm wide", "knob", {"shaft_d": 6, "diameter": 35, "height": None}),
    ("cable clip for two 6 mm cables", "cable_clip", {"cables": 2, "diameter": 6}),
    ("organizador para brocas del 1 al 10", "cell_rack", {"diameter": None, "rows": None}),
    ("unión de dos tubos de 25 mm", "tube_adapter", {"first": 25, "second": 25}),
    ("marco para foto 10x15", "photo_frame", {"width": 100, "height": 150}),
    ("caja de 10x5x3 con tapa", "snap_box", {"length": 100, "width": 50, "height": 30}),
    ("pinza para cerrar bolsas de 12 cm", "bag_clip", {"length": 120}),
    ("soporte de pared para taladro", "tool_fork", {"opening": 48, "load": 2.5}),
    ("rueda de 60 mm con eje de 8", "wheel", {"diameter": 60, "bore": 8}),
    ("hook for a 30 mm rail", "s_hook", {"bar": 30}),
    ("holder for ten AA batteries", "cell_rack", {"cols": 5, "rows": 2, "diameter": 14.5}),
    ("battery cover for my remote 62 x 38 mm with two tabs", "battery_cover", {"length": 62, "width": 38, "tabs": 2}),
    ("piñón de 12 dientes modulo 2 eje 6 mm", "gear", {"teeth": 12, "module": 2, "bore": 6}),
    ("polea de 40 mm para cordón de 3 mm eje de 5", "wheel", {"diameter": 40, "cord": 3, "bore": 5, "form": "groove"}),
    ("percha para la puerta del baño, 35 mm de canto", "over_hook", {"edge": 35}),
    ("una tapa para el agujero de la encimera, 35 mm", "hole_plug", {"diameter": 35}),
    ("necesito algo para colgar la escoba en la pared, el palo tiene 24 mm", "pipe_clip", {"diameter": 24}),
    ("tapa para la caja de la llave de paso, 20x25 cm", "blank_plate", {"width": 200, "height": 250}),
    ("adaptador para el tubo de la aspiradora de 35 mm exterior a 32 mm interior", "tube_adapter", {"first": 35, "second": 32, "first_way": "outside", "second_way": "inside"}),
])
def test_a_sentence_becomes_a_part(text, recipe, values):
    found = ask.understand(text)
    assert found["recipe"] == recipe
    assert {k: found["values"].get(k) for k in values} == values
    assert len(found["questions"]) <= 3


@pytest.mark.parametrize("text", ["soporte para la bici en la pared", "pestillo para una puerta de armario", "llavero con nombre", "soporte para el mando de la xbox", "soporte para el mando de la tele"])
def test_what_no_recipe_does_is_not_forced_into_one(text):
    assert ask.understand(text)["recipe"] is None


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


@pytest.mark.parametrize("recipe, params", [("shelf_bracket", {"depth": 200, "load": 15}), ("wall_hook", {"load": 8}), ("over_hook", {"load": 3, "edge": 40}), ("s_hook", {}), ("tool_fork", {"load": 15, "opening": 120, "reach": 100})])
def test_a_part_left_to_the_recipe_holds_what_was_asked(recipe, params):
    judged = workshop.strain(recipe, params, SETUP, [], None)
    assert judged[0]["margin"] >= 1.9


def test_a_wide_thin_part_is_checked_in_seconds():
    judged = workshop.strain("device_mount", {"width": 230, "depth": 150, "height": 40}, SETUP, [], None)[0]
    assert judged["margin"] > 4 and judged["steps"] <= 250               # going step by step it took more than a thousand


def test_what_does_not_fit_on_the_bed_can_stand():
    said = workshop.check("device_mount", {"width": 230, "depth": 150, "height": 40}, SETUP, [])
    remark = next(r for r in said["remarks"] if r["id"].startswith("bed-"))
    assert remark["level"] == "bad" and remark["fixes"][0]["changes"][0]["path"] == "orient/main"


@pytest.mark.parametrize("recipe, params, name", [("s_hook", {"length": 30, "opening": 60}, "length"), ("knob", {"height": 12, "depth": 20, "shaft": "round"}, "depth")])
def test_a_dimension_that_cannot_be_is_said_and_never_changed_in_silence(recipe, params, name):
    with pytest.raises(PieceError) as said:
        engine.make(recipe, params, SETUP)
    assert said.value.param == name and re.search(r"\d", said.value.es) and re.search(r"\d", said.value.en)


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
    image = image * (1 - coin[..., None]) + np.array([205, 172, 96]) * coin[..., None]                          # one euro: gold round silver
    middle = mask(lambda d, k: d.ellipse([(28 - 8.2) * k, (30 - 8.2) * k, (28 + 8.2) * k, (30 + 8.2) * k], fill=255))
    image = image * (1 - middle[..., None]) + np.array([184, 184, 180]) * middle[..., None]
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
    seen = photo.measure_part(picture(plate, tint, wood), thick=photo.TOP["coin_1eur"])                # drawn flat: nothing is nearer than the coin
    assert seen["reference"] == "coin_1eur"
    assert seen["size_mm"] == [pytest.approx(78, abs=0.4), pytest.approx(34, abs=0.4)]
    assert sorted(round(h["d"], 1) for h in seen["shape"]["holes"]) == [pytest.approx(5, abs=0.3)] * 2
    assert [p[2] for p in seen["shape"]["outer"]] == [pytest.approx(5, abs=0.6)] * 4


def test_files_asked_for_while_they_are_being_made_are_made_once(tmp_path):
    import threading
    import time

    from vulcan.studio_native.heron.heron.pieces.service import Pieces

    pieces = Pieces(tmp_path)
    try:
        pieces.store.changed.clear()                                     # the timer that makes them on its own: here it is the second thread
        piece, real, made = pieces.store.create("spacer", {"inner": 5, "outer": 12, "height": 8}), pieces.workers.call, []

        def call(op, job, **more):
            made.append(op)
            time.sleep(0.4)
            return real(op, job, **more)

        pieces.workers.call = call
        both = [threading.Thread(target=pieces.files, args=(piece,)) for _ in range(2)]
        for thread in both:
            thread.start()
        for thread in both:
            thread.join()
        assert made == ["files"] and "whole.stl" in pieces.files(piece)["files"]
    finally:
        pieces.close()


def test_a_part_on_a_sheet_of_paper_with_its_shadow():
    k, left, top = 4, 150, 120
    x, y = left + 100 * k, top + 80 * k
    table, shade = Image.new("RGB", (1500, 1100), (92, 66, 48)), Image.new("L", (1500, 1100), 0)
    ImageDraw.Draw(table).rectangle([left, top, left + 297 * k, top + 210 * k], fill=(238, 238, 234))
    ImageDraw.Draw(shade).rounded_rectangle([x + 8, y + 10, x + 78 * k + 8, y + 34 * k + 10], 20, fill=120)
    table = Image.composite(Image.new("RGB", table.size, (60, 55, 50)), table, shade.filter(ImageFilter.GaussianBlur(6)))
    pen = ImageDraw.Draw(table)
    pen.rounded_rectangle([x, y, x + 78 * k, y + 34 * k], 20, fill=(40, 90, 170))
    for hole in (9, 69):
        pen.ellipse([x + (hole - 2.5) * k, y + 14.5 * k, x + (hole + 2.5) * k, y + 19.5 * k], fill=(225, 225, 220))
    out = io.BytesIO()
    noisy = np.asarray(table).astype(float) + np.random.default_rng(1).normal(0, 3, (1100, 1500, 3))
    Image.fromarray(np.clip(noisy, 0, 255).astype(np.uint8)).save(out, "JPEG", quality=90)
    seen = photo.measure_part(out.getvalue(), "a4")
    assert seen["size_mm"] == [pytest.approx(78, abs=0.7), pytest.approx(34, abs=0.7)]
    assert [q["d"] for q in seen["shape"]["holes"]] == [pytest.approx(5, abs=0.5)] * 2


def test_a_part_that_lost_an_end_is_whole_again_with_its_length():
    broken = {"outer": [[-35, -20, 0], [25, -20, 0], [21, -8, 0], [30, 2, 0], [24, 20, 0], [-35, 20, 0]], "inner": [], "holes": [{"x": -27, "y": 10, "d": 5}, {"x": -27, "y": -10, "d": 5}]}
    done = photo.complete(broken, "auto", 90)
    assert photo.size_of(done["shape"]) == (pytest.approx(90, abs=0.3), pytest.approx(40, abs=0.3))
    assert len(done["shape"]["holes"]) == 4 and len(done["shape"]["outer"]) == 4 and done["added"] > 0.2
    for long in (50, 160):                                               # shorter than what is left, or with nothing to copy from
        with pytest.raises(photo.PhotoError):
            photo.complete(broken, "auto", long)


def leaning(flat, degrees, way, away=255.0):
    """The same table seen by a phone that leans: 1600 x 1200, with its focal length written in the picture."""
    from scipy import ndimage

    eye = camera.Camera(camera.focal(b"", 1600, 1200), 1600, 1200)
    lean, turn = math.tan(math.radians(degrees)), math.radians(way)
    v, u = np.mgrid[0:1200, 0:1600]
    on = eye.on_table(np.column_stack([u.reshape(-1), v.reshape(-1)]), (lean * math.cos(turn), lean * math.sin(turn))) * away
    on = (on - eye.on_table(np.array([[800, 600]]), (lean * math.cos(turn), lean * math.sin(turn))) * away) * 8 + [640, 400]
    source = np.asarray(Image.open(io.BytesIO(flat))).astype(float)
    seen = np.stack([ndimage.map_coordinates(source[..., i], [on[:, 1], on[:, 0]], order=1, mode="nearest").reshape(1200, 1600) for i in range(3)], -1)
    out, notes = io.BytesIO(), Image.Exif()
    notes.get_ifd(0x8769)[0xA405] = 26
    Image.fromarray(np.clip(seen, 0, 255).astype(np.uint8)).save(out, "JPEG", quality=90, exif=notes)
    return out.getvalue()


@pytest.mark.parametrize("degrees, way", [(12, 70), (18, -50)])
def test_a_photograph_that_leans_measures_like_one_from_above(degrees, way):
    seen = photo.measure_part(leaning(picture(plate, (60, 62, 66), True), degrees, way), thick=photo.TOP["coin_1eur"])
    assert seen["tilt_deg"] == pytest.approx(degrees, abs=3.5)
    assert seen["size_mm"] == [pytest.approx(78, rel=0.02), pytest.approx(34, rel=0.025)]


def test_the_broken_corner_is_copied_from_the_good_side():
    seen = photo.measure_part(picture(lambda d, k: plate(d, k, broken=True), (60, 62, 66)), thick=photo.TOP["coin_1eur"])
    assert len(seen["shape"]["outer"]) > 4
    done = photo.complete(seen["shape"])
    assert len(done["shape"]["outer"]) == 4 and len(done["shape"]["holes"]) == 2
    _f, _v, kit = engine.make("outline", {"shape": done["shape"], "thick": 3}, SETUP)
    box = kit.made.bodies[0].shape.BoundingBox()
    assert (box.xlen, box.ylen, box.zlen) == (pytest.approx(78, abs=0.4), pytest.approx(34, abs=0.4), pytest.approx(3))
