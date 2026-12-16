"""ra-frame: how a frame reaches the monitor on the Voodoo 5 6000 (the clean-room lane).

One figure for the README's "How a frame reaches the monitor" section, in three
bands, top to bottom:

* User mode, three ways in: OpenGL games through our MesaFX ICD (Mesa does the
  transform, clipping and lighting on the CPU, GL state goes to Glide only when
  it changes, triangles in batches, grBufferSwap ends the frame) into our h5
  Glide; the Dark Engine's DirectX 6 (System Shock 2, Thief Gold) through
  ddglide into the same Glide; Direct3D games through the DirectX runtime.
* Kernel mode, vcr-kmd: vcrdd.dll answers Glide's HWCEXT escapes and carries the
  DirectDraw and Direct3D HALs, which write the chip's PCI FIFO on one chip;
  vcrmp.sys sets the modes inside the monitor's EDID ranges, programs SLI/AA and
  the board clock. Glide's command FIFO goes past the kernel, straight to the
  chips.
* The board: the master takes the command stream, the slaves snoop its writes,
  each chip draws its own bands (SLI) or samples (AA), and the video units scan
  out each chip's lines and sum the samples - digitally within a pair, in analog
  between the pairs - for the CRT.

Every label cites the facts it rests on: data/ra-frame.json, each fact a file,
a line and a verbatim quote in this repository. The build checks every quote
(build.verify_quote), refuses a label showing a number that is not a number of
its cited quotes, and refuses a fact that no label cites.

    python3 docs/readme/src/build.py --only ra_frame
    python3 docs/readme/src/render.py ra-frame
"""

import math
import re

from build import DataError, rows_of, verify_quote
from svgkit import TYPE, Figure, columns

DATA = 'ra-frame'

BAND_X, BAND_W = 32, 936
IN_X, IN_W = 48, 904
COLS = columns(3, 32, IN_X, IN_W)            # [(48, 280), (360, 280), (672, 280)]
PAIR_W = COLS[1][0] + COLS[1][1] - IN_X      # lanes 1 and 2 together: 592
BAND_TOP, BAND_PAD, BAND_GAP = 40, 16, 40    # the gap between bands carries the elbows
ROW_GAP = 32

_NUM = re.compile(r'\d+')


class Facts:
    """The rows of data/ra-frame.json: checked, cited, all drawn."""

    def __init__(self):
        self.rows = {}
        for row in rows_of(DATA, figure=DATA):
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
        number in it is a number of one of their quotes."""
        shown = ' '.join(text) if isinstance(text, (list, tuple)) else text
        allowed = set()
        for i in ids:
            if i not in self.rows:
                raise DataError('label %r cites unknown fact %s' % (shown, i))
            allowed.update(_NUM.findall(str(self.rows[i]['quote'])))
            self.cited.add(i)
        for n in _NUM.findall(shown):
            if n not in allowed:
                raise DataError('label %r shows %s, which is not a number of its cited quotes '
                                '(%s)' % (shown, n, ', '.join(ids) or 'none'))
        return list(text) if isinstance(text, (list, tuple)) else text

    def check_all_cited(self):
        unused = sorted(set(self.rows) - self.cited)
        if unused:
            raise DataError('%s holds facts no label cites: %s' % (DATA, ', '.join(unused)))


def _ceil4(v):
    return int(math.ceil(v / 4.0 - 1e-9)) * 4


def need_h(lines):
    """A node's height for a title and `lines` of detail (as r3_tests and ra_tests)."""
    tsize, dsize = TYPE['node_title'][0], TYPE['node_detail'][0]
    block = 0.72 * tsize + 20 + 18 * (len(lines) - 1) + 0.22 * dsize
    return _ceil4(block + 16 + 4)


def pad(rows):
    """Pad every detail list of a row to the row's longest, so its titles share a baseline."""
    n = max(len(d) for _, d in rows)
    return [(t, list(d) + [''] * (n - len(d))) for t, d in rows]


