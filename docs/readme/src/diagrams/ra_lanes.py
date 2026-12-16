"""ra-lanes: the two 3dfx driver lanes, side by side and layer by layer.

The CLEAN-ROOM lane lives in this repository (voodoo-cleanroom/): our MesaFX
OpenGL ICD, our h5 Glide fork, the vcr-kmd kernel pair and ddglide, built with
mingw on Linux. The VINTAGE lane lives in voidsstr/retro-3dfx: 3dfx's own
H5/Napalm driver source (display driver + D3D HAL, miniport, Glide 2 and 3)
and the SGI/3dfx SGL OpenGL ICD, built under Wine. The figure mirrors the two
around a spine of layer names, so each layer of one lane sits beside its
counterpart in the other.

Every string it draws about a lane comes from data/ra-lanes.json, where each
row carries the file in this repository, the line and the verbatim quote that
state it. The quotes are checked on every build: one that has moved a few
lines is reported with where it went, one that is gone fails the build - the
figure never keeps a fact its source no longer states.

MARKDOWN adds 'ra-lanes-differences', the lane-by-lane table the README shows
beside the figure, built from the same rows.

    python3 docs/readme/src/build.py --only ra_lanes
    python3 docs/readme/src/render.py ra-lanes
"""

from __future__ import annotations

import os
import re
import sys

import build
from svgkit import Figure, md_table

DATA = 'ra-lanes'

# ---------------------------------------------------------------------------
# Geometry: two lane groups mirrored around a spine of layer names.
# ---------------------------------------------------------------------------
LANE_W = 400                      # each lane group
SPINE_W = 136                     # the gutter between them: layer names, the cross-lane edge
LEFT_X = 32
RIGHT_X = LEFT_X + LANE_W + SPINE_W          # 568
SPINE_CX = LEFT_X + LANE_W + SPINE_W // 2    # 500
PAD = 16
NODE_W = LANE_W - 2 * PAD                    # 368
TOP = 108                                    # the groups' top edge
ROW_GAP = 40                                 # room for the arrow between two rows
NODE_H2 = 72                                 # a node with a title and two detail lines
NODE_H1 = 56                                 # ... and with one


def _verify(row):
    """Check every source of a data row; raise when a quote is gone from its file.

    verify_quote() wants the quote within three lines of `line`. A quote that
    is still in the file but has moved is only reported (the docs it cites
    are edited every day); a quote that is no longer in the file at all means
    the figure states something its source no longer says, so the build stops.
    """
    for src in [row] + list(row.get('also', [])):
        if build.verify_quote(src):
            continue
        path = os.path.join(build.REPO, src['file'])
        if not os.path.exists(path):
            raise build.DataError('%s row %r: no file %s' % (DATA, row['id'], src['file']))
        with open(path, encoding='utf-8', errors='replace') as fh:
            lines = fh.read().split('\n')
        want = ' '.join(str(src['quote']).split())

        def holds(i):
            return want in ' '.join(' '.join(lines[i:i + 4]).split())
        found = None
        for i in range(len(lines)):
            if holds(i):
                while i + 1 < len(lines) and holds(i + 1):   # the line the quote starts on
                    i += 1
                found = i + 1
                break
        if found is None:
            raise build.DataError('%s row %r: the quote is no longer in %s - %r'
                                  % (DATA, row['id'], src['file'], src['quote']))
        print('warning: %s row %r: its quote moved from %s:%d to about line %d - update '
              'docs/readme/src/data/%s.json' % (DATA, row['id'], src['file'], src['line'],
                                                found, DATA), file=sys.stderr)


_CACHE = {}


def facts():
    """{id: row} for every row of data/ra-lanes.json, each one checked against its sources."""
    if 'facts' not in _CACHE:
        rows = build.rows_of(DATA)
        out = {}
        for r in rows:
            if r['id'] in out:
                raise build.DataError('%s: row id %r appears twice' % (DATA, r['id']))
            for src in r.get('also', []):
                build.require_provenance([src], '%s row %r also' % (DATA, r['id']))
            _verify(r)
            out[r['id']] = r
        _CACHE['facts'] = out
    return _CACHE['facts']


