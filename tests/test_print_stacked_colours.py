"""A piece in several colours: what lies on another colour does not hang in the air; what sticks out still does."""
import pytest
import trimesh

from vulcan.printing import shape


def box(size, at):
    made = trimesh.creation.box(size)
    made.apply_translation([at[0], at[1], at[2] + size[2] / 2])
    return made


def facts(tmp_path, *parts):
    path = tmp_path / "piece.stl"
    trimesh.util.concatenate(parts).export(path)
    return shape.read(path)


def test_a_colour_on_another_needs_no_support(tmp_path):
    seen = facts(tmp_path, box((60, 60, 3), (0, 0, 0)), box((50, 50, 4), (0, 0, 3)), box((10, 10, 2), (5, 5, 7)))
    assert seen["bodies"] == 3 and seen["overhang"] < 30
    assert not any(w["code"] == "overhangs" for w in shape.stable(seen))


def test_what_sticks_out_still_hangs(tmp_path):
    seen = facts(tmp_path, box((30, 30, 10), (0, 0, 0)), box((80, 30, 4), (0, 0, 10)))
    assert seen["overhang"] == pytest.approx(50 * 30, rel=0.06)
    assert any(w["code"] == "overhangs" for w in shape.stable(seen))
