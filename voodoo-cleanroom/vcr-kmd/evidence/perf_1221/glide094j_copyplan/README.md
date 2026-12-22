# h5 Glide COPYPLAN (094j) for the Voodoo 5 6000 (.124), 2026-12-21

> **Outcome (2026-12-21): the gate ran on .124. COPYPLAN is neutral (RtCW +0.8 %, inside its own spread; every other title equal) and is NOT adopted.** See "Result on .124" below. The rest of this page is the candidate as written before the run.

**Clean-room lane. A candidate: built and tested on the host, not run on the card, not deployed.**
Candidate h5 Glide `glide3x_h5_094j_copyplan_c_71b714bf.dll` (C triangle-setup build, md5
`71b714bf`). Fork `voidsstr/retro3dfx-glide`, branch `retro3dfx-094j-copyplan`, commit `de073c8`, on
`retro3dfx-094i` `2b5366c` (0.94g + TLSFAST + ENV-ONCE + TRILIST). The DLLs in this folder are **not
committed**. The gate (`run_gate.sh`) was dry-run only when it was written. **The coordinator reviewed it on
2026-12-21, set its cells to an ABBA order and made it READY** (`../QUEUE.txt` lists this folder), so
`queue_main_1221b.sh` runs it when the queue reaches it.

## Result on .124 (2026-12-21 22:30-23:22): neutral, NOT adopted

> **Correction (2026-12-22): the UT99 row compared 0.94g with 0.94g.** UT99 reaches Glide 3 through
> g2on3, which loads it by full path from system32 and never from the game's folder (`g2on3.c`
> `g3_open`). So neither arm loaded 094j: both ran system32's 0.94g `d2c099dc`, and the md5 the bench
> printed for those cells is the file it staged. The generic plan was never measured. Every other row
> stands: the ICD loads the copy beside the exe. Found by `../ue1prof2/`'s module check; details in
> `../glide094i/README.md` "Correction".


The gate ran in full: 57 cells, one clean cfg 5 boot, every cell loaded 71b714bf, and only the off
cells carried `FX_GLIDE_COPYPLAN=0` (`ab_summary.txt`, `round.log`, `run_gate.log`). The box was left
as found (`box_state_after.txt`).

| title | off (`FX_GLIDE_COPYPLAN=0`) | on (the plan) | on/off | pairs on > off |
|---|---|---|---|---|
| RtCW 1024x768x16 | 100.7 / 101.4 / 101.6 / 98.8 / 101.4 | 100.3 / 100.6 / 102.1 / 101.6 / 103.4 | +0.81 % | 3 of 5 |
| TSE 1024x768x32 | 51.3 / 51.4 / 51.4 | 51.3 / 51.2 / 51.3 | -0.19 % | 0 of 3 |
| Quake III 16-bit | 154.4 / 154.3 / 154.2 | 154.4 / 154.2 / 154.5 | +0.04 % | 1 of 3 |
| Quake III 32-bit | 122.1 / 122.0 / 122.0 | 122.2 / 122.0 / 122.0 | +0.03 % | 1 of 3 |
| CS 1.6 | 105.5 / 134.3 / 133.8 | 133.4 / 133.7 / 134.5 | see below | 2 of 3 |
| Quake II 32-bit | 172.2 / 172.6 / 172.5 | 172.8 / 172.6 / 172.3 | +0.08 % | 1 of 3 |
| UT99 Glide 16-bit | 65.4 / 65.2 | 65.3 / 65.0 | -0.22 % | 0 of 2 |
| DOOM 3 640x480x32 | 12.2 / 12.2 | 12.2 / 12.2 | 0 % | 0 of 2 |

- **RtCW, the cell the plan was built for, moved +0.8 %, within its own run-to-run spread**
  (98.8-101.6 in the off arm alone). Every other title is equal.
- **CS 1.6's first off cell (105.5) is the warm-up drift, not the arm.** CS climbs with run order on
  this box (51.5 -> 84.4 -> 105.5 -> 133-134 here); after it settles, the arms are equal.
- **Why so little:** `__grDrawTriangleList` is store-bound. The plan removes the per-float walk of
  `tsuDataList`, but the CPU still waits on the same bytes going out over PCI at ~230 MB/s
  (`../rtstk/README.md`; `voodoo-cleanroom/docs/research/v5-1221/host-fifo.md`). Fewer instructions
  around the same stores buy nothing measurable.
- **Decision: not adopted.** The fork branch `retro3dfx-094j-copyplan` stays as a record; 094i stays
  the Glide candidate.

## Why

