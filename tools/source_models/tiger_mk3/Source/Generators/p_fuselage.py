"""Stage 1 — fuselage hull (nose -> tail boom) built from cross-sections.

Every section is a 10-corner rounded polygon (5 per side):
    P0 bottom centre, P1 bottom corner, P2 lower side, P3 crease (top of the
    vertical side), P4 shoulder / canopy sill, P5 top centre
whose parameters are curves over the fuselage station x.  Numbers come from
the Airbus Tiger HAD three-view (side / plan / front) checked against
photographs; see Documentation/References.md.
"""
import numpy as np
import meshkit as mk
from meshkit import Curve

NOSE_X = 5.02          # nose tip station (rotor axis = 0)
TAIL_X = -7.42         # end of the tail boom loft
TIP_Z = 1.27           # height of the nose tip

# --- tumblehome plane --------------------------------------------------------
# Above the diagonal crease the fuselage side is ONE inclined plane per side;
# both cockpit side windows lie on it.  y = Y_MAX - K * (z - crease_z(x)).
Y_MAX = 0.55
K_TUMBLE = 0.20
CREASE_X0, CREASE_Z0, CREASE_SLOPE = 3.65, 1.12, 0.3475


def crease_z(x):
    return CREASE_Z0 + CREASE_SLOPE * (CREASE_X0 - x)


def plane_y(x, z):
    return Y_MAX - K_TUMBLE * (z - crease_z(x))


# --- longitudinal curves ---------------------------------------------------
# bottom centreline
ZB = Curve([(NOSE_X, TIP_Z), (4.97, 1.17), (4.85, 1.10), (4.6, 1.06), (4.25, 1.03), (4.0, 1.00),
            (3.75, 0.90), (3.5, 0.79), (3.25, 0.735), (3.0, 0.715), (2.5, 0.70),
            (1.5, 0.69), (0.0, 0.67), (-1.0, 0.645), (-1.6, 0.66), (-2.0, 0.70),
            (-3.0, 0.765), (-4.0, 0.83), (-5.0, 0.89), (-6.0, 0.955),
            (-6.8, 1.01), (-7.2, 1.08), (TAIL_X, 1.16)])
# top centreline of the hull loft (nose crown / cockpit deck / boom top)
ZT = Curve([(NOSE_X, TIP_Z), (4.97, 1.38), (4.85, 1.475), (4.5, 1.60), (4.0, 1.765), (3.62, 1.885),
            (3.62, 1.885), (3.30, 1.50), (3.30, 1.50), (2.75, 1.50), (2.75, 1.50),
            (2.22, 1.97), (2.22, 1.97), (1.25, 1.97), (1.25, 1.97), (0.72, 2.25),
            (0.72, 2.25), (-2.2, 2.25), (-3.2, 2.17), (-4.1, 2.06), (-5.0, 1.93),
            (-6.0, 1.82), (-7.0, 1.72), (TAIL_X, 1.68)])
# maximum half width (vertical side)
W = Curve([(NOSE_X, 0.0), (4.985, 0.085), (4.9, 0.165), (4.75, 0.245), (4.5, 0.345), (4.25, 0.435),
           (4.0, 0.505), (3.8, 0.54), (3.6, 0.55), (0.0, 0.55), (-1.3, 0.55),
           (-2.6, 0.43), (-4.0, 0.31), (-5.0, 0.245), (-6.0, 0.185), (-7.0, 0.135),
           (TAIL_X, 0.115)])
# crease height (top of vertical side / maximum-width line)
ZC = Curve([(NOSE_X, TIP_Z), (4.9, 1.24), (4.5, 1.18), (4.0, 1.13), (3.65, 1.12),
            (3.65, 1.12), (0.6, 2.18), (0.6, 2.18), (-1.45, 2.05), (-2.6, 1.88),
            (-4.0, 1.69), (-4.7, 1.60), (-6.0, 1.50), (-7.0, 1.44), (TAIL_X, 1.42)])
# shoulder: half width and height (canopy sill under the glazing)
WS = Curve([(NOSE_X, 0.0), (4.985, 0.055), (4.9, 0.11), (4.5, 0.235), (4.0, 0.34), (3.62, 0.399),
            (3.62, 0.399), (3.30, 0.50), (3.30, 0.50), (0.72, 0.528), (0.72, 0.528),
            (0.45, 0.545), (-1.3, 0.545), (-2.6, 0.33), (-4.0, 0.20), (-5.0, 0.15),
            (-6.0, 0.115), (-7.0, 0.085), (TAIL_X, 0.07)])
# flat-bottom half width as a fraction of W
WBF = Curve([(NOSE_X, 0.55), (4.0, 0.62), (3.3, 0.70), (-1.3, 0.72), (-2.6, 0.60),
             (-4.0, 0.52), (TAIL_X, 0.5)])
# lower chamfer height (P2 above the bottom)
HL = Curve([(NOSE_X, 0.02), (4.9, 0.05), (4.5, 0.09), (3.6, 0.16), (3.0, 0.20), (-1.3, 0.20),
            (-2.6, 0.24), (-4.0, 0.26), (-6.0, 0.20), (TAIL_X, 0.14)])
