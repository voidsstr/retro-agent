# RtCW and Quake III on the V5 6000: what to build next (decision, clean-room lane, 2026-12-23)

**Lane:** clean-room (`voodoo-cleanroom/`). Our MesaFX ICD (MIT, fork HEAD `088f007`) over our h5 Glide 3
(GPL) on the Voodoo 5 6000 in `.124`. Not the vintage `retro-3dfx` lane.
**Status:** a decision page over three host-only analyses in this folder (`calib/`, `bytes/`, `interleave/`).
No box was contacted. No code was written. Nothing here ran on silicon, so every gain is a model number unless a
measured file is cited for it.
**Tags:** [V] = read in a file or computed from data, with the path. [I] = inferred.
**Paths:** `calib/`, `bytes/` and `interleave/` are in this folder. `perf_*` is under
`voodoo-cleanroom/vcr-kmd/evidence/`. `docs/` is `voodoo-cleanroom/docs/`.

**The problem in four facts.**
- RtCW 1024x768x16 runs 104.3-105.8 fps on our stack. Wicked3D's ICD over the same Glide runs 118.0: an 11 %
  gap [V `docs/remaining-work.md:195`].
- Both ICDs send the same vertex bytes through the FIFO, 700 against 708 KB a frame [V `perf_1219/rtcw/README.md`].
- Our CPU stalls 1.58 ms of a 9.98 ms traced frame on write-combined stores. The bus drains 230 MB/s and the
  CPU runs only 940 B ahead of it [V `calib/calib.json` "baselines"; `perf_1221/overlap2/README.md`].
- The shadow FIFO's P1 mirror, built to remove that stall, made every title 3-14 % slower, 6-11 times the
  simulator's bound [V `perf_1223/glide094m_shadow/README.md`].

## 1. The answer

**Build call deferral (lever D) next, in our ICD.** A large draw holds back its last calls, at least 940 B of
packets, and makes them at the ICD's next Glide call. The bus then drains them while the CPU sets up the next
draw, instead of the CPU waiting on them. Only the timing of the calls moves, so D is exact by construction, and
it needs no Glide change. The model gives **RtCW 1024x768x16 +1.6 to +2.5 %** (105.9 to 107.6-108.5 fps) and
**Quake III x16 +0.7 to +1.2 %**, other titles level [I: `interleave/results/rt_defer.txt`,
`interleave/results/q3_check.txt`]. The same candidate carries three cheap extras, all off by default: the slice
interleave's step-0 counters, and two test-only knobs that force W depth and constant colour, so the card
measures the byte slope that no run has measured yet [I]. The same `.124` session runs the shadow FIFO's cap
sweep on the existing P1 Glide, with no new build; that sweep decides P3. **Build the slice interleave (B) on top
of D only if** the session's counters pass and B's first step times under about twice its estimated cost a call.
B + D then gives **RtCW +3.6 to +4.9 %** and **Quake III x16 about +1.7 %** (at the estimated call cost) [I]. **Do not build P3 now.** The
model makes it an alternative to B + D, not an addition: its fixed costs, about 1.0 ms a frame, exceed the
0.66-0.83 ms of stall that B + D leave. It also loses Quake III x16 and TSE, and its model is untested on the
card [I: `calib/`]. Do not build P2, the every-site trickle, exact strips, a per-draw colour switch, a per-draw
clip fallback, or a flush at Mesa's `FLUSH_VERTICES`. **No FIFO lever moves Quake III 32-bit:** that frame is
card-bound and its gap is fill [V `calib/README.md`; `docs/remaining-work.md:196`]. B + D, the two exact
levers modelled together, close only 34-47 % of RtCW's gap to Wicked3D [I]. The two levers that reach further
change pixels, so they are your call: 0.1.102's inexact strips (RtCW +2.3 to +4.6 %, measured, no build) [V] and
W-buffer depth (RtCW +1.7 to +3.5 % [I], about +8 % together with B [I]).

**Where the exact levers would take the two titles** [I unless marked]:

| | RtCW 1024x768x16 | Quake III 1024x768x16 |
|---|---|---|
| today | 105.9 fps (9.447 ms body frame) [V `interleave/results/rt_interleave.txt`] | 154.4 fps (6.475 ms) [V `calib/data.json`] |
| + D | 107.6-108.5 (0.150-0.230 ms saved) | 155.5-156.3 (0.043-0.076 ms) |
| + B on top (B + D) | 109.7-111.1 (0.329-0.442 ms) | about 157.0 (0.107 ms) |
| Wicked3D, same box | 118.0 [V `docs/remaining-work.md:195`] | - |

