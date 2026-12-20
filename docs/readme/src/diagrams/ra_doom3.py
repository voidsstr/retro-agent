"""ra-doom3: how a 2000-era chip runs the stock DOOM 3 (ICD 0.1.100, clean-room lane).

DOOM 3 1.3 will not start without cube maps and DOT3, and it draws its shadow
volumes with two-sided stencil when the driver offers it. The VSA-100 has none
of the three. Our MesaFX ICD 0.1.93 offers all three to doom3*.exe only and
emulates each with what the chip does have:

  cube maps         faces kept in system memory for the DOT3 light lookup and,
                    since 0.1.99 by default, also as hidden 2D textures: a sky
                    or reflection is drawn on the card face by face
  DOT3              ONE hardware pass: per draw, the normal map's palette is
                    replaced by each palette normal's N.L with the light, so the
                    TMU's palette lookup IS the dot product; the light's cosine
                    per vertex rides in the iterated alpha
  two-sided stencil one transform walked twice, the card culling the other
                    facing each time; a constant polygon offset is the chip's
                    depth bias

Two figures:

  ra-doom3      the gate, the three emulations side by side, and the DOT3 pass
  ra-doom3-fps  the frame rates on .124 (stack: ALL OURS) from 0.1.93 r8/r10 to
                0.1.100, and the work the ICD counted in one demo1 run (0.1.99);
                its table twin is ra-doom3-fps-table-1

Every fact and every number drawn is a row of data/ra-doom3.json (file, line,
verbatim quote, plus 'also' sources); the module refuses to build when any of
those quotes is no longer at its line, and says where it went.

    python3 docs/readme/src/build.py --only ra_doom3
    python3 docs/readme/src/render.py ra-doom3 ra-doom3-fps
"""

from __future__ import annotations

import os

import build
from svgkit import Figure, TYPE, md_table

DATA = 'ra-doom3'

_CACHE = {}


def _moved_to(src):
    """The line a quote now starts on in its file, or None when it is gone."""
    path = os.path.join(build.REPO, src['file'])
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8', errors='replace') as fh:
        lines = fh.read().split('\n')
    want = ' '.join(str(src['quote']).split())
    for i in range(len(lines)):
        if want in ' '.join(' '.join(lines[i:i + 4]).split()):
            j = i
            while j + 1 < len(lines) and want in ' '.join(' '.join(lines[j + 1:j + 5]).split()):
                j += 1
            return j + 1
    return None


def facts():
    """{id: row} of data/ra-doom3.json; every quote (and every 'also' quote) checked."""
    if 'facts' in _CACHE:
        return _CACHE['facts']
    out = {}
    for row in build.rows_of(DATA):
        if row['id'] in out:
            raise build.DataError('%s: row id %r appears twice' % (DATA, row['id']))
        for src in [row] + list(row.get('also', [])):
            build.require_provenance([src], '%s row %r' % (DATA, row['id']))
            if build.verify_quote(src):
                continue
            where = _moved_to(src)
            raise build.DataError(
                '%s row %r: the quote is no longer at %s:%d - %s; re-read the source and update '
                'docs/readme/src/data/%s.json' % (
                    DATA, row['id'], src['file'], src['line'],
                    'it is now at about line %d' % where if where else 'it is gone from the file',
                    DATA))
        out[row['id']] = row
    _CACHE['facts'] = out
    return out


def _need(F, *ids):
    missing = [i for i in ids if i not in F]
    if missing:
        raise build.DataError('%s: no data row for %s' % (DATA, ', '.join(missing)))


def _count(F, key):
    """A count from the ICD's log, printed the way the figure shows it: 903,336."""
    _need(F, key)
    return '{:,}'.format(F[key]['value'])


# ---------------------------------------------------------------------------
# ra-doom3: the gate, the three emulations, the DOT3 pass
# ---------------------------------------------------------------------------

LANES = ((32, 296), (352, 296), (672, 296))
GAP_ROW = 16


def _lane_header(f, x, y, label, ext):
    size, weight = TYPE['group_label']
    f.text(x, y, label, size=size, weight=weight, ink='group', upper=True, letter_spacing=1.2)
    f.text(x, y + 19, ext, size=12.5, family='mono', ink='muted')


