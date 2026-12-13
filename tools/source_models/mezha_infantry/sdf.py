# Small signed-distance-field toolkit used to model the Mezha infantryman.
# Shapes are callables f(X, Y, Z) -> distance (negative inside) that accept any
# broadcastable numpy arrays, plus a bounding box so grids only evaluate them
# where they matter.  Axes: X = wearer's left, Y = up, Z = forward.  Metres.
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy import ndimage

F = np.float32


def V(*a):
    return np.array(a, dtype=np.float64)


def unit(v):
    v = np.asarray(v, dtype=np.float64)
    return v / np.linalg.norm(v)


def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b + (a - b) * h - k * h * (1.0 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def bump(x, c, w):
    """Smooth bump: 1 at c, 0 beyond +-w."""
    t = np.clip(1.0 - np.abs(x - c) / w, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# ---------------------------------------------------------------- rotations
def rot_x(deg):
    a = np.radians(deg); c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_y(deg):
    a = np.radians(deg); c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_z(deg):
    a = np.radians(deg); c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def frame(axis, front=(0, 0, 1)):
    """Rotation whose columns are (side, front, axis): local z runs along
    `axis`, local y is `front` made perpendicular to it."""
    w = unit(axis)
    f = np.asarray(front, dtype=np.float64)
    f = f - w * np.dot(f, w)
    f = unit(f)
    u = np.cross(f, w)
    return np.stack([u, f, w], axis=1)


def to_local(X, Y, Z, o, R):
    """World -> local coordinates (R columns are the local axes)."""
    dx, dy, dz = X - F(o[0]), Y - F(o[1]), Z - F(o[2])
    R = R.astype(F)
    return (dx * R[0, 0] + dy * R[1, 0] + dz * R[2, 0],
            dx * R[0, 1] + dy * R[1, 1] + dz * R[2, 1],
            dx * R[0, 2] + dy * R[1, 2] + dz * R[2, 2])


# ------------------------------------------------------------------- shapes
class S:
    """A signed distance shape with a bounding box."""

    def __init__(self, f, lo, hi):
        self.f = f
        self.lo = np.asarray(lo, dtype=np.float64)
        self.hi = np.asarray(hi, dtype=np.float64)

    def __call__(self, X, Y, Z):
        return self.f(X, Y, Z)

    def at(self, P):
        P = np.asarray(P, dtype=F)
        return self.f(P[..., 0], P[..., 1], P[..., 2])

    def union(self, o, k=0.0):
        a, b = self, o
        return S(lambda X, Y, Z: smin(a(X, Y, Z), b(X, Y, Z), k),
                 np.minimum(a.lo, b.lo) - k, np.maximum(a.hi, b.hi) + k)

    def cut(self, o, k=0.0):
        a, b = self, o
        return S(lambda X, Y, Z: smax(a(X, Y, Z), -b(X, Y, Z), k), a.lo, a.hi)

    def isect(self, o, k=0.0):
        a, b = self, o
        return S(lambda X, Y, Z: smax(a(X, Y, Z), b(X, Y, Z), k),
                 np.maximum(a.lo, b.lo), np.minimum(a.hi, b.hi))

    def inflate(self, r):
        a = self
        return S(lambda X, Y, Z: a(X, Y, Z) - F(r), a.lo - r, a.hi + r)

    def shell(self, t):
        a = self
        return S(lambda X, Y, Z: np.abs(a(X, Y, Z)) - F(t), a.lo - t, a.hi + t)

    def add(self, g, pad=0.0):
        """Displace by a scalar field g(X, Y, Z) (positive = shrink)."""
        a = self
        return S(lambda X, Y, Z: a(X, Y, Z) + g(X, Y, Z), a.lo - pad, a.hi + pad)

    def bounded(self, lo, hi):
        return S(self.f, np.maximum(self.lo, lo), np.minimum(self.hi, hi))


def union(shapes, k=0.0):
    out = shapes[0]
    for s in shapes[1:]:
        out = out.union(s, k)
    return out


def sphere(c, r):
    c = V(*c)

    def f(X, Y, Z):
        return np.sqrt((X - F(c[0])) ** 2 + (Y - F(c[1])) ** 2 + (Z - F(c[2])) ** 2) - F(r)
    return S(f, c - r, c + r)


def _rot_bounds(c, half, R):
    ext = np.abs(R) @ np.asarray(half, dtype=np.float64)
    return c - ext, c + ext


def ellipsoid(c, radii, R=None):
    c = V(*c); rad = V(*radii)
    R = np.eye(3) if R is None else R

    def f(X, Y, Z):
        x, y, z = to_local(X, Y, Z, c, R)
        rx, ry, rz = F(rad[0]), F(rad[1]), F(rad[2])
        k0 = np.sqrt((x / rx) ** 2 + (y / ry) ** 2 + (z / rz) ** 2)
        k1 = np.sqrt((x / rx ** 2) ** 2 + (y / ry ** 2) ** 2 + (z / rz ** 2) ** 2)
        return np.where(k0 < 0.2, (k0 - 1.0) * F(rad.min()), k0 * (k0 - 1.0) / np.maximum(k1, 1e-9))
    lo, hi = _rot_bounds(c, rad, R)
    return S(f, lo, hi)


def rbox(c, half, r=0.0, R=None):
    """Rounded box; `half` is the full half-size including the rounding."""
    c = V(*c); half = V(*half)
    R = np.eye(3) if R is None else R
    inner = np.maximum(half - r, 1e-5)

    def f(X, Y, Z):
        x, y, z = to_local(X, Y, Z, c, R)
        qx = np.abs(x) - F(inner[0]); qy = np.abs(y) - F(inner[1]); qz = np.abs(z) - F(inner[2])
        out = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2 + np.maximum(qz, 0) ** 2)
        return out + np.minimum(np.maximum(qx, np.maximum(qy, qz)), 0.0) - F(r)
    lo, hi = _rot_bounds(c, half, R)
    return S(f, lo, hi)


def rcone(a, b, r1, r2):
    """Round cone between points a and b with end radii r1, r2."""
    a = V(*a); b = V(*b)
    ba = b - a
    l2 = float(ba @ ba)
    rr = r1 - r2
    a2 = l2 - rr * rr
    il2 = 1.0 / l2

    def f(X, Y, Z):
        px, py, pz = X - F(a[0]), Y - F(a[1]), Z - F(a[2])
        y = px * F(ba[0]) + py * F(ba[1]) + pz * F(ba[2])
        z = y - F(l2)
        qx = px * F(l2) - F(ba[0]) * y; qy = py * F(l2) - F(ba[1]) * y; qz = pz * F(l2) - F(ba[2]) * y
        x2 = qx * qx + qy * qy + qz * qz
        y2 = y * y * F(l2); z2 = z * z * F(l2)
        k = F(np.sign(rr) * rr * rr) * x2
        d1 = np.sqrt(x2 + z2) * F(il2) - F(r2)
        d2 = np.sqrt(x2 + y2) * F(il2) - F(r1)
        d3 = (np.sqrt(x2 * F(a2 * il2)) + y * F(rr)) * F(il2) - F(r1)
        return np.where(np.sign(z) * F(a2) * z2 > k, d1, np.where(np.sign(y) * F(a2) * y2 < k, d2, d3))
    rm = max(r1, r2)
    return S(f, np.minimum(a, b) - rm, np.maximum(a, b) + rm)


def capsule(a, b, r):
    return rcone(a, b, r, r * 0.9999)


def chain(points, radii, k=0.0):
    """Smooth union of round cones along a polyline."""
    if np.isscalar(radii):
        radii = [radii] * len(points)
    return union([rcone(points[i], points[i + 1], radii[i], radii[i + 1] * 0.9999 if radii[i] == radii[i + 1] else radii[i + 1])
                  for i in range(len(points) - 1)], k)


def slab(c, n, half):
    """Infinite slab |dot(p - c, n)| < half (bounding box is infinite)."""
    c = V(*c); n = unit(n)

    def f(X, Y, Z):
        return np.abs((X - F(c[0])) * F(n[0]) + (Y - F(c[1])) * F(n[1]) + (Z - F(c[2])) * F(n[2])) - F(half)
    return S(f, V(-9, -9, -9), V(9, 9, 9))


def halfspace(c, n):
    """Inside where dot(p - c, n) < 0."""
    c = V(*c); n = unit(n)

    def f(X, Y, Z):
        return (X - F(c[0])) * F(n[0]) + (Y - F(c[1])) * F(n[1]) + (Z - F(c[2])) * F(n[2])
    return S(f, V(-9, -9, -9), V(9, 9, 9))


class Loft:
    """Generalised cylinder: elliptical (or super-elliptical) cross-sections
    interpolated along a local axis.  sections: rows of
    (t, half_side, half_front, centre_side, centre_front)."""

    def __init__(self, o, R, sections, n=2.0, cap=0.0):
        self.o = V(*o); self.R = R
        sec = np.asarray(sections, dtype=np.float64)
        if sec.shape[1] == 3:
            sec = np.concatenate([sec, np.zeros((len(sec), 2))], axis=1)
        self.t0, self.t1 = sec[0, 0], sec[-1, 0]
        self.tt = np.linspace(self.t0, self.t1, 400)
        p = PchipInterpolator(sec[:, 0], sec[:, 1:], axis=0)(self.tt)
        self.tab = p.astype(F)
        self.n = n
        self.cap = cap
        m = float(np.max(sec[:, 1:3]) + np.max(np.abs(sec[:, 3:5])))
        corners = []
        for t in (self.t0 - cap, self.t1 + cap):
            for su in (-m, m):
                for sv in (-m, m):
                    corners.append(self.o + R @ V(su, sv, t))
        corners = np.array(corners)
        self.lo, self.hi = corners.min(0), corners.max(0)

    def params(self, t):
        tc = np.clip(t, self.t0, self.t1)
        idx = (tc - F(self.t0)) * F((len(self.tt) - 1) / (self.t1 - self.t0))
        i0 = np.clip(idx.astype(np.int32), 0, len(self.tt) - 2)
        fr = (idx - i0).astype(F)
        tab = self.tab
        out = []
        for j in range(4):
            col = tab[:, j]
            out.append(col[i0] * (1 - fr) + col[i0 + 1] * fr)
        return out

    def local(self, X, Y, Z):
        return to_local(X, Y, Z, self.o, self.R)

    def coords(self, X, Y, Z):
        """(angle around the axis measured from local front towards local
        side, t along the axis, radial factor q) - used for cloth patterns."""
        u, v, t = self.local(X, Y, Z)
        a, b, cu, cv = self.params(t)
        uu, vv = (u - cu) / a, (v - cv) / b
        return np.arctan2(uu, vv), t, np.sqrt(uu * uu + vv * vv)

    def __call__(self, X, Y, Z):
        u, v, t = self.local(X, Y, Z)
        a, b, cu, cv = self.params(t)
        uu, vv = (u - cu) / a, (v - cv) / b
        n = self.n
        if n == 2.0:
            q = np.sqrt(uu * uu + vv * vv)
            g = np.sqrt((uu / a) ** 2 + (vv / b) ** 2) / np.maximum(q, 1e-6)
        else:
            au, av = np.abs(uu), np.abs(vv)
            q = (au ** n + av ** n) ** (1.0 / n)
            g = np.sqrt((au ** (n - 1) / a) ** 2 + (av ** (n - 1) / b) ** 2) * np.maximum(q, 1e-6) ** (1 - n)
        d2 = np.where(q > 0.25, (q - 1.0) / np.maximum(g, 1e-6), (q - 1.0) * np.minimum(a, b))
        dt = np.maximum(F(self.t0) - t, t - F(self.t1))
        if self.cap > 0:
            # rounded ends
            outside = np.sqrt(np.maximum(d2 + F(self.cap), 0) ** 2 + np.maximum(dt, 0) ** 2) - F(self.cap)
        else:
            outside = np.sqrt(np.maximum(d2, 0) ** 2 + np.maximum(dt, 0) ** 2)
        inside = np.minimum(np.maximum(d2, dt), 0.0)
        return np.where((d2 > 0) | (dt > 0), np.where((d2 <= 0) & (dt <= 0), inside, np.where(dt <= 0, d2, outside)), inside)

    def shape(self):
        return S(self, self.lo, self.hi)


def loft_between(a, b, sections, front=(0, 0, 1), n=2.0, cap=0.0):
    """Loft whose axis runs from point a to point b; section t is in metres
    from a."""
    a = V(*a); b = V(*b)
    return Loft(a, frame(b - a, front), sections, n=n, cap=cap)


# -------------------------------------------------------------------- noise
def _hash(ix, iy, iz, seed):
    with np.errstate(over='ignore'):
        h = (ix.astype(np.uint32) * np.uint32(374761393) + iy.astype(np.uint32) * np.uint32(668265263)
             + iz.astype(np.uint32) * np.uint32(2147483647) + np.uint32(seed) * np.uint32(362437))
        h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
        h = h ^ (h >> np.uint32(16))
    return (h & np.uint32(0xFFFFFF)).astype(F) / F(0x1000000)


def hash2(ix, iy, seed=0):
    return _hash(ix, iy, np.zeros_like(ix), seed)


def vnoise3(x, y, z, seed=0):
    x0, y0, z0 = np.floor(x), np.floor(y), np.floor(z)
    fx, fy, fz = x - x0, y - y0, z - z0
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy); fz = fz * fz * (3 - 2 * fz)
    ix, iy, iz = x0.astype(np.int64), y0.astype(np.int64), z0.astype(np.int64)
    ix, iy, iz = np.broadcast_arrays(ix, iy, iz)
    out = 0
    for dx in (0, 1):
        wx = fx if dx else 1 - fx
        for dy in (0, 1):
            wy = fy if dy else 1 - fy
            for dz in (0, 1):
                wz = fz if dz else 1 - fz
                out = out + _hash(ix + dx, iy + dy, iz + dz, seed) * (wx * wy * wz)
    return out


