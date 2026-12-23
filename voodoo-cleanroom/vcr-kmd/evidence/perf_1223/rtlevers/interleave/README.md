# Interleaving the ICD's vertex work with the FIFO: a design for RtCW (clean-room lane, 2026-12-23, host-only)

**Lane:** clean-room (`voodoo-cleanroom/`). This covers our OpenGL ICD (MesaFX 6.2, MIT, fork HEAD `088f007`,
local clone `voodoo-cleanroom/build/retro3dfx-gl`) over our h5 Glide 3 (GPL) on the Voodoo 5 6000 in `.124`.
It is not the vintage `retro-3dfx` lane.
**Status:** design and analysis of archived data, on the host only. No box was contacted. No ICD code was
written. Every gain below is a model number unless a measured file is cited for it. **Revised the same day after
an adversarial review:** the slicing now matches the design, the overhead a call is itemized again, a second
lever (call deferral, D) is modelled, and the gap to Wicked3D is restated. See "After the review" near the end.
**Tags:** [V] = read in a file or computed from data, with the path given. [I] = inferred.
Evidence paths are relative to `voodoo-cleanroom/vcr-kmd/evidence/`. ICD paths are under the fork's
`src/mesa/`. Glide paths are under the 094l clone `voodoo-cleanroom/build/cand-fifostat/build/retro3dfx-glide/`
(commit `a23e3d1`, the build that recorded the trace), `glide3x/h5/glide3/src/`. Glide code is referenced by
file:line and paraphrased, never quoted.

## The question

RtCW 1024x768x16 runs about 101-106 fps on our ICD and Wicked3D's ICD about 118 over the same Glide
(`../../../docs/remaining-work.md:195`: 104.3-105.8, body 105.2-106.3, Wicked3D 118.0) [V]. Both send the same
FIFO bytes, about 700 KB a frame (`perf_1219/rtcw/README.md:111, 116`) [V]. Our ICD transforms, clip-tests and emits a
whole draw, then hands Glide the draw in one burst. The bus drains 230 MB/s and the CPU gets only about 940 B
ahead of it (`perf_1221/overlap2/README.md:5-20`) [V], so the CPU stalls on the burst. This page designs an ICD
that does that vertex work in slices between its FIFO stores, without a mirror buffer, and sizes the gain.

## The answer

- **Likely gain of the interleave (B): about 0.41 ms a frame, +4.6 % fps** in RtCW x16 (9.447 to 9.034 ms,
  105.9 to 110.7 fps) [I, model, `results/rt_interleave.txt` default row]. The default row is the design: one
  `grDrawVertexArray` call per 10 tested triangles (5 for a draw's first call). In the replay that is 985 calls
  a frame of 652 B and 1.73 packets, at an estimated 595 cycles (0.30 us) of overhead a call [I]. The other
  inputs the data cannot pin down keep it within 0.38-0.46 ms (+4.2-5.1 %) [I, sweep rows], except two:
  - **W, the vertex work:** 0.27 ms if W is 0.5 ms a frame instead of 0.75 [I].
  - **The overhead a call:** 0.33 ms at twice the estimate, 0.22 at three times, 0.08 at four times. The gain
    stays at 0.30 ms or more up to about 2.2 times the estimate (about 0.67 us a call). That is about 3.3 times
    the 0.2 us the first version assumed [I, the grid in `results/rt_interleave.txt`]. Step 1 measures this
    overhead on the box before any timed gate.
- **Bound: 0.54-0.61 ms.** Summed over the sliced draws, min(the work that can hide, the draw's stall) is
  0.562 ms against the measured stall and 0.535 against the modelled one, at W = 0.750 ms; 0.614 / 0.586 at
  W = 0.863 [I, model-free sum from the trace]. No vertex-work lever can save more than W itself: 0.75-0.86 ms
  [V `perf_1221/rtmodes/analysis.txt:57-62`].
- **A second lever, call deferral (D), from the review.** Hold back each draw's last calls (at least 940 B of
  packets) as a list of pointers into `fxMesa->verts`, and make them at the ICD's next Glide call. Nothing of
  the draw is copied. The held bytes drain during the next draw's setup and vertex work. **Alone: 0.22 ms,
  +2.4 %**, and still 0.15 ms at 1 us of overhead a draw. **On top of B it adds only 0.03 ms (0.442, +4.9 %)**:
  both use the same idle bus, the time before the next draw's first packet [I, `results/rt_defer.txt`]. D is
  far simpler than B and robust to its own cost, so the build plan now starts with it. Once D is in, B adds
  0.22 ms (+2.5 %) at its estimated overhead, 0.11 ms (+1.2 %) at twice it, and nothing at three times (B + D
  0.199, below D alone) [I arithmetic on the model rows]. So B is worth building only if step 1 measures its
  overhead under about twice the estimate.
- **Against host-fifo's lever (a):** it bounded the gain "near 0.7 ms" and said "expect about half"
  (`../../../docs/research/v5-1221/host-fifo.md:102-105`) [V]. The model says 0.41, 59 % of that bound [I].
- **Against Wicked3D:** the gap is 0.93-1.31 ms a frame at 1024x768, depending on which pair of measurements
  is used [V numbers, I comparability; see "The gap to Wicked3D"]. B closes 32-44 % of it, B + D 34-47 %
  [I: 0.413 and 0.442 over 1.305 and 0.932].
  **What remains is not shown to be bus stall.** Both ICDs send the same bytes through the same Glide (700
  against 708 KB, `perf_1219/rtcw/README.md:111`) [V], so the bus time is the same and Wicked3D's lead is
  CPU time [I]. With one vertex dword fewer (the `../bytes` lever) on top of B, the model gives 0.696 ms
  (+8.0 %) [I].
- **Clipping: per triangle, not per draw.** 32.4 of 146.5 draws a frame (22 %) hold a clipped triangle. They
  carry 29.4 % of the vertex bytes and 0.360 ms of the measured stall [V trace counts; I that F/T packets mean
  clipping]. A per-draw fallback gives 0.315 ms instead of 0.413 [I]. It would also need the whole clip
  test before the first slice. Mesa's own per-triangle loop (`tnl/t_vb_render.c:152-180`) is the template.
- **Glide calls: keep `grDrawVertexArray(GR_TRIANGLES)` through the existing batched function, 10 tested
  triangles a call (5 for a draw's first call).** k = 10, 15 and 20 give 0.403-0.413 ms at the estimated
  overhead. A larger k holds up better if the overhead is higher (k = 20: 0.234 ms at three times) [I, grid].
  Choose k from the overhead step 1 measures.
- **It can be built exact by construction:** the same kernels on the same inputs, cut into 16-vertex blocks. The
  design reuses the fused path's step-1 machinery (`../../../docs/research/v5-1222/fused-vertex-path.md:112-116`)
  [V] and keeps its exactness rules. D changes no vertex at all, only when the calls are made.

## Method

### Data

- **The FIFO trace:** `perf_1222/glide094l_fifostat/traces/fifostat_rt_fs.bin`, read through that folder's own
  `fifosim.py` (reader, intrinsic fit, stall model, self-check), imported by path with bytecode writing off. It
  holds 100 usable frames of RtCW 1024x768x16 on `.124`, every FIFO write session with its site, bytes and
  duration, and every card read [V `perf_1222/glide094l_fifostat/README.md:11`].
- **The CPU profile:** `perf_1221/rtmodes/analysis.txt`: 5,866 body frames, 28,344 samples, mean 9.447 ms (l.35)
  [V].
- **W, the ICD's per-vertex work**, from that profile, in ms a frame [V l.57-62]:

  | function | ms |
  |---|---|
  | `emit_wgt0` | 0.218 |
  | `_mesa_x86_cliptest_points4` | 0.186 |
  | `emit_wgt0t1` | 0.173 |
  | `_mesa_sse_transform_points3_general` | 0.173 |
  | **core, W = 0.750** | |
  | `fx_render_triangles_elts_batched` (its pointer build is per vertex too) | 0.113 |
  | **with it, W = 0.863** | |

### The model

fifosim's law, unchanged [V `perf_1222/glide094l_fifostat/fifosim.py`, used as is]. A session of B bytes costs
I(B) = a + c·B CPU cycles when nothing stalls. On this trace the fit is **I(B) = 162.8 + 0.944·B** [V, printed by
the script]. The bus is free at T and drains R = 230 MB/s; the CPU may lead it by L = 940 B:

    T' = max(T, s) + B/R ;  e = max(s + I, T' - L/R) ;  stall = e - (s + I) ;  T = T'

A card read clamps T. On this trace the model gives 1.403 ms of stall a frame against 1.576 measured, and its
self-check **PASSES** [V `results/rt_interleave.txt` l.2; the same figures as `perf_1222/glide094l_fifostat/README.md:11`].
overlap2 measured the same law directly on `.124`: CPU work after a burst hides at most about 4.1 us of bus
time, and a larger slice gains nothing (`perf_1221/overlap2/README.md:32-40`) [V].

### The replay

`interleave_sim.py` replays each frame open loop, in the shape of `../bytes/levermodel.py`:

- Every session keeps its residual (measured duration minus modelled), and every gap keeps its length.
- A change moves CPU time. Later events shift by everything moved so far, and each session's stall is
  re-modelled on the shifted timeline.
- Reads and MakeRoom waits keep their measured durations.
- With no change, the replay reproduces every frame exactly: **True** [V `results/rt_interleave.txt` l.10].
- Its closed loop equals `fifosim.model_today`: **True** [V l.2].

### Draws and the change

- **A draw** is a run of vertex packets with no state session between them and no gap of 3 us or more [I].
  Vertex packets are the three vertex sites the trace names [V `glide3x/h5/glide3/src`]:
  - `gxdraw.c:382`, inside `_grDrawTriangleList` (l.340-407): "L";
  - `gstrip.c:201`, inside `_grDrawVertexList`: "F";
  - `gxdraw.c:511`, inside `internal_trisetup`: "T".
  This gives 146.5 draws a frame [V `results/rt_interleave.txt` l.11].
- **W per draw is not in the trace.** W = 0.750 ms a frame is spread over the draws by bytes (exponent 1; 0.7 and
  1.3 in the sweep) [I].
- **The change, for each draw of at least 1,880 B (two lead-widths):**
  1. Take its W out of the gap that holds it, capped at that gap: the gap right before the draw's entry burst.
     The burst is the run of Glide state sessions made inside `grDrawVertexArray`'s validate
     (`_grValidateState`, `_grValidateTMUState`, `_grTex2ppc`, `_grChipMask`, `_grEnableSliCtrl`), each less
     than 3 us after the one before. The ICD's own Glide calls (`grTexSource` and the other `fxSetupFXUnits`
     calls) come before the vertex work: `fxRunPipeline` (`drivers/glide/fxtris.c:1529`) calls `fxSetupFXUnits`
     (l.1579-1580) before `_tnl_run_pipeline` (l.1644-1651) [V], so the burst
     stops at one. 0.080 ms of W is capped, in 20.4 draws a frame [I]. The first version took W out of the
     largest gap between draws, often the game's own work; that gives 0.439 instead of 0.413 [I, sweep row].
  2. Cut its packets into calls of k = 10 tested triangles (5 for the first call). In bytes that is k × 72.9 B:
     the trace's L+F bytes a frame over the 9,148 tested array triangles of the 2026-12-19 counters
     (`perf_1219/rtcw/README.md:105`) [I: two runs of the same demo]. The cut goes at the packet boundary nearest
     the target.
  3. Put each call's share of W, plus its overhead (445 cycles + 15 a tested triangle, "The overhead a call"
     below), in front of the call's first packet.

