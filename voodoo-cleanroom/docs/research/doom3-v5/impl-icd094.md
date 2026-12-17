# impl-icd094 - ICD 0.1.94: the release integration of the four 0.1.94 tracks

Key: `impl-icd094` · 2026-12-16 · clean-room lane · fork `voidsstr/retro3dfx-gl` branch
**`retro3dfx-094`** (head **`867a435`**: the integration `43b2e84` + the final review's three fixes,
section 3b) on fork master `26d6ee5` (= ICD 0.1.93 r10) · retro-agent branch `worktree-icd094` · built
**`679f8c11`** (`vcr-kmd/evidence/perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll`, 2,867,356 bytes,
stamped `[voodoo-cleanroom 0.1.94]`; the release candidate before the review was `be8b587e`, from
`43b2e84`) · **run on `.124` 2026-12-16** (section 6, by the lead: every cell ok, at parity with r10 in the
same boot - `vcr-kmd/evidence/perf_1216/icd094/README.md`) · landed with panel 2.4.2 (section 7).

The tracks' own design notes stay the reference for what each change does: `impl-tnlreuse.md`,
`impl-d3palspeed.md`, `impl-cubeface.md`; the auditfix group's record is `audit-0.1.93.md` and its
evidence `vcr-kmd/evidence/perf_1216/auditfix/README.md`. This note says what the release is, how it
was put together, what the merge itself changed, how it was checked, and how to test it on `.124`.

## 1. What 0.1.94 contains

