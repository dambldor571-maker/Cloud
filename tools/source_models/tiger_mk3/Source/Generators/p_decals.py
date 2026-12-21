"""Stage 9d — panel seams, access-door outlines, fastener rows and markings.

They are thin "mesh decals": ribbons / discs that follow the real skin
(found by ray casts) 1 mm above it.  The line layout is traced from the
Airbus three-view (doors, frames, cowl seams) and from photographs; lines
marked (R) are plausible structure where no clear reference exists.

For the game LODs these decals are baked into the textures and removed.
"""
import math
import numpy as np
import bpy
import meshkit as mk
from surf import Surface

LIFT = 0.0011
STEP = 0.02


# ------------------------------------------------------------ polylines --
def rrect(x0, x1, z0, z1, r=0.05, n=5):
    xa, xb = min(x0, x1), max(x0, x1)
    za, zb = min(z0, z1), max(z0, z1)
    p = mk.fillet_poly([(xa, za), (xb, za), (xb, zb), (xa, zb)], r, n)
    return np.vstack([p, p[:1]])


def ngon(cx, cz, rx, rz, n=8, rot=0.0):
    a = rot + np.linspace(0, 2 * math.pi, n + 1)
    return np.stack([cx + rx * np.cos(a), cz + rz * np.sin(a)], 1)


def densify(pts, step=STEP):
    pts = np.asarray(pts, float)
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(1, int(math.ceil(np.linalg.norm(b - a) / step)))
        for k in range(1, n + 1):
            out.append(a + (b - a) * k / n)
    return np.array(out)


class Decals:
    def __init__(self):
        self.lines = mk.Mesh()
        self.rivets = mk.Mesh()
        self.marks = mk.Mesh()
        self.count = 0

    # -- casting ---------------------------------------------------------
    @staticmethod
    def _cast(S, mode, a, b, sd):
        if mode == "side":
            return S.side(a, b, sd)
        if mode == "top":
            return S.top(a, sd * b)
        if mode == "bottom":
            return S.bottom(a, sd * b)
        if mode == "front":                 # a = y, b = z, looking aft
            return S.cast((8.0, sd * a, b), (-1, 0, 0))
        raise ValueError(mode)

    def runs(self, S, pts, mode, sd, step=STEP):
        dp = densify(pts, step)
        runs, cur = [], []
        for a, b in dp:
            h = self._cast(S, mode, a, b, sd)
            if h is None or (cur and np.linalg.norm(h[0] - cur[-1][0]) > 5 * step):
                if len(cur) > 1:
                    runs.append(cur)
                cur = []
                if h is None:
                    continue
            cur.append(h)
        if len(cur) > 1:
            runs.append(cur)
        return runs

    # -- geometry --------------------------------------------------------
    def line(self, S, pts, mode="side", sd=1, width=0.005, mat="decal", into=None):
        into = self.lines if into is None else into
        for run in self.runs(S, pts, mode, sd):
            P = np.array([h[0] for h in run])
            N = np.array([h[1] for h in run])
            T = np.gradient(P, axis=0)
            T /= np.maximum(np.linalg.norm(T, axis=1)[:, None], 1e-9)
            B = np.cross(N, T)
            B /= np.maximum(np.linalg.norm(B, axis=1)[:, None], 1e-9)
            L = P + N * LIFT + B * width / 2
            R = P + N * LIFT - B * width / 2
            V = np.vstack([L, R])
            n = len(P)
            F = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
            m = mk.Mesh().add(V, F, mat)
            # make the ribbon face outwards
            fn = mk.newell(V[list(F[0])])
            if np.dot(fn, N[0]) < 0:
                m.flip()
            into.merge(m)
            self.count += 1

    def fasteners(self, S, pts, mode="side", sd=1, pitch=0.06, r=0.0045, mat="rivet", inset=0.0):
        dp = densify(pts, pitch)
        for a, b in dp:
            h = self._cast(S, mode, a, b, sd)
            if h is None:
                continue
            p, n = h
            u, v, w = mk.frame_from_dir(n)
            ring = mk.ring_on_frame(mk.circle(r, 6), p + n * (LIFT + 0.0006), u, v)
            m = mk.poly_face(ring, mat)
            fn = mk.newell(m.v[list(m.f[0])])
            if np.dot(fn, n) < 0:
                m.flip()
            self.rivets.merge(m)

    def door(self, S, x0, x1, z0, z1, r=0.05, mode="side", sd=1, fast=True, pitch=0.075):
        out = rrect(x0, x1, z0, z1, r)
        self.line(S, out, mode, sd, width=0.006)
        if fast:
            ins = 0.022
            self.fasteners(S, rrect(x0 + ins * np.sign(x1 - x0), x1 - ins * np.sign(x1 - x0),
                                    z0 + ins * np.sign(z1 - z0), z1 - ins * np.sign(z1 - z0),
                                    max(r - ins, 0.01)), mode, sd, pitch=pitch, r=0.006)

    def text(self, S, body, x0, z0, height, sd=1, mat="marking", mode="side", spacing=1.0):
        """Project a text string onto the skin (reads left-to-right for an
        outside observer on that side)."""
        cu = bpy.data.curves.new("_txt", 'FONT')
        cu.body = body
        cu.size = height / 0.69          # Bfont cap height ~0.69 of size
        cu.space_character = spacing
        cu.resolution_u = 3
        ob = bpy.data.objects.new("_txt", cu)
        bpy.context.scene.collection.objects.link(ob)
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        # long thin triangles follow curvature badly: subdivide long edges
        for _ in range(2):
            long_e = [e for e in bm.edges if e.calc_length() > 0.06]
            if not long_e:
                break
            bmesh.ops.subdivide_edges(bm, edges=long_e, cuts=1)
            bmesh.ops.triangulate(bm, faces=bm.faces)
        V, F = [], []
        ok = True
        for v in bm.verts:
            a = x0 - sd * v.co.x if mode == "side" else x0 - v.co.x
            b = z0 + v.co.y
            h = self._cast(S, mode, a, b, sd)
            if h is None:
                ok = False
                break
            V.append(h[0] + h[1] * (LIFT + 0.0004))
        if ok:
            bm.verts.ensure_lookup_table()
            for f in bm.faces:
                F.append(tuple(v.index for v in f.verts))
            m = mk.Mesh().add(np.array(V), F, mat)
            h = self._cast(S, mode, x0, z0 + height / 2, sd)
            m.orient_outward(center=tuple(h[0] - h[1] * 0.5))
            self.marks.merge(m)
        else:
            print("decals: text '%s' misses the surface" % body)
        bm.free()
        bpy.data.objects.remove(ob)
        bpy.data.curves.remove(cu)
        bpy.data.meshes.remove(me)


