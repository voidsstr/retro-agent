# V5 6000 scout 2 of 3: speed against the published benchmarks, with and without AA

This stage only read from the host. I made no connections to `.124`, `.243` or the VMs, and changed no files. Sources are origin/master `53ab7f5f` (read through `git archive`), the Glide fork `cc72588` (branch retro3dfx-094g) and the ICD fork `7018a68`.

**What `.124` runs now:** ICD 0.1.99 (`b28e5e02`), Glide 094 C build (`d2c099dc`), g2on3 `glide2x` (`2902ff25`) and vcr-kmd. Configurations: cfg 5 = 4 chips no AA, 6 = 2x, 7 = 4x, 8 = 8x.

**About the numbers:**
- Most rows are dataset A (`vcr-kmd/evidence/perf_1215/article/dataset_A_main.md`), measured with ICD 0.1.89/0.1.90, vsync off, uncompressed textures, bilinear. Later Glide/ICD rounds re-measured Q3 1024x768x32 at about 121-122, so dataset A still holds.
- The X86 rows (x86-secret) used a Barton 2800+ at 2142 MHz (512 KB L2, FSB333) with the card at 166 MHz, AmigaMerlin 3.1 R6 + MesaFX 6.2.0.2. `.124` has a slower CPU (2004 MHz, 256 KB L2) and the same card clock.

## 1. Cells: ours vs AmigaMerlin on `.124` vs published

V = verified on `.124`. P = published, quoted from targets.json / dataset A.

### Quake III, timedemo four, cfg 5/6/7/8 (none / 2x / 4x / 8x)

| cell | ours (V) | AmigaMerlin `.124` (V, no AA) | best like-for-like published (P) | verdict |
|---|---|---|---|---|
| 640x480x32 | 144.7 / 137.7 / 76.6 / 40.0 (swap-pending count 3: 147.1; asm Glide: 148.5) | 115 | X86 148.2 / 143.8 / 84.1 / 43.9 | no AA: parity within the CPU difference. AA: **-4.2 / -8.9 / -8.9 %** |
| 800x600x32 | 140.4 / 93.0 / 46.8 / 24.1 | 110.3 | X86 141.8 / 99.6 / 54.6 / 27.8 | **-1.0 / -6.6 / -14.3 / -13.3 %** |
| 1024x768x16 | 153.5 / 103.7 / 60.5 / 29.0 | 120.4 | SUD 192 (Athlon 2600+); VE 2x 79.9; DG21 4x 63, 8x 31 (Celeron 1000) | no AA: loss against the faster host. 2x +29.8 % over VE. 4x/8x -4 / -6 % vs DG21 |
| 1024x768x32 | 121.8 / 61.7 / 32.9 / 12.9 | 101.1 | X86 130.3 / 66.6 / 37 / 14.2; DGv 134; RG 144 (P3-1400) | **-6.5 / -7.4 / -11.1 / -9.2 %** vs X86 |
| 1280x1024x32 | 79.7 / 37.2 / 18.5 / 5.8 | — | X86 92.1 / 41 / 20.6; RG 103.9 | **-13.5 / -9.3 / -10.2 %** (8x unpublished) |
| 1600x1200x32 | 54.4 / 25.0 / 12.1 / 3.4 (AA cells COLD, AA unproven at 1600) | 51.3 | SUD 63 | **-13.7 %** no AA |
| FXT1 on (dataset B) | 800x32: 144.0 / 118.5 / 59.0 / 30.5. 1024x32: 134.0 / 77.3 / 41.8 / 16.3 | — | X86 (uncompressed) | **ahead in every AA cell (+3 to +19 %) and at 1024 no-AA (+2.8 %)**. Not like-for-like, since X86 did not run compressed |
| never measured | 640x480x16 8x, 1280x1024x16 (none/2x/4x), 1600x1200x16 (none/2x/4x) | | published exist | unmeasured |

### Quake II

