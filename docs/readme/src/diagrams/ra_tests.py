"""ra-tests: how this repository is tested - on the dev host, then on the hardware.

Two figures for the retro-agent README:

* ra-tests - `bash tests/run_all.sh`: its six sections in the order the script
  runs them (Python, native C true-source, the sibling retro-3dfx harness, the
  DOS lane, the login-screen dashboard, the PXE / staged-library scripts) and
  its one exit code; below it the fix -> test rule (a verified fix gets a test
  that asserts the fixed AND the old-buggy value, a row in tests/README.md, and
  a meta test that fails a test file with no row), with one real example.
* ra-tests-hardware - a driver build proven on the hardware: the host gate and
  the two test beds, the self-checking probes and the clean-boot bench rounds on
  the Voodoo 5 6000, and the evidence that a host test then pins.

Every label cites the facts it rests on: data/ra-tests.json, each fact a file,
a line and a verbatim quote, tagged with the figure that draws it. Building a
figure checks every one of its quotes against its file (build.verify_quote),
refuses a label showing a number that none of its cited quotes contains, and
refuses a fact of that figure that no label cites. Step ordinals ("1 ·" in the
fix -> test rule) are the figure's own reading order and are not cited; the
section numbers [1]..[6] are, from run_all.sh.

Node details are written as explicit lines (balanced by hand, no one-word last
line); the kit still measures every line and refuses one that does not fit.

    python3 docs/readme/src/build.py --only ra_tests
    python3 docs/readme/src/render.py ra-tests ra-tests-hardware
"""

import math
import re

from build import DataError, rows_of, verify_quote
from svgkit import Figure, columns, wrap, TYPE, NODE

DATA = 'ra-tests'

# The band geometry both figures share: full-width dashed groups, their nodes
# 16 inside, three 280-wide columns 32 apart (room for an arrow between).
BAND_X, BAND_W = 32, 936
IN_X, IN_W = 48, 904
COLS = columns(3, 32, IN_X, IN_W)          # [(48, 280), (360, 280), (672, 280)]
BAND_TOP, BAND_PAD, BAND_GAP = 40, 16, 24
STAT_H = 104                                # a stat tile with a two-line label


# ---------------------------------------------------------------------------
# Facts: every label passes through cite()
# ---------------------------------------------------------------------------

class Facts:
    """One figure's rows of data/ra-tests.json: checked, cited, all drawn."""

    def __init__(self, figure):
        self.figure = figure
        rows = rows_of(DATA, figure=figure)
        if not rows:
            raise DataError('%s: no rows for figure %r' % (DATA, figure))
        self.rows = {}
        for row in rows:
            fid = row.get('id')
            if not fid or fid in self.rows:
                raise DataError('%s: fact id %r is missing or repeated' % (DATA, fid))
            if not verify_quote(row):
                raise DataError('%s fact %r: the quote %r is not at %s:%s (within 3 lines)'
                                % (DATA, fid, row['quote'], row['file'], row['line']))
            self.rows[fid] = row
        self.cited = set()

    def __call__(self, text, *ids):
        """`text` (a str or a list of lines), once every fact it cites exists and each
        number in it is in one of their quotes."""
        shown = ' '.join(text) if isinstance(text, (list, tuple)) else text
        unknown = [i for i in ids if i not in self.rows]
        if unknown:
            raise DataError('label %r cites unknown fact(s) %s (figure %s)'
                            % (shown, ', '.join(unknown), self.figure))
        quotes = ' '.join(str(self.rows[i]['quote']) for i in ids)
        for number in re.findall(r'\d+', shown):
            if number not in quotes:
                raise DataError('label %r shows %s, which none of its cited quotes (%s) contains'
                                % (shown, number, ', '.join(ids) or 'none'))
        self.cited.update(ids)
        return list(text) if isinstance(text, (list, tuple)) else text

    def check_all_cited(self):
        unused = sorted(set(self.rows) - self.cited)
        if unused:
            raise DataError('%s holds %s facts no label cites: %s - cite them or delete them'
                            % (DATA, self.figure, ', '.join(unused)))


# ---------------------------------------------------------------------------
# Layout helpers
# ---------------------------------------------------------------------------

def _ceil4(v):
    return int(math.ceil(v / 4.0 - 1e-9)) * 4