def ra_doom3():
    F = facts()
    f = Figure(
        'ra-doom3',
        title='DOOM 3 on a 2000-era chip',
        subtitle='What the stock DOOM 3 1.3 asks for, what the VSA-100 lacks, what our '
                 'ICD 0.1.100 does instead',
        source='Sources, in voodoo-cleanroom/: CHANGELOG.md (0.1.93, r10, 0.1.94, 0.1.99), '
               'vcr-kmd/evidence/ (perf_1215/doom3_093, perf_1218/icd099, perf_1219/icd0100), '
               'docs/research/doom3-v5/ - state of 2026-12-20; every fact with its line in '
               'docs/readme/src/data/ra-doom3.json.',
        desc='How our OpenGL ICD 0.1.100 (the clean-room lane) runs the unmodified DOOM 3 1.3 '
             'executable on the Voodoo 5 6000, whose VSA-100 chips have no cube maps, no DOT3 '
             'and only one-sided stencil.')

    leg = f.legend([('neutral', 'Stock DOOM 3 1.3'),
                    ('hardware', 'The VSA-100 chip'),
                    ('icd', 'Our ICD 0.1.100: what it does instead')],
                   y=108, kind='node')

    # ---- the gate: the start check, the ICD's answer, the game's own log ------------
    _need(F, 'start_check', 'emulate', 'log_cube', 'log_dot3', 'log_stencil', 'log_arb',
          'log_version')
    gy = leg.y2 + 20
    gh = 108
    game = f.node(32, gy, 256, gh, 'Stock DOOM3.exe 1.3',
                  ['checks for cube maps and', 'DOT3 at start and refuses', 'to run without them',
                   '(R_CheckPortableExtensions)'], role='neutral')
    gate = f.node(336, gy, 264, gh, 'For doom3*.exe only',
                  ['RETROGL_EMULATE=doom3:', 'the three extensions go to',
                   'DOOM 3 alone; every other', 'game sees what 0.1.92 offered'], role='icd')
    log = f.node(648, gy, 320, gh, "DOOM 3's own log, 0.1.100",
                 ['using GL_ARB_texture_cube_map', 'using GL_ARB_texture_env_dot3',
                  'using GL_EXT_stencil_two_side', 'ARB path ENABLED (ACTIVE)'],
                 role='neutral', detail_mono=True)
    f.edge([game.right, gate.left])
    f.edge([gate.right, log.left])

    # ---- three lanes: what the chip lacks, what the ICD does --------------------------
    _need(F, 'chip_lacks', 'no_dot_product', 'stencil_one_sided', 'two_sided_once',
          'cube_sysmem', 'cube_face', 'cube_face_picture', 'dot3_pass', 'dot3_unpaletted', 'stencil2s',
          'shadow_offset', 'zbias')
    hy = gy + gh + 44
    for (x, _), label, ext in zip(LANES, ('Cube maps', 'DOT3 bump mapping', 'Shadow volumes'),
                                  ('GL_ARB_texture_cube_map', 'GL_ARB_texture_env_dot3',
                                   'GL_EXT_stencil_two_side, if offered')):
        _lane_header(f, x, hy, label, ext)
    ya = hy + 36
    yb = ya + 72 + GAP_ROW
    yc = yb + 88 + GAP_ROW
    (x1, w1), (x2, w2), (x3, w3) = LANES

    f.node(x1, ya, w1, 72, 'No cube sampler',
           ['the VSA-100 cannot sample', 'a cube map at all'], role='hardware')
    f.node(x2, ya, w2, 72, 'No dot product',
           ['its combiners work per channel:', 'nothing sums R + G + B'], role='hardware')
    f.node(x3, ya, w3, 72, 'One-sided stencil',
           ['no per-face state: without the', 'extension, two draws a volume'],
           role='hardware')

    f.node(x1, yb, w1, 88, 'Each face kept twice',
           ['in system memory, the copy the', 'DOT3 light lookup reads; and a',
            'hidden 2D texture for the card'], role='icd')
    f.node(x2, yb, w2, 88, 'One hardware pass',
           ['a per-draw palette holds each', "normal's N·L: the TMU's palette",
            'lookup IS the dot product'], role='icd')
    f.node(x3, yb, w3, 88, 'One transform, two walks',
           ['back faces with the back stencil,', 'then front faces with the front:',
            'the card culls the other facing'], role='icd')

    f.node(x1, yc, w1, 72, 'Skies, reflections: by face',
           ['each triangle drawn with its face,', 'split where it crosses an edge'],
           role='icd')
    f.node(x2, yc, w2, 72, 'Unpaletted normal maps',
           ["the game's default: no bumps, lit", 'by the per-vertex term alone'],
           role='icd')
    f.node(x3, yc, w3, 72, 'Polygon offset in hardware',
           ["every volume's glPolygonOffset", "(0, +1) is the chip's depth bias"],
           role='icd')

    # ---- the DOT3 pass: the light per vertex, the bumps by palette --------------------
    _need(F, 'dot3_paletted', 'dot3_light_texel', 'dot3_cpu', 'dot3_vertex', 'r10_fixes')
    by = yc + 72 + 36
    row1 = by + 40
    row2 = row1 + 72 + 56
    bh = (row2 + 88 + 16 + 24 + 8) - by
    f.group(32, by, 936, bh, 'The DOT3 pass: the light per vertex, the bumps by palette')
    f.text(952, by + 24, 'top: on the card, per pixel  ·  bottom: in our ICD, on the CPU',
           size=12, ink='muted', anchor='end')
    ca, cb, cc = (48, 256), (368, 264), (696, 256)
    nmap = f.node(ca[0], row1, ca[1], 72, 'Normal map texel',
                  ['an 8-bit index into one shared', '256-entry palette'], role='neutral')
    tmu = f.node(cb[0], row1, cb[1], 72, 'TMU: palette lookup',
                 ["the texel's index fetches its", "entry's alpha: the dot product"],
                 role='hardware')
    comb = f.node(cc[0], row1, cc[1], 72, 'Colour combine',
                  ['palette alpha × vertex alpha,', "doubled back: the pixel's N·L"],
                  role='hardware')
    light = f.node(ca[0], row2, ca[1], 88, 'Light texel',
                   ['the cube face kept in system', "memory, at the draw's light", 'direction'],
                   role='icd')
    pal = f.node(cb[0], row2, cb[1], 88, 'Palette for this draw',
                 ["256 alphas, each normal's N·L", "as a ratio to the flat normal's,",
                  'halved; ARGB 6666, ~1 KB'], role='icd')
    vert = f.node(cc[0], row2, cc[1], 88, 'Light per vertex',
                  ["the light's cosine on the flat", 'normal, carried in the', 'iterated alpha'],
                  role='icd')
    f.edge([nmap.right, tmu.left])
    f.edge([tmu.right, comb.left])
    f.edge([light.right, pal.left])
    f.edge([pal.top, tmu.bottom], label='palette download')
    f.edge([vert.top, comb.bottom], label='iterated alpha')
    f.textblock(48, row2 + 88 + 30,
                '0.1.93 r10 fixed the two defects an audit found here: the normal map read at its '
                'own coordinates, cube faces stored whole.',
                width=904, size=12.5, ink='muted', max_lines=1)

    f.note('The gate: the stock DOOM3.exe 1.3 refuses to start without GL_ARB_texture_cube_map '
           'and GL_ARB_texture_env_dot3 (R_CheckPortableExtensions). Our ICD offers both, and '
           'GL_EXT_stencil_two_side, to an image named doom3*.exe only (RETROGL_EMULATE=doom3); '
           "every other game keeps 0.1.92's extension string. DOOM 3's own log on 0.1.100 reads "
           'using GL_ARB_texture_cube_map, using GL_ARB_texture_env_dot3, using '
           'GL_EXT_stencil_two_side and ARB path ENABLED (ACTIVE).')
    f.note('Cube maps: the VSA-100 has no cube sampler. The DOT3 light lookup reads a copy of '
           'each cube face kept in system memory (level 0, RGBA8, at most 256 x 256). Since '
           '0.1.99, by default, every other cube draw (skies, reflections) is drawn on the card '
           'face by face: each face level is also stored as a hidden 2D texture, a triangle '
           'whose directions all fall on one face is drawn with that face, and one that crosses '
           'faces is split along the face boundaries, each piece drawn with its own face. It '
           'costs nothing measurable at 640x480 (12.1 fps with it and without it), and its glass '
           'matches the full-OpenGL reference since 0.1.97 and 0.1.98. 0.1.93 to 0.1.98 dropped '
           'those draws.')
    f.note('DOT3: the combiners work per channel and nothing sums R+G+B, so the chip has no dot '
           "product. The ICD draws DOOM 3's bump pass in one hardware pass: for each draw it "
           "replaces the normal map's 256-entry palette with each palette normal's N.L with the "
           "light (in vertex mode a ratio to the flat normal's, halved; ARGB 6666, about 1 KB), "
           "so the texture unit's palette lookup is the dot product; the light's cosine on the "
           'flat normal is computed per vertex and carried in the iterated alpha, and the colour '
           "combine multiplies the two and doubles the result. DOOM 3's default normal maps are "
           'not paletted: those draws are drawn untextured, lit by the per-vertex term alone.')
    f.note('Shadow volumes: the chip’s stencil is one-sided with no per-face state. A '
           'two-sided draw is transformed once and walked twice, back faces with the back '
           'stencil state then front faces with the front, the card culling the other facing '
           "each time; DOOM 3's constant polygon offset on every shadow volume becomes the "
           "chip's depth bias (grDepthBiasLevel). Release 0.1.93 r10 fixed two defects in the DOT3 "
           'pass: the normal map is sampled at its own coordinates and cube faces are stored '
           'whole.')
    return f


