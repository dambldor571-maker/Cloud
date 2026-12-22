"""Stages 6-7 — main rotor (4-blade hingeless, 13.0 m) and tail rotor
(3-blade, 2.70 m, starboard side of the fin).

Rotation sense: counter-clockwise seen from above (advancing blade to
starboard) — read off photographs (blade-root cut-outs are on the trailing
edge); not documented in the sources used, see Documentation.
"""
import math
import numpy as np
import meshkit as mk
from meshkit import Curve

HUB = np.array([0.0, 0.0, 3.715])       # blade plane at the mast axis
R_TIP = 6.4913                           # span station of the tip; its aft corner then sweeps the 13.00 m disc
CHORD = 0.50
STATIC_DROOP = 0.24                      # tip sag at rest (m)
TIP_START = 5.92                         # swept / anhedral tip begins here (0.58 m, ~1.15 chords)
TIP_CHORD = 0.36                         # tip chord as a fraction of the blade chord
TIP_ANHEDRAL = 0.11                      # extra drop of the tip from the anhedral bend (m)
ROTATION = "cw"                          # main rotor seen from above: clockwise (see REFERENCES.md, blade tips)
TR_TIP_BAND = False                      # yellow tail-rotor tip bands: not present on the photographed aircraft

TR_HUB = np.array([-8.03, -0.335, 3.02])
TR_R = 1.35
TR_CHORD = 0.215


# ------------------------------------------------------------ main blade --
def blade_mesh(droop=STATIC_DROOP, twist_deg=-8.0):
    """One main-rotor blade along local +X, leading edge towards +Y."""
    secs = []
    # flex-beam / neck: slim elliptical section
    neck_r = [0.40, 0.55, 0.80, 1.05]
    for r in neck_r:
        secs.append(("neck", r))
    st = [1.22, 1.34, 1.46, 1.58, 1.70] + list(np.linspace(1.9, 5.7, 20)) + \
         list(np.linspace(TIP_START - 0.10, R_TIP - 0.06, 14)) + [R_TIP - 0.035, R_TIP - 0.018, R_TIP - 0.007, R_TIP]
    for r in st:
        secs.append(("foil", r))
    rings = []
    n = 16
    for kind, r in secs:
        z = -droop * (max(r - 0.4, 0) / (R_TIP - 0.4)) ** 2.0
        tt = min(max((r - TIP_START) / (R_TIP - TIP_START), 0.0), 1.0)
        z -= TIP_ANHEDRAL * tt ** 2          # anhedral: the tip curves down (edge-on photos of F-BIF, F-ZWDC)
        tw = math.radians(twist_deg) * (r - 1.6) / (R_TIP - 1.6) if r > 1.6 else 0.0
        if kind == "neck":
            p = mk.superellipse(0.105, 0.040, 2 * n, e=2.4)
            # match the airfoil point order: TE(top) -> LE -> TE(bottom); TE = -y
            p = np.roll(p[::-1], 0, axis=0)
            th = np.linspace(math.pi, -math.pi, 2 * n, endpoint=False)
            p = np.stack([0.105 * np.sign(np.cos(th)) * np.abs(np.cos(th)) ** 0.83,
                          0.040 * np.sign(np.sin(th)) * np.abs(np.sin(th)) ** 0.83], 1)
            # p[:,0] chordwise (+ = LE), p[:,1] thickness
            ch, thk = p[:, 0] - 0.0, p[:, 1]
            # neck centred slightly ahead of the pitch axis
            ch = ch + 0.02
        else:
            # chord law: root transition and parabolic tip
            c = CHORD
            le_off = 0.25 * CHORD          # LE ahead of the pitch axis
            if r < 1.70:
                t = mk.smoothstep(1.10, 1.70, r)
                c = 0.21 + (CHORD - 0.21) * t
                le_off = 0.125 + (0.25 * CHORD - 0.125) * t * 0.0 + 0.0
                le_off = 0.125
            if r > TIP_START:
                # swept tip: the trailing edge stays straight, the leading edge runs back to a
                # short tip chord (planform from below: Air Legend 2025 and F-ZWDC photos)
                te = le_off - CHORD
                c = CHORD * (1 - (1 - TIP_CHORD) * tt ** 1.35)
                if r > R_TIP - 0.06:         # rounded tip corners
                    u = (r - (R_TIP - 0.06)) / 0.06
                    sh = math.sqrt(max(1 - 0.80 * u * u, 0.0))
                    te += c * (1 - sh) * 0.35
                    c *= sh
                le_off = te + c
            tc = 0.12 if r < 4.0 else 0.12 - 0.03 * (r - 4.0) / 2.5
            if r < 1.70:
                tc = 0.36 - (0.36 - 0.12) * mk.smoothstep(1.10, 1.70, r)
            if r > TIP_START:
                tc *= 1 - 0.30 * tt
            if r > R_TIP - 0.06:
                tc *= max(0.45, 1 - 0.55 * (r - (R_TIP - 0.06)) / 0.06)
            pf = mk.naca4(t=tc, m=0.0, n=n + 1, te_thick=0.004 / c)   # 2n+1 pts, x: 0=LE..1=TE
            pf = pf[:-1] if len(pf) > 2 * n else pf
            ch = le_off - pf[:, 0] * c
            thk = pf[:, 1] * c
        ct, sn = math.cos(tw), math.sin(tw)
        y = ch * ct - thk * sn
        zz = ch * sn + thk * ct
        rings.append(np.stack([np.full(len(y), r), y, z + zz], 1))
    k = min(len(r_) for r_ in rings)
    rings = [mk.resample_closed(r_, 2 * n) if len(r_) != 2 * n else r_ for r_ in rings]
    m = mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="blade")
    return m


