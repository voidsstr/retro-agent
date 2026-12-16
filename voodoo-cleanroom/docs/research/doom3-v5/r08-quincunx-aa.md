# r08 - Quincunx AA and AA quality modes on the VSA-100 (Voodoo 5 6000, our open stack)

Research only, 2026-12-15. Nothing on the fleet was touched, and no repository was changed except
this file.

**Confidence.** H = high, M = medium, L = low. **FACT** means a source states it, or a measurement
shows it. **INFERENCE** means my reasoning from facts, and every one is labelled.

**Local sources (read-only), with the versions read:**

| tag | what | where |
|---|---|---|
| [GL] | our h5 Glide fork (3dfx GPL), local clone HEAD `e767d89` | `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/` |
| [ICD] | our MesaFX ICD 0.1.92 (`a82c7e1`) | `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/` |
| [KMD] | vcr-kmd | `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/` |
| [NS] | Napalm (VSA-100) register spec | `/home/voidsstr/development/retro-3dfx/3dfx Driver Code/H5/DOCS/avenger_spec.doc` (cited by section) |
| [XLS] | 3dfx "Video SLI AA Configs.xls" | same `DOCS/` folder |
| [MRD] | 3dfx "Napalm 3dfx Tools MRD v0.5.doc" (the control-panel spec) | same `DOCS/` folder |
| [DB] | Napalm Databook rev 1.12 (`DATABOOK.PDF`, 2000-03-29) | same `DOCS/` folder |
| [CTL] | 3dfx Control Panel logic | `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/scripts/3dfx/3dfxctl/ctl_logic.h` |
| [RFX] | HotHardware article, saved as PDF (11 pages) | `/home/voidsstr/Desktop/3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3.pdf` |
| [EV] | our measurements | `.../v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/` |

**Primary external source:** [QX] the GitHub repo **mikepedo/Quincunx-Anti-Aliasing-for-3dfx-Voodoo5-5500**
at commit `13d24aa4f5fb0ed67398fd6fb77e403ffa9ab565` (2026-10-29, GPL Glide patch). Short form below:
`[QX] README.md#L17-L40` means
`https://github.com/mikepedo/Quincunx-Anti-Aliasing-for-3dfx-Voodoo5-5500/blob/13d24aa4f5fb0ed67398fd6fb77e403ffa9ab565/README.md#L17-L40`.

---

## 0. Executive summary

1. **ReinventFX's "Quincunx Sharper/Smoother" has a public, hardware-verified implementation.**
   - It is Quincunx 1.1, a GPL patch to Glide 3.10.0.40408 for the Voodoo5 **5500**. Its commit
     metadata names the same developer the HotHardware article interviews as the ReinventFX driver
     lead (FACT, H).
   - The mode names, the board and the cost profile match the article's chart. So it is almost
     certainly the mechanism behind ReinventFX's AA modes (INFERENCE, M-H).
   - **It is not the 16-bit dither post-filter.** It uses the overlay scaler's **bilinear mode at a
     half-pixel phase** on one chip's video stream. That works at **32 bpp**, so it applies to DOOM 3.
   - This corrects the L-M hypothesis in sibling reports r04 §9 and r10 §5.6.

