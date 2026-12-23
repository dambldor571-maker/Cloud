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

import p_hatches as HT
import meshkit as mk
from surf import Surface, Parts

LIFT = 0.0011
STEP = 0.02
LAST = None              # the Decals object of the last build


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


# Large parts that can bury a seam (a seam of one part stops where another part covers it).
SKIN_PARTS = ("Fuselage_Hull", "Cowling_", "Nacelle_", "Exhaust", "Intake", "Wing_", "Tail_", "Gear_MainFairing",
              "Gun_TurretFairing", "Canopy_", "Sight_Base", "MainRotor_MastStatic", "Pylon_")
SNAP = 0.03              # an end this close to another seam is joined to it
MEET = 0.008             # marching: distance at which a seam is reached
MAXEXT = 0.62            # longest automatic extension of a seam end
MSTEP = 0.01             # marching step
STUB = 0.08              # an end sticking out past a crossing by less than this is cut back


def _closest_on_poly(P, j, q):
    """Closest point to q on the segments of polyline P next to vertex j."""
    best, bd, bi = P[j], np.linalg.norm(P[j] - q), j
    for a, b in ((j - 1, j), (j, j + 1)):
        if a < 0 or b >= len(P):
            continue
        ab = P[b] - P[a]
        t = np.clip(np.dot(q - P[a], ab) / max(np.dot(ab, ab), 1e-12), 0.0, 1.0)
        c = P[a] + ab * t
        d = np.linalg.norm(c - q)
        if d < bd:
            best, bd, bi = c, d, (a if t < 0.5 else b)
    return best, bd, bi


