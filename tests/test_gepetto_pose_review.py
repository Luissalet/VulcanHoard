from pathlib import Path
from types import SimpleNamespace

from vulcan.studio_native.gepetto.blender.pose_textures import (
    prepare_images, project_textures, replacement,
)
from vulcan.studio_native.gepetto.blender.pose_views import DIRECTIONS


def test_material_and_location_must_agree(tmp_path):
    old = tmp_path / "old" / "upscaled_chain" / "eye.0.png"
    local = tmp_path / "textures" / "image-000.png"
    local.parent.mkdir()
    local.write_bytes(b"texture")
    asset = dict(material="eye", sourcePath=str(old), file="textures/image-000.png")
    records = project_textures(dict(assets=[asset]), tmp_path)
    assert replacement(records, {"eye"}, old) == (local, str(old))
    assert replacement(records, {"body"}, old) is None
    assert replacement(records, {"eye"}, old.with_name("eye.1.png")) is None
    assert replacement(records, {"eye"}, tmp_path / old.name) is None
    moved = tmp_path / "old" / "textures" / local.name
    assert replacement(records, {"eye"}, moved) is None
    records = project_textures(dict(assets=[asset]), tmp_path, snapshot=True)
    assert replacement(records, {"eye"}, moved) == (local, str(old))
    records.append(dict(records[0], path=str(local.with_name("other.png"))))
    assert replacement(records, {"eye"}, old) is None


def test_outside_and_missing_are_skipped(tmp_path):
    (tmp_path / "elsewhere.png").touch()
    assets = [dict(material="iris", file=f) for f in ("../elsewhere.png", "gone.png")]
    assert not project_textures(dict(assets=assets), tmp_path / "sources")


def test_upscale_link_and_missing_report(tmp_path):
    class Texture:
        source = "FILE"
        packed_file = None

        def __init__(self, name):
            self.filepath = str(tmp_path / "old" / name)
            self.name = name

        def reload(self):
            assert Path(self.filepath).is_file()

        def pack(self):
            self.packed_file = Path(self.filepath).read_bytes()

    folder = tmp_path / "upscaled_chain"
    folder.mkdir()
    (folder / "eye.0.png").write_bytes(b"upscaled")
    eye, missing = Texture("eye.0.png"), Texture("eye.1.png")
    nodes = [SimpleNamespace(type="TEX_IMAGE", image=i) for i in [eye, eye, missing]]
    mat = SimpleNamespace(name="eye", node_tree=SimpleNamespace(nodes=nodes))
    obj = SimpleNamespace(material_slots=[SimpleNamespace(material=mat)])
    api = SimpleNamespace(context=SimpleNamespace(scene=SimpleNamespace(objects=[obj])),
                          data=SimpleNamespace(filepath=str(tmp_path / "model.blend")),
                          path=SimpleNamespace(abspath=lambda path, library: path))
    eye.library = missing.library = None
    assert prepare_images(api, []) == dict(packed=1, restored=1, missing=["eye.1.png"])
    assert eye.packed_file == b"upscaled"
    assert Path(eye.filepath) == folder / "eye.0.png"
    assert prepare_images(api, [])["restored"] == 0


def test_review_includes_both_profiles_and_overhead():
    assert len(set(DIRECTIONS.values())) == 9
    assert DIRECTIONS["left"] == tuple(-v for v in DIRECTIONS["right"])
    assert DIRECTIONS["top"] == (0, 0, 1)