### Checks of the model

- **One call per draw gains nothing:** -0.083 ms, against 0.086 ms of overhead paid [I `results/rt_interleave.txt`,
  "one call per draw" row]. So the gain comes from slicing, not from moving W between gaps.
- **Removing W without slicing gains it 1:1.** "Fused removes 25 %": 0.157 ms removed, 0.154 gained [I]. That
  matches fused-vertex-path.md's "RtCW: 1:1" (l.88) [V].
- **Two replays agree.** `defer_sim.py`'s sequential replay reproduces every traced frame exactly, and gives the
  B design the open loop's 0.4135 ms [V `results/rt_defer.txt` l.14-15].
- **The `../bytes` lever, replayed here** (one vertex dword fewer), gives +3.41 % [I, model]. `../bytes/README.md`
  gives +3.4 % for the same cut with its own code [V].

### Limits

- W's placement is inferred: the trace has no ICD markers [I].
- The draw boundaries are inferred from state sessions and gaps (split 2 us: 0.407 ms; 5 us: 0.439) [I sweep].
- The FIFOSTAT hooks' own time, 0.236 ms a frame (165 cycles a session, `results/facts.txt`) [V], sits inside
  the gaps, because the model runs on the traced timeline (`perf_1222/glide094l_fifostat/README.md:205-208`)
  [V]. It only matters for the W caps [I].
- Only the 230 MB/s, 840-940 B models pass the self-check. 220 and 240 MB/s and a 1040 B lead fail it, so their
  rows are shown but not used [V, rows marked].
- overlap2 measured hiding with an ALU spin. The transform and emit touch memory. If cache misses slow the
  write-combining drain, less hides [I]. See the risks and step 0b.

## Results

Default, the design: W 0.750 ms out of the entry-burst gap; calls of 10 tested triangles, the first 5; 445 cycles
+ 15 a tested triangle of overhead a call; minimum 1,880 B; split 3 us. All model outputs [I
`results/rt_interleave.txt`]:

| | value |
|---|---|
| gain | **0.413 ms a frame, +4.58 %** |
| bound (measured stall / model stall) | 0.562 / 0.535 ms |
| modelled stall | 1.403 -> 0.705 ms |
| sliced draws | 91.3 a frame, 94.4 % of the vertex bytes (`results/rt_interleave.json` `sliced_byte_share`) |
| calls | 985 a frame: 652 B and 1.73 packets a call; a draw's first call 447 B |
| overhead a call | 0.285 ms a frame paid (the gain is 0.485 with none) |
| read clamps in the changed replay | 0.00 a frame |

**Per draw size class, per frame** [V measured stall; I model columns]:

| bytes | draws | KiB | stall measured | stall model | W ms | clipped-content draws |
|---|---|---|---|---|---|---|
| 0-940 | 41.0 | 17.8 | 0.002 | 0.000 | 0.020 | 2.8 |
| 940-1880 | 14.2 | 19.1 | 0.013 | 0.008 | 0.022 | 2.7 |
| 1880-4096 | 35.5 | 111.7 | 0.233 | 0.181 | 0.126 | 7.2 |
| 4096-8192 | 29.9 | 162.0 | 0.409 | 0.305 | 0.183 | 10.3 |
| 8192-16384 | 20.2 | 235.4 | 0.596 | 0.545 | 0.266 | 8.9 |
| 16384+ | 5.7 | 118.0 | 0.381 | 0.364 | 0.133 | 0.5 |

**W is smaller than the stall in every class.** So sliced draws stay bus-bound, and the gain is limited by W,
not by the stall [I]. Per byte:

| | cycles per byte |
|---|---|
| W | 2.21 (0.750 ms × 2,004,543 cycles/ms / 679,968 B) |
| submission, for a 433 B packet | 1.32 ((162.8 + 0.944 × 433) / 433) |
| overhead a call | 0.89 (0.285 ms × 2,004,543 / (0.944 × 679,968 B)) |
| **CPU inside a sliced draw, in all** | **about 4.4** |
| the bus | 8.72 (2,004.5 / 230) |

[V arithmetic] Even fully interleaved, a draw waits on the bus [I].

**Sensitivity** (one input moved; full table in `results/rt_interleave.txt`) [I, model rows]:

| case | gain ms | fps |
|---|---|---|
| W 0.863 (with the pointer build) | 0.457 | +5.08 % |
| W 0.5 | 0.274 | +2.98 % |
| W ∝ bytes^0.7 / bytes^1.3 | 0.393 / 0.411 | +4.34 / +4.54 % |
| repeat (CVA) passes carry 0.3 of the weight | 0.402 | +4.44 % |
| W out of the largest gap (the first version's rule) | 0.439 | +4.88 % |
| first call 10 / 3 tested triangles | 0.399 / 0.414 | |
| walk 0 / 30 cycles a tested triangle | 0.430 / 0.396 | |
| minimum 0 / 940 / 3760 B | 0.397 / 0.412 / 0.378 | |
| per-draw clip fallback | 0.315 | +3.45 % |
| lead 840 B (self-check passes) | 0.431 | +4.78 % |
| the first version's slicing: floor 900 B (594 calls of 1,081 B), 0.2 us flat, largest gap | 0.422 | +4.68 % |
| the review's slicing: floor 450 B, first 300 B (1,027 calls of 626 B), 0.2 us flat | 0.459 | +5.11 % |

**Gain by k and by the overhead a call** (ms a frame; × 1 = 445 cycles a call + 15 a tested triangle, 595
cycles at k = 10; first call 5) [I, the grid in `results/rt_interleave.txt`]:

| k | calls a frame | B a call | packets a call | × 0 | × 0.5 | × 1 | × 1.5 | × 2 | × 3 | × 4 |
|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 1,454 | 442 | 1.17 | 0.487 | 0.440 | 0.387 | 0.326 | 0.249 | 0.036 | -0.252 |
| 8 | 1,347 | 477 | 1.26 | 0.487 | 0.447 | 0.403 | 0.353 | 0.289 | 0.102 | -0.160 |
| **10** | **985** | **652** | **1.73** | 0.485 | 0.451 | **0.413** | 0.372 | 0.326 | 0.219 | 0.079 |
| 15 | 646 | 994 | 2.63 | 0.478 | 0.443 | 0.405 | 0.367 | 0.325 | 0.233 | 0.135 |
| 20 | 549 | 1,169 | 3.10 | 0.479 | 0.442 | 0.403 | 0.362 | 0.321 | 0.234 | 0.142 |
| 40 | 340 | 1,887 | 5.00 | 0.369 | 0.329 | 0.287 | 0.241 | 0.191 | 0.081 | -0.037 |

Today's packets carry up to five surviving triangles, so a cut at today's packet boundaries makes k = 5 and 8
cut at nearly every packet; the real loop cuts every k tested triangles and pays partial packets instead (charged
in the 445 cycles) [I]. The gain at k = 10 stays at 0.30 ms or more up to about × 2.2 (interpolated between
0.326 at × 2 and 0.219 at × 3) [I].

**Composition with the other levers** [I, model rows]:

| case | gain ms | fps |
|---|---|---|
| interleave alone | 0.413 | +4.58 % |
| fused kernel removes 25 % of W, no interleave | 0.154 | +1.66 % |
| fused 25 % + interleave | 0.452 | +5.02 % |
| fused 50 %, no interleave | 0.308 | +3.37 % |
| fused 50 % + interleave | 0.487 | +5.43 % |
| all W removed (the ceiling of any vertex-work lever) | 0.610 | +6.90 % |
| one vertex dword fewer (`../bytes`), no interleave | 0.311 | +3.41 % |
| one vertex dword fewer + interleave | **0.696** | **+7.95 %** |
| call deferral (D) alone, tail of at least 940 B (`results/rt_defer.txt`) | 0.218 | +2.37 % |
| interleave + D | 0.442 | +4.91 % |

The fused doc estimates its kernel at 0.22-0.45 Mcyc a frame in RtCW (`fused-vertex-path.md:81`) [V]. That is
0.11-0.22 ms, so f = 0.15-0.30 of W [I arithmetic]. The interleave and the fused kernel overlap: both act on W.
The interleave and fewer bytes add up almost fully (0.413 + 0.311 = 0.724 against 0.696) [I]. The interleave
and D do not (0.413 + 0.218 = 0.631 against 0.442): see "Call deferral" below.

**The gap to Wicked3D** (ms a frame = 1000 / fps) [V numbers; I comparability]:

| pair | ours fps | Wicked3D fps | gap ms |
|---|---|---|---|
| 2026-12-19 counter run, steady, both counted by the same Glide build (`perf_1219/rtcw/README.md:103`); windows 1024x768 @ 100 Hz and 1152x864 @ 60 Hz (l.116-117) | 102.1 | 117.8 | 1.305 |
| `remaining-work.md:195`: ICD 0.1.104 + 094i, whole demo / profiled body, against "Wicked3D 118.0, same box" | 104.3-105.8 / 105.2-106.3 | 118.0 | 0.98-1.11 / 0.93-1.03 |
| 2026-12-19 at 640x480 (l.126) | 104.7 | 123.8 | 1.473 |

The first version used 0.958 ms: our 2026-12-21 profiled body frame (9.447 ms) against the 2026-12-19 counter
run's 117.8, two runs of different builds (ICD 0.1.99 with the 094 C counter Glide,
`perf_1219/rtcw/README.md:15-17`; ICD 0.1.104 with 094i, `perf_1221/rtmodes/README.md:25-26`) [V]. At
1024x768 the gap is 0.93-1.31 ms. Both ICDs send the same bytes (700 against 708 KB, l.111) and about the
same packets (7209 against 7356, l.110) [V], so the bus time is the same and Wicked3D's lead is CPU time [I].
Wicked3D culls on its own CPU and draws each triangle with `grDrawTriangle` (7356 calls, 0 Glide culls against
our 2302, l.104-108) [V]. That interleaves its per-triangle work with its stores by itself [I]. The model's
stall after B (0.705 ms) is a different quantity from that gap, and no file shows how much of the gap is stall.

## Design

### Where it goes

| file:line | change |
|---|---|
| `drivers/glide/fxdd.c:1719` (`&_tnl_vertex_transform_stage`, "XXX todo - Add the fastpath here") | `&fx_slice_vertex_stage` |
| `drivers/glide/fxdd.c:1729` (`&_tnl_render_stage`) | `&fx_slice_render_stage` |
| new `drivers/glide/fxslice.c` + `fxslice.h` | the two wrapper stages and the slice loop. The decisions (eligibility, stamps, cuts) go in a Win32-free header, natively testable like `fxubcol.h` |
| `tnl/t_vb_vertex.c`, beside `run_vertex_stage` (l.208-362) | **add** `_tnl_vertex_begin`, `_tnl_vertex_block(lo, hi)` and `_tnl_vertex_end`. They are the compute branch's glue (l.217-347) applied to sub-range views. `run_vertex_stage` stays byte for byte as it is, so `RETROGL_SLICE=0` is today's code |
| `tnl/t_vb_render.c`, after the clip instantiation (l.61-67) | export `_tnl_clip_tri_4(ctx, v0, v1, v2, ormask)`, a one-line out-of-line call to the existing `clip_tri_4`. Never instantiate `t_vb_cliptmp.h` again in another file: under `-ffast-math` a second copy may compile differently |
| `drivers/glide/fxsetup.c`, the switch block (l.492-533) | read `RETROGL_SLICE` once a context, like `RETROGL_CULL` (l.495) and `RETROGL_STRIPS` (l.500) |
| `drivers/glide/fxapi.c`, the FX_PROFILE report (l.1706-1730) | add slice counters to the `PROF` line, and the context totals to `C:\retrogl.log` at close |

[V: every line cited was read in fork `088f007`.]

**Why wrappers.** `_tnl_install_pipeline` copies each stage struct into the context
(`tnl/t_pipeline.c:60-63`) [V]. A wrapper with the same `inputs`, `outputs`, `check_state` and `run_state` gets
exactly the same `changed_inputs` from the pipeline as the stage it wraps (`t_pipeline.c:160-173`) [V].

- **The inner instance.** Each wrapper owns a private copy of the stage it wraps. It forwards `check`, `run` and
  `destroy` to that copy, and copies back what the pipeline reads (`active`, `inputs`, `outputs`).
- **Why a copy.** `init_vertex_stage` replaces its stage's `run` pointer on the first call
  (`t_vb_vertex.c:371-399`, the store at l.397) [V]. It must replace the copy's pointer, not the wrapper's.
- **The first run of a context is never sliced.** It creates the store. The fast path needs the copy's
  `privatePtr` to be set [I].

**Rejected alternative:** a separate fast stage ahead of the vertex stage [I]. It leaves the later stages'
`changed_inputs` as a superset, so a later general draw could re-emit when today's code would not. The stale
corners are a texture scale, a TMU route or the viewport changing with no array change. The wrappers avoid
that by construction.

### The slice loop (render wrapper, eligible draw)

The vertex wrapper decides eligibility once a run. Then it picks a mode.

- **Compute** (its `changed_inputs` is non-zero): it calls `_tnl_vertex_begin` and returns GL_TRUE. The work is
  deferred.
- **Replay** (positions unchanged under a lock): it calls the original stage, as today. A replay that returns
  GL_FALSE on its saved andmask stops the pipeline exactly as today (`t_vb_vertex.c:349-360`) [V].

The render wrapper then walks the triangles in the order of `clip_elt_triangles` (`t_vb_render.c:152-180`)
[V], with E = its `changed_inputs` | P (P is below):

1. For triangle j, make sure the 16-vertex blocks of its three vertices are transformed and clip-tested this
   run: `_tnl_vertex_block` on each block not yet done.
2. Read the three clip codes. A **rejected** triangle (all three share a plane bit, `CLIPMASK` at
   `t_vb_render.c:80`): submit the pending run, skip it.
3. At the **first non-rejected triangle**:
   - call `Render.Start` (`fxCheckTexSizes`, `drivers/glide/fxvb.c:673`);
   - call `PrimitiveNotify(GL_TRIANGLES)` (`fxRenderPrimitive`, `fxtris.c:1724`).

   That triangle proves the draw's global andmask is 0 [I, see below].
4. Make sure the triangle's blocks are **emitted** this run:
   `Render.BuildVertices(ctx, lo, hi, E)` = `fxBuildVertices` (`fxvb.c:723`) with `start = lo`. Its emit offsets
   every source by `start` (`fxvbtmp.h:133-153`) [V].
5. **Unclipped** (all codes 0): append the triangle to the pending run. When the run reaches k triangles, call
   `PrimTabElts[GL_TRIANGLES](ctx, j0, j1, 0)`, which is `fx_render_triangles_elts_batched` (`fxtris.c:1239`,
   installed at l.1864) [V].
