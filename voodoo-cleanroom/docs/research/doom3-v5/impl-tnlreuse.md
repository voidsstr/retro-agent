# impl-tnlreuse — transformed-vertex reuse across passes (`RETROGL_TNL_REUSE`, ICD 0.1.94, clean-room lane)

Implementation note for research r07 T4a (and the T4b estimate), r14 and r07 section 8.
Fork `voidsstr/retro3dfx-gl`, branch `retro3dfx-094-reuse` (written on fork master `975be02` =
ICD 0.1.93; rebased onto `26d6ee5` = 0.1.93 r10, section 10).
**Measured on `.124` (2026-12-16, build `79ebc029`): no measurable gain** - DOOM 3 11.1 fps off
against 11.0-11.1 on at 640x480, 9.4 against 9.4 at 1024x768 (section 12). Default OFF and it
stays off; `RETROGL_TNL_REUSE=doom3` (only where `RETROGL_EMULATE` applies) or `=1` opts in.

## 1. What

A draw that transforms the same vertex-buffer vertices with the same transform as the draw
before it gets that draw's **clip coordinates, projected (NDC) coordinates and clip codes**
instead of computing them again. Everything after Mesa's vertex stage - texgen, the fx
driver's emit (window coordinates, colours, texture coordinates), clipping, rasterisation -
runs exactly as without the switch.

DOOM 3 draws every light interaction of a surface in two passes (three with bump mapping)
over the same VBO range, the same index list and the same modelview-projection; between
them only texgen planes, the colour, textures and blend state change (r14's trace: no
`glVertexPointer`, `glLoadMatrixf`, `glViewport` or `glDepthRange` between the passes of one
interaction). Mesa 6.2 can already hand its vertex stage's last outputs on ("replay the
sideeffects", `t_vb_vertex.c`), but only under `glLockArraysEXT`, which DOOM 3 never calls
(r07 section 4.2).

## 2. How

| piece | file | what it does |
|---|---|---|
| the decisions | `tnl/t_reuse.h` (new, pure C) | the switch parser; `tnlr_nokey` (may a draw be keyed); the key and `tnlr_key_source`/`tnlr_key_transform` (bits via `memcpy`); `tnlr_key_equal` (`memcmp` + the gathered list); `tnlr_hit`/`tnlr_record` (the one-entry store protocol); `tnlr_stat_hash`. The data generation's `retro_gen_next` is in `main/retrogen.h` since the review fixes (section 10.1: core Mesa includes nothing from `tnl/`) |
| arm | `tnl/t_array_api.c` `tnlr_arm` | right before `RunPipeline`, an array draw builds its key into `TNLcontext.reuse` and arms it; disarmed right after. Called from `_tnl_draw_range_elements` (unlocked branch only) and the `glDrawArrays` chunk loop; both behind `if (tnl_reuse_mode > 0)` |
| hit / replay | `tnl/t_vb_vertex.c` `run_vertex_stage` | first thing in the compute branch: armed and the key equals what the store holds -> `tnlr_replay` (the VB pointers and masks exactly as the compute leaves them, the clip codes from the copy); otherwise `tnlr_note_compute` records what the store will hold, and the compute runs unchanged |
| data generation | `main/bufferobj.c`, `main/mtypes.h` | `gl_buffer_object.RetroGen`: a fresh value from ONE global counter at creation, `glBufferData`, `glBufferSubData`, `glMapBuffer`, `glUnmapBuffer` |
| switch, log, caps | `drivers/glide/fxsetup.c`, `fxapi.c`, `fxcaps.h`, `fxdrv.h` | read once in `fxDoom3ReadSwitches`; `tnl reuse:` at context creation, `tnl reuse totals:` at destruction; `RETROGL_CAP:RETROGL_TNL_REUSE=0/=1`, `RETROGL_DEFAULT:...=0` |

**Which draws are keyed.** Unlocked `glDrawElements`/`glDrawRangeElements` on Mesa's range
path, on 0.1.93's compaction (rebase and gather), and `glDrawArrays` chunks - only when the
position array lives in a buffer object that is not mapped, no vertex program runs, and the
VB fits the store. Never: a locked range (`glLockArraysEXT`: Mesa's own replay serves it,
Quake III), the per-index loopback / immediate mode (Quake II), display lists, client-memory
positions (counted as "not keyed: client memory").

**Interaction with 0.1.93's compaction (`tnl_compact_drawelements`): the key is built on the
compacted SOURCE set, from the ORIGINAL array.** Compaction swaps the arrays for the draw
(a rebase points them at vertex `minv` as client memory, a gather copies the referenced
vertices into scratch arrays), so the key is never taken from the swapped array:
`tnlc_draw` passes `&saved[0]` (the position array as the GL state had it) and

- Mesa's own range path: first vertex 0, count `maxv + 1`;
- rebase: first vertex `minv`, count = the range;
- gather: the source-index list `tnlc.src` (count `nv`), compared entry by entry - the
  gathered positions are a function of exactly (buffer, generation, offset, stride, size,
  type, list), so two gathers with the same list and buffer state hold the same positions.
  A multi-chunk gather keys each chunk; with one store entry only single-chunk draws can
  hit, which DOOM 3's are (2,148 of 2,508 draws have fewer than 50 triangles, r14).

## 3. Correctness: every input of the vertex stage, and why each is covered

`run_vertex_stage`'s compute is a pure function of the inputs below; the key holds every one,
as BITS compared with `memcmp` (never as floats: `-0.0 == +0.0` and `NaN != NaN` as floats,
and a float load on x87 would quieten a signalling NaN). So a hit returns the bits a
recomputation would produce.

