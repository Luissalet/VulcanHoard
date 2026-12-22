"""A mesh made elsewhere (generated from a picture, sculpted, scanned) turned into a piece to print: at its height, closed, on
a base and in the few colours it will be printed with. And a picture of any mesh in its own colours.

The colours come from where each file keeps them: the texture, the vertices or the material of a GLB or an OBJ, the painted
triangles of a 3MF. They are reduced to as many filaments as asked and written as painted triangles, the way the slicer keeps them."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

from .hoard_link import atomic

log = logging.getLogger("vulcan.figure")

MAX_FACES = 260_000                                                    # what a slicer paints without dragging
PLAIN = (200, 196, 188)
VIEWS = ("portrait", "hero", "front", "side", "left", "back", "iso", "top")
PAPER = "#dcd9d1"
_HEX = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass
class Skin:
    """Points in mm with Z up, triangles, and a colour for each triangle (None when the file says nothing of colour)."""
    points: np.ndarray
    faces: np.ndarray
    colours: np.ndarray | None = None

    @property
    def size(self) -> np.ndarray:
        return self.points.max(axis=0) - self.points.min(axis=0)


# ---------------------------------------------------------------- reading
def _texture(material) -> tuple[Any, np.ndarray]:
    """The picture of a material and what multiplies it, 0 to 1."""
    factor = getattr(material, "baseColorFactor", None)
    if factor is None:
        factor = getattr(material, "diffuse", None)
    factor = np.ones(3) if factor is None else np.asarray(factor, dtype=float)[:3]
    if factor.max() > 1.0:
        factor = factor / 255.0
    return getattr(material, "baseColorTexture", None) or getattr(material, "image", None), factor


def _face_colours(mesh) -> np.ndarray | None:
    visual, count = getattr(mesh, "visual", None), len(mesh.faces)
    kind = getattr(visual, "kind", None)
    if kind == "texture":
        picture, factor = _texture(getattr(visual, "material", None))
        uv = getattr(visual, "uv", None)
        if picture is not None and uv is not None and len(uv) == len(mesh.vertices):
            pixels = np.asarray(picture.convert("RGB"), dtype=float)
            corners = np.asarray(uv, dtype=float)[mesh.faces]
            total = np.zeros((count, 3))
            for weights in ((1 / 3, 1 / 3, 1 / 3), (0.6, 0.2, 0.2), (0.2, 0.6, 0.2), (0.2, 0.2, 0.6)):      # one spot may fall on a seam
                at = np.einsum("nij,i->nj", corners, np.array(weights)) % 1.0
                x = np.minimum((at[:, 0] * pixels.shape[1]).astype(int), pixels.shape[1] - 1)
                y = np.minimum(((1.0 - at[:, 1]) * pixels.shape[0]).astype(int), pixels.shape[0] - 1)
                total += pixels[y, x]
            return np.clip(total / 4 * factor, 0, 255).astype(np.uint8)
        own = getattr(visual, "material", None)
        if getattr(own, "baseColorFactor", None) is None and type(own).__name__ == "PBRMaterial":
            return None
        return np.tile(np.clip(factor * 255, 0, 255).astype(np.uint8), (count, 1))
    if kind in ("vertex", "face"):
        return np.asarray(visual.face_colors)[:, :3].astype(np.uint8)
    return None


def read(path: Path) -> Skin:
    """A mesh file with the colour of every triangle. A GLB comes in metres with Y up, like the rest of the library."""
    import trimesh

    from .geometry import Y_UP_TO_Z_UP, _load, format_for

    path = Path(path)
    kind = format_for(path)
    if kind is None:
        raise ValueError(f"Unsupported format '{path.suffix}': use GLB, 3MF, OBJ or STL.")
    if kind == "3mf":
        from .printing import colours as printed

        found = printed.faces(path)
        if found is not None:
            points, faces, paints, bodies = found
            rows = {row["slot"]: row["colour"] for row in printed.read(path) if row.get("colour")}
            slots = [_slot(code) if code else int(body) for code, body in zip(paints, bodies)]
            tints = np.array([_rgb(rows.get(slot)) for slot in slots], dtype=np.uint8) if rows else None
            return Skin(np.asarray(points, dtype=float), np.asarray(faces, dtype=np.int64), tints)
    if kind in ("glb", "gltf", "obj"):
        scene = trimesh.load(str(path), file_type=kind, force="scene", process=False)
        meshes = [m for m in (scene.dump() if hasattr(scene, "dump") else [scene]) if hasattr(m, "faces") and len(m.faces)]
        if not meshes:
            raise ValueError("There are no triangles in the file.")
        points, faces, tints, offset = [], [], [], 0
        for mesh in meshes:
            tint = _face_colours(mesh)
            points.append(np.asarray(mesh.vertices, dtype=float))
            faces.append(np.asarray(mesh.faces, dtype=np.int64) + offset)
            tints.append(tint)
            offset += len(mesh.vertices)
        points, faces = np.vstack(points), np.vstack(faces)
        known = [t for t in tints if t is not None]
        colours = np.vstack([t if t is not None else np.tile(np.array(PLAIN, dtype=np.uint8), (len(m.faces), 1)) for t, m in zip(tints, meshes)]) if known else None
        if kind != "obj":
            points = points * 1000.0 @ np.asarray(Y_UP_TO_Z_UP)[:3, :3].T
        return Skin(points, faces, colours)
    mesh = _load(path)
    return Skin(np.asarray(mesh.vertices, dtype=float), np.asarray(mesh.faces, dtype=np.int64))


def _slot(code: str) -> int:
    """The filament a triangle is painted with, the one that covers most of it."""
    from .printing.colours import painted

    shares = painted(code)
    return max(shares, key=shares.get) or 1 if shares else 1


def _rgb(value: str | None) -> tuple[int, int, int]:
    match = _HEX.search(str(value or ""))
    return tuple(int(match[0][i:i + 2], 16) for i in (1, 3, 5)) if match else PLAIN


def _hex(rgb) -> str:
    return "#" + "".join(f"{int(v):02x}" for v in rgb)


# ---------------------------------------------------------------- colours
def lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB 0-255 to CIE Lab, where a distance is what the eye sees."""
    c = np.asarray(rgb, dtype=float) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def palette(colours: np.ndarray, areas: np.ndarray, count: int) -> tuple[np.ndarray, np.ndarray]:
    """The few colours that say most of a figure: ``(rgb per colour, which one each triangle takes)``. The shade of a colour is
    not another colour, so light counts for half, and a small patch of a strong colour stays (the mouth, a buckle)."""
    space = lab(colours) * np.array([0.5, 1.0, 1.0])
    keys, index = np.unique((space / 3.0).round().astype(int), axis=0, return_inverse=True)
    index = index.reshape(-1)
    weight = np.bincount(index, weights=areas, minlength=len(keys))
    spots = np.stack([np.bincount(index, weights=areas * space[:, i], minlength=len(keys)) for i in range(3)], axis=1) / np.maximum(weight, 1e-12)[:, None]
    total = weight.sum() or 1.0
    centres = [spots[int(weight.argmax())]]
    while len(centres) < count:
        far = np.min(np.linalg.norm(spots[:, None] - np.array(centres)[None], axis=2), axis=1)
        gain = far ** 2 * np.sqrt(weight / total)
        best = int(gain.argmax())
        if far[best] < 12.0 or weight[best] / total < 0.0004:
            break
        centres.append(spots[best])
    centres = np.array(centres)
    for _ in range(12):
        near = np.linalg.norm(spots[:, None] - centres[None], axis=2).argmin(axis=1)
        moved = np.array([np.average(spots[near == k], axis=0, weights=weight[near == k] + 1e-9) if (near == k).any() else centres[k] for k in range(len(centres))])
        if np.allclose(moved, centres, atol=0.05):
            break
        centres = moved
    label = near[index]
    chosen = []
    for k in range(len(centres)):
        mine = label == k
        chosen.append(_middle(colours[mine], areas[mine]) if mine.any() else np.array(PLAIN))
    return np.array(chosen, dtype=np.uint8), label


