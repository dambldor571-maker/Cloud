# Cloth folds: displacement fields added to the shirt and trousers.
# Negative values push the surface outwards.  Folds come from stretched,
# warped ridge noise so that no two wrinkles repeat.
import numpy as np
from sdf import *
import rig
from rig import J, UPPER, FORE


def _ang_bump(th, c, w):
    d = np.angle(np.exp(1j * (th - c)))
    return bump(d, 0.0, w)


def _dir_angle(loft, v):
    """Angle (as returned by Loft.coords) of a world direction."""
    return np.arctan2(v @ loft.R[:, 0], v @ loft.R[:, 1])


def wrinkle(th, t, r_ref, l_around, l_along, seed, twist=0.0, sharp=2.0):
    """Irregular folds on a limb.  l_around / l_along: typical fold size
    around and along the limb (m); twist spirals them."""
    k = r_ref / l_around
    tt = (t + twist * th * r_ref) / l_along
    cx, sx = np.cos(th) * k, np.sin(th) * k
    w = vnoise3(cx * 2.1 + 3.1, sx * 2.1 + 5.2, tt * 0.45, seed + 5)
    n = vnoise3(cx + 7.3 + 0.6 * w, sx + 1.7, tt + 1.1 * w, seed) * 0.72 + vnoise3(cx * 2.3, sx * 2.3, tt * 2.1 + w, seed + 9) * 0.28
    ridge = 1.0 - np.abs(2.0 * n - 1.0)
    return ridge ** sharp - 0.40


def shirt_folds(X, Y, Z):
    out = np.zeros_like(X)
    out += -0.0026 * (fbm3(X * 16, Y * 12, Z * 16, 3, 11) - 0.5)
    out += -0.0008 * (fbm3(X * 55, Y * 40, Z * 55, 2, 12) - 0.5)
    for side in 'RL':
        ua, fa = (rig.UA_R, rig.FA_R) if side == 'R' else (rig.UA_L, rig.FA_L)
        sh, el, wr = J['sh' + side], J['elb' + side], J['wr' + side]
        m = (np.abs(X - el[0]) < 0.2) & (np.abs(Y - (sh[1] + wr[1]) / 2) < abs(sh[1] - wr[1]) / 2 + 0.1) & (np.abs(Z - el[2]) < 0.25)
        if not m.any():
            continue
        x, y, z = X[m], Y[m], Z[m]
        o = np.zeros_like(x)
        sd = 20 if side == 'R' else 60
        bend = np.degrees(np.arccos(np.clip(unit(el - sh) @ unit(wr - el), -1, 1)))
        tight = min(bend / 90.0, 1.0)           # 0 straight arm, 1 strongly bent
        # --- upper arm
        th, t, q = ua.coords(x, y, z)
        w = sstep(1.6, 1.15, q) * sstep(0.5, 0.8, q)
        inner = _ang_bump(th, _dir_angle(ua, unit(wr - el)), 1.8)
        A = (0.0012 + 0.0042 * tight * inner) * bump(t, UPPER + 0.01, 0.10)
        o += -A * w * wrinkle(th, t, 0.05, 0.085, 0.017, sd + 1)
        A2 = 0.0024 * sstep(0.04, 0.10, t) * sstep(0.30, 0.20, t) * (1.0 - 0.55 * tight)
        o += -A2 * w * wrinkle(th, t, 0.05, 0.05, 0.075, sd + 2, twist=0.6)
        # the armband squeezes the sleeve: smooth under it, slight puff either side
        o *= 1.0 - sstep(0.200, 0.214, t) * sstep(0.276, 0.262, t)
        o += -0.0022 * w * (bump(t, 0.200, 0.016) + bump(t, 0.276, 0.016)) + 0.0010 * w * bump(t, 0.238, 0.030)
        # --- forearm
        th, t, q = fa.coords(x, y, z)
        w = sstep(1.6, 1.15, q) * sstep(0.5, 0.8, q)
        inner = _ang_bump(th, _dir_angle(fa, unit(sh - el)), 1.8)
        A = (0.0012 + 0.0040 * tight * inner) * bump(t, -0.01, 0.10)
        o += -A * w * wrinkle(th, t, 0.045, 0.08, 0.017, sd + 3)
        A2 = 0.0022 * sstep(0.03, 0.09, t) * sstep(FORE - 0.05, FORE - 0.09, t)
        o += -A2 * w * wrinkle(th, t, 0.04, 0.045, 0.07, sd + 4, twist=-0.5)
        A3 = bump(t, FORE - 0.088, 0.04)
        o += -0.0022 * A3 * w * wrinkle(th, t, 0.036, 0.016, 0.06, sd + 5) - 0.0022 * w * A3
        out[m] += o
    # the band of shirt between vest and belt blouses over the belt
    m = (Y > 1.07) & (Y < 1.25)
    if m.any():
        x, y, z = X[m], Y[m], Z[m]
        az = np.arctan2(x + 0.008, z - 0.012)
        A = bump(y, 1.155, 0.075)
        out[m] += -0.0034 * A * wrinkle(az, y, 0.13, 0.11, 0.019, 31) - 0.0040 * bump(y, 1.150, 0.045)
    # shoulders and armpits: drag lines
    m = (Y > 1.30) & (Y < 1.52) & (np.abs(X) > 0.11)
    if m.any():
        x, y, z = X[m], Y[m], Z[m]
        az = np.arctan2(x, z - 0.03)
        out[m] += -0.0020 * wrinkle(az, y + 0.5 * np.abs(x), 0.15, 0.07, 0.035, 33)
    return out


