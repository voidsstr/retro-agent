import sys, math
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
import scene, d3map
scene.ROOT = sys.argv[2]
mapname = sys.argv[3]; x, y, z, yaw = map(float, sys.argv[4:8]); skymat = sys.argv[8]; doors = sys.argv[9].split(',')
W, H = 640, 480
sc = scene.proc_scene(mapname)
res, names, kinds = scene.write_and_cast(sc, 'proc', [(x, y, z, yaw, W, H)], 'door_%s' % mapname, '/tmp/claude-1000/s/853737761776/scratchpad/vfy_out', 1.0, 0)
r = res[0]; sky_ids = [i for i, (n, c) in enumerate(names) if n == skymat]
mask = np.isin(r['fm'], sky_ids); tsky = r['ft'].astype(np.float64)
eye = np.array([x, y, z]); cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
fw = np.array([cy, sy, 0.0]); lf = np.array([-sy, cy, 0.0]); up = np.array([0, 0, 1.0])
pxs = (np.arange(W) + 0.5) / W * 2 - 1; pys = 1 - (np.arange(H) + 0.5) / H * 2
SX, SY = np.meshgrid(pxs * 1.0, pys * 0.75)
D = fw[None, None, :] - SX[..., None] * lf[None, None, :] + SY[..., None] * up[None, None, :]
D /= np.linalg.norm(D, axis=2, keepdims=True)
by = {e.get('name'): e for e in sc.ents}
for dn in doors:
    e = by[dn]
    idx = [i for i, s in enumerate(sc.src) if s.split(':')[1:2] == [dn]]
    V = sc.T[idx].reshape(-1, 3); lo, hi = V.min(0), V.max(0)
    md = e.get('movedir'); ang = e.get('angle')
    d = float(md) if md is not None else float(ang or 0)
    if d == -1: mv = np.array([0, 0, 1.0])
    elif d == -2: mv = np.array([0, 0, -1.0])
    else: mv = np.array([math.cos(math.radians(d)), math.sin(math.radians(d)), 0.0])
    lip = float(e.get('lip') or 8)
    dist = float(np.abs(mv) @ (hi - lo)) - lip
    lo2 = np.minimum(lo, lo + mv * dist); hi2 = np.maximum(hi, hi + mv * dist)
    with np.errstate(divide='ignore', invalid='ignore'):
        t1 = (lo2 - eye) / D; t2 = (hi2 - eye) / D
    tn = np.nanmax(np.minimum(t1, t2), axis=2); tx = np.nanmin(np.maximum(t1, t2), axis=2)
    hit = (tx >= np.maximum(tn, 0)) & (np.maximum(tn, 0) < tsky)
    inside = np.all((eye >= lo2) & (eye <= hi2))
    print('%s keys %s  AABB %s..%s  movedir %s dist %.0f  swept box contains eye: %s  claimed-sky share it can cover: %.4f ; current view share of door %.4f' % (
        dn, {k: v for k, v in e.kv.items() if k in ('movedir', 'angle', 'lip', 'triggersize', 'locked', 'toggle', 'no_touch', 'buddy', 'team', 'start_open')},
        lo.round(0).tolist(), hi.round(0).tolist(), mv.round(2).tolist(), dist, inside, (hit & mask).mean(), np.isin(r['fm'], [i for i, (n, c) in enumerate(names)]).mean() * 0))