def _middle(colours: np.ndarray, areas: np.ndarray) -> np.ndarray:
    """The colour of a patch as it is lit: over its middle, because a generated texture brings its own shadows."""
    light = lab(colours)[:, 0]
    order = np.argsort(light)
    reach = np.cumsum(areas[order]) / max(float(areas.sum()), 1e-12)
    keep = order[(reach >= 0.45) & (reach <= 0.95)]
    keep = keep if len(keep) else order
    return np.average(colours[keep].astype(float), axis=0, weights=areas[keep] + 1e-12)


def tidy(faces: np.ndarray, label: np.ndarray, areas: np.ndarray, rounds: int = 4, least: float = 1.2) -> np.ndarray:
    """Clean edges between colours and no crumbs: each triangle follows its neighbours, and a patch under ``least`` mm² takes
    the colour around it."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from trimesh.graph import face_adjacency

    pairs = face_adjacency(faces)
    if not len(pairs):
        return label
    count, tones = len(faces), int(label.max()) + 1
    a, b = np.concatenate([pairs[:, 0], pairs[:, 1]]), np.concatenate([pairs[:, 1], pairs[:, 0]])
    label = label.copy()
    for _ in range(rounds):
        votes = np.zeros((count, tones))
        np.add.at(votes, (a, label[b]), 1.0)
        votes[np.arange(count), label] += 1.1
        label = votes.argmax(axis=1)
    for _ in range(3):
        same = label[pairs[:, 0]] == label[pairs[:, 1]]
        graph = coo_matrix((np.ones(int(same.sum())), (pairs[same, 0], pairs[same, 1])), shape=(count, count))
        _, patch = connected_components(graph, directed=False)
        small = np.bincount(patch, weights=areas)[patch] < least
        edge = small[a] & ~small[b]
        if not edge.any():
            break
        votes = np.zeros((int(patch.max()) + 1, tones))
        np.add.at(votes, (patch[a[edge]], label[b[edge]]), 1.0)
        known = votes.sum(axis=1) > 0
        change = small & known[patch]
        label[change] = votes.argmax(axis=1)[patch[change]]
    return label


_NAMES = (("#f2f0ea", "Blanco", "White"), ("#1f2024", "Negro", "Black"), ("#8b8f92", "Gris", "Grey"), ("#55585c", "Gris oscuro", "Dark grey"), ("#b3262b", "Rojo", "Red"),
          ("#7a1f28", "Granate", "Maroon"), ("#d98a94", "Rosa", "Pink"), ("#e3b595", "Piel", "Skin"), ("#a9714b", "Piel morena", "Brown skin"), ("#d9762b", "Naranja", "Orange"),
          ("#dcb13c", "Amarillo", "Yellow"), ("#cdb98f", "Arena", "Sand"), ("#6a4229", "Marrón", "Brown"), ("#3a2419", "Marrón oscuro", "Dark brown"), ("#5d8a4a", "Verde", "Green"),
          ("#2f5143", "Verde oscuro", "Dark green"), ("#8c9a7b", "Verde grisáceo", "Sage"), ("#2f5fa8", "Azul", "Blue"), ("#26344f", "Azul oscuro", "Dark blue"),
          ("#8fb2c4", "Azul claro", "Light blue"), ("#3f9aa0", "Turquesa", "Teal"), ("#6d4a8e", "Morado", "Purple"))


def name_of(rgb) -> dict[str, str]:
    spots = lab(np.array([_rgb(n[0]) for n in _NAMES]))
    best = _NAMES[int(np.linalg.norm(spots - lab(np.asarray(rgb, dtype=float)[None])[0], axis=1).argmin())]
    return {"es": best[1], "en": best[2]}


# ---------------------------------------------------------------- the shape
def areas_of(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    tri = points[faces]
    return np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2


def _whole(skin: Skin) -> tuple[Skin, int]:
    """Without the crumbs that float around a generated figure."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    _, weld = np.unique((skin.points / max(float(skin.size.max()), 1e-9) * 1e5).round().astype(np.int64), axis=0, return_inverse=True)
    weld = weld.reshape(-1)
    faces = weld[skin.faces]
    links = np.vstack([faces[:, :2], faces[:, 1:]])
    total, group = connected_components(coo_matrix((np.ones(len(links)), (links[:, 0], links[:, 1])), shape=(int(weld.max()) + 1,) * 2), directed=False)
    mine = group[faces[:, 0]]
    area = np.bincount(mine, weights=areas_of(skin.points, skin.faces), minlength=total)
    keep = area > area.max() * 0.004
    chosen = keep[mine]
    if chosen.all():
        return skin, 0
    used, index = np.unique(skin.faces[chosen], return_inverse=True)
    return Skin(skin.points[used], index.reshape(-1, 3), skin.colours[chosen] if skin.colours is not None else None), int((area > 0).sum() - keep.sum())


