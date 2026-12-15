# ReinventFX (HotHardware, 2026-11-25) against our open stack

Source: Marco Chiappetta, "3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3",
HotHardware, 2026-11-25 (an interview with Michele Pedini - the ReinventFX driver - and Charlie
Johanskis - a Voodoo-optimised Doom 3, "D3-4-V5"). Read from the full page (saved by the user,
11 pages; not committed - it is HotHardware's copyright).

## What the article claims

| claim | detail as published | evidence shown |
|---|---|---|
| target | VSA-100 cards only (Voodoo4/5), Windows XP (Pro and "XP Integral" with 16 GB PAE) | text |
| AI-assisted | the driver lead programs through an AI; "years of work done in months"; the other developer says AI gave him no usable code | text |
| HSR / "HGR - Hidden Geometry Removal" | triangle merging, texture merging, advanced strip-and-fan, "aggressive hierarchical Z buffer relief" - only geometry strictly necessary reaches the card; lives in glide3x ("glide3x HSR 0.16e, level C") | Serious Sam chart, Quake 3 photo |
| needs a fast CPU | "These drivers reach their full potential when paired with very powerful CPUs"; "at least two cores is the current minimum for some of the more fringe features" | text |
| SSE | "SSE1/2/3/4/4a optimizations" | text |
| two-sided stencil, stencil shadows | "the full suite of stencil shadows is accelerated" (Doom 3) | text |
| FXT1 forceable | "With FXT1 now forceable in the ReinventFX driver, HiDef/HiRes textures have become an option" | text |
| pixel shader emulation | shaders converted on the fly (CPU SIMD) to a blended texture format the VSA-100 can use | text |
| AA modes | "Quincunx Sharper" / "Quincunx Smoother" (and LOD bias -1/-2) in the Serious Sam chart | chart |
| new Glide3 DLL | "a measurable 1.3 fps gain in Doom3" | text |
| release | began late October 2026; no date (Christmas hoped); D3-4-V5 January 2027 | text |

### Their numbers, exactly as shown

| benchmark | setup shown | result |
|---|---|---|
| Serious Sam TFE 1.05 built-in benchmark, demo "Centro Urbano Coop" (auto-demoMP0001, 138 s) | Voodoo5 **5500**, 1024x768, 16-bit, Quality; MesaFX 6.3.0.1 + glide3x HSR 0.16e level C; lens flares off; LOD 0 unless noted | HSR on / off: no FSAA **103.2 / 81.0**; Quincunx Sharper 57.8 / 45.1; Quincunx Smoother 56.4 / 43.9; Smoother LOD -1 51.2 / 40.0; Smoother LOD -2 44.9 / 35.1; "+27-28% average HSR gain"; minimum fps with Quincunx Sharper 39.7 vs 32.9 |
| Quake 3 timedemo | photo of a monitor, two frames side by side; no demo, resolution or card stated | the on-screen fps counter reads **85** (left) and **148** (right) in one frame - an instantaneous counter, not a timedemo average |
| 3DMark2001 SE | "3dfx Voodoo5 (VSA-100) - VSA8 Direct3D 8"; D3D software T&L; 1024x768x32, 24-bit Z, compressed textures, double buffered, 60 Hz, no FSAA, game detail Low | **5073 3DMarks**; Car Chase low/high 88.2 / 44.1; Dragothic 78.3 / 32.8; Lobby 91.0 / 48.0; Nature N/A; fill rate 340.7 (single) / 626.2 (multi) MTexels/s; high polygon count 10.9 (1 light) / 7.3 (8 lights) MTriangles/s; vertex shader 23.8 fps; pixel shaders N/A; point sprites 1.0 MSprites/s |

The 3DMark fill rates (340.7 / 626.2 MTexels/s) are two VSA-100s at 166 MHz (2 x 166 Mpixel/s single,
x2 TMUs multi) - a **Voodoo5 5500-class** result, not four chips. Their test host is not stated; the
SSE4a and "two cores minimum" remarks point to a far newer, multi-core CPU than ours.

## What we have, by the same headings

| | ReinventFX (claimed) | ours (measured on .124 unless noted) |
|---|---|---|
| scope | a driver (Glide3 + MesaFX 6.3 ICD on top) + a custom Doom 3 | the whole stack from source: our kernel driver (vcr-kmd: XDDM miniport + display driver, DirectDraw, a DX7 Direct3D HAL), an h5 Glide 3 from 3dfx's GPL release, a MesaFX 6.2.2 OpenGL ICD; 4-chip SLI and 2x/4x/8x AA on a Voodoo 5 **6000** |
| CPU-side geometry work | HSR/HGR, hierarchical Z, triangle/texture merging, strips/fans | **cheaper submission, not less of it**: batched triangle submission (0.1.3, +0.9%), Glide state shadow (0.1.5 +0.7%; 0.1.89 +1.8%), SSE codegen + branchless colour pack (0.1.2, +0.9%), strips (0.1.87) and clipped-path batching (0.1.69) measured with no gain; the Direct3D packed setup path (`D3DFastSetup` 0x11: 26% fewer setup words, 64% fewer status reads, +1.8% in System Shock 2). The 0.1.7-0.1.10 campaign concluded the vertex path is near-optimal. **No hidden-geometry culling - not tried until now.** |
| SSE | SSE1-4a | SSE1 (the Athlon XP has no SSE2): Mesa's SSE transforms are in use (`_mesa_sse_transform_points3`), `-mfpmath=sse`; an SSE cliptest was slower than Mesa's hand-tuned asm |
| FXT1 | forceable | stored as FXT1 when the game asks for S3TC (0.1.89) or a generic compressed format (0.1.91); the box default is compressed, switchable in our 3dfx Control Panel. Forcing it for games that never ask: in progress |
| two-sided stencil / Doom 3 shadows | yes | no (Mesa 6.2 here exposes stencil wrap, not two-sided stencil); Doom 3 has not been run on the V5 (255 MB RAM on .124 is below its minimum) |
| pixel shader emulation | yes | no |
| AA | 2-sample "Quincunx" modes on a 5500 | 2x/4x/8x on 4 chips, unattended, one setting per clean boot; 2x frames capturable by the engines (4x/8x read back a single chip's sample) |
| Direct3D | "VSA8 Direct3D 8", 3DMark2001 SE 5073 | our DX7 HAL in vcr-kmd (tiled render targets: System Shock 2 +50%) |
| the big wins | (claimed) geometry culling | single-pass multitexture for Quake II (+63-71%), mipmap dithering off (+11%), tiled D3D render targets (+50%), FXT1 under AA (+25-27%), a real 16-bit buffer for Quake II under AA (+32-53%), 4-chip SLI |

## Can the numbers be compared?

Only loosely, and never as a ranking: their card (a 5500, two chips), their CPU (unstated, newer and
multi-core), their demo (a co-op recording we do not have) and in two of three cases the metric (an
instantaneous counter; 3DMark's own score) differ. The lab-report rule applies: numbers from different
host machines are context, not a head-to-head.

## Taking their hints - what we are testing (2026-12-15)

The article locates its gains in CPU-side geometry management inside glide3x and says it pays with a
fast CPU. Our profile of Quake III 1024x768x32 (no AA) shows ~17% of all CPU time waiting on the card
in glide3x plus 17% idle, and under AA the card is the bottleneck far more often - so the idea can only
pay where the card, not the CPU, is the limit. Three prototypes (opt-in, the old path call for call when
off), then measurement on .124:

1. **Overdraw headroom first**: the VSA-100's own pixel counters (pixels in, depth-test fails, pixels
   out) per frame in our Glide's FX_GLIDE_STATS - how much fill a perfect culler could save.
2. **A conservative hidden-geometry culler in our Glide** (`FX_GLIDE_HSR`): a coarse per-frame depth
   grid; a triangle is dropped only when provably behind fully covered tiles; the image must stay
   pixel-identical.
3. **Forced FXT1 in the ICD** (`RETROGL_TEXCOMPRESS=force`) for titles that never ask for compression.

Results go below as they are measured.

## Measured: their Serious Sam demo on our stack (2026-12-15, `tfe_mp1_cfg5/`)

The First Encounter's own `Demos\auto-demoMP0001` - the demo in ReinventFX's chart, 138 s long here as
in theirs - played first by the bench (a copy named so the engine's demo scan picks it first; the log
proves which demo played), Quality preset (`sam_iVideoSetup` 2), `dem_bProfile`, 4 chips no AA, ICD
0.1.91 as the system ICD over our h5 Glide 0fa2da0a, vsync off for the run:

| | 1024x768x16 | 1024x768x32 |
|---|---|---|
| **ours** (V5 6000, Athlon XP 2400+, TFE **v1.00**) | **77.3 fps** | **68.7 fps** |
| ReinventFX (V5 5500, CPU not stated, TFE 1.05), no HSR / HSR "level C" | 81.0 / 103.2 | - |

Context only (different card, CPU and game version): a 2-chip 5500 on their CPU edges our 4-chip
6000 on a 2002 CPU, which points at the CPU as our limit in this demo; the 32-bit cost (-11 %) says the
card is not idle either. The pixel counters (next) measure how much of that fill is hidden geometry.
Caveats: our staged TFE reports v1.00 (`Serious Sam version: v1.00`), theirs 1.05; their "lens flares
off" was not set here.

## Measured: how much of the fill is hidden pixels (the VSA-100's own counters, `pixstats_cfg5/`)

Our h5 Glide with the chip's pixel counters read at every swap (fork `retro3dfx-pixstats` b187da7,
`FX_GLIDE_STATS`; reviewed: nits only), one clean boot, 4 chips no AA. `pixstats_report.py` prints the
steady (timed-demo) block of each run; all three below have wrap_unsure 0, app_resets 0 and an even
four-way chip split, so they are trustworthy. The instrumented Glide costs < 1 % (TFE 74.7 vs 75.3 fps,
Quake III 121.9 vs 122.1).

| demo | depth complexity | rejected by the depth test | pixels drawn / written per frame |
|---|---|---|---|
| TFE auto-demoMP0001, 1024x768x16 (ReinventFX's demo) | **3.46** | **20.6 %** | 2.72 M / 2.14 M |
| Quake III demo four, 1024x768x32 | **3.10** | **19.7 %** (+6.1 % alpha-test) | 2.44 M / 1.81 M |
| Quake III demo four, 640x480x32 | 3.13 | 19.5 % | 0.96 M / 0.71 M |

- **The ceiling:** about a fifth of the pixels these games send fail the depth test - full-cost fill
  on a chip without early Z. That is the most a hidden-geometry culler could save in fill, and it can
  only drop triangles that are ENTIRELY hidden, so it realises less.
- **Whether that becomes fps depends on the bottleneck:** TFE at 75 fps pushes ~204 Mpix/s through
  four chips - about a third of their single-texture peak - so at 1024x768 without AA our box is mostly
  CPU-bound, and culling should pay mainly under AA (2x/4x/8x multiply the fill) or at high
  resolution. A 2-chip 5500 is far more fill-bound, which fits ReinventFX's +27 %.
- **DOOM 3: no usable reading.** At 12 fps the reads are > 40 ms apart (the 24-bit counters can wrap
  unseen: wrap_unsure 69), the "steady" stretch picked was the loading screen (one full-screen pass a
  frame), and stencil rejects - DOOM 3's main overdraw - are not counted (the sixth counter is not read).

## Measured: the hidden-geometry culler itself (`hsr_noaa_cfg5/`, fork `retro3dfx-hsr` be8c774)

ReinventFX's headline idea built into our h5 Glide (`FX_GLIDE_HSR`; a 32x32-tile depth grid; a
triangle is dropped only when provably behind fully covered tiles, beyond a conservative error margin;
soak-tested over ~31 M random primitives with no visible pixel dropped). One clean boot, 4 chips no AA,
the SAME DLL game-local in every cell, the switch off vs on, off cells repeated around the on cells:

| cell | off | level 2 (every triangle) | level 3 (+ quad pairs) |
|---|---|---|---|
| TFE auto-demoMP0001 1024x768x16 | 75.0 / 75.1 | **64.1 (-14.5 %)** | 60.3 (-19.6 %) |
| Quake III 1024x768x32 | 122.0 / 122.1 | 117.5 (-3.7 %) | 113.3 (-7.2 %) |
| Quake III 1600x1200x32 (fill-bound) | 54.3 | 54.4 (+-0) | - |
| Quake II 1024x768x32 | 174.0 | 166.1 (-4.5 %) | - |

**Correct on silicon:** Quake II's demo-end frame is bit-identical in four runs, two off and two on
(md5 e3723ae1 - `hsr_shots/`, `v56k_shots --stack allours`). **But it does not pay here**, and its own
statistics (`hsr_report.py`, `hsr_noaa_cfg5/stats/`) say why:

| cell | triangles / frame | wholly hidden, dropped | culler CPU |
|---|---|---|---|
| TFE, level 2 | ~12,800 | **2.7 %** | 16.2 % of the frame (2.66 ms) |
| TFE, level 3 | ~12,800 | 3.1 % | 19.8 % (3.43 ms) |
| Quake III 1024, level 2 | ~3,430 | 1.4 % | 7.6 % (0.82 ms) |
| Quake III 1600, level 2 | ~3,430 | 2.5 % | 5.1 % (1.05 ms) |
| Quake II, level 2 | ~1,100 | 4.2 % (+ strips) | 10.3 % |

- ~20 % of the PIXELS fail the depth test (the counters), but only 1.4-4 % of the TRIANGLES are wholly
  hidden - most hidden pixels belong to partly hidden triangles, which a pixel-exact culler must draw.
- Testing every triangle costs 0.8-2.7 ms a frame on a 2 GHz Athlon XP; dropping 1.4-4 % of the
  triangles saves less than that even when fill-bound (Quake III 1600x1200: break-even).
- So ReinventFX's +27 % needs a much faster CPU (the test costs a fraction), a more fill-bound card (a
  2-chip 5500, or AA - where our culler switches itself off by design), and/or a less conservative cull.
