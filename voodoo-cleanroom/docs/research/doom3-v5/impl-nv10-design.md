# DOOM 3's NV10 back end on our ICD: an opt-in `GL_NV_register_combiners` emulation (`RETROGL_NV10`)

Design only, 2026-12-22. No code was written and nothing ran on `.124`.

- **Lane:** clean-room (`voodoo-cleanroom/`): our MesaFX 6.2.2 OpenGL ICD (fork `voidsstr/retro3dfx-gl`,
  MIT) over our h5 Glide 3, on the Voodoo 5 6000 in `.124`.
- **Machine:** Athlon XP 2400+ (SSE1 and 3DNow!, no SSE2). Four VSA-100 chips in SLI, 2 TMUs per chip.
  32 bpp, 24-bit Z, 8-bit stencil, 8-bit destination alpha.
- **Goal:** `r_renderer nv10` works on our ICD. DOOM 3 1.3 then draws specular highlights, applies
  texture matrices, and multiplies vertex colour by light colour. The ARB back end it runs today does
  none of the three.
- **Switch:** `RETROGL_NV10`, off by default.

**Labels.** **[M]** measured, on `.124` (a named run) or on the dev host (a named tool). **[S]** read
from source, with a cite. **[I]** inferred: reasoning or a host model, not a measurement.
**[V]** (Appendix B.1, 2026-12-23) verified on the dev host by the tool named.

| source | what it is |
|---|---|
| GPL | id Software's DOOM 3 GPL release, commit `a9c49da5afb18201d31e3f0a429a037e56ce2b9a`. Files are under `neo/renderer/` unless named otherwise. Cites read `file#Lnnn`. It was read only to learn which GL calls the game makes. No code or comment from it is copied here, and none may go into our files. |
| retail | `/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe` (1.3), 5,832,704 bytes, md5 `7cd77c22b38c223ef1047083e374875a`. Disassembled in place, without making a copy (Appendix B). Since 2026-12-23 (`a748a8b3`) that path holds 1.3.1: 5,836,800 bytes, md5 `aeb70394c2fb93a8d16b727c66fcaf38`. Its addresses are in Appendix B.1. |
| spec | `NV_register_combiners` from the Khronos OpenGL registry. |
| ICD | `voodoo-cleanroom/build/retro3dfx-gl` at HEAD `088f007` (the 0.1.105 texround candidate). Paths are under `src/mesa/drivers/glide/` unless named otherwise. |
| Glide | `voodoo-cleanroom/build/retro3dfx-glide-094i/glide3x/h5/glide3/src/`. |
| r04, r07, r12, r14 | `r04-vsa100-capabilities.md`, `r07-cpu-tnl-performance.md`, `r12-doom3-assets.md` and `r14-doom3-frame-gltrace.md`, all in this directory. |
| CHANGELOG | `voodoo-cleanroom/CHANGELOG.md`. |

---

## 0. Verdict

- **Feasible as an opt-in.** It needs a new core-Mesa state block, a combiner classifier and four new
  ways of programming the VSA-100. Nothing changes while the switch is off. [I]
- **Exact, or as good as today's bump pass:** P1 falloff, P3 diffuse, P5 specular colour and the
  ambient pass (including its unpaletted `_flat` case, §3.2). P2 (bump.L) is today's DOT3 path,
  entered from the NV classifier and fed a white primary colour, because NV10 leaves the depth fill's
  black one behind (§5.6). Over ARB, the NV10 path adds the stage texture matrices and vertex colour
  x light colour. [S] [I]
- **Approximate: P4, the specular exponent pass.**
  - The proposal splits it into a per-pixel lobe and per-draw bump detail.
  - A projective 2D table on the free TMU1 gives the lobe at the flat normal.
  - A per-draw 6-bit palette on TMU0 carries the bump detail, as a ratio to the flat normal's value.
  - The lobe comes from a set of four. The pick keeps the ratio at or below 2. When Ĥ0 lies
    50.4-75° from the flat normal, no lobe allows that: the 75° lobe then takes a ratio of up to 4
    with a ×4 shift (§3.5).
  - The game's own `DST_ALPHA, SRC_ALPHA` doubling blend runs natively.
  - On a host model, coherent draws keep 91-100 % of the highlight energy for Ĥ0 from 0° to 70°,
    with a mean error of at most 0.074 against the exact term. A GeForce2 model errs by at most
    0.014. [I]
  - Draws whose half-angle vectors disagree get a mean-correct "effective lobe" with no bump detail. [I]
- **Retail 1.3's combiner programs equal the GPL source's.** Every call and argument was checked by
  disassembly. [M]
- **Cost:** two extra passes per specular interaction, about 400 per average demo1 frame. [I]

  | | 640x480 | 1024x768 |
  |---|---|---|
  | today (ARB) | 12.1 fps [M] | 9.6 fps [M] |
  | NV10, before levers | about 9.2-10.2 fps [I] | about 7.0-7.8 fps [I] |
  | NV10, with levers | about 9.4-10.7 fps [I] | |
  | `fold` mode (cheaper, lower quality) | about 10.5-11.2 fps [I] | |

  So it would ship as a quality switch, like `RETROGL_LIGHTSPLIT`. The figures assume the ICD
  integration of §5.4 and §5.6: NV draws never reach the software rasteriser, and the TMU palette has
  one owner. Reusing today's palette helpers as they are would cost about 3 ms more a frame (§6.3).
- **Top risks** (ranked list in §8):
  1. specular fidelity: per-draw seams, lost glints, 6-bit ratios;
  2. the CPU cost of the extra passes on an already CPU-bound frame;
  3. core-Mesa surgery, the robustness of the matcher (including stack garbage in the game's
     per-vertex vector arrays), and the ICD state that NV draws share with the ARB path: the
     software-fallback gate and the one TMU palette.

---

## 1. Back-end selection

### 1.1 What DOOM 3 1.3 checks

| step | what the game does | cite |
|---|---|---|
| extension | Sets "register combiners available" when the extension string names `GL_NV_register_combiners`. It then fetches seven entry points by name: `glCombinerParameterfvNV`, `…ivNV`, `…fNV`, `…iNV`, `glCombinerInputNV`, `glCombinerOutputNV` and `glFinalCombinerInputNV`. It fetches none of the six getters. | `RenderSystem_init.cpp#L426-445` [S] |
| minimum set | Without multitexture, `texture_env_combine`, `texture_cube_map` and `texture_env_dot3` the game stops with a fatal error, **whatever the back end**. So NV10 still needs cube maps and DOT3 advertised for the stock exe. | `RenderSystem_init.cpp#L527-530` [S] |
| NV10 allowed | `R_NV10_Init` allows the NV10 path exactly when combiners are available. | `draw_nv10.cpp#L639-647`, called from `RenderSystem_init.cpp#L690-703` [S] |
| selection | It acts only when `r_renderer` was modified (`#L537`). `"arb"` gives ARB. `"nv10"` gives NV10 if allowed. Anything else, or a back end that is not allowed, falls to the "best" order: ARB2, R200, NV20, NV10, then ARB. NV10 runs without vertex programs and with a maximum light of 1.0. It prints `using NV10 renderSystem`. `r_renderer` defaults to `"best"` and is archived. | `RenderSystem.cpp#L536-615`, `RenderSystem_init.cpp#L88` [S] |
| NV20 | Needs combiners, `ARB_vertex_program` and four texture units. Never available here: we have two units. | `draw_nv20.cpp#L845-883` [S] |
| ARB2, R200 | Need fragment programs or `ATI_fragment_shader`. Our ICD offers neither, and `ARB_vertex_program` only under `MESA_FX_ALLOW_VP`. | `fxdd.c#L2074-2077` [S] |
| card caps | `GetCardCaps` reports "nv10 or 20" for the NV10 back end. When the machine spec is applied, that sets `image_useNormalCompression 1`. The "old card" settings (no decals, no projectile lights, and so on) are the same for ARB and NV10. | `RenderSystem_init.cpp#L2320-2323`, `framework/Common.cpp#L1518-1533` [S] |
| specular texgen | The front end runs `R_SpecularTexGen` for each interaction when the back end has no vertex programs, specular is not skipped, and the back end is not ARB. | `tr_light.cpp#L694-699` [S] |
| dispatch | `RB_STD_DrawView` calls `RB_NV10_DrawInteractions` for the NV10 back end. | `draw_common.cpp#L1698-1699` [S] |

### 1.2 What NV10 needs from the driver, and what our ICD has today

| need | used by | our ICD at `088f007` |
|---|---|---|
| `GL_NV_register_combiners` and its seven setters | selection, every interaction pass | **Absent.** `main/extensions.c` has no entry (its NV list is at `#L142-149`). The glapi dispatch slots already exist (`glapi/glapitable.h#L537-543`), and `fxopengl.def` exports all 13 names (`#L105-110`, `#L204`, `#L262-265`, `#L278-279`). `wglGetProcAddress` hands out glapi stubs for known names (`fxwgl.c#L922-966`). No code fills those slots. [S] |
| two texture units | all passes | 2 [S `fxdd.c`] |
| cube maps (3- and 4-component texcoords) | P2 and P4 sample DOOM 3's normalisation cube | advertised in DOOM 3's scope, emulated in "face" mode since 0.1.99 (`fxdd.c#L2100-2110`) [S] |
| `texture_env_dot3` and `texture_env_combine` | the start check. NV10's interaction passes do not use them: combiners replace the texture environment. | advertised (`fxdd.c#L2050-2051`, `#L2100-2110`) [S] |
| shared texture palette and paletted textures | **our** emulation of P2, P4 and the ambient pass reads DOOM 3's 256-colour normal maps | advertised (`fxdd.c#L1973-1974`). DOOM 3 sends paletted normal maps only with `image_useNormalCompression 1`. [S] |
| destination alpha with `DST_ALPHA` and `SRC_ALPHA` factors on the alpha channel | P2 to P5 | native in 32 bpp (`fxsetup.c#L2515`, `#L2578`) [S] |
| colour masks: RGB only, alpha only | every interaction pass | yes [S] |
| object-linear texgen S, T, Q; texture matrices; projective coordinates | P1, P3, P5, the ambient pass | Mesa's texgen and texture-transform stages are in the ICD pipeline (`fxdd.c#L1718-1724`). Projective setup is `SETUP_PTEX` (`fxvb.c`). h5 Glide sets perspective S/T and W clamping (`gtex.c#L2986-2988`). [S] |
| stencil, depth `EQUAL`, scissor | every pass | yes [S] |
| `EXT_stencil_two_side` | shadows (common code) | advertised in scope (`fxdd.c#L2100-2110`) [S] |
| `ARB_vertex_buffer_object` | optional | withheld from DOOM 3 by default (`RETROGL_VBO=doom3`, `fxdd.c#L2099`). The specular vectors are a per-frame allocation either way. [S] |

### 1.3 What the switch changes in DOOM 3

- **Unset or off:** no extension. Behaviour is byte-for-byte 0.1.105's. The `.124` gate keeps this as
  its regression arm.
- **On:** the extension is advertised, but only inside `RETROGL_EMULATE`'s scope (`doom3*.exe` by
  default, `fxsetup.c#L483-485`). The cube map and DOT3 extensions must also be advertised, since the
  game will not start without them.
- **"best" then picks NV10 by itself** (§1.1). In effect the switch says "use NV10" for every player
  whose config keeps the default. [S]
- **The A/B therefore uses one ICD and one environment.** The arms differ only by `+set r_renderer
  arb` or `+set r_renderer nv10` on the command line. id Tech 4's command line beats the archived
  value.

---

## 2. The NV10 passes as GL state

### 2.1 Order and shared setup

- **Per light:** global shadows, then local interactions, then local shadows, then global
  interactions. Last, unless `r_skipTranslucent` is set, come the **translucent interactions**: the
  stencil function is forced to `ALWAYS` and the depth function to `LESS` for them. Combiners are
  enabled only around each interaction list, so the shadow passes run with them disabled.
  [S `draw_nv10.cpp#L544-559`, `#L569-616`; the translucent list `#L605-615`]
- **Per interaction** (one surface under one light), the stages run in material order: bump, diffuse,
  specular (`Material.cpp` `SortInteractionStages`, `#L1742`). [S]
  - **bump:** for an ambient light, the ambient pass (A). Otherwise P1, then P2. [S `#L124-142`]
  - **diffuse:** P3, once per light-shader stage. It is skipped if no bump stage came before it.
    [S `#L292-296`, `#L482-515`]
  - **specular:** P4, then P5 once per light stage. Both are skipped under `r_skipSpecular`, for an
    ambient light, and when no bump stage came before. P4 clears "last bump stage".
    [S `#L305-403`]
- **Pass counts.** A standard bump+diffuse+specular material under a one-stage light takes 5 draws.
  ARB takes 3 (falloff, bump, diffuse) and has no specular at all. [S `draw_arb.cpp#L100`,
  `#L158`, `#L207`]
  - The material loader adds a flat bump map to a material that has none. It never adds a specular
    stage. [S `Material.cpp#L1666-1730`]
- **Shared setup per interaction:** [S `draw_nv10.cpp#L55-102`]
  - the modelview and the light's projection planes, in the surface's own space;
  - scissor and depth hacks;
  - the vertex array (stride 60), unit 0's `st` array, and a 4-ubyte colour pointer.
- **The combiner calls are invisible to `r_logFile`.** The game calls them through plain function
  pointers that the logging wrappers do not cover. [S `qgl.h#L108-117`, `tr_backend.cpp#L145-147`]
  The matcher fixture therefore comes from the disassembly (Appendix B) and from an ICD-side recorder
  (§5.1).

Notation in the tables below:
- `TEXi` is the combiner register that holds unit *i*'s texel.
- `exp` is `EXPAND_NORMAL`, `id` is `UNSIGNED_IDENTITY` and `inv` is `UNSIGNED_INVERT`.
- "Dot" means the `abDotProduct` output flag.
- Line numbers are in `draw_nv10.cpp` unless named otherwise.

### 2.2 P1: light falloff into destination alpha

| item | value | cite |
|---|---|---|
| state | Blend off (ONE, ZERO). RGB writes off, depth writes off. Depth function as the back end set it: `EQUAL` for the local and global lists (`#L599`), `LESS` for the translucent list (`#L614`). Stencil test on, with the function chosen per light (`#L582-597`, `#L624-630`), and `ALWAYS` for the translucent list (`#L613`). "As above" in the later passes means this cell. | `#L212` |
| arrays | Texcoord and colour arrays off. | `#L213-214` |
| unit 0 | The light's falloff image (falloffs use clamp, `Material.cpp#L1963`). Texgen S, object-linear, plane `lightProject[3]`. T is the current coordinate, 0.5, set by `glTexCoord2f(0, 0.5)`. | `#L215-218` |
| unit 1 | Disabled: every pass that uses unit 1 ends by binding "null" there, which disables its texture targets (`Image_init.cpp#L1918-1930`). | `#L284`, `#L394`, `#L525` |
| texture matrix | none | |
| combiners | 1 general combiner. Stage 0 alpha writes nothing (all outputs `DISCARD`). Final A, B, C, D = `ZERO`; G = `TEX0`, id, alpha. | `#L221-235` |
| result | `dst.a = falloff.a` | |

