"""Recover project textures by material and exact provenance before posing."""
from pathlib import Path


def project_textures(project, root, snapshot=False):
    root = root.resolve()
    result = []
    for asset in project["assets"]:
        if not asset.get("material") or not asset.get("file"):
            continue
        path = (root / asset["file"]).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            continue
        result.append(dict(material=asset["material"], path=str(path),
                           source=asset.get("sourcePath", ""), snapshot=snapshot))
    return result


def replacement(records, materials, original):
    candidates = {}
    for item in records:
        if item["material"] not in materials:
            continue
        target = Path(item["path"])
        if item["source"] and Path(item["source"]).is_absolute() and Path(item["source"]) == original:
            candidates[target] = item["source"]
        elif (item["snapshot"] and target.parent.name == "textures"
              and original.parts[-2:] == target.parts[-2:]):
            candidates[target] = item["source"]
    return next(iter(candidates.items())) if len(candidates) == 1 else None


def prepare_images(bpy, records):
    owners = {}
    for obj in bpy.context.scene.objects:
        for slot in obj.material_slots:
            mat = slot.material
            if mat and mat.node_tree:
                for node in mat.node_tree.nodes:
                    if node.type == "TEX_IMAGE" and node.image:
                        owners.setdefault(node.image, set()).add(mat.name)
    report = dict(packed=0, restored=0, missing=[])
    for image, materials in owners.items():
        if image.source != "FILE":
            continue
        if not image.packed_file:
            path = Path(bpy.path.abspath(image.filepath, library=image.library))
            if not path.is_file():
                # A moved character folder keeps exact names, including eye indices.
                local = Path(bpy.data.filepath).parent / "upscaled_chain" / path.name
                if local.is_file():
                    match = (local, str(local))
                else:
                    match = replacement(records, materials, path)
                if match is None:
                    report["missing"].append(image.name)
                    continue
                target, original = match
                image.filepath = str(target)
                image.reload()
                image.pack()
                # Keep the name used by the material swapper even when the
                # imported project stores pixels under a generated asset id.
                if original and Path(original).is_absolute():
                    image.filepath_raw = original
                report["restored"] += 1
            else:
                image.pack()
                match = replacement(records, materials, path)
                if match and match[0] == path and match[1] and Path(match[1]).is_absolute():
                    image.filepath_raw = match[1]
        if image.packed_file:
            report["packed"] += 1
        else:
            report["missing"].append(image.name)
    return report
