# The unpacked-colour Glide 2 on `.243`: speed and pictures against the deployed Glide and 3dfx's

**Date:** 2026-12-22, 21:19-22:07 host time.
**Lane:** Voodoo 2, clean-room stack.
**Box:** `.243` (Compaq Deskpro 2000, P54C 166, Windows 98 SE, Voodoo 2 12 MB, Cirrus 2D), agent 1.106.2.
One boot: the box had been up 29 h at the start (since about 16:20 on 2026-12-21), so this is the same boot
as the `hl1222` and dither campaigns. No reboot.
**What was measured:** the candidate from [README.md](README.md), fork `voidsstr/retro3dfx-glide`, branch
`voodoo2-g3-iter`, commit `3184842`. Against the deployed build (`eb967c4`) it changes one thing: the
Glide 2 cvg build sets `GLIDE_PACKED_RGB=0` instead of `1` (`git diff eb967c4 3184842`: one Makefile line
plus its comment). The compiler flags are the same (`-march=pentium -mtune=pentium`, both `BUILD.txt`).

| arm | Glide 2 | where it came from |
|---|---|---|
| **A** | ours, `f469ceea753904b1264f3597b2ec7bfc` (244,750 B) | the build deployed in `E:\GAMES\Quake2Win9x` (fork `eb967c4`) |
| **B** | ours, `593e94930429bdb3ea3f3890cf3ea7e6` (236,558 B) | the candidate, `out/glide2x_v2.dll` (fork `3184842`) |
| **3dfx** | 3dfx 3.02.02 `GLIDE2X.DLL`, `33688d39` | Quake II: through our `g2shot` capture proxy (`d79d30c0`). Half-Life: the system copy |

**Nothing was deployed.** Quake II's `glide2x.dll` was `f469ceea` before, between and after every run.
(The Apply stage then deployed B's successor, cff8df2d from fork `e2706dd`, on 2026-12-23:
[`apply/APPLY.md`](apply/APPLY.md).)

**How the runs were made**
- The runners were `v2run.py`/`v2batch.py` and `hlrun.py`/`hlbatch.py`, from a clean `git archive` of
  `b6dd54a3` (the worktree HEAD when the stage began, the Build stage's commit). The archive was made
  twice; the reason is in Anomalies 1.
- The methods, the frames and the metric are the dither campaign's
  ([`../dither1222/MEASURE.md`](../dither1222/MEASURE.md)), and its tools were used as they are
  (`../dither1222/measure/tools/`).
- Every number below is recomputed from the files under [`measure/`](measure/).

## Verdict

| question | answer |
|---|---|
| Is the candidate slower? (B mean >= A mean - A spread) | **Yes.** With sound: 24.850 < 25.400. Renderer only: 28.70 < 29.90 |
| Is either arm faster by the strict rule (every run of one above every run of the other)? | **A is**, in both conditions. With sound every A run is 25.5-25.8 and every B run 24.8-24.9. Renderer only, A 30.0-30.2 and B 28.5-28.9 |
| The cost | **-0.85 fps (-3.3 %) with sound, -1.40 fps (-4.7 %) renderer only**: +1.31 ms and +1.67 ms per frame. Two causes, not separated here: the extra FIFO words and the lost colour setup procs ("Reading it" in section 1) |
| Quake II pictures, fixed frame clock: does B meet the bar (median 0, at most 11 of 307,200 px > 8 in a channel)? | **Yes, exactly.** 0 differing pixels in all 28 frames, by any amount. B's frames are 3dfx's frames bit for bit. A: median 127, max 605 (as in the dither campaign, to the pixel) |
| 3dfx against itself in Quake II | 0 in all 32 frames |
| Half-Life pictures: does B meet the bar? | **No.** Median **1.5**, max **424** (f421). 3dfx against itself also fails it: median 1.5 and 2.5, max 53 and 73 |
| The three Half-Life lights where the deployed build alone departed (f359-361, f419-421) | **Fixed.** B has 0 px > 8 at each, and its mean over each box is within 0.16 of 3dfx's in every channel (3dfx's other run: 0.11). A: 2-7, 28-29 and 58-64 px, and up to 2.11 darker |
| What is left in Half-Life | **The right edge of f419-421** (lit wall, x 608-639, y 207-362): B is brighter than 3dfx in 336-387 px there, about twice as many as A (172-173), mostly in green. Everywhere else B is within 2 px of 3dfx's own floor |

So the candidate is the first of our builds measured whose Quake II frames equal 3dfx's, and it removes the Half-Life lights
it was expected to remove. It costs 3-5 % of Quake II's frame rate on this P166, and it doubles the one
Half-Life departure that both our builds share.

## 1. Speed: Quake II demo1 timedemo

**The cell** is the lane's standard, as in the dither campaign:
- `E:\GAMES\Quake2Win9x`, 640x480, MiniGL 1.48 as staged (`3dfxgl.dll` `4cfb7da7`), glide3x left in place
  (`--dll3 keep`), `demo1`, 688 frames;
- with sound as the launcher sets it (`s_khz 22`, `s_primary 0`), and renderer only (`s_initsound 0`);
- plan `measure/plans/iter1222speed.json`, batch `measure/speed/batch_20261222-212437_iter1222speed/`,
  21:24:37-21:46:22.

