# r07 — CPU T&L performance: a fast software-T&L ICD for DOOM 3 on a 2 GHz Athlon XP

Key `r07-cpu-tnl-performance` · 2026-12-15 · research only (no code changed, nothing pushed, no fleet
contact). Scope: our MesaFX 6.2.2 ICD (0.1.91 profiled, 0.1.92 current), our h5 Glide 3, DOOM 3 1.3's
ARB back end with the 2-byte start-check bypass, on the Voodoo 5 6000 + Athlon XP 2400+ (2004 MHz, SSE1 +
3DNow!/3DNow!+, no SSE2, one core, 256 KB L2) in `.124`.

**Conventions.** **FACT** means read in source, in a binary, or in a measurement, and cited.
**INFERENCE** means my reasoning or estimate, marked as such. Every claim has a confidence: high, medium
or low. Frame-time arithmetic: the profiled run ran at 12.5 fps, or 80 ms a frame. The profiler samples
the render thread's EIP about once a millisecond, only while frames are swapping (`fxprof.c:10-17,62`),
so **1 % of samples ≈ 0.8 ms per frame** (INFERENCE: this assumes uniform sampling; medium).

Path aliases used in citations:

| alias | path |
|---|---|
| `MESA` | `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl/src/mesa` (our MesaFX 6.2.2 fork) |
| `GLIDE` | `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5` (our h5 Glide) |
| `EVID` | `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215` |
| `VC` | `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom` |
| `H5SRC` | `/home/voidsstr/development/retro-3dfx/3dfx Driver Code/H5` (3dfx's own H5/Napalm driver source, read for guidance) |
| `SGLSRC` | `/home/voidsstr/development/retro-3dfx/3dfx Driver Code/SWLIBS/OPENGL/GLIDE3X` (3dfx/SGI vintage OpenGL ICD) |
| `D3` | `https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/` (GPL source; retail 1.3 differs in places, see §3.5) |
| `D3EXE` | `/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe` (retail 1.3, 5,832,704 B, md5 7cd77c22b38c223ef1047083e374875a; the profiled `DOOM3_V5.exe` differs only by 2 bytes at file offset 0xaac51 — `EVID/doom3/README.md:40`) |
| `M70` | `https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa_7_0/src/mesa/` (Mesa 7.0, for what later Mesa did) |
| `Q3` | `https://github.com/id-Software/Quake-III-Arena/blob/dbe4ddb10315479fc00086f08e25d968b4b43c49/code/renderer/` |
| `PROF` | `EVID/doom3/prof_doom3v5_640.txt` symbolised again with `scripts/benchmarks/icdprof.py --top 220`, using the exact ICD (`VC/out/opengl32_retail_v0.1.91.dll`) and Glide (`EVID/opt_round1/bin/glide3x_h5_samemode_104fa84_0fa2da0a.dll`) that ran |

---

## 1. The answer in brief

1. **DOOM 3's cost in our ICD is mostly avoidable work, not slow work.** This is a different finding
   from the Quake II/III campaigns. Every micro-optimisation tried there came out inert or worse:
   an SSE cliptest, an SSE emit, batching on the clipped path, strips, and batching inside Glide
   (`VC/CHANGELOG.md:1150-1176,1672-1694`; `VC/OPTIMIZATION-RESEARCH.md:100-122`; `VC/README.md:1598-1600`).
   DOOM 3 instead hits structural problems, and each of them multiplies work:
   - **(a) Many DrawElements calls take the immediate-mode loopback**, so every index is
     re-transformed as a separate vertex (§4.1).
   - **(b) Shadow volumes run per-triangle polygon offset**, and that also turns batching off (§4.5).
   - **(c) Each shadow volume is drawn twice.** Retail 1.3 would draw it once if the ICD exposed
     `GL_EXT_stencil_two_side` (§3.5, proven by disassembling `D3EXE`).
   - **(d) Every pass re-transforms the same vertex buffer.** Mesa 6.2 still has CVA replay
     machinery, but DOOM 3 never locks its arrays (§4.2).
   - **(e) Infinite shadow volumes are clipped in software with no guard band**, although the
     VSA-100 has one in hardware (§4.7, §5-T5).
2. **Ceiling (Amdahl):** our ICD is 42.7 % of the frame and Glide's triangle path another 9.3 %. Even an
   ICD that cost nothing would give 1.75× (12.7 → ~22 fps). The ranked programme below is a realistic
   −30…−55 % of ICD time, or **−13…−24 % of frame time (≈ +15…+30 % fps, 12.7 → ~14.6-16.7 fps at
   640x480)** (INFERENCE, medium-low). §7 discounts the overlaps between items. The raw sum of every
   estimate is higher, 20-34 %, but past campaigns saw many items come out inert. DOOM3.exe's
   own 29 % and 8 % of time blocked in system calls are outside this topic.
3. **The top five, in order:**
   1. Replace Mesa 6.2's DrawElements fallback with rebase/compaction/splitting (~4.5-7 %).
   2. Polygon offset → `grDepthBiasLevel` whenever the factor is 0, which DOOM 3 always uses
      (~2.5-3 %, low risk).
   3. Expose and emulate `GL_EXT_stencil_two_side` (~5-6.5 % alone, ~2.5-3.5 % after items 1-2).
   4. Implicit CVA: reuse transformed vertices across consecutive draws of the same VBO range with
      the same matrices, through Mesa 6.2's existing replay (~2-4 %).
   5. Guard-band clipping folded into the projection, as 3dfx's own D3D HAL did (~1.5-3.5 %; measure
      the X/Y share of clipping first).
4. **SSE or 3DNow! on this CPU?**
   - Our build compiles both. At run time Mesa installs the 3DNow! transforms and then overwrites them
     with SSE (`MESA/x86/common_x86.c:340-366`). The profile confirms SSE runs
     (`_mesa_sse_transform_points3_general` 3.2 %).
   - On the K7 the two have **equal peak throughput**. Measured streaming kernels on an Athlon XP
     2080 MHz differ by ±13 % either way.
   - 3DNow! has a horizontal add (PFACC), a 3-cycle reciprocal estimate (PFRCP) refinable to 24 bits,
     and the Mesa routine already prefetches. The cliptest is x87 `FDIV` (16-cycle, non-pipelined).
   - So 3DNow! is the better *instruction set* for the parts that are not plain 4×4 transforms:
     projection, dot products, packing.
   - The transform choice itself is worth at most ~1 % and costs nothing to A/B: run with
     `MESA_NO_SSE=1`.

---

## 2. Baseline: where the 80 ms go (re-symbolised profile)

FACT, from `PROF` (91,810 busy samples; DOOM3_V5 demo1, 640x480x32, 4 chips no AA, ICD 0.1.91). The
grouping is mine; the per-function counts are the tool's.

