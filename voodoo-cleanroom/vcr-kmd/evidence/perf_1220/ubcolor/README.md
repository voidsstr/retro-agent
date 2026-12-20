# ICD candidate 0.1.103-ubcolor1: `RETROGL_UBCOLOR` (clean-room lane, 2026-12-20)

**Status: measured on `.124` 2026-12-20 08:44-09:10 (cfg 5, the boot the TRILIST gate left).
`RETROGL_UBCOLOR` is +2.8 % in Quake III and +2.9 % in RtCW at 1024x768x16, +4.7 % in RtCW at
640x480, with the same pixels. With `RETROGL_STRIPS=2` added it is +4.0 % and +6.9 %.
The gate across the other titles ran 10:52-12:06 ("The gate", below): Quake II and CS 1.6 never
reach either path, Serious Sam TSE gains about 1.5 % from UBCOLOR and nothing from the strips, and
DOOM 3 is 3.4 % SLOWER with both on. Both stay switches until a DOOM 3 round with each one alone
says which costs it (`../after_chain6.sh`, `../d3split/`).**

## What it changes

Quake III-engine games (Quake III, RtCW, Jedi Knight II/Academy, SoF2, ...) hand every draw a
`GL_UNSIGNED_BYTE` RGBA colour array. Mesa's tnl converts it to four floats a vertex in
`_tnl_vb_bind_arrays`:

- `trans_4_GLubyte_4f_raw` computes `i / 255.0f` through `_mesa_ubyte_to_float_color_tab`.
- The fx emit then packs each float back into a byte with `fx_pack_ub` (`f * 255 + 0.5`,
  clamped, truncated).

That round trip returns the byte it started from for all 256 values. With `RETROGL_UBCOLOR` on,
the bytes go into the Glide vertex directly:

- **The deferral.** `_tnl_vb_bind_arrays` leaves such an array as the array cache's own bytes and
  makes no copy (`_ac_import_color(GL_UNSIGNED_BYTE)` returns the Raw array). The COLOR0 input
  vector is left without data.
- **The decision.** Just before the pipeline runs, `fxRunPipeline` works out from the state it
  has just validated whether only the emit reads this draw's colours. That is true only when the
  switch is on, colour is packed, and there is no software fallback, no lighting, no vertex
  program, `GL_RENDER` mode and no DOOM 3 state (`fxubcol_accept`).
- **The float copy.** Unless the draw passed that check, `_tnl_run_pipeline` makes the float
  copy before any stage runs.
- **The emit.** The emit takes the bytes only while `ColorPtr[0]` is still the deferral's
  vector. The immediate-mode and display-list paths clear the deferral.

Other details:

- **Off.** Unset, `0`, an off word or an unknown value is 0.1.102. tnl never sees the switch:
  `ColorUBDefer` is false, and the deferral returns at its first test.
- **Logging.** `C:\retrogl.log` records the setting at context creation (`ubcolor: ...`). At
  context destruction it records the totals (`ubcolor totals: ...`): how many draws were left as
  bytes, and how many of those had their floats made anyway.

**Builds and tests:**

- **Fork:** `voidsstr/retro3dfx-gl`, branch `retro3dfx-0103-ubcolor`, commit `dfcd559`. It is
  stacked on 0.1.102-strips1 (`920ded0`), so this DLL also carries `RETROGL_STRIPS`, off unless
  set.
- **DLL:** `opengl32_retail_v0.1.103ubcolor1.dll`, md5 `b8beea1c`, GL_VERSION
  `[voodoo-cleanroom 0.1.103]`. The release tag in `fxdd.c` stays 0.1.100. The DLL is not
  committed.
- **Tests:**
  - `tests/native/test_icd_ubcolor.c` checks the copy against the round trip for all 256 bytes,
    with the table made by division and by reciprocal multiply, and covers the accept table and
    the switch words.
  - `tests/python/test_icd_ubcolor_source.py` ties the native test to the fork source and lists
    every reader of the COLOR0 input.

## Why it might pay

The RtCW 1024x768x16 profile (`../../perf_1219/cull/prof_c16_ref.report.txt`) shows the cost:

- `_trans_4_GLubyte_4f_raw` takes 2.4 % of the frame.
- The emit's four packs per vertex sit inside `_emit_wgt0` (2.7 %) and `_emit_wgt0t1` (1.9 %).
- About 3-4 % of the frame is the round trip. That is the most this candidate can return, and only
  where the frame is CPU-bound.

## The round (`run_ubcolor.sh`, `cells_ubcolor.json`)

Settings:

- cfg 5, `--no-reboot`, the boot the TRILIST gate leaves.
- 1024x768x16 unless a cell says otherwise.
- RtCW cells use bilinear filtering, compressed textures and `nextdemo quit`, as in
  `../../perf_1219/cull`.

Cells, in order:

| cells | what |
|---|---|
| `q3_warm` | warm-up |
| `q3_ref` / `q3_ub` / `q3_ref_b` / `q3_ub_b` | Quake III, off-on-off-on |
| `c_warm` | warm-up |
| `c_ref` / `c_ub` ... `c_ref_c` / `c_ub_c` | RtCW, three A-B pairs |
| `c640_ref` / `c640_ub` | RtCW at 640x480 |
| `c32_ref` / `c32_ub` | RtCW at 32 bpp |
| `q3_32_ref` / `q3_32_ub` | Quake III at 32 bpp |
| `c_ub_log` | its `C:\retrogl.log` is fetched (`ubcolor totals:`) |

After the cells:

- **Pictures.** Quake III demo four is frozen at frame 300 (`../../perf_1219/trilin/trishot.py`,
  no HUD) and photographed with the switch off and on, at 16 and 32 bpp. The copy writes the same
  bytes as the round trip, so **each pair must have the same pixel md5**. The script prints
  `SAME pixels` or a `!!!` line for each pair.
- **Restore.** `restore_icd.py` puts 0.1.100 (`aa5b20e2`) back as the system ICD and the games'
  `retrogl.dll`.

## Results

`round_ubcolor.log` and `round_ubcolor/round.json` hold every cell. Medians where an arm has more
than one run. **The 16 bpp arms are the reliable ones**: the 640x480 and 32 bpp pairs ran once
each, and in each of them the reference cell came first after a mode or title switch.

**Quake III, 1024x768x16** (`demo four`):

| arm | runs (fps) | median | vs off |
|---|---|---|---|
| off | 152.2, 152.7 | 152.45 | |
| `RETROGL_UBCOLOR=1` | 156.6, 156.9 | 156.75 | **+2.8 %** |
| `RETROGL_STRIPS=2` | 154.2, 154.3 | 154.25 | +1.2 % |
| both | 158.5 | 158.5 | **+4.0 %** |

**RtCW, 1024x768x16** (bilinear, compressed textures):

| arm | runs (fps) | median | vs off |
|---|---|---|---|
| off | 97.4, 100.9, 100.8, 100.8 | 100.8 | |
| `RETROGL_UBCOLOR=1` | 103.7, 103.7, 104.0 | 103.7 | **+2.9 %** |
| `RETROGL_STRIPS=2` | 96.7, 103.1, 103.2 | 103.1 | +2.3 % |
| both | 107.8, 108.1, 101.8 | 107.8 | **+6.9 %** |

- **Three low readings**, one each in the off, strips and both arms, none in the UBCOLOR arm:
  - `c_ref` 97.4 and `c_s2` 96.7 are in the first triad after the warm-up;
  - `c_s2ub_log` 101.8 is the last cell, after the 32 bpp Quake III pair.
- Without them every arm's spread is 0.1-0.3 fps. The medians count them, and so does the
  plain mean: off 99.98, UBCOLOR 103.80 (+3.8 %).

**Single pairs:**

| cell | off | `RETROGL_UBCOLOR=1` | `RETROGL_STRIPS=2` |
|---|---|---|---|
| RtCW 640x480x16 | 104.2 | 109.1 (+4.7 %) | 109.0 (+4.6 %) |
| RtCW 1024x768x32 | 65.1 | 66.7 (+2.5 %) | |
| Quake III 1024x768x32 | 121.8 | 122.2 (+0.3 %) | |

Quake III at 32 bpp is fill-bound, so a CPU saving shows least there. The gains sit at the 3-4 %
ceiling the profile gave (see "Why it might pay"), which is CPU time.

**What the switches did** (`retrogl_c_ub_log.log`, the last RtCW cell, both on):

- `ubcolor totals:` 59,423 draws left their `GL_UNSIGNED_BYTE` colours as bytes. None of them had
  the floats made, so all 59,423 went to the emit as bytes.
- `strip totals:` 3,615,440 of 3,843,080 listed triangles (94.1 %) went to Glide in 1,422,580
  strips, 2.5 triangles a strip on average. The rest went in 132,300 list calls.

**Pictures** (`framecmp.txt`, `shots/`; Quake III `demo four` frozen at frame 300, no HUD, two
`fbshot --clut` captures a label; rows that differ between a label's own two captures are left
out as flip races, `../trilist/framecmp.py`):

| pair | rows compared | pixels that differ |
|---|---|---|
| off / `RETROGL_UBCOLOR=1`, 32 bpp | 750 | **0** |
| off / `RETROGL_UBCOLOR=1`, 16 bpp | 739 | **0** |
| off / `RETROGL_STRIPS=2`, 32 bpp | 739 | 7, each 2 LSB in one or two channels |

- **UBCOLOR writes the same picture.** That is what the native test proves for all 256 bytes, now
  seen on the monitor's output.
- **Strips of 2 move seven pixels by one step.** A strip hands the triangle setup a rotation of
  each triangle, and the setup can round a gradient differently. `../strips/` found the same: 3
  pixels at 32 bpp. Measured with a small script over the same captures:

      (621,78) G 18->16   (606,114) B 14->12   (780,153) B 82->80   (885,160) B 50->52
      (805,165) G,B +2    (812,167) G 138->140 (819,212) R,B +2

**Restore:** the script put 0.1.100 (`aa5b20e2`) back as the system ICD and as Quake III's
`retrogl.dll`, and read both back.

