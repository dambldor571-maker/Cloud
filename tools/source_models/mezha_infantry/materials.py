# Procedural surface materials: HexCam print, gear fabrics, polymer, rubber.
# Every function works on flat arrays of surface points and returns
# (base colour sRGB 0..1, roughness, metallic, micro height in metres).
import numpy as np
from sdf import *
import rig


def hexc(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32) / 255.0


# HexCam anchors: sand, khaki, sage/olive, earth brown, cocoa, cream
HEX_PAL = [hexc(c) for c in ('#B09E79', '#8C885D', '#686E46', '#805F48', '#483E30', '#D3C49C')]
PACK_PAL = [0.58 * c + 0.42 * hexc('#77775A') for c in HEX_PAL]
HEX_PITCH = 0.0074   # centre-to-centre distance of the hexagons (m)

C = dict(
    vest=hexc('#5F6243'), vest_side=hexc('#585B3E'), vest_strap=hexc('#5A5D40'), velcro=hexc('#66684C'),
    webbing=hexc('#686B49'), pouch=hexc('#5A5D40'), pouch_flap=hexc('#5D6042'), clasp=hexc('#262724'),
    magazine=hexc('#2E3032'), belt=hexc('#54573B'), belt_web=hexc('#636646'), buckle=hexc('#151515'),
    grenade=hexc('#5A6040'), grenade_fuze=hexc('#3B3C36'), ochre=hexc('#B98A2E'),
    med_field=hexc('#3C402E'), med_cross=hexc('#E7E0C9'), tab_red=hexc('#D9472B'),
    pack_strap=hexc('#5B5E41'), pack_web=hexc('#55583C'), zip_pull=hexc('#242523'), zipper=hexc('#2C2D29'),
    helmet_piping=hexc('#5B5D41'), helmet_plate=hexc('#2F3133'), helmet_rail=hexc('#4F5339'), helmet_pad=hexc('#5B5E41'),
    ear_cup=hexc('#50543A'), cushion=hexc('#1E1F1D'), headset_arm=hexc('#2A2B28'),
    goggle_frame=hexc('#3A3E36'), goggle_strap=hexc('#41453A'), lens=hexc('#17232F'),
    balaclava=hexc('#3B3F2C'),
    glove=hexc('#37393B'), glove_olive=hexc('#565B3F'), glove_pad=hexc('#28292A'), glove_cuff=hexc('#1D1E1F'),
    knee_cap=hexc('#8B8159'), knee_backing=hexc('#3E412F'), knee_strap=hexc('#4A4D36'),
    suede=hexc('#8A6A45'), boot_reinf=hexc('#6C5033'), boot_stay=hexc('#80623F'), boot_tongue=hexc('#775C3D'),
    lace=hexc('#5E4930'), sole=hexc('#27231F'), boot_fabric=hexc('#9C8259'), boot_collar=hexc('#72573A'),
    armband=np.array([0.94, 0.94, 0.94], dtype=np.float32),
    dust=hexc('#B7A686'),
)
# roughness, metallic, kind of surface
SURF = dict(
    vest=(0.88, 0, 'nylon'), vest_side=(0.88, 0, 'nylon'), vest_strap=(0.88, 0, 'nylon'), velcro=(0.97, 0, 'velcro'),
    webbing=(0.84, 0, 'web'), pouch=(0.88, 0, 'nylon'), pouch_flap=(0.88, 0, 'nylon'), clasp=(0.55, 0, 'polymer'),
    magazine=(0.48, 0, 'polymer'), belt=(0.88, 0, 'nylon'), belt_web=(0.84, 0, 'web'), buckle=(0.5, 0, 'polymer'),
    grenade=(0.55, 0, 'polymer'), grenade_fuze=(0.45, 0.6, 'polymer'), ochre=(0.55, 0, 'polymer'),
    med_field=(0.9, 0, 'nylon'), med_cross=(0.9, 0, 'nylon'), tab_red=(0.85, 0, 'web'),
    pack_strap=(0.88, 0, 'nylon'), pack_web=(0.84, 0, 'web'), zip_pull=(0.6, 0, 'polymer'), zipper=(0.6, 0, 'web'),
    helmet_piping=(0.88, 0, 'web'), helmet_plate=(0.5, 0, 'polymer'), helmet_rail=(0.58, 0, 'polymer'), helmet_pad=(0.9, 0, 'nylon'),
    ear_cup=(0.56, 0, 'polymer'), cushion=(0.75, 0, 'rubber'), headset_arm=(0.5, 0, 'polymer'),
    goggle_frame=(0.62, 0, 'polymer'), goggle_strap=(0.86, 0, 'web'), lens=(0.10, 0.25, 'glass'),
    balaclava=(0.93, 0, 'knit'),
    glove=(0.82, 0, 'knit'), glove_olive=(0.85, 0, 'nylon'), glove_pad=(0.62, 0, 'rubber'), glove_cuff=(0.86, 0, 'knit'),
    knee_cap=(0.6, 0, 'polymer'), knee_backing=(0.9, 0, 'nylon'), knee_strap=(0.86, 0, 'web'),
    suede=(0.93, 0, 'suede'), boot_reinf=(0.9, 0, 'suede'), boot_stay=(0.9, 0, 'suede'), boot_tongue=(0.88, 0, 'nylon'),
    lace=(0.85, 0, 'web'), sole=(0.78, 0, 'rubber'), boot_fabric=(0.88, 0, 'nylon'), boot_collar=(0.92, 0, 'suede'),
    armband=(0.9, 0, 'cloth'),
)


