"""Removable hatches: one table for the seam generator and for the geometry that sinks them.

A hatch is a convex outline in the side projection (x, z) of one skin part.  sink() cuts the
outline into the mesh of that part (plane cuts along every outline edge, only through the faces
the edge crosses) and insets the faces inside it, so the panel lies DEPTH below the surrounding
skin with a chamfered rim.  p_decals draws the gap, the screws and the relief from the same table.

Sources: "drawing" = Airbus side view, "photo" = seen on photographs of the HAD / F-ZWDC,
"R" = reconstructed position.
"""
import math

import bmesh
import bpy
import numpy as np

DEPTH = 0.003            # the panel lies this far below the skin (real hatches are near flush: exaggerated)
RIM = 0.004              # width of the chamfer between skin and panel


def rrect(x0, x1, z0, z1, r, n=5):
    """Closed rounded rectangle, first point repeated."""
    xa, xb, za, zb = min(x0, x1), max(x0, x1), min(z0, z1), max(z0, z1)
    return rpoly([(xa, za), (xb, za), (xb, zb), (xa, zb)], r, n)


def rpoly(pts, r, n=5):
    """Convex polygon with rounded corners (closed, first point repeated)."""
    P = np.asarray(pts, float)
    m = len(P)
    out = []
    for i in range(m):
        a, b, c = P[i - 1], P[i], P[(i + 1) % m]
        u, v = a - b, c - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        u, v = u / lu, v / lv
        half = 0.5 * math.acos(float(np.clip(u @ v, -1, 1)))
        d = min(r / math.tan(half), 0.45 * lu, 0.45 * lv)
        rr = d * math.tan(half)
        bis = (u + v) / np.linalg.norm(u + v)
        cen = b + bis * (rr / math.sin(half))
        p0, p1 = b + u * d, b + v * d
        a0 = math.atan2(p0[1] - cen[1], p0[0] - cen[0])
        a1 = math.atan2(p1[1] - cen[1], p1[0] - cen[0])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        for k in range(n + 1):
            t = a0 + da * k / n
            out.append(cen + rr * np.array([math.cos(t), math.sin(t)]))
    out.append(out[0])
    return np.array(out)


# name, part, sides, outline, screw pitch (None = no screws), sunk, source
HATCHES = (
    ("nose_bay", "Fuselage_Hull", (1, -1), rpoly([(3.74, 1.225), (4.40, 1.25), (4.38, 1.46), (3.74, 1.70)], 0.05),
     0.075, True, "drawing (aft and lower edge) + photo (front edge)"),
    ("fwd_small", "Fuselage_Hull", (1, -1), rrect(1.78, 1.57, 0.95, 1.27, 0.04), 0.075, False, "drawing"),
    ("fwd_bay", "Fuselage_Hull", (1, -1), rrect(1.48, 0.75, 0.83, 1.45, 0.07), 0.075, True, "drawing + photo"),
    ("wing_bay", "Fuselage_Hull", (1, -1), rrect(0.02, -0.62, 0.86, 1.40, 0.05), 0.075, True, "R"),
    ("aft_bay_1", "Fuselage_Hull", (1, -1), rrect(-0.75, -1.20, 0.88, 1.96, 0.07), 0.075, True, "drawing + photo (upper edge)"),
    ("aft_bay_2", "Fuselage_Hull", (1,), rrect(-1.35, -2.07, 0.91, 1.88, 0.07), 0.075, True, "drawing"),
    # starboard: the lower forward part of this bay is the first-aid kit compartment (photo)
    ("aft_bay_2u", "Fuselage_Hull", (-1,), rrect(-1.35, -2.07, 1.42, 1.88, 0.07), 0.075, True, "drawing (split: R)"),
    ("first_aid", "Fuselage_Hull", (-1,), rrect(-1.42, -1.80, 0.93, 1.34, 0.045), None, True, "photo"),
    ("gearbox_door", "Cowling_Gearbox", (1, -1), rrect(-0.02, -0.58, 3.02, 3.40, 0.05), 0.075, True, "drawing"),
)


def _inside(P, x, z, eps=1e-7):
    a, b = P, np.roll(P, -1, axis=0)
    return bool(np.all((b[:, 0] - a[:, 0]) * (z - a[:, 1]) - (b[:, 1] - a[:, 1]) * (x - a[:, 0]) >= -eps))


def sink(ob, outline, sd, depth=DEPTH, rim=RIM):
    """Cut the outline into ob (side sd) and lower the faces inside it.  Returns the number of panel faces."""
    P = np.asarray(outline, float)
    if np.allclose(P[0], P[-1]):
        P = P[:-1]
    if 0.5 * np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]) < 0:
        P = P[::-1].copy()                                   # counter-clockwise in (x, z)
    me = ob.data
    off = np.array(ob.matrix_world.translation)
    P = P - np.array([off[0], off[2]])
    bm = bmesh.new()
    bm.from_mesh(me)

    def faces_in(lo, hi):
        out = []
        for f in bm.faces:
            if f.normal.y * sd < 0.3:
                continue
            xs = [v.co.x for v in f.verts]
            zs = [v.co.z for v in f.verts]
            if (f.verts[0].co.y + off[1]) * sd <= 0:
                continue
            if max(xs) < lo[0] or min(xs) > hi[0] or max(zs) < lo[1] or min(zs) > hi[1]:
                continue
            out.append(f)
        return out

    n = len(P)
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        d = b - a
        if np.linalg.norm(d) < 1e-6:
            continue
        fs = faces_in(np.minimum(a, b) - 1e-4, np.maximum(a, b) + 1e-4)
        if not fs:
            continue
        geom = set(fs)
        for f in fs:
            geom.update(f.edges)
            geom.update(f.verts)
        bmesh.ops.bisect_plane(bm, geom=list(geom), dist=1e-6, plane_co=(a[0], 0.0, a[1]),
                               plane_no=(d[1], 0.0, -d[0]), clear_inner=False, clear_outer=False)
    inner = []
    for f in faces_in(P.min(0), P.max(0)):
        c = f.calc_center_median()
        if _inside(P, c.x, c.z):
            inner.append(f)
    if inner:
        bmesh.ops.inset_region(bm, faces=inner, thickness=rim, depth=-depth, use_even_offset=True,
                               use_boundary=True, use_interpolate=True)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()
    return len(inner)


def cut_all(sharp_deg=28.0, log=print):
    """Sink every hatch of the table marked so; the parts must exist already."""
    done = 0
    touched = set()
    for name, part, sides, outline, pitch, sunk, src in HATCHES:
        ob = bpy.data.objects.get(part)
        if ob is None or not sunk:
            continue
        for sd in sides:
            k = sink(ob, outline, sd)
            if k == 0:
                log("hatches: %s (side %+d) not cut" % (name, sd))
            done += 1 if k else 0
        touched.add(ob)
    for ob in touched:
        ob.data.shade_smooth()
        ob.data.set_sharp_from_angle(angle=math.radians(sharp_deg))
    log("hatches: %d panels sunk %.1f mm into %s" % (done, DEPTH * 1000, ", ".join(sorted(o.name for o in touched))))
    return done
