"""Runs INSIDE Blender (``blender -b --factory-startup --python shoot.py -- spec.json``): the photo session of one piece.

``photos.py`` writes the spec and reads the ``SHOT`` lines and the last ``SESSION`` line printed here. Never imported by Vulcan."""

import array
import json
import math
import os
import random
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import props  # noqa: E402
import stage as s  # noqa: E402
from stage import MM  # noqa: E402

LENS = 85.0

# Each look: what the piece stands on, what is behind, the room it reflects and how hard the light is.
STYLES = {
    "studio": dict(floor=("sweep", "#dcd7cd"), room=("studio", 0.6), key=11.5, fill=1.7, rim=4.0, side=-58, high=44, warm="#fffaf4"),
    "oak": dict(floor=("wood", "oak"), wall="#d9d3c7", room=("interior", 0.5), key=10.0, fill=1.3, rim=2.6, side=-64, high=36, warm="#fff7ec"),
    "walnut": dict(floor=("wood", "walnut"), wall="#6b7468", room=("interior", 0.5), key=12.5, fill=1.9, rim=5.0, side=-62, high=38, warm="#fff6ea"),
    "stone": dict(floor=("stone", "#a9a69f"), wall="#c9c5bc", room=("courtyard", 0.45), key=10.5, fill=1.4, rim=3.0, side=-58, high=42, warm="#fffaf4"),
    "night": dict(floor=("slate", "#3a3c3f"), wall="#33363a", room=("studio", 0.22), key=10.0, fill=0.8, rim=9.0, side=-72, high=40, warm="#fff2e2"),
}


def clear():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for kind in (bpy.data.lights, bpy.data.cameras, bpy.data.curves, bpy.data.worlds):
        for item in list(kind):
            kind.remove(item)
    for mesh in list(bpy.data.meshes):
        if not mesh.name.startswith("part-") and not mesh.users:
            bpy.data.meshes.remove(mesh)


