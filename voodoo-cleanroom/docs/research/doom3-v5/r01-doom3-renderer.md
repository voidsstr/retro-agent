# r01 - What DOOM 3 1.3's renderer needs from OpenGL, pass by pass (ARB and NV10 back ends), and the minimal emulation surface for our VSA-100 stack

Researcher key: `r01-doom3-renderer` - 2026-12-15 - research only (no repository edited except this file, nothing pushed, the fleet not contacted).

**Legend.** Every load-bearing statement carries a tag: **F** = fact, verified in source, in the retail binary, in a spec, or in a measurement. **I** = inference: reasoning or an estimate built from facts. Confidence: **H**igh, **M**edium, **L**ow. Example: `[F-H]` is a verified fact; `[I-M]` is an estimate I would act on but should measure first.

---

## 0. The conclusions that matter for implementation

1. **The retail 1.3 `DOOM3.exe` does NOT draw shadows the way the GPL source does.** I disassembled the staged binary. Its `RB_T_Shadow` takes one of two routes.
   - With `GL_EXT_stencil_two_side` (or `GL_ATI_separate_stencil`) and `r_useTwoSidedStencil 1`, it draws each shadow volume ONCE with culling off.
   - Without them, it draws each volume TWICE: depth-pass (`KEEP,KEEP,INCR_WRAP` / `DECR_WRAP`) when the view is outside the volume, depth-fail "Carmack's reverse" (`KEEP,INCR/DECR_WRAP,KEEP`) when the view is inside it.

   The GPL release replaced depth-fail with a 4-draw "patent-free work around". That path does not exist in the retail exe. The one-frame GL trace from `.124` confirms the retail behaviour: 254 depth-pass pairs plus 9 depth-fail pairs, and no 4-draw sequences. `[F-H]` (section 5).
2. **The ARB back end is 2 passes per light-surface interaction today. It would be 3 with DOT3 and cube maps.** The passes are: falloff into destination alpha, optionally `alpha *= DOT3(bump, normCube(L))`, then `rgb += diffuse x colour x lightProjection x dst-alpha`.
   - The ARB path has **no specular** at all.
   - It **ignores the bump and diffuse texture matrices**.
   - On vertex-coloured stages it **drops the light colour**.
   - With default settings it **would compute DOT3 on swizzled normal maps**: all of DOOM 3's normal maps are "RXGB", meaning X is stored in alpha and R is 0, unless `image_useNormalCompression 1`.

   So even a perfect DOT3 emulation does not make the stock ARB path faithful to ARB2. `[F-H]` (section 4).
3. **NV10 is the "full featured" 2-texture-unit model.** It does bump, specular, texture matrices and vertex colour x light colour in 5 passes. It switches DOOM 3 to 256-entry **palettized, un-swizzled normal maps** automatically. Structurally it fits the VSA-100: 2 TMUs, destination alpha, alpha-only writes, and DST_ALPHA blends. Only its per-pixel dot products (register combiners) have no VSA-100 equivalent. `[F-H]` for the code, `[I-M]` for the fit (section 7).
4. **Measured frame (demo1, frame ~300, 640x480, our ICD 0.1.92):**
   - 2,508 `glDrawElements` and 128,259 triangles.
   - Interactions: 1,624 draws / 65,408 tris (812 pairs x 2 passes).
   - Shadow volumes: 526 draws / 40,026 tris (263 volumes x 2).
   - Depth pre-pass: 238 draws / 19,189 tris.
   - 28 lights, 6 of them shadow-casting.
   - 3 full-screen overbright passes (overBright ~ 4.3).
   - 1,438 of the 1,624 interaction draws have fewer than 50 triangles.

   `[F-H]` (from the `r_logFile` trace in `evidence/perf_1215/doom3/gllog/renderlog_1.txt`; I re-tallied it).
5. **The biggest "free" wins are in how our ICD consumes DOOM 3's draw pattern, not in new GPU features.** All `[F-H]` for the mechanism, `[I-M]` for the size.
   - **Sparse indices.** Every interaction draw indexes a culled subset (`lightTris`) of the surface's whole vertex array. Mesa 6.2.2 transforms, clip-tests, texgens and *emits* every vertex from 0 to max_index. It falls back to per-index immediate-mode loopback when max_index >= count or max_index >= 3000.
   - **Polygon offset.** Every shadow volume is drawn with `glPolygonOffset(0, +1)`. That forces Mesa's per-triangle offset path (2.3 % of CPU) instead of a constant depth bias.
   - **Culling.** Culling happens in Glide's software setup, so each one-sided shadow volume is fully processed twice.
   - **Texture priority.** `com_purgeAll 1` is set automatically below 512 MB of RAM (`neo/framework/Common.cpp#L1503-L1510`). With it, every `idImage::Bind` also calls `glPrioritizeTextures` (`ID/Image_load.cpp#L1779-L1782`): 2,799 calls per frame. Each one dirties Mesa's texture state (see r14).
6. **Without cube maps, DOOM 3 re-reads all 6 face TGAs of a cube map every time it binds one.** In the retail exe, `GenerateCubeImage` returns before creating a texture, and `Bind()` retries the load whenever `texnum == -1`. Cube maps are used for reflections (glass, goggles, the item highlight shells, blood pools) and skies. `env/bland`, the most-referenced map, is 6 x 196 KB of deflated TGA. The traced frame had no cube binds, so how often this happens is unmeasured. `[F-H]` for the mechanism, `[I-L]` for the cost per frame.
7. **The minimal surface for correct bump-mapped ARB lighting is narrow.** Details in section 10.
   - Advertise `GL_ARB_texture_cube_map` and `GL_ARB_texture_env_dot3`, gated per application. The stock exe then starts without the 2-byte patch.
   - Accept cube textures without falling back to Mesa's software rasterizer. Today any non-1D/2D unit falls back (`fxdd.c:2130-2134`).
   - Recognize the normalization-cube DOT3 pattern and implement it with a **palette lookup on paletted normal maps** (`image_useNormalCompression 1`). This needs no extra pass. It is exact for ambient lights and approximate for point lights. The cube itself is never sampled.
   - Implement the other cube-map stages (reflections, skies) **exactly**, by splitting triangles at cube-face boundaries and texturing each piece projectively with q = |major axis|.

   `[I-M]`.

---

## 1. Sources, method and pinned revisions

| source | revision / identity |
|---|---|
| id Software GPL source | `github.com/id-Software/DOOM-3` @ `a9c49da5afb18201d31e3f0a429a037e56ce2b9a` (2012-01-31). Permalink base used below: `ID/<file>#Lx-Ly` = `https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/<file>#Lx-Ly` |
| dhewm3 | `github.com/dhewm/dhewm3` @ `505c5c85303b5db3e4a6290550c7dc239c169b6c` (2026-11-09). It keeps **only** `draw_arb2.cpp` and `draw_common.cpp`. The ARB, NV10, NV20 and R200 back ends were removed, so it cannot be the base for an ARB/NV10 study `[F-H]`. |
| retail exe | `/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe`, 5,832,704 B, md5 `7cd77c22b38c223ef1047083e374875a`, `version.inf` ExtVersion=1.3, banner `DOOM 1.3.1302 win-x86 May 12 2005`. Read-only disassembly with capstone. qgl function-pointer slots were mapped by scanning `mov reg,[IAT]; mov [slot],reg`. Extension-pointer slots were found by xref of `push "glActiveStencilFaceEXT"`. The glConfig layout was verified against the GPL `glconfig_t` (`RenderSystem.h`): the flag bytes at `0x138b410`... match the GPL order. Analysis scripts were in the session scratchpad and are not durable. |
| our ICD | MesaFX 6.2.2 fork, 0.1.92, `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl` @ `a82c7e1` (paths below: `MESA/` = `.../src/mesa/`) |
| our Glide | h5 Glide 3, `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide` @ `e767d89` (`GLIDE/` = `.../glide3x/h5/glide3/src/`) |
| measurements | `EVID` = `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3/`: `README.md`, `prof_doom3v5_640.report.txt`, `v5_cfg5_gfxinfo/d3v5_640/doom3v5-retrogl_640x480_32_cfg5.log` (demo1 = 2148 frames), `gllog/renderlog_1.txt` (one frame, r14) |
| specs | Khronos: `EXT_stencil_two_side`, `ARB_texture_env_dot3`, `ARB_texture_cube_map` (URLs in section 15) |

