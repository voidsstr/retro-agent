"""Triggers overlapping / near info_player_start, with their targets and script calls, so a capture
that waits at the start position knows what fires before setviewpos moves the player."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
base = sys.argv[1]
for m in sys.argv[2:]:
    w, st = build(base, m, verbose=False)
    byname = {e.kv.get('name'): e for e in w.ents if 'name' in e.kv}
    starts = [e for e in w.ents if e.kv.get('classname') == 'info_player_start']
    for s in starts:
        o = np.array([float(v) for v in s.kv['origin'].split()[:3]])
        print('%s start %s (%s)' % (m, o.tolist(), s.kv.get('name')))
        for bi, ei in enumerate(w.bent):
            e = w.ents[ei]
            if not e.kv.get('classname', '').startswith('trigger_'):
                continue
            V = w.brush_verts[bi]
            d = np.linalg.norm(np.clip(o + [0, 0, 37], V.min(0) - 16, V.max(0) + 16) - (o + [0, 0, 37]))
            if d > 256:
                continue
            tg = {k: v for k, v in e.kv.items() if k.startswith('target') or k in ('call', 'wait', 'delay')}
            tcls = {v: byname[v].kv.get('classname') for k, v in tg.items() if k.startswith('target') and v in byname}
            print('   trigger %-18s %-26s dist %.0f  %s  -> %s' % (e.kv.get('classname'), e.kv.get('name'), d, tg, tcls))
