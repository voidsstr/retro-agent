# Fused one-pass vertex path for the clean-room ICD (design, 2026-12-22)

Read-only study. Base: fork `retro3dfx-gl` `origin/retro3dfx-0104` (372aa8a); the 0105 xstrips/d3sse/texround branches and the compact2 tree also read. Fork paths are under `src/mesa/`; evidence paths under `voodoo-cleanroom/vcr-kmd/evidence/`. [V] = verified in source, log or profile; [I] = inferred.

## 1. Verdict

- **It can be built exactly, at the spot Mesa reserved for it:** `drivers/glide/fxdd.c:1719`, `&_tnl_vertex_transform_stage, /* XXX todo - Add the fastpath here */` [V]. One loop per eligible draw fetches, transforms, clip-tests, divides, viewport-maps and writes the `GrVertex`, clipped draws included.
- **Exactness pins the arithmetic, so the direct gain is small.**
  - Multi-pass shaders (Quake III/RtCW stages, DOOM 3 interactions) draw over earlier passes with equal-depth tests, so a fused pass must produce the same bits as a general one.
  - The fusion keeps the SSE transform's operation order, the x87 `FDIV`/`FMUL`/`FSTP_S` projection under the game's control word, and the emitter's arithmetic.
  - It removes two of three loops with their per-run prologues, the reloads between them, and the stalls around the divide.
  - Estimate [I]: **RtCW +1.1-2.3 %, TSE +0.6-2.3 %, Quake III +0.7-1.4 %, DOOM 3 +1.0-2.0 %**. DOOM 3 gains a further +2.0-2.8 % once COMPACT2's gather is folded in.
- **It matters more as a vehicle:** the per-vertex loop is where FIFO interleaving (bounded at ~0.7 ms/frame in RtCW, `voodoo-cleanroom/docs/research/v5-1221/host-fifo.md` lever (a)), a gather-free COMPACT2 (DOOM 3 8.1 %) and a global guard band (DOOM 3 clipping 6.7 %) attach.
- **Build in the order of §10:** measure; then a block hook, exact by construction; the hand-scheduled loop only if at least ~15 % of the vertex work proves to be plumbing.

## 2. Where it lives, what it replaces

Kernel-level fusion inside the existing vertex stage, not a new pipeline:

| place | change |
|---|---|
| `tnl/t_vb_vertex.c` `run_vertex_stage`, compute branch (l.217), after the TNL_REUSE hit test (l.224) | when `tnl->FusedOK`, point `VB->ClipPtr`/`NdcPtr`/`ClipMask` at the store and call `tnl->Driver.FusedVertex(ctx, VB, &store->clip, &store->proj, store->clipmask, &store->ormask, &store->andmask)` instead of `TransformRaw` + `clean_elem` + `_mesa_clip_tab[size]` (l.256-300). Everything after is unchanged: andmask exit (l.318), user planes, `VB->Clip*Mask` (l.338), `save_*` (l.340) [V] |
| `tnl/t_context.h` | the hook (NULL = today) and `FusedOK` |
| new `drivers/glide/fxfused.h`, `fxfused.c` (+ `fxfused_x86.S`, step 2) | Win32-free decision (`fxubcol.h` pattern), kernels, counters, verify |
| `drivers/glide/fxtris.c` `fxRunPipeline` | per-run decision after UBCOLOR's; a run serial; `FusedOK` cleared after `_tnl_run_pipeline` |
| `drivers/glide/fxvb.c` `fxBuildVertices` | in the POS branch (l.732-733), skip the `emit` call when this run's kernel already wrote `[0, count)` for this `SetupIndex` |
| `fxsetup.c`, `fxapi.c`, `fxcaps.h` | switch, log line and totals, Control Panel declaration |

**What it replaces.** On an eligible run that computes positions (every unlocked draw, the first pass of a CVA lock):
- `_mesa_sse_transform_points3_general`, `_perspective` and `points4_general`;
- `_mesa_x86_cliptest_points4`;
- `emit_wg`, `wgt0` and `wgt0t1`, as called from `BuildVertices` (`t_vb_render.c:296`).

**Untouched:** binding, the pipeline loop, the render tables (batched elts, STRIPS, CULL, two-sided stencil), the clip tables and `interp`, later CVA passes' partial emits, Glide.