# shoulder drop below the top centreline (crown of the top surface)
CROWN = Curve([(NOSE_X, 0.0), (4.9, 0.035), (4.5, 0.055), (3.62, 0.03), (3.62, 0.0), (0.45, 0.0),
               (-2.2, 0.0), (-3.2, 0.03), (-4.1, 0.05), (TAIL_X, 0.03)])
# corner radii
R1 = Curve([(NOSE_X, 0.02), (4.5, 0.10), (3.3, 0.11), (-2.0, 0.11), (-6.0, 0.07), (TAIL_X, 0.05)])
R2 = Curve([(NOSE_X, 0.02), (4.5, 0.12), (3.6, 0.10), (-2.0, 0.09), (-6.0, 0.06), (TAIL_X, 0.05)])
R3 = Curve([(NOSE_X, 0.02), (4.9, 0.12), (4.2, 0.14), (3.65, 0.06), (3.2, 0.030), (0.0, 0.030),
            (-2.6, 0.05), (TAIL_X, 0.04)])
R4 = Curve([(NOSE_X, 0.02), (4.9, 0.10), (4.0, 0.16), (3.62, 0.05), (3.3, 0.02), (0.45, 0.02),
            (-2.2, 0.03), (-3.5, 0.07), (TAIL_X, 0.05)])
R5 = Curve([(NOSE_X, 0.02), (4.9, 0.4), (3.62, 0.5), (3.60, 0.0), (-3.0, 0.0), (-3.5, 0.10),
            (TAIL_X, 0.06)])


def stations():
    """Fuselage stations: dense at the nose cap and at parameter breaks."""
    t = np.linspace(0, 1, 15)[1:]
    nose = NOSE_X - 0.42 * (t ** 2.0)            # quadratic clustering at the tip
    xs = list(nose)
    breaks = [3.62, 3.30, 2.75, 2.22, 1.25, 0.72, 0.45, 0.6, 3.65, -1.3, -1.45, -2.2, -2.6]
    xs += list(np.arange(4.5, TAIL_X, -0.125))
    for b in breaks:
        xs += [b + 0.012, b - 0.012]
    xs += [TAIL_X]
    xs = sorted(set(round(x, 4) for x in xs if TAIL_X <= x < NOSE_X - 1e-4), reverse=True)
    # drop stations that are closer than 6 mm to the previous one
    out = [xs[0]]
    for x in xs[1:]:
        if out[-1] - x > 0.006:
            out.append(x)
    return out


def half_corners(x):
    """The 6 corner points (y, z) of the half section at station x and their radii."""
    zb, zt, w = ZB(x), ZT(x), W(x)
    zc = min(max(ZC(x), zb + 0.02), zt - 0.01)
    zs = zt - CROWN(x)
    ws = min(WS(x), w)
    if 0.72 <= x <= 3.62:
        ws = min(plane_y(x, zs), w)
    zc = min(zc, zs - 0.005) if ws < w - 1e-4 else min(zc, zs)
    wb = w * WBF(x)
    zl = min(zb + HL(x), zc - 0.005)
    pts = [(0.0, zb), (wb, zb), (w, zl), (w, zc), (ws, zs), (0.0, zt)]
    rad = [0.0, R1(x), R2(x), R3(x), R4(x), R5(x)]
    return pts, rad


SEGS = [1, 4, 4, 3, 3, 6]        # arc segments at P0..P5 (per half; P0/P5 are on the axis)
EDIV = [3, 2, 3, 3, 3]           # edge subdivisions P0-P1 .. P4-P5


def ring(x):
    pts, rad = half_corners(x)
    # full polygon: P0, P1..P4 (port, +y), P5, P4'..P1' (starboard)
    full = [pts[0]] + pts[1:5] + [pts[5]] + [(-y, z) for (y, z) in reversed(pts[1:5])]
    radii = [rad[0]] + rad[1:5] + [rad[5]] + list(reversed(rad[1:5]))
    segs = [SEGS[0]] + SEGS[1:5] + [SEGS[5]] + list(reversed(SEGS[1:5]))
    ediv = EDIV + list(reversed(EDIV))
    r2 = mk.section_ring(full, radii, segs, ediv)
    return np.stack([np.full(len(r2), x), r2[:, 0], r2[:, 1]], 1)


def build_hull():
    xs = stations()
    rings = [ring(x) for x in xs]
    tip = np.tile(np.array([[NOSE_X, 0.0, TIP_Z]]), (len(rings[0]), 1))
    rings = [tip] + rings
    m = mk.loft(rings, closed=True, cap_end=True, mat="paint")
    # the deck under the glazing is the (dark) cockpit interior
    for i, f in enumerate(m.f):
        c = m.v[list(f)].mean(0)
        if 0.74 < c[0] < 3.60 and c[2] > ZT(c[0]) - 0.012 and abs(c[1]) < plane_y(c[0], c[2]) - 0.015:
            m.m[i] = "interior"
    return m


if __name__ == "__main__":
    m = build_hull()
    print("hull verts", len(m.v), "tris", m.tri_count(), m.bounds())