| track | fork branch (head) | commits | what | default behaviour change |
|---|---|---|---|---|
| auditfix | `retro3dfx-093-fixes2` (`46f8330`) | 1 | every open finding of the 0.1.93 audit's "auditfix" group: two-sided stencil split per raster primitive (points/lines take the front state once), `RETROGL_ZBIAS` on triangles only and never where Glide's forced32BPP scales the bias x256 (`fxzb_exact`, read back from `GR_BITS_DEPTH`), SUBTRACT/ADD_SIGNED with a ONE_MINUS Arg1 (`fxcb_sub_addsigned`; the one case with no setting goes to software), the vertex-mode DOT3 state gate (`fxd3_state_served`), `glPopAttrib` of both stencil faces with `GL_EXT_stencil_two_side`, the `aa lod bias:` line told by `fxForcedLodBias`, the `caps:` line on one line (`rgl_log_list`) | yes - each fix acts where its state occurs; no switch |
| reuse | `retro3dfx-094-reuse` (`6caafb4`) | 3 (`08ba675`, `ffbf107`, `6caafb4`) | `RETROGL_TNL_REUSE` (transformed positions of one draw reused by the next draw of the same buffer-object vertices with the same transform; measured on `.124`: no gain) + the 0.1.93 audit's "reuse" group: `RETROGL_TNL_COMPACT`'s grows get C realloc's contract (`tnlc_realloc` - a use-after-free on a failed grow), 64-bit compaction sums, the gather's inline copy, a dropped DOT3/cube draw returning before `fxSetupFXUnits` | the audit fixes yes; `RETROGL_TNL_REUSE` off |
| palette | `retro3dfx-094-palette` (`c1395e9`) | 2 (`3c5398e`, `c1395e9`) | `RETROGL_DOT3PAL` (default `fast`): cached decoded normals, integer builders bit-exact to 0.1.93's, flat palettes keyed without their light texel, no resend of a palette the table holds at 6666; + the palette path's audit findings: stride-0 light vector = one light, a generation every palette change bumps (in-place palette changes reach the DOT3 palette), the scratch grow (`fxd3p_col_grow`), flat-draw keys | yes (`fast` is the default; `0` = 0.1.93's builders and download policy) |
| cube | `retro3dfx-094-cube` (`21ecaae`) | 3 (`78d7cc3`, `6639574`, `21ecaae`) | `RETROGL_CUBEMAP=face` (skies and reflections drawn on the card face by face; default stays `skip`) + the cube path's audit findings in every mode: deleted cubes freed, NULL-specified faces get storage, the base-level border read, a DOT3-state change raises the texture setup itself; a paletted cube face-drawn only under the shared palette | the audit fixes yes; face mode off |

Merge order (fork, each from `origin`, `--no-ff`): fixes2 -> reuse -> palette -> cube, then two
integration commits. retro-agent: `origin/worktree-auditfix` (`b68ed654`), `origin/worktree-tnlreuse`
(`3dccf84d`), `origin/worktree-d3palspeed` (`252b15be`), `origin/worktree-cubeface` (`6e115f6a`), in
that order, on `origin/master` `8cb032c8`. No track failed; none was skipped. The other reuse
branch, `retro3dfx-094-compactfix` (the audit fixes without the switch), was NOT merged - the
instruction was the reuse branch; dropping the switch later means following `impl-tnlreuse.md` 12.4's
list.

| fork commit | what |
|---|---|
| `396356a` | merge `retro3dfx-093-fixes2` (clean) |
| `3eadc45` | merge `retro3dfx-094-reuse`: `fxapi.c` (zbias block + `tnl reuse:` line; auditfix's lod line and `rgl_log_list` win over the reuse track's 0.1.93 lod line and caps loop), `fxtris.c` (the skip block where reuse moved it, with auditfix's counter) |
| `76c8d91` | merge `retro3dfx-094-palette`: `fxapi.c` (`doom3: RETROGL_DOT3PAL=` line; doom3 totals with auditfix's arguments, then combine and d3pal totals), `fxcaps.h` (reuse markers, then the palette's), `fxdrv.h`/`fxsetup.c` (both tracks' counters; the scratch through `fxd3p_col_grow`) |
| `34b2604` | merge `retro3dfx-094-cube`: the `d3why` collision fixed (`FXD3_WHY_D3_UNSERVED` = 7), the one skip block counting all seven reasons, both includes, the doom3 totals line with both tracks' counters (22), then combine / d3pal / cubeface totals |
| `c055c72` | `rgl_log` / `rgl_sync` printf-checked (`fxrlog.h`) |
| `43b2e84` | the `rgl_log_x` / `rgl_sync_x` declarations in `fxdd.c`, `fxddtex.c`, `fxcube.c` printf-checked (the head the final review read; built `be8b587e`) |
| `6477f2c` | final review: a split edge cut from the end its endpoints' VALUES order first (`fxcube.h fxcf_first`) |
| `539789a` | final review: a two-sided split programs the stale raster class at its render start only when the draw's first primitive is that class (`fxsetup.c fxs2_first_class`) |
| `867a435` | final review: the face binner draws its bins before a face draw's raster primitive leaves GL_TRIANGLES (`fxcube.c fxcfLeaveTriangles`, `fxtris.c fxRasterPrimitive`; `fxcf_early` counted) - built `679f8c11` |

## 2. Every ICD switch and its default (0.1.94)

All read once in `fxsetup.c fxDoom3ReadSwitches` (at the first board open) unless noted, logged at
context creation, counted at destruction where they act, declared in `fxcaps.h` (47 markers).

| variable | values | default | since | note |
|---|---|---|---|---|
| `RETROGL_EMULATE` | `0`, `doom3`, `all` | `doom3` | 0.1.93 | which process sees the emulated extensions |
| `RETROGL_DOT3` | `0`, `skip`, `draw`, `vertex` | `vertex` | 0.1.93 | 0.1.94: the vertex mode draws a DOT3 state only for unit 0 MODULATE, no lighting, no R/G/B writes (DOOM 3's bump pass); anything else dropped, counted |
| `RETROGL_DOT3PAL` | `fast`, `0`, `nodl` | `fast` | **0.1.94** | `nodl` is a MEASUREMENT (a wrong picture) - never offer it in the panel |
| `RETROGL_CUBEMAP` | `0`, `skip`, `face` | `skip` | 0.1.93 (`face`: **0.1.94**) | `0` = not advertised (DOOM 3 will not start) |
| `RETROGL_STENCIL2S` | `0`, `1` | `1` | 0.1.93 | 0.1.94: points/lines take the front state once |
| `RETROGL_ZBIAS` | `0`, `1` | `1` | 0.1.93 | 0.1.94: triangles only; never where Glide's bias is x256 (logged, counted) |
| `RETROGL_TNL_COMPACT` | `0`, `1` | `1` | 0.1.93 | 0.1.94: the use-after-free on a failed grow fixed; 64-bit sums |
| `RETROGL_TNL_REUSE` | `0`, `doom3`, `1` | `0` | **0.1.94** | measured no gain on `.124` (`perf_1216/tnlreuse/`) |
| `RETROGL_AA_LOD_BIAS` | `auto`, `-0.5`, `-1.0`, `-1.5`, a number in [-2, 0] | none | 0.1.93 | a NON-ZERO `FX_LOD_BIAS` wins; `FX_LOD_BIAS=0` is unset (the log now says so) |
| `RETROGL_TEXCOMPRESS` | `0`, `game`, `force` | `game` | 0.1.89 (`force`: 0.1.92) | unchanged |
| `RETROGL_COLOR16` | `0`, `1` | `0` | 0.1.90 | unchanged |
| `RETROGL_EXT_SHADOW` | `0`, `1` | `1` | 0.1.88 (on by default since 0.1.89) | unchanged |
| `FX_LOD_BIAS` | a number | unset | - | unchanged |

Creation lines (`C:\retrogl.log`, per context): `doom3: RETROGL_EMULATE=...`, `doom3: RETROGL_DOT3=...
RETROGL_CUBEMAP=... RETROGL_STENCIL2S=... RETROGL_ZBIAS=...`, `doom3: RETROGL_DOT3PAL=...`, (only when
the bias is inexact) `doom3: RETROGL_ZBIAS: ...`, `tnl reuse: RETROGL_TNL_REUSE=...`, `aa lod bias: ...`,
`caps: <47 markers on one line>`. Totals lines at destruction: `doom3 totals` (22 counters), `combine
totals` (only when a combine state went to software), `d3pal totals`, `cubeface totals` (face mode; 18
values since the final review: `N time(s) the bins were drawn early ...`), `tnl reuse totals` (reuse
on), `tnl compact totals`. The final review added no switch: its three fixes correct what existing
paths do (two of them in the opt-in face mode, one a counter).

## 3. What the merge itself changed

Textual conflicts were resolved keeping every track's behaviour; three things only the merge could
get wrong were found and fixed, each with a test that fails on the code before it
(`tests/python/test_icd094_merge_source.py`, 6):

1. **Two drop reasons shared one code.** Auditfix's `*why = 4` (a DOT3 state `fxd3_state_served`
   refuses) and the cube track's `FXD3_WHY_CF_NOTREADY` (4) merged textually: the skip block's first
   branch testing 4 would have taken both - an unserved DOT3 state counted as "faces not stored" or the
   reverse, in a totals line the hardware plan reads. Auditfix's reason is `FXD3_WHY_D3_UNSERVED` (7);
   the test checks every reason given (`fxd3_classify`, `fxCheckIsInHardware`) has its own value and
   its own counter, and fails on git's textual merge, on the name given the cube's value, and on a
   skip block that lost a branch.
2. **Unchecked counters.** Three tracks added counters to the same `doom3 totals` line; after the merge
   it has 22 `%lu` and 22 arguments, and nothing checked the pairing. `rgl_log` / `rgl_sync` and the
   `rgl_log_x` / `rgl_sync_x` declarations are `format(printf, 1, 2)` now (mingw maps it to msvcrt's
   `ms_printf`), so `-Wall` checks every call; the tree has no `-Wformat` warning, a dropped argument is
   reported, and the attribute changes no generated code (the seven affected objects disassemble
   identically with and without it). The test compiles the logging files with
   `i686-w64-mingw32-gcc -Werror=format`, counts conversions against arguments without a compiler, and
   refuses a totals line that lost a counter.
3. **One fix of a shared defect kept.** The palette, reuse and cube tracks each fixed 0.1.93's 1 KB
   `caps:` cut (a multi-line loop, a loop, a 2 KB buffer); auditfix fixed it with `rgl_log_list` (one
   line, no buffer, run over the true table by `test_icd_doom3_source.py`). The release keeps
   `rgl_log_list`; the other three tracks' shape checks now ask for it (each still fails on 0.1.93's
   `char caps[1024]`).

On the retro-agent side, beyond the merges:

- `tests/native/harness/icd_cubeface_real.c` defines `fxd3p_gen` and the auditfix counters: the
  merged `fxddtex.c`/`fxdd.c`/`fxtris.c` reference them, the harness links with unresolved symbols
  ignored, so each was address 0 and the first `fxDDTexDel` (`fxd3p_gen++`) died of SIGSEGV - 38 of its
  39 checks never ran. 39/39 again.
- `test_icd_doom3_source.py` takes both ways a 0.1.94 switch's parser is found (the palette's
  own-header `fxd3pal.h`, the reuse track's history-gated `tnl/t_reuse.h`); its copied trees carry
  `fxd3pal.h`; auditfix's classifier check reads the named reason.
- `tools/d3pal_probe.c` / `tools/tnlreuse_probe.c` draw their DOT3 bump passes as DOOM 3 does (alpha
  written alone, white primary colour): auditfix's gate drops a vertex-mode DOT3 draw that writes R, G
  or B, and both probes' RGBA passes were dropped on the merged build ("24 dropped (a unit-0 env,
  colour mask or lighting ...)") - their first runs FAILED for that reason (`wine_be8b587e/RUNLOG.txt`).
- `tools/tnlreuse_wine.sh` reads the merged `doom3 totals` line (auditfix's point/line clause; the
  rehearsal's parser missed it and failed every DOOM 3 run) - `test_glide3rec_state.py` +1.
- `split_retrogl.py` keeps the caps, `tnl reuse`, `cubeface` and `combine` lines, and whole lines.
- Pins: `fxdoom3_pin.h`, `fxd3pal_pin.h`, `fxcube_pin.h`, `t_reuse_pin.h`, `retrogen_pin.h` are
  byte-identical to the merged fork's headers (the textual merges of the pins and of the fork agreed;
  `fxcolor16`, `fxstatetex`, `fxtexcomp` unchanged).

Cross-track interactions examined at the merge. One was judged sound on a FALSE premise: the cube
binner's depth-bias relax and restore against auditfix's per-primitive `fxSetupZBias` - "the binner
draws triangles only, at the render finish, after `fxRasterPrimitive` set the triangle level". The
finish comes after the buffer's LAST primitive, which need not be a triangle one; the final review found
the defect (section 3b, 1) and nothing had drawn through it. The others stand: hidden cube faces are
freed through `fxDDTexDel` (so the palette generation is bumped) and their palette downloads go through
setup paths that clear `d3palInHw` (`test_icd_d3palspeed_source.py` scans every table writer); reuse
keys before T&L and changes nothing the binner or the palette path reads (Wine: the same stream).

### 3b. The final review (2026-12-16, before `.124`)

An adversarial review of the integration (`43b2e84`, built `be8b587e`) confirmed six findings: three
code defects, one of them found twice, and two gaps in the merge's own guard. Each is fixed on fork
`retro3dfx-094` with a regression test that FAILS on `43b2e84` (run, not argued: each test builds the
same harness over `43b2e84` and requires its defect checks to fail there).

1. **The face binner drew its bins under another primitive's raster state** (cube x auditfix; found
   by two reviewers). `RETROGL_CUBEMAP=face` holds a draw's triangles and drew them at the render
   finish with the Glide state current then. Mesa batches consecutive glBegin/glEnd pairs - and display
   lists - into one vertex buffer and notifies each primitive; auditfix made the cull mode and the
   depth bias per raster primitive (`fxSetupCull` culls GL_TRIANGLES only, `fxSetupZBias` gives points
   and lines no bias). So a buffer `[GL_TRIANGLES, GL_LINES]` drew every binned triangle with
   `GR_CULL_DISABLE` and bias 0 (back faces drawn; a constant polygon offset lost - z-fighting, or a
   GL_EQUAL pass failing against a depth pass drawn with it), and in submission order under GL_EQUAL a
   split piece after a line lost its `FXCF_SPLIT_BIAS` (`fxcf.relaxed` stayed set while the bias
   under it changed). Fix `867a435`: `fxRasterPrimitive` calls `fxcfLeaveTriangles` when a face draw's
   raster primitive LEAVES GL_TRIANGLES, before `raster_primitive`, `fxSetupCull` and `fxSetupZBias`
   change - the bins are drawn under the triangles' state, the relax taken back first - counted
   (`fxcf_early`, in `cubeface totals`; DOOM 3's single-primitive draws read 0). Test:
   `tests/python/test_icd_cubeface_raster_real.py` + `tests/native/harness/icd_cubeface_raster_real.c`
   - the fork's Mesa core, Mesa's own `tnl/t_vb_render.c` and the true `fxtris.c`/`fxcube.c`/`fxdd.c`/
   `fxddtex.c`/`fxtexman.c` RUN on the host, whole vertex buffers through Render.Start / the render
   tables / Render.Finish, the chip's state recorded at every draw: 14 checks; over `43b2e84` the 7
   defect checks fail (cull 0 / bias 0, the EQUAL runs after a line at -600 instead of -616). Not
   added: a guard in `fxRenderFinish` that sets the triangle state again (the other reviewer's fix) -
   with the bins drawn at the transition, a finish under another class finds them empty, and the
   finish-only fix leaves the GL_EQUAL case wrong.
2. **A split edge was cut at the same bits only when both triangles index the same vertices** (cube).
   `fxcube.h fxcf_edge_point` cut an original edge from its lower-ELEMENT-INDEX end; glDrawArrays and
   immediate mode (a consistently wound neighbour lists the edge the other way round at higher
   indices), the glArrayElement loopback, `RETROGL_TNL_COMPACT`'s gather chunks and two draws all give
   separate copies, cut from opposite ends: t against 1 - t, a crack or a double hit along the seam.
   Fix `6477f2c`: `fxcf_first` orders the endpoints by their VALUES (their bits, compared as unsigned;
   the index breaks a full tie, which no cut edge reaches). Test: `tests/native/test_icd_cubeface.c`
   +2 (146,072 mismatches over 49,270 cut points on `43b2e84`'s header; `test_icd_cubeface_source.py`
   builds the file over that header and requires exactly that check to fail).
3. **The two-sided split counted point/line runs that never happened** (auditfix). `fxs2Begin` runs at
   the render start, before the first PrimitiveNotify, so it judged the PREVIOUS draw's raster class: a
   triangles-only split after lines/points took the point/line branch (`grStencilMaskExt(0)` or the
   front state, and `fxs2_prims++`) before the first triangle's notify programmed the back state - the
   pixels right, the count and two Glide calls wrong. `fxs2_prims` is the doom3 totals' `0 point/line
   run(s)` the plan reads; `auditfix_probe`'s S2+S3 (4 real runs) read **8** in `be8b587e`'s committed
   log. Fix `539789a`: `fxs2_first_class` (the first non-empty primitive's class; -1, never `GL_NONE`
   = `GL_POINTS`, for none) - `fxs2Begin` programs the class in force only when it is that class.
   Tests: `tests/python/test_icd_auditfix_walk_real.py` (+8, a third build over `43b2e84` fails the
   four count checks: 2, 2, 2 and 8), `test_icd_doom3_source.py`, and on the built DLL
   `tools/auditfix_wine.sh` (+1: `6 walked twice ... (4 point/line run(s)`).
4. **The merge's guard checked counts, never pairings** (tests). `test_icd094_merge_source.py` had
   distinct codes, distinct counters and conversions = arguments - swapping `fxcm_freed`/`fxcm_skipped`
   (a .124 pass criterion) or the skip block's reasons 1 and 2 passed every test. Now `SKIP_COUNTERS`
   pins each reason to its counter (1 and 2 also where they are set) and `DOOM3_TOTALS` /
   `CUBEFACE_TOTALS` pin every label of the two totals lines to its argument; each fails on those swaps.
5. **The merge's guard decided whether to run by the name its first check guards** (tests). It looked
   for `FXD3_WHY_D3_UNSERVED` in `fxdrv.h` and otherwise fell through to the shared clone: run by hand
   on a release tree that lost a counter (the define moved to `fxdoom3.h`) and on a cube-track tree that
   lost one, the file as it was PASSED every check by reading the other clone. Now the tree is chosen by
   existence only, the 0.1.94 checks are gated on its history (`icd_fork_history.py INTEGRATION_094` =
   `43b2e84`), and the conversion scan runs on any tree; `test_icd_fork_history.py` runs both scenarios
   end to end and requires the failures.

**Left open (cross-track, documented, not changed):** with `RETROGL_CUBEMAP=face` in a 16-bit context
that `FX_GLIDE_BPP=32` promoted (Glide's bias x256, found by the auditfix group), the binner's GL_EQUAL
relax of 16 steps becomes 4,096 - not on `.124`'s 32-bit modes; the face mode is opt-in.

## 4. The build

`echo 93 > voodoo-cleanroom/.buildnum && MESA_LOG=/tmp/mesa_icd094r.log bash voodoo-cleanroom/build-mesafx-retail.sh`
(`.buildnum` restored), fork **`867a435`**: **`679f8c11698314beb68d59cc5643b8fb`**, 2,867,356 bytes,
`GL_VERSION` `1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.94]` - the DLL to deploy. Against r10 `def82204`
(`tools/pe_compare.py`): imports 189 -> 190 (`msvcrt.dll!memcmp`, the reuse track's; msvcrt on Windows
98/XP exports it), exports identical (967), **0 SSE2+ instructions** (the box's Athlon XP has none).
Against the release candidate `be8b587e` (fork `43b2e84`): imports and exports identical, 0 SSE2;
`.text` 4,288 bytes SMALLER - `fxRasterPrimitive` now calls into `fxcube.c` and gcc no longer inlines
it at its 80 call sites (`fxRenderPrimitive` and the unfilled-polygon branches of the rasterizer
templates; `objdump -d`): `fxtris.o` 102,484 -> 97,708 bytes, `fxcube.o` +256, `fxsetup.o` +104,
`fxapi.o` +144; it runs only when a draw's raster primitive changes. The build log's 284
warnings are the same set as `be8b587e`'s and r10's (81 distinct, no new one, no `-Wformat`).

## 5. How it was checked (off-box)

**The reviewed build (`867a435`, `679f8c11`)** - the integration's checks below were made on
`43b2e84`/`be8b587e`; after the review's three fixes:
- **Native**: all 117 `tests/native/test_*.c` pass as `run_all.sh` builds them (true headers from this
  checkout's clone; `test_icd_cubeface.c` 18/18 with the two new checks).
- **Python, the ICD/fork set** (as below): **615 pass, 2 fail** - the two capability-list fit gates
  (section 7), nothing else. The review's own: `test_icd_cubeface_raster_real.py` (29),
  `test_icd_auditfix_walk_real.py` (57), `test_icd_cubeface_source.py` (+3), `test_icd094_merge_source.py`
  (10), `test_icd_fork_history.py` (20), each with its run over `43b2e84` failing where it must.
- **ASan/UBSan**: the six real-driver harnesses (`test_icd_cubeface_raster_real`,
  `..._auditfix_walk_real`, `..._cubeface_real_driver`, `..._stencil_popattrib_real`,
  `..._cube_store_real_mesa`, `..._compact_real_mesa`: 197 tests) pass built with an ASan/UBSan `CC`;
  the only report is Mesa core's own `texstore.c` `PACK_COLOR_8888` shift of a byte into bit 31 (Mesa
  6.2, not driver code); `test_icd_cubeface.c` clean.
- **Wine, on `679f8c11`** (`vcr-kmd/evidence/perf_1216/icd094/wine_679f8c11/`, against r10): all three
  PASS - `auditfix_wine.sh` with its new S2+S3 check (**`6 walked twice over one transform (4
  point/line run(s)`**; `be8b587e`'s committed log reads 8), `d3pal_wine.sh`, `tnlreuse_wine.sh`.
- Not re-run: the full `run_all.sh` (started, stopped at 11 % of its python part: the host's load
  average was ~240 and the review changed only the ICD tests, the fork, `tools/auditfix_wine.sh` and
  docs - every test file it touched ran, with the whole ICD/fork set and every native test; the
  integration's full run is below).

**The integration (`43b2e84`, `be8b587e`):**

- **Native**: all 117 `tests/native/test_*.c` built and run as `run_all.sh` does (`gcc -std=c11 -O0 -g
  -Wall -I<tests/native> -I<tests/native/stubs>`, run from the repo root), the decision headers from
  the merged clone: **117 pass**. (Run from `tests/`, `test_autoupdate_version` fails - it opens
  `agent/src/autoupdate.c` relative to the working directory - on `origin/master` too: a runner
  artefact, not a defect.) The ten `test_icd_*.c` also pass under `-fsanitize=address,undefined`, and
  so do the five real-driver harnesses (`test_icd_cubeface_real_driver`, `..._auditfix_walk_real`,
  `..._stencil_popattrib_real`, `..._cube_store_real_mesa`, `..._compact_real_mesa`: 138 checks) built
  with `CC` set to an ASan/UBSan gcc.
- **Python, the ICD/fork set** (`test_icd*.py`, `test_3dfxctl*.py`, `test_v56k_bench.py`,
  `test_readme_lists_every_test.py`, `test_glide3rec_state.py`, `test_icd_fork_history.py`): 546 pass,
  0 skip, 2 fail - every test passes but the two capability-list fit checks
  (`test_icd_caps_fit_panel.py::test_the_checkout_table_fits_the_panel_with_room_to_spare`,
  `test_icd_cubeface_source.py::test_the_marker_table_still_fits_the_panels_capability_list`), which
  fail BY DESIGN against master's panel 2.3.0 (47 markers, 1,561 bytes > 1,536) and pass against panel
  2.4.x's `ctl_logic.h` (checked by substituting `origin/worktree-panel24`'s file). Section 7.
- **Wine, on the built DLL** (`vcr-kmd/evidence/perf_1216/icd094/wine_be8b587e/`, each against r10
  `def82204`): `auditfix_wine.sh` - every check passes and r10 shows every defect; `caps:` is one line of
  47 markers. `d3pal_wine.sh` - PASS: `fast`, `fast` named and `0` give the same vertices and the same
  card-side palette at every draw in both `RETROGL_DOT3` modes, equal to r10 except the two fixed steps
  (constant light, own palette rewritten), vertex-mode downloads 20 (`fast`) against 26 (`0`), `nodl`
  visibly different. `tnlreuse_wine.sh` - PASS: the vertex stream and the Glide state the same with
  reuse off/on/`doom3`, and r10's with reuse off; under `RETROGL_DOT3=skip` only a palette no draw
  samples differs (170 of 2,095 draws), checked draw by draw; reuse counted as expected (59/24/34/2/0/1).
- **Full suite** (`bash tests/run_all.sh` in the worktree, 17 min 42 s on the loaded host): python
  6,154 passed, 103 skipped, 3 failed; native 117/117; retro-3dfx native, DOS (162), dashboard (64 + 68),
  PXE and the staged-library validator (181 titles, DEPLOYABLE, 7 warnings) pass but for one PXE check.
  The four failures:
  - `test_icd_caps_fit_panel.py::test_the_checkout_table_fits_the_panel_with_room_to_spare` and
    `test_icd_cubeface_source.py::test_the_marker_table_still_fits_the_panels_capability_list` - this
    release's 47 markers against master's panel 2.3.0 (section 7); new with the merge, by design;
  - `test_patch_favourites.py::test_an_ioquake3_that_never_ran_is_not_seeded` - fails the same on
    `origin/master` `8cb032c8` alone (pre-existing, not ICD);
  - `tests/test_pxe_drivers.py` "every preference directory is also in DevicePath" - fails the same on
    `origin/master` `8cb032c8` alone (pre-existing, not ICD).

## 6. The `.124` test plan (the lead)

Everything is in `vcr-kmd/evidence/perf_1216/icd094/`: `run_icd094.sh` (checks both DLL md5s first),
`cells_icd094.json` (round A, 12 cells), `cells_icd094_r10ref.json` (round B, 7 cells),
`cells_icd094_face.json` (round C, 7 cells). `RETROGL_CUBEMAP=face` - the one new RENDERING path never
run on silicon (the cube review found no freeze risk) - runs LAST, so a failure there can cost only the
face data.

**Setup.** `.124`, V5 6000, cfg 5 (4 chips, no AA), our whole stack (vcr-kmd, h5 Glide `104fa84`,
system32 `glide3x.dll` md5 `0fa2da0a`), the ICD as the SYSTEM ICD (`V56K_CLEANROOM_ICD`), stock
`DOOM3.exe` 1.3, `timedemo demo1 usecache`, Low spec, 32-bit, vsync off, one clean `safe-reboot.py`
boot for round A (the round reboots), everything after it in the same boot. Check activation first,
as always. **Do not open the 3dfx Control Panel 2.3.0 with this ICD installed** (section 7). Every
DOOM 3 arm of rounds A and C states `RETROGL_DOT3PAL` and `RETROGL_TNL_REUSE` (the bench's
`ICD_ENV_PINS` does not carry these two new switches).

**Round A - this ICD (`679f8c11`), one clean boot:**

| cell | res | switches | for |
|---|---|---|---|
| `d3_warm` | 640x480 | bump ON (`image_useNormalCompression 1`), defaults | warm-up (not counted) |
| `d3_bump_640` / `_b` | 640x480 | bump ON, `DOT3PAL=fast` (the release default) | A-B-A-B against `pal0` |
| `d3_bump_640_pal0` / `_b` | 640x480 | bump ON, `DOT3PAL=0` (0.1.93's palette policy) | the palette speed-up |
| `d3_skip_640` | 640x480 | bump ON, `DOT3=skip` | the reuse/compaction audit arm (0.1.93 r4/r8 read 13.3/13.2; round B measures r10) |
| `d3_default_640` | 640x480 | DOOM 3's default normal maps (per-vertex term alone) | r10 read 12.4 (round 6) |
| `d3_bump_640_nodl` | 640x480 | bump ON, `DOT3PAL=nodl` | MEASUREMENT (wrong picture): what the remaining downloads cost |
| `d3_bump_1024` | 1024x768 | bump ON, `fast` | r10 read 9.4 (round 6) |
| `d3_bump_1024_pal0` | 1024x768 | bump ON, `0` | |
| `q3_warm`, `q3_1024` | 1024x768x32 | Quake III four, `r_ext_compressed_textures 0` | every-process changes neutral (r10 ~121-122) |

**Round B - r10 (`def82204`), same boot, `--no-reboot`, `V56K_ALLOW_ICD_DOWNGRADE=1`:** `d3_r10_warm`,
`d3_r10_bump_640`, `d3_r10_skip_640`, `d3_r10_default_640`, `d3_r10_bump_1024`, `q3_r10_warm`,
`q3_r10_1024` - the same-boot reference for the round-A arms.

**Captures** (`d3shots_093.py`, frames 300/900/1500, each keeping `C:\retrogl.log`): `icd094_def`,
`icd094_pal0`, `icd094_skip`, `icd094_reuse` (`RETROGL_TNL_REUSE=doom3`: its totals line), `icd094_nodl`,
then `icd094_face`; `split_retrogl.py` on the last download prints the six process blocks in that
order (`shots/icd094_totals.txt`).

**Round C - this ICD again, same boot (`cells_icd094_face.json`):** `d3_face_warm`, then
`d3_bump_640_face` / `d3_bump_640_c` / `d3_bump_640_face_b` / `d3_bump_640_c_b` (face A-B-A-B against
the defaults) and `d3_bump_1024_face` / `d3_bump_1024_c`. Then r10 is staged as the system ICD again
and read back.

**Pass criteria.**

- *Stability*: every cell completes; no freeze; each DOOM 3 block in the log ends with
  `fxMesaDestroyContext: done`.
- *Speed* (estimates, not measured): `d3_bump_640` >= `d3_bump_640_pal0` (palette track: about 2 %);
  `d3_bump_640` >= round B's `d3_r10_bump_640` (11.6 on r10 in round 6); `d3_skip_640` and
  `d3_default_640` within noise of, or above, their r10 arms; round C's `face` arms within noise of its `_c` arms; Quake III
  within noise of r10. If `fast` = `pal0` within noise, the palette build was not the bottleneck;
  `nodl` then shows what the remaining downloads cost.
- *The ICD's lines* (captures' log): `caps:` ONE line, 47 markers, ending
  `RETROGL_DEFAULT:RETROGL_DOT3PAL=fast`; `doom3: RETROGL_DOT3PAL=fast`; `tnl reuse: RETROGL_TNL_REUSE=0
  - off` (the reuse capture: `doom3 - on (this process is in RETROGL_EMULATE's scope)`); no
  `RETROGL_ZBIAS:` inexact line on the 32-bit modes. `doom3 totals`: `0 kept the last palette`, `0
  dropped (a unit-0 env, colour mask or lighting ...)` (DOOM 3's bump pass passes the gate - a non-zero
  count here means a real DOOM 3 state the vertex mode drops: report the count), `0 with a primary colour
  that is not white`, `0 point/line run(s)` (since the review a run that really happened - DOOM 3
  draws no lines or points in a split; `be8b587e` could count a phantom one after any line or point
  draw), `0 left to the per-triangle path`, `cube object(s) freed`
  (non-zero if DOOM 3 deletes cubes while the context lives), `DOT3-state change(s) raised the texture
  setup themselves` 0 or small. `d3pal totals`: for `fast`, sent = built - `built but not sent`, and
  fewer sent than `pal0`'s (the difference about `fast`'s flat keeps plus its built-but-not-sent; the
  demo drifts); for `pal0`, built = sent; `0 with one constant light vector` in both.
  `cubeface totals` (the `face` capture): cube draws drawn about equal to the `def` capture's `cube draw(s) dropped` (`RETROGL_CUBEMAP=skip` drops them), splits
  and pieces non-zero, every drop 0 or explained, `0 of a paletted cube`, `0 time(s) the bins were drawn
  early` (DOOM 3's cube draws are single-primitive GL_TRIANGLES; a non-zero count means a face draw went
  on to points or lines - report it); its `doom3 totals ... cube draw(s) dropped` ~0. `tnl reuse
  totals` (reuse): keyed > 0, reused > 0, no `[COUNTS DISAGREE]`.
- *Pictures* (`compare_shots.py` and by eye; the demo drifts a few frames): `def` and `pal0`
  indistinguishable from each other and from round 6's r10 bump captures, the player's hand and weapon
  lit; `face` shows the cloudy sky through the windows and the glass reflection where `def` shows
  nothing, with no speckles or holes in the sky, no bright pixels along the edges of the additive glass,
  no mirrored or rotated sky; `skip` as 0.1.93's skip captures (`perf_1215/doom3_093/shots/r5_skip_*`; no r10
  skip capture exists) - look hardest at the PALETTED surfaces drawn right after a dropped bump pass
  (the one state Wine saw differ, unsampled there); `reuse` the same as `def`;
  `nodl` visibly wrong (expected).

**Box time**: about 2.5-3 h (round A ~65 min, round B ~35 min, captures ~35 min, round C ~40 min).
If shorter is needed, in this order of value: round A's 640x480 A-B-A-B (+ warm) and round B's
`d3_r10_bump_640`, the `def` and `face` captures, round C's 640x480 pairs, then the rest.

**Optional, supervised**: `auditfix/auditfix_probe.exe C:\WINDOWS\system32\retroicd.dll` at the console
with `RETROGL_EMULATE=all` (AA disarmed: it reads the stencil back through the LFB) - expect `CHECK ok`
for S2/S3 (lines/points 0x81) and the S4 pop queries, and in `C:\retrogl.log` `two-sided stencil
draws 6 walked twice over one transform (4 point/line run(s)` (the review's count; `be8b587e` read 8);
its on-hardware mode has never run, so treat a
FAIL as a probe question first. The AA LOD-bias log check (`FX_LOD_BIAS=0`, `RETROGL_AA_LOD_BIAS=auto`,
cfg 7) needs its own clean boot.

## 7. Landing

**Done 2026-12-16** (retro-agent branch `worktree-land094`: `worktree-icd094` and `worktree-panel24` merged
on `origin/master` `2cd6e6bf`): 1 - panel 2.4.2 lands in the same push, `tests/native/fxcaps_pin.h`
re-pinned to `867a435`'s `fxcaps.h`, the three 0.1.94 ICD lines gone from `PENDING_MARKERS`, both fit
checks pass; 2 and 3 - fork master and the shared clone are fast-forwarded to `867a435` in the push
step; 5 - the `.124` rows are in `docs/v56k-benchmark-plan.md` (resume point 2026-12-16 21:30), the
CHANGELOG entry and `voodoo-cleanroom/README.md` sections 1 and 15.2, and `retro-3dfx/FINDINGS.md`
carries the hardware result. `voodoo-cleanroom/.buildnum` reads 94 on master, as every ICD landing
records its own number (the build was made from 93 and restored it, section 4): the next build stamps
0.1.95, never a second 0.1.94. The steps as planned:

1. **Panel first.** The release declares 47 capability markers (1,561 bytes); panel 2.3.0 - the one on
   the share, so the one `.124` gets through `fxpanel_ensure` - holds 1,536 and then offers NO gated
   choice (`RETROGL_DOT3=skip` among them). Land and publish panel 2.4.x (`worktree-panel24`:
   `CTL_CAPS_MAX` 8192, an overflow kept partial and reported) before this ICD is anyone's system ICD
   with the panel in use. Until it is on master, `test_icd_caps_fit_panel.py` and the cube fit check fail
   - correctly. When both land, re-pin panel 2.4.x's `tests/native/fxcaps_pin.h` to this `fxcaps.h`
   (its `test_icd_caps_source.py` (e) compares them) and drop its `PENDING_MARKERS` entries for
   `RETROGL_CUBEMAP=face` and `RETROGL_TNL_REUSE` (the markers are then in the checkout).
2. **Fork**: fast-forward (or merge) fork `master` to `retro3dfx-094` (`867a435`, the reviewed head;
   `43b2e84` was the release candidate); the history-gated tests (`tests/python/icd_fork_history.py`:
   the reuse/audit guards and, since the review, `test_icd094_merge_source.py` on `INTEGRATION_094`)
   recognise merges and fast-forwards, not a squash with a new message. The review's failing-first runs
   (`test_icd_cubeface_raster_real.py`, `test_icd_auditfix_walk_real.py`, `test_icd_cubeface_source.py`)
   read `43b2e84` from the clone's history and skip loudly without it - keep it reachable (a
   fast-forward does).
3. **The shared clone** (`/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl`,
   at `26d6ee5`) must move to the merged head in the same step as this branch lands on retro-agent
   master: the native tests compile its true headers and the pins must equal them.
4. **retro-agent**: rebase `worktree-icd094` on `origin/master`, re-run the ICD set and `run_all.sh`,
   push to master (CLAUDE.md). `voodoo-cleanroom/README.md` section 15 still needs its 0.1.94
   paragraph (the README rewrite was running; not touched here).
5. **After `.124`**: record the rows in `docs/v56k-benchmark-plan.md`, the CHANGELOG 0.1.94 entry's
   "NOT yet on hardware", and `retro-3dfx/FINDINGS.md` (the tracks' entries are on branches
   `findings-icd094-palette` `9f7ec8a` and `findings-icd094-reuse` `5c8a199`, the integration's on
   `findings-icd094-integration` `0cf8bf0` and the final review's on `findings-icd094-review` `a32a227`
   (on top of it), not master).
