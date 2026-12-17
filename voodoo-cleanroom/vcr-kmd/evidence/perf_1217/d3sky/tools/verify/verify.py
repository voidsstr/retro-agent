import sys, os, json, time, collections, math
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
import scene, d3map, d3proc, brushgeo
scene.ROOT = sys.argv[2]
OUT = sys.argv[3]
mapname = sys.argv[4]
claims = json.loads(sys.argv[5])      # list of {label, x,y,z,yaw, material, glass(optional)}
os.makedirs(OUT, exist_ok=True)
W, H = 640, 480

def ray_down(T, p, maxd=4096.0):
    """first triangle under p straight down: returns (t, index)"""
    x, y = p[0], p[1]
    mn = T.min(1); mx = T.max(1)
    sel = np.where((mn[:, 0] <= x) & (mx[:, 0] >= x) & (mn[:, 1] <= y) & (mx[:, 1] >= y) & (mn[:, 2] <= p[2]))[0]
    if len(sel) == 0:
        return None, None
    A = T[sel]; d = np.array([0, 0, -1.0])
    e1 = A[:, 1] - A[:, 0]; e2 = A[:, 2] - A[:, 0]
    pv = np.cross(d, e2); det = np.einsum('ij,ij->i', e1, pv)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
    s = p - A[:, 0]
    u = np.einsum('ij,ij->i', s, pv) * inv
    q = np.cross(s, e1)
    v = (q @ d) * inv
    t = np.einsum('ij,ij->i', e2, q) * inv
    hit = ok & (u >= 0) & (u <= 1) & (v >= 0) & (u + v <= 1) & (t > 1e-4) & (t < maxd)
    if not hit.any():
        return None, None
    k = np.argmin(np.where(hit, t, np.inf))
    return float(t[k]), int(sel[k])

def brushes_containing(ents, p, pad=0.0):
    out = []
    for e in ents:
        o = d3map.ent_origin(e); R, _ = d3map.ent_axis(e)
        for bi, b in enumerate(e.brushes):
            P = b.planes if e.index == 0 else brushgeo.transform_planes(b.planes, R, o)
            v = P[:, :3] @ p + P[:, 3]
            if np.all(v <= pad):
                out.append((e.index, e.get('classname'), e.get('name'), bi, sorted(set(b.mats)), float(v.max())))
    return out

def box_overlaps(ents, lo, hi):
    """brushes whose interior overlaps the AABB [lo,hi] (separating-plane test on brush planes and box faces approx)"""
    out = []
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    for e in ents:
        o = d3map.ent_origin(e); R, _ = d3map.ent_axis(e)
        for bi, b in enumerate(e.brushes):
            P = b.planes if e.index == 0 else brushgeo.transform_planes(b.planes, R, o)
            vals = corners @ P[:, :3].T + P[:, 3]          # (8, k)
            if np.any(np.all(vals > -0.01, axis=0)):        # some brush plane has every box corner outside
                continue
            faces = brushgeo.brush_faces(P, 1.0)
            pts = np.array([q for f in faces for q in f]) if any(len(f) for f in faces) else None
            if pts is None: continue
            if np.any(pts.max(0) <= lo + 0.01) or np.any(pts.min(0) >= hi - 0.01):
                continue
            out.append((e.index, e.get('classname'), e.get('name'), bi, sorted(set(b.mats))))
    return out

t0 = time.time()
ver, ents = d3map.parse_map(scene.ROOT + '/pak000/maps/game/%s.map' % mapname)
psc = scene.proc_scene(mapname)
msc = scene.map_scene(mapname, ents)
print('%s: proc scene %d tris (front-convention %s), map scene %d tris, model fronts %s, %.1fs' % (
    mapname, len(psc.T), psc.proc_sign, len(msc.T), scene._MODEL_FRONT, time.time() - t0), flush=True)

report = {}
views = [(c['x'], c['y'], c['z'], c['yaw'], W, H) for c in claims]
results = {}
for pipe, sc in (('proc', psc), ('map', msc)):
    for cull in ((0, 1) if pipe == 'proc' else (0,)):
        res, names, kinds = scene.write_and_cast(sc, pipe, views, '%s_%s_c%d' % (mapname, pipe, cull), OUT, 1.0, cull)
        results[(pipe, cull)] = (res, names, kinds, sc)