**The order:** one untimed warm-up per arm; with sound, A B B A B A A B; renderer only, A B B A. Timed
cells used `--poll 90`, so the runner made **no** contact with the box during any timed demo.

**Which DLL drew each run**, from its own records (`measure/speed/runs/<stamp>_<cell>/results.json`):
- `v2run.py` uploads the arm's DLL as the game-local `glide2x.dll` and reads it back. The md5 in the
  table is that read-back.
- Our Glide writes a trace (`C:\V2\T.LOG`); all 14 runs logged **250** trace lines.
- The renderer was `3Dfx Interactive Voodoo^2(tm)` at 640x480 every time. Each run reported
  `640x480, 3 colour buffer(s), 1 aux`.
- `unverified` and `wedged` were empty, and there was no `restore_error`.
- The game folder held `f469ceea` before and after every run.

**Host contacts during each demo** were seen from the host side (`ss`, every 0.5 s,
`measure/contacts/contacts.jsonl`) and placed on the box's clock with an anchor good to +-0.37 s
(`measure/speed/speed_analysis.json`):
- **chat** = the chat daemon (pid 2872) renewing its `PROMPT_WAIT` long-poll, about every 30.5 s;
- **autodeploy** = `retro-autodeploy` discovery, AUTH + PING every 90 s (it honours the hold, but still
  connects);
- **dashboard** = `retro-dashboard-collector`, AUTH only, about every 49 s;
- **runner** = `v2run.py`'s own polls (warm-ups only).

### Runs

| # | cell | arm | glide2x read back | condition | timed | fps | s | runner polls in demo | host contacts in the demo (host clock) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | i22wA | A | f469ceea | sound | warm-up | 25.7 | 26.8 | 7 (every 4 s) | chat 21:25:32 |
| 2 | i22wB | B | 593e9493 | sound | warm-up | 24.5 | 28.0 | 8 (every 4 s) | autodeploy 21:26:23, dashboard 21:26:32, chat 21:26:32 |
| 3 | i22A1 | A | f469ceea | sound | yes | 25.5 | 27.0 | 0 | dashboard 21:27:21, chat 21:27:33 |
| 4 | i22B1 | B | 593e9493 | sound | yes | 24.8 | 27.8 | 0 | dashboard 21:28:59 (at the edge), chat 21:29:04 |
| 5 | i22B2 | B | 593e9493 | sound | yes | 24.9 | 27.6 | 0 | dashboard 21:30:37 (at the edge), autodeploy 21:31:01 |
| 6 | i22A2 | A | f469ceea | sound | yes | 25.8 | 26.6 | 0 | dashboard 21:32:15, autodeploy 21:32:31, chat 21:32:36 |
| 7 | i22B3 | B | 593e9493 | sound | yes | 24.8 | 27.7 | 0 | dashboard 21:33:53, autodeploy 21:34:02, chat 21:34:06 |
| 8 | i22A3 | A | f469ceea | sound | yes | 25.7 | 26.8 | 0 | dashboard 21:35:31, chat 21:35:37, autodeploy 21:35:40 |
| 9 | i22A4 | A | f469ceea | sound | yes | 25.8 | 26.7 | 0 | chat 21:37:08, dashboard 21:37:09, autodeploy 21:37:10 |
| 10 | i22B4 | B | 593e9493 | sound | yes | 24.9 | 27.6 | 0 | autodeploy 21:38:40 (at the edge), dashboard 21:38:47, chat 21:39:08 (at the edge) |
| 11 | i22rA1 | A | f469ceea | renderer only | yes | 30.2 | 22.8 | 0 | dashboard 21:40:25, chat 21:40:40 (at the edge) |
| 12 | i22rB1 | B | 593e9493 | renderer only | yes | 28.5 | 24.2 | 0 | dashboard 21:42:03, chat 21:42:10 |
| 13 | i22rB2 | B | 593e9493 | renderer only | yes | 28.9 | 23.8 | 0 | dashboard 21:43:41, chat 21:43:42 |
| 14 | i22rA2 | A | f469ceea | renderer only | yes | 30.0 | 22.9 | 0 | chat 21:45:12, dashboard 21:45:19 |

Quake II prints seconds to 0.1, so every fps figure is quantised to about 0.1. The full table, with the
game-local md5 before and after each run and the trace line counts, is `measure/speed/speed_table.md`.

### Means and the rule

| condition | A runs | A mean | A spread | B runs | B mean | B spread | B mean >= A mean - A spread? | every B above every A? | every A above every B? |
|---|---|---|---|---|---|---|---|---|---|
| sound | 25.5, 25.8, 25.7, 25.8 | **25.700** | 0.3 | 24.8, 24.9, 24.8, 24.9 | **24.850** | 0.1 | **no** (24.850 < 25.400): **slower** | no | **yes** |
| renderer only | 30.2, 30.0 | **30.10** | 0.2 | 28.5, 28.9 | **28.70** | 0.4 | **no** (28.70 < 29.90): **slower** | no | **yes** |

(`measure/speed/rule.json`.)

**In time per frame** (seconds / 688): with sound A 38.92 ms and B 40.23 ms (**+1.31 ms**); renderer only
A 33.21 ms and B 34.88 ms (**+1.67 ms**).

