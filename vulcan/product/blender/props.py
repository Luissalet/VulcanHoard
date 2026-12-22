"""Everyday things that give a photo its size and its use: all modelled here, with their real measures in millimetres."""

import math
import random

import bpy
from mathutils import Euler, Matrix, Vector

import stage as s
from stage import MM

GOLDEN = math.pi * (3 - math.sqrt(5))


def group(name, at=(0, 0, 0), turn=(0, 0, 0), parent=None):
    """An empty to hold a thing made of several pieces."""
    empty = s.link(bpy.data.objects.new(name, None), parent)
    empty.location, empty.rotation_euler = [v * MM for v in at], [math.radians(v) for v in turn]
    return empty


def plate(name, outlines, thickness, bevel=0.0, material=None, parent=None, at=(0, 0, 0)):
    """A flat shape with holes: closed outlines in millimetres, given a thickness."""
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.fill_mode, curve.extrude, curve.bevel_depth, curve.bevel_resolution = "2D", "BOTH", max(0.0, thickness / 2 - bevel) * MM, bevel * MM, 3
    if bevel:
        curve.offset = -bevel * MM
    for points in outlines:
        line = curve.splines.new("POLY")
        line.points.add(len(points) - 1)
        for item, (x, y) in zip(line.points, points):
            item.co = (x * MM, y * MM, 0, 1)
        line.use_cyclic_u = True
    if material:
        curve.materials.append(material)
    obj = s.link(bpy.data.objects.new(name, curve), parent)
    obj.location = (at[0] * MM, at[1] * MM, (at[2] + thickness / 2) * MM)
    return obj


def rounded(w, h, r, steps=10):
    points = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        points += [(cx + r * math.cos(math.radians(a0 + 90 * i / steps)), cy + r * math.sin(math.radians(a0 + 90 * i / steps))) for i in range(steps + 1)]
    return points


def ring(r, steps=48):
    return [(r * math.cos(2 * math.pi * i / steps), r * math.sin(2 * math.pi * i / steps)) for i in range(steps)]


# ---------------------------------------------------------------- to compare sizes

def pencil(parent=None, color="#d9a21b", length=175.0, flats=6.9):
    """A sharpened hexagonal pencil along X, its tip on the origin."""
    steps, half = 72, flats / 2
    cone = lambda z: 0.35 + z * math.tan(math.radians(10.5))  # noqa: E731
    hexa = [half / max(math.cos(((2 * math.pi * i / steps + math.pi / 6) % (math.pi / 3)) - math.pi / 6), 0.5) for i in range(steps)]
    rows = [0.0, 1.2, 3.0, 4.4] + [4.4 + 0.45 * i for i in range(1, 46)] + [26.0, length - 12.0, length - 11.8, length - 0.7, length]
    verts, faces, slots = [], [], []
    for z in rows:
        shrink = 0.86 if z == length else 1.0
        verts += [(z, min(hexa[i], cone(z)) * shrink * math.cos(2 * math.pi * i / steps), min(hexa[i], cone(z)) * shrink * math.sin(2 * math.pi * i / steps)) for i in range(steps)]
    for row in range(len(rows) - 1):
        for i in range(steps):
            j = (i + 1) % steps
            faces.append((row * steps + i, (row + 1) * steps + i, (row + 1) * steps + j, row * steps + j))
            z = (rows[row] + rows[row + 1]) / 2
            slots.append(2 if z < 4.4 else 1 if cone(z) < (hexa[i] + hexa[j]) / 2 else 3 if z > length - 12 else 0)
    base = len(verts)
    verts.append((length, 0, 0))
    faces += [((len(rows) - 1) * steps + i, base, (len(rows) - 1) * steps + (i + 1) % steps) for i in range(steps)]
    slots += [3] * steps
    skins = [s.plain("Pencil paint", color, 0.28, coat=0.5, coat_rough=0.1), s.plain("Pencil wood", "#d9b489", 0.7), s.plain("Graphite", "#2c2c2e", 0.35, 0.3), s.plain("Pencil end", "#26282c", 0.3)]
    obj = s.from_pydata("Pencil", verts, faces, 0, skins, parent)
    for polygon, slot in zip(obj.data.polygons, slots):
        polygon.material_index = slot
    s.soften(obj.data, 25)
    return obj