def vnoise2(x, y, seed=0):
    x0, y0 = np.floor(x), np.floor(y)
    fx, fy = x - x0, y - y0
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    ix, iy = np.broadcast_arrays(x0.astype(np.int64), y0.astype(np.int64))
    z = np.zeros_like(ix)
    out = 0
    for dx in (0, 1):
        wx = fx if dx else 1 - fx
        for dy in (0, 1):
            wy = fy if dy else 1 - fy
            out = out + _hash(ix + dx, iy + dy, z, seed) * (wx * wy)
    return out


def fbm3(x, y, z, octaves=3, seed=0, gain=0.5):
    out = 0; amp = 1.0; tot = 0.0
    for o in range(octaves):
        out = out + amp * vnoise3(x, y, z, seed + o * 17)
        tot += amp; amp *= gain
        x = x * 2.03; y = y * 2.03; z = z * 2.03
    return out / tot


def fbm2(x, y, octaves=3, seed=0, gain=0.5):
    out = 0; amp = 1.0; tot = 0.0
    for o in range(octaves):
        out = out + amp * vnoise2(x, y, seed + o * 17)
        tot += amp; amp *= gain
        x = x * 2.03; y = y * 2.03
    return out / tot


# --------------------------------------------------------------------- grid
class Grid:
    """Regular voxel grid holding one signed distance field."""

    def __init__(self, lo, hi, h):
        self.h = float(h)
        self.lo = np.asarray(lo, dtype=np.float64)
        self.n = np.ceil((np.asarray(hi) - self.lo) / h).astype(int) + 1
        self.ax = [(self.lo[i] + h * np.arange(self.n[i])).astype(F) for i in range(3)]
        self.d = np.full(self.n, 1.0, dtype=F)
        self._grad = None

    def box(self, lo, hi):
        i0 = np.clip(np.floor((np.asarray(lo) - self.lo) / self.h).astype(int), 0, self.n)
        i1 = np.clip(np.ceil((np.asarray(hi) - self.lo) / self.h).astype(int) + 1, 0, self.n)
        if np.any(i1 <= i0):
            return None
        sl = tuple(slice(a, b) for a, b in zip(i0, i1))
        X = self.ax[0][sl[0]][:, None, None]
        Y = self.ax[1][sl[1]][None, :, None]
        Z = self.ax[2][sl[2]][None, None, :]
        return sl, X, Y, Z

    def apply(self, op, shape, k=0.0, pad=None):
        pad = (k + 3 * self.h) if pad is None else pad
        b = self.box(shape.lo - pad, shape.hi + pad)
        if b is None:
            return
        sl, X, Y, Z = b
        ds = np.broadcast_to(shape(X, Y, Z), self.d[sl].shape).astype(F)
        if op == 'u':
            self.d[sl] = smin(self.d[sl], ds, k)
        elif op == 'c':
            self.d[sl] = smax(self.d[sl], -ds, k)
        else:
            raise ValueError(op)
        self._grad = None

    def displace(self, fn, lo, hi, band=0.014):
        """Add fn(x, y, z) to the field, evaluated only near the surface
        (fn receives flat arrays)."""
        b = self.box(lo, hi)
        if b is None:
            return
        sl, X, Y, Z = b
        sub = self.d[sl]
        m = np.abs(sub) < band
        if not m.any():
            return
        shp = sub.shape
        xs = np.broadcast_to(X, shp)[m]; ys = np.broadcast_to(Y, shp)[m]; zs = np.broadcast_to(Z, shp)[m]
        sub[m] += np.asarray(fn(xs, ys, zs), dtype=F)
        self._grad = None

    def mesh(self):
        from skimage import measure
        if self.d.min() >= 0 or self.d.max() <= 0:
            return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
        v, f, _, _ = measure.marching_cubes(self.d, 0.0, spacing=(self.h,) * 3)
        v = v + self.lo
        # make sure the winding points outwards (positive volume)
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        if np.einsum('ij,ij->i', a, np.cross(b, c)).sum() < 0:
            f = f[:, ::-1]
        return v, f.astype(np.int64)

    def _idx(self, P):
        return ((np.asarray(P, dtype=np.float64) - self.lo) / self.h).T

    def sample(self, P):
        return ndimage.map_coordinates(self.d, self._idx(P), order=1, mode='nearest')

    def grad(self, P):
        if self._grad is None:
            self._grad = [ndimage.gaussian_filter(g, 0.6) for g in np.gradient(self.d, self.h)]
        idx = self._idx(P)
        return np.stack([ndimage.map_coordinates(g, idx, order=1, mode='nearest') for g in self._grad], axis=1)


def project(shape, p0, d, steps=80):
    """Sphere-trace from p0 along d until the surface of `shape`."""
    p0 = np.asarray(p0, dtype=np.float64); d = unit(d)
    t = 0.0
    for _ in range(steps):
        dist = float(shape.at(p0 + d * t))
        t += dist * 0.8
        if abs(dist) < 1e-5:
            break
    return p0 + d * t


def normal_at(shape, p, e=1e-3):
    p = np.asarray(p, dtype=np.float64)
    g = [float(shape.at(p + V(*o)) - shape.at(p - V(*o))) for o in ((e, 0, 0), (0, e, 0), (0, 0, e))]
    return unit(g)


def above(y):
    return halfspace(V(0, y, 0), V(0, -1, 0))


def below(y):
    return halfspace(V(0, y, 0), V(0, 1, 0))


def region(fn, lo=(-9, -9, -9), hi=(9, 9, 9)):
    return S(fn, V(*lo), V(*hi))
