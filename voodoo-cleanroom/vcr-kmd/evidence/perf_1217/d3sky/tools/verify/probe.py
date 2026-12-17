import sys, os, collections, struct
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
import scene, d3map
scene.ROOT = sys.argv[2]
mapname, x, y, z, yaw = sys.argv[3], float(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6]), float(sys.argv[7])
pipe = sys.argv[8] if len(sys.argv) > 8 else 'proc'
cull = int(sys.argv[9]) if len(sys.argv) > 9 else 0
sc = scene.proc_scene(mapname) if pipe == 'proc' else scene.map_scene(mapname)
# tag every triangle with its own material id = its index into a per-source table, to learn source
srcs = sorted(set(sc.src)); sidx = {s: i for i, s in enumerate(srcs)}
names_bak = sc.mats
res, names, kinds = scene.write_and_cast(sc, pipe, [(x, y, z, yaw, 640, 480)], 'probe_%s' % mapname, sys.argv[10] if len(sys.argv) > 10 else '/tmp/claude-1000/s/853737761776/scratchpad/vfy_out', 1.0, cull)
r = res[0]
fm = r['fm']; ft = r['ft']; fb = r['fb']
N = fm.size
c = collections.Counter()
dist = collections.defaultdict(list)
# map material id -> name
for j, (n, ctx) in enumerate(names):
    m = fm == j
    if m.any():
        dist[n].extend(ft[m].tolist())
for n, ds in sorted(dist.items(), key=lambda kv: -len(kv[1]))[:12]:
    ds = np.array(ds)
    print('%-50s %.4f  dist min %.0f med %.0f max %.0f' % (n, len(ds) / N, ds.min(), np.median(ds), ds.max()))
# sources: recast per-source by re-labelling materials as sources
sc2 = scene.Scene(); sc2.T = sc.T; sc2.mats = [s for s in sc.src]; sc2.ctx = sc.ctx; sc2.nodes = getattr(sc, 'nodes', None)
# classes must follow the true material, so cast with true classes but label by source: emulate by mapping
names2 = sorted(set(zip(sc.mats, sc.ctx, sc.src)))
idx2 = {k: i for i, k in enumerate(names2)}
mid = np.array([idx2[(m, c_, s)] for m, c_, s in zip(sc.mats, sc.ctx, sc.src)], dtype=np.int32)
cls = [scene.classify(m, c_, pipe)[0] for (m, c_, s) in names2]
sp = '/tmp/claude-1000/s/853737761776/scratchpad/vfy_out/probe_src.scene'
with open(sp, 'wb') as f:
    f.write(struct.pack('<ii', len(sc.T), len(names2))); f.write(sc.T.astype('<f4').reshape(-1, 9).tobytes())
    f.write(mid.astype('<i4').tobytes()); f.write(np.array(cls, dtype='<i4').tobytes())
    if sc2.nodes is not None:
        f.write(struct.pack('<i', len(sc2.nodes))); f.write(sc2.nodes.astype('<f8').tobytes())
    else:
        f.write(struct.pack('<i', 0))
vp = sp.replace('.scene', '.views'); op = sp.replace('.scene', '.out')
open(vp, 'w').write('%r %r %r %r 640 480 1.0 0.75\n' % (x, y, z, yaw))
import subprocess
subprocess.run([os.path.join(sys.argv[1], 'vcast'), sp, vp, op, '1.0', str(cull)], check=True)
d = open(op, 'rb').read(); fm2 = np.frombuffer(d, '<i4', N, 0); fb2 = np.frombuffer(d, 'u1', N, 16 * N)
cc = collections.Counter(); bb = collections.Counter()
for v, b in zip(fm2.tolist(), fb2.tolist()):
    key = names2[v][2] + ' | ' + names2[v][0] if v >= 0 else str(v)
    cc[key] += 1; bb[key] += b
print('--- first-hit by source | material (share, backface share)')
for k, v in cc.most_common(14):
    print('%-95s %.4f back %.4f' % (k[:95], v / N, bb[k] / N))

om2 = np.frombuffer(d, '<i4', N, 4 * N)
cc = collections.Counter()
for v in om2.tolist():
    cc[names2[v][2] + ' | ' + names2[v][0] if v >= 0 else str(v)] += 1
print('--- first-OPAQUE hit (behind translucent) by source | material')
for k, v in cc.most_common(12):
    print('%-95s %.4f' % (k[:95], v / N))

print('--- every non-world source with first-hit pixels (share) and its classname')
ents_by = {e.get('name'): e for e in sc.ents}
cs = collections.Counter()
for v in fm2.tolist():
    if v >= 0:
        cs[names2[v][2]] += 1
for k, v in cs.most_common():
    if k.startswith('world'): continue
    nm = k.split(':')[1]
    e = ents_by.get(nm)
    print('   %-70s %.4f  class=%s bind=%s' % (k[:70], v / N, e.get('classname') if e else '?', e.get('bind') if e else None))
