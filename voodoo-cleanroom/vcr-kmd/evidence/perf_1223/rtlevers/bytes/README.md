# Fewer FIFO bytes: what dropping a vertex word buys (clean-room lane, 2026-12-23, host-only)

**Lane:** clean-room (`voodoo-cleanroom/`). This covers our ICD (MesaFX 6.2, fork HEAD `088f007`) and our h5
Glide 3 on the Voodoo 5 6000 in `.124`. It is not the vintage `retro-3dfx` lane.
**Status:** this is analysis of archived data on the host only. No box was contacted. Nothing here ran on silicon.
Every fps below is a model number unless a measured file is cited for it.
**Tags:** [V] means read in a file or computed from data, with the path given. [I] means inferred.

## After the review (2026-12-23)

An adversarial review raised five findings. Each was re-checked against the data:

| # | finding | held? | what changed |
|---|---|---|---|
| 1 | W breaks DOOM 3's shadow volumes: their w = 0 vertices get a finite depth that depends on the extrusion's length | yes | New §5.3 row with a fix (send w_obj/clip_w, clamped at 2^-16). DOOM 3's W bound now holds only with that fix. |
| 2 | Every pixel nearer than 1 world unit gets depth 0, and TSE's front clip is 0.25 | yes | New §5.2b and `precision_tse.py`. TSE needs a scaled 1/w (k = 1/8: no dead zone, far limit 8,192 m). At 32 bpp, W is coarser than TSE's Z24 unless W24 has 8 more mantissa bits. |
| 3 | At 32 bpp, a 16-bit cast after the shift kills the W depth bias | no, but my own text was wrong too | The cast is in `_grDepthBiasLevel`, which only a GLIDE_DEBUG build calls. The release path stores the level unshifted, or ×256 on a promoted open. So at a native 32-bpp open the ICD must scale W biases by 256 itself. See §5.2 and `biascheck.py`. |
| 4 | "±25 %" and "only one bus setting passes" are not supported | yes | `sensgrid.py`. 32, 37 and 25 pairs pass per title, and 8 pass on all three. Over those 8, W moves −2.6 to +0.1 % (RtCW), −9.4 to 0 % (Quake III) and −21.7 to +1.6 % (TSE). See §3. |
| 5 | The byte slope is untested, strips of 4 cut bytes and gained nothing, and §10's "CPU-side miss" was wrong | yes, in substance | `oncard.py`. Strips also send back faces to the chip, hit the chip's setup ceiling and add Glide calls. Counting those, strips of 4 miss the model by 1.7 points, not 3.3, and three of the four strip cases land within about a point. RtCW strips of 2 is the case most like W; it measured 0.52-1.02 of the setup-aware model. So read W's RtCW gain as +1.7 to +3.5 % [I]. §8 and §10 are rewritten; §10's shadow-FIFO lines now follow `../calib/README.md`. |

## The question

RtCW at 1024x768x16 runs at about 102 fps on our stack. Wicked3D over our Glide runs at about 118
(`perf_1219/rtcw/gs_*16q.jsonl`) [V]. The CPU spends about 2.7 ms of a 9.7 ms frame in
`__grDrawTriangleList`, mostly stalled on write-combined stores to the card
(`perf_1221/rtstk/README.md`) [V]. This page sizes the levers that send fewer FIFO bytes for the
same vertices:

- (i) W-buffer depth;
- (ii) constant colour;
- (iii) any other per-vertex word;
- (iv) strips, which are noted only.

## The answer

- **The traced titles send almost only 28 B and 36 B vertices** [V `vsizes.txt`].
  - 28 B is XY PARGB Z W ST0 [I].
  - 36 B is the same plus ST1, the second texture unit [I].
  - So one dword a vertex is **12.5-12.6 % of all FIFO bytes**: in RtCW, 21,866 × 4 / 694,348 = 12.60 % [V].
- **(i) W-buffer: the largest lever, but it changes pixels.**
  - It removes the Z word from every textured vertex. The stall model gives:
    - RtCW x16 102.0 → 105.5 fps (+3.4 %). Read it as +1.7 to +3.5 % (§10, `oncard.txt`) [I];
    - Quake III x16 154.4 → 157.0 (+1.7 %);
    - TSE x32 52.4 → 53.2 (+1.4 %) [I, `levermodel.txt`], but only with a scaled 1/w (§5.2b).
  - The other cells:
    - Quake III x32 ≤ +0.7 %;
    - RtCW x32 ≈ 0;
    - CS 1.6 ≤ +0.8 %;
    - Quake II ≤ +2.1 %;
    - DOOM 3 ≤ 1.5-3.5 % [I, `bounds.txt`], but only once its shadow volumes' w = 0 vertices are fixed (§5.3).
  - Read every model number here as more likely high than low, by up to about half (§10) [I].
  - The ICD must also do several things, or visible regressions follow:
    - emulate glDepthRange, glPolygonOffset and depth reads;
    - handle homogeneous (w ≠ 1) vertices;
    - keep every pixel farther than 1 world unit (§5.2b).
  - At 32 bpp the 24-bit W layout is unknown, and W may cost precision there. For TSE it does unless W24 has
    extra mantissa bits (§5.2b).
  - **This is a PICTURE decision for the user, not a speed knob.**
- **(ii) Constant colour: small, and exact if done right.**
  - Dropping PARGB on the lightmapped world (the 36 B class) gives:
    - RtCW +1.2 %;
    - Quake III +0.4 %;
    - TSE +0.1 % [I].
  - The gain is there only if the colour mode changes in a state validation that already happens.
    One extra switch costs about 2.8 µs, which is the saving on 175-224 vertices [I]. A dual-texture draw carries
    at most 90 (RtCW), 38 (Quake III) or 30 (TSE) vertices [V `bounds.txt`].
  - So switching for each draw loses.
- **(iii) Little is left.** Glide already drops the optional words [V]. The one sizeable case is DOOM 3's
  colour-masked shadow pass: ≤ 0.9-2.2 %, and only if those vertices carry PARGB today [I].
- **(iv) Strips:** exact strips (XSTRIPS) were slower and are not adopted [V `perf_1221/icd0105_xstrips/README.md`].
  §8 uses the measured strip runs as a check on the model's byte slope.
- **The levers do not close the Wicked3D gap.**
  - W plus the lightmap colour takes RtCW to 106.8 fps in the model, against Wicked3D's 117.8.
  - Wicked3D sends 30.75 B a vertex; we send 30.77 [V `bounds.txt` §1]. Its lead is not FIFO bytes [I].