def coin(parent=None):
    """A plain 23 mm token, 2.2 mm thick, with a milled edge."""
    n, r = 200, 11.6
    metal = s.plain("Brass", "#c79a55", 0.3, 1.0)
    obj = s.lathe("Token", [(0.01, 1.75), (9.3, 1.75), (9.7, 2.2), (11.2, 2.2), (r, 1.9), (r, 0.3), (11.2, 0.0), (0.01, 0.0)], metal, n, 30, parent)
    for i, v in enumerate(obj.data.vertices):
        row, k = divmod(i, n)
        if row in (4, 5) and k % 2:
            v.co.x *= 0.985
            v.co.y *= 0.985
    star = [((5.6 if i % 2 == 0 else 2.5) * math.cos(math.pi * i / 6 + 0.26), (5.6 if i % 2 == 0 else 2.5) * math.sin(math.pi * i / 6 + 0.26)) for i in range(12)]
    plate("Star", [star], 0.5, 0.12, metal, obj, (0, 0, 1.6))
    return obj


def battery(parent=None):
    """An AA cell standing up: 14.2 x 50.2 mm."""
    skins = [s.plain("Cell sleeve", "#1d1f23", 0.25, coat=0.4), s.plain("Cell band", "#b5713a", 0.25, 0.9), s.plain("Cell steel", "#c9cbcd", 0.22, 1.0)]
    profile = [(0.01, 0.0), (6.3, 0.0), (6.9, 0.35), (7.1, 0.8), (7.1, 36.0), (7.1, 47.6), (6.8, 48.3), (5.4, 48.6), (2.75, 48.6), (2.75, 49.9), (2.4, 50.2), (0.01, 50.2)]
    return s.lathe("AA cell", profile, skins, 96, 35, parent, bands=[2, 2, 0, 0, 1, 1, 0, 2, 2, 2, 2])


def mug(parent=None, color="#e9e5dc", drink=True):
    """A ceramic mug: 82 mm across, 94 mm tall."""
    glaze = s.plain("Glaze", color, 0.18, coat=0.6, coat_rough=0.06, spec=0.5)
    profile = [(0.01, 2.2), (26, 2.2), (28, 0.6), (31, 0.0), (34.5, 1.2), (38.4, 6), (40.4, 14), (41, 28), (41, 91), (40.4, 93.4), (39.1, 94), (37.8, 93.2), (37.4, 91), (37.4, 24), (35, 10), (28, 6), (0.01, 5.6)]
    obj = s.lathe("Mug", profile, glaze, 128, 45, parent)
    handle = s.tube("Mug handle", [(38.5, 0, 74), (50, 0, 77), (63, 0, 71), (68, 0, 55), (64, 0, 38), (53, 0, 27), (39, 0, 25)], 5.2, glaze, obj, resolution=20)
    handle.scale = (1.0, 1.25, 1.0)
    if drink:
        s.lathe("Coffee", [(0.01, 76), (37.3, 76), (37.4, 76.4)], s.plain("Coffee", "#2a1509", 0.06, spec=0.6), 96, 30, obj)
    return obj


def book(parent=None, size=(132.0, 200.0, 24.0), color="#7c3f33"):
    """A clothbound book lying down, spine to the left."""
    x, y, z = size
    cover, leaves, gilt = s.cloth(color), s.plain("Leaves", "#e8dfc9", 0.85), s.plain("Gilt", "#c4a35a", 0.35, 0.8)
    root = group("Book", parent=parent)
    s.box("Pages", (x - 7, y - 6, z - 5), 0.4, leaves, root, (-0.5, 0, 2.5))
    s.box("Back", (x, y, 2.5), 0.9, cover, root)
    s.box("Front", (x, y, 2.5), 0.9, cover, root, (0, 0, z - 2.5))
    spine = s.box("Spine", (5, y, z), 2.2, cover, root, (-x / 2 + 1.0, 0, 0), 5)
    for v in (-0.31, 0.31):
        s.box("Band", (0.5, 3.0, z - 7), 0.1, gilt, spine, (-2.45, v * y, 3.5))
    return root


SIZES = {"coin": (23, 23, 2.2), "battery": (14.2, 14.2, 50.2), "pencil": (175, 7.9, 7.9), "mug": (82, 109, 94), "book": (132, 200, 24)}


def comparison(name):
    """One thing to compare with, resting on the table: ``(object, (x, y, z))``."""
    if name == "pencil":
        holder = group("Pencil place")
        obj = pencil(holder)
        obj.location, obj.rotation_euler = (-87.5 * MM, 0, 3.45 * MM), (math.radians(30), 0, 0)
        return holder, SIZES[name]
    return {"coin": coin, "battery": battery, "mug": mug, "book": book}[name](), SIZES[name]


