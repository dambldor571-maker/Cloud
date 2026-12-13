# Load-bearing gear: vest and chest pouches, war belt and its pouches,
# backpack with shoulder straps, knee pads, armbands, shoulder pockets.
import numpy as np
from sdf import *
from body import Body
import rig
from rig import J, lean, torso_surface, STRAP_X, STRAP_HALF, VEST_OFF, STRAP_OFF, STRAP_LIFT, GRIP_Y
from garments import clip_y

BELT_OFF = 0.019          # belt outer face over the trouser surface
_trou = rig.torso.inflate(0.003)


def belt_y(x, z):
    """Belt centre height: follows the pelvis (right hip higher, front lower)."""
    return 1.078 - 0.055 * x - 0.10 * z


def az_for_x(y, x_target, off=0.0):
    best, ba = 9.0, 0.0
    for az in np.linspace(-80, 80, 321):
        p, _ = torso_surface(y, az, off)
        if abs(p[0] - x_target) < best:
            best, ba = abs(p[0] - x_target), az
    return ba


def surf_frame(y, az, off):
    """Point on the torso surface pushed out by `off`, and a frame whose
    columns are (side, up, outward normal)."""
    p, n = torso_surface(y, az, off)
    # tilt the normal with the lean of the torso
    e = 0.01
    p2, _ = torso_surface(y + e, az, off)
    up = unit(p2 - p)
    n = unit(n - up * (n @ up))
    side = np.cross(up, n)
    return p, np.stack([side, up, n], axis=1)


def strap_path(pts, width, thick, k=0.004):
    """Flat webbing along points given as (position, outward normal)."""
    segs = []
    for (p0, n0), (p1, n1) in zip(pts[:-1], pts[1:]):
        al = unit(p1 - p0)
        n = unit((n0 + n1) / 2 - al * ((n0 + n1) / 2 @ al))
        side = np.cross(n, al)
        Rm = np.stack([side, n, al], axis=1)
        ln = np.linalg.norm(p1 - p0)
        segs.append(rbox((p0 + p1) / 2, (width / 2, thick / 2, ln / 2 + thick / 2), thick * 0.45, Rm))
    return union(segs, k)


# ------------------------------------------------------------------- vest
def vest_shape():
    base = rig.trunk
    fr = rbox(V(-0.003, 1.327, 0.17 + lean(1.33)), (0.136, 0.140, 0.17), 0.034)
    # gently curved lower edge and a shallow scoop under the throat
    fr = fr.isect(region(lambda X, Y, Z: (1.187 + 1.1 * (X + 0.003) ** 2) - Y), 0.01)
    fr = fr.isect(region(lambda X, Y, Z: Y - (1.470 - 0.030 * np.exp(-((X + 0.0) / 0.055) ** 2))), 0.01)
    front = base.inflate(VEST_OFF).isect(fr, 0.008)
    br = rbox(V(-0.003, 1.347, -0.14 + lean(1.33)), (0.136, 0.158, 0.17), 0.034)
    back = base.inflate(VEST_OFF).isect(br, 0.008)
    cum = clip_y(rig.torso.inflate(0.015), 1.200, 1.338, k=0.007)
    straps = []
    for sg in (-1, 1):
        sl = slab(V(sg * STRAP_X, 0, 0), V(1, 0, 0), 0.041)
        straps.append(base.inflate(0.012).isect(sl, 0.006).isect(above(1.40), 0.004))
    lo, hi = V(-0.22, 1.17, -0.20), V(0.22, 1.60, 0.26)
    return front.bounded(lo, hi), back.bounded(lo, hi), cum.bounded(lo, hi), [s.bounded(lo, hi) for s in straps]


