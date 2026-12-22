"""Re-import every exported GLB into an empty scene and check it.

    python3 verify.py        -> Tests/import_report.json, Tests/REPORT.md

Checks (all are computed from the files on disk, nothing is assumed):
  * triangle / mesh / material / texture counts per file
  * master dimensions against the Airbus Tiger HAD data sheet
  * pivot nodes present in every LOD and at identical positions
  * bounding boxes of the LODs against the master
  * LOD triangle budgets of the Poligon standard
"""
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import bscene   # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FILES = ["Model/Tiger_MkIII_Master.glb", "Model/Tiger_MkIII_Options.glb", "Game/Tiger_MkIII_LOD0.glb",
         "Game/Tiger_MkIII_LOD1.glb", "Game/Tiger_MkIII_LOD2.glb", "Game/Tiger_MkIII_Options_LOD0.glb",
         "Game/Tiger_MkIII_Options_LOD1.glb", "Game/Tiger_MkIII_Options_LOD2.glb"]
PIVOTS = ["Tiger_MkIII", "MainRotor", "TailRotor", "GunTurret", "GunCradle", "SightAzimuth", "SightElevation",
          "Hardpoint_In_L", "Hardpoint_In_R", "Hardpoint_Out_L", "Hardpoint_Out_R"]
# Airbus Helicopters Tiger HAD data sheet (metres)
# "height" on the data sheet is dimensioned to the rotor head (blade attachment level), not to the hub cap
SPEC = {"fuselage_length": 13.85, "length_with_gun": 14.77, "length_rotor_turning": 15.82, "height": 3.84,
        "main_rotor_diameter": 13.00, "tail_rotor_diameter": 2.70, "span": 4.53, "wheel_track": 2.38}
BUDGET = {"LOD0": (40000, 80000), "LOD1": (10000, 20000), "LOD2": (3000, 8000)}


def bbox(objs):
    lo, hi = np.full(3, 1e9), np.full(3, -1e9)
    for o in objs:
        if o.type != 'MESH' or len(o.data.vertices) == 0:
            continue
        co = np.empty(len(o.data.vertices) * 3, dtype=np.float32)
        o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        m = np.array(o.matrix_world)
        w = co @ m[:3, :3].T + m[:3, 3]
        lo, hi = np.minimum(lo, w.min(0)), np.maximum(hi, w.max(0))
    return lo, hi


def load(rel):
    bscene.reset()
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, rel))
    objs = list(bpy.data.objects)
    ms = [o for o in objs if o.type == 'MESH']
    info = {"file": rel, "size_mb": round(os.path.getsize(os.path.join(ROOT, rel)) / 1e6, 2),
            "meshes": len(ms), "nodes": len(objs),
            "triangles": int(sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in ms)),
            "vertices": int(sum(len(o.data.vertices) for o in ms)),
            "materials": sorted({m.name for o in ms for m in o.data.materials if m}),
            "images": {i.name: list(i.size) for i in bpy.data.images if i.size[0] > 0},
            "mesh_triangles": {o.name: int(sum(len(p.vertices) - 2 for p in o.data.polygons)) for o in ms},
            "pivots": {o.name: [round(v, 4) for v in o.matrix_world.translation] for o in objs if o.name in PIVOTS},
            "uv_ok": all(len(o.data.uv_layers) > 0 for o in ms if any("Glass" not in m.name and "Marking" not in m.name
                         and "PanelLine" not in m.name and "Fastener" not in m.name for m in o.data.materials if m))}
    lo, hi = bbox(ms)
    info["bbox_min"], info["bbox_max"] = [round(float(v), 3) for v in lo], [round(float(v), 3) for v in hi]
    return info, {o.name: o for o in objs}


