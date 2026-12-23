import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from meshkit import Kit, finalize
from common import W, ROOT
import body, scene, preview

OUT = os.environ.get('CHAR_OUT', '/tmp/claude-0/s/989662136128/scratchpad/out')
os.makedirs(OUT, exist_ok=True)


def main(views=('front', 'sidearm')):
    t = time.time()
    sc = scene.reset()
    kit = Kit()
    body.build_body(kit)
    data = finalize(kit, W)
    ob = scene.make_object('Body', data)
    sub = ob.modifiers.new('Subdivision', 'SUBSURF'); sub.levels = 2; sub.render_levels = 2
    print('verts', len(data['verts']), 'faces', len(data['faces']), 'build %.1fs' % (time.time() - t))
    scene.setup_workbench(sc)
    pairs = []
    for v in views:
        cam = scene.add_camera('cam_' + v, v)
        p = os.path.join(OUT, f'v_{v}.png')
        scene.render(sc, cam, p)
        ref = os.path.join(ROOT, 'refs', f'{v}.png')
        pairs.append((ref if os.path.exists(ref) else None, p))
    preview.sheet(pairs, os.path.join(OUT, 'sheet.png'))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'wip.blend'))
    print('total %.1fs' % (time.time() - t))


if __name__ == '__main__':
    main(tuple(sys.argv[1:]) or ('front', 'sidearm'))
