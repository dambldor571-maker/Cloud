"""Stage 9b — roof-mounted Safran Euroflir 510 electro-optical turret (the
Mk III replacement for the Strix sight) and the upper wire cutter.

RECONSTRUCTED: only press photographs of prototype F-ZWDC are available; the
turret diameter (~0.44 m) and aperture layout are estimated from them.
"""
import math
import numpy as np
import meshkit as mk

AZ_PIVOT = np.array([1.00, 0.0, 3.045])
BALL_C = np.array([1.00, 0.0, 3.300])
BALL_R = 0.218


def base():
    m = mk.Mesh()
    # adapter plate on the roof and the azimuth bearing
    m.merge(mk.box((0.50, 0.44, 0.030), (1.00, 0, 3.045), bevel=0.012, mat="paint"))
    m.merge(mk.bolt_circle((1.00, 0, 3.060), (0, 0, 1), 0.215, 12, 0.007, 0.005, "metal"))
    m.merge(mk.lathe([(0.20, 3.058), (0.20, 3.085), (0.185, 3.095), (0.185, 3.11)], 40, "z", (1.00, 0, 0), "metal_dark"))
    return m


def yoke():
    """Azimuth stage: drum with two side arms carrying the ball."""
    m = mk.Mesh()
    m.merge(mk.lathe([(0.178, 3.105), (0.178, 3.135), (0.165, 3.15), (0.0001, 3.15)], 40, "z", (1.00, 0, 0), "sight"))
    for sd in (1, -1):
        arm = np.array([(-0.115, 3.13), (0.115, 3.13), (0.105, 3.33), (0.06, 3.395), (-0.06, 3.395), (-0.105, 3.33)])
        m.merge(mk.extrude(mk.fillet_poly(arm, 0.04, 4), 0.05, "xz", (1.00, sd * 0.212, 0), bevel=0.01, mat="sight"))
        m.merge(mk.cylinder(0.062, 0.02, 20, "y", (1.00, sd * 0.236 - (0.02 if sd < 0 else 0), 3.30), "metal_dark", bevel=0.004))
    return m


def ball():
    """Elevation stage: sensor ball with flat cheeks and the aperture cluster."""
    m = mk.sphere(BALL_R, 40, 24, (0, 0, 0), "sight")
    # flatten the cheeks where the arms hold it
    lim = 0.186
    m.v[:, 1] = np.clip(m.v[:, 1], -lim, lim)
    # apertures on the front face: (y, z, radius)
    for (y, z, r) in ((0.045, 0.030, 0.082), (-0.085, 0.055, 0.045), (-0.075, -0.060, 0.038), (0.065, -0.095, 0.030)):
        d = np.array([math.sqrt(max(BALL_R ** 2 - y * y - z * z, 0)), y, z])
        n = d / np.linalg.norm(d)
        u, v, w = mk.frame_from_dir(n)
        c = n * (BALL_R - 0.004)
        rings = [mk.ring_on_frame(mk.circle(r * 1.16, 24), c - n * 0.004, u, v),
                 mk.ring_on_frame(mk.circle(r * 1.16, 24), c + n * 0.012, u, v),
                 mk.ring_on_frame(mk.circle(r, 24), c + n * 0.012, u, v),
                 mk.ring_on_frame(mk.circle(r, 24), c + n * 0.004, u, v)]
        m.merge(mk.loft(rings[:3], closed=True, mat="metal_dark"))
        m.merge(mk.loft(rings[2:], closed=True, cap_end=True, mat="metal_dark", cap_mat="optic"))
    m.translate(BALL_C)
    return m


def wire_cutter(base_pt, top_pt, width=0.10, mat="paint"):
    b, t = np.asarray(base_pt, float), np.asarray(top_pt, float)
    d = t - b
    back = np.array([-1.0, 0, 0.0]) * width
    pts = [b + back * 1.5, b + (0.03, 0, 0), t, t + back * 0.25 + (0, 0, -0.02)]
    m = mk.solidify_poly(np.array(pts), 0.012, mat)
    # hardened cutting edge insert at the notch
    notch = [b + (0.03, 0, 0.02), b + (0.03, 0, 0.0), b + (0.10, 0, -0.0), b + (0.10, 0, 0.03)]
    m.merge(mk.solidify_poly(np.array(notch), 0.02, "metal_bare"))
    return m


def add(obj, root, mats, coll):
    import bscene
    obj(base(), "Sight_Base", sharp_deg=35)
    az = bscene.empty("SightAzimuth", tuple(AZ_PIVOT), parent=root, coll=coll, size=0.25)
    obj(yoke(), "Sight_Yoke", parent=az, origin=AZ_PIVOT, sharp_deg=35)
    el = bscene.empty("SightElevation", tuple(BALL_C - AZ_PIVOT), parent=az, coll=coll, size=0.2)
    obj(ball(), "Sight_Ball", parent=el, origin=BALL_C, sharp_deg=40)
    obj(wire_cutter((1.44, 0, 3.01), (1.63, 0, 3.43)), "WireCutter_Upper", sharp_deg=30)