**Reading it:**
- The two arms differ in one compile-time switch, but the switch changes **two** things that can cost time,
  and this stage measured only their sum. **Which of the two costs what is not separated here:**
  1. **The FIFO words.** The Build stage counted them: 2 more 32-bit FIFO words per vertex for a triangle
     with iterated colour (R, G, B instead of one packed word), 3 more with iterated alpha. How many of
     Quake II's triangles carry iterated colour was not measured.
  2. **The triangle setup proc.** The packed build has setup procs of its own for colour triangles
     (`_trisetup[_cull]_rgb`/`_argb` in `xdraw2.asm`). With the switch off, B sent every triangle through
     the one generic proc, which walks the data list a parameter at a time: three or four more loop turns
     a vertex (R, G, B, and A when alpha is iterated).

  The Apply stage measured the second on its own ([`apply/APPLY.md`](apply/APPLY.md)). Its third build,
  cff8df2d (fork `e2706dd`), keeps B's FIFO words and gets unpacked setup procs of its own. It was 1.275 fps
  faster than B with sound and 1.15 fps renderer only, and faster than A. The cost of the FIFO words is
  still not separated from the packing arithmetic they replace.
- The contacts cannot explain it. They fell on both arms alike: the dashboard's AUTH in all 12 timed demos
  (2 at the edge), a chat turnover in 11 (2 at the edge), an autodeploy PING in 6 (1 at the edge). Runs 6
  and 9 (both A) had all three and were the fastest A runs with sound (25.8).
- It is not a session effect: the arms were interleaved in one batch, and every A run beat every B run.
  For scale, the dither campaign measured the same A DLL on this boot four hours earlier at 25.525 with
  sound and 29.80 renderer only (its B; 79b8644c was 25.625 and 29.90). Today's A is 0.2-0.3 fps above
  that, and B's deficit is 3-5 times larger.

## 2. Quake II pictures, fixed frame clock

**The runs** (`measure/q2shots/`, batch `batch_20261222-214946_iter1222q2fixed`, 21:49:46-21:56:45):
- `v2run.py --shots`, untimed, `s_initsound 0`, `FX_GLIDE_NO_SPLASH=1`, `--late fixedtime=100`; plan
  `measure/plans/iter1222q2fixed.json`. Its shot lists equal `../dither1222/measure/plans/dith1222q2fixed.json`.
- Order: 3dfx, A, B, 3dfx.
- The 3dfx arm stages `g2shot` (`d79d30c0`) as `glide2x.dll`, with 3dfx's `GLIDE2X.DLL` beside it as
  `G2STOCK.DLL` (`33688d39`, from `Files\Drivers\3DFX\Win9x\voodoo2-30202-fleet`). Both 3dfx runs' traces
  read `g2shot: proxy for E:\GAMES\QUAKE2WIN9X\G2STOCK.DLL, first swap; 32 capture(s) armed`, and each
  capture line says `G2STOCK's back buffer`.
- A and B logged 277 trace lines each, with the read-back md5 of their arm.
- Every run played 688 frames and got all its shots (32 for 3dfx, 28 for ours). `unverified` and `wedged`
  were empty, and the game folder held `f469ceea` again afterwards (`G2STOCK.DLL` gone).
- Shot-run fps (not timings): 3dfx 19.8 and 19.8, A 20.4, B 20.1.

**Frame numbering:** 3dfx's runs count one more swap before the demo, so our frame *n* is compared with
3dfx's frame *n+1*. `shotcmp.py` (window 3) found offset +1 for every frame, and `q1shots.py` agrees.

**The metric:** a pixel counts when any channel differs by more than 8 of 255. "any" counts every pixel
that differs at all.

### Pixels of 307,200 differing from 3dfx run 1