class Session:
    def __init__(self, spec):
        self.spec, self.size = spec, tuple(spec["size"])
        self.style = dict(STYLES.get(spec.get("style"), STYLES["studio"]))
        if spec.get("backdrop"):
            self.style = {**STYLES["studio"], "floor": ("sweep", spec["backdrop"])}
        self.meshes, self.styles = {}, STYLES

    # ---- the piece
    def mesh(self, index):
        if index not in self.meshes:
            self.meshes[index] = s.raw_mesh(f"part-{index}", self.spec["parts"][index]["dir"], self.spec["parts"][index].get("smooth", 7.0))
        return self.meshes[index]

    def part(self, index, color, at=(0, 0, 0), turn=0.0, parent=None, see_through=False):
        part, mesh = self.spec["parts"][index], self.mesh(index).copy()
        mesh.name = f"copy-{index}"
        mesh.materials.clear()
        mesh.materials.append(s.filament(color, self.spec.get("finish", "matte"), self.spec.get("layer", 0.2), self.spec.get("line", 0.42), part.get("up", (0, 0, 1)), index * 7.0, see_through))
        obj = s.link(bpy.data.objects.new(part.get("name", f"Part {index}"), mesh), parent)
        obj.location, obj.rotation_euler = [v * MM for v in at], (0, 0, math.radians(turn))
        return obj

    def piece(self, colors=None, at=(0, 0, 0), turn=0.0, see_through=False):
        """The whole piece as it is shown, on one empty."""
        root = props.group("Piece", at, (0, 0, turn))
        colors = colors or self.spec["colors"]
        for item in self.spec["layout"]:
            self.part(item["part"], colors[item["part"] % len(colors)], item.get("at", (0, 0, 0)), item.get("turn", 0.0), root, see_through)
        for hole in self.spec.get("screws") or []:
            props.screw_head(hole, root)
        return root

    def points(self, at=(0, 0, 0), turn=0.0):
        """The outline of the piece in the scene, from the few points of its convex hull."""
        c, d = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        return [Vector(((x * c - y * d + at[0]) * MM, (x * d + y * c + at[1]) * MM, (z + at[2]) * MM)) for x, y, z in self.spec["hull"]]

    # ---- the set
    def floor(self, kind):
        name, tone = kind
        return {"wood": lambda: s.wood(tone), "stone": lambda: s.stone(tone, "#7d7a74"), "slate": lambda: s.stone(tone, "#232527"), "sweep": lambda: s.paper(tone)}[name]()

    def set(self, points, az, look=None, light=1.0, far=None):
        """Table, wall and lights around ``points``, turned with the camera so that every piece gets the same light."""
        look = look or self.style
        low, high = [min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]
        center = Vector([(a + b) / 2 for a, b in zip(low, high)])
        reach = max((Vector(p) - center).length for p in points)
        angle = math.radians(az)
        size = max(reach, 0.25)
        if self.spec.get("mount") == "wall":
            s.wall(s.plaster(look.get("wall") or "#dcd6cb"), 0.0)
            angle_light = 0.0
        else:
            angle_light = angle
            behind = far or max(4.5, 4.0 * size)
            if look["floor"][0] == "sweep":
                s.sweep(self.floor(look["floor"]), back=behind + 2.0, radius=min(5.0, behind), angle=angle)
            else:
                s.table(self.floor(look["floor"]), (60.0, behind * 2), angle=angle)
                s.wall(s.plaster(look["wall"]), behind, angle=angle)
        name, strength = look["room"]
        s.surroundings(name, strength * light, math.radians(look.get("room_turn", 150)) - angle_light)

        def place(side, up, distance):
            a, e = angle_light + math.radians(side), math.radians(up)
            return center + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * distance

        away = 4.0 * size + 1.2
        s.softbox("Key", place(look["side"] - 40, look["high"], away), center, (1.9 * size, 2.6 * size), look["key"] * away * away * light, look["warm"])
        s.softbox("Fill", place(58, 22, away), center, (3.0 * size, 3.0 * size), look["fill"] * away * away * light, "#eaf1ff")
        if self.spec.get("mount") != "wall":
            s.softbox("Rim", place(152, 46, away), center, (1.6 * size, 1.6 * size), look["rim"] * away * away * light, "#ffffff")
        return center, reach

    def camera(self, points, az, el, lens=LENS, room=(0.6, 0.72), lift=0.0, sharp=2.4, subject=None):
        a, e = math.radians(az), math.radians(el)
        way = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        eye, target, distance = s.frame(points, way, self.size, lens, room, lift)
        subject = subject or points
        depths = [(eye - p).dot(way) for p in subject]
        near, away = min(depths), max(depths)
        focus = near + (away - near) * 0.38
        half = max(away - focus, 0.05)
        opening = sharp / max(self.size) * 36.0 / lens * focus * (focus + half) / half
        cam = s.camera(eye, target, lens, min(opening, 0.35), eye - way * focus)
        self.marks(cam, focus)
        return cam

    def marks(self, cam, distance):
        """Layer lines as strong as this camera can see them: under a pixel they are only a softer shine."""
        pixels = cam.data.lens / 36.0 * max(self.size) * self.spec.get("layer", 0.2) * MM / max(distance, 1e-3)
        strength = max(0.16, min(1.0, (pixels - 0.5) / 1.8))
        for material in bpy.data.materials:
            node = material.node_tree.nodes.get("marks") if material.use_nodes else None
            if node is not None:
                node.outputs[0].default_value = strength

    # ---- the shots
    def view(self, shot):
        points = self.points()
        self.piece(shot.get("colors"))
        self.set(points, shot["az"])
        self.camera(points, shot["az"], shot["el"], room=shot.get("room", (0.58, 0.74)))

    def detail(self, shot):
        self.piece()
        self.set(self.points(), shot.get("az", 0))
        at, normal, wide = Vector(shot["at"]) * MM, Vector(shot["normal"]).normalized(), shot["width"] * MM
        a = math.radians(shot.get("az", 0))
        way = (normal * 0.62 + Vector((math.sin(a), -math.cos(a), 0.62)).normalized() * 0.55).normalized()
        if way.z < 0.12:
            way = Vector((way.x, way.y, 0.12)).normalized()
        distance = wide / 2 / (18.0 / 100.0)
        eye = at + way * distance
        opening = 9.0 / max(self.size) * 36.0 / 100.0 * distance * (distance + wide * 0.3) / (wide * 0.3)
        cam = s.camera(eye, at, 100.0, min(opening, 0.3), at)
        self.marks(cam, distance)

    def scale(self, shot):
        points, az = self.points(), shot["az"]
        self.piece()
        thing, size = props.comparison(shot["object"])
        a = math.radians(az)
        right, front = Vector((math.cos(a), math.sin(a), 0)), Vector((math.sin(a), -math.cos(a), 0))
        wide, deep = max(p.dot(right) for p in points), max(p.dot(front) for p in points)
        w, d, h = (v * MM for v in size)
        if shot["object"] == "pencil":
            at, turn = front * (deep + 0.18 + d) + right * 0.06, az + 7
        elif shot["object"] == "coin":
            at, turn = front * (deep * 0.72 + d * 0.75) + right * (wide * 0.62 + w * 0.55), az + 20
        else:
            at, turn = right * (wide + w / 2 + 0.16 + 0.12 * wide) - front * deep * 0.1, az + (-28 if shot["object"] == "mug" else 14)
        thing.location, thing.rotation_euler = at, (0, 0, math.radians(turn))
        r = Matrix.Rotation(math.radians(turn), 3, "Z")
        everything = points + [at + r @ Vector((i * w / 2, j * d / 2, k * h)) for i in (-1, 1) for j in (-1, 1) for k in (0, 1)]
        self.set(everything, az)
        self.camera(everything, az, shot["el"], room=(0.74, 0.74), subject=points)

    def colors(self, shot):
        """The same piece in several filaments, in one or two staggered rows."""
        az, tones = shot["az"], shot["tones"]
        a = math.radians(az)
        right, back = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
        points = self.points()
        wide, deep = max(p.dot(right) for p in points) - min(p.dot(right) for p in points), max(p.dot(back) for p in points) - min(p.dot(back) for p in points)
        front = len(tones) if len(tones) <= 3 else math.ceil(len(tones) / 2)
        everything = []
        for i, tone in enumerate(tones):
            row, k = (0, i) if i < front else (1, i - front)
            count = front if row == 0 else len(tones) - front
            at = (right * (k - (count - 1) / 2) * wide * 1.16 + back * row * deep * 1.2) / MM
            self.piece(tone if isinstance(tone, list) else [tone], at)
            everything += self.points(at)
        self.set(everything, az)
        self.camera(everything, az, shot["el"], room=(0.86, 0.78))

    def measures(self, shot):
        """A long lens on plain paper; the lines are drawn later over the points this gives back."""
        points = self.points()
        was, self.style = self.style, {**STYLES["studio"], "floor": ("sweep", "#eceae4"), "fill": 3.4, "key": 9.0, "wall": "#eceae4"}
        self.piece()
        self.set(points, shot["az"])
        self.style = was
        cam = self.camera(points, shot["az"], shot["el"], lens=180.0, room=(0.56, 0.6), sharp=1.2)
        (x0, y0, z0), (x1, y1, z1) = self.spec["bounds"]
        return {f"{i}{j}{k}": s.screen(cam, Vector((x, y, z)) * MM, self.size) for i, x in enumerate((x0, x1)) for j, y in enumerate((y0, y1)) for k, z in enumerate((z0, z1))}

    def parts(self, shot):
        """Everything that comes in the package, laid out on the table as it is printed."""
        points = []
        for item in shot["places"]:
            self.part(item["part"], self.spec["colors"][item["part"] % len(self.spec["colors"])], item["at"], item.get("turn", 0))
            x, y, z = item["size"]
            points += [(Vector(item["at"]) + Vector((i * x / 2, j * y / 2, k * z))) * MM for i in (-1, 1) for j in (-1, 1) for k in (0, 1)]
        self.set(points, shot.get("az", 0))
        self.camera(points, shot.get("az", 0), shot.get("el", 52), room=(0.82, 0.8))

    def bed(self, shot):
        """The piece on the plate of the printer, with the supports of the slicer when it needs them."""
        points = []
        for item in shot["places"]:
            self.part(item["part"], self.spec["colors"][item["part"] % len(self.spec["colors"])], item["at"], item.get("turn", 0))
            x, y, z = item["size"]
            points += [(Vector(item["at"]) + Vector((i * x / 2, j * y / 2, k * z))) * MM for i in (-1, 1) for j in (-1, 1) for k in (0, 1)]
        if shot.get("supports"):
            mesh = s.raw_mesh("supports", shot["supports"], 0)
            mesh.materials.append(s.plain("Support", "#e07b2f", 0.6, sss=0.05))
            s.link(bpy.data.objects.new("Supports", mesh))
        w, d = shot["bed"]
        plate = s.Nodes("Plate")
        where = plate.object_co()
        grain = plate.noise(where, 90.0, 3.0, 0.8)
        plate.set(color=plate.ramp(grain, ((0.3, s.lin("#7a6230")), (0.75, s.lin("#a98a48")))), rough=0.5, metal=0.35, normal=plate.bump(grain, 0.12, 0.8))
        s.box("Plate", (w, d, 1.2), 0.5, plate.mat, None, (0, 0, -1.2))
        s.box("Base", (w + 26, d + 26, 14), 3, s.plain("Printer", "#26282b", 0.45, 0.4), None, (0, 0, -16))
        look = {**STYLES["night"], "wall": "#2a2c2f", "key": 8.0, "fill": 1.6, "rim": 3.0, "side": -50, "floor": ("slate", "#2c2e31"), "room": ("studio", 0.35)}
        self.set(points, shot["az"], look)
        for obj in bpy.data.objects:
            if obj.name.startswith("Table"):
                obj.location.z = -0.4
        self.camera(points, shot["az"], shot["el"], room=(0.66, 0.68))

    def use(self, shot):
        import scenes
        scenes.build(self, shot)

    def spin(self, shot):
        points = self.points()
        r = max(math.hypot(p.x, p.y) for p in points)
        top = max(p.z for p in points)
        drum = [Vector((r * math.cos(k * math.pi / 8), r * math.sin(k * math.pi / 8), z)) for k in range(16) for z in (0.0, top)]
        root = self.piece()
        self.set(drum, shot["az"])
        self.camera(drum, shot["az"], shot["el"], room=(0.74, 0.76), subject=drum)
        return root