def make_vest():
    b = Body('vest', 'Vest', 0.0025)
    front, back, cum, straps = vest_shape()
    b.u(cum, 'vest_side')
    b.u(front, 'vest', k=0.004)
    b.u(back, 'vest', k=0.004)
    for s in straps:
        b.u(s, 'vest_strap', k=0.006)
    # blank hook-and-loop field across the upper chest
    p, Rm = surf_frame(1.414, 0.0, VEST_OFF)
    vel = rig.trunk.inflate(VEST_OFF + 0.0022).isect(rbox(p, (0.086, 0.027, 0.05), 0.006, Rm), 0.002)
    b.u(vel.bounded(p - 0.12, p + 0.12), 'velcro', k=0.001)
    b.meta = dict(front=front)
    return b


def vest_solid():
    front, back, cum, straps = vest_shape()
    return union([front, back, cum] + straps)


# ------------------------------------------------------------ chest pouches
def _soft_pouch(c, half, r, Rm, bulge=1.0):
    box = rbox(c, half, r, Rm)
    bl = ellipsoid(c + Rm[:, 2] * half[2] * 0.25, (half[0] * 0.86, half[1] * 0.88, half[2] * (0.95 + 0.25 * bulge)), Rm)
    return box.union(bl, 0.012)


def make_vest_pouches():
    out = []
    y = 1.258
    specs = [(-0.089, 'closed', 0.0), (0.001, 'open', 1.5), (0.090, 'open', -2.0)]
    for i, (x, kind, tilt) in enumerate(specs):
        b = Body('vpouch%d' % i, 'VestPouches', 0.0018)
        az = az_for_x(y, x, VEST_OFF)
        if kind == 'closed':
            half = V(0.038, 0.059, 0.024)
            c, Rm = surf_frame(y - 0.002, az, VEST_OFF + half[2] - 0.004)
            Rm = Rm @ rot_z(tilt)
            body = _soft_pouch(c, half, 0.014, Rm, 1.2)
            b.u(body, 'pouch')

            def flap_reg(X, Y, Z, c=c, Rm=Rm):
                x, yl, z = to_local(X, Y, Z, c, Rm)
                return (0.004 - 0.016 * np.cos(np.clip(x / 0.040, -1, 1) * np.pi / 2)) - yl
            flap = body.inflate(0.0045).isect(region(flap_reg), 0.004).bounded(c - 0.09, c + 0.09)
            b.u(flap, 'pouch_flap', k=0.0015)
            web = body.union(flap).inflate(0.0022).isect(rbox(c + Rm[:, 1] * 0.004, (0.0115, 0.060, 0.08), 0.002, Rm), 0.002)
            b.u(web.bounded(c - 0.09, c + 0.09), 'webbing', k=0.001)
            cl = project(body.union(flap), c + Rm[:, 2] * 0.1 - Rm[:, 1] * 0.016, -Rm[:, 2])
            b.u(rbox(cl + Rm[:, 2] * 0.002, (0.010, 0.0075, 0.0055), 0.0025, Rm), 'clasp', k=0.001)
        else:
            half = V(0.0365, 0.060 + 0.002 * i, 0.0215)
            c, Rm = surf_frame(y - 0.004 + 0.003 * (i - 1), az, VEST_OFF + half[2] - 0.004)
            Rm = Rm @ rot_z(tilt)
            body = _soft_pouch(c, half, 0.012, Rm, 0.7)
            top = c + Rm[:, 1] * half[1]
            cav = rbox(top + Rm[:, 1] * 0.012, (half[0] - 0.0045, 0.030, half[2] - 0.0045), 0.004, Rm)
            b.u(body.cut(cav, 0.003), 'pouch')
            for dy in (0.012, -0.020):
                band = body.inflate(0.0020).isect(rbox(c + Rm[:, 1] * dy, (0.08, 0.0095, 0.08), 0.002, Rm), 0.002)
                b.u(band.bounded(c - 0.09, c + 0.09), 'webbing', k=0.001)
            Rg = Rm @ rot_z(-tilt * 2.5 + (3.0 if i == 1 else -4.0))
            mag = rbox(top + Rm[:, 1] * 0.004 + Rm[:, 2] * 0.0005, (half[0] - 0.0075, 0.032, half[2] - 0.0085), 0.0035, Rg)
            lip = rbox(top + Rm[:, 1] * 0.0335 + Rg[:, 0] * 0.004, (half[0] - 0.0125, 0.0045, half[2] - 0.0115), 0.002, Rg)
            b.u(mag.union(lip, 0.002), 'magazine')
        out.append(b)
    return out