---

## 2. Capability detection: every flag, who reads it, what it means for us

`R_CheckExtension` is a plain `strstr` on `GL_EXTENSIONS`. Substrings therefore match: `"GL_EXT_texture_lod"` is satisfied by our `GL_EXT_texture_lod_bias`, and `"EXT_depth_bounds_test"` has no `GL_` prefix. `[F-H]` `ID/RenderSystem_init.cpp#L318-L327`.

The hard minimum is `multitexture && texture_env_combine && cube_map && env_dot3`, otherwise `common->Error(#str_06780)`. `[F-H]` `ID/RenderSystem_init.cpp#L526-L530`. In the retail exe this check sits at VA `0x4aac43-0x4aac5f`. The 2-byte patch at file offset `0xaac51` (`cmp byte [0x138b417]` becomes `jmp 0x4aac88`) skips the cube and DOT3 bytes `[F-H]`, which matches `EVID/README.md`.

| glConfig flag (retail byte) | extension string | read by | our ICD today (gfxinfo log) | effect |
|---|---|---|---|---|
| multitextureAvailable (`0x138b410`) | GL_ARB_multitexture (>=2 units) | everything; `maxTextureUnits`, capped at 8 | yes, 2 units | 2-unit ARB interaction `[F-H]` |
| textureEnvCombineAvailable (`+5`) | GL_ARB_texture_env_combine | min-set; combine used for DOT3, SVC_INVERSE_MODULATE, stage-colour constant (`draw_common.cpp#L894-L929`) | yes | `[F-H]` |
| cubeMapAvailable (`+7`) | GL_ARB_texture_cube_map | min-set; `draw_arb.cpp#L154` (DOT3 pass); `GenerateCubeImage` early return `Image_load.cpp#L889-L891`; `RB_SetDefaultGLState` | **no** (bypassed) | no DOT3 pass; cube stages unbound; **per-bind reload** (section 8) `[F-H]` |
| envDot3Available (`+8`) | GL_ARB_texture_env_dot3 | min-set; `draw_arb.cpp#L154` | **no** (bypassed) | no bump `[F-H]` |
| textureEnvAddAvailable | GL_ARB_texture_env_add | **never read** | yes | none `[F-H]` (grep: only the assignment at `RenderSystem_init.cpp#L365`) |
| textureNonPowerOfTwoAvailable | GL_ARB_texture_non_power_of_two | **never read**; all images are `MakePowerOfTwo` (`Image_load.cpp#L540-L541`) | no | none `[F-H]` |
| textureCompressionAvailable | GL_ARB_texture_compression **and** GL_EXT_texture_compression_s3tc | `SelectInternalFormat`, precompressed DDS loading (`Image_load.cpp#L1336-L1420`) | yes (stored as DXTn/FXT1) | DXT1/3/5 and RXGB DDS from `pak001.pk4/dds/` `[F-H]` |
| anisotropicAvailable | GL_EXT_texture_filter_anisotropic | `SetImageFilterAndRepeat` | no | none (VSA-100 has no aniso) `[F-H]` |
| textureLODBiasAvailable | GL 1.4 **or** "GL_EXT_texture_lod" substring | per-texture `glTexParameterf(GL_TEXTURE_LOD_BIAS_EXT, image_lodbias)` | yes (via substring) | Mesa stores it (`MESA/main/texstate.c:1517-1524`); whether the fx driver applies a per-object bias is unverified `[F-H]/[I-L]` |
| sharedTexturePaletteAvailable | GL_EXT_shared_texture_palette | `SetNormalPalette` at init (`Image_init.cpp#L1300-L1394`); paletted normal maps when `image_useNormalCompression 1` | yes | enables the palette approach in section 10 `[F-H]` |
| texture3DAvailable | GL_EXT_texture3D | only `glDisable(GL_TEXTURE_3D)` in default state | yes | none `[F-H]` |
| tr.stencilIncr/Decr (`0x138b060/64`) | GL_EXT_stencil_wrap | shadows | yes, giving `0x8507/0x8508` | wrap ops (exact reordering, section 5) `[F-H]` |
| registerCombinersAvailable (`+6`) | GL_NV_register_combiners | `R_NV10_Init`, `R_NV20_Init` | no | the NV10 path needs this `[F-H]` |
| twoSidedStencilAvailable (`+0xe`) / atiTwoSidedStencilAvailable (`+0x12`) | GL_EXT_stencil_two_side / GL_ATI_separate_stencil | **retail** `RB_T_Shadow` (VA `0x4bd495-0x4bd6be`) | no | 1 draw per volume vs 2 `[F-H]` |
| ARBVertexBufferObjectAvailable (`+0xb`) | GL_ARB_vertex_buffer_object | `idVertexCache::Init` | yes | "using ARB_vertex_buffer_object memory" `[F-H]` |
| ARBVertexProgramAvailable (`+0xc`) | GL_ARB_vertex_program | NV20/R200/ARB2 init, the shadow VP | no (`MESA_FX_ALLOW_VP` only) | **useless on ARB/NV10**: `backEndRendererHasVertexPrograms` is false there (`RenderSystem.cpp#L582-L604`) `[F-H]` |
| ARBFragmentProgramAvailable (`+0xd`) | GL_ARB_fragment_program | ARB2 init | no | not emulable per pixel `[I-H]` |
| atiFragmentShaderAvailable (`+0x11`) | GL_ATI_fragment_shader / _text_ | R200 init (needs VP + VBO) | no | `[F-H]` |
| depthBoundsTestAvailable (`+0x10`) | "EXT_depth_bounds_test" | `RB_T_Shadow`, `RB_StencilShadowPass` | no | fill optimisation only; VSA-100 cannot test stored depth `[F-H]/[I-H]` |

**Back-end choice.** `r_renderer "best"` prefers ARB2 > R200 > NV20 > NV10 > ARB (`ID/RenderSystem.cpp#L565-L580`). `backEndRendererMaxLight` is 1.0 for every path except ARB2 (999), which causes the overbright "light scale" passes (`#L582-L604`). `[F-H]`.

**Machine spec.** `GetCardCaps` sets `oldCard` for ARB/R200/NV10/NV20 and `nv10or20` for NV10/NV20 (`ID/RenderSystem_init.cpp#L2320-L2323`). `execMachineSpec` then makes these changes (`neo/framework/Common.cpp#L1471-L1533`):
- On an oldCard: `g_decals 0`, `g_projectileLights 0`, `g_doubleVision 0`, `g_muzzleFlash 0`.
- On nv10or20: **`image_useNormalCompression 1`**, i.e. paletted normals.
- Below 512 MB of RAM: **`com_purgeAll 1`** and `r_forceLoadImages 1`.
- Below 128 MB of video RAM: down-sizing.

`[F-H]`.

**Pixel format requested:** 32-bit colour, **8-bit destination alpha**, 24-bit Z, 8-bit stencil (`neo/sys/win32/win_glimp.cpp#L368-L388`). Our ICD gives hardware destination alpha only at 32 bpp (`MESA/drivers/glide/fxapi.c:704,744-748`). It gives hardware stencil only with 24-bit depth (`fxapi.c:750`). **DOOM 3 therefore has to run at 32 bpp on our stack.** `[F-H]`.

---

## 3. The frame, pass by pass (the ARB back end as it runs on `.124`)

`RB_STD_DrawView` (`ID/draw_common.cpp#L1666-L1725`), with the measured counts from `EVID/gllog/renderlog_1.txt`:

