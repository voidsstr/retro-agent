"""Build triangle scenes for one map, two independent pipelines:
   'proc' = dmap output (.proc areas + inline entity models + area BSP) + lwo/ase models
   'map'  = .map brushes (CSG by first entry) + tessellated patches + lwo/ase models"""
import sys as _s; _s.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import os, struct, subprocess, math, collections
import numpy as np
import d3map, d3mtr, d3proc, d3models, brushgeo

ROOT = None
EXCL = ('trigger_', 'info_', 'path_', 'target_', 'ai_', 'func_aas', 'func_clipmodel', 'func_portal', 'speaker',
        'func_cameraview', 'func_cameratarget', 'env_')

_MATS = None
def mats():
    global _MATS
    if _MATS is None:
        _MATS = d3mtr.load_materials([ROOT + '/pak000', ROOT + '/pak005', ROOT + '/pak006', ROOT + '/pak007'])[0]
    return _MATS

def canon(n):
    return d3models.canon(n)

def visible_entity(e):
    cn = (e.get('classname') or '').lower()
    if e.index == 0:
        return False
    if cn.startswith(EXCL):
        return False
    if (e.get('hide') or '0').strip() not in ('0', ''):
        return False
    return True

_MODEL_CACHE = {}
_MODEL_FRONT = {}
def load_model(path):
    key = path.replace('\\', '/').lower()
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]
    # case-insensitive lookup in the extracted pak002 tree
    base = ROOT + '/pak002'
    fp = None
    cur = base
    ok = True
    for part in key.split('/'):
        names = {n.lower(): n for n in os.listdir(cur)} if os.path.isdir(cur) else {}
        if part not in names:
            ok = False; break
        cur = os.path.join(cur, names[part])
    if not ok:
        _MODEL_CACHE[key] = None; return None
    if key.endswith('.lwo'):
        r = d3models.load_lwo(cur)
    else:
        r = d3models.load_ase(cur)
    _MODEL_CACHE[key] = r
    return r

def signed_volume(V, T):
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    return float(np.einsum('ij,ij->i', a, np.cross(b, c)).sum() / 6.0)

def model_front_sign(ext):
    """+1 if (v1-v0)x(v2-v0) is outward for this format (majority of models by signed volume), else -1."""
    return _MODEL_FRONT.get(ext, 1)

def decide_model_fronts():
    votes = collections.Counter()
    for key, r in _MODEL_CACHE.items():
        if r is None or len(r[1]) < 8:
            continue
        V, T, M = r
        vol = signed_volume(V, T)
        ext = key.rsplit('.', 1)[-1]
        bbv = np.prod(np.ptp(V, 0) + 1e-6)
        if abs(vol) > 0.05 * bbv:
            votes[(ext, vol > 0)] += 1
    # Votes are informational only: inside-out shells (caves, terrain) bias them.
    # LWO: LightWave lists front polygons clockwise in a left-handed Y-up frame; after DOOM 3's x,z,y swap
    #      the outward normal is (v2-v0)x(v1-v0)  -> -1 (the vote agrees).
    # ASE: 3DS Max lists front faces counter-clockwise, (v1-v0)x(v2-v0) outward -> +1 (DOOM 3 swaps B/C on load
    #      to reach its own clockwise standard; the hell1 cave shells seen from inside confirm it).
    _MODEL_FRONT['lwo'] = -1
    _MODEL_FRONT['ase'] = 1
    _MODEL_FRONT['votes'] = dict(votes)
    return dict(votes)

def tri_front_order(tris, outward_sign):
    """tris (N,3,3) with (v1-v0)x(v2-v0) * outward_sign = front normal. Return reordered so that
    vcast's front normal (v2-v0)x(v1-v0) is the front."""
    if outward_sign > 0:
        return tris[:, [0, 2, 1], :]
    return tris

def model_tris(e, ents_by_name=None):
    m = e.get('model')
    r = load_model(m)
    if r is None:
        return None, None
    V, T, M = r
    if len(T) == 0:
        return np.zeros((0, 3, 3)), []
    o = d3map.ent_origin(e); R, _ = d3map.ent_axis(e)
    W = V @ R.T + o
    tr = W[T]
    ext = m.lower().rsplit('.', 1)[-1]
    tr = tri_front_order(tr, model_front_sign(ext))
    return tr, list(M)

class Scene:
    def __init__(self):
        self.tris = []; self.mats = []; self.src = []; self.ctx = []
    def add(self, tr, mlist, src, ctx='entity'):
        if tr is None or len(tr) == 0:
            return
        self.tris.append(np.asarray(tr, dtype=np.float64)); self.mats.extend(mlist); self.src.extend([src] * len(tr)); self.ctx.extend([ctx] * len(tr))
    def finish(self):
        self.T = np.vstack(self.tris) if self.tris else np.zeros((0, 3, 3))
        return self