- **Level 1 (only large primitives) does not rescue it** (`hsr_l1_cfg5/`, same boot as above): large
  triangles are almost never wholly hidden - TFE drops 0.009 % of its triangles, Quake III 0.05-0.1 % -
  and the cost stays, because recording occluders from every drawn triangle is most of the work:
  TFE 65.2 fps at both 1024 and 4096 px thresholds (off 75.1 / 75.3), Quake III 1024 117.5 (off 122.0),
  Quake III 1600x1200 54.5 / 54.4 (off 54.4).
- **Verdict on our box: no setting of a pixel-exact tile culler pays without AA.** What remains open is
  the regime it switches itself off in - AA, where the card is the bottleneck. The review fix (fork
  4429ef6, `GHSR_JIT` 0.25 -> 1.0 px) already covers the per-chip sample offsets Glide uses under AA,
  which on .124 run up to 14/16 px (its AA-TRACE logs, sampleOffsetIndex 10-12 - not the +-0.375 px
  first assumed here); T-buffer masks and secondary buffers are still outside its model.

## Verdict: which of their ideas give REAL results on our box (2026-12-15)

| their idea | what we built | measured on `.124` (4 chips, Athlon XP 2400+) | verdict |
|---|---|---|---|
| "FXT1 now forceable" | ICD 0.1.92 `RETROGL_TEXCOMPRESS=force` | no AA: Quake II +9.4 % (1024x768x32) / +18.1 % (1600x1200), Quake III +10.9 % / +30.6 %; 2x AA +13-32 %, 4x AA +20-35 %; slightly blotchier lightmaps (32-35 dB) - `../forcefxt1/` | **a real gain**, opt-in (the box default stays "compressed when the game asks") |
| HSR / "hidden geometry removal" in glide3x | `FX_GLIDE_HSR` levels 1-3, pixel-exact | -4 % to -20 % without AA; break-even only where fill-bound (Quake III 1600x1200); frames bit-identical | **no gain here**: only 1.4-4 % of triangles are wholly hidden, and testing costs 0.8-2.7 ms a frame on this CPU |
| (measuring overdraw) | the VSA-100's own pixel counters in `FX_GLIDE_STATS` | depth complexity 3.1-3.5, ~20 % of drawn pixels fail Z (Quake III, TFE) | the tool that sized the HSR question before building it |
| "needs very powerful CPUs" | - | our profiles: Quake III and DOOM 3 spend most of the frame on the CPU (DOOM 3: our ICD's software T&L 43 %) | consistent: their CPU-side work buys more on a CPU many times faster |

Their DOOM 3 claim cannot be compared: stock DOOM 3 refuses any VSA-100 ICD (no cube maps or DOT3);
with a 2-byte start-check bypass our stack runs its ARB path at 12.7 / 12.4 / 10.7 fps (640 / 800 /
1024) - `../doom3/README.md`.
