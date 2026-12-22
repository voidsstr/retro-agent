# Scout 1 of 3: DOOM 3 on the V5 6000 (host only, read-only)

I made no edits, ran no builds and connected to no box. I read origin/master `53ab7f5f`'s evidence and docs from a `git archive` copy. Local master `503dc85f` is **89 commits behind** origin, and perf_1217 and perf_1218 exist only on origin. I read fork source with `git show 7018a68:` (ICD 0.1.99). I ran my own numbers on frames that are already captured, with throwaway scripts in `/tmp/claude-1000/s/853737761776/scratchpad/ana/`.

Labels: **[V]** means I verified it by reading or computing. **[I]** means it is my inference.

---

## 1. Making DOOM 3's default settings look right

### Measured first: how far the default picture is from the full-OpenGL reference

The reference is llvmpipe with the ARB path and cvar 1 (`perf_1217/d3ref/ref`). I compared V5 0.1.94 engine screenshots from `perf_1216/icd094/shots` and `perf_1215/doom3_093/shots` against it at the bench frames 300, 900 and 1500. The reference frames are `ref_640x480_{2,8,14}`.

"Lit-area brightness" is the V5's mean brightness over the reference's lit pixels (brightness above 60), divided by the reference's. 1.00 is a match.

| arm | frame 300 | frame 900 | frame 1500 |
|---|---|---|---|
| bump, cvar 1, vertex mode (face, the 0.1.99 default) | **0.73** | **0.93** | **0.85** |
| defaults, cvar 2: per-vertex term only, no map | 0.74 | 0.92 | 0.75 |
| skip (no bump pass at all) | 1.37 | 1.18 | 0.89 |

- **[V] The V5 is systematically DARKER than the reference.** Over all 21 facesky frames (`perf_1216/facesky/shots`, face mode), the signed mean difference against the reference is negative on all 21: -0.5 to -10.7 levels. In the darkest frames, the pixels the reference shows bright (>120) are off by 14-63 levels (frame 600: 63.5).
- **[V] Shadows darken by the same amount whether the map is there or not.** That holds in the brightness bands too. At frame 300 the reference's 40-80 brightness band reads 0.73 with cvar 1 and 0.74 with cvar 2. So the missing energy is **not** the normal map. It is the per-vertex light term.
- **[V] Bump detail barely moves the error at these frames.** Fine detail inside lit areas (high-pass), cvar 1 vs cvar 2, with the reference in brackets:

  | frame | cvar 1 | cvar 2 | reference |
  |---|---|---|---|
  | 300 | 14.28 | 14.63 | 17.12 |
  | 900 | 17.58 | 16.11 | 16.97 |
  | 1500 | 25.55 | 23.83 | 25.64 |

  Whole-frame error does not consistently favour cvar 1 either:

  | frame | cvar 1 | cvar 2 |
  |---|---|---|
  | 300 | 6.47 | 5.73 |
  | 900 | 5.13 | 6.14 |
  | 1500 | 3.17 (r10) | 4.99 |

- The reference and the V5 shots are both engine screenshots taken before the colour table (CLUT). Gamma is **not** in this comparison.

### Q1. The light term goes dark across large triangles

This is the largest measured error. It affects the default settings and the cvar-1 bump settings alike.

- **Mechanism [I, high]:**
  - The vertex mode puts the flat normal's term, clamp(n0·L̂), per vertex into iterated alpha. `fxd3PaletteForDraw` in `fxsetup.c` (~772+) uses the vertex's own light vector for this.
  - Glide then interpolates that cosine linearly across the triangle.
  - The reference interpolates the light **vector** and renormalises it per pixel through `_normalCubeMap`.
  - For a point light near a large world triangle, the corners can sit near 0 while the middle is near 1. The linear interpolation of the corners is always lower than the per-pixel value, so the error is always darkening, never brightening. That matches the measured sign.
  - r12 §9 already notes that "per-vertex interpolation alone shortens long vectors mid-triangle".