| group | functions (samples) | samples | % frame | ms/frame |
|---|---|---|---|---|
| **Immediate-mode loopback** (Mesa's DrawElements fallback) | `_tnl_wrap_upgrade_vertex` 920, `_ae_loopback_array_elt` 664, `attrib_0_3` 623, `attrib_0_4` 466, `_tnl_copy_to_current` 363, `reset_attrfv` 230, `_tnl_flush_vtx` 226, `fallback_drawelements` 122, `attrib_8_2` 110, `_tnl_fixup_vertex` 73, Vertex3fv/4fv/VertexAttrib2fv wrappers 232, Begin/End 60, `_tnl_wrap_buffers` 24, `attrib_3_4` 21 | 4,134 | 4.50 | 3.6 |
| DrawElements entry (index max-scan, validate, element import) | `_tnl_DrawElements` 1,324, `_mesa_validate_DrawElements` 79, `_ac_import_elements` 73 | 1,476 | 1.61 | 1.3 |
| Transform (SSE asm) | `_mesa_sse_transform_points3_general` 2,936, `…points4_general` 1,415, `…points3_3d_no_rot` 21 | 4,372 | 4.76 | 3.8 |
| Cliptest + perspective divide (x87 asm) | `_mesa_x86_cliptest_points4` | 1,940 | 2.11 | 1.7 |
| Clipping (clipper, interp, clip render paths) | `clip_tri_4` 3,092, `interp_wg` 1,754, `interp_wgpt0t1` 237, `interp_wgpt0` 192, `interp_wgt0` 111, `clip_elt_triangles` 616, `clip_render_triangles_verts` 96, `fxRenderClippedPoly` 184, `fxFastRenderClippedPoly` 78, `_tnl_render_poly_elts` 280 | 6,640 | 7.23 | 5.8 |
| Emit (GrVertex build) | `emit_wg` 2,611, `emit_wgpt0t1` 1,046, `emit_wgpt0` 855, `emit_wgt0` 663 | 5,175 | 5.64 | 4.5 |
| Per-triangle polygon offset | `triangle_offset` | 2,110 | 2.30 | 1.8 |
| Object-linear texgen | `dotprod_vec3` 886, `_mesa_vector4f_clean_elem` 269, `texgen` 178, `_mesa_TexGenfv` 190, `check_texgen` 82, validate/run stage 131 | 1,736 | 1.89 | 1.5 |
| Unclipped render dispatch | `fx_render_triangles_elts_batched` 220, `fxRenderPrimitive` 168, `_tnl_render_triangles_elts` 137, `run_render` 115, others 39 | 679 | 0.74 | 0.6 |
| Pipeline / array binding | `_tnl_vb_bind_arrays` 432, `fxRunPipeline` 257, `_tnl_validate_pipeline` 243, `_ac_import_texcoord` 241, `_tnl_run_pipeline` 199, `run_vertex_stage` 169, others 314 | 1,855 | 2.02 | 1.6 |
| Name lookups (buffer/texture binds) | `_mesa_HashLookup` 968, `_mesa_BindBufferARB` 289, `_mesa_BindTexture` 214 | 1,471 | 1.60 | 1.3 |
| Buffer-object data copies | `_mesa_memcpy` 714, `_mesa_realloc` 357 | 1,071 | 1.17 | 0.9 |
| Rest of the ICD (state, texture setup, combiners) | | 6,585 | 7.17 | 5.7 |
| **ICD total** | | **39,244** | **42.7** | **34.2** |
| Glide triangle submission | `_internal_trisetup` 6,179, `grDrawTriangle` 1,101, `grDrawVertexArray` 524, `__trisetup_Default_win_cull_valid` 345, `_grDrawVertexList` 304, others 96 | 8,549 | 9.31 | 7.4 |
| Glide LFB reads | `grLfbReadRegionOrigin` | 1,713 | 1.87 | 1.5 |
| Glide state and other | | 4,177 | 4.55 | 3.6 |
| DOOM3_V5.exe (no symbols) | front end, CPU shadow volumes, skinning | 26,877 | 29.3 | 23.4 |
| ntdll at **0x7c90e4f4** | one EIP | 7,341 | 8.0 | 6.4 |
| other ntdll / kernel32 / opengl32 / msvcrt | kernel32 1,926 of its 2,000 samples fall in one 36-byte range, 0x7c8097d0-0x7c8097f3 | 3,909 | 4.3 | 3.4 |

Notes:
- The 7,341 ntdll samples all sit on one address, 0x7c90e4f4. On XP SP2/SP3 that is the return point
  of every system call (`ntdll!KiFastSystemCallRet`), so the render thread was **blocked in the kernel
  for ~8 % of the frame**. That is not user-mode CPU work and no T&L change touches it
  (INFERENCE; medium-high: the address is the well-known XP SP3 value and the profiler's own README
  calls this "system-call returns", `EVID/doom3/README.md:61`). Worth its own investigation, for
  example kernel-mode samples or ETW.
- The kernel32 hot range is a tiny leaf function, not Mesa's TLS. The ICD reads its context from a
  global: `attrib_0_3` begins `mov 0x63564940,%edi`, which is `_glapi_Context`, not `TlsGetValue`
  (FACT from disassembly of the 0.1.91 DLL). Unidentified; low priority.
- Groups that are T&L proper: loopback, scan, transform, cliptest, clipping, emit, offset, texgen,
  dispatch. Together **30.7 % ≈ 25 ms/frame**.

---

## 3. What DOOM 3 1.3 sends us (ARB path, no bump mapping)

### 3.1 Pass structure per frame (FACT)
- **Depth fill:** every visible opaque surface once (`D3/draw_common.cpp#L350-L420`, `RB_T_FillDepthBuffer`).
  Interactions then test against it with **`GL_EQUAL`** (`D3/draw_arb.cpp#L497`), so **positions must be
  bit-identical across passes** — the governing correctness rule for every technique here (§8).
- **Per light** (`D3/draw_arb.cpp#L450-L515`): stencil clear, shadow volumes, then interactions.
  - Each interaction on a 2-TMU card is **two draws of the same index list over the same vertex buffer**
    (`RB_ARB_DrawInteraction`, `D3/draw_arb.cpp#L80-L265`).
  - Pass 1 is light falloff into alpha: texgen S, T and Q, where T is constant 0.5 and Q constant 1
    (`#L104-L125`).
  - Pass 2 is diffuse × projected light, texgen S, T, Q on unit 1 (`#L238-L250`).
  - The DOT3 pass is skipped without cube maps and DOT3 (`#L154`).
  - The modelview is only reloaded when the surface's space changes (`D3/draw_common.cpp#L712-L716`),
    so the two passes of an interaction share matrices.
- **Shadows** (`RB_T_Shadow`, `D3/draw_common.cpp#L1053-L1167`) are 4-component vertices (`w` = 1 or 0,
  `qglVertexPointer(4, …)`). Without two-sided stencil each volume is drawn **twice**, front-culled and
  back-culled (`#L1146-L1166`, GPL "patent-free" version; retail differs, §3.5).

### 3.2 Vertex buffers (FACT)
- `r_useVertexBuffers` defaults to 1 and `r_useIndexBuffers` to 0 (`D3/RenderSystem_init.cpp#L73-L74`).
  Our ICD exposes `GL_ARB_vertex_buffer_object` (`MESA/drivers/glide/fxdd.c:2036`), and the profile shows
  `_mesa_BindBufferARB`, so **all of DOOM 3's vertex data reaches us in VBOs; its indices come from
  client memory** (`GL_UNSIGNED_INT`, `D3/Model.h`: `GL_INDEX_TYPE GL_UNSIGNED_INT`).
- Every static allocation is its **own** VBO, made with `glBufferDataARB` (usage `GL_STATIC_DRAW`;
  `GL_STREAM_DRAW` only for the two temp buffers made at init). Surfaces whose geometry changes (dynamic
  models, private and turbo shadow caches) are allocated again, and so re-specified with
  `glBufferDataARB` (`D3/VertexCache.cpp#L184-L186,L230-L300`; call sites `D3/tr_light.cpp#L61,L145,L185`).
- Deforms, decals and GUIs go into a 2 MB per-frame temp VBO via `glBufferSubDataARB`
  (`D3/VertexCache.cpp#L370-L430`).
- `Position()` calls `glBindBufferARB` on every use (`#L115-L137`).

### 3.3 Index lists that defeat Mesa 6.2's heuristic (FACT)
- **Light-culled interaction lists** keep **all of the ambient surface's vertices** but carry only the lit
  triangles' indices. The source says so: "the light surface references the verts of the ambient
  surface" (`D3/Interaction.cpp#L315-L317`).
- **Shadow volumes without caps** draw only the silhouette quads. The GPL comment reads "May not use all
  the indexes in the surface if caps are skipped" (`D3/tr_render.cpp#L111-L136`,
  `D3/draw_common.cpp#L1074-L1100`), and a volume carries `2 × numVerts` shadow vertices.
- **Silhouette quads are emitted as two triangles sharing an edge**, a natural 4-vertex strip
  (`D3/tr_stencilshadow.cpp#L704-L730`).

### 3.4 Polygon offset: the factor is always 0 (FACT)
- `r_offsetfactor` defaults to 0 and `r_offsetunits` to −600 (decals).
- `r_shadowPolygonFactor` defaults to 0 and `r_shadowPolygonOffset` to −1, applied as
  `qglPolygonOffset(0, +1)` with `GL_POLYGON_OFFSET_FILL` for **every shadow volume**
  (`D3/RenderSystem_init.cpp#L130-L133`; `D3/draw_common.cpp#L1204-L1206`).
- Only the debug tools use a non-zero factor (`tr_rendertools.cpp`).
- The retail exe carries the same cvar names, descriptions and the "-600" default string (`strings` of
  `D3EXE`). Confidence that retail matches: medium-high.

### 3.5 Retail 1.3 DOES use `GL_EXT_stencil_two_side` (FACT, from disassembling `D3EXE`)
The GPL `RB_T_Shadow` has no two-sided path, but the retail binary does:
- **The extension is detected.** The code at 0x4aa7b8-0x4aa801 checks for `"GL_EXT_stencil_two_side"`
  (string at VA 0x7603a4), stores the result in a flag byte at 0x138b41e (the
  `glConfig.twoSidedStencilAvailable` field) and loads `glActiveStencilFaceEXT` into 0x138b358.
- **Four call sites use it,** at 0x4bd4b8, 0x4bd4eb, 0x4bd511 and 0x4bd544. The sequence:
  - test a cvar, then the flag;
  - `glActiveStencilFaceEXT(GL_BACK/GL_FRONT)`, each followed by `glStencilOp(…incr/decr…)`;
  - `glEnable(0x8910 = GL_STENCIL_TEST_TWO_SIDE_EXT)`;
  - `GL_Cull(CT_TWO_SIDED)` → **one** `RB_DrawShadowElementsWithCounters` →
    `GL_Cull(CT_FRONT_SIDED)` → `glDisable(0x8910)` (0x4bd572-0x4bd59a).
