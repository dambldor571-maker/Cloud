"""Assemble the Patria 6x6 and export a GLB.

    python3 build.py out.glb

Stage 2 state: detailed hull, doors, hatches, glass.  Wheels are still the
stage-1 placeholder cylinders; no turret, armament, propellers or stern boxes.
"""
import sys
import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial

import blockout
import hull
from params import P

MATS = {
    'Hull': PBRMaterial(name='Hull', baseColorFactor=[0.29, 0.33, 0.25, 1.0], metallicFactor=0.0, roughnessFactor=0.75),
    'Interior': PBRMaterial(name='Interior', baseColorFactor=[0.035, 0.037, 0.033, 1.0], metallicFactor=0.0, roughnessFactor=0.95),
    'Glass': PBRMaterial(name='Glass', baseColorFactor=[0.07, 0.11, 0.10, 0.55], metallicFactor=0.0, roughnessFactor=0.08, alphaMode='BLEND'),
    'Cabin': PBRMaterial(name='Cabin', baseColorFactor=[0.085, 0.09, 0.085, 1.0], metallicFactor=0.0, roughnessFactor=0.85),
    'Wheel': PBRMaterial(name='Wheel', baseColorFactor=[0.035, 0.035, 0.035, 1.0], metallicFactor=0.0, roughnessFactor=0.9),
}


def frame(origin, yaxis):
    """Node matrix whose local Y is the pivot axis."""
    y = np.asarray(yaxis, float)
    y /= np.linalg.norm(y)
    ref = np.array([0, 0, 1.0]) if abs(y[2]) < 0.9 else np.array([1.0, 0, 0])
    x = np.cross(y, ref)
    x /= np.linalg.norm(x)
    z = np.cross(x, y)
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = x, y, z, origin
    return T


def opening_axis(mesh, origin, axis):
    """Orient a hinge axis so that a positive rotation about it swings the part outwards."""
    c = mesh.centroid - origin
    centre = np.array([0.0, 1.3, 0.0])
    def far(sign):
        R = trimesh.transformations.rotation_matrix(sign * np.radians(30), axis)[:3, :3]
        return np.linalg.norm(origin + R @ c - centre)
    return np.asarray(axis, float) * (1 if far(1) >= far(-1) else -1)


def shaded(mesh, mat, angle=32.0):
    m = trimesh.graph.smooth_shade(mesh, angle=np.radians(angle))
    m.visual = trimesh.visual.TextureVisuals(material=MATS[mat])
    return m


def scene(p=P):
    parts, F = hull.build(p)
    sc = trimesh.Scene()
    root = 'Patria_6x6'
    sc.graph.update(frame_to=root, frame_from=sc.graph.base_frame, matrix=np.eye(4))
    world = {root: np.eye(4)}
    order = sorted(parts, key=lambda n: parts[n]['parent'] is not None)
    stats = {}
    for name in order:
        d = parts[name]
        parent = d['parent'] or root
        if d['pivot'] is not None:
            own = parts[name if d['parent'] is None else d['parent']]['mesh'] if d['parent'] in parts and parts[d['parent']]['pivot'] is not None else d['mesh']
            Tw = frame(d['pivot'][0], opening_axis(own, *d['pivot']))
        else:
            Tw = world.get(parent, np.eye(4)).copy()
        world[name] = Tw
        m = d['mesh'].copy()
        m.apply_transform(np.linalg.inv(Tw))
        local = np.linalg.inv(world[parent]) @ Tw
        sc.add_geometry(shaded(m, d['mat']), node_name=name, geom_name=name, parent_node_name=parent, transform=local)
        stats[name] = len(m.faces)
    # placeholder wheels from the blockout (replaced in stage 3)
    acc = {}
    for nm, grp, m in blockout.pieces(p):
        if grp == 'wheel':
            side, idx = nm.split('_')[1][0], nm.split('_')[1][1]
            acc.setdefault('Wheel_%s%s' % (side, idx), []).append(m)
    for nm, ms in acc.items():
        m = trimesh.util.concatenate(ms)
        s = 1 if nm[6] == 'L' else -1
        o = np.array([s * p['track'] / 2, p['axle_y'], p['z_ax'][int(nm[7]) - 1]])
        Tw = np.eye(4)
        Tw[:3, 3] = o
        m.apply_transform(np.linalg.inv(Tw))
        sc.add_geometry(shaded(m, 'Wheel', 40), node_name=nm, geom_name=nm, parent_node_name=root, transform=Tw)
        stats[nm] = len(m.faces)
    return sc, stats


if __name__ == '__main__':
    sc, stats = scene()
    data = sc.export(file_type='glb', include_normals=True)
    open(sys.argv[1], 'wb').write(data)
    print('written %s  %.1f kB  %d triangles in %d nodes' % (sys.argv[1], len(data) / 1024, sum(stats.values()), len(stats)))
