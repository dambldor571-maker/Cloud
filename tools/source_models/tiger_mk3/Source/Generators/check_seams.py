"""Find seams that end in mid-panel ("dangling" ends).

A seam end is accepted when it
  * closes its own loop,
  * meets another seam (within TOL),
  * or runs into another part (within PART_TOL of a second object).
Everything else is reported and marked red in viewport pictures.

    python3 check_seams.py [--tag NAME] [--no-shots]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.spatial import cKDTree

import build as B
import bscene
import meshkit as mk
import p_decals
import viewport

TOL = 0.004          # seam-to-seam (ends are joined exactly)
PART_TOL = 0.04      # seam end to a neighbouring part

VIEWS = [("port_fwd", 60, 12, (2.2, 0.0, 1.6), 9.0, 60), ("port_mid", 90, 10, (-1.2, 0.0, 2.0), 9.0, 60),
         ("port_aft", 110, 12, (-5.2, 0.0, 1.9), 9.5, 60), ("stbd_mid", -90, 10, (-1.2, 0.0, 2.0), 9.0, 60),
         ("top", 0.1, 89, (-1.5, 0.0, 2.0), 17.0, 60), ("belly", 0.1, -80, (-0.5, 0.0, 1.0), 15.0, 60)]


def audit():
    D = p_decals.LAST
    runs = [s["P"] for s in D.seams]
    allp = np.vstack(runs)
    rid = np.concatenate([np.full(len(r), i) for i, r in enumerate(runs)])
    loc = np.concatenate([np.arange(len(r)) for r in runs])
    kd = cKDTree(allp)
    trees = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in bpy.data.objects:
        if o.type != 'MESH' or o.name.startswith(("_", "Decal_")) or o.hide_render:
            continue
        mw = o.matrix_world
        vs = [mw @ v.co for v in o.data.vertices]
        ps = [tuple(p.vertices) for p in o.data.polygons]
        if ps:
            trees.append((o.name, BVHTree.FromPolygons(vs, ps)))
    out, stats = [], dict(runs=len(runs), closed=0, ends=0, at_seam=0, at_part=0, dangling=0)
    stats["at_edge"] = 0
    for i, r in enumerate(runs):
        if len(r) > 3 and np.linalg.norm(r[0] - r[-1]) < 0.015:
            stats["closed"] += 1
            continue
        for k, (e, inner) in enumerate(((r[0], r[min(3, len(r) - 1)]), (r[-1], r[max(-4, -len(r))]))):
            stats["ends"] += 1
            if D.seams[i].get("end", ["", ""])[-k] == "edge":      # runs out at a sharp edge of its part
                stats["at_edge"] += 1
                continue
            near = False
            for j in kd.query_ball_point(e, 0.03):
                if rid[j] == i:
                    continue
                if p_decals._closest_on_poly(runs[rid[j]], loc[j], e)[1] < TOL:
                    near = True
                    break
            if near:
                stats["at_seam"] += 1
                continue
            ds = []
            for nm, t in trees:
                h = t.find_nearest(Vector(e), 0.2)
                if h[0] is not None:
                    ds.append((h[3], nm))
            ds.sort()
            if len(ds) > 1 and ds[1][0] < PART_TOL:
                stats["at_part"] += 1
                continue
            gap = kd.query(e, k=40)
            g = [float(d) for d, j in zip(*gap) if rid[j] != i]
            stats["dangling"] += 1
            out.append(dict(pos=[round(float(v), 3) for v in e], on=ds[0][1] if ds else "?",
                            nearest_seam_m=round(min(g), 3) if g else None, run=i,
                            status=D.seams[i].get("end", ["", ""])[-k] + ":" + str(D.seams[i].get("who", {}).get(-k, "")), part_m=round(ds[1][0], 3) if len(ds) > 1 else None))
    return out, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="seams")
    ap.add_argument("--no-shots", action="store_true")
    ap.add_argument("--out", default="Stages")
    ap.add_argument("--views", default="", help="name,az,el,tx,ty,tz,dist,lens;...")
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--mark", type=float, default=0.05)
    a = ap.parse_args()
    scene, info = B.build(clay=True)
    dang, stats = audit()
    rep = dict(stats=stats, dangling=sorted(dang, key=lambda d: -d["pos"][0]))
    p = os.path.join(B.ROOT, "Tests", "seams_report.json")
    json.dump(rep, open(p, "w"), indent=1)
    print("seams:", json.dumps(stats))
    by = {}
    for d in dang:
        by[d["on"]] = by.get(d["on"], 0) + 1
    print("dangling by part:", json.dumps(by))
    for d in rep["dangling"]:
        print("  x=%6.2f y=%6.2f z=%5.2f  on %-20s seam %s m, part %s m, status '%s'" %
              (*d["pos"], d["on"], d["nearest_seam_m"], d["part_m"], d["status"]))
    if a.no_shots:
        return
    m = mk.Mesh()
    for d in dang:
        m.merge(mk.box((a.mark,) * 3, tuple(d["pos"]), mat="marking"))
    if dang:
        me = bpy.data.meshes.new("_mark")
        me.from_pydata([tuple(v) for v in m.v], [], [tuple(f) for f in m.f])
        ob = bpy.data.objects.new("_mark", me)
        scene.collection.objects.link(ob)
    for o in bpy.data.objects:
        if o.name.startswith(("Store_", "FlightTest", "MainRotor_Blade")):
            o.hide_render = True
    views = VIEWS
    if a.views:
        views = []
        for s in a.views.split(";"):
            f = s.split(",")
            views.append((f[0], float(f[1]), float(f[2]), tuple(float(v) for v in f[3:6]), float(f[6]), float(f[7])))
    sh = viewport.shots(scene, views, os.path.join(B.ROOT, "Renders", a.out), a.tag, cols=a.cols, width=2000)
    print("wrote", sh)


if __name__ == "__main__":
    main()
