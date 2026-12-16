# r11 - Where DOOM 3's missing features go inside OUR MesaFX 6.2.2 fx driver (implementation map)

Research only (no repository changed). Reader: whoever implements cube maps, DOT3, two-sided stencil,
polygon-offset and T&L changes in the clean-room ICD lane for DOOM 3 on the Voodoo 5 6000 (`.124`).

**Sources read (all read-only):**

- **ICD fork** `voidsstr/retro3dfx-gl`. Local clone `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl`
  at `a82c7e1` (ICD 0.1.92). Short forms used below:
  - `glide/` = `src/mesa/drivers/glide/` (the fx driver);
  - `main/`, `tnl/`, `swrast/`, `swrast_setup/`, `tnl_dd/` = Mesa core under `src/mesa/`.
- **h5 Glide fork** `voidsstr/retro3dfx-glide` (`/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide`) at `e767d89`.
  Short form: `h5/` = `glide3x/h5/glide3/src/`.
- **DOOM 3 GPL source** `id-Software/DOOM-3` at `a9c49da5`. This is the 1.3.1 code base; the staged game is 1.3.
  Short form: `d3/` = `neo/`.
- **dhewm3** at `505c5c85`, for the restored Carmack's-reverse code.
- **Our measurements:** `voodoo-cleanroom/vcr-kmd/evidence/perf_1215/{doom3,reinventfx,forcefxt1}/` in the
  `v5-hw1214` worktree, including the one-frame GL log `doom3/gllog/renderlog_1.txt`.
- **Sibling reports** in this directory: r14 (measured frame) and r10 (control panel).
- **The article:** ReinventFX (HotHardware, 2026-11-25), as a PDF on the user's desktop.

**Conventions.** Every claim is tagged with its kind and confidence:

- **[F-h]** fact read in source or measured, high confidence.
- **[F-m]** fact, medium confidence (for example, the retail binary is assumed to match the GPL source).
- **[I-h] / [I-m] / [I-l]** an inference, with high, medium or low confidence.

Costs assume the Athlon XP 2400+ (2.0 GHz, SSE1 + 3DNow!, no SSE2), so 1 µs = 2,000 cycles. The base
rates below come from the project's own notes and are not measured here; each one is labelled.

---

## 0. The ten conclusions that matter for implementation

1. **The "missing" extensions cost one line each to advertise. Making them usable is the whole job.**
   - **What Mesa core already does [F-h].** It validates every cube-map and DOT3 API call (`main/texstate.c:358-370`,
     `main/teximage.c:2183-2186`, `main/texobj.c:767-772`, `main/enable.c:772-777`). It also implements the
     math in software: `swrast/s_texture.c:1780-1830` picks the cube face, and `:3191-3213` does DOT3.
   - **What the fx driver does with a cube texture [F-h].**
     - It drops every cube face at upload. `fxIsTexSupported` refuses any target but 1D/2D
       (`glide/fxddtex.c:775-789`). `fxDDTexImage2D` then calls `_mesa_problem` and returns (`:1721-1729`).
     - The face keeps Mesa's null texel format: no data, and every texel reads as zero (`main/teximage.c:980-983`).
     - Every draw with a cube unit enabled is then sent to the software rasterizer (`FX_FALLBACK_TEXTURE_MAP`,
       `glide/fxdd.c:2126-2134`).
   - **What that fallback costs [I-h].** The software rasterizer reads depth and colour back through the
     framebuffer (LFB) for every span (`glide/fxddspan.c:427-512`). At roughly 0.45-1 µs per uncached dword
     read, one 100 k-pixel light pass costs about 0.1-0.2 s.
   - **The fallback is invisible [F-h].** It is reported only on stderr, and only with `MESA_FX_INFO`
     (`glide/fxtris.c:1558-1560`).

2. **The VSA-100 combiner cannot compute a dot product [F-h].**
   - Its combine is `(A op) + (B op)` times C plus D, per channel. Its operand modes are only
     ZERO, X, ONE_MINUS_X, NEGATIVE_X and X_MINUS_HALF (`h5/g3ext.h:122-148`). Nothing sums across channels.
   - **The cheapest card-side emulation is a per-draw palette [I-h].**
     - Bump map: an 8-bit paletted normal map (`GR_TEXFMT_P_8`).
     - Palette: entry *i* = clamp(N_i · L_draw), replicated into ARGB 6666.
     - Cost: one hardware pass, about 255 dot products, and about 1.15 KB of command FIFO per draw.
   - **DOOM 3 already produces exactly this data [F-h].** With `image_useNormalCompression 1` it quantizes its
     own normal maps to `GL_COLOR_INDEX8_EXT`. The 256-entry normal palette is shared and
     `GL_SHARED_TEXTURE_PALETTE_EXT` is enabled (`d3/renderer/Image_load.cpp:113-175, 271-283`;
     `Image_init.cpp:1300-1393`). Our ICD already advertises that extension, so it needs no quantizer for DOOM 3.

3. **The per-vertex light vectors are already computed on the CPU, by DOOM 3 [F-h].**
   - `R_CreateLightingCache` computes them whenever there are no vertex programs (`d3/renderer/tr_light.cpp:75-120`).
   - They arrive as texture-coordinate set 1 (3 components) in the bump pass (`d3/renderer/draw_arb.cpp:176`).
   - The ICD can read `VB->TexCoordPtr[1]` per draw at `Render.Start` and form L_draw from it.
   - It can also put a per-vertex correction (L̂_v.z / L̂_draw.z) into the vertex colour **[I-m]**.

