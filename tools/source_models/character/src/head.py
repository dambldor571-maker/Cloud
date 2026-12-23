"""Head and neck: horizontal quad rings fitted to the face outline / profile, with eye and mouth
openings built as concentric loops. Everything in reference px space (X, D, Yrow)."""
import math
import numpy as np
from meshkit import catmull, smoothstep, smax

NCOL = 21          # half ring columns j=0..20
JS = 13            # column at the side (widest) point for head rings

# ----------------------------------------------------------------- shape tables (px)
_hw = catmull([118, 121, 129, 142, 158, 176, 194, 210, 225, 240, 254, 268, 280, 290, 300, 308, 316, 324, 332, 340, 346, 350.2],
              [8, 30, 52, 68, 76.5, 80.5, 82, 82, 81.5, 80, 78.5, 76, 72.5, 67.5, 62.5, 57.5, 51, 42.5, 31.5, 19, 10.5, 4.5])
_Df = catmull([118, 121, 129, 142, 158, 176, 194, 210, 225, 233, 240, 254, 268, 280, 290, 300, 308, 316, 324, 332, 341, 346, 350.2],
              [246, 262, 287, 307, 320, 328.5, 333, 334.5, 333.5, 331.5, 329.5, 327.8, 327.5, 328, 328.5, 328, 327, 325.2, 324, 322.6, 322, 319.5, 314.0])
_Db = catmull([118, 121, 129, 142, 158, 176, 194, 210, 225, 240, 254, 268, 280, 290, 300, 308, 316, 324, 332, 340, 350, 364, 380, 389],
              [218, 202, 176, 152, 136, 126, 121, 119.5, 119.5, 121.5, 125, 131, 139, 148, 158.5, 167, 174, 178.5, 180.3, 180.6, 180.4, 177.6, 173.6, 170])
_Ds = catmull([118, 200, 240, 268, 290, 300, 308, 316, 324, 332, 340, 346, 350.2],
              [232, 230, 232, 237, 243, 246, 252, 260, 272, 287, 302, 310, 311])
_nf = catmull([118, 150, 200, 240, 268, 290, 308, 320, 335, 350.2],
              [2.0, 2.15, 2.35, 2.7, 2.75, 2.7, 2.55, 2.45, 2.25, 2.0])
_nb = catmull([118, 200, 300, 350.2], [2.0, 2.15, 2.1, 2.0])
# neck / skull base ellipse
_hwn = catmull([296, 300, 308, 316, 324, 332, 340, 350, 362, 380, 386], [61.5, 59, 54, 48.5, 43.5, 39.5, 36.8, 35, 34, 34.5, 36])
_Dnf = catmull([296, 320, 352, 357, 372, 391, 411], [276, 268, 259, 258, 254, 253, 264])
_bj = catmull([296, 308, 320, 335, 350.2], [86, 74, 62, 52, 48])        # jaw shape back extent
COMPOSITE_Y = 296.0

_nose = catmull([248, 256, 264, 271, 278, 284, 288.5, 291.5, 294.5, 297.5, 301],
                [0, 0.6, 1.8, 3.6, 6.4, 9.2, 11.6, 8.6, 4.4, 1.4, 0])
_nose_sx = catmull([248, 270, 288.5, 301], [4.5, 5.2, 7.0, 7.5])


def bumps(x, y):
    """nose and lip relief added to the base mask (D offset)"""
    d = 0.0
    if 248 < y < 301:
        d += _nose(y) * math.exp(-(x / _nose_sx(y)) ** 2)
    # lips
    g = math.exp(-(x / 11.0) ** 2)
    d += 1.1 * g * math.exp(-((y - 310.0) / 3.4) ** 2)
    d += 1.5 * g * math.exp(-((y - 322.5) / 3.6) ** 2)
    d -= 1.3 * math.exp(-(x / 13.0) ** 2) * math.exp(-((y - 316.0) / 1.8) ** 2)
    # chin ball
    d += 0.8 * math.exp(-(x / 12.0) ** 2) * math.exp(-((y - 339.0) / 5.0) ** 2)
    # soft cheek fullness
    d += 1.8 * math.exp(-((x - 46) / 20.0) ** 2) * math.exp(-((y - 292.0) / 16.0) ** 2)
    # eye-socket plane: slight recess around the eyes
    d -= 1.6 * math.exp(-((x - 44) / 22.0) ** 2) * math.exp(-((y - 252.0) / 10.0) ** 2)
    return d


