"""Surface queries against the already-built Blender objects (BVH ray casts).
Used to seat details, panel-line decals and markings on the real skin."""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


class Surface:
    def __init__(self, prefixes=None, exclude=()):
        verts, polys = [], []
        self.names = []
        dg = bpy.context.evaluated_depsgraph_get()
        for o in bpy.data.objects:
            if o.type != 'MESH' or o.name.startswith("_"):
                continue
            if prefixes and not any(o.name.startswith(p) for p in prefixes):
                continue
            if any(o.name.startswith(p) for p in exclude):
                continue
            mw = o.matrix_world
            self.names.append(o.name)
            base = len(verts)
            verts.extend([mw @ v.co for v in o.data.vertices])
            polys.extend([tuple(base + i for i in p.vertices) for p in o.data.polygons])
        self.bvh = BVHTree.FromPolygons(verts, polys, all_triangles=False, epsilon=0.0)

    def cast(self, origin, direction, dist=20.0, front_only=False):
        d = Vector(direction).normalized()
        hit, n, idx, t = self.bvh.ray_cast(Vector(origin), d, dist)
        if hit is None:
            return None
        n = np.array(n)
        if np.dot(n, np.array(d)) > 0:
            if front_only:
                return None
            n = -n
        return np.array(hit), n

    def side(self, x, z, sd=1):
        return self.cast((x, sd * 6.0, z), (0, -sd, 0))

    def top(self, x, y):
        return self.cast((x, y, 8.0), (0, 0, -1))

    def bottom(self, x, y):
        return self.cast((x, y, -2.0), (0, 0, 1))

    def nearest(self, p):
        hit, n, idx, d = self.bvh.find_nearest(Vector(p))
        return np.array(hit), np.array(n)


def basis(n, hint=(1, 0, 0)):
    """Right-handed frame (u, v, n) with u as close to `hint` as possible."""
    n = np.asarray(n, float)
    n = n / np.linalg.norm(n)
    h = np.asarray(hint, float)
    u = h - n * np.dot(h, n)
    if np.linalg.norm(u) < 1e-6:
        u = np.cross(n, (0, 0, 1))
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    return u, v, n


def place(msh, pos, n, hint=(1, 0, 0)):
    """Move a mesh modelled in a local frame (x = hint direction along the
    surface, z = surface normal) onto the surface point."""
    u, v, w = basis(n, hint)
    R = np.stack([u, v, w], 1)
    m = msh.copy()
    m.v = m.v @ R.T + np.asarray(pos, float)
    return m


class Parts:
    """Every large part as its own BVH: tells whether a point of one part's skin is buried
    inside another part (a seam must stop there)."""
    def __init__(self, prefixes):
        self.items = []
        lo, hi = [], []
        for o in bpy.data.objects:
            if o.type != 'MESH' or not any(o.name.startswith(p) for p in prefixes):
                continue
            mw = o.matrix_world
            vs = [mw @ v.co for v in o.data.vertices]
            ps = [tuple(p.vertices) for p in o.data.polygons]
            if not ps:
                continue
            a = np.array(vs)
            lo.append(a.min(0))
            hi.append(a.max(0))
            self.items.append((o.name, BVHTree.FromPolygons(vs, ps)))
        self.lo, self.hi = np.array(lo) - 0.01, np.array(hi) + 0.01

    def inside(self, p, n, own=()):
        """Name of another part that covers point p (outward normal n) or None."""
        m = np.all((p >= self.lo) & (p <= self.hi), axis=1)
        for i in np.nonzero(m)[0]:
            name, bvh = self.items[i]
            if name in own:
                continue
            h = bvh.ray_cast(Vector(p + n * 0.0015), Vector(n), 4.0)
            if h[0] is not None and np.dot(np.array(h[1]), n) > 0.05:
                return name
        return None

    def near(self, p, own=(), tol=0.02):
        m = np.all((p >= self.lo - tol) & (p <= self.hi + tol), axis=1)
        for i in np.nonzero(m)[0]:
            name, bvh = self.items[i]
            if name in own:
                continue
            h = bvh.find_nearest(Vector(p), tol)
            if h[0] is not None:
                return name
        return None

    def blocked(self, origin, direction, t, p, own=()):
        """True when the point p (at distance t along the ray) lies within the bounds of another
        part that the ray meets first: p is seen through an opening of that part."""
        o, d = Vector(origin), Vector(direction)
        m = np.all((p >= self.lo) & (p <= self.hi), axis=1)
        for i in np.nonzero(m)[0]:
            name, bvh = self.items[i]
            if name in own:
                continue
            h = bvh.ray_cast(o, d, t - 0.002)
            if h[0] is not None:
                return True
        return False