6. **Clipped:** submit the pending run, then `_tnl_clip_tri_4`. That is today's order: `t_vb_render.c:174-177`
   [V].
7. **At the end:**
   - submit the pending run;
   - **completion:** transform and test every block not yet done;
   - if the global andmask is 0: call Start and notify if not yet called, emit every block not yet emitted with
     E, call `Render.Finish` (`fxRenderFinish`, `fxtris.c:1739`);
   - if the andmask is not 0: no emits, no Start, no Finish, and P |= E. That is what today's early
     `return GL_FALSE` does (`t_vb_vertex.c:318-319`) [V];
   - `_tnl_vertex_end` sets `VB->ClipAndMask`, `ClipOrMask`, `ClipMask` and `save_*` as l.336-344 do [V].

**Where the gain comes from.** The kernel work for triangles k+1..2k runs after triangles 1..k are submitted, so
it runs while the bus drains them. The first slice's work stays exposed. Hence the small first call [I].

### Vertex reuse across slices: blocks and stamps

- **The vertices stay where they are.** The vertex buffer holds every vertex of the draw, `[0, max_index)`
  (`tnl/t_array_api.c:191`). Its callers pass the lock's count under a lock and the top index + 1 otherwise
  (l.630-649) [V]. Triangles reference them by index.
  The batched function passes Glide pointers into `fxMesa->verts` (`fxtris.c:1286-1289`) [V]. So a vertex shared
  by triangles in different slices is transformed, tested and emitted once, at its first use. Later slices
  point at the same GrVertex. Nothing is copied [I].
- **Stamps.** Two stamp arrays per 16-vertex block, one bit of state each:
  - transformed and tested this run;
  - emitted this run.

  A run counter makes "this run" one compare. In replay mode every block counts as transformed. When the counter
  wraps, both arrays are cleared [I].
- **Why 16.** About 125-190 cycles a vertex [I: W's 1.5 Mcyc over an assumed 8,000-12,000 vertices a frame; the
  `verts/f` counter at `fxapi.c:1720` measures it]. So a block is 1.0-1.5 us of work, under the 4.1 us lead. The
  fused doc's 64-vertex block (l.113) would be about 4.8 us and idle the bus [I]. Each clip-space vertex is 16
  bytes, so every block starts 16-byte aligned [I].
- **Completion costs nothing extra.** It is today's work for vertices no triangle used, done at the draw's tail,
  where the bus is still draining. Under a Q3 engine lock almost every vertex is referenced [I].

### Exactness: why B gives A's bits

A = today's path, B = the slice path. The fused doc's rules apply unchanged:

- the same SSE transform order;
- the x87 `FDIV` projection under the game's control word;
- the emitter's arithmetic;
- multi-pass `GL_EQUAL` bit-exact.

B meets them by running **the same object code on the same inputs** [I]:

- **The kernels work per vertex.** The SSE transform has no cross-vertex state. The x86 clip test loads the
  or/and masks from the caller's pointers at entry, ORs and ANDs each vertex's code in, and stores them at the
  end (`x86/x86_cliptest.S:155-156, ~207-208, 252-253`) [V]. So per-block calls through the same pointers give
  the whole-range masks. Clipped vertices get (0,0,0,1) (l.215-218) [V].
- **The emit reads only that vertex's inputs.** Per vertex it reads the projected position, `VB->ClipMask[i]` and
  the attributes, all at `start` offsets (`fxvbtmp.h:133-170`) [V]. A clipped vertex gets only `oow = 1.0`; its
  x, y and ooz keep their old bytes (l.161-171) [V]. **That is why completion must emit every block A emits**:
  the stale bytes then match A's run after run [I].
- **The clipper rewrites clip codes of the draw's own vertices** (`t_vb_cliptmp.h:43-48`, `|= PLANE` then
  `&= ~PLANE` by the sign of its own dot product) [V]. The order still matches A [I]:
  - every vertex the clipper touches belongs to a non-rejected triangle;
  - that triangle's blocks were emitted before `clip_tri_4` ran;
  - so emits always read the clip test's own codes, as in A, where all emits come first (`t_vb_render.c:296`
    before the tables);
  - later triangles read the rewritten codes, as in A;
  - the global masks come from the kernel's own computed codes, never re-read from the array.
- **The clipper's new vertices** go at `VB->Count` and up, reset at each clipped triangle
  (`t_vb_cliptmp.h:177`) [V]. B clips the same triangles in the same order.
- **A non-rejected triangle proves the global andmask is 0** [I]. Eligible draws have only plane bits (no user
  planes). If one triangle's three codes share no plane bit, the AND over all vertices has none either. So B
  never emits for a draw A would reject.
- **Start, Finish and notify.** For eligible draws `fxCheckTexSizes` does nothing beyond `check_tex_sizes`, and
  eligibility requires that to be true (`fxvb.c:673-722`) [V]. `fxRenderFinish` does nothing at
  `render_index` 0 (`fxtris.c:1739-1756`) [V]. B still calls both at A's logical points, so a later change to
  either stays covered [I].
- **B calls notify before most emits; A calls it after all of them.** It does not matter, for three reasons:
  - The notify sets the raster primitive and, on a change, the cull mode and depth bias
    (`fxRenderPrimitive` and `fxRasterPrimitive`, `fxtris.c:1690-1737`) [V].
  - The emit reads none of those. It reads the VB, `ClipMask`, the viewport and the texture scales
    (`fxvbtmp.h:72-96`) [V], and it makes no Glide call [I].
  - A second notify with the same primitive does nothing (`fxtris.c:1733-1736`) [V]. So B's notify in every
    slice call (`fxtris.c:1251`) adds no Glide call. A's own clip path already calls it once a run
    (`t_vb_render.c:174-175`) [V].
- **The control words.** Nothing in the draw path changes them:
  - The ICD's only `LDMXCSR` is the init-time SSE probe, which restores MXCSR (`x86/common_x86_asm.S:167-200`)
    [V].
  - Its only `fldcw` is `START_FAST_MATH` (`main/imports.h:603-655`), under `#ifdef HAVE_FAST_MATH` in
    `t_pipeline.c:127,151`. The fused doc found that path never runs (l.141) [V].
  - The 094l Glide sources hold no `fldcw`, `ldmxcsr`, `_control87`, `_controlfp`, `_mm_setcsr` or `fesetround`
    [V grep, `glide3x/h5`].
  - Compiler-made `fldcw` pairs around x87 float-to-int conversions restore the word [I].
  - So a block's clip test between two Glide calls runs under the same word as the whole-range test [I].
- **The Glide stream.** B gives the same triangles, with the same vertex bytes, in the same order, with the same
  state calls. Only the grouping into `grDrawVertexArray` calls differs. TRILIST sends each triangle alone in
  BDDBDD packets, so the chip sets each one up the same way (`gxdraw.c:317-338`, paraphrased) [V]. Frames must
  therefore be pixel-identical [I].

### Eligibility (all must hold; otherwise delegate to A)

From the fused doc §3 (`fused-vertex-path.md:40-53`) [V], plus the interleave's own conditions [I]:

- `RETROGL_SLICE` on; no fallback; `GL_RENDER`.
- `SetupIndex` is XYZW|RGBA with optional TMU0 / TMU0|TMU1, and no SNAP, PTEX, PSIZ, SPEC or FOGC.
- `!_NeedEyeCoords`; no vertex program; no user clip planes; `tnl->NeedNdcCoords`.
- Lighting, texgen and texture matrix inactive. The fog stage may be active, with depth fog only: it writes only
  the fog vector (fused doc l.49). See "The stage between the wrappers" below.
- `d3state` NONE; `!s2split`; `!lsCandidate`; not a cube face.
- `check_tex_sizes` true, tested last: it has a side effect (fused doc l.52).
- `VB->Elts` set; one `GL_TRIANGLES` primitive (`t_array_api.c:193-199`).
- `render_index` 0; `Render.Multipass` NULL.
- `RETROGL_STRIPS` off (its strips depend on chunk boundaries); `RETROGL_TNL_REUSE` not armed.
- The store exists (not a context's first run).
- At least 24 triangles: 24 × 0.762 survivors × 3 × 32.1 B ≈ 1,760 B sent [I arithmetic]. The sweep is flat
  from 0 to 1,880 B. Replay mode with E = 0 has no per-vertex work to hide, so it delegates too.

Locked and unlocked `glDrawElements` both qualify. Both reach the pipeline with `VB->Elts` and one primitive
(`t_array_api.c:191-218`; under a lock from 0 the vertex buffer is `[0, LockCount)`, l.630-638) [V]. RtCW drives
the ICD with one `glDrawElements` per surface under compiled vertex arrays, with two-texture multitexture
(`perf_1219/rtcw/README.md:117-118`) [V]. So most surfaces take one pass [I], and most draws are a lock's first
draw, which computes everything. Draws that exactly repeat the previous draw's packet sizes (likely a lock's later
passes) are 16.2 a frame and 11.0 % of the vertex bytes (`results/facts.txt`) [V]. Those later passes replay
the positions and re-emit only what changed. Their emit work can still be sliced; their transform and clip test
are not run at all [I].

