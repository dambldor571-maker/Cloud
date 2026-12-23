"""Small mesh-building kit: verts/quads with UVs, materials and tags; half-build + mirror."""
import math
import numpy as np


class Kit:
    def __init__(self):
        self.v = []        # [x,y,z]
        self.tag = []      # dict per vertex
        self.f = []        # tuples of vertex indices
        self.fmat = []     # material name per face
        self.fuv = []      # list of (u,v) per face corner or None
        self.fpart = []    # part name per face

    # --- vertices
    def add(self, p, **tag):
        self.v.append([float(p[0]), float(p[1]), float(p[2])])
        self.tag.append(dict(tag))
        return len(self.v) - 1

    def ring(self, pts, **tag):
        return [self.add(p, **dict(tag, j=j)) for j, p in enumerate(pts)]

    def P(self, i):
        return np.array(self.v[i])

    # --- faces
    def quad(self, a, b, c, d, mat='suit', uv=None, part=''):
        if len({a, b, c, d}) < 4:
            ids = []
            for i in (a, b, c, d):
                if i not in ids:
                    ids.append(i)
            if len(ids) < 3:
                return
            self.f.append(tuple(ids)); self.fmat.append(mat); self.fuv.append(None); self.fpart.append(part)
            return
        self.f.append((a, b, c, d)); self.fmat.append(mat); self.fuv.append(uv); self.fpart.append(part)

    def bridge(self, r0, r1, mat='suit', closed=True, uv=None, part='', flip=False):
        """Quads between two index rings of equal length. Winding: r0 -> r1 is 'up',
        ring order counter-clockwise seen from the r1 side gives outward normals.
        uv = (u0, u1, v0, v1) rectangle for the strip."""
        n = len(r0)
        assert n == len(r1), (n, len(r1))
        m = n if closed else n - 1
        for j in range(m):
            a, b = r0[j], r0[(j + 1) % n]
            c, d = r1[(j + 1) % n], r1[j]
            fuv = None
            if uv is not None:
                u0, u1, v0, v1 = uv
                ua = u0 + (u1 - u0) * j / m
                ub = u0 + (u1 - u0) * (j + 1) / m
                fuv = [(ua, v0), (ub, v0), (ub, v1), (ua, v1)]
            if flip:
                self.quad(d, c, b, a, mat, fuv[::-1] if fuv else None, part)
            else:
                self.quad(a, b, c, d, mat, fuv, part)

    def grid_fill(self, grid, mat='suit', part='', flip=False, uv=None):
        """grid: 2D list [row][col] of indices; quads between."""
        R = len(grid); C = len(grid[0])
        for r in range(R - 1):
            for c in range(C - 1):
                a, b, cc, d = grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]
                fuv = None
                if uv is not None:
                    u0, u1, v0, v1 = uv
                    fu = lambda x: u0 + (u1 - u0) * x / (C - 1)
                    fv = lambda x: v0 + (v1 - v0) * x / (R - 1)
                    fuv = [(fu(c), fv(r)), (fu(c + 1), fv(r)), (fu(c + 1), fv(r + 1)), (fu(c), fv(r + 1))]
                if flip:
                    self.quad(d, cc, b, a, mat, fuv[::-1] if fuv else None, part)
                else:
                    self.quad(a, b, cc, d, mat, fuv, part)

    # --- adjacency / smoothing
    def neighbors(self):
        nb = [set() for _ in self.v]
        for f in self.f:
            n = len(f)
            for i in range(n):
                a, b = f[i], f[(i + 1) % n]
                nb[a].add(b); nb[b].add(a)
        return nb

    def relax(self, idxs, iters=5, factor=0.5, keep_x0=True, weights=None):
        """Laplacian smoothing of selected verts (others fixed)."""
        nb = self.neighbors()
        idxs = list(idxs)
        V = np.array(self.v)
        for _ in range(iters):
            new = V.copy()
            for i in idxs:
                if not nb[i]:
                    continue
                avg = V[list(nb[i])].mean(axis=0)
                w = factor * (weights[i] if weights is not None else 1.0)
                p = V[i] + (avg - V[i]) * w
                if keep_x0 and abs(V[i][0]) < 1e-9:
                    p[0] = 0.0
                new[i] = p
            V = new
        for i in idxs:
            self.v[i] = list(V[i])

    def diffuse_displacement(self, fixed, region, iters=60):
        """fixed: {idx: new_position}; region: verts allowed to move (harmonic blend of displacement)."""
        nb = self.neighbors()
        V = np.array(self.v)
        D = np.zeros_like(V)
        for i, p in fixed.items():
            D[i] = np.array(p) - V[i]
        region = [i for i in region if i not in fixed]
        for _ in range(iters):
            newD = D.copy()
            for i in region:
                if nb[i]:
                    newD[i] = D[list(nb[i])].mean(axis=0)
                    if abs(V[i][0]) < 1e-9:
                        newD[i][0] = 0.0
            D = newD
        for i in list(fixed.keys()) + region:
            self.v[i] = list(V[i] + D[i])