1. **Begin view** (`ID/tr_render.cpp#L555-L593`). The projection uses an infinite far plane: `P[10]=-0.999`, `P[14]=-2*znear`, `P[11]=-1` (`ID/tr_main.cpp#L946-L957`). It clears Z and stencil to 128 (`#L579-L583`) and enables `GL_DEPTH_TEST`. Our stack does this with a hardware fastfill. `[F-H]`
2. **Depth pre-pass** (`RB_STD_FillDepthBuffer`, `draw_common.cpp#L521-L562`; `RB_T_FillDepthBuffer` `#L350-L511`).
   - Every opaque surface is drawn with depth LEQUAL ("LESS" maps to `GL_LEQUAL`, `tr_backend.cpp#L257-L265`), depth write on, **colour write on (black, alpha 1)**, and stencil test ALWAYS.
   - The `_white` texture is bound, so texture coordinates are emitted for nothing.
   - Perforated surfaces use alpha test GREATER on their alpha-tested stages. Subviews down-modulate with DST_COLOR. Decals use polygon offset (0, -600).
   - Measured: 238 draws, 19,189 triangles. `[F-H]`
3. **Per light** (`RB_RenderViewLight`, `draw_arb.cpp#L467-L514`). Fog and blend lights are skipped here.
   - If the light casts shadows: `glScissor(light)` plus `glClear(GL_STENCIL_BUFFER_BIT)`, a hardware stencil fastfill (`MESA/drivers/glide/fxdd.c:195-212,362-372`). Otherwise `glStencilFunc(ALWAYS,128,255)`.
   - Then `depthFunc = EQUAL`, followed by: shadows (global), interactions (local, i.e. noSelfShadow), shadows (local), interactions (global).
   - Translucent interactions use stencil ALWAYS and depth LEQUAL.
   - Measured: 28 lights, 6 stencil shadow passes, 812 interactions. `[F-H]`
4. **Light scale (overbright)** (`draw_common.cpp#L1598-L1656`). Full-screen immediate-mode quads with blend `(DST_COLOR, SRC_COLOR)` repeat until `overBright` is reached. Measured: **3 quads** with colour 1, 1, 0.54, so overBright ~ 4.3. All lighting in that frame was accumulated at ~1/4.3 intensity in 8 bits before being scaled up: a **precision (banding) cost of the non-ARB2 paths**. The GPU cost is trivial (3 x 0.3 Mpix). `[F-H]` for the trace, `[I-M]` for the banding.
5. **Shader (ambient) passes** (`RB_STD_DrawShaderPasses` `#L972-L1034`, `RB_STD_T_RenderShaderPasses` `#L692-L963`). These are the non-lighting stages in sort order.
   - Vertex-colour stages use COMBINE; a stage colour is applied through unit 1 with `_white` and `COMBINE(PREVIOUS x CONSTANT)`.
   - Texgens: screen, reflect-cube, skybox-cube, diffuse-cube (`RB_PrepareStageTexturing` `#L80-L246`).
   - **New-style (vertex/fragment-program) stages are skipped on non-ARB2 paths** (`#L788-L791`), and so is the `_currentRender` copy (`#L990-L994`). Heat haze and other post-process effects therefore draw without an updated copy.
   - Measured: 120 draws. `[F-H]`
6. **Fog and blend lights** (`#L1532-L1586`, `RB_FogPass` `#L1414-L1524`, `RB_BlendLight` `#L1292-L1365`). Two TMUs with object-plane texgen. `[F-H]`
7. **Post-process surfaces**, then GUI views. Immediate mode appears only in the light-scale quads (3 `glBegin` per frame). `[F-H]`

---

## 4. One ARB interaction: the exact GL call sequence

`RB_CreateSingleDrawInteractions` (`ID/tr_render.cpp#L689-L842`) decomposes each (surface, light stage) into `drawInteraction_t`s. On our box, with 2 units, each one goes to `RB_ARB_DrawInteraction` (`ID/draw_arb.cpp#L80-L265`). The sequence below comes from the source. The parts that ran are **identical in the measured trace** (`renderlog_1.txt` lines 1851-1902). `[F-H]`

```
// per surface (tr_render.cpp:705-727): glLoadMatrixf(modelview) if space changed; glScissor(surf rect)
// if changed; weapon depth hack = glDepthRange(0,0.5) + projection P[14]*0.25
glVertexPointer(3, GL_FLOAT, 60, ac->xyz)          // idDrawVert stride 60; a VBO offset on our ICD
GL_SelectTexture(0)                                   // glActiveTextureARB/glClientActiveTextureARB if changed
glTexCoordPointer(2, GL_FLOAT, 60, &ac->st)

// PASS 1 - light falloff -> framebuffer ALPHA            (draw_arb.cpp:100-138)
GL_State(COLORMASK|DEPTHMASK|EQUAL)  ->  glDepthFunc(EQUAL) glDepthMask(F) glColorMask(F,F,F,T) [blend ONE,ZERO]
glColor3f(1,1,1)
glDisableClientState(GL_TEXTURE_COORD_ARRAY)
glEnable(GL_TEXTURE_GEN_S); glTexGenfv(GL_S, GL_OBJECT_PLANE, lightProject[3]); glTexCoord2f(0, 0.5)
glEnable(GL_TEXTURE_GEN_T); glTexGenfv(GL_T, GL_OBJECT_PLANE, {0,0,0,0.5})   // NO_MIXED_TEXGEN: constant
glEnable(GL_TEXTURE_GEN_Q); glTexGenfv(GL_Q, GL_OBJECT_PLANE, {0,0,0,1})     // constant
falloffImage->Bind()      -> glBindTexture(GL_TEXTURE_2D,n) [+ glPrioritizeTextures if com_purgeAll]
glDrawElements(GL_TRIANGLES, n, GL_UNSIGNED_INT, lightTris->indexes)
glDisable(GL_TEXTURE_GEN_S/T/Q)

// PASS 2 - only if envDot3Available && cubeMapAvailable   (draw_arb.cpp:153-199; retail VA 0x4ba10f)
GL_State(SRC=DST_ALPHA|DST=ZERO|COLORMASK|DEPTHMASK|EQUAL)   // retail: 'or ecx,0xf07'
unit 0: glEnableClientState(TEXCOORD) (st); bumpImage->Bind()
unit 1: (ambientLight ? ambientNormalMap : normalCubeMapImage)->Bind()   // glEnable(GL_TEXTURE_CUBE_MAP_EXT)
        glEnableClientState(TEXCOORD); glTexCoordPointer(3, GL_FLOAT, 12, lightingCache->localLightVector)
        glTexEnvi(ENV_MODE, GL_COMBINE_ARB); COMBINE_RGB = GL_DOT3_RGBA_ARB;
        SOURCE0_RGB = GL_TEXTURE; SOURCE1_RGB = GL_PREVIOUS_ARB; OPERAND0/1 = SRC_COLOR; RGB_SCALE 1; ALPHA_SCALE 1
glDrawElements(...)
unit 1: GL_TexEnv(MODULATE); BindNull(); glDisableClientState(TEXCOORD); select unit 0

// PASS 3 - rgb += diffuse x colour x lightProjection(s/q,t/q) x dstAlpha   (draw_arb.cpp:207-262)
GL_State(SRC=DST_ALPHA|DST=ONE|ALPHAMASK|DEPTHMASK|EQUAL) -> glBlendFunc(DST_ALPHA,ONE) glColorMask(T,T,T,F)
unit 0: SVC_IGNORE: glColor4fv(diffuseColor)    // = stage colour x light colour x lightScale, clamped
        else glColorPointer(4,GL_UNSIGNED_BYTE,60,ac->color)+enable; INVERSE: COMBINE MODULATE(TEX,1-PRIMARY)
        glEnableClientState(TEXCOORD) (st); diffuseImage->Bind()
unit 1: glDisableClientState(TEXCOORD); glEnable(TEXGEN S,T,Q); glTexGenfv(S/T/Q, OBJECT_PLANE, lightProject[0/1/2])
        lightImage->Bind()                              // env MODULATE; projective texgen -> per-TMU q
glDrawElements(...)
unit 1: glDisable(TEXGEN S/T/Q); BindNull();  unit 0: (vertex colour) glDisableClientState(COLOR); GL_TexEnv(MODULATE)
```