def proc_scene(mapname):
    ver, ents = d3map.parse_map(ROOT + '/pak000/maps/game/%s.map' % mapname)
    models, nodes, iaps, na = d3proc.parse_proc(ROOT + '/pak000/maps/game/%s.proc' % mapname)
    # front convention for .proc: compare geometric normal with stored vertex normals
    agree = 0; tot = 0
    for k, surfs in models.items():
        if not k.startswith('_area'):
            continue
        for mat, arr, idx in surfs[:50]:
            if len(idx) == 0: continue
            v = arr[:, :3]; n = arr[:, 3:6]
            g = np.cross(v[idx[:, 1]] - v[idx[:, 0]], v[idx[:, 2]] - v[idx[:, 0]])
            s = np.einsum('ij,ij->i', g, n[idx[:, 0]] + n[idx[:, 1]] + n[idx[:, 2]])
            agree += int((s > 0).sum()); tot += len(s)
    proc_sign = 1 if agree > tot / 2 else -1
    sc = Scene()
    sc.proc_sign = (proc_sign, agree, tot)
    for k, surfs in models.items():
        if not k.startswith('_area'):
            continue
        for mat, arr, idx in surfs:
            tr = arr[:, :3][idx]
            sc.add(tri_front_order(tr, proc_sign), [canon(mat)] * len(tr), 'world:' + k, 'world')
    byname = {(e.get('model') or '').lower(): e for e in ents if e.get('model')}
    for k, surfs in models.items():
        if k.startswith('_area'):
            continue
        e = byname.get(k.lower())
        if e is None or not visible_entity(e):
            continue
        o = d3map.ent_origin(e); R, _ = d3map.ent_axis(e)
        for mat, arr, idx in surfs:
            tr = (arr[:, :3] @ R.T + o)[idx]
            sc.add(tri_front_order(tr, proc_sign), [canon(mat)] * len(tr), 'inline:' + e.get('name', '?') + ':' + (e.get('classname') or ''))
    for e in ents:
        m = e.get('model')
        if not m or m.lower().rsplit('.', 1)[-1] not in ('lwo', 'ase') or not visible_entity(e):
            continue
        load_model(m)
    decide_model_fronts()
    for e in ents:
        m = e.get('model')
        if not m or m.lower().rsplit('.', 1)[-1] not in ('lwo', 'ase') or not visible_entity(e):
            continue
        tr, ml = model_tris(e)
        sc.add(tr, [canon(x) for x in ml] if ml else [], 'model:' + e.get('name', '?') + ':' + m.split('/')[-1] + ':' + (e.get('classname') or ''))
    sc.nodes = nodes; sc.ents = ents
    return sc.finish()

def tess_patch(p, n=6):
    """Quadratic Bezier patch, control grid pts[w][h]; n subdivisions per 3x3 sub-patch (or the explicit patchDef3 count)."""
    P = p.pts[:, :, :3]
    w, h = p.w, p.h
    if p.sub and p.sub[0] > 0 and p.sub[1] > 0:
        nu, nv = p.sub
    else:
        nu = nv = n
    if (w - 1) % 2 or (h - 1) % 2 or w < 3 or h < 3:
        grids = [P]
    else:
        us = np.linspace(0, 1, nu + 1); vs = np.linspace(0, 1, nv + 1)
        Bu = np.stack([(1 - us) ** 2, 2 * us * (1 - us), us ** 2], 1)
        Bv = np.stack([(1 - vs) ** 2, 2 * vs * (1 - vs), vs ** 2], 1)
        grids = []
        for i0 in range(0, w - 2, 2):
            for j0 in range(0, h - 2, 2):
                C = P[i0:i0 + 3, j0:j0 + 3]
                grids.append(np.einsum('ui,ijk,vj->uvk', Bu, C, Bv))
    out = []
    for G in grids:
        a = G[:-1, :-1].reshape(-1, 3); b = G[1:, :-1].reshape(-1, 3); c = G[1:, 1:].reshape(-1, 3); d = G[:-1, 1:].reshape(-1, 3)
        out.append(np.stack([a, b, c], 1)); out.append(np.stack([a, c, d], 1))
    return np.concatenate(out, 0) if out else np.zeros((0, 3, 3))

