"""Stage 9c — external equipment and small details seated on the real skin
(antennas, probes, lights, wipers, vents, dispensers, handles, wire cutter,
static wicks, tail-rotor shaft cover) plus the optional flight-test nose boom
of prototype F-ZWDC.

Positions were read from the Airbus three-view and photographs.  Items whose
exact place or shape could not be confirmed are marked (R) = reconstructed.
"""
import math
import numpy as np
import meshkit as mk
import bscene
from surf import Surface, place, basis


# ------------------------------------------------------------ primitives --
def blade_antenna(h=0.22, c0=0.20, c1=0.09, t=0.014, sweep=0.10, mat="paint"):
    """Swept blade antenna; local frame x forward, z out of the skin."""
    prof = np.array([(c0 / 2, 0.0), (-c0 / 2, 0.0), (-c0 / 2 - sweep + (c0 - c1) / 2, h),
                     (-c0 / 2 - sweep + (c0 - c1) / 2 + c1, h)])
    prof = mk.fillet_poly(prof, [0, 0, 0.02, 0.03], 3)
    m = mk.extrude(prof, t, "xz", (0, 0, 0), bevel=t * 0.4, mat=mat)
    m.merge(mk.box((c0 + 0.03, t + 0.03, 0.008), (0, 0, 0.004), bevel=0.003, mat=mat))
    return m


def probe(length=0.20, stand=0.055, mat="metal_dark"):
    """Pitot probe: swept strut + forward tube."""
    m = mk.Mesh()
    strut = np.array([(0.03, 0.0), (-0.05, 0.0), (-0.01, stand + 0.008), (0.035, stand + 0.008)])
    m.merge(mk.extrude(strut, 0.012, "xz", (0, 0, 0), bevel=0.004, mat=mat))
    m.merge(mk.lathe([(0.009, -0.02), (0.009, length * 0.6), (0.006, length * 0.62), (0.006, length),
                      (0.003, length + 0.006)], 10, "x", (0.0, 0, stand), "metal_bare", cap_start=True,
                     cap_end=True))
    m.merge(mk.box((0.09, 0.03, 0.005), (-0.01, 0, 0.0025), bevel=0.002, mat="paint"))
    return m


def lamp(r=0.03, h=0.03, mat="red", base=True):
    m = mk.Mesh()
    if base:
        m.merge(mk.lathe([(r * 1.25, 0), (r * 1.25, h * 0.25), (r * 1.05, h * 0.3)], 14, "z", (0, 0, 0), "metal_dark"))
    m.merge(mk.sphere(r, 14, 6, (0, 0, h * 0.28), mat, squash=(1, 1, h / r), lat0=0.0))
    return m


def mesh_vent(w=0.19, h=0.28, depth=0.014):
    """Rectangular cooling-air opening covered with wire mesh, in a raised frame."""
    m = mk.Mesh()
    m.merge(mk.box((w, h, 0.004), (0, 0, 0.003), mat="screen"))
    fr = 0.018
    for sx in (-1, 1):
        m.merge(mk.box((fr, h + fr, depth), (sx * w / 2, 0, depth / 2), bevel=0.004, mat="paint"))
    for sy in (-1, 1):
        m.merge(mk.box((w + fr, fr, depth), (0, sy * h / 2, depth / 2), bevel=0.004, mat="paint"))
    return m


def louvre_panel(w=0.20, h=0.30, n=6, depth=0.012):
    """Louvred vent: frame + dark recess + slats.  Local x = width, y = height."""
    m = mk.Mesh()
    m.merge(mk.box((w, h, 0.004), (0, 0, 0.002), mat="exhaust"))
    fr = 0.014
    for sx in (-1, 1):
        m.merge(mk.box((fr, h + fr, depth), (sx * w / 2, 0, depth / 2), bevel=0.003, mat="paint"))
    for sy in (-1, 1):
        m.merge(mk.box((w + fr, fr, depth), (0, sy * h / 2, depth / 2), bevel=0.003, mat="paint"))
    for k in range(n):
        y = -h / 2 + (k + 0.5) * h / n
        s = mk.box((w - 0.004, h / n * 0.62, 0.004), (0, 0, 0), mat="paint")
        s.rotate((1, 0, 0), math.radians(-38))
        s.translate((0, y, depth * 0.55))
        m.merge(s)
    return m


