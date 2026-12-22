"""A coloured mesh made into a piece to print, and drawn in its colours."""
import io
import json

import numpy as np
import pytest
import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

from vulcan import figure
from vulcan.agent_tools import call_tool
from vulcan.printing import colours
from vulcan.studio.family_materials import Things

RED, SKIN, HAIR = (180, 30, 34), (226, 180, 150), (60, 36, 24)


def doll(path, tones=(RED, SKIN, HAIR), crumbs=2):
    """What a generator gives: metres, Y up, a texture with its shade and a couple of loose crumbs."""
    body = trimesh.creation.revolve(np.array([(0, 0), (.05, 0), (.05, .08), (.2, .1), (.08, .6), (.1, .75), (0, .8)]), sections=48)
    head = trimesh.creation.icosphere(3, .11).apply_translation((0, 0, .88))
    hair = trimesh.creation.icosphere(3, .115).apply_translation((0, .03, .91))
    parts = [(body, tones[0]), (head, tones[1]), (hair, tones[2])] + [(trimesh.creation.icosphere(1, .005).apply_translation((.4, 0, .2 * i)), (90, 90, 90)) for i in range(crumbs)]
    atlas = np.concatenate([np.tile((np.array(tone) * np.linspace(1.05, .7, 32)[:, None])[:, None], (1, 16, 1)) for _, tone in parts], axis=1)
    points, faces, uv, at = [], [], [], 0
    for i, (mesh, _) in enumerate(parts):
        points.append(mesh.vertices)
        faces.append(mesh.faces + at)
        uv.append(np.stack([np.full(len(mesh.vertices), (i + .5) / len(parts)), np.clip(.5 + .45 * mesh.vertex_normals[:, 2], .02, .98)], axis=1))
        at += len(mesh.vertices)
    v = np.vstack(points)
    look = TextureVisuals(uv=np.vstack(uv), material=PBRMaterial(baseColorTexture=Image.fromarray(np.clip(atlas, 0, 255).astype(np.uint8)), metallicFactor=0.0))
    trimesh.Trimesh(np.stack([v[:, 0], v[:, 2], -v[:, 1]], axis=1), np.vstack(faces), visual=look, process=False).export(path)
    return path


def near(value, tone, reach=30.0):
    pair = figure.lab(np.array([figure._rgb(value), tone], dtype=float))
    return float(np.linalg.norm(pair[0] - pair[1])) < reach


def test_a_generated_mesh_becomes_a_figure_to_print_in_its_colours(services, tmp_path):
    made = call_tool(services, "model_prepare_figure", {"path": str(doll(tmp_path / "marina.glb")), "title": "Marina", "height_mm": 90, "source_ref": "hoard://vulcan/generation/g1"})
    assert made["ok"] and made["closed"] and made["base"] == "round" and abs(made["size_mm"][2] - 90) < 6
    assert len(made["colours"]) <= 4 and near(made["colours"][0]["colour"], RED) and made["colours"][0]["name"]["es"] in ("Rojo", "Granate")
    assert any(near(c["colour"], SKIN) for c in made["colours"]) and any("suelto" in d["es"] for d in made["changes"])
    kept = services.models.get(made["id"])
    assert kept["format"] == "3mf" and kept["watertight"] and kept["bodies"] == 1 and kept["source_ref"] == "hoard://vulcan/generation/g1"
    printed = colours.read(made["path"])                                  # as the slicer reads it back
    assert [row["colour"] for row in printed] == [c["colour"] for c in sorted(made["colours"], key=lambda c: c["slot"])]


def test_what_the_person_says_of_the_print_is_heard(services, tmp_path):
    made = call_tool(services, "model_prepare_figure", {"path": str(doll(tmp_path / "a.glb")), "said": "de 12 cm, sin peana y en dos colores"})
    assert made["height_mm"] == 120 and made["base"] == "none" and len(made["colours"]) == 2 and abs(made["size_mm"][2] - 120) < 0.5
    assert figure.words("a 6,5 cm tall one with a base") == {"height_mm": 65.0, "base": "round"}


