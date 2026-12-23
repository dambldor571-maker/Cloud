"""Stage 8 — fixed tail-dragger landing gear.

Main units: long oleo strut from a fairing on the cockpit side down to the
axle, plus a trailing arm from a stub fairing at the lower fuselage; ribbed
tyres on recessed hubs.  Tail unit: castoring wheel on a fork under the
ventral fin.  Positions from the Airbus three-view (track 2.38 m).
"""
import math
import numpy as np
import meshkit as mk

MAIN_AXLE = np.array([1.39, 1.19, 0.292])      # port wheel centre
MAIN_R, MAIN_W = 0.292, 0.205
TAIL_AXLE = np.array([-6.17, 0.0, 0.19])
TAIL_R, TAIL_W = 0.19, 0.125
UPPER_PIVOT = np.array([2.06, 0.585, 1.585])   # oleo upper attachment (on the tumblehome panel)
LOWER_PIVOT = np.array([2.02, 0.80, 0.745])    # trailing-arm pivot at the stub end


def tyre_profile(R, W, hub_r, grooves=4):
    """Half cross-section (r, y) of a ribbed aircraft tyre, from bead to bead."""
    pts = []
    sw = W / 2
    # sidewall up, shoulder, crown with circumferential grooves, mirrored
    side = [(hub_r, sw * 0.70), (hub_r + 0.012, sw * 0.86), (R * 0.72, sw * 1.0), (R * 0.86, sw * 0.97),
            (R * 0.945, sw * 0.82), (R * 0.985, sw * 0.62)]
    crown = []
    gw = 0.008
    n = grooves
    ys = np.linspace(sw * 0.50, -sw * 0.50, n)
    last_y = sw * 0.62
    for y in ys:
        rr = R - 0.012 * (abs(y) / sw) ** 2
        crown += [(rr, y + gw), (rr - 0.006, y + gw * 0.6), (rr - 0.006, y - gw * 0.6), (rr, y - gw)]
    prof = side + crown + [(r, -y) for (r, y) in reversed(side)]
    return prof


def wheel(R, W, mat_tyre="rubber", segs=48):
    """Wheel centred at the origin, axle along Y."""
    hub_r = R * 0.47
    m = mk.Mesh()
    prof = tyre_profile(R, W, hub_r)
    t = mk.lathe([(r, y) for r, y in prof], segs, "y", (0, 0, 0), mat_tyre)
    m.merge(t)
    # recessed hub discs on both faces
    for sd in (1, -1):
        y0 = sd * W / 2 * 0.70
        disc = [(hub_r, y0), (hub_r * 0.92, sd * (W / 2 * 0.50)), (hub_r * 0.55, sd * (W / 2 * 0.36)),
                (hub_r * 0.42, sd * (W / 2 * 0.52)), (hub_r * 0.20, sd * (W / 2 * 0.56)),
                (1e-4, sd * (W / 2 * 0.56))]
        d = mk.lathe(disc, segs, "y", (0, 0, 0), "metal_dark").orient_toward((0, sd, 0))
        m.merge(d)
        m.merge(mk.bolt_circle((0, sd * (W / 2 * 0.47), 0), (0, sd, 0), hub_r * 0.72, 8, 0.008, 0.006, "metal"))
    return m


