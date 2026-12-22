# aafilt: the video filter and the LOD dither under 4x AA (2026-12-21, `.124`, clean-room lane)

**Result.** Under cfg 7 (4x AA, four chips), point sampling the video output instead of the
default 2x2 box filter runs Quake III 640x480x32 **7.5 % faster**, Quake III 800x600x32 **15 %**,
Quake II 800x600x16 **15.7 %** and UT99 800x600x16 **2 %**. At 1024x768 the two are the same
speed: "Optimal" stops using the box filter at 1024 px wide. Turning the AA LOD dither off is
**2.6-3.6 % slower**. No default changes. Multi-chip AA cannot be photographed (`fbshot` is
refused under it), so whether point sampling looks as good as the box filter is a call to make
at the CRT.

## What was run

`run_round.sh`, one `v56k_aa_round.py --cfg 7` round on its own clean `safe-reboot.py` boot,
2026-12-21 19:41-20:37. `Diag\SliAA` was armed for this round only and disarmed with cfg 5 in a
`finally` (`round_cfg7.log`: `disarmed: SliAA=0 cfg(svc)=5 cfg(class)=5`). The stack was our
ICD 0.1.100 (`aa5b20e2`, game-local) over system32's deployed h5 Glide 094g (`d2c099dc`), with
UT99 on that Glide. `box_state_before.txt` and `box_state_after.txt` both read as found.

Every arm sets both switches in the game's own environment, so a value left in a registry key
cannot reach a cell. Each arm differs from A in one name:

| arm | `SSTH3_OVERLAYMODE` | `FX_GLIDE_LOD_SUBSAMPLE_DITHER` |
|---|---|---|
| A | 1 (Optimal, the default) | 1 (the default) |
| B | -1 (point) | 1 |
| C | 2 (Normal: the 4x1 tap at every width) | 1 |
| D | 1 | 0 |

## Results (fps; two interleaved runs per arm, plus a warm-up)

| cell | A | B | C | D |
|---|---|---|---|---|
| Quake III 640x480x32 | 76.6 / 76.6 | 82.3 / 82.4 | 82.4 / 82.4 | 74.6 / 74.6 |
| Quake III 800x600x32 | 46.8 / 46.8 | 53.8 / 53.8 | 53.8 / 53.8 | |
| Quake III 1024x768x32 | 32.9 / 32.9 | 32.9 / 32.9 | | 31.7 / 31.7 |
| Quake II 800x600x16 | 71.5 / 71.5 | 82.7 / 82.7 | 82.7 / 82.7 | |
| UT99 800x600x16 (Glide) | 54.47 / 54.32 | 55.64 / 55.38 | 55.52 / 55.46 | |

Warm-ups: Quake III 640 76.6, 800 46.8, 1024 32.9; Quake II 71.1; UT99 54.63.

## Why

- **The box filter** (`minihwc.c` `hwcInitVideo`): in cfg 7 below 1024 px, "Optimal" gives every
  chip the 2x2 box filter. That reads two source lines for every output line, and the second
  line stream comes out of the same memory the chips draw from. The Quincunx round
  (`perf_1216/quincunx`) priced that stream at -23 % at 1024x768x32. B (point) and C (the
  one-line 4x1 tap) both drop it, so they gain the same. C keeps the 4x1 tap's 16-bit un-dither.
- **The LOD dither** (`gtex.c` `grTexMipMapMode`): under AA, chips 1-3 draw every mipmapped
  texture at LOD offsets of +0.25, +0.5 and +0.75, which the merge averages into a +0.375 blur.
  With the dither off, every chip draws the LOD the game asked for. That is sharper but reads
  more texture memory, hence 2.6-3.6 % slower.

## What waits on the user

Look at the CRT:
- under 4x AA at 640x480 or 800x600, `SSTH3_OVERLAYMODE` -1 (point) or 2 (4x1) against 1
  (Optimal, the default);
- whether arm D's sharper textures are worth 3 %.

C is the safer candidate for 16-bit titles because it keeps the un-dither tap. If either is
preferred, the change is a default in our h5 Glide (fork) for AA configurations below 1024 px,
followed by a release gate.