# ------------------------------------------------------------------ HexCam
def _hex_cells(u, v, pitch):
    """Nearest hexagon centre (pointy-top grid) and integer cell ids."""
    q = (np.sqrt(3.0) / 3.0 * u - v / 3.0) / (pitch / np.sqrt(3.0))
    r = (2.0 / 3.0 * v) / (pitch / np.sqrt(3.0))
    s = -q - r
    rq, rr, rs = np.round(q), np.round(r), np.round(s)
    dq, dr, ds = np.abs(rq - q), np.abs(rr - r), np.abs(rs - s)
    m1 = (dq > dr) & (dq > ds)
    m2 = (~m1) & (dr > ds)
    rq = np.where(m1, -rr - rs, rq)
    rr = np.where(m2, -rq - rs, rr)
    size = pitch / np.sqrt(3.0)
    cu = size * np.sqrt(3.0) * (rq + rr / 2.0)
    cv = size * 1.5 * rr
    return cu, cv, rq.astype(np.int64), rr.astype(np.int64)


_Q = {}


def _quant(seed, scale, octv):
    """Thresholds of the camo noise by coverage quantile (cached)."""
    key = (seed, scale, octv)
    if key not in _Q:
        rng = np.random.default_rng(5)
        s = rng.uniform(0, 40, (2, 60000)).astype(np.float32)
        _Q[key] = np.sort(fbm2(s[0], s[1], octv, seed))
    return _Q[key]


def _blob(cu, cv, scale, seed, cover, octv=3):
    """Organic mask covering roughly `cover` of the surface."""
    n = fbm2(cu / scale + 13.7, cv / scale + 4.1, octv, seed)
    q = _quant(seed, scale, octv)
    return n > q[int((1.0 - cover) * (len(q) - 1))]