Arithmetic: fps = 1000 / (frame - saving), for example 1000 / (9.447 - 0.442) = 111.05. The savings are the
model rows in `rt_defer.txt` and `q3_check.txt`.

## 2. The levers, ranked

Ranked by what each buys for its cost and risk, exact levers first. "Gain" is against today's path unless the
row says "over D". Notes and sources follow the table.

| # | lever | titles | expected gain | cost to build | risk | picture change | needs you |
|---|---|---|---|---|---|---|---|
| 1 | **D: call deferral**, `RETROGL_DEFER=940` (ICD) | RtCW x16, Quake III x16; the rest level | RtCW +1.6..+2.5 %, Q3 x16 +0.7..+1.2 % [I] | small to medium | low to medium | no | no |
| 2 | **B: slice interleave**, `RETROGL_SLICE=10` (ICD), on top of D | RtCW x16, Q3 x16; TSE unknown | over D: RtCW +2.5 / +1.2 / 0 % at 1x / 2x / 3x the estimated call cost. B + D: RtCW +3.6..+4.9 %, Q3 x16 about +1.7 % at the estimated call cost [I] | large | medium | no | no |
| 3 | **Inexact strips**, `RETROGL_STRIPS=2` (in the ICD since 0.1.102), RtCW only | RtCW x16 and 640x480x16 | RtCW x16 +2.3, +3.3 and +4.6 % in three gates; 640x480 +3.0 and +4.6 % [V] | none (a per-title setting) | low; B cannot run with it | yes, small | yes |
| 4 | **W-buffer depth** (drop the Z word) | 16-bit opens: RtCW x16, Q3 x16 | RtCW +1.7..+3.5 %, Q3 x16 up to +1.7 %, about 0 at 32 bpp; B + W RtCW +8.0 % [I] | the speed test small; the lever large | high | yes | yes |
| 5 | **C36: constant colour** on the two-unit lightmapped world | RtCW, Q3 | RtCW +1.2 %, Q3 +0.4 %, TSE +0.1 % [I] | medium | medium | no, if done right | no |
| 6 | **P3: shadow FIFO with ICD sites**, copies of 512 B or more (Glide + ICD) | RtCW only | RtCW +6.6..+7.6 % on its own baseline, +4.6..+5.5 % on the other (0.42-0.70 ms); Q3 x16 -1.2..-1.1 %, TSE -0.8..-0.7 % [I] | large | high | no | no |
| 7 | **Fused vertex kernel**, inside B only | RtCW, Q3 | +0.04 ms over B at 25 % of the vertex work [I] | medium | low | no | no |
| 8 | **Quake III 32-bit fill**: band height, SDRAM timing (outside this study) | Q3 x32 and other 32-bit fill-bound cells | unknown; the gap to X86 is 1-14 % [V] | unknown | card timing | no [I] | yes, attended |

**Notes, by row.**
1. **D.** Source: `interleave/README.md` "Call deferral", `interleave/results/rt_defer.txt`.
   - Gain: 0.218 ms at a 940 B tail and 0.2 us a deferral; 0.193 ms at 0.5 us; 0.150 ms at 1.0 us; 0.230 ms
     at a 1,300 B tail [I model rows]. 90.8 of 146.5 draws a frame defer [I].
   - A deferring draw hides at most one lead, 4.1 us, so 91 draws give at most about 0.37 ms a frame
     [I: 91 × 4.1 us].
   - What it takes [V design]: a delay line with its own pointer array, not the batched function's static
     one (`fxtris.c:1245`); a copy of a held clipped polygon before the next clip reuses its vertices
     (`t_vb_cliptmp.h:177`); `render_index` 0 only; a flush at `fxRunPipeline`'s entry and before every other
     direct Glide call. That is about 300 call lines: `fxdd.c` 89, `fxsetup.c` 86, `fxtris.c` 42, `fxapi.c` 38,
     `fxtexman.c` 26, `fxddspan.c` 18, `fxddtex.c` 4 [V grep, in `interleave/README.md`].
   - Risk: a missed flush draws held triangles under later state. A debug wrapper and the stub test catch it
     [I]. The 940 B lead was measured with a register-only spin; step A1 below checks it with work that misses
     cache [V `perf_1221/overlap2/README.md`; I].
   - D also works with `RETROGL_STRIPS` on: the held calls keep their primitive mode [V `interleave/README.md`
     risks].
