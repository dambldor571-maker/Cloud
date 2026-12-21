"""Stage 5 — stub wings with anhedral outer panels and four pylons."""
import math
import numpy as np
import meshkit as mk
from meshkit import Curve

INCIDENCE = math.radians(4.0)
# span stations: y, leading-edge x, chord, centre height, max thickness
WING = [(0.40, 0.87, 1.24, 1.865, 0.30), (0.56, 0.82, 1.15, 1.865, 0.285), (0.80, 0.77, 1.09, 1.86, 0.245),
        (1.10, 0.71, 1.02, 1.85, 0.215), (1.40, 0.66, 0.97, 1.83, 0.195), (1.60, 0.63, 0.94, 1.795, 0.18),
        (1.80, 0.60, 0.915, 1.745, 0.17), (2.02, 0.565, 0.885, 1.675, 0.155), (2.16, 0.53, 0.83, 1.625, 0.125),
        (2.235, 0.47, 0.70, 1.60, 0.075), (2.26, 0.40, 0.56, 1.592, 0.03)]


def build_wing(sd=1):
    secs = []
    cdir = np.array([-math.cos(INCIDENCE), 0.0, -math.sin(INCIDENCE)])
    for i, (y, le, c, zc, t) in enumerate(WING):
        j0, j1 = max(i - 1, 0), min(i + 1, len(WING) - 1)
        dy = WING[j1][0] - WING[j0][0]
        dz = WING[j1][3] - WING[j0][3]
        span = np.array([0.0, sd * dy, dz])
        span /= np.linalg.norm(span)
        tdir = np.cross(span, cdir) * sd
        tdir /= np.linalg.norm(tdir)
        if tdir[2] < 0:
            tdir = -tdir
        # zc is the mid-chord height; raise the LE by the incidence
        lez = zc + 0.5 * c * math.sin(INCIDENCE)
        secs.append(dict(le=(le, sd * y, lez), chord=c, thick=t, cdir=cdir, tdir=tdir))
    return mk.airfoil_loft(secs, n=20, mat="paint", te_thick=0.008)


def lower_z(x, y):
    """Height of the wing lower skin under chordwise station x at span y."""
    ys = [w[0] for w in WING]
    le = np.interp(abs(y), ys, [w[1] for w in WING])
    c = np.interp(abs(y), ys, [w[2] for w in WING])
    zc = np.interp(abs(y), ys, [w[3] for w in WING])
    t = np.interp(abs(y), ys, [w[4] for w in WING])
    xm = le - 0.5 * c
    return zc + (x - xm) * math.sin(INCIDENCE) - 0.42 * t


def add(obj, root, mats, coll):
    obj(build_wing(1), "Wing_L", sharp_deg=35)
    obj(build_wing(-1), "Wing_R", sharp_deg=35)
