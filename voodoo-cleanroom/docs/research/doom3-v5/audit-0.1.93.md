# Audit of ICD 0.1.93 and panel 2.3.0 (2026-12-16)

Five auditors (GL/Glide semantics, state tracking, memory safety, scope/performance, the panel) read the
0.1.93 diff (fork `a82c7e1..975be02`) and panel 2.3.0; every finding was handed to an independent verifier
told to refute it. **40 confirmed, 5 refuted.** Status per finding: `FIXED r9`/`FIXED r10` (0.1.93 r10, fork
`26d6ee5`), otherwise OPEN. Several findings were found by two auditors (both listed).

## [major] Cube faces with a non-RGBA internal format are stored scrambled and partly uninitialised, which hits both of DOOM 3's GL_RGB8 cubes (normalisation and ambient)

- **Where:** `fxddtex.c:819` (memory) - **status: FIXED r10**
- **Defect:** fxcmStoreFace forces texImage->TexFormat = &_mesa_texformat_rgba (4 bytes per texel, line 802). It then calls StoreImage with texImage->Format, which is the BASE internal format (line 819). The cube TexSubImage path does the same at line 2030.

Mesa 6.2's _mesa_texstore_rgba sizes each copied row by _mesa_components_in_format(baseInternalFormat) and advances by the same amount (main/texstore.c:608, 681, 687). But _mesa_make_temp_chan_image has already converted the source to the destination's 4-component RGBA.

For GL_RGB this means only 3*w bytes of each 4*w-byte destination row get written:
- Texel (x,y) receives temp byte offset 3*w*y + 4x. Rows are squashed to 3/4, shifted, and channel-rotated where a texel straddles two source texels.
- The last w/4 texels of every row are never written. MESA_PBUFFER_ALLOC is a plain malloc, so fxcm_sample and fxcm_kind read uninitialised heap memory there.
- There is no overrun (3wh < 4wh); the stored data is simply wrong.

DOOM 3's GenerateCubeImage uploads every face with internalFormat from SelectInternalFormat and data in GL_RGBA/GL_UNSIGNED_BYTE. An all-opaque TD_HIGH_QUALITY image gets GL_RGB8. That covers:
- the 32x32 normalisation cube (makeNormalizeVectorCubeMap writes alpha 255);
- the 2x2 ambient cube under image_useNormalCompression 1, which is the mode the palette path needs.
This GL_RGB8 assumption comes from DOOM 3's GPL source; none of the evidence logs record the actual internal format.

I simulated the code as written in Python (/tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/sim/cubestore.py; scratch directory, may be cleared):
- Normalisation cube: fxcm_kind's probe error is 46 against a tolerance of 10, so it returns ANY. Stored correctly as RGBA it returns NORM with error 3.
- 19% of upper-hemisphere light lookups read never-written bytes.
- 69% of per-vertex terms are off by more than 16/255.
- Ambient cube: 3 of its 4 stored texels are channel-rotated or unwritten, so it is never detected as CONST.

Consequences:
- r8's no-lookup shortcuts for the normalisation and constant cubes can never fire. This is consistent with r8 measuring 11.3 fps at 640x480, identical to r6, which still did the per-vertex lookup; the evidence README credits the missing gain to drawing 12% more draws instead.
- Both the per-vertex term and the per-draw palette's light texel are taken from misplaced or uninitialised texels.

Possible fixes:
- Store with a 4-component base: pass GL_RGBA as baseInternalFormat. DOOM 3's GL_RGBA/UNSIGNED_BYTE upload then takes the memcpy path, and other source formats are unpacked to RGBA correctly.
- Or choose a TexFormat that matches texImage->Format.
- Either way, add a per-object cube-kind count to the context totals so the shortcut becomes visible.
- **Scenario:** DOOM 3 1.3, image_useNormalCompression 1, RETROGL_DOT3=vertex (the default), bump pass on.

R_CreateNormalizationCubeMap calls glTexImage2D(GL_TEXTURE_CUBE_MAP_POSITIVE_X+i, 0, GL_RGB8, 32, 32, 0, GL_RGBA, GL_UNSIGNED_BYTE, ...), and each face is stored scrambled.

At a point-light interaction vertex whose tangent-space light vector has x/z >= 0.5, the lookup lands in column >= 24 of the +Z face. That column was never written, so the vertex's light term is whatever the heap held: often 0 (black), otherwise random, and different from run to run. The palette's light texel at the draw's mean direction is misplaced the same way. Ambient-lit bump surfaces get a wrong term for 3 of the 4 texels.

How to verify on .124: log texImage->Format and fxcm_kind's verdict per cube object. The current build should show GL_RGB (0x1907) and ANY for the 32x32 cube; a fixed build should show NORM, and the r8 shortcut's roughly 6% gain should appear.
- **Verifier's fix:** Change both cube store calls in fxddtex.c: `fxcmStoreFace` (line 819) and the cube branch of `fxDDTexSubImage2D` (line 2030). Today they pass `texImage->Format` to `_mesa_texformat_rgba`'s store, `_mesa_texstore_rgba`. That function is only correct when the base format has 4 components, i.e. GL_RGBA.

Store through Mesa's 32-bit RGBA store instead, through one helper:

```c
static GLboolean
fxcm_store(GLcontext *ctx, struct gl_texture_image *ti, GLint x, GLint y,
           GLint w, GLint h, GLenum format, GLenum type,
           const GLvoid *pixels, const struct gl_pixelstore_attrib *packing)
{
   switch (ti->Format) {
   case GL_RGBA: case GL_RGB: case GL_LUMINANCE: case GL_LUMINANCE_ALPHA:
   case GL_ALPHA: case GL_INTENSITY:
      break;
   default:
      return GL_FALSE;   /* colour index, depth: keep dimensions only */
   }
   /* GLchan = GLubyte on little-endian x86: rgba8888_rev's bytes are
    * R,G,B,A, the same layout as _mesa_texformat_rgba */
   return _mesa_texformat_rgba8888_rev.StoreImage(ctx, 2, ti->Format,
            &_mesa_texformat_rgba8888_rev, ti->Data, x, y, 0, ti->Width * 4, 0,
            w, h, 1, format, type, pixels, packing);
}
```

Call it as `fxcm_store(ctx, texImage, 0, 0, width, height, ...)` in `fxcmStoreFace`; on GL_FALSE, free `Data` and set it to NULL as the code does now. In the sub-image branch call `fxcm_store(ctx, texImage, xoffset, yoffset, width, height, ...)`.

Keep `texImage->TexFormat = &_mesa_texformat_rgba`. `fxcm_sample`, `fxcm_kind` and the FetchTexel functions then need no change. `_mesa_texstore_rgba8888` expands any colour base to four components the GL way (RGB gets alpha 255, L becomes LLL plus 255, A becomes 000A, I becomes IIII, LA becomes LLLA), and it honours offsets and row stride. The harness confirmed it is exact for all six colour bases and the sub-image, and gives NORM (error 3) and CONST for DOOM 3's two cubes.

A smaller alternative that only covers DOOM 3: pass GL_RGBA instead of `texImage->Format` at both calls. RGB is then exact for GL_RGB and GL_RGBA faces, but alpha stays the source's and L/A/I/LA faces keep the wrong colours.

Add with the fix:
- **Regression test:** a python source test that fails if either cube store again passes `texImage->Format` to `_mesa_texformat_rgba`'s store. The existing test never stores a face, which is why it missed this.
- **Logging:** log `IntFormat`, `Format` and the `fxcm_kind` verdict for each stored cube object, and add per-kind per-vertex term counts to the totals line at context destruction.

How to test on .124: DOOM 3 1.3, `timedemo demo1`, `image_useNormalCompression 1`, `RETROGL_DOT3` at its default. In the log, the 32x32 cube should show 0x8051/0x1907 with kind NORM and the 2x2 cube CONST; the current build shows ANY for both. Compare 640x480 frame rate against r8's 11.3: up to the roughly 6% the per-vertex lookup cost in r6 should come back. Bump-lit point-light shading should be correct (max(0, z)); with the current build it may look blotchy or vary from run to run where it reads unwritten texels.

## [major] A failed _mesa_realloc in the glDrawElements compaction leaves freed buffers in use: use-after-free writes and a double free on later draws

- **Where:** `t_array_api.c:433` (memory) - **status: OPEN**
- **Defect:** Mesa 6.2's _mesa_realloc (main/imports.c:198-207) mallocs the new block, copies, and then frees the old block unconditionally. If the malloc fails, it returns NULL with the old block already freed.

Four compaction grow paths return GL_FALSE on NULL but keep the freed pointer and its old size:
- tnlc_grow (line 433): tnlc.elts / tnlc.src keep eltsize / srcsize.
- tnlc_grow_map, stamp (line 452): keeps mapsize.
- tnlc_grow_map, map (line 456): if the stamp grow succeeded and this one fails, map dangles while stamp is the new block.
- GATHER data grow (line 565): tnlc.data[k] keeps datasize[k].

The failing draw falls back to the 0.1.92 path as documented. On the next compaction call:
- If the new need fits the stale size, the code writes into the freed block: tnlc.elts[i]= (rebase), tnlc.stamp[v]= (uniq pass), tnlc.map[v]= and tnlc.src[nv++]= (gather), memcpy into tnlc.data[k]. This is heap corruption.
- If it needs more, _mesa_realloc(freed, oldSize, ...) copies out of the freed block and frees it again: a double free.

The compaction is on by default in every OpenGL process, and these are the ICD's largest per-draw allocations: stamp and map up to about 25 MB each for indices near the 4M cap, elts 1.5 times the index count. Large contiguous blocks are the ones most likely to fail in a fragmented 32-bit address space.

I found no other memory defect in the compaction:
- VB->Count stays <= MaxArrayLockSize on every path; GATHER chunks give nv <= lim; vb.Size and fxMesa->verts are lim + MAX_CLIPPED_VERTICES.
- Rebased and remapped indices stay below VB->Count.
- Stamp wrap and growth zeroing are correct.
- Arrays are restored on every path that modified them.
- The array cache re-reads ctx->Array on every unlocked draw.

Suggested fix: on NULL, set the pointer to NULL and the size to 0, or malloc, copy and free by hand so the old block survives a failure.
- **Scenario:** A game (any process; RETROGL_TNL_COMPACT defaults on) issues a sparse glDrawElements reaching vertex 3,000,000 while its address space is fragmented.

1. tnlc_grow_map(3000001) calls _mesa_realloc(tnlc.stamp, ...), the malloc of about 18 MB fails, and the old stamp block is freed. mapsize stays at its earlier value (say 12,000) and the draw takes the old path.
2. The next ordinary glDrawElements (max index 5,000, below the stale 12,000) runs the uniq pass and writes tnlc.stamp[v] = gen into the freed block, which the heap may already have handed to something else: heap corruption.
3. A later draw needing a bigger map calls _mesa_realloc on the freed pointer: it reads freed memory and frees it a second time. msvcrt's heap crashes later, far from the cause.
- **Verifier's fix:** MINIMAL FIX
Give the four grows C realloc's contract, so their existing "if (!q) return GL_FALSE;" keeps a live block.

Verified in the same harness:
- All five failure scenarios are clean.
- The failing draw falls back.
- The next draw compacts exactly, including the grow after a failure.
- LeakSanitizer finds no leak from the fix.

In src/mesa/tnl/t_array_api.c, add this above tnlc_grow:

/* _mesa_realloc (main/imports.c) frees the old block even when its malloc
 * fails; these grows keep the old block on failure and fall back, so they
 * need C realloc's contract: on failure the old block is untouched */
static void *
tnlc_realloc(void *old, size_t oldsize, size_t newsize)
{
   void *q = _mesa_malloc(newsize);
   if (q && old) {
      _mesa_memcpy(q, old, oldsize < newsize ? oldsize : newsize);
      _mesa_free(old);
   }
   return q;
}

