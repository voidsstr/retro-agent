# The never-measured V5 6000 matrix cells (2026-12-28, `.124`, clean-room lane)

The list in `voodoo-cleanroom/docs/remaining-work.md` ("Speed against the published rows",
"Matrix cells never measured"), run unattended through `v56k_aa_round.py --cells-file`: one AA
setting per clean `safe-reboot.py` boot, `Diag\SliAA` armed and read back for the AA rounds only,
disarmed with cfg 5 at the end of each (`cfg*_*.log`: `disarmed: SliAA=0 cfg(svc)=5 cfg(class)=5`,
`SliAALive 0` after every round). No shots (`--no-shots`). Counter-Strike: Source and DOOM 3 were
not run (dropped by the user on this card).

**Stack, the same on every row** (each cell's `versions.json` / `results.csv`; `summary.md`):
ICD 0.1.100 `aa5b20e2` (game-local `retrogl.dll`, staged from
`perf_1219/icd0100/opengl32_retail_v0.1.100.dll` = the box's own build), system32 `glide3x.dll`
094g C `d2c099dc`, `glide2x.dll` g2on3 `2902ff25`, `vcrdd.dll` `f0ab04f8`, `vcrmp.sys` `acded001`;
agent 1.106.2, Athlon XP 2400+ at 2004 MHz, 4 chips. Vsync off (`FX_GLIDE_SWAPINTERVAL=0`).
Quake III pinned uncompressed and bilinear (rule 11), Quake II 16-bit through `RETROGL_COLOR16=1`
(`GL PFD: color(16-bits)` in every log), TSE at the box's own preset (as dataset A).

Anchors against dataset A (`perf_1215/article/dataset_A_main.md`, 0.1.89/0.1.90, 12-15): Quake III
1024x768x32 121.2 / 61.7 / 32.8 / 12.9 (A: 121.8 / 61.7 / 32.9 / 12.9), TSE 1024x768x32
42.5 / 32.0 / 16.7 / 6.6 (A: 42.6 / 32.0 / 16.7 / 6.6). The stack has not moved these cells.

## Results (average fps; none / 2x / 4x / 8x = cfg 5 / 6 / 7 / 8)

| title | cell | none | 2x | 4x | 8x | published (targets.json `perf_1205`) |
|---|---|--:|--:|--:|--:|---|
| Quake III | 640x480x16 | 153.5 | 152.3 | 131.7 | **70.8** | 8x: VE 51.6 (P3-800) -> **+37 %** |
| Quake III | 1280x1024x16 | 131.5 | 65.5 | 37.1 | 17.0 | VE 84.1 / 52.2 / 24.6 (P3-800) -> +56 / +25 / +51 %; 8x unpublished |
| Quake III | 1600x1200x16 | 86.5 | 45.3 | 25.8 | 11.2 | SUD 87.0 none (Athlon XP 2600+) -> -0.6 %; VE 2x 34.7, 4x 15.3 -> +31 / +69 % |
| Quake III | 1600x1200x32 | 54.2 | 25.0 | 12.0 | 3.4 | SUD 63.0 none -> -14 %; VE 2x 29.8 (ML21 30.0) -> -16 %; ML21 4x 14.0 (Phenom 3.7 GHz) -> -14 %; 8x unpublished |
| Quake II | 1600x1200x16 (real 16-bit) | 119.5 | 58.2 | 34.9 | 15.4 | ML21 128 / 73 / 38 / 17 (Phenom II 3.7 GHz) -> -7 / -20 / -8 / -9 % |
| Quake II | 1600x1200x32 | 88.6 | 38.1 | 19.1 | 5.6 | none |
| TSE | 800x600x32 | 48.8 | 44.7 | 23.4 | 12.2 | RG 52.2 none (Athlon XP 1600+) -> -6.5 % |
| TSE | 1280x1024x16 | 41.7 (41.8 at rate 0) | 30.8 | 16.7 | 7.7 | RG 45.2 none -> -7.7 % |
| TSE | 1600x1200x16 | **33.3** (rate 0, `cfg5_tse_hz0`) | 21.3 | 11.7 | 5.1 | 3DC 42.1 none (Barton at 1.0 GHz; 46.5 at 2.6 GHz) -> -21 % |

Every number is one warm run after a `*_warm` of its title in the same boot. The 1600x1200x32 AA
cells and the Quake II 1600x1200 cells of dataset A were COLD (no warm-up); warm they read the same
(Quake III 54.4 / 25.0 / 12.1 / 3.4 cold, Quake II x32 88.7 / 38.1 / 19.2 / 5.6, Quake II real
16-bit 119.7 / 58.2 / 35.0 / 15.4 in dataset C).

Not like-for-like: the published hosts differ in CPU (noted), the TSE preset of RG / 3DC is not
stated, and ML21 is a 2010s Phenom. Quake III 640x480x16 at 2x keeps 99 % of the no-AA fps
(152.3 vs 153.5; at 32-bit dataset A had 95 %): the cell is CPU-bound at 16-bit, and no matched
screenshot was taken, so the fps alone does not prove 2x applied there (4x and 8x cost 14 % and 54 %
in the same boots, so the AA path itself is live).

## What went wrong once, and the fix

TSE 1600x1200x16 at cfg 5 (`cfg5_noaa/tse_1600x16`) is **refused, `wrong-mode`**: the launcher
persists the desktop's refresh as `gap_iRefreshRate` (FR_SE1HZ = 100 Hz on this CRT), the driver
offers no 100 Hz at 1600x1200, the engine's mode set got `DISP_CHANGE_BADMODE` and it ran its
640x480 recovery mode (49.5 fps of the wrong mode; `verify_mode` kept it off the table). 1280x1024x16
set fine at that rate. `v56k_bench.py`'s SeriousSam now takes `--cvar NAME=VAL` into the run's own
`+script` (test `test_serious_sam_takes_a_cvar_into_its_script_for_the_refresh_it_cannot_set`), and
the cfg 6-8 rounds plus the cfg 5 follow-up (`run2.sh`, `cfg5_tse_hz0`) ran TSE 1280x1024 and
1600x1200 with `gap_iRefreshRate=0` (the mode's default rate). With vsync off the rate does not move
the fps: 1024x768x32 42.4 (persisted 100 Hz) against 42.5 (rate 0), 1280x1024x16 41.7 against 41.8.

## Files

- `cells.json` (the cfg 6-8 list; cfg 5 ran it before the TSE refresh line was added), `cells_tse_cfg5.json`
- `run.sh` (cfg 5, 6, 7, 8) and `run2.sh` (the cfg 5 TSE follow-up), their logs `run.log`, `run2.log`
- `cfg5_noaa/`, `cfg6_2x/`, `cfg7_4x/`, `cfg8_8x/`, `cfg5_tse_hz0/`: `round.json`, one directory per
  cell (game log, `results.csv`, `versions.json`), the kernel ring of each AA round
- `summarize.py` -> `summary.md` / `summary.json` (every cell, status and stack md5s)

Not loaded into the specpicks DB and not published: that is the operator's decision.
