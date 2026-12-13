# Clothing: summer field uniform (shirt + trousers), balaclava, boots.
import numpy as np
from sdf import *
from body import Body
import rig
from rig import J, lean


def clip_y(shape, y0, y1, k=0.004):
    return shape.isect(above(y0), k).isect(below(y1), k).bounded(V(-9, y0 - 0.01, -9), V(9, y1 + 0.01, 9))


def make_shirt():
    b = Body('shirt', 'Uniform', 0.0025)
    b.u(clip_y(rig.torso, 1.05, 1.60), 'hexcam', panel='torso')
    b.u(rig.yokes, 'hexcam', k=0.035, panel='torso')
    b.u(rig.arm_shape('R'), 'hexcam', k=0.03, panel='armR')
    b.u(rig.arm_shape('L'), 'hexcam', k=0.03, panel='armL')
    # stand collar around the base of the neck, a little higher at the back
    neck = rcone(rig.NECK_BASE + V(0, -0.03, 0), rig.hp(0, -0.045, -0.022), 0.060, 0.055)
    col = neck.inflate(0.009).isect(region(lambda X, Y, Z: np.abs(Y - (1.553 - 0.10 * (Z - 0.07))) - 0.022), 0.006)
    b.u(col.bounded(V(-0.1, 1.50, -0.08), V(0.1, 1.62, 0.16)), 'hexcam', k=0.008, panel='torso')
    import gear
    for side in 'RL':
        pocket, velcro = gear.shoulder_pocket(side)
        b.u(pocket, 'hexcam', k=0.003, panel='arm' + side)
        b.u(velcro, 'velcro', k=0.001)
    import folds
    lo, hi = b.bounds()
    b.d(folds.shirt_folds, lo - 0.02, hi + 0.02)
    return b


def make_trousers():
    b = Body('trousers', 'Uniform', 0.0025)
    b.u(clip_y(rig.torso.inflate(0.003), 0.80, 1.108), 'hexcam', panel='hips')
    b.u(rig.glutes, 'hexcam', k=0.04, panel='hips')
    b.u(rig.leg_shape('R'), 'hexcam', k=0.045, panel='legR')
    b.u(rig.leg_shape('L'), 'hexcam', k=0.045, panel='legL')
    for side in 'RL':
        pk, fl = cargo_pocket(side)
        b.u(pk, 'hexcam', k=0.004, panel='leg' + side)
        b.u(fl, 'hexcam', k=0.002, panel='leg' + side)
    import folds
    lo, hi = b.bounds()
    b.d(folds.trouser_folds, lo - 0.02, hi + 0.02)
    return b


CARGO_T = (0.150, 0.315)


def cargo_pocket(side):
    """Bellows pocket with a flap on the outside of the thigh."""
    loft = rig.TH_R if side == 'R' else rig.TH_L
    sg = -1.0 if side == 'R' else 1.0

    def reg(t0, t1, hw):
        def f(X, Y, Z):
            u, v, t = loft.local(X, Y, Z)
            tt = np.abs(t - (t0 + t1) / 2) - (t1 - t0) / 2
            return np.maximum(np.maximum(tt, np.abs(v + 0.004) - hw), 0.02 - sg * u)
        return region(f)
    hip = J['hip' + side]
    lo, hi = hip - V(0.2, 0.45, 0.2), hip + V(0.2, 0.05, 0.2)
    pk = loft.shape().inflate(0.013).isect(reg(CARGO_T[0], CARGO_T[1], 0.060), 0.016).bounded(lo, hi)
    fl = loft.shape().inflate(0.0165).isect(reg(CARGO_T[0] - 0.008, CARGO_T[0] + 0.056, 0.064), 0.008).bounded(lo, hi)
    return pk, fl


def make_balaclava():
    b = Body('balaclava', 'Balaclava', 0.002)
    s = rig.head_skin().inflate(0.003).isect(above(1.50))
    b.u(s.bounded(V(-0.2, 1.49, -0.2), V(0.2, 1.9, 0.25)), 'balaclava')
    import folds
    b.d(folds.balaclava_folds, V(-0.2, 1.49, -0.2), V(0.2, 1.9, 0.25))
    return b


def foot_frame(side):
    an = J['ank' + side]; f = J['foot%s_dir' % side]
    s = V(f[2], 0, -f[0])
    R = np.stack([s, V(0, 1, 0), f], axis=1)
    O = V(an[0], 0, an[2])
    return O, R