Every packet-3 vertex is x, y, then one 32-bit word for each entry of `gc->tsuDataList`, a list of
byte offsets ended by a 0 (`GR_DLIST_END`). 3dfx's C setup walks that list for every float of every
vertex.
- **RtCW 1024x768x16** (`../../perf_1219/cull/README.md`): `_internal_trisetup` has 365 of the 2,156
  samples in the frame-gated reference profile. 58 % of them are in its three per-vertex loops, about
  9.8 % of the frame. The loop is at `6e472f10..6e472f24` in `glide3x_h5_094g_c_d2c099dc.dll`:
  `movss (%edx,%ecx,1)`, `mov (%esi),%ecx`, `add`, `movss`, `test`, `jne`. That is one load of the
  next offset and one data-dependent branch per float.
- **3dfx's asm (3DNow!) setup has no such loop.** It measured RtCW 1024x768x16 +4.2 % over the C
  build (`../../perf_1220/asm_rtcw/README.md`: means 96.9 and 101.0, pairs +4.4, +6.4, +1.9 %), but
  the asm build cannot take TRILIST's list path.
- **TSE** (`../../perf_1220/envonce/prof_tse_envonce.report.txt`): `_internal_trisetup` 4.7 % and
  `_grDrawVertexList` 1.4 % of the samples.
- **RtCW 1024x768x16 is the largest same-box gap.** In one boot, over our C Glide, our ICD ran 101.4
  fps and Wicked3D's 118.0 (`../../perf_1219/rtcw/README.md`, both with bilinear and compressed
  textures).

## What it changes

**The plan is built where the list is built.** `_grRebuildDataList` (`gglide.c`) is the only writer
of `tsuDataList`. After it writes the list's terminating 0 and the vertex sizes, it calls
`h5cpBuild(&gc->copyPlan, gc->tsuDataList, _grCopyPlan)` (`h5copyplan.h`). The plan holds x (0), y (4)
and each list entry up to the first 0, as byte offsets, plus a kind:

| kind | the words, by byte offset in the vertex | what copies it |
|---|---|---|
| `ICD_T1` | x y argb z w s0 t0: 0 4 16 8 12 20 24 | a fixed straight-line copy |
| `ICD_T1Q` | x y argb z w q0 s0 t0: 0 4 16 8 12 28 20 24 | a fixed straight-line copy |
| `ICD_T1F` | x y argb z fog w s0 t0: 0 4 16 8 44 12 20 24 (Wfbi from the fog coordinate, W0 from q) | a fixed straight-line copy |
| `ICD_T2` | x y argb z w s0 t0 s1 t1: 0 4 16 8 12 20 24 32 36 | a fixed straight-line copy |
| `GENERIC` | any other list (Glide 2 games through g2on3, the ICD's specular pass, ...) | one jump into an unrolled copy of exactly that many words, offsets from the plan, no data-dependent branch |
| `NONE` | `FX_GLIDE_COPYPLAN=0`, or a list longer than 14 entries (none is built: the longest is 12) | 3dfx's loop |

The four ICD layouts are our ICD's packed-colour vertex (`retro3dfx-gl` `fxglidew.h`,
`FX_PACKEDCOLOR`: x 0, y 4, ooz 8, oow 12, argb 16, s0 20, t0 24, q0 28, s1 32, t1 36, q1 40, fog 44).
A layout is an ICD kind only when every offset matches. The plan is 72 bytes: the kind, the word
count and 16 offsets.

**The consumers copy from the plan.** Each keeps 3dfx's loop, unchanged, as its `H5CP_KIND_NONE` branch:
- `internal_trisetup` (`gxdraw.c`), its packet-3 C path: the three per-vertex loops;
- `_grDrawTriangleList` (`gxdraw.c`, TRILIST): the loop over a packet's surviving vertices;
- `_grDrawVertexList` (`gstrip.c`): strips and fans in window coordinates.

Room checks, packet headers and the `fifoPtr`/`fifoRoom` bookkeeping are 3dfx's own, around the copy.
The copy moves 32-bit integers (a `may_alias` word) in ascending order, so every word reaches the FIFO
bit for bit, NaN and denormal patterns included.

**What is left alone, and why** (`tests/python/test_h5_glide_copyplan.py` holds this table to the
source, line count by line count):

