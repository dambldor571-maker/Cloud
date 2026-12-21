"""Material library.  clay=True gives neutral study materials (geometry
checks); clay=False builds the procedural PBR set (see materials_pbr.py)."""
import bpy

CLAY = {
    "paint": (0.50, 0.52, 0.48), "paint_dark": (0.20, 0.21, 0.20), "glass": (0.25, 0.32, 0.36),
    "rubber": (0.10, 0.10, 0.10), "metal": (0.36, 0.37, 0.38), "metal_dark": (0.18, 0.18, 0.19),
    "metal_bare": (0.62, 0.62, 0.60), "optic": (0.05, 0.08, 0.12), "interior": (0.22, 0.23, 0.22),
    "screen": (0.30, 0.31, 0.29), "blade": (0.26, 0.28, 0.26), "exhaust": (0.14, 0.13, 0.12),
    "seal": (0.07, 0.07, 0.07), "sight": (0.46, 0.42, 0.34), "red": (0.6, 0.1, 0.08),
    "yellow": (0.75, 0.6, 0.1), "white": (0.8, 0.8, 0.78), "fabric": (0.24, 0.26, 0.2),
    "light": (0.85, 0.85, 0.8), "missile": (0.33, 0.36, 0.30), "orange": (0.85, 0.32, 0.08),
    "green": (0.1, 0.55, 0.2), "display": (0.03, 0.06, 0.05), "helmet": (0.30, 0.32, 0.28), "suit": (0.27, 0.29, 0.22),
    "glove": (0.16, 0.16, 0.14), "decal": (0.12, 0.13, 0.12), "rivet": (0.30, 0.31, 0.29), "marking": (0.82, 0.82, 0.80),
}


def make(clay=True, scheme="olive"):
    if not clay:
        import materials_pbr
        return materials_pbr.make(scheme)
    mats = {}
    for name, col in CLAY.items():
        m = bpy.data.materials.new("T_" + name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*col, 1)
        b.inputs["Roughness"].default_value = 0.55
        if name == "glass":
            b.inputs["Roughness"].default_value = 0.08
            b.inputs["Alpha"].default_value = 0.35
            try:
                m.surface_render_method = 'BLENDED'
            except Exception:
                pass
        mats[name] = m
    return mats