_slice_cache = {}
NS = 160
Y_TOP = 270.0          # rows at and above this are horizontal slices
Y_CHIN = 351.0


def _superpt(t, a, b, n):
    e = 2.0 / n
    return a * math.sin(t) ** e, b * math.cos(t) ** e


def _arc(xs, ds):
    return np.concatenate([[0], np.cumsum(np.hypot(np.diff(xs), np.diff(ds)))])


def front_part(y):
    """dense outline of the face/skull from the front centre to the widest point"""
    key = ('f', round(y, 3))
    if key in _slice_cache:
        return _slice_cache[key]
    y = min(max(y, 118.0), Y_CHIN - 0.3)
    hw, Df, Ds, nf = _hw(min(y, 350.2)), _Df(min(y, 350.2)), _Ds(min(y, 350.2)), _nf(min(y, 350.2))
    if y > 350.2:
        hw *= (Y_CHIN - y) / (Y_CHIN - 350.2)
    xs, ds = [], []
    for i in range(NS + 1):
        t = 0.5 * math.pi * i / NS
        x, d = _superpt(t, hw, Df - Ds, nf)
        xs.append(x); ds.append(Ds + d)
    xs = np.array(xs); ds = np.array(ds)
    out = (xs, ds, _arc(xs, ds))
    _slice_cache[key] = out
    return out


def front_pt(y, f):
    xs, ds, s = front_part(y)
    t = f * s[-1]
    return float(np.interp(t, s, xs)), float(np.interp(t, s, ds))


def neck_dims(y):
    hwn = _hwn(min(max(y, 296), 386)); Dnf = _Dnf(min(max(y, 296), 411)); Db = _Db(min(y, 389))
    return hwn, Dnf, Db


def back_pt(y, b):
    """lateral back surface (skull above, neck below), b = arc fraction from the side point to the back centre"""
    def quarter(hw, Dside, Db, n):
        xs, ds = [], []
        for i in range(61):
            t = 0.5 * math.pi * i / 60
            x, d = _superpt(0.5 * math.pi - t, hw, Dside - Db, n)
            xs.append(x); ds.append(Dside - d)
        xs = np.array(xs); ds = np.array(ds); s = _arc(xs, ds)
        return float(np.interp(b * s[-1], s, xs)), float(np.interp(b * s[-1], s, ds))
    ws = 1.0 - smoothstep(300, 320, y)
    px = pd = 0.0
    if ws > 0:
        yy = min(y, 350.2)
        x, d = quarter(_hw(yy), _Ds(yy), _Db(yy), _nb(yy))
        px += ws * x; pd += ws * d
    if ws < 1:
        hwn, Dnf, Db = neck_dims(y)
        x, d = quarter(hwn, 0.5 * (Dnf + Db), Db, 2.0)
        px += (1 - ws) * x; pd += (1 - ws) * d
    return px, pd


def neck_front_pt(y, f):
    hwn, Dnf, Db = neck_dims(y)
    Dc = 0.5 * (Dnf + Db)
    xs, ds = [], []
    for i in range(61):
        t = 0.5 * math.pi * i / 60
        xs.append(hwn * math.sin(t)); ds.append(Dc + (Dnf - Dc) * math.cos(t))
    xs = np.array(xs); ds = np.array(ds); s = _arc(xs, ds)
    return float(np.interp(f * s[-1], s, xs)), float(np.interp(f * s[-1], s, ds))


def slice_plan(y):
    xs, ds, s = front_part(y)
    return xs, ds


