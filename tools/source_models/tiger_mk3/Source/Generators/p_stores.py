"""Stage 5b — wing pylons, hardpoints and modular stores.

Default Mk III load (per Airbus programme infographic): inner pylons carry a
four-round air-to-ground launcher (Akeron LP), outer pylons a twin air-to-air
launcher (Mistral 3).  An alternative 12-tube guided-rocket pod is generated
for the inner station.

RECONSTRUCTED: no dimensional drawings of the Mk III launchers are public.
Container sizes follow published missile dimensions (Akeron LP ~1.8 m long,
Mistral 3 1.88 m x 90 mm, 70 mm rockets); launcher structure is plausible
engineering, not a documented copy.

Every store is its own object parented to a `Hardpoint_*` empty so that the
game can swap or hide it.
"""
import math
import numpy as np
import meshkit as mk
import bscene

# hardpoint = lower face of the pylon (store suspension plane)
HP_IN = (0.16, 1.42, 1.515)
HP_OUT = (0.10, 2.04, 1.468)


def pylon(hp, wing_z, chord=0.74, thick=0.085, sd=1):
    """Streamlined pylon from the wing lower skin down to the hardpoint."""
    x0 = hp[0] + chord * 0.52
    secs = []
    for z, c, t, dx in ((wing_z + 0.05, chord * 0.92, thick * 0.9, 0.02), (wing_z - 0.02, chord, thick, 0.0),
                        (hp[2] + 0.035, chord * 0.96, thick, -0.01), (hp[2], chord * 0.90, thick * 0.8, -0.02)):
        prof = mk.naca4(t=t / c, n=14, te_thick=0.01)
        secs.append(np.stack([x0 + dx - prof[:, 0] * c, sd * hp[1] + prof[:, 1] * c * sd, np.full(len(prof), z)], 1))
    m = mk.loft(secs, closed=True, cap_start=True, cap_end=True, mat="paint")
    m.orient_outward()
    # sway braces
    for bx in (hp[0] + 0.16, hp[0] - 0.16):
        for by in (-1, 1):
            p0 = np.array([bx, sd * hp[1] + by * 0.03, hp[2] + 0.02])
            p1 = np.array([bx, sd * hp[1] + by * 0.085, hp[2] - 0.035])
            m.merge(mk.tube([p0, p1], 0.012, 8, mat="metal_dark"))
            m.merge(mk.cylinder(0.02, 0.012, 10, "z", (p1[0], p1[1], p1[2] - 0.012), "metal_dark"))
    return m


# ------------------------------------------------------- Akeron LP quad --
def akeron_quad():
    """Four square launch containers (2 x 2) on a launcher beam.  Local frame:
    origin at the suspension plane, x forward."""
    m = mk.Mesh()
    L, S, gap = 1.86, 0.205, 0.022
    beam_h = 0.085
    m.merge(mk.box((1.05, 0.11, beam_h), (-0.02, 0, -beam_h / 2), bevel=0.012, mat="paint"))
    for lx in (0.19, -0.19):                      # suspension lugs
        m.merge(mk.cylinder(0.018, 0.03, 10, "z", (lx, 0, -0.005), "metal_dark"))
    zc_top = -beam_h - gap * 0.5 - S / 2
    for iy in (-1, 1):
        for iz in (0, 1):
            cy = iy * (S + gap) / 2
            cz = zc_top - iz * (S + gap)
            m.merge(mk.box((L, S, S), (0.0, cy, cz), bevel=0.028, segs=3, mat="paint"))
            for bx in (0.62, -0.62):              # stiffening bands
                m.merge(mk.box((0.05, S + 0.014, S + 0.014), (bx, cy, cz), bevel=0.032, segs=3,
                               mat="paint"))
            # frangible front cover (recessed, dark) and rear blast cover
            m.merge(mk.box((0.02, S - 0.045, S - 0.045), (L / 2 + 0.002, cy, cz), bevel=0.02,
                           mat="paint_dark"))
            m.merge(mk.cylinder(0.065, 0.012, 20, "x", (L / 2 + 0.008, cy, cz), "missile"))
            m.merge(mk.box((0.02, S - 0.05, S - 0.05), (-L / 2 - 0.002, cy, cz), bevel=0.02,
                           mat="metal_dark"))
    # clamp frames tying the four containers to the beam
    for fx in (0.36, -0.40):
        m.merge(mk.box((0.035, 2 * S + gap + 0.03, 0.03), (fx, 0, -beam_h - 0.004), bevel=0.006,
                       mat="metal_dark"))
        m.merge(mk.box((0.035, 0.03, 2 * S + gap + 0.02), (fx, 0, zc_top - (S + gap) / 2),
                       bevel=0.006, mat="metal_dark"))
        m.merge(mk.box((0.035, 2 * S + gap + 0.03, 0.022), (fx, 0, zc_top - (S + gap) / 2),
                       bevel=0.005, mat="metal_dark"))
    # umbilical
    path = mk.smooth_path([(-0.30, 0.03, -0.01), (-0.42, 0.06, -0.05), (-0.50, 0.09, -0.11),
                           (-0.52, 0.10, -0.19)], 14)
    m.merge(mk.tube(path, 0.011, 8, mat="rubber"))
    return m