- **Trust:**
  - The bus constants are not the big doubt. Eight bus settings pass the self-check on all three titles. Over
    them, W's saving moves −3 to 0 % (RtCW), −9 to 0 % (Quake III) and −22 to +2 % (TSE) [V `sensgrid.txt`].
  - The byte slope is the big doubt. No clean byte cut has been measured.
  - The nearest case is RtCW strips of 2. Its three rounds measured 0.52, 0.74 and 1.02 of the saving the model
    gives once the chip's setup ceiling is added (§8) [V measured; the model is I, `oncard.txt`].
  - **Measure the slope first** (see "Next step").

## Method

| script | what it does | output |
|---|---|---|
| `vsizes.py` | decodes every vertex packet in the 094l FIFOSTAT traces into vertex count × vertex size, then counts what each lever removes | `vsizes.txt`, `vsizes.json` |
| `levermodel.py` | replays the traced frames through the measured stall model with the lever's bytes removed | `levermodel.txt`, `levermodel.json` |
| `sensitivity.py` | re-runs the W lever over nine bus-rate and lead pairs | `sensitivity.txt`, `sensitivity.json` |
| `bounds.py` | the cells with no usable trace, the cost of a colour-mode switch, the Wicked3D byte check | `bounds.txt`, `bounds.json` |
| `precision.py` | depth resolution of Z against W in world units | `precision.txt`, `precision.json` |
| `biascheck.py` | what a depth-bias level puts in zaColor at 32 bpp in W mode, on Glide's release path and its debug-only one (review finding 3) | `biascheck.txt` |
| `precision_tse.py` | W at TSE's scale: the near dead zone, a scaled 1/w, depth steps against Z16 and Z24 (finding 2) | `precision_tse.txt`, `precision_tse.json` |
| `sensgrid.py` | the W lever over a fine grid of bus rate and lead, 180 pairs a title (finding 4) | `sensgrid.txt`, `sensgrid.json`, `sensgrid_{rt,q3,tse}.json` |
| `oncard.py` | the measured strip runs against the model's byte slope (finding 5) | `oncard.txt`, `oncard.json` |

Rerun in that order, from this folder, for example `PYTHONDONTWRITEBYTECODE=1 python3 vsizes.py > vsizes.txt`.
Each script writes its `.json` itself. The variable keeps a `__pycache__` out of `perf_1222/glide094l_fifostat`.
`sensgrid.py` runs in two steps: `run rt`, `run q3` and `run tse` (about 1-6 minutes each), then `summary > sensgrid.txt`.
`oncard.py` reads `levermodel.json`, so it runs after `levermodel.py`.

**Inputs.** All are read-only. The traces are `perf_1222/glide094l_fifostat/traces/fifostat_{rt,q3,tse,ut,d3}_fs.bin`.
They are read through that folder's `fifosim.py` (100 usable frames each, 12 for DOOM 3). The other inputs are:
- the Glide stats `perf_1219/rtcw/gs_*.jsonl` and `perf_1215/reinventfx/pixstats_cfg5/gstats_q3_1024x32.jsonl`;
- the shadow-FIFO run `perf_1223/glide094m_shadow/` (`speed.txt`, `sflogs/`, `round_*/*/results.csv`);
- the RtCW profile `perf_1221/rtstk/prof_rt_stk.report.txt`;
- the DOOM 3 pass table in `voodoo-cleanroom/docs/research/v5-1222/fused-vertex-path.md`;
- source read for the engines and the chip: Quake III's GPL renderer in
  `/home/voidsstr/.retro-fleet/patch-src/q3-baseq3-ui/id-q3a/code/renderer/`, our Glide clone in
  `voodoo-cleanroom/build/retro3dfx-glide-094i/glide3x/h5/glide3/src/` and 3dfx's Napalm spec
  `/home/voidsstr/development/retro-3dfx/3dfx Driver Code/H5/DOCS/avenger_spec.doc` (read, paraphrased only).
  The clone's `gxdraw.c:382`, `gxdraw.c:511` and `gstrip.c:201` are the trace's site lines [V].
  No source for RtCW, Quake II, GoldSrc, TSE or DOOM 3 is on the host, so their engine facts are [I].
- added for the review:
  - the strip-run logs and rounds: `perf_1220/strips/`, `perf_1220/ubcolor/`, `perf_1221/icd0105_xstrips/`;
  - the triangle-path timings `perf_1220/tris/README.md`;
  - the overlap measurement `perf_1221/overlap2/README.md`;
  - the sibling calibration `perf_1223/rtlevers/calib/README.md`;
  - the TSE settings `perf_1223/glide094m_shadow/tse_persist_before.ini`;
  - the DOOM 3 renderer notes `voodoo-cleanroom/docs/research/doom3-v5/r01-doom3-renderer.md`;
  - the Glide stats `perf_1215/prof/gstats_tse.jsonl`.

**Decode.** A vertex packet is one room-check session at one of three sites [V `fifosim` site table]:
- `gxdraw.c:382`, a GR_TRIANGLES list of up to 15 vertices;
- `gxdraw.c:511`, one triangle;
- `gstrip.c:201`, a fan or strip.

Its bytes are 4 + nv × vsize.
- The decode keeps every (nv, vsize) that fits: nv a multiple of 3 up to 15 for lists, 3 for a triangle, 3-15
  for fans.
- vsize is limited to the sizes the ICD's layout can produce, none above 40 B. The layout is XY PARGB Q Z ST0,
  plus ST1 (fork `fxglidew.c:122-150`) [V].
- Where two fits remain, it takes 28 then 36 B first. It also prints the lever's range if every ambiguous packet
  went the other way.
- That range is narrow for RtCW and Quake III. It is wide for TSE: its 116 B fans are 4 × 28 or 7 × 16 [V `vsizes.txt`].

**Replay.** The model is `fifosim.model_today` [V].
- A session of B bytes costs I(B) = a + c·B of CPU. a and c are fitted on the trace's own unstalled sessions:
  RtCW 162.8 + 0.944·B cycles.
- The bus drains 230 MB/s. The CPU may run 940 B ahead of it.
- The stall is the time a session waits beyond I(B).

`levermodel.py` keeps two things fixed: the time between sessions (the game, the ICD, everything that is not a
room check) and each session's residual (measured duration − modelled).
- Each vertex packet shrinks by the lever's bytes. It then costs I(B′) plus its new stall, on a timeline that
  has moved earlier by everything saved so far.
- Card reads still clamp the bus, as in `model_today`.
- With nothing removed, the replay gives 0.000000 ms of change [V `levermodel.txt`].
- Only the stalled share of the bus time comes back. The rest of the bus time was already hidden behind CPU
  work.

## 1. What the vertices carry [V `vsizes.txt`]