- The flag test at 0x4bd495-0x4bd49d jumps to the one-sided path when the extension is missing.
- **No `glLockArraysEXT` string exists in the exe.** DOOM 3 never uses compiled vertex arrays.

Confidence: high on the code path; medium that the cvar tested at 0x4bd485 is `r_useTwoSidedStencil`
(default "1", `D3/RenderSystem_init.cpp#L69`).

### 3.6 Projection and what must be clipped (FACT + INFERENCE)
- **The far plane is infinite (FACT).** `projectionMatrix[10] = -0.999`, `[14] = -2·zNear`, `[11] = -1`
  (`D3/tr_main.cpp#L951-L956`), so nothing is far-clipped.
- **Extruded shadow vertices are not all at infinity in clip space (INFERENCE, high).** A
  shadow-extruded vertex (`w_obj` = 0) has `w_clip = -z_eye(direction)`:
  - pointing into the view, it projects to a **finite vanishing point**, which can sit inside a guard band;
  - pointing back toward or beside the viewer, it must be clipped against near/w.
- The evidence README's "extruded vertices sit at infinity (w = 0)" is therefore too pessimistic for a
  guard band. How much of shadow clipping is X/Y and how much is near must be **measured** (§9).

---

## 4. What our ICD does with it

### 4.1 DrawElements: range path or ArrayElement loopback (FACT)
- **The heuristic** in `MESA/tnl/t_array_api.c:390-404` scans every index for the maximum. It takes the
  indexed "range" path only when the maximum index is below `MaxArrayLockSize` (3000,
  `MESA/main/config.h:142`) **and** below the index count. Otherwise it calls `fallback_drawelements`
  (`:62-77`), which is `glBegin` + one `glArrayElement` per index + `glEnd`.
- **That is exactly DOOM 3's normal case** (§3.3), and `fallback_drawelements` shows up in the profile.
- **What the loopback costs:**
  - **No vertex sharing.** Every index occurrence is transformed, cliptested, texgen'd and emitted as a
    new vertex.
  - **Per-index API overhead.** `_ae_loopback_array_elt` is 257 instructions and calls each enabled
    attribute through a function pointer. `attrib_0_3` copies the whole current vertex into the buffer
    (FACT, `objdump` of 0.1.91).
  - **A layout rebuild per draw.** Every state flush resets the immediate-mode vertex layout
    (`reset_attrfv`), so every loopback draw rebuilds it (`_tnl_wrap_upgrade_vertex`,
    `MESA/tnl/t_vtx_api.c:215-330`).
- **Cost per index (INFERENCE, medium-low):** ~80-120 cycles of loopback, plus the full T&L.
- **Share of all transforms:** from the `attrib_0_*`-to-transform sample ratio, **~15-30 %** of
  transformed vertices come through the loopback, each counted 2-3× more often than its unique vertex
  (INFERENCE, low-medium; needs counters, §9).
- Mesa's own heuristic exists because the range path would transform every unused vertex in
  `[0, max]`. For sparse lists (a no-caps shadow volume: ~600 indices over 2,000 shadow vertices) that
  is *worse* than the loopback. Raising the limit alone does not fix it; **compaction** does (§5-T1).
- **Later Mesa fixed this.** Mesa 7.0 never loops back. It rebases min-index draws (`vbo_rebase_prims`)
  and splits oversized ones by copying the referenced vertices through a small vertex cache
  (`vbo_split_copy`) (`M70/tnl/t_draw.c#L340-400`, `M70/vbo/vbo_split.c#L110-160`).

### 4.2 The pipeline already knows how to reuse transforms; DOOM 3 never triggers it (FACT)
- **The replay mechanism exists.** Mesa 6.2's pipeline runs each stage with a `changed_inputs` mask
  (`MESA/tnl/t_pipeline.c:118-155`). The vertex stage **replays its previous outputs** (clip coords,
  NDC, clip mask) when position and matrices are unchanged (`MESA/tnl/t_vb_vertex.c:139,247-262`).
  The fx driver then re-emits only the changed attributes (`MESA/drivers/glide/fxvb.c:708-737`).
- **Only CVA triggers it.** Inputs are left unmarked only under `glLockArraysEXT`
  (`MESA/tnl/t_array_api.c:107-120`). Q3 locks XYZ and redraws for each shader stage
  (`Q3/tr_shade.c#L1040-L1112`).
- **DOOM 3 never locks, and re-specifies pointers.** It re-specifies `glVertexPointer` before every
  pass, and `update_array` marks the array dirty unconditionally (`MESA/main/varray.c:49-81`), so every
  pass recomputes everything.
- **Mesa 7.0 removed the replay.** Its vertex stage always transforms (`M70/tnl/t_vb_vertex.c#L122-142`).
  Our 6.2 base is the better starting point for reuse.
- **Precedent:** 3dfx's own ICD pre-compiled locked arrays (`SGLSRC/INCLUDE/VARRAY.H:94-108`,
  `SGLSRC/GLCORE/S_VARRAY.C:1353-1369`) and generated per-state geometry code at run time
  (`SGLSRC/GLCORE/GEOM_OG.C`).

### 4.3 x86 asm selection, and SSE vs 3DNow! on the K7 (FACT)
- **Build and selection.** The build compiles `USE_X86/MMX/SSE/3DNOW_ASM`
  (`MESA/Makefile.mgw:110-114`). `_mesa_init_all_x86_transform_asm` installs 3DNow! and then SSE
  (`MESA/x86/common_x86.c:340-366`). SSE overrides the 2/3-component groups and the 4-component
  general/3d transforms (`MESA/x86/sse.c`), and `MESA_NO_SSE` turns it off (`VC/README.md:808`).
- **The two transforms.**
  - SSE `points3_general` broadcasts each coordinate with `movss` + `shufps` and does 3 `mulps` +
    3 `addps`, with no prefetch (`MESA/x86/sse_xform3.S:47-110`).
  - The 3DNow! version does 6 `pfmul` + 6 `pfadd` with `prefetch`/`prefetchw` (`MESA/x86/3dnow_xform3.S:38-100`).
- **The cliptest is x87** `FDIV` per vertex plus a branchy compare chain (`MESA/x86/x86_cliptest.S:162-230`).
  K7 latencies are FDIV 16/20/24 cycles on the FMUL pipe, against PFRCP 3 and PFRCPIT1 4
  (AMD 22007J, PDF pages 315 and 320). PFRCP is good to 14 bits. With PFRCPIT1 and PFRCPIT2 it is the
  correctly rounded reciprocal for ~99 % of inputs, 1 ulp off otherwise (AMD 21928, PDF pages 49 and 70).
  3DNow! rounds to nearest (21928, PDF page 19).
- **Throughput is equal.** On K7 a 128-bit SSE op executes as two 64-bit halves. Peak SSE and 3DNow!
  throughput is the same (Phoronix forum summary of K7 tables). Roy Longbottom measured an Athlon XP
  at 2080 MHz:

  | kernel | SSE | 3DNow! |
  |---|---|---|
  | L1 `s=s+x*y` | 15,635 MB/s | 13,836 MB/s |
  | L1 `x=x+y` | 16,237 MB/s | 17,303 MB/s |
  | L2 `s=s+x*y` | 5,577 MB/s | 5,828 MB/s |

- **AMD's guidance and the prefetcher.** AMD's guide says to prefer 3DNow! over x87 for single
  precision ("twice the number of FLOPs", 22007J PDF page 33). The Athlon XP's hardware prefetcher
  covers ascending accesses up to a 64-byte stride (22007J PDF page 100), which fits DOOM 3's 60-byte
  `idDrawVert`.
- **History on the old CPU.** An earlier SSE-intrinsics cliptest *regressed* on the old Pentium III
  box (`VC/CHANGELOG.md:1684`, `VC/OPTIMIZATION-RESEARCH.md:107-115`). That says little about
  hand-written 3DNow! on the K7 (INFERENCE).

### 4.4 Clipping (FACT)
- **Any outside vertex sends the whole draw down the clip path.** If any vertex of a VB is outside,
  the whole draw uses the clip-aware render tables (`MESA/tnl/t_vb_render.c:296-310`). There every
  unclipped triangle is one `Render.Triangle` → `grDrawTriangle` call (`:98-105`), and every crossing
  triangle is clipped independently by `clip_tri_4` (`MESA/tnl/t_vb_cliptmp.h:162-200`). Shared edges
  are recomputed, and every new vertex goes through `interp` with a divide (`fxvbtmp.h:256-280`).
