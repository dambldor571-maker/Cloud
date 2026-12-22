"""Stage 2b — cockpit interior visible through the glazing: armoured seats,
instrument coamings with multifunction displays, controls and the two crew.

The hull deck under the canopy stays closed at sill height (painted dark),
so only what rises above the sills is modelled.  Layout follows photographs
(pilot in front, gunner behind and higher); Mk III has large colour MFDs —
their exact arrangement is RECONSTRUCTED.
"""
import math
import numpy as np
import meshkit as mk

# (head centre x, z, sill z)
PILOT = (2.63, 2.235, 1.50)
GUNNER = (1.36, 2.745, 1.97)


def seat(hx, hz, sill):
    m = mk.Mesh()
    bx = hx - 0.215                       # seat back plane
    top = hz + 0.10
    # armoured back shell with side wings
    prof = np.array([(-0.23, sill - 0.05), (0.23, sill - 0.05), (0.23, top - 0.22), (0.17, top - 0.10),
                     (0.15, top), (-0.15, top), (-0.17, top - 0.10), (-0.23, top - 0.22)])
    m.merge(mk.extrude(mk.fillet_poly(prof, 0.035, 3), 0.045, "yz", (bx, 0, 0), bevel=0.008, mat="interior"))
    for sd in (1, -1):                    # head armour wings
        w = np.array([(bx, top - 0.30), (bx + 0.20, top - 0.27), (bx + 0.17, top - 0.02), (bx, top)])
        m.merge(mk.extrude(mk.fillet_poly(w, 0.03, 3), 0.022, "xz", (0, sd * 0.20, 0), bevel=0.005, mat="interior"))
    # cushions and headrest
    m.merge(mk.box((0.05, 0.36, max(top - sill - 0.42, 0.1)), (bx + 0.045, 0, sill + (top - sill - 0.42) / 2),
                   bevel=0.02, mat="fabric"))
    m.merge(mk.box((0.07, 0.22, 0.16), (bx + 0.05, 0, hz + 0.0), bevel=0.03, mat="fabric"))
    # harness straps
    for sd in (1, -1):
        m.merge(mk.box((0.012, 0.045, max(top - sill - 0.48, 0.1)), (bx + 0.076, sd * 0.085, sill + (top - sill - 0.46) / 2),
                       mat="seal"))
    return m


def crew(hx, hz, sill):
    """Helmeted crew member (torso above the sill, arms to the controls)."""
    m = mk.Mesh()
    hr = 0.132
    helm = mk.sphere(hr, 28, 16, (hx, 0, hz), "helmet", squash=(1.08, 0.95, 1.0))
    m.merge(helm)
    # visor (dark) and helmet-mounted display housing
    vis = mk.sphere(hr * 0.93, 24, 10, (0, 0, 0), "optic", lat0=-0.75, lat1=0.35, axis="x")
    vis.v[:, 0] = np.abs(vis.v[:, 0])
    keep = mk.sphere(hr * 0.96, 24, 12, (0, 0, 0), "optic", squash=(1.08, 0.93, 0.62))
    keep.v = keep.v[:, :]
    keep.v[:, 0] = np.maximum(keep.v[:, 0], 0.035)
    keep.translate((hx + 0.012, 0, hz - 0.012))
    m.merge(keep)
    for sd in (1, -1):                    # HMD optics pods on the helmet sides
        m.merge(mk.box((0.085, 0.035, 0.05), (hx + 0.055, sd * 0.118, hz + 0.045), bevel=0.012, mat="metal_dark"))
        m.merge(mk.sphere(0.045, 12, 8, (hx - 0.01, sd * 0.118, hz - 0.03), "helmet", squash=(1, 0.5, 1.1)))
    # oxygen-less boom microphone
    m.merge(mk.tube(mk.smooth_path([(hx + 0.02, 0.118, hz - 0.07), (hx + 0.10, 0.09, hz - 0.085),
                                    (hx + 0.135, 0.03, hz - 0.08)], 8), 0.006, 6, mat="metal_dark"))
    # neck + torso
    m.merge(mk.cylinder(0.06, 0.10, 14, "z", (hx - 0.015, 0, hz - 0.21), "suit"))
    rings = []
    for z, a, b, dx in ((sill - 0.06, 0.15, 0.19, -0.07), (sill + 0.18, 0.15, 0.20, -0.07),
                        (hz - 0.36, 0.14, 0.215, -0.06), (hz - 0.24, 0.115, 0.215, -0.04),
                        (hz - 0.17, 0.07, 0.12, -0.02)):
        p = mk.superellipse(a, b, 20, e=2.4)
        rings.append(np.stack([hx + dx + p[:, 0], p[:, 1], np.full(20, z)], 1))
    t = mk.loft(rings, closed=True, cap_start=True, cap_end=True, mat="suit")
    t.orient_outward(center=(hx - 0.06, 0, hz - 0.4))
    m.merge(t)
    # survival vest pouches
    m.merge(mk.box((0.05, 0.26, 0.20), (hx + 0.085, 0, hz - 0.46), bevel=0.02, mat="fabric"))
    # arms: shoulder -> elbow -> hand on the side-stick / collective
    for sd, hand in ((1, (hx + 0.36, 0.24, max(sill + 0.06, hz - 0.62))), (-1, (hx + 0.38, -0.20, max(sill + 0.10, hz - 0.58)))):
        sh = np.array([hx - 0.05, sd * 0.215, hz - 0.27])
        el = np.array([hx + 0.10, sd * 0.275, max(sill + 0.04, hz - 0.56)])
        path = mk.smooth_path([sh, el, np.array(hand)], 10)
        m.merge(mk.tube(path, [0.058, 0.056, 0.054, 0.052, 0.05, 0.047, 0.044, 0.042, 0.04, 0.038], 10, mat="suit"))
        m.merge(mk.sphere(0.045, 10, 8, hand, "glove", squash=(1.2, 0.9, 0.8)))
    return m


