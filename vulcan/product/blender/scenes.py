"""The piece doing its job: one small set for each use. Runs inside Blender with ``shoot.py``."""

import math
import random

import bpy
from mathutils import Matrix, Vector

import props
import stage as s
from stage import MM

GOLDEN = props.GOLDEN


def around(points):
    low, high = [min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]
    return Vector(low), Vector(high)


def books(count, x, y, turn=0.0, seed=2):
    """Books standing in a row, their spines to the camera."""
    rng, at = random.Random(seed), 0.0
    tones = ("#7c3f33", "#2f4a4f", "#c9b48a", "#3d4a35", "#8a5a34", "#4a3a52", "#b7a58c")
    root = props.group("Books", (x, y, 0), (0, 0, turn))
    for i in range(count):
        thick, tall, deep = rng.uniform(16, 34), rng.uniform(180, 225), rng.uniform(120, 145)
        holder = props.group(f"Book place {i}", (at + thick / 2, 0, 0), (0, 0, 0), root)
        one = props.book(holder, (deep, tall, thick), tones[(i + seed) % len(tones)])
        one.matrix_basis = Matrix.Translation((-thick / 2 * MM, 0, tall / 2 * MM)) @ Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
        at += thick + 1.2
    return root, at


def pot(x, y, size=70.0, plant="rosette", tone="#b9694a"):
    """A clay pot with a plant, for the background."""
    root = props.group("Pot", (x, y, 0))
    r, h = size / 2, size * 0.9
    clay = s.plain("Clay", tone, 0.85, spec=0.2)
    s.lathe("Clay pot", [(0.01, 0), (r * 0.72, 0), (r * 0.97, h * 0.8), (r, h * 0.8), (r, h), (r * 0.92, h), (r * 0.9, h * 0.8), (0.01, h * 0.78)], clay, 96, 35, root)
    props.soil(r * 0.9, h * 0.86, root)
    props.rosette(r * 0.95, h * 0.86, root) if plant == "rosette" else props.blades(r * 0.85, h * 0.86, size * 2.3, root)
    return root


def notebook(x, y, turn, size=(148.0, 210.0), tone="#2d3b3f"):
    root = props.group("Notebook", (x, y, 0), (0, 0, turn))
    s.box("Paper", (size[0] - 3, size[1] - 3, 9), 0.6, s.plain("Pages", "#ece6d8", 0.85), root, (0, 0, 1))
    s.box("Cover", (size[0], size[1], 1.6), 0.7, s.cloth(tone), root, (0, 0, 9.6))
    s.box("Cover back", (size[0], size[1], 1.2), 0.5, s.cloth(tone), root)
    s.box("Elastic", (4, size[1] + 0.6, 12.2), 0.3, s.plain("Elastic", "#16181a", 0.7), root, (size[0] / 2 - 12, 0, -0.2))
    return root