**Why not Gallium's shape** (a middle end chosen ahead of the pipeline, used only when no clip test is needed [I: from memory; the Mesa sources would not fetch])?
- Everything downstream reads the vertex stage's outputs: the clip tables (`ClipPtr`/`ClipMask`, `t_vb_render.c:298`), `interp` (`ClipPtr`, `fxvbtmp.h:292`), CVA replays (`save_*`), later full emits (`NdcPtr`) [V]. Filling the same store leaves the `VB` byte-identical, so nothing falls back mid-draw and partly clipped draws fuse too.
- The stores themselves are unavoidable. The clip test needs the clip coordinates' raw bits in integer registers, and the projection must round through `FSTP_S`. SSE1 reaches neither except through memory.

## 3. Eligibility (decided per run in `fxRunPipeline`; state already validated)

1. **Basics:** switch on; `!fxMesa->fallback`; `RenderMode == GL_RENDER`.
2. **Setup index:** `SetupIndex` is one of XYZW|RGBA, +TMU0, +TMU1. No SNAP, PTEX, PSIZ, SPEC or FOGC (`fxdrv.h:99-107`) [V].
3. **Transform state:**
   - `!_NeedEyeCoords`, `NeedNdcCoords`, no vertex program;
   - no user clip planes: they add bits to `clipmask` after the emit has run.
4. **Stages:**
   - lighting, texgen and the texture matrix are inactive, because they write the colours and texcoords the emit reads;
   - the fog stage may run. It is active whenever fog is on (`t_vb_fog.c:219`) but writes only the fog vector, and FOGC is chosen only for `GL_FOG_COORDINATE_EXT` (`fxvb.c:804-805`) [V].
5. **DOOM 3 state:** `d3state == FXD3S_NONE`. Two-sided stencil is allowed, since `fxs2Begin` sets only cull and stencil state (`fxsetup.c:2935`) [V].
6. **Colour:** float colours, or UBCOLOR bytes that UBCOLOR accepted.
7. **Texture sizes, checked last:** `setup_tab[SetupIndex].check_tex_sizes(ctx)` must be true. It is the call render start makes (`fxvb.c:687`), so the format cannot switch to PTEX after the fused emit. It goes last because it copies `TexCoordPtr[1]` into an empty `TexCoordPtr[0]` (`fxvbtmp.h:272`), which may move earlier only when no later stage can change those pointers [V].
8. **Step 2 only:** size/matrix is 3/general, 3/perspective or 4/general. Anything else takes the block kernel.

**Coverage:**
- **RtCW and Quake III:** ~90 % of position-computing runs [I]. Tess draws are CVA (`__mesa_LockArraysEXT` in `perf_1221/rtstk`), unlit, with tcGen on the CPU. Portal views (a user clip plane) decline.
- **TSE:**
  - every glDrawElements is unlocked (398,824 range, 448,668 rebased, 1,834 gathered), and all 2,374,187 byte-colour runs were accepted (`perf_1221/icd0104/icdlog_tse.log`) [V];
  - arrays float3/stride 16, ubyte4, float2 (Serious Engine `Gfx_wrapper_OpenGL.cpp`) [V]; only 4-component-texcoord draws decline [I].
- **DOOM 3, per frame** (`docs/research/doom3-v5/r14`; counts [V], eligibility [I]):

  | pass | draws | triangles | eligible |
  |---|---|---|---|
  | depth fill | 238 | 19,189 | yes |
  | shadows | 526 | 40,026 | yes |
  | other | 120 | 3,636 | yes |
  | interactions (texgen + DOT3) | 1,624 | 65,408 | no |

  The eligible passes are 35 % of draws and 49 % of triangles.

## 4. Cycles and fps

**Model [I].**
- **Arithmetic per vertex:** ~10 cycles of transform, 20-23 of clip test (divide-bound) and ~17 of emit.
- **Fused floor:** set by the FMUL pipe at ~32-36 cycles: 6 SSE multiply halves, ~10 more multiplies, and the divide. The divide takes 16/20/24 cycles by precision, is not pipelined, and runs on the FMUL pipe (`docs/research/doom3-v5/r07-cpu-tnl-performance.md` §4.3).
- **The measured shares are far larger.** RtCW's transform alone is 1.8 % of 19.5 Mcyc = 0.35 Mcyc/frame, for some thousands of vertices (~5,700 list triangles/frame, `perf_1220/strips`). That is tens of cycles a vertex, so prologues and reloads dominate.
- **Range used:** 20-40 % of transform + clip test + full emit. CVA emits are taken as 70 % full. Clock 2.0 GHz.

