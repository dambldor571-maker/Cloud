"""Surface relief of panel joints, hatch outlines and fasteners as texture maps.

The decal objects of the master (Decal_PanelLines: ribbons, Decal_Fasteners: hexagons)
are the source.  Each ribbon segment / fastener is projected to the nearest point of the
target meshes, transferred to their UV atlas and rasterised there (supersampled).  From
these coverage maps a height field is built, and from it:

  * a tangent-space normal map (true metric: the UV density of every triangle is used),
  * cavity occlusion and roughness changes for the ORM map,
  * a dirt-darkening factor for the base colour (replaces the former black lines).

Feature classes (heights in metres, real size; the normal strength is exaggerated by
NORMAL_GAIN as usual for game normal maps):

  joint   narrow skin-panel joint, groove 4 mm x 1.0 mm
  door    outline of a removable hatch, groove 6 mm x 1.5 mm
  screw   flush quick-release screw of a hatch: ring groove + slot
  flush   flush fastener in composite skin: shallow dimple
  rivet   raised head on sheet-metal parts (exhaust shroud, engine cowls)
  panel   skin of a hatch that is not cut into the mesh: lies 0.8 mm low (source _Src_Panels)
  strap   doubler strap riveted on the skin: 1.0 mm proud (source _Src_Straps)
  streak  dirt washed down from horizontal seams on the flanks (colour / roughness only)
"""
import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageDraw
from scipy import ndimage

Image.MAX_IMAGE_PIXELS = None

METAL = ("Cowling_AftShroud", "Nacelle", "Exhaust")      # sheet-metal parts: raised rivet heads
JOINT_W, JOINT_D = 0.0040, 0.0010
DOOR_W, DOOR_D = 0.0060, 0.0015
SCREW_RING_D, FLUSH_D, RIVET_H = 0.0005, 0.0003, 0.0007
PANEL_D, STRAP_H = 0.0008, 0.0010
NORMAL_GAIN = 3.0
STREAK_P = 0.5             # share of the 2 cm seam segments on a flank that shed a streak
MIN_LINE = 0.55            # narrowest seam in texels (keeps seams readable on the LOD atlases)
SEED = 571


# ------------------------------------------------------------------ sources --
def read_sources():
    """Centre-line segments of the seam ribbons and centres of the fasteners."""
    segs, fast = [], []
    ob = bpy.data.objects.get("Decal_PanelLines")
    if ob is not None:
        me, M = ob.data, ob.matrix_world
        for p in me.polygons:
            if len(p.vertices) != 4:
                continue
            v = [np.array(M @ me.vertices[i].co) for i in p.vertices]
            a, b = 0.5 * (v[0] + v[3]), 0.5 * (v[1] + v[2])
            w = float(np.linalg.norm(v[0] - v[3]))
            segs.append((a, b, "door" if w > 0.0055 else "joint"))
    ob = bpy.data.objects.get("Decal_Fasteners")
    if ob is not None:
        me, M = ob.data, ob.matrix_world
        n = len(me.vertices)
        co = np.empty(n * 3, np.float64)
        me.vertices.foreach_get("co", co)
        Mw = np.array(M)
        co = co.reshape(-1, 3) @ Mw[:3, :3].T + Mw[:3, 3]
        if n % 7 == 0 and len(me.polygons) * 7 == n * 6:      # triangle fans: 6 rim vertices + centre
            g = co.reshape(-1, 7, 3)
            for k in range(len(g)):
                fast.append((g[k, 6], float(np.linalg.norm(g[k, 0] - g[k, 6]))))
        else:                                                 # n-gons
            for p in me.polygons:
                c = np.array(M @ p.center)
                fast.append((c, float(np.linalg.norm(co[p.vertices[0]] - c))))
    return segs, fast


def read_patches(name):
    """World-space triangles of a relief source object (hidden helper mesh)."""
    ob = bpy.data.objects.get(name)
    if ob is None or len(ob.data.polygons) == 0:
        return np.zeros((0, 3, 3))
    me, M = ob.data, np.array(ob.matrix_world)
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    tv = np.empty(len(me.loop_triangles) * 3, np.int64)
    me.loop_triangles.foreach_get("vertices", tv)
    return co[tv.reshape(-1, 3)]


