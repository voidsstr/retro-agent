"""Find DOOM 3 viewpoints (pitch 0, 90-degree 4:3 view) where a cube-mapped sky fills
much of the screen.

  python3 -I skyfind.py <extracted base dir> <out dir> <map> [<map> ...]

For every map:
  1. builds the world: worldspawn + entity brushDef3 brushes (entity origin/rotation
     applied), patchDef2/3 patches (tessellated), and static .lwo/.ase models of
     func_static-like entities (world.py / buildworld.py);
  2. finds every standing spot on a 32-unit XY grid: each upward-facing collision
     surface under a vertical ray (normal z > 0.7) with 74 units of head room and the
     player box free of solid brushes;
  3. keeps only the spots REACHABLE on foot (steps <= 34 units, drops allowed, a clear
     path at knee and head height, doors treated as open) from gameplay entities
     (info_player_start, items, ammo, weapons, ground monsters, path_corner,
     moveables), so sky-box floors, roofs and terrain beyond the play area drop out;
  4. casts a coarse 16x12 fan at 24 yaws from each spot's eye (floor + 68);
  5. refines the best spots (non-max suppressed) with a 64x48 fan at 2-degree steps.
First-hit rule (rc.c): the face through which a ray ENTERS a brush decides; invisible
non-blocking materials (nodraw, clip, triggers, visportals, monster/player clip ...)
are passed through; caulk and other invisible solids are 'void'; drawn translucent
surfaces (glass) are a first hit, and the ray also continues to the first opaque
surface ("sky through translucent").
"""
import bisect
import json
import math
import os
import sys
import time
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np  # noqa: E402

from buildworld import build  # noqa: E402
from world import view_dirs, PASS, SEAL, OPAQUE, TRANSL  # noqa: E402

VIEWH = 68.0       # pm_normalviewheight
PLAYERH = 74.0     # pm_normalheight
STEP = 32.0
MAXSTEP = 34.0     # step 16 + a 45-degree slope over 32 units

SEED_PREFIXES = ('info_player_start', 'item_', 'ammo_', 'weapon_', 'monster_', 'path_corner',
                 'moveable_', 'env_ragdoll_')
SEED_EXCLUDE = ('monster_flying_',)


def map_bounds(w):
    mn = w.baabb[:, :3].min(axis=0)
    mx = w.baabb[:, 3:].max(axis=0)
    if len(w.tri):
        T = w.tri.reshape(-1, 3)
        mn = np.minimum(mn, T.min(axis=0))
        mx = np.maximum(mx, T.max(axis=0))
    return mn, mx


def fib_sphere(n):
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = math.pi * (1 + 5 ** 0.5) * i
    return np.column_stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)])