2. **What the modes are.** On a 2-chip board in 2x AA, each chip renders one full-resolution sample
   and the master averages the two video streams.
   - **Sharper:** the master's sample sits at the pixel centre, unfiltered. The slave's sample sits on
     the pixel **corner** and passes through a half-phase bilinear filter, which averages the 4
     corners around each pixel. Result: **½·centre + ⅛·4 corners**, exactly NVIDIA's Quincunx
     kernel, with no extra fill.
   - **Smoother:** the master is filtered as well. Result: ⅛·4 centres + ⅛·4 corners, a 2-pixel box
     per axis.
   - Measured on a 5500 in Quake III at 1024x768x32: stock 2x 31.3-31.5 fps, sharper **30.4
     (-3.5 %)**, smoother **28.4 (-10 %)**. At 16 bpp both match stock 2x. The whole cost is the
     **second scanline** the filter reads, i.e. memory bandwidth ([QX] RESULTS_1.1.md#L6-L27; FACT, H).

3. **The video merge alone cannot make a 5-tap filter.**
   - The VSA-100 merge sums equal-weight samples of the **same** pixel and divides by 2/4/8
     ([NS] §16.26, [XLS]).
   - Jitter alone, e.g. two chips half a pixel apart diagonally, only gives a 2-point box. Neighbour
     taps need the **overlay scaler**. The 2x2/4x1 "dither subtract" filters are threshold-limited,
     and at 32 bpp they do not average at all ([QX] RESULTS_1.1.md#L33).
   - Unequal weights need duplicated samples, which means more chips and more fill.

4. **On our 4-chip V5 6000 the 2-chip recipe does not transfer to 2x.**
   - The 6000's 2x AA (cfg 6) is **banded SLI**: chips 0/2 render sample A on alternate bands and
     chips 1/3 render sample B ([GL] h5sliaa.h:95-105, [KMD] vcrmp_sli.c:755-779).
   - A vertical bilinear filter on chips 1/3 would read the wrong scanline at every SLI band boundary,
     giving seams (INFERENCE, M).
   - The clean home for Quincunx-class filters on the 6000 is the **4x mode (cfg 7)**: no SLI, every
     chip renders the full frame, one sample each ([GL] h5sliaa.h:98).
   - I designed and scored **"Q4 sharper"** (one feeder chip filtered) and **"Q4 smoother"** (both
     feeder chips filtered). Both are 4x rotated-grid AA plus a quincunx-style resolve, with no fill
     beyond stock 4x. They score better than NVIDIA Quincunx on edges and give 4 sub-pixel phases per
     axis instead of 2 (§6-§7).
   - For 2x on the 6000, a seam-free **horizontal-only** variant (QX-H) is possible but only
     experimental.

5. **Quality, by a numeric edge model (mean RMS edge-profile error against an ideal box filter;
   lower is better):**

   | mode | error vs box | texture MTF at Nyquist |
   |---|---|---|
   | no AA | 0.132 | 1.0 |
   | stock 2x | 0.085 | 0.71 |
   | Quincunx sharper | **0.065** | 0.50 |
   | stock 4x RGSS | 0.049 | 0.65 |
   | **Q4 sharper** | **0.046** | 0.60 |
   | **Q4 smoother** | 0.047 (and the best soft-reference score, 0.047 vs 0.066 for RGSS) | 0.46 |
   | stock 8x | 0.033 | 0.73 |

   - Quincunx-sharper sits between 2x and 4x, matching NVIDIA's "comparable to 4x" claim for
     near-axis edges and AnandTech's measured observation (INFERENCE from my model plus FACT
     sources, M).
   - Stock 8x is not 8-rooks (6 phases per axis). An 8-rooks table cuts its edge error a further
     ~13 %, with jitter only (§7.4).

6. **LOD bias.** The blur from a Quincunx-style resolve can be offset by a negative texture-LOD bias.
   - My MTF model needs about **-1.0** for Quincunx-sharper, but **-0.5** is the aliasing-safe limit
     for 2 samples.
   - Smoother's blur cannot be fully compensated by any bias. ReinventFX offers -1/-2 and measured
     **-9 % / -20 %** ([RFX] p.8).
   - Our own -0.5 already cost 3.6-17 % without AA ([ICD] fxsetup.c:937-945).
   - Recommended automatic values: 2x -0.5; QX sharper -0.5 (optional -1.0); 4x -0.5; Q4 sharper
     -0.75; Q4 smoother -1.0; 8x -0.5. The hardware field is 4.2 signed, in 0.25 steps
     ([GL] gtex.c:2452-2460, ditex.c:1690-1701).

7. **For DOOM 3 on this box, AA is pure GPU cost and the game is CPU-bound.**
   - DOOM 3 runs at 12.7 fps at 640x480, with our ICD's software T&L at 43 % of the frame
     ([EV] doom3/README.md:30-33,54-63).
   - So 4x and the Q4 filters are probably nearly free at 640x480-800x600, and borderline at
     1024x768 (INFERENCE, L-M; must be measured).
   - The T-buffer is supersampling, so **stencil shadows work per sample** and alpha-tested edges are
     antialiased, which a GeForce3/4 MSAA does not do.
   - DOOM 3 reads the framebuffer (`grLfbReadRegionOrigin` 1.9 % of its profile), and our Glide
     refuses multi-chip AA LFB reads by default ([GL] glfb.c:1355-1361). So set `r_skipCopyTexture 1`
     (the cvar exists in DOOM3.exe 1.3) or opt in with `RETRO_GLIDE_AA_LFB_READ=1`.

8. **Exposure.**
   - Keep `SSTH3_SLI_AA_CONFIGURATION` as the sample count. Add a separate Glide key for the resolve
     filter; r10 proposes `FX_GLIDE_AA_FILTER` = absent/`qx_sharp`/`qx_smooth`.
   - Add a texture-LOD key (r10's `FX_GLIDE_AA_LOD_BIAS`, default `auto`).
   - Port Quincunx 1.1's `hwcQuincunxApply` into our minihwc and generalise it to chips 1-3, or do the
     scaler programming in vcr-kmd's SLI/AA request.
   - New panel rows, plus two stale-label fixes (§12).
   - Screenshots cannot verify any of this: the filter acts at scan-out (§12.5).

---

## 1. NVIDIA Quincunx: what it is, its blur, and "sharper/smoother"

**FACT (H): the pattern.** GeForce3's HRAA brief shows the 2x sample pattern, sample 1 at the pixel
centre and sample 2 on the pixel's top-left corner. It then shows the Quincunx reconstruction:
- The centre sample plus the four corner samples 2-5, with the corners shared with neighbouring
  pixels.
- "Quincunx AA mode ... uses data samples from neighboring pixels instead of requiring the GPU to
  create additional samples."
- It claims "quality comparable to '4x' modes, with performance similar to that of '2x' modes", and
  needs only the 2x memory footprint.
- GeForce3 multisampling uses "the same texture data for all of the samples in the pixel".

Sources: NVIDIA, *HRAA: High-Resolution Antialiasing through Multisampling*, pp.2-3, Fig. 1-3, Fig. 2
table, archived at
https://web.archive.org/web/20251226214645/https://www.evga.com/articles/images/11HRAA.pdf.

**FACT (H): the weights.** The centre sample has weight 0.5 and each corner 0.125, "2D tent filter".
"All samples gives the same effect on the image (mid pixel = 0.5, corner pixels = 4*0.125=0.5)".
Source: Akenine-Möller, Chalmers TDA361 slides, slide 20,
https://www.cse.chalmers.se/edu/year/2011/course/TDA361/antialiasing.pdf.

**FACT (H): the blur and where it shines.** AnandTech, *GeForce3 Investigation*:
- Quincunx "additionally samples from 3 neighbouring pixels ... this reduces texture fidelity".
- "Quincunx multi-sampling is very good below approximately 15 degrees from the vertical or
  horizontal, better than 4-sample multi-sampling ... if all angles are taken into account, the
  overall best solution still belongs to 4-sample".

Source: https://web.archive.org/web/20240908234748/https://www.anandtech.com/show/767/7.
Beyond3D says the same: Quincunx "blurs the entire image, as colour values from the surrounding pixels
are aggregated into each pixel" (https://www.beyond3d.com/content/articles/122/7).

**FACT (M): GeForce4 Accuview** moved the 2x/Quincunx sub-samples to be roughly equidistant from the
pixel centre. With MSAA's single texture sample, that spreads the texture error across both samples
(https://beyond3d.com/content/reviews/20/3). This is irrelevant to the VSA-100, which supersamples
(each sample textures itself).

**FACT (H): "sharper/smoother" is not NVIDIA terminology.**
- ATI's HD 2900 CFAA had **narrow-tent and wide-tent** resolve filters. They "differ in the size of
  the filter kernel" and "represent a trade-off between image sharpness and aliasing reduction"
  (Beyond3D, link above). That is the closest industry analogue.
- 3dfx used "Sharper/Smoother" for **16-bit alpha-blending dither subtraction**, in its own Tools
  spec ([MRD] §4.1.2.1 "Alpha Blending - Options: Automatic/Sharper/Smoother") and in Glide
  (`SSTH3_ALPHADITHERMODE`, [GL] glide3/src/gpci.c:1830-1846).
- So the AA mode names reuse 3dfx's vocabulary (INFERENCE, M). Our panel already uses those words on
  the 3D tab ([CTL] ctl_logic.h:207-210).

**INFERENCE (H): the MSAA texture kernel.** On a GeForce3 the corner samples carry the shading of the
pixel that owns them. Quincunx's texture blur is therefore the discrete kernel 5/8 own + 1/8 right +
1/8 down + 1/8 diagonal. It is asymmetric: MTF 0.56 on one diagonal against 0.75 on the other at
0.25 cycles/px (my computation, Appendix). The VSA-100 version supersamples the corner positions, so
its blur is the symmetric continuous kernel (MTF 0.75/0.75).

---

## 2. What ReinventFX shows, and the implementation behind it

**FACT (H): the article's numbers.** The chart is "Serious Sam TFE 1.05: HSR on Voodoo5 5500",
1024x768, **16-bit**, Quality. Results, HSR on / off:

| mode | HSR on | HSR off |
|---|---|---|
| no FSAA | 103.2 | 81.0 |
| Quincunx Sharper | 57.8 | 45.1 |
| Quincunx Smoother | 56.4 | 43.9 |
| Smoother LOD -1 | 51.2 | 40.0 |
| Smoother LOD -2 | 44.9 | 35.1 |

- "Cost of LOD bias -1 and -2, with or without HSR": "-9% · -20%".
- Footer: "MesaFX 6.3.0.1 · glide3x HSR 0.16e, level C · ... LOD 0 unless noted".

Source: [RFX] PDF page 8, chart. Our transcription is in [EV] reinventfx/README.md:20,28.

**FACT (H): the implementation (Quincunx 1.1).**

| point | detail | source |
|---|---|---|
| the two modes | the table below | [QX] README.md#L17-L40 |
| selector | `SSTH3_SLI_AA_CONFIGURATION` **10** = sharper, **11** = smoother (5500 only); both expand to cfg 3 (2x AA, 2 chips) | [QX] README.md#L44-L59; patch L41-L75 |
| measured cost | Quake III 1024x768x32: stock 2x 31.3 (threshold 48: 31.5), sharper 30.4, smoother 28.4, sharper with a point filter 31.5; 16-bit: sharper = stock 2x = 45.9 | [QX] RESULTS_1.1.md#L6-L17 |
| where the cost comes from | the slave's power-on `vidPixelBufThold` of 16 (fixed by copying the master's; 48 is best, 56 corrupts) and "the second line the filter reads ... goes away only with the point filter" | [QX] RESULTS_1.1.md#L19-L27 |
| negative results | the slave's 2x2 filter at 32-bit "does no averaging at all"; a horizontal-only scaler "works, same cost"; "Quadrunx" (both chips on the corner, both filtered) was judged "very poor" | [QX] RESULTS_1.1.md#L29-L47 |
| limits | 5500 only; verified to 1280x1024; off in 2x video mode (1600x1200); the slave's filter reads one line below the screen (a faint bottom line); left/top edges get ¼ background; `grDisable(GR_AA_MULTI_SAMPLE)` leaves the filter on | [QX] README.md#L150-L163 |
| 6000 status | "Voodoo5 6000 (4 chips, its 2x mode uses banded SLI): these need a different hardware path" | [QX] ROADMAP_1.2.md#L15-L16 |
| attribution | commit author name/address = the developer HotHardware interviews as ReinventFX's driver lead; the test tool's on-screen text is Italian (README.md#L97) | `git log` of the clone |

| mode | master (chip 0) | slave (chip 1) | resolved pixel |
|---|---|---|---|
| sharper | pixel centre, no filter | top-left corner, half-phase bilinear | ½·centre + ⅛·4 corners |
| smoother | centre, half-phase bilinear | as for sharper | ⅛·4 centres + ⅛·4 corners |

Smoother's taps fall half a pixel apart on each axis, and "the whole image moves by ¼ pixel".

**INFERENCE (M-H): this is ReinventFX's mechanism.** Same author, same names, same board, same month.
The 16-bit chart's sharper→smoother delta (-2.4 %) fits the repo's finding that the filter read costs
little at 16 bpp. **Correction to r04 §9 and r10 §5.6** (both L-M, "16-bit dither post-filter"):
- The mechanism is the bilinear scaler.
- It works at 32 bpp.
- It costs bandwidth at 32 bpp.
- It applies to DOOM 3.

---

## 3. VSA-100 hardware facts that bound any AA resolve

### 3.1 Sample placement: `aaCtrl` (per chip, per buffer)

**FACT (H)** ([NS] §8.30; [GL] incsrc/h3defs.h:561-676):
- **Fields:**
  - bits 6:0 / 13:7: X/Y vertex offset for the **primary** buffer, signed 3.4.
  - bits 20:14 / 27:21: X/Y offset for the **secondary** buffer.
  - bit 28: AA enable, which repeats every command into the secondary buffers.
  - bit 30: disable the first issue.
- **Resolution and range:** offsets are in 1/16-px steps, raw range [-4, +3.9375] px.
- **The primary offset always applies:** "Regardless of the setting of aaCtrl bit(28), all triangle
  XY coordinates for all vertices are added to the signed values stored in aaCtrl bits(13:0)".
- **It can change mid-stream:** `aaCtrl` is a FIFO register written per chip through `chipMask`
  ([GL] glide3/src/gsst.c:4016-4061). It can change per frame (Glide's temporal-AA toggle alternates
  rows 13/14 every swap, [GL] gglide.c:2646-2664).
- **Encoding:** Glide turns an offset string `v` into `((signed char)(atof(v)*16)+8)&0x7f`, i.e. it
  adds 0.5 px ([GL] gpci.c:1335-1336).
- **Sign convention, measured on a 5500 by read-back in 1/16-px steps (FACT, M):** the string acts as
  a vertex offset, so the **sample moves to −v**. +0.5 puts the sample on the pixel's top-left
  corner, and stock 2x samples at ±0.25 ([QX] README.md#L35-L40; probes in
  results/probe_D_2x_stock.txt and probe_E_quincunx.txt).
- **Lower-left origin (MesaFX):** the Y jitter must be negated ([QX] patch L240-L253,
  `FX_GLIDE_QX_YFLIP`). The absolute centring must be **re-measured on the 6000** (Open Q1).

### 3.2 The merge: equal weights only

**FACT (H)** ([NS] §16.26; [XLS] rows "1 chip, 2-sample AA" ... "8 chips..."; [KMD]
include/vcr_sli.h:340-357, miniport/vcrmp_sli.c:680-880):
- **`cfgVideoCtrl0`:**
  - `video_localmux_sel` picks "sum of overlay and desktop" (a chip's two buffers).
  - `othermux_sel` picks PIPE, PIPE+AAFIFO (adds the partner chip's stream from the digital AA bus)
    or AAFIFO.
  - `divide_video` divides by 1/2/4/8/16/32.
- **Every merge is an unweighted sum of the same pixel from N buffers, divided by a power of two.**
  Nothing in the merge reads a neighbouring pixel.
- The vcr-kmd comment reads `divide_video` as possibly also dividing a video clock
  (vcrmp_sli.c:1241). Either reading keeps the weights equal (INFERENCE, H).

**FACT (H): per-mode layouts** ([GL] minihwc/h5sliaa.h:85-132; [KMD] vcrmp_sli.c:686-829):

| board | cfg | chips per sample | samples per chip | merge |
|---|---|---|---|---|
| 2 chips, 2x | 3 | 1 chip per sample, full frame each | 1 | chip 1 PIPE → AAFIFO of chip 0, /2 |
| 6000, 2x | 6 | 2-way **banded SLI** per sample: chips 0,2 = sample A; 1,3 = sample B (jitter row 10) | 1 | 1→0 and 3→2 digital /2; the pairs are analog-SLI bands |
| 6000, 4x | 7 | 1 chip per sample, **full frame each, no SLI** | 1 | 1→0, 3→2 digital (DIV4); chips 0 and 2 analog-summed |
| 6000, 8x | 8 | 1 chip per 2 samples, full frame | 2 (overlay+desktop LMUX) | as 4x, DIV8 |

### 3.3 The only cross-pixel filter: the overlay video pipeline

**FACT (H)** ([NS] §11.1.3 vidProcCfg; §11.1.2; §11.1.21-11.1.24; §11.3; [GL] incsrc/h3defs.h:1221-1246):
- **`vidProcCfg` bits 17:16, the overlay filter mode:** 00 point; 01 "2x2 dither subtract followed by
  2x2 box filter (for 3d only)"; 10 "4x4 dither subtract followed by 4x1 tap filter"; **11 bilinear
  scaling**. Bit 14/15 enable horizontal/vertical scaling, and bit 26 is 2X mode.
- **`vidMaxRgbDelta`** gives 6-bit per-component thresholds. If a neighbour deviates more, "the
  particular component will be replaced by that of the center pixel". So modes 01/10 are
  edge-preserving dither removers, not AA filters.
- **The bilinear scaler** has a DDA step (`vidOverlayDudx/Dvdy`, 0.20) and an initial phase
  (`...Offset`, 0.19). The spec's own example uses offsets of 0.5 (40000h), and back-end
  de-interlacing uses "initial dvdy offset = 0.25, dvdy = 0.5". So sub-pixel start phases are a
  designed feature.
- **Limits, from the spec's "Video Limitation" section:**
  - "In 1x mode, 3 streams of pixel fetching will consume more memory bandwidth than available for
    32-bit desktop ... chroma-keying and bilinear filtering cannot be turned on simultaneously".
  - "In 2x mode (for any display larger than 1280 X 1024) ... bilinear filtering is not supported".
- **`vidOverlayDudx` changes meaning in enhanced (SLI/AA) video:** it becomes "the number of active
  pixels of a scanline before the driver of dac_hsync is switched over from one chip to another"
  ([NS] §11.1.21). Quincunx 1.1 writes it on both 5500 chips with no ill effect. It matters for the
  6000's analog pairs (§11).
- **Our kernel's 2X rule:** dot clock > 262 MHz, or htotal > 261 characters ([KMD]
  miniport/vcrmp_hw.c:523-526). So 1600x1200 is 2X (no Quincunx) and modes up to 1280x1024 are 1X
  (INFERENCE from the rule, M).

**FACT (H): the working half-phase setup** ([QX] patch L364-L365, L651-L666, L703-L772, L794):
- step `0x000FFFFF`, because 1.0 does not fit in 0.20;
- start phase `0x40000 + extent/2` in 0.19 (the extent/2 cancels the 2⁻²⁰ drift);
- filter mode 3, H+V scaling;
- the slave's `vidPixelBufThold` copied from the master (48);
- slave registers written **after** the last master video write, because slaves snoop master writes;
- a `vidProcCfg` off/on pulse, a read-back, and a rollback to stock jitter on any mismatch.

### 3.4 Glide's stock jitter tables (3dfx's original patterns)

**FACT (H)** ([GL] incsrc/h3defs.h:573-660, glide3/src/gpci.c:1464-1736, glide3/src/gsst.c:1837-1892):
- **Rows:** 1-3 are the "old" tables. 4-6 are the "correct" 1-2 chip tables, and 10-12 the correct
  4-chip 2x/4x/8x tables. 7-9 are the old 4-chip ones.
- **Row selection:** Glide picks the old row from `h5SliAaLayout` and adds 3 to get the "correct" row
  **only when `FX_GLIDE_AA_SAMPLE` is unset**.
- **What each sample count looks like:**
  - Stock 2x is diagonal ±(¼,¼).
  - Stock 4x is the classic rotated grid (4-rooks): samples (⅛,⅜), (−⅛,−⅜), (⅜,−⅛), (−⅜,⅛).
  - Stock 8x is two concentric rotated squares (only 6 distinct phases per axis).
- **Environment overrides:** chip *c*'s primary offset in row 10/11/12 is
  `FX_GLIDE_AA2_OFFSET_{X,Y}{0,1}` (0 → chips 0,2; 1 → chips 1,3),
  `FX_GLIDE_AA4_OFFSET_{X,Y}c` or `FX_GLIDE_AA8_OFFSET_{X,Y}2c`. The 8x secondary is index 2c+1
  ([GL] gpci.c:1682-1736; `_grAAOffsetValue` uses entries 2c/2c+1, gsst.c:4036-4041). **Every jitter
  table below can be tried today with environment variables, before any code change** (filters
  excepted).
- **Gotcha (FACT for the code, INFERENCE for the effect, M):** setting `FX_GLIDE_AA_SAMPLE` selects
  the **old** rows, whose means sit ½ px off the correct ones. That shifts the AA image half a pixel
  and softens 1:1 HUD text. Select AA with `SSTH3_SLI_AA_CONFIGURATION` only.
- **`FX_GLIDE_AA_CLIP`** (default 1) keeps row 0 and column 0 undrawn in AA ([GL] gsst.c:3150-3154,
  gglide.c:3306-3311). A corner-sampled layer needs it off, as Quincunx 1.1 does ([QX] patch L231).
- **Array size:** `aaXOffset/aaYOffset` are `[15][8]` ([GL] fxglide.h:2107-2108). New rows need the
  arrays grown.

---

## 4. Can the hardware blend alone give a quincunx-like 5-tap filter?

**No.** INFERENCE (H), from §3.2 and §3.3:
1. **Same-pixel equal-weight sums only.** With jitter alone, any 2-chip pattern is a 2-point box. The
   "half-pixel diagonal" pair (0,0)+(−½,−½) is just stock 2x shifted by ¼ px: the same 2 phases per
   axis, and the same edge quality as ±¼.
2. **Neighbour taps need the overlay scaler's bilinear mode.** At phase ½ it outputs the mean of a
   2x2 block of that chip's pixels. For a chip jittered onto the corner, that is exactly the 4
   corners. The 2x2/4x1 dither filters cannot stand in: their thresholds keep them off high-contrast
   edges, and at 32 bpp they do not average at all ([QX] RESULTS_1.1.md#L33).
3. **Unequal weights need duplication.** The quincunx ½ centre weight comes free with two layers
   (one point plus one filtered). For 1/4-1/2-1/4 shapes beyond that, the only route is duplicated
   layers: 4 chips = 4x fill for a 2-sample kernel. That is pointless (§7.3).
4. **A filter adds blur, not positional precision (INFERENCE, H, from geometry).** A half-phase box's
   two taps are exactly 1 px apart, so they share one phase modulo the pixel grid. Edge-position
   resolution comes only from distinct jitter phases (2 for 2 layers, 4 for 4). The filter widens and
   softens the ramp, which hides stair steps. That is why Quincunx looks better than 2x despite equal
   positional precision.

---

## 5. Method used to score modes

Code is in the Appendix; it is a numeric model, not a hardware test.
- **The kernel:** each layer (one chip buffer) gets weight 1/L. A point layer is one tap at its
  sample position. A filtered layer is 4 taps at `s + {0,1}²`, weight ¼ each (H-only or V-only: 2
  taps). The orientation is the one Quincunx 1.1 verified ([QX] patch L96-L118).
- **Edge error:**
  - Coverage of a straight edge as it sweeps across a pixel, for normals at 0-175° (5° steps, plus
    26.6°/63.4°/116.6°/153.4°).
  - **box:** RMS against ideal area coverage, the classical AA target.
  - **soft:** RMS against a Gaussian footprint (σ 0.45 px), which rewards wider "perceptually smooth"
    filters.
- **Texture blur:** the kernel's MTF at 0.25 and 0.5 cycles/px. SSAA blurs textures by exactly this
  kernel. MSAA does not blur them.
- **Phases:** distinct sub-pixel positions along x, y and both diagonals.
- **LOD compensation:**
  - Texture filter modelled as a bilinear tent of width 2^b px.
  - The compensating b is the bias that restores the no-AA texture MTF at 0.25 cycles/px.
  - The aliasing-safe limit is −½·log2(N samples): N samples raise sample density by √N per axis.
  - These are standard sampling arguments (INFERENCE, M). The LOD equation itself is
    `λ' = log2 ρ + lodBias` (https://registry.khronos.org/OpenGL/extensions/EXT/EXT_texture_lod_bias.txt).
- **Searches:**
  - 2-layer: all point/box/H/V combinations on a 1/8-px grid.
  - 4-layer: N-rooks phases {±⅛, ±⅜} with every point/box/H/V and integer-shift assignment, ~684 k
    unique kernels.
  - 8-layer: all 8-rooks permutations on a 1/16-px grid.
- **Corroboration** (INFERENCE that the model is sane, M):
  - The model independently picks **true Quincunx** as the best 2-layer design.
  - It picks **3dfx's stock RGSS** as the best unfiltered 4-layer design.
  - It reproduces AnandTech's "Quincunx beats 4x ordered grid below ~15°" (soft error at a 0-10°
    normal: Quincunx 0.065/0.058, 4x OG 0.088/0.076).

---

## 6. Results: every candidate mode

Computed by the Appendix code (INFERENCE from the model, M for ranking, L for perceptual magnitude):

| mode | samples | taps | edge err box mean/max | edge err soft | phases x/y/d/a | MTF(.25,0) | MTF(.5,0) | MTF(.5,.5) | LOD comp | LOD alias-safe |
|---|---|---|---|---|---|---|---|---|---|---|
| no AA | 1 | 1 | 0.132/0.137 | 0.154 | 1/1/1/1 | 1.000 | 1.000 | 1.000 | 0 | 0 |
| 2x stock (5500 cfg 3, 6000 cfg 6) | 2 | 2 | 0.085/0.121 | 0.100 | 2/2/1/1 | 0.924 | 0.707 | 0.000 | -0.5 | -0.5 |
| **QX sharper** (2 chips) | 2 | 5 | **0.065**/0.085 | 0.068 | 2/2/1/1 | 0.854 | 0.500 | 0.500 | -1.0 | -0.5 |
| **QX smoother** (2 chips) | 2 | 8 | 0.096/0.115 | **0.060** | 2/2/1/1 | 0.653 | 0.000 | 0.000 | n/a | -0.5 |
| QX cross (2 chips; one H-only, one V-only) | 2 | 4 | 0.064/0.099 | 0.058 | 2/2/1/1 | 0.854 | 0.500 | 0.000 | -1.0 | -0.5 |
| QX-H (6000 cfg 6; chips 1,3 H-only) | 2 | 3 | 0.072/0.101 | 0.081 | 2/2/1/1 | 0.854 | 0.500 | 0.500 | -1.0 | -0.5 |
| 4x RGSS stock (6000 cfg 7) | 4 | 4 | 0.049/0.075 | 0.066 | 4/4/3/3 | 0.906 | 0.653 | 0.354 | -0.5 | -1.0 |
| **Q4 sharper** (chip 1 filtered) | 4 | 7 | **0.046**/0.060 | 0.062 | 4/4/3/3 | 0.889 | 0.604 | 0.604 | -0.75 | -1.0 |
| Q4 sharper-HV (chip 1 V-only, chip 3 H-only) | 4 | 6 | 0.046/0.062 | 0.058 | 4/4/3/3 | 0.889 | 0.604 | 0.462 | -0.75 | -1.0 |
| **Q4 smoother** (chips 1,3 filtered) | 4 | 10 | 0.047/**0.058** | **0.047** | 4/4/3/3 | 0.837 | 0.462 | 0.500 | -1.5 | -1.0 |
| 4x OG (GeForce3/4 4x MSAA geometry, reference) | 4 | 4 | 0.045/0.069 | 0.071 | 2/2/2/2 | 0.924 (MSAA: textures unblurred) | 0.707 | - | - | - |
| 8x stock (6000 cfg 8) | 8 | 8 | 0.033/0.049 | 0.065 | 6/6/7/7 | 0.929 | 0.734 | 0.503 | -0.5 | -1.5 |
| 8x 8-rooks (alternative table) | 8 | 8 | **0.029**/0.044 | 0.052 | 8/8/5/5 | 0.902 | 0.641 | 0.352 | -0.5 | -1.5 |

Reading the table (INFERENCE, M):

**2 samples**
- **Sharper is the best 2-sample design for edges.** Error vs box drops from 0.085 to 0.065, about
  half-way to 4x RGSS. The price is texture contrast at Nyquist, 0.71 → 0.50.
- **Smoother** buys the best soft score among 2-sample modes. It kills Nyquist detail entirely and is
  *worse* than stock 2x against the box reference. It suits low-res or 16-bit "film-like" looks, not
  text or HUD.
- **QX cross** beats both on both metrics at sharper's axis MTF. It kills diagonal-Nyquist detail and
  filters both chips (cost like smoother). It is experimental: the V-only scaler is untested.

**4 samples (6000)**
- **Q4 sharper** is the best 4-sample design by the box metric. It is also almost as sharp as RGSS
  (MTF 0.60 vs 0.65), with smoother edges (soft 0.062 vs 0.066) and a more even worst case (max 0.060
  vs 0.075).
- **Q4 smoother** has the smoothest edges of any non-8x mode (soft 0.047), with Quincunx-like texture
  blur (0.46 vs 0.50). It is the natural "smoother", and it beats 2-chip Quincunx on every edge metric.

**8 samples (6000)**
- **8x 8-rooks**: same cost as stock 8x, a better edge (−13 % box, −20 % soft), slightly more texture
  blur.

---

## 7. Concrete sample-offset tables

**Convention.**
- `s` = sample position in screen pixels (y down) relative to the no-AA sample point.
- `v` = Glide jitter **string** (vertex offset) = **−s** for an upper-left origin. For a lower-left
  origin (MesaFX) negate `v_y` for every layer ([QX] patch L240-L253).
- `reg` = the 3.4 field Glide writes = `(v·16 + 8) & 0x7f` ([GL] gpci.c:1335-1336).
- "Filtered" = that chip's overlay scaler in bilinear mode at half phase (§3.3 recipe). A filtered
  layer's taps sit at `s + {0,1}²`.
- Every table was recentred so the kernel centroid sits on the pixel point (1/16-px grid). The
  centring itself must be verified on the 6000 (Open Q1).

### 7.1 Two-chip boards (V5 5500, cfg 3, jitter row 5), as in Quincunx 1.1

| mode | chip | layer | s | v (UL) | reg X/Y | v_y (LL) |
|---|---|---|---|---|---|---|
| stock 2x | 0 | point | (+¼,+¼) | (−¼,−¼) | 0x04/0x04 | +¼ |
| | 1 | point | (−¼,−¼) | (+¼,+¼) | 0x0c/0x0c | −¼ |
| **QX sharper** | 0 (master) | point | (0,0) | (0,0) | 0x08/0x08 | 0 |
| | 1 (slave) | **filtered H+V** | (−½,−½) | (+½,+½) | 0x10/0x10 | −½ (0x00) |
| **QX smoother** | 0 | **filtered** | (−¼,−¼) | (+¼,+¼) | 0x0c/0x0c | −¼ |
| | 1 | **filtered** | (−¾,−¾) | (+¾,+¾) | 0x14/0x14 | −¾ |

Smoother here is recentred. Quincunx 1.1 keeps the master at (0,0) and accepts the ¼-px image shift
([QX] README.md#L31-L33). Taps for sharper: x/y = −½: ¼, 0: ½, +½: ¼. For smoother: −¾, −¼, +¼, +¾ at
¼ each.

### 7.2 V5 6000, 2x (cfg 6, banded SLI, jitter row 10)

**FACT (H): why full Quincunx is not clean here.**
- In cfg 6 every chip stores only its SLI bands. `sliCtrl` renders a line when
  `(y & renderMask) == compareMask`, and memory holds a compressed y'
  ([NS] §8.29; [GL] gsst.c `_grEnableSliCtrl` 4068-4134).
- Chips 1 and 3 fetch only their band's scanlines ([KMD] vcrmp_sli.c:755-779).
- **INFERENCE (M):** at the last line of each band, a vertical bilinear filter on chip 1/3 would blend
  in the first line of that chip's **next** band (2^L·2 lines lower). That puts a ¼-weight wrong line
  at every band boundary (every 16-128 lines).
- A horizontal-only filter never crosses lines: seam-free.
- The cfg 6 merge has a history of "ghost" fixes ([KMD] README.md:104-105, the `SliAAFifoGate` /
  `SliAAFeederLead` arms), so add filters here last.

| mode | chips | layer | s | v (UL) | reg X/Y |
|---|---|---|---|---|---|
| stock 2x | 0,2 | point | (+¼,+¼) | (−¼,−¼) | 0x04/0x04 |
| | 1,3 | point | (−¼,−¼) | (+¼,+¼) | 0x0c/0x0c |
| **QX-H** (experimental) | 0,2 | point | (0,+¼) | (0,−¼) | 0x08/0x04 |
| | 1,3 | **filtered H only** (bit 14 only, mode 3) | (−½,−¼) | (+½,+¼) | 0x10/0x0c |

QX-H kernel: (0,+¼) at ½ and (±½,−¼) at ¼ each. That is a tent in x and stock 2x in y. Its edge error
is 0.072 (stock 0.085), at the same 2x fill.

### 7.3 V5 6000, 4x (cfg 7, no SLI, jitter row 11; chip *c* = `FX_GLIDE_AA4_OFFSET_{X,Y}c`)

| mode | chip | layer | s | v (UL) | reg X/Y | v_y (LL) |
|---|---|---|---|---|---|---|
| stock 4x RGSS | 0 | point | (+⅛,+⅜) | (−⅛,−⅜) | 0x06/0x02 | +⅜ |
| | 1 | point | (−⅛,−⅜) | (+⅛,+⅜) | 0x0a/0x0e | −⅜ |
| | 2 | point | (+⅜,−⅛) | (−⅜,+⅛) | 0x02/0x0a | −⅛ |
| | 3 | point | (−⅜,+⅛) | (+⅜,−⅛) | 0x0e/0x06 | +⅛ |
| **Q4 sharper** | 0 | point | (−¼,0) | (+¼,0) | 0x0c/0x08 | 0 |
| | 1 (feeder → chip 0) | **filtered H+V** | (−½,−½) | (+½,+½) | 0x10/0x10 | −½ |
| | 2 | point | (0,+¼) | (0,−¼) | 0x08/0x04 | +¼ |
| | 3 | point | (+¼,−¼) | (−¼,+¼) | 0x04/0x0c | −¼ |
| **Q4 smoother** | 0 | point | (−⅛,+⅛) | (+⅛,−⅛) | 0x0a/0x06 | +⅛ |
| | 1 (feeder) | **filtered H+V** | (−⅝,−⅝) | (+⅝,+⅝) | 0x12/0x12 | −⅝ |
| | 2 | point | (+⅛,−⅛) | (−⅛,+⅛) | 0x06/0x0a | −⅛ |
| | 3 (feeder → chip 2) | **filtered H+V** | (−⅜,−⅜) | (+⅜,+⅜) | 0x0e/0x0e | −⅜ |

1-D taps:
- Q4 sharper: x and y = −½: ⅛, −¼: ¼, 0: ¼, +¼: ¼, +½: ⅛.
- Q4 smoother: ±⅝: ⅛, ±⅜: ⅛, ±⅛: ¼.

**Why the filters sit on chips 1 and 3 (INFERENCE, M).**
- Chips 1 and 3 are **digital feeders**: their PIPE crosses the AA FIFO into chips 0 and 2
  ([KMD] vcrmp_sli.c:780-796). That is the configuration Quincunx 1.1 proved on the 5500 slave.
- Chips 0 and 2 drive the analog sum. Filtering only one of them could skew its line or pixel timing
  against the other.

**Rejected 4-chip variants:**
- **Q4 soft** (3 filtered): needs a filter on a DAC-driving chip, and the box error is 0.062.
- **Q4 cross** (all H/V): its worst angle is 0.099.
- **"Exact Quincunx ×2"** (2 centre points + 2 corner layers): the kernel equals 2-chip Quincunx at 4x
  fill.

### 7.4 V5 6000, 8x (cfg 8, jitter row 12): an optional jitter-only improvement

Stock: chip c primary/secondary as in [GL] gpci.c:1720-1736 (6 phases per axis). An **8-rooks**
alternative that is balanced on both diagonals (s values; v = −s; X=2c → primary, 2c+1 → secondary):
(−7/16,−3/16), (−5/16,+5/16), (−3/16,−7/16), (−1/16,+1/16), (+1/16,+7/16), (+3/16,−1/16),
(+5/16,−5/16), (+7/16,+3/16). Box error 0.029 (stock 0.033), soft 0.052 (0.065). Texture MTF at
Nyquist is 0.64 (stock 0.73). It needs no filter, so it can be tried with `FX_GLIDE_AA8_OFFSET_*`
today. 8x + bilinear is not proposed: the 2-samples-per-chip mode already fetches desktop+overlay, and
a third stream is the spec's bandwidth limit (§3.3). Glide also disables filters there
("Also turn off all filtering, as it seems to screw up multi-chip configs", [GL] minihwc.c:5047).

---

## 8. Cost

**CPU cost (FACT/INFERENCE, H).**
- Zero per frame: AA is broadcast to all chips, and jitter and filter are programmed once per open
  (§3.1, §3.3).
- Open-time cost: a few dozen register writes plus a read-back.

**Fill cost (FACT, H).**
- The resolve filters add **none**; the base AA mode sets the fill.
- Measured on our 6000 at 1024x768x32:
  - Quake II: no-AA 174.3, 2x 89.8, 4x 51.5 fps.
  - Quake III: 121.6 / 61.7 / 32.9 fps.
  - Forced FXT1 recovers +19-35 % under AA ([EV] forcefxt1/README.md:27-35).

**Video-bandwidth cost: the one real price of a filter.**
- FACT (H): the filter reads a second line ([QX] RESULTS_1.1.md#L19-L27).
- INFERENCE (M): per filtered chip that is W·H·Bpp·refresh extra. At 1024x768x32@75 Hz it is
  ≈ 236 MB/s, about 9 % of a 128-bit/166 MHz chip's ≈ 2.66 GB/s. At 16 bpp it is ≈ 4 %.
- Measured on a 5500 (Quake III 1024x768x32): sharper −3.5 %, smoother −10 % (the master also
  fetched the desktop surface underneath); 16 bpp: 0 % ([QX] RESULTS_1.1.md#L6-L17,
  patch L576-L582).
- Estimate for the 6000 Q4 modes: **−2 to −4 % vs stock 4x at 32 bpp, ~0 at 16 bpp.** Each chip has
  its own memory, so the losses do not add across chips. To keep it there, make sure no chip fetches
  a desktop surface during 1-sample-per-chip AA (INFERENCE, M-L; to be measured).

**Memory cost (INFERENCE, H).**
- The filters add none (scan-out only).
- 4x itself, at 1024x768x32 with 32-bit Z+stencil, needs ≈ 9.4 MB per chip (2 colour + 1 depth,
  full frame). No-AA SLI needs ≈ 2.4 MB per chip. So 4x leaves ~7 MB less texture space per 64 MB
  chip.

**LOD-bias cost (FACT, H).**
- ReinventFX on a 5500 at 16-bit: −1 → −9 %, −2 → −20 % ([RFX] p.8).
- Ours at −0.5, no AA, 6000 at 1024x768x32: Quake III 94.0 vs 97.5 (−3.6 %), RtCW 52.5 vs 63.6
  (−17.5 %) ([ICD] fxsetup.c:937-945).
- INFERENCE (M): under AA the card is more texture-bandwidth bound (FXT1 helps more there), so LOD
  bias costs more under AA. Pair it with FXT1.

---

## 9. LOD bias: what compensates

**Hardware and interface (FACT, H).**
- tLOD has a 6-bit `lodbias` field (signed 4.2: −8 … +7.75, 0.25 steps). `grTexLodBiasValue` converts
  in quarter steps and adds `FX_GLIDE_LOD_BIAS` (an integer, in **quarter** units)
  ([GL] gtex.c:2439-2460; ditex.c:1690-1701; incsrc/h3defs.h:719-720).
- 3dfx's own Tools spec asked for −2 … +2 in 0.25 steps ([MRD] §4.1.2.1).
- Our ICD calls `grTexLodBiasValue` only when `FX_LOD_BIAS` is non-zero or the app sets
  `GL_TEXTURE_LOD_BIAS_EXT` ([ICD] fxsetup.c:947-955, fxddtex.c:281-289). An AA bias therefore has to
  be injected:
  - either in Glide (r10's proposal): initialise the tLOD shadow's bias at open, and add it inside
    `grTexLodBiasValue`;
  - or in the ICD's texture setup.

**Model and recommendation (INFERENCE, M).** The bias that would restore no-AA texture contrast (§6
"LOD comp") is more negative than the aliasing-safe limit for Quincunx modes. So the default should
be the safe value, with sharper as a user choice:

| mode | auto default | user range offered | note |
|---|---|---|---|
| 2x / QX-H | −0.5 | 0 … −1.0 | |
| QX sharper | −0.5 | 0 … −1.0 | −1.0 restores contrast, but shimmers with only 2 samples |
| QX smoother | −0.5 | 0 … −1.0 (−2 only "expert") | not fully compensable; ReinventFX's −2 costs 20 % |
| 4x RGSS | −0.5 | 0 … −1.0 | |
| Q4 sharper | −0.75 | 0 … −1.0 | |
| Q4 smoother | −1.0 | 0 … −1.25 | |
| 8x (stock / 8-rooks) | −0.5 | 0 … −1.5 | |

---

## 10. DOOM 3 specifics

- **Bottleneck (FACT, H).** CPU-bound: 12.7 / 12.4 / 10.7 fps at 640/800/1024. Our ICD's software T&L
  is 42.7 % of the profile, DOOM3.exe 29.3 %, our Glide 15.7 % ([EV] doom3/README.md:30-33,47-62). AA
  adds **no** CPU work (§8).
- **Fill headroom (INFERENCE, L-M; must be measured).**
  - Assume one VSA-100 sustains ≈ 170-330 Mpix/s across DOOM 3's mixed passes (2 px/clk single
    texture, 1 px/clk dual).
  - Then 4x (each chip draws every pixel) at 12.7 fps leaves ≈ 13-26 Mpix per chip per frame, or
    ≈ 45-85 full-screen layers at 640x480. At 1024x768 and 10.7 fps it leaves ≈ 16-31 Mpix, or
    ≈ 20-39 layers.
  - DOOM 3's depth complexity, shadow-volume stencil passes included, is typically ~10-30.
  - So expect **4x and the Q4 modes to be close to free at 640x480-800x600, and borderline at
    1024x768**. The pixel counters cannot measure DOOM 3: they wrap at 12 fps and do not count stencil
    ([EV] reinventfx/README.md:113-115). Measure fps with `v56k_aa_round.py` instead.
- **Stencil shadows under AA (INFERENCE, H).** Each T-buffer sample is a full render with its own depth
  and stencil buffer on its chip (§3.2). So shadow volumes resolve per sample, and alpha-tested
  surfaces (grates) are antialiased. GeForce3/4 MSAA leaves alpha-test edges aliased.
- **Framebuffer reads (FACT, H).**
  - DOOM 3 calls `grLfbReadRegionOrigin` (1.9 % of the profile; [EV] doom3/README.md:60).
  - Our Glide refuses a READ lock in multi-chip AA unless `RETRO_GLIDE_AA_LFB_READ=1`
    ([GL] glfb.c:350-361,1355-1361).
  - 4x/8x reads return only the master's sample ([KMD] vcrmp_sli.c:1055-1064; [EV]
    reinventfx/README.md:46).
  - DOOM3.exe 1.3 carries `r_skipCopyTexture` ("do all rendering, but don't actually
    copyTexSubImage2D") and `r_multiSamples` (`strings`,
    `/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe`).
  - For AA runs, test `r_skipCopyTexture 1` against the opt-in. `r_multiSamples` is moot: the AA is
    forced by the driver configuration.
- **Recommended DOOM 3 AA defaults (INFERENCE, M-L).**
  - 640x480-800x600: **cfg 7 + Q4 sharper** (auto LOD −0.75, forced FXT1).
  - 1024x768: cfg 6 stock 2x, or QX-H once proven.
  - 32 bpp is needed for 8-bit stencil, so the 16-bit "free filter" case does not apply.

---

## 11. Quality against a real DX8-class card

| | GeForce3/4 Ti Quincunx (MSAA) | GeForce3/4 Ti 4x (MSAA, ordered grid) | ours QX sharper (5500) | ours Q4 sharper / smoother (6000) |
|---|---|---|---|---|
| geometry edges (box err) | 0.065 (same kernel) | 0.045 | 0.065 | 0.046 / 0.047 |
| soft edge err | 0.068 | 0.071 | 0.068 | 0.062 / 0.047 |
| sub-pixel phases x/y | 2/2 | 2/2 | 2/2 | 4/4 |
| texture blur | asymmetric 5/8 + 3×1/8 discrete kernel (MTF 0.79 axis, 0.56/0.75 diagonals at 0.25 cycles/px) | none (MSAA) | symmetric (0.85; 0.75/0.75) | 0.89 / 0.84 |
| texture antialiasing (shimmer) | none: 1 texture sample per pixel (HRAA p.2) | none | 2 samples | 4 samples |
| alpha-test edges | aliased | aliased | antialiased | antialiased |
| fill cost | ~1x shading, 2x storage (HRAA Fig. 2) | ~1x shading | 2x fill | 4x fill |

Sources: the GeForce numbers are computed from the published kernels (HRAA brief; Chalmers slides).
Ours are from §6. Shading costs are FACT (HRAA p.2); the rest is INFERENCE (M).

Verdict (INFERENCE, M):
- **Edges:** our Q4 modes match a GeForce4's 4x MSAA and beat its Quincunx.
- **Textures:** supersampling makes ours better (less shimmer, antialiased alpha-test).
- **Cost:** we pay 4x fill where the GeForce pays ~1x. On this CPU-bound box that fill is the cheaper
  resource.

---

## 12. How to expose it

### 12.1 Glide (owner of jitter, and in the first stage of the scaler too)

- **Keys.**
  - Keep `SSTH3_SLI_AA_CONFIGURATION` as the sample-count selector.
  - Add a **separate** key, `FX_GLIDE_AA_FILTER` (r10's proposed name): absent = stock box,
    `qx_sharp`, `qx_smooth`, plus experimental `qx_cross` (2 chips) and `qx_h` (6000 cfg 6).
  - On 2 chips `qx_*` means §7.1. On 4 chips at cfg 7 it means Q4 sharper/smoother (§7.3).
  - Why separate: our ICD maps only cfg 6/7/8 on 4 chips (3/4 on 2 chips) and treats anything else
    as SLI without AA ([ICD] fxapi.c:600-640). Quincunx 1.1's values 10/11 would therefore make the
    ICD and Glide disagree, unless fxapi.c learns them. Accept 10/11 only as aliases, after the ICD
    is updated.
  - Read the key with `hwcGetenv` (environment → HKCU → HKLM glide key), like every Glide key.
- **Jitter.** Grow `aaXOffset/aaYOffset` ([GL] fxglide.h:2107) and add the §7 rows. Or swap the
  active row at open and restore it at close, as Quincunx 1.1 does with `_grQuincunxSetup` /
  `_grQuincunxRestoreJitter` ([QX] patch L119-L279). Flip Y for a lower-left origin. Turn `aaClip`
  off for filter modes.
- **Scaler.** Port `hwcQuincunxApply` / `hwcQuincunxRestore` ([QX] patch L323-L782) and generalise it
  to chips 1..3:
  - `HWC_IO_STORE_SLAVE` already reaches every slave's IO base ([GL] minihwc.c:2270-2289);
  - write after the master's last video write;
  - refuse in 2X mode, with a non-full-screen overlay, or if the formats differ;
  - read back, and roll the jitter back on failure;
  - restore in `hwcRestoreVideo`.
  - Put the per-board decision in a pure function next to `h5SliAaLayout` (e.g.
    `h5AaFilterLayout(chips, samples, sli, filter) → per-chip {kind, s}`), with a native test in the
    style of `test_h5_sliaa_tuple.c`.
- **LOD.** `FX_GLIDE_AA_LOD_BIAS` = `auto` (the §9 table) or a number. Apply it in the tLOD shadow at
  open and inside `grTexLodBiasValue`, only while `grPixelSample > 1`.

### 12.2 vcr-kmd (later stage, or instead)

The kernel already programs every chip's SLI/AA video registers, keeps flight-recorder phases, owns
the `Diag\SliAA` kill switch and restores on `VcrSliOff` ([KMD] vcrmp_sli.c, include/vcr_sli.h:560-640).
- Moving the scaler there means the restore cannot be skipped by a crashed Glide client. Today's
  kernel restore covers the SLI registers, not a slave's overlay scaler (INFERENCE, M).
- The request needs one more field, or a Diag value read at each `SLI_AA_REQUEST` like `SliAA`.
- A `Diag\AaFilter=0` kill switch belongs with it.
- Note the kernel sets slave `vidPixelBufThold` to the vendor value 0x10410
  ([KMD] vcrmp_sli.c:614-618, include/vcr_sli.h:377). Quincunx 1.1 needed 48 on the filtered slave,
  so this is a deliberate change to A/B.

### 12.3 ICD

- Nothing is needed for the filters.
- For the LOD bias, either nothing (Glide-side) or a hook in fxsetup.c's bias block ([ICD]
  fxsetup.c:937-1000).

### 12.4 3dfx Control Panel ([CTL])

- **AA & SLI tab, a new "Anti-aliasing resolve" row (r10 R8).** Choices: "Standard (3dfx box)",
  "Quincunx - sharper edges", "Quincunx - smoother edges".
  - Enabled only when the chosen cfg supports it: 2-chip cfg 3, or 6000 cfg 7. cfg 6 gets "Quincunx -
    horizontal (experimental)".
  - Inherit the AA confirmation rules ("NO preset selects an anti-aliasing mode", [CTL]
    ctl_logic.h:763-765).
  - Help text states "+0 fill, −2-4 % at 32-bit, 0 at 16-bit; screenshots do not show it".
- **"Texture sharpness under AA" row (r10 R9).** Auto (per mode, default) / 0 / −0.25 … −1.0 / −1.5 /
  −2.0 (expert). The 0.25 steps mirror 3dfx's own spec ([MRD] §4.1.2.1).
- **Stale labels found while researching (FACT, H):**
  1. The OpenGL "Texture sharpness" row labels "Sharp - a -0.5 bias (default)" as the absent value
     ([CTL] ctl_logic.h:229-234). Since ICD 0.1.86 absent means **no** bias ([ICD] fxsetup.c:937-955).
     r10 D1 makes the same finding.
  2. The 4-chip AA evidence strings describe cfg 6 as "a ghost / double image", cfg 7 as "FROZE THE
     WHOLE PC" and cfg 8 as "never run" ([CTL] ctl_logic.h:586-603). They predate the 2026-09-30 AA
     fix: "in-game AA works ... 2x/4x/8x in Quake II ..." (repo `CLAUDE.md:332` in the v5-hw1214
     worktree) and the 2026-12-15 AA measurements ([EV] forcefxt1/README.md:27-35).
- **Allowed Diag names.** If the kernel route is taken, add the new Diag name to `ctl_diag_name_ok`
  ([CTL] ctl_logic.h:176-185).

### 12.5 Verifying it, and why screenshots will not

- **Screenshots cannot verify the filter (INFERENCE, H).** It runs in the video pipeline at scan-out.
  Engine screenshots read the framebuffer: 4x/8x return the master's sample only, and the AA LFB path
  does no neighbour filtering. This is the same reason 3dfx's "22-bit" 16-bit post-filter never
  appears in screenshots (https://www.beyond3d.com/content/articles/57/2).
- **Test procedure on .124**, under the AA rules: one AA setting per clean `safe-reboot.py` boot,
  `Diag\SliAA` armed for that round only, run through `scripts/benchmarks/v56k_aa_round.py`
  (`CLAUDE.md:332`).
  1. **Sample-position probe.** Sweep a strip edge in 1/16-px steps per chip, like Quincunx 1.1's
     probes D/E and qxpattern key 0/6 ([QX] tools/qxpattern.c header; results/*.txt). This confirms
     the jitter convention on the 6000.
  2. **Filter direction and centring.** Run qxpattern's colour test (key `c`) and the single-pixel
     impulse test (key 5).
  3. **Image check.** Either photograph the CRT, or build a **"virtual screenshot"**: read each
     chip's own framebuffer through its BAR, then apply the §7 kernel offline.
  4. **fps.** Quake III / Quake II at 1024x768x32 and x16: cfg 7 with filter absent / qx_sharp /
     qx_smooth. Then doom3v5 at 640/800/1024: cfg 5 / 6 / 7 / 7+qx_sharp.

---

## 13. Risks and open questions

1. **Jitter convention on the 6000.** It is measured on a 5500 only ([QX]). Glide adds +0.5 px in
   the register (§3.1), so whether the correct rows are truly centred must be re-measured per chip
   (probe, §12.5).
2. **Filtered feeder chips in the 6000's analog-summed 4x.** Never tried. Also untested:
   - whether filter latency needs a different `cfgSliAAMisc` vsync offset ("feeder lead", [KMD]
     vcrmp_sli.c:1024-1043);
   - whether the slave threshold 0x10410 starves the filtered fetch (Quincunx 1.1 needed 48; 56
     corrupted).
3. **`vidOverlayDudx` in enhanced video** changes meaning to the hsync switch-over ([NS] §11.1.21).
   That is harmless on the 5500, but untested on the 6000's DAC-driving chips. This is why the tables
   filter only chips 1/3.
4. **Edge artifacts.** The filtered chip reads one line beyond the bottom (faint bottom line), and
   the top/left edges take ¼ background ([QX] README.md#L154-L160). The fix is overscan, i.e. render
   one extra row and column: −0.3 fps on the 5500 ([QX] RESULTS_1.1.md#L45-L47).
5. **16 bpp.** A chip's 2-bit filter mode is either dither-subtract (01/10) or bilinear (11). In 16 bpp
   the unfiltered chips should keep their dither filter, and the filtered chip's 2x2 bilinear also
   averages away most of a 2x2 dither (INFERENCE, M). Quincunx 1.1 lists this as untested
   ([QX] ROADMAP_1.2.md#L6-L8). DOOM 3 is 32 bpp, so it does not care.
6. **2X video mode** (≥ 1600x1200 here) has no bilinear. Filter modes must fall back loudly.
7. **DOOM 3 framebuffer reads under AA** (§10). Untested in either direction.
8. **The model is not perceptual truth.** The rankings are robust across the two references. The
   magnitudes ("half-way to 4x") need photographic confirmation.
9. **8x + filter**, and the V-only scaler (QX cross, Q4 sharper-HV), are untested on any board.

---

## Appendix: scoring code (reproducible; Python 3 + numpy)

```python
import math, numpy as np
def layer_taps(kind, sx, sy, L):              # one chip buffer; weight 1/L
    if kind == 'P': return [(sx, sy, 1/L)]
    if kind == 'B': return [(sx+dx, sy+dy, .25/L) for dx in (0,1) for dy in (0,1)]   # half-phase bilinear H+V
    if kind == 'H': return [(sx+dx, sy, .5/L) for dx in (0,1)]
    if kind == 'V': return [(sx, sy+dy, .5/L) for dy in (0,1)]
def kernel(mode):                              # mode = [(kind, sx, sy), ...], s in screen px
    t = [tp for k,x,y in mode for tp in layer_taps(k,x,y,len(mode))]
    cx = sum(x*w for x,y,w in t); cy = sum(y*w for x,y,w in t)
    return [(x-cx, y-cy, w) for x,y,w in t]
def mtf(t,u,v):
    re = sum(w*math.cos(2*math.pi*(u*x+v*y)) for x,y,w in t)
    im = sum(w*math.sin(2*math.pi*(u*x+v*y)) for x,y,w in t); return math.hypot(re,im)
ANG = np.array(sorted(set(list(np.arange(0,180,5.)) + [26.565,63.435,116.565,153.435])))
D = np.linspace(-2.2, 2.2, 177)
g = (np.arange(120)+.5)/120-.5; PX,PY = np.meshgrid(g,g)                 # pixel box
gs = (np.arange(150)+.5)/150*3-1.5; SX,SY = np.meshgrid(gs,gs)
SW = np.exp(-(SX**2+SY**2)/(2*.45**2)); SW /= SW.sum()                    # soft reference
NRM = np.array([(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in ANG])
AREA = np.array([[(PX*n[0]+PY*n[1] < d).mean() for d in D] for n in NRM])
SOFT = np.array([[SW[SX*n[0]+SY*n[1] < d].sum() for d in D] for n in NRM])
def scores(t):
    xy = np.array([(x,y) for x,y,w in t]); w = np.array([w for x,y,w in t])
    cov = ((NRM@xy.T)[:,:,None] < D[None,None,:]).astype(float)
    cov = (cov*w[None,:,None]).sum(axis=1)
    eb = np.sqrt(((cov-AREA)**2).mean(axis=1)); es = np.sqrt(((cov-SOFT)**2).mean(axis=1))
    return eb.mean(), eb.max(), es.mean()
# e.g. Quincunx sharper: scores(kernel([('P',0,0),('B',-.5,-.5)])) -> (0.0649, 0.0854, 0.0684)
#      Q4 sharper:       scores(kernel([('P',-.25,0),('B',-.5,-.5),('P',0,.25),('P',.25,-.25)]))
```

LOD model: the compensating bias b is the least-negative quarter step with
`sinc²(0.25·2^b) ≥ sinc²(0.25) / min(MTF(.25,0), MTF(0,.25))`, or "n/a" when the right side exceeds 1.
The aliasing-safe limit is `−½·log2(N)`.