def summarize(r, names, kinds, claim):
    fm, om = r['fm'], r['om']
    N = fm.size
    def share(mask): return float(mask.sum()) / N
    namearr = np.array([n for n, c in names] + ['<void:nohit>', '<void:bsp-solid>', '<void:seal>'])
    def lab(a):
        a2 = a.copy(); a2[a2 == -1] = len(names); a2[a2 == -2] = len(names) + 1; a2[a2 == -3] = len(names) + 2
        return namearr[a2]
    fl = lab(fm); ol = lab(om)
    mat = claim['material']
    out = {}
    out['first_claimed'] = share(fl == mat)
    skyset = set(n for (n, c), k in zip(names, kinds) if k == 'sky')
    out['first_anysky'] = share(np.isin(fl, list(skyset)))
    out['opaque_claimed'] = share(ol == mat)
    if claim.get('sky'):
        out['first_sky_material'] = share(fl == claim['sky'])
        out['behind_translucent_sky'] = share(ol == claim['sky'])
    out['void'] = share(np.char.startswith(fl.astype(str), '<void'))
    thirds = []
    for k in range(3):
        sl = slice(k * H // 3, (k + 1) * H // 3)
        thirds.append(round(float((fl[sl] == (claim.get('sky') or mat)).mean()), 4))
    out['thirds_top_mid_bottom'] = thirds
    out['backface_first'] = share(r['fb'] == 1)
    c = collections.Counter(fl.ravel().tolist())
    out['top_first'] = [(k, round(v / N, 4)) for k, v in c.most_common(8)]
    return out

for i, c in enumerate(claims):
    p = np.array([c['x'], c['y'], c['z']], float)
    rep = {'label': c['label']}
    # eye checks
    rep['eye_in_brushes'] = brushes_containing(ents, p)
    rep['proc_area_eye'] = d3proc.point_in_area(psc.nodes, p)
    feet = p - [0, 0, 68.0]
    rep['proc_area_feet+1'] = d3proc.point_in_area(psc.nodes, feet + [0, 0, 1])
    td, k = ray_down(psc.T, p); rep['proc_floor_below_eye'] = (td, psc.src[k] if k is not None else None, psc.mats[k] if k is not None else None)
    td2, k2 = ray_down(msc.T, p); rep['map_floor_below_eye'] = (td2, msc.src[k2] if k2 is not None else None, msc.mats[k2] if k2 is not None else None)
    # player box: 32x32 wide, feet at eye-68, height 74 (pm_bboxwidth 32, pm_normalheight 74)
    lo = np.array([p[0] - 16, p[1] - 16, p[2] - 68 + 0.5]); hi = np.array([p[0] + 16, p[1] + 16, p[2] - 68 + 74])
    ov = box_overlaps(ents, lo, hi)
    rep['player_box_overlaps'] = [(o[1], o[2], o[4]) for o in ov]
    for (pipe, cull), (res, names, kinds, sc) in results.items():
        s = summarize(res[i], names, kinds, c)
        rep['%s_cull%d' % (pipe, cull)] = s
    report[c['label']] = rep
    # false-colour image from the proc/nocull run
    try:
        from PIL import Image
        res, names, kinds, sc = results[('proc', 0)]
        fm = res[i]['fm']; img = np.zeros((H, W, 3), np.uint8)
        for j, ((n, ctx), kd) in enumerate(zip(names, kinds)):
            m = fm == j
            if not m.any(): continue
            if kd == 'sky': col = (60, 110, 255)
            elif 'glass' in n: col = (0, 255, 255)
            elif kd == 'transl': col = (255, 200, 0)
            else:
                hsh = abs(hash(n)) % 997; col = (80 + hsh % 120, 80 + (hsh * 7) % 120, 60 + (hsh * 13) % 80)
            img[m] = col
        img[fm == -2] = (255, 0, 255); img[fm == -1] = (255, 0, 128); img[fm == -3] = (255, 0, 0)
        Image.fromarray(img).save(os.path.join(OUT, '%s_%d.png' % (mapname, i)))
    except Exception as ex:
        print('png failed', ex)
print(json.dumps(report, indent=1, default=str))
