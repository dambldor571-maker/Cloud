"""Procedural PBR material set (Cycles) for the Tiger Mk III master model.

Everything is driven by WORLD-space position so that camouflage, dust and
streaks run continuously across separately built parts.  Fixed noise offsets
make the result reproducible.  The same graphs are baked to image textures
for the GLB exports (see export.py).

Schemes
    "olive"      Poligon house scheme: muted olive with dark-olive / graphite
                 disruptive patches and a graphite nose.
    "prototype"  the all-dark matt finish of Mk III prototype F-ZWDC.
"""
import bpy

SCHEMES = {
    "olive": dict(base=(0.098, 0.105, 0.050), second=(0.040, 0.048, 0.028), third=(0.026, 0.028, 0.027),
                  nose=(0.022, 0.024, 0.024), sight=(0.085, 0.090, 0.050), third_amt=1.0,
                  marking=(0.42, 0.42, 0.38)),
    "prototype": dict(base=(0.030, 0.032, 0.033), second=(0.026, 0.028, 0.029), third=(0.022, 0.023, 0.024),
                      nose=(0.022, 0.023, 0.024), sight=(0.42, 0.36, 0.26), third_amt=0.0,
                      marking=(0.62, 0.62, 0.60)),
    # single-tone NATO green (close to RAL 6031-F9 bronze green), dark anti-glare nose kept
    "nato_olive": dict(base=(0.066, 0.083, 0.046), second=(0.066, 0.083, 0.046), third=(0.066, 0.083, 0.046),
                       nose=(0.022, 0.024, 0.024), sight=(0.066, 0.083, 0.046), third_amt=0.0,
                       marking=(0.42, 0.42, 0.38)),
    # single-tone desert sand (close to RAL 1039-F9 sand beige), dark anti-glare nose kept
    "sand": dict(base=(0.392, 0.287, 0.150), second=(0.392, 0.287, 0.150), third=(0.392, 0.287, 0.150),
                 nose=(0.022, 0.024, 0.024), sight=(0.392, 0.287, 0.150), third_amt=0.0,
                 marking=(0.045, 0.043, 0.040)),
}
DUST = (0.30, 0.25, 0.17)
EARTH = (0.090, 0.070, 0.048)
SOOT = (0.008, 0.008, 0.008)


class G:
    """Tiny node-graph helper."""

    def __init__(self, mat):
        self.mat = mat
        mat.use_nodes = True
        self.nt = mat.node_tree
        self.nodes = self.nt.nodes
        self.links = self.nt.links
        self.bsdf = self.nodes["Principled BSDF"]
        self._geo = None
        self.x = -1400

    def node(self, kind, **props):
        n = self.nodes.new(kind)
        n.location = (self.x, 0)
        self.x += 40
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def link(self, a, b):
        self.links.new(a, b)

    def set(self, sock, val):
        if hasattr(val, "links"):
            self.link(val, sock)
        else:
            sock.default_value = val

    def geo(self):
        if self._geo is None:
            self._geo = self.node("ShaderNodeNewGeometry")
        return self._geo

    def P(self):
        return self.geo().outputs["Position"]

    def N(self):
        return self.geo().outputs["Normal"]

    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        if c is not None:
            self.set(n.inputs[2], c)
        return n.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        if scale is not None:
            self.set(n.inputs["Scale"], scale)
        return n

    def sep(self, v):
        n = self.node("ShaderNodeSeparateXYZ")
        self.set(n.inputs[0], v)
        return n.outputs

    def noise(self, scale=1.0, detail=2.0, rough=0.5, offset=(0, 0, 0), stretch=(1, 1, 1), distortion=0.0,
              vec=None):
        mp = self.node("ShaderNodeMapping")
        self.set(mp.inputs["Vector"], vec if vec is not None else self.P())
        mp.inputs["Location"].default_value = offset
        mp.inputs["Scale"].default_value = stretch
        n = self.node("ShaderNodeTexNoise")
        self.link(mp.outputs[0], n.inputs["Vector"])
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        n.inputs["Distortion"].default_value = distortion
        return n.outputs[0]

    def ramp(self, fac, a, b, c0=0.0, c1=1.0):
        """smooth step of fac between positions a..b mapped to c0..c1."""
        n = self.node("ShaderNodeMapRange", interpolation_type='SMOOTHSTEP')
        self.set(n.inputs["Value"], fac)
        n.inputs["From Min"].default_value = a
        n.inputs["From Max"].default_value = b
        n.inputs["To Min"].default_value = c0
        n.inputs["To Max"].default_value = c1
        return n.outputs[0]

    def mix(self, fac, a, b, blend='MIX'):
        n = self.node("ShaderNodeMix", data_type='RGBA', blend_type=blend)
        n.clamp_factor = True
        self.set(n.inputs[0], fac)
        self.set(n.inputs[6], a if hasattr(a, "links") else (*a, 1.0))
        self.set(n.inputs[7], b if hasattr(b, "links") else (*b, 1.0))
        return n.outputs[2]

    def out(self, color=None, rough=None, metal=None, alpha=None, normal=None, **kw):
        b = self.bsdf
        if color is not None:
            self.set(b.inputs["Base Color"], color if hasattr(color, "links") else (*color, 1.0))
        if rough is not None:
            self.set(b.inputs["Roughness"], rough)
        if metal is not None:
            self.set(b.inputs["Metallic"], metal)
        if alpha is not None:
            self.set(b.inputs["Alpha"], alpha)
        if normal is not None:
            self.link(normal, b.inputs["Normal"])
        for k, v in kw.items():
            self.set(b.inputs[k], v)


