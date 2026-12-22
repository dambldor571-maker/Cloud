"""meshkit — small procedural mesh library used by the Tiger generators.

Pure numpy geometry (no bpy) so parts can be built, measured and unit-tested
without Blender.  Conventions: metres, +X forward (nose), +Y left (port),
+Z up, ground plane z = 0, x = 0 at the main-rotor axis.
"""
import math
import numpy as np

TAU = math.tau


# --------------------------------------------------------------------------
# mesh buffer
# --------------------------------------------------------------------------
class Mesh:
    """Polygon soup with per-face material slot names."""

    def __init__(self):
        self.v = np.zeros((0, 3), dtype=np.float64)
        self.f = []          # list of tuples of vertex indices
        self.m = []          # material name per face

    # -- construction ---------------------------------------------------
    def add(self, verts, faces, mat="paint"):
        verts = np.asarray(verts, dtype=np.float64).reshape(-1, 3)
        o = len(self.v)
        self.v = np.vstack([self.v, verts])
        for f in faces:
            self.f.append(tuple(int(i) + o for i in f))
            self.m.append(mat)
        return self

    def merge(self, other, mat=None):
        o = len(self.v)
        self.v = np.vstack([self.v, other.v])
        for f, m in zip(other.f, other.m):
            self.f.append(tuple(i + o for i in f))
            self.m.append(mat if mat is not None else m)
        return self

    def copy(self):
        n = Mesh()
        n.v = self.v.copy()
        n.f = list(self.f)
        n.m = list(self.m)
        return n

    # -- transforms -----------------------------------------------------
    def translate(self, t):
        self.v = self.v + np.asarray(t, dtype=np.float64)
        return self

    def scale(self, s):
        s = np.asarray(s, dtype=np.float64) * np.ones(3)
        self.v = self.v * s
        if s[0] * s[1] * s[2] < 0:
            self.flip()
        return self

    def rotate(self, axis, angle, origin=(0, 0, 0)):
        R = rot(axis, angle)
        o = np.asarray(origin, dtype=np.float64)
        self.v = (self.v - o) @ R.T + o
        return self

    def matrix(self, M4):
        M4 = np.asarray(M4, dtype=np.float64)
        self.v = self.v @ M4[:3, :3].T + M4[:3, 3]
        if np.linalg.det(M4[:3, :3]) < 0:
            self.flip()
        return self

    def flip(self):
        self.f = [tuple(reversed(f)) for f in self.f]
        return self

    def orient_toward(self, direction):
        """Flip the whole (consistently wound, open) shell so that its
        area-weighted mean normal points along `direction`."""
        v = np.asarray(self.v, dtype=float)
        acc = np.zeros(3)
        for f in self.f:
            p = v[list(f)]
            acc += 0.5 * np.cross(p, np.roll(p, -1, axis=0)).sum(0)
        if np.dot(acc, np.asarray(direction, dtype=float)) < 0:
            self.flip()
        return self

    def mirrored_y(self):
        n = self.copy()
        n.v[:, 1] *= -1
        n.flip()
        return n

    def add_mirror_y(self):
        return self.merge(self.mirrored_y())

    def set_mat(self, mat):
        self.m = [mat] * len(self.f)
        return self

    # -- queries --------------------------------------------------------
    def bounds(self):
        return self.v.min(0), self.v.max(0)

    def tri_count(self):
        return sum(len(f) - 2 for f in self.f)

    def orient_outward(self, center=None):
        """Flip the whole mesh if its faces point towards `center`."""
        if not self.f:
            return self
        c = self.v.mean(0) if center is None else np.asarray(center, float)
        s = 0.0
        for f in self.f:
            p = self.v[list(f)]
            n = newell(p)
            s += float(np.dot(n, p.mean(0) - c))
        if s < 0:
            self.flip()
        return self


def newell(p):
    n = np.zeros(3)
    k = len(p)
    for i in range(k):
        a, b = p[i], p[(i + 1) % k]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n