# --- curve helpers
def superquadrant(a, b, n, k, power_end=None):
    """k+1 points of a superellipse quadrant from (0,b) to (a,0), equal arc-length spacing.
    returns arrays (x, y) with x from 0..a and y from b..0."""
    t = np.linspace(0, math.pi / 2, 400)
    e = 2.0 / n
    x = a * np.sin(t) ** e
    y = b * np.cos(t) ** e
    d = np.hypot(np.diff(x), np.diff(y))
    s = np.concatenate([[0], np.cumsum(d)])
    target = np.linspace(0, s[-1], k + 1)
    xi = np.interp(target, s, x)
    yi = np.interp(target, s, y)
    return xi, yi


def resample_closed(pts, n, start=0.0):
    """Resample closed polyline (Nx2 or Nx3) into n points at equal arc length."""
    pts = np.asarray(pts, float)
    q = np.vstack([pts, pts[:1]])
    d = np.linalg.norm(np.diff(q, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(d)])
    tt = (np.linspace(0, 1, n, endpoint=False) + start) % 1.0 * s[-1]
    out = np.stack([np.interp(tt, s, q[:, i]) for i in range(q.shape[1])], axis=1)
    return out


def catmull(xs, ys):
    """Return callable smooth interpolant through (xs, ys) (xs increasing), clamped outside."""
    xs = np.asarray(xs, float); ys = np.asarray(ys, float)
    n = len(xs)
    m = np.zeros(n)
    for i in range(n):
        if i == 0:
            m[i] = (ys[1] - ys[0]) / (xs[1] - xs[0])
        elif i == n - 1:
            m[i] = (ys[-1] - ys[-2]) / (xs[-1] - xs[-2])
        else:
            m[i] = (ys[i + 1] - ys[i - 1]) / (xs[i + 1] - xs[i - 1])

    def f(x):
        x = float(min(max(x, xs[0]), xs[-1]))
        i = int(np.searchsorted(xs, x, side='right') - 1)
        i = min(max(i, 0), n - 2)
        h = xs[i + 1] - xs[i]
        t = (x - xs[i]) / h
        h00 = 2 * t ** 3 - 3 * t ** 2 + 1; h10 = t ** 3 - 2 * t ** 2 + t
        h01 = -2 * t ** 3 + 3 * t ** 2; h11 = t ** 3 - t ** 2
        return h00 * ys[i] + h10 * h * m[i] + h01 * ys[i + 1] + h11 * h * m[i + 1]
    return f


def smoothstep(a, b, x):
    if a == b:
        return 0.0 if x < a else 1.0
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def smax(a, b, k):
    """smooth maximum (polynomial), k = blend distance"""
    if k <= 0:
        return max(a, b)
    h = max(k - abs(a - b), 0.0) / k
    return max(a, b) + h * h * k * 0.25


def finalize(kit, to_world):
    """Mirror the half build across X=0. Returns dict of numpy arrays for mesh creation."""
    V = [list(to_world(p)) for p in kit.v]
    n = len(V)
    tags = [dict(t, side='L') for t in kit.tag]
    mir = {}
    for i in range(n):
        if abs(kit.v[i][0]) < 1e-6:
            V[i][0] = 0.0
            mir[i] = i
            tags[i]['side'] = 'C'
        else:
            mir[i] = len(V)
            V.append([-V[i][0], V[i][1], V[i][2]])
            tags.append(dict(kit.tag[i], side='R'))
    faces, fmat, fuv, fpart, fside = [], [], [], [], []
    for f, m, uv, part in zip(kit.f, kit.fmat, kit.fuv, kit.fpart):
        faces.append(tuple(f)); fmat.append(m); fuv.append(uv); fpart.append(part); fside.append('L')
        g = tuple(mir[i] for i in reversed(f))
        if set(g) == set(f):
            continue
        faces.append(g); fmat.append(m); fpart.append(part); fside.append('R')
        fuv.append([(1.0 - u, v) for (u, v) in reversed(uv)] if uv else None)
    return dict(verts=V, faces=faces, fmat=fmat, fuv=fuv, fpart=fpart, fside=fside, tags=tags, mirror=mir)