# ------------------------------------------------------------------ targets --
class Target:
    """World-space triangles of the target objects with their atlas UVs."""

    def __init__(self, objs):
        V, T, UV, names, tri_obj = [], [], [], [], []
        off = 0
        for k, o in enumerate(objs):
            me = o.data
            if me.uv_layers.active is None or len(me.polygons) == 0:
                continue
            me.calc_loop_triangles()
            n = len(me.vertices)
            co = np.empty(n * 3, np.float64)
            me.vertices.foreach_get("co", co)
            M = np.array(o.matrix_world)
            co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
            nt = len(me.loop_triangles)
            tv = np.empty(nt * 3, np.int64)
            tl = np.empty(nt * 3, np.int64)
            me.loop_triangles.foreach_get("vertices", tv)
            me.loop_triangles.foreach_get("loops", tl)
            uv = np.empty(len(me.loops) * 2, np.float64)
            me.uv_layers.active.data.foreach_get("uv", uv)
            uv = uv.reshape(-1, 2)
            V.append(co)
            T.append(tv.reshape(-1, 3) + off)
            UV.append(uv[tl].reshape(-1, 3, 2))
            tri_obj.append(np.full(nt, len(names)))
            names.append(o.name)
            off += n
        self.V = np.vstack(V)
        self.T = np.vstack(T)
        self.UV = np.vstack(UV)
        self.names = names
        self.tri_obj = np.concatenate(tri_obj)
        P = self.V[self.T]
        a3 = 0.5 * np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1)
        e1, e2 = self.UV[:, 1] - self.UV[:, 0], self.UV[:, 2] - self.UV[:, 0]
        a2 = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
        ok = (a2 > 1e-12) & (a3 > 1e-12)
        self.dens = np.where(ok, np.sqrt(a3 / np.maximum(a2, 1e-12)), np.nan)      # metres per UV unit
        self.med = float(np.nanmedian(self.dens))
        self.dens = np.where(np.isnan(self.dens), self.med, self.dens)
        self.bvh = BVHTree.FromPolygons([tuple(v) for v in self.V], [tuple(int(i) for i in t) for t in self.T])
        self.metal = np.array([n.replace("LOD0_", "").replace("LOD1_", "").replace("LOD2_", "").startswith(METAL)
                               for n in names])

    def locate(self, pts, maxd):
        """Nearest surface point: (ok, uv, density, triangle index) for every point."""
        n = len(pts)
        ok = np.zeros(n, bool)
        idx = np.zeros(n, np.int64)
        loc = np.zeros((n, 3))
        for i, p in enumerate(pts):
            h = self.bvh.find_nearest(Vector(p), maxd)
            if h[0] is None:
                continue
            ok[i] = True
            idx[i] = h[2]
            loc[i] = h[0]
        P = self.V[self.T[idx]]
        v0, v1, v2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0], loc - P[:, 0]
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = np.maximum(d00 * d11 - d01 * d01, 1e-18)
        b1 = np.clip((d11 * d20 - d01 * d21) / den, 0, 1)
        b2 = np.clip((d00 * d21 - d01 * d20) / den, 0, 1)
        b0 = 1.0 - b1 - b2
        U = self.UV[idx]
        uv = U[:, 0] * b0[:, None] + U[:, 1] * b1[:, None] + U[:, 2] * b2[:, None]
        return ok, uv, self.dens[idx], idx

    def tri_normal(self, idx):
        P = self.V[self.T[idx]]
        n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        return n / np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-12)

    def density_map(self, res):
        """Metres per UV unit, rasterised per triangle (for the metric of the normal map)."""
        r = min(res, 2048)
        im = Image.new("F", (r, r), 0.0)
        d = ImageDraw.Draw(im)
        px = self.UV.copy()
        px[..., 0] *= r
        px[..., 1] = (1.0 - px[..., 1]) * r
        for t in range(len(px)):
            d.polygon([tuple(px[t, 0]), tuple(px[t, 1]), tuple(px[t, 2])], fill=float(self.dens[t]))
        a = np.asarray(im, np.float32)
        hole = a <= 0
        if hole.any():
            ii = ndimage.distance_transform_edt(hole, return_distances=False, return_indices=True)
            a = a[ii[0], ii[1]]
        if r != res:
            a = np.asarray(Image.fromarray(a, "F").resize((res, res), Image.BILINEAR), np.float32)
        return a


