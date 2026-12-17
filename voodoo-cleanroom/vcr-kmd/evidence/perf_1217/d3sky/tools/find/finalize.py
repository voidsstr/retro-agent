"""Final measurement of chosen viewpoints.

  python3 -I finalize.py <base> <outdir> <map> X,Y,FLOORZ,YAW[,keepyaw] ...

For each spot: eye = floor + 68; yaw refined at 1-degree steps within +-10 (unless
'keepyaw'); reports, for a 64x48 fan and for the full 640x480 pixel grid:
  sky_first      share whose first hit is a sky (cube-map skybox) material
  glass_cube     share whose first hit is a translucent material with a cube-map stage
  sky_behind     share whose first OPAQUE hit is sky (directly or through translucent)
  void           share hitting caulk / nothing
plus the top first-hit materials, the floor under the eye, the nearest gameplay
entities, particle emitters inside the view, and a 640x480 false-colour render.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from buildworld import build  # noqa: E402
from render import view_image  # noqa: E402
from skyfind import refine, describe_hits, VIEWH  # noqa: E402
from world import view_dirs, SEAL, TRANSL  # noqa: E402


def fractions(w, eye, yaw, W, H):
    D = view_dirs(yaw, W, H)
    r = w.rc.cast(eye, D, mode=0)
    mat, om = r['mat'], r['omat']
    ok = mat >= 0
    sky_first = ok & w.matsky[np.maximum(mat, 0)]
    glass = ok & (w.matcls[np.maximum(mat, 0)] == TRANSL) & w.matcube[np.maximum(mat, 0)]
    sky_behind = (om >= 0) & w.matsky[np.maximum(om, 0)]
    void = (om < 0) | (w.matcls[np.maximum(om, 0)] == SEAL)
    # rows: share of sky per screen row band (top/middle/bottom thirds)
    sf = sky_first.reshape(H, W)
    bands = [float(sf[: H // 3].mean()), float(sf[H // 3: 2 * H // 3].mean()), float(sf[2 * H // 3:].mean())]
    return dict(sky_first=float(sky_first.mean()), glass_cube=float(glass.mean()),
                sky_behind=float(sky_behind.mean()), void=float(void.mean()),
                sky_thirds_top_mid_bottom=[round(b, 4) for b in bands]), r


def in_view(eye, yaw, p, maxd=3000.0):
    d = np.asarray(p) - eye
    dist = np.linalg.norm(d)
    if dist > maxd or dist < 1:
        return False
    y = math.radians(yaw)
    f = np.array([math.cos(y), math.sin(y), 0.0])
    l = np.array([-math.sin(y), math.cos(y), 0.0])
    x = d @ f
    if x <= 0:
        return False
    return abs(d @ l) / x <= 1.0 and abs(d[2]) / x <= 0.75


def main():
    base, outdir, mapname = sys.argv[1], sys.argv[2], sys.argv[3]
    w, st = build(base, mapname, verbose=False)
    out = []
    for spec in sys.argv[4:]:
        parts = spec.split(',')
        x, y, zf, yaw = [float(v) for v in parts[:4]]
        keep = len(parts) > 4 and parts[4] == 'keepyaw'
        through = len(parts) > 4 and parts[4] == 'through'   # rank yaw by sky behind glass
        eye = np.array([x, y, zf + VIEWH])
        if not keep:
            v, yaw, r, sf, so = refine(w, eye, yaw, span=10, step=1, through=through)
        yaw = float(round(yaw)) % 360.0
        f64, r64 = fractions(w, eye, yaw, 64, 48)
        f640, r640 = fractions(w, eye, yaw, 640, 480)
        # floor and clearance
        rd = w.rc.cast(eye, np.array([[0, 0, -1.0]]), mode=0)
        floor_mat = w.mt.names[rd['mat'][0]] if rd['mat'][0] >= 0 else None
        ru = w.rc.cast(eye - [0, 0, VIEWH - 0.5], np.array([[0, 0, 1.0]]), mode=1)
        # gameplay entities nearby and emitters in view
        near = []
        emit = []
        for e in w.ents:
            cls = e.kv.get('classname', '')
            if 'origin' not in e.kv:
                continue
            o = np.array([float(v) for v in e.kv['origin'].split()[:3]])
            d = float(np.linalg.norm(o - eye))
            if cls.startswith(('item_', 'ammo_', 'weapon_', 'monster_', 'info_player_start', 'path_corner',
                               'moveable_')) and d < 768:
                near.append((round(d), cls, e.kv.get('name', '')))
            if cls in ('func_emitter', 'func_fx', 'func_smoke', 'func_splat') and in_view(eye, yaw, o):
                emit.append((round(d), cls, e.kv.get('model', '')))
        near.sort()
        emit.sort()
        img, fs, fo, _ = view_image(w, eye, yaw, 640, 480)
        png = os.path.join(outdir, '%s_%d_%d_%d.png' % (mapname, int(x), int(y), int(yaw)))
        Image.fromarray(img).save(png)
        res = {'map': mapname, 'eye': [round(float(c), 2) for c in eye], 'yaw': round(float(yaw), 1),
               'setviewpos': '%g %g %g %g' % (round(eye[0], 2), round(eye[1], 2), round(eye[2], 2), round(yaw)),
               'fan_64x48': {k: (round(v, 4) if isinstance(v, float) else v) for k, v in f64.items()},
               'grid_640x480': {k: (round(v, 4) if isinstance(v, float) else v) for k, v in f640.items()},
               'hits_64x48': describe_hits(w, r64, top=10),
               'floor_material': floor_mat, 'floor_dz': round(float(rd['t'][0]) - VIEWH, 2),
               'headroom': round(float(ru['t'][0]), 1),
               'gameplay_entities_within_768': near[:8], 'emitters_in_view': emit[:10],
               'render': png}
        out.append(res)
        print(json.dumps(res))
    with open(os.path.join(outdir, 'final_%s.json' % mapname), 'w') as f:
        json.dump(out, f, indent=1)


if __name__ == '__main__':
    main()
