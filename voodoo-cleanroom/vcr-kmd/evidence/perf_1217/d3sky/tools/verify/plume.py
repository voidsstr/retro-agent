"""Particle emitters vs the claimed sky pixels. For each func_emitter/func_smoke: parse its .prt (all stages), then
(a) a swept-volume upper bound (union of spheres along the cone, radius = spread + sqrt2*max size) and
(b) a Monte Carlo of the particle system at 24 random times (Doom 3 ParticleOrigin/ParticleVerts formulas, view-aligned
quads, depth-tested against the sky hit), giving the share of the VIEW that is claimed sky veiled by >=1 particle,
and the mean alpha-weighted veil (vertex colour alpha x fade; texture alpha ignored, so an over-estimate)."""
import sys, re, math, glob, collections
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
import scene, d3map, d3mtr
scene.ROOT = sys.argv[2]
mapname = sys.argv[3]; x, y, z, yaw = map(float, sys.argv[4:8]); skymat = sys.argv[8]; glassmat = sys.argv[9] if len(sys.argv) > 9 else None
W, H = 640, 480
sc = scene.proc_scene(mapname)
res, names, kinds = scene.write_and_cast(sc, 'proc', [(x, y, z, yaw, W, H)], 'plm_%s' % mapname, '/tmp/claude-1000/s/853737761776/scratchpad/vfy_out', 1.0, 0)
r = res[0]
sky_ids = [i for i, (n, c) in enumerate(names) if n == skymat]
if glassmat:
    gl_ids = [i for i, (n, c) in enumerate(names) if n == glassmat]
    mask = np.isin(r['fm'], gl_ids) & np.isin(r['om'], sky_ids); tsky = r['ot'].astype(np.float64)
else:
    mask = np.isin(r['fm'], sky_ids); tsky = r['ft'].astype(np.float64)
eye = np.array([x, y, z]); cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
fw = np.array([cy, sy, 0.0]); lf = np.array([-sy, cy, 0.0]); up = np.array([0, 0, 1.0])
pxs = (np.arange(W) + 0.5) / W * 2 - 1; pys = 1 - (np.arange(H) + 0.5) / H * 2
SX, SY = np.meshgrid(pxs * 1.0, pys * 0.75)
D = fw[None, None, :] - SX[..., None] * lf[None, None, :] + SY[..., None] * up[None, None, :]
Dn = D / np.linalg.norm(D, axis=2, keepdims=True)
skydepth = tsky * (Dn @ fw)          # forward depth of the sky point at each pixel
# --- particle decls
def toks(s):
    return re.findall(r'"[^"]*"|[{}]|[^\s{}]+', s)
decls = {}
for f in glob.glob(scene.ROOT + '/pak000p/particles/*.prt'):
    s = open(f, 'rb').read().decode('latin-1')
    s = re.sub(r'//[^\n]*', '', s); s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
    t = toks(s); i = 0
    while i < len(t):
        if t[i].lower() == 'particle' and i + 2 < len(t) and t[i + 2] == '{':
            name = t[i + 1].lower(); j = i + 3; depth = 1; stages = []; cur = None
            while j < len(t) and depth > 0:
                if t[j] == '{':
                    depth += 1
                    if depth == 2: cur = []
                elif t[j] == '}':
                    depth -= 1
                    if depth == 1 and cur is not None: stages.append(cur); cur = None
                elif depth == 2: cur.append(t[j].strip('"'))
                j += 1
            decls[name] = stages; i = j
        else:
            i += 1
def num(v):
    try: return float(v)
    except: return None
