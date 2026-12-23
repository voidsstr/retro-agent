# Voodoo 2: why our Glide 2 drew Quake II's models a step darker, and the fix (2026-12-22)

Voodoo 2 lane of the clean-room stack, on `.243` (P54C 166, Windows 98 SE, Voodoo 2 12 MB).
Build stage of the iteration that followed the dither fix (`../dither1222/`).

**Final state (2026-12-23 01:07): deployed - [`apply/APPLY.md`](apply/APPLY.md).**
- `E:\GAMES\Quake2Win9x\glide2x.dll` on .243 is **cff8df2d**, from fork `voodoo2-g3-iter`
  **`e2706dd`** (pushed). It replaced f469ceea.
- `e2706dd` is this candidate's successor: the same unpacked colour, sent through setup procs of
  its own instead of the generic walk.
- It passed every gate:
  - equal to 3dfx in all 21 v2iter 3 frames and all 6 dither scenes;
  - 0 pixels off 3dfx in all 28 Quake II fixed-clock frames;
  - **1.3 % faster than f469ceea with sound and 1.0 % renderer only** (26.025 / 30.200 fps
    against 25.700 / 29.900; 3dfx's own Glide 26.350 / 30.400).
- Rollback:
  `python3 voodoo-cleanroom/voodoo2/tools/deploy_glide243.py ~/.retro-fleet/v2-evidence/2026-12-23/deploy_20261223-010734/glide2x_replaced_f469ceea.dll.original --expect-now cff8df2d`.
- Half-Life: replaying a 3dfx-recorded call stream, cff8df2d draws 3dfx's picture exactly, so in
  those frames the departure is not in how our Glide draws. The game's own calls differ from run
  to run: two 3dfx runs got different lightmaps. Why they vary, and why game runs beside our DLL
  differ from 3dfx's more than two 3dfx runs do, is open (APPLY.md).

**Measured in games afterwards: [`MEASURE.md`](MEASURE.md)** (21:19-22:07). The candidate draws Quake II's
fixed-clock frames equal to 3dfx's in every pixel and removes the three Half-Life lights, but it is 3.3 %
slower in Quake II with sound and 4.7 % renderer only (every run of the deployed build beat every run of the
candidate), and it doubles the one Half-Life departure left, at the right edge of frames 419-421.

## The question

After the dither fix (fork `eb967c4`, glide2x `f469ceea`, deployed beside Quake II on
2026-12-22 20:07), Quake II's fixed-clock frames still differed from 3dfx's Glide.
- The median was 127 pixels and the max 605 of 307,200. The lane's bar is a median of 0 and
  at most 11 pixels more than 8 off in a channel.
- The world, the HUD, the text and the full-screen blends were exact.
- Every difference was on a vertex-coloured alias model or a particle, and was exactly one
  565 step. Red went down 13,904 times and up 193; green down 25,089 and up 343; blue was
  mixed, down 1,757 and up 2,402.
- In Half-Life, three lights departed: darker red, with gaps up to 32.

Four leads were to be tested, not assumed:
1. the x87 FPU control word;
2. the colour-combine values for an iterated local colour;
3. iterated alpha and blending;
4. how a vertex colour is converted and clamped on its way to the chip.

## Verdict

**3dfx's Glide 2 hands the chip each vertex colour as the application's float, fraction and
all. Ours cut it to a whole number first.**
- Our Glide 2 packed R, G, B and A into one 32-bit word per vertex. That dropped the fraction
  of R, G and A, and rounded B to the nearest whole number. This is exactly Quake II's
  signature: red and green one step low, blue mixed.
- The candidate stops packing (fork `3184842`). It draws **every frame of the new test and every
  scene of the dither test pixel for pixel equal to 3dfx's**, under every x87 control word tried.
- **The FPU is not it.** No call v2iter made left the x87 control word changed, in 3dfx's Glide
  or ours, and the output did not depend on it: 3dfx's frames are the same under all six control
  words tried. So matching 3dfx offers no 24-bit-precision speed-up: no call tested switched to
  one. `grHints(GR_HINT_FPUPRECISION)` was not tested.
- The colour combine (lead 2) and the alpha and blend paths (lead 3) are not it. Every textured
  and blended region matches once the colours arrive unrounded, and the whole-number textured
  and blended control matched even before the fix.

## Method

The tool is `../../tools/v2iter/` (MIT, ours, black-box). Its README has the scene and the
frame list.

The 15 frames are crossed as follows:
- the control words are 0x027F, 0x007F (24-bit), 0x0C7F (24-bit chop), 0x037F (64-bit),
  0x0E7F (53-bit chop), and inherited;
- dither is 4x4, 2x2 and off;
- the colours are fractional, or whole numbers made from the same values in three ways
  (`model` = what a packed setup does, `round`, `floor`).

Every vertex was computed once, before any DLL loaded, so every DLL got the same bits.

The runs were on .243 under a deploy hold (taken 20:37 for 150 minutes, released at about
20:52). Each ran from a scratch folder, `E:\V2ITER` (`E:\V2DITH` for the dither test). The DLL
under test was put beside the exe; `system` means nothing was put there.

| label | DLL (md5, size) | what it is |
|---|---|---|
| `r2_g2_3dfx`, `r2_g2_3dfx_b` | `C:\WINDOWS\SYSTEM\GLIDE2X.DLL` 33688d39, 226,304 | 3dfx's Glide 2 (`grGlideGetVersion` 2.56.00.0459) |
| `r2_g2_ours` | f469ceea, 244,750 | our deployed Glide 2 (fork `eb967c4`) |
| `r2_g2_cand`, `r2_g2_cand_b` | **593e9493**, 236,558 | the candidate, asm triangle setup (fork `3184842`) |
| `r2_g2_cand_c` | e654b153, 237,070 | the candidate's C triangle setup variant (not for deploy) |
| `r2_g3_3dfx` | `C:\WINDOWS\SYSTEM\GLIDE3X.DLL` d3adeab7, 256,512 | 3dfx's Glide 3 (3.03.00.0670, the box inventory's reading: Glide 3 has no `grGlideGetVersion`) |
| `r2_g3_cand` | **7611b777**, 262,158 | our Glide 3 from the same tree. Its code equals the dither build's 029ae06c; only the auto image base differs, because the build path does. |