Then change _mesa_realloc( to tnlc_realloc( at lines 433, 452, 456 and 565, and nothing else.

If stamp grows but map fails, the state stays consistent: stamp is a larger live block, map is the old live block, and mapsize is unchanged. The next grow copies mapsize entries and zeroes the rest.

ALTERNATIVE (the claim's first option)
On NULL, store the NULL and set the size to 0. In tnlc_grow_map, mapsize must be set to 0 when either stamp or map is lost; otherwise a NULL stamp or map is indexed.

SAME ROOT CAUSE IN 0.1.93, fxsetup.c:669-678 (fxd3PaletteForDraw)
Replace the "if (q) {...}" with:
   fxd3_col_data = q; fxd3_col_size = q ? want : 0;
The existing guard "fxd3_col_data && count <= fxd3_col_size" then skips the per-vertex term for that draw. The tnlc_realloc helper would also work here.

REGRESSION TEST (project rule)
- A native test that includes the true t_array_api.c compaction region (via __has_include, else a pin) with:
  - a fault-injecting _mesa_malloc;
  - a _mesa_free that keeps freed blocks in quarantine filled with a canary.
- It runs the five sequences above and asserts:
  - the fixed result: GL_FALSE on the failing draw, then an exact compaction on the next, no canary disturbed, no block freed twice;
  - the old buggy result: the 0.1.93 _mesa_realloc variant disturbs a quarantined block.
- A python source check that no tnlc_* function and no grow in fxd3PaletteForDraw keeps a pointer across a failed _mesa_realloc.

## [major] DOT3 normal map is sampled with the cube unit's texture coordinates: the bump detail comes from the light vector, not from the surface st

- **Where:** `fxvb.c:769` (semantics) - **status: FIXED r9**
- **Defect:** For a DOT3 draw (FXD3S_DOT3), GL unit 1 holds the cube map and stays _ReallyEnabled, so _EnabledUnits is 0x3. fxChooseVertexState (fxvb.c:763-771, unchanged in 0.1.93) therefore sets SETUP_TMU0|SETUP_TMU1 with tmu_source = {1, 0}. That puts GL unit 1's coordinates (DOOM 3's 3-component tangent-space light vector) into GrVertex tmuvtx[0], which is Glide ST0 and feeds TMU0. They are scaled by s0scale, which is stale: fxRunPipeline (fxtris.c:1454) reads Unit[tmu_source[0]], the cube, and the cube has no DriverData. The surface st of GL unit 0 lands in tmuvtx[1] (ST1, TMU1).

The normal map itself is set up by fxSetupTextureSingleTMUNapalm_NoLock(ctx, 0) (fxsetup.c:2179) on ti->whichTMU. A texture first loaded by the single-TMU path goes to FX_TMU0 (fxsetup.c:1225; fxTMCheckStartAddr always returns TRUE under TEXUMA, fxtexman.c:241, and our h5 Glide advertises TEXUMA). FX_TMU_BOTH also maps to TMU0. So TMU0 looks up the DOT3 palette at (light.x*s0scale, light.y*t0scale) rather than at the normal map's own st. If the hint is disabled by the single-TMU setup, both TMUs use ST0, which is just as wrong.

Research r11 required that the light unit be excluded so fxChooseVertexState emits only the bump unit's coordinates ('hwUnits excludes the light unit'); that change is not in the diff. The per-vertex term is computed on the CPU from VB->TexCoordPtr[1], so the vertex mode still looks lit, but the palette 'bump detail' is unrelated to the surface. Light-vector coordinates vary fast, so the hardware LOD mostly picks tiny mips and the detail averages out. The shipped evidence is consistent with this: r8_bump against r8_default (no bump at all) has nearly the same high-frequency content, Laplacian RMS 17.4 vs 17.1 on frame 0.
- **Scenario:** DOOM 3 with image_useNormalCompression 1 and RETROGL_DOT3=vertex or draw: every DOT3 interaction whose normal map is resident as FX_TMU0 or FX_TMU_BOTH, which is all of them on the V5 with UMA. Minimal GL repro: unit 0 is a paletted checkerboard normal map on a quad with st 0..4; unit 1 is a normalization cube; every vertex gets the same unit-1 light vector from an array; COMBINE DOT3_RGBA with TEXTURE and PREVIOUS; orthographic projection. GL writes a checkerboard into alpha. The ICD writes one uniform value, because ST0 is constant over the quad. Fix direction: in DOT3/DOT3V states give tmuvtx[0] only unit 0's coordinates (tmu_source[0]=0, no SETUP_TMU1) and take s0scale from unit 0.
- **Verifier's fix:** Treat a DOT3 draw on the vertex side exactly as it is already treated on the texture side: a single-texture draw of unit 0. In fork src/mesa/drivers/glide/fxvb.c fxChooseVertexState, after `fxMesa->tmu_source[0] = 0; fxMesa->tmu_source[1] = 1;`, test the DOT3 states before the `_EnabledUnits & 0x2` branch:

```c
   if (fxMesa->d3state == FXD3S_DOT3 || fxMesa->d3state == FXD3S_DOT3V) {
      /* a DOT3 draw samples ONE texture, unit 0's normal map
       * (fxSetupTextureSingleTMUNapalm_NoLock(ctx, 0)); unit 1's cube is
       * consumed on the CPU (fxd3PaletteForDraw reads VB->TexCoordPtr[1]
       * itself). Emit only unit 0's st in ST0, with unit 0's scale, and no
       * ST1: with GR_STWHINT_ST_DIFF_TMU1 off Glide broadcasts ST0 to every
       * TMU, so this is right whichever TMU holds the map. DOT3V draws
       * untextured, so it needs no coordinates. */
      if (fxMesa->d3state == FXD3S_DOT3)
         ind |= SETUP_TMU0;
   }
   else if (ctx->Texture._EnabledUnits & 0x2) {   /* unchanged */
      ...
```

Why the ordering is safe:
- d3state is set in fx_check_IsInHardware, which runs first in fxRunPipeline (_FX_NEW_IS_IN_HARDWARE includes _NEW_TEXTURE).
- fxChooseVertexState runs next, under _NEW_TEXTURE and on every exit from fallback.
- d3state depends only on texture state.
- The s0scale update at fxtris.c:1453 then reads Unit[tmu_source[0]] = Unit[0] in the same pass, so s0scale becomes the normal map's sScale/tScale and the stale cube scale disappears with no other change.
- The vertex format matches what Mesa already uses for every ordinary unit-0 single-texture draw.

Regression tests:
- **Python source test:** in fxChooseVertexState, the FXD3S_DOT3 test comes before `_EnabledUnits & 0x2`. The DOT3 branch neither sets `tmu_source[0] = 1` nor adds SETUP_TMU1. DOT3V adds no SETUP_TMU bits.
- **Native test (optional):** a pure decision helper (d3state, enabled units) -> (setup bits, tmu_source), asserting both the fixed result for DOT3 and the old {1,0} TMU0|TMU1 result.

Lead's hardware check on .124:
- **Setup:** DOOM 3 stock exe, image_useNormalCompression 1, RETROGL_DOT3=vertex and then draw, matched-frame captures at frames 300/900/1500 with d3shots_093.py.
- **What proves it:** floor and wall relief that lines up with the panel seams and bolts, which r8_bump lacks. Laplacian RMS should rise clearly above r8_default; today it is 14.2 against 13.7. The fps should be unchanged within noise.
- **Synthetic check:** with RETROGL_EMULATE=all, a paletted checkerboard normal map on unit 0, a normalisation cube on unit 1, one constant light vector and DOT3_RGBA should write a checkerboard into alpha. Today it writes one uniform value.

## [major] DOT3 bump pass samples the normal map with the cube unit's texture coordinates (light vector), with a stale scale

- **Where:** `fxvb.c:764` (state) - **status: FIXED r9**
- **Defect:** At 975be02, in an FXD3S_DOT3 draw both GL units are enabled: unit 0 is the 2D normal map and unit 1 is the cube. So ctx->Texture._EnabledUnits == 0x3 (texstate.c:3028 counts a cube-enabled unit). fxChooseVertexState (fxvb.c:764-771) therefore swaps the sources: tmu_source = {1, 0} with SETUP_TMU0|SETUP_TMU1. That puts VB->TexCoordPtr[1], the cube's coordinates, into GrVertex.tmuvtx[0], which is GR_PARAM_ST0. The normal map is drawn single-TMU (fxsetup.c:2172 -> fxSetupTextureSingleTMUNapalm_NoLock(ctx, 0)) on ti->whichTMU. Under UMA that is TMU0, because fxTMCheckStartAddr returns TRUE (fxtexman.c:241), and TMU0 samples ST0. Unit 0's real st coordinates go to tmuvtx[1], which TMU0 never reads. The scale is stale as well: fxRunPipeline's per-TMU scale update (fxtris.c:1454-1460) reads Unit[tmu_source[0]], i.e. the cube. A cube object has no DriverData (fxddtex.c:253 and the face path), so s0scale/t0scale keep the scale of whatever 2D texture was last on unit 1. Research r11 section 2.3, items 3 and 4, names exactly these two places ('an emulation that consumes unit 1 (DOT3) must stop that unit from being emitted'). Neither fxChooseVertexState nor the scale update reads d3state. Only fx_check_IsInHardware and fxSetupTexture_NoLock were taught about the consumed unit. Fix direction: when d3state is DOT3 or DOT3V, choose the vertex state as if only unit 0 were enabled (tmu_source[0] = 0, no SETUP_TMU1) and take s0scale from unit 0.
- **Scenario:** Stock DOOM 3 1.3, image_useNormalCompression 1, RETROGL_DOT3 unset (vertex) or draw. In every pass-2 bump draw, unit 0 is the paletted bump map (glTexCoordPointer 2 floats, st) and unit 1 is normalCubeMapImage (glTexCoordPointer 3 floats, localLightVector). The palette lookup reads the bump map at (L.x*s0scale, L.y*t0scale) instead of st. Here L is the tangent-space light vector in world units, and the scale is that of pass 3's light-projection image, about 128-256. The coordinates therefore move by thousands of texels per pixel. The TMU reads the coarsest mips (roughly the map's average normal), or aliased texels near a light where L is small, and never the surface's own relief. In 'draw' mode the whole N.L term is wrong. The CHANGELOG's 'bump mapping ON' rows (11.3 / 9.5 fps) measured this pass. Check on .124 (RETROGL_DOT3=draw): a lit wall's bump shading does not line up with its diffuse texture, and a pattern centred on the light position appears instead. Unpaletted maps (FXD3S_DOT3V, drawn untextured) are not affected.
- **Verifier's fix:** Minimal fix, all in fxvb.c fxChooseVertexState. Have the emit see only unit 0 for a DOT3 or DOT3V draw:

   GLuint units = ctx->Texture._EnabledUnits;
   /* a DOT3 draw consumes unit 1 (fx_check_IsInHardware runs before this in
    * both callers): unit 0's normal map is drawn alone and samples ST0;
    * fxd3PaletteForDraw reads the light vectors from VB->TexCoordPtr[1] */
   if (fxMesa->d3state == FXD3S_DOT3 || fxMesa->d3state == FXD3S_DOT3V)
      units &= 0x1;

Then use `units` in place of the three `ctx->Texture._EnabledUnits` reads that pick tmu_source and SETUP_TMU0/TMU1. A DOT3 draw then gets tmu_source = {0,1}, ind = TMU0 only and vertex_format 0 (no ST1). TMU0 samples st, and if the map sits on TMU1, Glide broadcasts ST0 there (the stock single-texture behaviour).

fxtris.c needs no change: fxRunPipeline's scale update reads Unit[tmu_source[0]], which becomes Unit[0], so s0scale/t0scale come from the normal map. Both callers of fxChooseVertexState (fxRunPipeline, and fxCheckIsInHardware on leaving software fallback) run fx_check_IsInHardware first, and every d3state change comes with _NEW_TEXTURE, so d3state is current when it is read.

The change is scoped by the existing switches. With RETROGL_EMULATE=0 or RETROGL_DOT3=skip, d3state is never DOT3/DOT3V, so behaviour is unchanged. Optional pure saving: DOT3V is drawn untextured, so `units = 0` there.

I have not built or run this.

Tests:
- A Python source test that fxChooseVertexState masks unit 1 on FXD3S_DOT3/FXD3S_DOT3V before choosing tmu_source.
- Optionally, a pure helper in fxdoom3.h (emit units = enabled & 1 when consumed) with a native test that checks 0x3 becomes 0x1, plus the old buggy value 0x3, which gives tmu_source {1,0}.

On .124:
- Run stock DOOM3 1.3 with image_useNormalCompression 1, RETROGL_DOT3=draw, then vertex, using d3shots_093.py frames 300/900/1500.
- Compare the luminance ratio against an r8_default-style run. The frame-900 wall must show the door-frame arch and panel relief aligned with the diffuse map, and the stripes and curved bands must be gone.
- Re-measure the bump-ON fps. Correct st reads finer mips, but each vertex now carries one fewer texcoord pair.
- A crisp synthetic check: RETROGL_EMULATE=all, a quad with st 0..4, a paletted checkerboard of normals (0,0,1) and (1,0,0) on unit 0, a normalization cube on unit 1 with every vertex at (0,0,1), DOT3_RGBA into alpha. The correct result is a 4x4 alpha checkerboard. The bug gives a uniform value, because ST0 is the constant (0,0).

## [minor] The context-creation 'caps:' line in C:\retrogl.log silently drops 7 of the 38 capability markers

- **Where:** `fxapi.c:934` (memory) - **status: OPEN**
- **Defect:** rgl_caps (fxcaps.h) holds 38 markers totalling 1,257 characters with separators. The logger at fxapi.c:929-940 copies them into char caps[1024] and stops at the first marker that does not fit (the 'break' at line 934). Nothing records that it truncated.

The logged line lists 31 markers and omits:
- RETROGL_CAP:RETROGL_AA_LOD_BIAS=-1.0, =-1.5 and =*;
- RETROGL_DEFAULT:RETROGL_AA_LOD_BIAS=0;
- all three RETROGL_TNL_COMPACT markers.
fxcaps.h says this line exists to put the table 'in C:\retrogl.log for the dashboard'.

The DLL image itself still carries every marker, and panel 2.3.0 scans the image, so panel decisions are correct today. No code in the repo parses the log line yet.

Related: the panel's CTL_CAPS_MAX (1536 bytes) holds today's 1,295 bytes with about 240 to spare. On overflow, ctl_caps_collect returns -1, icd_examine clears the list, and the ICD is treated as declaring nothing: every gated choice disappears, and the panel does not say why.

Suggested fix: log the table over several lines or size the buffer from the table, and append '(+N more)' if it ever truncates.
- **Scenario:** Start any OpenGL game on ICD 0.1.93 and read C:\retrogl.log. The caps line ends at 'RETROGL_CAP:RETROGL_AA_LOD_BIAS=-0.5' and no RETROGL_TNL_COMPACT marker appears, although the build implements the switch. Anyone (or any future dashboard) reading the log to check whether a build supports TNL_COMPACT=0 or AA_LOD_BIAS=-1.0 would conclude that it does not.
- **Verifier's fix:** Write the line without a fixed buffer, so it can never be cut. It stays ONE caps: line, and every literal is still read, so all of them stay in the DLL image.

1. fxrlog.h, beside rgl_log:

/* [retro3dfx 0.1.94] one line: prefix, then every item of a NULL-ended list,
 * space-separated. No fixed buffer, so nothing is ever cut - 0.1.93 joined the
 * caps table into char caps[1024] and silently dropped 7 of 38 markers. */
static void __attribute__((unused))
rgl_log_list(const char *prefix, const char *const *items)
{
   int i;
   FILE *f = fopen(RGL_LOGFILE, "a");
   if (!f)
      return;
   fputs(prefix, f);
   for (i = 0; items[i]; i++) {
      if (i)
         fputc(' ', f);
      fputs(items[i], f);
   }
   fputc('\n', f);
   fflush(f);
   fclose(f);
}

2. fxapi.c: replace the block at lines 927-942 (int ci; char caps[1024]; ... rgl_log("caps: %s", caps);) with:
   rgl_log_list("caps: ", rgl_caps);

3. Tests:
   - Update tests/python/test_icd_doom3_source.py::test_the_caps_table_is_logged_at_context_creation. It greps for rgl_caps[ci], which disappears from fxapi.c, so it would fail. It should assert that fxapi.c calls rgl_log_list("caps: ", rgl_caps) and contains no "char caps[".
   - Add assertions that fxrlog.h's rgl_log_list walks items until a NULL entry, with no fixed-size char array and no break.
   - A native test needs an io.h stub (tests/native/stubs has windows.h only) and an #ifndef-overridable RGL_LOGFILE. Then it can include fxcaps.h + fxrlog.h, write to a temp file, and assert the single line equals "caps: " followed by all rgl_caps entries joined with spaces.

Smaller-diff alternative: in the existing loop, replace "break;" with a flush when used != 0 (rgl_log("caps: %s", caps); used = 0; caps[0] = '\0';) and log the remainder after the loop. That gives two caps: lines today with nothing lost, but anything reading the log must join the lines, so the single-line helper is preferred.

Optional, panel side, for the lead (outside this ICD fix): make icd_examine log "capability list overflowed CTL_CAPS_MAX" to 3dfxctl.log instead of clearing the list silently.

## [minor] Every deleted cube-map texture leaks: the object, all its face images, and up to 6 x 256 KB of stored face data

- **Where:** `fxddtex.c:494` (memory) - **status: OPEN**
- **Defect:** In Mesa 6.2, ctx->Driver.DeleteTexture is responsible for freeing a deleted object. _mesa_DeleteTextures unlinks the object (_mesa_remove_texture_object) and then calls the hook; free_shared_state at context destruction does the same per name.

fxDDTexDel returns at 'if (!ti) return;' (line 494), before its _mesa_delete_texture_object call, whenever the object has no tfxTexInfo. By 0.1.93's design a cube-map object never gets one: fxDDTexBind and fxDDTexParam ignore the cube target, and fxcmStoreFace allocates none.

So every glDeleteTextures of a cube texture, and every cube object still alive at context destruction, leaks:
- the gl_texture_object;
- every face x level gl_texture_image;
- the MESA_PBUFFER_ALLOC'd base faces (up to 256 x 256 x 4 bytes each).

Before 0.1.93 no cube object could exist, because the extension was not advertised.

DOOM 3 deletes its file-loaded cube textures (skies, env reflections) in BeginLevelLoad at every level load when com_purgeAll is set, which the 0.1.93 texobj.c comment says is the case on .124 (below 512 MB). EndLevelLoad also purges unreferenced ones, and vid_restart deletes all of them, including the normalisation and ambient cubes.

Suggested fix: call _mesa_delete_texture_object when ti is NULL. When doing so, also clear fxcm_kind's cache entry (fxsetup.c fxcm_kind_obj/fxcm_kind_name) in fxDDTexDel. That cache is keyed by object pointer plus name and never invalidated; today the leak happens to prevent a reused address from matching it, but once objects are freed, a different cube allocated at the same address with the same name would inherit the wrong kind.
- **Scenario:** DOOM 3 played through several maps on .124 with com_purgeAll set.

Each map load purges the previous map's sky and environment cube textures. Every purged cube with 256x256 faces leaks about 1.5 MB of face data plus 6 faces x 9 levels of image headers, and every vid_restart leaks the normalisation and ambient cubes as well.

The ICD's heap use therefore grows for the whole session in a 32-bit process on a 512 MB box. That growth also raises the odds of the allocation failures behind the two realloc findings.
- **Verifier's fix:** Minimal fix in two parts. It needs no switch: it restores Mesa's DeleteTexture contract, whose default hook is _mesa_delete_texture_object.

1. fxddtex.c fxDDTexDel. Forget the object in the cube-kind cache for every delete, then free on the no-tfxTexInfo path instead of returning:

   if (fxst_eager > 0)
      fxTMEagerForget(tObj);
   fxcmForget(tObj);   /* a later object at this address must not inherit its cube kind */

   if (!ti) {
      /* never seen by the texture manager: every cube map (fxcmStoreFace keeps its
       * faces in Mesa's images and gives it no tfxTexInfo), a 3D/rect object, the
       * default and proxy objects, a name never bound. Mesa has already unlinked it,
       * so DeleteTexture must free it or nothing ever will. */
      _mesa_delete_texture_object(ctx, tObj);
      return;
   }
   ... (the ti path is unchanged)

2. fxsetup.c, beside fxcm_kind, with an extern in fxdrv.h:

   void
   fxcmForget(const struct gl_texture_object *tObj)
   {
      int i;
      for (i = 0; i < 4; i++)
         if (fxcm_kind_obj[i] == tObj)
            fxcm_kind_obj[i] = NULL;
   }

Tests:
- Native: make the 4-entry kind cache pure functions (lookup/put/forget) in fxdoom3.h, or pin them. Assert that put(A,5,NORM) then forget(A) gives a lookup(A,5) miss (the fixed value), and that without forget it returns the stale NORM (the old-buggy value).
- Python source test: in fxDDTexDel, fxcmForget(tObj) comes before the ti check; the 'if (!ti)' block calls _mesa_delete_texture_object(ctx, tObj) before 'return'; no bare 'if (!ti) return;' is left.
- Optional, to make it visible: count objects freed with no tfxTexInfo in the doom3 totals line.

Hardware check for the lead on .124 (stock DOOM3.exe, defaults; timedemo cannot show it, because demos never purge):
- From the console, alternate between two DIFFERENT maps 4-5 times, plus 2-3 vid_restarts.
- After each load, read DOOM3.exe's PrivatePageCount via wmic, or the new counter.
- 0.1.93 grows about 1.5 MB more per map change than the fixed build (env/bland). The fixed build's counter rises by the number of purged cubes.
- DOT3 lighting must look the same after each vid_restart.

## [minor] A failed fxd3_col_data realloc leaves a freed pointer that the next smaller DOT3 draw writes through and hands to the vertex emit

- **Where:** `fxsetup.c:671` (memory) - **status: OPEN**
- **Defect:** This is the same _mesa_realloc behaviour as the compaction finding (it frees the old block even when the new malloc fails).

In fxd3PaletteForDraw (RETROGL_DOT3=vertex), a failed grow leaves fxd3_col_data pointing at the freed block with fxd3_col_size unchanged; the 'if (q)' only skips the assignment. The guard at line 680, 'if (fxd3_col_data && count <= fxd3_col_size)', then lets in the next draw whose VB->Count fits the old size:
- it writes count x 16 bytes of per-vertex colour into the freed block;
- it sets VB->ColorPtr[0] = &fxd3_col, so fxvbtmp.h's emit reads vertex colours from freed memory;
- a later, larger draw calls _mesa_realloc on the freed pointer, which reads it and frees it again (double free).

The block is small (at most VB->Size + 256 = 3,281 entries, about 52 KB), so failure is less likely than in the compaction. The outcome is still heap corruption rather than the intended 'skip the per-vertex term'.

Otherwise this function is sound: the scratch is sized to VB->Count before use, all three bind paths reset VB->ColorPtr[0] each pipeline run, and the ICD allows only one context, so the static buffer is never shared concurrently.

Suggested fix: on NULL, set fxd3_col_data = NULL and fxd3_col_size = 0.
- **Scenario:** DOOM 3 under memory pressure, RETROGL_DOT3=vertex.

1. fxd3_col_size is 2,056 from an earlier 1,800-vertex draw.
2. A 2,900-vertex DOT3 draw tries to grow to 3,156 entries; the malloc fails and the block is freed, but the pointer and size are kept. That draw skips the per-vertex term.
3. The next DOT3 draw, with VB->Count 1,500, passes the guard: it writes 24 KB into the freed block and emits its vertex alphas from it, corrupting whatever now owns that memory.
4. A later DOT3 draw above 2,056 vertices double-frees the block.
- **Verifier's fix:** This goes in fxsetup.c `fxd3PaletteForDraw`, the grow block at lines 669-678, on a fork branch.

**Minimal fix (the auditor's).** `_mesa_realloc` has already freed the old block when it returns NULL, so forget it:

```c
         if (q) {
            fxd3_col_data = q;
            fxd3_col_size = want;
         }
         else {                     /* _mesa_realloc freed the old block */
            fxd3_col_data = NULL;
            fxd3_col_size = 0;
         }
```

**Preferred variant.** The scratch's contents are dead between draws: every draw rewrites entries 0 to count-1 before anything reads them. So `_mesa_realloc`'s copy of up to 32 KB is wasted. Allocating first and freeing the old block only on success also keeps that block valid after a failure:

```c
      if (count > fxd3_col_size) {
         GLuint want = count + 256;
         /* not _mesa_realloc: it frees the old block even when the malloc
          * fails, and the old contents are dead (rewritten below) */
         GLfloat (*q)[4] = (GLfloat (*)[4]) _mesa_malloc(want * 4 * sizeof(GLfloat));
         if (q) {
            _mesa_free(fxd3_col_data);
            fxd3_col_data = q;
            fxd3_col_size = want;
         }
      }
```

Both run clean under AddressSanitizer on the auditor's sequence. With the minimal fix, the failing draw skips the per-vertex term and the next draw allocates afresh. With the variant, the failing draw skips and the old block keeps serving draws that fit.

**Regression test.** Extend tests/python/test_icd_doom3_source.py: inside `fxd3PaletteForDraw`, either no `_mesa_realloc(fxd3_col_data` remains, or the failure branch resets `fxd3_col_data = NULL` and `fxd3_col_size = 0`. Optionally, move the grow into a pure helper in fxdoom3.h and give it a native test with an allocator that fails on demand.

Apply the same pattern to `tnlc_grow` and `tnlc_grow_map` in t_array_api.c.

**Proof on .124.** None needed from the lead beyond the usual DOOM 3 run with the default `RETROGL_DOT3=vertex`: the picture and fps must not change, because only the failure path differs.

## [minor] Capability verdicts never reach /report or a row note: a stored gated value an ICD copy ignores is invisible after the Apply that wrote it

- **Where:** `3dfxctl.c:3834` (panel) - **status: FIXED in panel 2.4.0** (branch `worktree-panel24`, not yet on master or the share): `gated_notes()` on every row before the override scan, `/report` `caps:` per image and `offered:` per gated row; tests `test_3dfxctl_logic.c::t_the_images_that_lack_a_value_are_named_with_what_can_be_said`, `test_3dfxctl_panel.py::test_a_gated_values_verdict_reaches_the_row_before_the_override_scan` / `test_the_report_prints_each_images_capabilities_and_each_rows_offered_values`; seen under Wine with real images (`scripts/3dfx/3dfxctl/evidence/20261216_wine/`)
- **Defect:** write_report (3803-3872) prints 'system ICD: <path> <ver>' and 'game-local ICD: <path> <ver>' only. G.icd_caps, G.gicd[k].caps and the per-choice ctl_choice_state verdicts are printed nowhere. rows_load (1034-1061) still builds name-based notes only. So the only places a gated-value verdict ever appears are the combo's 'Current: ... not implemented' item (GUI only, NONE state) and the [WARN] lines of the one Apply that wrote the value. A SOME state (offered, but some copy lacks the marker) gets no note at all. r10 section 4.4 specified an orange row note naming the copies that treat the value as the default. r10 section 8 specified per-image 'caps:' lines and per-row 'offered: / not offered (why):' lines in /report, because the agent reads /report (DEPLOY.md:12, push_3dfxctl.py --report). Neither was implemented.
- **Scenario:** Box state: system ICD 0.1.93 (declares force), C:\Games\Quake3\retrogl.dll = 0.1.89 (reads RETROGL_TEXCOMPRESS, treats 'force' as an unknown word, so it stores as 'Game decides'), and RETROGL_TEXCOMPRESS=force already stored. On every later panel start the row shows 'Force - every texture compressed' selected with no note. /report prints 'RETROGL_TEXCOMPRESS = force' with no NOTE. Quake III meanwhile runs uncompressed. Also, the lead's remote check of 2.3.0 (push_3dfxctl.py --report) cannot tell whether Force and the DOOM 3 values are offered on .124 at all.
- **Verifier's fix:** This is the smallest fix that is correct. It touches scripts/3dfx/3dfxctl/3dfxctl.c and ctl_logic.h, and needs a version bump to 2.3.1, with VERSIONINFO kept in step.

**(1) A row note for a stored gated value (r10 section 4.4)**
`choice_state()` and a new helper must sit above `rows_load`: move them, or add forward declarations. Add the helper:

```c
static void gated_note(ROWSTATE *s, const ctl_choice *c)
{
    char lst[700]; int k, n = 0; lst[0] = 0;
    if (G.icd_present && !ctl_caps_has(G.icd_caps, c->cap)) {
        scat(lst, sizeof lst, "the system OpenGL driver %s (%s)", G.icd_dll, G.icd_ver[0] ? icd_short_ver(G.icd_ver) : "not ours");
        n++;
    }
    for (k = 0; k < G.ngicd; k++)
        if (!ctl_caps_has(G.gicd[k].caps, c->cap)) {
            if (n < 3) scat(lst, sizeof lst, "%s%s (%s)", n ? ", " : "", G.gicd[k].path, icd_short_ver(G.gicd[k].ver));
            n++;
        }
    if (n > 3) scat(lst, sizeof lst, " and %d more", n - 3);
    if (n)
        scat(s->note, sizeof s->note, "\"%s\" is not declared by %s - a game that loads one may get the default instead (ICDs before 0.1.93 declare nothing; 0.1.89-0.1.91 read it as an unknown word). ", s->cur, lst);
    else if (choice_state(c) == CTL_CS_UNKNOWN)
        scat(s->note, sizeof s->note, "\"%s\": no OpenGL driver could be read, so nothing shows it is implemented. ", s->cur);
    if ((n || choice_state(c) == CTL_CS_UNKNOWN) && s->note_level < 1)
        s->note_level = 1;
}
```

Call it in `rows_load` after the `ctl_icd_only()` block (about line 1061) and before `row_scan_elsewhere(s)`:

```c
if (s->present && r->choices) {
    const ctl_choice *c = ctl_choice_for(r, s->cur);
    if (c && c->cap) gated_note(s, c);
}
```

The `/report` settings line already prints `R[i].note`, so this also puts the verdict into the report as its NOTE.

**(2) Capability and offered lines in `write_report` (r10 section 8)**
After the `system ICD:` line, and after each `game-local ICD:` line, print `  caps: <each marker>`, or `  caps: (none declared - older than ICD 0.1.93, or not ours)`. Walk the NUL-separated, double-NUL-terminated list.

After each settings line of a row that has a gated choice, print one line:
`    offered: <value>(all|some) ...; not offered (no examined ICD declares it): <value> ...`
Take the states from `choice_state(c)` for every choice with `c->cap`.

**(3) Wording**
In the combo's "Current:" item and the Apply `[WARN]` lines, say "does not declare" instead of "does not implement ... gets the default". ICD 0.1.92 implements force without declaring it.

**(4) Tests**
- A native test in tests/native/test_3dfxctl_logic.c. Put the per-image "lacks this marker" decision in ctl_logic.h, for example `ctl_choice_lacking(c, nimg, caps, lack[])`, and assert: SOME lists exactly the 0.1.89-style empty image; ALL lists none; an unread (NULL) image is skipped; an ungated choice lists none.
- A Python source test in tests/python/test_3dfxctl_panel.py. Assert that `rows_load` calls the gated note before `row_scan_elsewhere` and only when `s->present`; that `write_report` prints `caps:` from `G.icd_caps` and from each `G.gicd[i].caps`, plus an `offered:` line. Re-check `test_the_report_prints_the_texture_compression_row` against the extra report lines.
- DEPLOY.md: document the Force choice and the new report lines. It still says "nothing forces it on" at lines 62 and 108.

## [minor] Help and labels misstate what two rows do: Real 16-bit colour (no effect through the system ICD; follows the game's display mode, not the desktop) and Texture compression ('only a game that asks is affected' with Force)

- **Where:** `ctl_logic.h:457` (panel) - **status: FIXED in panel 2.4.0** (labels/help per the verifier, Force relabelled "plain textures compressed too"; `t_the_real_16_bit_colour_row_says_what_it_does`, `t_texture_compression_is_an_icd_environment_choice_on_the_opengl_tab`; DEPLOY.md rows)
- **Defect:** COLOR16 help: 'When a game asks for 16-bit colour on a 16-bit desktop, give it a real 16-bit (RGB565) buffer'. Choice label (271): 'On - a real 16-bit buffer on a 16-bit desktop'. fxcolor16.h (0.1.90-0.1.93) applies the remap only in the ICD's own wglChoosePixelFormat, when the game's current display mode is 16 bpp or less. A game that reaches our ICD as the SYSTEM ICD (Microsoft opengl32 does its own match) or picks its own format (Quake III) is never affected. A game that switches itself to 16 bpp on a 32-bit desktop is affected. r10 section 5.3 required the help to say this. The 'Maximum speed' preset sets this row. The Texture compression help (447-455) still says 'Only a game that asks is affected', and the comment at 252-256 still says 'There is deliberately no "force it on" value', yet 2.3.0's Force stores plain RGB/RGBA as FXT1 in every game.
- **Scenario:** Press 'Maximum speed' (RETROGL_COLOR16=1), Apply, and start DOOM 3, CS 1.6, UT99 OpenGLDrv or the desktop ioquake3 at 16 bpp: each still gets a 32-bit buffer, so the preset's OpenGL change does nothing. Quake II via retrogl.dll with gl_bitdepth 16 on a 32-bit desktop does drop to RGB565 with a 16-bit Z, although the label limits it to a 16-bit desktop. With Force selected, the row's tooltip tells the user that games which do not ask are unaffected.
- **Verifier's fix:** All panel edits are for the lead: scripts/3dfx/3dfxctl/ is off-limits to this agent.

1. **Real 16-bit colour labels** (`ctl_logic.h`, `ctl_c_color16`):
   - `{ "Off - a 24/32-bit request gets 32-bit colour (default)", NULL }`
   - `{ "On - 16-bit colour when the game's display mode is 16-bit", "1" }`

2. **Real 16-bit colour help** (`CTL_ID_GL_COLOR16`): "Quake II and the games built on it ask our OpenGL driver for 24-bit colour whatever their colour-depth setting (gl_bitdepth 16 only switches the display). On: when the display mode the game runs in is 16-bit (its own setting or a 16-bit desktop), it gets a real 16-bit (RGB565) buffer with a 16-bit Z and no stencil, as a period card gave it. Off renders it in 32-bit colour. Only a game that loads our driver by name and lets it choose the pixel format (gl_driver retrogl) is affected. A game that reaches it through Windows' opengl32 (DOOM 3, Counter-Strike, UT99, ioquake3), or picks its format itself (Quake III and its family), gets what it asks for either way; the color16: line in C:\retrogl.log says which. A 16-bit buffer is half the memory traffic, which counts most with anti-aliasing; it shows the 16-bit dither of the original card. ICD 0.1.90+."

3. **Texture compression help:**
   - Replace "Only a game that asks is affected:" with "Game decides and Off change only a game that asks:". Keep the per-game list and the "saved settings" sentence as they are.
   - Append: "Force (ICD 0.1.93+) also stores every game's plain RGB/RGBA textures as FXT1, lossy (not alpha or luminance textures, nor one the game keeps updating): +9 to +35 % on ICD 0.1.92 (perf_1215/forcefxt1); level loads may take longer (not measured)."
   - Optionally relabel Force as "Force - plain textures compressed too (FXT1, fastest)", since not every texture is compressed.

4. **Source comment at lines 248-256:** replace the "deliberately no force it on value" paragraph with a note that ICD 0.1.92+ reads "force" (`fxtexcomp.h`). Under Force a game that does not ask, such as Quake III by default, is compressed too. The choice is offered only where an ICD declares `RETROGL_CAP:RETROGL_TEXCOMPRESS=force`.

5. **Tests:**
   - In `tests/native/test_3dfxctl_logic.c:517`, change the pin to the new qualified phrase. Add checks that the help names Force and says it affects games that do not ask.
   - Add a COLOR16 check: the help names the opengl32/system-ICD exclusion; neither the help nor the label says "16-bit desktop"; the help mentions "no stencil".
   - Keep the existing `!strstr(help, "softer")` rule.

6. **`DEPLOY.md`:**
   - Drop "nothing forces it on" from the Texture compression table row, and add the Force value.
   - Rewrite note 2's "This row cannot change that: it has no force on value and the ICD no such mode" to point at Force.
   - Add a Real 16-bit colour row that states the scope above.

7. **Rebuild and republish** `3dfxctl.exe`: the strings are compiled into it.

## [minor] CTL_CAPS_MAX overflow drops every marker silently; the shipped ICD already uses 1,259 of 1,536 bytes

- **Where:** `ctl_logic.h:657` (panel) - **status: FIXED in panel 2.4.0** (8,192 bytes, each marker once, an overflow keeps what fit and is logged, reported and noted; `t_the_caps_list_takes_the_real_table_twice_and_an_overflow_keeps_what_fit` on the fork's real `rgl_caps[]`, `test_a_capability_list_overflow_is_said_and_keeps_what_fit`)
- **Defect:** ctl_caps_collect returns -1 on overflow. icd_examine (3dfxctl.c:517-518) then discards the whole list with no ctl_log line, row note or /report line (fail-closed by design, but invisible). Measured on the shipped 0.1.93 (d72360b1): 38 markers = 1,259 bytes. About nine more markers of today's average length (~33 B) overflow. r10's planned rows would add that many (TNL_REUSE, GUARDBAND, cube-face/paraboloid values, their defaults). So would including fxcaps.h's static rgl_caps table from a second translation unit that uses it, which emits every literal twice (2,518 B). No test checks a real DLL's headroom. (The collector's own edge cases are correct: a marker at image start, a NUL as the last byte, 96 vs 97 chars, the exact outlen boundary, a format string, a >96-char string before a marker.)
- **Scenario:** An ICD 0.1.94 whose fxcaps.h declares 47 markers. The panel offers none of Force, the DOOM 3 values, the AA bias or compaction-off on any box. A stored RETROGL_DOT3=skip shows 'Current: "skip" - not implemented by the installed OpenGL driver' though the ICD implements it. Nothing in 3dfxctl.log or /report says the buffer overflowed.
- **Verifier's fix:** Minimal fix, prototyped and tested in the scratchpad only; nothing was committed.

1. scripts/3dfx/3dfxctl/ctl_logic.h
   - Change CTL_CAPS_MAX from 1536 to 8192. G grows by about 110 KB of BSS for 17 images.
   - In ctl_caps_collect, skip a marker already collected: add '&& !ctl_caps_has(out, img + i)' to the accept test, with a forward declaration of ctl_caps_has. A table linked from two translation units then costs nothing.
   - Keep the return contract: count, or -1 on overflow. On overflow, out still holds what fit, double-NUL terminated.
   - With this patch: the shipped DLL gives 38, the two-unit DLL gives 38, the 47-marker DLL gives 47.

2. scripts/3dfx/3dfxctl/3dfxctl.c: make the overflow visible.
   - On <0 in icd_examine, set a per-image flag (STACK.icd_caps_overflow, GAMEICD.caps_overflow).
   - ctl_log a line naming the DLL, e.g. "ICD <path>: more capability markers than the panel's N-byte list - values beyond it are not offered (fail-closed)". icd_examine needs the path for this.
   - write_report: add a "caps:" line per image (count and bytes, or OVERFLOW). r10 planned this line at its line 739, but it was never built.
   - In rows_load, when the flag is set, say "the panel could not read the driver's whole capability list" instead of the false "not implemented by the installed OpenGL driver".
   - Optional: keep what fit instead of dropping everything. Each kept marker is still positive evidence.

3. Tests.
   - tests/native/test_3dfxctl_logic.c: build an image from the true fork rgl_caps[] (via __has_include of the clone's fxcaps.h, else a pin), placed twice to model two translation units. Assert that collect returns the unique count, that the table needs at most CTL_CAPS_MAX/2, and that an overflow returns -1 but keeps what fit. The prototype fails on 2.3.0's header (-1, and over half) and passes with the fix; the suite goes 21/21.
   - Python: fxcaps.h is #included by exactly one .c in the fork. Every real ICD DLL from 0.1.93 on in voodoo-cleanroom/out collects without overflow.

4. Rollout order. Panel 2.3.0, with its 1,536-byte limit, is on the share and auto-deployed. Publish the fixed panel before any system ICD whose markers exceed 1,535 bytes ships, or let the ICD source test hold fxcaps.h's total at 1,535 bytes or less until then. The palette branch already uses 1,392.

Scratchpad files:
- Harnesses: /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/caps/capscan.c and /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/caps/panelsim.c
- Test DLLs: /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/caps/dup/two.dll and /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/caps/dup/icd47.dll
- Patched header: /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/caps/ctl_logic.fix.h
- Patched test: /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/caps/proto/tests/native/test_3dfxctl_logic.c

## [minor] An ICD that declares no markers is judged to implement nothing: false 'not implemented' label and false Apply [WARN] for ICD 0.1.92, and the same claim when no ICD was read

- **Where:** `ctl_logic.h:743` (panel) - **status: FIXED in panel 2.4.0** (an image without its reader's list is UNKNOWN; the label and Apply's [WARN] branch on it; a system ICD that is not ours is a listed empty list; `t_an_image_without_a_capability_list_is_unknown_not_not_implemented`, `test_a_stored_unoffered_value_says_not_implemented_only_when_that_is_known`). **The review of 2.4.0 found it back in 2.4.0's NEW row note** (`gated_notes` ended every list with "a game that loads it gets the default instead", the declares-nothing image included - reproduced with the real exe under Wine: r10 + a game-local 0.1.92 + Force); **fixed in 2.4.1**: `ctl_gated_note()` says "cannot be told" in grey for an image without a list (`t_a_stored_value_an_older_build_may_implement_is_not_said_to_get_the_default`)
- **Defect:** ctl_choice_state counts an image with no 'RETROGL_CAPS 1' header (any ICD before 0.1.93) as 'read, declares nothing', so it returns NONE or SOME. 3dfxctl.c:1477-1479 then labels a stored value 'Current: "force" - not implemented by the installed OpenGL driver: it behaves as the default'. apply_all (2841-2849) prints '[WARN] ... does not implement "force" - a game that loads it gets the default'. ICD 0.1.92 (fork a82c7e1, DLL e51a87e9) implements RETROGL_TEXCOMPRESS=force (FXTC_FORCE) but carries no markers, so both statements are false for it. The same 'not implemented by the installed OpenGL driver' label is also shown in the UNKNOWN state, when no ICD image was read at all. That contradicts ctl_icd_ignores' 'no ICD read proves nothing' rule and r10 section 4.4 ("no capability list" / "the OpenGL driver could not be read"). An image without the header should be 'unknown for values', not 'has none'.
- **Scenario:** I ran ctl_logic.h over the real DLLs. System 0.1.93 r8 (d72360b1) plus game-local 0.1.92 (e51a87e9): choice_state(force) = SOME, so it is offered. Choosing Force and pressing Apply prints '[WARN] Texture compression: C:\Games\Quake2\retrogl.dll (voodoo-cleanroom 0.1.92) does not implement "force"'. That is the build on which force measured +9 to +35 % on .124. With 0.1.92 alone (e.g. a rollback of the system ICD) the state is NONE: Force is hidden, and a stored force reads 'not implemented ... behaves as the default' while Quake II/III are forcing FXT1.
- **Verifier's fix:** **Minimal fix:** keep offering fail-closed, but stop claiming "not implemented" for an image that declares no capability list.

I prototyped this in the scratchpad. The patch at /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/fix-unlisted-icd-caps.patch applies cleanly to origin/master (`patch -p1 --dry-run`). With it:
- 3dfxctl.c compiles under `i686-w64-mingw32-gcc -Wall` with no warnings.
- `test_3dfxctl_logic.c` passes 20/20 with the updated assertions.
- Over the real DLLs: system r8 + game-local 0.1.92 is SOME, and 0.1.92 alone is UNKNOWN.

**1. ctl_logic.h**
- Add `CTL_FN int ctl_caps_listed(const char *caps) { return ctl_caps_has(caps, "RETROGL_CAPS 1"); }`.
- In `ctl_choice_state`, count `unlisted` (a read image that has neither the marker nor the header). When `has == 0`, return `unlisted ? CTL_CS_UNKNOWN : CTL_CS_NONE`.
- `ctl_choice_offered` stays unchanged, so NONE and UNKNOWN both stay hidden.
- Correct the comment at :651 to: "0.1.89-0.1.91 read force as an unknown word; 0.1.92 implements it and declares nothing".

**2. 3dfxctl.c combo (~1462-1479)**
- Remember the unoffered choice's state: `int cs = choice_state(c); ... unoffered_state = cs;`.
- In NONE, keep "not implemented by the installed OpenGL driver: it behaves as the default".
- Otherwise use: "Current: \"%s\" - not offered: the installed OpenGL driver declares no values (older than ICD 0.1.93) or could not be read". That is 123 characters, which fits `lab2[160]`.

**3. 3dfxctl.c Apply (2841-2849)**
- When an image lacks the marker, choose the format with `ctl_caps_listed(...)`:
  - listed: keep "does not implement \"%s\" - a game that loads it gets the default".
  - not listed: "declares no values (older than ICD 0.1.93) - whether it implements \"%s\" cannot be told".
- Use the same argument list for both formats.
- This keeps a visible [WARN] for 0.1.89-0.1.91 copies, which really ignore force, without a false claim about 0.1.92.

**4. Optional precision.** A system ICD that is not ours (`G.icd_ver` empty, e.g. AmigaMerlin) implements no RETROGL_ value. The `choice_state()` wrapper could pass it as a listed empty list (`"RETROGL_CAPS 1\0\0"`) so it keeps NONE and "does not implement".

**5. Tests and docs**
- `test_3dfxctl_logic.c:811` expects `CTL_CS_UNKNOWN` for the 0.1.92 image.
- Add: `ctl_caps_listed(c92) == 0` and `ctl_caps_listed(c93) == 1`.
- Add: a header-only image without the force marker gives NONE; that image plus 0.1.92 gives UNKNOWN; both stay unoffered.
- Add a python source test that the label and the [WARN] sites branch on the state and on `ctl_caps_listed`.
- Update the tests/README.md row (line 319) wording.

## [minor] 'Maximum speed' deletes a selected Force texture compression (speed column still ABSENT from 2.2.x)

- **Where:** `ctl_logic.h:1040` (panel) - **status: FIXED in panel 2.4.0** (Maximum speed asks for `force` through `ctl_preset_offered`; `t_maximum_speed_forces_fxt1_only_where_an_icd_offers_it`, `test_a_preset_never_writes_a_value_no_installed_image_offers`)
- **Defect:** The preset row { CTL_ID_GL_TEXCOMPRESS, { CTL_ABSENT, "0", CTL_ABSENT } } was written when the row had no Force value ('speed and defaults leave them to the game'). 2.3.0 added 'Force - every texture compressed (FXT1, fastest)' but left the speed column ABSENT, not KEEP or force. preset_apply therefore sets the row's pending value to absent, and Apply deletes RETROGL_TEXCOMPRESS. r10 sections 5.1/5.2 (R1) specified 'Maximum speed -> Force when offered, else absent'. The native test pins the ABSENT (test_3dfxctl_logic.c:607-609), so the suite enforces the slowdown.
- **Scenario:** Select Force and Apply (Quake III 1024x768x32 +10.9 %, 1600x1200 +30.6 %, Quake II +20-35 % at 4x AA per perf_1215/forcefxt1). Later press 'Maximum speed' and Apply. The summary says '[OK] Texture compression = Game decides (default) -> HKCU\Environment\RETROGL_TEXCOMPRESS deleted'. Quake III does not ask for compression, so it now stores uncompressed textures: the speed preset made it slower.
- **Verifier's fix:** Implement r10 sections 5.2 and 4.4: "Maximum speed" asks for Force, and a preset never writes a gated value that no installed ICD offers. I prototyped this in the scratchpad (not committed). The patched native test passes 20/20, and the patched 3dfxctl.c compiles with no warnings under the Makefile's mingw flags (-Os -Wall -march=i586).

1. **scripts/3dfx/3dfxctl/ctl_logic.h:1040.** Change the row and its comment:
   `{ CTL_ID_GL_TEXCOMPRESS, { CTL_ABSENT, "0",        "force"    } },`
   The comment should say: Maximum quality turns compression off, Driver defaults leaves it to the game, and Maximum speed forces FXT1 where an installed ICD declares it, otherwise it leaves it to the game.

2. **ctl_logic.h, after ctl_preset_value.** Add a pure decision function so the rule can be tested natively:
```c
/* r10 4.4: a preset never writes an unproven value - a gated choice (cap != NULL)
 * the examined ICD images do not offer falls back to the row's default */
CTL_FN const char *ctl_preset_offered(const ctl_row *r, const char *v, int nimg,
                                      const char *const *img_caps)
{
    const ctl_choice *c = v ? ctl_choice_for(r, v) : NULL;
    if (c && c->cap && !ctl_choice_offered(ctl_choice_state(c, nimg, img_caps)))
        return CTL_ABSENT;
    return v;
}
```

3. **3dfxctl.c preset_apply.** Build the caps list the way choice_state() does: G.icd_caps when G.icd_present, then each G.gicd[k].caps. After the `if (R[i].disabled) continue;` line, add `want = v; v = ctl_preset_offered(R[i].row, v, nc, caps); if (want && !v) gated++;`. Optionally add a status-line note when gated is non-zero, e.g. "(a value the installed OpenGL driver does not implement was left at its default)". The result:
   - on a 0.1.93 ICD, speed writes "force"
   - on 0.1.89-0.1.92, or when no ICD could be read, it falls back to deleting the value, as today, with no [WARN]
   - if only some ICD copies declare Force, it writes "force" and Apply's existing per-copy [WARN] lines explain the rest

4. **Tests, changed deliberately.**
   - test_3dfxctl_logic.c:607-609: expect "force", and add the gate cases:
     - 0.1.93 caps gives "force"; system 0.1.93 plus an older game-local copy gives "force"
     - no caps list, an unread image, or no ICD gives ABSENT
     - ungated values ("0", COLOR16 "1", VSYNC "0") and ABSENT pass through unchanged
   - :758-762: run speed's value through ctl_preset_offered with an ICD that declares no caps, so the result is ABSENT and no warning is expected.
   - test_3dfxctl_panel.py:686: change the regex to `"0",\s*"force"`, and add a source assertion that preset_apply calls ctl_preset_offered.

5. **Docs and binary.** Update DEPLOY.md:132-134. Also fix the stale "There is deliberately no 'force it on' value ... the ICD has no such mode" comment above ctl_c_texcompress, and DEPLOY.md:62 and 101-111 ("nothing forces it on"). Rebuild the committed 3dfxctl.exe, since the panel tests check its strings.

If the lead would rather presets never turn Force on, the smallest acceptable alternative is "keep a stored force, delete anything else". Plain CTL_KEEP is wrong, because it would also keep "Off" under Maximum speed.

Prototype files:
- /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/fix/scripts/3dfx/3dfxctl/ctl_logic.h
- /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/fix/tests/native/test_3dfxctl_logic.c
- /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/fixw/scripts/3dfx/3dfxctl/3dfxctl.c

## [minor] test_3dfxctl_settings 'nothing forces it on' passes vacuously: its regex cannot see a three-member (gated) choice

- **Where:** `test_3dfxctl_settings.py:303` (panel) - **status: FIXED in panel 2.4.0** (every initialiser read and counted, all three choices pinned; mutation-checked: a changed, ungated or unreadable Force fails)
- **Defect:** The regex \{\s*"([^"]+)",\s*("[^"]*"|NULL)\s*\} matches only two-member initialisers. 2.3.0's { "Force ...", "force", CTL_CAP_ICD(...) } has three members, so findall still returns exactly the two old choices. The assertion under the comment 'the default deletes the value, Off writes "0", nothing forces it on' (line 300) therefore passes with a force choice in the table. r10 section 5.2 named this test as one to change deliberately for Force; it was not changed. It is blind to every gated choice of this row.
- **Scenario:** Running the test's regex over origin/master's ctl_logic.h returns [('Game decides (default)', 'NULL'), ('Off - full-quality textures', '"0"')] while the block contains '"force"'. Changing Force's value or cap to anything still passes.
- **Verifier's fix:** Edit tests/python/test_3dfxctl_settings.py lines 300-304. Replace the comment, the block slicing and the two-member findall with a pattern that reads two- and three-member initialisers, a count guard, and a pin of all three choices:

    # the choices: the default deletes the value, Off writes "0", and the one value
    # that forces it on, "force" (ICD 0.1.92+), is GATED: offered only where an ICD
    # declares RETROGL_CAP:RETROGL_TEXCOMPRESS=force (0.1.89-0.1.91 read it as an
    # unknown word). Two- and three-member initialisers are both read and every one
    # is counted, so a shape this pattern cannot read fails here instead of being
    # skipped (the 2.2.0 two-member pattern kept passing with Force in the table).
    block = LOGIC[LOGIC.index("static const ctl_choice ctl_c_texcompress[]"):]
    block = _strip_comments(block[:block.index("};")])
    entries = re.findall(r'\{\s*"([^"]+)",\s*("[^"]*"|NULL)\s*'
                         r'(?:,\s*CTL_CAP_ICD\(\s*"(\w+)"\s*,\s*"([^"]*)"\s*\)\s*)?\}', block)
    assert len(entries) == len(re.findall(r'\{\s*"', block)), "a choice the pattern cannot read"
    assert entries == [
        ("Game decides (default)", "NULL", "", ""),
        ("Off - full-quality textures", '"0"', "", ""),
        ("Force - every texture compressed (FXT1, fastest)", '"force"',
         "RETROGL_TEXCOMPRESS", "force")]

I ran this replacement in the scratchpad, using the module's own `_strip_comments`:
- **origin/master's table:** passes.
- **The five Force mutations:** fails on every one. They are: value and cap "forced"; cap naming RETROGL_DOT3; an extra gated "1"; Force replaced by "1"; Force ungated.
- **An initialiser shape the pattern cannot read** (a `CTL_CAP_GLIDE` entry): fails on the count guard.

Optional, same commit:
- Correct test_3dfxctl_logic.c's header comment at lines 35-36 ("no value forces it on") to describe the gated Force.
- Add r10 section 4.8's cross-check, e.g. `assert '"RETROGL_CAP:RETROGL_TEXCOMPRESS=force"' in _icd().get("fxcaps.h", "")`. It needs an ICD clone at 0.1.93 or later.

## [minor] No test links the panel's gated markers to the ICD's fxcaps.h, and the ICD marker test skips RETROGL_TEXCOMPRESS: a marker typo on either side hides a choice on every box with all tests green

- **Where:** `test_icd_doom3_source.py:125` (panel) - **status: FIXED in panel 2.4.0** as the file `fxcaps.h:21` cites, `tests/python/test_icd_caps_source.py` (test_icd_doom3_source.py left alone: the 0.1.94 branches edit that function too): every marker a word its parser reads, every gated panel value declared by the build that implements it, none a declared default, the pin byte-identical; both of the audit's mutations fail it
- **Defect:** The panel's gated choices are tested only against synthetic images and the self-rule cap == 'RETROGL_CAP:'+name+'='+value (test_3dfxctl_logic.c:822-835). No test checks that each one is declared in the fork's fxcaps.h, which r10 section 4.8 required. test_every_capability_marker_is_a_value_its_parser_knows does 'if var not in PARSERS: continue', so it never checks RETROGL_TEXCOMPRESS (including =force, the first gated value), COLOR16, EXT_SHADOW or FX_LOD_BIAS: 9 of 37 markers. fxcaps.h:21 cites tests/python/test_icd_caps_source.py, which does not exist in origin/master.
- **Scenario:** Two mutations against origin/master plus fork 975be02. (a) Panel STENCIL2S Off changed to value/cap 'off', a word fxdm_onoff reads but fxcaps.h does not declare: native 20/20 and the settings/panel/icd_doom3 python suites pass, while ctl_choice_state on the real r8 DLL gives NONE, so 'Off' is never offered on any box. (b) fxcaps.h 'RETROGL_CAP:RETROGL_TEXCOMPRESS=force' changed to '=frce': test_icd_doom3_source + test_icd_texcompress_source + test_3dfxctl_settings report 74 passed, yet Force would be hidden on every box.
- **Verifier's fix:** The fix is test-only; no ICD or panel code changes. Patch `tests/python/test_icd_doom3_source.py` as below. Checked in the scratch copy:
- On the real sources: 103 passed.
- Mutation (a): the new cross-check fails, naming `RETROGL_STENCIL2S=off`.
- Mutation (b): both checks fail ("'frce' is not a word fxtc_mode reads", and `TEXCOMPRESS=force` gated in the panel but not declared).
- A COLOR16 typo fails the parser check.

1) After `PARSERS = {...}` add:
```python
OTHER_PARSERS = {"RETROGL_TEXCOMPRESS": ("fxtexcomp.h", "fxtc_mode", r'fxtc_word\(e, "([^"]*)"\)'),
                 "RETROGL_EXT_SHADOW": ("fxstatetex.h", "fxst_shadow_switch", r'"([^"]*)"'),
                 "RETROGL_COLOR16": ("fxcolor16.h", "fxc16_switch", r"e\[0\] == '(.)'"),
                 "FX_LOD_BIAS": ("fxsetup.c", None, None)}
PANEL = ROOT / "scripts" / "3dfx" / "3dfxctl" / "ctl_logic.h"
```

2) In `test_every_capability_marker_is_a_value_its_parser_knows`, replace `if var not in PARSERS: continue` with:
```python
        if var in OTHER_PARSERS:
            hdr, fn, rx = OTHER_PARSERS[var]
            if rx is None:                       # FX_LOD_BIAS: atof() of any number
                assert val == "*" or re.fullmatch(r"-?\d+(\.\d+)?", val), m
                continue
            words = set(re.findall(rx, _func_body(_read(hdr), fn)))
            assert val in words, f"{m}: '{val}' is not a word {fn} ({hdr}) reads"
            continue
        assert var in PARSERS, f"{m}: no parser registered for {var} - its markers go unchecked"
```

3) Add the panel cross-check that r10 section 4.8 asked for:
```python
def test_every_gated_panel_choice_is_declared_by_the_icd():
    declared = {s for s in _strings(_read("fxcaps.h")) if s.startswith("RETROGL_CAP:")}
    logic = re.sub(r"/\*.*?\*/", "", PANEL.read_text(), flags=re.S)
    gated = {f"RETROGL_CAP:{v}={x}" for v, x in
             re.findall(r'CTL_CAP_ICD\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)', logic)}
    assert len(gated) >= 13, "the CTL_CAP_ICD pattern no longer matches ctl_logic.h"
    assert not gated - declared, f"gated in the panel, never declared in fxcaps.h (hidden on every box): {sorted(gated - declared)}"
```

