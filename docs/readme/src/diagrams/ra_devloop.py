"""ra-devloop: the clean-room driver loop, from a source change to the card and back.

One figure for the retro-agent README (section "Building, testing, debugging,
deploying the drivers"), read top to bottom:

1. Build and gate on the dev host (Linux, mingw gcc 13): our Glide fork
   (build-stack.sh), our MesaFX ICD (build-mesafx-retail.sh) and the vcr-kmd
   kernel pair (make), all into one pre-deploy gate - make -C vcr-kmd check:
   every kernel import against XP SP3's export tables, then tests/run_all.sh.
2. Deploy and measure on the Voodoo 5 6000 in .124, through the agent:
   deploy_box.py install -> safe-reboot.py (activation verdict, PXE hold) and
   the verify -> one v56k_aa_round.py round per clean boot, fed the ICD the
   bench stages from this checkout; beside them, the 3dfx Control Panel for
   settings by hand.
3. Debug - "where did it fail": the flight recorder (live, or out of a kernel
   crash dump), the flushed boot phases, C:\\retrogl.log, vcrctl fbshot --clut.
4. Fix it in the source, pin it with a test, and go round again - the edge up
   the left side closes the loop.

Every label cites the facts it rests on: data/ra-devloop.json, each fact a
file, a line and a verbatim quote. Building the figure checks every quote
against its file (build.verify_quote), refuses a label showing a number that
none of its cited quotes contains as a whole number, and refuses a fact that
no label cites. The phase ordinals ("1 ·" ... "4 ·") are the figure's own
reading order and are not cited.

Node details are written as explicit lines, balanced by hand; the kit still
measures every line and refuses one that does not fit.

    python3 docs/readme/src/build.py --only ra_devloop
    python3 docs/readme/src/render.py ra-devloop
"""

import math
import re

from build import DataError, rows_of, verify_quote
from svgkit import Figure, columns, TYPE

NAME = 'ra-devloop'
DATA = 'ra-devloop'

# Geometry. The phase bands leave a 32-unit gutter on the left (x 32-64) for
# the edge that closes the loop; their nodes sit 16 inside them.
LOOP_X = 48                                # the return edge's vertical run
BAND_X, BAND_W = 64, 904
IN_X, IN_W = 80, 872
COL3 = columns(3, 32, IN_X, IN_W)          # [(80, 268), (380, 268), (680, 272)]
COL2 = columns(2, 32, IN_X, IN_W)          # [(80, 420), (532, 420)]
BAND_TOP, BAND_PAD, BAND_GAP = 40, 16, 24  # label room, bottom padding, gap between bands
ROW_GAP = 24                               # between two rows of nodes in a band
FEED_GAP = 32                              # the builds -> the gate: room for three arrows


# ---------------------------------------------------------------------------
# Facts: every label passes through cite()
# ---------------------------------------------------------------------------

class Facts:
    """The rows of data/ra-devloop.json: checked against their files, cited, all drawn."""

    def __init__(self):
        rows = rows_of(DATA, figure=NAME)
        if not rows:
            raise DataError('%s: no rows for figure %r' % (DATA, NAME))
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
        """`text` (a str or a list of lines), once every fact it cites exists and every
        number in it occurs as a whole number in one of their quotes."""
        shown = ' '.join(text) if isinstance(text, (list, tuple)) else text
        unknown = [i for i in ids if i not in self.rows]
        if unknown:
            raise DataError('label %r cites unknown fact(s) %s' % (shown, ', '.join(unknown)))
        quotes = ' '.join(str(self.rows[i]['quote']) for i in ids)
        for number in sorted(set(re.findall(r'\d+', shown))):
            if not re.search(r'(?<!\d)%s(?!\d)' % number, quotes):
                raise DataError('label %r shows %s, which none of its cited quotes (%s) holds'
                                % (shown, number, ', '.join(ids) or 'none'))
        self.cited.update(ids)
        return list(text) if isinstance(text, (list, tuple)) else text

    def check_all_cited(self):
        unused = sorted(set(self.rows) - self.cited)
        if unused:
            raise DataError('%s holds facts no label cites: %s - cite them or delete them'
                            % (DATA, ', '.join(unused)))


# ---------------------------------------------------------------------------
# Layout helpers
# ---------------------------------------------------------------------------

def _ceil4(v):
    return int(math.ceil(v / 4.0 - 1e-9)) * 4


