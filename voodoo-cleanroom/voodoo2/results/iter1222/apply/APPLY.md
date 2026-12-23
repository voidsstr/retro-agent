# iter1222, Apply stage: our Glide 2 cff8df2d deployed beside Quake II on .243 (2026-12-23)

Voodoo 2 lane of the clean-room stack, `.243` (P54C 166, Windows 98 SE, Voodoo 2 12 MB). This
stage follows Build (`../README.md`) and Measure (`../MEASURE.md`). It did the review's required
fixes, ran the deploy gate and deployed.

**Deployed:** `E:\GAMES\Quake2Win9x\glide2x.dll` is now **cff8df2dc0681bf6608c34b6b32f42da**
(238,606 B) since 2026-12-23 01:07:34. It replaced f469ceea (244,750 B, fork `eb967c4`).
- Source: fork `voidsstr/retro3dfx-glide`, branch **`voodoo2-g3-iter`**, commit **`e2706dd`**
  (on `3184842`, on `voodoo2-g3` `eb967c4`). Pushed to origin at 01:09. `voodoo2-g3` itself is
  untouched (still `eb967c4`).
- Read back after the deploy (01:07:34), after the smoke run (01:09:13) and in the last box
  snapshot (01:20:59).
- **Rollback:**
  `python3 voodoo-cleanroom/voodoo2/tools/deploy_glide243.py ~/.retro-fleet/v2-evidence/2026-12-23/deploy_20261223-010734/glide2x_replaced_f469ceea.dll.original --expect-now cff8df2d`.
  The same file is also in `voodoo-cleanroom/voodoo2/results/deploy_20261223-010734/` on this host
  (git-ignored). Fleetbook change #404.

## The gate

| | condition | result |
|---|---|---|
| (a) | the candidate equals 3dfx pixel for pixel in every black-box scene, the dither job's scenes included | **PASS**: v2iter 3, 21 of 21 frames (triangles 0-14, points and lines 15-20), twice; v2dither, 6 of 6 scenes |
| (b) | Quake II fixed-clock frames within the bar against 3dfx (median 0, at most 11 px > 8), and fewer exact differing pixels than f469ceea in every frame | **PASS**: 0 px in all 28 frames (median 0, max 0); f469ceea 127 / 605 (> 8) as Measure found; fewer in 28 of 28 |
| (c) | speed: B mean >= A mean - A spread, in both conditions | **PASS**: sound 26.025 >= 24.800; renderer only 30.200 >= 29.700 |
| (d) | the review recommends DEPLOY and its required fixes are done | **PASS**, see below |

**(d), read plainly.** The review recommended DO NOT DEPLOY for Measure's candidate 593e9493:
"Deploy only if B mean >= A mean - A spread, or if the lane explicitly adopts parity with 3dfx's
speed as the bar." Its fix 1 asked for a successor with dedicated unpacked setup procs, re-timed.
That successor is cff8df2d, and it meets the first condition, the lane's existing speed rule.
**The parity bar was not adopted.** It was not needed: cff8df2d is faster than f469ceea, not just
level with it. Every required fix is done (next section). 593e9493 still fails (c) in this
stage's timing, exactly as Measure found.

## The review's required fixes

| fix | done |
|---|---|
| 1. Speed: 3dfx's own Glide as a third arm; dedicated unpacked R,G,B(,A) setup procs; re-time; name both cost components in MEASURE.md | Fork `e2706dd`; four arms timed interleaved (below). MEASURE.md "Reading it" names both components, the extra FIFO words and the lost setup procs, as not separated there. This stage isolated the procs (B2 against B); the words are still tangled with the packing arithmetic they replace |
| 2. Points and lines: v2iter scenes with fractional and out-of-range colours; count the calls in the games; say the AA and polygon paths changed and are untested | v2iter 3 (`../../../tools/v2iter`, scene B); g2rec counts of a whole timedemo of each game (`counts/`); `../README.md` says so |
| 3. Half-Life's right edge: capture frame 420's Glide calls through a logging proxy, replay the triangles at x 608-639 through both DLLs, find the cause before claiming more | Captured (round C3), replayed through 3dfx, B2, A and B (rounds R, R2): **the DLLs draw the same calls identically**. The cause is the game's call stream, which varies run to run. Why it varies is open (below) |
| 4. Wording: "never loads / sets the x87 control word" | Reworded in `../README.md` (both places), `tests/python/test_voodoo2_iter.py` and `voodoo-cleanroom/docs/remaining-work.md`; `grHints(GR_HINT_FPUPRECISION)` is named as untested |
| 5. Tests | `tests/python/test_voodoo2_iter1222_measure.py` recomputes MEASURE.md; `tests/python/test_voodoo2_iter1222_apply.py` recomputes this file; the lane pin moved to `e2706dd` and is asserted unpacked there; `voodoo2-g3-iter` pushed |