def make_boot(side):
    b = Body('boot' + side, 'Boots', 0.0018)
    O, R = foot_frame(side)
    sg = 1.0 if side == 'L' else -1.0   # +local x = wearer's left; big toe side is medial

    def L(x, y, z):
        return O + R @ V(x, y, z)
    m = -sg * 0.004  # medial shift of the toe area
    sole = Loft(O, R, [(-0.090, 0.012, 0.0150, 0, 0.0150), (-0.078, 0.033, 0.0150, 0, 0.0150),
                       (-0.040, 0.042, 0.0150, 0, 0.0150), (0.020, 0.041, 0.0145, 0, 0.0145),
                       (0.080, 0.048, 0.0135, m, 0.0135), (0.130, 0.054, 0.0130, m, 0.0130),
                       (0.170, 0.050, 0.0130, m * 1.5, 0.0135), (0.200, 0.037, 0.0125, m * 2, 0.0145),
                       (0.216, 0.014, 0.0110, m * 2, 0.0160)], n=5.0).shape()
    arch = ellipsoid(L(-sg * 0.045, 0.0, 0.035), (0.04, 0.010, 0.04), R)
    sole = sole.cut(arch, 0.006)
    foot = Loft(O, R, [(-0.083, 0.018, 0.028, 0, 0.050), (-0.062, 0.035, 0.044, 0, 0.062),
                       (-0.020, 0.040, 0.052, 0, 0.068), (0.030, 0.041, 0.050, 0, 0.066),
                       (0.080, 0.045, 0.040, m, 0.058), (0.130, 0.050, 0.032, m, 0.050),
                       (0.170, 0.046, 0.028, m * 1.5, 0.046), (0.198, 0.034, 0.022, m * 2, 0.040),
                       (0.211, 0.014, 0.012, m * 2, 0.034)], n=2.6).shape()
    an, kn = J['ank' + side], J['knee' + side]
    dr = unit(kn - an)
    a0 = an - dr * 0.05
    shaft_l = loft_between(a0, a0 + dr * 0.245, [(0.0, 0.039, 0.050, 0, 0.0), (0.05, 0.040, 0.049, 0, -0.004),
                                                 (0.10, 0.043, 0.050, 0, -0.002), (0.16, 0.050, 0.055, 0, 0.0),
                                                 (0.212, 0.056, 0.060, 0, 0.0), (0.230, 0.0595, 0.0635, 0, 0.0),
                                                 (0.245, 0.056, 0.060, 0, 0.0)], front=J['foot%s_dir' % side], cap=0.006)
    shaft = shaft_l.shape()
    upper = foot.union(shaft, 0.022)
    b.u(sole, 'sole')
    b.u(upper, 'suede', k=0.004)
    # heel counter and toe cap: slightly raised reinforcement panels
    toe = upper.inflate(0.0022).isect(halfspace(L(0, 0, 0.158), -R[:, 2] + V(0, 0.25, 0)), 0.003)
    heel = upper.inflate(0.0022).isect(halfspace(L(0, 0, -0.038), R[:, 2] + V(0, 0.15, 0)), 0.003).isect(below(0.105), 0.003)
    b.u(toe.bounded(L(0, 0.05, 0.19) - 0.09, L(0, 0.05, 0.19) + 0.09), 'boot_reinf', k=0.002)
    b.u(heel.bounded(L(0, 0.06, -0.06) - 0.08, L(0, 0.06, -0.06) + 0.08), 'boot_reinf', k=0.002)
    # lacing: eyelet stays, tongue groove and crossed laces up the front
    n = 9
    rows = []
    for i in range(n):
        s = i / (n - 1)
        g = L(0, 0.17 + 0.20 * s, 0.150 - 0.06 * s ** 1.5)
        t = L(0, 0.045 + 0.26 * s, 0.070 - 0.075 * s)
        d = unit(t - g)
        pts = []
        for off in (-0.017, 0.0, 0.017):
            p = project(upper, g + R[:, 0] * off, d)
            pts.append((p, normal_at(upper, p)))
        rows.append(pts)
    stayL = chain([p[0][0] - p[0][1] * 0.0035 for p in rows], 0.0068)
    stayR = chain([p[2][0] - p[2][1] * 0.0035 for p in rows], 0.0068)
    b.u(stayL, 'boot_stay', k=0.003)
    b.u(stayR, 'boot_stay', k=0.003)
    tongue = chain([p[1][0] - p[1][1] * 0.006 for p in rows] + [rows[-1][1][0] + dr * 0.022 + rows[-1][1][1] * 0.004], 0.0125)
    b.u(tongue, 'boot_tongue', k=0.002)
    lace = []
    for i in range(n - 1):
        a, c = rows[i], rows[i + 1]
        lace.append(capsule(a[0][0] + a[0][1] * 0.0042, c[2][0] + c[2][1] * 0.0042, 0.0023))
        lace.append(capsule(a[2][0] + a[2][1] * 0.0042, c[0][0] + c[0][1] * 0.0042, 0.0023))
    lace.append(capsule(rows[0][0][0] + rows[0][0][1] * 0.004, rows[0][2][0] + rows[0][2][1] * 0.004, 0.0023))
    top = rows[-1]
    knot = top[1][0] + top[1][1] * 0.006
    lace.append(sphere(knot, 0.0055))
    for sx in (-1, 1):
        lace.append(chain([knot, knot + R[:, 0] * sx * 0.016 - dr * 0.012 + top[1][1] * 0.004,
                           knot + R[:, 0] * sx * 0.020 - dr * 0.034 + top[1][1] * 0.001], 0.0023))
    b.u(union(lace), 'lace')

    # sole tread: grooves across the edge of the outsole
    def tread(X, Y, Z):
        x, y, z = to_local(X, Y, Z, O, R)
        g = (np.sin(z * (2 * np.pi / 0.021)) > 0.25).astype(F)
        return g * 0.0030 * sstep(0.019, 0.013, y) * sstep(0.022, 0.034, np.abs(x) + 0.35 * np.maximum(np.abs(z - 0.06) - 0.10, 0))
    b.d(tread, L(0, 0, 0.06) - V(0.12, 0.01, 0.20), L(0, 0.03, 0.06) + V(0.12, 0.0, 0.20))
    # woven side panels and the padded collar (colour only)
    def fab(X, Y, Z):
        th, t, q = shaft_l.coords(X, Y, Z)
        return np.maximum(np.maximum(0.60 - np.abs(np.sin(th)), 0.088 - t), t - 0.198)

    def collar(X, Y, Z):
        th, t, q = shaft_l.coords(X, Y, Z)
        return np.maximum(0.214 - t, 0.25 - np.maximum(np.abs(np.sin(th)), -np.cos(th)))
    blo, bhi = a0 - 0.12, a0 + dr * 0.25 + 0.12
    b.paint(region(fab, blo, bhi), 'boot_fabric')
    b.paint(region(collar, blo, bhi), 'boot_collar')
    b.meta = dict(O=O, R=R, shaft=shaft_l, upper=upper)
    return b
