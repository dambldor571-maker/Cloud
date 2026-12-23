"""Hands and feet: palm/foot tubes with finger and toe sockets (all quads)."""
import math
import numpy as np
from meshkit import catmull, smoothstep


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def rot(v, axis, ang):
    axis = unit(axis)
    v = np.asarray(v, float)
    return v * math.cos(ang) + np.cross(axis, v) * math.sin(ang) + axis * np.dot(axis, v) * (1 - math.cos(ang))


def tube(K, root, stations, part, cap=True, mat='skin', tip_push=0.6, tags=None):
    """Extrude a tube from an existing vertex loop. stations: (centre, up, side, r_up, r_side).
    The angular layout (start phase and direction) is inherited from the root loop."""
    n = len(root)
    P = np.array([K.v[i] for i in root]); c0 = P.mean(axis=0)
    up, side = stations[0][1], stations[0][2]
    ang = [math.atan2(np.dot(p - c0, side), np.dot(p - c0, up)) for p in P]
    d = sum(((ang[(i + 1) % n] - ang[i] + math.pi) % (2 * math.pi)) - math.pi for i in range(n))
    orient = 1.0 if d > 0 else -1.0
    res = [ang[i] - orient * 2 * math.pi * i / n for i in range(n)]
    ph = math.atan2(sum(math.sin(a) for a in res), sum(math.cos(a) for a in res))
    prev = root
    rings = [root]
    for si, (c, up, side, ru, rs) in enumerate(stations):
        pts = []
        for i in range(n):
            th = ph + orient * 2 * math.pi * i / n
            pts.append(c + ru * math.cos(th) * up + rs * math.sin(th) * side)
        tg = dict(part=part, k=si)
        if tags:
            tg.update(tags)
        r = K.ring(pts, **tg)
        K.bridge(prev, r, part=part, mat=mat)
        rings.append(r); prev = r
    if cap:
        c, up, side, ru, rs = stations[-1]
        axis = np.cross(up, side)
        pc = np.array([K.v[i] for i in stations and prev]).mean(axis=0)
        p2 = np.array([K.v[i] for i in rings[-2]]).mean(axis=0)
        ax = unit(pc - p2)
        tg = dict(part=part, k=len(stations))
        if tags:
            tg.update(tags)
        ci = K.add(pc + ax * max(ru, rs) * tip_push, **tg)
        if n == 8:
            # corners are the verts closest to the diagonals
            best = min(range(2), key=lambda o: sum(abs(abs(math.sin(2 * (ph + orient * 2 * math.pi * (i + o) / n))) - 1)
                                                   for i in range(0, n, 2)))
            r = prev[best:] + prev[:best]      # r[0] is a corner
            K.quad(r[0], r[1], ci, r[7], mat=mat, part=part)
            K.quad(r[1], r[2], r[3], ci, mat=mat, part=part)
            K.quad(ci, r[3], r[4], r[5], mat=mat, part=part)
            K.quad(r[7], ci, r[5], r[6], mat=mat, part=part)
        else:
            for i in range(0, n, 2):
                K.quad(prev[i], prev[(i + 1) % n], prev[(i + 2) % n], ci, mat=mat, part=part)
    return rings


def mark_nails(K, rings, stations, first, part):
    """assign 'nail' to the dorsal faces between rings[first:]"""
    idx = set()
    for r in rings[first:]:
        idx.update(r)
    for fi, f in enumerate(K.f):
        if K.fpart[fi] != part or not all(i in idx for i in f) or len(f) != 4:
            continue
        cen = np.mean([K.v[i] for i in f], axis=0)
        # nearest station
        st = min(stations[first - 1:], key=lambda s: np.linalg.norm(cen - s[0]))
        if np.dot(cen - st[0], st[1]) > 0.72 * st[3]:
            K.fmat[fi] = 'nail'


# ------------------------------------------------------------------ hand
FINGERS = [  # name, length, fan angle (deg, + = towards thumb), base radius
    ('index', 68.0, 3.5, 8.3), ('middle', 75.0, 0.5, 8.5), ('ring', 69.0, -3.0, 8.1), ('pinky', 54.0, -7.5, 7.2)]
PALM_LEN = 86.0


