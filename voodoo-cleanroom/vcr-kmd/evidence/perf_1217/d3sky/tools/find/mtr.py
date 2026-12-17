"""Doom 3 material (.mtr) parser - enough to classify surfaces for a view ray-cast.

Reads every materials/*.mtr from the extracted pk4 trees, honouring pk4 priority
(a file of the same path in a later pak replaces the earlier one, as the engine's
file system does).  For each material it records:
  * the verbatim text of the decl (CR stripped) and where it came from
  * its stages, and for each stage the cube-map image (cubeMap / cameraCubeMap)
    and the texgen keywords
  * classification flags used by the ray caster:
      drawn       - has at least one stage (or a shorthand diffusemap/bumpmap/... or guiSurf)
      opaque      - forceOpaque, or an interaction/opaque stage; else translucent
      solid       - not 'nonsolid' (render/collision sense)
      playerclip  - collision for the player (solid or playerclip keyword)
      sky         - a stage that samples a cube map with texgen skybox / wobblesky
      cube        - any stage that samples a cube map (cubeMap or cameraCubeMap)
All extracted files are treated as data only.
"""
import os
import re
import sys

TOKEN_RE = re.compile(r'"[^"]*"|//[^\n]*|/\*.*?\*/|[{}()]|[^\s{}()"]+', re.S)


def tokenize(text):
    toks = []
    for m in TOKEN_RE.finditer(text):
        t = m.group(0)
        if t.startswith('//') or t.startswith('/*'):
            continue
        toks.append((t, m.start(), m.end()))
    return toks


class Material:
    __slots__ = ('name', 'src', 'text', 'stages', 'global_toks', 'drawn', 'opaque',
                 'solid', 'playerclip', 'sky', 'cube', 'cube_stages', 'areaportal',
                 'translucent_kw', 'forceopaque', 'twosided')

    def __repr__(self):
        return '<mtr %s drawn=%d opaque=%d sky=%d cube=%d solid=%d pclip=%d src=%s>' % (
            self.name, self.drawn, self.opaque, self.sky, self.cube, self.solid,
            self.playerclip, self.src)


SHORTHAND_STAGES = {'diffusemap', 'bumpmap', 'specularmap'}
INTERACTION_BLENDS = {'diffusemap', 'bumpmap', 'specularmap'}


def parse_material_body(name, src, text, toks):
    """toks: tokens of the body, outer braces excluded."""
    m = Material()
    m.name = name
    m.src = src
    m.text = text
    m.stages = []
    m.global_toks = []
    depth = 0
    cur = None
    for t, _, _ in toks:
        if t == '{':
            depth += 1
            if depth == 1:
                cur = []
            elif cur is not None:
                cur.append(t)
            continue
        if t == '}':
            if depth == 1 and cur is not None:
                m.stages.append(cur)
                cur = None
            elif cur is not None:
                cur.append(t)
            depth -= 1
            continue
        if depth == 0:
            m.global_toks.append(t)
        elif cur is not None:
            cur.append(t)
    g = [t.lower() for t in m.global_toks]
    m.forceopaque = 'forceopaque' in g
    m.translucent_kw = 'translucent' in g
    m.twosided = 'twosided' in g
    m.areaportal = 'areaportal' in g
    m.solid = not ('nonsolid' in g)
    if 'areaportal' in g or 'trigger' in g:
        m.solid = False
    m.playerclip = m.solid or ('playerclip' in g)
    shorthand = any(t in SHORTHAND_STAGES for t in g)
    gui = 'guisurf' in g
    m.drawn = bool(m.stages) or shorthand or gui
    # opacity, roughly as idMaterial::SortCoverage decides it
    opaque = m.forceopaque or shorthand or gui
    m.cube = False
    m.sky = False
    m.cube_stages = []
    for st in m.stages:
        low = [t.lower() for t in st]
        blend = None
        if 'blend' in low:
            i = low.index('blend')
            blend = low[i + 1] if i + 1 < len(low) else None
            if blend and i + 2 < len(low) and low[i + 2] == ',':
                pass
        if blend is None or blend in INTERACTION_BLENDS or blend == 'gl_one,':
            # a stage with no blend is opaque; interaction stages are opaque surfaces
            if blend is None or blend in INTERACTION_BLENDS:
                opaque = True
        cubeimg = None
        for kw in ('cubemap', 'cameracubemap'):
            if kw in low:
                i = low.index(kw)
                cubeimg = (st[i], st[i + 1] if i + 1 < len(st) else '')
        texgens = []
        for i, t in enumerate(low):
            if t == 'texgen' and i + 1 < len(low):
                texgens.append(low[i + 1])
        if cubeimg:
            m.cube = True
            m.cube_stages.append((cubeimg, texgens, st))
            if texgens and texgens[-1] in ('skybox', 'wobblesky'):
                m.sky = True
        # videoMap cube (animatingSky) - note but it is not a cubeMap stage
    if m.translucent_kw:
        opaque = False
    m.opaque = opaque
    return m