def _joined(solid):
    """One skin where the parts of a figure cross each other. What was hollow inside is filled: a slicer puts its own infill."""
    from . import solids

    parts = solid.decompose()
    if not 1 < len(parts) <= 400:
        return solid
    m3 = solids._kernel()
    return m3.Manifold.batch_boolean([p for p in parts if p.volume() > 0], m3.OpType.Add)


def _solid(points: np.ndarray, faces: np.ndarray):
    """The figure as one solid: as it is, by closing its holes, or part by part."""
    import trimesh

    from . import solids

    try:
        return _joined(solids.part(points, faces))
    except solids.SolidError:
        pass
    parts = trimesh.Trimesh(points, faces, process=True).split(only_watertight=False)
    done = []
    for one in sorted(parts, key=lambda m: -m.area)[:60]:
        try:
            done.append(solids.part(one.vertices, one.faces))
        except solids.SolidError:
            if one.area > 0.05 * sum(p.area for p in parts):
                return None
    if not done:
        return None
    m3 = solids._kernel()
    return m3.Manifold.batch_boolean(done, m3.OpType.Add) if len(done) > 1 else done[0]


def _stand(points: np.ndarray, height: float) -> dict[str, float]:
    """The round base a figure needs: it takes in the feet and what weighs over them."""
    low = points[points[:, 2] < height * 0.12]
    low = low if len(low) > 8 else points
    middle = (low[:, :2].min(axis=0) + low[:, :2].max(axis=0)) / 2
    weight = (points[:, :2].min(axis=0) + points[:, :2].max(axis=0)) / 2
    centre = middle * 0.75 + weight * 0.25
    reach = float(np.percentile(np.linalg.norm(low[:, :2] - centre, axis=1), 99))
    wide = float(np.max(np.linalg.norm(points[:, :2] - centre, axis=1)))
    radius = max(reach + height * 0.035, wide * 0.55, height * 0.16)
    return {"x": float(centre[0]), "y": float(centre[1]), "radius": radius, "thick": float(np.clip(height * 0.04, 2.4, 6.0))}