def map_scene(mapname, ents=None):
    if ents is None:
        ver, ents = d3map.parse_map(ROOT + '/pak000/maps/game/%s.map' % mapname)
    sc = Scene()
    for e in ents:
        if e.index != 0 and not visible_entity(e):
            continue
        o = d3map.ent_origin(e); R, _ = d3map.ent_axis(e)
        ctx = 'world' if e.index == 0 else 'entity'
        for bi, b in enumerate(e.brushes):
            planes = b.planes if e.index == 0 else brushgeo.transform_planes(b.planes, R, o)
            faces = brushgeo.brush_faces(planes, 1.0)
            for f, mat in zip(faces, b.mats):
                if len(f) < 3:
                    continue
                f = np.array(f)
                tr = np.stack([np.repeat(f[:1], len(f) - 2, 0), f[1:-1], f[2:]], 1)
                tr = tri_front_order(tr, 1)   # polygon is CCW seen from outside -> (v1-v0)x(v2-v0) outward
                sc.add(tr, [canon(mat)] * len(tr), ('world' if e.index == 0 else 'ent:' + e.get('name', '?')) + ':brush%d' % bi, ctx)
        for p in e.patches:
            tr = tess_patch(p)
            if e.index != 0:
                tr = (tr - o) @ R.T + o
            sc.add(tr, [canon(p.mat)] * len(tr), ('world' if e.index == 0 else 'ent:' + e.get('name', '?')) + ':patch', ctx)
    for e in ents:
        m = e.get('model')
        if not m or m.lower().rsplit('.', 1)[-1] not in ('lwo', 'ase') or not visible_entity(e):
            continue
        load_model(m)
    decide_model_fronts()
    for e in ents:
        m = e.get('model')
        if not m or m.lower().rsplit('.', 1)[-1] not in ('lwo', 'ase') or not visible_entity(e):
            continue
        tr, ml = model_tris(e)
        sc.add(tr, [canon(x) for x in ml] if ml else [], 'model:' + e.get('name', '?') + ':' + m.split('/')[-1] + ':' + (e.get('classname') or ''))
    sc.nodes = None; sc.ents = ents
    return sc.finish()

def classify(name, ctx, pipeline):
    m = mats().get(name)
    two = 0
    if m is None:
        return 0, 'implicit'
    if 'twosided' in m.flags:
        two = 16
    if m.sky:
        return 0 | two, 'sky'
    if not m.drawn:
        if pipeline == 'map' and ctx == 'world' and m.coverage == 'opaque':
            return 3, 'seal'
        return 2, 'pass'
    if m.coverage == 'translucent' or m.decal:
        return 1 | two, 'transl'
    return 0 | two, 'opaque'

def write_and_cast(sc, pipeline, views, tag, workdir, tol=1.0, cull=0):
    names = sorted(set(zip(sc.mats, sc.ctx)))
    idx = {nc: i for i, nc in enumerate(names)}
    mid = np.array([idx[(m, c)] for m, c in zip(sc.mats, sc.ctx)], dtype=np.int32)
    cls = []; kinds = []
    for (m, c) in names:
        k, kind = classify(m, c, pipeline); cls.append(k); kinds.append(kind)
    os.makedirs(workdir, exist_ok=True)
    sp = os.path.join(workdir, tag + '.scene'); vp = os.path.join(workdir, tag + '.views'); op = os.path.join(workdir, tag + '.out')
    with open(sp, 'wb') as f:
        f.write(struct.pack('<ii', len(sc.T), len(names)))
        f.write(sc.T.astype('<f4').reshape(-1, 9).tobytes())
        f.write(mid.astype('<i4').tobytes())
        f.write(np.array(cls, dtype='<i4').tobytes())
        if sc.nodes is not None:
            f.write(struct.pack('<i', len(sc.nodes)))
            f.write(sc.nodes.astype('<f8').tobytes())
        else:
            f.write(struct.pack('<i', 0))
    with open(vp, 'w') as f:
        for (x, y, z, yaw, W, H) in views:
            f.write('%r %r %r %r %d %d %r %r\n' % (x, y, z, yaw, W, H, 1.0, H / W))
    subprocess.run([os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vcast'), sp, vp, op, str(tol), str(cull)], check=True)
    data = open(op, 'rb').read()
    res = []; off = 0
    for (x, y, z, yaw, W, H) in views:
        n = W * H
        fm = np.frombuffer(data, '<i4', n, off); off += 4 * n
        om = np.frombuffer(data, '<i4', n, off); off += 4 * n
        ft = np.frombuffer(data, '<f4', n, off); off += 4 * n
        ot = np.frombuffer(data, '<f4', n, off); off += 4 * n
        fb = np.frombuffer(data, 'u1', n, off); off += n
        ob = np.frombuffer(data, 'u1', n, off); off += n
        res.append(dict(fm=fm.reshape(H, W), om=om.reshape(H, W), ft=ft.reshape(H, W), ot=ot.reshape(H, W), fb=fb.reshape(H, W), ob=ob.reshape(H, W)))
    return res, names, kinds
