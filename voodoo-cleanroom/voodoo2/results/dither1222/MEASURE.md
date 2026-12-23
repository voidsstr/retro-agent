# The dither fix on `.243`: speed and pictures against the deployed Glide and 3dfx's

**Date:** 2026-12-22, 17:43-18:44 host time (the box's clock runs 19 s ahead).
**Lane:** Voodoo 2, clean-room stack.
**Box:** `.243` (Compaq Deskpro 2000, P54C 166, Windows 98 SE, Voodoo 2 12 MB,
Cirrus 2D), one boot, agent 1.106.2.
**What was measured:** the candidate from [README.md](README.md). It is fork
`voidsstr/retro3dfx-glide`, branch `voodoo2-g3-dither`, commit `eb967c4`.

| arm | Glide 2 | where it came from |
|---|---|---|
| **A** | ours, `79b8644c26571c85756c4f34fac4cab7` | the build deployed in `E:\GAMES\Quake2Win9x` (fork `9b594e6`) |
| **B** | ours, `f469ceea753904b1264f3597b2ec7bfc` | the candidate (fork `eb967c4`), 244,750 B like A |
| **3dfx** | 3dfx 3.02.02 `GLIDE2X.DLL`, `33688d39` | Quake II: through our `g2shot` capture proxy. Half-Life: the system copy |

**Nothing was deployed**, here or in the Apply stage after it: during both,
Quake II's `glide2x.dll` stayed `79b8644c`. B misses the lane's picture bar in
Quake II (section 2), and that was a deploy gate. The coordinator deployed B
afterwards (2026-12-22 20:07), because it beats the deployed build in every
picture measured here and is no slower; see "Deploy decision" in
[README.md](README.md).

**How the runs were made**
- The runners were `v2run.py`/`v2batch.py` and `hlrun.py`/`hlbatch.py` from a
  clean `git archive` of `05b497e0`, the worktree HEAD when the stage began.
- Nothing under `voodoo-cleanroom/voodoo2`, `scripts/fleet` or `client`
  changed between that commit and this one.
- The working tree's modified `v2run.py`/`v2batch.py` (another job's) were not
  used.
- Every number below is recomputed from the files under
  [`measure/`](measure/).

## Verdict

| question | answer |
|---|---|
| Is the candidate slower? (B mean >= A mean - A spread) | **No.** With sound: 25.525 >= 24.925. Renderer only: 29.80 >= 29.50 |
| Is either arm faster? (strict rule: every run of one above every run of the other) | **No**, in both conditions |
| Quake II pictures: does B meet the bar (median 0, at most 11 of 307,200 px, > 8 in a channel)? | **No.** Median **127**, max **605** with a fixed frame clock. A: median 15,313, max 48,106. 3dfx against itself: 0 in every frame |
| Half-Life pictures: does B meet the bar? | **No.** Median **2.5**, max **340**. A: median 26.5, max 615. **3dfx against itself also fails:** median 2, max 77 |
| The Half-Life glows (the reason for the fix) | **Fixed in the two crops measured** (f360, f420): there B differs from 3dfx exactly as much as 3dfx differs from itself, 0 px by more than 8 (A: 57 and 272). **Not at every light:** at two other lights in f419-421, B alone departs (26-30 and 59-66 px > 8, gaps up to 32), and at a third in f359-361 (2-7 px). See "The f419-421 excess" |

The candidate removes the dither difference: in Quake II, 99 % of the pixels
that differed from 3dfx's no longer do.

**What is left in Quake II is not dither.** It is one 565 step, almost always
DOWN in red and green, on Quake II's vertex-coloured models and particles only.
The world, the HUD and the full-screen blends are exact.

**In Half-Life two things are left.**
- In frames 419-421, both our builds depart on runs of lit wall pixels at the
  right edge.
- B alone departs at three lights: two in f419-421 and one in f359-361. Over
  each light it is darker in red on average.

The causes are not known yet; see "What is left in Quake II" and "The f419-421
excess" below.

## 1. Speed: Quake II demo1 timedemo

**The cell** is the lane's standard (as in `plans/deploy1221.json`):
- `E:\GAMES\Quake2Win9x`, 640x480, MiniGL 1.48 as staged (`3dfxgl.dll`
  `4cfb7da7`), glide3x left in place (`--dll3 keep`), `demo1`, 688 frames;
- with sound as the launcher sets it (`s_khz 22`, `s_primary 0`), and
  renderer only (`s_initsound 0`);