Also fix the dangling citation at fork `fxcaps.h:21`: change `tests/python/test_icd_caps_source.py` to `tests/python/test_icd_doom3_source.py`. Alternatively, move these two tests into a new file with the cited name.

Optional, also asked for by r10 section 4.8: run a Python port of `ctl_caps_collect` over the committed `opengl32_retail_v0.1.93_r8.dll` and assert every gated cap is present. That checks the built image, not only the source.

## [minor] The caps: log line is silently cut at 1 KB, and the release build's log omits seven markers including every RETROGL_TNL_COMPACT one

- **Where:** `fxapi.c:934` (scope) - **status: OPEN**
- **Defect:** fxMesaCreateContext joins rgl_caps into char caps[1024] and leaves the loop when the next marker does not fit (lines 929-938). It then logs what it has with no sign of the cut. The 38 markers in fxcaps.h need 1,257 characters. fxcaps.h says the logged table is for the dashboard. Anyone judging an installed ICD from C:\retrogl.log is told 0.1.93 has no compaction switch, and every marker added later pushes another one off the end. The panel reads the DLL image and is unaffected.
- **Scenario:** Any context creation on 0.1.93 (d72360b1). In the hardware log perf_1215/doom3_093/shots/r8_bump_retrogl.log the line is 1,012 characters and ends at 'RETROGL_CAP:RETROGL_AA_LOD_BIAS=-0.5'. Missing: RETROGL_CAP:RETROGL_AA_LOD_BIAS=-1.0, =-1.5 and =*; RETROGL_DEFAULT:RETROGL_AA_LOD_BIAS=0; RETROGL_CAP:RETROGL_TNL_COMPACT=0 and =1; and RETROGL_DEFAULT:RETROGL_TNL_COMPACT=1.
- **Verifier's fix:** In `fxapi.c` `fxMesaCreateContext`, replace the fixed-buffer block (lines 927-942) with a buffer sized from the table. fxapi.c already uses plain `malloc`/`free` (line 358), and `rgl_log` has no length limit, so the table stays on one line however long it grows:

```c
 {
    int ci;
    size_t total = 1, used = 0;
    char *caps;
    for (ci = 0; rgl_caps[ci]; ci++)
       total += strlen(rgl_caps[ci]) + 1;
    caps = (char *) malloc(total);
    if (!caps) {
       rgl_log("caps: [not logged: no memory for the %d-entry table] (fxcaps.h)", ci);
    } else {
       caps[0] = '\0';
       for (ci = 0; rgl_caps[ci]; ci++) {
          size_t n = strlen(rgl_caps[ci]);
          if (used)
             caps[used++] = ' ';
          memcpy(caps + used, rgl_caps[ci], n + 1);
          used += n;
       }
       rgl_log("caps: %s", caps);
       free(caps);
    }
 }
```

Checked in a host harness against the real 975be02 table, clean under ASan/UBSan: it logs all 38 markers, 1,263 characters, ending in `RETROGL_DEFAULT:RETROGL_TNL_COMPACT=1`. The out-of-memory message carries no `RETROGL_CAP` or `RETROGL_DEFAULT:` text, so the panel will not collect it and `test_the_marker_prefixes_appear_in_no_other_literal` still passes. `test_the_caps_table_is_logged_at_context_creation` still finds `rgl_caps[ci]`.

**Regression test.** In `tests/python/test_icd_doom3_source.py`, locate the block in `fxMesaCreateContext`'s body that walks `rgl_caps[ci]` and ends at `rgl_log("caps: %s"`. Assert it declares no fixed `char caps[<number>]` and contains no `break`. The 0.1.93 `char caps[1024]` plus `break` logged 31 of 38 markers without saying so.

**Hardware check for the lead (next ICD round):** every `caps:` line in `C:\retrogl.log` should be 1,263 characters for the 0.1.93 table, longer with the 0.1.94 markers, and end with the table's last marker.

## [minor] Vertex-mode DOT3 re-downloads the same flat palette for every incoherent draw

- **Where:** `fxsetup.c:714` (scope) - **status: OPEN**
- **Defect:** An incoherent draw is one whose mean light vector is shorter than 1/2 (curved, skinned models). For these, fxd3_build_palette_ratio(coherent=0) writes 0x80808080 to all 256 entries, whatever the light texel or the source palette (fxdoom3.h:381-382). The cache key is still the mean texel's RGB (fxsetup.c:662) plus the source-table pointer (714-716). So consecutive incoherent draws whose mean texel or normal-map table differ rebuild and download a table the hardware already holds (grTexDownloadTableExt: 32 register packets, ~1.2 KB of FIFO). This per-draw work only needs to happen when the table changes: an incoherent draw needs a download only when the hardware does not already hold the flat table. Separately, fxdrv.h's d3palSerial is written in fxDDTexPalette and never read.
- **Scenario:** RETROGL_DOT3=vertex (the default) with image_useNormalCompression 1. The player's hands and weapon, and skinned monsters, produce several incoherent DOT3 draws per light per frame, each with a different mean texel, so each one downloads the same all-128 palette. r8's totals (791,378 downloads for 795,299 paletted DOT3 draws, shots/r8_bump_retrogl.log) do not separate incoherent draws, so the size of the waste is unmeasured.
- **Verifier's fix:** This is a pure optimisation and it is exact: the table bytes are identical, so no switch is needed.

1. fxdoom3.h: move FXD3_KEY_VALID (now in fxdrv.h) and FXD3_KEY_COHERENT (now in fxsetup.c) into this header, and add one pure decision:

static __inline int
fxd3_pal_serves(int vertex_mode, int in_hw, unsigned int held_key, const void *held_src,
                unsigned int key, const void *src)
{
   if (!in_hw || !(held_key & FXD3_KEY_VALID))
      return 0;
   if (vertex_mode && !(key & FXD3_KEY_COHERENT))  /* the flat table reads neither the texel nor the source */
      return !(held_key & FXD3_KEY_COHERENT);
   return held_src == src && held_key == (key | FXD3_KEY_VALID);
}

2. fxsetup.c, fxd3PaletteForDraw: replace the test at :714-716 with
if (fxd3_pal_serves(fxd3_mode_cur == FXD3_VERTEX, fxMesa->d3palInHw, fxMesa->d3palKey, fxMesa->d3palSrc, key, src)) { if (!(key & FXD3_KEY_COHERENT) && fxd3_mode_cur == FXD3_VERTEX) fxd3_flatkept++; return; }
Use the same helper for the test at fxd3_palette_for_setup :554-555. DOOM 3 does not need that second change, because its shared palette keeps src constant; it keeps the two call sites consistent for per-texture palettes.

3. Add the fxd3_flatkept counter as a clause in the "doom3 totals" line in fxapi.c. That gives the measurement the claim says is missing.

4. Delete d3palSerial: the fxdrv.h:570-571 comment fragment, the field at :581, and the increment at fxddtex.c:644.

The smallest equivalent change is one condition at :714: when in vertex mode and the key is incoherent, accept any held key whose COHERENT bit is clear. d3palInHw implies VALID, because fxd3_download sets both together.

Tests:
- Native: extend the_vertex_mode_splits_n_dot_l_into_a_vertex_term_and_a_bump_ratio so the incoherent table is memcmp-equal for two different (source table, texel) pairs. Add a fxd3_pal_serves test:
  - a held flat table serves an incoherent key with another texel and another source;
  - it does not serve a coherent key;
  - a held coherent table does not serve an incoherent key;
  - draw mode (vertex_mode=0) still requires the same texel and source;
  - nothing serves when the table is not in hardware.
- Python source test: both call sites use the helper, and the totals line carries the counter.

Hardware check for the lead on .124: the r8 bump-on run (timedemo demo1 usecache, image_useNormalCompression 1, default switches).
- 'palette download(s)' should fall by exactly the new flat-kept count.
- The three shots should match r8_bump_640x480_{0,1,2}.png pixel for pixel (compare_shots.py).
- fps should be unchanged or slightly up; the expected gain is under 1%.

## [minor] Dropped DOT3/cube draws still pay compaction, array binding and texture residency, though the panel says skip happens 'before any CPU work'