| trace | FIFO B/frame | in vertex packets | vertices/frame | 28 B | 36 B | mean |
|---|---|---|---|---|---|---|
| RtCW 1024x768x16 (`WolfMP.exe`) | 694,348 | 97.9 % | 21,866 | 65.4 % | 34.6 % | 30.76 B |
| Quake III 1024x768x16 | 267,342 | 96.4 % | 8,421 | 73.3 % | 26.7 % | 30.14 B |
| TSE 1024x768x32 | 869,288 | 91.3 % | 27,181 | 91.1 % | 8.9 % | 28.70 B |

Two traces are not used for the levers [V]:
- UT 436 (`ut_fs`) runs GlideDrv, so our ICD does not build its vertices. Its vertex packets are only 14.3 % of
  its bytes (`vsizes.txt`), and its trace fails the model's self-check with a 43 % stall error
  (`perf_1222/glide094l_fifostat/README.md:14`, `traces/ut_fs.sim.txt:9`).
- DOOM 3's trace (`d3_fs`) is not its timedemo: 84 vertices a frame, most likely the loading screen
  (`perf_1222/glide094l_fifostat/README.md:22-23`).

**Which words make 28 and 36 B.** Our h5 Glide picks a vertex's words in `_grUpdateParamIndex`
(`build/retro3dfx-glide-094i/glide3x/h5/glide3/src/gglide.c:4450-4718`) [V]. It sends XY always and adds:
- packed colour when a combine uses iterated colour or alpha;
- 1/w when a unit textures;
- s/t per unit;
- Z for a Z-buffer.

The ICD forces iterated colour and alpha into every combine: the `|| 1` in fork `fxsetup.c:1238-1248` and
`2298-2307` [V]. So every textured vertex carries 7 words, and a two-unit one 9 [I].

## 2. Bytes each lever removes [V `vsizes.txt`; the ambiguity range in brackets]

| lever | words that go | RtCW x16 | Quake III x16 | TSE x32 |
|---|---|---|---|---|
| W | Z on every textured vertex | 87,464 B = **12.60 %** (12.14-12.67) | 33,682 = **12.60 %** (11.50-12.97) | 108,627 = **12.50 %** (9.36-12.60) |
| C36 | PARGB on the 36 B (two-unit) vertices | 30,224 = **4.35 %** (4.17-4.35) | 9,006 = **3.37 %** (2.59-3.37) | 9,631 = **1.11 %** (0.91-1.11) |
| Call | PARGB on every vertex (the ceiling) | 87,464 = 12.60 % | 33,682 = 12.60 % | 108,723 = 12.51 % |
| W + C36 | both | 117,688 = 16.95 % | 42,688 = 15.97 % | 118,258 = 13.60 % |
| W + Call | both, ceiling | 174,928 = 25.19 % | 67,365 = 25.20 % | 217,350 = 25.00 % |

C36 is the realistic colour lever for the id Tech 3 titles [I]:
- Quake III draws its two-unit lightmapped world with a constant colour (§6).
- Call is a ceiling, not a plan: models, vertex-lit surfaces and 2D carry per-vertex colour
  (`code/renderer/tr_shader.c:2502-2515`) [V].

## 3. Speed under the stall model

The inputs are measured [V `levermodel.txt`]:

| | RtCW x16 | Quake III x16 | TSE x32 |
|---|---|---|---|
| traced frame, measured stall, model stall | 9.740, 1.576, 1.403 ms (PASS) | 6.395, 0.302, 0.342 ms (PASS) | 25.540, 0.999, 1.180 ms (PASS) |
| fps without the trace | 102.0 (`glide094m_shadow/speed.txt` m0: the median of 5 runs; the mean is 101.9) | 154.4 (same, mean of 3) | 52.4 (`fused-vertex-path.md`: 19.1 ms) |

Time saved a frame (CPU + stall) and the resulting speed [I: model output]:

| lever | RtCW x16 | Quake III x16 | TSE x32 |
|---|---|---|---|
| W | 0.041 + 0.281 = 0.322 ms → 105.5 fps, **+3.40 %** | 0.017 + 0.092 = 0.109 ms → 157.0, **+1.71 %** | 0.057 + 0.306 = 0.363 ms → 53.2, **+1.44 %** |
| C36 | 0.120 ms → 103.3, **+1.24 %** | 0.028 ms → 155.1, **+0.43 %** | 0.034 ms → 52.5, **+0.13 %** |
| W + C36 | 0.440 ms → 106.8, +4.70 % | 0.135 ms → 157.7, +2.13 % | 0.396 ms → 53.2, +1.57 % |
| W + Call | 0.633 ms → 109.0, +6.90 % | 0.211 ms → 159.6, +3.37 % | 0.684 ms → 53.8, +2.75 % |

- Arithmetic for RtCW W: 1000 / 102.0 = 9.804 ms; 9.804 − 0.322 = 9.482 ms; 1000 / 9.482 = 105.5 fps.
- TSE's 100 traced frames are a heavy stretch: 25.5 ms against 19.1 ms on average. So its gain is the share of
  the traced frame: 1.42 %, applied as 52.4 / (1 − 0.0142) [V script].
- Only part of the bus time comes back. Removing 87,464 B frees 0.380 ms of bus in RtCW. The stall falls by
  0.281 ms of that (0.74), and the CPU saves 0.041 ms of stores [V].
- In Quake III and TSE the stall falls by 0.60-0.68 of the freed bus time [V].
- A removed byte is worth 3.23-3.68 ns of frame time [V `bounds.txt` §2].

**Sensitivity** [V `sensitivity.txt`, `sensgrid.txt`; rewritten after the review].
- The bus constants were measured on the card: 230.2-230.8 MB/s and a lead of 937-938 B
  (`perf_1221/overlap2/README.md:10`, `:20`) [V]. So this asks how far the answer moves if they were a little off.
- The first check tried only nine coarse pairs (200/230/260 MB/s × 640/940/1240 B). Only 230/940 passed on all
  three titles [V `sensitivity.txt`]. That grid was too coarse to say more.