| cell | ours (V) | AmigaMerlin `.124` | published | verdict |
|---|---|---|---|---|
| 1024x768x32 | 174.2 / 89.8 / 51.5 / 20.3 | 147-173 flat | DG21 114, ML14 131.5; **ML14 4x 60.7** | ahead with no AA. **4x: -15.2 %** |
| 1280x960x32 | 126.3 / 59.7 / 31.9 / 10.3 | 84.7 | ML14 4x 44.7 (resolution ambiguous) | possibly -29 % at 4x (unconfirmed) |
| real 16-bit (`RETROGL_COLOR16=1`, dataset C) | 640 227.1; 800 226.5 / 173.1 / 110.3 / 58.8; 1024 219.8 / 124.6 / 76.9 / 37.6; 1600 119.7 / 58.2 / 35.0 / 15.4 | — | ML21 (Phenom 3.7 GHz) 271 / 212 / 129 / 67 and 248; VAS 159.2; DG21 200 | behind only the Phenom host (CPU-bound). Ahead of every period host |
| never measured | 1600x1200x16 no-AA in the main dataset | | | unmeasured |

### UT99 Glide (UTbench.dem)

| cell | ours (V) | AmigaMerlin `.124` | published | verdict |
|---|---|---|---|---|
| 1024x768x16 | 63.3 / 57.4 / 42.0 / 23.6 (g2on3: 65.4-66.0) | 64.97 (AmigaMerlin `glide2x`: 63.8-64.0) | **DGv 84 / 63 / 44** (Barton 3000+) | **-24.7 / -8.9 / -4.6 %**. CPU-bound: the no-AA gap is the host |
| 800x600x16 | 64.8 / 60.6 / 52.9 / 33.9 (g2on3 67.2) | 65.3 | ML21 800x600 AA 89 / 71 / 41 (Phenom) | CPU-bound |
| never measured | 640x480x16; 1024x768x32 none/4x (ML14 61.1 / 30.3); 1280x1024x16/32 (ML14 x32 54.3 / 22.9); 1600x1200 all | | | unmeasured |

Before g2on3 we lost to AmigaMerlin on this box (-2.6 %). g2on3 now beats AmigaMerlin's `glide2x` by 2.5-3.1 % (`perf_1217/g2on3/README.md`), so that loss is closed.

### Serious Sam TSE

| cell | ours (V) | published | verdict |
|---|---|---|---|
| 1024x768x32 | 42.6 / 32.0 / 16.7 / 6.6, at the box's own preset | DGv 104 none, 34 4x, at **Preferences = Speed** | -59 % / -51 %, but **NOT like-for-like** (different preset). The `serioussam2-...-speed` title exists in `v56k_bench.py` (PRESETS, around line 1904) and has never been run against this |
| 1024x768x16 | 47.9 / 43.6 / 26.0 / 12.6 | 3DC 50.7 (@1.0 GHz) / 80.2 (@2.6 GHz), 4x 34.6; RG 50.8 | 4x -25 %, preset unknown |
| never measured | 800x600x32, 1280x1024x16, 1600x1200x16, any `-speed` cell | | unmeasured |

### Other titles

| cell | ours (V) | AmigaMerlin `.124` | published | verdict |
|---|---|---|---|---|
| RtCW 1024x768x32 | 67.2 / 37.2 / 20.1 / 8.0 | **AmigaMerlin + Wicked3D 91.9** | none | **-27 % on the same box**, the largest same-box loss |
| CS 1.6 1024x768x32 | 56.1 (noisy: 50.5-77.7) / 66.5 (unproven) / 49.0 / 21.0 | 52.7-54.5 at 1280x960x32 | none | ahead |
| UT2003/UT2004 D3D | — | — | exist | unmeasured. D3D on vcr-kmd is one chip of four (`d3d-plan.md` G51, XL) |

AmigaMerlin has no AA numbers at all: AA does not engage on its Glide.

## 2. Ranked optimization candidates

### R1. Compressed textures where the picture allows (verified gain, low risk, a policy change)
- FXT1 alone turns every Q3 AA cell from a loss into a lead over X86: 1024x768x32 4x goes from 32.9 to 41.8 (+27 %), 2x from 61.7 to 77.3 (+25 %).
- `perf_1215/reinventfx` measured forced FXT1 at +9 to +35 %.
- The bench pins `r_ext_compressed_textures 0` for like-for-like rows (ground rule 11). The box's own `q3config.cfg` already asks for 1. So players already get this; only the published comparison rows do not.
- **Action:** publish the two rows side by side, uncompressed for like-for-like and compressed as the as-played speed. Extend compression to RtCW, TSE and UT99 where their textures allow it, each through a `--cvar` / `RETROGL_TEXCOMPRESS` cell and an `fbshot --clut` picture check.
- **Measurement:** dataset A cells with and without compression, same boot.

