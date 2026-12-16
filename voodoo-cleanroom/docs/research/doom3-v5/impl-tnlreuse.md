# impl-tnlreuse — transformed-vertex reuse across passes (`RETROGL_TNL_REUSE`, ICD 0.1.94, clean-room lane)

Implementation note for research r07 T4a (and the T4b estimate), r14 and r07 section 8.
Fork `voidsstr/retro3dfx-gl`, branch `retro3dfx-094-reuse` (on fork master `975be02` = ICD 0.1.93).
**Not yet run on hardware.** Default OFF; `RETROGL_TNL_REUSE=1` opts in.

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
| the decisions | `tnl/t_reuse.h` (new, pure C) | the switch parser; `tnlr_nokey` (may a draw be keyed); the key and `tnlr_key_source`/`tnlr_key_transform` (bits via `memcpy`); `tnlr_key_equal` (`memcmp` + the gathered list); `tnlr_hit`/`tnlr_record` (the one-entry store protocol); `tnlr_gen_next`; `tnlr_stat_hash` |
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
| **Expected** | r07 put T4a at 2-4 % of the frame; with 0.1.93's two-sided stencil and compaction already in, the repeated interaction passes are ~25 % (bump off) to ~40 % (bump on) of the transformed vertices, and transform + clip test were 6.9 % of the frame -> **+1.5-3 % fps** (bump ON 11.3 -> ~11.5-11.6 at 640x480). Close to a single run's resolution: the counters prove it works, an A-B-A judges the gain |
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