Eligibility is decided once a run in `fxRunPipeline` (`fxtris.c:1529`), where the fused doc decides its own
(l.40); the wrappers read the flag [I]. `check_tex_sizes` there sees only the bound arrays, because texgen and
the texture matrix are inactive for an eligible draw [I].

### The pending set P

If today's vertex stage rejects a draw, the render stage does not run. Its `changed_inputs` then keep
accumulating (`t_pipeline.c:161, 166-173`) [V]. In B the render wrapper runs and the pipeline zeroes its
`changed_inputs`. So:

- On a compute-mode reject, the wrapper keeps P |= E.
- Every later real render uses E = `changed_inputs` | P and clears P. This includes a delegated one, which first
  ORs P into the copy's `changed_inputs`.

A replay-mode reject stops the pipeline before the wrapper, as today, so it needs no P [I].

P can hold a FOG bit A would not have: B's fog stage ran, so the pipeline ORed its output into the running set.
That bit does nothing. A compute-mode reject always leaves POS in P, and POS makes `fxBuildVertices` emit every
attribute (`fxvb.c:723-760`) [V code; I effect].

### The stage between the wrappers: fog

The stage order is vertex, normal, lighting, fog, texgen, texture matrix, point attenuation, vertex program,
render (`drivers/glide/fxdd.c:1718-1731`) [V]. For an eligible draw only fog can be active between the wrappers
[I, from the eligibility list].

- **What it reads.** With `!_NeedEyeCoords` it computes eye Z from `VB->ObjPtr` and the modelview
  (`tnl/t_vb_fog.c:160-181`), not from the vertex stage's output [V]. For depth fog its inputs are POS and its
  output FOG; its `run_state` is `_NEW_FOG` only (l.217-224, 265-276) [V].
- **In a run that draws,** it therefore computes the same values at the same point as in A, though B has not
  transformed yet [I]. The emit never reads them: there is no FOGC (fused doc l.49) [V].
- **In a compute-mode reject,** A never reaches fog. Its `changed_inputs` keep accumulating, as POS
  (`t_pipeline.c:161`) [V]. In B fog ran and the pipeline zeroed them. So the render wrapper sets fog's
  `changed_inputs` back to its `inputs` (POS). That is A's value, because the running set holds POS [I].
