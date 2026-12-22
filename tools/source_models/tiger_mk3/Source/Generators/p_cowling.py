"""Stage 4 — upper body with the main-gearbox doghouse, engine nacelles
(intake plenum box with convex FOD screen + engine barrel) and the wide aft
exhaust shroud with its two upward outlets.

Sources: Airbus HAD three-view (side: body seam z~2.95, doghouse top 3.56,
shroud slope; plan: screens x 0..-0.8 / y 0.55..0.87, shroud half width 0.75,
outlet ovals x -2.45..-3.3; front: doghouse +-0.47, screens to +-0.87) and
walk-around photographs of HAD F-BIF / Mk III F-ZWDC.
Outlet lip heights and the ejector gap are estimated from photographs.
"""
import math
import numpy as np
import meshkit as mk
from meshkit import Curve
import p_fuselage as pf

DECK_Z = 2.15          # buried base of the upper body (hull deck is 2.25)
BODY_Y0 = 0.546        # half width at z = 2.2 (hull shoulder)

# ------------------------------------------------------------ upper body --
BODY_TOP = Curve([(0.72, 3.03), (0.645, 3.035), (0.645, 3.035), (0.625, 3.30), (0.58, 3.45),
                  (0.50, 3.53), (0.36, 3.56), (-0.95, 3.56), (-1.25, 3.52), (-1.6, 3.37),
                  (-2.0, 3.12), (-2.22, 2.975), (-2.25, 2.95)])
# side tumblehome: continues the canopy plane at the rear bulkhead, then
# stands up to the doghouse wall and leans in again towards its tail
BODY_K = Curve([(0.72, 0.20), (0.38, 0.095), (-0.6, 0.095), (-1.4, 0.15), (-2.25, 0.25)])
BODY_R = Curve([(0.72, 0.035), (0.645, 0.035), (0.645, 0.035), (0.60, 0.10), (0.45, 0.13),
                (-1.2, 0.13), (-2.25, 0.09)])


def body_side_y(x, z):
    return BODY_Y0 - BODY_K(x) * (z - 2.2)


def body_ring(x):
    zt = BODY_TOP(x)
    yb = BODY_Y0 + BODY_K(x) * (2.2 - DECK_Z)
    yt = body_side_y(x, zt)
    full = [(0.0, DECK_Z), (yb, DECK_Z), (yt, zt), (0.0, zt + 0.012), (-yt, zt), (-yb, DECK_Z)]
    r = BODY_R(x)
    rad = [0, 0, r, 0, r, 0]
    segs = [1, 1, 6, 1, 6, 1]
    ediv = [2, 6, 4, 4, 6, 2]
    r2 = mk.section_ring(full, rad, segs, ediv)
    return np.stack([np.full(len(r2), x), r2[:, 0], r2[:, 1]], 1)


def build_body():
    xs = [0.72, 0.68, 0.647, 0.643, 0.635, 0.625, 0.61, 0.58, 0.54, 0.50, 0.43, 0.36, 0.25] + \
         list(np.arange(0.1, -2.2, -0.1)) + [-2.2, -2.25]
    rings = [body_ring(x) for x in xs]
    return mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="paint")


# ---------------------------------------------------------------- nacelle --
NAC_Y, NAC_Z = 0.61, 2.565          # engine axis
BARREL_R = 0.282
BOX_YI, BOX_YO = 0.42, 0.872        # intake box inner (buried) / outer face
BOX_Z0, BOX_Z1 = 2.265, 2.905
BOX_X0, BOX_X1 = 0.045, -0.86
SHEAR = 0.42                        # the box front leans back by this much per metre of height


def _shear(v):
    """Lean the intake box / screen back (top aft), fading to zero at its rear face."""
    f = np.clip((v[:, 0] - BOX_X1) / 0.36, 0.0, 1.0)
    f = f * f * (3 - 2 * f)
    v[:, 0] -= SHEAR * f * (v[:, 2] - BOX_Z0)
    return v


def build_intake_box(sd=1):
    cz = 0.5 * (BOX_Z0 + BOX_Z1)
    a, b = 0.5 * (BOX_YO - BOX_YI), 0.5 * (BOX_Z1 - BOX_Z0)
    xs = [BOX_X0, BOX_X0 - 0.006, BOX_X0 - 0.02, BOX_X0 - 0.045, BOX_X0 - 0.08, BOX_X0 - 0.13,
          BOX_X0 - 0.19] + list(np.linspace(-0.25, BOX_X1 + 0.02, 9)) + [BOX_X1]
    rings = []
    for x in xs:
        t = min((BOX_X0 - x) / 0.19, 1.0)
        s = 0.35 + 0.65 * math.sqrt(max(0.0, 1 - (1 - t) ** 2))     # bull-nose
        aa, bb = a * (0.55 + 0.45 * s), b * s
        if x <= BOX_X1 + 1e-6:
            aa, bb = aa - 0.012, bb - 0.012
        yo = BOX_YI + 2 * aa
        corners = [(BOX_YI, cz - bb), (yo, cz - bb), (yo, cz + bb), (BOX_YI, cz + bb)]
        r = min(0.105, 0.8 * min(aa, bb))
        r2 = mk.section_ring(corners, [0.02, r, r, 0.02], [1, 6, 6, 1], [5, 6, 5, 3])
        rings.append(np.stack([np.full(len(r2), x), sd * r2[:, 0], r2[:, 1]], 1))
    m = mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="paint_dark")
    _shear(m.v)
    return m