# ---------------------------------------------------------------- in use

def soil(radius, z, parent=None):
    rng, n, rows = random.Random(5), 72, 16
    verts = [(0, 0, z + 1.5)]
    for row in range(1, rows + 1):
        r = radius * row / rows
        verts += [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z + (1.6 if row < rows else 0) * rng.uniform(-1, 1) - 1.5 * (row / rows) ** 6) for i in range(n)]
    faces = [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)]
    faces += [(1 + (row - 1) * n + i, 1 + row * n + i, 1 + row * n + (i + 1) % n, 1 + (row - 1) * n + (i + 1) % n) for row in range(1, rows) for i in range(n)]
    nodes = s.Nodes("Soil")
    grain = nodes.noise(nodes.object_co(), 45.0, 6.0, 0.8)
    nodes.set(color=nodes.ramp(grain, ((0.35, s.lin("#1c120c")), (0.7, s.lin("#4b3524")))), rough=0.97, normal=nodes.bump(grain, 2.2, 1.0), spec=0.1)
    return s.from_pydata("Soil", verts, faces, 80, nodes.mat, parent)


def leaf_skin(low, high, stripes=False):
    n = s.Nodes("Leaf")
    where = n.object_co()
    if stripes:
        split = n.add("SeparateXYZ")
        n.put(split.inputs[0], where)
        wave = n.math("SINE", n.math("ADD", n.math("MULTIPLY", split.outputs[0], 38.0), n.math("MULTIPLY", n.noise(where, 9.0, 4.0, 0.7), 9.0)))
        value = n.math("ADD", n.math("MULTIPLY", wave, 0.3), 0.5)
    else:
        value = n.noise(where, 3.0, 3.0, 0.5)
    n.set(color=n.ramp(value, ((0.25, s.lin(low)), (0.8, s.lin(high)))), rough=0.42, sss=0.12, radius=(0.02, 0.04, 0.01), sss_scale=0.5, spec=0.45)
    return n.mat


def leaf(name, length, width, thick, curl, material, parent):
    """One fleshy leaf along +X, its root on the origin, bent upwards by ``curl`` degrees."""
    rows, around, verts, faces = 18, 12, [], []
    x = z = angle = 0.0
    for row in range(rows + 1):
        t = row / rows
        w = width * (0.35 + 0.65 * math.sin(math.pi * min(1.0, t * 0.78 + 0.02)) ** 0.9) * (1 - t ** 5) ** 0.7 / 2 + 0.02
        h = thick * (1 - 0.75 * t) / 2 + 0.02
        for k in range(around):
            a = 2 * math.pi * k / around
            up = math.sin(a) * h + 0.16 * math.cos(a) ** 2 * w
            verts.append((x - math.sin(angle) * up, math.cos(a) * w, z + math.cos(angle) * up))
        angle += math.radians(curl) / rows
        x, z = x + math.cos(angle) * length / rows, z + math.sin(angle) * length / rows
    for row in range(rows):
        faces += [(row * around + k, (row + 1) * around + k, (row + 1) * around + (k + 1) % around, row * around + (k + 1) % around) for k in range(around)]
    faces += [tuple(range(around - 1, -1, -1)), tuple(rows * around + k for k in range(around))]
    return s.from_pydata(name, verts, faces, 70, material, parent)


def rosette(radius, z, parent=None):
    """A small succulent."""
    skin, count = leaf_skin("#4d6f5c", "#8fb09a"), 34
    for i in range(count):
        t = i / (count - 1)
        size = radius * (1.18 - 0.78 * t)
        one = leaf(f"Leaf {i}", size, size * 0.46, size * 0.16, 28 + 24 * t, skin, parent)
        one.location = (0, 0, (z + 2 + radius * 0.34 * t) * MM)
        one.rotation_euler = Euler((0, -math.radians(6 + 66 * t ** 1.3), i * GOLDEN), "XYZ")