def blade_extras():
    """Blade cuff / grip hardware near the root and the erosion strip marking."""
    m = mk.Mesh()
    # grip sleeve with two through bolts
    m.merge(mk.box((0.26, 0.24, 0.085), (0.47, 0.02, 0.0), bevel=0.012, mat="metal_dark"))
    for bx in (0.40, 0.54):
        m.merge(mk.cylinder(0.022, 0.12, 10, "z", (bx, 0.02, -0.06), "metal"))
    # pitch horn on the leading-edge side with rod end
    m.merge(mk.box((0.10, 0.20, 0.035), (0.42, 0.21, -0.01), bevel=0.008, mat="metal_dark"))
    m.merge(mk.cylinder(0.02, 0.05, 10, "z", (0.42, 0.30, -0.035), "metal"))
    # lead-lag damper stub (visible elastomeric block)
    m.merge(mk.cylinder(0.05, 0.16, 14, "x", (0.62, -0.10, -0.0), "rubber", bevel=0.01))
    return m


def hub_mesh():
    """Rotating hub: mast, star plates, swashplate, scissors, rotor-head cap."""
    m = mk.Mesh()
    z0 = 0.0
    # mast and hub barrel
    m.merge(mk.lathe([(0.105, -0.30), (0.105, -0.12), (0.17, -0.10), (0.19, -0.07), (0.19, 0.07),
                      (0.15, 0.10), (0.10, 0.12), (0.10, 0.20)], 28, "z", (0, 0, 0), "metal_dark"))
    # two four-arm star plates (upper and lower)
    for zc, th in ((0.052, 0.030), (-0.052, 0.030)):
        pts = []
        for i in range(4):
            a = math.pi / 2 * i
            for da, rr in ((-0.42, 0.20), (-0.20, 0.36), (-0.115, 0.60), (0.115, 0.60),
                           (0.20, 0.36), (0.42, 0.20)):
                pts.append((rr * math.cos(a + da), rr * math.sin(a + da)))
        ring = mk.fillet_poly(pts, 0.035, 3)
        m.merge(mk.extrude(ring, th, "xy", (0, 0, zc), bevel=0.006, mat="metal_dark"))
    # swashplate (rotating ring) with four pitch links
    zs = -0.215
    m.merge(mk.lathe([(0.16, zs - 0.03), (0.30, zs - 0.03), (0.32, zs - 0.012), (0.32, zs + 0.012),
                      (0.30, zs + 0.03), (0.16, zs + 0.03)], 32, "z", (0, 0, 0), "metal"))
    for i in range(4):
        a = math.pi / 2 * i + math.atan2(0.30, 0.42)
        top = np.array([0.42 * math.cos(math.pi / 2 * i) - 0.30 * math.sin(math.pi / 2 * i),
                        0.42 * math.sin(math.pi / 2 * i) + 0.30 * math.cos(math.pi / 2 * i), -0.045])
        bot = np.array([0.29 * math.cos(a), 0.29 * math.sin(a), zs + 0.02])
        m.merge(mk.tube([bot, top], 0.013, 8, mat="metal"))
        m.merge(mk.sphere(0.024, 10, 6, bot, "metal_dark"))
        m.merge(mk.sphere(0.024, 10, 6, top, "metal_dark"))
    # scissors link
    m.merge(mk.tube([(0.14, -0.10, zs), (0.25, -0.16, zs + 0.10), (0.14, -0.10, -0.06)], 0.014, 8, mat="metal_dark"))
    # rotor-head cap ("beanie") on four standoffs
    cap = [(0.0, 0.215), (0.20, 0.212), (0.40, 0.196), (0.52, 0.168), (0.575, 0.135), (0.585, 0.112),
           (0.565, 0.096), (0.42, 0.092), (0.10, 0.092), (0.0, 0.092)]
    m.merge(mk.lathe([(max(r, 1e-4), h) for r, h in cap], 48, "z", (0, 0, 0), "paint"))
    m.merge(mk.cylinder(0.07, 0.10, 16, "z", (0, 0, 0.0), "metal_dark"))
    for i in range(4):
        a = math.pi / 4 + math.pi / 2 * i
        m.merge(mk.cylinder(0.014, 0.10, 8, "z", (0.20 * math.cos(a), 0.20 * math.sin(a), 0.0), "metal"))
    return m


