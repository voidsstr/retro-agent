# R03: Emulating GL_ARB_texture_cube_map on a 2D-only VSA-100, for DOOM 3

Key: `r03-cubemap-emulation` · 2026-12-15 · research only (no repository code changed)

Stack examined: MesaFX 6.2.2 ICD 0.1.92 (local fork `retro3dfx-gl` at `a82c7e1`), h5 Glide 3
(local fork `retro3dfx-glide` at `e767d89`; the box runs our Glide `0fa2da0a`), vcr-kmd, and DOOM 3 1.3
(the staged library's pk4s plus id's GPL source, `id-Software/DOOM-3` at `a9c49da`).

**Legend.** `[F]` is a fact with a source. `[I]` is our inference or derivation. Confidence is
**H**, **M** or **L**. Paths below `fork-gl/` are
`/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl/`, paths below
`fork-glide/` are `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/`,
and paths below `d3src/` are the GPL source. Each `d3src/` reference is also given as a GitHub
permalink in the Sources section. `pak000:` means
`/mnt/retro-share/Files/Games-Library/Doom3/base/pak000.pk4`.

---

## 0. Bottom line

1. **A cube face is a 2D projective texture, so the VSA-100 can sample cube maps exactly. Only the
   choice of face has to move from the GPU to the CPU.** `[I, H]` For the face whose major axis is
   `ma`, the lookup is `s = (sc/|ma| + 1)/2`, where `sc`, `tc` and `ma` are signed copies of the
   direction's components (ARB spec table) `[F, H]`. That is a ratio of linear functions. With
   homogeneous coordinates `(s·q, t·q, q) = ((sc+|ma|)/2, (tc+|ma|)/2, |ma|)` and the
   per-TMU `q` that Glide already exposes (`GR_PARAM_Q0/Q1`), the card does the divide per pixel,
   perspective-correct. MesaFX already drives this path for DOOM 3's projected light textures
   `[F, H]`. Each face's region is a convex cone bounded by 4 planes that are linear in the
   interpolated vector. Clipping each triangle against those cones therefore reproduces per-pixel
   face selection exactly.
2. **Generic cube stages (reflections and skies): use the exact per-face split (T1), with an
   unsplit fast path.** A triangle whose 3 vertices fall in one face needs no split, because the
   cone is convex. The CPU cost is about 15 to 20 cycles per vertex plus about 500 to 1,000 cycles
   per *split* triangle. There is no extra fill. The result matches fixed-function cube mapping on
   GeForce 256 through GeForce4 and Radeon, including the period-correct seams. In demo1 these
   stages touch a little over 1,000 world triangles plus some item and goggle models, which is about
   0.5 ms a frame in the worst case. `[I, M]`
3. **The normalization cube map (the cube that matters most in the ARB path) should not be
   split. Replace it with a hemispherical gnomonic 2D texture (T6b).** DOOM 3 drops
   light-back-facing triangles (`d3src/neo/renderer/Interaction.cpp:55-80, 300-321, 379-381`)
   `[F, H]`. On flat geometry the tangent-space light vectors of the triangles that remain
   therefore point into the front hemisphere. Smoothed normals near a light terminator are the
   rare exception, handled per triangle `[I, H]`. One 2D texture
   addressed by `(x/z, y/z)` through the same per-TMU-`q` path then normalizes *exactly* for every
   direction within `atan K` of the normal. With K=8 that is 82.9°, and the error beyond it is
   ≤ 1/√(1+K²) in N·L. The cost is about 6 flops per vertex, 1 TMU, 64 to 256 KB of texture, no
   splits and no extra pass. A 6-face split would have to split **25-79 %** of lit wall triangles
   (our model, §A.2). The bump pass carries about 33k triangles a frame (one measured frame, §7),
   so that comes to roughly 1-10 ms a frame. It would also break DOOM 3's `GL_EQUAL` depth
   invariance in the bump pass. `[I, H for the math; M for costs]`
4. **But the normalization map is only worth emulating once DOT3 is emulated.** The ARB path uses
   the cube *only* as the input to `GL_DOT3_RGBA_ARB`, and draws the bump pass only when both
   `envDot3Available` and `cubeMapAvailable` are true (`d3src/neo/renderer/draw_arb.cpp:154`)
   `[F, H]`. The VSA-100 combiner has no cross-channel sum, so it has no DOT3 (`fork-glide/glide3x/h5/glide3/src/g3ext.h:124-148`,
   `gtex.c:1499-1510`) `[F, H]`. Which normalization form to use (per-pixel RGB, per-channel
   textures, or per-vertex L) depends on the DOT3 emulation the project picks. The cheapest win
   that needs no DOT3 is a per-pixel **flat-normal Lambert term**: a gnomonic texture holding
   `cos θ` in alpha. It must be opt-in and honestly named, because it ignores the bump map. `[I, M]`
5. **ambientNormalMap is a constant.** All six faces hold one value, `tr.ambientLightVector`
   (`d3src/neo/renderer/Image_init.cpp:429-447`, `RenderSystem_init.cpp:2132-2135`) `[F, H]`. Detect
   a uniform cube at upload and draw it as a constant colour. That is exact and costs nothing.
6. **Why per-pixel renormalization matters to DOOM 3, with numbers.** `[I, H]` DOOM 3 passes the
   *unnormalized* tangent-space vector to the light. That vector is affine across a flat
   triangle, so a per-pixel normalize is exact (`d3src/neo/renderer/tr_light.cpp:95-121`) `[F, H]`.
   Half of demo1's world surface area is in triangles of at least 8,192 sq units, roughly 128-unit
   right triangles (§A.1). Normalizing per vertex with Gouraud interpolation instead makes a
   light's hot spot on a wall 8-85 % darker, depending on triangle size and light distance (§A.2).
7. **Do not use the alternatives as the main path.** `[I, M-H]`
   - A software fallback through swrast picks the face exactly per fragment
     (`fork-gl/src/mesa/swrast/s_texture.c:1775-1847`). It would run per pixel on the CPU, over
     LFB reads, and is not viable.
   - Sphere maps are view-dependent, so they would be resampled every frame. They also have
     singularity and interpolation artifacts (Heidrich & Seidel 1998; SIGGRAPH 99 notes 11.2.1.4
     and 11.2.1.7).
   - Dual-paraboloid maps are view-independent, but they are only exact at the vertices and need 2
     passes or a hemisphere split. They have no advantage over the exact split.
   - The single-face-per-triangle approximation is fine only for tiny triangles, where it serves
     as T1's fast path.
8. **Risks to design for.**
   - **GL_EQUAL invariance.** Skies are `forceOpaque`, so their stages are drawn with GL_EQUAL
     (`d3src/neo/renderer/Material.cpp:1903-1905, 2244-2259`). A split sub-polygon is
     re-rasterized by the hardware setup from different vertices. Z is 28.4 fixed point in 32 bpp
     (`fork-glide/glide3x/h5/incsrc/h3regs.h:294`), so EQUAL is expected to fail on some pixels
     `[I, M]`, unmeasured. Draw split sub-polygons with LEQUAL plus a few-LSB bias toward the
     viewer.
   - **Per-TMU W range.** Scale each draw's homogeneous coordinates by one constant.
   - **Batching.** Sort sub-polygons per face only for order-independent blends.
   - **Other titles.** Advertising the extension can change their behaviour, so make it opt-in
     per title.
   - **Texture memory.** Skies are 512² cube faces: 8 MB at RGBA8 with mips, about 1 MB as FXT1.
9. **Can be tested today with no DOT3 work.** The 2-byte-bypassed `DOOM3_V5.exe` reads
   `cubeMapAvailable` from the extension string
   (`d3src/neo/renderer/RenderSystem_init.cpp:358-362`). If our ICD advertises cube maps, DOOM 3
   creates its cube images and draws skies and reflections. The bump pass stays off until DOT3
   exists. `[I, H]`

---

## 1. What DOOM 3 1.3 does with cube maps (the ARB back end, the one that runs here)

### 1.1 The start check, and what happens without cube maps

- `[F, H]` `R_CheckPortableExtensions` sets `glConfig.cubeMapAvailable` from
  `"GL_ARB_texture_cube_map"` and `envDot3Available` from `"GL_ARB_texture_env_dot3"`. It errors
  out (`#str_06780`) unless multitexture, combine, cube map and DOT3 are all present
  (`d3src/neo/renderer/RenderSystem_init.cpp:358-362, 527-529`). Our evidence log shows exactly
  this failure on .124
  (`/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3/README.md`).