Not blocking and still open: `Makefile.DJ`, `Makefile.win32` and `Makefile.linux` in the fork
still build Glide 2 cvg packed. The lane builds only with `Makefile.mingw`.

## What `e2706dd` changes

`3184842` turned the packed colour off. The packed build had setup procs of its own for a coloured
triangle; with packing off, every triangle went through the one generic setup proc instead. That
proc walks the vertex's parameter list one entry at a time, so a coloured triangle paid three or
four more turns of the loop per vertex (R, G, B, and A when alpha is iterated).

`e2706dd` gives the unpacked colour procs of its own again:
- one for R, G, B, and one for R, G, B, A, each with and without culling;
- they send those floats to the FIFO straight from the vertex and walk the rest of the list as
  before;
- the triangle-header code picks them from the packet's parameter mask.

They are written to send the chip the same words in the same order as the generic proc. B2's and
B's pictures agree in every v2iter 3 frame and in the replay. `make V2_UNPACKPROCS=0` builds the
generic proc again, and that build is byte-identical to 593e9493. The C triangle setup DLL
(e654b153) and Glide 3 (7611b777) are the same as Build's.

The build record is `candidate_BUILD.txt` here: tree `v2fork-iter @ e2706dd (voodoo2-g3-iter)`,
the P54C audit clean, no 3dfx art signatures.

## Rounds (times EST, the host's clock; deploy hold 23:03 to 01:11)

| round | when | what |
|---|---|---|
| A | 23:04-23:08 | v2iter 3 over 3dfx (twice), B2 (twice), B, A; v2dither over 3dfx and B2 |
| B | 23:11-23:59 | Quake II speed, four arms (28 runs), then the fixed-clock frames (3dfx, B2, 3dfx) |
| C1 | 23:59-00:03 | g2rec in front of 3dfx's Glide: every call of one Half-Life timedemo (its 31 MB log was over the agent's download limit), then a count of one Quake II timedemo (`q2count_stdout.log`) |
| C1b | 00:04-00:06 | the Half-Life timedemo again, counts only |
| C2 | 00:12-00:19 | g2rec, frames 420-425: s1 over 3dfx (done); b2 over B2 (failed, below); s2 over 3dfx (refused: the failed game was still running) |
| C3 | 00:26-00:30 | g2rec over 3dfx, frames 420-423, with state and every texture download and read-back (48 MB log + 116 MB data) |
| R, R2 | 00:39-00:49 | v2play replays of C3 through 3dfx (three times), B2 (twice), A (twice), B (once); E forces the control word to 007f |
| H | 01:00-01:02 | B2 in Measure's Half-Life shot cell (Sc) |
| deploy, smoke | 01:07-01:09 | below |
| restore | 01:10-01:11 | files put back, box snapshot, hold released |

Every run used a clean export of the committed tree. The C3 files were too big for the agent's
`DOWNLOAD` on this box, so they went `E:\V2` -> the share (`S:\_V2TMP`, by a LAUNCHed batch) ->
the host, and both copies were deleted afterwards (`E:\V2` removed, `_V2TMP` checked absent
through `/mnt`).

## Speed: four arms, interleaved (`speed/`)

