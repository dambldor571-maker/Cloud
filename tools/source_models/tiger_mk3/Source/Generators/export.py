"""Bake + export pipeline for the Tiger Mk III.

    python3 export.py [--stage master,lod0,lod1,lod2,shadow] [--quick]

master : UV atlases for the procedural master, save Master.blend, bake the
         procedural PBR materials to two atlases, export Master.glb and
         Options.glb (alternative stores, flight-test boom).
lodN   : merge by pivot, decimate, unwrap to one atlas, bake colour / ORM /
         normal from the master (selected-to-active), export LODn GLBs.
shadow : contact-shadow texture for the ground under the parked aircraft.

All bakes go through emission so that the stored values are exactly the
material inputs.  Rotors are hidden while the static airframe is baked, so
no blade shadow / occlusion is frozen into the fuselage.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(__file__))
import build as B          # noqa: E402
import detailmaps          # noqa: E402
import bscene              # noqa: E402

ROOT = B.ROOT
TEX = os.path.join(ROOT, "Textures")
NAME = "Tiger_MkIII"

ALT = ("Store_RocketPod", "FlightTest_NoseBoom")          # optional equipment
ROTOR = ("MainRotor_Hub", "MainRotor_Blade", "TailRotor_")
AIRFRAME = ("Fuselage", "Cowling", "Nacelle", "Intake", "Exhaust", "Tail_", "Wing_", "Canopy_Frames",
            "Canopy_Seals", "Gear_MainFairing", "Pylon_", "Details_", "Sight_Base", "MainRotor_MastStatic",
            "WireCutter")

# decimation ratio per source object at LOD0 (first matching prefix wins)
RATIO0 = [("Fuselage_Hull", 1.0), ("Canopy_", 1.0), ("Tail_", 1.0), ("Wing_", 1.0), ("Cowling_", 0.85),
          ("Details_Equipment", 0.50), ("Details_Lights", 0.45), ("Gear_MainWheel", 0.33), ("Gear_TailWheel", 0.30),
          ("MainRotor_Hub", 0.55), ("MainRotor_Blade_", 0.55), ("MainRotor_BladeGrip", 0.6),
          ("Store_AkeronLP", 0.45), ("Store_Mistral", 0.45), ("Store_RocketPod", 0.55), ("Crew_", 0.40),
          ("Cockpit_Seats", 0.45), ("IntakeFrame", 0.40), ("Sight_Ball", 0.55), ("Gun_", 0.65),
          ("Gear_MainLeg", 0.6), ("Nacelle", 0.75), ("Exhaust", 0.7), ("Pylon", 0.8)]
LODS = {
    0: dict(scale=1.0, hull=1.0, res=2048, drop=0.0, skip=(), target=72000, sharp=35, margin=0.0015,
            cage=(0.012, 0.035)),
    1: dict(scale=0.24, hull=0.30, res=1024, drop=0.11, skip=("Canopy_Seals",), target=16500, sharp=40,
            margin=0.0022, cage=(0.022, 0.06)),
    2: dict(scale=0.075, hull=0.10, res=512, drop=0.34, skip=("Crew_", "Cockpit_", "Canopy_Seals", "WireCutter"),
            target=5600, sharp=45, margin=0.0035, cage=(0.04, 0.10)),
}
GLASS = (0.10, 0.14, 0.13)            # dark green-grey tint of the glazing in the exported files
FLOOR = {0: 400, 1: 260, 2: 140}       # minimum triangles per source object outside the fuselage mesh
MESH_NAME = {"Tiger_MkIII": "Tiger_Fuselage", "GunTurret": "Tiger_GunTurret", "GunCradle": "Tiger_Gun",
             "SightAzimuth": "Tiger_SightYoke", "SightElevation": "Tiger_SightBall", "MainRotor": "Tiger_MainRotor",
             "TailRotor": "Tiger_TailRotor"}


def log(*a):
    print("[export %6.1fs]" % (time.time() - T0), *a, flush=True)


T0 = time.time()


# ----------------------------------------------------------------------------- helpers
def starts(o, prefixes):
    return any(o.name.startswith(p) for p in prefixes)


def meshes():
    return [o for o in bpy.data.objects if o.type == 'MESH' and not o.name.startswith("_")]


def select(objs, active=None):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[0]


def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def unwrap(objs, margin, shape='CONCAVE'):
    for o in objs:
        while len(o.data.uv_layers) > 0:
            o.data.uv_layers.remove(o.data.uv_layers[0])
        o.data.uv_layers.new(name="UVMap")
    select(objs)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=margin)
    bpy.ops.uv.select_all(action='SELECT')
    try:        # tighter repack: exact margin as a fraction of the atlas, free rotation
        bpy.ops.uv.pack_islands(rotate=True, margin_method='FRACTION', margin=margin, shape_method=shape)
    except Exception as e:
        print("pack_islands failed:", e)
    bpy.ops.object.mode_set(mode='OBJECT')


def new_image(name, res, data=False):
    im = bpy.data.images.new(name, res, res, alpha=True, float_buffer=False)
    if data:
        im.colorspace_settings.name = 'Non-Color'
    return im


def pixels(im):
    a = np.empty(im.size[0] * im.size[1] * 4, dtype=np.float32)
    im.pixels.foreach_get(a)
    return a.reshape(im.size[1], im.size[0], 4)[::-1].copy()        # top row first


def materials_of(objs):
    out = []
    for o in objs:
        for m in o.data.materials:
            if m is not None and m not in out:
                out.append(m)
    return out


def set_target(objs, image):
    for m in materials_of(objs):
        nt = m.node_tree
        n = nt.nodes.get("__bake") or nt.nodes.new("ShaderNodeTexImage")
        n.name = "__bake"
        n.image = image
        for k in nt.nodes:
            k.select = False
        n.select = True
        nt.nodes.active = n


class Emission:
    """Temporarily replace the surface shader of materials by an emission of
    one PBR channel."""

    def __init__(self, mats, channel):
        self.saved = []
        for m in mats:
            nt = m.node_tree
            out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)
            bsdf = nt.nodes.get("Principled BSDF")
            if out is None or bsdf is None:
                continue
            old = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].links else None
            em = nt.nodes.new("ShaderNodeEmission")
            em.name = "__em"
            tmp = [em]
            if channel == "mask":
                em.inputs[0].default_value = (1, 1, 1, 1)
            elif channel == "color":
                s = bsdf.inputs["Base Color"]
                if s.links:
                    nt.links.new(s.links[0].from_socket, em.inputs[0])
                else:
                    em.inputs[0].default_value = tuple(s.default_value)
            elif channel == "orm":
                cc = nt.nodes.new("ShaderNodeCombineColor")
                tmp.append(cc)
                cc.inputs[0].default_value = 1.0
                for i, nm in ((1, "Roughness"), (2, "Metallic")):
                    s = bsdf.inputs[nm]
                    if s.links:
                        nt.links.new(s.links[0].from_socket, cc.inputs[i])
                    else:
                        cc.inputs[i].default_value = s.default_value
                nt.links.new(cc.outputs[0], em.inputs[0])
            nt.links.new(em.outputs[0], out.inputs["Surface"])
            self.saved.append((nt, out, old, tmp))

    def restore(self):
        for nt, out, old, tmp in self.saved:
            if old is not None:
                nt.links.new(old, out.inputs["Surface"])
            for n in tmp:
                nt.nodes.remove(n)


class Bump:
    """Mute procedural micro-bump (finer than a texel) for normal bakes."""

    def __init__(self, mats):
        self.saved = []
        for m in mats:
            for n in m.node_tree.nodes:
                if n.type == 'BUMP':
                    self.saved.append((n, n.inputs["Strength"].default_value))
                    n.inputs["Strength"].default_value = 0.0

    def restore(self):
        for n, v in self.saved:
            n.inputs["Strength"].default_value = v


def visible(objs):
    vis = set(o.name for o in objs)
    for o in meshes():
        o.hide_render = o.name not in vis


def bake(kind, clear, s2a=False, samples=8, extrusion=0.012, ray=0.035):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.use_denoising = False
    kw = dict(type=kind, margin=0, use_clear=clear, target='IMAGE_TEXTURES', use_selected_to_active=s2a)
    if s2a:
        kw.update(cage_extrusion=extrusion, max_ray_distance=ray)
    if kind == 'NORMAL':
        kw.update(normal_space='TANGENT')
    bpy.ops.object.bake(**kw)


def dilate(rgb, mask):
    """Fill texels outside the UV islands with the nearest baked texel."""
    idx = ndimage.distance_transform_edt(~mask, return_distances=False, return_indices=True)
    return rgb[idx[0], idx[1]]


def save(arr, path, quality=92):
    im = Image.fromarray(np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8))
    if path.endswith(".jpg"):
        im.save(path, quality=quality, subsampling=0)
    else:
        im.save(path, optimize=True)
    return path


def gltf_occlusion_group():
    ng = bpy.data.node_groups.get("glTF Material Output")
    if ng is None:
        ng = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        ng.interface.new_socket("Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
    return ng


def tex_material(name, col, orm, nrm=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]

    def img(path, data):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(path, check_existing=True)
        if data:
            n.image.colorspace_settings.name = 'Non-Color'
        return n
    c = img(col, False)
    nt.links.new(c.outputs[0], b.inputs["Base Color"])
    o = img(orm, True)
    sp = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(o.outputs[0], sp.inputs[0])
    nt.links.new(sp.outputs[1], b.inputs["Roughness"])
    nt.links.new(sp.outputs[2], b.inputs["Metallic"])
    g = nt.nodes.new("ShaderNodeGroup")
    g.node_tree = gltf_occlusion_group()
    nt.links.new(sp.outputs[0], g.inputs[0])
    if nrm:
        n = img(nrm, True)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(n.outputs[0], nm.inputs["Color"])
        nt.links.new(nm.outputs[0], b.inputs["Normal"])
    m.use_backface_culling = False
    return m


def flat_material(name, color, rough=0.6, alpha=1.0, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Alpha"].default_value = alpha
    if alpha < 1.0:
        try:
            m.surface_render_method = 'BLENDED'
        except Exception:
            pass
    m.use_backface_culling = False
    return m


def assign(o, mat):
    o.data.materials.clear()
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.material_index = 0


def export_glb(path, objs):
    """Export objs plus all their ancestors."""
    todo = set()
    for o in objs:
        while o is not None:
            todo.add(o)
            o = o.parent
    select(list(todo))
    for o in todo:
        o.hide_render = False
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_apply=True,
                              export_yup=True, export_texcoords=True, export_normals=True,
                              export_tangents=False, export_materials='EXPORT', export_image_format='AUTO',
                              export_animations=False, export_extras=False, export_cameras=False,
                              export_lights=False)
    log("wrote", os.path.relpath(path, ROOT), "%.1f MB" % (os.path.getsize(path) / 1e6))


# ----------------------------------------------------------------------------- master
DETAIL = True              # relief of seams / fasteners as texture maps (detailmaps.py)
CACHE = ""                 # folder with raw master bakes (no relief) to reuse, see --master-cache
RELIEF_DECALS = ("Decal_PanelLines", "Decal_Fasteners")
SKINS = {}                 # scheme -> {"T_name": material}; filled in main()
SKIN_TAG = {"nato_olive": "NatoOlive", "sand": "Sand"}
DEFAULT_SET = {}


def root_name(m):
    return m.name.split(".")[0]


def use_scheme(setmap):
    """Swap the procedural paint set on every mesh (same geometry, same UVs)."""
    for o in meshes():
        for i, m in enumerate(o.data.materials):
            if m is not None and m.name.startswith("T_") and root_name(m) in setmap:
                o.data.materials[i] = setmap[root_name(m)]


def all_paint_mats():
    return [m for m in bpy.data.materials if m.name.startswith("T_")]


def default_objs():
    return [o for o in meshes() if not starts(o, ALT) and not o.name.startswith("Decal_")
            and not o.name.startswith("LOD")]


def passes(targets):
    """Split bake targets into passes with the right set of occluders."""
    dfl = default_objs()
    static = [o for o in dfl if not starts(o, ROTOR)]
    alt = [o for o in meshes() if starts(o, ALT)]
    out = []
    t = [o for o in targets if not starts(o, ROTOR) and not starts(o, ALT)]
    if t:
        out.append((t, static))
    t = [o for o in targets if starts(o, ROTOR)]
    if t:
        out.append((t, dfl))
    t = [o for o in targets if starts(o, ALT)]
    if t:
        out.append((t, [o for o in static if not o.name.startswith("Store_AkeronLP")] + alt))
    return out


def uv_hash(objs):
    h = {}
    for o in objs:
        uv = np.empty(len(o.data.loops) * 2, np.float32)
        if o.data.uv_layers.active:
            o.data.uv_layers.active.data.foreach_get("uv", uv)
        h[o.name] = hashlib.md5(np.round(uv, 5).tobytes()).hexdigest()
    return h


def load_rgb(path):
    return np.asarray(Image.open(path).convert("RGB"), np.float32) / 255.0


def cache_ok(objs, tag):
    """Raw bakes of this atlas exist and were made for exactly these UVs."""
    if not CACHE or not os.path.exists(os.path.join(CACHE, "uv_hash.json")):
        return False
    old = json.load(open(os.path.join(CACHE, "uv_hash.json")))
    new = uv_hash(objs)
    bad = [k for k, v in new.items() if old.get(k) != v]
    if bad:
        log("master cache: UVs differ for %d objects (%s ...) -> baking %s again" % (len(bad), bad[0], tag))
        return False
    need = ["%s_%s_BaseColor.jpg" % (NAME, tag), "%s_%s_ORM.jpg" % (NAME, tag)]
    need += ["%s_%s_BaseColor_%s.jpg" % (NAME, tag, SKIN_TAG[sk]) for sk in SKINS]
    return all(os.path.exists(os.path.join(CACHE, n)) for n in need)


def relief_master(objs, res, tag, c, o, skins, quick):
    """Apply seam / fastener relief to the raw bakes, write all maps.  Returns paths."""
    pn = None
    m = detailmaps.build(objs, res, log=log) if DETAIL else None
    if m is not None and detailmaps.coverage(m) < 2000.0:
        log(tag, "no seams or fasteners on this atlas: no relief maps")
        m = None
    if m is not None:
        c = detailmaps.shade_color(c, m)
        o = detailmaps.shade_orm(o, m)
        skins = {sk: detailmaps.shade_color(v, m) for sk, v in skins.items()}
        pn = os.path.join(TEX, "%s_%s_Normal_4k.png" % (NAME, tag))
        detailmaps.encode_normal(detailmaps.normal(m)).save(pn, optimize=True)
        del m
        if not quick:                         # the embedded normal map has twice the resolution
            m = detailmaps.build(objs, res * 2, log=log)
            pn = os.path.join(TEX, "%s_%s_Normal.png" % (NAME, tag))
            detailmaps.encode_normal(detailmaps.normal(m)).save(pn, optimize=True)
            del m
        log(tag, "relief maps written")
    pc = save(c, os.path.join(TEX, "%s_%s_BaseColor.jpg" % (NAME, tag)))
    po = save(o, os.path.join(TEX, "%s_%s_ORM.jpg" % (NAME, tag)))
    for sk, v in skins.items():
        save(v, os.path.join(TEX, "%s_%s_BaseColor_%s.jpg" % (NAME, tag, SKIN_TAG[sk])))
    return (pc, po, pn) if pn else (pc, po)


def bake_direct(objs, res, tag, quick):
    """Bake procedural materials of objs to their own UVs.  Returns paths."""
    if cache_ok(objs, tag):
        log("master cache: reusing raw bakes of", tag)
        c = load_rgb(os.path.join(CACHE, "%s_%s_BaseColor.jpg" % (NAME, tag)))
        o = load_rgb(os.path.join(CACHE, "%s_%s_ORM.jpg" % (NAME, tag)))
        skins = {sk: load_rgb(os.path.join(CACHE, "%s_%s_BaseColor_%s.jpg" % (NAME, tag, SKIN_TAG[sk]))) for sk in SKINS}
        return relief_master(objs, res, tag, c, o, skins, quick)
    col = new_image(tag + "_col", res)
    orm = new_image(tag + "_orm", res, data=True)
    ao = new_image(tag + "_ao", res, data=True)
    msk = new_image(tag + "_msk", res, data=True)
    mats = materials_of(objs)
    world = bpy.context.scene.world
    world.light_settings.distance = 0.8
    for image, channel in ((msk, "mask"), (col, "color"), (orm, "orm"), (ao, "ao")):
        set_target(objs, image)
        em = Emission(mats, channel) if channel != "ao" else None
        first = True
        for tg, vis in passes(objs):
            visible(vis + tg)
            select(tg)
            if channel == "ao":
                bake('AO', first, samples=8 if quick else 48)
            else:
                bake('EMIT', first, samples=1 if channel in ("mask", "orm") else (2 if quick else 10))
            first = False
        if em:
            em.restore()
        log("baked", tag, channel)
    mask = pixels(msk)[..., 0] > 0.5
    c = dilate(pixels(col)[..., :3], mask)
    o = pixels(orm)[..., :3]
    o[..., 0] = np.clip(pixels(ao)[..., 0] * 1.15, 0, 1)
    o = dilate(o, mask)
    log(tag, "atlas coverage %.1f%%" % (100.0 * mask.mean()))
    skins = {}
    for sk, setmap in SKINS.items():            # alternative paint: base colour only, same UVs / ORM
        use_scheme(setmap)
        im2 = new_image("%s_col_%s" % (tag, sk), res)
        set_target(objs, im2)
        em = Emission(materials_of(objs), "color")
        first = True
        for tg, vis in passes(objs):
            visible(vis + tg)
            select(tg)
            bake('EMIT', first, samples=2 if quick else 10)
            first = False
        em.restore()
        skins[sk] = dilate(pixels(im2)[..., :3], mask)
        bpy.data.images.remove(im2)
        use_scheme(DEFAULT_SET)
        log("baked", tag, "color", sk)
    for im in (col, orm, ao, msk):
        bpy.data.images.remove(im)
    if CACHE and not quick:                     # keep the raw bakes: relief can be redone without Cycles
        os.makedirs(CACHE, exist_ok=True)
        save(c, os.path.join(CACHE, "%s_%s_BaseColor.jpg" % (NAME, tag)), quality=95)
        save(o, os.path.join(CACHE, "%s_%s_ORM.jpg" % (NAME, tag)), quality=95)
        for sk, v in skins.items():
            save(v, os.path.join(CACHE, "%s_%s_BaseColor_%s.jpg" % (NAME, tag, SKIN_TAG[sk])), quality=95)
        old = {}
        if os.path.exists(os.path.join(CACHE, "uv_hash.json")):
            old = json.load(open(os.path.join(CACHE, "uv_hash.json")))
        old.update(uv_hash(objs))
        json.dump(old, open(os.path.join(CACHE, "uv_hash.json"), "w"))
    return relief_master(objs, res, tag, c, o, skins, quick)


def stage_master(quick):
    res = 1024 if quick else 4096
    objs = [o for o in meshes() if not o.name.startswith("Decal_") and o.name != "Canopy_Glass"]
    ga = [o for o in objs if starts(o, AIRFRAME)]
    gb = [o for o in objs if o not in ga]
    unwrap(ga, 0.0010, shape='AABB' if quick else 'CONCAVE')
    unwrap(gb, 0.0010, shape='AABB' if quick else 'CONCAVE')
    log("unwrapped: airframe %d objs, equipment %d objs" % (len(ga), len(gb)))
    for o in meshes():
        if starts(o, ALT):
            o.hide_render = True
            o.hide_viewport = True
    p = os.path.join(ROOT, "Model", NAME + "_Master.blend")
    bpy.ops.wm.save_as_mainfile(filepath=p, compress=True)
    log("saved", os.path.relpath(p, ROOT), "%.1f MB" % (os.path.getsize(p) / 1e6))

    ta = bake_direct(ga, res, "Airframe", quick)
    tb = bake_direct(gb, res, "Equipment", quick)
    return ga, gb, ta, tb


def master_export(ga, gb, ta, tb, marking):
    ma = tex_material("Tiger_Airframe", *ta)
    mb = tex_material("Tiger_Equipment", *tb)
    glass = flat_material("Tiger_Glass", GLASS, 0.04, alpha=0.30)
    for o in ga:
        assign(o, ma)
    for o in gb:
        assign(o, mb)
    assign(bpy.data.objects["Canopy_Glass"], glass)
    if not DETAIL:
        assign(bpy.data.objects["Decal_PanelLines"], flat_material("Tiger_PanelLine", (0.004, 0.004, 0.004), 0.9, 0.62))
        assign(bpy.data.objects["Decal_Fasteners"], flat_material("Tiger_Fastener", (0.01, 0.01, 0.01), 0.6, 0.45))
    mk_obj = bpy.data.objects["Decal_Markings"]
    slots = [m.name for m in mk_obj.data.materials]
    flat = {"marking": flat_material("Tiger_Marking", marking, 0.6), "red": flat_material("Tiger_MarkingRed", (0.45, 0.012, 0.01), 0.5),
            "yellow": flat_material("Tiger_MarkingYellow", (0.55, 0.36, 0.02), 0.55)}
    for i, nm in enumerate(slots):
        key = nm.replace("T_", "")
        mk_obj.data.materials[i] = flat.get(key, flat["marking"])
    alt = [o for o in meshes() if starts(o, ALT)]
    main = [o for o in meshes() if o not in alt and not o.name.startswith("LOD")
            and not (DETAIL and o.name in RELIEF_DECALS)]      # seams / fasteners are texture relief now
    export_glb(os.path.join(ROOT, "Model", NAME + "_Master.glb"), main)
    export_glb(os.path.join(ROOT, "Model", NAME + "_Options.glb"), alt)


# ----------------------------------------------------------------------------- LODs
def ratio_for(name, lv):
    cfg = LODS[lv]
    r0 = 0.65
    for p, r in RATIO0:
        if name.startswith(p):
            r0 = r
            break
    if lv == 0:
        return r0
    if name.startswith("MainRotor_Hub"):        # the hub cap is what the 55 deg game camera sees first
        return {1: 0.20, 2: 0.11}[lv]
    if name.startswith("Canopy_Frames"):        # holes in the canopy cage read badly at any distance
        return {1: 0.8, 2: 0.5}[lv]
    if name.startswith(("Fuselage_Hull", "Tail_", "Wing_", "Cowling_")):
        return r0 * cfg["hull"]
    return max(r0 * cfg["scale"], 0.02)


def drop_small(o, min_diag):
    """Delete connected components whose bounding diagonal is below min_diag."""
    me = o.data
    nv = len(me.vertices)
    parent = np.arange(nv)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        if a != b:
            parent[a] = b
    root = np.array([find(i) for i in range(nv)])
    co = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    kill = np.zeros(nv, dtype=bool)
    order = np.argsort(root)
    rs = root[order]
    cuts = np.flatnonzero(np.diff(rs)) + 1
    for grp in np.split(order, cuts):
        p = co[grp]
        if np.linalg.norm(p.max(0) - p.min(0)) < min_diag:
            kill[grp] = True
    if kill.any():
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.flatnonzero(kill)], context='VERTS')
        bm.to_mesh(me)
        bm.free()
    me.validate()
    me.update()


def lod_copy(src, ratio, coll):
    deps = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(src.evaluated_get(deps))
    while len(me.uv_layers) > 0:
        me.uv_layers.remove(me.uv_layers[0])
    ob = bpy.data.objects.new("tmp_" + src.name, me)
    coll.objects.link(ob)
    ob.matrix_world = src.matrix_world.copy()
    if ratio < 0.999:
        md = ob.modifiers.new("dec", 'DECIMATE')
        md.ratio = ratio
        md.use_collapse_triangulate = True
        select([ob])
        bpy.ops.object.modifier_apply(modifier=md.name)
    return ob


WHEEL_SEGS = {1: 20, 2: 14}            # far LODs get purpose-built wheels (round silhouette)


def lod_wheel(src, lv, coll):
    """Purpose-built wheel with the materials of the master wheel (the fallback bakes need them)."""
    import p_gear
    tail = src.name.startswith("Gear_TailWheel")
    R, W = (p_gear.TAIL_R, p_gear.TAIL_W) if tail else (p_gear.MAIN_R, p_gear.MAIN_W)
    m = p_gear.wheel_lod(R, W, WHEEL_SEGS[lv] - (4 if tail else 0), coarse=lv == 2)
    slots = []
    for s in p_gear.wheel(R, W, segs=6).m:                 # slot order of the master wheel
        if s not in slots:
            slots.append(s)
    mats = dict(zip(slots, src.data.materials))
    mats.setdefault("paint", src.data.materials[0])
    ob = bscene.to_object(m, "tmp_" + src.name, mats, coll=coll, sharp_deg=35)
    ob.matrix_world = src.matrix_world.copy()          # the wheel objects have their origin on the axle
    return ob


def build_lod(lv, k=1.0):
    cfg = LODS[lv]
    coll = bpy.data.collections.new("LOD%d" % lv)
    bpy.context.scene.collection.children.link(coll)
    groups = {}
    for o in meshes():
        if o.name.startswith(("Decal_", "LOD", "tmp_")) or starts(o, cfg["skip"]):
            continue
        if o.name == "Canopy_Glass":
            key = ("glass", o.parent.name)
        elif starts(o, ALT) or o.name.startswith("Store_"):
            key = (o.name, o.parent.name)
        else:
            key = (MESH_NAME[o.parent.name], o.parent.name)
        groups.setdefault(key, []).append(o)
    out = []
    for (nm, pivot), srcs in groups.items():
        parts = []
        for s in srcs:
            r = 1.0 if nm == "glass" else min(1.0, ratio_for(s.name, lv) * k)
            if nm not in ("glass", "Tiger_Fuselage"):       # keep small movable units recognisable
                r = min(1.0, max(r, FLOOR[lv] / math.sqrt(len(srcs)) / max(tris(s), 1)))
            if lv in WHEEL_SEGS and s.name.startswith(("Gear_MainWheel", "Gear_TailWheel")):
                parts.append(lod_wheel(s, lv, coll))
            else:
                parts.append(lod_copy(s, r, coll))
        select(parts)
        if len(parts) > 1:
            bpy.ops.object.join()
        ob = bpy.context.view_layer.objects.active
        piv = bpy.data.objects[pivot]
        ob.data.transform(piv.matrix_world.inverted() @ ob.matrix_world)
        ob.parent = piv
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.matrix_world = piv.matrix_world.copy()
        ob.name = "LOD%d_%s" % (lv, "Tiger_Glass" if nm == "glass" else nm)
        ob.data.name = ob.name
        if cfg["drop"] > 0 and nm == "Tiger_Fuselage":
            drop_small(ob, cfg["drop"])
        me = ob.data
        me.validate()
        if "custom_normal" in me.attributes:
            me.attributes.remove(me.attributes["custom_normal"])
        for p in me.polygons:
            p.use_smooth = True
        me.set_sharp_from_angle(angle=math.radians(cfg["sharp"]))
        ob["alt"] = bool(starts(srcs[0], ALT))
        ob.hide_render = False
        # never let the low-poly cage occlude the master during bakes
        for a in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission",
                  "visible_volume_scatter", "visible_shadow"):
            setattr(ob, a, False)
        out.append((ob, srcs))
    return out


def lod_cache_load(lv, lods):
    """Raw (relief-free) bakes of a LOD, if they were made for exactly these UVs."""
    p = os.path.join(CACHE, "lod%d_raw.npz" % lv) if CACHE else ""
    if not p or not os.path.exists(p):
        return None
    z = np.load(p)
    if json.loads(str(z["uv"])) != uv_hash(lods):
        log("LOD%d cache: UVs differ -> baking again" % lv)
        return None
    if any("skin_" + sk not in z for sk in SKINS):
        return None
    log("LOD%d cache: reusing raw bakes" % lv)
    return {k: z[k].astype(np.float32) / 255.0 for k in z.files if k != "uv"}


def lod_cache_save(lv, lods, raw):
    if not CACHE:
        return
    os.makedirs(CACHE, exist_ok=True)
    arr = {k: np.clip(v * 255.0 + 0.5, 0, 255).astype(np.uint8) for k, v in raw.items()}
    np.savez_compressed(os.path.join(CACHE, "lod%d_raw.npz" % lv), uv=json.dumps(uv_hash(lods)), **arr)


def stage_lod(lv, quick, mats_all):
    cfg = LODS[lv]
    res = cfg["res"] // (2 if quick else 1)
    lod = build_lod(lv)
    n = sum(tris(o) for o, _ in lod if not o["alt"])
    if abs(n - cfg["target"]) > 0.06 * cfg["target"] and lv > 0 or n > cfg["target"] * 1.05:
        k = cfg["target"] / n
        log("LOD%d first pass %d tris -> rescale %.2f" % (lv, n, k))
        for o, _ in lod:
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
        lod = build_lod(lv, k * (1.04 if k < 1 else 1.0))
        n = sum(tris(o) for o, _ in lod if not o["alt"])
    log("LOD%d: %d meshes, %d tris (default configuration)" % (lv, len([1 for o, _ in lod if not o["alt"]]), n))
    solid = [(o, s) for o, s in lod if "Glass" not in o.name]
    unwrap([o for o, _ in solid], cfg["margin"])

    tag = "LOD%d" % lv
    raw = lod_cache_load(lv, [o for o, _ in lod])
    if raw is None:
        col = new_image(tag + "_col", res)
        orm = new_image(tag + "_orm", res, data=True)
        ao = new_image(tag + "_ao", res, data=True)
        nrm = new_image(tag + "_nrm", res, data=True)
        msk = new_image(tag + "_msk", res, data=True)
        hit = new_image(tag + "_hit", res, data=True)
        dcol = new_image(tag + "_dcol", res)
        dorm = new_image(tag + "_dorm", res, data=True)
        world = bpy.context.scene.world
        world.light_settings.distance = 0.8
        decals = [o for o in meshes() if o.name.startswith("Decal_") and not (DETAIL and o.name in RELIEF_DECALS)]
        for o in meshes():
            if DETAIL and o.name in RELIEF_DECALS:
                o.hide_render = True
        dfl = default_objs()
        static = [o for o in dfl if not starts(o, ROTOR)]
        alt = [o for o in meshes() if starts(o, ALT)]
        lods = [o for o, _ in lod]

        def occluders(srcs):
            if starts(srcs[0], ROTOR):
                return dfl
            if starts(srcs[0], ALT):
                return [o for o in static if not o.name.startswith("Store_AkeronLP")] + alt
            return static

        # --- direct bakes on the low-poly (fallback where cage rays miss) + coverage
        for image, channel in ((msk, "mask"), (dcol, "color"), (dorm, "orm")):
            set_target(lods, image)
            em = Emission(materials_of(lods), channel)
            first = True
            for o, srcs in solid:
                visible(occluders(srcs) + lods)
                select([o])
                bake('EMIT', first, samples=1 if channel != "color" else (2 if quick else 8))
                first = False
            em.restore()
        log(tag, "direct bakes done")
        # --- selected-to-active from the master (adds decals, fasteners, small parts)
        for image, channel in ((hit, "mask"), (col, "color"), (orm, "orm"), (ao, "ao"), (nrm, "normal")):
            set_target(lods, image)
            em = Emission(mats_all, channel) if channel in ("mask", "color", "orm") else None
            bm = Bump(mats_all) if channel == "normal" else None
            first = True
            for o, srcs in solid:
                src = list(srcs)
                if o.name.endswith("Tiger_Fuselage"):       # everything static, also parts dropped from this LOD
                    src = [m for m in static if m.name != "Canopy_Glass" and m.parent.name == "Tiger_MkIII"] + decals
                visible(occluders(srcs) + decals + lods)
                select(src + [o], active=o)
                if channel == "ao":
                    bake('AO', first, s2a=True, samples=8 if quick else 40, extrusion=cfg["cage"][0], ray=cfg["cage"][1])
                elif channel == "normal":
                    bake('NORMAL', first, s2a=True, samples=1 if quick else 4, extrusion=cfg["cage"][0], ray=cfg["cage"][1])
                else:
                    bake('EMIT', first, s2a=True, samples=1 if channel != "color" else (2 if quick else 8),
                         extrusion=cfg["cage"][0], ray=cfg["cage"][1])
                first = False
            if em:
                em.restore()
            if bm:
                bm.restore()
            log(tag, "s2a", channel)
        mask = pixels(msk)[..., 0] > 0.5
        h = (pixels(hit)[..., 0] > 0.5)[..., None]
        c = np.where(h, pixels(col)[..., :3], pixels(dcol)[..., :3])
        o_ = np.where(h, pixels(orm)[..., :3], pixels(dorm)[..., :3])
        a = pixels(ao)[..., 0]
        o_[..., 0] = np.where(h[..., 0], np.clip(a * 1.15, 0, 1), 1.0)
        nn = pixels(nrm)[..., :3]
        nn = np.where(h, nn, np.array([0.5, 0.5, 1.0], dtype=np.float32))
        log(tag, "coverage %.1f%%, cage hit rate %.1f%%" % (100 * mask.mean(), 100.0 * (h[..., 0] & mask).sum() / max(mask.sum(), 1)))
        c, o_, nn = dilate(c, mask), dilate(o_, mask), dilate(nn, mask)
        skins_raw = {}
        for sk, setmap in SKINS.items():            # alternative paint for this LOD: base colour only
            use_scheme(setmap)
            d2 = new_image("%s_dcol_%s" % (tag, sk), res)
            c2 = new_image("%s_col_%s" % (tag, sk), res)
            set_target(lods, d2)
            em = Emission(materials_of(lods), "color")
            first = True
            for o, srcs in solid:
                visible(occluders(srcs) + lods)
                select([o])
                bake('EMIT', first, samples=2 if quick else 8)
                first = False
            em.restore()
            set_target(lods, c2)
            em = Emission(all_paint_mats(), "color")
            first = True
            for o, srcs in solid:
                src = list(srcs)
                if o.name.endswith("Tiger_Fuselage"):
                    src = [m for m in static if m.name != "Canopy_Glass" and m.parent.name == "Tiger_MkIII"] + decals
                visible(occluders(srcs) + decals + lods)
                select(src + [o], active=o)
                bake('EMIT', first, s2a=True, samples=2 if quick else 8, extrusion=cfg["cage"][0], ray=cfg["cage"][1])
                first = False
            em.restore()
            skins_raw[sk] = dilate(np.where(h, pixels(c2)[..., :3], pixels(d2)[..., :3]), mask)
            bpy.data.images.remove(d2)
            bpy.data.images.remove(c2)
            use_scheme(DEFAULT_SET)
            log(tag, "skin", sk)
        for im in (col, orm, ao, nrm, msk, hit, dcol, dorm):
            bpy.data.images.remove(im)
        raw = dict(c=c, o=o_, n=nn)
        raw.update({"skin_" + sk: v for sk, v in skins_raw.items()})
        lod_cache_save(lv, [o for o, _ in lod], raw)
    else:
        for o in meshes():
            if DETAIL and o.name in RELIEF_DECALS:
                o.hide_render = True
    c, o_, nn = raw["c"], raw["o"], raw["n"]
    rel = None
    if DETAIL:                                  # same seams / fasteners as the master, at this atlas' resolution
        rel = detailmaps.build([o for o, _ in solid], res, maxd=cfg.get("relief_dist", 0.03), log=log)
        c = detailmaps.shade_color(c, rel)
        o_ = detailmaps.shade_orm(o_, rel)
        nn = detailmaps.blend_normal(nn, detailmaps.normal(rel)).astype(np.float32)
    pc = save(c, os.path.join(TEX, "%s_%s_BaseColor.jpg" % (NAME, tag)))
    po = save(o_, os.path.join(TEX, "%s_%s_ORM.jpg" % (NAME, tag)))
    pn = save(nn, os.path.join(TEX, "%s_%s_Normal.png" % (NAME, tag)))
    for sk in SKINS:
        cc = raw["skin_" + sk]
        if rel is not None:
            cc = detailmaps.shade_color(cc, rel)
        save(cc, os.path.join(TEX, "%s_%s_BaseColor_%s.jpg" % (NAME, tag, SKIN_TAG[sk])))

    mat = tex_material("Tiger_" + tag, pc, po, pn)
    glass = flat_material("Tiger_Glass_" + tag, GLASS, 0.04, alpha=0.30)
    stats = {}
    for o, _ in lod:
        assign(o, glass if "Glass" in o.name else mat)
        for a_ in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission",
                   "visible_volume_scatter", "visible_shadow"):
            setattr(o, a_, True)
        stats[o.name[5:]] = tris(o)
    # GLB node names must not carry the LODn_ prefix: rename just for export
    main = [o for o, _ in lod if not o["alt"]]
    opt = [o for o, _ in lod if o["alt"]]
    renamed = []
    for o in main + opt:
        renamed.append((o, o.name))
    hidden = []
    for o in meshes():
        if o.name.startswith("LOD%d_" % lv):
            continue
        if o.name in [nm[5:] for _, nm in renamed]:
            hidden.append((o, o.name))
            o.name = "src_" + o.name
    for o, nm in renamed:
        o.name = nm[5:]
    export_glb(os.path.join(ROOT, "Game", "%s_%s.glb" % (NAME, tag)), main)
    if opt:
        export_glb(os.path.join(ROOT, "Game", "%s_Options_%s.glb" % (NAME, tag)), opt)
    for o, nm in renamed:
        o.name = nm
        o.hide_render = True
    for o, nm in hidden:
        o.name = nm
    return dict(tris=n, meshes=stats, texture=res)


def stage_shadow(quick):
    """Soft contact shadow of the parked aircraft on the ground (AO of a plane)."""
    res = 256 if quick else 512
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(-1.9, 0.0, 0.0))
    pl = bpy.context.object
    pl.name = "_shadow_plane"
    m = bpy.data.materials.new("_shadow")
    m.use_nodes = True
    pl.data.materials.append(m)
    im = new_image("shadow", res, data=True)
    set_target([pl], im)
    visible(default_objs())
    pl.hide_render = False
    bpy.context.scene.world.light_settings.distance = 6.0
    select([pl])
    bake('AO', True, samples=16 if quick else 256)
    a = pixels(im)[..., 0]
    a = ndimage.gaussian_filter(a, 1.2)
    alpha = np.clip((1.0 - a) * 1.25, 0, 1)
    rgba = np.zeros((res, res, 4), dtype=np.float32)
    rgba[..., 3] = alpha
    Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), "RGBA").save(
        os.path.join(TEX, NAME + "_ContactShadow.png"), optimize=True)
    bpy.data.objects.remove(pl)
    log("contact shadow written (plane 18 x 18 m centred at x=-1.9, y=0)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="master,lod0,lod1,lod2,shadow")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--scheme", default="olive")
    ap.add_argument("--skins", default="nato_olive,sand", help="extra paint schemes baked as base-colour textures")
    ap.add_argument("--no-relief", action="store_true", help="keep seams / fasteners as flat decal geometry")
    ap.add_argument("--master-cache", default="", help="folder with raw master bakes: reused when the UVs match, "
                    "written after a full bake")
    a = ap.parse_args()
    global DETAIL, CACHE
    DETAIL = not a.no_relief
    CACHE = a.master_cache
    stages = a.stage.split(",")
    os.makedirs(TEX, exist_ok=True)
    scene, info = B.build(clay=False, scheme=a.scheme)
    if scene.world is None:
        scene.world = bpy.data.worlds.new("w")
    log("built master: %d tris, %d objects" % (info["tris"], info["objects"]))
    for o in meshes():
        if starts(o, ALT):
            o.hide_viewport = False
    import materials_pbr
    marking = materials_pbr.SCHEMES[a.scheme]["marking"]
    report = {"master_tris": info["tris"], "master_objects": info["objects"], "scheme": a.scheme, "lods": {}}
    for m in all_paint_mats():
        DEFAULT_SET[root_name(m)] = m
    for sk in [x for x in a.skins.split(",") if x and x != a.scheme]:
        SKINS[sk] = {root_name(m): m for m in materials_pbr.make(sk).values()}
    report["skins"] = [SKIN_TAG[k] for k in SKINS]
    report["relief_maps"] = DETAIL
    mats_all = all_paint_mats()
    if "shadow" in stages:
        stage_shadow(a.quick)
    master = stage_master(a.quick) if "master" in stages else None
    for lv in (0, 1, 2):
        if "lod%d" % lv in stages:
            report["lods"]["LOD%d" % lv] = stage_lod(lv, a.quick, mats_all)
    if master:
        master_export(*master, marking)
    p = os.path.join(ROOT, "Tests", "export_report%s.json" % ("_quick" if a.quick else ""))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if set(stages) >= {"master", "lod0", "lod1", "lod2"}:
        json.dump(report, open(p, "w"), indent=1)
    log("done", json.dumps(report["lods"]))


if __name__ == "__main__":
    main()
