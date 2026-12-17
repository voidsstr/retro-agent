"""Minimal LWO2 / ASE readers for Doom 3 static models (triangles + surface names).

LWO: Doom 3 swaps LightWave's Y and Z (x=pos0, y=pos2, z=pos1) and uses the surface
(TAGS) name as the material name.  ASE: vertices are used as stored; the material
name is the diffuse *BITMAP path from 'base/' on, without extension.
Files are parsed as data only.
"""
import os
import re
import struct

import numpy as np


def _read_s0(buf, off):
    end = buf.index(b'\0', off)
    s = buf[off:end].decode('latin-1')
    n = end - off + 1
    if n % 2:
        n += 1
    return s, off + n


def _read_vx(buf, off):
    if buf[off] == 0xFF:
        v = struct.unpack('>I', buf[off:off + 4])[0] & 0x00FFFFFF
        return v, off + 4
    return struct.unpack('>H', buf[off:off + 2])[0], off + 2


def load_lwo(path):
    with open(path, 'rb') as f:
        buf = f.read()
    if buf[:4] != b'FORM' or buf[8:12] not in (b'LWO2', b'LWOB'):
        raise ValueError('not an LWO2 file: %s' % path)
    if buf[8:12] == b'LWOB':
        raise ValueError('LWOB not supported: %s' % path)
    end = 8 + struct.unpack('>I', buf[4:8])[0]
    off = 12
    tags = []
    layers = []   # each: dict(points=ndarray, polys=list of lists, ptag=dict)
    cur = None
    while off + 8 <= end:
        cid = buf[off:off + 4]
        size = struct.unpack('>I', buf[off + 4:off + 8])[0]
        data_off = off + 8
        data = buf[data_off:data_off + size]
        if cid == b'TAGS':
            o = 0
            while o < len(data):
                s, o = _read_s0(data, o)
                tags.append(s)
        elif cid == b'LAYR':
            cur = {'points': np.zeros((0, 3)), 'polys': [], 'ptag': {}, 'ptype': None}
            layers.append(cur)
        elif cid == b'PNTS':
            if cur is None:
                cur = {'points': np.zeros((0, 3)), 'polys': [], 'ptag': {}, 'ptype': None}
                layers.append(cur)
            pts = np.frombuffer(data, dtype='>f4').reshape(-1, 3).astype(np.float64)
            cur['points'] = pts
        elif cid == b'POLS':
            ptype = data[:4]
            o = 4
            polys = []
            while o < len(data):
                nv = struct.unpack('>H', data[o:o + 2])[0] & 0x03FF
                o += 2
                idx = []
                for _ in range(nv):
                    v, o = _read_vx(data, o)
                    idx.append(v)
                polys.append(idx)
            cur['polys'] = polys
            cur['ptype'] = ptype
        elif cid == b'PTAG':
            ttype = data[:4]
            o = 4
            if ttype == b'SURF':
                while o < len(data):
                    p, o = _read_vx(data, o)
                    t = struct.unpack('>H', data[o:o + 2])[0]
                    o += 2
                    cur['ptag'][p] = t
        off = data_off + size + (size & 1)
    parts = []
    names = []
    for L in layers:
        if L['ptype'] not in (b'FACE',):
            continue
        P = np.ascontiguousarray(L['points'][:, [0, 2, 1]]) if len(L['points']) else None  # Doom 3: x, z, y
        if P is None:
            continue
        idx = []
        for pi, poly in enumerate(L['polys']):
            if len(poly) < 3:
                continue
            t = L['ptag'].get(pi, 0)
            name = tags[t] if t < len(tags) else ''
            for k in range(1, len(poly) - 1):
                idx.append((poly[0], poly[k], poly[k + 1]))
                names.append(name)
        if idx:
            I = np.asarray(idx, dtype=np.int64)
            if I.max() >= len(P):
                raise ValueError('polygon index %d beyond %d points' % (int(I.max()), len(P)))
            parts.append(P[I])            # (n, 3, 3), vectorised gather
    T = np.concatenate(parts) if parts else np.zeros((0, 3, 3))
    return T, names


_ase_tok = re.compile(r'"[^"]*"|\S+')


def load_ase(path):
    with open(path, 'rb') as f:
        text = f.read().decode('latin-1')
    lines = text.splitlines()
    materials = {}
    # material list: *MATERIAL n { ... *BITMAP "..." }
    cur_mat = None
    depth = 0
    mat_depth = None
    objs = []
    cur = None
    in_mesh = False
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if s.startswith('*MATERIAL ') and s.endswith('{') and cur is None:
            cur_mat = int(s.split()[1])
        elif s.startswith('*BITMAP') and cur_mat is not None and cur_mat not in materials:
            q = s.split('"')
            p = q[1] if len(q) > 1 else ''
            p = p.replace('\\', '/')
            low = p.lower()
            k = low.find('/base/')
            if k >= 0:
                p = p[k + 6:]
            elif low.startswith('base/'):
                p = p[5:]
            p = os.path.splitext(p)[0]
            materials[cur_mat] = p
        elif s.startswith('*GEOMOBJECT'):
            cur = {'verts': [], 'faces': [], 'mat': 0}
            objs.append(cur)
            cur_mat = None
        elif cur is not None:
            if s.startswith('*MESH_VERTEX '):
                p = s.split()
                cur['verts'].append((float(p[2]), float(p[3]), float(p[4])))
            elif s.startswith('*MESH_FACE '):
                m = re.search(r'A:\s*(\d+)\s+B:\s*(\d+)\s+C:\s*(\d+)', s)
                if m:
                    cur['faces'].append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
            elif s.startswith('*MATERIAL_REF'):
                cur['mat'] = int(s.split()[1])
    tris = []
    names = []
    for ob in objs:
        V = np.array(ob['verts']) if ob['verts'] else np.zeros((0, 3))
        name = materials.get(ob['mat'], '')
        for (a, b, c) in ob['faces']:
            if max(a, b, c) < len(V):
                tris.append((V[a], V[b], V[c]))
                names.append(name)
    T = np.array(tris).reshape(-1, 3, 3) if tris else np.zeros((0, 3, 3))
    return T, names


class ModelLib:
    def __init__(self, root):
        self.root = root
        self.index = {}
        for dp, dn, fn in os.walk(root):
            for f in fn:
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, root).replace(os.sep, '/').lower()
                self.index[rel] = full
        self.cache = {}

    def get(self, name):
        key = name.replace('\\', '/').lower()
        if key in self.cache:
            return self.cache[key]
        path = self.index.get(key)
        res = None
        if path:
            try:
                if key.endswith('.lwo'):
                    res = load_lwo(path)
                elif key.endswith('.ase'):
                    res = load_ase(path)
            except Exception as ex:  # report and carry on
                res = ('error', str(ex))
        self.cache[key] = res
        return res