# -------------------------------------------------------- Mistral twin --
def mistral_twin():
    m = mk.Mesh()
    L, R, dy = 1.92, 0.058, 0.135
    beam_h = 0.10
    m.merge(mk.box((0.86, 0.10, beam_h), (-0.03, 0, -beam_h / 2), bevel=0.014, mat="paint"))
    for lx in (0.18, -0.18):
        m.merge(mk.cylinder(0.016, 0.03, 10, "z", (lx, 0, -0.005), "metal_dark"))
    zc = -beam_h - 0.035 - R
    # cross beam
    m.merge(mk.box((0.34, 2 * dy + 0.06, 0.05), (-0.02, 0, -beam_h - 0.018), bevel=0.01, mat="paint"))
    for sy in (-1, 1):
        cy = sy * dy
        prof = [(R * 0.86, -L / 2), (R, -L / 2 + 0.02), (R, L / 2 - 0.05), (R + 0.006, L / 2 - 0.048),
                (R + 0.006, L / 2 - 0.02), (R - 0.004, L / 2)]
        tube = mk.lathe(prof, 20, axis="x", origin=(0, cy, zc), mat="paint", cap_start=True)
        tube.orient_outward(center=(0, cy, zc))
        m.merge(tube)
        # seeker dome behind a clear front cover
        m.merge(mk.sphere(R - 0.008, 16, 8, (L / 2 - 0.012, cy, zc), "optic", squash=(0.7, 1, 1)))
        # rear nozzle cap
        m.merge(mk.cylinder(R * 0.6, 0.02, 14, "x", (-L / 2 - 0.02, cy, zc), "metal_dark"))
        for bx in (0.30, -0.36):                  # saddle clamps
            m.merge(mk.lathe([(R + 0.004, -0.02), (R + 0.012, -0.018), (R + 0.012, 0.018),
                              (R + 0.004, 0.02)], 20, axis="x", origin=(bx, cy, zc), mat="metal_dark"))
            m.merge(mk.box((0.04, 0.03, 0.05), (bx, cy, zc + R + 0.02), mat="metal_dark"))
        # battery / coolant unit under the tube nose
        m.merge(mk.cylinder(0.032, 0.20, 12, "x", (0.52, cy, zc - R - 0.028), "metal_dark", bevel=0.008))
    # electronics box on the beam tail
    m.merge(mk.box((0.24, 0.13, 0.085), (-0.36, 0, -beam_h - 0.07), bevel=0.012, mat="paint"))
    return m


# ---------------------------------------------- 12-tube guided rocket pod --
def rocket_pod():
    """70 mm pod with flattened sides (as drawn in the Mk III infographic)."""
    m = mk.Mesh()
    L, A, B = 1.34, 0.185, 0.215
    zc = -0.07 - B
    rings = []
    for x, s in ((L / 2, 0.90), (L / 2 - 0.03, 1.0), (-L / 2 + 0.22, 1.0), (-L / 2 + 0.08, 0.86),
                 (-L / 2, 0.62)):
        p = mk.superellipse(A * s, B * s, 36, e=3.2)
        rings.append(np.stack([np.full(36, x), p[:, 0], zc + p[:, 1]], 1))
    body = mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="paint")
    body.orient_outward(center=(0, 0, zc))
    m.merge(body)
    # tube mouths: 3-4-3-2 pattern
    rows = [(-0.125, 3), (-0.04, 4), (0.045, 3), (0.125, 2)]
    for dz, n in rows:
        for k in range(n):
            y = (k - (n - 1) / 2) * 0.082
            m.merge(mk.lathe([(0.039, 0.004), (0.036, 0.0), (0.036, -0.05), (0.0001, -0.05)], 14, axis="x",
                             origin=(L / 2, y, zc - dz), mat="exhaust"))
    m.merge(mk.box((0.50, 0.08, 0.07), (0.0, 0, -0.035), bevel=0.01, mat="paint"))
    for lx in (0.178, -0.178):
        m.merge(mk.cylinder(0.016, 0.03, 10, "z", (lx, 0, -0.005), "metal_dark"))
    return m


def _place(msh, hp, sd):
    m = msh.copy()
    m.translate((hp[0], sd * hp[1], hp[2]))
    return m


def add(obj, root, mats, coll):
    import p_wings
    alt = bscene.collection("Tiger_Stores_Alt")
    for sd, tag in ((1, "L"), (-1, "R")):
        for hp, nm in ((HP_IN, "In"), (HP_OUT, "Out")):
            wz = p_wings.lower_z(hp[0], hp[1])
            obj(pylon(hp, wz, sd=sd), "Pylon_%s_%s" % (nm, tag), sharp_deg=35)
            pos = (hp[0], sd * hp[1], hp[2])
            e = bscene.empty("Hardpoint_%s_%s" % (nm, tag), pos, parent=root, coll=coll, size=0.1)
            if nm == "In":
                obj(_place(akeron_quad(), hp, sd), "Store_AkeronLP_%s" % tag, parent=e, origin=pos,
                    sharp_deg=35)
                o = obj(_place(rocket_pod(), hp, sd), "Store_RocketPod_%s" % tag, parent=e, origin=pos,
                        sharp_deg=35)
                for c in list(o.users_collection):
                    c.objects.unlink(o)
                alt.objects.link(o)
                o.hide_render = True
                o.hide_viewport = True
            else:
                obj(_place(mistral_twin(), hp, sd), "Store_Mistral_%s" % tag, parent=e, origin=pos,
                    sharp_deg=35)