def need_h(detail, w, mono=False, align='left'):
    """The node height that holds a title and `detail` (lines, or a str to wrap) at width w.

    The same arithmetic as Figure.node: the title's cap top to the last line's
    descent, plus 16, rounded up to the grid - and 4 more so no row is tight.
    """
    if isinstance(detail, (list, tuple)):
        n = len(detail)
    else:
        avail = (w - NODE['accent'] - 28) if align == 'center' else \
            (w - NODE['pad'] - NODE['pad_right'])
        size, weight = TYPE['node_detail']
        n = len(wrap(detail, avail, size, weight, 'mono' if mono else 'sans'))
    tsize, dsize = TYPE['node_title'][0], TYPE['node_detail'][0]
    block = 0.72 * tsize + 20 + 18 * (n - 1) + 0.22 * dsize
    return _ceil4(block + 16 + 4)


def card(f, x, y, w, h, role, title, detail, mono=False, align='left'):
    """A node: a list detail is drawn line for line, a str is wrapped to the box."""
    if isinstance(detail, (list, tuple)):
        return f.node(x, y, w, h, title, list(detail), role=role, detail_mono=mono, align=align)
    return f.node(x, y, w, h, title, detail, role=role, detail_mono=mono, align=align,
                  wrap_detail=True)


def band(f, top, h, label):
    return f.group(BAND_X, top, BAND_W, h, label)


def down(f, x, y0, y1, **kw):
    """A vertical arrow at x from y0 down to y1."""
    return f.edge([(x, y0), (x, y1)], **kw)


# ---------------------------------------------------------------------------
# Figure 1: the host suite and the fix -> test rule
# ---------------------------------------------------------------------------