Quake II demo1 at 640x480 through 3dfx's MiniGL (3dfxgl) on .243. Each arm had one warm-up, then
four timed runs with sound (`s_khz 22`, `s_primary 0`) and two renderer only (`s_initsound 0`),
interleaved A, B, B2, S. Every number comes from each run's `results.json` (`speed/speed_table.md`).

| condition | A f469ceea | B 593e9493 | **B2 cff8df2d** | S 3dfx's GLIDE2X | floor (A mean - A spread) |
|---|---|---|---|---|---|
| sound | 25.700 (spread 0.9) | 24.750 (-3.70 %) | **26.025 (+1.26 %)** | 26.350 (+2.53 %) | 24.800 |
| renderer only | 29.900 (spread 0.2) | 29.050 (-2.84 %) | **30.200 (+1.00 %)** | 30.400 (+1.67 %) | 29.700 |

- Every B2 run beat every B run in both conditions: the dedicated procs are worth 1.275 fps with
  sound and 1.15 fps renderer only.
- B2 is faster than A, so whatever the extra FIFO words cost (two more a vertex for RGB, three for
  RGBA) is less than the packing arithmetic they replace. The two are not separated.
- 3dfx's own Glide 2 is still 0.325 fps (1.2 %) faster with sound and 0.200 fps (0.7 %) renderer
  only.
- **Two stray contacts by this stage** landed inside timed demos: a DIRLIST at 23:28:53 in
  `ap_B2_3` and one at 23:50:08 in `apr_B2_2` (both B2). The rule holds with those two cells left
  out (`test_speed_rule_holds_without_the_two_cells_this_stage_touched`). Every other contact in
  the log is the host's own services (chat, dashboard, autodeploy), and they reached the runs of
  every arm (`speed/speed_table.md`, `speed/speed_analysis.json`, `contacts/`).

## Pictures

- **v2iter 3** (`v2iter3/`, V2ITER 3, md5 5c135027): B2, a B2 repeat and B equal 3dfx's frames by
  checksum in all 21; f469ceea in 2. Scene B (frames 15-20) draws points and lines with
  fractional and out-of-range colours (255.5, 255.999, 256, 300, -0.5, -10). There f469ceea is
  wrong in about 72,000 pixels a frame, in every point and line region, by up to a channel's whole
  range (mostly green and blue). So the packed point and line path of the build deployed until now
  was broken well beyond the rounding. B2 draws them as 3dfx does.
- **v2dither** (`dith/`): B2's six scenes equal 3dfx's.
- **Quake II, fixed clock** (`q2shots/`): B2 against 3dfx is 0 pixels in all 28 frames. 3dfx
  against itself is 0, and against Measure's 3dfx run 0. f469ceea against 3dfx is a median of 127
  pixels > 8 and a max of 605, as Measure found.

## Points, lines, AA and polygons in the games (`counts/`)

g2rec (2dc4b006) went in front of 3dfx's Glide (renamed `G2NEXT.DLL`) for one whole timedemo of
each game, in count mode:

| game | swaps | grDrawTriangle | points, lines, AA, polygons (14 entry points) |
|---|---|---|---|
| Half-Life (v2hl1) | 2,542 | 3,513,700 | 0 |
| Quake II (demo1) | 805 | 2,499,800 | 0 |

The unpacked colour also changed the AA paths (`grAADraw*`) and the polygon paths
(`grDrawPolygon*`, `grDrawPlanarPolygon*`). **Those are untested**, and neither game calls them.
v2iter 3 tests points and lines.

## Half-Life's right edge (review fix 3)

Measure found one Half-Life departure left: the right edge (x 608-639) of shots 419-421, which
593e9493 doubled.

**1. The capture.** g2rec (`raw/hlcap`, kept on the host) logged every Glide call of frames
420-423 over 3dfx's Glide, with the state calls before them and every texture download and
read-back (round C3). Half-Life takes its shot 420 with `grLfbReadRegion(0, 0, 640, 480)` at the
start of frame 423, so the call stream holds the frame and the game's own picture of it.