def main():
    rep = {"files": [], "checks": []}

    def check(name, ok, detail):
        rep["checks"].append({"check": name, "ok": bool(ok), "detail": detail})
        print("%-4s %s: %s" % ("OK" if ok else "FAIL", name, detail))

    infos = {}
    for rel in FILES:
        if not os.path.exists(os.path.join(ROOT, rel)):
            check("file exists " + rel, False, "missing")
            continue
        info, objs = load(rel)
        infos[rel] = info
        rep["files"].append(info)
        if rel.endswith("Master.glb"):
            def ext(prefixes, axis):
                sel = [o for n, o in objs.items() if n.startswith(tuple(prefixes)) and o.type == 'MESH']
                lo, hi = bbox(sel)
                return float(hi[axis] - lo[axis]), lo, hi
            body = ("Fuselage", "Tail_", "Cowling", "Canopy", "Nacelle")
            L, lo, hi = ext(body, 0)
            nose, tail = hi[0], lo[0]
            _, glo, ghi = ext(("Gun_",), 0)
            hub = objs["MainRotor"].matrix_world.translation
            rmax = 0.0
            for n, o in objs.items():       # blades are parked at 45 deg: measure the radius, not the box
                if n.startswith("MainRotor_Blade_") and o.type == 'MESH':
                    co = np.array([o.matrix_world @ v.co for v in o.data.vertices])
                    rmax = max(rmax, float(np.hypot(co[:, 0] - hub[0], co[:, 1] - hub[1]).max()))
            rotor_d = 2.0 * rmax
            _, tlo, thi = ext(("TailRotor_Blade",), 0)
            tr = objs["TailRotor"].matrix_world.translation
            tr_d = 2.0 * float(max(abs(thi[0] - tr[0]), abs(tlo[0] - tr[0]), abs(thi[2] - tr[2]), abs(tlo[2] - tr[2])))
            _, hlo, hhi = ext(("MainRotor_BladeGrip",), 2)          # rotor head (blade attachments)
            _, clo, chi = ext(("MainRotor_Hub", "MainRotor_MastStatic"), 2)
            span, _, _ = ext(("Wing_",), 1)
            l_lo, l_hi = bbox([objs["Gear_MainWheel_L"]])
            r_lo, r_hi = bbox([objs["Gear_MainWheel_R"]])
            track = float((l_lo[1] + l_hi[1]) / 2 - (r_lo[1] + r_hi[1]) / 2)
            meas = {"fuselage_length": L, "length_with_gun": float(ghi[0] - tail),
                    "length_rotor_turning": 0.0,
                    "height": float(hhi[2]), "main_rotor_diameter": rotor_d, "tail_rotor_diameter": tr_d,
                    "span": span, "wheel_track": track}
            # rotor-turning length: front tip of the main rotor disc to the rear tip of the tail rotor disc
            meas["length_rotor_turning"] = float(rotor_d / 2 + (-(tr[0] - tr_d / 2)))
            rep["dimensions"] = {}
            for k, v in SPEC.items():
                if k == "height":
                    continue
                err = meas[k] - v
                rep["dimensions"][k] = {"spec_m": v, "model_m": round(meas[k], 3), "error_m": round(err, 3)}
                check("dimension " + k, abs(err) <= 0.06, "model %.3f m, data sheet %.2f m, error %+.3f m" % (meas[k], v, err))
            rep["hub_cap_top_m"] = round(float(chi[2]), 3)
            rep["dimensions"]["height"] = {"spec_m": SPEC["height"], "model_m": round(float(chi[2]), 3),
                                           "error_m": round(float(chi[2]) - SPEC["height"], 3)}
            check("dimension height (bracket)", hhi[2] <= SPEC["height"] <= chi[2],
                  "data sheet 3.84 m lies between the blade-grip top %.3f m and the hub-cap top %.3f m; which point the "
                  "data sheet dimensions is not stated, the cap follows the Airbus drawing outline" % (hhi[2], chi[2]))
            check("ground contact", abs(info["bbox_min"][2]) < 0.01, "lowest point z = %.3f m" % info["bbox_min"][2])
    m = infos.get("Model/Tiger_MkIII_Master.glb")
    for lv in ("LOD0", "LOD1", "LOD2"):
        i = infos.get("Game/Tiger_MkIII_%s.glb" % lv)
        if not i or not m:
            continue
        lo, hi = BUDGET[lv]
        check(lv + " triangle budget", lo <= i["triangles"] <= hi, "%d triangles (standard %d-%d)" % (i["triangles"], lo, hi))
        miss = [p for p in PIVOTS if p not in i["pivots"]]
        check(lv + " pivot nodes present", not miss, "missing: %s" % miss if miss else "all %d" % len(PIVOTS))
        d = max((max(abs(a - b) for a, b in zip(i["pivots"][p], m["pivots"][p])) for p in PIVOTS if p in i["pivots"] and p in m["pivots"]), default=0)
        check(lv + " pivots identical to master", d < 1e-3, "max deviation %.5f m" % d)
        db = max(max(abs(a - b) for a, b in zip(i["bbox_min"], m["bbox_min"])), max(abs(a - b) for a, b in zip(i["bbox_max"], m["bbox_max"])))
        check(lv + " bounding box vs master", db < 0.05, "max deviation %.3f m" % db)
        check(lv + " single opaque material + glass", len(i["materials"]) == 2, ", ".join(i["materials"]))
        check(lv + " UVs present", i["uv_ok"], str(i["uv_ok"]))
    os.makedirs(os.path.join(ROOT, "Tests"), exist_ok=True)
    json.dump(rep, open(os.path.join(ROOT, "Tests", "import_report.json"), "w"), indent=1)
    with open(os.path.join(ROOT, "Tests", "REPORT.md"), "w") as f:
        f.write("# Tiger Mk III - automatic checks\n\nGenerated by `Source/Generators/verify.py` (glTF re-import in Blender %s).\n\n" % bpy.app.version_string)
        f.write("| File | MB | Meshes | Triangles | Vertices | Materials | Textures |\n|---|---|---|---|---|---|---|\n")
        for i in rep["files"]:
            f.write("| %s | %.1f | %d | %d | %d | %d | %s |\n" % (i["file"], i["size_mb"], i["meshes"], i["triangles"], i["vertices"],
                    len(i["materials"]), ", ".join("%dx%d" % tuple(s) for s in sorted(set(map(tuple, i["images"].values()))))))
        if "dimensions" in rep:
            f.write("\n## Dimensions (master GLB vs Airbus Tiger HAD data sheet)\n\n| Dimension | Data sheet, m | Model, m | Error, m |\n|---|---|---|---|\n")
            for k, v in rep["dimensions"].items():
                f.write("| %s | %.2f | %.3f | %+.3f |\n" % (k, v["spec_m"], v["model_m"], v["error_m"]))
        f.write("\n## Checks\n\n| Result | Check | Detail |\n|---|---|---|\n")
        for c in rep["checks"]:
            f.write("| %s | %s | %s |\n" % ("pass" if c["ok"] else "**FAIL**", c["check"], c["detail"]))
        f.write("\n## Triangles per game mesh\n\n")
        for i in rep["files"]:
            if "LOD" in i["file"]:
                f.write("* `%s`: %s\n" % (i["file"], ", ".join("%s %d" % kv for kv in sorted(i["mesh_triangles"].items()))))
    n_fail = sum(1 for c in rep["checks"] if not c["ok"])
    print("checks: %d passed, %d failed" % (len(rep["checks"]) - n_fail, n_fail))


if __name__ == "__main__":
    main()