def _weather(g, col, rough, dirt=1.0, soot=True, wear=1.0, ao=True):
    """Shared weathering stack: tonal variation, dust on top surfaces, earth
    on the belly, rain streaks, exhaust soot, crevice dirt and edge wear."""
    nz = g.sep(g.N())[2]
    pz = g.sep(g.P())[2]
    # tonal variation (panel-to-panel fading and fine mottling)
    v1 = g.noise(1.3, 2.0, 0.5, (11.3, 4.1, 7.7))
    v2 = g.noise(31.0, 2.0, 0.6, (3.1, 9.4, 1.2))
    k = g.math('ADD', g.math('MULTIPLY', g.math('SUBTRACT', v1, 0.5), 0.26),
               g.math('MULTIPLY', g.math('SUBTRACT', v2, 0.5), 0.14))
    col = g.mix(1.0, col, g.math('ADD', 1.0, k), 'MULTIPLY')
    # rain streaks on steep surfaces
    st = g.noise(1.0, 3.0, 0.65, (5.0, 2.0, 0.0), stretch=(16.0, 16.0, 0.7))
    steep = g.math('SUBTRACT', 1.0, g.math('ABSOLUTE', nz))
    sm = g.math('MULTIPLY', g.ramp(st, 0.52, 0.78), g.math('MULTIPLY', steep, 0.20 * dirt))
    col = g.mix(sm, col, EARTH)
    # dust settling on upward faces
    dn = g.noise(3.2, 3.0, 0.6, (8.8, 1.7, 3.3))
    dm = g.math('MULTIPLY', g.ramp(nz, 0.25, 0.95), g.math('MULTIPLY', g.ramp(dn, 0.25, 0.8), 0.30 * dirt))
    col = g.mix(dm, col, DUST)
    # earth / grime thrown up on the lower fuselage
    en = g.noise(4.5, 3.0, 0.6, (2.2, 6.6, 9.1))
    em = g.math('MULTIPLY', g.ramp(pz, 1.45, 0.55), g.math('MULTIPLY', g.ramp(en, 0.3, 0.85), 0.42 * dirt))
    col = g.mix(em, col, EARTH)
    rough = g.math('ADD', rough, g.math('MULTIPLY', g.math('ADD', dm, em), 0.5))
    if soot:
        # exhaust staining: around the two outlets and trailing aft over the boom
        px, py, _ = g.sep(g.P())
        ay = g.math('SUBTRACT', g.math('ABSOLUTE', py), 0.40)
        dx = g.math('SUBTRACT', px, -2.9)
        dxs = g.math('MULTIPLY', dx, g.ramp(dx, -0.01, 0.01, 0.28, 1.6))      # stretched aft
        dz = g.math('MULTIPLY', g.math('SUBTRACT', pz, 2.62), 1.4)
        d2 = g.math('ADD', g.math('ADD', g.math('MULTIPLY', dxs, dxs), g.math('MULTIPLY', ay, ay)),
                    g.math('MULTIPLY', dz, dz))
        d = g.math('SQRT', d2)
        sn = g.noise(6.0, 3.0, 0.6, (1.0, 2.0, 3.0))
        sm2 = g.math('MULTIPLY', g.ramp(d, 0.95, 0.20), g.ramp(sn, 0.15, 0.75, 0.45, 1.0))
        sm2 = g.math('MULTIPLY', sm2, 0.80)
        col = g.mix(sm2, col, SOOT)
        rough = g.math('ADD', rough, g.math('MULTIPLY', sm2, 0.18))
    if wear > 0:
        # worn / faded paint on exposed edges
        pt = g.geo().outputs["Pointiness"]
        wn = g.noise(45.0, 2.0, 0.6, (4.0, 4.0, 4.0))
        wm = g.math('MULTIPLY', g.ramp(pt, 0.515, 0.60), g.ramp(wn, 0.35, 0.7, 0.2, 1.0))
        wm = g.math('MULTIPLY', wm, 0.55 * wear)
        light = g.mix(1.0, col, (1.9, 1.9, 1.85), 'MULTIPLY')
        col = g.mix(wm, col, light)
        rough = g.math('SUBTRACT', rough, g.math('MULTIPLY', wm, 0.12))
    if ao:
        a = g.node("ShaderNodeAmbientOcclusion", samples=12)
        a.inputs["Distance"].default_value = 0.30
        occ = g.ramp(a.outputs["AO"], 0.35, 1.0, 0.50, 1.0)
        col = g.mix(1.0, col, occ, 'MULTIPLY')
    return col, rough


