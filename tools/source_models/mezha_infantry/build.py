# Builds the Mezha infantryman.  --preview: untextured GLB for quick checks.
import sys, time, argparse
import numpy as np
import trimesh
sys.path.insert(0, __import__('os').path.dirname(__file__))
import figure

PREVIEW_COLORS = {
    'Uniform': (0.55, 0.50, 0.36), 'Balaclava': (0.22, 0.24, 0.17), 'Boots': (0.50, 0.38, 0.25),
    'Helmet': (0.50, 0.47, 0.34), 'Headset': (0.33, 0.35, 0.24), 'Goggles': (0.18, 0.2, 0.2), 'GogglesLens': (0.10, 0.16, 0.24),
    'Vest': (0.36, 0.38, 0.25), 'VestPouches': (0.33, 0.35, 0.23), 'Belt': (0.31, 0.33, 0.22), 'BeltPouches': (0.34, 0.35, 0.24),
    'Backpack': (0.45, 0.43, 0.30), 'Gloves': (0.15, 0.16, 0.16), 'KneePads': (0.47, 0.44, 0.30), 'Armband': (0.145, 0.533, 0.62),
}


def preview(args):
    t0 = time.time()
    bodies = figure.build_bodies(only=args.only)
    groups = {}
    for b in bodies:
        t1 = time.time()
        g = b.build(args.scale)
        v, f = g.mesh()
        print('%-12s %-12s grid %s  %7d tris  %.1fs' % (b.name, b.group, tuple(g.n), len(f), time.time() - t1), flush=True)
        groups.setdefault(b.group, []).append((v, f))
    sc = trimesh.Scene()
    lo, hi = np.full(3, 9.0), np.full(3, -9.0)
    for name, parts in groups.items():
        vs, fs, off = [], [], 0
        for v, f in parts:
            vs.append(v); fs.append(f + off); off += len(v)
        v, f = np.concatenate(vs), np.concatenate(fs)
        lo, hi = np.minimum(lo, v.min(0)), np.maximum(hi, v.max(0))
        m = trimesh.Trimesh(v, f, process=False)
        col = PREVIEW_COLORS.get(name, (0.5, 0.5, 0.5))
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
            baseColorFactor=[*col, 1.0], roughnessFactor=0.1 if name == 'GogglesLens' else 0.85, metallicFactor=0.0))
        sc.add_geometry(m, node_name=name, geom_name=name)
    sc.export(args.out)
    print('bounds', lo.round(3), hi.round(3), 'total %.1fs' % (time.time() - t0))


# triangle budget per body and texture size per group
TRIS = dict(shirt=26000, trousers=24000, balaclava=5000, bootR=9000, bootL=9000, helmet=7000, headset=4000,
            goggles=5000, lens=1500, vest=12000, vpouch0=3000, vpouch1=3000, vpouch2=3000, belt=7000,
            bp_grenade=3500, bp_medic=3500, bp_utility=3000, backpack=12000, kneepadR=4000, kneepadL=4000,
            armbandR=800, armbandL=800, handR=8000, handL=8000)
TEX = dict(Uniform=2048, Balaclava=1024, Boots=1024, Helmet=1024, Headset=512, Goggles=512, Vest=1024,
           VestPouches=1024, Belt=1024, BeltPouches=1024, Backpack=1024, Gloves=1024, KneePads=512, Armband=256)
ORDER = ['Uniform', 'Balaclava', 'Helmet', 'Headset', 'Goggles', 'GogglesLens', 'Vest', 'VestPouches', 'Belt',
         'BeltPouches', 'Backpack', 'Gloves', 'KneePads', 'Boots', 'Armband']


def full(args):
    import bake, export, materials, os
    from PIL import Image
    t0 = time.time()
    bodies = figure.build_bodies(only=args.only)
    for b in bodies:
        t1 = time.time()
        b.build(args.scale)
        b.tris = int(TRIS.get(b.name, 4000) * args.tris)
        print('built %-12s grid %-18s %.1fs' % (b.name, tuple(int(x) for x in b.grid.n), time.time() - t1), flush=True)
    glob = bake.GlobalField(bodies)
    print('global field %s  %.1fs' % (glob.d.shape, time.time() - t0), flush=True)
    out = []
    for name in ORDER:
        gb = [b for b in bodies if b.group == name]
        if not gb:
            continue
        t1 = time.time()
        if name == 'GogglesLens':
            g = bake.bake_group(name, gb, 0, glob, textures=False)
            g.update(material='GogglesLens', factor=[*export.srgb_to_linear(materials.C['lens']), 1.0], roughness=0.11, metallic=0.25)
        else:
            g = bake.bake_group(name, gb, int(TEX[name] * args.tex), glob)
            g['material'] = name
            if name == 'Armband':
                # separate, independently recolourable material: near-white cloth texture times this factor
                g['factor'] = [*export.srgb_to_linear(materials.hexc('#25889E')), 1.0]
        print('  baked %s in %.1fs' % (name, time.time() - t1), flush=True)
        out.append(g)
    # origin between the planted feet at ground level
    boots = [g for g in out if g['name'] == 'Boots']
    allv = np.concatenate([g['v'] for g in out])
    if boots:
        bv = boots[0]['v']
        shift = np.array([(bv[:, 0].min() + bv[:, 0].max()) / 2, allv[:, 1].min(), (bv[:, 2].min() + bv[:, 2].max()) / 2])
    else:
        shift = np.array([0.0, allv[:, 1].min(), 0.0])
    for g in out:
        g['v'] = g['v'] - shift
    allv = allv - shift
    print('size  x %.3f  y %.3f  z %.3f   height %.3f m' % (*(allv.max(0) - allv.min(0)), allv[:, 1].max()))
    print('triangles', sum(len(g['f']) for g in out), 'vertices', sum(len(g['v']) for g in out))
    export.write_glb(args.out, out, 'Mezha_Infantry_03', extras=dict(units='metres', forward='+Z', up='+Y', height_m=round(float(allv[:, 1].max()), 3)))
    print('wrote %s  %.1f MB  total %.0fs' % (args.out, os.path.getsize(args.out) / 1e6, time.time() - t0))
    if args.dump:
        os.makedirs(args.dump, exist_ok=True)
        for g in out:
            for k, im in g.get('images', {}).items():
                Image.fromarray(im).save(os.path.join(args.dump, '%s_%s.png' % (g['name'], k)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--preview', action='store_true')
    ap.add_argument('--scale', type=float, default=1.0, help='voxel size multiplier (2 = coarse and fast)')
    ap.add_argument('--only', default=None, help='comma separated body names')
    ap.add_argument('--out', default='preview.glb')
    ap.add_argument('--tris', type=float, default=1.0, help='triangle budget multiplier')
    ap.add_argument('--tex', type=float, default=1.0, help='texture size multiplier')
    ap.add_argument('--dump', default=None, help='folder for the baked texture maps as PNG')
    args = ap.parse_args()
    (preview if args.preview else full)(args)