def words(said: str) -> dict[str, Any]:
    """What a person says of a print, in plain words: «de 12 cm», «sin peana», «en tres colores»."""
    from .hoard_link.fam_materials import _fold

    text, out = _fold(said or ""), {}
    if found := re.search(r"(\d+(?:[.,]\d+)?)\s*(mm|milimetros|cm|centimetros|millimet\w+|centimet\w+)\b", text):
        value = float(found[1].replace(",", "."))
        out["height_mm"] = value * (10 if found[2].startswith("c") else 1)
    if re.search(r"\b(sin|without|no) (peana|base|stand)\b", text):
        out["base"] = "none"
    elif re.search(r"\b(con|with) (?:una |a )?(peana|base|stand)\b", text):
        out["base"] = "round"
    numbers = {"un": 1, "uno": 1, "one": 1, "dos": 2, "two": 2, "tres": 3, "three": 3, "cuatro": 4, "four": 4, "cinco": 5, "five": 5, "seis": 6, "six": 6, "ocho": 8, "eight": 8}
    if found := re.search(r"\b(\d+|" + "|".join(numbers) + r") (?:solo |single )?colo(?:r|res|ur|rs|urs)\b", text):
        out["colours"] = numbers.get(found[1]) or int(found[1])
    return out


def build(skin: Skin, height_mm: float = 80.0, colours: int = 4, base: str = "auto") -> dict[str, Any]:
    """The piece: points in mm on the bed, triangles, the colour of each, the palette and what was done to it."""
    from scipy.spatial import cKDTree

    from . import solids

    done, warnings = [], []
    skin, crumbs = _whole(skin)
    if crumbs:
        done.append({"es": f"{crumbs} {'trozo suelto quitado' if crumbs == 1 else 'trozos sueltos quitados'}", "en": f"{crumbs} loose {'crumb' if crumbs == 1 else 'crumbs'} removed"})
    tall = float(skin.size[2])
    if tall <= 0:
        raise ValueError("The mesh is flat: it has no height.")
    points = (skin.points - [*((skin.points.min(axis=0) + skin.points.max(axis=0)) / 2)[:2], skin.points[:, 2].min()]) * (height_mm / tall)
    faces, tints = skin.faces, skin.colours
    solid = _solid(points, faces)
    was_open = _open(points, faces)
    if solid is not None and was_open:
        done.append({"es": "Malla cerrada", "en": "Mesh closed"})
    if solid is not None:
        body, body_faces = solids.arrays(solid)
    else:
        body, body_faces = points, faces
        warnings.append({"es": "La malla sigue abierta: el laminador intentará cerrarla", "en": "The mesh is still open: the slicer will try to close it"})
    # A figure that already rests flat on something wide needs nothing under it.
    if base == "auto":
        tri = body[body_faces]
        flat = (tri[:, :, 2].max(axis=1) < height_mm * 0.006)
        under = float(areas_of(body, body_faces[flat]).sum()) if flat.any() else 0.0
        span = np.ptp(body[:, :2], axis=0)
        base = "none" if under > 0.3 * float(span[0] * span[1]) else "round"
    foot = 0.0
    if base == "round":
        stand = _stand(body, height_mm)
        foot = stand["thick"]
        m3 = solids._kernel()
        edge = min(1.0, foot * 0.3)
        disc = (m3.Manifold.cylinder(foot - edge, stand["radius"], stand["radius"], 128) + m3.Manifold.cylinder(edge, stand["radius"], stand["radius"] - edge, 128).translate((0, 0, foot - edge)))
        disc = disc.translate((stand["x"], stand["y"], 0.0))
        sink = min(foot * 0.35, height_mm * 0.012)
        if solid is not None:
            solid = solid.translate((0, 0, foot - sink)) + disc
            body, body_faces = solids.arrays(solid)
        else:
            extra, extra_faces = solids.arrays(disc)
            body, body_faces = np.vstack([body + [0, 0, foot - sink], extra]), np.vstack([body_faces, extra_faces + len(body)])
        points = points + [0, 0, foot - sink]
        done.append({"es": "Peana redonda", "en": "Round base"})
    if len(body_faces) > MAX_FACES:
        import trimesh

        before = len(body_faces)
        light = trimesh.Trimesh(body, body_faces, process=False).simplify_quadric_decimation(face_count=MAX_FACES)
        closed = _solid(np.asarray(light.vertices), np.asarray(light.faces))
        if closed is not None:
            body, body_faces = solids.arrays(closed)
            done.append({"es": f"De {before:,} a {len(body_faces):,} triángulos".replace(",", "."), "en": f"From {before:,} to {len(body_faces):,} triangles"})
    area = areas_of(body, body_faces)
    middle = body[body_faces].mean(axis=1)
    if tints is None or colours <= 1:
        rgb = np.array([_middle(tints, areas_of(points, faces)) if tints is not None else PLAIN], dtype=np.uint8)
        label = np.zeros(len(body_faces), dtype=int)
    else:
        gap, near = cKDTree(points[faces].mean(axis=1)).query(middle, workers=-1)
        made = (gap > height_mm * 0.02) & (middle[:, 2] <= foot + 0.01) if foot else np.zeros(len(body_faces), dtype=bool)
        if foot:
            out = np.linalg.norm(middle[:, :2] - [stand["x"], stand["y"]], axis=1)
            made |= (middle[:, 2] < foot - 0.02) | ((np.abs(middle[:, 2] - foot) < 0.02) & (out <= stand["radius"] + 0.1))
        tint = tints[near]
        rgb, label = palette(tint[~made], area[~made], colours)
        whole = np.zeros(len(body_faces), dtype=int)
        whole[~made] = label
        label = tidy(body_faces, whole, area)
        # The base goes in the darkest colour the figure already has, so it needs no other filament.
        label[made] = int(lab(rgb)[:, 0].argmin())
        used = np.unique(label)
        rgb, label = rgb[used], np.searchsorted(used, label)
        order = np.argsort(-np.bincount(label, weights=area, minlength=len(rgb)))
        rgb, label = rgb[order], np.argsort(order)[label]
        done.append({"es": f"{len(rgb)} {'color' if len(rgb) == 1 else 'colores'}", "en": f"{len(rgb)} {'colour' if len(rgb) == 1 else 'colours'}"})
    share = np.bincount(label, weights=area, minlength=len(rgb)) / max(float(area.sum()), 1e-9)
    return {"points": body - [0, 0, body[:, 2].min()], "faces": body_faces, "label": label, "rgb": rgb, "closed": solid is not None, "base": base, "done": done, "warnings": warnings,
            "colours": [{"slot": i + 1, "colour": _hex(c), "name": name_of(c), "share": round(float(s), 3)} for i, (c, s) in enumerate(zip(rgb, share))]}