# ---------------------------------------------------------------------------
# ra-doom3-fps: the frame rates (ALL OURS, .124) and the ICD's own counts
# ---------------------------------------------------------------------------

ARM_LABEL = {
    'skip': 'Bump pass skipped',
    'default': 'Default normal maps',
    'bump': 'Bump mapping ON',
}
ARM_DETAIL = {
    'skip': 'bump pass skipped (RETROGL_DOT3=skip)',
    'default': "DOOM 3's default normal maps: every bump draw lit by the per-vertex term alone",
    'bump': 'bump mapping ON (image_useNormalCompression 1): the light per vertex, the bumps '
            'by palette',
}
FPS_ROWS = ('fps_skip_640', 'fps_default_640', 'fps_bump_640', 'fps_bump_640_0100',
            'fps_bump_1024', 'fps_bump_1024_0100')
COUNTS = (
    ('count_dot3', 'DOT3 draws, each one hardware pass'),
    ('count_palette', 'palette downloads, ~1 KB each'),
    ('count_stencil', 'two-sided draws, one transform each'),
    ('count_zbias', 'polygon offsets sent as depth bias'),
    ('count_cube_face', 'sky and reflection draws, by face'),
)


def _fps_rows(F):
    _need(F, *FPS_ROWS)
    rows = [F[k] for k in FPS_ROWS]
    for r in rows:
        if r.get('kind') != 'fps' or r.get('stack') != 'all-ours' or r.get('box') != '.124':
            raise build.DataError('%s row %r: a timed row must be kind fps, stack all-ours, '
                                  'box .124' % (DATA, r['id']))
        if r.get('arm') not in ARM_LABEL or not r.get('build') or not r.get('round'):
            raise build.DataError('%s row %r: a timed row names its arm, build and round'
                                  % (DATA, r['id']))
    return rows


