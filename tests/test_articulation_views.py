"""Optional comparison views, blurred artwork, parts under a pixel and reversible clean-up of packages."""
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest
import trimesh
from PIL import Image

from vulcan.agent_tools import call_tool
from vulcan.blender_render import find_blender

pytestmark = pytest.mark.skipif(find_blender() is None, reason="Blender is not installed")


@pytest.fixture
def rig(services, tmp_path):
    source = tmp_path / "plate.glb"
    plate = trimesh.creation.box((2, 0.2, 2)).subdivide().subdivide().subdivide()
    plate.visual.vertex_colors = [192, 192, 192, 255]
    plate.export(source)
    return call_tool(services, "articulation_build", {
        "source": str(source), "selection_views": False, "body_bone": "root",
        "bones": [{"name": "root", "head": [0, 0, 0], "tail": [0, 0, 1]}],
        "panels": [{"name": "card", "outline": [[2, 0, 0], [3, 0, 0], [3, 1, 0], [2, 1, 0]],
                    "thickness": 0.01, "rgb": [0.5, 0.5, 0.5], "bone": "root", "reference": "Plain card"}],
    })


def finish(services, rig, tmp_path, *, blur=0, cameras=()):
    art = tmp_path / "noise.png"
    pixels = np.indices((64, 64)).sum(axis=0) % 2 * 255
    Image.fromarray(np.stack([pixels] * 3, axis=-1).astype(np.uint8)).save(art)
    result = call_tool(services, "articulation_finish", {
        "source": rig["files"]["scene"], "source_sha256": rig["artifacts"]["scene"]["sha256"], "cameras": list(cameras), "view_size": 256,
        "edits": [{"mode": "colour", "part": "body", "path": str(art), "sha256": sha256(art.read_bytes()).hexdigest(), "blur_px": blur,
                   "feather": 0, "origin": [-1.05, -1.05, 0], "right": [2.1, 0, 0], "up": [0, 2.1, 0], "depth": [0.05, 0.15]}],
    })
    scene = trimesh.load(result["files"]["rigged"], force="scene", process=False)
    body = scene.geometry[scene.graph["body"][1]]
    top = np.asarray(body.vertices)[:, 1] > 0.09
    return result, np.asarray(body.visual.vertex_attributes["color"])[top][:, :3]


def test_finish_without_cameras_and_blurred_artwork(services, rig, tmp_path):
    sharp, crisp = finish(services, rig, tmp_path)
    assert sharp["views"] == {} and Path(sharp["files"]["scene"]).is_file()
    _, soft = finish(services, rig, tmp_path, blur=4)
    assert crisp.std() > 0.15 and soft.std() < crisp.std() / 5
    assert soft.mean() == pytest.approx(crisp.mean(), abs=0.1)


def test_a_view_pixel_names_the_part_and_the_packages_can_be_retired(services, rig, tmp_path):
    result, _ = finish(services, rig, tmp_path, cameras=[{"name": "top", "direction": [0, 0, 1], "focus": [1, 0, 0], "view_scale": 5}])
    to_camera = np.linalg.inv(result["cameras"]["views"]["top"]["matrix"])

    def at(x, y):  # 5 m across 256 pixels
        right, up = (to_camera @ [x, y, 0.1, 1])[:2] * 256 / 5
        return [round(128 + right), round(128 - up)]

    ask = lambda **area: call_tool(services, "articulation_view_pixel", {"id": result["id"], "file": "after-top.png", **area})
    body, card, empty = ask(pixel=at(0, 0)), ask(pixel=at(2.5, 0.5)), ask(pixel=at(2.5, -0.8))
    assert (body["part"], card["part"], empty["hit"]) == ("body", "card", False)
    assert body["parts"][0]["first"]["point"][2] == pytest.approx(0.1, abs=1e-3) and body["material"] and card["material"]
    whole = ask(box=[0, 0, 256, 256])
    assert [row["part"] for row in whole["parts"]] == ["body", "card"]
    assert whole["parts"][0]["share"] == pytest.approx(4 / 25, abs=0.02) and whole["parts"][1]["share"] == pytest.approx(1 / 25, abs=0.01)

    listed = call_tool(services, "articulation_packages", {})
    rows = {row["id"]: row for row in listed["packages"]}
    assert rows[rig["id"]]["superseded_by"] == [result["id"]] and rows[result["id"]]["superseded_by"] == []
    gone = call_tool(services, "articulation_retire", {"ids": [rig["id"]]})
    assert gone["changed"] == 1 and not Path(rig["files"]["scene"]).exists()
    assert [row["id"] for row in call_tool(services, "articulation_packages", {})["packages"]] == [result["id"]]
    back = call_tool(services, "articulation_retire", gone["undo"])
    assert back["changed"] == 1 and Path(rig["files"]["scene"]).is_file()