| walker | verdict |
|---|---|
| `gdraw.c` `_grDrawPoints`, `_grDrawLineStrip` | left: points and lines expand each vertex into a quad's corners |
| `gdraw.c` `_grDrawTriangles_Default` | left: `drawTrianglesProc`, reached only from the AA paths (`gaa.c`) and `_vptrisetup_cull` (clip coordinates). Non-AA window-coordinate `GR_TRIANGLES` takes TRILIST, or `grDrawTriangle` when TRILIST is off: both converted |
| `gaa.c` (every AA path) | left: edge vertices are computed, not copied |
| `gstrip.c` `_grDrawVertexList`, clip coordinates | left: every word is scaled by 1/w (`TRI_VP_SETFS`) |
| `fxcmd.h` clip-coordinate macros | left: as above |
| `gxdraw.c` `internal_trisetup`, `FAST_C_CLIP` and non-packet-3 paths | left: not built here |
| `xdraw2.inc`, `xdraw3.asm` | left: the asm build (`USE_X86`) |
| `gxdraw_ppc.c`, `gstrip_ppc.c`, `ppcdraw2.inc`, `xdrawppc.inc` | left: PowerPC, not built |
| `gglide.c`, `fxglide.h`, `fxgasm.c`, `distrip.c` | not walkers: the writer, the field, an asm offset, a comment |

**Only the C packet-3 release build gets the plan.** The gate is `GLIDE_USE_C_TRISETUP &&
GLIDE_HW_TRI_SETUP && GLIDE_PACKET3_TRI_SETUP && !FAST_C_CLIP && !GDBG_INFO_ON`.
- The asm build (`USE_X86=1`) does not define `GLIDE_USE_C_TRISETUP`, so it is unchanged.
- `DEBUG=1` keeps 3dfx's loops. Its `TRI_ASSERT` counts every `TRI_SETF`, so a plan there would fail
  the assert.

The plan is the last field of `GrGC`, so no other field moves.

## The switch

`FX_GLIDE_COPYPLAN`, **on by default**. It is read once, in `_GlideInitEnvironment` (gpci.c). That
runs from `grGlideInit` and only once per process (`_GlideRoot.initialized`).
- `GETENV` is `hwcGetenv` (minihwc.c): the process environment first, then the HKCU and then the
  HKLM Glide key.
- Only exactly `"0"` turns it off. Unset, `"1"`, `"2"`, `"00"`, `""`, `" 0"`, `"0 "` (a trailing
  space) and `"off"` all leave it on. v56k_bench writes `set NAME=VALUE` lines with nothing after
  the value.
- Off, every plan is `H5CP_KIND_NONE` and each consumer runs 3dfx's loop.
- The GCs live in the global `_GlideRoot`, so each starts zeroed: kind NONE and an empty list, which
  is 3dfx's behaviour. The list and its plan are rebuilt together by `_grUpdateParamIndex`. That
  runs from `_grValidateState` whenever the state is invalid, before a draw uses the list. `grHints`,
  `grDepthBufferMode` and `grGlideSetState` also call it directly. The plan is not part of the saved
  `GrState`, so `grGlideSetState` rebuilds it with the list.

## Fork

`voidsstr/retro3dfx-glide` `retro3dfx-094j-copyplan`, **pushed**. One commit:
`de073c8d3c712871efc08f39c6ef25987d15c8a0` "h5: COPYPLAN - the C triangle setup copies each vertex
from a plan, not by walking tsuDataList per float", on `2b5366c`.

It changes 6 files under `glide3x/h5/glide3/src/` and adds 278 lines (removes none): `h5copyplan.h`
(new, 221), `fxglide.h` +16, `gxdraw.c` +18, `gstrip.c` +14, `gpci.c` +6, `gglide.c` +3. Every added
line carries `[retro3dfx COPYPLAN]` or sits inside a marked `#if GLIDE_COPYPLAN` block. No
build-stamp commit was needed. After the build, the fork worktree
(`voodoo-cleanroom/build/cand-copyplan/build/retro3dfx-glide`) is clean, apart from one untracked
build output (`glide3x/h5/lib/glide3x_us.def`, not committed). `git ls-remote` shows the branch at
`de073c8`.

## Build

`bash voodoo-cleanroom/build/cand-copyplan/build-stack.sh voodoo-cleanroom/build/cand-copyplan/build --h5-only`.
Toolchain: mingw `i686-w64-mingw32-gcc` 13, `-O2 -ffast-math -march=pentium3 -mtune=pentium3
-mfpmath=sse` (`build-stack.sh` `GLIDEOPT`). The asm variant adds `USE_X86=1 USE_3DNOW=1 USE_MMX=1
USE_SSE=1`.

The build gives 95 warnings: 48 in the C build, 47 in the asm build. None comes from COPYPLAN:
- the C build's warnings are exactly the asm build's, plus one on 3dfx's own `gstrip.c:188`,
  unchanged from 2b5366c;
