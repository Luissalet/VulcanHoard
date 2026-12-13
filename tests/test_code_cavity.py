"""Cavity dimensions must come from the interior of a measured solid."""
import pytest
import trimesh

from vulcan import code_checks as checks


@pytest.fixture
def tray():
    # Four rings, walking up the outside and down the inside.
    vertices = [(x, y, z) for a, b, z in [(60, 36, 0), (60, 36, 18), (55, 31, 18), (55, 31, 5)]
                for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]]
    faces = [(0, 2, 1), (0, 3, 2), (12, 13, 14), (12, 14, 15)]
    for base in (0, 4, 8):
        for i in range(4):
            a, b = base + i, base + (i + 1) % 4
            faces.extend([(a, b, b + 4), (a, b + 4, a + 4)])
    return trimesh.Trimesh(vertices, faces, process=False)


def measure(mesh):
    return checks.measure_part(mesh.vertices, mesh.faces, want_rounds=False, want_walls=False)


@pytest.mark.parametrize("description", [
    "Exterior 120 x 72 x 18 mm. Interior centrado de 110 x 62 mm con 13 mm de profundidad.",
    "Tray 120x72x18. Inside 62 x 110 mm, 13 mm deep.",
    "Exterior 12 x 7,2 x 1,8 cm, hueco 11 x 6,2 cm y profundidad interior de 1,3 cm",
    "120 x 72 x 18 mm outside, 110 x 62 mm inside and 13 mm deep",
])
def test_opening_and_depth_come_from_geometry(tray, description):
    tray.apply_translation([38, -60, 11])
    measured = measure(tray)
    assert measured["cavity_mm"] == [110, 62, 13]
    reqs = checks.parse_requirements(description)
    assert [r.get("scope") for r in reqs] == [None, "interior", "interior"]
    result = checks.verify(reqs, measured)
    assert result["ok"] is True and result["met"] == result["total"] == 3
    assert result["items"][-1]["actual"] == 13
    assert "interior size" in checks.requirements_prompt(reqs)


def test_each_miss_remains_actionable(tray):
    description = "Exterior 130x72x18, interior 120x72, profundidad interior de 18 mm"
    measured = measure(tray)
    result = checks.verify(checks.parse_requirements(description), measured)
    assert result["ok"] is False and result["met"] == 0
    assert [i["actual"] for i in result["items"]] == [[120, 72, 18], [110, 62], 13]
    assert "interior depth 18 mm: built 13 mm" in checks.feedback(result, measured)
    # The depth cannot swap with either horizontal dimension.
    assert checks.verify(checks.parse_requirements("cavity 110x13x62"), measured)["ok"] is False
    assert checks.verify(checks.parse_requirements("interior 62x110x13"), measured)["ok"] is True


@pytest.mark.parametrize("shape", ["solid", "multiple", "open", "tilted", "inverted"])
def test_unmeasured_cavity_cannot_pass_or_hide_an_exterior_failure(tray, shape):
    if shape == "solid":
        tray = trimesh.creation.box(extents=[120, 72, 18])
    elif shape == "multiple":
        tray = trimesh.util.concatenate([tray, tray.copy().apply_translation([0, 0, 25])])
    elif shape == "open":
        tray.update_faces(range(27))
    elif shape == "tilted":
        tray.vertices[12, 2] += 1
    else:
        tray.apply_transform(trimesh.transformations.rotation_matrix(3.141592653589793, [1, 0, 0]))
    measured = measure(tray)
    assert "cavity_mm" not in measured
    pending = checks.verify(checks.parse_requirements("120x72 mm. Interior 120x72 mm"), measured)
    assert pending["ok"] is None and pending["met"] == pending["total"] == 1
    assert pending["unverified"] == 1 and pending["items"][1]["actual"] is None
    failed = checks.verify(checks.parse_requirements("Interior 110x62, exterior 400x320"), measured)
    assert failed["ok"] is False and failed["items"][0]["ok"] is None
    assert failed["items"][1]["ok"] is False
    assert "interior" not in checks.feedback(failed, measured)


def test_inner_scope_stays_local():
    for text in ("Interior 100x50. 120x72x18", "100x50 interior, caja 120x72x18", "pocket 100x50; tray 120x72x18",
                 "cavity 100x50, 120x72x18"):
        assert [r.get("scope") for r in checks.parse_requirements(text)] == ["interior", None]
    assert "scope" not in checks.parse_requirements("tray with an interior divider, 120x72x18")[0]


@pytest.mark.parametrize("width,length,ok", [(110, 110, False), (62, 62, False), (110, 62, True), (62, 110, True)])
def test_opening_width_and_length_use_distinct_axes(tray, width, length, ok):
    reqs = checks.parse_requirements(f"ancho interior {width} y largo interior {length}")
    check = checks.verify(reqs, measure(tray))
    assert check["ok"] is ok
    assert sorted(item["actual"] for item in check["items"]) == [62, 110]


def test_fondo_is_ambiguous_near_a_cavity(tray):
    for text in ("fondo de 5 mm", "13 mm de fondo"):
        reqs = checks.parse_requirements("bandeja 120x72x18, hueco 110x62, " + text)
        result = checks.verify(reqs, measure(tray))
        assert result["ok"] is None and result["met"] == 2 and result["unverified"] == 1
        assert result["items"][-1]["actual"] is None
    exterior = checks.parse_requirements("hueco 110x62, fondo exterior de 42 mm")
    assert checks.verify(exterior, measure(tray))["ok"] is False


def test_regeneration_recovers_legacy_scope_but_preserves_overrides():
    from vulcan.code_model import _stored_requirements

    original = checks.parse_requirements("110x62")
    record = {"description": "inside 110x62", "requirements": original}
    assert _stored_requirements(record)[0]["scope"] == "interior"
    assert "scope" not in original[0]
    assert _stored_requirements(dict(record, description="inside 80x40")) == original
    assert _stored_requirements(dict(record, requirements_check={"unverified": 0})) == original
