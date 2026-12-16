# impl-cubeface: `RETROGL_CUBEMAP=face` - DOOM 3's skies and reflections drawn on the card

Key: `impl-cubeface` · 2026-12-16 · ICD 0.1.94 experimental (clean-room lane) · fork
`voidsstr/retro3dfx-gl` branch `retro3dfx-094-cube` on fork master `975be02` (0.1.93 r8) ·
**NOT yet run on hardware** - the lead runs the round described in section 7.

Research this implements: `r03-cubemap-emulation.md` technique **T1** (exact per-face split with
per-face projective 2D textures; T2 as its fast path), `r01` sections 8 and 10.B, `r11` section 3.2.

## 1. What it is

0.1.93 advertises `GL_ARB_texture_cube_map` to DOOM 3 but samples a cube map only inside its DOT3
bump pattern (the palette lookup); every OTHER draw that samples a cube map - skies (`texgen
skybox`), reflections (`texgen reflect`: `GL_REFLECTION_MAP` texgen on S/T/R + a texture matrix),
item highlight shells, goggles - is dropped before T&L. On `.124` that was **4,750 draws** in the
1024x768 bump-on `timedemo demo1` (about two a frame; `doom3_093/README.md`).

`RETROGL_CUBEMAP=face` draws them on the card:

- **Storage.** Every cube face level the game specifies is ALSO stored as a hidden 2D texture
  object - one per face, name 0 (never in Mesa's name table, but on the shared texture list the fx
  texture manager's eviction walks), fed through the ordinary 2D path (`fxDDTexImage2D` with
  `GL_TEXTURE_2D`): it picks the texel format, stores it compressed when the game asked for
  compression (DOOM 3 asks DXT1 for cube images under `image_useCompression 1` -> FXT1) or under
  `RETROGL_TEXCOMPRESS=force`, keeps every mip level. It reaches texture memory only at its first
  face draw and is evicted like any texture. 0.1.93's system copy of the base level for the DOT3
  lookups (`fxcmStoreFace`) is made first and is untouched. The hidden faces are freed with the
  cube (`fxDDTexDel`) or at context teardown (`fxcfFreeAll`, before Mesa frees the shared state -
  that loop frees named textures without unlinking them from the list, so a later unlink would
  walk freed memory).
- **Classification.** `fx_check_IsInHardware` -> `fxd3_classify`: the DOOM 3 DOT3 pattern is decided
  FIRST, exactly as 0.1.93; then, only in face mode, a draw whose one unit holds a cube and whose
  other unit holds nothing or a 1D/2D texture, with no DOT3 combine anywhere, no two-sided stencil
  walk and no colour-sum pass, becomes `FXD3S_CUBE` when all six faces are stored, complete with the
  cube's own sampling parameters (synced onto the faces through `fxDDTexParam`) and not stale.
  Otherwise it is dropped exactly as before, counted by reason.
- **Rendering.** `fxDDChooseRenderState` routes every triangle of a face draw - unclipped, quads,
  frustum-clipped polygons - through tnl's generic tables to the face binner (`fxcube.c`). The
  render start reads each vertex's direction: (s, t, r) of the cube unit's coordinates after texgen
  and the texture matrix. **q is ignored**, as a cube-mapping GPU does: DOOM 3's reflection matrix is
  the transposed modelview, which leaves q = t.r + 1, possibly negative. The clip interpolation is
  wrapped so a frustum-clipped vertex gets its direction too.