Every run logged the DLL that really loaded: its `GetModuleFileName` path and its size
(`runs_20261222-204828.json`).

## The x87 control and status words, per call and per DLL

`cw/sw` as `fnstcw`/`fnstsw` read them. The program set 0x027F first. Each frame's "before"
clears the exception flags, except frame 0, which inherits them.

| after | 3dfx Glide 2 | ours f469ceea | candidate | 3dfx Glide 3 | candidate Glide 3 |
|---|---|---|---|---|---|
| process entry | 027f/0000 | 027f/0000 | 027f/0000 | 027f/0000 | 027f/0000 |
| LoadLibrary | 027f/4000 | 027f/4000 | 027f/4000 | 027f/4000 | 027f/4000 |
| grGlideGetVersion (Glide 2) | 027f/4000 | 027f/4000 | 027f/4000 | - | - |
| grGlideInit | 027f/0120 | 027f/0120 | 027f/0120 | 027f/0120 | 027f/0120 |
| grSstQueryHardware (Glide 2) | 027f/0120 | 027f/0120 | 027f/0120 | - | - |
| grSstSelect | 027f/0120 | 027f/0120 | 027f/0120 | 027f/0120 | 027f/0120 |
| grSstWinOpen | 027f/**4022** | 027f/4020 | 027f/4020 | 027f/**4022** | 027f/4020 |
| state calls, texture download | 027f/4022 | 027f/4020 | 027f/4020 | 027f/4022 | 027f/4020 |
| first grDrawTriangle | 027f/4022 | 027f/4020 | 027f/4020 | 027f/4022 | 027f/4020 |
| first grBufferSwap | 027f/4022 | 027f/4020 | 027f/4020 | 027f/4022 | 027f/4020 |
| drawing a fractional-colour frame (flags cleared first) | 027f/4000 | 027f/**4020** | 027f/4000 | 027f/4000 | 027f/4000 |
| drawing a whole-number frame | 027f/4000 | 027f/4000 | 027f/4000 | 027f/4000 | 027f/4000 |
| frames under 007f / 0c7f / 037f / 0e7f | unchanged | unchanged | unchanged | unchanged | unchanged |
| grSstWinClose | 027f/0120 | 027f/0120 | 027f/0120 | 027f/0120 | 027f/0120 |
| grGlideShutdown | 027f/0120 | 027f/0120 | 027f/0120 | 027f/0120 | 027f/0120 |

- **No call v2iter made left the control word changed, in any DLL**: not at load, open, draw,
  swap, close or shutdown, and not under any of the five words a frame set. (What happens inside a
  call that puts the word back before it returns is not visible from outside, and did not matter to
  the output. `grHints(GR_HINT_FPUPRECISION)` was not called.)
- 3dfx's `grSstWinOpen` leaves the masked, sticky "denormal operand" flag set (0x0002); ours
  does not. That flag changes no result.
- The candidate's C triangle-setup variant (`r2_g2_cand_c`, e654b153, not for deploy) raises the
  inexact flag after every frame, whole-number frames too, so from its own setup arithmetic and
  not from the colours. It also never changes the control word, and it draws 3dfx's pixels.
- **While drawing fractional colours, our old Glide 2 raised the "inexact" flag (0x0020); 3dfx
  and the candidate did not.** 3dfx did no rounding arithmetic on the vertex data while drawing
  these frames. Ours did: that was the colour packing.

## Every frame against 3dfx's Glide 2

The pixels of 307,200 that differ from `r2_g2_3dfx`. For ours, the per-channel counts are
how many pixels went down and up in 565 steps (R/G/B).

| frame | control word | dither | colours | 3dfx again | ours f469ceea (down R/G/B; up R/G/B) | candidate | candidate again | candidate, C setup | 3dfx Glide 3 | candidate Glide 3 |
|---|---|---|---|---|---|---|---|---|---|---|
| 00 | inherited | 4x4 | exact | 0 | 44,715 (15,394/25,750/6,148; 1,174/1,281/3,231) | 0 | 0 | 0 | 0 | 4 |
| 01 | 0x027F | 4x4 | exact | 0 | 44,715 (15,394/25,750/6,148; 1,174/1,281/3,231) | 0 | 0 | 0 | 0 | 0 |
| 02 | 0x027F | 2x2 | exact | 0 | 44,566 (15,174/25,965/6,297; 1,178/1,292/3,233) | 0 | 0 | 0 | 0 | 0 |
| 03 | 0x027F | off | exact | 0 | 45,325 (16,168/26,194/6,496; 2,202/2,189/6,484) | 0 | 0 | 0 | 0 | 0 |
| 04 | 0x027F | off | model | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 05 | 0x027F | off | round | 0 | 3,328 (3,328/1,664/1,664; 0/0/0) | 0 | 0 | 0 | 0 | 0 |
| 06 | 0x027F | off | floor | 0 | 2,496 (1,664/832/832; 832/416/416) | 0 | 0 | 0 | 0 | 0 |
| 07 | 0x027F | 4x4 | model | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 08 | 0x007F | off | exact | 0 | 45,325 (16,168/26,194/6,496; 2,202/2,189/6,484) | 0 | 0 | 0 | 0 | 0 |
| 09 | 0x007F | 4x4 | exact | 0 | 44,715 (15,394/25,750/6,148; 1,174/1,281/3,231) | 0 | 0 | 0 | 0 | 0 |
| 10 | 0x0C7F | off | exact | 0 | 44,733 (15,341/25,780/14,767; 1,082/1,069/766) | 0 | 0 | 0 | 0 | 0 |
| 11 | 0x0C7F | 4x4 | exact | 0 | 48,708 (14,569/25,335/14,148; 1,104/1,071/701) | 0 | 0 | 0 | 0 | 0 |
| 12 | 0x037F | off | exact | 0 | 45,325 (16,168/26,194/6,496; 2,202/2,189/6,484) | 0 | 0 | 0 | 0 | 0 |
| 13 | 0x0E7F | off | exact | 0 | 44,733 (15,341/25,780/14,767; 1,082/1,069/766) | 0 | 0 | 0 | 0 | 0 |
| 14 | 0x027F | off | exact | 0 | 45,325 (16,168/26,194/6,496; 2,202/2,189/6,484) | 0 | 0 | 0 | 0 | 0 |

In frames 05 and 06 every colour is a whole number. Ours differs there only in the
out-of-range patches (256 and above, and below 0), which our packing wrapped differently from
3dfx's chip (below).

**3dfx is repeatable.** Its second run, and frame 14 against frame 3 within a run, differ by 0
pixels. **3dfx's Glide 2 and Glide 3 draw the same 15 frames**, and so does our Glide 3.

The open item is the `4` in frame 00. Our Glide 3 leaves pixels (0..3, 0) black in the first
frame after `grSstWinOpen`: the start of the comb's first row, the first triangle drawn. It
does so in the candidate's run and in round 1's run of the dither build (029ae06c, the same
code); 3dfx's Glide 3 draws them. Glide 3 is not what Quake II uses, and it is not this
change's code. It is recorded as found.

**Where ours differed.** In frame 03, ours differed in:
- comb 14,607;
- random triangles 12,814;
- textured modulate 1,721;
- modulate with iterated alpha, blended, 2,442;
- additive 1,509;
- particles 380;
- alpha comb 4,748;
- flat step values 3,360;
- out-of-range values 3,744.

It did not differ in the whole-number textured and blended control, the whole-number Gouraud
control, or the byte round trip. The Quake II residual sat in the same places: models and
particles.

## What each DLL does with a fraction (within one DLL, dither off, 0x027F)

The pixels where its fractional frame differs from its own whole-number frame.

| DLL | vs `model` (packed) | vs `round` | vs `floor` |
|---|---|---|---|
| 3dfx Glide 2 (both runs) | 45,325 | 23,330 | 42,237 |
| candidate | 45,325 | 23,330 | 42,237 |
| ours f469ceea | **0** | 40,208 | 16,076 |

- Our old DLL drew a fractional colour exactly as if it had been handed the packed whole
  numbers. Across DLLs, too: ours `exact` == 3dfx `model`, 0 pixels.
- 3dfx's frame equals none of the whole-number frames. It keeps the fraction.

**The comb pins the start value.** Each row is a dither-off gradient (R 32+f to 56+f, G 64+f
to 80+f, B 96+f to 120+f across 640 px, f different per row and channel). Where a channel
steps to its next 565 value gives the start value the row behaves as if it had. Row 0 is whole
numbers and reads 0.025 below what was sent for every DLL: that offset comes from how the
estimate is taken (and where the chip samples), not from the DLL. The first 8 of 32 rows:

| row | sent R / G / B | 3dfx (and candidate) behaves as | ours f469ceea behaves as |
|---|---|---|---|
| 0 | 32.000 / 64.000 / 96.000 | 31.975 / 63.975 / 95.975 | 31.975 / 63.975 / 95.975 |
| 1 | 32.031 / 64.344 / 96.594 | 32.013 / 64.325 / 96.575 | 31.975 / 63.975 / 96.987 |
| 2 | 32.062 / 64.688 / 96.188 | 32.050 / 64.675 / 96.162 | 31.975 / 63.975 / 95.975 |
| 3 | 32.094 / 64.031 / 96.781 | 32.050 / 64.025 / 96.763 | 31.975 / 63.975 / 96.987 |
| 4 | 32.125 / 64.375 / 96.375 | 32.087 / 64.350 / 96.350 | 31.975 / 63.975 / 95.975 |
| 5 | 32.156 / 64.719 / 96.969 | 32.125 / 64.700 / 96.950 | 31.975 / 63.975 / 96.987 |
| 6 | 32.188 / 64.062 / 96.562 | 32.163 / 64.050 / 96.537 | 31.975 / 63.975 / 96.987 |
| 7 | 32.219 / 64.406 / 96.156 | 32.200 / 64.400 / 96.125 | 31.975 / 63.975 / 95.975 |

Over all 32 rows, behaves-as minus sent is:
- for 3dfx: -0.044 to -0.013 in R and B, and -0.025 to 0 in G. That is row 0's -0.025, give
  or take the estimate's one-pixel resolution (0.0375 in R and B, 0.025 in G), so 3dfx keeps
  the fraction.
- for ours: -0.994 to -0.025 in R and G (the fraction dropped), and -0.525 to +0.456 in B
  (rounded to nearest).

**The FPU's rounding mode changed our old DLL and nothing else.**
- Under the chop control words (0x0C7F, 0x0E7F), ours drew 16,076 pixels differently from its
  own 0x027F frame (12,757 with 4x4), all of them in blue: ours rounded B by the FPU's mode.
- 3dfx and the candidate drew identical frames under all six control-word settings.

## What 3dfx's Glide does (the behaviour, for the MiniGL team)

Measured black-box. No 3dfx code was read.
- **Vertex colours and alpha reach the chip unrounded.** A vertex colour of 32.4 draws as
  32.4, not 32. The chip interpolates from that value. With dither off, a pixel shows the
  integer part of its interpolated value, cut to 5/6/5 bits.
  - Example: a flat 47.999 is 5 in red; 48.001 is 6.
  - Our old packed Glide drew 47.999 as 6, because it rounded to the nearest 1/256 first and
    then dropped the fraction. It drew 47.5 as 5 in red but 6 in blue.
- **3dfx's Glide neither clamps nor wraps a colour; the chip decides.** 300 draws as 44, so
  nothing clamped it; 256 draws as 255, so nothing wrapped it. The candidate passes the float
  on unchanged and draws every one of these the same as 3dfx. Flat colours, dither off, seen as
  8-bit values:

  | sent | drawn by 3dfx | drawn by our old packed Glide |
  |---|---|---|
  | 255.5 | 255 | 255 in R and G; **B 0** |
  | 255.999, 256 | 255 | **0** |
  | 300 | 44 (it wraps: 300 - 256) | 44 |
  | -0.5 | 0 | **255** |
  | -10 | 246 (it wraps) | 236 |

  **So a MiniGL that wants a predictable colour must clamp to [0, 255] itself before calling
  Glide.** Overbright values such as 300 wrap in 3dfx's own stack too.
- **The FPU:**
  - No call v2iter made through 3dfx's Glide 2 (2.56.00.0459) or Glide 3 (3.03.00.0670) left the
    x87 control word changed (v2iter reads it before and after every call). Whether a call loads
    one and puts it back cannot be seen from outside; the output did not depend on it.
  - Their output is the same at 24-, 53- and 64-bit precision, rounding to nearest or chopping.
  - Drawing raised no inexact-result flag in the calls tested, so those calls did no rounding
    arithmetic on vertex data.
  - `grHints(GR_HINT_FPUPRECISION)`, the hint that hands the precision to Glide, was not tested.
  - The precision a game sets is the game's business: it changes neither the pictures nor
    anything Glide does with them.
- **3dfx's Glide 2 and Glide 3 draw identical pixels** for the same floats. So does our
  Glide 3, which already sent float colours (apart from the 4 pixels above).

## The fork change

Fork `voidsstr/retro3dfx-glide`, branch **`voodoo2-g3-iter`**, commit **`3184842`**, on top
of `voodoo2-g3` `eb967c4`. It is committed in the worktree `voodoo-cleanroom/build/v2fork-iter`.
The branch was pushed at the deploy (2026-12-23), with its successor **`e2706dd`** on top
(apply/APPLY.md). `voodoo2-g3` itself stays at `eb967c4`.

- **One line**: the Glide 2 cvg build turns the packed-colour option off, with a comment that
  quotes this measurement. That build is `glide2x/cvg/glide/src/Makefile.mingw`, the only
  makefile the lane builds with.
- With the option off, the triangle setup sends R, G, B and A as separate float parameters. That
  is the path the same source already takes for triangles with no iterated colour.
- **The points, lines, antialiased primitives and polygons follow the same switch.**
  - Points and lines were tested afterwards (v2iter 3 scene B): equal to 3dfx. The packed
    build had drawn them far off.
  - **The AA paths and the polygon paths changed too and are untested.** Neither Quake II nor
    Half-Life calls them (a whole timedemo of each counted, apply/APPLY.md).
- Glide 3 cvg was built that way already and needs no change.
- The fork's other Glide 2 cvg makefiles (`Makefile.DJ`, `Makefile.win32`, `Makefile.linux`)
  still build packed. The lane builds only with `Makefile.mingw`.

**The FIFO cost.** A triangle with iterated colour now sends 2 more 32-bit words per vertex
(R, G, B as three words instead of one), or 3 more with iterated alpha. 3dfx's DLL most likely
sends the same: the packed word cannot carry a fraction, and 3dfx's pixels keep it. Triangles
drawn without iterated colour are unchanged; how many of Quake II's carry it is not measured.
**The speed effect in Quake II is not measured here.** This stage ran only untimed black-box
tests. Measured afterwards:
- 593e9493 is 3.3 % slower than f469ceea with sound and 4.7 % renderer only (MEASURE.md);
- its successor cff8df2d, with setup procs of its own, is 1.3 % faster with sound and 1.0 %
  renderer only (apply/APPLY.md).

## The candidate

`out/` is git-ignored; `candidate_BUILD.txt` is its `BUILD.txt`. The tree was
`v2fork-iter @ 3184842 (voodoo2-g3-iter)` with CPU flags `-march=pentium -mtune=pentium`.

| file | md5 | size |
|---|---|---|
| **glide2x_v2.dll** (asm triangle setup, the one to deploy) | **593e94930429bdb3ea3f3890cf3ea7e6** | 236,558 |
| glide2x_v2_c.dll (C triangle setup) | e654b153bbcfcb5c754feee3cc5f6739 | 237,070 |
| **glide3x_v2.dll** | **7611b777fcfabd9547bedf81ebf2c4e5** | 262,158 |

- The P54C audit passed (only the three allowed functions), and no 3dfx art signatures were
  found.
- This candidate (593e9493) was never deployed: it was too slow (MEASURE.md). Its successor
  cff8df2d (fork `e2706dd`) was deployed on 2026-12-23 (apply/APPLY.md).

## The dither test again, over the candidate

`dith/`: `../../tools/v2dither` (V2DITH.EXE f497d66c, the dither job's exe) ran its six scenes
over 3dfx's Glide 2 and 3 and the candidate's Glide 2 and 3. Every scene of every run was
**0 pixels** from 3dfx's Glide 2 (`dith/compare_v2dither.json`). The candidate's raw scene
files equal the dither job's 3dfx scenes byte for byte. The dither fix still holds.

## Round 1, superseded (`r1/`)

The first round (20:37-20:39) ran `V2ITER` 1 over:
- 3dfx's Glide 2, twice;
- ours (f469ceea);
- 3dfx's Glide 3;
- our dither-build Glide 3 (029ae06c).

The tool had a bug. `grBufferClear` clears only the clip window, and V2ITER 1 left the clip
at the last region's. So from frame 2 on, the alpha comb (rows 384-447, 40,960 pixels)
blended over the previous frame's copy, the same way for every DLL.

V2ITER 2 resets the clip window before every clear, and round 2 above is the evidence.
Round 1 already showed, outside the alpha comb:
- ours `exact` == 3dfx `model`;
- 3dfx's Glide 2 == Glide 3 == our Glide 3, apart from the same 4 pixels in frame 0;
- the same FPU log.

## What was not done

In the Build stage (the first two were done later, in MEASURE.md and apply/APPLY.md):
- **The speed effect** of the extra FIFO words in Quake II (a timed run). This was not part of
  the Build stage.
- **Quake II and Half-Life pictures with the candidate.** Those are the measure stage's fixed-clock
  runs (`../dither1222/measure/` method).
  - Whether the Half-Life lights that departed (darker red, gaps up to 32) are this fault is
    not known. Both builds measured there packed the colour, and the departure appeared only
    with the dither change. Those runs will say. (MEASURE.md: the unpacked candidate removed
    them.)
- **Our Glide 3's first 4 pixels after `grSstWinOpen`** (frame 00 above): found, not fixed.

Still open after the Apply stage (apply/APPLY.md):
- the AA and polygon paths under the unpacked colour (untested; neither game calls them);
- `grHints(GR_HINT_FPUPRECISION)` (untested);
- why Half-Life's calls differ from run to run, and a recorder that loads in front of our Glide;
- our `grLfbReadRegion`'s dropped last column (three colour buffers, the third, a region starting
  part-way into a 128-byte block);
- the fork's `Makefile.DJ`, `Makefile.win32` and `Makefile.linux`, still packed.

## The box, left as found (`box_final.json`, 20:51)

- No V2ITER, V2DITH or game running, and no dialog up.
- `E:\` holds only what it held before (`GAMES`, `SAVE`, `t3vvtk05`), so both scratch folders
  are gone.
- `E:\GAMES\Quake2Win9x` holds one Glide, `glide2x.dll`, still **f469ceea**.
- The system `GLIDE2X.DLL` (33688d39) and `GLIDE3X.DLL` (d3adeab7) are unchanged.
- The Glide registry keys and the absence of any `voodoo2.ini` read the same before and after
  every round.
- The deploy hold was released at about 20:52, right after that check.

## Files

| file | what |
|---|---|
| `compare.json` | round 2: every frame, region, channel, comb row and FPU line (`v2iter_compare.py`) |
| `runs_20261222-204828.json`, `round2.log` | round 2's box records: batch, DLL md5, logs, frame md5s, box state |
| `png/` | 3dfx's frames 01 (4x4) and 03 (dither off), ours, and difference maps (ours vs 3dfx; candidate vs 3dfx, all black) |
| `dith/` | the v2dither re-run over the candidate |
| `r1/` | round 1 (superseded, see above) |
| `candidate_BUILD.txt` | the candidate build record |
| `box_final.json` | the box after the session |
| `raw/` | the raw frames, 9.2 MB a run, not committed |
| `MEASURE.md`, `measure/` | the Measure stage: Quake II speed and fixed-clock frames, Half-Life shots |
| `apply/APPLY.md`, `apply/` | the Apply stage: the review's fixes, the four-arm speed gate, the Half-Life capture and replay, the deploy |

The difference maps use these colours:
- black: equal;
- full red, green or blue: that channel is lower in ours;
- half strength: that channel is higher in ours;
- white: more than one step.

The tests are `tests/python/test_voodoo2_iter.py` (this file),
`tests/python/test_voodoo2_iter1222_measure.py` (MEASURE.md) and
`tests/python/test_voodoo2_iter1222_apply.py` (apply/APPLY.md).