# ---------------------------------------------------------------- rasterise --
class Canvas:
    def __init__(self, res, ss):
        self.res, self.ss, self.R = res, ss, res * ss
        self.im = Image.new("L", (self.R, self.R), 0)
        self.d = ImageDraw.Draw(self.im)

    def xy(self, uv):
        return uv[0] * self.R, (1.0 - uv[1]) * self.R

    def seg(self, uva, uvb, w_px):
        ax, ay = self.xy(uva)
        bx, by = self.xy(uvb)
        w = max(1, int(round(w_px)))
        self.d.line([(ax, ay), (bx, by)], fill=255, width=w)
        if w > 2:
            r = w / 2.0
            for x, y in ((ax, ay), (bx, by)):
                self.d.ellipse([x - r, y - r, x + r, y + r], fill=255)

    def poly(self, uvs):
        self.d.polygon([self.xy(u) for u in uvs], fill=255)

    def shade(self, uva, uvb, w_px, level):
        self.d.line([self.xy(uva), self.xy(uvb)], fill=int(max(1, min(255, level * 255))),
                    width=max(1, int(round(w_px))))

    def disc(self, uv, r_px):
        x, y = self.xy(uv)
        r = max(0.6, r_px)
        self.d.ellipse([x - r, y - r, x + r, y + r], fill=255)

    def ring(self, uv, r_px, w_px):
        x, y = self.xy(uv)
        self.d.ellipse([x - r_px, y - r_px, x + r_px, y + r_px], outline=255, width=max(1, int(round(w_px))))

    def slot(self, uv, r_px, ang, w_px):
        x, y = self.xy(uv)
        dx, dy = math.cos(ang) * r_px, math.sin(ang) * r_px
        self.d.line([(x - dx, y - dy), (x + dx, y + dy)], fill=255, width=max(1, int(round(w_px))))

    def get(self):
        """Coverage in [0, 1] at the final resolution; the canvas is released."""
        a = np.asarray(self.im.reduce(self.ss) if self.ss > 1 else self.im, np.float32) / 255.0
        self.im = self.d = None
        return a


