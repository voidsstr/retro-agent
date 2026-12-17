"""ra-stack: the clean-room driver stack on the Voodoo 5 6000 (box .124).

Every route from a game to the card, left to right through the user-mode
layers and then down through our XP kernel driver pair to the board and the
monitor:

  OpenGL      game -> opengl32.dll -> our MesaFX ICD (retroicd.dll), or the
              game names retrogl.dll itself -> our h5 Glide
  Glide       Glide 2 through AmigaMerlin's GlideXP glide2x.dll, Glide 3
              straight in -> our h5 Glide
  Dark Engine System Shock 2 / Thief -> our ddglide ddraw.dll -> our h5 Glide
  Direct3D    the DirectX runtime -> our display driver's HALs

Glide talks to the display driver only through HWCEXT escapes and then writes
its own command FIFO straight to the mapped chips; the miniport sets modes,
SLI/AA and the board clock. AmigaMerlin 3.1's own binaries stay on the box and
swap in for any of our layers (dashed amber).

Every fact drawn here is a row of data/ra-stack.json (file, line, verbatim
quote); the figure refuses to build when a quote is no longer at its line.
"""

from build import DataError, rows_of, verify_quote
from svgkit import Figure, TYPE

# Columns (x, width): games | runtimes and wrappers | ours | AmigaMerlin.
C1 = (32, 216)
C2 = (280, 196)
C3 = (508, 224)
C4 = (768, 200)
GUTTER_X = 750          # the channel between C3 and C4: Glide's own path to the board
C3_RIGHT = C3[0] + C3[1]

ROW_H = 52
GAP_IN = 12             # between rows of one API family
GAP_ICD = 40            # OpenGL family to Glide family: room for the "Glide 3 API" label
GAP_FAMILY = 28         # Glide family to Direct3D
KERNEL_GAP = 32         # user-mode rows to the kernel band
BOARD_GAP = 40          # kernel band to the board: room for the miniport edge's label


def _facts():
    rows = rows_of('ra-stack')
    bad = [r['id'] for r in rows if not verify_quote(r)]
    if bad:
        raise DataError('ra-stack: these quotes are no longer at their lines - re-read the '
                        'source and update the figure and data/ra-stack.json: %s'
                        % ', '.join(bad))
    return {r['id']: r for r in rows}


def _at(box, side, y=None, x=None):
    """The anchor on `side` of `box` at absolute y (left/right) or x (top/bottom)."""
    if side in ('left', 'right'):
        return box.port(side, (y - box.y) / box.h)
    return box.port(side, (x - box.x) / box.w)


