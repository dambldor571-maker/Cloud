# Mesh clean-up, decimation, UV unwrap and texture baking.
import io
import numpy as np
import xatlas
import fast_simplification
from PIL import Image, ImageDraw
from scipy import ndimage, sparse
from scipy.sparse.csgraph import connected_components
import materials

F = np.float32


def drop_specks(v, f, min_verts=40):
    """Remove tiny disconnected fragments left by the iso-surface."""
    n = len(v)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]]])
    g = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n))
    nc, lab = connected_components(g, directed=False)
    cnt = np.bincount(lab, minlength=nc)
    keep_v = cnt[lab] >= min_verts
    keep_f = keep_v[f].all(axis=1)
    f = f[keep_f]
    used = np.zeros(n, dtype=bool); used[f.ravel()] = True
    remap = np.cumsum(used) - 1
    return v[used], remap[f]


def simplify(v, f, target):
    """Gentle quadric decimation in several passes (aggressive settings
    collapse thin parts and move faces off the surface)."""
    v = v.astype(np.float32); f = f.astype(np.int32)
    for it in range(8):
        if len(f) <= target * 1.03:
            break
        n0 = len(f)
        v, f = fast_simplification.simplify(v, f, target_count=int(target), agg=3)
        if len(f) > n0 * 0.98:
            break
    return v.astype(np.float64), f.astype(np.int64)


def unwrap(v, f, size):
    atlas = xatlas.Atlas()
    atlas.add_mesh(v.astype(np.float32), f.astype(np.uint32))
    co = xatlas.ChartOptions()
    co.max_cost = 6.0
    co.normal_deviation_weight = 1.2
    co.max_iterations = 2
    po = xatlas.PackOptions()
    po.resolution = size
    po.padding = 3
    po.bilinear = True
    po.create_image = False
    atlas.generate(chart_options=co, pack_options=po)
    vmap, idx, uv = atlas[0]
    return vmap.astype(np.int64), idx.astype(np.int64), uv.astype(np.float64)


def tangents(v, f, uv, n):
    """Per-vertex tangents (xyz + handedness) for glTF: U to the right,
    V flipped to point up as glTF normal maps expect."""
    p0, p1, p2 = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    st = np.stack([uv[:, 0], 1.0 - uv[:, 1]], axis=1)
    w0, w1, w2 = st[f[:, 0]], st[f[:, 1]], st[f[:, 2]]
    e1, e2 = p1 - p0, p2 - p0
    d1, d2 = w1 - w0, w2 - w0
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    det = np.where(np.abs(det) < 1e-12, 1e-12, det)
    T = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]
    B = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / det[:, None]
    Tv = np.zeros_like(v); Bv = np.zeros_like(v)
    for i in range(3):
        np.add.at(Tv, f[:, i], T); np.add.at(Bv, f[:, i], B)
    Tv = Tv - n * np.einsum('ij,ij->i', Tv, n)[:, None]
    ln = np.linalg.norm(Tv, axis=1)
    bad = ln < 1e-9
    Tv[bad] = np.cross(n[bad], [0.0, 1.0, 0.0]) + 1e-6
    Tv /= np.linalg.norm(Tv, axis=1)[:, None]
    w = np.sign(np.einsum('ij,ij->i', np.cross(n, Tv), Bv))
    w[w == 0] = 1.0
    return np.concatenate([Tv, w[:, None]], axis=1)


def raster(uv, f, size):
    """Triangle id per texel (-1 = empty) and barycentric coordinates."""
    img = Image.new('I', (size, size), 0)
    dr = ImageDraw.Draw(img)
    px = uv * size
    tri = px[f]
    for i in range(len(f)):
        t = tri[i]
        dr.polygon([(t[0, 0], t[0, 1]), (t[1, 0], t[1, 1]), (t[2, 0], t[2, 1])], fill=i + 1, outline=i + 1)
    ids = np.asarray(img, dtype=np.int64) - 1
    ys, xs = np.nonzero(ids >= 0)
    t = ids[ys, xs]
    a, b, c = px[f[t, 0]], px[f[t, 1]], px[f[t, 2]]
    p = np.stack([xs + 0.5, ys + 0.5], axis=1)
    v0, v1, v2 = b - a, c - a, p - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    w1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    w2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    bary = np.stack([1 - w1 - w2, w1, w2], axis=1)
    bary = np.clip(bary, -0.3, 1.3)
    bary /= bary.sum(axis=1)[:, None]
    return ys, xs, t, bary