def _open(points: np.ndarray, faces: np.ndarray) -> bool:
    import trimesh

    return not trimesh.Trimesh(points, faces, process=True).is_watertight


# ---------------------------------------------------------------- files
def write_3mf(path: Path, made: dict[str, Any], title: str, dialect: str = "bambu") -> Path:
    """The piece as a painted 3MF for its slicer, with its filament colours."""
    from .printing import bedfile
    from .printing.colours import code

    tones = [c["colour"].upper() for c in made["colours"]]
    paints = [code(int(slot) + 1) if slot else None for slot in made["label"].tolist()]
    piece = bedfile.Placed(title, Path(path))
    whole = [(1, made["points"], made["faces"], paints)]
    if dialect == "prusa":
        files = bedfile.prusa([piece], title, {"extruder_colour": ";".join(tones), "filament_colour": ";".join(tones)}, bodies=lambda _: whole)
    else:
        files = bedfile.orca([piece], title, {"filament_colour": tones, "filament_type": ["PLA"] * len(tones)}, bodies=lambda _: whole)
    return bedfile.write(Path(path), files)


def as_glb(skin: Skin) -> bytes:
    """The mesh for a viewer: metres, Y up, one material for each colour."""
    import trimesh
    from trimesh.visual.material import PBRMaterial
    from trimesh.visual.texture import TextureVisuals

    points = skin.points * 0.001 @ np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=float).T
    tints = skin.colours if skin.colours is not None else np.tile(np.array(PLAIN, dtype=np.uint8), (len(skin.faces), 1))
    tones, index = np.unique(tints, axis=0, return_inverse=True)
    index = index.reshape(-1)
    if len(tones) > 64:
        colours = np.hstack([tints, np.full((len(tints), 1), 255, dtype=np.uint8)])
        return trimesh.Trimesh(points, skin.faces, face_colors=colours, process=False).export(file_type="glb")
    scene = trimesh.Scene()
    normals = trimesh.Trimesh(points, skin.faces, process=False).vertex_normals
    for i, tone in enumerate(tones):
        used, faces = np.unique(skin.faces[index == i], return_inverse=True)
        material = PBRMaterial(name=_hex(tone), baseColorFactor=[*tone.tolist(), 255], metallicFactor=0.0, roughnessFactor=0.65)
        scene.add_geometry(trimesh.Trimesh(points[used], faces.reshape(-1, 3), vertex_normals=normals[used], visual=TextureVisuals(material=material), process=False), geom_name=f"c{i + 1}")
    return scene.export(file_type="glb", include_normals=True)