| pass | TMU0 | TMU1 | vertex streams the ICD reads | blend | writes | depth / stencil | runs |
|---|---|---|---|---|---|---|---|
| P1 falloff | falloff image, 3-plane object texgen (2 planes constant) | - | xyz (12 B) | ONE, ZERO | **A only** | EQUAL no-write / GEQUAL 128 | always |
| P2 bump | bump map (st) | **cube**: normCube 32x32/face (or ambient const cube), 3-float texcoord, **DOT3_RGBA** | xyz, st (8 B), light vector (12 B) | DST_ALPHA, ZERO | **A only** | same | only with DOT3 **and** cube |
| P3 diffuse | diffuse (st) x colour or vertex colour | light projection, projective STQ texgen | xyz, st, (colour 4 B) | DST_ALPHA, ONE | **RGB only** | same | always |

**What the ARB path gets wrong or omits relative to ARB2**, all straight from the code `[F-H]`:
- **No specular.** The specular image is never bound. `R_SpecularTexGen` is skipped for `BE_ARB` (`tr_light.cpp#L693-L700`).
- **Bump and diffuse texture matrices are ignored.** See the "FIXME: does this not get the texture matrix?" and "FIXME: matrix work!" comments (`draw_arb.cpp#L164,L233`).
- **Vertex-coloured stages lose the light colour and intensity.** `diffuseColor` is not applied when a colour array is used ("FIXME: does this not get diffuseColor blended in?", `#L217`).
- **Normal-map swizzle.** Every `TD_BUMP` image gets red and alpha swapped "for rxgb support ... even on tga normal maps so we only have to use one fragment program" unless `image_useNormalCompression == 1` (`Image_load.cpp#L648-L658`). The shipped DDS normal maps are fourCC **`RXGB`**: I checked `pak001.pk4/dds/textures/base_door/airdoorfrm_local.dds`. The offline compressor writes "RXGB +red 0.0" (`Image_load.cpp#L1111`). ARB2 un-swizzles with `MOV localNormal.x, localNormal.a` (`pak000.pk4/glprogs/interaction.vfp`). The ARB DOT3 reads RGB (`draw_arb.cpp#L181-L185`), where X = 2*0 - 1 = **-1**. `R_FlatNormalImage` and `R_AmbientNormalImage` swizzle the same way (`Image_init.cpp#L412-L447`). **A DOT3 emulation must read X from alpha, or the game must run with `image_useNormalCompression 1`.**
- **Overbright precision loss** (section 3, item 4).

**Three-texture variant** (`maxTextureUnits >= 3 && r_useTripleTextureARB`, `draw_arb.cpp#L280-L457`). Pass 1 writes the DOT3 into alpha with `(ONE, ZERO)`. Pass 2 draws diffuse x projection x falloff with 3 TMUs. That is 2 passes, but it needs 3 TMUs. It is **not available** to us, and faking a third unit cannot work, because the blend slot is already taken by the dst-alpha accumulation. `[F-H]/[I-H]`

---

## 5. One shadow volume: the exact GL call sequence (retail 1.3, verified)

**Setup per light, per chain** (`RB_StencilShadowPass`, `ID/draw_common.cpp#L1176-L1231`; measured trace lines 3577-3604) `[F-H]`:

```
BindNull() -> glDisable(GL_TEXTURE_2D); glDisableClientState(GL_TEXTURE_COORD_ARRAY)
GL_State(DEPTHMASK|COLORMASK|ALPHAMASK|LESS) -> glDepthFunc(GL_LEQUAL) glColorMask(F,F,F,F) blend(ONE,ZERO)
glPolygonOffset(r_shadowPolygonFactor=0, -r_shadowPolygonOffset = +1); glEnable(GL_POLYGON_OFFSET_FILL)   // trace: "glPolygonOffset 0 1"
glStencilFunc(GL_ALWAYS, 1, 255)
[glEnable(GL_DEPTH_BOUNDS_TEST_EXT)]                  // only if EXT_depth_bounds_test
for each shadow surface: glLoadMatrixf / glScissor if changed, then RB_T_Shadow:
    glVertexPointer(4, GL_FLOAT, 16, shadowCache)      // homogeneous xyzw; w=0 = extruded
    [glDepthBoundsEXT(zmin, zmax)]
    numIndexes = all | noCaps | noFrontCaps;  external = view not inside the shadow projection
    -- retail with EXT_stencil_two_side && r_useTwoSidedStencil (VA 0x4bd495..0x4bd5a7):
       glActiveStencilFaceEXT(GL_BACK);  glStencilOp(KEEP,KEEP,INCR_WRAP) [external] | (KEEP,DECR_WRAP,KEEP) [inside]
       glActiveStencilFaceEXT(GL_FRONT); glStencilOp(KEEP,KEEP,DECR_WRAP) [external] | (KEEP,INCR_WRAP,KEEP) [inside]
       glEnable(GL_STENCIL_TEST_TWO_SIDE_EXT); GL_Cull(TWO_SIDED)=glDisable(GL_CULL_FACE)
       glDrawElements(GL_TRIANGLES, numIndexes, GL_UNSIGNED_INT, indexes)          // ONE draw
       GL_Cull(FRONT_SIDED); glDisable(GL_STENCIL_TEST_TWO_SIDE_EXT)               // (mirror views swap the faces)
    -- retail with GL_ATI_separate_stencil: glStencilOpSeparateATI(GL_FRONT|GL_BACK, ...) x2, cull off, ONE draw
    -- retail fallback = WHAT RUNS ON OUR ICD TODAY (VA 0x4bd6bf..0x4bd739):
       glStencilOp(KEEP,KEEP,INCR_WRAP) | (KEEP,DECR_WRAP,KEEP);  glCullFace(GL_FRONT); glDrawElements(...)
       glStencilOp(KEEP,KEEP,DECR_WRAP) | (KEEP,INCR_WRAP,KEEP);  glCullFace(GL_BACK);  glDrawElements(...)
GL_Cull(FRONT); glDisable(GL_POLYGON_OFFSET_FILL); glEnableClientState(GL_TEXTURE_COORD_ARRAY)
glStencilFunc(GL_GEQUAL, 128, 255); glStencilOp(KEEP,KEEP,KEEP)          // lit pixels = stencil <= 128
```

**Evidence for "retail != GPL".**
1. The GPL `RB_T_Shadow` does, for an inside volume, `(KEEP, DECR, DECR)` front plus `(KEEP, INCR, INCR)` back as a "preload", then the depth-pass pair: **4 draws** (`ID/draw_common.cpp#L1145-L1167`). id's README says the GPL release "does not include ... the 'depth fail' method ... 'Carmack's Reverse'" (`DOOM-3/README.txt#L54-L59`).
2. The retail disassembly shows only the 1-draw two-sided route and the 2-draw route. In the 2-draw route the ops are `(KEEP, decr, KEEP)`/`(KEEP, incr, KEEP)` when inside and `(KEEP, KEEP, incr)`/`(KEEP, KEEP, decr)` when outside. `[0x138b060]` is `stencilIncr`, set to `0x8507` at VA `0x4aa708`, and `[0x138b064]` is `stencilDecr`, set to `0x8508`.
3. The **measured trace** has 254 x `(KEEP,KEEP,0x8507)` + 254 x `(KEEP,KEEP,0x8508)` + 9 x `(KEEP,0x8507,KEEP)` + 9 x `(KEEP,0x8508,KEEP)`, and no preload triples.
4. dhewm3 restored the same depth-fail code under `r_useCarmacksReverse` after the patent expired (`dhewm3 draw_common.cpp#L1386-L1460`, citing US6384822B1).

`[F-H]`.

**Shadow geometry** `[F-H]`:
- **Static world shadows** are precomputed by dmap ("`_prelight_`" models). They have finite vertices clipped to the light frustum and separate cap index ranges (`tr_light.cpp#L1011-L1045`, `tr_stencilshadow.cpp#L1217-L1395`).
- **Dynamic shadows use "turbo" shadows**, built on the CPU per light per frame (`tr_turboshadow.cpp#L187-L340`). Each used vertex is emitted twice: `(v, 1)` and `(v - lightOrigin, 0)` (`idlib/math/Simd_Generic.cpp` `CreateShadowCache`). Index lists are sil-quads plus caps (`SHADOW_CAP_INFINITE`).
- Models wider than 3000 units use the static path (`Interaction.cpp#L838-L846`).