def dilate(img, mask, it=1):
    """Fill empty texels with the nearest filled one."""
    idx = ndimage.distance_transform_edt(~mask, return_distances=False, return_indices=True)
    return img[idx[0], idx[1]]


class GlobalField:
    """Coarse union of every body, for ambient occlusion."""

    def __init__(self, bodies, h=0.004):
        lo = np.min([b.grid.lo for b in bodies], axis=0) - 0.05
        hi = np.max([b.grid.lo + b.grid.h * (b.grid.n - 1) for b in bodies], axis=0) + 0.05
        self.lo, self.h = lo, h
        n = np.ceil((hi - lo) / h).astype(int) + 1
        self.d = np.full(n, 0.25, dtype=F)
        ax = [lo[i] + h * np.arange(n[i]) for i in range(3)]
        for b in bodies:
            g = b.grid
            glo, ghi = g.lo, g.lo + g.h * (g.n - 1)
            i0 = np.clip(np.ceil((glo - lo) / h).astype(int), 0, n - 1)
            i1 = np.clip(np.floor((ghi - lo) / h).astype(int) + 1, 0, n)
            if np.any(i1 <= i0):
                continue
            sl = tuple(slice(a, c) for a, c in zip(i0, i1))
            X, Y, Z = np.meshgrid(ax[0][sl[0]], ax[1][sl[1]], ax[2][sl[2]], indexing='ij')
            idx = np.stack([(X - glo[0]) / g.h, (Y - glo[1]) / g.h, (Z - glo[2]) / g.h])
            s = ndimage.map_coordinates(g.d, idx, order=1, mode='nearest')
            self.d[sl] = np.minimum(self.d[sl], s)

    def sample(self, P):
        return ndimage.map_coordinates(self.d, ((P - self.lo) / self.h).T, order=1, mode='nearest')

    def ao(self, P, N):
        occ = np.zeros(len(P), dtype=F)
        for hh, w in ((0.008, 0.30), (0.018, 0.28), (0.036, 0.24), (0.07, 0.18)):
            d = self.sample(P + N * hh)
            occ += w * np.clip((hh - d) / hh, 0.0, 1.0)
        return np.clip(1.0 - 1.15 * occ, 0.0, 1.0)


def lap_field(g):
    if getattr(g, '_lap', None) is None:
        sm = ndimage.gaussian_filter(g.d, 1.2)
        g._lap = ndimage.laplace(sm) / (g.h * g.h)
    return g._lap


def to_jpeg(arr, quality):
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format='JPEG', quality=quality, subsampling=0)
    return buf.getvalue()