def build_screen(sd=1):
    """Convex FOD screen on the outer face of the intake box: mesh skin,
    perimeter frame and 2 x 2 stiffening bars (as on F-BIF / F-ZWDC)."""
    x0, x1 = -0.045, -0.585
    z0, z1 = BOX_Z0 + 0.075, BOX_Z1 - 0.05
    nu, nv = 21, 19
    bulge = 0.085
    P = np.zeros((nu, nv, 3))
    for i in range(nu):
        u = i / (nu - 1)
        for j in range(nv):
            v = j / (nv - 1)
            su, sv = 2 * u - 1, 2 * v - 1
            w = (1 - abs(su) ** 4) ** 0.5 * (1 - abs(sv) ** 4) ** 0.5
            z = z0 + (z1 - z0) * v
            y = BOX_YO - 0.012 + bulge * w
            P[i, j] = (x0 + (x1 - x0) * u, sd * y, z)
    V = P.reshape(-1, 3)
    _shear(V)
    P = V.reshape(nu, nv, 3)
    skin = mk.grid_surface(P, "screen", flip=(sd > 0))
    bars = mk.Mesh()
    per = np.vstack([P[:, 0], P[-1, 1:], P[::-1, -1][1:], P[0, ::-1][1:]])
    bars.merge(mk.tube(np.vstack([per, per[:1]]), 0.016, 8, caps=False, mat="paint_dark"))
    for i in (7, 13):
        bars.merge(mk.tube(P[i, :], 0.009, 6, caps=False, mat="paint_dark"))
    for j in (6, 12):
        bars.merge(mk.tube(P[:, j], 0.009, 6, caps=False, mat="paint_dark"))
    return skin, bars


def build_barrel(sd=1):
    """Engine barrel between the intake box and the exhaust shroud."""
    R = BARREL_R
    prof = [(R - 0.03, 0.72), (R - 0.004, 0.845), (R + 0.012, 0.850), (R + 0.012, 0.885),
            (R, 0.890), (R, 1.18), (R + 0.008, 1.185), (R + 0.008, 1.205), (R, 1.21),
            (R, 1.36), (R - 0.012, 1.45), (R - 0.045, 1.56), (R - 0.10, 1.70), (R - 0.15, 1.86)]
    prof = [(r, -x) for r, x in prof]
    m = mk.lathe(prof, 40, axis="x", origin=(0, sd * NAC_Y, NAC_Z), mat="paint", cap_end=True)
    m.orient_outward(center=(-1.2, sd * NAC_Y, NAC_Z))
    for lx in (-1.00, -1.30):
        m.merge(mk.box((0.07, 0.012, 0.03), (lx, sd * (NAC_Y + R + 0.002), NAC_Z - 0.03),
                       bevel=0.004, mat="metal_dark"))
    return m


# ----------------------------------------------------- aft exhaust shroud --
SH_X0, SH_X1 = -1.50, -4.10
SH_HW = Curve([(-1.50, 0.745), (-1.62, 0.762), (-2.0, 0.757), (-2.6, 0.70), (-3.2, 0.60),
               (-3.45, 0.50), (-3.8, 0.375), (SH_X1, 0.30)])
SH_TOP = Curve([(-1.50, 2.925), (-1.62, 2.94), (-2.25, 2.85), (-3.0, 2.645), (-3.8, 2.405),
                (-3.98, 2.27), (SH_X1, 2.065)])
SH_ZL = Curve([(-1.5, 2.21), (-2.6, 2.03), (-3.5, 1.87), (SH_X1, 1.72)], "lin")


def shroud_ring(x, inset=0.0):
    hw, zt, zl = SH_HW(x) - inset, SH_TOP(x) - inset, SH_ZL(x) + inset
    wi = max(pf.W(x) - 0.03, 0.05)
    zb = min(pf.ZC(x) - 0.06, zl - 0.03)
    h = zt - zl
    # each engine lobe rolls over with a large radius (drum-like front)
    rs = min(0.30 * mk.smoothstep(-4.0, -3.0, x) + 0.06, 0.45 * h, 0.5 * hw)
    half = [(0.0, zb), (wi, zb), (hw, zl), (hw - 0.02, zt)]
    full = half + [(0.0, zt + 0.01), (-(hw - 0.02), zt), (-hw, zl), (-wi, zb)]
    rad = [0, 0.02, 0.10, rs, 0, rs, 0.10, 0.02]
    segs = [1, 1, 4, 8, 1, 8, 4, 1]
    ediv = [2, 3, 5, 6, 6, 5, 3, 2]
    r2 = mk.section_ring(full, rad, segs, ediv)
    return np.stack([np.full(len(r2), x), r2[:, 0], r2[:, 1]], 1)


