"""ra-board: the Voodoo 5 6000 board as vcr-kmd programs it on box .124.

Top half, the board: the host's AGP slot feeds a HiNT HB1 PCI-PCI bridge,
whose GPIO pins (config dword 0xC4) program an ICS307 clock synthesizer that
clocks the four VSA-100 chips for analog SLI. The four chips sit on the
bridge's bus 3 - chip 0 the master, chips 1-3 slaves that snoop the master's
memory windows, so one command stream reaches all four - each with 64 MB.
Every chip scans out its own share and the picture leaves through the VGA
connector to the CRT.

Bottom half, the setting: what each SSTH3_SLI_AA_CONFIGURATION value Glide
sends asks of each chip - the SLI bands of cfg 5, the paired samples of cfg 6,
and the one- and two-sample-per-chip AA of cfg 7 and 8, with the AA bus
arrows (chip 1 into chip 0, chip 3 into chip 2) where the samples are added.
The matrix's columns sit under the chips they describe.

Every fact drawn here is a row of data/ra-board.json (file, line, verbatim
quote); the figure refuses to build when a quote is no longer at its line.
"""

from build import DataError, rows_of, verify_quote
from svgkit import Figure, TYPE

# Columns: the left one holds the host, the band inset and the monitor; the board
# group takes the rest. The chips' x positions are reused by the settings matrix,
# so each column of the matrix sits under the chip it describes.
LEFT_X, LEFT_W = 32, 168
BOARD_X = 224
BOARD_R = 968
IN_X, IN_R = BOARD_X + 16, BOARD_R - 16          # the board group's inner edges
CHIP_W, CHIP_STEP = 156, 180
CHIP_X = [IN_X + 8 + i * CHIP_STEP for i in range(4)]    # 248, 428, 608, 788

SET_X, SET_W = LEFT_X + 16, 168                   # the settings group's label column
TEXT_W = BOARD_R - 16 - SET_X                     # its full inner width, for the notes
ROW_H, ROW_GAP = 52, 12                           # the settings matrix


def _facts():
    rows = rows_of('ra-board')
    bad = [r['id'] for r in rows if not verify_quote(r)]
    if bad:
        raise DataError('ra-board: these quotes are no longer at their lines - re-read the '
                        'source and update the figure and data/ra-board.json: %s'
                        % ', '.join(bad))
    return {r['id']: r for r in rows}