def static_mast():
    """Non-rotating part: mast fairing collar and stationary swashplate with actuators."""
    m = mk.Mesh()
    m.merge(mk.lathe([(0.36, 3.555), (0.345, 3.60), (0.22, 3.625), (0.13, 3.63), (0.13, 3.44)],
                     32, "z", (0, 0, 0), "paint"))
    zs = HUB[2] - 0.265
    m.merge(mk.lathe([(0.15, zs - 0.02), (0.27, zs - 0.02), (0.27, zs + 0.012), (0.15, zs + 0.012)],
                     28, "z", (0, 0, 0), "metal_dark"))
    for a in (math.radians(40), math.radians(160), math.radians(280)):
        b = np.array([0.24 * math.cos(a), 0.24 * math.sin(a), 3.56])
        t = np.array([0.24 * math.cos(a), 0.24 * math.sin(a), zs - 0.02])
        m.merge(mk.tube([b, t], 0.022, 10, mat="metal"))
    return m


# ------------------------------------------------------------ tail rotor --
def tr_blade():
    """One tail-rotor blade along local +Z (rotor axis = Y)."""
    secs = []
    for r in [0.20, 0.27, 0.33, 0.40, 0.55, 0.8, 1.05, 1.25, 1.29, 1.315, 1.333, 1.344, 1.35]:
        c = TR_CHORD
        tc = 0.12
        if r < 0.40:
            t = mk.smoothstep(0.20, 0.40, r)
            c = 0.085 + (TR_CHORD - 0.085) * t
            tc = 0.55 - 0.43 * t
        if r > 1.29:                    # square tip, rounded corners (photos of F-BIF)
            t = (r - 1.29) / 0.06
            c = TR_CHORD * math.sqrt(max(1 - 0.72 * t * t, 0.0))
            tc = 0.12 * (1 - 0.35 * t)
        tw = math.radians(8.0 - 9.0 * (r - 0.2) / 1.15)
        cdir = np.array([math.cos(tw), -math.sin(tw), 0.0])      # LE towards -x (blade up moves aft)
        secs.append(dict(le=(-0.30 * c * math.cos(tw), 0.30 * c * math.sin(tw), r), chord=c,
                         thick=tc * c, cdir=cdir, tdir=(0, 1, 0)))
    return mk.airfoil_loft(secs, n=12, mat="blade", te_thick=0.004)