def rot(axis, angle):
    """3x3 rotation matrix; axis is 'x','y','z' or a vector; angle in radians."""
    if isinstance(axis, str):
        axis = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[axis]
    a = np.asarray(axis, dtype=np.float64)
    a = a / np.linalg.norm(a)
    c, s = math.cos(angle), math.sin(angle)
    x, y, z = a
    return np.array([
        [c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
        [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
        [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])


def deg(a):
    return math.radians(a)


def frame_from_dir(d, up=(0, 0, 1)):
    """Orthonormal basis (u, v, w) with w along d."""
    w = np.asarray(d, float)
    w = w / np.linalg.norm(w)
    up = np.asarray(up, float)
    if abs(np.dot(w, up)) > 0.98:
        up = np.array([1.0, 0, 0]) if abs(w[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(up, w)
    u /= np.linalg.norm(u)
    v = np.cross(w, u)
    return u, v, w


# --------------------------------------------------------------------------
# 1-D curves over a parameter (piecewise interpolation of key values)
# --------------------------------------------------------------------------
class Curve:
    """Value as a function of x defined by keys [(x, v), ...].

    mode 'pchip' — smooth monotone cubic (no overshoot);
    mode 'lin'   — piecewise linear (hard breaks).
    Keys may be given in any order.  Repeating an x (within 1e-4) forces a
    linear break at that point even in pchip mode.
    """

    def __init__(self, keys, mode="pchip"):
        keys = sorted((float(a), float(b)) for a, b in keys)
        self.x = np.array([k[0] for k in keys])
        self.y = np.array([k[1] for k in keys])
        self.mode = mode
        self._segs = None
        if mode == "pchip":
            from scipy.interpolate import PchipInterpolator
            # split at duplicated x to allow corners
            self._segs = []
            start = 0
            for i in range(1, len(self.x)):
                if self.x[i] - self.x[i - 1] < 1e-4:
                    self._segs.append((start, i - 1))
                    start = i
            self._segs.append((start, len(self.x) - 1))
            self._ip = []
            for a, b in self._segs:
                if b - a >= 1:
                    self._ip.append(PchipInterpolator(self.x[a:b + 1], self.y[a:b + 1]))
                else:
                    self._ip.append(None)

    def __call__(self, x):
        xs = np.atleast_1d(np.asarray(x, dtype=np.float64))
        if self.mode == "lin":
            out = np.interp(xs, self.x, self.y)
        else:
            out = np.empty_like(xs)
            for i, xv in enumerate(xs):
                xv = min(max(xv, self.x[0]), self.x[-1])
                for (a, b), ip in zip(self._segs, self._ip):
                    if self.x[a] - 1e-9 <= xv <= self.x[b] + 1e-9:
                        out[i] = self.y[a] if ip is None else float(ip(xv))
                        break
                else:
                    out[i] = float(np.interp(xv, self.x, self.y))
        return out if np.ndim(x) else float(out[0])


def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# --------------------------------------------------------------------------
# 2-D profile helpers
# --------------------------------------------------------------------------
def fillet_poly(pts, radii, segs=4, closed=True):
    """Round the corners of a 2-D polygon.

    pts: (n,2); radii: scalar or per-corner; segs: arc segments per corner
    (scalar or per-corner).  Every corner always emits segs+1 points (they
    coincide when the radius is 0), so the output has a fixed point count —
    which is what lets differently-shaped sections be lofted together.
    """
    pts = np.asarray(pts, dtype=np.float64)
    n = len(pts)
    radii = np.broadcast_to(np.asarray(radii, dtype=np.float64), (n,)).copy()
    segs_a = np.broadcast_to(np.asarray(segs), (n,)).astype(int)
    out = []
    for i in range(n):
        p = pts[i]
        sg = int(segs_a[i])
        if not closed and (i == 0 or i == n - 1):
            out.extend([p.copy()] * (sg + 1))
            continue
        a = pts[(i - 1) % n] - p
        b = pts[(i + 1) % n] - p
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        r = radii[i]
        if r <= 1e-6 or la < 1e-9 or lb < 1e-9:
            out.extend([p.copy()] * (sg + 1))
            continue
        a /= la
        b /= lb
        cosang = float(np.clip(np.dot(a, b), -1, 1))
        ang = math.acos(cosang)
        if ang > math.pi - 1e-4 or ang < 1e-4:
            out.extend([p.copy()] * (sg + 1))
            continue
        t = r / math.tan(ang / 2)
        t = min(t, 0.48 * la, 0.48 * lb)
        r_eff = t * math.tan(ang / 2)
        p1 = p + a * t
        p2 = p + b * t
        bis = (a + b)
        bis /= np.linalg.norm(bis)
        c = p + bis * (r_eff / math.sin(ang / 2))
        a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
        a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
        d = a2 - a1
        while d > math.pi:
            d -= TAU
        while d < -math.pi:
            d += TAU
        for k in range(sg + 1):
            th = a1 + d * k / sg
            out.append(c + r_eff * np.array([math.cos(th), math.sin(th)]))
    return np.array(out)


def section_ring(corners, radii, segs=4, edge_div=1):
    """Closed rounded polygon with a FIXED point count: every corner yields
    segs+1 arc points and every edge edge_div-1 extra interior points.
    corners: (n,2); radii/segs/edge_div scalar or per-corner (edge i runs from
    corner i to corner i+1)."""
    corners = np.asarray(corners, float)
    n = len(corners)
    segs_a = np.broadcast_to(np.asarray(segs), (n,)).astype(int)
    ed = np.broadcast_to(np.asarray(edge_div), (n,)).astype(int)
    arcs = fillet_poly(corners, radii, segs_a, closed=True)
    out = []
    pos = 0
    starts = []
    for i in range(n):
        starts.append(pos)
        pos += segs_a[i] + 1
    for i in range(n):
        a = arcs[starts[i]:starts[i] + segs_a[i] + 1]
        out.extend(a)
        nxt = arcs[starts[(i + 1) % n]]
        last = a[-1]
        for k in range(1, ed[i]):
            out.append(last + (nxt - last) * k / ed[i])
    return np.array(out)


def resample_closed(pts, n):
    """Resample a closed polyline to n points, uniform in arc length."""
    pts = np.asarray(pts, float)
    p = np.vstack([pts, pts[:1]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, d[-1], n, endpoint=False)
    return np.stack([np.interp(t, d, p[:, k]) for k in range(p.shape[1])], 1)


def resample_open(pts, n):
    pts = np.asarray(pts, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, pts[:, k]) for k in range(pts.shape[1])], 1)


def superellipse(a, b, n=32, e=2.0, start=0.0):
    """Closed superellipse |x/a|^e + |y/b|^e = 1, CCW, n points."""
    th = start + np.linspace(0, TAU, n, endpoint=False)
    c, s = np.cos(th), np.sin(th)
    x = a * np.sign(c) * np.abs(c) ** (2.0 / e)
    y = b * np.sign(s) * np.abs(s) ** (2.0 / e)
    return np.stack([x, y], 1)


def circle(r, n=24, start=0.0):
    th = start + np.linspace(0, TAU, n, endpoint=False)
    return np.stack([r * np.cos(th), r * np.sin(th)], 1)


def naca4(t=0.12, m=0.0, p=0.4, n=24, te_thick=0.004):
    """Closed NACA 4-digit style airfoil, unit chord, x from 0 (LE) to 1 (TE).

    Returns points going TE-upper -> LE -> TE-lower (2n points, no duplicate).
    """
    beta = np.linspace(0, math.pi, n)
    x = 0.5 * (1 - np.cos(beta))
    yt = 5 * t * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2
                  + 0.2843 * x ** 3 - 0.1036 * x ** 4)
    yt = yt + te_thick * 0.5 * x
    yc = np.where(x < p, m / max(p, 1e-6) ** 2 * (2 * p * x - x ** 2),
                  m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x ** 2)) if m > 0 else np.zeros_like(x)
    up = np.stack([x, yc + yt], 1)[::-1]      # TE -> LE
    lo = np.stack([x, yc - yt], 1)[1:]        # LE -> TE
    return np.vstack([up, lo])


# --------------------------------------------------------------------------
# surface builders
# --------------------------------------------------------------------------
def loft(rings, closed=True, cap_start=False, cap_end=False, mat="paint",
         cap_mat=None, outward=True):
    """Skin a sequence of rings ((ns, k, 3) array-like, equal point counts)."""
    rings = np.asarray(rings, dtype=np.float64)
    ns, k, _ = rings.shape
    msh = Mesh()
    faces = []
    kk = k if closed else k - 1
    for i in range(ns - 1):
        for j in range(kk):
            a = i * k + j
            b = i * k + (j + 1) % k
            c = (i + 1) * k + (j + 1) % k
            d = (i + 1) * k + j
            faces.append((a, b, c, d))
    msh.add(rings.reshape(-1, 3), faces, mat)
    cm = cap_mat or mat
    if cap_start:
        c0 = rings[0].mean(0)
        msh.add([c0], [], cm)
        ci = len(msh.v) - 1
        for j in range(kk):
            msh.f.append((ci, (j + 1) % k, j))
            msh.m.append(cm)
    if cap_end:
        c1 = rings[-1].mean(0)
        msh.add([c1], [], cm)
        ci = len(msh.v) - 1
        b = (ns - 1) * k
        for j in range(kk):
            msh.f.append((ci, b + j, b + (j + 1) % k))
            msh.m.append(cm)
    if outward and closed:
        _orient_loft(msh, rings)
    return msh


def _orient_loft(msh, rings):
    # decide by comparing a side face normal with (face centre - ring centre)
    ns, k, _ = rings.shape
    s = 0.0
    for i in range(0, ns - 1, max(1, (ns - 1) // 6)):
        ctr = 0.5 * (rings[i].mean(0) + rings[i + 1].mean(0))
        for j in range(0, k, max(1, k // 8)):
            p = np.array([rings[i, j], rings[i, (j + 1) % k],
                          rings[i + 1, (j + 1) % k], rings[i + 1, j]])
            s += float(np.dot(newell(p), p.mean(0) - ctr))
    if s < 0:
        msh.flip()


def ring_on_frame(profile2d, origin, u, v):
    """Place a 2-D profile on the plane spanned by u, v at origin."""
    p = np.asarray(profile2d, float)
    return np.asarray(origin, float) + np.outer(p[:, 0], u) + np.outer(p[:, 1], v)


def sweep(profile2d, path, up=(0, 0, 1), scales=None, twists=None, closed=True,
          caps=True, mat="paint"):
    """Sweep a 2-D profile along a 3-D polyline with parallel-transport frames."""
    path = np.asarray(path, float)
    n = len(path)
    tang = np.zeros_like(path)
    tang[1:-1] = path[2:] - path[:-2]
    tang[0] = path[1] - path[0]
    tang[-1] = path[-1] - path[-2]
    tang /= np.linalg.norm(tang, axis=1)[:, None]
    u, v, _ = frame_from_dir(tang[0], up)
    rings = []
    for i in range(n):
        if i > 0:
            # parallel transport
            b = np.cross(tang[i - 1], tang[i])
            sb = np.linalg.norm(b)
            if sb > 1e-9:
                ang = math.atan2(sb, float(np.dot(tang[i - 1], tang[i])))
                R = rot(b / sb, ang)
                u = R @ u
                v = R @ v
        s = 1.0 if scales is None else scales[i]
        pr = np.asarray(profile2d, float) * s
        if twists is not None:
            c, sn = math.cos(twists[i]), math.sin(twists[i])
            pr = pr @ np.array([[c, sn], [-sn, c]])
        rings.append(ring_on_frame(pr, path[i], u, v))
    return loft(rings, closed=closed, cap_start=caps, cap_end=caps, mat=mat)


def tube(path, r, segs=10, caps=True, mat="metal", up=(0, 0, 1)):
    """Round tube along a polyline. r may be scalar or per-point."""
    path = np.asarray(path, float)
    rr = np.broadcast_to(np.asarray(r, float), (len(path),))
    return sweep(circle(1.0, segs), path, up=up, scales=rr, caps=caps, mat=mat)


def smooth_path(pts, n=24, closed=False):
    """Catmull-Rom style smoothing of a polyline through its key points."""
    pts = np.asarray(pts, float)
    from scipy.interpolate import CubicSpline
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    cs = CubicSpline(d, pts, bc_type="natural")
    return cs(np.linspace(0, d[-1], n))


def lathe(profile_rz, segs=24, axis="z", origin=(0, 0, 0), mat="metal",
          cap_start=False, cap_end=False, start=0.0, sweep_angle=TAU):
    """Revolve an (r, h) profile around an axis through origin."""
    pr = np.asarray(profile_rz, float)
    full = abs(sweep_angle - TAU) < 1e-6
    na = segs if full else segs + 1
    rings = []
    for r_, h in pr:
        th = start + np.linspace(0, sweep_angle, na, endpoint=not full)
        ring = np.stack([r_ * np.cos(th), r_ * np.sin(th), np.full(na, h)], 1)
        rings.append(ring)
    m = loft(rings, closed=full, cap_start=cap_start, cap_end=cap_end, mat=mat)
    if axis == "x":
        m.v = m.v[:, [2, 0, 1]]
    elif axis == "y":
        m.v = m.v[:, [1, 2, 0]]
    m.translate(origin)
    return m


def cylinder(r, h, segs=24, axis="z", origin=(0, 0, 0), mat="metal", bevel=0.0,
             r2=None):
    """Capped cylinder/cone from 0..h along axis, optional edge bevel."""
    r2 = r if r2 is None else r2
    if bevel > 0:
        b = bevel
        pr = [(max(r - b, 1e-4), 0), (r, b), (r2, h - b), (max(r2 - b, 1e-4), h)]
    else:
        pr = [(r, 0), (r2, h)]
    return lathe(pr, segs, axis, origin, mat, cap_start=True, cap_end=True)


def sphere(r, segs=24, rings=12, origin=(0, 0, 0), mat="metal", squash=(1, 1, 1),
           lat0=-math.pi / 2, lat1=math.pi / 2, axis="z"):
    lats = np.linspace(lat0, lat1, rings + 1)
    pr = [(max(r * math.cos(a), 1e-5), r * math.sin(a)) for a in lats]
    m = lathe(pr, segs, axis, (0, 0, 0), mat,
              cap_start=lat0 > -math.pi / 2 + 1e-6, cap_end=lat1 < math.pi / 2 - 1e-6)
    m.v *= np.asarray(squash, float)
    m.translate(origin)
    return m


def box(size, origin=(0, 0, 0), bevel=0.0, segs=2, mat="paint"):
    """Axis-aligned box centred at origin; bevel rounds the 4 vertical (x-run)
    edges of its y-z section and chamfers the two end caps."""
    sx, sy, sz = size
    if bevel <= 0:
        v = np.array([[x, y, z] for x in (-sx / 2, sx / 2)
                      for y in (-sy / 2, sy / 2) for z in (-sz / 2, sz / 2)])
        f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6),
             (0, 2, 6, 4), (1, 5, 7, 3)]
        m = Mesh().add(v, f, mat)
        m.translate(origin)
        return m
    b = min(bevel, sy / 2 * 0.95, sz / 2 * 0.95, sx / 2 * 0.95)
    sec = fillet_poly([(-sy / 2, -sz / 2), (sy / 2, -sz / 2), (sy / 2, sz / 2),
                       (-sy / 2, sz / 2)], b, segs)
    def ring(x, inset):
        c = sec.copy()
        if inset > 0:
            c[:, 0] *= (sy / 2 - inset) / (sy / 2)
            c[:, 1] *= (sz / 2 - inset) / (sz / 2)
        return np.stack([np.full(len(c), x), c[:, 0], c[:, 1]], 1)
    rings = [ring(-sx / 2, b), ring(-sx / 2 + b, 0), ring(sx / 2 - b, 0), ring(sx / 2, b)]
    m = loft(rings, closed=True, cap_start=True, cap_end=True, mat=mat)
    m.translate(origin)
    return m


def extrude(poly2d, depth, plane="xz", origin=(0, 0, 0), bevel=0.0, mat="paint",
            centered=True):
    """Extrude a closed 2-D polygon (convex or star-shaped about its centroid)
    by `depth` perpendicular to `plane`; optional chamfer on both rims."""
    p = np.asarray(poly2d, float)
    d0, d1 = (-depth / 2, depth / 2) if centered else (0.0, depth)
    c = p.mean(0)

    def ring(d, inset):
        q = p.copy()
        if inset > 0:
            dirs = q - c
            ln = np.linalg.norm(dirs, axis=1)[:, None]
            q = q - dirs / np.maximum(ln, 1e-9) * inset
        if plane == "xz":
            return np.stack([q[:, 0], np.full(len(q), d), q[:, 1]], 1)
        if plane == "xy":
            return np.stack([q[:, 0], q[:, 1], np.full(len(q), d)], 1)
        return np.stack([np.full(len(q), d), q[:, 0], q[:, 1]], 1)   # yz

    if bevel > 0:
        rings = [ring(d0, bevel), ring(d0 + bevel, 0), ring(d1 - bevel, 0), ring(d1, bevel)]
    else:
        rings = [ring(d0, 0), ring(d1, 0)]
    m = loft(rings, closed=True, cap_start=True, cap_end=True, mat=mat)
    m.translate(origin)
    return m


def grid_surface(P, mat="paint", flip=False):
    """Quad surface from an (nu, nv, 3) point grid."""
    P = np.asarray(P, float)
    nu, nv, _ = P.shape
    f = []
    for i in range(nu - 1):
        for j in range(nv - 1):
            a, b, c, d = i * nv + j, i * nv + j + 1, (i + 1) * nv + j + 1, (i + 1) * nv + j
            f.append((a, d, c, b) if flip else (a, b, c, d))
    return Mesh().add(P.reshape(-1, 3), f, mat)


def poly_face(pts3d, mat="paint", flip=False):
    """Single n-gon (fan-triangulated about its centroid for robustness)."""
    p = np.asarray(pts3d, float)
    n = len(p)
    c = p.mean(0)
    v = np.vstack([p, c])
    f = [((i + 1) % n, i, n) if flip else (i, (i + 1) % n, n) for i in range(n)]
    return Mesh().add(v, f, mat)


def solidify_poly(pts3d, thickness, mat="paint", normal=None):
    """Planar polygon plate with thickness (extruded along its normal, centred)."""
    p = np.asarray(pts3d, float)
    n = newell(p) if normal is None else np.asarray(normal, float)
    n = n / np.linalg.norm(n)
    a = p + n * thickness / 2
    b = p - n * thickness / 2
    return loft([b, a], closed=True, cap_start=True, cap_end=True, mat=mat)


def bolt_circle(center, normal, radius, count, bolt_r=0.006, bolt_h=0.004, mat="metal",
                phase=0.0, segs=6):
    """Ring of small hex bolt heads on a plane."""
    u, v, w = frame_from_dir(normal)
    m = Mesh()
    for i in range(count):
        a = phase + TAU * i / count
        c = np.asarray(center, float) + radius * (math.cos(a) * u + math.sin(a) * v)
        m.merge(bolt(c, w, bolt_r, bolt_h, mat, segs))
    return m


def bolt(center, normal, r=0.006, h=0.004, mat="metal", segs=6):
    u, v, w = frame_from_dir(normal)
    c = np.asarray(center, float)
    prof = circle(r, segs)
    r0 = ring_on_frame(prof, c - w * 0.001, u, v)
    r1 = ring_on_frame(prof, c + w * h, u, v)
    r2 = ring_on_frame(prof * 0.75, c + w * (h * 1.25), u, v)
    return loft([r0, r1, r2], closed=True, cap_end=True, mat=mat)


def airfoil_loft(sections, n=18, mat="paint", cap=True, te_thick=0.006, camber=0.0):
    """Skin a lifting surface.  Each section is a dict:
        le:    leading-edge point (3,)
        chord: chord length
        thick: absolute maximum thickness (m)
        cdir:  unit vector LE -> TE (default -x)
        tdir:  unit vector of the thickness direction (default +z)
    """
    rings = []
    for s in sections:
        c = float(s["chord"])
        t = float(s["thick"]) / max(c, 1e-6)
        prof = naca4(t=t, m=s.get("camber", camber), p=0.4, n=n, te_thick=te_thick / max(c, 1e-6))
        cd = np.asarray(s.get("cdir", (-1, 0, 0)), float)
        cd = cd / np.linalg.norm(cd)
        td = np.asarray(s.get("tdir", (0, 0, 1)), float)
        td = td - cd * np.dot(td, cd)
        td = td / np.linalg.norm(td)
        le = np.asarray(s["le"], float)
        rings.append(le + np.outer(prof[:, 0] * c, cd) + np.outer(prof[:, 1] * c, td))
    return loft(rings, closed=True, cap_start=cap, cap_end=cap, mat=mat)


def clip_plane(msh, point, normal, cap=True, cap_mat=None):
    """Keep the part of a mesh on the positive side of a plane; optionally
    close the cut with a fan cap (cut outline must be star-shaped)."""
    p0 = np.asarray(point, float)
    n = np.asarray(normal, float)
    n = n / np.linalg.norm(n)
    d = (msh.v - p0) @ n
    out = Mesh()
    verts = [tuple(v) for v in msh.v]
    cache = {}
    cut_pts = []

    def inter(a, b):
        key = (a, b) if a < b else (b, a)
        if key not in cache:
            t = d[a] / (d[a] - d[b])
            verts.append(tuple(msh.v[a] + (msh.v[b] - msh.v[a]) * t))
            cache[key] = len(verts) - 1
            cut_pts.append(cache[key])
        return cache[key]

    faces, mats = [], []
    for f, m in zip(msh.f, msh.m):
        f = list(f)
        poly = []
        for i, a in enumerate(f):
            b = f[(i + 1) % len(f)]
            if d[a] >= 0:
                poly.append(a)
            if (d[a] >= 0) != (d[b] >= 0):
                poly.append(inter(a, b))
        if len(poly) >= 3:
            faces.append(tuple(poly))
            mats.append(m)
    V = np.array(verts)
    if cap and cut_pts:
        cp = V[cut_pts]
        c = cp.mean(0)
        u, v, _ = frame_from_dir(n)
        ang = np.arctan2((cp - c) @ v, (cp - c) @ u)
        order = [cut_pts[i] for i in np.argsort(ang)]
        V = np.vstack([V, c])
        ci = len(V) - 1
        cm = cap_mat or (msh.m[0] if msh.m else "paint")
        for i in range(len(order)):
            a, b = order[i], order[(i + 1) % len(order)]
            faces.append((b, a, ci))
            mats.append(cm)
    # drop unused vertices
    used = sorted({i for f in faces for i in f})
    remap = {o: k for k, o in enumerate(used)}
    out.v = V[used]
    out.f = [tuple(remap[i] for i in f) for f in faces]
    out.m = mats
    return out


def boolean_difference(msh, cutters, cut_mat="exhaust"):
    """msh minus the closed cutter meshes (Blender exact boolean).  Faces created by a
    cutter take cut_mat, so a cutter doubles as the lining of the pocket it leaves."""
    import bpy
    slots = []
    for m in list(msh.m) + [cut_mat]:
        if m not in slots:
            slots.append(m)

    def tmp(m, name, force=None):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(p) for p in m.v], [], list(m.f))
        for _ in slots:
            me.materials.append(None)
        me.polygons.foreach_set("material_index", [slots.index(force or k) for k in m.m])
        me.update()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob

    a = tmp(msh, "_bool_a")
    cs = [tmp(c, "_bool_c%d" % i, cut_mat) for i, c in enumerate(cutters)]
    for c in cs:
        md = a.modifiers.new("b", 'BOOLEAN')
        md.operation = 'DIFFERENCE'
        md.solver = 'EXACT'
        md.object = c
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(a.evaluated_get(dg))
    out = Mesh()
    out.v = np.array([tuple(v.co) for v in me.vertices], dtype=np.float64)
    out.f = [tuple(p.vertices) for p in me.polygons]
    out.m = [slots[p.material_index] for p in me.polygons]
    for ob in [a] + cs:
        d = ob.data
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(d)
    bpy.data.meshes.remove(me)
    return out