- plan `measure/plans/dith1222speed.json`, batch
  `measure/speed/batch.log`, 17:47:32-18:09:22.

**The order:**
- one untimed warm-up per arm;
- with sound, A B B A B A A B;
- renderer only, A B B A.

Timed cells used `--poll 90`, so the runner made **no** contact with the box
during any timed demo.

**Which DLL drew each run**, from its own records:
- `v2run.py` uploads the arm's DLL as the game-local `glide2x.dll` and reads it
  back. The `md5` in the table is that read-back.
- Our Glide writes a trace (`C:\V2\T.LOG`) and 3dfx's does not. All 14 runs
  logged **250** trace lines.
- The renderer was `3Dfx Interactive Voodoo^2(tm)` at 640x480 every time.
- `unverified` was empty and there was no `restore_error`.
- The game folder held `79b8644c` before and after every run.

**Host contacts during each demo** were seen from the host side (`ss`, every
0.5 s) and placed with an anchor good to +-0.27 s
(`measure/speed/speed_analysis.json`; raw log in `measure/contacts/`):
- **chat** = the chat daemon (pid 2872) renewing its `PROMPT_WAIT` long-poll,
  about every 30.5 s;
- **autodeploy** = `retro-autodeploy` discovery, AUTH + PING every 90 s. Its
  log says "leaving it alone" for the held box each time, but it still connects;
- **dashboard** = `retro-dashboard-collector`, AUTH only, about every 49 s;
- **runner** = `v2run.py`'s own polls (warm-ups only).

### Runs

| # | cell | arm | glide2x read back | condition | timed | fps | s | runner polls in demo | host contacts in the demo (host clock) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | d22wA | A | 79b8644c | sound | warm-up | 25.8 | 26.7 | 7 (every 4 s) | chat 17:48:20, dashboard 17:48:28 |
| 2 | d22wB | B | f469ceea | sound | warm-up | 25.8 | 26.7 | 7 (every 4 s) | dashboard 17:49:17, chat 17:49:21, autodeploy 17:49:34 |
| 3 | d22A1 | A | 79b8644c | sound | yes | 25.7 | 26.8 | 0 | chat 17:50:22 |
| 4 | d22B1 | B | f469ceea | sound | yes | 25.8 | 26.7 | 0 | chat 17:52:22 |
| 5 | d22B2 | B | f469ceea | sound | yes | 25.8 | 26.7 | 0 | chat 17:53:53 |
| 6 | d22A2 | A | 79b8644c | sound | yes | 25.7 | 26.8 | 0 | chat 17:55:23 |
| 7 | d22B3 | B | f469ceea | sound | yes | 25.5 | 26.9 | 0 | chat 17:56:54, autodeploy 17:57:13 |
| 8 | d22A3 | A | 79b8644c | sound | yes | 25.9 | 26.6 | 0 | autodeploy 17:58:43, chat 17:58:55 (at the edge) |
| 9 | d22A4 | A | 79b8644c | sound | yes | 25.2 | 27.4 | 0 | autodeploy 18:00:21, chat 18:00:26 |
| 10 | d22B4 | B | f469ceea | sound | yes | 25.0 | 27.6 | 0 | autodeploy 18:01:51, chat 18:01:56 |
| 11 | d22rA1 | A | 79b8644c | renderer only | yes | 29.7 | 23.2 | 0 | autodeploy 18:03:21, chat 18:03:26 |
| 12 | d22rB1 | B | f469ceea | renderer only | yes | 29.7 | 23.2 | 0 | chat 18:04:58 |
| 13 | d22rB2 | B | f469ceea | renderer only | yes | 29.9 | 23.0 | 0 | autodeploy 18:06:30 (at the edge) |
| 14 | d22rA2 | A | 79b8644c | renderer only | yes | 30.1 | 22.8 | 0 | chat 18:08:30 |

Quake II prints seconds to 0.1, so every fps figure is quantised to about 0.1.

### Means and the rule

| condition | A runs | A mean | A spread | B runs | B mean | B spread | B mean >= A mean - A spread? | every B above every A? | every A above every B? |
|---|---|---|---|---|---|---|---|---|---|
| sound | 25.7, 25.7, 25.9, 25.2 | **25.625** | 0.7 | 25.8, 25.8, 25.5, 25.0 | **25.525** | 0.8 | yes (25.525 >= 24.925): **not slower** | no | no |
| renderer only | 29.7, 30.1 | **29.90** | 0.4 | 29.7, 29.9 | **29.80** | 0.2 | yes (29.80 >= 29.50): **not slower** | no | no |