- `[F, H]` `idImage::GenerateCubeImage` returns before creating a texture when
  `!glConfig.cubeMapAvailable` (`d3src/neo/renderer/Image_load.cpp:889-891`). With the 2-byte
  bypass, every cube image therefore stays unloaded and every cube stage binds nothing, which
  matches the evidence README ("cube-map stages draw nothing").
- `[F, H]` When cube maps are present, each image is uploaded as 6 faces with a full mip chain and
  `GL_CLAMP_TO_EDGE` (`Image_load.cpp:911-912, 935, 953`). The image's filter (`TF_LINEAR` or
  `TF_DEFAULT`) decides only whether the mips are used. `cameraCubeMap` images (`_forward`,
  `_back`, ...) are rotated and flipped into native face order on the CPU at load
  (`d3src/neo/renderer/Image_files.cpp:1087-1160`), so the ICD always sees ordinary
  `GL_TEXTURE_CUBE_MAP_*` face uploads. One more upload path exists: a "cube map animation"
  cinematic (rows = 6·cols) re-uploads faces with `glTexImage2D` (`Image_load.cpp:1967-1990`).

### 1.2 The interaction (bump) pass

On our 2-TMU card the ARB back end runs `RB_ARB_DrawInteraction`. The 3-TMU variant needs
`r_useTripleTextureARB` and at least 3 units (`draw_arb.cpp:438-457`) `[F, H]`. Per light and per
surface it draws:

| pass | what | units | state | source |
|---|---|---|---|---|
| 1 | light falloff → **alpha** | 0: falloff (object-plane texgen S/T/Q) | colour writes off | `draw_arb.cpp:97-138` |
| 2 | **bump · normalization cube (DOT3) → alpha × dst alpha** | 0: bump map (2D); **1: `normalCubeMapImage`, or `ambientNormalMap` for ambient lights**, texcoords = `localLightVector` (3 floats) | `GL_COMBINE` `DOT3_RGBA` (TEXTURE, PREVIOUS); blend DST_ALPHA, ZERO; colour writes off | `draw_arb.cpp:153-199` |
| 3 | diffuse × projected light colour, added weighted by dst alpha | 0: diffuse; 1: light projection (projective texgen S/T/Q) | blend DST_ALPHA, ONE; alpha writes off | `draw_arb.cpp:201-264` |

- `[F, H]` Pass 2 runs only if `glConfig.envDot3Available && glConfig.cubeMapAvailable`
  (`draw_arb.cpp:154`). With the bypass both are false, so lighting has **no N·L term at all**.
  The result is `diffuse · projection · falloff`, which is the "flat" look in our screenshots
  (`.../perf_1215/doom3/shots/`). GLS colour-mask semantics: `tr_backend.cpp:356-362`.
- `[F, H]` Interactions use `GL_EQUAL` for opaque surfaces and `GL_LEQUAL` for translucent ones
  (`draw_arb.cpp:497, 512`; the `GLS_DEPTHFUNC_LESS` bit maps to `GL_LEQUAL`, `tr_backend.cpp:257-264`).
- `[F, H]` The ARB path has **no specular** (Carmack, .plan 2003-01-29: "ARB (minimum extensions,
  no specular highlights, no vertex programs)"). The NV10, NV20 and R200 paths use normalization
  cube maps for the light vector and the half-angle vector (`d3src/neo/renderer/draw_nv10.cpp:254-259, 337-342`).
  Carmack lists "light and view vectors normalized with math, rather than a cube map" as one of
  ARB2's improvements.
- `[F, H]` The texcoords are `localLightVector = (L·T0, L·T1, L·N)` with `L = lightOrigin − xyz`,
  computed per vertex on the CPU and **not normalized**
  (`d3src/neo/renderer/tr_light.cpp:95-121`). Its z is the projection onto the vertex normal.

### 1.3 The two built-in cube images used by the bump pass

| image | contents | size and filter | source |
|---|---|---|---|
| `_normalCubeMap` | each texel = `128 + 127·normalize(dir)` | **32×32 per face**, `TF_LINEAR` (no mips used), RGBA8 = 24 KB | `Image_init.cpp:589, 596-640, 648-672, 1966` |
| `_ambient` (`ambientNormalMap`) | **every texel of every face** = `255·ambientLightVector` = (0.5, 0.115, 0.8925) | 2×2 per face, mipmapped | `Image_init.cpp:429-447, 1958`; `RenderSystem_init.cpp:2132-2135` |
| `_scratchCubeMap` | same generator as `_normalCubeMap` | 32×32 | `Image_init.cpp:1976` (used by tools such as envshot, not by the interaction passes) |

Kilgard's GDC 2000 notes say the same about the normalization map: "Cube map normalizes
interpolated (s,t,r) into RGB … 32x32x6 RGB8 cube map texture is sufficient" (GDC2K slides, p. 9)
`[F, H]`.

### 1.4 Material stages that bind cube maps, and how the ARB path draws them

`[F, H]` `texGen normal|reflect|skybox|wobbleSky` maps to `TG_DIFFUSE_CUBE`, `TG_REFLECT_CUBE`,
`TG_SKYBOX_CUBE` and `TG_WOBBLESKY_CUBE` (`Material.cpp:1289-1302`). `cubeMap` and `cameraCubeMap`
pick the image (`Material.cpp:1211-1222`). In the ARB path, `RB_PrepareStageTexturing`
(`d3src/neo/renderer/draw_common.cpp:80-247`) does the following:

| texgen | texcoords the ICD receives | source |
|---|---|---|
| `normal` (TG_DIFFUSE_CUBE) | the object-space vertex normal as a 3-component array | `draw_common.cpp:93-95` |
| `skybox` / `wobbleSky` | `xyz − localViewOrigin` (wobble: also rotated), computed per vertex on DOOM 3's CPU | `draw_common.cpp:96-98`; `tr_light.cpp:193-211, 218+` |
| `reflect` (TG_REFLECT_CUBE) | **fixed-function** `GL_REFLECTION_MAP_EXT` texgen on S/T/R, using the normal array, with texture matrix = transpose of the world modelview | `draw_common.cpp:193-245` (ARB2 uses vertex and fragment programs instead) |

- `[F, H]` In the common case (`SVC_IGNORE`), the stage colour goes to `glColor` and modulates
  the cube texture on unit 0, and unit 1 stays free. The four cube stages identified for demo1
  (`outdoor_glass1`, `commoutside`, `itemHighlightShell`, `zsgogs2`) all use a constant colour
  this way; none of them uses `vertexColor`. Only a stage that *also* uses vertex colours, with a non-white colour, adds a
  *white texture × constant* combine on unit 1 (`draw_common.cpp:887-930`). In MesaFX, a lone
  unit 0 maps to Glide TMU0. With both units enabled, GL unit 0 maps to TMU1 and GL unit 1 to
  TMU0 (`fork-gl/src/mesa/drivers/glide/fxvb.c:752-761`). The cube emulation must therefore work
  on either TMU.
- `[F, H]` Depth: opaque stages are drawn with `GL_EQUAL` and translucent ones with `GL_LEQUAL`
  (`Material.cpp:2244-2259`). Skies set `forceOpaque` "so transparent windows can draw on top of
  it" (`Material.cpp:1903-1905`; `pak000:materials/skies.mtr:78-91`), so **sky stages are drawn
  with GL_EQUAL**.

### 1.5 Inventory of the shipped data (pak000-007)

`[F, H]` These numbers come from parsing every `materials/*.mtr` in pak000 (overlaid with
pak005-007) for stages that name `cubeMap` or `cameraCubeMap`:

- **106 materials** have cube stages, **109 stages** in all. By texgen: **reflect 88**,
  **skybox 16**, normal 3 (shader demos only), wobbleSky 1 (shader demo), and 1 with no texgen
  (shader demo).