def _bump(g, scale=260.0, strength=0.04):
    n = g.noise(scale, 2.0, 0.6, (0.3, 0.7, 0.1))
    b = g.node("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = 0.002
    g.link(n, b.inputs["Height"])
    return b.outputs[0]


def paint(name, sc, mult=1.0, rough0=0.60, force=None, wear=1.0, dirt=1.0, soot=True):
    """Camouflaged airframe paint.  mult darkens (panel seams, fasteners)."""
    m = bpy.data.materials.new(name)
    g = G(m)
    if force is not None:
        col = force
    else:
        c1 = g.noise(0.36, 1.0, 0.4, (17.0, 3.0, 9.0), distortion=0.8)
        c2 = g.noise(0.42, 1.0, 0.4, (2.0, 23.0, 5.0), distortion=0.8)
        m1 = g.ramp(c1, 0.510, 0.522)
        m2 = g.math('MULTIPLY', g.ramp(c2, 0.575, 0.587), sc["third_amt"])
        col = g.mix(m1, sc["base"], sc["second"])
        col = g.mix(m2, col, sc["third"])
        # graphite nose cone forward of the nose-bay frame
        px = g.sep(g.P())[0]
        col = g.mix(g.ramp(px, 3.722, 3.738), col, sc["nose"])
    if mult != 1.0:
        col = g.mix(1.0, col, (mult, mult, mult), 'MULTIPLY')
    col, rough = _weather(g, col, rough0, dirt=dirt, soot=soot, wear=wear)
    g.out(color=col, rough=rough, metal=0.0, normal=_bump(g))
    return m


def simple(name, color, rough=0.5, metal=0.0, weather=0.0, var=0.0, bump=None, **kw):
    m = bpy.data.materials.new(name)
    g = G(m)
    col, r = color, rough
    if weather > 0:
        col, r = _weather(g, g.mix(0.0, color, color), rough, dirt=weather, soot=False, wear=weather)
    elif var > 0:
        v = g.noise(18.0, 2.0, 0.6, (6.0, 1.0, 2.0))
        col = g.mix(1.0, color, g.ramp(v, 0.2, 0.8, 1.0 - var, 1.0 + var), 'MULTIPLY')
        a = g.node("ShaderNodeAmbientOcclusion", samples=8)
        a.inputs["Distance"].default_value = 0.15
        col = g.mix(1.0, col, g.ramp(a.outputs["AO"], 0.3, 1.0, 0.45, 1.0), 'MULTIPLY')
    g.out(color=col, rough=r, metal=metal, **kw)
    if bump:
        g.link(_bump(g, *bump), g.bsdf.inputs["Normal"])
    return m


def glass(name, tint=(0.62, 0.72, 0.66), alpha=0.22):
    m = bpy.data.materials.new(name)
    g = G(m)
    # thin tinted glazing: a mostly transparent coat with clear reflections
    tr = g.node("ShaderNodeBsdfTransparent")
    tr.inputs[0].default_value = (*tint, 1)
    gl = g.node("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = 0.03
    fr = g.node("ShaderNodeFresnel")
    fr.inputs["IOR"].default_value = 1.5
    k = g.math('ADD', g.math('MULTIPLY', fr.outputs[0], 0.9), 0.04, clamp=True)
    mx = g.node("ShaderNodeMixShader")
    g.link(k, mx.inputs[0])
    g.link(tr.outputs[0], mx.inputs[1])
    g.link(gl.outputs[0], mx.inputs[2])
    out = g.nodes["Material Output"]
    g.link(mx.outputs[0], out.inputs["Surface"])
    # exporter-facing values on the (disconnected) Principled node
    g.out(color=tint, rough=0.05, metal=0.0, alpha=alpha)
    m["gltf_glass"] = True
    try:
        m.surface_render_method = 'BLENDED'
    except Exception:
        pass
    return m


def screen_mesh(name):
    """Intake FOD screen: woven wire over a dark plenum."""
    m = bpy.data.materials.new(name)
    g = G(m)
    w1 = g.node("ShaderNodeTexWave", wave_type='BANDS', bands_direction='X')
    w2 = g.node("ShaderNodeTexWave", wave_type='BANDS', bands_direction='Z')
    for w in (w1, w2):
        g.link(g.P(), w.inputs["Vector"])
        w.inputs["Scale"].default_value = 38.0
        w.inputs["Distortion"].default_value = 0.0
    wire = g.math('MAXIMUM', g.ramp(w1.outputs[0], 0.72, 0.86), g.ramp(w2.outputs[0], 0.72, 0.86))
    col = g.mix(wire, (0.012, 0.012, 0.012), (0.16, 0.16, 0.15))
    g.out(color=col, rough=g.ramp(wire, 0, 1, 0.9, 0.45), metal=g.math('MULTIPLY', wire, 0.8))
    return m


def blade(name, sc):
    """Composite rotor blade: matt dark skin, metal erosion strip on the
    leading edge is modelled as geometry material 'metal_bare'."""
    return simple(name, (0.024, 0.027, 0.024), rough=0.62, weather=0.22, bump=(180.0, 0.03))


def make(scheme="olive"):
    sc = SCHEMES[scheme]
    M = {}
    M["paint"] = paint("T_paint", sc)
    M["paint_dark"] = paint("T_paint_dark", sc, force=sc["nose"], rough0=0.55)
    M["decal"] = paint("T_decal", sc, mult=0.30, rough0=0.85, wear=0.0)
    M["rivet"] = paint("T_rivet", sc, mult=0.62, rough0=0.5, wear=0.0)
    M["sight"] = paint("T_sight", sc, force=sc["sight"], rough0=0.5, soot=False, dirt=0.5)
    M["missile"] = paint("T_missile", sc, force=(0.075, 0.085, 0.045), rough0=0.5, soot=False, dirt=0.5)
    M["blade"] = blade("T_blade", sc)
    M["glass"] = glass("T_glass")
    M["screen"] = screen_mesh("T_screen")
    M["rubber"] = simple("T_rubber", (0.018, 0.018, 0.018), 0.85, weather=0.9, bump=(90.0, 0.08))
    M["seal"] = simple("T_seal", (0.012, 0.012, 0.012), 0.8)
    M["metal"] = simple("T_metal", (0.20, 0.20, 0.20), 0.42, 0.9, var=0.25)
    M["metal_dark"] = simple("T_metal_dark", (0.045, 0.045, 0.048), 0.48, 0.85, var=0.30)
    M["metal_bare"] = simple("T_metal_bare", (0.52, 0.52, 0.50), 0.30, 1.0, var=0.15)
    M["exhaust"] = simple("T_exhaust", (0.030, 0.024, 0.020), 0.62, 0.7, var=0.5)
    M["optic"] = simple("T_optic", (0.010, 0.016, 0.030), 0.06, 0.0, **{"Coat Weight": 1.0})
    M["display"] = simple("T_display", (0.006, 0.020, 0.014), 0.10, 0.0, **{"Coat Weight": 1.0})
    M["interior"] = simple("T_interior", (0.022, 0.023, 0.024), 0.75, var=0.25)
    M["fabric"] = simple("T_fabric", (0.060, 0.065, 0.040), 0.95, var=0.3, bump=(400.0, 0.1))
    M["suit"] = simple("T_suit", (0.075, 0.085, 0.050), 0.95, var=0.3, bump=(400.0, 0.1))
    M["glove"] = simple("T_glove", (0.030, 0.030, 0.026), 0.9)
    M["helmet"] = simple("T_helmet", (0.060, 0.066, 0.058), 0.38, var=0.1)
    M["red"] = simple("T_red", (0.45, 0.012, 0.010), 0.18, **{"Coat Weight": 1.0})
    M["green"] = simple("T_green", (0.012, 0.32, 0.10), 0.18, **{"Coat Weight": 1.0})
    M["white"] = simple("T_white", (0.70, 0.70, 0.66), 0.25, **{"Coat Weight": 1.0})
    M["light"] = simple("T_light", (0.55, 0.60, 0.42), 0.22, **{"Coat Weight": 1.0})
    M["yellow"] = simple("T_yellow", (0.55, 0.36, 0.02), 0.55, var=0.15)
    M["orange"] = simple("T_orange", (0.72, 0.13, 0.012), 0.45)
    M["marking"] = simple("T_marking", sc["marking"], 0.6, var=0.12)
    return M
