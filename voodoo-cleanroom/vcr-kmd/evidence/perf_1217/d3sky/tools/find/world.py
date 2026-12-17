"""Build a ray-castable world from a Doom 3 .map + materials (+ optional static models).

Every input file is data; nothing from the extracted tree is executed or imported.
"""
import ctypes
import itertools
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
from mapparse import parse_map, ent_transform, bezier_patch_tris  # noqa: E402
from mtr import load_materials, default_roots  # noqa: E402

PASS, SEAL, OPAQUE, TRANSL = 0, 1, 2, 3

_combo_cache = {}


def combos(n):
    c = _combo_cache.get(n)
    if c is None:
        c = np.array(list(itertools.combinations(range(n), 3)), dtype=np.int64)
        _combo_cache[n] = c
    return c


def brush_verts(P):
    """P: (n,4) planes, inside <= 0.  Returns vertices (k,3)."""
    n = len(P)
    if n < 4:
        return np.zeros((0, 3))
    C = combos(n)
    A = P[C][:, :, :3]            # (m,3,3)
    b = -P[C][:, :, 3]            # (m,3)
    det = np.linalg.det(A)
    ok = np.abs(det) > 1e-9
    if not ok.any():
        return np.zeros((0, 3))
    X = np.linalg.solve(A[ok], b[ok][:, :, None])[:, :, 0]
    dist = X @ P[:, :3].T + P[:, 3]
    inside = np.all(dist <= 0.05, axis=1)
    return X[inside]


def face_polygon(P, verts, i):
    """ordered polygon of face i of a brush (verts from brush_verts)."""
    if len(verts) == 0:
        return None
    d = verts @ P[i, :3] + P[i, 3]
    V = verts[np.abs(d) < 0.1]
    if len(V) < 3:
        return None
    # unique
    V = np.unique(np.round(V, 3), axis=0)
    if len(V) < 3:
        return None
    n = P[i, :3]
    c = V.mean(axis=0)
    u = V[0] - c
    if np.linalg.norm(u) < 1e-6:
        u = V[1] - c
    u = u / np.linalg.norm(u)
    v = np.cross(n, u)
    ang = np.arctan2((V - c) @ v, (V - c) @ u)
    return V[np.argsort(ang)]


def poly_area(V):
    if V is None or len(V) < 3:
        return 0.0
    s = np.zeros(3)
    for k in range(1, len(V) - 1):
        s += np.cross(V[k] - V[0], V[k + 1] - V[0])
    return 0.5 * np.linalg.norm(s)


class MatTable:
    def __init__(self, mats):
        self.mats = mats
        self.names = []
        self.index = {}
        self.cls = []
        self.sky = []
        self.cube = []
        self.psolid = []
        self.rsolid = []

    def get(self, name):
        key = name.lower()
        i = self.index.get(key)
        if i is not None:
            return i
        i = len(self.names)
        self.index[key] = i
        self.names.append(name)
        m = self.mats.get(key)
        if m is None:
            tool = key.startswith('textures/common/') or key.startswith('textures/editor/')
            cls = PASS if tool else OPAQUE
            sky = cube = False
            psolid = not tool
            rsolid = not tool
        else:
            if m.drawn:
                cls = OPAQUE if m.opaque else TRANSL
            else:
                cls = SEAL if (m.solid and not m.areaportal) else PASS
            sky = m.sky
            cube = m.cube
            psolid = m.playerclip
            rsolid = m.solid
        self.cls.append(cls)
        self.sky.append(sky)
        self.cube.append(cube)
        self.psolid.append(psolid)
        self.rsolid.append(rsolid)
        return i


# entity classes whose brushes never render (their brushes carry trigger / clip materials
# anyway; listed so a mis-textured trigger cannot block the view)
NONRENDER_CLASSES = ('trigger_', 'func_portal', 'func_aas_obstacle', 'func_clipmodel',
                     'info_', 'func_aas_portal', 'path_', 'target_', 'ai_')
# doors are treated as open for the reachability flood (still drawn, closed, for the view)
NOCOLLIDE_CLASSES = ('func_door',)


