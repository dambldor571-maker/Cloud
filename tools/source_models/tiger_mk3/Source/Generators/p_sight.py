"""Stage 9b — roof-mounted Safran Euroflir 510 electro-optical turret (the
Mk III replacement for the Strix sight) and the upper wire cutter.

RECONSTRUCTED: only press photographs of prototype F-ZWDC are available; the
turret diameter (~0.44 m) and aperture layout are estimated from them.
"""
import math
import numpy as np
import meshkit as mk

AZ_PIVOT = np.array([0.95, 0.0, 3.045])
BALL_C = np.array([0.95, 0.0, 3.300])
BALL_R = 0.198
SHELL_R = 0.215
CHEEK_Y = 0.150


def base():
    m = mk.Mesh()
    x = AZ_PIVOT[0]
    # adapter plate on the roof and the azimuth bearing
    m.merge(mk.box((0.52, 0.46, 0.030), (x, 0, 3.045), bevel=0.012, mat="paint"))
    m.merge(mk.bolt_circle((x, 0, 3.060), (0, 0, 1), 0.232, 12, 0.007, 0.005, "metal"))
    m.merge(mk.lathe([(0.222, 3.058), (0.222, 3.078), (0.205, 3.086), (0.205, 3.10)], 40, "z",
                     (x, 0, 0), "metal_dark"))
    return m


def yoke():
    """Azimuth stage: a capsule-shaped shell split by a vertical slot in which
    the sensor ball elevates (the silhouette seen on F-ZWDC)."""
    m = mk.Mesh()
    x = AZ_PIVOT[0]
    zc = BALL_C[2]
    m.merge(mk.lathe([(SHELL_R, 3.098), (SHELL_R, 3.150), (SHELL_R - 0.012, 3.162), (0.0001, 3.162)],
                     44, "z", (x, 0, 0), "sight"))
    prof = [(SHELL_R, 3.150)] + [(SHELL_R * math.cos(a), zc + SHELL_R * math.sin(a))
                                 for a in np.linspace(0, math.pi / 2, 13)]
    prof[-1] = (0.0001, zc + SHELL_R)
    for sd in (1, -1):
        cheek = mk.lathe(prof, 44, "z", (x, 0, 0), "sight", cap_start=True)
        cheek.orient_outward(center=(x, 0, zc))
        m.merge(mk.clip_plane(cheek, (x, sd * (CHEEK_Y + 0.008), zc), (0, sd, 0)))
        # elevation trunnion cover
        m.merge(mk.lathe([(0.050, 0.0), (0.050, 0.008), (0.042, 0.014), (0.0001, 0.014)], 20, "y",
                         (x, sd * (SHELL_R - 0.012) if sd > 0 else -(SHELL_R - 0.012) - 0.014, zc),
                         "metal_dark"))
    return m


def ball():
    """Elevation stage: sensor ball with flat cheeks and the aperture cluster."""
    m = mk.sphere(BALL_R, 44, 26, (0, 0, 0), "sight")
    m.orient_outward(center=(0, 0, 0))
    m = mk.clip_plane(m, (0, CHEEK_Y, 0), (0, -1, 0))
    m = mk.clip_plane(m, (0, -CHEEK_Y, 0), (0, 1, 0))
    # apertures on the front face: (y, z, radius) — main TV/IR window and
    # smaller laser / SWIR windows
    for (y, z, r) in ((0.040, 0.020, 0.078), (-0.080, 0.050, 0.040), (-0.070, -0.060, 0.034),
                      (0.055, -0.095, 0.028)):
        d = np.array([math.sqrt(max(BALL_R ** 2 - y * y - z * z, 0)), y, z])
        n = d / np.linalg.norm(d)
        u, v, w = mk.frame_from_dir(n)
        c = n * (BALL_R - 0.004)
        rings = [mk.ring_on_frame(mk.circle(r * 1.16, 24), c - n * 0.004, u, v),
                 mk.ring_on_frame(mk.circle(r * 1.16, 24), c + n * 0.012, u, v),
                 mk.ring_on_frame(mk.circle(r, 24), c + n * 0.012, u, v),
                 mk.ring_on_frame(mk.circle(r, 24), c + n * 0.004, u, v)]
        m.merge(mk.loft(rings[:3], closed=True, mat="metal_dark"))
        m.merge(mk.loft(rings[2:], closed=True, cap_end=True, mat="metal_dark", cap_mat="optic").orient_toward(n))
    m.translate(BALL_C)
    return m


def wire_cutter(base_pt, top_pt, width=0.046, mat="metal_dark"):
    """Wire-strike cutter: a slim, slightly curved dark blade leaning into the airflow,
    on a small foot; the hardened jaws sit in the notch between blade and airframe."""
    b, t = np.asarray(base_pt, float), np.asarray(top_pt, float)
    d = t - b
    L = np.linalg.norm(d)
    d = d / L
    nrm = np.array([d[2], 0.0, -d[0]])              # in-plane normal, towards the airflow side
    if nrm[0] < 0:
        nrm = -nrm
    fwd, aft = [], []
    for s in np.linspace(0.0, 1.0, 9):
        c = b + d * L * s + nrm * 0.014 * math.sin(math.pi * s)      # slight sabre curve
        w = width * (1.0 - 0.80 * s ** 1.3)
        fwd.append(c + nrm * w * 0.38)
        aft.append(c - nrm * w * 0.62)
    m = mk.solidify_poly(np.array(fwd + aft[::-1]), 0.011, mat)
    # foot bolted to the frame, running aft from the blade root
    sgn = 1.0 if d[2] > 0 else -1.0
    foot = [b + (0.030, 0, 0.0), b + (0.030, 0, sgn * 0.022), b + (-0.060, 0, sgn * 0.030),
            b + (-0.125, 0, sgn * 0.012), b + (-0.125, 0, 0.0)]
    m.merge(mk.solidify_poly(np.array(foot), 0.034, mat))
    # hardened cutting jaws at the notch
    jaw = [b + (0.030, 0, sgn * 0.004), b + (0.030, 0, sgn * 0.024), b + (0.075, 0, sgn * 0.050),
           b + (0.085, 0, sgn * 0.034)]
    m.merge(mk.solidify_poly(np.array(jaw), 0.016, "metal_bare"))
    return m


def add(obj, root, mats, coll):
    import bscene
    obj(base(), "Sight_Base", sharp_deg=35)
    az = bscene.empty("SightAzimuth", tuple(AZ_PIVOT), parent=root, coll=coll, size=0.25)
    obj(yoke(), "Sight_Yoke", parent=az, origin=AZ_PIVOT, sharp_deg=35)
    el = bscene.empty("SightElevation", tuple(BALL_C - AZ_PIVOT), parent=az, coll=coll, size=0.2)
    obj(ball(), "Sight_Ball", parent=el, origin=BALL_C, sharp_deg=40)
    obj(wire_cutter((1.44, 0, 3.01), (1.685, 0, 3.275)), "WireCutter_Upper", sharp_deg=30)   # 0.36 m, 43 deg forward