2. **B.** Source: `interleave/README.md`, `interleave/results/rt_interleave.txt`.
   - Alone: 0.413 ms, +4.58 %, at 445 cycles a call plus 15 a tested triangle (595 cycles at k = 10) [I].
   - B and D fill the same idle bus, so they do not add: 0.413 + 0.218 = 0.631 ms apart, 0.442 together [I].
     Over D, B adds 0.442 - 0.218 = 0.224 ms at 1x its call cost, 0.329 - 0.218 = 0.111 at 2x, and
     0.199 - 0.218 = -0.019 at 3x [I arithmetic on `rt_defer.txt`].
   - What it takes [V design]: wrapper stages at `fxdd.c:1719` and `:1729`, 16-vertex blocks, stamps, a
     pending set, the fog `changed_inputs` restore, clipping per triangle, a verify mode, two harnesses.
   - Not eligible: Quake II and Counter-Strike (immediate mode), DOOM 3 (lighting and combiners), and any draw
     with `RETROGL_STRIPS` on [V `interleave/README.md` eligibility and gate plan].
3. **Inexact strips.** RtCW 1024x768x16 measured +2.3 % (`perf_1220/ubcolor/README.md:120`), +3.3 %
   (`perf_1220/strips/README.md:61`) and +4.6 % (`perf_1221/icd0105_xstrips/xssum.txt`) [V, collected in
   `bytes/oncard.txt`]. RtCW 640x480x16 +4.6 % and +3.0 % [V `perf_1221/icd0105_xstrips/README.md`].
   - It loses TSE -0.9 %, Quake III 32-bit -1.1 % and DOOM 3 -3.4 % [V same]. Quake III 16-bit gains
     +0.9..+1.2 % [V `bytes/oncard.txt`].
   - Pixels: 7 pixels of a 32-bit Quake III frame moved by 2 LSB, and 3 in another run. No RtCW pixel count is
     in the files read [V `perf_1221/icd0105_xstrips/README.md:64-66`].
   - It stays opt-in today [V `docs/remaining-work.md:213`].
4. **W-buffer depth.** Source: `bytes/README.md` §3, §5, §8; `bytes/oncard.txt`.
   - One dword a vertex is 12.6 % of RtCW's FIFO bytes: 21,866 × 4 / 694,348 [V `bytes/vsizes.txt`].
   - The stall model says RtCW +3.4 %. Strips of 2, the nearest measured byte cut, landed at 0.52-1.02 of the
     same model, so read W as +1.7..+3.5 % [I `bytes/oncard.txt`]. B with one dword fewer: 0.696 ms, +7.95 %
     [I `rt_interleave.txt`].
   - What it takes [I `bytes/README.md` §5]: emulate glDepthRange (weapon, sky), glPolygonOffset (decals),
     depth reads (TSE flares) and w ≠ 1 vertices (DOOM 3 shadow volumes); keep pixels nearer than 1 unit off
     depth 0 (TSE needs a scaled 1/w, k = 1/8); scale the bias by 256 at a native 32-bpp open.
   - Unknown until a W-mode depth ramp is read back on the card: the 16-bit W mantissa reading and the 24-bit W
     layout [V `bytes/README.md` "Open items"].
5. **C36.** Source: `bytes/README.md` §6.
   - A colour-mode switch costs about 2.8 us, the saving of 175-224 vertices. A two-unit draw carries at most
     90 vertices (RtCW), 38 (Quake III) or 30 (TSE) [I/V]. So C36 pays only inside a state validation that
     already happens, such as the two-unit/one-unit combine change [I].
   - A constant register and a zero-gradient iterated colour feed the combine the same 8-bit value, so the
     pixels should not change [I]. A 0 px frame comparison proves it.
6. **P3.** Source: `calib/README.md`. Its verdict: "the data cannot decide P3 as designed"; batched copies
   "probably" clear +3 % for RtCW [V].
   - In ms: +6.6..+7.6 % of the 9.855 ms baseline A' is 0.61-0.70 ms; +4.6..+5.5 % of baseline B (9.669 ms)
     is 0.42-0.51 ms [I: 9.855 - 9.855 / 1.066 = 0.610, and so on].
   - The model's own error on RtCW is 0.10-0.27 ms, 1.0-2.8 % of a frame [V].
   - What it takes: a Glide export, the ICD's sites, and the P1 correctness cells that never ran (TSE, DOOM 3,
     UE1, AA, the LFB lock cell, alt-tab) [V `perf_1223/glide094m_shadow/README.md`;
     `docs/research/v5-1222/shadow-fifo.md` §9.2].
