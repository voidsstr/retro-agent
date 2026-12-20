# ICD candidate 0.1.102-strips1: `RETROGL_STRIPS` (clean-room lane, 2026-12-20)

**Status: built and host-tested; the `.124` A-B round is queued behind H8 (`../after_h8.sh`).
No result yet - nothing below is measured on silicon.**

## What it changes

`fx_render_triangles_elts_batched` (fork `fxtris.c`) sends every 768-index chunk of an indexed
`GL_TRIANGLES` draw to Glide as `GR_TRIANGLES`: three vertices and a packet header per triangle
(112 bytes with RtCW's two-texture vertex), and the C triangle setup's copy loop per vertex. With
`RETROGL_STRIPS` on, `fxstrip_build` (fork `fxstrip.h`) cuts each chunk into runs in its own order:
a chain of at least N consecutive triangles that share edges the way a strip's do goes to Glide as
one `GR_TRIANGLE_STRIP` (one vertex a triangle after the first two), the rest as lists.

- Every triangle is drawn once, at its position, as a **rotation** of itself (same vertices, same
  winding). The table is installed only at raster index 0, i.e. smooth shading, so a rotation
  cannot show. Glide culls a strip in the chip with the ping-pong the GL strip rule needs; a list
  is culled on the CPU as before.
- Off (unset, `0`, an off word, an unknown value) is 0.1.101-cull3's renderer token for token.
  With `RETROGL_CULL` on, the list path runs (the two do not combine).
- `RETROGL_STRIPS=1`/`on` = chains of 4+ (`FXSTRIP_MIN_DEFAULT`, provisional); `2`..`64` = that many.
- The setting is logged at context creation and the totals at exit (`C:\retrogl.log`,
  `strip totals: ...`).

Fork `voidsstr/retro3dfx-gl` branch `retro3dfx-0102-strips` `920ded0` (on 0.1.101-cull3 `c5ffa25`),
built `opengl32_retail_v0.1.102strips1.dll` md5 `98837d9c` (GL_VERSION `[voodoo-cleanroom 0.1.102]`;
the release tag in `fxdd.c` stays 0.1.100). The DLL is not committed. Tests:
`tests/native/test_icd_strips.c`, `tests/python/test_icd_strips_source.py`.

## Why it might pay

On a grid of quads cut corner to corner (a patch row, a terrain tile) a strip sends one vertex a
triangle where a list sends three: the 4x30 grid in the native test is 248 indices as strips
against 720 as a list. RtCW at 1024x768x16 spends 16.9 % of its frame in Glide's
`_internal_trisetup` (`../../perf_1219/cull/prof_c16_ref.report.txt`). Whether the V5 6000's
triangle path is bound by the bytes it sends or by the CPU work per call is what
`../tris/` measures; this round measures what the games get.

## The round (`run_strips.sh`, `cells_strips.json`)

cfg 5, no reboot (H8's clean boot), the candidate staged as the system ICD by
`V56K_CLEANROOM_ICD`: Quake III and RtCW 1024x768x16 A-B-A-B (RtCW bilinear + compressed
textures + `nextdemo quit`, as `perf_1219/cull`), chain lengths 2, 4 and 8, RtCW at 640x480 and at
32 bpp; then frozen-frame pictures of Quake III `demo four` at frame 300 (`trishot.py`, no HUD),
strips off and on at 16 and 32 bpp, which should match pixel for pixel. 0.1.100 (`aa5b20e2`) goes
back afterwards.
