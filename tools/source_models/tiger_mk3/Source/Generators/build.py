"""Assemble the Tiger Mk III master model.

    python3 build.py [--clay] [--review side,top,front,persp] [--tag NAME] [--save]

Each part module returns meshkit meshes; this file owns the object
hierarchy, pivots and materials.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
import bscene
import meshkit as mk

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def build(clay=True, only=None, scheme="olive"):
    import assembly
    scene = bscene.reset()
    return scene, assembly.assemble(scene, clay=clay, only=only, scheme=scheme)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clay", action="store_true")
    ap.add_argument("--review", default="")
    ap.add_argument("--tag", default="wip")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--ppm", type=int, default=100)
    ap.add_argument("--scheme", default="olive")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
    t0 = time.time()
    scene, info = build(clay=a.clay, only=[s for s in a.only.split(",") if s] or None, scheme=a.scheme)
    print("built in %.1fs; tris=%d objects=%d" % (time.time() - t0, info["tris"], info["objects"]))
    out = os.path.join(ROOT, "Renders", "Stages")
    if a.review:
        import review
        bscene.studio(scene)
        bscene.setup_cycles(scene, a.samples)
        kinds = a.review.split(",")
        for k in kinds:
            if k in ("side", "top", "front"):
                p = review.overlay(scene, k, os.path.join(out, "%s_ov_%s.png" % (a.tag, k)), ppm=a.ppm)
                print("wrote", p)
        if "persp" in kinds:
            ps = review.perspective_set(scene, out, a.tag, samples=a.samples)
            sh = review.contact_sheet(ps, os.path.join(out, "%s_sheet.jpg" % a.tag), cols=2, width=1600)
            print("wrote", sh)
    if a.save:
        p = os.path.join(ROOT, "Model", "Tiger_MkIII_Master.blend")
        bpy.ops.wm.save_as_mainfile(filepath=p, compress=True)
        print("saved", p)


if __name__ == "__main__":
    main()
