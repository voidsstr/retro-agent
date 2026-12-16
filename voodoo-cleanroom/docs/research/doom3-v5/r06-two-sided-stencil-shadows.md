# r06 - Stencil shadow volumes and two-sided stencil on a software-T&L VSA-100 stack

Research note for the DOOM 3 / Voodoo 5 6000 effort (key `r06-two-sided-stencil-shadows`, 2026-12-15).
Scope: `GL_EXT_stencil_two_side` / `GL_ATI_separate_stencil` semantics; how DOOM 3 1.3 renders its
stencil shadows (two-sided stencil, depth-fail versus depth-pass, stencil wrap, shadow vertex programs,
turbo shadows and caching); how a driver whose rasterizer has ONE stencil state can still offer
two-sided stencil; the CPU and GPU cost on our stack. The note also covers `EXT_depth_bounds_test`,
depth clamp, and how Glide handles the infinite far plane.

Evidence tags used throughout: **FACT** (read in code, a spec, a disassembly or a measurement, with
a citation) and **INFERENCE** (reasoned from facts and not measured). Each tag carries a confidence:
high, medium or low. Local paths are abbreviated:

- `GL/` = `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl/src/mesa/` (our MesaFX 6.2.2 fork, ICD 0.1.92, HEAD `a82c7e1`)
- `GLIDE/` = `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/` (our h5 Glide 3 fork; register headers in `.../glide3x/h5/incsrc/`)
- `D3GPL/` = id Software DOOM-3 GPL source, `github.com/id-Software/DOOM-3` @ `a9c49da` (`neo/renderer/...`)
- `DHEWM3/` = `github.com/dhewm/dhewm3` @ `505c5c8`
- `EVID/` = `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/`
- `DOOM3.exe` = the staged retail 1.3 binary `/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe` (5,832,704 B, md5 `7cd77c22b38c223ef1047083e374875a`, stock bytes `38 1d` at 0xaac51, so it is the exe that `DOOM3_V5.exe` is made from)

---

## 0. Conclusions

1. **Retail DOOM 3 1.3 already has a two-sided stencil path, and our ICD is the only reason it is not
   used.** **FACT, high**: a disassembly of the staged `DOOM3.exe` (section 2.4) shows that `RB_T_Shadow`
   draws each shadow surface **once**, with face culling disabled and front/back stencil ops set
   separately, whenever `r_useTwoSidedStencil` (default 1) is on and the driver exposes
   `GL_EXT_stencil_two_side`. Failing that, it uses `GL_ATI_separate_stencil`. Only when both are
   missing does it fall back to **two culled draws per surface**. Our ICD exposes neither (the DOOM 3
   log says `X..GL_EXT_stencil_two_side not found`, `X..GL_ATI_separate_stencil not found` and
   `Two sided stencil not available`, `EVID/doom3/v5_cfg5_gfxinfo/d3v5_640/doom3v5-retrogl_640x480_32_cfg5.log:84-85,179`).
   As a result, every shadow volume is transformed, clip-tested, emitted, clipped and walked twice by
   Mesa on the CPU. The frame trace from the box confirms the scale (**FACT, high**, section 3.6):
   **526 shadow draws = 263 volumes x 2**, carrying 40,026 triangles (20,013 unique). That is 31 % of
   the frame's 128,259 triangles and 21 % of its 2,508 draws. The median shadow draw has 24 triangles.
2. **Two-sided stencil can be offered faithfully on the VSA-100 even though the chip has exactly one
   stencil state** (one `stencilMode` and one `stencilOp` register, `GLIDE/distate.c:2265-2310`). The
   CPU decides each triangle's facing, and the hardware never culls. **Recommended design** (section 5.3):
   run Mesa's render stage **twice over one transformed vertex buffer**, using the hook Mesa already
   provides (`tnl->Driver.Render.Multipass`, `GL/tnl/t_vb_render.c:308-329`; `fxMultipass_ColorSum`
   already uses it, `GL/drivers/glide/fxtris.c:1582,1620-1680`). Pass 0 draws front faces with the
   front ops and pass 1 draws back faces with the back ops. That costs two `stencilOp` register writes
   per draw and does not change fill. Reordering front and back fragments inside one draw is
   bit-exact whenever the stencil operations commute. They do for DOOM 3: function `ALWAYS`, ops in
   {KEEP, INCR_WRAP, DECR_WRAP}, write mask 0xFF, no depth or colour writes. Any other state falls back
   to in-order switching per facing run (section 5.2).
3. **Estimated gain: about +6 to +8 % fps from two-sided stencil alone**, including 263 fewer draw
   calls a frame. Combined with the companion levers on the same pass (section 7), the gain is about
   +11 to +14 %, taking 640x480 from 12.7 fps to roughly 13.5-13.7, or about 14.1-14.5. **INFERENCE,
   low-medium**: these figures come from the ICD profile and the frame trace (section 6) and have not
   been measured. DOOM 3's own `r_useTwoSidedStencil 0/1` gives a clean A/B on the same driver build
   once the extension exists.