- **Clipping happens before culling.** Culling is done after clipping by Glide's software cull, so a
  back-facing triangle crossing a plane is fully clipped and then thrown away.
- **Shadows dominate clipping (INFERENCE, medium).** `interp_wg` (the untextured format of shadows
  and the depth fill) has 1,754 samples. All textured `interp_*` together have 540.

### 4.5 The polygon-offset path (FACT)
- `DD_TRI_OFFSET` selects `FX_OFFSET_BIT`, which swaps the fx render tables for Mesa's generic
  per-triangle tables (`MESA/drivers/glide/fxtris.c:1321,1359-1367`).
- Each triangle then computes a slope offset (`MESA/tnl_dd/t_dd_tritmp.h:221-240`): area, `1/cc`,
  slopes, `max`, `×factor`, `×MRD`. It adds that to each z, draws through `grDrawTriangle` and restores
  the z values.
- With factor = 0 all of it reduces to `+units × MRD`, where `MRD` = 1 depth LSB
  (`MESA/main/depth.c:179`).
- All DOOM 3 shadow triangles take this path: 2.3 % of the frame plus losing the batched path.

### 4.6 Emit (FACT)
- **The layout.** `GrVertex` is 64 bytes (`MESA/drivers/glide/fxglidew.h:118-128`). Every vertex
  state starts at `SETUP_XYZW|SETUP_RGBA` (`fxvb.c:747`), so **colour is packed per vertex even when
  colour writes are off** (shadows) **or the colour is constant**. A disabled colour array arrives with
  stride 0 (`MESA/array_cache/ac_context.c:58-66`), yet the emit loop packs it per vertex
  (`fxvbtmp.h:166-186`).
- **The cost.** Texcoords are multiplied by scale and oow per unit (`:204-225`). `emit_wg` is the
  biggest emit function, at shadows and the depth fill.
- **Glide's layout** always includes XY, Z, Q, ARGB and ST0 (`fxglidew.c:122-150`). Glide only sends
  what the combiner needs (`_grUpdateParamIndex`).

### 4.7 Glide's triangle path (FACT)
- **Lists are not batched inside Glide.** `grDrawVertexArray(GR_TRIANGLES)` loops calling
  `grDrawTriangle` per triangle (`GLIDE/glide3/src/distrip.c:451-463`), so the ICD's "batched" path
  saves only the ICD→Glide call. The per-triangle work is in `internal_trisetup`
  (`GLIDE/glide3/src/gxdraw.c:269-420`): software cull, one packet per triangle, three vertices'
  parameters gathered through `tsuDataList`.
- **Strips and fans** go through `_grDrawVertexList`: 15 vertices per packet, one vertex per triangle
  (`GLIDE/glide3/src/gstrip.c:166-269`).
- **Culling.** Hardware culling is used for strips and fans. Independent triangles are culled in
  software (`GLIDE_TRI_CULLING=1`, `GLIDE/glide3/src/gglide.c:4773-4810`,
  `GLIDE/glide3/src/Makefile.mingw:114`).
- **Guard band.** The VSA-100 has a hardware guard-band mode (`SST_RM_ENGUARDBAND`,
  `GLIDE/incsrc/h3defs.h:134`). Our Glide enables it by default (`FX_GLIDE_GBC`=1,
  `GLIDE/glide3/src/gpci.c:1872`; `gsst.c:4177-4178`) and programs the second clip rectangle
  (`distate.c:2181-2189`).
- **Depth bias.** The Z unit has a per-pixel **24-bit depth bias**: `zaColor` bits 0-23, range ±32767
  because the level is cast to `FxI16`. Glide enables `SST_ENZBIAS` with depth buffering
  (`GLIDE/glide3/src/gglide.c:3600-3619,3753`; `GLIDE/incsrc/h3defs.h:979`).

### 4.8 Buffer objects and name lookups (FACT)
- **BufferData reallocates every time.** `_mesa_buffer_data` calls `_mesa_realloc` on every
  `glBufferDataARB`: malloc the new size, **copy the old contents**, free, then copy the new data
  (`MESA/main/bufferobj.c:235-252`, `MESA/main/imports.c:198-209`). DOOM 3 re-specifies every dynamic
  model's VBO each frame (§3.2).
- **Names are found by hash chain.** Buffer and texture names use a 1023-bucket chained hash
  (`MESA/main/hash.c:45,124-140`). DOOM 3 makes VBO names in blocks of 1024 and binds one per draw.

### 4.9 Cache working set (INFERENCE, medium)
- Per vertex, the diffuse pass touches:
  - the VBO line (60 B stride);
  - clip and NDC (16 B each) and the clip mask;
  - the texgen output (16 B);
  - the GrVertex (64 B).

  That is ~170 B per vertex. For a full 3,000-vertex VB that is ~0.5 MB processed stage by stage,
  twice the 256 KB L2.
- Chunks of ~1,000-1,500 vertices fit. This argues **against** simply raising `MaxArrayLockSize`, and
  for splitting through compaction.

---

## 5. Techniques

Each technique below gives: **what**, **CPU cost**, **GPU cost**, **quality against a DX8-class card**,
**fit** with VSA-100 + Glide 3 + MesaFX, **risk**, and **estimated saving** (as % of frame time). The
estimates are INFERENCE, measured against the §2 baseline.

### T1 — DrawElements without the loopback: rebase, compact, split
- **What:**
  - Keep the existing O(n) index scan, but compute min, max and (cheaply) a unique count with a
    stamp array of size range.
  - **Dense list** (`range ≤ ~1.3 × unique`, range ≤ VB size): range path from `min`. Rebase the
    indices into a scratch buffer, because client indices are not writable, as the 6.2 comment at
    `t_array_api.c:80-84` says.
  - **Sparse or oversized:** gather the referenced vertices of each enabled attribute into
    VB-sized chunks of ≤ ~1,024 vertices (L2) and remap the indices. This is Mesa 7's
    `vbo_split_copy` idea.
  - **Never call `fallback_drawelements`** for indexed triangles.
- **CPU:**
  - New cost: ~4-6 cycles per index for stamping/remap, plus ~20-40 cycles per unique vertex for
    the gather (strided 60-byte reads).
  - Removed: ~80-120 cycles per index of loopback overhead, and the T&L of 2-3 duplicates per unique
    vertex on those draws.
  - Worked example, a sparse shadow draw of 600 indices / 200 unique / 2,000 in range: loopback
    ~114k cycles, plain range path ~180k, compaction ~27k (INFERENCE, medium-low).
- **GPU:** none. Glide packs per triangle either way.
- **Quality:** bit-identical. The same transform function runs on copied floats.
- **Fit:** pure Mesa tnl change (`t_array_api.c`). It also enables T4, since loopback draws cannot be
  reused.
- **Risk:** low-medium: index/edge cases (GL_UNSIGNED_SHORT/BYTE paths, primitive modes other than
  triangles, VBO-sourced indices).
- **Saving:** loopback 4.5 % → ~0.5-1 % of compaction cost, plus 1-3 % of avoided duplicate T&L →
  **~4.5-7 %**. Medium confidence that it is the largest single item.
- **Cheapest first A/B:** build a variant whose heuristic is "range path if max < 3000", sparse or not.
  It shows how much the loopback costs, but can *lose* on sparse shadow draws. Measure it with the §9
  counters, not as the final design.

### T2 — Polygon offset in hardware: `grDepthBiasLevel` when the factor is 0
- **What:**
  - When `ctx->Polygon.OffsetFactor == 0` and only `OffsetFill` is enabled, do **not** set
    `FX_OFFSET_BIT`.
  - Instead program `grDepthBiasLevel(round(units × 1 LSB))` on the polygon-offset state change, and
    restore 0 when offset is off.
  - Keep the software path only for a non-zero factor (lines, points, tools).
- **Precedent:** Mesa's tdfx DRI driver sends `OffsetUnits` through `grDepthBiasLevel`
  (`M70/drivers/dri/tdfx/tdfx_state.c#L355-392`, `TDFX_DEPTH_BIAS_SCALE 128` at
  `tdfx_context.h#L188`; that scale suits its own depth setup and must be **re-derived** for ours).
- **CPU:**
  - Removes `triangle_offset`: 126 static instructions per triangle, 2.3 %.
  - Shadow and decal draws return to the batched render tables.
  - Adds one Glide state word per offset change.
- **GPU:** one `zaColor` register write per change. The per-pixel add is free.
- **Quality:** equivalent for factor 0. Both add a constant number of depth LSBs, the software path to
  each vertex's `ooz` before the hardware interpolates z, the bias to each pixel after. They agree in
  exact arithmetic and can differ by rounding, which is why the switch must be all-or-nothing
  (next point). The bias field is a sign-extended 16-bit value inside the 24-bit `zaColor` depth
  field (`gglide.c:3609`).