# ------------------------------------------------------------------- belt
def belt_shape(off=BELT_OFF, half=0.041):
    reg = region(lambda X, Y, Z: np.abs(Y - belt_y(X, Z)) - half)
    return _trou.inflate(off).isect(reg, 0.009).bounded(V(-0.24, 0.98, -0.19), V(0.22, 1.17, 0.17))


def make_belt():
    b = Body('belt', 'Belt', 0.002)
    b.u(belt_shape(), 'belt')
    for dy in (0.0195, -0.0195):
        reg = region(lambda X, Y, Z, dy=dy: np.abs(Y - belt_y(X, Z) - dy) - 0.0125)
        row = _trou.inflate(BELT_OFF + 0.0022).isect(reg, 0.002).bounded(V(-0.24, 0.98, -0.19), V(0.22, 1.17, 0.17))
        b.u(row, 'belt_web', k=0.001)
    p, Rm = surf_frame(belt_y(-0.011, 0.11), 0.0, BELT_OFF + 0.006)
    b.u(rbox(p, (0.029, 0.022, 0.0075), 0.005, Rm), 'buckle', k=0.001)
    b.u(rbox(p + Rm[:, 2] * 0.004, (0.013, 0.016, 0.0065), 0.004, Rm), 'buckle', k=0.002)
    return b


def _belt_frame(az, depth):
    p0, _ = torso_surface(1.07, az, BELT_OFF)
    y = belt_y(p0[0], p0[2])
    return surf_frame(y, az, BELT_OFF + depth)