| input of the compute | in the key as | why that is enough |
|---|---|---|
| the position bytes of VB vertex i | buffer object (identity), its `Data` pointer, its GL name, its **data generation**, the array offset (`Ptr`), stride, size, type, first vertex, count - or, gathered, the source-index list | a buffer's bytes change only through `glBufferData`/`glBufferSubData` or a mapped pointer; each of those paths gives the object a fresh generation (`main/bufferobj.c`, 5 sites), and a mapped buffer is never keyed. The generation comes from ONE global counter, so an object created at a deleted object's address can never take a generation the old one had. No other Mesa 6.2 path in this tree writes buffer data (checked: no pack-buffer writes). Client memory can change without any call, so it is never keyed |
| the conversion of a non-float array | size, type, stride | `_ac_import_vertex` converts deterministically from the same bytes |
| `_ModelProjectMatrix` | its 16 floats (bits) and its `type` | the type picks the transform routine (`_mesa_transform_tab[size][type]`); the same floats with another type could round differently |
| `_NeedEyeCoords` and the modelview | the flag; the modelview's 16 floats + type only when set | without eye coordinates the stage never reads the modelview |
| `tnl->NeedNdcCoords` | the flag | picks `_mesa_clip_tab` vs `_mesa_clip_np_tab` |
| user clip planes | `ClipPlanesEnabled` and the enabled planes' clip-space coefficients (`_ClipUserPlane`) | a disabled plane is not read |
| FPU state | x87 precision + rounding control (`fnstcw & 0x0F00`), MXCSR rounding / flush-to-zero / denormals-are-zero (`stmxcsr & 0xE040`) | the cliptest divides on x87, the transform runs SSE; status flags and exception masks do not change a result (this build defines no `HAVE_FAST_MATH`, so the app's control word is in force) |
| vertex program | must be off (not keyable) | a program stage replaces the vertex stage |
| viewport / depth range (`_WindowMap`), render mode | 16 floats (bits), the mode | **not inputs of the reused data** (window coordinates are derived again by the emit); kept in the key as the task asked, which costs a miss only when a game changes them between two passes of one surface (DOOM 3 does not) |

**What the stage's consumers change afterwards - the one trap.** The clipper ORs plane bits
into the clip codes of the original vertices it visits (`t_vb_cliptmp.h` `POLY_CLIP`:
`clipmask[idxPrev] |= PLANE; ... &= ~PLANE`). It re-derives the bit with `IS_NEGATIVE(dp)`,
which agrees with the clip test except for signed zeros and NaN, so a stored mask could differ
from a fresh one after a clipped pass. The codes are therefore copied right after the clip test
and the user clip test (`reuse_codes`, before any consumer runs) and copied back on every hit.
The clip and NDC arrays below `VB->Count` are never written after the compute (the clipper
appends its new vertices at `Count` and up), and the masks `ormask`/`andmask` live in the
store.

**The store protocol (one entry).** `tnlr_record` runs at EVERY compute: an armed draw
leaves its key, an unarmed one (immediate mode, a locked range, a display list, a vertex
program run that reaches the stage) leaves none, so nothing reuses it. A draw the fx driver
drops before T&L (`FXD3S_SKIP`, cube/DOT3 skips) does not reach the stage and changes nothing.
Mesa's own replay branch (CVA) is untouched and never reached by an armed draw (an unlocked
array draw always flags the position input). `tnlr_replay` sets exactly what the compute
sets: `EyePtr` only with eye coordinates, `ClipPtr`/`NdcPtr` (the pointers the compute left,
recorded before its first early return - a size-3 cliptest returns the clip vector as NDC),
returns `GL_FALSE` first for an all-clipped draw (as the compute does before touching the
masks), then the codes, `ClipAndMask`/`ClipOrMask`/`ClipMask` and the `save_*` pointers.

**Position invariance (DOOM 3 lights with `GL_EQUAL` against its depth fill).** There is no
second position path: a hit hands on the bits the same routine computed for the same inputs,
and the window coordinates are produced by the same emit from them. The depth fill and the
interactions keep computing positions exactly as in 0.1.93.

## 4. What is NOT reused, and why

- **The emitted window coordinates** (the GrVertex x/y/ooz/oow). Skipping the XYZW part of the
  emit needs a second emit routine for every non-position field, compiled separately under
  `-ffast-math` (texture coordinates could round differently from the off path's in the last
  bit, which a pixel compare would flag), and the template line/point paths move x/y in place
  (`fxtris.c` LINE/POINT add then subtract 0.125/0.375 - not always exact), which would need
  tracking. Its share: the emit is 5.6 % of the frame (r07 section 2), the XYZW part ~1/5 of a
  projective vertex, the repeated passes ~1/2 of the interaction emits -> about **0.2 % of the
  frame**, below what a run can resolve. Not worth the risk.
