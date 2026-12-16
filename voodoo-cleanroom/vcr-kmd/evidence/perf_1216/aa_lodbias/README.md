# 4x AA on the V5 6000: the cost of the AA texture-LOD bias, and DOOM 3 (2026-12-16)

Clean-room lane. ICD 0.1.93 r8 (`d72360b1`) over our h5 Glide (`104fa84`) and vcr-kmd, `.124`
(4 chips, Athlon XP 2400+), Glide `SSTH3_SLI_AA_CONFIGURATION` **7 = 4x AA, no SLI**, 32-bit, one
clean safe-reboot boot, `Diag\SliAA` armed for the round only (`run.sh`, `cells.json`, `cfg7/`,
`cfg7.log`): after the last cell `SliAA=0`, cfg 5 in both Glide keys, `SliAALive 0`, all read back,
kernel ring saved (348 KB). Unattended, as authorised on 2026-12-15.

## Quake III timedemo, 1024x768x32, uncompressed textures - `RETROGL_AA_LOD_BIAS`, A-B-A

| bias (0.1.93, applied only while AA is on) | fps | vs none |
|---|---|---|
| none (`0`) | 32.9 | - |
| `auto` (-0.5, r08 section 9) | 31.6 | -3.9 % |
| `-1.0` | 30.8 | -6.4 % |
| none again | 32.9 | |

A negative LOD bias picks finer mip levels, which is what un-blurs textures under a multi-sample
resolve; the price is texture bandwidth. The ReinventFX article prices LOD -1 / -2 at -9 % / -20 %
on its 2-chip Quincunx Smoother (r13 H2); here -1.0 costs 6.4 % at 4x on 4 chips. **Whether it looks
better needs eyes on the monitor:** a multi-chip AA framebuffer cannot be photographed (`vcrctl
fbshot` is refused under AA, and the engine's capture reads the framebuffer back, which this round
does not do). The 3dfx Control Panel offers none / auto / -1.0 / -1.5 (OpenGL tab, "Texture sharpness under anti-aliasing").

## DOOM 3 1.3 (stock exe), 4x AA

| cell | 4x AA | no AA (same build, `../../perf_1215/doom3_093/`) |
|---|---|---|
| 640x480, bump pass on (default `image_useNormalCompression 2`: unpaletted maps, the per-vertex term) | 7.1 | 12.1 |
| 640x480, bump pass skipped (`RETROGL_DOT3=skip`) | 8.0 | 13.2 |
| 1024x768, bump pass on | 3.0 | 9.5 (paletted maps, `nc 1`) |

Without AA DOOM 3 is CPU-bound on this Athlon; 4x AA makes every chip draw every sample of the whole
frame (no SLI split), so it becomes fill-bound: -41 % at 640x480, and 1024x768 is not playable.
2x AA (cfg 6: 2-way SLI x 2 samples) is the setting to try for DOOM 3 with AA.

r8 still had the two DOT3 defects the 0.1.93 audit found (fixed in r9/r10, `../../perf_1215/doom3_093/`);
these cells measure the cost of AA, and DOOM 3's default normal maps (unpaletted) never reached the
broken palette lookup.