- **Where:** `fxtris.c:1477` (scope) - **status: OPEN**
- **Defect:** The FXD3S_SKIP drop is the last step in fxRunPipeline, after almost everything a draw pays before T&L. glDrawElements first runs tnl_compact_drawelements (a min/max pass, a stamp pass, then rebase or gather copies) and then _tnl_draw_range_elements -> _tnl_vb_bind_arrays (tnl/t_array_api.c). Inside fxRunPipeline, fxSetupFXUnits runs at fxtris.c:1442-1443, before the SKIP return at :1477. A bump-map bind sets FX_NEW_TEXTURING (fxddtex.c:264), so the dropped draw's normal map still goes through fxSetupSingleTMU_NoLock: fxTMMoveInTM_NoLock downloads it if it is not resident (fxsetup.c:1222-1233), and ti->lastTimeUsed (fxsetup.c:1205) stamps it as used now. The eviction scan (fxtexman.c:339) ranks textures by that stamp, so it evicts textures that are drawn instead. With RETROGL_TNL_COMPACT=0, a dropped draw pays the whole per-index immediate-mode loopback before its flush is discarded. The panel's DOT3 row says 'Skip drops the bump pass before any CPU work: fastest' (scripts/3dfx/3dfxctl/ctl_logic.h:476), and the cube row says 'costs no CPU time' (:482). The cost is unmeasured. Fix direction: decide SKIP where the draw is dispatched, before compaction or loopback, and return before fxSetupFXUnits so the texture state stays pending. Then correct both row texts.
- **Scenario:** RETROGL_DOT3=skip (the panel's 'fastest' choice), DOOM 3 1.3 timedemo demo1 on .124. The ICD's own totals for the skip run (evidence perf_1215/doom3_093/shots/r5_skip_retrogl.log) show 917,476 DOT3 draws dropped. Its compaction totals are 1,734,697 range / 622,855 rebased / 1,183,984 gathered / 206,408,700 indices. The bump-ON run (shots/r5_bump_retrogl.log) shows 1,735,805 / 622,858 / 1,184,237 / 206,494,749, essentially the same. So every dropped bump draw (26% of the 3,541,536 glDrawElements calls) was scanned, stamped and rebased or gathered, had its arrays bound and its normal map made resident, and was then thrown away.
- **Verifier's fix:** 1. In fxRunPipeline (fxtris.c), move the `if (fxMesa->d3state == FXD3S_SKIP && !fxMesa->fallback) { count; return; }` block so it comes right after `if (new_gl_state & _FX_NEW_IS_IN_HARDWARE) fxCheckIsInHardware(ctx);` and before `if (fxMesa->new_state) fxSetupFXUnits(ctx);`.
   - Return without running `fxMesa->new_gl_state = 0`, and leave fxMesa->new_state alone. Those bits must stay pending so the next drawn primitive re-runs the classification, fxSetupFXUnits, fxDDChooseRenderState, fxChooseVertexState and the s/t scale update. Clearing new_gl_state on the skip path would lose that work.
   - The other paths that talk to Glide outside the pipeline already handle pending new_state (fxDDClear at fxdd.c:177, and the bitmap/pixel paths call fxSetupFXUnits).
   - With this change, a dropped draw no longer downloads its normal map or sends texture, combine and blend state to Glide.
   - Update test_a_dropped_draw_never_reaches_tnl to check the order fxCheckIsInHardware < FXD3S_SKIP < fxSetupFXUnits < `new_gl_state = 0` < _tnl_run_pipeline.
   - Test on .124: RETROGL_DOT3=skip, DOOM 3 demo1 at 640x480, A/B against 0.1.93 in the same boot. Expect fps the same or slightly higher, the same captures, the same doom3 totals, and fewer texture uploads (stats.reqTexUpload) if you count them.
2. Correct the panel rows at ctl_logic.h:476 and :482. Replace "before any CPU work" and "costs no CPU time" with "before it is transformed or drawn". The index scan, compaction and array binding still run, and with RETROGL_TNL_COMPACT=0 so does the per-index loopback.
3. Optional, only if an A/B shows it is worth it: drop the draw at dispatch time.
   - Add a driver predicate (a function pointer set next to tnl_compact_mode). Call it in _tnl_DrawElements, _tnl_DrawRangeElements and _tnl_DrawArrays right after `_mesa_validate_*`, before `_ac_import_elements`, tnl_compact_drawelements and fallback_drawelements.
   - It runs fxCheckIsInHardware when _FX_NEW_IS_IN_HARDWARE is pending (without clearing new_gl_state) and returns `d3state == FXD3S_SKIP && !fallback`.
   - Only with this in place can the panel say "before any driver work".

## [minor] _mesa_realloc frees the old block on failure, and the new scratch buffers keep the freed pointer and their old size

- **Where:** `t_array_api.c:433` (scope) - **status: OPEN**
- **Defect:** This Mesa's _mesa_realloc (main/imports.c:198-207) mallocs the new block and frees oldBuffer even when that malloc returned NULL. Five callers return or skip on NULL but keep the old pointer and the old recorded size: tnlc_grow (433), tnlc_grow_map (452, 456), the gather's data[k] (565) and fxd3PaletteForDraw's per-vertex colour array (fxsetup.c:671). The next draw whose need fits the old size passes the size check and reads or writes freed memory. tnlc_grow_map also reallocs stamp before map, so stamp can grow while map fails, leaving map dangling with mapsize unchanged.
- **Scenario:** tnlc.eltsize is 150,000 from an earlier draw. In a fragmented 2 GB address space, a 400,000-index draw's tnlc_grow fails: that draw falls back to the old path, and tnlc.elts now points at freed memory. The next 1,000-index draw passes `*size >= need`, and its rebase loop writes 1,000 GLuints into the freed block. The result is heap corruption and a later crash in an unrelated allocation. fxd3_col_data has the same pattern: a DOT3 draw larger than the array whose realloc fails, then a smaller DOT3 draw writes count x 16 bytes into the freed array. This needs an out-of-memory condition, but the effect is silent heap corruption rather than a skipped draw.
- **Verifier's fix:** Give these five call sites C realloc's contract, so a failed grow leaves the old block and size valid. The callers' existing logic is then correct as written. Leave Mesa core's `_mesa_realloc` as it is: its other callers do `p = _mesa_realloc(p, ...)` and rely on it freeing.

1. In src/mesa/tnl/t_array_api.c, add above tnlc_grow:

```c
/* _mesa_realloc (main/imports.c) frees the old block even when its malloc
 * fails; these scratch buffers keep their pointer and size on a failed grow,
 * so they need realloc's contract: on failure the old block stays valid */
static void *
tnlc_realloc(void *old, size_t oldsize, size_t newsize)
{
   void *p = _mesa_malloc(newsize);
   if (!p)
      return NULL;
   if (old && oldsize)
      _mesa_memcpy(p, old, oldsize < newsize ? oldsize : newsize);
   _mesa_free(old);
   return p;
}
```

Then replace `_mesa_realloc(` with `tnlc_realloc(` at lines 433, 452, 456 and 565. If `map`'s allocation fails after `stamp`'s succeeded, `stamp` simply has more room than `mapsize` says, which is harmless. The next grow copies only `mapsize` entries and zeroes the rest.

2. In src/mesa/drivers/glide/fxsetup.c fxd3PaletteForDraw (lines 674-677), replace the `if (q) { ... }` block with:

```c
fxd3_col_data = q;               /* _mesa_realloc freed the old block even on failure */
fxd3_col_size = q ? want : 0;
```

The existing guard `if (fxd3_col_data && count <= fxd3_col_size)` then skips the per-vertex term for that draw, and the next DOT3 draw allocates from NULL. A static copy of the helper above works here too.

Regression tests:
- A native test of the helper with an injected malloc failure. It should assert that the old buffer is still readable and writable with its size unchanged, and that a retried grow copies the old contents. Also assert the old behaviour: `_mesa_realloc`'s free-on-failure.
- A Python source test that t_array_api.c's tnlc_* functions and fxd3PaletteForDraw contain no bare `_mesa_realloc(` call.

Alternative, wider fix: change `_mesa_realloc` in imports.c to return NULL without freeing. That also fixes the same upstream bug in `_mesa_buffer_data`, and the other core callers would only leak on out-of-memory. But it changes Mesa core's semantics, so the targeted fix above is the minimal one.

## [minor] The 32-bit index and range sums in the tnl compact totals wrap within about an hour of DOOM 3

- **Where:** `t_array_api.c:530` (scope) - **status: OPEN**
- **Defect:** tnl_compact_idx, tnl_compact_uniq and tnl_compact_range are unsigned long, which is 32 bits on Win32 (line 383). Every compacted draw adds its index count, unique count and range to them (530-532). The totals line written at context destruction (fxapi.c) prints them with no overflow check, so a long session reports wrapped values as if they were real.
- **Scenario:** One DOOM 3 demo1 run (2,148 frames) adds 206,408,700 indices and 158,412,748 range vertices (shots/r5_skip_retrogl.log). That is ~1.28 M indices per second at 13 fps, so the index sum wraps after about 56 minutes of play and the range sum after about 73. The 'tnl compact totals' line written at exit is then wrong, with nothing in it saying so.
- **Verifier's fix:** Make the three sums 64-bit and print them without a 64-bit printf modifier. Change both declarations in the same commit, because the compiler cannot catch a mismatch here: the extern is block-scope in another translation unit and `rgl_log` has no format attribute.

1. In `src/mesa/tnl/t_array_api.c:383`, change the declaration to:
   `unsigned long long tnl_compact_idx, tnl_compact_uniq, tnl_compact_range;`
2. In `src/mesa/drivers/glide/fxapi.c:1326`, split the extern into two lines:
   `extern unsigned long tnl_compact_n[5];`
   `extern unsigned long long tnl_compact_idx, tnl_compact_uniq, tnl_compact_range;`
3. In the same totals line, print the three sums as `"compacted draws: %.0f indices, %.0f unique vertices, %.0f in their index ranges"` and pass `(double) tnl_compact_idx, (double) tnl_compact_uniq, (double) tnl_compact_range`.

Why `%.0f`: the ICD calls msvcrt's `vfprintf` (no `__USE_MINGW_ANSI_STDIO`, no `-std`), and XP's msvcrt.dll does not reliably support `%llu`. The file already avoids 64-bit modifiers: its FX_PROFILE line casts its `unsigned long long` cycle sums to `unsigned long`. A double prints these integers exactly up to 2^53, which is centuries at DOOM 3's rate. `%I64u` would also work on msvcrt.

I checked the fix on scratch copies (shared clones untouched): both files compile with the ICD's flags (i686-w64-mingw32-gcc 13, `-march=pentium3 -mfpmath=sse -ffast-math`). The patched `fxapi.c` shows the same three warnings as the unpatched file. There are no new undefined symbols, so no libgcc import. The cost per compacted draw is one extra `adc` per sum.

Regression test: extend `tests/python/test_icd_doom3_source.py` to assert that `t_array_api.c` declares the three sums `unsigned long long`, that `fxapi.c`'s extern uses the same type, and that the totals format prints them through `%.0f` with `(double)` casts, never `%lu`.

Optional, same three lines: move the adds so they run after the GATHER branch's last `return GL_FALSE` (into the REBASE branch and just before `tnl_compact_n[2]++`). Then "compacted draws" counts only draws that were actually compacted.

## [minor] Compaction gathers draws that Mesa's range path drew more cheaply, and cuts GL_TRIANGLES at 3000 indices, re-transforming shared vertices

- **Where:** `t_array_api.c:555` (scope) - **status: OPEN**
- **Defect:** tnl_compact_drawelements leaves Mesa's own range path whenever under 80% of [0,maxv] is referenced (line 515: maxv+1 <= uniq*1.25). REBASE needs the same 1.25 density (535), so everything else is GATHERed. A GL_TRIANGLES gather is always cut into 3000-index chunks (555: step = (lim/3)*3), even when all its unique vertices fit one vertex buffer; every other mode is gathered in one chunk. A vertex shared by two chunks is copied and transformed once per chunk, and each chunk is a full pipeline run. The gather copies each vertex with one out-of-line _mesa_memcpy call per enabled array (598-599); in the release DLL d72360b1 the loop calls __mesa_memcpy at 0x63413937, a rep-movs routine. Research r07 T1 priced the gather at 20-40 cycles per vertex against ~90 for T&L (its worked example), so 1.25 sits near r07's own break-even of ~1.3. A per-array call per vertex costs several times that, which moves the break-even toward ~2. Result: draws that 0.1.92 drew on the range path (maxv < 3000 and maxv < count) at densities between 1.25 and ~2 can now cost more CPU, and triangle orders that are not spatially coherent multiply the transforms. Compaction is on in every process. The panel row promises 'the vertices it uses are transformed once each: less CPU work' (ctl_logic.h:506). Fix direction: gather GL_TRIANGLES in one chunk when uniq <= lim; prefer the range path or rebase when range <= lim unless range is above ~2x uniq; copy float attributes inline.
- **Scenario:** Measured by running the TRUE 0.1.93 tnl_compact_drawelements, extracted verbatim from 975be02, in a host harness with 3 enabled arrays (vertex 3f, texcoord0 2f, texcoord1 3f). Case 1: a GL_TRIANGLES draw of a 52x50-vertex surface with its first 40 columns lit (11,466 indices, 2,000 unique, max index 2,587). 0.1.92 takes Mesa's range path: 1 pipeline run, 2,588 vertices transformed. 0.1.93 gathers: 4 runs, 2,123 vertices transformed plus 6,369 _mesa_memcpy calls. Case 2: the same draw with its triangles in a different (shuffled) order. 0.1.93 makes 4 runs and transforms 6,373 vertices (2.46x 0.1.92) plus 19,119 _mesa_memcpy calls. Case 3: a 40x25 surface, 75% lit. 0.1.92: 990 transforms, 1 run. 0.1.93: 781 transforms, 2,343 copies, 2 runs. The picture is the same and the CPU work is higher. Only DOOM 3 and Quake were measured (neutral), and Quake II/III never reach this path.
- **Verifier's fix:** In `tnl_compact_drawelements` (fork retro3dfx-gl, `src/mesa/tnl/t_array_api.c`):

1. **One chunk when the unique vertices fit** (line 555): `const GLuint step = (mode == GL_TRIANGLES && uniq > lim) ? (lim / 3) * 3 : (GLuint) count;`
   - `src` and `data` are already sized `lim`, and `elts` is sized `count`.
   - The vertex data is identical. The only change: a DOT3 draw over 3000 indices now gets one palette per draw instead of one per chunk.

2. **Copy without a call** (lines 598-599): `switch (esz) { case 4: case 8: case 12: case 16: for (j = 0; j < nv; j++) __builtin_memcpy(dst + j*N, base + (GLsizeiptr) tnlc.src[j]*sb, N); break; default: keep _mesa_memcpy; }`
   - With the shipping flags, i686-w64-mingw32-gcc emits three mov pairs per 12-byte vertex instead of a call into a `rep movsl` routine.
   - Byte-exact in the host harness, including a 4ub colour array and VBO offsets.
   - With 1 and 2, the cost model has the DOOM 3 model draws faster than 0.1.92 on average for every pass.

3. **For the rest of the band** (dense full patches just over 1.25 with about 5.6 indices per vertex, the auditor's cases 1 and 3), the remap pass alone outweighs the transforms saved. Replace the density tests at lines 515 and 535 with a cost test: keep Mesa's path (or rebase) unless `saved*16 > count + na*uniq`, where `saved` is `maxv+1-uniq` (or `range-uniq`) and `na` is the number of enabled arrays. Calibrate the 16 on .124.
   - Before this reroutes any draw, make `fxd3PaletteForDraw` sample the draw's own indices (`VB->Elts` over `Primitive[0].count`) instead of `[0, VB->Count)`. Otherwise the route changes the bump picture.

Tests:
- Put the route and step decisions in a pure header with a native test: case 1 goes to Mesa's own path; a sparse shadow draw gathers in one chunk; `uniq > 3000` gives 3000-index chunks.
- Python source test: no `_mesa_memcpy` call in the per-vertex loop, and `uniq > lim` in the step.

## [minor] Compaction takes small glDrawElements off the immediate path, so draws that shared one vertex buffer each cost a pipeline run

- **Where:** `t_array_api.c:650` (scope) - **status: OPEN**
- **Defect:** 0.1.92 sent an unlocked glDrawElements whose max index is >= its index count to fallback_drawelements. Its Begin/End pairs accumulate in the immediate store, which flushes only at TNL_MAX_PRIM = 16 primitives (tnl/t_context.h:241), when the buffer fills, or on a state change; DrawElements validation does not flush (api_validate.c). So a run of small draws into one array with no state change between them shared a pipeline run. Mesa keeps this on purpose for glDrawArrays (lines 133-150: under 10/30 vertices, 'attempt to share a vb'). The compaction is called at 650 for every count > 0: it rebases or gathers even a 6-index draw and draws it through its own _tnl_draw_range_elements call (FLUSH_CURRENT, _tnl_vb_bind_arrays, every pipeline stage, render start/finish). Research r07's profile puts that per-run overhead at about 0.9 us (pipeline/array binding 1.6 ms plus render dispatch 0.6 ms a frame over ~2,500 runs). The loopback it removes costs 80-120 cycles per index. DOOM 3 re-specifies glVertexPointer before every draw, so it never shared a buffer and the neutral DOOM 3/Quake rounds could not show this. Fix direction: apply a small-count floor like DrawArrays' before compacting.
- **Scenario:** A title keeps one large client vertex array (sprites, glyphs or particles), sets its pointers once, leaves the arrays unlocked, and issues 1,000 glDrawElements(GL_TRIANGLES, 6) calls a frame at indices >= 4000 with no state change between them. 0.1.92: per-index loopback, ~63 pipeline runs, 6,000 vertices transformed. 0.1.93 (true code in the host harness): every call is REBASEd, giving 1,000 pipeline runs and 4,000 vertices. By r07's unit costs that is about +0.85 ms of per-run overhead against ~0.3-0.4 ms of loopback and duplicate transforms saved; this is an estimate. No fleet title is known to do this, and none other than DOOM 3/Quake was measured.
- **Verifier's fix:** DO NOT apply the auditor's floor ("a small-count floor like DrawArrays'"). I measured it with the 10/30 thresholds. It fixes the claimed case (106-109 ns), but tiny draws with a glBindTexture or glVertexPointer between them go back to 0.1.92's worst case: 357-361 and 329-330 ns against 0.1.93's 192 and 166 ns, about 2x slower. Every such draw again pays a flush, an immediate-layout rebuild and the per-index loopback.

MINIMAL CORRECT FIX (tested in a scratch copy of t_array_api.c)
Let a tiny draw join the immediate store only while that store is live. In tnl_compact_drawelements, right after the guard at lines 485-487:

  if ((GLuint) count <= 8) {                 /* one quad or two triangles */
     if (ctx->Driver.NeedFlush & FLUSH_STORED_VERTICES) {
        /* the store is live: take 0.1.92's path and join its pipeline run */
        tnlc.probing = GL_FALSE; tnlc.backoff = 0;
        return GL_FALSE;
     }
     if (tnlc.probing) {                     /* a state change flushed our probe */
        tnlc.probing = GL_FALSE; tnlc.backoff = 256;
     }
     else if (tnlc.backoff == 0) {           /* probe once to start a store */
        tnlc.probing = GL_TRUE;
        return GL_FALSE;
     }
     else
        tnlc.backoff--;
  }

Why the flag works: FLUSH_STORED_VERTICES is set by the first immediate vertex (t_vtx_api.c:355). Only _tnl_FlushVertices clears it (t_vtx_api.c:877), and that runs on any state change. So the flag means exactly "nothing has flushed the store since the last loopback".

Returning GL_FALSE goes to 0.1.92's code: the loopback, or Mesa's range path when max < count. Ordering stays as in 0.1.92, because FLUSH_UPDATE_CURRENT stays set while the layout is live, so the next array draw flushes the store first.

Measured on the host (ns per draw, 0.1.92 / 0.1.93 / this fix):
| scenario | 0.1.92 | 0.1.93 | fix |
|---|---|---|---|
| claimed case | 108 | 135 | 106-107 |
| glColor between draws | 81 | 198 | 80-81 |
| glBindTexture between draws | 353 | 192 | 199-201 |
| glVertexPointer between draws | 328 | 166 | 172 |
| 2-quad draws | 207-213 | 166-183 | 169-173 |

- In the glBindTexture and glVertexPointer rows the fix is within link-layout noise of 0.1.93; the same gap shows on 12-index draws, which the fix never touches.
- In the 2-quad row the fix takes the same path as 0.1.93, so it matches 0.1.93.
- Pixels were identical in every case.

Per the project rules:
- Put the decision in a pure header with a native test that covers live/probe/back-off and the 8-index cap.
- Keep it under RETROGL_TNL_COMPACT (0 still means 0.1.92), add a shared-draw counter to fxapi.c's "tnl compact totals" line, and add a Python source test for the call site.
- The 8-index cap is the host crossover (between 6 and 12 indices); confirm it on .124.
- No fleet title sends this pattern, so testing needs a synthetic GL exe on .124: 1,000 single-quad glDrawElements a frame from one unlocked array, run as is, with glColor between draws, and with glBindTexture between draws. Compare RETROGL_TNL_COMPACT=0, 0.1.93 and the fix.

OPTIONAL
Bind a REBASE from minv with _tnl_vb_bind_arrays(ctx, minv, minv + range) instead of patching and restoring every client array. That saved about 10 ns per draw on the host, but it does not fix the glColor case.

## [minor] FX_LOD_BIAS=0 does not win over RETROGL_AA_LOD_BIAS, but the log and the panel say it does

- **Where:** `fxapi.c:924` (semantics) - **status: OPEN**
- **Defect:** fxForcedLodBias (fxsetup.c:735) lets FX_LOD_BIAS win only when its value is non-zero. An explicit '0' falls through to the AA bias. The context-creation log line says 'FX_LOD_BIAS is set and wins' whenever getenv("FX_LOD_BIAS") is non-NULL. The panel's AA row says 'Texture sharpness above (FX_LOD_BIAS), when set, wins', and its LOD row offers 'Neutral - 0', which writes FX_LOD_BIAS=0.
- **Scenario:** Panel: Texture sharpness = 'Neutral - 0' (FX_LOD_BIAS=0) and Texture sharpness under AA = 'Automatic'. Under 2x/4x/8x AA the ICD forces -0.5 at every texture setup, while C:\retrogl.log reports that FX_LOD_BIAS wins and no AA bias applies.
- **Verifier's fix:** Keep the behaviour: FX_LOD_BIAS=0 stays the same as unset. Make the log report the decision fxForcedLodBias actually takes, and correct the wording.

1. fxapi.c:921-926. Replace the rgl_log("aa lod bias: ...") call with:

 {
    /* FX_LOD_BIAS on its own (fxForcedLodBias with no context): unset, "0" or a
     * value atof reads as 0 is no bias of its own (since 0.1.86) and does not
     * win - the AA bias still applies */
    float own_lb = fxForcedLodBias(NULL);
    rgl_log("aa lod bias: RETROGL_AA_LOD_BIAS=%g%s - this context renders %d sample(s): %s%s",
            (double) fxaalb_cur, fxaalb_known ? "" : " [unknown value: none applies]",
            (int) fxMesa->fsaa,
            own_lb != 0.0f ? "a non-zero FX_LOD_BIAS is set and wins"
            : (fxMesa->fsaa > 1 && fxaalb_cur != 0.0f) ? "forced at every texture setup"
            : "no bias forced",
            (own_lb == 0.0f && getenv("FX_LOD_BIAS"))
               ? " (FX_LOD_BIAS is set but reads 0 = the same as unset: it does not win)" : "");
 }

fxForcedLodBias(NULL) returns the FX_LOD_BIAS value when it is non-zero, else 0. It is already declared in fxdrv.h:936, which fxapi.c includes. I compiled this in the off-box harness: every case logs the decision fxForcedLodBias returns.

2. Wording:
- fxsetup.c:721: "FX_LOD_BIAS when set" becomes "FX_LOD_BIAS when non-zero (unset, 0 or unparsable = none of its own)".
- fxdoom3.h:252: "(an explicit FX_LOD_BIAS wins;" becomes "(a non-zero FX_LOD_BIAS wins - 0 is the same as unset;". Copy the change into tests/native/fxdoom3_pin.h byte for byte, because test_icd_doom3_source.py compares them.
- CHANGELOG 0.1.93: "`FX_LOD_BIAS`, when set, still wins" becomes "a non-zero `FX_LOD_BIAS` still wins (`0` is the same as unset)".

3. Panel row for the lead (ctl_logic.h:500, CTL_ID_GL_AALODBIAS help). Replace "Texture sharpness above (FX_LOD_BIAS), when set, wins." with "Texture sharpness above wins when it is set to a bias (Sharp, Sharper or Softer); None and Neutral - 0 leave this row in charge."

4. Test: a python source check (test_icd_doom3_source.py or test_icd_lodbias_default.py) that the "aa lod bias:" log's "wins" branch is decided by fxForcedLodBias(NULL), and that no `getenv("FX_LOD_BIAS") ?` decides it. The old code fails this check.
- Optional, stronger: move the precedence into a pure fxdoom3.h helper, e.g. fxlb_forced(own, fsaa, aalb, &src), used by both fxForcedLodBias and the log. Test it natively:
  - own=0, fsaa=4, aalb=-0.5 gives -0.5 from the AA bias
  - own=-1 gives -1 from FX_LOD_BIAS
  - own=0, fsaa=1 gives 0 with no source

5. Lead check on .124 (log only, nothing renders differently):
- Set FX_LOD_BIAS=0, RETROGL_AA_LOD_BIAS=auto, SSTH3_SLI_AA_CONFIGURATION=7, and start any GL title.
- C:\retrogl.log must read "... renders 4 sample(s): forced at every texture setup (FX_LOD_BIAS is set but reads 0 ...)".
- With FX_LOD_BIAS=-1.0 it must read "a non-zero FX_LOD_BIAS is set and wins".

Do not make an explicit 0 win instead. Anyone whose environment still holds FX_LOD_BIAS=0 from an older panel ("Neutral - exactly what the game asks") would silently lose the "Automatic" AA bias they chose. It would also make the Texture sharpness label "(the same as the default)" untrue under AA, and change behaviour that r10 V6 confirmed.

## [minor] Vertex-mode DOT3 is right only with unit 0 MODULATE, a white primary colour and RGB writes off; the classifier checks none of these

- **Where:** `fxdd.c:2127` (semantics) - **status: OPEN**
- **Defect:** RETROGL_DOT3=vertex replaces VB->ColorPtr[0] with white RGB and the per-vertex term in alpha (fxsetup.c:705). The palette holds ratio/2 and only the alpha combine is doubled (fxsetup.h:671-672). The result equals DOT3 only when unit 0's env multiplies ITALPHA in (MODULATE), the application's primary colour is white (it is discarded), and colour writes are masked. fxd3_classify (fxdd.c:2127-2131) checks unit 1's combine and unit 0's target only. It does not check unit 0's EnvMode or the colour mask. 'draw' mode handles REPLACE and the RGB channels correctly.
- **Scenario:** Under RETROGL_EMULATE=all, or in a DOOM 3 mod, a DOOM 3-shaped DOT3_RGBA draw with unit 0 in GL_REPLACE writes alpha = ratio (no N.L at all). With glColorMask(1,1,1,1) it writes RGB = ratio/2, i.e. 0.5 grey for a flat normal, instead of the dot product. A non-white primary colour on unit 0 (MODULATE) is dropped.
- **Verifier's fix:** Minimal fix: drop what the emulation cannot draw correctly. In fxdd.c fxd3_classify, inside the DOOM 3 branch, add this right after the `if (fxd3_mode_cur == FXD3_SKIP)` block (before the paletted test, so it guards both FXD3S_DOT3 and FXD3S_DOT3V):

      if (!(u0->EnvMode == GL_MODULATE
            || (fxd3_mode_cur == FXD3_DRAW && u0->EnvMode == GL_REPLACE))
          || ctx->Light.Enabled
          || (fxd3_mode_cur == FXD3_VERTEX
              && (ctx->Color.ColorMask[RCOMP] || ctx->Color.ColorMask[GCOMP]
                  || ctx->Color.ColorMask[BCOMP]))) {
         *why = 4;   /* a DOT3 state the emulation does not reproduce */
         return FXD3S_SKIP;
      }

Supporting changes:
- fxtris.c fxRunPipeline: count why 4 in a new counter, fxd3_unserved, next to the why 1 and why 2 counters.
- fxapi.c: add that counter to the 'doom3 totals' line.
- fxdrv.h: document d3why 4.

Why this is safe:
- All inputs are in _FX_NEW_IS_IN_HARDWARE (_NEW_TEXTURE, _NEW_COLOR, _NEW_LIGHT), so the gate is re-checked whenever any of them changes.
- DOOM 3 passes it on every bump draw, so DOOM 3's picture does not change.
- Hardware check on .124: DOOM 3 with image_useNormalCompression 1 and the default RETROGL_DOT3=vertex should report the same DOT3 draw count as r8 and fxd3_unserved 0.

The primary colour from glColor or a colour array cannot be gated here. Doing so would mean adding _NEW_CURRENT_ATTRIB and _NEW_ARRAY to the re-check mask, and DOOM 3 makes about 2,000 glColor calls a frame. If wanted, count it per draw in fxd3PaletteForDraw from the incoming VB->ColorPtr[0] before it is replaced (a stride of 0 means a single value).

Optional, if you would rather draw these states correctly than drop them:
- RGB writes: put the per-vertex term in the iterated RGB too (fxsetup.c:696) and set colorComb.Shift = 1 next to fxsetup.h:672. RGB then becomes term x ratio, equal to alpha.
- REPLACE: program the MODULATE combine for the emulated unit 0, since GL's PREVIOUS.rgb is the texture in both cases.

Tests:
- Add a pure helper to fxdoom3.h, e.g. fxd3_state_served(mode, env, rgb_writes, lighting), so a native test can cover it:
  - DOOM 3's state is served in both modes;
  - vertex mode with REPLACE, vertex mode with RGB writes, and lighting are not served;
  - draw mode with REPLACE or RGB writes is served.
- In tests/python/test_icd_doom3_source.py, assert that fxd3_classify applies the check before both `return FXD3S_DOT3` and `return FXD3S_DOT3V`, reading u0->EnvMode, ColorMask[RCOMP/GCOMP/BCOMP] and ctx->Light.Enabled.

## [minor] NULL dereference in fx_check_IsInHardware for a DOT3 cube unit with no level-0 image

- **Where:** `fxdd.c:2300` (semantics) - **status: OPEN**
- **Defect:** Before 0.1.93 a cube on unit 1 returned FX_FALLBACK_TEXTURE_MAP before this line. Now DOT3 and DOT3V states continue to 'ctx->Texture.Unit[1]._Current->Image[0][0]->Border'. For a cube whose level 0 was never specified (GL_TEXTURE_BASE_LEVEL >= 1), Image[0][0] is NULL. Mesa core skips its own Image[0][0] read for COMBINE units, which the DOT3 unit is, so this line is the one that runs.
- **Scenario:** A cube with GL_TEXTURE_BASE_LEVEL 1 and faces specified only at levels 1 and up, used as unit 1 in the DOOM 3 DOT3 shape (RETROGL_EMULATE=all or a mod). The next state validation reads a NULL image and crashes.
- **Verifier's fix:** Minimal fix at fxdd.c:2300: read the base-level image instead of level 0. That is the one image Mesa's completeness test guaranteed non-NULL before it set _ReallyEnabled (texobj.c:298):

	 if (ctx->Texture.Unit[1]._Current->Image[0][ctx->Texture.Unit[1]._Current->BaseLevel]->Border > 0)
	    return FX_FALLBACK_TEXTURE_BORDER;

When BaseLevel is 0 (every DOOM 3 draw) the result is the same as today, and a cube with a border still goes to the software path. Doing the same at line 2292 for unit 0 is optional; that line is pre-existing 2D code, and fxsetup.c:759 still reads Image[0][0] for 2D textures anyway.

Alternative with the same effect: skip unit 1's border test when d3state is FXD3S_DOT3 or FXD3S_DOT3V, mirroring line 2278, because the consumed cube never reaches the card.

Regression test: in tests/python/test_icd_doom3_source.py, next to test_cube_and_dot3_units_no_longer_fall_back_unconditionally, assert that the body of fx_check_IsInHardware has no Unit[1]._Current->Image[0][0] read and indexes [...BaseLevel] instead.

## [minor] Cube face specified with NULL pixels gets no storage, so later glTexSubImage2D / glCopyTexSubImage2D updates are dropped

- **Where:** `fxddtex.c:809` (semantics) - **status: OPEN**
- **Defect:** fxcmStoreFace returns without allocating Data when pixels == NULL. The TexSubImage cube path (fxddtex.c:2029) stores only 'if (texImage->Data ...)', so the face never receives texels. GL defines the face content from the sub-image. The DOT3 lookups (fxcm_sample) then fail.
- **Scenario:** glTexImage2D(GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB+i, 0, GL_RGB8, 32, 32, 0, GL_RGB, GL_UNSIGNED_BYTE, NULL), then glTexSubImage2D(..., data) for each face, or a render-to-cube via glCopyTexSubImage2D. A DOOM 3-shaped DOT3 draw on that cube takes the noL path: stale palette and no per-vertex term.
- **Verifier's fix:** Minimal correct fix. DOOM 3 behaves the same, because it never passes NULL to a cube face, so no switch is needed.

1) fxddtex.c fxcmStoreFace: keep storage for a NULL-specified face so later sub-images land.
   if (level != texObj->BaseLevel) return;
   if (width > FXCM_MAX_STORED || height > FXCM_MAX_STORED) { if (pixels) fxcm_big++; return; }
   texImage->Data = MESA_PBUFFER_ALLOC(width * height * 4);
   if (!texImage->Data) { _mesa_error(ctx, GL_OUT_OF_MEMORY, "glTexImage2D(cube face)"); return; }
   fxcmKindForget(texObj);                       /* the face's texels changed */
   if (!pixels) {                                /* GL: undefined until a sub-image defines them */
      _mesa_bzero(texImage->Data, width * height * 4);
      fxcm_nulls++;                              /* optional: name it in the doom3 totals line */
      return;
   }
   ...existing StoreImage / fxcm_faces++...

2) fxddtex.c fxDDTexSubImage2D cube branch: after a successful StoreImage, call fxcmKindForget(texObj).