g2rec cannot run in front of OUR Glide. It imports 31 `pci*`/`pio*` names that 3dfx's GLIDE2X
exports and ours do not. With our DLL behind it, 3dfx's MiniGL fails to start Glide and
Half-Life says "The selected OpenGL mode is not supported" (round C2 b2, `hlcap/20261223-001534_c2b2`).
The dialogs were closed by their own buttons and the game folder restored (`hlrun --restore-from`).
So only 3dfx's side of a game run can be recorded.

**2. The replay** (`replay/`, `../../../tools/v2play`). v2play's converter turned C3 into a
script of 31,794 calls: the texture downloads and state in force when frame 420 starts, then every
call of frames 420-423.
- Before frame 420 it left out 37,128 texture downloads that a later download overwrites, and
  330,343 state calls that a later call of the same setter supersedes.
- It does not replay the 4 `grBufferNumPending` queries or the 1 `guFogGenerateExp`.

The script was played through each DLL on .243. Each run read the game's picture back at the same
point, and read the band x 608-639 back after each triangle of frame 422 that reaches it (71
reads).

| run | DLL | the game's picture of frame 422 (307,200 px) |
|---|---|---|
| d_3dfx, d_3dfx2, d2_3dfx, e_3dfx | 3dfx | equal to the game's own read-back (md5 77bea507), every time |
| d_b2, e_b2 | **B2 cff8df2d** | **equal** |
| d2_b | B 593e9493 | equal |
| d_a, e_a | A f469ceea | 55 px differ (6 > 8), x 165-178, y 191-232: the packed colour, nowhere near the edge |

- **E** forced every call to run under control word 007f (24-bit). Every DLL gave the same result
  as under 027f. V2PLAY's own log shows 027f at every frame mark for 3dfx and B2 alike.
- In the band, columns 608-638 are equal for every DLL after every one of the 71 reads.
  Column 639 is the fault below, which is ours and in every build.

**So the DLLs draw the same calls identically, B2 included, and the departure is not in how our
Glide draws them.**

**3. The game's calls vary from run to run.** C2 s1 and C3 both recorded 3dfx's Glide on the same
demo. Triangle by triangle (`replay/tricmp_s1_vs_c3.json`, `tools/tricmp.py`):
- The same triangles with the same vertices in frames 420-422 (5,910, 5,910 and 5,909). The only
  vertex difference is in two words a vertex carries per TMU that the game leaves uninitialised and
  this texture mode never reads.
