"""Stage 9a — chin turret with the 30 mm Nexter 30M781 cannon (THL-30).

Yaw pivot (GunTurret) on the turret ring under the nose, pitch pivot
(GunCradle) at the trunnions, the barrel is a separate object for recoil.
Shapes from photographs of the installation; sizes scaled from the Airbus
three-view (muzzle 0.92 m ahead of the nose at the drawn elevation).
"""
import math
import numpy as np
import meshkit as mk

YAW_PIVOT = np.array([4.40, 0.0, 1.035])
PITCH_PIVOT = np.array([4.50, 0.0, 0.775])
REST_ELEV = math.radians(4.0)


def hopper():
    """Slab-sided fairing hanging from the turret ring (rotates in azimuth)."""
    rings = []
    for z, cx, lx, ly, r in ((1.035, 4.40, 0.76, 0.84, 0.16), (0.99, 4.40, 0.75, 0.83, 0.16),
                             (0.80, 4.385, 0.60, 0.60, 0.10), (0.60, 4.37, 0.42, 0.37, 0.06),
                             (0.515, 4.36, 0.34, 0.28, 0.05), (0.50, 4.36, 0.30, 0.24, 0.04)):
        sec = mk.fillet_poly([(-lx / 2, -ly / 2), (lx / 2, -ly / 2), (lx / 2, ly / 2), (-lx / 2, ly / 2)], r, 5)
        rings.append(np.stack([cx + sec[:, 0], sec[:, 1], np.full(len(sec), z)], 1))
    m = mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="paint_dark")
    # turret ring
    m.merge(mk.lathe([(0.44, 1.03), (0.44, 1.062), (0.40, 1.07), (0.0001, 1.07)], 40, "z", (4.40, 0, 0), "metal_dark"))
    # front slot liner for the gun
    m.merge(mk.box((0.05, 0.20, 0.40), (4.685, 0.0, 0.80), bevel=0.01, mat="metal_dark"))
    return m


def receiver():
    """Gun body and cradle, built around the pitch pivot with the bore along +X."""
    m = mk.Mesh()
    # cradle side plates with trunnions
    for sd in (1, -1):
        pl = np.array([(-0.20, 0.10), (0.24, 0.07), (0.30, 0.0), (0.24, -0.08), (-0.26, -0.10), (-0.30, 0.0)])
        m.merge(mk.extrude(mk.fillet_poly(pl, 0.025, 3), 0.018, "xz", (0, sd * 0.088, 0), bevel=0.004,
                           mat="metal_dark"))
        m.merge(mk.cylinder(0.045, 0.05, 16, "y", (0, sd * 0.095 - (0.05 if sd < 0 else 0), 0), "metal_dark", bevel=0.006))
    # receiver housing
    m.merge(mk.box((0.62, 0.135, 0.165), (-0.14, 0, 0.0), bevel=0.016, mat="metal_dark"))
    # feeder, drive motor and buffer are kept short and low: the tail of the gun
    # must clear the nose underside at full depression (see Tests/motion_report.json)
    m.merge(mk.box((0.28, 0.11, 0.06), (-0.15, 0, 0.108), bevel=0.012, mat="metal_dark"))       # feeder
    m.merge(mk.box((0.12, 0.15, 0.10), (-0.43, 0, -0.02), bevel=0.012, mat="metal"))           # buffer / motor
    m.merge(mk.cylinder(0.050, 0.10, 16, "x", (-0.52, 0, -0.02), "metal_dark", bevel=0.008))
    # recoil spring housings beside the barrel root
    for sd in (1, -1):
        m.merge(mk.cylinder(0.022, 0.30, 12, "x", (0.12, sd * 0.052, -0.045), "metal", bevel=0.004))
    # barrel support sleeve
    m.merge(mk.lathe([(0.052, 0.16), (0.058, 0.18), (0.058, 0.40), (0.048, 0.43), (0.040, 0.44)], 20, "x",
                     (0, 0, 0), "metal_dark", cap_start=True))
    return m


def barrel():
    """Barrel with stepped profile and slotted muzzle brake (bore along +X)."""
    prof = [(0.0001, 0.20), (0.034, 0.20), (0.034, 0.42), (0.030, 0.44), (0.0275, 0.62), (0.0255, 1.00),
            (0.0240, 1.29), (0.027, 1.295), (0.027, 1.31), (0.034, 1.318), (0.036, 1.33), (0.036, 1.445),
            (0.032, 1.455), (0.018, 1.455), (0.017, 1.36), (0.0001, 1.36)]
    m = mk.lathe(prof, 24, "x", (0, 0, 0), "metal_dark")
    # muzzle-brake baffles
    for i in range(4):
        x = 1.345 + i * 0.026
        for a in (0.0, math.pi / 2):
            b = mk.box((0.012, 0.080, 0.026), (x, 0, 0), bevel=0.003, mat="exhaust")
            b.rotate("x", a)
            m.merge(b)
    return m


def feed_chute():
    """Flexible ammunition chute from the fuselage down to the feeder (static pose)."""
    path = mk.smooth_path([(4.24, 0.10, 1.04), (4.20, 0.13, 0.98), (4.17, 0.12, 0.92), (4.19, 0.06, 0.885)], 20)
    prof = mk.fillet_poly([(-0.055, -0.03), (0.055, -0.03), (0.055, 0.03), (-0.055, 0.03)], 0.01, 2)
    m = mk.Mesh()
    sc = [1.0 + 0.10 * (i % 2) for i in range(len(path))]
    m.merge(mk.sweep(prof, path, up=(0, 1, 0), scales=sc, mat="metal_dark"))
    return m


def place(mesh, elev=REST_ELEV):
    """Move a pivot-local gun mesh to its rest pose in aircraft coordinates."""
    m = mesh.copy()
    m.rotate("y", -elev)
    m.translate(PITCH_PIVOT)
    return m


def add(obj, root, mats, coll):
    import bscene
    tur = bscene.empty("GunTurret", tuple(YAW_PIVOT), parent=root, coll=coll, size=0.3)
    obj(hopper(), "Gun_TurretFairing", parent=tur, origin=YAW_PIVOT, sharp_deg=30)
    cradle = bscene.empty("GunCradle", tuple(PITCH_PIVOT - YAW_PIVOT), parent=tur, coll=coll, size=0.25)
    cradle.rotation_euler = (0.0, -REST_ELEV, 0.0)
    # children are stored in the cradle's local frame (bore along local +X)
    for name, mesh in (("Gun_Receiver", receiver()), ("Gun_Barrel", barrel())):
        o = obj(mesh.copy().translate(PITCH_PIVOT), name, parent=cradle, origin=PITCH_PIVOT, sharp_deg=35)
    obj(feed_chute(), "Gun_FeedChute", parent=tur, origin=YAW_PIVOT, sharp_deg=40)
