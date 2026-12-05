# OpenGL ICD + Glide on the Voodoo 5 6000 (`.124`): where we stand, and the headroom

**Lane:** clean-room: vcr-kmd, our h5 Glide and our MesaFX ICD.

This is a read-only study written on 2026-12-05. No box was contacted, nothing was built, and nothing in the source was changed.
- Every number comes from an evidence file on disk.
- Every code claim cites `file:line`.
- **(inferred)** marks a conclusion that was not read from a file or measured.
- **(computed)** marks arithmetic done on numbers from the cited files.

Paths are relative to the worktree root `/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench`:

| alias | path |
|---|---|
| `GL5` | `voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5`: our h5 Glide fork. Source read at HEAD `0401004`. The deployed `glide3x.dll` has md5 `07c96fd9`. |
| `ICD` | `voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide`: our MesaFX fork, HEAD `30f8261` = ICD 0.1.84 |
| `MESA` | `voodoo-cleanroom/build/retro3dfx-gl` |
| `KMD` | `voodoo-cleanroom/vcr-kmd` |
| `EV` | `voodoo-cleanroom/vcr-kmd/evidence` |
| `AMR` | `scripts/benchmarks/results/v56k_titles_192.168.1.124`: the AmigaMerlin 3.1-R11 rows (gitignored) |
| `README`, `CHANGELOG`, `OPTRES` | `voodoo-cleanroom/README.md`, `voodoo-cleanroom/CHANGELOG.md`, `voodoo-cleanroom/OPTIMIZATION-RESEARCH.md` |
| `PLAN` | `docs/v56k-benchmark-plan.md` |

---

## 1. What this means for all-chip D3D

1. **The recipe already works on this kernel.**
   - Glide and our ICD already drive all four VSA-100s on vcr-kmd, at AmigaMerlin parity.
   - Four-chip fill is **1124.6 vs 1124.5 Mpix/s** (`EV/glidelab/vcrkmd-paced-2.jsonl:7`, `EV/glidelab/amigamerlin-3.1-r11.jsonl:7`).
   - With matched runs, Quake III at 1024x768x32 gives **104.2 vs 101.1 fps** (§2.1).
   - G51 (`EV/d3dplan_1112/designs/G51.md`) already designs D3D on this recipe.
2. **Copy Glide's SLI shape exactly:**
   - Band height of 32 lines, or 16 below 768 lines (`GL5/glide3/src/gsst.c:1685-1689`).
   - A per-chip `sliCtrl` written under `chipMask`; everything else broadcast (`gsst.c:4068-4134`).
   - Per-chip buffers of screen_height/sliCount (`gsst.c:2205-2249`).
   - FIFO room taken from the slowest chip (`fifo.c:1018-1042`).
   - `sliCtrl` re-sent after a Y-origin change and after an LFB unlock (`gsst.c:3877-3878`, `glfb.c:2146-2147`).
   - The swap is a broadcast `leftOverlayBuf` + `swapbufferCMD` (`gglide.c:2812-2829`).
3. **SLI multiplies fill only, and by 3.4x, not 4x.**
   - Pure fill (flat, untextured, 1024x768 at 60 Hz): 1124.6 / 330.2 Mpix/s (`vcrkmd-paced-2.jsonl:1,7`).
   - In games at 1600x1200: Quake III 16-bit 3.15x, Quake II 3.9x.
   - At 640x480 it is only 1.1-1.4x, because the CPU limits (`README:1247-1255`, computed).
   - A D3D title gains nothing from four chips until it is fill-bound, and the HAL is transport-bound today (G51 §0 point 2).
4. **The per-chip multiplier D3D lacks is most likely the tiled layout, not 2PPC.**
   - Glide renders texture + Z into tiled buffers (`gsst.c:2957-2959`) at **0.891 px/clk**, or 0.851 with 2PPC off. The HAL renders into linear targets (`KMD/include/vcr_3dseq.h:74,76`) at **0.236 px/clk**. That is **3.6x at one pixel a clock** and 3.8x against 2PPC (`EV/ss2_1204/glidefill_1204.jsonl:14-15`, `EV/ss2_1204/fill_1204.jsonl:7`).
   - Both programs run the same cases (`EV/ss2_1204/INDEX.md:110-130`).
   - Flat fill is equal: 0.999 vs 0.955. The gap grows with every memory stream a pixel adds (`EV/ss2_1204/INDEX.md:123,132-134`).
   - The layout is still the inferred cause. Only the tiled-target lab A/B on the HAL proves it (`INDEX.md:138-140`).
   - 2PPC adds only **+5%** with Z: 0.891 vs 0.851 (`glidefill_1204.jsonl:14-15`).
   - On today's linear HAL, 32 bpp runs at 0.53x the 16 bpp rate (`INDEX.md:177-182`).
   - Tiled buffers on four chips would give about 12-13x today's HAL fill (computed: 3.6-3.8 x 3.41).
5. **SLI also quarters each chip's colour and Z buffers.**
   - Quake III 1600x1200x32 runs at 7.1 fps on one chip and 50.0 on four. That is 7x, the same on AmigaMerlin (7.3 vs 51.3) (`README:1219,1221,1253,1255`).
   - So 32-bit high-resolution D3D needs SLI for per-chip memory as well as for fill (inferred).
6. **Texture uploads must reach every chip, and sub-rectangles must stay sub-rectangles.**
   - Glide sends Packet-5 writes through the broadcast CMDFIFO (`GL5/glide3/src/xtexdl_def.c:605,634`).
   - Re-sending whole mip levels for small lightmap updates was **55% of Quake II's CPU** until ICD 0.1.71 (`CHANGELOG:231`).