def _title_baseline(y, h, n_details):
    """Where svgkit.node() puts a node's title baseline (its own centring rule)."""
    last = 0 if n_details == 0 else 20 + 18 * (n_details - 1)
    bottom = last + 0.22 * (13.5 if n_details else 16)
    return y + h / 2 - (bottom - 0.72 * 16) / 2


def ra_lanes():
    F = facts()

    def t(key):
        return F[key]['text']

    f = Figure(
        'ra-lanes',
        title='Two driver lanes for the Voodoo 5',
        subtitle='Clean-room code in this repo, 3dfx\'s own H5 driver source in '
                 'voidsstr/retro-3dfx - layer by layer',
        source='Sources: voodoo-cleanroom/README.md (sections 1 and 18), FORKS.md, '
               'vcr-kmd/README.md, ddglide/README.md and the Driver Stack Map in CLAUDE.md; '
               'one citation per label in docs/readme/src/data/ra-lanes.json.',
        desc=('Two driver stacks for 3dfx Voodoo 5 cards, drawn as two columns that mirror '
              'each other around a centre column of layer names. Left, the clean-room lane '
              'in this repository. %s Its layers, top to bottom: %s (%s, %s) beside %s (%s, '
              '%s); %s (%s, %s); %s (%s: %s); %s (%s: %s); the %s (%s). Built with %s; '
              'tests: %s. Right, the vintage lane in voidsstr/retro-3dfx. %s Its layers, top '
              'to bottom: %s (%s, %s); %s (%s, %s); %s (%s: %s); %s (%s: %s); the %s (%s). '
              'Built with %s; tests: %s. A dashed arrow from the vintage miniport to vcrmp.sys '
              'says the vintage H5 source was %s only. %s'
              % (t('source-cleanroom'),
                 t('icd-cleanroom-title'), t('icd-cleanroom-origin'), t('icd-cleanroom-versions'),
                 t('ddglide-title'), t('ddglide-api'), t('ddglide-file'),
                 t('glide-cleanroom-title'), t('glide-cleanroom-origin'),
                 t('glide-cleanroom-file'),
                 t('display-cleanroom-title'), t('display-cleanroom-role'),
                 t('display-cleanroom-features'),
                 t('miniport-cleanroom-title'), t('miniport-cleanroom-role'),
                 t('miniport-cleanroom-features'),
                 t('board-cleanroom-title'), t('board-cleanroom-detail'),
                 t('build-cleanroom-title'), t('build-cleanroom-tests'),
                 t('source-vintage'),
                 t('icd-vintage-title'), t('icd-vintage-origin'), t('icd-vintage-versions'),
                 t('glide-vintage-title'), t('glide-vintage-origin'), t('glide-vintage-files'),
                 t('display-vintage-title'), t('display-vintage-role'),
                 t('display-vintage-features'),
                 t('miniport-vintage-title'), t('miniport-vintage-role'),
                 t('miniport-vintage-features'),
                 t('board-vintage-title'), t('board-vintage-detail'),
                 t('build-vintage-title'), t('build-vintage-tests'),
                 t('guidance'), t('yardstick'))))

    # ---- row tops (both lanes share them, so each layer sits level) ------
    y_source = TOP + 54                       # the origin sentence's first baseline
    y_api = TOP + 96
    y_glide = y_api + NODE_H2 + ROW_GAP
    y_disp = y_glide + NODE_H2 + ROW_GAP
    y_mini = y_disp + NODE_H2 + ROW_GAP
    y_board = y_mini + NODE_H2 + ROW_GAP
    y_rule = y_board + NODE_H1 + 22
    y_build = y_rule + 22
    group_h = y_build + NODE_H1 + PAD - TOP

    lx, rx = LEFT_X + PAD, RIGHT_X + PAD

    f.group(LEFT_X, TOP, LANE_W, group_h, t('lane-cleanroom'))
    f.group(RIGHT_X, TOP, LANE_W, group_h, t('lane-vintage'))

    # where each lane's code came from
    f.textblock(lx, y_source, t('source-cleanroom'), NODE_W, max_lines=2)
    f.textblock(rx, y_source, t('source-vintage'), NODE_W, max_lines=2)

    # ---- the clean-room lane --------------------------------------------
    icd_w, dd_w = 224, NODE_W - 224 - PAD
    icd = f.node(lx, y_api, icd_w, NODE_H2, t('icd-cleanroom-title'),
                 [t('icd-cleanroom-origin'), t('icd-cleanroom-versions')], role='icd')
    # ddglide wears Glide's colour, as in the stack figure: it is DirectX 6 drawn by Glide
    ddg = f.node(lx + icd_w + PAD, y_api, dd_w, NODE_H2, t('ddglide-title'),
                 [t('ddglide-api'), t('ddglide-file')], role='glide')
    glide = f.node(lx, y_glide, NODE_W, NODE_H2, t('glide-cleanroom-title'),
                   [t('glide-cleanroom-origin'), t('glide-cleanroom-file')], role='glide')
    vcrdd = f.node(lx, y_disp, NODE_W, NODE_H2, t('display-cleanroom-title'),
                   [t('display-cleanroom-role'), t('display-cleanroom-features')], role='kernel')
    vcrmp = f.node(lx, y_mini, NODE_W, NODE_H2, t('miniport-cleanroom-title'),
                   [t('miniport-cleanroom-role'), t('miniport-cleanroom-features')],
                   role='kernel')
    v56k = f.node(lx, y_board, NODE_W, NODE_H1, t('board-cleanroom-title'),
                  [t('board-cleanroom-detail')], role='hardware')
    f.divider(lx, y_rule, lx + NODE_W)
    f.node(lx, y_build, NODE_W, NODE_H1, t('build-cleanroom-title'),
           [t('build-cleanroom-tests')], role='neutral')

    # ---- the vintage lane -------------------------------------------------
    sgl = f.node(rx, y_api, NODE_W, NODE_H2, t('icd-vintage-title'),
                 [t('icd-vintage-origin'), t('icd-vintage-versions')], role='vintage')
    vglide = f.node(rx, y_glide, NODE_W, NODE_H2, t('glide-vintage-title'),
                    [t('glide-vintage-origin'), t('glide-vintage-files')], role='vintage')
    v5d = f.node(rx, y_disp, NODE_W, NODE_H2, t('display-vintage-title'),
                 [t('display-vintage-role'), t('display-vintage-features')], role='vintage')
    v5m = f.node(rx, y_mini, NODE_W, NODE_H2, t('miniport-vintage-title'),
                 [t('miniport-vintage-role'), t('miniport-vintage-features')], role='vintage')
    v55 = f.node(rx, y_board, NODE_W, NODE_H1, t('board-vintage-title'),
                 [t('board-vintage-detail')], role='hardware')
    f.divider(rx, y_rule, rx + NODE_W)
    f.node(rx, y_build, NODE_W, NODE_H1, t('build-vintage-title'),
           [t('build-vintage-tests')], role='neutral')

    # ---- the calls down each lane ------------------------------------------
    def down(a, b):
        """A vertical arrow from a's bottom into b's top, at a's centre."""
        f.edge([a.bottom, b.port('top', (a.cx - b.x) / b.w)])

    for a, b in ((icd, glide), (ddg, glide), (glide, vcrdd), (vcrdd, vcrmp), (vcrmp, v56k),
                 (sgl, vglide), (vglide, v5d), (v5d, v5m), (v5m, v55)):
        down(a, b)

    # vcr-kmd is ours; the vintage H5 source was only read for guidance
    f.edge([v5m.port('left', 0.75), vcrmp.port('right', 0.75)], label=t('guidance'),
           dashed=True, color='vintage')

    # ---- the spine: one layer name per row, level with the node titles ---
    spine = [('Source', y_source),
             ('API', _title_baseline(y_api, NODE_H2, 2)),
             ('Glide', _title_baseline(y_glide, NODE_H2, 2)),
             ('Display', _title_baseline(y_disp, NODE_H2, 2)),
             ('Miniport', _title_baseline(y_mini, NODE_H2, 2)),
             ('Board', _title_baseline(y_board, NODE_H1, 1)),
             ('Build, test', _title_baseline(y_build, NODE_H1, 1))]
    for name, base in spine:
        f.text(SPINE_CX, round(base, 2), name, size=12, weight=700, ink='group',
               anchor='middle', letter_spacing=1.2, upper=True, max_width=SPINE_W - 16)

    # ---- the yardstick both lanes are measured against ---------------------
    f.textblock(LEFT_X, f.next_y(28) + 10, t('yardstick'), f.inner_width, ink='secondary',
                max_lines=2)
    return f