def ra_board():
    facts = _facts()
    used = set()

    def need(*ids):
        missing = [i for i in ids if i not in facts]
        if missing:
            raise DataError('ra-board: no data row for %s' % ', '.join(missing))
        used.update(ids)

    f = Figure('ra-board',
               title='Inside the Voodoo 5 6000',
               subtitle='One bridge, one clock, four VSA-100 chips: how SLI and AA split a frame '
                        'on .124',
               source='Sources: vcr-kmd (README, vcr_ics307.h, vcr_sli.h, vcrmp_sli.c, '
                      'perf_1205/reports/sli.md), voodoo-cleanroom/README.md §6.3, research notes '
                      'r04 and r08, docs/v56k-benchmark-plan.md - state of 2026-12-16; every fact '
                      'with its line in docs/readme/src/data/ra-board.json.',
               desc='The Voodoo 5 6000 board in box .124 as our kernel driver vcr-kmd programs it, '
                    'and what each SLI/AA setting asks of its four chips.')

    # ---- the board (its group is drawn once its height is known) -------------------
    top = 108
    b1 = top + 40                                  # bridge and clock row

    need('bridge_hb1', 'bridge_ppb', 'bridge_id', 'gpio_reg', 'slaves_fn', 'behind_bridge',
         'routed_by_bridge')
    bridge = f.node(IN_X, b1, 320, 72, 'HiNT HB1 PCI-PCI bridge',
                    ['3388:0021 on PCI bus 2', 'the chips sit on its bus 3'], role='hardware')
    need('ics_role', 'ics_target', 'ics_enable')
    ics = f.node(IN_R - 272, b1, 272, 72, 'ICS307-style clock',
                 ['clocks the chips for analog SLI', "master's pixel clock ÷ 4"], role='hardware')
    f.edge([bridge.right, ics.left], label='GPIO 0xC4')

    need('box')
    host = f.node(LEFT_X, b1, LEFT_W, 72, 'Host PC (.124)', ['AGP slot', 'Windows XP SP3'],
                  role='neutral')
    f.edge([host.right, bridge.left])

    # the four chips, in a group the bus and the clock both feed
    need('chip_mem', 'chip0_mem', 'master_fn0', 'one_stream', 'snoop',
         'fifo_copy', 'own_fifo')
    cg_y = bridge.y2 + 48
    chips_g = f.group(IN_X, cg_y, IN_R - IN_X, 40 + ROW_H + 16,
                      "Four VSA-100 chips · the slaves snoop the master's writes")
    chips = []
    for i, x in enumerate(CHIP_X):
        chips.append(f.node(x, cg_y + 40, CHIP_W, ROW_H, 'VSA-100 #%d' % i,
                            'master · 64 MB' if i == 0 else 'slave · 64 MB', role='hardware'))
    # the bus drops right of the group's label, the clock at its own centre
    pci_x = bridge.x2 - 32
    f.edge([bridge.port('bottom', (pci_x - bridge.x) / bridge.w), (pci_x, chips_g.y)],
           label='PCI bus 3')
    f.edge([ics.bottom, (ics.cx, chips_g.y)], dashed=True, label='SLI only')

    # video out
    need('own_vp', 'scanout', 'aa_sum', 'slave_dac', 'slave_pll', 'ramdac', 'open_q',
         'dac_merge')
    vo_y = chips_g.y2 + 40
    vout = f.node(IN_X, vo_y, IN_R - IN_X, 88, 'Video out to the VGA connector',
                  ['SLI: each chip scans out only its own lines · AA: chips 1 and 3 stream to 0 '
                   'and 2',
                   "slave RAMDACs powered down; slave video PLLs lock to the master's sync clock",
                   "open question: how the slaves' lines reach the connector with their RAMDACs "
                   'off'],
                  role='hardware')
    for c in chips:
        f.edge([c.bottom, (c.cx, vout.y)])

    need('monitor', 'monitor_edid', 'monitor_now')
    crt = f.node(LEFT_X, vout.cy - 36, LEFT_W, 72, 'CRT monitor',
                 ['Sony CPD-G200', 'EDID over DDC'], role='hardware')
    f.edge([vout.left, crt.right])

    board = f.group(BOARD_X, top, BOARD_R - BOARD_X, vout.y2 + 16 - top,
                    'Voodoo 5 6000 · Strange God AGP reproduction')

    # the SLI bands of one frame in cfg 5, beside the chips that draw them
    need('band_owner', 'band_store')
    gl_size, gl_weight = TYPE['group_label']
    band_h, band_gap = 32, 4
    bands_top = crt.y - 20 - (4 * band_h + 3 * band_gap)
    f.text(LEFT_X, bands_top - 12, 'One frame in cfg 5', size=gl_size, weight=gl_weight,
           ink='group', upper=True, letter_spacing=1.2)
    for i in range(4):
        f.node(LEFT_X, bands_top + i * (band_h + band_gap), LEFT_W, band_h,
               'band %d: chip %d' % (i, i), role='hardware', align='center')

    # ---- the setting --------------------------------------------------------------
    need('cfg_glide', 'cfg_request', 'kmd_request', 'kmd_clock')
    sy = board.y2 + 32
    hy = sy + 56
    f.text(SET_X, hy, 'Setting', size=gl_size, weight=gl_weight, ink='group', upper=True,
           letter_spacing=1.2)
    for i, x in enumerate(CHIP_X):
        f.text(x, hy, 'Chip %d' % i, size=gl_size, weight=gl_weight, ink='group', upper=True,
               letter_spacing=1.2)
    ry = hy + 16

    need('cfg5', 'cfg6', 'cfg7', 'cfg8', 'band_owner', 'aa_6_samples', 'aa_6_merge',
         'aa_7_frame', 'aa_7_merge', 'aa_8_merge', 'units_div', 'units_cmp', 'mux_6',
         'mux_7', 'mux_8', 'analog_sli')
    settings = [
        ('cfg 5', '4-way SLI, no AA',
         [('1 sample', 'bands 0, 4, 8'), ('1 sample', 'bands 1, 5, 9'),
          ('1 sample', 'bands 2, 6, 10'), ('1 sample', 'bands 3, 7, 11')], False),
        ('cfg 6', '2x AA, 2-way SLI',
         [('sample A', 'even bands · ÷ 2'), ('sample B', 'even bands'),
          ('sample A', 'odd bands · ÷ 2'), ('sample B', 'odd bands')], True),
        ('cfg 7', '4x AA, no SLI',
         [('sample 1', 'every line · ÷ 4'), ('sample 2', 'every line'),
          ('sample 3', 'every line · ÷ 4'), ('sample 4', 'every line')], True),
        ('cfg 8', '8x AA, no SLI',
         [('samples 1, 2', 'every line · ÷ 8'), ('samples 3, 4', 'every line'),
          ('samples 5, 6', 'every line · ÷ 8'), ('samples 7, 8', 'every line')], True),
    ]
    y = ry
    for name, what, cells, aa in settings:
        f.node(SET_X, y, SET_W, ROW_H, name, what, role='glide')
        row = [f.node(x, y, CHIP_W, ROW_H, t, d, role='hardware')
               for x, (t, d) in zip(CHIP_X, cells)]
        if aa:
            f.edge([row[1].left, row[0].right])
            f.edge([row[3].left, row[2].right])
        y += ROW_H + ROW_GAP
    rows_bottom = y - ROW_GAP

    need('band_range', 'band_640', 'band_1024', 'aa_samples')
    nb = f.textblock(SET_X, rows_bottom + 28,
                     '← a chip streams its pixels over the digital AA bus to its partner, which '
                     'adds them to its own and divides (÷). In cfg 7 and 8 the halves held by chips '
                     '0 and 2 are then summed in analog; in cfg 6 the two pairs take alternate bands. A '
                     "band is a power-of-two run of lines: Glide's are 8 lines at 640x480 and 32 at "
                     '1024x768.',
                     width=TEXT_W, ink='secondary')
    need('v_kmd4', 'v_cfg5', 'v_cfg5_range', 'v_aa_date', 'v_aa_stack', 'v_aa6', 'v_aa7', 'v_aa8')
    vb = f.textblock(SET_X, nb.y2 + 22,
                     'All four ran on .124 on the all-ours stack (our ICD + our Glide + vcr-kmd): '
                     'cfg 5 in Quake II from 640x480 to 1600x1200 (2026-09-26); 2x, 4x and 8x in '
                     'Quake II at 1280x960x32 with the user watching (2026-09-30).',
                     width=TEXT_W, ink='secondary')
    f.group(LEFT_X, sy, BOARD_R - LEFT_X, _ceil4(vb.y2 + 16 - sy),
            'SSTH3_SLI_AA_CONFIGURATION: Glide asks, vcr-kmd programs')

    f.note('The board: the host PC\'s AGP slot feeds a HiNT HB1 PCI-PCI bridge (3388:0021, PCI bus '
           '2). Its GPIO pins, config register 0xC4, program an ICS307-style clock synthesizer that '
           "clocks the four VSA-100 chips for analog SLI, set to the master's pixel clock divided "
           'by 4 at every SLI enable. The four chips sit on the bridge\'s bus 3: chip 0 is the '
           'master and chips 1 to 3 are slaves, each with 64 MB. Glide writes one command stream '
           "through the master; the slaves snoop the master's memory windows, so all four chips "
           'run a copy.')
    f.note('An inset beside the chips shows one frame in cfg 5 as horizontal bands: band 0 drawn '
           'by chip 0, band 1 by chip 1, band 2 by chip 2, band 3 by chip 3, and so on round the '
           'four chips.')
    f.note('Video out: in SLI every chip scans out only its own lines; in AA chips 1 and 3 stream '
           'their pixels to chips 0 and 2 over the digital AA bus. The slaves\' RAMDACs are '
           "powered down and their video PLLs lock to the master's sync clock; how the slaves' "
           'lines then reach the VGA connector is not documented in our sources. The monitor is a '
           'Sony CPD-G200 CRT whose EDID the driver reads over DDC.')
    f.note('The setting: Glide reads SSTH3_SLI_AA_CONFIGURATION and sends SLI_AA_REQUEST; vcr-kmd '
           'programs all four chips and the clock. cfg 5 is 4-way SLI with no AA: chip c draws '
           'bands c, c+4, c+8 and so on, one sample. cfg 6 is 2x AA with 2-way SLI: chips 0 and 1 '
           'draw the even bands, chips 2 and 3 the odd ones, chips 0 and 2 sample A, chips 1 and 3 '
           'sample B; chip 1 streams to chip 0 and chip 3 to chip 2, which divide by 2. cfg 7 is '
           '4x AA with no SLI: every chip draws every line, one sample each; chips 0 and 2 add '
           'their partner\'s sample and divide by 4, and the two halves are summed in analog. '
           'cfg 8 is 8x AA with no SLI: every chip draws every line, two samples each, divided by '
           '8. All four ran on .124 on our ICD, our Glide and vcr-kmd: cfg 5 in Quake II from '
           '640x480 to 1600x1200, and 2x, 4x and 8x AA in Quake II at 1280x960x32 with the user '
           'watching on 2026-09-30.')
    unused = sorted(set(facts) - used)
    if unused:
        raise DataError('ra-board: data/ra-board.json rows the figure no longer draws: %s'
                        % ', '.join(unused))
    return f


def _ceil4(v):
    return int(-(-v // 4) * 4)


FIGURES = [ra_board]