class Decals:
    def __init__(self):
        self.lines = mk.Mesh()
        self.rivets = mk.Mesh()
        self.marks = mk.Mesh()
        self.panels = mk.Mesh()  # skin inside hatch outlines (source of the "sunk panel" relief; never rendered)
        self.straps = mk.Mesh()  # raised doubler straps (source of the relief)
        self.count = 0
        self.seams = []          # all seam runs: dict(P, N, S, w, fast, closed, end=[status, status])
        self.parts = Parts(SKIN_PARTS)
        self.holes = []          # callables p -> True inside an opening of the skin (no seams there)
        self.log = dict(snapped=0, extended=0, trimmed=0, open=0)

    # -- casting ---------------------------------------------------------
    def _cast(self, S, mode, a, b, sd):
        if mode == "side":
            h = S.cast((a, sd * 6.0, b), (0, -sd, 0), front_only=True)
        elif mode == "inner":               # the face that looks at the centre plane
            h = S.cast((a, 0.0, b), (0, sd, 0), front_only=True)
        elif mode == "top":
            h = S.cast((a, sd * b, 8.0), (0, 0, -1), front_only=True)
        elif mode == "bottom":
            h = S.cast((a, sd * b, -2.0), (0, 0, 1), front_only=True)
        elif mode == "front":               # a = y, b = z, looking aft
            h = S.cast((8.0, sd * a, b), (-1, 0, 0), front_only=True)
        else:
            raise ValueError(mode)
        if h is not None and (self.parts.inside(h[0], h[1], S.names) or self._hole(h[0])):
            return None
        return h

    def _hole(self, p):
        return any(f(p) for f in self.holes)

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

    # -- seams -----------------------------------------------------------
    def _seam(self, S, run, width, fast, hint):
        P = np.array([h[0] for h in run])
        N = np.array([h[1] for h in run])
        closed = len(P) > 3 and np.linalg.norm(P[0] - P[-1]) < 0.015
        self.seams.append(dict(P=P, N=N, S=S, w=width, fast=fast, hint=hint, closed=closed,
                               end=["closed", "closed"] if closed else ["", ""]))

    def line(self, S, pts, mode="side", sd=1, width=0.005, mat="decal", into=None, fast=None,
             hint=(-1.0, 0.0, -0.3)):
        """A seam (or, with `into`, a painted stripe).  Seams are only recorded here; finish()
        joins their ends and builds the ribbons.  fast=(pitch, radius) adds a fastener row
        14 mm beside the seam, on the side given by `hint`."""
        for run in self.runs(S, pts, mode, sd):
            if into is None:
                self._seam(S, run, width, fast, hint)
            else:
                self._ribbon(np.array([h[0] for h in run]), np.array([h[1] for h in run]), width, mat, into)

    def ring(self, S, x, sd=1, z0=None, z1=None, width=0.004, fast=None, into=None, hint=(-1.0, 0.0, 0.0)):
        """Frame seam: the section of the skin with the plane x = const, from the belly centre
        line up to the top centre line (one side).  It runs over every part of S, so the same
        station continues from one part to the next."""
        t, b = S.top(x, 0.0), S.bottom(x, 0.0)
        if t is None or b is None:
            return
        c = np.array([x, 0.0, 0.5 * (t[0][2] + b[0][2])])
        keep = (lambda p: (z0 is None or p[2] >= z0) and (z1 is None or p[2] <= z1))
        self.section(S, c, (0, 0, -1), (0, sd, 0), (0.0, math.pi), width, fast, hint, keep, into=into)

    def strap(self, S, x, sd=1, width=0.07, fast=(0.045, 0.0045)):
        """Raised doubler strap around the skin at station x: two edge joints, a fastener row inside
        each edge and the strap itself (wide ribbon in Decal_Straps, turned into relief by detailmaps)."""
        self.ring(S, x + width / 2, sd, fast=fast, hint=(-1.0, 0.0, 0.0))
        self.ring(S, x - width / 2, sd, fast=fast, hint=(1.0, 0.0, 0.0))
        self.ring(S, x, sd, width=width, into=self.straps)

    def section(self, S, c, u, v, span=(0.0, 2 * math.pi), width=0.004, fast=None, hint=(-1.0, 0.0, 0.0),
                keep=None, n=1500, into=None, mat="paint"):
        """Seam along the section of the skin S with the plane through c spanned by u, v
        (rays are cast towards c, so the section must be star-shaped about c)."""
        c, u, v = np.asarray(c, float), np.asarray(u, float), np.asarray(v, float)
        full = abs(span[1] - span[0] - 2 * math.pi) < 1e-6
        pieces, cur = [], []
        for th in np.linspace(span[0], span[1], n):
            d = u * math.cos(th) + v * math.sin(th)
            h = S.cast(c + d * 5.0, -d, front_only=True)
            ok = h is not None and (keep is None or keep(h[0]))
            if ok and cur and np.linalg.norm(h[0] - cur[-1][0]) > 0.05:
                pieces.append(cur)
                cur = []
            if ok and (self._hole(h[0]) or self.parts.inside(h[0], h[1], S.names) or
                       self.parts.blocked(c + d * 5.0, -d, 5.0 - np.linalg.norm(h[0] - c), h[0], S.names)):
                ok = False
            if not ok:
                if len(cur) > 1:
                    pieces.append(cur)
                cur = []
                continue
            cur.append(h)
        if len(cur) > 1:
            pieces.append(cur)
        if full and len(pieces) > 1 and np.linalg.norm(pieces[0][0][0] - pieces[-1][-1][0]) < 0.05:
            pieces[0] = pieces.pop() + pieces[0]            # the loop was cut at the start angle
        for pc in pieces:
            P = np.array([h[0] for h in pc])
            s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
            if s[-1] < 0.03:
                continue
            k = max(2, int(round(s[-1] / STEP)) + 1)
            idx = np.unique(np.searchsorted(s, np.linspace(0.0, s[-1], k)).clip(0, len(pc) - 1))
            run = [pc[i] for i in idx]
            if full and len(pieces) == 1:
                run.append(run[0])                           # closed loop
            if into is None:
                self._seam(S, run, width, fast, hint)
            else:
                self._ribbon(np.array([h[0] for h in run]), np.array([h[1] for h in run]), width, mat, into,
                             lift=0.0006)

    # -- joining the ends -------------------------------------------------
    def _index(self):
        from scipy.spatial import cKDTree
        self._pts = np.vstack([s["P"] for s in self.seams])
        self._rid = np.concatenate([np.full(len(s["P"]), i) for i, s in enumerate(self.seams)])
        self._loc = np.concatenate([np.arange(len(s["P"])) for s in self.seams])
        self._kd = cKDTree(self._pts)

    def _meet(self, q, i, e, tol):
        """Closest point of another seam (or of a far part of the same seam) within tol of q."""
        best = None
        n_own = len(self.seams[i]["P"])
        for j in self._kd.query_ball_point(q, tol + 0.025):
            r, k = self._rid[j], self._loc[j]
            if r == i and (k < 12 if e == 0 else k > n_own - 13):
                continue
            c, d, _ = _closest_on_poly(self.seams[r]["P"], k, q)
            if d < tol and (best is None or d < best[1]):
                best = (c, d, r)
        return best

    def _trim_stub(self, i, e):
        """Cut back an end that sticks out a few centimetres past a crossing seam."""
        s = self.seams[i]
        P = s["P"] if e == -1 else s["P"][::-1]
        N = s["N"] if e == -1 else s["N"][::-1]
        L = 0.0
        for k in range(len(P) - 2, 0, -1):
            L += np.linalg.norm(P[k + 1] - P[k])
            if L > STUB:
                return False
            for j in self._kd.query_ball_point(P[k], 0.03):
                r = self._rid[j]
                if r == i:
                    continue
                c, d, _ = _closest_on_poly(self.seams[r]["P"], self._loc[j], P[k])
                if d < 0.011:
                    P2 = np.vstack([P[:k], c[None]])
                    N2 = N[:k + 1]
                    s["P"], s["N"] = (P2, N2) if e == -1 else (P2[::-1], N2[::-1])
                    s["end"][e] = "seam"
                    self.log["trimmed"] += 1
                    return True
        return False

    def _extend(self, i, e):
        """March along the skin from end e (0 / -1) of seam i until it reaches another seam,
        the plane of symmetry, another part or a sharp edge."""
        s = self.seams[i]
        S, P, N = s["S"], s["P"], s["N"]
        p, n = P[e].copy(), N[e].copy()
        m = self._meet(p, i, e, SNAP)
        if m is not None:
            return [m[0]], [n], "seam"
        k = min(3, len(P) - 1)
        t = p - (P[k] if e == 0 else P[-1 - k])
        sgn = np.sign(p[1]) if abs(p[1]) > 1e-4 else 0.0
        path, norm, L, turn = [], [], 0.0, 0.0
        while L < MAXEXT:
            t = t - n * np.dot(t, n)
            if np.linalg.norm(t) < 1e-9:
                break
            t /= np.linalg.norm(t)
            q, nq = S.nearest(p + t * MSTEP)
            nq = nq / max(np.linalg.norm(nq), 1e-9)
            if np.linalg.norm(q - p) < 0.3 * MSTEP:
                return path, norm, "edge"
            ang = math.degrees(math.acos(float(np.clip(np.dot(nq, n), -1, 1))))
            if ang > 50.0:
                return path, norm, "edge"
            if sgn and q[1] * sgn <= 0.0:                       # reached the plane of symmetry
                f = p[1] / (p[1] - q[1]) if p[1] != q[1] else 0.0
                c, nc = S.nearest(p + (q - p) * f)
                c[1] = 0.0
                return path + [c], norm + [nq], "sym"
            if self._hole(q):
                return path, norm, "edge"
            who = self.parts.inside(q, nq, S.names)
            if who:                                             # buried under another part: bisect
                a, b = p, q
                for _ in range(5):
                    mid, nm = S.nearest(0.5 * (a + b))
                    if self.parts.inside(mid, nm, S.names):
                        b = mid
                    else:
                        a = mid
                if np.linalg.norm(a - p) > 1e-4:
                    path, norm = path + [a], norm + [nq]
                s.setdefault("who", {})[e] = who
                return path, norm, "part"
            m = self._meet(q, i, e, MEET)
            if m is not None:
                return path + [m[0]], norm + [nq], "seam"
            path.append(q)
            norm.append(nq)
            turn += ang
            t, p, n = q - p, q, nq
            L += MSTEP
        return [], [], ""

    def _apply(self, i, e, path, norm, status):
        s = self.seams[i]
        if path:
            A, B = np.array(path), np.array(norm)
            if e == 0:
                s["P"], s["N"] = np.vstack([A[::-1], s["P"]]), np.vstack([B[::-1], s["N"]])
            else:
                s["P"], s["N"] = np.vstack([s["P"], A]), np.vstack([s["N"], B])
        s["end"][e] = status

    def finish(self):
        """Join seam ends (trim stubs, snap, extend), then build ribbons and fastener rows."""
        if not self.seams:
            return
        self._index()
        for i, s in enumerate(self.seams):
            if s["closed"]:
                continue
            for e in (0, -1):
                if self._trim_stub(i, e):
                    self._index()
        for rnd in range(2):
            for i, s in enumerate(self.seams):
                if s["closed"]:
                    continue
                for e in (0, -1):
                    if s["end"][e]:
                        continue
                    path, norm, st = self._extend(i, e)
                    if not st:
                        continue
                    self.log["snapped" if (st == "seam" and len(path) == 1) else "extended"] += 1
                    self._apply(i, e, path, norm, st)
                    self._index()
        for s in self.seams:
            self.log["open"] += sum(1 for e in s["end"] if not e)
            self._ribbon(s["P"], s["N"], s["w"], "decal", self.lines)
            if s["fast"]:
                self._row(s)

    # -- geometry --------------------------------------------------------
    def _ribbon(self, P, N, width, mat, into, lift=LIFT):
        T = np.gradient(P, axis=0)
        T /= np.maximum(np.linalg.norm(T, axis=1)[:, None], 1e-9)
        B = np.cross(N, T)
        B /= np.maximum(np.linalg.norm(B, axis=1)[:, None], 1e-9)
        L = P + N * lift + B * width / 2
        R = P + N * lift - B * width / 2
        V = np.vstack([L, R])
        n = len(P)
        F = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
        m = mk.Mesh().add(V, F, mat)
        fn = mk.newell(V[list(F[0])])           # make the ribbon face outwards
        if np.dot(fn, N[0]) < 0:
            m.flip()
        into.merge(m)
        self.count += 1

    def _disc(self, p, n, r, mat="rivet"):
        u, v, w = mk.frame_from_dir(n)
        ring = mk.ring_on_frame(mk.circle(r, 6), p + n * (LIFT + 0.0006), u, v)
        m = mk.poly_face(ring, mat)
        fn = mk.newell(m.v[list(m.f[0])])
        if np.dot(fn, n) < 0:
            m.flip()
        self.rivets.merge(m)

    def _row(self, s, off=0.014):
        """Fastener row beside a finished seam (so it starts and ends with the seam)."""
        pitch, r = s["fast"]
        P, N, S = s["P"], s["N"], s["S"]
        d = np.linalg.norm(np.diff(P, axis=0), axis=1)
        a = np.concatenate([[0.0], np.cumsum(d)])
        if a[-1] < 2.5 * pitch:
            return
        T = np.gradient(P, axis=0)
        B = np.cross(N, T)
        B /= np.maximum(np.linalg.norm(B, axis=1)[:, None], 1e-9)
        B = B * np.where(B @ np.asarray(s["hint"], float) < 0, -1.0, 1.0)[:, None]
        k = int((a[-1] - pitch) / pitch) + 1
        for u in np.linspace(0.5 * pitch, a[-1] - 0.5 * pitch, k):
            j = min(int(np.searchsorted(a, u)), len(P) - 1)
            f = 0.0 if j == 0 else (u - a[j - 1]) / max(a[j] - a[j - 1], 1e-9)
            p = P[j] if j == 0 else P[j - 1] + (P[j] - P[j - 1]) * f
            q, nq = S.nearest(p + B[j] * off)
            nq = nq / max(np.linalg.norm(nq), 1e-9)
            if np.dot(nq, N[j]) < 0.5 or self.parts.inside(q, nq, S.names):
                continue
            self._disc(q, nq, r)

    def fasteners(self, S, pts, mode="side", sd=1, pitch=0.06, r=0.0045, mat="rivet", inset=0.0):
        dp = densify(pts, pitch)
        for a, b in dp:
            h = self._cast(S, mode, a, b, sd)
            if h is None:
                continue
            self._disc(h[0], h[1], r, mat)

    def door(self, S, x0, x1, z0, z1, r=0.05, mode="side", sd=1, fast=True, pitch=0.075, panel=True):
        out = rrect(x0, x1, z0, z1, r)
        self.line(S, out, mode, sd, width=0.006)
        if fast:
            ins = 0.022
            self.fasteners(S, rrect(x0 + ins * np.sign(x1 - x0), x1 - ins * np.sign(x1 - x0),
                                    z0 + ins * np.sign(z1 - z0), z1 - ins * np.sign(z1 - z0),
                                    max(r - ins, 0.01)), mode, sd, pitch=pitch, r=0.006)
        if panel:
            self.panel(S, out, mode, sd)

    def hatch(self, S, outline, sd, pitch=0.075, sunk=True):
        """Hatch of the p_hatches table: gap, quick-release screws and (if not cut into the mesh) relief.
        The gap of a sunk hatch runs in the middle of its chamfered rim."""
        P = np.asarray(outline, float)
        q = P[:-1]
        e = np.roll(q, -1, 0) - q
        e /= np.maximum(np.linalg.norm(e, axis=1)[:, None], 1e-9)
        nrm = np.stack([-e[:, 1], e[:, 0]], 1)
        if np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]) < 0:
            nrm = -nrm                                        # inward
        nv = nrm + np.roll(nrm, 1, 0)
        nv /= np.maximum(np.linalg.norm(nv, axis=1)[:, None], 1e-9)

        def inset(d):
            r = q + nv * d
            return np.vstack([r, r[:1]])
        if sunk:
            self.line(S, inset(HT.RIM * 0.5), "side", sd, width=0.004)
        else:
            self.line(S, P, "side", sd, width=0.006)
            self.panel(S, P, "side", sd)
        if pitch:
            self.fasteners(S, inset(0.024), "side", sd, pitch=pitch, r=0.006)

    def panel(self, S, outline, mode, sd):
        """Skin patch inside a closed hatch outline: concentric rings of the outline, cast on the skin."""
        o = densify(outline[:-1] if np.allclose(outline[0], outline[-1]) else outline, 0.03)
        c0 = o.mean(0)
        n = len(o)
        rings = []
        for f in (1.0, 0.86, 0.72, 0.58, 0.44, 0.30, 0.16, 0.04):
            row = []
            for a, b in c0 + (o - c0) * f:
                h = self._cast(S, mode, a, b, sd)
                if h is None:
                    return
                row.append(h[0] + h[1] * 0.0004)
            rings.append(row)
        V = np.array([p for row in rings for p in row])
        F = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
             for k in range(len(rings) - 1) for i in range(n)]
        self.panels.merge(mk.Mesh().add(V, F, "paint"))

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
    global LAST
    D = LAST = Decals()
    if bpy.data.objects.get("Fuselage_Hull") is not None:
        HT.cut_all()                        # sink the hatches into the skin before anything is cast on it
    hull = Surface(prefixes=("Fuselage_Hull",))
    body = Surface(prefixes=("Cowling_Gearbox",))
    shroud = Surface(prefixes=("Cowling_AftShroud",))
    fin = Surface(prefixes=("Tail_Fin",))
    vfin = Surface(prefixes=("Tail_VentralFin",))
    plane = Surface(prefixes=("Tail_Plane",))
    endp = Surface(prefixes=("Tail_Endplate",))
    wings = Surface(prefixes=("Wing_",))
    nac = Surface(prefixes=("Nacelle_L", "Nacelle_R"))

    aft = Surface(prefixes=("Fuselage_Hull", "Cowling_AftShroud"))
    import p_cowling as CW
    D.holes.append(lambda p: p[2] > 2.0 and ((p[0] - CW.OUT_C[0]) / (1.04 * CW.OUT_A)) ** 2 +
                   ((abs(p[1]) - CW.OUT_C[1]) / (1.04 * CW.OUT_B)) ** 2 < 1.0)      # exhaust outlets
    FR = (0.05, 0.0045)                     # fastener row of a frame joint: pitch, radius
    FS = (0.045, 0.0038)                    # ... of a light frame / rib

    # Frame stations (x, m).  One table for the whole airframe: a frame seam is the section of
    # the skin at that station, so it continues from one part to the next and across the belly.
    # Photographs (HAD side views, F-ZWDC) show no frame joints on the tail boom: it is one composite
    # shell with a doubler strap at its root, the edge of the drive-shaft cover, one access panel and
    # a hand hold.  The former boom frames (v1.5: -4.20, -5.00, -5.80) and the frame at 2.95 are gone.
    HULL_FRAMES = ((2.22, FR), (0.72, FR), (0.10, None), (-1.27, FR))
    AFT_FRAMES = ((-2.12, FR), (-2.80, FS), (-3.42, FS))      # hull + exhaust shroud as one skin (R)
    BOOM_STRAP = -3.72                                         # doubler strap at the boom root (photo)

    def EDGE(x):                                               # z of the shaft-cover edge on the boom side
        return 1.84 + (x + 2.91) * (1.435 - 1.84) / (-5.68 + 2.91)

    parts = {"Fuselage_Hull": hull, "Cowling_Gearbox": body}
    for name, part, sides, outline, pitch, sunk, src in HT.HATCHES:
        for sd in sides:
            D.hatch(parts[part], outline, sd, pitch, sunk)
    for sd in (1, -1):
        for x, fs in HULL_FRAMES:
            D.ring(hull, x, sd, fast=fs)
        for x, fs in AFT_FRAMES:
            D.ring(aft, x, sd, fast=fs)
        D.strap(hull, BOOM_STRAP, sd)
        # ---------------- nose and forward fuselage (hull) ----------------
        # the nose bay hatch (p_hatches) follows the joint of the Airbus side view; forward of it the
        # lower joint of the nose cone runs on to the tip
        D.line(hull, [(4.40, 1.25), (4.86, 1.275)], "side", sd)
        D.line(hull, [(3.63, 1.84), (3.655, 1.15), (3.32, 0.85)], "side", sd)
        D.line(hull, ngon(3.22, 0.985, 0.135, 0.085, 8, math.pi / 8), "side", sd)
        D.fasteners(hull, ngon(3.22, 0.985, 0.110, 0.062, 8, math.pi / 8), "side", sd, pitch=0.05)
        D.line(hull, ngon(2.68, 0.97, 0.085, 0.085, 16), "side", sd)
        # ---------------- centre fuselage --------------------------------
        D.line(hull, ngon(-0.30, 1.60, 0.06, 0.06, 12), "side", sd)                  # refuel point
        # ---------------- tail boom ----------------------------------------
        # Photographs of the starboard side: the boom is one shell.  Seen on it are the lower edge
        # of the drive-shaft cover with one transverse joint, an access panel just aft of the root
        # strap, a hand hold at mid length and the slanted joint of the tail section at the fin root.
        # Airbus side view: the deck line under the shroud splits at x = -2.91 into two lines that
        # bound a tapering band on the boom side (edge of the drive-shaft cover) and meet again at
        # the fin-root panel; a slanted joint crosses the band at x = -5.1 .. -5.3.
        D.line(hull, [(-1.27, 2.012), (-2.91, 1.84), (-5.68, 1.435)], "side", sd)           # lower line
        D.line(hull, [(-2.91, 1.84), (-3.84, 1.83), (-5.41, 1.57), (-5.68, 1.435), (-5.97, 1.31)], "side", sd)
        D.line(hull, [(-5.09, 1.87), (-5.31, 1.59)], "side", sd)                             # joint of the band
        D.line(hull, [(-5.98, 1.78), (-5.68, 1.435)], "side", sd)                            # fin-root panel
        for x in (-4.45, -4.75, -5.05):                                              # cover latches
            z = EDGE(x) - 0.035
            D.line(hull, rrect(x - 0.012, x + 0.012, z - 0.028, z + 0.028, 0.006, 2), "side", sd, width=0.004)
        # access panel under the cover edge: three sides, the fourth is the cover edge itself
        D.line(hull, [(-3.84, EDGE(-3.84)), (-3.84, 1.44)], "side", sd, width=0.006, fast=(0.075, 0.006), hint=(-1, 0, 0))
        D.line(hull, [(-3.84, 1.44), (-4.20, 1.44)], "side", sd, width=0.006, fast=(0.075, 0.006), hint=(0, 0, 1))
        D.line(hull, [(-4.20, 1.44), (-4.20, EDGE(-4.20))], "side", sd, width=0.006, fast=(0.075, 0.006), hint=(1, 0, 0))
        D.panel(hull, np.array([(-3.846, EDGE(-3.846) - 0.006), (-3.846, 1.446), (-4.194, 1.446),
                                (-4.194, EDGE(-4.194) - 0.006), (-3.846, EDGE(-3.846) - 0.006)]), "side", sd)
        D.line(hull, rrect(-5.42, -5.24, 1.355, 1.425, 0.03, 4), "side", sd, width=0.006) # hand hold recess
        # joint of the tail section (drawing; the fastener row and its run down to the keel: photo)
        D.line(hull, [(-6.52, 2.08), (-6.66, 1.93), (-5.97, 1.31), (-5.74, 1.10)], "side", sd, fast=FS, hint=(1, 0, 0))
        D.line(hull, ngon(-6.67, 1.64, 0.10, 0.10, 16), "side", sd)
        D.line(hull, ngon(-6.37, 1.34, 0.10, 0.10, 16), "side", sd)
        D.fasteners(hull, ngon(-6.67, 1.64, 0.075, 0.075, 10), "side", sd, pitch=0.045)
        D.fasteners(hull, ngon(-6.37, 1.34, 0.075, 0.075, 10), "side", sd, pitch=0.045)
        D.door(hull, -6.56, -6.71, 1.07, 1.21, 0.012, sd=sd, fast=False)
        D.door(vfin, -6.52, -6.67, 0.69, 0.83, 0.012, sd=sd, fast=False)
        D.line(vfin, [(-5.6, 0.86), (-6.85, 0.95)], "side", sd, width=0.004)
        # ---------------- upper body / doghouse ----------------------------
        D.line(body, [(0.57, 2.985), (-1.53, 2.945)], "side", sd, fast=(0.06, 0.0045), hint=(0, 0, -1))
        D.line(body, [(0.18, 2.975), (0.42, 2.24)], "side", sd)
        D.line(body, [(0.57, 2.98), (0.57, 2.24)], "side", sd)
        for (x, z) in ((0.30, 2.875), (0.465, 2.775), (0.46, 2.41)):                 # filler / check points (drawing)
            D.line(body, ngon(x, z, 0.045, 0.045, 12), "side", sd, width=0.004)
        D.line(body, rrect(0.48, 0.35, 2.51, 2.70, 0.03, 3), "side", sd, width=0.006)   # small hatch (drawing + photo)
        D.line(body, [(-0.63, 2.95), (-0.83, 3.50)], "side", sd)
        D.line(body, [(-0.83, 3.47), (-1.30, 3.33)], "side", sd)
        # roof: the same stations as the side seams, so they turn the corner and meet
        D.line(body, [(0.30, 0.02), (0.30, 0.40)], "top", sd)
        D.line(body, [(-0.83, 0.02), (-0.83, 0.40)], "top", sd)
        D.line(body, [(-1.30, 0.02), (-1.30, 0.36)], "top", sd)
        D.line(body, [(0.30, 0.20), (-1.30, 0.20)], "top", sd, width=0.004)
        # ---------------- exhaust shroud ----------------------------------
        D.line(shroud, [(-1.60, 2.45), (-3.85, 2.10)], "side", sd, width=0.004, fast=(0.07, 0.0045),
               hint=(0, 0, -1))
        D.line(shroud, [(-1.60, 0.52), (-2.12, 0.50)], "top", sd, width=0.004)
        # ---------------- wings: ribs are sections, so they close around the leading edge ----
        for y in (0.74, 1.10, 1.42, 1.76, 2.04):
            t, b = wings.top(0.25, sd * y), wings.bottom(0.25, sd * y)
            D.section(wings, (0.25, sd * y, 0.5 * (t[0][2] + b[0][2])), (1, 0, 0), (0, 0, 1), fast=FS,
                      hint=(0, sd, 0))
        for mode in ("top", "bottom"):
            D.line(wings, [(0.30, 0.62), (0.18, 2.15)], mode, sd, width=0.004)         # spar line
        D.line(wings, rrect(0.42, 0.12, 1.16, 1.36, 0.03), "top", sd, width=0.004)
        D.line(wings, rrect(0.36, 0.08, 1.50, 1.70, 0.03), "top", sd, width=0.004)
        # ---------------- tail plane ribs and end plate joints (sections) ------------------
        for y in (0.30, 0.75):
            t, b = plane.top(-7.32, sd * y), plane.bottom(-7.32, sd * y)
            D.section(plane, (-7.32, sd * y, 0.5 * (t[0][2] + b[0][2])), (1, 0, 0), (0, 0, 1))
        for z in (1.55, 1.95):
            a, b = endp.cast((-7.6 - 0.4 * (z - 1.55), sd * 6.0, z), (0, -sd, 0)), None
            if a is not None:
                D.section(endp, (a[0][0], sd * 1.20, z), (1, 0, 0), (0, 1, 0))
    # ---------------- fin (R: rib / spar layout): ribs as sections around the fin ----------
    for z, xc in ((2.25, -7.25), (2.75, -7.75), (3.20, -8.20)):
        D.section(fin, (xc, 0.0, z), (1, 0, 0), (0, 1, 0), fast=FS, hint=(0, 0, -1))
    for sd in (1, -1):
        D.line(fin, [(-7.02, 1.95), (-8.28, 3.42)], "side", sd, width=0.004)
        # ---------------- belly ---------------------------------------------
        D.line(hull, [(3.32, 0.0), (3.32, 0.42)], "bottom", sd, width=0.004)
        D.line(hull, [(3.32, 0.27), (-2.12, 0.27)], "bottom", sd, width=0.004)
        D.door(hull, 1.9, 1.2, 0.03, 0.20, 0.03, mode="bottom", sd=sd, fast=False)

    D.finish()
    print("decals: joins", D.log)

    # ---------------- markings ------------------------------------------------
    for sd in (1, -1):
        # tail-rotor danger arrow on the fin side
        D.line(fin, [(-7.05, 2.02), (-7.55, 2.02)], "side", sd, width=0.035, mat="red", into=D.marks)
        D.line(fin, [(-7.55, 1.96), (-7.55, 2.08), (-7.66, 2.02), (-7.55, 1.96)], "side", sd, width=0.03,
               mat="red", into=D.marks)
        # walkway / no-step bands on the wing roots (R)
        D.line(wings, [(0.70, 0.66), (-0.20, 0.66)], "top", sd, width=0.03, mat="marking", into=D.marks)

    obj(D.lines, "Decal_PanelLines", sharp_deg=180, weld=0)
    obj(D.rivets, "Decal_Fasteners", sharp_deg=180, weld=0)
    obj(D.marks, "Decal_Markings", sharp_deg=180, weld=0)
    for msh, name in ((D.panels, "_Src_Panels"), (D.straps, "_Src_Straps")):       # relief sources only
        ob = obj(msh, name, sharp_deg=180, weld=0)
        if ob is not None:
            ob.hide_render = True
    print("decals: %d seams, %d fastener tris, %d marking tris" %
          (D.count, D.rivets.tri_count(), D.marks.tri_count()))
