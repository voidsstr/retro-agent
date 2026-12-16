# DOOM 3 on ICD 0.1.93: the stock exe runs, with bump mapping and two-sided stencil (2026-12-15)

The first hardware rounds of ICD 0.1.93 (fork `retro3dfx-093`, clean-room lane), which adds what
DOOM 3 1.3 needs and the VSA-100 lacks - cube maps, DOT3, two-sided stencil - plus CPU-side changes
(constant polygon offset in hardware, `glDrawElements` without the per-index loopback, the
`glPrioritizeTextures` dirtying). Design and research: `voodoo-cleanroom/docs/research/doom3-v5/`;
switches: `fxdoom3.h` in the fork; the change: `voodoo-cleanroom/CHANGELOG.md` 0.1.93.

Box and method as the 0.1.92 baseline (`../doom3/README.md`): `.124`, Voodoo 5 6000, 4 chips no AA
(cfg 5), Athlon XP 2400+, our whole stack (vcr-kmd, our h5 Glide `0fa2da0a`, the ICD as the SYSTEM
ICD), DOOM 3 1.3, `timedemo demo1 usecache`, Low spec, 32-bit, vsync off, one clean safe-reboot per
round (`v56k_aa_round.py`).

## Results

Round 2 (`r2_cfg5/`, build r4 `1f7cf2aa`; one boot, every arm in it):

| arm (stock `DOOM3.exe`) | 640x480 | 1024x768 |
|---|---|---|
| bump pass skipped (`RETROGL_DOT3=skip`) | **13.3** | **11.0** |
| bump mapping ON (`image_useNormalCompression 1`, one-pass DOT3 palette) | **12.1** | **9.7** |
| skipped, `r_useTwoSidedStencil 0` (each shadow volume drawn twice) | 12.9 | - |
| bump ON, `r_useTwoSidedStencil 0` | 11.7 | - |
| skipped, `RETROGL_TNL_COMPACT=0` | 13.3 | - |
| bump ON, `RETROGL_TNL_COMPACT=0` | 12.0 | - |
| (warm-up, skipped) | 13.1 | |

Against 0.1.92 (other boots, `../doom3/`): `DOOM3_V5.exe` - the start check patched out, so no bump
pass - read **12.7 / 10.7**. Round 1 (`r1_cfg5/`, build r1) ran that exe on 0.1.93 with the emulation
off (`RETROGL_EMULATE=0`): **12.9** with the hardware depth bias, **12.8** without.

What the A/Bs say (same boot):
- **The stock exe now starts** and takes the ARB path with every emulated extension:
  `...using GL_ARB_texture_cube_map`, `...using GL_ARB_texture_env_dot3`,
  `...using GL_EXT_stencil_two_side`, `ARB path ENABLED (ACTIVE)`, `Using two sided stencil`.
- **Two-sided stencil: +3.1 % (skip) / +3.4 % (bump)** - each shadow volume transformed once.
- **Bump mapping costs 9 % at 640x480 and 12 % at 1024x768** (the extra pass per light interaction),
  and with it on DOOM 3 is within 5 % of what 0.1.92 did WITHOUT it at 640x480.
- **Compaction (`RETROGL_TNL_COMPACT`) moved nothing** (13.3 / 13.3, 12.1 / 12.0) although it took
  1.8 million draws off other paths in the bump-on 1024 run - see below.
- The depth bias: 12.9 vs 12.8 (round 1) - within noise.

What the ICD said about the bump-on 1024x768 run (`retrogl_after_r2.log` - the ICD keeps one log per
process, so only the round's last run survives there):
- `doom3 totals: DOT3 draws 794785 with 790099 palette download(s) ... 107406 dropped (normal map not
  paletted ...); cube faces stored 36 (6 too large, dimensions only), 4750 cube draw(s) dropped;
  two-sided stencil draws 253373 walked twice over one transform`
- `tnl compact totals: ... 1733517 on Mesa's own range path, 621944 rebased, 1182258 gathered
  (1189858 chunk(s)), 0 per-index loopback; compacted draws: 206176077 indices, 82203964 unique
  vertices, 158248965 in their index ranges`

So: nearly every DOT3 draw downloads its own palette (the light texel changes from draw to draw);
12 % of the DOT3 draws fall on normal maps DOOM 3 did not palettize (they get no bump); about two
cube-sampling draws a frame (skies, reflections) are dropped.

## The vertex mode (round 4, `r4_cfg5/`, build r6 `f5dbebcc`)

One light direction per draw lit DOOM 3's player hand and weapon black (captures, below), so r6 made
`RETROGL_DOT3=vertex` the default: the light's cosine per VERTEX (the cube sampled at each vertex's
light vector) in the iterated alpha, the bump detail per draw in the palette. Same boot, 640x480:
bump skipped **13.3**, one direction per draw (`draw`) **12.0**, vertex **11.3**; vertex at 1024x768
**9.5**. The per-vertex cube lookup cost 6 % of the frame - r8 computes the term without a lookup
for a normalisation or constant cube (round 5).

