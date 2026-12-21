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


def add(obj, root, mats, coll):
    frames, glass, seals = build()
    obj(frames, "Canopy_Frames", sharp_deg=25)
    obj(glass, "Canopy_Glass", sharp_deg=25)
    obj(seals, "Canopy_Seals", sharp_deg=40)