class World:
    def __init__(self, base, mapname, mats=None, models=None, verbose=True):
        self.base = base
        self.mapname = mapname
        if mats is None:
            mats, _ = load_materials(default_roots(base))
        self.mt = MatTable(mats)
        path = os.path.join(base, 'pak000', 'maps', 'game', mapname + '.map')
        self.ents = parse_map(path)
        self._build(models, verbose)

    def _build(self, models, verbose):
        planes = []
        pmat = []
        pstart = []
        pcount = []
        bflags = []
        baabb = []
        bent = []
        self.brush_planes = []
        self.brush_verts = []
        tris = []
        tmat = []
        tflags = []
        tsrc = []
        skipped = {}
        for e in self.ents:
            cls = e.kv.get('classname', '')
            nonrender = any(cls.startswith(p) for p in NONRENDER_CLASSES)
            nocollide = any(cls.startswith(p) for p in NOCOLLIDE_CLASSES)
            if cls != 'worldspawn' and (e.kv.get('noclipmodel', '0') not in ('0', '')
                                        or e.kv.get('solid', '1') == '0'):
                nocollide = True   # idEntity::InitDefaultPhysics builds no clip model
            if not (e.brushes or e.patches):
                continue
            o, M = ent_transform(e)
            for sides in e.brushes:
                P = np.array([s[:4] for s in sides], dtype=np.float64)
                # normalise (they already are, but be safe)
                nrm = np.linalg.norm(P[:, :3], axis=1)
                P = P / nrm[:, None]
                # local -> world: n' = M n ; d' = d - n'.o
                Nw = P[:, :3] @ M.T
                Dw = P[:, 3] - Nw @ o
                Pw = np.column_stack([Nw, Dw])
                V = brush_verts(Pw)
                mids = [self.mt.get(s[4]) for s in sides]
                if len(V) == 0:
                    skipped['degenerate'] = skipped.get('degenerate', 0) + 1
                    continue
                rf = 0 if nonrender else int(any(self.mt.cls[m] != PASS for m in mids))
                cf = int(any(self.mt.psolid[m] for m in mids)) * 2
                if nonrender or nocollide:
                    cf = 0
                pstart.append(len(planes))
                pcount.append(len(sides))
                planes.extend(Pw.tolist())
                pmat.extend(mids)
                bflags.append(rf | cf)
                baabb.append(np.concatenate([V.min(axis=0), V.max(axis=0)]))
                bent.append(e.idx)
                self.brush_planes.append(Pw)
                self.brush_verts.append(V)
            for (mat, w, h, pts) in e.patches:
                if cls != 'worldspawn' and 'origin' in e.kv:
                    pts = o + (pts - o) @ M.T
                T = bezier_patch_tris(pts, sub=4)
                if len(T) == 0:
                    continue
                mid = self.mt.get(mat)
                rf = 0 if nonrender else int(self.mt.cls[mid] != PASS)
                cf = 0 if (nonrender or nocollide) else int(self.mt.psolid[mid]) * 2
                tris.append(T.reshape(-1, 9))
                tmat.extend([mid] * len(T))
                tflags.extend([rf | cf] * len(T))
                tsrc.extend([e.idx] * len(T))
        if models is not None:
            for (T, mids, flags, src) in models:
                tris.append(T.reshape(-1, 9))
                tmat.extend(mids)
                tflags.extend(flags)
                tsrc.extend(src)
        self.planes = np.ascontiguousarray(np.array(planes, dtype=np.float64).reshape(-1, 4))
        self.pmat = np.ascontiguousarray(np.array(pmat, dtype=np.int32))
        self.pstart = np.ascontiguousarray(np.array(pstart, dtype=np.int32))
        self.pcount = np.ascontiguousarray(np.array(pcount, dtype=np.int32))
        self.bflags = np.ascontiguousarray(np.array(bflags, dtype=np.int32))
        self.baabb = np.ascontiguousarray(np.array(baabb, dtype=np.float64).reshape(-1, 6))
        self.bent = np.array(bent, dtype=np.int32)
        if tris:
            self.tri = np.ascontiguousarray(np.concatenate(tris).astype(np.float64))
        else:
            self.tri = np.zeros((0, 9))
        self.tmat = np.ascontiguousarray(np.array(tmat, dtype=np.int32))
        self.tflags = np.ascontiguousarray(np.array(tflags, dtype=np.int32))
        self.tsrc = np.array(tsrc, dtype=np.int32)
        self.matcls = np.ascontiguousarray(np.array(self.mt.cls, dtype=np.int32))
        self.matsky = np.array(self.mt.sky, dtype=bool)
        self.matcube = np.array(self.mt.cube, dtype=bool)
        if verbose:
            print('[%s] brushes %d planes %d tris %d materials %d skipped %s' % (
                self.mapname, len(self.pstart), len(self.planes), len(self.tri), len(self.mt.names), skipped),
                file=sys.stderr)
        self.rc = RC(self)