| title (profile) | frame | transform + clip test + full emit | eligible | saved | fps |
|---|---|---|---|---|---|
| RtCW 1024x768x16, 0.1.104 + 094i (`rtstk` demo frames) | 9.74 ms, 19.5 Mcyc | `points3_general` 1.8 + `cliptest_points4` 1.9 + (`emit_wgt0` 2.1 + `wgt0t1` 1.7) × 0.7 = 6.4 % = 1.24 Mcyc | 90 % | 0.22-0.45 Mcyc (1.1-2.3 %) | 101.8 → 103.0-104.2 |
| TSE 1024x768x32, 0.1.100 + 094i (`tsestk` flat_d100) | 19.1 ms, 38.2 Mcyc | `perspective` 0.7 + `general` 0.6 + clip 1.2 + `emit_wgt0` 3.4 + `wgt0t1` 0.4 = 6.3 % = 2.41 Mcyc (upper bound: UBCOLOR has since made the emit cheaper) | 90 % | 0.43-0.87 Mcyc (1.1-2.3 %) | 52.4 → 52.7-53.6 |
| Quake III 1024x768x16 (shares: `perf_1220/asmquake/ab_quake/prof_q3_c`) | 6.39 ms, 12.8 Mcyc | 0.9 + 1.2 + (2.0 + 0.7) × 0.7 = 4.0 % = 0.51 Mcyc | 90 % | 0.09-0.18 Mcyc (0.7-1.4 %) | 156.6 → 157.7-158.8 |
| DOOM 3 640x480x32 (`d3stk`) | 83.3 ms, 167 Mcyc | SSE transforms 3.6 + clip test 1.7 + emitters 4.8 = 10.1 % = 16.8 Mcyc | ~50 % | 1.7-3.4 Mcyc (1.0-2.0 %) | 12.0 → 12.1-12.2 (1:1 assumed [I]) |
| DOOM 3, step 3 | | `tnl_compact_drawelements` 8.1 % = 13.5 Mcyc | ~50 % | 50-70 % of it: 3.4-4.7 Mcyc (2.0-2.8 %) | with step 2: 12.4-12.6 |

**How the savings become frames:**
- **RtCW: 1:1.**
  - The store loop is bus-bound, but in this demo the CPU never waits for the board; the frame is CPU work done in series (`rtstk/README.md`) [V].
  - CPU cuts elsewhere have converted before: 094i gave +5.7 % in RtCW (`perf_1221/glide094i`); UBCOLOR gave +2.8 % in Quake III and +1.8 % in TSE (`perf_1221/icd0104`) [V].
  - Each RtCW function above is only 36-44 of 2,080 samples (±16 %) [V].
- **TSE: partly.** Its `__grSstStatus` 6.5 % is mostly `grFinish` under the lens-flare depth reads, so time saved before a drain can turn into waiting (`tsestk/README.md`) [V].
- **Quake III:** the gain sits inside the cells' ~1.2 % spread; only cycle counters will show it.

**Out of reach:**
- RtCW's store-bound `__grDrawTriangleList` (27.6 %; COPYPLAN: +0.8 %, not significant);
- TSE's drains;
- clipping itself (DOOM 3 6.7 %, RtCW 2.2 %);
- per-draw state work.

Most of RtCW's 1.4 ms gap to Wicked3D on our Glide lies there: Wicked3D culls back faces on the CPU (`docs/research/v5-1219/02-speed-aa.md` R3) [V], so it sends fewer bytes [I].

## 5. Design details

**Step-2 loop, per vertex i:**
1. Load the position (any stride) and transform it with the `sse_xform3.S`/`sse_xform4.S` sequence for the matrix type: (((x·c0 + y·c1) + z·c2) + c3). Store it with `movaps` to `clip[i]`.
2. Run `FLD1; FDIV_S w` (`x86_cliptest.S:164-165`), then the copied integer sign/magnitude chain and `clip_table` lookup (l.167-209). Fold the code into the or/and accumulators and store `clipmask[i]` [V].
3. If inside: `FLD_S`/`FMUL` ×3, then `FSTP_S` x, y, z and oow. If clipped: (0, 0, 0, 1.0f) (l.215-239) [V].
4. Run the emit body from the `fxvbtmp.h` text: viewport, `oow`, packed colour (`fxubcol_pack` or `fx_pack_ub`), and `sow/tow = tc*scale*oow`. As today, a clipped vertex gets `oow = 1.0` and keeps its stale x/y/ooz.
5. Schedule the next vertex's transform and divide under this vertex's emit.

