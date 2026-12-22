"""Stage 3 — tail: swept fin, tail-rotor gearbox fairing, tailplane with
end-plates, ventral fin.  Outline from the Airbus side view; details from
photographs (fin blends into the boom with a concave fillet, tailplane sits
at the boom end with large swept end-plates)."""
import math
import numpy as np
import meshkit as mk
from meshkit import Curve

FIN_LE = Curve([(1.15, -6.55), (1.60, -5.70), (1.84, -5.92), (2.00, -6.24), (2.20, -6.50),
                (3.15, -7.55), (3.50, -7.93)], "lin")
FIN_TE = Curve([(1.15, -7.37), (3.05, -8.55), (3.50, -8.83)], "lin")
FIN_T = Curve([(1.15, 0.20), (1.9, 0.21), (3.0, 0.16), (3.50, 0.13)])
TR_HUB = np.array([-8.03, -0.33, 3.02])          # tail-rotor hub (starboard side)


def build_fin():
    zs = [1.15, 1.35, 1.60, 1.72, 1.84, 1.92, 2.00, 2.10, 2.20, 2.5, 2.8, 3.15, 3.35, 3.46, 3.50]
    secs = []
    for z in zs:
        le, te = FIN_LE(z), FIN_TE(z)
        secs.append(dict(le=(le, 0.0, z), chord=le - te, thick=FIN_T(z), tdir=(0, 1, 0)))
    return mk.airfoil_loft(secs, n=20, mat="paint", te_thick=0.012)


def build_shaft_cover():
    """Tail-rotor drive-shaft cover: the raised half-round fairing that runs up the fin leading edge
    from the intermediate gearbox to the tail-rotor gearbox (outline taken from the Airbus side view,
    shape from photos of F-BJJ)."""
    z0, z1, zt = 1.90, 2.84, 2.975                 # ramp start, start of the rounded top, top
    D, W, back = 0.19, 0.088, 0.11                 # stand-off ahead of the fin LE, half width, depth into the fin
    zs = np.concatenate([np.linspace(z0, z0 + 0.20, 7)[:-1], np.linspace(z0 + 0.20, z1, 9)[:-1],
                         z1 + (zt - z1) * np.sin(np.linspace(0, math.pi / 2, 8))])
    rings = []
    for z in zs:
        if z < z0 + 0.20:
            f = mk.smoothstep(z0, z0 + 0.20, z)
        elif z <= z1:
            f = 1.0
        else:
            f = math.sqrt(max(0.0, 1 - ((z - z1) / (zt - z1)) ** 2))
        f = max(f, 0.02)
        le = float(FIN_LE(z))
        xb, xf, w = le - back, le + D * f, W * (0.55 + 0.45 * f)
        ring = []
        for t in np.linspace(-math.pi / 2, math.pi / 2, 13):
            c = math.cos(t)
            ring.append((xb + (xf - xb) * (abs(c) ** 0.8), w * math.sin(t), z))
        rings.append(np.array(ring))
    m = mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="paint")
    m.orient_outward()
    return m


def build_gearbox_fairing():
    """Teardrop fairing over the tail-rotor gearbox on the port face of the fin."""
    m = mk.sphere(1.0, 28, 14, mat="paint")
    m.v *= np.array([0.62, 0.20, 0.215])
    # teardrop: stretch the aft half
    aft = m.v[:, 0] < 0
    m.v[aft, 0] *= 1.35
    m.v[aft, 2] *= (1 - 0.35 * (m.v[aft, 0] / -0.84) ** 2)
    m.rotate("y", math.radians(-4))
    m.translate((-7.86, 0.085, 3.04))
    return m


def build_tailplane():
    secs = []
    for y in (-1.19, -0.6, 0.0, 0.6, 1.19):
        secs.append(dict(le=(-7.02, y, 1.535), chord=0.60, thick=0.075, tdir=(0, 0, 1), camber=0.0))
    return mk.airfoil_loft(secs, n=14, mat="paint", te_thick=0.006)


def build_endplate(sd=1):
    """Swept end-plate fin at the tailplane tip."""
    y = sd * 1.20
    le = Curve([(1.20, -7.12), (1.26, -6.94), (1.36, -6.90), (2.26, -7.84), (2.33, -7.98)], "lin")
    te = Curve([(1.20, -7.50), (1.26, -7.57), (2.26, -8.37), (2.33, -8.36)], "lin")
    secs = []
    for z in (1.20, 1.225, 1.26, 1.36, 1.6, 1.9, 2.26, 2.31, 2.33):
        secs.append(dict(le=(le(z), y, z), chord=le(z) - te(z), thick=0.05, tdir=(0, 1, 0)))
    return mk.airfoil_loft(secs, n=12, mat="paint", te_thick=0.008)


def build_ventral():
    """Ventral fin carrying the tail wheel."""
    le = Curve([(1.06, -4.80), (0.90, -4.98), (0.52, -5.40), (0.46, -5.52), (0.445, -5.70)], "lin")
    te = Curve([(1.06, -6.92), (0.90, -6.87), (0.62, -6.74), (0.52, -6.66), (0.46, -6.56),
                (0.445, -6.40)], "lin")
    th = Curve([(1.06, 0.20), (0.9, 0.17), (0.5, 0.09), (0.445, 0.06)], "lin")
    secs = []
    for z in (1.06, 0.98, 0.90, 0.75, 0.62, 0.52, 0.47, 0.452, 0.445):
        secs.append(dict(le=(le(z), 0.0, z), chord=le(z) - te(z), thick=th(z), tdir=(0, 1, 0)))
    return mk.airfoil_loft(secs, n=14, mat="paint", te_thick=0.03)


def add(obj, root, mats, coll):
    obj(build_fin(), "Tail_Fin", sharp_deg=35)
    obj(build_shaft_cover(), "Tail_ShaftCover", sharp_deg=50)
    obj(build_gearbox_fairing(), "Tail_GearboxFairing", sharp_deg=45)
    obj(build_tailplane(), "Tail_Plane", sharp_deg=35)
    obj(build_endplate(1), "Tail_Endplate_L", sharp_deg=35)
    obj(build_endplate(-1), "Tail_Endplate_R", sharp_deg=35)
    obj(build_ventral(), "Tail_VentralFin", sharp_deg=35)