def ra_tests():
    c = Facts('ra-tests')
    f = Figure('ra-tests',
               title=c('One command, six suites, a test for every fix', 'usage', 'fix_rule'),
               subtitle=c('Everything runs on the dev host, not the retro hardware - and every '
                          'verified fix gets a test', 'host', 'fix_hw', 'fix_rule'),
               source='Source: tests/run_all.sh, tests/pytest.ini, tests/README.md and the '
                      'tests named here; every label cites a file, a line and a verbatim '
                      'quote in docs/readme/src/data/ra-tests.json.')

    leg = f.legend(['agent', 'vendor', 'hardware', 'neutral'], y=108, kind='node')

    # ---- band A: bash tests/run_all.sh, in the order it runs ----------------------
    top = _ceil4(leg.y2 + BAND_GAP)
    suites = [
        ('agent', c('1 · Python · pytest', 's1', 'py_paths'),
         c(["the client protocol, the agent's C",
            'as source, C-vs-Python mirrors,',
            'built .exe imports; every skip',
            'reason printed'],
           'py_client', 'py_source', 'py_mirror', 'py_binary', 'py_skips')),
        ('agent', c('2 · Native C · true source', 's2'),
         c(['the real C compiled in, on fake',
            'Win32 stubs where needed, or a',
            "fork header's byte-identical pin;",
            'no compiler is a fail, not a pass'],
           'nat_cc', 'nat_truesrc', 'nat_fake', 'nat_win32', 'nat_vcrkmd', 'nat_fork',
           'nat_pin_used', 'nat_pin', 'nat_nocc')),
        ('vendor', c('3 · retro-3dfx · sibling', 's3'),
         c(["the vintage H5 / SGL lane's own",
            'tests; an honest skip when no',
            'retro-3dfx checkout is there'],
           'dfx_vintage', 'dfx_optional', 'dfx_skip')),
        ('agent', c('4 · DOS lane', 's4'),
         c(['DOSGAME.EXE built with Open',
            'Watcom and run headless in',
            'DOSBox; skipped without them'],
           'dos_what', 'dos_where', 'dos_watcom', 'dos_skip')),
        ('agent', c('5 · Dashboard', 's5'),
         c(['the login-screen dashboard:',
            'collector under pytest, render',
            'under gjs, panels under node'],
           'dash_what', 'dash_pytest', 'dash_gjs', 'dash_panels')),
        ('agent', c('6 · PXE + staged library', 's6'),
         c(['PXE, BINL and unattended-image',
            'scripts, then the library',
            'validator on the share'],
           'pxe_scripts', 'pxe_list', 'lib_share', 'lib_loud')),
    ]
    sh = max(need_h(d, COLS[0][1]) for _, _, d in suites)
    runner_d = c(['every section in order, on the dev host; a failing one sets rc=1 and the '
                  'run goes on'], 'host', 'rc_one', 'exit_any')
    result_d = c(['"ALL SUITES PASSED" - or "SOME SUITES FAILED (rc=1)" and a non-zero exit'],
                 'banner', 'exit_rc', 'rc_one')
    rh = need_h(runner_d, IN_W, align='center')
    y_run = top + BAND_TOP
    y_r1 = y_run + rh + 32
    y_r2 = y_r1 + sh + 40
    y_res = y_r2 + sh + 32
    ga = band(f, top, y_res + rh + BAND_PAD - top,
              c('On the dev host · six sections, one exit code', 'exit_any'))
    runner = card(f, IN_X, y_run, IN_W, rh, 'neutral', c('bash tests/run_all.sh', 'usage'),
                  runner_d, align='center')
    nodes = []
    for i, (role, title, detail) in enumerate(suites):
        x, w = COLS[i % 3]
        nodes.append(card(f, x, y_r1 if i < 3 else y_r2, w, sh, role, title, detail))
    result = card(f, IN_X, y_res, IN_W, rh, 'neutral', c('One exit code', 'exit_rc'),
                  result_d, align='center')
    c1x, c3x = nodes[0].cx, nodes[2].cx
    down(f, c1x, runner.y2, nodes[0].y)
    for a, b in ((0, 1), (1, 2), (3, 4), (4, 5)):
        f.edge([nodes[a].right, nodes[b].left])
    mid = nodes[2].y2 + 20                     # the wrap from [3] to [4], in the row gap
    f.edge([nodes[2].bottom, (c3x, mid), (c1x, mid), nodes[3].top])
    down(f, c3x, nodes[5].y2, result.y)

    # ---- band B: the fix -> test rule ---------------------------------------------
    topb = ga.y2 + BAND_GAP
    steps = [
        ('hardware', 'A fix is verified',
         c(['on the retro hardware, where a',
            'regression would cost a reboot,',
            'a reflash or a wedged Voodoo'],
           'fix_hw')),
        ('neutral', 'A test pins it',
         c(['a native C or Python test asserts',
            'the fixed value and the old-buggy',
            'one, so a regression fails here'],
           'fix_rule', 'test_both', 'fix_hw')),
        ('neutral', 'A README row',
         c(['tests/README.md maps each fix',
            'to its test: what broke, and',
            'which test pins it'],
           'readme_map', 'readme_what')),
    ]
    step4 = ('neutral', 'The meta test',
             c(['test_readme_lists_every_test.py',
                'fails on a test with no row, or a',
                'row naming a deleted test'],
               'meta_every', 'meta_stale', 'meta_audit'))
    ex_w = COLS[1][0] + COLS[1][1] - IN_X        # under steps 1 and 2
    example = [c('CHECK(strcmp(out, "00-1A-2B-3C-4D-5E") == 0, ...);', 'ex_fixed'),
               c('CHECK(strcmp(buggy, "00") == 0, ...);', 'ex_buggy'),
               c('CHECK(strcmp(out, buggy) != 0, ...);', 'ex_differ')]
    bh = max([need_h(d, COLS[0][1]) for _, _, d in steps] +
             [need_h(step4[2], COLS[2][1]), need_h(example, ex_w, mono=True)])
    y_b1 = topb + BAND_TOP
    y_b2 = y_b1 + bh + 32
    band(f, topb, y_b2 + bh + BAND_PAD - topb, 'Every verified fix gets a test')
    sn = []
    for i, (role, title, detail) in enumerate(steps):
        x, w = COLS[i]
        sn.append(card(f, x, y_b1, w, bh, role, '%d · %s' % (i + 1, title), detail))
    ex = card(f, IN_X, y_b2, ex_w, bh, 'neutral',
              c('Example · test_hwpublish.c asserts both', 'ex_name'), example, mono=True)
    s4 = card(f, COLS[2][0], y_b2, COLS[2][1], bh, step4[0], '4 · %s' % step4[1], step4[2])
    f.edge([sn[0].right, sn[1].left])
    f.edge([sn[1].right, sn[2].left])
    down(f, sn[2].cx, sn[2].y2, s4.y)
    down(f, sn[1].cx, sn[1].y2, ex.y, dashed=True)

    f.note('bash tests/run_all.sh runs six sections in order on the dev host and exits '
           'non-zero on any failure: [1] pytest over tests/python - the client protocol, '
           "source assertions on the agent's C, C-vs-Python mirror tests and checks on built "
           'binaries, with every skip reason printed; [2] the native C true-source tests, '
           'which compile the real source (on fake Win32 stubs where needed) or a fork '
           "header's byte-identical pinned copy, where a missing compiler counts as a "
           "failure; [3] the sibling retro-3dfx repository's tests for the vintage H5/SGL "
           'lane, an honest skip without a checkout; [4] DOSGAME.EXE built with Open Watcom '
           'and run headless in DOSBox; [5] the login-screen dashboard under pytest, gjs and '
           'node; [6] the PXE, BINL and unattended-image scripts and the staged-library '
           'validator on the share.')
    f.note('A failing section sets rc=1 and the run goes on; the last banner reads ALL SUITES '
           'PASSED or SOME SUITES FAILED.')
    f.note('Every verified fix gets a test, so a regression fails on the dev host and not on '
           'the retro hardware: a native C or Python test pins the fix by asserting both the '
           'fixed value and the old buggy one, tests/README.md maps the fix to that test, and '
           'test_readme_lists_every_test.py fails on a test file with no row or a row naming '
           'a deleted test. Example: test_hwpublish.c asserts the whole MAC address '
           '00-1A-2B-3C-4D-5E, that the old loop gave 00, and that the two differ.')
    c.check_all_cited()
    return f


