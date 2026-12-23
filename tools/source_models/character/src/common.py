"""Shared constants and reference-profile access. All body construction happens in
'reference pixel space' (X = px from the centre line, D = px along the side view, Y = image row)
and is converted to metres at the end."""
import json, os, math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
S = 0.001032          # metres per reference pixel (character ~1.66 m to the top of the hair)
GROUND_Y = 1712.0     # image row of the floor
CXF = 443.5           # centre line in the front view
X0S = 215.0           # side view (arm-forward sheet) column that maps to Y=0
SIDE_SHIFT = 192.0    # the arms-down side sheet is shifted by this many px

_PR = json.load(open(os.path.join(HERE, 'profiles.json')))


def prof(name):
    ys, vs = _PR[name]
    ys = np.array(ys, float); vs = np.array(vs, float)
    ok = ~np.isnan(vs)
    ys = ys[ok]; vs = vs[ok]
    return lambda y: float(np.interp(y, ys, vs))


def W(p):
    """px-space (X, D, Yrow) -> world metres (x, y, z); character faces -Y, Z up."""
    return (p[0] * S, -(p[1] - X0S) * S, (GROUND_Y - p[2]) * S)


def Winv(w):
    return (w[0] / S, X0S - w[1] / S, GROUND_Y - w[2] / S)
