"""Stage-1 blockout of the Patria 6x6: main hull planes, wheels, empty turret seat.

    python3 blockout.py out.glb

Builds a handful of convex solids from params.P.  It is a proportion study,
not the final mesh.
"""
import sys
import numpy as np
import trimesh

from params import P


def keypoints(p):
    """Named reference points used for the photo fit (dict name -> xyz)."""
    zN, zS = p['L'] / 2, -p['L'] / 2
    hw = p['W'] / 2
    k = {}
    for s, n in ((1, 'L'), (-1, 'R')):
        k['RS' + n] = (s * p['hw_roof'], p['roof_y'], zS)
        k['BS' + n] = (s * hw, p['y_belt'], zS)
        k['RT' + n] = (s * p['hw_roof'], p['roof_y'], p['z_t'])
        k['BT' + n] = (s * hw, p['y_belt'], p['z_t'])
        k['RB' + n] = (s * p['x_rb'], p['roof_y'], p['z_wt'] - p['d_rb'])
        k['WT' + n] = (s * p['x_wt'], p['y_wt'], p['z_wt'])
        k['WB' + n] = (s * p['x_wb'], p['y_wb'], p['z_wb'])
        k['K' + n] = (s * p['x_k'], p['y_k'], zN)
        k['G' + n] = (s * p['x_g'], p['y_g'], zN - p['dz_g'])
        k['S1' + n] = (s * p['x_s1'], p['y_s'], zN - p['dz_s1'])
        k['S0' + n] = (s * (hw - 0.03), p['y_s'], p['z_ax'][0] + p['dz_s0'])
        # photo landmarks only: stern flotation boxes seen on some vehicles, not modelled
        zb = zS - p['box_d']
        k['BXTO' + n] = (s * p['hw_roof'], p['box_y1'], zb)
        k['BXTI' + n] = (s * p['box_xi'], p['box_y1'], zb)
        k['BXBI' + n] = (s * p['box_xi'], p['box_y0'], zb)
        k['BXBO' + n] = (s * (hw - p['box_ch']), p['box_y0'], zb)
        k['BXCO' + n] = (s * hw, p['box_y0'] + p['box_ch'], zb)
        k['DT' + n] = (s * p['door_hw'], p['door_y1'], zS)
        k['DB' + n] = (s * p['door_hw'], p['door_y0'], zS)
        # photo landmark only (propeller hub); propellers are not modelled
        k['PR' + n] = (s * p['prop_x'], p['prop_y'], zS + p['prop_dz'])
        xo = p['track'] / 2 + p['tyre_w'] / 2
        for i, z in enumerate(p['z_ax']):
            k['hub%s%d' % (n, i + 1)] = (s * p['hub_x'], p['axle_y'], z)
            k['tb%s%d' % (n, i + 1)] = (s * xo, 0.0, z)
            k['tc%s%d' % (n, i + 1)] = (s * p['track'] / 2, 0.0, z)
            k['tt%s%d' % (n, i + 1)] = (s * xo, p['axle_y'] + p['tyre_d'] / 2, z)
    return {n: np.array(v, float) for n, v in k.items()}


def _hull(pts):
    return trimesh.convex.convex_hull(np.array(pts, float))


def pieces(p):
    """List of (name, group, mesh).  Every mesh is convex or a cylinder."""
    k = keypoints(p)
    zN, zS = p['L'] / 2, -p['L'] / 2
    hw = p['W'] / 2
    out = []
    both = lambda *names: [k[n + s] for n in names for s in 'LR']

    out.append(('troop', 'hull', _hull(both('RS', 'BS', 'RT', 'BT'))))
    xl, yl = p['x_low'], p['y_low']
    zg = zN - p['dz_g']
    low = [(s * xl, y, z) for s in (1, -1) for y in (yl, p['y_belt']) for z in (zS, zg)]
    low += [(0, p['clearance'], zS), (0, p['clearance'], zg)]
    out.append(('lower', 'hull', _hull(low)))
    inner = [(s * xl, p['y_belt'], z) for s in (1, -1) for z in (p['z_t'], p['z_wb'])]
    out.append(('cab', 'hull', _hull(both('RT', 'BT', 'RB', 'WT', 'WB') + inner)))
    out.append(('nose', 'hull', _hull(both('BT', 'WB', 'K', 'S0', 'S1', 'G'))))

    z = p['z_ax']
    for s, n in ((1, 'L'), (-1, 'R')):
        for j in range(2):
            zc = (z[j] + z[j + 1]) / 2
            pts = []
            for y, ln, xo in ((p['y_belt'], p['sb_top'], hw - 0.03),
                              (p['sb_y'], p['sb_bot'], hw - p['sb_inset'])):
                for dz in (-ln / 2, ln / 2):
                    pts += [(s * xo, y, zc + dz), (s * xl, y, zc + dz)]
            out.append(('sidebox_%s%d' % (n, j + 1), 'hull', _hull(pts)))
        for i, za in enumerate(z):
            w = trimesh.creation.cylinder(radius=p['tyre_d'] / 2, height=p['tyre_w'], sections=40)
            w.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (0, 1, 0)))
            w.apply_translation((s * p['track'] / 2, p['axle_y'], za))
            out.append(('wheel_%s%d' % (n, i + 1), 'wheel', w))
            h = trimesh.creation.cylinder(radius=0.29, height=0.06, sections=24)
            h.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (0, 1, 0)))
            h.apply_translation((s * (p['hub_x'] - 0.03), p['axle_y'], za))
            out.append(('hub_%s%d' % (n, i + 1), 'wheel', h))
    door = trimesh.creation.box((2 * p['door_hw'], p['door_y1'] - p['door_y0'], 0.04))
    door.apply_translation((0, (p['door_y1'] + p['door_y0']) / 2, zS - 0.02))
    out.append(('door_rear', 'detail', door))

    # Reserved weapon-station seat: an empty ring on the roof.  Turret and
    # armament are deliberately not modelled yet.
    ring = trimesh.creation.cylinder(radius=p['tur_r'], height=p['tur_ring_h'], sections=32)
    ring.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (1, 0, 0)))
    ring.apply_translation((p['tur_x'], p['roof_y'] + p['tur_ring_h'] / 2, p['tur_z']))
    out.append(('turret_seat', 'turret', ring))
    return out


COL = dict(hull=(118, 128, 104, 255), wheel=(60, 60, 60, 255),
           turret=(140, 132, 100, 255), detail=(90, 98, 80, 255))


def scene(p=P):
    sc = trimesh.Scene()
    for name, grp, m in pieces(p):
        m.visual.face_colors = COL[grp]
        sc.add_geometry(m, node_name=name, geom_name=name)
    return sc


if __name__ == '__main__':
    scene().export(sys.argv[1])
    print('written', sys.argv[1])
