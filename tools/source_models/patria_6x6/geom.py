"""Small CSG toolkit for the Patria hull: convex solids from half-spaces,
edge chamfers, prisms with rounded outlines, manifold booleans."""
import numpy as np
import trimesh
import manifold3d as m3
from scipy.spatial import ConvexHull, HalfspaceIntersection


# ---- planes: (n, d) meaning n.x <= d is "inside" --------------------------
def plane3(a, b, c, inside):
    a, b, c, inside = (np.asarray(v, float) for v in (a, b, c, inside))
    n = np.cross(b - a, c - a)
    n /= np.linalg.norm(n)
    d = n @ a
    if n @ inside > d:
        n, d = -n, -d
    return n, d


def plane_n(n, point):
    n = np.asarray(n, float)
    n = n / np.linalg.norm(n)
    return n, float(n @ np.asarray(point, float))


def mirror(pl):
    n, d = pl
    return np.array([-n[0], n[1], n[2]]), d


def offset(planes, t):
    return [(n, d - t) for n, d in planes]


def solve3(p1, p2, p3):
    """Intersection point of three planes."""
    A = np.array([p1[0], p2[0], p3[0]])
    return np.linalg.solve(A, np.array([p1[1], p2[1], p3[1]]))


def convex(planes, interior, chamfer=0.0, min_angle=25.0):
    """Convex polytope of half-spaces as a trimesh; optional edge chamfer (leg length, m)."""
    hs = np.array([list(n) + [-d] for n, d in planes])
    pts = HalfspaceIntersection(hs, np.asarray(interior, float)).intersections
    hull = ConvexHull(pts)
    if chamfer > 0:
        eq = hull.equations
        tri = hull.simplices
        edges = {}
        for fi, t in enumerate(tri):
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                edges.setdefault((min(a, b), max(a, b)), []).append(fi)
        extra = []
        for (a, b), fs in edges.items():
            if len(fs) != 2:
                continue
            n1, n2 = eq[fs[0], :3], eq[fs[1], :3]
            cs = np.clip(n1 @ n2, -1, 1)
            ang = np.degrees(np.arccos(cs))
            if ang < min_angle:
                continue
            nb = n1 + n2
            nb /= np.linalg.norm(nb)
            delta = chamfer * np.sin(np.radians(ang) / 2)
            extra.append(list(nb) + [-(nb @ pts[a] - delta)])
        if extra:
            hs2 = np.vstack([hs, np.array(extra)])
            pts = HalfspaceIntersection(hs2, np.asarray(interior, float)).intersections
            hull = ConvexHull(pts)
    m = trimesh.Trimesh(pts, hull.simplices, process=True)
    m.merge_vertices()
    trimesh.repair.fix_normals(m)
    if m.volume < 0:
        m.invert()
    return m


# ---- manifold bridge -------------------------------------------------------
def to_m(mesh):
    return m3.Manifold(m3.Mesh(vert_properties=np.asarray(mesh.vertices, np.float32),
                               tri_verts=np.asarray(mesh.faces, np.uint32)))


def to_t(man):
    me = man.to_mesh()
    return trimesh.Trimesh(np.asarray(me.vert_properties)[:, :3], np.asarray(me.tri_verts), process=False)


def union(items):
    out = None
    for it in items:
        it = it if isinstance(it, m3.Manifold) else to_m(it)
        out = it if out is None else out + it
    return out


# ---- outlines & prisms -----------------------------------------------------
def rounded(poly, r, seg=6):
    """Round the corners of a convex 2-D polygon. r: scalar or per-corner list."""
    poly = np.asarray(poly, float)
    n = len(poly)
    rs = [r] * n if np.isscalar(r) else list(r)
    out = []
    for i in range(n):
        p, a, b = poly[i], poly[i - 1], poly[(i + 1) % n]
        ri = rs[i]
        if ri <= 0:
            out.append(p)
            continue
        u = (a - p) / np.linalg.norm(a - p)
        v = (b - p) / np.linalg.norm(b - p)
        half = np.arccos(np.clip(u @ v, -1, 1)) / 2
        dist = ri / np.tan(half)
        bis = (u + v) / np.linalg.norm(u + v)
        c = p + bis * ri / np.sin(half)
        a0 = p + u * dist
        a1 = p + v * dist
        t0 = np.arctan2(*(a0 - c)[::-1])
        t1 = np.arctan2(*(a1 - c)[::-1])
        dt = (t1 - t0 + np.pi) % (2 * np.pi) - np.pi
        for k in range(seg + 1):
            t = t0 + dt * k / seg
            out.append(c + ri * np.array([np.cos(t), np.sin(t)]))
    return np.array(out)


def shrink(poly, d):
    """Inset a convex polygon by d (positive = smaller)."""
    poly = np.asarray(poly, float)
    c = poly.mean(0)
    n = len(poly)
    lines = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        e = b - a
        nrm = np.array([e[1], -e[0]])
        nrm /= np.linalg.norm(nrm)
        if nrm @ (c - a) > 0:
            nrm = -nrm
        lines.append((nrm, nrm @ a - d))
    out = []
    for i in range(n):
        (n1, d1), (n2, d2) = lines[i - 1], lines[i]
        out.append(np.linalg.solve(np.array([n1, n2]), np.array([d1, d2])))
    return np.array(out)


def prism(poly2d, axis, lo, hi):
    """Extrude a convex 2-D outline along a world axis.
    axis 'x': outline is (z, y); axis 'y': outline is (x, z); axis 'z': outline is (x, y)."""
    poly2d = np.asarray(poly2d, float)
    pts = []
    for h in (lo, hi):
        for u, v in poly2d:
            pts.append({'x': (h, v, u), 'y': (u, h, v), 'z': (u, v, h)}[axis])
    m = trimesh.convex.convex_hull(np.array(pts))
    return to_m(m)


def box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    b = trimesh.creation.box(hi - lo)
    b.apply_translation((lo + hi) / 2)
    return b


def cyl(r, h, axis='y', sections=32, center=(0, 0, 0)):
    c = trimesh.creation.cylinder(radius=r, height=h, sections=sections)
    if axis == 'y':
        c.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (1, 0, 0)))
    elif axis == 'x':
        c.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (0, 1, 0)))
    c.apply_translation(center)
    return c