### R2. The fill-bound 32-bit gap of about 13-15 % (largest unexplained loss; cause inferred)

**What is verified:**
- Our 32-bit no-AA throughput flattens at about 104 M frame pixels/s: 1024 = 95.8 M, 1280x1024 = 104.5 M, 1600 = 104.4 M.
- X86 reached 120.7 M at 1280x1024 and RG 136 M, with the same 166 MHz card clock.
- Our Glide's raw 4-chip fill equals AmigaMerlin's: 1124.6 vs 1124.5 Mpix/s.
- In the Q3 1024x768x32 C profile (`perf_1216/glide094/ab_quake/prof_q3_c.report.txt`), 11 % of samples sit in `__grSstStatus` + `__grBufferNumPending`: the CPU is waiting on the card.
- So the deficit is in how each pixel costs bandwidth, not in submission.

**Candidates, cheapest first, all unproven:**
- **(a) Texture depth.** The bench pins `r_texturebits = {depth}`, so 32-bit runs download ARGB8888 textures (`__grTexDownload_Default_32_WideS` appears in the profile). Period "max quality" setups probably also ran 32-bit textures, but this is unknown. A/B `r_texturebits 16` against 32 at 1024x768x32 / 1280x1024x32 at cfg 5 and 7 to put a number on texel bandwidth. 16-bit textures halve texel reads. `FX_GL_FORCE_16BPP_TEXTURES` already exists. The cost is picture quality, so judge it with `fbshot --clut`.
- **(b) SLI band height.** Default in `gsst.c:1684-1689` is log2 5 (32 lines) at 768 lines or more, else 4. 3dfx's D3D HAL tuned 2PPC band 2 / column 32 for +6 MTexels/s (`G50.md`, `VH5/D3INIT.C:66-68`). `FX_GLIDE_SLI_BAND_HEIGHT` has never been measured (`scripts/3dfx/3dfxctl/DEPLOY.md:342`). Sweep 3, 4 and 5 at cfg 5, 1280x1024x32. Medium risk: it changes the SLI request vcr-kmd programs, so run it attended first.
- **(c) Scanout load.** Q3 cells ran at 120 Hz (640/800), 100 Hz (1024), 85 Hz (1280) and 70 Hz (1600), per the `MODE:` lines in perf_1215 aa_rounds. My estimate is that scanout takes under about 5 % of per-chip SDRAM bandwidth, so this is small. The 85 Hz A/B already waiting on the user would also answer it.
- **(d) SDRAM timing.** Compare `SSTH3_DRAMINIT0/1` and the memory clock we program against what AmigaMerlin's kernel writes on the Strange God board (vcr-kmd golden captures). Reading the registers back is harmless. Changing them is high risk and needs the user present.

Expected gain if (a) or (b) pays off: up to the 13-15 % gap at 1280/1600, and 7-14 % in the AA cells.

### R3. RtCW: 67.2 vs AmigaMerlin + Wicked3D 91.9 on the same box (-27 %), MEASURED 2026-12-19
- **The -27 % was not like for like.** Measured in one clean boot (`vcr-kmd/evidence/perf_1219/rtcw/README.md`),
  bilinear + compressed at 1024x768x16: ours 101.4, Wicked3D 118.0 (-14 %). At 32 bpp they tie (65-69).
- **The cause is our ICD's CPU path, not Glide or the card.** Wicked3D over OUR h5 Glide reads 117.6-118.2.
  Counted by the same Glide build, both send the same FIFO traffic (700 vs 708 KB of vertices), and ours
  never waits on the FIFO. Wicked3D culls backfaces on the CPU and draws front faces one at a time (7356);
  we send all 9693 and Glide discards 2302.
