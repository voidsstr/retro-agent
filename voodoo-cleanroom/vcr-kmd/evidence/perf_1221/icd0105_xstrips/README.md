# ICD candidate 0.1.105-xstrips3: `RETROGL_STRIPS`' exact rule, on by default (clean-room lane, 2026-12-21)

> **Outcome (2026-12-22): the gate ran on .124. The exact rule is slower (-1.2 to -1.5 % in Quake III 16-bit, RtCW 640 and TSE) and is NOT adopted.** See "Result on .124" below. The rest of this page is the candidate as written before the run.

**Status: built and tested on the host 2026-12-21. NOT RUN ON `.124`.** `run_gate.sh` is the gate.
It is line 7 of `../QUEUE.txt`. It runs only once the coordinator has reviewed it and put `READY`
in this folder: **reviewed and made READY on 2026-12-21.** Nothing here is measured on silicon: not the speed, and not the
claim that the pixels are the list path's.

## Result on .124 (2026-12-21 23:38 - 2026-12-22 01:14): slower, NOT adopted

`run_gate.log`, `xssum.txt`, `framecmp.txt`. The step exited 1 (`a required result is missing`), but
the speed result alone decides it:

| row | x (exact rule, default) | o (`RETROGL_STRIPS=0`, the list path) | s (`=2`, 0.1.102's strips) |
|---|---|---|---|
| Quake III 16-bit | 154.10 (**-1.5 %** vs o) | 156.50 | 158.00 (+1.0 %) |
| Quake III 32-bit | 122.80 (+0.4 %) | 122.25 | 120.90 (-1.1 %) |
| Quake II 32-bit | 173.00 (0 %) | 173.05 | - |
| RtCW 1024x768x16 | 103.20 (+0.3 %) | 102.90 | 107.60 (+4.6 %) |
| RtCW 640x480x16 | 106.60 (**-1.5 %**) | 108.20 | 111.50 (+3.0 %) |
| TSE 1024x768x32 | 49.25 (**-1.2 %**) | 49.85 | 49.40 (-0.9 %) |
| DOOM 3 640x480x32 | 11.90 | - | 11.90 (DOOM 3 keeps the list path) |

- **The exact rule finds too little to send as strips.** Its fans average 2.06 triangles in Quake III
  and 2.01 in TSE (23 %, 11 % and 8 % of listed triangles in Quake III, RtCW and TSE), because a fan
  is cut at every tie, every area change and every culled triangle. The per-fan overhead then costs
  more than the vertices it saves.
- **0.1.102's inexact strips still win RtCW by 3-5 %**, but they change the picture (the reason the
  exact rule exists), so they stay off by default.
- **Pictures:** Quake III 16-bit, exact against the list path: 0 pixels differ, with 563 of the
  frame's 2,412 triangles sent in 274 fans. RtCW: 0 pixels differ, but the exact shot's process was
  closed by force, so its fan counts were lost and the gate rightly gives no verdict. The Quake III
  32-bit "FAIL" is **not** the exact rule's. Its 58 differing pixels are in row 19, and two shots of
  the unchanged list path (`q3o32` against `q3o32b`) differ in the same 58 pixels of the same row. That
  frozen frame does not repeat, and later gates need the repeat control this one had.
- **Decision: not adopted.** `RETROGL_STRIPS` stays at the 0.1.104 default; branch
  `retro3dfx-0105-xstrips` stays as a record.

## The builds

| build | DLL | fork commits (branch `retro3dfx-0105-xstrips`) | what it adds | on `.124` |
|---|---|---|---|---|
| xstrips | `e770cc0f` | `5e8bcdf` sources, `f8ddc65` stamp | the exact rule: rules 1-4 below | never run; removed |
| xstrips2 | `3838baef` | + `887dd1b` sources, `b2a4b00` stamp, `0963f10` comment | rule 5, the cull rule | never run; reviewed (below); removed |
| **xstrips3** | **`d8de66ed`** | + `384814b` sources, `3b19bdf` comments, `24232e6` stamp | the exit log also counts the LAST WHOLE FRAME, so each picture names the fans behind it; comments corrected | not run |

**xstrips3 changes no rule:**

- `384814b` adds counting and one log line to `fxapi.c`, and nothing else.
- `3b19bdf` changes only comments. The `fxstrip.h` of `0963f10` and of `3b19bdf` are identical once
  the comments are stripped (`gcc -fpreprocessed -E`, token for token).
- The pixels xstrips3 draws are therefore xstrips2's.

## What it changes

ICD 0.1.104 sends each 768-index chunk of an indexed `GL_TRIANGLES` draw to Glide as
`GR_TRIANGLES` (`fx_render_triangles_elts_batched`, fork `fxtris.c`), three vertices a triangle.
0.1.102's `RETROGL_STRIPS=2` sends the triangles that chain as strips instead. It was faster, but it
is not exact, so it never became a default:

- **Speed:** +1.2 % in Quake III and +2.3 % in RtCW at 1024x768x16, +4.6 % in RtCW at 640x480
  (`../../perf_1220/ubcolor/README.md`). 94.1 % of RtCW's listed triangles went in strips, 2.5 a strip.
- **Pixels:** a strip hands the triangle setup each triangle in another vertex order. On `.124`
  that moved 7 pixels of a 32-bit Quake III frame by 2 LSB (`../../perf_1220/ubcolor`), and 3
  pixels in `../../perf_1220/strips`.
- **DOOM 3:** 3.4 % slower with strips (11.9 -> 11.5 fps, `../../perf_1220/d3split`).

**This candidate keeps that switch and puts an exact rule behind it, as the default:**

- With `RETROGL_STRIPS` unset, consecutive list triangles (p,a,b), (p,b,c), (p,c,d) ... go to
  Glide as one `GR_TRIANGLE_FAN` p,a,b,c,d .... Each one is the list's own triple, in the list's
  order.