- **Across non-consecutive draws (r07 T4b).** One store entry: DOOM 3's depth fill and its
  interactions are separated by every other surface's depth fill. The totals line counts how
  many transformed draws a 1024-slot table of recent keys held ("what a multi-entry cache could
  add") so T4b can be decided on numbers - a statistic only (a hash of a few fields), it never
  changes a draw.
- **Texgen and the rest of the pipeline** - recomputed exactly as before (DOOM 3 changes the
  texgen planes between passes anyway).

## 5. CPU vs card cost

| | |
|---|---|
| **CPU added, per keyed draw** | build a ~384-byte key (memset, 2-3 matrix copies, two FPU control reads), one `memcmp` (a miss usually stops at the first words; a hit compares it all): ~100-200 cycles. A miss also copies the key and the clip codes (`Count` bytes) and, gathered, the source list (`4 x nv` bytes) |
| **CPU saved, per hit** | the SSE transform + x87 clip test/divide (+ user planes, + eye coordinates when used) of every vertex: ~50-60 cycles per vertex; a DOOM 3 interaction draw has tens of vertices -> ~1,000-3,500 cycles per hit, against ~200 |
| **Card** | none: the same triangles and bytes reach Glide |
| **Picture** | identical by construction (the same bits) |
| **Expected** | r07 put T4a at 2-4 % of the frame; with 0.1.93's two-sided stencil and compaction already in, the repeated interaction passes are ~25 % (bump off) to ~40 % (bump on) of the transformed vertices, and transform + clip test were 6.9 % of the frame -> **+1.5-3 % fps** (bump ON 11.3 -> ~11.5-11.6 at 640x480). Close to a single run's resolution: the counters prove it works, an A-B-A judges the gain. **Measured: no gain** (section 12) |
| **Other games** | Quake II (immediate mode) and Quake III (locked arrays) are never keyed; a game drawing from client memory is counted "not keyed" and pays one test per draw |

## 6. Risks

1. **An unseen writer of buffer data** (a path that changes `Data` bytes without the five
   bumped entry points) would let a stale key match. Checked in this tree: no pack-buffer
   writes, no other writer; a future one must bump `RetroGen`.
2. **The clip-code copy** must stay where it is (after the user clip test, before any consumer).
   The source test pins the order; the native model fails when the restore is removed.
3. **Mesa state read by the stage that the key does not hold.** The table above lists every
   read of `run_vertex_stage` (and the asm routines it calls) in this tree; a change to the
   stage must extend the key (`tests/python/test_icd_tnlreuse_source.py` pins the inputs).
4. **Overhead on draws that never hit** (~100-200 cycles each): ~0.2 ms a frame at DOOM 3's
   ~1,700 misses - visible only if the hits do not pay for it; the totals line tells.
5. **One new import**: `msvcrt!memcmp` (the key compare), present on every Windows the fleet
   runs. Exports and the instruction-set floor (no SSE2) are unchanged.
6. **Two-sided stencil, DOT3, cube emulation** run after the vertex stage and are not touched.

## 7. Counters and log lines (`C:\retrogl.log`)

- context creation: `tnl reuse: RETROGL_TNL_REUSE=1 - a draw that transforms the same
  buffer-object vertices ... (tnl/t_reuse.h)` (or `=0 - every draw transforms its vertices`;
  an unknown value says `[unknown value: the default (0) applies]`);
- context destruction (switch on): `tnl reuse totals: RETROGL_TNL_REUSE=1 - N draw(s) keyed:
  H reused the draw before's transformed positions (V vertices not transformed again), M
  transformed (a new key); not keyed: C with positions in client memory, O other (...); a
  1024-slot table of recent keys held R of the transformed ones (RV vertices) ...`
- also fixed: the `caps:` line stopped at 1024 bytes in 0.1.93 and dropped the tail of the
  marker table (the `RETROGL_TNL_*` markers) without a word; a marker that does not fit now
  starts the next `caps:` line.

## 8. Hardware test plan (`.124`, run by the lead)

*Run on 2026-12-16 with build `79ebc029` (cells 1-2 below, without the captures): no gain -
section 12. What is left to run is section 10.4, as revised there.*

Box and method as round 5 of `vcr-kmd/evidence/perf_1215/doom3_093/`: V5 6000, 4 chips no AA
(cfg 5), 32-bit, vsync off, our whole stack (vcr-kmd, h5 Glide `0fa2da0a`, this ICD as the
system ICD), stock `DOOM3.exe` 1.3, `timedemo demo1 usecache`, Low spec, one clean safe-reboot
per round, every arm in that one boot.

1. Stage the built ICD - `vcr-kmd/evidence/tnlreuse_1216/opengl32_retail_v0.1.94_tnlreuse_79ebc029.dll`,
   md5 `79ebc029fb337ca5862b67a51ee23e02` - as `system32\retroicd.dll` (a rebuild from the
   branch gets another md5: re-run `bash voodoo-cleanroom/tools/tnlreuse_wine.sh <dll>` on it
   first; exit 0 = same vertex stream off/on and the expected counts).
2. Cells, A-B-A in one boot:
   - A: `RETROGL_TNL_REUSE` unset, `+set image_useNormalCompression 1` (bump ON), 640x480;
   - B: `RETROGL_TNL_REUSE=1`, otherwise as A;
   - A again;
   - B and A at 1024x768 (bump ON);
   - B and A with `RETROGL_DOT3=skip` (bump pass skipped), 640x480;
   - Quake II demo1 and Quake III four, 1024x768x32, B vs A (expected neutral).
3. What to look at:
   - `C:\retrogl.log` for each DOOM 3 run (`split_retrogl.py`): the `tnl reuse:` line says 1;
     the `tnl reuse totals:` line. Expected for bump ON: reused draws about 2/3 of the
     interaction draws (two of three passes; r14: 812 interactions a frame -> ~1,600 hits a
     frame; round 2 of 0.1.93 counted 794,785 DOT3 draws - one per interaction - in its
     1024x768 run, so ~1.6 M hits there), V in the tens of millions, "client memory" small (GUI/2D),
     "other" ~0, the recent-key figure = the T4b potential. For Quake II / III: 0 keyed (both
     never reach a keyed path - their totals line shows "0 draw(s) keyed").
   - fps: B >= A in both A runs; +1.5-3 % expected. A B below A means the key costs more
     than it saves - read the totals before concluding anything.
   - the picture: matched-frame captures (`d3shots_093.py`, frames 300/900/1500) of A and B.
     The demo drifts a few frames between runs, so judge by eye: lit surfaces without speckle
     or z-fighting (`GL_EQUAL` invariance), the bump shading and the player's hand as in r8,
     shadows unchanged.
4. What proves it worked: the totals line with H > 0 and V large on DOOM 3, B >= A on DOOM 3,
   Quake II/III unchanged, and the same picture. What would prove it wrong: any lighting speckle
   or missing light on B only (report the frame; `RETROGL_TNL_REUSE=0` restores 0.1.93's path).

## 9. Build and tests (2026-12-16, off-box)

- ICD built from branch `retro3dfx-094-reuse` `573ce02` with `build-mesafx-retail.sh`
  (`.buildnum` 93 -> stamped 0.1.94, experimental): **md5 `79ebc029fb337ca5862b67a51ee23e02`**,
  kept as `vcr-kmd/evidence/tnlreuse_1216/opengl32_retail_v0.1.94_tnlreuse_79ebc029.dll`;
  imports = 0.1.93 r8's + `msvcrt!memcmp`, exports identical (1933), no SSE2 instruction; no
  new compiler warning.
- **End to end on that DLL, under Wine** (`tools/tnlreuse_wine.sh`, a recording fake glide3x
  from `tools/glide3rec_gen.py`, the probe `tools/tnlreuse_probe.c`; evidence
  `vcr-kmd/evidence/tnlreuse_1216/`): 20 steps of DOOM 3-shaped passes and every invalidation
  input above (matrix, `glBufferSubData`, `glBufferData`, a mapped write, client memory,
  `glDrawArrays`, `glDrawRangeElements`, a clip plane, the depth range, locked arrays, an
  immediate draw between, all clipped, `w = 0` volumes through the clipper, 16-bit indices,
  eye-space lighting, a b a). **The vertex stream sent to Glide is the same bits with the
  switch off and on at every step**, and the ICD's own totals are exactly the probe's
  expectation: 44 keyed, 16 reused (3,896 vertices not transformed again), 28 transformed, 2 not
  keyed (client memory). A build with the data generation left out of the key fails it at
  step 06 (`subdata between`). The shipped 0.1.93 r8 (`d72360b1`) sends the identical stream at
  all 20 steps - the off path, and the on path, are 0.1.93's output.
- `tests/native/test_icd_tnlreuse.c` (13 tests: the switch words; which draws may be keyed;
  generations never repeat; every input of the stage in the key and nothing it does not read;
  bits not values (-0.0, NaN payloads, a signalling NaN); the gathered list entry by entry; the
  store protocol; a list longer than the copy; the statistic; and a model of the stage and the
  clipper in which reuse ON hands every draw the bits reuse OFF computes, with a stale-key trap
  after an unkeyed draw) + `tests/native/t_reuse_pin.h`. Five deliberate breaks (no code
  restore, no record, an unkeyed compute keeping the key, the generation out of the key, a
  float compare of the matrix) each fail it.
- `tests/python/test_icd_tnlreuse_source.py` (11: the pin; the switch read and default; the
  markers; the off path arms nothing; only an unlocked range arms, from the original array;
  every stage input in `tnlr_arm`; the replay mirrors the compute and Mesa's own replay is
  upstream's; the five generation bumps; the other pipeline runners never arm; the log lines;
  every caps marker reaches the log). Five deliberate source breaks each fail it.
- `tests/python/test_icd_doom3_source.py`: `RETROGL_TNL_REUSE` read by getenv with the others
  and its markers checked against `tnlr_mode` (`OTHER_PARSERS`).

## 10. Review fixes, the 0.1.93 audit's "reuse" group, the rebase (2026-12-16, off-box)

The fork branch `retro3dfx-094-reuse` was rebased onto fork master `26d6ee5` (0.1.93 r10) with no
conflict: `08ba675` the feature (was `573ce02`), `ffbf107` its review fixes, `6caafb4` the audit
fixes. retro-agent `worktree-tnlreuse` was rebased onto `492fd025` (one conflict:
`tests/python/test_icd_doom3_source.py`, where master added the r10 tests at the same place -
both kept). Pins re-checked: `t_reuse_pin.h`, `retrogen_pin.h` and master's `fxdoom3_pin.h` equal
the fork's files.

### 10.1 The review (`review_tnlreuse.json`)

| # | issue | what was done |
|---|---|---|
| 1 (major) | `test_icd_doom3_source.py` checked `RETROGL_TNL_REUSE` against any clone with `fxdoom3.h`, so it FAILED on a 0.1.93 clone (the main tree's shared one) | a switch's getenv/marker checks apply only where its parser header exists (`_other_parsers`); two tests run those checks against real trees built from the fork's history: fork master `26d6ee5` must pass, and a 0.1.94 tree whose getenv was renamed must still fail |
| 2 | the Wine probe never ran reuse over DOOM 3's paths, nor a clip code the clipper changes | `--doom3` over a fake Napalm board (`glide3rec_gen.py` `GLIDE3REC_BOARD=napalm`: the PIXEXT/COMBINE/... extensions, the Napalm entry points as stdcall no-ops) with `RETROGL_EMULATE=all`: DOT3 per-vertex and palette draws as the reused pass, a cube draw dropped between two passes, a two-sided stencil volume drawn twice; two user clip planes; a vertex ON a clip plane with a -0.0 distance (the clip test calls it inside, the clipper's sign-bit test outside, so the clipper ORs the plane bit into its code - the case the clip-code copy exists for). All the same bits off and on (section 10.3) |
| 3 | 32-bit process-global counters (wrap in a long session; a `vid_restart`'s totals included the first context) | `TNLcontext reuse_n`, 64-bit, per context; the recent-key table per vertex stage; printed by `tnlr_u64_dec` (Windows 98 / XP msvcrt has no `%llu`); a `[COUNTS DISAGREE]` flag if reused + transformed ever exceeds keyed |
| 4 | `1` keys in every process: left in `HKCU\Environment` it changes every later GL benchmark | a third value, `doom3`: on only inside `RETROGL_EMULATE`'s scope (`tnlr_active(mode, fxem_scope)`, read after the scope); the logs name the value and say "on (this process is in RETROGL_EMULATE's scope)" or "off (... not in ...)". `1` still means every process; `0` stays the default |
| 5 | window coordinates are not reused | unchanged, as section 4 argues (about 0.2 % of the frame, a second emit routine) |
| 6 | housekeeping | the generation moved to `main/retrogen.h` (core Mesa includes nothing from `tnl/`; a test checks every `main/*.[ch]`); CHANGELOG 0.1.94 and README section 15.2; the findings entry is on `retro-3dfx` branch `findings-icd094-reuse` (`7b5aa6e`, pushed; for the lead to land - an earlier version of this row said a branch existed when none had been pushed) |

### 10.2 The audit's "reuse" group (`audit_reuse.json`)

1. **MAJOR - a failed grow left a freed block in use (`t_array_api.c`).** Mesa 6.2's
   `_mesa_realloc` mallocs, copies and frees the old block even when the malloc failed. The four
   grows of `RETROGL_TNL_COMPACT` (on by default in every OpenGL process since 0.1.93) returned
   `GL_FALSE` but kept the freed pointer and its old size: the next draw that fitted wrote
   indices, stamps, remap entries or vertex data into freed memory, and the next grow freed it a
   second time. **Fixed:** `tnlc_realloc` gives the grows C realloc's contract (on failure the
   old block is untouched). If `stamp` grows and `map` then fails, both blocks stay live and
   `mapsize` stays the old size. `fxd3PaletteForDraw`'s per-vertex colour array had the same
   shape; it now stores the NULL and a size of 0, so its existing guard skips the per-vertex term
   for that draw. **Test:** `tests/python/test_icd_compact_real_mesa.py` extracts the whole
   compaction region of the TRUE `t_array_api.c` into two units (as it is; and with only the four
   grows calling `_mesa_realloc` - checked equal to `26d6ee5`'s), adds `_mesa_realloc` verbatim
   from `main/imports.c`, and runs `tests/native/harness/icd_compact_real.c` over an allocator
   that fails one chosen malloc and quarantines every freed block behind a canary. Five
   scenarios (the index list, the stamp map, the remap table after the stamp grew, a gathered
   array, a grow after a failed grow): the fix falls back on the failing draw, then draws exactly
   with no freed block touched; 0.1.93's grows write a freed block (S1-S4) and free one twice
   (S5) on the same data.
2. **The compaction's sums wrapped** (`unsigned long` is 32-bit on Win32; one DOOM 3 demo1 run adds
   206 M indices: about an hour of play). **Fixed:** all five draw counters and the three sums
   are `unsigned long long`, declared the same in `fxapi.c`'s block-scope extern (the compiler
   cannot check that one), printed with `%.0f` from doubles (exact below 2^53). The sums are now
   added only for draws that were really compacted: a gather that declined after the add (a
   non-triangle draw over 3000 vertices, a failed grow) used to be counted.