def build_hand(K, wrist, O, Lh, Uh, Fh, side_tag='hand'):
    """wrist: 20-vert ring (a=0 at +U, a=5 at +F). O = wrist joint. Returns info dict for rigging."""
    info = {'origin': O, 'L': Lh, 'U': Uh, 'F': Fh, 'fingers': {}}

    def Wp(l, u, f):
        return O + l * Lh + u * Uh + f * Fh

    fw = catmull([0, 14, 32, 52, 70, 86], [21.5, 22.5, 27.0, 32.0, 34.0, 34.0])
    uh = catmull([0, 14, 32, 52, 70, 86], [19.0, 16.5, 14.0, 12.0, 10.5, 8.8])

    def rect_uv(a):
        """unit rect layout for ring index a: returns (u, f) in [-1,1]"""
        if a == 5:
            return 0.0, 1.04
        if a == 15:
            return 0.0, -1.04
        if a <= 4 or a >= 16:           # back row, c = 4 - a (mod 20)
            c = (4 - a) % 20
            f = 1 - c / 4.0
            return 1.0 - 0.12 * f * f, f
        c = a - 6
        f = 1 - c / 4.0
        return -(1.0 - 0.10 * f * f), f

    def palm_ring(l, t, cap=False):
        pts = []
        for a in range(20):
            psi = 2 * math.pi * a / 20
            eu, ef = math.cos(psi), math.sin(psi)
            ru, rf = rect_uv(a)
            u = ((1 - t) * eu + t * ru) * uh(l)
            f = ((1 - t) * ef + t * rf) * fw(l)
            ll = l
            if cap:
                c = (4 - a) % 20 if (a <= 4 or a >= 16) else (a - 6 if 6 <= a <= 14 else (0 if a == 5 else 8))
                ll = l - 9.0 * ((c - 3.2) / 4.5) ** 2
            # thenar / hypothenar pads on the palm side
            if u < 0 and not cap:
                pad = math.exp(-((l - 30) / 20.0) ** 2)
                u -= 3.0 * pad * (0.5 + 0.5 * abs(rf))
            pts.append(Wp(ll, u, f))
        return pts

    # cuff step: skin ring slightly inside the sleeve
    pw = np.array([K.v[i] for i in wrist]); cw = pw.mean(axis=0)
    r0 = K.ring([Wp(3.0, 0, 0) + (p - cw) * 0.90 for p in pw], part=side_tag, k=0)
    K.bridge(wrist, r0, part=side_tag, mat='suit')
    prev = r0
    palm = [r0]
    for k, l in enumerate((14.0, 32.0, 52.0, 70.0)):
        t = smoothstep(0, 70, l) * 0.92
        r = K.ring(palm_ring(l, t), part=side_tag, k=k + 1)
        palm.append(r)
    capr = K.ring(palm_ring(PALM_LEN, 1.0, cap=True), part=side_tag, k=5)
    palm.append(capr)
    # bridge palm rings, leaving the thumb socket open: rings palm[1]..palm[3], columns a=5..7
    for k in range(len(palm) - 1):
        a_, b_ = palm[k], palm[k + 1]
        for a in range(20):
            if k in (1, 2) and a in (5, 6):
                continue
            K.quad(a_[a], a_[(a + 1) % 20], b_[(a + 1) % 20], b_[a], mat='skin', part=side_tag)
    # ---- fingers
    back = lambda c: capr[(4 - c) % 20]
    pal = lambda c: capr[6 + c]
    mid = {0: capr[5], 8: capr[15]}
    for c in (2, 4, 6):
        pb, pp = np.array(K.v[back(c)]), np.array(K.v[pal(c)])
        mid[c] = K.add((pb + pp) / 2 - Lh * 5.0, part=side_tag, k=5)
    for fi, (name, length, fan, rad) in enumerate(FINGERS):
        c0 = 2 * fi
        root = [back(c0 + 1), back(c0), mid[c0], pal(c0), pal(c0 + 1), pal(c0 + 2), mid[c0 + 2], back(c0 + 2)]
        P = np.array([K.v[i] for i in root]); c = P.mean(axis=0)
        ax = rot(Lh, Uh, math.radians(fan))
        side = unit(np.cross(Uh, ax))          # ~ +F
        up = Uh.copy()
        stations = []
        fr = [0.20, 0.38, 0.45, 0.52, 0.63, 0.70, 0.75, 0.80, 0.90, 0.97]
        joints = {2: 1, 6: 2}
        pos = c.copy(); last = 0.0
        curl = math.radians(7.0)
        joint_pos = [c.copy()]
        for i, f in enumerate(fr):
            pos = pos + ax * (f - last) * length; last = f
            taper = 1.0 - 0.22 * f
            if i == len(fr) - 1:
                taper *= 0.8
            stations.append((pos.copy(), up.copy(), side.copy(), rad * taper * 0.96, rad * taper))
            if i in joints:
                joint_pos.append(pos.copy())
                ax = rot(ax, side, -curl); up = rot(up, side, -curl)
        rings = tube(K, root, stations, part=f'{side_tag}.{name}', tags=dict(finger=name))
        tip = np.array(K.v[len(K.v) - 1])
        mark_nails(K, rings, stations, 8, f'{side_tag}.{name}')
        info['fingers'][name] = joint_pos + [tip]
    # ---- thumb: socket = palm rings 1..3, columns 5..7
    root = [palm[1][5], palm[1][6], palm[1][7], palm[2][7], palm[3][7], palm[3][6], palm[3][5], palm[2][5]]
    P = np.array([K.v[i] for i in root]); c = P.mean(axis=0)
    ax = unit(0.60 * Lh + 0.62 * Fh - 0.42 * Uh)
    side = unit(np.cross(Uh, ax)); side = unit(side - np.dot(side, ax) * ax)
    up = unit(np.cross(ax, side))
    length = 74.0
    fr = [0.16, 0.30, 0.42, 0.50, 0.58, 0.70, 0.78, 0.84, 0.92, 0.98]
    joints = {3: 1, 7: 2}
    stations = []; pos = c.copy(); last = 0.0
    joint_pos = [c - ax * 14.0]
    for i, f in enumerate(fr):
        pos = pos + ax * (f - last) * length; last = f
        rad = 12.5 - 4.6 * f
        if i == len(fr) - 1:
            rad *= 0.8
        stations.append((pos.copy(), up.copy(), side.copy(), rad * 0.92, rad))
        if i in joints:
            joint_pos.append(pos.copy())
            ax = rot(ax, side, math.radians(-6)); up = rot(up, side, math.radians(-6))
    rings = tube(K, root, stations, part=f'{side_tag}.thumb', tags=dict(finger='thumb'))
    tip = np.array(K.v[len(K.v) - 1])
    mark_nails(K, rings, stations, 8, f'{side_tag}.thumb')
    info['fingers']['thumb'] = joint_pos + [tip]
    # relax the palm/finger junction a little
    idx = set(capr) | set(mid.values())
    K.relax(list(idx), iters=1, factor=0.3)
    return info