- **After that,** every later recompute decision is A's, and fog's store matches A's at its next run [I].
- **Without the restore,** B differs only in this order: a reject, then a draw under the same lock with a new
  modelview (fog's `run_state` ignores the matrix), and then a reader of the fog vector. The software
  fallback is one such reader [I]. That is rare, but the restore costs one store.

### Clipping: per triangle, and why

The data say clipping is common:

| draw kind (measured timeline) | draws a frame | vertex bytes | measured stall |
|---|---|---|---|
| list packets only | 114.1 | 70.6 % | 1.274 ms |
| lists + F/T packets | 32.0 | 29.4 % | 0.360 ms |
| F/T only | 0.4 | 0.0 % | 0.000 ms |

[V `results/rt_interleave.txt`]

- **What F and T packets are.** In `render_index` 0 the ICD sends a clipped polygon of 3 vertices through
  `grDrawTriangle` (T), and 4-32 vertices as a fan through `grDrawVertexArray` (F)
  (`fxFastRenderClippedPoly`, `fxtris.c:1342-1362`) [V]. So an F/T packet inside a draw is almost surely a
  clipped triangle [I].
- **The per-draw fallback.** Leaving those draws unsliced gives 0.315 ms instead of 0.413 [I model]. That is
  still optimistic.
  - A real per-draw test can only key on `ClipOrMask`, which counts any vertex outside the frustum, used or not.
  - `clip_elt_triangles`, which runs only for such draws, costs 0.063 ms a frame (126k cycles,
    `rtmodes/analysis.txt:66`) [V].
  - At 10-20 cycles a triangle that is 6,300-12,600 triangles, against 9,148 array triangles a frame
    (`perf_1219/rtcw/README.md:105`). So most array triangles sit in `ClipOrMask` draws [I].
  - A per-draw test also needs the whole draw clip-tested before its first slice. That puts the clip test (0.186
    ms) back in front of the burst.
- **So clip per triangle**, exactly as `clip_elt_triangles` does. `clip_tri_4` and `interp_wgt0` (0.120 ms a
  frame, `rtmodes/analysis.txt:63,68`) [V] already run between the runs of a draw today. They stay where they
  are.
- **To measure it directly:** step 0's counters. Per frame: eligible draws, draws with `ClipOrMask` non-zero,
  clipped triangles, rejected triangles.

### Glide calls: what and how many

- **The call.** `grDrawVertexArray(GR_TRIANGLES, 3k, pointers)` through `fx_render_triangles_elts_batched`,
  unchanged. Glide routes it to `_grDrawTriangleList` when TRILIST is on and coordinates are window coordinates
  (`distrip.c:451-460`) [V]. There it culls each triangle and packs up to five survivors (15 vertices) a packet
  (`gxdraw.c:340-407`) [V].
- **k = 10 tested triangles a call, 5 for a draw's first call.**
  - At RtCW's survival rate (1 - 2302/9693 = 0.762, `perf_1219/rtcw/README.md:104,108`) [V], 10 tested
    triangles is 7.6 sent.
  - That is 640 B of 28-byte vertices or 820 B of 36-byte ones [I]. The replay cuts today's packets at the
    nearest boundary to 10 × 72.9 B: 652 B and 1.73 packets a call on average, 985 calls a frame [I].
  - k = 10, 15 and 20 give 0.403-0.413 ms at the estimated overhead [I grid].
  - `RETROGL_SLICE` takes k, so the box can try 10, 15 and 20 with no rebuild.
- **The cost of partial packets** [I: a binomial model of the survivors; the numbers are `facts.py`'s,
  `results/facts.txt`]:

  | k | packets a call | ideal | calls a frame | extra packets a frame | extra header bytes | bus time | session CPU |
  |---|---|---|---|---|---|---|---|
  | 5 | 1.00 | 0.76 | 1,728 | 409 | 1.6 KB | 0.007 ms | 0.033 ms |
  | **10** | **1.94** | **1.53** | **864** | **355** | **1.4 KB** | **0.006 ms** | **0.029 ms** |
  | 20 | 3.46 | 3.05 | 432 | 176 | 0.7 KB | 0.003 ms | 0.014 ms |

  These call counts are ideal: no short first call and no remainder at a draw's end. The replay counts 985 calls
  a frame at k = 10. The session CPU is charged in the overhead a call below (65 cycles). If the counters show
  partial packets costing more, cut calls at multiples of five *survivors* instead, using `RETROGL_CULL`'s
  test (`fxtris.c:1291-1305`). It must then drop exactly the triangles Glide drops.
- **The overhead a call** (revised after the review; the first version's 0.2 us left out the walk) [I unless
  marked]:
  - at most 110 cycles of `grDrawVertexArray`: its 0.021 ms a frame of own time (`rtmodes/analysis.txt:83`, a
    sampled figure) over at least 382 calls a frame today (200 runs of list packets + 182 clipped polygons,
    counted in the trace) [V `results/facts.txt`];
  - about 50 for `_grDrawTriangleList`'s entry and `GR_FLUSH_STATE` (`gxdraw.c:340-346`);
  - about 50 for the batched function's entry and `fxRenderPrimitive`;
  - about 50 for the loop's bookkeeping;
  - about 120 for three kernel calls with their views;
  - about 65 for the partial packets (355 extra packets a frame at about 163 cycles each, over 864 calls,
    `results/facts.txt`);
  - **445 cycles a call**, plus **the walk: 10-20 cycles a tested triangle**, 15 in the model. Today's
    `clip_elt_triangles` already walks the triangles of draws whose `ClipOrMask` is set: 0.063 ms a frame,
    at least 13.8 cycles a triangle if it walks all 9,148 [V `results/facts.txt`]. B walks every eligible draw,
    so part of its walk is paid today; the model charges all of it.
  - At k = 10: 445 + 150 = 595 cycles = 0.30 us a call, 0.285 ms a frame [I]. The grid above gives the gain at
    other multiples.
- **Rejected.**
  - `grDrawTriangle` per triangle: that per-triangle path cost about a sixth of an RtCW frame before TRILIST
    replaced it (`gxdraw.c:321-325`, paraphrased) [V].
  - `grDrawVertexArrayContiguous`: it needs a copy.
  - Strips: measured slower (`remaining-work.md:195`) [V].

### Call deferral (lever D), and the work between draws

The first version said this time could not be used without a buffer. The review showed a way that needs none.
`defer_sim.py` models it (`results/rt_defer.txt`).

- **The bus is idle between draws** [V `results/rt_interleave.txt`, "between draws"].
  - There are 145.5 intervals between draws a frame, 4.131 ms in all.
  - The previous draw's tail drains in the first 4.09 us of each: 0.591 ms in all.
  - After that the bus idles **3.540 ms** a frame.
- **What follows a draw's last packet**, per frame, of 146.5 draws [V `results/rt_defer.txt` l.4-12]:
  `grTexSource` 86.0, the next draw's first packet 31.8, `grTexClampMode` 21.0, `grTexMipMapMode` 4.0, a validate
  session 2.0, `grFlush` 1.0, a card read 0.7. `grTexSource` and the two others come from `fxSetupFXUnits` at
  the start of the next `fxRunPipeline`, before the next draw's vertex work: `fxtris.c:1579-1580` comes before
  `_tnl_run_pipeline` at l.1644-1651 [V].
- **The lever.** At the end of a draw the ICD keeps its last calls, at least 940 B of packets, as a list of
  pointers into `fxMesa->verts`. It makes them at its next Glide call: the entry of the next `fxRunPipeline`
  (before `grTexSource`, and before the next `BuildVertices` overwrites `fxMesa->verts`), or a clear, swap, LFB
  access, finish or texture download. The draw ends 940 B early, and the held bytes drain while the CPU does the
  next draw's setup and vertex work, when the bus is idle today. The triangle stream is unchanged; only the
  calls move.
- **How the calls are held** [I unless marked]:
  - A short delay line of calls. Each call enters it; the oldest is made as soon as the rest still hold at
    least 940 B of expected packets (survivors × 3 × the vertex size). A long list call is split so that only
    its last tested triangles are held: about 15 at 28 bytes a vertex, 12 at 36, at RtCW's survival rate. The
    split costs one more call and a partial packet: the 0.2-1.0 us a deferral above.
  - It holds `grDrawVertexArray` calls (mode, count, pointers) and `grDrawTriangle` calls (a clipped triangle
    sent alone). The list calls point at the draw's own vertices, `[0, Count)`, which only the next
    `BuildVertices` rewrites. The clipper never writes them: its flat-shading copy goes only to a new vertex
    (`t_vb_cliptmp.h:200-204`) [V].
  - A clipped polygon's vertices are new ones at `VB->Count` and up, and the next clipped triangle reuses them
    (`t_vb_cliptmp.h:177`) [V]. So before the next clip, a held clipped polygon's 3-9 vertices (64 B each) are
    copied aside and its pointers moved, or the line is made up to it. That is the only copy, and it costs
    about 0.003 ms a frame at 32 clipped draws [I estimate, not modelled].
  - `render_index` 0 only. The offset, two-side and unfilled paths change a vertex in place around each
    triangle and restore it afterwards (`tnl_dd/t_dd_tritmp.h:39, 289-315`, used at `fxtris.c:677-687`) [V], so
    a held call would read the restored vertex.
- **Its gain** [I, model; `defer_sim.py`]:

  | case | gain ms | fps |
  |---|---|---|
  | D alone, tail of at least 940 B, 0.2 us a deferral | **0.218** | **+2.37 %** |
  | tail of at least 433 / 1300 / 2000 B | 0.126 / 0.230 / 0.219 | |
  | 0.5 / 1.0 us a deferral | 0.193 / 0.150 | |
  | every draw (minimum 0) | 0.223 | |
  | other placements: right before the next session / always before the next vertex work | 0.166 / 0.222 | |
  | **B + D**, tail of at least 940 B | **0.442** | **+4.91 %** |
  | B at 2× / 3× its overhead, alone | 0.326 / 0.219 | |
  | the same with D | 0.329 / 0.199 | |

  90.8 draws a frame defer. 65.7 flush before an ICD state call, 25.1 before the next draw's vertex work. A
  draw gains at most one lead (4.1 us), so 91 draws give at most about 0.37 ms [I arithmetic]. The other two
  placements bracket the design. Flushing right before the next Glide session is the placement the review
  modelled (the review's own figure: 0.17-0.23 ms). It cannot be built where the next draw's vertex work comes
  first, because that work rewrites the vertices the held calls point at. Flushing always before the next
  draw's vertex work is optimistic: where that work is not in the gap before the next session, the flush lands
  inside the game's own work, where the ICD does not run.
- **B and D mostly compete.** Both fill the same idle bus: the time before the next draw's first packet. B moves
  the next draw's vertex work out of that window, so D's held bytes have less to hide behind [I]. D adds 0.03 ms
  to B, and at 3× B's overhead adding D loses 0.02.
- **Where the flush is triggered matters.** Mesa's own hook, `FLUSH_VERTICES` (`main/context.h:278-285`), calls
  `ctx->Driver.FlushVertices` once the driver sets `NeedFlush` [V], and Mesa's state-changing entry points call
  it first [I: the convention; not counted]. It is safe by construction, but `glUnlockArraysEXT` is one of
  those calls (`main/varray.c:826`, which reaches `FLUSH_VERTICES` through `context.h:341-345`) [V]. The
  Quake III renderer unlocks right after a surface's last stage [I: the published Quake III source; RtCW's
  renderer derives from it; not checked here]. So that hook would flush right after most draws and lose most
  of the gain [I]. The design flushes at the ICD's own Glide-touching points instead. Then every direct Glide
  call in the ICD must flush first: `fxdd.c` has 89 lines with a `gr*` call, `fxsetup.c` 86, `fxtris.c` 42,
  `fxapi.c` 38, `fxtexman.c` 26, `fxddspan.c` 18, `fxddtex.c` 4 [V grep of the fork]. A debug build that asserts
  "nothing held" in a wrapper around every Glide entry the ICD uses catches a missed one; `fxsetup.c`'s
  `fx_sh_*` wrappers (l.185-260, routed by the `#define`s at l.411-414) show the shape [V]. Make-current and
  context destroy flush too.
- **What still needs a buffer:** the bus during the game's own work. The ICD does not run there, so it cannot
  feed the bus [I]. That needs bytes queued beyond the 940 B lead: host-fifo lever (b), whose P1 mirror measured
  -6.6 to -13.9 % in RtCW, 6-11 times the model's cost (`perf_1223/glide094m_shadow/README.md:43-47`;
  `remaining-work.md:128`) [V].
- **The state work is cheap, and it waits on nothing.** Glide's state sessions are 1,053 a frame and 0.060 ms of
  CPU [V `results/rt_interleave.txt` l.17]. The ICD and Glide state work in the profile comes to about 0.5 ms a frame
  (`rtmodes/analysis.txt:65-96`) [V sum of listed rows; I classification]. It must precede the draw's triangles,
  so it cannot move into the draw's slices [I].

## Risks

| risk | answer |
|---|---|
| exactness lost: z-fighting in multi-pass | block functions over the same kernels; pinned kernel hashes; the true-code harness; the mingw-object harness; `verify` on the box |
| code layout moves other titles ±0.3 % (the 0.1.106 gate failed on -0.25 / -0.27 %, `remaining-work.md:130`) [V] | the gate's layout round. 0.3 % is small against +4.6 % |
| first use of the emit's `start > 0` path (`fused-vertex-path.md:116`) [V] | the harness covers every emitter and every start |
| the clipper rewrites clip codes (above) | the harness forces exact-boundary vertices (x = w, w near 0) |
| stale-state corners: a texture scale (`fxtris.c:1595-1604`, read at `fxvbtmp.h:92`) or the viewport (`fxvbtmp.h:81`) changes with no array change [V] | wrappers keep A's `changed_inputs`; the harness changes each one alone |
| CPU work that misses cache hides less than overlap2's ALU spin | step 0b on the box, before step 2 |
| partial packets, more calls | +1.4 KB and about 0.03 ms a frame at k = 10, charged in the 445 cycles [I]; counters; the cut-on-survivors fallback |
| `RETROGL_CULL` / `STRIPS` / `UBCOLOR` / `COMPACT2` / `TNL_REUSE` | CULL acts per triangle in the batched function, so it is unaffected; STRIPS and TNL_REUSE are excluded; UBCOLOR's source pointer takes the `start` offset (`fxvbtmp.h:143-144`) [V]; COMPACT2 is upstream of the pipeline [I] |
| the overhead a call is larger than estimated | the gain stays at 0.30 ms or more up to about 2.2× the 595-cycle estimate, about 3.3× the first version's 0.2 us [I grid]; step 1 times the loop with rdtsc before any timed gate; k = 15-20 hold up better at 2-3× |
| the model is wrong, as the mirror's was 6-11× | the new costs are per-call CPU, not byte copies; step 0's counters, step 1's rdtsc and the FIFOSTAT pair (judged on frame time) check it |
| D: a direct ICD Glide call while calls are held (state applied to the wrong triangles, or their vertices overwritten) | flush at `fxRunPipeline`'s entry and before every ICD Glide call; a debug wrapper on every Glide entry asserts nothing is held; the host test's Glide stub checks the order |
| D: the batched function reuses one pointer array (`static void *ptrs[FX_ELT_CHUNK]`, `fxtris.c:1245`) [V] | held calls get their own array; the strips and cull branches of the same function (`fxtris.c:1239-1308`) hold their primitive mode with it |
| D: a held clipped polygon's vertices are reused by the next clip (`t_vb_cliptmp.h:177`) [V] | copy them aside before the next clip (above); a host-test mutant that skips the copy must fail |
| D: raster paths that change a vertex in place (offset, two-side, unfilled) [V `t_dd_tritmp.h:289-315`] | D at `render_index` 0 only |

