"""ra-bench: the Voodoo 5 6000 benchmark charts - the headline numbers.

    python3 docs/readme/src/build.py --only ra_bench
    python3 docs/readme/src/render.py ra-bench ra-bench-published ra-bench-aa \
        ra-bench-kernel ra-bench-doom3

Five figures. Every number was measured on the fleet's benchmark box (.124: an
Athlon XP 2400+ and a Voodoo 5 6000) unless its row is marked published:

* ra-bench - four headline tiles, and no anti-aliasing on the same box: our
  whole stack (our ICD + our h5 Glide + the vcr-kmd kernel driver, December)
  against AmigaMerlin 3.1-R11's own ICD, Glide and kernel driver (September);
* ra-bench-published - Quake III at 1024x768 beside every published Voodoo 5
  6000 number for that cell, each bar a different PC named with its CPU (the
  table twin adds the driver and the demo) - context, never a ranking;
* ra-bench-aa - 2x, 4x and 8x anti-aliasing on four chips, all ours, beside the
  published runs of the SAME demo (x86-secret's Quake III, The Dodge Garage's
  UT) on other PCs, each group's heading naming the published CPU;
* ra-bench-kernel - Quake II with ONLY the kernel driver swapped: the same ICD
  and Glide on vcr-kmd and on AmigaMerlin's, AmigaMerlin's own stack for scale;
* ra-bench-doom3 - DOOM 3 before and after ICD 0.1.93 (0.1.91 needed a patched
  exe with no bump pass; 0.1.93 runs the stock exe with bump mapping), what 4x
  AA costs it, and one published run (another PC, settings not stated) as
  context. The per-arm frame rates of 0.1.93 itself are ra-doom3-fps
  (diagrams/ra_doom3.py); this figure repeats only its bump-mapping bars.

EVERY NUMBER AND NAME IS IN data/ra-bench.json with the file, line and verbatim
quote it came from (files in this repository, tracked by git). A row's 'stack'
is the driver stack that measured it; the colour of its mark is that stack's
(STYLE.md), never its rank. The module refuses to build when a row has no
provenance, when its quote is no longer in its file, when a number it draws is
not in its quote (in the quote's own order), when a cited file is not tracked by
git, when a value lands in a series of another stack than the row names, when a
figure draws a row not tagged for it, or when a row tagged for a figure is
drawn by nothing (the data is exactly what the figures say). A quote
still in its file but MOVED more than three lines from its recorded line does
not stop the build - the plan and READMEs it cites are edited daily - but it is
reported on stderr with the line it is on now, so the data can be refreshed.
"""

import os
import re
import subprocess
import sys

from svgkit import CHART_GAP, Figure, md_table, wrap
from build import DataError, REPO, provenance, rows_of, verify_quote

DATA = 'ra-bench'
STACKS = ('all-ours', 'amigamerlin', 'hybrid', 'vintage', 'published')
_TRACKED = {}                    # file -> tracked by git? (one git call per build)
_LOADED = {}                     # (mtime, size) of the data file -> its checked rows


def _norm(s):
    return ' '.join(str(s).split())


def _numtext(v):
    return repr(v) if isinstance(v, float) else str(v)


def _quote_line_now(f, quote):
    """The line a quote starts on today, or None when it is gone from the file."""
    path = os.path.join(REPO, f)
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8', errors='replace') as fh:
        lines = fh.read().split('\n')
    q = _norm(quote)
    for i in range(len(lines)):
        if q in _norm(' '.join(lines[i:i + 8])) and q not in _norm(' '.join(lines[i + 1:i + 8])):
            return i + 1
    return None


def _check_quote(rid, src):
    f, line, quote = provenance(src)
    if verify_quote(src):
        return
    now = _quote_line_now(f, quote)
    if now is None:
        raise DataError('%s: row %r - the quote is no longer in %s, so the figure no longer '
                        'has a source for it: %r' % (DATA, rid, f, quote))
    print('warning: %s row %r: the quote moved from %s:%d to line %d - refresh data/%s.json'
          % (DATA, rid, f, line, now, DATA), file=sys.stderr)


