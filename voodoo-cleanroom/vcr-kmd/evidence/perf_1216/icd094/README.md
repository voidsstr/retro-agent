# ICD 0.1.94 - the release build of the four 0.1.94 tracks, run on `.124` (clean-room lane, 2026-12-16)

`opengl32_retail_v0.1.94_icd094.dll` - md5 **`679f8c11698314beb68d59cc5643b8fb`**, 2,867,356 bytes,
stamped `[voodoo-cleanroom 0.1.94]`, built from fork `voidsstr/retro3dfx-gl` branch `retro3dfx-094`
**`867a435`** (= `retro3dfx-093-fixes2` + `retro3dfx-094-reuse` + `retro3dfx-094-palette` +
`retro3dfx-094-cube` on 0.1.93 r10 `26d6ee5`, the log lines printf-checked - `43b2e84`, the release
candidate `be8b587e` - and the final review's three fixes: the face binner's bins drawn under the
triangles' raster state, a split edge cut by its endpoints' values, the two-sided split's point/line
count). `867a435` is a fast-forward of fork master `26d6ee5` and becomes fork master with this release.
What it is, every switch and default, the merge, the review and the plan in full:
`voodoo-cleanroom/docs/research/doom3-v5/impl-icd094.md` (the review: section 3b, the plan: section 6).

