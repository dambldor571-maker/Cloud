"""Object hierarchy of the master model (names, parents, pivots)."""
import bpy
import numpy as np
import bscene
import meshkit as mk


def tri_count():
    n = 0
    for o in bpy.data.objects:
        if o.type == 'MESH' and not o.name.startswith("_") and not o.hide_render:
            n += sum(len(p.vertices) - 2 for p in o.data.polygons)
    return n


def assemble(scene, clay=True, only=None, scheme="olive"):
    import materials
    mats = materials.make(clay=clay, scheme=scheme)
    root = bscene.empty("Tiger_MkIII", (0, 0, 0))
    coll = bscene.collection("Tiger")
    made = []

    def want(name):
        return only is None or name in only

    def obj(msh, name, parent=root, origin=None, **kw):
        o = bscene.to_object(msh, name, mats, parent=parent, coll=coll, origin=origin, **kw)
        made.append(o)
        return o

    if want("hull"):
        import p_fuselage
        obj(p_fuselage.build_hull(), "Fuselage_Hull", sharp_deg=28)

    for extra in ("p_canopy", "p_interior", "p_cowling", "p_tail", "p_wings", "p_rotor", "p_gear",
                  "p_gun", "p_sight", "p_stores", "p_details", "p_decals"):
        key = extra[2:]
        if not want(key):
            continue
        try:
            mod = __import__(extra)
        except ImportError:
            continue
        mod.add(obj, root, mats, coll)

    return {"tris": tri_count(), "objects": len(made), "root": root}