7. **A third buffer or a deeper swap queue bought nothing under Glide.**
   - Triple buffering left Q3 at 67.0 vs 67.2 and Q2 at 99.6 vs 99.4 (`EV/lan_20261205/NOTES.md:10-19`).
   - A 3-deep queue "changes nothing" (`README:1301-1302`).
   - What matters is presenting without vsync. For D3D, `FLIPNOVSYNC` took 85 to 151 fps (`PLAN:1152`). Under Glide, vsync costs Quake III 28% (`EV/gametune_1001/README.md:140`).
8. **Pin the confounders in every D3D-vs-reference row:** refresh, vsync, depth, texture detail, LOD bias and executable.
   - On vcr-kmd, the monitor's best refresh cost Quake II 3-6% against 60 Hz on four chips. Compare `EV/glide_q2_4chip_cfg5_vcrkmd_build1.csv` with `..._60hz.csv`: the same Glide, ICD and kernel, 15 minutes apart, but the refresh is recorded only in the file name.
   - On AmigaMerlin's kernel, ICD 0.1.64's interleaved A/B found no refresh effect at 1024x768 or 640x480 (`CHANGELOG:383-386`).
   - So record the refresh in every row.
   - The "boot-fresh +18%" Quake III row was a **`picmip 1` run** (`EV/clock_oc_1001/stock/quake3-allours_1024x768_32_cfg5.log:52,120`), not a hardware effect.
9. **Trilinear has a cost on this chip, for D3D as well.**
   - Our ICD does no trilinear on Napalm. `GL_LINEAR_MIPMAP_LINEAR` falls back to bilinear with nearest mip (`ICD/fxddtex.c:349-371`).
   - Its own comment blames "the way its combiners are set", not the silicon (`ICD/fxddtex.c:350-355`).
   - The V2/V3 path blends mip levels across both TMUs (LODblend, `fxddtex.c:356-365`). On a VSA-100 that gives up 2PPC and single-pass multitexture, and `D3DTFP_LINEAR` faces the same trade (inferred).
   - Neither stack exposes anisotropic filtering (`EV/lan_20261205/vsyncoff/20261205_000140/q3/q3_timedemo.log:22`).
10. **Order of work for D3D, consistent with G51:**
    1. Transport: the CMDFIFO, and strips/fans (G49). Glide's RtCW ceiling (§2.3 item 3) is the same per-triangle problem.
    2. Tiled targets: the `worktree-tiledlab` A/B, `bbc33b02`, not yet run on silicon.
    3. Four chips behind `Diag\D3DSli`.
    4. 2PPC last.

---

## 2. Like-for-like: ours against AmigaMerlin on `.124`

### 2.1 "Quake III 93.3 vs 101.1" is not a like-for-like pair

| | AmigaMerlin 3.1-R11 | ours, retail exe (2026-10-01) | ours, ioquake3 shortcut (2026-12-05) |
|---|---|---|---|
| fps | **101.1** (`AMR/quake3_1024x768_32_cfg5.log:245`) | **104.2** (`EV/clock_oc_1001/stock_b/quake3-allours_1024x768_32_cfg5.log:246`); 104.3 with ICD 0.1.82 (`EV/gametune_1001/README.md:140`) | **93.3** (`EV/lan_20261205/vsyncoff/20261205_000140/q3/q3_timedemo.log:170`) |
| stack | AmigaMerlin ICD ("Mesa Glide v0.63", `AMR/...log:40`) + AmigaMerlin Glide + 3dfxvs kernel | ICD 0.1.76 + our h5 Glide `2df2f969` + vcr-kmd `fda1b8c9` (`stock_b/results.csv`) | ICD 0.1.84 + Glide `07c96fd9` + vcr-kmd `fda1b8c9` (`NOTES.md:1,129`) |
| executable | retail `quake3.exe` 1.32c | retail 1.32c | **`ioquake3.x86.exe`** (SDL 1.2, `scripts/benchmarks/lan_check.py:332-338`) |
| demo | `four.dm_66` (`:121`) | `four.dm_66` | `four.dm_66` (`q3_timedemo.log:76`) |
| mode | 1024x768 fullscreen, **hz:60** (`:47`) | 1024x768, **hz:100** (`stock_b:47`) | 1024x768; hz:N/A (`:32`), desktop at 100 Hz (`NOTES.md:3-4`) |
| colour / Z / stencil | 32 / 24 / 8 (`:46`) | 32 / 24 / 8 (`stock_b:46`) | reports 32 / 24 / **0** (`:31`). ioquake3 asked SDL for "4/4/4" minimum bits (`:13`). Glide still opened at **32 bpp** (inferred: the afternoon run of the same launcher logs `SLI_AA_REQUEST ... bpp 32`, and pid 1708 is the only OpenGL client in that capture, `EV/lan_20261205/ss2/ring_afterq3.tsv:80,365`). |
| lighting | lightmaps | lightmaps | **vertex lighting**: "HACK: using vertex lightmap approximation" (`:42`) |
| texture filter | `GL_LINEAR_MIPMAP_NEAREST` (`:51`) | `GL_LINEAR_MIPMAP_NEAREST` (`stock_b:51`) | `GL_LINEAR_MIPMAP_LINEAR` requested (`:35`). Our ICD renders that as LINEAR_MIPMAP_NEAREST on Napalm (`ICD/fxddtex.c:349-371`). |
| picmip / texture bits / compression | 0 / 32 / off (`:52,53,57`) | 0 / 32 / off | 0 / 32 / off (`:36,37,41`) |
| primitives | single glDrawElements (`:50`) | same (`stock_b:50`) | same (`:34`) |
| vsync | off: 101 fps on a 60 Hz mode | off | off: `FX_GLIDE_SWAPINTERVAL=0` (`timedemo.json` `extra_env`) |

