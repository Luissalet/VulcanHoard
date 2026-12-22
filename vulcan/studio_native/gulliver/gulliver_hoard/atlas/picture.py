"""A picture of the finished model seen from the front and above, drawn from its own surface: every part in its colour, lit from
the left. Needs neither a graphics card nor Blender, so a model always has a face in the library."""

from __future__ import annotations

import io
import math
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

from ..mesh import solids as S

LIGHT = np.array([-0.52, 0.34, 0.78])


def _rgb(c: str) -> np.ndarray:
    return np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], dtype=float)


def draw(parts: dict[str, Any], colors: dict[str, str], size: int = 960, *, tilt: float = 52.0, turn: float = -18.0, seed: int = 1) -> Image.Image:
    """An orthographic view with a transparent background, ``size`` px on its longer side."""
    a, e = math.radians(turn), math.radians(tilt)
    spin = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    look = np.array([[1, 0, 0], [0, math.sin(e), math.cos(e)], [0, -math.cos(e), math.sin(e)]]) @ spin          # x right, y up, z to the eye
    light = LIGHT / np.linalg.norm(LIGHT)
    soup = []
    for name, solid in parts.items():
        verts, tris = S.mesh_arrays(solid)
        if len(tris):
            soup.append((name, verts.astype(np.float64)[tris]))
    if not soup:
        return Image.new("RGBA", (size, size))
    corners = np.concatenate([t.reshape(-1, 3) for _n, t in soup]) @ look.T
    lo, hi = corners.min(0), corners.max(0)
    scale = (size * 0.94) / max(hi[0] - lo[0], hi[1] - lo[1])
    w, h = int((hi[0] - lo[0]) * scale + size * 0.06), int((hi[1] - lo[1]) * scale + size * 0.06)
    depth = np.full(w * h, -1e18)
    image = np.zeros((w * h, 3))
    rng = np.random.default_rng(seed)
    for name, t in soup:
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        area = np.linalg.norm(n, axis=1)
        good = area > 1e-12
        t, n, area = t[good], n[good] / area[good, None], area[good] / 2
        facing = (n @ look.T)[:, 2] > 0.02                                    # what looks away is never seen
        t, n, area = t[facing], n[facing], area[facing]
        if not len(t):
            continue
        lit = 0.50 + 0.62 * np.clip(n @ light, 0, 1) + 0.10 * np.clip(n[:, 2], 0, 1)
        want = area * scale * scale * 3.2 + 0.6
        count = np.floor(want + rng.random(len(want))).astype(int)
        for start in range(0, len(t), 200_000):
            c = count[start:start + 200_000]
            idx = np.repeat(np.arange(start, start + len(c)), c)
            u, v = rng.random(len(idx)), rng.random(len(idx))
            over = u + v > 1
            u[over], v[over] = 1 - u[over], 1 - v[over]
            p = t[idx, 0] + u[:, None] * (t[idx, 1] - t[idx, 0]) + v[:, None] * (t[idx, 2] - t[idx, 0])
            q = p @ look.T
            px = ((q[:, 0] - lo[0]) * scale + size * 0.03).astype(int)
            py = ((hi[1] - q[:, 1]) * scale + size * 0.03).astype(int)
            at = np.clip(py, 0, h - 1) * w + np.clip(px, 0, w - 1)
            order = np.lexsort((q[:, 2], at))
            at, z, face = at[order], q[order, 2], idx[order]
            last = np.append(at[1:] != at[:-1], True)
            at, z, face = at[last], z[last], face[last]
            win = z > depth[at]
            at, z, face = at[win], z[win], face[win]
            depth[at] = z
            image[at] = _rgb(colors.get(name, "#CCCCCC")) * lit[face][:, None]
    D = depth.reshape(h, w)
    seen = D > -1e17
    # a little shade where something close stands higher: it seats the towns and the trees on the ground
    from scipy import ndimage as ndi
    filled = np.where(seen, D, D[seen].min())
    dark = np.clip((ndi.gaussian_filter(filled, size / 160) - filled) * 0.10, 0, 0.42)
    rgb = image.reshape(h, w, 3) * (1 - dark)[..., None]
    alpha = ndi.binary_closing(seen, iterations=2)
    holes = alpha & ~seen
    if holes.any():
        _d, (iy, ix) = ndi.distance_transform_edt(~seen, return_indices=True)
        rgb[holes] = rgb[iy[holes], ix[holes]]
    out = np.dstack([np.clip(rgb, 0, 255), alpha * 255.0]).astype(np.uint8)
    return Image.fromarray(out, "RGBA").filter(ImageFilter.SMOOTH)


def png(parts: dict[str, Any], colors: dict[str, str], size: int = 960) -> bytes:
    buffer = io.BytesIO()
    draw(parts, colors, size).save(buffer, "PNG", optimize=True)
    return buffer.getvalue()
