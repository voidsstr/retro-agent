"""ra-provenance: where the clean-room driver code came from.

Five rows, each read left to right through three columns: what a layer started
from, the git tree we forked (only the two forks have one), and our fork or our
own code.

  OpenGL ICD   Mesa's Glide driver -> sezero/MesaFX-6.2 -> voidsstr/retro3dfx-gl
  ddglide      the DirectX 6 interfaces -> (clean-room, no fork) -> ddglide
  Glide        3dfx's Glide GPL release -> sezero/glide -> voidsstr/retro3dfx-glide
  vcr-kmd      open register sources -> (no fork) -> vcr-kmd, checked against
               the vendor driver's captures (dashed amber: read, never copied)
  earlier      open drivers read as templates -> vcr-disp and fxD3D, our first
               display-driver attempts; vcr-disp was superseded by vcr-kmd

Solid arrows are what a piece was built from; dashed arrows are references
read or checked against, never copied (and the skeleton vcr-kmd replaced).

Every string the figure draws about a component is a row of
data/ra-provenance.json carrying the tracked file, line and verbatim quote that
state it. The build refuses a quote that is no longer at its line
(build.verify_quote) and a cited file that is not tracked in git - the forks'
own clones under voodoo-cleanroom/build/ are gitignored, so they can never be a
source here.

MARKDOWN adds 'ra-provenance-table': the same rows as a README table, with
links to the upstream trees, our forks and each component's README.

    python3 docs/readme/src/build.py --only ra_provenance
    python3 docs/readme/src/render.py ra-provenance
"""

from __future__ import annotations

import os
import subprocess
import sys

import build
from svgkit import TYPE, Figure, md_table

DATA = 'ra-provenance'

# ---------------------------------------------------------------------------
# Geometry: three columns (x, width), one row per component.
# ---------------------------------------------------------------------------
C1 = (32, 296)          # what it started from
C2 = (368, 232)         # the tree we forked
C3 = (640, 328)         # our fork or our own code
ROW_GAP = 24            # between two component rows
STACK_GAP = 16          # between two nodes stacked in one column of a row
H3 = 88                 # a node with a title and up to three detail lines
H4 = 108                # ... and with four
H2 = 72                 # ... and with two
SUPERSEDED_LABEL_DY = 22  # the "superseded" pill: this far above the attempt's top
TMPL_REACH = 16         # the templates node reaches this far past each arrow it sends


def _snap(v):
    return int(round(v / 4.0)) * 4


# ---------------------------------------------------------------------------
# Data: every label with its source, checked on every build.
# ---------------------------------------------------------------------------
_CACHE = {}