def _check_tracked(files):
    """Every cited file must be tracked by git: a number from an untracked file has no source."""
    todo = sorted(f for f in files if f not in _TRACKED)
    if todo:
        try:
            out = subprocess.run(['git', '-C', REPO, 'ls-files', '--'] + todo,
                                 capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as e:
            print('warning: %s: could not ask git whether the cited files are tracked (%s)'
                  % (DATA, e), file=sys.stderr)
            return
        if out.returncode != 0:
            print('warning: %s: git ls-files failed (%s) - tracked-file check skipped'
                  % (DATA, out.stderr.strip()), file=sys.stderr)
            return
        have = set(out.stdout.split('\n'))
        for f in todo:
            _TRACKED[f] = f in have
    missing = [f for f in files if _TRACKED.get(f) is False]
    if missing:
        raise DataError('%s: these cited files are not tracked by git, so their numbers have no '
                        'source in the repository: %s' % (DATA, ', '.join(missing)))


def _load():
    """The data rows by id, every one checked; checked once per build, not once per figure."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data',
                        DATA + '.json')
    st = os.stat(path)
    key = (st.st_mtime_ns, st.st_size)
    if key in _LOADED:
        return _LOADED[key]
    rows_by_id, files = {}, set()
    for r in rows_of(DATA):             # every row has a file, a line and a quote
        rid = r.get('id')
        if not rid or rid in rows_by_id:
            raise DataError('%s: row id %r is missing or repeated' % (DATA, rid))
        if not r.get('figures'):
            raise DataError('%s: row %r names no figure that draws it' % (DATA, rid))
        if 'stack' in r and any(p not in STACKS for p in r['stack'].split('+')):
            raise DataError('%s: row %r has stack %r - use %s (joined with + for a row that '
                            'holds two)' % (DATA, rid, r['stack'], ', '.join(STACKS)))
        quote = _norm(r['quote'])
        if 'value' in r and str(r['value']) not in r['quote']:
            raise DataError('%s: row %r draws %r, which is not in its own quote'
                            % (DATA, rid, r['value']))
        if 'values' in r:                # every number, in the quote's own order
            pos = 0
            for k, v in r['values'].items():
                for x in (v if isinstance(v, list) else [v]):
                    m = re.compile(r'(?<![\d.])' + re.escape(_numtext(x)) + r'(?!\d)'
                                   ).search(quote, pos)
                    if not m:
                        raise DataError('%s: row %r draws %s (%s), which is not in its quote '
                                        'in that order: %r' % (DATA, rid, x, k, r['quote']))
                    pos = m.end()
        pool = (quote + ' ' + ' '.join(_norm(c['quote']) for c in r.get('context', []))
                ).replace('\u00d7', 'x')
        for k, t in r.get('texts', {}).items():
            if str(t).replace('\u00d7', 'x') not in pool:
                raise DataError('%s: row %r names %s %r, which is in neither its quote nor its '
                                'context' % (DATA, rid, k, t))
        _check_quote(rid, r)
        files.add(r['file'])
        for c in r.get('context', []):
            _check_quote(rid, c)
            files.add(c['file'])
        rows_by_id[rid] = r
    _check_tracked(files)
    _LOADED.clear()
    _LOADED[key] = rows_by_id
    return rows_by_id


class Facts:
    """The data rows for one figure; cite() marks the rows the figure draws."""

    def __init__(self, figure):
        self.figure = figure
        self.rows, self.used = _load(), set()
        self.mine = {rid for rid, r in self.rows.items() if figure in r['figures']}

    def cite(self, *ids):
        for rid in ids:
            if rid not in self.rows:
                raise DataError('%s: %s cites %r, which data/%s.json does not have'
                                % (DATA, self.figure, rid, DATA))
            if rid not in self.mine:
                raise DataError('%s: %s draws row %r, which is not tagged for it (figures: %s)'
                                % (DATA, self.figure, rid, self.rows[rid]['figures']))
            self.used.add(rid)

    def value(self, rid):
        """A printed name or number from a fact row, so it cannot drift from its source."""
        self.cite(rid)
        row = self.rows[rid]
        if 'value' not in row:
            raise DataError('%s: row %r has no value to print' % (DATA, rid))
        return str(row['value'])

    def num(self, rid, key, i=None):
        """A plotted number: values[key] (or its i-th element)."""
        self.cite(rid)
        v = self.rows[rid].get('values', {}).get(key)
        if v is None:
            raise DataError('%s: row %r has no value %r' % (DATA, rid, key))
        if isinstance(v, list):
            if i is None:
                raise DataError('%s: row %r value %r is a list; say which' % (DATA, rid, key))
            v = v[i]
        return v

    def series(self, rid, key, stack, i=None):
        """num(), for a chart series: the row must have been measured by that stack.

        A row holding two stacks ('all-ours+hybrid') gives its i-th value to the i-th."""
        v = self.num(rid, key, i)
        parts = self.rows[rid].get('stack', '').split('+')
        val = self.rows[rid]['values'][key]
        own = parts[i] if (len(parts) > 1 and isinstance(val, list) and i is not None) else \
            self.rows[rid].get('stack')
        if own != stack:
            raise DataError('%s: %s puts row %r (%s) in the %s series - the colour must follow '
                            'the stack that measured it' % (DATA, self.figure, rid, own, stack))
        return v

    def text(self, rid, key):
        self.cite(rid)
        t = self.rows[rid].get('texts', {}).get(key)
        if t is None:
            raise DataError('%s: row %r has no text %r' % (DATA, rid, key))
        return t

    def source_line(self):
        """The footer, made from the cited rows: each file, evidence folded to its run folders."""
        ev = 'voodoo-cleanroom/vcr-kmd/evidence/'
        files, runs = set(), set()
        for rid in self.used:
            r = self.rows[rid]
            for f in [r['file']] + [c['file'] for c in r.get('context', [])]:
                if f.startswith(ev):
                    runs.add(f[len(ev):].split('/')[0])
                else:
                    files.add(f)
        cr = 'voodoo-cleanroom/'
        top = sorted(f for f in files if not f.startswith(cr))
        inner = sorted(f[len(cr):] for f in files if f.startswith(cr))
        if runs:
            inner.append('vcr-kmd/evidence/ (%s)' % ', '.join(sorted(runs)))
        parts = top + (['%s: %s' % (cr.rstrip('/'), ', '.join(inner))] if inner else [])
        return ('Sources: %s. File, line and quote of every number: docs/readme/src/data/%s.json.'
                % ('; '.join(parts), DATA))

    def check_all_used(self):
        idle = sorted(self.mine - self.used)
        if idle:
            raise DataError('%s: rows %s are tagged for %s but it draws nothing from them - drop '
                            'the tag or draw them' % (DATA, ', '.join(idle), self.figure))




def _fps(v):
    return '{:,.1f}'.format(v)


def _times(s):
    """640x480 -> 640×480 for a chart GROUP HEADER: the kit upper-cases those
    (svgkit _group_headers), where 'x' would print as the letter X and 'MHz' as 'MHZ';
    U+00D7 survives. Only an x between a digit and a digit, a space or the end changes,
    so 'x86-secret' is left alone. Category labels and tables keep the plain x."""
    return re.sub(r'(?<=\d)x(?=\d|\s|$)', '\u00d7', s)


UT_HYBRID = ("Hybrid: Unreal Tournament through AmigaMerlin's Glide 2 wrapper, over our h5 "
             'Glide and vcr-kmd (no OpenGL ICD)')
G2_HYBRID = ("Hybrid: the Glide 2 games through AmigaMerlin's Glide 2 wrapper, over our h5 "
             'Glide and vcr-kmd (no OpenGL ICD)')


def _exact(v):
    """A value label that prints the number exactly, one decimal at least (180.25, 174.2)."""
    for d in (1, 2):
        if round(v, d) == v:
            return '{:,.{d}f}'.format(v, d=d)
    raise DataError('%s: %r needs more than two decimals' % (DATA, v))


def _heading(f, y, title=None, note=None):
    """A chart's heading and/or a one- or two-line note above it; returns where the chart starts.

    A figure that is one chart takes no heading (its title says it): the note alone sits under
    the header as body text.
    """
    if title:
        f.text(f.left, y + 16, title, size=16, weight=600, ink='primary', max_width=f.inner_width)
        y += 24
    if note:
        n = len(wrap(note, f.inner_width, 13.5))
        f.textblock(f.left, y + 16, note, f.inner_width, size=13.5, ink='secondary', max_lines=2)
        y += 8 + 20 * n
    return y + 12


def _check_cell(fx, rid, res):
    cell = fx.text(rid, 'cell')
    if not cell.startswith(res + 'x'):
        raise DataError('%s: row %r is %s, drawn as %s' % (DATA, rid, cell, res))


def _box(fx):
    V = fx.value
    return V('box-name'), V('box-cpu'), V('box-clock')


# ---------------------------------------------------------------------------
# ra-bench: the headline - four tiles, and the same box against AmigaMerlin
# ---------------------------------------------------------------------------

def _tiles(fx):
    """(name, ours, AmigaMerlin's on the same box or None, unit, source rows) per headline tile."""
    V, N, T = fx.value, fx.num, fx.text
    return [
        ('Quake II %s' % T('q2-1024x32', 'cell'), fx.series('q2-1024x32', 'none', 'all-ours'),
         fx.series('am-q2', '1024x768', 'amigamerlin', 1), 'fps', ('q2-1024x32', 'am-q2')),
        ('Quake III %s' % T('q3-1024x32', 'cell'), fx.series('q3-1024x32', 'none', 'all-ours'),
         fx.series('am-q3', '1024x768', 'amigamerlin', 1), 'fps', ('q3-1024x32', 'am-q3')),
        ('Stock %s, bump mapping on, %s' % (V('d3-version'), T('d3-r10-bump-640', 'cell')),
         fx.series('d3-r10-bump-640', 'r10', 'all-ours'), None, 'fps', ('d3-r10-bump-640',)),
        ('Glide fill on four chips', N('fill', 'ours'), N('fill', 'amigamerlin'),
         T('fill', 'unit'), ('fill',)),
    ]


def _src_link(row):
    """'[file](file), line N' - a markdown file has no line anchors on GitHub."""
    f, line = row['file'], row['line']
    if f.lower().endswith('.md'):
        return '[`%s`](%s), line %d' % (f.split('/')[-1], f, line)
    return '[`%s`, line %d](%s#L%d)' % (f.split('/')[-1], line, f, line)


def ra_bench_tiles_table():
    """The four headline tiles as text: a README image cannot be searched or copied."""
    fx = Facts('ra-bench')
    box = fx.value('box-name')
    body = []
    for name, ours, theirs, unit, rids in _tiles(fx):
        body.append([name, '%s %s' % (_fps(ours), unit),
                     '%s %s' % (_fps(theirs), unit) if theirs else '—',
                     '; '.join(_src_link(fx.rows[r]) for r in rids)])
    return md_table(['Tile', 'All ours on %s' % box, 'AmigaMerlin %s, the same box'
                     % fx.value('am-version'), 'Source'], body, ['l', 'r', 'r', 'l'])

def ra_bench():
    fx = Facts('ra-bench')
    V, N, T = fx.value, fx.num, fx.text
    box, cpu, mhz = _box(fx)
    am = 'AmigaMerlin'

    f = Figure(
        'ra-bench',
        title='Voodoo 5 6000 benchmarks',
        subtitle='Box %s: %s at %s, Voodoo 5 6000 with %s' % (box, cpu, mhz, V('card-chips')),
        source='')

    # ---- the four headline tiles: all ours, AmigaMerlin's number on the same box beside it
    cols = f.columns(4)
    tiles = [(_fps(ours), unit, '%s · %s %s' % (name, am, _fps(theirs)) if theirs else name)
             for name, ours, theirs, unit, _ in _tiles(fx)]
    for (x, w), (value, unit, label) in zip(cols, tiles):
        f.stat(x, 108, value, label, w=w, h=104, unit=unit, role='all-ours')

    # ---- the same box, no AA: ours (December) against AmigaMerlin's own stack (September)
    y = _heading(f, f.next_y(CHART_GAP),
                 'The same box, no anti-aliasing: our whole stack against AmigaMerlin\'s',
                 'Ours: ICD %s, %s, vsync %s. AmigaMerlin %s (its own ICD, Glide and kernel '
                 'driver): by %s.' % (V('dec-icd'), V('dec-date'), V('vsync-off'),
                                      V('am-version'), V('sep-date')))
    q3 = [('640x480', 'q3-640x32'), ('800x600', 'q3-800x32'), ('1024x768', 'q3-1024x32'),
          ('1600x1200', 'q3-1600x32')]
    q2 = [('800x600', 'q2-800x32'), ('1024x768', 'q2-1024x32'), ('1280x960', 'q2-1280x32'),
          ('1600x1200', 'q2-1600x32')]
    ut = [('800x600', 'ut-800x16'), ('1024x768', 'ut-1024x16')]
    # UT's all-ours rows (2026-12-17): our g2on3 glide2x in place of AmigaMerlin's wrapper
    ut_ours = {'ut-800x16': 'ut-800x16-ours', 'ut-1024x16': 'ut-1024x16-ours'}
    # Unreal Gold and Deus Ex (2026-12-20, queue H8): each row holds both arms of one
    # same-boot A/B, AmigaMerlin's wrapper (hybrid) and our g2on3 (all ours); no
    # AmigaMerlin-own-stack run exists for them, so they have no AmigaMerlin bar
    ug = [('640x480', 'ug-640x16'), ('1024x768', 'ug-1024x16')]
    dx = [('1024x768', 'dx-1024x16')]
    cats, ours, hyb, theirs = [], [], [], []
    for group, items, am_row, am_i in (
            ('Quake III Arena · 32-bit colour', q3, 'am-q3', 1),
            ('Quake II · 32-bit colour', q2, 'am-q2', 1),
            ('Unreal Tournament 436 · Glide 2 · 16-bit', ut, 'am-ut', None),
            ('Unreal Gold 226 · Glide 2 · 16-bit', ug, None, None),
            ('Deus Ex 1.112fm · Glide 2 · 16-bit', dx, None, None)):
        for res, rid in items:
            _check_cell(fx, rid, res)
            cats.append((group, res))
            mine = fx.rows[rid]['stack']        # the AmigaMerlin-wrapper path is a hybrid
            if mine == 'hybrid+all-ours':
                hyb.append(fx.series(rid, 'none', 'hybrid', 0))
                ours.append(fx.series(rid, 'none', 'all-ours', 1))
            else:
                if rid in ut_ours:
                    _check_cell(fx, ut_ours[rid], res)
                    ours.append(fx.series(ut_ours[rid], 'none', 'all-ours'))
                else:
                    ours.append(fx.series(rid, 'none', 'all-ours') if mine == 'all-ours' else None)
                hyb.append(fx.series(rid, 'none', 'hybrid') if mine == 'hybrid' else None)
            theirs.append(fx.series(am_row, res, 'amigamerlin', am_i) if am_row else None)
    f.hbar(cats, {'all-ours': ours, 'amigamerlin': theirs, 'hybrid': hyb}, y=y, unit='fps',
           value_format=_exact,
           labels={'all-ours': 'All ours: our OpenGL ICD (our Glide 2 layer for the Glide 2 games), '
                               'h5 Glide and vcr-kmd',
                   'amigamerlin': 'AmigaMerlin %s' % V('am-version'),
                   'hybrid': G2_HYBRID},
           axis_title='frames per second, four chips, no anti-aliasing',
           category_title='Resolution', group_title='Game')

    f.source = fx.source_line()
    f.note('Every number was measured on %s (%s at %s, a Voodoo 5 6000 with %s). All ours: our '
           'OpenGL ICD, our h5 Glide and our vcr-kmd kernel driver, on four chips. AmigaMerlin %s: '
           'its own ICD, Glide and kernel driver on the same box, measured months earlier. '
           'Unreal Tournament has no OpenGL ICD in its path: all ours is our g2on3 Glide 2 layer '
           'over our h5 Glide and vcr-kmd (2026-12-17); the hybrid bars are AmigaMerlin\'s '
           '%s wrapper over the same (2026-12-15), and read 65.3 and 63.8 in the same session '
           'as our layer.'
           % (box, cpu, mhz, V('card-chips'), V('am-version'), V('ut-wrapper')))
    ug_gain = ['{:+.1f} %'.format((N(r, 'none', 1) / N(r, 'none', 0) - 1) * 100)
               for r in ('ug-1024x16', 'ug-640x16')]
    f.note('Unreal Gold and Deus Ex (2026-12-20) are timed by their engines\' own timedemos, '
           'our g2on3 against AmigaMerlin\'s wrapper on one boot: Unreal Gold %s at 1024x768 '
           'and %s at 640x480, every run; Deus Ex is a tie, its runs varying by about 4 %% '
           'either way on one boot.' % tuple(ug_gain))
    tiles = _tiles(fx)
    f.note('The tiles: %s.' % '; '.join(
        '%s %s %s%s' % (name, _fps(ours), unit, (', AmigaMerlin %s' % _fps(theirs)) if theirs else '')
        for name, ours, theirs, unit, _ in tiles))
    fx.check_all_used()
    return f


# ---------------------------------------------------------------------------
# ra-bench-published: Quake III at 1024x768 beside every published number, CPUs named
# ---------------------------------------------------------------------------

def _published_rows(fx):
    """(group, label, stack, value, measured by, CPU, driver, demo) for the ladder and its table."""
    V, T = fx.value, fx.text
    box, cpu, mhz = _box(fx)
    ours_who = 'All ours · %s · %s at %s' % (box, cpu, mhz)
    am_who = 'AmigaMerlin %s · the same box' % V('am-version')
    ours_drv = 'our ICD %s + h5 Glide + vcr-kmd' % V('dec-icd')
    am_drv = 'AmigaMerlin %s' % V('am-version')
    our_demo = T('x86-q3-none', 'demo_name')
    g32, g16 = '1024x768x32 · no AA', '1024x768x16 · no AA'
    gns = '1024x768, colour depth not stated · no AA'
    for rid, res in (('q3-1024x32', '1024x768'), ('q3-1024x16', '1024x768')):
        _check_cell(fx, rid, res)

    def pub(rid):
        return (T(rid, 'source'), T(rid, 'host').replace(' @ ', ' at '), T(rid, 'driver'),
                T(rid, 'demo'))

    rows = [
        (g32, ours_who, 'all-ours', fx.series('q3-1024x32', 'none', 'all-ours'),
         'this project, ' + box,
         '%s at %s' % (cpu, mhz), ours_drv, our_demo),
        (g32, am_who, 'amigamerlin', fx.series('am-q3', '1024x768', 'amigamerlin', 1),
         'this project, ' + box,
         '%s at %s' % (cpu, mhz), am_drv, None),
    ]
    for rid in ('x86-q3-none', 'rg-q3-1024x32', 'dgv-q3-1024x32'):
        site, host, drv, demo = pub(rid)
        rows.append((g32, '%s · %s' % (site, host), 'published',
                     fx.series(rid, 'none', 'published'), site, host, drv,
                     our_demo if demo == 'same demo' else demo))
    rows += [
        (g16, ours_who, 'all-ours', fx.series('q3-1024x16', 'none', 'all-ours'),
         'this project, ' + box,
         '%s at %s' % (cpu, mhz), ours_drv, our_demo),
        (g16, am_who, 'amigamerlin', fx.series('am-q3', '1024x768', 'amigamerlin', 0),
         'this project, ' + box,
         '%s at %s' % (cpu, mhz), am_drv, None),
    ]
    site, host, drv, demo = pub('sud-q3-1024x16')
    rows.append((g16, '%s · %s' % (site, host), 'published',
                 fx.series('sud-q3-1024x16', 'none', 'published'), site, host, drv, demo))
    site, host, drv, demo = pub('fs-q3-1024')
    label = '%s, %s · %s' % (site, V('fs-comdex'), host)
    rows.append((gns, label, 'published', fx.series('fs-q3-1024', 'none', 'published'),
                 '%s, %s' % (site, V('fs-comdex')), host, drv, demo))
    return rows


def ra_bench_published():
    fx = Facts('ra-bench-published')
    V = fx.value
    box, cpu, mhz = _box(fx)
    rows = _published_rows(fx)

    f = Figure(
        'ra-bench-published',
        title='Quake III Arena beside the published numbers',
        subtitle='1024x768, four chips, no AA: ours and AmigaMerlin on %s, the rest on other PCs'
                 % box,
        source='')
    y = _heading(f, 108, None,
                 'Every published Voodoo 5 6000 run is another PC, named here with its CPU - '
                 'context, not a host-for-host comparison: CPU, driver and demo all differ (the '
                 'table with this figure names each). Ours: %s, vsync %s; AmigaMerlin: %s.'
                 % (V('dec-date'), V('vsync-off'), V('sep-date')))
    cats = [(_times(g), label) for g, label, _, _, _, _, _, _ in rows]
    series = {k: [v if s == k else None for _, _, s, v, _, _, _, _ in rows]
              for k in ('all-ours', 'amigamerlin', 'published')}
    fx.cite('pub-strict')
    f.hbar(cats, series, y=y, unit='fps',
           labels={'all-ours': 'All ours', 'amigamerlin': 'AmigaMerlin, the same box',
                   'published': 'Published, another PC'},
           axis_title='frames per second, Quake III Arena 1024x768, four chips, no anti-aliasing',
           category_title='Measured by', group_title='Cell')

    f.source = fx.source_line()
    f.note('The first two bars of each group were measured on %s (%s at %s); every other bar is a '
           'published run on another PC, labelled with its CPU. They differ in CPU, driver and '
           'demo, so they are context, not a ranking.' % (box, cpu, mhz))
    fx.check_all_used()
    return f


def ra_bench_published_table():
    """The ladder's table twin, with the columns a bar cannot carry: PC, driver and demo."""
    fx = Facts('ra-bench-published')
    rows = _published_rows(fx)
    stack = {'all-ours': 'All ours', 'amigamerlin': 'AmigaMerlin', 'published': 'Published'}
    body = [(g, stack[s], who, pc, drv, demo or '—', _fps(v))
            for g, _, s, v, who, pc, drv, demo in rows]
    return md_table(['Cell', 'Stack', 'Measured by', 'PC (CPU)', 'Driver', 'Demo', 'fps'], body,
                    ['l', 'l', 'l', 'l', 'l', 'l', 'r'])


# ---------------------------------------------------------------------------
# ra-bench-aa: anti-aliasing on four chips, with the published runs of the same demo
# ---------------------------------------------------------------------------

def ra_bench_aa():
    fx = Facts('ra-bench-aa')
    V, T = fx.value, fx.text
    box, cpu, mhz = _box(fx)

    f = Figure(
        'ra-bench-aa',
        title='Anti-aliasing on four chips',
        subtitle='2x, 4x and %s on %s, beside published runs of the same demo'
                 % (V('aa-levels'), box),
        source='')
    y = _heading(f, 108, None,
                 'Ours: %s at %s, %s, vsync %s. Unreal Tournament: all ours via our Glide 2 '
                 'layer %s (%s), hybrid via AmigaMerlin\'s wrapper. Published: another PC, '
                 'its CPU named; context.'
                 % (cpu, mhz, V('dec-date'), V('vsync-off'), V('ut-layer'),
                    V('ut-aa-ours-date')))
    levels = [('none', 'no AA'), ('2x', '2x'), ('4x', '4x'), ('8x', '8x')]

    def published(prefix, cell):
        vals, sites, hosts = [], set(), set()
        for k, _ in levels:
            rid = '%s-%s' % (prefix, k)
            if rid not in fx.rows:
                vals.append(None)
                continue
            if T(rid, 'cell') != cell:
                raise DataError('%s: %s is %s, its group is %s' % (DATA, rid, T(rid, 'cell'), cell))
            vals.append(fx.series(rid, k, 'published'))
            sites.add(T(rid, 'source'))
            hosts.add(T(rid, 'host'))
        if len(sites) != 1 or len(hosts) != 1:
            raise DataError('%s: the %s rows name %d sites and %d hosts, not one'
                            % (DATA, prefix, len(sites), len(hosts)))
        return vals, sites.pop(), hosts.pop().replace(' @ ', ' at ')

    groups = [
        ('q3-1024x32', 'Quake III Arena', 'x86-q3', 'aa-proof-q3'),
        ('ut-1024x16', 'Unreal Tournament 436', 'dgv-ut', 'aa-proof-ut'),
        ('q2-1024x32', 'Quake II', None, 'aa-proof-q2'),
        ('ss2-1024x32', 'Serious Sam: The Second Encounter', None, 'aa-proof-ss2'),
    ]
    # UT's all-ours AA rows (queue H7, 2026-12-20): our g2on3 glide2x in place of the wrapper
    also_ours = {'ut-1024x16': 'ut-1024x16-ours-aa'}
    cats, ours, hyb, pub = [], [], [], []
    for rid, game, prefix, proof in groups:
        fx.cite(proof)
        cell = T(rid, 'cell')
        shown = _times(cell)
        if prefix:
            pv, site, host = published(prefix, cell)
            head = '%s · %s · vs %s, %s' % (game, shown, site, host.split(' at ')[0])
        else:
            pv, head = [None] * len(levels), '%s · %s' % (game, shown)
        mine = fx.rows[rid]['stack']            # UT's Glide 2 path is a hybrid: no ICD in it
        if rid in also_ours and T(also_ours[rid], 'cell') != cell:
            raise DataError('%s: %s is %s, its group is %s'
                            % (DATA, also_ours[rid], T(also_ours[rid], 'cell'), cell))
        for (k, label), p in zip(levels, pv):
            cats.append((head, label))
            if rid in also_ours:
                ours.append(fx.series(also_ours[rid], k, 'all-ours'))
            else:
                ours.append(fx.series(rid, k, 'all-ours') if mine == 'all-ours' else None)
            hyb.append(fx.series(rid, k, 'hybrid') if mine == 'hybrid' else None)
            pub.append(p)
    f.hbar(cats, {'all-ours': ours, 'hybrid': hyb, 'published': pub}, y=y, unit='fps',
           labels={'all-ours': 'All ours on %s: our ICD %s (Glide 2 layer for UT), h5 Glide '
                               'and vcr-kmd' % (box, V('dec-icd')),
                   'hybrid': UT_HYBRID,
                   'published': 'Published, the same demo on another PC'},
           axis_title='frames per second, four chips, vsync off',
           category_title='Anti-aliasing', group_title='Game and cell')

    f.source = fx.source_line()
    f.note('All ours means our OpenGL ICD, our h5 Glide and our vcr-kmd kernel driver on %s (%s '
           'at %s). Unreal Tournament has no OpenGL ICD in its path: its all-ours bars are our '
           'Glide 2 layer %s over our h5 Glide and vcr-kmd (AA %s, no AA 2026-12-17), and its '
           'hybrid bars are AmigaMerlin\'s %s wrapper over the same two (%s). Each anti-aliasing '
           'level is the driver\'s own four-chip setting, set for one '
           'clean boot; its cost against the no-AA cell is the evidence it reached the card. The '
           'published rows ran the same demo on other PCs, named with their CPUs: context, not a '
           'host-for-host comparison.' % (box, cpu, mhz, V('ut-layer'), V('ut-aa-ours-date'),
                                          V('ut-wrapper'), V('dec-date')))
    fx.check_all_used()
    return f


# ---------------------------------------------------------------------------
# ra-bench-kernel: Quake II with only the kernel driver swapped
# ---------------------------------------------------------------------------

def ra_bench_kernel():
    fx = Facts('ra-bench-kernel')
    V, T = fx.value, fx.text
    box, cpu, mhz = _box(fx)

    f = Figure(
        'ra-bench-kernel',
        title='Only the kernel driver swapped',
        subtitle='Quake II on four chips: the same ICD and Glide on our vcr-kmd and on '
                 'AmigaMerlin\'s',
        source='')
    y = _heading(f, 108, None,
                 'Quake II %s on %s (%s at %s). On vcr-kmd: %s; AmigaMerlin\'s own stack, for '
                 'scale: %s. A %s (Quake II renders 32-bit), the refresh pinned to 60 Hz from '
                 '1024x768 up.' % (V('kmd-singlepass'), box, cpu, mhz, V('kmd-date'),
                                   V('sep-date'), V('q2-16bpp')))
    res = ['640x480', '800x600', '1024x768', '1280x960', '1600x1200']
    for i, r in enumerate(res):
        if T('kmd-q2', 'c%d' % (i + 1)) != r:
            raise DataError('%s: kmd-q2 cell %d is not %s' % (DATA, i + 1, r))
    f.hbar(res,
           {'all-ours': [fx.series('kmd-q2', r, 'all-ours', 0) for r in res],
            'hybrid': [fx.series('kmd-q2', r, 'hybrid', 1) for r in res],
            'amigamerlin': [fx.series('am-q2', r, 'amigamerlin', 0) for r in res]},
           y=y, unit='fps',
           labels={'all-ours': 'All ours: the ICD and Glide on vcr-kmd',
                   'hybrid': 'Hybrid: the same ICD and Glide on %s' % V('hybrid-def'),
                   'amigamerlin': 'AmigaMerlin %s, its own stack' % V('am-version')},
           axis_title='frames per second, Quake II single-pass, four chips',
           category_title='Resolution')

    f.source = fx.source_line()
    f.note('Quake II %s on %s, four chips: our ICD and our h5 Glide on our vcr-kmd kernel '
           'driver (all ours), the same ICD and Glide on %s (hybrid), and AmigaMerlin\'s own ICD, '
           'Glide and kernel driver. The all-ours and hybrid bars are the same length at every '
           'resolution - our ICD and Glide on vcr-kmd run %s.'
           % (V('kmd-singlepass'), box, V('hybrid-def'), V('kmd-parity')))
    fx.check_all_used()
    return f


# ---------------------------------------------------------------------------
# ra-bench-doom3: the stock DOOM 3 on ICD 0.1.93
# ---------------------------------------------------------------------------

def ra_bench_doom3():
    fx = Facts('ra-bench-doom3')
    V, T = fx.value, fx.text
    box, cpu, mhz = _box(fx)
    d3, icd, rev = V('d3-version'), V('d3-icd'), V('d3-rev')

    f = Figure(
        'ra-bench-doom3',
        title='DOOM 3: before and after ICD %s' % icd,
        subtitle='The stock %s on ICD %s: %s emulated' % (d3, icd, V('d3-emulated')),
        source='')
    old_icd = T('d3-v5exe', 'icd')
    y = _heading(f, 108, None,
                 'DOOM 3\'s timedemo demo1 on four chips. Ours: %s at %s, our whole stack, 32-bit, '
                 'Low spec, vsync off. '
                 'Before %s the stock exe did not start; ICD %s ran DOOM3_V5.exe, the %s (%s).'
                 % (cpu, mhz, icd, old_icd, T('d3-v5exe', 'patched'), T('d3-v5exe', 'nobump')))
    old = 'ICD %s · DOOM3_V5.exe, %s' % (old_icd, T('d3-v5exe', 'nobump'))
    new = 'ICD %s %s' % (icd, rev)
    site, host = T('d3-dgv', 'source'), T('d3-dgv', 'host')
    aa_icd = T('d3-aa4x-640', 'icd')
    for rid in ('d3-aa4x-640-skip', 'd3-aa4x-1024'):
        if T(rid, 'icd') != aa_icd:
            raise DataError('%s: the 4x AA DOOM 3 rows ran different builds' % DATA)
    # Only MATCHED pairs: both 640x480 arms ran the same setting with and without AA. At
    # 1024x768 the 4x AA cell ran the default maps and the only no-AA cell beside it ran
    # paletted maps (image_useNormalCompression 1), so that value is in the note, not a bar.
    aa_group = _times('What 4x AA costs · ICD %s' % aa_icd)
    c640, c1024 = T('d3-r10-bump-640', 'cell'), T('d3-r10-bump-1024', 'cell')
    for rid in ('d3-aa4x-640', 'd3-aa4x-640-skip', 'd3-dgv'):
        if T(rid, 'cell') != c640:
            raise DataError('%s: row %s is not at %s' % (DATA, rid, c640))
    if T('d3-aa4x-1024', 'cell') != c1024:
        raise DataError('%s: row d3-aa4x-1024 is not at %s' % (DATA, c1024))
    g640, g1024 = _times('%s · no AA' % c640), _times('%s · no AA' % c1024)
    gpub = _times('%s · colour depth and AA %s' % (c640, T('d3-dgv', 'settings')))
    arm, skip = T('d3-aa4x-640', 'arm'), T('d3-aa4x-640-skip', 'arm')
    rnd = T('d3-aa4x-640', 'round')
    if T('d3-aa4x-640-skip', 'round') != rnd:
        raise DataError('%s: the two no-AA DOOM 3 cells come from different rounds' % DATA)
    rows = [                         # (category, stack, row, value key)
        ((g640, old), 'all-ours', 'd3-v5exe', c640),
        ((g640, '%s · the stock exe, bump mapping on' % new), 'all-ours', 'd3-r10-bump-640', 'r10'),
        ((gpub, '%s, %s · %s' % (site, V('d3-dgv-date'), host)), 'published', 'd3-dgv', c640),
        ((g1024, old), 'all-ours', 'd3-v5exe', c1024),
        ((g1024, '%s · the stock exe, bump mapping on' % new), 'all-ours', 'd3-r10-bump-1024',
         'r10'),
        ((aa_group, '%s · %s · no AA, %s' % (c640, arm, rnd)), 'all-ours', 'd3-aa4x-640', 'none'),
        ((aa_group, '%s · %s · 4x AA, its own boot' % (c640, arm)), 'all-ours', 'd3-aa4x-640',
         '4x'),
        ((aa_group, '%s · %s · no AA, %s' % (c640, skip, rnd)), 'all-ours', 'd3-aa4x-640-skip',
         'none'),
        ((aa_group, '%s · %s · 4x AA, its own boot' % (c640, skip)), 'all-ours',
         'd3-aa4x-640-skip', '4x'),
    ]
    cats = [c for c, _, _, _ in rows]
    series = {k: [fx.series(rid, key, k) if s == k else None for _, s, rid, key in rows]
              for k in ('all-ours', 'published')}
    f.hbar(cats, series, y=y, unit='fps',
           labels={'all-ours': 'All ours on %s' % box,
                   'published': 'Published: another PC, depth and settings not stated'},
           axis_title='frames per second, timedemo demo1',
           category_title='Build and setting', group_title='Cell')

    f.source = fx.source_line()
    f.note('DOOM 3 will not start without cube maps and DOT3, and uses two-sided stencil when '
           'the driver offers it; the VSA-100 has none of the three. ICD %s emulates all three, '
           'so the stock exe starts and draws its bump-mapping pass. The published row is '
           'another PC whose run did not state its colour depth or settings: context only.' % icd)
    f.note('The 4x AA bars ran ICD %s in a round of their own (its own clean boot); their no-AA '
           'partners are %s of the same build. %s still had the two DOT3 defects that r10 fixed, '
           'so these bars show what AA costs, not the current frame rate. At %s, 4x AA with %s '
           'ran %s fps; no no-AA run of that setting exists, so it shows the setting is '
           'unplayable, not what AA costs.'
           % (aa_icd, rnd, aa_icd.split()[-1], c1024, arm,
              _fps(fx.series('d3-aa4x-1024', '4x', 'all-ours'))))
    fx.check_all_used()
    return f


FIGURES = [ra_bench, ra_bench_published, ra_bench_aa, ra_bench_kernel, ra_bench_doom3]
# The ladder's twin carries the PC, driver and demo of every bar; the other charts' twins are
# registered by build.py (ra-bench-table-1, ra-bench-aa-table-1, ra-bench-kernel-table-1,
# ra-bench-doom3-table-1).
MARKDOWN = {'ra-bench-published-table-1': ra_bench_published_table,
            'ra-bench-tiles': ra_bench_tiles_table}