- A fan of k triangles sends k+2 vertices where the list sends 3k.
- Everything else goes as lists, exactly as 0.1.104 sends it. The default never sends a strip.

**Why a vertex saved pays.** `../../perf_1220/tris` measured the triangle path on this board:

- It is bound by the bytes it sends, not by the work per call. One triangle a call costs what 256
  a call cost: 0.486 us and 112 bytes a triangle with RtCW's vertex, about 230 MB/s.
- A strip of 2 sends 74 bytes a triangle, which is 1.5x the triangles. From 4 a run up, the chip's
  setup limits it at 1.84x.
- A fan carries exactly a strip's vertex count, so the same prices apply.
- In the CPU profile (`../../perf_1219/cull/prof_c16_ref.report.txt`), RtCW spends 16.9 % of its
  1024x768x16 frame in Glide's `_internal_trisetup`.
- Quake III sends 4,400 of its 5,089 triangles a frame through `grDrawVertexArray`
  (`../../perf_1215/opt_round1/gstats_q3.jsonl`, 1,294 frames).

**What it can return depends on how many triangles are in fan order. Nobody has counted that yet.**
The gate's logs are that count: for a whole process in each round's last cell, and for the one
frame behind each picture.

## Why the rule is exact

The list path sends each triangle as begin + draw + draw. The setup unit then holds (a, b, c) in its
three vertex slots, in that order, with ping-pong 0. Three descriptions of how a fan fills those
slots were read:

- **3dfx's VSA-100 C model.** This is `retro-3dfx`, `3dfx Driver Code/H5/CSIM`. It was read for
  guidance only, and nothing was copied from it.
  - `GO.C` `SST_SDRAWTRICMD`: a fan keeps `v[0]`, moves `v[2]` to `v[1]`, and puts the new vertex
    in `v[2]`. Only a strip toggles ping-pong.
  - `SETUP.C` `sstTriangleSetup` sorts the three vertices by y, but only for the edges and the start
    values it sends ("always send XY (in sorted order!)"). It flips the sign of `triangleCMD` when
    the sort is odd.
  - The area, the zero-area cull, the back-face cull and the gradients come from the slots as
    held ("compute gradients on UNSORTED vertices"). So its result DEPENDS on the slot order: swap
    two slots and it computes the gradients from other differences, with other rounding.
  - `sstCopyVertex` truncates x and y to 1/16 pixel.
  - **Result: a fan triangle reaches the setup as (p, b, c) in the list's slots, with ping-pong 0.
    That is byte for byte what the list path gives it.** Exactness rests on the slots being
    identical, not on the setup being indifferent to order.
- **MAME's Voodoo** fills the slots the same way: a fan keeps its first vertex and is never
  ping-ponged. Its setup does not sort, and takes the start values from slot 0. Swapping the other
  two negates each gradient's numerator and its divisor alike, exactly, so the result is the same.
- **86Box:**
  - A fan replaces the second-oldest slot, so every other continuing triangle arrives as (p, c, b).
  - The setup sorts the vertices by y, which undoes that swap unless two y values tie.
  - Its ping-pong toggles after every triangle, and that turns the swapped triangle's cull sign back.
  - **That is why the tie rule exists.** 1/8 pixel is twice the 1/16 snap, so two y values more
    than 1/8 apart cannot snap to the same value.

**The host test runs the builder under four models** (`tests/native/test_icd_xstrips.c`):

- **SHIFT:** MAME's slots and ping-pong (the C model's are the same), with an unsorted setup that
  computes from slot 0.
- **SHIFT_SORT:** SHIFT's slots and ping-pong, with a setup that sorts by y.
- **REFLECT:** 86Box's slots, sort and ping-pong.
- **HYBRID:** REFLECT's slots and ping-pong, with SHIFT's unsorted setup. Its "key" (what the setup's
  result depends on) assumes MAME's arithmetic, so it covers that arithmetic only.
- **The C model needs no key of its own.** Its slots are SHIFT's, and under SHIFT the test checks
  that every fan triangle is the list's own ordered triple, with no flip. So the C model is handed
  exactly the list's input, whatever its arithmetic.
- **One hybrid would break fans: SHIFT's slots with REFLECT's ping-pong.** It is ruled out on
  `.124`. The ICD draws every GL_POLYGON as a Glide fan with the chip culling, and Quake II's world,
  which is GL_POLYGONs, draws whole.

The rules (`fxstrip_build_exact`, fork `fxstrip.h`):

1. **Order.** Triangle k+1 continues the fan only if its first index is the fan's pivot and its
   second is triangle k's third. The order the setup sees is then the list's own.
2. **Ties.** A continuing triangle with two vertices within 1/8 pixel in y ends the fan. A fan's
   first triangle is exempt: every model receives it exactly as the list sends it.
3. **Area.**
   - Every fan triangle, the first included, must have three different indices and every
     coordinate below 2^20. The range test is an integer bit test, so `-ffast-math` cannot remove it.
   - Glide's area value is p - q, with p = dxAB*dyBC and q = dxBC*dyAB. Its size must exceed
     2e(|dxAB|+|dyAB|+|dxBC|+|dyBC|) + 8e² + 2^-16(|p|+|q|), with e = 1/16.
   - The first two terms bound, in exact arithmetic, what a 1/16 snap of each coordinate can change,
     in any slot order. The third, `FXSTRIP_AREA_REL`, covers another evaluation order. It also
     covers the test's own single-precision rounding: a product past 2^19 is rounded to 1/16 or
     coarser.
   - **The third term is load-bearing.** A host search on the 1/16 grid looked for triangles whose
     float area clears the snap bound while a snap of their coordinates zeroes the area:
     - inside 640x480, 1024x768 and 1600x1200: none, in 20 M tries each;
     - inside 2048x2048: 2 in 20 M;
     - inside 2048x1536: 5 in 400 M targeted tries.
   - One of those five is in the test: (58.8125, 33.625), (724.125, 570), (1870.875, 1495.125).
     Its float area is 409.25, its exact area 409.1953, and the snap bound 409.2266. Only the
     relative margin, 18.8 there, refuses it.
   - Why the area matters: Glide's software cull of the list (`_grTriCull`, or its line-for-line copy
     `_grTriCullTest` in `_grDrawTriangleList`, on unsnapped floats) and the chip's cull of a fan (on
     snapped values) then cannot decide a triangle differently. This also covers GL face culling,
     which stays on for most Quake III surfaces.