def _tracked():
    """The set of files git tracks in this repository, or None when git cannot say."""
    try:
        out = subprocess.run(['git', '-C', build.REPO, 'ls-files', '-z'], check=True,
                             capture_output=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return {p for p in out.decode('utf-8', 'replace').split('\0') if p}


def _where_now(src):
    """The line a quote starts on in its file now, or None when it is gone."""
    path = os.path.join(build.REPO, src['file'])
    with open(path, encoding='utf-8', errors='replace') as fh:
        lines = fh.read().split('\n')
    want = ' '.join(str(src['quote']).split())

    def holds(i):
        return want in ' '.join(' '.join(lines[i:i + 4]).split())
    for i in range(len(lines)):
        if holds(i):
            while i + 1 < len(lines) and holds(i + 1):
                i += 1
            return i + 1
    return None


def facts():
    """{id: row} for every row of data/ra-provenance.json, each source checked."""
    if 'facts' in _CACHE:
        return _CACHE['facts']
    rows = build.rows_of(DATA)
    tracked = _tracked()
    if tracked is None:
        print('warning: %s: git could not list the tracked files, so the check that every '
              'cited file is in git was skipped' % DATA, file=sys.stderr)
    out = {}
    for r in rows:
        if r['id'] in out:
            raise build.DataError('%s: row id %r appears twice' % (DATA, r['id']))
        sources = [r] + list(r.get('also', []))
        build.require_provenance(sources[1:], '%s row %r also' % (DATA, r['id']))
        for src in sources:
            f = src['file']
            if tracked is not None and f not in tracked:
                raise build.DataError('%s row %r cites %s, which git does not track - cite a '
                                      'tracked file' % (DATA, r['id'], f))
            if not os.path.exists(os.path.join(build.REPO, f)):
                raise build.DataError('%s row %r: no file %s' % (DATA, r['id'], f))
            if build.verify_quote(src, roots=[build.REPO]):
                continue
            now = _where_now(src)
            if now is None:
                raise build.DataError('%s row %r: the quote is no longer in %s - re-read the '
                                      'source and update the figure and data/%s.json: %r'
                                      % (DATA, r['id'], f, DATA, src['quote']))
            raise build.DataError('%s row %r: its quote moved from %s:%d to line %d - update '
                                  'data/%s.json' % (DATA, r['id'], f, src['line'], now, DATA))
        out[r['id']] = r
    _CACHE['facts'] = out
    return out


# ---------------------------------------------------------------------------
# The figure
# ---------------------------------------------------------------------------
def _at(box, side, y):
    """The anchor on the left/right side of `box` at absolute height y."""
    return box.port(side, (y - box.y) / box.h)


def ra_provenance():
    F = facts()

    def t(key):
        if key not in F:
            raise build.DataError('%s: no data row %r' % (DATA, key))
        return F[key]['text']

    def lines(*keys):
        return [t(k) for k in keys]

    f = Figure(
        'ra-provenance',
        title='Where the clean-room code came from',
        subtitle='What each layer started from, the tree we forked, and what is our own code',
        source='Sources: voodoo-cleanroom/README.md, FORKS.md, vcr-kmd/README.md and its headers, '
               'ddglide/README.md, vcr-disp/README.md, scripts/3dfx/glide-sdk/README.md and '
               'CLAUDE.md; one citation per label in docs/readme/src/data/ra-provenance.json.',
        desc=_desc(t))

    # ---- legend and column headers ---------------------------------------------
    leg = f.legend([('icd', 'OpenGL ICD'), ('glide', 'Glide'), ('kernel', 'Kernel driver'),
                    ('vendor', 'Vendor driver, read only'),
                    ('neutral', 'Public sources and APIs')], y=108, kind='node')
    hy = leg.y2 + 32
    size, weight = TYPE['group_label']
    for (x, w), label in ((C1, 'What it started from'), (C2, 'The tree we forked'),
                          (C3, 'Our fork or our own code')):
        f.text(x, hy, label, size=size, weight=weight, ink='group', upper=True,
               letter_spacing=1.2, max_width=w)

    def node(col, y, h, keys, role, pad=0):
        # pad: empty detail lines, so a node beside a taller-text one keeps the row's
        # title baseline (the kit centres each text block in its box)
        x, w = col
        return f.node(x, y, w, h, t(keys[0]), lines(*keys[1:]) + [''] * pad, role=role)

    # ---- row 1: the OpenGL ICD ---------------------------------------------------
    y1 = hy + 16
    mesa = node(C1, y1, H3, ('mesa-title', 'mesa-dir', 'mesa-authors', 'mesa-licence'), 'icd')
    mesafx = node(C2, y1, H3, ('mesafx-title', 'mesafx-version', 'mesafx-forkpoint',
                               'mesafx-date'), 'icd')
    gl = node(C3, y1, H3, ('gl-title', 'gl-version', 'gl-files', 'gl-doom3'), 'icd')
    f.edge([mesa.right, mesafx.left])
    f.edge([mesafx.right, gl.left])

    # ---- row 2: ddglide - DirectX 6 drawn by Glide, so it wears Glide's colour ----
    y2 = y1 + H3 + ROW_GAP
    dx6 = node(C1, y2, H3, ('dx6-title', 'dx6-ifaces', 'dx6-darkengine'), 'neutral', pad=1)
    ddg = node(C3, y2, H3, ('ddglide-title', 'ddglide-what', 'ddglide-games', 'ddglide-chips'),
               'glide')
    f.edge([dx6.right, ddg.left], label=t('ddglide-cleanroom'))

    # ---- row 3: Glide -------------------------------------------------------------
    y3 = y2 + H3 + ROW_GAP
    ggpl = node(C1, y3, H4, ('glidegpl-title', 'glidegpl-own', 'glidegpl-dates',
                             'glidegpl-licence'), 'glide', pad=1)
    sezg = node(C2, y3, H4, ('sezglide-title', 'sezglide-what-1', 'sezglide-what-2',
                             'sezglide-forkpoint'), 'glide', pad=1)
    glide = node(C3, y3, H4, ('glide-title', 'glide-h1h7', 'glide-g3', 'glide-dll',
                              'glide-sli'), 'glide')
    f.edge([ggpl.right, sezg.left])
    f.edge([sezg.right, glide.left])

    # ---- row 4: the kernel driver - written from open sources, checked against the
    # vendor's; the pair is as tall as the two source nodes, so both arrows run level.
    y4 = y3 + H4 + ROW_GAP
    regs = node(C1, y4, H4, ('regs-title', 'regs-glide', 'regs-tdfxfb', 'regs-xf86',
                             'regs-napalm'), 'neutral')
    vendor = node(C1, regs.y2 + STACK_GAP, H2, ('vendor-title', 'vendor-am', 'vendor-h5'),
                  'vendor')
    x3, w3 = C3
    kmd = f.node(x3, y4, w3, vendor.y2 - y4, t('kmd-title'),
                 lines('kmd-pair', 'kmd-hals', 'kmd-build', 'kmd-modes', 'kmd-sli', 'kmd-since'),
                 role='kernel')
    f.edge([regs.right, _at(kmd, 'left', regs.cy)], label=t('regs-pill'))
    f.edge([vendor.right, _at(kmd, 'left', vendor.cy)], label=t('vendor-pill'), dashed=True,
           color='vendor')

    # ---- row 5: the earlier display-driver attempts, below a rule --------------
    rule_y = kmd.y2 + ROW_GAP
    f.divider(f.left, rule_y, f.right)
    sec_y = rule_y + 28
    f.text(f.left, sec_y, t('earlier-header'), size=size, weight=weight, ink='group',
           upper=True, letter_spacing=1.2, max_width=C1[1] + C2[1] + 40)
    y5 = sec_y + 16
    vcrdisp = node(C3, y5, H2, ('vcrdisp-title', 'vcrdisp-what', 'vcrdisp-state'), 'kernel')
    fxd3d = node(C3, vcrdisp.y2 + STACK_GAP, H2, ('fxd3d-title', 'fxd3d-what', 'fxd3d-state'),
                 'kernel')
    # the templates node is centred on the pair, tall enough that both arrows leave its
    # straight side (not a rounded corner)
    x1, w1 = C1
    mid = (vcrdisp.cy + fxd3d.cy) / 2
    half = (fxd3d.cy - vcrdisp.cy) / 2 + TMPL_REACH
    tmpl = f.node(x1, _snap(mid - half), w1, _snap(2 * half), t('tmpl-title'),
                  lines('tmpl-a', 'tmpl-b', 'tmpl-c'), role='neutral')
    for target in (vcrdisp, fxd3d):
        f.edge([_at(tmpl, 'right', target.cy), target.left], dashed=True)
    # vcr-disp was superseded by vcr-kmd: up across the rule, its label between the rule
    # and the attempt, clear of the section header on the left
    f.edge([vcrdisp.top, (vcrdisp.cx, kmd.y2)], label=t('superseded'), dashed=True,
           label_at=(vcrdisp.cx, vcrdisp.y - SUPERSEDED_LABEL_DY))

    # ---- what the directory holds that is not drawn ---------------------------------
    f.textblock(f.left, f.next_y(28) + 10, t('h5-stopgap'), f.inner_width, ink='secondary',
                max_lines=1)
    return f


def _desc(t):
    """The screen-reader description: every label, in reading order."""
    return (
        'Where the clean-room driver code came from, in five rows that read left to right: '
        'what each layer started from, the git tree we forked (only the two forks have one), '
        'and our fork or our own code. Solid arrows are what a piece was built from; dashed '
        'arrows are references read or checked against, never copied. '
        'OpenGL ICD: %s (%s; %s; %s), then %s (%s, %s %s), then our fork %s (%s; %s; %s). '
        'ddglide: %s (%s; %s), %s, to %s (%s; %s; %s). '
        'Glide: %s (%s; %s; %s), then %s (%s %s; %s), then our fork %s (%s; %s; %s; %s). '
        'Kernel driver: %s (%s; %s; %s; %s), %s, to %s (%s; %s; %s; %s; %s; %s); and %s '
        '(%s; %s), dashed: %s. '
        '%s: %s (%s; %s; %s), dashed, to %s (%s; %s) and to %s (%s; %s); a dashed arrow from '
        'vcr-disp to vcr-kmd says %s. %s %s'
        % (t('mesa-title'), t('mesa-dir'), t('mesa-authors'), t('mesa-licence'),
           t('mesafx-title'), t('mesafx-version'), t('mesafx-forkpoint'), t('mesafx-date'),
           t('gl-title'), t('gl-version'), t('gl-files'), t('gl-doom3'),
           t('dx6-title'), t('dx6-ifaces'), t('dx6-darkengine'), t('ddglide-cleanroom'),
           t('ddglide-title'), t('ddglide-what'), t('ddglide-games'), t('ddglide-chips'),
           t('glidegpl-title'), t('glidegpl-own'), t('glidegpl-dates'), t('glidegpl-licence'),
           t('sezglide-title'), t('sezglide-what-1'), t('sezglide-what-2'),
           t('sezglide-forkpoint'),
           t('glide-title'), t('glide-h1h7'), t('glide-g3'), t('glide-dll'), t('glide-sli'),
           t('regs-title'), t('regs-glide'), t('regs-tdfxfb'), t('regs-xf86'), t('regs-napalm'),
           t('regs-pill'), t('kmd-title'), t('kmd-pair'), t('kmd-hals'), t('kmd-build'),
           t('kmd-modes'), t('kmd-sli'), t('kmd-since'),
           t('vendor-title'), t('vendor-am'), t('vendor-h5'), t('vendor-pill'),
           t('earlier-header'), t('tmpl-title'), t('tmpl-a'), t('tmpl-b'), t('tmpl-c'),
           t('vcrdisp-title'), t('vcrdisp-what'), t('vcrdisp-state'),
           t('fxd3d-title'), t('fxd3d-what'), t('fxd3d-state'), t('superseded'),
           t('licences'), t('h5-stopgap')))


# ---------------------------------------------------------------------------
# The README table: the same rows, with links
# ---------------------------------------------------------------------------
def ra_provenance_table():
    F = facts()

    def m(key):
        row = F[key]
        return row.get('md', row['text'])

    head = ['Component', 'Started from', 'The tree we forked', 'Ours']
    body = [
        ['**OpenGL ICD**',
         '%s (`%s`), %s, %s' % (m('mesa-title'), m('mesa-dir'), m('mesa-authors'),
                                m('mesa-licence')),
         '%s: %s, %s %s' % (m('mesafx-title'), m('mesafx-version'), m('mesafx-forkpoint'),
                            m('mesafx-date')),
         '%s: %s - %s; %s' % (m('gl-title'), m('gl-version'), m('gl-files'), m('gl-doom3'))],
        ['**DirectX 6 on Glide**',
         '%s (%s) - %s' % (m('dx6-title'), m('dx6-ifaces'), m('dx6-darkengine')),
         '— (%s)' % m('ddglide-cleanroom'),
         '%s, %s; %s %s' % (m('ddglide-title'), m('ddglide-what'), m('ddglide-games'),
                            m('ddglide-chips'))],
        ['**Glide**',
         '%s: %s (%s), %s' % (m('glidegpl-title'), m('glidegpl-own'), m('glidegpl-dates'),
                              m('glidegpl-licence')),
         '%s: %s, %s' % (m('sezglide-title'), m('sezglide-what-2'), m('sezglide-forkpoint')),
         '%s: %s, %s; %s: %s' % (m('glide-title'), m('glide-h1h7'), m('glide-g3'),
                                 m('glide-dll'), m('glide-sli'))],
        ['**Kernel driver**',
         '%s: %s, %s, %s, %s. %s: %s; %s' % (
             m('regs-title'), m('regs-glide'), m('regs-tdfxfb'), m('regs-xf86'),
             m('regs-napalm'), m('vendor-title'), m('vendor-am'), m('vendor-h5')),
         '— (%s; the vendor driver: %s)' % (m('regs-pill'), m('vendor-pill')),
         '%s: %s - %s; %s; %s; %s; %s' % (m('kmd-title'), m('kmd-pair'), m('kmd-hals'),
                                         m('kmd-build'), m('kmd-modes'), m('kmd-sli'),
                                         m('kmd-since'))],
        ['**Earlier attempts**',
         '%s: %s; %s - %s' % (m('tmpl-title'), m('tmpl-a'), m('tmpl-b'), m('tmpl-c')),
         '—',
         '%s: %s that %s, %s. %s: %s, %s' % (
             m('vcrdisp-title'), m('vcrdisp-what'), m('vcrdisp-state'), m('superseded'),
             m('fxd3d-title'), m('fxd3d-what'), m('fxd3d-state'))],
    ]
    return md_table(head, body) + '\n\n' + '%s %s' % (m('licences'), m('h5-stopgap'))


FIGURES = [ra_provenance]
MARKDOWN = {'ra-provenance-table': ra_provenance_table}
