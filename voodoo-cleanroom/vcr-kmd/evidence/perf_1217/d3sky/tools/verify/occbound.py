"""Upper bounds on how much of the claimed sky could be covered or tinted by things a static cast cannot see:
(1) script-driven / bound / mover entities, swept as a sphere about their pivot;
(2) md5 actors, items and particle emitters, as spheres at their spawn origin;
(3) fog lights (segment eye->sky passes through the volume) and blend lights (sky hit point inside the volume)."""
import sys, re, math, collections
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
import scene, d3map, d3mtr
scene.ROOT = sys.argv[2]
mapname = sys.argv[3]; x, y, z, yaw = map(float, sys.argv[4:8]); skymat = sys.argv[8]; glassmat = sys.argv[9] if len(sys.argv) > 9 else None
W, H = 640, 480
sc = scene.proc_scene(mapname)
res, names, kinds = scene.write_and_cast(sc, 'proc', [(x, y, z, yaw, W, H)], 'occ_%s' % mapname, '/tmp/claude-1000/s/853737761776/scratchpad/vfy_out', 1.0, 0)
r = res[0]
sky_ids = [i for i, (n, c) in enumerate(names) if n == skymat]
if glassmat:
    gl_ids = [i for i, (n, c) in enumerate(names) if n == glassmat]
    mask = np.isin(r['fm'], gl_ids) & np.isin(r['om'], sky_ids)   # glass in front of sky
    tsky = r['ot'].astype(np.float64)
    tfirst = r['ft'].astype(np.float64)
    gmask = np.isin(r['fm'], gl_ids)
else:
    mask = np.isin(r['fm'], sky_ids)
    tsky = r['ft'].astype(np.float64)
    tfirst = tsky
    gmask = mask
N = W * H
print('%s: target pixels %.4f (sky%s)' % (mapname, mask.mean(), ' behind glass' if glassmat else ''))
eye = np.array([x, y, z])
cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
fw = np.array([cy, sy, 0.0]); lf = np.array([-sy, cy, 0.0]); up = np.array([0, 0, 1.0])
px = (np.arange(W) + 0.5) / W * 2 - 1; py = 1 - (np.arange(H) + 0.5) / H * 2
SX, SY = np.meshgrid(px * 1.0, py * 0.75)
D = fw[None, None, :] - SX[..., None] * lf[None, None, :] + SY[..., None] * up[None, None, :]
D /= np.linalg.norm(D, axis=2, keepdims=True)
def sphere_cover(c, rad, sel, tlim):
    oc = eye - c
    b = (D * oc).sum(2); cc = (oc * oc).sum() - rad * rad
    disc = b * b - cc
    hit = disc >= 0
    sq = np.sqrt(np.where(hit, disc, 0))
    t0 = -b - sq; t1 = -b + sq
    hit &= (t1 > 0) & (np.maximum(t0, 0) < tlim)
    return (hit & sel).mean(), (hit & gmask).mean()
ents = sc.ents
by = {e.get('name'): e for e in ents}
# script references
scr = open(scene.ROOT + '/pak000/script/map_%s.script' % mapname, 'rb').read().decode('latin-1')
scr = re.sub(r'//[^\n]*', '', scr); scr = re.sub(r'/\*.*?\*/', '', scr, flags=re.S)
refs = set(re.findall(r'\$([A-Za-z0-9_]+)', scr))
MOVING = ('func_mover', 'func_rotating', 'func_bobbing', 'func_pendulum', 'func_door', 'func_plat', 'func_elevator',
          'func_splinemover', 'func_animate', 'func_riser', 'moveable_', 'func_moveable', 'func_fracture', 'func_earthquake')
srcname = collections.defaultdict(list)
for i, s in enumerate(sc.src):
    parts = s.split(':')
    if len(parts) >= 2 and parts[0] in ('model', 'inline'):
        srcname[parts[1]].append(i)
def pivot(e):
    seen = set(); cur = e
    while cur.get('bind') and cur.get('bind') in by and cur.get('name') not in seen:
        seen.add(cur.get('name')); cur = by[cur.get('bind')]
    return d3map.ent_origin(cur), cur.get('name')
print('--- movers / scripted / bound entities: sky share their swept sphere could cover (rotation bound | +256 translation slack)')
rows = []
for e in ents[1:]:
    nm = e.get('name'); cn = (e.get('classname') or '')
    if nm not in srcname: continue
    if not (nm in refs or cn.startswith(MOVING) or e.get('bind')): continue
    idx = srcname[nm]
    V = sc.T[idx].reshape(-1, 3)
    pv, root = pivot(e)
    rad = float(np.sqrt(((V - pv) ** 2).sum(1)).max())
    a, ag = sphere_cover(pv, rad, mask, tsky)
    b, bg = sphere_cover(pv, rad + 256, mask, tsky)
    if a > 0 or b > 0:
        rows.append((a, b, ag, nm, cn, root, rad, float(np.linalg.norm(pv - eye))))