4. **On the GPU side, two-sided stencil changes nothing**: the same fragments receive the same stencil
   updates. Everitt and Kilgard make the same point: the win is that it "reduces the CPU overhead in
   the driver by sending shadow volume polygon geometry only once", and wrapping ops are mandatory
   ([arXiv cs/0301002](https://arxiv.org/pdf/cs/0301002) section 4.3). This is the exact bottleneck of a
   software-T&L driver. Our ICD already maps `GL_EXT_stencil_wrap` to the VSA-100's native
   `INCR_WRAP`/`DECR_WRAP` (`GL/drivers/glide/fxsetup.c:2243-2265`, `GLIDE/g3ext.h:102-109`).
5. **Today's shadow pass takes the slowest path through our ICD**, for reasons that have nothing to do
   with two-sided stencil. DOOM 3 enables polygon offset for shadows (factor 0, units +1). That sets
   `DD_TRI_OFFSET`, which pushes every shadow triangle through the per-triangle `triangle_offset`
   template (a division per triangle) and unbatched `grDrawTriangle`. Back faces are clipped before they
   are culled. Many shadow draws fall into Mesa's immediate-mode loopback for each index. Each of these
   has a cheap fix (section 7), and the most important one is a **hardware constant depth bias**
   (`grDepthBiasLevel`, the VSA-100's `zaColor` with `SST_ENZBIAS`) for factor-0 offsets. All 39
   `glPolygonOffset` calls in the traced frame use factor 0 (**FACT, high**), so the hardware bias
   covers every DOOM 3 use.
6. **`EXT_depth_bounds_test` should not be exposed.** It tests the depth already *stored* at the pixel,
   so a scissor cannot emulate it. A per-pixel emulation needs extra stencil-marking passes, and on a
   chip with no early rejection those passes cost fill and save none. DOOM 3 only uses it when it is
   present. **Depth clamp is not needed**: DOOM 3 never references it, and its infinite far plane with
   the 0.999 "crunch" puts w=0 vertices at window z = 0.9995 x (2^24-1), with no far clipping
   (`D3GPL/tr_main.cpp:946-957`).
7. **ReinventFX** claims "two-sided stencil" and that "the full suite of stencil shadows is
   accelerated". The article gives no mechanism. On a single-stencil-state VSA-100 it can only be the
   same driver-side emulation (**INFERENCE, medium**).

---

## 1. Sources and method

- Spec texts: [EXT_stencil_two_side](https://registry.khronos.org/OpenGL/extensions/EXT/EXT_stencil_two_side.txt),
  [ATI_separate_stencil](https://registry.khronos.org/OpenGL/extensions/ATI/ATI_separate_stencil.txt),
  [EXT_stencil_wrap](https://registry.khronos.org/OpenGL/extensions/EXT/EXT_stencil_wrap.txt),
  [EXT_depth_bounds_test](https://registry.khronos.org/OpenGL/extensions/EXT/EXT_depth_bounds_test.txt),
  [NV_depth_clamp](https://registry.khronos.org/OpenGL/extensions/NV/NV_depth_clamp.txt).
- Everitt and Kilgard, "Practical and Robust Stenciled Shadow Volumes for Hardware-Accelerated Rendering" (NVIDIA, 2002),
  [arXiv cs/0301002](https://arxiv.org/pdf/cs/0301002) (read from the PDF).
- Olano and Greer, "Triangle Scan Conversion using 2D Homogeneous Coordinates" (1997),
  [PDF](https://userpages.cs.umbc.edu/olano/papers/2dh-tri/2dh-tri.pdf), section 5.2.
- DOOM 3 GPL source (2011) and dhewm3, cloned into the scratch area. The **retail 1.3 binary was
  disassembled** with capstone and pefile, because the GPL source is *not* the retail shadow code
  (section 2.4).
- Our ICD, Glide and profile/log evidence, read-only.
- Mesa 6.4's DRI `tdfx` driver (Voodoo 3/4/5) as a precedent for hardware depth bias:
  [tdfx_state.c @ mesa_6_4](https://gitlab.freedesktop.org/mesa/mesa/-/raw/mesa_6_4/src/mesa/drivers/dri/tdfx/tdfx_state.c).
- Roca et al., "Workload Characterization of 3D Games", IISWC 2006,
  [slides](https://iiswc.org/iiswc2006/IISWC2006P1.2.pdf), for DOOM 3 per-frame scale.
- The ReinventFX article PDF (local, user's copy) and `EVID/reinventfx/README.md`.

Nothing was run on the fleet.

---

## 2. How DOOM 3 1.3 renders stencil shadows

### 2.1 Per-light order in the ARB back end (the one our ICD gets)

**FACT, high** (`D3GPL/draw_arb.cpp:480-505`): for each light with shadows, the engine runs these
steps in order:

1. A **scissored** stencil clear to `1<<(stencilBits-1)`, i.e. 128. The clear value is set per frame
   in `D3GPL/tr_render.cpp:578-583`, together with `qglStencilMask(0xff)`.
2. `RB_StencilShadowPass(globalShadows)`.
3. Local interactions.
4. `RB_StencilShadowPass(localShadows)`.
5. Global interactions, which use stencil test `GEQUAL 128`.

Clearing to 128 rather than 0 means a saturating INCR/DECR would need more than 127 nested volumes
before it clamped.

### 2.2 State of the shadow pass

**FACT, high** (`D3GPL/draw_common.cpp:1176-1229`), and the retail binary matches it:

- `GL_State(GLS_DEPTHMASK | GLS_COLORMASK | GLS_ALPHAMASK | GLS_DEPTHFUNC_LESS)`: no depth writes, no
  colour writes, depth test LESS.
- `qglPolygonOffset(r_shadowPolygonFactor, -r_shadowPolygonOffset)` plus `GL_POLYGON_OFFSET_FILL`,
  defaults `0` and `-1`, i.e. **factor 0, units +1** (`D3GPL/RenderSystem_init.cpp:132-133`).
- `qglStencilFunc(GL_ALWAYS, 1, 255)`.
- `GL_DEPTH_BOUNDS_TEST_EXT` only when available.
- A **per-surface scissor** in `RB_RenderDrawSurfChainWithFunction` (`D3GPL/tr_render.cpp:300-307`).
- Shadow vertices are **4 floats** (`qglVertexPointer(4, GL_FLOAT, sizeof(shadowCache_t), ...)`,
  `draw_common.cpp:1072`). Each surface is drawn with `qglDrawElements(GL_TRIANGLES, n, GL_UNSIGNED_INT, ...)`.
  `r_useIndexBuffers` defaults to 0, so the indices come from system memory
  (`D3GPL/tr_render.cpp:117-137`, `RenderSystem_init.cpp:74`).

### 2.3 Depth-pass or depth-fail ("external")

**FACT, high** (`D3GPL/draw_common.cpp:1073-1101`; `Interaction.cpp:942-990,1233`): DOOM 3 picks
per surface.

- If the view cannot be inside the shadow volume (`!DSF_VIEW_INSIDE_SHADOW`, decided by
  `R_PotentiallyInsideInfiniteShadow` with a near-plane margin), the surface is drawn **depth-pass
  without caps** (`numShadowIndexesNoCaps`).
- Otherwise it is drawn **depth-fail with caps** (`numIndexes`). There is also an intermediate
  no-front-cap case for non-infinite volumes.

### 2.4 Retail `RB_T_Shadow`: the GPL source is not the retail code

**FACT, high.** The 2011 GPL release replaced depth-fail ("Carmack's Reverse", Creative patent
US6384822B1) with a "patent-free work around". That code issues **4 draws** per depth-fail surface
(`D3GPL/draw_common.cpp:1146-1166`), and it has **no two-sided path at all**. Background:
[Tom's Hardware, 2011](https://www.tomshardware.com/news/DOOM-source-code-depth-fail-john-carmack-FPS,14079.html);
`DHEWM3/README.md:228-236`; `DHEWM3/Changelog.md:273-279`, which records that the patent expired and
the code was restored.

The retail `DOOM3.exe` 1.3 decodes as follows. Virtual addresses are listed; each pointer variable was
found from the `push "<name>"` / `call GLimp_ExtensionPointer` / `mov [ptr],eax` sequence in
`R_CheckPortableExtensions`.

| object | address | evidence |
|---|---|---|
| `glConfig.twoSidedStencilAvailable` | byte `0x138b41e` | written after `R_CheckExtension("GL_EXT_stencil_two_side")`, 0x4aa7a3-0x4aa7e8 |
| `qglActiveStencilFaceEXT` | `0x138b358` | 0x4aa7ef-0x4aa7fc |
| `glConfig.atiTwoSidedStencilAvailable` | byte `0x138b422` | probed **only if EXT is absent** (`je 0x4aa803`), 0x4aa803-0x4aa848 |
| `qglStencilFuncSeparateATI` / `qglStencilOpSeparateATI` | `0x138b350` / `0x138b354` | 0x4aa84f-0x4aa86b |
| `qglStencilOp` / `qglEnable` / `qglDisable` | `[0x1705f00]` / `[0x17061e0]` / `[0x1706204]` | used as `StencilOp(KEEP,KEEP,KEEP)`, `Disable(0xB90 = GL_STENCIL_TEST)`, `Enable/Disable(0x8910 = GL_STENCIL_TEST_TWO_SIDE_EXT)` |
| `tr.stencilIncr` / `tr.stencilDecr` | `0x138b060` / `0x138b064` | order matches `D3GPL/tr_local.h:795` and the one-sided depth-pass ops |
| `GL_Cull` | `0x4c14d0` | `CT_TWO_SIDED(2)` -> `Disable(GL_CULL_FACE)`; `CT_FRONT_SIDED(0)` -> `CullFace(GL_FRONT)` (non-mirror); identical to `D3GPL/tr_backend.cpp:161-189` |

The decoded logic of `RB_T_Shadow` (0x4bd485-0x4bd739; `r_useTwoSidedStencil` is read via its
`internalVar` at `[0x7d3d88]+0x24`) is below. Here `ext` means a depth-pass surface without caps.

```
if (r_useTwoSidedStencil) {
  if (twoSidedStencilAvailable) {                         // GL_EXT_stencil_two_side
    ActiveStencilFaceEXT(GL_BACK);   StencilOp(ext ? (KEEP,KEEP,INCR*) : (KEEP,DECR*,KEEP))   // non-mirror
    ActiveStencilFaceEXT(GL_FRONT);  StencilOp(ext ? (KEEP,KEEP,DECR*) : (KEEP,INCR*,KEEP))
    Enable(GL_STENCIL_TEST_TWO_SIDE_EXT); GL_Cull(CT_TWO_SIDED);
    RB_DrawShadowElementsWithCounters(tri, numIndexes);     // ONE draw
    GL_Cull(CT_FRONT_SIDED); Disable(GL_STENCIL_TEST_TWO_SIDE_EXT); return;
  } else if (atiTwoSidedStencilAvailable) {               // GL_ATI_separate_stencil
    StencilOpSeparateATI(GL_BACK, ...); StencilOpSeparateATI(GL_FRONT, ...);  // same ops as above
    GL_Cull(CT_TWO_SIDED); draw once; GL_Cull(CT_FRONT_SIDED); return;
  }
}
// one-sided (our ICD today): TWO culled draws per surface
StencilOp(ext ? (KEEP,KEEP,INCR*) : (KEEP,DECR*,KEEP)); GL_Cull(CT_FRONT_SIDED); draw;   // GL back faces
StencilOp(ext ? (KEEP,KEEP,DECR*) : (KEEP,INCR*,KEEP)); GL_Cull(CT_BACK_SIDED);  draw;   // GL front faces
```

`*` = `INCR_WRAP`/`DECR_WRAP` when `GL_EXT_stencil_wrap` is present (`D3GPL/RenderSystem_init.cpp:413-424`),
otherwise saturating INCR/DECR. For mirror views the faces are swapped; the branch is on
`backEnd.viewDef->isMirror` at `[0x138b824]+0x17d`, which `GL_Cull` reads too.

The one-sided retail code is identical to dhewm3's restored "Carmack's Reverse"
(`DHEWM3/neo/renderer/draw_common.cpp:1443-1465`): **2 draws per surface in both depth-pass and
depth-fail**, not the GPL work-around's 4.

### 2.5 What DOOM 3 sees on our ICD today

**FACT, high** (log lines 69-91 of `EVID/doom3/v5_cfg5_gfxinfo/d3v5_640/doom3v5-retrogl_640x480_32_cfg5.log`):

- `...using GL_EXT_stencil_wrap`
- `X..GL_EXT_stencil_two_side not found`
- `X..GL_ATI_separate_stencil not found`
- `X..GL_ARB_vertex_program not found`
- `X..EXT_depth_bounds_test not found`
- `using ARB renderSystem`
- `PIXELFORMAT: color(32-bits) Z(24-bit) stencil(8-bits)`
- `Two sided stencil not available`

DOOM 3's SIMD choice on this CPU is `MMX & SSE`.

### 2.6 Shadow vertex programs cannot help in the ARB back end

**FACT, high (source) / medium (retail assumed the same)**:

- `R_CreateShadowVolume` uses the vertex-program turbo builder only when
  `tr.backEndRendererHasVertexPrograms && r_useShadowVertexProgram` (`D3GPL/tr_stencilshadow.cpp:1243-1251`).
- `backEndRendererHasVertexPrograms` is true only for the NV20, R200 and ARB2 back ends, and false for
  ARB (`D3GPL/RenderSystem.cpp:582-603`).

So exposing Mesa's software `GL_ARB_vertex_program` (`MESA_FX_ALLOW_VP`, `GL/drivers/glide/fxdd.c:2038-2042`)
would **not** move shadow extrusion out of `DOOM3.exe`. It would only add Mesa's slow VP interpreter if
another back end were ever forced.

### 2.7 Turbo shadows and caching (the CPU side DOOM 3 does itself)

**FACT, high**:

- **Which builder.** Dynamic interactions use **turbo shadows** (`SG_DYNAMIC`). Very large models (over
  3000 units) and dmap's pre-computed "optimized" world shadows (`r_useOptimizedShadows`) use clipped
  static volumes (`D3GPL/Interaction.cpp:839-847,905-925`).
- **Turbo vertex layout.** The CPU turbo builder `R_CreateTurboShadowVolume`
  (`D3GPL/tr_turboshadow.cpp:186-356`) marks each vertex used by a light-facing ("shadowing")
  triangle. `SIMDProcessor->CreateShadowCache` then writes, for each used vertex, **two `idVec4`s
  interleaved**: the vertex itself (w=1) and its projection away from the light (w=0). Vertex `v` and
  `v^1` are the pair.
- **Turbo indices.** There are **6 per silhouette edge** (one quad) plus **6 per shadowing face**
  (near cap and far cap). `numShadowIndexesNoCaps` covers the silhouette quads only, and
  `shadowCapPlaneBits = SHADOW_CAP_INFINITE`.
- **Caching.** Shadow volumes live in the interaction (`surfaceInteraction_t::shadowTris`) and persist
  across frames until the light or entity changes. Their vertices sit in the vertex cache (VBO) and are
  re-uploaded only when purged (`D3GPL/Interaction.cpp:1199-1226`). Static light x static geometry
  therefore costs DOOM 3 **no** per-frame building. Animated models are rebuilt each frame.

**INFERENCE, medium**: with our ICD, every one of these volumes, cached or not, is still re-transformed
on the CPU for every draw, because software T&L cannot keep post-transform data across frames while the
camera moves.

### 2.8 Projection: infinite far plane with a crunch

**FACT, high** (`D3GPL/tr_main.cpp:946-957`):

- `P[10] = -0.999`, `P[14] = -2*zNear`, `P[11] = -1`, `P[15] = 0`, with zNear = `r_znear`, default 3
  (`RenderSystem_init.cpp:79`).
- For a w=0 vertex, `z_c/w_c = 0.999` exactly. The comment explains why: "crunches the Z range slightly
  so w=0 vertexes do not rasterize right at the wraparound point".
- **DOOM 3 never uses depth clamp**: there are no `depth_clamp` strings in the GPL renderer or in the
  retail exe (`strings` finds only `EXT_depth_bounds_test`, `GL_ATI_separate_stencil`,
  `GL_EXT_stencil_two_side`, `GL_EXT_stencil_wrap`).

---

## 3. How our stack executes the shadow pass today

### 3.1 Mesa core already has two-sided state; the extension is simply off

**FACT, high**:

- `_mesa_StencilFunc/Mask/Op` write `[ctx->Stencil.ActiveFace]` (`GL/main/stencil.c:83-244`).
- `_mesa_ActiveStencilFaceEXT` sets `ActiveFace` (`stencil.c:248-264`), and both faces are initialised
  (`stencil.c:274-296`).
- The dispatch slot exists (`GL/glapi/glapioffsets.h:678`, offset 646).
- The extension string defaults OFF (`GL/main/extensions.c:108`). Only `_mesa_enable_sw_extensions`
  turns it on (`extensions.c:223`), and our fx driver does not call that function. It enables
  extensions one by one, and `GL_EXT_stencil_wrap` is one of them (`GL/drivers/glide/fxdd.c:1945`).
- Mesa 6.2 has **no** `StencilOpSeparate` / `StencilFuncSeparate` entry points (grep finds none), so
  `ATI_separate_stencil` would need new dispatch entries.

### 3.2 The fx driver keeps ONE stencil state

**FACT, high**:

- `fxDDStencilFunc/Mask/Op` store whatever parameters the *active-face* call passed into a single
  `unitsState`. `fxSetupStencil` then issues one `grStencilOpExt`, one `grStencilFuncExt` and one
  `grStencilMaskExt` (`GL/drivers/glide/fxsetup.c:2269-2337`). If the extension were advertised as it
  stands, DOOM 3's sequence (BACK ops, then FRONT ops) would leave the FRONT ops programmed for every
  face, and the shadows would be wrong.
- `fxDDClear` clears stencil with `unitsState.stencilWriteMask` (`fxdd.c:202-211`). Under two-sided
  stencil the spec requires the **front** write mask for clears.
- Stencil is in hardware only in 32-bit mode with 24-bit Z (`haveHwStencil = HavePixExt && stencilSize
  && depthSize == 24`, `GL/drivers/glide/fxapi.c:750`). Otherwise `FX_FALLBACK_STENCIL` sends the draw
  to swrast (`fxdd.c:2068-2069`).

### 3.3 The VSA-100 / Glide: single state, native wrap ops, deferred register writes

**FACT, high**:

- `grStencilFunc/Mask/Op` only store their arguments and `INVALIDATE` (`GLIDE/distate.c:764,789,859`).
  At the next draw, `_grValidateState` writes **one `stencilMode` register** (function, ref, mask,
  write mask, enable) and **one `stencilOp` register** (sfail/zfail/zpass), each as a one-register
  group: header plus 1 dword = 8 FIFO bytes (`distate.c:2265-2310`).
- The op encodings include `GR_STENCILOP_INCR_WRAP` (6) and `GR_STENCILOP_DECR_WRAP` (7)
  (`GLIDE/g3ext.h:102-109`).
- There is no per-facing stencil state anywhere in the register set.

### 3.4 The render path the shadow draws take

**FACT, high** (code). The CPU cost shares are from the profile.

1. `GL_POLYGON_OFFSET_FILL` -> `DD_TRI_OFFSET` (`GL/main/polygon.c:254-264`) -> `FX_OFFSET_BIT`. Any
   non-zero raster index makes `fxDDChooseRenderState` install Mesa's **generic per-triangle** tables
   (`_tnl_render_tab_elts`, `fxRenderClippedPoly`) instead of the batched path
   (`GL/drivers/glide/fxtris.c:1311-1345`; the batched path is `fx_render_triangles_elts_batched`,
   `fxtris.c:1220-1240`).
2. Each triangle runs the `t_dd_tritmp.h` offset template. It computes the window-space area `cc`, a
   **division `1.0/cc`**, the two depth slopes, then adds the offset and restores z
   (`GL/tnl_dd/t_dd_tritmp.h:121-140,221-240,287-295`). With DOOM 3's factor 0 the slope term is
   multiplied by zero: the work is wasted. Profile: `triangle_offset` = **2.3 %** of the render
   thread.
3. Each surviving triangle is a separate `grDrawTriangle` call (`fxtris.c:83-89`). Glide's
   `internal_trisetup` **culls on the CPU** with `_grTriCull`: area sign against `cull_mode`, and
   zero area is dropped (`GLIDE/gxdraw.c:209-262,269-290`). In the one-sided path, half of each draw's
   triangles reach Glide only to be culled there.
4. **Mesa clips before anything culls.** `clip_elt_triangles` / `RENDER_TRI` send every triangle with
   a clip bit to `clip_tri_4`, and the triangle function or Glide culls afterwards
   (`GL/tnl/t_vb_render.c:98-106,152-180`). The one-sided path therefore clips the back faces of every
   frustum-crossing shadow triangle in each of its two draws. `clip_tri` restarts `VB->LastClipped`
   for every triangle (`GL/tnl/t_vb_cliptmp.h:177`), so the clipped vertices are transient.
5. **Index heuristic and loopback.** `_tnl_DrawElements` scans every index for `max_elt` and takes the
   range path only when `max_elt < MAX_ARRAY_LOCK_SIZE (3000)` and `max_elt < count`. Otherwise it
   loops back through `glBegin` / `glArrayElement` / `glEnd`, **once per index** (`GL/tnl/t_array_api.c:62-80,356-405`;
   `GL/main/config.h:142`).
   **INFERENCE, medium**: turbo shadows without caps carry about 6 x silhouette-edge indices against
   2 x used-vertex shadow vertices, so `count < max_elt` is common, and large volumes exceed 3000.
   The profile shows `attrib_0_4` (immediate-mode 4-component positions, which only shadow vertices
   are) at 0.5 % and the whole loopback at about 3.3 %.
6. **Vertex formats.**
   - The fx emit is always `SETUP_XYZW|SETUP_RGBA` (`emit_wg`, `GL/drivers/glide/fxvb.c:747`). No
     XYZW-only variant is instantiated (`fxvb.c:149-315`).
   - Glide sends only the parameters the current state needs (`_grUpdateParamIndex`,
     `GLIDE/gglide.c:4448-4560`).
   - The untextured combine always uses **iterated** colour and alpha (`fxsetup.c:1805-1830`).
   - A shadow vertex therefore costs **XY + PARGB + OOZ = 4 dwords**. With a 1-dword packet header, a
     triangle is about 52 FIFO bytes.

### 3.5 Profile attribution of the shadow pass

**FACT** for the sample counts (`EVID/doom3/prof_doom3v5_640.report.txt`; 91,810 samples, 640x480,
12.7 fps, so 1 % of samples is about 0.79 ms per frame). `fxprof` counts samples only while
`wglSwapBuffers` has run in the last 100 ms, so "idle" here means menus and loading, not GPU waits
(`GL/drivers/glide/fxprof.c:12-17,62`).

The per-function **shadow share** is an **INFERENCE, low-medium**. Basis:
- `transform_points4` is shadow-only, because DOOM 3 sets 4-component positions only for shadow caches.
- About 28 % of all transformed vertices are shadow vertices: points4 against points3 time, assuming
  about 1.25x the per-vertex cost.
- `interp_wg` and `clip_tri_4` are dominated by the infinite volumes: interpolation of textured formats
  does not even reach the top 40.

| function(s) | % of samples | assumed shadow share | shadow % of frame |
|---|---|---|---|
| `_mesa_sse_transform_points4_general` | 1.54 | ~100 % | 1.54 |
| `_mesa_x86_cliptest_points4` | 2.11 | ~28 % | 0.59 |
| `emit_wg` | 2.84 | ~50 % (shadow vs depth prepass) | 1.42 |
| `clip_tri_4` + `interp_wg` + `clip_elt_triangles` | 5.95 | ~75 % | 4.46 |
| `triangle_offset` | 2.30 | ~90 % (rest: decals) | 2.07 |
| `_tnl_DrawElements` (index scan, per draw) | 1.44 | ~40 % | 0.58 |
| loopback (`ae_loopback_array_elt`, `wrap_upgrade_vertex`, `attrib_0_3/4`, `copy_to_current`) | 3.31 | ~45 % | 1.49 |
| Glide `_internal_trisetup` + `grDrawTriangle` + cull proc | 8.31 | ~30 % | 2.49 |
| **total, ICD + Glide** | | | **~14.6 % (~11.5 ms/frame)** |

Sanity check: Glide's 8.3 % works out to about 65 k triangle submissions per frame at roughly 200
cycles each. IISWC 2006 measured DOOM 3 `trdemo2` at **136,548 indices = ~45.5 k triangles per frame**
and `trdemo1` at 196,416, with 483 and 776 batches per frame, at 1024x768 on a two-sided-capable GPU
([IISWC 2006 slide 10](https://iiswc.org/iiswc2006/IISWC2006P1.2.pdf)). Our one-sided path doubles the
shadow submissions, which is consistent (**INFERENCE, medium**).

### 3.6 One frame on our stack, measured (GL trace from the box)

**FACT, high.** The source is `EVID/doom3/gllog/renderlog_1.txt`: an `r_logFile 1` capture of one demo1
frame, about 300 frames in, on ICD 0.1.92 at 640x480x32. The whole-frame tally is in the sibling note
`r14-doom3-frame-gltrace.md`. The shadow-pass figures below come from parsing the `RB_StencilShadowPass`
sections of that log.

- **Totals:** 526 shadow `glDrawElements`, i.e. 263 volumes x 2, carrying 40,026 triangles
  (20,013 unique).
  - The frame as a whole: 128,259 triangles in 2,508 draws over 28 lights.
  - Shadows are therefore **31 % of submitted triangles** and **21 % of draws**.
- **Depth-pass vs depth-fail:** 508 draws (32,258 triangles) are depth-pass, `StencilOp(KEEP, KEEP,
  0x8507/0x8508)`. Only 18 draws (7,768 triangles) are depth-fail, `StencilOp(KEEP, 0x8508/0x8507, KEEP)`,
  and those are large because they carry caps.
- **Draw sizes are small:** min 6, p25 12, **median 24**, p75 44, p90 104, max 2,536 triangles.
  416 of the 526 draws have fewer than 50 triangles, and 49 % of the shadow triangles are in draws of
  500 or more. Per-draw fixed cost therefore matters as much as per-vertex cost.
- **Shadow-pass state as traced:**
  - `glDepthFunc GL_LEQUAL`, `glColorMask N N N N`;
  - **`glPolygonOffset 0 1`** with `GL_POLYGON_OFFSET_FILL`;
  - `glStencilFunc GL_ALWAYS 1 255`;
  - `glVertexPointer 4 GL_FLOAT 16`;
  - each volume as `glStencilOp` / draw / `glStencilOp` / `glCullFace` / draw.
- **Every `glPolygonOffset` in the frame has factor 0:** 6x `(0, 1)` for shadows, 31x `(0, -600)` and
  2x `(0, 600)` for decals.

**INFERENCE, medium:** the typical small depth-pass volume probably takes the loopback path. Its
indices cover one silhouette loop (6 per edge), but its shadow cache holds two vertices for *every*
vertex of the shadowing faces (`tr_turboshadow.cpp:255-266`), so `max_elt` far exceeds `count` and
`_tnl_DrawElements` rejects the range path (section 3.4, item 5). In the loopback, each index costs
about 200 cycles, compared with about 80 per unique vertex. This is consistent with `attrib_0_4`
(shadow-only, 4-component immediate positions) showing up in the profile.

---

## 4. The extensions, precisely

**EXT_stencil_two_side** (#268, NVIDIA, "implemented in CineFX (NV30) emulation driver in August 2002,
and shipping in Release 40 in January 2003"). **FACT, high**:

- A `STENCIL_TEST_TWO_SIDE_EXT` enable.
- `ActiveStencilFaceEXT(FRONT|BACK)` selects which state `StencilFunc`, `StencilOp` and `StencilMask`
  update. This holds *whether or not* two-sided testing is enabled.
- With two-sided testing disabled, "the front set of stencil state is always used".
- Facing is "determined in the same manner used for two-sided lighting and face culling". Points,
  lines, bitmaps and image rectangles use the front state.
- "The clear operation always uses the front stencil write mask."
- Initial back-face state: func `ALWAYS`, ref 0, masks all ones, ops `KEEP`.
- The spec notes it "can be faster than the conventional two-pass face culling" approach when the
  application is limited by CPU, transform or setup.

**ATI_separate_stencil** (#289). **FACT, high**:

- `StencilOpSeparateATI(face, sfail, dpfail, dppass)` and `StencilFuncSeparateATI(frontfunc, backfunc, ref, mask)`.
- **Ref and mask are shared** between the faces. There is no enable for separate operation; the
  ordinary `STENCIL_TEST` applies.
- Non-polygon primitives count as front-facing.

**EXT_stencil_wrap** (#176). **FACT, high**: `INCR_WRAP_EXT` = 0x8507 and `DECR_WRAP_EXT` = 0x8508.
"Incrementing the maximum representable value results in 0", i.e. arithmetic modulo 2^s.

**Everitt and Kilgard 2002, section 4.3.** **FACT, high**: "Two-sided stencil testing generates the
same number of stencil buffer updates as the two-pass approach so in fill-limited shadow volume
rendering situations, the advantage of a single pass is marginal. ... Perhaps more importantly,
two-sided stencil testing reduces the CPU overhead in the driver by sending shadow volume polygon
geometry only once." Also: "Because stencil increments and decrements are intermixed with two-sided
stencil testing, the wrapping versions of these operations are mandatory."

Section 2.2.1 records the classic trade-off: the two-pass method "leverages the graphics hardware's
ability to make the face culling determination automatically ... at the cost of rendering the shadow
volume polygons twice", and hardware culling "avoids inconsistencies if the CPU and graphics hardware
determine a polygon's orientation differently in razor's edge cases". On our stack **both** facing
decisions are already made on the CPU (by Mesa or by Glide's `_grTriCull`), so that concern does not
apply as long as one routine decides.

**Context (INFERENCE, medium):** per its status line, two-sided stencil is a DX9-generation feature
(NV30; R300 via the ATI extension). A DX8-class card (GeForce3/4 Ti, Radeon 8500) drew DOOM 3's
shadows with the same two culled passes our ICD forces today. On those cards the second pass cost
GPU vertex throughput. On ours it costs CPU, which is why emulating the DX9 feature pays here.

---

## 5. Offering two-sided stencil on a one-stencil-state rasterizer

The hardware cannot hold two op sets, so the **CPU classifies facing** and the hardware **never
culls** the two-sided draw. Three designs follow.

### 5.1 Facing: compute it once, consistently

- **Unclipped triangles.** Use the window-space area from the emitted `GrVertex` x and y, exactly as
  the existing two-sided-lighting template does: `facing = AREA_IS_CCW(cc) ^ ctx->Polygon._FrontBit`
  (`GL/tnl_dd/t_dd_tritmp.h:124-137`). This is the same sign Glide's culler uses (`gxdraw.c:227-252`),
  and the GL-to-Glide sign mapping is in `fxSetupCull` (`fxsetup.c` ~2550-2583). Zero-area triangles
  cover no pixels and can be dropped from both facings.
- **Triangles that need clipping.** Facing can be decided **before** clipping from the clip-space
  determinant `det[(x0,y0,w0),(x1,y1,w1),(x2,y2,w2)]`. **FACT, high**: Olano and Greer section 5.2 states
  that "the determinant is positive if the triangle is front-facing and negative if the triangle is
  back-facing", and that a zero determinant means a degenerate or edge-on triangle. Algebraically,
  `det = w0*w1*w2 * (twice the projected area)`.
  **INFERENCE, medium-high**: the determinant also gives the facing of the visible part of a triangle
  that crosses w=0.
  Use it with a tolerance band. When `|det|` is tiny relative to the vertex magnitudes, clip anyway
  and decide on the clipped polygon in window space. Otherwise borderline slivers could be counted by
  the wrong op, which shows up as shadow "sparkles".

### 5.2 Option A: in-order facing runs (switch state at each facing change)

- **How:** a new raster bit, for example `FX_TWOSTENCIL_BIT`, in the `t_dd_tritmp.h` family. Compute
  `facing`. If it differs from the face currently programmed, program the other face's
  op/func/mask, then draw.
- **Exact for any ops**, because primitive order is preserved, and it works with the software offset
  template. It handles non-commutative state such as REPLACE, INVERT, saturating ops with interleaved
  faces, depth writes, or colour writes.
- **Cost per facing change through the Glide API:** about 3 calls plus a `_grValidateState`, roughly
  150-300 cycles (**INFERENCE, medium**), plus 8 FIFO bytes per changed register. The frequency
  depends on the data: silhouette quads come in facing runs, and turbo caps put the near and far cap of
  each face next to each other in the index stream (`tr_turboshadow.cpp:334-353`). It can approach one
  change per triangle (**INFERENCE, low-medium**).
- **A cheaper variant:** a small Glide extension in our fork that writes the `stencilOp` register
  directly into the FIFO between triangles. That is about 10-20 CPU cycles plus 8 bytes per change,
  with no validate pass (**INFERENCE, medium**).
- **Open:** whether rapid `stencilOp` changes stall the VSA-100 pipeline. Glide itself never idles the
  chip for state writes, which suggests they are pipelined.

### 5.3 Option B' (recommended): the same transformed vertices submitted twice, via Mesa's multipass hook

**FACT, high**: Mesa's render stage calls `BuildVertices` (the fx emit) **once** and then runs the
primitive loop in `do { ... } while (Multipass && Multipass(ctx, ++pass))` (`GL/tnl/t_vb_render.c:296,308-329`).
Transform, clip-test and emit therefore happen once, and the primitive walk can repeat. The fx driver
already does this for separate specular (`fxMultipass_ColorSum`, `fxtris.c:1582,1620-1680`).

Steps:
- **Pass 0:** program the **front** state (`ctx->Stencil.*[0]`) and draw front faces only.
- `fxMultipass_TwoSideStencil(ctx, 1)`: program the **back** state (`[1]`) and return TRUE.
- **Pass 1:** draw back faces only.
- `fxMultipass_TwoSideStencil(ctx, 2)`: restore and return FALSE.

How the facing filter is applied:
- In the batched element path (`fx_render_triangles_elts_batched`), compute `cc` while building the
  pointer list and keep only triangles of the pass's facing. Glide culling stays disabled.
- In the triangle templates, add an early facing return before the expensive offset slope.
- Pre-clip culling with the determinant of 5.1 means each crossing triangle is clipped only in its
  own pass.

Cost and correctness:
- **GPU:** identical fragments. Two or three register writes per draw: `stencilOp`, `stencilMode` only
  if func/ref/mask effectively differ, and the restore.
- **CPU:** the per-triangle facing test runs twice (about 2 x 10-15 cycles). Everything else runs once.
- **Exactness predicate.** Reordering front and back fragments within a draw is invisible when, for
  both faces:
  - the function is `ALWAYS` (or `NEVER`), so ref and value mask are irrelevant;
  - the write mask is 0xFF;
  - the ops are in {KEEP, INCR_WRAP, DECR_WRAP}, which commute mod 256;
  - depth writes are off (or the depth test is off);
  - colour writes are off.

  DOOM 3's pass meets all of these (sections 2.2 and 2.4). Anything else uses Option A, or a swrast
  fallback as the first, slow but correct version.
- **Ordering bonus.** Drawing the GL **back** faces first reproduces DOOM 3's own one-sided order
  (`CT_FRONT_SIDED` first culls GL_FRONT), so even saturating ops would match the one-sided image
  exactly. Not needed, since we expose wrap.

### 5.4 Option B: one walk, two lists

Classify in a single primitive walk into front and back pointer lists, then draw list F and list B,
each as a batched `grDrawVertexArray`. This is the same cost as B' minus one facing test. It must
**copy clipped vertices** out of the transient `LastClipped` area: 64 B per `GrVertex`,
`GL/drivers/glide/fxglidew.h:117-128`. B' needs no copies, so it is the simpler first implementation.

### 5.5 Which extension to expose

**`GL_EXT_stencil_two_side` only.** It is enough: DOOM 3 probes EXT first and takes the ATI path only
when EXT is missing (section 2.4). Mesa 6.2 already carries its state, its dispatch slot (646) and its
enable. `ATI_separate_stencil` would need new dispatch entries and buys nothing for DOOM 3. GL 2.0's
`*Separate` functions do not apply to a 1.2 ICD. Expose it only when `haveHwStencil` is true; in 16-bit
mode stencil is software anyway.

### 5.6 Implementation checklist

1. `fxDDInitExtensions`: `_mesa_enable_extension(ctx, "GL_EXT_stencil_two_side")` when `haveHwStencil`.
2. `fxSetupStencil` and the stencil hooks: stop trusting hook arguments. Read
   `ctx->Stencil.{Function,Ref,ValueMask,WriteMask,FailFunc,ZFailFunc,ZPassFunc}[face]` when
   validating, and treat `_NEW_STENCIL`, which includes the TWO_SIDE enable, as `FX_NEW_STENCIL`.
3. `fxDDClear`: use `ctx->Stencil.WriteMask[0]` (front) for stencil clears.
4. `fxCheckIsInHardware` / `fxDDChooseRenderState`: when `Stencil.Enabled && TestTwoSide` and the
   per-face states differ in effect, install the two-sided multipass. Chain it with or exclude
   `fxMultipass_ColorSum`, which uses the same hook and is unused in DOOM 3's shadow pass. If GL face
   culling is also enabled, skip the culled facing's pass.
5. Facing filter in the batched elts path and the `t_dd_tritmp.h` instances. Pre-clip determinant
   culling in `clip_elt_triangles`, which also speeds up the one-sided path.
6. Tests, following the repo's own rule:
   - `tests/native/test_twoside_predicate.c` (commutation predicate; asserts both the old one-pass
     result and the new one);
   - a native test of the determinant's facing sign against the window-area sign;
   - an on-target GL check that a stencil image from one-sided equals the two-sided image bit for bit;
   - in DOOM 3 itself, `r_useTwoSidedStencil 0/1` within one boot, with identical screenshots from
     `d3shots.py` and the fps delta.

---

## 6. Cost model

### 6.1 Per-unit CPU costs on the 2 GHz Athlon XP

**INFERENCE, low-medium**: these are instruction-count estimates, cross-checked against the profile
shares.

| unit | cycles |
|---|---|
| vertex, range path: SSE 4x4 transform + clip test/project + `emit_wg` | ~20 + ~25 + ~35 = **~80** |
| index, loopback path: dispatch, attribute copy and immediate-mode wrap, then the per-vertex pipeline (per *index*, not per unique vertex) | **~200** |
| triangle, render loop + `triangle_offset` (area, 1/cc, slopes) | ~60-80 |
| triangle, Glide cull test only (culled) | ~30-50 |
| triangle, Glide full setup, 4-dword vertices, about 52 FIFO bytes | ~150-250 |
| clipped triangle, frustum clip with `interp_wg` new vertices and fan submit | ~400-1000 |
| facing classification (window area) | ~10-15 |
| state switch through the Glide API (3 calls + validate) | ~150-300 |

### 6.2 Savings by lever, from section 3.5 (% of frame time at 640x480, 12.7 fps)

**INFERENCE, low-medium**.

| lever | what it removes | est. saving |
|---|---|---|
| cull-before-clip (determinant), also helps one-sided | clipping of the culled half of crossing triangles | ~2.2 % |
| two-sided stencil (B' with facing filter), on top of the above | 2nd transform (0.77), clip test (0.30), emit (0.71), index scan (0.29), loopback half (0.75), offset half (~0.9), Glide cull tests (~0.5) | ~4.2 % |
| ... plus the per-draw fixed cost of the 263 removed draws (section 3.6: 10 % of all draws, mostly small): state update, array binding, pipeline and Glide validation at ~5-10 k cycles each | | ~0.8-1.7 % |
| **subtotal: EXT_stencil_two_side done properly** | | **~7-8 % -> ~13.6-13.8 fps** |
| hardware depth bias for factor-0 offset (section 7.1) | rest of `triangle_offset`; enables batched `grDrawVertexArray` | ~1.5 % |
| loopback-free DrawElements (section 7.2), all draws | most of the 3.3 % loopback | ~2 % |
| guard band for shadow side-plane clipping (section 7.4) | part of the remaining shadow clipping | ~1 % |
| **package** | | **~11-13 % -> ~14.2-14.5 fps** |

A worked example for one shadow surface, to show where the 40 % comes from (**INFERENCE, low**):
500 triangles, 300 vertices on the range path, 40 % of triangles crossing the frustum. This is the
size class that holds about half of all shadow triangles (section 3.6). The median volume (24
triangles) is dominated by per-draw cost instead, so two-sided stencil saves close to half of its cost
outright.

| path | composition | cycles |
|---|---|---|
| one-sided, 2 draws | 2 x (draw/scan ~5k + 300x80 + 500x70 + 200x600 clip + Glide 250x40 + 250x200) | ~485k |
| two-sided, B' | draw/scan ~5k + 24k + 2x500x12 + 500x70 + 200x600 + 500x200 | ~296k |

That is about 40 % less ICD and Glide work on the shadow pass.

### 6.3 GPU cost

**FACT, high**: two-sided emulation leaves the **same fragments** with the same stencil updates
(Everitt and Kilgard section 4.3). Per draw it adds 16-24 FIFO bytes of register writes (B'), or
8 bytes per facing change (A). Triangle data is unchanged: each shadow triangle is sent once in both
schemes, because the culled half never reaches the FIFO.

Fill (**INFERENCE, medium**):
- We measured about 1.1 Gpix/s for four chips without AA (CLAUDE.md, the vcr-kmd row: "1124.6 vs
  1124.5 Mpix/s").
- Ten full-screen stencil layers at 640x480 (3.1 Mpix) take about 3 ms against a 78.7 ms CPU frame.
- In SLI AA each chip renders the whole frame, so 4x AA brings that to about 11 ms and 8x to more.
- Shadow fill matters only under AA or at high resolution, and two-sided stencil does not change it.
- IISWC found 34 % of DOOM 3 fragments are colour-masked (depth prepass plus stencil shadows), and
  Z/stencil is the heaviest stage on modern GPUs ([slide 19](https://iiswc.org/iiswc2006/IISWC2006P1.2.pdf)).

The per-light stencil clear is a hardware fast-fill of the scissor rect: `grBufferClearExt` under
`grClipWindow` (`fxdd.c:355-372`, `fxsetup.c:2481-2514`).

---

## 7. Companion levers on the same pass

### 7.1 Hardware constant depth bias for `glPolygonOffset(0, units)`

- **FACT, high**: with `GR_DEPTHBUFFER_ZBUFFER`, Glide turns on `SST_ENZBIAS` (fbzMode bit 16;
  `GLIDE/gglide.c:3740-3772`, `incsrc/h3defs.h:765`). `grDepthBiasLevel(level)` writes the **24-bit**
  `zaColor` depth field (`GLIDE/distate.c:1294-1304,2207-2224`; `SST_ZACOLOR_DEPTH` = 0xFFFFFF,
  `h3defs.h:978-979`).
- **Precedent, FACT, high**: Mesa 6.4's DRI tdfx driver for the same Voodoo 3/4/5 family programs
  `grDepthBiasLevel(OffsetUnits * TDFX_DEPTH_BIAS_SCALE)` with the scale at 128
  ([tdfx_state.c:361-385](https://gitlab.freedesktop.org/mesa/mesa/-/raw/mesa_6_4/src/mesa/drivers/dri/tdfx/tdfx_state.c),
  `tdfx_context.h:188`, `tdfx_render.c:677-679`).
- **Correctness under GL, INFERENCE, high**: the offset is `factor x maxslope + r x units`, and `r` is
  implementation-defined. When factor = 0 a constant bias *is* the spec. Mesa's own `MRD` is 1.0 window
  unit (`GL/main/depth.c:179`).
- DOOM 3 uses factor 0 everywhere: shadows `(0, +1)`, decals `(0, -600 x material)`
  (`RenderSystem_init.cpp:130-133`). The traced frame confirms it: 39 of 39 `glPolygonOffset` calls
  have factor 0 (section 3.6).
- **Effect:** drop `FX_OFFSET_BIT` when `OffsetFactor == 0`. `triangle_offset` disappears, and the
  shadow and decal draws move to the **batched** path.
- **Open:** the VSA-100's units, sign extension and clamping in 24-bit Z mode. Note the `level*=256`
  under `forced32BPP`, `distate.c:1302`. Verify on silicon: coplanar quads with bias +/-1, +/-256 and
  depth read back with `grLfbReadRegion`.

### 7.2 Remove the immediate-mode loopback from `glDrawElements`

Replace the `max_elt < count` rejection (`t_array_api.c:399-403`) with **index compaction**:
1. Stamp the referenced vertices.
2. Build a remap.
3. Gather into a dense temporary array.
4. Run the normal pipeline once per *unique* vertex.

**INFERENCE, medium**: the CPU cost is about 2-3 cycles per index plus a gather per unique vertex,
against roughly 200 cycles per index today. It fixes the >3000-vertex case too, by chunking. This lever
matters on its own and also decides how much two-sided stencil saves on loopback draws.

For DOOM 3's typical small depth-pass volume (median 24 triangles = 72 indices over about 24 unique
loop vertices, section 3.6), compaction costs about 72 x 3 + 24 x 80, roughly 2 k cycles. The
loopback costs about 72 x 200, roughly 14 k cycles, and the range path costs about 80 per vertex over
the *whole* shadow cache.

### 7.3 Cull before clip

Section 5.1. **INFERENCE, medium-high**: this halves the shadow clipping (the single biggest shadow
item, ~4.5 % of the frame) even without two-sided stencil. Keep a tolerance band so that borderline
triangles are decided after clipping, in window space.

### 7.4 Guard band, and a correction to the DOOM 3 README

- **FACT, high**: Napalm has a hardware guard band, `renderMode` bit 21 (`SST_RM_ENGUARDBAND`), which
  Glide enables by default (`FX_GLIDE_GBC`=1; `GLIDE/gsst.c:4177-4179`, `gpci.c:1872`,
  `incsrc/h3defs.h:134`).
- **Unknown:** its coordinate range. Glide's sanity assert uses |x|,|y| < 2048 (`gxdraw.c:312-318`).
- Our ICD has no guard-band code; there is no "guard" in the fx or tnl sources.
- **Correction, INFERENCE from the projection algebra, high**: `EVID/doom3/README.md` says the extruded
  shadow vertices "sit at infinity (w = 0), outside any finite guard band". In **object/eye space** they
  have w=0, but in clip space `w_c = -dz_eye`. When the extrusion direction points away from the viewer
  (`dz<0`), the vertex projects to a **finite** vanishing point (Everitt and Kilgard section 3.2.1: such
  a vertex "is not clipped by the far plane"). Only directions toward the viewer (w_c < 0, which need
  near clipping anyway) or exactly sideways (w_c = 0) are unbounded. **INFERENCE, medium**: a guard band
  will therefore remove part of the shadow clipping, but not all of it.

### 7.5 Scissor-frustum trivial reject

**INFERENCE, medium**:
- DOOM 3 sets a tight per-surface or per-light scissor (section 2.2). Computing four extra clip codes
  against the scissor's sub-frustum lets the ICD drop triangles wholly outside the scissor rect before
  clipping and before Glide.
- This is exact, because fragments outside the scissor never update stencil.
- Real clipping still uses the viewport or guard band, so it adds no new clips.
- **Open:** whether the VSA-100's clip window also saves fill on triangles outside it. The pixel
  counters can measure this.

### 7.6 A slimmer stencil-only vertex

When colour writes and texturing are both off:
- program a constant colour combine so that Glide stops sending PARGB (52 -> 40 FIFO bytes per triangle);
- add an `XYZW`-only emit variant.

**INFERENCE, medium**: worth about 15-20 cycles per vertex plus about 25 % less shadow FIFO traffic.
This is a small item.

---

## 8. `EXT_depth_bounds_test`: do not expose

**FACT, high** (spec #297):
- The test "has NO dependency on the fragment's window-space depth value". It compares the depth
  **stored** at the pixel against [zmin, zmax].
- It sits after the scissor test and before the alpha test, so a failing fragment never updates
  stencil.
- "If there is no depth buffer, it is as if the depth bounds test always passes."
- DOOM 3 calls `glDepthBoundsEXT(surf->scissorRect.zmin, zmax)` per shadow surface **only if the
  extension exists** (`D3GPL/draw_common.cpp:1103-1106,1211-1225`).

Emulation options. **INFERENCE, medium-high**, based on the VSA-100 having no early rejection
(`EVID/reinventfx/README.md`, "full-cost fill on a chip without early Z").

- **Scissor:** impossible. The test bounds a *depth* range, not an XY range.
- **Per-pixel via stencil marking:** two scissored pre-passes at constant depth. The VSA-100 can
  compare a constant (`GR_DEPTHBUFFER_ZBUFFER_COMPARE_TO_BIAS`, `SST_ZCOMPARE_TO_ZACOLOR`,
  `gglide.c:3767-3772`) and mark pixels with stored < zmin or > zmax in a reserved stencil bit. Costs:
  - 2 x the scissor area of extra fill per surface;
  - a reserved bit that collides with DOOM 3's 128 bias, since bit 7 is set by the clear;
  - the rejected fragments still pass through the VSA-100's pipeline.

  Net result: more fill, none saved.
- **CPU whole-triangle reject using the bounds:** in depth-pass, drop triangles whose minimum z >
  zmax; in depth-fail, drop those whose maximum z < zmin. This saves CPU but is **not** the per-pixel
  semantics: stencil values outside the bounds would differ from a real implementation, so the
  extension cannot honestly be exposed with it. DOOM 3's silhouette quads straddle zmax in any case,
  so the gain would be small.

---

## 9. Depth clamp, and the infinite far plane in Glide

**FACT, high**:
- DOOM 3 does not use depth clamp (section 2.8).
- Its infinite far plane needs nothing from Glide. Mesa's far-plane test `z_c > w_c` never fires for
  points in front of the eye: `z_c - w_c = 0.001 z_e - 2n < 0`.
- Near clipping proceeds as usual.
- The emit maps NDC z to `ooz = s[10] z + s[14]` with `DepthMaxF = 2^24-1` (`GL/drivers/glide/fxvbtmp.h:50-52,140-147`;
  `GL/main/depth.c:169-170`; `GL/main/matrix.c:615-616`). So w=0 vertices land at about 16,768,826,
  below the 24-bit maximum, which is what id's 0.999 crunch is for.

**NV_depth_clamp, INFERENCE, medium-high: no.** The spec disables near/far clipping and clamps
**per fragment** to the depth range. The VSA-100 has no per-fragment z clamp. Clamping per vertex is
wrong for triangles that cross the boundary. An exact CPU emulation must still clip at w = epsilon and
split off the part in front of the near plane flattened to z_near, which is more clipping work.

---

## 10. Quality compared with a DX8-class card

- **FACT, high**: identical. The stencil arithmetic is the same (8-bit, wrap), Z is 24-bit like a
  GeForce3, and depth-pass versus depth-fail is the engine's choice. Two-sided emulation with
  commutative ops is bit-exact against the one-sided image.
- **INFERENCE, medium**: two places can move a pixel:
  1. switching polygon offset from the per-triangle software z to the hardware bias (z rounding);
  2. clipped-triangle facing decisions on razor-edge slivers, handled by the tolerance band in 5.1.

  Test each separately with screenshot comparison.
- Under SLI AA every chip keeps its own Z and stencil, so the shadows are supersampled, which is better
  than a DX8 card without AA.
- DOOM 3's lighting on this card is a separate matter: it is flat because there is no DOT3 (not this
  topic).

---

## 11. ReinventFX

**FACT**: the article lists "SSE1/2/3/4/4a optimizations, two-sided stencil, and FXT1 texture
compression", says that for D3-4-V5 "the full suite of stencil shadows is accelerated by ReinventFX and
even cut alpha features like self-shadowing have been re-enabled", and reports "a measurable 1.3 fps
gain in Doom3" from a new Glide3 DLL. It also says the drivers "reach their full potential when paired
with very powerful CPUs". No mechanism is given (article PDF; `EVID/reinventfx/README.md`).

**INFERENCE, medium**: on a VSA-100, two-sided stencil can only be CPU-side facing classification with
stencil-state switching or split submission. Their claim is the same technique as section 5, and its
payoff scales with the CPU, which fits their "powerful CPU" remark. Their DOOM 3 is a remake, so its
shadow load is not comparable with retail 1.3.

---

## 12. Risks and open questions

1. Per-frame shadow counts over the whole demo. One frame is measured (section 3.6). For the
   distribution across demo1, use `r_showPrimitives 2`: it gives `st`/`sv` and `t`/`v`.
   `c_shadowIndexes` counts **per draw call** (`D3GPL/tr_render.cpp:117-120`), so one-sided shows
   doubled numbers.
2. What share of shadow draws hits the loopback. Add ICD counters (loopback indices; 4-component
   vertices; clipped triangles) to `RETROGL_PROF`.
3. The units, sign and clamp of the VSA-100 depth bias in 24-bit mode.
4. The coordinate range of the guard band.
5. Whether frequent `stencilOp` register writes stall the chip, which decides how viable Option A is.
6. Whether clip-window-rejected pixels cost fill cycles.
7. An upper bound on the whole shadow cost: `r_shadows 0` versus 1. This also gates front-end creation
   (`tr_stencilshadow.cpp:1225`), so it includes `DOOM3.exe` work.

---

## 13. Recommendations, in order

1. **Measure first** (one boot): `r_showPrimitives 2`, `r_shadows 0/1`, and the extended `RETROGL_PROF`
   counters.
2. **Implement `GL_EXT_stencil_two_side`**:
   - Option B' (multipass over one VB, facing filter, commutation predicate);
   - Option A or a swrast fallback for any other state;
   - front write mask for clears;
   - expose only with hardware stencil.

   A/B it with DOOM 3's `r_useTwoSidedStencil 0/1`, and land it with the regression tests listed in 5.6.
3. **Hardware depth bias for factor-0 polygon offset.** Verify the scale on silicon first.
4. **Cull before clip** with the clip-space determinant and a tolerance band.
5. **Index compaction** instead of the `glDrawElements` loopback.
6. **Guard band** (another note's topic). Correct the README sentence about w=0 vertices.
7. **Scissor-frustum trivial reject**, then the **slim stencil-only vertex**.
8. **Do not expose** `EXT_depth_bounds_test`, `NV_depth_clamp`, or `ATI_separate_stencil`, which is
   redundant for DOOM 3.

---

## Sources

- Khronos registry: [EXT_stencil_two_side](https://registry.khronos.org/OpenGL/extensions/EXT/EXT_stencil_two_side.txt), [ATI_separate_stencil](https://registry.khronos.org/OpenGL/extensions/ATI/ATI_separate_stencil.txt), [EXT_stencil_wrap](https://registry.khronos.org/OpenGL/extensions/EXT/EXT_stencil_wrap.txt), [EXT_depth_bounds_test](https://registry.khronos.org/OpenGL/extensions/EXT/EXT_depth_bounds_test.txt), [NV_depth_clamp](https://registry.khronos.org/OpenGL/extensions/NV/NV_depth_clamp.txt)
- [Everitt and Kilgard 2002, arXiv cs/0301002](https://arxiv.org/pdf/cs/0301002) (sections 2.2.1, 3.2.1, 4.1-4.3)
- [Olano and Greer 1997](https://userpages.cs.umbc.edu/olano/papers/2dh-tri/2dh-tri.pdf) (section 5.2)
- [id-Software/DOOM-3 GPL source](https://github.com/id-Software/DOOM-3) @ a9c49da: `neo/renderer/draw_common.cpp`, `draw_arb.cpp`, `tr_render.cpp`, `tr_main.cpp`, `tr_turboshadow.cpp`, `tr_stencilshadow.cpp`, `Interaction.cpp`, `RenderSystem.cpp`, `RenderSystem_init.cpp`, `tr_backend.cpp`
- [dhewm3](https://github.com/dhewm/dhewm3) @ 505c5c8: `neo/renderer/draw_common.cpp:1384-1466`, `README.md:228-236`, `Changelog.md:273-279`
- [Tom's Hardware on the edited DOOM 3 GPL shadow code](https://www.tomshardware.com/news/DOOM-source-code-depth-fail-john-carmack-FPS,14079.html)
- [id.sdk r_showPrimitives description](https://iddevnet.dhewm3.org/doom3/index.html)
- [Roca et al., IISWC 2006](https://iiswc.org/iiswc2006/IISWC2006P1.2.pdf)
- Mesa 6.4 DRI tdfx: [tdfx_state.c](https://gitlab.freedesktop.org/mesa/mesa/-/raw/mesa_6_4/src/mesa/drivers/dri/tdfx/tdfx_state.c)
- Retail `DOOM3.exe` 1.3 disassembly (staged library copy, md5 above): VA 0x4aa7a3-0x4aa86b (extension setup), 0x4bd2e5-0x4bd739 (`RB_T_Shadow`), 0x4c14d0 (`GL_Cull`)
- Measured frame trace: `EVID/doom3/gllog/renderlog_1.txt` (the shadow-pass statistics were parsed for
  this note) and the sibling note `r14-doom3-frame-gltrace.md`
- Local: our ICD, Glide and evidence files, as cited inline
