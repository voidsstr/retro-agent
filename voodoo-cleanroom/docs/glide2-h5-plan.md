# Glide 2 on the Voodoo 4/5 without AmigaMerlin — `g2on3`

**Lane:** clean-room (`voodoo-cleanroom`). **Code:** fork `voidsstr/retro3dfx-glide`,
branch `retro3dfx-g2on3` (commit `79983c9`, based on `retro3dfx-094g` `cc72588`),
directory `glide2x/g2on3/`. The branch is **not pushed**. A copy of the change is
kept at [`patches/glide2-g2on3/glide2-g2on3.patch`](../patches/glide2-g2on3/glide2-g2on3.patch).
**Status 2026-12-17:** first slice. It builds, passes native tests, and passes a
Wine smoke test against a recording Glide 3 stub. It has **not** run on hardware
and is **not** deployed.

## 1. The decision: a thin Glide 2 → Glide 3 layer over our h5 glide3x

Today every Glide 2 game on `.124` (V5 6000, h5/VSA-100) loads AmigaMerlin
3.1-R11's `glide2x.dll`. That DLL is a translator: 94,208 bytes, MSVC-built,
importing only `LoadLibraryA`/`GetProcAddress`/`MessageBoxA`. It resolves Glide 3
names (`_grVertexLayout@12`, `_grDrawVertexArrayContiguous@16`, `_grGet@12`,
`_grLfbWriteRegion@36`, `_grTexDownloadTable@8` …) from `glide3x.dll`, which on
`.124` is our h5 Glide. The R1 and R11 packages ship the identical file
(md5 `a0d0841a178acda0dfc200ef9e31f5db`).

We replace it with our own translator of the same shape. There were two options.

| | **A: thin layer over our h5 glide3x (chosen)** | B: build the vintage H5 glide2x |
|---|---|---|
| Source | Our code. Tables ported from the GPL h3 glide2x (`gu.c`, `digutex.c`) | `retro-3dfx/3dfx Driver Code/H5/GLIDE/SRC/`. The headers say "UNPUBLISHED PROPRIETARY SOURCE CODE of 3Dfx", not the GPL release |
| Clean-room provenance | Yes | **No.** It cannot enter this lane. It belongs to the vintage lane (built there in `78d0547`; WEDGE fixes in `2b3e832`) |
| Hardware fixes | Inherited: every fix in our h5 glide3x applies (SLI/AA setup, `cfgAALfbCtrl`, the vcr-kmd escapes, the flight recorder, WEDGE bounds, same-mode, OSD, TLS guard) | Each fix must be ported again into a second hardware layer. GSST.C alone differs from the GPL h3 by 1,941 lines |
| Coverage | All 79 statically imported entry points map to Glide 3 (§2). AmigaMerlin proves the approach on this card | Complete, but it is a second Napalm driver to maintain |
| Per-vertex cost | **Zero.** `grVertexLayout` describes Glide 2's `GrVertex`, so Glide 3 reads the game's own vertices. One indirect jump per call (gcc emits `jmp *g3.grDrawTriangle`) | Native, also zero |
| Effort | ~700 lines + tables | Port and stabilise thousands of lines, then repeat every h5 fix |

So **A**. Reading the vintage H5 glide2x for guidance is allowed, but none of
its code is copied. AmigaMerlin's binary was used only for its export list and
the Glide 3 names it resolves.

## 2. What the staged library imports

On 2026-12-17 I scanned `Games-Library` read-only (2,691 PE candidates). Data:
[`glide2-h5-imports.json`](glide2-h5-imports.json).

* **Static importers (22 files):** Carmageddon 2, CS 1.6 and Half-Life
  (`3dfxgl.dll`, `gldrv`), Deus Ex `GLIDEDRV.DLL`, Die by the Sword, Hexen II
  MiniGLs, Kingpin, POD Gold, Quake 1 `VOODOO\OPENGL32.DLL`, both Quake 2 trees,
  RTCW `openglv3.dll`, SiN Gold, Unreal Gold (`GlideDrv`, `3DfxSpl2`), UT99 and
  UT 436 `GlideDrv`, WC Prophecy. Together they import **79 distinct names**.
  All 79 are in our export table with the byte counts the titles use.
  `test_glide2_g2on3.py` checks this.