def face_D(x, y):
    """front surface depth at (x, y) including nose/lip relief"""
    y = min(max(y, 118.0), 350.2)
    xs, ds, s = front_part(y)
    x = min(abs(x), xs[-1] - 1e-6)
    return float(np.interp(x, xs, ds)) + bumps(x, y)


def face_P(x, y, off=0.0):
    """point on the face surface, optionally offset along the outward normal"""
    d = face_D(x, y)
    if off == 0.0:
        return np.array([x, d, y])
    return np.array([x, d, y]) + face_N(x, y) * off


def face_N(x, y):
    e = 0.6
    dx = (face_D(x + e, y) - face_D(x - e, y)) / (2 * e)
    dy = (face_D(x, y + e) - face_D(x, y - e)) / (2 * e)
    n = np.array([-dx, 1.0, -dy]); return n / np.linalg.norm(n)


_XT = [0, 5.0, 10.5, 17.0, 28.0, 39.0, 50.0, 61.0, 71.5]     # column x targets at eye level, j=0..8


def head_fractions():
    """a_j: arc fraction of the front part for columns j<=JS ; b_j: fraction of the back part for j>=JS"""
    xs, ds, s = front_part(254.5)
    fr = [float(np.interp(xt, xs, s)) for xt in _XT]
    a8, aside = fr[-1], s[-1]
    for j in range(9, JS + 1):
        fr.append(a8 + (aside - a8) * (j - 8) / float(JS - 8))
    a = np.array(fr) / aside
    b = np.array([(j - JS) / float(NCOL - 1 - JS) for j in range(JS, NCOL)])
    return a, b


_border = None


def border_at(a):
    """jaw border (chin bottom centre -> jaw angle) at arc fraction a: returns (x, D, y)"""
    global _border
    if _border is None:
        pts = [(0.0, 314.0, Y_CHIN)]
        for y in np.linspace(350.6, 300.0, 80):
            yy = min(y, 350.2)
            hw = _hw(yy) * ((Y_CHIN - y) / (Y_CHIN - 350.2) if y > 350.2 else 1.0)
            pts.append((hw, _Ds(yy), y))
        P = np.array(pts)
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        _border = (P, s)
    P, s = _border
    t = a * s[-1]
    return tuple(float(np.interp(t, s, P[:, i])) for i in range(3))


HEAD_ROWS = [350.2, 346, 340, 332, 324, 316, 308, 301.5, 295, 289.5, 284, 277.5, 270, 262.25, 254.5, 246.75, 239,
             232, 224, 210, 194, 176, 158, 142, 129, 121]
EYE_ROWS = (12, 16)       # indices into HEAD_ROWS: 270 .. 239
EYE_COLS = (3, 8)
MOUTH_ROWS = (4, 6)       # 324 .. 308
MOUTH_COLS = (0, 4)

# eye opening outline (front view px): inner corner, outer corner
EYE_IN = (23.5, 256.8); EYE_OUT = (66.5, 250.0)
EYE_HUP, EYE_HLO = 8.6, 9.6
IRIS_C = (41.6, 254.2); IRIS_R = 10.6


def eye_curve(u, upper, closed=0.0):
    """point (x, y) on the lid margin, u in 0..1 from inner to outer corner"""
    x = EYE_IN[0] + (EYE_OUT[0] - EYE_IN[0]) * u
    yl = EYE_IN[1] + (EYE_OUT[1] - EYE_IN[1]) * u
    up = yl - EYE_HUP * math.sin(math.pi * u ** 0.80) ** 0.72
    lo = yl + EYE_HLO * math.sin(math.pi * u ** 1.15) ** 0.85
    if upper:
        return x, up + (lo - up) * closed * 0.93
    return x, lo - (lo - up) * closed * 0.07


def eye_outline(n):
    """n points around the lid margin (closed loop), starting at the inner corner, going along the
    UPPER lid to the outer corner and back along the lower lid. Returns (x, y, u, upper)."""
    pts = []
    nu = n // 2
    for i in range(nu):
        u = i / float(nu)
        pts.append(eye_curve(u, True) + (u, True))
    for i in range(n - nu):
        u = 1.0 - i / float(n - nu)
        pts.append(eye_curve(u, False) + (u, False))
    return pts