- the asm build compiles none of COPYPLAN;
- no warning is in `h5copyplan.h` or on an added line.

| file | md5 | bytes | PE stamp |
|---|---|---|---|
| `glide3x_h5_094j_copyplan_c_71b714bf.dll` (C setup, **the one to gate**) | `71b714bfae252d9df4075dcbbfcc12b3` | 1,115,548 | `0x6b29a858` 2026-12-21 22:29:44 UTC |
| `glide3x_h5_094j_copyplan_x86_c5f53b8a.dll` (asm setup) | `c5f53b8ae12a7776d5e0a61bc714e6de` | 1,175,022 | `0x6b29a861` 2026-12-21 22:29:53 UTC |

**Function by function against 094i** (`877684c2` / `12dc3edb`; disassembly with every in-image
address normalised):
- **C build:** 596 functions in each. Five change code:

  | function | instructions, 094i -> 094j |
  |---|---|
  | `_GlideInitEnvironment` | 3772 -> 3782 |
  | `_grRebuildDataList@0` | 194 -> 285 |
  | `_internal_trisetup.isra.0` | 224 -> 420 |
  | `_grDrawTriangleList@16` | 216 -> 424 |
  | `_grDrawVertexList@20` | 445 -> 654 |

  Ten more differ in one constant each, `sizeof(GrGC)`: `0x973c` -> `0x9784` (+72 bytes, the plan).
  They are `DllMain`, `_grSstDetectResources`, `grDeviceQuery`, `grGet`, `grGlideShutdown`,
  `grSstSelect`, `grSstVidMode`, `grSstWinOpenExt`, `grSurfaceCreateContext` (5 places) and
  `grSurfaceReleaseContext`. No other function changes, so no other GC field moved.
- **No `h5cp*` symbol and no call to one:** every copy is inlined. In `internal_trisetup` the T1Q
  branch is a three-pass loop of eight load/store pairs, then one `fifoPtr` update (`+0x64` = header
  + 3 x 8 words).
- **asm build:** 1050 functions, **0 changed**.

## Host tests (all on the dev host, nothing on the card)

| test | what it proves | result |
|---|---|---|
| `tests/native/test_glide_copyplan.c` (with the pin `tests/native/h5copyplan_pin.h`) | For every list the rebuild can produce, the plan writes exactly the words 3dfx's loops write, in the same order, to the same FIFO positions, nothing before and nothing after (guard words compared), and returns the same FIFO pointer. The lists come from a C copy of `_grRebuildDataList`'s list code, and the loops (internal_trisetup's, TRILIST's and _grDrawVertexList's) are written out from the source; the FIFO harness below runs the real ones. The states: all 256 subsets of the eight `STATE_REQUIRES_*` paramIndex bits x float or packed colour x depth float x window or clip x fog coordinate x q0 x q1 (16,384 states). The layouts: 43 (the ICD's, its specular pass, Glide 2's `GrVertex`, and 40 random). Each distinct list is copied with 1 to 15 vertices (1, 2, 3 and 15 on the random layouts) of random data with NaN, signalling-NaN, infinity, denormal and -0 patterns. Also: the ICD kinds; a layout is a kind only when every offset matches; the plan never reads the list while it copies; it stops at the first 0, as 3dfx's loop does; lists of 15 or more entries are left to 3dfx; only "0" turns it off; off is 3dfx's loop. | **8/8, rc 0, 0.14 s, 0 warnings**: 704,512 states, 59,478 distinct lists. Plans by kind: generic 704,284, icd-t1 96, icd-t1q 30, icd-t1f 6, icd-t2 96. Longest list 12 |
| `tests/python/test_h5_glide_copyplan.py` | The pin is the fork's header byte for byte. Only the 6 files change. Removing the marked lines and blocks gives 2b5366c's files back byte for byte. The walker table above. Each converted consumer's NONE branch is 2b5366c's loop, verbatim. The build gate. The plan is the GC's last field. The switch is read once, in `_GlideInitEnvironment`. The plan is built only in `_grRebuildDataList`, after the terminator, and nothing writes the list after it. `h5cpEnvOn` from the branch, compiled and run. **The FIFO harness**, below. | **9 passed, rc 0, 1.2 s** |

**The FIFO harness** (in the python test) compiles the branch's **real** code on the host:
`_grRebuildDataList` (gglide.c); gxdraw.c's whole `#if GLIDE_USE_C_TRISETUP` region (`_grTriCull`,
`_grTriCullTest`, `_grDrawTriangleList`, and `internal_trisetup` with its four
`_trisetup_Default_win_*` wrappers); and gstrip.c's `_grDrawVertexList`. These use the real `fxcmd.h`
packet macros and the branch's constants, against host stubs of the Glide macros.