* **Dynamic (string) hits:** Descent 3, Rogue Squadron, Starsiege, NFS2SE, NFS3,
  Motorhead, and `hw.dll`. Every Glide 2 name they carry is exported, except:
  * `grUsageCount` (`hw.dll`), `grR22` (Descent 3), and NFS3's
    `_grDraw*Ptr`. These are not in any 3dfx source (case-insensitive search of
    the GPL fork) and not in AmigaMerlin. They are string-scan noise or the
    game's own symbols.
  * `openglv5.dll` (RTCW) and `Tribes2.exe` name **Glide 3** symbols. They load
    `glide3x.dll`, not us.
* **Rare names in use:** `grGlideGetState`/`SetState` (10 titles: the MiniGLs,
  Carma 2, Unreal), `grDrawPolygonVertexList` (6),
  `grDrawPlanarPolygonVertexList` (4), `grSstControl` (13), `grHints` (13),
  `grLfbWriteRegion@32` (POD, RTCW), `grAADrawLine` (Carma 2, Unreal Gold,
  WC Prophecy), `grAlphaControlsITRGBLighting` and `grTexCombineFunction` (POD).

### Entry-point table (all 123 exports)

Notation: **=** means forwarded unchanged (same numbers in both APIs).
**L** means LOD/aspect converted (`lod3 = 8 − lod2`, `asp3 = 3 − asp2`).