**Correction to `EVID/README.md`.** The README says extruded vertices "sit at infinity (w=0), outside any finite guard band". With DOOM 3's projection, a w=0 vertex maps to clip space `(P0*xe, P5*ye, -0.999*ze, -ze)`. When the extrusion points away from the viewer (ze < 0), clip w > 0 and the vertex lands on a **finite vanishing point** at NDC z = 0.999. Only extrusions toward or behind the viewer, or almost parallel to the view plane, need near/side clipping. A guard band can therefore remove much of the side-plane clipping of shadow volumes. `[F-H]` for the math (`tr_main.cpp#L946-L957`), `[I-M]` for how often it applies.

**Emulating two-sided stencil exactly on the VSA-100.** Glide has one stencil-op set (`grStencilOpExt`). Our ICD culls through `grCullMode` (`MESA/drivers/glide/fxsetup.c:2536-2581`), i.e. inside Glide's software triangle setup. Today each volume is therefore transformed, clipped, emitted and submitted twice, and Glide discards half the triangles each time.

Emulation: in one traversal, classify triangles by facing (the signed area, which is computed anyway), keep two buckets, and issue bucket A with front ops and bucket B with back ops. That costs 2 state changes per draw.

**Reordering is exact**, because DOOM 3 uses wrap ops (addition modulo 256 commutes) and depth writes are off. Mesa core already tracks all per-face state (`MESA/main/stencil.c:248-279`, `enable.c:948-954`). `[F-H]` for the state, `[I-H]` for exactness.

---

## 6. Where the vertices come from, and how they reach our ICD

- **Formats** `[F-H]`: `idDrawVert` is 60 B (xyz, st, normal, 2 tangents, rgba8; `idlib/geometry/DrawVert.h#L40-L46`). `shadowCache_t` is 16 B (xyzw). `lightingCache_t` is 12 B: the tangent-space light vector, "for cards without vertex programs" (`Model.h#L74-L81`). Specular texcoords are 16 B per vertex (NV10 only). Indices are **32-bit** `GL_UNSIGNED_INT` (`Model.h#L49-L52`). Every draw is `glDrawElements(GL_TRIANGLES)` (`tr_render.cpp#L78-L137`).
- **Vertex cache.** With VBO, static caches use `glBufferDataARB(STATIC)`. Per-frame data (skinned models, GUIs, deforms, turbo shadows) uses `glBufferSubDataARB` into two 2 MB stream buffers (`VertexCache.cpp#L153-L195,L227-L300,L370-L430`). Index VBOs only with `r_useIndexBuffers 1`; the default 0 is archived. `[F-H]`
- **CPU work DOOM 3 does itself on the ARB/NV10 paths** `[F-H]`:
  - **Skinning once per frame** per animated instance; the skinned copy is reused for shadows and drawing (DOOM 3 BFG tech note, section 3).
  - Tangents for deformed surfaces (`R_DeriveTangents`).
  - **Turbo shadow construction** per light per dynamic model per frame.
  - **The lighting cache** (`CreateTextureSpaceLightVectors`) per light-surface when it has been purged, whenever there are no vertex programs. **It is computed even though the DOT3 pass is skipped on our box** (`tr_light.cpp#L75-L131`, `Interaction.cpp#L1132-L1143`).
  - Skybox texgen (`tr_light.cpp#L193-L211`).
  - On an Athlon XP DOOM 3 selects `idSIMD_SSE` ("MMX & SSE", `idlib/math/Simd.cpp#L63-L95`; the log line "game using MMX & SSE for SIMD processing").
  - The engine is single-threaded (BFG note, section 1).
  - In a timedemo the game DLL does not run: demos replay renderer commands. That is why the profile shows no `gamex86.dll`. `[I-M]`
- **The draw pattern that hurts Mesa 6.2.2** `[F-H]`:
  - `R_CreateLightTris` makes the light surface "reference the verts of the ambient surface" (`Interaction.cpp#L315-L317`), with indices limited to the triangles facing and inside the light.
  - Mesa's `_tnl_DrawElements` scans the indices for `max_elt`. Then either:
    - it binds and processes **vertices 0..max_elt**: `_tnl_vb_bind_arrays(ctx, 0, max_index)`, and the render stage calls `BuildVertices(ctx, 0, VB->Count)` (`MESA/tnl/t_array_api.c:356-404`, `t_array_import.c:243-251`, `t_vb_render.c:296`); or
    - when `max_elt >= count` or `max_elt >= MAX_ARRAY_LOCK_SIZE` (= **3000**, `MESA/main/config.h:142`), it falls back to `glBegin` + one `glArrayElement` **per index**, which transforms one vertex per index reference (`t_array_api.c:62-77`).
  - Either way, small culled index subsets of large surfaces pay for the whole range or for no vertex sharing. The `ae_loopback`/`wrap_upgrade` entries in the profile (~3 %) are that fallback.
- **The profile mapped to these mechanisms** (`EVID/prof_doom3v5_640.report.txt`, profiled run 12.5 fps, about 80 ms per frame):

  | where | share | ~ms/frame |
  |---|---|---|
  | ICD total | 42.7 % | 34.2 |
  | clipping | ~8 % | 6.4 |
  | transform | 4.7 % | 3.8 (points4 = shadow volumes 1.5 %) |
  | emit | 5.5 % | 4.4 (`emit_wg`, untextured, which is mostly shadow volumes: 2.8 %) |
  | per-triangle offset | 2.3 % | 1.8 |
  | loopback | ~3 % | 2.4 |
  | texgen | 1 % | 0.8 |
  | Glide | 15.7 % | 12.6 (trisetup 5.4, LFB reads 1.5) |
  | DOOM3.exe | 29.3 % | 23.4 |
  | ntdll + kernel32 | 11.5 % | 9.2 |

  `[F-H]` for the shares. The ms column assumes the sampled time is frame time `[I-M]`.
- **All-in cost per triangle.** ICD plus Glide is ~46.8 ms for 128,259 triangles and 2,508 draws, about **0.36 us (~730 cycles) per triangle including per-draw overhead**. `[I-M]` My estimate of the split is ~3-6 us per draw (state validation, array binding, texture revalidation; r14 found `glPrioritizeTextures`/`glTexGenfv` raising `_NEW_TEXTURE`), i.e. 7.5-15 ms per frame, leaving ~0.25-0.30 us per triangle. `[I-L]`

---

## 7. NV10: how a 2-TMU GeForce2 does it (the model for us)