# ---------------------------------------------------------------------------
# Figure 2: a driver build proven on the hardware
# ---------------------------------------------------------------------------

def ra_tests_hardware():
    c = Facts('ra-tests-hardware')
    f = Figure('ra-tests-hardware',
               title=c('Proving a driver build on the hardware', 'pin_hw'),
               subtitle=c('Test beds first, then the Voodoo 5 6000 through the agent - and a '
                          'host test pins what the card said', 'v5_round', 'pin_hw'),
               source="Source: vcr-kmd's tools (d3dprobe.c, mode_sweep.py, check_imports.py, "
                      'vcrctl.c), glideprobe.c, the v56k bench scripts and plan, and their '
                      'evidence; every label cites a file, a line and a verbatim quote in '
                      'docs/readme/src/data/ra-tests.json.')

    leg = f.legend(['kernel', 'glide', 'hardware', 'neutral'], y=108, kind='node')

    # ---- the results, as stat tiles --------------------------------------------------
    ys = _ceil4(leg.y2 + BAND_GAP)
    tiles = columns(4, 24)
    f.stat(tiles[0][0], ys, c('42/42', 'd3d_result'),
           c('d3dprobe pixel checks, windowed', 'd3d_result', 'd3d_gate'),
           w=tiles[0][1], h=STAT_H, role='kernel')
    f.stat(tiles[1][0], ys, c('123/123', 'mode_123'),
           c("vendor modes: the chip's registers equal theirs", 'mode_123', 'mode_golden'),
           w=tiles[1][1], h=STAT_H, role='kernel')
    f.stat(tiles[2][0], ys, c('13', 'mode_pin'),
           c('pinned byte for byte by a host test', 'mode_pin'),
           w=tiles[2][1], h=STAT_H, unit='modes', role='kernel')
    f.stat(tiles[3][0], ys, c('1', 'bench_rule'),
           c('per clean boot, in every bench round', 'bench_rule'),
           w=tiles[3][1], h=STAT_H, unit='setting', role='hardware')

    # ---- test beds -------------------------------------------------------------------
    top1 = ys + STAT_H + BAND_GAP
    beds = [
        ('neutral', c('Imports + host suite', 'imp_check'),
         c(['make check: every import of the',
            'built driver must exist in',
            'XP SP3, then tests/run_all.sh'],
           'imp_check', 'imp_make', 'imp_why', 'imp_how', 'imp_sp3')),
        ('neutral', c('QEMU XP VM', 'qemu_bed'),
         c(['std-vga, debugcon captured: the',
            "driver's chassis on a Bochs VGA"],
           'qemu_bed', 'qemu')),
        ('hardware', c('86Box Voodoo3 3000', 'box86'),
         c(["the driver's Voodoo paths; a",
            'wedge stops an emulator that a',
            'script restarts'],
           'box86', 'box86_wedge')),
    ]
    lh = max(need_h(d, COLS[0][1]) for _, _, d in beds)
    y_l = top1 + BAND_TOP
    g1 = band(f, top1, BAND_TOP + lh + BAND_PAD, 'Test beds first · a wedge costs no box')
    ln = [card(f, COLS[i][0], y_l, COLS[i][1], lh, r, t, d) for i, (r, t, d) in enumerate(beds)]
    f.edge([ln[0].right, ln[1].left])
    f.edge([ln[1].right, ln[2].left])

    # ---- the card ----------------------------------------------------------------------
    top2 = g1.y2 + BAND_GAP
    probes = [
        ('kernel', c('d3dprobe render', 'd3d_what'),
         c(['Direct3D 8: back buffer locked,',
            'read back and checked against',
            'values computed from the scene;',
            'no golden image, no timing'],
           'd3d_what', 'd3d_lock', 'd3d_computed', 'd3d_notiming')),
        ('kernel', c('mode_sweep --golden', 'mode_golden'),
         c(['each vendor mode: switch, draw,',
            "read back; the chip's registers",
            "must equal the vendor driver's"],
           'mode_pass', 'mode_golden')),
        ('glide', c('glideprobe', 'gp_what'),
         c(['Glide one call at a time, each',
            'line flushed to disk first, so',
            'after a wedge the last line',
            'names the call'],
           'gp_step', 'gp_flush', 'gp_last', 'gp_board')),
        ('hardware', c('Bench round', 'bench_boot'),
         c(['one setting per clean boot:',
            'safe-reboot, read back, quiesce,',
            'timed cells - and a row it',
            'cannot verify is refused'],
           'bench_boot', 'bench_reset', 'bench_safe', 'bench_quiesce', 'bench_verify',
           'bench_row')),
        ('neutral', c('Matched frames', 'shots_same'),
         c(["the engine's own screenshot at a",
            'fixed demo frame: the same',
            'scene at every AA level'],
           'shots_engine', 'shots_same', 'shots_frames')),
        ('kernel', c('fbshot --clut', 'fb_lesson'),
         c(['the frame the video processor',
            'scans out, through the colour',
            'table the DAC is fed'],
           'fb_what', 'fb_clut', 'fb_dac')),
    ]
    ph = max(need_h(d, COLS[0][1]) for _, _, d in probes)
    y_p1 = top2 + BAND_TOP
    y_p2 = y_p1 + ph + 24
    g2 = band(f, top2, BAND_TOP + 2 * ph + 24 + BAND_PAD,
              c('On the Voodoo 5 6000 · .124, through the agent', 'v5_round', 'v5_frozen',
                'v5_ping'))
    for i, (r, t, d) in enumerate(probes):
        card(f, COLS[i % 3][0], y_p1 if i < 3 else y_p2, COLS[i % 3][1], ph, r, t, d)
    down(f, ln[2].cx, ln[2].y2, g2.y)                 # the test beds, then the real card

    # ---- the evidence, then the pin ----------------------------------------------------------
    y_e = g2.y2 + 40
    ends = [
        ('neutral', c('Evidence in the repo', 'ev_repo'),
         c(["results, frames and the kernel's",
            'ring, kept in the repo tree -',
            'never in a scratchpad'],
           'ev_repo', 'ev_ring')),
        ('kernel', c('A host test pins it', 'pin_hw'),
         c(['test_vcr_kmd_colours_hw.py',
            'pins what the card said;',
            'test_vcr_kmd_modes.c pins 13',
            'modes byte for byte'],
           'pin_hw', 'mode_pin')),
        ('neutral', c('Back in run_all.sh', 'pin_runall'),
         c(['the vcr-kmd host tests run in',
            'tests/run_all.sh with the rest'],
           'pin_runall')),
    ]
    eh = max(need_h(d, COLS[0][1]) for _, _, d in ends)
    en = [card(f, COLS[i][0], y_e, COLS[i][1], eh, r, t, d) for i, (r, t, d) in enumerate(ends)]
    down(f, en[0].cx, g2.y2, en[0].y)
    f.edge([en[0].right, en[1].left])
    f.edge([en[1].right, en[2].left])

    f.note('Results: d3dprobe passed 42 of 42 pixel checks windowed, and 40 of 40 at two '
           'fullscreen modes, on .124; mode_sweep --golden passed 123 of 123 vendor modes '
           "with the chip's registers equal to the vendor driver's; a host test pins 13 modes "
           'byte for byte; every bench round makes one driver setting per clean boot.')
    f.note('Test beds first: make check (every import of the built driver must exist in '
           'Windows XP SP3, then tests/run_all.sh), a QEMU XP VM on a Bochs VGA, then 86Box '
           'emulating a Voodoo3 3000, where a wedge stops an emulator that a script restarts.')
    f.note('On the Voodoo 5 6000 in .124, through the agent: d3dprobe checks Direct3D pixels '
           "against values computed from the scene; mode_sweep --golden compares the chip's "
           "registers with the vendor driver's; glideprobe calls Glide one step at a time, "
           'flushing each line to disk; a bench round makes one setting per clean boot and '
           "refuses a row it cannot verify; matched frames are the engine's own screenshot "
           'at a fixed demo frame; fbshot --clut captures the scanned-out frame through the '
           'colour table the DAC is fed.')
    f.note('The evidence is kept in the repo, a host test pins what the card said, and those '
           'tests run in tests/run_all.sh with the rest.')
    c.check_all_cited()
    return f


FIGURES = [ra_tests, ra_tests_hardware]