def _dialect(services) -> str:
    """The slicer that will open the file."""
    from .print3mf import DIALECT_OF
    from .slicers import list_slicers

    try:
        default = (list_slicers(services.config.data_dir) or {}).get("default")
    except Exception:  # noqa: BLE001 - without a slicer the file is written the usual way
        default = None
    dialect = DIALECT_OF.get(str((default or {}).get("id") if isinstance(default, dict) else default or ""), "bambu")
    return "prusa" if dialect == "prusa" else "bambu"


def source(services, path: str = "", id: int | None = None) -> tuple[Path, str]:
    """The file of a request, and its name."""
    if id:
        model = services.models.get(int(id))
        if model is None:
            raise LookupError(f"Model {id} does not exist.")
        return Path(model["path"]), str(model["name"])
    file = Path((path or "").strip()).expanduser()
    if not (path or "").strip() or not file.is_absolute():
        raise ValueError("Give the id of a library model or the absolute path of a mesh.")
    if not file.is_file():
        raise ValueError(f"The file does not exist: {path}")
    return file, file.stem


def _slug(text: str) -> str:
    return re.sub(r"[^\w-]+", "-", text).strip("-")[:60] or "figura"


def prepare(services, path: str = "", id: int | None = None, title: str = "", height_mm: float | None = None, colours: int | None = None, base: str | None = None,
            said: str = "", source_ref: str = "") -> dict[str, Any]:
    """The figure ready to print, kept in the library."""
    from .family_tools import import_file

    file, stem = source(services, path, id)
    told = words(said)
    height = float(height_mm or told.get("height_mm") or 80.0)
    if not 15 <= height <= 600:
        raise ValueError("height_mm: from 15 to 600.")
    count = int(np.clip(colours or told.get("colours") or 4, 1, 16))
    made = build(read(file), height, count, base or told.get("base") or "auto")
    name = (title or "").strip() or stem
    recipe = hashlib.sha256(f"{file}|{file.stat().st_mtime_ns}|{file.stat().st_size}|{height}|{count}|{made['base']}".encode()).hexdigest()[:8]
    folder = services.config.data_dir / "figures" / "ready" / f"{_slug(name)}-{recipe}"
    target = write_3mf(folder / f"{_slug(name)}.3mf", made, name, _dialect(services))
    kept = import_file(services, str(target), source_ref)
    size = [round(float(v), 1) for v in np.ptp(made["points"], axis=0)]
    return {"ok": True, "id": kept["id"], "name": name, "path": str(target), "sha256": kept["sha256"], "size_mm": size, "height_mm": height, "triangles": int(len(made["faces"])),
            "closed": made["closed"], "base": made["base"], "colours": made["colours"], "changes": made["done"], "warnings": made["warnings"]}


# ---------------------------------------------------------------- pictures
def _key(file: Path, *parts) -> str:
    info = file.stat()
    return hashlib.sha256("|".join(str(p) for p in (file, info.st_mtime_ns, info.st_size, *parts)).encode()).hexdigest()[:14]


def picture(services, path: str = "", id: int | None = None, title: str = "", view: str = "portrait", background: str = "", size: int = 1200, engine: str = "auto") -> dict[str, Any]:
    """One picture of the mesh in its colours, on paper and with its shadow: by Blender when there is one, else drawn here."""
    from .blender_render import find_blender

    file, stem = source(services, path, id)
    if view not in VIEWS:
        raise ValueError("view: " + ", ".join(VIEWS))
    if background and not _HEX.fullmatch(background):
        raise ValueError("background: #rrggbb")
    size = int(np.clip(size, 256, 2048))
    blender = find_blender() if engine in ("auto", "blender") else None
    if engine == "blender" and not blender:
        raise RuntimeError("Blender not found: install it or set VULCAN_BLENDER to blender.exe.")
    folder = services.config.data_dir / "renders" / "pictures"
    folder.mkdir(parents=True, exist_ok=True)
    made_by = "blender" if blender else "vulcan"
    target = folder / f"{_slug((title or '').strip() or stem)}-{_key(file, view, background, size, made_by, 2)}.png"
    if not target.is_file():
        skin = read(file)
        paper, seen = background or _paper(skin), "table" if view == "portrait" and _flat(skin) else view
        if blender:
            try:
                _by_blender(blender, skin, seen, paper, size, target, folder)
            except (RuntimeError, OSError) as error:
                if engine == "blender":
                    raise
                log.warning("Blender could not draw %s: %s", file.name, error)
                made_by = "vulcan"
        if not target.is_file():
            _save(draw(skin, seen, paper, size), target)
    return {"ok": True, "path": str(target), "name": (title or "").strip() or stem, "view": view, "size": size, "engine": made_by, "bytes": target.stat().st_size}