3. **Dropped DOT3/cube draws still paid for setup.** `fxRunPipeline` dropped an `FXD3S_SKIP` draw
   only after `fxSetupFXUnits`: its normal map was downloaded when not resident and stamped
   `lastTimeUsed` (the eviction scan then ranks it above textures that ARE drawn), and its
   combine, blend and render state were chosen and sent. **Fixed:** the skip returns right
   after `fxCheckIsInHardware` (which sets `d3state`), leaving `new_gl_state` and `new_state`
   pending, so the next drawn draw sets everything up from its own state (`fxSetupFXUnits` only
   derives Glide state from the current GL state per dirty bit; the clear, bitmap and pixel
   paths call it themselves). Exactness: with reuse unset, this build and the r10 release send
   the identical vertex stream under Wine with `RETROGL_DOT3=skip`, including the passes drawn
   right after the dropped ones. (That run hashed vertices only; the effective Glide state was
   compared later - section 13.3: equal but for a palette no later draw samples.) The panel's DOT3 and cube-map help no longer say a dropped draw
   costs "no CPU time". Not done: dropping at dispatch (section 11).
4. **The gather's copy called `_mesa_memcpy` per vertex per array.** **Fixed:** 4/8/12/16-byte
   elements are copied by constant-size `__builtin_memcpy` (the release codegen for 16 bytes is
   four mov pairs; the only `_mesa_memcpy` calls left in `tnl_compact_drawelements` are the
   inlined grows and the default case). Same bytes: the harness draws 1, 4, 6, 8, 12, 16 and
   24-byte elements byte-exact. The rest of that finding is judged in section 11.
5. **The small-draw finding** - section 11.

**Mutation check.** Ten deliberate breaks of the fork's fixes (the helper freeing on failure, the
grows back on `_mesa_realloc`, the palette's old shape, a 32-bit sum, the sums back before the
decision, a wrong inline size, the per-vertex call back, the skip after the setup again, the skip
clearing the pending state, the old panel text), each applied alone to a copy of the fork: every
one fails `test_icd_compact_real_mesa.py` and/or `test_icd_audit_reuse_source.py`.

### 10.3 Build and off-box evidence

- **ICD `dfce8fe3e907ecc2bc974be75c342080`** (2,836,861 bytes, stamped 0.1.94), from `6caafb4`:
  `vcr-kmd/evidence/tnlreuse_1216/opengl32_retail_v0.1.94_tnlreuse_dfce8fe3.dll`. Imports = r10's
  + `msvcrt!memcmp`, no libgcc import; exports identical (966); no SSE2 instruction.
- **Wine, nine runs** (`tools/tnlreuse_wine.sh <icd> <out> <reference>`, evidence
  `vcr-kmd/evidence/tnlreuse_1216/wine_dfce8fe3/`): the same vertex stream at 22 Voodoo3 steps
  off / `1` / `doom3` (out of scope: off), and 26 DOOM 3 steps off / `doom3`; the totals equal
  the probe's (Voodoo3: 48 keyed, 18 reused, 4,152 vertices not transformed again, 30
  transformed, 2 client; DOOM 3: 59 keyed, 24 reused, 5,132 vertices, 34 transformed, 1 dropped,
  2 client); DOOM 3's paths taken alike off and on; and with reuse unset the vertex stream of
  the r10 release, also under `RETROGL_DOT3=skip` (vertices only; the state: section 13.3).