- **Trilinear is not trilinear here:** our ICD maps `GL_LINEAR_MIPMAP_LINEAR` to bilinear on the V5
  (`fxddtex.c`), so it is free for us and costs Wicked3D 10 %. That is an image-quality item of its own.
- **Corrections:** on our Glide, Wicked3D renders real 32-bit colour (Glide counters `bpp 32`). Its picture
  on vcr-kmd sits in the corner of a 1152x864 @ 60 Hz screen, because its own size table has no 1024x768.
- **Next:** cull backfaces in the ICD before emit and A-B it on this demo; then real trilinear on the V5.

### R4. Q2 4x at 1024x768x32: 51.5 vs ML14 60.7 (-15 %)
- Real 16-bit (`RETROGL_COLOR16=1`) reaches 76.9 at 1024x768 4x. The gap is the 32-bit colour path.
- Make COLOR16 the Quake II default on this card, which the dataset C picture evidence supports, or document the 32-bit cell as fill-bound like R2.

### R5. Swap-pending count 3 (verified, small)
- `FX_GLIDE_SWAPPENDINGCOUNT` 3 vs 1: Q3 640 +1.7 %, 800 +0.9 %, 1024 +0.2 % (dataset D).
- No risk to the picture. The cost is latency (up to 3 frames).
- Consider it as the box default for benchmarks only, not for play.

### R6. asm Glide (094g x86, `glide3x_h5_094g_x86_dfc09847.dll`): +0.5 to +1.4 % (verified, small)
Measured in `perf_1216/glide094/ab_quake/ab_report.txt`:
- Q3 640 +1.2 %, Q3 1024 +0.6 %, Q2 640 +1.4 %, Q2 1024 +0.5 %.
- Triangle-setup share falls from 7.2 % to 3.5 % of samples.
- Q3 frames are pixel-identical.

See section 4 for whether it can land.

### R7. Quincunx cost: -23 % at 1024x768x32, 0 % at 800x600x32, -5 % at 1024x16 (cause unproven)
- Source: `perf_1216/quincunx/README.md`.
- The pattern points at bandwidth or refresh at 1024x32, not at the filter's work.
- Its root cause is the 85 Hz A/B, which is waiting on the user.

### R8. CPU-bound titles (UT99, TSE)
- The UT99 no-AA gap to DGv is the Barton 3000+, not the driver: we beat AmigaMerlin on `.124`.
- TSE first needs a like-for-like `serioussam2:opengl-speed` cell before any optimization claim. It may simply be the preset.
- ICD-side CPU work does not apply: TnL reuse gave no gain and `MESA_NO_SSE` changed nothing (perf_1216). The CPU hidden-surface culler loses 3.7-14.5 % (perf_1215 reinventfx).

### R9. DOOM 3 AA
- 4x reads 7.1/8.0 fps at 640 and 3.0 at 1024 (`perf_1216` aa_lodbias).
- The AA LOD bias costs 3.9 % (auto -0.5) to 6.4 % (-1.0).
- Try 2x (cfg 6) at 640/800 as the playable AA cell.

### Not levers
- 2PPC for the D3D HAL: "2PPC is not the gap" (plan line ~822).
- 2PPC in Glide is already on (`gpci.c:1960`) for single-TMU combines. It is switched off for paletted textures (`distate.c:1565-1576`) and is moot for Q3's two-texture passes.

## 3. AA cells that can run unattended through `v56k_aa_round.py`

**Safe unattended:** stock cfg 6/7/8 rounds, the cfg 5 reference, and any `--only` / `--cells-file` subset.
- `DEFAULT_CELLS`:
  - Q3 640x32, 800x32, 1024x16, 1024x32, 1280x32, 1600x32
  - Q2 800x16, 1024x16, 1024x32, 1280x32, 1600x16
  - UT 800x16, 1024x16
  - TSE 1024x32, 1024x16
  - CS 1024x32
  - RtCW 1024x32
- These ran unattended in perf_1215 aa_rounds and the 2026-12-17 Quincunx batch, one setting per `safe-reboot.py` boot, with `SliAA` disarmed in a `finally`.
- Cells to add through `--cells-file`, each title starting with its `*_warm` row:
  - Q3 1280x1024x16, Q3 1600x1200x16, Q3 640x480x16 at cfg 8
  - UT99 1024x768x32
  - TSE 800x600x32, and the `-speed` preset at 1024x768x32
  - Q2 1600x1200x16 with `RETROGL_COLOR16`
  - DOOM 3 at cfg 6

