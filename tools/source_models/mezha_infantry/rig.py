# Pose and base anatomy of the Mezha infantryman: joints, clothed body
# surfaces (torso, arms, legs, head) that the garments and gear are built on.
# Axes: X = wearer's left, Y = up, Z = forward.  Metres, ground at Y = 0.
import numpy as np
from sdf import *

LEAN = 0.05  # forward shear of the upper body under the backpack (m per m)


def lean(y):
    return LEAN * max(y - 1.0, 0.0)


def ik(S, W, l1, l2, pole):
    """Two-bone IK: elbow/knee position for root S and end W."""
    d = W - S
    L = np.linalg.norm(d)
    a = d / L
    x = (l1 * l1 - l2 * l2 + L * L) / (2 * L)
    r = np.sqrt(max(l1 * l1 - x * x, 0.0))
    p = np.asarray(pole, dtype=np.float64)
    p = unit(p - a * (p @ a))
    return S + a * x + p * r


# ------------------------------------------------------------------ joints
J = {}
# weight on the right leg (wearer's right = -X): pelvis shifted right, right hip higher
J['hipR'] = V(-0.100, 0.990, -0.006)
J['kneeR'] = V(-0.109, 0.548, 0.010)
J['ankR'] = V(-0.104, 0.125, -0.032)
J['hipL'] = V(0.078, 0.974, 0.000)
J['kneeL'] = V(0.102, 0.540, 0.088)
J['ankL'] = V(0.114, 0.124, 0.078)
J['footR_dir'] = unit(V(-np.sin(np.radians(12)), 0, np.cos(np.radians(12))))
J['footL_dir'] = unit(V(np.sin(np.radians(10)), 0, np.cos(np.radians(10))))
# shoulders: right a little lower (counter-tilt to the pelvis)
J['shR'] = V(-0.190, 1.474, 0.012 + lean(1.474))
J['shL'] = V(0.190, 1.486, 0.008 + lean(1.486))
UPPER, FORE = 0.305, 0.262

# torso: (y, half width, half depth, centre x, centre z)
_T = [
    (0.79, 0.085, 0.070, -0.012, -0.008),
    (0.84, 0.132, 0.096, -0.012, -0.010),
    (0.90, 0.163, 0.114, -0.012, -0.011),
    (0.965, 0.172, 0.120, -0.012, -0.011),
    (1.03, 0.168, 0.116, -0.011, -0.007),
    (1.09, 0.159, 0.111, -0.010, 0.000),
    (1.15, 0.147, 0.103, -0.008, 0.009),
    (1.21, 0.149, 0.108, -0.006, 0.011),
    (1.29, 0.160, 0.120, -0.004, 0.014),
    (1.37, 0.167, 0.128, -0.002, 0.016),
    (1.43, 0.163, 0.123, 0.000, 0.016),
    (1.48, 0.134, 0.106, 0.000, 0.014),
    (1.52, 0.096, 0.086, 0.000, 0.011),
    (1.565, 0.062, 0.066, 0.000, 0.010),
]
TORSO_SEC = [(y, a, b, cx, cz + lean(y)) for (y, a, b, cx, cz) in _T]
R_UP = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, 1.0, 0]])  # local (side=X, front=Z, axis=Y)
torso_loft = Loft(V(0, 0, 0), R_UP, TORSO_SEC, n=2.35)
torso = torso_loft.shape()


def torso_center(y):
    a, b, cx, cz = torso_loft.params(np.array([y], dtype=F))
    return float(cx[0]), float(cz[0]), float(a[0]), float(b[0])


def torso_surface(y, az_deg, offset=0.0):
    """Point on the torso surface at height y and azimuth az (0 = front,
    positive towards the wearer's left), pushed outwards by `offset`."""
    cx, cz, a, b = torso_center(y)
    az = np.radians(az_deg)
    s, c = np.sin(az), np.cos(az)
    n = 2.35
    q = (abs(s / a) ** n + abs(c / b) ** n) ** (-1.0 / n)
    p = V(cx + s * q, y, cz + c * q)
    # outward normal of the super-ellipse in the horizontal plane
    nx = np.sign(s) * abs(s * q / a) ** (n - 1) / a
    nz = np.sign(c) * abs(c * q / b) ** (n - 1) / b
    nrm = unit(V(nx, 0, nz))
    return p + nrm * offset, nrm