# ---------------------------------------------------------------- render

def denoiser(spec):
    """``built-in`` when this Blender has it, the path of an external one, or nothing."""
    import _cycles
    return "built-in" if getattr(_cycles, "with_openimagedenoise", bpy.app.version >= (4, 2, 0)) else spec.get("denoiser") or ""


def _pfm(path, floats, size, header=True):
    rgb = array.array("f", bytes(size[0] * size[1] * 12))
    for i in range(3):
        rgb[i::3] = floats[i::4]
    with open(path, "wb") as out:
        if header:
            out.write(b"PF\n%d %d\n-1.0\n" % size)
        rgb.tofile(out)


def light_of(path, size):
    """The light of a picture as floats, four to a pixel, from the bottom row up."""
    image = bpy.data.images.load(path)
    floats = array.array("f", bytes(size[0] * size[1] * 16))
    image.pixels.foreach_get(floats)
    bpy.data.images.remove(image)
    return floats


def clean(work, out, size, tool):
    """The picture through an external Open Image Denoise, guided by colour and shape."""
    args = [tool, "--hdr"]
    for name, flag in (("noisy", None), ("albedo", "--alb"), ("normal", "--nrm")):
        _pfm(os.path.join(work, name + ".pfm"), light_of(os.path.join(work, name + "0001.exr"), size), size)
        args += ([flag] if flag else []) + [os.path.join(work, name + ".pfm")]
    done = os.path.join(work, "clean.pfm")
    env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    for wait in (0, 3, 10, 30):                                  # a card full for a moment is not a failure
        time.sleep(wait)
        run = subprocess.run(args + ["-o", done], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if not run.returncode:
            break
    if run.returncode or not os.path.isfile(done):
        raise RuntimeError("The denoiser failed: " + run.stdout.decode("utf-8", "replace")[-300:])
    with open(done, "rb") as stream:
        for _ in range(3):
            stream.readline()
        with open(out, "wb") as target:
            target.write(stream.read())


def passes(work):
    """Send the noisy picture, its colour and its shape to files."""
    scene = bpy.context.scene
    bpy.context.view_layer.cycles.denoising_store_passes = True
    bpy.context.view_layer.update_render_passes()
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    layers, files = tree.nodes.new("CompositorNodeRLayers"), tree.nodes.new("CompositorNodeOutputFile")
    files.base_path = work
    files.format.file_format, files.format.color_depth, files.format.color_mode = "OPEN_EXR", "32", "RGBA"
    files.file_slots.clear()
    for name, socket in (("noisy", "Image"), ("albedo", "Denoising Albedo"), ("normal", "Denoising Normal")):
        files.file_slots.new(name)
        tree.links.new(layers.outputs[socket], files.inputs[name])


def render(**how):
    """One render; when the graphics card has no room for it, the same on the processor."""
    try:
        bpy.ops.render.render(**how)
    except RuntimeError:
        if bpy.context.scene.cycles.device == "CPU":
            raise
        bpy.context.scene.cycles.device = "CPU"
        print("The graphics card could not: on the processor", flush=True)
        bpy.ops.render.render(**how)


def shoot(out, spec, size):
    """Render into ``out``: the light of the scene as it is, three floats to a pixel; ``develop`` in photos.py makes the picture."""
    scene, tool, work = bpy.context.scene, denoiser(spec), spec["work"]
    scene.frame_set(1)
    scene.cycles.use_denoising = tool == "built-in"
    if tool == "built-in":
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    if tool in ("", "built-in"):
        raw = os.path.join(work, "raw.exr")
        scene.render.filepath = raw
        settings = scene.render.image_settings
        settings.file_format, settings.color_depth, settings.color_mode = "OPEN_EXR", "32", "RGB"
        render(write_still=True)
        _pfm(out, light_of(raw, size), size, header=False)
        return
    passes(work)
    render(write_still=False)
    clean(work, out, size, tool)


def main():
    with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as stream:
        spec = json.load(stream)
    began = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    session, used = Session(spec), "cpu"
    for shot in spec["shots"]:
        start = time.time()
        random.seed(11)
        clear()
        session.size = size = tuple(shot.get("size") or spec["size"])
        session.exposure = 0.0
        used = s.engine(spec.get("device", "cpu"), shot.get("samples") or spec.get("samples", 64), size, threads=spec.get("threads") or 0)
        try:
            if shot["kind"] == "spin":
                root = session.spin(shot)
                turn = root.rotation_euler.z
                for frame in range(shot["frames"]):
                    root.rotation_euler.z = turn + 2 * math.pi * frame / shot["frames"]
                    shoot(os.path.join(shot["out"], f"{frame:04d}.f32"), spec, size)
                    print("FRAME " + json.dumps({"id": shot["id"], "frame": frame + 1, "of": shot["frames"]}), flush=True)
                extra = None
            else:
                extra = getattr(session, shot["kind"])(shot)
                shoot(shot["out"], spec, size)
            print("SHOT " + json.dumps({"id": shot["id"], "ok": True, "seconds": round(time.time() - start, 1), "points": extra, "exposure": session.exposure}), flush=True)
        except Exception as error:  # one bad shot does not spoil the session
            import traceback
            traceback.print_exc()
            print("SHOT " + json.dumps({"id": shot["id"], "ok": False, "error": f"{type(error).__name__}: {error}"[:400]}), flush=True)
    print("SESSION " + json.dumps({"ok": True, "device": used, "denoiser": denoiser(spec), "blender": bpy.app.version_string, "seconds": round(time.time() - began, 1)}), flush=True)


main()