def wheel_lod(R, W, segs, coarse=False):
    """Low-polygon wheel for the far LODs: a clean lathe instead of a decimated master wheel, so the
    tyre stays round.  The profile uses points of the master profile (tyre_profile / wheel), so the
    surface coincides with the master wheel and its colours transfer onto it without misses."""
    hub_r = R * 0.47
    sw = W / 2
    side = [(hub_r, sw * 0.70), (hub_r + 0.012, sw * 0.86), (R * 0.72, sw * 1.0), (R * 0.86, sw * 0.97),
            (R * 0.945, sw * 0.82), (R * 0.985, sw * 0.62)]
    if coarse:
        side = [side[0], side[2], side[4]]
    crown = [(R - 0.003, sw * 0.50), (R, 0.0), (R - 0.003, -sw * 0.50)]
    m = mk.lathe(side + crown + [(r, -y) for (r, y) in reversed(side)], segs, "y", (0, 0, 0), "rubber")
    for sd in (1, -1):
        disc = [(hub_r, sd * sw * 0.70), (hub_r * 0.92, sd * sw * 0.50), (hub_r * 0.55, sd * sw * 0.36),
                (hub_r * 0.42, sd * sw * 0.52), (1e-4, sd * sw * 0.56)]
        if coarse:
            disc = [disc[0], disc[2], disc[4]]
        m.merge(mk.lathe(disc, segs, "y", (0, 0, 0), "metal_dark").orient_toward((0, sd, 0)))
    return m


def oleo(top, bottom, r_cyl=0.050, r_rod=0.030, split=0.42, mat_cyl="metal_dark"):
    """Shock strut: chrome rod at the top end, cylinder below, collars."""
    top, bottom = np.asarray(top, float), np.asarray(bottom, float)
    d = bottom - top
    L = np.linalg.norm(d)
    d /= L
    m = mk.Mesh()
    s = split * L
    m.merge(mk.tube([top, top + d * (s + 0.04)], r_rod, 14, mat="metal_bare"))
    prof = [(r_cyl * 0.80, s - 0.015), (r_cyl * 1.12, s), (r_cyl * 1.12, s + 0.05), (r_cyl, s + 0.06),
            (r_cyl, L * 0.80), (r_cyl * 1.15, L * 0.80 + 0.01), (r_cyl * 1.15, L * 0.80 + 0.07),
            (r_cyl, L * 0.80 + 0.08), (r_cyl, L - 0.03), (r_cyl * 0.7, L)]
    u, v, w = mk.frame_from_dir(d)
    rings = [mk.ring_on_frame(mk.circle(r, 18), top + d * h, u, v) for r, h in prof]
    m.merge(mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat=mat_cyl))
    return m


def teardrop(center, length, width, height, mat="paint", yaw=0.0, n=24):
    """Small teardrop fairing (blunt nose forward)."""
    xs = np.linspace(0, 1, 15)
    rings = []
    for t in xs:
        # blunt front, pointed rear
        s = (math.sin(math.pi * t ** 0.62)) ** 0.75 if 0 < t < 1 else 0.0
        s = max(s, 0.02)
        p = mk.superellipse(width / 2 * s, height / 2 * s, n, e=2.3)
        rings.append(np.stack([np.full(n, length * (0.42 - t)), p[:, 0], p[:, 1]], 1))
    m = mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat=mat)
    if yaw:
        m.rotate("z", yaw)
    m.translate(center)
    return m


def main_unit(sd=1):
    """Everything of one main gear leg except the wheel (port geometry, mirrored by sd)."""
    S = np.array([1, sd, 1.0])
    axle = MAIN_AXLE * S
    up = UPPER_PIVOT * S
    lo = LOWER_PIVOT * S
    hubc = axle - np.array([0, sd * (MAIN_W / 2 + 0.035), 0])      # inboard end of the axle
    m = mk.Mesh()
    # axle stub
    m.merge(mk.tube([hubc - np.array([0, sd * 0.02, 0]), axle + np.array([0, sd * 0.03, 0])], 0.034, 14,
                    mat="metal_dark"))
    m.merge(mk.sphere(0.058, 16, 10, hubc, "metal_dark"))
    # trailing arm (drag strut) from the stub fairing to the axle
    arm = oleo(lo, hubc, r_cyl=0.048, r_rod=0.036, split=0.16)
    m.merge(arm)
    # main oleo from the upper fairing down to the arm end
    foot = hubc + (lo - hubc) / np.linalg.norm(lo - hubc) * 0.10 + np.array([0, 0, 0.035])
    m.merge(oleo(up, foot, r_cyl=0.052, r_rod=0.030, split=0.33))
    m.merge(mk.sphere(0.062, 16, 10, foot, "metal_dark"))
    # brake line along the oleo
    d = foot - up
    a = up + d * 0.38 + np.array([0.05, 0, 0.0])
    b = up + d * 0.93 + np.array([0.06, 0, 0.0])
    m.merge(mk.tube(mk.smooth_path([a, (a + b) / 2 + np.array([0.035, 0, 0.0]), b, hubc + np.array([0.03, 0, 0.03])], 14),
                    0.007, 6, mat="rubber"))
    # torque / wire-deflector blade under the arm
    p = hubc + (lo - hubc) * 0.18
    blade = np.array([p + (0.02, 0, -0.03), p + (0.22, 0, -0.10), p + (0.30, 0, -0.23), p + (0.06, 0, -0.13)])
    m.merge(mk.solidify_poly(blade, 0.012, "metal_dark"))
    # tie-down ring
    ringc = lo + np.array([-0.05, sd * 0.045, 0.01])
    th = np.linspace(0, math.tau, 13)
    m.merge(mk.tube(np.stack([ringc[0] + 0.028 * np.cos(th), np.full(13, ringc[1]), ringc[2] - 0.03 + 0.028 * np.sin(th)], 1),
                    0.005, 6, caps=False, mat="metal_bare"))
    return m