| Glide 2 | Glide 3 | Notes / gaps |
|---|---|---|
| `grGlideInit`, `grGlideShutdown` | same | The first call loads `glide3x.dll` (lazily, not in DllMain). Shutdown closes an open context and frees the state slots |
| `grGlideGetVersion` | `grGetString(GR_VERSION)` | Returns `"2.60.00.0415 g2on3 0.1 (glide3 <ver>)"` |
| `grSstQueryBoards` / `grSstQueryHardware` | `grGet(NUM_BOARDS, NUM_TMU, MEMORY_FB/TMU, REVISION_*)` | Type `GR_SSTTYPE_VOODOO`, as 3dfx's h3 glide2x reports a Banshee/V3. RAM in MB. TMUs capped at 2 |
| `grSstSelect`, `grSstOrigin`, `grRenderBuffer`, `grClipWindow`, `grBufferSwap` | = | |
| `grSstWinOpen@28` → FxBool | `grSstWinOpen` → `GrContext_t` | The context is kept. Then the vertex layout is set (§3). A second open first closes the old context |
| `grSstWinClose@0` | `grSstWinClose(ctx)@4` | |
| `grSstControl`, `grSstControlMode` | none: TRUE | 3dfx's h3 glide2x has `#if 0` here too |
| `grSstIdle` / `grSstIsBusy` | `grFinish` / `grGet(GR_IS_BUSY)` | |
| `grSstScreenWidth/Height` | `grGet(GR_VIEWPORT)`, then the resolution table | |
| `grSstStatus`, `grSstVRetraceOn`, `grSstVideoLine` | `grGet(GR_IS_BUSY, FIFO_FULLNESS, VIDEO_POSITION)` | **Approximate:** Glide 3 has no status register |
| `grSstPerfStats`, `grSstResetPerfStats`, `grTriStats`, `grResetTriStats` | `grGet(GR_STATS_*)`, `grReset` | |
| `grBufferClear(…, FxU16)` | = | The prototype takes 16 bits, so junk in the caller's upper bits is dropped (tested) |
| `grBufferNumPending` | `grGet(GR_PENDING_BUFFERSWAPS)` | |
| `grDrawPoint/Line/Triangle` | = (same pointers) | Zero copy |
| `grDrawPolygonVertexList`, `grDrawPlanarPolygonVertexList` | `grDrawVertexArrayContiguous(GR_POLYGON, n, v, 60)` | One call per polygon |
| `grDrawPolygon`, `grDrawPlanarPolygon` | `grDrawVertexArray(GR_POLYGON, n, ptrs)` | Pointer array built on the stack. Max 256 vertices (larger is refused loudly) |
| `grAADrawPoint/Line/PolygonVertexList/Polygon` | `grEnable(GR_AA_ORDERED)` + draw + `grDisable` | **Check on hardware:** Glide 3's AA path is not Glide 2's per-primitive edge AA |
| `grAADrawTriangle@24` | = | h5 exports it |
| `grAlpha*`, `grColorCombine`, `grColorMask`, `grConstantColorValue`, `grCullMode`, `grDepth*`, `grDitherMode`, `grChromakey*`, `grFogColorValue`, `grFogTable`, `grDisableAllEffects`, `grSplash`, `grCheckForRoom`, `grAlphaControlsITRGBLighting` | = | |
| `grDepthBiasLevel(FxI16)` | `grDepthBiasLevel(FxI32)` | Sign-extended from 16 bits (tested: `0x1234ffff` → −1) |
| `grConstantColorValue4(a,r,g,b)` | `grConstantColorValue(packed)` | Packed in the window's colour format, clamped to 0..255, NaN → 0 |
| `grFogMode` | = except iterated alpha 1 → `GR_FOG_WITH_ITERATED_ALPHA_EXT` (4) | TABLE (2) = TABLE_ON_Q, which reads Q = oow |
| `grGammaCorrectionValue(g)` | `guGammaCorrectionRGB(g,g,g)` | |
| `grGlideShamelessPlug` | `grEnable/grDisable(GR_SHAMELESS_PLUG)` | |
| `grHints(STWHINT)` | the vertex layout (§3) | `ALLOW_MIPMAP_DITHER` → `grEnable(GR_ALLOW_MIPMAP_DITHER)`. FIFO/FPU hints are ignored (Glide 3 manages both) |
| `grGlideGetState/SetState` | `grGlideGetState/SetState` + a side table | §4 |
| `grErrorSetCallback` | = | The callback is kept, so g2on3's own refusals reach the game |
| `grTexCombine` | = | Also updates the layout (§3) |
| `grTexCombineFunction`, `guTexCombineFunction`, `guColorCombineFunction`, `guAlphaSource` | `grTexCombine` / `grColorCombine` / `grAlphaCombine` | Ported tables. **Gap:** `ITRGB_DELTA0` (0x3, 0x7) is drawn as plain ITRGB and logged. Glide 3 has no delta-0 mode |
| `grTexSource`, `grTexDownloadMipMap`, `grTexTextureMemRequired`, `grTexMultibaseAddress` | = with a converted `GrTexInfo` copy | **L.** The game's `GrTexInfo` is not modified |
| `grTexDownloadMipMapLevel(Partial)`, `grTexCalcMemRequired` | = | **L** |
| `grTexClampMode`, `FilterMode`, `MipMapMode`, `LodBiasValue`, `DetailControl`, `Multibase`, `Min/MaxAddress` | = | |
| `grTexDownloadTable@12`, `…Partial@20`, `grTexNCCTable@8` | same name, TMU argument dropped | **Gap:** Glide 3 has one palette/NCC table for the board. Glide 2 names a TMU. A game with different palettes per TMU would see the last one |
| `grLfbLock/Unlock/ReadRegion`, `grLfbConstantAlpha/Depth`, `grLfbWriteColorFormat/Swizzle` | = | `GrLfbInfo_t` is 20 bytes in both |
| `grLfbWriteRegion@32` | `grLfbWriteRegion@36`, pixelPipeline = FALSE | |
| `guFog*`, `guFogTableIndexToW`, `guEncodeRLE16` | = (h5 exports them) | |
| `guEndianSwapWords/Bytes` | local | |
| `guTex*` memory manager (11), `gu3dfGetInfo/Load`, `gu*WithClip` (3), `ConvertAndDownloadRle`, `guTexCreateColorMipMap` | **refused loudly** | No staged title imports them statically. Port from GPL `digutex.c`/`gu.c`/`gu3df` if a title ever needs them |

## 3. State differences that matter

* **Vertex format.** Glide 2 `GrVertex` is 60 bytes:
  `x0 y4 z8 r12 g16 b20 ooz24 a28 oow32 {sow36 tow40 oow44} {48 52 56}`.
  The layout after open is: XY@0, RGB@12, A@28, Z@24 (**ooz**; Glide 2
  ignores `z`), Q@32, ST0@36, in window coordinates.