Carmack, 2003-01-29: "NV10 (full featured, five rendering passes, no vertex programs)". The ARB path is "minimum extensions, no specular highlights, no vertex programs" (quoted in Fabien Sanglard's DOOM 3 notes). `[F-M]` (secondary copy of the .plan). The code `ID/draw_nv10.cpp#L55-L537` agrees `[F-H]`:

| pass | TMU0 | TMU1 | combiner math (NV) | blend / writes | VSA-100 natively? |
|---|---|---|---|---|---|
| P1 falloff | falloff (texgen S, T const) | - | G = TEX0.a | ONE,ZERO / A | **yes** |
| P2 bump.L | bump (st) | normCube (light vector 3f) | `SPARE0 = expand(T1).expand(T0)`; G = SPARE0.b | DST_ALPHA,ZERO / A | **no** (cross-channel dot) |
| P3 diffuse (per light stage) | diffuse x primary (vc / 1 / 1-vc) | lightProj (STQ) x CONST1 (light x stage colour x lightScale) | `A*B` | DST_ALPHA,ONE / RGB | **yes**: 2 TMUs, constant colour, inverted iterated colour |
| P4 specular | bump | normCube (half-angle, 4f from `R_SpecularTexGen`) | `p = 2(N.H)-1`; `a = 2*max(p,0)^2-1` | DST_ALPHA,SRC_ALPHA / A | **no** (dot) |
| P5 specular colour (per light stage) | specular x primary | lightProj x CONST1 | `A*B` | DST_ALPHA,ONE / RGB | **yes** |
| ambient lights | bump | falloff | `dot(CONST0=ambientLightVector, T0)` x falloff -> A | ONE,ZERO / A | constant vector: palette-exact |

What NV10 handles that ARB does not `[F-H]`:
- Texture matrices on every stage (`RB_BindStageTexture`, `tr_render.cpp#L410-L444`).
- Vertex colour x light colour.
- Specular.
- **Automatic `image_useNormalCompression 1`**: palettized, **un-swizzled** normal maps built from DOOM 3's own 16 x 16 X/Y normal palette (`Image_init.cpp#L1300-L1394`, `Image_load.cpp#L113-L175`). It is the normal-map precision DOOM 3 shipped on GeForce 1-4.

**Inference `[I-M]`:** NV10's decomposition fits the VSA-100 except for P2 and P4. Their only per-pixel need is f(N) for a per-batch vector, which is exactly what a 256-entry palette can tabulate (section 10). The price is 5 passes against ARB's 3, plus DOOM 3's per-vertex `R_SpecularTexGen`. On a CPU-bound box that is a later, optional quality tier, not step one.

---

## 8. Cube maps: creation, use, and the cost of not having them

- **Generated cubes** `[F-H]`:
  - `_normalCubeMap`: 32x32 per face RGBA8, texel = 128 + 127 * normalize(dir) (`Image_init.cpp#L589,L648-L675,L1966`).
  - `_ambient`: a 2x2 constant `tr.ambientLightVector`, swizzled like the bumps (`#L429-L447,L1958`).
  - `_scratchCubeMap`.
- **Material cubes.** `cubeMap env/x` loads `_px/_nx/...` faces; `cameraCubeMap env/x` loads `_forward/...` faces, rotated (`Material.cpp`). Faces are **TGA only**: "we don't check for pre-compressed cube images" (`Image_load.cpp#L1599-L1615`). Measured face sizes: `env/bland` 256x256x3 (196 KB each; 31 material references), `env/gen2` 64x64, `env/sheen` 64x64 (item highlight), `env/cloudy` 512x512 sky. `[F-H]`
- **Where they are bound** `[F-H]`:
  - The DOT3 pass (unit 1).
  - `TG_REFLECT_CUBE` on non-ARB2 paths: `GL_REFLECTION_MAP_EXT` texgen on S/T/R plus `GL_TEXTURE` = transposed world modelview (`draw_common.cpp#L227-L244`).
  - `TG_SKYBOX_CUBE`/`TG_WOBBLESKY_CUBE`: 3-float `dynamicTexCoords` = vertex - eye (`#L96-L98`, `tr_light.cpp#L193-L293`).
  - `TG_DIFFUSE_CUBE`: the normal as texcoord.
  - My material scan of `pak000` found reflect stages on **12 glass**, **21 sfx glass**, NPC and zombie goggles, **`itemHighlightShell`**, blood pools and doors, plus 9 skybox materials.
- **What happens without cube maps** (retail-verified):
  - `GenerateCubeImage` (VA `0x47ea70`) returns before `glGenTextures` when `cubeMapAvailable == 0`.
  - `idImage::Bind` (VA `0x480250`) calls `ActuallyLoadImage(1,1)` whenever `texnum == -1`.
  - So **every bind of a cube image re-reads, inflates and parses its 6 face TGAs**, then binds nothing. It also flips `GL_TEXTURE_2D` off on that unit and issues invalid `GL_TEXTURE_CUBE_MAP` enables. `[F-H]`
  - For `env/bland` that is ~1.2 MB of TGA per bind. Per-bind cost guess: a few ms to ~15 ms at Athlon-XP zlib/TGA speeds. `[I-L]`
  - The traced frame (~300) contained **no** cube binds, so the cost per frame in demo1 is **unmeasured** (open question 2). `[F-H]`
- **Exact emulation on hardware without cube maps (face split)** `[I-H]`.
  - GL fixed function interpolates (s,t,r) linearly, perspective-correct, then picks the face per fragment by major axis, with `s = (sc/|ma| + 1)/2` (ARB_texture_cube_map, section 3.8.10). Inside one face region, sc and |ma| are linear in the barycentrics, so the lookup is **exactly a projective 2D texture lookup with q = |ma|**. The VSA-100 does that per TMU; our emit already has projective variants (`emit_wgpt*`).
  - A triangle whose three vertex directions share a major face stays inside that face, because the face region is a convex cone. Otherwise, clip it against the planes `r_i = +-r_j` with the ICD's clipper and draw each piece with that face's 2D texture.
  - This reproduces GL 1.3 behaviour, including per-face clamped seams. The CPU pays ~10-15 cycles per vertex to classify and ~0.3-1 kcycle per split triangle; the GPU pays the extra pieces plus up to 6 texture binds per draw.
- **Stop-gap.** Accept cube uploads (store the faces) and skip cube-textured stages instead of falling back to software (`MESA/drivers/glide/fxdd.c:2130-2134` falls back today). That alone ends the reloads. An A/B run of exactly this measures the hidden cost. `[I-H]`

---

## 9. Optional extensions: with vs without (cost difference on our stack)

| extension | DOOM 3 with it | DOOM 3 without it | cost difference here |
|---|---|---|---|
| EXT_stencil_two_side / ATI_separate_stencil | 1 draw per volume, cull off (retail) | 2 draws (depth-pass or depth-fail), cull flipped | measured frame: **-263 draws, -20,013 tris (16 %), -526 state flips**. Estimate ~6-7.6 ms/frame (7-9.5 %) `[I-M]`; GPU fill unchanged |
| EXT_depth_bounds_test | per-volume `glDepthBoundsEXT` (stencil fill limited to the light's z range) | nothing | GPU fill only; cannot be emulated (it tests stored depth); **do not expose** `[I-H]` |
| ARB_vertex_program | only the NV20/R200/ARB2 paths and the shadow VP use it | the CPU builds light caches and turbo shadows | exposing it alone changes nothing on ARB/NV10 `[F-H]`; Mesa 6.2's VP is a software interpreter, slower than DOOM 3's SSE paths `[I-M]` |
| ARB_fragment_program | ARB2: single-pass interaction with per-pixel normalization and specular table | ARB/NV10 multi-pass | not emulable per pixel on the VSA-100 `[I-H]` |
| ARB_vertex_buffer_object | static caches via BufferData, per-frame data via BufferSubData into 2x2 MB stream buffers; "Vertex cache is fast" | client pointers ("SLOW" label) | for a software-T&L ICD the data cost is about the same; **VBO gives a stable identity (buffer, offset, generation) for caching transformed data** `[F-H]/[I-M]` |
| index VBOs (`r_useIndexBuffers 1`) | lightTris/shadowTris indices in element VBOs | client index arrays (default) | lets the ICD cache max-index and compaction lists per IBO; turbo shadows re-allocate IBOs every frame, so churn needs measuring `[I-M]` |
| texture compression (ARB_tc + S3TC) | precompressed DDS DXT1/3/5 and **RXGB** normals (`dds/` in pak001), stored natively as DXTn on Napalm (`fxddtex.c:1212-1218`, `g3ext.h:164-168`; VSA-100 implements FXT1 and DXTC per Wikipedia) | RGB5/RGBA4 diffuse/specular, RGBA8 bumps, all built from TGA at load | 2-4x the texture memory and bandwidth, slow loads; **keep it exposed** `[F-H]/[I-M]` |
| NPOT | never read | - | none `[F-H]` |
| anisotropic | `MAX_ANISOTROPY` on mipmapped images | skipped | none (no VSA-100 support) `[F-H]` |
| shared texture palette | `SetNormalPalette` at init; paletted normals when `image_useNormalCompression 1` | 2 = RXGB DXT5, 0 = RGBA8 (both swizzled) | the enabler for palette-DOT3 `[F-H]/[I-M]` |
| EXT_stencil_wrap | INCR/DECR_WRAP | INCR/DECR clamp ("pathological case might cause a clamp error") | VSA-100 has wrap natively (`GR_STENCILOP_INCR_WRAP`, `g3ext.h:108`) `[F-H]` |
| NV_register_combiners | the NV10 path (or NV20 with VP + 4 TMUs), auto paletted normals | ARB | section 7 |
| `GL_LINEAR_MIPMAP_LINEAR` (`image_filter`) | requested by every spec | - | our ICD maps it to `LINEAR_MIPMAP_NEAREST` on Napalm (`fxddtex.c:355-376`), so the `image_filter` choice is free `[F-H]` |

---

## 10. The minimal faithful emulation surface for bump-mapped ARB lighting

**A. Strings and entry points.**
- Add `GL_ARB_texture_cube_map` and `GL_ARB_texture_env_dot3`. Both are needed: together they pass the minimum check, so the stock exe starts without the 2-byte patch (`RenderSystem_init.cpp#L526-L530`), and together they enable P2 (`draw_arb.cpp#L154`). `[F-H]`
- Gate them **per application** (env or registry, as with the existing `RETROGL_*` switches). Other OpenGL games would start using a partial DOT3 or cube emulation. `[I-M]`
- Neither extension adds entry points. DOOM 3 only needs the enums and `glTexImage2D` on the 6 face targets. `[F-H]`

**B. Cube-map semantics DOOM 3 exercises** (no software fallback allowed).
- 6-face uploads with mipmaps (RGBA8; DXT1 requests when compressing). `GL_TEXTURE_CUBE_MAP` enable/bind per unit, with cube > 2D precedence.
- 3-float texcoord arrays (light vector, skybox, normals) and `GL_REFLECTION_MAP` texgen on S/T/R together with a `GL_TEXTURE` matrix.
- Implementation:
  - the **normCube and ambient cubes**: recognized at upload by content (bit-exact against `makeNormalizeVectorCubeMap`, or constant faces) and consumed by C;
  - **every other cube**: face-split projective texturing (section 8).

`[I-H]`

**C. DOT3 semantics for the recognized pattern.**
- **The pattern:** unit 1 = `COMBINE`, `DOT3_RGBA`, `SOURCE0=TEXTURE` (recognized normCube/ambient), `SOURCE1=PREVIOUS` (unit 0 = normal map, MODULATE by white). Blend `(DST_ALPHA, ZERO)` with RGB masked. Required result: `dst.a *= clamp(4*sum((N-0.5)(L-0.5)), 0, 1)` (ARB_texture_env_dot3).
- **Data:** `image_useNormalCompression 1` delivers the normal map as 8-bit indices into DOOM 3's fixed 256-entry normal palette, un-swizzled. Alternatively the ICD converts RXGB/RGBA normal maps to that palette at upload: 2 table lookups per texel, exactly `UploadCompressedNormalMap`.
- **Per batch** (one interaction draw, or a cluster of its triangles by light direction): CPU computes `L0` = the normalized mean of the batch's light vectors (lightingCache texcoords), then `pal[k] = clamp(N_k . L0)` for 256 entries.
  - ~1.5-3 kcycles plus a ~1 KB palette download (`grTexDownloadTable`). Napalm also has per-TMU `grTexDownloadTableExt` and an alpha-capable `GR_TEXTABLE_PALETTE_6666_EXT`, so the result can land in texture alpha at 6-bit precision (`glide.h:377`, `diget.c:1146`).
- **First-order correction** for point lights: iterated alpha carries the per-vertex residual `n0.L^_v - n0.L0` (L^ = normalized vertex light vector, n0 = tangent-space +Z). The Napalm combine extension adds it with an `X_MINUS_HALF` operand (`g3ext.h:144-148`). The remaining error is `(N - n0).dL`, second order. That leaves one TMU and **no extra pass beyond DOOM 3's own P2**. `[I-M]` (design sketch, not prototyped)
- **Ambient lights:** L is constant, so the palette is **exact**. `[I-H]`
- **Rejected alternatives:**
  - per-channel multipass accumulation in dst alpha, using the VSA-100's SUB/REVSUB blend (`gglide.c:3983-4010`): 3-5 extra passes per interaction on a CPU-bound box;
  - CPU texture-space lighting: ~0.65 ms per 256x256 surface-light.

  `[I-M]`

**D. Already present and required.** `[F-H]`
- 32 bpp with hardware destination alpha.
- Alpha-only and RGB-only colour masks (per-channel `grColorMaskExt` at 32 bpp, `fxsetup.c:2355-2374`).
- DST_ALPHA blends (`fxsetup.c:1950-2062`).
- Projective per-TMU texgen.
- 8-bit stencil with wrap and 24-bit Z.
- Shared palette, paletted textures and VBO.

**E. Config for the box.**
- `com_machineSpec 0` + `execMachineSpec`.
- `image_useNormalCompression 1`. It must be set **after** `execMachineSpec` (`seta` in `autoexec.cfg`), because ARB is not nv10or20.
- Vsync off for benchmarks.

**F. What C still cannot make faithful** (section 4): no specular, ignored texture matrices, vertex colour x light, overbright precision. Only NV10 emulation, or patching DOOM 3, closes these. `[F-H]`

**G. Validation.**
- Render reference frames of the same demo frames with ARB2 on a DX9-class GPU (DOOM 3 1.3 or dhewm3 on the dev host).
- Report PSNR and visual diffs per technique, as the FXT1 study did (`forcefxt1/README.md`).

---

## 11. Techniques: CPU cost, GPU cost, quality, fit

All costs are for a 2.0 GHz Athlon XP (SSE1, no SSE2) and the measured demo1 frame (2,508 draws, 128K tris, ~80 ms).

| technique | CPU | GPU | quality vs DX8 card | fits the VSA-100 + Glide 3 + MesaFX stack |
|---|---|---|---|---|
| **Two-sided stencil by facing buckets** (expose EXT_stencil_two_side) | saves one of two full traversals of each volume: ~-263 draws and ~-20K tris/frame, ~6-7.6 ms [I-M]; +5-10 cycles/tri bucketing | same fill; +2 register writes per draw | **identical** (wrap ops commute) [I-H] | yes: Mesa tracks the state, fxtris computes facing, `grStencilOpExt` per bucket |
| **Constant polygon offset as a depth bias** (factor == 0) | removes `triangle_offset` (2.3 %, ~1.8 ms) and lets shadows take the batched path (today `grDrawTriangle` 1.2 % vs `grDrawVertexArray` 0.6 %) [F-H/I-M] | none (`grDepthBiasLevel`, `gglide.c:3598-3619`, or z += c at emit) | equal if the bias maps to ~1 "MRD" of 24-bit Z (verify) | yes |
| **Compact sparse indices; cache per IBO** | transform/cliptest/texgen/emit only the referenced vertices; removes the 0..max_elt waste and the loopback fallback (>= 3000 or max >= count). Candidate pool ~13 ms/frame (transform 3.8 + cliptest 1.7 + emit 4.4 + texgen 0.8 + loopback 2.4) [I-M]; compaction ~3-6 cycles/index, 0 with an IBO cache | none | identical | yes (tnl/t_array_api.c) |
| **Cross-pass transform reuse** | depth + 2 (3) interaction passes per light share positions and clip codes. Estimate 2-4 ms/frame now, more once DOT3 adds a pass [I-L] | none | **bit-identical**, which also protects depth-EQUAL invariance | yes, keyed by VBO + offset + generation + matrix serial |
| **Cube maps by face split + projective q** | ~10-15 cycles/vertex classify; split only face-spanning triangles; **ends the per-bind 6-TGA reload** | extra pieces; up to 6 binds/draw; same memory | **exact** vs GL fixed-function cube maps (reflections per vertex, like NV10/NV20) [I-H] | yes (per-TMU q; reuse the clipper) |
| **DOT3 by lit palette** (+ Gouraud residual) | per batch ~1-1.5 us compute + 1 KB FIFO; ~25 cycles/vertex residual; **plus the P2 pass itself**: ~812 draws and 33K tris/frame, ~10-15 ms naive, less with transform reuse [I-M] | P2 is single-TMU (2 px/clk); dst-alpha blend; P8 = 1 B/texel | ambient: exact. Point lights: per-batch L with a first-order correction; 256 normals (= DOOM 3 on GF1-4); 6-bit alpha if a 6666 palette [I-M] | yes, if our paletted-texture path handles DOOM 3's shared palette (ICD comment: "incomplete for some engines") |
| **Pass fusion P1+P2** (one 2-TMU pass: falloff x palette-dot) | -812 draws/frame, ~-1/3 of interaction CPU [I-L] | -1 pass | same or better (one rounding) | needs a one-draw lookahead; risky [I-L] |
| **NV10 subset emulation** (5 known combiner setups) | 5 passes vs 3, plus DOOM 3's `R_SpecularTexGen`; ~+30-60 % frame time vs ARB+DOT3 without reuse [I-L] | 5 passes | closest to DX8 on 2 TMUs (bump, specular, matrices, vertex colour) | only by pattern-matching; per-app [I-M] |
| **Multipass signed DOT3** (SUB/REVSUB blends) | +3-5 passes per interaction, ~-30..-50 % fps [I-L] | +3-5 passes | 8-bit, per-vertex-interpolated L | wrong balance for a CPU-bound box |
| **CPU texture-space DOT3** | ~20 cycles/texel/light; a 256^2 bump is ~0.65 ms per surface-light | 256 KB upload each | exact | no |
| **Constant-texture detection** (`_white` in the depth pass; 215 binds/frame) | drops st emit for 19K tris | -8 B/vertex FIFO | identical | yes |
| **`com_purgeAll 0`** (cvar) | removes 2,799 `glPrioritizeTextures`, so less revalidation (r14) | none | none per frame (memory between levels: test with 255 MB) | cvar only |

---

## 12. Cvars that trade quality for speed (CPU-bound VSA-100 box)

All exist in the retail exe (checked by string). Defaults are from `RenderSystem_init.cpp#L47-L222`.

| cvar | effect on OUR bottleneck | quality cost |
|---|---|---|
| `r_shadows 0` | removes turbo-shadow building (DOOM3.exe), 526 draws / 40K tris (31 %), stencil clears. The single biggest lever | no shadows (DOOM 3's look) |
| `r_skipParticles 1`, `r_skipDeforms 1`, `r_skipOverlays 1` | fewer per-frame CPU deforms and draws | no smoke, sparks or model decals |
| `r_skipGuiShaders 1` (2 = draw nothing, keep events) | removes in-world GUI renders (many small draws) | blank screens |
| `r_skipSubviews 1` | removes mirror/camera renders and their `glCopyTexSubImage` (LFB reads 1.5 ms) | no mirrors or cameras |
| `r_skipTranslucent 1`, `r_skipFogLights 1`, `r_skipBlendLights 1` | fewer passes | unlit glass, no fog |
| `r_skipLightScale 1` (or lower `r_lightScale`) | removes 3 full-screen passes (GPU only) | darker; the alternative is banding |
| `r_shadowPolygonOffset 0` | no offset path for shadows (-2.3 %) | possible shadow acne; prefer the ICD fix |
| `com_purgeAll 0` | -2,799 calls/frame | level-load memory behaviour |
| `r_useIndexBuffers 1` | only helps once the ICD caches per IBO | none |
| `g_decals 0`, `g_projectileLights 0`, `g_muzzleFlash 0`, `g_doubleVision 0` | already auto-set for oldCard | - |
| keep `r_useTurboShadow 1`, `r_useShadowProjectedCull 1`, `r_useExternalShadows 1`, `r_useOptimizedShadows 1`, `r_useScissor 1`, `r_useLightScissors 1`, `r_useInteractionScissors 2`, `r_useTwoSidedStencil 1` | they reduce work | - |
| `image_downSize*`, `image_useCompression`, `image_lodbias`, `r_mode` | GPU memory, fill and load time, not CPU | texture detail, resolution |
| `image_useNormalCompression 1` | required for palette-DOT3 | 256 normals (DOOM 3's GF1-4 setting) |

---

## 13. Measurement plan and open questions

1. **Per-frame counts across all of demo1**, not just frame ~300: `r_showPrimitives 1` (logged), plus ICD counters for vertices transformed vs vertices referenced (the sparsity), loopback calls, clipped triangles and per-draw state revalidations.
2. **How often cube images are bound** in demo1 (each bind triggers a 6-TGA reload): count invalid `GL_TEXTURE_CUBE_MAP` enables per frame in the ICD, or A/B the "accept cube textures, skip the stage" stop-gap.
3. **Does our paletted-texture path handle** `glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, GL_RGB, 256)` plus `GL_COLOR_INDEX8_EXT` mip chains (DOOM 3 with `image_useNormalCompression 1`)?
4. **Depth-EQUAL invariance** across Mesa paths: range vs loopback, 3- vs 4-component position upgrades (`_tnl_wrap_upgrade_vertex` shows in the profile). Look for missing light speckle; `r_showOverDraw`.
5. **VSA-100 details:**
   - palette lookup before bilinear filtering;
   - 6666 palette precision;
   - per-TMU palettes under 4-chip SLI;
   - the guard-band coordinate range;
   - the `grDepthBiasLevel` unit at 24-bit Z.
6. **Is part of the 11.5 % ntdll/kernel32 time paging?** The box has 255 MB of RAM against DOOM 3's 384 MB minimum. Cube reloads could also contribute.
7. **Quality reference:** ARB2 frames from a modern GPU for PSNR scoring of the palette-DOT3 variants.
8. **Fill headroom per pass under AA** (2x/4x/8x). Our no-AA conclusion is that the card idles; AA may flip it.

---

## 14. Corrections to earlier notes in this repo

- `EVID/README.md`, "guard band": a w=0 extrusion projects to a finite vanishing point whenever it points away from the viewer (section 5). `[F-H]` for the math.
- The **GPL shadow code is not the retail code**: retail = two-sided (1 draw) or depth-fail/depth-pass (2 draws), never the GPL 4-draw preload. Any shadow work modelled on the GPL source should follow section 5. `[F-H]`
- The "immediate-mode loopback ~3 %" in the profile is **Mesa's internal `glDrawElements` fallback**, not DOOM 3 immediate mode. DOOM 3 issued 3 `glBegin` in the traced frame. `[F-H]`
- The ARB path's "no bump" is not only a missing DOT3: it would also mis-read the swizzled normal maps (section 4). `[F-H]`

---

## 15. References

- id Software DOOM 3 GPL source @ a9c49da: https://github.com/id-Software/DOOM-3/tree/a9c49da5afb18201d31e3f0a429a037e56ce2b9a (README.txt L54-L59 on depth-fail removal; renderer files with the line ranges cited inline).
- dhewm3 @ 505c5c8, restored depth-fail: https://github.com/dhewm/dhewm3/blob/505c5c85303b5db3e4a6290550c7dc239c169b6c/neo/renderer/draw_common.cpp#L1386-L1460
- EXT_stencil_two_side: https://registry.khronos.org/OpenGL/extensions/EXT/EXT_stencil_two_side.txt
- ARB_texture_env_dot3: https://registry.khronos.org/OpenGL/extensions/ARB/ARB_texture_env_dot3.txt
- ARB_texture_cube_map (face selection, section 3.8.10): https://registry.khronos.org/OpenGL/extensions/ARB/ARB_texture_cube_map.txt
- Carmack .plan 2003-01-29, as quoted in Fabien Sanglard's notes: https://www.fabiensanglard.net/doom3/doom3_notes.txt
- J.M.P. van Waveren, DOOM 3 BFG Technical Note (2013): https://www.quaddicted.com/webarchive/mrelusive.com_20170131/publications/papers/DOOM-3-BFG-Technical-Note.pdf (original DOOM 3 is single-threaded; skinned once per frame)
- Voodoo 5 / VSA-100 (FXT1 and DXTC, no hardware T&L, 2x1 pipelines): https://en.wikipedia.org/wiki/Voodoo_5
- HotHardware 2026-11-25 (local PDF, pp. 5, 7-8):
  - D3-4-V5 replaces shaders with fixed function and bakes the texture layers into a single layer;
  - "two-sided stencil";
  - 3DMark2001 detail shows "DOT3 Bump Mapping N/A" and "Pixel Shader N/A".
- Local: `MESA/tnl/t_array_api.c`, `t_array_import.c`, `t_vb_render.c`, `main/config.h`, `tnl_dd/t_dd_tritmp.h:221-240`, `drivers/glide/{fxdd.c,fxapi.c,fxsetup.c,fxddtex.c}`; `GLIDE/{g3ext.h,gglide.c,glide.h,diget.c}`; `EVID/*` as cited.