rows.sort(reverse=True)
for a, b, ag, nm, cn, root, rad, dist in rows[:15]:
    print('   %-30s %-18s pivot=%-26s r=%6.0f dist=%6.0f  sky %.4f | %.4f   %s' % (nm, cn, root, rad, dist, a, b, ('glass %.4f' % ag) if glassmat else ''))
print('   (%d movers/scripted entities with any reach into the sky region; total scripted/bound/mover entities with geometry: %d)' % (len(rows), sum(1 for e in ents[1:] if e.get('name') in srcname and (e.get('name') in refs or (e.get('classname') or '').startswith(MOVING) or e.get('bind')))))
print('--- actors / items / emitters at spawn (sphere at origin)')
rows = []
for e in ents[1:]:
    cn = (e.get('classname') or ''); nm = e.get('name')
    if nm in srcname: continue
    if cn.startswith(('monster_', 'char_', 'npc_')): rad = 48.0
    elif cn.startswith(('item_', 'ammo_', 'weapon_', 'powerup_', 'moveable_')): rad = 16.0
    elif cn in ('func_emitter', 'func_smoke'): rad = 64.0
    elif cn.startswith(('env_', 'func_animate', 'commoutside_vehicle', 'idAnimated')) or cn.endswith('_vehicle'): rad = 96.0
    else: continue
    o = d3map.ent_origin(e)
    a, ag = sphere_cover(o, rad, mask, tsky)
    if a > 0:
        rows.append((a, nm, cn, rad, float(np.linalg.norm(o - eye)), (e.get('model') or '')[-30:]))
rows.sort(reverse=True)
for a, nm, cn, rad, dist, m in rows[:12]:
    print('   %-30s %-26s r=%3.0f dist=%6.0f  sky share %.4f  %s' % (nm, cn, rad, dist, a, m))
if not rows: print('   none')
print('--- fog / blend lights (all in map)')
mats = d3mtr.load_materials([scene.ROOT + '/pak000', scene.ROOT + '/pak005', scene.ROOT + '/pak006', scene.ROOT + '/pak007'])[0]
P = eye[None, None, :] + D * tsky[..., None]
anyfog = np.zeros((H, W), bool); anyblend = np.zeros((H, W), bool)
for e in ents:
    if e.get('classname') != 'light': continue
    tex = (e.get('texture') or '').lower()
    if tex not in mats: continue
    fl = mats[tex].flags
    isfog = 'foglight' in fl; isblend = 'blendlight' in fl
    if not (isfog or isblend): continue
    if e.get('light_target'):
        print('   projected', tex, e.get('name'), '(not evaluated)'); continue
    o = d3map.ent_origin(e)
    if e.get('light_center'): o = o + np.array([float(v) for v in e.get('light_center').split()])
    rr = np.array([float(v) for v in (e.get('light_radius') or '300 300 300').split()])
    R, _ = d3map.ent_axis(e)
    # local coordinates of the ray: q = R^T (p - o)
    oe = (eye - o) @ R; Dl = D @ R
    with np.errstate(divide='ignore', invalid='ignore'):
        t1 = (-rr - oe) / Dl; t2 = (rr - oe) / Dl
    tn = np.nanmax(np.minimum(t1, t2), axis=2); tx = np.nanmin(np.maximum(t1, t2), axis=2)
    seg = (tx >= np.maximum(tn, 0)) & (np.maximum(tn, 0) < tsky)
    Pl = (P - o) @ R
    inside = np.all(np.abs(Pl) <= rr, axis=2)
    if isfog:
        f = (seg & mask).mean()
        if f > 0: print('   FOG   %-14s %-26s radius %-14s sky pixels whose ray crosses it: %.4f' % (e.get('name'), tex, e.get('light_radius'), f)); anyfog |= seg & mask
    else:
        f = (inside & mask).mean()
        if f > 0: print('   BLEND %-14s %-26s radius %-14s sky hit points inside: %.4f' % (e.get('name'), tex, e.get('light_radius'), f)); anyblend |= inside & mask
print('   total sky pixels under any fog volume %.4f ; under any blend light %.4f' % (anyfog.mean(), anyblend.mean()))