* **ST1/Q0/Q1 follow the STW hint.** Glide 3 drops a disabled
  parameter and broadcasts TMU0's value (h5 `gglide.c _grUpdateParamIndex`).
  That is exactly Glide 2 without the hint. So:
  `st1 = ST_DIFF_TMU1 || (tmu1 textures && !tmu0 textures)`,
  `q0 = W_DIFF_TMU0`, `q1 = W_DIFF_TMU1`.
  The second clause covers TMU0 in pass-through (2PPC / single-TMU1 use). Glide 2
  still sends TMU1's s/t there. Glide 3 with ST1 off would send none.
  "Textures" follows h5 `gtex.c`'s `tmuMaskShadow` rule. The layout is
  re-sent only when it changes.
* **Open/close.** The Glide 2 calls take no context, so the DLL keeps the one
  Glide 3 context. UE1's re-open inside `WM_KILLFOCUS`
  (`tools/glide2probe.c --ue1`) becomes close-then-open on the same context
  variable. The AmigaMerlin hang in the second `grSstWinOpen` (FINDINGS) is
  the cell to test this against first.
* **GrState (§9 of `g2on3.h`).** Glide 2's state is 312 bytes, Glide 3's is
  larger (`grGet(GR_GLIDE_STATE_SIZE)`), and our layout shadow must be saved
  with it. The game's buffer holds a 16-byte tag {magic, slot, generation,
  serial}. The real state sits in one of 64 DLL-owned slots, keyed by the
  buffer's address, so a MiniGL saving into the same statics every frame
  does not grow the table. A by-value copy restores while its slot still
  holds that save. A stale copy, a tag from before `grGlideShutdown`, or a
  full table is refused through the error callback, not guessed.
* **Texture enums.** LOD and aspect are mirrored (see above). The format
  numbers and the `GrTexInfo` layout are shared.
* **Fog, depth, LFB:** see the table. W-buffer and Z-buffer modes, depth
  functions and LFB write modes use the same numbers.
