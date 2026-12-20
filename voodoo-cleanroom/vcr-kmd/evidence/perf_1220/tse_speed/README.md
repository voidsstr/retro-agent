# Serious Sam TSE at its Speed preset (queue H10 b, 2026-12-20)

The published rows that beat ours in TSE are DGv's: 104 fps without AA and 34 at 4x AA,
1024x768x32, on an Athlon XP Barton 3000+ (`../../perf_1205/TARGETS.md` §2.10, row 384). DGv
ran the same route as our bench, the first demo with `/dem_bprofile=1`, but at
Preferences = Speed. Every TSE row of ours had been at the box's own preset. This round runs both
presets in one boot (`run_tse.sh`, cells `cells_cfg5.json` / `cells_cfg7.json`).

- **Stack:** our system ICD 0.1.100 (`retroicd.dll` `aa5b20e2`) over system32's h5 Glide 094g C
  (`d2c099dc`), on vcr-kmd, 4 chips. `serioussam2:opengl-speed` sets `sam_iVideoSetup 0` for the
  run, and the bench puts the box's `PersistentSymbols.ini` back byte for byte.
- **cfg 5** (no AA), 09:10-09:33, no reboot, in the boot chain 2 was already in.
- **cfg 7** (4x AA), 09:50-10:10, its own clean boot. `safe-reboot.py` checked activation and
  armed the PXE hold. `v56k_aa_round.py` armed `Diag\SliAA = 1` (read back) for this round alone,
  then disarmed it with cfg 5 in its `finally` (`SliAA=0`, both cfg values 5, read back).

## Results (fps, 1024x768)

| cell | cfg 5, no AA | cfg 7, 4x AA |
|---|---|---|
| Speed, 32 bpp | 48.6, 49.6 (mean 49.1) | 18.8 |
| the box's own preset, 32 bpp | 42.3, 43.5 (mean 42.9) | 16.7 |
| Speed, 16 bpp | 54.5 | 30.8 |
| warm-up, Speed, 32 bpp (not counted) | 48.5 | 18.4 |
| DGv, Speed, 32 bpp (Barton 3000+) | 104 | 34 |

- **The preset is worth +14.5 % without AA and +12.6 % at 4x AA.** That is what the published
  rows had and ours did not.
- **It is not the gap.** Like for like (same demo, same preset) we read 47 % of DGv's number
  without AA and 55 % at 4x. `.124`'s CPU is an Athlon XP 2400+ at 2.0 GHz
  (`docs/fleet-inventory.md`), against DGv's Barton 3000+ at 2.17 GHz with twice the L2. That
  is a gap of maybe 10-20 % in a CPU-bound game, not 2x.
- **Without AA the frame is not fill.** 16 bpp is only +11 % over 32 bpp. At 4x AA it is:
  +64 %. So the no-AA gap lives on the CPU side: the game, our ICD, or our Glide. The other
  4x AA rows on this card read 22 (3DC, faster host) and 20.6 (3DC, a 1.0 GHz host), on another
  demo. Ours, 18.8, sits beside those. DGv's 34 is the outlier of the four.

## What it means for the queue

- TSE's like-for-like target is now measured: **49.1 against 104, and 18.8 against 34**. It
  stays a real deficit, and a profile comes before any fix. No frame profile of TSE on this stack
  exists yet. The next TSE cell is `RETROGL_PROF` at Speed 1024x768x32, split by module the way
  `../asm_rtcw/` and `../tlsfast/` split RtCW.
- The UBCOLOR gate (`../ubcolor/gate/`) runs TSE at the Speed preset too (`cells_tse.json`), so
  its `off` cells are a second reading of the 49.1 here, in another boot.
