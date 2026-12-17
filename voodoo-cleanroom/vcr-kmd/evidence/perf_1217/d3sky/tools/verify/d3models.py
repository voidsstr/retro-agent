"""Independent LWO2 and ASE readers -> (vertices[N,3], triangles[M,3], material name per triangle)."""
import sys as _s; _s.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import struct, re
import numpy as np

def canon(name):
    n = name.replace('\\', '/')
    out = []
    last_dot = -1
    for i, c in enumerate(n):
        if c == '.':
            last_dot = i
        out.append(c.lower() if c != '.' else c)
    s = ''.join(out)
    if last_dot != -1:
        s = s[:last_dot]
    return s

def _s0(data, off):
    end = data.index(b'\0', off)
    s = data[off:end].decode('latin-1')
    l = end - off + 1
    if l & 1: l += 1
    return s, off + l

def _vx(data, off):
    if data[off] == 0xFF:
        return struct.unpack('>I', data[off:off+4])[0] & 0x00FFFFFF, off + 4
    return struct.unpack('>H', data[off:off+2])[0], off + 2

def load_lwo(path, stats=None):
    data = open(path, 'rb').read()
    assert data[:4] == b'FORM' and data[8:12] == b'LWO2', path
    end = 12 + struct.unpack('>I', data[4:8])[0] - 4 + 4
    off = 12
    tags = []
    layers = []   # each: dict(pts=..., polys=[(type, [idx...])], ptag={poly:tag})
    cur = None
    while off + 8 <= len(data):
        cid = data[off:off+4]; size = struct.unpack('>I', data[off+4:off+8])[0]
        body = data[off+8:off+8+size]
        off += 8 + size + (size & 1)
        if cid == b'TAGS':
            o = 0
            while o < len(body):
                s, o = _s0(body, o)
                tags.append(s)
        elif cid == b'LAYR':
            cur = {'pts': np.zeros((0, 3)), 'polys': [], 'ptag': {}}
            layers.append(cur)
        elif cid == b'PNTS':
            if cur is None:
                cur = {'pts': np.zeros((0, 3)), 'polys': [], 'ptag': {}}; layers.append(cur)
            cur['pts'] = np.frombuffer(body, dtype='>f4').astype(np.float64).reshape(-1, 3)
        elif cid == b'POLS':
            ptype = body[:4]; o = 4
            base = len(cur['polys'])
            while o < len(body):
                nv = struct.unpack('>H', body[o:o+2])[0] & 0x03FF; o += 2
                idx = []
                for _ in range(nv):
                    v, o = _vx(body, o); idx.append(v)
                cur['polys'].append((ptype, idx))
            cur['pols_base'] = base
        elif cid == b'PTAG':
            ptype = body[:4]; o = 4
            if ptype == b'SURF':
                while o < len(body):
                    p, o = _vx(body, o)
                    t = struct.unpack('>H', body[o:o+2])[0]; o += 2
                    cur['ptag'][p] = t
    V = []; T = []; M = []; vbase = 0
    for L in layers:
        pts = L['pts']
        # DOOM 3: x = pos[0], y = pos[2], z = pos[1]
        pts = pts[:, [0, 2, 1]]
        for pi, (ptype, idx) in enumerate(L['polys']):
            if ptype != b'FACE' or len(idx) < 3:
                continue
            mat = canon(tags[L['ptag'][pi]]) if pi in L['ptag'] and L['ptag'][pi] < len(tags) else '_default'
            for k in range(1, len(idx) - 1):
                T.append((vbase + idx[0], vbase + idx[k], vbase + idx[k+1])); M.append(mat)
        V.append(pts); vbase += len(pts)
    if stats is not None:
        stats['layers'] = len(layers)
    V = np.vstack(V) if V else np.zeros((0, 3))
    return V, np.array(T, dtype=np.int64).reshape(-1, 3), M

