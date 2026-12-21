"""Custom close-up renders, optionally next to a reference photo.

    python3 shot.py --tag NAME --v "name:az:el:tx,ty,tz:dist:lens[:photo.jpg]" [--v ...]
            [--clay] [--res 900x600] [--samples 24] [--only ...]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bscene
import build as B
import review
from PIL import Image


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="shot")
    ap.add_argument("--v", action="append", default=[])
    ap.add_argument("--clay", action="store_true")
    ap.add_argument("--res", default="900x600")
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--only", default="")
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--sun", default="-50,48")
    ap.add_argument("--hide", default="")
    ap.add_argument("--scheme", default="olive")
    ap.add_argument("--light", default="studio")
    ap.add_argument("--show", default="")
    a = ap.parse_args()
    scene, info = B.build(clay=a.clay, only=[s for s in a.only.split(",") if s] or None, scheme=a.scheme)
    print("tris=%d objects=%d" % (info["tris"], info["objects"]))
    saz, sel = [float(t) for t in a.sun.split(",")]
    if a.light == "outdoor":
        bscene.outdoor(scene, sun_az=saz, sun_el=sel)
    else:
        bscene.studio(scene, sun_az=saz, sun_el=sel)
    import bpy
    for o in bpy.data.objects:
        if a.hide and any(o.name.startswith(h) for h in a.hide.split(",")):
            o.hide_render = True
        if a.show and any(o.name.startswith(h) for h in a.show.split(",")):
            o.hide_render = False
    res = tuple(int(t) for t in a.res.split("x"))
    out = os.path.join(B.ROOT, "Renders", "Stages")
    paths, labels = [], []
    for spec in a.v:
        p = spec.split(":")
        name, az, el = p[0], float(p[1]), float(p[2])
        tg = tuple(float(t) for t in p[3].split(","))
        dist, lens = float(p[4]), float(p[5])
        ps = review.perspective_set(scene, out, a.tag, views=[(name, az, el, tg, dist, lens)],
                                    res=res, samples=a.samples)
        paths += ps
        labels.append(name)
        if len(p) > 6 and p[6]:
            paths.append(p[6])
            labels.append("ref")
    sh = review.contact_sheet(paths, os.path.join(out, "%s_sheet.jpg" % a.tag), cols=a.cols,
                              width=a.width, labels=labels)
    print("wrote", sh)


if __name__ == "__main__":
    main()
