"""Doom 3 .map (Version 2) parser: entities, brushDef3 brushes, patchDef2/3 patches.

Conventions (established and checked in check_convention()):
  * brushDef3 side = ( a b c d ) : plane a*x + b*y + c*z + d = 0, normal (a,b,c)
    points OUT of the brush; a point is inside the brush when a*x+b*y+c*z+d <= 0
    for every side.
  * brushDef3 planes of a non-worldspawn entity are stored in the entity's LOCAL
    frame (relative to its "origin", unrotated); world = origin + local * R where R
    is the "rotation" key (rows) or the yaw from "angle".
  * patch control points are stored in WORLD coordinates for the identity rotation
    (idMapPatch::Parse subtracts the origin again when it loads them); for a rotated
    entity world = origin + (p - origin) * R.
All input is treated as data.
"""
import math
import re
import numpy as np

TOK = re.compile(r'"([^"]*)"|(//[^\n]*)|([{}()])|([^\s{}()"]+)')


def tokens(text):
    for m in TOK.finditer(text):
        if m.group(2) is not None:
            continue
        if m.group(1) is not None:
            yield ('s', m.group(1))
        elif m.group(3) is not None:
            yield ('p', m.group(3))
        else:
            yield ('w', m.group(4))


class Entity:
    __slots__ = ('idx', 'kv', 'brushes', 'patches')

    def __init__(self, idx):
        self.idx = idx
        self.kv = {}
        self.brushes = []   # list of list of (a,b,c,d,material)
        self.patches = []   # list of (material, w, h, pts[w][h][3])

    def get(self, k, default=None):
        return self.kv.get(k.lower(), default)


def parse_map(path):
    with open(path, 'rb') as f:
        text = f.read().decode('latin-1')
    it = tokens(text)
    ents = []
    # header
    t = next(it)
    if t[1].lower() == 'version':
        next(it)
        t = next(it)
    while True:
        if t is None:
            break
        if t != ('p', '{'):
            raise ValueError('expected { got %r' % (t,))
        ent = Entity(len(ents))
        while True:
            t = next(it)
            if t == ('p', '}'):
                break
            if t == ('p', '{'):
                kind = next(it)[1]
                if kind.lower() == 'brushdef3':
                    assert next(it) == ('p', '{')
                    sides = []
                    while True:
                        t = next(it)
                        if t == ('p', '}'):
                            break
                        assert t == ('p', '('), t
                        a = float(next(it)[1]); b = float(next(it)[1])
                        c = float(next(it)[1]); d = float(next(it)[1])
                        assert next(it) == ('p', ')')
                        # texture matrix ( ( x x x ) ( x x x ) )
                        assert next(it) == ('p', '(')
                        for _ in range(2):
                            assert next(it) == ('p', '(')
                            for _ in range(3):
                                next(it)
                            assert next(it) == ('p', ')')
                        assert next(it) == ('p', ')')
                        mat = next(it)[1]
                        for _ in range(3):
                            next(it)
                        sides.append((a, b, c, d, mat))
                    assert next(it) == ('p', '}')
                    ent.brushes.append(sides)
                elif kind.lower() in ('patchdef2', 'patchdef3'):
                    assert next(it) == ('p', '{')
                    mat = next(it)[1]
                    assert next(it) == ('p', '(')
                    info = []
                    while True:
                        t = next(it)
                        if t == ('p', ')'):
                            break
                        info.append(float(t[1]))
                    w, h = int(info[0]), int(info[1])
                    assert next(it) == ('p', '(')
                    pts = np.zeros((w, h, 3))
                    for j in range(w):
                        assert next(it) == ('p', '(')
                        for i in range(h):
                            assert next(it) == ('p', '(')
                            v = [float(next(it)[1]) for _ in range(5)]
                            assert next(it) == ('p', ')')
                            pts[j, i] = v[:3]
                        assert next(it) == ('p', ')')
                    assert next(it) == ('p', ')')
                    assert next(it) == ('p', '}')
                    assert next(it) == ('p', '}')
                    ent.patches.append((mat, w, h, pts))
                else:
                    raise ValueError('unknown primitive %s' % kind)
            else:
                key = t[1]
                val = next(it)[1]
                ent.kv[key.lower()] = val
        ents.append(ent)
        try:
            t = next(it)
        except StopIteration:
            t = None
    return ents


def ent_transform(ent):
    """returns origin (3,), M (3x3, columns = rotation rows) with world = o + M @ local"""
    o = np.zeros(3)
    if ent.kv.get('classname') != 'worldspawn' and 'origin' in ent.kv:
        o = np.array([float(x) for x in ent.kv['origin'].split()[:3]])
    R = np.eye(3)
    if 'rotation' in ent.kv:
        v = [float(x) for x in ent.kv['rotation'].split()]
        if len(v) == 9:
            R = np.array(v).reshape(3, 3)
    elif 'angle' in ent.kv:
        a = math.radians(float(ent.kv['angle']))
        if a != 0.0:
            R = np.array([[math.cos(a), math.sin(a), 0.0],
                          [-math.sin(a), math.cos(a), 0.0],
                          [0.0, 0.0, 1.0]])
    return o, R.T.copy()


def brush_vertices(planes):
    """planes: (n,4) array a,b,c,d (inside: dot <= 0). Returns (k,3) vertices."""
    n = len(planes)
    N = planes[:, :3]
    D = planes[:, 3]
    verts = []
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                A = N[[i, j, k]]
                det = np.linalg.det(A)
                if abs(det) < 1e-9:
                    continue
                p = np.linalg.solve(A, -D[[i, j, k]])
                if np.all(N @ p + D <= 0.05):
                    verts.append(p)
    if not verts:
        return np.zeros((0, 3))
    return np.array(verts)


def bezier_patch_tris(pts, sub=4):
    """pts: (w,h,3) control grid. Returns (m,3,3) triangles.
    Biquadratic sub-patches when w and h are odd, else bilinear."""
    w, h = pts.shape[0], pts.shape[1]
    tris = []
    if w >= 3 and h >= 3 and w % 2 == 1 and h % 2 == 1:
        u = np.linspace(0, 1, sub + 1)
        B = np.stack([(1 - u) ** 2, 2 * u * (1 - u), u ** 2], axis=1)  # (sub+1,3)
        for pj in range(0, w - 1, 2):
            for pi in range(0, h - 1, 2):
                C = pts[pj:pj + 3, pi:pi + 3]  # (3,3,3)
                G = np.einsum('ua,vb,abk->uvk', B, B, C)  # (sub+1,sub+1,3)
                for a in range(sub):
                    for b in range(sub):
                        p00, p10 = G[a, b], G[a + 1, b]
                        p01, p11 = G[a, b + 1], G[a + 1, b + 1]
                        tris.append((p00, p10, p11))
                        tris.append((p00, p11, p01))
    else:
        for a in range(w - 1):
            for b in range(h - 1):
                p00, p10 = pts[a, b], pts[a + 1, b]
                p01, p11 = pts[a, b + 1], pts[a + 1, b + 1]
                tris.append((p00, p10, p11))
                tris.append((p00, p11, p01))
    if not tris:
        return np.zeros((0, 3, 3))
    return np.array(tris)
