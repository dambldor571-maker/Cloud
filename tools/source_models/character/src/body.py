"""Body mesh (suit + skin) built as lofted quad rings fitted to the reference silhouettes."""
import math
import numpy as np
from meshkit import Kit, superquadrant, catmull, smoothstep, smax
from common import prof, S
import limbs, head

side_front = prof('side_front'); side_back = prof('side_back')
torso_hw_m = prof('torso_hw'); leg_in = prof('leg_in'); leg_out = prof('leg_out')

NT = 40           # torso ring vertex count (full ring); half ring = 21 columns j=0..20
NL = 24           # leg ring
NA = 20           # arm ring

_front_base_up = catmull([405, 420, 440, 460, 480, 520, 560, 604],
                         [262, 276, 292, 305, 315, 329, 338, 346.4])
_thw_up = catmull([411, 440, 470, 508, 532, 552, 572, 592, 604], [141, 136, 130, 121, 114, 107.5, 101.5, 96, 93.6])


def front_base(y):
    """chest/belly front line without the bust"""
    return _front_base_up(y) if y < 604 else side_front(y)


def thw(y):
    return _thw_up(y) if y < 604 else torso_hw_m(min(y, 894))


# ---------------------------------------------------------------- torso
# rows: (y_front, y_side, y_back, half_width or None)
TORSO_ROWS = [(y, y, y, None) for y in
              (872, 852, 832, 812, 792, 772, 752, 732, 712, 692, 672, 652, 632, 612, 592, 572, 552, 532)]
ARMPIT = len(TORSO_ROWS)            # index of the armpit ring
TORSO_ROWS.append((514, 508, 512, 121))
_KS = (462, 411, 436, 141)
for i in range(1, 6):
    t = i / 6.0
    TORSO_ROWS.append((514 + (_KS[0] - 514) * t, 508 + (_KS[1] - 508) * t, 512 + (_KS[2] - 512) * t,
                       121 + (141 - 121) * t))
SHOULDER = len(TORSO_ROWS)          # index of the shoulder-top ring
TORSO_ROWS += [_KS, (448, 404, 422, 112), (434, 398, 409, 84), (421, 392, 397, 58), (411, 386, 389, 45)]
NECKBASE = len(TORSO_ROWS) - 1

BREAST = dict(cx=74, cy=546, rx_in=62, rx_out=64, ry_up=92, ry_dn=58, h=44)


def breast_height(x, y):
    b = BREAST
    dx = x - b['cx']; dy = y - b['cy']
    rx = b['rx_in'] if dx < 0 else b['rx_out']
    ry = b['ry_up'] if dy < 0 else b['ry_dn']
    r2 = (dx / rx) ** 2 + (dy / ry) ** 2
    if r2 >= 1:
        return 0.0
    # upper slope soft, lower pole full
    ang = math.atan2(dy / ry, dx / rx)            # -pi/2 = up
    up = max(0.0, -math.sin(ang))
    e = 0.62 + 0.75 * up
    return b['h'] * (1 - r2) ** e


def torso_ring(row):
    yf, ys, yb, hw = row
    if hw is None:
        hw = thw(ys)
    F = front_base(yf)
    B = side_back(yb)
    yc = 0.5 * (F + B) + 4
    # shape exponents
    hipness = smoothstep(770, 860, ys)
    nf = 2.25 + 0.15 * hipness
    nb = 2.2 + 0.5 * hipness
    cleft = 0.04 + 0.30 * smoothstep(800, 872, ys)
    pts = []
    xq, dq = superquadrant(hw, F - yc, nf, 10)
    for i in range(10):
        w = math.sin(0.5 * math.pi * i / 10.0) ** 2
        x = xq[i]; d = yc + dq[i]
        pts.append([x, d, yf + (ys - yf) * w])
    xq, dq = superquadrant(hw, yc - B, nb, 10)
    for i in range(10, -1, -1):
        w = math.sin(0.5 * math.pi * i / 10.0) ** 2
        x = xq[i]
        g = math.exp(-(x / 24.0) ** 2)
        d = yc - dq[i] * (1 - cleft * g)
        pts.append([x, d, yb + (ys - yb) * w])
    # order is j=0..9 (front quadrant), then side..back (i=10..0)
    pts = pts[:10] + pts[10:]
    # bust
    out = []
    for (x, d, y) in pts:
        h = breast_height(x, y)
        if h > 0 and d > yc:
            r0 = math.hypot(x, d - yc)
            ux, ud = x / r0, (d - yc) / r0
            # push mostly forward, a little outward
            x += h * ux * 0.35
            d += h * (0.75 + 0.25 * ud)
        out.append([x, d, y])
    return out


# ---------------------------------------------------------------- legs
LEG_ROWS = [900, 922, 946, 970, 996, 1024, 1052, 1080, 1108, 1136, 1160, 1182, 1200, 1218, 1236, 1254,
            1276, 1300, 1326, 1352, 1380, 1410, 1440, 1470, 1500, 1528, 1552, 1574]


