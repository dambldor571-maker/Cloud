"""Animation clearance test on the master: sweep every pivot through its
range and look for triangle intersections between the moving group and the
rest of the aircraft (BVH overlap).  Contacts that already exist in the rest
pose (parts seated into each other on purpose) are reported separately from
contacts that appear only while moving.

    python3 check_motion.py   -> Tests/motion_report.json
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(__file__))
import build as B   # noqa: E402

scene, info = B.build(clay=True)
OB = bpy.data.objects
MESH = [o for o in OB if o.type == 'MESH' and not o.name.startswith(("_", "Decal_")) and not o.hide_render]


def world_tris(o):
    me = o.data
    me.calc_loop_triangles()
    m = np.array(o.matrix_world)
    co = np.array([v.co for v in me.vertices]) @ m[:3, :3].T + m[:3, 3]
    return co, [tuple(t.vertices) for t in me.loop_triangles]


def tree(objs):
    vs, fs, owner, off = [], [], [], 0
    for o in objs:
        co, tr = world_tris(o)
        vs.append(co)
        fs += [(a + off, b + off, c + off) for a, b, c in tr]
        owner += [o.name] * len(tr)
        off += len(co)
    return BVHTree.FromPolygons(np.concatenate(vs).tolist(), fs, epsilon=0.0), owner


def descendants(e):
    out = []
    for c in e.children:
        out.append(c)
        out += descendants(c)
    return out


def sweep(name, pivots, poses, apply):
    moving = [o for p in pivots for o in descendants(OB[p]) if o in MESH]
    moving = list(dict.fromkeys(moving))
    static = [o for o in MESH if o not in moving]
    st, st_owner = tree(static)

    def contacts():
        bpy.context.view_layer.update()
        mt, mo = tree(moving)
        hit = {}
        for i, j in mt.overlap(st):
            hit[(mo[i], st_owner[j])] = hit.get((mo[i], st_owner[j]), 0) + 1
        return hit
    saved = [(OB[p], OB[p].rotation_euler.copy()) for p in pivots]
    rest = contacts()
    new, worst = {}, 0
    for pose in poses:
        apply(pose)
        for k, n in contacts().items():
            if k not in rest:
                e = new.setdefault("%s x %s" % k, {"poses": 0, "max_tri_pairs": 0, "first_pose": list(pose)})
                e["poses"] += 1
                e["max_tri_pairs"] = max(e["max_tri_pairs"], n)
        worst += 1
    for o, r in saved:
        o.rotation_euler = r
    bpy.context.view_layer.update()
    res = {"moving": [o.name for o in moving], "poses_tested": len(poses),
           "rest_pose_contacts": sorted("%s x %s" % k for k in rest), "new_contacts_while_moving": new}
    print("%-12s %4d poses | seated at rest: %d pairs | new contacts: %s" % (
        name, len(poses), len(rest), {k: v["poses"] for k, v in new.items()} or "none"))
    return res


rep = {}
mr, tr = OB["MainRotor"], OB["TailRotor"]
rep["MainRotor"] = sweep("MainRotor", ["MainRotor"], [(a,) for a in range(0, 360, 3)],
                         lambda p: setattr(mr, "rotation_euler", (0, 0, math.radians(p[0]))))
rep["TailRotor"] = sweep("TailRotor", ["TailRotor"], [(a,) for a in range(0, 120, 3)],
                         lambda p: setattr(tr, "rotation_euler", (0, math.radians(p[0]), 0)))
gt, gc = OB["GunTurret"], OB["GunCradle"]


def gun(p):
    gt.rotation_euler = (0, 0, math.radians(p[0]))
    gc.rotation_euler = (0, -math.radians(p[1]), 0)


rep["Gun"] = sweep("Gun", ["GunTurret"], [(az, el) for az in range(-90, 91, 10) for el in (-20, -15, -10, -5, 4, 12, 20, 28)], gun)
sa, se = OB["SightAzimuth"], OB["SightElevation"]


def sight(p):
    sa.rotation_euler = (0, 0, math.radians(p[0]))
    se.rotation_euler = (0, -math.radians(p[1]), 0)


rep["Sight"] = sweep("Sight", ["SightAzimuth"], [(az, el) for az in range(0, 360, 15) for el in (-30, -15, 0, 15, 30)], sight)
json.dump(rep, open(os.path.join(B.ROOT, "Tests", "motion_report.json"), "w"), indent=1)