| our frame | 3dfx frame | A f469ceea: > 8 | A: any | A max gap | **B 593e9493: > 8** | B: any | B max gap | B vs 3dfx run 2: any | 3dfx run 2 vs run 1 (same frame): any |
|---|---|---|---|---|---|---|---|---|---|
| 267 | 268 | 431 | 2098 | 9 | **0** | 0 | 0 | 0 | 0 |
| 268 | 269 | 99 | 2951 | 9 | **0** | 0 | 0 | 0 | 0 |
| 269 | 270 | 318 | 2105 | 9 | **0** | 0 | 0 | 0 | 0 |
| 270 | 271 | 605 | 2518 | 9 | **0** | 0 | 0 | 0 | 0 |
| 271 | 272 | 62 | 2872 | 9 | **0** | 0 | 0 | 0 | 0 |
| 272 | 273 | 260 | 1713 | 9 | **0** | 0 | 0 | 0 | 0 |
| 273 | 274 | 99 | 1354 | 17 | **0** | 0 | 0 | 0 | 0 |
| 330 | 331 | 83 | 951 | 9 | **0** | 0 | 0 | 0 | 0 |
| 331 | 332 | 109 | 1323 | 9 | **0** | 0 | 0 | 0 | 0 |
| 332 | 333 | 249 | 2050 | 9 | **0** | 0 | 0 | 0 | 0 |
| 333 | 334 | 273 | 2933 | 9 | **0** | 0 | 0 | 0 | 0 |
| 334 | 335 | 244 | 2229 | 9 | **0** | 0 | 0 | 0 | 0 |
| 335 | 336 | 169 | 1256 | 9 | **0** | 0 | 0 | 0 | 0 |
| 336 | 337 | 145 | 978 | 9 | **0** | 0 | 0 | 0 | 0 |
| 519 | 520 | 65 | 634 | 17 | **0** | 0 | 0 | 0 | 0 |
| 520 | 521 | 85 | 914 | 9 | **0** | 0 | 0 | 0 | 0 |
| 521 | 522 | 268 | 2180 | 9 | **0** | 0 | 0 | 0 | 0 |
| 522 | 523 | 195 | 2097 | 9 | **0** | 0 | 0 | 0 | 0 |
| 523 | 524 | 150 | 1358 | 9 | **0** | 0 | 0 | 0 | 0 |
| 524 | 525 | 153 | 1755 | 9 | **0** | 0 | 0 | 0 | 0 |
| 525 | 526 | 157 | 1788 | 9 | **0** | 0 | 0 | 0 | 0 |
| 593 | 594 | 101 | 1067 | 9 | **0** | 0 | 0 | 0 | 0 |
| 594 | 595 | 21 | 381 | 9 | **0** | 0 | 0 | 0 | 0 |
| 595 | 596 | 10 | 272 | 9 | **0** | 0 | 0 | 0 | 0 |
| 596 | 597 | 9 | 177 | 9 | **0** | 0 | 0 | 0 | 0 |
| 597 | 598 | 11 | 270 | 17 | **0** | 0 | 0 | 0 | 0 |
| 598 | 599 | 67 | 878 | 9 | **0** | 0 | 0 | 0 | 0 |
| 599 | 600 | 96 | 1191 | 16 | **0** | 0 | 0 | 0 | 0 |
| **median / max** | | **127 / 605** | 1,356 / 2,951 | 17 | **0 / 0** | 0 / 0 | 0 | 0 | 0 / 0 (32 frames) |

(`measure/q2shots/q2_fixed_table.md`, from `measure/q2shots/cmp/q2_fixed_*_vs_*.json`.)

**The other comparisons:**
- **`q1shots.py compare`** (window 1, > 8) gives the same per-frame counts: B median 0, max 0; A median
  127, max 605; 3dfx run 2 against run 1, 0 in 32 frames (`cmp/*.q1shots.json`).
- **`tools/shotmatch.py`** (R1/R2 = the two 3dfx runs, M1 = M2 = the arm): **B PASS**, 28 clean frames,
  0 noisy, 0 ambiguous, 4 edge, **0** differing pixels. A FAIL, 84,586 differing pixels (2 x 42,293,
  because M1 and M2 are one run) (`cmp/shotmatch_q2fixed_f*.txt|json`). No `mglspy` log was taken, so
  shotmatch cannot say which kinds of drawing these frames cover, as in the dither campaign.
- **B against A**: median 127, max 605. A against 3dfx run 2: the same as against run 1.

**What is left (`residual.py` on B):** nothing. 0 of the 28 frames' pixels differ in 565 terms, so every
per-channel step count is 0 (`cmp/q2_fixed_B_residual.json`; its "near the residual" means print as NaN,
because there is no residual to be near). For contrast, `residual.py` with A in B's place reproduces the
dither campaign's table exactly: 42,293 px, one 565 step, mostly down in red (13,904) and green (25,089)
(`cmp/q2_fixed_A_residual.json`). The fraction of the vertex colour that the packed word dropped was the
whole of Quake II's remaining difference.

**Repeatability across stages.** Today's 3dfx run 1 equals the dither campaign's 3dfx run 1 (18:22)
byte for byte in all 32 frames, and today's A equals that campaign's f469ceea run in all 28. So the
fixed-clock picture test gives the same frames 3.5 hours apart on the same boot.

**Crops** (4x, `measure/png/`): `q2_fixed_f334_B_vs_3dfx_x4.png` and `q2_fixed_f334_A_vs_3dfx_x4.png`
(the explosion model, 3dfx / A / B and a difference mask: B 0 px, A 514 px of which 73 by > 8), and the
same pair at f270 (`q2_fixed_f270_*`, particles).

## 3. Half-Life pictures

**The runs** (`measure/hl/batch_20261222-215751_i22hl/`, 21:57:51-22:03:20):
- `hlbatch.py --tag i22hl --cells "Sa Sc" --mstar a --hold-minutes 30 --hlrun-arg=--quiet-for=70
  --hlrun-arg=--poll=15`, from the clean export. Both cells got `--quiet-for 70 --poll 15`, the settings
  of the dither campaign's valid candidate re-run.
- Demo `v2hl1` (source `70d6dba4`; `hlrun.py` plays a copy with its recorded 400x300 viewport rewritten
  to 640x480, `c8198a95`), `hl.exe -nosierra -full -gl -gldrv 3dfxgl.dll -w 640 -h 480 ... -nosound`,
  MiniGL 1.45 (`d3d7c67f`), 640x480x16, `host_framerate 0.04`, `FX_GLIDE_SWAPINTERVAL=0`. Shots are the
  game's own `snapshot` at the 24 frames the `hl1222` and dither campaigns used.