### 2.3 P2: bump.L (N·L into destination alpha)

| item | value | cite |
|---|---|---|
| state | Blend `DST_ALPHA, ZERO`. RGB writes off, depth writes off, depth function as above. | `#L246` |
| unit 0 | The bump stage's image through `RB_BindStageTexture`, which also loads the stage's texture matrix. `st` array. Under `r_skipBump`, the flat normal map instead. | `#L250-252`, `tr_render.cpp#L410-444` |
| unit 1 | The normalisation cube: 32x32 per face (`Image_init.cpp#L589`, `#L648`, `#L1966`). Texcoord array of 3 floats with stride 12: the interaction's light-vector cache. Each entry is the vector from the vertex to the light in that vertex's tangent frame, not normalised (§4.1). | `#L256-259` |
| colour array | off | `#L261` |
| combiners | 1 general combiner. Stage 0 RGB: A = `TEX1` exp RGB, B = `TEX0` exp RGB. AB goes to `SPARE0` as a dot product; CD and the sum are discarded. Stage 0's C and D inputs keep values from earlier passes, but they are dead. Final G = `SPARE0`, id, **blue**. Final A-D keep P1's `ZERO`s and are masked anyway. | `#L265-278` |
| result | `dst.a = dst.a × max(0, N·L̂)`, with N the normal texel and L̂ the cube texel | |

### 2.4 P3: diffuse colour (P5 is the same code)