- `sensgrid.py` steps R from 215 to 250 MB/s by 2.5 and L from 700 to 1200 B by 50, plus 940: 180 pairs a title.
  - 32 pairs pass for RtCW, 37 for Quake III and 25 for TSE. 8 pass on all three, along a line from 222.5/1150
    to 235/850 [V].
  - Without the 940 column (the review's grid) the counts are 30, 34, 23 and 7 [V].
- W's saving over the 8 common pairs, against 230/940 [V]:
  - RtCW 0.314-0.322 ms (−2.6 to +0.1 %);
  - Quake III 0.099-0.109 ms (−9.4 to 0.0 %);
  - TSE 0.284-0.369 ms (−21.7 to +1.6 %).
- Over every pair that passes for one title, it is wider and still mostly downward: RtCW −16.5 to +2.8 %,
  Quake III −19.3 to +0.8 %, TSE −33.4 to +1.6 % [V].
- So a different bus setting could raise these numbers by 3 % at most, and could lower them by a sixth to a
  third [V]. The byte slope itself is the bigger doubt (§8, §10) [I].

## 4. Cells with no usable trace [I bounds from V inputs, `bounds.txt`]

| cell | what bounds it | W lever |
|---|---|---|
| Quake III 1024x768x32 | Same geometry as x16 [I]. The shadow FIFO's mode 2 added 0.903 ms at x16 and only 0.489 ms at x32. So 0.54 of a CPU change shows at x32 [V `speed.txt`]. Glide stats: 0.455 ms room waits and 0.985 ms swap waits a frame [V `gstats_q3_1024x32.jsonl`]. | ≤ 0.109 × 0.54 = 0.059 ms → ≤ 122.3 → 123.2 fps (**≤ +0.7 %**). W + C36 ≤ 123.4 |
| RtCW 1024x768x32 | The same bytes as x16, but the card is the limit: 2.706 ms of FIFO room waits a frame, against 0.114 at x16. 74.3 fps against 102.1 [V `gs_rtcw32q`, `gs_rtcw16q`]. | **≈ 0** [I]: fewer bytes do not make the card fill faster |
| Counter-Strike 1.6 1024x768x32 | ≤ 129,216 B a demo frame: the whole process's bytes over 1,045 frames, 6 runs [V `sflogs/sf_cs_*`]. | ≤ 16.1-16.3 KB → ≤ 0.052-0.060 ms → 130.1 → ≤ 131.1 fps (**≤ +0.8 %**) |
| Quake II 1024x768x32 | ≤ 263,004 B a demo frame (688 frames, 6 runs) [V `sflogs/sf_q2_*`]. | ≤ 32.9-33.1 KB → ≤ 0.106-0.122 ms → 173.0 → ≤ 176.7 fps (**≤ +2.1 %**) |
| DOOM 3 640x480x32 | 65,408 interaction triangles a frame (GL triangles), the only textured pass of size (`fused-vertex-path.md`, from `doom3-v5/r14`) [V]. 82.0 ms frames at 12.2 fps (`perf_1221/d3stk/README.md`) [V]. | 383-766 KiB (half to all sent: Glide's list path drops back faces on the CPU, `gxdraw.c:375`, with the cull mode the ICD passes at fork `fxsetup.c:3282` [V]) → 1.27-2.89 ms → **1.5-3.5 %**, and only once the shadow volumes' w = 0 vertices are fixed (§5.3). The untextured shadow vertices swap Z for 1/w, so they save nothing (`gglide.c:4530-4541`) [V rule, I effect]. |

- The whole-process counts include loading.
  - For Quake III they come to 0.99 of the traced frame's bytes. For RtCW they come to 1.19 [V `bounds.txt` §5].
  - So the Counter-Strike and Quake II bounds are 0-20 % high [I].
- Their W share (12.5-12.6 %) and their time per byte (3.23-3.68 ns) are borrowed from the traced titles [I].
- Counter-Strike, Quake II, Quake III x32, TSE and DOOM 3 all run at 32 bpp. There W uses the 24-bit layout,
  which is open (§5.2).
- **The colour levers in these cells.** Quake III x32 takes its x16 replay scaled by 0.54: C36 ≤ 0.015 ms
  (≤ 122.5 fps), W + C36 ≤ 123.4, W + Call ≤ 124.0 [I, `bounds.txt` §4]. Counter-Strike and Quake II have no
  decode: "Call" removes 4 B a vertex like W, so it has W's bound. C36 needs their two-unit share, which is
  unknown [I]. RtCW x32: ≈ 0 for every lever [I]. DOOM 3: see §7.

## 5. Lever (i): W-buffer depth. A PICTURE decision for the user

### 5.1 What it takes

- **The ICD sets the depth mode in one place:** `grDepthBufferMode(GR_DEPTHBUFFER_ZBUFFER)` (fork `fxdd.c:1821`)
  [V].
- **Glide drops Z by itself.** Once the depth buffer is in W mode, `_grUpdateParamIndex` asks for 1/w and stops
  asking for Z (`gglide.c:4530-4541`) [V].
  - The one exception is fog that uses the fog-coordinate parameter. That case keeps Z, and Glide then sets a
    floating-point Z buffer instead of W (`gglide.c:3758-3767`) [V].
  - The ICD enables the fog coordinate only for `GL_FOG_COORDINATE_EXT` sources (fork `fxsetup.c:3084-3141`)
    [V]. Fog otherwise runs on 1/w (`GR_FOG_WITH_TABLE_ON_Q`, `fxsetup.c:3138`) [V].
  - None of the cells is known to use the fog coordinate [I].
- No `grVertexLayout` call is needed. The layout only records where each word sits in the ICD's vertex
  (`distrip.c:216`) [V].
- A depth-mode change invalidates `fbzMode`. That costs one state validation at the mode change, not per draw
  (`distate.c:741-747`) [V].

### 5.2 Precision [V `precision.txt`; n = 4, Quake III's `r_znear`, `tr_init.c:921`]

The chip turns the iterated 1/w, a 16.32 fixed-point value, into a float: a 4-bit exponent and a 12-bit
mantissa [V: Napalm spec, `avenger_spec.doc`, fbzMode bits 3 and 21, paraphrased]. The stored value grows with
distance, as the ICD's Z does, so GL's compare functions map straight across [I].
- **The clear** in W mode at 32 bpp goes in shifted left by 8, with 0xff below (`gglide.c:1570-1571`) [V].
- **The depth bias does not.** This page first said it did; the review's finding 3 and a re-read corrected it
  [V `biascheck.txt`].
  - The exported `grDepthBiasLevel` stores the level as given. It multiplies by 256 only when Glide promoted a
    16-bit open to 32 bpp (`distate.c:1295-1306`).
  - Validation masks the stored level to 24 bits, with no W-mode shift (`distate.c:2208-2213`).
  - The shift and a 16-bit cast sit in `_grDepthBiasLevel` (`gglide.c:3600-3615`). That function is not
    exported (`fxglide.h:2209-2211`). Its one caller is inside `#if GLIDE_DEBUG` (`distate.c:2216`), and the next
    line overwrites the shadow it wrote (`distate.c:2220`).
  - Our build defines `GLIDE_DEBUG` only in a debug build: `glide3/src/Makefile.mingw:125-126`, with `DEBUG`
    set only by `--debug` (`voodoo-cleanroom/build-stack.sh:47-48`) [V].
  - So at a native 32-bpp open, a bias of N 16-bit W steps needs the ICD to pass 256 N [I: if W24 is W16
    shifted by 8, as the clear assumes]. 256 N fits in the 24-bit field down to N = −32768 [V `biascheck.txt`].
    At a promoted open, Glide does the ×256 itself.
- The farthest W value is 0xFFFF at 16 bpp and 0xFFFFFF at 32 bpp (`fxglide.h:569-572`) [V].

One depth step, in world units, at eye distance w:

| w | Z16 (today, far 4096) | W16, full mantissa | W16, literal pseudo-code | Z24 (today at 32 bpp) | W24 with no extra bits | W24 with 8 more mantissa bits |
|---|---|---|---|---|---|---|
| 16 | 0.00098 | 0.0039 | 0.0039 | 0.000004 | 0.0039 | 0.00002 |
| 64 | 0.0156 | 0.0156 | 0.0625 | 0.00006 | 0.0156 | 0.00006 |
| 256 | 0.250 | 0.0625 | 1.00 | 0.00098 | 0.0625 | 0.00024 |
| 1000 | **3.81** | **0.238** | 15.3 | 0.0149 | 0.238 | 0.00093 |
| 4000 | 61.0 | 0.954 | 244 | 0.238 | 0.954 | 0.0037 |

Where one step first exceeds a 0.5-unit gap between two surfaces, which is where z-fighting can start:

| Z16 | W16 full | W16 literal | Z24 |
|---|---|---|---|
| 362 units | 2,896 | 181 | 5,795 |

- **Two readings of W16.**
  - The spec's text says a 12-bit mantissa. 86Box's Voodoo emulation takes the 12 bits after the leading one
    wherever it sits (`/home/voidsstr/retro-vm/86box/voodoo_render.c:991-1001`) [V]. That is the "full" reading.
  - The spec's pseudo-code line takes the mantissa from fraction bits 30-16 only [V, paraphrased]. Read
    literally, it runs out of bits beyond 8 units. That makes W16 4x coarser than Z16 everywhere past 8 units.
  - Only a readback on the card settles which reading is right.
- **At 16 bpp under the full reading:**
  - W is coarser than Z inside 32-64 units, but both steps are under 0.016 units there.
  - It is much finer beyond: 0.24 against 3.8 units at 1,000.
  - Distant z-fighting at 16 bpp would drop [I].
- **At 32 bpp the 24-bit W layout is not in the spec text found.** Glide's clear shifts by 8
  (`gglide.c:1570-1571`), which suggests the 16-bit form sits on top [I].
  - If the low 8 bits add nothing, W at 32 bpp is 16x coarser than today's Z24 at 1,000 units.
  - If they are 8 more mantissa bits, W is finer beyond about 64 units.
  - Either way it is open [I].

### 5.2b Near the eye, and TSE's scale (added after the review) [V `precision_tse.txt`]

- **Every pixel nearer than one world unit gets depth 0.** When 1/w ≥ 1, an integer bit of the 16.32 value is
  set, and the spec's pseudo-code and 86Box both give depth 0 (`voodoo_render.c:991-992`) [V; spec paraphrased].
  - Quake III's near plane is 4 units (`tr_init.c:921`) [V], so Quake III never meets this. RtCW, Quake II,
    Counter-Strike and DOOM 3 use near planes of a few units too [I].
  - TSE's front clip is 0.25 (`perf_1223/glide094m_shadow/tse_persist_before.ini:352`) [V], and its unit is the
    metre [I]. Everything from 0.25 m to 1 m in front of the camera would share depth 0 [V script]. That
    covers the weapon and any wall the player stands against [I].
- **The fix is a scaled 1/w.** If the ICD sends k/w, the chip sees w' = w / k [I]:
  - Texture perspective is kept, because S and T are scaled by the same 1/w the ICD sends (fork
    `fxvbtmp.h:232-245`) [V]. Fog on 1/w needs its table rebuilt for the new scale [I].
  - The dead zone becomes w ≤ k, and the far limit becomes 65,536 k [V script]. Past the far limit 86Box gives
    0xF001, which is nearer than the farthest value (`voodoo_render.c:993-994`) [V].
  - k = 1/8 (half TSE's near plane): no dead zone, far limit 8,192 m. k = 0.249: far limit 16,318 m [V].
- **Steps against today's Z** (near 0.25 m, far plane at infinity) [V `precision_tse.txt`]:
  - W16 full reading: finer than Z16 beyond 2-4 m, for any k.
  - W16 literal reading: it is a Z16 buffer with its near plane at k [I: the arithmetic]. Past w' = 8 its step is
    0.25x Z16's at k = 1, 2.0x at k = 1/8 and 1.0x at k = 0.249 [V]. So under that reading the k that removes
    the dead zone also removes the gain.
  - W24 with no extra bits (the full reading): coarser than Z24 out to 512-1024 m. At k = 1/8 its step is 64x
    Z24's at 10 m and 8x at 100 m [V].
  - W24 with 8 more mantissa bits: finer than Z24 beyond 2-4 m [V].

Where a 1 cm gap between two surfaces first fights (one step > 1 cm) [V `precision_tse.txt`]:

| Z16 | Z24 (TSE today) | W16 full, any k | W16 literal, k = 1 / 1/8 / 0.249 | W24, no extra bits | W24, 8 more bits |
|---|---|---|---|---|---|
| 12.8 m | 204.8 m | 51.2 m | 25.6 / 9.1 / 12.8 m | 51.2 m | not within 9 km |

- **So W helps TSE only if the 24-bit layout carries 8 more mantissa bits.** If it is W16 shifted by 8, 1 cm gaps
  start fighting at 51 m instead of 205 m, a visible regression [I].
- **The TSE cell waits for a W-mode depth ramp read back on the card**, and it needs k ≈ 1/8 either way [I].

### 5.3 GL semantics at risk, and which titles use them

| GL semantic | how the ICD does it today | under W | titles | possible fix [I] |
|---|---|---|---|---|
| glDepthRange (weapon, sky) | Folded into Z through the viewport map (fork `fxvbtmp.h:52,166`) [V] | **Lost.** 1/w knows nothing of the depth range. | Quake III: the weapon at (0, 0.3), `tr_backend.c:630-634`; the sky at (1, 1) and (0, 0), `tr_sky.c:725,812,814` [V]. RtCW (same renderer) [I]. Quake II's weapon depth hack, Counter-Strike's view model, DOOM 3's weapon and TSE's weapon [I]. | (c, c) ranges: a constant source depth (fbzMode bit 20 with `zaColor`, spec [V]). (0, x) ranges: a large negative chip bias, approximate. Otherwise the gun pokes through walls. |
| glPolygonOffset | A constant offset with factor 0 becomes the chip's bias (`RETROGL_ZBIAS`, `fxdoom3.h:638-652`). Otherwise Mesa offsets Z per triangle (`fxtris.c:1375-1410`) [V]. | **The per-triangle offset is lost** (Z is not sent). The chip bias still works but adds to the W float (spec, fbzMode bit 16) [V]. | Quake III decals use (−1, −2) (`tr_shade.c:1038`, `tr_init.c:986-987`) [V]; RtCW [I]. DOOM 3 had 339,221 hardware-offset states in one run (`perf_1221/icd0104/icdlog_main.log:134`) [V]. | A constant chip bias of a few W steps for every offset draw, retuned on the card. The slope part is dropped. Glide does not shift a bias (§5.2) [V]. So at a native 32-bpp open the ICD passes 256 times the step count [I: if W24 is W16 shifted by 8]. |
| GL_EQUAL multipass | Exact | Exact: the same vertices give the same 1/w [I] | Quake III stages (`GLS_DEPTHFUNC_EQUAL`, `tr_shader.c:744`) [V]; RtCW [I]; DOOM 3 interactions over its depth fill [I] | none |
| Depth reads and writes (glReadPixels, depth spans) | Raw Z16/Z24 through the LFB (fork `fxddspan.c:448-617`) [V] | Raw W floats | **TSE reads depth back for its lens flares several times a frame** (`perf_1221/tsestk/README.md:53-55`) [V]. Quake III flares read depth (`tr_flares.c:256`), but `r_flares` defaults to 0 (`tr_init.c:920`) [V]. RtCW coronas: unknown [I]. | Convert W to window z in the span functions, or TSE's flares break [I] |
| glClear(DEPTH) | `DepthMaxF × clear` (fork `fxdd.c:166`) [V] | Must be W's farthest value | all | map 1.0 to 0xFFFF / 0xFFFFFF |
| 16 vs 24-bit depth | Z16 / Z24 | W16 / unknown W24 (§5.2) | 16 bpp: RtCW and Quake III x16. 32 bpp: the rest. | a readback first |
| Stencil storage | 8 bits beside Z24; hardware stencil needs depth 24 (fork `fxapi.c:793-795`) [V] | Separate from the depth format [I] | DOOM 3 | none [I] |
| **Homogeneous vertices (w ≠ 1): DOOM 3's shadow volumes** (added after the review) | Z is clip z over clip w. A w = 0 vertex lands at a finite vanishing point at NDC z 0.999 with DOOM 3's projection (`docs/research/doom3-v5/r01-doom3-renderer.md:233`) [V] | **Broken.** The ICD's 1/w is 1 / clip w. For a w = 0 vertex, clip w is the extrusion vector's component along the view direction, so the far end of a shadow volume gets a finite depth that depends on how long that vector is. It can sit nearer than the scene, and the stencil counts then go wrong [I]. | DOOM 3: every shadow volume extrudes with w = 0 vertices, `(v − light, 0)` (`r01-doom3-renderer.md:203,230`), and draws with glPolygonOffset(0, +1) (`:36,199`) [V]. No other title is known to send w ≠ 1 [I]. | Send the depth word as w_obj / clip w (one over the true eye distance), clamped at 2^-16 or above so a w = 0 vertex lands at the far end [I]. Mesa's clipper must carry w_obj through clipping. Untextured shadow vertices need nothing else. A textured vertex with w ≠ 1 would need its own per-unit q for the texture divide, which costs bytes [I]. The (0, +1) offset becomes a chip bias (row above). |
| Near pixels and ortho draws (w ≤ 1) | Z from the projection | Any pixel with 1/w ≥ 1 gets depth 0 (`voodoo_render.c:991-992`; spec pseudo-code, paraphrased) [V]. Ortho draws (w = 1) all collapse to that one depth. | TSE: everything 0.25-1 m from the eye (§5.2b) [V]. HUDs drawn with the depth test off are unaffected (fork `fxsetup.c:2748-2762`) [V]. A title that draws 2D with the test on would collapse to one depth [I]. | Send k/w with k under the near plane: k ≈ 1/8 for TSE (§5.2b) [I]. |

**What the user would see.**
- At 16 bpp under the full reading, distant surfaces stop z-fighting [I]. Today's Z16 steps are 3.8 units at
  1,000 units [V].
- Unless depth range and polygon offset are emulated, things get visibly worse [I]:
  - the weapon pokes through walls;
  - the sky can sort wrongly;
  - decals flicker.
- DOOM 3's shadows break unless its w = 0 shadow vertices get a far depth (§5.3) [I].
- In TSE, everything within 1 m of the eye shares one depth unless 1/w is scaled (§5.2b) [V script, I effect].
- At 32 bpp, W may be coarser than today's 24-bit Z. In TSE it is, unless the 24-bit layout has 8 more mantissa
  bits (§5.2b) [I].
- None of this is a speed question. **The user decides whether the picture is acceptable**, and only after
  seeing it.

## 6. Lever (ii): constant colour

**What it takes.**
- When no colour or alpha combine reads iterated colour, `_grUpdateParamIndex` stops sending PARGB
  (`gglide.c:4510-4521`) [V]. No layout call is needed.
- The ICD's combine setup can already take a constant local colour. The code exists (`fxsetup.c:1611-1619`,
  `1989-1997`), but the `|| 1` at `fxsetup.c:1238-1248` forces iterated colour and alpha every time [V].
- The lever would choose constant per draw when every vertex has the same RGBA, then set
  `grConstantColorValue` [I].
- The constant register is shared:
  - GL_BLEND's env colour uses it (`fxsetup.c:1702-1706`) [V];
  - the combine extension sets per-unit constants (`fxsetup.c:403-407`) [V].
  - So the lever must skip draws that already use either [I].

**Which draws are constant.**
- Quake III ignores its fast paths by default (`r_ignoreFastPath` "1", `tr_init.c:903`) [V].
- Its generic path fills the colour array with 0xff for `rgbGen identity` and with `identityLightByte` for
  `identityLighting` (`tr_shade.c:662-667`) [V].
- The implicit lightmapped shader has identity on both stages (`tr_shader.c:2532-2542`) [V].
- The fast path uses a constant 255 array (`tr_shade.c:1233-1234`, filled at `tr_init.c:1030`) [V].
- So Quake III's lightmapped world is constant-colour [V source]. That it is most of the 36 B vertices is [I].
  RtCW's should be the same [I]. TSE's are unknown [I].
- Detecting the constant can ride on the colour pack the ICD already does for each vertex. So it costs about
  nothing extra [I].

**What a switch costs** [`bounds.txt` §7].
- A colour-mode change re-runs the ICD's texture combine setup, then one Glide state validation and one
  texture-unit validation (`distate.c:499-507`, `559-568`, `2583-2585`) [V].
- From the RtCW stack profile (2,080 samples over 421 frames), per frame [V samples, I attribution]:
  - `__grValidateTMUState` 46.8 µs;
  - the ICD's setup functions 84 µs;
  - `__grValidateState` at most 18.7 µs.
- Glide validates 54 times a frame (`gs_rtcw16q`) [V]. That is about **2.8 µs per full switch** [I].
- A vertex without PARGB saves 15.9 ns (RtCW), 12.4 (Quake III) or 13.9 (TSE) [I, from the C36 replays].

| switch cost | RtCW break-even | Quake III | TSE |
|---|---|---|---|
| 1.0 µs | 63 vertices | 81 | 72 |
| 2.8 µs | 175 | 224 | 199 |
| 4.0 µs | 252 | 322 | 287 |

**How many vertices a draw carries.**
- A list draw ends in a packet of fewer than 15 vertices, so those packets count draws from below [V `vsizes.txt`]:
  - RtCW: ≥ 82 two-unit list draws a frame of ≤ 90 vertices each, and ≥ 131 one-unit draws of ≤ 102;
  - Quake III: ≥ 44 of ≤ 38, and ≥ 68 of ≤ 74;
  - TSE: ≥ 73 of ≤ 30, and ≥ 327 of ≤ 54.
- **Switching for each draw therefore loses.** C36 pays only if the colour mode changes in a validation that
  already happens, such as the two-unit ↔ one-unit combine change. RtCW validates state only 54 times a frame
  [V `gs_rtcw16q.jsonl`; the fit is I].
- **Exactness.** A constant register and an iterated colour with zero gradients feed the same 8-bit value into
  the combine. So the pixels should not change [I]. Prove it with a 0-pixel frame comparison.

## 7. Lever (iii): other per-vertex words

Glide already drops what it can [V `gglide.c`]:
- s/t for the second unit when the hint is off (4596-4599);
- each unit's own 1/w when the hints say it matches (4561-4593 for unit 0, the same from 4602 for unit 1);
- 1/w on untextured, unfogged vertices (4465, 4544-4548).

Fog has no word of its own: it runs on 1/w [V `fxsetup.c:3138`]. What is left [I]:
- **PARGB on colour-masked draws.** With colour writes off the colour carries nothing, so this is exact and
  needs no scan. DOOM 3's stencil shadow pass is 40,026 triangles a frame. That bounds this at 235-469 KiB and
  0.9-2.2 % [`bounds.txt` §6], but only if those vertices carry PARGB today. An in-game trace would show 16 B
  against 12 B vertices. Quake III and RtCW have no colour-masked pass in a normal frame [I].
- **Z on depth-off draws (2D, HUD).** Turning the depth buffer off for those draws, rather than comparing
  ALWAYS (fork `fxsetup.c:2748-2762`), drops Z [V rule, I effect]. It is a few hundred vertices a frame, well
  under 0.5 % [I].
- **PARGB on GL_REPLACE draws that never read alpha.** Quake III uses GL_REPLACE only with `r_lightmap 1`
  (`tr_shade.c:373`, `1252`) [V]. So there is nothing to gain.

## 8. Lever (iv): strips, and what they say about the byte slope

- The exact strip rule (0.1.105-xstrips3) was 1.2-1.5 % slower in Quake III x16, RtCW 640 and TSE.
  Its fans average 2.06 triangles [V `perf_1221/icd0105_xstrips/README.md`].
- 0.1.102's inexact strips win RtCW by 3-5 %, but they change the picture [V same]. They remove vertices, which is
  outside this page.

**The strips as a test of the model's byte slope** (added after the review's finding 5) [`oncard.py`,
`oncard.txt`]. The strip runs are the only on-card byte cuts measured. But a strip changes more than bytes:
- **Culling moves.** Glide's list path drops back faces and zero-area triangles on the CPU (`gxdraw.c:210`,
  `_grTriCull`, and its TRILIST twin at `:278`) [V]. The strip path (`gstrip.c`, `_grDrawVertexList`) has no such
  test; the cull mode rides in the packet header (`cullStripHdr`, `gglide.c:4794`) [V]. The ICD's strip builder
  leaves culling where it was (fork `fxstrip.h:22`) [V]. So back faces inside strips now cross the FIFO [I].