def bake_group(name, bodies, size, glob, log=print, textures=True):
    """Returns dict with vertex arrays, indices and encoded textures."""
    vs, fs, fb, off = [], [], [], 0
    for bi, b in enumerate(bodies):
        v, f = b.grid.mesh()
        v, f = drop_specks(v, f)
        v, f = simplify(v, f, b.tris)
        err = np.abs(b.grid.sample(v[f].mean(axis=1)))
        if err.max() > 0.004:
            log('  ! %s: decimation error up to %.1f mm' % (b.name, err.max() * 1e3))
        vs.append(v); fs.append(f + off); fb.append(np.full(len(f), bi)); off += len(v)
    V = np.concatenate(vs); Fc = np.concatenate(fs); face_body = np.concatenate(fb)
    if not textures:
        vb = np.zeros(len(V), dtype=np.int64); vb[Fc.ravel()] = np.repeat(face_body, 3)
        N = np.zeros_like(V)
        for bi, b in enumerate(bodies):
            m = vb == bi
            N[m] = b.grid.grad(V[m])
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
        return dict(name=name, v=V, n=N, f=Fc)
    vmap, F2, uv = unwrap(V, Fc, size)
    V2 = V[vmap]
    vb = np.zeros(len(V2), dtype=np.int64); vb[F2.ravel()] = np.repeat(face_body, 3)
    # pull the decimated vertices back onto the surface and take smooth normals from the field
    N2 = np.zeros_like(V2)
    for bi, b in enumerate(bodies):
        m = vb == bi
        g = b.grid.grad(V2[m]); gn = np.maximum(np.linalg.norm(g, axis=1), 1e-9)
        V2[m] = V2[m] - (b.grid.sample(V2[m]) / gn)[:, None] * (g / gn[:, None])
        g = b.grid.grad(V2[m])
        N2[m] = g / np.maximum(np.linalg.norm(g, axis=1), 1e-9)[:, None]
    T2 = tangents(V2, F2, uv, N2)
    ys, xs, tri, bary = raster(uv, F2, size)
    fv = F2[tri]
    P = np.einsum('ij,ijk->ik', bary, V2[fv])
    Ng = np.einsum('ij,ijk->ik', bary, N2[fv]); Ng /= np.maximum(np.linalg.norm(Ng, axis=1), 1e-9)[:, None]
    Tg = np.einsum('ij,ijk->ik', bary, T2[fv][:, :, :3])
    Tg = Tg - Ng * np.einsum('ij,ij->i', Tg, Ng)[:, None]; Tg /= np.maximum(np.linalg.norm(Tg, axis=1), 1e-9)[:, None]
    Bg = np.cross(Ng, Tg) * T2[fv[:, 0], 3][:, None]
    tb = face_body[tri]
    nt = len(P)
    base = np.zeros((nt, 3), dtype=F); rough = np.zeros(nt, dtype=F); metal = np.zeros(nt, dtype=F)
    height = np.zeros(nt, dtype=F); nhi = np.zeros((nt, 3), dtype=F); Ps = np.zeros((nt, 3))
    for bi, b in enumerate(bodies):
        m = tb == bi
        if not m.any():
            continue
        p = P[m]
        g = b.grid.grad(p); gn = np.maximum(np.linalg.norm(g, axis=1), 1e-9)
        p = p - (b.grid.sample(p) / gn)[:, None] * (g / gn[:, None])
        g = b.grid.grad(p); n = g / np.maximum(np.linalg.norm(g, axis=1), 1e-9)[:, None]
        lap = ndimage.map_coordinates(lap_field(b.grid), ((p - b.grid.lo) / b.grid.h).T, order=1, mode='nearest')
        lab, names = b.label(p)
        cb, r, me, h = materials.shade(b, p.astype(F), n.astype(F), lap, lab, names)
        base[m] = cb; rough[m] = r; metal[m] = me; height[m] = h; nhi[m] = n; Ps[m] = p
    ao = glob.ao(Ps, nhi)
    base *= (0.72 + 0.28 * ao)[:, None]
    # tangent-space normal of the full-resolution surface
    nts = np.stack([np.einsum('ij,ij->i', nhi, Tg), np.einsum('ij,ij->i', nhi, Bg), np.einsum('ij,ij->i', nhi, Ng)], axis=1)
    nts[:, 2] = np.maximum(nts[:, 2], 0.08)
    mask = np.zeros((size, size), dtype=bool); mask[ys, xs] = True

    def img_of(vals, ch):
        im = np.zeros((size, size, ch), dtype=F) if ch > 1 else np.zeros((size, size), dtype=F)
        im[ys, xs] = vals
        return dilate(im, mask)
    # micro relief -> extra tilt, using the world size of a texel per triangle
    a3 = 0.5 * np.linalg.norm(np.cross(V2[F2[:, 1]] - V2[F2[:, 0]], V2[F2[:, 2]] - V2[F2[:, 0]]), axis=1)
    pu = uv[F2] * size
    a2 = 0.5 * np.abs((pu[:, 1, 0] - pu[:, 0, 0]) * (pu[:, 2, 1] - pu[:, 0, 1]) - (pu[:, 2, 0] - pu[:, 0, 0]) * (pu[:, 1, 1] - pu[:, 0, 1]))
    mpp = np.sqrt(a3 / np.maximum(a2, 1e-9))[tri]
    H = img_of(height, 1)
    gy, gx = np.gradient(H)
    hs = gx[ys, xs] / np.maximum(mpp, 1e-5); ht = -gy[ys, xs] / np.maximum(mpp, 1e-5)
    nts[:, 0] -= np.clip(hs, -0.6, 0.6); nts[:, 1] -= np.clip(ht, -0.6, 0.6)
    nts /= np.linalg.norm(nts, axis=1)[:, None]
    base_img = (np.clip(img_of(base, 3), 0, 1) * 255 + 0.5).astype(np.uint8)
    nrm_img = (np.clip(img_of(nts * 0.5 + 0.5, 3), 0, 1) * 255 + 0.5).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=1)
    orm_img = (np.clip(img_of(orm, 3), 0, 1) * 255 + 0.5).astype(np.uint8)
    log('  %-12s %6d tris %6d verts  atlas %d  fill %.0f%%' % (name, len(F2), len(V2), size, 100.0 * mask.mean()))
    return dict(name=name, v=V2, n=N2, t=T2, uv=uv, f=F2,
                base=to_jpeg(base_img, 90), normal=to_jpeg(nrm_img, 92), orm=to_jpeg(orm_img, 88),
                images=dict(base=base_img, normal=nrm_img, orm=orm_img))