The dither bits cost nothing measurable. The two arms differ by 0.1 fps, one
quantum, in both conditions.

**The A4/B4 pair (runs 9 and 10, 18:00-18:02) was slow for both arms**
(25.2, 25.0). This is not explained. The same contacts (an autodeploy PING
plus a chat turnover) fell inside run 8, which was the fastest (25.9).

## 2. Quake II pictures

**The runs:**
- `v2run.py --shots`, untimed, with the same cell as above (`s_initsound 0`,
  `FX_GLIDE_NO_SPLASH=1`).
- The 3dfx arm stages our `g2shot` proxy (`d79d30c0`) as `glide2x.dll`, with
  3dfx's `GLIDE2X.DLL` beside it as `G2STOCK.DLL` (`33688d39`, from
  `Files\Drivers\3DFX\Win9x\voodoo2-30202-fleet`).
- Every 3dfx run's trace reads `g2shot: proxy for
  E:\GAMES\QUAKE2WIN9X\G2STOCK.DLL, first swap; 32 capture(s) armed`. That is
  3dfx's DLL drawing behind a recorder that only reads the frame back.
- A and B runs logged 277 trace lines, with the read-back md5 of their arm.
- Every run played 688 frames and got all its shots. `unverified` and `wedged`
  were empty, and the folder held `79b8644c` again afterwards.

**Choosing the frames:**
- Two 3dfx runs shot 64 sparse frames across the demo
  (`measure/q2shots/explore/`, sheets `measure/png/q2_explore*.png`).
- The windows chosen (3dfx swap numbers):
  - **268-274**: sparks, the damage flash and the HUD pickup text "Armor Shard";
  - **331-337**: the explosion model, a monster and the weapon;
  - **520-526**: a full-screen gold blend;
  - **594-600**: the damage flash and blood.
- No water surface appeared in any of the 64 sampled frames, so no window has
  one.

**Frame numbering:** 3dfx's runs count one more swap before the demo. Content
matching finds +1 for every frame (`q1shots.py`'s offset and
`tools/shotmatch.py` agree). So our frame *n* is compared with 3dfx's frame
*n+1*.

**Why two sets.**
- First set, free-running clock (as a timedemo runs): `d22s*`, 18:14-18:21.
- Second set, a fixed frame clock (`--late fixedtime=100`): `d22f*`, 18:22-18:29.
- **Why the fixed clock is needed:** Quake II's dynamic lights fade by real
  frame time. Under `g2shot` the 3dfx runs ran at 19.6-19.9 fps and ours at
  20.3-20.8, so the same frame shows a different stage of a muzzle flash.
- With `fixedtime` that difference is gone. 3dfx's fixed and free runs differ
  from each other by a median of 1,208.5 px by more than 8, max 43,659
  (`measure/q2shots/cmp/q2_3dfx_fixed_vs_free.json`).
- **The fixed set is the comparison that counts.**

**The metric:** a pixel counts when any channel differs by more than 8 out of
255, as in [`../hl1222`](../hl1222/README.md). "any" counts every differing
pixel, which is what `tools/shotmatch.py` reports.
`q1shots.py compare` and our `measure/tools/shotcmp.py` give identical
per-frame counts.

### Fixed frame clock: pixels of 307,200 differing from 3dfx's Glide

| our frame | 3dfx frame | A 79b8644c: > 8 | A: any | A max gap | **B f469ceea: > 8** | B: any | B max gap | 3dfx run 2 vs run 1: any |
|---|---|---|---|---|---|---|---|---|
| 267 | 268 | 17428 | 151830 | 17 | **431** | 2098 | 9 | 0 |
| 268 | 269 | 14683 | 130842 | 17 | **99** | 2951 | 9 | 0 |
| 269 | 270 | 24487 | 104720 | 17 | **318** | 2105 | 9 | 0 |
| 270 | 271 | 47518 | 139854 | 17 | **605** | 2518 | 9 | 0 |
| 271 | 272 | 15943 | 132281 | 25 | **62** | 2872 | 9 | 0 |
| 272 | 273 | 21727 | 99421 | 17 | **260** | 1713 | 9 | 0 |
| 273 | 274 | 48106 | 179985 | 33 | **99** | 1354 | 17 | 0 |
| 330 | 331 | 5988 | 57497 | 17 | **83** | 951 | 9 | 0 |
| 331 | 332 | 6121 | 55587 | 17 | **109** | 1323 | 9 | 0 |
| 332 | 333 | 5627 | 52448 | 16 | **249** | 2050 | 9 | 0 |
| 333 | 334 | 5341 | 50572 | 17 | **273** | 2933 | 9 | 0 |
| 334 | 335 | 5022 | 49964 | 17 | **244** | 2229 | 9 | 0 |
| 335 | 336 | 5293 | 47958 | 17 | **169** | 1256 | 9 | 0 |
| 336 | 337 | 5241 | 49622 | 17 | **145** | 978 | 9 | 0 |
| 519 | 520 | 8548 | 113425 | 17 | **65** | 634 | 17 | 0 |
| 520 | 521 | 3980 | 40717 | 9 | **85** | 914 | 9 | 0 |
| 521 | 522 | 4326 | 45435 | 9 | **268** | 2180 | 9 | 0 |
| 522 | 523 | 28651 | 129335 | 17 | **195** | 2097 | 9 | 0 |
| 523 | 524 | 21209 | 140886 | 17 | **150** | 1358 | 9 | 0 |
| 524 | 525 | 28593 | 127114 | 17 | **153** | 1755 | 9 | 0 |
| 525 | 526 | 20884 | 140136 | 17 | **157** | 1788 | 9 | 0 |
| 593 | 594 | 3684 | 45256 | 17 | **101** | 1067 | 9 | 0 |
| 594 | 595 | 21794 | 159945 | 17 | **21** | 381 | 9 | 0 |
| 595 | 596 | 12310 | 141832 | 17 | **10** | 272 | 9 | 0 |
| 596 | 597 | 18352 | 131488 | 24 | **9** | 177 | 9 | 0 |
| 597 | 598 | 22925 | 161182 | 25 | **11** | 270 | 17 | 0 |
| 598 | 599 | 22608 | 172862 | 25 | **67** | 878 | 9 | 0 |
| 599 | 600 | 9031 | 165009 | 25 | **96** | 1191 | 16 | 0 |

**Summary of the table:**
- **A:** median > 8 = 15,313, max 48,106 (frame 273); median any = 128,224.5.
- **B:** median > 8 = **127**, max **605** (frame 270); median any = 1,356,
  max 2,951.
- **3dfx run 2 against run 1:** 0 in all 32 frames, by both metrics. 3dfx's
  frames repeat exactly, so the bar is reachable here.

**`tools/shotmatch.py`** (R1/R2 = the two 3dfx runs, M = the arm; verdicts in
`measure/q2shots/cmp/shotmatch_*`):
- **B:** 28 clean frames, 0 ambiguous, 4 edge, **84,586** differing pixels,
  FAIL. That is 2 x 42,293, because M1 and M2 are the same run; the
  per-frame counts equal the "any" column above.
- **A:** 19 clean, **9 ambiguous**, 3,229,052 (2 x 1,614,526) differing
  pixels, FAIL. A's
  dither changes so much of the frame that content matching cannot pick its
  counterpart in 9 frames.

### Free-running clock (the timedemo's), for reference

| our frame | A: > 8 | **B: > 8** | B: any | B max gap |
|---|---|---|---|---|
| 267 | 23386 | **7050** | 19908 | 198 |
| 268 | 21560 | **5278** | 9005 | 182 |
| 269 | 26744 | **4170** | 7184 | 165 |
| 270 | 50630 | **3555** | 7194 | 115 |
| 271 | 19704 | **2629** | 6408 | 99 |
| 272 | 22653 | **1317** | 4039 | 82 |
| 273 | 48114 | **190** | 1567 | 25 |
| 330 | 32208 | **27643** | 55224 | 255 |
| 331 | 5861 | **146** | 1582 | 9 |
| 332 | 5493 | **236** | 2391 | 9 |
| 333 | 5022 | **185** | 1977 | 9 |
| 334 | 4937 | **253** | 2210 | 9 |
| 335 | 5245 | **101** | 742 | 9 |
| 336 | 5297 | **119** | 907 | 9 |
| 519 | 10342 | **2800** | 10301 | 24 |
| 520 | 3949 | **87** | 841 | 9 |
| 521 | 4380 | **217** | 1992 | 9 |
| 522 | 28652 | **193** | 2108 | 9 |
| 523 | 21239 | **155** | 1369 | 9 |
| 524 | 28593 | **153** | 1755 | 9 |
| 525 | 20884 | **157** | 1788 | 9 |
| 593 | 4138 | **575** | 1639 | 214 |
| 594 | 21927 | **191** | 619 | 157 |
| 595 | 12451 | **177** | 544 | 124 |
| 596 | 18466 | **166** | 455 | 91 |
| 597 | 22986 | **94** | 498 | 41 |
| 598 | 22646 | **133** | 1432 | 28 |
| 599 | 9033 | **103** | 1223 | 17 |

**Summary:**
- **A:** median 20,294, max 50,630.
- **B:** median 190.5, max 27,643 (frame 330, where a muzzle-flash dynamic light
  is at a different stage).
- The gaps of 25-255 here are the lighting-time effect described above. They
  are gone in the fixed set, where no gap exceeds 17.

### What is left in Quake II (B against 3dfx, fixed clock)

`measure/tools/residual.py` gives the following
(`measure/q2shots/cmp/q2_fixed_B_residual.json`). Maps and crops are in
`measure/png/`:
- `q2_fixed_f270_f334_f523_candidate_residual_map.png`;
- the 4x crops `q2_f270_particles_x4.png`, `q2_f334_explosion_x4.png`,
  `q2_f334_weapon_x4.png` and `q2_f523_screenblend_x4.png`.

**Where it is.** The 42,293 differing pixels (28 frames) are all on two kinds
of surface:
- the vertex-coloured alias models: the weapon, the monster, gibs and the
  explosion model;
- particles.

The world, the HUD, the pickup text and the full-screen blends (the damage
flash, frame 523's gold blend) are **exact**: a mean step of 0.000 in every
channel away from those surfaces.

**What it is.** Exactly one 565 step, nearly always downward:

| channel | down 2+ | **down 1** | 0 | up 1 | up 2+ |
|---|---|---|---|---|---|
| R | 31 | **13,904** | 28,165 | 193 | 0 |
| G | 2 | **25,089** | 16,859 | 343 | 0 |
| B | 0 | 1,757 | 38,134 | 2,402 | 0 |

**Mean step against 3dfx** (R, G, B in 565 steps):

| | near those surfaces | everywhere else |
|---|---|---|
| B | -0.017, -0.031, +0.001 | exactly 0 |
| A | +0.043, +0.060, +0.051 | +0.066, +0.102, +0.044 (A is brighter everywhere) |

**Reading it:**
- This is not a dither pattern. It is a consistent truncation in red and green
  where an iterated vertex colour (or a blend on top of one) is involved.
- The black-box test in [README.md](README.md) found no difference, but its
  scenes used no fractional per-vertex colours.
- **Cause not known.** The candidates are colour-iterator setup or rounding,
  and the blend inputs of textured, vertex-coloured triangles.
- The next black-box scene should be fractional Gouraud colours under
  `GR_COMBINE_FUNCTION_SCALE_OTHER` with texture, with and without blending.

## 3. Half-Life pictures

**The runs:**
- `hlrun.py` through `hlbatch.py`, clean export: demo `v2hl1` (`70d6dba4`),
  `hl.exe -gl -gldrv 3dfxgl.dll`, MiniGL 1.45 (`d3d7c67f`), 640x480x16,
  `-nosound`, `host_framerate 0.04`.
- Shots are the game's own `snapshot` at the 24 frames the `hl1222` campaign
  used.
- Pictures do not depend on the clock here, so polls only affect the (unused)
  fps.

| run | Glide | what drew it | fps (shot run, not a timing) | frames | result |
|---|---|---|---|---|---|
| `batch_20261222-183127_d22hl/…183127_Sa` | 3dfx system `GLIDE2X.DLL` | no game-local Glide before or after (`root_dlls_after` empty) | 17.844 | 1102 | 24 shots, console quit, no dialog |
| `batch_20261222-183127_d22hl/…183358_Sc` | candidate | game-local `glide2x.dll` read back as `f469ceea`, 249 trace lines | - | (898) | **INVALID, not used** (below) |
| `batch_20261222-183911_d22hl2/…183911_Sc` | candidate | game-local `glide2x.dll` read back as `f469ceea`, 249 trace lines | 17.714 | 1102 | 24 shots, console quit, no dialog. Run with `--quiet-for 70 --poll 15` |

**Leftover check (the rerun):** passed.
- `root_dlls_after` was empty and `game_local_after` was `{glide2x.dll: null}`,
  so the candidate is gone from the game folder.
- The seven `EngineMode*`/`Screen*` registry values and `config.cfg` were
  restored, and the pre-existing `qconsole.log` was put back.
- No dialog was up afterwards.

**The stopped run (18:33):**
- The WON `hl.exe` launcher window appeared during the run: "Half-Life",
  640x480, three owner-drawn buttons, later "&New game".
- `hlrun.py` did not recognise it, because its launcher test wants at least 5
  buttons. It treated it as an unknown dialog and left it up.
- `hlrun.py` also typed its console `quit`. The console came down over the
  shots: `qconsole.log` holds `]uit`, `]quit` and "898 frames"
  (`measure/png/hl_stopped_run_console_down_f420_f900.png`).
- Half-Life then exited by itself. The trace ends with `grGlideShutdown … detach
  done`, so no kill and no `glreset9x` were needed.
- The leftover check passed there too.
- This is a runner defect, recorded here and not fixed in this stage:
  `hlrun.is_launcher_menu` needs `len(buttons) >= 5`.

**The references:**
- **3dfx 13:44** = `../hl1222/batch_20261222-134449_s2vp/20261222-134449_Sa`.
  It matches the 18:31 run in every recorded setting except fps.
- **A** = `../hl1222/batch_20261222-143354_h2/20261222-145408_Sc` (79b8644c,
  the same demo and frames).
- Compared with `q1shots.py compare`, window 1, > 8 (`measure/hl/cmp/`).

### Per frame: pixels of 307,200 differing by more than 8 in a channel

| frame | A vs 3dfx 18:31 | **B vs 3dfx 18:31** | 3dfx 13:44 vs 3dfx 18:31 | B vs 3dfx 13:44 |
|---|---|---|---|---|
| 119 | 2 | **0** | 0 | 0 |
| 120 | 1 | **0** | 0 | 0 |
| 121 | 4 | **0** | 0 | 0 |
| 179 | 55 | **3** | 3 | 1 |
| 180 | 27 | **3** | 3 | 6 |
| 181 | 30 | **0** | 0 | 0 |
| 359 | 67 | **4** | 1 | 4 |
| 360 | 76 | **10** | 4 | 12 |
| 361 | 81 | **9** | 5 | 11 |
| 419 | 575 | **329** | 71 | 257 |
| 420 | 589 | **328** | 61 | 262 |
| 421 | 615 | **340** | 77 | 263 |
| 539 | 90 | **45** | 37 | 18 |
| 540 | 69 | **40** | 32 | 12 |
| 541 | 68 | **38** | 23 | 14 |
| 599 | 24 | **2** | 2 | 4 |
| 600 | 26 | **3** | 2 | 5 |
| 601 | 22 | **2** | 3 | 3 |
| 719 | 7 | **0** | 0 | 0 |
| 720 | 12 | **0** | 1 | 1 |
| 721 | 2 | **0** | 0 | 0 |
| 899 | 0 | **0** | 0 | 0 |
| 900 | 0 | **0** | 0 | 0 |
| 901 | 0 | **0** | 0 | 0 |
| **median / max** | 26.5 / 615 | **2.5 / 340** | 2 / 77 | 3.5 / 263 |

Two more comparisons:
- B against A: median 28.5, max 820.
- `hl1222` recorded A at median 22, max 601 against its own 3dfx run.

**3dfx does not repeat itself in Half-Life.**
- The 13:44 and 18:31 runs differ in 24,000-47,000 pixels per frame by one
  step, and in up to 77 by more than 8.
- `hl1222` never measured this. So the "median 0, at most 11" bar cannot be met
  in Half-Life by 3dfx's own Glide, and a fair reading compares B with that
  floor.
- By that reading B is close to 3dfx's floor everywhere **except frames
  419-421**: elsewhere it is at most 15 px above it (f541: 38 against 23), and
  there it has 329-340 against 61-77.

**The glows.** Lightglow crops of 90x60 px at f360 (308,52) and f420 (332,0)
(`measure/png/hl_f360_lightglow_x4.png`, `hl_f420_lightglow_x4.png`,
`hl_f420_3dfx_noise_x4.png`):

| crop | B vs 3dfx 18:31 | 3dfx 13:44 vs 3dfx 18:31 | A vs 3dfx 18:31 |
|---|---|---|---|
| f360 | 0 px > 8; 320 differ by one step (max 8) | 0 px > 8; 328 differ (max 8) | **57** px > 8 (max 32), 972 differ |
| f420 | 0 px > 8; 681 differ (max 8) | 0 px > 8; 680 differ (max 8) | **272** px > 8 (max 48), 2,076 differ |

In these two crops the banding and warm cast of A's glows are gone, and B's
glow is 3dfx's to 3dfx's own run-to-run noise. **That holds for these two crops
only.** At three other lights B departs where neither A nor 3dfx's other run
does (next paragraph).

**The f419-421 excess.** B has 328-340 px > 8 in these frames, against 3dfx's
own 61-77. The table splits them by where they fall. Each cell is pixels > 8
against 3dfx 18:31 (`measure/tools/hllights.py`, record
`measure/hl/cmp/hl_b_only_lights.json`):

| part of the frame | f419: B / A / 3dfx 13:44 | f420 | f421 |
|---|---|---|---|
| the right edge, lit wall texture, x 608-639 | 180 / 208 / 25 | 184 / 244 / 23 | 184 / 252 / 27 |
| the second ceiling-light glow, x 368-399, y 80-111 | 27 / 0 / 0 | 26 / 0 / 0 | 30 / 0 / 0 |
| a lit spot low in the frame, x 384-399, y 416-447 | 59 / 0 / 0 | 66 / 0 / 0 | 63 / 0 / 0 |
| everywhere else | 63 / 367 / 46 | 52 / 345 / 38 | 63 / 363 / 50 |
| the whole frame | 329 / 575 / 71 | 328 / 589 / 61 | 340 / 615 / 77 |

**The right edge is ours, not only B's.**
- It is vertical runs of lit wall pixels (`hl_f421_residual_x4.png`,
  `hl_f421_residual_3dfxnoise_x4.png`, `hl_f421_f540_diffmaps.png`).
- A has more of them than B (208-252 against 180-184). 3dfx's other run has
  23-27 there.
- At f420, 124 of B's are brighter in green and 28 darker. That is most of the
  whole frame's split (162 brighter in G, 78 darker).

**The two lights are B's alone.** Neither A nor 3dfx 13:44 has a pixel > 8
there (`hl_f420_ceilinglight2_x4.png`, `hl_f420_litspot_x4.png`).
- **The ceiling-light glow** sits just below the f420 crop's window. B's gaps
  reach 16-20 and go both ways: at f420, 8 pixels are darker in red and 3
  brighter; 12 are brighter in green and 5 darker.
- **The lit spot** has gaps up to 24-32, mostly darker. At f420, over its > 8
  pixels, B averages 90.1 / 90.5 / 86.7 (R/G/B) against 3dfx's
  99.9 / 95.1 / 90.3.
- **The whole box moves, not only those pixels.** Over each box, B is darker
  than 3dfx 18:31 on average, and A and 3dfx 13:44 are not:

  | box, mean difference from 3dfx 18:31 (R, G, B) | B | A | 3dfx 13:44 |
  |---|---|---|---|
  | ceiling-light glow, f420 | -0.47, -0.14, -0.14 | +0.12, -0.13, +0.15 | +0.05, 0.00, -0.02 |
  | lit spot, f420 | -2.09, -1.23, -1.27 | +0.28, +0.16, +0.38 | +0.05, +0.01, +0.12 |

**A third light, in f359-361,** at x 384-399, y 128-143, just below the f360
crop's window: B has 2 / 7 / 6 px > 8 there, A and 3dfx 13:44 none.

**Over all 24 frames:**
- In the 16x16 tiles where A and 3dfx 13:44 have no pixel > 8, B has **459**.
- In the tiles where B and 3dfx 13:44 have none, A has **1,438**.
- B is better on balance, but it is not 3dfx's picture everywhere A was.

**The causes are not known.** The lights' darker red is the direction of Quake
II's residual. That they are the same thing is not shown.

## 4. Anomalies

1. **The hold is honoured, but contacts continue.**
   - `retro-gameindex` *did* honour the deploy hold, contrary to the stage
     brief: its journal says "left alone this pass" every 5 minutes.
   - At 18:12:00 (in a gap described below) it logged "came up - writing its
     favourites now", checked the hold, left the box alone and wrote nothing
     ("0 written, 0 unchanged").
   - `retro-autodeploy` also honours the hold ("leaving it alone") but still
     connects for discovery every 90 s: AUTH + PING. These contacts landed in
     5 of 12 timed demos (6 counting one at the edge).
   - The chat daemon's `PROMPT_WAIT` turnover (every ~30.5 s) landed in 10 of
     12 (11 counting one at the edge).
   - The A/B means agree to 0.1 fps despite these contacts, and they fell on
     both arms.
2. **Two gaps in the hold, both outside timed runs.**
   - Each time `v2batch.py` ended a batch it released the hold. My keeper
     re-took it every 20 s, so the box was unheld from 18:09:22 to 18:09:39 at
     most, and from about 18:11:41 to 18:12:01.
   - The keeper then ran every 2 s.
   - No speed run was in progress during either gap.
3. **The slow A4/B4 pair** (section 1) is unexplained.
4. **The stopped Half-Life run and the `hlrun` launcher-window test** (section 3).
5. **The `hl1222` bar is unreachable for 3dfx in Half-Life** (section 3).
6. **Quake II's pictures depend on the frame rate** unless `fixedtime` is set
   (section 2). Any future Quake II picture comparison between Glides that run
   at different speeds needs `--late fixedtime=100`.
7. **Two things from before or after this stage:**
   - At 17:43:42, as the hold was being taken, `retro-gameindex`'s 17:42 pass
     (begun before the hold existed) wrote 7 favourite servers into the
     `baseq2\autoexec.cfg` of all three Quake II trees. That was before any
     run and the same for both arms. It is not this stage's change and was
     not undone.
   - After the hold was released, the box log shows a host connection failing
     AUTH about every 33 s from 18:45:06 (box clock). None appears in the log
     from 18:34 (the oldest line kept) to 18:45. The `voidsstr` account cannot
     see the process, so it is likely root-owned.
   - None of this stage's processes was running then. Failed AUTHs from
     `.132` appear in the logs of most fleet boxes today.

## 5. The box, before and after

Snapshots (`measure/state/`):
- `pre_174635.json`; `pre2_174657.json` (it repeats the md5 reads, which the
  first got wrong);
- `post_speed_180948.json` (after the speed batch);
- `final_184359.json` (at the end).

**The end state matches the start:**
- `E:\GAMES\Quake2Win9x`:
  - `glide2x.dll` is `79b8644c` (244,750 B);
  - `3dfxgl.dll` is `4cfb7da7`;
  - there is no `glide3x.dll`;
  - `ref_gl`, `ref_soft` and the earlier `g2probe.log` (2,512 B) are untouched.
- The `HalfLife1` root holds no Glide or MiniGL DLL besides its own `3dfxgl.dll`
  (137,728 B).
- `config.cfg` still names `3dfxgl`, `gl_mode 3`, `vid_ref gl`. It was read
  once more after the stage, under a short hold of its own.
- **Processes and windows:** the same process list; in `WINLIST`, the
  pre-existing `TIMER9X` console at (3000,3000) and Program Manager. No dialog
  is up.
- **GAMESYNC** is unchanged (`done`, 179/227 titles, 0 failed).
- **The runner's trace `C:\V2\T.LOG`:** 7,756 to 7,785 bytes. Every run
  rewrites it, and it was there at the start.
- **The hold:** released after the last read (18:44:07). `deployhold.py show`
  then listed only `.124`'s own hold, which this stage never touched.
- Nothing was rebooted, killed or deployed. No real-DOS test was run, and no
  430HX register was written.

## 6. Files

**`measure/speed/`:** the batch (`batch.log`, `plan.json`, `summary.*`),
`speed_analysis.json` (per-run demo windows, contacts and polls) and
`speed_table.md`. `runs/<stamp>_<cell>/` holds each run's `results.json`,
`trace.log` and `qconsole.log`.

**`measure/q2shots/`:**
- `fixed/`, with the frames of 3dfx run 1, A and B as PNGs;
- `free/` and `explore/`, records only;
- `cmp/`: `shotcmp`, `q1shots` and `shotmatch` results, and the residual
  analysis.

**`measure/hl/`:** both batches. The rerun and 3dfx 18:31 include all 24 frames.
The stopped run keeps its records and one frame. `cmp/hl_b_only_lights.json`
(added by the Apply stage) is `hllights.py`'s record of the f419-421 partition,
the B-only lights and the tile totals.

**`measure/png/`:** the crops and maps named above.

**`measure/tools/`:** the helpers used here:
- `boxstate.py`, `speedan.py`, `shotcmp.py`, `residual.py`, `cropsheet.py`;
- `hllights.py` (Apply stage): where B departs in Half-Life and A and 3dfx's
  other run do not;
- the contact monitor and the hold keeper.

**`measure/plans/`:** the five plans.

**`measure/contacts/`:** the raw contact log and the keeper log.

**Not committed (archived in
`~/.retro-fleet/v2-evidence/2026-12-22/dither1222-measure/`):**
- the free-running and exploration frames;
- the stopped run's frames;
- the DLLs, and the `.original` copies the runner keeps.

No DLL, EXE, BMP or vendor file is in the commit.
