"""Fast viewport-style pictures (Blender Workbench, a few seconds per frame) for reviews.

Objects are drawn with flat object colours: skin grey, seams black, markers red."""
import os

import bpy

import bscene
import review

GREY = (0.62, 0.64, 0.60, 1.0)


def setup(scene, res=(1000, 640)):
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    sh = scene.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'OBJECT'
    sh.show_cavity = True
    sh.cavity_type = 'BOTH'
    sh.show_object_outline = False
    sh.show_shadows = False
    scene.display.render_aa = '8'
    if scene.world is None:
        scene.world = bpy.data.worlds.new("w")
    scene.world.color = (0.80, 0.82, 0.84)
    for o in scene.objects:
        if o.type != 'MESH':
            continue
        if o.name.startswith("Decal_PanelLines") or o.name.startswith("Decal_Fasteners"):
            o.color = (0.02, 0.02, 0.02, 1.0)
        elif o.name.startswith("Decal_"):
            o.color = (0.75, 0.75, 0.70, 1.0)
        elif o.name.startswith("_mark"):
            o.color = (1.0, 0.05, 0.02, 1.0)
        elif "Glass" in o.name:
            o.color = (0.35, 0.45, 0.50, 1.0)
        else:
            o.color = GREY


def shots(scene, views, outdir, tag, res=(1000, 640), cols=2, width=2000):
    """views: (name, az, el, target, dist, lens).  Returns the path of the contact sheet."""
    setup(scene, res)
    cam = bscene.camera(scene)
    paths, labels = [], []
    os.makedirs(outdir, exist_ok=True)
    for name, az, el, tg, dist, lens in views:
        bscene.look_at(cam, bscene.orbit_eye(tg, dist, az, el), tg, lens=lens)
        p = os.path.join(outdir, "%s_%s.png" % (tag, name))
        scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
        labels.append(name)
    return review.contact_sheet(paths, os.path.join(outdir, "%s_sheet.jpg" % tag), cols=cols, width=width, labels=labels)