4. **DOOM 3 1.3 never uses two-sided stencil, even where it exists [F-h for the GPL source, I-m for retail 1.3].**
   - It only probes for it and prints a line (`d3/renderer/RenderSystem_init.cpp:449-458, 1853-1861`).
   - `RB_T_Shadow` always draws a shadow volume twice (four times in the GPL's patent-free workaround), flipping
     `GL_Cull` and `glStencilOp` between draws. It never calls `glActiveStencilFaceEXT`
     (`d3/renderer/draw_common.cpp:1053-1165`).
   - Carmack described the GPL patent change as "added four lines of code and changed two"
     ([Game Developer](https://www.gamedeveloper.com/programming/-em-doom-3-em-source-code-released-to-public)).
     So retail 1.3 has no two-sided path either.
   - **Correction for the synthesis:** r14's estimate that "two-sided stencil emulation would remove 263 of the
     526 shadow draws" does not hold for the stock exe. The same saving is only reachable through cross-pass
     transform reuse (point 7).

5. **Every polygon offset DOOM 3 sets is a constant (units only, factor 0) [F-h, measured].**
   - The one-frame log has `glPolygonOffset 0 1` (shadows), `0 -600` (decals) and `0 600`.
   - 558 of the frame's 2,508 `glDrawElements` run with `GL_POLYGON_OFFSET_FILL` on.
   - Our ICD routes every such triangle through the per-triangle offset template and one `grDrawTriangle` each
     (`glide/fxtris.c:1311-1386`, `tnl_dd/t_dd_tritmp.h:221-240`). The profile shows this as `triangle_offset`
     2.3 %, `_internal_trisetup` 6.7 % and `grDrawTriangle` 1.2 %.
   - **Fix [I-m]:** map a constant offset to the chip's own depth bias (`grDepthBiasLevel`, `h5/gglide.c:3598-3619`).
     The driver initializes `tfxUnitsState.depthBias` (`glide/fxdd.c:1772`) but never uses it.
   - That keeps shadow volumes and decals on the batched `grDrawVertexArray` path. Expected saving: about 3-6 %
     of the frame. The bias step for 24-bit Z has to be measured on the card.

6. **Mesa 6.2.2's `_tnl_DrawElements` falls back to immediate mode on large or sparse index ranges [F-h].**
   - The trigger is a highest index of 3000 or more, or not below the index count (`tnl/t_array_api.c:395-404`;
     `MAX_ARRAY_LOCK_SIZE` 3000, `main/config.h:142`).
   - In that case each index becomes a `glArrayElement` (`:62-77`), so a shared vertex is transformed once per
     reference instead of once.
   - The profile shows this path is live: `__attrib_0_4` 0.5 % (4-component positions, i.e. DOOM 3's shadow
     cache), `_ae_loopback_array_elt` 0.7 %, `_tnl_wrap_upgrade_vertex` 1.0 %, `attrib_0_3` 0.7 %,
     `copy_to_current` 0.4 %.
   - Shadow volumes drawn without caps and light-subset interactions are exactly the sparse-index case **[I-m]**.
   - **Fix:** a compacting `DrawElements` (gather the referenced vertices, remap the indices, chunk to 3000).
     Later Mesa does the same: Mesa 7's `vbo_split_copy.c` "traverses the indices, re-emitting vertices".

7. **The CPU is the bottleneck, so the balance rule is simple.**
   - **The card does:** palette lookup (which is our DOT3), texture combine, blend, 8-bit stencil with wrap,
     Z and Z bias, per-face projective cube sampling, and anti-aliasing.
   - **The CPU does:** T&L (Mesa's SSE1 transforms), one L and one 256-entry palette per draw, cube-face
     classification, and index compaction.
   - **Never on the CPU:** per pixel or per texel work, LFB reads, or per-triangle Glide calls.
   - **The biggest CPU levers [I-m]** are the immediate-mode fallback, the per-triangle offset path, per-draw
     state churn, and re-transforming the same vertices across passes.
     - Per-draw state churn: `glPrioritizeTextures` and `glTexGenfv` both raise `_NEW_TEXTURE` (r14).
     - Re-transforming: a surface's depth pass and two (three, with bump) interaction passes use the same VBO
       range and matrices.
   - **Price of bump mapping on demo1 [I-m]:** it adds 812 draws and about 33 k triangles per frame (r14
     counts), on top of the palette work.

8. **Generic cube maps (skies, reflections) can be sampled on the card per face, with spec-level accuracy [I-m].**
   - Each face's (s, t) is (sc/|ma|, tc/|ma|). That is a projective mapping, and a TMU performs the per-pixel
     divide itself when it is given (sc', tc', q = |ma|).
   - Faces go at fixed offsets in one TMU allocation.
   - Triangles are binned by face; a triangle spanning faces is split in texture-direction space.
   - It must not stay in the software fallback, and must not be advertised without the emulation.

9. **The ARB combine mapping has a latent garbage path [F-h].**
   - `fxSetupTextureEnvNapalm_NoLock` declares its combiner structs uninitialised (`glide/fxsetup.h:165-166`).
   - Its `GL_COMBINE` switch handles only MODULATE, REPLACE, ADD and INTERPOLATE. SUBTRACT, ADD_SIGNED and DOT3
     fall to a `fprintf` default (`:496-499, 552-555`), then stack garbage is sent to Glide (`:600`).
   - `fx_check_IsInHardware` never refuses those modes on a Napalm (`glide/fxdd.c:2178`).
   - SUBTRACT and ADD_SIGNED map exactly: B uses NEGATIVE_X or X_MINUS_HALF.

10. **The switches follow existing conventions [F-h].**
    - Pure-C decision headers compiled by the host tests, each with a byte-identical `*_pin.h` copy.
    - Switches are read once at the first board open (`glide/fxsetup.c:169-180`, `glide/fxapi.c:871`), before
      `fxDDInitExtensions` runs (`glide/fxapi.c:1051` -> `glide/fxdd.c:1870`).
    - Each switch writes one `rgl_log` line at context creation (`glide/fxapi.c:880-901`).
    - The 3dfx Control Panel judges an ICD by the NUL-terminated `getenv` literal
      (`scripts/3dfx/3dfxctl/ctl_logic.h:478-528`). Multi-valued switches need the per-choice
      `RETROGL_CAP:` markers proposed in r10.

---

## 1. What DOOM 3 1.3's ARB back end asks of the ICD (the contract)

All of this is read in the GPL source **[F-h]**. That the retail 1.3 binary behaves the same is **[F-m]**: the
2011 GPL code is 1.3.1, and the only renderer change documented is the shadow patent workaround.

### 1.1 Start-up gate

`R_CheckPortableExtensions` errors out unless all four of these are present
(`d3/renderer/RenderSystem_init.cpp:520-524`):

- `GL_ARB_multitexture`
- `GL_ARB_texture_env_combine`
- `GL_ARB_texture_cube_map`
- `GL_ARB_texture_env_dot3`

Other extensions it probes, and what our ICD does with each:

| Extension | Where probed | Status in our ICD |
|---|---|---|
| `GL_EXT_shared_texture_palette` | `:401-404` | advertised |
| `GL_EXT_stencil_wrap` | `:418-424` | advertised |
| `GL_EXT_stencil_two_side`, then `GL_ATI_separate_stencil` | `:449-458` | neither |
| texture compression: `GL_ARB_texture_compression` + `GL_EXT_texture_compression_s3tc` | `:372-378` | both advertised on a Voodoo4/5 |
| `EXT_depth_bounds_test` | `:532-536` | Mesa has it in its table, off; not advertised |

The measured log agrees: `X..GL_EXT_stencil_two_side not found` and `Two sided stencil not available`
(`perf_1215/doom3/gllog/qconsole.log:84,180`).

### 1.2 One light interaction in the two-texture ARB path

`RB_ARB_DrawInteraction` (`d3/renderer/draw_arb.cpp:80-245`) runs three passes:

| Pass | GL state | Framebuffer effect |
|---|---|---|
| 1 falloff | unit 0 = falloff image, object-linear texgen S/T/Q (`:98-123`); colour mask = alpha only | dst.a = falloff |
| 2 bump (only if `envDot3Available && cubeMapAvailable`, `:154`) | unit 0 = bump map (texcoords = `st`), env MODULATE with colour (1,1,1); unit 1 = normalization cube map (or the `_ambient` cube) with **texcoords = the 3-component tangent-space light vector** (`:169-176`), env COMBINE, `DOT3_RGBA`, SOURCE0 = TEXTURE, SOURCE1 = PREVIOUS (`:178-187`); blend DST_ALPHA × ZERO, alpha only | dst.a = falloff × (N·L) |
| 3 diffuse | unit 0 = diffuse (optionally vertex colour, or COMBINE MODULATE with ONE_MINUS_SRC_COLOR for "inverse" vertex colour, `:214-228`); unit 1 = light projection, projective texgen S/T/Q (`:238-245`); blend DST_ALPHA × ONE | colour += diffuse × light × dst.a |

- The ARB path has **no specular at all** [F-h].
- With 3 or more units it would use `RB_ARB_DrawThreeTextureInteraction` (`:446-449`). We expose 2 units
  (`glide/fxdd.c:1832-1834`), so the 3-pass two-texture variant is the one that runs.
- **What the DOT3 pass needs from the framebuffer [F-h]:** destination alpha, plus 8-bit stencil with 24-bit Z.
- **That rules out 16-bit colour [F-h].** Our hardware stencil exists only with PIXEXT and 24-bit depth
  (`glide/fxapi.c:750`). In 16 bpp, alpha and depth compete for the aux buffer (`glide/fxapi.c:679-683`).
- So DOOM 3 must run 32 bpp. The measured pixel format is "color(32-bits) Z(24-bit) stencil(8-bits)", and
  `RETROGL_COLOR16` must never apply to it.

### 1.3 The cube maps DOOM 3 creates

`GenerateCubeImage` returns early, leaving no texture, when cube maps are absent
(`d3/renderer/Image_load.cpp:889-891`). That is why "cube-map stages draw nothing" today.

| Cube map | Size | Content | Source |
|---|---|---|---|
| `_normalCubeMap` | 32² per face, RGBA, mipmapped | (normalize(dir)+1)/2 | `Image_init.cpp:589, 648-675` |
| `_ambient` | 2² | one constant vector on all six faces | `:429-448` |
| `_scratchCubeMap` | — | normalization cube | `:1976` |
| skybox and reflection stages | — | 3-D texcoords from the CPU (`TG_SKYBOX_CUBE`), or `GL_REFLECTION_MAP_EXT` texgen plus a texture matrix (`TG_REFLECT_CUBE`, non-ARB2) | `draw_common.cpp:96-98, 193-245` |

### 1.4 How bump maps are stored (decides the DOT3 design)

| `image_useNormalCompression` | Format our ICD receives | Layout |
|---|---|---|
| 1 | `GL_COLOR_INDEX8_EXT` plus the shared palette (needs `sharedTexturePaletteAvailable`) | unswizzled; 16×16 non-uniform x/y codebook, z derived, entry 255 = "null normal" (`Image_init.cpp:1300-1394`; `Image_load.cpp:113-175, 271-275`) |
| 2 (low/medium spec default) | DXT5 "RXGB": precompressed DDS, or our FXT1 for a TGA | **x moved to alpha, R = 0** (`Image_load.cpp:276-279, 648-658, 1348-1350`) |
| 0 | RGBA8 | **also swizzled** (same `:653-658`) |

- **The swizzle breaks fixed-function DOT3 [F-h].** In modes 0 and 2 the bump texel's RGB is (0, y, z), so the
  ARB path's `DOT3_RGBA` would read x = −1 even on real DOT3 hardware. Mode 1 is the only one that feeds a
  fixed-function DOT3 correctly.
- **DOOM 3 sets mode 1 itself only on the NV10/NV20 paths [F-h]:** `Common.cpp:1531-1533` via `GetCardCaps`
  (`RenderSystem_init.cpp:2320-2323`). Low spec sets 2 (`Common.cpp:1489`), so our lane must pass
  `+set image_useNormalCompression 1`.
- **Evidence of both stores in the staged tree [F-h]:**
  - `pak001.pk4` holds 8,972 precompressed DDS, including 996 `*_local.dds` bump maps.
  - `pak002`/`pak004` hold TGA bump maps (559 and 881 `*_local.tga`).
  - Read with `unzip -l` on `/mnt/retro-share/Files/Games-Library/Doom3/base`.
- In mode 1 DOOM 3 skips the DDS for bumps and quantizes the TGA at load (`Image_load.cpp:1348-1350`).

### 1.5 Stencil shadows

- **Draw pattern [F-h].**
  - `RB_StencilShadowPass` enables `GL_POLYGON_OFFSET_FILL` with `glPolygonOffset(0, 1)` (r_shadowPolygonOffset −1)
    (`draw_common.cpp:1204-1207`; `RenderSystem_init.cpp:132-133`).
  - `RB_T_Shadow` draws each volume with `qglVertexPointer(4, …)` (homogeneous shadow cache), twice with
    `GL_Cull` and `glStencilOp` flipped (`:1146-1164`).
- **The restored retail version.** dhewm3 put back the original z-fail code. Without `glStencilOpSeparate` it is
  still two draws with cull flips (`dhewm3 neo/renderer/draw_common.cpp:1386-1460`, "LEITH: the (formerly
  patented) Carmack's Reverse code").
- **Measured per frame (r14; `renderlog_1.txt`) [F-h]:**

  | | Count |
  |---|---|
  | `glDrawElements` | 2,508 (2,148 with fewer than 50 triangles) |
  | interaction draws | 1,624 (812 surface × light pairs) |
  | shadow draws | 526 (263 volumes × 2) |
  | depth-fill draws | 238 |
  | triangles | 128 k |
  | lights | 28 |
  | `glTexGenfv` | 4,872 |
  | `glPrioritizeTextures` | 2,799 |
  | `glDrawElements` with offset on | 558 |

---

## 2. MesaFX architecture tour (the parts a DOOM 3 feature touches)

### 2.1 How extensions are enabled, and what Mesa core then accepts

- **Mechanism [F-h].** `fxDDInitExtensions` (`glide/fxdd.c:1906-2052`) calls `_mesa_enable_extension` on names
  in Mesa's table (`main/extensions.c:42-163`). That sets the `ctx->Extensions.*` flag found by struct offset
  (`set_extension`, `:344-365`).
- **The extension string is built lazily [F-h].** The first `glGetString(GL_EXTENSIONS)` triggers it, and the fx
  driver appends WGL names (`glide/fxdd.c:1684-1709`).
- **After that, enabling an extension fails [F-h].** `set_extension` refuses with `_mesa_problem("…after
  glGetString(GL_EXTENSIONS)")` (`main/extensions.c:349-353`).
- So every switch that changes the extension list must be decided before or at context creation.
- **Existing switches that already change the list [F-h]:**
  - `FX_POINT_PARAMS`, `FX_NO_PALETTED_TEXTURE`, `FX_NO_MULTITEXTURE`, `FX_SGIS_MULTITEXTURE` and
    `MESA_FX_ALLOW_VP`, all at `glide/fxdd.c:1929-2043`.
  - The Voodoo4+ branch (`:1978-1984`): `GL_ARB_texture_compression`, `GL_3DFX_texture_compression_FXT1`,
    `GL_EXT_texture_compression_s3tc`, `GL_S3_s3tc` and `GL_NV_blend_square`.
  - `HaveCmbExt` turns on `ARB`/`EXT_texture_env_combine` (`:2015-2017`).

| Extension (`main/extensions.c` line) | Flag | What Mesa core accepts once it is on | What our fx driver does today (if it were on) |
|---|---|---|---|
| `GL_ARB_texture_cube_map` (:67) | `ARB_texture_cube_map` | bind (`main/texobj.c:767-772`); 6 face targets in TexImage2D (`main/teximage.c:2183-2186`), CopyTex*, SubImage, compressed; TexParameter (`main/texstate.c:1249-1255`); enable (`main/enable.c:772-777`); cube Gets (`main/get.c:1057-1067`); completeness (`main/texobj.c:333-380`); state update sets `_ReallyEnabled = TEXTURE_CUBE_BIT` (`main/texstate.c:2968-2977`); swrast samples it (`swrast/s_texture.c:1780-2040`) | Bind and TexParam ignore the target (`glide/fxddtex.c:253, 312`); TexImage refuses the face (`:778`); `fx_check_IsInHardware` returns `FX_FALLBACK_TEXTURE_MAP` (`glide/fxdd.c:2129-2134`); `fxDDEnable` has no `GL_TEXTURE_CUBE_MAP` case (`glide/fxsetup.c:2646-2652`); emit drops R (`glide/fxvbtmp.h:204-225`); the texture manager downloads `Image[0][l]` only (`glide/fxtexman.c:446, 468, 500`) |
| `GL_ARB_texture_env_dot3` (:71) / `GL_EXT_texture_env_dot3` (:117) | same names | `GL_DOT3_RGB[A]` as `COMBINE_RGB` (`main/texstate.c:358-370`); two args (`:3045-3063`); swrast math (`swrast/s_texture.c:3191-3213`, alpha fix-up `:3476-3485`) | The Napalm `GL_COMBINE` switch has no DOT3 case: `default:` prints and sends uninitialised fields (`glide/fxsetup.h:413-499`); no fallback is raised |
| `GL_EXT_stencil_two_side` (:108) | `EXT_stencil_two_side` | `GL_STENCIL_TEST_TWO_SIDE_EXT` (`main/enable.c:949-955`); `glActiveStencilFaceEXT` (`main/stencil.c:249-263`); Func/Op/Mask write the active face (`:83-122, 136-152, 169-244`); swrast picks per facing (`swrast_setup/ss_triangle.c:296-305`, `ss_tritmp.h:57-60`) | `fxDDStencil*` cache the last call's arguments whatever the face (`glide/fxsetup.c:2269-2318`) and `fxSetupStencil` programs those (`:2321-2339`): with two-sided on, the back face's ops would silently replace the front's |
| `GL_EXT_paletted_texture` (:99) / `GL_EXT_shared_texture_palette` (:107) | on unless `FX_NO_PALETTED_TEXTURE` (`glide/fxdd.c:1938-1941`) | colour-index internal formats (`main/teximage.c:206, 1933`); `glColorTableEXT` | `GL_COLOR_INDEX8_EXT` → `_mesa_texformat_ci8` → `GR_TEXFMT_P_8` (`glide/fxddtex.c:1141, 1197-1198`); `convertPalette` (`:544-605`); the global palette is downloaded at once (`:640-648`); per-texture palettes at texture setup (`glide/fxsetup.c:921-927, 969-975, 1423-1436`) |
| `GL_NV_texgen_reflection` (:147) | on by default | `GL_REFLECTION_MAP` / `GL_NORMAL_MAP` texgen (`main/texstate.c:2145-2260`; `tnl/t_vb_texgen.c:252-315`) | already works (T&L is in software) |

### 2.2 The hardware/fallback decision, and what a fallback costs

**The pieces [F-h]:**

- **When it is checked:** `fxRunPipeline` (`glide/fxtris.c:1401-1474`) calls `fxCheckIsInHardware` whenever
  `_FX_NEW_IS_IN_HARDWARE` state changed (`glide/fxdrv.h:416-421`: texture, hint, stencil, buffers, colour,
  light).
- **What is checked:** `fx_check_IsInHardware` (`glide/fxdd.c:2060-2193`) returns one fallback bit
  (`glide/fxdrv.h:837-848`):
  - render mode;
  - stencil without hardware stencil (`:2068-2069`);
  - draw buffer;
  - blend equations (min/max, `:2077-2091`);
  - logic op;
  - 16-bpp colour mask (`:2120-2124`);
  - any texture target but 1D/2D (`:2129-2134`);
  - texture borders;
  - pre-Voodoo2 BLEND env modes;
  - a multitexture env pair, but only without combine-ext (`:2178-2185`).
- **Entering the fallback:** `_swsetup_Wakeup`. Every later primitive goes to swrast (`glide/fxtris.c:1556-1562`).
- **Leaving it:** the hardware render functions are reinstalled (`:1564-1580`).
- **Partial fallbacks** (smooth, stippled or unfilled primitives) use the `FX_FALLBACK_BIT` rasterizer table:
  `fx_fallback_tri` → `_swrast_Triangle` (`:205-217`). `fx_translate_vertex` copies only s, t and q per TMU
  (`:150-202`), so a cube R coordinate cannot survive that route.
- **Software spans touch the framebuffer through Glide's LFB [F-h]:**
  - colour read: `grLfbReadRegion` (`glide/fxddspan.c:427-434`);
  - depth and stencil read: `:468-479, 500-512`;
  - writes: `grLfbLock` pointers (`:82-98`).

**Cost of a fallback [I-h]:**

- **Read cost.** An uncached video-memory read costs about 0.45-1 µs per dword. That is the vendor's "~1 µs"
  per uncached read (`VH5/CFIFO.C:12-15`, as cited in `vcr-kmd/evidence/d3dplan_1112/designs/G56.md:76, 192`).
  A depth-tested, blended span reads two dwords per pixel.
- **One interaction pass over 100 k pixels:**
  - about 200 k reads, i.e. 0.09-0.2 s;
  - plus about 100-300 cycles of swrast work per pixel, about 10-30 ms;
  - roughly 1-3 whole frames of today's DOOM 3 at 12.7 fps, for a single pass.
- **Under anti-aliasing,** our Glide refuses multi-chip AA LFB reads outright (h5 fork commit `631221b`), so a
  fallback is not even correct there.
- **Rule:** no feature may rely on the fallback for any draw DOOM 3 makes every frame.
- **Make it visible [I-h]:** count fallback entries per reason and put the totals in `C:\retrogl.log`. Today the
  only output is stderr behind `MESA_FX_INFO`.

### 2.3 Texture environments onto the Napalm combiners

**Dispatch and unit mapping [F-h]:**

- `fxSetupTexture_NoLock` (`glide/fxsetup.c:1840-1882`) sends a combine-ext board (`HaveCmbExt`) to:
  - `fxSetupTextureDoubleTMUNapalm_NoLock` when units 0 and 1 are both 1D/2D;
  - otherwise to the single-TMU or none variants (`glide/fxsetup.h:606-825`).
- **The OpenGL-to-Glide unit mapping is reversed:** GL unit 0 → TMU1 (upstream), GL unit 1 → TMU0 (downstream)
  (`glide/fxsetup.h:772-774`).
- GL `PREVIOUS` on unit 1 is therefore `GR_CMBX_OTHER_TEXTURE_*`. On unit 0 it is the iterated colour
  (`:182-190`).
- The colour and alpha combine units are put in passthrough (`:572-597`). All the work is done in the TMU
  combiners (`grTex{Alpha,Color}CombineExt`, through `fx_sh_grTexCombineExtPair`, `:600`).

**Formula and sources.** The TMU combiner computes `(A modeA + B modeB) × C + D`, then `<< Shift`, then an
optional invert (`glide/fxsetup.h:788-797`). Sources are `GR_CMBX_*`; modes are
ZERO / X / ONE_MINUS_X / NEGATIVE_X / X_MINUS_HALF (`h5/g3ext.h:122-148`).

**GL_COMBINE coverage, and what the missing modes would map to:**

| GL_COMBINE mode | Today (`glide/fxsetup.h`) | Exact Napalm mapping |
|---|---|---|
| REPLACE / MODULATE / ADD | handled (`:414-462`) | (Arg0 X) + 0 / (Arg0 X) × Arg1 / (Arg0 X + Arg1 X) |
| INTERPOLATE | handled; prints "WRONG" for an inverted operand 1 (`:464-495`) | (Arg0 − Arg1) × Arg2 + Arg1 |
| SUBTRACT | **default: garbage** | (Arg0 X + Arg1 NEGATIVE_X) × 1 |
| ADD_SIGNED | **default: garbage** | (Arg0 X + Arg1 X_MINUS_HALF) × 1 |
| DOT3_RGB[A] | **default: garbage** | **not expressible** (no cross-channel sum) → the palette emulation (section 3.3) |
| ATI combine3, crossbar | not advertised | — |

**Where DOT3 and cube state must be intercepted:**

1. `fx_check_IsInHardware`: classify as "emulated", "skip" or "fallback".
2. `fxSetupTexture_NoLock`: dispatch to an emulated-mode setup *before* the 1D/2D tests.
3. `fxChooseVertexState` (`glide/fxvb.c:743-795`): which GL unit feeds which TMU slot. Today this comes from
   `ctx->Texture._EnabledUnits`. An emulation that consumes unit 1 (DOT3) must stop that unit from being emitted.
4. `fxRunPipeline`'s per-TMU scale update (`glide/fxtris.c:1431-1447`).

One `fxMesa->hwUnits` mask, computed once per state change, should feed all four **[I-h]**.

### 2.4 Texture objects, upload, palettes and texture memory

**Driver data [F-h]:**

- Per texture object: `tfxTexInfo` (`glide/fxdrv.h:288-330`) has a single `GrTexInfo info`, `tm[2]` TMU memory
  ranges, `whichTMU`, filter/clamp/mip state, and one per-texture palette (`paltype`, `palette`).
- Per image: `tfxMipMapLevel` (`:253-282`) holds width/height, aspect scale and Glide format.
- `fxTexValidate` builds `info` from `Image[0][…]` (`glide/fxsetup.c:424-530`).
- `fxTMMoveInTM_NoLock` (`glide/fxtexman.c:393-530`) allocates and downloads `Image[0][l]` per mip:
  - for one TMU;
  - for `SPLIT` (odd and even levels on the two TMUs);
  - for `BOTH` (two copies).
- **Unified texture memory (UMA) [F-h].** Napalm exposes it, so `fxTMFindStartAddr` uses the TMU0 pool for both
  TMUs (`:195-197`) and evicts least-recently-used / lowest-priority objects (`:312-375`). `fxTMInit` enables it
  (`:865-867`).

**Palettes [F-h]:**

- `convertPalette` picks `GR_TEXTABLE_PALETTE_6666_EXT` for formats with alpha when `HavePalExt`, otherwise
  `GR_TEXTABLE_PALETTE` (`glide/fxddtex.c:544-605`).
- Our h5 Glide **broadcasts every palette download to both TMUs**, whatever TMU argument it is given:
  `GLIDE_POINTCAST_PALETTE` is undefined, so `hw = SST_CHIP(hw,0xE)` and the packet chip field is `0x06`
  (`h5/gtexdl.c:424-457`).
- A full 256-entry download is 32 register groups of 9 dwords: about **1.15 KB of command FIFO**.
- **Switching table type retypes the TMUs [F-h].** Glide changes the textureMode of every TMU holding a P_8
  texture between P_8 and P_8_RGBA (`h5/gtexdl.c:607-628`). `grTexSource` picks P_8_RGBA whenever the current
  table is 6666 (`h5/gtex.c:2933-2942`).
- **Consequences [I-h]:**
  - Two paletted textures with different palettes cannot be bound to the two TMUs at once.
  - A per-draw DOT3 palette as 6666 gives a 6-bit dot in all four channels. That is what the alpha-only DOOM 3
    bump pass needs.

### 2.5 The vertex pipeline: where per-draw and per-triangle work can run

`fx_pipeline` (`glide/fxdd.c:1714-1727`) runs these Mesa stages, each with check and run callbacks
(`tnl/t_context.h:462-512`) and executed by `_tnl_run_pipeline` (`tnl/t_pipeline.c:118-168`):

1. vertex transform (`tnl/t_vb_vertex.c:130+`)
2. normal transform
3. lighting
4. fog coordinate
5. texgen (`tnl/t_vb_texgen.c:355-520`; object-linear = `_mesa_dotprod_tab`, plain C)
6. texture matrix
7. point attenuation
8. vertex program, when compiled in
9. render

`run_render` (`tnl/t_vb_render.c:266-332`) calls, in order:

- `Render.Start`;
- `Render.BuildVertices` (`fxBuildVertices`, which writes 64-byte `GrVertex`es: `glide/fxglidew.h:118-142`,
  `glide/fxvb.c:702-741`);
- the primitive tables;
- the **Multipass** loop, which renders the same built vertices again while `Multipass(ctx, ++pass)` returns true
  (`:304-329`);
- `Render.Finish`.

| Hook | Runs once per | Sees | Good for |
|---|---|---|---|
| new tnl stage, inserted before `_tnl_render_stage` (`glide/fxdd.c:1725`) | draw (each pipeline run; at most 3025 vertices, `tnl/t_context.c:94`) | final `VB->TexCoordPtr[]` (after texgen and texture matrix), clip coords, colours | per-draw light vector; cube face classification per vertex; replacing a texcoord array |
| `Render.Start` (today `fxCheckTexSizes`, `glide/fxvb.c:673-699`) | draw, after hardware state setup (`fxSetupFXUnits`, `glide/fxtris.c:1421-1422`) | the same VB | **palette build and download before the draw's triangles** |
| `Render.BuildVertices` wrapper | draw | the built `GrVertex` array | per-vertex corrections written into colour slots; per-face (s,t,q) |
| rasterizer table / template triangles (`tnl_dd/t_dd_tritmp.h`, instantiated at `glide/fxtris.c:675-735`, chosen at `:1311-1386`) | triangle (only when `render_index != 0`) | window coords, area sign (`t_dd_tritmp.h:127-137`) | facing split; cube face binning; polygon offset (today) |
| `PrimTabVerts/Elts` | primitive | element lists | batched submission (`glide/fxtris.c:1220-1240`) |
| `ClippedPolygon` (`glide/fxtris.c:1250-1293`) | clipped polygon | clip-generated vertices (written by `interp`, `glide/fxvbtmp.h:252-352`) | must bin too, or clipped triangles escape a binning scheme |
| `Render.Finish` (`glide/fxtris.c:1509-1515`) | draw | — | flush face or facing bins |
| `Render.Multipass` (`glide/fxtris.c:1582`; today `fxMultipass_ColorSum`, `:1620-1690`) | extra pass over the same built vertices | — | two-sided stencil by cull-flipped second pass; any "same geometry, other state" pass |

Three more facts that matter **[F-h]**:

- **The fast path.** When `render_index == 0`, the batched `fx_render_tab_*` (one `grDrawVertexArray[Contiguous]`
  per primitive) is used. Any raster flag (offset, two-side lighting, unfilled, flat) switches to the generic
  per-triangle tables (`glide/fxtris.c:1359-1367`).
- **The vertex layout is fixed.** `FX_setupGrVertexLayout` always enables XY, PARGB, Q, Z and ST0
  (`glide/fxglidew.c:122-150`). Q0, ST1 and Q1 follow the STW hints.
- **The real FIFO cost per vertex.** A shadow-volume vertex still carries colour and texcoords. Quake III
  measures about 31 bytes per vertex (335 KB for 10,780 vertices: `perf_1215/README.md:137-141`).

### 2.6 Stencil

- **Availability [F-h].** Hardware stencil (`haveHwStencil`) exists only in 32 bpp with PIXEXT
  (`glide/fxapi.c:750`). The stencil hooks are installed only then (`glide/fxdd.c:2289-2293`).
- **Ops [F-h].** `convertGLStencilOp` maps GL ops, including `INCR_WRAP`/`DECR_WRAP`, onto `GR_STENCILOP_*`
  (`glide/fxsetup.c:2243-2266`; `h5/g3ext.h:101-108`).
- **Clears [F-h].** Stencil-only clears stay on the card (`grBufferClearExt` with colour and depth masked:
  `glide/fxdd.c:361-372`).
- **Culling [F-h].** `fxSetupCull` maps CullFace/FrontFace to `GR_CULL_NEGATIVE`/`POSITIVE`
  (`glide/fxsetup.c:2551-2583`).
  - `GL_FRONT_AND_BACK` just returns, leaving the previous mode. This is a small pre-existing bug: GL says draw
    no polygons.
  - Glide culls in software for single triangles (`h5/gxdraw.c:210-260, 269-290`) and through the setup packet
    header for vertex arrays (`h5/gglide.c:4773-4810`).

### 2.7 Versioning, logging, switches, profiler

- **Version [F-h].** `VERSION` (0.1) plus `.buildnum` → `0.1.N`. `build-mesafx-retail.sh` rewrites the single
  tag line in `glide/fxdd.c:1654` (`rgl_build_tag`, GL_VERSION) and refuses a tag in GL_RENDERER
  (`build-mesafx-retail.sh:52-72`, pinned by `tests/python/test_icd_build_tag_source.py`).
- **Version, cont. [F-h].** The fork's own source keeps a stale tag ("0.1.84" in this clone); the build rewrites
  it.
- **Log [F-h].** `rgl_log` appends one flushed line per call to `C:\retrogl.log` (`glide/fxrlog.h:26-41`).
  `rgl_sync` is the disk-flushed trace behind `RETROGL_SYNCTRACE` (`:57-93`). `rgl_log_x` serves files without
  `windows.h` (`glide/fxwgl.c:86-99`).
- **Switches, current convention [F-h].**
  - Read once, inside the first `fxSetupShadowReset` after the board opens (`glide/fxsetup.c:169-180`), through a
    pure helper (`fxst_shadow_switch`, `fxtc_mode`, `fxc16_switch`).
  - Every context names its switch values in one log line (`glide/fxapi.c:880-920`).
  - `fxDDInitExtensions` runs later (`glide/fxapi.c:1051`), so a switch read there can gate an extension.
- **Profiling [F-h].** `RETROGL_PROF=<file>` is a render-thread EIP sampler (`glide/fxprof.c:1-25`).
  `FX_PROFILE=1` adds counters and cycle timers (`glide/fxsetup.c:70-85`, `glide/fxtris.c:1452-1470`).
- **Control Panel coupling [F-h].** A row only the ICD reads is judged by finding its `getenv` name as a
  NUL-terminated literal in the DLL image (`ctl_logic.h:478-528`; the `RETROGL_TEXCOMPRESS` row is at `:384`).
  A value the ICD does not know cannot be detected that way; that is the open `force` problem
  (`perf_1215/forcefxt1/README.md:41-43`).
- **Proposed fix.** r10 proposes `RETROGL_CAP:<VAR>=<value>` markers, so every switch below should ship with them.

### 2.8 Test conventions

- **Decision headers [F-h].** Each lives in the fork as pure C: no Win32, no Glide headers. Examples:
  `fxstatetex.h`, `fxtexcomp.h`, `fxcolor16.h` (`glide/fxstatetex.h:24-28`).
- **Native tests [F-h].** `tests/native/test_icd_<x>.c` includes the true header from the fork clone with
  `__has_include`, and otherwise a byte-identical `tests/native/<x>_pin.h` (`tests/native/test_icd_texcompress.c:108-117`).
- **Python source tests [F-h].** `tests/python/test_icd_<x>_source.py` checks:
  - the pin equals the fork;
  - every call site is guarded;
  - the off path equals the previous build call for call;
  - the literal `getenv` exists;
  - the log lines exist.
  It **skips loudly** without a fork clone.
- **Bookkeeping [F-h].** Rows go into the `tests/README.md` fix→test table (for example `:273-277`), and
  `bash tests/run_all.sh` runs everything.

---

## 3. Implementation map, feature by feature

**Switch policy for all of them [I-h]:**

- Default off: the stock ICD stays "honest about the chip" (`perf_1215/doom3/README.md:35-39`).
- Opt-in per title, from the launcher: `Play DOOM 3.bat` already runs `start "" DOOM3.exe +set …`, and the child
  inherits the batch's environment.
- Read once at board open, logged, and counted at context destroy.
- Each feature is a single decision header with its own pin and native test.

### 3.1 Extension advertisement and the "skip" compatibility mode (cheapest first step)

**Code changes.**

- `glide/fxdd.c` `fxDDInitExtensions`:
  - `RETROGL_CUBEMAP` / `RETROGL_DOT3` ∈ {off (default), skip, emulate} turn on `GL_ARB_texture_cube_map`
    and `GL_ARB_texture_env_dot3`, and optionally `GL_EXT_texture_env_dot3` (same math, different enums).
  - Set `ctx->Const.MaxCubeTextureLevels` to at most 10 (512²) or 11. The default is 12 / 2048², which is
    96 MB for an RGBA cube (`main/context.c:1056`).
- **"skip"** means: a draw that needs a cube unit or a DOT3 combine the emulation cannot do is not drawn at all.
  - Decide it in `fx_check_IsInHardware`, as a new non-fallback result, so it never enters swrast.
  - Count it.
  - For DOOM 3 this gives today's look (no bump, skies blank) with the **stock** exe, so the 2-byte patch is no
    longer needed.

**Storage (needed by both modes) [I-h].**

- Cube faces must still be stored, because swrast is never used for them and Gets/proxies must behave.
- Route a face target in `fxDDTexImage2D` / `fxDDTexSubImage2D` / `fxDDCompressedTexImage2D` into the fx store
  with a `tfxMipMapLevel` per face. `fxIsTexSupported` (`glide/fxddtex.c:775-789`) must accept the six face
  targets.
- `fxDDTexBind` and `fxDDTexParam` must allocate `tfxTexInfo` for a cube object (`:253, 312`).
- `fxDDEnable` must raise `FX_NEW_TEXTURING` for `GL_TEXTURE_CUBE_MAP` (`glide/fxsetup.c:2646-2652`).

**Cost and risks.**

- CPU: one classification per state change, about 0. GPU: none. Quality: equals the patched exe.
- **Risks:**
  - **Every** OpenGL title on the box would see the two extensions. UT2004, Serious Sam SE and Tenebrae-class
    engines would then take cube or DOT3 paths and get skipped draws. Hence per-title only.
  - The extension string grows by about 50 bytes (old engines copy it into fixed buffers).
  - The 3dfx Control Panel must show the choice as a `RETROGL_CAP:` marker (r10).

### 3.2 GL_ARB_texture_cube_map on the card: per-face projective sampling

**Idea [I-m].**

- GL picks the face from the largest component (`swrast/s_texture.c:1780-1830`) and then samples
  (s, t) = (sc/|ma| + 1)/2, (tc/|ma| + 1)/2.
- If a triangle lies entirely within one face, that is a **projective** 2-D mapping. A Napalm TMU does it exactly
  when given s' = 0.5·sc + 0.5·|ma|, t' = 0.5·tc + 0.5·|ma|, q = |ma|. The per-pixel divide and the mip LOD are
  the hardware's, matching GL's per-face LOD.
- The per-TMU q (`GR_STWHINT_W_DIFF_TMUx`) is already used for projective texturing (`glide/fxvb.c:673-699`,
  `glide/fxvbtmp.h:204-225`).

**Data structures, in `tfxTexInfo` (`glide/fxdrv.h:288`):**

- `isCube`;
- `faceStride`: `grTexTextureMemRequired(BOTH, &info)` rounded to `textureAlign`;
- `cubeKind` (GENERIC / NORMALIZE / CONST) and `cubeConst[3]`: classified once at upload; the DOT3 path (3.3)
  uses them.

**Download.** In `fxTMMoveInTM_NoLock`, allocate `6 × faceStride` in one range and loop over faces,
downloading `Image[f][l]` (`glide/fxtexman.c:440-470`).

**Validation.** `fxTexValidate` checks all six faces (`glide/fxsetup.c:424-530` reads `Image[0][…]` only today).

**Per draw, in a new "cube" tnl stage before render:**

- For each vertex of a cube unit, classify the face from `VB->TexCoordPtr[u]` (s, t, r) and store the face id.
- The emit writes the projective (s', t', q) for the vertex's own face.

**Per triangle, in a binning triangle function, i.e. a new `FX_CUBE_BIT` raster index:**

- If all three vertices share a face, append the triangle to that face's bin.
- Otherwise **split** the triangle against the face-boundary planes in direction space (|x| = |y| and so on).
  Interpolate new vertices in clip space with the existing `interp` machinery (`glide/fxvbtmp.h:252-352`) into
  a scratch `GrVertex` array; the 25 clip slots in the vertex buffer are not enough.
- Append each piece to its face's bin.
- `ClippedPolygon` must bin too.

**Flush, in `Render.Finish`.** For each non-empty face: `grTexSource(tmu, base + f × faceStride, …)` then one
`grDrawVertexArray(GR_TRIANGLES, …)`.

**Cost [I-m]:**

| Item | Cost |
|---|---|
| per vertex (CPU) | about 15-25 cycles (3 fabs, 2 compares, 2 multiply-adds) |
| per triangle (CPU) | about 10 cycles |
| per spanning triangle (CPU) | about 500-2,000 cycles to split |
| per non-empty face (CPU) | one TMU source switch, about 1 µs |
| card | the same fill as GL, plus duplicated vertices for shared edges (+5-20 % vertices for a sky mesh) |
| texture memory | 6 × face size |
| DOOM 3 normalization cube in ARGB8888 with mips | about 32 KB |

**Quality [I-m].** Equal to period non-seamless cube mapping (DX8 hardware also had no cross-face filtering).
A bilinear seam with `CLAMP_TO_EDGE` at face edges is what GL specifies anyway.

**Fit [I-m].** Good, using only Glide 3 primitives already in use.

**Risks:**

- Texgen-generated R for `GL_REFLECTION_MAP` must reach the stage.
- Emit has no R today, so the stage must keep its own (s, t, r) side array for the clip `interp`, the same way
  `interp_extras` keeps colours (`glide/fxvb.c:100-145`).
- Large sky triangles split often.
- Two cube units at once on two TMUs is fine, but binning by face pairs gives up to 36 bins.

### 3.3 GL_ARB_texture_env_dot3: per-draw palette DOT3 (the DOOM 3 pattern), on the card

**Pattern detected, in `fx_check_IsInHardware` plus a helper in `fxdot3.h` [I-h]:**

- One unit is 2-D, paletted (`MESA_FORMAT_CI8` → P_8), with env MODULATE by a constant white primary colour, or
  REPLACE.
- The other unit has env COMBINE and `ModeRGB` ∈ {DOT3_RGB, DOT3_RGBA, and the `_EXT` forms}, with
  {SourceRGB0, SourceRGB1} = {TEXTURE, PREVIOUS}, operands SRC_COLOR and scale 1.
- That unit's L source is one of:
  - (a) a cube map of kind NORMALIZE: L = normalize(texcoords);
  - (b) a cube map of kind CONST (DOOM 3's `_ambient`): L = the constant;
  - (c) `PRIMARY_COLOR` holding (L+1)/2.
- Anything else is "skip" or the software fallback, by switch, and is logged.

**Per draw, in a `Render.Start` wrapper.** It runs after hardware state setup and before any triangle:

- **L_draw** = normalize(Σ L_v) over the vertices in `VB->TexCoordPtr[light unit]`, or the decoded colours.
  About 3 adds per vertex; DOOM 3's draws are small (2,148 of 2,508 have fewer than 50 triangles).
- **Palette** P[i] = round(63 · clamp(N_i · L_draw, 0, 1)) in all four 6666 channels, for i = 0..254.
  N_i = (palette rgb − 128)/127 is decoded once when the app loads its palette (`fxDDTexPalette`,
  `glide/fxddtex.c:610-650`). For DOOM 3 entry 255 (the "null normal") gives 0.
- **Download:** `grTexDownloadTableExt(tmu, GR_TEXTABLE_PALETTE_6666_EXT, …)`. Glide then retypes the P_8 TMU to
  P_8_RGBA (`h5/gtexdl.c:607-628`).
- Set `fxMesa->palOwner = DOT3`. The app's palette is downloaded again lazily, at the next ordinary paletted
  setup (`glide/fxsetup.c:921-927, 969-975, 1423-1436`, which must test `palOwner` as well as
  `haveGlobalPaletteTexture`).

**Texture setup, a new `fxSetupTextureDot3Napalm_NoLock`.**

- Single-TMU, bump unit only. TMU combine RGB and A = REPLACE(local texture); or, with the correction below,
  MODULATE(texture, iterated) with Shift 1.
- `hwUnits` excludes the light unit, so `fxChooseVertexState` emits only the bump unit's texcoords.

**Optional per-vertex correction [I-m].**

- In tangent space the geometric normal is +z, so N·L_v ≈ (N·L_draw) · (L̂_v.z / L̂_draw.z) for gently bumped
  normals.
- Write f_v/2 into `pargb` (the GL primary colour is constant white in this pass, so overriding it is safe) and
  shift the combiner output ×2.
- Cost: one `rsqrtss` plus a few multiplies per vertex.

**Data.** `fxMesa->normals[256][4]` (16-byte aligned), `dot3Pal[256]`, `palOwner`, `hwUnits`, the per-draw L,
and counters.

**Cost per bump draw [I-m]:**

| Item | Cost |
|---|---|
| L sum | about 0.1 µs for 50 vertices |
| 255 dot products, clamp, pack | about 1-3 µs scalar (about 0.5-1 µs with SSE1 4-wide) |
| Glide palette loop plus about 1.15 KB of write-combined FIFO | about 6-12 µs at the 100-200 MB/s rate modelled for this board (`d3dplan_1112/designs/G47.md:431-434`, an inferred rate) |

So **about 8-15 µs per draw**. demo1 has 812 bump draws per frame (r14), so **about 6-12 ms per frame** for the
palettes alone.

**The larger price is the pass itself [I-m]:**

- 812 more draws and about 33 k more triangles go through software T&L and per-draw state validation.
- At today's ~80 ms per frame that is plausibly 10-20 ms, until cross-pass vertex reuse (3.7) and the per-draw
  churn fixes in r14 (`glPrioritizeTextures`, `glTexGenfv`) land.
- The card's cost, one single-texture alpha pass over the lit area, is negligible on 4 chips at 640-1024 px.

**Quality versus a DX8 card [I-m]:**

| | DX8 card | This emulation |
|---|---|---|
| L | per-pixel normalized (cube map) | constant per draw (plus the per-vertex z correction) |
| normals | 8-bit-per-axis normal maps | DOOM 3's own 16×16 non-uniform x/y codebook (the NV10-path data) |
| dot precision | 8-9 bit signed | 6-bit result |

- Bumps and light direction read correctly on distant or large lights. Near lights on big walls lose the
  highlight's position across the surface. Banding is visible in dark gradients.
- That is **better than no bump mapping, and roughly GeForce2/NV10-path bump quality** on DOOM 3's own data.

**Fit [I-h].** Good: one TMU, the palette RAM, and the alpha path DOOM 3 already uses. Nothing is done per pixel
on the CPU.

**Risks:**

- (1) It is DOOM 3-pattern specific. A DOT3 between two arbitrary RGB textures is not covered and stays skip or
  fallback.
- (2) Palette broadcast (2.4): a second paletted texture on the other TMU in the same draw would be corrupted.
  The pattern requires the other TMU to be unused.
- (3) The `RETROGL_EXT_SHADOW` texture shadow must not skip a `grTexSource` after a table-type switch. Glide
  retypes textureMode itself, so this is consistent [I-m], but it needs a native test.
- (4) `FX_NO_PALETTED_TEXTURE` (a GoldSrc workaround) disables the shared palette and with it this path.
- (5) DOOM 3 must get `+set image_useNormalCompression 1`. Whether `execMachineSpec` overrides it is to be
  verified on the box.
- (6) RXGB or RGBA8 bump maps (modes 0 and 2) would need a driver-side quantizer:
  - k-means or median cut over (x from alpha, y, z), once per texture at first DOT3 use, cached in `tfxTexInfo`;
  - CPU about 10-50 ms per 256² texture [I-l].
- **Variant worth a prototype ("pass fusion") [I-l].** The falloff pass (alpha = falloff via texgen on unit 0)
  and the DOT3 pass draw the same geometry back to back.
  - The emulated DOT3 leaves the second TMU free, so an ICD that defers pass 1 and recognises pass 2 could draw
    alpha = falloff × dot in **one** two-TMU pass.
  - That saves 812 draws per frame; bump mapping would then cost about the same as no bump.
  - It is brittle, because it needs app-specific state tracking across draws.

### 3.4 Complete the combine-ext mapping (SUBTRACT, ADD_SIGNED) and kill the garbage default

**Changes [I-h].** In `glide/fxsetup.h:413-556`:

- Add the two RGB and alpha cases with the mappings from 2.3.
- Initialise both combiner structs at declaration (`:165-166`).
- In `fx_check_IsInHardware`, return a fallback (or "skip") for any combine mode this mapping does not
  implement. `INTERPOLATE` with an inverted operand 1 is wrong today (`:479-482`).

**Cost.** CPU: none. GPU: none.

**Quality.** Exact; ADD_SIGNED's −0.5 bias is exact in X_MINUS_HALF.

**Risks.** This changes behaviour for any game that uses these modes today. That would only be games that were
rendering garbage, so the change needs a quick title sweep.

**Tests.** A native table test of every GL combine mode against the Napalm formula, and the swrast formula as
oracle (`texture_combine`, `swrast/s_texture.c:2823+`).

### 3.5 GL_EXT_stencil_two_side (API completeness; not used by stock DOOM 3)

**Fix the per-face state first [I-h].**

- `fxDDStencilFunc/Mask/Op` should only raise `FX_NEW_STENCIL`.
- `fxSetupStencil` should program from `ctx->Stencil.*[face]` (`main/stencil.c:83-244`) instead of the last
  call's arguments (`glide/fxsetup.c:2269-2339`).
- Give `tfxUnitsState` two-element arrays.
- Hook `GL_STENCIL_TEST_TWO_SIDE_EXT` in `fxDDEnable` → `FX_NEW_STENCIL | FX_NEW_CULL`.

**Rendering. (a) The facing split (preferred) [I-m].**

- A new raster index bit.
- The template's triangle computes `facing = AREA_IS_CCW(cc) ^ _FrontBit` (`tnl_dd/t_dd_tritmp.h:127-137`) and
  appends the triangle to a front or back pointer list. `ClippedPolygon` does the same.
- `Render.Finish` issues the front list with the front ops, then the back list with the back ops, with cull
  forced off for both. Two batched `grDrawVertexArray` calls.
- CPU: about 15-25 cycles per triangle plus 3 pointer stores. Command FIFO: unchanged (1×).

**Rendering. (b) Cull-flip multipass [I-m].**

- Set `Multipass = fxMultipass_TwoSide`. Pass 0 culls back faces with the front ops; pass 1 culls front faces
  with the back ops. The hardware culls the other half.
- CPU: no per-triangle work, but **2× the vertex bytes per triangle** written to the FIFO. Write-combined stores
  are CPU time, about 0.7-1.4 µs per textured triangle by the G47 model.
- Prefer (a) whenever the batch is large.
- `fxMultipass_ColorSum` already owns the Multipass slot (`glide/fxtris.c:1582`), so the two would need chaining.

**Value for DOOM 3: none [F-h].** See point 4 of section 0. For ReinventFX-style titles or a remake that calls
`glActiveStencilFaceEXT`, the saving is one T&L pass per volume.

**Quality.** Exact GL semantics. Stencil still clears with the front write mask.

**Risks.** Stencil exists in 32 bpp only, so in 16 bpp two-sided stencil would mean the software fallback. Do not
advertise it there.

### 3.6 Constant polygon offset → hardware Z bias (keeps shadows and decals batched)

**Change [I-m]:**

- Add `ctx->Driver.PolygonOffset` (Mesa calls it: `main/polygon.c:228-229`) → `FX_NEW_DEPTH`.
- In `fxDDChooseRenderState` (`glide/fxtris.c:1311-1386`), when
  `OffsetFactor == 0 && OffsetFill && !OffsetLine && !OffsetPoint`:
  - do **not** set `FX_OFFSET_BIT`;
  - instead set `unitsState.depthBias` = round(units × MRD) in Glide bias units;
  - `fxSetupDepthTest` (`glide/fxsetup.c:2224-2236`) calls `grDepthBiasLevel(depthBias)`, and 0 when offset is
    off.
- The chip adds a 16-bit signed bias to Z (`zaColor`; `h5/gglide.c:3598-3619`); `SST_ENZBIAS` is set with every
  depth mode (`:3744-3760`).

**Cost [I-m].**

- CPU: removes `triangle_offset` (2.3 %).
- It also moves the 558 offset draws per frame from one `grDrawTriangle` per triangle to batched arrays; part of
  the 8.3 % in `_internal_trisetup` + `grDrawTriangle` + the cull function is per-call overhead.
- Estimate about 3-6 % of the frame. GPU: none. Quality: identical when the bias step equals one 24-bit Z unit.

**Risks.**

- The bias step in 24-bit-Z, 32-bpp mode is **unknown** [I-l]. Glide shifts it by 8 bits for a W-buffer
  (`:3605-3606`) but not for Z.
- So measure it on `.124`: coplanar quads at bias ±k, find where the decal wins. Then pin the scale in a header.
- A slope factor that is not zero (other games) keeps the per-triangle path.

### 3.7 CPU enablers that make the features affordable

**DrawElements compaction (`tnl/t_array_api.c:288-405`) [I-m].**

- Replace `fallback_drawelements` with this:
  - walk the index list once with a stamp array of `VB->Size` entries;
  - gather each referenced vertex once into contiguous temporary arrays (position, texcoords, colour);
  - rewrite the indices, and cut a chunk at 3000 unique vertices on a whole-triangle boundary;
  - call `_tnl_draw_range_elements` per chunk.
- Prior art: Mesa 7's `vbo_split_copy.c` ([Apple open source mirror](https://opensource.apple.com/source/X11server/X11server-85.3/mesa/Mesa-7.0.4/src/mesa/vbo/vbo_split_copy.c.auto.html)).
- Cost: about 5-10 cycles per index plus about 20-40 cycles per gathered vertex.
- Saving: the immediate-mode path (about 3.3 % directly), plus repeated T&L of shared vertices in every affected
  draw. The size is unknown; measure the share of draws taking the fallback by counting them.

**Cross-pass transform reuse [I-m].**

- Cache key:
  - (VBO name + a generation counter bumped by `glBufferData`/`SubData`/`Map`, or a client pointer only when it
    lives in a VBO);
  - stride, start, count, the index set (after compaction: a hash of the gathered list), `_ModelProjectMatrix`
    contents, and clip planes.
- Payload: `ClipPtr` / `NdcPtr` / `ClipMask` / `ormask`.
- Hook: the start of `run_vertex_stage` (`tnl/t_vb_vertex.c:130+`) skips `TransformRaw` and the cliptest on a
  hit.
- `fxBuildVertices` already re-emits only the changed inputs (`glide/fxvb.c:702-741`), so texgen-only passes can
  stay cheap.
- Targets in DOOM 3: the depth fill plus 2 (3 with bump) interaction passes of a surface, and the 2 draws of
  every shadow volume (r14).
- **Risks:** stale cache after an untracked client-array write. Never cache client arrays that do not live in a
  VBO. Pin the invalidation rules in a native test.

**Per-draw state churn.** See r14: `glPrioritizeTextures` and `glTexGenfv` each raise `_NEW_TEXTURE`.

### 3.8 The other article features, as far as they touch the ICD

| Feature | Where in MesaFX | Cost / verdict |
|---|---|---|
| **FXT1 forceable** | exists: `RETROGL_TEXCOMPRESS=force` (0.1.92) | measured +9-35 % (`perf_1215/forcefxt1/README.md:9-37`) [F-h]; DOOM 3 low spec already ships precompressed DXT, stored natively as `GR_TEXFMT_ARGB_CMP_DXT*` (`glide/fxddtex.c:1212-1218, 2081-2216`) [F-h] |
| **Pixel shader emulation** ("shaders converted on the fly … to a blended texture format the VSA-100 can use", article p. 5) | the per-draw palette (3.3) *is* such a conversion: a one-instruction "shader" (N·L) baked into a 256-entry lookup [I-l that this is what they mean] | General per-texel baking per frame is ~0.5-1 ms per 256² surface per light on this CPU, plus ~64 KB upload (0.3-0.6 ms) → only viable as a cache for static light–surface pairs [I-m]; `ARB_fragment_program` in Mesa 6.2.2 would be swrast per pixel = fallback cost (2.2) [F-h] |
| **Two-sided stencil** | 3.5 | API only; not used by stock DOOM 3 |
| **"Stencil shadows accelerated"** | stencil already on the card in 32 bpp [F-h]; the CPU levers are 3.6 and 3.7 | — |
| **HSR / triangle merging / strips** | Glide-side; ICD strips measured with no gain (0.1.87) and the pixel-exact HSR culler lost 4-20 % (`perf_1215/reinventfx/README.md:117-158`) [F-h] | — |
| **Quincunx AA, LOD bias −1/−2** | ICD only picks the AA pixel format (`glide/fxapi.c:680-720`) and offers `FX_LOD_BIAS` (`glide/fxsetup.c:945-953`) [F-h]; quincunx resolve is a Glide/scan-out matter | `GL_TEXTURE_LOD_BIAS_EXT` is applied to **both** TMUs whatever the unit (`glide/fxddtex.c:283-291`), a small pre-existing bug [F-h] |
| **Dashboard** | an overlay would be drawn in `fxMesaSwapBuffers` before `grBufferSwap` (`glide/fxapi.c:1379-1490`), with Glide primitives or LFB *writes* only (never reads), restoring Glide state after [I-m] | — |

---

## 4. Cost and quality summary (2 GHz Athlon XP, V5 6000, our stack)

| Technique | CPU | Card (VSA-100) | Quality vs a DX8 card | Fits Glide 3 + MesaFX? |
|---|---|---|---|---|
| advertise + "skip" (3.1) | ~0 | none | as today (no bump, no cube stages) | yes; stock exe starts |
| per-face projective cube maps (3.2) | 15-25 cyc/vertex, ~10 cyc/triangle, 0.5-2 k cyc per spanning triangle, ~1 µs per face switch | same fill; +5-20 % vertices; 6× face memory | ≈ non-seamless DX8 cube maps | yes (TMU q, `grTexSource` offsets) |
| per-draw palette DOT3 (3.3) | 8-15 µs per draw (6-12 ms per frame at 812 draws) plus the extra pass's T&L | one single-TMU alpha pass; 1.15 KB FIFO per draw; 0 extra texture memory (P_8 = 1 B/texel) | NV10-path-like: 16×16 codebook, 6-bit dot, L per draw | yes (palette RAM, 6666) |
| per-vertex z-correction (3.3) | ~20-30 cyc/vertex | none | fixes large-scale N·L falloff across a surface | yes (iterated colour, combiner shift) |
| combine SUBTRACT/ADD_SIGNED (3.4) | 0 | 0 | exact | yes |
| two-sided stencil, facing split (3.5a) | 15-25 cyc/triangle | 1× FIFO | exact | yes |
| two-sided stencil, cull-flip multipass (3.5b) | ~0 compute, 2× FIFO bytes (~0.7-1.4 µs per textured triangle in write-combined stores) | 2× setup | exact | yes |
| constant offset → Z bias (3.6) | saves ~3-6 % of frame (est.) | 0 | exact if the bias step is right | yes (`grDepthBiasLevel`) |
| DrawElements compaction (3.7) | +5-10 cyc/index, saves the loopback and duplicate T&L | 0 | exact | yes (Mesa core) |
| cross-pass T&L cache (3.7) | saves transform + cliptest on hits | 0 | exact | yes (Mesa core) |
| any swrast fallback (2.2) | ~0.1-0.2 s per 100 k-pixel pass | idle | exact but unusable | no |

---

## 5. Tests and Control Panel rows to add (following 2.7-2.8)

**New decision headers.** Each is pure C, with a `tests/native/*_pin.h` copy and a native test:

- **`fxdot3.h`**
  - The pattern classifier on a plain-struct mirror of the GL state.
  - The palette builder. Oracle: the swrast DOT3 formula (`swrast/s_texture.c:3191-3213`).
  - Every codebook entry × 10⁴ random L within 1/63; null normal → 0; 6666 packing.
  - The z-correction against exact per-vertex N·L, with error bounds for flat and bumped normals.
- **`fxcube.h`**
  - Face choice equals `choose_cube_face` (`swrast/s_texture.c:1780-1830`) for random and tied directions.
  - The projective (s', t', q) equals per-pixel GL sampling at random interior points.
  - The split pieces tile the triangle exactly and never cross a face.
  - The classifier finds DOOM 3's `_normalCubeMap` and `_ambient` (built with the formulas in
    `Image_init.cpp:429-448, 648-675`).
- **`fxstencil2.h`**
  - The per-face op/function/mask mapping, the cull mapping for every FrontFace × CullFace, and the
    `_FrontBit` facing rule.
- **`fxzbias.h`**
  - Units → bias level for 16- and 24-bit Z, once the step is measured. A slope factor that is not zero is never
    biased.

**New source tests, `tests/python/test_icd_{dot3,cubemap,stencil2,zbias}_source.py`.** Each checks:

- the pin equals the fork;
- one literal `getenv("RETROGL_…")` read in `fxSetupShadowReset`, and every extension enable guarded by it;
- off means the previous build call for call: the extension list and the fallback table are unchanged;
- `fx_check_IsInHardware` classifies, and the new cases never enter swrast silently;
- `fxsetup.h`'s combiner structs are initialised;
- the `rgl_log` lines are present.

**Bookkeeping:**

- Rows in `tests/README.md`.
- Control Panel rows in `scripts/3dfx/3dfxctl/ctl_logic.h` (pattern of `:384`), with `RETROGL_CAP:` /
  `RETROGL_DEFAULT:` markers (r10).
- Per-title setting from the DOOM 3 launcher; no global default.

---

## 6. Risks and open questions (detail)

1. **The Z-bias step in 32-bpp Z24 mode** (3.6) has to be measured on `.124` before the offset fast path can be
   trusted.
2. **Whether DOOM 3 honours `+set image_useNormalCompression 1`** when `execMachineSpec` runs (`Common.cpp:1410-1533`).
   If it does not, the cvar goes in a staged autoexec, never in `DoomConfig.cfg` (CLAUDE.md id Tech 4 rules).
3. **Share of draws taking the immediate-mode fallback** (`tnl/t_array_api.c:395-404`). One counter in a test
   build would size 3.7. The reading that shadow volumes take it rests on `__attrib_0_4` in the profile [I-m].
4. **Palette download cost on this bus** (1.15 KB via the HiNT bridge). The 100-200 MB/s write-combined figure is
   a design-note model [I-l]; time it with `FX_PROFILE` around `grTexDownloadTableExt`.
5. **Pointcast palettes.** h5 Glide broadcasts. A per-TMU palette (defining `GLIDE_POINTCAST_PALETTE`) would
   allow two paletted textures per draw. The source comment warns it "will not work on future hardware"
   (`h5/gtexdl.c:418-428`); whether the Napalm's per-TMU palette registers behave correctly is unverified [I-l].
6. **The DOOM 3 capability gate.** `requires.json` declares `gpu_feature_level: sm1.x` and says DX7 parts have
   "no path at all". Per the source, NV10 and ARB paths exist. An emulating ICD does not change what HWPROFILE
   reports, so a GAMESYNC deploy to `.124` still needs an override.
7. **Retail 1.3 versus GPL 1.3.1.** Retail matching on `RB_T_Shadow` and `RB_ARB_DrawInteraction` is inferred
   (Carmack's 4-and-2-line statement; dhewm3's restore) [F-m]. A disassembly check of retail `DOOM3.exe` for
   calls through the `qglActiveStencilFaceEXT` pointer would settle it.