## The gate (`gate/run_ubgate.sh`, 2026-12-20 10:52-12:06)

Candidate `b8beea1c` against itself with the switches unset, cfg 5, one clean boot (the Quake II
round's) for the whole gate. Every cell is in `gate/round_<title>/round.json`; each title's
`C:\retrogl.log` is in `gate/icdlog_<title>.log`, fetched before the next round cleared it.

| title, mode | off (fps) | `RETROGL_UBCOLOR=1` | both on | what the ICD log says |
|---|---|---|---|---|
| Quake II 1024x768x16 | 172.9, 173.1, 173.0 | 173.0, 173.1, 173.1 | 173.0, 172.6, 173.0 | 0 draws deferred, `strip totals: 0 of 0` |
| DOOM 3 640x480x32 | 11.9, 11.9 | | 11.5, 11.5 | 25,224 draws deferred, 1,912 floats made, 23,312 as bytes (last run only) |
| CS 1.6 1024x768x32 | 76.9, 91.2, 100.3 | | 88.2, 96.0, 105.0 | 0 draws deferred, `strip totals: 0 of 0` in every run |
| Serious Sam TSE 1024x768x32, Speed preset | 48.3, 49.2 | 49.2, 50.3 | 49.3, 49.6 | 2.34 M draws, all as bytes; 52.8 M of 62.0 M triangles (85 %) in 19.4 M strips |

Warm-ups (not counted): Quake II 170.6, DOOM 3 11.8, CS 1.6 47.6, TSE 48.3.

- **Quake II: equal, as it must be.** ref_gl draws in immediate mode, so neither path fires.
  Pictures (`gate/cmp_q2_ub.txt`, `gate/cmp_q2_s2ub.txt`, two engine screenshots an arm):
  **no frame changes** beyond the runs' own spread.
- **CS 1.6: no effect is possible, and the numbers look like one.** The log shows both arms ran
  identical code (no draw deferred, no triangle listed). The fps climbed 37 % from the first run
  to the last (the 256 MB box pages less as the run goes on), and "both on" always ran after
  "off", so every pair favours it. The gate's own rule, the best run of each arm, would read
  +4.7 %; that is the drift. Judge this title only by interleaved arms.
- **Serious Sam TSE: UBCOLOR about +1.5 %, the strips nothing.** In each triad (off, UBCOLOR, both,
  in that order) UBCOLOR read +1.9 % and +2.2 %, and the off runs rose 0.9 fps between the
  triads, about 0.3 fps a cell, so about half a point of that is order. Both on read +2.1 % and
  +0.8 %, which after the same correction is the strips at 0 to -1 %. TSE hands the strip finder
  most of its triangles, which then go to Glide 2.7 to a strip, for no gain.
- **DOOM 3: 3.4 % slower with both on, in both pairs.** This is the one regression.
  - The UBCOLOR check refuses only a draw in one of DOOM 3's own render states (`d3state` other
    than `FXD3S_NONE`, `fxubcol.h`). DOOM 3's other draws take the byte path: the last run
    deferred 25,224 of them and 23,312 reached the emit as bytes. The gate script said none
    would, which was wrong.
  - That is about seven draws a frame, too few to cost 3.4 %. So the likely cost is
    `RETROGL_STRIPS=2` on DOOM 3's indexed triangle lists. DOOM 3's log has no `strip totals:`
    line: it is printed at process exit (`cleangraphics`), and DOOM 3 does not leave through it.
  - Not yet proven. `../d3split/` runs each switch alone.

**TRILIST arm** (the same chain, `gate/round_cs_trilist`, ICD 0.1.100, the candidate h5 Glide
`63ef9874` beside `hl.exe`, interleaved; `icdlog_cs_trilist.log`: all 7 runs loaded that
`glide3x.dll`):

| `FX_GLIDE_TRILIST` | runs (fps) | median |
|---|---|---|
| `0` (the deployed path) | 76.5, 80.3, 77.7 | 77.7 |
| unset (the list) | 81.2, 81.8, 82.1 | 81.8, **+5.3 %** |

Each list run is faster than the deployed run before it and the one after it. The best-run
reading is +2.2 %. Part 2 of `../trilist` (SS2 through ddglide) has not run.

**Afterwards** (`gate/run_ubgate.log`): 0.1.100 (`aa5b20e2`) is the system ICD and both games'
`retrogl.dll` again, the game-local Glide is gone, and `box_state.py` reads `BOX STATE: as found`.

## What next

- **UBCOLOR is a keep.** It is the same picture for 3-5 % of a CPU-bound frame.
- **Strips of 2 is a smaller keep** (+1-2 % alone at 1024x768). Its seven pixels a frame are setup
  rounding and are not visible.
- **Neither is on by default yet.** The gate (above) found DOOM 3 3.4 % slower with both on.
  `../after_chain6.sh` runs DOOM 3 with each switch alone. If the strips are the cost, UBCOLOR
  can become the default and the strips stay a Quake III-engine switch. Jedi Knight II and
  Academy and SoF2 have still not run with either.
