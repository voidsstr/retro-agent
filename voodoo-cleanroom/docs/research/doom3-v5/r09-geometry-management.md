# r09 - Geometry management that pays on a 2 GHz Athlon XP feeding a VSA-100

Key `r09-geometry-management` - 2026-12-15 - research only. Nothing was built, run or deployed, and no fleet
box was contacted. Lane: clean-room (our MesaFX 0.1.9x ICD, our h5 Glide, vcr-kmd).

**Tags.**
- **[F]** = a fact read in a cited source.
- **[D]** = arithmetic on cited measurements.
- **[I]** = my inference.
- Confidence: **h**igh, **m**edium, **l**ow.

**Path keys.**
- `HSR` = our Glide fork, branch `retro3dfx-hsr` @ `4429ef6`
  (<https://github.com/voidsstr/retro3dfx-glide/tree/retro3dfx-hsr>), `glide3x/h5/glide3/src/`. Read in a scratch
  clone.
- `ICD` = `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl` @ `a82c7e1` (0.1.92),
  `src/mesa/`.
- `D3` = the DOOM 3 GPL source @ `a9c49da` (<https://github.com/id-Software/DOOM-3>), `neo/`.
  - The GPL shadow path is not retail 1.3's: *"The Doom 3 GPL source code release does not include functionality
    enabling rendering of stencil shadows via the 'depth fail' method"* (`D3/../README.txt:57-59`).
- `EV` = `.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/`.
- `R04`, `R11`, `R13`, `R14` = sibling reports in this directory, cited where they overlap. Their claims are
  theirs.
  - R14 is a measured GL trace of one DOOM 3 frame on our stack.
  - R11 covers the ICD internals.

---

## 0. The answer in one screen

1. **A per-triangle, pixel-exact culler in Glide cannot pay on this CPU in a CPU-bound frame, and pays very
   little in a card-bound one [D/I-h].** Three measured facts compound (section 1):
   - only 1.4-4 % of the triangles are wholly hidden;
   - the occluder grid ends the frame with only **13 %** (Quake III 1024) to **73 %** (Serious Sam TFE) of its
     tiles bounded, because a tile is bounded only when ONE triangle covers all of it;
   - the culler costs **384-936 CPU cycles per triangle seen**. Glide's whole setup of a triangle is
     ~260-350.

   **Break-even in a CPU-bound frame needs `p_drop >= c_cull / s_glide`.** That is more than 100 % today, and
   still about 11-15 % with a 40-cycle path.
2. **Under AA the CPU has slack, but the fill the culler removes is about zero [D-m].**
   - Quake III at 4x AA (forced FXT1): 44.3 fps = 22.6 ms a frame, against ~7.4 ms of CPU work.
   - Quake III 1600x1200 is fill-bound. Dropping 2.5 % of the triangles there moved **+0.1 fps**: the dropped
     triangles carry almost no pixels.
   - Expect **0-3 % from an AA-gated culler in Quake III**. Serious Sam TFE is unknown, because the stats do not
     count dropped pixels yet.
3. **DOOM 3 is a different problem: it is CPU-bound in OUR ICD and Glide, and today's culler is OFF for all of
   it [F/I-h].**
   - The ICD takes 42.7 % of the CPU and Glide 15.7 %.
   - DOOM 3 enables the stencil test in every 3D pass. Each shadowed light's stencil clear empties the grid
     (section 4.2).
   - The geometry levers that pay there remove CPU work that is wasted today. All are exact, and they come
     before any occlusion culling.
   - **The levers, with estimated share of the 640x480 frame [I]:**

     | lever | what | est. share |
     |---|---|---|
     | **T1** | compacting `glDrawElements`, which kills the immediate-mode fallback | 4-7 % |
     | **T2** | constant polygon offset mapped to the chip's Z bias | 2-3 % |
     | **T3** | cull before clip | ~3 % |
     | **T4** | guard band plus a scissor reject | 1-3 %, and more if scissor rejects are common |
     | **T5** | replay the second, cull-flipped draw of every shadow volume | 3-7 % |
     | **T6** | strips | 0-4 %, measure |

   - **Overlaps with sibling reports.** R11 owns T1/T2 (§3.6, §3.7) and R04 the guard band. This report adds the
     cost models, the clip/cull and scissor items, and the replay-versus-two-sided-stencil point.
4. **Occlusion culling for DOOM 3 belongs at draw-call level, before transform [I-m].**
   - Build the grid once from DOOM 3's depth pre-pass. Apply stencil-aware drop rules.
   - A culled draw saves ~550-730 cycles per triangle of ICD + Glide work (amortized; section 1.2), plus the
     fill of every pass. A Glide-level drop saves only Glide's ~350 cycles.
   - Break-even ≈ 1.5-5 % of triangles culled.
   - The payoff is unknown, because DOOM 3 already culls by portals, light volumes and scissors. **Build it in
     an observe-only mode first.**
5. **Intel's Masked Software Occlusion Culling (MOC) is the right occluder representation for our grid's main
   weakness [F-h / I-m].**
   - **What it gives:** two depth layers plus a coverage mask per tile, so many small triangles can together
     bound a tile.
   - **What it needs here:**
     - a port: the library's lowest path is SSE2, which this CPU lacks;
     - a different kernel: the Athlon XP decodes every 128-bit SSE op as a 2-macro-op vector-path
       instruction, so scalar/MMX row masks are the right kernel;
     - a stricter coverage rule: MOC's default coverage "leaks" by design, and ours must stay
       inner-conservative.
6. **Atlasing and state sorting are not levers [F/I-h].**
   - An ICD may not reorder draws.
   - Atlasing breaks GL_REPEAT and mip filtering.
   - DOOM 3's state cost (~4 %) is no-op invalidation (R14), not missing sorting.
   - **The texture levers that pay:** forced FXT1 (measured +9-35 %) and pass merging (the DOOM 3 falloff pass;
     a cross-reference to the pass/combiner research).

---

## 1. What we measured, re-read for this question

### 1.1 The culler's own statistics, per frame (new breakdown) [D-h]

- **Sources:**
  - `EV/reinventfx/hsr_noaa_cfg5/stats/hsr_*.jsonl`, the `FX_GLIDE_HSR_STATS` lines of fork `be8c774`;
  - fps from `EV/reinventfx/README.md`.
- **Method:** I divided every counter by `frames`. The cycles are `cyc_tri / tri_seen` (rdtsc, which includes the
  instrumentation).
- **Setup:** 4 chips, no AA.

| cell | tri seen | back-face | state off | tested | **dropped** (of seen / of tested) | **tiles bounded at swap** | culler cycles / tri seen | culler ms | fps off → on |
|---|---|---|---|---|---|---|---|---|---|
| Q3 1024x768x32 L2 | 3,431 | 34.9 % | 2.4 % | 62.5 % | 47.5 (**1.4 %** / 2.2 %) | 101.6 / 768 (**13 %**) | 449 | 0.82 | 122.0 → 117.5 |
| Q3 1024 L3 (pairs) | 3,431 | 34.9 % | 2.4 % | 62.5 % | 82.5 (2.4 % / 3.8 %) | 157.3 / 768 (20 %) | 740 | 1.33 | 122.0 → 113.3 |
| Q3 1600x1200x32 L2 | 3,429 | 35.0 % | 2.4 % | 62.5 % | 84.3 (2.5 % / 3.9 %) | 393.8 / 1,900 (21 %) | 584 | 1.05 | 54.3 → 54.4 |
| TFE 1024x768x16 L2 | 12,835 | 40.5 % | 13.9 % | 44.8 % | 349 (2.7 % / 6.1 %) | 563.3 / 768 (**73 %**) | 384 | 2.66 | 75.0 → 64.1 |
| TFE L3 | 12,751 | 40.5 % | 14.0 % | 44.8 % | 390.5 (3.1 % / 6.8 %) | 668.6 / 768 (87 %) | 490 | 3.43 | 75.0 → 60.3 |
| Q2 1024x768x32 L2 | 1,102 + 678 fans | 11.2 % | 0.05 % | 88.6 % | 46.5 tris + 63.5 fans (177 tris) | 239.5 / 768 (31 %) | 936 | 0.69 | 174.0 → 166.1 |

What these numbers say:

- **Recording is the weakness, not testing.**
  - At L2 in Quake III only **21.4 triangles a frame** manage to bound any tile.
  - The frame ends with 87 % of the screen unbounded, so most hidden triangles cannot be proven hidden.
  - Pairs (L3) raise the coverage to 20 % and the drops to 2.4 %, but cost 65 % more CPU.
- **Serious Sam bounds most of its screen** (big architectural triangles) and still drops only 6 % of what it
  tests. Its hidden geometry is mostly *partly* hidden.
- **Where the time goes.**
  - L1 (test only large primitives) ran the same 117.5 fps as L2 in Quake III (`EV/reinventfx/README.md`, "Level 1
    does not rescue it"). So the per-triangle common path and the occluder recording are the cost, not the
    occludee test.
  - The pixel counters say ~20 % of pixels fail Z (`EV/reinventfx/README.md`, depth complexity 3.1-3.5). The
    culler reaches only the wholly-hidden part of that.

### 1.2 What a triangle costs Glide and the ICD [D-m]

- **Quake III 1024x768x32**, ICD profiler (`EV/prof/prof_q3_1024x768x32_cfg5.report.txt`):
  - `_internal_trisetup` is 7.0 % of 7,279 samples at ~97.5 fps. That is ≈ 0.72 ms a frame.
  - The ICD feeds ~5,515 triangles a frame (`EV/README.md`, Glide stats).
  - So setup is **≈ 130 ns ≈ 260 cycles a triangle**. With the `grDrawTriangle` and `grDrawVertexArray`
    wrappers (1.8 % and 1.4 %) it is **≈ 330-350 cycles**.
  - The C setup writes all three vertices into a packet-3 per triangle after a float area test
    (`HSR/gxdraw.c:210-262, 264-340`).
- **DOOM 3 640x480**:
  - The ICD takes 42.7 % and Glide 15.7 % of an ~80 ms frame (`EV/doom3/prof_doom3v5_640.report.txt`): ≈ 46.7 ms.
  - R14 measured **2,508 `glDrawElements` and 128,259 triangles in one frame**.
  - So the ICD plus Glide cost **~18.6 µs (~37k cycles) per draw**, or **~365 ns (~730 cycles) per triangle**,
    amortized over everything, per-draw state included.
  - Each ms of this budget is 2.0 M cycles at 2004 MHz.
- **Profiler caveat [F-h]:** `RETROGL_PROF` counts a sample only while a swap happened in the last 100 ms
  (`ICD/drivers/glide/fxprof.c:62`). DOOM 3's 22,472 "idle" samples are frames slower than 10 fps and
  loading, and they are outside the percentages.

### 1.3 Where AA moves the bottleneck [F-h, `EV/forcefxt1/README.md`]

| title, 1024x768, 4 chips, forced FXT1 | no AA | 2x | 4x |
|---|---|---|---|
| Quake III, the game asks for uncompressed textures (forced FXT1) | 134.8 | 81.3 | 44.3 |
| Quake II 32-bit | 190.6 | 107.1 | 63.9 |

- At 4x the frame is ~3x the CPU's time [D-m]. Any CPU-side cull up to ~10 ms is hidden there.
- Only the fill it removes counts. Quake III 1600x1200 L2 (card-bound, culler cost hidden) moved +0.1 fps, so
  the dropped triangles' fill share is ≈ 0-1 % in Quake III [D-m].

---

## 2. Why the pixel-exact culler loses (mechanism)

### 2.1 A low ceiling [F-h]

- The model drops a primitive only if **every** tile its samples can touch is bounded below its lowest possible
  fragment (`HSR/ghsr.h:13-21, 632-651`).
- Partly hidden triangles, which hold most of the ~20 % of failed pixels, must be drawn. No triangle-granular
  culler can touch them.

### 2.2 Weak occluders [F-h]

- **One whole tile per triangle.** A tile is bounded only when one triangle (L1/L2) or an edge-sharing pair (L3)
  provably contains the whole 32x32 sample rectangle. That rectangle includes a 1-pixel jitter tolerance and
  the 1/16-pixel snap margin (`HSR/ghsr.h:200-210, 666-757, 759-871`).
- **Size threshold.** Only triangles whose box is ≥ 31 px on both axes are even tried (`HSR/ghsr.h:873-891`).
- **Single upper bound.** A tile stores one upper bound and has no coverage memory. Ten small triangles that
  together cover a tile bound nothing.
  - This is exactly the gap MOC closes (section 3.3).
- **The quick test** probes only the primitive's first tile (`HSR/ghsr.h:591-601`). It is cheap, but a
  primitive over any unbounded tile is never dropped.

### 2.3 An expensive hot path [F-h, with D/I where noted]

1. **Per call, before any test** (`HSR/ghsr.c:601-642`):
   - `_grHsrDrawTri` runs `GR_FLUSH_STATE()`;
   - it runs `hsrRecordOk()`, a loop over the TMUs, for every triangle;
   - it calls `rdtsc` twice when stats are on. RDTSC is 5 macro-ops with a reciprocal throughput of 11 on K7
     (Agner Fog, AMD K7 table).
2. **Per triangle in `ghsr_tri`** (`HSR/ghsr.h:925-988`):
   - nine IEEE "finite" integer checks and six min/max compare-branches (`:540-568`). Their data-dependent
     branches cost ~12-13 cycles each when mispredicted on AMD's K8/K10, the nearest measured core (Agner,
     microarchitecture guide);
   - four float floors plus one in the quick test (`:574-601`).
3. **The float floor helper compiles to `cvttss2si` + `cvtsi2ss` + `comiss`** [F-h: gcc 13 with
   `-march=pentium3 -mfpmath=sse`, our Glide flags (`voodoo-cleanroom/build-stack.sh:106`), checked].
   - CVTSI2SS is 4 macro-ops with a reciprocal throughput of **10** on K7 (Agner). That is ~50-65 cycles of
     floors per triangle [D-m].
4. **Every `double` to `int` floor compiles to `fnstcw` + `fldcw` + `fistl` + `fldcw`** [F-h, same compiler
   check].
   - FLDCW is **14 macro-ops with a reciprocal throughput of 42 cycles** on K7 (Agner, AMD K7 table). One
     conversion therefore costs **≥ 84 cycles**.
   - `ghsr_record_tri` does at least four for the tile range, plus one per bounded tile (`:699-702, 744`).
   - `ghsr_plane` adds two FDIVs (11-25 cycles latency) (`:516-517`).
   - So every record candidate pays ~400-1,000 cycles [D-m].
5. The rdtsc totals in 1.1 (384-936 cycles per triangle seen) agree with this accounting [I-m].

### 2.4 The wrong layer [D-h]

- The culler runs after Mesa has transformed, clip-tested, clipped and emitted the triangle.
- A drop saves only Glide's setup (~350 cycles), the FIFO bytes and the fill.
- In DOOM 3 the ICD costs ~6x Glide's setup per triangle (42.7 % against `_internal_trisetup` 6.7 %).

### 2.5 Break-even [D-h]

Frame model: `T = max(T_cpu, T_card) + T_sync`. Here `T_sync` covers the serialising parts: LFB reads, idle waits.
A culler costs `C` of CPU, saves `S_cpu` of downstream CPU and `S_card` of fill.

- **CPU-bound (`T_cpu > T_card`):** `ΔT = C - S_cpu`. Fill is irrelevant.
  - At Glide level, `S_cpu = p_drop · N · s_glide`.
  - The break-even is `p* = c_cull / s_glide`.
  - With `s_glide ≈ 260-350` cycles, `p*` is above 100 % at today's 384-936 cycles.
  - It is **11-15 % at a 40-cycle path**, against the 1.4-4 % measured.
- **Card-bound with slack `Δ = T_card - T_cpu > C`:** `ΔT ≈ -S_card`.
  - Positive only if the culled fill is non-zero.
  - Quake III's culled fill is ≈ 0-1 %, so ≤ ~1 % fps.
- **Draw-level in the ICD (DOOM 3):** `p* = (C_grid + N_draws · c_test) / (N_tri · s_icd+glide)`.
  - `C_grid` ≈ 1-3 M cycles (section 5, T8).
  - `N_draws` ≈ 2,300 testable draws, at `c_test` ≈ 200 cycles each.
  - `N_tri` = 128k, at `s` ≈ 550-730 cycles each.
  - So `p*` ≈ **1.5-5 %**.

---

## 3. Prior art, and what transfers to an Athlon XP plus VSA-100

### 3.1 Hierarchical Z and a one-level HiZ [F-h]

- **Greene, Kass and Miller (SIGGRAPH 1993)** introduced the Z pyramid for rejecting hidden geometry quickly
  (<https://www.cs.princeton.edu/courses/archive/spring01/cs598b/papers/greene93.pdf>; DOI 10.1145/166117.166147).
- **Morein's one-level HiZ** (ATI, 2000) is described by Hasselgren et al. as the variant hardware adopted
  (*"Most graphics processors are likely to have some variant of HiZ"*, MOC paper §2).
- **The VSA-100 has neither HiZ nor early Z.** A hidden fragment still costs its texel fetch and Z read
  (`EV/reinventfx/README.md`: *"full-cost fill on a chip without early Z"*).
- So a CPU-side HiZ can only remove **whole primitives**. Per-pixel rejection, which DX8-class cards do in
  hardware, is out of reach [I-h].

### 3.2 Hierarchical occlusion maps (Zhang et al., SIGGRAPH 1997) [F-h]

Paper: <https://www.cs.princeton.edu/courses/archive/spr01/cs598b/papers/zhang97.pdf>.

- **Occluder selection.** A pre-built occluder database rejects objects by:
  - *size* ("Small objects will not serve as good occluders unless the viewer is very close to them");
  - *redundancy*;
  - *rendering complexity*.
- **Runtime picks.** Occluders are chosen by distance under a per-frame **polygon budget**, with temporal
  coherence.
- **A coarse depth estimation buffer**: "Normally the algorithm uses only a coarse resolution (e.g. 64x64)".
- **Approximate culling** through an opacity threshold, which ignores small holes.

**What transfers [I-h]:**
- record occluders by size, under a budget;
- keep a coarse depth.

**What must not transfer:** the opacity threshold. It drops visible pixels, and our rule is pixel-exact.

### 3.3 Masked Software Occlusion Culling (Intel, HPG 2016) [F-h]

Paper: <https://diglib.eg.org/bitstream/handle/10.2312/hpg20161189/023-031.pdf>. Library:
<https://github.com/GameTechDev/MaskedOcclusionCulling>.

**Representation:**
- **Coverage from shifts.** A tile's coverage is computed in a few SIMD shifts: each lane takes a scanline, and
  per-row left and right edge "events" shift a 32-bit mask (paper §3.1, Fig. 3).
- **Tile shape:** 32x8 tiles with AVX2; the SSE build uses 32x4 (`MaskedOcclusionCulling.cpp:133-134`).
- **Per-tile data:** two float depths, `Zmax0` (reference) and `Zmax1` (working), plus a mask that says which
  pixel belongs to which layer.
- **Update rule.** When the working layer's mask is full, it overwrites the reference layer. A heuristic
  discards the working layer when a far triangle arrives (paper §3.2, `updateHiZBuffer`).

**Results** (1920x1080, Core i7-4770, one thread):
- Table 1: HiZ **3,505 µs** against Mask **1,056 µs**; rasterisation 2,145 against 584 µs.
- That is for a 49k-triangle occluder mesh in a 2M-triangle scene.
- It *"cull[s] 98% of all triangles culled by a full resolution depth buffer approach"* and is *"3× faster
  than previous work"* (abstract).

**Usage rules (README):**
- Occludees are tested at **object level**: a bounding rectangle plus min depth, in an AABB tree.
- Render front to back: *"rendering in front-to-back order will not only improve quality, but also greatly
  improve performance of occluder rendering."*
- Time-budgeted occluder rendering is supported (paper §4.2).
- **Leakage:** *"Leakage is part of the algorithm (and one reason for the high performance)"*. `PRECISE_COVERAGE`
  is 5-15 % slower.
- **Instruction sets:** *"Added support for SSE4.1 and SSE2 capable CPUs … the SSE2 version having the lowest
  performance."* The SSE path uses SSE2 integer and conversion intrinsics (`_mm_srai_epi32`,
  `_mm_cvttps_epi32`; `MaskedOcclusionCulling.cpp:192-196`).

**What transfers [I-m]:**
- **The idea fits our gap exactly.** Merged partial coverage would raise Quake III's 13 % bounded tiles towards
  whatever the scene really occludes.
- **The code does not fit.**
  - There is no SSE2 here.
  - On K7, MULPS/ADDPS/MINPS are 2 macro-ops at reciprocal throughput 2, and MOVUPS from memory is 5 ops
    (Agner K7).
  - *"The K7 processor does not have double instructions. It uses the vector path process for all instructions
    that require more than one macro-operation"* (Agner, microarchitecture guide).
  - So 4-wide SSE runs at 2 floats a cycle and occupies the decoder. That is no better than 3DNow!, which is
    2-wide and 1 op.
  - **Coverage masks need per-lane variable shifts.** Neither SSE1 nor MMX has them. The K7's three integer
    ALUs doing `shr r32, cl` per row are the natural kernel: 8 rows × 2-3 edges ≈ 40-60 integer ops a tile
    [I-m].
- **The coverage rule must change.** It must be *inner-conservative*, with the edges pulled in by snap plus
  jitter, as `ghsr` already does with `GHSR_ETA`/`GHSR_JIT`. MOC's default lets background "leak" through and
  is accepted as approximate.

### 3.4 Frame-to-frame coherence [F-h / I-h]

- **Reprojection is not exact.** Reprojecting the previous frame's depth *"may erroneously cull visible objects,
  and rely on relatively small changes in frame-to-frame visibility"* (MOC paper §2). That is unusable under a
  pixel-exact rule.
- **Coherence is still useful for scheduling [I-h]:**
  - the on/off controller (section 5, T7);
  - occluder selection ("draws that bounded tiles last frame", HOM's temporal coherence);
  - skipping tests on draws that were big and visible for N frames.
  - None of these can make a frame wrong.

### 3.5 Object level beats triangle level here [D/I-h]

- In MOC, Frostbite and Umbra, occlusion queries test object bounds, not triangles (MOC paper §1-§3).
- On our stack the object is the **draw call**. DOOM 3 issues 2,508 a frame, mostly small (2,148 under 50
  triangles; R14).
- A draw culled before transform saves up to ~37k cycles on average (section 1.2). Part of that is per-draw
  state validation, which the next draw may still pay. A triangle dropped in Glide saves ~350.

### 3.6 3dfx's own "HSR" was lossy at its aggressive levels [F-m, via R13 §3]

- AmigaMerlin's tools expose `FX_GL_HSR` 0-4 ("Conservative ... Aggressive Tiling").
- Period reports say the high levels made parts of the scene go missing.
- The MesaFX author called it *"a hoax"*.
- R13 infers that ReinventFX's +27 % sits at the ceiling our pixel counters put on a perfect per-pixel culler,
  and is therefore likely a lossy cull. **That is consistent with the numbers in 1.1 [I-m].**

### 3.7 Vertex-cache ordering and stripification [F-h / I-h]

- **Forsyth** (<https://tomforsyth1000.github.io/papers/fast_vert_cache_opt.html>) optimises for a
  **post-transform vertex cache**. He reports *"I have never seen a speed improvement of strips with degenerates
  versus lists"* where such a cache exists.
- **NvTriStrip** targets the GeForce 1/2 and 3 caches (16 and 24 entries).
- **The VSA-100 has no T&L and no post-transform cache.** MesaFX transforms each referenced index range once
  per draw (`ICD/tnl/t_array_api.c:85-105`), so cache-friendly ORDER buys nothing [I-h].
- **On our stack only strip/fan RUN LENGTH matters:**
  - a strip triangle costs Glide one vertex write instead of three;
  - the chip culls strips itself, so the CPU area test disappears (T6).

### 3.8 K7 instruction economics for this work [F-h, Agner Fog AMD K7 tables]

| op | K7 macro-ops | latency | reciprocal throughput | design rule |
|---|---|---|---|---|
| FLDCW m16 | 14 | - | **42** | never convert `double` to `int` in a hot path |
| CVT(T)SS2SI r32,xmm | 2 | - | 3 | the only cheap float→int; bias coords positive so truncation = floor |
| CVTSI2SS xmm,r32 | 4 | - | **10** | avoid (today's floor helper uses it) |
| MINPS / MAXPS / CMPccPS | 2 | 2 | 2 | 3 vertices' box in 4 ops; then one MOVMSKPS (3 ops) |
| MULPS / ADDPS | 2 | 4 | 2 | 4-wide = 2 floats/cycle, like 3DNow! |
| MOVUPS r,m | 5 | - | 2 | use MOVLPS/MOVHPS or 3DNow! MOVQ for unaligned vertex loads |
| DIVSS | 1 | 11-16 | 8-13 | use RCPSS (3/1) where a bound allows |
| RDTSC | 5 | - | 11 | stats only |
| branch mispredict | - | ~10-13 cycles (K8/K10, the nearest measured core) | - | branch-free min/max |

Sources: <https://www.agner.org/optimize/instruction_tables.pdf> and
<https://www.agner.org/optimize/microarchitecture.pdf>.

---

## 4. DOOM 3 through our ICD: the geometry it sends, and the work we waste

### 4.1 The pass structure (what the ICD sees) [F-h]

| pass (per frame) | GL state signature | source | R14 counts |
|---|---|---|---|
| depth pre-fill | LESS, depth writes on, **stencil test on (ALWAYS, ref 1)** | `D3/renderer/draw_common.cpp:545-551` | 238 draws, 19,189 tris |
| per shadowed light: stencil clear | `glClear(GL_STENCIL_BUFFER_BIT)` under the light's scissor | `D3/renderer/draw_arb.cpp:480-489` | 28 lights |
| shadow volumes | colour/alpha/depth writes off, LESS, stencil ALWAYS; incr/decr on depth **pass** (external) or depth **fail** (internal, retail) | `draw_common.cpp:1053-1165, 1201-1206` | 526 draws, 40,026 tris; every volume twice, `glCullFace` flipped |
| interactions, 2 passes each | EQUAL (`draw_arb.cpp:497`), **stencil GEQUAL 128, ops KEEP/KEEP/KEEP** (`draw_common.cpp:1229-1230`) | 1: light falloff → dst alpha (`draw_arb.cpp:98-132`); bump pass skipped without DOT3 + cube maps (`:154`); 2: diffuse × projected light × dst alpha (`:203-250`) | 1,624 draws, 65,408 tris |
| translucent interactions (stencil ALWAYS, LESS); other material passes / GUI (`RB_STD_DrawShaderPasses`) | as named | `draw_arb.cpp:507-513` | other passes / GUI: 120 draws, 3,636 tris (R14) |

Further facts that shape the geometry path:

- **Draw order.** Draws are sorted by material sort, not by depth (`D3/renderer/tr_light.cpp:1195`,
  `tr_main.cpp:1055-1070`), so the depth pass is not front-to-back.
- **Engine-side culling.** DOOM 3 already culls hard:
  - by portals (`RenderWorld_portals.cpp`);
  - by light volume, `r_useLightCulling 3` (`RenderSystem_init.cpp:118-126`);
  - by per-light and per-interaction scissors, `r_useLightScissors 1`, `r_useInteractionScissors 2` (same lines);
  - by depth bounds, which we lack.
- **Buffers.** VBOs are on and index buffers are off, so indices are client memory (`RenderSystem_init.cpp:73-74`;
  `D3/renderer/tr_render.cpp:78-108`).

### 4.2 Today's Glide culler does nothing in DOOM 3 [I-h from F-h]

- **Stencil test on blocks culling.** The culler requires the stencil test and stencil writes fully off
  (`HSR/ghsr.h:456`). MesaFX turns the GL stencil test into Glide's stencil mode with the GL write mask
  (`ICD/drivers/glide/fxsetup.c:2321-2339`). DOOM 3 enables the stencil test in every pass above.
- **EQUAL is not cullable.** The interaction passes use EQUAL, which the culler does not cull (`ghsr.h:454`).
- **Stencil clears empty the grid.** A stencil-only `glClear` reaches Glide as `grRenderBuffer(BACK)` plus
  `grBufferClearExt` with the depth mask off (`ICD/drivers/glide/fxdd.c:362-372`). The fx clear ends with
  another `grRenderBuffer`. Each of these empties the grid unconditionally:
  - `HSR/distate.c:1104`;
  - `HSR/gglide.c:1531, 1965`;
  - `HSR/ghsr.c:541-548, 576-582`.

### 4.3 Wasted CPU work in our ICD, with the profile shares [F-h for mechanism; shares from `prof_doom3v5_640` re-symbolised]

The re-symbolisation used `scripts/benchmarks/icdprof.py` with `--top 140` against
`opengl32_retail_v0.1.91.dll` (md5 `ecfe084e`). Its top 40 matches `prof_doom3v5_640.report.txt` exactly.

| waste | mechanism | profile evidence (% of all samples) |
|---|---|---|
| **immediate-mode fallback for `glDrawElements`** | Mesa 6.2.2 takes the indexed path only if `max_elt < MaxArrayLockSize (3000) && max_elt < count`; otherwise `glBegin` + one `glArrayElement` per index + `glEnd` (`ICD/tnl/t_array_api.c:62-77, 399-403`; `ICD/main/config.h:142`). A vertex is then transformed per reference. An attribute that changes size mid-buffer (3-component surface positions, then 4-component shadow positions) forces a pipeline flush (`ICD/tnl/t_vtx_api.c:215-235`) | `_fallback_drawelements` 0.13, `_ae_loopback_array_elt` 0.72, `_attrib_0_3` 0.68, `_attrib_0_4` 0.51, `_tnl_wrap_upgrade_vertex` 1.00, `_tnl_copy_to_current` 0.40, `_reset_attrfv` 0.25, `_tnl_flush_vtx` 0.25, `_attrib_8_2` 0.12, `_tnl_fixup_vertex` 0.08: **≈ 4.1 % direct**, plus duplicated transforms |
| **why DOOM 3's shadows hit it** [I-m] | the turbo-shadow index count without caps is the silhouette quads only (`D3/renderer/tr_turboshadow.cpp:141-142`). External volumes draw exactly that (`draw_common.cpp:1078-1085`). The shadow cache holds two vertices per vertex of every shadowing face (`D3/idlib/math/Simd_Generic.cpp:2795-2819`). So for any mesh larger than its silhouette, `count <= max_elt` → fallback | `attrib_0_4` (4-component positions) is the shadow cache |
| **per-triangle polygon offset** | the offset template computes a slope (`1/cc`, two products) per triangle even when the factor is 0 (`ICD/tnl_dd/t_dd_tritmp.h:221-239`). It forces the non-batched raster path (`ICD/drivers/glide/fxtris.c:1306-1321`). Every DOOM 3 offset is constant: `r_offsetFactor 0`, `r_shadowPolygonFactor 0` (`D3/renderer/RenderSystem_init.cpp:130-133`; `draw_common.cpp:409-411, 1204-1206`). R11 counts 558 offset draws a frame | `_triangle_offset` 2.30 |
| **clipping before culling** | Mesa clips any triangle that crosses a plane (`ICD/tnl/t_vb_render.c:98-106, 152-180`). Glide only culls the pieces afterwards (`HSR/gxdraw.c:210-262`). Shadow passes cull half of every volume by construction | `clip_tri_4` 3.37, `interp_*` ≈ 2.5, `clip_elt_triangles` 0.67, `render_poly_elts` 0.30, `fxRenderClippedPoly` 0.20: **≈ 7 %** (cliptest 2.1 % on top) |
| **no guard band** | MesaFX clips x/y to the viewport. The chip could take [-4k, 4k] with `renderMode[21]`, which our Glide already arms (`HSR/gpci.c:1872`, `HSR/gsst.c:4181`; `vcr-kmd/evidence/d3dplan_1112/designs/G57.md` §2) | part of the 7 % |
| **second draw of every shadow volume** | same arrays, same indices, same matrices, back to back. Only `glCullFace`/`glStencilOp` change (`draw_common.cpp:1146-1164` in the GPL code; the retail z-fail branch is the same shape) | shadows are 40,026 of 128,259 triangles (R14) |

### 4.4 Correction: extruded shadow vertices are not at infinity on screen [I-m/h]

- **The vertex.** DOOM 3's extruded vertex is `(v - L, 0)`. That is object-space w = 0, a point at infinity
  (`Simd_Generic.cpp:2811-2814`).
- **The projection.** DOOM 3 uses an infinite far plane with `P[10] = -0.999` and `P[14] = -2·zNear`. Its own
  comment says this is so that *"w=0 vertexes do not rasterize right at the wraparound point"*
  (`D3/renderer/tr_main.cpp:947-952`; `Simd_Generic.cpp:2808-2810`).
- **What that implies:**
  - clip `w = -z_eye(d)` for the extrusion direction `d`;
  - `z_ndc = 0.999`;
  - x/y are finite whenever `d` points away from the eye.
- **What changes:**
  - Such vertices fall inside a guard band unless `d` is nearly parallel to the image plane. With a ±2048 px
    band at 640 wide and a 90° fov, that is within ~80° of the view axis [D-m].
  - Only directions toward or across the eye still need clipping.
- **This corrects `EV/doom3/README.md`**, which says the extruded vertices sit outside any finite guard band.
  Measure the clip planes hit before relying on either claim.

### 4.5 Two-sided stencil does not help stock DOOM 3 [F-h GPL / I-m retail; agrees with R11 §1 point 4]

- **The GPL source never calls a two-sided stencil function.** It reads `r_useTwoSidedStencil` only to print
  "Two sided stencil available but disabled"/"not available" (`RenderSystem_init.cpp:1853-1861`). `RB_T_Shadow`
  always issues two draws (four in the GPL workaround).
- **A grep of `neo/renderer` finds no call** to `ActiveStencilFace` or `StencilOpSeparate` outside the pointer
  loads.
- **The retail 1.3 exe** contains the extension strings, which proves only the probe.
- **Consequence:** exposing `GL_EXT_stencil_two_side` changes nothing for stock DOOM 3. The same CPU saving is
  reachable by **replaying** the first draw's transformed geometry for the second (T5).
  - This also corrects R13/R14's "two-sided stencil emulation would halve the volumes' T&L" for the stock exe.

---

## 5. Techniques

Each technique gives: how it works, CPU and GPU cost, quality against a DX8-class card, fit, and risk. **"Exact"
means the frame is bit-identical.**

### T1 - Compacting `glDrawElements` (no immediate-mode fallback) [cross-ref R11 §3.7]

- **How:** when `max_elt >= 3000` or `max_elt >= count`, build the referenced set instead of falling back:
  - mark each referenced index with a generation stamp (one `u32` per possible index);
  - give the first reference a compact slot;
  - copy the enabled attributes (position 3 or 4 floats, texcoords, colour) of the unique vertices into
    scratch arrays, and remap the indices;
  - run the normal indexed path in ≤ 3000-vertex chunks.
- **Precedent:** Mesa's later `tnl/t_split*.c` does this ("when the vertex range is too large, the code walks the
  indices and re-emits vertices", using a small vertex cache to keep sharing;
  <https://android.googlesource.com/platform/external/mesa3d/+/5d0ba8b1834/src/mesa/tnl/t_split.c>).
- **CPU:** +6-12 cycles an index (the max-index scan already exists) plus 10-25 cycles per unique vertex
  copied. Today's path costs a full immediate-mode attribute round plus a transform, cliptest and emit **per
  index**.
- **Expected saving:** 4-7 % of the DOOM 3 frame [I-m]. That is most of the 4.1 % loopback-family samples, plus
  about two thirds of the shadow positions' duplicated transform (`transform_points4` is 1.5 %).
- **GPU:** none; the triangles are identical.
- **Quality:** exact.
- **Fit:** a Mesa-core change in the ICD; host-testable.
- **Risk:** low.

### T2 - Constant polygon offset → the chip's Z bias [cross-ref R11 §3.6, R04 point 7]

- **How:** when `OffsetFactor == 0`:
  - stop routing through the offset template;
  - program `grDepthBiasLevel(round(units · MRD))` with `SST_ENZBIAS`.
- **Range:** the bias is a signed 16-bit value in `zaColor` (`HSR/distate.c:1295-1307`,
  `HSR/gglide.c:3603-3622`). DOOM 3's |units| ≤ 600 fits.
- **CPU:** removes `triangle_offset` (2.3 %), and the 558 offset draws go back to the batched path. The cost is
  one state write per offset change (39 `glPolygonOffset` a frame, R14). **Saves 2-3 % [I-m].**
- **GPU:** 0.
- **Quality:** identical up to the bias step for 24-bit Z. Check decals and shadow acne on silicon [I-m].
- **With culling:** today's culler treats a non-zero bias as uncullable (`ghsr.h:455`). T7/T8 must add the bias
  into `zmin`.

### T3 - Cull before clip (homogeneous facing test)

- **How:**
  - In `clip_elt_triangles`/`RENDER_TRI` (`ICD/tnl/t_vb_render.c:98-106, 152-180`), a triangle whose `ormask`
    is non-zero is about to be clipped.
  - First compute `det[x y w]` of its three clip-space vertices. *"The determinant is positive if the triangle
    is front-facing and negative if the triangle is back-facing"*, without division or clipping (Olano and
    Greer 1997, §5.2, <https://userpages.cs.umbc.edu/olano/papers/2dh-tri/2dh-tri.pdf>).
  - If culling is on and the sign is clearly the culled one (|det| above an epsilon), skip `clip_tri_4`.
- **CPU:** ~15-25 cycles per triangle that needs clipping (9 mul + 5 add). **Saves ~3 % [I-m]**, assuming
  ~40-50 % of clipped triangles are culled; shadow passes cull exactly half of each volume.
- **GPU:** none.
- **Quality:** exact. Glide would cull the clipped pieces by the same sign, and near-zero determinants keep
  today's path.
- **Interaction with T5:** a replayed shadow volume needs both facings clipped once. Each technique saves the
  same clipping for shadows (section 6).

### T4 - Guard band, plus a scissor trivial-reject in clip space [guard band: cross-ref R04, G57]

- **Guard band, how:** clip x/y against ±G·w, with G chosen so window coordinates stay within ±2048 px. That
  respects the 1/16-pixel snap (`ICD/drivers/glide/fxvbtmp.h:139-158`) and G57's ±2048 envelope.
  - Keep the near plane exact.
  - Triangles inside the band go to Glide unclipped. The chip discards off-screen pixels: *"The triangle
    iterators are optimized to quickly disgard pixels outside of the guardband clipping region"* (SPEC via G57
    §2).
- **Scissor reject, how:** DOOM 3 sets the scissor 136 times a frame, per light and interaction (R14).
  - Add scissor outcodes, `x < s_l·w` and so on, to the trivial-reject AND test.
  - A triangle or draw wholly outside the scissor is dropped before clip, emit and Glide. Today it is set up and
    rejected by the chip's clip window.
- **CPU:** the guard band costs about the same as today's cliptest and saves clipping for front-facing triangles
  that cross only the sides: **1-2 % [I-l]**. The scissor share is unknown; count it.
- **GPU:** the guard band adds a raster walk over off-screen spans (unknown; A/B it). The scissor reject saves
  the setup words of rejected triangles.
- **Quality:** exact if clip rect 0 stays exact and the coordinates stay inside the range (G57's conditions).
- **Shadows:** section 4.4 says shadow volumes benefit too.

### T5 - Replay of repeated draws (one T&L for a shadow volume's two draws) [extends R11/R14 cross-pass reuse]

- **How:** keep a 1-entry cache.
  - **Key:** array pointers, VBO name plus a write generation, stride, size; index pointer, count and a cheap
    hash of the indices (~1 cycle an index); modelview-projection; user clip planes; vertex-format flags.
  - **Value:** the emitted Glide vertices (DOOM 3's shadow layout is position-only, `emit_wg`) plus the list of
    primitives after clipping.
  - When the next draw matches and only cull mode, stencil ops or masks changed, skip Mesa's pipeline and
    resubmit the cached primitives. Glide's own cull picks the other half.
- **CPU:** ~50-100 cycles for the key compare plus the index hash. It saves the T&L, clip and emit of the second
  draw of every volume: ~20k triangles a frame, **≈ 3-7 % of the frame [I-l]**. Measure it.
- **GPU:** unchanged.
- **Quality:** exact.
- **Extension:** the depth/falloff/diffuse passes of a surface share positions and matrices, so clip
  coordinates, clip masks and NDC are reusable while the attributes are not. That is R11's cross-pass reuse,
  listed here because it is "send only what is necessary" in its CPU form.

### T6 - Order-preserving strips and fans (ICD 0.1.87 `RETROGL_STRIPS`, never tried on DOOM 3)

- **What exists:**
  - Branch `retro3dfx-strips` (`196aca3`, `7024674`): `fxs_build()` turns an index list into strip, fan and
    triangle runs. They draw the same triangles in the same order and winding, and culling stays exact by an
    area margin. Default OFF.
  - On Quake III (a card-bound cell) it gave no gain: 108.3 / 106.6 / 108.5 fps (`EV/README.md`, round 1).
- **Why DOOM 3 differs:**
  - It is CPU-bound, and Glide submission is ~8.9 % of its frame (trisetup 6.7, `grDrawTriangle` 1.2,
    `grDrawVertexArray` 0.6, `cull_valid` 0.4).
  - A strip triangle costs one vertex write and no CPU area test.
- **Against it:**
  - DOOM 3 does not reorder indices: its `R_OrderIndexes` call is commented out (`D3/renderer/tr_trisurf.cpp:2117`).
  - Its draws are small, so runs may be short.
- **CPU:** `fxs_build` costs ~20-40 cycles a triangle [I-l] and saves ~100-200 cycles per stripped triangle.
  **Net 0-4 % [I-l]**; measure with `RETROGL_STRIPS_LOG`.
- **GPU:** 50-65 % fewer FIFO bytes for stripped triangles. That is not a bottleneck here: Quake III moved
  38 MB/s (`EV/README.md`).
- **Quality:** exact.

### T7 - The Glide culler made cheap, gated and stencil-aware

1. **Hot path:**
   - **Box test:** take the 3-vertex box with MINPS/MAXPS or 3DNow! PFMIN/PFMAX, then do one compare against
     the guard box plus MOVMSKPS. That replaces 9 finite checks and ~6 branches.
   - **Floors:** bias coordinates positive and floor with CVTTSS2SI alone. That drops CVTSI2SS (10-cycle
     throughput).
   - **No `double` to `int`.** Use the 1.5·2^52 magic-number round on x87 doubles, or float math with
     re-derived error bounds. That removes every FLDCW (42 each).
   - **Hoist** `hsrRecordOk` and `GR_FLUSH_STATE` to validation time.
   - **Hook the batch loop**, not the `grDrawTriangle` re-entry (`HSR/distrip.c:452-459`).
   - **Target:** ≤ 40 cycles a triangle common, ≤ 300 a recorded triangle [I-m].
2. **Gate (frame-to-frame):**
   - Run only when card-bound: either AA with one sample per chip (2x/4x on four chips, covered by `GHSR_JIT`,
     `ghsr.h:50-81`), or the stats' card-wait share above ~15 % over 60 frames.
   - The card-wait share is FIFO-room + swap + idle waits over frame time, counters our stats build already has
     (`EV/README.md`).
   - Switch off below ~5 %.
   - Disable itself when (dropped px × cost/px) < its own CPU time.
3. **Resets:** do not empty the grid for a clear that writes no depth, or for `grRenderBuffer` to the
   current buffer (section 4.2).
4. **Rules:**
   - EQUAL is cullable: a fragment above the bound fails EQUAL too.
   - A drop with the stencil on is allowed when the depth-fail and stencil-fail ops are KEEP, or the stencil
     func is ALWAYS.
   - **Under these rules:**
     - DOOM 3's interaction passes qualify (GEQUAL 128, KEEP ×3).
     - Z-pass volumes qualify.
     - **Z-fail volumes never may be dropped when hidden.** A wholly *visible* z-fail triangle with colour and
       depth writes off could be dropped, but that needs a per-tile LOWER bound on stored depth.
5. **Accounting:** count dropped pixel area, or diff the VSA-100 counters' pixels-in with the culler on and off
   (the `retro3dfx-pixstats` build). That measures `S_card` directly.

**Expected:**
- **No AA:** keep it OFF.
- **2x/4x AA:** 0-3 % in Quake III [D-m]; Serious Sam TFE unknown, but the 73 % coverage makes it the best
  candidate.

**Quality:** exact.

### T8 - Draw-level occlusion culling in the ICD, from DOOM 3's depth pre-pass, with MOC-style coverage

1. **Occluders:**
   - **Which triangles:** those from depth-writing, opaque draws (DOOM 3's depth fill: 238 draws, 19,189
     triangles) above a size threshold, e.g. ≥ 256 px² (HOM's size criterion), under a per-frame budget.
   - **Representation:** per 32x8 tile, 8 row masks of 32 bits plus `Zmax0`/`Zmax1` (MOC's layers).
   - **Coverage:** inner-conservative, with the edges pulled in by the snap/jitter margin.
   - **Kernel:** scalar `shr` per row, or MMX for row pairs.
2. **Occludees:**
   - Cache an object-space AABB per (VBO, generation, offset, count), at ~3-5 cycles a vertex with MINPS/MAXPS,
     once.
   - Transform its 8 corners by the MVP.
   - If every `w > ε`, take the screen rectangle and `zmin` (plus the bias).
   - Drop the draw if `zmin > Zmax0` in every tile and T7's side-effect rules hold.
   - Otherwise draw it unchanged.
3. **Reset** at depth-writing clears, LFB writes, non-monotone depth state and render-target switches.

**Costs and benefit:**
- **CPU [I-l]:**
  - grid ~0.5-1.5 ms a frame (3-5k occluder triangles × 150-400 cycles);
  - tests ~0.2-0.3 ms (≈ 2,300 draws × 150-250 cycles);
  - so 1-2 % of an 80 ms frame, a break-even of ~1.5-5 %.
- **Benefit:** unknown. The candidates are surfaces behind props or walls inside visible areas, and z-pass
  volumes behind walls. **Build it with a log-only mode first.**
- **GPU:** removes all passes' fill of culled draws, which matters under AA at 1024x768.
- **Quality:** exact (conservative). MOC's default leaky mode is not acceptable.
- **Fit:**
  - The grid can live in Glide, exposed as an extension (`grHsrTestRect`) and shared with T7.
  - Or it can live in the ICD, which sees the emitted triangles.

### T9 - Texture "merging" and state sorting: what is and is not a lever

- **Atlasing: no.**
  - GL_REPEAT and mip filtering would bleed across neighbours.
  - Coordinates are application-visible and would have to be rewritten per vertex.
- **Reordering draws by state: not legal in an ICD in general [I-h].**
  - LEQUAL and EQUAL ties, blending, alpha-tested depth writes and saturating stencil ops all depend on order.
  - Only coalescing consecutive identical state is safe.
- **The real per-draw state waste is no-op invalidation (R14):**
  - `glPrioritizeTextures` ×2,799 and `glTexGenfv` ×4,872 a frame raise `_NEW_TEXTURE`;
  - state-related functions total ≈ 4 % (`_mesa_update_texture` 0.6, `_mesa_HashLookup` 1.1,
    `_mesa_set_enable` 0.5, `_mesa_update_state` 0.4, Glide state ~1.5);
  - the fix is "do not invalidate", not sorting.
- **What pays:**
  - **Forced FXT1:** measured +9-35 % in Quake II/III (`EV/forcefxt1/README.md`); it keeps the working set
    resident.
  - **Pass merging:** Quake II's single-pass multitexture gave +63-71 % (`EV/reinventfx/README.md`).
- **DOOM 3's falloff pass could fold into the diffuse pass** as per-vertex falloff.
  - Point lights default to `makeintensity( lights/squarelight1a.tga )`.
  - Projected lights default to `_noFalloff`.
  - Both are in `pak000.pk4:materials/lights.mtr:877-946`.
  - App-specific; cross-reference to the pass/combiner research.
- **Charlie's "textures … combined into a single layer"** is content baking in D3-4-V5, not a driver feature
  (HotHardware p. 5).

---

## 6. Cost-model summary, for the DOOM 3 640x480 frame

Frame ≈ 80 ms, ICD + Glide ≈ 46.7 ms; all numbers are [I] unless marked.

| technique | CPU added | CPU saved | card | quality | confidence |
|---|---|---|---|---|---|
| T1 compacting DrawElements | 6-12 cyc/index + 10-25 cyc/unique vertex | 4-7 % | 0 | exact | m |
| T2 constant offset → Z bias | 1 register write per change | 2-3 % | 0 | ≈ exact (bias step) | m |
| T3 cull before clip | 15-25 cyc per clipped tri | ~3 % | 0 | exact | m |
| T4 guard band + scissor reject | ≈ 0 | 1-3 % + scissor share | + off-screen walk | exact within range | l-m |
| T5 shadow-volume replay | 50-100 cyc/draw + 1 cyc/index | 3-7 % | 0 | exact | l |
| T6 strips | 20-40 cyc/tri | 0-4 % | FIFO −50-65 % on strips | exact | l |
| T7 cheap, gated Glide culler | ≤ 40 cyc/tri when on | none when CPU-bound | 0-3 % fill under AA | exact | m |
| T8 draw-level occlusion | 1-2 % of frame | 0 to ~6 % (unknown) | proportional | exact | l |
| T9 state no-op filtering (R14) | ≈ 0 | 1-3 % | 0 | exact | m |

**Overlap.** T3 and T5 both remove the shadow volumes' second clipping. Count it once.

**Expected range:** T1-T5 together ≈ **12-20 % less CPU** (the sum of the rows, minus the T3/T5 overlap), roughly 12.7 → 14.5-16 fps at 640x480 [I-l]. That is
before cross-pass position reuse (R11) or pass merging.

### When a culler pays: decision rules [D/I-h]

1. **CPU-bound:** cull only where it removes CPU work upstream of where it runs (draw level, before transform),
   and only if `p_culled > C / (N · s)`.
2. **Card-bound with slack:** a cheap per-primitive cull pays its fill share. Measure that share with the pixel
   counters, not with triangle counts.
3. **AA:** 2x/4x multiplies per-chip fill ×2/×4, so AA is the regime that gates T7 on. DOOM 3 at 640x480 may
   still be CPU-bound under AA.
   - Arithmetic: the 1024x768 frame is 14.8 ms slower than the 640 one, which bounds the fill at 640 to roughly
     10-35 ms against ~79 ms of CPU [D-l].
   - Measure DOOM 3 at 2x/4x before investing in its fill culling.

---

## 7. Recommended plan (ordered), with the measurement first

1. **Instrument one DOOM 3 `demo1` run.** Counters only, with the existing ICD profiler plus new ICD counters:
   - fallback `DrawElements` calls and indices;
   - offset triangles;
   - clipped triangles by plane, and how many of them were culled after clipping;
   - triangles and draws wholly outside the scissor;
   - repeat-draw cache hits;
   - strip run lengths (`RETROGL_STRIPS_LOG`);
   - and the Glide stats (triangles, vertices, FIFO bytes, texture downloads per frame).

   The output ranks T1-T6 with real numbers.
2. **Build T1 + T2 + T3** (exact, mostly Mesa-core, host-testable), then A/B on `.124` (one setting per clean
   boot, per the campaign rules).
3. **T5 replay, then T4** (guard band behind a switch, with G57's A/B).
4. **T6:** rebase `retro3dfx-strips` onto 0.1.92 and A/B it on DOOM 3 only.
5. **T7:** rewrite the culler's hot path and its reset/rule fixes. Gate it on AA or card-bound. Measure with
   pixel-counter diffs in Serious Sam TFE and Quake III at 2x/4x.
6. **T8 in log-only mode:** test-but-never-drop, counting would-be-culled draws, triangles and pixels per pass
   type in DOOM 3. Build the dropping path only if the count clears ~3 %.
7. **The MOC-style coverage grid** only if T7 or T8 show coverage-limited culling, i.e. many tested
   primitives over unbounded tiles.

---

## 8. Open questions

- **What fraction of DOOM 3's `glDrawElements` take the fallback, and how many indices?** It is inferred from
  shadow index counts and `attrib_0_4`, not counted.
- **Which clip planes do DOOM 3's clipped triangles cross?** Near, side, or far. That decides how much a guard
  band removes.
- **How much of the per-light scissor rejects whole triangles or draws?**
- **Does retail 1.3 really never call two-sided stencil?** Only the GPL code was read; retail would need
  disassembly.
- **What is the VSA-100's Z bias step at 24-bit Z, and does it clamp?** Measure it on silicon.
- **How much fill do dropped triangles really carry in Serious Sam TFE at 2x/4x AA?** Use pixel-counter diffs.
- **What would draw-level culling yield after DOOM 3's own portal, light and scissor culling?**
- **Is DOOM 3 at 640x480 still CPU-bound at 2x/4x AA?**
- **What does the chip's guard-band raster walk cost** for far off-screen extents (DOOM 3 shadow sides)?

---

## 9. Sources

**Web**
- HotHardware, "3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3" (2026-11-25),
  <https://hothardware.com/reviews/3dfx-voodoo-graphics-reinvented-26-years-later-with-ai-and-doom-3>. Read from the
  local PDF, pp. 5-8: the "HGR - Hidden Geometry Removal", triangle and texture merging, strip-and-fan list (p. 7);
  *"geometry culling/combining and aggressive hierarchal Z buffer relief"* (p. 7); *"reach their full potential when
  paired with very powerful CPUs, as they elevate the management of scene geometry"* (p. 6); D3-4-V5 *"textures …
  combined into a single layer"* and *"one third as heavy"* (pp. 5-6). A screenshot (p. 7) shows a launcher menu
  "driver normale (niente HSR …)" and "HSR con rimozione (BLOC MAIUSC …)", which reads as an HSR with or without
  removal and a Caps Lock toggle (low confidence; see R13).
- Hasselgren, Andersson, Akenine-Möller, "Masked Software Occlusion Culling", HPG 2016,
  <https://diglib.eg.org/bitstream/handle/10.2312/hpg20161189/023-031.pdf>.
- Intel, MaskedOcclusionCulling library, <https://github.com/GameTechDev/MaskedOcclusionCulling> (README;
  `MaskedOcclusionCulling.cpp:133-134, 192-196`).
- Greene, Kass, Miller, "Hierarchical Z-Buffer Visibility", SIGGRAPH 1993,
  <https://www.cs.princeton.edu/courses/archive/spring01/cs598b/papers/greene93.pdf>.
- Zhang, Manocha, Hudson, Hoff, "Visibility Culling using Hierarchical Occlusion Maps", SIGGRAPH 1997,
  <https://www.cs.princeton.edu/courses/archive/spr01/cs598b/papers/zhang97.pdf>.
- Olano, Greer, "Triangle Scan Conversion using 2D Homogeneous Coordinates", 1997,
  <https://userpages.cs.umbc.edu/olano/papers/2dh-tri/2dh-tri.pdf>.
- Forsyth, "Linear-Speed Vertex Cache Optimisation", 2006, <https://tomforsyth1000.github.io/papers/fast_vert_cache_opt.html>.
- Agner Fog, instruction tables (AMD K7), <https://www.agner.org/optimize/instruction_tables.pdf>; microarchitecture
  guide (K7 vector path; K8/K10 misprediction), <https://www.agner.org/optimize/microarchitecture.pdf>.
- Mesa `tnl/t_split.c` (later Mesa), <https://android.googlesource.com/platform/external/mesa3d/+/5d0ba8b1834/src/mesa/tnl/t_split.c>;
  `vbo_split_copy` docs, <https://dri.freedesktop.org/docs/mesa/vbo/vbo__split__copy_8c.html>.
- id Software, DOOM 3 GPL source, <https://github.com/id-Software/DOOM-3>. On depth-fail removal:
  <https://www.tomshardware.com/news/DOOM-source-code-depth-fail-john-carmack-FPS,14079.html>.
- NVIDIA, "Guard Band Clipping in Direct3D" (via G57), <https://developer.download.nvidia.com/assets/gamedev/docs/Guard_Band_Clipping.pdf>.

**Local (read-only)**
- `EV/reinventfx/README.md`, `EV/reinventfx/hsr_noaa_cfg5/stats/*.jsonl`, `EV/doom3/README.md`,
  `EV/doom3/prof_doom3v5_640.{txt,report.txt}`, `EV/forcefxt1/README.md`, `EV/README.md`,
  `EV/prof/prof_q3_1024x768x32_cfg5.report.txt`.
- `vcr-kmd/evidence/d3dplan_1112/designs/G57.md` (VSA-100 guard band, SPEC citations).
- `HSR/ghsr.h`, `HSR/ghsr.c`, `HSR/gxdraw.c`, `HSR/distrip.c`, `HSR/distate.c`, `HSR/gglide.c`, `HSR/gpci.c`,
  `HSR/gsst.c`.
- `ICD/tnl/t_array_api.c`, `ICD/tnl/t_vtx_api.c`, `ICD/tnl/t_vb_render.c`, `ICD/tnl_dd/t_dd_tritmp.h`,
  `ICD/main/config.h`, `ICD/drivers/glide/{fxtris.c,fxdd.c,fxsetup.c,fxvbtmp.h,fxprof.c}`; ICD git `196aca3`,
  `7024674` (strips).
- `D3/renderer/{draw_arb.cpp,draw_common.cpp,tr_render.cpp,tr_main.cpp,tr_light.cpp,tr_turboshadow.cpp,
  tr_trisurf.cpp,RenderSystem_init.cpp}`, `D3/idlib/math/Simd_Generic.cpp`, `D3/../README.txt`.
- `/mnt/retro-share/Files/Games-Library/Doom3/base/pak000.pk4` → `materials/lights.mtr`.
- `voodoo-cleanroom/build-stack.sh:106` (Glide flags). The compiler check in a scratch directory used
  i686-w64-mingw32-gcc 13 with `-O2 -ffast-math -march=pentium3 -mfpmath=sse`.
