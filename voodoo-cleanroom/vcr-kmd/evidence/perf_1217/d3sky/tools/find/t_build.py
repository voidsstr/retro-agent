import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
from skyfind import map_bounds
base = sys.argv[1]
for m in sys.argv[2:]:
    t0 = time.time()
    w, st = build(base, m)
    print(m, 'build %.1fs' % (time.time()-t0), 'nodes', w.rc.nnodes)
    print('  models loaded', st['models_loaded'], 'tris', st['model_tris'], 'missing', sorted(set(st['missing']))[:10], 'errors', st['errors'][:3], 'hidden', st['hidden_skipped'])
    print('  skipped classes', st['skipped_classes'])
    mn, mx = map_bounds(w); print('  bounds', mn, mx)
    # ray speed test
    N = 200000
    rng = np.random.default_rng(1)
    O = np.tile((mn+mx)/2, (N,1)); D = rng.normal(size=(N,3)); D /= np.linalg.norm(D,axis=1,keepdims=True)
    t0 = time.time(); r = w.rc.cast(O, D); print('  %d rays %.3fs' % (N, time.time()-t0))
