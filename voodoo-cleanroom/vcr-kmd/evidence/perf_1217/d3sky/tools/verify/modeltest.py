import sys
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import os, collections, numpy as np, d3models
root = sys.argv[2]
lay = collections.Counter(); bad = []; tot_tris = 0; sub = []
matc = collections.Counter()
for dp, dn, fn in os.walk(root):
    for f in fn:
        p = os.path.join(dp, f); st = {}
        try:
            if f.lower().endswith('.lwo'):
                V, T, M = d3models.load_lwo(p, st); lay[st['layers']] += 1
            else:
                V, T, M = d3models.load_ase(p, st)
                if st.get('submat_objects'): sub.append((p.split('pak002/')[1], st))
            tot_tris += len(T)
            if len(T) and (T.max() >= len(V) or T.min() < 0): bad.append((p, 'index out of range'))
            for m in set(M): matc[m] += 1
        except Exception as ex:
            bad.append((p, repr(ex)))
print('lwo layer counts:', dict(lay)); print('total tris', tot_tris); print('errors:', bad[:5]); print('submaterial ase:', sub)
print('distinct material names', len(matc)); print([m for m in matc if not m.startswith(('textures/', 'models/'))][:20])