# ----------------------------------------------------------------- build --
def add(obj, root, mats, coll):
    D = Decals()
    hull = Surface(prefixes=("Fuselage_Hull",))
    body = Surface(prefixes=("Cowling_Gearbox",))
    shroud = Surface(prefixes=("Cowling_AftShroud",))
    fin = Surface(prefixes=("Tail_Fin",))
    vfin = Surface(prefixes=("Tail_VentralFin",))
    plane = Surface(prefixes=("Tail_Plane",))
    endp = Surface(prefixes=("Tail_Endplate",))
    wings = Surface(prefixes=("Wing_",))
    nac = Surface(prefixes=("Nacelle_L", "Nacelle_R"))

    for sd in (1, -1):
        # ---------------- nose and forward fuselage (hull) ----------------
        D.line(hull, [(3.73, 1.80), (3.73, 1.29), (3.755, 1.235), (3.82, 1.21), (4.86, 1.275)], "side", sd)
        D.line(hull, [(3.63, 1.84), (3.655, 1.15), (3.32, 0.85)], "side", sd)
        D.line(hull, [(4.30, 1.66), (4.30, 1.26)], "side", sd)                       # nose bay frame (R)
        D.line(hull, ngon(3.22, 0.985, 0.135, 0.085, 8, math.pi / 8), "side", sd)
        D.fasteners(hull, ngon(3.22, 0.985, 0.110, 0.062, 8, math.pi / 8), "side", sd, pitch=0.05)
        D.line(hull, ngon(2.68, 0.97, 0.085, 0.085, 16), "side", sd)
        D.door(hull, 1.78, 1.57, 0.95, 1.27, 0.04, sd=sd)
        D.door(hull, 1.48, 0.75, 0.83, 1.45, 0.07, sd=sd)
        D.line(hull, [(2.22, 1.93), (2.22, 0.78)], "side", sd)                       # frame between cockpits
        D.line(hull, [(2.95, 1.46), (2.95, 0.80)], "side", sd)                       # (R)
        D.fasteners(hull, [(2.235, 1.90), (2.235, 0.80)], "side", sd, pitch=0.05)
        D.line(hull, [(0.72, 2.20), (0.72, 0.75)], "side", sd)
        D.fasteners(hull, [(0.735, 2.16), (0.735, 0.78)], "side", sd, pitch=0.05)
        # ---------------- centre fuselage --------------------------------
        D.line(hull, [(-1.27, 2.02), (-1.27, 0.70)], "side", sd)
        D.fasteners(hull, [(-1.285, 2.0), (-1.285, 0.72)], "side", sd, pitch=0.05)
        D.door(hull, -0.75, -1.20, 0.88, 1.96, 0.07, sd=sd)
        D.door(hull, -1.35, -2.07, 0.91, 1.88, 0.07, sd=sd)
        D.line(hull, [(0.10, 1.50), (0.10, 0.74)], "side", sd)                       # (R)
        D.door(hull, 0.02, -0.62, 0.86, 1.40, 0.05, sd=sd)                           # fuel / systems bay (R)
        D.line(hull, ngon(-0.30, 1.60, 0.06, 0.06, 12), "side", sd)                  # refuel point
        # ---------------- tail boom ----------------------------------------
        D.line(hull, [(-4.0, 1.70), (-5.65, 1.42)], "side", sd)
        D.line(hull, [(-5.12, 1.86), (-5.32, 1.60)], "side", sd)
        D.line(hull, [(-5.95, 1.80), (-5.66, 1.44)], "side", sd)
        D.line(hull, [(-6.52, 2.08), (-6.66, 1.93), (-5.97, 1.33)], "side", sd)
        D.line(hull, ngon(-6.67, 1.64, 0.10, 0.10, 16), "side", sd)
        D.line(hull, ngon(-6.37, 1.34, 0.10, 0.10, 16), "side", sd)
        D.fasteners(hull, ngon(-6.67, 1.64, 0.075, 0.075, 10), "side", sd, pitch=0.045)
        D.fasteners(hull, ngon(-6.37, 1.34, 0.075, 0.075, 10), "side", sd, pitch=0.045)
        D.door(hull, -6.56, -6.71, 1.07, 1.21, 0.012, sd=sd, fast=False)
        for x in (-2.6, -3.4, -4.3, -5.0, -5.8):                                    # boom frames
            D.line(hull, [(x, 2.3), (x, 0.6)], "side", sd, width=0.004)
            D.fasteners(hull, [(x - 0.014, 2.3), (x - 0.014, 0.6)], "side", sd, pitch=0.045, r=0.0038)
        D.door(vfin, -6.52, -6.67, 0.69, 0.83, 0.012, sd=sd, fast=False)
        D.line(vfin, [(-5.6, 0.86), (-6.85, 0.95)], "side", sd, width=0.004)
        # ---------------- upper body / doghouse ----------------------------
        D.line(body, [(0.64, 2.985), (-2.24, 2.905)], "side", sd)
        D.fasteners(body, [(0.60, 2.96), (-2.2, 2.88)], "side", sd, pitch=0.06)
        D.line(body, [(0.18, 2.975), (0.42, 2.24)], "side", sd)
        D.line(body, [(0.57, 2.98), (0.57, 2.24)], "side", sd)
        for (x, z) in ((0.30, 2.86), (0.48, 2.70), (0.47, 2.42)):
            D.line(body, ngon(x, z, 0.045, 0.045, 12), "side", sd, width=0.004)
        D.line(body, [(-0.63, 2.95), (-0.83, 3.50)], "side", sd)
        D.line(body, [(-0.83, 3.47), (-1.58, 3.30), (-1.52, 2.93)], "side", sd)
        D.door(body, -0.02, -0.58, 3.02, 3.40, 0.05, sd=sd)
        D.door(body, -0.36, -0.50, 3.06, 3.34, 0.035, sd=sd, fast=False)
        D.line(body, [(-1.95, 3.12), (-1.90, 2.92)], "side", sd)
        # ---------------- exhaust shroud ----------------------------------
        D.line(shroud, [(-1.96, 2.85), (-1.96, 2.12)], "side", sd)
        D.fasteners(shroud, [(-1.975, 2.82), (-1.975, 2.14)], "side", sd, pitch=0.05)
        D.line(shroud, [(-2.62, 2.70), (-2.62, 2.02)], "side", sd)
        D.line(shroud, [(-3.40, 2.48), (-3.40, 1.88)], "side", sd)
        D.line(shroud, [(-1.60, 2.45), (-3.85, 2.10)], "side", sd, width=0.004)
        D.fasteners(shroud, [(-1.60, 2.43), (-3.85, 2.08)], "side", sd, pitch=0.07)
        # ---------------- fin (R: rib / spar layout) -----------------------
        for z in (2.25, 2.75, 3.20):
            D.line(fin, [(-6.2, z), (-9.0, z)], "side", sd, width=0.004)
            D.fasteners(fin, [(-6.2, z - 0.014), (-9.0, z - 0.014)], "side", sd, pitch=0.05, r=0.0038)
        D.line(fin, [(-7.02, 1.95), (-8.28, 3.42)], "side", sd, width=0.004)
        # end plates
        for z in (1.55, 1.95):
            D.line(endp, [(-6.9, z), (-8.6, z)], "side", sd, width=0.004)
        # ---------------- wings (plan view) --------------------------------
        for y in (0.74, 1.10, 1.42, 1.76, 2.04):
            for mode in ("top", "bottom"):
                D.line(wings, [(0.95, y), (-0.5, y)], mode, sd, width=0.004)
                D.fasteners(wings, [(0.80, y + 0.014), (-0.35, y + 0.014)], mode, sd, pitch=0.05, r=0.0038)
        D.line(wings, [(0.30, 0.62), (0.18, 2.15)], "top", sd, width=0.004)            # spar line
        D.line(wings, rrect(0.42, 0.12, 1.16, 1.36, 0.03), "top", sd, width=0.004)
        D.line(wings, rrect(0.36, 0.08, 1.50, 1.70, 0.03), "top", sd, width=0.004)
        # tail plane
        for y in (0.30, 0.75):
            D.line(plane, [(-6.95, y), (-7.75, y)], "top", sd, width=0.004)
        # engine barrel: cowl split line
        D.line(nac, [(-0.90, 2.565), (-1.36, 2.565)], "side", sd, width=0.004)

    # ---------------- plan-view seams on the roof / shroud / boom ----------
    for sd in (1, -1):
        D.line(body, [(0.30, 0.02), (0.30, 0.40)], "top", sd)
        D.line(body, [(-0.62, 0.02), (-0.62, 0.40)], "top", sd)
        D.line(body, [(-1.30, 0.02), (-1.30, 0.36)], "top", sd)
        D.line(body, [(0.30, 0.20), (-1.95, 0.20)], "top", sd, width=0.004)
        D.line(shroud, [(-2.36, 0.03), (-2.36, 0.72)], "top", sd)
        D.line(shroud, [(-3.45, 0.03), (-3.45, 0.47)], "top", sd)
        D.line(shroud, [(-1.60, 0.52), (-2.36, 0.50)], "top", sd, width=0.004)
        # belly
        for x in (3.3, 2.22, 0.72, -1.27, -2.6):
            D.line(hull, [(x, 0.0), (x, 0.42)], "bottom", sd, width=0.004)
        D.line(hull, [(3.2, 0.22), (-2.5, 0.22)], "bottom", sd, width=0.004)
        D.door(hull, 1.9, 1.2, 0.03, 0.20, 0.03, mode="bottom", sd=sd, fast=False)

    # ---------------- markings ------------------------------------------------
    for sd in (1, -1):
        w = 2.02
        x_left = -2.22 if sd > 0 else -2.22 - w
        D.text(hull, "TIGER MKIII", x_left, 1.33, 0.25, sd=sd)
        # tail-rotor danger arrow on the fin side
        D.line(fin, [(-7.05, 2.02), (-7.55, 2.02)], "side", sd, width=0.035, mat="red", into=D.marks)
        D.line(fin, [(-7.55, 1.96), (-7.55, 2.08), (-7.66, 2.02), (-7.55, 1.96)], "side", sd, width=0.03,
               mat="red", into=D.marks)
        # walkway / no-step bands on the wing roots (R)
        D.line(wings, [(0.70, 0.66), (-0.20, 0.66)], "top", sd, width=0.03, mat="marking", into=D.marks)

    obj(D.lines, "Decal_PanelLines", sharp_deg=180, weld=0)
    obj(D.rivets, "Decal_Fasteners", sharp_deg=180, weld=0)
    obj(D.marks, "Decal_Markings", sharp_deg=180, weld=0)
    print("decals: %d seams, %d fastener tris, %d marking tris" %
          (D.count, D.rivets.tri_count(), D.marks.tri_count()))