def build(objs, res, ss=None, maxd=0.012, log=print):
    """Coverage maps of all feature classes in the UV atlas of objs."""
    if ss is None:
        ss = max(1, min(8, 16384 // res))
    tg = Target(objs)
    segs, fast = read_sources()
    rng = np.random.default_rng(SEED)
    out = {"res": res, "dens": tg.density_map(res), "med": tg.med}
    mpp = tg.med / res                                    # metres per texel (typical)
    log("detail: %d targets, %.2f mm/texel at %d, %d seam segments, %d fasteners, supersample %d" %
        (len(tg.names), mpp * 1000, res, len(segs), len(fast), ss))

    # --- seams
    A = np.array([s[0] for s in segs])
    B = np.array([s[1] for s in segs])
    oka, uva, da, _ = tg.locate(A, maxd)
    okb, uvb, db, _ = tg.locate(B, maxd)
    L3 = np.linalg.norm(B - A, axis=1)
    for kind, width in (("joint", JOINT_W), ("door", DOOR_W)):
        cv = Canvas(res, ss)
        n = 0
        for i, s in enumerate(segs):
            if s[2] != kind:
                continue
            dens = 0.5 * (da[i] + db[i])
            w_px = max(width / dens * cv.R, MIN_LINE * ss)
            if oka[i] and okb[i]:
                duv = np.linalg.norm(uvb[i] - uva[i])
                if duv <= 2.5 * L3[i] / min(da[i], db[i]) + 2.0 / cv.R:
                    cv.seg(uva[i], uvb[i], w_px)          # both ends on the same UV island
                    n += 1
                    continue
            for ok, uv in ((oka[i], uva[i]), (okb[i], uvb[i])):   # island border: stamp the ends
                if ok:
                    cv.disc(uv, w_px / 2.0)
        out[kind] = cv.get()
        log("detail: %s segments drawn %d" % (kind, n))

    # --- fasteners
    C = np.array([f[0] for f in fast])
    R = np.array([f[1] for f in fast])
    okc, uvc, dc, ic = tg.locate(C, maxd)
    metal = tg.metal[tg.tri_obj[ic]]
    kinds = np.where(R > 0.0055, 0, np.where(metal, 2, 1))        # 0 screw, 1 flush, 2 rivet
    ang = rng.uniform(0, math.pi, len(fast))
    ring, slot, head = Canvas(res, ss), Canvas(res, ss), Canvas(res, ss)
    flush, rivet = Canvas(res, ss), Canvas(res, ss)
    for i in range(len(fast)):
        if not okc[i]:
            continue
        r_px = R[i] / dc[i] * ring.R
        if kinds[i] == 0:
            head.disc(uvc[i], r_px)
            ring.ring(uvc[i], r_px, 0.0012 / dc[i] * ring.R)
            slot.slot(uvc[i], r_px * 0.62, ang[i], 0.0011 / dc[i] * ring.R)
        elif kinds[i] == 1:
            flush.disc(uvc[i], max(r_px * 0.9, 0.45 * ss))
        else:
            rivet.disc(uvc[i], r_px * 0.9)
    out["ring"], out["slot"], out["head"] = ring.get(), slot.get(), head.get()
    out["flush"], out["rivet"] = flush.get(), rivet.get()

    # --- sunk panels and raised straps (filled regions)
    for key, src in (("panel", "_Src_Panels"), ("strap", "_Src_Straps")):
        T3 = read_patches(src)
        cv = Canvas(res, ss)
        n = 0
        if len(T3):
            okp, uvp, dp, _ = tg.locate(T3.reshape(-1, 3), maxd)
            okp, uvp, dp = okp.reshape(-1, 3), uvp.reshape(-1, 3, 2), dp.reshape(-1, 3)
            for i in range(len(T3)):
                if not okp[i].all():
                    continue
                e3 = max(np.linalg.norm(T3[i, 0] - T3[i, 1]), np.linalg.norm(T3[i, 1] - T3[i, 2]),
                         np.linalg.norm(T3[i, 2] - T3[i, 0]))
                e2 = max(np.linalg.norm(uvp[i, 0] - uvp[i, 1]), np.linalg.norm(uvp[i, 1] - uvp[i, 2]),
                         np.linalg.norm(uvp[i, 2] - uvp[i, 0]))
                if e2 <= 2.5 * e3 / dp[i].min() + 2.0 / cv.R:      # one UV island
                    cv.poly(uvp[i])
                    n += 1
        out[key] = cv.get()
        log("detail: %s triangles drawn %d of %d" % (key, n, len(T3)))

    # --- dirt streaks below horizontal seams on the flanks
    cv = Canvas(res, ss)
    ns = 0
    if len(segs):
        r2 = np.random.default_rng(SEED + 7)
        u_p, u_j = r2.uniform(0, 1, len(segs)), r2.uniform(0, 1, len(segs))
        u_len = np.clip(r2.lognormal(math.log(0.06), 0.6, len(segs)), 0.02, 0.24)
        u_w = r2.uniform(0.006, 0.015, len(segs))
        u_a = r2.uniform(0.35, 1.0, len(segs))
        mid = A + (B - A) * u_j[:, None]
        okm, _, _, im = tg.locate(mid, maxd)
        nm = tg.tri_normal(im)
        tan = (B - A) / np.maximum(L3[:, None], 1e-9)
        pick = okm & (u_p < STREAK_P) & (np.abs(nm[:, 2]) < 0.55) & (np.abs(tan[:, 2]) < 0.5)
        down = np.array([0.0, 0.0, -1.0])
        step = 0.015
        for i in np.nonzero(pick)[0]:
            p, n = mid[i].copy(), nm[i]
            path = [p.copy()]
            for k in range(int(u_len[i] / step) + 1):
                d = down - n * float(down @ n)
                ld = np.linalg.norm(d)
                if ld < 0.3:
                    break
                h = tg.bvh.find_nearest(Vector(p + d / ld * step), 0.02)
                if h[0] is None:
                    break
                p, n = np.array(h[0]), np.array(h[1])
                path.append(p.copy())
            if len(path) < 2:
                continue
            path = np.array(path)
            okq, uvq, dq, _ = tg.locate(path, maxd)
            m = len(path) - 1
            for k in range(m):
                if not (okq[k] and okq[k + 1]):
                    continue
                if np.linalg.norm(uvq[k + 1] - uvq[k]) > 2.5 * step / min(dq[k], dq[k + 1]) + 2.0 / cv.R:
                    continue
                a = u_a[i] * (1.0 - k / m) ** 1.4
                cv.shade(uvq[k], uvq[k + 1], max(u_w[i] / dq[k] * cv.R * (1.0 - 0.5 * k / m), ss * 0.8), a)
            ns += 1
    out["streak"] = cv.get()
    log("detail: %d dirt streaks" % ns)
    log("detail: fasteners placed %d of %d (screw %d, flush %d, rivet %d)" %
        (int(okc.sum()), len(fast), int((okc & (kinds == 0)).sum()), int((okc & (kinds == 1)).sum()),
         int((okc & (kinds == 2)).sum())))
    return out


# -------------------------------------------------------------------- maps --
def _blur(a, sigma):
    return ndimage.gaussian_filter(a, sigma, mode="nearest") if sigma > 0 else a


def height(m):
    """Height field in metres (negative = below the skin)."""
    h = -JOINT_D * _blur(m["joint"], 0.6) - DOOR_D * _blur(m["door"], 0.6)
    h += -SCREW_RING_D * _blur(m["ring"], 0.5) - 0.0004 * _blur(m["slot"], 0.4)
    h += -FLUSH_D * _blur(m["flush"], 0.8)
    h += RIVET_H * _blur(m["rivet"], 0.9)
    s = max(1.0, m["res"] / 4096.0)
    h += -PANEL_D * _blur(m["panel"], 1.0 * s) + STRAP_H * _blur(m["strap"], 1.0 * s)
    return h.astype(np.float32)


def normal(m, gain=NORMAL_GAIN):
    """Tangent-space normal (OpenGL convention, +Y = +V) as an RGB float array in [0, 1]."""
    h = height(m)
    res = m["res"]
    mpp = m["dens"] / res                                 # metres per texel
    gy, gx = np.gradient(h)                               # image rows run downwards = -V
    nx = -gx / mpp * gain
    ny = gy / mpp * gain
    nz = np.ones_like(nx)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / ln, ny / ln, nz / ln], -1) * 0.5 + 0.5