def ra_stack():
    facts = _facts()

    def need(*ids):
        missing = [i for i in ids if i not in facts]
        if missing:
            raise DataError('ra-stack: no data row for %s' % ', '.join(missing))

    f = Figure('ra-stack',
               title='The clean-room stack on the Voodoo 5 6000',
               subtitle='Every route from a game to the card on .124: our ICD, our h5 Glide '
                        'and our XP kernel driver pair',
               source='Sources: voodoo-cleanroom/README.md, vcr-kmd/README.md, '
                      'ddglide/README.md, docs/v56k-benchmark-plan.md - state of 2026-12-16; '
                      'every fact with its line in docs/readme/src/data/ra-stack.json.',
               desc='The clean-room driver stack on the Voodoo 5 6000 in box .124, every route '
                    'from a game to the monitor.')

    # ---- legend ------------------------------------------------------------
    leg = f.legend([('neutral', 'Games and Windows'), ('icd', 'Our OpenGL ICD'),
                    ('glide', 'Glide'), ('kernel', 'Our kernel driver'),
                    ('vendor', 'AmigaMerlin 3.1'), ('hardware', 'Hardware')],
                   y=108, kind='node')

    # ---- column headers ------------------------------------------------------
    hy = leg.y2 + 32
    size, weight = TYPE['group_label']
    for (x, _), label in ((C1, 'Games'), (C2, 'Runtimes and wrappers'),
                          (C3, 'Our user-mode drivers'), (C4, 'AmigaMerlin 3.1 (A/B)')):
        f.text(x, hy, label, size=size, weight=weight, ink='group', upper=True,
               letter_spacing=1.2)

    # ---- rows ------------------------------------------------------------------
    y = hy + 16
    rows = {}
    for key, gap in (('A', 0), ('B', GAP_IN), ('C', GAP_ICD), ('D', GAP_IN),
                     ('E', GAP_IN), ('F', GAP_FAMILY)):
        y += gap
        rows[key] = y
        y += ROW_H
    users_bottom = y

    def cy(key):
        return rows[key] + ROW_H / 2

    def n1(col, key, title, detail, role):
        x, w = col
        return f.node(x, rows[key], w, ROW_H, title, detail, role=role)

    # games
    need('gl_system_games', 'doom3_system_icd', 'gl_byname', 'glide2_games', 'glide3_games',
         'glide3_runs', 'ddglide', 'thief', 'd3d_one_chip')
    g_gl = n1(C1, 'A', 'OpenGL games', 'CS 1.6 · UT99 · DOOM 3', 'neutral')
    g_gln = n1(C1, 'B', 'OpenGL, by name', 'Quake II · Quake III', 'neutral')
    g_g2 = n1(C1, 'C', 'Glide 2 games', 'UT99 · Unreal · Deus Ex', 'neutral')
    g_g3 = n1(C1, 'D', 'Glide 3 games', 'Turok 2', 'neutral')
    g_dark = n1(C1, 'E', 'Dark Engine', 'System Shock 2 · Thief', 'neutral')
    g_d3d = n1(C1, 'F', 'Direct3D games', 'on our HAL, one chip', 'neutral')

    # runtimes and wrappers
    need('gl_system_icd', 'card_now', 'glidexp', 'ddglide_glide', 'real_ddraw', 'd3d_runtime')
    ogl32 = n1(C2, 'A', 'opengl32.dll', 'Microsoft, XP SP3', 'neutral')
    g2x = n1(C2, 'C', 'glide2x.dll', 'AmigaMerlin GlideXP', 'vendor')
    ddg = n1(C2, 'E', 'ddglide', 'ours: DX6 to Glide 3', 'glide')
    dxrt = n1(C2, 'F', 'DirectX runtime', 'system ddraw + D3D', 'neutral')

    # ours, user mode
    need('icd_mesafx', 'icd_version', 'icd_deploy', 'icd_gamelocal', 'icd_doom3', 'icd_to_glide', 'glide_h5',
         'glide_sli_aa', 'glide_gpl', 'gl_registry', 'fifo', 'glide_lfb')
    x3, w3 = C3
    icd = f.node(x3, rows['A'], w3, rows['B'] + ROW_H - rows['A'], 'OpenGL ICD',
                 ['MesaFX, T&L on the CPU', 'runs the stock DOOM 3',
                  'retroicd.dll: 0.1.97', 'retrogl.dll: per run'],
                 role='icd')
    glide = f.node(x3, rows['C'], w3, rows['E'] + ROW_H - rows['C'], 'h5 Glide 3',
                   ['glide3x.dll · Glide GPL', '4-chip SLI · 2x, 4x, 8x AA',
                    'its own command FIFO'], role='glide')

    # AmigaMerlin, kept on the box
    need('am_package', 'am_icd', 'ab_glide', 'ab_kernel')
    x4, w4 = C4
    am_icd = f.node(x4, _snap(icd.cy - 42), w4, 84, '3dfxOGL.dll',
                    ["AmigaMerlin's ICD", 'a registry value away'], role='vendor')
    am_glide = f.node(x4, _snap(glide.cy - 36), w4, 72, 'glide3x.dll',
                      ["AmigaMerlin's Glide"], role='vendor')

    # ---- edges, user mode ----------------------------------------------------
    f.edge([g_gl.right, ogl32.left])
    f.edge([ogl32.right, _at(icd, 'left', cy('A'))])
    f.edge([g_gln.right, _at(icd, 'left', cy('B'))], label='retrogl.dll, by name')
    f.edge([g_g2.right, g2x.left])
    f.edge([g2x.right, _at(glide, 'left', cy('C'))])
    f.edge([g_g3.right, _at(glide, 'left', cy('D'))], label='Glide 3')
    f.edge([g_dark.right, ddg.left])
    f.edge([ddg.right, _at(glide, 'left', cy('E'))])
    f.edge([g_d3d.right, dxrt.left])
    f.edge([icd.bottom, glide.top], label='Glide 3 API')
    f.edge([am_icd.left, _at(icd, 'right', am_icd.cy)], dashed=True, color='vendor',
           arrow='both')
    f.edge([am_glide.left, _at(glide, 'right', am_glide.cy)], dashed=True, color='vendor',
           arrow='both')

    # ---- kernel band -----------------------------------------------------------
    need('kmd_xp', 'kmd_replaces', 'vcrdd', 'vcrdd_2d', 'vcrdd_ddraw', 'vcrdd_d3d', 'vcrmp',
         'vcrmp_sli', 'vcrmp_edid', 'vcrmp_clock', 'hwcext', 'glide_mapping', 'ioctl')
    # The pair spans the runtimes and our columns; AmigaMerlin's kernel driver sits left
    # of it, under the games, in a group of its own so it does not read as a game; its
    # A/B line crosses nothing, and the gutter right of the pair stays free for Glide's
    # own path to the board.
    ky = users_bottom + KERNEL_GAP
    kh = 40 + 108 + 16
    f.group(C2[0], ky, C3_RIGHT - C2[0], kh, 'vcr-kmd · XP kernel pair')
    vcrmp = f.node(C2[0] + 16, ky + 40, 204, 108, 'vcrmp.sys',
                   ['miniport', 'modes · EDID · SLI/AA', 'board clock',
                    'flight recorder'], role='kernel')
    vcrdd = f.node(C3_RIGHT - 16 - 176, ky + 40, 176, 108, 'vcrdd.dll',
                   ['display driver', 'GDI · 2D engine', 'DirectDraw HAL',
                    'DX7 Direct3D HAL'], role='kernel')
    f.group(C1[0], ky, C1[1] + 16, kh, 'AmigaMerlin 3.1 · A/B')
    am_kmd = f.node(C1[0] + 16, ky + 40, C1[1] - 16, 108, '3dfxvs',
                    ["AmigaMerlin's driver", '3dfxvsm.sys', '3dfxvs.dll', 'kept for rollback'],
                    role='vendor')
    # Two ways into the display driver, side by side: the D3D runtime (left) and
    # Glide's HWCEXT escapes (right) - neither crosses the other.
    rt_x, esc_x = vcrdd.x + 24, vcrdd.x + 120
    f.edge([dxrt.right, (rt_x, dxrt.cy), (rt_x, vcrdd.y)])
    f.edge([_at(glide, 'bottom', x=esc_x), (esc_x, vcrdd.y)], label='HWCEXT escapes')
    f.edge([vcrdd.left, vcrmp.right])
    f.edge([am_kmd.right, vcrmp.left], dashed=True, color='vendor', arrow='both')
    f.textblock(x4 + 4, ky + 52,
                "Dashed amber lines:\nAmigaMerlin 3.1's own\nbinaries, kept on the box.\n"
                'Each swaps in for our layer\nbeside it, for an A/B run\nor a rollback.',
                width=w4 - 4, size=12.5)

    # ---- the board ---------------------------------------------------------------
    need('card', 'card_now', 'hint', 'ics307', 'slaves', 'master_chips', 'chip_mem', 'chip0_mem',
         'crt', 'crt_now')
    by = ky + kh + BOARD_GAP
    bh = 40 + 52 + 28 + 52 + 16
    f.group(C1[0], by, C3_RIGHT - C1[0], bh, 'Voodoo 5 6000 · Strange God AGP')
    bx, bw = C1[0] + 16, C3_RIGHT - C1[0] - 32
    bridge = f.node(bx, by + 40, bw, 52, 'HiNT PCI-PCI bridge',
                    'its GPIO sets the board clock (ICS307) for SLI', role='hardware')
    chip_w, chip_gap = 152, 20                  # 4 x 152 + 3 x 20 = the bridge's 668
    chips = []
    for i in range(4):
        chips.append(f.node(bx + i * (chip_w + chip_gap), bridge.y2 + 28, chip_w, 52,
                            'VSA-100 #%d' % i,
                            'master · 64 MB' if i == 0 else 'slave · 64 MB', role='hardware'))
    for c in chips:
        f.edge([_at(bridge, 'bottom', x=c.cx), c.top])
    f.edge([vcrmp.bottom, (vcrmp.cx, bridge.y)], label='modes, SLI/AA, clock',
           label_at=(vcrmp.cx, ky + kh + BOARD_GAP / 2))
    fifo_y = glide.y + 0.88 * glide.h
    f.edge([_at(glide, 'right', fifo_y), (GUTTER_X, fifo_y), (GUTTER_X, bridge.cy),
            bridge.right], label='command FIFO + LFB',
           label_at=(GUTTER_X, glide.y2 + 22))
    crt = f.node(x4, chips[0].y - 12, w4, 76, 'CRT monitor',
                 ['Sony CPD-G200', 'EDID read over DDC'], role='hardware')
    f.edge([(C3_RIGHT, crt.cy), crt.left], arrow='both')      # from the board's edge

    f.note('Routes, left to right: OpenGL games reach our MesaFX ICD either through '
           "Microsoft's opengl32.dll, which loads the system ICD (system32 retroicd.dll, 0.1.97), "
           "or by naming a game-local retrogl.dll themselves; Glide 2 games pass through "
           "AmigaMerlin's GlideXP glide2x.dll "
           'and Glide 3 games go straight to our h5 Glide 3; System Shock 2 and Thief Gold go '
           'through our ddglide ddraw.dll to Glide; Direct3D games reach the DirectDraw and '
           'Direct3D HALs in our display driver vcrdd.dll through the DirectX runtime.')
    f.note('Glide asks vcrdd.dll for the card through HWCEXT escapes and writes its own command '
           'FIFO straight to the chips; the miniport vcrmp.sys sets modes inside the EDID ranges, '
           'programs SLI/AA and the board clock through the HiNT bridge, and keeps the flight '
           'recorder. AmigaMerlin 3.1 binaries stay on the box: 3dfxOGL.dll, its glide3x.dll '
           'and its 3dfxvs kernel driver each swap in for one of our layers.')
    f.note('The board is a Voodoo 5 6000 (Strange God AGP reproduction): a HiNT PCI-PCI bridge, '
           'whose GPIO sets the board clock for SLI, in front of four VSA-100 chips with 64 MB '
           'each - chip 0 the master, chips 1 to 3 its slaves. Direct3D titles draw on one chip; '
           'the monitor is a Sony CPD-G200 CRT whose EDID the miniport reads over DDC.')
    return f


def _snap(v):
    return int(round(v / 4.0)) * 4


FIGURES = [ra_stack]