class RC:
    def __init__(self, w):
        self.w = w
        lib = ctypes.CDLL(os.path.join(HERE, 'librc.so'))
        self.lib = lib
        dp = ctypes.POINTER(ctypes.c_double)
        ip = ctypes.POINTER(ctypes.c_int)
        lib.rc_build.restype = ctypes.c_int
        lib.rc_build.argtypes = [ctypes.c_int, ip, ip, ip, ctypes.c_int, dp, ip, dp,
                                 ctypes.c_int, dp, ip, ip, ctypes.c_int, ip]
        lib.rc_cast.restype = None
        lib.rc_cast.argtypes = [ctypes.c_int, dp, dp, ctypes.c_int, ctypes.c_double,
                                dp, ip, ip, ip, dp, dp, ip, ip]
        lib.rc_points.restype = None
        lib.rc_points.argtypes = [ctypes.c_int, dp, ctypes.c_int, ctypes.c_double, ip]
        lib.rc_allhits.restype = ctypes.c_int
        lib.rc_allhits.argtypes = [dp, dp, ctypes.c_double, ctypes.c_int, dp, dp, ip]
        self._keep = [w.pstart, w.pcount, w.bflags, w.planes, w.pmat, w.baabb, w.tri, w.tmat, w.tflags, w.matcls]
        nn = lib.rc_build(len(w.pstart), _ip(w.pstart), _ip(w.pcount), _ip(w.bflags),
                          len(w.planes), _dp(w.planes), _ip(w.pmat), _dp(w.baabb),
                          len(w.tri), _dp(w.tri), _ip(w.tmat), _ip(w.tflags),
                          len(w.matcls), _ip(w.matcls))
        self.nnodes = nn

    def cast(self, O, D, mode=0, tmax=1e6):
        O = np.ascontiguousarray(np.broadcast_to(O, D.shape), dtype=np.float64)
        D = np.ascontiguousarray(D, dtype=np.float64)
        n = len(D)
        t = np.zeros(n); mat = np.zeros(n, np.int32); cls = np.zeros(n, np.int32)
        ref = np.zeros(n, np.int32); nrm = np.zeros((n, 3)); ot = np.zeros(n)
        omat = np.zeros(n, np.int32); oref = np.zeros(n, np.int32)
        self.lib.rc_cast(n, _dp(O), _dp(D), mode, tmax, _dp(t), _ip(mat), _ip(cls), _ip(ref),
                         _dp(nrm), _dp(ot), _ip(omat), _ip(oref))
        return dict(t=t, mat=mat, cls=cls, ref=ref, n=nrm, ot=ot, omat=omat, oref=oref)

    def points(self, P, mask=1, eps=0.0):
        P = np.ascontiguousarray(P, dtype=np.float64).reshape(-1, 3)
        out = np.zeros(len(P), np.int32)
        self.lib.rc_points(len(P), _dp(P), mask, eps, _ip(out))
        return out

    def allhits(self, o, d, tmax=1e6, maxh=256):
        o = np.ascontiguousarray(o, dtype=np.float64)
        d = np.ascontiguousarray(d, dtype=np.float64)
        ht = np.zeros(maxh); hn = np.zeros((maxh, 3)); hr = np.zeros(maxh, np.int32)
        c = self.lib.rc_allhits(_dp(o), _dp(d), tmax, maxh, _dp(ht), _dp(hn), _ip(hr))
        return ht[:c], hn[:c], hr[:c]


def _dp(a):
    return a.ctypes.data_as(ctypes.POINTER(ctypes.c_double))


def _ip(a):
    return a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))


def view_dirs(yaw_deg, W=64, H=48, fovx=90.0, pitch_deg=0.0):
    """Ray directions through pixel centres of a WxH view, D3 convention:
    forward=(cos yaw, sin yaw, 0) at pitch 0, left=(-sin, cos, 0), up=z.
    fov_y follows from 4:3 (73.74 deg for fov_x 90)."""
    tx = math.tan(math.radians(fovx) / 2.0)
    ty = tx * H / W if False else tx * 0.75  # D3 derives fov_y from a 640x480 view
    y = math.radians(yaw_deg)
    p = math.radians(pitch_deg)
    fwd = np.array([math.cos(y) * math.cos(p), math.sin(y) * math.cos(p), -math.sin(p)])
    left = np.array([-math.sin(y), math.cos(y), 0.0])
    up = np.cross(fwd, left)
    xs = ((np.arange(W) + 0.5) / W * 2.0 - 1.0) * tx      # +x = screen right
    ys = (1.0 - (np.arange(H) + 0.5) / H * 2.0) * ty      # +y = screen up
    X, Y = np.meshgrid(xs, ys)
    D = fwd[None, None, :] + X[..., None] * (-left)[None, None, :] + Y[..., None] * up[None, None, :]
    D /= np.linalg.norm(D, axis=2, keepdims=True)
    return D.reshape(-1, 3)
