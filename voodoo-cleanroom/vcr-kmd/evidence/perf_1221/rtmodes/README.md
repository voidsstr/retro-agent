# rtmodes: RtCW's "two speeds" are the game's first demo frame (clean-room lane, `.124`, 2026-12-22)

**Result.** RtCW's timedemo clock includes the demo's first frame. How long that frame takes varies
from run to run, and that alone moves the reported fps from 100.7 to 104.9.

- The clock covers 65-73 ms of the first frame in the seven fastest runs and 82-200 ms in the other seven.
- In the slow runs, the first frame's extra time is the game's own code (`cgame_mp_x86.dll`, `wolfmp.exe`,
  `ddraw.dll`), and the thread is blocked for part of it.
- The other 419 frames run at **105.2-106.3 fps in every run, a 1.0 % spread**. The game's own fps
  figures spread 4.2 %.
- So the slow speed is not a driver cost we can remove. It is noise that a timedemo fps carries into
  every RtCW A/B.

The long frame after the demo is outside the clock. In it the game resolves its message-of-the-day server
(`Resolving wolfmotd.idsoftware.com` / `Couldn't resolve address`), and its log prints the timedemo result
first.

**A correction.** The first version of this README blamed that DNS frame. It was written from a window
placed by fitting frame sums, and on the fast runs that fit had slid past the demo's end. The game's log
and the frame counting below replace it.

## The run

- **Boot:** one clean cfg 5 boot (4 chips, no AA).
- **Cells:** `rtcw:allours` at 1024x768x16. ICD 0.1.104 `c8a1f86d` was the system ICD for the round, and
  h5 Glide 094i `877684c2` sat beside the game. The box's own `aa5b20e2` was put back afterwards
  (`box_state_after.txt`: as found).
- **Profiling:** a warm-up (94.5 fps), then 14 runs, each with its own flat and stack profile
  (`RETROGL_PROF_STACK`, about 2.6 % overhead, `../rtstk/`). Every profile carries its `# mod` lines.
- **Results:** 101.8, 100.7, 102.6, 104.8, 102.7, 104.7, 104.9, 103.8, 104.9, 104.6, 103.5, 104.6,
  104.6, 101.1 fps. Each is the game's own line, e.g. `421 frames, 4.2 seconds: 100.7 fps`.

## Finding the game's 421 frames among the profiler's

The stack file records every frame's length (SwapBuffers to SwapBuffers). `analyse_rtmodes.py` places the
demo as follows:

1. **The load frame X.** The load ends with one long frame, 300-630 ms: the renderer drawing every image
   once (`NNN msec to draw all images` in the game's log). It is followed by a frame under 1 ms.
2. **The first demo frame F.** The frame after that, X + 2.
3. **The last counted frame N.** Counting on to F + 420 lands, **in all 14 runs**, on the longest frame
   after the demo. That is the frame that reads the demo's end, prints the result and then resolves the
   MOTD server.

So the game's 421 frames are F to F + 420, and its clock covers part of F and all of F + 1 to F + 419.
That gives two numbers per run:
- the clock's part of F = 421 / fps - (the sum of frames F + 1 to F + 419);
- the body's fps = 419 / (that sum).

| run | game fps | first frame F | clock's part of F | F busy | F's busy samples | body fps |
|---|---|---|---|---|---|---|
| 09 | 104.9 | 69.1 ms | 67.1 ms | 99 % | our Glide 17 (texture downloads 14), ICD 9 (clip test 9), game 9 | 106.18 |
| 12 | 104.6 | 70.1 ms | 69.3 ms | 101 % | our Glide 19 (downloads 14), ICD 9, game 7 | 105.93 |
| 13 | 104.6 | 71.2 ms | 65.2 ms | 99 % | our Glide 19 (downloads 14), ICD 10, game 6 | 105.82 |
| 04 | 104.8 | 75.9 ms | 70.6 ms | 98 % | our Glide 18 (downloads 16), ICD 13, game 7 | 106.17 |
| 07 | 104.9 | 90.1 ms | 69.7 ms | 82 % | our Glide 16 (downloads 15), ICD 13, game 5 | 106.25 |
| 08 | 103.8 | 90.8 ms | 73.2 ms | 84 % | our Glide 16 (downloads 13), ICD 15, game 6 | 105.21 |
| 06 | 104.7 | 93.3 ms | 69.5 ms | 80 % | our Glide 17 (downloads 15), ICD 14, game 6 | 106.03 |
| 11 | 103.5 | 109.0 ms | 107.9 ms | 95 % | `cgame` 22, our Glide 14, ICD 11, `wolfmp` 5 | 105.81 |
| 10 | 104.6 | 116.3 ms | 82.1 ms | 59 % | ICD 16, our Glide 10, game 7 | 106.27 |
| 05 | 102.7 | 148.8 ms | 129.5 ms | 55 % | `cgame` 25, `wolfmp` 12, ICD 4 | 105.55 |
| 03 | 102.6 | 168.1 ms | 149.3 ms | 53 % | `cgame` 35, `wolfmp` 10 - no driver sample | 105.97 |
| 01 | 101.8 | 198.9 ms | 184.6 ms | 51 % | `cgame` 21, ICD 21, `wolfmp` 5, `ddraw` 5 | 106.05 |
| 14 | 101.1 | 238.7 ms | 194.2 ms | 37 % | `wolfmp` 20, `cgame` 17, `ddraw` 7 - no driver sample | 105.54 |
| 02 | 100.7 | 350.3 ms | 200.2 ms | 30 % | `wolfmp` 49, `ddraw` 4 - no driver sample | 105.26 |

"Busy" is F's stack samples per ms against the body's, taking the body as fully busy. A sample taken
while the thread is blocked is only counted as idle and leaves no stack, so a blocked stretch cannot be
attributed.

- **The fast first frame is mostly ours:** our Glide downloading textures, and the clip test. The same
  downloads (41-42 samples) also appear in the load frame X, which is outside the clock.
- **A slow first frame is the game.** In runs 02, 03 and 14 it holds no driver sample at all, and in the
  slow runs the thread is blocked for 41-70 % of the frame.
  - *Likely, unproven:* reading assets used for the first time. The slow runs' load frames are also the
    longest (480-630 ms against 300-430 ms), and their game logs report the slowest image drawing:
    318-343 ms against 292-307 ms.

## What it means for measurement

- **An RtCW timedemo fps carries up to about 4 % from the game's first frame.** The driver's work in the
  rest of the demo varies about 1 %. The 12-21 swap-pending sweep's slow runs (98.6-100.0 fps next to
  105.6-105.9) look exactly like this.