# shoulder girdle: trapezius/clavicle line from the neck to each shoulder
def _yoke(sh, sgn):
    nb = V(sgn * 0.045, 1.535, 0.008 + lean(1.535))
    return rcone(nb, sh + V(0, 0.010, -0.004), 0.050, 0.046)


yokes = _yoke(J['shR'], -1).union(_yoke(J['shL'], 1))
trunk = torso.union(yokes, 0.035)  # torso with the shoulder slope, no arms

# ---------------------------------------------------------------- arms
# Right hand grips the right pack strap near the collarbone; the strap is
# pulled a little off the chest there so the fingers can hook behind its edge.
STRAP_X = 0.105          # shoulder strap centre line (|x|)
STRAP_HALF = 0.026
VEST_OFF = 0.027         # vest panel thickness over the shirt
STRAP_OFF = 0.039        # outer face of the pack strap over the shirt
STRAP_LIFT = 0.028
GRIP_Y = 1.440
_ps = project(trunk.inflate(STRAP_OFF + STRAP_LIFT), V(-STRAP_X - 0.012, GRIP_Y, 0.5), V(0, 0, -1))
_pn = normal_at(trunk, _ps)
_f = V(0.86, 0.51, 0.0)                             # fingers: inwards and up, across the strap
_f = unit(_f - _pn * (_f @ _pn))
_tilt = np.radians(0.0)                           # heel of the hand lifted off the chest
HAND_R_F = unit(_f * np.cos(_tilt) - _pn * np.sin(_tilt))
HAND_R_N = unit(-_pn * np.cos(_tilt) - _f * np.sin(_tilt))   # palm faces the strap
KNUCKLE_R = _ps + _pn * 0.0165
J['wrR'] = KNUCKLE_R - HAND_R_F * 0.098 + _pn * 0.008
_ax = unit(J['wrR'] - J['shR'])
_d0 = unit(V(0, -1, 0) - _ax * (V(0, -1, 0) @ _ax)); _d1 = np.cross(_ax, _d0)
_sw = np.radians(-22.0)                            # elbow down, swung a little outwards
J['elbR'] = ik(J['shR'], J['wrR'], UPPER, FORE, _d0 * np.cos(_sw) + _d1 * np.sin(_sw))
# Left arm hangs relaxed beside the thigh, soft elbow, palm towards the leg.
J['wrL'] = V(0.262, 0.936, 0.052)
J['elbL'] = ik(J['shL'], J['wrL'], UPPER, FORE, V(0.5, 0.0, -1.0))
HAND_L_F = unit(V(-0.035, -1.0, 0.13))
HAND_L_N = unit(V(-1.0, 0.0, -0.22))             # palm faces the thigh
HAND_L_N = unit(HAND_L_N - HAND_L_F * (HAND_L_N @ HAND_L_F))

_UA = [(0.0, 0.058, 0.064), (0.07, 0.057, 0.063), (0.15, 0.053, 0.058), (0.24, 0.047, 0.050), (UPPER, 0.045, 0.047)]
_FA = [(0.0, 0.046, 0.047), (0.06, 0.049, 0.048), (0.13, 0.044, 0.042), (0.21, 0.036, 0.031), (FORE - 0.02, 0.033, 0.028), (FORE + 0.012, 0.031, 0.025)]


def _arm(side):
    sh, el, wr = J['sh' + side], J['elb' + side], J['wr' + side]
    fr_u = V(0, 0, 1)
    up = loft_between(sh, el, _UA, front=fr_u, cap=0.02)
    # forearm "front" = thumb side so the oval wrist is oriented with the hand
    hand_n = HAND_R_N if side == 'R' else HAND_L_N
    fo = loft_between(el, wr, _FA, front=hand_n, cap=0.01)
    return up, fo


UA_R, FA_R = _arm('R')
UA_L, FA_L = _arm('L')


def _deltoid(sh, sgn):
    return ellipsoid(sh + V(sgn * 0.004, -0.012, 0.0), (0.060, 0.072, 0.066))