- Depth class, from a heuristic that follows DOOM 3's coverage rules (`Material.cpp:1884-1886,
  1903-1905, 2168-2190`): of the 88 reflect stages, **70 sit on translucent materials (LEQUAL)
  and 18 on opaque ones (EQUAL)**. **All 16 skybox stages are EQUAL.** `[I, M]` (the
  classification is heuristic)
- The shipped `env/` cube images and their face sizes (TGA byte sizes):

  | face size | images |
  |---|---|
  | 32² | generic |
  | 64² | gen1, gen2, nade, sheen, cylinder |
  | 128² | desert2, souls, mal_pipe |
  | 256² | act1, bland, desert, xcputest |
  | 512² | cloudy, hellsky2, hellsky4 |

  Many materials name cube images that do not ship (env/reactor, marssky, ...).
- **demo1 plays `maps/game/mc_underground`.** That string is in `pak000:demos/demo1.demo`. The
  map's `.proc` contains exactly two cube-stage world materials:
  - `textures/glass/outdoor_glass1`: 12 surfaces, **1,036 triangles**, `cubeMap env/gen2`
    (64²), `texgen reflect`, `blend gl_dst_alpha, gl_one`, translucent (`pak000:materials/glass.mtr:1-33`).
  - `textures/skies/commoutside`: 1 surface, **28 triangles**, `cameraCubeMap env/cloudy`
    (512²), `texgen skybox`, `blend add`, colour 0.75, forceOpaque (`pak000:materials/senetemp.mtr:5668-5682`).

  Dynamic models in the demo add some more. `itemHighlightShell` is `cubeMap env/sheen`,
  `texgen reflect`, `blend add` (`pak000:materials/weapons.mtr:879-889`). The demo references
  pickup models `w_pistol`/`w_shotgun2`, which wear that shell. It also references a zombie
  security model, whose `zsgogs2` goggles use `env/generic` and are translucent
  (`pak000:materials/monsters.mtr:3423-3445`). That these are visible is `[I, M]`.

### 1.6 Why DOOM 3 needs per-pixel renormalization

- `[I, H]` On a flat triangle with one tangent frame, `localLightVector(p) = M·(lightOrigin − p)`
  is **affine in p**. Perspective-correct interpolation of the unnormalized vertex vectors
  therefore gives the *exact* per-pixel light vector. One normalize per pixel (the cube lookup)
  makes N·L exact. Normalizing at the vertices and interpolating instead gives a vector that is
  both shorter and turned toward the far vertices.
- `[F, H]` demo1's world geometry is large where it counts. Of 96,685 world triangles parsed from
  `mc_underground.proc`, the median longest edge is only 22.6 units. Yet **half of the world's
  surface area lies in triangles of ≥ 8,192 sq units**, which is ~128-unit right triangles; 15.7 %
  of triangles have an edge ≥ 128 units and 3.7 % have one ≥ 256 (§A.1).
- `[I, M]` Model (§A.2): take a flat wall in 64- to 256-unit triangles, a point light 16 to 128
  units in front of it, a 300-unit radius and a linear falloff stand-in. Per-vertex normalization
  then makes the brightest spot **8-85 % darker** than exact per-pixel normalization: 45 / 21 / 8 / 3 %
  for 64-unit triangles at 16 / 32 / 64 / 128 units, and 85 / 72 / 50 / 27 % for 256-unit
  triangles. This is the classic disappearing hot spot. The pouët discussion of cube-less hardware
  agrees that skipping normalization only works with "pretty fine geometry" (pouët topic 6306,
  2009) `[F, M]`.

---

## 2. What our stack has, and lacks, today

### 2.1 VSA-100 and h5 Glide 3

- `[F, H]` **No cube textures and no DOT3.** A case-insensitive search of the h5 Glide sources
  finds "cube" only in a comment (`fork-glide/glide3x/h5/glide3/src/gsst.c:1342`), and finds no
  "dot3".
- `[F, M]` The Napalm combine extension takes operands `a`, `b`, `c` and `d`, mode functions for
  `a` and `b` (`ZERO`, `X`, `1−X`, `−X`, `X−0.5`), invert flags for `c` and `d`, and a shift
  (`g3ext.h:124-148`; the signature at `gtex.c:1499-1510`). That reads as
  `(f_a(a) + f_b(b))·c + d`, evaluated independently per channel. `[I, H]` No term sums across
  R, G and B, so neither the TMU combiner nor the colour combiner can form a dot product.
- `[F, H]` **Per-TMU projective W exists**: `GR_PARAM_Q0`/`Q1` (`glide.h:425-427`), driven by
  `GR_STWHINT_W_DIFF_TMU0/1` (`gglide.c:4635-4660`).
- `[F, H]` Textures can be up to 2048² (`GR_LOD_LOG2_2048`, `g3ext.h:172`) with aspect up to 8:1
  (`glide.h:181-187`). Formats include `ALPHA_8`, `INTENSITY_8`, `P_8` with a palette
  (`glide.h:354-376`), and FXT1 (`g3ext.h:159`).
- `[F, H]` The iterators are start value plus X/Y gradients. Colour is 12.12, s and t are 14.18,
  w is 2.30, and **Z is 28.4 in 32 bpp**. The chip still has a gradient-register triangle
  interface (`startZ`, `dzdx`, `triangleCMD`) next to the packet-3 hardware setup path
  (`fork-glide/glide3x/h5/incsrc/h3regs.h:291-351`; `h3gdefs.h:184-226`).
- `[I, M]` Gouraud colour has no per-pixel divide (12.12 start+gradient), so it is affine in
  screen space; only s, t and w are divided per pixel. A secondary history page claims Voodoo
  colour was perspective-correct. That claim is unverified here. If colour is affine, a light
  vector passed as vertex colour picks up a further error on walls seen at grazing angles, and a
  texture-based normalization does not.

### 2.2 MesaFX 6.2.2 (our ICD)

- `[F, H]` `fxDDInitExtensions` advertises no cube map and no DOT3
  (`fork-gl/src/mesa/drivers/glide/fxdd.c:1906-2047`). Mesa's table has
  `GL_ARB_texture_cube_map` and `GL_ARB_texture_env_dot3` off by default and
  `GL_NV_texgen_reflection` **on** (`fork-gl/src/mesa/main/extensions.c:67, 71, 147`).
- `[F, H]` Every texture path accepts only 1D/2D targets:
  - `fx_check_IsInHardware` falls back on anything else (`fxdd.c:2128-2134`).
  - `fxDDTexBind`, `fxDDTexParam` and `fxIsTexSupported` return early for other targets
    (`fxddtex.c:253, 312, 775-778`).
  - Each texture object owns **one** Glide texture (`tfxTexInfo`, `fxdrv.h:288-330`).
- `[F, H]` **Projective texcoords already reach the card.** With `SETUP_PTEX`, the emit writes
  `tmuvtx[n].oow = (1/w)·q` and `sow/tow = s·scale/w` (`fxvbtmp.h:208-226`). The clip interpolator
  carries all three slots perspective-correctly (`fxvbtmp.h:255-345`). The driver's own comment
  says "Tdfx handles projective textures nicely" (`fxvb.c:676-683`). DOOM 3's light-projection
  pass (S/T/Q texgen, `draw_arb.cpp:240-245`) renders correctly on .124 today (evidence README).
- `[F, H]` Render plumbing: a non-zero raster index routes primitives through per-triangle
  `rast_tab` functions (`fxtris.c:1311-1366`). Mesa's clip template is a Sutherland-Hodgman
  `POLY_CLIP` with driver `interp` callbacks (`fork-gl/src/mesa/tnl/t_vb_cliptmp.h:31-80, 160-200`).
  Both are natural hooks for a face splitter.

### 2.3 Mesa core already has cube maps in software

- `[F, H]` Storage is `Image[MAX_FACES][levels]` (`fork-gl/src/mesa/main/mtypes.h:1136-1142, 1182`).
  Each face is mipmapped as a 2D image (`texstore.c:3362-3371`). Completeness checks require
  square faces of equal size (`texobj.c:356-366, 513-543`).
- `[F, H]` swrast picks the face **per fragment** with the spec table and
  `newCoord = (sc/ma + 1)/2` (`s_texture.c:1775-1847`), then samples that face as 2D
  (`s_texture.c:1851-1993`).
- `[F, H]` But swrast takes the mip LOD from the derivatives of the raw `(s,t,q)` and face 0's
  size (`s_span.c:400-460`). The ARB spec instead says the derivatives should be "evaluated for
  the u and v parameters based on the post-face determination s and t". The per-face projective
  path in §3 gets that right in hardware. `[I, M]`
- `[F, H]` tnl already implements `REFLECTION_MAP` (`build_f3`: per vertex, normalize the eye
  vector, then `u − 2(n·u)n`) and `NORMAL_MAP` (copy the eye-space normal)
  (`fork-gl/src/mesa/tnl/t_vb_texgen.c:177-200, 252-314`).

### 2.4 Why "turn on the extension and let swrast fall back" is not an option

`[I, H]` With `FX_FALLBACK_TEXTURE_MAP`, every fragment of every cube-mapped primitive goes
through swrast: per-fragment face selection, bilinear sampling, and span writes to the LFB with
read-modify-write of depth, stencil and colour. Our profile already shows 1.9 % in
`grLfbReadRegionOrigin` with *no* such fallback (`.../doom3/prof_doom3v5_640.report.txt`). At
hundreds of cycles per fragment, a full-screen sky alone is tens of milliseconds a frame.

---

## 3. The key fact: a cube face is a projective 2D texture

`[F, H]` The ARB spec gives, for a major axis `ma`, `s = (sc/|ma| + 1)/2` and
`t = (tc/|ma| + 1)/2`, with `sc`, `tc` and `ma` taken from the table (+X: sc = −rz, tc = −ry,
ma = rx; and so on). The spec also notes that "q … merely scales the vector without affecting the
direction" (ARB_texture_cube_map, §3.8.10 and the face table).

`[I, H]` Derivation:

- **Projective form.** On face F, take `q_F = |ma|`, which is a signed copy of one component and
  is positive over F's region. Then `s_h = (sc + q_F)/2` and `t_h = (tc + q_F)/2` are **linear in
  r**, and `s = s_h/q_F`. The hardware interpolates `s_h/w`, `t_h/w` and `q_F/w` linearly in
  screen space and divides per pixel. The result is `sc(p)/|ma(p)|` for the exact
  perspective-correct `r(p)`, which is the same arithmetic a cube-map unit performs per pixel.
- **Face regions.** Region F is `{ma ≥ |other1|, ma ≥ |other2|}`, the intersection of 4
  half-spaces through the origin. These are linear in r and therefore linear in the interpolated
  vertex attribute. A face boundary crosses a triangle along a straight line, and the triangle can
  be cut there with the same Sutherland-Hodgman machinery Mesa uses for the frustum. The
  difference is that the plane value is computed from the texcoord, not the position.
- **Convexity gives a free fast path.** Each region is a convex cone. If all three vertices lie in
  F, every interpolated vector does too, so no split is needed.
- **But a triangle can cross a face that none of its vertices is in.** Example: (1, 0, 0.99) is
  in +X and (0, 1, 0.99) is in +Y, but their midpoint (0.5, 0.5, 0.99) is in +Z. Reject faces
  per plane instead: F is touched only if each of its 4 plane functions is ≥ 0 at *some* vertex.
  Only 6 distinct functions exist (`rx±ry`, `rx±rz`, `ry±rz`), so the test is sign-mask
  arithmetic.
- **Only gnomonic (central) projections survive projective interpolation exactly.** The direction
  is homogeneous of degree 0 in r, and only a ratio of linear forms reproduces that after linear
  interpolation. Sphere, paraboloid and octahedral maps are not ratios of linear forms in an
  unnormalized r, so they are exact only at the vertices. That is why the cube (6 gnomonic faces)
  and a single wide gnomonic face (§4, T6b) are the right tools on a fixed-function rasterizer.
- **Range scaling.** Homogeneous coordinates can be scaled by any positive constant that is
  uniform across a triangle. In practice use one constant per draw to keep the per-TMU W within
  Glide's comfortable range, for example 1/light-radius for light vectors. For skybox vectors,
  `|r|/w ≈ 1` already, since r = vertex − eye. `[I, M]`: the exact Glide and VSA-100 tolerance
  for per-TMU W ranges is unmeasured.

Prior art for "subdivide so each piece uses one face, then use projective texturing" is
Microsoft's general-environment-mapping patent (US7161595B2, priority 2000-11-30). Its background
reads: "If an object has reflections that point to more than one texture image of the cube
environment map, the object is subdivided into pieces, each of which generates reflection vectors
that point to only one texture image… that texture image can be mapped onto the object using
projective texturing" `[F, H]`. Heidrich & Seidel (1998, §2) name the same difficulty: "it is
difficult to decide which of the six images to use … interpolation of texture coordinates is
difficult for polygons containing vertices in more than one image" `[F, H]`. With projective
coordinates and cone clipping, that difficulty becomes a bounded amount of CPU geometry work.

---

## 4. Techniques: how, CPU, GPU, quality, fit

Cycle counts assume the Athlon XP 2400+ at 2004 MHz, scalar SSE1 or x87 at about 1 flop per
cycle, and a Glide hardware-setup submit of ~150-300 cycles per triangle. That setup cost is
inferred from `_internal_trisetup` taking 6.7 % of samples; it is not a measured per-triangle
cost. All cycle counts are `[I, L-M]` estimates until profiled on .124.

### T1: exact per-face split with per-face projective 2D textures (recommended for generic cubes)

- **How (in MesaFX):**
  1. **Texture storage.** Advertise `GL_ARB_texture_cube_map` behind a switch. Give each cube
     texture object 6 Glide textures, one per face with its own `GrTexInfo`/`MemRange`, mipmapped,
     `CLAMP`. Alternatively use one atlas texture of 1×8 or 2×4 slots, which is
     power-of-two with aspect ≤ 8:1.
  2. **Emit.** For the cube TMU, write `r/w` (rx, ry, rz times oow) into that TMU's
     (sow, tow, oow) slots with `SETUP_PTEX`. Mesa's frustum clipper then interpolates them
     correctly (`fxvbtmp.h:255-345`).
  3. **Raster.** With a new raster bit (`FX_CUBE_BIT`), the triangle function does this for each
     triangle:
     1. Look up the face and 6 sign bits per vertex, precomputed in the emit.
     2. If all 3 vertices are in one face, copy them to scratch, convert the slots to that face's
        `(s_h, t_h, q)` (3 MAD), and append to that face's batch.
     3. Otherwise, for each face that is not rejected by the sign masks, clip against its 4
        planes. Lerp every GrVertex field in screen space; x, y, ooz, oow and the TMU slots are
        all screen-linear. Convert the polygon to the face's coordinates and append it as a fan.
  4. **Flush.** At primitive end or on a state change, bind each face's texture once and
     `grDrawVertexArray` its batch.

  Vertices are copied rather than edited in place, because a shared vertex can sit in different
  faces for different triangles.
- **CPU:**
  - **Per vertex:** ~15-20 cycles (3 fabs, 2-3 compares, 6 adds for the sign mask). It can be
    vectorized 4-wide with SSE1 `andps`/`cmpps`/`movmskps`.
  - **Unsplit triangle:** ~100-150 cycles for 3 vertex copies, conversion and batching.
  - **Split triangle:** ~500-1,000 cycles. Each new vertex is ~16 lerps (~30-50 cycles), and the
    2-4 extra Glide triangles cost ~150-300 cycles each.
  - **Reflections only:** add Mesa's existing reflection texgen, normal transform and texture
    matrix, ~60-120 cycles per vertex.
- **GPU:** **no extra fill**, because the pieces partition the triangle. A split triangle costs
  2-4 extra setups and ~40-50 bytes of FIFO per extra vertex. Texture memory is the same as a real
  cube map.
- **Quality vs a DX8 card:** `[I, H]` identical to fixed-function cube mapping on GeForce 256
  through GeForce4 and Radeon:
  - The face is chosen exactly per pixel. Only pixels exactly on a boundary differ, in their
    tie-break.
  - The LOD comes from per-face coordinates, which is what the ARB spec asks for.
  - Face edges show seams. Before 2009 every implementation treated faces "as an independent
    two-dimensional texture", which "often has the effect of producing seams"
    (ARB_seamless_cube_map overview) `[F, H]`.
- **Risks:**
  1. **GL_EQUAL invariance.** The hardware sets up each sub-polygon from new vertices (packet-3
     setup, Z 28.4 at 32 bpp, float32 ooz ulp ≈ 1 LSB near 2^24), so its Z can differ from the
     depth pass by ±1-several LSB. Mitigation: while drawing split pieces in an EQUAL pass, use
     LEQUAL plus a bias of −k LSB, with k ≈ 4-16. DOOM 3 uses `r_znear` 3 and an infinite-far
     projection (`d3src/neo/renderer/RenderSystem_init.cpp:79`, `tr_main.cpp:892-942`) `[F, H]`.
     With 24-bit Z, 16 LSB is then about 0.003 units at a distance of 100 units, 0.08 at 500, 0.32
     at 1,000 and 1.3 at 2,000 `[I, H, arithmetic]`. Unsplit triangles keep exact EQUAL.
     Fallback: a Glide extension that draws a piece with its **parent's Z gradients** through the
     gradient-register interface (`h3regs.h:291-351`). `[I, L]`: this needs exact knowledge of the
     iterator arithmetic.
  2. **Cracks and double hits under additive blends.** Compute each split vertex once per edge,
     in canonical vertex order, so neighbours produce bit-identical points. The top-left fill rule
     then keeps shared edges single-hit.
  3. **Batch order.** Batching per face is only safe for order-independent blends: add, modulate,
     and DST_ALPHA,ONE. Those cover every DOOM 3 cube stage in demo1. `blend blend` stages must
     keep submission order.
  4. **Per-TMU W range.** Use per-draw uniform scaling (§3).
- **Fit:** driver-only (MesaFX `fxtris.c`, `fxvbtmp.h`, `fxddtex.c`, `fxsetup.c`), using the
  existing projective per-TMU W. It needs no Glide change. Size estimate ~600-1,000 lines.
- **Sources:** ARB_texture_cube_map spec; US7161595B2 background; Heidrich & Seidel 1998 §2;
  `fork-gl/src/mesa/swrast/s_texture.c:1775-1847` (the reference behaviour);
  `fork-gl/src/mesa/tnl/t_vb_cliptmp.h:31-80` (clip template).

### T2: per-triangle single face, no split (only as T1's fast path)

- **How:** pick the face of the centroid direction and draw the whole triangle with that face's
  projective coordinates, clamped. Bend any vertex with `q_F ≤ ε|r|` up to the boundary first.
- **CPU:** ~20 cycles per triangle. **GPU:** none extra.
- **Quality:** exact where T1 would not split anyway. Where a triangle spans faces, it smears
  edge texels, which is obvious on big sky and wall triangles. The patent background calls the
  per-piece method "not exact" because reflection vectors are per vertex; that applies equally to
  real fixed-function hardware.
- **Fit:** use it inside T1 for **tiny triangles**, below a few tens of pixels or a small angular
  span, where the error is invisible. It also preserves EQUAL invariance.

### T3: multi-pass alpha-masked faces (Heidrich-Seidel style)

- **How:** draw the *unsplit* triangle once per touched face. Each face texture carries alpha = 1
  inside the face and a 1-texel alpha = 0 ring at the border (map the face to `[1/N, 1−1/N]`).
  Alpha-test with ref 0.5 to drop texels outside the face. This mirrors the published OpenGL
  recipe for dual-paraboloid maps, which uses `glAlphaFunc(GL_EQUAL, 1.0)` and two passes, one per
  map (Heidrich & Seidel 1998 §5; SIGGRAPH 99 course notes 11.2.2.2).
- **CPU:** k triangle setups for k touched faces, and no clipping. The exception is a face with
  `q_F ≤ 0` at some vertex, which still needs a single-plane split.
- **GPU:** **k× fill** on those surfaces, plus alpha-test interplay.
- **Quality:** EQUAL-invariant, because the same triangle is rasterized. The seam follows texel
  boundaries, so it is jaggier than T1's geometric seam. It **consumes the texture's alpha**,
  which breaks stages that need cube alpha, such as `DOT3_RGBA`.
- **Fit:** possible, and worse than T1 plus a depth bias for our CPU-bound/fill-limited mix. Keep
  it as a fallback if the depth bias misbehaves on silicon.

### T4: convert to a sphere map, regenerated per frame (not recommended)

- **How:** for each visible cube, resample an eye-space sphere map each frame, because DOOM 3's
  reflections are world-space cubes rotated by the view. Then render with `GL_SPHERE_MAP` texgen
  (Mesa `build_m3`, `t_vb_texgen.c:102-125`). The SIGGRAPH 99 notes do the warp on the GPU and
  copy the frame buffer with `glCopyTexImage2D` (11.2.1.4).
- **CPU:** ~60-100 cycles per texel, so ~1-1.6 Mcycles (0.5-0.8 ms) per 128² map per frame,
  plus a 32-64 KB download per map per frame. `[I, L-M]` The GPU warp-and-copy route needs a
  render-to-texture copy. Under 4-chip SLI no chip holds the whole frame, so that route means LFB
  reads `[I, M]`.
- **Quality:** worse. Sphere maps are view-dependent, with "'speckle' artifacts at the glancing
  edges" (NVIDIA cube map tutorial, 1999), a singularity, and "areas of extremely poor sampling"
  (Heidrich & Seidel 1998). Sphere coordinates are not projective, so large triangles distort.
  Only reflection-type lookups can use them, not normalization and not skyboxes.
- **Fit:** poor. It is the PS2 and Dreamcast-era answer.

### T5: convert to a dual-paraboloid pair, once at load (optional middle ground, not needed)

- **How:** resample each cube into front and back paraboloid maps once. The texture matrix
  `A·P·S·M⁻¹` (a projective matrix) maps the reflection vector to `(x/(1+z), y/(1+z))`.
  Select the hemisphere with two alpha-tested passes, or with one multitextured pass if both TMUs
  are free (SIGGRAPH 99 notes 11.2.2.1-11.2.2.2; Heidrich & Seidel 1998 §5). Alternatively,
  split each triangle at the single plane z = 0.
- **CPU:** one-time conversion, plus a 4×4 texture matrix per vertex (~16 MAD) in Mesa's texmat
  stage. **GPU:** 2× fill with the two-pass selection, 1× with the split.
- **Quality:** view-independent, and samples better than a sphere map. The paraboloid map varies
  by a factor of 4 in sampling; a cube map varies by 3√3 ≈ 5.2 (Heidrich & Seidel 1998 §2-3).
  However, the map is exact only for unit vectors. Interpolated reflection vectors are shorter
  than unit length inside a triangle, so the error grows with the angle the triangle spans
  `[I, H]`. It cannot serve as a normalization map, for the same reason.
- **Fit:** fixed-function-compatible, but it buys nothing over T1 except having one split plane
  instead of six cones.

### T6: the normalization cube map, a special case with its own best answers

The lookup's *content* is analytic (`normalize(dir)`) and its *inputs* are tangent-space light
vectors. Both facts open cheaper exact routes.

**T6a: per-vertex normalization with Gouraud interpolation.**
- **How:** normalize L once per vertex (rsqrt; 3DNow! `PFRSQRT` or SSE1 `rsqrtss` plus one Newton
  step) and pass it as colour or as texcoords for the DOT3 emulation.
- **Cost:** ~10-20 cycles per vertex on the CPU and nothing on the GPU.
- **Quality:** the hot spot is **8-85 % darker** on demo1-sized triangles (§A.2). Colour
  interpolation may also be affine on this chip (§2.1).
- **Use:** only where the DOT3 emulation is per-vertex or per-batch anyway, or with tessellation.
  Tessellation costs extra T&L passes on our CPU-bound ICD.

**T6b: hemispherical gnomonic 2D normalization texture (recommended).**
- **How:**
  - Texcoords `(x, y, z) = localLightVector`, giving homogeneous
    `s_h = x/(2K) + z/2`, `t_h = y/(2K) + z/2`, `q = z`, all scaled by one constant per draw.
  - Texel `(s, t)` stores `128 + 127·normalize(u, v, 1)` with `u = (2s−1)K`, `v = (2t−1)K`.
    That is DOOM 3's own encoding.
  - Use ARGB8888, bilinear, clamp-to-edge, no mips, and **never compress it**: exclude it from
    `RETROGL_TEXCOMPRESS=force`.
  - The hardware divide yields `u = x(p)/z(p)` for the exact interpolated vector, so the lookup
    equals the cube lookup for every direction with `|x/z|, |y/z| ≤ K`.
  - Handle `z ≤ 0` per triangle with sign bits from the emit:
    - **All positive (the common case):** fast path, no per-triangle work.
    - **All negative** (only light-back-facing surfaces, i.e. two-sided materials and
      `noSelfShadow`/`noShadow` entities): use a second, lower-hemisphere texture, or output 0.
    - **Mixed** (a curved surface at its light terminator): bend the vertex up with
      `q = max(z, ε|L|)` (approximate, invariant), or split at z = ε (exact, needs the T1 depth
      bias).
- **Cost:**
  - **CPU:** ~6 flops per vertex extra in the emit, and nothing per triangle on the fast path.
  - **GPU:** the same pass, 1 TMU, no extra fill.
  - **Texture memory:** 64 KB (128² with K=8, 0.125 tan-units per texel at the centre) or 256 KB
    (256² with K=16). For comparison, DOOM 3's 32² cube uses 0.0625 tan-units per texel at the
    face centre.
- **Quality** `[I, H]`:
  - **Bilinear shortening:** about `cos(Δθ/2)` ≈ 0.998, below the 8-bit quantization of
    1/127 ≈ 0.8 %, so the result equals the cube map within its own precision.
  - **Clamp error beyond the cone:** at most `1/√(1+K²)` in flat N·L: 0.243 for K=4, **0.124
    for K=8**, 0.062 for K=16. It occurs only at grazing light, where falloff is also low. In the
    model, K=8 gave 0 error for lights ≥ 48 units from the wall, and ≤ 0.071 at 16 units (§A.2).
- **Fit:** excellent. It is driver-only, uses the existing projective path, and keeps the bump
  pass **EQUAL-invariant**. This is the "2D normalisation texture" the task asks about. It is our
  own derivation, and no period source for it was found `[I, H for the math]`.

**T6c: 6-face split of the normalization cube.**
- Exact, but in the model it splits **25-79 %** of lit wall triangles (§A.2). That is roughly
  1-3 ms per 10k bump-pass triangles `[I, L-M]`, and it puts EQUAL failures into the bump pass
  (DOOM 3's bump pass is EQUAL, `draw_arb.cpp:497`).
- **Not recommended.**

**T6d: uniform-cube detection (ambientNormalMap).**
- At upload, if all texels of all six faces are equal, store the constant and draw the cube unit
  as a constant colour (the combine's constant) or a 1×1 texture. It is exact and free.
- Also note: for ambient lights, N·L_ambient has a *constant* L. If the DOT3 emulation goes the
  8-bit paletted normal map route (another researcher's topic), a per-light palette is exact for
  this case.

**T6e: flat-normal Lambert texture (an interim step with no DOT3).**
- **How:** the same gnomonic texture with `cos θ = 1/√(1+u²+v²)` in alpha. It answers DOOM 3's
  `DOT3_RGBA(bump, normcube)` as if the bump map were flat `(0,0,1)`.
- **Effect:** per-pixel Lambert shading with smooth curved surfaces and no bumps, where today
  there is no N·L at all.
- **Cost:**
  - **CPU:** as T6b, but the bump pass itself becomes a 3rd interaction pass, a real T&L cost.
    Our guess is −15 to −25 % fps while CPU-bound `[I, L]`.
  - **GPU:** one more alpha pass per lit surface.
- **Honesty:** it requires the ICD to answer DOT3 approximately, so it must be **opt-in**
  (for example `RETROGL_DOT3=flat`). Never advertise it as real DOT3 by default.

**Context: CPU "pixel shader emulation".** ReinventFX describes "convert[ing] the shaders on the
fly to a blended texture format the VSA-100 can put in the pipeline natively" (article p. 5). A
CPU texture-space lighting path would normalize analytically per texel and would not need any
cube emulation. Its cost scales with texels per light per frame. It belongs to the DOT3 and
pixel-shader research, not here.

### T7: a skybox drawn as six 2D faces (application or asset side)

- **How:** the classic skybox, a cube around the eye with 6 textures at far depth. DOOM 3 instead
  draws sky *surfaces* with `texgen skybox`. The ICD cannot tell those apart from other geometry,
  so the generic equivalent is T1 on the sky surfaces. Their sub-polygons *are* the visible parts
  of the six faces.
- **Cost:** T1 on 28 triangles in demo1, which is negligible, with LEQUAL+bias because skies are
  EQUAL.
- **Other routes:** a remake can replace sky materials and geometry with 2D-textured box faces.
  ReinventFX's partner project takes the asset route generally: "The shaders have been stripped
  and replaced with fixed function calls. The textures have been combined into a single layer…"
  (article p. 5). That route is not available for stock DOOM 3.

### T8: software rasterizer fallback (swrast): no

See §2.4. It would also defeat AA and SLI.

### T9 (not available): 3D-texture normalization or a dependent read

The VSA-100 has neither 3D textures nor dependent reads. No 3D-texture API is listed in the h5
Glide headers we read (`glide.h`, `g3ext.h`) `[F, M]`.

---

## 5. Per-use recommendations for DOOM 3 (ARB path, VSA-100, Athlon XP)

| DOOM 3 use | where and how often | what it needs | **recommended** | CPU | GPU | quality vs a real card |
|---|---|---|---|---|---|---|
| `normalCubeMapImage` | bump pass, GL unit 1 (TMU0), every lit surface and light; only when DOT3 + cube are advertised (`draw_arb.cpp:154-176`) | a per-pixel unit L, RGB-biased, consumed by DOT3 | **T6b** once a per-pixel DOT3 emulation exists; T6e as an opt-in interim; T6a if the DOT3 emulation takes per-vertex L | ~6 flops per vertex | same pass, 1 TMU, 64-256 KB | = cube map within 8-bit for directions within atan K; bounded ≤ 1/√(1+K²) beyond |
| `ambientNormalMap` | same pass, ambient lights (`draw_arb.cpp:170-174`) | a constant vector | **T6d** constant | 0 | 0 | exact |
| `texgen reflect` (88 stages; demo1: outdoor glass, item shells, goggles) | material stages, mostly translucent (LEQUAL) | Mesa REFLECTION_MAP + texture matrix, then per-pixel face selection | **T1** (T2 for tiny triangles) | Mesa texgen ~60-120 cycles per vertex + split cost; demo1 ≲ 0.5 ms a frame | 0 extra fill | = fixed-function cube reflection on GeForce1-4/Radeon. ARB2's per-pixel bumpy reflection is beyond the ARB path |
| `texgen skybox` / `wobbleSky` (16+1; demo1: commoutside, 28 triangles, 512² faces) | opaque sky stages, **GL_EQUAL** | a per-pixel direction from the eye | **T1 + LEQUAL/bias** on split pieces; store faces 16-bit or forced FXT1 | negligible | 0 extra fill; memory 8 MB → ~1 MB with FXT1 | exact (period seams) |
| `texgen normal` (3, shader demos) | material stage | the normal as a direction | T1 | negligible | 0 | exact |
| ARB2 `fragmentMap … cubeMap` | not drawn in the ARB path (`draw_common.cpp:788-791`) | - | none | - | - | - |
| NV10/NV20 half-angle normalization (only if those paths were ever unlocked) | specular | per-pixel unit H | T6b with H | ~6 flops per vertex | 1 TMU | = normalization cube |

**CPU/GPU balance.** `[I, M]` Every technique chosen keeps per-pixel work (the divide, filtering,
combine, blend, Z, stencil and AA) on the VSA-100. The CPU picks up only per-*triangle* geometry
work, and only where the triangle count is small (cube material stages: ~1-2k triangles a frame
in demo1). The one high-count use, normalization, is designed so the CPU does almost nothing
(T6b). Nothing here adds fill, except T6e's extra pass, which is DOOM 3's own pass.

---

## 6. Implementation plan for our stack (ordered; each step testable on its own)

1. **Plumbing (MesaFX).**
   - Switch: `RETROGL_CUBEMAP=1`, off by default and opt-in per title, so other titles do not
     silently change paths.
   - Set `_mesa_enable_extension(ctx, "GL_ARB_texture_cube_map")`, and set
     `ctx->Const.MaxCubeTextureLevels` to match Glide's maximum (`fxdd.c:1811-1833`).
   - Accept face targets in `fxDDTexBind`, `fxDDTexParam`, `fxIsTexSupported` and
     `fxDDTexImage2D`, with 6 face records per texture object (or an atlas).
   - Allow `TEXTURE_CUBE_BIT` in `fx_check_IsInHardware`.
   - Classify contents at upload as uniform, normalization (sample texels against
     `128 + 127·n` within ±3), or generic.
2. **T1 in `fxtris.c`.** Add `FX_CUBE_BIT` in `rast_tab` (`fxDDChooseRenderState`,
   `fxtris.c:1311-1366`), per-face batches, the T2 fast path, and LEQUAL+bias for split pieces in
   EQUAL passes.
   - **Native tests** (pattern of `tests/native/`):
     1. Our face function against a copy of Mesa's `choose_cube_face` over random vectors: same
        face except on exact ties.
     2. Sub-polygon areas sum to the parent's area.
     3. A shared edge split from both sides yields bit-identical vertices.
     4. The projective coordinates of a sub-polygon vertex reproduce `(sc/|ma|+1)/2`.
3. **Measure on .124 with the existing `DOOM3_V5.exe`** (cube advertised, no DOT3). Skies and
   reflections should appear while the bump pass stays off.
   - fps at 640/800/1024 against 12.7/12.4/10.7.
   - Screenshots of the sky and glass frames.
   - An EQUAL-failure check on the sky: speckles with the bias off against none with it on.
   - Our ICD counters: cube triangles, splits, pieces, face binds, and time in the cube path
     (`RETROGL_PROF`).
4. **T6d and T6b** (constant and gnomonic substitution), wired to the DOT3 emulation the project
   picks. If none is ready, try T6e as an opt-in for a visual A/B (flat N·L against today's no
   N·L).
5. **Memory:** let forced FXT1 cover generic cube faces (not normalization-classified ones), and
   measure the 512² sky cost.
6. **Docs and tests:** README switch table, a CHANGELOG entry, and a row in `tests/README.md`
   (see CLAUDE.md's regression-test rule).

---

## 7. Budget sketch for demo1 at 640×480 (estimates anchored on one measured frame)

**Measured frame** `[F, H]`: one GL trace from .124 at ~300 frames into demo1
(`/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3/gllog/renderlog_1.txt`,
summarized in the sibling report `r14-doom3-frame-gltrace.md`; totals re-counted here from the raw
log):
- 2,508 `glDrawElements` and **128,259 triangles** in the frame.
- **65,408 triangles in the interaction sections.** The ARB path draws 2 passes today, so that is
  ~32.7k triangles per pass.
- 28 `RB_RenderViewLight`.
- **No cube image is bound** (no `env/`, `_normalCubeMap` or `_ambient` in the
  `idImage::Bind(...)` comments).
- **No ambient light** (the lights are `squarelight1`, `impflash`, `grate7`, ...).

The bump pass would therefore add about **+33k triangles a frame**, all of them carrying the
normalization cube.

| item | count / frame | cost / frame | basis |
|---|---|---|---|
| reflect and sky triangles through T1 (worst case, all visible; none in the measured frame) | ≲1.6k triangles, ~50 % split | ≲0.4 ms | 800 × ~800 cycles + 800 × ~150 cycles, plus reflect texgen on ~1.5k vertices `[I, L-M]` |
| normalization through T6b | every bump-pass vertex (~33k triangles) | ~0.1 ms | +~5 cycles per vertex `[I, M]` |
| normalization through T6c (rejected) | 10-79 % of ~33k bump-pass triangles split. Small model triangles split less than the walls in §A.2 | ~1.3-10 ms, plus EQUAL failures in the bump pass | split counts × ~800 cycles `[I, L-M]` |
| sphere-map alternative (rejected) | 2-3 distinct cubes when visible | ~1.5-2.5 ms + ~150 KB uploads | 128² × ~80 cycles per map `[I, L]` |
| the bump pass itself (DOT3 work; not cube work) | +812 draws, +~33k triangles | likely −15 to −25 % fps while CPU-bound | each pass re-transforms on the CPU (evidence README; r14) `[I, L]` |

The frame today is ~79 ms (12.7 fps). The cube emulation itself costs well under 1 % of that
with T1+T6b, and 2-12 % with T6c. The cost that matters is the extra *pass*, which belongs to the
DOT3 decision. r14 notes that reusing the transformed vertices of a surface's earlier passes
would make that pass much cheaper.

---

## 8. Risks and open questions

1. **How large are EQUAL failures on silicon** for split sub-polygons, and what is the minimum
   bias that hides them? Measure on the sky stage. If the bias misbehaves, fall back to T3, or to
   a parent-plane Glide extension.
2. **Per-TMU W tolerance.** What range and precision of `q/w` the VSA-100 accepts before
   artefacts appear. Per-draw scaling should make this moot. Verify with a synthetic test.
3. **Bump-pass triangle counts.** One frame is measured: ~32.7k triangles per interaction pass,
   812 surface-light pairs (§7). Still unknown: the vertex counts, the spread over the whole demo,
   and the real split rate of DOOM 3's mixed model and world triangles. Measure them with
   `r_showPrimitives 1` and ICD counters before trusting any per-triangle normalization
   alternative.
4. **The DOT3 decision.** Which DOT3 emulation the project chooses decides the normalization
   form: per-pixel RGB (T6b), per-channel single-component gnomonic textures for a multipass
   channel sum, or per-vertex L (T6a).
5. **Ambient lights in demo1.** The one traced frame has none (§7). Other frames and maps (T6d)
   are unchecked.
6. **Other titles on the fleet.** Which ones change rendering paths when
   `GL_ARB_texture_cube_map` appears. This is why the switch must be opt-in.
7. **The gnomonic texture is our own derivation.** It is exact on paper. It has not been run on
   the VSA-100, and no period source describing it was found.

---

## Appendix A: measurements and models behind the numbers

### A.1 Triangle sizes in demo1's map

**Method.** Extract `maps/game/mc_underground.proc` from pak000. Parse every `_area*` model surface
(world geometry), skipping `textures/common/*`, and compute the longest edge and area per
triangle.

**Result.** 1,817 surfaces and 96,685 triangles:

- longest edge p10/p25/p50/p75/p90 = 4.8 / 9.8 / 22.6 / 77.7 / 152.0 units;
- half the surface area is in triangles of ≥ 8,192 sq units;
- 15.7 % of triangles have an edge ≥ 128 units, and 3.7 % have one ≥ 256.

`[F, H]` for this map file.

### A.2 Normalization error and split-rate model (Python 3, stdlib only)

The model uses a flat wall in the plane z=0 with normal +z (tangent space = world), a light at
`(0.3S, 0.2S, h)`, radius R=300, and a linear falloff `1 − |L|/R` as a stand-in for DOOM 3's
falloff texture. The wall is tessellated into right triangles of leg S. Each triangle is sampled
at 33 barycentric steps.

| S (triangle leg) | h (light to wall) | lit triangles spanning >1 cube face | peak brightness: exact → per-vertex-normalized |
|---|---|---|---|
| 64 | 16 / 32 / 64 / 128 | 25 / 26 / 27 / 32 % | 0.94→0.52 (−45 %) / 0.89→0.70 (−21 %) / 0.79→0.73 (−8 %) / 0.57→0.56 (−3 %) |
| 128 | 16 / 32 / 64 / 128 | 41 / 41 / 47 / 53 % | 0.94→0.27 (−71 %) / 0.89→0.46 (−48 %) / 0.79→0.60 (−24 %) / 0.57→0.52 (−10 %) |
| 256 | 16 / 32 / 64 / 128 | 69 / 69 / 69 / 79 % | 0.91→0.13 (−85 %) / 0.88→0.25 (−72 %) / 0.78→0.39 (−50 %) / 0.57→0.42 (−27 %) |

The gnomonic clamp error (T6b) with S=128 and h=48:

| K | mean over-estimate | worst |
|---|---|---|
| 2 | 0.130 | 0.289 |
| 4 | 0.016 | 0.084 |
| 8 | 0 | 0 |
| 16 | 0 | 0 |

At h=16 with K=8 the worst error is 0.071, at the radius rim.

```python
import math
def face(v):
    x,y,z=v; ax,ay,az=abs(x),abs(y),abs(z)
    if ax>=ay and ax>=az: return 0 if x>=0 else 1
    if ay>=ax and ay>=az: return 2 if y>=0 else 3
    return 4 if z>=0 else 5
def norm(v): l=math.sqrt(sum(c*c for c in v)); return [c/l for c in v]
def run(S, h, R=300, n=32):
    tris=[]; xs=range(int(-R//S)-1, int(R//S)+1)
    for i in xs:
        for j in xs:
            x0,y0=i*S,j*S; q=[(x0,y0),(x0+S,y0),(x0+S,y0+S),(x0,y0+S)]
            tris += [(q[0],q[1],q[2]), (q[0],q[2],q[3])]
    light=(0.3*S,0.2*S,h); pe=pa=0; ns=nl=0
    for t in tris:
        L=[(light[0]-p[0], light[1]-p[1], light[2]) for p in t]
        if min(math.sqrt(sum(c*c for c in l)) for l in L) > R: continue
        nl+=1; ns += len(set(face(l) for l in L))>1
        Ln=[norm(l) for l in L]
        for a in range(n+1):
            for b in range(n+1-a):
                w=(a/n,b/n,(n-a-b)/n)
                P=[sum(w[k]*L[k][d] for k in range(3)) for d in range(3)]
                d=math.sqrt(sum(c*c for c in P)); f=max(0.0,1-d/R)
                pe=max(pe, f*P[2]/d)                               # exact per-pixel normalize
                pa=max(pa, f*sum(w[k]*Ln[k][2] for k in range(3))) # per-vertex normalize + Gouraud
    print(S, h, f"{100*ns/nl:.0f}% split", f"{pe:.2f}->{pa:.2f}")
for S in (64,128,256):
    for h in (16,32,64,128): run(S,h)
```

### A.3 Reproducing the material inventory

Extract `materials/*.mtr` from pak000, then pak005, pak006 and pak007 in that order, so later paks
override. Strip comments, brace-match each declaration and its stages, keep the stages that match
`\b(camera)?cubeMap\b`, and read each stage's `texgen` and `blend`. The coverage and depth class
follows `Material.cpp:1884-1886, 1903-1905, 2168-2190, 2244-2259`. Intersect the material names with
the `/* surface N */ { "<material>"` headers of `mc_underground.proc`.

---

## Sources

**Local (read-only)**
- MesaFX fork `a82c7e1`: `fork-gl/src/mesa/drivers/glide/fxdd.c:1906-2047, 2128-2134, 1811-1833`;
  `fxddtex.c:253, 312, 775-778`; `fxvbtmp.h:208-226, 255-345`; `fxvb.c:676-683, 752-761`;
  `fxglidew.c:121-185`; `fxtris.c:1250-1366`; `fxdrv.h:288-330`;
  `src/mesa/swrast/s_texture.c:1775-1993, 2772-2781`; `src/mesa/swrast/s_span.c:387-470`;
  `src/mesa/tnl/t_vb_texgen.c:102-125, 177-200, 252-314`; `src/mesa/tnl/t_vb_cliptmp.h:31-80, 160-200`;
  `src/mesa/main/mtypes.h:1136-1142, 1182`; `texobj.c:356-366, 513-543`; `texstore.c:3362-3371`;
  `extensions.c:67, 71, 147, 291`.
- h5 Glide fork `e767d89`: `fork-glide/glide3x/h5/glide3/src/glide.h:181-187, 354-376, 411-427`;
  `g3ext.h:124-148, 159, 172`; `gtex.c:1499-1510`; `gglide.c:4600-4660`; `gsst.c:1342`;
  `glide3x/h5/incsrc/h3regs.h:291-351`; `h3gdefs.h:184-226`.
- DOOM 3 data: `/mnt/retro-share/Files/Games-Library/Doom3/base/pak000.pk4`
  (`materials/glass.mtr:1-33`, `weapons.mtr:879-889`, `senetemp.mtr:5668-5682`,
  `skies.mtr:78-91`, `monsters.mtr:3423-3445`, `env/*.tga`, `demos/demo1.demo`,
  `maps/game/mc_underground.proc`), plus pak005-007.
- Our evidence:
  `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3/README.md`
  and `prof_doom3v5_640.report.txt`; `.../perf_1215/reinventfx/README.md`;
  `.../perf_1215/doom3/gllog/renderlog_1.txt` (one frame's GL trace, re-counted here); and the
  sibling report
  `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/docs/research/doom3-v5/r14-doom3-frame-gltrace.md`.
- ReinventFX article PDF, `/home/voidsstr/Desktop/3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3.pdf`,
  p. 5 (D3-4-V5: "shaders … replaced with fixed function calls", "textures … combined into a
  single layer"; pixel-shader emulation into "a blended texture format") and p. 7 (the 3DMark2001
  screen lists Environment Bump Mapping N/A and DOT3 Bump Mapping N/A).

**DOOM 3 GPL source, commit `a9c49da5afb18201d31e3f0a429a037e56ce2b9a`**
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_arb.cpp#L80-L265
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_arb.cpp#L153-L199
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_arb.cpp#L467-L514
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderSystem_init.cpp#L358-L362
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderSystem_init.cpp#L527-L529
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_init.cpp#L429-L447
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_init.cpp#L589-L672
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_load.cpp#L870-L960
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Image_files.cpp#L1087-L1160
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/tr_light.cpp#L75-L125
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/tr_light.cpp#L193-L211
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_common.cpp#L80-L247
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Material.cpp#L1289-L1302
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Material.cpp#L2168-L2259
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Interaction.cpp#L55-L80
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Interaction.cpp#L286-L322
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_nv10.cpp#L254-L342
- https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/tr_backend.cpp#L257-L264

**Specifications, papers, notes**
- ARB_texture_cube_map (face table, `s=(sc/|ma|+1)/2`, LOD from post-face s,t, CLAMP_TO_EDGE, REFLECTION_MAP/NORMAL_MAP): https://registry.khronos.org/OpenGL/extensions/ARB/ARB_texture_cube_map.txt
- ARB_seamless_cube_map (pre-2009 faces filtered independently, with seams): https://registry.khronos.org/OpenGL/extensions/ARB/ARB_seamless_cube_map.txt
- W. Heidrich, H.-P. Seidel, "View-independent Environment Maps", Eurographics/SIGGRAPH Workshop on Graphics Hardware 1998 (§2 on cube and sphere-map problems, sampling factors 3√3 and 4; §5 OpenGL texture matrix and alpha-test two-pass): https://my.eng.utah.edu/~cs5610/handouts/parab-env-map.pdf (record: https://diglib.eg.org/handle/10.2312/EGGH.EGGH98.039-045)
- SIGGRAPH 99 "Advanced Graphics Programming Techniques Using OpenGL" course notes:
  - 11.2.1.4 Warping a Sphere Map from Cube Views: https://ii.uni.wroc.pl/~anl/cgfiles/Sig99AdvOpenGLnotes/node180.html
  - 11.2.1.7 Limitations of Sphere Mapping: https://ii.uni.wroc.pl/~anl/cgfiles/Sig99AdvOpenGLnotes/node183.html
  - 11.2.2.1 The Mathematics of Dual-Paraboloid Maps: https://ii.uni.wroc.pl/~anl/cgfiles/Sig99AdvOpenGLnotes/node185.html
  - 11.2.2.2 Using Dual-Paraboloid Maps: https://ii.uni.wroc.pl/~anl/cgfiles/Sig99AdvOpenGLnotes/node186.html
- NVIDIA, "OpenGL Cube Map Texturing" (1999; GeForce 256 the first consumer GPU with cube maps; sphere-map view dependence and speckle; cube maps for per-pixel normalization): https://cgvr.cs.uni-bremen.de/teaching/cg_literatur/Cube_map_tutorial/cube_map.html
- M. Kilgard, GDC 2000 "A Practical and Robust Bump-mapping Technique for Today's GPUs" slides, p. 9 ("32x32x6 RGB8 cube map texture is sufficient"): https://developer.download.nvidia.com/assets/gamedev/docs/GDC2K_gpu_bump.pdf
- J. Carmack, .plan 2003-01-29 (ARB path: no specular; NV10: five passes; ARB2 normalizes with math instead of a cube map): https://raw.githubusercontent.com/ESWAT/john-carmack-plan-archive/master/by_day/johnc_plan_20030129.txt
- P. J. Ungar (Microsoft), US7161595B2 "System, method, and computer program product for general environment mapping", priority 2000-11-30 (background: subdividing objects per cube face and projective texturing): https://patents.google.com/patent/US7161595B2/en
- pouët.net, "Renormalization without pixel shaders or cubemap?" (2009; spheremap or dual-paraboloid normalization "subject to interpolation-related distortions"; skipping normalization needs fine geometry): http://www.pouet.net/topic.php?which=6306
- Wikipedia, "Cube mapping" (Greene 1986; GeForce 256 in 1999; seams): https://en.wikipedia.org/wiki/Cube_mapping