def make_belt_pouches():
    out = []
    # --- wearer's right: small rounded pouch with a decorative grenade
    b = Body('bp_grenade', 'BeltPouches', 0.0016)
    half = V(0.036, 0.043, 0.030)
    c, Rm = _belt_frame(-44, half[2] - 0.004)
    c = c - Rm[:, 1] * 0.022
    body = _soft_pouch(c, half, 0.020, Rm, 1.0)
    top = c + Rm[:, 1] * half[1]
    cav = ellipsoid(top + Rm[:, 1] * 0.004, (half[0] - 0.006, 0.022, half[2] - 0.006), Rm)
    b.u(body.cut(cav, 0.004), 'pouch')
    g = top + Rm[:, 1] * 0.012
    b.u(ellipsoid(g, (0.0265, 0.032, 0.0245), Rm), 'grenade')
    b.u(rcone(g + Rm[:, 1] * 0.026, g + Rm[:, 1] * 0.046, 0.0105, 0.0085), 'grenade_fuze', k=0.003)
    b.u(rbox(g + Rm[:, 1] * 0.044 + Rm[:, 2] * 0.008, (0.006, 0.006, 0.014), 0.002, Rm), 'grenade_fuze', k=0.002)
    b.u(chain([g + Rm[:, 1] * 0.047 + Rm[:, 2] * 0.020, g + Rm[:, 1] * 0.030 + Rm[:, 2] * 0.0255,
               g + Rm[:, 1] * 0.004 + Rm[:, 2] * 0.0265], 0.0032), 'grenade_fuze', k=0.002)
    b.paint(rbox(g + Rm[:, 1] * 0.019, (0.04, 0.0035, 0.04), 0.001, Rm), 'ochre')
    out.append(b)
    # --- wearer's left: medical pouch with an ivory cross and a red pull tab
    b = Body('bp_medic', 'BeltPouches', 0.0016)
    half = V(0.050, 0.064, 0.031)
    c, Rm = _belt_frame(46, half[2] - 0.004)
    c = c - Rm[:, 1] * 0.026
    body = _soft_pouch(c, half, 0.017, Rm, 1.3)
    b.u(body, 'pouch')
    lid = body.inflate(0.003).isect(halfspace(c + Rm[:, 1] * 0.034, -Rm[:, 1]), 0.003).bounded(c - 0.1, c + 0.1)
    b.u(lid, 'pouch_flap', k=0.0015)
    fc = c - Rm[:, 1] * 0.012
    b.paint(rbox(fc + Rm[:, 2] * 0.03, (0.031, 0.031, 0.03), 0.005, Rm), 'med_field')
    b.paint(rbox(fc + Rm[:, 2] * 0.03, (0.021, 0.0068, 0.03), 0.001, Rm).union(
        rbox(fc + Rm[:, 2] * 0.03, (0.0068, 0.021, 0.03), 0.001, Rm)), 'med_cross')
    tb = project(body.union(lid), c + Rm[:, 2] * 0.1 + Rm[:, 1] * 0.040, -Rm[:, 2])
    b.u(rbox(tb + Rm[:, 2] * 0.0025 - Rm[:, 1] * 0.012, (0.0085, 0.019, 0.0032), 0.0018, Rm @ rot_x(8)), 'tab_red', k=0.0008)
    out.append(b)
    # --- behind the right hip: closed utility pouch with a flap
    b = Body('bp_utility', 'BeltPouches', 0.0016)
    half = V(0.050, 0.050, 0.029)
    c, Rm = _belt_frame(-138, half[2] - 0.004)
    c = c - Rm[:, 1] * 0.018
    body = _soft_pouch(c, half, 0.016, Rm, 1.0)
    b.u(body, 'pouch')

    def flap_reg(X, Y, Z, c=c, Rm=Rm):
        x, yl, z = to_local(X, Y, Z, c, Rm)
        return (0.008 - 0.010 * np.cos(np.clip(x / 0.052, -1, 1) * np.pi / 2)) - yl
    flap = body.inflate(0.004).isect(region(flap_reg), 0.004).bounded(c - 0.1, c + 0.1)
    b.u(flap, 'pouch_flap', k=0.0015)
    cl = project(body.union(flap), c + Rm[:, 2] * 0.1 - Rm[:, 1] * 0.004, -Rm[:, 2])
    b.u(rbox(cl + Rm[:, 2] * 0.002, (0.011, 0.008, 0.0055), 0.0025, Rm), 'clasp', k=0.001)
    out.append(b)
    return out


# --------------------------------------------------------------- backpack
def strap_off(side_sign):
    """Offset of the padded shoulder strap's outer face from the shirt."""
    def f(X, Y, Z):
        off = STRAP_OFF - 0.012 * sstep(1.45, 1.50, Y)
        if side_sign < 0:
            off = off + STRAP_LIFT * bump(Y, GRIP_Y + 0.002, 0.095)
        return off
    return f


def pack_strap(sg):
    of = strap_off(sg)
    outer = S(lambda X, Y, Z: rig.trunk(X, Y, Z) - of(X, Y, Z), V(-0.3, 1.2, -0.3), V(0.3, 1.7, 0.35))
    sh = outer.cut(S(lambda X, Y, Z: rig.trunk(X, Y, Z) - of(X, Y, Z) + 0.0125, outer.lo, outer.hi), 0.003)
    sl = slab(V(sg * STRAP_X, 0, 0), V(1, 0, 0), STRAP_HALF)
    # front part down to the chest, back part down to where it meets the pack
    reg = region(lambda X, Y, Z: np.where(Z > lean(1.45) + 0.0, 1.318 - Y, 1.43 - Y))
    s = sh.isect(sl, 0.006).isect(reg, 0.008)
    return s.bounded(V(min(sg * 0.06, sg * 0.15), 1.29, -0.20), V(max(sg * 0.06, sg * 0.15), 1.60, 0.30))