**Refused unattended by the tool:** cfg 1, 3 and 4 (`REFUSED_CFGS`; cfg 1 froze the box on 2026-09-26).

**`--aaf` filter rounds:**
- **Attended first:** filters that write the scaler, PULSE and THOLD.
- **Unattended with `--filter-proven`:** only after an attended round of that exact filter and DLL ran clean. Quincunx rounds A/D/E/F and B2/C2 have done this, but only for DLL `13812fea`; 094g filter rounds 5/6 have not (freeze hazard 1).
- `FX_GLIDE_OSD*` and `FX_GLIDE_NO_CPU_EXTENSIONS` left in the box keys make the preflight refuse (`GLIDE_SWITCHES_NOT_STORED`).

**Waiting on the user, do not run:** D7/D6, the 85 Hz A/B, the Quincunx CRT verdict, and the Glide 094 DOOM 3 asm stage.

## 4. Why the Glide 094 asm DOOM 3 stage was left for the user, and can the asm build land without it?

**Why it was left (verified from `impl-glide094.md` section 7 hazard 2, section 8, and the ab_quake files):**
- It would be the first DOOM 3 run ever on an asm Glide. DOOM 3 takes paths the quake stage never touched:
  - the MMX LFB read path (`glCopyTexSubImage2D` through `grLfbReadRegion`, 1.9 % of the C profile);
  - partial-row 3DNow!/MMX texture downloads (the H9 32-bit partial-row bug is in both builds).
- A lost context reads as a speed-up, so a broken run can look like a win.
- The stage is `SUPERVISED=1` by design.
- It also needs a passing quake-stage `STAGE_OK` for the same host, asm DLL and ICD, and that file does not exist:
  - The first quake run reported PROBLEMS: 18 pixels in Q2 640x480x32 at (571,142)-(585,149) differ by 1 LSB.
  - The recheck with an asm-rounding tolerance read RESULT OK, but it did not change the files, so `STAGE_OK` was never written.

**Can it land for everything else?** Technically yes, but not as `.124`'s system `glide3x.dll`. Three things are missing:
1. **A fresh quake-stage run** under the tolerance rule, which writes `STAGE_OK`. Unattended and low risk; it is exactly what has already run.
2. **AA on the asm variant was never built or tested.** The MMX AA helpers `hwcAAReadRegion` / `hwcAAScreenShot` are in it, and rounds 4-6 used the C variant. Any AA cell must stay on the C DLL.
3. **A system32 install would push every Glide 3 title through untested asm routines:** DOOM 3, the ddglide titles (SS2) and the UT99/Deus Ex paths through g2on3. The overlay has never been run on the asm variant either. The fork branch is also not merged into `glide-devel-sezero`.

**Safe shape:** keep the C build `d2c099dc` as the system Glide. Stage the asm DLL game-local, beside `quake2.exe` and `quake3.exe` only, for cfg 5 (no AA). That is precisely what the quake stage proved. The payoff is +0.5 to 1.4 %, so it is worth doing only bundled with R5. It is not worth a DOOM 3 risk.

## 5. Verified vs inferred

**Verified (measured on `.124` or quoted from the publication):**
- Every number in the section 1 tables.
- The FXT1, COLOR16, swap-pending and asm deltas.
- The profile shares.
- The band-height defaults in `gsst.c`.
- The bench's texture pins (`fleetres_cfg` in `v56k_bench.py`).
- The refresh rates of the Q3 AA cells.
- The aa_round refusal rules.

**Inferred (not yet measured):**
- The ~104 M pix/s ceiling as the explanation for the 32-bit gap.
- R2's candidate causes (texture depth, band height, scanout, SDRAM timing) and their sizes.
- The cause of the RtCW gap.
- That the TSE gap is the preset.
- The Quincunx 1024x32 cost being refresh or bandwidth.
- That the UT99 no-AA gap is the host CPU.
- The Q2 1280x960 4x comparison (the published resolution is ambiguous).
