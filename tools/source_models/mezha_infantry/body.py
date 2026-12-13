# A Body is one voxel grid's worth of modelling operations.  Every union keeps
# its tag (sub-material) so the texture bake can tell the parts apart later.
import numpy as np
from sdf import Grid, S, F


class Body:
    def __init__(self, name, group, h, k=0.0):
        self.name, self.group, self.h = name, group, h
        self.ops = []      # ('u', shape, k, tag, meta) | ('c', shape, k) | ('d', fn, lo, hi)
        self.paints = []   # (shape, tag, meta): painted regions, later entries win
        self.grid = None

    def u(self, shape, tag, k=0.0, **meta):
        self.ops.append(('u', shape, k, tag, meta))
        return self

    def c(self, shape, k=0.0):
        self.ops.append(('c', shape, k))
        return self

    def d(self, fn, lo, hi):
        self.ops.append(('d', fn, np.asarray(lo, float), np.asarray(hi, float)))
        return self

    def paint(self, shape, tag, **meta):
        self.paints.append((shape, tag, meta))
        return self

    def bounds(self):
        los = [o[1].lo for o in self.ops if o[0] == 'u']
        his = [o[1].hi for o in self.ops if o[0] == 'u']
        return np.min(los, axis=0), np.max(his, axis=0)

    def build(self, scale=1.0):
        h = self.h * scale
        lo, hi = self.bounds()
        g = Grid(lo - 6 * h, hi + 6 * h, h)
        for o in self.ops:
            if o[0] == 'u':
                g.apply('u', o[1], o[2])
            elif o[0] == 'c':
                g.apply('c', o[1], o[2])
            else:
                g.displace(o[1], o[2], o[3])
        self.grid = g
        return g

    def tags(self):
        """Ordered list of (tag, meta) used by this body."""
        seen = []
        for o in self.ops:
            if o[0] == 'u' and o[3] not in [t for t, _ in seen]:
                seen.append((o[3], o[4]))
        for sh, tag, meta in self.paints:
            if tag not in [t for t, _ in seen]:
                seen.append((tag, meta))
        return seen

    def label(self, P):
        """Tag index (into the list of unique tags) for each point."""
        names = [t for t, _ in self.tags()]
        P = np.asarray(P, dtype=F)
        X, Y, Z = P[:, 0], P[:, 1], P[:, 2]
        best = np.full(len(P), 1e9, dtype=F)
        lab = np.zeros(len(P), dtype=np.int32)
        for o in self.ops:
            if o[0] != 'u':
                continue
            sh = o[1]
            pad = 0.02 + o[2]
            m = np.all((P >= sh.lo - pad) & (P <= sh.hi + pad), axis=1)
            if not m.any():
                continue
            dd = np.asarray(sh(X[m], Y[m], Z[m]), dtype=F) - F(o[4].get('bias', 0.0))
            idx = np.nonzero(m)[0]
            better = dd < best[idx]
            best[idx[better]] = dd[better]
            lab[idx[better]] = names.index(o[3])
        for sh, tag, meta in self.paints:
            pad = 0.004
            m = np.all((P >= sh.lo - pad) & (P <= sh.hi + pad), axis=1)
            if not m.any():
                continue
            dd = np.asarray(sh(X[m], Y[m], Z[m]), dtype=F)
            idx = np.nonzero(m)[0]
            lab[idx[dd < 0]] = names.index(tag)
        return lab, names