def trouser_folds(X, Y, Z):
    out = np.zeros_like(X)
    out += -0.0030 * (fbm3(X * 14, Y * 10, Z * 14, 3, 41) - 0.5)
    out += -0.0008 * (fbm3(X * 55, Y * 40, Z * 55, 2, 42) - 0.5)
    for side in 'RL':
        th_l, sk_l = (rig.TH_R, rig.SK_R) if side == 'R' else (rig.TH_L, rig.SK_L)
        hip, kn, an = J['hip' + side], J['knee' + side], J['ank' + side]
        sg = -1.0 if side == 'R' else 1.0
        m = (X * sg > -0.03) & (Y < 1.0)
        if not m.any():
            continue
        x, y, z = X[m], Y[m], Z[m]
        o = np.zeros_like(x)
        sd = 50 if side == 'R' else 90
        bend = np.degrees(np.arccos(np.clip(unit(kn - hip) @ unit(an - kn), -1, 1)))
        tight = min(bend / 40.0, 1.0)
        # --- thigh: long tension folds, short creases at the hip joint
        th, t, q = th_l.coords(x, y, z)
        w = sstep(1.5, 1.12, q) * sstep(0.5, 0.8, q)
        A = 0.0026 * sstep(0.03, 0.12, t) * sstep(0.46, 0.34, t)
        o += -A * w * wrinkle(th, t, 0.085, 0.06, 0.13, sd + 1, twist=0.5 * sg)
        Ah = 0.0032 * bump(t, 0.035, 0.085) * _ang_bump(th, 0.0, 1.7)
        o += -Ah * w * wrinkle(th, t - 0.03 * np.abs(th), 0.095, 0.12, 0.022, sd + 2)
        back = _ang_bump(th, np.pi, 1.8)
        Ak = (0.0010 + 0.0036 * back) * bump(t, 0.443, 0.10) * (0.6 + 0.4 * tight)
        o += -Ak * w * wrinkle(th, t, 0.07, 0.10, 0.018, sd + 3)
        # --- shin: creases under the knee, bunching above the boot collar
        th, t, q = sk_l.coords(x, y, z)
        w = sstep(1.5, 1.12, q) * sstep(0.5, 0.8, q)
        back = _ang_bump(th, np.pi, 1.8)
        Ak = (0.0008 + 0.0032 * back) * bump(t, 0.0, 0.09) * (0.6 + 0.4 * tight)
        o += -Ak * w * wrinkle(th, t, 0.068, 0.10, 0.018, sd + 4)
        Am = 0.0020 * sstep(0.04, 0.10, t) * sstep(0.19, 0.13, t)
        o += -Am * w * wrinkle(th, t, 0.068, 0.05, 0.09, sd + 5, twist=-0.5 * sg)
        Ab = sstep(0.130, 0.180, t) * sstep(0.250, 0.228, t)
        o += -0.0046 * Ab * w * wrinkle(th, t, 0.064, 0.085, 0.016, sd + 6) - 0.0065 * w * bump(t, 0.197, 0.045)
        out[m] += o
    # gathered cloth under the belt
    m = (Y > 0.94) & (Y < 1.07)
    if m.any():
        x, y, z = X[m], Y[m], Z[m]
        az = np.arctan2(x + 0.011, z + 0.008)
        out[m] += -0.0024 * bump(y, 1.015, 0.05) * wrinkle(az, y, 0.14, 0.022, 0.07, 61)
    # drag lines radiating from the crotch across the front
    m = (Y > 0.78) & (Y < 1.0) & (Z > -0.02)
    if m.any():
        x, y, z = X[m], Y[m], Z[m]
        r = np.sqrt((x + 0.012) ** 2 + (y - 0.855) ** 2)
        a = np.arctan2(x + 0.012, y - 0.855)
        out[m] += -0.0026 * sstep(0.015, 0.05, r) * sstep(0.17, 0.09, r) * wrinkle(a, r, 0.10, 0.03, 0.12, 62)
    return out


def balaclava_folds(X, Y, Z):
    out = -0.0010 * (fbm3(X * 40, Y * 40, Z * 40, 2, 71) - 0.5)
    m = Y < 1.66
    if m.any():
        x, y, z = X[m], Y[m], Z[m]
        az = np.arctan2(x, z - 0.04)
        A = 0.0028 * sstep(1.645, 1.605, y)
        out[m] += -A * wrinkle(az, y, 0.058, 0.07, 0.014, 72)
    return out
