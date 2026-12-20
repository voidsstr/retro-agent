# Quake III's 32-bit fill gap: 16-bit textures against 32-bit (2026-12-19, clean-room lane)

Research item R2 (a) (`voodoo-cleanroom/docs/research/v5-1219/02-speed-aa.md`): our 32-bit no-AA
throughput flattens at about 104 M frame pixels/s, where the published Voodoo 5 6000 rows reach
120-136 M at the same card clock, and our Glide's raw fill equals AmigaMerlin's. The bench pins
`r_texturebits` to the colour depth, so a 32-bit run downloads ARGB8888 textures, twice the texel
reads of 16-bit ones. This round puts a number on that: Quake III at 1024x768x32 A-B-A-B and
1280x1024x32 A-B, `r_texturebits 32` against `16`, uncompressed textures (the like-for-like
setting), ICD 0.1.99 over Glide 094 C, cfg 5 (4 chips, no AA), one clean boot.

`cells_tb.json`; run with `run_tb.sh` (`v56k_aa_round.py --cfg 5 --no-shots --cells-file
cells_tb.json`), log `round_tb.log`, rows `round_tb/<cell>/results.csv`.

## Results (2026-12-19 20:06-20:16, one clean boot)

Every row `ok`, `GL_LINEAR_MIPMAP_NEAREST` (Quake III's default bilinear), compression disabled,
and every cell's own log names the depth it ran with (`texture bits: 32` / `16`, read by the
bench since 593be5df - a row whose log disagreed would have been refused as
`wrong-texture-depth`).

| cell | res | `r_texturebits` | fps | frame pixels/s |
|---|---|---|---|---|
| q3tb_warm | 1024x768x32 | 32 | 121.8 | (warm-up) |
| q3tb32_a | 1024x768x32 | 32 | 121.4 | 95.5 M |
| q3tb16_a | 1024x768x32 | 16 | 129.5 | 101.8 M |
| q3tb32_b | 1024x768x32 | 32 | 121.0 | 95.2 M |
| q3tb16_b | 1024x768x32 | 16 | 130.4 | 102.6 M |
| q3tb32_1280 | 1280x1024x32 | 32 | 79.8 | 104.6 M |
| q3tb16_1280 | 1280x1024x32 | 16 | 89.7 | 117.6 M |

- **16-bit textures are +7.3 % at 1024x768x32** (A-B-A-B means 121.2 against 130.0; the two
  arms of each depth agree within 0.9 fps) **and +12.4 % at 1280x1024x32**, where the run is more
  fill-bound. So texel reads are a large part of the 32-bit cost: about half of the 13-15 % we
  lose going from 16- to 32-bit, measured this way.
- At 1280x1024 16-bit textures reach **117.6 M frame pixels/s**, against the 120-136 M of the
  published 32-bit rows and the ~104 M ceiling our 32-bit-texture runs flatten at. That says
  where to look (texture memory bandwidth: SDRAM timing, the TMUs' texel cache), not what the
  published rows ran: their `r_texturebits` is not recorded, and Quake III's default (0) lets the
  driver choose. The bench keeps pinning it to the colour depth, the like-for-like setting, and
  this round's `--cvar r_texturebits=16` rows are a diagnosis, not a benchmark row.