- **Fix:**
  - Inside the DOOM 3 scope, in the vertex mode, split DOT3 triangles whose corner terms disagree by more than a threshold (for example Δ > 0.25), or whose midpoint term exceeds the corner mean by more than a threshold.
  - Split 1→4 at the edge midpoints, with the light vector renormalised at the new vertices.
  - The fxcube.c face binner already splits triangles and emits the pieces; follow that pattern.
  - The pieces must keep exact positions under GL_EQUAL: the r07 position-invariance rule. Midpoint splits are not position-invariant against DOOM 3's depth pre-pass. They need a depth bias, as face mode uses, or they must be limited to the alpha-only light pass with depth test LEQUAL plus a bias.
- **Files:** `fxsetup.c` `fxd3PaletteForDraw` (the per-vertex term), `fxvb.c` (~683, the render-start hook), `fxtris.c` (emit), and fxcube.c's split for the pattern.
- **Risk:** medium. The splits add triangles on a CPU-bound path. Reject splits under N pixels.
- **Cost [I]:** 0.1.99 drew 902 k DOT3 draws. If roughly 10 % of triangles split, that is about +3 % triangles, or -0.1 to -0.3 fps.
- **Verify:**
  1. **Host first:** a synthetic quad with a point light at its centre. Compare the V5-model's per-vertex alpha against the per-pixel n·L̂ to confirm the hypothesis before building anything.
  2. **On .124:** `d3shots_093.py` at frames 300/900/1500 and `cmp_frames.py` against `perf_1217/d3ref/ref`. Success means lit-area brightness rises toward 1.0 from 0.73/0.93/0.85, and the signed difference moves toward 0 on the facesky set (frames 600, 1800-2100 are the worst).
  3. Then `fbshot --clut` on a still viewpoint.
- **[V] This is also the best explanation for the "residual face mode does not touch" at frames 800 and 1800-2100** in `d3ref/README`. Those frames carry -7 to -8 signed differences. **[I]**

### Q2. Full bump detail under the default cvar: ICD-side palettisation of DOOM 3's unpaletted normal maps

This is the one asked for explicitly.

- **[V] Why the defaults get no detail:**
  - `fxdd.c fxd3_classify` (~2150-2215) returns `FXD3S_DOT3` only when `img->Format == GL_COLOR_INDEX`.
  - Otherwise, in vertex mode, it returns `FXD3S_DOT3V`, and `fxd3_emit_units` returns 0: the map is drawn untextured with only the per-vertex term.
  - At cvar 2, DOOM 3 sends its RXGB DXT5 maps (X in alpha, R = 0) through `glCompressedTexImage2D`. `fxtexcomp.h` "game" stores them natively as DXT5 (`fxddtex.c` 1303-1360).
  - 0.1.99's totals show 107,381 DOT3 draws already on the unpaletted path even with cvar 1; that is the flat map.
- **[V] There is no DXT decoder in the ICD.** Every `fetch_texel_2d_*` in `src/mesa/main/texcompress_s3tc.c` is an empty stub. Q2 needs a new DXT5 decoder: about 150 lines, standard.
- **Mechanism:**
  1. When an unpaletted unit-0 texture is first classified as a DOT3 source in the DOOM 3 scope:
     - decode DXT5 (or read RGBA8);
     - un-swizzle: when R ≈ 0 across the image it is RXGB, so X = A, Y = G, Z = B;
     - quantise to 8-bit indices;
     - re-store the level as P8, replacing the DXT5 storage. Both are 1 byte per texel.
  2. Keep the single-colour flat map on DOT3V, as today.
  3. Then the existing `fxd3_src_palette` / `fxd3_ensure` path works unchanged.
- **Which quantiser** (r12 §10.3, measured over the 288 demo1 maps) [V]:

  | quantiser | mean error | p99 | notes |
  |---|---|---|---|
  | id's fixed 16×16 palette | 3.18° | 24-40° | bit-compatible with cvar 1; axis tilt capped at 41° |
  | **per-texture k-means 256, 6-bit entries** | 1.31° | 3.8° | **recommended** |
  | the shipped RXGB DXT5 itself | 1.53° | 10.8° | |

  Recommendation: per-texture k-means. It needs one 256-entry source palette per texture instead of DOOM 3's single shared one, which `fxd3_src_palette` would have to key per texture. 0.1.99 decoded exactly 1 source palette, so this is new plumbing. The cheaper first step is id's palette: about 2 table lookups per texel, as in `UploadCompressedNormalMap`.
