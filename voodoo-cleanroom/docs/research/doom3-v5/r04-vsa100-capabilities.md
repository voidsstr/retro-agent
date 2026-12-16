# R04 - What the VSA-100 (Napalm) can do for a DOOM 3 emulation

Research report for the DOOM 3 on Voodoo 5 6000 work: implementing what DOOM 3 needs, and what the
ReinventFX article claims, on this hardware and CPU, with the CPU/GPU balance stated for each technique.

- Board: Voodoo 5 6000, 4 x VSA-100, 2 TMUs per chip, 4-chip SLI and 2x/4x/8x AA, driven by our own
  stack (vcr-kmd, our h5 Glide 3, our MesaFX 6.2.2 ICD with software T&L).
- CPU: Athlon XP 2400+ (2004 MHz, SSE1 + 3DNow!/3DNow!+, no SSE2), 255 MB RAM, Windows XP SP3.
- Research only. Nothing was run on the box and no repository was changed except this file.

## 0. Method, sources and conventions

Every load-bearing claim carries a source and a confidence tag:
- **FACT** means a document or source code says it. The tag gives where.
- **INFERENCE** means it is my reasoning from facts. It is unverified on silicon unless it says otherwise.
- Confidence is **H** (high), **M** (medium) or **L** (low).

| tag | source | where |
|---|---|---|
| [NS] | 3dfx, *Napalm High Performance Graphics Engine*, spec **rev 1.13, 6 Oct 1999** (424 pp., "3dfx Confidential") | http://www.bitsavers.org/components/3dfx/Voodoo45_Napalm_Spec_r1.13_199910.pdf (fetched from the mirror https://ftpmirror.your.org/pub/misc/bitsavers/components/3dfx/). Cited by section number. The table-of-contents page numbers and the printed footers differ by about 2. |
| [ND] | 3dfx, *Napalm* **Data Book rev 1.12, 29 Mar 2000** | same directory, `Voodoo45_Napalm_Databook_r1.12_200003.pdf`, §2.2 |
| [VSA] | 3dfx, *VSA-100* presentation (PDF dated 14 Nov 1999) | `3dfx-vsa100-presentation.zip` from the falconfly.3dfx.pl mirror, via https://web.archive.org/web/2021/http://falconfly.3dfx.pl/downloads/3dfx-vsa100-presentation.zip |
| [TBUF] | 3dfx, *White Paper on T-Buffer* | `3dfx-tbuffer-whitepaper.zip`, same mirror |
| [G3X] | our h5 Glide 3 (3dfx GPL release fork), local clone **e767d89** | `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/...` |
| [MFX] | our MesaFX 6.2.2 ICD fork, local clone **a82c7e1** (ICD 0.1.92) | `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl/src/mesa/...` |
| [TDFX] | Mesa's old **tdfx DRI driver** (Voodoo 3/4/5), tag `mesa_6_5_3`, commit 02e958a1e448bc5928fe668d302fc431aac97555 | https://gitlab.freedesktop.org/mesa/mesa/-/tree/mesa_6_5_3/src/mesa/drivers/dri/tdfx |
| [D3] | id Software DOOM 3 GPL source, commit a9c49da5afb18201d31e3f0a429a037e56ce2b9a | https://github.com/id-Software/DOOM-3/tree/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer |
| [D3EXE] | `strings` over the staged retail **DOOM3.exe 1.3** (`version.inf` ExtVersion=1.3), read-only share | `/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe` |
| [RFX] | HotHardware, "3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3" (2026-11-25), PDF printout | `/home/voidsstr/Desktop/3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3.pdf`, by page |
| [EV] | our measurements | `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/...` |

There is no public Glide 3.10 reference manual for the Napalm `...Ext` calls. The Glide 3.0 manual
(bitsavers) predates them, and the falconfly copy of the Glide 3.10 SDK (`glide310.tar.gz`) was
rate-limited by the Wayback Machine. So the semantics of the extensions below come from the register
spec [NS] and from 3dfx's own Glide source [G3X], which turns each argument into register bits.

---

## 1. Executive summary

1. **The combine units are general but per-channel only.** (FACT, H: [NS] §8.20 and §8.76 datapath
   diagrams; [G3X] `gglide.c:4815-5290`, `gtex.c:1497-2290`.)
   - Every one of the 4 x 2 + 2 units (2 TMUs x {RGB, A} + FBI {RGB, A}) computes
     `out = INV(clamp255(((f(A) + g(B)) x C' + D') << shift))`, with:
     - `f, g` in {0, x, -x, 1-x, x-0.5};
     - `C' = C` or `1-C`;
     - `D' = D` or `1-D`;
     - `shift` in {0, 1, 2};
     - 8-bit inputs, a signed 10-bit sum and an unsigned 9-bit multiplier.
   - The three RGB units of a stage are identical and run in lockstep.
   - **Nothing adds R+G+B.** The only cross-channel paths in hardware are:
     - the palette and NCC lookups, which are a function of the texel only;
     - alpha broadcast into RGB in the colour combine unit;
     - multipass blending into the framebuffer.
   - **That is why there is no DOT3.** It is also why `GL_ARB_texture_env_dot3` can only be emulated.
2. **Our ICD under-uses the combiners.** The hardware does `ADD_SIGNED` (x-0.5), `SUBTRACT` (-x),
   `MODULATE2X`/`4X` (shift) and `INTERPOLATE`.
   - Our MesaFX Napalm `GL_COMBINE` path implements only REPLACE, MODULATE, ADD and an INTERPOLATE it
     marks as wrong in one case. It is commented `XXX todo - INCOMPLETE!!!` ([MFX]
     `drivers/glide/fxsetup.h:379-500`).
   - Mesa's tdfx DRI driver already mapped ADD_SIGNED ([TDFX] `tdfx_texstate.c:494-547`).
   - (FACT, H)
3. **Paletted textures are the VSA-100's most powerful "shader" input.** (FACT, H: [NS] §8.76 tformat
   5/6/14, §8.82; [G3X] `gtexdl.c:404-600`.)
   - Formats: P8 to RGB888, P8 to ARGB6666, and AP88 (8-bit alpha plus an 8-bit index).
   - Bilinear filtering is applied **after** the lookup.
   - Hardware has one 256-entry palette per TMU. Glide broadcasts to both TMUs unless built with
     `GLIDE_POINTCAST_PALETTE`.
   - A full download is 256 register writes: 32 packets x 9 dwords = **1,152 FIFO bytes**.
   - Paletted textures turn 2-pixel-per-clock mode off in our Glide ([G3X] `distate.c:1565-1576`).
4. **DOOM 3 already ships the palette half of a DOT3 emulation.** (FACT, H: [D3]
   `Image_init.cpp:54, 1297-1390`, `Image_load.cpp:110-170, 273-275`; [D3EXE] has
   `GL_EXT_shared_texture_palette` and `glColorTableEXT`.)
   - With `image_useNormalCompression 1` and `GL_EXT_shared_texture_palette` present, it stores every
     normal map as an 8-bit index into **one fixed, shared 256-entry normal palette** (16 x 16 separable
     x/y quantisation; z = sqrt(1-x^2-y^2); index 255 = null normal).
   - Our ICD advertises `GL_EXT_shared_texture_palette` ([MFX] `fxdd.c:1938-1941`).
   - **INFERENCE, M:** replacing that palette per draw with `clamp(N_i . L)` turns every bump map into a
     single-texture, one-pass, per-texel N.L. The cost per draw is about 256 dot products plus about
     1.2 KB of FIFO (about 5-13 us). It is exact only where the tangent-space L is constant across the
     draw (§11).
5. **Per-TMU projective texturing (its own W/q per TMU) is a per-pixel divider.** (FACT, H: [NS] §8.68-8.73
   s/w, t/w and W registers for TMU0 and TMU1, §8.76 `tclampw`; [G3X] `glide.h:425-427` GR_PARAM_Q0/Q1.)
   - **INFERENCE, M:** with `(s, t, q) = (Lx, Ly, Lz)` a 2D texture lookup reads `f(Lx/Lz, Ly/Lz)`.
   - That gives one cube-map face, or a per-pixel **normalised** flat N.L (`Lz/|L| = 1/sqrt(1+u^2+v^2)`),
     in one TMU stage.
   - It is the VSA-100's only per-pixel normalisation. Faces are chosen per triangle on the CPU.
   - It is also the only per-pixel interpolation of a vector that is **perspective-correct**. Iterated
     RGBA is affine in screen space (FACT, H: [NS] §3.3 describes RGBA as Gouraud iterators; only S/W,
     T/W and 1/W are perspective-corrected).
