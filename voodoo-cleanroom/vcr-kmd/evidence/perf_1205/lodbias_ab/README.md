# The ICD's forced LOD bias on `.124`: -0.5 cost RtCW 21% and Quake III 4% (2026-12-06)

- **Stack:** all-ours: our MesaFX ICD, our h5 Glide, and vcr-kmd. This is the OpenGL lane of the
  clean-room stack.
- **Board:** Voodoo 5 6000, 4 chips (cfg 5), FSAA off.
- **Run:** 1024x768x32 with vsync off (`--env FX_GLIDE_SWAPINTERVAL=0`). Published numbers are
  vsync off.
- **Tool:** `scripts/benchmarks/v56k_bench.py --titles rtcw:allours,quake3:allours`, through
  `run_ab.sh`.

| arm | ICD | `FX_LOD_BIAS` | Glide beside the game | RtCW | Quake III |
|---|---|---|---|---|---|
| A1 | 0.1.84 | unset (-0.5) | 38a891e8 | 52.5 | 94.0 |
| B | 0.1.84 | 0 | 38a891e8 | **63.6** | **97.5** |
| A2 | 0.1.84 | unset (-0.5) | 38a891e8 | 52.2 | 94.1 |
| `icd_0186` | **0.1.86** (default 0) | unset | 38a891e8 | 62.5 | 97.5 |
| `icd_0186_glide07c9` | **0.1.86** | unset | **07c96fd9** (= `.124`'s system32) | **63.9** | **97.5** |

**ICD 0.1.86 drops the forced bias** (`voodoo-cleanroom/CHANGELOG.md`): RtCW is +21.5% and
Quake III +3.7%. A bias of 0 is the spec's mip choice. The application's own
`GL_TEXTURE_LOD_BIAS_EXT` now stands, where the old code overwrote it at every texture setup.

**A measurement trap found on the way:** the bench's all-ours lane stages
`voodoo-cleanroom/out/glide3x_h5.dll` beside the game. In this worktree that file was the older
38a891e8 (the AA write-lock trace build), not the 07c96fd9 the box runs from system32. It
is now pinned to the box's copy (the old file is kept as `glide3x_h5_38a891e8_trace.dll`,
gitignored). The difference was small here (62.5 against 63.9). `unstage_local_glide`
removes the staged copy after a run; `.124` has no game-local `glide3x.dll` left.