- **Memory [V]:** in `perf_1217/d3sky/mem_skip95r.txt`, DOOM 3 peaks at 333 MB private, commit 436/620 MB, 14.7 MB physical available. Neither format can grow the stored texture. The decode buffer must be transient, a mip at a time.
- **Cost:**
  - Load time: one-off. Hundreds of maps, about 9.45 M texels at the Low size per r12. Plus the existing 96-114 s load.
  - Frame [I]: the 0.1.94 gap between "default maps" (12.4) and "bump" (11.6) is what turning detail on costs today. Expect about -0.3 to -0.8 fps against the current default. Benchmark "bump" rows already run cvar 1 and are unaffected.
- **Alternative with no driver code:**
  - Set `image_useNormalCompression 1` after `execMachineSpec` (r01 line 391) in the V5 boxes' launcher, **per box**.
  - It is a library change (`v56k-benchmark-plan.md` ~512). It must not reach ARB2-capable boxes: their `interaction.vfp` expects RXGB.
- **Verify:**
  1. **Host:** a native test with a synthetic RXGB DXT5 map. Decode, check the un-swizzle, and check that the index image matches `UploadCompressedNormalMap` exactly for id's palette.
  2. **On .124, with defaults:** the ICD totals line should show `fxd3_vonly` falling from about 107 k plus every bumped draw to about 107 k.
  3. `d3shots` at defaults vs cvar 1 vs the reference frames: fine detail inside lit areas should match the cvar-1 row.
  4. `fbshot --clut` of a still view.
- Do **Q1 first**. Q2 alone moves the measured error by less than Q1 does (see the table above).

### Q3. Flat-palette fallback on 18 % of DOT3 draws

- **[V]** In 0.1.99's d3pal line, 164,866 of about 902 k DOT3 draws got a flat palette because their light vectors disagreed (`fxd3_coherent`). These are skinned and curved models, and they show no bump detail at all.
- **Fix [I]:**
  - Bin each draw's triangles by tangent-space light direction, for example 6-8 cone bins.
  - Download one palette per bin, using the fxcube.c binner pattern.
  - Palette download cost is at most about 0.2 fps for the whole frame's 746 k downloads. The 0.1.94 `nodl` arm reads 11.8 against 11.6.
- **Risk:** medium (more state switches).
- **Verify:** `fxd3p_flats` should fall, and fine detail on monsters should rise. The imp is visible at frame 900.

### Q4. Gamma reaching the monitor: unmeasured

- **[V]** `fxapi.c` 1065-1090 loads a pow(1/1.3) ramp through `grLoadGammaTable` by default (`FX_GAMMA`).
- DOOM 3 also calls GDI `SetDeviceGammaRamp`, identity at `r_gamma 1` / `r_brightness 1`. Whether that reaches the 3D overlay's colour table on vcr-kmd is unknown.
- The V5 logs I searched have no "SetDeviceGammaRamp failed" line. Only the Wine reference has one.
- **[I]** 1.3 brightens the dark mid-tones on screen, which partly hides Q1 on the monitor but not in screenshots.
- **Verify:** one `fbshot --clut` during DOOM 3, still scene, 32 bpp. Read `tc_clut_kind`:
  - `ramp` means 1.3 survived;
  - `identity` means DOOM 3's ramp won.

  No DOOM 3 fbshot exists yet. This is the only way to know what the monitor gets.

**Out of reach on both the V5 and the reference (ARB path):** specular, and the heatHaze/bumpyEnvironment programs. The console says "GL_VERTEX_PROGRAM_ARB not available" on the V5, and llvmpipe was also forced to ARB.

---

## 2. Frame-rate candidates

| build / arm | fps |
|---|---|
| 0.1.99, 640×480 bump | 12.1 |
| 0.1.99, 1024×768 bump | 9.5 |
| 0.1.94, skip | 13.5 |
| 0.1.94, default maps | 12.4 |

Settled, do not redo:

| item | result |
|---|---|
| T1 compaction | neutral |
| T2 ZBIAS | done |
| T3 two-sided stencil | +3 % |
| T4 reuse | 11.1 / 11.0-11.1 fps: neutral; with VBO withheld it can no longer key |
| fast DOT3 palette | done |
| VBO withheld | +0.4 fps |
| `MESA_NO_SSE` | 13.2 / 13.4 / 13.3: noise |
| Glide 094g asm | 12.4 = 12.4 |

### P1. Re-profile 0.1.99 (prerequisite)

- **[V]** The only DOOM 3 profile is 0.1.91 with `DOOM3_V5.exe` and no bump pass: `perf_1215/doom3/prof_doom3v5_640.report.txt`.

  | module | share |
  |---|---|
  | ICD | 42.7 % |
  | exe | 29.3 % |
  | glide3x | 15.7 % |
  | ntdll | 9.3 % |
  | kernel32 | 2.2 % |

- Since then T2, T3, VBO-withheld and the DOT3 work have all landed, so the ranking below is partly stale.
- Run `RETROGL_PROF` on the stock exe with bump on, at 640 and 1024.
- **Add to fxprof:** when the sample lands on `KiFastSystemCallRet` (0x7c90e4f4), walk the suspended thread's stack (`[esp]` return addresses) to attribute it to its caller.
- Note: the "idle" count means no swap in 100 ms, i.e. loading time, not a wait on the GPU.

### P2. About 8 % of the frame blocked in the kernel, unattributed

- **[V]** 7,341 samples at `KiFastSystemCallRet`: about 6.4 ms of a 12.7 fps frame.
- Candidates [I]: Glide FIFO-full waits, vcr-kmd escapes, LFB locks, swap waits.
- P1's stack walk names them. If it is FIFO waiting, the CPU is not the limit for that slice, and the work is batching or fewer register writes per triangle. If it is LFB locks, the cause is P5.
- **Expected:** unknown until attributed. The ceiling is about +8 %.
- **Attributed 2026-12-21 (`vcr-kmd/evidence/perf_1221/d3stk`): not in the demo.** The flat profile
  counted the frames after the timedemo, where DOOM 3 `Sleep`s to its 60 Hz cap. Within the demo's
  2,146 frames all system modules are 1.1 % and `KiFastSystemCallRet` about 0.2 %. Nothing to remove.

### P3. Guard band (r07 T5)

- **[V]** In 0.1.91, clipping was about 7.2 % (`clip_tri_4` 3.4, `interp` 1.9, `cliptest` 2.1).
- 3dfx's HAL band is x ∈ [-200, 2048], y ∈ [-200, 1536]. Mesa 6.2 has no guard-band hook (r07 §7).
- Mechanism:
  - cull-test against the guard band;
  - clip only against near/far, or triangles outside the band;
  - this keeps position invariance under GL_EQUAL, because unclipped vertices stay bit-exact.
- **Measure first:** add per-plane clip counters (X/Y vs near). Only the X/Y share is recoverable.
- **Expected [I]:** +1.5 to +3.5 %.
- **Files:** Mesa `t_vb_cliptmp.h` / `t_vb_render.c` and the fx render tab.

### P4. TexGen causes a texture revalidation about 4,872 times a frame

- **[V]** `texstate.c _mesa_TexGenfv` (2119+) does `FLUSH_VERTICES(ctx, _NEW_TEXTURE)` even for an object-plane change.
- `_FX_NEW_IS_IN_HARDWARE` (`fxdrv.h:416`) includes `_NEW_TEXTURE`. So every one of r14's 4,872 per-frame `glTexGenfv` calls drives `fx_check_IsInHardware`, `fxd3_classify` and the texture setup.
- 0.1.99's statetex line shows tpair 4,581,057 issued / 306,250 skipped. The duplicate filter catches only about 6 %.
- **Fix:**
  - In `_mesa_TexGenfv`, flag a plane-only change as `_NEW_TEXTURE_MATRIX`-like (texgen only), not `_NEW_TEXTURE`; or
  - fingerprint the texture state in `fxDDUpdateDDPointers` and skip `FX_NEW_TEXTURING` when it is unchanged.