def ra_frame():
    c = Facts()
    f = Figure(
        'ra-frame',
        title='How a frame reaches the monitor',
        subtitle=c('The clean-room lane on the Voodoo 5 6000: three ways in, our kernel pair, '
                   'four chips, one picture', 'card', 'ics307'),
        source='Sources: voodoo-cleanroom/README.md (the frame sequence), vcr-kmd/README.md, '
               'vcr-kmd/evidence/perf_1205/reports/sli.md, ddglide/README.md and '
               'docs/research/doom3-v5/; a file, line and quote per label in '
               'docs/readme/src/data/ra-frame.json.')

    leg = f.legend([('neutral', 'Games and Windows'), ('icd', 'Our OpenGL ICD'),
                    ('glide', 'Our Glide, and ddglide'), ('kernel', 'Our kernel driver, vcr-kmd'),
                    ('hardware', 'The board and the monitor')], y=108, kind='node')

    # ---- band 1: user mode, three ways in -----------------------------------------------
    games = pad([
        (c('OpenGL games', 'gl_system_games'),
         c(['Counter-Strike 1.6, UT99: the',
            'system opengl32.dll; Quake II',
            'and III load our ICD by name'], 'gl_system_games', 'gl_byname')),
        (c('The Dark Engine', 'dark_engine'),
         c(['System Shock 2 and Thief Gold:',
            'DirectX 6 calls'], 'dark_engine', 'thief')),
        (c('Direct3D games', 'd3d_runtime'),
         c(['through the DirectX runtime'], 'd3d_runtime')),
    ])
    userm = pad([
        (c('MesaFX ICD', 'tnl_cpu'),
         c(['transform, clip and light on the',
            'CPU; GL state to Glide only on',
            'change; triangles in batches;',
            'grBufferSwap ends the frame'],
           'tnl_cpu', 'tnl_steps', 'state_shadow', 'batched', 'swap')),
        (c('ddglide', 'ddglide_dll'),
         c(['a ddraw.dll beside the game: its',
            'DirectX 6 calls become Glide 3',
            'calls, with no Mesa in the path'], 'ddglide_dll', 'dark_engine', 'ddglide_glide')),
        (c('DirectX runtime', 'd3d_runtime'),
         c(["Microsoft's: it calls the",
            'DirectDraw and Direct3D HALs',
            'in our display driver'], 'd3d_runtime', 'vcrdd_role')),
    ])
    glide = (c('h5 Glide 3', 'h5_glide'),
             c(['asks the display driver, through HWCEXT escapes, for the card and',
                'its memory mapped into the game, then writes its own command FIFO'],
               'hwcext', 'cmdfifo'))

    h_a, h_b, h_c = need_h(games[0][1]), need_h(userm[0][1]), need_h(glide[1])
    top1 = _ceil4(leg.y2 + 24)
    y_a = top1 + BAND_TOP
    y_b = y_a + h_a + ROW_GAP
    y_c = y_b + h_b + ROW_GAP
    g1 = f.group(BAND_X, top1, BAND_W, y_c + h_c + BAND_PAD - top1,
                 'User mode · three ways in')
    na = [f.node(x, y_a, w, h_a, t, d, role='neutral') for (x, w), (t, d) in zip(COLS, games)]
    nb = [f.node(x, y_b, w, h_b, t, d, role=r)
          for (x, w), (t, d), r in zip(COLS, userm, ('icd', 'glide', 'neutral'))]
    ng = f.node(IN_X, y_c, PAIR_W, h_c, glide[0], glide[1], role='glide')
    for a, b in zip(na, nb):
        f.edge([a.bottom, b.top])
    for b in nb[:2]:
        f.edge([b.bottom, (b.cx, ng.y)])

    # ---- band 2: kernel mode, vcr-kmd ------------------------------------------------------
    kern = pad([
        (c('vcrdd.dll', 'vcrdd_role'),
         c(["answers Glide's escapes; its",
            'DirectDraw and Direct3D HALs',
            'write the PCI FIFO, on one chip'], 'vcrdd_role', 'pci_fifo', 'd3d_one_chip')),
        (c('vcrmp.sys', 'edid'),
         c(['modes inside the monitor’s',
            'EDID ranges; SLI and AA on all',
            'four chips; the board clock'], 'edid', 'kernel_sliaa', 'ics307')),
    ])
    h_k = need_h(kern[0][1])
    top2 = g1.y2 + BAND_GAP
    y_k = top2 + BAND_TOP
    f.group(BAND_X, top2, BAND_W, y_k + h_k + BAND_PAD - top2, 'Kernel mode · vcr-kmd')
    nk = [f.node(x, y_k, w, h_k, t, d, role='kernel')
          for (x, w), (t, d) in zip(COLS[1:], kern)]
    gap12 = g1.y2 + BAND_GAP / 2
    esc_x = nk[0].x + 0.3 * nk[0].w
    f.edge([(esc_x, ng.y2), (esc_x, nk[0].y)], label=c('HWCEXT escapes', 'hwcext'),
           label_at=(esc_x, gap12))
    rt_x = nk[0].x + 0.8 * nk[0].w
    f.edge([nb[2].bottom, (nb[2].cx, gap12), (rt_x, gap12), (rt_x, nk[0].y)])
    f.edge([nk[0].right, nk[1].left])

    # ---- band 3: the board -------------------------------------------------------------------
    board = pad([
        (c('Chip 0, the master', 'snoop'),
         c(['the command stream comes in',
            'here, and every chip runs the',
            'same commands'], 'snoop', 'fifo_packets')),
        (c('Chips 1 to 3', 'snoop', 'band_owner'),
         c(["they snoop the master's writes;",
            'in SLI each draws its own bands',
            'of lines, with AA its own sample',
            'offset (all four, at 4x and 8x)'],
           'snoop', 'band_owner', 'aa_offsets', 'aa_4x', 'aa_8x')),
        (c('Video out', 'scanout_own'),
         c(['each chip scans out its own',
            'lines; AA samples are summed',
            'and divided: digital in a pair,',
            'analog between the pairs'], 'scanout_own', 'aa_sum', 'aa_4x')),
    ])
    h_h = need_h(board[0][1])
    mon = (c('The monitor', 'crt'), c(['a Sony CPD-G200 CRT on .124'], 'crt'))
    h_m = need_h(mon[1])
    top3 = _ceil4(top2 + BAND_TOP + h_k + BAND_PAD + BAND_GAP)
    y_h = top3 + BAND_TOP
    y_m = y_h + h_h + ROW_GAP
    f.group(BAND_X, top3, BAND_W, y_m + h_m + BAND_PAD - top3,
            c('Voodoo 5 6000', 'card'))
    nh = [f.node(x, y_h, w, h_h, t, d, role='hardware') for (x, w), (t, d) in zip(COLS, board)]
    nm = f.node(COLS[2][0], y_m, COLS[2][1], h_m, mon[0], mon[1], role='hardware')
    # Glide's FIFO goes past the kernel band (no node in lane 1, right of its label). The
    # Direct3D HAL's own FIFO writes are in vcrdd's node text, not a second arrow, so no two
    # edges cross.
    gap23 = top3 - BAND_GAP / 2
    fifo_x = nh[0].x + 0.85 * nh[0].w
    f.edge([(fifo_x, ng.y2), (fifo_x, nh[0].y)],
           label=c('its command FIFO, straight to the chips', 'cmdfifo', 'fifo_packets'),
           label_at=(fifo_x, gap23))
    f.edge([nk[1].bottom, nh[2].top],
           label=c('modes, SLI and AA, the clock', 'edid', 'kernel_sliaa', 'ics307'),
           label_at=(nh[2].cx, gap23))
    f.edge([nh[0].right, nh[1].left])
    f.edge([nh[1].right, nh[2].left])
    f.edge([nh[2].bottom, nm.top])

    # ---- the screen-reader description ------------------------------------------------------
    f.note(c('User mode, three ways in. OpenGL games - Counter-Strike 1.6 and UT99 through the '
             'system opengl32.dll, Quake II and Quake III loading our ICD by name - reach the '
             'MesaFX ICD, which transforms, clips and lights every vertex on the CPU, sends GL '
             'state to Glide only when it changes, hands Glide batches of triangles and ends '
             'each frame with grBufferSwap. The Dark Engine (System Shock 2, Thief Gold) speaks '
             'DirectX 6 to ddglide, a ddraw.dll that turns those calls into Glide 3 calls with '
             'no Mesa in the path. Both reach our h5 Glide 3, which asks the display driver '
             'through HWCEXT escapes for the card and its memory mapped into the game, then '
             'writes its own command FIFO straight to the chips.',
             'gl_system_games', 'gl_byname', 'tnl_cpu', 'state_shadow', 'batched', 'swap',
             'dark_engine', 'thief', 'ddglide_dll', 'ddglide_glide', 'hwcext', 'cmdfifo'))
    f.note(c('Direct3D games go through the DirectX runtime to vcrdd.dll, whose DirectDraw and '
             'Direct3D HALs write the chip’s PCI FIFO themselves, on one chip. vcrmp.sys, '
             'the miniport, sets the modes inside the ranges the monitor’s EDID declares, '
             'programs SLI and AA on all four chips, and sets the board clock.',
             'd3d_runtime', 'vcrdd_role', 'pci_fifo', 'd3d_one_chip', 'edid', 'kernel_sliaa',
             'ics307'))
    f.note(c('On the board, the command stream enters chip 0, the master, and chips 1 to 3 '
             'snoop its writes, so every chip runs the same commands. In SLI each chip draws, '
             'and scans out, only its own bands of lines; with anti-aliasing each draws its '
             'samples at its own offset, all four at 4x and 8x, and the video units sum each '
             'pixel’s samples and divide - over the digital AA bus within each pair of '
             'chips, and in analog between the pairs - for the CRT, a Sony CPD-G200 on .124.',
             'snoop', 'fifo_packets', 'band_owner', 'scanout_own', 'aa_offsets', 'aa_8x',
             'aa_sum', 'aa_4x', 'crt'))
    c.check_all_cited()
    return f


FIGURES = [ra_frame]
# No charts, so no table twins.