def blades(radius, z, height, parent=None, seed=3):
    """A snake plant: upright, slightly twisted leaves."""
    rng, skin, count = random.Random(seed), leaf_skin("#1f3a28", "#6d8f63", True), 11
    for i in range(count):
        t = i / count
        tall, wide = height * (1.0 - 0.42 * t) * rng.uniform(0.9, 1.05), radius * rng.uniform(0.42, 0.54)
        away, a = radius * 0.62 * math.sqrt(t), i * GOLDEN + rng.uniform(-0.3, 0.3)
        rows, verts, faces = 40, [], []
        twist, lean = math.radians(rng.uniform(30, 75)) * rng.choice((-1, 1)), math.radians(4 + 15 * t + rng.uniform(-3, 3))
        for row in range(rows + 1):
            u = row / rows
            w = wide * (0.55 + 0.45 * math.sin(math.pi * min(1, 0.15 + u * 0.75))) * (1 - u ** 7) ** 0.8 / 2 + 0.05
            c, d = math.cos(twist * u), math.sin(twist * u)
            for k, v in enumerate((-1, -0.5, 0, 0.5, 1, 0.5, 0, -0.5)):
                dip = 0.2 * w * (v * v) + (0.55 if k > 4 else -0.55) * (1 - v * v) - 0.2 * w
                verts.append((tall * u, v * w * c - dip * d, v * w * d + dip * c))
        for row in range(rows):
            faces += [(row * 8 + k, (row + 1) * 8 + k, (row + 1) * 8 + (k + 1) % 8, row * 8 + (k + 1) % 8) for k in range(8)]
        one = s.from_pydata(f"Blade {i}", verts, faces, 60, skin, parent)
        one.rotation_euler = (Matrix.Rotation(a, 3, "Z") @ Matrix.Rotation(lean, 3, "Y") @ Matrix.Rotation(-math.pi / 2, 3, "Y") @ Matrix.Rotation(rng.uniform(0, 6.28), 3, "X")).to_euler()
        one.location = (away * math.cos(a) * MM, away * math.sin(a) * MM, (z - 6) * MM)


def candle(z, radius=18.6, lit=True, parent=None, at=(0.0, 0.0)):
    """A tealight."""
    x, y = at
    wax = s.Nodes("Wax").set(color=s.lin("#f3ead6"), rough=0.4, sss=0.5, radius=(0.12, 0.07, 0.04), sss_scale=1.0).mat
    s.lathe("Tealight tin", [(0.01, 0), (radius, 0), (radius, 15), (radius + 0.4, 15.3), (radius - 0.4, 15.4), (radius - 0.5, 1)], s.plain("Tin", "#c8c9ca", 0.28, 1.0), 96, 30, parent, (x, y, z))
    s.lathe("Tealight wax", [(0.01, 12.4), (radius * 0.5, 12.6), (radius - 0.7, 13.2), (radius - 0.55, 11)], wax, 96, 60, parent, (x, y, z))
    s.tube("Wick", [(x, y, z + 12), (x, y, z + 16), (x + 0.6, y, z + 18.5)], 0.55, s.plain("Wick", "#1b1613", 0.9), parent)
    if lit:
        profile = [(0.05, 0), (1.7, 1.6), (2.7, 4.2), (2.75, 6.5), (2.1, 10), (1.1, 14.5), (0.35, 18.5), (0.02, 21)]
        s.lathe("Flame", profile, s.glow("Flame", "#ffb35c", 22.0), 32, 80, parent, (x + 0.5, y, z + 16.4)).visible_shadow = False
        lamp("Flame light", (x + 0.5, y, z + 27), 0.42, "#ffa04a", 4, parent)


def lamp(name, at, watts, color, radius, parent=None):
    data = bpy.data.lights.new(name, "POINT")
    data.energy, data.color, data.shadow_soft_size = watts, s.lin(color), radius * MM
    obj = s.link(bpy.data.objects.new(name, data), parent)
    obj.location = [v * MM for v in at]
    return obj


