"""Viewport-style close-ups of the saved WIP .blend from arbitrary directions."""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector
import scene
from PIL import Image

OUT = os.environ.get('CHAR_OUT', '/tmp/claude-0/s/989662136128/scratchpad/out')


def shot(sc, name, target, direction, size, res=(700, 700), wire=False):
    cam = bpy.data.cameras.new(name); cam.type = 'ORTHO'; cam.ortho_scale = size
    ob = bpy.data.objects.new(name, cam); sc.collection.objects.link(ob)
    d = Vector(direction).normalized()
    ob.location = Vector(target) + d * 5
    ob.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    cam.clip_start = 0.05; cam.clip_end = 20
    sc.render.resolution_x, sc.render.resolution_y = res
    p = os.path.join(OUT, f's_{name}.png')
    scene.render(sc, ob, p)
    return p


def run(blend, specs, out, wire=False, cols=None):
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    scene.setup_workbench(sc)
    if wire:
        for ob in sc.objects:
            if ob.type == 'MESH':
                for md in list(ob.modifiers):
                    if md.type == 'SUBSURF':
                        ob.modifiers.remove(md)
                dark = scene.get_mat('wire_dark', (0.02, 0.02, 0.02, 1)); ob.data.materials.append(dark)
                m = ob.modifiers.new('w', 'WIREFRAME'); m.thickness = 0.0005; m.use_replace = False
                m.material_offset = len(ob.data.materials) - 1
                for p in ob.data.polygons:
                    p.use_smooth = False
    paths = [shot(sc, *s) for s in specs]
    ims = [Image.open(p).convert('RGBA') for p in paths]
    ims = [Image.alpha_composite(Image.new('RGBA', i.size, (200, 205, 210, 255)), i).convert('RGB') for i in ims]
    cols = cols or len(ims)
    rows = (len(ims) + cols - 1) // cols
    w, h = ims[0].size
    sh = Image.new('RGB', (w * cols, h * rows), (255, 255, 255))
    for i, im in enumerate(ims):
        sh.paste(im, ((i % cols) * w, (i // cols) * h))
    sh.save(out)


PRESETS = {
    'hand': [('hand_top', (0.50, -0.045, 0.875), (0.77, 0, 0.64), 0.24), ('hand_palm', (0.50, -0.045, 0.875), (-0.77, 0, -0.64), 0.24),
             ('hand_front', (0.50, -0.045, 0.875), (0, -1, 0.0), 0.24), ('hand_tip', (0.50, -0.045, 0.875), (0.5, -0.5, -0.7), 0.24)],
    'foot': [('foot_side', (0.10, -0.03, 0.06), (1, 0, 0), 0.30), ('foot_top', (0.10, -0.05, 0.06), (0, -0.3, 1), 0.30),
             ('foot_front', (0.10, -0.05, 0.06), (0.3, -1, 0.35), 0.30)],
    'chest': [('chest_f', (0, 0, 1.22), (0, -1, 0), 0.6), ('chest_q', (0, 0, 1.22), (-0.7, -0.7, 0.1), 0.6),
              ('chest_s', (0, 0, 1.22), (-1, 0, 0), 0.6), ('chest_b', (0, 0, 1.22), (0.5, 1, 0.2), 0.6)],
    'hips': [('hips_f', (0, 0, 0.88), (0, -1, 0), 0.6), ('hips_q', (0, 0, 0.88), (-0.7, -0.7, 0.1), 0.6),
             ('hips_b', (0, 0, 0.88), (0, 1, 0), 0.6), ('hips_u', (0, 0, 0.88), (0.3, -0.6, -1), 0.6)],
    'head': [('head_f', (0, -0.02, 1.52), (0, -1, 0), 0.40), ('head_q', (0, -0.02, 1.52), (-0.65, -0.75, 0.05), 0.40),
             ('head_s', (0, -0.02, 1.52), (-1, 0, 0), 0.40), ('head_b', (0, -0.02, 1.52), (0.6, 1, 0.3), 0.40)],
    'chin': [('chin_f', (0, -0.09, 1.42), (0, -1, -0.15), 0.22), ('chin_u', (0, -0.09, 1.42), (-0.5, -1, -0.8), 0.22), ('chin_s', (0, -0.09, 1.42), (-1, -0.2, -0.2), 0.22)],
    'full': [('full_f', (0, 0, 0.85), (0, -1, 0), 1.85, (500, 1000)), ('full_q', (0, 0, 0.85), (-0.65, -0.75, 0.1), 1.85, (500, 1000)),
             ('full_s', (0, 0, 0.85), (-1, 0, 0), 1.85, (500, 1000)), ('full_b', (0, 0, 0.85), (0.5, 1, 0.15), 1.85, (500, 1000))],
}

if __name__ == '__main__':
    blend = os.path.join(OUT, 'wip.blend')
    args = sys.argv[1:]
    wire = 'wire' in args
    args = [a for a in args if a != 'wire']
    for a in args:
        run(blend, PRESETS[a], os.path.join(OUT, f'shots_{a}.png'), wire=wire)