- **Tests:** `native/test_icd_tnlreuse.c` (15), `python/test_icd_tnlreuse_source.py` (13),
  `python/test_icd_compact_real_mesa.py` (40 checks), `python/test_icd_audit_reuse_source.py` (7),
  `python/test_icd_doom3_source.py` (the switch checks gated on the parser header, two history
  tests, the dropped-draw order check made release-neutral), `native/test_3dfxctl_logic.c`
  unchanged and green.

### 10.4 Hardware test plan, revised (supersedes the build named in section 8)

*Written before the A/B of section 12; section 12.3 is the plan now - it keeps the skip-reorder
pair below as its first item and drops the reuse A/B, which has been run.*

Stage `opengl32_retail_v0.1.94_tnlreuse_dfce8fe3.dll` as `system32\retroicd.dll`. Everything in
section 8 stands, with these changes:

- For DOOM 3's B cells use `RETROGL_TNL_REUSE=doom3` (or `1`); `doom3` also proves the scope:
  leave it set for the Quake II / III cells, whose logs must read `RETROGL_TNL_REUSE=doom3 - off (this
  process is not in RETROGL_EMULATE's scope)` with no totals line, and whose fps must not move.
- The totals line is now per context: `tnl reuse totals: RETROGL_TNL_REUSE=doom3 (this context) -
  N draw(s) keyed: H reused ... (V vertices ...), M transformed, D dropped before the transform
  ...`. A `[COUNTS DISAGREE]` in it is a defect - report it.
- **The skip reorder, one extra pair in the same boot:** `RETROGL_DOT3=skip`, 640x480, reuse unset,
  this build against 0.1.93 r10 (`def82204`). Expect the same fps or slightly higher (no normal
  map downloaded or stamped for a dropped draw), the same `doom3 totals` (`dropped by
  RETROGL_DOT3=skip` about 917,000), and the same captures. A difference in the picture after a
  dropped pass would mean a state the drop left pending was never set up - report the frame.
- `tnl compact totals` now prints `%.0f` numbers; they should match the earlier runs' (the
  `shots/*_retrogl.log` of `perf_1215/doom3_093/`) to within the demo's run-to-run drift (about
  206 M indices in a 640x480 run).

## 11. The performance findings not changed, with their numbers

The audit raised three performance findings against 0.1.93's compaction and skip. Where the fix
was exact and plainly cheaper it went in (section 10.2: the inline gather copy, the skip before
the unit setup). The rest, with what decided each:

1. **One chunk for a gathered `GL_TRIANGLES` draw whose vertices fit** (the 3000-index step).
   - *Frequency on DOOM 3:* r10's bump-ON demo1 log (`perf_1215/doom3_093/shots/r10_bump_retrogl.log`,
     two runs) counts 1,182,595 gathered draws in 1,190,207 chunks and 1,183,911 in 1,191,539: 7,612
     and 7,628 extra pipeline runs in a run of 2,148 frames, 3.5 a frame (0.64 % of gathered draws;
     the build-r5 capture log `r5_bump_retrogl.log` gives the same 7,612: 1,184,237 in 1,191,849 -
     an earlier version of this note put those numbers under the r10 log's name).
   - *Cost:* at r07's ~0.9 us of per-run overhead (pipeline and array binding 1.6 ms + render
     dispatch 0.6 ms over ~2,500 runs a frame), about 3 us a frame - 0.004 % of an 86 ms frame.
     The vertices shared across a chunk boundary are transformed twice; at ~100 per boundary
     (a coherent mesh) that is ~350 transforms a frame (~16 us); even at the bound (every chunk's
     whole 3,000) it is ~0.5 ms (0.55 %).
   - *Why not changed:* it is not exact. `fxd3PaletteForDraw` builds a DOT3 draw's palette from
     the light vectors of the vertices in its pipeline run (`[0, VB->Count)`), so one chunk
     instead of three changes the bump palette of every DOT3 draw over 3,000 indices. A few
     microseconds a frame do not justify a picture change nobody has looked at on the card.