| run | Glide | what drew it | fps (shot run, not a timing) | frames | result |
|---|---|---|---|---|---|
| `…215751_Sa` | 3dfx system `GLIDE2X.DLL` (`33688d39`) | no game-local Glide before or after (`root_dlls_before`/`_after` empty) | 17.812 | 1102 | 24 shots, console quit, no dialog |
| `…220026_Sc` | candidate | game-local `glide2x.dll` uploaded and read back as `593e9493`; 249 trace lines; `grSstWinOpen ok: 640x480, 3 colour buffer(s), 1 aux` | 17.975 | 1102 | 24 shots, console quit, no dialog |

`unverified` held only the two standing notes of a shot run (it is not a timing; 1 and 2 polls fell
inside the demo).

**Leftover check:** passed for both.
- `root_dlls_after` was empty, and the candidate run's `game_local_after` was `{glide2x.dll: null}`.
- The seven registry values `hlrun.py` sets (`EngineType`, `EngineMode*`, `Screen*`) were restored, as
  were `valve\config.cfg` (`39574ac6`) and the pre-existing `valve\qconsole.log` (`9e29359a`, 735 B).
- The final listings of `E:\GAMES\HalfLife1` and its `valve` folder equal the names `hlrun.py` listed
  before the first run, so `v2hl.cfg`, `v2hl1.dem`, `v2post.cfg` and the snapshot BMPs are gone.
- No dialog was up afterwards.

**The references** are earlier runs of the same Half-Life cell on this boot:
- **3dfx 18:31** = `../dither1222/measure/hl/batch_20261222-183127_d22hl/20261222-183127_Sa`;
- **3dfx 13:44** = `../hl1222/batch_20261222-134449_s2vp/20261222-134449_Sa`;
- **f469ceea** = `../dither1222/measure/hl/batch_20261222-183911_d22hl2/20261222-183911_Sc` (A);
- **79b8644c** = `../hl1222/batch_20261222-143354_h2/20261222-145408_Sc` (the build before A).

Compared with `q1shots.py compare`, window 1, > 8 (`measure/hl/cmp/`; table `measure/hl/hl_table.md`).
"3dfx new" is today's 21:57 run.

### Per frame: pixels of 307,200 differing by more than 8 in a channel

| frame | A f469ceea vs 3dfx new | **B 593e9493 vs 3dfx new** | 3dfx 18:31 vs 3dfx new | 3dfx 13:44 vs 3dfx new | B vs 3dfx 18:31 | B vs 3dfx 13:44 | B vs A | 79b8644c vs 3dfx new |
|---|---|---|---|---|---|---|---|---|
| 119 | 0 | **0** | 0 | 0 | 0 | 0 | 0 | 2 |
| 120 | 0 | **0** | 0 | 0 | 0 | 0 | 0 | 1 |
| 121 | 0 | **0** | 0 | 0 | 0 | 0 | 0 | 3 |
| 179 | 1 | **4** | 2 | 1 | 5 | 4 | 3 | 48 |
| 180 | 1 | **4** | 1 | 4 | 4 | 6 | 6 | 30 |
| 181 | 2 | **0** | 0 | 0 | 0 | 0 | 1 | 32 |
| 359 | 3 | **1** | 1 | 2 | 0 | 1 | 5 | 71 |
| 360 | 9 | **1** | 3 | 3 | 2 | 2 | 10 | 81 |
| 361 | 8 | **2** | 3 | 4 | 3 | 4 | 10 | 87 |
| 419 | 286 | **393** | 53 | 73 | 394 | 333 | 306 | 551 |
| 420 | 286 | **406** | 43 | 65 | 401 | 336 | 315 | 567 |
| 421 | 289 | **424** | 53 | 70 | 420 | 355 | 331 | 595 |
| 539 | 45 | **33** | 17 | 47 | 35 | 65 | 68 | 107 |
| 540 | 51 | **24** | 14 | 41 | 29 | 61 | 71 | 79 |
| 541 | 46 | **30** | 15 | 36 | 35 | 55 | 67 | 67 |
| 599 | 1 | **3** | 2 | 4 | 1 | 3 | 3 | 24 |
| 600 | 1 | **3** | 3 | 4 | 1 | 3 | 4 | 26 |
| 601 | 0 | **2** | 2 | 3 | 0 | 3 | 2 | 25 |
| 719 | 0 | **1** | 0 | 0 | 1 | 1 | 1 | 11 |
| 720 | 0 | **0** | 0 | 1 | 0 | 1 | 0 | 16 |
| 721 | 0 | **0** | 0 | 0 | 0 | 0 | 0 | 3 |
| 899 | 0 | **0** | 0 | 0 | 0 | 0 | 0 | 0 |
| 900 | 0 | **0** | 0 | 0 | 0 | 0 | 0 | 0 |
| 901 | 0 | **0** | 0 | 0 | 0 | 0 | 0 | 0 |
| **median / max** | 1 / 289 | **1.5 / 424** | 1.5 / 53 | 2.5 / 73 | 1 / 420 | 2.5 / 355 | 3 / 331 | 28 / 595 |

**Reading it:**
- **3dfx's floor** today: 3dfx against itself is median 1.5-2.5, max 53-73, all of the max in f419-421.
  The 18:31 run against the 13:44 run gives median 2, max 77, as the dither campaign found.
- **Outside f419-421, B is at 3dfx's floor:** within 2 px of the larger of the two 3dfx runs in every
  frame (the most: f179, 4 against 2). It is below A at f359-361 (1-2 against 3-9) and f539-541 (24-33
  against 45-51).