Against the release r10 (`../../perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll`, `def82204`):
imports + `msvcrt.dll!memcmp` (the reuse track's), exports identical (967), no SSE2 instruction, the
build's warnings the same set. Against `be8b587e`: imports and exports identical, `.text` 4,288 bytes
smaller (`fxRasterPrimitive` no longer inlined at its 80 call sites; it runs only on a raster
primitive change).

**Result in one line:** on `.124` it ran every cell, closed every context cleanly and measured at
parity with r10 in the same boot (DOOM 3 640x480 bump mapping 11.6 = 11.6 fps, default normal maps
12.4 = 12.4, 1024x768 9.5 against 9.4, bump pass skipped 13.5 against 13.3; Quake III 1024x768x32
121.6 against 122.1). The palette speed-up is +0.1 fps at both resolutions with 5.6 % fewer palette
downloads; `RETROGL_CUBEMAP=face` costs nothing at 640x480 and drew 4,512 of the capture's cube
draws on the card with nothing dropped (the defaults count 4,752 dropped before T&L; the 240
between are not a loss - face mode counts a draw at its render start, after the clip test, which a
draw clipped away whole never reaches; settled from the source below). Its picture is proven only
where the frames hold no cube-sampled surface (below).

## On `.124` (2026-12-16 19:02-21:27, run by the lead with `run_icd094.sh`)

**Setup.** `.124`, Voodoo 5 6000, cfg 5 (4 chips, no AA), the whole stack ours: vcr-kmd (preflight
read back `SliAA 0`, `PalGuard 1`, `ClutRead 1`, `D3DSafe 19`, `D3DFeat 3`), our h5 Glide in system32
(`0fa2da0a`, fork `104fa84`), the ICD as the SYSTEM ICD (`retroicd.dll`; every cell's
`versions.json` reads `679f8c11` in rounds A and C, `def82204` in round B). Stock `DOOM3.exe` 1.3,
`timedemo demo1 usecache`, Low spec, 32-bit, vsync off; Quake III `timedemo four`,
`r_ext_compressed_textures 0`. Round A after one clean `safe-reboot.py` boot (activation checked:
activated), everything after it in the same boot. Every DOOM 3 arm of rounds A and C states
`RETROGL_DOT3PAL` and `RETROGL_TNL_REUSE` (the bench this run used did not pin these two 0.1.94
switches; on master `ICD_ENV_PINS` carries `RETROGL_TNL_REUSE`, from panel 2.4.0, and only
`RETROGL_DOT3PAL`, which has no panel row, is unpinned). At the end r10 was staged as the system ICD
again and read back: `system ICD = r10 (def82204)` (`run.out`) - `.124` is still on r10 until the lead
switches it to this release. *Since: the lead made this release `.124`'s system ICD at 22:40 on
2026-12-16, and Glide 094's round 2 re-staged the Quake II and Quake III game-local copies to it
(read back 00:58 on 12-17, `../glide094/r2_post/state_0058.json`).*

### Round A (this ICD) and round B (r10, same boot) - fps

| cell | 0.1.94 `679f8c11` (round A) | r10 `def82204` (round B) |
|---|---|---|
| DOOM 3 640x480, warm-up (not counted) | 11.0 | 11.5 |
| DOOM 3 640x480, bump mapping ON (`image_useNormalCompression 1`), `RETROGL_DOT3PAL=fast` (the default), A-B-A-B | **11.6 / 11.6** | **11.6** |
| same, `RETROGL_DOT3PAL=0` (0.1.93's palette builders and download policy), A-B-A-B | 11.5 / 11.5 | - |
| same, `RETROGL_DOT3PAL=nodl` (MEASUREMENT: wrong picture on purpose) | 11.8 | - |
| DOOM 3 640x480, bump pass skipped (`RETROGL_DOT3=skip`) | **13.5** | 13.3 |
| DOOM 3 640x480, DOOM 3's default normal maps (per-vertex term alone) | **12.4** | 12.4 |
| DOOM 3 1024x768, bump ON, `fast` / `0` | **9.5** / 9.4 | 9.4 |
| Quake III 1024x768x32, warm-up / timed | 121.1 / **121.6** | 122.1 / 122.1 |

### Round C (this ICD again, same boot) - `RETROGL_CUBEMAP=face` against the defaults (`skip`)

| cell | `face` | defaults |
|---|---|---|
| DOOM 3 640x480, warm-up (`face`; not counted) | 11.5 | - |
| DOOM 3 640x480, bump ON, A-B-A-B | **11.6 / 11.6** | **11.6 / 11.6** |
| DOOM 3 1024x768, bump ON, A-B | 9.4 | 9.5 |

**Reading.**
- **Parity with r10**: every DOOM 3 arm within 0.2 fps of its r10 arm in the same boot, Quake III
  0.4 % below r10 - inside the 121.1-122.1 fps this cell has read on the 0.1.93 builds. No arm is
  slower beyond that.
- **The palette speed-up** (`fast` against `0`): +0.1 fps in both A-B-A-B pairs (+0.9 % at
  640x480) and at 1024x768 (+1.1 %); the captures count 747,427 palette downloads against 791,379
  (-5.6 %). `nodl` - no download while a DOT3 palette is in the table, 188 in the whole demo - reads
  11.8: what the remaining downloads cost is at most 0.2 fps. The palette is no longer where the frame
  goes.
- **Skip** 13.5 against r10's 13.3: plausibly the reuse group's fix (a dropped draw returns before
  its texture units are set up); one sample each.
- **Face mode**: no cost at 640x480 (four 11.6s); 9.4 against 9.5 at 1024x768 is one sample each.

### The matched-frame captures (`shots/`, frames 300 / 900 / 1500 of demo1, `d3shots_093.py`)

Six arms, three frames each, each keeping `C:\retrogl.log`; `shots/icd094_totals.txt` is
`split_retrogl.py` over the last download (`icd094_face_retrogl.log`: all six processes, in this
order). Each capture ran the whole demo (2,148 frames; the capture runs' own fps - 11.0, 10.8, 12.6,
10.9, 11.0, 10.9 - include the screenshots and are not timed cells). The `def` capture's process did
not answer `WM_CLOSE` (`shots.log`: `still running after WM_CLOSE`); the others closed cleanly, and
every DOOM 3 context in the logs ends with `fxMesaDestroyContext: done` (the final download holds 18
DOOM 3 contexts - six processes, three each - all created and destroyed cleanly; its first process is
round B's r10 Quake III cell, 30-marker `caps:` line, whose one context is likewise clean).

| arm | switches | `doom3 totals` / `d3pal totals` (the DOOM 3 process) |
|---|---|---|
| `def` | `DOT3PAL=fast`, reuse 0 | 903,430 DOT3 draws, 747,427 palette downloads; 748,062 built, 635 built but not sent, 214,924 flat requests kept that 0.1.93 re-sent; 4,752 cube draws dropped (`skip`) |
| `pal0` | `DOT3PAL=0` | 902,746 DOT3 draws, 791,379 downloads = 791,379 built (0.1.93's policy) |
| `skip` | `DOT3=skip` | 917,737 bump draws dropped by `RETROGL_DOT3=skip`, 0 drawn |
| `reuse` | `TNL_REUSE=doom3` | `tnl reuse totals`: 3,557,153 draws keyed, 1,846,524 reused (65,057,197 vertices not transformed again), 1,705,877 transformed, 4,752 dropped before the transform; no `[COUNTS DISAGREE]` |
| `nodl` | `DOT3PAL=nodl` | 188 downloads, 747,259 built but not sent - the picture is WRONG by design |
| `face` | `CUBEMAP=face` | `doom3 totals`: 0 cube draws dropped; `cubeface totals` below |

In every arm: `caps:` is ONE line of 47 markers ending `RETROGL_DEFAULT:RETROGL_DOT3PAL=fast`; no
`RETROGL_ZBIAS:` inexact line (32-bit modes); `0 kept the last palette`, `0 dropped (a unit-0 env,
colour mask or lighting ...)` (DOOM 3's bump pass passes the vertex-mode gate), `0 with a primary
colour that is not white`, `0 point/line run(s)` in 253,691-253,961 two-sided stencil draws, `0 left
to the per-triangle path` of 339,373-339,713 constant polygon offsets, `0 DOT3-state change(s) raised
the texture setup themselves`, 11 cube objects freed, `0 with one constant light vector`; for `fast`
sent = built - built-but-not-sent (748,062 - 635 = 747,427), for `pal0` built = sent.

The face capture's line, whole:

    cubeface totals: RETROGL_CUBEMAP=face - 4512 cube draw(s) drawn on the card face by face (2606 in submission order: a blend whose order matters), 320114 triangle(s), 99172 of them split along the face boundaries into 209754 piece(s), 164305 face texture switch(es), 0 split batch(es) drawn LEQUAL 16 steps nearer under GL_EQUAL, 0 time(s) the bins were drawn early, under the triangles' cull mode and depth bias, as a draw went on from triangles to points or lines; 282 face level(s) stored as hidden 2D textures, 0 left stale; dropped: 0 draw(s) whose faces were not all stored, 0 flat/two-side-lit/offset/unfilled/stippled, 0 needing software for another reason, 0 whose vertex layout did not carry the cube's unit where its TMU reads it, 0 of a paletted cube with the shared palette off (its faces do not carry its palette), 0 point/line(s), 0 triangle(s) without a face texture

Every drop counter is 0 and no triangle lacked a face texture.

#### The 240 between `skip`'s 4,752 and face mode's 4,512: not a loss (settled from the source)

The two lines count passes through the pipeline at different points (fork `867a435`, files under
`src/mesa/drivers/glide/` and `src/mesa/tnl/`):

- **`skip`, before T&L:** `fxcm_skipped++` (`fxtris.c:1495`) in `fxRunPipeline`'s drop branch
  (`fxtris.c:1481-1496`), which returns before `_tnl_run_pipeline` (`fxtris.c:1548/1555`); a cube
  draw lands there as `FXD3S_SKIP`, reason 3 (`fxdd.c:2211-2212`).
- **face mode, at the render start:** `fxcf_draws++` (`fxcube.c:937`, in `fxcfRenderStart` past
  its early returns), which `fxCheckTexSizes` - the driver's `Render.Start` - calls
  (`fxvb.c:712-713`) when tnl's render stage begins (`t_vb_render.c:281`): after the transform and
  the clip test. That call also needs `FX_CUBE_BIT` in `render_index`, and every face draw past
  `fxtris.c:1533` has it: only `fxDDChooseRenderState` writes `render_index` (`fxtris.c:1361`,
  `1417`), setting the bit exactly when `cfRasterOK` (`fxtris.c:1357-1362`), and it runs in the
  same `fxRunPipeline` pass whenever a draw is classified again (`_FX_NEW_RENDERSTATE` contains
  `_FX_NEW_IS_IN_HARDWARE`, `fxdrv.h:416-429`; a face draw never has a fallback,
  `fxtris.c:1663-1667`). A face draw without `cfRasterOK` is the counted `fxcf_noraster` drop.

Between the two, a face-mode cube draw either meets a counter or stops where nothing is counted.
The counted exits all read 0 in the face process:

- a cube draw face mode cannot take - a DOT3 combine on either unit, two cubes, a cube beside a 3D
  or rectangle texture, two enabled units on a one-TMU board (`fxcf_cube_unit`,
  `fxcube.h:342-356`), a two-sided stencil split or a colour-sum pass - falls through to reason 3
  (`fxdd.c:2188-2212`) and is counted by `skip`'s own counter (`fxtris.c:1495`): the last
  `doom3 totals` line of `shots/icd094_face_retrogl.log`, the face process's, reads
  `0 cube draw(s) dropped`, as does the face process's in `../facesky/shots/fs_face_retrogl.log`;
- the face reasons in the same drop branch (`fxtris.c:1488-1493`), `fxcf_noraster`
  (`fxtris.c:1533-1536`) and `fxcf_layout` (`fxcube.c:887-894`): the `dropped:` counts of the
  `cubeface totals` line above.

The uncounted ones:

1. the vertex stage's whole-draw reject: every vertex outside the same frustum plane
   (`t_vb_vertex.c:318-319`) or user clip plane (`332-333`), or that result replayed for a draw
   whose inputs are unchanged since the stage last ran (`358-359`), returns `GL_FALSE`, after
   which `_tnl_run_pipeline` runs no later stage (`t_pipeline.c:155-159`) - no render start, and
   no part of the draw could be on screen (vertex reuse's replay, `162-163`, was off in the face
   arm; the vertex-program stage's reject, `t_vb_program.c:212-213`, cannot run here: this ICD
   offers vertex programs only under `MESA_FX_ALLOW_VP`, `fxdd.c:2062-2067`, and DOOM 3's console
   in the face capture reads `GL_ARB_vertex_program not found`, `shots/icd094_face_qconsole.log`);
2. an empty vertex buffer (`t_pipeline.c:130`);
3. `fxcfRenderStart`'s two returns before its count (`fxcube.c:872-873`, `899-900`; the source
   calls a render start that finds no cube impossible after `fxcfReady`, `fxcube.c:745`). Both
   leave `fxcf.cube` NULL (`fxcube.c:871`), so any triangle of that draw reaching the binner is
   counted lost (`fxcube.c:744-745`) and any point or line counted (`fxcube.c:819`, `826`) -
   `0 triangle(s) without a face texture`, `0 point/line(s)` above.

So the 240 drew nothing because there was nothing to draw: clipped away whole before rasterization
(1), or in principle (2)/(3), which put no pixel on screen either. They are not back-face-culled
draws: culling is per triangle, after the render start, so a culled draw counts as drawn. **Not a
bug: no cube draw that could reach the screen is lost uncounted, and there is nothing to fix in the
fork.** Comparing the two lines directly would take a face-mode count at the pipeline entry as well
(instrumentation, not a fix).

What the logs add, and what they cannot: the face process has no entry count, so taking 4,752 as
what it submitted rests on that count's stability. All 14 `skip` capture processes in the committed
logs (0.1.93 r5 to 0.1.94, every DOT3 mode, palette policy, compaction and reuse setting tried;
three screenshots each: `../../perf_1215/doom3_093/shots/*_retrogl.log` and `shots/` here) counted
exactly 4,752, and the two timed runs there without screenshots 4,750
(`../../perf_1215/doom3_093/retrogl_after_r2.log`, and the r8 timed cell whose process opens the
`r10_*_retrogl.log` files): across these logs the count changed only with the number of screenshots.
The whole-demo sweep (`../facesky/`, 21 screenshots a run) is a second pair with the same gap: 4,796
dropped, 4,554 drawn - 242. No counter says which exit above each of those draws took. DOOM 3's bump
draws differ the same way between nearly the same two points - 917,737 counted at the entry under
`RETROGL_DOT3=skip`, 902,746-903,430 in the other arms shortly after the render start
(`fxsetup.c:788`, past `fxd3PaletteForDraw`'s own uncounted returns at `773-774` and `778-779`) -
consistent with whole draws being clipped away routinely in this demo, not proof of it. These
counts also move by a few hundred from process to process (the entry count was 917,476 in 0.1.93
r5's `skip` capture, and the five other arms span 684), so the gap of about 14,300-15,000 holds
that variation as well.

## What is proven, and what is not

**Proven on `.124` (one boot):** every cell completed, no freeze, every context destroyed cleanly; the
release's speed is r10's (DOOM 3 at both resolutions, Quake III); the palette speed-up sends 5.6 %
fewer palettes for +0.1 fps; the ICD's own counters show DOOM 3's real states through every 0.1.94
path with nothing dropped, no phantom point/line run (the review's fix), no inexact bias, and
`RETROGL_CUBEMAP=face` drawing 4,512 cube draws (320,114 triangles, 99,172 of them split) with no
drop, no early bin and no stale face; vertex reuse (opt-in) reuses about half the keyed draws
(1,846,524 of 3,557,153) - its speed was measured in `../tnlreuse/` (no gain) and not re-timed here.

**The pictures** (`shots/*.png`; pixel counts off-box, numpy over the committed PNGs): `def` and
`pal0` are the same picture where the demo reached the same frame (frame 300: 5.16 % of pixels
differ by at most 6 levels); `reuse` and `face` are pixel-IDENTICAL at frame 300, and within 5
levels of `def` at frame 900; `nodl` is visibly different (expected); `skip` is the flat look.
At frame 300, though, `reuse` and `face` are both BRIGHTER than `def` and `pal0`: against `def`, 22 %
of the pixels differ, by up to 32 levels (median +15 % on those pixels), every one brighter and none
darker - a brightening, not a moved object - four in five of them in the lower half of the frame and
on lit surfaces (43 % of the pixels whose R+G+B exceeds 60 in `def` changed, 4 % of the near-black
ones). Two switches with nothing in common giving one picture, and `def` and `pal0` agreeing with
each other, point to a light caught at another moment (drift; not proven), not to a difference in
what `reuse` or `face` draw - so "nothing else changed" rests on frame 900 (`face` within 4 levels of
`def`, `reuse` within 5) and frame 1500 (`face` within 7 levels of `def` everywhere outside the
window below).
The demo drifts between captures (at frame 1500 the player's hand differs between `def` and
`reuse`, which draw the same thing), so these are frame-to-frame checks, not a bit-exact proof.

**Not proven - the picture of face mode.** Frames 300/900/1500 hold no sky. At frame 1500 `face`
differs from `def` by more than 8 levels ONLY inside one window at the right edge (x 338-640, y
133-252; up to 33 levels brighter): a light sheen over the window that `def` and `reuse` (identical
to each other there) do not have - most likely a cube-mapped glass reflection drawn face by face, and
the first one on screen. Whether it is RIGHT (no speckles or holes, no bright pixels along the
edges of the additive glass, no mirrored or rotated reflection) has not been judged by eye against a
reference, and no sky has been seen: that needs a capture at frames that look at the sky and at
large glass (impl-icd094.md section 6's picture criteria). Until then face mode stays opt-in and
"not yet seen right on this board".

**Looked at once since** (2026-12-16 ~23:00, the lead, by eye: `shots/icd094_face_640x480_2.png`
against `shots/icd094_def_640x480_2.png`, frame 1500, at the capture's 640x480): the sheen reads as
DOOM 3's cube-mapped glass reflection drawn on the card, with no visible seams or holes at that size
(`docs/v56k-benchmark-plan.md`, resume point 2026-12-16 23:00). That is one frame, by eye, against no
reference picture, and it holds no sky and no large glass: the picture is still not proven.

**Since** (2026-12-17, the whole-demo sweep, `../facesky/README.md`, every 100th frame): where face
mode changes `demo1`'s picture it is glass - this window at frames 1400 and 1500, and a large
interior window at frame 1700, where the room stays visible through the reflection. A lighter band
at that pane's left edge may be a cube-face boundary or that face's content; one frame cannot settle
it. `demo1` has no sky (every sampled frame is indoors), so the sky needs another map. A first
capture at outdoor viewpoints on other maps stopped at a crash of this ICD - DOOM 3 reading a vertex
colour past the end of a buffer (`docs/v56k-benchmark-plan.md`, resume point 2026-12-17 02:15).
The picture is still not proven.

**Not run here:** the optional supervised `auditfix/auditfix_probe.exe` (on-hardware mode never
run), the AA LOD-bias log check (cfg 7, its own boot), anything under AA.

## How to reproduce

From the repo root, with the fleet agent reachable and the box activated (`run_icd094.sh` checks both
DLL md5s first; it reboots `.124` through `safe-reboot.py` for round A):

    bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/run_icd094.sh

It runs round A (`cells_icd094.json`, `v56k_aa_round.py --cfg 5 --no-shots`), round B
(`cells_icd094_r10ref.json`, `V56K_ALLOW_ICD_DOWNGRADE=1`), the six captures
(`../../perf_1215/doom3_093/d3shots_093.py --tag icd094_<arm> --icd <this DLL>
--cvar image_useNormalCompression=1 --env ...`), round C (`cells_icd094_face.json`), stages r10 back,
and prints the cells and `shots.log`; `split_retrogl.py` writes `shots/icd094_totals.txt`. Box time
about 2.5 h. A frame pair is compared with `../../perf_1215/doom3_093/compare_shots.py`'s method
(identical / differing pixels, the largest channel difference, PSNR).

## Off-box: `wine_679f8c11/` - the three harnesses on THIS build, each against r10

All three PASS (`RUNLOG.txt`). `tools/auditfix_wine.sh` gained one check with the review: S2+S3 are six
separate two-sided draws, 4 point/line runs happened - this build's log reads `6 walked twice over one
transform (4 point/line run(s) ...`; `be8b587e`'s (`wine_be8b587e/auditfix/main.icdlog`) reads 8.

## Off-box: `wine_be8b587e/` - the three track harnesses on the release candidate, each against r10

| harness | result |
|---|---|
| `tools/auditfix_wine.sh` | every check passes, r10 shows every defect; `caps:` one line of 47 markers |
| `tools/d3pal_wine.sh` | PASS: `fast` = `0` at every draw (vertices and the card-side palette), r10's stream but for the two fixed steps; vertex-mode palette downloads 20 (`fast`) against 26 (`0`) |
| `tools/tnlreuse_wine.sh` | PASS: the same vertex stream and Glide state with reuse off/on/`doom3`, and r10's with reuse off; under `RETROGL_DOT3=skip` only a palette no draw samples differs (checked draw by draw); reuse counted as expected |

`RUNLOG.txt` keeps the first `d3pal`/`tnlreuse` runs, which FAILED: the merged ICD dropped every
vertex-mode DOT3 draw of both probes (`24 dropped (a unit-0 env, colour mask or lighting the emulation
does not reproduce)`). That is the auditfix group's gate (`fxdoom3.h fxd3_state_served`): the vertex
mode is right only with no R, G or B written, and the probes drew their bump passes with RGBA writes.
DOOM 3's bump pass writes alpha alone under a white colour; `tools/d3pal_probe.c` and
`tools/tnlreuse_probe.c` now draw it that way (r10 runs the same probes), and `tools/tnlreuse_wine.sh`
reads the merged `doom3 totals` line. Re-run with:

    bash voodoo-cleanroom/tools/<auditfix|d3pal|tnlreuse>_wine.sh <abs path of this DLL> <abs outdir> <abs path of r10>

(absolute paths: the runners mount the output directory into docker).

## Files

| file | what |
|---|---|
| `opengl32_retail_v0.1.94_icd094.dll` | the release build, `679f8c11` |
| `run_icd094.sh`, `cells_icd094.json`, `cells_icd094_r10ref.json`, `cells_icd094_face.json` | the `.124` run and its three rounds' cells |
| `round_cfg5/`, `round_cfg5.log` | round A: per cell `results.csv`, `versions.json`, the bench log, `diag/`; `round.json`; the vcr-kmd flight-recorder ring after the round (`ring_cfg5.txt`) |
| `round_r10ref_cfg5/`, `round_r10ref_cfg5.log` | round B (r10, same boot) |
| `round_face_cfg5/`, `round_face_cfg5.log` | round C (`RETROGL_CUBEMAP=face` against the defaults) |
| `shots/`, `shots.log` | the six arms' frames (`icd094_<arm>_640x480_<n>.png`), each run's `qconsole.log` and `C:\retrogl.log` download, `icd094_totals.txt` |
| `run.out` | the script's console: every cell, the captures, the final read-back of r10 |
| `wine_679f8c11/`, `wine_be8b587e/` | the off-box Wine runs above |

**Do not open the 3dfx Control Panel 2.3.0 with this ICD installed**: its 1,536-byte capability list
overflows on this build's 47 markers (1,561 bytes) and it then offers no gated choice. Panel 2.4.2
(`scripts/3dfx/3dfxctl/`, `3dfxctl.exe` `aa48849f`, landed with this release) holds them, but the
share still carries 2.3.0 - and `fxpanel_ensure` puts the share's copy on every 3dfx box - until a
2.4.x panel is published: now 2.4.3 (`b68ca3ac`, 2.4.2 with the Cube maps help saying what face mode
did here), with `push_3dfxctl.py` after its on-box checks (`scripts/3dfx/3dfxctl/DEPLOY.md`).