def tr_tip_band():
    """Contrasting marking near the blade tip (thin sleeve)."""
    secs = []
    for r in (1.16, 1.26):
        c = TR_CHORD * 1.012
        secs.append(dict(le=(-0.30 * c - 0.001, 0.0, r), chord=c + 0.002, thick=0.125 * c,
                         cdir=(1, 0, 0), tdir=(0, 1, 0)))
    return mk.airfoil_loft(secs, n=12, mat="yellow", cap=False, te_thick=0.006)


def tr_hub():
    m = mk.Mesh()
    # output shaft from the gearbox, hub, pitch spider and links
    m.merge(mk.lathe([(0.055, 0.30), (0.055, 0.06), (0.11, 0.05), (0.125, 0.02), (0.125, -0.05),
                      (0.09, -0.075), (0.05, -0.085), (0.035, -0.16), (0.0001, -0.165)], 20, "z",
                     (0, 0, 0), "metal_dark"))
    m.v = m.v[:, [0, 2, 1]]            # lathe axis -> Y
    m.flip()
    for i in range(3):
        a = math.tau / 3 * i
        d = np.array([math.sin(a), 0.0, math.cos(a)])
        m.merge(mk.tube([d * 0.08, d * 0.24], 0.042, 12, mat="metal_dark"))
        # pitch link from the spider
        sp = np.array([0.0, -0.14, 0.0]) + d * 0.07
        ph = d * 0.21 + np.array([0.06 * math.cos(a), -0.02, -0.06 * math.sin(a)])
        m.merge(mk.tube([sp, ph], 0.009, 6, mat="metal"))
    m.merge(mk.cylinder(0.085, 0.022, 16, "y", (0, -0.151, 0), "metal"))
    return m


def add(obj, root, mats, coll):
    import bscene
    # ---- main rotor: pivot at the hub centre, spins about Z
    mr = bscene.empty("MainRotor", tuple(HUB), parent=root, coll=coll, size=0.6)
    obj(static_mast(), "MainRotor_MastStatic", sharp_deg=35)
    base = blade_mesh()
    ext = blade_extras()
    hub = hub_mesh()
    if ROTATION == "cw":                 # generators are written for a CCW rotor (LE towards +Y): mirror them
        base, ext, hub = base.mirrored_y(), ext.mirrored_y(), hub.mirrored_y()
    obj(hub.translate(HUB), "MainRotor_Hub", parent=mr, origin=HUB, sharp_deg=35)
    for i in range(4):
        ang = math.pi / 4 + math.pi / 2 * i
        piv = HUB + 0.40 * np.array([math.cos(ang), math.sin(ang), 0.0])
        b = base.copy().rotate("z", ang).translate(HUB)
        e = ext.copy().rotate("z", ang).translate(HUB)
        bo = obj(b, "MainRotor_Blade_%d" % (i + 1), parent=mr, origin=piv, sharp_deg=30)
        obj(e, "MainRotor_BladeGrip_%d" % (i + 1), parent=mr, origin=piv, sharp_deg=35)
    # ---- tail rotor: pivot at its hub, spins about Y
    tr = bscene.empty("TailRotor", tuple(TR_HUB), parent=root, coll=coll, size=0.3)
    obj(tr_hub().translate(TR_HUB), "TailRotor_Hub", parent=tr, origin=TR_HUB, sharp_deg=35)
    bl = tr_blade()
    band = tr_tip_band()
    for i in range(3):
        a = math.tau / 3 * i + math.radians(20)
        b = bl.copy()
        if TR_TIP_BAND:
            b.merge(band.copy())
        b = b.rotate("y", a).translate(TR_HUB)
        obj(b, "TailRotor_Blade_%d" % (i + 1), parent=tr, origin=TR_HUB, sharp_deg=30)