- **The chip's setup caps strips of 4 and up.** Lists and strips of 2 are bus-bound. From strips of 4 up the
  chip sets up at most one triangle every 0.2645 µs with RtCW's 36-B vertex, or 0.198 µs with a 12-B one
  (`perf_1220/tris/README.md:6`, `:39-41`, `:50-52`) [V]. The stall model has the bus but no setup term.
- **Each strip is a Glide call.** RtCW's strips of 2 add 3,157-3,493 calls a frame [V log counts; the range
  is the unknown call count with strips off].
- The culled share inside the strips is not logged. It is bounded by the title's whole culled share (0.247
  RtCW, 0.353 Quake III, 0.418 TSE, from Glide's stats) and by the share that went as strips [V inputs, I bounds].
  The table uses the whole share.

| case | FIFO bytes cut (bounds) | model, bytes only | model with the setup ceiling | measured |
|---|---|---|---|---|
| RtCW strips of 2 | 16.9 % (15.1-22.4) | +4.8 % | +4.5 % | +2.3, +3.3, +4.6 % |
| RtCW strips of 4 | 11.3 % (−9.9 to +20.5) | +3.2 % | +1.6 % | −0.1 % |
| Quake III strips of 2 | 14.1 % (11.7-18.3) | +2.2 % | +0.6 % | +1.2, +0.9, +1.0 % |
| TSE strips of 2 | −0.8 % (it adds bytes) | −0.1 % | −0.7 % | −0.9 % |