6. **Stencil is real but one-sided.** (FACT, H: [NS] §8.27, §8.28; [G3X] `g3ext.h:101-109`.)
   - 8 bits, **32 bpp mode only**, with the full GL op set including INCR/DECR **wrap**.
   - There is no per-face state.
   - DOOM 3 1.3 uses `GL_EXT_stencil_two_side` or `GL_ATI_separate_stencil` when present
     (`r_useTwoSidedStencil`, "Using two sided stencil": [D3EXE]; [D3] `RenderSystem_init.cpp:69, 449-455`).
   - **INFERENCE, H:** with wrap ops the per-pixel stencil result is independent of draw order.
     Splitting one shadow-volume draw into a front-facing bucket and a back-facing bucket, with one
     `stencilOp` write between them, is therefore an **exact** two-sided stencil with no extra
     geometry. Mesa's triangle template already computes `facing` when polygon offset is on, and DOOM 3
     draws shadows with polygon offset ([MFX] `tnl_dd/t_dd_tritmp.h:127-137`; [D3] `draw_common.cpp:1204-1205`).
   - Exposing `GL_EXT_stencil_two_side` makes DOOM 3 send each shadow volume **once instead of twice**,
     which halves the shadow-volume T&L on our CPU-bound ICD. Mesa core already has the API
     ([MFX] `main/stencil.c:248-261`, `main/extensions.c:108`).
7. **DOOM 3's polygon offsets are constant-only** (`r_offsetfactor 0`, `r_shadowPolygonFactor 0`:
   [D3] `RenderSystem_init.cpp:130-133`).
   - The VSA-100's z-bias is exactly a constant: `fbzMode[16]` plus `zaColor[23:0]` in 32 bpp ([NS] §8.25, §8.36).
   - **INFERENCE, H:** when `OffsetFactor == 0` the ICD can use `grDepthBiasLevel` and skip the
     per-triangle offset math, which is 2.3 % of the frame ([EV] `perf_1215/doom3/README.md`).
8. **Texture formats and limits.** (FACT, H: [NS] §3.6, §8.76, §8.77; [ND] §2.2.1; [G3X] `diget.c:534-548`;
   [MFX] `fxddtex.c:1210-1218` maps glCompressedTexImage DXTn to the Glide DXT formats.)
   - 14 formats, including **32-bit ARGB8888**, **FXT1** and **hardware DXT1, DXT2/3 and DXT4/5 decode**.
   - Up to **2048 x 2048**, aspect up to **8:1**, no non-power-of-two, no border colour (clamp is to
     the edge), mirror per axis, LOD bias **[-8, +7.75] in 0.25 steps**.
   - Single-pass trilinear uses both TMUs.
   - DOOM 3's `pak001.pk4` holds **8,116** precompressed DDS files: DXT1, DXT3 and RXGB (= DXT5)
     ([D3EXE] directory listing, §6). The hardware can take them as-is.