- **Per triangle** (`fxcube.h`, the pure decisions):
  - **one face** (all three directions share the major axis): drawn as it is, its own vertices in
    their own order, with that face's **projective** coordinates in the cube TMU's slot: (s_h, t_h, q)
    = ((sc + |ma|)/2, (tc + |ma|)/2, |ma|) x 1/w, times one scale per draw (1 / the largest
    component, so the per-TMU W stays within an ordinary texture's range). The chip interpolates
    them in screen space and divides per pixel: `s_h/q = (sc/|ma| + 1)/2`, ARB table 3.21, at the
    perspective-correct direction - the same per-pixel lookup a GeForce 1-4 or Radeon makes, the mip
    level from the post-face (s, t) as the ARB spec asks;
  - **directions on different faces**: **split** along the face boundaries (r_i = +-r_j, linear in
    the direction and so in the triangle's clip-space barycentrics), Sutherland-Hodgman against each
    touched face's four planes. Each piece is drawn with its own face: exact per pixel, the
    period-correct seams of a non-seamless cube map, no extra fill. A cut on an ORIGINAL edge is
    always computed from that edge's two original vertices in element-index order, so the two
    triangles that share an edge cut it at bit-identical points (no crack, no double hit under the
    additive blends DOOM 3 uses). A piece vertex is made from the parent's three (clip coordinates,
    colours, fog, the other unit's coordinates x w - linear in the barycentrics, as Mesa's clip
    interpolation treats them) and projected like the emit; an original vertex is copied bit for bit.
  - **Why split and not r03's fallback**: a triangle across a face boundary sampled with one face
    smears that face's edge texels across the other faces' region - visible on large sky triangles
    (demo1's sky is 28 triangles spanning a 512^2 cube). The split costs CPU only on the few hundred
    triangles a frame that need it and keeps the picture exact; T2 (one face per triangle) is
    exactly the unsplit fast path.
- **Batching.** Triangles go to per-face bins (12 keys: face x {unsplit, split}; a bin holds 128
  triangles and is drawn early when it overflows, which can add a switch) and are drawn at the render
  finish, face by face: **at most six texture switches a draw** short of an overflow - when the state
  makes the order of the draw's triangles irrelevant (`fxcf_order_free`: additive blends, modulate, `DST_ALPHA,
  ONE` with alpha writes off, an opaque ordering depth test with writes; no stencil writes). Any other
  state (e.g. `blend blend`, or `DST_ALPHA, ONE` writing alpha) is drawn in SUBMISSION order,
  switching faces as they change.
- **Depth.** DOOM 3 draws its sky stages `GL_EQUAL` against the depth pass. Unsplit triangles are
  the depth pass's own vertices in the same order, so they keep the exact EQUAL. A split piece is set
  up by the chip from new vertices and may miss the stored depth by a few steps, so under EQUAL with
  depth writes off its batch is drawn `GL_LEQUAL` with `FXCF_SPLIT_BIAS` (16) steps toward the
  viewer, restored after (`fxcf_relax`).
- **The face texture setup** (`fxSetupTextureFace`): the unit's `_Current`/`_ReallyEnabled` are
  swapped, for that one call, to the hidden 2D face, and the ordinary texture setup runs - validation,
  download at first use, palette, clamp/filter/mipmap, the Napalm combine from the unit's own
  environment. The vertex layout gets per-TMU W for both TMUs and ST for TMU1 (`FXCF_HINT`); with the
  cube the only unit, both slots carry its coordinates (the face may land on either TMU); beside a
  non-projective 2D texture, that texture's slot gets its W made explicit.
- **Not drawn** (counted): points and lines of a face draw; flat shading, two-sided lighting, a
  polygon offset the chip's depth bias did not take, unfilled or stippled/smooth polygons
  (`cfRasterOK`); a face draw that needs software for any other reason is DROPPED, never sent to
  swrast (whose cube sampler would read the cube's own images, which hold only the base level).

## 2. Switch, markers, log, counters

| | |
|---|---|
| `RETROGL_CUBEMAP` | `0`/`off`: not advertised · unset/`skip`/`stub`: **default**, 0.1.93 exactly · **`face`**: this |
| markers (`fxcaps.h`) | `RETROGL_CAP:RETROGL_CUBEMAP=0`, `=skip`, **`=face`**, `RETROGL_DEFAULT:RETROGL_CUBEMAP=skip` |
| creation log | `doom3: ... RETROGL_CUBEMAP=face ...` |
| totals log (context destruction) | `cubeface totals: RETROGL_CUBEMAP=face - N cube draw(s) drawn on the card face by face (N in submission order ...), N triangle(s), N of them split ... into N piece(s), N face texture switch(es), N split batch(es) drawn LEQUAL 16 steps nearer under GL_EQUAL; N face level(s) stored as hidden 2D textures, N left stale; dropped: N draw(s) whose faces were not all stored, N flat/..., N needing software ..., N point/line(s), N triangle(s) without a face texture` |

The 0.1.93 `doom3 totals` line still counts `N cube draw(s) dropped` - in face mode it should read
(near) zero. The caps log line's buffer grew 1024 -> 2048: 0.1.93's table is already 1,257 bytes, so
the last markers never reached `C:\retrogl.log` (logging only; the panel reads the image).

With the default (`skip`) nothing new runs: no hidden texture is made, no draw reaches the binner;
the only change in that mode is the complete caps log line.

## 3. Cost: CPU against card

| item | CPU (Athlon XP 2400+) | card |
|---|---|---|
| per vertex of a face draw | ~20-30 cycles: read (s,t,r), major axis, the draw's max | - |
| unsplit triangle | ~150 cycles: 3 GrVertex copies (192 bytes), coordinates | the same triangle |
| split triangle | ~0.5-2 kcycles: up to 6 faces x 4 planes, a vertex per cut, a fan | 2-4 extra triangle setups; **no extra fill** (the pieces partition it) |
| per face per draw | one texture setup (shadowed Glide calls) + a scale pass over the bin | one texture source switch; a download at first use |
| per split batch under EQUAL | two depth-function + bias writes | - |
| uploads (load time) | a second stored copy of every cube face level in the fx format | - |
| memory | system: + the fx-format copy of every cube (any cube, drawn or not) | texture: only faces drawn; demo1's 512^2 sky ~1 MB as FXT1, ~8 MB as ARGB8888 with mips |

demo1 touches ~1-2 k cube-stage triangles a frame at most (r03 section 7: 1,036 glass + 28 sky
triangles + item shells): **well under 1 ms of a ~80 ms frame** - the per-pixel work stays on the
VSA-100. Expected fps: within noise of `skip` (the draws were dropped before; they cost fill now,
the same fill a real cube-mapping card spends).

## 4. Tests (retro-agent)

- `tests/native/test_icd_cubeface.c` (14, true source or `fxcube_pin.h` + `fxdoom3_pin.h`): the face
  word and the default; the face = `fxcm_select`'s over 200,000 directions; the planes bound each face
  and a boundary is one plane negated across it; (s_h/q, t_h/q) = table 3.21 at any scale and q <= 1;
  **the chip's per-pixel divide = GL's perspective-correct lookup** (80,000 samples on one-face
  triangles with random w); **the split is an exact partition** (piece areas sum to the triangle's,
  winding kept, every point of a piece on its face - 20,000 random triangles); a one-face triangle comes
  back as itself; **a shared edge is cut at the same bits from both triangles, at any slots** (a
  mutation that interpolates instead of cutting canonically fails it); a rejected face has nothing; the
  draw scale; the cube-unit decision table; the order-free decision both ways (DOOM 3's sky, shells,
  glass with and without alpha writes, `blend blend`, modulate, 2x modulate, opaque LESS/EQUAL,
  depth-only, stencil writes, SUBTRACT); the EQUAL relax rule.
- `tests/native/test_icd_doom3.c`: `face` is now a known word (`#ifdef FXCM_FACE`, so a 0.1.93 clone
  still passes); `fxdoom3_pin.h` re-pinned.
- `tests/python/test_icd_cubeface_source.py` (15): the pin; the switch word, default and marker; the
  caps buffer holds the table; `fxcube.c` in the build; the DOT3 pattern decided before face; the
  texture-map fallback relaxed only for the face draw's cube unit; a face draw needing software dropped;
  the routing and its drop before T&L; the interp wrapped after the projective switch and restored; each
  face set up through the ordinary path; the faces stored after 0.1.93's copy, only in face mode, the
  cube's faces freed before `fxDDTexDel`'s early return; the hidden textures on the eviction list, freed
  while the list is whole; the binner using the tested decisions; the counters reaching the totals
  line; the DOT3 path untouched.

## 5. Risks

1. **Never run on silicon.** The per-TMU W path is the one DOOM 3's light projection already uses on
   `.124`, but the hint enabling W for BOTH TMUs and ST1 on a single-texture draw is new.
2. **EQUAL speckle on split sky pieces**: if 16 steps do not hide them, raise `FXCF_SPLIT_BIAS`
   (`fxcube.h`); if the bias misbehaves, r03's T3 (alpha-masked faces, no split) is the fallback.
3. **Face orientation**: the table is pinned against `fxcm_select` (the one 0.1.93's DOT3 lookup
   uses) and the ARB spec; DOOM 3's `cameraCubeMap` rotates its faces on the CPU at load, so the ICD
   sees ordinary faces. A mirrored or rotated sky on the card means the table, not the split.
4. **Memory**: every cube (also DOOM 3's normalisation/ambient cubes) gets the second copy in system
   memory; texture memory only for drawn faces.
5. **Strips**: an unsplit triangle of a `GL_TRIANGLE_STRIP` draw is drawn as GR_TRIANGLES, where the
   depth pass drew a hardware strip - EQUAL invariance there is unproven (DOOM 3 draws only
   `GL_TRIANGLES`).
6. **Interior cut points** (where a cube corner ray pierces a triangle) are interpolated, not
   canonical: the pieces meeting there can differ in the last bit - a pixel at most.
7. **Fast-math**: bit-identity of shared cuts rests on the same code computing the same inputs (one
   `fxcf_edge_point`, sums of two equal products in either order); the host test runs without
   `-ffast-math`.
8. **Pre-existing, left alone**: 0.1.93 never frees a cube texture object (`fxDDTexDel` returns at
   `if (!ti)`), only its hidden faces are freed now; `glCompressedTexSubImage2D` into a face, or a
   sub-image into a compressed hidden level, marks that face stale (its draws drop, counted) instead
   of updating it.

## 6. Panel row (for the lead to add to `ctl_c_cubemap`)

`{ "On - skies and reflections drawn on the card, face by face", "face",
CTL_CAP_ICD("RETROGL_CUBEMAP", "face") }` - store `HKCU\Environment`, variable `RETROGL_CUBEMAP`.

## 7. Hardware test on `.124` (the lead)

Build: `out/opengl32_retail.dll` from branch `retro3dfx-094-cube` (stamped 0.1.94, identified by md5
- see the report). Box, method and harness exactly as `vcr-kmd/evidence/perf_1215/doom3_093/`: V5 6000,
4 chips no AA (cfg 5), our whole stack, the ICD as the SYSTEM ICD, stock `DOOM3.exe`, `timedemo demo1
usecache`, Low spec, 32-bit, vsync off, one clean safe-reboot per round (`v56k_aa_round.py`), the
0.1.93 r8 settings (`RETROGL_DOT3` default, `image_useNormalCompression 1`).

1. **Same boot, two arms each at 640x480 and 1024x768**: `RETROGL_CUBEMAP` unset (skip - must read
   0.1.93 r8's 11.3 / 9.5 within noise) and `RETROGL_CUBEMAP=face`. A third arm at 640x480 with DOOM
   3's default normal maps (no cvar; r8 read 12.1) is optional.
2. **The ICD's own lines** (`C:\retrogl.log`, one per process - keep each run's): at creation
   `doom3: ... RETROGL_CUBEMAP=face`; at destruction `cubeface totals:` - **cube draws drawn ~ the
   4,750 the skip arm drops at 1024x768** (the skip arm's `doom3 totals ... cube draw(s) dropped`),
   splits and pieces non-zero, face switches about <= 6 x draws (more in submission order, or where
   a face's bin overflowed its 128 triangles), every
   `dropped` count 0 or explained; the face arm's `doom3 totals ... cube draw(s) dropped` ~ 0. A
   non-zero `whose faces were not all stored` means a face level was not mirrored (look for its
   upload path); non-zero `needing software` names a state to investigate.
3. **The picture**: `d3shots_093.py` captures at the same frames for both arms (300 / 900 / 1500, plus
   frames where the outdoor glass `textures/glass/outdoor_glass1` (1,036 triangles, `env/gen2`), the
   sky `textures/skies/commoutside` (`env/cloudy`, 512^2) or a pickup item's highlight shell
   (`env/sheen`) is on screen). **Pass**: in the face arm the sky shows the cloudy cube through the
   windows and the glass carries its reflection, both where the skip arm shows nothing; seams only
   along face edges (period hardware has them); **no speckles/holes in the sky** (EQUAL on split
   pieces), **no bright pixels along triangle edges of the additive glass** (double hits), no sky
   that is mirrored, rotated by 90 degrees or swapped top/bottom.
4. **Exit**: the log ends with `fxMesaDestroyContext: done` (the hidden faces freed at teardown).
5. **What proves it worked**: the totals line shows the draws reaching the card with ~0 dropped, the
   captures show sky and reflections the skip arm lacks without artefacts, and fps stays within
   noise of the skip arm.
