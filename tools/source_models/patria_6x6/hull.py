"""Stage 2: detailed hull of the Patria 6x6.

Outer form = union of chamfered convex plates-solids (troop box, cab, nose,
lower tub, between-axle boxes).  A cavity is subtracted to get a shell, then
door / hatch / window openings are cut and the panels that fill them are made
from the very same outer form, so they follow the hull facets exactly.
"""
import numpy as np
import trimesh

import geom as g
from params import P

X, Y, Z = np.eye(3)


class Form:
    """All planes and named points of the outer hull form (left side = +X)."""

    def __init__(self, p=P):
        self.p = p
        zN, zS = p['L'] / 2, -p['L'] / 2
        hw, hr, ry, yb = p['W'] / 2, p['hw_roof'], p['roof_y'], p['y_belt']
        self.zN, self.zS = zN, zS
        A = np.array(p['a_base'], float)
        WT = np.array(p['w_top'], float)
        B0 = np.array([hw, yb, p['z_t']])
        R0 = np.array([hr, ry, p['z_r0']])
        mid = np.array([0, 1.9, 2.4])
        self.roof = (Y, ry)
        self.side = g.plane3((hr, ry, 0), (hw, yb, 0), (hw, yb, 1), (0, 2, 0))
        self.door = g.plane3(B0, A, WT, mid)
        R1 = g.solve3(self.door, self.roof, (Z, p['z_r1']))
        self.shoulder = g.plane3(B0, R0, R1, mid)
        self.brow = g.plane3((0, WT[1], WT[2]), (1, WT[1], WT[2]), (0, ry, p['z_brow']), mid)
        self.wind = g.plane3((0, A[1], A[2]), (1, A[1], A[2]), (0, WT[1], WT[2]), mid)
        self.shelf = g.plane3((0, A[1], A[2]), (1, A[1], A[2]), (0, p['y_shelf'], p['z_shelf']), (0, 1.2, 3.2))
        self.nose_top = g.plane3((0, p['y_shelf'], p['z_shelf']), (1, p['y_shelf'], p['z_shelf']), (0, p['y_pt'], zN), (0, 1.2, 3.2))
        Q = g.solve3(self.door, (Y, p['y_skirt']), (Z, A[2]))
        Q2 = g.solve3(self.door, (Y, p['y_skirt']), (Z, p['z_q2']))
        K = np.array([p['x_k'], p['y_k'], zN])
        self.cheek = g.plane3(A, K, Q, (0, 1.3, 3.3))
        zg = zN - p['g_dz']
        G = np.array([p['g_x'], p['g_y'], zg])
        self.glacis = g.plane3((0, p['y_pb'], zN), (1, p['y_pb'], zN), (0, p['g_y'], zg), (0, 1.3, 3.2))
        Klow = g.solve3(self.cheek, (Z, zN), (Y, p['y_pb']))
        self.under_f = g.plane3(Klow, Q, G, (0, 1.4, 3.2))
        self.under_s = g.plane3(Q, Q2, G, (0, 1.4, 3.0))
        self.arch = g.plane3((0, yb, p['z_t']), (1, yb, p['z_t']), (0, p['y_skirt'], p['z_q2']), (0, 1.6, 2.8))
        self.pts = dict(A=A, WT=WT, B0=B0, R0=R0, R1=R1, Q=Q, Q2=Q2, K=K, G=G, Klow=Klow)
        self.tub_side = (X, p['tub_x'])
        self.tub_v = g.plane3((0, p['clearance'], 0), (p['tub_x'], p['tub_y'], 0), (p['tub_x'], p['tub_y'], 1), (0, 1, 0))
        self.tub_rear = g.plane3((0, p['door_y0'], zS), (1, p['door_y0'], zS), (0, p['tub_y'], zS + p['tub_rear_dz']), (0, 1, 0))
        self.tub_ramp = g.plane3((0, p['tub_y'], p['z_q2']), (1, p['tub_y'], p['z_q2']), (0, p['g_y'], zg), (0, 1.2, 2.0))

    # --- convex pieces as half-space lists ---------------------------------
    def piece_planes(self):
        p, M = self.p, g.mirror
        zN, zS = self.zN, self.zS
        d = {}
        d['troop'] = ([self.roof, self.side, M(self.side), (-Y, -p['y_belt']), (-Z, -zS), (Z, p['z_t'] + 0.25),
                       self.shoulder, M(self.shoulder)], (0, 2.0, 0))
        d['cab'] = ([self.roof, self.brow, self.wind, self.door, M(self.door), self.side, M(self.side),
                     (-Y, -p['y_skirt']), (-Z, -1.5), self.arch, (Z, p['a_base'][2])], (0, 2.0, 2.4))
        d['nose'] = ([self.shelf, self.nose_top, self.cheek, M(self.cheek), (Z, zN), self.glacis,
                      self.under_f, M(self.under_f), self.under_s, M(self.under_s),
                      (-Y, -p['g_y']), (-Z, -p['z_q2'])], (0, 1.3, 3.2))
        d['tub'] = ([self.tub_side, M(self.tub_side), self.tub_v, M(self.tub_v), (Y, 1.75), (-Z, -zS),
                     self.tub_rear, self.tub_ramp, (Z, zN - p['g_dz'] - 0.05)], (0, 1.0, 0))
        return d

    def solid(self, t=0.0, chamfer=0.0):
        """Union of the hull pieces, every plane moved inward by t."""
        parts = []
        for name, (pl, ip) in self.piece_planes().items():
            parts.append(g.convex(g.offset(pl, t), ip, chamfer=chamfer))
        return g.union(parts)

    def side_boxes(self, chamfer=0.0):
        p = self.p
        z = p['z_ax']
        out = []
        for s in (1, -1):
            for j in range(2):
                zc = (z[j] + z[j + 1]) / 2
                pts = []
                for y, ln, xo in ((p['y_belt'] + 0.03, p['sb_len_top'], p['sb_xo_top']),
                                  (p['sb_ybot'], p['sb_len_bot'], p['sb_xo_bot'])):
                    for dz in (-ln / 2, ln / 2):
                        pts += [(s * xo, y, zc + dz), (s * p['sb_xi'], y, zc + dz)]
                h = trimesh.convex.convex_hull(np.array(pts))
                from scipy.spatial import ConvexHull
                ch = ConvexHull(h.vertices)
                eq = np.unique(np.round(ch.equations, 6), axis=0)
                pl = [(e[:3], -e[3]) for e in eq]
                out.append(g.convex(pl, h.centroid, chamfer=chamfer))
        return out


