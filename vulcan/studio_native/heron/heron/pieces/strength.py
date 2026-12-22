"""Where a part breaks and with how much weight: linear elasticity on a grid of cubes, with the shell and the infill as they are printed.

Every cube is an eight-node element with the bending modes that a plain one lacks, so a wall two cubes thick bends as it should. Cubes that the
surface only crosses count for the part they hold. The solver is conjugate gradients helped by the rigid motion of blocks of cubes, or
elimination when the part is a thin sheet."""
from __future__ import annotations

import math

import numpy as np
from scipy import ndimage, sparse
from scipy.linalg import cho_factor, cho_solve
from scipy.sparse.linalg import splu

G = 9.81
CORNERS = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]])
SIGNS = 2.0 * CORNERS - 1


def _elastic(nu):
    a, b, c = 1 - nu, nu, (1 - 2 * nu) / 2
    return np.array([[a, b, b, 0, 0, 0], [b, a, b, 0, 0, 0], [b, b, a, 0, 0, 0], [0, 0, 0, c, 0, 0], [0, 0, 0, 0, c, 0], [0, 0, 0, 0, 0, c]]) / ((1 + nu) * (1 - 2 * nu))


def _strain(grad):
    """The strain matrix of shape functions with these gradients (n, 3)."""
    out = np.zeros((6, 3 * len(grad)))
    for i, (x, y, z) in enumerate(grad):
        out[:, 3 * i:3 * i + 3] = [[x, 0, 0], [0, y, 0], [0, 0, z], [y, x, 0], [0, z, y], [z, 0, x]]
    return out


def _at(point, h):
    """Strain matrices of the eight corners and of the three bending modes at a point of the cube (-1..1)."""
    grad = np.array([[s[0] * (1 + s[1] * point[1]) * (1 + s[2] * point[2]), s[1] * (1 + s[0] * point[0]) * (1 + s[2] * point[2]), s[2] * (1 + s[0] * point[0]) * (1 + s[1] * point[1])] for s in SIGNS]) / 8 * (2 / h)
    bend = np.diag([-2 * point[0], -2 * point[1], -2 * point[2]]) * (2 / h)
    return _strain(grad), _strain(bend)


def element(h, nu=0.36):
    """Stiffness of a cube of side ``h`` and unit modulus, and the matrix that gives the stress at its corners."""
    d, g = _elastic(nu), 1 / math.sqrt(3)
    kuu, kua, kaa = np.zeros((24, 24)), np.zeros((24, 9)), np.zeros((9, 9))
    for s in SIGNS:
        b, m = _at(s * g, h)
        w = (h / 2) ** 3
        kuu += b.T @ d @ b * w
        kua += b.T @ d @ m * w
        kaa += m.T @ d @ m * w
    back = -np.linalg.solve(kaa, kua.T)
    stress = np.stack([d @ (b + m @ back) for b, m in (_at(s, h) for s in SIGNS)])
    return kuu + kua @ back, stress                                       # (24, 24), (8, 6, 24)


def fill(v, f, h):
    """How much of every cube of a grid is inside a closed mesh (0..1), and the corner of the grid. Slices by the solid kernel, painted fine."""
    import manifold3d
    from PIL import Image, ImageDraw

    low, high = v.min(axis=0), v.max(axis=0)
    n = np.maximum(1, np.ceil((high - low) / h - 1e-6).astype(int))
    origin = (low + high) / 2 - n * h / 2
    solid = manifold3d.Manifold(manifold3d.Mesh(vert_properties=v.astype(np.float32), tri_verts=f.astype(np.uint32)))
    fine, layers = 4, 3
    out = np.zeros((n[2], n[1], n[0]), dtype=np.float32)
    for iz in range(n[2]):
        for q in range(layers):
            rings = solid.slice(origin[2] + (iz + (q + 0.5) / layers) * h).to_polygons()
            if not rings:
                continue
            picture = Image.new("L", (int(n[0] * fine), int(n[1] * fine)), 0)
            draw = ImageDraw.Draw(picture)
            areas = [0.5 * float(np.sum(r[:, 0] * np.roll(r[:, 1], -1) - np.roll(r[:, 0], -1) * r[:, 1])) for r in rings]
            for i in sorted(range(len(rings)), key=lambda j: -abs(areas[j])):
                points = (rings[i] - origin[:2]) / h * fine - 0.5
                draw.polygon([tuple(p) for p in points], fill=1 if areas[i] > 0 else 0)
            grid = np.asarray(picture, dtype=np.float32).reshape(n[1], fine, n[0], fine).mean(axis=(1, 3))
            out[iz] += grid / layers
    return out.transpose(2, 1, 0), origin                                # (x, y, z)


