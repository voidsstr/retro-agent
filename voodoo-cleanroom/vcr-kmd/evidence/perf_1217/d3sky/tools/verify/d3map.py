import sys as _s; _s.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
"""Independent DOOM 3 .map (Version 2) parser - brushDef3 / patchDef2 / patchDef3.
Planes are kept exactly as stored: (a b c d). Convention is decided by tests, not here."""
import re, math
import numpy as np

TOK = re.compile(r'"[^"]*"|//[^\n]*|/\*.*?\*/|\(|\)|\{|\}|[^\s(){}"]+', re.S)

def tokens(text):
    for m in TOK.finditer(text):
        t = m.group(0)
        if t.startswith('//') or t.startswith('/*'):
            continue
        yield t

class Brush:
    __slots__ = ('planes', 'mats', 'ent')
class Patch:
    __slots__ = ('mat', 'w', 'h', 'sub', 'pts', 'ent', 'kind')
class Entity:
    def __init__(self):
        self.kv = {}
        self.brushes = []
        self.patches = []
        self.index = -1
    def get(self, k, d=None):
        # keys are case-insensitive in idDict
        for kk, vv in self.kv.items():
            if kk.lower() == k.lower():
                return vv
        return d

def parse_map(path):
    with open(path, 'r', encoding='latin-1') as f:
        text = f.read()
    it = tokens(text)
    first = next(it)
    version = None
    if first.lower() == 'version':
        version = next(it)
        first = next(it)
    ents = []
    t = first
    while True:
        if t is None:
            break
        if t != '{':
            raise ValueError('expected { got %r' % t)
        e = Entity(); e.index = len(ents)
        while True:
            t = next(it)
            if t == '}':
                break
            if t == '{':
                kind = next(it)
                if kind.lower() == 'brushdef3':
                    assert next(it) == '{'
                    b = Brush(); planes = []; mats = []
                    while True:
                        t2 = next(it)
                        if t2 == '}':
                            break
                        assert t2 == '(', t2
                        p = [float(next(it)) for _ in range(4)]
                        assert next(it) == ')'
                        # texture matrix ( ( a b c ) ( d e f ) )
                        assert next(it) == '('
                        for _ in range(2):
                            assert next(it) == '('
                            for _ in range(3): next(it)
                            assert next(it) == ')'
                        assert next(it) == ')'
                        mat = next(it).strip('"')
                        for _ in range(3): next(it)
                        planes.append(p); mats.append(mat)
                    assert next(it) == '}'
                    b.planes = np.array(planes, dtype=np.float64); b.mats = mats; b.ent = e.index
                    e.brushes.append(b)
                elif kind.lower() in ('patchdef2', 'patchdef3'):
                    assert next(it) == '{'
                    p = Patch(); p.kind = kind.lower(); p.ent = e.index
                    p.mat = next(it).strip('"')
                    assert next(it) == '('
                    nums = []
                    while True:
                        t2 = next(it)
                        if t2 == ')':
                            break
                        nums.append(float(t2))
                    w, h = int(nums[0]), int(nums[1])
                    p.w, p.h = w, h
                    p.sub = (int(nums[2]), int(nums[3])) if p.kind == 'patchdef3' else None
                    pts = np.zeros((w, h, 5))
                    assert next(it) == '('
                    for i in range(w):
                        assert next(it) == '('
                        for j in range(h):
                            assert next(it) == '('
                            pts[i, j] = [float(next(it)) for _ in range(5)]
                            assert next(it) == ')'
                        assert next(it) == ')'
                    assert next(it) == ')'
                    assert next(it) == '}'
                    assert next(it) == '}'
                    p.pts = pts
                    e.patches.append(p)
                else:
                    raise ValueError('unknown primitive %r' % kind)
            else:
                k = t.strip('"'); v = next(it).strip('"')
                e.kv[k] = v
        ents.append(e)
        t = next(it, None)
    return version, ents

def ent_origin(e):
    o = e.get('origin')
    if not o:
        return np.zeros(3)
    v = [float(x) for x in o.split()]
    while len(v) < 3: v.append(0.0)
    return np.array(v[:3])

def ent_axis(e):
    """Rows = images of local x,y,z (idMat3 convention). Returns R with columns = those rows,
    so world = R @ local + origin."""
    r = e.get('rotation')
    if r:
        v = [float(x) for x in r.split()]
        M = np.array(v).reshape(3, 3)
        return M.T.copy(), 'rotation'
    a = e.get('angle')
    if a is not None:
        yaw = math.radians(float(a))
        c, s = math.cos(yaw), math.sin(yaw)
        M = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1.0]])
        return M.T.copy(), 'angle'
    return np.eye(3), None