def frame_on(plane, point_zy, s=1):
    """4x4 frame on a side plane at given (z, y): local X = forward in plane, Y = up in plane, Z = outward."""
    n = plane[0] * np.array([s, 1, 1])
    o = g.solve3((n, plane[1]), (Z, point_zy[0]), (Y, point_zy[1]))
    u = np.cross(Y, n)
    u /= np.linalg.norm(u)
    if u[2] < 0:
        u = -u
    v = np.cross(n, u)
    if v[1] < 0:
        v = -v
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = u, v, np.cross(u, v), o
    if T[:3, 2] @ n < 0:          # keep local Z pointing outward (may flip handedness on the mirrored side)
        T[:3, 2] = -T[:3, 2]
    return T


def placed(mesh, T):
    m = mesh.copy()
    m.apply_transform(T)          # trimesh re-winds faces itself when T mirrors
    return m


def hinge(T, hull_side=1):
    """Returns (hull part, door part) of a barrel hinge; local X points from door towards hull."""
    barrel = g.cyl(0.017, 0.085, 'y', 12, (0.0, 0, 0.020))
    leaf_h = g.box((0.0, -0.040, -0.004), (0.085 * hull_side, 0.040, 0.014))
    leaf_d = g.box((-0.10 * hull_side, -0.032, -0.004), (0.0, 0.032, 0.012))
    return [placed(barrel, T), placed(leaf_h, T)], [placed(leaf_d, T)]


