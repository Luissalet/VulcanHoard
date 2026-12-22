"""Where the camera was, from what the picture shows of things whose shape is known: a coin is round, a card has its sides, and the long
straight edges of a part are square to each other. With that, a photograph taken by hand, a little tilted, measures like one from above."""
from __future__ import annotations

import io
import math

import numpy as np

PHONE = 26.0                                                             # the main camera of a phone, in millimetres of a 35 mm film


def focal(data: bytes, width: int, height: int) -> float:
    """The focal length in pixels of the picture, from what the camera wrote in it, or that of a phone."""
    from PIL import Image

    long = 0.0
    try:
        long = float(Image.open(io.BytesIO(data)).getexif().get_ifd(0x8769).get(0xA405) or 0)
    except Exception:  # noqa: BLE001 - a picture with nothing written, or written wrong
        pass
    return (long if 10 <= long <= 400 else PHONE) / 43.27 * math.hypot(width, height)


class Camera:
    """A pinhole looking at a flat table. The table is a plane at distance 1; what is known of its size says how many millimetres that is."""

    def __init__(self, f: float, width: int, height: int):
        self.inverse = np.array([[1 / f, 0, -width / 2 / f], [0, 1 / f, -height / 2 / f], [0, 0, 1.0]])

    def matrix(self, tilt):
        n = np.array([tilt[0], tilt[1], 1.0])
        n /= np.linalg.norm(n)
        e1 = np.array([n[2], 0.0, -n[0]])
        e1 /= np.linalg.norm(e1)
        return np.array([e1, np.cross(n, e1), n]) @ self.inverse

    def on_table(self, points, tilt):
        q = np.column_stack([points, np.ones(len(points))]) @ self.matrix(tilt).T
        return q[:, :2] / q[:, 2:]


def circle_of(p):
    """Centre and radius of the circle nearest to some points."""
    a = np.column_stack([2 * p, np.ones(len(p))])
    x = np.linalg.lstsq(a, (p ** 2).sum(axis=1), rcond=None)[0]
    return x[:2], math.sqrt(max(1e-18, x[2] + x[0] ** 2 + x[1] ** 2))


def _match(p, known):
    """The scale that lays some points over the known ones, turned as needed, and what is left between them in the units of ``known``."""
    a, b = p - p.mean(axis=0), known - known.mean(axis=0)
    u, s, vt = np.linalg.svd(a.T @ b)
    scale = s.sum() / (a ** 2).sum()
    return scale, (a @ (u @ vt) * scale - b)


def look(camera: Camera, *, rounds=(), known=None, edges=(), starts=()) -> dict:
    """The tilt that explains what is seen. ``rounds``: ``(points, sigma)`` of things that are round; ``known``: ``(points, millimetres)``;
    ``edges``: ``(end, end, sigma in radians)`` of edges that should be parallel or square. Returns ``{tilt, spread, degrees}``."""
    from scipy.optimize import least_squares

    a = np.array([e[0] for e in edges], float).reshape(-1, 2)
    b = np.array([e[1] for e in edges], float).reshape(-1, 2)
    trust = np.array([e[2] for e in edges], float)

    def angles(tilt):
        d = camera.on_table(b, tilt) - camera.on_table(a, tilt)
        return np.arctan2(d[:, 1], d[:, 0])

    def off_square(turns, base):
        return (turns - base + math.pi / 4) % (math.pi / 2) - math.pi / 4

    def rest(x):
        tilt = x[:2]
        out = [np.asarray(tilt) / 0.5]                                   # nobody photographs a part from the side
        for points, sigma in rounds:
            p = camera.on_table(points, tilt)
            centre, r = circle_of(p)
            out.append((np.linalg.norm(p - centre, axis=1) / r - 1) / sigma * math.sqrt(8 / len(points)))
        if known is not None:
            out.append(_match(camera.on_table(known[0], tilt), known[1])[1].reshape(-1) / 0.35)
        if len(edges):
            off = off_square(angles(tilt), x[2]) / trust
            out.append(np.sign(off) * np.sqrt(2 * (np.sqrt(1 + (off / 2) ** 2) - 1)) * 2)      # one that is really slanted weighs little
        return np.concatenate(out)

    best = None
    for start in [(0.0, 0.0), *starts]:
        turns = angles(start) if len(edges) else np.zeros(1)
        base = math.atan2(np.sin(4 * turns).sum(), np.cos(4 * turns).sum()) / 4 if not len(edges) else float(turns[np.argmin(trust)])
        try:
            found = least_squares(rest, [*start, base], x_scale=[0.1, 0.1, 0.02], max_nfev=60)
        except (ValueError, np.linalg.LinAlgError):
            continue
        if best is None or found.cost < best.cost:
            best = found
    if best is None:
        return {"tilt": np.zeros(2), "spread": np.array([0.2, 0.2]), "degrees": 0.0}
    cover = np.linalg.pinv(best.jac.T @ best.jac)
    return {"tilt": best.x[:2], "spread": np.sqrt(np.clip(np.diag(cover)[:2], 0, 0.25)), "degrees": math.degrees(math.atan(math.hypot(*best.x[:2])))}