def blend_normal(base, detail):
    """Whiteout blend of two encoded tangent-space normal maps."""
    b = base[..., :3] * 2.0 - 1.0
    d = detail * 2.0 - 1.0
    n = np.stack([b[..., 0] + d[..., 0], b[..., 1] + d[..., 1], b[..., 2] * d[..., 2]], -1)
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6)
    return n * 0.5 + 0.5


def _groove(m):
    return np.clip(m["joint"] * 0.85 + m["door"], 0, 1)


def shade_color(c, m):
    """Dirt in the joints and around the fasteners instead of drawn black lines."""
    g = _groove(m)
    scale = max(1.0, m["res"] / 2048.0)
    halo = np.clip(_blur(g, 2.0 * scale) * 2.4, 0, 1)
    f = 1.0 - 0.68 * np.clip(_blur(g, 0.45), 0, 1)
    f *= 1.0 - 0.15 * halo
    f *= 1.0 - 0.30 * np.clip(m["ring"] + m["slot"], 0, 1) - 0.07 * m["head"]
    f *= 1.0 - 0.30 * _blur(m["flush"], 0.5)
    rv = m["rivet"]
    f *= 1.0 - 0.20 * np.clip(_blur(rv, 1.2 * scale) * 1.6 - rv, 0, 1)      # dirt ring around the head
    f = f + 0.05 * rv                                                         # slightly rubbed head
    # dirt along the edges of straps and sunk panels, washed-down streaks under seams
    for key, k in (("strap", 0.16), ("panel", 0.10)):
        b = _blur(m[key], 1.6 * scale)
        f *= 1.0 - k * np.clip(4.0 * b * (1.0 - b), 0, 1)
    st = np.clip(_blur(m["streak"], 0.9 * scale), 0, 1)
    f *= 1.0 - 0.17 * st
    out = c * f[..., None]
    out = out * (1.0 - 0.10 * st[..., None]) + np.array([0.16, 0.14, 0.11], np.float32) * (0.10 * st[..., None])
    return np.clip(out, 0, 1)


def shade_orm(o, m):
    g = np.clip(_blur(_groove(m), 0.7), 0, 1)
    scale = max(1.0, m["res"] / 2048.0)
    o = o.copy()
    cav = 1.0 - 0.60 * g - 0.35 * np.clip(m["ring"] + m["slot"] + _blur(m["flush"], 0.5), 0, 1)
    cav -= 0.25 * np.clip(_blur(m["rivet"], 1.2 * scale) * 1.6 - m["rivet"], 0, 1)
    o[..., 0] = np.clip(o[..., 0] * np.clip(cav, 0.2, 1.0), 0, 1)
    rough = o[..., 1] + 0.10 * g - 0.10 * m["head"] - 0.06 * m["rivet"]
    rough = rough + 0.07 * np.clip(_blur(m["streak"], 0.9 * scale), 0, 1)
    for key in ("strap", "panel"):
        b = _blur(m[key], 1.6 * scale)
        o[..., 0] = o[..., 0] * (1.0 - 0.22 * np.clip(4.0 * b * (1.0 - b), 0, 1))
    o[..., 1] = np.clip(rough, 0.05, 1.0)
    return o


def coverage(m):
    """Texels covered by any feature (to skip atlases without seams or fasteners)."""
    return float(sum(m[k].sum() for k in ("joint", "door", "ring", "flush", "rivet", "panel", "strap")))


def encode_normal(n):
    return Image.fromarray(np.clip(n * 255.0 + 0.5, 0, 255).astype(np.uint8))