class Grid:
    def __init__(self, w, step=STEP):
        self.w = w
        self.step = step
        mn, mx = map_bounds(w)
        self.mn, self.mx = mn, mx
        self.x0 = math.floor(mn[0] / step) * step + step / 2
        self.y0 = math.floor(mn[1] / step) * step + step / 2
        self.nx = int((mx[0] - self.x0) // step) + 1
        self.ny = int((mx[1] - self.y0) // step) + 1
        self.ztop = mx[2] + 64
        self.cols = {}      # (ix,iy) -> list of (z, nz) for all entry hits going down
        self.spots = None   # (n,3)
        self.spot_ij = None

    def xy(self, ix, iy):
        return self.x0 + ix * self.step, self.y0 + iy * self.step

    def scan(self):
        w = self.w
        down = np.array([0.0, 0.0, -1.0])
        tmax = self.ztop - self.mn[2] + 64
        cand, cij = [], []
        for ix in range(self.nx):
            for iy in range(self.ny):
                x, y = self.xy(ix, iy)
                ht, hn, hr = w.rc.allhits(np.array([x, y, self.ztop]), down, tmax=tmax, maxh=96)
                if len(ht) == 0:
                    continue
                zs = self.ztop - ht
                self.cols[(ix, iy)] = (zs, hn[:, 2].copy())
                for z, n in zip(zs, hn):
                    if n[2] > 0.7:
                        cand.append((x, y, z))
                        cij.append((ix, iy))
        cand = np.array(cand).reshape(-1, 3)
        cij = np.array(cij, dtype=np.int64).reshape(-1, 2)
        if len(cand) == 0:
            self.spots, self.spot_ij = cand, cij
            return
        O = cand + [0, 0, 0.5]
        r = w.rc.cast(O, np.tile([0, 0, 1.0], (len(O), 1)), mode=1, tmax=PLAYERH + 4)
        ok = r['t'] > PLAYERH
        offs = [(0, 0, 2), (0, 0, 37), (0, 0, 72), (15, 15, 20), (-15, 15, 20), (15, -15, 20),
                (-15, -15, 20), (15, 15, 72), (-15, 15, 72), (15, -15, 72), (-15, -15, 72)]
        for off in offs:
            ok &= w.rc.points(cand + off, mask=3) < 0
        # the floor must be a visible (drawn, opaque, non-sky) surface within 24 units under the
        # standing surface: rules out the tops of caulk/clip structure outside the sealed level
        eyes = cand + [0, 0, VIEWH]
        r = w.rc.cast(eyes, np.tile([0, 0, -1.0], (len(eyes), 1)), mode=0, tmax=VIEWH + 24)
        om = r['omat']
        okfloor = (om >= 0) & (w.matcls[np.maximum(om, 0)] == OPAQUE) & ~w.matsky[np.maximum(om, 0)]
        ok &= okfloor
        # the eye must not look into the void: a 128-direction sphere of rays may hit
        # caulk / nothing for at most 5 % of directions
        sph = fib_sphere(128)
        idx = np.nonzero(ok)[0]
        for s0 in range(0, len(idx), 2000):
            ii = idx[s0:s0 + 2000]
            O = np.repeat(eyes[ii], len(sph), axis=0)
            DD = np.tile(sph, (len(ii), 1))
            rr = w.rc.cast(O, DD, mode=0)
            om = rr['omat']
            void = (om < 0) | (w.matcls[np.maximum(om, 0)] == SEAL)
            vf = void.reshape(len(ii), len(sph)).mean(axis=1)
            ok[ii[vf > 0.05]] = False
        # de-duplicate spots closer than 8 units in z within a column (stacked coplanar faces)
        self.spots = cand[ok]
        self.spot_ij = cij[ok]
        order = np.lexsort((-self.spots[:, 2], self.spot_ij[:, 1], self.spot_ij[:, 0]))
        self.spots = self.spots[order]
        self.spot_ij = self.spot_ij[order]
        keep = np.ones(len(self.spots), bool)
        for i in range(1, len(self.spots)):
            if (self.spot_ij[i] == self.spot_ij[i - 1]).all() and abs(self.spots[i, 2] - self.spots[i - 1, 2]) < 8:
                keep[i] = False
        self.spots = self.spots[keep]
        self.spot_ij = self.spot_ij[keep]
        # column -> sorted z of spots
        self.col_spots = {}
        for i, (ij, p) in enumerate(zip(self.spot_ij, self.spots)):
            self.col_spots.setdefault((int(ij[0]), int(ij[1])), []).append((p[2], i))
        for k in self.col_spots:
            self.col_spots[k].sort()

    def edges(self):
        """directed edges A->B between neighbouring columns (walk / step / drop)."""
        w = self.w
        src, dst, h1o, h1d, kind = [], [], [], [], []
        for i, (ij, p) in enumerate(zip(self.spot_ij, self.spots)):
            za = p[2]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    key = (int(ij[0]) + dx, int(ij[1]) + dy)
                    lst = self.col_spots.get(key)
                    if not lst:
                        continue
                    zs = [z for z, _ in lst]
                    k = bisect.bisect_right(zs, za + MAXSTEP) - 1
                    if k < 0:
                        continue
                    zb, j = lst[k]
                    # the highest hit in column B at or below za+MAXSTEP+... must be zb's floor
                    czs, cnz = self.cols[key]
                    above = czs[(czs <= za + MAXSTEP + 1e-3) & (czs > zb + 1.0)]
                    if len(above):
                        continue
                    src.append(i)
                    dst.append(j)
                    kind.append(0 if zb >= za - MAXSTEP else 1)
        src = np.array(src, dtype=np.int64)
        dst = np.array(dst, dtype=np.int64)
        kind = np.array(kind, dtype=np.int64)
        if len(src) == 0:
            return src, dst, kind
        A = self.spots[src]
        B = self.spots[dst]
        base = np.maximum(A[:, 2], B[:, 2])
        ok = np.ones(len(src), bool)
        for h in (18.0, 40.0, 64.0):
            O = np.column_stack([A[:, 0], A[:, 1], base + h])
            T = np.column_stack([B[:, 0], B[:, 1], base + h])
            D = T - O
            L = np.linalg.norm(D, axis=1)
            r = w.rc.cast(O, D / L[:, None], mode=1, tmax=1e5)
            ok &= r['t'] >= L - 0.5
            ok &= w.rc.points(O, mask=3) < 0
        return src[ok], dst[ok], kind[ok]

    def nearest_spot(self, p, xy_r=48.0, dz_up=96.0, dz_down=8.0):
        ix = int(round((p[0] - self.x0) / self.step))
        iy = int(round((p[1] - self.y0) / self.step))
        best, bd = None, 1e9
        rr = int(math.ceil(xy_r / self.step))
        for dx in range(-rr, rr + 1):
            for dy in range(-rr, rr + 1):
                for z, i in self.col_spots.get((ix + dx, iy + dy), []):
                    s = self.spots[i]
                    dxy = math.hypot(s[0] - p[0], s[1] - p[1])
                    dz = p[2] - z
                    if dxy <= xy_r and -dz_down <= dz <= dz_up:
                        d = dxy + abs(dz) * 0.5
                        if d < bd:
                            best, bd = i, d
        return best


def reachable(grid, ents):
    src, dst, kind = grid.edges()
    n = len(grid.spots)
    adj = [[] for _ in range(n)]
    for a, b in zip(src.tolist(), dst.tolist()):
        adj[a].append(b)
    seeds = []
    seed_names = []
    for e in ents:
        cls = e.kv.get('classname', '')
        if not any(cls.startswith(p) for p in SEED_PREFIXES):
            continue
        if any(cls.startswith(p) for p in SEED_EXCLUDE):
            continue
        if 'origin' not in e.kv:
            continue
        o = np.array([float(x) for x in e.kv['origin'].split()[:3]])
        i = grid.nearest_spot(o)
        if i is not None:
            seeds.append(i)
            seed_names.append(e.kv.get('name', cls))
    reach = np.zeros(n, bool)
    dq = deque()
    for s in seeds:
        if not reach[s]:
            reach[s] = True
            dq.append(s)
    while dq:
        a = dq.popleft()
        for b in adj[a]:
            if not reach[b]:
                reach[b] = True
                dq.append(b)
    return reach, len(seeds), len(src)


def fan_eval(w, eye, yaw, W, H):
    D = view_dirs(yaw, W, H)
    r = w.rc.cast(eye, D, mode=0)
    mat = r['mat']
    sky_first = (mat >= 0) & w.matsky[np.maximum(mat, 0)]
    omat = r['omat']
    sky_opaque = (omat >= 0) & w.matsky[np.maximum(omat, 0)]
    return r, sky_first, sky_opaque


def coarse_scores(w, eyes, yaws, W=16, H=12):
    """returns (n, nyaws) first-hit sky fraction and (n, nyaws) fraction whose first
    OPAQUE hit is sky (i.e. sky seen directly or through glass / translucent surfaces)"""
    n = len(eyes)
    D = np.stack([view_dirs(y, W, H) for y in yaws])  # (ny, W*H, 3)
    ny, nr, _ = D.shape
    out = np.zeros((n, ny), dtype=np.float32)
    out2 = np.zeros((n, ny), dtype=np.float32)
    chunk = max(1, 400000 // (ny * nr))
    DD0 = D.reshape(-1, 3)
    for s in range(0, n, chunk):
        e = eyes[s:s + chunk]
        m = len(e)
        O = np.repeat(e, ny * nr, axis=0)
        DD = np.tile(DD0, (m, 1))
        r = w.rc.cast(O, DD, mode=0)
        mat = r['mat']
        sky = (mat >= 0) & w.matsky[np.maximum(mat, 0)]
        om = r['omat']
        skyo = (om >= 0) & w.matsky[np.maximum(om, 0)]
        out[s:s + m] = sky.reshape(m, ny, nr).mean(axis=2)
        out2[s:s + m] = skyo.reshape(m, ny, nr).mean(axis=2)
    return out, out2


def nms(spots, score, radius, k):
    order = np.argsort(-score)
    keep = []
    for i in order:
        if score[i] <= 0:
            break
        p = spots[i]
        if all(np.linalg.norm((spots[j] - p)[:2]) > radius or abs(spots[j][2] - p[2]) > 96 for j in keep):
            keep.append(i)
        if len(keep) >= k:
            break
    return keep


def describe_hits(w, r, top=8):
    mat = r['mat']
    names = {}
    for m in mat:
        key = w.mt.names[m] if m >= 0 else '<nothing>'
        names[key] = names.get(key, 0) + 1
    tot = len(mat)
    return [(k, round(v / tot, 4)) for k, v in sorted(names.items(), key=lambda kv: -kv[1])[:top]]


def refine(w, eye, y0, span=14.0, step=2.0, W=64, H=48, through=False):
    best = None
    for y in np.arange(y0 - span, y0 + span + 1e-6, step):
        r, sf, so = fan_eval(w, eye, y % 360, W, H)
        v = float(so.mean()) if through else float(sf.mean())
        if best is None or v > best[0]:
            best = (v, float(y % 360), r, sf, so)
    return best


def glass_cube_hits(w, r):
    """first hits on translucent materials that sample a cube map (reflective glass)"""
    mat = r['mat']
    ok = (mat >= 0) & (w.matcls[np.maximum(mat, 0)] == TRANSL) & w.matcube[np.maximum(mat, 0)]
    names = {}
    for m in mat[ok]:
        names[w.mt.names[m]] = names.get(w.mt.names[m], 0) + 1
    return float(ok.mean()), sorted(names.items(), key=lambda kv: -kv[1])


def run_map(base, outdir, mapname, step=STEP, topk=12, noclip=False):
    t0 = time.time()
    w, stats = build(base, mapname)
    skymats = sorted({w.mt.names[i] for i in range(len(w.mt.names)) if w.mt.sky[i]})
    info = {'map': mapname, 'sky_materials_used': skymats, 'model_stats': {
        'models_loaded': stats.get('models_loaded'), 'model_tris': stats.get('model_tris'),
        'missing': sorted(set(stats.get('missing', []))), 'errors': stats.get('errors'),
        'hidden_skipped': stats.get('hidden_skipped'), 'skipped_classes': stats.get('skipped_classes')}}
    if not skymats:
        info['note'] = 'no sky material in this map'
        return info, w, None
    g = Grid(w, step)
    g.scan()
    info['standing_spots'] = int(len(g.spots))
    reach, nseeds, nedges = reachable(g, w.ents)
    info['seeds'] = nseeds
    info['edges'] = nedges
    info['reachable_spots'] = int(reach.sum())
    # noclip mode: every standable spot that passed the floor / head-room / visible-floor /
    # void-sphere checks, reachable by walking or not (setviewpos + noclip can put the eye there)
    sel = np.ones(len(g.spots), bool) if noclip else reach
    info['search_set'] = 'all_standable' if noclip else 'reachable'
    spots = g.spots[sel]
    sreach = reach[sel]
    eyes = spots + [0, 0, VIEWH]
    yaws = np.arange(0, 360, 15.0)
    sc, sc2 = coarse_scores(w, eyes, yaws)
    best_y = sc.argmax(axis=1)
    best = sc.max(axis=1)
    best_y2 = sc2.argmax(axis=1)
    best2 = sc2.max(axis=1)
    info['reachable_spots_with_sky_coarse'] = int((best > 0).sum())
    info['reachable_spots_with_sky_through_translucent_coarse'] = int((best2 > 0).sum())
    results = []
    for through, score, by in ((False, best, best_y), (True, best2 - best, best_y2)):
        keep = nms(spots, score, radius=256, k=topk * 2)
        for i in keep:
            eye = eyes[i]
            v, y, r, sf, so = refine(w, eye, yaws[by[i]], through=through)
            om = r['omat']
            voidf = float(((om < 0) | (w.matcls[np.maximum(om, 0)] == SEAL)).mean())
            gf, gn = glass_cube_hits(w, r)
            res = {'search': 'through_translucent' if through else 'first_hit',
                   'reachable_on_foot': bool(sreach[i]),
                   'floor': [round(float(c), 2) for c in spots[i]], 'eye': [round(float(c), 2) for c in eye],
                   'yaw': round(y, 1), 'sky_first_64x48': round(float(sf.mean()), 4), 'void_64x48': round(voidf, 4),
                   'sky_through_translucent_64x48': round(float(so.mean()), 4),
                   'cube_glass_first_64x48': round(gf, 4), 'cube_glass': gn[:4],
                   'coarse_16x12': round(float(best[i]), 4), 'coarse_through_16x12': round(float(best2[i]), 4),
                   'hits': describe_hits(w, r)}
            results.append(res)
    results.sort(key=lambda d: -max(d['sky_first_64x48'], d['sky_through_translucent_64x48']))
    info['results'] = results[:2 * topk]
    info['seconds'] = round(time.time() - t0, 1)
    np.save(os.path.join(outdir, '%s_spots.npy' % mapname),
            np.column_stack([g.spots, reach, np.zeros(len(g.spots))]))
    np.save(os.path.join(outdir, '%s_%s_scores.npy' % (mapname, 'noclip' if noclip else 'reach')),
            np.column_stack([spots, best, yaws[best_y], best2, yaws[best_y2]]))
    return info, w, g


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    noclip = '--noclip' in sys.argv
    base, outdir = args[0], args[1]
    os.makedirs(outdir, exist_ok=True)
    for m in args[2:]:
        info, w, g = run_map(base, outdir, m, noclip=noclip)
        with open(os.path.join(outdir, '%s%s.json' % (m, '_noclip' if noclip else '')), 'w') as f:
            json.dump(info, f, indent=1)
        print(json.dumps({k: v for k, v in info.items() if k != 'results'}, indent=None))
        for r in info.get('results', [])[:10]:
            print('  [%s%s] eye %s yaw %5.1f sky %.3f (thru transl %.3f, cube-glass %.3f, void %.3f) %s %s' % (
                r['search'][:5], '' if r['reachable_on_foot'] else ' NOCLIP-ONLY', r['eye'], r['yaw'], r['sky_first_64x48'], r['sky_through_translucent_64x48'],
                r['cube_glass_first_64x48'], r['void_64x48'], r['hits'][:3], r['cube_glass'][:2]))
        sys.stdout.flush()


if __name__ == '__main__':
    main()