def handle(l=0.14, stand=0.035, r=0.006, mat="metal_dark"):
    path = mk.smooth_path([(-l / 2, 0, 0), (-l / 2 + 0.01, 0, stand * 0.8), (-l / 2 + 0.03, 0, stand),
                           (l / 2 - 0.03, 0, stand), (l / 2 - 0.01, 0, stand * 0.8), (l / 2, 0, 0)], 16)
    m = mk.tube(path, r, 8, mat=mat)
    for sx in (-1, 1):
        m.merge(mk.cylinder(r * 2.0, 0.004, 10, "z", (sx * l / 2, 0, 0), mat))
    return m


def wick(l=0.16):
    m = mk.tube([(0, 0, 0), (-l, 0, 0)], 0.003, 5, mat="metal_dark")
    m.merge(mk.cylinder(0.007, 0.03, 6, "x", (-0.03, 0, 0), "metal_dark"))
    return m


def dispenser():
    """SAPHIR-M type chaff/flare dispenser: housing + magazine face (R)."""
    m = mk.Mesh()
    m.merge(mk.box((0.30, 0.20, 0.16), (0, 0, 0.08), bevel=0.02, mat="paint"))
    m.merge(mk.box((0.26, 0.16, 0.012), (0, 0, 0.166), bevel=0.004, mat="metal_dark"))
    for i in range(6):
        for j in range(3):
            m.merge(mk.cylinder(0.014, 0.004, 8, "z", (-0.10 + i * 0.04, -0.04 + j * 0.04, 0.172), "exhaust"))
    return m


def wiper(length=0.46):
    """Wiper: spindle, arm and blade in a local frame (x along the arm)."""
    m = mk.Mesh()
    m.merge(mk.cylinder(0.016, 0.03, 10, "z", (0, 0, 0), "metal_dark"))
    m.merge(mk.box((length, 0.014, 0.008), (length / 2, 0, 0.028), bevel=0.002, mat="metal_dark"))
    m.merge(mk.box((length * 0.75, 0.008, 0.016), (length * 0.6, 0.02, 0.012), bevel=0.002, mat="rubber"))
    m.merge(mk.box((0.03, 0.03, 0.01), (length * 0.6, 0.012, 0.024), mat="metal_dark"))
    return m


def test_boom():
    """Orange flight-test air-data rig of prototype F-ZWDC (R): a tripod on
    the nose carrying a short boom with pitch / yaw vanes."""
    import p_fuselage as pf
    m = mk.Mesh()
    apex = np.array([4.50, 0.0, 2.02])
    tip = np.array([4.98, 0.0, 2.06])
    feet = [(4.10, 0.17), (4.10, -0.17), (4.66, 0.0)]
    for (fx, fy) in feet:
        fz = pf.ZT(fx) - 0.03
        m.merge(mk.tube([(fx, fy, fz), tuple(apex)], 0.012, 8, mat="orange"))
        m.merge(mk.cylinder(0.028, 0.02, 10, "z", (fx, fy, fz), "orange"))
    m.merge(mk.tube([(4.10, 0.17, pf.ZT(4.1) + 0.12), (4.10, -0.17, pf.ZT(4.1) + 0.12)], 0.009, 8, mat="orange"))
    m.merge(mk.tube([tuple(apex + (-0.12, 0, -0.02)), tuple(tip)], [0.018, 0.012], 10, mat="orange"))
    m.merge(mk.lathe([(0.012, 0.0), (0.017, 0.02), (0.017, 0.12), (0.005, 0.17), (0.002, 0.20)], 10, "x",
                     tuple(tip), "metal_bare", cap_end=True))
    v1 = mk.box((0.06, 0.004, 0.05), tuple(tip + (0.06, 0, 0.04)), mat="red")
    v2 = mk.box((0.06, 0.05, 0.004), tuple(tip + (0.06, 0.04, 0)), mat="red")
    m.merge(v1)
    m.merge(v2)
    # small GPS reference antenna on the cross tube
    m.merge(mk.cylinder(0.02, 0.05, 10, "z", (4.10, 0.0, pf.ZT(4.1) + 0.125), "white"))
    return m


def shaft_cover(top_fn):
    """Tail-rotor drive shaft cover running along the top of the boom."""
    xs = np.arange(-4.16, -6.62, -0.12)
    rings = []
    for x in xs:
        z = top_fn(x)
        hw = 0.085 if x < -4.3 else 0.085 * (-4.16 - x + 0.02) / 0.16
        hh = 0.055 if x < -4.3 else 0.055 * (-4.16 - x + 0.02) / 0.16
        a = np.linspace(0, math.pi, 9)
        rings.append(np.stack([np.full(9, x), hw * np.cos(a), z - 0.012 + hh * np.sin(a) + 0.0], 1))
    return mk.loft(rings, closed=False, mat="paint").orient_toward((0, 0, 1))