# ------------------------------------------------------------------ foot
FOOT_RINGS = [  # A (instep) D,Y ; B (heel/sole) D,Y ; half width ; x-centre offset
    ((228.5, 1596), (161, 1598), 26.0, 0.0),
    ((231, 1608), (157, 1632), 25.5, 0.0),
    ((236, 1617), (149, 1664), 25.0, 0.3),
    ((243, 1626), (147, 1694), 25.0, 0.6),
    ((252, 1634), (160, 1711), 26.5, 1.0),
    ((264, 1641), (192, 1713), 30.0, 2.0),
    ((280, 1650), (230, 1713), 35.5, 3.5),
    ((299, 1661), (266, 1713), 40.5, 5.0),
    ((316, 1672), (296, 1713), 43.0, 6.0),
]
TOES = [  # name, width fraction, length, forward offset of the root
    ('big', 0.275, 38.0, 4.0), ('t2', 0.195, 35.0, 3.0), ('t3', 0.185, 30.0, -1.0),
    ('t4', 0.175, 25.0, -6.0), ('t5', 0.170, 20.0, -12.0)]
GROUND = 1712.0


def build_foot(K, ankle, cx0, side_tag='foot'):
    """ankle: 24-vert leg ring (phi = -45 + 15 q; q=3 front, q=9 outer, q=15 back, q=21 inner)."""
    info = {}
    prev = ankle
    rings = []
    n = 24
    for k, (A, B, hw, dx) in enumerate(FOOT_RINGS):
        A = np.array(A, float); B = np.array(B, float)
        c = (A + B) / 2; half = np.linalg.norm(A - B) / 2; dirv = (A - B) / (2 * half)
        pts = []
        cap = (k == len(FOOT_RINGS) - 1)
        for q in range(n):
            phi = math.radians(-45 + 15 * q)
            e = 2.0 / (2.0 + 0.9 * smoothstep(2, 6, k))
            cs = math.copysign(abs(math.cos(phi)) ** e, math.cos(phi))
            sn = math.copysign(abs(math.sin(phi)) ** e, math.sin(phi))
            if cap:
                cs, sn, lof = toe_layout(q)
            else:
                lof = 0.0
            d, y = c + dirv * half * cs
            x = cx0 + dx + hw * sn
            if cap:
                d += lof
            # inner arch lifts, outer edge stays down
            y = min(y, GROUND)
            pts.append([x, d, y])
        mat = 'suit' if k == 0 else 'skin'
        if k == 0:
            # cuff step
            pa = np.array([K.v[i] for i in ankle]); ca = pa.mean(axis=0)
            pts = [list(ca + (p - ca) * 0.93 + np.array([0, 0, 4.0])) for p in pa]
        r = K.ring(pts, part=side_tag, k=k)
        K.bridge(r, prev, part=side_tag, mat=mat)
        rings.append(r); prev = r
    capr = prev
    # toes: columns c=0..10 from inner to outer
    top = lambda c: capr[(22 + c) % 24]
    bot = lambda c: capr[20 - c]
    mid = {0: capr[21], 10: capr[9]}
    for c in (2, 4, 6, 8):
        pb, pp = np.array(K.v[top(c)]), np.array(K.v[bot(c)])
        mid[c] = K.add((pb + pp) / 2 - np.array([0, 3.0, 0]), part=side_tag, k=len(FOOT_RINGS))
    info['toes'] = {}
    fwd = np.array([0.0, 1.0, 0.0]); upv = np.array([0.0, 0.0, -1.0]); sidev = np.array([1.0, 0.0, 0.0])
    for ti, (name, wfrac, length, off) in enumerate(TOES):
        c0 = 2 * ti
        root = [top(c0 + 1), top(c0), mid[c0], bot(c0), bot(c0 + 1), bot(c0 + 2), mid[c0 + 2], top(c0 + 2)]
        P = np.array([K.v[i] for i in root]); c = P.mean(axis=0)
        wd = (P[:, 0].max() - P[:, 0].min()) / 2
        ht = (P[:, 2].max() - P[:, 2].min()) / 2
        ax = unit(np.array([0.05 * (ti - 1.0), 1.0, 0.16]))
        stations = []
        fr = [0.25, 0.50, 0.72, 0.90]
        pos = c.copy(); last = 0.0
        for i, f in enumerate(fr):
            pos = pos + ax * (f - last) * length; last = f
            sc = [1.0, 0.98, 1.0, 0.78][i]
            h = ht * [0.95, 0.86, 0.84, 0.66][i]
            p = pos.copy()
            p[2] = GROUND - h - 0.5      # rest on the floor
            stations.append((p, upv, sidev, h, wd * sc))
        rings_t = tube(K, root, stations, part=f'{side_tag}.{name}', tip_push=0.55, tags=dict(toe=name))
        mark_nails(K, rings_t, stations, 3, f'{side_tag}.{name}')
        info['toes'][name] = [c, np.array(K.v[len(K.v) - 1])]
    K.relax(list(set(capr) | set(mid.values())), iters=1, factor=0.25)
    info['rings'] = rings
    return info


_TOE_BOUNDS = None


def toe_layout(q):
    """cap ring layout: returns (cos-like, sin-like, forward offset) for leg ring index q"""
    global _TOE_BOUNDS
    if _TOE_BOUNDS is None:
        b = [0.0]
        for (_, w, _, _) in TOES:
            b += [b[-1] + w / 2, b[-1] + w]
        _TOE_BOUNDS = b          # 11 boundaries, inner -> outer, 0..1
    b = _TOE_BOUNDS
    to = [t[3] for t in TOES]
    offs = []
    for c in range(11):
        if c == 0:
            offs.append(to[0])
        elif c == 10:
            offs.append(to[4])
        elif c % 2:
            offs.append(to[c // 2])
        else:
            offs.append(0.5 * (to[c // 2 - 1] + to[c // 2]) - 2.0)
    if q == 21:
        return 0.0, -1.03, offs[0] - 2
    if q == 9:
        return 0.0, 1.03, offs[10] - 2
    if q in (22, 23) or q <= 8:
        c = (q - 22) % 24
        x = -1 + 2 * b[c]
        return 0.92 - 0.25 * b[c], x, offs[c]
    c = 20 - q
    x = -1 + 2 * b[c]
    return -1.0, x, offs[c]