- **In f419-421, B departs more than A:** 393-424 px against A's 286-289 and 3dfx's 43-73.
- **By any amount** (a pixel counted when any channel differs at all; computed from the same frames),
  B differs from today's 3dfx run in fewer pixels than 3dfx's own earlier runs do in 21 of the 24
  frames: median 27,800 against 28,750-28,890 (A 28,927). The exceptions are f419-421: B 42,828-43,077
  against 3dfx's 41,386-41,625 (A 50,138-50,278). Today's 3dfx run and B were made 2.5 minutes apart,
  the other 3dfx runs hours earlier, so this says B is at 3dfx's floor, not that it is "better".

### The lights (`measure/tools/hllights.py`)

This is the dither campaign's `hllights.py` with its four frame sets given on the command line, and
otherwise unchanged. Given that campaign's own sets, it reproduces `../dither1222/measure/hl/cmp/hl_b_only_lights.json`
exactly (key names aside). Here ref = 3dfx new, B = the candidate, A = f469ceea, other = 3dfx 18:31
(`measure/hl/cmp/hl_lights_ref3dfxnew.json`; the same with ref = 3dfx 18:31 and other = 3dfx 13:44 is
`hl_lights_ref3dfx1831.json`, and says the same):

| light | frames | B px > 8 | A px > 8 | 3dfx 18:31 px > 8 |
|---|---|---|---|---|
| the ceiling-light glow, x 368-399, y 80-111 | 419 / 420 / 421 | **0 / 0 / 0** | 29 / 28 / 29 | 0 / 0 / 0 |
| the lit spot, x 384-399, y 416-447 | 419 / 420 / 421 | **0 / 0 / 0** | 58 / 64 / 61 | 0 / 0 / 0 |
| the third light, x 384-399, y 128-143 | 359 / 360 / 361 | **0 / 0 / 0** | 2 / 7 / 6 | 0 / 0 / 0 |

Mean difference from 3dfx new over each box at its middle frame (R, G, B):

| box | B | A | 3dfx 18:31 |
|---|---|---|---|
| ceiling-light glow, f420 | -0.04, +0.01, +0.04 | -0.48, -0.12, -0.07 | -0.01, +0.02, +0.07 |
| lit spot, f420 | +0.16, +0.06, -0.02 | -2.11, -1.27, -1.38 | -0.02, -0.04, -0.11 |
| third light, f360 | 0.00, +0.08, +0.16 | -0.50, -0.08, +0.16 | -0.06, +0.05, +0.03 |

**The lights were the packed colour.** The one switch between A and B removes them: A's darker colour
over these boxes, most of it in red, is gone with the fraction restored. B's box means are within 0.16 of
3dfx's, about as close as 3dfx's own other run (0.11), where A was up to 2.11 darker. Crop: `measure/png/hl_f420_litspot_x4.png`.

### What is left: the right edge of f419-421 (`measure/tools/hledge.py`)

`measure/hl/cmp/hl_right_edge_f419_421.json`, ref = 3dfx new, over x 608-639 (all rows):

| frame | B px > 8 | A px > 8 | 3dfx 18:31 px > 8 | B and A both | B: brighter / darker by > 8 in G | B: mean difference over its > 8 px (R, G, B) | B max gap |
|---|---|---|---|---|---|---|---|
| 419 | 336 | 173 | 7 | 154 | 236 / 38 | +6.4, +8.6, +7.4 | 28 |
| 420 | 373 | 172 | 11 | 148 | 250 / 54 | +6.0, +7.9, +5.9 | 28 |
| 421 | 387 | 173 | 22 | 151 | 253 / 63 | +5.8, +7.7, +5.8 | 24 |

- **Where:** rows 207-362, the lit patch of wall at the right edge, in vertical runs (crops
  `measure/png/hl_f420_right_edge_B_vs_3dfx_x3.png`, `..._f469ceea_vs_3dfx_x3.png`, and 3dfx's own noise in
  `..._3dfx1831_vs_3dfx_x3.png`). In that crop (x 560-639, y 200-367, 13,440 px) B has 393 px > 8 and
  5,998 differing at all; A 172 and 3,505; 3dfx 18:31 20 and 3,162.
- **Which way:** brighter than 3dfx. Over the > 8 pixels B averages about 83 / 80 / 53 (R, G, B) where
  3dfx has 77 / 72 / 46. A departs the same way at about half as many pixels, and about 150 of B's pixels
  are A's too. 3dfx's other run differs there at 7-22 px, and darker.
- **Over the whole 32-column strip** (all 480 rows) B's mean is +0.21 (R), +0.28 to +0.29 (G) and +0.23
  to +0.26 (B) from 3dfx; A's +0.04 to +0.09; 3dfx 18:31's -0.05 to -0.09.
- The rest of these frames is at 3dfx's floor: B 33-57 px > 8 outside the right edge and the two lights,
  3dfx 18:31 31-46.

**Cause not known.** What the numbers do say:
- A and B differ only in how a vertex colour reaches the chip. A packs it into one word (red, green and
  alpha cut to whole numbers, blue rounded); B sends the floats. So the triangles at this patch carry
  iterated colour with a fraction, and keeping the fraction moves the result further from 3dfx's, not
  nearer.