Sources of the measured gains: `perf_1220/ubcolor/README.md:111,120`, `perf_1220/strips/README.md:60-61`,
`perf_1221/icd0105_xstrips/xssum.txt` [V]. The model columns are [I: model output].

- **The bytes-only slope over-predicts every case**: RtCW strips of 2 by 0.2-2.5 points, strips of 4 by 3.3,
  Quake III by 1.0-1.3 and TSE by 0.8 [V the table]. In RtCW, strips of 4 cut about 11 % of the bytes; the
  bytes-only slope says +3.2 %, and it measured −0.1 %.
- **With the setup ceiling, three of the four land within about a point** [I]. Added calls are costed at zero.
- **RtCW strips of 4 still misses by 1.7 points.** The model matches it only if 41 % of the strip triangles are
  culled (the whole-title share is 25 %), or if each added call costs 0.24-0.47 µs. Strips of 2 put a call at
  −0.003 to 0.064 µs, so the call cost does not explain it [I].
- Quake III strips of 4 measured −0.7 % (`perf_1220/strips/README.md:60`) [V], but no strip totals were logged
  for that run, so it is not modelled.
- **What it means for W.** W changes none of these: no calls or packets are added, the same triangles are culled,
  and every list triangle stays bus-bound. After W a list triangle still needs 0.33-0.35 µs of bus against at
  most 0.2645 µs of setup [V `oncard.txt`].
  - The case closest to W is RtCW strips of 2: bus-bound, and mostly a byte cut.
  - Its three rounds got 0.52, 0.74 and 1.02 of the setup-aware model.
  - Scaled the same way, W in RtCW saves 0.168-0.330 ms: **103.8-105.5 fps, +1.7 to +3.5 %**, not +3.4 % [I,
    `oncard.txt`]. If the added calls cost anything, the slope did better than this.