def phone(parent=None, size=(72.0, 150.0, 8.2)):
    """A plain telephone lying on its back along +Y, the middle of its bottom edge on the origin."""
    w, h, t = size
    root = group("Phone", parent=parent)
    plate("Phone body", [rounded(w, h, 9.5)], t, 1.5, s.plain("Phone metal", "#33363b", 0.3, 0.9), root, (0, h / 2, 0))
    n = s.Nodes("Phone screen")
    where, split = n.object_co(), n.add("SeparateXYZ")
    n.put(split.inputs[0], where)
    tone = n.ramp(n.math("ADD", n.math("MULTIPLY", split.outputs[1], 0.62), n.math("ADD", 0.45, n.math("MULTIPLY", n.noise(where, 1.6, 2.0, 0.4, 1.5), 0.25))),
                  ((0.1, s.lin("#16324a")), (0.55, s.lin("#3f7f8c")), (0.95, s.lin("#e6b58a"))))
    n.put(next(n.bsdf.inputs[k] for k in ("Emission Color", "Emission") if k in n.bsdf.inputs), tone).set(color=(0.0, 0.0, 0.0), rough=0.08, spec=0.6)
    if "Emission Strength" in n.bsdf.inputs:
        n.bsdf.inputs["Emission Strength"].default_value = 0.55
    plate("Phone screen", [rounded(w - 5, h - 5, 7.4)], 0.3, 0.0, n.mat, root, (0, h / 2, t - 0.12))
    clock = s.glow("Phone clock", "#ffffff", 0.9)
    move = lambda points, x, y: [(px + x, py + y) for px, py in points]  # noqa: E731
    for i, x in enumerate((-14.5, -7.5, 7.5, 14.5)):
        plate(f"Digit {i}", [move(rounded(5.2, 11, 2.2, 6), x, 0), move(rounded(3.0, 8.8, 1.2, 6), x, 0)], 0.1, 0, clock, root, (0, h * 0.76, t + 0.2))
    plate("Colon", [move(ring(0.65, 16), 0, -2), move(ring(0.65, 16), 0, 2)], 0.1, 0, clock, root, (0, h * 0.76, t + 0.2))
    return root


def headphones(parent=None, color="#24262b"):
    """Over-ear headphones hanging from the origin, the band along X."""
    root = group("Headphones", parent=parent)
    shell, pad, steel = s.plain("Shell", color, 0.42, coat=0.15), s.plain("Leather", "#2f2c2a", 0.6), s.plain("Slider", "#a9abae", 0.25, 1.0)
    arc = [(76 * math.sin(a), 0, 88 * math.cos(a) - 88) for a in [math.radians(-86 + 172 * i / 24) for i in range(25)]]
    s.tube("Band", arc, 3.0, shell, root, resolution=6).scale = (1, 3.6, 1)
    s.tube("Band pad", [(x * 0.955, y, z * 0.955 - 3.6) for x, y, z in arc[7:18]], 4.4, pad, root, resolution=6).scale = (1, 2.7, 1)
    for side in (-1, 1):
        s.tube("Slider", [(side * 75.8, 0, -80), (side * 77.5, 0, -100), (side * 75.5, 0, -122)], 1.9, steel, root).scale = (1, 2.2, 1)
        cup = group("Cup", (side * 66, 0, -128), (0, side * 84, 0), root)
        s.lathe("Cup shell", [(0.01, 17), (24, 17), (33, 15.5), (37, 11), (38, 5), (37.5, -3), (0.01, -3)], shell, 96, 40, cup).scale = (1.18, 1, 1)
        s.lathe("Cushion", [(17, -3), (19, -13), (25, -18), (32, -17), (37, -11), (37.6, -3)], pad, 96, 60, cup).scale = (1.18, 1, 1)
        s.lathe("Cup ring", [(26, 17.0), (26.5, 17.7), (28, 17.7), (28.5, 16.9)], steel, 96, 40, cup)
    return root


def key_ring(parent=None):
    """Two keys on a ring that hangs from the origin, in the YZ plane."""
    root = group("Keys", parent=parent)
    steel, brass = s.plain("Key steel", "#b9bbbd", 0.3, 1.0), s.plain("Key brass", "#b8924e", 0.32, 1.0)
    s.tube("Ring", [(0, 12 * math.sin(a), -12 + 12 * math.cos(a)) for a in [2 * math.pi * i / 16 for i in range(16)]], 0.9, steel, root, True)
    for i, (metal, lean, off) in enumerate(((steel, 9, -1.4), (brass, -13, 1.4))):
        blade = [(3.3, -11), (3.3, -26), (2.0, -29), (3.3, -32.5), (1.5, -35.5), (3.3, -38.5), (2.2, -41), (3.2, -44.5), (0.2, -48), (-3.2, -44), (-3.2, -11)]
        head = [(11 * math.cos(a), 11 * math.sin(a) * 0.95) for a in [math.radians(-108 - 324 * k / 30) for k in range(31)]]
        hinge = group(f"Key {i} hinge", (off, 0, -23.4), (lean, 0, 0), root)
        one = plate(f"Key {i}", [blade + head, [(x, y + 6.2) for x, y in ring(2.6, 24)]], 2.1, 0.3, metal, hinge)
        one.rotation_euler = (Matrix.Rotation(math.pi / 2, 3, "Z") @ Matrix.Rotation(math.pi / 2, 3, "X")).to_euler()
        one.location = (0, 0, -6.2 * MM)
    return root