def ase_matname(bitmap):
    p = bitmap.replace('\\', '/')
    # first complete directory named exactly "base" (strstr is case-sensitive)
    i = 0
    while True:
        j = p.find('base', i)
        if j < 0:
            return canon(p)
        c1 = p[j-1] if j > 0 else ''
        c2 = p[j+4] if j + 4 < len(p) else ''
        if c1 == '/' and c2 == '/':
            return canon(p[j+5:])
        i = j + 1

def load_ase(path, stats=None):
    txt = open(path, 'r', encoding='latin-1').read()
    toks = re.findall(r'"[^"]*"|\{|\}|[^\s{}]+', txt)
    i = 0; n = len(toks)
    materials = {}   # index -> name ; submaterials -> dict
    objects = []
    def skip_block(i):
        depth = 0
        while i < n:
            if toks[i] == '{': depth += 1
            elif toks[i] == '}':
                depth -= 1
                if depth == 0: return i + 1
            i += 1
        return i
    def parse_material(i):
        # toks[i] == '{'
        depth = 0; name = None; subs = {}
        j = i
        while j < n:
            t = toks[j]
            if t == '{': depth += 1
            elif t == '}':
                depth -= 1
                if depth == 0: return j + 1, name, subs
            elif t == '*BITMAP' and depth == 2 and name is None:
                name = ase_matname(toks[j+1].strip('"'))
            elif t == '*SUBMATERIAL' and depth == 1:
                idx = int(toks[j+1])
                j2, sname, _ = parse_material(j + 2)
                subs[idx] = sname
                j = j2; continue
            j += 1
        return j, name, subs
    while i < n:
        t = toks[i]
        if t == '*MATERIAL_LIST':
            j = i + 1; assert toks[j] == '{'; j += 1
            while toks[j] != '}':
                if toks[j] == '*MATERIAL':
                    idx = int(toks[j+1]); j, name, subs = parse_material(j + 2)
                    materials[idx] = (name, subs)
                elif toks[j] == '{':
                    j = skip_block(j)
                else:
                    j += 1
            i = j + 1; continue
        if t == '*GEOMOBJECT':
            obj = {'verts': [], 'faces': [], 'mtlid': [], 'ref': 0}
            j = i + 1; assert toks[j] == '{'; depth = 0
            while True:
                tt = toks[j]
                if tt == '{': depth += 1
                elif tt == '}':
                    depth -= 1
                    if depth == 0: break
                elif tt == '*MESH_VERTEX':
                    obj['verts'].append((float(toks[j+2]), float(toks[j+3]), float(toks[j+4]))); j += 4
                elif tt == '*MESH_FACE':
                    a = int(toks[j+3]); b = int(toks[j+5]); c = int(toks[j+7])
                    obj['faces'].append((a, b, c)); mid = 0
                    k = j + 8
                    while k < n and not toks[k].startswith('*MESH_FACE') and toks[k] != '}':
                        if toks[k] == '*MESH_MTLID':
                            mid = int(toks[k+1]); break
                        k += 1
                    obj['mtlid'].append(mid); j += 7
                elif tt == '*MATERIAL_REF':
                    obj['ref'] = int(toks[j+1]); j += 1
                j += 1
            objects.append(obj); i = j + 1; continue
        i += 1
    V = []; T = []; M = []; vbase = 0
    nsub = 0
    for o in objects:
        name, subs = materials.get(o['ref'], ('_default', {}))
        if subs: nsub += 1
        V.append(np.array(o['verts'], dtype=np.float64).reshape(-1, 3))
        for f, mid in zip(o['faces'], o['mtlid']):
            T.append((vbase + f[0], vbase + f[1], vbase + f[2]))
            if subs:
                mm = subs.get(mid % max(len(subs), 1), name)
                M.append(mm or '_default')
            else:
                M.append(name or '_default')
        vbase += len(o['verts'])
    if stats is not None:
        stats['objects'] = len(objects); stats['submat_objects'] = nsub
    V = np.vstack(V) if V else np.zeros((0, 3))
    return V, np.array(T, dtype=np.int64).reshape(-1, 3), M
