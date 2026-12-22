"""The photo studio, inside Blender: units, meshes from raw arrays, materials, light, camera. One Blender unit is 100 mm.

Only the standard library and ``bpy``: some builds of Blender come without numpy."""

import array
import math

import bpy
from mathutils import Vector

MM = 0.01


def lin(value):
    """``#rrggbb`` or a triple of sRGB values in 0..1, as scene-linear."""
    if isinstance(value, str):
        value = [int(value.lstrip("#")[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in value)


def link(obj, parent=None):
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


# ---------------------------------------------------------------- meshes

def _floats(path, kind="f"):
    data = array.array(kind)
    with open(path, "rb") as stream:
        data.frombytes(stream.read())
    return data


def soften(mesh, angle=32.0):
    """Smooth faces with the real corners kept sharp, on any Blender since 3.6. The printer follows the facets of the file, so
    a piece is only softened by a few degrees: what is faceted on screen is faceted on the table."""
    mesh.polygons.foreach_set("use_smooth", array.array("b", [1]) * len(mesh.polygons))
    if hasattr(mesh, "set_sharp_from_angle"):
        mesh.set_sharp_from_angle(angle=math.radians(angle))
    elif hasattr(mesh, "use_auto_smooth"):
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(angle)
    mesh.update()


def raw_mesh(name, folder, smooth=32.0):
    """A mesh written by ``photos.write_part``: vertices in millimetres, their place on the print bed, and triangles."""
    co, printed, tris = _floats(f"{folder}/co.f32"), _floats(f"{folder}/print.f32"), _floats(f"{folder}/tri.i32", "i")
    mesh = bpy.data.meshes.new(name)
    count, faces = len(co) // 3, len(tris) // 3
    mesh.vertices.add(count)
    mesh.vertices.foreach_set("co", array.array("f", [v * MM for v in co]))
    mesh.loops.add(faces * 3)
    mesh.loops.foreach_set("vertex_index", tris)
    mesh.polygons.add(faces)
    mesh.polygons.foreach_set("loop_start", array.array("i", range(0, faces * 3, 3)))
    try:
        mesh.polygons.foreach_set("loop_total", array.array("i", [3]) * faces)
    except (AttributeError, RuntimeError):
        pass                                        # read-only since 4.1: worked out from loop_start
    layer = mesh.attributes.new("print_co", "FLOAT_VECTOR", "POINT")
    layer.data.foreach_set("vector", printed)
    mesh.update(calc_edges=True)
    mesh.validate()
    if smooth:
        soften(mesh, smooth)
    return mesh


def from_pydata(name, verts, faces, smooth=35.0, material=None, parent=None, at=(0, 0, 0)):
    """A prop: vertices in millimetres."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x * MM, y * MM, z * MM) for x, y, z in verts], [], faces)
    mesh.update()
    if smooth:
        soften(mesh, smooth)
    obj = link(bpy.data.objects.new(name, mesh), parent)
    obj.location = [v * MM for v in at]
    for item in (material if isinstance(material, (list, tuple)) else [material] if material else []):
        mesh.materials.append(item)
    return obj


def lathe(name, profile, material=None, steps=96, smooth=40.0, parent=None, at=(0, 0, 0), bands=None):
    """A turned object from ``[(radius, z)]``; ``bands`` gives the material index of each step of the profile."""
    verts, faces, slots = [], [], []
    for r, z in profile:
        verts += [(r * math.cos(2 * math.pi * i / steps), r * math.sin(2 * math.pi * i / steps), z) for i in range(steps)]
    for row in range(len(profile) - 1):
        for i in range(steps):
            j = (i + 1) % steps
            faces.append((row * steps + i, row * steps + j, (row + 1) * steps + j, (row + 1) * steps + i))
            slots.append(bands[row] if bands else 0)
    obj = from_pydata(name, verts, faces, 0, material, parent, at)
    if bands:
        obj.data.polygons.foreach_set("material_index", array.array("i", slots))
    soften(obj.data, smooth)
    return obj


def tube(name, points, radius, material=None, parent=None, cyclic=False, resolution=8):
    """A cord through ``points`` (millimetres)."""
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution, curve.use_fill_caps = "3D", radius * MM, 6, True
    line = curve.splines.new("NURBS")
    line.points.add(len(points) - 1)
    for item, point in zip(line.points, points):
        item.co = (*[v * MM for v in point], 1.0)
    line.order_u, line.use_endpoint_u, line.use_cyclic_u, line.resolution_u = 4, True, cyclic, resolution
    if material:
        curve.materials.append(material)
    return link(bpy.data.objects.new(name, curve), parent)


def box(name, size, radius=1.0, material=None, parent=None, at=(0, 0, 0), segments=3):
    """A block with its bottom on ``at`` and rounded edges, in millimetres."""
    x, y, z = (v / 2 for v in size)
    verts = [(i * x, j * y, z + k * z) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    obj = from_pydata(name, verts, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], 0, material, parent, at)
    if radius:
        bevel = obj.modifiers.new("edge", "BEVEL")
        bevel.width, bevel.segments, bevel.limit_method = radius * MM, segments, "ANGLE"
        obj.data.polygons.foreach_set("use_smooth", array.array("b", [1]) * len(obj.data.polygons))
        if hasattr(obj.data, "use_auto_smooth"):
            obj.data.use_auto_smooth = True
            obj.data.auto_smooth_angle = math.radians(40)
        bevel.harden_normals = hasattr(obj.data, "use_auto_smooth")
    return obj


# ---------------------------------------------------------------- materials

class Nodes:
    """A short way to wire a shader."""

    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.tree = self.mat.node_tree
        self.out = next(n for n in self.tree.nodes if n.type == "OUTPUT_MATERIAL")
        self.bsdf = next(n for n in self.tree.nodes if n.type == "BSDF_PRINCIPLED")

    def add(self, kind, **settings):
        node = self.tree.nodes.new("ShaderNode" + kind)
        for key, value in settings.items():
            setattr(node, key, value)
        return node

    def put(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value
        return self

    def math(self, op, a, b=None, c=None, clamp=False):
        node = self.add("Math", operation=op, use_clamp=clamp)
        for socket, value in zip(node.inputs, (a, b, c)):
            if value is not None:
                self.put(socket, value)
        return node.outputs[0]

    def dot(self, vector, axis):
        node = self.add("VectorMath", operation="DOT_PRODUCT")
        self.put(node.inputs[0], vector)
        node.inputs[1].default_value = axis
        return node.outputs["Value"]

    def smooth(self, value, low, high):
        node = self.add("MapRange", interpolation_type="SMOOTHSTEP")
        self.put(node.inputs["Value"], value)
        node.inputs["From Min"].default_value, node.inputs["From Max"].default_value = low, high
        return node.outputs[0]

    def mix(self, factor, a, b, blend="MIX"):
        node = self.add("Mix", data_type="RGBA", blend_type=blend)
        first, second = [i for i in node.inputs if i.type == "RGBA"][:2]
        self.put(next(i for i in node.inputs if i.type == "VALUE"), factor).put(first, a).put(second, b)
        return next(o for o in node.outputs if o.type == "RGBA")

    def noise(self, vector, scale, detail=2.0, rough=0.5, distortion=0.0):
        node = self.add("TexNoise")
        if vector is not None:
            self.put(node.inputs["Vector"], vector)
        node.inputs["Scale"].default_value, node.inputs["Detail"].default_value, node.inputs["Roughness"].default_value = scale, detail, rough
        node.inputs["Distortion"].default_value = distortion
        return node.outputs[0]

    def ramp(self, value, stops):
        node = self.add("ValToRGB")
        self.put(node.inputs[0], value)
        ramp = node.color_ramp
        while len(ramp.elements) < len(stops):
            ramp.elements.new(0.5)
        for element, (at, color) in zip(ramp.elements, stops):
            element.position, element.color = at, (*color, 1.0) if len(color) == 3 else color
        return node.outputs[0]

    def bump(self, height, distance, strength=1.0, normal=None):
        node = self.add("Bump")
        node.inputs["Distance"].default_value = distance * MM
        self.put(node.inputs["Strength"], strength).put(node.inputs["Height"], height)
        if normal is not None:
            self.put(node.inputs["Normal"], normal)
        return node.outputs[0]

    def object_co(self):
        return self.add("TexCoord").outputs["Object"]

    def set(self, **values):
        names = {"color": ("Base Color",), "rough": ("Roughness",), "metal": ("Metallic",), "normal": ("Normal",), "sss": ("Subsurface Weight", "Subsurface"),
                 "spec": ("Specular IOR Level", "Specular"), "coat": ("Coat Weight", "Clearcoat"), "coat_rough": ("Coat Roughness", "Clearcoat Roughness"),
                 "sheen": ("Sheen Weight", "Sheen"), "through": ("Transmission Weight", "Transmission"), "ior": ("IOR",), "radius": ("Subsurface Radius",),
                 "sss_scale": ("Subsurface Scale",)}
        for key, value in values.items():
            socket = next((self.bsdf.inputs[n] for n in names[key] if n in self.bsdf.inputs), None)
            if socket is not None:
                self.put(socket, (*value, 1.0) if key == "color" and isinstance(value, tuple) and len(value) == 3 else value)
        return self


def plain(name, color, rough=0.5, metal=0.0, **more):
    return Nodes(name).set(color=lin(color), rough=rough, metal=metal, **more).mat


def glow(name, color, strength):
    n = Nodes(name)
    light = n.add("Emission")
    light.inputs[0].default_value, light.inputs[1].default_value = (*lin(color), 1.0), strength
    n.tree.links.new(light.outputs[0], n.out.inputs["Surface"])
    return n.mat


FINISH = {"matte": dict(rough=0.56, spec=0.36, sheen=0.05), "satin": dict(rough=0.36, spec=0.5), "silk": dict(rough=0.24, spec=0.62, coat=0.25, coat_rough=0.18)}


def filament(color, finish="matte", layer=0.2, line=0.42, up=(0.0, 0.0, 1.0), seed=0.0, see_through=False):
    """Printed plastic: the bead of every layer on the walls, the lines of the last layer on flat tops, and small changes of
    shine from one layer to the next. ``up`` is the way the bed looked, in the scene. The strength of the marks is a value node
    called ``marks``: each shot sets what a camera would see at its distance."""
    n = Nodes("Filament")
    at = n.add("Attribute", attribute_name="print_co").outputs["Vector"]
    split = n.add("SeparateXYZ")
    n.put(split.inputs[0], at)
    x, y, z = split.outputs
    normal = n.add("NewGeometry").outputs["Normal"]
    turn = n.add("VectorTransform", vector_type="NORMAL", convert_from="WORLD", convert_to="OBJECT")
    n.put(turn.inputs[0], normal)
    flat = n.smooth(n.math("ABSOLUTE", n.dot(turn.outputs[0], up)), 0.965, 0.993)
    turns = n.math("DIVIDE", z, layer)
    step = n.math("FLOOR", turns)
    inside = n.math("SUBTRACT", n.math("MULTIPLY", n.math("SUBTRACT", turns, step), 2.0), 1.0)
    bead = n.math("SQRT", n.math("MAXIMUM", n.math("SUBTRACT", 1.0, n.math("MULTIPLY", inside, inside)), 0.0))
    chance = n.add("TexWhiteNoise", noise_dimensions="1D")
    n.put(chance.inputs["W"], n.math("ADD", step, 13.7 + seed))
    chance = chance.outputs["Value"]
    walls = n.math("ADD", n.math("MULTIPLY", bead, 0.055), n.math("MULTIPLY", chance, 0.022))
    walls = n.math("ADD", walls, n.math("MULTIPLY", n.noise(at, 0.09, 1.0), 0.03))
    across = n.math("DIVIDE", n.math("MULTIPLY", n.math("ADD", x, y), 0.70711), line)
    middle = n.math("SUBTRACT", n.math("MULTIPLY", n.math("SUBTRACT", across, n.math("FLOOR", across)), 2.0), 1.0)
    top = n.math("MULTIPLY", n.math("SUBTRACT", 1.0, n.math("POWER", n.math("ABSOLUTE", middle), 3.0)), 0.028)
    height = n.math("ADD", n.math("MULTIPLY", walls, n.math("SUBTRACT", 1.0, flat)), n.math("MULTIPLY", top, flat))
    marks = n.add("Value")
    marks.name = marks.label = "marks"
    marks.outputs[0].default_value = 1.0
    look = FINISH.get(finish, FINISH["matte"])
    rough = n.math("ADD", look["rough"], n.math("MULTIPLY", n.math("SUBTRACT", chance, 0.5), 0.1), clamp=True)
    base = lin(color)
    shade = n.mix(n.math("MULTIPLY", chance, 0.35), (*base, 1.0), (*(min(1.0, v * 0.93) for v in base), 1.0))
    n.set(**{**look, "color": shade, "rough": rough, "normal": n.bump(height, 1.0, marks.outputs[0]), "sss": 0.06, "radius": (0.02, 0.014, 0.01), "sss_scale": 0.6, "ior": 1.46})
    if see_through:                                 # a thin wall with a lamp behind lets part of the light through
        thin, both = n.add("BsdfTranslucent"), n.add("MixShader")
        thin.inputs[0].default_value = (*(v ** 0.7 for v in base), 1.0)
        both.inputs[0].default_value = 0.42
        n.tree.links.new(n.bsdf.outputs[0], both.inputs[1])
        n.tree.links.new(thin.outputs[0], both.inputs[2])
        n.tree.links.new(both.outputs[0], n.out.inputs["Surface"])
    return n.mat


def wood(tone="oak"):
    """A table top from a photograph of real veneer (``textures``), with its size, its pores and its varnish."""
    import os
    # file, how many millimetres it covers, turned, tint and how deep the colour goes
    name, wide, turn, tint, depth = {"oak": ("oak.jpg", 720.0, 0.0, (0.88, 0.92, 0.95), 1.15), "walnut": ("walnut.jpg", 560.0, math.pi / 2, (0.86, 0.72, 0.60), 1.6)}[tone]
    n = Nodes("Wood")
    where = n.object_co()
    place = n.add("Mapping")
    n.put(place.inputs["Vector"], where)
    place.inputs["Scale"].default_value = (100.0 / wide,) * 3
    place.inputs["Rotation"].default_value = (0, 0, turn)
    place.inputs["Location"].default_value = (0.31, 0.12, 0)
    photo = n.add("TexImage", extension="MIRROR")
    photo.image = bpy.data.images.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures", name), check_existing=True)
    n.put(photo.inputs["Vector"], place.outputs[0])
    deep = n.add("Gamma")
    n.put(deep.inputs[0], photo.outputs["Color"])
    deep.inputs[1].default_value = depth
    color = n.mix(1.0, deep.outputs[0], (*tint, 1.0), "MULTIPLY")
    fine = n.add("Mapping")
    n.put(fine.inputs["Vector"], where)
    fine.inputs["Scale"].default_value = (0.7, 26.0, 1.0)
    grain = n.noise(fine.outputs[0], 3.2, 6.0, 0.7)
    n.set(color=color, rough=n.math("ADD", 0.36, n.math("MULTIPLY", grain, 0.24)), normal=n.bump(grain, 0.10, 0.5), spec=0.4)
    return n.mat


def stone(color="#8d8b86", dark="#5f5d59"):
    n = Nodes("Stone")
    where = n.object_co()
    speck, pores = n.noise(where, 24.0, 4.0, 0.7), n.noise(where, 7.0, 8.0, 0.75)
    value = n.math("ADD", n.math("MULTIPLY", n.noise(where, 0.8, 6.0, 0.62), 0.7), n.math("MULTIPLY", speck, 0.35))
    n.set(color=n.ramp(value, ((0.3, lin(dark)), (0.72, lin(color)))), rough=n.math("ADD", 0.52, n.math("MULTIPLY", speck, 0.25)), normal=n.bump(pores, 0.8, 0.35), spec=0.35)
    return n.mat


def plaster(color="#e7e2d8"):
    n = Nodes("Plaster")
    where = n.object_co()
    base = lin(color)
    n.set(color=n.mix(n.math("MULTIPLY", n.noise(where, 0.5, 5.0, 0.6), 0.5), (*base, 1.0), (*(v * 0.86 for v in base), 1.0)), rough=0.88,
          normal=n.bump(n.noise(where, 9.0, 5.0, 0.65), 1.1, 0.3), spec=0.2)
    return n.mat


def paper(color):
    n = Nodes("Paper")
    return n.set(color=lin(color), rough=0.82, normal=n.bump(n.noise(n.object_co(), 60.0, 4.0, 0.7), 0.05, 0.25), spec=0.22).mat


def cloth(color):
    n = Nodes("Cloth")
    where = n.object_co()
    split = n.add("SeparateXYZ")
    n.put(split.inputs[0], where)
    weave = n.math("MULTIPLY", n.math("SINE", n.math("MULTIPLY", split.outputs[0], 420.0)), n.math("SINE", n.math("MULTIPLY", split.outputs[1], 420.0)))
    base = lin(color)
    fuzz = n.noise(where, 30.0, 4.0, 0.7)
    n.set(color=n.mix(n.math("MULTIPLY", fuzz, 0.5), (*base, 1.0), (*(v * 0.7 for v in base), 1.0)), rough=0.95, normal=n.bump(n.math("ADD", weave, fuzz), 0.25, 0.5), sheen=0.3, spec=0.1)
    return n.mat


# ---------------------------------------------------------------- sets

def sweep(material, width=60.0, front=30.0, back=9.0, radius=5.0, height=30.0, angle=0.0):
    """A sheet of paper that goes up behind the piece in one curve: no horizon. Sizes in Blender units."""
    profile = [(-front, 0.0), (back - radius, 0.0)]
    profile += [(back - radius + radius * math.sin(math.pi / 48 * i), radius - radius * math.cos(math.pi / 48 * i)) for i in range(1, 25)]
    profile.append((back, height))
    verts = [(x / MM, y / MM, z / MM) for x in (-width / 2, width / 2) for y, z in profile]
    count = len(profile)
    obj = from_pydata("Sweep", verts, [(i, count + i, count + i + 1, i + 1) for i in range(count - 1)], 0, material)
    obj.data.polygons.foreach_set("use_smooth", array.array("b", [1]) * len(obj.data.polygons))
    obj.rotation_euler = (0, 0, angle)
    return obj


def table(material, size=(40.0, 26.0), at=(0.0, 0.0, 0.0), angle=0.0):
    x, y = (v / 2 / MM for v in size)
    obj = from_pydata("Table", [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], [(0, 1, 2, 3)], 0, material)
    obj.location, obj.rotation_euler = at, (0, 0, angle)
    return obj


def wall(material, distance, width=80.0, height=40.0, angle=0.0):
    x, z = width / 2 / MM, height / MM
    obj = from_pydata("Wall", [(-x, 0, -z / 4), (x, 0, -z / 4), (x, 0, z), (-x, 0, z)], [(0, 1, 2, 3)], 0, material)
    obj.location, obj.rotation_euler = (-math.sin(angle) * distance, math.cos(angle) * distance, 0), (0, 0, angle)
    return obj


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - Vector(obj.location)).to_track_quat("-Z", "Y").to_euler()
    return obj


def softbox(name, at, target, size, watts, color="#ffffff"):
    data = bpy.data.lights.new(name, "AREA")
    data.shape, data.size, data.size_y, data.energy, data.color = "RECTANGLE", size[0], size[1], watts, lin(color)
    lamp = link(bpy.data.objects.new(name, data))
    lamp.location = at
    lamp.visible_camera = False
    return aim(lamp, target)


def surroundings(name, strength, turn=0.0, tint=None):
    """The room around, only for reflections and fill: one of the free panoramas that come with Blender, or a plain tone."""
    import os
    world = bpy.data.worlds.new("Room")
    bpy.context.scene.world = world
    world.use_nodes = True
    tree = world.node_tree
    back = next(n for n in tree.nodes if n.type == "BACKGROUND")
    back.inputs[1].default_value = strength
    folder = bpy.utils.system_resource("DATAFILES", path="studiolights/world") or ""
    path = os.path.join(folder, (name or "-") + ".exr")
    if os.path.isfile(path):
        image, where, spin, grey = (tree.nodes.new("ShaderNode" + k) for k in ("TexEnvironment", "TexCoord", "Mapping", "HueSaturation"))
        image.image = bpy.data.images.load(path)
        spin.inputs["Rotation"].default_value = (0, 0, turn)
        grey.inputs["Saturation"].default_value = 0.35
        for a, b in ((where.outputs["Generated"], spin.inputs["Vector"]), (spin.outputs[0], image.inputs[0]), (image.outputs[0], grey.inputs["Color"]), (grey.outputs[0], back.inputs[0])):
            tree.links.new(a, b)
    else:
        back.inputs[0].default_value = (*(lin(tint) if tint else (0.8, 0.82, 0.85)), 1.0)
    return world


# ---------------------------------------------------------------- camera and render

def camera(eye, target, lens=85.0, opening=None, focus=None):
    """``opening`` is the width of the lens, in Blender units: what is out of focus blurs in proportion to it."""
    data = bpy.data.cameras.new("Camera")
    data.lens, data.sensor_width, data.clip_start, data.clip_end = lens, 36.0, 0.01, 400.0
    cam = link(bpy.data.objects.new("Camera", data))
    cam.location = eye
    aim(cam, target)
    if opening:
        ahead = (Vector(target) - Vector(eye)).normalized()
        data.dof.use_dof, data.dof.aperture_fstop, data.dof.aperture_blades = True, max(0.1, lens * 1e-3 / opening), 9
        data.dof.focus_distance = max(0.01, (Vector(focus if focus is not None else target) - Vector(eye)).dot(ahead))
    bpy.context.scene.camera = cam
    bpy.context.view_layer.update()
    return cam


def screen(cam, point, size):
    """Where a point of the scene (Blender units) falls on the picture, in pixels from the top left."""
    local = cam.matrix_world.inverted() @ Vector(point)
    if local.z >= -1e-6:
        return None
    scale = cam.data.lens / cam.data.sensor_width * max(size)
    return [round(size[0] / 2 + local.x / -local.z * scale, 1), round(size[1] / 2 - local.y / -local.z * scale, 1)]


def frame(points, direction, size, lens=85.0, room=(0.6, 0.72), lift=0.0):
    """Eye and target so that ``points`` fill ``room`` (width, height) of the picture, seen from ``direction``. ``lift`` moves
    the piece up in the picture, as a part of its height."""
    direction = Vector(direction).normalized()
    turn = (-direction).to_track_quat("-Z", "Y").to_matrix()
    right, up = turn @ Vector((1, 0, 0)), turn @ Vector((0, 1, 0))
    half_w, half_h = 18.0 / lens * size[0] / max(size) * room[0], 18.0 / lens * size[1] / max(size) * room[1]
    points = [Vector(p) for p in points]
    center, distance = sum(points, Vector()) / len(points), 10.0
    for _ in range(14):
        a, b = [], []
        for p in points:
            d = p - center
            depth = max(distance - d.dot(direction), 1e-3)
            a.append(d.dot(right) / depth)
            b.append(d.dot(up) / depth)
        center = center + right * ((min(a) + max(a)) / 2 * distance) + up * ((min(b) + max(b)) / 2 * distance)
        distance *= max((max(a) - min(a)) / 2 / half_w, (max(b) - min(b)) / 2 / half_h)
    target = center - up * (lift * distance * 36.0 / lens * size[1] / max(size))
    return target + direction * distance, target, distance


def engine(device="cpu", samples=64, size=(1600, 1200), bounces=8, threads=0):
    """Cycles, on the processor or on whatever graphics card the caller allows. ``threads`` 0 = all. Returns the device used."""
    import addon_utils
    addon_utils.enable("cycles")
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    used = "cpu"
    if device == "gpu":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = kind
                prefs.get_devices()
            except TypeError:
                continue
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                used = kind.lower()
                break
    cycles = scene.cycles
    cycles.device = "CPU" if used == "cpu" else "GPU"
    cycles.samples, cycles.use_adaptive_sampling, cycles.adaptive_threshold = samples, True, 0.015
    cycles.max_bounces, cycles.transparent_max_bounces, cycles.caustics_reflective, cycles.caustics_refractive = bounces, 8, False, False
    cycles.sample_clamp_indirect, cycles.blur_glossy = 6.0, 0.6
    r = scene.render
    r.threads_mode, r.threads = ("FIXED", threads) if threads else ("AUTO", r.threads)
    r.resolution_x, r.resolution_y, r.resolution_percentage, r.use_persistent_data = size[0], size[1], 100, True
    return used