3) fxsetup.c (declare it in fxdrv.h):
   void fxcmKindForget(const struct gl_texture_object *cube)
   { int i; for (i = 0; i < 4; i++) if (fxcm_kind_obj[i] == cube) fxcm_kind_obj[i] = NULL; }
   This is required, not optional. With zeroed storage, a DOT3 draw made before the fill now samples (0,0,0) on every probe, and fxcm_kind caches FXCM_KIND_CONST. After the fill that stale CONST would give the whole draw one term instead of per-vertex terms. The same staleness already applies to any face that is sub-imaged or re-specified after its kind was cached.

Tests:
- Python source test (test_icd_doom3_source.py): fxcmStoreFace allocates before any !pixels return; fxcm_big still counts only non-NULL oversize faces; fxcmStoreFace and the cube TexSubImage2D branch both call fxcmKindForget.
- Optionally a pure decision in fxdoom3.h, fxcm_store_wanted(level, base, w, h) = level == base && w <= FXCM_MAX_STORED && h <= FXCM_MAX_STORED (pixels not an input), with a native test that NULL pixels leave the decision unchanged.

Cost: at most 256 KB per face (1.5 MB per 256x256 cube), only for in-scope processes that pass NULL.

## [minor] Stale DOT3 palette after an in-place per-texture palette update

- **Where:** `fxsetup.c:554` (semantics) - **status: OPEN**
- **Defect:** The DOT3 palette download is skipped when d3palInHw && d3palSrc == src && d3palKey == key (here, and at fxsetup.c:714). For a texture-object palette, fxDDTexPalette rewrites ti->palette.data in place (fxddtex.c:627): the same pointer. It clears d3palInHw and d3palKey only in the global-palette branch. A changed source palette with an unchanged light texel therefore keeps the DOT3 palette built from the old normals.
- **Scenario:** glColorTableEXT(GL_TEXTURE_2D, ...) on the bound paletted normal map between two DOT3 draws whose light texel is the same. The second draw is shaded with the old normals. DOOM 3 is not affected (it uses the shared palette, where the reset happens); other paletted DOT3 users are.
- **Verifier's fix:** **Minimal fix**, in voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxddtex.c, fxDDTexPalette, per-texture branch, after `ti->paltype = convertPalette(...)` (line 627):

```c
/* the DOT3 palette cache (fxsetup.c) keys on the source table's ADDRESS,
 * and this rewrote that table in place: forget it so the next DOT3 draw
 * rebuilds from the new normals. d3palInHw stays set - the DOT3 table is
 * still in the hardware and the next ordinary paletted setup must put the
 * real one back. */
if (fxMesa->d3palSrc == (const void *) ti->palette.data)
   fxMesa->d3palSrc = NULL;
```

**How the next draw then behaves:**
- At setup, d3palSrc no longer matches, so the palette is rebuilt once from the new table with the last key.
- At render start the key matches, so there is no second download.
- Cost: one pointer compare per glColorTable or glColorSubTable call, and at most one extra ~1 KB palette download. DOOM 3 never takes this branch, so it sees no change.

**Do not copy the global branch here.** Clearing d3palInHw or d3palKey would be wrong: this branch downloads nothing, so the DOT3 table would stay in the hardware with nothing to restore it. The next draw using the shared palette would then sample the DOT3 table. The host model shows this regression (its scenario B).

**Optional hardening:** add the same guarded `d3palSrc = NULL` in fxDDTexDel before FREE(ti).

**Regression test:** a test in tests/python/test_icd_doom3_source.py that:
- checks the per-texture branch of fxDDTexPalette sets d3palSrc to NULL when it matches ti->palette.data;
- checks it does not assign d3palInHw there;
- keeps checking that the global branch still resets d3palInHw and d3palKey.

## [minor] A constant unit-1 light vector (no texcoord array) is treated as 'no light' by the DOT3 path

- **Where:** `fxsetup.c:655` (semantics) - **status: OPEN**
- **Defect:** When unit 1's coordinate comes from the current texcoord rather than an array, Mesa 6.2's VB->TexCoordPtr[1] has stride 0. fxd3_mean_dir rejects stride <= 0 (fxdoom3.h:469), so fxd3PaletteForDraw takes the fxd3_noL path. The palette is not built for this draw (the previous draw's is kept), and in vertex mode no per-vertex term is written: alpha becomes the app alpha times the stale ratio times 2, and DOT3V gets full light. A constant light vector is exactly the case the emulation calls exact.
- **Scenario:** glMultiTexCoord3fARB(GL_TEXTURE1_ARB, Lx, Ly, Lz) set once, then glDrawElements with only position and unit-0 st arrays in the DOOM 3 DOT3 shape. The draw is lit with the previous draw's light texel or ratio instead of DOT3(N, L).
- **Verifier's fix:** The fix goes in the pure decision, `fxd3_mean_dir` in fxdoom3.h; fxsetup.c needs no change. Treat Mesa's stride-0 vector as one constant light vector instead of "no light":

```
-   if (!data || count <= 0 || stride <= 0)
+   if (!data || count <= 0 || stride < 0)
       return 0;
+   /* Mesa's stride-0 vector: ONE value for every vertex - a unit whose
+    * texcoord array is disabled reads the current texcoord (glMultiTexCoord) */
+   if (stride == 0)
+      count = 1;
```

What this changes:
- With n = 1 the mean direction is L itself, and `fxd3_coherent(d, 1)` holds, so the draw gets the coherent ratio palette.
- `fxcm_sample` takes the cube texel at L.
- The vertex-mode loop in `fxd3PaletteForDraw` already steps `t += stride`, so it writes the same correct term to every vertex.
- Optional: when stride == 0, compute that term once instead of `VB->Count` times.

Alongside the code change:
- Update `fxd3_mean_dir`'s comment.
- Copy the header byte-for-byte to `tests/native/fxdoom3_pin.h`.
- Add a native test:
  - `fxd3_mean_dir(cur, 500, 0, 3, d)` returns 1, with d = (.6, 0, .8) and coherent.
  - A zero constant still returns 0.
  - A negative stride is refused.

I tried this on a scratch copy:
- The patched header passes 16/16 (the 15 existing tests plus the new one).
- The new test fails on 0.1.93's header (15/16).

DOOM 3 is not affected, because its unit-1 stride is always 3 floats. The only check worth doing on .124 is a no-change check: run DOOM 3 demo1 with `image_useNormalCompression 1`. The fps should be the same, and the totals line should still say `0 kept the last palette`.

## [minor] Two-sided stencil split: lines and points are drawn with the back stencil state, and twice when culling is off

- **Where:** `fxsetup.c:2707` (semantics) - **status: OPEN**
- **Defect:** fxs2Begin programs the BACK stencil state for the whole of walk 1. fxMultipass_TwoSide then re-renders every primitive in the VB with the FRONT state. The cull override only applies when raster_primitive == GL_TRIANGLES (fxsetup.c:2996), so GL_LINES and GL_POINTS primitives, including wide points drawn as quads, are rasterized in both walks. With culling off they are drawn once with the back state and once with the front state. With GL_FRONT culling (s2pass 3) they are drawn only once, with the back state. EXT_stencil_two_side says non-polygon primitives use the front state, once. fx_check_IsInHardware accepts the split for any primitive mix and excludes only DD_TRI_UNFILLED.
- **Scenario:** Two-sided stencil enabled; front ZPASS = INCR_WRAP, back ZPASS = DECR_WRAP, func ALWAYS, depth and colour writes off, GL culling off; glDrawArrays(GL_LINES, ...). Each covered pixel ends at +0 (DECR then INCR) instead of +1. With glCullFace(GL_FRONT) enabled it ends at -1. Under RETROGL_EMULATE=doom3 only DOOM 3 sees the extension, and its shadow volumes are triangles; any other GL app gets it under RETROGL_EMULATE=all.
- **Verifier's fix:** There are two parts. A fixes the claimed defect. B fixes software-fallback points and lines (part of the claim's scope) and the related polygon gap. A prototype is in /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/s2fix/fix.diff, applied to scratch copies; the shared clone was not touched.

What I checked, and what I did not:
- The patched fxdd.c, fxsetup.c, fxtris.c and fxvb.c pass `i686-w64-mingw32-gcc -fsyntax-only` against the clone's headers.
- The existing test_icd_doom3.c passes 15/15 against the patched fxdoom3.h.
- A model of the walks (model.c in the same folder) matches GL in all 9 cases (3 primitive classes × 3 cull modes).
- No DLL was built, and nothing was run on hardware.

**A. Hardware points and lines get the front state, once.**

1. fxdoom3.h, a pure decision (1 = back, 0 = front, -1 = write nothing):
```c
static __inline int fxs2_face_for(int s2pass, int triangles)
{ if (s2pass != 1 && s2pass != 3) return 0;   /* no split, or walk 2: front */
  if (triangles) return 1;                     /* GL back faces: back state */
  return s2pass == 3 ? 0 : -1; }               /* walk 1: walk 2 draws them */
```

2. fxsetup.c, a new helper (prototype in fxdrv.h):
```c
void fxs2ProgramRaster(GLcontext *ctx)
{ fxMesaContext fxMesa = FX_CONTEXT(ctx);
  int f = fxs2_face_for(fxMesa->s2pass, fxMesa->raster_primitive == GL_TRIANGLES);
  fxs2ProgramFace(ctx, f < 0 ? 0 : f);
  if (f < 0) fxMesa->Glide.grStencilMaskExt(0); }
```

3. fxs2Begin:
   - Drop the `fxs2ProgramFace(ctx, 1)` at line 2707.
   - Set s2pass to 3, or set the override and fxSetupCull and s2pass = 1, as now.
   - End both branches with `fxs2ProgramRaster(ctx);`.

4. fxtris.c fxRasterPrimitive: after fxSetupCull, add `if (fxMesa->s2pass == 1 || fxMesa->s2pass == 3) fxs2ProgramRaster(ctx);`.

5. fxMultipass_TwoSide is unchanged. In walk 2 the front state is right for every class.

Why this is exact:
- fxs2_exact already guarantees there are no depth or colour writes, so a draw with a zero stencil mask changes nothing.
- All the allowed operations commute, so order does not matter.

Why it costs nothing for DOOM 3: its shadow draws are triangles only, so they get the same back state as before. The only cost is a few Glide calls when a split changes between triangles and points/lines.

**B. Software-fallback primitives go to the full software path.**
- fx_check_IsInHardware's two-sided block also returns FX_FALLBACK_STENCIL when `ctx->_TriangleCaps & (DD_POINT_SMOOTH | DD_LINE_STIPPLE | DD_TRI_SMOOTH | DD_TRI_STIPPLE)`.
- Add `_NEW_POINT|_NEW_LINE` to `_FX_NEW_IS_IN_HARDWARE`, so that changing those states re-runs the check.
- The full software path is correct: swsetup forces per-triangle facing when two-sided stencil is on, and swrast uses the front state for points and lines.

**No new switch is needed.** This corrects what RETROGL_STENCIL2S already promises, and RETROGL_STENCIL2S=0 still turns the whole split off. Per the project rules, I still suggest a counter for points/lines drawn in a split, logged on the totals line at context destruction.

**Tests:**
- test_icd_doom3.c: the table, plus the arithmetic for both versions — 0.1.93 gives 0 / -1 for lines and points, the fix gives +1 / +1, triangles unchanged.
- Update fxdoom3_pin.h.
- test_icd_doom3_source.py: fxRasterPrimitive calls fxs2ProgramRaster after fxSetupCull under the s2pass guard; fxs2Begin ends with it; mask 0 is used for the -1 case; fx_check_IsInHardware excludes the fallback flags.

**Testing on .124:**
1. Set RETROGL_EMULATE=all, 32-bit colour. Run a small GL probe:
   - Clear the stencil to 0x80.
   - Turn two-sided stencil on: front (KEEP, KEEP, INCR_WRAP), back (KEEP, KEEP, DECR_WRAP), func ALWAYS, colour and depth writes off.
   - Draw GL_LINES, GL_POINTS, size-8 GL_POINTS, and a glBegin(GL_LINES) followed by glBegin(GL_TRIANGLES) with no state change between them, so both land in one vertex buffer.
   - Read back glReadPixels(GL_STENCIL_INDEX).
   - With culling off and with glCullFace(GL_FRONT), expect 0x81 on lines and points. 0.1.93 reads 0x80 and 0x7F.
   - Triangle pixels should be unchanged.
   - Repeat with GL_LINE_STIPPLE on: B makes it fall back to software (the fxs2_soft count goes up) and read 0x81.
2. Run a DOOM 3 timedemo: shadows, fps (within noise) and fxs2_draws should be unchanged.

## [minor] SUBTRACT / ADD_SIGNED ignore a ONE_MINUS operand on Arg1, though most of those cases are exactly expressible

- **Where:** `fxsetup.h:516` (semantics) - **status: OPEN**
- **Defect:** ModeB is forced to NEGATIVE_X (SUBTRACT) or X_MINUS_HALF (ADD_SIGNED) for both RGB (line 516) and alpha (line 603), so ONE_MINUS_SRC_COLOR or ONE_MINUS_SRC_ALPHA on Arg1 is treated as plain. The comment says this has no B mode, but three of the four operand combinations map exactly onto the combiner's A and B modes:
- SUBTRACT, Arg0 plain: A - (1-B) = (A-1/2) + (B-1/2), i.e. ModeA = ModeB = X_MINUS_HALF.
- SUBTRACT, Arg0 one-minus: (1-A) - (1-B) = (-A) + B.
- ADD_SIGNED, Arg0 plain: A + (1-B) - 1/2 = (A-1/2) + (1-B).
Only ADD_SIGNED with both operands one-minus has no mapping.
- **Scenario:** COMBINE_RGB = SUBTRACT, Arg0 = TEXTURE (0.8), Arg1 = PRIMARY_COLOR (0.3) with OPERAND1_RGB = ONE_MINUS_SRC_COLOR. GL gives 0.8 - 0.7 = 0.1; the ICD writes 0.8 - 0.3 = 0.5. Before 0.1.93 these modes sent uninitialised structs, so this is better than before but still wrong where an exact mapping exists.
- **Verifier's fix:** In fxsetup.h, the GL_SUBTRACT_ARB / GL_ADD_SIGNED_EXT cases (RGB 503-520, alpha 590-607). Keep the existing SourceA, ModeA and SourceB setup. Let i0 = TEXENV_OPERAND_INVERTED(Operand[0]) and i1 = TEXENV_OPERAND_INVERTED(Operand[1]), then choose:

SUBTRACT:
- !i1: ModeB = NEGATIVE_X (unchanged).
- i1, !i0: ModeA = ModeB = X_MINUS_HALF (at most 1 LSB low before the shift). When Shift == 0, ModeA = ModeB = ONE_MINUS_X with Invert = FXTRUE is exact instead.
- i1, i0: ModeA = NEGATIVE_X, ModeB = X (exact).

ADD_SIGNED:
- !i1: ModeB = X_MINUS_HALF (unchanged).
- i1, !i0: ModeA = X_MINUS_HALF, ModeB = ONE_MINUS_X (exact).
- i1, i0, Shift == 0: ModeA = X_MINUS_HALF, ModeB = X, Invert = FXTRUE (within 1 LSB).
- i1, i0, Shift > 0: no mapping exists. Return FX_FALLBACK_TEXTURE_ENV from fx_check_IsInHardware for that state, or keep today's approximation but count and log it.

Use the alpha combiner's Shift and Invert for the alpha case. Invert is already reset to FXFALSE at the top of fxSetupTextureEnvNapalm_NoLock, so it cannot carry over to another draw.

Put the decision in a pure header. Add a native test that checks it against swrast's 8-bit formula over all 65,536 (a,b) pairs, all four operand combinations and all three scales, and asserts 0.1.93's 255-LSB error as the old buggy value. Add a python source test that pins both call sites. Correct the "has no B mode" comment and the CHANGELOG.

On a switch: 0.1.93 mapped these modes without one, and this only changes states that render wrong today, so the precedent says none is needed. The project rule asks for a switch unless a test proves the change exact; the lead should decide.

## [minor] RETROGL_ZBIAS loses the polygon offset for stippled or smooth polygons (per-triangle software fallback)

