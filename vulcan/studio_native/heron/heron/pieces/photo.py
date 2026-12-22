"""From a photograph to an outline in millimetres: a broken part next to a coin, a card or a sheet, or a sketch drawn by hand.

Plain image measurements, with no model: the background is learnt from the border of the picture, the reference gives the scale and undoes the
tilt, and the contour becomes straight edges, corners with their radius and round holes. What the camera cannot know (the thickness, what is
missing) is left for the person to say."""
from __future__ import annotations

import io
import math

import numpy as np

from . import camera

#: Things of a known size: a coin by its diameter, a card or a sheet by its sides.
REFERENCES = {"coin_2eur": ("Moneda de 2 €", "2 € coin", 25.75), "coin_1eur": ("Moneda de 1 €", "1 € coin", 23.25), "coin_50c": ("Moneda de 50 céntimos", "50 cent coin", 24.25), "coin_20c": ("Moneda de 20 céntimos", "20 cent coin", 22.25),
              "coin_10c": ("Moneda de 10 céntimos", "10 cent coin", 19.75), "coin_5c": ("Moneda de 5 céntimos", "5 cent coin", 21.25), "card": ("Tarjeta de banco", "Bank card", (85.6, 53.98)), "a4": ("Hoja A4 debajo", "A4 sheet underneath", (297.0, 210.0)),
              "points": ("Una regla: dos puntos", "A ruler: two points", None)}
#: How far over the table the known face is, in millimetres.
TOP = {"coin_2eur": 2.2, "coin_1eur": 2.33, "coin_50c": 2.38, "coin_20c": 2.14, "coin_10c": 1.93, "coin_5c": 1.67, "card": 0.76}
WORK = 1600


class PhotoError(ValueError):
    def __init__(self, es, en):
        super().__init__(es)
        self.es, self.en = es, en


def open_picture(data: bytes):
    from PIL import Image, ImageOps

    try:
        picture = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception as exc:  # noqa: BLE001 - Pillow raises many types for a file that is not a picture
        raise PhotoError("Ese archivo no es una imagen", "That file is not a picture") from exc
    if min(picture.size) < 200:
        raise PhotoError("La foto es demasiado pequeña para medir", "The picture is too small to measure")
    picture.thumbnail((WORK, WORK))
    return picture


def _grow(mask, r):
    from scipy import ndimage

    return ndimage.distance_transform_edt(~mask) <= r


def _shrink(mask, r):
    from scipy import ndimage

    return ndimage.distance_transform_edt(np.pad(mask, 1, constant_values=True))[1:-1, 1:-1] > r


def _close(mask, r):
    return _shrink(_grow(mask, r), r)


# ---------------------------------------------------------------------------------------------------- what is not background
def _edges(lab):
    """How fast the colour changes at every pixel."""
    from scipy import ndimage

    small = lab.astype(np.float32)
    return np.sqrt(sum(ndimage.gaussian_gradient_magnitude(small[..., i], 1.4) ** 2 for i in range(3)))


def _foreground(lab, level=0.0):
    """The mask of what lies on the table. ``level`` (-1..1) asks for less or more."""
    from scipy import ndimage
    from skimage import filters

    lab = np.stack([ndimage.gaussian_filter(lab[..., i], 1.6) for i in range(3)], axis=-1)
    h, w = lab.shape[:2]
    band = max(6, int(min(h, w) * 0.045))
    edge = np.zeros((h, w), bool)
    edge[:band], edge[-band:], edge[:, :band], edge[:, -band:] = True, True, True, True
    # the background may have light that falls off: a smooth surface per channel, fitted to the border and then to all that looks like it
    yy, xx = np.mgrid[0:h, 0:w]
    x, y = (xx / w - 0.5), (yy / h - 0.5)
    basis = np.stack([np.ones_like(x), x, y, x * y, x * x, y * y], axis=-1)
    known = edge.copy()
    step = max(1, int(math.sqrt(h * w / 60000)))
    spread = np.array([6.0, 3.0, 3.0])
    for _ in range(4):
        pick = known[::step, ::step]
        a, b = basis[::step, ::step][pick], lab[::step, ::step][pick]
        fitted = np.linalg.lstsq(a, b, rcond=None)[0]
        off = lab - basis @ fitted
        rest = off[known]
        middle = np.median(rest, axis=0)
        spread = np.clip(1.4826 * np.median(np.abs(rest - middle), axis=0), [1.2, 0.8, 0.8], [14, 8, 8])
        far = np.sqrt((((off - middle) / spread) ** 2).sum(axis=-1))
        known = far < 4.0
        if known.mean() < 0.2:
            known = edge
    # a shadow is the same colour with less light, and fades: it counts for less than a change of colour
    dark = (off - middle) / spread
    chroma = np.sqrt((dark[..., 1:] ** 2).sum(axis=-1))
    shadow = (dark[..., 0] < 0) & (dark[..., 0] > -26 / spread[0]) & (chroma < 5.0)
    far = np.where(shadow, far * 0.45, far)
    top = np.percentile(far, 99.5)
    limit = max(4.5, min(filters.threshold_otsu(np.clip(far, 0, top)), 0.45 * top))
    mask = far > limit * (1.0 - 0.6 * level if level > 0 else 1.0 - 1.4 * level)
    mask = _close(mask, 3)
    mask = ndimage.binary_fill_holes(mask) & (mask | ~(far < limit * 0.5))
    mask = _grow(_shrink(mask, 2), 2)
    return mask


def _moments(ring):
    """Area, centre, half axes and lean of the ellipse with the moments of a polygon."""
    def cross(q):
        return q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]

    c = cross(ring)
    area = c.sum() / 2
    centre = ((ring + np.roll(ring, -1, axis=0)) * c[:, None]).sum(axis=0) / (6 * area)
    q = ring - centre
    n, c = np.roll(q, -1, axis=0), cross(q)

    def moment(i, j):
        return ((q[:, i] * q[:, j] + n[:, i] * n[:, j] + 0.5 * (q[:, i] * n[:, j] + n[:, i] * q[:, j])) * c).sum() / 12 / area

    values, vectors = np.linalg.eigh([[moment(0, 0), moment(0, 1)], [moment(0, 1), moment(1, 1)]])
    return abs(area), centre, 2 * math.sqrt(max(values[1], 1e-9)), 2 * math.sqrt(max(values[0], 1e-9)), math.atan2(vectors[0, 1], vectors[1, 1])


def _regions(mask):
    from scipy import ndimage
    from scipy.spatial import ConvexHull, QhullError
    from skimage import measure

    h, w = mask.shape
    out = []
    for r in measure.regionprops(measure.label(mask)):
        if r.area < 0.0006 * h * w:
            continue
        y0, x0, y1, x1 = r.bbox
        border = y0 <= 1 or x0 <= 1 or y1 >= h - 1 or x1 >= w - 1
        # a coin shines and lets the table through in places: what counts is its hull
        inside = r.image_filled
        rim = np.argwhere(inside & ~ndimage.binary_erosion(np.pad(inside, 1))[1:-1, 1:-1])[:, ::-1].astype(float)
        try:
            hull = rim[ConvexHull(rim).vertices] + [x0, y0]
        except QhullError:
            continue
        area, centre, a, b, lean = _moments(hull)
        full = area / max(1.0, math.pi * a * b)
        out.append({"region": r, "border": border, "a": a, "b": b, "centre": centre, "lean": lean, "round": 0.975 < full < 1.025 and b / max(a, 1e-6) > 0.6 and inside.sum() > 0.7 * area, "full": full, "area": float(inside.sum())})
    return sorted(out, key=lambda q: -q["area"])