**Block kernel (step 1):**
- Each 64-vertex block (≈ 6 KB, resident in L1) calls `_mesa_transform_tab[size][type]` and `_mesa_clip_tab[size]` on sub-range `GLvector4f` views, then `setup_tab[SetupIndex].emit(ctx, b0, b1, verts + b0)`.
- The asm clip test reads its starting masks from the caller's pointers (`x86_cliptest.S:156-157`), so the same pointers accumulate or/and across blocks [V].
- `count`, `size` and `flags` are then set as one whole-range call would set them.
- `fxBuildVertices` is only ever called with start 0 today, so this is the first use of the emitters' `start > 0` path. The harness must prove that path.

**Vertex layout:** unchanged. The 64-byte `GrVertex` (FX_PACKEDCOLOR), `grVertexLayout` and the STW hint all stay. With PTEX excluded, no Q0/Q1 is sent. RtCW's wire vertex stays 9 dwords, 112 B per list triangle (`perf_1220/tris`) [V].

**Decision and fallback:** per run, never mid-run.
- The skip needs a matching run serial, start 0, count and `SetupIndex`.
- An `andmask` reject still ends the run, and the vertices already written are never read.

**Guard band and near plane:** unchanged. Mesa's six-plane test stays, and `w <= 0` always clips (DOOM 3's `w = 0` extrusions).
- A guard band changes edge pixels, so it must change every draw's clip code at once, behind its own picture gate (step 4).
- The ingredients exist [V]: Glide guard-band clips by default (`FX_GLIDE_GBC`, `gpci.c:1968`); `kDimThresh` is 2048 (`gxdraw.c`); 3dfx's D3D band was -200..2048 × -200..1536 (`TLGLOBAL.H`).

**Culling:** none in the kernel. The chip culls at no CPU cost (`GR_CULL_POSITIVE`, `perf_1220/tris`) [V]. `RETROGL_CULL` (CPU culling in the render tables, which saves bus bytes) composes with this.

**Candidates in flight** [V: diffs against 0104]: COMPACT2 edits `t_array_api.c`, before binding (steps 1-2 see its VB; step 3 fuses it). XSTRIPS edits the `fxstrip.h`/`fxtris.c` render paths (measured slower: fans averaged 2.06 triangles) and composes like STRIPS/CULL. D3SSE (`fxd3psse.h`, DOT3 palette) never meets an eligible draw; TEXROUND edits texture upload (`texstore.c`). UBCOLOR is the same test in the same template; TNL_REUSE's hit test runs before the hook.

## 6. Exactness argument

**Block mode** is exact by construction: the same object code runs on the same inputs in the same order. Only the masks cross vertices.

**The single loop** is exact by replication, proved by execution:
- **x87 precision.** `HAVE_FAST_MATH` is defined nowhere [V]:
  - `Makefile.mgw:80`: `-O2 -ffast-math -march -mtune -mfpmath=sse -DNDEBUG`;
  - `src/mesa/Makefile.mgw:111-114`: `USE_*_ASM`.

  `_tnl_run_pipeline` therefore never runs `START_FAST_MATH` (`t_pipeline.c:127-176`). Today's divide runs at the game's precision (Windows starts threads at 53 bits; games change it [I]). The copy keeps `FDIV_S`/`FMUL`/`FSTP_S` and so inherits the same double rounding; `divss` would differ.
- **Transform.** The `.S` copy keeps the operation order.
- **Emit.**
  - The x87 control word cannot reach the scalar-SSE C, but `-ffast-math` lets GCC reassociate `tc*scale*oow`.
  - A test reads the shipped emitters' operand order from the disassembly.
  - The fused unit is written to that order and built with `-fno-associative-math`.
- **No 3DNow!.** The host cannot run it, and `PFRCP` is not IEEE division.
- **Fields.** The kernel writes exactly the emit's fields, so any stale fields stay equal.

**Result:** byte-identical `clip`, `proj`, `clipmask`, masks and `GrVertex`. Fused and general passes can mix without breaking depth-equal invariance.

## 7. Switch and counters

`RETROGL_FUSED` (read like the other `fxdm_onoff` switches):

| value | meaning |
|---|---|
| `0`/off | default until gated |
| `block` | the step-1 kernel |
| `1`/on | the step-2 loop, with block for other combinations |
| `verify` | fused into shadow buffers, general path drawn. Compares every byte, including the `GrVertex` after the render stage's emit, and counts mismatches |

`C:\retrogl.log`: the setting at creation; at destruction `fused totals: R runs, F fused (V vertices); declined: <reasons>; verify: N compared, M mismatched`. FX_PROFILE gains `kcyc_vtx/f` and `kcyc_emit/f`.

## 8. Test plan

**Host**

