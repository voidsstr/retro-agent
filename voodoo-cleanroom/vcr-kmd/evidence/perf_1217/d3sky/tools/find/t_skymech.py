"""Per single-player map: which sky materials appear, on which entity classes, and whether
any portal-sky mechanism (func_portalsky entity or textures/smf/portal_sky material) exists."""
import sys, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
from mapparse import parse_map
from mtr import load_materials, default_roots
base = sys.argv[1]
mats, _ = load_materials(default_roots(base))
for f in sorted(glob.glob(os.path.join(base, 'pak000/maps/game/*.map'))):
    ents = parse_map(f)
    skyfaces = {}
    portal = 0
    psky = 0
    for e in ents:
        cls = e.kv.get('classname', '')
        if cls.lower() == 'func_portalsky':
            portal += 1
        for sides in e.brushes:
            for s in sides:
                n = s[4].lower()
                if 'portal_sky' in n:
                    psky += 1
                m = mats.get(n)
                if m is not None and m.sky:
                    skyfaces.setdefault((n, cls), 0)
                    skyfaces[(n, cls)] += 1
        for (mat, w, h, pts) in e.patches:
            n = mat.lower()
            if 'portal_sky' in n:
                psky += 1
            m = mats.get(n)
            if m is not None and m.sky:
                skyfaces.setdefault((n + ' [patch]', cls), 0)
                skyfaces[(n + ' [patch]', cls)] += 1
    print('%-16s portalsky_ents=%d portal_sky_faces=%d  %s' % (os.path.basename(f)[:-4], portal, psky,
          ', '.join('%s on %s x%d' % (k[0], k[1], v) for k, v in sorted(skyfaces.items())) or 'NO SKY'))