def test_a_plain_mesh_that_stands_by_itself_gets_no_base_and_one_colour(services, tmp_path):
    trimesh.creation.box((20, 20, 40)).export(tmp_path / "torre.stl")
    made = call_tool(services, "model_prepare_figure", {"path": str(tmp_path / "torre.stl")})
    assert made["base"] == "none" and len(made["colours"]) == 1 and made["size_mm"] == [40.0, 40.0, 80.0]


def test_an_open_mesh_still_comes_out_and_says_so(tmp_path):
    ball = trimesh.creation.icosphere(3, 10)
    made = figure.build(figure.Skin(np.asarray(ball.vertices), np.asarray(ball.faces)[: len(ball.faces) * 2 // 3]), 50, 3)
    assert made["closed"] or made["warnings"]


@pytest.mark.parametrize("dialect", ["bambu", "prusa"])
def test_the_painted_file_keeps_every_colour_in_each_slicer(tmp_path, dialect):
    made = figure.build(figure.read(doll(tmp_path / "a.glb")), 80, 3)
    again = figure.read(figure.write_3mf(tmp_path / "a.3mf", made, "Marina", dialect))
    assert len(again.faces) == len(made["faces"]) and np.allclose(again.size, np.ptp(made["points"], axis=0), atol=0.02)
    assert {figure._hex(c) for c in np.unique(again.colours, axis=0)} == {c["colour"] for c in made["colours"]}


def test_the_picture_and_the_preview_show_the_colours(services, tmp_path):
    made = call_tool(services, "model_prepare_figure", {"path": str(doll(tmp_path / "a.glb")), "title": "Marina"})
    for source in ({"path": str(tmp_path / "a.glb")}, {"id": made["id"]}):
        shot = call_tool(services, "model_picture", {**source, "size": 256, "engine": "vulcan"})
        pixels = np.asarray(Image.open(shot["path"]).convert("RGB")).reshape(-1, 3).astype(int)
        assert shot["engine"] == "vulcan" and ((pixels[:, 0] > 110) & (pixels[:, 0] > pixels[:, 1] * 2)).mean() > 0.03
    glb = figure.as_glb(figure.read(made["path"]))
    size = trimesh.load(io.BytesIO(glb), file_type="glb", force="scene").extents
    assert abs(size[1] * 1000 - made["size_mm"][2]) < 0.1                       # metres with Y up
    things = Things(services.config.data_dir, lambda module: services.config.data_dir, services.config.data_dir)
    shown = things.shown(__import__("pathlib").Path(made["path"]), "Marina")
    assert "glb" in json.dumps(shown, default=str)
    seen = np.asarray(Image.open(things.poster(tmp_path / "a.glb", "Marina")).convert("RGB")).reshape(-1, 3).astype(int)
    assert ((seen[:, 0] > 90) & (seen[:, 0] > seen[:, 1] * 2)).mean() > 0.03


def _stand(folder):
    trimesh.creation.box((30, 30, 120)).export(folder / "pie.stl")
    return folder / "pie.stl"


def test_a_map_is_looked_at_from_above(services, tmp_path):
    ground = trimesh.creation.box((180, 140, 8))
    ground.visual.face_colors = (60, 120, 60, 255)
    ground.export(tmp_path / "mapa.stl")

    def tall(view):
        made = figure.picture(services, str(tmp_path / "mapa.stl"), view=view, size=320, engine="vulcan")
        seen = np.asarray(Image.open(made["path"]).convert("L"), dtype=float)
        assert made["view"] == view
        return int(((np.abs(seen - np.median(seen, axis=1, keepdims=True)) > 12).sum(axis=1) > 20).sum())
    assert figure._flat(figure.read(tmp_path / "mapa.stl")) and not figure._flat(figure.read(_stand(tmp_path)))
    assert tall("portrait") > 2 * tall("front")                                         # at eye level it would be a thin strip


def test_what_cannot_be_done_is_said(services, tmp_path):
    for bad in ({}, {"path": str(tmp_path / "no.glb")}, {"id": 999}):
        with pytest.raises(Exception, match="Give the id|does not exist"):
            figure.prepare(services, **bad)