def parse_mtr_text(text, src):
    text = text.replace('\r', '')
    toks = tokenize(text)
    mats = {}
    i = 0
    n = len(toks)
    while i < n:
        t, s0, _ = toks[i]
        if t in ('{', '}', '(', ')'):
            i += 1
            continue
        low = t.lower()
        name = t.strip('"')
        start = s0
        j = i + 1
        decltype = 'material'
        if low in ('table', 'material', 'skin', 'particle', 'sound', 'fx', 'entitydef'):
            decltype = low
            if j < n:
                name = toks[j][0].strip('"')
                j += 1
        if j >= n or toks[j][0] != '{':
            i += 1
            continue
        # find matching brace
        depth = 0
        k = j
        while k < n:
            if toks[k][0] == '{':
                depth += 1
            elif toks[k][0] == '}':
                depth -= 1
                if depth == 0:
                    break
            k += 1
        body = toks[j + 1:k]
        end = toks[k][2] if k < n else len(text)
        if decltype == 'material':
            key = name.lower()
            # line number for reference
            line = text.count('\n', 0, start) + 1
            m = parse_material_body(name, '%s:%d' % (src, line), text[start:end], body)
            if key in mats:
                mats[key + '#dup'] = m
            else:
                mats[key] = m
        i = k + 1
    return mats


def load_materials(roots):
    """roots: list of (pakname, dir) in increasing priority."""
    files = {}
    for pak, d in roots:
        md = os.path.join(d, 'materials')
        if not os.path.isdir(md):
            continue
        for fn in os.listdir(md):
            if fn.lower().endswith('.mtr'):
                files[fn.lower()] = (pak, os.path.join(md, fn), fn)
    mats = {}
    dups = []
    for key in sorted(files):
        pak, path, fn = files[key]
        with open(path, 'rb') as f:
            text = f.read().decode('latin-1')
        got = parse_mtr_text(text, '%s:materials/%s' % (pak, fn))
        for k, m in got.items():
            if k.endswith('#dup'):
                dups.append((k[:-4], m.src))
                continue
            if k in mats:
                dups.append((k, m.src + ' (first: %s)' % mats[k].src))
                continue
            mats[k] = m
    return mats, dups


def default_roots(base):
    return [(p, os.path.join(base, p)) for p in ('pak000', 'pak005', 'pak006', 'pak007')]


if __name__ == '__main__':
    base = sys.argv[1]
    mats, dups = load_materials(default_roots(base))
    print('materials:', len(mats), 'duplicates:', len(dups))
    for k in sorted(mats):
        m = mats[k]
        if m.sky:
            print('SKY ', m)
    for name in sys.argv[2:]:
        m = mats.get(name.lower())
        print(m)
        if m:
            print(m.text)
