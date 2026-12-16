"""Find what each pixel of a stored articulation view shows, using the view's own camera and pose."""
import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

MAX_RAYS = 4096


def grid(low, high, count):
    step = max(1, (high - low + count - 1) // count)
    return range(low + min(step // 2, high - low - 1), high, step)


def visible(scene, request):
    """The meshes drawn in that view: the untouched source, or the articulated pieces."""
    parts = [obj for obj in scene.objects if obj.type == "MESH" and obj.get("articulation_part")]
    if request["source"]:
        return [obj for obj in scene.objects if obj.type == "MESH" and not obj.get("articulation_part")]
    return parts


def main(scene_path, output, request):
    bpy.ops.wm.open_mainfile(filepath=str(scene_path), use_scripts=False)
    scene = bpy.context.scene
    frame = request["frame"]
    if frame is None:
        frame = next((mark.frame for mark in scene.timeline_markers if mark.name == request["pose"]), scene.frame_current)
    scene.frame_set(frame)
    targets = visible(scene, request)
    for obj in scene.objects:
        obj.hide_set(obj not in targets)
        obj.hide_viewport = obj not in targets
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    camera = Matrix(request["camera"]["matrix"])
    span = request["camera"]["orthographic_span"]
    width, height = request["size"]
    longest = max(width, height)
    x0, y0, x1, y1 = request["box"]
    side = max(1, int(MAX_RAYS ** 0.5))
    heading = (camera.to_3x3() @ Vector((0, 0, -1))).normalized()
    start = request["camera"].get("clip_start", 0.0)
    hits, rays = {}, 0
    for y in grid(y0, y1, side):
        for x in grid(x0, x1, side):
            rays += 1
            local = Vector(((x + 0.5 - width / 2) / longest * span, (height / 2 - y - 0.5) / longest * span, 0))
            hit, point, normal, face, obj, _ = scene.ray_cast(graph, camera @ local + heading * start, heading)
            if not hit:
                continue
            evaluated = obj.evaluated_get(graph)
            polygons = evaluated.data.polygons
            slot = polygons[face].material_index if face < len(polygons) else 0
            material = obj.material_slots[slot].material.name if slot < len(obj.material_slots) and obj.material_slots[slot].material else None
            key = (obj.get("articulation_part") or obj.name, material)
            row = hits.setdefault(key, {"part": key[0], "object": obj.name, "material": material, "pixels": 0,
                                        "first": {"pixel": [x, y], "point": list(point), "normal": list(normal), "face": face}})
            row["pixels"] += 1
    parts = sorted(hits.values(), key=lambda row: -row["pixels"])
    for row in parts:
        row["share"] = round(row["pixels"] / rays, 4)
    output.write_text(json.dumps({"hit": bool(parts), "part": parts[0]["part"] if parts else None,
                                  "material": parts[0]["material"] if parts else None, "parts": parts, "rays": rays,
                                  "background_share": round(1 - sum(row["pixels"] for row in parts) / rays, 4),
                                  "frame": frame}), encoding="utf-8")


if __name__ == "__main__":
    scene_file, output_file, request_json = sys.argv[sys.argv.index("--") + 1:]
    main(Path(scene_file), Path(output_file), json.loads(request_json))
