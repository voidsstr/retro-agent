# tsestk2: Serious Sam TSE's frame on ICD 0.1.104 + h5 Glide 094i, with call stacks (clean-room lane, `.124`, 2026-12-22)

**Result:** in TSE's demo frames, the CPU spends **5.2 % of the frame in `grFinish`**, waiting for the
four chips to go idle before an LFB read. That is about 1 ms of a 20.2 ms frame. The wait is how a
depth read-back works: TSE reads depth back for its lens flares, and a value read before the board
has drawn the pixel would be wrong. **No driver change is planned for it.** The rest of the frame
is the game's code (44 %), our ICD (22.5 %) and our Glide (22.5 %).

0.1.104's packed colours (`RETROGL_UBCOLOR`) show up in this game too. `trans_4_GLubyte_4f_raw`
was 1.2 % of TSE's frame on 0.1.100 (`../tsestk/`). It is not in this profile at all.

This is the profile `../tsestk/` meant to take. That run read a stack file left on the box from
12-20, because ICD 0.1.100 writes no stack file. This one deleted the box's old profile files first
and checked that the profile's module lines name 0.1.104 and 094i.

## The run

- One clean boot, cfg 5 (4 chips, no AA), `serioussam2:opengl-speed+ours` at 1024x768x32, three
  timed cells: a warm-up (50.8 fps), the profiled cell (51.3 fps) and an unprofiled one (52.2 fps).
- ICD 0.1.104 `c8a1f86d` installed as the system ICD for the round, then the box's `aa5b20e2` put
  back. h5 Glide 094i `877684c2` staged beside `SeriousSam.exe`, then removed.
- The box ended as found (`box_state_after.txt`, `local_glides_after.txt`).
- **The symbols are the right ones.** The profile's `# mod` lines place `glide3x.dll` at
  0x63040000, size 0x1e7000, and `retroicd.dll` at 0x63380000, size 0x30f000. Those are 094i's and
  0.1.104's own ImageBase and SizeOfImage.
- The stack file has 96,971 records over 8,740 frames, none dropped. The report keeps the 8,513
  steady frames (`--frames steady:60`, level loading excluded): median 20.2 ms, 51.6 fps.

## Where the time goes (steady frames)

| module | share |
|---|---|
| `engine.dll` (the game) | 44.3 % |
| `retroicd.dll` (our ICD 0.1.104) | 22.5 % |
| `glide3x.dll` (our Glide 094i) | 22.5 % |
| `msvcrt.dll` | 4.5 %, nearly all for the game's DLLs |
| `entitiesmp.dll` (the game) | 3.8 % |
| `ntdll.dll` | 1.8 % |

The biggest driver entries:

- **Glide:** `__grDrawTriangleList` 7.0 %, `__grSstStatus` 6.7 %, `__grDrawVertexList` 1.6 %,
  `__grCommandTransportMakeRoom` 1.3 %, `__grBufferNumPending` 0.8 %.
- **ICD:** `emit_wgt0` 2.6 %, `_mesa_x86_cliptest_points4` 1.4 %, `_tnl_vb_bind_arrays` 0.9 %, the
  two SSE transforms 0.8 % + 0.7 %, `fx_render_triangles_elts_batched` 0.8 %,
  `tnl_compact_drawelements` 0.7 %.

`__grDrawTriangleList` is bound by its stores to the FIFO (COPYPLAN, `../glide094j_copyplan/`, did
not move it). `emit_wgt0`, the transforms and `cliptest` are what the fused vertex path would merge
(`voodoo-cleanroom/docs/research/v5-1222/fused-vertex-path.md`).

## Who waits for the board

`__grSstStatus` reads the status register of all four chips. Its callers:

| caller | share of `__grSstStatus` | share of the frame |
|---|---|---|
| `grFinish` | 78.2 % | 5.2 % |
| `_grBufferNumPending` (the swap-pending check) | 13.6 % | 0.9 % |
| `_grHwFifoPtr` and the FIFO room checks | about 6 % | 0.4 % |

The 12-word stack window ends just past `grFinish`'s frame, so its caller is not in the samples. The
source settles it. In 094i, the only `grFinish` calls during play are in `_grLfbLock` (every lock
without `GR_LFB_NOIDLE`) and in `grLfbUnlock` (a nested READ lock in SLI). The ICD reads depth with
`grLfbReadRegion` (`fxddspan.c` `fxReadDepthSpan_*`), which takes that lock once per row. TSE reads
depth for its lens flares (`gap_iOptimizeDepthReads=1`, the engine's default: `../../perf_1220/stkprof/`).

Each wait costs at least 12 uncached reads across the bridge: `grFinish` wants the board idle 3
reads in a row, and each read covers 4 chips. A read that finds the board busy costs more. What can
be saved:

- **The first read of a frame has to wait** for the chips to draw the frame so far. That is the
  dependency, not overhead.
- **Later reads in the same frame find the board idle** and pay only the confirmation reads and the
  lock's register writes. Skipping `grFinish` when nothing reached the FIFO since the last idle
  confirmation would save that part. The lock's own register writes (`_grSstOrigin`, the unlock's
  `renderMode`) do reach the FIFO, so even that shortcut must wait for them.
- **This profile cannot count the reads per frame.** That needs a counter in the lock path. Until
  it is counted, the saving cannot be sized. If TSE makes about ten reads a frame, the later reads
  cost roughly 0.1 ms, 0.5 % of the frame. TSE's run-to-run spread is about 1 % (52.0-53.3 at the
  same settings in `../swappend2/`).

The engine's own `gap_iOptimizeDepthReads=2` (read every 0.1 s instead of every frame) would cut
the waits. It changes how often the flares update, and it is not a driver setting, so the bench
keeps the engine's default.

## Files

| file | what |
|---|---|
| `run_tsestk2.sh`, `cells_tsestk2.json`, `run_tsestk2.log`, `round.log`, `round/` | the run |
| `box_state_before.txt`, `box_state_after.txt`, `local_glides_before.txt`, `local_glides_after.txt` | the box as found, before and after |
| `prof_tse2_stk.txt` | the raw flat profile, with `# mod` lines |
| `prof_tse2_stk.txt.stk.xz` | its stack records (7.8 MB raw; `icdprof.py --stacks` reads the `.xz` as it is) |
| `prof_tse2_stk.flat.txt` | the flat report the run wrote (all frames) |
| `prof_tse2_stk.report.txt` | the stack report on the steady frames, against `../icd0104/` and `../glide094i/` |