## 9. Wicked3D check [V `bounds.txt` §1, 094g stats, RtCW 1024x768x16]

| | fps | vertices/frame | B a vertex (no packet headers) | validations | state registers |
|---|---|---|---|---|---|
| ours | 102.1 | 21,809 | 30.77 | 54.0 | 80.0 |
| Wicked3D | 117.8 | 22,068 | 30.75 | 53.2 | 110.1 |

- The frame gap is 1.301 ms. Wicked3D sends the same bytes for each vertex, so its lead is not FIFO bytes [I].
- W + C36 would cover 0.440 ms of the gap, a third [I].

## 10. How far to trust these numbers

- The model's self-check passes on all three traces. Its total stall errors are −11 % (RtCW), +13 % (Quake III)
  and +18 % (TSE) [V `levermodel.txt`].
- **The bus constants are not the main doubt** (rewritten after the review). They were measured on the card, and
  32, 37 and 25 bus settings near them pass the self-check per title, 8 on all three. Across those 8, W moves
  by −2.6 to +0.1 % (RtCW), −9.4 to 0 % (Quake III) and −21.7 to +1.6 % (TSE) (§3) [V `sensgrid.txt`].
  The earlier "only one bus setting passes" and "±25 %" came from a grid too coarse to show this.
- **The shadow FIFO miss, corrected.** This page said that miss "was on the CPU-cost side". Most of it was not.
  - The early bound said mode 2 would cost 1.1 % (Quake III) and 1.9 % (RtCW). Silicon measured 12.2 % and
    13.9 % [V `perf_1223/glide094m_shadow/speed.txt`].
  - That bound was not a replay of the stall model. It counted only the copy's own issue time and warm-cache
    misses (`perf_1223/rtlevers/calib/README.md:31-33`) [V].
  - Replayed through a bus model with the same 230 MB/s and 940 B lead, with no mirror cost, mode 2 costs +1.15
    to +1.34 ms in RtCW and +0.74 to +0.75 ms in Quake III (`calib/README.md:36-37`, `:185-188`). Measured:
    +1.582 and +0.903 ms (`:100-106`) [V]. So the bus model alone gives 73-85 % (RtCW) and 82-83 % (Quake III)
    of the measured cost [V: 1.15 / 1.582 = 0.73, 1.34 / 1.582 = 0.85, 0.74 / 0.903 = 0.82, 0.75 / 0.903 = 0.83].
  - The rest is the mirror's in-game copy cost, 0.90-1.45 cycles a byte (`calib/README.md:40-41`) [V].
  - So the bus model held up there [I]. But that test changed how the bus overlaps the CPU. It did not cut
    bytes.
