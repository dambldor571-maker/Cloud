"""Blender glue: turn meshkit meshes into objects, set up studio lighting,
render control views (perspective + orthographic) with Cycles."""
import math
import os
import bpy
import numpy as np
from mathutils import Vector, Matrix


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = 'METRIC'
    s.unit_settings.scale_length = 1.0
    return s


def collection(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def empty(name, location=(0, 0, 0), parent=None, coll=None, size=0.2):
    o = bpy.data.objects.new(name, None)
    o.empty_display_size = size
    o.empty_display_type = 'ARROWS'
    (coll or bpy.context.scene.collection).objects.link(o)
    if parent is not None:
        o.parent = parent
    o.location = location
    return o


def to_object(msh, name, mats, parent=None, coll=None, sharp_deg=32.0, origin=None,
              weld=1e-5, bevel=None, weighted=False, subsurf=0, smooth=True):
    """Create a Blender object from a meshkit Mesh.

    mats:   dict slot-name -> bpy material.
    origin: world-space pivot; vertices are stored relative to it.
    bevel:  (width, segments) -> applied Bevel modifier limited by angle.
    """
    me = bpy.data.meshes.new(name)
    v = msh.v.copy()
    org = np.zeros(3) if origin is None else np.asarray(origin, float)
    v = v - org
    slots = []
    for m in msh.m:
        if m not in slots:
            slots.append(m)
    faces = [f for f in msh.f]
    me.from_pydata([tuple(p) for p in v], [], faces)
    for sname in slots:
        me.materials.append(mats[sname] if sname in mats else mats["paint"])
    idx = {n: i for i, n in enumerate(slots)}
    me.polygons.foreach_set("material_index", [idx[m] for m in msh.m])
    me.update()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    if parent is not None:
        ob.parent = parent
        # keep world placement: pivot relative to the parent's world position
        pw = np.array(parent.matrix_world.translation) if parent else np.zeros(3)
        ob.location = tuple(org - _world_pos(parent))
    else:
        ob.location = tuple(org)
    _cleanup(ob, weld)
    if subsurf:
        md = ob.modifiers.new("subsurf", 'SUBSURF')
        md.levels = subsurf
        md.render_levels = subsurf
        _apply(ob, md)
    if bevel:
        md = ob.modifiers.new("bevel", 'BEVEL')
        md.width = bevel[0]
        md.segments = bevel[1]
        md.limit_method = 'ANGLE'
        md.angle_limit = math.radians(bevel[2] if len(bevel) > 2 else 40)
        md.harden_normals = False
        md.miter_outer = 'MITER_ARC'
        _apply(ob, md)
    if smooth:
        me = ob.data
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(sharp_deg))
    if weighted:
        md = ob.modifiers.new("wn", 'WEIGHTED_NORMAL')
        md.keep_sharp = True
        md.weight = 80
        _apply(ob, md)
    return ob


def _world_pos(ob):
    p = np.zeros(3)
    while ob is not None:
        p += np.array(ob.location)
        ob = ob.parent
    return p


def _select_only(ob):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def _apply(ob, md):
    _select_only(ob)
    try:
        bpy.ops.object.modifier_apply(modifier=md.name)
    except Exception as e:  # pragma: no cover
        print("modifier apply failed", ob.name, e)
        ob.modifiers.remove(md)


def _cleanup(ob, weld):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    if weld and weld > 0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
    # drop degenerate faces left by collapsed fillets
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


# --------------------------------------------------------------------------
# lighting / cameras / render
# --------------------------------------------------------------------------
def studio(scene, strength=1.0, sun_az=35.0, sun_el=50.0, ground=True, world=0.45):
    w = bpy.data.worlds.new("studio")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes.get("Background") or nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexGradient")
    cr = nt.nodes.new("ShaderNodeValToRGB")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    mp = nt.nodes.new("ShaderNodeMapRange")
    nt.links.new(tc.outputs["Generated"], sp.inputs[0])
    nt.links.new(sp.outputs["Z"], mp.inputs[0])
    mp.inputs[1].default_value = -0.3
    mp.inputs[2].default_value = 1.0
    nt.links.new(mp.outputs[0], cr.inputs[0])
    cr.color_ramp.elements[0].color = (0.30, 0.31, 0.32, 1)
    cr.color_ramp.elements[1].color = (0.80, 0.86, 0.95, 1)
    nt.links.new(cr.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = world
    sun = bpy.data.lights.new("Sun", 'SUN')
    sun.energy = 2.2 * strength
    sun.angle = math.radians(4.0)
    so = bpy.data.objects.new("Sun", sun)
    scene.collection.objects.link(so)
    az, el = math.radians(sun_az), math.radians(sun_el)
    d = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    so.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    if ground:
        bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
        g = bpy.context.object
        g.name = "_ground"
        gm = bpy.data.materials.new("_ground")
        gm.use_nodes = True
        b = gm.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.30, 0.31, 0.32, 1)
        b.inputs["Roughness"].default_value = 0.9
        g.data.materials.append(gm)
        g.is_shadow_catcher = False
    return so