def handle(T, length=0.17):
    bar = g.cyl(0.011, length, 'x', 10, (0, 0, 0.038))
    posts = [g.cyl(0.010, 0.04, 'z', 8, (dx, 0, 0.018)) for dx in (-length / 2 + 0.012, length / 2 - 0.012)]
    base = g.box((-length / 2 - 0.01, -0.022, -0.003), (length / 2 + 0.01, 0.022, 0.006))
    return [placed(m, T) for m in [bar, base] + posts]


def build(p=P):
    """Return dict name -> dict(mesh=trimesh, mat=str, pivot=(origin, axis) or None, parent=str|None)."""
    F = Form(p)
    ch = p['chamfer']
    t = p['plate']
    gap = p['gap']
    zN, zS = F.zN, F.zS
    outer = F.solid(0.0, chamfer=ch)
    outer_plain = F.solid(0.0)
    cavity = F.solid(t)
    inner_door = F.solid(0.05)
    g_out = F.solid(0.012)
    g_in = F.solid(0.027)
    parts = {}

    def add(name, man, mat, pivot=None, parent=None):
        m = man if isinstance(man, trimesh.Trimesh) else g.to_t(man)
        parts[name] = dict(mesh=m, mat=mat, pivot=pivot, parent=parent)

    shell = outer - cavity
    cuts = []
    # ---------------- side doors with windows ------------------------------
    door_o = g.rounded(p['door'], list(p['door_r']))
    door_i = g.rounded(g.shrink(p['door'], gap), [max(r - gap, 0.01) for r in p['door_r']])
    win_o = g.rounded(p['door_win'], 0.05)
    win_i = g.rounded(g.shrink(p['door_win'], 0.004), 0.046)
    hinge_z = max(q[0] for q in p['door'])
    hinge_parts = []
    for s, n in ((1, 'L'), (-1, 'R')):
        lo, hi = (0.80, 1.80) if s > 0 else (-1.80, -0.80)
        cut = g.prism(door_o, 'x', lo, hi)
        cuts.append(cut)
        panel = (outer_plain ^ g.prism(door_i, 'x', lo, hi)) - inner_door
        wcut = g.prism(win_o, 'x', lo, hi)
        glass = (g_out ^ g.prism(win_i, 'x', lo, hi)) - g_in
        # hinge axis: the door's front edge, lying in the door plane
        dn = F.door[0] * np.array([s, 1, 1])
        dd = F.door[1]
        pa = g.solve3((dn, dd), (Z, hinge_z), (Y, 1.45))
        pb = g.solve3((dn, dd), (Z, hinge_z), (Y, 1.85))
        axis = (pb - pa) / np.linalg.norm(pb - pa)
        proud = F.solid(-0.007)
        rim_o = g.prism(door_i, 'x', lo, hi) - g.prism(g.rounded(g.shrink(p['door'], gap + 0.032), [max(r - gap - 0.032, 0.01) for r in p['door_r']]), 'x', lo, hi)
        wfr = g.prism(g.rounded(g.shrink(p['door_win'], -0.038), 0.085), 'x', lo, hi) - wcut
        door_m = (panel - wcut) + ((proud ^ rim_o) - inner_door) + ((F.solid(-0.012) ^ wfr) - inner_door)
        hull_bits, door_bits = [], []
        for hy in (1.47, 1.79):
            T = frame_on(F.door, (hinge_z + gap / 2, hy), s)
            hb, db = hinge(T, 1)
            hull_bits += hb
            door_bits += db
        Th = frame_on(F.door, (2.30, 1.60), s)
        Th[:3, :3] = Th[:3, :3] @ trimesh.transformations.rotation_matrix(np.radians(-25), (0, 0, 1))[:3, :3]
        door_bits += handle(Th)
        for b in door_bits:
            door_m = door_m + g.to_m(b)
        hinge_parts.extend(hull_bits)
        add('Door_' + n, door_m, 'Hull', pivot=(pa, axis))
        add('Door_%s_Glass' % n, glass, 'Glass', pivot=(pa, axis), parent='Door_' + n)
    # ---------------- rear door ---------------------------------------------
    rd = [(-p['door_hw'], p['door_y0']), (p['door_hw'], p['door_y0']), (p['door_hw'], p['door_y1']), (-p['door_hw'], p['door_y1'])]
    cuts.append(g.prism(g.rounded(rd, p['rear_door_r']), 'z', zS - 0.2, zS + 0.3))
    rpanel = (outer_plain ^ g.prism(g.rounded(g.shrink(rd, gap), p['rear_door_r'] - gap), 'z', zS - 0.2, zS + 0.3)) - inner_door
    Tr = np.eye(4)
    Tr[:3, 0], Tr[:3, 1], Tr[:3, 2] = X, Y, -Z      # local Z = outward (rearward); mirrored frame
    rd_rim = g.prism(g.rounded(g.shrink(rd, gap), p['rear_door_r'] - gap), 'z', zS - 0.007, zS + 0.01) - \
        g.prism(g.rounded(g.shrink(rd, gap + 0.035), p['rear_door_r'] - gap - 0.035), 'z', zS - 0.1, zS + 0.1)
    rdoor = rpanel + rd_rim
    for hy in (1.25, 2.05):
        T = Tr.copy()
        T[:3, 3] = (p['door_hw'] - gap / 2, hy, zS)
        hb, db = hinge(T, 1)
        hinge_parts.extend(hb)
        for b in db:
            rdoor = rdoor + g.to_m(b)
    T = Tr.copy()
    T[:3, 3] = (-p['door_hw'] + 0.16, 1.52, zS)
    T[:3, :3] = T[:3, :3] @ trimesh.transformations.rotation_matrix(np.radians(90), (0, 0, 1))[:3, :3]
    for b in handle(T, 0.22):
        rdoor = rdoor + g.to_m(b)
    T = Tr.copy()                        # closed vision-port cover, upper corner opposite the hinges
    T[:3, 3] = (-p['door_hw'] + 0.15, p['door_y1'] - 0.27, zS)
    for b in (g.box((-0.075, -0.05, -0.003), (0.075, 0.05, 0.014)), g.cyl(0.032, 0.012, 'z', 14, (0.02, 0, 0.018))):
        rdoor = rdoor + g.to_m(placed(b, T))
    T = Tr.copy()                        # lower latch
    T[:3, 3] = (-0.12, p['door_y0'] + 0.10, zS)
    rdoor = rdoor + g.to_m(placed(g.box((-0.02, -0.07, -0.003), (0.02, 0.07, 0.016)), T))
    add('Door_Rear', rdoor, 'Hull', pivot=(np.array([p['door_hw'], p['door_y0'], zS]), Y))
    # ---------------- troop hatches -----------------------------------------
    th = p['troop_hatch']
    for s, n in ((1, 'L'), (-1, 'R')):
        o = [(s * th['x0'], th['z0']), (s * th['x1'], th['z0']), (s * th['x1'], th['z1']), (s * th['x0'], th['z1'])]
        if s < 0:
            o = o[::-1]
        cuts.append(g.prism(g.rounded(o, 0.06), 'y', p['roof_y'] - 0.3, p['roof_y'] + 0.2))
        lid = (outer_plain ^ g.prism(g.rounded(g.shrink(o, gap), 0.05), 'y', p['roof_y'] - 0.3, p['roof_y'] + 0.2)) - inner_door
        # raised rim plate on top of the lid
        top = g.prism(g.rounded(g.shrink(o, 0.05), 0.03), 'y', p['roof_y'] - 0.001, p['roof_y'] + 0.018)
        lidm = lid + top
        zc = (th['z0'] + th['z1']) / 2
        for hz in (th['z0'] + 0.30, zc, th['z1'] - 0.30):
            hinge_parts.append(g.cyl(0.018, 0.12, 'z', 12, (s * (th['x1'] + 0.012), p['roof_y'] + 0.020, hz)))
            hinge_parts.append(g.box((s * th['x1'] + min(0, s * 0.07), p['roof_y'] - 0.002, hz - 0.05), (s * th['x1'] + max(0, s * 0.07), p['roof_y'] + 0.012, hz + 0.05)))
            lidm = lidm + g.to_m(g.box((s * th['x1'] - max(0, s * 0.10), p['roof_y'] + 0.016, hz - 0.04), (s * th['x1'] - min(0, s * 0.10), p['roof_y'] + 0.028, hz + 0.04)))
        hb = g.cyl(0.011, 0.20, 'z', 10, (s * (th['x0'] + 0.09), p['roof_y'] + 0.052, zc))
        lidm = lidm + g.to_m(hb)
        for dz in (-0.088, 0.088):
            lidm = lidm + g.to_m(g.cyl(0.010, 0.04, 'y', 8, (s * (th['x0'] + 0.09), p['roof_y'] + 0.034, zc + dz)))
        add('Hatch_Troop_' + n, lidm, 'Hull', pivot=(np.array([s * th['x1'], p['roof_y'], (th['z0'] + th['z1']) / 2]), Z))
    # ---------------- windscreen --------------------------------------------
    wg = p['wind_glass']

    def zw(y):  # z on the windscreen plane at height y
        n, d = F.wind
        return (d - n[1] * y) / n[2]
    # outline given in (x, y); extruded along z through the inclined plate
    wo = [(-wg['x_bot'], wg['y_bot']), (wg['x_bot'], wg['y_bot']), (wg['x_top'], wg['y_top']), (-wg['x_top'], wg['y_top'])]
    zlo, zhi = zw(wg['y_top']) - 0.25, zw(wg['y_bot']) + 0.25
    cuts.append(g.prism(g.rounded(wo, 0.04), 'z', zlo, zhi))
    add('Glass_Windscreen', (g_out ^ g.prism(g.rounded(g.shrink(wo, 0.004), 0.036), 'z', zlo, zhi)) - g_in, 'Glass', parent='Hull')
    wfr = g.prism(g.rounded(g.shrink(wo, -0.045), 0.08), 'z', zlo, zhi) - cuts[-1]
    wframe = (F.solid(-0.012) ^ wfr) - outer_plain
    for c in cuts:
        shell = shell - c
    # ---------------- between-axle boxes, roof fittings ---------------------
    extra = list(F.side_boxes(chamfer=ch))
    ry = p['roof_y']
    hc = p['crew_hatch']
    for s in (1, -1):
        o = [(s * hc['x0'], hc['z0']), (s * hc['x1'], hc['z0']), (s * hc['x1'], hc['z1']), (s * hc['x0'], hc['z1'])]
        if s < 0:
            o = o[::-1]
        extra.append(g.prism(g.rounded(o, 0.07), 'y', ry - 0.005, ry + 0.012))            # coaming
        extra.append(g.prism(g.rounded(g.shrink(o, 0.035), 0.05), 'y', ry, ry + 0.034))   # lid
    ed = p['engine_deck']
    o = [(ed['x0'], ed['z0']), (ed['x1'], ed['z0']), (ed['x1'], ed['z1']), (ed['x0'], ed['z1'])]
    frame = g.prism(g.rounded(o, 0.03), 'y', ry - 0.005, ry + ed['h']) - g.prism(g.shrink(o, 0.04), 'y', ry + 0.012, ry + ed['h'] + 0.05)
    extra.append(frame)
    nsl = 16
    zs = np.linspace(ed['z0'] + 0.06, ed['z1'] - 0.06, nsl)
    for zc in zs:      # louvre slats, tilted
        b = g.box((ed['x0'] + 0.04, -0.004, -0.022), (ed['x1'] - 0.04, 0.004, 0.022))
        b.apply_transform(trimesh.transformations.rotation_matrix(np.radians(-40), (1, 0, 0)))
        b.apply_translation((0, ry + ed['h'] - 0.022, zc))
        extra.append(b)
    extra.append(g.box((ed['x0'] + 0.5 * (ed['x1'] - ed['x0']) - 0.012, ry + 0.012, ed['z0'] + 0.04),
                       (ed['x0'] + 0.5 * (ed['x1'] - ed['x0']) + 0.012, ry + ed['h'], ed['z1'] - 0.04)))  # centre bar
    st = p['seat']
    ring = g.to_m(g.cyl(st['r'], 0.03, 'y', 48, (st['x'], ry + 0.013, st['z']))) - g.to_m(g.cyl(st['r'] - 0.07, 0.1, 'y', 48, (st['x'], ry + 0.03, st['z'])))
    extra.append(ring)
    extra.append(g.cyl(st['r'] - 0.068, 0.012, 'y', 48, (st['x'], ry + 0.005, st['z'])))     # blanking plate
    for k in range(24):
        a = 2 * np.pi * k / 24
        extra.append(g.cyl(0.011, 0.012, 'y', 8, (st['x'] + (st['r'] - 0.035) * np.cos(a), ry + 0.033, st['z'] + (st['r'] - 0.035) * np.sin(a))))
    extra.append(wframe)
    extra.extend(hinge_parts)
    for s in (1, -1):       # crew hatch hinges (outboard) and handles
        for hz in (hc['z0'] + 0.12, hc['z1'] - 0.12):
            extra.append(g.cyl(0.016, 0.09, 'z', 12, (s * (hc['x1'] + 0.004), ry + 0.030, hz)))
            extra.append(g.box((s * hc['x1'] - 0.06, ry + 0.02, hz - 0.035), (s * hc['x1'] + 0.06, ry + 0.040, hz + 0.035)))
        extra.append(g.cyl(0.010, 0.16, 'z', 10, (s * (hc['x0'] + 0.10), ry + 0.066, (hc['z0'] + hc['z1']) / 2)))
        for dz in (-0.07, 0.07):
            extra.append(g.cyl(0.009, 0.04, 'y', 8, (s * (hc['x0'] + 0.10), ry + 0.050, (hc['z0'] + hc['z1']) / 2 + dz)))
    # exhaust outlet at the rear outboard corner of the engine deck
    ex = g.to_m(g.cyl(0.075, 0.30, 'x', 20)) - g.to_m(g.cyl(0.066, 0.4, 'x', 20, (0.06, 0, 0)))
    exm = g.to_t(ex)
    exm.apply_transform(trimesh.transformations.rotation_matrix(np.radians(28), (0, 0, 1)))
    exm.apply_transform(trimesh.transformations.rotation_matrix(np.radians(25), (0, 1, 0)))
    exm.apply_translation((ed['x1'] + 0.02, ry + ed['h'] + 0.02, ed['z0'] + 0.13))
    extra.append(exm)
    extra.append(g.box((ed['x1'] - 0.22, ry, ed['z0'] - 0.02), (ed['x1'] + 0.02, ry + ed['h'] + 0.05, ed['z0'] + 0.28)))
    # add-on armour mounting bosses on the side plates (pattern approximated from photos)
    for s in (1, -1):
        for by in (1.64, 2.27):
            for bz in np.linspace(-3.35, 1.45, 8):
                T = frame_on(F.side, (bz, by), s)
                extra.append(placed(g.cyl(0.020, 0.016, 'z', 10, (0, 0, 0.004)), T))
    hullm = shell
    for e in extra:
        hullm = hullm + (e if not isinstance(e, trimesh.Trimesh) else g.to_m(e))
    add('Hull', hullm, 'Hull')
    liner = g.to_t(F.solid(t + 0.002))
    liner.invert()                      # faces look inward: a dark room seen through open doors and glass
    add('Hull_Interior', liner, 'Interior', parent='Hull')
    # ---------------- simplified cab seen through the glass ----------------
    room = F.solid(t + 0.02)
    cab = []
    for sx in (1, -1):                   # driver on the left, commander on the right
        x = sx * 0.47
        cab.append(g.box((x - 0.23, 1.22, 2.02), (x + 0.23, 1.33, 2.48)))            # seat pan
        back = g.box((-0.22, 0.0, -0.05), (0.22, 0.66, 0.05))
        back.apply_transform(trimesh.transformations.rotation_matrix(np.radians(-12), (1, 0, 0)))
        back.apply_translation((x, 1.30, 2.03))
        cab.append(back)
        cab.append(g.box((x - 0.12, 1.93, 1.84), (x + 0.12, 2.12, 1.93)))            # headrest
        cab.append(g.box((x - 0.14, 0.60, 2.12), (x + 0.14, 1.22, 2.40)))            # pedestal
    cab.append(g.box((-0.86, 1.50, 2.68), (0.86, 1.91, 3.02)))                         # dashboard
    cab.append(g.box((0.22, 1.91, 2.70), (0.72, 1.985, 2.86)))                         # instrument hood
    cab.append(g.box((-0.12, 1.10, 2.30), (0.12, 1.62, 3.00)))                         # centre console
    tilt = trimesh.transformations.rotation_matrix(np.radians(50), (1, 0, 0))          # wheel axis: up and back
    wheel = trimesh.creation.torus(0.185, 0.017, major_sections=28, minor_sections=8)
    hub = trimesh.creation.cylinder(0.05, 0.04, sections=14)
    col = trimesh.creation.cylinder(0.025, 0.34, sections=10)
    col.apply_translation((0, 0, 0.17))
    spokes = [trimesh.creation.box((0.34, 0.03, 0.014)), trimesh.creation.box((0.03, 0.18, 0.014))]
    spokes[1].apply_translation((0, -0.09, 0))
    for m in [wheel, hub, col] + spokes:
        m.apply_transform(tilt)
        m.apply_translation((0.47, 1.80, 2.52))
        cab.append(m)
    cabm = g.to_m(cab[0])
    for c in cab[1:]:
        cabm = cabm + g.to_m(c)
    add('Cab_Interior', cabm ^ room, 'Cabin', parent='Hull')
    # ---------------- trim vane (folded on the nose top) --------------------
    tv = 0.035
    M = g.mirror
    cheek_in = g.offset([F.cheek], 0.03)[0]
    def yon(pl, z):
        return (pl[1] - pl[0][2] * z) / pl[0][1]
    z_a = (p['a_base'][2] + 0.03 + p['z_shelf']) / 2
    z_b = (p['z_shelf'] + zN) / 2
    vane = g.convex([(F.shelf[0], F.shelf[1] + tv), (F.nose_top[0], F.nose_top[1] + tv),
                     (-F.shelf[0], -F.shelf[1] - 0.003), (Z, zN + 0.018), (-Z, -(p['a_base'][2] + 0.03)),
                     cheek_in, M(cheek_in), (-Y, -(p['y_pt'] - 0.035))], (0, yon(F.shelf, z_a) + tv / 2, z_a), chamfer=0.004)
    vane2 = g.convex([(F.shelf[0], F.shelf[1] + tv), (F.nose_top[0], F.nose_top[1] + tv),
                      (-F.nose_top[0], -F.nose_top[1] - 0.003), (Z, zN + 0.018), (-Z, -(p['z_shelf'] - 0.05)),
                      cheek_in, M(cheek_in), (-Y, -(p['y_pt'] - 0.035))], (0, yon(F.nose_top, z_b) + tv / 2, z_b), chamfer=0.004)
    vm = g.to_m(vane) + g.to_m(vane2)
    for xc in (-0.55, 0.0, 0.55):   # three slots through the shelf part
        vm = vm - g.to_m(g.box((xc - 0.16, p['y_shelf'] - 0.2, p['z_shelf'] - 0.12), (xc + 0.16, p['y_shelf'] + 0.3, p['z_shelf'] - 0.085)))
    add('TrimVane', vm, 'Hull', pivot=(np.array([0, p['y_pt'], zN]), X))
    return parts, F


if __name__ == '__main__':
    parts, F = build()
    for n, d in parts.items():
        m = d['mesh']
        print('%-18s %6d tris  watertight=%s  bounds %s' % (n, len(m.faces), m.is_watertight, np.round(m.bounds, 3).tolist()))
    for k, v in F.pts.items():
        print(k, np.round(v, 3))