**What matches and what does not:**
- **Match:** demo, resolution, colour depth, Z depth, picmip, texture depth, compression, vsync. Filtering also matches in practice.
- **Differ:**
  - The executable.
  - Lighting.
  - The stencil request. This one is harmless: every 32-bit pixel format of ours carries Z24 + S8 (`ICD/fxwgl.c:246-247,270-271`), so the aux buffer is the same (inferred).
  - Refresh: 100 vs 60 Hz. This works **against** ours.

**The matched pair is 104.2 vs 101.1, i.e. ours +3.1%** (computed).

93.3 measures the ioquake3 executable, not the drivers:
- On 2026-10-02, retail Quake III with lightmaps ran **104.3** on the system ICD 0.1.82 (`EV/gametune_1001/README.md:140`; `vsync_q3_1024/q3_si0_cb2_1024x768.log:39,245`).
- The game-local Glide and ICD had already been deleted (`EV/gametune_1001/README.md:105-110`). The run reports ICD 0.1.82, the system ICD, not the deleted game-local 0.1.76. So it used the system32 Glide `07c96fd9`, the same one as the 93.3 run (inferred from the routing; the run's `results.json` records no DLL hashes).
- What changed between 104.3 and 93.3 is the executable, lighting and ICD 0.1.83/0.1.84. 0.1.83 only moves the version string, and 0.1.84 changes which window Glide opens on (`CHANGELOG:24-29,50-56`). So the roughly 10% loss is the executable (inferred), and it happens even though vertex lighting removes a lightmap pass.

### 2.2 Every like-for-like row in the record (fps, 16-bit / 32-bit)

**AmigaMerlin rows** are its whole stack, on its own kernel, at 60 Hz. Every AmigaMerlin Quake III and RtCW row logs `hz:60` (`AMR/results.csv:2-12,53-57,196-204`; `AMR/quake3_1024x768_32_cfg5.log:47`).

**Our rows** are ICD 0.1.74/0.1.75 + our h5 Glide on AmigaMerlin's kernel. They run at the monitor's best refresh (ICD 0.1.64, `CHANGELOG:370`). So refresh is **not** matched in these tables, and the mismatch handicaps ours.

**Quake III `four`, retail exe, 4 chips (cfg 5).** AmigaMerlin `README:1219`, ours `README:1253`.

| | 1600x1200 | 1280x960 | 1024x768 | 800x600 | 640x480 |
|---|---|---|---|---|---|
| AmigaMerlin | 79.0 / 51.3 | 116.3 / 75.1 | 120.4 / 101.1 | 119.9 / 110.3 | 122.3 / 115.0 |
| ours | 77.6 / 50.0 | 119.2 / 76.0 | 128.6 / 102.9 | 130.1 / 118.4 | 131.5 / 122.1 |
| delta | **-1.8% / -2.5%** | +2.5% / +1.2% | +6.8% / +1.8% | +8.5% / +7.3% | +7.5% / +6.2% |

**Quake III, 1 chip (cfg 0).** AmigaMerlin `README:1221`, ours `README:1255`.

| | 1600x1200 | 1280x960 | 1024x768 | 800x600 | 640x480 |
|---|---|---|---|---|---|
| AmigaMerlin | hung / 7.3 | 38.8 / 16.0 | 54.9 / 32.8 | 88.1 / 52.9 | 117.9 / 78.8 |
| ours | 24.6 / 7.1 | 37.1 / 14.9 | 56.2 / 30.7 | 83.8 / 50.0 | 118.6 / 74.5 |
| delta | - / -2.7% | **-4.4% / -6.9%** | +2.4% / **-6.4%** | **-4.9% / -5.5%** | +0.6% / **-5.5%** |

**Quake II `demo1`.**
- **AmigaMerlin's ICD**, its system32 copy (`gl_driver 3dfxogl`), at 16-bit: `README:1215,1217`.
  - The rows are `AMR/results.csv:268-287`. Each logs the mode it really set, from `setting mode 9: 1600 1200 FS` down to `setting mode 3: 640 480 FS`.
  - Four chips: 60.1, 83.8, 113.6, 148.6, 168.4. One chip: 14.5, 22.7, 37.1, 57.2, 81.5.
- **The plan's AmigaMerlin Quake II cell is stale.**
  - `PLAN:87` still reads "147-173 fps, flat across resolution" and "32-bit = 16-bit (172.6 vs 172.5 @1600x1200)".
  - Those runs never left 640x480. Every row logs `setting mode 3: 640 480 FS`, whatever resolution it was labelled with (`AMR/results.csv:13-22,77-86,148-157`). The CSV was relabelled on 2026-09-24: "the timedemo ran at 640x480x16 (staged autoexec execs fleetres.cfg last, which reset gl_mode and gl_driver)" (`AMR/results.csv:13-14`, `notes` column).
  - Read against that cell, ours looks 43% slower at 1600x1200 (98.6 vs 172.6). Against the valid rows it is 64% faster (98.6 vs 60.1, computed).
- **Ours, single-pass** (`GL_SGIS_multitexture`, `README:1247,1249`): four chips 98.6 … 201.5, i.e. **+64% … +20%**. One chip 25.3 … 147.9, i.e. **+74% … +81%**.
- **Ours, two-pass** (`README:1250`) is ahead too: 64.3 … 228.0, i.e. +7% … +35%.

**RtCW, 4 chips.**
- RtCW forces its bundled Wicked3D `openglv5.dll` unless `r_glIgnoreWicked3D 1` (`README:1293-1298`). So the reference here is Wicked3D, not AmigaMerlin's ICD.
- Wicked3D: 117.9 / 91.9 at 1024x768 and 113.3 / 111.5 at 800x600 (`README:1287`). At 640x480x16 it gives 128.4 (`AMR/results.csv`, row 2026-09-16T18:36).
- Ours (`README:1256`; the same cells within 0.3 fps at `README:1286`): 97.6, 102.1 and 102.5 at 16-bit. That is **-17%, -10% and -20%**.
- The 32-bit cells are not comparable: Wicked3D renders 16-bit colour at every requested depth (`README:1305-1307`).

**UT99 436 GlideDrv.**
- AmigaMerlin gives 65.0 at 1024x768 cfg 5 (`AMR/results.csv`, row 2026-09-16T17:47; `PLAN:89`).
- Ours gives 63.4 in UTbench at 85 Hz (`PLAN:566-568`).
- Both are CPU-bound. The harness and the refresh differ, so this is **not** like-for-like.

**CS 1.6:** **No like-for-like answer is possible yet.**
- AmigaMerlin's rows are erratic: at 1024x768 cfg 5 it gives 71.3 at 16-bit and 123.0 at 32-bit (`AMR/results.csv`, 2026-09-24T04:03-04:04).
- `hl.exe` pages on this 255 MB box (`NOTES.md:21-23`).
- A 10% clock step cannot be resolved by this timedemo (`EV/clock_oc_1001/README.md:27-29`).
- Fixing this needs best-of-N runs on both stacks.

**Glide fill (glidelab, 60 Hz, cfg 5):**
- 1024x768: AmigaMerlin 1124.5, ours **1124.6** Mpix/s (`amigamerlin-3.1-r11.jsonl:7`, `vcrkmd-paced-2.jsonl:7`).
- 1600x1200 has an AmigaMerlin row only: 1117.2 (`amigamerlin-3.1-r11.jsonl:10`).

**Kernel against kernel (our ICD and Glide in both, Quake II single-pass).** The rows on AmigaMerlin's kernel ran at whatever refresh the ICD chose; it is not recorded.

| case | vcr-kmd | AmigaMerlin's kernel | delta |
|---|---|---|---|
| 4 chips, 1024x768 | 169.8 at the monitor's best refresh / 174.5 at 60 Hz (`EV/glide_q2_4chip_cfg5_vcrkmd_build1.csv:6`, `..._60hz.csv:2`); a separate run gave 173.4 (`EV/glide_q2_allours_vcrkmd_cfg5_1024.csv`) | 176.8 (`README:1247`) | -4.0% / -1.3% |
| 4 chips, 1600x1200 | 93.6 / 98.2 (`build1.csv:10`, `60hz.csv:4`) | 98.6 (`README:1247`) | -5.1% / **-0.4%** |
| 1 chip, 1600x1200 | 22.9 (`EV/glide_q2_1chip_matrix_vcrkmd.csv`) | 25.4 (`EV/glide_q2_1600_cfg0_amigamerlin.csv`) | **-9.8%** |

### 2.3 Where ours is slower, and the prime suspects

1. **Quake III, 4 chips, 1600x1200: -1.8% / -2.5%.**
   - Suspects: refresh, and at 32-bit the LOD bias (item 2).
   - These rows ran on AmigaMerlin's kernel: ours at the monitor's best refresh, AmigaMerlin at 60 Hz.
   - On vcr-kmd, 60 Hz is worth +4.9% to Quake II at 1600x1200 and +2.8% at 1024x768 (93.6 vs 98.2, 169.8 vs 174.5).
   - On AmigaMerlin's kernel no refresh effect was found at 1024x768 or below (`CHANGELOG:383-386`), and 1600x1200 was never A/B'd.
   - So this cell is level or ahead at matched refresh only if 1600x1200 behaves like vcr-kmd (inferred, unproven).
2. **Quake III, 1 chip, every 32-bit cell: -5.5% to -6.9%.** 16-bit is mixed, from -4.9% to +2.4%.
   - Prime suspect: our default **LOD bias of -0.5** (`ICD/fxsetup.c:607-617`; also `:558-573` on the LODblend path).
   - Measured in RtCW on four chips, it costs 2% at 16-bit and **9% at 1024x768x32** (`README:1302-1304`). Both the size and the 16/32 split fit these Quake III gaps (inferred).
   - An older Glide-side gap at 640x480x32 (68.2 vs 75.3 in 0.1.66, `README:1290-1291`) had closed to 74.5 by 0.1.74 (`README:1255`).
3. **RtCW at 16-bit: -10% to -20% against Wicked3D. This is the largest OpenGL gap.**
   - On four chips ours is flat across resolution: 102.5, 102.1 and 97.6 fps.
   - About 19% of the CPU sits in `grBufferSwap`'s pending-swap wait (`README:1299-1301`).
   - So the GPU is the limit, at a rate that does not depend on resolution. That points to per-triangle or per-frame GPU work, not fill (inferred).
   - In SLI every chip sets up every triangle. Our ICD sends indexed triangles as independent 3-vertex triangles, one `grDrawVertexArray(GR_TRIANGLES)` per 768 vertices (`ICD/fxtris.c:1215-1241`). Glide 3 has no indexed primitive, so every shared vertex is re-sent in full (inferred).
4. **Quake II, 1 chip, 1600x1200 on vcr-kmd: -9.8% against AmigaMerlin's kernel.** On four chips, vcr-kmd is -0.4% at 60 Hz and -5.1% at its best refresh.
   - Suspect: scanout bandwidth at the refresh used. One chip scans out the whole frame, where four chips each scan a quarter (inferred).
   - It was not measured at 60 Hz on one chip.
5. **Quake II on vcr-kmd, 2026-12-05 vs 2026-10-01: 155.0 vs 174.6 fps.** Both runs are 1024x768, 32-bit PFD, single-pass, 688 frames.
   - The logs differ in four ways (`diff` of `EV/clock_oc_1001/stock_games/quake2-allours_1024x768_32_cfg5.log` and `EV/lan_20261205/vsyncoff/20261205_000140/q2/q2_timedemo.log`):
     - **"ignoring" vs "using" `GL_EXT_shared_texture_palette`** (`:19` in both). The high-quality preset sets `gl_ext_palettedtexture 0` (`scripts/benchmarks/v56k_tune.py:45`).
     - ICD 0.1.84 vs 0.1.76 (`:12-13`).
     - The Glide build (`07c96fd9` vs `2df2f969`).
     - `lancheck.cfg` vs `bench.cfg` (`:42`).
   - Glide `07c96fd9` did not slow Quake III (104.3, §2.1), so the palette and the cfg are left as suspects.
   - Most likely it is the move from 8-bit paletted to 32-bit textures, a quality choice, not a regression (inferred: a paletted texel is one byte, a 32-bit texel four).
   - One A/B on one boot settles it: `gl_ext_palettedtexture 1` against `0`, the same cfg.

### 2.4 Confounders that are now in the record

- **The "boot-fresh +18%" Quake III row (123.2 fps) was a `picmip 1` run.**
  - `EV/clock_oc_1001/stock/quake3-allours_1024x768_32_cfg5.log:52` reads `picmip: 1`, and `:120` reads "r_picmip will be changed upon restarting".
  - The steady 104.2 row (`stock_b`) reads `picmip: 0`.
  - Apart from load times, those are the only differences between the two logs.
  - This answers the open question at `EV/clock_oc_1001/README.md:32-34`: it is a setting change, not a hardware effect.
- **Refresh.**
  - The ICD opens fullscreen at the monitor's best refresh (0.1.64, `CHANGELOG:370-388`). AmigaMerlin's ICD opens at 60 Hz.
  - On vcr-kmd that costs 3-6% on four chips. On AmigaMerlin's kernel nothing measurable was found at 1024x768 and below (§2.3 item 1).
  - `FX_GLIDE_REFRESH_RATE` / `MESA_FX_REFRESH` pins the refresh (`CHANGELOG:377-378`).
- **Executable and lighting.** See §2.1. ioquake3 is the desktop shortcut on `.124` (`lan_check.py:332-338`). The high-quality tuning never reaches it (§5).
- **Clock.**
  - Fill scales exactly with the core clock: x1.0968 for a clock ratio of x1.0968 (`EV/clock_oc_1001/README.md:13-18`).
  - Quake III at 1024x768x32 on four chips gains +6.4% for +9.7% clock (`EV/clock_oc_1001/README.md:32-34`), so that cell is partly fill-bound.
- **Vsync.**
  - `FX_GLIDE_SWAPINTERVAL=1` is machine-wide on `.124` (`NOTES.md:4-6`).
  - Glide's environment value overrides whatever interval the application asks for (`GL5/glide3/src/gglide.c:2748-2751`). Neither `wglSwapIntervalEXT` nor a game's own toggle can turn it off; only a per-run environment can.

---

## 3. Glide (h5) speed audit: what it does and does not do

| item | what our Glide does | source | measured |
|---|---|---|---|
| **2PPC** | On by default. Engaged only when "TMU1 is not being used and it's state matches TMU0", i.e. **single-texture passes only**. Turned off for any pass that needs both TMUs, **and for any paletted texture**. 3dfx's per-mode table would enable it at 16 bpp except 1600x1200, and at 32 bpp only at 1600x1024. `FX_GLIDE_2PPC` defaults to 1, which overrides that table and forces 2PPC on in every mode ("2ppc is always enabled for now"). Its effect at 32 bpp and at 1600x1200 has never been measured. Band `FX_GLIDE_2PPC_BAND` = 2. | `GL5/glide3/src/distate.c:1748-1749,1568-1575,1836-1849`; `gsst.c:2041-2113,2118-2127`; `gpci.c:1874-1877` | One chip, 1280x1024 at 85 Hz, px/clk: flat 1.927 vs 0.999; tex1 1.465 vs 0.938; **tex1+Z 0.891 vs 0.851**; zt 1.656 vs 0.941; tex2+Z 0.625, where 2PPC is impossible (`EV/ss2_1204/glidefill_1204.jsonl:12-21`) |
| **Tiled buffers** | 64x32-pixel tiles. Colour and aux strides are in tiles, with `SST_BUFFER_MEMORY_TILED`. `vInfo->tiled = FXTRUE`. | `gsst.c:1522-1524,2957-2959,2330` | On tex+Z: 3.6x the HAL's linear targets at one pixel a clock, 3.8x with 2PPC (§1 item 4) |
| **Triple buffering** | `FX_GLIDE_ALLOC_COLOR` defaults to -1, meaning the application chooses. The ICD opens 2 buffers unless `RETROGL_COLOR_BUFFERS=3`. | `gpci.c:1860`; `ICD/fxapi.c:451-470` | No gain: Q3 1280x960x32 with vsync gave 55.9 vs 56.0 (`ICD/fxapi.c:455-457`). Q3/Q2/CS were unchanged or worse (`NOTES.md:10-19`). |
| **CMDFIFO** | Local framebuffer memory at the bottom of the 16 MB window: ~1 MB (`0xff000`) after a 96 KB VGA pad. Auto-bump (hole counting) unless `FX_GLIDE_BUMP` is set, so `hwcInitFifo` runs with `agpEnable = FXFALSE`. The AGP-FIFO path needs `HWCEXT_GETAGPINFO`. vcr-kmd defines that code (`KMD/include/vcr_hwcext.h:35,90`), but no handler was found in `KMD/display` or `KMD/miniport` (case-insensitive grep). | `GL5/minihwc/minihwc.c:1043-1044,2556-2592,2816-2820,6881-6935`; `gpci.c:1904`; `gsst.c:2486-2506` | Not isolated |
| **SLI FIFO room** | The free space is taken from the slowest of master and slaves | `fifo.c:1018-1042` | 0 bad band lines at parity fill (`PLAN:1150`) |
| **Texture download** | Packet-5 linear writes through the FIFO, broadcast to every chip. Sub-row downloads come through the `RETRO3DFX_PARTIALROW` extension. | `xtexdl_def.c:590-612,616-651` (`LINEAR_WRITE_BEGIN` at `:605,:634`); `diget.c:883` | Full-level re-sends were 55% of Quake II's CPU before 0.1.71 (`CHANGELOG:231`) |
| **Swap** | The environment interval overrides the application, and AA forces an interval of 1 (`gglide.c:2744-2745`). A bounded **busy-wait** runs while pending > `swapPendingCount`. The default is 3 pending; the ICD sets 2. `leftOverlayBuf` and `swapbufferCMD` are broadcast. | `gglide.c:2748-2751,2757-2773,2812-2829`; `gpci.c:1887-1892`; `gsst.c:3374-3382`; `ICD/fxapi.c:178-182,765-774`; `ICD/fxdd.c:1807-1809` | About 19% of the CPU sits in the wait when GPU-bound. A 3-deep queue changes nothing (`README:1299-1302`). |
| **SLI setup** | Band 2^5 at 768 lines or more, else 2^4. Environment override clamped to 1-5. Divisibility clamp and per-chip buffer sizing. Per-chip `sliCtrl`. `_grChipMask` writes only on a change, because "changing the chipMask field causes a pipeline flush"; the state-validation and texture paths change it too. | `gsst.c:1685-1703,2205-2249,4068-4134,3981-4005` | Per-chip efficiency in SLI is 85% (1124.6 / (4 x 330.2), computed). AmigaMerlin's four-chip total is the same 1124.5, but no one-chip AmigaMerlin row was taken (`EV/glidelab/amigamerlin-3.1-r11.jsonl:1-12`, all `chips 4`). |
| **Compiler / CPU paths** | `-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse`. Two builds: C triangle setup, and asm + 3DNow!/MMX/SSE (`glide3x_h5_x86.dll`). | `voodoo-cleanroom/build-stack.sh:106,155-176` | The asm setup gives +1.6% in Q2 and +0.5% in Q3 at CPU-bound 320x240 (`README:1332-1335`) |
| **Known slow spots** | `_internal_trisetup` is 6-7% of a CPU-bound Q3 frame. Glide is 17.3% of the 1-chip 320x240 Q3 profile, of which triangle submission is about 10.7%. Then the swap wait above. | `CHANGELOG:275-276`; `README:1336-1339` | No single hot spot |

**What our Glide does not do:**
- It does not run an AGP command FIFO by default.
- It does not sleep in the swap wait.
- It has no indexed or vertex-reuse primitive in its API.
- It cannot apply 2PPC to two-texture passes.

None of these is a measured loss today, except possibly the last two in geometry-heavy titles (RtCW, §2.3 item 3).

---

## 4. ICD (MesaFX 0.1.84) speed audit

| item | what the ICD does | source | measured |
|---|---|---|---|
| **Vertex path** | Unclipped indexed triangles take one `grDrawVertexArray(GR_TRIANGLES)` per 768 vertices. The vertex layout is minimal (XY, PARGB, Q, Z, ST0); Q0/ST1/Q1 are added only on demand. | `ICD/fxtris.c:1215-1241`, installed at `:1593-1595`; `ICD/fxglidew.c:121-175` | Clipped-path batching (0.1.69) was pixel-identical, gained nothing and was reverted (`CHANGELOG:253-278`) |
| **State validation** | A Glide state shadow cache (0.1.5). The `FX_SGIS_NO_CLIENTTEX` getenv is read once instead of on every call (0.1.72). Texture-unit select is lazy (0.1.73). | `CHANGELOG:715-722,232-233` | Q2 single-pass went 108.2 → 152.4 → 162.6 at 1024x768 |
| **Texture upload** | Only changed rows (0.1.71), then sub-rows (0.1.74). `FX_FULL_TEXSUB=1` restores the old full-level path. | `CHANGELOG:201-216,230-231` | Q2 single-pass went 49.3 → 108.2 at 1024x768 |
| **DrawElements / CVA** | `GL_EXT_compiled_vertex_array` is advertised and Quake III uses it with single `glDrawElements` | `q3_timedemo.log:34,39` | - |
| **Multitexture** | ARB_multitexture with 2 units. `GL_SGIS_multitexture` is on by default since 0.1.75. | `ICD/fxdd.c:1947-1976`; `CHANGELOG:180-200` | Q2 single-pass gives +63-71% on one chip (`README:1321-1325`) |
| **SSE / 3DNow!** | Mesa's x86 asm is built in. 3DNow! transforms are installed first, then SSE replaces them, so the Athlon XP runs the SSE path. Windows skips the OS-support test. | `MESA/src/mesa/Makefile.mgw:110-115`; `MESA/src/mesa/x86/common_x86.c:340-361,233` | Not A/B'd (`MESA_NO_SSE=1` would select 3DNow!) |
| **Compiler** | `-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse` | `MESA/Makefile.mgw:80`; `voodoo-cleanroom/build-mesafx-retail.sh:32-34` | `-mtune=athlon-xp` gains at most +0.6% and was not adopted (`CHANGELOG:15-22`) |
| **Swap defaults** | When unset, the ICD injects `FX_GLIDE_SWAPINTERVAL=0`, `SST_SWAP_EN_WAIT_ON_VIDSYNC=0` and `FX_GLIDE_SWAPPENDINGCOUNT=2`. A user environment wins, which on `.124` means vsync on. | `ICD/fxapi.c:171-198,776-786,1330` | - |
| **CPU profile** | At CPU-bound 1-chip Q3 320x240: quake3.exe 46.8%, our ICD 20.5%, our Glide 17.3%, with no hot spot | `README:1336-1339` | - |

---

## 5. "Highest quality": what each API supports today

| feature | OpenGL (our ICD) | Glide (our h5) | evidence |
|---|---|---|---|
| 32-bit colour | **Yes.** ARGB8888 pixel formats; a 24/32-bit request is remapped to 32 on Voodoo4/5. | **Yes** (Glide 3 PIXEXT) | `ICD/fxwgl.c:230-272,1147-1154`; ring `bpp 32` (`ring_afterq3.tsv:365`) |
| 24-bit Z + 8-bit stencil | **Yes, at 32-bit only.** A 16-bit pixel format gets Z16 and no stencil. | Yes (PIXEXT aux) | `ICD/fxwgl.c:246-247,270-271,1155-1159` |
| Trilinear | **No, on Napalm.** `GL_LINEAR_MIPMAP_LINEAR` falls back to `GL_LINEAR_MIPMAP_NEAREST` with no dither when the COMBINE extension is present. `GL_NEAREST_MIPMAP_LINEAR` falls back to `NEAREST_MIPMAP_NEAREST`. The comment blames the ICD's combiner setup, not the silicon (`fxddtex.c:350-355`). | The application chooses: LODblend across both TMUs, or `GR_MIPMAP_NEAREST_DITHER` | `ICD/fxddtex.c:326-371`; `ICD/fxglidew.c:238`; `GL5/glide3/src/diget.c:883` (COMBINE) |
| LOD bias | **-0.5 default, forced.** It is re-applied on every single-TMU setup, overwriting the application's `GL_TEXTURE_LOD_BIAS_EXT`, and is not applied on the two-TMU path (I4). | `grTexLodBiasValue`, per TMU | `ICD/fxsetup.c:558-573,607-617`; `ICD/fxddtex.c:274-284`; `README:1761`; its cost: `README:1302-1304` |
| Anisotropic filtering | No | No | `q3_timedemo.log:22` |
| Texture compression | Advertised: ARB, FXT1, S3TC (`ICD/fxdd.c:1978-1983`). Quake III ignores S3TC and leaves compression off, which is right for quality. | FXT1 and DXT formats | `q3_timedemo.log:17-18,41`; `GL5/glide3/src/g3ext.h:159-168` |
| 32-bit textures | Yes, with TEXFMT | Yes | `ICD/fxddtex.c:1043-1091`; `q3_timedemo.log:37` |
| Max texture size | **2048** | 2048 | `q3_timedemo.log:28`; `ICD/fxdd.c:1811-1820` |
| FSAA | 2x/4x/8x via SliAA, supervised only | Yes | `CLAUDE.md` vcr-kmd row; `Diag\SliAA`=0 today (`NOTES.md:115`) |

**Quality gaps that are not in the driver:**
- The ioquake3 shortcut plays **vertex-lit with stencil 0** (`q3_timedemo.log:13,42`).
- `v56k_tune.py` writes its high-quality preset (`r_vertexLight 0`, trilinear, 32-bit, picmip 0: `scripts/benchmarks/v56k_tune.py:48-50`) only into the retail tree's `q3config.cfg` (`:73`).
- ioquake3 reads `%APPDATA%\Quake3` (`lan_check.py:338`), so the preset never reaches it.

---

## 6. Ranked OpenGL / Glide improvements

Ranked by value toward "beat the reference at highest quality".

1. **Measure like-for-like before changing code.** No code change.
   - What: retail `quake3.exe` with lightmaps; the same refresh on both sides; vsync off; picmip 0; the same demo. Quake II with the same palette setting. CS 1.6 best-of-3 on both stacks.
   - Expected: the record moves from "-8% (93.3 vs 101.1)" to "+3%", and the real gaps (§2.3) stand out.
   - Measure: `v56k_bench.py --titles quake3:allours` against the AmigaMerlin rows at 1024x768x32 and 1600x1200x32, cfg 5, with ours pinned to 60 Hz by `--env FX_GLIDE_REFRESH_RATE=60` (`CHANGELOG:377-378`). `--env` is written into the row's notes (`scripts/benchmarks/v56k_bench.py:2932-2934`).
2. **LOD bias: default 0, respect the application, and fix I4.**
   - Where: `ICD/fxsetup.c:558-573,607-617`; `ICD/fxddtex.c:274-284`.
   - Expected speed: **+5-9% on fill-bound 32-bit cells** and about +2% at 16-bit (measured in RtCW, `README:1302-1304`). It should close the one-chip 32-bit gap. Four-chip Quake III at 1600x1200x32 should move from 50.0 to about 53-54 against AmigaMerlin's 51.3 (inferred).
   - Expected quality: spec-correct mip selection with less shimmer (inferred). Whether AmigaMerlin also sharpens is open question 2.
   - Measure: an environment-only A/B, `FX_LOD_BIAS=0` against unset, on Q3 1600x1200x32 cfg 5, Q3 1024x768x32 cfg 0 and RtCW 1024x768x32 cfg 5. Use `scripts/benchmarks/icd_frame_compare.py` for the image.
3. **Run the ioquake3 shortcut at full quality.** This is tuning, not the driver.
   - What: write the Q3HQ preset to `%APPDATA%\Quake3\baseq3\q3config.cfg` as well.
   - Expected: lightmaps and stencil 8. This costs fps: vertex lighting was worth +9% at 640x480 (`OPTRES:27`), measured when `.124` still had a Voodoo 3 and an 845 MHz Pentium III (`OPTRES:9`), so on different hardware. But it is the honest high-quality number.
   - Measure: `lan_check.py` timedemo before and after. Check `PIXELFORMAT` and that the `HACK` line is gone from the log.
4. **True trilinear on Napalm.** A quality item that costs fps; the decision is the user's.
   - What: set up the COMBINE-path combiners for the two-TMU LODblend that the V2/V3 path already uses (`ICD/fxddtex.c:356-365`), instead of the fallback the code's own comment blames on "the way its combiners are set" (`:350-355`). The cheaper alternative is `GR_MIPMAP_NEAREST_DITHER`, which the same code already uses on one-TMU boards.
   - Expected: single-texture passes lose 2PPC. Tex+Z drops from 0.891 to about 0.625 px/clk, -30% on those passes (computed from `glidefill_1204.jsonl:14,16`). Multitextured passes cannot do it in one pass.
   - Measure: Q3 `four` with `r_textureMode GL_LINEAR_MIPMAP_LINEAR` before and after, for fps. Take a mip-band screenshot (floor or corridor) with `icd_frame_compare.py`.
5. **RtCW's resolution-independent ceiling of about 100 fps** (§2.3 item 3).
   - Expected: up to +20% at 640-1024 16-bit, if the cause is per-triangle transport (inferred).
   - Measure:
     - `RETROGL_PROF` plus FIFO bytes and triangles per frame.
     - A geometry A/B with `r_subdivisions` or `r_lodCurveError`. If fps follows the triangle count, the cause is setup or transport.
     - 1 chip against 4 at 640x480. Setup-bound frames do not scale.
   - Candidate fix: send strips and fans where the index stream forms them, so shared vertices are not re-sent. Weigh the CPU cost. This is the same problem as D3D's G49.
6. **Refresh as a recorded variable, not a fix.** Keep the monitor's best refresh for play.
   - Expected: it explains up to 3-6% of a four-chip high-resolution "deficit" on vcr-kmd. None was measured on AmigaMerlin's kernel at 1024x768 and below.
   - Measure: the same cell at 60 Hz and at the monitor's best, on one boot.
7. **The one-chip vcr-kmd gap at 1600x1200 (-9.8%).**
   - Measure at 60 Hz first. If the gap survives, diff the memory-controller and video registers against AmigaMerlin's golden captures.
   - Expected: up to +10% on one-chip fill-bound cells. Small on four chips, which are within 0.4% at 60 Hz.
8. **Ship the asm triangle-setup Glide** (`glide3x_h5_x86.dll`).
   - Expected: +1.6% in Q2, +0.5% in Q3 on CPU-bound cells (`README:1332-1335`).
   - Measure: an A/B on Q2 and Q3 at 640x480 cfg 5.
9. **`MESA_NO_SSE=1` A/B**, which selects the 3DNow! transforms on the Athlon XP (`common_x86.c:340-361`).
   - Expected: unknown, probably within ±2% (inferred). Environment-only.
10. **Low value.**
    - Quake II at 640x480 on four chips: single-pass 201.5 vs two-pass 228.0 (`README:1247,1250`). CPU-bound above 200 fps.
    - Sleeping instead of spinning in the pending-swap wait (`gglide.c:2757-2773`). It frees CPU only when GPU-bound, so no fps gain is expected in single-threaded games.

---

## 7. Open questions

1. **Which "online benchmarks" are the target?**
   - The repo records no period numbers for the 6000, apart from x86-secret's AA run (`PLAN:1555`).
   - Period reviews ran other CPUs, and the plan says never to compare hosts. The defensible target on `.124` is AmigaMerlin 3.1-R11 at matched settings.
2. **Does AmigaMerlin's ICD do real trilinear on Napalm when asked, and does it apply a default LOD bias?** Its Quake III run used bilinear (`AMR/quake3_1024x768_32_cfg5.log:51`). The answer decides whether trilinear is "reference quality".
3. **What causes the RtCW ceiling:** triangle setup, CMDFIFO bandwidth, or fixed per-frame GPU work?
4. **What causes the -9.8% one-chip 1600x1200 gap on vcr-kmd:** refresh or memory timings? (§6 item 7)
5. **What causes the Quake II drop from 174.6 to 155.0** (Oct → Dec)? Glide `07c96fd9` did not slow Quake III (§2.1). That leaves the palette (the inferred cause), the cfg, or ICD 0.1.84.
6. **Why is per-chip efficiency in SLI only 85%** (1124.6 vs 4 x 330.2)? The candidates are band overhead, scanout, or glidelab's per-frame cost. AmigaMerlin's total is the same, but its one-chip rate was never taken. This sets the ceiling for a four-chip D3D as well.
7. **Is a SLI band-height A/B (`FX_GLIDE_SLI_BAND_HEIGHT`, `gsst.c:1693-1703`) safe?**
   - The kernel's scanout band must follow it, and that is not established.
   - The `SLI_AA_REQUEST(open)` line reports `nlines=8` (`README:1275-1276`).
8. **Does vcr-kmd answer `HWCEXT_GETAGPINFO`?** It is not used by default (`gpci.c:1904`), so this matters only for an AGP-FIFO experiment.
9. **Which `glide2x.dll` serves UT99's GlideDrv on `.124`?** system32 holds md5 `a0d0841a`, 94,208 bytes (`EV/clock_oc_1001/stock/versions.json`). Its provenance was not traced.
10. **Does forcing 2PPC at 32 bpp help or hurt?** `FX_GLIDE_2PPC=1` overrides 3dfx's per-mode table, which kept 2PPC off at 32 bpp except 1600x1024 and off at 1600x1200x16 (`gsst.c:2041-2113,2118-2127`). Every 2PPC measurement so far is at 16 bpp.
11. **`PLAN:87` still carries the invalid AmigaMerlin Quake II cell** (147-173 fps, measured at 640x480; §2.2). The plan is the hand-off, so its owner should correct it to the `AMR/results.csv:278-287` rows.
