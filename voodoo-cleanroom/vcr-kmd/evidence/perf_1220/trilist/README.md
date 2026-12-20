# h5 Glide TRILIST on the Voodoo 5 6000 (.124), 2026-12-20

**Clean-room lane.** Candidate h5 Glide `glide3x_h5_trilist_c_63ef9874.dll` (C triangle-setup build,
md5 `63ef9874`; fork `voidsstr/retro3dfx-glide` branch `retro3dfx-094g-trilist` `4fcb241` from the
deployed 094g `cc72588`; **not committed here**). Reference: the deployed 094g C build
`glide3x_h5_094g_c_d2c099dc.dll` (`d2c099dc`, also not committed). ICD 0.1.99 (`b28e5e02`),
vcr-kmd, cfg 5 (4 chips, no AA), no reboot between cells. The Glide under test was staged beside each
game (the `allours` lane, `V56K_CLEANROOM_GLIDE`).

## What it changes

Our ICD draws Quake III and RtCW through `grDrawVertexArray(Contiguous)` with `GR_TRIANGLES`. In window
coordinates without AA, 3dfx's code sends such a list one `grDrawTriangle` a triangle: each call looks
the GC up in thread-local storage, dispatches through the setup proc, checks the state and the FIFO
room and writes a 3-vertex packet. `_grDrawTriangleList` (gxdraw.c) flushes the state once, culls each
triangle with `_grTriCull`'s own arithmetic, and sends the survivors five to a packet: the setup's own
`TRI_STRIP_BEGIN(kSetupStrip, 3, ..., SSTCP_PKT3_BDDBDD)` header with the count raised to 15, as 3dfx's
`_grDrawTriangles_Default` (the AA path) does. `FX_GLIDE_TRILIST=0` restores the old loop. The asm build
is unchanged (the list needs the C setup).

Checked off the box (`tests/python/test_h5_glide_trilist.py`; the function-by-function diff of the two
DLLs):
- only `_grDrawVertexArray@12`, `_grDrawVertexArrayContiguous@16` and `_GlideInitEnvironment` change,
  and `_grDrawTriangleList@16` is new;
- the list's area computation compiles to the same SSE instructions, in the same order, as the one
  inlined in `_internal_trisetup`, with the same zero-area and sign tests;
- every word it writes is the word `internal_trisetup` writes: x, y, then `tsuDataList`;
- the C path culls exactly when `cull_mode != GR_CULL_DISABLE` (`CUR_TRI_PROC`), as the list does.

## Speed (`run_trilist.sh`, `round_cand/`, `round_ref/`)

| cell (1024x768) | `FX_GLIDE_TRILIST=0` | on (default) | deployed 094g |
|---|---|---|---|
| RtCW 16 bpp, A / B | 101.2 / 100.7 | **103.1 / 103.4** | 101.1 |
| RtCW 32 bpp | 67.9 | 67.2 | - |
| Quake III 32 bpp, A / B | 133.7 / 133.9 | 134.2 / 134.5 | 133.7 |

RtCW at 16 bpp, the CPU-bound cell, gains 2.3% (100.95 to 103.25 on the means). The off arm reads what
the deployed build reads, so the switch really turns the change off. RtCW at 32 bpp is fill-bound, and
Quake III at 32 bpp moves +0.4%, inside the spread.

## Pictures (`framecmp.py`, `shots/`)

trishot.py photographs a frozen frame twice per run (`vcrctl fbshot --clut`, what the monitor gets).
`framecmp.py` compares two runs over the rows each run's own two captures agree on: a row that differs
between a run's own captures is a read racing a flip, and is left out.

**Verdict: nothing that TRILIST changes.** One frozen Quake III frame (`demo four`, 300 timedemo frames
in, 1024x768x32), 17 more runs after the first, off and on interleaved. Every run against the first off
run (`q32_off`):

| arm | runs | runs that differ from `q32_off` | what differs |
|---|---|---|---|
| `FX_GLIDE_TRILIST=0` (the deployed code path) | 8 | **3**: off4, off6, off9 | 6 px in row 24; 584 px in rows 362, 405, 436; 34 px in row 397 |
| on (default) | 9 | **3**: on, on2, on5 | 54 px in row 370; 267 px in row 407; 5 px in row 397 |