def ra_lanes_differences():
    """The README's lane-by-lane table, from the same rows as the figure."""
    F = facts()

    def m(key):
        row = F[key]
        return row.get('md', row['text'])

    def code(name):
        return '`%s`' % name

    head = ['', 'Clean-room lane (this repo)',
            'Vintage lane ([voidsstr/retro-3dfx](https://github.com/voidsstr/retro-3dfx))']
    body = [
        ['Where the code came from', m('source-cleanroom'), m('source-vintage')],
        ['What it is for', m('purpose-cleanroom'), m('purpose-vintage')],
        ['OpenGL ICD', '%s: %s, %s, %s, %s' % (m('icd-cleanroom-title'),
                                               m('icd-cleanroom-origin'),
                                               m('icd-cleanroom-versions'),
                                               m('icd-cleanroom-size'),
                                               m('icd-cleanroom-brand')),
         '%s: %s, %s, %s, %s' % (m('icd-vintage-title'), m('icd-vintage-origin'),
                                 m('icd-vintage-versions'), m('icd-vintage-size'),
                                 m('icd-vintage-brand'))],
        ['Other API layer', '%s: %s on Glide, as a game-local %s' % (
            m('ddglide-title'), m('ddglide-api'), code(m('ddglide-file'))), '—'],
        ['Glide', '%s (%s), %s' % (m('glide-cleanroom-title'), code(m('glide-cleanroom-file')),
                                   m('glide-cleanroom-origin')),
         '%s (%s), %s' % (m('glide-vintage-title'),
                          ', '.join(code(x.strip()) for x in m('glide-vintage-files').split('·')),
                          m('glide-vintage-origin'))],
        ['Display driver', '%s, the %s: %s' % (code(m('display-cleanroom-title')),
                                               m('display-cleanroom-role'),
                                               m('display-cleanroom-features')),
         '%s, the %s: %s; %s' % (code(m('display-vintage-title')), m('display-vintage-role'),
                                 m('display-vintage-features'), m('display-vintage-built'))],
        ['Miniport', '%s, the %s: %s' % (code(m('miniport-cleanroom-title')),
                                         m('miniport-cleanroom-role'),
                                         m('miniport-cleanroom-features')),
         '%s, the %s: %s' % (code(m('miniport-vintage-title')), m('miniport-vintage-role'),
                             m('miniport-vintage-features'))],
        ['Crash evidence', m('recorder-cleanroom'), m('recorder-vintage')],
        ['Build', m('build-cleanroom-title'), m('build-vintage-title')],
        ['Tests', m('build-cleanroom-tests'), m('build-vintage-tests')],
        ['Board', m('board-cleanroom-detail'), m('board-vintage-detail')],
    ]
    for row in body:
        for cell in row:
            if re.search(r'\s{2,}', cell):
                raise build.DataError('%s: a table cell has a doubled space: %r' % (DATA, cell))
    return md_table(head, body)


FIGURES = [ra_lanes]
MARKDOWN = {'ra-lanes-differences': ra_lanes_differences}
