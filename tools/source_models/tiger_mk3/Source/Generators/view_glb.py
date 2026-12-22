"""Render one or more exported GLB files (re-imported into an empty scene)
with the same cameras, for Master / LOD comparison sheets.

    python3 view_glb.py --tag cmp --glb A.glb[+B.glb] --glb C.glb --v "name:az:el:tx,ty,tz:dist:lens" ...
Each --glb entry is rendered as its own row; '+' loads several files together.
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="glb")
    ap.add_argument("--glb", action="append", default=[])
    ap.add_argument("--v", action="append", default=[])
    ap.add_argument("--res", default="1000x640")
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--sun", default="-55,42")
    ap.add_argument("--light", default="outdoor")
    ap.add_argument("--width", type=int, default=2000)
    ap.add_argument("--out", default="Stages")
    a = ap.parse_args()
    res = tuple(int(t) for t in a.res.split("x"))
    out = os.path.join(ROOT, "Renders", a.out)
    os.makedirs(out, exist_ok=True)
    saz, sel = [float(t) for t in a.sun.split(",")]
    paths, labels = [], []
    for gi, entry in enumerate(a.glb):
        scene = bscene.reset()
        for f in entry.split("+"):
            p = f if os.path.isabs(f) else os.path.join(ROOT, f)
            bpy.ops.import_scene.gltf(filepath=p)
        ntri = sum(sum(len(pp.vertices) - 2 for pp in o.data.polygons) for o in bpy.data.objects if o.type == 'MESH')
        if a.light == "outdoor":
            bscene.outdoor(scene, sun_az=saz, sun_el=sel)
        else:
            bscene.studio(scene, sun_az=saz, sun_el=sel)
        short = "+".join(os.path.basename(f).replace("Tiger_MkIII_", "").replace(".glb", "") for f in entry.split("+"))
        for spec in a.v:
            p = spec.split(":")
            name, az, el = p[0], float(p[1]), float(p[2])
            tg = tuple(float(t) for t in p[3].split(","))
            dist, lens = float(p[4]), float(p[5])
            ps = review.perspective_set(scene, out, "%s_%d" % (a.tag, gi), views=[(name, az, el, tg, dist, lens)],
                                        res=res, samples=a.samples)
            paths += ps
            labels.append("%s  %s  (%d tris)" % (short, name, ntri))
    sh = review.contact_sheet(paths, os.path.join(out, "%s_sheet.jpg" % a.tag), cols=max(1, len(a.v)),
                              width=a.width, labels=labels)
    print("wrote", sh)


if __name__ == "__main__":
    main()