- **The byte slope on a cut is the main doubt.** The strips are the only measured cut, and they also move
  culling, hit the chip's setup ceiling and add calls (§8).
  - The bytes-only model over-predicts all four strip cases.
  - With the setup ceiling, three of the four land within about a point [I `oncard.txt`].
  - RtCW strips of 2 is the case most like W: mostly bus-bound, 2.54 triangles a strip. It measured 0.52-1.02
    of the setup-aware model [V `oncard.txt`].
  - Quake III's strips (3.72 triangles a strip) are partly setup-bound. There the measured gain sits between
    the setup-aware model and the bytes-only one, so it checks the setup guess more than the byte slope [I].
  - **So read RtCW's W gain as +1.7 to +3.5 %. Read the other model numbers as more likely high than low, by
    up to about half** [I]. The speed-only gate below would settle it.
- Not counted:
  - the ICD's own Z arithmetic, which W also saves (one multiply-add a vertex) [I];
  - any switch cost for (ii);
  - the emulation cost for (i)'s semantics.

## Next step (recommended)

Run a **speed-only gate** before any semantics work. A knob forces W depth with no emulation, and another
forces a constant white colour. The picture is deliberately wrong under both.
- Run RtCW x16 and Quake III x16 at four settings: off, W, colour, both. That is −12.6 % and −25 % of the FIFO
  bytes.
- It is the first clean byte cut on the card: no added calls, no change in culling, no setup ceiling (§8). So it
  measures the model's byte slope directly, which nothing has done yet [I].
- The model's expectation after the review: W in RtCW +1.7 to +3.5 % [I, §8].
- If W buys RtCW less than about 2 %, drop lever (i) without asking the user to judge a picture.

## Open items

- The 16-bit W mantissa: full or literal reading. The 24-bit W layout at 32 bpp. Both need a W-mode depth ramp
  read back on the card. The TSE cell depends on the second (§5.2b), and so does the ×256 bias rule (§5.2).
- The culled share inside strips, and the cost of a Glide call. A counter of back faces inside strips would
  settle §8's main unknown.
- The near planes of RtCW, Quake II, Counter-Strike and DOOM 3 are not read from source [I]. Any near plane under
  one unit needs the scaled 1/w (§5.2b).
- ICD counters: draws with constant RGBA, and colour-mode transitions a frame.
- In-game FIFOSTAT traces for Counter-Strike, Quake II and DOOM 3 (the DOOM 3 trace is most likely a loading
  screen). Also DOOM 3's shadow-pass vertex size.
- Whether RtCW's coronas read depth. TSE's use of glDepthRange (its lens flares do read depth, §5.3).

## Rules kept

- No box contact.
- Nothing written outside this folder, except scratch in the session scratchpad. Nothing staged or committed.
  - One slip: early in the session, with `$TMPDIR` empty, a command wrote a scratch file `spec_s16.txt` into the
    css-v5 worktree. It was deleted at once, and `git status` there is clean [V].
- GPL Glide code and 86Box are cited by file and line, not quoted.
- The 3dfx spec is paraphrased. No 3dfx or Wicked3D binary was disassembled.
