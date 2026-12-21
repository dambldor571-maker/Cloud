"""Stage 4 — main gearbox cowling, engine nacelles with intake screens,
exhaust shroud / aft fairing with upward exhausts and deflector plates.

Reference: Airbus HAD three-view (stations, heights) + walk-around photos of
the MTR390-E installation (rounded intake barrels with convex FOD screens,
large aft shroud tapering onto the tail boom, exhaust turned upwards).
"""
import math
import numpy as np
import meshkit as mk
from meshkit import Curve

DECK_Z = 2.20

# ---------------------------------------------------------------- cowling --
COWL_TOP = Curve([(0.70, 3.02), (0.66, 3.16), (0.60, 3.31), (0.50, 3.46), (0.36, 3.535), (0.15, 3.56),
                  (-0.90, 3.56), (-1.20, 3.525), (-1.60, 3.37), (-2.00, 3.12), (-2.24, 2.96),
                  (-2.30, 2.90)])
COWL_HW = Curve([(0.70, 0.36), (0.45, 0.44), (-1.3, 0.46), (-2.3, 0.42)])      # half width at base
COWL_TOPW = Curve([(0.70, 0.24), (0.3, 0.27), (-1.2, 0.27), (-2.3, 0.22)])    # half width of flat top


def cowl_ring(x):
    zt = COWL_TOP(x)
    hw, tw = COWL_HW(x), COWL_TOPW(x)
    zsh = zt - min(0.24, (zt - DECK_Z) * 0.35)          # shoulder height
    wsh = tw + (hw - tw) * 0.72
    half = [(0.0, DECK_Z - 0.1), (hw, DECK_Z - 0.1), (wsh, zsh), (tw, zt)]
    full = half + [(-y, z) for (y, z) in reversed(half[1:])]
    rad = [0, 0.0, 0.10, 0.07, 0.07, 0.10, 0.0]
    segs = [1, 1, 5, 4, 4, 5, 1]
    ediv = [1, 4, 2, 3, 2, 4, 1]
    r2 = mk.section_ring(full, rad, segs, ediv)
    return np.stack([np.full(len(r2), x), r2[:, 0], r2[:, 1]], 1)


def build_cowling():
    xs = [0.70, 0.68, 0.66, 0.63, 0.60, 0.55, 0.50, 0.43, 0.36, 0.25, 0.15] + \
         list(np.arange(0.0, -2.3, -0.1)) + [-2.3]
    rings = [cowl_ring(x) for x in xs]
    return mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="paint")


# ---------------------------------------------------------------- nacelle --
NAC_Y, NAC_Z = 0.585, 2.59          # barrel axis
NAC_A, NAC_B = 0.285, 0.335         # half width / half height


def barrel_ring(x, sd=1, n=40):
    """Engine barrel section at station x (superellipse, slightly egg shaped)."""
    # nose lip 0.08 -> full size by -0.12 ; tail closes -1.25 -> -1.55
    if x > -0.12:
        t = (0.08 - x) / 0.20
        s = math.sqrt(max(1e-4, 1 - (1 - t) ** 2)) * 0.25 + 0.75
    elif x < -1.2:
        t = min((-1.2 - x) / 0.36, 1.0)
        s = math.sqrt(max(1e-4, 1 - t * t * 0.85))
    else:
        s = 1.0
    p = mk.superellipse(NAC_A * s, NAC_B * s, n, e=2.7)
    return np.stack([np.full(n, x), sd * (NAC_Y + p[:, 0]), NAC_Z + p[:, 1]], 1)


def build_barrel(sd=1):
    xs = [0.08, 0.07, 0.05, 0.02, -0.03, -0.12] + list(np.arange(-0.25, -1.2, -0.12)) + \
         [-1.2, -1.3, -1.4, -1.48, -1.53, -1.56]
    rings = [barrel_ring(x, sd) for x in xs]
    m = mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="paint")
    return m


def barrel_surface(x, ang, sd=1):
    """Point on the barrel skin: ang measured from +y (outboard) towards +z."""
    c, s = math.cos(ang), math.sin(ang)
    e = 2.7
    px = NAC_A * (abs(c) ** (2 / e)) * (1 if c >= 0 else -1)
    pz = NAC_B * (abs(s) ** (2 / e)) * (1 if s >= 0 else -1)
    return np.array([x, sd * (NAC_Y + px), NAC_Z + pz])


def build_screen(sd=1):
    """Convex FOD screen over the intake: frame, ribs and the mesh skin."""
    x0, x1 = 0.035, -0.86
    a0, a1 = math.radians(-62), math.radians(78)
    nu, nv = 18, 22
    bulge = 0.075
    P = np.zeros((nu, nv, 3))
    for i in range(nu):
        u = i / (nu - 1)
        for j in range(nv):
            v = j / (nv - 1)
            ang = a0 + (a1 - a0) * v
            # skewed patch: the screen runs from low-front to high-rear
            x = x0 + (x1 - x0) * u + 0.10 * (v - 0.5)
            base = barrel_surface(min(x, 0.02), ang, sd)
            n = base - np.array([x, sd * NAC_Y, NAC_Z])
            n[0] = 0
            n /= np.linalg.norm(n)
            w = (1 - abs(2 * u - 1) ** 3.0) ** 0.6 * (1 - abs(2 * v - 1) ** 3.0) ** 0.6
            P[i, j] = base + n * (0.012 + bulge * w)
    skin = mk.grid_surface(P, "screen", flip=(sd < 0))
    bars = mk.Mesh()
    r = 0.011
    # perimeter frame
    per = np.vstack([P[:, 0], P[-1, 1:], P[::-1, -1][1:], P[0, ::-1][1:]])
    bars.merge(mk.tube(np.vstack([per, per[:1]]), r * 1.3, 8, caps=False, mat="paint"))
    for i in (4, 8, 13):                       # ribs across
        bars.merge(mk.tube(P[i, :], r, 6, caps=False, mat="paint"))
    for j in (7, 14):                          # longitudinal ribs
        bars.merge(mk.tube(P[:, j], r, 6, caps=False, mat="paint"))
    return skin, bars