def need_h(lines):
    """The node height that holds a title and `lines` of detail: Figure.node's own
    arithmetic (title cap top to the last line's descent, plus 16), rounded up to
    the grid - and 4 more, so no row is tight."""
    tsize, dsize = TYPE['node_title'][0], TYPE['node_detail'][0]
    block = 0.72 * tsize + (20 + 18 * (len(lines) - 1) + 0.22 * dsize if lines else 0.22 * tsize)
    return _ceil4(block + 16 + 4)


def band(f, top, bottom, label):
    """A phase band from `top` to `bottom` (the bottom of its last row)."""
    return f.group(BAND_X, top, BAND_W, bottom + BAND_PAD - top, label)


def node(f, x, y, w, h, role, title, lines, align='left'):
    return f.node(x, y, w, h, title, list(lines), role=role, align=align)


# ---------------------------------------------------------------------------
# The figure
# ---------------------------------------------------------------------------

def ra_devloop():
    c = Facts()
    sub = c('Built and gated on Linux, then deployed and measured through the agent on the '
            'Voodoo 5 6000 in .124', 'tc_linux', 'b_what', 'b_host')
    f = Figure(NAME,
               title='The driver loop: build, deploy, measure, debug',
               subtitle=sub,
               desc=sub + '.',      # the notes below follow it as sentences
               source='Source: voodoo-cleanroom (build-stack.sh, build-mesafx-retail.sh, vcr-kmd), '
                      'scripts/fleet/safe-reboot.py, scripts/benchmarks, scripts/3dfx/3dfxctl, '
                      'tests/README.md; every label cites a file, a line and a verbatim quote in '
                      'docs/readme/src/data/ra-devloop.json.')

    # (no 'hardware' key: this loop is software end to end - the round script and the
    # control panel run through the agent or on the box, as safe-reboot.py does)
    leg = f.legend(['icd', 'glide', 'kernel', 'agent', 'neutral'], y=108, kind='node')

    # ---- 1 · build and gate, on the dev host -------------------------------------------
    top1 = _ceil4(leg.y2 + BAND_GAP)
    builds = [
        ('glide', c('build-stack.sh', 'gs_forks'),
         c(['our Glide fork: h5 in C and',
            'in asm, h3, cvg and glide2x;',
            'exports grFoo@N + _grFoo@N'],
           'gs_forks', 'gs_h5c', 'gs_h5asm', 'gs_h3', 'gs_cvg', 'gs_g2', 'gs_abi', 'gs_abi2')),
        ('icd', c('build-mesafx-retail.sh', 'mr_what'),
         c(['our MesaFX ICD; every build',
            'stamps 0.1.N in GL_VERSION',
            'and refuses if it did not'],
           'mr_what', 'mr_bump', 'mr_tag', 'mr_fatal')),
        ('kernel', c('make -C vcr-kmd', 'km_all'),
         c(['our XP kernel-mode pair:',
            'vcrmp.sys + vcrdd.dll, with',
            'vcrctl.exe and vcrprobe.sys'],
           'km_pair', 'km_all', 'tc_kmd')),
    ]
    gate_lines = c(["check_imports.py: every import of the kernel binaries must exist in XP SP3's "
                    'export tables -',
                    "mingw's libntoskrnl.a offers ~700 functions XP lacks - then tests/run_all.sh, "
                    'non-zero on any failure'],
                   'g_imports', 'g_sp3', 'g_700', 'g_check', 'g_runall')
    bh = max(need_h(d) for _, _, d in builds)
    gh = need_h(gate_lines)
    y_b = top1 + BAND_TOP
    y_g = y_b + bh + FEED_GAP
    g1 = band(f, top1, y_g + gh, '1 · ' + c('Build and gate · on the dev host, Linux + mingw gcc 13',
                                            'tc_linux'))
    bn = [node(f, COL3[i][0], y_b, COL3[i][1], bh, r, t, d) for i, (r, t, d) in enumerate(builds)]
    gate = node(f, IN_X, y_g, IN_W, gh, 'neutral',
                c('Pre-deploy gate · make -C vcr-kmd check', 'g_check'), gate_lines, align='center')
    for b in bn:
        f.edge([b.bottom, (b.cx, gate.y)])

    # ---- 2 · deploy and measure, on .124 through the agent ------------------------------
    top2 = g1.y2 + BAND_GAP
    row1 = [
        ('kernel', c('deploy_box.py install', 'd_tool'),
         c(['the kernel pair: preflight -',
            'activation, kernel dumps on,',
            'a rollback package - then',
            'DRVUPDATE ... ALLOW3DFX,',
            'the service key read back'],
           'd_tool', 'd_pre_act', 'd_pre_dump', 'd_pre_rb', 'd_allow', 'd_install')),
        # deploy_box.py runs safe-reboot.py, then verifies: hence "+ verify"
        ('agent', c('safe-reboot.py + verify', 'r_what', 'v_verify'),
         c(["Windows' activation verdict",
            'first, the PXE boot hold',
            'armed - or no reboot; then',
            'Diag phases, vcrctl info and',
            'the ring kept as evidence'],
           'r_what', 'r_first', 'r_act', 'r_pxe', 'r_hold', 'v_verify', 'v_evidence')),
        ('agent', c('v56k_aa_round.py', 'b_what', 'b_host'),
         c(['one AA config per clean boot:',
            'SliAA armed and read back,',
            'timed cells, matched frames,',
            'always disarmed; rows go to',
            'results.csv in the repo'],
           'b_cfg', 'b_arm', 'b_cells', 'b_shots', 'b_disarm', 'b_csv', 'b_results', 'b_tmp')),
    ]
    panel_lines = c(['settings by hand - AA and SLI, vsync, the graphics clock -',
                     'written only where the running stack reads them, each read',
                     'back, with no reboot; the agent puts it on the desktop'],
                    'p_tabs', 'p_vsync', 'p_clock', 'p_what', 'p_readback', 'p_agent', 'p_desktop')
    icd_lines = c(['v56k_bench.py puts this',
                   "checkout's build by the game,",
                   'md5 read back, no downgrade'],
                  'b_cells', 'i_stage', 'i_this', 'i_down')
    r1h = max(need_h(d) for _, _, d in row1)
    r2h = max(need_h(panel_lines), need_h(icd_lines))
    y_r1 = top2 + BAND_TOP
    y_r2 = y_r1 + r1h + ROW_GAP
    g2 = band(f, top2, y_r2 + r2h,
              '2 · ' + c('Deploy and measure · the Voodoo 5 6000 in .124, through the agent '
                         '(TCP 9898)', 'b_what', 'b_host', 'd_port'))
    dn = [node(f, COL3[i][0], y_r1, COL3[i][1], r1h, r, t, d) for i, (r, t, d) in enumerate(row1)]
    pw = COL3[1][0] + COL3[1][1] - IN_X        # under the first two columns
    node(f, IN_X, y_r2, pw, r2h, 'neutral',
         c('3dfx Control Panel · 3dfxctl.exe', 'p_what'), panel_lines)
    icd = node(f, COL3[2][0], y_r2, COL3[2][1], r2h, 'icd', c('Staged ICD', 'i_stage'), icd_lines)
    f.edge([(dn[0].cx, gate.y2), (dn[0].cx, g2.y)])     # the gate, then the box
    f.edge([dn[0].right, dn[1].left])
    f.edge([dn[1].right, dn[2].left])
    f.edge([icd.top, dn[2].bottom])                      # the bench stages it, every cell

    # ---- 3 · debug: where did it fail ------------------------------------------------------
    top3 = g2.y2 + BAND_GAP
    trail = [
        ('kernel', c('Flight recorder · vcrctl log / dump', 'x_log', 'x_dump'),
         c(['128-byte entries in a non-paged ring; after',
            'a bugcheck it is in the kernel dump, and',
            'vcrctl dump or vcrdump.py finds it there'],
           'x_ring', 'x_ring_dump', 'x_dump', 'x_vcrdump')),
        ('kernel', c('Flushed phases · Diag PhaseLog', 'x_phases'),
         c(['boot and mode-set milestones, flushed to',
            'the registry: they survive a hard hang and',
            'a power cycle, read back by REGREAD'],
           'x_phases_what', 'x_phases')),
        ('icd', c('C:\\retrogl.log · the ICD tracer', 'x_rlog_title'),
         c(['opened, flushed and closed on every line,',
            'so it survives a crash: which glide3x.dll',
            'loaded, grSstWinOpen, every failure branch'],
           'x_rlog', 'x_rlog_glide', 'x_rlog_open', 'x_rlog_fail')),
        ('kernel', c('vcrctl fbshot --clut', 'x_fb', 'x_clut'),
         c(['the frame the video processor scans out,',
            'every pixel put through the colour table',
            'the DAC really uses: what the monitor gets'],
           'x_fb', 'x_clut')),
    ]
    th = max(need_h(d) for _, _, d in trail)
    y_t1 = top3 + BAND_TOP
    y_t2 = y_t1 + th + ROW_GAP
    g3 = band(f, top3, y_t2 + th, '3 · ' + c('Debug · where did it fail', 'x_head'))
    for i, (r, t, d) in enumerate(trail):
        node(f, COL2[i % 2][0], y_t1 if i < 2 else y_t2, COL2[i % 2][1], th, r, t, d)
    # The arrows between bands leave through a gap between columns, so none
    # seems to come out of one node: anything in phase 2 can go wrong.
    gap2 = (IN_X + pw + COL3[2][0]) / 2                  # the panel | the staged ICD
    f.edge([(gap2, g2.y2), (gap2, g3.y)])
    mid = (COL2[0][0] + COL2[0][1] + COL2[1][0]) / 2     # between the two debug columns

    # ---- 4 · fix it, pin it, go round again --------------------------------------------------
    fix_lines = c(['the test asserts the fixed value and the old buggy one, and '
                   'tests/run_all.sh must stay green'], 'f_both', 'f_green')
    y_fix = g3.y2 + BAND_GAP
    fix = node(f, BAND_X, y_fix, BAND_W, need_h(fix_lines), 'neutral',
               '4 · ' + c('Fix it in the source, pin it with a test, and go round again',
                          'f_title'),
               fix_lines, align='center')
    f.edge([(mid, g3.y2), (mid, fix.y)])
    # the loop: up the gutter, back into the first build
    f.edge([fix.left, (LOOP_X, fix.cy), (LOOP_X, bn[0].cy), bn[0].left])

    f.note('Phase 1, on the dev host (Linux, mingw gcc 13): build-stack.sh builds our Glide fork '
           '(h5 in C and in asm, h3, cvg and glide2x, every DLL exporting both grFoo@N and '
           '_grFoo@N); build-mesafx-retail.sh builds our MesaFX ICD and stamps each build '
           'number, 0.1.N, into GL_VERSION, refusing a build where the stamp did not go in; '
           'make builds the vcr-kmd kernel pair (vcrmp.sys and vcrdd.dll) with vcrctl.exe and '
           'vcrprobe.sys. All three feed one pre-deploy gate, make -C vcr-kmd check: '
           "check_imports.py requires every import of the kernel binaries to exist in XP SP3's "
           "export tables (mingw's libntoskrnl.a offers about 700 functions XP does not export), "
           'then tests/run_all.sh, which exits non-zero on any failure.')
    f.note('Phase 2, on the Voodoo 5 6000 in .124 through the agent on TCP 9898: deploy_box.py '
           'install checks activation, turns kernel dumps on and requires a rollback package, '
           'then runs DRVUPDATE with the explicit ALLOW3DFX token and reads the service key back; '
           "safe-reboot.py reads Windows' own activation verdict and arms the PXE boot hold, or "
           'does not reboot; after the reboot the Diag phases, vcrctl info and the flight '
           'recorder are saved as evidence. v56k_aa_round.py then runs one AA configuration per '
           'clean boot: Diag SliAA armed and read back, timed cells, matched-frame screenshots, '
           'always disarmed, results to results.csv in the repo; v56k_bench.py stages this '
           "checkout's ICD beside each game, md5 read back, never a downgrade. Beside them, the "
           '3dfx Control Panel (3dfxctl.exe) sets AA and SLI, vsync and the graphics clock by '
           'hand, writing only what the running driver stack reads, reading every write back, '
           'with no reboot; the agent puts it on the desktop.')
    f.note('Phase 3, debug - where did it fail: the flight recorder, 128-byte entries in a '
           'non-paged ring, read live with vcrctl log and after a bugcheck out of the kernel dump '
           'with vcrctl dump or vcrdump.py; the boot and mode-set phases, flushed to the registry '
           "so they survive a hard hang and a power cycle; C:\\retrogl.log, the ICD's tracer, "
           'opened, flushed and closed on every line; and vcrctl fbshot --clut, the scanned-out '
           'frame put through the colour table the DAC uses.')
    f.note('Phase 4: fix it in the source and pin it with a test that asserts both the fixed '
           'value and the old buggy one, keep tests/run_all.sh green, and go round again - the '
           'arrow returns to the build.')
    c.check_all_cited()
    return f


FIGURES = [ra_devloop]