def coaming(x_front, x_rear, z_top, sill, half_w, n_mfd):
    """Glare shield with the instrument panel face below it."""
    m = mk.Mesh()
    lip = 0.03
    side = np.array([(x_front, z_top - 0.07), (x_rear - 0.02, z_top), (x_rear - 0.05, z_top - lip),
                     (x_rear + 0.035, sill - 0.03), (x_front, sill - 0.03)])
    m.merge(mk.extrude(side, 2 * half_w, "xz", (0, 0, 0), bevel=0.012, mat="interior"))
    # displays on the inclined panel face
    ph = z_top - lip - sill
    n = np.array([-(ph), 0.0, -0.085])            # panel-face normal (towards the crew)
    n /= np.linalg.norm(n)
    up = np.array([-0.085, 0.0, ph])
    up /= np.linalg.norm(up)
    c0 = np.array([x_rear - 0.008, 0.0, sill + ph * 0.52])
    w = min(0.215, (2 * half_w - 0.06) / n_mfd - 0.02)
    h = min(0.165, ph * 0.72)
    for k in range(n_mfd):
        y = (k - (n_mfd - 1) / 2) * (w + 0.022)
        c = c0 + np.array([0, y, 0])
        bez = [c + s1 * np.array([0, w / 2, 0]) + s2 * up * h / 2 for s1, s2 in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        m.merge(mk.solidify_poly(np.array(bez) + n * 0.004, 0.012, "metal_dark"))
        scr = [c + s1 * np.array([0, w / 2 - 0.012, 0]) + s2 * up * (h / 2 - 0.012) for s1, s2 in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        m.merge(mk.poly_face(np.array(scr) + n * 0.0115, "display", flip=False).orient_toward(n))
    return m


def controls(hx, sill):
    m = mk.Mesh()
    # cyclic between the knees and collective on the port side
    for (x, y, h) in ((hx + 0.40, 0.0, 0.30), (hx + 0.30, 0.235, 0.16)):
        m.merge(mk.tube([(x, y, sill - 0.05), (x - 0.03, y, sill + h - 0.07)], 0.012, 8, mat="metal_dark"))
        m.merge(mk.box((0.045, 0.04, 0.10), (x - 0.036, y, sill + h - 0.03), bevel=0.012, mat="rubber"))
    return m


def build():
    seats, panels, crews = mk.Mesh(), mk.Mesh(), []
    for (hx, hz, sill) in (PILOT, GUNNER):
        seats.merge(seat(hx, hz, sill))
        seats.merge(controls(hx, sill))
        crews.append(crew(hx, hz, sill))
    # pilot coaming under the windscreen; gunner coaming behind the pilot seat
    panels.merge(coaming(3.52, 3.17, 1.905, 1.50, 0.33, 2))
    panels.merge(coaming(2.20, 1.90, 2.36, 1.97, 0.36, 3))
    # standby compass / HUD-less glare shield details
    panels.merge(mk.box((0.06, 0.07, 0.05), (3.30, 0.0, 1.925), bevel=0.01, mat="metal_dark"))
    # gunner's sight hand-controller column
    panels.merge(mk.box((0.10, 0.16, 0.12), (1.82, 0.0, 2.03), bevel=0.02, mat="metal_dark"))
    return seats, panels, crews


def add(obj, root, mats, coll):
    seats, panels, crews = build()
    obj(seats, "Cockpit_Seats", sharp_deg=35)
    obj(panels, "Cockpit_Panels", sharp_deg=35)
    obj(crews[0], "Crew_Pilot", sharp_deg=50)
    obj(crews[1], "Crew_Gunner", sharp_deg=50)