def pack_shape():
    sec = [(1.152, 0.030, 0.016, 0, -0.140), (1.176, 0.090, 0.038, 0, -0.146), (1.225, 0.122, 0.050, 0, -0.154),
           (1.290, 0.131, 0.054, 0, -0.158), (1.365, 0.126, 0.052, 0, -0.156), (1.440, 0.110, 0.046, 0, -0.148),
           (1.505, 0.080, 0.036, 0, -0.134), (1.544, 0.040, 0.020, 0, -0.122)]
    sec = [(y, a, b2, cx, cz + lean(y)) for (y, a, b2, cx, cz) in sec]
    main = Loft(V(0, 0, 0), rig.R_UP, sec, n=3.0, cap=0.012).shape()
    main = main.cut(rig.trunk.inflate(VEST_OFF - 0.002), 0.012)
    return main


def make_backpack():
    b = Body('backpack', 'Backpack', 0.0025)
    main = pack_shape()
    b.u(main, 'pack')
    lz = lean(1.3)
    b.u(ellipsoid(V(0, 1.288, -0.196 + lz), (0.096, 0.110, 0.034)), 'pack_pocket', k=0.007)
    for sg in (-1, 1):
        b.u(ellipsoid(V(sg * 0.122, 1.236, -0.152 + lz), (0.028, 0.058, 0.038)), 'pack_pocket', k=0.007)
        b.u(pack_strap(sg), 'pack_strap', k=0.006)
        # thin lower webbing from the padded strap round the ribs to the pack
        pts = []
        for az, y, off in ((38, 1.318, STRAP_OFF - 0.004), (62, 1.272, 0.024), (92, 1.242, 0.021), (128, 1.220, 0.022), (152, 1.205, 0.034)):
            p, n = torso_surface(y, sg * az, off)
            pts.append((p, n))
        b.u(strap_path(pts, 0.025, 0.005), 'pack_web', k=0.003)
        # ladder buckle where the webbing leaves the padded strap
        p, Rm = surf_frame(1.312, sg * 39, STRAP_OFF + 0.001)
        b.u(rbox(p, (0.016, 0.011, 0.005), 0.002, Rm), 'clasp', k=0.001)
        # side compression strap with a small buckle
        reg = region(lambda X, Y, Z, sg=sg: np.maximum(np.abs(Y - 1.412) - 0.011, 0.045 - sg * X))
        cs = main.inflate(0.0028).isect(reg, 0.002).bounded(V(-0.2, 1.38, -0.35), V(0.2, 1.44, 0.0))
        b.u(cs, 'pack_web', k=0.001)
    # grab handle on top
    hz = -0.106 + lean(1.54)
    b.u(chain([V(-0.034, 1.528, hz), V(-0.026, 1.566, hz - 0.012), V(0.0, 1.575, hz - 0.016), V(0.026, 1.566, hz - 0.012),
               V(0.034, 1.528, hz)], 0.0058, k=0.003), 'pack_web', k=0.004)
    # blank hook-and-loop field on the upper back of the pack
    vc = project(main, V(0, 1.462, -0.6), V(0, 0, 1))
    vel = main.inflate(0.0025).isect(rbox(vc, (0.052, 0.026, 0.05), 0.006), 0.002)
    b.u(vel.bounded(vc - 0.1, vc + 0.1), 'velcro', k=0.001)
    # paired zipper pulls at the top of the outer compartment
    full = main.union(ellipsoid(V(0, 1.288, -0.196 + lz), (0.096, 0.110, 0.034)), 0.007)
    for sx in (-1, 1):
        zp = project(full, V(sx * 0.013, 1.392, -0.6), V(0, 0, 1))
        b.u(rbox(zp + V(0, -0.012, -0.003), (0.0045, 0.016, 0.0032), 0.0018, rot_z(sx * 9.0)), 'zip_pull', k=0.0008)
    # zipper line round the outer compartment (colour only)
    zl = ellipsoid(V(0, 1.288, -0.196 + lz), (0.096, 0.110, 0.034)).inflate(0.0045).shell(0.0022)
    b.paint(zl.bounded(V(-0.12, 1.16, -0.30), V(0.12, 1.42, -0.12)), 'zipper')
    b.meta = dict(main=full)
    return b


