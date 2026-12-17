"""Independent DOOM 3 .mtr reader: finds every decl, its file/line span and raw text,
and classifies coverage roughly as idMaterial::ParseMaterial does."""
import re, os

TOK = re.compile(r'"[^"]*"|//[^\n]*|/\*.*?\*/|\{|\}|\(|\)|,|[^\s{}(),"]+', re.S)

def scan_file(path):
    """Yield (kind, name, start_line, end_line, raw_text) for each top-level decl."""
    with open(path, 'rb') as f:
        data = f.read().decode('latin-1')
    out = []
    toks = []
    for m in TOK.finditer(data):
        t = m.group(0)
        if t.startswith('//') or t.startswith('/*'):
            continue
        toks.append((t, m.start(), m.end()))
    i = 0; n = len(toks)
    def lineno(pos):
        return data.count('\n', 0, pos) + 1
    while i < n:
        t, s, e = toks[i]
        kind = 'material'
        name_tok = i
        if t.lower() in ('material', 'table', 'skin', 'guide'):
            kind = t.lower(); name_tok = i + 1
        name = toks[name_tok][0].strip('"')
        j = name_tok + 1
        if j >= n or toks[j][0] != '{':
            # tables look like: table name { { ... } } ; anything else is garbage - skip one token
            i += 1
            continue
        depth = 0; k = j
        while k < n:
            if toks[k][0] == '{': depth += 1
            elif toks[k][0] == '}':
                depth -= 1
                if depth == 0: break
            k += 1
        start_pos = toks[i][1]; end_pos = toks[k][2]
        body = [x[0] for x in toks[j:k+1]]
        out.append((kind, name, lineno(start_pos), lineno(end_pos), data[start_pos:end_pos], body))
        i = k + 1
    return out

BLEND = {
    'blend': ('gl_src_alpha', 'gl_one_minus_src_alpha'),
    'add': ('gl_one', 'gl_one'),
    'filter': ('gl_dst_color', 'gl_zero'),
    'modulate': ('gl_dst_color', 'gl_zero'),
    'none': ('gl_zero', 'gl_one'),
    'bumpmap': 'interaction', 'diffusemap': 'interaction', 'specularmap': 'interaction',
}

class Mat:
    def __init__(self, name):
        self.name = name; self.file = None; self.line = None; self.raw = None
        self.flags = set(); self.stages = []; self.coverage = None
        self.sky = False; self.cube_stages = []; self.drawn = False; self.decal = False

def analyse(name, body):
    m = Mat(name)
    # body = ['{', ..., '}'] ; walk top level
    i = 1; n = len(body) - 1
    def read_stage(i):
        st = {'blend': None, 'cube': None, 'texgen': [], 'program': False, 'alphatest': False, 'map': None, 'interaction': False}
        depth = 0
        assert body[i] == '{'
        i += 1
        while i < len(body):
            t = body[i]; tl = t.lower()
            if t == '{':
                depth += 1
            elif t == '}':
                if depth == 0:
                    return st, i + 1
                depth -= 1
            elif tl == 'blend':
                a = body[i+1].lower()
                if a in BLEND:
                    st['blend'] = BLEND[a]
                    if BLEND[a] == 'interaction': st['interaction'] = True
                    i += 1
                else:
                    b = body[i+3].lower() if body[i+2] == ',' else body[i+2].lower()
                    st['blend'] = (a, b); i += 3 if body[i+2] == ',' else 2
            elif tl in ('cubemap', 'cameracubemap'):
                st['cube'] = (tl, body[i+1]); i += 1
            elif tl == 'texgen':
                g = body[i+1].lower(); st['texgen'].append(g); i += 1
            elif tl in ('program', 'fragmentprogram', 'vertexprogram'):
                st['program'] = True
            elif tl == 'alphatest':
                st['alphatest'] = True
            elif tl == 'map':
                st['map'] = body[i+1]
            i += 1
        return st, i
    while i < n:
        t = body[i]; tl = t.lower()
        if t == '{':
            st, i = read_stage(i)
            m.stages.append(st)
            continue
        if tl in ('diffusemap', 'bumpmap', 'specularmap'):
            m.stages.append({'blend': 'interaction', 'cube': None, 'texgen': [], 'program': False,
                             'alphatest': False, 'map': body[i+1], 'interaction': True})
            i += 2; continue
        m.flags.add(tl)
        i += 1
    if 'decal_macro' in m.flags or 'polygonoffset' in m.flags:
        m.decal = True
    if 'sort' in m.flags:
        # find sort arg
        for k in range(1, len(body)-1):
            if body[k].lower() == 'sort' and body[k+1].lower() == 'decal':
                m.decal = True
    ns = len(m.stages); ni = sum(1 for s in m.stages if s['interaction'])
    m.drawn = ns > 0 or 'guisurf' in m.flags
    if 'translucent' in m.flags:
        m.coverage = 'translucent'
    elif 'forceopaque' in m.flags:
        m.coverage = 'opaque'
    elif ns == 0:
        m.coverage = 'translucent'   # non-visible
    elif ni:
        m.coverage = 'opaque'
    else:
        s0 = m.stages[0]
        b = s0['blend'] or ('gl_one', 'gl_zero')
        src, dst = b
        if dst != 'gl_zero' or src in ('gl_dst_color', 'gl_one_minus_dst_color', 'gl_dst_alpha', 'gl_one_minus_dst_alpha'):
            m.coverage = 'translucent'
        else:
            m.coverage = 'perforated' if s0['alphatest'] else 'opaque'
    for s in m.stages:
        if s['cube']:
            m.cube_stages.append(s)
            last = s['texgen'][-1] if s['texgen'] else None
            if last in ('skybox', 'wobblesky'):
                m.sky = True
    return m

def load_materials(roots):
    """roots: list of directories in pk4 load order (later overrides earlier by FILE path)."""
    files = {}
    for r in roots:
        md = os.path.join(r, 'materials')
        if not os.path.isdir(md):
            continue
        for fn in os.listdir(md):
            if fn.lower().endswith('.mtr'):
                files[fn.lower()] = os.path.join(md, fn)
    mats = {}; dups = []
    for key in sorted(files):
        for kind, name, l0, l1, raw, body in scan_file(files[key]):
            if kind != 'material':
                continue
            nm = name.lower().replace('\\', '/')
            if nm in mats:
                dups.append((nm, mats[nm].file, files[key]))
                continue
            mm = analyse(nm, body)
            mm.file = files[key]; mm.line = l0; mm.raw = raw
            mats[nm] = mm
    return mats, dups, files