def _rim(grad, guess):
    """The ellipse of a coin, from the strongest edge along rays that leave its middle. The guess, when the edge is not clear."""
    from scipy import ndimage

    turns = np.linspace(0, 2 * math.pi, 240, endpoint=False)
    circle = np.column_stack([np.cos(turns), np.sin(turns)])
    along = np.array([math.sin(guess["lean"]), math.cos(guess["lean"])])
    ellipse = np.outer(np.cos(turns) * guess["a"], along) + np.outer(np.sin(turns) * guess["b"], [-along[1], along[0]])
    basis = np.column_stack([np.ones_like(turns), np.cos(turns), np.sin(turns), np.cos(2 * turns), np.sin(2 * turns)])
    reach = np.linspace(0.84, 1.18, 69)
    limit = 3 * float(np.median(grad)) + 8

    def at(xs, ys):
        return ndimage.map_coordinates(grad, [ys, xs], order=1, mode="nearest")

    def fitted(ways, width):
        """Seen from the guess, another ellipse is a radius with a first and a second harmonic; edges that belong to something else weigh little."""
        lines = at(guess["centre"][0] + np.outer(ways[:, 0], reach), guess["centre"][1] + np.outer(ways[:, 1], reach))
        r, m, weight = reach[lines.argmax(axis=1)], basis[:, :width], np.ones(len(turns))
        for _ in range(25):
            answer = np.linalg.lstsq(m * weight[:, None], r * weight, rcond=None)[0]
            off = np.abs(r - m @ answer)
            weight = np.sqrt(1 / (1 + (off / max(0.004, 1.5 * np.median(off))) ** 2))
        return guess["centre"] + ways * (m @ answer)[:, None]

    def worth(ring):
        """How much of the ring lies on an edge. A coin seen from above is almost round, so a long ellipse has to earn it."""
        _area, _centre, a, b, _lean = _moments(ring)
        return float(np.minimum(at(ring[:, 0], ring[:, 1]), limit).mean()) * (1 - 1.6 * (1 - b / a))

    rings = []
    for size in (math.sqrt(guess["a"] * guess["b"]), guess["a"]):
        rings += [fitted(circle * size, 1), fitted(circle * size, 3), fitted(circle * size, 5)]
    rings += [fitted(ellipse, 3), fitted(ellipse, 5), guess["centre"] + ellipse]
    _area, centre, a, b, lean = _moments(max(rings, key=worth))
    return {**guess, "centre": centre, "a": a, "b": b, "lean": lean}


def _face(lab, region):
    """The plain upper face of the part, without its sides, its shadow or what is seen through its holes: its contours in pixels, and None when
    it is not plain enough to tell. The face is where the colour is quiet; it ends at the first edge found when leaving it."""
    from scipy import ndimage

    pad, (y0, x0, y1, x1) = 12, region.bbox
    top, left = max(0, y0 - pad), max(0, x0 - pad)
    piece = lab[top:y1 + pad, left:x1 + pad].astype(np.float32) * np.array([1, 0.8, 0.8], np.float32)      # a JPEG keeps half of the colour, and it runs over the edges
    inside = np.zeros(piece.shape[:2], bool)
    inside[y0 - top:y1 - top, x0 - left:x1 - left] = region.image
    fine = np.sqrt(sum(ndimage.gaussian_gradient_magnitude(piece[..., i], 1.1) ** 2 for i in range(3)))
    deep = ndimage.distance_transform_edt(np.pad(inside, 1))[1:-1, 1:-1]
    core = deep > 0.45 * deep.max()
    core &= fine <= np.percentile(fine[core], 60)
    yy, xx = np.mgrid[0:piece.shape[0], 0:piece.shape[1]]
    basis = np.stack([np.ones_like(xx), xx / piece.shape[1] - 0.5, yy / piece.shape[0] - 0.5], axis=-1).astype(np.float32)
    off, near = piece - np.median(piece[core], axis=0), core
    for _ in range(3):                                                   # the light falls off along the face
        near = inside & (np.abs(off) < [12, 4, 4]).all(axis=-1)
        if near.sum() < 200:
            return None
        pick = np.flatnonzero(near)[:: max(1, int(near.sum() / 8000))]
        off = piece - basis @ np.linalg.lstsq(basis.reshape(-1, 3)[pick], piece.reshape(-1, 3)[pick], rcond=None)[0]
    spread = np.clip(1.4826 * np.median(np.abs(off[near]), axis=0), [1.6, 1.0, 1.0], [6, 3, 3])
    far = np.sqrt(((off / spread) ** 2).sum(axis=-1))
    limit = max(1.4, 3.2 * float(np.median(fine[near])))
    plain = (fine < limit) & (far < 6.5) & _grow(inside, 3)
    marks, count = ndimage.label(_shrink(plain, 1.0))
    if not count:
        return None
    share = np.bincount(marks[near], minlength=count + 1)
    share[0] = 0
    face = _shrink(_grow(marks == int(share.argmax()), 4.0), 2.5)
    whole = ndimage.binary_fill_holes(face)
    if whole.sum() < 0.45 * inside.sum():
        return None
    wide = np.pad(whole, 14)
    bites = (_shrink(_grow(wide, 12), 12)[14:-14, 14:-14] & ~whole)
    marks, count = ndimage.label(bites)                                  # a bite at the edge with the colour of the face is still the face
    if count:
        own = np.asarray(ndimage.median(far, marks, np.arange(1, count + 1)))
        lost = np.isin(marks, 1 + np.flatnonzero(own < 11))
        face, whole = _shrink(_grow(face | lost, 1.5), 1.5), _shrink(_grow(whole | lost, 1.5), 1.5)
    islands, count = ndimage.label(whole & ~face)
    for n in range(1, count + 1):                                        # a scratch or a printed letter is not a hole
        spot = islands == n
        wide = float(ndimage.distance_transform_edt(np.pad(spot, 1)).max())
        if wide < 3.0 or spot.sum() < 0.0004 * whole.sum() or np.percentile(far[spot], 75) < 7:
            face |= spot
        else:                                                            # nor is a spike of a hole that has the colour of the face
            face |= spot & ~_grow(_shrink(spot, 0.5 * wide), 0.5 * wide + 0.5) & (far < 11)
    rings, _areas = _ring_of(face)
    return [_first_edge(r, fine, limit) + [left, top] for r in rings]


