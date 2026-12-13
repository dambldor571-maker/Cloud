# Helmet with HexCam cover, ear protection, panoramic goggles.
import numpy as np
from sdf import *
from body import Body
import rig
from rig import hp, R_HEAD, head_local

SHELL_C = (0.0, 0.030, -0.012)
SHELL_R = (0.106, 0.125, 0.127)


def shell():
    return ellipsoid(hp(*SHELL_C), SHELL_R, R_HEAD)


def brim(zl):
    """Height of the helmet edge in head space: brow level in front, lower at the nape."""
    return 0.043 - 0.060 * sstep(0.005, -0.090, zl)


def head_box():
    c = hp(0, 0.02, 0)
    return c - 0.19, c + 0.19


def make_helmet():
    b = Body('helmet', 'Helmet', 0.002)
    sh = shell()
    lo, hi = head_box()

    def edge(X, Y, Z):
        x, y, z = head_local(X, Y, Z)
        return brim(z) - y
    hel = sh.isect(region(edge), 0.004).cut(sh.inflate(-0.012), 0.002)
    for sg in (-1, 1):
        hel = hel.cut(ellipsoid(hp(sg * 0.112, 0.006, -0.010), (0.060, 0.058, 0.052), R_HEAD), 0.006)
    b.u(hel.bounded(lo, hi), 'helmet_cover')

    # piping along the edge of the cover
    def pipe(X, Y, Z):
        x, y, z = head_local(X, Y, Z)
        return np.abs(y - brim(z) - 0.004) - 0.0035
    pp = sh.shell(0.0032).isect(region(pipe), 0.002)
    for sg in (-1, 1):
        pp = pp.cut(ellipsoid(hp(sg * 0.112, 0.006, -0.010), (0.058, 0.056, 0.050), R_HEAD), 0.002)
    b.u(pp.bounded(lo, hi), 'helmet_piping', k=0.001)
    # graphite rectangular detail at the centre of the forehead
    zs = SHELL_C[2] + SHELL_R[2] * np.sqrt(1 - ((0.090 - SHELL_C[1]) / SHELL_R[1]) ** 2)
    b.u(rbox(hp(0, 0.090, zs + 0.001), (0.021, 0.0165, 0.0065), 0.003, R_HEAD @ rot_x(-27)), 'helmet_plate', k=0.001)
    # low-profile olive side pieces
    for sg in (-1, 1):
        rail = sh.inflate(0.0055).isect(rbox(hp(sg * 0.10, 0.071, -0.004), (0.035, 0.0115, 0.056), 0.007, R_HEAD), 0.003)
        b.u(rail.bounded(lo, hi), 'helmet_rail', k=0.001)
    # softly padded rear panel
    pad = sh.inflate(0.0075).isect(rbox(hp(0, 0.040, -0.13), (0.047, 0.030, 0.045), 0.016, R_HEAD), 0.006)
    b.u(pad.bounded(lo, hi), 'helmet_pad', k=0.003)
    return b


def make_headset():
    b = Body('headset', 'Headset', 0.0018)
    for sg in (-1, 1):
        b.u(rbox(hp(sg * 0.089, -0.006, -0.008), (0.012, 0.043, 0.035), 0.011, R_HEAD), 'cushion')
        b.u(rbox(hp(sg * 0.107, -0.006, -0.008), (0.021, 0.047, 0.039), 0.017, R_HEAD), 'ear_cup', k=0.002)
        b.u(rbox(hp(sg * 0.1265, -0.006, -0.008), (0.004, 0.030, 0.023), 0.004, R_HEAD), 'ear_cup', k=0.004)
        b.u(chain([hp(sg * 0.118, 0.026, -0.008), hp(sg * 0.1165, 0.046, -0.010), hp(sg * 0.1105, 0.062, -0.011)], 0.0060, k=0.003),
            'headset_arm', k=0.003)
        b.u(sphere(hp(sg * 0.121, 0.022, -0.008), 0.009), 'headset_arm', k=0.003)
    return b


LENS_R = (0.094, 0.100, 0.120)
PHI_M = 1.10


def _lens_region(shrink=0.0):
    def f(X, Y, Z):
        x, y, z = head_local(X, Y, Z)
        phi = np.arctan2(x / LENS_R[0], z / LENS_R[2])
        pn = phi / PHI_M
        yt = 0.039 - 0.011 * pn * pn
        yb = -0.034 + 0.027 * np.exp(-(phi / 0.21) ** 2) + 0.008 * pn * pn
        gy = np.maximum(y - yt, yb - y)
        gp = (np.abs(phi) - PHI_M) * 0.105
        return smax(gy, gp, 0.014) + shrink
    return region(f)


def make_goggles():
    lo, hi = head_box()
    E = ellipsoid(hp(0, 0.0, 0.0), LENS_R, R_HEAD)
    fr = Body('goggles', 'Goggles', 0.0016)
    reg = _lens_region()
    ring = region(lambda X, Y, Z: np.abs(reg(X, Y, Z)) - 0.0058)
    frame = E.inflate(0.0035).cut(E.inflate(-0.030), 0.003).isect(ring, 0.003)
    fr.u(frame.bounded(lo, hi), 'goggle_frame')
    # elastic strap running back from the temples under the helmet
    skin = rig.head_skin()

    def st(X, Y, Z):
        x, y, z = head_local(X, Y, Z)
        return np.maximum(np.abs(y - 0.004 - 0.02 * sstep(0.04, -0.06, z)) - 0.014, z - 0.066)
    strap = skin.inflate(0.0075).isect(region(st), 0.003)
    fr.u(strap.bounded(lo, hi), 'goggle_strap', k=0.003)
    ln = Body('lens', 'GogglesLens', 0.0014)
    lens = E.shell(0.0020).isect(_lens_region(0.0025), 0.0015)
    ln.u(lens.bounded(lo, hi), 'lens')
    return [fr, ln]
