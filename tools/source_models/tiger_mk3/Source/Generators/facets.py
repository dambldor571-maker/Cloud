"""Planar plates with rounded holes (canopy frames, cowling panels, vents)."""
import math
import numpy as np
import meshkit as mk
from mathutils import Vector
from mathutils.geometry import tessellate_polygon


def plane_basis(pts):
    p = np.asarray(pts, float)
    n = mk.newell(p)
    n /= np.linalg.norm(n)
    u = p[1] - p[0]
    u -= n * np.dot(u, n)
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    return p.mean(0), u, v, n


def to2d(pts, o, u, v):
    d = np.asarray(pts, float) - o
    return np.stack([d @ u, d @ v], 1)


def to3d(p2, o, u, v):
    p2 = np.asarray(p2, float)
    return o + np.outer(p2[:, 0], u) + np.outer(p2[:, 1], v)


def round_loop(pts3d, radius, segs=4):
    """Fillet the corners of a planar 3-D loop; duplicate points removed."""
    o, u, v, n = plane_basis(pts3d)
    p2 = mk.fillet_poly(to2d(pts3d, o, u, v), radius, segs)
    keep = [p2[0]]
    for q in p2[1:]:
        if np.linalg.norm(q - keep[-1]) > 1e-5:
            keep.append(q)
    if np.linalg.norm(keep[0] - keep[-1]) < 1e-5:
        keep.pop()
    return to3d(np.array(keep), o, u, v)


def inset_loop(pts3d, d):
    """Offset a planar convex-ish loop inwards by distance d (mitred)."""
    o, u, v, n = plane_basis(pts3d)
    p = to2d(pts3d, o, u, v)
    k = len(p)
    area = 0.5 * sum(p[i][0] * p[(i + 1) % k][1] - p[(i + 1) % k][0] * p[i][1] for i in range(k))
    sgn = 1.0 if area > 0 else -1.0
    out = []
    dd = np.broadcast_to(np.asarray(d, float), (k,))
    for i in range(k):
        a, b, c = p[(i - 1) % k], p[i], p[(i + 1) % k]
        e1 = b - a
        e1 /= np.linalg.norm(e1)
        e2 = c - b
        e2 /= np.linalg.norm(e2)
        n1 = sgn * np.array([-e1[1], e1[0]])
        n2 = sgn * np.array([-e2[1], e2[0]])
        # intersection of the two offset lines (edge i-1 offset dd[i-1], edge i offset dd[i])
        A = np.array([n1, n2])
        rhs = np.array([np.dot(n1, b) + dd[(i - 1) % k], np.dot(n2, b) + dd[i]])
        if abs(np.linalg.det(A)) < 1e-9:
            out.append(b + n1 * dd[i])
        else:
            out.append(np.linalg.solve(A, rhs))
    return to3d(np.array(out), o, u, v)


def plate(outer, holes=(), thickness=0.02, mat="paint", rim_mat=None, back=True,
          outward=None):
    """Plate with holes.  `outer` and every hole are planar 3-D loops.  The
    front face lies on the given points; the plate extends by `thickness`
    against the face normal (or against `outward` if given)."""
    outer = np.asarray(outer, float)
    o, u, v, n = plane_basis(outer)
    if outward is not None and np.dot(n, outward) < 0:
        n = -n
    loops = [outer] + [np.asarray(h, float) for h in holes]
    flat = np.vstack(loops)
    tris = tessellate_polygon([[Vector((float(a), float(b), 0.0)) for a, b in to2d(l, o, u, v)]
                               for l in loops])
    m = mk.Mesh()
    nv = len(flat)
    front = flat
    backv = flat - n * thickness
    m.add(front, [], mat)
    m.add(backv, [], mat)
    for t in tris:
        p = front[list(t)]
        tn = mk.newell(p)
        f = tuple(t) if np.dot(tn, n) > 0 else tuple(reversed(t))
        m.f.append(f)
        m.m.append(mat)
        if back:
            m.f.append(tuple(i + nv for i in reversed(f)))
            m.m.append(rim_mat or mat)
    # rims
    start = 0
    for li, l in enumerate(loops):
        k = len(l)
        p2 = to2d(l, o, u, v)
        area = 0.5 * sum(p2[i][0] * p2[(i + 1) % k][1] - p2[(i + 1) % k][0] * p2[i][1] for i in range(k))
        # in (u, v, n) coords a CCW loop bounds material on its left
        ccw = area > 0
        outer_loop = (li == 0)
        for i in range(k):
            a, b = start + i, start + (i + 1) % k
            quad = (a, b, b + nv, a + nv)
            # outer loop CCW -> rim normal outward = edge x n ; reverse for holes
            if ccw == outer_loop:
                quad = tuple(reversed(quad))
            m.f.append(quad)
            m.m.append(rim_mat or mat)
        start += k
    return m


def pane(hole, depth=0.012, mat="glass", outward=None, both_sides=True):
    """Glass pane filling a hole, recessed by `depth` behind the frame face."""
    h = np.asarray(hole, float)
    o, u, v, n = plane_basis(h)
    if outward is not None and np.dot(n, outward) < 0:
        n = -n
    p = h - n * depth
    tris = tessellate_polygon([[Vector((float(a), float(b), 0.0)) for a, b in to2d(p, o, u, v)]])
    m = mk.Mesh()
    m.add(p, [], mat)
    for t in tris:
        tn = mk.newell(p[list(t)])
        m.f.append(tuple(t) if np.dot(tn, n) > 0 else tuple(reversed(t)))
        m.m.append(mat)
    return m


def seal(hole, width=0.012, height=0.006, mat="seal", outward=None):
    """Rubber gasket strip sitting on the frame around a hole."""
    h = np.asarray(hole, float)
    o, u, v, n = plane_basis(h)
    if outward is not None and np.dot(n, outward) < 0:
        n = -n
    inner = inset_loop(h, width * 0.35)
    outer_ = inset_loop(h, -width * 0.65)
    k = len(h)
    rings = [outer_ - n * 0.002, outer_ + n * height, inner + n * height, inner - n * 0.012]
    R = np.array(rings)                       # (4, k, 3) -> loft around the loop
    R = np.transpose(R, (1, 0, 2))            # (k, 4, 3)
    R = np.concatenate([R, R[:1]], 0)
    m = mk.loft(R, closed=False, mat=mat, outward=False)
    # orientation: make sure the top faces point along n
    f = m.f[1]
    if np.dot(mk.newell(m.v[list(f)]), n) < 0:
        m.flip()
    return m