# ----------------------------------------------------- shroud / aft fairing --
SH_TOP = Curve([(-1.38, 2.86), (-1.55, 2.925), (-1.9, 2.94), (-2.25, 2.92), (-2.35, 2.86),
                (-3.0, 2.68), (-3.5, 2.535), (-3.85, 2.40), (-4.02, 2.24), (-4.14, 2.07)])
SH_HW = Curve([(-1.38, 0.72), (-1.55, 0.80), (-2.3, 0.79), (-2.7, 0.69), (-3.1, 0.56),
               (-3.6, 0.405), (-4.14, 0.305)])
SH_BOT = Curve([(-1.38, 2.08), (-2.6, 1.90), (-4.14, 1.70)], "lin")


def shroud_ring(x):
    zt, hw, zb = SH_TOP(x), SH_HW(x), SH_BOT(x)
    h = zt - zb
    # valley between the two engine shoulders fades out towards the boom
    val = 0.05 * mk.smoothstep(-3.2, -2.2, x)
    half = [(0.0, zb), (hw * 0.80, zb), (hw, zb + 0.28 * h), (hw, zb + 0.62 * h),
            (hw * 0.62, zt), (0.0, zt - val)]
    full = half + [(-y, z) for (y, z) in reversed(half[1:5])]
    r_sh = min(0.17, 0.3 * h)
    rad = [0, 0.05, 0.10, r_sh, r_sh, 0.25, r_sh, r_sh, 0.10, 0.05]
    segs = [1, 2, 3, 5, 5, 4, 5, 5, 3, 2]
    ediv = [2, 1, 2, 2, 3, 3, 2, 2, 1, 2]
    r2 = mk.section_ring(full, rad, segs, ediv)
    return np.stack([np.full(len(r2), x), r2[:, 0], r2[:, 1]], 1)


def build_shroud():
    xs = [-1.38, -1.42, -1.48, -1.55, -1.65] + list(np.arange(-1.8, -3.85, -0.15)) + \
         [-3.85, -3.94, -4.02, -4.08, -4.14]
    rings = [shroud_ring(x) for x in xs]
    return mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="paint")


def build_exhaust(sd=1):
    """Upward exhaust outlet: raised lip ring + dark duct."""
    cx, cy = -1.92, sd * 0.40
    a, b = 0.40, 0.205
    zt = SH_TOP(cx)
    lip = []
    for dz, sc in ((-0.05, 1.04), (0.035, 1.04), (0.05, 1.0), (0.035, 0.93), (-0.30, 0.90)):
        p = mk.superellipse(a * sc, b * sc, 32, e=2.6)
        lip.append(np.stack([cx + p[:, 0], cy + p[:, 1], np.full(32, zt + dz)], 1))
    m = mk.loft(lip[:4], closed=True, mat="exhaust")
    duct = mk.loft(lip[3:], closed=True, cap_end=True, mat="exhaust")
    m.merge(duct)
    return m


def build_deflector(sd=1):
    """Flat deflector plate carried on brackets above the aft shroud shoulder."""
    pts = np.array([(-2.30, 0.50, 3.02), (-2.30, 0.86, 2.93), (-2.92, 0.80, 2.80), (-2.92, 0.46, 2.88)])
    pts[:, 1] *= sd
    plate = mk.solidify_poly(mk.resample_closed(pts, 4) if False else pts, 0.014, "paint")
    for bx in (-2.42, -2.80):
        for by in (0.56, 0.76):
            top = np.array([bx, sd * by, 2.99 - (by - 0.5) * 0.25 + (bx + 2.3) * 0.2])
            bot = top + np.array([0, 0, -0.16])
            plate.merge(mk.tube([bot, top], 0.012, 6, mat="paint"))
    return plate


def add(obj, root, mats, coll):
    obj(build_cowling(), "Cowling_Gearbox", sharp_deg=30)
    obj(build_shroud(), "Cowling_AftShroud", sharp_deg=32)
    for sd, tag in ((1, "L"), (-1, "R")):
        obj(build_barrel(sd), "Nacelle_%s" % tag, sharp_deg=35)
        skin, bars = build_screen(sd)
        obj(skin, "IntakeScreen_%s" % tag, sharp_deg=60)
        obj(bars, "IntakeFrame_%s" % tag, sharp_deg=50)
        obj(build_exhaust(sd), "Exhaust_%s" % tag, sharp_deg=40)
        obj(build_deflector(sd), "ExhaustDeflector_%s" % tag, sharp_deg=30)
