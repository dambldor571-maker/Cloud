"""Stage 2 — tandem cockpit canopy: flat-pane glazing in painted frames.

All side nodes lie on the fuselage tumblehome plane (p_fuselage.plane_y), so
both side windows are coplanar as on the real aircraft.  Window outlines were
read off the Airbus side view and checked against walk-around photographs.
"""
import numpy as np
import meshkit as mk
import facets as fc
from p_fuselage import plane_y

FRAME_T = 0.028      # frame depth
GLASS_D = 0.010      # glass recess behind the frame face


def P(x, z, side=1):
    return np.array([x, side * plane_y(x, z), z])


# sill nodes (shared with the hull shoulder) and roof nodes: (x, z)
S0, S1, S2, S3, S4A, S4 = (3.62, 1.885), (3.30, 1.50), (2.75, 1.50), (2.22, 1.97), (1.25, 1.97), (0.72, 2.25)
R0, R1, R2, R3 = (3.05, 2.46), (2.20, 2.585), (1.36, 2.99), (0.72, 3.03)

FRONT_WIN = [(3.39, 1.845), (3.07, 2.385), (2.29, 2.495), (2.28, 2.05), (2.77, 1.57), (3.20, 1.56)]
REAR_WIN = [(2.13, 2.12), (2.13, 2.525), (1.40, 2.925), (0.80, 2.955), (0.79, 2.50), (1.28, 2.04),
            (2.05, 2.04)]


def _sym(a, b):
    """Quad spanning both sides between two (x, z) nodes: port a, port b, stbd b, stbd a."""
    return [P(*a, 1), P(*b, 1), P(*b, -1), P(*a, -1)]


def build():
    frames = mk.Mesh()
    glass = mk.Mesh()
    seals = mk.Mesh()

    def facet(outer, holes, outward, hole_r=0.045):
        hs = [fc.round_loop(h, hole_r, 4) for h in holes]
        frames.merge(fc.plate(outer, hs, FRAME_T, "paint", outward=outward))
        for h in hs:
            glass.merge(fc.pane(h, GLASS_D, "glass", outward=outward))
            seals.merge(fc.seal(h, 0.014, 0.004, "seal", outward=outward))

    # side facets (port / starboard)
    for sd in (1, -1):
        outer = [P(*n, sd) for n in (S0, S1, S2, S3, S4A, S4, R3, R2, R1, R0)]
        holes = [[P(*n, sd) for n in FRONT_WIN], [P(*n, sd) for n in REAR_WIN]]
        facet(outer, holes, outward=(0, sd, 0.2))
    # windscreen, roofs, rear windscreen
    for a, b, ins, outw in ((S0, R0, (0.055, 0.05, 0.055, 0.05), (1, 0, 1)),
                            (R0, R1, (0.05, 0.06, 0.05, 0.05), (0, 0, 1)),
                            (R1, R2, (0.05, 0.05, 0.05, 0.05), (1, 0, 1)),
                            (R2, R3, (0.05, 0.06, 0.05, 0.05), (0, 0, 1))):
        q = _sym(a, b)
        hole = fc.inset_loop(q, ins)
        facet(q, [hole], outward=outw, hole_r=0.04)
    # rear bulkhead (closed, painted)
    q = [P(*S4, 1), P(*R3, 1), P(*R3, -1), P(*S4, -1)]
    frames.merge(fc.plate(q, [], FRAME_T, "paint", outward=(-1, 0, 0)))
    return frames, glass, seals


def _obox(c, ex, ey, ez, mat):
    """Box from its centre and three half-extent vectors (right-handed)."""
    V = np.array([c + sx * ex + sy * ey + sz * ez for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1)])
    F = [(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6)]
    return mk.Mesh().add(V, F, mat)


def build_hinges(frames):
    """Door hinges on the frame above each side window: leaf plate and barrel, two per door.
    The side panels of the Tiger canopy are the crew doors and swing upwards (photographs of
    F-BIF with the front starboard door open); the number and exact place of the hinges is (R)."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    bvh = BVHTree.FromPolygons([tuple(v) for v in frames.v], [tuple(f) for f in frames.f])
    m = mk.Mesh()
    for sd in (1, -1):
        for a, b in ((FRONT_WIN[1], FRONT_WIN[2]), (REAR_WIN[1], REAR_WIN[2])):
            a, b = np.array(a), np.array(b)
            d2 = (b - a) / np.linalg.norm(b - a)
            up2 = np.array([-d2[1], d2[0]])
            if up2[1] < 0:
                up2 = -up2                                  # towards the roof
            for t in (0.2, 0.8):
                q = a + (b - a) * t + up2 * 0.038
                p = P(q[0], q[1], sd)
                e = P(*(q + d2 * 0.01), sd) - p
                u = P(*(q + up2 * 0.01), sd) - p
                e, u = e / np.linalg.norm(e), u / np.linalg.norm(u)
                n = np.cross(e, u)
                if n[1] * sd < 0:
                    n = -n
                h = bvh.ray_cast(Vector(p + n * 0.3), Vector(-n), 0.6)
                if h[0] is None:
                    continue
                s = np.array(h[0])
                ez = n if np.dot(np.cross(e, u), n) > 0 else -n
                m.merge(_obox(s + n * 0.002, e * 0.040, u * 0.024, ez * 0.002, "paint"))
                m.merge(mk.tube([s + n * 0.010 - e * 0.036, s + n * 0.010 + e * 0.036], 0.008, 8, mat="metal_dark"))
                for k in (-1, 1):                           # two screws per leaf half
                    for w in (-1, 1):
                        m.merge(mk.tube([s + e * k * 0.026 + u * w * 0.016 + n * 0.003,
                                         s + e * k * 0.026 + u * w * 0.016 + n * 0.0055], 0.004, 6, mat="metal"))
    return m


def add(obj, root, mats, coll):
    frames, glass, seals = build()
    obj(build_hinges(frames), "Canopy_Hinges", sharp_deg=35)
    obj(frames, "Canopy_Frames", sharp_deg=25)
    obj(glass, "Canopy_Glass", sharp_deg=25)
    obj(seals, "Canopy_Seals", sharp_deg=40)