- The first TMU's textures are the same for every triangle.
- **The lightmaps differ:**
  - 237, 237 and 240 triangles take their lightmap (the second TMU's texture) from a different
    address;
  - that includes 17 of the 70-73 triangles that reach x 608-639, in each frame;
  - in frame 420, two lightmap downloads carry different texels.
- The two shot 420s differ in 594 pixels > 8 (x 83-633, y 10-472), 176 of them at x 608-639
  (`replay/shots420_s1_vs_c3.json`).

Both runs had g2rec in front, which slows the game: 17.5 fps for s1, 6.3 fps for C3 with dumps.
Without it, 3dfx against itself is 43-77 pixels at shots 419-421 (Measure's three 3dfx runs).

**4. B2's own game run** (round H, `hl/`). Measure's cell Sc, with B2 beside `hl.exe`: 1,102
frames, no dialog, the game folder and registry restored, the trace showing our DLL opened 640x480
with 3 colour buffers. Like Measure's cells, it is a shot run: its 17.67 fps is not a timing, and
3 of the runner's polls may have landed inside the demo (Measure's had 1 and 2).

`hl/hl_table_B2.md`, pixels > 8 of 307,200:

| | shots 419 / 420 / 421 | median / max of 24 shots |
|---|---|---|
| **B2 vs 3dfx (Measure's newest)** | **263 / 258 / 271** | **1.0 / 271** |
| Measure: A f469ceea vs 3dfx | 286 / 286 / 289 | 1.0 / 289 |
| Measure: B 593e9493 vs 3dfx | 393 / 406 / 424 | 1.5 / 424 |
| Measure: 3dfx vs 3dfx | 53 / 43 / 53 | 1.5 / 53 |

At x 608-639 (`hl/cmp/hl_right_edge_f419_421_B2.json`):
- B2 departs in 187 / 206 / 212 pixels, mostly brighter than 3dfx (in shot 419, green is
  brighter in 137 of the 187);
- A departs in 173 / 172 / 173, and in none of the same pixels as B2;
- Measure's B departs in 336 / 373 / 387, sharing 154 / 177 / 187 with B2.

**Conclusion.**
- Over the whole frame, B2's departure in Half-Life is below A's and B's. At the edge it is a
  little above A's (187-212 against 172-173 pixels). It is still above 3dfx's own run-to-run
  floor.
- Given the same calls, B2 and 3dfx draw the same picture (the replay). So in those frames the
  departure is not in how B2 draws.
- The game's calls are not the same from run to run: two 3dfx runs got different lightmaps. Most
  likely they differ more when our DLL is loaded. **That is an inference, not a measurement:** our
  side of a game run could not be recorded.
- **Why the calls differ is open.** Candidates, none tested:
  - timing;
  - memory layout;
  - the answers to queries the replay does not repeat. Half-Life calls `grBufferNumPending` 2,539
    times in a timedemo; 3dfx answered 0 at all four calls in frames 420-423.
- Measure's B and 3dfx ran Half-Life's shot runs at the same speed (17.975 and 17.812 fps), so
  speed alone does not explain it.
- Recording our side needs a recorder that loads in front of our Glide.
- **No equivalence is claimed beyond the tested scenes and the replayed frames.**

## A read-back fault found on the way: our grLfbReadRegion drops a column

This is in the fork's own GPL read path (`glfb.c`). It is the same in A, B and B2 and has nothing
to do with the colour change. It is not fixed here.

- **The case:** with three colour buffers, when the buffer read is the third one, a
  `grLfbReadRegion` of x 608, width 32 (which starts 64 bytes into a 128-byte block) copies 31
  pixels a row. The region's last column is never written: it stays whatever the caller's buffer
  held, 0 in v2play.
- **3dfx's Glide** returns all 32 pixels.
- **What it touched:** in the replay, column 639 differed in 13,279 pixel reads, ours always 0,
  for every one of our builds.
- **Whole-frame reads are not affected** (x 0, width 640, which is what Half-Life's and Quake II's
  screenshots use). Every picture comparison above stands.

## The FPU (review fix 4)

- No call v2iter made left the control word changed, in 3dfx's Glide or ours (Build stage). The
  output did not depend on it: 3dfx's frames are the same under all six words tried, and the replay
  is the same under 027f and 007f.
- **`grHints(GR_HINT_FPUPRECISION)` was not tested.** Half-Life never sends it: all 437,641
  `grHints` calls in C3's session are `(0, 0x10)`, the ST-W hint. Quake II's 3,617 `grHints` calls
  were counted, but their arguments were not recorded.

## Deploy and smoke

- **01:07:33-34:** `deploy_glide243.py <B2> --expect-now f469ceea` (`deploy_stdout.log`):
  1. it checked that QUAKE2.EXE was not running;
  2. it read the old file (f469ceea, 244,750 B) and kept it in `results/deploy_20261223-010734/`;
  3. it uploaded B2 and read it back: `f469ceea -> cff8df2d - OK`.
- **01:07:40-01:08:50, the smoke run:** a clean export ran
  `v2run.py --game-dir E:\GAMES\Quake2Win9x --gl-driver 3dfxgl --dll keep --dll3 keep --cvar s_khz=22 --cvar s_primary=0`
  (`smoke/`, `smoke_stdout.log`). Result: renderer "3Dfx Interactive Voodoo^2(tm)", 688 frames in
  26.4 s = 26.1 fps, no dialog, nothing wedged, nothing unverified.
- **How we know cff8df2d drew it:**
  - `--dll keep` stages nothing, so `glide: {}`;
  - the game folder held cff8df2d when read back before the run (01:07:34) and after it
    (01:09:13), and nothing wrote it in between;
  - 3dfx's MiniGL loads the game folder's `glide2x.dll` first;
  - the run left our flight recorder's `trace.log` (`grSstWinOpen ok: 640x480, 3 colour buffer(s), 1 aux`).
    Only our builds write one; 3dfx's 3.02.02 writes nothing.
- **01:09:** fork pushed (`voodoo2-g3-iter` -> `e2706dd`, a new branch on origin).
- **01:09:52:** fleetbook change #404 logged, with the rollback.

## The box, left as found (`state/`)

`state/pre_230348.json` (23:03, before the stage) against `state/final_012059.json` (01:20):
- **`E:\GAMES\Quake2Win9x\glide2x.dll`**: f469ceea -> **cff8df2d**, the deploy.
- **`E:\GAMES\Quake2Win9x\baseq2\autoexec.cfg`**: 5,298 -> 5,186 B. **Not this stage.** The host's
  favourites service (`retro-gameindex`) skipped .243 for the whole hold ("deployhold.py holds
  192.168.1.243") and, on its first pass after the release, wrote its current server list there
  at 01:11:28 (01:11:46 by the box's clock: `quake2 q2 wrote 4 servers`). That is its routine job
  and was left alone. The
  snapshot under the hold at 01:10:20 (`state/final_011020.json`) still had the file as found.
- **Everything else is the same:** processes, dialogs (none), the Quake II and Half-Life
  folders, `C:\V2`, `E:\` (`SAVE`, `GAMES`, `t3vvtk05`), the Half-Life settings and the system
  Glides.
  - These files were put back after the game runs rewrote them, each read back:
    - Quake II's `config.cfg` (0483ad1f, 3,450 B);
    - its `qconsole.log` (2a0b4173, 4,200 B: Measure's last Quake II run, the last one before
      this stage);
    - `C:\V2\RUN.BAT` (427f5815, 268 B) and `C:\V2\T.LOG` (369857c4, 8,034 B), as Measure left
      them.
- The TIMER9X console window is the box's own and was there before.
- The hold was released at about 01:11. A second 15-minute hold covered the 01:20 read-only
  snapshot, and that hold was released too (`deployhold.py show`: no hold).

## Files

| file | what |
|---|---|
| `candidate_BUILD.txt` | build record of cff8df2d (tree `v2fork-iter @ e2706dd`) |
| `v2iter3/`, `dith/` | round A: compare, run records, PNGs (3dfx's frames, A's points and lines, difference maps) |
| `speed/` | round B: 28 runs, `speed_table.md`, `rule.json`, `speed_analysis.json` (contacts per demo) |
| `q2shots/` | round B: fixed-clock runs, `cmp/`, `q2_fixed_table.md` |
| `counts/` | g2rec call counts of a whole Half-Life and Quake II timedemo |
| `hlcap/` | rounds C1-C3: the runner records (the logs themselves are in `raw/hlcap`) |
| `replay/` | rounds R and R2: `playD/E.json` (the scripts), `cmpD/D2/E.json`, `band_cols.json`; the two 3dfx recordings compared: `tricmp_s1_vs_c3.json` (per triangle), `g2cmp_s1_vs_c3.json` (per line, addresses normalised), `shots420_s1_vs_c3.json` |
| `hl/` | round H: the B2 Half-Life run, `cmp/`, `hl_table_B2.md` |
| `deploy_stdout.log`, `smoke/`, `smoke_stdout.log` | the deploy and its smoke run |
| `state/` | box snapshots |
| `contacts/` | host contacts seen in the agent log during the stage, and the hold refresher's log |
| `tools/` | this stage's helpers (box state, contacts, tables, g2rec count and compare: `g2count.py`, `g2cmp.py`, `tricmp.py`) |
| `round*.log`, `*_stdout.log` | round logs |
| `raw/` | not committed. g2rec logs, replay frames, duplicate PNGs, game shots. Also kept in `~/.retro-fleet/v2-evidence/2026-12-23/iter1222-apply/` with the DLLs |

Tests: `tests/python/test_voodoo2_iter1222_apply.py` (this file) and
`tests/python/test_voodoo2_iter1222_measure.py` (MEASURE.md).