It runs 11 layouts at 16,384 states each, once per distinct list: 22,372 scenes. The layouts are the
ICD's, its specular pass, Glide 2's `GrVertex` (g2on3), and 8 random ones. Each scene:
- the four trisetup wrappers under all three cull modes;
- `_grDrawTriangleList` from contiguous vertices (3-47) and from pointer arrays (3-47, and 15-21
  under `GR_CULL_POSITIVE`);
- `_grDrawVertexList` in window coordinates: a strip from contiguous vertices (mode 0, 1-47), and a
  fan (1-47) and a strip (15) from pointer arrays (mode 1).

Per scene it captures:
- the FIFO up to 32 words past what was written, and that the rest still holds its fill pattern;
- `fifoPtr` and `fifoRoom`;
- every room request with its arguments;
- the state-flush count and every return value.

The test builds the harness twice, each time with and without COPYPLAN: at `-O1
-fno-strict-aliasing`, and at `-O2` with **strict aliasing on**, which is how the DLL is built
(`Makefile.mingw` `-O2`, no `-fno-strict-aliasing`). Both use `-ffp-contract=off`, so `_grTriCull`'s
float test rounds alike in both.

Result: **in both builds, 0 of 22,372 scenes differ** between the plan and `FX_GLIDE_COPYPLAN=0` in
one binary. All 11 layout digests equal those of the same source **compiled without COPYPLAN**, and
the `-O2` digests equal the `-O1` ones.
- Plans by kind: generic 22,354, icd-t1 6, icd-t1q 3, icd-t1f 3, icd-t2 6.
- No plan is stale, and every plan has 2 + the list's length words.
- Each plan is rebuilt straight over the previous state's list, so a plan that read a longer list's
  leftovers would show up.

Checks beyond the test (`checks/`, logs beside each script):
- **More flags** (`run_harness_flags.py`, `harness_digests.log`). The harness was also built at
  `-O0`, `-O2 -ffast-math -mfpmath=sse` and `-O3 -ffast-math -mfpmath=sse`, all with strict
  aliasing on. With and without COPYPLAN, and with the test's own `-O1` and `-O2` builds, all 20
  builds print the same layout digests.
- **Dropping `may_alias`** (`no_may_alias.py`) from the header's word type changes nothing the
  harness can see at `-O1` or `-O2`. The attribute is a guarantee, not the fix for a reproduced
  failure.

**Existing tests over the touched files, all green** with the clones as they are (`retro3dfx-glide-094i`
on `retro3dfx-094i`):
- python: `test_h5_glide_{trilist,envonce,tlsfast,094g,fixes,asm_build,osd,hsr,aafilter,trace,asm_ab,asm_ab_shots}.py`,
  `test_h5_sliaa_guards.py`, `test_h5_lfb_dstalign.py`, `test_h5_partialrow_texbytes.py`,
  `test_glide_stats.py`, `test_glide_pixstats.py`, `test_glide_artifact_naming.py`,
  `test_glide2_g2on3.py`. In one pytest run with the new test: **412 passed, 75 skipped, rc 0,
  23.0 s**. The skips are the existing loud ones for fork clones these tests want and that are not
  checked out: 094g integration 10, OSD 29, HSR 33, SAMEMODE 1, pixstats 1, G3_FUNCS 1.
- native (same gcc line, 0 warnings each, all rc 0): `test_h5_glide_guards` 19/19,
  `test_h5_glide_hsr` 23/23, `test_h5_tlsfast` 6/6, `test_h5_aafilter` 31/31, `test_h5_sliaa_tuple`
  13/13, `test_h5_partialrow_4bit` 6/6, `test_glide_stats` 35/35, `test_glide2_g2on3` 17/17.

## Mutation check (`checks/mutate.py`, log `checks/mutate.log`; the repo and the fork were not edited)

Native test, compiled against a mutated header (an `h5copyplan_pin.h` in a temp dir, beside a copy of
the test):

| mutation | result |
|---|---|
| none (control) | rc 0, 8/8 |
| T2 copies t1 before s1 | rc 1: every_list..., the_icd_layouts... |
| GENERIC copy off by one word (`s[-2]` for `s[-3]`) | rc 1: 6 of 8 tests |
| builder runs past a single 0 | rc -11: FAIL at :407 (`p.nWords (10) != 7`), then the mutated builder read past the list and crashed |
| `"00"` turns it off | rc 1: only_zero_turns_it_off... |
| `H5CP_MAX_WORDS` 13 | rc 1: every_list..., a_list_longer... |
| T1Q recognised with s0 at 24 | rc 1: 3 tests |
| the T1F dispatch runs the T1 copy | rc 1: every_list..., the_icd_layouts... |
| the GENERIC list copies its vertices last to first | rc 1: 6 of 8 tests |