4. **Length.** A fan has at least 2 triangles and at most `max_count` vertices. A list run holds
   at most `max_count`/3 triangles.
5. **Cull (xstrips2).** No triangle of a fan, the first included, is one that Glide would drop under
   the cull mode it holds. `fxtris.c` passes `fxMesa->cullMode` to the builder. `fxstrip_area_ok`
   returns the area's sign (+1 or -1; 0 when the area is in doubt), and `fxstrip_culled` applies
   Glide's test: `GR_CULL_NEGATIVE` drops a negative area and `GR_CULL_POSITIVE` a positive one.

**The cull rule is for the bytes, not the picture.**

- **The cost.** Glide drops a list's back face in software before it writes anything to the FIFO.
  In the h5 `gxdraw.c`, `_grDrawTriangleList` skips the triangle when `_grTriCullTest` refuses it,
  and the C setup returns on `_grTriCull`; the x86 setup has its own test in `xdraw2.inc`. A fan's
  vertices go to the FIFO, and the chip culls the triangle itself. So a back face costs a list
  nothing and costs a fan a vertex.
- **The evidence.** In a Quake III run, Glide culled 1,645 triangles a frame in software: 1,566 back
  faces and 79 of zero area (`../../perf_1215/opt_round1/gstats_q3.jsonl`). That is a third of the
  4,730 triangles it took as lists (4,400) and as single triangles (329). Without this rule, xstrips
  could put such back faces into fans and send more bytes than the list path.
- **A refusal is never a drop.** A triangle the rule refuses goes down the list path, where Glide
  culls it by the mode it really holds. So the rule cannot change the picture even if the ICD's copy
  of the mode were stale; a stale copy can only cost bytes.
- **The copy is the mode Glide was last given.** `grCullMode` has one caller in the ICD,
  `fxSetupCull`: `if (fxMesa->cullMode != mode) { fxMesa->cullMode = mode; grCullMode(mode); }`.
  The batched renderer calls `fxRenderPrimitive` before it reads the copy.

**0.1.87 tried the same idea.** Its `RETROGL_STRIPS=2` (`FXS_MODE_EXACT`, fork branch
`retro3dfx-strips`, `7024674`) sent fans only where every triangle's window is the triangle as given,
at parity 0. That is this candidate's rule 1. The rest differed:

- It classified every triangle first.
- It dropped robust back faces in the ICD (`FXS_DROP`) and linked the kept triangles across them. So
  its picture depended on the ICD's copy of the cull mode, and its review fix re-asserted that copy
  to Glide every frame. This candidate never drops a triangle.
- It had no tie rule.

Its own note says "Quake III's quads do not qualify; its grids and zig-zag polygons give two-triangle
fans". On `.124`, 2026-12-15 (`../../perf_1215/opt_round1`), it ran over AmigaMerlin's Glide
(`0fa2da0a`) in Quake III demo four at 1024x768x32. It read 106.6 fps, against 108.3 with it off,
one cell each. 0.1.86 read 107.8 and 108.4 in the same round. It never became a default.

**Strips are left out on purpose.**

- A strip's triangles reach the setup's slots as rotations of the list's triples, and the odd ones
  mirrored; the ping-pong restores their cull sign. So no model receives a strip triangle in the
  list's slots.
- The other way to make strips exact would be to show that the setup's result does not depend on
  the slot order. It does in the C model, whose gradients are computed from the slots as held. On
  `.124`, 0.1.102's strips moved 7 pixels.
- So this candidate implements only the order-preserving subset, plus the tie rule, as the task
  asked.

**What is NOT proven:**

- **Nothing has been measured on the VSA-100.** The C model is 3dfx's description of the chip, not
  the chip. Nobody has measured the silicon's slot order.
- **The gate's pictures are the first silicon evidence, and they prove less than all frames:**
  - x against o must be 0 pixels.
  - That counts only for a frame whose own exit line shows it sent fans.
  - It also needs the same title and depth's positive control to see a change.
  - It covers only the triangles that frame sends in fans.
- **The last frame is assumed to be the captured frame.** The exit line counts the frame the LAST
  buffer swap closed. `trishot.py` freezes the demo (`cl_freezeDemo 1` after frame 300), and the
  engine keeps rendering that frame until it is closed. The two are the same frame only if the game
  draws nothing else between the capture and its exit. The gate does not check that.
- **The totals are per process.** The Quake, RtCW and DOOM 3 bench classes delete `C:\retrogl.log`
  at every run. So a round's fan count is its last cell's process alone, not each timed cell's.
- **The 16 bpp positive controls are untested.**
  - At 16 bpp, `../../perf_1220/strips` (strips of 4) differed only in two torn rows (1 and 14).
    Every other row compared was identical.
  - `../../perf_1220/ubcolor` compared strips of 2 at 32 bpp only.
  - So a 16 bpp control may read 0. The 16 bpp claims then get no verdict, and the gate exits 1.
  - Or it may read more than 0 from torn rows alone. framecmp's flip filter keeps a torn row that
    tore the same way in both of a label's captures. A count like that does not show that the frame
    can see a change of vertex order.
- **The host tests are geometric.** They model the slot order, the snap, the sort and the cull
  sign. They do not model the setup's gradient arithmetic bit for bit. Under the C model and MAME
  that arithmetic gets identical input, so this does not matter there.