def build_head(K, base):
    """base: torso neck-base ring (21 indices). Returns info dict."""
    info = {}
    A, B = head_fractions()
    # torso layout: arc fractions of the existing neck-base ring, split at its side column (10)
    P = np.array([K.v[i] for i in base])
    YB_SIDE, YB_BACK = 300.0, 316.0
    YN_FRONT, YN_SIDE, YN_BACK = 354.0, 327.0, 339.0

    def yb_back(b):
        return YB_SIDE + (YB_BACK - YB_SIDE) * 0.5 * (1 - math.cos(math.pi * b))

    # ---- border ring
    border = []
    for j in range(NCOL):
        if j <= JS:
            border.append(list(border_at(A[j])))
        else:
            b = B[j - JS]; y = yb_back(b)
            x, d = back_pt(y, b)
            border.append([x, d, y])
    border[0][0] = 0.0; border[-1][0] = 0.0
    # ---- neck-top ring (where the under-jaw meets the neck)
    ntop = []
    for j in range(NCOL):
        if j <= JS:
            t = j / float(JS)
            y = YN_FRONT + (YN_SIDE - YN_FRONT) * math.sin(0.5 * math.pi * t) ** 1.6
            x, d = neck_front_pt(y, t)
        else:
            b = B[j - JS]
            y = YN_SIDE + (YN_BACK - YN_SIDE) * 0.5 * (1 - math.cos(math.pi * b))
            x, d = back_pt(y, b)
        ntop.append([x, d, y])
    ntop[0][0] = 0.0; ntop[-1][0] = 0.0
    # ---- neck rings between the collar ring and the neck-top ring
    rings = [base]
    nneck = 3
    for i in range(1, nneck + 1):
        w = i / float(nneck + 1)
        r = []
        for j in range(NCOL):
            p0 = P[j]; p1 = np.array(ntop[j])
            y = p0[2] + (p1[2] - p0[2]) * w
            # position on the neck ellipse at this height, fraction blended torso->head layout
            if j <= 10:
                ft = j / 10.0
            else:
                ft = None
            fh = (j / float(JS)) if j <= JS else None
            if j <= 10:
                xa, da = neck_front_pt(y, ft)
            else:
                xa, da = back_pt(max(y, 321), (j - 10) / 10.0)
            if j <= JS:
                xb, db = neck_front_pt(y, fh)
            else:
                xb, db = back_pt(max(y, 321), B[j - JS])
            x = xa * (1 - w) + xb * w; d = da * (1 - w) + db * w
            # ease out of the collar ring shape
            e = (1 - w) ** 2 * 0.6
            x = x * (1 - e) + p0[0] * e; d = d * (1 - e) + p0[1] * e
            r.append(K.add([x, d, y], part='neck', k=i, j=j))
        K.v[r[0]][0] = 0.0; K.v[r[-1]][0] = 0.0
        rings.append(r)
    rt = [K.add(p, part='neck', k=nneck + 1, j=j) for j, p in enumerate(ntop)]
    rings.append(rt)
    # ---- under-jaw rings
    for i, t in enumerate((0.36, 0.70)):
        r = []
        for j in range(NCOL):
            a = np.array(ntop[j]); b = np.array(border[j])
            p = a + (b - a) * t
            p[2] -= 2.2 * math.sin(math.pi * t) * math.exp(-((j - 7) / 5.0) ** 2)     # slightly hollow
            r.append(K.add(p, part='neck', k=nneck + 2 + i, j=j))
        rings.append(r)
    # ---- head rings
    head_rings = []
    for k, y in enumerate(HEAD_ROWS):
        r = []
        tau = (HEAD_ROWS[0] - y) / (HEAD_ROWS[0] - Y_TOP)
        for j in range(NCOL):
            if k == 0:
                p = list(border[j])
            elif y >= Y_TOP - 1e-6:
                if j <= JS:
                    yb = border[j][2]
                    yy = yb + (Y_TOP - yb) * tau
                    f = A[j] + (1 - A[j]) * (1 - tau) ** 4.0 * (0.0 if j == 0 else 1.0)
                    x, d = front_pt(yy, f)
                else:
                    b = B[j - JS]; yb = yb_back(b)
                    yy = yb + (Y_TOP - yb) * tau
                    x, d = back_pt(yy, b)
                p = [x, d, yy]
            else:
                if j <= JS:
                    x, d = front_pt(y, A[j])
                else:
                    x, d = back_pt(y, B[j - JS])
                p = [x, d, y]
            if j in (0, NCOL - 1):
                p[0] = 0.0
            if j <= JS:
                p[1] += bumps(p[0], p[2])
            hole = (EYE_ROWS[0] < k < EYE_ROWS[1] and EYE_COLS[0] < j < EYE_COLS[1]) or \
                   (MOUTH_ROWS[0] < k < MOUTH_ROWS[1] and j < MOUTH_COLS[1])
            r.append(None if hole else K.add(p, part='head', k=k, j=j))
        head_rings.append(r)
    seq = rings + head_rings
    for a, b in zip(seq[:-1], seq[1:]):
        for j in range(NCOL - 1):
            q = (a[j], a[j + 1], b[j + 1], b[j])
            if any(v is None for v in q):
                continue
            K.quad(*q, mat='skin', part='head')
    # --- crown pole
    top = head_rings[-1]
    pole = K.add([0.0, 232.0, 117.6], part='head', k=len(HEAD_ROWS), j=0)
    for j in range(0, NCOL - 1, 2):
        K.quad(top[j], top[j + 1], top[j + 2], pole, mat='skin', part='head')
    info['rings'] = head_rings
    info['neck'] = rings

    # --- eye: orbit loop (grid block boundary) -> lid margin loops
    r0, r1 = EYE_ROWS; c0, c1_ = EYE_COLS
    # order: start at the inner-lower corner?  build loop starting at inner column middle, going up
    loop = []
    # inner column (c0) from bottom row to top row
    for k in range(r0, r1 + 1):
        loop.append(head_rings[k][c0])
    for j in range(c0 + 1, c1_ + 1):
        loop.append(head_rings[r1][j])
    for k in range(r1 - 1, r0 - 1, -1):
        loop.append(head_rings[k][c1_])
    for j in range(c1_ - 1, c0, -1):
        loop.append(head_rings[r0][j])
    n = len(loop)
    # rotate the loop so that index 0 is the vertex nearest to the inner corner direction
    Pl = np.array([K.v[i] for i in loop])
    cen = np.array([0.5 * (EYE_IN[0] + EYE_OUT[0]), 0.5 * (EYE_IN[1] + EYE_OUT[1])])
    ang_in = math.atan2(EYE_IN[1] - cen[1], EYE_IN[0] - cen[0])
    angs = [math.atan2(p[2] - cen[1], p[0] - cen[0]) for p in Pl]
    start = min(range(n), key=lambda i: abs(((angs[i] - ang_in + math.pi) % (2 * math.pi)) - math.pi))
    loop = loop[start:] + loop[:start]
    # make sure the loop runs inner -> upper lid -> outer (y decreasing first)
    if K.v[loop[1]][2] > K.v[loop[0]][2]:
        loop = [loop[0]] + loop[1:][::-1]
    out = eye_outline(n)
    margin_xy = [(x, y) for (x, y, u, up) in out]
    L1, L2, L3, L4 = [], [], [], []
    for i, vi in enumerate(loop):
        p0 = np.array(K.v[vi]); x, y = margin_xy[i]
        xm, ym = p0[0] + (x - p0[0]) * 0.55, p0[2] + (y - p0[2]) * 0.55
        tg = dict(part='head', eye=1, eu=out[i][2], eup=out[i][3])
        L1.append(K.add(face_P(xm, ym), ering=1, **tg))
        L2.append(K.add(face_P(x, y, 0.35), ering=2, **tg))
        # lid thickness / socket
        cx, cy = cen
        xi, yi = x + (cx - x) * 0.03, y + (cy - y) * 0.03
        n3 = face_N(x, y)
        L3.append(K.add(face_P(xi, yi) - n3 * 2.4, ering=3, **tg))
        xo, yo = x - (cx - x) * 0.10, y - (cy - y) * 0.22
        L4.append(K.add(face_P(xo, yo) - n3 * 9.0, ering=4, **tg))
    K.bridge(loop, L1, mat='skin', part='head')
    K.bridge(L1, L2, mat='skin', part='head')
    K.bridge(L2, L3, mat='skin', part='head')
    K.bridge(L3, L4, mat='lash', part='head')
    info['eye_loops'] = [loop, L1, L2, L3, L4]

    # --- mouth: half loop from top centre around the corner to bottom centre
    m0, m1 = MOUTH_ROWS; mc = MOUTH_COLS[1]
    half = [head_rings[m1][j] for j in range(0, mc + 1)] + \
           [head_rings[k][mc] for k in range(m1 - 1, m0, -1)] + \
           [head_rings[m0][j] for j in range(mc, -1, -1)]
    nh = len(half)
    MW, MY = 11.8, 316.0

    def lip_pt(i, grow_x, hu, hl, depth, gap):
        """i-th point of a lip loop: parameter from top centre (0) to bottom centre (nh-1)"""
        t = i / float(nh - 1)                    # 0 top centre, 0.5 corner, 1 bottom centre
        a = math.pi * t
        x = grow_x * math.sin(a) ** 0.8
        corner_y = MY + 0.9 * (x / MW) ** 2       # corners very slightly down (neutral)
        if t <= 0.5:
            y = corner_y - (hu * math.cos(a) ** 0.9 if t < 0.5 else 0.0) - gap * math.cos(a)
        else:
            y = corner_y + hl * (-math.cos(a)) ** 0.9 + gap * (-math.cos(a))
        p = face_P(x, y)
        nrm = face_N(x, y)
        return p - nrm * depth
    M1 = [K.add(lip_pt(i, MW + 2.6, 4.4, 5.4, 0.0, 0.0), part='head', mouth=1, mring=1, mt=i / float(nh - 1)) for i in range(nh)]
    M2 = [K.add(lip_pt(i, MW, 0.0, 0.0, 0.6, 0.38), part='head', mouth=1, mring=2, mt=i / float(nh - 1)) for i in range(nh)]
    M3 = [K.add(lip_pt(i, MW - 1.0, 0.0, 0.0, 4.0, 1.6), part='head', mouth=1, mring=3, mt=i / float(nh - 1)) for i in range(nh)]
    M4 = [K.add(lip_pt(i, MW + 5.0, 9.0, 11.0, 12.0, 0.0), part='head', mouth=1, mring=4, mt=i / float(nh - 1)) for i in range(nh)]
    M5 = [K.add(lip_pt(i, MW + 3.0, 8.0, 10.0, 30.0, 0.0), part='head', mouth=1, mring=5, mt=i / float(nh - 1)) for i in range(nh)]
    for r in (M1, M2, M3, M4, M5):
        K.v[r[0]][0] = 0.0; K.v[r[-1]][0] = 0.0
    K.bridge(half, M1, mat='skin', part='head', closed=False)
    K.bridge(M1, M2, mat='skin', part='head', closed=False)
    K.bridge(M2, M3, mat='skin', part='head', closed=False)
    K.bridge(M3, M4, mat='mouth_in', part='head', closed=False)
    K.bridge(M4, M5, mat='mouth_in', part='head', closed=False)
    # close the back of the mouth cavity
    for i in range(nh // 2):
        a, b = M5[i], M5[i + 1]
        c, d = M5[nh - 2 - i], M5[nh - 1 - i]
        K.quad(a, b, c, d, mat='mouth_in', part='head')
    info['mouth_loops'] = [half, M1, M2, M3, M4, M5]
    return info