def hexcam(u, v, seed=0, pal=HEX_PAL, pitch=HEX_PITCH):
    """HexCam: adjoining hexagons without outlines; neighbouring cells group
    into broad organic masses with stepped edges and single-cell accents."""
    cu, cv, iq, ir = _hex_cells(u.astype(np.float64), v.astype(np.float64), pitch)
    cu = cu.astype(np.float32); cv = cv.astype(np.float32)
    j = hash2(iq, ir, seed + 1)
    ju = cu + (j - 0.5) * 0.012; jv = cv + (hash2(iq, ir, seed + 2) - 0.5) * 0.012
    idx = np.zeros(len(cu), dtype=np.int64)                 # sand base
    idx[_blob(ju, jv, 0.150, seed + 10, 0.42)] = 1          # khaki
    idx[_blob(ju, jv, 0.170, seed + 20, 0.31)] = 2          # sage / dry olive
    idx[_blob(ju, jv, 0.135, seed + 30, 0.21)] = 3          # earth brown
    idx[_blob(ju, jv, 0.080, seed + 40, 0.105)] = 4         # deep cocoa
    idx[_blob(ju, jv, 0.045, seed + 50, 0.040, 2)] = 5      # sparse cream
    acc = hash2(iq, ir, seed + 3)
    pick = (hash2(iq, ir, seed + 4) * 6).astype(np.int64) % 6
    idx = np.where(acc < 0.028, pick, idx)                   # scattered single cells
    col = np.stack(pal)[idx]
    col = col * (0.975 + 0.05 * hash2(iq, ir, seed + 6))[:, None]
    return col


def _loft_uv(loft, P, grow=0.0):
    th, t, q = loft.coords(P[:, 0], P[:, 1], P[:, 2])
    a, b, _, _ = loft.params(t)
    r = (a + b) * 0.5 + grow * np.maximum(F(loft.t0) - t, 0)
    return th * r, t


def box_uv(P, N, o=None, R=None):
    """Planar projection along the dominant normal axis (in a local frame)."""
    if R is not None:
        x, y, z = to_local(P[:, 0], P[:, 1], P[:, 2], o, R)
        Rf = R.astype(F)
        nx, ny, nz = N @ Rf[:, 0], N @ Rf[:, 1], N @ Rf[:, 2]
    else:
        x, y, z = P[:, 0], P[:, 1], P[:, 2]
        nx, ny, nz = N[:, 0], N[:, 1], N[:, 2]
    ax = np.argmax(np.stack([np.abs(nx), np.abs(ny), np.abs(nz)]), axis=0)
    u = np.where(ax == 0, z, x)
    v = np.where(ax == 1, z, y)
    return u, v, ax


def panel_uv(body, P, N):
    """Garment panel parameterisation (metres) and a panel id.  The print
    keeps its scale and shifts at the cut seams between panels."""
    name = body.name
    X, Y, Z = P[:, 0], P[:, 1], P[:, 2]
    if name == 'shirt':
        lofts = [rig.torso_loft, rig.UA_R, rig.FA_R, rig.UA_L, rig.FA_L]
        d = np.stack([rig.trunk(X, Y, Z)] + [l(X, Y, Z) for l in lofts[1:]])
    elif name == 'trousers':
        lofts = [rig.TH_R, rig.SK_R, rig.TH_L, rig.SK_L]
        dr, dl = rig.TH_R(X, Y, Z), rig.TH_L(X, Y, Z)
        big = np.full_like(dr, 9.0)
        right = dr < dl
        d = np.stack([np.where(right, dr, big), np.where(right, rig.SK_R(X, Y, Z), big),
                      np.where(~right, dl, big), np.where(~right, rig.SK_L(X, Y, Z), big)])
        # everything above the knees belongs to the thigh panels
        up = Y > 0.60
        d[1] = np.where(up, 9.0, d[1]); d[3] = np.where(up, 9.0, d[3])
    elif name == 'helmet':
        u, v, ax = box_uv(P, N, rig.HEAD_C, rig.R_HEAD)
        return u + ax * 0.37, v + ax * 0.53, ax + 20
    elif name == 'backpack':
        u, v, ax = box_uv(P, N)
        return u + ax * 0.41, v + ax * 0.29, ax + 30
    else:
        u, v, ax = box_uv(P, N)
        return u, v, ax + 40
    if name == 'shirt':
        # sleeves start below the shoulder joint; the cap of the shoulder belongs to the body panels
        for i, l in ((1, rig.UA_R), (3, rig.UA_L)):
            _, _, t = l.local(X, Y, Z)
            d[i] = np.where(t < 0.015, 9.0, d[i])
    pid = np.argmin(d, axis=0)
    u = np.zeros(len(P), dtype=F); v = np.zeros(len(P), dtype=F)
    for i, l in enumerate(lofts):
        m = pid == i
        if not m.any():
            continue
        uu, vv = _loft_uv(l, P[m])
        if name == 'trousers' and i in (0, 2):
            # above the hip joint wrap round a vertical axis through the hip,
            # so the print does not pinch at the fly
            hip = rig.J['hipR' if i == 0 else 'hipL']
            a0, b0, _, _ = l.params(np.zeros(1, dtype=F))
            th2 = np.arctan2((X[m] - F(hip[0])) / a0, (Z[m] - F(hip[2])) / b0)
            t2 = -(Y[m] - F(hip[1]))
            up = t2 < 0
            uu = np.where(up, th2 * (a0 + b0) * 0.5, uu); vv = np.where(up, t2, vv)
        u[m] = uu + i * 0.731; v[m] = vv + i * 0.317
    if name == 'shirt':
        # shoulders: separate yoke panels cut flat, so the print is not stretched over the slope
        _, _, q = rig.torso_loft.coords(X, Y, Z)
        m = (pid == 0) & (((N[:, 1] > 0.55) & (Y > 1.43)) | ((q > 1.22) & (Y > 1.40)))
        if m.any():
            bu, bv, ax = box_uv(P[m], N[m])
            u[m] = bu + 3.3 + ax * 0.61; v[m] = bv + 1.1 + ax * 0.47; pid[m] = 5 + ax
    return u, v, pid