7. **Fused kernel.** Fused at 25 % of the vertex work plus B: 0.452 ms, against B's 0.413 [I
   `rt_interleave.txt`]. Build it only inside B, and only if step 0 shows enough plumbing [V plan].
8. **Quake III 32-bit.** 121.8 fps against X86's 130.3 at 1024x768x32; "texture bandwidth"; "attended
   band-height and SDRAM-timing work proposed" [V `docs/remaining-work.md:196`]. That frame is card-bound:
   P1's mode-2 MakeRoom drains ran 2.92 a frame there against 0.26 at x16 [V `calib/README.md`]. W buys at
   most +0.7 % there [I `bytes/README.md` §4].

### What not to build

- **P3 now.** See "Why this order". Its decider needs no build (§3.3, step B).
- **The design's every-site trickle (P3 as written).** At a call cost of β it reads +2.4..+7.0 % on its own
  baseline and +0.9..+7.5 % on the other. It straddles +3 % [V `calib/README.md`].
- **P2, the trickle at Glide sites only.** RtCW +2.3..+4.4 % own, +0.4..+2.5 % on the other baseline, at call β
  [I `calib/README.md` Part 3]. The design calls P2 a measurement step, not a release [V
  `docs/research/v5-1222/shadow-fifo.md` §9.2].
- **P3 on top of B + D.** It would pay about 1.0 ms to remove at most 0.66-0.83 ms [I, below].
- **Exact strips.** Measured -1.2..-1.5 % in Quake III 16-bit, RtCW 640 and TSE [V
  `perf_1221/icd0105_xstrips/README.md`].
- **A colour switch at every draw.** It costs more than it saves on every traced title [I `bytes/README.md` §6].
- **B's per-draw clip fallback.** 0.315 against 0.413 ms [I `interleave/README.md`].
- **A D flush hung on Mesa's `FLUSH_VERTICES`.** `glUnlockArraysEXT` reaches it (`main/varray.c:826`) [V], and
  the renderer unlocks right after most draws, so D would hold almost nothing [I `interleave/README.md`].
- **Already measured and dropped:** COPYPLAN (neutral), CPU cull (equal), TNL_REUSE (gained nothing) [V
  `docs/remaining-work.md:195`, `:213-214`].

### Why this order (the arithmetic)

- **D before B.** D is the smaller build and exact. It keeps 69 % of its gain (0.150 against 0.218 ms) at
  1.0 us a deferral [I `rt_defer.txt`]. That is five times its estimate, and about four times P1's fitted cost
  of a fenced call (β = 418-575 cycles; 1.0 us = 2,005 cycles) [V β, `calib/README.md`].
  - D is also the cheapest test on the card of the stall model that B rests on. That model passes its
    self-check: RtCW 1.403 ms modelled against 1.576 measured, Quake III x16 0.342 against 0.302 [V
    `rt_interleave.txt`, `q3_check.txt`].
  - P1's miss came from three costs the simulator left out: mode 2's bus serialisation, a mirror cost about
    70 times its estimate (1.39-1.45 against 0.0195 cycles a byte), and a fenced call at every packet [V
    `calib/README.md` Part 2]. D copies no bytes, and its model already covers a call cost of four times β
    [I].
  - B's estimated cost a call, 595 cycles, is the size of β. That is why step 1 times it before any timed gate
    [I].
- **B only if its call cost is low.** With D in, B adds +2.5 % at its estimated cost, +1.2 % at twice and
  nothing at three times [I, row 2 above]. B is a large build, so it must earn it.
- **B + D before P3.** P3 alone saves 0.42-0.70 ms in RtCW; B + D save 0.442 ms [I]. The difference, -0.02 to
  +0.26 ms, is the size of P3's own model error (0.10-0.27 ms) [V/I]. P3 loses Quake III x16 and TSE; B + D do
  not [I]. P3 needs a Glide export and P1's unrun cells; B + D stay inside the ICD [V].
- **P3 does not add to B + D.** P3's fixed costs in RtCW: copy 0.185 + misses 0.481 + sites 0.068 + calls
  0.225-0.251 + drain stall 0.036-0.037 = 1.00-1.02 ms a frame [V parts in `calib/calib.json`, the two main
  fits; the sum is mine]. The stall left after B + D is 0.658 ms in the model [I `rt_defer.txt`], or
  1.576 - (1.403 - 0.658) = 0.831 ms on the measured scale [I]. So P3 on top would lose about 0.17-0.36 ms
  [I: 1.00 - 0.831, 1.02 - 0.658].