The two arms vary at the same rate and in the same way: one to three rows. Most are small blue steps
(-2 to -6). In off6 and on2 a row changes in every channel: off6's row 405 by up to -116 in red, on2's
row 407 by -2 to -6. Row 397 differs once in each arm. So the single rows that passes 1 and 2
found with the list on (`run_trilist_px.log`, `run_trilist_px2.log`) are this frame's run-to-run spread.
The list did not cause them. At 16 bpp (Quake III and RtCW) every off/on pair was identical. Passes:
`run_trilist_px.sh` (00:59-01:06), `run_trilist_px2.sh` (01:13-01:16), `run_trilist_px3.sh` (01:35-01:46).

**For any later pixel A/B on this frame:** one run per arm proves nothing. A difference of a few rows
appears in about a third of runs with nothing changed. Compare several runs per arm, interleaved, and
judge the rate. Why the frozen frame varies is not proven. Something in it keeps moving: 7-26 rows
differ between a run's own two captures 3 s apart. And `wait 300` counts frames from `demo four`,
load frames included, so the demo may stop a frame earlier or later in one run than another. Either
would do it. It happens on the deployed path, so it is not a TRILIST question.

## The gate, part 1: DOOM 3 and Quake II (`gate/`, 2026-12-20 07:39-08:43)

`gate/run_gate.sh` (run by `after_h8.sh`): one clean cfg 5 boot (`v56k_aa_round.py`), the candidate
staged beside each game (`allours`), ICD 0.1.100 `aa5b20e2`, system32's Glide left at `d2c099dc`. Every
cell's log names the Glide it loaded - `C:\Games\Doom3\glide3x.dll md5 63ef9874`,
`C:\Games\Quake2Complete\glide3x.dll md5 63ef9874` - and only the off cells carry
`FX_GLIDE_TRILIST=0` (`gate/round_gate/<cell>.log`).

**Speed: no change in either title.**

| cell, in the order run | `FX_GLIDE_TRILIST=0` | on (default) |
|---|---|---|
| DOOM 3 640x480x32 (stock exe, bump mapping on), warm-up 12.2 | 12.1 / 12.1 | 12.3 / 12.2 |
| Quake II 1024x768x32, warm-up 170.2 | 173.5 / 173.3 / 173.5 | 172.2 / 173.5 / 173.9 |

DOOM 3 at 640x480 and Quake II at 1024x768x32 are not bound by the triangle path, so neither gains
what RtCW at 16 bpp does, and neither loses.

**Pictures: nothing the switch changes** (`cmp_tl.py`, three runs an arm, interleaved; a pixel counts
when a channel moves more than 8 levels).
- **Quake II** (`gate/cmp_q2.txt`, `v56k_shots.py`, one frame a run): `same` - no pixel above the
  threshold in any pair, within or across the arms.
- **DOOM 3** (`gate/cmp_d3.txt`, `d3shots_tl.py`, frames 300..2100 of `demo1`): frames 5 and 6
  identical in all six runs; frames 0-2 within the runs' own spread; frames 3 and 4 a little beyond it
  (cross max 12.4 % against same max 9.9 %, and 15.3 % against 14.2 %). Looked at
  (`gate/look_d3_f3.png`, `gate/look_d3_f4.png`, written by `gate/tl_sheet.py`):
  - frame 4: the off arm's first run caught a different moment, with the hand and the door's light
    in other places. It differs from every other run by 12.5-15.3 %; the other five agree within
    1.3-4.4 %. The worst cross pair is that reference run against an on run.
  - frame 3: the lit door panel's flicker varies the same way in both arms (off1-off2 9.9 %,
    on1-on2 8.5 %, off1-off3 1.0 %, on1-on3 1.1 %).

  Neither is the list's doing: DOOM 3's frames drift between runs of one build
  (`../../perf_1217/d3ref`), and "beyond" here is a fraction of a percent past a spread of 10-14 %.
- `gate/box_state_after.txt`: the box as found - no game-local `glide3x.dll`, system32 `d2c099dc`,
  every ICD `aa5b20e2`.

## Status

A candidate, not deployed. The gate's second part is still to run: the other titles that reach
`grDrawVertexArray` with `GR_TRIANGLES` in window coordinates through this Glide, Counter-Strike 1.6
on our ICD and System Shock 2 through ddglide (`ddg_dev.c` sends both `grDrawVertexArrayContiguous`
and `grDrawVertexArray`, after `grCoordinateSpace(GR_WINDOW_COORDS)` in `ddg_glide.c`), each
rendering, off against on, several runs an arm.