## Build plan

The order mirrors fused-vertex-path.md §10 (l.205-216) [V]. Steps 0 and 1 are shared with it.

**Lever D comes first.** It changes no vertex work and needs no stamps or blocks:

- **D1. `RETROGL_DEFER=<bytes>`** (on = 940). Draws expected to send at least 1,880 B (about 26 tested
  triangles) at `render_index` 0 keep their last calls of at least that many bytes in the delay line above,
  with their own pointer array. Flush at
  `fxRunPipeline`'s entry and before every other ICD Glide call (clear, swap, LFB, read pixels, finish and
  flush, texture download, the direct state calls in `fxdd.c`, make-current, destroy). A debug build wraps
  every Glide entry the ICD uses and asserts that nothing is held.
- **D2. Host test:** a Glide stub records the calls. The flattened triangle stream must equal A's, and no other
  Glide call may run while calls are held. Sequences put clipped polygons, one and two, in the held tail.
  Mutants that must fail: no flush at `fxRunPipeline`'s entry; no copy of a held clipped polygon.
- **D3. Gate:** the cells below with arms `d0` / `d940`. Expect RtCW +1.6 to +2.5 % (0.2-1.0 us a deferral) if
  step 0b holds [I, `results/rt_defer.txt`]. Judge: RtCW d940's mean at least +1.5 % over d0's and every d940
  run above d0's median; every other title within d0's spread; frames 0 px different; no log growth.

Then B, on top of D, only while step 1's numbers say it pays:

0. **Counters only** (no behaviour change):
   - eligible draws, eligible bytes, `ClipOrMask` draws, clipped and rejected triangles, triangles per eligible
     draw;
   - `kcyc_vtx/f` and `kcyc_emit/f` (rdtsc around the vertex stage and `BuildVertices`, as fused §7 plans);
   - transformed vertices a frame (`verts/f` exists, `fxapi.c:1720`).

   One untimed RtCW and Quake III cell on `.124` replaces this page's [I] shares.
   **Stop** if eligible draws carry under about half of RtCW's vertex bytes, or if `kcyc_vtx + kcyc_emit` is
   under about 0.5 ms a frame.

   **0b.** A `glidelab` overlap run whose spin walks 64 KB to 1 MB of memory instead of registers. It tells
   whether the 940 B lead holds when the work between bursts misses cache. The tool exists
   (`perf_1221/overlap2`).
1. **`RETROGL_SLICE=block`.** Add the wrappers, the three block functions, the stamps, completion and P.
   Eligible draws do their vertex work in blocks but in today's order: every block before the first submit, then
   A's render loop. The Glide call log must equal A's call for call. This proves the machinery with nothing new on
   the bus. **Time it on the box** (an untimed cell): rdtsc gives the cycles a block for the bookkeeping and the
   three kernel calls, and the cycles a tested triangle for the walk. **Stop B** if they put the overhead a call
   at k = 10 above about 3× the estimate (about 1,800 cycles): B + D then gains no more than D alone (0.22 ms)
   [I, grid and `results/rt_defer.txt`].
2. **`RETROGL_SLICE=<k>`** (on = 10, first call 5): the lazy slice loop above. The Glide stream equals A's
   triangle for triangle. Only the call grouping differs. Untimed counters first: calls a frame (expect about
   985), packets a call (1.7-1.9) and rdtsc around the whole loop. Pick k from the grid row whose overhead
   matches: 10 up to about 1.5×, 15-20 at 2-3×.
3. **`RETROGL_SLICE=verify`.**
   - Each eligible draw runs B into shadow copies of the store, the VB fields and `verts`, with its Glide calls
     recorded, not sent.
   - Then A draws for real.
   - Every byte and the flattened triangle stream are compared.
   - Mismatches are counted into `C:\retrogl.log` at close.
4. **The k sweep on the box** (10 against 20), only if step 1 put the overhead above about 1.5× the estimate.
   Below that, k = 10, 15 and 20 differ by under 0.01 ms in the model [I grid]. Then, only if step 0 shows
   enough plumbing, the fused kernel inside the blocks (`RETROGL_FUSED`, fused doc steps 2+).
5. **On by default only after the gate passes.** `RETROGL_SLICE=0` stays the off switch.

## Host tests that prove exactness

These follow the repo's patterns: true code extracted with `git show`
(`tests/python/test_icd_compact2_real_mesa.py`), and mingw objects run on the host
(`tests/python/test_icd_d3palsse_source.py:38-82`) [V].

1. **`tests/native/harness/icd_slice_real.c` + `tests/python/test_icd_slice_real.py`.** The fork's true
   `t_pipeline.c`, `t_vb_vertex.c`, `t_vb_render.c`, `fxslice.c`, `fxvb.c` and the emit template run under a
   recording Glide stub (the `icd_cubeface_raster_real.c` pattern). Each sequence runs as A (`RETROGL_SLICE=0`)
   and as B (block, k = 1, 2, 5, 10, 20, 1000; block sizes 1, 7, 16, 64).
   - **Compared, after every pipeline run:**
     - every Glide call in order, with the triangle stream flattened (each triangle's three 64-byte GrVertex
       images);
     - the store's clip and proj data and metadata, `clipmask`, or/and masks and `save_*`;
     - `VB->ClipPtr` / `NdcPtr` / `ClipMask` / `ClipOrMask` / `ClipAndMask`;
     - `fxMesa->verts[0, Count)`;
     - the render stage's effective inputs.
   - **Sequences:**
     - random CVA locks with 1-6 passes changing colour and texcoord pointers;
     - unlocked draws;
     - index patterns: sequential, random, strided, degenerate, sharing across slices;
     - all inside, partly clipped, every triangle rejected with andmask 0, andmask non-zero;
     - exact-boundary vertices (x = ±w, w = 0, w < 0);
     - TMU0 and TMU0+TMU1; UBCOLOR; flat shading (CopyPV);
     - ineligible passes mid-lock (texgen, texture matrix, user plane, PTEX texcoords, `GL_SELECT`, fallback,
       fog coordinate);
     - a texture-scale change alone, a viewport change alone;
     - fog on, a compute-mode reject, then a draw under the same lock with a new modelview and a fallback;
     - stamp-counter wrap; the first run of a context.
   - **Mutants that must FAIL:**
     - emit before Start;
     - a block transformed twice;
     - masks reset at a block;
     - no completion;
     - completion emitting under a non-zero andmask;
     - P dropped;
     - fog's `changed_inputs` not restored after a reject;
     - no notify for an all-rejected, andmask-0 draw;
     - a cut inside a triangle;
     - a stale stamp after wrap.
2. **`tests/native/harness/icd_slice_x86.c`** (mingw objects to elf32, run with `-m32`). The real
   `sse_xform3.S`, `x86_cliptest.S` and emit objects.
   - **Asserted:** one whole-range call equals any block partition, bit for bit.
   - **Conditions:**
     - x87 precision 24, 53 and 64;
     - every rounding mode;
     - MXCSR FTZ on and off;
     - stack alignment mod 16;
     - random inputs with denormals and w near 0.
   - **Between blocks:** a stub that does x87 work with `fnstcw`/`fldcw`/restore, like Glide's conversions.
3. **`tests/python/test_icd_slice_source.py`.**
   - Off by default: no environment value means 0.
   - `run_vertex_stage`, `run_render`, `clip_elt_triangles` and `fx_render_triangles_elts_batched` byte-identical
     to the base (pinned hashes).
   - `sse_xform3.S`, `x86_cliptest.S` and `fxvbtmp.h` pinned.
   - In the built DLL:
     - one out-of-line `clip_tri_4`, called from both sites;
     - no SSE2 instruction;
     - no new `fldcw` or `ldmxcsr`.