- **The picture levers go further.** W adds to B almost fully: 0.413 + 0.311 = 0.724 apart, 0.696 together
  [I `rt_interleave.txt`]. Strips cannot run with B [V].
- **The gap to Wicked3D** is 0.93-1.31 ms a frame at 1024x768, by the pair of runs used [V numbers, I
  comparability, `interleave/README.md`]. B + D close 34-47 % of it (0.442 / 1.305, 0.442 / 0.932) and B with
  one dword fewer 53-75 % (0.696 / 1.305, 0.696 / 0.932) [I]. The bytes are the same, so Wicked3D's lead is
  CPU time or better overlap [I]. Wicked3D sends each triangle in its own `grDrawTriangle` call, 7,356 a frame
  [V `perf_1219/rtcw/README.md`], which interleaves its work with its stores by itself [I]. No file shows how
  much of its lead is stall; step B2 below would.

## 3. The next build

### 3.1 What goes in it

One ICD candidate. Every new behaviour is off by default. No Glide change. Base: the fork HEAD the analyses read
(`088f007`, 0.1.105), or 0.1.106 if its PGO + LTO gate passes first (`perf_1223/icd0106pgo`) [I].

1. **D, `RETROGL_DEFER=<bytes>`**, as `interleave/README.md` "Build plan" D1 [V design]:
   - unset or 0 = off; 940 = on;
   - eligible: draws expected to send at least 1,880 B (about 26 tested triangles) at `render_index` 0;
   - a delay line of `grDrawVertexArray` and `grDrawTriangle` calls, with its own pointer array;
   - a held clipped polygon's vertices are copied aside before the next clip;
   - flush at `fxRunPipeline`'s entry and before every other ICD Glide call: clear, swap, LFB, read pixels,
     finish and flush, texture download, the direct state calls, make-current, destroy;
   - a debug build wraps every Glide entry the ICD uses and asserts that nothing is held;
   - counters under `FX_PROFILE`: deferrals a frame, held bytes, flushes by kind of site.
2. **B's step-0 counters, and nothing else of B** [V `interleave/README.md` step 0]: eligible draws and bytes,
   `ClipOrMask` draws, clipped and rejected triangles, triangles per eligible draw, `kcyc_vtx/f`,
   `kcyc_emit/f`, `verts/f`.
3. **Two test-only knobs for the byte slope** [V proposal, `bytes/README.md` "Next step"; the names are mine]:
   - `RETROGL_TEST_WDEPTH=1`: W depth mode where the ICD sets Z mode today (`fxdd.c:1821`), with no emulation.
     Glide then drops the Z word by itself (`gglide.c:4530-4541`) [V `bytes/README.md` §5.1].
   - `RETROGL_TEST_WHITE=1`: constant white colour and alpha in every combine, so Glide drops PARGB
     (`gglide.c:4510-4521`) [V `bytes/README.md` §6].
   - The pictures are deliberately wrong. Read from the environment only; never a default, a registry value or a
     launcher setting.
4. **`glidelab`** (our tool, `vcr-kmd/tools/glidelab.c`): an overlap mode whose spin walks 64 KB to 1 MB of
   memory instead of registers, for step 0b [V plan, `interleave/README.md`; the option name is open].

### 3.2 Host tests (all before any `.124` run; `bash tests/run_all.sh` green)

1. **The deferral harness**, `tests/native/harness/icd_defer_real.c` + `tests/python/test_icd_defer_real.py`
   (names proposed). The fork's true code, extracted with `git show` (the `test_icd_compact2_real_mesa.py`
   pattern), runs under a recording Glide stub (the `icd_cubeface_raster_real.c` pattern) [V both exist].
   - Every sequence runs at `RETROGL_DEFER=0` and `=940`. The flattened triangle streams must be equal. No Glide
     call but a held draw's may run while calls are held.
   - Sequences: compiled-array locks with several passes; unlocked draws; draws just under and just over
     1,880 B; one and two clipped polygons in the held tail; a texture change, a clear, a swap, an LFB lock and a
     read-pixels right after a deferring draw; make-current and destroy with calls held; `render_index` ≠ 0;
     strips on.
   - Mutants that must FAIL: no flush at `fxRunPipeline`'s entry; no copy of a held clipped polygon; held calls
     on the batched function's static pointer array; deferral at `render_index` ≠ 0; no flush before a swap or
     an LFB lock.
2. **Flush coverage**, `tests/python/test_icd_defer_source.py` (name proposed): every direct `gr*` call line in
   `fxdd.c`, `fxsetup.c`, `fxtris.c`, `fxapi.c`, `fxtexman.c`, `fxddspan.c` and `fxddtex.c` either goes through
   the flushing wrapper or sits on a reviewed list with its reason. A Glide call added later then fails the test
   [I].