- **The tie rule costs fans that the C model and MAME would not need to cut.** The log counts them
  (`ended N fan(s) at a y tie`). If the silicon pictures match, a later candidate could measure the
  rule without it.
- **The cull rule's saving is not measured.** It follows from Glide's source and the gstats counts.

## The switch: `RETROGL_STRIPS`

Read once in `fxDoom3ReadSwitches` (fork `fxsetup.c`), through `fxstrip_select`.

| value | builder | notes |
|---|---|---|
| unset, empty, `exact` | **the exact rule (the default)** | fans of the list's own triples; logged as `exact` |
| `0` or an off word | the list path | 0.1.101-cull3's renderer (`c5ffa25`) token for token, as 0.1.104 has it; logged as `off` |
| `1` or an on word | 0.1.102's strips, shortest chain 4 | **not exact**, kept for the A/B; logged as `0.1.102` |
| `2`..`64` | 0.1.102's strips, shortest chain that value | the same; the gate's s arm is `2` |
| anything else | the list path | logged with `[unknown value: 0 applies]`, as in 0.1.102 |

- **In DOOM 3 the list path runs whatever the value.** DOOM 3 means `RETROGL_EMULATE`'s scope, or
  an image named `doom3*.exe`. With `RETROGL_EMULATE=all`, that scope is every process.
- **With `RETROGL_CULL` on and a cull mode set, the list path runs** (as in 0.1.102: the two do not
  combine).
- **Logging** (`C:\retrogl.log`):
  - At context creation: `strips: RETROGL_STRIPS=<min> (fxstrip.h) exact|0.1.102|off - ...`.
  - At process exit, while a builder runs, two lines follow the `### DllMain PROCESS_DETACH` line.
    They are written whether the process exits or calls FreeLibrary:
    - `strip totals:` is the whole process: the listed triangles, those sent in fans and in strips,
      and the fans the rule ended at a y tie, at an area in doubt and at a triangle Glide culls.
    - `strip last frame: swap N sent F of T listed triangles in K fan(s) and S in R strip(s)` is new
      in xstrips3. It is the counters at the last swap less those at the swap before.
      `fxMesaSwapBuffers` marks each swap first, and only while a builder runs.
  - **A terminated process writes neither.** It has no DETACH line either: a forced kill or a crash
    loses both exit lines.
- **Not declared in `fxcaps.h`.** Capability markers are declared at a release, and the review's
  finding on them is deferred to it (below). So this build still carries
  `RETROGL_CAP:RETROGL_STRIPS=0/1/2` and `RETROGL_DEFAULT:RETROGL_STRIPS=0`:
  - The DEFAULT marker is wrong for this build, whose default is the exact rule.
  - There is no `exact` marker.
  - The 3dfx Control Panel has no `RETROGL_STRIPS` row (nothing in `scripts/3dfx/3dfxctl/` names
    it), so no setting in it reads the wrong default.
  - Its `/report` lists every marker as found, this one included.

## Fork and build

- **Fork:** `voidsstr/retro3dfx-gl`, branch **`retro3dfx-0105-xstrips`**, pushed (local = origin =
  `24232e6`, read back with `git ls-remote`). It sits on `retro3dfx-0104` `372aa8a`, which is ICD
  0.1.104. In all: 6 files, 433 insertions, 16 deletions.
  - `5e8bcdf` (sources): `fxstrip.h` (`fxstrip_select`, `fxstrip_build_exact` and its tests),
    `fxtris.c` (fans to `GR_TRIANGLE_FAN`), `fxsetup.c` (the switch read once), `fxapi.c` (the log
    lines), `fxdrv.h` (the counters).
  - `f8ddc65` (build stamp): `fxdd.c` `rgl_build_tag` = `[voodoo-cleanroom 0.1.105-xstrips]`.
  - `887dd1b` (sources): the cull rule. It touches `fxstrip.h` (`FXSTRIP_CULL_*`, `fxstrip_culled`,
    the area's sign, the new argument), `fxtris.c` (passes `fxMesa->cullMode`), `fxapi.c` (the
    totals line) and `fxdrv.h` (`fxstrip_xculls`). Its commit message gives the gstats figure
    imprecisely: it says "of 4400.3 array triangles". `0963f10` corrects it to 4,730 list and
    single triangles.
  - `b2a4b00` (build stamp): `[voodoo-cleanroom 0.1.105-xstrips2]`.
  - `0963f10`: a comment in `fxstrip.h` only. It gives Quake III's back-face count as measured, and
    says a refusal is never a drop.
  - `384814b` (sources, `fxapi.c` only, +39): `fxstrip_frame_mark`, called first in
    `fxMesaSwapBuffers` while a builder runs, and the `strip last frame:` exit line.
  - `3b19bdf` (comments, `fxstrip.h` only). They now say:
    - the C model sorts for the edges and the start values;
    - exactness rests on identical slots;
    - `FXSTRIP_AREA_REL` also guards the test's own rounding.
  - `24232e6` (build stamp): `[voodoo-cleanroom 0.1.105-xstrips3]`.
- **Unchanged:** 0.1.102's `fxstrip_mode`, `fxstrip_next`, `fxstrip_len` and `fxstrip_build`. The
  source test checks them token for token.
- **DLL:** `opengl32_retail_v0.1.105-xstrips3_d8de66ed.dll` (not committed), built from `24232e6`.
  - md5 `d8de66ed408def4d8fbc9de76d8391ce`, 2,934,630 bytes, PE time 2026-12-21 20:05:07.
  - GL_VERSION `1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.105-xstrips3]`.
  - Imports: glide3x, GDI32, KERNEL32, msvcrt, USER32.
  - It contains the `strip last frame:` and `strip totals:` formats, and "strips stay off in DOOM 3".
  - No SSE2 (`-march=pentium3`): a disassembly shows none of the SSE2 double-precision or
    128-bit integer instructions, while it has SSE1's.
  - The `e770cc0f` and `3838baef` DLLs were removed from this folder, so only the gate's DLL is here.
