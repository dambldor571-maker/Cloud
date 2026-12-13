# Gloved hands with separate fingers.
import numpy as np
from sdf import *
from body import Body
import rig
from rig import J

# (lateral offset towards the thumb, distance from the wrist, phalanx lengths, radius)
FINGERS = [
    (0.0300, 0.096, (0.046, 0.027, 0.0225), 0.0106),   # index
    (0.0095, 0.100, (0.050, 0.031, 0.0235), 0.0109),   # middle
    (-0.0115, 0.095, (0.046, 0.029, 0.0225), 0.0103),  # ring
    (-0.0310, 0.086, (0.037, 0.021, 0.0205), 0.0094),  # little
]


def make_hand(side, W, f, n, curls, splay=(0.10, 0.02, -0.05, -0.13), thumb=None, forearm=None):
    """W wrist, f towards the fingers, n out of the palm.
    curls: per finger (mcp, pip, dip) flexion in degrees."""
    b = Body('hand' + side, 'Gloves', 0.0012)
    s = np.cross(f, n) if side == 'R' else np.cross(n, f)   # towards the thumb
    back = -n
    parts = []
    knuckles = []
    for (lat, fw, lens, r), cl, sp in zip(FINGERS, curls, splay):
        mcp = W + f * fw + s * lat + back * 0.004
        # metacarpal
        parts.append((rcone(W + s * lat * 0.45 + back * 0.002, mcp, 0.0135, r + 0.0018), 'glove', 0.012))
        d0 = unit(f + s * sp)
        ang = 0.0
        p = mcp
        rr = r
        for i, (ln, c) in enumerate(zip(lens, cl)):
            ang += np.radians(c)
            d = unit(d0 * np.cos(ang) + n * np.sin(ang))
            q = p + d * ln
            r2 = rr * (0.93 if i < 2 else 0.86)
            parts.append((rcone(p, q, rr, r2), 'glove', 0.0022))
            p, rr = q, r2
        knuckles.append(mcp)
    # thumb
    th = dict(base=(0.022, 0.027, 0.010), d1=(0.55, 0.72, 0.40), d2=(0.78, 0.38, 0.50), d3=(0.86, 0.12, 0.50))
    if thumb:
        th.update(thumb)
    cmc = W + f * th['base'][0] + s * th['base'][1] + n * th['base'][2]

    def dv(v):
        return unit(f * v[0] + s * v[1] + n * v[2])
    t1 = cmc + dv(th['d1']) * 0.046
    t2 = t1 + dv(th['d2']) * 0.034
    t3 = t2 + dv(th['d3']) * 0.027
    parts.append((rcone(cmc, t1, 0.0155, 0.0125), 'glove', 0.012))
    parts.append((rcone(t1, t2, 0.0125, 0.0112), 'glove', 0.003))
    parts.append((rcone(t2, t3, 0.0112, 0.0096), 'glove', 0.003))
    # palm pads
    parts.append((ellipsoid(W + f * 0.040 + s * 0.022 + n * 0.008, (0.022, 0.018, 0.028), np.stack([s, n, f], axis=1)), 'glove', 0.012))
    parts.append((ellipsoid(W + f * 0.042 - s * 0.027 + n * 0.006, (0.016, 0.014, 0.034), np.stack([s, n, f], axis=1)), 'glove', 0.012))
    parts.append((ellipsoid(W + f * 0.008, (0.027, 0.017, 0.022), np.stack([s, n, f], axis=1)), 'glove', 0.012))
    first = True
    for sh, tag, k in parts:
        b.u(sh, tag, k=0.0 if first else k)
        first = False
    # flexible knuckle padding and the olive insert on the back of the hand
    for mcp, (lat, fw, lens, r) in zip(knuckles, FINGERS):
        b.u(ellipsoid(mcp + back * 0.0075 - f * 0.002, (0.0098, 0.0058, 0.0115), np.stack([s, n, f], axis=1)), 'glove_pad', k=0.004)
    Rh = np.stack([s, n, f], axis=1)
    b.paint(rbox(W + f * 0.050 + back * 0.018 - s * 0.002, (0.030, 0.014, 0.026), 0.008, Rh), 'glove_olive')
    # dark cuff over the end of the sleeve
    loft = rig.FA_R if side == 'R' else rig.FA_L

    def cuff_reg(t0, t1):
        def g(X, Y, Z):
            _, _, t = loft.local(X, Y, Z)
            return np.maximum(t0 - t, t - t1)
        return region(g)
    lo, hi = W - 0.09, W + 0.09
    b.u(loft.shape().inflate(0.0042).isect(cuff_reg(rig.FORE - 0.058, rig.FORE + 0.011), 0.003).bounded(lo, hi), 'glove_cuff', k=0.008)
    b.u(loft.shape().inflate(0.0062).isect(cuff_reg(rig.FORE - 0.058, rig.FORE - 0.046), 0.002).bounded(lo, hi), 'glove_cuff', k=0.002)
    return b


def make_hands():
    # right hand: fingers hook round the inner edge of the pulled strap
    fa_r = J['wrR'] - J['elbR']
    hr = make_hand('R', J['wrR'], rig.HAND_R_F, rig.HAND_R_N,
                   curls=[(22, 78, 62), (20, 82, 66), (22, 84, 66), (26, 82, 60)],
                   splay=(0.05, 0.0, -0.04, -0.09),
                   thumb=dict(d1=(0.80, 0.56, 0.10), d2=(0.93, 0.28, 0.20), d3=(0.95, 0.04, 0.32)), forearm=fa_r)
    fa_l = J['wrL'] - J['elbL']
    hl = make_hand('L', J['wrL'], rig.HAND_L_F, rig.HAND_L_N,
                   curls=[(14, 30, 18), (20, 36, 22), (26, 42, 25), (32, 46, 27)],
                   thumb=dict(d1=(0.62, 0.62, 0.46), d2=(0.86, 0.26, 0.44), d3=(0.92, 0.06, 0.38)), forearm=fa_l)
    return [hr, hl]