3. **Off by default** (same file): no environment value means `RETROGL_DEFER=0` and both test knobs off; the
   counters do not change the Glide stream (stub, counters on against off); the built DLL has no SSE2
   instruction, the base's imports, and no new `fldcw` or `ldmxcsr` (the `test_icd_d3palsse_source.py`
   pattern) [V pattern exists].
4. **The test knobs** (stub): `RETROGL_TEST_WDEPTH=1` changes only the depth-mode call; `RETROGL_TEST_WHITE=1`
   only the combine and constant-colour calls [I].
5. **`glidelab`'s new option**: its parser and its cell list, in the style of the existing `glidelab_ov.h`
   checks [I].
6. **The gate's dry run** under `checks/guard.py`, as `perf_1223/icd0106` did [V `interleave/README.md`].

### 3.3 The `.124` session

Two queue steps, each in its own clean cfg 5 boot (4 chips, no AA) through `v56k_aa_round.py`, after the steps
already queued. Box safety as `perf_1223/icd0106`: the `gatebox.py` hold refreshed per piece, `box_state.py` and
`local_glides.py` before and after, `put_back` on every exit, the downgrade guard [V `interleave/README.md` gate
plan]. Arms are cell environments through `v56k_bench --env`, interleaved cell by cell [V]. This page writes no
queue file and no script.

**Step A: the ICD candidate** (about 3 h [I: 83 timed cells; `perf_1223/icd0106` ran 83 cells in 2 h 27 min]).

| round | cells | arms | runs | what it answers |
|---|---|---|---|---|
| A0, untimed | RtCW x16 and Quake III x16, counters on | `d0` | 1 each | step 0: stop B if eligible draws carry under about half of RtCW's vertex bytes, or if `kcyc_vtx + kcyc_emit` is under about 0.5 ms a frame [V plan]. D's counters against the model's 90.8 deferrals, 65.7 state flushes and 25.1 vertex-work flushes a frame [V `rt_defer.txt`] |
| A1, untimed | `glidelab` overlap, spin walking 64 KB / 256 KB / 1 MB | - | as `perf_1221/overlap2` | step 0b: does the 940 B lead hold when the CPU's work misses cache |
| A2, untimed | frames at demo frame 300: RtCW x16, Quake III x16 and x32 | `d0` / `d940` | 1 + 1 | `trishot` + `framecmp`, plus two `vcrctl fbshot --clut` 3 s apart that must agree: 0 px [V method, `interleave/README.md`] |
| A3 | RtCW x16, 1 warm-up | `d0` / `d940` | 6 + 6 | D: +1.6..+2.5 % expected [I] |
| A4 | Quake III x16 and x32 | `d0` / `d940` | 4 + 4 each | x16 +0.7..+1.2 % [I]; x32 level, which also checks D's cost on a card-bound frame |
| A5 | TSE 1024x768x32 | `d0` / `d940` | 2 + 2 | level or up |
| A6 | Quake II x32; DOOM 3 640x480x32 | `d0` / `d940` | 3 + 3; 1 + 1 | level |
| A7 | layout: the last gated ICD against the candidate, both at `d0`, A B A | RtCW x16, Quake III x16, TSE | 2 each | separates code layout from the lever: 0.1.106 failed its gate on -0.25 / -0.27 % of layout [V `docs/remaining-work.md:130`] |
| A8 | byte slope: RtCW x16 and Quake III x16, all at `d0` | off / W / white / both | 3 each | the first clean byte cut on the card: -12.6 % and -25 % of the bytes. Expect W in RtCW +1.7..+3.5 % [I]. No picture verdict: the pictures are wrong by design. At 16 bpp neither title is card-bound, so the change reads as bytes [I] |

Count: A3 13 + A4 16 + A5 4 + A6 8 + A7 18 + A8 24 = 83 timed cells.

**Step B: the Glide side, no new build** (about 45 min [I]).