class Bench:
    """A part on the grid, held and loaded."""

    def __init__(self, v, f, setup, material, *, most=22000):
        volume = abs(float(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() / 6))
        self.h = h = max(0.55, (volume / most) ** (1 / 3))
        rho, self.origin = fill(v, f, h)
        inside = rho > 0.12
        # what is deeper than the walls is infill: it carries much less
        deep = ndimage.distance_transform_edt(np.pad(rho > 0.5, 1), sampling=h)[1:-1, 1:-1, 1:-1] - h / 2
        shell = setup["walls"] * setup["nozzle"] * 1.05
        soft = max(0.02, 0.75 * setup["infill"] ** 1.6)
        blend = np.clip((deep - shell) / h + 0.5, 0, 1)
        self.weak = (1 - blend + blend * soft)
        # only the largest connected body: crumbs of the grid would float
        label, many = ndimage.label(inside)
        if many > 1:
            sizes = ndimage.sum(inside, label, range(1, many + 1))
            keep = [i + 1 for i, s in enumerate(sizes) if s > 0.02 * max(sizes)]
            inside &= np.isin(label, keep)
        self.cells = np.argwhere(inside)
        self.rho = rho[inside]
        self.scale = self.rho * self.weak[inside] * material["stiff"]
        shape = np.array(rho.shape) + 1
        corner = self.cells[:, None, :] + CORNERS[None]
        flat = corner[..., 0] * shape[1] * shape[2] + corner[..., 1] * shape[2] + corner[..., 2]
        used, self.nodes = np.unique(flat, return_inverse=True)
        self.nodes = self.nodes.reshape(flat.shape)
        self.grid = np.stack([used // (shape[1] * shape[2]), used // shape[2] % shape[1], used % shape[2]], axis=1)
        self.points = self.origin + self.grid * h
        self.setup, self.material = setup, material

    def near(self, box, grow=0.0):
        """The nodes inside a box ``x0, x1, y0, y1, z0, z1``; a box thinner than a cube still finds some."""
        low, high = np.array(box[0::2]), np.array(box[1::2])
        for extra in (0.0, 0.55, 1.1):
            pad = np.where(high - low < 1.2 * self.h, 0.55 * self.h, 0.02) + extra * self.h + grow
            found = np.all((self.points >= low - pad) & (self.points <= high + pad), axis=1)
            if found.any():
                return found
        return found

    def solve(self, held, loads):
        """Displacements for some boxes held still and some loads ``(box, direction, newtons)``. None when nothing holds the part."""
        fixed = np.zeros(len(self.points), bool)
        for box in held:
            fixed |= self.near(box)
        if fixed.sum() < 3:
            return None
        n = 3 * len(self.points)
        force = np.zeros((len(self.points), 3))
        self.touched = fixed.copy()
        for box, direction, newtons in loads:
            where = self.near(box) & ~fixed
            if not where.any():
                return None
            unit = np.asarray(direction, float)
            force[where] += unit / np.linalg.norm(unit) * newtons / where.sum()
            self.touched |= where
        ke, self.recover = element(self.h)
        dof = (3 * self.nodes[..., None] + np.arange(3)).reshape(len(self.nodes), 24)
        rows, cols = np.repeat(dof, 24, axis=1).ravel(), np.tile(dof, (1, 24)).ravel()
        k = sparse.coo_matrix(((self.scale[:, None] * ke.ravel()[None]).ravel(), (rows, cols)), shape=(n, n)).tocsr()
        free = np.nonzero(~np.repeat(fixed, 3))[0]
        k = k[free][:, free]
        b = force.reshape(-1)[free]
        u = np.zeros(n)
        u[free] = self._gradients(k, b, free)
        self.dof = dof
        return u.reshape(-1, 3)

    def _gradients(self, k, b, free):
        inverse = 1 / k.diagonal()
        # the six motions of every block of cubes as a rigid body: they carry the slow part of the answer
        side = 5
        block = (self.grid // side) @ np.array([1, 4096, 4096 * 4096])
        _, block = np.unique(block, return_inverse=True)
        while block.max() + 1 > 520:
            side += 1
            _, block = np.unique((self.grid // side) @ np.array([1, 4096, 4096 * 4096]), return_inverse=True)
        blocks = block.max() + 1
        centre = np.stack([np.bincount(block, self.points[:, a]) for a in range(3)], axis=1) / np.bincount(block)[:, None]
        r = self.points - centre[block]
        rows, cols, data = [], [], []
        ids = np.arange(len(r))
        for a in range(3):
            rows.append(3 * ids + a)
            cols.append(6 * block + a)
            data.append(np.ones(len(r)))
        for m, (a, b_, s) in enumerate(((1, 2, 1), (2, 0, 1), (0, 1, 1))):     # turning about x, y, z
            rows += [3 * ids + a, 3 * ids + b_]
            cols += [6 * block + 3 + m] * 2
            data += [-r[:, b_] / (side * self.h), r[:, a] / (side * self.h)]
        p = sparse.coo_matrix((np.concatenate(data), (np.concatenate(rows), np.concatenate(cols))), shape=(3 * len(r), 6 * blocks)).tocsr()[free]
        coarse = (p.T @ (k @ p)).toarray()
        coarse[np.diag_indices_from(coarse)] += 1e-9 * coarse.diagonal().max()
        factor = cho_factor(coarse)

        def help_(x):
            return inverse * x + p @ cho_solve(factor, p.T @ x)

        x = np.zeros(len(b))
        res = b.copy()
        z = help_(res)
        d, rz, size = z.copy(), res @ z, np.linalg.norm(b)
        self.steps = 0
        for self.steps in range(1, 700):
            kd = k @ d
            alpha = rz / (d @ kd)
            x += alpha * d
            res -= alpha * kd
            left = np.linalg.norm(res) / size
            if left < 2e-5:
                break
            if self.steps in (50, 120, 250) and self.steps * math.log(2e-5) / math.log(min(left, 0.999)) > 420:
                return self._factor(k, b)                                # a thin sheet: steps get nowhere, and its factor is small
            z = help_(res)
            rz, old = res @ z, rz
            d = z + rz / old * d
        return x

    def _factor(self, k, b):
        """The same answer by elimination, which for sheets of one or two cubes costs less than going step by step."""
        return splu(k.tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options={"SymmetricMode": True}).solve(b)

    def stress(self, u):
        """The stress at every node (xx, yy, zz, xy, yz, zx in MPa), averaged over the cubes that are mostly full."""
        full = self.rho > 0.5
        ue = u.reshape(-1)[self.dof[full]]
        modulus = self.material["stiff"]
        s = np.einsum("cij,ej->eci", self.recover, ue) * modulus
        weight = np.repeat(self.rho[full], 8)
        nodes = self.nodes[full].ravel()
        total = np.bincount(nodes, weight, minlength=len(self.points))
        out = np.stack([np.bincount(nodes, weight * s.reshape(-1, 6)[:, i], minlength=len(self.points)) for i in range(6)], axis=1)
        out /= np.where(total > 0, total, 1)[:, None]
        self.known = total > 0
        return out

    def use(self, s, up):
        """How much of the strength is used at every node (1 is broken), and whether it would open between layers. ``up``: the direction of printing."""
        m = self.material
        xx, yy, zz, xy, yz, zx = s.T
        mises = np.sqrt(0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) + 3 * (xy ** 2 + yz ** 2 + zx ** 2))
        a = np.asarray(up, float) / np.linalg.norm(up)
        t = np.stack([xx * a[0] + xy * a[1] + zx * a[2], xy * a[0] + yy * a[1] + yz * a[2], zx * a[0] + yz * a[1] + zz * a[2]], axis=1)
        across = t @ a
        slip = np.linalg.norm(t - across[:, None] * a, axis=1)
        within = mises / m["strong"]
        between = np.sqrt((np.maximum(across, 0) / m["layers"]) ** 2 + (slip / (0.75 * m["layers"])) ** 2)
        out = np.maximum(within, between)
        out[~self.known] = 0
        # next to a screw or under a load the grid sees a point: the real part touches with a surface
        held = ndimage.binary_dilation(self._as_grid(self.touched), iterations=1)
        out[held[tuple(self.grid.T)]] = 0
        return out, between > within

    def _as_grid(self, mask):
        out = np.zeros(self.grid.max(axis=0) + 1, bool)
        out[tuple(self.grid[mask].T)] = True
        return out


def judge(v, f, setup, material, held, loads, ups, *, most=22000):
    """``{use, margin, spot, between, sag_mm, ...}`` for the first direction of ``ups`` and the margin for every one of them, or None."""
    bench = Bench(v, f, setup, material, most=most)
    u = bench.solve(held, loads)
    if u is None:
        return None
    s = bench.stress(u)
    margins, first = [], None
    for up in ups:
        use, between = bench.use(s, up)
        order = np.argsort(use)[::-1]
        top = order[: max(2, round(14 / bench.h ** 2))]                  # the peak of a patch of some 14 mm2: a corner of the grid is not a crack
        value = float(use[top].mean())
        margins.append(1 / max(value, 1e-6))
        if first is None:
            first = (use, bool(between[top].mean() > 0.5), bench.points[top].mean(axis=0), value)
    use, opens, spot, value = first
    near = int(np.argmin(np.linalg.norm(bench.points - spot, axis=1)))
    return {"use": value, "margin": 1 / max(value, 1e-6), "margins": margins, "between": opens, "spot": [round(float(q), 2) for q in bench.points[near]],
            "sag_mm": round(float(np.linalg.norm(u, axis=1).max()), 3), "cube_mm": round(bench.h, 2), "cubes": len(bench.cells), "steps": bench.steps, "points": bench.points, "field": use}