4. **`tests/native/test_fxslice.c`.** The Win32-free decisions: eligibility, stamps and wrap, cuts (first call
   5, then k), P.

## The `.124` gate plan

In the style of `perf_1223/icd0106` and `perf_1223/glide094m_shadow` [V their READMEs].

- **One candidate DLL.** The arms are the cell's own environment through `v56k_bench --env`, interleaved cell by
  cell as 094m did (`glide094m_shadow/README.md:15, 218-224`) [V]:
  - `s0` = `RETROGL_SLICE=0`, said explicitly;
  - `s10` = `RETROGL_SLICE=10`;
  - both with `RETROGL_DEFER` at the value the candidate ships, said explicitly. D's own gate (D3) uses the same
    rounds with `RETROGL_DEFER=0` / `=940`.
- **One clean cfg 5 boot** (4 chips, no AA) through `v56k_aa_round.py`. Pieces with `--only`; `--no-reboot` after
  the first (`icd0106/README.md:218, 243-244`) [V].
- **Rounds:**

  | round | what | arms | runs | why |
  |---|---|---|---|---|
  | 1 | RtCW 1024x768x16, 1 warm-up | s0 s10 s0 s10 ... | 6 + 6 | the target, if step 0b holds. Over today's path: about +2.5 to +5 % (+4.6 % at the estimated overhead, +3.6 % at 2×, +2.4 % at 3×). Over D in both arms: +2.5 / +1.2 / 0 %. Step 1's rdtsc says which [I] |
  | 2 | Quake III 1024x768x16 and x32 | s0 / s10 | 4 + 4 each | CVA, eligible; its stall is 0.302 ms a frame (`glide094l_fifostat/README.md:13`) [V]. A rough replay of its trace with RtCW's per-byte inputs gives B +1.7 % at the estimated overhead, +1.0 % at 2×, +0.1 % at 3×, and D alone +0.7 to +1.2 % (`results/q3_check.txt`) [I]. Expect +0 to +2 % |
  | 3 | Serious Sam TSE 1024x768x32 | s0 / s10 | 2 + 2 | stall 0.999 ms of 25.5 (l.12); eligibility unknown until step 0 |
  | 4 | Quake II x32, DOOM 3 640x480x32 | s0 / s10 | 3 + 3, 1 + 1 | ineligible paths (immediate mode; lighting and combiners): must read level |
  | 5 | layout | the shipping ICD vs the candidate at s0, A B A | RtCW, Quake III x16, TSE | separates code layout from the lever (`remaining-work.md:130`) |
  | 6 | RtCW k sweep | `RETROGL_SLICE=20` against s10 | 3 each | only if step 1 put the overhead above about 1.5×; picks k |

  Counter-Strike gets no speed verdict: the recent gates could not give it one (`remaining-work.md:127`,
  "Counter-Strike still no verdict") [V]. It draws in immediate mode, so it is ineligible anyway [I].
- **Untimed cells:**
  - **Frames:** `trishot.py` + `framecmp.py` at demo frame 300, with two `vcrctl fbshot --clut` 3 s apart that
    must agree (`icd0106/README.md:248`) [V]. RtCW x16 and Quake III x16 / x32, s0 against s10: **0 px
    B-specific**.
  - **`RETROGL_SLICE=verify`** for RtCW and Quake III: **0 mismatches** in `C:\retrogl.log`.
  - **FX_PROFILE counters** for RtCW at s10. Expect about 91 sliced draws a frame, about 985 calls a frame (1.7-1.9
    packets a call) and about 32 clipped-content draws a frame [I, `results/rt_interleave.txt`]. A large miss
    reopens this model.
  - **FIFOSTAT:** the 094l Glide with s0 and s10, traced against traced. Tracing costs RtCW about 10 %
    (93.0 against 103.0 fps, `glide094l_fifostat/README.md:24-25`) [V]. **Judge the pair on frame time, never
    on the stall alone.** The slice loop's own CPU fills bus waits, so the stall falls even when the gain does
    not: at 3× the overhead the model's stall falls 1.403 -> 0.330 ms while the gain is only 0.219 [I grid].
    In the model the gain is the stall's fall minus the CPU the loop adds (0.698 - 0.285 = 0.413). At the design
    the measured stall should fall from about 1.58 toward about 0.88 ms (1.576 - 0.698) [I]. Report it, and
    check the traced frame-time gain against that fall minus the loop's CPU from step 1's rdtsc. The traced s10
    run also carries about 355 more hooked sessions a frame (partial packets, `results/facts.txt`), 0.029 ms at
    165 cycles each [I]: subtract them.
- **Box safety, as icd0106** (`icd0106/README.md:283-306`) [V]:
  - `gatebox.py` hold, refreshed per piece, and `alive` after shots;
  - `box_state.py` and `local_glides.py` before and after;
  - `put_back` on every exit path;
  - signals ended the clean way;
  - the downgrade guard where the layout round stages the older ICD;
  - a dry run under `checks/guard.py`.
- **Judge:**
  - **RtCW:** s10's mean at least +2 % over s0's (+1 % when D is on in both arms), and every s10 run above
    s0's median.
  - **Every other title:** s10 within s0's spread.
  - **Frames:** 0 px B-specific.
  - **Verify:** 0 mismatches.
  - **Log:** no growth.
- **Time:** about 2-2.5 h [I, from icd0106's 2 h 27 min for 83 cells].

## After the review

An adversarial review of the first version made four findings. Each was re-checked against the data.

| finding | held? | what changed |
|---|---|---|
| 1. The robustness claim rested on a slicing the design does not use (floor 900 B: 594 calls of 1,081 B); the 0.2 us left out the walk; wrong labels; model outputs tagged [V] | yes. The review's numbers reproduce exactly: 0.459 / 0.397 / 0.324 / 0.241 / 0.019 ms at 0.2 / 0.4 / 0.6 / 0.8 / 1.2 us (`interleave_sim.py --slice-rule floor --slice 450 --first-slice 300 --overhead-us <u> --overhead-call-cyc 0 --overhead-tri-cyc 0 --w-place largest`) | Calls are cut at k = 10 tested triangles, first 5 (985 calls of 652 B); W leaves the gap before the entry burst; the overhead is 445 cycles a call + 15 a tested triangle. Headline 0.413 ms (+4.6 %), robust to about 2.2× that (3.3× the old 0.2 us); a k × overhead grid; rdtsc at step 1; gate +2.5 to +5 % if step 0b holds; the Quake III row re-checked on its own trace (`q3_check.py`); model outputs tagged [I] |
| 2. "Only a buffer" ignored call deferral | yes | `defer_sim.py`: D alone 0.218 ms, B + D 0.442; they compete for one idle window. The claim is withdrawn except for the game's own work. D now leads the build plan, with how calls are held, the clipped-polygon copy and the `render_index` 0 limit |
| 3. The FIFOSTAT cell judged the mechanism on stall alone, with a target from the old row | yes | judged on frame time; the stall (about 0.88 ms) is reported and reconciled with the loop's rdtsc and the hooks' extra 0.029 ms |
| 4. The remaining-gap claims (the review text is cut off at "The remaining-gap cla") | re-checked here: yes | the 0.958 ms gap mixed two runs and builds; the gap is 0.93-1.31 ms. "What remains is bus stall that only fewer bytes or a buffer removes" is withdrawn: the bytes are the same, so Wicked3D's lead is CPU time [I] |

## Files

- `interleave_sim.py`: the replay, the plan per draw, the sweep and the k × overhead grid
  (`python3 -B interleave_sim.py --sweep`; it writes `results/`). It reads the trace through `fifosim.py` by path
  and writes nothing else.
- `results/rt_interleave.txt`: the tables above.
- `results/rt_interleave.json`: every run's numbers, the grid, the size classes, the draw kinds and the
  between-draw facts.
- `defer_sim.py` (`python3 -B defer_sim.py`): lever D alone and with B, in a sequential replay. It imports
  `interleave_sim.py` by path. Output: `results/rt_defer.txt`, `results/rt_defer.json`.
- `q3_check.py` (`python3 -B q3_check.py`): B and D replayed on the Quake III trace with RtCW's W per byte and
  bytes a tested triangle; a rough check of the gate's Quake III row, not a Quake III model. Output:
  `results/q3_check.txt`, `results/q3_check.json`.
- `facts.py` (`python3 -B facts.py`): the side facts. The repeat-draw share, the FIFOSTAT hooks' time a frame,
  the partial-packet table, today's calls a frame with the cost a call they bound, and the walk's cost a
  triangle. From the same trace, `perf_1219/rtcw/README.md:104-108`'s counts and `rtmodes/analysis.txt:66, 83`.
- `results/facts.txt`, `results/facts.json`: its output.

The four scripts read the traces through `perf_1222/glide094l_fifostat/fifosim.py`, imported by path with
bytecode writing off. They write only into `results/` here.