Python test, fed mutated branch texts in memory:

| mutation | fails |
|---|---|
| none (control) | 0 of 9 |
| internal_trisetup: `abc[2] = b` | consumers + **FIFO harness** (22,372/22,372 scenes differ) |
| `_grDrawVertexList`: vertices in reverse order | consumers + **FIFO harness** (20,016 differ) |
| plan built before the list's terminator | read-once/order + **FIFO harness** (6,275 differ, 6,275 plans with leftover words) |
| header: T2 copies t1 before s1 | pin + **FIFO harness** (the 6 T2 scenes differ) |
| TRILIST guard `> GENERIC` (same output) | consumers (exact text; the harness correctly sees no difference) |
| 3dfx's loop for vertex c reads b | additive + consumers + **FIFO harness** (21,630 differ) |
| gate without `!defined(GDBG_INFO_ON)` | gate |
| `FX_GLIDE_COPYPLAN` read again in the rebuild | read-once (and the harness no longer builds: no `GETENV`) |
| plan not the GC's last field | GC field |
| an unmarked walker inside a COPYPLAN block | consumers |
| an unmarked walker outside any block | additive + walker table |
| pin with one byte changed | pin |

**The `-O2` pair fails on its own** (`checks/o2_independence.py`). The test checks the `-O1`
pair first, so the table above shows only that pair failing. Here `check_harness` got the real
`-O1` pair and a mutated `-O2` pair:
- with the plan's vertex c read from b (as P1), the `-O2` pair's own check fails: 22,372 of 22,372
  scenes differ;
- with a shared change outside COPYPLAN (internal_trisetup's packet type BDDBDD -> BDDDDD), the
  `-O2` plan and no-plan agree with each other (0 differ). Only the "`-O2` writes the `-O1` FIFO"
  check catches it.

The full mutation run was repeated after the `-O2` pair was added: native and python results as
above, control 8/8 and 9/9.

## Exactness: what is proven and what is not

**Proven on the host:** the plan's FIFO words, their order, the packet headers, the room requests and
`fifoPtr`/`fifoRoom` equal 3dfx's loops, for every vertex bit pattern tried:
- the native test runs the plan's header against loops written out from 3dfx's source, over every
  list its copy of the rebuild makes for 43 layouts;
- the harness runs the branch's own consumers on every list the real `_grRebuildDataList` makes for
  11 layouts (the ICD's two, Glide 2's, 8 random). It compares the plan, the plan switched off at
  run time, and the code without COPYPLAN, at `-O1` and at `-O2` with strict aliasing on.

**Read in the DLL, not tested:** `internal_trisetup`'s T1Q branch in `71b714bf` is a three-pass loop
of eight `mov` load/store pairs, loading from vertex offsets 0, 4, 16, 8, 12, 28, 20, 24 and storing
to ascending FIFO addresses, then `fifoPtr += 0x64` (header + 3 x 8 words). The kind is read from
`0x973c(gc)`, the old end of `GrGC` and now the plan's first field. `kind == 0` (`test; je`)
branches to 3dfx's loop, which is unchanged: it still walks the list from `0x124(gc)` and copies
each float with `movss`.

**Not proven:**
- **Not on the card.** Nothing here ran on `.124`.
- **The harness compiles the source, not the DLL.** It is host gcc, x86-64 LP64: `-O1` with strict
  aliasing off and `-O2` with it on (plus `-O0`, `-O2`/`-O3 -ffast-math` in `checks/`). The native test
  is `-O0`. The DLL is mingw i686 `-m32 -O2 -ffast-math -march=pentium3 -mfpmath=sse`.
  - The i686 build itself could not be run: this host has no 32-bit runtime (no gcc multilib, no
    Wine).
  - The copy moves `may_alias` words, so strict aliasing cannot reorder it around 3dfx's own stores.
  - The plan path is integer moves only, with no float arithmetic for `-ffast-math` to change.
    3dfx's loop copies with `movss`, also a plain move that leaves even a signalling NaN alone (an
    x87 `fld`/`fstp` copy would quiet it).
  - These points, with the reading above, are an argument, not a test of the DLL.
- **No picture A/B.** None was taken. With identical words it should be needless, but it is not done.
- **The switch has no log line.** Nothing in the DLL reports which arm a game ran. The gate relies on
  v56k_bench's three records of what each launch batch `set`s: the row's knob tag `[env ...]`,
  `versions.json` `launch_env` and the log's `every launch batch sets:` line. `ab_summary.py` checks
  all three.