2. **A cost model instead of the 1.25 density test** (Mesa's range path drew some 1.25-2 density
   draws more cheaply than the gather).
   - *On the card:* the compaction as a whole measured neutral in DOOM 3 (round 2, build r4
     `1f7cf2aa`, one boot: bump skipped 13.3 fps with it and 13.3 with `RETROGL_TNL_COMPACT=0`;
     bump ON 12.1 and 12.0 - an earlier version of this note said round 5, which had no such pair), so
     the draws it slows are at most balanced by those it speeds, within one run's resolution.
   - *What moved:* the auditor put the break-even near 2 (r07's own estimate was ~1.3) because
     of the out-of-line copy call per vertex per array; that call is gone (section 10.2), which
     moves the break-even back toward r07's figure.
   - *Why not changed:* the verifier's replacement (`saved*16 > count + na*uniq`) carries an
     uncalibrated constant, and rerouting a DOT3 draw to the range path also changes its palette
     (the range path's vertex buffer holds the unreferenced vertices of `[0, max]` too, and the
     palette samples them) - the verifier says as much. It needs `.124` calibration and a look at
     the bump picture; not clearly right off the box.
3. **Small `glDrawElements` taken off the immediate path.**
   - *Host numbers (the verifier's, ns per draw, 0.1.92 / 0.1.93):* one unlocked client array,
     1,000 six-index draws, nothing between: 108 / 135; a `glColor` between: 81 / 198; a
     `glBindTexture` between: 353 / 192; a `glVertexPointer` between: 328 / 166; two-quad draws:
     207-213 / 166-183. The auditor's floor (DrawArrays' 10/30) fixes the first two rows and
     brings back the third and fourth (357-361, 329-330); the verifier's alternative probes
     `FLUSH_STORED_VERTICES` with a back-off counter.
   - *Worst case:* +117 ns a draw; 1,000 such draws a frame = +0.12 ms on the host.
   - *Why not changed:* no fleet title sends that pattern - Quake III and RTCW lock their arrays
     (they never reach the compaction), Quake II and GoldSrc draw in immediate mode, DOOM 3
     re-specifies `glVertexPointer` before every draw (so it never shared a vertex buffer). The
     fix is stateful logic on the default path of every OpenGL process for a regression no title
     shows. Revisit with a title that does.
4. **Dropping a skipped draw at dispatch** (before the index scan, the compaction and the array
   binding; the setup part is fixed, section 10.2).
   - *On the card:* DOOM 3 with `RETROGL_DOT3=skip` drops 917,476 draws a run (26 % of
     3,541,536 `glDrawElements`; the build-r5 capture log `r5_skip_retrogl.log`). Round 2 (build r4,
     one boot) ran that mode at 13.3 fps with the dropped draws compacted AND at 13.3 with them
     taken through the per-index loopback (`RETROGL_TNL_COMPACT=0`),
     the dearer path - a large change in what a dropped draw costs before the drop moved nothing
     the timedemo can see (about 0.1 fps, 0.75 %).
   - *Why not changed:* it needs a new driver hook in tnl's three draw entry points that runs
     the classification before the index scan; for less than the measurement's resolution it is
     not worth that coupling. The revised hardware plan (10.4) measures the setup part.

## 12. Measured on `.124`: no gain (2026-12-16) - what is left, two branches, and landing them

### 12.1 The A/B (run by the lead; `vcr-kmd/evidence/perf_1216/tnlreuse/`)

Build `79ebc029` (the switch as first written: fork `573ce02` on 0.1.93 r8, before the review and
audit fixes - none of which changes what a reused draw receives; the Wine runs of section 10.3 show
the same stream). `.124`, 4 chips no AA (cfg 5), 32-bit, one clean boot, `RETROGL_TNL_REUSE=1`:

| cell | reuse off | reuse on |
|---|---|---|
| DOOM 3 1.3 stock exe, bump ON (`image_useNormalCompression 1`), 640x480, A-B-A-B | 11.1 / 11.1 | 11.0 / 11.1 |
| DOOM 3, 1024x768 | 9.4 | 9.4 |
| Quake III timedemo 1024x768x32 (locked arrays: never keyed) | 121.4 | 121.8 |

- **No gain at either resolution**; the A-B-A-B spread is 0.1 fps. Section 5's estimate was +1.5-3 %
  (0.17-0.33 fps at 11.1) - twice to three times that spread - so a gain of that size would most
  likely have shown.
- **What the run does not say:** it did not keep `C:\retrogl.log`, so the `tnl reuse totals` line -
  how many draws were keyed and reused on the card - is unrecorded. "No gain" fits two readings:
  the draws were reused (as under Wine) and the transform they skip is not where this Athlon XP's
  DOOM 3 frame goes (the compaction, which also removes vertex work, measured neutral too, round 2
  of `perf_1215/doom3_093/`), or DOOM 3's real draws missed. Only a totals line from the card can
  tell them apart (12.3, item 2). The matched-frame captures were not taken (the work was paused).
- **So the switch stays OFF by default** (as it always was); nothing in the release depends on it.

### 12.2 Two fork branches - the audit fixes do not depend on the switch

The 0.1.93 audit's "reuse" group (section 10.2) is on the DEFAULT path of every OpenGL process - the
MAJOR finding is a use-after-free in `RETROGL_TNL_COMPACT`, which is on by default - so those fixes
must land whatever is decided about reuse. They now exist twice:

| branch | head | what | build (stamped 0.1.94) |
|---|---|---|---|
| `retro3dfx-094-reuse` | `6caafb4` | `RETROGL_TNL_REUSE` (default off) + its review fixes + the audit fixes | `dfce8fe3` |
| `retro3dfx-094-compactfix` | `56d102b` | the audit fixes alone, on 0.1.93 r10 (`26d6ee5`) | `b7ee55df` |

- `56d102b` is `6caafb4` cherry-picked onto r10 with one conflict (`tnlc_draw`'s call in the rebase
  branch, resolved to r10's signature); **its +/- lines are byte-identical to `6caafb4`'s**.
- `b7ee55df`: imports and exports identical to r10's (no `memcmp`), no SSE2, the same compiler
  warnings. Under Wine (`vcr-kmd/evidence/tnlreuse_1216/wine_compactfix_b7ee55df/`) all 122 STEP
  lines agree, i.e. **the same vertex stream as the r10 release** on the Voodoo3 steps, on DOOM 3's
  paths and with `RETROGL_DOT3=skip`; the runner's verdict says FAILED only on the `tnl reuse` log
  lines a build without the switch cannot write (since section 13.3 the runner tells such a build
  from its image and does not ask for them; the state comparison is there too).
- The retro-agent tests run on either branch: `test_icd_compact_real_mesa.py` reads from the region
  how many arguments its draws pass (8 with the reuse key, 5 without) and widens the 5 with a shim
  (`test_the_draw_arity_follows_the_tree`); on the compactfix tree the harness passes all 41, the
  audit source checks pass, and the reuse checks skip loudly (no `tnl/t_reuse.h`).
- `dfce8fe3` was also rebuilt from `6caafb4` after the retro-agent rebase: 6 bytes differ (the two
  link time stamps and the PE checksum), the code is the same.

The choice is the lead's: land `retro3dfx-094-compactfix` if the switch is dropped, or
`retro3dfx-094-reuse` to keep it as an opt-in experiment (its off path is r10's stream under Wine;
what it costs switched off is a few flag tests per draw - `tnl_reuse_mode` around each pipeline
run, `reuse.have` in the vertex stage - and one 64-bit increment per buffer-object write).

### 12.3 Hardware plan, what is left (supersedes 8 and 10.4)

Box and method as before (`.124`, cfg 5, 32-bit, our whole stack, stock `DOOM3.exe` 1.3, `timedemo
demo1 usecache`, one clean `safe-reboot.py` boot, every cell in it).

1. **The audit fixes** - whichever branch lands, reuse UNSET; that build against r10 (`def82204`)
   in the same boot:
   - `RETROGL_DOT3=skip`, 640x480: the same fps or slightly higher (a dropped draw no longer
     downloads or stamps its normal map), the same `doom3 totals` (about 917,000 `dropped by
     RETROGL_DOT3=skip`), the same captures (`d3shots_093.py`, frames 300/900/1500, by eye). A
     difference after a dropped pass would be state the drop left pending that was never set up:
     report the frame. Look hardest at the PALETTED surfaces (bump passes on paletted normal
     maps) drawn right after a dropped one: the card's palette is the one place the Wine state
     comparison found a difference (section 13.3 - a palette no draw sampled there).
   - bump ON (`image_useNormalCompression 1`), 640x480: the same fps (r10: 11.6) and captures.
   - `tnl compact totals` in `%.0f` numbers matching the earlier logs to drift (~206 M indices).
   - Quake II demo1 and Quake III four, 1024x768x32: neutral (immediate mode and locked arrays
     never reach the compaction).
   - The use-after-free fix needs a failed allocation and cannot be shown on the card: the harness
     (`test_icd_compact_real_mesa.py`) is its proof.
2. **Only if the switch is kept** (branch `retro3dfx-094-reuse`): one DOOM 3 run with
   `RETROGL_TNL_REUSE=doom3`, keeping `C:\retrogl.log` (`split_retrogl.py`): the `tnl reuse totals`
   line says whether DOOM 3's draws were reused on the card (H > 0, V in the tens of millions, no
   `[COUNTS DISAGREE]`). Leave the value set for a Quake III run: its log must say `off (this
   process is not in RETROGL_EMULATE's scope)`. No new fps A/B is needed.

### 12.4 Landing with the other 0.1.94 tracks (rewritten after the second review, section 13)

- **The 3dfx Control Panel's marker list - read this before merging three ICD tracks.** The
  panel collects an ICD's capability markers (fork `fxcaps.h`) into `CTL_CAPS_MAX` bytes
  (`scripts/3dfx/3dfxctl/ctl_logic.h`). Panel 2.3.0 - the one on the share (md5 `77d483b4`), so
  the one `.124` gets - holds **1536** and keeps **no** marker when they do not all fit: every
  gated choice then disappears from the panel without a word, `RETROGL_DOT3=skip` (step 1 of
  12.3) among them. Bytes the list needs, measured with the panel's own `ctl_caps_collect`:

  | ICD table | markers | bytes | panel 2.3.0 (1536) |
  |---|---|---|---|
  | 0.1.93 r10 = `retro3dfx-094-compactfix` | 38 | 1259 | fits |
  | `retro3dfx-094-cube` `21ecaae` | 39 | 1292 | fits |
  | `retro3dfx-094-palette` `c1395e9` | 42 | 1392 | fits |
  | `retro3dfx-094-reuse` `6caafb4` | 42 | 1395 | fits |
  | compactfix + palette + cube | 43 | 1425 | fits (111 free) |
  | **reuse + palette + cube** | **47** | **1561** | **OVERFLOWS: the panel offers no gated choice** |

  Panel 2.4.0+ (branch `worktree-panel24`: `CTL_CAPS_MAX` 8192; an overflow keeps what fit and is
  reported in the log, `/report` and the row) takes all of them, but it is not published. So:
  **land `retro3dfx-094-compactfix`**, or publish panel 2.4.x before an ICD carrying reuse +
  palette + cube reaches a box. The four `RETROGL_TNL_REUSE` markers stay on the reuse branch:
  panel 2.4.x's `RETROGL_TNL_REUSE` row gates on `=doom3` and `=1` (`fork_source_support.py`
  `PENDING_MARKERS`). `tests/python/test_icd_caps_fit_panel.py` compiles the TRUE collector of
  the checkout's panel over the TRUE table of the clone's checkout - at a landing, the merged
  table - and fails when it does not fit with 64 bytes free: merged reuse + palette + cube fails it
  against panel 2.3.0 and passes against panel 2.4.x (checked).
