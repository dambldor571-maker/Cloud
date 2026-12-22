"""Geometry test: render the master with a debug material (front faces grey,
back faces red emission) from 14 directions and report, per object, how many
camera samples hit a back face.  Glass is hidden.  Open edges / flipped
normals show up here before they become holes in an engine with culling."""
import json
import math
import os
import sys

import bpy
import numpy as np

sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(__file__))
import build as B       # noqa: E402
import bscene           # noqa: E402

scene, info = B.build(clay=True)
bpy.data.objects["Canopy_Glass"].hide_render = True
sc = scene
sc.render.engine = 'CYCLES'
sc.cycles.samples = 1
sc.cycles.use_denoising = False
sc.render.resolution_x, sc.render.resolution_y = 1400, 900
sc.view_settings.view_transform = 'Raw' if 'Raw' in [i.identifier for i in type(sc.view_settings).bl_rna.properties['view_transform'].enum_items] else 'Standard'
sc.world = bpy.data.worlds.new("w")
sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 1, 1)
objs = [o for o in bpy.data.objects if o.type == 'MESH' and not o.hide_render]
ids = {}
for i, o in enumerate(objs):
    m = bpy.data.materials.new("dbg")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    code = (i + 1) / 255.0
    mix.inputs[6].default_value = (0.0, code, 0.0, 1)       # front: G = object id
    mix.inputs[7].default_value = (1.0, code, 0.0, 1)       # back : R = 1
    nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])
    nt.links.new(mix.outputs[2], em.inputs[0])
    nt.links.new(em.outputs[0], out.inputs[0])
    o.data.materials.clear()
    o.data.materials.append(m)
    for p in o.data.polygons:
        p.material_index = 0
    ids[i + 1] = o.name
cam = bscene.camera(sc)
sc.render.image_settings.file_format = 'PNG'
sc.render.filter_size = 0.01
tot = {}
front = {}
tmp = os.path.join(B.ROOT, "Renders", "Stages", "_bf.png")
from PIL import Image
for az in range(0, 360, 60):
    for el in (-25, 20, 60):
        if el == 60 and az % 120:
            continue
        eye = bscene.orbit_eye((-1.9, 0, 1.9), 30.0, az, el)
        bscene.look_at(cam, eye, (-1.9, 0, 1.9), lens=60.0)
        sc.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        a = np.asarray(Image.open(tmp).convert("RGB")).astype(int)
        back = a[..., 0] > 200
        g = a[..., 1] / 255.0                                   # undo the sRGB display encoding
        lin = np.where(g <= 0.04045, g / 12.92, ((g + 0.055) / 1.055) ** 2.4)
        idx = np.rint(lin * 255.0).astype(int)
        for k in np.unique(idx[back]):
            tot[ids.get(int(k), "?")] = tot.get(ids.get(int(k), "?"), 0) + int((idx[back] == k).sum())
        fr = (a[..., 0] < 50) & (a[..., 2] < 50)
        for k in np.unique(idx[fr]):
            front[ids.get(int(k), "?")] = front.get(ids.get(int(k), "?"), 0) + int((idx[fr] == k).sum())
os.remove(tmp)
rows = sorted(tot.items(), key=lambda t: -t[1])
rep = {"views": 14, "resolution": [1400, 900],
       "backface_pixels": {k: v for k, v in rows},
       "share_of_object_pixels": {k: round(v / max(v + front.get(k, 0), 1), 4) for k, v in rows}}
json.dump(rep, open(os.path.join(B.ROOT, "Tests", "backfaces.json"), "w"), indent=1)
for k, v in rows[:40]:
    print("%-28s %7d px  %.1f%%" % (k, v, 100.0 * v / max(v + front.get(k, 0), 1)))
print("total backface px", sum(tot.values()), "of", sum(tot.values()) + sum(front.values()))
