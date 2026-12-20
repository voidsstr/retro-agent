# RETROGL_CULL on `.124`: rejected (2026-12-19, clean-room lane)

ICD candidate **0.1.101-cull1** (fork branch `retro3dfx-0101-cull`, commit
`6783591`, built `retroicd_0.1.101-cull1-test.dll` md5 `2feaecd3`). With
`RETROGL_CULL=1`, `fx_render_triangles_elts_batched` drops a back face itself
before Glide sees it, using `fxcull.h`. The ICD drops a triangle only when the
sign of its area is beyond rounding doubt. Any triangle that close to zero is
left to Glide, so the decision always matches Glide's own `_grTriCull`. On the
host, 8,000,000 random, sliver, tiny and degenerate triangles gave 0 drops
that Glide would have drawn (`fxcull.h` comment).

The question: RtCW sends 9,693 triangles a frame and Glide culls 2,302 of them
on the CPU. Wicked3D sends 7,356 and Glide culls none. Is our gap to Wicked3D
the triangles Glide receives only to throw away?

## Result: no speed change

V5 6000, 4 chips, cfg 5. One clean boot carried `perf_1219/rtcw` and this
round. Cells ran in the listed order (`cells_cull.json`, `round_cull/`):

| title / mode | reference (unset) | `RETROGL_CULL=1` |
|---|---|---|
| Quake III 1024x768x16 | 152.3, 152.5 | 152.6, 152.1 |
| RtCW 1024x768x16 | 96.9 (first after the warm-up), 101.0, 100.7 | 100.3, 100.8, 100.6 |
| RtCW 640x480x16 | 103.8 | 102.8 |
| RtCW 1024x768x32 | 66.4 | 67.3 |
| RtCW 1024x768x16, profiler on | 99.6 | 99.4 |

The ICD did drop the triangles: `cull totals: 940800 of 3180660 triangles
dropped in the ICD` (29.6%, `retrogl_c_profc.log`). The frame rate did not
move. **RETROGL_CULL is not shipped.** The code stays on the candidate branch.

## Why: Glide's cull was already cheap

There are two frame-gated profiles of RtCW's bench demo. `RETROGL_PROF_FRAME=30`
is new in this candidate (`fxprof.c`). It keeps only the samples of frames that
took 30 ms or less, so level loads and hitches do not count:
- the reference: 428 frames kept, 53 too long;
- with the cull: 429 kept, 52 too long.

The reports are `prof_c16_ref.report.txt` and `prof_c16_cull.report.txt`
(`scripts/benchmarks/icdprof.py`).

| | reference | `RETROGL_CULL=1` |
|---|---|---|
| samples | 2,156 | 2,167 |
| `glide3x.dll` | 29.9 % | 28.1 % |
| `_internal_trisetup` | 365 | 348 |
| `grDrawTriangle` | 86 | 80 |
| `_trisetup_Default_win_cull_valid` | 30 | 34 |
| `retroicd.dll` | 23.3 % | 22.5 % |

Glide tests a triangle's sign before it touches any vertex data. The cost of
a culled triangle in Glide is therefore one call, a few loads and a
multiply-subtract. Taking that out of Glide and doing the same test in the ICD
is a trade of equal costs. Trisetup's samples fell by 5%, and the ICD paid
about as much for its own test.

## What the profile does show: where Glide's time goes

**Most of `_internal_trisetup`'s time is the per-vertex copy.**
- 58% of its samples are in three loops, one per vertex. Each walks
  `gc->tsuDataList` and stores one float per pass.
- The loop at `6e472f10..6e472f24` (`glide3x_h5_094g_c_d2c099dc.dll`) is
  `movss (%edx,%ecx,1)`, `mov (%esi),%ecx`, `add`, `movss`, `test`, `jne`. That
  is a load of the next offset and a data-dependent branch for every float of
  every vertex.

**`TlsGetValue` is 3.4% of the frame.**
- Resolving `kernel32.dll` against `.124`'s own copy (md5 `c24b983d`) puts 73
  samples in `TlsGetValue`.
- These come from Glide's `GR_DCL_GC`. The C build reads the current context
  through `TlsGetValue`, the ABI-correct accessor for any slot (`fxglide.h`,
  `getThreadValueFast`).
- The non-AA `GR_TRIANGLES` path of `grDrawVertexArray` calls the public
  `grDrawTriangle` per triangle. It pays that lookup again on every triangle.
- `KiFastSystemCallRet` is another 1.2% (ntdll `27d9ed8c`).

**Both are per-triangle costs that a batched path avoids.**
- Glide already has a batched path: `_grDrawTriangles` sends up to five
  triangles per packet, with one context lookup per call.
- It is used only where no culling is asked for.
- That is the next experiment: Glide batches when culling is off, and the ICD
  culls only triangles whose sign is beyond doubt. A sliver is drawn by Glide
  with culling on, in order, so its fate is Glide's as before.