- **Palette track** (`retro3dfx-094-palette` `c1395e9`) fixes two of the same things: the
  `fxd3PaletteForDraw` realloc (`fxd3pal.h` `fxd3p_col_grow`, a new block before the old one is
  freed) and the `caps:` line cut at 1 KB (`fxapi.c`). Both hunks conflict textually with this
  branch; **keep the palette track's version of each** (the same fix). This branch's
  `test_the_dot3_per_vertex_array_keeps_no_freed_pointer` accepts that version (no `_mesa_realloc`
  left in `fxd3PaletteForDraw`) and still fails r10's; `test_every_capability_marker_reaches_the_log`
  checks the loop's shape, which both versions have.
- **Cube track** (`retro3dfx-094-cube`, now `21ecaae`; the first version of this note read
  `6639574`) edits the same `FXD3S_SKIP` block of `fxRunPipeline`, which this branch moved before
  `fxSetupFXUnits`. Keep the block where this branch put it (the state left pending) and carry
  **all three** of the cube track's new `d3why` reasons into it, before the final `else`:
  `FXD3_WHY_CF_NOTREADY` -> `fxcf_notready++`, `FXD3_WHY_CF_SOFT` -> `fxcf_soft++`,
  `FXD3_WHY_CF_PALETTE` -> `fxcf_paletted++` (a paletted-cube drop left to the `else` would count
  as `fxcm_skipped`, so the totals' "cube draw(s) dropped" would be wrong and `fxcf_paletted`
  would read 0). The cube track's own `FXD3S_CUBE && !cfRasterOK` drop must STAY after
  `fxDDChooseRenderState` (it reads `cfRasterOK`, which that function sets). Its
  `fxd3_resetup` (in `fxCheckIsInHardware`) raises `FX_NEW_TEXTURING` when `d3state` changes;
  with the early return that bit stays pending with the others until the next drawn draw, which
  is what the reorder relies on. `test_icd_doom3_source.py`: take this branch's
  `test_a_dropped_draw_never_reaches_tnl` (the cube worktree still has master's "state must be
  consumed first" line, which fails once the skip moves); `test_a_dropped_draw_is_dropped_before_its_units_are_set_up`
  (`test_icd_audit_reuse_source.py`) accepts the extra counters.
- **How the fork lands matters to the tests now** (section 13.2): the guards of the audit fixes
  and of the switch run on a clone whose HISTORY holds their commits (`6caafb4` / `56d102b`;
  `08ba675`) or a commit carrying one of their subject lines. A fast-forward, a merge, a
  cherry-pick or a rebase keeps that; a squash with a NEW message does not - then add the landed
  commit to `tests/python/icd_fork_history.py` (`AUDIT_FIXES` / `REUSE`, `commits`) in the same
  change, or the guards skip loudly on the landed clone.
- **If `retro3dfx-094-compactfix` lands** (the switch dropped), this retro-agent branch carries
  material about code no shipped DLL has. Drop it, or keep it explicitly as the record of an
  unlanded experiment:
  - tests that describe the switch: `tests/native/test_icd_tnlreuse.c`, `tests/native/t_reuse_pin.h`,
    `tests/native/retrogen_pin.h` (they test pinned copies and keep passing), and
    `tests/python/test_icd_tnlreuse_source.py` (skips loudly on a compactfix clone, its message
    says "an unlanded experiment"); `test_icd_doom3_source.py`'s `OTHER_PARSERS` /
    `OTHER_CHANGES` entry for `RETROGL_TNL_REUSE` (dormant there); `icd_fork_history.py`'s `REUSE`
    and the reuse cases of `test_icd_fork_history.py` (they read the fork's history and skip
    loudly when the branch's commits are gone);
  - prose: the `RETROGL_TNL_REUSE` bullet of CHANGELOG 0.1.94, README 15.2's 0.1.94 paragraph,
    the tests/README rows - rewrite them to "0.1.94 = the audit fixes; `RETROGL_TNL_REUSE` was an
    experiment that measured no gain (branch `retro3dfx-094-reuse`, not shipped)";
  - the panel track: its `RETROGL_TNL_REUSE` row and the two `PENDING_MARKERS` lines (no shipped
    ICD would declare them, so the row would never be offered);
  - KEEP the tools (`tnlreuse_probe.c`, `tnlreuse_wine.sh`, `glide3rec_gen.py` drive any ICD; on
    a build without the switch only the reuse-log checks fail, as in `wine_compactfix_b7ee55df`),
    the evidence folders (`tnlreuse_1216/`, `perf_1216/tnlreuse/`; `test_icd_caps_fit_panel.py`
    reads two of their DLLs), the audit-fix tests and `test_icd_caps_fit_panel.py`.
- **Rehearsed (2026-12-16, a scratch clone; nothing pushed):** `6caafb4` + `c1395e9` + `21ecaae`
  merged and resolved as above - `fxcaps.h` and the two `fxapi.c` additions (the reuse and
  `d3pal` log lines, the include) keep both sides, the palette's realloc and `caps:`-line hunks,
  the cube's `doom3 totals` arguments (18 `%lu`, 18 arguments: its format adds `fxcm_nulls`,
  `fxcm_freed`, `fxd3_resetups`) followed by both new totals blocks, the cube's three counters in
  the moved skip block and its `cfRasterOK` drop after `fxDDChooseRenderState`. On the merged
  tree this track's tests pass (the history gates through the merge commits included), with two
  EXPECTED landing failures: `tests/native/fxdoom3_pin.h` (the cube track changed `fxdoom3.h` -
  copy it again) and `test_icd_caps_fit_panel.py` against panel 2.3.0 (47 markers, 1561 bytes; it
  passes against panel 2.4.x). The rehearsal also found that `tools/tnlreuse_wine.sh` could not
  read the cube track's longer `doom3 totals` line (a `; <n> DOT3-state change(s) raised the
  texture setup themselves` clause before the stencil one): its parser now takes both formats
  (`test_glide3rec_state.py`). Not built: the merged ICD was not compiled.
- **Glide tracks**: no overlap (ICD only).

## 13. Second review (2026-12-16, evening, off-box): four issues, what was done

### 13.1 The 3dfx Control Panel's marker list (major)

The four `RETROGL_TNL_REUSE` capability markers grow the ICD's table from 1259 to 1395 bytes; panel
2.3.0 (the published one) holds 1536 and keeps none on an overflow, and merged with the palette
(+4) and cube (+1) tracks the table needs 1561. Verified with the panel's own `ctl_caps_collect`
over tables compiled from each branch's `fxcaps.h` (numbers in 12.4) and over the three committed
DLLs (r10 `def82204` 38 markers / 1259 bytes, `dfce8fe3` 42 / 1395, `b7ee55df` 38 / 1259: each image
carries exactly its commit's table). What was done:

- the panel side is the panel track's, and it is done there: panel 2.4.0+ (`worktree-panel24`)
  holds 8192 bytes, keeps what fit and reports an overflow (its audit finding 4); its collector
  takes the 47-marker union (checked). Not duplicated here (it would conflict), not published
  (the lead's call);
- the markers stay on `retro3dfx-094-reuse`: panel 2.4.x has a `RETROGL_TNL_REUSE` row gated on
  `=doom3` and `=1`, and the convention is one marker per value plus the default;
- `tests/python/test_icd_caps_fit_panel.py` ties the two: the TRUE collector (this checkout's
  `ctl_logic.h`) over the TRUE table (the clone's `fxcaps.h`, compiled and laid out as whole
  strings) must collect every entry and leave 64 bytes free. At a landing the clone holds the
  merged table, so merging reuse + palette + cube without panel 2.4.x FAILS it (checked with the
  union swapped into a scratch clone: fails against panel 2.3.0, passes against 2.4.x); it also
  checks the committed DLLs carry exactly their tables, and that the check fails one byte over its
  budget;
- 12.4 now says it first, with the table and the rule: land compactfix, or publish panel 2.4.x
  before the union reaches a box.

### 13.2 The audit-fix guards skipped when the fix was removed (major)

Reproduced exactly: with `tnlc_realloc` taken out of `6caafb4` (the four grows back on
`_mesa_realloc`), `test_icd_audit_reuse_source`, `test_icd_compact_real_mesa`,
`test_icd_tnlreuse_source` and `test_icd_doom3_source` gave **31 passed, 46 skipped, 0 failed** -
the gate was the fix itself (`tnlc_realloc(` in the file). Now every guard asks the clone's git
HISTORY (`tests/python/icd_fork_history.py`): HEAD descends from `6caafb4` / `56d102b` (`08ba675`
for the switch), or a commit in its history carries one of their subject lines (a cherry-pick, a
rebase, git's squash message). A content probe can only make a check run, never skip it. A clone
whose history cannot be read skips loudly and says so.

| tree (scratch clone) | old gates | new gates |
|---|---|---|
| `6caafb4`, grows back on `_mesa_realloc` | 31 passed, 46 skipped | 3 failed, 38 errors, 37 passed, 0 skipped |
| `56d102b` with r10's `t_array_api.c` | 17 passed, 60 skipped | 6 failed, 38 errors, 20 passed, 14 skipped (the reuse checks: no switch there) |
| `56d102b` as committed | - | 80 passed, 14 skipped (reuse) |
| `26d6ee5` (r10) | - | 33 passed, 61 skipped, all loudly |
| `6caafb4` as committed (this worktree) | - | 94 passed |

`tests/python/test_icd_fork_history.py` (16) pins it: the verdicts on the fork's real commits (r10
before both changes; both fix branches after the fixes; only the reuse branch carries the switch -
compactfix's message says "WITHOUT RETROGL_TNL_REUSE" and must not count); a merge, a cherry-pick
(not a descendant) and git's squash message keep the verdict; a landing with a NEW message is not
recognised (the documented limit: add its commit to the change); a revert on top of the fix is
still "after"; and END TO END in a throwaway `git clone --shared` (the shared clone is never
touched): a tree at `56d102b` with r10's `t_array_api.c` FAILS the audit guards, a tree at `6caafb4`
without `t_reuse.h` FAILS the reuse guards, r10 and compactfix skip loudly where they should.
Three of its tests fail against the old gates (checked). `test_icd_compact_real_mesa.py` gained a
by-name check (`test_the_clone_still_has_the_fix`) so a lost fix is a named failure, not only a
fixture error.

### 13.3 The Wine evidence covered vertices only (minor)

`tools/glide3rec_gen.py` now keeps a SECOND hash: the effective Glide state each draw sees - the
last arguments of every state call (per TMU where the call takes one), grEnable/grDisable per
mode, each texture source by format and LODs (not its address: one texture fewer moves the
others), the two palettes and the fog table by content - folded in before every draw;
`stubrec_state` hands it over, `GLIDE3REC_DUMP` writes every draw's state as a line
(`glide3rec_ids.txt` names the ids). The vertex hash is unchanged, so the older STEP lines stay
comparable. The probe prints `state=<hash> draws=<n>` on each STEP line when the recorder has it.
`tools/tnlreuse_wine.sh` compares vertices and state; the one allowed difference is checked draw
by draw: with `RETROGL_DOT3=skip` against the reference, everything but the palettes must be equal
at every draw, and a palette may differ only at a draw none of whose texture sources is paletted
(P_8, P_8_6666, AP_88) - a palette no draw samples. (Negative checks of that comparison on the real
dumps: a changed colour combine at one draw, and a paletted source at a draw where the palettes
differ, are both refused.) A build that does not read `RETROGL_TNL_REUSE` (told from its image)
is no longer failed for the reuse log lines it cannot write.

Results (`vcr-kmd/evidence/tnlreuse_1216/wine_state_dfce8fe3/`, `wine_state_compactfix_b7ee55df/`,
both against r10 `def82204`): both exit 0. Of 122 STEP comparisons each, 119 are identical in
vertices AND state; reuse off / `1` / `doom3` are identical in both (reuse build), and a build
without the switch has identical "on" arms (compactfix). The other three - steps 24-26 of the
`RETROGL_DOT3=skip` run against r10 - are identical in vertices and differ in the palette alone:
from draw 1926 of 2095 to the end (170 draws) r10 has the DROPPED paletted normal map's palette in
the card (it set that draw up before dropping it), 0.1.94 does not; none of those draws has a
paletted texture source, and every other state entry is equal at all 2095 draws. That agrees
with the reviewer's reading of the code - every paletted texture downloads its own palette at
setup (`fxSetupSingleTMU_NoLock` / `fxSetupDoubleTMU_NoLock`), so a palette left by a dropped
draw is never sampled, and fewer downloads is the intended effect - and holds draw by draw for
this probe; it is not a proof for every frame DOOM 3 draws (the captures in 12.3 are). The per-draw dumps of that pair
are kept (`wine_state_compactfix_b7ee55df/*.dump.gz`).

The reviewer's independent state recorder found the same: the palette only, from the same draw.

### 13.4 Section 12.4 was stale (minor)

Rewritten: the cube track is `21ecaae` and its skip block counts three new reasons
(`FXD3_WHY_CF_NOTREADY`, `FXD3_WHY_CF_SOFT`, `FXD3_WHY_CF_PALETTE`), all to be carried into the
moved block; the panel overflow and the landing rule come first; what the retro-agent side drops
or keeps if compactfix lands; how the fork must land for the history-gated tests. A landing
rehearsal on a scratch clone (the last item of 12.4) checked those instructions on a merged tree
and found one more thing to fix before it bites: the Wine runner's parser for the cube track's
longer `doom3 totals` line.