def _rev(r):
    """The ICD build of a timed row as the chart names it: 'r10', '0.1.100'."""
    return r['build'].split()[-1]


def _round(r):
    """A timed row's round as the table names it: 'round 6', 'release round'."""
    return 'round %d' % r['round'] if isinstance(r['round'], int) else r['round']


def ra_doom3_fps():
    F = facts()
    _need(F, 'stack_all_ours', 'stack_0100', 'cpu', 'round5', 'round6', 'round_0100',
          'log_version', 'count_run', 'count_same')
    rows = _fps_rows(F)
    f = Figure(
        'ra-doom3-fps',
        title="DOOM 3 on .124: frame rates and the ICD's work",
        subtitle='The stock exe, all ours: our ICD from 0.1.93 to 0.1.100, our h5 Glide, our '
                 'vcr-kmd kernel driver',
        source='Sources, in voodoo-cleanroom/vcr-kmd/evidence/: perf_1215/doom3_093/ (the r5 and '
               'r10 engine logs), perf_1219/icd0100/ (the 0.1.100 engine logs), '
               'perf_1218/icd099/retrogl_doom3_099.log (the counts); every number with its line in '
               'docs/readme/src/data/ra-doom3.json.',
        desc='Frame rates of the unmodified DOOM 3 1.3 executable on the Voodoo 5 6000 in box '
             '.124, on the clean-room lane\'s all-ours stack, from ICD 0.1.93 to the deployed '
             '0.1.100, and the work our ICD counted in one demo1 run.')

    x = 32
    for text, role in (('.124 \u00b7 Voodoo 5 6000 \u00b7 4 chips, no AA', 'hardware'),
                       ('Athlon XP 2400+', 'neutral'),
                       ('stock DOOM3.exe 1.3 \u00b7 timedemo demo1 \u00b7 Low spec \u00b7 32-bit',
                        'neutral')):
        x = f.badge(x, 108, text, role=role).x2 + 12

    # the kit upper-cases group headers: × survives, a letter x would read as X
    cats = [(r['resolution'].replace('x', '\u00d7'), '%s (%s)' % (ARM_LABEL[r['arm']], _rev(r)))
            for r in rows]
    f.hbar(cats, {'all-ours': [r['value'] for r in rows]}, unit='fps',
           axis_title='frames per second, timedemo demo1 usecache, vsync off',
           legend='always', category_title='Arm', group_title='Resolution')
    f.textblock(32, f.next_y(20) + 10,
                'Bump mapping ON: image_useNormalCompression 1 - the light per vertex, the bumps '
                'by palette. Default normal maps: no cvar, so every bump draw is lit by the '
                'per-vertex term alone. 0.1.100 bars: its release round (2026-12-20), which also '
                'draws the skies and reflections r10 dropped. r10 bars: round 6 (2026-12-16). '
                'r8 bar: round 5. One clean boot each, with the Glide of its day.',
                width=936, size=12.5, ink='muted')

    cy = f.next_y(36)
    size, weight = TYPE['group_label']
    f.text(32, cy + 9, "The ICD's own count for one demo1 run (0.1.99, bump mapping on, "
           "640\u00d7480; 0.1.100 draws the same)",
           size=size, weight=weight, ink='group', upper=True, letter_spacing=1.2)
    cols = f.columns(len(COUNTS), gap=16)
    for (cx, cw), (key, label) in zip(cols, COUNTS):
        f.stat(cx, cy + 28, _count(F, key), label, w=cw, h=104, role='icd')

    f.note('Frame rates (stack: all ours - our ICD as the system ICD, our h5 Glide, our vcr-kmd '
           'kernel driver; box .124, Voodoo 5 6000, 4 chips, no AA, Athlon XP 2400+, stock '
           'DOOM3.exe 1.3, timedemo demo1 usecache, Low spec, 32-bit, vsync off): the 0.1.100 '
           'values are its release round of 2026-12-20 (our h5 Glide 094 C), which draws the '
           'skies and reflections face by face; the r10 values are round 6 (our h5 Glide '
           '0fa2da0a), which dropped them; the skipped-bump value is r8, round 5. Each round is '
           'one clean boot.')
    f.note("In one demo1 run on 0.1.99 (0.1.100 with its defaults draws the same) with bump "
           "mapping on at 640x480 the ICD counted "
           + ', '.join('%s %s' % (_count(F, k), lab) for k, lab in COUNTS) + '.')
    return f


