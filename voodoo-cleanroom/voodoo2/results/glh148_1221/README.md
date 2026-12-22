# glh148_1221 - Hexen II's MiniGL on .243 (2026-12-21)

GLH2.EXE (Hexen II 1.11) as `Play Hexen II - Voodoo.bat` runs it: 640x480x16 over 3dfx's system
Glide 2 3.02.02 on the Voodoo 2. Two MiniGLs as `VOODOO\OPENGL32.DLL`: Quake II 3.20's `332ee07b`
(the library's until this check) and Kingpin's 1.48 `4cfb7da7`.

- `arm_*.log`, `results.csv`, `driver.log`: the timing, plan `../../plans/glh148_1221.sh`.
  1.48 averaged 28.9 / 23.1 fps against 24.7 / 20.1 in demo1 / demo2, and every run beat every
  332ee07b run.
- `shots_fixed/`: the picture check, plan `../../plans/glh148_shots_1221.sh`. Four runs of demo2
  with `+host_framerate 0.02`, frames written by our Glide 2's `FX_V2_SHOT`. `cmp_*.json` are the
  frame-by-frame comparisons (`--window 6`); the repo keeps frames 200 and 900 of each run and
  `f200_stock_m148_and_diffs.png`.
- `shots/`: an earlier picture check with the clock NOT fixed (two runs); only frame 60 of each
  is kept here.
- All frames: `~/.retro-fleet/v2-evidence/2026-12-21/glh148_1221/` on the dev host.

The verdict and the measurements are in `voodoo-cleanroom/voodoo2/README.md`
("Hexen II's MiniGL is 1.48 as well").