def main_fairings(sd=1):
    S = np.array([1, sd, 1.0])
    m = mk.Mesh()
    up = UPPER_PIVOT * S
    lo = LOWER_PIVOT * S
    # upper attachment fairing
    f = teardrop((0, 0, 0), 0.46, 0.17, 0.20, "paint")
    f.rotate("y", math.radians(22)).translate(up + np.array([0.02, -sd * 0.035, 0.02]))
    m.merge(f)
    # stub beam + long lower fairing with the arm pivot
    m.merge(mk.tube([lo * np.array([1, 0.55, 1]) + np.array([0, 0, 0.0]), lo + np.array([0, sd * 0.03, 0])], 0.055, 14,
                    mat="paint"))
    f2 = teardrop((0, 0, 0), 0.86, 0.19, 0.18, "paint")
    f2.rotate("y", math.radians(-4)).translate(lo + np.array([-0.05, -sd * 0.02, 0.01]))
    m.merge(f2)
    return m


def tail_unit():
    m = mk.Mesh()
    top = np.array([-5.93, 0.0, 0.50])
    # castor housing, fork and axle
    m.merge(mk.cylinder(0.045, 0.14, 14, "z", top + np.array([0, 0, -0.10]), "metal_dark", bevel=0.006))
    for sd in (1, -1):
        y = sd * (TAIL_W / 2 + 0.022)
        path = [top + (0, y * 0.6, -0.10), top + (-0.05, y, -0.16), TAIL_AXLE + (0.0, y, 0.0)]
        m.merge(mk.tube(mk.smooth_path(path, 10), 0.020, 10, mat="metal_dark"))
    m.merge(mk.tube([TAIL_AXLE + (0, -TAIL_W / 2 - 0.035, 0), TAIL_AXLE + (0, TAIL_W / 2 + 0.035, 0)], 0.016, 10,
                    mat="metal"))
    return m


def add(obj, root, mats, coll):
    import bscene
    for sd, tag in ((1, "L"), (-1, "R")):
        S = np.array([1, sd, 1.0])
        obj(main_fairings(sd), "Gear_MainFairing_%s" % tag, sharp_deg=40)
        obj(main_unit(sd), "Gear_MainLeg_%s" % tag, sharp_deg=35)
        w = wheel(MAIN_R, MAIN_W).translate(MAIN_AXLE * S)
        obj(w, "Gear_MainWheel_%s" % tag, origin=MAIN_AXLE * S, sharp_deg=35)
    obj(tail_unit(), "Gear_TailLeg", sharp_deg=35)
    obj(wheel(TAIL_R, TAIL_W, segs=36).translate(TAIL_AXLE), "Gear_TailWheel", origin=TAIL_AXLE, sharp_deg=35)