def outdoor(scene, sun_az=-50.0, sun_el=42.0, strength=1.0, ground=True):
    """Daylight: physical sky + sun, concrete apron as ground."""
    w = bpy.data.worlds.new("outdoor")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes.get("Background") or nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    for st in ('MULTIPLE_SCATTERING', 'NISHITA', 'HOSEK_WILKIE'):
        try:
            sky.sky_type = st
            break
        except Exception:
            continue
    try:
        sky.sun_elevation = math.radians(sun_el)
        sky.sun_rotation = math.radians(90.0 - sun_az)
        sky.sun_disc = False
    except Exception:
        pass
    nt.links.new(sky.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 0.11 * strength
    sun = bpy.data.lights.new("Sun", 'SUN')
    sun.energy = 4.6 * strength
    sun.color = (1.0, 0.93, 0.84)
    sun.angle = math.radians(1.2)
    so = bpy.data.objects.new("Sun", sun)
    scene.collection.objects.link(so)
    az, el = math.radians(sun_az), math.radians(sun_el)
    d = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    so.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    if ground:
        bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, 0))
        g = bpy.context.object
        g.name = "_ground"
        gm = bpy.data.materials.new("_ground")
        gm.use_nodes = True
        b = gm.node_tree.nodes["Principled BSDF"]
        tn = gm.node_tree.nodes.new("ShaderNodeTexNoise")
        tn.inputs["Scale"].default_value = 0.6
        tn.inputs["Detail"].default_value = 6.0
        cr = gm.node_tree.nodes.new("ShaderNodeValToRGB")
        cr.color_ramp.elements[0].color = (0.20, 0.19, 0.17, 1)
        cr.color_ramp.elements[1].color = (0.30, 0.285, 0.26, 1)
        gm.node_tree.links.new(tn.outputs[0], cr.inputs[0])
        gm.node_tree.links.new(cr.outputs[0], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.92
        g.data.materials.append(gm)
    return so


def setup_cycles(scene, samples=40, res=(1100, 700), transparent=False):
    scene.render.engine = 'CYCLES'
    c = scene.cycles
    c.device = 'CPU'
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.03
    c.use_denoising = True
    c.max_bounces = 4
    c.diffuse_bounces = 2
    c.glossy_bounces = 3
    c.transmission_bounces = 6
    c.transparent_max_bounces = 8
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX' if 'AgX' in [
        v.name for v in type(scene.view_settings).bl_rna.properties['view_transform'].enum_items] else 'Filmic'
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    scene.render.threads_mode = 'AUTO'


def camera(scene, name="Cam"):
    cd = bpy.data.cameras.new(name)
    co = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(co)
    scene.camera = co
    return co


def look_at(cam, eye, target, lens=85.0, ortho_scale=None):
    cam.location = eye
    d = Vector(target) - Vector(eye)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    if ortho_scale:
        cam.data.type = 'ORTHO'
        cam.data.ortho_scale = ortho_scale
    else:
        cam.data.type = 'PERSP'
        cam.data.lens = lens
    cam.data.clip_start = 0.05
    cam.data.clip_end = 2000


def orbit_eye(target, dist, az_deg, el_deg):
    az, el = math.radians(az_deg), math.radians(el_deg)
    t = Vector(target)
    return t + Vector((dist * math.cos(el) * math.cos(az), dist * math.cos(el) * math.sin(az),
                       dist * math.sin(el)))


def render(scene, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def clay(name="clay", color=(0.55, 0.56, 0.54), rough=0.6):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    return m