| round | cells | arms | runs | what it answers |
|---|---|---|---|---|
| B1 | Quake III x16 on P1 Glide 094m (C DLL `f202aa9a`, fork `7b4d28e`), staged beside `quake3.exe` by the bench's `quake3:allours` class | m0; `FX_GLIDE_SHADOWFIFO=2` with `FX_GLIDE_SHADOWFIFO_CAP` = 16384 / 4096 / 1024 / 0 | 3 or more each, interleaved | c_u (the cost of an unfenced copy call) and the extra mode-2 cost: the decider in `calib/README.md` [V] |
| B2, untimed, optional | RtCW x16 under Wicked3D (`r_glIgnoreWicked3D 0`) over the FIFOSTAT Glide 094l (`448c4535`) | - | 1 | Wicked3D's own stall, so how much of its lead is overlap [I]. Its per-triangle calls carry about 0.6 ms of hook cost to subtract [I: 7,356 × 165 cycles / 2,004.5 cycles a us] |

- Cap 0 has never run on the card [I: P1's gate ran the default cap only]. It parses and is kept, and it copies every packet with no packet fence [V
  `calib/README.md`, from fork `7b4d28e`, read and not quoted]. Every armed P1 cell so far closed cleanly [V
  `perf_1223/glide094m_shadow/README.md`].
- The knobs are the ones P1 shipped [V `docs/remaining-work.md:128`; `calib/README.md`].

### 3.4 What each result decides

| result | decision |
|---|---|
| RtCW `d940` mean at least +1.5 % over `d0`, every `d940` run above `d0`'s median; every other title within `d0`'s spread; 0 px; no log growth [V criteria, `interleave/README.md` D3] | D passes. It can be the default in the next ICD. Making it `.124`'s system ICD waits for your READY, as `deploy0104` does [V `docs/remaining-work.md:139-143`] |
| D gains under about +1 % in RtCW | the stall model is wrong on the card. Do not build B on it. Read A0 and A1 first [I] |
| A0 fails its stop rule, or A1 shows the lead collapsing when the work misses cache | do not build B [V plan; I] |
| A8: W buys RtCW under about +2 % | drop W without asking you [V `bytes/README.md` "Next step"] |
| A8: W buys RtCW +2 % or more | question 2 in §4 |
| A8: the white arm meets its model slope | C36 joins the build after next [I] |
| B1: cap 0 under +0.376 ms | c_u under 377 cycles: even the every-site trickle clears +3 % on both baselines [V `calib/README.md`] |
| B1: cap 0 under +0.702 ms | c_u under 835 cycles: the batched P3 clears +3 % on both baselines [V] |
| B1: cap 0 over +0.515 ms | the trickle fails even on its own baseline [V] |
| B1: cap 4096 or 1024 off both prediction columns by more than 0.05 ms | the model's mode-2 physics is wrong; its P3 numbers are not used [V] |
| every B1 outcome | refit m, c_u and the extra cost on the four caps, and re-run `calib/calib.py`'s P3 step [V] |

### 3.5 The build after (the session decides it)

- **D passed, and A0 and A1 hold:** B step 1, `RETROGL_SLICE=block`, timed with rdtsc in an untimed cell. Go on
  to `RETROGL_SLICE=10` only if the cost a call at k = 10 is under about twice the 595-cycle estimate (about
  1,200 cycles). Stop B at three times (about 1,800 cycles): B + D then gain less than D alone [I
  `rt_defer.txt`]. Then steps 2-5 and the gate in `interleave/README.md`, with D on in both arms (RtCW passes at
  +1 %) [V plan].
- **B stopped, and B1 favours the batched P3:** P3 for RtCW only, after P1's unrun correctness cells [V
  `perf_1223/glide094m_shadow/README.md`].
- **C36,** if A8's white arm confirms the slope [I].
- **W,** only after you answer question 2.

## 4. Decisions for you

1. **Inexact strips for RtCW, now?** `RETROGL_STRIPS=2` is already in the ICD. It measured +2.3, +3.3 and
   +4.6 % in RtCW 1024x768x16 in three gates [V]. It needs no build; a per-title setting would do, for example in
   RtCW's staged launcher [I].
   - The cost: a strip hands the triangle setup each triangle in a different vertex order. That moved 7 pixels
     of a 32-bit Quake III frame by 2 LSB, and 3 in another run [V]. No RtCW pixel count is in the files read [V].
   - It is slower in TSE, Quake III 32-bit and DOOM 3 [V], so it would be RtCW only.
   - B cannot run on strip draws [V]. If B is built, the two compete, and RtCW gets measured both ways then. D
     works with strips on [V].
   - **Do you accept a few pixels moved by 2 LSB in RtCW for about 2-5 % now?**
