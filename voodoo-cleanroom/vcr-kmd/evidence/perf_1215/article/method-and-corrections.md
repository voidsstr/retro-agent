# Voodoo 5 6000 on the SpecPicks Retro Lab's open driver stack - method, driver work and corrections

Companion to the generated dataset (`v56k-open-drivers-dataset.md`, built by
`scripts/benchmarks/v56k_dataset.py` from the round directories - every number in
the tables comes from there, never from this page). This page holds what a table
cannot: how the runs were made, what the driver work changed and by how much, and
every correction. Each statement names the evidence it rests on (paths are in the
retro-agent repository, `voodoo-cleanroom/vcr-kmd/evidence/` unless stated).

## Test system

- **Host 2** of the lab: AMD Athlon XP 2400+ at 2004 MHz (SSE, no SSE2), 255 MB RAM,
  nForce2, Windows XP SP3 (the box's own published hardware record; `versions.json`
  in every cell directory).
- **Card:** 3dfx Voodoo 5 6000 AGP - a "Strange God" reproduction of the 2000 board
  that never shipped - with four VSA-100 chips, PCI `121A:0009` subsystem `0001121A`.
- **The open driver stack, every file built by the lab from source:**
  - `vcr-kmd`, the lab's own XDDM kernel driver pair for this card: display driver
    `vcrdd.dll` md5 `f8364ee6`, miniport `vcrmp.sys` md5 `a47e964c`;
  - an h5 Glide 3 built from 3dfx's 1999-2000 GPL source release (fork
    `retro3dfx-glide`), `glide3x.dll` md5 `0fa2da0a` (the "samemode" build, see
    correction 1);
  - a MesaFX 6.2.2 OpenGL ICD ("voodoo-cleanroom"): 0.1.89 md5 `d1bcbea3` for the
    2x/4x/8x rounds; 0.1.90 md5 `88cda2af` for the clean-boot no-AA reference and the
    second pass. 0.1.90 is 0.1.89 plus one opt-in switch (`RETROGL_COLOR16`), unset in
    every cell the two are paired in; in one boot, 0.1.89 and 0.1.91 (0.1.90 plus
    review fixes) ran Quake III at 147.4 vs 147.6 fps (640x480x32) and 122.1 vs 122.1
    (1024x768x32), and 0.1.91 reproduced 0.1.90's clean-boot 121.8. The dataset
    declares that pairing explicitly (`--same-icd-path`); every AA cost that uses it
    says so (`aa_rounds/icd_ab_089`, `icd_ab_091`, `icd091_cfg5`).
  - **The one file the lab did not build:** Unreal Tournament renders through Glide 2,
    and the lab has no Glide 2 of its own. Its rows run AmigaMerlin 3.1-R11's
    `glide2x.dll` (94,208 B, md5 `a0d0841a`, the same file listed in parts 3-4) over
    the lab's kernel driver.

## Method

- Each game's own benchmark: Quake III Arena 1.32c `demo four` (timedemo), Quake II
  3.20 `demo1.dm2` (timedemo), Unreal Tournament 436 `UTbench`, Serious Sam: The
  Second Encounter's timed demo, Counter-Strike 1.6 `cs16_bench.dem` (timedemo), Return to Castle
  Wolfenstein `wolfbench.dm_60` (`scripts/benchmarks/v56k_bench.py`).
- **Vsync off for the timed run only** (`FX_GLIDE_SWAPINTERVAL=0` in the game's
  process); the box's normal setting stays vsync on.