def pour(items, place, parent=None, frames=70):
    """Let small things fall into a hollow and stay where they stop."""
    scene = bpy.context.scene
    if scene.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    if world.collection is None:
        world.collection = bpy.data.collections.new("Falling")
    world.substeps_per_frame, world.solver_iterations, world.point_cache.frame_end = 20, 30, frames + 2
    scene.gravity = (0, 0, -9.81)
    solid = [o for o in bpy.data.objects if o.type == "MESH" and o.data.name.startswith("copy-")]
    rng = random.Random(8)

    def body(obj, kind, shape):
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
            bpy.context.view_layer.objects.active = obj
            bpy.ops.rigidbody.object_add(type=kind)
        obj.rigid_body.collision_shape, obj.rigid_body.friction, obj.rigid_body.restitution = shape, 0.6, 0.05
        obj.rigid_body.use_margin, obj.rigid_body.collision_margin = True, 0.0008
        if kind == "ACTIVE":
            obj.rigid_body.mass, obj.rigid_body.linear_damping, obj.rigid_body.angular_damping = 0.02, 0.2, 0.4

    for obj in solid:
        body(obj, "PASSIVE", "MESH")
    w, d = max(place["w"] / 2 - 11, 1), max(place["d"] / 2 - 11, 1)
    for i, obj in enumerate(items):
        a, far = i * GOLDEN, math.sqrt(rng.random())
        obj.location = [v * MM for v in (place["x"] + w * far * math.cos(a), place["y"] + d * far * math.sin(a), place["top"] + 10 + i // 3 * 11.0)]
        obj.rotation_euler = [rng.uniform(0, 6.28) for _ in range(3)]
        body(obj, "ACTIVE", "CONVEX_HULL")
    for frame in range(1, frames + 1):
        scene.frame_set(frame)
    bpy.context.view_layer.update()
    rest = {obj: obj.matrix_world.copy() for obj in items}
    for obj in (*items, *solid):
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
            bpy.context.view_layer.objects.active = obj
            bpy.ops.rigidbody.object_remove()
    scene.frame_set(1)
    floor = place["floor"] * MM - 0.02
    for obj, matrix in rest.items():
        obj.matrix_world = matrix
        away = matrix.translation.xy - Vector((place["x"] * MM, place["y"] * MM))
        if matrix.translation.z < floor or abs(away.x) > place["w"] / 2 * MM or abs(away.y) > place["d"] / 2 * MM:
            bpy.data.objects.remove(obj, do_unlink=True)       # it jumped out


# ---------------------------------------------------------------- one for each use

def planter(session, shot):
    place, points = shot["place"], session.points()
    root = session.piece()
    fill = place["top"] - max(4.0, (place["top"] - place["floor"]) * 0.12)
    props.soil(place["r"] * 0.985, fill, root).location = (place["x"] * MM, place["y"] * MM, 0)
    small = place["r"] < 34
    plant = props.group("Plant", (place["x"], place["y"], 0), parent=root)
    tall = place["r"] * 1.1 if small else min(260.0, max(120.0, place["top"] * 2.1))
    props.rosette(place["r"] * 0.9, fill, plant) if small else props.blades(place["r"] * 0.9, fill, tall, plant)
    crown = [Vector(((place["x"] + i * place["r"] * 1.2) * MM, (place["y"] + j * place["r"] * 1.2) * MM, (fill + tall) * MM)) for i in (-1, 1) for j in (-1, 1)]
    return points + crown, dict(el=10, room=(0.6, 0.8))


def candle(session, shot):
    place = shot["place"]
    session.piece()
    props.candle(place["floor"], min(18.6, place["r"] - 0.6), at=(place["x"], place["y"]))
    points = session.points()
    return points + [Vector((place["x"] * MM, place["y"] * MM, (place["floor"] + 40) * MM))], dict(el=16, look="walnut", light=0.2, room=(0.5, 0.62), exposure=0.35, side=-24)


def lamp(session, shot):
    session.piece(see_through=True)
    points = session.points()
    low, high = around(points)
    props.bulb(max(4.0, (high.z - low.z) / MM * 0.5 - 38), power=1.6 * max(0.3, (high.z - low.z) / 1.5) ** 2)
    return points, dict(el=9, look="walnut", light=0.16, room=(0.5, 0.68), exposure=0.0)


def coaster(session, shot):
    place = shot["place"]
    session.piece()
    cup = props.mug()
    cup.location, cup.rotation_euler = (place["x"] * MM, place["y"] * MM, place["z"] * MM), (0, 0, math.radians(-38))
    points = session.points()
    return points + [Vector((i * 0.62, j * 0.45, (place["z"] + 95) * MM)) for i in (-1, 1) for j in (-1, 1)], dict(el=22, room=(0.7, 0.72))


def phone(session, shot):
    place = shot["place"]
    session.piece()
    root = props.phone()
    up, normal = Vector(place["up"]), Vector(place["normal"])
    side = up.cross(normal)
    turn = Matrix((side, up, normal)).transposed()
    root.matrix_basis = Matrix.Translation(Vector(place["foot"]) * MM + normal * 0.004) @ turn.to_4x4()
    head = Vector(place["foot"]) * MM + up * 1.5
    return session.points() + [head + side * 0.36, head - side * 0.36], dict(el=12, room=(0.6, 0.76), front=math.degrees(math.atan2(normal.x, -normal.y)))


def headphones(session, shot):
    place = shot["place"]
    session.piece()
    root = props.headphones()
    root.location = (place["x"] * MM, place["y"] * MM, (place["z"] + 3.4) * MM)
    # the band crosses the ridge it hangs from
    root.rotation_euler = (0, 0, 0 if place["along"] == "y" else math.pi / 2)
    reach = 0.95
    ends = [Vector((place["x"] * MM + i * reach, place["y"] * MM, (place["z"] - 60) * MM)) for i in (-1, 1)] if place["along"] == "y" else \
        [Vector((place["x"] * MM, place["y"] * MM + i * reach, (place["z"] - 60) * MM)) for i in (-1, 1)]
    return session.points() + ends + [Vector((place["x"] * MM, place["y"] * MM, (place["z"] + 14) * MM))], dict(el=10, room=(0.62, 0.8), front=0 if place["along"] == "y" else 90)


def pens(session, shot):
    rng = random.Random(6)
    session.piece()
    top = 0.0
    kinds = ("pencil", "marker", "brush", "pencil", "pencil", "marker")
    for i, place in enumerate(shot["places"][:9]):
        for k in range(1 if place["r"] < 9 else 2 if place["r"] < 24 else 3):
            if place["top"] - place["floor"] < 22:
                continue
            props.leaning(kinds[(i + k * 2) % len(kinds)], place, rng.uniform(0, 6.28) if k == 0 else rng.uniform(0, 6.28), rng)
            top = max(top, place["floor"] + 165)
    points = session.points()
    low, high = around(points)
    return points + [Vector((x, y, top * MM)) for x in (low.x, high.x) for y in (low.y, high.y)], dict(el=20, room=(0.6, 0.8))


def fill(session, shot):
    place = shot["place"]
    session.piece()
    steel, brass = s.plain("Zinc", "#b4b6b8", 0.32, 1.0), s.plain("Brass bolt", "#b8924e", 0.3, 1.0)
    count = int(max(8, min(64, place["w"] * place["d"] * min(place["top"] - place["floor"], 45) * 0.36 / 1150)))
    items = [props.screw(None, 14.0 + 4 * (i % 3), brass if i % 5 == 0 else steel) for i in range(count)]
    pour(items, place)
    return session.points(), dict(el=36, room=(0.62, 0.72))


def hook(session, shot):
    place = shot["place"]
    session.piece()
    keys = props.key_ring()
    keys.location = (place["x"] * MM, place["y"] * MM, (place["z"] + 1.0) * MM)
    return session.points() + [Vector((place["x"] * MM, place["y"] * MM, (place["z"] - 62) * MM))], dict(el=8, room=(0.4, 0.74), side=24)


def wallart(session, shot):
    session.piece()
    points = session.points()
    low, high = around(points)
    s.table(s.wood("oak"), (60.0, 5.0), (0.0, -1.6, low.z - 1.1))
    pot((high.x / MM) * 0.9, -90, 84, "rosette").location.z = low.z - 1.1
    return points, dict(el=4, room=(0.46, 0.6), side=10)


def decor(session, shot):
    """On a shelf, between books and a plant."""
    session.piece()
    points = session.points()
    low, high = around(points)
    far = max(75.0, (high.y / MM) + 70)
    row, width = books(5, high.x / MM + 26, far, 0)
    pot(low.x / MM - 62, far + 6, 78, "rosette")
    return points, dict(el=9, room=(0.44, 0.62), side=-14, look=shot.get("look") or "walnut")


def bench(session, shot):
    """On a workbench, with bolts and a pencil."""
    session.piece()
    points = session.points()
    low, high = around(points)
    rng = random.Random(3)
    pen = props.pencil(None, "#b5452f")
    pen.location, pen.rotation_euler = ((high.x / MM + 22) * MM, (low.y / MM - 6) * MM, 3.45 * MM), (0.5, 0, math.radians(64))
    for i in range(6):
        bolt = props.screw(None, 16 + 6 * (i % 2))
        bolt.location = ((low.x / MM - 20 - 16 * rng.random()) * MM, (low.y / MM + 13 * i - 14) * MM, 4.9 * MM)
        bolt.rotation_euler = (math.radians(90), rng.uniform(0, 6), rng.uniform(0, 6))
    return points, dict(el=30, room=(0.5, 0.6), look="stone")


def cable(session, shot):
    """On the edge of a desk, holding a charging cable."""
    place = shot["place"]
    session.piece()
    points = session.points()
    low, high = around(points)
    thick = min(place["r"] * 0.86, 3.0)
    x, z = place["x"], place["z"] - (place["r"] - thick) * 0.8
    near, far = low.y / MM, high.y / MM
    path = [(x + 34, near - 150, thick), (x + 14, near - 96, thick), (x - 5, near - 48, thick + 0.4), (x - 1.5, near - 20, z * 0.8), (x, near - 4, z), (x, 0, z), (x, far + 4, z), (x + 2, far + 24, z * 0.7), (x + 14, far + 62, thick), (x + 60, far + 105, thick), (x + 130, far + 118, thick)]
    s.tube("Cable", path, thick, s.plain("Cable", "#ecebe6", 0.5, sheen=0.1), resolution=16)
    notebook(low.x / MM - 128, far + 150, 12)
    return points + [Vector((x * MM, (near - 30) * MM, 0)), Vector((x * MM, (far + 30) * MM, 0))], dict(el=26, room=(0.4, 0.5), side=-30)


def desk(session, shot):
    """On a desk, with a notebook and a cup behind."""
    session.piece()
    points = session.points()
    low, high = around(points)
    book = notebook(low.x / MM - 96, high.y / MM + 118, 14)
    pen = props.pencil(book)
    pen.location, pen.rotation_euler = (-40 * MM, -50 * MM, 14.7 * MM), (0.5, 0, math.radians(48))
    cup = props.mug(None, "#cfd6d2")
    cup.location, cup.rotation_euler = ((high.x / MM + 74) * MM, (high.y / MM + 96) * MM, 0), (0, 0, math.radians(-30))
    return points, dict(el=22, room=(0.42, 0.56))


BUILDERS = {"cable": cable, "planter": planter, "candle": candle, "lamp": lamp, "coaster": coaster, "phone": phone, "headphones": headphones, "pens": pens, "fill": fill, "hook": hook,
            "wallart": wallart, "decor": decor, "bench": bench, "desk": desk}


def build(session, shot):
    """Put the piece to work and set the camera for it."""
    frame, how = BUILDERS.get(shot["scene"], desk)(session, shot)
    az = how.get("front", 0) + how.get("side", shot.get("side", 24))
    look = session.styles.get(how.get("look") or "") or (session.style if session.style["floor"][0] != "sweep" else session.styles["oak"])
    session.set(frame if "light" in how else session.points(), az, look, how.get("light", 1.0), far=how.get("far", 5.5))
    session.camera(frame, az, how.get("el", 16), room=how.get("room", (0.55, 0.7)), subject=session.points(), sharp=5.0)
    session.exposure = how.get("exposure", 0.0)
