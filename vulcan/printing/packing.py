"""Which pieces fit on a bed, and where: shadows on a grid, turned and slid until they touch without overlapping.

Every shadow is thickened by half the gap, so two pieces side by side keep the whole gap between them. Collisions of all the
positions of a piece come from one convolution, so the real shape counts: an L keeps a small piece in its corner."""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field

import numpy as np
from scipy import fft, ndimage

from .shape import unpack_mask

GRID = 2.0                      # millimetres of the grid while planning
FINE = 1.0                      # and when a piece is moved by hand
GAP = 5.0
EDGE = 3.0
TURNS = (0, 90, 45, 135, 180, 270, 225, 315)


@functools.lru_cache(maxsize=4096)
def shadow(mask: str, pixel: float, turn: float, grow: float, grid: float = GRID) -> tuple[np.ndarray, float, float]:
    """The cells a piece takes once turned, thickened by ``grow`` mm, and the size in mm of the turned piece without it.

    The first row is the front of the bed. The array starts ``grow`` mm before the piece on both sides."""
    cells = unpack_mask(mask)[::-1]
    if turn % 360:
        quarter = turn % 90 == 0
        cells = np.rot90(cells, k=-int(turn // 90) % 4) if quarter else ndimage.rotate(cells.astype(np.uint8), -turn, reshape=True, order=0) > 0
        if not quarter:
            rows, cols = np.flatnonzero(cells.any(axis=1)), np.flatnonzero(cells.any(axis=0))
            cells = cells[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    deep, wide = cells.shape[0] * pixel, cells.shape[1] * pixel
    rows, cols = np.nonzero(cells)
    pad = math.ceil(grow / grid)
    out = np.zeros((math.ceil(deep / grid) + 2 * pad, math.ceil(wide / grid) + 2 * pad), dtype=bool)
    out[np.minimum((rows * pixel / grid).astype(int), out.shape[0] - 2 * pad - 1) + pad, np.minimum((cols * pixel / grid).astype(int), out.shape[1] - 2 * pad - 1) + pad] = True
    out |= ndimage.binary_closing(np.pad(out, 1), iterations=1)[1:-1, 1:-1]
    if pad:
        reach = np.hypot(*np.ogrid[-pad:pad + 1, -pad:pad + 1]) * grid <= grow + grid * 0.25
        out = ndimage.binary_dilation(out, structure=reach)
    return out, wide, deep


@functools.lru_cache(maxsize=4096)
def _wave(mask: str, pixel: float, turn: float, grow: float, grid: float, rows: int, cols: int) -> np.ndarray | None:
    cells, _, _ = shadow(mask, pixel, turn, grow, grid)
    if cells.shape[0] > rows or cells.shape[1] > cols:
        return None
    return np.conj(fft.rfft2(cells.astype(np.float32), (rows, cols)))


@dataclass(frozen=True)
class Outline:
    """The shape of a piece as the packer sees it. ``brim`` widens it; ``turns`` are the angles it may take."""

    mask: str
    pixel: float
    brim: float = 0.0
    turns: tuple[float, ...] = TURNS


@dataclass
class Bed:
    wide: float
    deep: float
    gap: float = GAP
    edge: float = EDGE
    round: bool = False
    blocked: tuple[tuple[float, float, float, float], ...] = ()     # x, y, wide, deep of what cannot be used
    grid: float = GRID
    taken: np.ndarray = field(init=False)

    def __post_init__(self):
        rows, cols = max(1, int(self.deep // self.grid)), max(1, int(self.wide // self.grid))
        cells = np.zeros((rows, cols), dtype=np.float32)
        half = self.gap / 2                          # the thickened shadow may stick out of the bed as far as the gap it carries
        keep = max(0.0, self.edge - half)
        y, x = np.ogrid[0.5:rows, 0.5:cols]
        if self.round:
            radius = min(self.wide, self.deep) / 2 - keep
            cells[np.hypot(x * self.grid - self.wide / 2, y * self.grid - self.deep / 2) > radius] = 1
        else:
            margin = int(round(keep / self.grid))
            if margin:
                cells[:margin], cells[-margin:], cells[:, :margin], cells[:, -margin:] = 1, 1, 1, 1
        for bx, by, bw, bd in self.blocked:
            cells[max(0, int((by - half) // self.grid)):math.ceil((by + bd + half) / self.grid), max(0, int((bx - half) // self.grid)):math.ceil((bx + bw + half) / self.grid)] = 1
        self.taken = cells

    def copy(self) -> "Bed":
        out = object.__new__(Bed)
        out.__dict__.update(self.__dict__)
        out.taken = self.taken.copy()
        return out

    def _grow(self, shape: Outline) -> float:
        return self.gap / 2 + shape.brim

    def place(self, shape: Outline, towards: str = "centre") -> tuple[float, float, float] | None:
        """The best free spot of a piece: ``(x, y, turn)`` of the corner of its turned box, or None. It stays taken."""
        for turns in (shape.turns[:2], shape.turns[2:]):             # the odd angles only when the plain ones find no room
            spot = self._place(shape, towards, turns) if turns else None
            if spot is not None:
                return spot
        return None

    def _place(self, shape: Outline, towards: str, turns: tuple[float, ...]) -> tuple[float, float, float] | None:
        rows, cols = self.taken.shape
        grow, best = self._grow(shape), None
        if shadow(shape.mask, shape.pixel, turns[0], grow, self.grid)[0].sum() > (self.taken < 0.5).sum():
            return None
        wave = fft.rfft2(self.taken)
        for turn in turns:
            other = _wave(shape.mask, shape.pixel, turn, grow, self.grid, rows, cols)
            if other is None:
                continue
            cells, wide, deep = shadow(shape.mask, shape.pixel, turn, grow, self.grid)
            free = fft.irfft2(wave * other, (rows, cols))[:rows - cells.shape[0] + 1, :cols - cells.shape[1] + 1] < 0.5
            if not free.any():
                continue
            ys, xs = np.nonzero(free)
            cx, cy = xs + cells.shape[1] / 2, ys + cells.shape[0] / 2
            if towards == "centre":
                cost = np.hypot(cx - cols / 2, cy - rows / 2) + 0.1 * max(cells.shape)
            else:                                    # from the front left corner, row by row: more fit when the bed is full
                cost = (ys + cells.shape[0]) * 3.0 + xs + cells.shape[1] + 0.02 * cells.sum() ** 0.5
            i = int(np.argmin(cost))
            if best is None or cost[i] < best[0] - 1e-6:
                best = (float(cost[i]), int(xs[i]), int(ys[i]), turn, cells)
        if best is None:
            return None
        _, col, row, turn, cells = best
        self.taken[row:row + cells.shape[0], col:col + cells.shape[1]] += cells
        pad = math.ceil(grow / self.grid)
        return ((col + pad) * self.grid, (row + pad) * self.grid, turn)

    def put(self, shape: Outline, x: float, y: float, turn: float) -> bool:
        """Mark a piece where it is; False when it falls on something or off the bed (it is marked as far as it fits)."""
        grow = self._grow(shape)
        cells, _, _ = shadow(shape.mask, shape.pixel, turn, grow, self.grid)
        pad = math.ceil(grow / self.grid)
        row, col = round(y / self.grid) - pad, round(x / self.grid) - pad
        top, left = max(0, -row), max(0, -col)
        part = cells[top:max(top, self.taken.shape[0] - row), left:max(left, self.taken.shape[1] - col)]
        outside = int(cells.sum() - part.sum())
        window = self.taken[max(0, row):max(0, row) + part.shape[0], max(0, col):max(0, col) + part.shape[1]]
        part = part[:window.shape[0], :window.shape[1]]
        clash = int(((window > 0.5) & part).sum())
        window += part
        return outside == 0 and clash <= max(1, int(0.004 * cells.sum()))


def box(shape: Outline, turn: float) -> tuple[float, float]:
    """The width and depth of a piece once turned."""
    _, wide, deep = shadow(shape.mask, shape.pixel, turn, 0.0)
    return round(wide, 2), round(deep, 2)


def pack(bed: Bed, shapes: list[Outline]) -> list[tuple[float, float, float] | None]:
    """A spot for each piece, the largest first; around the centre when all fit so, else from a corner."""
    order = sorted(range(len(shapes)), key=lambda i: -shadow(shapes[i].mask, shapes[i].pixel, 0, 0.0)[0].sum())
    best: list = []
    for towards in ("centre", "corner"):
        trial, found = bed.copy(), [None] * len(shapes)
        for i in order:
            found[i] = trial.place(shapes[i], towards)
        if all(found) or not best or sum(f is not None for f in found) > sum(f is not None for f in best):
            best = found
        if all(best):
            break
    return best


def centred(bed: Bed, shapes: list[Outline], spots: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """The same arrangement moved as one block to the middle of the bed, when nothing stands in the way."""
    if not spots:
        return spots
    sizes = [box(s, spot[2]) for s, spot in zip(shapes, spots)]
    left, front = min(x for x, _, _ in spots), min(y for _, y, _ in spots)
    right, back = max(x + w for (x, _, _), (w, _) in zip(spots, sizes)), max(y + d for (_, y, _), (_, d) in zip(spots, sizes))
    dx, dy = round((bed.wide - left - right) / 2 / bed.grid) * bed.grid, round((bed.deep - front - back) / 2 / bed.grid) * bed.grid
    for mx, my in ((dx, dy), (dx, 0.0), (0.0, dy)):
        moved = [(x + mx, y + my, t) for x, y, t in spots]
        trial = bed.copy()
        if all(trial.put(s, *spot) for s, spot in zip(shapes, moved)):
            return moved
    return spots


def clashes(bed: Bed, shapes: list[Outline], spots: list[tuple[float, float, float]]) -> list[int]:
    """The pieces that touch another, leave the bed or fall where nothing may be printed."""
    bad = set()
    alone = Bed(bed.wide, bed.deep, bed.gap, bed.edge, bed.round, bed.blocked, FINE)
    cells = []
    for i, (shape, (x, y, turn)) in enumerate(zip(shapes, spots)):
        own = alone.copy()
        if not own.put(shape, x, y, turn):
            bad.add(i)
        cells.append((own.taken - alone.taken) > 0.5)
    for i in range(len(cells)):
        for j in range(i):
            if (cells[i] & cells[j]).sum() > 0.01 * min(cells[i].sum(), cells[j].sum()) + 2:
                bad |= {i, j}
    return sorted(bad)