* **Loading Glide 3.** The DLL tries the `FX_G2ON3_GLIDE3` override, then
  `glide3x.dll` **beside glide2x.dll**, then `%SystemRoot%\system32`. It never
  uses the bare name, because a game-local nGlide `glide3x.dll` would win (the
  trap in CLAUDE.md's Unreal Gold note). It resolves `_name@N`, then `name@N`,
  then `name`. If any of the 82 entry points is missing, it logs the fact and
  every call fails. It never runs half-bound.

## 4. Tests

| Layer | Where | Status 2026-12-17 |
|---|---|---|
| Native pure logic (17 tests: LOD/aspect, texinfo, GrVertex offsets rebuilt from glide.h, tmuMaskShadow rule, layout plan including the TMU1-only case, fog, colour packing, the three gu tables row by row against `gu.c`/`digutex.c`, hwconfig 148 B, side table, resolutions, polygon limits) | `tests/native/test_glide2_g2on3.c` (true source or `g2on3_pin.h`) | **17/17 pass** (true source and pin) |
| Pin and coverage (pin = vendored = fork; 79 static imports exported at the right `@N`; G3_FUNCS ⊂ h5 `GR_ENTRY`s; full-path loading; no SSE2 flags; no vintage/AmigaMerlin material) | `tests/python/test_glide2_g2on3.py` | **7/7 pass** |
| ABI + translation under Wine: our `glide2x.dll` over **g3rec**, a recording `glide3x.dll` generated from the DLL's own G3_FUNCS. Covers MSVC `_grX@N` lookup, undecorated aliases, zero-copy pointers, layout calls, LOD conversion, fog, LFB, tables, 16-bit argument truncation, GrState round trip and stale-copy refusal, refusal → error callback | `tools/g2on3_wine/g2on3_wine.sh` (retro-wine:bookworm) | **38/38 pass**, log in `patches/glide2-g2on3/smoke-2026-12-17.txt` |
| Build checks: 123 exports × 4 decorations (489 names = AmigaMerlin's list minus `_grGetProcAddressExtXP@4`); imports only KERNEL32 + msvcrt; no xmm/SSE2 instructions; `grDrawTriangle` compiles to one `jmp *` | manual, recorded here | done |
| `glide2probe --ue1` scenarios (re-open in `WM_KILLFOCUS`) against our DLL over g3rec | `patches/glide2-g2on3/ue1probe-2026-12-17/` | **5/5 pass** (two opens each, no hang, re-open inside `WM_KILLFOCUS` on the same thread and on another) |
| On-box cells (`.124`, one clean boot each, `vcrctl fbshot --clut` for pictures) | `vcr-kmd/evidence/perf_1217/g2on3/` | **UT99 436 done 2026-12-17:** at 16 bpp on four chips, 2.5-3.1 % faster than AmigaMerlin's translator in every cell; same colour table, and the same scene in the pictures. The rest of the list below is still TODO |

**On-box cells, in order.** Stage the DLL game-local first: `glide2x.dll`
beside the exe shadows system32, so AmigaMerlin's stays installed as the
rollback.
1. UT99 436 `GlideDrv`: timedemo fps vs AmigaMerlin translator, same boot
   config, then a picture compare.
2. Unreal Gold `GlideDrv`: the re-open hang.
3. Deus Ex `GLIDEDRV`.
4. Quake 1 / Quake 2 / Half-Life 3dfx MiniGLs. FINDINGS records that they fail
   `wglCreateContext` on VSA-100 before `grSstWinOpen`. Test whether our
   hwconfig answer changes that.
5. POD Gold (`grLfbWriteRegion@32`, `ITRGBLighting`), Carmageddon 2 (AA
   lines, GrState), WC Prophecy.
6. 4-chip SLI and AA cells only through `v56k_aa_round.py`.

## 5. Performance gates

* **Zero per-vertex work:** no vertex copies or conversions in any draw path.
  Enforced by design and by the smoke test's pointer checks.
* **Per call:** at most one indirect call more than AmigaMerlin (equal for the
  pure forwards, which compile to `jmp`). Polygons: one Glide 3 call, never a
  triangle fan.
* **State calls:** the layout is re-sent only when the plan changes. Hints and
  `grTexCombine` cost nothing extra in steady state.
* **Gate to replace AmigaMerlin on `.124`:** UT99 436 Glide and Unreal Gold
  timedemos ≥ AmigaMerlin's translator in the same boot configuration (16 and
  32 bpp, 1 and 4 chips). Pictures must match under `fbshot --clut`. Every
  fix gets a regression test.
* CPU floor: `-march=pentium3 -mtune=pentium4`, no SSE2.

## 6. Still to do

1. ~~The `glide2probe` UE1 re-open scenarios over g3rec, in Wine.~~ Done 2026-12-17, 5/5.
2. On-box cells (§4): UT99 436 is done (`vcr-kmd/evidence/perf_1217/g2on3/`). Unreal Gold renders through it at 1024x768x16 on four chips, one open through the bench (same folder). Deus Ex renders too (1024x768 @ 100 Hz). **System32 since 2026-12-18:** g2on3 is `.124`'s `glide2x.dll`; UT 436, Unreal Gold and Deus Ex were run from their own launchers, and Unreal Gold's 320x200 open/re-open passes on both translators (`vcr-kmd/evidence/perf_1218/g2on3_sys32/`). Next: the launcher's 320x200 open, shutdown and re-open on the card (needs g2on3 in system32), then the MiniGL and POD/Carmageddon cells; 1-chip for the gate. **AA ran 2026-12-20 (queue H7):** UT 436 1024x768x16 on four chips at 2x 59.2, 4x 43.0 and 8x 24.4 fps, one AA setting per clean boot, no wedge; UT's own screenshot under live AA is a correct frame at each level (`vcr-kmd/evidence/perf_1219/g2on3_gates/aa/`). AmigaMerlin's translator was not run under AA in those boots, so the AA half of the gate has no same-boot comparison yet (its 2026-12-15 rows: 57.4, 42.0, 23.6).
3. Measure `grAADraw*` under `GR_AA_ORDERED` on h5, and `ITRGB_DELTA0` (where
   anything uses it).
4. If a title needs them: port the `guTex*` manager, gu3df, and the clip
   utilities from the GPL h3 sources.
5. The fork branch is pushed (`retro3dfx-g2on3` `79983c9`). It is built on `retro3dfx-094g`,
   not on the integration branch `glide-devel-sezero` (`104fa84`, the release). So it reaches
   the integration branch, and `build-stack.sh` (output `out/glide2x_h5.dll`), together with
   094g when that is promoted. Until then: `make -C glide2x/g2on3` on that branch. A rebuild is
   not byte-identical to the tested DLL (`072dd505` against `2902ff25`, from the same source), so
   the evidence names `2902ff25`.