- It is not the out-of-range question (the Build stage's lead 4): its flat-colour scenes sent -10, -0.5,
  255.5, 256 and 300, and the candidate drew every one as 3dfx does (`README.md`, "What 3dfx's Glide
  does").
- It is local. The same build is at 3dfx's floor everywhere else in these frames, including the ceiling
  light and the lit spot in the same three frames.

**Next step to find it:** record the Glide calls Half-Life's MiniGL makes in frame 420 (a logging proxy in
front of 3dfx's DLL, as `g2shot` already is), then replay just the triangles that cover x 608-639 through
3dfx's Glide 2 and ours in the V2ITER tool. That tells, by black-box means, whether it is the vertex data
(colours, gradients over a triangle clipped at x = 640, dither) or the state around it.

## 4. Anomalies

1. **The first speed attempt died on the host, not on the box.** The clean export was first made in the
   session scratchpad on `/tmp` (tmpfs with a per-user quota). At 21:22:11 the quota was full:
   `v2batch.py` could not write the warm-up cell's `results.json` (0 bytes), stopped with
   `JSONDecodeError`, and wrote empty summaries. The box side of that cell (`i22wA`, A) had run and
   restored normally: a box-state read at 21:23:57 found `f469ceea` in place, no Quake II, no dialog
   (`measure/state/after_failed_cell_212357.json`). The record is in
   `raw/failed_speed_attempt/` (uncommitted).
   - The export was deleted and made again on the home volume (`~/.cache/v2iter-1222/v2iter`, the same
     `b6dd54a3`). The whole speed batch was then run from the start, warm-ups included. Nothing from the
     failed attempt is used above.
   - The hold keeper ran its `deployhold.py` from the deleted export and failed 9 times in a row
     (21:23:30-21:23:47). The hold itself (taken 21:23:29, for 30 minutes) never lapsed; the keeper was
     restarted at 21:23:48.
2. **The hold was released three times by `v2batch.py`** (21:22:11, 21:46:22, 21:56:45: it releases at
   the end of every batch). The keeper re-took it every 2 s, so the box was unheld for at most about 2 s
   each time, with no run in progress. Apart from the 19 s keeper stall above (hold valid), no two
   refreshes were more than 3 s apart (`measure/contacts/holdkeeper.log`).
3. **The dashboard collector's AUTH landed in all 12 timed demos** (2 at the edge). In the dither
   campaign it landed only in warm-ups. Its ~49 s period is half this batch's ~98 s cell period, so it fell
   at the same point of every demo (21:27:21, 21:28:59, 21:30:37 ...: 98 s apart). The contacts fell on
   both arms alike (section 1).
4. **Quake II rewrote its own `baseq2\config.cfg`.** It does so at every clean quit, and `v2run.py`
   restores it only for `--gl-dll`/`--pin` runs. The renderer-only and picture runs never register the
   sound cvars, so the file lost `s_khz "22"`, `s_primary "0"`, `s_volume`, `s_mixahead` and
   `s_loadas8bit` (3,450 -> 3,351 B). The first run's rewrite (`2d53e21f`) also held the lines in reverse
   order. It still named `3dfxgl`, `gl_mode 3`, `vid_ref gl`. **The original bytes were put back at 22:05** (`0483ad1f`, 3,450 B,
   kept as `measure/state/q2_config_cfg_original_0483ad1f.cfg`, read back by md5). They come from the
   failed attempt's `config_before.cfg` (21:21:05), which has the pre-state's md5 (21:19:59).
5. **Runner files that every run rewrites, and that could not be put back byte for byte:**
   - `C:\V2\T.LOG` (8,064 B at the start, 8,034 B at the end) and `C:\V2\RUN.BAT` (268 B);
   - Quake II's `baseq2\qconsole.log`. `v2run.py` deletes it before each run, and the last run's log
     (4,200 B) is there now. Whether one was there before the stage was not recorded.
   - Half-Life's `valve\voice_ban.dt` is rewritten by the game at each exit (4 B, as `hlrun.py`
     reports for every run).
   - `C:\V2\P.TXT` (159,035 B) is not this stage's: our Glide writes it only under `--prof`
     (`FX_V2_PROF`), which no run set.
6. **One of my own snapshots held the Half-Life CD key for a few minutes.** The first `boxstate.py`
   read (21:19:59) saved the whole `HKCU\Software\Valve\Half-Life\Settings` key, CD key included. The
   tool was changed to drop any value whose name matches `key|serial|password|token`, and the file was
   rewritten before anything was committed. A search of every committed file found no CD key. `hlrun.py`'s
   own records keep only a fingerprint (`fp`, `len`, `redacted`).
7. **A test hold on `192.0.2.1`** (a TEST-NET address) appeared in `deployhold.py show` at the start,
   written into the real hold folder by another job's test run. It was gone by the end and was not
   touched. `.124`'s hold (the V5 bench queue) was never touched either.

## 5. The box, before and after

Snapshots (`measure/state/`): `pre_211959.json`, `after_failed_cell_212357.json`,
`post_speed_214829.json` (an anchor for the contact timing), `final_220628.json`.

**The end state matches the start:**
- `E:\GAMES\Quake2Win9x`:
  - `glide2x.dll` is **`f469ceea`** (244,750 B);
  - `3dfxgl.dll` is `4cfb7da7`;
  - there is no `glide3x.dll`;
  - `ref_gl`, `ref_soft` and `g2probe.log` (2,512 B) have the same names and sizes as at the start;
  - `baseq2\config.cfg` is `0483ad1f` again (Anomalies 4), and `baseq2\autoexec.cfg` is `62655a1a`, as
    at the start.
- `C:\WINDOWS\SYSTEM`: `GLIDE2X.DLL` `33688d39`, `GLIDE3X.DLL` `d3adeab7`, unchanged.
- `E:\GAMES\HalfLife1`: `3dfxgl.dll` `d3d7c67f`, `valve\config.cfg` `39574ac6`, the Settings registry
  values identical to the start, and the folder listings equal to `hlrun.py`'s pre-run listing
  (section 3).
- `E:\` holds `GAMES`, `SAVE` and `t3vvtk05`, which is what the Build stage recorded there at 20:51
  (its `box_final.json`). This stage's first snapshot did not list `E:\`.
- **Processes and windows:** the same process list as at the start, with no `QUAKE2.EXE`, `HL.EXE` or
  `RETRO_CHAT.EXE`. In `WINLIST`, the `TIMER9X` console at (3000,3000) and Program Manager. No dialog
  is up.
- **GAMESYNC** is unchanged (`done`, 179/227 titles, 0 failed).
- **The hold** was released at about 22:06:52, after the keeper (last refresh 22:06:51) and the contact
  monitor were stopped by PID. `deployhold.py show` then listed only `.124`'s own hold.
- Nothing was rebooted, killed or deployed. No real-DOS test was run, and no 430HX register was written.

## 6. Files

**`measure/plans/`:** `iter1222speed.json`, `iter1222q2fixed.json`.

**`measure/speed/`:**
- the batch, `batch_20261222-212437_iter1222speed/` (`batch.log`, `plan.json`, `summary.*`,
  `config_before.cfg`, `config_after.cfg`);
- `runs/<stamp>_<cell>/` (`results.json`, `trace.log`, `qconsole.log` of each run);
- `speed_analysis.json` (per-run demo windows, contacts and polls), `speed_table.md`, `rule.json`;
- `v2batch_stdout.log`.

**`measure/q2shots/`:** the batch, `runs/<stamp>_<cell>/` (records), `q2_fixed_table.md`, and `cmp/`:
- `shotcmp.py` output: `q2_fixed_{B,A,3dfx2}_vs_3dfx1.json`, `q2_fixed_{B,A}_vs_3dfx2.json`,
  `q2_fixed_B_vs_A.json`;
- `q1shots.py` output: `*.q1shots.json`;
- `shotmatch_q2fixed_f{A,B}.{txt,json}`;
- `q2_fixed_B_residual.json` and `q2_fixed_A_residual.json`.

**`measure/hl/`:**
- the batch `batch_20261222-215751_i22hl/` (`batch.json`/`.csv`, each cell's `.out`, each run's
  `results.json`, `qconsole.log`, `v2hl.cfg`, `v2post.cfg`, `RUN.BAT`, and the candidate's `trace.log`);
- `hl_table.md`;
- `cmp/`: `q1shots.py` comparisons `hl_*.json`, the lights `hl_lights_ref3dfx{new,1831}.json` and the
  right edge `hl_right_edge_f419_421.json`.

**`measure/png/`:** the crops named above.

**`measure/contacts/`:** `contacts.jsonl` (`ss` every 0.5 s, 21:19-22:06) and `holdkeeper.log`.

**`measure/tools/`:**
- `boxstate.py`: the dither campaign's, reading more files, with the redaction of Anomalies 6;
- `holdkeeper.sh`;
- `speedtable.py`, `q2table.py`: the tables above;
- `hllights.py`: parameterised, otherwise as the dither campaign's;
- `hledge.py`: the right edge.

The dither campaign's `speedan.py`, `shotcmp.py`, `residual.py`, `cropsheet.py` and `contactmon.py` were
used from `../dither1222/measure/tools/` unchanged, and the lane's `q1shots.py` and `tools/shotmatch.py`
as committed.

**`measure/state/`:** the four box snapshots, and `q2_config_cfg_original_0483ad1f.cfg` (the Quake II
`config.cfg` put back at the end).

**`measure/FRAMES.md5`:** the md5 of every uncommitted frame.

**Not committed:**
- the frames: 168 PNGs, 33 MB (Quake II 120, 26 MB; Half-Life 48, 7.4 MB). They are in `raw/`
  (git-ignored) and archived with the three staged DLLs in
  `~/.retro-fleet/v2-evidence/2026-12-22/iter1222-measure/`. `measure/FRAMES.md5` lists their md5s.
  - **The Quake II frames are in git anyway, by content.** Today's 3dfx run 1 and A are byte-identical
    (md5) to the dither campaign's committed `../dither1222/measure/q2shots/fixed/20261222-182245_d22f3dfx1`
    and `.../20261222-182618_d22fB`; B's frame *n* is pixel-identical to that 3dfx run's frame *n+1*; and
    3dfx run 2 equals run 1. Only the 48 Half-Life frames exist nowhere but `raw/` and the archive;
- the failed attempt's records (`raw/failed_speed_attempt/`);
- `raw/stage_log/` (host-side diagnostics).
