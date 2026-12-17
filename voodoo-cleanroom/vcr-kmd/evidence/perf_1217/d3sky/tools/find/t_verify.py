import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
from skyfind import map_bounds
base, m = sys.argv[1], sys.argv[2]
w, st = build(base, m)
starts = [e for e in w.ents if e.kv.get('classname') == 'info_player_start']
o = np.array([float(x) for x in starts[0].kv['origin'].split()]) + [0,0,68]
N = 20000
rng = np.random.default_rng(1)
D = rng.normal(size=(N,3)); D /= np.linalg.norm(D,axis=1,keepdims=True)
t0 = time.time(); r = w.rc.cast(o, D); dt = time.time()-t0
print('rays %d in %.3fs, hit fraction %.3f' % (N, dt, (r['mat']>=0).mean()))
# brute force check on 200 rays: brushes only + tris
def brute(o, d):
    best = (1e6, -1)
    for b in range(len(w.pstart)):
        if not (w.bflags[b] & 1): continue
        s, c = w.pstart[b], w.pcount[b]
        P = w.planes[s:s+c]
        den = P[:,:3] @ d; dist = P[:,:3] @ o + P[:,3]
        t0_, t1_, ep = -1e30, 1e30, -1
        ok = True
        for i in range(c):
            if abs(den[i]) < 1e-12:
                if dist[i] > 0: ok = False; break
                continue
            t = -dist[i]/den[i]
            if den[i] < 0:
                if t > t0_: t0_, ep = t, i
            else:
                t1_ = min(t1_, t)
        if not ok or t0_ > t1_ or t1_ < 0 or t0_ < 0 or ep < 0: continue
        mid = w.pmat[s+ep]
        if w.matcls[mid] == 0: continue
        if t0_ < best[0]: best = (t0_, mid)
    T = w.tri.reshape(-1,3,3)
    v0, e1, e2 = T[:,0], T[:,1]-T[:,0], T[:,2]-T[:,0]
    pv = np.cross(d, e2); det = (e1*pv).sum(1)
    with np.errstate(divide='ignore', invalid='ignore'):
        inv = 1/det; tv = o - v0; u = (tv*pv).sum(1)*inv; qv = np.cross(tv, e1); v = (qv @ d)*inv; t = (e2*qv).sum(1)*inv
    ok = (np.abs(det)>1e-12)&(u>=0)&(u<=1)&(v>=0)&(u+v<=1)&(t>1e-6)&(w.tflags&1>0)&(w.matcls[w.tmat]!=0)
    if ok.any():
        i = np.argmin(np.where(ok, t, 1e9))
        if t[i] < best[0]: best = (t[i], w.tmat[i])
    return best
bad = 0
for k in range(100):
    bt, bm = brute(o, D[k])
    if bm != r['mat'][k] or (bm >= 0 and abs(bt - r['t'][k]) > 0.01):
        bad += 1
        print('mismatch', k, bt, bm, r['t'][k], r['mat'][k])
print('mismatches', bad, '/ 100')