def ra_doom3_fps_table():
    """The chart's table twin, with the build, stack, box and source line of every bar - and
    the ICD's counts from the stat tiles, which a README image cannot carry as text."""
    F = facts()
    body = []
    for r in _fps_rows(F):
        where = '%s/%s' % (r['file'].split('/')[-3], r['file'].split('/')[-2])
        body.append((r['resolution'], ARM_DETAIL[r['arm']],
                     'ICD %s, %s' % (r['build'], _round(r)), '%s' % r['value'],
                     'all ours, %s' % r['box'],
                     '[%s, line %d](%s#L%d)' % (where, r['line'], r['file'], r['line'])))
    fps = md_table(['Resolution', 'Arm', 'Build', 'fps', 'Stack, box', 'Engine log'], body,
                   ['l', 'l', 'l', 'r', 'l', 'l'])
    counts = []
    for key, label in COUNTS:
        r = F[key]
        counts.append((label, _count(F, key),
                       '[%s, line %d](%s#L%d)' % (r['file'].split('/')[-1], r['line'], r['file'],
                                                  r['line'])))
    return (fps + '\n\nThe ICD\'s own count for one demo1 run (0.1.99, bump mapping on, '
            '640x480, all ours, .124; 0.1.100 with its defaults draws the same):\n\n' +
            md_table(['Counted', 'Count', 'ICD log'], counts, ['l', 'r', 'l']))


FIGURES = [ra_doom3, ra_doom3_fps]
MARKDOWN = {'ra-doom3-fps-table-1': ra_doom3_fps_table}
