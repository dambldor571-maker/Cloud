"""Render one or more exported GLB files (re-imported into an empty scene)
with the same cameras, for Master / LOD comparison sheets.

    python3 view_glb.py --tag cmp --glb A.glb[+B.glb] --glb C.glb --v "name:az:el:tx,ty,tz:dist:lens" ...
Each --glb entry is rendered as its own row; '+' loads several files together.
An entry may end with '@Skin' (NatoOlive, Sand): the base-colour texture of every
Tiger_<Atlas> material is then replaced by Textures/Tiger_MkIII_<Atlas>_BaseColor_<Skin>.jpg,
which is exactly what the game has to do to repaint the unit.
The glTF importer converts +Y-up back to Blender Z-up, so cameras are shared
with shot.py.
"""
import argparse
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import bscene   # noqa: E402
import review   # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


# colour of the separate marking decals of the Master GLB (baked into the texture on the LODs)
SKIN_MARKING = {"Sand": (0.045, 0.043, 0.040, 1.0)}


def apply_skin(skin):
    n = 0
    for m in bpy.data.materials:
        if not m.name.startswith("Tiger_") or m.node_tree is None:
            continue
        bsdf = next((k for k in m.node_tree.nodes if k.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            continue
        if m.name.split(".")[0] == "Tiger_Marking" and skin in SKIN_MARKING:
            bsdf.inputs["Base Color"].default_value = SKIN_MARKING[skin]
            continue
        p = os.path.join(ROOT, "Textures", "Tiger_MkIII_%s_BaseColor_%s.jpg" % (m.name.split(".")[0][6:], skin))
        if not os.path.exists(p):
            continue
        todo = [l.from_node for l in bsdf.inputs["Base Color"].links]
        seen = set()
        while todo:                              # the AO multiply sits between the image and the BSDF
            k = todo.pop()
            if k.name in seen:
                continue
            seen.add(k.name)
            if k.type == 'TEX_IMAGE' and k.image is not None and "BaseColor" in k.image.name:
                k.image = bpy.data.images.load(p, check_existing=True)
                n += 1
            todo += [l.from_node for i in k.inputs for l in i.links]
    print("skin", skin, "applied to", n, "texture nodes")
    return n


def apply_texdir(texdir, hide=()):
    """Replace the textures of the Tiger_<Atlas> materials by same-named files from texdir
    (adds a normal map when the material has none) and hide objects by name prefix."""
    n = 0
    for m in bpy.data.materials:
        if not m.name.startswith("Tiger_") or m.node_tree is None:
            continue
        nt = m.node_tree
        bsdf = next((k for k in nt.nodes if k.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            continue
        for k in nt.nodes:
            if k.type == 'TEX_IMAGE' and k.image is not None:
                base = os.path.basename(k.image.filepath or k.image.name).split(".")[0]
                for ext in (".jpg", ".png"):
                    p = os.path.join(texdir, base + ext)
                    if os.path.exists(p):
                        cs = k.image.colorspace_settings.name
                        k.image = bpy.data.images.load(p, check_existing=True)
                        k.image.colorspace_settings.name = cs
                        n += 1
        p = os.path.join(texdir, "Tiger_MkIII_%s_Normal.png" % m.name.split(".")[0][6:])
        if os.path.exists(p) and not bsdf.inputs["Normal"].links:
            t = nt.nodes.new("ShaderNodeTexImage")
            t.image = bpy.data.images.load(p, check_existing=True)
            t.image.colorspace_settings.name = 'Non-Color'
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(t.outputs[0], nm.inputs["Color"])
            nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
            n += 1
    for o in bpy.data.objects:
        if o.name.startswith(tuple(hide)) and hide:
            o.hide_render = True
    print("texdir applied:", n, "texture nodes")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--texdir", default="", help="override textures of entries marked with '!' from this folder")
    ap.add_argument("--hide", default="", help="comma-separated object name prefixes hidden in '!' entries")
    ap.add_argument("--tag", default="glb")
    ap.add_argument("--glb", action="append", default=[])
    ap.add_argument("--v", action="append", default=[])
    ap.add_argument("--res", default="1000x640")
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--sun", default="-55,42")
    ap.add_argument("--light", default="outdoor")
    ap.add_argument("--width", type=int, default=2000)
    ap.add_argument("--out", default="Stages")
    ap.add_argument("--cols", type=int, default=0, help="columns of the sheet (default: one per view)")
    a = ap.parse_args()
    res = tuple(int(t) for t in a.res.split("x"))
    out = os.path.join(ROOT, "Renders", a.out)
    os.makedirs(out, exist_ok=True)
    saz, sel = [float(t) for t in a.sun.split(",")]
    paths, labels = [], []
    for gi, entry in enumerate(a.glb):
        scene = bscene.reset()
        over = entry.endswith("!")
        entry = entry.rstrip("!")
        entry, _, skin = entry.partition("@")
        for f in entry.split("+"):
            p = f if os.path.isabs(f) else os.path.join(ROOT, f)
            bpy.ops.import_scene.gltf(filepath=p)
        ntri = sum(sum(len(pp.vertices) - 2 for pp in o.data.polygons) for o in bpy.data.objects if o.type == 'MESH')
        if skin:
            apply_skin(skin)
        if over and a.texdir:
            apply_texdir(a.texdir, [h for h in a.hide.split(",") if h])
        if a.light == "outdoor":
            bscene.outdoor(scene, sun_az=saz, sun_el=sel)
        else:
            bscene.studio(scene, sun_az=saz, sun_el=sel)
        short = "+".join(os.path.basename(f).replace("Tiger_MkIII_", "").replace(".glb", "") for f in entry.split("+"))
        if skin:
            short += " @" + skin
        if over:
            short += " (relief maps)"
        for spec in a.v:
            p = spec.split(":")
            name, az, el = p[0], float(p[1]), float(p[2])
            tg = tuple(float(t) for t in p[3].split(","))
            dist, lens = float(p[4]), float(p[5])
            ps = review.perspective_set(scene, out, "%s_%d" % (a.tag, gi), views=[(name, az, el, tg, dist, lens)],
                                        res=res, samples=a.samples)
            paths += ps
            labels.append("%s  %s  (%d tris)" % (short, name, ntri))
    sh = review.contact_sheet(paths, os.path.join(out, "%s_sheet.jpg" % a.tag), cols=a.cols or max(1, len(a.v)),
                              width=a.width, labels=labels)
    print("wrote", sh)


if __name__ == "__main__":
    main()