# --------------------------------------------------------------- knee pads
def knee_frame(side):
    hip, kn, an = J['hip' + side], J['knee' + side], J['ank' + side]
    w = unit(unit(kn - hip) + unit(an - kn))      # down the leg
    f = unit(V(0, 0, 1) - w * w[2])
    s = np.cross(f, w)
    return kn, np.stack([s, -w, f], axis=1)       # columns: side, up the leg, front


def make_kneepad(side):
    b = Body('kneepad' + side, 'KneePads', 0.0018)
    leg = rig.leg_shape(side)
    kn, Rm = knee_frame(side)
    c = kn + Rm[:, 2] * 0.040 + Rm[:, 1] * 0.004
    lo, hi = kn - 0.13, kn + 0.13
    backing = ellipsoid(c, (0.064, 0.090, 0.050), Rm).isect(leg.inflate(0.010), 0.006).bounded(lo, hi)
    b.u(backing, 'knee_backing')
    cap = ellipsoid(c + Rm[:, 2] * 0.004, (0.055, 0.074, 0.048), Rm).isect(leg.inflate(0.021), 0.010).bounded(lo, hi)
    b.u(cap, 'knee_cap', k=0.002)
    for dy in (-0.026, 0.0, 0.026):
        gr = rbox(c + Rm[:, 1] * dy, (0.031, 0.0048, 0.2), 0.004, Rm)
        b.c(cap.cut(cap.inflate(-0.0045)).isect(gr, 0.002).bounded(lo, hi), 0.0015)
    for dy in (0.052, -0.050):
        reg = slab(kn + Rm[:, 1] * dy, Rm[:, 1], 0.0125)
        st = leg.inflate(0.0058).isect(reg, 0.003).bounded(lo, hi)
        b.u(st, 'knee_strap', k=0.001)
    return b


# --------------------------------------------------------------- armbands
ARMBAND_T = (0.214, 0.262)     # along the upper arm from the shoulder
POCKET_T = (0.072, 0.190)


def _arm_reg(loft, t0, t1):
    def f(X, Y, Z):
        _, _, t = loft.local(X, Y, Z)
        return np.abs(t - (t0 + t1) / 2) - (t1 - t0) / 2
    return region(f)


def make_armband(side):
    b = Body('armband' + side, 'Armband', 0.0016)
    loft = rig.UA_R if side == 'R' else rig.UA_L
    band = loft.shape().inflate(0.0056).isect(_arm_reg(loft, *ARMBAND_T), 0.0025)
    el = J['elb' + side]
    b.u(band.bounded(el - 0.13, el + 0.13), 'armband')
    return b


def shoulder_pocket(side):
    """Soft pocket on the outside of the upper arm (part of the shirt)."""
    loft = rig.UA_R if side == 'R' else rig.UA_L
    sg = -1.0 if side == 'R' else 1.0

    def reg(X, Y, Z):
        u, v, t = loft.local(X, Y, Z)
        tt = np.abs(t - (POCKET_T[0] + POCKET_T[1]) / 2) - (POCKET_T[1] - POCKET_T[0]) / 2
        return np.maximum(np.maximum(tt, np.abs(v) - 0.043), 0.012 - sg * u)

    def vel(X, Y, Z):
        u, v, t = loft.local(X, Y, Z)
        return np.maximum(np.maximum(np.abs(t - 0.128) - 0.036, np.abs(v) - 0.033), 0.012 - sg * u)
    sh = J['sh' + side]
    lo, hi = sh - 0.25, sh + 0.25
    pocket = loft.shape().inflate(0.0075).isect(region(reg), 0.006).bounded(lo, hi)
    velcro = loft.shape().inflate(0.0095).isect(region(vel), 0.002).bounded(lo, hi)
    return pocket, velcro