| item | value | cite |
|---|---|---|
| state | Blend `DST_ALPHA, ONE`. Alpha writes off, depth writes off, depth function as above. | `#L415` |
| unit 0 | The stage image through `RB_BindStageTexture` (with the stage's texture matrix). `st` array. `r_skipDiffuse` (or `r_skipSpecular` for P5) gives the black image instead. | `#L419-426` |
| unit 1 | The light stage's image. Texcoord array off. Texgen S, T, Q, object-linear, from `lightProject[0]`, `[1]` and `[2]`. The light stage's texture matrix lands on unit 1, because `RB_BindStageTexture` is called while unit 1 is active. | `#L430-437`, `#L510` |
| vertex colour | `SVC_MODULATE`: colour array on. `SVC_INVERSE_MODULATE`: array on. `SVC_IGNORE`: array off. | `#L447-458` |
| combiners | 1 general combiner. Stage 0 RGB: A = `TEX0` id. B = `PRIMARY` id (modulate), `PRIMARY` inv (inverse modulate), or `ZERO` inv (= 1, ignore). C = `TEX1` id, D = `CONSTANT_COLOR1` id. AB goes to `SPARE0`, CD to `SPARE1`, the sum is discarded. Final A = `SPARE1`, B = `SPARE0`, C = D = `ZERO`, G = `ZERO`. | `#L440-477` |
| constant | `CONSTANT_COLOR1` = light scale × light-stage colour × surface-stage colour, per channel, set for each light stage. A light stage whose colour is all zero is skipped. The light scale keeps it at or below 1 (the back end's maximum light is 1.0, `tr_render.cpp#L500-543`). | `#L482-515` |
| result | `dst.rgb += T0 × V × T1 × C1 × dst.a`, with V ∈ {vc, 1 − vc, 1} | |

### 2.5 P4: bump.H (the specular exponent, in destination alpha)

| item | value | cite |
|---|---|---|
| skips | `r_skipSpecular`; ambient lights; no earlier bump stage (a warning is printed). | `#L309`, `#L314`, `#L318` |
| state | Blend `DST_ALPHA, SRC_ALPHA`. RGB writes off, depth writes off, depth function as above. | `#L324` |
| unit 0 | The **last bump stage's** image, through `RB_BindStageTexture` (with its texture matrix). Under `r_skipBump`, flat. | `#L328-334` |
| unit 1 | The normalisation cube. Texcoord array of **4 floats with GL stride 0**, which means tightly packed at 16 bytes per vertex, not Mesa's "constant" stride 0. It holds the surface's per-frame half-angle vectors (§4.1). | `#L339-342` |
| combiners | 2 general combiners. **Stage 0 RGB:** A = `TEX1` exp, B = `TEX0` exp. AB goes to `PRIMARY` as a dot product, **scale ×2, bias −½**. **Stage 0 alpha:** all outputs `DISCARD`. **Stage 1 RGB:** AB goes to `PRIMARY`. Its inputs are never set by NV10, so they keep their initial values (`PRIMARY` × 1). They are dead. **Stage 1 alpha:** A = B = `PRIMARY` id **blue**. AB goes to `PRIMARY`, scale ×2, bias −½. **Final:** A, B, C = `ZERO`, D = `PRIMARY` RGB, G = `PRIMARY` alpha. | `#L345-388` |
| result | `dst.a = min(1, 2·F·dst.a)`, with F as in §3.3 | |
| after | "Last bump stage" is cleared, and the code falls through to the colour pass (P5). | `#L403` |

### 2.6 P5: specular colour

As P3 (§2.4), with the specular stage's image and colour registers. At this point `dst.a` holds
`min(1, 2·F·falloff·max(0, N·L̂))`. [S `#L403`, `#L413-529`]

### 2.7 A: the ambient-light variant (drawn instead of P1 and P2)

| item | value | cite |
|---|---|---|
| when | The light shader is an ambient light. A bump stage draws this pass and nothing else. Ambient lights get no P4 or P5. | `#L142`, `#L314` |
| state | Blend off. RGB writes off, depth writes off. | `#L143` |
| unit 0 | The bump stage image and `st` array (flat under `r_skipBump`). | `#L146-152` |
| unit 1 | The falloff image, texgen S = `lightProject[3]`. The `glTexCoord2f(0, 0.5)` here is issued while unit 1 is active, but it sets **unit 0's** current coordinate. That is GL's rule, and Mesa writes `VERT_ATTRIB_TEX0` (`main/api_noop.c#L328-336`). So unit 1's T is its own current value: 0, since the game never sets it. | `#L156-161` |
| combiners | 2 general combiners. `CONSTANT_COLOR0` = the ambient light vector (0.5, 0.115, 0.8925, 1). Stage 0 RGB: A = `CONSTANT_COLOR0` exp, B = `TEX0` exp; AB goes to `PRIMARY` as a dot product. Stage 1 alpha: A = `PRIMARY` id blue, B = `TEX1` id alpha; AB goes to `PRIMARY`. Final A-D = `ZERO`, G = `PRIMARY` alpha. | `#L163-195`, `RenderSystem_init.cpp#L2132-2135` |
| result | `dst.a = max(0, min(1, a·N)) × falloff`. The vector a = exp(C0) = (0.0, −0.77, 0.785) has length 1.10 and sits 44° from the surface normal. The dot therefore saturates for normals within 24.6° of a. [I, computed] | |

### 2.8 Fog lights, blend lights, shadows and the rest: unchanged

These passes use common code with combiners disabled. Our ICD already draws them for ARB.

| what | GL state | cite |
|---|---|---|
| blend light | Unit 1: the falloff with texgen S. Its T is unit 1's own current coordinate, 0: the `glTexCoord2f(0, 0.5)` there runs while unit 1 is active, so it sets unit 0's coordinate (the rule of §2.7), and unit 0's texgen S, T, Q then override that. Unit 0: the projection with texgen S, T, Q. The state is the stage's own blend bits plus `EQUAL`. The light colour goes through `glColor`. | `draw_common.cpp#L1292` onward; `#L1310-1313` |
| fog light | Light colour; blend `SRC_ALPHA, ONE_MINUS_SRC_ALPHA`, `EQUAL`. Unit 0: the fog image, texgen S, T. Unit 1: the fog-enter image. Frustum caps with `LESS`. | `draw_common.cpp#L1414` onward |
| shadows | `RB_StencilShadowPass`, outside the combiner enable. Two-sided stencil when advertised. | `draw_nv10.cpp#L600-603` |
| material passes, light scale | `RB_STD_DrawShaderPasses`, `RB_STD_LightScale` | `draw_common.cpp#L1595-1655` |

### 2.9 Retail 1.3 runs exactly these programs

Disassembly of the retail exe found the seven pointer globals and the interaction function. Its five
call sequences match §2.2 to §2.7 argument for argument. That includes the dead stage-1 RGB output in
P4, and the third vertex-colour variant (`ZERO`) in P3 and P5. [M, Appendix B]

1.3.1 issues the same calls, argument for argument, at addresses 0x200 higher. [V, Appendix B.1]

What it does **not** prove: the `GL_State` bits, the texgen planes and the texcoord pointers of the
retail build. Those come from the GPL source [S]. The ICD-side recorder (§5.1) checks them against the
live game in S0.

---

## 3. The math, and how the VSA-100 produces it

### 3.1 Hardware rules that decide the mapping

Citations from r04 §4, §5.2, §11:
- **Combine units are per channel.** Each unit computes `out = clamp((A' + B') × C + D) << shift`, on
  8-bit data. The multiplier C is unsigned and at most 1.0 (0xFF counts as 1.00). Multiplies
  **truncate**: expect 1-2 LSB of downward bias each. The shift is ×1, ×2 or ×4. (§4.1, §4.5) [S]
- **No RGB-to-alpha path.** No dot product. A partial signed result is clamped between units. (§4.5) [S]
- **Iterated colour and alpha are affine**, not perspective-correct. Texture S, T and W are
  perspective-correct, and the TMU does the per-pixel divide. (§4.5, §11 T5) [S]
- **Constants per pass:** FBI `color0` and `color1`, plus one constant per TMU (chromaRange through
  `GR_CMBX_TMU_CCOLOR`). h5 Glide exposes iterated and TMU-constant inputs in
  `grTexColorCombineExt` and `grTexAlphaCombineExt` (`g3ext.h` `GR_CMBX_*`; `gtex.c#L1499`, `#L1979`,
  `#L2351`). (§4.2, §4.3) [S]
- **Palettes** are 6666 ARGB: Glide keeps the top six bits of each channel (`fxd3pal.h` header;
  `gtexdl.c`). One download is 1,152 FIFO bytes. Our Glide writes it to both TMUs, and SLI snooping
  delivers it to all four chips. (§5.2) [S]
- **The palette alpha a TMU samples is therefore 6-bit.** It is not 8-bit, as the brief for this design
  assumed. [S]

### 3.2 Pass by pass

| pass | result under NV semantics | VSA-100 mapping | exactness |
|---|---|---|---|
| P1 | `dst.a = T0.a` | TMU0 = falloff; FBI alpha = texture alpha; blend ONE, ZERO; RGB masked | exact (8-bit) [I] |
| P2 | `dst.a ×= max(0, min(1, (2T1−1)·(2T0−1)))` | **Today's `FXD3S_DOT3` path**, entered from the NV classifier (§5.4) with the primary colour taken as white (§5.6). TMU0 = the bump map with a per-draw ratio palette. Iterated alpha = the per-vertex flat-normal term. TMU0 alpha combine ×2. Blend `DST_ALPHA, ZERO`. (`fxsetup.c#L799-889`, `fxsetup.h#L701`) | Identical to ARB's bump pass. The NV expression equals `DOT3_RGBA`'s `4(a−½)(b−½)` clamped to [0, 1]. First order, with a flat palette for incoherent draws (§4.2). [S] [I] |
| P3, P5 | `dst.rgb += T0·V·T1·C1·dst.a` | TMU1: `T1 × C1`, with C1 as TMU1's constant. TMU0: `T0 × other`. FBI colour: `texture × iterated RGB` (V = vc), with `c_invert` for 1 − vc, or texture alone for V = 1. Blend `DST_ALPHA, ONE`; alpha masked. The ICD already maps a combine `CONSTANT` source to the per-TMU constant (`fxsetup.h#L304`, `#L654`). | Exact to 8 bits, less up to three truncating multiplies (1-2 LSB low each). Iterated vc is affine where a GeForce2's colour is perspective-correct, the same as ARB today. [I] |
| A | `dst.a = max(0, min(1, a·N)) × T1.a` | TMU0 = the bump map with a **plain** (not ratio) palette for the constant vector a: the existing draw-mode builder, with the "light texel" set to 255 × C0. TMU1 = falloff. TMU0 alpha = local × other. Blend ONE, ZERO. | Exact at 6-bit palette precision, within 4 LSB after one truncating multiply: a is the same for every pixel of every draw. DOOM 3 reads all normal maps through one shared palette (`fxd3pal.h`), so this table is built once. Its downloads go through the palette owner (§5.6). [I] |
| A, unit 0 unpaletted | the same | Every material without a bump stage gets the implicit `_flat` stage, and `r_skipBump` binds `_flat` in place of every bump map (`Material.cpp#L1711-1717`, `draw_nv10.cpp#L150-153`). `_flat` is a built-in 2x2 RGBA8 image (128, 128, 255, 255), `TD_HIGH_QUALITY` (`Image_init.cpp#L412-425`), and only `TD_BUMP` images are paletted (`Image_load.cpp#L271-275`). So there is no palette to build. TMU0 = the falloff (GL unit 1's texture); `_flat` itself is not sourced. FBI alpha = texture alpha × iterated alpha, with every vertex's alpha set to c in the render start, as the DOT3 vertex mode replaces `VB->ColorPtr[0]`. c = `min(1, max(0, a·exp(128, 128, 255)))` = 200/255, computed with the palette builder's own 8-bit arithmetic (`fxd3p_dot`, `fxd3pal.h#L143`). Blend ONE, ZERO. | Exact (8-bit) for `_flat`. For any other unpaletted map the same c applies: the flat normal's value, without the bump detail, as `FXD3S_DOT3V` does for P2. Reading the texel alpha (255) as if it were the dot would give `dst.a` = falloff, 28 % too bright. [S] [I] |
| P4 | `dst.a = min(1, 2·F·dst.a)` | §3.5 | approximate |

Summed over one interaction, with Lp the light projection and V the vertex-colour term:

`rgb += Lp·C1d·D·V·falloff·max(0, N·L̂) + Lp·C1s·S·V·min(1, 2·F·falloff·max(0, N·L̂))` [S]

### 3.3 The specular term F

With `x = (2·T1 − 1)·(2·T0 − 1)` ≈ N·Ĥ:
- `p = clamp(2x − 1)` (stage 0: scale ×2, bias −½, which applies before the scale);
- `q = max(0, p)²` (stage 1 alpha, inputs mapped by unsigned identity);
- `F = max(0, clamp(2q − 1))` (stage 1 output, then G's unsigned identity).

So `F = 8x² − 8x + 1` for x above `(1 + 1/√2)/2 = 0.8536`, and 0 below. [I, computed]

| angle between N and Ĥ | 0° | 5° | 10° | 15° | 20° | 21.1° | 25° | 30° | 31.4° |
|---|---|---|---|---|---|---|---|---|---|
| F | 1 | 0.970 | 0.880 | 0.737 | 0.547 | 0.5 | 0.321 | 0.072 | 0 |
| cos⁸ (for comparison) | 1 | 0.970 | 0.885 | 0.758 | 0.608 | | 0.455 | 0.316 | 0.282 |

- NV10's lobe follows cos⁸ out to about 15°, then falls faster and **cuts to zero at 31.4°**.
- The slope dF/dx is about 8 near x = 1. So x's quantisation, not F's, decides the banding.
- **The doubling is in the blend.** It gives `dst.a = min(1, F·dst.a + dst.a·F)`, so the specular
  includes falloff × N·L.
- Folding the ×2 into F is **not** equivalent. `min(1, 2F)·a` differs from `min(1, 2F·a)` whenever
  F > ½ and a < 1. Our blend unit does this natively (`fxsetup.c#L2515`, `#L2578`), so the design keeps
  the game's blend. [I]

### 3.4 Ways to produce F that were considered

The host model (Appendix C) uses 256 normals whose tilt matches r12's 19.6°. Its numbers are
**[I]**. "Energy kept" is the mean of our F over the mean of the exact F.

| option | how | model result | verdict |
|---|---|---|---|
| per-draw palette alone | `f(N_k·Ĥ0)` in the palette, one Ĥ0 per draw | No per-pixel shape. Two neighbouring draws whose Ĥ0 differ by 10° differ by up to about 0.33 in F along their shared edge (F(10°) = 0.88, F(20°) = 0.55). | rejected |
| **flat lobe** (`flat` mode) | TMU1: a projective table `f(z·Ĥ)` per pixel; no palette | exact for flat normal maps. On bumpy maps it is about 2× too bright at the highlight centre (mean F 0.84 against 0.44 for 0-20°) and has nothing past 31.4°. | first build (S4) |
| ratio × true lobe | table as above × palette `G_k = f(N_k·Ĥ0) / f(z·Ĥ0)` | 96-100 % of the energy for Ĥ0 within 20° of the normal. **30-42 % at 30°**, 0 at 40°: glints outside the flat lobe are lost. | superseded |
| **ratio × lobe set** (`ratio` mode) | as above, with the narrowest of four lobes (cut-offs 31.4°, 45°, 60°, 75°) for which `f_c(z·Ĥ0) ≥ ½`, so G ≤ 2 and a ×2 shift. No lobe qualifies once Ĥ0 is more than 50.4° from the normal (`f_75` = ½ there). From 50.4° to 75° the 75° lobe is used with G ≤ 4 and a ×4 shift (§3.5). | **91-100 %** of the energy for Ĥ0 from 0° to 50°; **91-98 %** from 55° to 70° with the ×4 rule, where clipping G at 2 would keep only 66-98 %. Mean error 0.000-0.074, set mostly by the spread of H inside the draw. | **proposed** |
| effective lobe | a table of the mean of f over the texture's normals, per pixel direction; no palette | mean-correct (0.440 against 0.443 for 0-20°; 0.202 against 0.200 for 20-40°). No bump detail. | the fallback for incoherent draws |
| `fold` | P4 not drawn. A per-vertex F (flat normal) is multiplied into P5's iterated colour. | no detail. Affine Gouraud on a lobe with slope 8: highlights smear or vanish on big triangles. | cheap mode (+1 pass) |
| residual correction pass | add a signed difference | needs signed results or max, which the combine units lack (r04 §4.5) | rejected |
| multipass basis sums (r04 T3) | N·Ĥ summed exactly in the frame buffer: 3 passes + 1 resolve | F is a non-linear function of N·Ĥ, which a frame-buffer sum cannot apply. The resolve also overwrites the destination alpha the game relies on. | rejected |
| CPU per-texel bake | r04 T7 | about 0.5-3 ms per light-surface (bake plus upload): r04 puts 300 light-surfaces at 100-800 ms a frame | rejected |

### 3.5 P4 as proposed

**TMU1: the lobe.**
- **Tables:** `T_c(u, v) = f_c(1/√(1+u²+v²))` over `(u, v) ∈ [−R_c, R_c]²`, where
  - `f_c(θ) = f(cos(θ·31.4°/c))` below c, and 0 above: the same curve, stretched to cut off at c;
  - `R_c = tan(min(c + 3°, 80°))`;
  - the outer ring of texels is 0.
- **Format:** 8-bit alpha, bilinear, clamped. 64x64 for the 31.4° and 45° lobes, 128x128 for the
  60° and 75° lobes. The four take 40 KB.
- **Lifetime:** built once per context and pinned against eviction. SLI replicates textures per chip
  (r04 §2).
- **Error:** the bilinear error differs per lobe, because R_c grows with c and a texel covers more
  angle. Worst case over the whole table, and where F > 0.1 [I, Appendix C]:

  | lobe | R_c | 64x64: max / F > 0.1 | 128x128: max / F > 0.1 | chosen |
  |---|---|---|---|---|
  | 31.4° | 0.685 | 2.98 / 0.67 LSB | 1.59 / 0.52 LSB | 64x64 |
  | 45° | 1.111 | 2.17 / 0.52 LSB | 1.25 / 0.50 LSB | 64x64 |
  | 60° | 1.963 | 1.63 / 1.00 LSB | 0.96 / 0.52 LSB | 128x128 |
  | 75° | 4.705 | 2.00 / 2.00 LSB | 0.68 / 0.68 LSB | 128x128 |

  - With these sizes every lobe stays within 0.7 LSB where F > 0.1. The worst error anywhere is
    3.0 LSB, at the 31.4° lobe's cut-off kink, where F is below 0.1.
  - At 64x64 the 75° lobe errs by 2 LSB at its own peak. Its texels span about 8° there. 128x128
    halves the span.
  - A 32x32 table would err by up to 7 LSB (the 75° lobe). The first draft's single figure, 0.5 / 2.7
    LSB, held only for one 31.4° table with R = 0.64.
- **Coordinates:** from each vertex's H (unit 1's 4-float array; w is ignored):
  `s = Hx/(2R) + Hz/2`, `t = Hy/(2R) + Hz/2`, `q = Hz`.
  - The TMU's per-pixel `s/q`, `t/q` is then the table position of `(Hx/Hz, Hy/Hz)`.
  - The coordinates are linear in H, so interpolating them perspective-correctly interpolates H the
    way the GeForce2 interpolates its cube coordinates. [I]
  - Where `Hz ≤ 0`, W clamping (`gtex.c#L2986-2988`) and the zero border give F = 0. That is right,
    because no lobe below 90° reaches there. (r04 §11 T5) [S] [I]

**TMU0: the bump detail.**
- **Texture:** the bump map, paletted through DOOM 3's shared palette. For the draw, the palette is
  replaced by `G_k = f(N_k·Ĥ0) / f_c(z·Ĥ0)`, where c is chosen by the rule below.
- **Lobe rule:**
  - Ĥ0 within 50.4° of the flat normal: the narrowest lobe with `f_c(z·Ĥ0) ≥ ½`. Then
    `G_k ∈ [0, 2]`; the palette holds G/2, with a ×2 shift.
  - Ĥ0 from 50.4° to 75°: the 75° lobe, with the palette holding `min(G, 4)/4` and a ×4 shift
    (r04 §4.1 allows shifts of 0, 1 and 2, `r04#L48`). `f_75` is at least ¼ out to 63.2°, so G is
    clipped only beyond that. The model keeps 91-98 % of the energy from 55° to 70°, against 66-98 %
    when G is clipped at 2. A fifth, 90° lobe would do as well, for another table. [I, Appendix C]
  - Ĥ0 beyond 75°: no ratio; the effective lobe (below).
  - The highlight energy in this band is small (mean exact F at most 0.015 in the model), but a
    glancing light on a shiny surface lands there.
- **Encoding:** each entry is written as an 8-bit value whose top six bits are `round(63·G_k/s)`,
  with s = 2 or 4 for the shift, so Glide's truncation keeps the rounded value. [I]
  - G = 1 cannot be exact. With s = 2, the 6-bit value 32 reads back as about 1.02 and 31 as about
    0.98, the same as today's ratio palette, whose flat entry is 0x80 (`fxd3pal.h#L195-213`). With
    s = 4, 16 reads back as about 1.02 and the step is twice as coarse. [I]
- **Builder cost:** about 1 µs, from the decoded-normals cache that P2 already keeps
  (`fxd3p_normals`, `fxd3pal.h#L252-280`). [S] [I]

**Combine and blend.**
- TMU0 alpha = local alpha (G/s) × other alpha (the lobe), shift ×s (×2, or ×4 in the 50.4-75°
  band). FBI alpha = texture alpha.
- RGB writes are off. The game's `DST_ALPHA, SRC_ALPHA` blend runs natively.

**Which mapping each draw gets.**

| draw | mapping |
|---|---|
| coherent (H spread ≤ 10°, §4.4), Ĥ0 within 50.4°, paletted bump, normalisation cube on unit 1 | ratio × lobe set, G ≤ 2, ×2 |
| the same, with Ĥ0 from 50.4° to 75° | 75° lobe, G ≤ 4, ×4 |
| incoherent, or Ĥ0 beyond 75° | effective lobe on TMU1. TMU0 unused, no palette. |
| unpaletted `_flat` (DOOM 3's generated flat map, §3.2) | true lobe, G ≡ 1: exact for a flat normal |
| any other unpaletted bump map | effective lobe from the 20° class table (below; r12's median tilt is 19.6°). There is no palette to carry G, and the ICD does not know the map's normals unless it reads its RGBA texels. NV10 forces normal compression (§1.1), so DOOM 3's own bump maps are paletted and this row is a defined fallback, not an expected path. [I] |
| unit 1 is not DOOM 3's normalisation cube (`fxcm_kind` ≠ NORM), or fewer than 3 texcoord components | defined fallback: source alpha 0 (§5.5) |

**The effective lobe.**
- The table is `E(u, v) = Σ_k w_k·f(N_k·Ĥ(u, v))`, weighted by the texture's palette-index histogram.
- The histogram is read once at upload: one pass over the index texels, about 50-100 µs for a
  256x256 map. [I]
- Exact would be one table per normal map (64x64 A8, 4 KB each), built at its first incoherent P4.
  That costs about 1 M evaluations of f per map. [I]
- To bound build time and texture memory, the first version uses four class tables instead. Each is
  built once from the shared palette, weighted by a tilt law (Rayleigh, medians 10°, 20°, 30° and
  40°). A map uses the class whose `E(0, 0)` is nearest its own. S5 measures whether per-map tables
  are worth their cost. [I]
- The same pass at upload stores each normal map's β_max, for the cull in §6.4. β_max is the largest
  tilt among the palette entries used by **any** mip level of the map, not just the base level.
  DOOM 3 box-filters each level from the RGBA image and palettises it separately
  (`Image_load.cpp#L660-707`, `#L113-176`), so a smaller level can use entries the base level does
  not. The pass skips index 255, the null normal (128, 128, 128) that `SetNormalPalette` reserves
  (`Image_init.cpp#L1300-1380`), because it has no direction.
- β_max is defined only for a paletted map. For `_flat` it is 0 (one known normal). For any other
  unpaletted map it is unknown, and the cull does not apply.

### 3.6 Precision against a GeForce2

| | GeForce2 (NV15) | ours, `ratio` mode |
|---|---|---|
| Ĥ | a 32x32-per-face, 8-bit normalisation cube | a per-pixel projective divide, exact up to the table's bilinear error |
| N | DOOM 3's 256-entry palette at 8 bits per channel. NV10 also forces `image_useNormalCompression 1` (§1.1), so the GeForce2 sees the same 256 normals. | the same 256 normals, but only through a per-draw ratio at Ĥ0 |
| x, p, q | 9-bit signed fixed point (spec issues, "precision") | not computed per pixel |
| F | 8-bit. Model: near the peak F moves in steps of about 8/255, giving only 5 distinct values between 0° and 10°. Visible banding. | Lobe table 8-bit and smooth (32 values over the same 10°). Ratio at 6 bits: steps of 0.032, ±1.6 %. One truncating multiply, then ×2 (output step 2/255). Above 50.4°: steps of 0.063 and ×4. |
| bump detail | per pixel, exact | per draw: exact at Ĥ = Ĥ0, first order elsewhere |
| doubling blend | 8-bit frame buffer | the same, native. Two truncating products, up to 2 LSB low. |
| model mean error against exact F (coherent, H spread 2-8°) | 0.001-0.014 | 0.002-0.074 |
| model energy kept, Ĥ0 at 0-50° | about 100 % | 91-100 % |
| model mean error / energy kept, Ĥ0 at 55-70° | error 0.000-0.001 | error 0.000-0.004; 91-98 % kept (×4 rule) |

Where we differ from a GeForce2:
- **Smoother peaks.** We have no banding; NV15's x-quantisation bands.
- **Coarser bump detail**, worst on large draws in which H turns.
- **A ±2 % bias at flat normals**, from the 6-bit ratio.
- The GeForce 256 bug with final-combiner RGB above 2 (spec, "NVIDIA Implementation Details")
  cannot arise in these programs: no final RGB here exceeds 1.

---

## 4. The per-draw vectors

### 4.1 Where they come from

- **L (P2):** the light-vector cache. For each vertex the interaction uses, it holds the vector to the
  light in the vertex's tangent frame (dot with tangent 0, tangent 1 and the normal), not normalised.
  12 bytes per vertex. [S `tr_light.cpp#L75-131`, `idlib/math/Simd_Generic.cpp#L2716`]
- **H (P4):** written by `R_SpecularTexGen`. For each used vertex:
  `normalize(to light) + normalize(to viewer)`, not renormalised (length 0 to 2), in the tangent
  frame, with w = 1. 16 bytes per vertex. [S `tr_light.cpp#L302-363`, `Simd_Generic.cpp#L2750`]
- **Only vertices that the index list references are written.** Both arrays start as stack buffers,
  and an unreferenced entry keeps whatever the stack held. The whole buffer, garbage included, is then
  copied into the vertex cache. If that allocation fails, the surface is dropped.
  [S `tr_light.cpp#L90-96`, `#L313-319`, `idlib/math/Simd_Generic.cpp#L2752-2760`, `tr_light.cpp#L694-699`].
  The SSE versions, which the Athlon runs, build the same index mask before writing
  (`idlib/math/Simd_SSE.cpp#L15556-15562`, `#L15984-15990`). [S]

### 4.2 What today's DOT3 path does with L

- **Mean direction:** `fxd3_mean_dir` averages up to 32 unit vectors, sampled at regular **slot**
  intervals over the whole transformed range `[0, VB->Count)`. [S `fxdoom3.h#L536-562`]
- **Coherence:** a draw is coherent when `|Σ|/n ≥ ½` (`fxdoom3.h#L473`). That is a loose test: it
  accepts spreads of roughly 60-90°. [S] [I]
- **Palette key:** the cube texel at the mean direction. [S]
- **Vertex mode, the default** (`fxsetup.c#L799-889`): [S]
  - Iterated alpha = each vertex's own flat-normal term, `max(0, z/|L|)` (`fxd3p_vertex_terms`,
    `fxd3pal.h#L348`).
  - The palette holds each normal's term divided by the flat normal's, halved (`fxd3p_build_ratio`,
    `fxd3pal.h#L195-213`). The TMU0 alpha combine doubles it back (`fxsetup.h#L701`).
- **The correction is first order:**
  - The cosine varies per vertex. It is affine on the VSA-100 (r04 §4.5).
  - The bump detail is per draw.
  - The result is exact where L is constant over the draw, or where the normal is flat.
- **Incoherent draws** get the flat palette (every entry 1.0) and the per-vertex term alone.
- **On a big triangle near a light,** the interpolated term reads 0.73 of the per-pixel value.
  `RETROGL_LIGHTSPLIT` cuts such triangles, at −5 to −12 % fps. [M CHANGELOG 0.1.100]

### 4.3 L under NV10: unchanged

- P2 reads the same arrays and the same cube as ARB's bump pass. It reuses the `FXD3S_DOT3` path.
  Two of its inputs come from NV-specific code: the state, because `fxd3_classify` keys on an ARB
  texture environment that NV10 never sets (§5.4), and the primary colour, which NV10 leaves black,
  so P2 takes it as white (§5.6).
- **This is deliberate.** The A/B against ARB then isolates the specular, the texture matrices and the
  vertex colour.

**A latent issue to fix separately: sample through the index list, not over slots.**
- Unreferenced slots hold stack garbage (§4.1). [I]
- A garbage entry with a finite value biases the mean, and can flip the coherence test.
- An Inf entry makes the sum NaN. A NaN entry is skipped, because `l2 > 1e-12` is false for NaN.
- P4 samples through the indices (`VB->Elts`) from the start. For the ARB path the fix is its own
  measured change, not part of this work.

### 4.4 H for P4

- **Mean:** `Ĥ0 = normalize(Σ normalize(H_i))` over at most 32 **referenced** vertices, sampled
  through the index list.
- **Spread:** α = the largest angle between Ĥ0 and the H of **every** referenced vertex, not just the
  sampled ones. θ0 is the angle between Ĥ0 and the flat normal z.
  - The cull of §6.4 needs this. A vertex the 32 samples miss can hold the H furthest from Ĥ0: DOOM 3
    writes every referenced entry (§4.1), and big draws have hundreds.
  - Each referenced vertex is visited once, through a byte mask built from the index list; the
    unreferenced slots hold stack garbage and are never read.
  - The pass tests α against the two thresholds that matter rather than computing it: t = 10° for
    coherence, and for the cull `t = min(θ0 − β_max − 33.4°, 89°)` (§6.4). For t < 90° the test
    `Ĥ0·H ≥ cos(t)·|H|` becomes `d ≥ 0` and `d² ≥ cos²(t)·|H|²`, with `d = Ĥ0·H`: no square root.
  - A short H keeps its direction and counts like any other. A zero-length, Inf or NaN H fails both
    tests, which makes the draw incoherent and uncullable. The test is written so that NaN fails.
- **Cost:** the Ĥ0 sample is about 32 × (one square root and about 10 other operations), under 1 µs.
  The spread pass is about 1 µs at 60 referenced vertices and about 8 µs at 500 (§6.2). [I]
- **Why α and not `|Σ|/n`:** F is sharp (slope 8), so a draw counts as coherent only when α ≤ 10°.
  The model's error grows from 0.02 at a 2° spread to 0.07 at 8° (Appendix C). The 10° threshold is a
  tunable, set by the picture gate. [I]

### 4.5 When the vectors in a draw disagree

| option | what | cost | quality | verdict |
|---|---|---|---|---|
| one Ĥ0, ratio × lobe set | coherent draws | 1 palette | 91-100 % of the energy [I] | default for coherent draws |
| **split after one T&L** | Group the triangles by the cell of `(Hx/Hz, Hy/Hz)` at each centroid. Draw each group from the **same** transformed vertex buffer with its own palette. | about 4-6 µs per extra group: a palette download and a draw call. T&L is not repeated. [I] | each group coherent | lever (S7). Depends on in-order palette writes (r04 §15 Q1). |
| residual | a correcting second pass | | needs signed results or max | rejected |
| flat, G ≡ 1 | true lobe only | no palette | exact for flat maps, too bright on bumpy maps | `flat` mode, and unpaletted bump maps |
| **effective lobe** | the class table of §3.5 | no palette | mean-correct, no detail | **fallback for incoherent draws** |

### 4.6 Against the 18 % figure

- 18 % of DOT3 draws (L) fall back to the flat palette today, losing bump detail on skinned or curved
  models. [M `docs/remaining-work.md`, "Picture and features"]
- **For P2, NV10 changes nothing.**
- **For H there is no measurement.** H turns with the tangent frame just as L does. The 10° rule is far
  stricter than `|Σ|/n ≥ ½`. So the incoherent share for H is probably higher than 18 %. [I]
- **The consequence is milder.**
  - An incoherent P4 still gets a per-pixel, correctly placed and on average correctly bright
    highlight. It loses only the bump modulation inside it.
  - An incoherent P2 gets only the Gouraud flat cosine.
- S5 counts both shares (`nv10 totals:` in §5.1).

---

## 5. ICD integration

### 5.1 Switch, scope, logs and recorder

**`RETROGL_NV10`**, read once in `fxDoom3ReadSwitches` (`fxsetup.c#L479`):

| value | meaning |
|---|---|
| unset, `0`, `off` | not advertised (default) |
| `flat` | advertised; P4 uses the true lobe with G ≡ 1. The first build (S4). |
| `ratio` | advertised; P4 uses the lobe set and ratio palette, with the effective lobe for incoherent draws (S5) |
| `fold` | advertised; P4 is not drawn, and a per-vertex F goes into P5 |
| `nospec` | advertised; P4 and P5 add nothing. A cost and picture arm: NV10 without specular. |
| `1`, `on` | the mode the `.124` gate picks; `flat` until then |
| anything else | logged as unknown and treated as off, as `fxdm_offon` does (`fxdoom3.h`) |

**Scope.** The extension appears only when all three hold:
- the process is inside `RETROGL_EMULATE`'s scope (`fxsetup.c#L483-485`);
- `RETROGL_CUBEMAP` advertises cube maps;
- `RETROGL_DOT3` advertises DOT3.

**Capability markers** in `fxcaps.h` (`RETROGL_NV10=0`, `=flat`, `=ratio`, `=fold`, `=nospec`, default
`0`), as `RETROGL_LIGHTSPLIT` has (CHANGELOG 0.1.100).

**Log lines:**
- `nv10: mode <m>, scope <exe>` at context creation.
- `nv10 totals: …` at exit. It gives draws per kind (P1, P2, P3/P5, P4 by lobe or fallback, A), and
  unknown programs (the first 8 logged with a hash). It also gives incoherent-H and incoherent-L counts,
  culled interactions and skipped P5s. Four more counts guard the shared ICD state:
  - palette downloads per owner: DOT3, NV G, NV ambient, and global-palette restores (§5.6);
  - P2 draws drawn with the primary colour forced white (§5.6), apart from `fxd3_tinted`;
  - classifier cache misses (§5.4);
  - `soft`: draws under combiners that raised a software-fallback bit and were converted (§5.5).
    It must read 0 in DOOM 3.

**`RETROGL_NV10_TRACE=<file>`**, off by default, records every combiner call with its arguments, and
each draw's kind and reason. It is the source of the live fixture (S0e).

### 5.2 Entry points and state (core Mesa)

- **New module `main/nvcombine.c` (+ `.h`), our own code, MIT.** Mesa 6.2 has the dispatch slots
  and nothing else (§1.2). Per context it holds:
  - the enable; the number of general combiners; the colour-sum clamp;
  - constants 0 and 1, clamped to [0, 1] when set;
  - for each of the 2 stages and each portion: 4 inputs (input, mapping, component) and the outputs
    (`ab`, `cd`, `sum`, scale, bias, `abDot`, `cdDot`, `mux`);
  - the 7 final-combiner inputs;
  - a **serial** that a real change increments. It tells the matcher when to recompute its cache key
    (§5.4). It is not itself a cache key: DOOM 3 changes the program on every pass.
- **The limit is 2 general combiners**, as on NV1x hardware. The initial state is the spec's state
  table:
  - RGB inputs: A = `PRIMARY` id, B = `ZERO` inv, C = D = `ZERO`.
  - Outputs: `DISCARD`, `DISCARD`, sum to `SPARE0`.
  - Final: A = fog alpha, B = `SPARE0` + secondary, C = fog RGB, D = E = F = `ZERO`, G = `SPARE0`
    alpha.
- **The 13 entry points** are listed in Appendix A. Wire the 7 setters and 6 getters into the exec
  table.
- **Hooks into existing files:**

  | file | change |
  |---|---|
  | `main/extensions.c` | the flag and the name. The driver turns it on (§5.1). |
  | `main/enable.c` | `GL_REGISTER_COMBINERS_NV` in set-enable and `IsEnabled`; `INVALID_ENUM` while the extension is off |
  | `main/get.c` | `REGISTER_COMBINERS_NV`, `NUM_GENERAL_COMBINERS_NV`, `COLOR_SUM_CLAMP_NV`, `CONSTANT_COLOR0_NV`, `CONSTANT_COLOR1_NV` and `MAX_GENERAL_COMBINERS_NV`, in all four Get forms |
  | `main/attrib.c` | the enable goes with `GL_ENABLE_BIT` and `GL_TEXTURE_BIT`; everything else with `GL_TEXTURE_BIT`, per the spec's state tables |
  | `main/dlist.c` | compile the setters into lists. Getters run at once. Precedent: `EXT_stencil_two_side`, `dlist.c#L4528`. NV10 never uses display lists (the cvar for them is NV20's, `RenderSystem_init.cpp#L151`). A host test still covers them. |

- **New-state and flush.**
  - A real change flushes vertices, raises `_NEW_TEXTURE` and bumps the serial.
  - **A call that changes nothing returns before any flush.** DOOM 3 re-issues the whole program on
    every pass: 5-14 calls per pass, about 50 per standard interaction. That is about 20 thousand
    calls in an average frame and 40 thousand in the r14 frame. [I, from §2]
  - At about 10-20 ns per redundant call that is 0.2-0.8 ms a frame; a flush or re-validate on each
    one would cost far more. [I]

### 5.3 Errors and queries

| case | error | source |
|---|---|---|
| `NUM_GENERAL_COMBINERS` below 1, or above the limit | `INVALID_VALUE` | spec, Errors |
| **the spec text also rejects a value *equal* to the limit** | **accept it.** NV1x drivers do, and DOOM 3 sets 2 = the limit in P4 and the ambient pass. A test pins "2 accepted, 3 rejected". | spec, Errors [I] |
| `componentUsage` RGB on the alpha portion; BLUE on the RGB portion; ALPHA usage of FOG | `INVALID_OPERATION` | spec |
| dot-product flags on the alpha portion | `INVALID_VALUE` | spec |
| scale ½ or ×4 together with bias −½ | `INVALID_OPERATION` | spec |
| two of `ab`, `cd`, `sum` naming one register other than `DISCARD` | `INVALID_OPERATION` | spec |
| final E, F or G given `E_TIMES_F` or `SPARE0_PLUS_SECONDARY`; final A given `SPARE0_PLUS_SECONDARY`; G with RGB usage; BLUE usage on final A-F; alpha usage of `E_TIMES_F` or `SPARE0_PLUS_SECONDARY` | `INVALID_OPERATION` | spec |
| an enum outside the tables | `INVALID_ENUM` | GL convention |
| any call between `glBegin` and `glEnd` | `INVALID_OPERATION` | GL convention |
| any call while the extension is off | `INVALID_OPERATION`, and nothing changes | design choice [I] |

### 5.4 The matcher

**Where it runs.** In `fx_check_IsInHardware` (`fxdd.c#L2266`), in the place of the
`fxd3_classify` block (`#L2311-2324`): after the render-mode and stencil checks (`#L2274-2306`),
before the draw-buffer, blend, logic-op and colour-mask checks (`#L2329` onward), which then run for
NV draws exactly as for any other. When combiners are enabled, the NV classifier decides, and
`fxd3_classify` (`fxdd.c#L2163`) is not asked. The block is entered whenever combiners are enabled,
not only when a cube or a DOT3 environment is bound. [S] [I]
- **The classifier must replace `fxd3_classify` under combiners, not follow it.** `fxd3_classify`
  claims a cube on unit 1 under any non-DOT3 environment for face mode (`FXD3S_CUBE`).
  [S `fxdd.c#L2163-2234`] Under NV10, unit 1's texture environment is whatever was left behind
  (typically `MODULATE`). Face mode would then draw P2 and P4 as a cube-face modulate, which is
  wrong. [I]
- **It must also set P2's state itself.** `fxd3_classify` reaches `FXD3S_DOT3` only when unit 1's
  environment is DOOM 3's ARB DOT3 combine (`fxd3_unit_doom3_dot3`, `#L2173`), which NV10 never sets.
  For `BUMP_L` the classifier repeats that branch's other decisions: `FXD3S_SKIP` under
  `RETROGL_DOT3=skip`; `FXD3S_DOT3` for a paletted map; `FXD3S_DOT3V` for an unpaletted one in the
  vertex mode, `FXD3S_SKIP` otherwise (`#L2176-2201`). It does not apply `fxd3_state_served`'s
  environment test (`#L2187-2194`): under combiners unit 0's environment is a leftover (§5.6). [S] [I]
- **The texture-target rules must exempt the NV kinds.** Two rules send a draw to software when a unit
  holds anything but a 1D or 2D texture. Unit 0's (`#L2386-2388`) exempts only face mode on unit 0.
  Unit 1's (`#L2402-2405`) exempts only `FXD3S_DOT3`, `FXD3S_DOT3V` and face mode on unit 1. P4's
  normalisation cube on unit 1 would hit the second rule and fall to swrast, which has no combiners.
  Both rules exempt every `FXD3S_NV_*` state. [S] [I]
- **The texture-environment checks are skipped under combiners**: `fxcb_unit_served`
  (`#L2393-2397`) and the environment-mode rules after `#L2405`. The spec says enabling the combiners
  bypasses the texture environment, colour sum and fog (`NV_register_combiners.txt#L102-107`), so a
  leftover environment must not decide anything. [S]
- **A fallback that remains is converted, never taken.** If any check still returns a fallback bit
  while combiners are enabled (other than `FX_FALLBACK_RENDER_MODE`, which draws no fragments), the
  draw becomes `FXD3S_NV_ZERO` when it writes alpha only and a counted drop when it writes RGB. This
  is how `fxCheckIsInHardware` already turns a face-mode draw that needs software into a drop before
  T&L (`fxtris.c#L1801-1805`). The `soft` count of §5.1 records each one. [S] [I]

**What it does.** Pure C in a new `fxnv10.h`, so a host test can pin it:
1. **Needed outputs**, from the colour mask: an alpha-only pass needs final G; an RGB-only pass needs
   final A-D.
2. **Liveness.** Walk back from those outputs: final inputs, then the registers, then the stage output
   that last wrote each register, then that stage's inputs. Inputs of products that never reach an
   output are dead. This covers P4's stage-1 RGB, P2's stage-0 C and D, and P1's final A-D.
3. **Expressions.** Build a small expression for every live value. The leaves are `TEX0` and `TEX1`
   (RGB, alpha or blue), `PRIMARY`, `C0`, `C1` and `ZERO`; the operations are the mappings, product,
   dot, sum, scale/bias and the **stage-output clamp**. Every general-combiner output is clamped to
   [−1, 1] (`NV_register_combiners.txt#L62`, `#L802-807`), so the builder puts a clamp node on every
   stage output. Normalise the expression: A with B and C with D commute, ×1 folds away, and a clamp
   folds away only when its argument provably stays inside [−1, 1]. That holds for one product of two
   mapped inputs with scale 1 and no bias. It does not hold for a dot product (up to 3), a sum (up to
   2) or any scale or bias.
4. **Compare** with the five canonical forms below.
5. **Cache** the result, keyed by its structure. [I]
   - The serial cannot be the key. DOOM 3 changes the program on every pass, so a serial-keyed cache
     would almost never hit, and the full classification would run for every one of the about 2,100
     passes in an average frame (about 4,060 in the r14 frame). The serial also does not cover the
     colour mask, which decides the needed outputs (step 1).
   - **The key** packs the colour mask, the number of general combiners and the live structure that
     step 2 leaves: each live input's register, mapping and component, each live output's register,
     scale, bias and dot or mux flags, and the live final inputs. Constant values are not in it: C0 and
     C1 are per-draw data that the setup reads, not part of the kind.
   - **8 entries**, recomputed only when the serial or the colour mask changes. DOOM 3's NV10 back end
     yields about 7 keys: A, P1, P2, P4, and P3/P5 with each of the three V variants.
   - Per draw, only the texture targets and the cube's kind are checked.

`clamp(v) = max(−1, min(1, v))`. The forms keep every clamp the spec applies; the folded ones are
noted.

| kind | live expression | write mask | unit 0 | unit 1 |
|---|---|---|---|---|
| `FALLOFF` (P1) | `G = TEX0.a` (no stage: final G reads the texture register) | alpha | 2D | any (dead) |
| `BUMP_L` (P2) | `G = max(0, clamp(exp TEX1 · exp TEX0))`, through `SPARE0.b` | alpha | 2D (paletted, as today) | normalisation cube |
| `SPEC` (P4) | `G = max(0, sb(max(0, sb(exp TEX1 · exp TEX0))²))`, where `sb(v) = clamp(2v − 1)`. Each sb is a stage output: bias −½, then ×2, then the stage's clamp. The inner one is stage 0's dot; the outer one is stage 1's product of two unsigned-identity values. | alpha | 2D | normalisation cube, 3-4 components |
| `AMB` (A) | `G = max(0, clamp(exp C0 · exp TEX0)) × TEX1.a`. The stage-1 alpha product of two [0, 1] values folds its clamp. | alpha | 2D | 2D |
| `COLOR` (P3, P5) | `rgb = TEX0 × V × TEX1 × C1`, with V ∈ {`PRIMARY`, 1 − `PRIMARY`, 1}. Each stage output is one product of two unsigned inputs, so every clamp folds. | RGB | 2D | 2D (projective) |

- **The clamps match the hardware mapping.** P2's and A's palettes go through `fxd3p_dot`, which
  clamps the dot to [0, 1] (`fxd3pal.h#L143-151`). In the forms, the stage clamp gives the upper bound
  and the final unsigned identity the lower one. Without the clamps, the forms disagree with `nvref`
  whenever a dot exceeds 1, which random register inputs reach easily (S2). [S] [I]

- The kind does not depend on the blend. The blend is recorded only for the P5-skip logic (§6.4) and
  is drawn by the existing blend code.
- Each kind sets a new state for the rest of the ICD:
  - `FXD3S_NV_FALLOFF`, `FXD3S_NV_SPEC`, `FXD3S_NV_AMB`, `FXD3S_NV_COLOR`;
  - plain `FXD3S_DOT3` (or `DOT3V`, or `SKIP`, as above) for P2, so today's code runs, with the two
    input changes of §5.6: a white primary colour and an owned palette;
  - `FXD3S_NV_ZERO` for the defined fallback.
- They are served by a dedicated texture and combine setup, a render-start hook next to
  `fxd3PaletteForDraw` in `fxCheckTexSizes` (`fxvb.c#L673-719`), and the existing emit paths.
- **P4's render start replaces `VB->TexCoordPtr[1]`** with the (s, t, 0, q) of §3.5. That is how
  `fxd3PaletteForDraw` replaces `VB->ColorPtr[0]` today. The clipper then interpolates the new
  coordinates, and the projective emit (`SETUP_PTEX`) carries them to TMU1. [S `fxsetup.c#L873-880`]
  [I]

### 5.5 Defined fallbacks: never silent garbage

| case | action | what it looks like | counted as |
|---|---|---|---|
| unknown program, alpha-only pass | Draw with **source alpha 0** under the game's own blend. ONE, ZERO writes 0. `DST_ALPHA, ZERO` gives 0. `DST_ALPHA, SRC_ALPHA` gives 0. | The light adds nothing for that surface: no diffuse after a bad P1 or P2, no specular after a bad P4. | `unknown`, with the program's hash logged |
| unknown program, RGB pass | drop the draw | adds nothing | `unknown` |
| P2 with an unpaletted bump map | as today: the vertex term only (`FXD3S_DOT3V`) in the vertex mode, dropped otherwise; set by the NV classifier (§5.4) | as ARB | today's counters |
| A with an unpaletted map | the constant c of §3.2 as iterated alpha | exact for `_flat`; without bump detail for any other map | per reason |
| P4 fallbacks | true lobe or effective lobe (§3.5). Source alpha 0 when unit 1 is not the normalisation cube. | as §3.5 | per reason |
| anything that would reach swrast | never: swrast has no combiners. The classifier exempts the NV kinds from the texture-target rules and skips the environment checks; any fallback bit that remains becomes `FXD3S_NV_ZERO` (alpha-only) or a drop (RGB), before T&L (§5.4). | as an unknown program | `soft` |

### 5.6 Interplay with existing features

| feature | interplay | design |
|---|---|---|
| cube face mode (default in DOOM 3's scope since 0.1.99) | would claim P2 and P4 | Under combiners the NV classifier replaces `fxd3_classify` (§5.4). NV mode never samples the cube, so no face textures are uploaded for it. |
| `RETROGL_DOT3` (`vertex`, `draw`, `skip`) | P2 is `FXD3S_DOT3` | It changes P2 as it changes ARB's bump pass, with the primary colour forced white (next row). |
| the primary colour and unit 0's environment during P2 | NV10 never calls `glColor`: its only colour call is the vertex colour pointer (`draw_nv10.cpp#L102`), and P1 and P2 disable the colour array (`#L214`, `#L261`). So P2 sees the colour the depth fill left: black with alpha 1, or with a perforated stage's alpha (`draw_common.cpp#L420-493`). ARB sets white before its passes (`draw_arb.cpp#L102`). Unit 0's environment is also whatever the last material pass left. | The DOT3 code assumes white and `MODULATE`. The `draw` mode multiplies by the primary alpha, and `fxd3_state_served` tests unit 0's environment (`fxdoom3.h#L690-719`). Under combiners P2 substitutes a white primary in its render start, as the vertex mode already replaces `VB->ColorPtr[0]` (`fxsetup.c#L799-889`), and treats the environment as `MODULATE`. Such draws are counted on their own, not in `fxd3_tinted` (`fxsetup.c#L816-817`), which would otherwise count every NV P2. [S] [I] |
| the TMU palette | P2, P4's G table and A's table all use TMU0's one palette, and today's helpers own it | One owner, below. |
| two-sided stencil | shadows run outside the combiner enable | none |
| `RETROGL_LIGHTSPLIT` | cuts P2's triangles, which are `FXD3S_DOT3` with the normalisation-cube term (`fxd3_vterms_norm`) | Unchanged for P2. P4 does not need it: its lobe is per pixel. |
| TNL reuse (impl-tnlreuse) | a surface now takes 5 passes instead of 3 | It keys only buffer-object vertices, and DOOM 3 gets none by default (`RETROGL_VBO=doom3`, CHANGELOG 0.1.95), so by default it does nothing. With both switches on, its key must include the NV kind, because P4 rewrites TMU1's coordinates. Test in S3. |
| VBO withholding | the H array is a per-frame allocation either way | none |
| texture matrices | Mesa's texture-transform stage is in the pipeline (`fxdd.c#L1718-1724`) | **gain:** the P2 and P4 bump matrices and the P3/P5 stage and light-stage matrices now apply. ARB binds the bump and diffuse images without their stage matrices (`draw_arb.cpp#L164`, `#L233`). |
| vertex colour × light colour | P3 and P5 multiply V by C1 | **gain:** ARB sends either the vertex colour or the light colour, not both (`draw_arb.cpp#L213-228`). |
| destination alpha after the last interaction | NV10 leaves `2F·falloff·N·L`, where ARB leaves `falloff·N·L` | It reaches later material stages that blend with `DST_ALPHA`. The same happens on a GeForce2. |

**The TMU palette has one owner.** [S] [I]
- **Today's record.** `fxd3_ensure` and `fxd3_download` record what TMU0's table holds: `d3palInHw`,
  `d3palKey`, `d3palSrc`, `d3palGen` and the 6666 copy `d3palHw` (`fxsetup.c#L590-660`).
  `fxd3p_prepare` keeps the table when the key matches, and sends when the table is not the same at
  6666 precision (`fxd3pal.h#L299-325`). At texture setup, `fxd3_palette_for_setup` ensures the last
  DOT3 key for a DOT3 draw, and for any other paletted texture puts the global palette back
  (`fxsetup.c#L669-693`).
- **Reused as they are, these helpers make 4 downloads per specular interaction.** The NV setup
  sources P2's and P4's paletted bump map through the same per-TMU setup, which calls
  `fxd3_palette_for_setup` (`fxsetup.c#L1412`, `#L1458`, `#L1911-1912`). Per interaction:
  1. P4's setup restores the global palette: its bump map is paletted and its state is not DOT3;
  2. P4 sends its G table;
  3. the next P2's setup finds no DOT3 key in the table and re-sends the last one;
  4. P2's render start sends its own key.

  ARB's bump pass makes 1 download, and the budget of §6 allows 2. At about 4 µs each, the 2 extra
  cost about 8 µs per interaction, about 3 ms a frame.
- **And the picture can go wrong.** If the NV code sent its tables without updating the record, the
  record would still name the last DOT3 key. The next P2 would then find "same key, in the table" and
  keep a G table as its DOT3 palette.
- **The design:**
  - Every table that goes into TMU0's palette, DOT3, P4's G and A's, goes through the one record. The
    key gains a kind tag, so a DOT3 key never matches a G or ambient key. `d3palHw` always holds what
    was sent.
  - The global-palette restore is skipped for the NV kinds: their unit-0 texture is sourced with an
    NV table, never with the global palette.
  - P2's setup does not send when the table holds an NV table. Its render start sends the draw's key,
    as it does today. When the render start finds no light (`fxd3_noL`, `fxsetup.c#L826`), it sends
    the last DOT3 key itself, so the draw never runs on a G table.
  - The counters split downloads by kind (§5.1).
- **Result:** 2 downloads per specular interaction (P2's key and P4's G table), as §6 assumes. Tested
  in S3 and S5 (§7).

### 5.7 SLI and AA

- **cfg 5 (4 chips, no AA) is the design target.**
  - SLI snooping sends each palette download and the lobe tables to every chip once (r04 §2, §5.2).
  - Destination-alpha blending is local to each chip.
  - Nothing in this design reads the frame buffer back.
- **cfg 7 (4x AA):** every triangle is issued twice per chip (r04 §9), so the extra passes double their
  chip-side setup. The CPU side is unchanged.
  - `vcrctl fbshot --clut` is refused under multi-chip AA, so pictures are checked at cfg 5.
  - AA rounds run only through `scripts/benchmarks/v56k_aa_round.py`.

---

## 6. Cost

### 6.1 Anchors

| anchor | value | label |
|---|---|---|
| demo1 | 2,148 frames | [M] r12 §1 |
| ARB, 640x480, bump skipped against bump on | 13.3 against 12.1 fps (0.1.93); 13.5 against 11.6 (0.1.94 round A) | [M] CHANGELOG |
| ARB today | 12.0-12.2 fps at 640x480, 9.5-9.6 at 1024x768 (0.1.95-0.1.104) | [M] CHANGELOG |
| bump passes per run | 794,785 drawn, 107,406 dropped (unpaletted), 790,099 palette downloads: about 370 + 50 a frame | [M] CHANGELOG (1024x768 run) |
| one DOT3 pass | 20-33 µs | [I] the bump-on cost (7.5-12.1 ms a frame) over about 370 draws a frame |
| one palette download | about 4 µs | [I] from 0.1.94's `nodl` arm (11.6 against 11.8 fps); r04 §5.2 estimates 6-15 µs |
| profile at about 80 ms a frame | ICD 42.7 % (34.2 ms); Glide triangle setup 9.3 % (7.4 ms); game 29.3 % (23.4 ms); ICD transform 4.8 %, clip 7.2 %, emit 5.6 %, texgen 1.9 % | [M] r07 |
| one traced frame (300 in) | 2,508 draws; 812 interactions × 2 passes (no bump then) | [M] r14 |
| specular maps | 315 of 334 lit materials; 94.5 % of world triangles | [M] r12 |

### 6.2 Per pass

| work | estimate | basis |
|---|---|---|
| P4 | 20-35 µs | a DOT3 pass with its palette, plus TMU1 coordinates (about 3 ns × about 60 vertices) and the Ĥ0 sample (under 1 µs) [I] |
| P4's spread pass (§4.4) | about 1 µs at 60 referenced vertices, about 8 µs at 500 | a reference mask over the index list (1-2 ns per index), then a dot product and a squared compare per referenced vertex, with no square root (about 7 ns) [I] |
| P5 | 15-25 µs | like ARB's diffuse pass. r07's average draw costs about 17-20 µs in ICD + Glide + kernel. [I] |
| per specular interaction | +35-60 µs | [I] |
| palette downloads | 2 per specular interaction with one owner (§5.6), as budgeted above | 4 with today's helpers reused as they are: about 8 µs more per interaction [I] |
| matcher, per pass | 0.1-0.3 µs on a cache hit; 1-3 µs on a miss | the structural key of §5.4. About 2,100 passes in an average frame: 0.2-0.6 ms. A serial-keyed cache would miss on almost every pass and cost 2-6 ms a frame. [I] |
| `R_SpecularTexGen` in the game | about 1 ms a frame | about 400 interactions × about 60 used vertices × about 30 ns, plus copying the 16-byte arrays [I] |
| P1, P2, P3 | as ARB today | P3's texture matrices add Mesa's transform stage only where a matrix is set [I] |
| ambient lights | one pass fewer than ARB (A replaces P1 + P2) | negligible in demo1 [I] |

### 6.3 Frame estimate (inferred)

About 400 specular interactions per average frame (94 % of about 420 bump passes).

| case | 640x480 | 1024x768 |
|---|---|---|
| ARB today | 12.1 fps (82.6 ms) [M] | 9.6 fps (104 ms) [M] |
| NV10 `ratio` or `flat`, no levers | +15-25 ms for the passes, plus 0.6-1.4 ms for the matcher and the spread pass → **9.2-10.2 fps** | the bump pass cost 1.6× more at 1024x768 in 0.1.93 (12.2 against 7.4 ms), so +23-38 ms, plus the same 0.6-1.4 ms → **7.0-7.8 fps** |
| NV10, cull fires on 10-30 % of specular interactions | **9.4-10.7 fps** | |
| NV10 `fold` (+P5 only, plus per-vertex F) | **10.5-11.2 fps** | |
| the r14 frame (812 interactions, about 770 specular) | +28-49 ms on that frame | |

- The "about 80 ms" often quoted with the r14 frame is the demo's average frame time (11.2-12.8 fps
  across releases), not that frame's own. Its 812 interactions are about twice an average frame's
  (about 420), so the estimate above works from the demo averages, and the r14 row gives that one
  frame's increment. [I]
- `ratio` and `flat` differ by one palette build and download per P4: about 5 µs, or 2 ms a frame. [I]
- The figures assume the integration of §5.4-§5.6. Reusing the palette helpers as they are adds about
  3 ms a frame (§5.6). A serial-keyed matcher cache adds 2-6 ms instead of 0.2-0.6 ms (§5.4). An NV
  draw that fell to swrast would not be slow but wrong, which §5.4 rules out. [I]
- cfg 7 adds chip-side triangle setup for every extra pass. It matters only where the chips, not the
  CPU, are the limit. [I]

### 6.4 Speed levers

| lever | exact? | saves | expected [I] |
|---|---|---|---|
| **F ≡ 0 cull.** Skip P4 and its P5s when every pixel's F is 0. The angle between z and Ĥ0, less the spread α and the texture's β_max, bounds the angle between any used normal and any Ĥ of the draw from below. When that bound is at least 31.4° (f's own cut-off) plus a 2° margin, the exact F is 0 everywhere. The bound holds only under four conditions, each required: **(1)** α covers every referenced vertex, not the 32 samples that give Ĥ0 (§4.4); **(2)** α < 90°, because only then is the cone around Ĥ0 convex, so the clipper's and the rasteriser's blends of vertex H stay inside it; **(3)** β_max covers every mip level's indices, without the null entry 255 (§3.5); **(4)** the map is paletted, or is `_flat` (β_max 0): any other unpaletted map is never culled. A zero-length, Inf or NaN H anywhere in the draw also prevents the cull. Bilinear filtering cannot break the bound: x is linear in N, so a filtered normal's x never exceeds its texels'. | Colour exact. The final destination alpha differs (§5.6). | P4 + P5 | Small for bumpy maps, because β_max (the most tilted normal in use) is often large. Perhaps 10-30 %; S5 measures it. |
| **P5 partner skip:** after a culled P4, skip the following `COLOR` draws on the same vertex and index pointers until the next alpha writer | exact | required by the cull | |
| black specular map: flag an all-zero RGB texture at upload; P5 adds nothing | colour exact | P4 + P5 | Small in demo1: materials without a specular map issue no P4 or P5 at all. |
| `fold` mode | approximate | P4 | about +1 fps over `ratio` |
| split incoherent draws after one T&L | improves quality | costs 4-6 µs per group | quality lever |
| palette cache keyed by the quantised vector | exact | a rebuild or download when a key repeats | small: keys rarely repeat (790,099 downloads for 794,785 draws) |
| transform reuse across the 5 passes | exact | part of transform, clip test and clipping (14 % of the frame in r07) | Uncertain. TNL reuse measured no gain at 3 passes: 11.1 against 11.0-11.1 fps [M impl-tnlreuse §12]. It keys only buffer-object vertices, which DOOM 3 does not get by default, so a client-memory key would be new work. |
| **T5 per-pixel flat cosine for P2** (r04 §11 T5): the same projective machinery with `T(u, v) = 1/√(1+u²+v²)` on P2's free TMU1, instead of the affine per-vertex term | better than today | replaces `LIGHTSPLIT`'s triangle cuts, which cost 5-12 % | quality lever that could also serve ARB; its own measured change |

---

## 7. Staged plan

Each step is one reviewable change. Each step lands with its tests. Host tests follow the
`tests/native` pin pattern: a verbatim copy of the fork's pure-C header as `*_pin.h`, tied to the fork
by a `tests/python/test_icd_*_source.py`. **Every test asserts both the new value and the old one**:
0.1.105's behaviour, or the buggy value.

| step | change | tests |
|---|---|---|
| **S0a** | Commit a reviewed `tools/nvxref.py`: a read-only disassembler of the retail exe that prints the NV call sequences per pass and records the exe's md5. Commit its output as the retail fixture `nv10_retail_calls.json`, containing enum arguments only. | `tests/python/test_nvxref.py`: runs on the share when mounted (otherwise skips loudly) and must equal the fixture; the fixture must equal the call lists of §2. |
| **S0b** | `tests/native/nvref.h`: a float reference evaluator of the spec (registers, mappings, general stages, final combiner, initial state). Our own code. | `test_nvref.c`: every mapping at −1, 0, ½ and 1; scale and bias order; dot replication; the final-combiner formula; the initial-state table. |
| **S0c** | The specular model of Appendix C as a host tool. | Pins f at 0°, 10°, 20° and 31.4°; each lobe's table error bound at its chosen size (§3.5: 64x64 for 31.4° and 45°, 128x128 for 60° and 75°), with the old single 31.4° figure as the old value; the model's energy tables within tolerances, including the 50.4-75° rows (old value: G clipped at 2 keeps 66-69 % at 70°). |
| **S0d** (optional) | A Wine reference: a proxy `opengl32` over llvmpipe that adds the extension and translates the five known programs into `ARB_fragment_program`. First prove that it can work. | Its P1-P5 output against `nvref` on synthetic draws. |
| **S0e** | The live fixture: DOOM 3 under Wine (the `perf_1217/d3ref` container) on our ICD over the recording fake Glide (`tools/glide3rec_gen.py`), with `RETROGL_NV10_TRACE`. The container copies the game's key file; **never print it**. | The trace's programs equal S0a's. Its `GL_State` bits and texgen equal §2, including the translucent list's `LESS` and stencil `ALWAYS`, and the blend light's unit-1 T of 0. The primary colour at each P2 is recorded (expected: the depth fill's black). |
| **S1** | Core state, the 13 entry points, enable, get, attrib, dlist and errors (§5.2, §5.3), with the extension gated (§5.1). **With no classifier yet, every draw under combiners takes the defined fallback.** | `fxnv10_pin.h` validation helpers and `test_icd_nv10_state.c`: each spec error; "2 accepted, 3 rejected"; constants clamped; getters round-trip; push and pop. Old value: in 0.1.105 the extension is absent. `test_icd_nv10_source.py`. Wine smoke `tools/nv10_wine.sh` + `nv10_probe.c` (pattern of `d3pal_wine.sh`): the extension is present only with the switch and in scope; the 7 + 6 names resolve; DOOM 3's per-pass sequences raise no GL error; **with the switch unset, the extension string is byte-identical to 0.1.105's.** |
| **S2** | The classifier (§5.4), in the place of the `fxd3_classify` block of `fx_check_IsInHardware`, with the texture-target exemptions, the skipped environment checks, the fallback conversion and the structural cache. | Host: for each fixture program, the expected kind. Perturbing a dead argument keeps the kind; perturbing a live one gives `unknown`. On random register inputs, including dots above 1, the clamped form a program is claimed to compute equals `nvref`'s evaluation (old value: the unclamped `BUMP_L` form differs). Cache: the 5 fixture programs under their masks give about 7 keys, a changed constant keeps the key, a changed colour mask changes it; replaying a frame's pass sequence misses only on first sight (old value: a serial-keyed cache misses on every pass). Old-value pin: with combiners on and a cube on unit 1 under `MODULATE`, `fxd3_classify` returns face mode (`FXD3S_CUBE`); the new hook returns `BUMP_L` or `SPEC`. Wine probe: for the 5 programs, and for an unknown program with a cube on unit 1 and leftover `MODULATE`, `REPLACE` and `ADD` environments, `fxMesa->fallback` stays 0, the `soft` count is 0 and the recorder sees triangles or a counted drop, never a software span (buggy value: a hook without the unit-1 exemption returns `FX_FALLBACK_TEXTURE_MAP`). |
| **S3** | Hardware setup for P1, P3/P5 (C1 as TMU1's constant), A (paletted, `_flat` and other unpaletted), and P2 through `FXD3S_DOT3` with the white primary; the palette owner (§5.6). | Wine with `glide3rec`: each kind's per-draw Glide state hash equals the expected programming. The ARB arm (combiners off; the `d3pal_probe` runs) is hash-identical to 0.1.105. **End to end, every kind:** the recorded Glide state (combines, constants, palettes by content, blend) and the probe's own texels and vertex values go through the r04 §4.1 integer model, and the result is compared with `nvref` on the GL program: P1 exact; A within 4 LSB (`_flat`: exact); P2 within 4 LSB where L is constant over the draw, and equal to §4.2's first-order model elsewhere; P3/P5 within 3 LSB. The recorder keeps palettes but not texel content, so the probe supplies the texels it uploaded. Mutations that must fail: local and other swapped, the shift dropped, the palette halved, A's palette built from the wrong vector, iterated alpha left in a combine, a non-white primary on P2. Palette owner: P2(flat key), P4(G), P2(flat key) sends 3 tables, the last one P2's (buggy value: the record left on the flat key keeps the G table); P2, P2 with one key sends once; a P2 with no light after a P4 sends the last DOT3 key; no global-palette restore for an NV kind. |
| **S4** | P4 `flat`: the lobe tables at their per-lobe sizes, TMU1's projective coordinates, the zero border. | Host: table values (centre 255, the 20° ring, zero ring, corner); (s, t, q) for given H, including `Hz ≤ 0`; each lobe's bilinear error bound (§3.5). Wine: TMU1 gets the table and the expected s/w, t/w and q/w; blend `DST_ALPHA, SRC_ALPHA` on alpha only. End to end: the integer model of the recorded state, with the doubling blend, against `nvref` for a flat map, within the lobe's bound plus 2 LSB. |
| **S5** | P4 `ratio`: Ĥ0 over indices, the spread pass over every referenced vertex, the lobe pick with the ×4 rule above 50.4°, the 6-bit-aware ratio builder, effective-lobe classes, the F ≡ 0 cull with β_max over all mip levels, the P5 partner skip, and counters. | Host: index sampling against slot sampling (old value: a garbage slot moves `fxd3_mean_dir`'s mean; new: it does not); palette entries for a test palette, with G ≤ 2 (×2) or G ≤ 4 (×4) as the rule says, and G = 1 encoded as 0x80 or 0x40; the lobe pick at 50°, 50.4°, 55°, 70° and 76° (old value: G clipped at 2 at 70°). **The cull never fires where `nvref` gives F > 0 for any used normal**, randomised over draws of 33-500 vertices with the H furthest from Ĥ0 at an index the 32 samples miss (old value: the sampled α culls it), over mipmapped maps whose small levels use entries the base level does not (old value: a base-level β_max culls it), over maps that use index 255, over a zero-length and a NaN H, and over an unpaletted map other than `_flat` (never culled). End to end: the integer model of the recorded `ratio` and effective-lobe draws, with the doubling blend, equals Appendix C's model of the same mode within 1 LSB per pixel. The partner-skip state machine. |
| **S6** | **`.124` gate**, scheduled by the operator, with the benchmark queue idle (below). | fps arms, pictures, counters |
| **S7** | Levers, each measured alone: cull and partner skip on and off; `fold`; split; palette cache; T5 for P2. | Each with its own host pin and an A/B on `.124`. |
| **S8** | `CHANGELOG`, README §13/§15, `fxcaps.h` markers, the `tests/README.md` fix-to-test table, optionally a 3dfx Control Panel row. | the suite stays green |

**The `.124` gate (S6).** Nothing runs while the current benchmark queue is live.
- **Deploy:** build; `bash tests/run_all.sh` green; the candidate goes on as the system ICD for one
  clean boot, the way 0.1.100's gate did (`vcr-kmd/evidence/perf_1219/lsplit/run_lsplit4.sh`:
  `V56K_CLEANROOM_ICD=<dll> scripts/benchmarks/v56k_aa_round.py --cfg 5 --cells-file <cells>`). The
  picture runs swap the ICD as `perf_1219/lsplit/d3shots_ls.py` does (`--icd`, `--expect`, `--keep`),
  which puts back the ICD the box had.
- **fps:** DOOM 3 `timedemo demo1`, 640x480x32, cfg 5, vsync off. Every arm sets
  `image_useNormalCompression 1` and an explicit `+set r_renderer`. Arms alternate, 3 runs each. One
  extra C and D run each under the ICD's sampling profiler (`RETROGL_PROF`, resolved with
  `scripts/benchmarks/icdprof.py`) checks the per-pass costs of §6.2:

  | arm | switch | renderer | purpose |
  |---|---|---|---|
  | A | unset | arb | regression arm: must equal 0.1.105 |
  | B | `flat` | arb | **must equal A**: the switch alone changes nothing for ARB |
  | C | `flat` | nv10 | first NV10 result |
  | D | `ratio` | nv10 | proposed mode |
  | E | `ratio` | nv10 + `r_skipSpecular 1` | NV10's cost without specular |
  | F | `fold` | nv10 | cheap mode |

  C and D run at 1024x768 too. Each arm reports its `nv10 totals:` line.
- **Pictures:**
  - Engine screenshots at demo frames 300, 900, 1500, 1800 and 2100 for A, C and D (the d3shots
    method).
  - `vcrctl fbshot --clut` of still views. A demo in motion photographs as bands, so each view is set
    up with `map` + `setviewpos` (positions read with `getviewpos` at those frames) and frozen with
    `g_stopTime 1` (the cvar name is to be checked on 1.3) [I].
  - Every capture's JSON must show `tc_clut_applied` true and `tc_clut_kind` identity or ramp. `.124`
    has had `Diag\ClutRead = 1` since 2026-12-15.
- **References:**
  1. **The NV10 truth:** a GeForce2-class box running DOOM 3 1.3 with `r_renderer nv10` and
     `image_useNormalCompression 1` at the same frames and views. `docs/fleet-inventory.md` last listed
     a GeForce2 GTS in `.184`; read it again before planning, because cards move. Only with the
     operator's go-ahead.
  2. `perf_1217/d3ref` (llvmpipe, ARB2): placement of highlights only, since ARB2's lobe is a
     different curve.
  3. S0d, if built.
- **Pass:**
  - A = B, within run noise and in pictures.
  - C and D: no black draws, seams or specks. Highlights wherever the GeForce2 shows them.
  - D closer than C to the GeForce2 in highlight regions (mean absolute difference over a highlight
    mask).
  - `unknown` = 0 and `soft` = 0. Palette downloads close to 2 per specular interaction (§5.6).
  - The fps cost reported as measured. Like `LIGHTSPLIT`, it ships opt-in whatever it costs.
- **cfg 7:** fps only, through `v56k_aa_round.py`.

---

## 8. Risks and open questions

| # | risk or question | why it matters | handling |
|---|---|---|---|
| 1 | **Specular fidelity.** Per-draw ratios seam between draws; detail is first order; G is 6-bit (±1.6 %, +2 % at flat normals; twice as coarse under the ×4 rule above 50.4°); incoherent draws lose bump detail; the 10° spread rule is a guess. | A highlight that flickers or seams can look worse than none. | `flat` first; the GeForce2 reference; lobe set; split lever; the picture gate decides the default. [I] |
| 2 | **CPU cost.** +2 passes on a CPU-bound frame: about 12.1 → 9.2-10.2 fps; the cull may fire rarely on bumpy maps. | The mode may only suit players who want quality. | Ship opt-in; `fold`; measure each lever. [I] |
| 3 | **Core-Mesa surgery** (enable, get, attrib, dlist, new-state) and **matcher robustness.** | A missed new-state path gives stale programs. An unrecognised program must never give garbage. A clamp left out of a form lets the matcher claim a program it computes differently. | Host tests against `nvref`, on random inputs that reach the clamps; defined fallback with counters; retail = GPL verified [M]; live fixture S0e. |
| 4 | **Garbage in unreferenced entries** of the L and H arrays (§4.1). | A garbage sample moves Ĥ0 or L's mean; an Inf poisons it. | Sample through the indices; a host test with garbage-filled slots. |
| 5 | **"best" picks NV10 whenever the extension is advertised.** | Turning the switch on changes the back end for everyone in scope. That is intended, but surprising. | Document it; the gate passes `+set r_renderer` explicitly; arm B proves ARB is untouched. |
| 6 | **Palette ordering on silicon** (r04 §15 Q1): P2 and P4 each download per draw, and the split lever downloads within a draw. | Bleeding between triangles would show as flicker. | Today's DOT3 path already downloads per draw. Test Q1 before the split lever. |
| 7 | **The retail GL state is unverified** apart from the combiner calls. | A different texgen or blend bit would mis-classify. | S0e's live trace. |
| 8 | **Other titles under `RETROGL_EMULATE=all`.** A game with its own combiner programs gets the defined fallback: missing lighting, visibly. | | Scope defaults to `doom3*.exe`; counters name it. |
| 9 | **TNL reuse and LIGHTSPLIT interplay.** | A stale reuse key would draw P4 with P2's coordinates. | The key includes the NV kind; S3 Wine test. |
| 10 | **1024x768 and cfg 7.** | Fill and chip setup grow with the extra passes. | Measured in S6. |
| 11 | **ICD state that NV draws share with the ARB path:** the software-fallback gate, TMU0's palette record, the leftover primary colour and texture environments. | Each one, left as it is, gives a wrong picture or a slow one: a P4 in swrast with no combiners; a G table used as a DOT3 palette, or 3 ms a frame of extra downloads; a P2 scaled by a leftover alpha. | §5.4 and §5.6; the end-to-end, palette-sequence and no-fallback tests of S2 and S3; the `soft` and per-kind download counts at S6. [I] |

Open questions, each answered by a counter or a test in the plan:
- What share of specular interactions does the F ≡ 0 cull remove? (S5 counter)
- What share of draws is H-incoherent, against L's 18 %? (S5 counter)
- Does the GeForce2 band its highlights as the 9-bit model predicts? (S6 reference)
- Does the TMU constant in the C slot carry C1 for P3/P5 as r04 §4.2 says? (S3 Wine recorder; on
  silicon in S6)
- Is `g_stopTime` the right freeze for still captures on 1.3? (S6 preparation)

---

## Appendix A. Enums and entry points

| enum | value | | enum | value |
|---|---|---|---|---|
| `REGISTER_COMBINERS_NV` | 0x8522 | | `SPARE0_PLUS_SECONDARY_COLOR_NV` | 0x8532 |
| `VARIABLE_A_NV` … `VARIABLE_G_NV` | 0x8523-0x8529 | | `UNSIGNED_IDENTITY_NV`, `UNSIGNED_INVERT_NV` | 0x8536, 0x8537 |
| `CONSTANT_COLOR0_NV`, `CONSTANT_COLOR1_NV` | 0x852A, 0x852B | | `EXPAND_NORMAL_NV`, `EXPAND_NEGATE_NV` | 0x8538, 0x8539 |
| `PRIMARY_COLOR_NV`, `SECONDARY_COLOR_NV` | 0x852C, 0x852D | | `HALF_BIAS_NORMAL_NV`, `HALF_BIAS_NEGATE_NV` | 0x853A, 0x853B |
| `SPARE0_NV`, `SPARE1_NV` | 0x852E, 0x852F | | `SIGNED_IDENTITY_NV`, `SIGNED_NEGATE_NV` | 0x853C, 0x853D |
| `DISCARD_NV` | 0x8530 | | `SCALE_BY_TWO_NV`, `SCALE_BY_FOUR_NV`, `SCALE_BY_ONE_HALF_NV` | 0x853E-0x8540 |
| `E_TIMES_F_NV` | 0x8531 | | `BIAS_BY_NEGATIVE_ONE_HALF_NV` | 0x8541 |
| `COMBINER_INPUT_NV` … `COMBINER_SUM_OUTPUT_NV` | 0x8542-0x854C | | `MAX_GENERAL_COMBINERS_NV`, `NUM_GENERAL_COMBINERS_NV` | 0x854D, 0x854E |
| `COLOR_SUM_CLAMP_NV` | 0x854F | | `COMBINER0_NV` … `COMBINER7_NV` | 0x8550-0x8557 |

Also used: `GL_RGB` 0x1907, `GL_ALPHA` 0x1906, `GL_BLUE` 0x1905, `TEXTURE0_ARB` … `TEXTURE3_ARB`
0x84C0-0x84C3, `GL_FOG` 0x0B60, `GL_ZERO` 0.

| setters (DOOM 3 fetches all seven) | getters (DOOM 3 fetches none) |
|---|---|
| `glCombinerParameterfvNV`, `glCombinerParameterivNV`, `glCombinerParameterfNV`, `glCombinerParameteriNV`, `glCombinerInputNV`, `glCombinerOutputNV`, `glFinalCombinerInputNV` | `glGetCombinerInputParameterfvNV`, `…ivNV`, `glGetCombinerOutputParameterfvNV`, `…ivNV`, `glGetFinalCombinerInputParameterfvNV`, `…ivNV` |

## Appendix B. The retail disassembly [M]

**Method.**
- `pefile` 2024.8.26 and `capstone` 5.0.7, run on the share's exe in place, with no copy made. A
  scratch script from this design did the work; S0a commits a reviewed copy.
- **Pointer globals.** For each entry-point name string: find the push of its address, then the next
  `call`, then the first `mov dword ptr [X], eax` after that call. The `call` must come first: the
  compiler stores the previous result after pushing the next name, and without that rule the mapping
  shifts by one.
- **The function.** The interaction log string `---------- RB_RenderInteraction %s on %s ----------`
  is at VA 0x765230. A push of that address at 0x4be4a2 identifies the function.
- **The listing.** Disassemble from 0x300 bytes before that push to 0x1A00 bytes after. Print every
  indirect call through the seven globals, with its pushed arguments in call order.

**Pointer globals:**

| global | function |
|---|---|
| 0x138b3c0 | `CombinerParameterfvNV` |
| 0x138b3bc | `…ivNV` |
| 0x138b3b8 | `…fNV` |
| 0x138b3b4 | `…iNV` |
| 0x138b3b0 | `CombinerInputNV` |
| 0x138b3ac | `CombinerOutputNV` |
| 0x138b3a8 | `FinalCombinerInputNV` |

**Calls, in the order the code issues them. Each one matches the GPL source:**

| range | pass | calls |
|---|---|---|
| 0x4be72c-0x4be894 | A | 2 general combiners; constant 0 from 0x138ae7c; stage 0 RGB: C0 exp × `TEX0` exp, dot, to `PRIMARY`; stage 1 alpha: `PRIMARY` blue × `TEX1` alpha, to `PRIMARY`; final A-D `ZERO`, G `PRIMARY` alpha |
| 0x4be93a-0x4be9d9 | P1 | 1 general combiner; stage 0 alpha all `DISCARD`; final A-D `ZERO`, G `TEX0` alpha |
| 0x4bea7b-0x4beb06 | P2 | 1 general combiner; stage 0 RGB `TEX1` exp × `TEX0` exp, dot, to `SPARE0`; final G `SPARE0` blue |
| 0x4bec68-0x4bee21 | P4 | 2 general combiners; stage 0 RGB dot to `PRIMARY`, ×2, bias −½; stage 0 alpha `DISCARD`; stage 1 RGB output to `PRIMARY`; stage 1 alpha `PRIMARY` blue × `PRIMARY` blue to `PRIMARY`, ×2, bias −½; final D `PRIMARY`, A-C `ZERO`, G `PRIMARY` alpha |
| 0x4bef61-0x4bf1da | P3, P5 | 1 general combiner; A `TEX0`; B `PRIMARY` id, `PRIMARY` inv or `ZERO` inv; C `TEX1`; D C1; out `SPARE0`, `SPARE1`; final A `SPARE1`, B `SPARE0`, C, D, G `ZERO`; C1 set per light stage at 0x4bf1da |
| 0x4bf2d7, 0x4bf2fe | list | enable and disable of 0x8522 |
| from 0x4bf4b1 | | the NV20 back end begins: not used here |

### B.1 Addendum, 2026-12-23: DOOM 3 1.3.1

Labels in this addendum: **[V]** verified on the dev host by the tool named. **[I]** inferred.

**Why.** Commit `a748a8b3` moved the library's `DOOM3.exe` from 1.3 to 1.3.1: 5,836,800 bytes, md5
`aeb70394c2fb93a8d16b727c66fcaf38` [V]. No copy of the 1.3 exe is left. So 1.3's values below come
from Appendix B and from S0a's listing, and cannot be measured again.

**Method.**
- `voodoo-cleanroom/tools/nvxref.py` with S0a's rules, run on the share's exe in place, with no copy
  made. First with `--any-md5`, before its table knew the build. Then with the table [V].
- Its listing was paired line by line with S0a's 1.3 listing,
  `vcr-kmd/evidence/perf_1222/icdnv10/s0abc/nvxref_listing.log` [V].
- Evidence: `vcr-kmd/evidence/perf_1223/icdnv10d3131/logs/nvxref/`.

**Result.**
- Both listings have 76 lines. With every address masked, only the size and md5 line differs.
  Enums and stack offsets are equal [V].
- So every call and every argument is the same, in the same order. `nvxref.py --check` passes
  against the 1.3 fixture `nv10_retail_calls.json` [V].
- Every address moved by one of nine shifts. The renderer's code, 0x4b9770-0x4ceda0 in 1.3, moved
  by +0x200 [V].

**Data and imports** (* = from S0a's listing; the rest of the 1.3 column is Appendix B's):

| what | 1.3 | 1.3.1 | shift |
|---|---|---|---|
| `.text` end | 0x749f94* | 0x74a794 | +0x800 |
| pointer globals, `fv` … `Final` | 0x138b3c0 … 0x138b3a8 | 0x138c340 … 0x138c328 | +0xf80 |
| A's constant 0 vector | 0x138ae7c | 0x138bdfc | +0xf80 |
| the resolver called after each name push | 0x50bcf0* | 0x50cad0 | +0xde0 |
| entry-point name strings, `fv` … `Final` | 0x760444 … 0x7603bc* | 0x7614bc … 0x761434 | +0x1078 |
| their pushes | 0x4aa737 … 0x4aa78c* | 0x4aa847 … 0x4aa89c | +0x110 |
| the anchor string | 0x765230 | 0x766390 | +0x1160 |
| `opengl32` IAT slots of `glEnable`, `glDisable` | 0x74a5cc, 0x74a5a8* | 0x74b5cc, 0x74b5a8 | +0x1000 |
| the pointer slots they lead to | 0x1705ca0 … 0x1706204* | 0x1706c30 … 0x1707194 | +0xf90 |

**The renderer's code** (all +0x200):

| what | 1.3 | 1.3.1 |
|---|---|---|
| anchor push | 0x4be4a2 | 0x4be6a2 |
| interaction function | 0x4be440-0x4bf2cc*, 933 instructions* | 0x4be640-0x4bf4cc, 933 instructions |
| its tail call | 0x4bf2bf → 0x4cde20* | 0x4bf4bf → 0x4ce020 |
| A | 0x4be72c-0x4be894; constant 0 set at 0x4be73c* | 0x4be92c-0x4bea94; set at 0x4be93c |
| P1 | 0x4be93a-0x4be9d9 | 0x4beb3a-0x4bebd9 |
| P2 | 0x4bea7b-0x4beb06 | 0x4bec7b-0x4bed06 |
| P4 | 0x4bec68-0x4bee21 | 0x4bee68-0x4bf021 |
| P3, P5 | 0x4bef61-0x4bf1da | 0x4bf161-0x4bf3da |
| P3/P5's three B inputs | 0x4befb1, 0x4befe2, 0x4bf006* | 0x4bf1b1, 0x4bf1e2, 0x4bf206 |
| C1, set per light stage | 0x4bf1da | 0x4bf3da |
| list: enable, call, disable | 0x4bf2d7, 0x4be440, 0x4bf2fe | 0x4bf4d7, 0x4be640, 0x4bf4fe |
| the other enable of 0x8522 (not this list) | 0x4c03a6* | 0x4c05a6 |
| the NV20 back end begins | 0x4bf4b1 | 0x4bf6b1 |

The NV20 row's 1.3.1 address is a call's. At 0x4bf6b1 is `call [0x138c334]`, through the `i`
pointer. Its arguments are pushed before it: `push 3` at 0x4bf6aa, then `push 0x854e` at 0x4bf6ac.
So the call is `CombinerParameteriNV(NUM_GENERAL_COMBINERS_NV, 3)` [V: the evidence folder's
`logs/tools/dis.py` (capstone) on the share's exe in place; output `logs/nvxref/nv20_start_131.txt`].
[I] The renderer moved whole by +0x200, so Appendix B's 0x4bf4b1 is the same call in 1.3.

**How the tools use it.**
- `nvxref.py` `KNOWN_EXES` holds both builds: md5, size, version and these addresses.
- An md5 that is neither build's is refused before the PE is parsed. A known md5 must give exactly
  its entry's addresses, or the tool refuses [V: `tests/python/test_nvxref.py`].
- The fixture stays 1.3's file. S0a's MD5SUMS records it, and no 1.3 exe is left to write it again.
  `--check` compares the calls alone [V].
- The S0e harness, `tools/nv10s0e_d3wine.sh`, takes either exe. `tree_md5.txt` and `run.txt` name
  the version [V: `tests/python/test_nv10_trace.py`].

**Live.** S4's reviewed ICD (`26623b36`) played demo1 on a 1.3.1 tree under the harness, twice (runs
131 and 132). Every check of `nv10_trace_check.py` passes. The reduced trace holds the S4 fixture's
six windows, once sequence numbers and the run-wide draw counters are made window-relative [V: the
evidence folder above, `logs/d3/`].

The gaps in whole-run counts, against S4's runs 1 and 43 on 1.3 [V: `logs/d3/counts.txt`]:

| count | 131 vs 132 (1.3.1) | S4's 1 vs 43 (1.3) | a 1.3.1 run vs a 1.3 run (4 pairs) |
|---|---|---|---|
| whole-run draws, about 4.33 M | 836 | 994 | 204, 632, 790, 1,626 |
| p4 line | 166 | 198 | 40, 126, 158, 324 |
| first pending GL error, seq | 7,026 | 8,264 | 2,695, 3,933, 4,331, 10,959 |
| D records | 13 | 49 | 14, 22, 27, 35 |

- The gaps between the builds are of the same order as between two runs of one build. The largest
  draws gap is 1,626 of about 4.33 M, under 0.04 % [V].
- On the first three counts, one pair differs more than either pair of one build: run 131 against
  S4's run 1, the lowest 1.3.1 run and the highest 1.3 run [V].
- [I] Two runs per build cannot tell a build effect of that size from run-to-run variation. The
  1.3.1 tree also differs from S0e's 1.3 tree in `gamex86.dll` and four paks, and has two more
  paks (`logs/copy/treediff.txt`), so a small effect is possible.

**[I]** 1.3.1 changed code before the entry-point lookups (their pushes moved +0x110), between them
and the renderer (+0x200 from there on), and after the renderer (+0xde0 at the resolver). It did not
change the renderer: every renderer address moved by the same +0x200.

## Appendix C. The host model [I]

A scratch Python model (seeded, so it repeats exactly) produced every "[I], model" number above. S0c
rebuilds it as a committed tool. Its setup:
- **Normals:** 256 random unit normals, like DOOM 3's shared palette. Tilt follows a Rayleigh law with
  median 19.6° (r12's tilt figure for demo1's normal maps), capped at 70°; azimuth is uniform. Each normal is
  stored as an 8-bit texel and expanded.
- **Exact F:** `f(N·Ĥ)` in floating point, with the f of §3.3.
- **GeForce2 model:** N and Ĥ as 8-bit expanded texels. x, p and q are each rounded to steps of 1/255
  in [−1, 1], standing in for the 9-bit signed registers. F is truncated to 8 bits.
- **Ours:**
  - Lobe tables: 64x64, 8-bit, with a zero border, sampled bilinearly. The single 31.4° table spans
    `[−0.64, 0.64]²`; the lobe set's tables span `[−R_c, R_c]²` as in §3.5.
  - Ratio: `G/2` is rounded to 8 bits, truncated to 6 bits (Glide's 6666 download keeps the top six),
    and expanded back by repeating its top bits. The single-lobe ratio uses G = 1 when the flat
    normal's own term is below 1/16. §3.5 proposes rounding at 6 bits instead, which can only be
    closer.
  - Output: the table value (8-bit) times the ratio (×2 included), truncated to 8 bits. The doubling
    blend and destination alpha are not modelled.
- **Draws:** Ĥ0 = (sin θ0, 0, cos θ0). Each pixel's Ĥ is Ĥ0 turned by a uniform 0 to "spread" degrees
  in a uniform direction. 5,000 samples per cell.

| θ0 | spread | mean F: exact | mean F: lobe set | mean error: GeForce2 | mean error: ratio, 31.4° lobe only | mean error: lobe set | energy kept: ratio, 31.4° only | energy kept: lobe set | lobe used |
|---|---|---|---|---|---|---|---|---|---|
| 0° | 2° | 0.503 | 0.502 | 0.012 | 0.023 | 0.023 | 1.00 | 1.00 | 31.4° |
| 0° | 8° | 0.495 | 0.492 | 0.014 | 0.074 | 0.074 | 0.99 | 0.99 | 31.4° |
| 10° | 2° | 0.443 | 0.437 | 0.014 | 0.022 | 0.022 | 0.99 | 0.99 | 31.4° |
| 10° | 8° | 0.439 | 0.432 | 0.014 | 0.068 | 0.068 | 0.98 | 0.98 | 31.4° |
| 20° | 2° | 0.316 | 0.313 | 0.012 | 0.019 | 0.019 | 0.99 | 0.99 | 31.4° |
| 20° | 8° | 0.312 | 0.299 | 0.011 | 0.062 | 0.061 | 0.96 | 0.96 | 31.4° |
| 25° | 2° | 0.239 | 0.236 | 0.009 | 0.039 | 0.014 | 0.88 | 0.99 | 45° |
| 25° | 8° | 0.241 | 0.237 | 0.009 | 0.078 | 0.046 | 0.85 | 0.98 | 45° |
| 30° | 2° | 0.175 | 0.173 | 0.008 | 0.126 | 0.011 | 0.30 | 0.99 | 45° |
| 30° | 8° | 0.175 | 0.167 | 0.007 | 0.118 | 0.036 | 0.42 | 0.95 | 45° |
| 35° | 2° | 0.113 | 0.111 | 0.005 | 0.113 | 0.008 | 0.00 | 0.98 | 60° |
| 35° | 8° | 0.116 | 0.114 | 0.006 | 0.118 | 0.028 | 0.10 | 0.98 | 60° |
| 40° | 2° | 0.074 | 0.072 | 0.004 | 0.074 | 0.006 | 0.00 | 0.98 | 60° |
| 40° | 8° | 0.074 | 0.068 | 0.004 | 0.074 | 0.020 | 0.00 | 0.92 | 60° |
| 50° | 2° | 0.022 | 0.021 | 0.001 | 0.022 | 0.002 | 0.00 | 0.99 | 75° |
| 50° | 8° | 0.026 | 0.024 | 0.001 | 0.026 | 0.008 | 0.00 | 0.91 | 75° |

The rows above used 64x64 tables for all four lobes. §3.5 now uses 128x128 for the 60° and 75°
lobes, whose error is lower (next table), so the rows from 35° up can only move by that difference:
at most about 1.3 LSB, or 0.005.

**Table error, per lobe.** Each table against its own `f_c` at 150,000 random directions inside the
table's square (seeded). "Served band" is the range of θ0 that picks the lobe, widened by the 10°
spread limit.

| lobe | R_c | size | max | where F > 0.1 | served band, F > 0.1 |
|---|---|---|---|---|---|
| 31.4° | 0.685 | 64x64 | 2.98 LSB | 0.67 LSB | 0.67 LSB (0-31.1°) |
| 31.4° | 0.685 | 128x128 | 1.59 | 0.52 | 0.52 |
| 45° | 1.111 | 64x64 | 2.17 | 0.52 | 0.51 (11.1-40.2°) |
| 45° | 1.111 | 128x128 | 1.25 | 0.50 | 0.50 |
| 60° | 1.963 | 64x64 | 1.63 | 1.00 | 0.62 (20.2-50.3°) |
| 60° | 1.963 | 128x128 | 0.96 | 0.52 | 0.52 |
| 75° | 4.705 | 64x64 | 2.00 | 2.00 | 1.04 (30.3-75°) |
| 75° | 4.705 | 128x128 | 0.68 | 0.68 | 0.53 |

A 32x32 table errs by up to 5.9 LSB (31.4°) and 7.0 LSB (75°). The first draft quoted one figure,
2.7 / 0.5 LSB at 64x64; that is a single 31.4° table spanning `[−0.64, 0.64]²`, the one the
single-lobe column above uses (2.79 / 0.55 when recomputed).

**Wide angles: Ĥ0 from 50° to 70°.** No lobe has `f_c(θ0) ≥ ½` past 50.4° (`f_75` is 0.507 at 50°,
0.5 at 50.4°, 0.413 at 55°, 0.315 at 60°, 0.25 at 63.2°, 0.213 at 65°, 0.107 at 70°). Four ways to
serve the band, same model, a different seed (so the 50° rows differ slightly from the table above).
Each cell is mean error / energy kept.

| θ0 | spread | mean F: exact | error: GeForce2 | 75° lobe, G clipped at 2 | **75° lobe, G ≤ 4, ×4 (proposed)** | 90° lobe, G ≤ 2 | effective lobe |
|---|---|---|---|---|---|---|---|
| 50° | 2° | 0.0220 | 0.001 | 0.002 / 1.00 | 0.002 / 0.98 | 0.002 / 0.99 | 0.050 / 1.47 |
| 50° | 8° | 0.0236 | 0.001 | 0.008 / 0.92 | 0.008 / 0.90 | 0.008 / 0.91 | 0.052 / 1.44 |
| 55° | 2° | 0.0105 | 0.001 | 0.001 / 0.98 | 0.001 / 0.96 | 0.001 / 0.98 | 0.027 / 1.67 |
| 55° | 8° | 0.0149 | 0.001 | 0.004 / 0.95 | 0.004 / 0.94 | 0.004 / 0.96 | 0.032 / 1.25 |
| 60° | 2° | 0.0072 | 0.000 | 0.001 / 0.94 | 0.001 / 0.98 | 0.001 / 0.98 | 0.015 / 1.15 |
| 60° | 8° | 0.0065 | 0.000 | 0.002 / 0.90 | 0.002 / 0.94 | 0.002 / 0.96 | 0.015 / 1.39 |
| 65° | 2° | 0.0038 | 0.000 | 0.001 / 0.90 | 0.000 / 0.98 | 0.000 / 0.97 | 0.007 / 0.95 |
| 65° | 8° | 0.0034 | 0.000 | 0.001 / 0.88 | 0.001 / 0.96 | 0.001 / 0.95 | 0.007 / 1.01 |
| 70° | 2° | 0.0010 | 0.000 | 0.000 / 0.69 | 0.000 / 0.96 | 0.000 / 0.98 | 0.001 / 0.00 |
| 70° | 8° | 0.0015 | 0.000 | 0.001 / 0.66 | 0.000 / 0.91 | 0.000 / 0.79 | 0.002 / 0.35 |

- Clipping G at 2 loses up to a third of the energy at 70°. The ×4 rule and a fifth 90° lobe both
  keep 91-98 % (the 90° lobe 79 % in one cell); the ×4 rule needs no new table.
- At a fixed direction the effective lobe is 15-67 % too bright from 50° to 60°, and at 70° it keeps
  0-35 %, because its table value rounds to 0 or 1 LSB there. Only a handful of the 256 normals tilt
  far enough to light in this band, and the azimuth average spreads them evenly. So a coherent draw
  keeps the ratio. The effective lobe stays the answer for incoherent draws, where the
  average is what is wanted (next table).
- The energy here is small: mean exact F at most 0.024.

**Incoherent draws.** Ĥ is spread over a whole range of angles from z (uniform in angle and
direction, 20,000 samples per row). The effective lobe here is azimuth-averaged over all 256 normals:
0.503 at 0°, 0.453 at 10°, 0.333 at 20°, 0.201 at 30°, 0.093 at 40°, 0.033 at 50°, 0.011 at 60°.

| θ range | mean F: exact | flat lobe (G ≡ 1) | effective lobe | mean error: flat | mean error: effective | mean error: GeForce2 |
|---|---|---|---|---|---|---|
| 0-20° | 0.443 | 0.842 | 0.440 | 0.437 | 0.307 | 0.014 |
| 20-40° | 0.200 | 0.159 | 0.202 | 0.217 | 0.237 | 0.008 |
| 40-60° | 0.040 | 0.000 | 0.038 | 0.040 | 0.067 | 0.002 |
| 0-60° | 0.231 | 0.338 | 0.228 | 0.236 | 0.207 | 0.008 |

The effective lobe gets the mean right in every band. Its per-pixel error is the missing bump detail,
which no per-draw method can supply.

**The model's limits.** The normals are synthetic, with an isotropic tilt law. The real spread of H
inside DOOM 3's draws is unknown. The GeForce2's internal rounding is assumed, not documented. So the
numbers rank the options; they do not predict the picture. S6's GeForce2 reference is the check.

## Review notes

An adversarial review (2026-12-22) raised 11 findings. Each was checked against the sources it cites
(the ICD at `088f007`, DOOM 3's GPL renderer, the extension spec, and rerun host models). All 11
held, and all were taken; none was rejected.

| # | finding | where it is fixed |
|---|---|---|
| 1 | Placed at the top of `fx_check_IsInHardware`, the matcher either skipped the render-mode, stencil and draw-buffer checks (an early return) or left NV draws to the unit-0 and unit-1 texture-target rules, which send them to swrast. And `fxd3_classify` can never return `FXD3S_DOT3` under NV10. | §5.4 placement, P2 rule, exemptions, fallback conversion; §5.5; S2 |
| 2 | The cull's α came from 32 samples and β_max from the base mip level. | §3.5 β_max; §4.4 spread pass; §6.4 four conditions; S5 |
| 3 | Reusing the palette helpers costs 2 extra downloads per specular interaction, and a bypassed record keeps a G table for P2. | §5.6 palette owner; §6.2, §6.3; S3 |
| 4 | Only P3/P5 were checked against `nvref` through the integer model. | S3, S4, S5 end-to-end tests with mutations |
| 5 | A over the unpaletted `_flat` read alpha 255: 28 % too bright. | §3.2 new A row; §5.5 |
| 6 | No lobe has `f_c ≥ ½` past 50.4°, so G exceeded 2 there. | §3.4, §3.5 ×4 rule; Appendix C wide-angle table; S5 |
| 7 | A serial-keyed cache misses on every pass and ignores the colour mask. | §5.2, §5.4 structural key; §6.2 |
| 8 | P2 under NV10 sees the depth fill's black primary and a leftover environment. | §3.2 P2 row; §4.3; §5.6 |
| 9 | The table error held only for one 31.4° table. | §3.5 per-lobe sizes and bounds; Appendix C |
| 10 | The translucent list (`LESS`, stencil `ALWAYS`) was missing, and the blend light's unit-1 T is 0, not 0.5. | §2.1, §2.2, §2.8; S0e |
| 11 | The forms left out the stage-output clamp. | §5.4 forms and clamp rule; S2 |