def leg_ring(y, n_exp=2.15):
    xi = max(leg_in(y), 2.6); xo = leg_out(y)
    F = side_front(y); B = side_back(y)
    cx = 0.5 * (xi + xo); rx = 0.5 * (xo - xi)
    cd = 0.5 * (F + B); rd = 0.5 * (F - B)
    pts = []
    e = 2.0 / n_exp
    for q in range(NL):
        phi = math.radians(-45 + 15 * q)
        sx, cxn = math.sin(phi), math.cos(phi)
        x = cx + rx * math.copysign(abs(sx) ** e, sx)
        d = cd + rd * math.copysign(abs(cxn) ** e, cxn)
        pts.append([x, d, y])
    return pts


HOLE_COLS = (8, 12)        # armscye spans torso columns 8..12


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


# ---------------------------------------------------------------- arm (A-pose)
ARM_ANGLE = math.radians(40.0)                    # from vertical, in the frontal plane
SH_JOINT = np.array([146.0, 228.0, 452.0])        # shoulder joint (px space)
ARM_DIR = np.array([math.sin(ARM_ANGLE), 0.0, math.cos(ARM_ANGLE)])
UPPER_LEN = 240.0
FORE_DIR = unit([math.sin(ARM_ANGLE), 0.105, math.cos(ARM_ANGLE)])
FORE_LEN = 215.0
ELBOW = SH_JOINT + ARM_DIR * UPPER_LEN
WRIST = ELBOW + FORE_DIR * FORE_LEN
SCYE_C = np.array([132.5, 228.0, 459.5])
SCYE_UP = unit([17.0, 0.0, -97.0])
SCYE_N = np.array([-SCYE_UP[2], 0.0, SCYE_UP[0]])
SCYE_AV, SCYE_AD = 49.2, 40.0

_arm_av = catmull([55, 90, 130, 170, 205, 240, 270, 300, 340, 380, 420, 445, 456],
                  [38, 33.5, 30.5, 29.5, 29.5, 30.5, 33, 33.5, 30, 25.5, 21.5, 19.5, 19.0])
_arm_ad = catmull([55, 90, 130, 170, 205, 240, 270, 300, 340, 380, 420, 445, 456],
                  [41, 42, 40, 37, 35, 33.5, 34, 33.5, 30.5, 26.5, 23, 21.5, 21.5])
ARM_STATIONS = [90, 125, 160, 192, 218, 240, 262, 288, 318, 348, 378, 406, 430, 448]


def arm_frame(t):
    t = unit(t)
    up0 = np.array([t[2], 0.0, -t[0]])
    up = unit(up0 - np.dot(up0, t) * t)
    fwd = np.array([0.0, 1.0, 0.0])
    fwd = unit(fwd - np.dot(fwd, t) * t)
    return up, fwd


def arm_axis_point(s):
    """point on the arm axis at distance s from the shoulder joint, and tangent"""
    if s <= UPPER_LEN - 18:
        return SH_JOINT + ARM_DIR * s, ARM_DIR
    if s >= UPPER_LEN + 18:
        return ELBOW + FORE_DIR * (s - UPPER_LEN), FORE_DIR
    w = (s - (UPPER_LEN - 18)) / 36.0
    p = (SH_JOINT + ARM_DIR * s) * (1 - w) + (ELBOW + FORE_DIR * (s - UPPER_LEN)) * w
    return p, unit(ARM_DIR * (1 - w) + FORE_DIR * w)


def ring_pts(c, up, fwd, av, ad, n=NA, bias=None):
    pts = []
    for a in range(n):
        psi = 2 * math.pi * a / n
        pts.append(c + av * math.cos(psi) * up + ad * math.sin(psi) * fwd)
    return pts


def build_arm(K, loop):
    Q = SH_JOINT + ARM_DIR * 55.0
    L = np.linalg.norm(Q - SCYE_C) * 1.15
    prev = loop
    rings = [loop]
    ncap = 4
    for i in range(1, ncap + 1):
        t = i / float(ncap)
        h00 = 2 * t ** 3 - 3 * t ** 2 + 1; h10 = t ** 3 - 2 * t ** 2 + t
        h01 = -2 * t ** 3 + 3 * t ** 2; h11 = t ** 3 - t ** 2
        c = h00 * SCYE_C + h10 * L * SCYE_N + h01 * Q + h11 * L * ARM_DIR
        dt = 1e-3
        t2 = t + dt
        c2 = ((2 * t2 ** 3 - 3 * t2 ** 2 + 1) * SCYE_C + (t2 ** 3 - 2 * t2 ** 2 + t2) * L * SCYE_N
              + (-2 * t2 ** 3 + 3 * t2 ** 2) * Q + (t2 ** 3 - t2 ** 2) * L * ARM_DIR)
        tan = unit(c2 - c)
        up, fwd = arm_frame(tan)
        bulge = math.sin(math.pi * t) * 5.0          # deltoid
        av = SCYE_AV + (_arm_av(55) - SCYE_AV) * t + bulge
        ad = SCYE_AD + (_arm_ad(55) - SCYE_AD) * t + bulge * 0.6
        r = K.ring(ring_pts(c + up * bulge * 0.5, up, fwd, av, ad), part='arm', k=i, s=55.0 * t)
        K.bridge(prev, r, part='arm')
        rings.append(r); prev = r
    for k, s in enumerate(ARM_STATIONS):
        c, tan = arm_axis_point(s)
        up, fwd = arm_frame(tan)
        r = K.ring(ring_pts(c, up, fwd, _arm_av(s), _arm_ad(s)), part='arm', k=ncap + 1 + k, s=s)
        K.bridge(prev, r, part='arm')
        rings.append(r); prev = r
    K.arm_rings = rings
    return prev


