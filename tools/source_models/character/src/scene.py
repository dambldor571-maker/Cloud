"""Blender scene helpers: mesh creation, reference-aligned cameras, viewport (Workbench) previews."""
import bpy, bmesh, math, os
import numpy as np
from common import S, GROUND_Y, CXF, X0S, SIDE_SHIFT, ROOT

REF_W, REF_H = 887, 1774


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    return sc


def get_mat(name, color=(0.8, 0.8, 0.8, 1)):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
        m.diffuse_color = color
    return m


PREVIEW_COLORS = {
    'suit': (0.19, 0.22, 0.38, 1), 'skin': (0.95, 0.72, 0.62, 1), 'hair': (0.10, 0.08, 0.22, 1),
    'line': (0.03, 0.03, 0.06, 1), 'eye_white': (0.95, 0.95, 0.95, 1), 'iris': (0.05, 0.6, 0.7, 1),
    'lash': (0.04, 0.03, 0.08, 1), 'mouth_in': (0.55, 0.2, 0.22, 1), 'nail': (0.97, 0.80, 0.74, 1),
    'teeth': (0.95, 0.95, 0.92, 1), 'tongue': (0.85, 0.4, 0.42, 1), 'brow': (0.10, 0.08, 0.22, 1),
}


def make_object(name, data, smooth=True, collection=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(data['verts'], [], data['faces'])
    me.update()
    names = []
    for m in data['fmat']:
        if m not in names:
            names.append(m)
    for n in names:
        me.materials.append(get_mat(n, PREVIEW_COLORS.get(n, (0.8, 0.8, 0.8, 1))))
    for p, m in zip(me.polygons, data['fmat']):
        p.material_index = names.index(m)
        p.use_smooth = smooth
    if any(uv is not None for uv in data['fuv']):
        uvl = me.uv_layers.new(name='UVMap')
        for p, uv in zip(me.polygons, data['fuv']):
            if uv is None:
                continue
            for li, (u, v) in zip(p.loop_indices, uv):
                uvl.data[li].uv = (u, v)
    ob = bpy.data.objects.new(name, me)
    (collection or bpy.context.scene.collection).objects.link(ob)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    return ob


def add_camera(name, kind):
    cam = bpy.data.cameras.new(name)
    cam.type = 'ORTHO'
    cam.ortho_scale = REF_H * S
    ob = bpy.data.objects.new(name, cam)
    bpy.context.scene.collection.objects.link(ob)
    zc = (GROUND_Y - REF_H / 2) * S
    if kind == 'front':
        ob.location = (0, -6, zc); ob.rotation_euler = (math.pi / 2, 0, 0)
    elif kind == 'back':
        ob.location = (0, 6, zc); ob.rotation_euler = (math.pi / 2, 0, math.pi)
    elif kind in ('sidearm', 'side'):
        sh = SIDE_SHIFT if kind == 'side' else 0.0
        yc = -(REF_W / 2 - X0S - sh) * S
        ob.location = (-6, yc, zc); ob.rotation_euler = (math.pi / 2, 0, -math.pi / 2)
    elif kind == 'q34':
        a = math.radians(38)
        ob.location = (-6 * math.sin(a), -6 * math.cos(a), zc)
        ob.rotation_euler = (math.pi / 2, 0, -a)
        cam.shift_x = 0.0
    elif kind == 'q34b':
        a = math.radians(145)
        ob.location = (-6 * math.sin(a), -6 * math.cos(a), zc)
        ob.rotation_euler = (math.pi / 2, 0, -a)
    cam.clip_start = 0.1; cam.clip_end = 30
    return ob


def setup_workbench(sc, scale=1.0, wire=False):
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.render.resolution_x = int(REF_W * scale); sc.render.resolution_y = int(REF_H * scale)
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sh = sc.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'MATERIAL'
    sh.show_cavity = True
    sh.cavity_type = 'BOTH'
    sh.show_object_outline = False
    sh.show_shadows = False
    sc.display.render_aa = '8'
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.view_settings.view_transform = 'Standard'


def render(sc, cam, path):
    sc.camera = cam
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