- **How it was built:** `build-mesafx-retail.sh`, run in its own root
  `voodoo-cleanroom/build/cand-xstrips`, with `DRVSUFFIX=-xstrips3`. That means mingw gcc-13, the
  shipping flags and the retail glide3x import lib. That root's `.buildnum` was set back to 104
  before the build, so that the script's increment reads 0.1.105. The repo's `.buildnum` and `out/`
  were not touched.
- **Warnings:** 544, the same count as the xstrips and xstrips2 builds.

## Host tests (all pass)

| test | what it checks | result |
|---|---|---|
| `tests/native/test_icd_xstrips.c`, built on `tests/native/fxstrip_exact_pin.h` (the branch's `fxstrip.h` at `24232e6`, byte for byte) | **The switch:** its words and the DOOM 3 override. **The rules:** a fan of the list's triples is one fan; the tie (inclusive at 1/8, exempt for a first triangle); other orders never chained; repeated indices, collinear slivers, NaN, inf and huge coordinates never in a fan; **the relative margin** (xstrips3: a triangle inside 2048x1536 whose float area clears the snap bound while a 1/16 snap zeroes it ends the fan, and only `FXSTRIP_AREA_REL` refuses it); the `max_count` cuts; a list with no fan comes back as itself. **The cull rule:** Glide's three cull values and `fxstrip_culled`'s truth table; whole rings under each mode, and a ring whose first triangle faces the other way. **600 seeded lists** under all three cull modes and the four models, each with no snap, a floor and a round to 1/16. They compare the triangle set, the order, the coverage and the cull sign at all 64 snap corners, and check that no fan triangle is one Glide drops. **The checker** must catch 0.1.102's strips | **14/14**, 0 build warnings. An 11-triangle fan is 13 indices against 33. The 600 lists hold 76,233 triangles. With culling off, 40,192 went in 12,849 fans; 4,323 fans were cut at a tie and 9,075 at an area. Under `GR_CULL_NEGATIVE`, 9,355 went in 4,171 fans and 26,038 fans were cut at a triangle Glide drops. Under `GR_CULL_POSITIVE`: 9,558 in 4,284 fans, 25,938 cut |
| `tests/python/test_icd_xstrips_source.py` (true source: the branch through git; skips loudly without it) | **Base and pin:** the branch is on 0.1.104; the pin equals the branch's `fxstrip.h` and has no includes. **Unchanged code:** 0.1.102's builder is token-identical; off is `c5ffa25`'s path token for token. **The switch:** the selection order; the switch read once, after the DOOM 3 scope; a DOOM 3 draw cannot reach the strip block. **The block:** fans go as `GR_TRIANGLE_FAN` on the emit's window coordinates (`GrVertex` x and y first, XY at offset 0). **The cull mode:** the builder gets `fxMesa->cullMode` after `fxRenderPrimitive`; the renderer reads that field in exactly two places; `fxSetupCull` keeps the copy with `grCullMode`; `FXSTRIP_CULL_*` equals `fxcull.h`'s `FXCULL_*`, both 0/1/2; `fxstrip_culled`'s test. **The last frame** (xstrips3): `fxMesaSwapBuffers`' first statement is `if (fxstrip_min) fxstrip_frame_mark();`, the one mark; `grBufferSwap(` appears only there and in `fxg.c`'s forwarding trap; each field is now less the last swap's, saved after, swaps counted; the line's exact words and arguments, printed only while a builder runs, after the totals and before the context is destroyed. **The rest:** the index-0 install; the log and totals lines; `fxcaps.h` and `fxdoom3.h` untouched | **13 passed** |

Existing tests re-run on the final pin and branch, all exit 0:

- **Native:** `test_icd_strips` 8/8, `test_icd_doom3` 25/25.
- **Python:** every ICD test file, 34 in all (the 33 `tests/python/test_icd_*.py` and
  `test_3dfxctl_settings.py`): 745 passed and 1 skipped. The skip is the one `test_icd_caps_source`
  already had (it reads this checkout's clone, not the main tree's).
- The clones were not moved: `build/retro3dfx-gl` stays on `retro3dfx-0105-texround`.
  `tests/run_all.sh` was not run.

## Mutation checks (temp copies; nothing in the repo was changed)

`selftest/hosttest_native_mutants.py` and `selftest/hosttest_source_mutants.py` rerun both (below).

**Native: 31 mutants of the pin, 27 killed:**

| mutants | the test that failed |
|---|---|
| no tie test; the tie made exclusive; a tie window of 1/16; the tie missing its b-c pair | `a_y_tie_ends_the_fan_before_the_tied_triangle` |
| the tie missing its c-a or its a-b pair | `random_lists_draw_as_the_list_under_every_model` |
| no snap term (M2); no relative margin (M29, the review's "norel") | `an_area_only_the_relative_margin_puts_in_doubt_ends_the_fan` |
| no pivot check; no shared-edge check | `other_orders_are_never_chained` |
| first triangle exempt from the area test; no range test; the area test passing everything, sign kept | `repeats_collinear_slivers_and_bad_numbers_never_enter_a_fan` |
| DOOM 3 not forced off | `inside_doom3_the_switch_is_the_list_path_whatever_the_value` |
| unset read as off; `FXSTRIP_EXACT_MIN` set to 1; the old values read as exact | the switch test |
| the fan sends the wrong vertex | `a_fan_of_the_lists_own_triples_is_one_fan` (3 of 14 pass) |
| a fan allowed past `max_count`; list runs unbounded | `long_fans_and_lists_are_cut_at_max_count` |
| no cull check; the first triangle's cull not checked; only the first triangle's cull checked; the cull sign inverted; the two cull modes swapped; the area losing its sign (xstrips' 1/0); the cull refusals not counted | `a_triangle_glide_culls_never_enters_a_fan` |

**Four survive:**

- **M3: the 8e² term dropped.**
  - A search found no counterexample in 6.6 M grid triangles or 50 M triangles near the margin.
    Its one hit was a float rounding artefact at ratio 0.999998.
  - Moving the six coordinates one at a time and bounding the area change says the term is
    conservative.
  - So this is likely an equivalent mutant under the 64-corner model. It is kept as margin.
- **M11: the repeated-index test dropped.** This one is equivalent: a repeated index gives an
  exact zero area, which the area test refuses. It is kept as an early exit.
- **M30 (the relative margin halved) and M31 (taken on |p| alone).** The test's triangle needs only
  0.023 of margin, and the relative term is 18.8 there. Half of it (9.4) and |p|'s share (9.4) still
  refuse it, so no test here can tell them apart from REL. Nothing shows that a smaller margin than
  REL would be enough everywhere. REL stays at `fxcull.h`'s value.

**Python: 31 mutants of rewritten branch sources (and the pin where they share code), 31 killed.**
The unmutated control passes 13. They cover:

- the pin by one byte;
- DOOM 3's scope: the image name only, the state read outside the scope, the selection made before
  the scope is known, DOOM 3 not forced off;
- the block: a fan sent as a strip, the block run with `RETROGL_CULL` on, the wrong stride, the
  builder told `FXSTRIP_CULL_DISABLE`;
- the cull mode: `FXSTRIP_CULL_POSITIVE` no longer Glide's value, the mode read a third time,
  `fxSetupCull` no longer keeping the copy, `fxstrip_culled`'s sign inverted, the counter not
  declared;
- the totals losing the area or the cull count;
- 0.1.102's builder changed, and a caps marker changed;
- **the last frame** (xstrips3, 13 mutants):
  - the swap no longer marking it, marking with strips off, or marking twice;
  - a frame's fans taken as the process's, or read from the wrong counter;
  - the last swap's counts replaced before the frame is taken; the swaps not counted;
  - the line's arguments swapped or its words changed;
  - the line printed with strips off, or dropped;
  - another file swapping buffers, or `fxapi.c` swapping outside `fxMesaSwapBuffers`.

## The review of xstrips2, and what changed

| finding | disposition |
|---|---|
| **Major: the gate could certify 0 differing pixels with no fan drawn.** `xssum.py` accepted x against o at 0 px whatever the logs said, never failed on 0 fans or on a missing totals line, and the o/s control did not block. The totals are per process and written only at exit. `trishot.py` force-kills after 10 s, which loses them, and q3x16's log was never fetched. The reviewer's folder of vacuous inputs passed with exit 0 | **Fixed.** (1) The ICD's `strip last frame:` line (fork `384814b`) counts the frame behind each picture. (2) `xshot.py` gives every shot's game 60 s to close, so its exit lines survive. (3) `run_gate.sh` clears `C:\retrogl.log` before every shot and fetches it after, as `icdlog_shot_<label>.log`. It deletes an older local copy before each fetch and an older `shots/<label>` before each shot. (4) `xssum.py` is rewritten (below). The reviewer's folder, kept as `selftest/vacuous/`, now exits 1 |
| **Minor: wrong statements about the C model.** This README said the C model does not sort and that "MAME's Voodoo [is] the same as the C model". The test header said a swap negates "exactly" | **Fixed** in the fork's `fxstrip.h` comments (`3b19bdf`), in the native test's header (it now confines "exactly" to MAME's arithmetic) and above |
| **Minor: nothing pinned `FXSTRIP_AREA_REL`.** The "norel" mutant survived | **Fixed.** The native test's REL case (above) kills norel (M29) and M2. M30 and M31 survive, and why is given above |
| **Minor: `fxcaps.h` still declares `RETROGL_CAP:RETROGL_STRIPS=0/1/2` and `RETROGL_DEFAULT:RETROGL_STRIPS=0`, and no `exact`** | **Deferred to the release, code not changed.** The ground rule for this work is that capability markers are declared only at a release, and `test_the_capability_markers_are_untouched` pins them. This README's claim that the panel "still shows" the default was wrong, and is corrected above: there is no panel row, and `/report` lists the raw marker |

## The gate (`run_gate.sh` - not run)

It needs one clean cfg 5 boot: its first round reboots through `v56k_aa_round.py`, and the later
rounds run in that boot. It holds `.124` off autodeploy for 210 minutes. The run is expected to take
about 2 h; that is an estimate from earlier rounds' cell times, not a measurement. A shot whose game
takes the whole 60 s to close adds 50 s, so at most about 8 minutes over the ten shots.

- The candidate is staged through `V56K_CLEANROOM_ICD`. The bench's Quake classes put it beside the
  game; RtCW and DOOM 3 reach it as the system ICD.
- Every DLL is md5-checked before anything starts. `box_state.py` must read the box as found.
- **At the end the box goes back as found, and is checked:**
  - 0.1.100 (`aa5b20e2`) goes back as the system ICD, and as each game-local `retrogl.dll` that
    exists (`restore_icd.py --local` never creates one).
  - `box_state.py` checks the box again: system ICD `aa5b20e2`, system32 Glide `d2c099dc`, no
    game-local Glide.

**Arms:**

- **x** = `RETROGL_STRIPS` unset, the default.
- **o** = `RETROGL_STRIPS=0`, the list path. It stands for 0.1.104.
- **s** = `RETROGL_STRIPS=2`, 0.1.102's strips.

They run as a Latin square (x o s / o s x / s x o), so every arm takes every position once. Each
title and mode starts with a warm-up that is not counted.

| round | cells | why |
|---|---|---|
| `xs_main` (makes the boot) | Quake III 1024x768x16 (3 triads) and x32 (2 triads), compression off as in the 0.1.104 gate; Quake II 1024x768x16, x o o x; then `q3_xlog` (x) | Quake III is the strips' best case at 16 bpp. At 32 bpp, 0.1.87's exact fans read 106.6 fps against 108.3 with them off. Quake II (retail 3.20) draws in immediate mode, so it is expected never to reach the strip block and to read equal. It is a control; no log proves that it never reaches the block |
| `xs_rt` | RtCW 1024x768x16 and 640x480x16 (3 triads each; bilinear, compressed, `nextdemo quit`, as `perf_1219/cull`); then `rt_xlog` (x) | 640x480 is where 0.1.102's strips gained 4.6 % |
| pictures | 10 shots: `trishot.py` run through `xshot.py`, at demo frame 300, no HUD, two `fbshot --clut` captures a label. Quake III x/o/s at 32 and 16 bpp, with 32 bpp's o taken twice; RtCW x/o/s at 16 bpp, bilinear. Each shot has its own ICD log | `framecmp.py`, 7 pairs |
| `xs_d3` | DOOM 3 640x480x32, s x x s | strips must stay off in DOOM 3 |
| `xs_tse` | Serious Sam TSE 1024x768x32 Speed (2 triads), with the candidate installed as the system ICD | see below |

**Notes on the rounds:**

- The Quake, RtCW and DOOM 3 bench classes delete `C:\retrogl.log` at every run. So each of those
  rounds ends with a default-arm cell (`*_xlog`), and the log is fetched after it. TSE keeps every
  run's block, one process a cell.
- **TSE matters here.** 0.1.102's strips held only 2.7 triangles a strip there, and a strip can
  carry at most 3 triangles of a fan. That fits polygons in fan order, which this rule takes whole.
- **TSE's round closes the game with the bench's own 10 s wait.** That wait cannot be raised
  without changing the cells. A TSE process that is force-killed loses its exit lines. If every
  exact one is, xssum says UNMEASURED, and the TSE round must be re-run.

**What decides it: `xssum.py`**, run at the end. It reads only the files the gate leaves and returns
1 when a result the claim needs is missing, unmeasured or wrong. Every such line carries `!!!`.

1. **The logs.** Each fetched log is cut into the processes that loaded the ICD: one `### DllMain
   PROCESS_ATTACH ... (pid=N) ###` block each. A FreeLibrary and reload by the same pid counts as
   the same process. For each process xssum reads:
   - the builder each context ran, which must be the one its cell or shot asked for (no earlier
     ICD prints those words, so this also shows the candidate drew the log);
   - whether it exited, with its `strip totals:` and `strip last frame:` lines.

   What each log must show:
   - **`main`, `rt`:** the last cell's process ran the exact rule, exited, and sent fans. Otherwise
     the round timed the list path against itself.
   - **`d3`:** strips off for DOOM 3's reason, in every context, and no exit lines.
   - **`tse`:** one process per cell, in cell order, each with its cell's builder. A strips-on
     process that was terminated must show a FORCE-kill in its cell log. At least one exact
     process must have exited with fans.
   - **Each shot:** the title's exe and the arm's builder. The x process must have exited, and its
     captured frame must have sent a fan. An s frame that was counted must have sent a strip. The
     shot's `run.json` must name the arm's `RETROGL_STRIPS` and depth.
2. **The pictures** (`framecmp.txt`). A pair compared over fewer than half the frame's rows is no
   comparison.
   - **o against its repeat:** 0 pixels. That shows the frozen frame repeats.
   - **o against s, the positive control of its title and depth:** more than 0 pixels, from an s
     frame that sent strips. That shows a change of vertex order is visible in that frame.
   - **x against o, THE CLAIM:** 0 pixels. It is counted only when x's frame sent a fan and the
     control of its title and depth saw a change.
3. **Speed is printed, not judged.** For each round, xssum prints each arm's runs, its median and
   the difference from o. DOOM 3's round has no o, so its difference is from x. Only the cells can
   fail here: a group with an arm missing, or a cell whose name says one arm while its arguments
   run another.

**The verdict words:**

| word | meaning |
|---|---|
| `PASS` | a claim pair: 0 pixels differ, and the line gives the fans the frame sent |
| `!!! FAIL` | a claim pair: pixels differ |
| `!!! NO VERDICT` | the files cannot show the claim either way: the frame sent no fan, a shot is not valid, its exit lines were lost, the pair was not compared, or its control saw no change |
| `!!! NO CONTROL` | a positive control saw no change, or was not compared, or rests on an invalid shot |
| `!!! UNMEASURED` | TSE: every exact process lost its exit lines |

**So an exit of 1 does not by itself mean the rule failed.** It can mean "unproven". Read
`xssum.txt`: only a `FAIL` says the pictures differ.

**The script exits 1** when any of these happen:

- the DLLs' md5, the tools or the box are not as expected at the start (it stops before the hold);
- a round does not finish (the rest is skipped; the box is still put back and checked);
- the candidate cannot be installed for TSE;
- the restore fails;
- the box is not as found afterwards;
- `xssum.py` returns 1.

The `deployhold` is released either way (an EXIT trap). The queue then logs
`!!! icd0105_xstrips rc=1` and goes on to the next step.

**Reading the outcome:**

- **A `FAIL` in any x/o pair means no default.** First check that its differing rows (framecmp
  prints the first eight) are not torn rows at the top of the frame. `../../perf_1220/strips` saw
  rows 1 and 14 tear in both labels.
- **A `NO VERDICT` at 16 bpp, from a control of 0 pixels, leaves the claim unproven at that depth.**
  The rule has not failed there.
- **Speed is the reader's call:** x must be no slower than o, beyond the runs' spread, in any title,
  and faster somewhere, to be worth a default. DOOM 3's s arm must read its x arm (0.1.102 cost
  0.4 fps there).
- **Fans per frame decide what the speed can be.** If x reads o's fps and the logs show few fans,
  the rule costs nothing and buys nothing, and it is not worth a default.

**How the gate was checked without the box:**

- **Dry runs** (2026-12-21, this DLL). Each cell file passed `v56k_aa_round.py --dry-run` with
  `V56K_CLEANROOM_ICD` set to `d8de66ed`. It ran in a process where every socket connect, name
  lookup and child process raised.
  - No connection was attempted (0 blocked calls, 0 tracebacks).
  - The plans hold 23, 21, 5 and 7 bench runs, and each carries the right switch for its cell.
- **`selftest/run_selftest.sh`** runs everything below offline, in temp dirs it removes. It needs
  the fork's `fxapi.c` at `24232e6`, read through git from a `retro3dfx-gl` clone (`FXAPI=<file>`
  overrides). It exits 2 when it cannot read it. Last run 2026-12-21, all as expected:

| step | what | result |
|---|---|---|
| `xssum_cases.py` | `mkgood.py` makes a folder that must pass. It renders every ICD log line from the branch's own format strings, so xssum's patterns are checked against the source. Then the reviewer's vacuous folder, and one damaged copy per rule, each of which must fail with the rule's own words | **62 cases**: 8 good folders pass, the vacuous folder and 53 damaged ones fail |
| `xssum_mutants.py` | 49 mutants of `xssum.py`, each weakening one rule | **49 of 49 killed** |
| `xshot_cases.sh` | `fake_trishot.py` runs `v56k_bench.graceful_kill` against a fake box and clock. Through `xshot.py`, a game that never closes is forced after 30 polls / 60 s (run directly: 5 polls / 10 s). A quick close is not waited for. Arguments and the exit status pass through. No script, or a missing one, is refused | **9 checks** |
| `xshot_mutants.py` | 5 mutants of `xshot.py`, and the unmutated control | **5 of 5 killed**, the control passes |
| `gate_cases.sh` | the REAL `run_gate.sh` in a mock repo (`mkmock.sh`) whose tools are stubs answering from the good folder. The full pass: exit 0; 10 trishot runs, each closed with a 60 s wait; 14 log clears; 10 shot-log fetches; each shot in the order clear, trishot, its own fetch. Then 13 failures, each exit 1: a shot-log fetch that fails; the same with an older copy of that log left in place; an older `shots/<label>` left in place while trishot writes none; a first round that fails; a 3-pixel x/o difference; a TSE log that cannot be fetched; a wrong DLL (no hold taken); a wedged DOOM 3 round (TSE skipped; the box restored, checked, the hold released last); a failed restore; a TSE install that fails (TSE not run); a box not as found (no hold taken); a box not put back; a DOOM 3 log showing the exact rule | **14 cases** |
| `gate_mutants.py` | 11 mutants of `run_gate.sh`, each dropping one safeguard. They are: a fetch keeping an older log, a shot keeping an older `run.json`, no clear before a shot, trishot run without `xshot.py`, a shot's log not fetched, xssum's verdict ignored, the restore's result ignored, no md5 check, no box check at the start, TSE run after a failed round, and the after-check ignored | **11 of 11 killed** |
| `hosttest_native_mutants.py` | the native mutation check above | **27 of 31 killed**, exactly the four known survivors |
| `hosttest_source_mutants.py` | the Python mutation check above | **31 of 31 killed**, the control passes |

## Risks and open points

- **Fan coverage in Quake III and RtCW is unknown, and probably small.**
  - q3map orders surfaces as strips, and falls back to a fan around a midpoint only when stripping
    fails.
  - 0.1.87's exact fans read 1.6 % slower in single cells over AmigaMerlin's Glide. Its builder was
    a different one, which classified every triangle.
  - The cull rule cuts more fans again, wherever a back face sits inside one.
  - A frozen frame that sends no fan gives no verdict, and the gate exits 1.
- **Exactness is shown on the host and in 3dfx's C model, not on silicon.** The gate's pictures are
  the first silicon evidence, within the limits under "What is NOT proven".
- **The 16 bpp controls may read 0, or read torn rows only.** Both are under "What is NOT proven".
  Torn rows can also give a spurious x/o `FAIL`.
- **TSE may come out UNMEASURED** (its 10 s close). Then the TSE round must be re-run with a longer
  close.
- **The tie rule may cut many fans that the C model would allow.** The log counts them.
- **The ICD's copy of the cull mode could go stale** (for example, through a context's
  `grGlideSetState`). That costs bytes, never pixels: a refusal is never a drop.
- **The last-frame counting adds a few stores at every swap** while a builder runs. It is not
  measured, and is expected to be far below the runs' spread.
- **For a release:**
  - `fxcaps.h` needs an `exact` marker for `RETROGL_STRIPS`, and its default marker must name it.
  - `test_icd_caps_source.py`'s STRIPS parser must learn `fxstrip_select`.
  - When the clone moves to this branch, `test_icd_strips_source.py`'s pin (`fxstrip_pin.h`) and
    its `fxstrip_min = fxstrip_mode(...)` regex must follow. `test_icd_strips.c` still passes on the
    new header.
- **The DOOM 3 scope is per process.** With `RETROGL_EMULATE=all`, every process is in scope, so
  strips are off everywhere.
- **`887dd1b`'s pushed message carries the imprecise gstats figure.** The forks are never
  force-pushed, so `0963f10` corrects it in the source instead.

## Files

- `README.md` (this file).
- `run_gate.sh`, the gate.
- The four cells files: `cells_xs_main.json`, `cells_xs_rt.json`, `cells_xs_d3.json`,
  `cells_xs_tse.json`.
- `xshot.py`: `trishot.py` with a 60 s close.
- `xssum.py`: the verdict, read only from the files the gate leaves.
- `selftest/`: the offline self-test (`run_selftest.sh` and its steps above, `mkgood.py`,
  `mkmock.sh`, `fake_trishot.py`, and `vacuous/`, the xstrips2 reviewer's folder of inputs).
- The DLL `opengl32_retail_v0.1.105-xstrips3_d8de66ed.dll` (not committed).