9. **What is not on the chip.** No hierarchical or early Z, no occlusion culling, no cube maps, no
   DOT3/EMBM, no dependent reads, no vertex T&L, no two-sided stencil, no depth bounds, no per-face
   state, no min/max blend, and no slope-scaled bias.
   - FACT, H: [NS] §3.2.3 pipeline, §8.23 blend list, §8.25.
   - Also FACT, H: ReinventFX's own 3DMark2001 screen reads "DOT3 Bump Mapping N/A" and "Environment
     Bump Mapping N/A" ([RFX] p.7), and iXBT's V5 5500 table has "-" for both
     (https://www.ixbt.com/video/0601i-video-voodoo5.html).
   - The marketing line "single-cycle bump mapping" ([VSA] slide "Image Quality Features"; [ND] §2.2.2)
     can only be emboss (texel subtract). That is INFERENCE, M.
10. **What the chip has that the ICD barely uses:**
    - render-to-texture (`grTextureBufferExt`; [G3X] `gtex.c:3494-3591`);
    - textures that point at **tiled** memory (`texBaseAddr[0]`, tile stride `[31:25]`; [NS] §8.79);
    - guard-band clipping (`renderMode[21]` plus clip rectangle 1 over a [-4k, 4k] space, **on by
      default in Glide**, `FX_GLIDE_GBC`; [G3X] `gsst.c:4177-4178`, `gpci.c:1872`), while MesaFX
      still clips every triangle against the frustum;
    - hardware pixel counters, which give occlusion queries ([NS] §8.47-8.52; [TDFX] `tdfx_dd.c:111-155`);
    - compare-to-constant depth (`fbzMode[20]`);
    - a second constant colour per TMU (chromaKey vs chromaRange; [G3X] `gtex.c:2343-2370` admits it
      sets both to one value);
    - iterated Z and W as an alpha source ([NS] §8.20 bits 6:5).
11. **AA is a box filter on the video side.** (FACT, H: [NS] §8.30, §16.26, §16.29; [G3X]
    `gsst.c:4016-4060`, `gpci.c:1462-1700`, `minihwc/dos_mode.c:1140-1235`.)
    - Each chip renders a primary and an optional secondary sample. Every triangle command is repeated
      with a per-buffer XY offset in signed 3.4 format, so +/-4 px in 1/16 px steps.
    - The video units **sum** the samples, across chips over the digital AA bus, and divide by 2, 4 or 8.
    - All offsets are **environment-settable** (`FX_GLIDE_AA{2,4,8}_OFFSET_{X,Y}n`), and a temporal
      toggle exists (`FX_GLIDE_TAA_TOGGLE_KEY`).
    - The resolve has no cross-pixel taps. The only cross-pixel filter is the 16-bit video post-filter
      (2x2 box or 4x1 tap with `vidMaxRgbDelta` thresholds; [NS] §11.1.2-11.1.3).
    - **INFERENCE, L-M:** ReinventFX's "Quincunx Sharper/Smoother" are most likely sample patterns plus
      that 16-bit filter plus negative LOD bias. They were shown at 16 bpp. They cannot apply to
      DOOM 3, which needs 32 bpp for stencil.
12. **The balance on this box, from our measurements.**
    - 4-chip fill is **1.12 Gpix/s** ([EV] `perf_1205/reports/perf.md:148-149`), while DOOM 3 runs at
      12.7 fps **CPU-bound**, with our ICD's software T&L at 42.7 % ([EV] `perf_1215/doom3/README.md`).
    - Spend GPU passes and fill to save CPU **only where the extra pass does not re-run T&L**.
    - The cheapest wins are **CPU-side elimination** using hardware features:
      - two-sided stencil by facing buckets;
      - constant z-bias;
      - guard band;
      - hardware DXT and FXT1.
    - Then **one-pass palette lighting** (CPU per draw, not per vertex or texel).
    - Exact multipass DOT3 and CPU per-texel "shader" baking are the wrong balance on a 2 GHz
      single-core CPU (INFERENCE, M; costs in §11).

---

## 2. Chip and board facts that set the cost models

| fact | value | source | conf |
|---|---|---|---|
| core clock (measured on .124) | 166.8 MHz | [EV] `perf_1205/reports/perf.md:562` ("px/clk x 166.8") | H |
| pipes per chip | 2 pixels/clock single-textured, or 2 textures/clock for 1 pixel | [ND] §2.2.2; [NS] §3.6 ("2 pixel-per-clock rendering for single textured triangles"), §8.21 bit 29 | H |
| measured fill, 1 chip, 2PPC, 1024x768 | 330.2 / 315.8 Mpix/s flat / blended (1.98 / 1.89 px/clk) | [EV] `perf.md:148` | H |
| measured fill, 4 chips SLI | 1124.6 Mpix/s (x3.41) | [EV] `perf.md:149` | H |
| Glide texture + Z at 1 px/clk | 0.851 px/clk | [EV] `perf.md:35` | H |
| triangle setup | full floating-point setup in hardware; **7 clocks, or 16 with subpixel correction** | [NS] §8.20 note on fbzColorPath bit 26 | H |
| Glide enables subpixel correction | yes, `SST_PARMADJUST` by default | [G3X] `gsst.c:901`, `gglide.c:3460` | H |
| setup throughput per chip | about 10 Mtri/s (16 clk at 166.8 MHz = 10.4 M) | [ND] §2.2.1 "10 million triangles/sec" | H |
| SLI command delivery | the CPU writes the CMDFIFO once in the master's memBase1; slaves **snoop**; each chip runs its own copy | [EV] `perf_1205/reports/sli.md:388, 401`; [NS] §16.27 | H |
| what scales with chips | fill and texture work (SLI bands, or AA samples per chip). Setup and FIFO bytes do **not** scale: every chip sets up every triangle | INFERENCE from the two rows above | H |
| memory | 64 MB per chip on this board. **Textures are replicated per chip** (each chip samples its own memory), so 4 chips do not give 4x texture space | [VSA] "Up to 64MB graphics memory per chip"; INFERENCE from snooped replication | H |
| depth / stencil / colour | 32-bit RGBA, 24-bit Z or W (float option), 8-bit stencil; 16-bit modes have no stencil | [VSA] slide "Introducing the 3dfx VSA-100 Engine"; [ND] §2.2.1; [NS] §8.27 | H |
| no early Z | the depth/stencil test sits after texture fetch and combine in the FBI pipeline | [NS] §3.2.3 FBI/TMU diagram; [EV] `perf_1215/reinventfx/README.md` ("full-cost fill on a chip without early Z") | H |
| FIFO write bandwidth (bus model) | about 100-290 MB/s write-combined. A packet-3 triangle costs 0.5-1.0 us (list) or 0.17-0.34 us (strip) | [EV] `perf.md:197` (inferred bus costs) | M |

**The cost model used in §11.** A 2 GHz CPU gives 2 cycles per ns. A 1,152-byte palette is therefore
about 4-12 us of bus time. A full-screen 640x480 pass at 1 px/clk on 4 chips in SLI is
0.307 Mpix / (4 x 166.8 Mpix/s), about 0.46 ms, assuming fill splits evenly across bands. All of this
is INFERENCE built on the FACT rows above.

---

## 3. Pixel pipeline order

The order is TMU1 -> TMU0 -> (texture chroma key) -> FBI colour and alpha combine (CCU/ACU) -> fog ->
alpha test, depth and stencil tests -> alpha blend -> dither -> colour, depth and stencil masks -> write.
(FACT, H: [NS] §3.2.3 diagram, §8.25 chroma-key note: "performed immediately after texture mapping
lookup, but before the color combine unit and fog", §8.23.)

- Each TMU's combine output and the FBI's inputs are **8-bit unsigned, clamped to [0, 255]**. A signed
  intermediate never survives from one unit to the next. (FACT, H: every unit ends in "Clamp 0-FF" in
  the [NS] §8.20 and §8.76 diagrams.)
- One set of RGBA iterators feeds every unit. The TMUs can read iterated RGB and A on Napalm
  (`SST_CM_TC_OTHERSELECT_IRGB` and others; [G3X] `incsrc/h3defs.h:468-497`; Glide sets
  `STATE_REQUIRES_IT_DRGB` when a TMU needs it, `gglide.c:4508-4519`).

---

## 4. The combine units, exactly

### 4.1 Formula and number formats

FACT, H. Sources: [NS] §8.20 colour/alpha combine diagrams, §8.21, and §8.76 texture combine diagrams;
[G3X] argument-to-register mapping in `gglide.c:4815-5290` (FBI) and `gtex.c:1497-1974`, `1979-2290` (TMU).

```
A', B'  = mode(A), mode(B)     mode in { 0 , x , 0-x , 0xff-x , x-0x80 }      8-bit 0.0.8 -> 9-bit 1.0.8 signed
S       = A' + B'                                                               10-bit 1.1.8 signed
M       = C   (c_invert = 0)   or 1-C (c_invert = 1);  C in [0,1], 0xff -> 1.00  9-bit 0.1.8 unsigned
P       = S x M     (10-bit signed x 9-bit unsigned, LSBs truncated, no rounding) 10-bit 1.1.8
D'      = D or (0xff - D)      (d_invert)                                         8-bit 0.0.8
T       = (P + D') << shift    shift in {0 (1x), 1 (2x), 2 (4x)}                   13-bit 1.4.8
out     = clamp(T, 0, 0xff);   out = 0xff - out if invert                         8-bit
```

Notes, all FACT, H:
- **Hardware field encoding.** In the "local" (B) field, `0` means `0-x`, the legacy Voodoo subtract,
  and `1` means `x` (`SST_CM_*_INVERT_LOCAL_ZERO_MINUS_X = 0`, `..._X = 1`; [G3X] `h3defs.h:419-424`).
  Glide's `GR_FUNC_MODE_*` hides this.
- **GR_FUNC_MODE_ZERO.** For A it sets `zero_other`. For B a mode of ZERO clears `sub_clocal`, so B
  drops out of the sum. ([G3X] `gglide.c:4858-4862`, `gtex.c:1753-1791`)
- **The multiplier is unsigned and at most 1.0.** Glide's `c = GR_CMBX_ZERO, c_invert = TRUE` is the
  standard "x 1". The `REVERSE_BLEND` bit is set when `c_invert` is FALSE, because the hardware's
  default multiplier is `1-m` ([G3X] `gtex.c:1862-1863`, `gglide.c:4867-4868`).
- **D is added after the multiply and before the shift**, so it is scaled by the shift too.
- `GR_CMBX_B` as D adds the **raw** local (B) operand, before its mode is applied (`ADD_CLOCAL`).
  Glide's `GR_CMBX_LOCAL_TEXTURE_ALPHA` is `ADD_ALOCAL`, and `GR_CMBX_ITRGB` or `TEXTURE_RGB` is both
  bits ([G3X] `gtex.c:1865-1886`, `gglide.c:4903-4916`).

### 4.2 Operand sets per unit

FACT, H for the hardware columns ([NS] §8.20, §8.21, §8.76 including the mux tables in the diagrams).
The Glide spellings come from [G3X] `g3ext.h:124-141` and the switches cited above.

**Texture colour combine (TCU, per TMU, RGB x 3 lockstep units)**

| slot | hardware choices | Glide `GR_CMBX_*` |
|---|---|---|
| A (other) | other-TMU RGB, other-TMU A, local tex RGB, local tex A, iterated RGB, iterated A, chromaRange RGB, chromaRange A | OTHER_TEXTURE_RGB/ALPHA, LOCAL_TEXTURE_RGB/ALPHA, ITRGB, ITALPHA, TMU_CCOLOR, TMU_CALPHA |
| B (local) | local tex RGB, local tex A, other RGB, other A, iterated RGB, iterated A, chromaKey RGB, chromaKey A | same names. TMU_CCOLOR/CALPHA select **chromaKey** here |
| C (mselect) | 0, B(raw), other A, local A, detail factor (LOD), LOD frac, 0, mselect_7 = {local RGB, 0, other RGB, 0, iterated RGB, iterated A, chromaRange RGB, chromaRange A} | ZERO, B, OTHER_TEXTURE_ALPHA, LOCAL_TEXTURE_ALPHA, DETAIL_FACTOR, LOD_FRAC, LOCAL/OTHER_TEXTURE_RGB, ITRGB, ITALPHA, TMU_CCOLOR, TMU_CALPHA |
| D | 0, local tex A, B(raw), iterated RGB | ZERO, LOCAL_TEXTURE_ALPHA, B, ITRGB |

**Texture alpha combine (TACU, per TMU)**

| slot | hardware choices |
|---|---|
| A | other A, local A, iterated A, chromaRange A |
| B | local A, other A, iterated A, chromaKey A |
| C | 0, B(raw), other A, local A, LOD, LOD frac, iterated A, chromaRange A |
| D | 0, local tex A, B(raw), iterated A |

Source for D: [G3X] `gtex.c:2237-2255`.

**FBI colour combine (CCU, RGB) and alpha combine (ACU)**

| slot | CCU | ACU |
|---|---|---|
| A (other) | iterated RGB, texture RGB (TMU0 out), **color1** RGB, LFB-write RGB, iterated A, texture A, color1 A, 0 | iterated A, texture A, color1 A, LFB A |
| B (local) | iterated RGB, **color0** RGB, texture RGB, iterated A, color0 A, texture A, 0 | iterated A, color0 A, **iterated Z (integer MSBs)**, **iterated W (clamped MSBs)**, texture A, 0 |
| C | 0, B(raw), a_other, a_local, texture A, texture RGB, 0, mselect_7 = {iterated RGB, color1 RGB, iterated A, color1 A} | 0, a_local, a_other, a_local, texture A, iterated A, color1 A, 0 |
| D | 0, a_local, B(raw), texture RGB | 0, a_local, B(raw), texture A |

The Glide Ext API does not expose the ACU's iterated-Z and iterated-W local select. The legacy
`grAlphaCombine` local `GR_COMBINE_LOCAL_DEPTH` reaches iterated Z ([G3X] `glide.h:124`). (FACT, H)

### 4.3 Constants available per draw

- FBI: **color0** and **color1**, two independent RGBA constants ([NS] §8.33, §8.34). (FACT, H)
- Each TMU has **two** RGBA constants: chromaKey feeds B, chromaRange feeds A and C.
  `combineMode[30]` (`DISABLE_CHROMA_SUBSTITUTION`) turns them into constants ([NS] §8.21 bit 30,
  §8.37, §8.38). (FACT, H)
- `grConstantColorValueExt` writes **one** value to both. Its own comment calls this "a sad, sad story"
  ([G3X] `gtex.c:2343-2370`). (FACT, H)
- **INFERENCE, H:** a two-argument Glide extension would give 6 independent constants per pass instead
  of 4.

### 4.4 GL combine modes the hardware can do exactly

INFERENCE, H, from the formula in 4.1. Mesa tdfx confirms ADD_SIGNED.

| GL mode | VSA-100 mapping | our ICD today |
|---|---|---|
| REPLACE | A=arg0, C=0 inv | yes |
| MODULATE (x2, x4) | A=arg0, C=arg1, shift 0/1/2 | yes, shift passed ([MFX] `fxsetup.h:410-430`) |
| ADD | A=arg0, B=arg1 (mode x), C=1 | yes |
| ADD_SIGNED | A=arg0 (x-0.5), B=arg1 | **no** (falls to the "COMBINE_EXT_color: ..." default, [MFX] `fxsetup.h:496-499`); tdfx did it ([TDFX] `tdfx_texstate.c:494-547`) |
| SUBTRACT | A=arg0, B=arg1 (0-x) | **no** |
| INTERPOLATE | (A - B) x C + B: A=arg0, B=arg1 (0-x), C=arg2, D=B raw | yes, except operand1 = ONE_MINUS_*, which the code flags "Hack alert!!! This case is wrong!!!" ([MFX] `fxsetup.h:464-495`) |
| DOT3_RGB / DOT3_RGBA | impossible, no cross-channel sum | no |

The 2x/4x shift also gives `GL_RGB_SCALE` and `GL_ALPHA_SCALE`.

### 4.5 Limits that shape every emulation

All FACT, H: [NS] §8.20, §8.76, §3.3.

- **Per-channel only.** "The RGB Texture Color Combine Units are identical and are controlled by the
  same control signals" ([NS] §8.76).
- There is **no RGB-to-A path**. The alpha units' operand lists hold alpha only.
- There **is** an A-to-RGB broadcast: texture A, iterated A, color0/1 A, a_local and a_other can feed
  any RGB slot.
- **Intermediate clamp between units.** A signed partial result must be biased before it leaves a unit.
- **Truncating multiplies, 8-bit data.** Expect about 7-8 bits of precision per stage and 1-2 LSB of
  downward bias per multiply.
- **Iterated RGBA is affine.** It is not perspective-correct. Texture S, T and W are. The [NS] §3.3
  overview says the texture path does the per-pixel division and describes the colours as Gouraud
  iterators. There is no control bit for perspective-correct colour anywhere in fbzColorPath,
  textureMode or sSetupMode (§8.20, §8.59, §8.76).

---

## 5. Paletted textures and NCC tables

### 5.1 Formats

FACT, H: [NS] §8.76 tformat table; [G3X] `g3ext.h:158-169`.

| tformat | name | expands to |
|---|---|---|
| 5 | P8 (`GR_TEXFMT_P_8`) | A = 0xff, RGB = palette RGB888 |
| 6 | P8 RGBA (`GR_TEXFMT_P_8_6666_EXT`) | ARGB from a 6:6:6:6 palette entry |
| 14 | AP88 (`GR_TEXFMT_AP_88`) | A = texel high byte, RGB = palette(texel low byte) |
| 1 / 9 | YIQ422 / AYIQ8422 (NCC) | `clamp(Y[y4] + I[i2] + Q[q2])` per channel, with A from the texel for AYIQ |

- "During rendering, four texels are looked up simultaneously, each an independent 8-bit address"
  ([NS] §8.82). Bilinear filtering therefore blends the **looked-up** values. A palette can hold any
  non-linear function of the texel, including clamping, exponents and colour, and the filter averages
  the function's outputs. (FACT, H)
- The [NS] §3.3 overview also says the palette "can be downloaded directly from the host CPU or via a
  command to load the palette directly from texture memory". That overview is labelled "horribly
  out-of-date ... Please ignore this section". The register chapter documents only register writes
  (§8.82). **Treat "load from texture memory" as unavailable** (FACT that it is undocumented, H).

### 5.2 How a palette download works and what it costs

FACT, H: [NS] §8.82; [G3X] `gtexdl.c:404-600`.

- An entry is written to `nccTable0` I0-I3 or Q0-Q3 with **bit 31 set**: `0x80000000 | (index & 0xFE) << 23 | RGB`.
  The even and odd aliases select `P[0]`.
- 3dfx recommends "32 sets of 8 so that PCI bursts can be 8 transfers long".
- Glide sends 32 `REG_GROUP` packets of 8 data plus 1 header: **288 dwords = 1,152 bytes**. A partial
  range costs proportionally less.
- For 6666 Glide repacks each entry on the CPU, about 10 ALU ops per entry.
- **Per TMU or both:** Glide writes chip field `0x06` (both TMUs) unless compiled with
  `GLIDE_POINTCAST_PALETTE` ([G3X] `gtexdl.c:416-460`). The hardware therefore supports **a
  different palette per TMU**. Our Glide never uses that.
- In SLI the FIFO is snooped, so one download reaches all 4 chips at no extra bus cost (§2).
- **Costs (INFERENCE, M):**

  | cost | per full palette | basis |
  |---|---|---|
  | CPU to build entries | about 0.5-1.5 us | about 256 x 4-10 ALU/SIMD ops at about 1 IPC |
  | Glide's packing | about 1 us | |
  | bus | about 4-12 us | 1,152 B at about 100-290 MB/s |
  | chip | about 1.7 us | 288 register writes at about 1 per clock |
  | **total** | **about 6-15 us** | **100 palettes per frame is about 0.6-1.5 ms of CPU and bus time** |

- **Ordering (INFERENCE, M):** the palette writes travel down the command stream that carries the
  triangles, so they should apply between triangles in order. Voodoo state is pipelined with the pixel
  stream. **Verify on silicon** with a test that alternates two palettes per triangle and checks the
  frame for bleeding (§15).
- **2PPC (FACT, H):** our Glide turns 2-pixel-per-clock mode off whenever a paletted texture is bound
  (`... || palletizedTexture)` → `_grTex2ppc(FXFALSE)`, [G3X] `distate.c:1565-1576`). Leaving 2PPC
  costs **12 NOPs to idle both TMUs** (hardware bug workaround, [NS] §8.21; [G3X] `gtex.c:1042-1053`).
  - Paletted single-texture passes therefore run at about 1 px/clk, not 2.
  - INFERENCE, H: harmless for DOOM 3's interaction passes, which are 2-texture and 1PPC anyway. Do
    not flip into 2PPC for depth or stencil passes if the switches end up more costly than they save.

### 5.3 Is a palette change per draw practical?

INFERENCE, M. **Yes, for up to a few hundred per frame.**
- 300 interaction draws at about 6-15 us each is about 2-4.5 ms per frame against today's 79 ms
  (12.7 fps), or 50 ms at a 20 fps target.
- Per triangle it is not practical: 1,152 B per triangle would swamp the FIFO.
- With pointcast palettes the two TMUs can hold two functions at once (§11 T4).

### 5.4 NCC tables: cheap separable lookups that switch per triangle

FACT, H: [NS] §8.81 and figure.

- Each TMU has **two** NCC tables, `nccTable0` and `nccTable1`, chosen by `textureMode[5]` **per
  triangle**: "so that they can be swapped on a per-triangle basis ... avoiding a new download".
- A table is 16 x 8-bit Y entries plus 4 + 4 signed 9-bit (1.8) RGB vectors I and Q.
  `out_c = clamp(Y[y] + I_c[i] + Q_c[q], 0, 255)` per channel.
- A download is 12 registers: 13 dwords = 52 bytes ([G3X] `gtexdl.c:333-387`, `REG_GROUP_BEGIN(..., nccTable0, 12, 0x0FFF)`).
- **INFERENCE, H:** this is a hardware **separable sum with signed terms and a free clamp at 0**. With
  an x/y/z code split 4:2:2 bits it computes `max(0, a(x) + b(y) + c(z))`, which includes N.L for a
  constant L.
- **INFERENCE, M:** quality is poor. The normal has only 16 x 4 x 4 levels and the texture is 8-bit,
  so it suits small decals more than DOOM 3's normal maps. Two tables per TMU allow per-triangle
  choice between two light directions at no download cost.
- Our ICD does not implement NCC. Mesa's note explains why ([MFX] `fxdd.c:1985-2010`).

### 5.5 DOOM 3's own paletted normal maps

FACT, H, read from [D3] and [D3EXE].

- `image_useNormalCompression` defaults to `"2"` (RXGB/DXT5). `"1"` means "256 color compression for
  normal maps if available", which needs `GL_EXT_shared_texture_palette` ([D3] `Image_init.cpp:54`,
  `Image_load.cpp:273-277`). The engine's comment says "should only be set to 1 on nv_10 and nv_20 paths".
- `UploadCompressedNormalMap` encodes `index = 16 * q(x) + q(y)` with the 16-level non-uniform
  `originalToCompressed[]`. Index 255 is the "nullnormal". It uploads `GL_COLOR_INDEX8_EXT`
  ([D3] `Image_load.cpp:110-170`).
- `SetNormalPalette` builds the palette with z = sqrt(1 - x^2 - y^2) and loads it **once** with
  `glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, ...)` ([D3] `Image_init.cpp:1297-1390`).
- Our ICD exports both palette extensions by default ([MFX] `fxdd.c:1938-1941`). The retail exe
  references `GL_EXT_shared_texture_palette` and `glColorTableEXT` ([D3EXE]).

**INFERENCE, M.** This gives a DOT3 emulation path that needs no change to DOOM 3's data. The ICD sees:
- a normal map bound as `GL_COLOR_INDEX8_EXT` with the shared palette;
- the DOT3 combine;
- the per-vertex tangent-space light vectors that the ARB path sends as unit-1 cube-map texture
  coordinates.

From those it builds a per-draw palette `P[i] = clamp(N_i . L_draw)`. The quality limits are in §11 T1.

---

## 6. Texture formats, sizes, addressing, filtering, LOD

All FACT, H unless marked.

- **Formats** ([NS] §8.76; [ND] §2.2.2, "14 different texture map formats"):
  - 8-bit: RGB332, YIQ422, A8, I8, AI44, P8, P8-6666.
  - 16-bit: ARGB8332, AYIQ8422, RGB565, ARGB1555, ARGB4444, AI88, AP88.
  - 32-bit: ARGB8888.
  - Compressed (`textureMode[31]`): **FXT1** (4 bpt), **DXT1** (4 bpt), **DXT2/3** and **DXT4/5** (8 bpt).
  - Glide also defines YUYV, UYVY and AYUV ([G3X] `g3ext.h:158-169`).
- **DXT in our stack (FACT, H):**
  - MesaFX maps precompressed `glCompressedTexImage2D` DXT1/3/5 straight to the Glide DXT formats
    ([MFX] `fxddtex.c:1210-1218`, `2081-2200`).
  - Plain `glTexImage2D` S3TC requests are stored as FXT1, because Mesa has no DXTn encoder
    ([MFX] `fxtexcomp.h:12-18`).
  - DOOM 3's `pak001.pk4` holds **8,116** `.dds` files. A sample of 20 read DXT1, DXT3 and **RXGB**,
    the swizzled DXT5 normal maps (directory listing plus header read of the staged pk4, this research).
  - **Open:** hardware DXT decode on .124 through our Glide is not in our evidence (§15).
- **Size** ([NS] §8.77 `tbig`; [G3X] `diget.c:534-548`): up to 2048 x 2048 (`GR_LOD_LOG2_2048`).
  Aspect up to 8:1 (`GR_MAX_TEXTURE_ASPECT_RATIO` = 3). No NPOT (`GR_NON_POWER_OF_TWO_TEXTURES` FALSE).
  MesaFX pads wider aspects ([MFX] `fxddtex.c:2170-2193`).
- **Addressing** ([NS] §8.76, §8.77):
  - per-axis wrap, clamp or mirror (`tclamps/t`, `tmirrors/t`);
  - clamp is to `[0, width)`, i.e. CLAMP_TO_EDGE;
  - **no border colour**;
  - `tclampw` forces S = T = 0 when W < 0, for projected textures;
  - **per-TMU W (q)**, so projective texturing works on both TMUs ([NS] §8.68-8.73; [G3X] `glide.h:425-427`).
  - DOOM 3's clamp-to-zero images are built by zeroing border texels and using CLAMP_TO_EDGE
    ([D3] `Image_load.cpp:400-420, 598-614`), so they need no border colour. (FACT, H)
- **LOD** ([NS] §8.77): lodmin, lodmax and **lodbias in signed 4.2, i.e. [-8.0, +7.75] in 0.25 steps**.
  Clamped to `min(8 or 11, lodmax)`.
  - `tloddither` adds about +0.375 on average ([NS] §8.76). Our "mipmap dithering off" was +11 %
    ([EV] `perf_1215/reinventfx/README.md`).
  - LOD frac and the detail factor `max(detail_max, (detail_bias - LOD) << detail_scale)` are combine
    operands ([NS] §8.78).
  - RGB and alpha can have **separate** min/mag filters (`tDetail[17:21]`).
- **Trilinear** ([NS] §3.3, §8.76 bit 30, §8.77 `lod_odd`/`tsplit`; [G3X] `gtex.c:1904-1920`):
  - single-pass trilinear uses **both TMUs**, as an even/odd split blended by LOD frac, so it costs
    your multitexture;
  - otherwise two-pass, or LOD dither.
  - Glide has a UMA single-pass hack.
- **Texture memory:** `GR_TEXTURE_UMA_EXT` lets both TMUs address one pool. Without it Glide splits
  memory in half ([G3X] `distate.c:2650-2655, 2753-2762`). MesaFX enables UMA when Glide reports
  `TEXUMA` ([MFX] `fxtexman.c:865-871`, `fxapi.c:577`).
- **Tiled textures:** `texBaseAddr[0]` selects linear or tiled texture memory and `[31:25]` the tile
  stride ([NS] §8.79). INFERENCE, M: a TMU can sample a **tiled render target** such as a colour
  buffer or texture buffer without a copy.

---

## 7. Depth, stencil, bias

All FACT, H, [NS] §8.25-8.28 and §8.36, unless marked.

- **Depth formats:**
  - 16-bit Z;
  - 16-bit **floating 4.12 of 1/W** (W-buffer) or of Z (`fbzMode[3]`, `fbzMode[21]`);
  - 24-bit in 32 bpp mode. [ND] §2.2.1 says "24-bit floating point depth buffer (Z or W)".
  - Eight compare functions.
- **Bias:** `fbzMode[16]` adds `zaColor[23:0]` (32 bpp) or `[15:0]` (16 bpp) to every pixel's depth.
  It is **constant per draw**; there is no slope term.
  - INFERENCE, H: DOOM 3 uses factor 0 everywhere (`r_offsetfactor 0`, `r_shadowPolygonFactor 0`;
    [D3] `RenderSystem_init.cpp:130-133`; `draw_common.cpp:84, 411, 543, 746, 1205`), so hardware bias
    reproduces it exactly. The constant is in depth units: -600 x privatePolygonOffset for decals, +1
    for shadows (`glPolygonOffset(0, -r_shadowPolygonOffset)`).
- **Compare-to-constant:** `fbzMode[20]` compares `zaColor` instead of the iterated depth.
  INFERENCE, H: this is not DOOM 3's depth-bounds test, which tests the stored depth against two bounds
  while keeping the normal test. It cannot be emulated cheaply. DOOM 3's bounds test is optional
  (`r_useDepthBoundsTest`, `EXT_depth_bounds_test`; [D3] `RenderSystem_init.cpp:152, 533`).
- **Iterator clamp:** `fbzColorPath[28]` clamps the Z and W iterators to [0, 0xffff]. That is a
  per-pixel depth clamp for integer Z. Floating depth uses the unclamped iterators ([NS] §8.20).
- **Stencil:**
  - 8-bit, **32 bpp only**.
  - `stencilMode` holds ref, test mask, write mask, enable and func; the test is
    `(ref & mask) func (dst & mask)`.
  - `stencilOp` holds sfail, zfail and zpass ops: KEEP, ZERO, REPLACE, INCR_CLAMP, DECR_CLAMP, INVERT,
    **INCR_WRAP, DECR_WRAP**.
  - **One state for both faces.**
  - When disabled the hardware assumes "test passes ALWAYS, op REPLACE", so Glide also clears the write
    mask ([G3X] `h3defs.h:149-176`).
  - FASTFILL clears stencil from `stencilMode[7:0]` (§8.27).
  - Glide: `grStencilFuncExt`, `grStencilMaskExt`, `grStencilOpExt`, `grLfbConstantStencilExt`,
    `grBufferClearExt` ([G3X] `diget.c:1125-1129`, `distate.c:755-874`). Our ICD exposes
    `GL_EXT_stencil_wrap` ([MFX] `fxdd.c:1945`).
- **The pixel counters** (`fbiPixelsIn`, ChromaFail, ZfuncFail, AfuncFail, **StencilTestFail**,
  PixelsOut, TrianglesOut) are readable 24-bit counters (§8.47-8.52, §8.58). Our pixstats reads five
  and not the stencil one ([EV] `perf_1215/reinventfx/README.md`, "the sixth counter is not read").

---

## 8. Alpha test, blending, fog, masks

All FACT, H: [NS] §8.22, §8.23, §8.25, §8.26.

- **Alpha test:** 8 functions against `alphaMode[31:24]`.
- **Blend:** `Dnew = (S x a) +/- (Dold x b)` or `(Dold x b) - (S x a)`, i.e. ADD, SUB or REVSUB, chosen
  separately for RGB and for alpha (`fogMode[8:11]`). There is **no MIN or MAX**.
- **Blend factors:**
  - ZERO, SRC_ALPHA, COLOR (the other side's colour), DST_ALPHA, ONE, 1-SRC_ALPHA, 1-COLOR,
    1-DST_ALPHA;
  - **SAME_COLOR** and 1-SAME_COLOR, which give the blend square (`GL_NV_blend_square`);
  - src-only `ALPHA_SATURATE`;
  - dst-only `COLOR_BEFORE_FOG`.
  - RGB and alpha factors are separate.
- **The alpha channel in 32 bpp** supports ZERO, SRC_ALPHA, DST_ALPHA, ONE, 1-SRC_ALPHA, 1-DST_ALPHA.
- **Destination alpha** is stored in the 32-bit colour buffer and has its own write mask
  (`renderMode[20]`). DOOM 3's ARB path relies on it.
- **Colour write masks** per channel in 32 bpp (`renderMode[17:19]`), plus `fbzMode[9]` as a master
  RGB mask.
- **Fog:**
  - a 64-entry table on floating 1/W, with 8 fraction bits blending adjacent entries;
  - or fog alpha straight from iterated alpha (`[3]`) or the upper bits of Z (`[4]`), or a constant add (`[5]`);
  - fog-coordinate mode via Glide `GR_FOG_WITH_TABLE_ON_FOGCOORD_EXT`.
  - INFERENCE, M: fog is a free per-pixel 1D function of W or Z or iterated alpha that tints toward
    `fogColor`, usable as one more term.
- **Dither:** 4x4 or 2x2 dither in 16 bpp, with dither rotation for AA. Dithering is off in 32 bpp.
- **Stipple:** rotate mode or 4x8 pattern masking (screen-door transparency, §8.25).

---

## 9. AA, T-buffer, SLI and the video blend

All FACT, H unless marked: [NS] §8.29-8.31, §16.26-16.30; [G3X] as cited.

- **SLI (`sliCtrl`):**
  - a chip renders scanline y when `(y & renderMask) == compareMask`;
  - band height is 1-128 lines;
  - addresses are compressed with `y' = ((y >> M) & ~scanMask) + (y & scanMask)`, so each chip stores
    only its own bands.
  - INFERENCE, H: a render target or texture drawn **with SLI on** is incomplete in every chip, because
    each chip holds only its bands. Render-to-texture under SLI needs SLI off for that target, or
    screen-aligned use only.
- **AA (`aaCtrl`):**
  - every triangle, FASTFILL and LFB write is **issued twice** when `aaCtrl[28]` is set: to the primary
    buffers, then to the secondary `colBufferAddr`/`auxBufferAddr`;
  - each issue has its own vertex XY offset in **signed 3.4 format** (bits 6:0, 13:7, 20:14, 27:21),
    i.e. +/-4 px in 1/16 px steps;
  - each chip has its own `aaCtrl`, so its own two offsets ([G3X] `gsst.c:4016-4060`
    `_grAAOffsetValue`, one chip at a time through `chipMask`).
  - [ND] §2.2.2 lists 2 samples on one chip, 4 on two chips, 8 on four chips.
- **Sample positions:**
  - read from environment strings `FX_GLIDE_AA2_OFFSET_X0/Y0/X1/Y1`, `FX_GLIDE_AA4_OFFSET_*0..3` and
    `FX_GLIDE_AA8_OFFSET_*0..7`, defaulting to the `*_DEF` and `*_CORRECT_DEF` tables
    ([G3X] `gpci.c:1462-1700`; `incsrc/h3defs.h:560-676`);
  - the row is chosen by the layout in `minihwc/h5sliaa.h:89-132`.
  - A **temporal** mode toggles between two offset rows every swap (`FX_GLIDE_TAA_TOGGLE_KEY`,
    `gglide.c:2640-2665`).
- **The resolve:**
  - each chip's video unit can output primary plus secondary as a **sum**
    (`VIDEO_LOCALMUX_DESKTOP_PLUS_OVERLAY`);
  - chips chain sums over the digital AA bus (`OTHERMUX_SEL_PIPE_PLUS_AAFIFO`);
  - the master divides by 4 or 8 (`DIVIDE_VIDEO_BY_4/8`) ([G3X] `minihwc/dos_mode.c:1140-1235`;
    [NS] §16.26).
  - LFB reads can average 2 or 4 samples (`cfgAaLfbCtrl[28:31]`, §16.29). Depth reads are never
    averaged (`cfgAaDepthBufferAperture`, §16.28).
  - **Equal weights, no neighbour taps.**
  - Our Glide refuses multi-chip AA LFB reads ([G3X] commit 631221b). INFERENCE, M: DOOM 3's
    framebuffer reads (`grLfbReadRegionOrigin`, 1.9 % of the frame) need checking under AA.
- **The 16-bit post-filter:** `vidProcCfg[17:16]` selects a 2x2 dither-subtract plus **2x2 box filter**,
  or 4x4 dither-subtract plus **4x1 tap filter**, "for 3d only". `vidMaxRgbDelta` sets per-component
  thresholds above which a neighbour is replaced by the centre pixel (§11.1.2-11.1.3). Our h5sliaa notes
  which AA layouts keep the filter (`filterD`, `h5sliaa.h:76-83`).
- **T-buffer:**
  - `grTBufferWriteMaskExt` chooses which sample buffers receive writes ([G3X] `diget.c:1137`);
  - "the hardware automatically combines the various T-Buffer contents" at display time, and effects
    can apply to "only a selected portion of the image" ([TBUF] pp. 10-11);
  - uses: motion blur, depth of field, soft shadows and reflections ([VSA] T-Buffer slides).
  - INFERENCE, H: for DOOM 3 each sample of a soft shadow needs its own CPU-built shadow volume, which
    is 4-8x the most expensive CPU work in the frame. Not viable here.
- **"Quincunx" (INFERENCE, L-M):**
  - NVIDIA's Quincunx is 2x multisample plus a 5-tap resolve that shares neighbours' samples.
  - The VSA-100 resolve cannot share samples (equal-weight sum above).
  - ReinventFX's Sharper/Smoother were measured **at 16 bpp** with LOD bias -1/-2 ([RFX] p.8 chart).
  - The likely build is 2 samples, the 16-bit video post-filter (4x1 tap = "sharper", 2x2 box =
    "smoother"), and wide `vidMaxRgbDelta`, with negative LOD bias to offset the blur.
  - That filter exists only for dithered 16-bit desktop formats, so **it does not apply to DOOM 3**,
    which needs 32 bpp stencil.
- **Is AA affordable for DOOM 3? (INFERENCE, M)**
  - At 640x480, 12.7 fps and an assumed 10-20 Mpix/frame of depth, stencil and interaction fill,
    DOOM 3 needs about 130-250 Mpix/s.
  - In 4x AA each chip holds one full-res sample and has about 280-330 Mpix/s.
  - So 4x AA should cost little at 640x480 and become fill-bound at 800x600 and above. Measure before
    relying on this: the stencil overdraw is not counted (§7).

---

## 10. Other hardware features an emulation can use

| feature | what it gives | source | conf |
|---|---|---|---|
| **render-to-texture** `grTextureBufferExt` / `grTextureAuxBufferExt` | draw into texture memory. Format must equal the render format: ARGB8888 at 32 bpp, 565/1555 at 16 bpp. Clip window set to the texture. AA forced off | [G3X] `gtex.c:3494-3591`, `distate.c:1107-1136`; `diget.c:1102-1104` | FACT, H |
| textures over tiled memory | sample a render target with no copy | [NS] §8.79 | FACT H (feature) / INFERENCE M (usable as zero-copy `_currentRender`) |
| 2D BLT engine | screen-to-screen and stretch blits, ROPs, colour-key: an on-card `glCopyTexSubImage` instead of a CPU LFB round trip | [NS] §7.2-7.3 | FACT H (feature), INFERENCE M (fit) |
| guard band | `renderMode[21]` plus `clipLeftRight1/TopBottom1` over [-4k, 4k]. Pixels outside are dropped fast. **On by default in Glide** (`FX_GLIDE_GBC=1`) | [NS] §8.26, §3.6; [G3X] `gsst.c:4177-4178`, `distate.c:2181-2188`, `gpci.c:1872` | FACT, H |
| ICD does not exploit the guard band | MesaFX clips to the frustum (no guard-band code) | [MFX] grep finds no guard-band clip test; [EV] DOOM 3 profile, clipping about 8 % | FACT H (absence), INFERENCE M (gain only for screen-edge geometry, not w=0 shadow extrusions, as [EV] notes) |
| hardware back-face cull | `sSetupMode[17:18]` | [NS] §8.59 | FACT, H. Glide culls on the CPU and sends `kSetupCullDisable` ([G3X] `gdraw.c:490-998`). INFERENCE H: keep CPU culling; a culled triangle still costs FIFO bytes |
| pixel counters / occlusion query | `fbiPixelsIn - fbiZfuncFail` after `grFinish` | [TDFX] `tdfx_dd.c:111-155`; [NS] §8.47-8.52 | FACT, H (needs a pipeline drain) |
| LFB writes through the pixel pipe | CPU pixels with depth test, blend, fog (`lfbMode[8]`) | [NS] §8.24; [G3X] `GR_LFB_PIXEL_PIPE` = TRUE (`diget.c:528-533`) | FACT H; INFERENCE H: too slow per pixel for DOOM 3 |
| chroma key / chroma range | colour-match pixel reject after texturing | [NS] §8.25, §8.37-8.38 | FACT, H |
| constant depth or alpha for LFB and FASTFILL | `zaColor` | [NS] §8.36 | FACT, H |
| two command streams | "2 independent command streams that are asynchronous" | [NS] §3.3 (the "out-of-date" overview) | FACT that it is claimed, L; unusable for ordered state |

---

## 11. Computing dot products and normalisation on the VSA-100: techniques and costs

All designs here are INFERENCE unless marked. None was tested on silicon.

Shared assumptions:
- CPU at 2 GHz, about 1-1.5 IPC scalar, 3DNow! two-wide.
- Bus about 100-290 MB/s.
- 4 chips at 166.8 MHz.
- About 100-300 interaction draws per frame in demo1. That count is an assumption; it is not measured.

DOOM 3's ARB interaction is about 3 passes per light-surface. The DOT3 pass writes `N.L` into
destination alpha using the normalisation cube map on unit 1, and the light pass modulates alpha by
falloff x projection. Today the DOT3 pass is skipped ([EV] `perf_1215/doom3/README.md`).

### T1. Palette-DOT3, using DOOM 3's own shared normal palette (one pass, per-draw L)

- **How:** take DOOM 3's paletted normal maps (§5.5). Per draw, the CPU averages the tangent-space L
  from the unit-1 texture coordinates, normalises it, and writes `P[i] = 255 x clamp(N_i . L)`. If
  wanted it folds in light colour, a gloss exponent, or the self-shadow term. Draw with the bump map
  as P8.
- **CPU:** about 256 dot products (about 0.5-1 us SIMD) plus packing (about 1 us) plus the sum of L
  over the draw's vertices (about 2-4 ns per vertex). That is about **2-3 us per draw**, plus bus time
  of **4-12 us per draw**. For 300 draws, about 2-4.5 ms per frame.
- **GPU:** none extra. It replaces the cube-map stage. One TMU at 1 px/clk.
- **Quality:**
  - exact `N . L` (8-bit) where L is constant over the draw: flat walls with distant lights;
  - **wrong bump orientation** across large surfaces near a light. Bumps look lit from the draw's mean
    direction.
  - Normals keep DOOM 3's 16 x 16 quantisation, which the engine already accepted for NV10/NV20.
  - It can be improved by multiplying with an iterated per-vertex correction
    `Lz_vertex / Lz_mean` (ACU or CCU C = iterated A), and by splitting big draws into chunks of
    similar L (one palette per chunk).
- **Fit:** excellent. P8 is native, and Mesa and Glide palettes already work (§5). It needs ICD
  pattern detection of DOOM 3's DOT3 stage, or a DOOM 3 cvar setup (`image_useNormalCompression 1`).

### T2. A per-channel signed product in ONE TMU stage, per-pixel L (building block)

FACT-derived identity, INFERENCE H on the algebra:
```
A = local tex RGB (x-0.5),  B = local tex RGB (x-0.5),  C = ITRGB (c_invert 0),  D = B raw, d_invert 1, shift 0
out_k = (2(t_k - 1/2)) x l_k + (1 - t_k) = 1/2 + 1/2 x N_k x L_k     with t = (N+1)/2, l = (L+1)/2
```
- Checked at t = 0.75, l = 1 → 0.75, and at t = 0.25, l = 0.25 → 0.625.
- This gives `1/2 + 1/2 N_k L_k` for **all three channels at once**, exactly and without intermediate
  clamping. It still cannot sum the channels.
- L is iterated RGB, which is **affine**, so it is wrong on large perspective triangles.

### T3. Exact per-pixel N.L in several passes (basis decomposition and framebuffer sums)

- **How:** write `L = a.e1 + b.e2 + c.e3` with a per-draw basis cone around the mean L, so that
  `a, b, c >= 0` per vertex. Then `N.L = a(N.e1) + b(N.e2) + c(N.e3)`.
  - Each `N.e_j` is a texel function: one palette per pass.
  - Accumulate **positive parts in RGB and negative parts in destination alpha** with ADD blending.
  - Resolve with `Dnew = Dold_rgb x 1 - S x DST_ALPHA` (src factor DST_ALPHA, REVSUB, S = white).
    Every factor is in the [NS] §8.23 list.
- **GPU:** 3 passes plus 1 resolve over the lit area: about 0.5 ms each at 640x480 on 4 chips, about
  2 ms per light-surface set.
- **CPU:** each pass re-emits the vertices, about 3x today's emit and setup (emit about 6 % plus
  Glide setup 6.7 %, [EV]), unless the ICD caches transformed vertices. Plus 3 palettes per draw.
  The resolve also clobbers the destination alpha that DOOM 3's own passes use.
- **Quality:** exact to about 8 bits, with per-pixel (affine) L.
- **Fit:** poor on this CPU. It is the right balance only on a faster CPU or with a vertex cache in
  the ICD.

### T4. Pointcast palettes: two functions per pass

- **How:** compile Glide with `GLIDE_POINTCAST_PALETTE`, or add an extension, so that TMU1 and TMU0
  sample **one index texture** through **different palettes** (§5.2). For example:
  - diffuse `N.L` and specular `(N.H)^n` in one pass (both per-draw constant), or
  - two basis terms of T3.
- **Cost:** 2 palettes per draw. The TMU-combine sum must stay biased (§4.5).
- **Fit:** good. It is a Glide-only change. It is **incompatible with 2PPC**, because 2PPC mirrors
  TMU writes ([NS] §8.21).

### T5. Projective "cube face" and normalisation lookups (per-pixel divide)

- **How:** send per-vertex `(s, t, q) = (Lx, Ly, Lz)` on a TMU. The TMU computes `Lx/Lz, Ly/Lz`
  perspective-correctly per pixel and looks up a 2D table:
  - `T(u, v) = 1/sqrt(1 + u^2 + v^2)` gives **per-pixel normalised N_flat . L** (cosine without bump);
  - `T = normalize(u, v, 1)` gives one face of a normalisation cube map.
  - `tclampw` plus a zero texel at (0,0) handles `Lz < 0`.
  - The CPU picks a face per triangle, or clips triangles whose vectors span faces. The same applies to
    sky and environment cube maps: 6 face textures, with triangles split at face edges.
- **CPU:** about 3-10 ns per vertex to classify, plus clipping the minority of triangles that cross faces.
- **GPU:** one TMU stage, no extra pass when a TMU is free.
- **Quality:** exact per-pixel normalisation and cosine for flat normals. **Restores the N.L term**
  that DOOM 3's no-DOT3 ARB path drops today ([EV] "lighting is FLAT").
- **Fit:** good, because it is perspective-correct, unlike iterated colour. Combined with T1 it lets the
  cosine vary per pixel while the bump detail stays per draw.

### T6. NCC separable sums (two tables per TMU, switch per triangle)

- `max(0, f(x) + g(y) + h(z))` with free clamping (§5.4).
- **Cost:** 52-byte downloads, and a per-triangle table switch that is one `textureMode` write.
- **Quality:** low, from 4:2:2-bit normals.
- **Fit:** niche: decals, or per-triangle choice between two light directions.

### T7. CPU per-texel baking ("pixel shader emulation" in the ReinventFX sense)

- ReinventFX describes it as "convert the shaders on the fly to a blended texture format the VSA-100
  can put in the pipeline natively" ([RFX] p.5).
- **Cost (INFERENCE, H):**
  - a 256x256 N.L bake is about 65k texels x 6-10 cycles, about **0.2-0.35 ms**;
  - upload 64-256 KB, about 0.25-2.5 ms;
  - all of it **per light-surface**, so 300 per frame is about 100-800 ms per frame.
- **Fit:** only for small or static items, such as cached static-light bakes or tiny GUI or screen
  effects. Wrong balance for per-frame lighting on this CPU.

### T8. Extra per-pixel inputs worth knowing

- Iterated Z and W as ACU local alpha ([NS] §8.20).
- LOD frac and the detail factor as multipliers (§6).
- The fog table as a function of 1/W (§8).
- Two constants per TMU and two in the FBI (§4.3).

---

## 12. DOOM 3 requirement against the VSA-100 path

| DOOM 3 uses | VSA-100 | path and cost | conf |
|---|---|---|---|
| ARB_multitexture (2 units) | 2 TMUs | native | FACT H |
| ARB_texture_env_combine | REPLACE, MODULATE, ADD, ADD_SIGNED, SUBTRACT, INTERPOLATE, scale 1/2/4 | native; **complete our ICD's ADD_SIGNED and SUBTRACT** | FACT H |
| ARB_texture_cube_map (required) | none | T5 projective faces (CPU face pick or clip). Normalisation cube map → T5 table | INFERENCE M |
| ARB_texture_env_dot3 (required) | none | T1 palette, T3 multipass, T5 for flat cosine | INFERENCE M |
| stencil shadows, INCR/DECR_WRAP | 8-bit, wrap, 32 bpp | native | FACT H |
| two-sided stencil (`r_useTwoSidedStencil`) | none | facing buckets, exact with wrap ops. **Saves the second shadow-volume submission** | FACT (needs), INFERENCE H (method) |
| EXT_depth_bounds_test (optional) | none | leave unadvertised | FACT H |
| polygon offset, factor 0 | constant z-bias | `grDepthBiasLevel`; drop per-triangle offset (2.3 %) | FACT H / INFERENCE H |
| destination alpha (ARB path) | yes in 32 bpp | native | FACT H |
| light projection (texgen with q) | per-TMU q | native | FACT H |
| clamp-to-zero falloff | border texels plus clamp-to-edge | native | FACT H |
| shared_texture_palette (normal compression 1) | P8 | native, and the key to T1 | FACT H |
| S3TC/DXT and RXGB DDS | DXT1/3/5 hardware decode | pass through. Verify on .124 | FACT H (spec) / open (silicon) |
| EXT_texture_filter_anisotropic | none | not available | FACT H |
| ARB_texture_non_power_of_two | none | pad | FACT H |
| `_currentRender` / glCopyTexSubImage | 2D BLT, tiled textures, tbext | on-card copy instead of LFB readback. SLI caveat §9 | INFERENCE M |
| vertex programs, fragment programs, NV/ATI combiners | none | ARB path only | FACT H |

---

## 13. ReinventFX claims against the hardware

| claim ([RFX]) | possible on VSA-100? | basis |
|---|---|---|
| HSR / "hidden geometry removal", "aggressive hierarchical Z buffer relief" (p.7) | CPU-side only: there is no hierarchical or early Z in the chip. We measured -4 to -20 % on this CPU | [NS] §3.2.3; [EV] `perf_1215/reinventfx/README.md` |
| "two-sided stencil" (p.8) | not in hardware; emulable exactly (§12) | [NS] §8.27-8.28 |
| "full suite of stencil shadows is accelerated" (p.5) | stencil is native at 32 bpp, so "accelerated" can only mean CPU-side volume work or two-sided emulation | INFERENCE M |
| "FXT1 now forceable" (p.5) | yes. Our ICD 0.1.92 measured +9 to +35 % | [EV] `perf_1215/forcefxt1/README.md` |
| "pixel shader emulation ... SIMD ... blended texture format" (p.5) | T7: CPU texel baking. Only cheap for small or static targets | INFERENCE H |
| "Quincunx Sharper/Smoother", LOD -1/-2 (p.8) | not true Quincunx. Most likely sample pattern plus 16-bit video post-filter plus LOD bias | §9, INFERENCE L-M |
| 3DMark2001 "DOT3 Bump Mapping N/A", "Environment Bump Mapping N/A", "Pixel Shader N/A" (p.7 screenshot) | consistent with no DOT3/EMBM in hardware | FACT H |
| "SSE1/2/3/4/4a" (p.8) | this CPU has SSE1 and 3DNow! only | task context |

---

## 14. Recommendations, in order of value per unit of work

1. **Expose `GL_EXT_stencil_two_side` in MesaFX**, implemented as front and back facing buckets per
   draw with wrap ops. Clamp ops must keep draw order, so fall back to ordered per-triangle op switches
   if a game uses INCR/DECR without wrap. This halves DOOM 3's shadow-volume T&L. (INFERENCE H/M)
2. **Map factor-0 polygon offset to the hardware z-bias** (`grDepthBiasLevel`) and skip the per-triangle
   offset path. This saves 2.3 % of the frame. (INFERENCE H)
3. **Complete the Napalm GL_COMBINE mapping** (ADD_SIGNED, SUBTRACT, INTERPOLATE with an inverted
   operand), following [TDFX] `tdfx_texstate.c:494-760`. (FACT that it is missing, H)
4. **Prototype T1 palette-DOT3 plus T5 per-pixel cosine** behind an ICD switch, run DOOM 3 with
   `image_useNormalCompression 1`, and measure fps and image against today's flat lighting.
   (INFERENCE M)
5. **Use the guard band in the ICD's clip test.** Glide already arms it; skip clipping screen-edge
   triangles that fit [-4k, 4k]. Expect part of the about 8 % clipping cost back on ordinary geometry.
   (INFERENCE M)
6. **Add Glide extensions** for pointcast palettes, two constants per TMU, and fast stencil-op or
   palette switches without a full validate. (FACT the hardware has them, H)
7. **Verify DXT pass-through on silicon** before relying on DOOM 3's 8,116 DDS files. (open)

---

## 15. Open questions to settle on .124

1. Do palette writes between triangles take effect in order, with no bleed? Alternate two palettes per
   triangle and check the frame.
2. Does hardware DXT1/3/5 decode render correctly through our Glide (`GR_TEXFMT_ARGB_CMP_DXT*`)?
3. Can `sliCtrl` be toggled through the FIFO between a texture-buffer render (SLI off) and the main
   frame (SLI on)?
4. What does the 2PPC/1PPC switch cost (12 NOPs) per DOOM 3 frame? Count the switches.
5. How much stencil overdraw does DOOM 3 produce? Read the sixth counter, `fbiStencilTestFail`, and
   read the counters often enough at 12 fps to avoid 24-bit wrap.
6. Is the tile layout a TMU can sample (`texBaseAddr[0]`, stride `[31:25]`) the same as the colour
   buffer's tiling, so a render target can be read with no copy?

## Appendix: register quick reference

| register | key fields |
|---|---|
| `combineMode` | `[2:0]` cc_other, `[5:3]` cc_local, `[8:6]` cc_mselect_7, `[10:9]` cc_invert_other, `[12:11]` cc_invert_local, `[13]` cc_invert_add_local, `[15:14]` cc_outshift, alpha equivalents in `[27:16]`, `[29]` 2PPC, `[30]` chroma substitution off (constants), `[31]` use combineMode |
| `textureMode` | `[11:8]` tformat, `[12:20]` tc_*, `[21:29]` tca_*, `[30]` trilinear, `[31]` compressed |
| `tLOD` | `[5:0]` lodmin, `[11:6]` lodmax, `[17:12]` lodbias (s4.2), `[18]` odd, `[19]` tsplit, `[22:21]` aspect, `[28:29]` mirror S/T, `[30]` tbig |
| `stencilMode` | `[7:0]` ref, `[15:8]` mask, `[23:16]` write mask, `[24]` enable, `[27:25]` func |
| `stencilOp` | `[3:0]` sfail, `[7:4]` zfail, `[11:8]` zpass |
| `aaCtrl` | `[6:0]`, `[13:7]` primary X/Y, `[20:14]`, `[27:21]` secondary X/Y (s3.4), `[28]` AA enable, `[30]` skip primary |
| `fbzMode` | `[3]` W-buffer, `[4]` depth enable, `[7:5]` func, `[16]` z-bias, `[20]` compare to zaColor, `[21]` float select |
| `renderMode` | `[1:0]` 16/15/32 bpp, `[17:20]` RGBA write masks (32 bpp), `[21]` guard band, `[24:22]` 2PPC band, `[25]` dither rotation |

Sources for the appendix: [NS] §8.21-8.30, §8.76-8.77; [G3X] `incsrc/h3defs.h:116-990`. FACT, H.
