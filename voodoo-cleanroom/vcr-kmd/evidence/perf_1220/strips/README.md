# ICD candidate 0.1.102-strips1: `RETROGL_STRIPS` (clean-room lane, 2026-12-20)

**Result (2026-12-20 07:20-07:39, `.124`): no gain at the default chains of 4, so it stays opt-in
and off.** Quake III -0.7 %, RtCW -0.1 % (A-B-A-B and A-B-A-B-A-B), with 30 % of RtCW's listed
triangles going as strips. Strips of 2 read +0.9 % (Quake III) and +3.3 % (RtCW) in one cell
each, inside RtCW's own 3 fps spread; `../ubcolor/` runs them three times an arm. The pictures
are the same frame but for 3 pixels at 32 bpp, each one channel 2 LSB apart: a strip hands the
triangle setup a rotation of the triangle, which can round differently.

## What it changes

`fx_render_triangles_elts_batched` (fork `fxtris.c`) sends every 768-index chunk of an indexed
`GL_TRIANGLES` draw to Glide as `GR_TRIANGLES`: three vertices and a packet header per triangle
(112 bytes with RtCW's two-texture vertex), and the C triangle setup's copy loop per vertex. With
`RETROGL_STRIPS` on, `fxstrip_build` (fork `fxstrip.h`) cuts each chunk into runs in its own order:
a chain of at least N consecutive triangles that share edges the way a strip's do goes to Glide as
one `GR_TRIANGLE_STRIP` (one vertex a triangle after the first two), the rest as lists.

- Every triangle is drawn once, at its position, as a **rotation** of itself (same vertices, same
  winding). The table is installed only at raster index 0, i.e. smooth shading, so a rotation
  cannot change which vertex a flat-shaded triangle takes its colour from. It CAN change the
  setup's rounding: on `.124` 3 pixels of a 1024x768x32 frame moved by 2 LSB in one channel
  (Results, below). Glide culls a strip in the chip with the ping-pong the GL strip rule needs; a list
  is culled on the CPU as before.
- Off (unset, `0`, an off word, an unknown value) is 0.1.101-cull3's renderer token for token.
  With `RETROGL_CULL` on, the list path runs (the two do not combine).
- `RETROGL_STRIPS=1`/`on` = chains of 4+ (`FXSTRIP_MIN_DEFAULT`, provisional); `2`..`64` = that many.
- The setting is logged at context creation and the totals at exit (`C:\retrogl.log`,
  `strip totals: ...`).

Fork `voidsstr/retro3dfx-gl` branch `retro3dfx-0102-strips` `920ded0` (on 0.1.101-cull3 `c5ffa25`),
built `opengl32_retail_v0.1.102strips1.dll` md5 `98837d9c` (GL_VERSION `[voodoo-cleanroom 0.1.102]`;
the release tag in `fxdd.c` stays 0.1.100). The DLL is not committed. Tests:
`tests/native/test_icd_strips.c`, `tests/python/test_icd_strips_source.py`.

## Why it might pay

On a grid of quads cut corner to corner (a patch row, a terrain tile) a strip sends one vertex a
triangle where a list sends three: the 4x30 grid in the native test is 248 indices as strips
against 720 as a list. RtCW at 1024x768x16 spends 16.9 % of its frame in Glide's
`_internal_trisetup` (`../../perf_1219/cull/prof_c16_ref.report.txt`). Whether the V5 6000's
triangle path is bound by the bytes it sends or by the CPU work per call is what
`../tris/` measures; this round measures what the games get.

## The round (`run_strips.sh`, `cells_strips.json`)

cfg 5, no reboot (H8's clean boot), the candidate staged as the system ICD by
`V56K_CLEANROOM_ICD`: Quake III and RtCW 1024x768x16 A-B-A-B (RtCW bilinear + compressed
textures + `nextdemo quit`, as `perf_1219/cull`), chain lengths 2, 4 and 8, RtCW at 640x480 and at
32 bpp; then frozen-frame pictures of Quake III `demo four` at frame 300 (`trishot.py`, no HUD),
strips off and on at 16 and 32 bpp, which should match pixel for pixel. 0.1.100 (`aa5b20e2`) goes
back afterwards.

## Results (`.124`, 2026-12-20 07:20-07:39, cfg 5, no reboot, in H8's clean boot)

`round_strips/`, `round_strips.log`; fps from each run's own timedemo:

| cell | off | strips of 4 (default) | other lengths |
|---|---|---|---|
| Quake III `demo four` 1024x768x16 | 154.1, 154.3 | 153.1, 153.2 (**-0.7 %**) | strips of 2: 155.6 (+0.9 %, one cell) |
| RtCW `wolfbench` 1024x768x16 (warm-up 96.4) | 98.4, 100.8, 101.4 | 99.8, 100.5, 100.0 (**-0.1 %**) | strips of 2: 103.5 (+3.3 %); strips of 8: 95.9 (-4.3 %); one cell each |
| RtCW 640x480x16 | 104.3 | 102.8 (-1.4 %) | |
| RtCW 1024x768x32 | 67.0 | 69.0 (+3.0 %, one cell each; 32 bpp cells spread 1.6 fps) | |

**Strip totals** (the last cell, RtCW at strips of 4, `retrogl_c_s4_log.log`): 1,161,720 of
3,843,014 listed triangles (30.2 %) went as 197,820 strips, 5.9 triangles a strip; the rest went in
180,275 list calls.

Why the bytes did not turn into frames: `../tris/` prices the RtCW vertex at 0.486 us a triangle as a
list and 0.265 us in strips of 4 or more, both at the bus's ~230 MB/s. Sending 30 % of the triangles
as 5.9-triangle strips saves about 17 % of the bytes, and splits the lists around each strip: these
triangles took 378,095 Glide calls (197,820 strips + 180,275 lists). The totals do not count the
list path's calls with strips off (at least 15,012, one per 256-triangle chunk, more for small
draws), so how many calls the strips added is not known, nor what a call costs on top of its
bytes. The round says the two come out even at strips of 4, and that strips of 8 (fewer strips,
more short list calls between them) lose.
Strips of 2 are the open question, measured three times an arm in `../ubcolor/` (that DLL carries
both switches).

**Pictures** (`shots/`, `framecmp.txt`; `trishot.py` froze Quake III `demo four` at frame 300, no
HUD, and photographed what the monitor gets twice; a frozen demo still flips, so a row that differs
between a label's own two captures is left out as a flip race, `../trilist/framecmp.py`):

- 32 bpp: **3 pixels differ in 740 rows compared**, at (780,153), (611,226) and (761,256), each by
  2 in one 8-bit channel (82 against 80, 58 against 60, 112 against 110). That is setup rounding: a
  strip hands Glide each triangle as a rotation of itself, and the setup's start values and
  gradients depend on which vertex comes first.
- 16 bpp: 176 pixels in rows 1 and 14 only, by up to 66. Both labels' frames show torn rows across
  the light beam at the top left of the screen (`shots/q3_off16/fb1.png`, `shots/q3_s4_16/fb1.png`),
  i.e. the top of the frame was caught mid-draw. These two rows agreed within each label by
  chance; every other one of the 735 rows compared is identical.

So the candidate is correct to within rounding, and not worth turning on at chains of 4.
`FXSTRIP_MIN_DEFAULT` stays 4 until strips of 2 are measured properly.