1. **`tests/python/test_icd_fused_source.py`.** Checks:
   - off by default, and a NULL hook when off;
   - the skip key;
   - the exclusions, with `check_tex_sizes` last;
   - no SSE2, 3DNow! or `double`;
   - pinned hashes of `x86_cliptest.S`, `sse_xform3.S`, `sse_xform4.S` and `fxvbtmp.h`. Any change forces a review of the copy.
2. **`tests/native/harness/icd_fused_real.c` + `tests/python/test_icd_fused_real_mesa.py`.** Same pattern as `icd_compact2_real`. Proves the plumbing.
   - Build: the fork's tnl, math and fx driver compiled natively (C kernels) over a recorder Glide.
   - Random sequences run as `0`, `block` and `verify`: CVA locks with pointer changes per pass, TSE-style unlocked multi-pass, `w = 0`, ineligible passes mid-sequence (fog coordinate, texgen, user plane, size-4 texcoords, lighting, `GL_SELECT`, fallback), `OrMask` draws, `andmask` rejects, TNL_REUSE, two-sided stencil, UBCOLOR.
   - Pass: identical recorder streams and identical post-run `VB` and store bytes.
   - Mutants that must FAIL: a stale skip record, an early or missing `check_tex_sizes`, a block off by one, masks reset at a block boundary, a wrong `count`, and the hook in the replay branch.
3. **`tests/native/harness/icd_fused_x86.c` + `tests/python/test_icd_fused_x86.py`.** Same pattern as `test_icd_d3palsse_source.py`.
   - Build: mingw objects built with the ICD's flags, `objcopy` pe-i386 → elf32-i386, linked freestanding `-m32`. The shipped kernels' own objects are the reference.
   - Inputs: random vertices; `w` = ±0, ±denormal, ±tiny, ±huge, ±inf, NaN; |x| = |w| ±1 ulp; every `clip_table` entry; every colour byte.
   - Sweep: x87 PC 24/53/64, rounding mode, MXCSR FTZ and stack offset mod 16. The outputs are prefilled with the same garbage.
   - Pass: every byte equal; the x87 stack empty; CW and MXCSR preserved; the DLL's function bytes equal to the tested objects.

**On `.124`**

1. `verify` through each demo: 0 mismatches under the game's own control word.
2. Frame identity across off, block and on, on a still frame at 16 and 32 bpp: `trishot.py` + `framecmp.py` (as the UBCOLOR gate did, `perf_1221/icd0104`) and `vcrctl fbshot --clut`.
3. fps with at least 3 cells per arm. `kcyc_vtx + kcyc_emit` is the primary measure.

## 9. Risks

| risk | guard |
|---|---|
| exactness lost (z-fighting, multi-pass only) | block first; pinned hashes; mingw-object harness; DLL byte match; `verify` |
| stale bookkeeping | run serial; mutants |
| gain inside the noise (Quake III, RtCW) | cycle counters; stop after step 1 if step 0 shows under ~15 % to win |
| the K7 divide holds the FMUL pipe longer than assumed | measured in steps 0 and 2 |
| a second emit to keep in step | generate its attributes from `fxvbtmp.h` |
| Win32 4-byte stack | no `movaps` spills; offsets tested |

## 10. Staged plan

0. **Measure, with no change in behaviour.**
   - `FX_PROFILE=1` already logs `pipe/f`, `verts/f` and `kcyc_pipe/f` (`drivers/glide/fxapi.c:1700-1726`) [V], but no evidence folder holds vertices per frame. Run each title once with it.
   - Add eligibility counters and rdtsc around the vertex stage and `BuildVertices`. This replaces every [I] above.
1. **`RETROGL_FUSED=block`:** the hook, the skip, verify and both harnesses. Exact by construction, with about 0 gain except DOOM 3's large draws. This proves the machinery.
2. **`RETROGL_FUSED=1`, 3/general/`wgt0` first.** That is RtCW's and Quake III's biggest emitter and TSE's 3.4 %, so it is the smallest step that shows the gain in `kcyc`. Then add perspective (TSE), 4/general (DOOM 3 shadows), `wgt0t1` and `wg`.
3. **COMPACT2 fused for unlocked glDrawElements:** fetch through its unique-vertex list straight from the client arrays, with no gather.
   - DOOM 3 benefits: 1,182,459 gathered draws (`icdlog_main.log:132`) [V].
   - TSE barely does: 99.6 % of its compacted draws are rebased.
4. **Separately switched and gated:**
   - a global guard band (research P3, DOOM 3 +1.5-3.5 %);
   - an all-draws SSE projection (a picture change, gated like TEXROUND);
   - the FIFO interleave (RtCW, at most ~0.7 ms/frame).