def build_shroud():
    xs = [SH_X0, SH_X0 - 0.012, SH_X0 - 0.035, SH_X0 - 0.07, -1.62, -1.72] + \
         list(np.arange(-1.85, -3.75, -0.1)) + [-3.8, -3.86, -3.92, -3.98, -4.04, SH_X1]
    rings = []
    for i, x in enumerate(xs):
        inset = (0.045, 0.022, 0.007, 0.0)[i] if i < 4 else 0.0
        rings.append(shroud_ring(x, inset))
    return mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="paint")


def build_ejector(sd=1):
    """Dark annular gap where the engine barrel enters the shroud (ejector
    that draws cooling air into the exhaust mixer)."""
    R = BARREL_R
    x0 = SH_X0 - 0.040
    c = np.array([x0, sd * NAC_Y, NAC_Z])
    prof = [(R + 0.10, 0.0), (R + 0.105, 0.012), (R + 0.095, 0.024), (R + 0.082, 0.016),
            (R + 0.075, 0.0), (R + 0.055, -0.03), (R + 0.045, -0.30)]
    # collar seen from outside: lip bulges forward, sleeve faces outward
    m = mk.lathe(prof[:5], 40, axis="x", origin=tuple(c), mat="paint").orient_toward((1, 0, 0))
    m.merge(mk.lathe(prof[4:], 40, axis="x", origin=tuple(c), mat="exhaust").orient_toward((-1, 0, 0)))
    back = mk.lathe([(R + 0.045, -0.30), (R - 0.16, -0.30)], 40, axis="x", origin=tuple(c),
                    mat="exhaust").orient_toward((1, 0, 0))
    m.merge(back)
    return m


OUT_C = (-2.88, 0.405)
OUT_A, OUT_B = 0.43, 0.245


def build_exhaust(sd=1):
    """Upward exhaust outlet in the sloping shroud roof: raised lip (taller on
    the outboard / forward side) and a dark duct with splitter vanes."""
    n = 40
    cx, cy = OUT_C[0], sd * OUT_C[1]

    def ring(sc, dz, lip=0.0):
        p = mk.superellipse(OUT_A * sc, OUT_B * sc, n, e=2.5)
        x = cx + p[:, 0]
        y = cy + sd * p[:, 1]
        base = np.array([SH_TOP(xx) for xx in x])
        ang = np.arctan2(p[:, 1] / OUT_B, p[:, 0] / OUT_A)
        k = np.clip(np.cos(ang - math.radians(50)), 0, 1) ** 1.5
        return np.stack([x, y, base + dz + lip * k], 1)

    outer = [ring(1.10, -0.04), ring(1.085, 0.02, 0.085), ring(1.05, 0.04, 0.10),
             ring(1.00, 0.04, 0.10), ring(0.97, 0.02, 0.085)]
    m = mk.loft(outer, closed=True, mat="paint")
    m.orient_toward((0, 0, 1))
    inner = [ring(0.97, 0.02, 0.085), ring(0.955, -0.05), ring(0.93, -0.22), ring(0.80, -0.36)]
    duct = mk.loft(inner, closed=True, mat="exhaust").orient_toward((0, 0, 1))
    duct.merge(mk.poly_face(inner[-1], "exhaust").orient_toward((0, 0, 1)))
    m.merge(duct)
    for fx in (-0.33, 0.0, 0.33):
        x = cx + fx * OUT_A * 1.6 * 0.5
        hy = OUT_B * 0.93 * math.sqrt(max(0.05, 1 - (fx * 0.8) ** 2))
        z = SH_TOP(x) - 0.07
        m.merge(mk.box((0.012, 2 * hy, 0.16), (x, cy, z - 0.05), mat="exhaust"))
    return m


def add(obj, root, mats, coll):
    obj(build_body(), "Cowling_Gearbox", sharp_deg=30)
    obj(build_shroud(), "Cowling_AftShroud", sharp_deg=32)
    for sd, tag in ((1, "L"), (-1, "R")):
        obj(build_intake_box(sd), "Nacelle_Intake_%s" % tag, sharp_deg=35)
        obj(build_barrel(sd), "Nacelle_%s" % tag, sharp_deg=35)
        skin, bars = build_screen(sd)
        obj(skin, "IntakeScreen_%s" % tag, sharp_deg=60)
        obj(bars, "IntakeFrame_%s" % tag, sharp_deg=50)
        obj(build_ejector(sd), "ExhaustEjector_%s" % tag, sharp_deg=40)
        obj(build_exhaust(sd), "Exhaust_%s" % tag, sharp_deg=40)