def _save(image: Image.Image, target: Path) -> None:
    tmp = target.with_name(target.stem + ".tmp.png")
    image.save(tmp, "PNG", optimize=True)
    atomic.replace_with_retry(tmp, target)


def _flat(skin: Skin) -> bool:
    """Something low and wide, like a map: it is looked at from above, not at eye level."""
    wide, deep, tall = np.ptp(skin.points, axis=0)
    return bool(tall < 0.3 * max(wide, deep, 1e-9) and min(wide, deep) > 0.4 * max(wide, deep, 1e-9))


def _paper(skin: Skin) -> str:
    """Paper that sets the piece off: a light one, or a middle one for a light piece."""
    if skin.colours is None:
        return "#c9cdca"
    light = float(np.average(lab(skin.colours)[:, 0], weights=areas_of(skin.points, skin.faces) + 1e-9))
    return "#a9ada9" if light > 72 else PAPER


def _by_blender(blender: str, skin: Skin, view: str, paper: str, size: int, target: Path, work_root: Path) -> None:
    from .blender_render import parse_color, run_blender

    with tempfile.TemporaryDirectory(prefix=".work-", dir=work_root) as tmp:
        mesh = Path(tmp) / "mesh.tint"
        skin = lighter(skin, 400_000)
        tints = skin.colours if skin.colours is not None else np.tile(np.array(PLAIN, dtype=np.uint8), (len(skin.faces), 1))
        mesh.write_bytes(json.dumps({"points": len(skin.points), "faces": len(skin.faces)}).encode() + b"\n" + skin.points.astype("<f4").tobytes() + skin.faces.astype("<i4").tobytes()
                         + tints.astype(np.uint8).tobytes())
        out = Path(tmp) / "out.png"
        spec = {"engine": "cycles", "color": parse_color("", PAPER), "background": parse_color(paper, PAPER), "transparent": False, "size": size, "samples": 48, "smooth": True, "roughness": 0.55, "margin": 1.0}
        run_blender(blender, spec, mesh, {view: str(out)}, Path(tmp), 420)
        if not out.is_file():
            raise RuntimeError("Blender did not write the picture.")
        atomic.replace_with_retry(out, target)


def _basis(view: str) -> np.ndarray:
    from .thumbnail import camera_basis, view_basis

    turned = {"portrait": (-66.0, 12.0), "table": (-77.0, 47.0), "hero": (-55.0, 22.0), "front": (-90.0, 6.0), "side": (0.0, 6.0), "left": (180.0, 6.0), "back": (90.0, 6.0)}
    return camera_basis(*turned[view]) if view in turned else view_basis(view)


def _corner_normals(cam: np.ndarray, faces: np.ndarray, scale: float) -> tuple[np.ndarray, np.ndarray]:
    """The normal of each triangle and of each of its corners: soft over a round surface, its own at an edge."""
    tri = cam[faces]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    _, weld = np.unique((cam * scale * 8).round().astype(np.int64), axis=0, return_inverse=True)     # points a file repeats on a seam
    weld = weld.reshape(-1)[faces]
    around = np.zeros((int(weld.max()) + 1 if len(weld) else 0, 3))
    for i in range(3):
        np.add.at(around, weld[:, i], normal)
    normal = normal / np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
    around /= np.maximum(np.linalg.norm(around, axis=1), 1e-12)[:, None]
    corners = around[weld]
    own = np.repeat(normal[:, None], 3, axis=1)
    edge = (corners * own).sum(axis=2) < 0.72
    corners[edge] = own[edge]
    return normal, corners


def lighter(skin: Skin, most: int) -> Skin:
    """The mesh with ``most`` triangles, each with the colour it had there."""
    from scipy.spatial import cKDTree

    from .thumbnail import thumb_mesh

    if len(skin.faces) <= most:
        return skin
    points, faces = thumb_mesh(skin.points, skin.faces, most)
    tints = skin.colours
    if tints is not None:
        tints = tints[cKDTree(skin.points[skin.faces].mean(axis=1)).query(points[faces].mean(axis=1), workers=-1)[1]]
    return Skin(points, faces, tints)


def poster(path: Path, target: Path, size: int = 512) -> Path:
    """A small picture of a mesh in its colours, for a list or while its 3D view loads."""
    from .thumbnail import render_to_file

    skin = lighter(read(path), 200_000)
    return render_to_file(skin.points, skin.faces, target, size, tints=skin.colours)