- **One discarded warm-up per title per boot** - a cold first run reads low.
- **Quake III comparison rows: textures uncompressed** (`r_ext_compressed_textures 0`,
  the game's own default) and the game's own texture filtering
  (`GL_LINEAR_MIPMAP_NEAREST`, bilinear), recorded in every log. Several period
  reviews ran trilinear; that difference is named wherever they appear.
- **Mipmap dithering off** (`FX_GLIDE_LOD_DITHER` 0 in the Glide registry key) - see
  driver work 2.
- **One anti-aliasing setting per clean boot**: `scripts/fleet/safe-reboot.py`, then
  the setting armed for that round only and disarmed (and read back) at its end
  (`scripts/benchmarks/v56k_aa_round.py`; `aa_rounds/*/round.json`). The first no-AA
  reference round ran in an existing boot, and Quake III read 7-18% lower there than
  in a clean boot (109.7 vs 121.8 fps at 1024x768x32; Quake II, Unreal Tournament and
  Serious Sam unchanged), so every table uses the clean-boot reference of the second
  pass; the first round stays in the raw data.
- **Counter-Strike 1.6 is not published.** Its runs of one cell climb run after run
  within a boot (50.5, 56.1, 77.7 fps; 103.9, 134.0) and span 50-134 fps across three
  boots: the demo is still paging on the box's 255 MB. No number is established, so
  the dataset flags it and no row is loaded.
- **The colour depth in every table is the depth the engine reported getting**, not
  the depth the run asked for (correction 2).
- What the card's settings mean, quoted from the driver: cfg 5 "Quad Chip, Fastest
  Performance" (no AA), cfg 6 "Quad Chip, 2-Sample AA", cfg 7 "Quad Chip, 4-Sample AA",
  cfg 8 "Quad Chip, 8-Sample AA".

## What the driver work changed (measured on this box)

1. **Mipmap dithering.** The Glide registry key, which the lab's Glide reads after
   the process environment and HKCU, held `FX_GLIDE_LOD_DITHER` = 1 ("MIP Map
   Dithering") from the old control panel. Quake III 1024x768x32 went from 97.5 to
   108.2 fps with it off (RtCW, Serious Sam and Quake II moved 7-12%). It is now off,
   and every benchmark run records all four Glide setting sources
   (`perf_1215/README.md`, `perf_1215/lod_dither_ab/`, `perf_1215/lod_dither_titles/`).
2. **FXT1 texture compression.** Asked for by Quake III (`r_ext_compressed_textures
   1`), the ICD stores S3TC requests as 3dfx's FXT1: 109.7 -> 116.7 fps at
   1024x768x32 (ICD 0.1.89), with slightly softer fine detail in matched frames. It
   is the box's default and can be switched off in the lab's 3dfx Control Panel
   (`perf_1215/icd089/`, `perf_1215/q3_compress/`).
3. **State shadow** (ICD 0.1.89, on by default): redundant Glide state changes are
   skipped; 107.8 -> 109.7 fps (+1.8%) in Quake III 1024x768x32
   (`perf_1215/icd089/`).
4. **The bright-yellow Quake III title screen** (a user report): at 15-32 bpp the
   VSA-100's colour lookup table is a per-channel table that the 3D overlay reads.
   Glide's same-mode DirectDraw step had left an 8-bpp desktop surface under the
   game, so GDI wrote its gamma-scaled palette into that table. Fixed in the kernel
   (`Diag\PalGuard`) and in a Glide build that keeps a true-colour desktop under
   the game; verified by reading the DAC's colour table during play
   (`colours_1214/README.md`, `colours_1214/hw/`).
5. **Anti-aliasing freezes** (September): every hard freeze in an AA session had
   the master chip pair's `cfgAALfbCtrl` READ_EN off; 3dfx's own miniports set it.
   With it set (2026-09-30) 2x, 4x and 8x run clean (`docs/v56k-benchmark-plan.md`).
   All three AA rounds of this campaign ended with the setting disarmed and the
   kernel's live-AA record clear (`aa_rounds/cfg{6,7,8}_*/round.json`).

## Corrections and retractions

1. **Every Quake II row ever published as "16-bit" was a 32-bit render** - on
   AmigaMerlin 3.1-R11 and on the open stack. Quake II 3.20 always requests 24-bit
   colour (`gl_bitdepth` only changes the desktop), and both ICDs map that request
   to 32-bit on a Voodoo4/5: 154 of 154 earlier logs print `GL PFD: color(32-bits)`.
   The site's 15 Quake II rows labelled 16-bit (each within noise of its 32-bit
   twin) are retired. Real 16-bit Quake II needs ICD 0.1.90's `RETROGL_COLOR16=1`
   (retro-3dfx `FINDINGS.md`, 2026-12-15).
2. **The "10% regression since October" was a setting, not the driver** - the
   mipmap dithering above. The October 104.2 fps row predates the game-config tuning
   (`perf_1215/README.md`).
3. **Bench rows named the wrong Glide.** The clean-room lanes' label said "over
   AmigaMerlin glide3x" whatever was installed; the md5 column was right (our h5
   Glide `0fa2da0a`). The label now comes from the DLL's own bytes.
4. **No anti-aliased frame could be photographed by the games themselves** on this
   stack: our Glide refuses a framebuffer read in multi-chip AA (such a read froze
   the box when READ_EN was off), so every AA screenshot the engines wrote is black
   or garbage and is flagged SUSPECT in the dataset - see the read-back experiment
   below.
5. **Quake III 640x480x32 ran faster with 2x AA (137.7 fps) than without (127.9).**
   Not explained; the dataset flags that cell "AA application unproven" and never
   compares it as like-for-like.

## The AA read-back experiment (2026-12-15)

The lab's Glide refuses a framebuffer READ in multi-chip AA unless the process sets
`RETRO_GLIDE_AA_LFB_READ=1`, because such a read froze the box in September while
the kernel left `cfgAALfbCtrl` READ_EN off. Since 2026-09-30 the kernel writes
READ_EN the way 3dfx's miniports did. With the opt-in, one AA setting per clean
boot, the engines' own screenshots were taken again (`aa_rounds/readback_cfg{6,7,8}_*`):

- **The box came through all three boots**, each disarmed and read back clean.
- **2x frames are real anti-aliased images**: against the no-AA frame of the same
  demo frame, edge energy (mean absolute neighbour difference) falls 13-15%
  (Quake III 640x480: 13.45 -> 11.65; 800x600 12.09 -> 10.59; 1024x768 11.43 ->
  9.81) and the stair-stepped edges are visibly blended
  (`article/aa_edge_crop_q3_640.png`).
- **4x and 8x frames are NOT the anti-aliased image**: they differ from the no-AA
  frame (a sub-pixel-shifted sample) but are exactly as sharp (Quake III 640x480:
  13.53 and 13.57 against 13.45) and show the same stair steps. The read returns a
  single chip's sample; the card combines the four chips' samples only in its video
  output. 4x/8x image quality therefore cannot be shown from a framebuffer capture
  on this stack - only described, or captured from the video signal.
- The dataset carries the 2x captures only; the 4x/8x captures stay in the evidence
  folder, labelled as single samples.
