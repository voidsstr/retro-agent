import sys, collections
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
import scene
scene.ROOT = sys.argv[2]
mapname = sys.argv[3]; x, y, z, yaw = map(float, sys.argv[4:8]); mat = sys.argv[8]
orig = scene.visible_entity
def vis_incl_hidden(e):
    cn = (e.get('classname') or '').lower()
    if e.index == 0: return False
    if cn.startswith(scene.EXCL): return False
    return True
for label, fn in (('as spawned', orig), ('hidden entities shown too', vis_incl_hidden)):
    scene.visible_entity = fn
    sc = scene.proc_scene(mapname)
    res, names, kinds = scene.write_and_cast(sc, 'proc', [(x, y, z, yaw, 640, 480)], 'hid_%s' % mapname, '/tmp/claude-1000/s/853737761776/scratchpad/vfy_out', 1.0, 0)
    fm = res[0]['fm']; om = res[0]['om']
    ids = [i for i, (n, c) in enumerate(names) if n == mat]
    print('%-28s first-hit %s = %.4f ; first-opaque = %.4f ; tris %d' % (label, mat, np.isin(fm, ids).mean(), np.isin(om, ids).mean(), len(sc.T)))
