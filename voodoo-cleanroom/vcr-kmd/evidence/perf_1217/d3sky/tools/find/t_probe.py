import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
base, m = sys.argv[1], sys.argv[2]
X, Y, Z = [float(v) for v in sys.argv[3:6]]
w, st = build(base, m, verbose=False)
eye = np.array([X, Y, Z])
for name, d in [('down', [0,0,-1]), ('up', [0,0,1]), ('+x',[1,0,0]), ('-x',[-1,0,0]), ('+y',[0,1,0]), ('-y',[0,-1,0])]:
    for mode in (0, 1):
        r = w.rc.cast(eye, np.array([d], dtype=float), mode=mode)
        mi = r['mat'][0]; ref = r['ref'][0]
        src = ('brush %d ent %d (%s)' % (ref, w.bent[ref], w.ents[w.bent[ref]].kv.get('classname'))) if ref >= 0 and mi >= 0 else ('tri %d ent %d (%s %s)' % (-ref-1, w.tsrc[-ref-1], w.ents[w.tsrc[-ref-1]].kv.get('classname'), w.ents[w.tsrc[-ref-1]].kv.get('model','')) if mi >= 0 else '-')
        print('%-5s mode %d: t=%.1f mat=%s cls=%d  %s' % (name, mode, r['t'][0], w.mt.names[mi] if mi >= 0 else None, r['cls'][0], src))