- **Invariance:** all offset-enabled passes (depth fill and interaction passes of the same
  `MF_POLYGONOFFSET` decal) must move to the bias together, and they do because the switch is global.
- **Fit:** fx driver only (`fxDDChooseRenderState`, plus a depth-state setup that calls
  `grDepthBiasLevel`).
- **Risk:** low.
  - Check the sign and the 16-bit-Z case. Clamp to the FxI16 range: DOOM 3 decals need −600, which fits.
  - Verify with a two-pass decal test and a shadow-acne look.
- **Saving:** **~2.5-3 %.** About 2.3 % is certain, the rest is the generic-table overhead.
- **Zero-code sizing:** `+set r_shadowPolygonOffset 0` turns off DOOM 3's shadow offset, and its fps
  gain bounds what T2 can save on shadows. It may add shadow acne; it is for measurement only.

### T3 — `GL_EXT_stencil_two_side`, emulated
- **What:**
  - Expose the extension; Mesa 6.2 core already tracks two-sided stencil state.
  - When `Stencil.TestTwoSide` is on and culling is off:
    1. run T&L, clip and emit **once**;
    2. route each triangle or clipped polygon by facing into a front list or a back list (facing is
       the area sign already computed for culling and offset);
    3. flush the front list with the front `grStencilOp`/func and the back list with the back state,
       Glide culling off.
  - Clipped-polygon vertices must be copied to a side buffer, because Mesa resets `VB->LastClipped`
    for every clipped triangle (`t_vb_cliptmp.h:177`).
- **CPU:** ~6-10 cycles per triangle for facing and append, plus 2 stencil state changes per draw.
  Removed: the second draw's array binding, transform, cliptest, emit, **clipping** and offset (and
  its loopback while T1 is not yet in).
- **GPU:** the same triangles and fill as today's two passes, plus 2 stencil register writes per volume.
- **Quality:** identical to real two-sided stencil. DOOM 3 uses INCR_WRAP/DECR_WRAP when
  `EXT_stencil_wrap` exists (`D3/RenderSystem_init.cpp#L419-L423`) and we expose it
  (`fxdd.c:1945`). Wrap ops commute, so front-then-back order is exact.
- **DX8 note** (background knowledge, medium): DX8-class parts (GeForce3/4 Ti, Radeon 8500) had no
  two-sided stencil either. It arrived with NV30 (`EXT_stencil_two_side`) and R300
  (`ATI_separate_stencil`). On those DX8 cards DOOM 3 drew volumes twice too, so with this the V5 issues
  fewer shadow draws than a GeForce3.
- **Fit:** fx driver plus extension enable. No Glide change.
- **Risk:** medium: the clipped-polygon side buffer, mirror views (`isMirror` swaps faces,
  0x4bd4a3-0x4bd4b6), and drivers or games that enable two-sided stencil while culling.
- **Saving:**
  - Shadow work is ~12 % of the frame (INFERENCE from §2: transform 1.5, cliptest ~0.7, `emit_wg`
    ~2, ~70 % of clipping ≈ 5, offset 2.3, 4-component loopback ~1.8).
  - Halving the draws saves **~5-6.5 % alone**, or **~2.5-3.5 % on top of T1+T2+T4** (mostly clipping).
- **Article claim:** "two-sided stencil" and "the full suite of stencil shadows is accelerated" (article
  PDF pages 5 and 8). This technique realises the CPU half of that on our box.

### T4 — Transformed-vertex reuse across passes
**T4a — implicit CVA, one entry, through Mesa's existing replay.**
- **What:**
  1. At each `DrawElements`/`DrawRangeElements`, compute a signature: POS array (`BufferObj`,
     **buffer generation**, offset, `StrideB`, `Size`, `Type`), the index identity (index VBO and
     generation, or pointer + count + a memcmp against a saved copy), the resolved range,
     `_ModelProjectMatrix` (compare the 16 floats, or a serial bumped in
     `_mesa_update_modelview_project`), viewport, `ClipPlanesEnabled` and `_NeedEyeCoords`.
  2. If it equals the previous draw's, clear `_TNL_BIT_POS` from `run_input_changes`. The vertex stage
     then replays (`t_vb_vertex.c:247-262`), and the emit re-writes only the changed attributes.
  3. Bump the buffer generation from wrapped `Driver.BufferData`/`BufferSubData`/`MapBuffer` hooks
     (`MESA/main/bufferobj.c:739-826`).
  4. Make the partial emit PTEX-aware. Today `fxvb.c:731` forces a full emit when projective texcoords
     are on, which is every DOOM 3 interaction pass.
  5. **Only reuse VBO-sourced positions.** Client arrays can change without notice, which is what the
     CVA lock exists for (EXT_compiled_vertex_array spec).
- **Hits:** the diffuse pass after the falloff pass of every interaction, the second shadow draw (if T3
  is absent), and stages 2+ of multi-stage materials.
- **CPU:** ~30-60 cycles of signature per draw, plus an optional ~2 cycles per index for an index memcmp.
  Saved on hits: transform + cliptest (+ XYZW emit).
- **GPU:** none. **Quality:** bit-identical, since nothing is recomputed.
- **Fit:** excellent. It is Mesa 6.2's own mechanism, needs T1 (loopback draws cannot reuse), and
  overlaps with T3.
- **Risk:** medium. Invalidation must be complete: matrix, viewport/depth range, buffer writes, clip
  planes, vertex-program enable, render mode (feedback/select), and the size of the bound range.
- **Saving:** **~2-4 %.**

**T4b — a per-frame post-transform cache keyed by (VBO, generation, offset, stride, count, MVP).**
- **What:** each surface is transformed once per frame and shared by its depth fill and every light's
  interaction passes. Shadow volumes stay their own entries.
- **Storage:** ~20-33 B per vertex (window XYZ, oow, clip flags), ~1-3 MB for a demo1 frame (INFERENCE).
- **Combined with a fused fast path** (T9), the per-pass work becomes "attribute emit only".
- **Saving:** **~4-6 % including T4a** (transform + cliptest are 6.9 % and most become hits), plus a
  share of XYZW emit.
- **Risk:** medium-high. It is a new code path, and it must be the *only* position path to keep
  `GL_EQUAL` invariance. Do it after the counters show the hit rate.
- **Prior art:** D3D's `ProcessVertices` (app-level "transform once into an XYZRHW buffer, draw many";
  Microsoft Learn), and 3dfx's ICD lock-time precompile (§4.2). Mesa never had a VBO-keyed cache.
  Its CVA replay was the only cross-call reuse, and Mesa 7 removed it.

### T5 — Guard-band clipping (fold the band into the projection)
- **What:**
  - The VSA-100 can rasterise vertices beyond the clip window (`SST_RM_ENGUARDBAND`, on in our Glide).
  - 3dfx's own Napalm D3D HAL reported a guard band of **x ∈ [−200, 2048], y ∈ [−200, 1536]** screen
    pixels. An earlier comment, "Napalm has a ±4K guardband", was superseded by "Matt M's change in
    Napalm GBG parameters" (`H5SRC/W2K/Src/Video/Displays/H5/TLGLOBAL.H:270-286`;
    `D3INIT.C:3221-3236`).
  - It folded the band into the clip matrix with per-axis scale and offset terms
    (`XFORM.C:348-378`: `gb11`, `gb41`, `gb22`, `gb42`; `Kgbx1/2`; "Mproj*Mclip").
  - Glide's own sanity asserts assume |x|,|y| < 2048 (`GLIDE/glide3/src/gxdraw.c:295-315`).
- **How in Mesa 6.2:**
  - Mesa has **no guard-band hook**. `_mesa_clip_tab` tests ±w and `clip_tri` hard-codes the ±w planes.
    Mesa 7.0 has guard bands only as hardware registers of Radeon/R200/i965 (grep of `M70`). The tdfx
    DRI driver has none.
  - So the fx driver owns a copy of the vertex stage using `G·MVP`, where
    `G = [a 0 0 b; 0 c 0 d; 0 0 1 0; 0 0 0 1]` maps the band to ±w.
  - It uses a matching `gbWindowMap` in `emit` and `interp`, which today read
    `ctx->Viewport._WindowMap` (`fxvbtmp.h:75,265`).
  - Core state stays untouched, so `glRasterPos` and feedback/select keep working.
  - Trivial reject must stay against the *viewport* frustum. That needs a second outcode, or
    accepting that triangles fully inside the band but off screen are sent; the NVIDIA paper warns
    they still cost bus and setup.
  - Disable it whenever user clip planes are on.