## The release, r8 (round 5, `r5_cfg5/`, build `d72360b1`)

Same boot, stock exe: bump pass skipped **13.2** (640x480); bump mapping ON (`image_useNormalCompression
1`, the light per vertex, the bumps by palette) **11.3** at 640x480 and **9.5** at 1024x768; DOOM 3's
DEFAULT normal maps (no cvar - none paletted, every bump draw gets the per-vertex lighting alone, drawn
untextured) **12.1**. Against r6's vertex row (11.3 / 9.5) r8 also draws the 12 % of bump draws r6
dropped (DOOM 3's unpaletted flat normal map), with no frame-rate cost. The palette path still costs
7 % over the per-vertex-only path (11.3 against 12.1): each palette is rebuilt with a division per
entry - a reciprocal is the next step.

## The picture: matched-frame captures (`shots/`, `d3shots_093.py`)

The engine's own screenshots (`glReadPixels`, no AA) at command-buffer frames 300 / 900 / 1500 of
demo1. **The `wait` count includes loading frames, so two runs land a few demo frames apart** (the
imp's pose and the weapon's sway differ): `compare_shots.py`'s pixel counts cannot prove an exact
change - the skip capture against 0.1.92's own (`../doom3/shots/`) reads 51.7 dB, then 46.2 dB, then
22.8 dB as the runs drift. Judged by eye:
- `r5_bump_*` (one light direction per draw): the bump shading is there (darker, relief on the floor
  tiles and the imp), but **the player's hand and weapon are BLACK** - a curved, skinned model's light
  vectors are each in their own tangent frame, their mean points nowhere, N.L ~ 0 for the whole
  model. `r5_skip_*` lights them (no bump term at all).
- `r6_bump_vertex_*` (r6, `RETROGL_DOT3=vertex`: the light per VERTEX, the bump ratio per draw): the
  hand is lit again, the bump shading stays.
- `r5_bump_nocompact_*`: no visible difference from `r5_bump_*` beyond the drift.
- `r8_bump_*` (r8, the per-vertex term without a cube lookup for the normalisation cube): as
  `r6_bump_vertex_*`. `r8_default_*` (r8, DOOM 3's DEFAULT normal maps - none paletted, so every
  bump draw gets the per-vertex term alone, r7): the hand and the weapon lit, smooth per-vertex
  shading, no bump detail.

## Every other game: no change (round 3, `r3_cfg5/`, build r5)

The depth bias and the compaction are on in EVERY process. Quake II and Quake III, 1024x768x32,
4 chips no AA, one boot, A-B-A: Quake II **172.3 / 172.3 (both off) / 172.3**, Quake III (uncompressed
textures) **121.3 / 121.6 (both off) / 121.1** - neutral. (0.1.92 read 174.3 / 121.6 in another boot,
`../forcefxt1/`.) Quake III draws through locked arrays and a SLOPED polygon offset, Quake II in
immediate mode, so neither reaches the new paths - as designed.

## Files

- `cells_r1.json`, `run_r1.sh`, `r1_cfg5/`, `r1_cfg5.log` - round 1 (build r1 `56e7e964`, which
  advertised nothing - its extension block sat in an `#if 0`; the stock-exe cells failed to start, the
  bypass-exe cells ran).
- `cells_r2.json`, `run_r2.sh`, `r2_cfg5/`, `r2_cfg5.log` - round 2 (build r4 `1f7cf2aa`).
- `opengl32_retail_v0.1.93_r1.dll` (round 1), `_r4.dll` (round 2), `_r5.dll` (`e725ddca`, the release
  candidate: r4 with the compaction switch read in the driver beside the others).
- `retrogl_after_r2.log` + `split_retrogl.py` - the ICD's own lines per DOOM 3 process.
- `d3shots_093.py`, `run_shots.sh`, `shots/`, `compare_shots.py` - matched-frame captures (above).
- `retroicd_box_original.dll` (kept locally, not committed: `.gitignore`) - what `.124`'s `system32\retroicd.dll` held when the captures began:
  r4 (`1f7cf2aa`), which round 2 had staged - the rounds leave the staged ICD in place.
- `cells_r3.json`, `run_r3.sh`, `r3_cfg5/` - the Quake regression round (build r5).
- `cells_r4.json`, `run_r4.sh`, `r4_cfg5/`, `shots_r6.log` - r6 (`f5dbebcc`, the vertex mode).
- `opengl32_retail_v0.1.93_r7.dll` (`29a9a2f9`: an unpaletted normal map drawn with the per-vertex
  term), `_r8.dll` (`d72360b1`, the release: the term without a cube lookup for a normalisation or
  constant cube); `cells_r5.json`, `run_r5.sh`, `r5_cfg5/`, `shots_r8.log` - round 5 on r8.