- **Where:** `fxtris.c:1333` (semantics) - **status: OPEN**
- **Defect:** 'flags &= ~DD_TRI_OFFSET' also drops FX_OFFSET_BIT when TRI_FALLBACK (DD_TRI_SMOOTH | DD_TRI_STIPPLE) sends triangles to fx_fallback_tri, which calls _swrast_Triangle (fxtris.c:205-217). In 0.1.92 the FX_OFFSET_BIT|FX_FALLBACK_BIT template added the offset to GrVertex ooz before fx_translate_vertex copied it into win[2]. Now swrast rasterizes and depth-tests through the LFB span functions, and the zaColor bias does not reach LFB depth access (glfb.c clears SST_ENZBIAS for LFB writes). The offset is silently lost.
- **Scenario:** glEnable(GL_POLYGON_STIPPLE) or glEnable(GL_POLYGON_SMOOTH), plus glEnable(GL_POLYGON_OFFSET_FILL) and glPolygonOffset(0, 1), drawing coplanar over existing geometry: the result z-fights. With RETROGL_ZBIAS=0 it is offset correctly. Fix: do not take the hardware bias while any TRI_FALLBACK flag is set.
- **Verifier's fix:** **Minimal fix, ICD lane, fxtris.c fxDDChooseRenderState:** do not take the chip bias while a triangle software fallback is active.

    if ((flags & DD_TRI_OFFSET) && !(flags & TRI_FALLBACK)
        && fxzb_mode_cur == FXDM_ON && fxzb_applies(...)) {

- TRI_FALLBACK (DD_TRI_SMOOTH | DD_TRI_STIPPLE) is already defined at fxtris.c:1304, above the function.
- DD_TRI_OFFSET then stays set, and the index becomes FX_OFFSET_BIT|FX_FALLBACK_BIT. The template offsets ooz before fx_fallback_tri, exactly as 0.1.92 did.
- fxSetupZBias(ctx, GL_FALSE, 0) zeroes the chip bias, so hardware lines and points in that state are not biased either.
- The bias follows stipple and smooth toggles, because they are in _FX_NEW_RENDERSTATE.

**To keep the rule inside the tested pure decision:** pass `(flags & (DD_TRI_UNFILLED | TRI_FALLBACK)) != 0` as fxzb_applies' existing `unfilled` argument, renamed to something like "not drawn as filled triangles by the card".
- No signature change is needed, and the existing "unfilled polygons" row in test_icd_doom3.c covers the decision.
- Update fxdoom3.h's "keep the software path" list and the CHANGELOG to name stippled and smooth polygons.
- Add a tests/python/test_icd_doom3_source.py assertion that the ZBIAS condition in fxDDChooseRenderState names TRI_FALLBACK.

**Do NOT add zbiasLevel in fx_translate_vertex instead.** That function also feeds fx_fallback_line and fx_fallback_point (line stipple, point smooth), which must not be offset.

**A hardware round is optional**, since no fleet title sends this state. If the lead wants proof, use a tiny GL program:
1. Draw a quad (hardware path).
2. Draw the same quad again in another colour with GL_POLYGON_STIPPLE, GL_POLYGON_OFFSET_FILL and glPolygonOffset(0, -8) under GL_LESS. Also try (0, +8) under GL_LEQUAL. Use |units| well above 1, so rounding differences between the hardware and swrast cannot mask the result.
3. Compare RETROGL_ZBIAS=1 against RETROGL_ZBIAS=0. Today they differ (with 1, the overlay is missing or speckled). After the fix they must match.

**Separate from this claim:** hardware-drawn GL_LINES and GL_POINTS also pick up the bias while a constant fill offset is on. Fixing that would mean programming the level only for reduced primitive GL_TRIANGLES (and 0 for lines and points), for example in fxRasterPrimitive.

## [minor] RETROGL_ZBIAS offsets GL_LINES and GL_POINTS drawn while GL_POLYGON_OFFSET_FILL is on

- **Where:** `fxtris.c:1336` (semantics) - **status: OPEN**
- **Defect:** fxDDChooseRenderState programs grDepthBiasLevel(units) for the whole render state whenever fxzb_applies accepts the polygon-offset enables. The chip bias (zaColor plus SST_ENZBIAS) is added to every rasterized pixel: line and point primitives, and wide points drawn as triangles. GL offsets only polygons. Mesa's FX_OFFSET_BIT template, which 0.1.92 used, offsets triangles and quads only (t_dd_tritmp.h; its line and point functions add nothing). fxzb_applies (fxdoom3.h:529) looks at the enables and the unfilled mode, never at what is drawn. So 'Same depth, every OpenGL game' (CHANGELOG, panel row) does not hold for lines and points.
- **Scenario:** 16-bit depth; glEnable(GL_POLYGON_OFFSET_FILL); glPolygonOffset(0, -600); glDrawArrays(GL_LINES, ...). The lines are pulled 600 depth steps toward the viewer, about 1 % of the range, and show through nearby surfaces. With RETROGL_ZBIAS=0 they are not offset, which is the GL result. ZBIAS is on in every process by default.
- **Verifier's fix:** Apply the bias only while triangles are being rasterized. This uses the same hook the fx driver already uses to keep culling off for lines and points (`fxSetupCull` checks `raster_primitive == GL_TRIANGLES`, `fxsetup.c:2971`).

1. **`fxdrv.h`:** add `FxI32 zbiasWant;` next to `zbiasLevel`/`zbiasValid`, and set it to 0 in `fxdd.c` next to line 1786.

2. **`fxtris.c` `fxDDChooseRenderState`:** replace `fxSetupZBias(ctx, zb, (FxI32) zlevel);` with:
```c
fxMesa->zbiasWant = zb ? (FxI32) zlevel : 0;
fxSetupZBias(ctx);
```

3. **`fxsetup.c` `fxSetupZBias(GLcontext *ctx)`:**
```c
/* GL offsets polygons only: a line or point drawn while a constant fill offset is on gets no bias */
FxI32 want = (fxMesa->raster_primitive == GL_TRIANGLES) ? fxMesa->zbiasWant : 0;
```
   Keep the existing program-on-change logic after it. Update the prototype in `fxdrv.h:946`.

4. **`fxtris.c` `fxRasterPrimitive`:** call `fxSetupZBias(ctx);` after `fxSetupCull(ctx);`.

**Why this is correct.**
- `fxRenderPrimitive` calls `fxRasterPrimitive` at every lines/points/triangles switch, including the batched-elements path, `fx_render_pw_*` and the unfilled template's RASTERIZE.
- Wide points keep `raster_primitive` at GL_POINTS, so they get no bias, which matches GL.
- Unfilled polygons never take the bias.
- `raster_primitive` starts at 0 (GL_POINTS), so the first triangle draw is what programs the level.

**Cost.** Nothing for DOOM 3: `raster_primitive` stays GL_TRIANGLES and the level cache skips the call. Otherwise one `grDepthBiasLevel` per line/point↔triangle switch while a non-zero bias is wanted.

**Tests.**
- Put the choice in a pure helper, for example `fxzb_level_for(want, raster_is_tri)` in `fxdoom3.h` (update the pin). Test it both ways in `test_icd_doom3.c`.
- In `test_icd_doom3_source.py`, assert that `fxRasterPrimitive` calls `fxSetupZBias` and that `fxSetupZBias` reads `raster_primitive`.

**Optional.** Clamp the level to ±32767 so it matches Glide's FxI16 cast.

**Hardware check on .124.** Use a small GL program at 16-bit depth:
- Draw a quad.
- Then `glEnable(GL_POLYGON_OFFSET_FILL); glPolygonOffset(0,-600)` and draw a GL_LINES grid about 300 depth steps behind the quad.
- On 0.1.93 the lines show through the quad.
- With the fix, and with `RETROGL_ZBIAS=0`, they are hidden.
- DOOM 3 fps must not change.

## [minor] Advertising GL_EXT_stencil_two_side exposes Mesa 6.2's one-sided glPopAttrib(GL_STENCIL_BUFFER_BIT)

- **Where:** `attrib.c:1071` (semantics) - **status: OPEN**
- **Defect:** 0.1.93 enables GL_EXT_stencil_two_side (fxdd.c:2080). Mesa 6.2's stencil pop restores only face 0 ('XXX stencil two side'), and does it through _mesa_StencilFunc/Mask/Op, which write the face selected by ctx->Stencil.ActiveFace. With ActiveFace = BACK at pop time, the saved FRONT values are written into the BACK state. The front state, the back state and ActiveFace are not restored. The extension requires the whole two-sided stencil state to be saved and restored by the stencil attribute group.
- **Scenario:** Two-sided enabled, glActiveStencilFaceEXT(GL_BACK), glPushAttrib(GL_STENCIL_BUFFER_BIT), change the front and back ops, glPopAttrib(). The back face now holds the front's saved func, mask and ops, and the front keeps the modified ones, so the next shadow volume uses the wrong ops. DOOM 3 does not push or pop stencil state; any other app sees this under RETROGL_EMULATE=all.
- **Verifier's fix:** The fix goes in src/mesa/main/attrib.c, in the GL_STENCIL_BUFFER_BIT case of _mesa_PopAttrib (lines 1069-1081). Gate it on the extension: a process without the extension then keeps Mesa's current behaviour byte for byte, and the fix is switched exactly as the extension already is (RETROGL_EMULATE / RETROGL_STENCIL2S). Restore the two-side enable, then each face through the existing setters with that face active, back first and front last, then the saved active face. Front last leaves the fx hooks' last-call cache holding the front values, which is what fxSetupStencil programs.

   case GL_STENCIL_BUFFER_BIT:
      {
         const struct gl_stencil_attrib *stencil;
         GLint face;
         stencil = (const struct gl_stencil_attrib *) attr->data;
         _mesa_set_enable(ctx, GL_STENCIL_TEST, stencil->Enabled);
         _mesa_ClearStencil(stencil->Clear);
         if (ctx->Extensions.EXT_stencil_two_side) {
            /* [retro3dfx] EXT_stencil_two_side: both faces, the active face
             * and the two-side enable are in this group (spec New State) */
            _mesa_set_enable(ctx, GL_STENCIL_TEST_TWO_SIDE_EXT,
                             stencil->TestTwoSide);
            for (face = 1; face >= 0; face--) {
               _mesa_ActiveStencilFaceEXT(face ? GL_BACK : GL_FRONT);
               _mesa_StencilFunc(stencil->Function[face], stencil->Ref[face],
                                 stencil->ValueMask[face]);
               _mesa_StencilMask(stencil->WriteMask[face]);
               _mesa_StencilOp(stencil->FailFunc[face], stencil->ZFailFunc[face],
                               stencil->ZPassFunc[face]);
            }
            _mesa_ActiveStencilFaceEXT(stencil->ActiveFace ? GL_BACK : GL_FRONT);
         }
         else {
            /* unchanged Mesa 6.2 path: face 0 only */
            _mesa_StencilFunc(stencil->Function[0], stencil->Ref[0],
                              stencil->ValueMask[0]);
            _mesa_StencilMask(stencil->WriteMask[0]);
            _mesa_StencilOp(stencil->FailFunc[0], stencil->ZFailFunc[0],
                            stencil->ZPassFunc[0]);
         }
      }
      break;

Everything this needs already exists:
- stencil.h declares _mesa_ActiveStencilFaceEXT, and attrib.c already includes it.
- config.h sets _HAVE_FULL_GL 1, so the function is compiled.
- Driver.ActiveStencilFace is NULL in this build (driverfuncs.c:154).
- DOOM 3 already exercises glActiveStencilFaceEXT and glEnable(GL_STENCIL_TEST_TWO_SIDE_EXT) on hardware every shadow draw.

Optional companion fix, for the enable half of the spec's "stencil-buffer/enable":
- add `GLboolean StencilTwoSide;` to struct gl_enable_attrib in mtypes.h;
- in the GL_ENABLE_BIT push, add `attr->StencilTwoSide = ctx->Stencil.TestTwoSide;`;
- in pop_enable_group, add `if (ctx->Extensions.EXT_stencil_two_side) TEST_AND_UPDATE(ctx->Stencil.TestTwoSide, enable->StencilTwoSide, GL_STENCIL_TEST_TWO_SIDE_EXT);`.

Regression tests:
- A python source test (beside tests/python/test_icd_doom3_source.py), run with `#if 0` regions stripped. It asserts that the GL_STENCIL_BUFFER_BIT pop case calls _mesa_ActiveStencilFaceEXT, restores `[face]` for both faces and TestTwoSide under `ctx->Extensions.EXT_stencil_two_side`, and that `const GLint face = 0; /* XXX stencil two side */` is gone.
- An on-target GL check, run under RETROGL_EMULATE=all at 32-bit:
  1. Give the two faces distinct func/ref/mask/writemask/ops.
  2. Call glActiveStencilFaceEXT(GL_BACK), then glPushAttrib(GL_STENCIL_BUFFER_BIT), then glPopAttrib().
  3. Select each face and read glGetIntegerv for GL_STENCIL_FUNC, REF, VALUE_MASK, WRITEMASK, FAIL, PASS_DEPTH_FAIL and PASS_DEPTH_PASS, plus GL_ACTIVE_STENCIL_FACE_EXT and GL_STENCIL_TEST_TWO_SIDE_EXT.
  4. Before the fix, the back face reads the front's values. After the fix, every value is unchanged across the push/pop.

## [minor] RETROGL_ZBIAS under Glide forced32BPP: the bias is 256 times the GL offset

- **Where:** `distate.c:1302` (semantics) - **status: OPEN**
- **Defect:** Our h5 Glide's grDepthBiasLevel does 'if (gc->state.forced32BPP) level*=256'. forced32BPP means a 16-bit grSstWinOpenExt was promoted to ARGB8888/Z24 by FX_GLIDE_BPP=32, which our fork honours since 839143c (gpci.c:1784). Nothing in Glide scales vertex Z in that mode (forced32BPP appears only in distate.c and glfb.c), and the ICD's 16-bit visual keeps ooz in [0, 65535] because DepthMaxF comes from 16 depth bits. The ICD passes level = units (fxtris.c:1336, fxsetup.c:2750), so the chip applies 256 x units depth steps. Mesa's software offset in 0.1.92 added exactly units.
- **Scenario:** FX_GLIDE_BPP=32 (the vendor tools' 'Glide Rendering Color-depth' registry value), plus RETROGL_COLOR16=1 (the panel speed preset) and a 16-bit pixel-format request on a 16-bit desktop, plus a game with a constant offset. glPolygonOffset(0, -600) decals get -153600 in a 0..65535 Z range and are pushed out of range: drawn over walls if Z clamps, lost if it wraps. glPolygonOffset(0, 1) shadow volumes get +256.
- **Verifier's fix:** Minimal fix, in the ICD only: use the chip's bias only when Glide renders at the depth the GL visual has. In a promoted context fall back to Mesa's software offset, which stays exact there because Z is stored as-is. Dividing the level by 256 is not a fix: Glide multiplies by 256 every time, so offsets smaller than 128 units cannot be represented.

1. **fxdoom3.h:** add a pure helper. `static __inline int fxzb_exact(int visual_depth_bits, int glide_depth_bits) { return !(visual_depth_bits <= 16 && glide_depth_bits > 16); }`
2. **After the board open** (fxapi.c, after fxDDInitFxMesaContext): `fxMesa->zbiasExact = fxzb_exact(ctx->Visual.depthBits, FX_grGetInteger(GR_BITS_DEPTH));`. GR_BITS_DEPTH is h3pixelSize<<3: 16 for a native 16-bit open, 32 when FX_GLIDE_BPP promoted it. Log it beside the doom3: lines, for example "RETROGL_ZBIAS: Glide renders this 16-bit context at 32 bpp (FX_GLIDE_BPP=32) - its depth bias would be x256; the software offset is used".
3. **fxtris.c fxDDChooseRenderState:** add `&& fxMesa->zbiasExact` to the ZBIAS condition, so DD_TRI_OFFSET stays on the software template. Count those states and print the count in the totals line at context destruction.
4. **Tests:**
   - Native test of fxzb_exact both ways: (16,16)=1, (24,32)=1, (16,32)=0, (15,32)=0. Take it from the true source, or a byte-identical pin.
   - Python source test checking that the call site carries the guard and that the log and totals lines exist.

Optional root fix in Glide (wider; it changes every Glide game run with FX_GLIDE_BPP=32 and needs its own hardware proof): drop the `level*=256` at distate.c:1302. Instead, apply the x256 in _grValidateState only when forced32BPP is set and fbzMode has SST_WBUFFER. A 32-bpp W-buffer depth keeps 8 extra low bits, which matches grBufferClear's `<<8|0xff`; integer Z is stored as-is.

How the lead can test it on .124:
- Set FX_GLIDE_BPP=32 in the environment.
- Run a GL probe in a 16-bit pixel format: a far quad, a coplanar decal drawn with glPolygonOffset(0,-1), and an occluder a few depth steps in front.
- 0.1.93 as it stands: the decal shows through the occluder (or vanishes with large offsets).
- With the fix, or with RETROGL_ZBIAS=0: the occluder hides it.
- C:\retrogl.log should show the new line and a nonzero count of skipped states.

## [minor] d3state changes caused by a cube bind, a face upload or a cube glTexParameter skip the texture setup that d3state drives

- **Where:** `fxddtex.c:253` (state) - **status: OPEN**
- **Defect:** fx_check_IsInHardware recomputes d3state on _NEW_TEXTURE. fxRunPipeline, however, runs fxSetupFXUnits only when fxMesa->new_state is set (fxtris.c:1442). The driver hooks for cube targets return without setting FX_NEW_TEXTURING: fxDDTexBind (fxddtex.c:253), fxDDTexParam (fxddtex.c:312) and fxDDTexImage2D/TexSubImage2D for faces (fxddtex.c:1779, 2028). Whether unit 1's cube is complete and _ReallyEnabled decides NONE vs DOT3/DOT3V. The texture setup does three things that depend on d3state: the untextured combine for DOT3V (fxsetup.c:2170); the DOT3 palette plus a grTexSource re-issue under the 6666 table type (fxd3_palette_for_setup, fxsetup.c:541); and alphaComb.Shift = 1 in vertex mode (fxsetup.h:671). The render-start download (fxd3PaletteForDraw, fxsetup.c:717) changes the table type without re-sourcing the texture.
- **Scenario:** An app under RETROGL_EMULATE=all has unit 1 with GL_TEXTURE_CUBE_MAP enabled and a DOT3_RGBA(TEXTURE, PREVIOUS) combine, but the cube bound to it is incomplete. A draw with unit 0's paletted normal map is set up as a plain texture: real palette, P_8 textureMode, Shift 0, d3palInHw FALSE. Then glBindTexture(GL_TEXTURE_CUBE_MAP, completeCube), or the last face's glTexImage2D, makes the next draw FXD3S_DOT3 with no texture setup. fxd3PaletteForDraw downloads the 6666 DOT3 palette, but the TMU still decodes the texture as P_8 (RGB), so the DOT3 term carried in palette alpha reads as 255 and the x2 shift is absent. The bump pass writes the per-vertex term alone, or full light in 'draw' mode. It stays wrong until something sets FX_NEW_TEXTURING. DOOM 3's ARB path is not affected: BindNull disables the cube target after every bump pass, and the glEnable goes through fxDDEnable.
- **Verifier's fix:** Make the setup follow the decision itself, in one place. In fxtris.c fxCheckIsInHardware:

   GLuint oldd3 = fxMesa->d3state;
   GLuint newfallback = fxMesa->fallback = fx_check_IsInHardware( ctx );
   if (fxMesa->d3state != oldd3 && !(fxMesa->new_state & FX_NEW_TEXTURING)) {
      fxMesa->new_state |= FX_NEW_TEXTURING;
      fxd3_resetups++;   /* new counter beside fxd3_draws, printed in fxapi.c's totals line */
   }

**Why here:** fx_check_IsInHardware's only caller is fxCheckIsInHardware, which fxRunPipeline calls before the `if (fxMesa->new_state) fxSetupFXUnits` gate (fxtris.c:1440-1442), so the same draw gets the setup.

**What it covers:** a cube bind, a face glTexImage2D, a cube glTexParameter, glDeleteTextures of a bound cube, and every NONE/DOT3/DOT3V/SKIP transition.

**Why it needs no switch:** it only runs a setup the current state already requires. DOOM 3's transitions already carry FX_NEW_TEXTURING, so its setup count and behaviour do not change.

**Rejected alternative:** setting the flag in fxDDTexBind, fxDDTexParam and fxcmStoreFace for cube targets. It misses glDeleteTextures and adds a setup on every cube bind.

**Tests:**
- Native: a pure helper in fxdoom3.h, needs = (old != now) && !has_texturing. Assert both the fixed result and the old behaviour (no setup).
- Python: a source test that fxCheckIsInHardware reads d3state before fx_check_IsInHardware, raises FX_NEW_TEXTURING after it, and runs before the new_state gate.

**On .124:**
- DOOM 3 with the r8 settings: the new resetups counter must read 0, with fps and captures unchanged.
- A synthetic GL draw under RETROGL_EMULATE=all: DOT3_RGBA on an incomplete cube on unit 1 and a paletted map on unit 0, then bind a complete cube and draw again. Before the fix the alpha is half; after it, it is correct.

## [minor] Every deleted cube-map texture object leaks: fxDDTexDel frees nothing for an object without DriverData

- **Where:** `fxddtex.c:494` (state) - **status: OPEN**
- **Defect:** fxDDTexDel returns at 'if (!ti) return;' (fxddtex.c:494), before '_mesa_delete_texture_object(ctx, tObj)' (fxddtex.c:509). Mesa 6.2 frees a texture object only through ctx->Driver.DeleteTexture: _mesa_DeleteTextures when RefCount reaches 0, and free_shared_state at context teardown. ICD 0.1.93 deliberately gives cube objects no tfxTexInfo: fxDDTexBind and fxDDTexParam return early for cube targets (fxddtex.c:253, 312), and fxDDTexImage2D hands a face to fxcmStoreFace and returns before allocating (fxddtex.c:1779). The fxcm_is_face comment says the RGBA8 faces are Mesa's 'so Mesa frees it'. They are not freed. The early return predates 0.1.93, but cube objects could not exist before 0.1.93 advertised GL_ARB_texture_cube_map.
- **Scenario:** DOOM 3 on .124 (255 MB RAM, so DOOM 3 sets com_purgeAll 1). Every level or savegame load purges the level's file-based env cube maps and re-creates them with glDeleteTextures + glGenTextures. Examples: env/gen2 and env/sheen are 64x64 (about 98 KB of stored faces each); env/act1, env/bland and env/desert are 256x256 (1.5 MB each). Each deleted cube leaks its gl_texture_object, a gl_texture_image for every face and level, and the stored level-0 faces. vid_restart (PurgeAllImages) and the context teardown leak every cube, including normCube and the ambient cube. Memory grows across a session and is reclaimed only at process exit.
- **Verifier's fix:** **1. Free the object on the no-`ti` path.** In `fxddtex.c` `fxDDTexDel`, after the existing `fxTMEagerForget`, replace `if (!ti) return;` with:

```c
   fxcmForget(tObj);   /* fxsetup.c: drop it from the DOT3 cube-kind cache */
   if (!ti) {
      /* [retro3dfx 0.1.94] no tfxTexInfo: the texture manager never held it
       * (a cube map - its faces are Mesa images, fxcmStoreFace - or a 3D,
       * proxy or default object, or a name never bound). Mesa's images and
       * the object are still ours to free. */
      _mesa_delete_texture_object(ctx, tObj);
      return;
   }
```

This is what every other Mesa driver's `DeleteTexture` does, and it is what the default `driverfuncs.c` hook does.

**2. Add the cache eviction.** In `fxsetup.c`, beside `fxcm_kind`, add this and declare it in `fxdrv.h`:

```c
void fxcmForget(const struct gl_texture_object *t)
{
   int i;
   for (i = 0; i < 4; i++)
      if (fxcm_kind_obj[i] == t)
         fxcm_kind_obj[i] = NULL;
}
```

The eviction is needed only because of the fix. Today a leaked cube's address is never reused. Once objects are freed, the heap can give the same address to a new cube. If an application reuses the same name, the cache's (pointer, name) key would match and return the old cube's NORM/CONST kind, giving wrong per-vertex DOT3 lighting. DOOM 3 itself never hits this because `glGenTextures` names only increase (`hash.c` returns `MaxKey`+1), but other games can under `RETROGL_EMULATE=all`.

**Why it is safe.** After `DeleteTexture`, Mesa never touches the object again. Default, proxy and hash objects are each deleted once. The no-`ti` path does not use `fxMesa`. Cube faces have no `tfxMipMapLevel`. The only other code that holds texture-object pointers is the eager-texture list, which `fxTMEagerForget` already clears.

**No switch needed.** This fixes a leak and changes no rendering. To make it visible, count the objects freed on the no-`ti` path, and the stored face bytes, in the `doom3 totals` line.

**Tests.** Add a python source test that the no-`ti` branch calls `_mesa_delete_texture_object` before `return` and that `fxcmForget` is called. A native test is not practical because the path needs Mesa core.

**Lead test on .124.** Use the stock exe with default switches (`com_purgeAll` is already 1 there). In the console, alternate `map game/mars_city1` and `map game/mc_underground` six times, so every load is a different map and purges. Then run `vid_restart` five times.
- On 0.1.93: `wmic process where name='DOOM3.exe' get PrivatePageCount` grows by about the cubes' stored size, roughly 1.6 MB, on each map change.
- On the fix: no such growth, and the new totals counter equals the number of cube deletes.

**Related, not part of this claim.** The kind cache is also never cleared when a cube's faces are re-specified in place. DOOM 3 never does that, because `GenerateCubeImage` purges first.

## [minor] DOT3 palette cache key ignores per-texture palette changes (d3palSerial is written but never compared)

- **Where:** `fxddtex.c:627` (state) - **status: OPEN**
- **Defect:** The cache test in fxd3_palette_for_setup (fxsetup.c:554-556) and fxd3PaletteForDraw (fxsetup.c:714-716) compares only three things: d3palInHw, the d3palSrc pointer, and the key (cube texel RGB, COHERENT, VALID). A global palette change clears d3palInHw (fxddtex.c:641-644). The per-texture path, fxDDTexPalette(tObj) (fxddtex.c:627), rewrites ti->palette.data in place and clears nothing, so the pointer and key still match. d3palSerial is incremented (fxddtex.c:644) but no code reads it, so the 'generation' part of the key does not exist. The same stale hit occurs when a deleted normal map's tfxTexInfo (FREE'd in fxDDTexDel) is handed out again by CALLOC to the next paletted texture at the same address.
- **Scenario:** An app using per-texture palettes (it never enables GL_SHARED_TEXTURE_PALETTE_EXT) under RETROGL_EMULATE=all, with an ambient light (the cube texel and therefore the key are identical in every draw). It re-specifies the bound normal map with glColorTableEXT + glTexImage2D(GL_COLOR_INDEX8), or deletes it and creates a new paletted normal map with no other paletted texture set up in between. The next DOT3 draw reuses the DOT3 palette built from the OLD palette, so the new map's indices look up the old map's N.L table and the shading is wrong. DOOM 3 itself uses the shared palette (GL_EXT_shared_texture_palette is advertised), whose changes are invalidated correctly.
- **Verifier's fix:** **Minimal fix.** Forget the source pointer when that table changes or is freed. Do NOT clear `d3palInHw`.

The card's table still holds a 6666 DOT3 palette. `d3palInHw=TRUE` is what makes the next ordinary paletted setup put the shared table back and invalidate the grTexSource shadow (fxsetup.c:560-565). The global branch may clear it only because it downloads the global table right there.

With `d3palSrc = NULL`, both cache tests miss, because `src` is never NULL. The next DOT3 setup or draw then rebuilds from the current table, and the setup-time key (the last light texel) is kept.

fxddtex.c, `fxDDTexPalette`, per-texture branch, right after `ti->paltype = convertPalette(fxMesa, ti->palette.data, &tObj->Palette);`:

    /* a DOT3 palette built from this table is stale: rebuild it at the next
     * DOT3 setup/draw (d3palInHw stays - the table still holds a DOT3
     * palette the next ordinary paletted setup must replace) */
    if (fxMesa->d3palSrc == (const void *) ti->palette.data)
       fxMesa->d3palSrc = NULL;

fxddtex.c, `fxDDTexDel`, immediately before `FREE(ti);` (after the `!ti` return):

    /* the next CALLOC (fxDDTexBind) may hand this block to another texture */
    if (fxMesa->d3palSrc == (const void *) ti->palette.data)
       fxMesa->d3palSrc = NULL;

**Optional:** `d3palSerial` is dead. Delete it and its fxdrv.h mention, or keep it as a plain counter. Correctness does not depend on it.

**Regression test.** Add to tests/python/test_icd_doom3_source.py:
- The `if (tObj)` branch of `fxDDTexPalette` and the code before `FREE(ti)` in `fxDDTexDel` both reset `d3palSrc` under the `ti->palette.data` comparison.
- Neither of them assigns `d3palInHw`.

**Checking it.** No shipped title exercises this, so DOOM 3 timedemo numbers and totals should not change. Proof needs a synthetic GL probe under `RETROGL_EMULATE=all`:
- Two normal maps with different per-texture palettes, a constant-colour cube on unit 1, and COMBINE DOT3_RGBA(TEXTURE, PREVIOUS).
- Call `glColorTableEXT` (or delete one map and create the other) between two draws with the same key.
- With the fix, the second draw's shading changes. The context-destroy totals line's DOT3 palette count (`fxd3_pals`) rises by one per change; without the fix it does not.

The patch passed a mingw syntax-only compile on a scratch copy. It has not been built into the DLL or tested.

## [minor] fxcm_kind cache (object pointer + Name) is never invalidated when a cube's faces are re-specified in place

- **Where:** `fxsetup.c:607` (state) - **status: FIXED r10 (fxcmForget)**
- **Defect:** fxcm_kind (fxsetup.c:599-631) classifies a cube object once and caches the answer in a static 4-entry table keyed by (object pointer, Name). The answer is FXCM_KIND_NORM (per-vertex term computed as z/|v|), FXCM_KIND_CONST (one term for the whole draw) or FXCM_KIND_ANY. Nothing clears an entry. Neither fxcmStoreFace (glTexImage2D on a face, fxddtex.c:1779) nor the in-place glTexSubImage2D face update (fxddtex.c:2028) touches the cache, so new face content on the same object keeps the old kind.
- **Scenario:** RETROGL_EMULATE=all. An app fills all six faces of cube C with one colour (an ambient cube) and draws a DOT3 pass, so C is cached as CONST. It then re-uploads C's faces as a normalisation map with glTexImage2D on each face of the same object. Every later DOT3 draw still gives every vertex 'konst', the texel at the draw's mean direction, so a curved or skinned model is lit by one direction: the black-hand failure the vertex mode exists to fix. In the reverse case (NORM first, other content later) the term stays max(0, z/|v|) whatever the cube holds. DOOM 3 always regenerates a cube as a new object (PurgeImage + glGenTextures, with monotonic Mesa names), so it does not hit this.
- **Verifier's fix:** Clear an object's cache entry whenever its faces change.

1. **fxsetup.c**, after fxcm_kind (after line 631), add:
```c
void
fxcmKindForget(const struct gl_texture_object *cube)
{
   int i;
   for (i = 0; i < 4; i++)
      if (fxcm_kind_obj[i] == cube)
         fxcm_kind_obj[i] = NULL;
}
```
2. **fxdrv.h**, beside `extern void fxd3PaletteForDraw(GLcontext *ctx);`, declare `extern void fxcmKindForget(const struct gl_texture_object *cube);`.
3. **fxddtex.c, fxcmStoreFace**: make `fxcmKindForget(texObj);` the first statement, before the `level != BaseLevel`, size and !pixels returns. This covers glTexImage2D, glCopyTexImage2D through swrast, and glCompressedTexImage2D on a face.
4. **fxddtex.c, fxDDTexSubImage2D**: make `fxcmKindForget(texObj);` the first statement inside `if (fxcm_is_face(target))` at line 2028. This covers glTexSubImage2D and glCopyTexSubImage2D.
5. **Optional, fxDDTexDel**: the same call before `if (!ti) return;` at line 494. It is not needed today, because deleted cube objects are never freed, so their addresses cannot be reused. It becomes needed if that leak is fixed: an address could then be reused, and Name only rules that out within one shared state, since names restart at 1 in a new context.

**No switch is needed.** The fix only stops the r8 cache from returning stale results, so each answer matches an uncached classification.

**Cost:** four pointer compares per face upload, plus one four-probe re-classification at the next DOT3 draw after a change.

**DOOM 3 does not change:** it never re-specifies its unit-1 cubes, and UploadScratch's cinematic cubes never enter the cache.

**Tests:**
- Extend tests/python/test_icd_doom3_source.py to pin three things:
  - fxcmKindForget clears entries whose fxcm_kind_obj matches the object;
  - fxcmStoreFace calls it before its first return;
  - the cube branch of fxDDTexSubImage2D calls it.
- Optionally, move the four-entry cache into fxdoom3.h as pure C with `const void *` keys. tests/native/test_icd_doom3.c could then run CONST, re-specify, forget, NORM, and the reverse, as the scratchpad harness does.

**Optional visibility:** count classifications in the totals line at context destruction. DOOM 3 should show 2 per context; a higher count means cubes changed.

**Hardware check for the lead on .124:**
- DOOM 3 r8 numbers should be unchanged: RETROGL_DOT3=vertex with image_useNormalCompression 1, and the default 12.1 fps row.
- The stale case itself can only be shown with a synthetic GL program under RETROGL_EMULATE=all. It should draw a DOT3 pass with a one-colour cube, re-upload the same cube as a normalisation cube, and read back the per-vertex alpha. Before the fix the alpha is uniform; after it, it varies per vertex.

## [minor] A constant (stride-0) light vector is treated as 'no usable light': the draw reuses the previous draw's palette and gets no per-vertex term

- **Where:** `fxsetup.c:655` (state) - **status: OPEN**
- **Defect:** fxd3PaletteForDraw computes stride = tc->stride / sizeof(GLfloat) (fxsetup.c:653). When unit 1's texcoord array is disabled, Mesa binds the current texcoord with StrideB 0 (ac Fallback.TexCoord, or the vtx path's current attribute), so stride is 0. fxd3_mean_dir returns 0 for stride <= 0 (fxdoom3.h), and the function takes the fxd3_noL early return (fxsetup.c:658). That return skips the palette update and also, in vertex mode, the VB->ColorPtr[0] replacement. A constant light vector is the case the palette is exact for, yet the draw goes out with whatever DOT3 palette the previous draw (another surface and light) left in the table.
- **Scenario:** RETROGL_EMULATE=all. glMultiTexCoord3fARB(GL_TEXTURE1, lx, ly, lz) once, with unit 1's texcoord array disabled (or immediate mode with the light vector set before glBegin), unit 1 bound to a normalisation cube with the DOT3_RGBA combine, unit 0 a paletted normal map. Each draw is counted as 'kept the last palette'. In vertex mode the alpha written is 2 x (previous draw's palette) x the application's own vertex alpha. In DOT3V the application's vertex alpha is written untextured. Either way the surface is lit by a different light.
- **Verifier's fix:** Make fxd3_mean_dir in fxdoom3.h treat a stride-0 array as one constant vector instead of 'no light':

   if (!data || count <= 0 || stride < 0)
      return 0;
   if (stride == 0)   /* constant light vector: Mesa's current-attribute fallback, StrideB 0 */
      count = 1;

