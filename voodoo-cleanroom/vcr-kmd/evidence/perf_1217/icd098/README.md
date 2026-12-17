# ICD 0.1.98 on `.124`: the new FXT1 encoder (2026-12-17)

**Lane: clean-room.**

| build | source | md5 | stamp |
|---|---|---|---|
| `opengl32_retail_v0.1.98-fxt1test.dll` (test build) | fork `retro3dfx-098-fxt1` `5dbd112` | `44e5ba3d` | 0.1.98 |
| `opengl32_retail_v0.1.98.dll` (release) | fork master `c52be77` | `c5816ebb` | 0.1.98 |

The two builds have the same imports (190) and exports (967), and no SSE2 instructions. Encoder
design and host metrics: [`../../../../docs/fxt1-encoder.md`](../../../../docs/fxt1-encoder.md).

## Picture

The picture is checked in `../d3ref/` (`run_uvid_fxt1e.sh`, `out/st_fxt1e_1700_098.txt`): the glass
t bias goes from -0.026 to 0.000.

Ordinary DOOM 3 frames from the same runs were compared with the llvmpipe reference
(`../d3ref/out/fxt1e_frames_vs_ref_098.txt`):
- the mean PSNR equals 0.1.97's: 31.22 against 31.25 dB;
- the per-frame differences are demo timing. Frame 5 of 0.1.98 is a different moment, with the gun
  in another pose;
- a zoomed crop shows no block artefacts.

## Speed and load (`run_098.sh`: cfg 5, one boot; 0.1.98-fxt1test first, then 0.1.97)

`load_cost.txt` gives each cell's wall time minus its demo seconds:

| cell | 0.1.98-fxt1test | 0.1.97 |
|---|---|---|
| DOOM 3 640x480 bump | 12.2 / 12.1 fps | 12.2 / 12.2 |
| DOOM 3 1024x768 | 9.6 | 9.6 |
| DOOM 3 face mode 640x480 | 12.0 | 12.1 |
| Quake III 1024x768x32, `r_ext_compressed_textures 1` | 134.3 / 133.8 | 133.4 / 133.6 |
| DOOM 3 load | 102-111 s | 96-114 s |
| Quake III load | 32 s | 31 s |

## The switch (`run_098_final.sh`, 12:40-12:51)

The release build ran DOOM 3 at 12.1 (warm-up) and 12.2 fps, and Quake III at 133.0, 134.2 and
133.8. `retroicd.dll` was then read back as `c5816ebb`. **`.124`'s system ICD has been 0.1.98 since
12:51.**