- **CPU:** none per vertex if folded into the matrix; a matrix multiply per MVP or viewport change.
  Saved: the X/Y share of `clip_tri`/`interp`, and draws with no out-of-band vertex return to the
  batched unclipped tables.
- **GPU:** the setup unit takes off-screen vertices and the clip window discards pixels. Somewhat more
  setup for triangles that reach far off screen (NVIDIA guard-band paper).
- **Quality:** identical coverage inside the window, and invariant across passes because the decision
  is per triangle and deterministic.
- **Fit:** good. Hardware support exists and 3dfx shipped exactly this.
- **Risk:** medium.
  - Prove the range on silicon with a pattern test: triangles with vertices at −200, −512, −1024 and
    −2047, compared against clipped references, in 1-chip, 4-chip SLI and AA modes (AA sample offsets
    shift x,y).
  - Start with 3dfx's own band.
  - Shadow extrusion vertices at far vanishing points or behind the eye still clip (§3.6).
- **Saving:** **~1.5-3.5 %** (25-50 % of the 7.2 % clipping, plus batching). Low-medium confidence;
  measure the X/Y versus near split first (§9).

### T6 — Cull before clip
- **What:** in the clip render path, for a triangle whose three `w > 0` (no NEAR bit), compute the
  homogeneous orientation `det[x y w]` (sign equals screen-space facing when all w > 0). If it is
  culled, skip `clip_tri`.
- **CPU:** ~15-20 cycles per crossing triangle, against hundreds for clipping plus interp divides.
- **GPU/quality:** none and identical.
- **Fit:** Mesa tnl render templates.
- **Risk:** low-medium: sign conventions, `_FrontBit`, mirror views, and Glide's y orientation.
- **Saving:** **~1-2.5 %** (half the clip work of culled passes). It overlaps T3 (two-sided draws cull
  nothing) and T5.

### T7 — Emit: constant colour hoist, no colour when unused, SIMD emit
- **What:**
  - (a) When the colour input has `StrideB == 0`, pack it once outside the loop and store one dword
    per vertex. This covers DOOM 3's depth fill (black), shadows, the falloff pass and most diffuse
    passes.
  - (b) When colour writes are masked and the combiner does not use iterated colour, use an
    XYZW-only emit (`emit_w`).
  - (c) Optionally move constant colour into Glide's constant-colour register (combine source
    `GR_CMBX_CONSTANT_COLOR`, `GLIDE/glide3/src/g3ext.h:130`, in place of `GR_CMBX_ITRGB`) and drop ARGB
    from the layout. That saves 4 FIFO bytes per vertex.
  - (d) A 3DNow! emit, paired: PFMUL/PFADD on (x, y) and (s, t), PF2ID with saturating packs for colour.
- **CPU:** (a) saves ~12-20 cycles per vertex of a ~122-instruction `emit_wg`.
- **GPU:** (c) −4 B per vertex of FIFO.
- **Quality:** identical.
- **Fit:** (a), (b) and (d) are `fxvbtmp.h`. (c) touches the combine code (`fxSetupTextureEnvNapalm_NoLock`).
- **Risk:** (a) low, (b) low, (c) medium, (d) medium. The 0.1.10 SSE emit was inert on Quake III
  because emit was negligible there; in DOOM 3 it is 5.6 %.
- **Saving:** **~1.5-2.5 %.**