def draw(skin: Skin, view: str = "portrait", paper: str = PAPER, size: int = 1200) -> Image.Image:
    """The picture without Blender: soft light from the left, the shade of the folds and the shadow on the ground."""
    from scipy import ndimage

    from .thumbnail import rasterise

    skin = lighter(skin, 400_000)
    points, faces, tints = skin.points, skin.faces, skin.colours
    if tints is None:
        tints = np.tile(np.array(PLAIN, dtype=np.uint8), (len(faces), 1))
    basis, inner = _basis(view), size * 2
    cam = points @ basis.T
    low, high = cam[:, :2].min(axis=0), cam[:, :2].max(axis=0)
    scale = inner * 0.74 / max(float((high - low).max()), 1e-9)
    middle = (low + high) / 2

    def screen(world: np.ndarray) -> np.ndarray:
        c = world @ basis.T
        return np.stack([(c[:, 0] - middle[0]) * scale + inner / 2, inner / 2 - (c[:, 1] - middle[1]) * scale + inner * 0.015, c[:, 2] * scale], axis=1)

    normal, corners = _corner_normals(cam, faces, float(scale))
    while len(faces) * 4 <= 420_000 and float(np.median(areas_of(points, faces))) * scale ** 2 > 24:       # light a few pixels at a time, not a triangle
        mids = np.arange(len(faces) * 3).reshape(-1, 3) + len(points)
        half = (points[faces] + points[faces][:, [1, 2, 0]]) / 2                   # ab, bc, ca
        n = (corners + corners[:, [1, 2, 0]])
        n /= np.maximum(np.linalg.norm(n, axis=2), 1e-12)[:, :, None]
        a, b, c = faces.T
        ab, bc, ca = mids.T
        points = np.vstack([points, half.reshape(-1, 3)])
        faces = np.concatenate([np.stack(t, axis=1) for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
        corners = np.concatenate([np.stack(t, axis=1) for t in ((corners[:, 0], n[:, 0], n[:, 2]), (n[:, 0], corners[:, 1], n[:, 1]), (n[:, 2], n[:, 1], corners[:, 2]), (n[:, 0], n[:, 1], n[:, 2]))])
        tints, normal = np.tile(tints, (4, 1)), np.tile(normal, (4, 1))
    soft = corners.sum(axis=1)
    soft /= np.maximum(np.linalg.norm(soft, axis=1), 1e-12)[:, None]
    soft[soft[:, 2] < 0] *= -1.0
    up = basis[:, 2]
    key, fill = np.array([-0.55, 0.62, 0.62]), np.array([0.75, 0.05, 0.55])
    key, fill = key / np.linalg.norm(key), fill / np.linalg.norm(fill)
    lit = 0.34 + 0.16 * (soft @ up) + 0.62 * np.clip(soft @ key, 0, 1) + 0.16 * np.clip(soft @ fill, 0, 1) + 0.10 * (1 - soft[:, 2]) ** 3
    linear = (tints.astype(float) / 255.0) ** 2.2
    shaded = np.clip(linear * lit[:, None] * 1.12, 0, 1) ** (1 / 2.2) * 255
    pixels = rasterise(screen(points), faces, shaded.astype(np.uint8), inner)
    ground = points.copy()
    height = points[:, 2] - points[:, 2].min()
    ground[:, 0] += height * 0.26
    ground[:, 1] += height * 0.34
    ground[:, 2] = points[:, 2].min()
    cast = rasterise(screen(ground), faces, np.zeros((len(faces), 3), dtype=np.uint8), inner)[:, :, 3].astype(np.float32) / 255.0
    contact = points.copy()
    contact[:, 2] = points[:, 2].min()
    feet = faces[height[faces].max(axis=1) < max(float(height.max()) * 0.08, 1e-6)]
    touch = rasterise(screen(contact), feet, np.zeros((len(feet), 3), dtype=np.uint8), inner)[:, :, 3].astype(np.float32) / 255.0 if len(feet) else np.zeros_like(cast)
    shade = 1.0 - 0.30 * ndimage.gaussian_filter(cast, inner * 0.02) - 0.34 * ndimage.gaussian_filter(touch, inner * 0.006)
    if view == "top":
        shade = 1.0 - 0.35 * ndimage.gaussian_filter(cast, inner * 0.02)
    rows = np.linspace(1.03, 0.93, inner, dtype=np.float32)[:, None, None]    # the paper turns away from the light at the front
    sheet = np.array(_rgb(paper), dtype=np.float32)[None, None, :] * rows * np.clip(shade, 0.25, 1)[:, :, None]
    cover = (pixels[:, :, 3:] > 0)
    sheet = np.where(cover, pixels[:, :, :3], sheet)
    image = Image.fromarray(np.clip(sheet, 0, 255).astype(np.uint8), "RGB").resize((size, size), Image.LANCZOS)
    return image.filter(ImageFilter.UnsharpMask(radius=1.2, percent=40, threshold=2))