def arm_shape(side):
    sgn = -1 if side == 'R' else 1
    up, fo = (UA_R, FA_R) if side == 'R' else (UA_L, FA_L)
    el = J['elb' + side]
    s = up.shape().union(_deltoid(J['sh' + side], sgn), 0.03)
    wr = J['wr' + side]
    fa = unit(wr - el)
    sleeve = fo.shape().isect(halfspace(wr - fa * 0.012, fa), 0.004)
    s = s.union(sphere(el, 0.046), 0.02).union(sleeve, 0.02)
    return s


# ---------------------------------------------------------------- legs
_TH = [(0.0, 0.098, 0.103, 0, -0.004), (0.10, 0.097, 0.102, 0, -0.004), (0.22, 0.088, 0.093, 0, 0.0),
       (0.34, 0.076, 0.079, 0, 0.002), (0.443, 0.068, 0.070, 0, 0.0)]
_SH = [(-0.04, 0.068, 0.070, 0, 0.0), (0.0, 0.068, 0.070, 0, 0.0), (0.07, 0.068, 0.071, 0, -0.006), (0.14, 0.068, 0.073, 0, -0.012),
       (0.20, 0.066, 0.069, 0, -0.008), (0.235, 0.056, 0.059, 0, -0.004), (0.285, 0.046, 0.050, 0, 0.0)]


def _leg(side):
    hip, kn, an = J['hip' + side], J['knee' + side], J['ank' + side]
    th = loft_between(hip, kn, _TH, front=V(0, 0, 1), cap=0.02)
    shk = loft_between(kn, an, _SH, front=V(0, 0, 1), cap=0.0)
    return th, shk


TH_R, SK_R = _leg('R')
TH_L, SK_L = _leg('L')


def leg_shape(side):
    th, shk = (TH_R, SK_R) if side == 'R' else (TH_L, SK_L)
    kn = J['knee' + side]
    return th.shape().union(sphere(kn + V(0, 0, 0.006), 0.064), 0.03).union(shk.shape(), 0.03)


glutes = ellipsoid(V(-0.094, 0.950, -0.066), (0.080, 0.090, 0.064)).union(
    ellipsoid(V(0.071, 0.940, -0.064), (0.080, 0.090, 0.064)), 0.03)

# ---------------------------------------------------------------- head
NECK_BASE = V(0.0, 1.535, 0.012 + lean(1.535))
HEAD_PIVOT = V(-0.002, 1.605, 0.020 + lean(1.605))
R_HEAD = rot_y(-8.0) @ rot_x(6.0)   # turned a little to the wearer's right, chin lowered
HEAD_C = HEAD_PIVOT + R_HEAD @ V(0, 0.092, 0.020)   # between the ears


def hp(x, y, z):
    """Head-local point -> world."""
    return HEAD_C + R_HEAD @ V(x, y, z)


def head_local(X, Y, Z):
    return to_local(X, Y, Z, HEAD_C, R_HEAD)


def head_skin():
    """Bare head and neck volume (the balaclava follows it)."""
    cr = ellipsoid(hp(0, 0.026, -0.012), (0.078, 0.095, 0.097), R_HEAD)
    face = ellipsoid(hp(0, -0.040, 0.022), (0.064, 0.082, 0.074), R_HEAD)
    jaw = rcone(hp(-0.045, -0.068, 0.010), hp(0, -0.094, 0.062), 0.026, 0.026).union(
        rcone(hp(0.045, -0.068, 0.010), hp(0, -0.094, 0.062), 0.026, 0.026), 0.02)
    nose = rcone(hp(0, 0.006, 0.090), hp(0, -0.036, 0.101), 0.010, 0.0125)
    cheek = ellipsoid(hp(-0.046, -0.022, 0.060), (0.024, 0.020, 0.024), R_HEAD).union(
        ellipsoid(hp(0.046, -0.022, 0.060), (0.024, 0.020, 0.024), R_HEAD))
    brow = rcone(hp(-0.040, 0.022, 0.078), hp(0.040, 0.022, 0.078), 0.016, 0.0159)
    neck = rcone(NECK_BASE + V(0, -0.02, 0), hp(0, -0.045, -0.022), 0.060, 0.055)
    s = cr.union(face, 0.03).union(jaw, 0.02).union(nose, 0.012).union(cheek, 0.02).union(brow, 0.02)
    return s.union(neck, 0.03)
