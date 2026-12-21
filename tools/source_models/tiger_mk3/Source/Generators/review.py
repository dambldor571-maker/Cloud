"""Control renders: orthographic overlays on the Airbus three-view and
perspective studio views.  Used after every modelling stage."""
import math
import os
import numpy as np
import bpy
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw, ImageFilter
import bscene

REF_DIR = os.environ.get("TIGER_REF", "/tmp/claude-0/s/909309897616/scratchpad/ref/draw")
S_DRAW = 177.22                      # px per metre in the 700-dpi crops
DRAW = {                             # file, x0 px, baseline px
    "side": ("side.png", 1182.0, 918.0),
    "top": ("top.png", 1212.0, 526.5),
    "front": ("front.png", 483.5, 868.0),
}
REGION = {                           # horizontal range, vertical range (metres, image axes)
    "side": ((-9.5, 6.1), (-0.15, 5.35)),
    "top": ((-9.5, 6.1), (-2.6, 2.6)),
    "front": ((-2.6, 2.6), (-0.15, 4.5)),
}


def _hide_helpers(hide=True):
    for o in bpy.data.objects:
        if o.name.startswith("_"):
            o.hide_render = hide


def ortho(scene, view, path, ppm=100, samples=12):
    (h0, h1), (v0, v1) = REGION[view]
    w_m, h_m = h1 - h0, v1 - v0
    cam = scene.camera or bscene.camera(scene)
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = max(w_m, h_m)
    cam.data.clip_start = 0.1
    cam.data.clip_end = 200
    hc, vc = (h0 + h1) / 2, (v0 + v1) / 2
    if view == "side":          # camera on +Y, nose (+X) to the left
        cam.matrix_world = Matrix(((-1, 0, 0, hc), (0, 0, 1, 60), (0, 1, 0, vc), (0, 0, 0, 1)))
    elif view == "top":         # looking down, nose left, starboard up
        cam.matrix_world = Matrix(((-1, 0, 0, hc), (0, -1, 0, -vc), (0, 0, 1, 60), (0, 0, 0, 1)))
    else:                       # front: camera on +X, port (+Y) to the right
        cam.matrix_world = Matrix(((0, 0, 1, 60), (1, 0, 0, hc), (0, 1, 0, vc), (0, 0, 0, 1)))
    r = scene.render
    old = (r.resolution_x, r.resolution_y, r.film_transparent, scene.cycles.samples)
    r.resolution_x, r.resolution_y = int(round(w_m * ppm)), int(round(h_m * ppm))
    r.film_transparent = True
    scene.cycles.samples = samples
    _hide_helpers(True)
    bscene.render(scene, path)
    _hide_helpers(False)
    r.resolution_x, r.resolution_y, r.film_transparent, scene.cycles.samples = old
    return path


def _drawing_crop(view, ppm):
    fn, x0, base = DRAW[view]
    im = Image.open(os.path.join(REF_DIR, fn)).convert("RGB")
    (h0, h1), (v0, v1) = REGION[view]
    if view in ("side", "top"):
        l, rr = x0 - h1 * S_DRAW, x0 - h0 * S_DRAW       # +x is to the left
    else:
        l, rr = x0 + h0 * S_DRAW, x0 + h1 * S_DRAW
    if view == "top":
        t, b = base + v0 * S_DRAW, base + v1 * S_DRAW    # image row = base + y_port
        # camera 'up' is starboard: rows run from -v1.. ; handled by symmetric range
    else:
        t, b = base - v1 * S_DRAW, base - v0 * S_DRAW
    W, H = int(round((h1 - h0) * ppm)), int(round((v1 - v0) * ppm))
    big = Image.new("RGB", (int(rr - l) + 1, int(b - t) + 1), (255, 255, 255))
    big.paste(im, (int(round(-l)), int(round(-t))))
    return big.resize((W, H), Image.LANCZOS)


def overlay(scene, view, out, ppm=100, samples=12):
    tmp = out.replace(".png", "_raw.png")
    ortho(scene, view, tmp, ppm, samples)
    ren = Image.open(tmp).convert("RGBA")
    drw = _drawing_crop(view, ppm).convert("RGBA")
    if drw.size != ren.size:
        drw = drw.resize(ren.size)
    a = np.array(ren)[..., 3].astype(np.float32) / 255.0
    mask = Image.fromarray((a > 0.5).astype(np.uint8) * 255)
    edge = mask.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    # 1) drawing with the model silhouette (red) and a faint blue fill
    base = np.array(drw).astype(np.float32)
    base[..., :3] = base[..., :3] * 0.75 + 255 * 0.25
    fill = (a > 0.5)[..., None] * np.array([40, 90, 255, 0], np.float32)
    base[..., :3] = np.where((a > 0.5)[..., None], base[..., :3] * 0.72 + fill[..., :3] * 0.28, base[..., :3])
    e = np.array(edge) > 0
    base[e, :3] = (255, 0, 0)
    top = Image.fromarray(base.astype(np.uint8), "RGBA").convert("RGB")
    # 2) shaded model with the drawing's dark lines on top
    bg = Image.new("RGBA", ren.size, (235, 235, 235, 255))
    shaded = Image.alpha_composite(bg, ren).convert("RGB")
    d = np.array(drw.convert("L"))
    sh = np.array(shaded).astype(np.float32)
    lines = d < 90
    sh[lines] = sh[lines] * 0.35 + np.array([0, 0, 160], np.float32) * 0.65
    bottom = Image.fromarray(sh.astype(np.uint8))
    sheet = Image.new("RGB", (ren.size[0], ren.size[1] * 2 + 6), (0, 0, 0))
    sheet.paste(top, (0, 0))
    sheet.paste(bottom, (0, ren.size[1] + 6))
    sheet.save(out)
    os.remove(tmp)
    return out


def perspective_set(scene, outdir, prefix, views=None, res=(1100, 700), samples=40,
                    target=(-1.6, 0.0, 2.0), dist=42.0, lens=85.0):
    """Studio views. views: list of (name, azimuth, elevation[, target, dist])."""
    views = views or [("front34", 35, 12), ("rear34", 145, 14), ("side", 90, 4),
                      ("top55", 60, 55)]
    cam = scene.camera or bscene.camera(scene)
    bscene.setup_cycles(scene, samples, res)
    paths = []
    for v in views:
        name, az, el = v[0], v[1], v[2]
        tg = v[3] if len(v) > 3 else target
        ds = v[4] if len(v) > 4 else dist
        ln = v[5] if len(v) > 5 else lens
        eye = bscene.orbit_eye(tg, ds, az, el)
        bscene.look_at(cam, eye, tg, lens=ln)
        p = os.path.join(outdir, "%s_%s.png" % (prefix, name))
        bscene.render(scene, p)
        paths.append(p)
    return paths


def contact_sheet(paths, out, cols=2, width=1000, labels=None):
    ims = [Image.open(p).convert("RGB") for p in paths]
    cw = width // cols
    th = []
    for im in ims:
        h = int(im.height * cw / im.width)
        th.append(im.resize((cw, h), Image.LANCZOS))
    rows = (len(th) + cols - 1) // cols
    rh = max(t.height for t in th)
    sheet = Image.new("RGB", (cw * cols, rh * rows), (30, 30, 30))
    dr = ImageDraw.Draw(sheet)
    for i, t in enumerate(th):
        x, y = (i % cols) * cw, (i // cols) * rh
        sheet.paste(t, (x, y))
        if labels:
            dr.text((x + 6, y + 4), labels[i], fill=(255, 255, 0))
    sheet.save(out, quality=88)
    return out