### T8 — Texgen as one 4×4 SIMD transform plus constant-plane detection
- **What:**
  - Today object-linear texgen makes one `dotprod_vec3` pass per coordinate, plus a copy pass and a
    `clean_elem` pass for the R hole (`MESA/tnl/t_vb_texgen.c:355-520`).
  - Stack the S/T/R/Q planes into a matrix and call `_mesa_transform_tab[size][MATRIX_GENERAL]`
    (the SSE/3DNow! asm) once.
  - Detect `xyz = 0` planes (DOOM 3's T = 0.5 and Q = 1 in the falloff pass) and fill them as constants.
- **CPU:** ~10-15 cycles per vertex instead of ~30-40.
- **GPU/quality:** none and identical. Mesa's dot product is a plain sum of products in the same order
  for each coordinate.
- **Fit:** tnl texgen stage.
- **Risk:** low.
- **Saving:** **~1-1.4 %.** 3DNow!'s PFACC horizontal add suits the dot-product form; SSE1 has no HADDPS.

### T9 — Transform, cliptest and projection on the K7
- **What, in order:**
  - (a) **A/B `MESA_NO_SSE=1`** (no code). It selects the 3DNow! transforms, which have prefetch.
  - (b) A 3DNow! cliptest + projection: PFCMPGT/PFCMPGE against ±w with a mask-to-table step, and
    `PFRCP` + `PFRCPIT1` + `PFRCPIT2` instead of x87 `FDIV`. XFree86's tdfx (Voodoo) driver had exactly this
    projection in 2000 (`M70/drivers/dri/tdfx/X86/fx_3dnow_fasttmp.h`: `PFRCP`/`PFRCPIT1`/`PFRCPIT2` per
    vertex, packed viewport, `texcoord × oow`). By Mesa 7.0 nothing references the file (grep), so it is
    a precedent for the method, not code in use.
  - (c) A fused one-pass fast path (transform → test → project → viewport → GrVertex store) for the
    common state: no lighting, object-linear texgen or texcoord arrays, no fog, no user planes. It
    removes the clip/NDC arrays from memory traffic (§4.9).
- **CPU:** cliptest ~30-40 cycles per vertex today against ~10-15 estimated. The fused path saves the
  intermediate stores and loads.
- **GPU:** none.
- **Quality:** the PFRCP+2 sequence is 1 ulp off for ~1 % of inputs.
  **Invisible, but it must be global.** Mixing it with the x87 path across passes would break
  `GL_EQUAL` (§8).
- **Fit:** x86 asm under `MESA/x86`. (c) is a new pipeline stage, which Mesa's design invites
  (`MESA/tnl/t_pipeline.c:160-200` comment).
- **Risk:** (a) none, (b) medium (a prior SSE attempt regressed on a P3), (c) high.
- **Saving:** (a) 0-1 %, (b) ~0.5-1.2 %, (c) ~3-5 % in total with T4b.

### T10 — Glide submission: pairs, strips and packets
- **What:**
  - (a) Merge consecutive triangles that share an edge into 4-vertex strips. Silhouette quads always
    qualify (§3.3).
  - (b) In Glide, pack culled-in independent triangles several per packet. `_grDrawTriangles_Default`
    already packs 15 vertices per packet but does not cull (`gdraw.c:1069-1162`).
  - (c) Longer-term, a retro3dfx Glide entry point taking pre-packed packet-3 vertex streams, so the
    ICD's emit writes FIFO-ready data once instead of `GrVertex` plus Glide re-gathering it.
- **CPU:** (a) ~5-10 cycles per triangle to detect, saving ~20 cycles of Glide packing per avoided
  vertex.
- **GPU:** −33 % vertex bytes for paired quads.
- **Quality:** identical. Strip winding parity must match the hardware cull sign.
- **Fit:** ICD + Glide (ours).
- **Risk:** low-medium.
- **Prior results:** the cull-aware Glide packer was inert on Quake III
  (`VC/OPTIMIZATION-RESEARCH.md:99-102`). Strips gained nothing on Quake III: 108.3 / 106.6 /
  108.5 fps (`EVID/README.md:130`). Glide's 3DNow! asm setup gave +1.6 % on CPU-bound Quake II
  (`VC/README.md:1359-1361`).
- **Saving:** **~0.5-2 %.** Measure on DOOM 3 only after T1-T4 have made Glide a larger share.
- **Article claim:** "+1.3 fps in DOOM 3" from a new Glide (article PDF page 9). On our box that would
  need ~7 ms per frame cut from Glide, nearly its whole triangle path (INFERENCE).

### T11 — `glBufferDataARB` without realloc-and-copy
- **What:** reuse the allocation when the size fits its capacity (round capacities up). Never copy old
  contents when `data != NULL`, and free on size 0.
- **CPU:** removes one memcpy of the old buffer plus a malloc/free per call.
- **Fit:** `MESA/main/bufferobj.c:235-252`. **Risk:** very low. **Saving:** **~0.5-1 %**; part of 1.17 %
  plus unmeasured heap time.

### T12 — Name lookup fast path
- **What:** a direct-indexed array for small names (DOOM 3's names are dense small integers) in front of
  the 1023-bucket hash, or a last-bound check.
- **Risk:** very low. **Saving:** **~0.8 %** of the 1.6 %.

### T13 — Index scan
- **What:** T1's stamp pass replaces the plain max scan.
- **Option:** with `+set r_useIndexBuffers 1` (an archived cvar), indices live in VBOs. Per
  index-buffer generation, the ICD can then cache min/max, compaction remaps and T10's pair lists, so
  static surfaces pay **zero** per-frame index analysis.
- **Risk:** low. **Saving:** **~0.5-1.4 %.**

---

## 6. The CPU ↔ VSA-100 balance

| work | belongs on | why |
|---|---|---|
| Transform, near/w clipping, texgen, facing | **CPU**, once per vertex per frame where possible | the VSA-100 has no T&L; the setup engine takes screen-space vertices only (3dfx's own HAL does T&L in software, `H5SRC/.../XFORM.C`) |
| X/Y clipping | **VSA-100** (guard band + clip window) | hardware mode exists; 3dfx shipped it (T5) |
| Constant polygon offset | **VSA-100** (`zaColor` bias) | per-pixel, zero CPU per triangle (T2) |
| Two-sided stencil | **CPU decides facing, VSA-100 does stencil** in two state batches | the chip has one stencil state; the facing sign is free on the CPU (T3) |
| Back-face cull | **CPU** for lists (saves bus bytes), **hardware** for strips | what Glide already does; cull before clip on the CPU (T6) |
| Constant colour | **VSA-100** constant register | −4 B per vertex and no packing (T7c) |
| Perspective-correct projective texturing | **VSA-100** (per-pixel q) | already the case |
| "Smarter" geometry analysis (HSR) | **neither, on this CPU** | our pixel-exact culler *lost* 4-20 %: only 1.4-4 % of triangles are wholly hidden and the test costs 0.8-2.7 ms per frame (`EVID/reinventfx/README.md:126-160`). ReinventFX itself says it needs "very powerful CPUs" and "at least two cores" (article PDF pages 6 and 8) |

**Principle (INFERENCE, high):** on a single 2 GHz K7, analysis is not cheaper than drawing. The only
CPU work worth adding is work that is **repaid within the same draw**: compaction, facing split,
signature compare. Work that has to pay off later, or speculatively, is not.

---

## 7. Ranked list

The estimates are INFERENCE, as % of the 80 ms frame (640x480). "Alone" means each item applied on
its own. "Incr." is the share left after the higher-ranked items, which discounts the overlaps.

| # | technique | est. saving alone | incr. | confidence | risk | effort | depends / overlaps |
|---|---|---|---|---|---|---|---|
| 1 | **T1** DrawElements: rebase/compact/split, no loopback | 4.5-7 % | 4.5-7 % | medium | low-med | M | enables T4; overlaps T3 (shadow loopback) |
| 2 | **T2** offset → `grDepthBiasLevel` (factor 0) | 2.5-3 % | 2.5-3 % | high | low | S | overlaps T3 (shadow offset) |
| 3 | **T3** `EXT_stencil_two_side` emulation | 5-6.5 % | 2.5-3.5 % | medium-high (retail uses it) | medium | M | overlaps T1, T2, T4a, T6 |
| 4 | **T4a** implicit CVA via 6.2 replay (VBO generation) | 2-4 % | 1.5-3 % | medium | medium | M | needs T1 |
| 5 | **T5** guard band in the projection | 1.5-3.5 % | 1.5-3 % | low-medium | medium | M | measure X/Y share first |
| 6 | **T7a/b** constant-colour hoist, XYZW-only emit | 1.5-2 % | 1.5-2 % | medium | low | S | — |
| 7 | **T8** texgen as one SIMD transform + constant planes | 1-1.4 % | 1-1.4 % | medium | low | S | — |
| 8 | **T11** BufferData without realloc copy | 0.5-1 % | 0.5-1 % | medium | very low | XS | — |
| 9 | **T12** name lookup fast path | ~0.8 % | ~0.8 % | medium | very low | XS | — |
| 10 | **T6** cull before clip | 1-2.5 % | 0.5-1.5 % | medium | low-med | S | overlaps T3, T5 |
| 11 | **T9a** `MESA_NO_SSE=1` A/B (3DNow! transforms) | 0-1 % | 0-1 % | low | none | none | — |
| 12 | **T13** index scan → stamp pass / `r_useIndexBuffers 1` + cached analysis | 0.5-1.4 % | 0.3-1 % | medium | low | S | part of T1 |
| 13 | **T9b** 3DNow! cliptest + PFRCP projection | 0.5-1.2 % | 0.5-1 % | low-medium | medium | M | global switch only |
| 14 | **T10** pairs/strips + Glide packets | 0.5-2 % | 0.5-1.5 % | low | low-med | M | prior null on Q3 |
| 15 | **T4b + T9c** per-frame VBO post-transform cache + fused fast path | 4-6 % (with T4a) | 2-3 % | low-medium | high | L | after counters; invariance |

**Programme total.** The incremental column sums to 12.5-19.5 % for the top five and 20-34 % for all
fifteen, if every item delivers. Most micro-items in the earlier campaigns came out inert, so the
**realistic expectation for the whole programme is ~13-24 % of frame time** (12.7 → ~14.6-16.7 fps at
640x480). Expect proportionally less at 1024x768, where the card's fill starts to matter (10.7 fps
there). Most of the realistic total comes from items 1-5. Confidence: medium-low on the total, medium
on the ordering of 1-3.

---

## 8. Correctness rules these techniques must keep

1. **Position invariance across passes.** DOOM 3 lights with `GL_EQUAL` against the depth fill
   (`D3/draw_arb.cpp#L497`). Every path that computes window XYZ must give bit-identical floats for
   the same vertex and matrices, so a new position path (T9b, T9c) must be **global**, never per-draw.
   T1, T4, T5, T6 and T8 keep this by construction.
2. **Offset paths switch together.** The hardware bias (per pixel) and the software offset (per
   vertex) round differently. Every draw with factor 0 uses the bias, depth fill and interaction alike.
3. **Cache validity.** Reuse only VBO-sourced positions. Invalidate on `BufferData`, `BufferSubData`,
   `Map`/`Unmap`, matrix, viewport, depth range, clip planes, vertex programs, render mode and the
   bound range (spec, EXT_compiled_vertex_array overview).
4. **Clipped-vertex lifetime.** Mesa reuses the slots after `VB->Count` for each clipped triangle.
   Any deferred submission (T3, T10) must copy clipped vertices out first.
5. **Guard-band limits** come from silicon tests in 1-chip, 4-chip SLI and AA modes, starting from
   3dfx's [−200, 2048] × [−200, 1536].
6. **Two-sided stencil** with clamping ops (no `EXT_stencil_wrap`) is order-sensitive in theory. We
   expose wrap, and DOOM 3 uses it.
7. **Every change behind a switch** (`RETROGL_*`), A/B'd on hardware with pixel-identity through
   `icd_frame_compare.py` (`VC/CHANGELOG.md:1162-1164`). Prior campaigns show a change has to prove
   itself.

---

## 9. Measurement plan: counters before code

1. **`RETROGL_TNLSTATS` counters**, printed every N frames into the ICD log:
   - DrawElements calls by path (range, loopback), indices, `range`, `unique` (stamp array, stats mode
     only), and loopback vertices;
   - vertices transformed per path;
   - clipped triangles by plane class (X/Y only, near/w, both), and how many of the X/Y-only ones lie
     inside [−200, 2048] × [−200, 1536];
   - clipped triangles later culled by Glide;
   - offset-path triangles;
   - signature repeats (would-hit counts for T4a and a 64-entry T4b), and draws per pass type;
   - BufferData and BufferSubData calls and bytes.

   This turns every "INFERENCE" saving above into arithmetic.
2. **DOOM 3's own counters:** `r_showPrimitives 2` during `timedemo demo1` prints per-frame draws,
   indices, vertices and shadow counts (`D3/RenderSystem.cpp` near line 51). Also run the prepared
   `EVID/doom3/gllog/capture_gllog.py` (one frame of `r_logFile`).
3. **Zero-code A/Bs:** `MESA_NO_SSE=1` (T9a); `+set r_shadowPolygonOffset 0` (bounds T2 on shadows);
   `+set r_useIndexBuffers 1`. Its own cost is unknown until T11/T13: dynamic index uploads go through
   the same realloc-copy `BufferData`, so measure it.
4. **Silicon pattern test for the guard band**, before T5.
5. **Order of builds:** T2 → T1 → T3 → T4a → T11/T12 (trivial; batch them with T2) → T5 → T7a/b, T8 →
   counters again → decide on T4b/T9c.

---

## 10. Open questions
- What share of shadow-volume clipping is X/Y (a guard band helps) and what share is near/w-crossing?
  §9.1 answers it.
- Is the `ntdll!KiFastSystemCallRet` 8 % kernel work (Glide or kernel-driver escapes, LFB locks) or
  waiting? That is outside T&L but bigger than most items above.
- Does the VSA-100 rasterise correctly down to −2048 with `SST_RM_ENGUARDBAND`, or only to −200 as
  3dfx's late HAL claimed? Silicon test.
- With two-sided stencil exposed, does retail DOOM 3 switch any other path (depth bounds is a separate
  extension we lack)?
- What `r_useIndexBuffers 1` does to DOOM 3's own CPU time (per-frame index uploads for dynamic shadows).

---

## 11. Sources

**Local, read-only**
- Profile and runs:
  - `EVID/doom3/README.md` (lines 30-71);
  - `EVID/doom3/prof_doom3v5_640.report.txt`, plus the re-symbolisation (`PROF`) with
    `scripts/benchmarks/icdprof.py`;
  - `EVID/doom3/v5_cfg5_gfxinfo/d3v5_640.log`;
  - `EVID/reinventfx/README.md:38-160`; `EVID/README.md:115-140`.
- Prior work:
  - `VC/CHANGELOG.md:912-919` (`-mtune=athlon-xp`), `:1150-1176` (0.1.69 clipped batching),
    `:1672-1694` (0.1.7-0.1.11);
  - `VC/OPTIMIZATION-RESEARCH.md:1-122`;
  - `VC/README.md:808, 1359-1366, 1598-1600`.
- Mesa 6.2 fork (`MESA`):
  - `tnl/t_array_api.c:62-120,355-405`; `main/config.h:142`; `tnl/t_context.c:94,163-169`;
  - `tnl/t_pipeline.c:118-200`; `tnl/t_vb_vertex.c:129-280`; `main/varray.c:49-81`;
  - `tnl/t_vb_render.c:60-140,255-310`; `tnl/t_vb_cliptmp.h:30-200`; `tnl/t_vtx_api.c:215-330`;
  - `tnl/t_vb_texgen.c:355-520`; `tnl_dd/t_dd_tritmp.h:127-240`; `main/depth.c:165-179`;
  - `main/bufferobj.c:235-252,739-826`; `main/imports.c:198-209`; `main/hash.c:45,124-140`;
  - `array_cache/ac_context.c:58-66`; `array_cache/ac_import.c:104-117`;
  - `drivers/glide/fxvb.c:149-160,700-790`; `drivers/glide/fxvbtmp.h:31-280`;
  - `drivers/glide/fxtris.c:500-520,990-1060,1215-1300,1306-1370`;
  - `drivers/glide/fxglidew.h:110-160`; `drivers/glide/fxglidew.c:122-190`;
  - `drivers/glide/fxdd.c:1798-1801,1905-2050`; `drivers/glide/fxprof.c:1-130`;
  - `x86/common_x86.c:300-366`; `x86/sse.c:40-110`; `x86/sse_xform3.S:47-110`;
    `x86/3dnow_xform3.S:38-100`; `x86/x86_cliptest.S:100-240`; `Makefile.mgw:110-114`.
- Our h5 Glide (`GLIDE`):
  - `glide3/src/distrip.c:387-470`; `glide3/src/gxdraw.c:269-420`; `glide3/src/gdraw.c:1056-1162`;
  - `glide3/src/gstrip.c:156-269`; `glide3/src/gglide.c:3300-3360,3600-3619,3740-3760,4773-4810`;
  - `glide3/src/gsst.c:4170-4180`; `glide3/src/gpci.c:1872`; `glide3/src/distate.c:2167-2215`;
  - `incsrc/h3defs.h:120-140,975-1025`; `glide3/src/Makefile.mingw:114`.
- 3dfx's own sources:
  - `H5SRC/W2K/Src/Video/Displays/H5/TLGLOBAL.H:270-286,725-760`; `D3INIT.C:1080-1095,3221-3236`;
  - `XFORM.C:325-390`; `TNLINIT.C:285-300`; `H5SRC/GLIDE/SRC/GSST.C:3340-3360`; `GPCI.C:1801`;
  - `SGLSRC/INCLUDE/VARRAY.H:85-200`; `SGLSRC/GLCORE/S_VARRAY.C:1335-1375,1560-1600,4070-4100`;
  - `SGLSRC/GLCORE/GEOM_OG.C:1-60`; `SGLSRC/GLCORE/VC_CACHE.C:100-125,610-630`.
- Retail DOOM 3 1.3 (`D3EXE`), disassembled with `i686-w64-mingw32-objdump`:
  - extension detection at VA 0x4aa7b8-0x4aa860;
  - two-sided shadow path at 0x4bd485-0x4bd5a7;
  - string cross-references by a small PE scanner (push → `mov [ptr],eax` → count of `call [ptr]`):
    `glActiveStencilFaceEXT` 4 call sites, `glDepthBoundsEXT` 1, no `glLockArraysEXT` string.
- The article: `/home/voidsstr/Desktop/3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3.pdf`,
  PDF pages 5 (stencil shadows accelerated; shader emulation), 6 (needs very powerful CPUs), 7 (HGR,
  triangle merging, strip-and-fan), 8 (SSE1-4a, two-sided stencil, at least two cores), 9 (+1.3 fps
  from a new Glide3 DLL).

**Web**
- DOOM 3 GPL source (`D3`):
  - [tr_render.cpp L49-L160](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/tr_render.cpp#L49-L160);
  - [draw_arb.cpp L80-L265, L430-L515](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_arb.cpp#L80-L265);
  - [draw_common.cpp L350-L420, L712-L716, L1053-L1225](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/draw_common.cpp#L1053-L1225);
  - [RenderSystem_init.cpp L69-L133, L359-L362, L419-L423, L449](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderSystem_init.cpp#L69-L133);
  - [VertexCache.cpp L115-L137, L230-L300, L370-L430](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/VertexCache.cpp#L115-L137);
  - [Interaction.cpp L280-L320](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/Interaction.cpp#L280-L320);
  - [tr_stencilshadow.cpp L640-L730](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/tr_stencilshadow.cpp#L640-L730);
  - [tr_main.cpp L895-L957](https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/tr_main.cpp#L895-L957).
- Quake III [tr_shade.c L1040-L1112](https://github.com/id-Software/Quake-III-Arena/blob/dbe4ddb10315479fc00086f08e25d968b4b43c49/code/renderer/tr_shade.c#L1040-L1112)
  (CVA lock around multi-pass).
- Mesa 7.0 (tag `mesa_7_0`):
  - [tnl/t_draw.c](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa_7_0/src/mesa/tnl/t_draw.c#L340-400);
  - [vbo/vbo_split.c](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa_7_0/src/mesa/vbo/vbo_split.c#L110-160);
  - [tnl/t_vb_vertex.c](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa_7_0/src/mesa/tnl/t_vb_vertex.c#L122-142);
  - [drivers/dri/tdfx/tdfx_state.c](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa_7_0/src/mesa/drivers/dri/tdfx/tdfx_state.c#L355-392);
  - [tdfx/X86/fx_3dnow_fasttmp.h](https://gitlab.freedesktop.org/mesa/mesa/-/blob/mesa_7_0/src/mesa/drivers/dri/tdfx/X86/fx_3dnow_fasttmp.h).
- Specs and docs:
  - [EXT_compiled_vertex_array](https://registry.khronos.org/OpenGL/extensions/EXT/EXT_compiled_vertex_array.txt);
  - [EXT_stencil_two_side](https://registry.khronos.org/OpenGL/extensions/EXT/EXT_stencil_two_side.txt);
  - [D3D9 ProcessVertices](https://learn.microsoft.com/en-us/windows/win32/api/d3d9/nf-d3d9-idirect3ddevice9-processvertices).
- [S. Dietrich, *Guard Band Clipping in Direct3D*, NVIDIA 2000](https://developer.download.nvidia.com/assets/gamedev/docs/Guard_Band_Clipping.pdf)
  (clip to the band, trivially reject against the viewport; near and far are still clipped; off-screen
  triangles in the band cost bus and setup).
- AMD:
  - [3DNow! Technology Manual 21928](https://www.amd.com/content/dam/amd/en/documents/archived-tech-docs/programmer-references/21928.pdf)
    (PFRCP 14 bits; refined 24 bits ~99 % exact; round to nearest);
  - [Athlon x86 Code Optimization Guide 22007J](https://kib.kiev.ua/x86docs/AMD/Optimization/22007J-Athlon_code_optimization_guide.pdf)
    (Use 3DNow! p. 33, hardware prefetch p. 100, FDIV 16/20/24 p. 315, PFRCP 3 / PFRCPIT1 4 p. 320).
- [Roy Longbottom, SSE3DNow results](http://www.roylongbottom.org.uk/sse3dnow%20results.htm)
  (Athlon XP SSE vs 3DNow! MB/s).
- [Phoronix forum, K7 3DNow!/SSE throughput](https://www.phoronix.com/forums/forum/software/programming-compilers/1478893-llvm-compiler-finally-ends-support-for-amd-s-3dnow/page5)
  (secondary; consistent with Longbottom).