def build_body(kit):
    K = kit
    rings = []
    j0, j1 = HOLE_COLS
    for k, row in enumerate(TORSO_ROWS):
        pts = torso_ring(row)
        r = []
        for j, p in enumerate(pts):
            if ARMPIT < k < SHOULDER and j0 < j < j1:
                r.append(None)
            else:
                r.append(K.add(p, part='torso', k=k, j=j))
        rings.append(r)
    for k in range(len(rings) - 1):
        a, b = rings[k], rings[k + 1]
        for j in range(20):
            if ARMPIT <= k < SHOULDER and j0 <= j < j1:
                continue
            K.quad(a[j], a[j + 1], b[j + 1], b[j], part='torso')
    K.torso_rings = rings

    # ---- armscye loop: top centre, towards the front, down, bottom, back, up
    top, bot = rings[SHOULDER], rings[ARMPIT]
    loop = [top[10], top[9], top[8]] + [rings[k][8] for k in range(SHOULDER - 1, ARMPIT, -1)] \
        + [bot[8], bot[9], bot[10], bot[11], bot[12]] + [rings[k][12] for k in range(ARMPIT + 1, SHOULDER)] \
        + [top[12], top[11]]
    assert len(loop) == NA
    fixed = {}
    fwd = np.array([0.0, 1.0, 0.0])
    for a, vi in enumerate(loop):
        psi = 2 * math.pi * a / NA
        fixed[vi] = SCYE_C + SCYE_AV * math.cos(psi) * SCYE_UP + SCYE_AD * math.sin(psi) * fwd
    region = [rings[k][j] for k in range(ARMPIT - 3, SHOULDER + 3) for j in range(3, 18)
              if rings[k][j] is not None]
    K.diffuse_displacement(fixed, region, iters=40)
    K.head_info = head.build_head(K, rings[NECKBASE])
    wrist = build_arm(K, loop)
    K.wrist_ring = wrist
    up, fwd = arm_frame(FORE_DIR)
    K.hand_info = limbs.build_hand(K, wrist, WRIST, FORE_DIR, up, fwd)

    # ---- crotch strip (centre column + left column), m interior rows
    m = 5
    t0 = rings[0]
    pf0, pf1 = K.P(t0[0]), K.P(t0[1])
    pb0, pb1 = K.P(t0[20]), K.P(t0[19])
    sc, sl = [t0[0]], [t0[1]]
    for i in range(1, m + 1):
        u = i / (m + 1.0)
        sdip = math.sin(math.pi * u) ** 0.8
        d = pf0[1] + (pb0[1] - pf0[1]) * (0.5 - 0.5 * math.cos(math.pi * u))
        sc.append(K.add([0.0, d, 872 + 24 * sdip], part='crotch'))
        x = (pf1[0] + (pb1[0] - pf1[0]) * u) * (1 - 0.5 * sdip)
        d2 = pf1[1] + (pb1[1] - pf1[1]) * (0.5 - 0.5 * math.cos(math.pi * u))
        sl.append(K.add([x, d2, 872 + 19 * sdip], part='crotch'))
    sc.append(t0[20]); sl.append(t0[19])
    for i in range(m + 1):
        K.quad(sc[i], sc[i + 1], sl[i + 1], sl[i], part='crotch')
    top = [t0[j] for j in range(1, 20)] + [sl[i] for i in range(m, 0, -1)]
    assert len(top) == NL
    prev = top
    leg_rings = []
    for k, y in enumerate(LEG_ROWS):
        pts = leg_ring(y)
        if k == 0:
            for q in range(19, 24):
                pts[q][2] -= 5.0
        r = K.ring(pts, part='leg', k=k)
        K.bridge(r, prev, part='leg')
        leg_rings.append(r); prev = r
    K.leg_rings = leg_rings
    yl = LEG_ROWS[-1]
    K.foot_info = limbs.build_foot(K, prev, 0.5 * (max(leg_in(yl), 2.6) + leg_out(yl)))
    idx = sc[1:-1] + sl[1:-1] + leg_rings[0][17:] + leg_rings[0][:2]
    K.relax(idx, iters=3, factor=0.5)
    return K