- **For an RtCW A/B, compare body fps.** Read it from the stack profiler's frame records with this
  script's method, and run the profiler on both sides. Otherwise, use many interleaved runs. The published
  figure is still the game's own fps.
- **A cheap follow-up:** a frame-time log written at exit, one DWORD per swap with no sampling, would give
  the body fps on every run at no cost. `RETROGL_PROF_FRAME` is not that: it only filters which frames'
  samples are kept.

## RtCW's frame, pooled over the 14 runs

The demo bodies only: 5,866 frames, 28,344 samples, mean frame 9.447 ms (105.9 fps with the profiler on).

| module | share | ms a frame |
|---|---|---|
| `wolfmp.exe` (the game) | 37.5 % | 3.54 |
| `glide3x.dll` (our Glide 094i) | 32.6 % | 3.08 |
| `retroicd.dll` (our ICD 0.1.104) | 21.6 % | 2.04 |
| `cgame_mp_x86.dll` (the game) | 5.4 % | 0.51 |
| `ntdll.dll` | 2.1 % | 0.20 |

| function | share | ms a frame |
|---|---|---|
| `glide3x!__grDrawTriangleList` | **28.1 %** | **2.66** |
| `retroicd!emit_wgt0` | 2.3 % | 0.22 |
| `retroicd!_mesa_x86_cliptest_points4` | 2.0 % | 0.19 |
| `retroicd!emit_wgt0t1` | 1.8 % | 0.17 |
| `retroicd!_mesa_sse_transform_points3_general` | 1.8 % | 0.17 |
| `retroicd!fx_render_triangles_elts_batched` | 1.2 % | 0.11 |
| `retroicd!clip_tri_4` | 0.8 % | 0.08 |
| `glide3x!__grCommandTransportMakeRoom` | 0.4 % | 0.04 |
| `glide3x!__grSstStatus` | 0.3 % | 0.03 |

The full list is in `analysis.txt`.

- **Chip waits are negligible inside the demo.** `__grSstStatus` is 0.03 ms a frame, and
  `__grBufferNumPending` is not in the top 40. The big shares that whole-run profiles give these
  functions come from the menu frames after the demo.
- **`__grDrawTriangleList` is the CPU stalled while the vertices cross the bus.** About 700 KB a frame
  (`../../perf_1219/rtcw/`) in 2.66 ms is about 260 MB/s, the PCI-66 path's rate. The lever is to keep
  the CPU working while those stores drain. `../overlap/` measures how far the CPU can run ahead of the
  bus, which decides between fused emission and a software "bus master" (`../overlap/README.md`,
  `voodoo-cleanroom/docs/research/v5-1221/host-fifo.md`).

## Files

| file | what |
|---|---|
| `run_rtmodes.sh`, `cells_rtmodes.json`, `round.log`, `round/` | the run (`round/rtm_NN/*.log` holds each run's game log) |
| `box_state_before.txt`, `box_state_after.txt`, `local_glides_before.txt`, `local_glides_after.txt` | the box as found, before and after |
| `prof_rtm_NN.txt`, `prof_rtm_NN.txt.stk.xz`, `prof_rtm_NN.flat.txt` | each run's flat profile, its stack records and its flat report |
| `analyse_rtmodes.py`, `analysis.txt` | the analysis above |