# ----------------------------------------------------------------- build --
def add(obj, root, mats, coll):
    S = Surface(exclude=("Canopy_Glass", "MainRotor", "TailRotor", "Store", "Crew", "Cockpit", "Pylon",
                         "Gear", "Gun", "Sight", "Hardpoint"))
    eq = mk.Mesh()        # painted / metal equipment (static)
    lights = mk.Mesh()
    miss = []

    def side(msh, x, z, sd, hint=(1, 0, 0), lift=0.0, into=eq):
        h = S.side(x, z, sd)
        if h is None:
            miss.append(("side", x, z))
            return
        p, n = h
        into.merge(place(msh, p + n * lift, n, hint))

    def top(msh, x, y, hint=(1, 0, 0), lift=0.0, into=eq):
        h = S.top(x, y)
        if h is None:
            miss.append(("top", x, y))
            return
        p, n = h
        into.merge(place(msh, p + n * lift, n, hint))

    def bottom(msh, x, y, hint=(1, 0, 0), lift=0.0, into=eq):
        h = S.bottom(x, y)
        if h is None:
            miss.append(("bottom", x, y))
            return
        p, n = h
        into.merge(place(msh, p + n * lift, n, hint))

    for sd in (1, -1):
        # pitot probes under the front cockpit corner
        side(probe(), 3.50, 1.40, sd)
        # laser / radar warning windows on the nose cheeks and aft shroud (R)
        for (x, z, w, h) in ((4.50, 1.37, 0.07, 0.05), (4.16, 1.615, 0.06, 0.045)):   # clear of the nose bay hatch
            s = mk.box((w + 0.02, h + 0.02, 0.012), (0, 0, 0.006), bevel=0.004, mat="paint")
            s.merge(mk.box((w, h, 0.004), (0, 0, 0.0135), mat="optic"))
            side(s, x, z, sd)
        for (x, z) in ((-3.35, 2.18), (-7.05, 2.05)):
            s = mk.box((0.10, 0.08, 0.04), (0, 0, 0.02), bevel=0.012, mat="paint")
            s.merge(mk.cylinder(0.026, 0.006, 12, "z", (0, 0, 0.04), "optic"))
            side(s, x, z, sd)
        # doghouse vent, shroud side vents (louvred)
        side(mesh_vent(0.19, 0.28), -0.44, 3.26, sd)          # gearbox-bay cooling intake (photographs)
        side(louvre_panel(0.22, 0.14, 4), -2.42, 2.28, sd)
        side(louvre_panel(0.20, 0.12, 4), -3.02, 2.14, sd)
        side(louvre_panel(0.24, 0.15, 4), -6.02, 1.72, sd)      # intermediate gearbox vents at the fin base
        # tail-boom gills
        for k in range(3):
            g = mk.box((0.022, 0.11, 0.012), (0, 0, 0.004), bevel=0.003, mat="exhaust")
            side(g, -6.14 - k * 0.055, 1.63, sd)
        # countermeasure dispensers low on the boom flanks
        d = dispenser()
        h = S.side(-3.45, 1.02, sd)
        if h is not None:
            p, n = h
            n2 = n + np.array([0, 0, -0.55])
            eq.merge(place(d, p - n * 0.02, n2, (1, 0, 0)))
        # formation light strips (R)
        for (x, z, l) in ((2.95, 1.27, 0.30), (-5.57, 1.39, 0.22)):          # boom strip aft of the hand hold (photo)
            s = mk.box((l, 0.035, 0.005), (0, 0, 0.0025), bevel=0.002, mat="light")
            side(s, x, z, sd, into=lights)
        # boarding grab handles and door handles
        side(handle(0.15), 2.20, 2.16, sd, hint=(0, 0, 1))
        side(handle(0.15), 0.60, 2.55, sd, hint=(0, 0, 1))
        side(handle(0.12, 0.02), 2.52, 1.535, sd)
        side(handle(0.12, 0.02), 1.60, 2.005, sd)
        # kick-in step bars
        for (x, z) in ((2.68, 0.97), (1.67, 1.10)):
            st = mk.box((0.16, 0.05, 0.02), (0, 0, 0.01), bevel=0.004, mat="metal_dark")
            side(st, x, z, sd)
        # static wicks on the end-plate trailing edges
        for z in (1.42, 2.12):
            eq.merge(place(wick(), (-7.57 - (z - 1.26) * 0.80 + 0.012, sd * 1.20, z), (0, sd, 0), (1, 0, 0)))
    # wing-tip navigation lights
    lights.merge(place(lamp(0.028, 0.03, "red"), (0.30, 2.262, 1.60), (0.2, 1, 0.1)))
    lights.merge(place(lamp(0.028, 0.03, "green"), (0.30, -2.262, 1.60), (0.2, -1, 0.1)))
    # anti-collision beacons, tail light
    top(lamp(0.045, 0.06, "red"), -8.32, 0.0, into=lights)
    bottom(lamp(0.04, 0.05, "red"), -4.70, 0.0, into=lights)
    h = S.cast((-12.0, 0.0, 3.30), (1, 0, 0))
    if h is not None:
        lights.merge(place(lamp(0.022, 0.025, "white"), h[0], (-1, 0, 0), (0, 0, 1)))
    else:
        miss.append(("tail light",))
    # landing / search light under the nose
    ll = mk.lathe([(0.075, 0.0), (0.075, 0.03), (0.062, 0.045)], 20, "z", (0, 0, 0), "metal_dark")
    ll.merge(mk.sphere(0.062, 16, 5, (0, 0, 0.03), "light", squash=(1, 1, 0.35), lat0=0.0))
    bottom(ll, 2.70, 0.0, into=lights)
    # antennas: belly blades, dorsal blade, GPS / satcom patches, IFF
    bottom(blade_antenna(0.20, 0.22, 0.10), -0.55, 0.0)
    bottom(blade_antenna(0.16, 0.14, 0.14, sweep=0.0), -2.55, 0.0)
    bottom(blade_antenna(0.24, 0.24, 0.10), -5.35, 0.0)
    top(blade_antenna(0.26, 0.24, 0.10), -5.55, 0.0, lift=0.03)
    top(blade_antenna(0.10, 0.10, 0.06, sweep=0.03), 3.98, 0.0)
    top(blade_antenna(0.10, 0.10, 0.06, sweep=0.03), -1.78, 0.0)
    # GNSS patch antenna: painted like the airframe (no white dome is seen on the photographs)
    gps = mk.lathe([(0.055, 0.0), (0.055, 0.012), (0.045, 0.022), (0.0001, 0.026)], 16, "z", (0, 0, 0), "paint")
    top(gps, -1.95, 0.12)
    sat = mk.lathe([(0.15, 0.0), (0.15, 0.02), (0.13, 0.045), (0.07, 0.06), (0.0001, 0.062)], 24, "z",
                   (0, 0, 0), "paint")              # Mk III satcom patch antenna (R)
    top(sat, -3.62, 0.0)
    # doppler / radar-altimeter plates under the cabin
    for x in (-1.45, -1.80):
        bottom(mk.box((0.22, 0.16, 0.012), (0, 0, 0.006), bevel=0.004, mat="paint_dark"), x, 0.0)
    # wipers on both windscreens (seated on the frames)
    for (x, z, ang) in ((3.57, 1.925, 52), (2.215, 2.02, 86)):
        w = wiper(0.44 if x > 3 else 0.40)
        w.rotate((0, 1, 0), -math.radians(ang))
        w.translate((x, 0.0, z))
        eq.merge(w)
    # lower wire cutter behind the gun turret
    import p_sight
    h = S.bottom(3.52, 0.0)
    if h is not None:
        zb = h[0][2]
        cut = p_sight.wire_cutter((3.52, 0, zb + 0.01), (3.74, 0, zb - 0.40))
        eq.merge(cut)
    # tail-rotor drive-shaft cover
    import p_fuselage as pf
    eq.merge(shaft_cover(lambda x: pf.ZT(x)))
    # brake hoses on the main legs
    import p_gear
    for sd in (1, -1):
        up = np.array(p_gear.UPPER_PIVOT) * (1, sd, 1)
        ax = np.array(p_gear.MAIN_AXLE) * (1, sd, 1)
        mid = up * 0.45 + ax * 0.55 + np.array([0.06, sd * 0.03, 0.02])
        path = mk.smooth_path([up + (0.0, sd * 0.03, -0.12), mid, ax + (0.05, -sd * 0.11, 0.07)], 16)
        eq.merge(mk.tube(path, 0.007, 6, mat="rubber"))

    obj(eq, "Details_Equipment", sharp_deg=35)
    obj(lights, "Details_Lights", sharp_deg=40)
    # optional prototype flight-test boom (hidden by default)
    ft = bscene.collection("Tiger_FlightTest")
    o = obj(test_boom(), "FlightTest_NoseBoom", sharp_deg=35)
    for c in list(o.users_collection):
        c.objects.unlink(o)
    ft.objects.link(o)
    o.hide_render = True
    o.hide_viewport = True
    if miss:
        print("details: no surface for", miss)