# ---------------------------------------------------------------- surfaces
def micro(kind, u, v, P):
    """Sub-millimetre relief (m) and a brightness factor for the weave."""
    if kind == 'ripstop':
        p = 0.0052
        fu = np.abs((u / p) % 1.0 - 0.5); fv = np.abs((v / p) % 1.0 - 0.5)
        line = np.maximum(sstep(0.42, 0.5, fu), sstep(0.42, 0.5, fv))
        grain = vnoise3(P[:, 0] * 900, P[:, 1] * 900, P[:, 2] * 900, 3) - 0.5
        return 0.00010 * line + 0.00005 * grain, 1.0 - 0.035 * line + 0.03 * grain
    if kind in ('nylon', 'web'):
        p = 0.0030 if kind == 'nylon' else 0.0024
        w = np.sin(u * (2 * np.pi / p)) * np.sin(v * (2 * np.pi / p))
        if kind == 'web':
            w = 0.5 * w + 0.5 * np.sin(v * (2 * np.pi / 0.0021))
        return 0.00011 * w, 1.0 + 0.035 * w
    if kind == 'velcro':
        g = vnoise3(P[:, 0] * 1300, P[:, 1] * 1300, P[:, 2] * 1300, 5) - 0.5
        return 0.00028 * g, 1.0 + 0.16 * g
    if kind == 'knit':
        w = np.sin(u * (2 * np.pi / 0.0026)) * (0.6 + 0.4 * np.sin(v * (2 * np.pi / 0.0026)))
        return 0.00010 * w, 1.0 + 0.04 * w
    if kind == 'suede':
        g = fbm3(P[:, 0] * 700, P[:, 1] * 700, P[:, 2] * 700, 2, 7) - 0.5
        return 0.00012 * g, 1.0 + 0.10 * g
    if kind == 'cloth':
        w = np.sin(u * (2 * np.pi / 0.0022)) * np.sin(v * (2 * np.pi / 0.0022))
        return 0.00008 * w, 1.0 + 0.04 * w
    if kind == 'rubber':
        g = vnoise3(P[:, 0] * 500, P[:, 1] * 500, P[:, 2] * 500, 9) - 0.5
        return 0.00006 * g, 1.0 + 0.04 * g
    g = vnoise3(P[:, 0] * 300, P[:, 1] * 300, P[:, 2] * 300, 9) - 0.5   # polymer, glass
    return 0.00002 * g, 1.0 + 0.02 * g


FABRIC = ('nylon', 'web', 'velcro', 'knit', 'suede', 'cloth', 'ripstop')