def parse_stage(tk):
    st = dict(count=1, material='', time=1.0, cycles=0.0, bunching=1.0, dist=('rect', [0, 0, 0]), dirt=('cone', [90.0]),
              orient='view', speed=(0.0, 0.0), size=(1.0, 1.0), aspect=(1.0, 1.0), fadeIn=0.0, fadeOut=0.0,
              color=[1, 1, 1, 1], gravity=(0.0, False), offset=[0, 0, 0], randomDistribution=True, hidden=False)
    i = 0
    def rng(i):
        a = num(tk[i + 1]); b = a
        if i + 3 < len(tk) and tk[i + 2].lower() == 'to': b = num(tk[i + 3]); return (a, b), i + 4
        return (a, b), i + 2
    while i < len(tk):
        k = tk[i].lower()
        if k in ('count', 'time', 'cycles', 'bunching', 'fadein', 'fadeout', 'fadeindex', 'boundsexpansion', 'deadtime', 'timeoffset'):
            v = num(tk[i + 1]); st[{'fadein': 'fadeIn', 'fadeout': 'fadeOut'}.get(k, k)] = v; i += 2
        elif k == 'material': st['material'] = tk[i + 1].lower(); i += 2
        elif k == 'distribution':
            kind = tk[i + 1].lower(); vals = []; j = i + 2
            while j < len(tk) and num(tk[j]) is not None: vals.append(num(tk[j])); j += 1
            st['dist'] = (kind, vals); i = j
        elif k == 'direction':
            kind = tk[i + 1].lower(); vals = []; j = i + 2
            while j < len(tk) and num(tk[j]) is not None: vals.append(num(tk[j])); j += 1
            st['dirt'] = (kind, vals); i = j
        elif k == 'orientation':
            st['orient'] = tk[i + 1].lower(); j = i + 2
            while j < len(tk) and num(tk[j]) is not None: j += 1
            i = j
        elif k in ('speed', 'size', 'aspect', 'rotation'):
            v, i = rng(i); st[k] = v
        elif k == 'color' or k == 'fadecolor':
            if k == 'color': st['color'] = [num(v) for v in tk[i + 1:i + 5]]
            i += 5
        elif k == 'gravity':
            if tk[i + 1].lower() == 'world': st['gravity'] = (num(tk[i + 2]), True); i += 3
            else: st['gravity'] = (num(tk[i + 1]), False); i += 2
        elif k == 'offset': st['offset'] = [num(v) for v in tk[i + 1:i + 4]]; i += 4
        elif k == 'randomdistribution': st['randomDistribution'] = num(tk[i + 1]) != 0; i += 2
        elif k == 'hidden': st['hidden'] = num(tk[i + 1]) != 0; i += 2
        else: i += 1
    return st
mats = d3mtr.load_materials([scene.ROOT + '/pak000', scene.ROOT + '/pak005', scene.ROOT + '/pak006', scene.ROOT + '/pak007'])[0]
rng_ = np.random.default_rng(12345)
TEX = {'textures/particles/dustcloud': np.load('/tmp/claude-1000/s/853737761776/scratchpad/vfy_out/tex_dustcloud.npy'),
       'textures/particles/dustcloud_opaque': np.load('/tmp/claude-1000/s/853737761776/scratchpad/vfy_out/tex_dustcloud_opaque.npy')}