def _first_edge(ring, fine, limit, reach=6.0):
    """A contour drawn just inside of a face, taken to the first edge that is found going out of it."""
    from scipy import ndimage

    p = ring[:-1]
    if len(p) < 16:
        return ring
    t = np.roll(p, -3, axis=0) - np.roll(p, 3, axis=0)
    n = np.column_stack([t[:, 1], -t[:, 0]]) / np.maximum(1e-6, np.linalg.norm(t, axis=1))[:, None]

    def along(steps, way):
        return ndimage.map_coordinates(fine, [p[:, 1][:, None] + way * n[:, 1][:, None] * steps, p[:, 0][:, None] + way * n[:, 0][:, None] * steps], order=1, mode="nearest")

    near = np.linspace(0.5, 3, 6)
    way = 1 if along(near, 1).mean() > along(near, -1).mean() else -1    # the quiet side is the face
    steps = np.arange(-1.5, reach + 0.3, 0.25)
    lines = along(steps, way)
    middle = lines[:, 1:-1]
    peak = (middle >= lines[:, :-2]) & (middle > lines[:, 2:]) & (middle > 1.15 * limit) & (middle > 0.3 * lines.max(axis=1, keepdims=True))
    first = peak.argmax(axis=1)
    rows = np.arange(len(p))
    a, b, c = lines[rows, first], lines[rows, first + 1], lines[rows, first + 2]
    shift = steps[first + 1] + 0.25 * 0.5 * (a - c) / np.where(np.abs(a - 2 * b + c) > 1e-6, a - 2 * b + c, -1.0)
    found = peak.any(axis=1)
    if found.mean() < 0.3:
        return ring
    found &= np.abs(shift - np.median(shift[found])) < 2.5               # far from where the rest of it is: another edge
    shift = np.where(found, shift, np.nan)
    shift = np.where(np.isnan(shift), np.interp(rows, rows[found], shift[found], period=len(p)), shift)
    size = min(15, max(5, len(p) // 12 | 1))
    shift = ndimage.gaussian_filter1d(ndimage.median_filter(shift, size=size, mode="wrap"), 1.5, mode="wrap")
    p = p + way * n * shift[:, None]
    return np.vstack([p, p[:1]])


def _from_where(data, width, height, ref, rings, thick):
    """From where the picture was taken, by the reference and by the part itself: ``(matrix to millimetres, degrees of tilt, doubt)``."""
    eye = camera.Camera(camera.focal(data, width, height), width, height)
    outline, card = ref["outline"], ref.get("known")
    rounds, starts = [], []
    if card is None:
        rounds.append((outline, 0.007))
    size = float(np.linalg.norm(outline.max(axis=0) - outline.min(axis=0)))
    for i, ring in enumerate(rings):
        area, _centre, a, b, _lean = _moments(ring[:-1] if _signed(ring[:-1]) > 0 else ring[:-1][::-1])
        if a > 14 and b / a > 0.7 and abs(area / (math.pi * a * b) - 1) < 0.012:
            rounds.append((ring[:-1:max(1, len(ring) // 60)], max(0.004, 0.5 / a) if i == 0 else 0.02))
    for points, _sigma in rounds[:2]:
        _area, _centre, a, b, lean = _moments(points if _signed(points) > 0 else points[::-1])
        lift = math.tan(math.acos(min(1.0, b / a)))
        across = np.array([math.cos(lean), -math.sin(lean)])
        starts += [tuple(across * lift), tuple(-across * lift)]
    starts += [(0.2, 0.0), (-0.2, 0.0), (0.0, 0.2), (0.0, -0.2)]
    edges = _long_edges(rings[:1], 25.0 / max(1.0, size))
    found = camera.look(eye, rounds=rounds, known=card, edges=edges, starts=starts)
    above = (3.0 if not thick else float(thick)) - TOP.get(ref["kind"], 2.0)

    def matrix(tilt):
        if card is None:
            away = REFERENCES[ref["kind"]][2] / 2 / camera.circle_of(eye.on_table(outline, tilt))[1]
        else:
            away = camera._match(eye.on_table(card[0], tilt), card[1])[0]
        return np.diag([away - above, away - above, 1.0]) @ eye.matrix(tilt)

    def span(tilt):
        q = _apply(matrix(tilt), rings[0])
        return float((q.max(axis=0) - q.min(axis=0)).max())

    here = span(found["tilt"])
    doubt = math.sqrt(sum((span(found["tilt"] + step) - here) ** 2 for step in np.diag(found["spread"])))
    return matrix(found["tilt"]), found["degrees"], doubt + here * (0.04 if ref.get("faint") else 0.006)


def _long_edges(rings, pixel):
    """The long straight stretches of some contours: ``(end, end, how far its direction may be off)``."""
    from skimage import measure

    out = []
    for ring in rings:
        p = ring[:-1]
        size = float((p.max(axis=0) - p.min(axis=0)).max())
        start = int(np.argmax(np.linalg.norm(p - p.mean(axis=0), axis=1)))
        p = np.roll(p, -start, axis=0)
        poly = measure.approximate_polygon(np.vstack([p, p[:1]]), max(1.6, 0.006 * size))
        for a, b in zip(poly, poly[1:]):
            length = float(np.linalg.norm(b - a))
            if length < max(26.0, 0.16 * size) or length * pixel < 6:
                continue
            u = (b - a) / length
            t, side = (p - a) @ u, (p - a) @ np.array([-u[1], u[0]])
            q = p[(t > 0.1 * length) & (t < 0.9 * length) & (np.abs(side) < 3.0)]
            if len(q) < 12:
                continue
            centre = q.mean(axis=0)
            v = np.linalg.svd(q - centre, full_matrices=False)[2][0]
            v = v if v @ u > 0 else -v
            rest = float(np.std((q - centre) @ np.array([-v[1], v[0]])))
            out.append((centre - v * length * 0.4, centre + v * length * 0.4, math.radians(0.12) + (0.35 + rest) / length))
    return out


def _coin_edge(lab, guess):
    """The ellipse of a coin by the edges that go all round it. The outermost one is its rim; its side and its shadow only go half round and are left
    out. A coin of two metals has another circle in the middle, with no shadow near: it says the shape, and the rim is looked for with it."""
    from scipy import ndimage

    r = math.sqrt(guess["a"] * guess["b"])
    cx, cy = guess["centre"]
    half = int(r * 1.45) + 4
    x0, y0 = max(0, int(cx) - half), max(0, int(cy) - half)
    piece = lab[y0:int(cy) + half, x0:int(cx) + half].astype(np.float32)
    speed = [ndimage.gaussian_gradient_magnitude(piece[..., i], 1.0) ** 2 for i in range(3)]
    fine, colour = np.sqrt(sum(speed)), np.sqrt(speed[1] + speed[2])
    middle = np.array([cx - x0, cy - y0])
    core = _ring_round(colour, middle, r, 0.56, 0.84, 2.0)
    if core is not None:
        ring, share = core
        inside, outside = [np.median(ndimage.map_coordinates(piece[..., 2], [middle[1] + (ring[:, 1]) * k, middle[0] + (ring[:, 0]) * k], order=1)) for k in (0.88, 1.12)]
        if share > 0.8 and abs(inside - outside) > 6:
            sizes = np.linspace(1.26, 1.54, 141)
            centre = ring.mean(axis=0)
            spots = middle + centre + (ring - centre)[None] * sizes[:, None, None]
            lines = ndimage.map_coordinates(fine, [spots[..., 1], spots[..., 0]], order=1, mode="nearest")
            worth = np.sort(np.minimum(lines, 25.0), axis=1)[:, len(ring) // 3:].mean(axis=1)      # a third of the rim may be lost on a table of its colour
            peaks = [i for i in range(1, len(sizes) - 1) if worth[i] >= worth[i - 1] and worth[i] > worth[i + 1]]
            if peaks:
                best = max(peaks, key=lambda i: worth[i])
                best = max(i for i in peaks if worth[i] >= 0.5 * worth[best] and sizes[i] < 1.07 * sizes[best])      # the rim, and not the line inside of it
                faint = bool(worth[best] < 6.0)                          # a silver coin on white paper: its size is less sure
                ring = _snug(fine, middle, centre + (ring - centre) * sizes[best])
                _area, centre, a, b, lean = _moments(guess["centre"] + ring)
                return {**guess, "centre": centre, "a": a, "b": b, "lean": lean, "faint": faint}
    rim = _ring_round(fine, middle, r, 0.78, 1.2, 1.2)
    if rim is None:
        return None
    _area, centre, a, b, lean = _moments(guess["centre"] + rim[0])
    return {**guess, "centre": centre, "a": a, "b": b, "lean": lean}


def _snug(fine, middle, ring):
    """A ring that is almost on an edge, taken to it: where the edge is clear it leads, and elsewhere the ring keeps its shape."""
    from scipy import ndimage

    turns = np.linspace(0, 2 * math.pi, len(ring), endpoint=False)
    basis = np.column_stack([np.ones_like(turns), np.cos(turns), np.sin(turns), np.cos(2 * turns), np.sin(2 * turns)])
    steps = np.linspace(0.97, 1.035, 53)
    centre = ring.mean(axis=0)
    spots = middle + centre + (ring - centre)[:, None] * steps[None, :, None]
    lines = ndimage.map_coordinates(fine, [spots[..., 1], spots[..., 0]], order=1, mode="nearest")
    clear = lines.max(axis=1)
    found, trust = steps[lines.argmax(axis=1)] - 1, np.minimum(1.0, clear / max(1.0, float(np.median(clear))))
    off = np.zeros(len(turns))
    for _ in range(12):
        weight = trust / (1 + ((found - off) / 0.006) ** 2)
        a = basis * weight[:, None]
        off = basis @ np.linalg.solve(basis.T @ a + np.diag([0.5, 4, 4, 8, 8]), a.T @ found)
    return centre + (ring - centre) * (1 + off)[:, None]


def _ring_round(fine, middle, r, low, high, least):
    """The outermost ellipse that lies on an edge all the way round, between two sizes of a circle of radius ``r``: its points from the middle, and
    the share of the way that has the edge."""
    from scipy import ndimage

    turns = np.linspace(0, 2 * math.pi, 180, endpoint=False)
    circle = np.column_stack([np.cos(turns), np.sin(turns)])
    reach = np.linspace(low, high, int(max(40, (high - low) * r * 3)))
    lines = ndimage.map_coordinates(fine, [middle[1] + np.outer(circle[:, 1], reach) * r, middle[0] + np.outer(circle[:, 0], reach) * r], order=1, mode="nearest")
    inner = lines[:, 1:-1]
    peaks = (inner >= lines[:, :-2]) & (inner > lines[:, 2:]) & (inner > np.maximum(least, 0.16 * lines.max(axis=1, keepdims=True)))
    if peaks.any(axis=1).mean() < 0.7:
        return None
    spots, force = np.full((len(turns), 7), np.inf), np.zeros((len(turns), 7))
    for i in range(len(turns)):
        own = np.flatnonzero(peaks[i])[-7:]
        spots[i, :len(own)], force[i, :len(own)] = reach[1 + own], inner[i, own]
    force = np.minimum(1.0, force / max(1.0, float(np.median(force.max(axis=1)))))      # the edge of a shadow is soft
    rays = np.arange(len(turns))
    basis = np.column_stack([np.ones_like(turns), np.cos(turns), np.sin(turns), np.cos(2 * turns), np.sin(2 * turns)])
    near, dice, tries = 1.3 / r, np.random.default_rng(7), []
    for _ in range(900):
        rows = (np.arange(5) * 36 + dice.integers(0, 36, 5)) % 180
        many = np.isfinite(spots[rows]).sum(axis=1)
        if not many.all():
            continue
        try:
            x = np.linalg.solve(basis[rows], spots[rows, dice.integers(0, many)])
        except np.linalg.LinAlgError:
            continue
        if math.hypot(x[3], x[4]) > 0.08 * x[0] or math.hypot(x[1], x[2]) > 0.12:
            continue
        tries.append((float((force * (np.abs(spots - (basis @ x)[:, None]) < near)).max(axis=1).sum()), x[0], x))
    if not tries:
        return None
    most = max(t[0] for t in tries)
    if most < 80:
        return None
    x = max((t for t in tries if t[0] >= 0.94 * most), key=lambda t: t[1] + 0.002 * t[0])[2]
    for _ in range(4):
        off = np.abs(spots - (basis @ x)[:, None])
        own = off.argmin(axis=1)
        good = off[rays, own] < near
        x = np.linalg.lstsq(basis[good], spots[rays, own][good], rcond=None)[0]
    return circle * (basis @ x)[:, None] * r, float(good.mean())


def _settle_on_edge(ring, grad, reach=5.0):
    """A contour moved to where the colour changes fastest, a few pixels at most and together with its neighbours."""
    from scipy import ndimage

    p = ring[:-1]
    if len(p) < 24:
        return ring
    t = np.roll(p, -3, axis=0) - np.roll(p, 3, axis=0)
    n = np.column_stack([t[:, 1], -t[:, 0]]) / np.maximum(1e-6, np.linalg.norm(t, axis=1))[:, None]
    steps = np.linspace(-reach, reach, 41)
    lines = ndimage.map_coordinates(grad, [p[:, 1][:, None] + n[:, 1][:, None] * steps, p[:, 0][:, None] + n[:, 0][:, None] * steps], order=1, mode="nearest")
    power = (lines / np.maximum(1e-6, lines.max(axis=1, keepdims=True))) ** 6
    shift = (power * steps).sum(axis=1) / power.sum(axis=1)
    shift = ndimage.gaussian_filter1d(ndimage.median_filter(shift, size=15, mode="wrap"), 2.0, mode="wrap")
    p = p + n * shift[:, None]
    return np.vstack([p, p[:1]])


def _quad(points):
    """The four corners of the best quadrilateral around some contour points, or None."""
    from skimage import measure

    hull = measure.approximate_polygon(points, 0.02 * (points.max(axis=0) - points.min(axis=0)).max())
    hull = hull[:-1] if np.allclose(hull[0], hull[-1]) else hull
    if len(hull) < 4:
        return None
    if len(hull) > 4:                                                    # rounded corners: keep the four longest sides and cross them
        sides = [(np.linalg.norm(hull[(i + 1) % len(hull)] - hull[i]), i) for i in range(len(hull))]
        keep = sorted(i for _d, i in sorted(sides, reverse=True)[:4])
        corners = []
        for a, b in zip(keep, keep[1:] + keep[:1]):
            cross = _cross(hull[a], hull[(a + 1) % len(hull)], hull[b], hull[(b + 1) % len(hull)])
            if cross is None:
                return None
            corners.append(cross)
        hull = np.array(corners)
    return hull


def _cross(p, q, r, s):
    d1, d2 = q - p, s - r
    det = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(det) < 1e-9 * (np.linalg.norm(d1) * np.linalg.norm(d2) + 1e-9):
        return None
    t = ((r[0] - p[0]) * d2[1] - (r[1] - p[1]) * d2[0]) / det
    return p + t * d1


def _homography(src, dst):
    rows = []
    for (x, y), (u, v) in zip(src, dst):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y, -u], [0, 0, 0, x, y, 1, -v * x, -v * y, -v]]
    return np.linalg.svd(np.array(rows, float))[2][-1].reshape(3, 3)


def _apply(h, points):
    q = np.column_stack([points, np.ones(len(points))]) @ h.T
    return q[:, :2] / q[:, 2:]


# ---------------------------------------------------------------------------------------------------- the outline
def tidy(points, tolerance=0.4, square=True, turn=True):
    """A contour in millimetres as a drawing: straight edges, corners with a radius. Returns ``[[x, y, r]...]`` and the angle it was turned."""
    from skimage import measure

    p = np.asarray(points, float)
    if np.allclose(p[0], p[-1]):
        p = p[:-1]
    size = (p.max(axis=0) - p.min(axis=0)).max()
    # start in the middle of the longest straight run, so that no edge is cut in two
    rough = measure.approximate_polygon(np.vstack([p, p[:1]]), tolerance * 1.5)[:-1]
    lengths = np.linalg.norm(np.roll(rough, -1, axis=0) - rough, axis=1)
    i = int(np.argmax(lengths))
    start = (rough[i] + rough[(i + 1) % len(rough)]) / 2
    p = np.roll(p, -int(np.argmin(np.linalg.norm(p - start, axis=1))), axis=0)
    angle = 0.0
    if square and turn:                                                  # the way most of the edge length points, modulo 90 degrees
        d = np.roll(rough, -1, axis=0) - rough
        theta, weight = np.arctan2(d[:, 1], d[:, 0]) * 4, np.linalg.norm(d, axis=1) ** 2
        angle = math.atan2((np.sin(theta) * weight).sum(), (np.cos(theta) * weight).sum()) / 4
        c, s = math.cos(-angle), math.sin(-angle)
        p = p @ np.array([[c, -s], [s, c]]).T
    poly = measure.approximate_polygon(np.vstack([p, p[:1]]), tolerance)[:-1]
    if len(poly) > 3:                                                    # the place where it was cut open is not a corner
        a, b = poly[0] - poly[-1], poly[1] - poly[0]
        if abs(math.atan2(a[0] * b[1] - a[1] * b[0], a @ b)) < math.radians(9):
            poly = poly[1:]
    n = len(poly)
    if n < 3:
        return [[float(a), float(b), 0.0] for a, b in poly], angle
    d = np.roll(poly, -1, axis=0) - poly
    length = np.linalg.norm(d, axis=1)
    long_ = length > max(6 * tolerance, 0.055 * size)
    if long_.sum() < 2:                                                  # all curve
        fine = measure.approximate_polygon(np.vstack([p, p[:1]]), tolerance * 0.35)[:-1]
        return [[float(a), float(b), 0.0] for a, b in fine], angle
    lines = []                                                           # each long edge, fitted to its own points and squared
    for i in np.nonzero(long_)[0]:
        a, b = poly[i], poly[(i + 1) % n]
        u = (b - a) / length[i]
        t = (p - a) @ u
        near = (t > 0.12 * length[i]) & (t < 0.88 * length[i]) & (np.abs((p - a) @ np.array([-u[1], u[0]])) < 2.5 * tolerance)
        q = p[near]
        if len(q) >= 5:
            centre = q.mean(axis=0)
            u2 = np.linalg.svd(q - centre)[2][0]
            u = u2 if u2 @ u > 0 else -u2
        else:
            centre = (a + b) / 2
        if square:
            turn_ = math.degrees(math.atan2(u[1], u[0]))
            snap = round(turn_ / 90) * 90 if abs(turn_ - round(turn_ / 90) * 90) < 3.0 else round(turn_ / 45) * 45 if abs(turn_ - round(turn_ / 45) * 45) < 1.2 else turn_
            u = np.array([math.cos(math.radians(snap)), math.sin(math.radians(snap))])
        lines.append((i, i, centre, u, a, b))
    lines = _one_edge(lines, n, 2.2 * tolerance)
    out = []
    for (_i, i, c1, u1, _a1, b1), (j, _j, c2, u2, a2, _b2) in zip(lines, lines[1:] + lines[:1]):
        between = [poly[(i + 1 + q) % n] for q in range((j - i - 1) % n + 1)]        # from the end of one edge to the start of the next
        turn_ = math.atan2(u1[0] * u2[1] - u1[1] * u2[0], u1 @ u2)
        cross = _cross(c1, c1 + u1, c2, c2 + u2)
        gap = np.linalg.norm(a2 - b1)
        bends = _bends(between, u1, u2)
        if cross is not None and math.radians(12) < abs(turn_) < math.radians(168) and bends and np.linalg.norm(cross - (b1 + a2) / 2) < 1.6 * gap + 4 * tolerance:
            back = (np.linalg.norm(cross - b1) + np.linalg.norm(cross - a2)) / 2
            r = back / math.tan(abs(turn_) / 2) if gap > 2.0 * tolerance else 0.0
            # the chord cuts a little of the arc: the corner that is really there says how much
            tip = min(np.linalg.norm(p - cross, axis=1))
            r = max(0.0, tip / max(1e-6, 1 / math.cos(abs(turn_) / 2) - 1)) if tip > 0.35 * tolerance else 0.0
            r = min(r, 1.25 * back / math.tan(abs(turn_) / 2) if gap > tolerance else r)
            out.append([float(cross[0]), float(cross[1]), float(r) if r > tolerance else 0.0])
        else:                                                            # a round end or a curve: its own points, drawn fine
            start, end = c1 + u1 * ((b1 - c1) @ u1), c2 + u2 * ((a2 - c2) @ u2)
            k0, k1 = int(np.argmin(np.linalg.norm(p - b1, axis=1))), int(np.argmin(np.linalg.norm(p - a2, axis=1)))
            run = p[k0:k1 + 1] if k1 >= k0 else np.vstack([p[k0:], p[:k1 + 1]])
            fine = measure.approximate_polygon(run, tolerance * 0.3) if len(run) > 3 else run
            out.append([float(start[0]), float(start[1]), 0.0])
            out += [[float(a), float(b), 0.0] for a, b in fine[1:-1]]
            out.append([float(end[0]), float(end[1]), 0.0])
    return _plain_corners([q for i, q in enumerate(out) if math.dist(q[:2], out[i - 1][:2]) > 0.25], square), angle


def _one_edge(lines, n, reach):
    """Edges one after another that go the same way and almost on top of each other are one, a little bent by the lens."""
    k = 0
    while len(lines) > 3 and k < len(lines):
        (i0, i1, c1, u1, a1, b1), (j0, j1, c2, u2, a2, b2) = lines[k], lines[(k + 1) % len(lines)]
        if (i1 + 1) % n == j0 and u1 @ u2 > 0.9995 and abs((c2 - c1) @ np.array([-u1[1], u1[0]])) < reach:
            l1, l2 = np.linalg.norm(b1 - a1), np.linalg.norm(b2 - a2)
            lines[k] = (i0, j1, (c1 * l1 + c2 * l2) / (l1 + l2), u1, a1, b2)
            lines.pop((k + 1) % len(lines))
            k = max(0, k - 1)
        else:
            k += 1
    return lines


def _plain_corners(pts, square):
    """Corners that say something: the ones that do not turn go, and radii that are the same to the eye become the same."""
    kept = []
    for i, p in enumerate(pts):
        a, b = np.subtract(p[:2], pts[i - 1][:2]), np.subtract(pts[(i + 1) % len(pts)][:2], p[:2])
        turned = abs(math.atan2(a[0] * b[1] - a[1] * b[0], a @ b))
        if p[2] > 0 or turned > math.radians(2.5 if square else 0.5) or len(pts) <= 4:
            kept.append(list(p))
    radii = sorted(p[2] for p in kept if p[2] > 0)
    groups = []
    for r in radii:
        if groups and r < 1.16 * groups[-1][0] + 0.1:
            groups[-1].append(r)
        else:
            groups.append([r])
    for p in kept:
        own = next((g for g in groups if p[2] in g), None)
        if own and len(own) > 1:
            p[2] = round(sum(own) / len(own), 1)
    return kept


def _bends(between, u1, u2):
    """Whether the points from one edge to the next turn always to the same side."""
    if len(between) < 3:
        return True
    d = [np.asarray(b) - np.asarray(a) for a, b in zip(between, between[1:])]
    d = [u1, *[q / max(1e-9, np.linalg.norm(q)) for q in d], u2]
    turns = [a[0] * b[1] - a[1] * b[0] for a, b in zip(d, d[1:])]
    return all(t > -0.12 for t in turns) or all(t < 0.12 for t in turns)


def _ring_of(mask, offset=(0, 0)):
    """The outer contour and the inner ones of a mask, in pixels ``(x, y)`` with a fraction."""
    from scipy import ndimage
    from skimage import measure

    padded = np.pad(mask.astype(float), 3)
    rings = measure.find_contours(ndimage.gaussian_filter(padded, 1.0), 0.5)
    rings = [r[:, ::-1] - 3 + np.array(offset) for r in rings if len(r) > 12 and np.allclose(r[0], r[-1])]
    areas = [0.5 * abs(float(np.sum(r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1]))) for r in rings]
    order = np.argsort(areas)[::-1]
    return [rings[i] for i in order], [areas[i] for i in order]


def _round_hole(q):
    """The circle of most of a contour, its radius and the share of the contour that is on it. A shadow may have taken a bite of the rest."""
    weight = np.ones(len(q))
    for _ in range(8):
        a = np.column_stack([2 * q, np.ones(len(q))])
        x = np.linalg.lstsq(a * weight[:, None], (q ** 2).sum(axis=1) * weight, rcond=None)[0]
        centre, r = x[:2], math.sqrt(max(1e-9, x[2] + x[0] ** 2 + x[1] ** 2))
        off = np.abs(np.linalg.norm(q - centre, axis=1) - r)
        weight = np.sqrt(1 / (1 + (off / max(0.06, 0.03 * r)) ** 2))
    return centre, r, float((off < max(0.24, 0.085 * r)).mean())


def _shape(rings, tolerance, square=True):
    """The contours in millimetres (y up) as the ``shape`` of the outline recipe, centred."""
    outer, angle = tidy(rings[0], tolerance, square)
    c, s = math.cos(-angle), math.sin(-angle)
    turn_ = np.array([[c, -s], [s, c]])
    xs, ys = [q[0] for q in outer], [q[1] for q in outer]
    ox, oy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    shape = {"outer": [[round(q[0] - ox, 2), round(q[1] - oy, 2), round(q[2], 2)] for q in outer], "inner": [], "holes": []}
    for ring in rings[1:]:
        q = ring[:-1] @ turn_.T
        area = 0.5 * abs(float(np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])))
        if area < 1.2:
            continue
        centre, r, share = _round_hole(q)
        if share > 0.62:
            shape["holes"].append({"x": round(float(centre[0] - ox), 2), "y": round(float(centre[1] - oy), 2), "d": round(2 * r, 2)})
        elif area > 6:
            inner, _ = tidy(q, tolerance, square, turn=False)
            if len(inner) >= 3:
                shape["inner"].append([[round(a - ox, 2), round(b - oy, 2), round(e, 2)] for a, b, e in inner])
    return shape, float(angle)


# ---------------------------------------------------------------------------------------------------- the photograph of a part
def measure_part(data: bytes, reference="auto", points=None, known_mm=None, level=0.0, pick=None, thick=None) -> dict:
    """The outline of the part that lies next to a reference. ``points`` and ``known_mm``: two marks of a ruler, as shares of the picture (0..1).
    ``pick``: a place of the picture that is on the part. ``thick``: how thick it is, since its upper face is that much nearer to the camera."""
    from skimage import color

    picture = open_picture(data)
    rgb = np.asarray(picture)
    h, w = rgb.shape[:2]
    if reference not in REFERENCES and reference != "auto":
        raise PhotoError("No conozco esa referencia", "That reference is not known")
    sheet = None
    if reference == "a4":
        sheet = _find_sheet(rgb)
        if sheet is None:
            raise PhotoError("No encuentro las cuatro esquinas de la hoja", "The four corners of the sheet are not in the picture")
        side = 5.0                                                       # pixels per millimetre of the flattened sheet
        size = (297 * side, 210 * side)
        flat = _homography(sheet, [(0, 0), (size[0], 0), size, (0, size[1])])
        rgb = _warp(rgb, flat, size)
        h, w = rgb.shape[:2]
    lab = color.rgb2lab(rgb)
    mask, grad = _foreground(lab, level), _edges(lab)
    found = [r for r in _regions(mask) if not r["border"]]
    if not found:
        raise PhotoError("No distingo la pieza del fondo. Ponla sobre un papel liso que contraste", "The part does not stand out. Put it on plain paper that contrasts")
    ref, to_mm, error = None, None, 0.0
    if reference == "a4":
        to_mm = np.diag([1 / side, 1 / side, 1.0])
        error = 0.3
    elif reference == "points":
        if not points or len(points) != 2 or not known_mm:
            raise PhotoError("Marca dos puntos de la regla y di cuánto hay entre ellos", "Mark two points of the ruler and say how far apart they are")
        a, b = [np.array([q[0] * w, q[1] * h]) for q in points]
        scale = float(known_mm) / max(1.0, float(np.linalg.norm(a - b)))
        to_mm, error = np.diag([scale, scale, 1.0]), 0.01 * float(known_mm)
    else:
        ref = _find_reference(lab, grad, found, reference) or _find_faint(lab, grad, found, reference, level)
        if ref is None:
            raise PhotoError("No encuentro la moneda ni la tarjeta. Márcalas en la foto, o usa dos puntos de una regla", "The coin or the card is not there. Mark it, or use two points of a ruler")
        to_mm, error, reference = ref["matrix"], ref["error"], ref["kind"]
    parts = [r for r in found if ref is None or r is not ref["found"] and not _inside(r["region"], *ref["centre"])]
    if reference == "points":
        parts = [r for r in parts if not any(_inside(r["region"], q[0] * w, q[1] * h) for q in points)] or parts
    if pick is not None:
        parts = [r for r in parts if _inside(r["region"], pick[0] * w, pick[1] * h)] or parts
    if not parts:
        raise PhotoError("Veo la referencia, pero no la pieza", "The reference is there, but not the part")
    region = parts[0]["region"]
    y0, x0, _y1, _x1 = region.bbox
    rings = _face(lab, region) if level == 0 else None
    if rings is None:
        rings, _areas = _ring_of(region.image, (x0, y0))
        rings = [_settle_on_edge(r, grad) for r in rings]
    seen = _from_where(data, w, h, ref, rings, thick) if ref is not None else None
    if seen is not None:
        to_mm, ref["tilt"], error = seen
    mm = [_apply(to_mm, r) * [1, -1] for r in rings]
    span = (mm[0].max(axis=0) - mm[0].min(axis=0)).max()
    pixel = float(np.linalg.norm(_apply(to_mm, np.array([[w / 2, h / 2], [w / 2 + 1, h / 2]]))[1] - _apply(to_mm, np.array([[w / 2, h / 2]]))[0]))
    shape, angle = _shape(mm, max(0.3, 1.6 * pixel, 0.004 * span))
    wide, tall = size_of(shape)
    shape = scaled(shape, max(0.1, round(wide, 1)) / wide, max(0.1, round(tall, 1)) / tall)
    centre = region.centroid
    far = 0.0 if ref is None else float(np.linalg.norm(np.array([centre[1], centre[0]]) - ref["centre"]))
    doubt = max(0.2, pixel) + (error if seen is not None or ref is None else ref["tilt"] * far * pixel * 0.0035) + (0.004 * span if ref is not None else 0.0)
    return {"shape": shape, "size_mm": [round(v, 1) for v in size_of(shape)], "doubt_mm": round(float(doubt), 1), "reference": reference, "tilt_deg": round(ref["tilt"], 1) if ref else 0.0, "pixel_mm": round(pixel, 3), "turned_deg": round(math.degrees(angle), 1),
            "picture": {"width": w, "height": h}, "contour": [[round(float(a) / w, 4), round(float(b) / h, 4)] for a, b in rings[0][:: max(1, len(rings[0]) // 240)]],
            "holes_px": [[[round(float(a) / w, 4), round(float(b) / h, 4)] for a, b in r[:: max(1, len(r) // 60)]] for r in rings[1:] if len(r) > 20], "reference_px": [[round(float(a) / w, 4), round(float(b) / h, 4)] for a, b in ref["outline"]] if ref else None, "sheet": sheet is not None}


def _inside(region, x, y):
    y0, x0, y1, x1 = region.bbox
    return x0 <= x < x1 and y0 <= y < y1 and bool(region.image_filled[int(y) - y0, int(x) - x0])


def _whole_coin(lab, grad, coin):
    """The coin round what stood out: on a white table the silver ring of a two euro coin is lost, and only its gold middle is seen."""
    turns = np.linspace(0, 2 * math.pi, 180, endpoint=False)
    circle = np.column_stack([np.cos(turns), np.sin(turns)]) * coin["b"]
    h, w = grad.shape

    def ringed(scale):
        spots = np.rint(coin["centre"] + circle * scale).astype(int)
        inside = (spots[:, 0] >= 0) & (spots[:, 0] < w) & (spots[:, 1] >= 0) & (spots[:, 1] < h)
        return np.median(grad[spots[inside, 1], spots[inside, 0]]) if inside.mean() > 0.9 else 0.0

    y, x = [int(round(v)) for v in coin["centre"][::-1]]
    r = max(2, int(coin["b"] * 0.5))
    gold = float(np.median(lab[max(0, y - r):y + r, max(0, x - r):x + r, 2]))
    scales = np.arange(1.24, 1.5, 0.02)
    edge = np.array([ringed(s) for s in scales])
    at, quiet = int(edge.argmax()), ringed(1.7) + 0.3
    if gold > 14 and edge[at] > 2.5 * quiet and edge[at] > 2.0 * np.median(edge):
        return {**coin, "a": coin["a"] * scales[at], "b": coin["b"] * scales[at]}
    return coin


def _which_coin(lab, coin):
    """The euro coin by its metals: gold round silver is one euro, silver round gold is two, copper is five cents. Any light tints both alike."""
    h, w = lab.shape[:2]
    yy, xx = np.mgrid[max(0, int(coin["centre"][1] - coin["a"])):min(h, int(coin["centre"][1] + coin["a"]) + 1), max(0, int(coin["centre"][0] - coin["a"])):min(w, int(coin["centre"][0] + coin["a"]) + 1)]
    far = np.hypot(xx - coin["centre"][0], yy - coin["centre"][1]) / max(1.0, coin["b"])
    core, ring = lab[yy[far < 0.55], xx[far < 0.55]], lab[yy[(far > 0.8) & (far < 0.93)], xx[(far > 0.8) & (far < 0.93)]]
    if len(core) < 20 or len(ring) < 20:
        return "coin_1eur"
    gold = float(np.median(ring[:, 2]) - np.median(core[:, 2]))
    if abs(gold) > 5:
        return "coin_1eur" if gold > 0 else "coin_2eur"
    dull = np.vstack([core, ring])
    dull = dull[dull[:, 0] < 88] if (dull[:, 0] < 88).sum() > 40 else dull                 # where the light burns there is no colour left
    a, b = float(np.median(dull[:, 1])), float(np.median(dull[:, 2]))
    return "coin_5c" if b > 10 and a > 0.42 * b else "coin_50c" if b > 14 else "coin_1eur"


def _find_reference(lab, grad, found, wanted):
    """The coin or the card among what lies on the table, and the matrix that takes pixels to millimetres."""
    if wanted in ("auto",) or wanted.startswith("coin"):
        coins = [r for r in found if r["round"] and not (len(found) > 1 and _holed(lab, r))]
        if coins:
            # the roundest and fullest; between two, the smaller one is the coin more often than not
            found_one = min(coins, key=lambda r: (1 - r["b"] / r["a"]) * 2 + abs(1 - r["full"]) * 8 + r["area"] / found[0]["area"] * 0.05)
            best = _rim(grad, _whole_coin(lab, grad, found_one))
            best = _coin_edge(lab, best) or best
            kind = wanted if wanted != "auto" else _which_coin(lab, best)
            size = REFERENCES[kind][2]
            along = np.array([math.sin(best["lean"]), math.cos(best["lean"])])     # (x, y) of the long axis
            across = np.array([-along[1], along[0]])
            stretch = best["a"] / best["b"]
            scale = size / (2 * best["a"])
            m = scale * (np.outer(along, along) + stretch * np.outer(across, across))
            centre = best["centre"]
            t = np.linspace(0, 2 * math.pi, 49)
            ring = centre + np.outer(np.cos(t) * best["a"], along) + np.outer(np.sin(t) * best["b"], across)
            matrix = np.eye(3)
            matrix[:2, :2] = m
            matrix[:2, 2] = -m @ centre
            return {"found": found_one, "matrix": matrix, "centre": centre, "tilt": math.degrees(math.acos(min(1.0, best["b"] / best["a"]))), "error": 0.0, "kind": kind, "outline": ring, "faint": best.get("faint", False)}
    if wanted in ("auto", "card"):
        for r in found:
            y0, x0, _, _ = r["region"].bbox
            rings, _ = _ring_of(r["region"].image_filled, (x0, y0))
            corners = _quad(rings[0]) if rings else None
            if corners is None or r["region"].solidity < 0.95:
                continue
            sides = [np.linalg.norm(corners[(i + 1) % 4] - corners[i]) for i in range(4)]
            if sides[0] + sides[2] < sides[1] + sides[3]:
                corners, sides = np.roll(corners, -1, axis=0), sides[1:] + sides[:1]
            ratio = (sides[0] + sides[2]) / max(1e-6, sides[1] + sides[3])
            if not 1.35 < ratio < 1.85:
                continue
            a, b = REFERENCES["card"][2]
            target = [(0, 0), (a, 0), (a, b), (0, b)]
            if _signed(corners) < 0:                                     # keep the hand: no mirror
                target = [(0, b), (a, b), (a, 0), (0, 0)]
            matrix = _homography(corners, target)
            matrix = matrix / matrix[2, 2]
            tilt = math.degrees(math.acos(min(1.0, min(ratio / (a / b), (a / b) / ratio))))
            return {"found": r, "matrix": matrix, "centre": corners.mean(axis=0), "tilt": tilt * 0.4, "error": 0.0, "kind": "card", "outline": np.vstack([corners, corners[:1]]), "known": (corners, np.array(target, float))}
    return None


def _find_faint(lab, grad, found, wanted, level):
    """A coin or a card almost of the colour of the table: looked for with a finer eye, and at last by its round edge."""
    for more in (0.45, 0.9):
        if level < more:
            ref = _find_reference(lab, grad, [r for r in _regions(_foreground(lab, more)) if not r["border"]], wanted)
            if ref is not None:
                return ref
    if wanted == "card":
        return None
    from skimage import feature, transform

    h, w = grad.shape
    step = max(1, round(max(h, w) / 520))
    small = lab[::step, ::step, 0]
    edges = feature.canny(small, sigma=1.6, low_threshold=0.6, high_threshold=1.6)
    for r in found:                                                      # the holes and the corners of the part are round too
        y0, x0, y1, x1 = [int(v / step) for v in r["region"].bbox]
        edges[max(0, y0 - 4):y1 + 5, max(0, x0 - 4):x1 + 5] = False
    radii = np.arange(max(8, int(0.022 * max(small.shape))), int(0.16 * max(small.shape)))
    votes, xs, ys, rs = transform.hough_circle_peaks(transform.hough_circle(edges, radii), radii, total_num_peaks=1)
    if not len(votes) or votes[0] < 0.42:
        return None
    guess = {"centre": np.array([xs[0] * step, ys[0] * step], float), "a": float(rs[0] * step), "b": float(rs[0] * step), "lean": 0.0, "round": True, "full": 1.0, "area": 1.0}
    return _find_reference(lab, grad, [guess], wanted)


def _holed(lab, r):
    """A round thing with round holes in it is the part, not the coin."""
    rings = _face(lab, r["region"]) if "region" in r else None
    return any(abs(m[0] / (math.pi * m[2] * m[3]) - 1) < 0.05 and 0.03 * r["a"] < m[2] < 0.5 * r["a"] for m in (_moments(q[:-1] if _signed(q[:-1]) > 0 else q[:-1][::-1]) for q in (rings or [])[1:]))


def _signed(p):
    return 0.5 * float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))


def _find_sheet(rgb):
    """The corners of a white sheet, clockwise from the top left, or None."""
    from scipy import ndimage
    from skimage import color, filters, measure

    lab = color.rgb2lab(rgb)
    light = ndimage.gaussian_filter(lab[..., 0], 3) - 0.8 * np.hypot(ndimage.gaussian_filter(lab[..., 1], 3), ndimage.gaussian_filter(lab[..., 2], 3))
    mask = light > filters.threshold_otsu(light)
    regions = sorted(measure.regionprops(measure.label(ndimage.binary_opening(mask, iterations=3))), key=lambda r: -r.area_filled)
    for r in regions[:2]:
        if r.area_filled < 0.15 * mask.size:
            break
        y0, x0, _, _ = r.bbox
        rings, _ = _ring_of(r.image_filled, (x0, y0))
        corners = _quad(rings[0]) if rings else None
        if corners is None:
            continue
        if _signed(corners) < 0:
            corners = corners[::-1]
        first = int(np.argmin(corners.sum(axis=1)))
        corners = np.roll(corners, -first, axis=0)
        if np.linalg.norm(corners[1] - corners[0]) < np.linalg.norm(corners[2] - corners[1]):    # upright: the long side goes across
            corners = np.roll(corners, 1, axis=0)
        return [tuple(c) for c in corners]
    return None


def _warp(rgb, matrix, size):
    from scipy import ndimage

    w, h = int(round(size[0])), int(round(size[1]))
    yy, xx = np.mgrid[0:h, 0:w]
    back = _apply(np.linalg.inv(matrix), np.column_stack([xx.ravel() + 0.0, yy.ravel() + 0.0]))
    out = np.stack([ndimage.map_coordinates(rgb[..., i].astype(float), [back[:, 1], back[:, 0]], order=1, mode="nearest").reshape(h, w) for i in range(3)], axis=-1)
    return np.clip(out, 0, 255).astype(np.uint8)


def size_of(shape):
    xs, ys = [p[0] for p in shape["outer"]], [p[1] for p in shape["outer"]]
    return max(xs) - min(xs), max(ys) - min(ys)


# ---------------------------------------------------------------------------------------------------- a sketch by hand
def measure_sketch(data: bytes, width_mm=60.0) -> dict:
    """The largest closed shape of a drawing, with its circles as holes. A drawing has no scale: ``width_mm`` is what it is supposed to measure."""
    from scipy import ndimage
    from skimage import color, filters, measure, morphology

    picture = open_picture(data)
    grey = color.rgb2gray(np.asarray(picture))
    h, w = grey.shape
    paper = ndimage.gaussian_filter(ndimage.grey_closing(grey, size=(31, 31)), 12)
    ink = np.clip(paper - ndimage.gaussian_filter(grey, 1.0), 0, 1)
    strokes = ink > max(0.09, 0.8 * filters.threshold_otsu(ink))
    label, many = ndimage.label(strokes)                                 # crumbs of the paper
    strokes = strokes & (np.bincount(label.ravel(), minlength=many + 1) > 0.00006 * h * w)[label]
    best = None
    for close in (2, 5, 9, 15, 22):                                      # hands leave gaps: close them little by little
        joined = _close(np.pad(strokes, 30), close)[30:-30, 30:-30]
        filled = ndimage.binary_fill_holes(joined)
        for r in sorted(measure.regionprops(measure.label(filled)), key=lambda q: -q.area)[:3]:
            y0, x0, y1, x1 = r.bbox
            empty = (r.image & ~joined[y0:y1, x0:x1]).sum()
            if r.area > 0.015 * h * w and empty > 0.45 * r.area and (y0 > 1 and x0 > 1 and y1 < h - 1 and x1 < w - 1):
                best = (r, joined, close)
                break
        if best:
            break
    if best is None:
        raise PhotoError("No encuentro un contorno cerrado en el dibujo", "There is no closed outline in the drawing")
    r, joined, close = best
    y0, x0, y1, x1 = r.bbox
    thin = float(np.median(ndimage.distance_transform_edt(strokes)[morphology.skeletonize(strokes)])) if strokes.any() else 1.0
    inside = r.image & ~joined[y0:y1, x0:x1]
    label = measure.label(inside)
    regions = measure.regionprops(label)
    body = max(regions, key=lambda q: q.area)
    solid = _grow(np.pad(body.image_filled, 8), max(1.0, thin))      # up to the middle of the line
    by, bx = body.bbox[0] + y0 - 8, body.bbox[1] + x0 - 8
    holes = np.zeros_like(solid)
    for q in regions:                                                    # closed shapes drawn inside
        if q is body or q.area < 0.0012 * body.area_filled:
            continue
        qy, qx = q.bbox[0] - body.bbox[0] + 8, q.bbox[1] - body.bbox[1] + 8
        ratio = q.axis_minor_length / max(1e-6, q.axis_major_length)
        if ratio > 0.78 and q.solidity > 0.9 or q.area > 0.02 * body.area_filled:
            grown = _grow(np.pad(q.image_filled, 6), max(1.0, thin))
            sy, sx = qy - 6, qx - 6
            if sy >= 0 and sx >= 0 and sy + grown.shape[0] <= holes.shape[0] and sx + grown.shape[1] <= holes.shape[1]:
                holes[sy:sy + grown.shape[0], sx:sx + grown.shape[1]] |= grown
    rings, _ = _ring_of(solid & ~holes, (bx, by))
    span = float((rings[0].max(axis=0) - rings[0].min(axis=0))[0])
    scale = width_mm / span
    mm = [q * scale * [1, -1] for q in rings]
    shape, _angle = _shape(mm, 0.022 * width_mm)
    got = size_of(shape)
    factor = width_mm / got[0] if got[0] else 1.0
    tall = got[1] * factor                                               # nobody draws a hand sketch to the hundredth
    shape = scaled(shape, factor, factor * max(0.5, round(tall * 2) / 2) / tall if tall else factor)
    return {"shape": shape, "size_mm": [round(v, 1) for v in size_of(shape)], "doubt_mm": None, "reference": "none", "picture": {"width": w, "height": h},
            "contour": [[round(float(a) / w, 4), round(float(b) / h, 4)] for a, b in rings[0][:: max(1, len(rings[0]) // 240)]], "holes_px": [[[round(float(a) / w, 4), round(float(b) / h, 4)] for a, b in q[:: max(1, len(q) // 60)]] for q in rings[1:]]}


def scaled(shape, fx, fy):
    f = min(fx, fy)
    return {"outer": [[round(x * fx, 2), round(y * fy, 2), round(r * f, 2)] for x, y, r in shape["outer"]], "inner": [[[round(x * fx, 2), round(y * fy, 2), round(r * f, 2)] for x, y, r in ring] for ring in shape.get("inner") or []],
            "holes": [{"x": round(q["x"] * fx, 2), "y": round(q["y"] * fy, 2), "d": round(q["d"] * f, 2)} for q in shape.get("holes") or []]}


# ---------------------------------------------------------------------------------------------------- what is missing
def _polygon(shape):
    """The outline as a polygon, with its corners drawn round."""
    from shapely.geometry import Polygon

    from .kit import _corner

    pts, out = shape["outer"], []
    for i, p in enumerate(pts):
        arc = _corner(pts[i - 1], p, pts[(i + 1) % len(pts)], p[2] if len(p) > 2 else 0.0)
        if arc is None:
            out.append((p[0], p[1]))
            continue
        a, m, b = (np.array(q) for q in arc)
        out += [tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * (2 * m - (a + b) / 2) + t ** 2 * b) for t in np.linspace(0, 1, 9)]
    return Polygon(out).buffer(0)


def _no_jogs(pts, reach):
    """Without the small steps where the copy and what was there do not meet to the tenth of a millimetre."""
    pts = [list(p) for p in pts]
    i = 0
    while len(pts) > 5 and i < len(pts):
        n = len(pts)
        z, a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        u, step, v = np.subtract(a[:2], z[:2]), np.subtract(b[:2], a[:2]), np.subtract(c[:2], b[:2])
        l1, l2 = np.linalg.norm(u), np.linalg.norm(v)
        if a[2] == b[2] == 0 and np.linalg.norm(step) < reach and min(l1, l2) > reach and u @ v / (l1 * l2) > 0.997:
            across = np.array([-u[1], u[0]]) / l1
            off = across * (step @ across)
            z[0], z[1] = np.add(z[:2], off * l2 / (l1 + l2))
            c[0], c[1] = np.subtract(c[:2], off * l1 / (l1 + l2))
            pts = [p for p in pts if p is not a and p is not b]
            i = 0
        else:
            i += 1
    return pts


def _by_length(whole, axis, long):
    """Where to put the mirror when the length of the whole part is known: half of it away from the good end, which is the straight one."""
    from shapely.geometry import box

    x0, y0, x1, y1 = whole.bounds
    ways = []
    for name, low, high in (("x", x0, x1), ("y", y0, y1)):
        if axis not in ("auto", name) or long < high - low - 0.5:
            continue
        slab = 0.06 * (high - low)
        ends = [whole.intersection(box(low, y0, low + slab, y1) if name == "x" else box(x0, low, x1, low + slab)).area, whole.intersection(box(high - slab, y0, high, y1) if name == "x" else box(x0, high - slab, x1, high)).area]
        # what is missing is on the side with less material, and along the way that lost more of it
        ways.append((abs(ends[0] - ends[1]) / max(ends), name, low + long / 2 if ends[0] >= ends[1] else high - long / 2, low, high))
    if not ways or max(ways)[0] < 0.08:
        raise PhotoError(f"Lo que queda ya mide más de {long:g} mm".replace(".", ","), f"What is left is already over {long:g} mm")
    _lost, name, at, low, high = max(ways)
    if not low + 0.02 * (high - low) < at < high - 0.02 * (high - low):
        raise PhotoError("No queda ni la mitad de la pieza, y no hay de dónde copiar el resto", "Less than half of the part is left, and there is nothing to copy the rest from")
    return name, at


def complete(shape, axis="auto", long=None) -> dict:
    """The part with its missing side copied from the good one. ``axis``: ``x`` mirrors left and right, ``y`` up and down, ``auto`` takes the one
    that agrees best with what is there. ``long``: what the whole part measured, for one that lost an end. Returns ``{shape, axis, agrees, added}``;
    ``added`` is the share of the part that is new."""
    from shapely import affinity

    whole = _polygon(shape)
    best = None
    if long:
        name, at = _by_length(whole, axis, float(long))
        half = affinity.scale(whole, -1, 1, origin=(at, 0)) if name == "x" else affinity.scale(whole, 1, -1, origin=(0, at))
        best = (1.0, whole.intersection(half).area / whole.union(half).area, name, at, whole.union(half))
    for name in () if best else ("x", "y") if axis == "auto" else (axis,):
        low, high = (whole.bounds[0], whole.bounds[2]) if name == "x" else (whole.bounds[1], whole.bounds[3])
        for at in [(low + high) / 2, *np.linspace(low + 0.3 * (high - low), high - 0.3 * (high - low), 81)]:
            other = affinity.scale(whole, -1, 1, origin=(at, 0)) if name == "x" else affinity.scale(whole, 1, -1, origin=(0, at))
            both, agree = whole.union(other), whole.intersection(other).area / whole.union(other).area
            score = agree + 0.02 * (at == (low + high) / 2)              # a part that keeps both ends is mirrored by its middle
            if best is None or score > best[0]:
                best = (score, agree, name, float(at), both)
    _score, agree, name, at, both = best
    if both.geom_type != "Polygon":
        both = max(both.geoms, key=lambda g: g.area)
    ring = np.array(both.exterior.coords)
    dense = [ring[0]]
    for a, b in zip(ring, ring[1:]):
        n = max(1, int(np.linalg.norm(b - a) / 0.25))
        dense += [a + (b - a) * (i + 1) / n for i in range(n)]
    size = max(both.bounds[2] - both.bounds[0], both.bounds[3] - both.bounds[1])
    outer, _ = tidy(np.array(dense), max(0.25, 0.004 * size), square=False)
    outer = _no_jogs(outer, max(1.0, 0.014 * size))

    def flipped(q):
        return {**q, "x": round(2 * at - q["x"], 2)} if name == "x" else {**q, "y": round(2 * at - q["y"], 2)}

    holes = list(shape.get("holes") or [])
    for q in list(holes):
        other = flipped(q)
        if all(math.hypot(other["x"] - p["x"], other["y"] - p["y"]) > 0.4 * (p["d"] + other["d"]) for p in holes):
            holes.append(other)
    inner = list(shape.get("inner") or [])
    for ring_ in list(inner):
        other = [[2 * at - p[0], p[1], p[2]] if name == "x" else [p[0], 2 * at - p[1], p[2]] for p in ring_][::-1]
        c = np.mean([p[:2] for p in other], axis=0)
        if all(np.linalg.norm(np.mean([p[:2] for p in q], axis=0) - c) > 1.5 for q in inner):
            inner.append(other)
    xs, ys = [q[0] for q in outer], [q[1] for q in outer]
    ox, oy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return {"shape": {"outer": [[round(q[0] - ox, 2), round(q[1] - oy, 2), round(q[2], 2)] for q in outer], "inner": [[[round(p[0] - ox, 2), round(p[1] - oy, 2), round(p[2], 2)] for p in q] for q in inner],
                      "holes": [{"x": round(q["x"] - ox, 2), "y": round(q["y"] - oy, 2), "d": q["d"]} for q in holes]}, "axis": name, "agrees": round(float(agree), 3), "added": round(1 - whole.area / max(1e-6, both.area), 3)}