def shade(body, P, N, lap, lab, names):
    n = len(P)
    base = np.zeros((n, 3), dtype=F); rough = np.full(n, 0.85, dtype=F)
    metal = np.zeros(n, dtype=F); height = np.zeros(n, dtype=F)
    fabric = np.zeros(n, dtype=bool)
    for i, tag in enumerate(names):
        m = lab == i
        if not m.any():
            continue
        p, nn = P[m], N[m]
        if tag in ('hexcam', 'helmet_cover', 'pack', 'pack_pocket'):
            u, v, pid = panel_uv(body, p, nn)
            sub = tag.startswith('pack')
            col = np.zeros((len(p), 3), dtype=F)
            for k in np.unique(pid):
                mk = pid == k
                col[mk] = hexcam(u[mk], v[mk], seed=int(k) * 101 + 7, pal=PACK_PAL if sub else HEX_PAL)
            h, br = micro('ripstop' if not sub else 'nylon', u, v, p)
            r, me, kind = 0.92, 0.0, 'ripstop'
        else:
            u, v, _ = box_uv(p, nn)
            r, me, kind = SURF[tag]
            col = np.broadcast_to(C[tag], (len(p), 3)).copy()
            h, br = micro(kind, u, v, p)
            # tonal variation so large panels are not flat
            col *= (0.93 + 0.14 * fbm3(p[:, 0] * 9, p[:, 1] * 9, p[:, 2] * 9, 3, 77 + i))[:, None]
            if tag in ('vest', 'vest_side', 'belt_web', 'pack_web', 'webbing'):
                # woven bands with bar-tack stitches
                th, t, q = rig.torso_loft.coords(p[:, 0], p[:, 1], p[:, 2])
                a, b, _, _ = rig.torso_loft.params(t)
                ua = th * (a + b) * 0.5
                tack = sstep(0.42, 0.47, np.abs((ua / 0.038) % 1.0 - 0.5))
                if tag in ('vest', 'vest_side'):
                    row = ((p[:, 1] - 1.192) / 0.0445) % 1.0
                    web = sstep(0.0, 0.05, row) * sstep(0.58, 0.53, row)
                    if tag == 'vest':
                        web = web * sstep(1.385, 1.375, p[:, 1])
                    col *= (1.0 + 0.07 * web - 0.16 * web * tack)[:, None]
                    h = h + 0.0006 * web - 0.0004 * web * tack
                elif tag == 'belt_web':
                    col *= (1.0 - 0.18 * tack)[:, None]
                    h = h - 0.0005 * tack
        col = col * br[:, None]
        base[m] = col; rough[m] = r; metal[m] = me; height[m] = h
        fabric[m] = kind in FABRIC
    # fading on fold ridges / worn edges, slight darkening in creases
    k = np.clip(lap / 260.0, -1.0, 1.0)
    wear = np.where(fabric, 0.075 * k, 0.05 * k + 0.16 * np.clip(k - 0.25, 0, 1) ** 2)
    base *= (1.0 + wear)[:, None]
    rough = np.clip(rough + np.where(fabric, 0.0, -0.06 * np.clip(k, 0, 1)), 0.05, 1.0)
    # restrained dry dust: soles and lower boots, knees, lower cloth, upward faces
    y = P[:, 1]
    patch = fbm3(P[:, 0] * 24, P[:, 1] * 24, P[:, 2] * 24, 3, 99)
    dust = 0.60 * np.clip(1.0 - y / 0.11, 0, 1) ** 1.3 + 0.16 * np.clip(1.0 - y / 0.50, 0, 1)
    if body.group == 'KneePads':
        dust = dust + 0.22
    dust = dust + 0.07 * np.clip(N[:, 1] - 0.55, 0, 1) * (y < 1.7)
    dust = np.clip(dust * (0.35 + 1.3 * patch), 0, 0.75)
    if body.group in ('GogglesLens',):
        dust *= 0.0
    base = base * (1 - dust[:, None]) + C['dust'] * dust[:, None]
    rough = np.clip(rough + 0.25 * dust, 0.05, 1.0)
    return np.clip(base, 0, 1), rough, metal, height