BLENDMODE = {'textures/particles/dustcloud': 'add', 'textures/particles/dustcloud_opaque': 'blend'}
FTIMES = rng_.uniform(0, 1000, 24)
TRANS = np.ones((24, H, W))      # product of (1 - effective alpha) of alpha-blended particles in front of the sky
ADD = np.zeros((24, H, W))       # additive brightening (0..1 per channel, luminance) in front of the sky
UNKNOWN = set()
print('%s: claimed-sky pixels %.4f' % (mapname, mask.mean()))
for e in sc.ents[1:]:
    cn = (e.get('classname') or '')
    if cn not in ('func_emitter', 'func_smoke'): continue
    m = (e.get('model') or e.get('smoke') or '').lower()
    pname = m[:-4] if m.endswith('.prt') else m
    if pname not in decls: continue
    o = d3map.ent_origin(e); R, _ = d3map.ent_axis(e)     # world = R @ local + o
    if np.linalg.norm(o - eye) > 8000: continue
    bound = np.zeros((H, W), bool); veil_any = np.zeros((H, W)); veil_a = np.zeros((H, W))
    info = []
    for tk in decls[pname]:
        st = parse_stage(tk)
        if st['hidden']: continue
        T = st['time']; smax = max(abs(st['speed'][0]), abs(st['speed'][1])); szmax = max(st['size']) * max(1.0, max(st['aspect'])) * math.sqrt(2)
        kind, dv = st['dist']; ext = math.sqrt(sum(v * v for v in (dv + [0, 0, 0])[:3]))
        dk, dvv = st['dirt']; theta = math.radians(min(180.0, (dvv + [90])[0])) if dk == 'cone' else math.pi
        g, gw = st['gravity']
        info.append('%s count %d time %.1f speed<=%.0f size<=%.0f dist %s %s dir %s %s alpha %.2f' % (st['material'], st['count'], T, smax, max(st['size']), kind, dv, dk, dvv, st['color'][3] if st['color'][3] is not None else -1))
        # (a) swept bound
        for tt in np.linspace(0, T, 25):
            dist = smax * tt
            cl = np.array([0, 0, dist * (math.cos(theta) if theta < math.pi / 2 else 0)]) + np.array(st['offset'])
            gz = (-g if True else g) * tt * tt
            gl = (R.T @ np.array([0, 0, gz])) if gw else np.array([0, 0, gz])
            c = R @ (cl + gl) + o
            rad = ext + dist * (math.sin(theta) if theta < math.pi / 2 else 1.0) + szmax + 1
            oc = eye - c; b = Dn @ oc; cc = oc @ oc - rad * rad; disc = b * b - cc
            hit = disc >= 0; sq = np.sqrt(np.where(hit, disc, 0)); t0 = -b - sq; t1 = -b + sq
            bound |= hit & (t1 > 0) & (np.maximum(t0, 0) < tsky)
        # (b) Monte Carlo
        n = int(st['count']); life = T
        for frame in range(24):
            tnow = FTIMES[frame]
            for k in range(n):
                bunch = life * st['bunching'] * k / max(n, 1)
                age = tnow - bunch
                if age < 0: continue
                frac = (age % life) / life
                kind, dv = st['dist']; dv = (dv + [0, 0, 0, 0])[:4]
                if kind == 'rect': p = rng_.uniform(-1, 1, 3) * np.array(dv[:3])
                elif kind in ('sphere', 'cylinder'):
                    u = rng_.normal(size=3); u /= np.linalg.norm(u); p = u * np.array(dv[:3]) * rng_.uniform(0, 1)
                else: p = np.zeros(3)
                if dk == 'cone':
                    a1 = rng_.uniform(-1, 1) * math.radians((dvv + [90])[0]); a2 = rng_.uniform(-1, 1) * math.pi
                    d = np.array([math.sin(a1) * math.cos(a2), math.sin(a1) * math.sin(a2), math.cos(a1)])
                else:
                    d = p - np.array([0, 0, -((dvv + [0])[0])]); nn = np.linalg.norm(d); d = d / nn if nn > 0 else np.array([0, 0, 1.0])
                s0, s1 = st['speed']; integ = s0 * frac + (s1 - s0) * frac * frac / 2
                p = p + d * integ * life + np.array(st['offset'])
                agesec = frac * life
                if gw: p = p + R.T @ np.array([0, 0, -g]) * agesec * agesec
                else: p = p + np.array([0, 0, -g]) * agesec * agesec
                wp = R @ p + o
                v = wp - eye; fd = v @ fw
                if fd <= 1: continue
                cx = -(v @ lf) / fd; cyy = (v @ up) / fd
                ps = st['size'][0] + (st['size'][1] - st['size'][0]) * frac
                asp = st['aspect'][0] + (st['aspect'][1] - st['aspect'][0]) * frac
                wdt = ps * (asp if asp > 1 else 1); hgt = ps / (asp if asp < 1 else 1) if asp > 0 else ps
                hw = wdt / fd; hh = hgt / fd
                x0 = int(max(0, math.floor(((cx - hw) / 1.0 + 1) / 2 * W))); x1 = int(min(W, math.ceil(((cx + hw) / 1.0 + 1) / 2 * W)))
                y0 = int(max(0, math.floor((1 - (cyy + hh) / 0.75) / 2 * H))); y1 = int(min(H, math.ceil((1 - (cyy - hh) / 0.75) / 2 * H)))
                if x1 <= x0 or y1 <= y0: continue
                al = st['color'][3] if st['color'][3] is not None else 1.0
                if st['fadeIn'] and frac < st['fadeIn']: al *= frac / st['fadeIn']
                if st['fadeOut'] and frac > 1 - st['fadeOut']: al *= (1 - frac) / st['fadeOut']
                sl = (slice(y0, y1), slice(x0, x1))
                tx_ = TEX.get(st['material'])
                if tx_ is None:
                    UNKNOWN.add(st['material'])
                else:
                    xs = (np.arange(x0, x1) + 0.5) / W * 2 - 1; ys = (1 - (np.arange(y0, y1) + 0.5) / H * 2) * 0.75
                    uu = np.clip(((xs - (cx - hw)) / (2 * hw) * 128).astype(int), 0, 127)
                    vv = np.clip((((cyy + hh) - ys) / (2 * hh) * 128).astype(int), 0, 127)
                    tile = tx_[vv[:, None], uu[None, :]]
                    fadef = 1.0
                    if st['fadeIn'] and frac < st['fadeIn']: fadef *= frac / st['fadeIn']
                    if st['fadeOut'] and frac > 1 - st['fadeOut']: fadef *= (1 - frac) / st['fadeOut']
                    inf = (fd < skydepth[sl]) & mask[sl]
                    if BLENDMODE[st['material']] == 'blend':
                        ea = tile[..., 3] * (st['color'][3] if st['color'][3] is not None else 1) * fadef
                        TRANS[frame][sl] *= np.where(inf, 1 - ea, 1)
                    else:
                        lum = tile[..., :3].mean(2) * (sum(st['color'][:3]) / 3.0) * fadef
                        ADD[frame][sl] += np.where(inf, lum, 0)
                front = fd < skydepth[sl]
                veil_any[sl] += (front & mask[sl]) / 24.0 * 0 + 0
                cov = front & mask[sl]
                veil_a[sl] = np.where(cov, 1 - (1 - veil_a[sl]) * (1 - al / 24.0), veil_a[sl])
                veil_any[sl] = np.maximum(veil_any[sl], 0)
                # per-frame union is tracked below
                if 'fu' not in st: st['fu'] = np.zeros((24, H, W), bool)
                st['fu'][frame][sl] |= cov
        if 'fu' in st:
            per = st['fu'].reshape(24, -1).mean(1)
            info[-1] += ' | frames: sky veiled mean %.4f max %.4f' % (per.mean(), per.max())
    if bound.any():
        print('  %-18s %-28s dist %5.0f  swept upper bound on claimed-sky pixels: %.4f' % (e.get('name'), pname, np.linalg.norm(o - eye), (bound & mask).mean()))
        for s in info: print('      stage:', s)

sk = mask
veil = 1 - TRANS
vm = np.array([veil[f][sk].mean() for f in range(24)]) if sk.any() else np.zeros(24)
v25 = np.array([(veil[f][sk] > 0.25).mean() for f in range(24)]) if sk.any() else np.zeros(24)
am = np.array([ADD[f][sk].mean() for f in range(24)]) if sk.any() else np.zeros(24)
print('COMBINED over the claimed-sky pixels (24 frames, texture alpha sampled): alpha-blend veil mean %.3f (frame max %.3f); share of sky pixels veiled >25%%: mean %.3f max %.3f; additive brightening mean %.1f/255 (frame max %.1f/255)' % (vm.mean(), vm.max(), v25.mean(), v25.max(), am.mean() * 255, am.max() * 255))
print('   -> sky share of the VIEW veiled >25%%: mean %.4f  max %.4f' % ((v25 * sk.mean()).mean(), (v25 * sk.mean()).max()))
if UNKNOWN: print('   materials without a measured texture (not weighted):', sorted(UNKNOWN))