Nothing else has to change:
- n = 1 gives |mean| = 1, so fxd3_coherent sets the coherent bit.
- The vertex-mode loop at fxsetup.c:682 already advances with 't += stride'. At stride 0 it writes the same exact per-vertex term to every vertex.
- In DOT3V the term alpha is written and the draw is counted in fxd3_vonly instead of fxd3_noL.
- A zero current vector (0,0,0,1, read as size 2) still returns 0, so it still takes the noL path.
- Optional: compute the term once when stride == 0, instead of per vertex.

Tests:
- Update tests/native/fxdoom3_pin.h byte-identically.
- In test_icd_doom3.c, assert fxd3_mean_dir(v, 600, 0, 3, d) == 1 with d equal to the normalised vector (the old value was 0). Also assert a zero vector and a negative stride still return 0.
- Optionally, have test_icd_doom3_source.py check that fxsetup.c still passes tc->stride / sizeof(GLfloat) straight through.

## [minor] Two-sided stencil split walks primitives the card does not cull twice: points, lines, and swrast-fallback triangles

- **Where:** `fxsetup.c:2996` (state) - **status: OPEN**
- **Defect:** The walk's cull override applies only while raster_primitive == GL_TRIANGLES (fxsetup.c:2996). The exactness test in fx_check_IsInHardware (fxdd.c:2174-2194) checks neither primitive type nor the render index's per-primitive fallback. So in a two-sided draw, points and lines are rasterized in BOTH walks: first under the BACK stencil state programmed by fxs2Begin, then under the FRONT state. GL applies the front state once. Triangles that take the swrast fallback (polygon stipple, GL_POLYGON_SMOOTH -> fx_fallback_tri -> _swrast_Triangle) are also rasterized twice. swrast picks the stencil face from ctx->_Facing (s_tritemp.h:307), which only swsetup sets, so for these triangles the face is stale in both walks. Two-sided stencil could not be enabled before 0.1.93.
- **Scenario:** RETROGL_EMULATE=all (or DOOM 3 debug draws). Enable GL_STENCIL_TEST_TWO_SIDE_EXT with ALWAYS funcs, front zpass INCR_WRAP, back zpass DECR_WRAP, and colour and depth writes off (fxs2_exact passes). glDrawArrays(GL_LINES, ...) leaves each covered pixel at 0 (DECR, then INCR) instead of +1. With GL_POLYGON_STIPPLE enabled, one triangle is applied twice with a stale face, e.g. +2 instead of +1 for a front face, and a back face counted as a front face.
- **Verifier's fix:** Give each raster primitive the right stencil face inside a split. Culling cannot fix this, because Glide never culls points or lines.

1. Add a pure decision to `fxdoom3.h`:
```c
#define FXS2_PF_FRONT 0
#define FXS2_PF_BACK 1
#define FXS2_PF_NONE 2
static __inline int fxs2_prim_face(int s2pass, int is_tri) {
   if (s2pass == 1) return is_tri ? FXS2_PF_BACK : FXS2_PF_NONE;  /* points/lines: wait for walk 2 */
   if (s2pass == 3) return is_tri ? FXS2_PF_BACK : FXS2_PF_FRONT; /* single back walk: points/lines take FRONT */
   return FXS2_PF_FRONT;
}
```

2. Add a helper to `fxsetup.c`:
```c
void fxs2ProgramForPrim(GLcontext *ctx) {
   fxMesaContext fxMesa = FX_CONTEXT(ctx);
   int pf;
   if (fxMesa->s2pass != 1 && fxMesa->s2pass != 3) return;
   pf = fxs2_prim_face(fxMesa->s2pass, fxMesa->raster_primitive == GL_TRIANGLES);
   fxs2ProgramFace(ctx, pf == FXS2_PF_FRONT ? 0 : 1);
   if (pf == FXS2_PF_NONE) {
      fxMesa->Glide.grStencilMaskExt(0);
      fxs2_prims++;
   }
}
```
Write mask 0 makes a walk-1 point or line a complete no-op: `fxs2_exact` already guarantees no colour and no depth writes.

3. Call sites:
   - `fxs2Begin`: decide `s2pass` (3 or 1) first, then call `fxs2ProgramForPrim(ctx)` in place of the unconditional `fxs2ProgramFace(ctx, 1)`. It is needed there because `raster_primitive` may already be `GL_POINTS`/`GL_LINES` from the previous draw, and then `INIT` notifies no change.
   - `fxRasterPrimitive` (`fxtris.c:1514`): after `fxSetupCull(ctx)`, add `if (fxMesa->s2pass == 1 || fxMesa->s2pass == 3) fxs2ProgramForPrim(ctx);`.
   - `fxMultipass_TwoSide` stays as it is. Its walk-2 `fxs2ProgramFace(ctx, 0)` restores the front write mask, so points and lines draw once with the front state.
   - Count `fxs2_prims` and log it in the "doom3 totals" line.

4. Cost: none for DOOM 3. Its two-sided draws are all triangles, so it gets the same one back-state program per draw as today, plus at most one redundant program on a primitive change. No new switch is needed: this brings `RETROGL_STENCIL2S` into line with the spec, and a triangle-only draw behaves exactly as before.

5. Swrast triangles need no change for correctness. Optionally, exclude `DD_TRI_STIPPLE|DD_TRI_SMOOTH` from the split to avoid the wasted second software raster. The real defect there is the empty `fxWriteStencilSpan`/`fxWriteStencilPixels`/`fxReadStencilPixels` stubs (`fxddspan.c:491-536`), which should be a separate finding.

6. Tests:
   - Native, in `tests/native/test_icd_doom3.c`: every (s2pass, is_tri) pair, including the old buggy answers (s2pass 1 with lines was BACK then FRONT; s2pass 3 with lines was BACK).
   - Python, in `test_icd_doom3_source.py`: `fxRasterPrimitive` calls `fxs2ProgramForPrim` guarded by s2pass; `fxs2Begin` calls it after s2pass is set; the NONE branch calls `grStencilMaskExt(0)`.

7. Lead test on .124:
   - DOOM 3 `timedemo` must be unchanged, and the totals must read `0` point/line primitives.
   - A small GL probe run with `RETROGL_EMULATE=all`: clear stencil to 0; enable `STENCIL_TEST` and `TWO_SIDE`; func `ALWAYS`; back zpass `DECR_WRAP`, front zpass `INCR_WRAP`; colour and depth writes off; draw `GL_LINES` and `GL_POINTS` over a known region. Then turn colour on and draw a full-screen quad with `StencilFunc(EQUAL, 1)` in white. With the fix, the covered pixels are white; on 0.1.93 they are black (net 0). Repeat with `glEnable(GL_CULL_FACE); glCullFace(GL_FRONT)`, which tests s2pass 3: 0.1.93 leaves those pixels at 255 (back DECR_WRAP from 0); the fix gives 1.

## [minor] RETROGL_ZBIAS applies the depth bias to lines and points, and drops the offset from swrast-fallback triangles

- **Where:** `fxtris.c:1333` (state) - **status: OPEN**
- **Defect:** fxDDChooseRenderState (fxtris.c:1325-1336) programs grDepthBiasLevel for the whole state and removes DD_TRI_OFFSET from the render index. Our Glide's Z-buffer mode sets SST_ENZBIAS (gglide.c grDepthBufferMode), so the bias offsets every hardware primitive, including GL_LINES and GL_POINTS, which GL never offsets with GL_POLYGON_OFFSET_FILL. Triangles that take the swrast fallback (TRI_FALLBACK = polygon stipple or smooth: fx_fallback_tri -> _swrast_Triangle) now get no offset at all. They depth-test in software through the LFB, where the chip bias does not apply, and FX_OFFSET_BIT is no longer in the index. In 0.1.92 the offset template adjusted their z. This is on in every process by default.
- **Scenario:** Any OpenGL game: glEnable(GL_POLYGON_OFFSET_FILL); glPolygonOffset(0, -600). A stippled decal coplanar with a wall z-fights or disappears, where 0.1.92 offset it. GL_LINES or GL_POINTS drawn in the same state are pulled 600 depth steps toward the viewer, so they show through geometry in front of them.
- **Verifier's fix:** The minimal correct fix is two parts, mirroring how fxSetupCull already gates culling on raster_primitive == GL_TRIANGLES. It is behind the same switch. For triangle-only states (DOOM 3) it issues exactly the same Glide calls as today.

1) fxdoom3.h: give fxzb_applies a soft_tris argument (polygon stipple/smooth send every triangle to swrast, which the chip bias never reaches, so those keep the template's z offset as in 0.1.92), and add a pure per-primitive level helper:
   fxzb_applies(float factor, float units, int offset_fill, int offset_line, int offset_point, int unfilled, int soft_tris, long *level) { ... if (!offset_fill || offset_line || offset_point || unfilled || soft_tris) return 0; ... }
   static __inline long fxzb_level_for(int state_on, int raster_is_tri, long level) { return (state_on && raster_is_tri) ? level : 0; }
   A smaller alternative for part 1 that keeps the test calls unchanged: pass (flags & (DD_TRI_UNFILLED|TRI_FALLBACK)) != 0 as the existing 'unfilled' argument.

2) Program the bias per raster primitive:
   - fxdrv.h: add 'GLboolean zbiasOn; FxI32 zbiasWant;' beside zbiasLevel/zbiasValid, and change the prototype to 'extern void fxSetupZBias(GLcontext *ctx);'.
   - fxdd.c: in the init beside zbiasValid, set zbiasOn = GL_FALSE and zbiasWant = 0.
   - fxtris.c fxDDChooseRenderState: pass '(flags & TRI_FALLBACK) != 0' as soft_tris, then replace 'fxSetupZBias(ctx, zb, (FxI32) zlevel);' with 'fxMesa->zbiasOn = zb; fxMesa->zbiasWant = (FxI32) zlevel; fxSetupZBias(ctx);'.
   - fxtris.c fxRasterPrimitive: after fxSetupCull(ctx), add 'fxSetupZBias(ctx); /* the depth bias offsets triangles only */'.
   - fxsetup.c fxSetupZBias(GLcontext *ctx): compute 'FxI32 want = (FxI32) fxzb_level_for(fxMesa->zbiasOn, fxMesa->raster_primitive == GL_TRIANGLES, fxMesa->zbiasWant);' and keep the existing skip when the level is unchanged.
   Every point, line and triangle path notifies its primitive through fxRenderPrimitive → fxRasterPrimitive: the fx_render_vb_* functions, the batched elts path, the t_dd_rendertmp INIT, _tnl PrimitiveNotify, and fx_render_pw_*. Unfilled states never take the bias. So points and lines always draw at bias 0 and triangles at the level.

Tests:
- tests/native/test_icd_doom3.c: append a 0 soft_tris argument to the 11 existing fxzb_applies calls (lines 322-334). Add !fxzb_applies(0,-600,1,0,0,0,1,&l), noting that 0.1.93 returned 1 with level -600. Add fxzb_level_for(1,1,-600) == -600, fxzb_level_for(1,0,-600) == 0 (0.1.93 programmed -600 for points and lines), and fxzb_level_for(0,1,-600) == 0.
- tests/python/test_icd_doom3_source.py: assert that fxRasterPrimitive calls fxSetupZBias, that fxSetupZBias gates on raster_primitive == GL_TRIANGLES via fxzb_level_for, and that fxDDChooseRenderState passes TRI_FALLBACK and sets zbiasOn/zbiasWant before calling it.

Hardware check for the lead (.124):
- DOOM 3 A/B must be unchanged: same fps, same fxzb_states total.
- A small GL probe with glEnable(GL_POLYGON_OFFSET_FILL) and glPolygonOffset(0,-600):
  - a quad at depth z, then GL_LINES and GL_POINTS ~300 depth steps behind it: they must be hidden (0.1.93 draws them through);
  - a glPolygonStipple'd quad coplanar with an opaque quad: it must show its stipple pattern fully (0.1.93 z-fights or drops it).

The patched copies (syntax-checked) are in /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/zbfix/glide. The host test of the decisions is /tmp/claude-1000/-home-voidsstr-development-retro-agent--claude-worktrees-v56k-bench-voodoo-cleanroom/dcb2b22d-469b-4351-ba8b-e191bd3007a8/scratchpad/zbtest/t.c.

## Refuted

- semantics: Latent crash: a cube-mapped draw that reaches swrast reads faces or levels that have no data (voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxddtex.c:807)
- semantics: GL_GENERATE_MIPMAP_SGIS is ignored for cube faces, so a cube GL treats as complete is incomplete and the DOT3 draw is not recognised (voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxddtex.c:796)
- semantics: fxcm_kind's classification cache is never invalidated when a cube's faces change (voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxsetup.c:607)
- state: The z-bias clamp assumes a 24-bit field, but our Glide truncates the level to 16 bits: |units| > 32767 flips the bias's sign (voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h:540)
- memory: Cube levels with no stored data still carry RGBA texel fetchers, so swrast dereferences NULL when a cube-sampling draw falls back to software before classification (voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxddtex.c:807)