- **Risk:** low-medium (Mesa core).
- **Expected [I]:** +2 to +4 %.
- **Measure:** a revalidation counter before and after, then fps A-B-A in one boot.

### P5. The LFB read for glCopyTexSubImage2D

- **[V]** In 0.1.91, `grLfbReadRegionOrigin` was 1.9 %. The asm Glide branch carries an MMX LFB read.
- **[I, unverified]** In id's code the `_currentRender` copy may be ARB2-only. If the ARB path still copies and never samples the copy, the ICD could defer the copy until the texture is first bound.
- **Measure first:** count `CopyTexSubImage` calls per frame, and whether the target is ever bound afterwards.
- **Expected:** at most +2 %.

### P6. 1024×768 fill cost

- **[V]** 9.5 vs 12.1 fps is about 22.6 ms per frame of cost that depends on resolution.
- Measure per-chip pixels with the Glide `retro3dfx-pixstats` branch (`FX_GLIDE_STATS`, 3 commits not in 094g).
- **[V]** r04: paletted textures disable 2PPC, so every DOT3 light pass runs at half texel rate. That makes Q2's per-texture palettes neutral on fill, but a reason to keep the flat/vonly draws untextured.
- Expected: unknown until the stats exist.

---

## 3. Unfinished work on branches

### ICD fork (`voodoo-cleanroom/build/retro3dfx-gl`)

- origin/master and `origin/retro3dfx-099-facedefault` are `7018a68`. The local master is stale at `972c3b9` (0.1.97).
- Only two branches carry commits that are not in `7018a68`:

  | branch | commit | ahead | what | status |
  |---|---|---|---|---|
  | `retro3dfx-094-compactfix` | `56d102b` | 1 | the audit "reuse" group fixed without `RETROGL_TNL_REUSE` | superseded by the 094 integration; nothing to land |
  | `origin/retro3dfx-strips` | `7024674` | 3 | 0.1.87 `RETROGL_STRIPS`, opt-in | strips measured null on Quake III; never measured on DOOM 3. A cheap A-B after P1, else leave it |

- Worktrees:

  | worktree | state |
  |---|---|
  | auditfix, cubeface, d3palspeed, d3sky, icd094, land094 | prunable |
  | `d3ref` | detached at `7018a68`, only build objects modified |
  | `tnlreuse` | uncommitted 1-line `fxdd.c` diff, which is only the build tag 0.1.93→0.1.94 [V]: nothing of value |
  | `v5-hw1214` | at `26d6ee5` |

### Glide fork (`retro3dfx-glide`)

Commits not in `origin/retro3dfx-094g` [V]:

| branch | commits not in 094g | note |
|---|---|---|
| `pixstats` | 3 | needed for P6 |
| `aafscan` | 3 | |
| `stats` | 2 | |
| `hsr` | 2 | measured as losing |
| `splash` | 2 | |
| `g2on3` | 1 | |
| `osd` | 0 | merged |
| `asm-104fa84` | 0 | local is 1 behind origin and has nothing unpushed (corrects my earlier "diverged") |

- `094g` `cc72588` is the deployed C build.
- quincunx (`af8d5ce` / `1addbe8`) and `voodoo2` (`83ca6d9`) were not recounted.
- The Glide 094 DOOM 3 asm stage and the Quincunx rounds are waiting on the user and were not touched.

### Main repo

- Local `master` is 89 commits behind `origin/master`. Every perf_1217/1218 figure above comes from origin.

---

## Recommended order

1. **P1:** re-profile 0.1.99 with the stack attribution added to fxprof. Small and host-built; everything else in section 2 depends on it.
2. **Q1:** the host synthetic test first, then the split in the vertex mode. It is the largest measured picture error: lit areas at 0.73-0.93 of the reference.
3. **P4:** the TexGen revalidation, cheap and low risk.
4. **Q2:** a DXT5 decoder plus id-palette palettisation, upgraded to per-texture k-means later.
5. **P3:** the guard band, after the per-plane counters.
6. **Q4:** one `fbshot --clut` on the next DOOM 3 session on .124, by the stage that owns .124.