def screw(parent=None, length=22.0, metal=None):
    """A hexagon-head bolt lying along Z."""
    metal = metal or s.plain("Zinc", "#b4b6b8", 0.32, 1.0)
    rows, z = [(0.01, 0), (2.3, 0), (2.9, 0.7)], 0.7
    while z < length - 2:
        rows += [(2.95, z + 0.12), (2.45, z + 0.5), (2.95, z + 0.88)]
        z += 1.0
    body = s.lathe("Bolt", rows + [(2.9, length), (0.01, length)], metal, 24, 30, parent)
    plate("Bolt head", [[(5.7 * math.cos(math.radians(60 * i)), 5.7 * math.sin(math.radians(60 * i))) for i in range(6)]], 4.0, 0.4, metal, body, (0, 0, length))
    return body


def screw_head(hole, parent=None):
    """A countersunk screw in a hole of something fixed to the wall: ``{x, y, z, r}``, looking to -Y."""
    r = hole["r"] * 1.85
    metal = s.plain("Screw", "#b9bbbd", 0.28, 1.0)
    root = group("Screw", (hole["x"], hole["y"] - r * 0.6, hole["z"]), (90, 0, 0), parent)
    s.lathe("Screw head", [(0.01, 0), (r * 0.94, 0), (r, -0.25), (hole["r"] * 0.8, -r * 0.62), (0.01, -r * 0.62)], metal, 64, 30, root)
    for turn in (20, 110):
        s.box("Slot", (r * 1.15, r * 0.24, 0.3), 0.05, s.plain("Slot", "#17181a", 0.6), root, (0, 0, -0.22)).rotation_euler = (0, 0, math.radians(turn))
    return root


def bulb(z, parent=None, power=5.0):
    """A warm lamp inside a shade."""
    s.lathe("Bulb", [(0.05, 0), (13, 2), (14, 14), (24, 30), (30, 46), (27, 62), (15, 73), (0.05, 77)], s.glow("Bulb", "#ffd3a0", 9.0), 64, 60, parent, (0, 0, z))
    lamp("Bulb light", (0, 0, z + 45), power, "#ffc58a", 30, parent)


def leaning(kind, place, turn, rng, parent=None):
    """A pencil, a marker or a brush standing in a pocket ``{x, y, floor, top, r}``: the foot in one corner, resting on the rim."""
    x, y, floor, top, r = (place[k] for k in ("x", "y", "floor", "top", "r"))
    thick = {"pencil": 4.0, "marker": 5.6, "brush": 3.6}[kind]
    reach = max(r - thick, 0.5)
    foot, rim = Vector((x - reach * math.cos(turn), y - reach * math.sin(turn), floor + thick * 0.4)), Vector((x + reach * math.cos(turn), y + reach * math.sin(turn), top + thick * 0.3))
    way = (rim - foot).normalized()
    root = group("Standing", foot, parent=parent)
    root.rotation_euler = (way.to_track_quat("X", "Z").to_matrix() @ Matrix.Rotation(rng.uniform(0, 6.28), 3, "X")).to_euler()
    color = rng.choice(("#d9a21b", "#2f6f73", "#b5452f", "#30343b", "#e4ddd0"))
    if kind == "pencil":
        obj = pencil(root, color, 175.0 * rng.uniform(0.86, 1.0))
        obj.rotation_euler, obj.location = (0, 0, math.pi), (obj.data.vertices[-1].co.x, 0, 0)
    elif kind == "marker":
        body = [(0.01, 0), (4.6, 0), (5.2, 0.8), (5.2, 88), (5.6, 88.4), (5.6, 134), (5.0, 137), (0.01, 137)]
        s.lathe("Marker", body, [s.plain("Marker body", "#e8e6e0", 0.35), s.plain("Marker cap", color, 0.35)], 64, 35, root, bands=[0, 0, 0, 1, 1, 1, 1]).rotation_euler = (0, math.pi / 2, 0)
    else:
        skins = [s.plain("Brush handle", color, 0.25, coat=0.5), s.plain("Ferrule", "#c0a468", 0.25, 1.0), s.plain("Bristle", "#4a3526", 0.8)]
        body = [(0.01, 0), (1.6, 2), (3.2, 55), (3.4, 90), (2.4, 138), (2.6, 139), (3.1, 166), (3.3, 167), (3.7, 178), (2.4, 192), (0.05, 200)]
        s.lathe("Brush", body, skins, 48, 60, root, bands=[0, 0, 0, 0, 1, 1, 2, 2, 2, 2]).rotation_euler = (0, math.pi / 2, 0)
    return root