- **The registry check has a blind spot.** `ab_summary.py` also checks that `FX_GLIDE_COPYPLAN` is
  not among the settings the bench read off the box (`versions.json` `glide_settings`: the HKLM and
  HKCU Glide keys, and the machine and user environment). That matters because `GETENV` falls back
  to the HKCU and then the HKLM key. But in every one of 094i's 62 cells the HKCU Glide key read as
  unreadable, most likely because it is absent, so that source goes unseen. `ab_summary.py` prints
  a NOTE for every source it could not read.

## The gate (proposed; NOT run)

`run_gate.sh`, `cells_094j.json`, `ab_summary.py`, `local_glides.py`. It also uses
`../../perf_1220/trilist/gate/box_state.py` and `../../perf_1219/lsplit/restore_icd.py`.
- **Arms on ONE DLL** (TRILIST's pattern): **off** = `--env FX_GLIDE_COPYPLAN=0` (3dfx's loops, 094i's
  path); **on** = unset (the plan, what ships). The candidate is staged beside each exe in both arms
  (`allours`/`+ours` lanes); system32 is untouched. ICD 0.1.100 `aa5b20e2`.
- **One clean cfg 5 boot** (4 chips, no AA) through `v56k_aa_round.py`. Each title gets a warm-up,
  then its pairs in an ABBA order - off1 on1, on2 off2, off3 on3, ... (set by the coordinator before
  the gate was made READY; the first draft ran off before on in every pair, which credits any steady
  drift over a title's block to COPYPLAN). Each pair is still two adjacent cells:

  | title | lane | mode | pairs |
  |---|---|---|---|
  | RtCW (the profiled cell; bilinear, compressed textures, `nextdemo quit` as in `perf_1219/cull`) | `rtcw:allours` | 1024x768x16 | 5 |
  | Serious Sam TSE | `serioussam2:opengl-speed+ours` | 1024x768x32 | 3 |
  | Quake III | `quake3:allours` | 1024x768x16 | 3 |
  | Quake III | `quake3:allours` | 1024x768x32 | 3 |
  | CS 1.6 | `cs16:allours` | 1024x768x32 | 3 (two warm-ups: it climbed for four cells in 094i's gate) |
  | Quake II | `quake2:allours` | 1024x768x32 | 3 |
  | UT99 (g2on3, the GENERIC plan) | `ut99:glide+ours` | 1024x768x16 | 2 |
  | DOOM 3 | `doom3:allours` | 640x480x32 | 2 |

  57 cells, about 1.5 h: 094i's cell times sum to 90 min for these cells, and its own 62-cell gate
  took 2 h 19 min end to end.
- **Before:** `box_state.py` must read the box as found, and `local_glides.py` must find no game-local
  `glide3x.dll`. The script holds `.124` off autodeploy for the run, and releases it on exit.
- **After:** `ab_summary.py` writes the per-title table to `ab_summary.txt`. It refuses the round
  (exit 1) if any cell failed or has no result, did not load `71b714bf`, or carries the wrong arm's
  switch in any record, or if the switch is in the box's Glide settings. A Glide-settings source it
  could not read gets a NOTE, not a refusal. A refusal is reported and the script carries on: the
  ICD is restored either way (`set -u`, no `-e`). Then `local_glides.py` and `box_state.py` must
  read the box as found.
- **TSE's md5 is weaker.** The bench names `SeriousSam.exe` relative to its folder, so the box
  cannot hash its staged `glide3x.dll`: 094i's TSE cells logged `md5 -` in both places. For those
  cells `ab_summary.py` takes the bench's own staging record (`OUR h5 glide3x md5 <hex>` in the row)
  and labels it `staged`, not `box`.
- **Dry run only:** `v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots --cell-timeout 2400
  --cells-file cells_094j.json --outdir <temp dir> --dry-run`, run under `checks/guard.py`. That
  audit hook blocks every socket connect, name lookup, child process and exec. Result
  (`checks/dryrun.log`): rc 0, 57 cells planned, 24 carrying `FX_GLIDE_COPYPLAN=0`, and **nothing
  tried to leave the process**. The outdir stayed empty.
- **`ab_summary.py` was run on synthetic rounds built from 094i's real candidate cells**
  (`checks/mkround.py`; outputs `checks/ab_summary_synthetic_{good,faults}.txt`). Each cell got a
  copy of a real 094i log, `results.csv` and `versions.json`, with the md5 swapped to `71b714bf`. In the off cells, the switch was added
  to all three records in the format of the TRILIST gate's real off cells.
  - The good round passes, rc 0, with TSE's 7 cells shown as `staged`. It also prints the NOTE that
    neither HKCU Glide key could be read in any of the 57 cells, as 094i's real records say.
  - A round with six planted faults exits 1, naming exactly those six: an off row missing the switch,
    an on cell's launch line naming it, an on cell on 094i's md5, a cell that never ran (three
    problems), a failed row, and the switch in the box's Glide settings. That is 8 problems in all.
- **How to read it:** pictures cannot differ (the words are identical), so this is speed only.
  - The profile predicts a gain where triangle setup is a large share of the frame: RtCW 16 bpp
    first (the profiled cell), then TSE and Quake III 16 bpp.
  - In 094i's gate, Quake III 32 bpp, Quake II and UT99 were bound by the card or the game and did
    not move (`../glide094i/README.md`). Flat there is the expected answer, not a failure.
  - UT99 is the one title on the GENERIC plan (g2on3), so it shows whether the generic copy costs
    anything.
  - RtCW's single cells spread 90-104 fps in 094i's gate, hence five pairs: read the pairs, not
    one cell.
  - CS 1.6 climbs with run order on this box, so only adjacent pairs mean anything.
- **If it passes:** run a release gate of 094j against the deployed 0.94g `d2c099dc`. Use 094i's cells
  (`../glide094i/cells_094i.json`, `run_gate.sh` with this DLL). Not prepared here.

## Open risks

- No measurement on silicon. The gain is a prediction from one profile.
- The host tests do not run the i686 DLL: they are LP64 builds of the same source, at `-O1` and at
  `-O2` with strict aliasing on. Only one branch of the DLL (internal_trisetup's T1Q) was read
  instruction by instruction.
- `DEBUG=1` builds keep 3dfx's loops, so a debug DLL does not measure the plan.
- The ICD kinds are tied to the ICD's vertex offsets (`fxglidew.h`). If that layout changes, those
  lists fall to GENERIC: still exact, but slower than the fixed copies.
- The C build's code grows: `internal_trisetup`, TRILIST and `_grDrawVertexList` roughly double in
  instructions. The I-cache cost on the Pentium III-class host is not measured.
- A list with a 0 entry before its end is copied up to that 0, as 3dfx's loop does. This is
  reproduced bug for bug, not fixed. The rebuild never makes one in this build; `GLIDE_FP_CLAMP_TEX`'s
  second 0 sits past the terminator.
- Points, lines, the AA paths and clip coordinates keep 3dfx's loops; they are not converted.
- Which arm a cell ran is shown only by v56k_bench's records of its launch batch; no Glide-side log
  confirms it.
- TSE's cells cannot be hashed on the box (above); their md5 is the bench's staging record.
- The HKCU Glide key, `GETENV`'s second source, was unreadable in every 094i cell, so a
  `FX_GLIDE_COPYPLAN=0` there would silently turn the "on" arm off, and only the NOTE would hint at
  it. Nothing writes that name today: it is new, and the panel does not know it.

## Files

- `glide3x_h5_094j_copyplan_c_71b714bf.dll`, `glide3x_h5_094j_copyplan_x86_c5f53b8a.dll`: the build
  (**not committed**; never stage them).
- `run_gate.sh`, `cells_094j.json`, `ab_summary.py`, `local_glides.py`: the gate (READY 2026-12-21; its result is added here when it has run).
- `checks/`: the checks behind this README. They run on this host only (files, git objects, gcc,
  objdump), and none talks to a box. Each was copied from the session's scratch tools and re-run from here (scratch
  output goes to `$COPYPLAN_WORK` or a new temp dir). The scripts:
  - `mutate.py` -> `mutate.log`: the mutation check;
  - `p3_detail.py` -> `p3_detail.log`: harness counts per python mutation;
  - `o2_independence.py` -> `o2_independence.log`: the `-O2` pair fails on its own;
  - `run_harness_flags.py` -> `run_harness_flags.log`, `harness_digests.log`: the flag sweep;
  - `no_may_alias.py` -> `no_may_alias.log`;
  - `mkround.py` -> `ab_summary_synthetic_{good,faults}.txt`: the synthetic rounds;
  - `fndiff.py` -> `fndiff_c.txt`, `fndiff_x86.txt`: the function diff against 094i;
  - `guard.py` -> `dryrun.log`: the guarded dry run.

  The records:
  - `internal_trisetup_094j.txt`: `objdump` of that function in `71b714bf`;
  - `build.log`: the build's own output, with its 95 warnings.
