"""Orthographic checks of the posed mesh, rendered after saving the editable scene."""

DIRECTIONS = {
    "front": (0, -1, 0), "front-left": (1, -1, 0), "left": (1, 0, 0),
    "back-left": (1, 1, 0), "back": (0, 1, 0), "back-right": (-1, 1, 0),
    "right": (-1, 0, 0), "front-right": (-1, -1, 0), "top": (0, 0, 1),
}


def render_views(context, armature, directory):
    import bpy
    from mathutils import Vector

    scene = context.scene
    graph = context.evaluated_depsgraph_get()
    points = []
    for obj in scene.objects:
        if obj.type != "MESH" or obj.hide_render or obj.find_armature() != armature:
            continue
        evaluated = obj.evaluated_get(graph)
        points.extend(evaluated.matrix_world @ Vector(p) for p in evaluated.bound_box)
    if not points:
        return []
    low = Vector(min(p[i] for p in points) for i in range(3))
    high = Vector(max(p[i] for p in points) for i in range(3))
    center = (low + high) / 2
    extent = high - low
    size = max(extent.z, extent.xy.length, 0.001) * 1.07
    camera = bpy.data.objects.new("Inspection", bpy.data.cameras.new("Inspection"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = size
    camera.data.clip_start = size * 0.001
    camera.data.clip_end = size * 5
    scene.render.resolution_x = scene.render.resolution_y = 640
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "SINGLE"
    scene.display.shading.single_color = (0.72, 0.69, 0.64)
    scene.display.shading.show_cavity = True
    for name, direction in DIRECTIONS.items():
        axis = Vector(direction).normalized()
        camera.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()
        camera.location = center + axis * size * 2
        scene.render.filepath = str(directory / (name + ".png"))
        bpy.ops.render.render(write_still=True)
    return list(DIRECTIONS)