2. **W-buffer depth, if the speed test pays?** If step A8 shows W buys RtCW at least about +2 %, the real lever
   would give RtCW x16 about +1.7 to +3.5 % and Quake III x16 up to +1.7 %, about nothing at 32 bpp, and about
   +8 % in RtCW together with B [I]. The cost is a picture change and a large ICD job:
   - depth steps move from Z's spacing to 1/w's: finer far away at 16 bpp (0.24 against 3.8 units at 1,000
     units, if the mantissa reading is the full one), coarser close up [V `bytes/README.md` §5.2];
   - glDepthRange, glPolygonOffset and depth reads must be emulated, or the weapon pokes through walls, decals
     flicker and the sky can sort wrongly [I];
   - at 32 bpp the W layout is unknown, and TSE could get coarser [I]; it would most likely be limited to
     16-bit opens [I].
   - **Do you want it built if the test shows +2 % or more, and will you judge its pictures before it ships?**
3. **Quake III 32-bit.** No FIFO lever moves it: that frame is card-bound [V `calib/README.md`]. The proposed
   lever is attended band-height and SDRAM-timing work [V `docs/remaining-work.md:196`]. **Do you want that work
   scheduled, and when can you be at `.124` for it?**

## 5. What stays open

- **The lead under cache misses.** Whether the 940 B lead holds when the CPU's work between bursts misses cache.
  Step A1 measures it. D's and B's gains depend on it [I].
- **B's real cost a call.** Only step 1's rdtsc gives it. At three times the estimate B adds nothing to D [I].
- **The byte slope on the card.** No clean byte cut has been measured. Strips landed at 0.52-1.02 of the model
  [V `bytes/oncard.txt`]. Step A8 measures it.
- **P3's two unmeasured numbers:** c_u, and how much of mode 2's cost is per byte [V `calib/README.md`]. B1 pins
  them. Even then, the model's own RtCW error (0.10-0.27 ms) stays until P3 itself is measured on RtCW [V].
- **How much of Wicked3D's lead is stall.** No file shows it [V `interleave/README.md`]. B2 would. The two runs
  also differ in mode and refresh: Wicked3D 1152x864 @ 60 Hz, ours 1024x768 @ 100 Hz [V
  `perf_1219/rtcw/README.md`].
- **W's precision:** the 16-bit mantissa reading and the 24-bit layout need a W-mode depth ramp read back on the
  card [V `bytes/README.md`].
- **Titles without a trace.** No in-game FIFOSTAT trace exists for Counter-Strike, Quake II or DOOM 3; their
  numbers are bounds [V `bytes/README.md`]. TSE's eligibility for B is unknown until step 0 [V
  `interleave/README.md`].
- **D's cost on card-bound frames** (Quake III x32) is unmeasured; A4 checks it [I].
- **RtCW's pixel change under inexact strips** is not in the files read [V].
- **Code layout** moves a title by about 0.3 % [V `docs/remaining-work.md:130`]. A7 separates it. D's lowest
  predicted RtCW gain, +1.6 %, is about five times that [I].
- **P1's unrun cells** (TSE, DOOM 3, UE1, AA, the LFB lock cell, alt-tab) matter only if P3 is ever built [V
  `perf_1223/glide094m_shadow/README.md`].

## 6. Evidence

| folder | what it settles | key outputs |
|---|---|---|
| [`calib/`](calib/README.md) | the mirror's costs fitted to P1's measured slowdowns; P3 predicted again; the cap sweep that decides it | `calib/README.md`, `calib.txt`, `calib.json`, `data.json`, `checks.txt` |
| [`bytes/`](bytes/README.md) | what dropping a vertex word buys; W's picture risks; C36's switch cost; strips as a check of the byte slope | `bytes/README.md`, `levermodel.txt`, `oncard.txt`, `vsizes.txt`, `bounds.txt`, `precision.txt`, `precision_tse.txt`, `sensgrid.txt` |
| [`interleave/`](interleave/README.md) | B and D: designs, models, build plan, host tests, the `.124` gate plan | `interleave/README.md`, `results/rt_interleave.txt`, `results/rt_defer.txt`, `results/q3_check.txt`, `results/facts.txt` |

Read, not changed: `perf_1222/glide094l_fifostat/traces`, `perf_1223/glide094m_shadow`, `perf_1221/overlap2`,
`perf_1219/rtcw`, `perf_1221/icd0105_xstrips`, `docs/remaining-work.md`, `docs/research/v5-1221/host-fifo.md`,
`docs/research/v5-1222/shadow-fifo.md`, `docs/research/v5-1222/fused-vertex-path.md`.

## Rules kept

- No box contact of any kind.
- Only this file was written, inside this folder. Nothing was staged or committed.
- GPL Glide code is cited by file and line, never quoted. No 3dfx or Wicked3D binary was disassembled.
