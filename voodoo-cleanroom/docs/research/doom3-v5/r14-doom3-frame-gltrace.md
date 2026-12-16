# r14 - One DOOM 3 frame on OUR stack, measured (GL call trace from the box)

MEASURED on `.124` (2026-12-15 20:00), not researched: DOOM 3 1.3 (`DOOM3_V5.exe`, the 2-byte start-check
bypass), our ICD 0.1.92 as the system ICD, 640x480x32, Low spec, `timedemo demo1`, `r_logFile 1` ~300
frames in. Raw files (repo): `voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3/gllog/renderlog_1.txt`
(44,718 lines, one frame), `qconsole.log`, `capture_gllog.py`. Renderer: the ARB back end WITHOUT bump
mapping (no DOT3 / cube maps), no two-sided stencil, ARB_vertex_buffer_object in use.

## The frame

| phase (renderer section) | glDrawElements | triangles |
|---|---|---|
| interactions (`RB_CreateSingleDrawInteractions`, 812 surface x light pairs, 2 passes each: falloff -> dst alpha, diffuse x light projection x dst alpha) | 1,624 | 65,408 |
| stencil shadow volumes (`RB_StencilShadowPass`; no two-sided stencil, so every volume is drawn TWICE with glCullFace/glStencilOp flipped: 532 / 533 calls) | 526 | 40,026 |
| depth pre-fill (`RB_STD_FillDepthBuffer`) | 238 | 19,189 |
| other material passes / GUI (`RB_STD_DrawShaderPasses`) | 120 | 3,636 |
| **total** | **2,508** | **128,259** |

- 28 lights (`RB_RenderViewLight` x28).
- **Draws are small:** 2,148 of 2,508 have fewer than 50 triangles; indices are `GL_UNSIGNED_INT`.
- State traffic per frame: glDisable 5,789, glEnable 5,787, **glTexGenfv 4,872** (object-plane texgen per
  interaction pass), **glPrioritizeTextures 2,799** (one texture each), glBindTexture 1,785,
  glClientActiveTextureARB 1,662, glDisableClientState 1,642, glBlendFunc 1,634, glColorMask 1,633,
  glVertexPointer 1,441, glTexCoordPointer 1,178, glColor4fv 1,159, glEnableClientState 834, glColor3f 817,
  glTexCoord2f 812, glLoadMatrixf 534, glCullFace 533, glStencilOp 532, glScissor 136, glTexEnvi 72,
  glStencilFunc 65, glDepthRange 52, glPolygonOffset 39, glAlphaFunc 37. Immediate mode is rare
  (3 glBegin/glEnd).
- At the measured 11.2-12.8 fps (~80 ms a frame) that is ~1.5 M triangles/s through software T&L and
  ~30 k draw calls/s: **per-draw overhead matters as much as per-vertex work** (the CPU profile spreads it
  over _tnl_DrawElements, state validation, texture hash lookups, array binding).

## What it implies (inference, for the synthesis)

- **Two-sided stencil emulation** (one transform, front/back runs split by facing) would remove 263 of the
  526 shadow draws and ~20 k re-transformed triangles a frame (~16 % of all triangles), plus 263+263
  glCullFace/glStencilOp state flips.
- **Bump mapping (DOT3 + normalization cube map) adds a THIRD interaction pass** in the 2-texture ARB path:
  +812 draws and ~+33 k triangles a frame (the same surface again) unless the emulation folds it into an
  existing pass or the ICD reuses the transformed vertices of the surface's earlier passes.
- **Transformed-vertex reuse**: the depth pre-fill and every interaction pass of a surface draw the same
  VBO range with the same modelview-projection (only texgen planes / colours / blend state differ), so
  positions and clip codes could be computed once per surface per frame.
- **glPrioritizeTextures x2,799**: worth checking what our ICD does per call (hash lookup + driver hook);
  a no-op fast path could be free.
- 32-bit indices: a 16-bit fast path does not apply; index handling must be cheap for small draws.
