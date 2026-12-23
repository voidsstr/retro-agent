# glide094l_fifostat: a FIFO-session trace in OUR h5 Glide, a model of the shadow FIFO, and a `.124` step (clean-room lane, 2026-12-22)

**Status: RAN on `.124`, 2026-12-23 01:09-01:54** ([Result](#result-2026-12-23-0154)). The step's last line reads
`!!! FAILED: loads sim`: three Serious Sam cells whose log names no Glide (the trace proves the load), and UT's
model failing its own self-check. Neither touches RtCW, the title the shadow FIFO is decided on.

## Result (2026-12-23 01:54)

| title | frame | measured stall | model | self-check | traced |
|---|---|---|---|---|---|
| RtCW 16-bit | 9.740 ms | 1.576 ms | 1.403 (11 %) | **PASS** | 678 KiB, 2,871 sessions a frame |
| Serious Sam TSE | 25.540 ms | 0.999 ms | 1.180 (25 %) | PASS | 849 KiB, 8,274 sessions |
| Quake III 16-bit | 6.395 ms | 0.302 ms | 0.342 (22 %) | PASS | 261 KiB, 1,719 sessions |
| UT 436 GlideDrv | 10.282 ms | 0.337 ms | 0.193 (43 %) | **FAIL** | 247 KiB, 4,724 sessions |
| DOOM 3 | 3.358 ms | 0.002 ms | 0.003 | NOTHING TO CHECK | 3.2 KiB, 76 sessions |

- **The loads.** Every cell ran the staged build `448c4535` (`loads.txt`). Serious Sam's log never names the
  Glide it loads, so its three cells read `!!!` there, but its trace's header names this build
  (`retro3dfx-094l-fifostat h5 glide3x c-trisetup v2`) and `SeriousSam.exe`, and no other build writes a trace.
- **UT's model fails:** it predicts 0.193 ms of stall where 0.337 was measured (43 % a frame). Its predictions
  stay UNVERIFIED.
- **DOOM 3's trace is not its timedemo.** Frames 500-511 carry 3.2 KiB each, against hundreds of KiB for the
  other titles: most likely the loading screen. Nothing follows from it for DOOM 3.
- **The cost of tracing:** the traced cells ran 2-10 % below the untraced ones (Serious Sam 50.3 against 51.3, Quake III 148.8 against 154.1, RtCW 93.0 against 103.0, UT
  59.8 against 65.9, DOOM 3 11.5 against 12.2); `--subtract-hooks` takes the hooks' own time out of the model.
- **The decision this fed:** `../shadowsim/` with `../ringcost/`'s measured costs says **GO** for P1 (RtCW +13.8 %
  predicted with the aliased mirror).
- **The traces** (28 MB) are not in git. They are archived with their md5s
  (`traces/TRACES.md5`) in `~/.retro-fleet/v5-evidence/2026-12-23/fifostat-traces/`, and stay in `traces/` in the
  worktree that ran the step. The derived `*.sim.*` and `*.frames.csv` are committed.

Claims are marked **[V]** (verified by a file, line or measurement named beside it) or **[I]**
(inferred).

**Reviewed 2026-12-22, verdict "fix": nine findings, all nine fixed** - the table at "After the
review" says what each was and what now covers it. The fork gained `a23e3d1`, the DLL is now
`448c4535` (the reviewed `5ed2fc64` is deleted), the step was rewritten around the major finding,
and every test and mutation check below was rerun after the fixes.

## Why

The V5 6000 cannot bus-master. Every command reaches the card as the CPU's write-combined stores
into the command FIFO, at about 230 MB/s.
- The CPU runs only about 940 B (4.1 µs) ahead of the PCI bus (`perf_1221/overlap2`).
- RtCW spends 9.45 ms per body frame and writes about 700 KB of FIFO per frame (`perf_1221/rtmodes`,
  `perf_1219/rtcw`). The triangle-list writer alone takes 2.66 ms of each frame.
- So a long burst of FIFO writes stalls in the stores themselves [I].

Design (b) is a cached shadow FIFO. Glide builds packets in cached memory, and copies them into
the real FIFO no faster than the bus drains it:
- a little at every session start;
- all of what is pending at every sync point and swap.

Before building it we need to know, for each FIFO write, when it started, how long it took and how
many bytes it wrote. This folder holds:
1. the build that records that;
2. a simulator that replays it under today's path and under design (b);
3. the queue step that would collect it on `.124`.

## The build

- **Fork:** `voidsstr/retro3dfx-glide`, branch `retro3dfx-094l-fifostat`, head **`a23e3d1`**, on
  top of `retro3dfx-094i` `2b5366c`. Not pushed. Two commits:
  - `914cb72`: the trace;
  - `a23e3d1`: the review's two fixes in the trace (the swap's read end timed from the swap's
    entry; the window's copy never rewritten once it is whole) and the build string's `v2`.
  - Against `2b5366c`: 11 files change, 1662 lines added and 0 removed [V: `git diff --stat`]. The
    new files are `fifostat.c` (the glue: environment, clock, file) and `h5fifostat.h` (the trace's
    logic and file format, Win32-free).
  - Every added line carries `[retro3dfx FIFOSTAT]`. Deleting the marked lines gives `2b5366c`
    back byte for byte [V: `tests/python/test_h5_glide_fifostat.py`].
- **DLL:** `glide3x_h5_094l_fifostat_c_448c4535.dll`, built from `a23e3d1`.
  - md5 `448c4535b38456336e2d824c806c2c7b`, 1,154,999 B.
  - Build string `retro3dfx-094l-fifostat h5 glide3x c-trisetup v2` [V: in the image, NUL-ended;
    the built-DLL test checks it].
  - It is the C triangle-setup build, like 094i's `877684c2`.
  - Built with `build-stack.sh --h5-only` in `voodoo-cleanroom/build/cand-fifostat/`: rc 0, with 95
    compiler warnings, none of them in the trace code.
  - Two links of one commit differ in three timestamp bytes (the PE header's twice, the export
    directory's once), so the md5 is not reproducible [V: `cmp` of two builds of `a23e3d1`].
  - The x86-asm build of the same commit (`009683b6`, `... asm-trisetup v2`) built too and is
    **not used**. Its triangles go through `xdrawtri.asm`, which is not a session, so its trace
    would miss the triangle writes. The header flag `H5FS_H_CTRISETUP` tells the two apart, and
    `fifostep.py check` refuses the asm build.
- **The DLL check** (`checks/dllcheck_c.txt`), against 094i C `877684c2` [V]:
  - imports identical, all present on XP SP3: 105 names from 6 DLLs, compared name by name from
    `objdump -p` as well as by `voodoo-cleanroom/tools/glide_dll_check.py`;
  - exports identical (392);
  - SSE2-or-later instructions: 0;
  - two `cpuid`, both in `fsgHaveTsc` (`fifostat.c:226,229`, inlined into `__grFifoStatOpen`),
    after CPUID itself is probed through EFLAGS.ID; it runs only when the trace is on;
  - `rdtsc` (094i has none) only in three places [V: `objdump -d`, by function]:
    - in the trace's own functions;
    - in `__grCommandTransportMakeRoom@12` behind `gc == _grFifoStatGC`, which is NULL when the
      trace is off;
    - once in `_grBufferSwap@4`, behind a test of the swap's start time, which is 0 when the
      trace is off.

## The trace: `FX_GLIDE_FIFOSTAT=<file>`

| variable | meaning (default) |
|---|---|
| `FX_GLIDE_FIFOSTAT` | Where the trace is written. Unset or empty means off. |
| `FX_GLIDE_FIFOSTAT_FRAMES` | `<first>,<count>`: the window whose records are kept (100,100). Frames are counted at `grBufferSwap` from the process's first fullscreen `grSstWinOpen`. |
| `FX_GLIDE_FIFOSTAT_MAX` | Record capacity, 16 B each (524288; clamped to 1024..8388608). |
| `FX_GLIDE_FIFOSTAT_MAXFRAMES` | Frame rows, 216 B each (16384; clamped to 16..1048576). |
| `FX_GLIDE_FIFOSTAT_EVCAP` | Top-level events kept per type per frame (256; 65536 at most). |

**What it records.**
- A **session** is one room check (`GR_CHECK_FOR_ROOM` / `GR_SET_EXPECTED_SIZE`) plus the packet
  writes it reserved room for, up to the writer's `GR_CHECK_SIZE`.
- For every session in the window it records the start TSC, the end TSC and the bytes. The bytes
  are the write pointer's advance, counted across FIFO wraps.
- These are recorded with their TSC, timed from entry to return:
  - MakeRoom's polls;
  - the FIFO wraps;
  - the sync points: `grFinish`, `grFlush`, `grSstStatus`, `grSstIsBusy`, `grLfbLock`,
    `grLfbUnlock`, `grLfbReadRegion`, `grLfbWriteRegion` and `grGet(GR_PENDING_BUFFERSWAPS)`;
  - `grBufferSwap`.
- **Every** frame gets a row of totals, even outside the window: sessions, bytes, session cycles,
  FIFO bytes, MakeRoom calls, waits, wait cycles and polls, fences, wraps, and events by type.
- Odd cases are counted, never merged:
  - a session closed by the next room check (`NOEND`);
  - empty room checks;
  - `GR_CHECK_SIZE` with no session open;
  - events nested inside events.
- The definitions are in the fork's `glide3x/h5/glide3/src/h5fifostat.h:12-89`.

**The hot path** keeps the records in buffers allocated once, at the first fullscreen open, with
`malloc`. After that it allocates nothing. It does file I/O ONCE, at the window's end (below) -
not "no I/O", as this README said before the review.

**When the file is written** (`fifostat.c`, "THE FILE"; since `a23e3d1`):
- **Once, when the window's last frame ends**, inside that frame's `grBufferSwap`, after its frame
  row is closed. The copy holds the header, the file table, the rows of every frame so far and the
  window's records. Its end is set (`SetEndOfFile`) and it is flushed (`FlushFileBuffers`). Only
  when both succeed does it count as saved; a failure goes to `fifostat.err` as "MAY BE TORN" or
  "MAY BE INCOMPLETE".
- **Never again once that copy is saved.** `914cb72` rewrote the whole file from offset 0 at every
  traced `grSstWinClose` and at `DLL_PROCESS_DETACH`. A rewrite cut short (the game killed while
  it wrote) left a header naming a longer file than existed, and the complete window copy was gone
  (review finding 8).
- **At a traced `grSstWinClose` or at `DLL_PROCESS_DETACH`, only while no window copy is saved**
  (the game left before its window ended, or the window's write failed): the whole file, with the
  frame the trace ended in as a partial row.
- **What that costs:** the rows of the frames after the window are not in the file, and neither is
  the row of the frame the write happened in (`M_WRITE`). fifosim only models the window's frames,
  so the model loses nothing.

**The write is in the traced cell's time [I].** It happens inside a `grBufferSwap` of the run,
after the window's last frame has ended, so no frame of the window holds it, and the trace cannot
time it (that frame's row is not in the file). The benchmark's time for the traced cell (`*_fs`)
includes one write of the trace and its flush: up to 16 MB of records at `FX_GLIDE_FIFOSTAT_MAX=
1048576`, plus 216 B per frame row. `fifostep.py check` prints each trace's size beside that
warning. So `*_fs` against `*_t` bounds the hooks' cost from above; it does not measure it.

`grSstWinClose` pauses the trace. A later fullscreen open resumes it, and the frame count carries on.

**Failures** go to `fifostat.err` in the game's current folder (else `%TEMP%`) and to the debugger
output. The failures are: a debug build, no TSC, a file that cannot be created, a buffer that
cannot be allocated, or a malformed variable (that one falls back to its default).

**The file format** is little-endian; it is documented field by field in `h5fifostat.h:58-89` and
pinned as `tests/native/h5fifostat_pin.h`.
- **The header** (256 B) holds:
  - `"H5FIFOST"`, the format version, the sizes, the window, the counts and the flags;
  - the TSC rate;
  - the measured cost of one session's hooks;
  - chips, mode, bpp, AA samples, the fence limit and the pid;
  - the **build string** (`retro3dfx-094l-fifostat h5 glide3x c-trisetup v2`; `asm-trisetup` for
    the asm build; `v1` was `914cb72`) and the exe's name.
- **The file table** follows: the source file of each room-check site.
- **The frame rows** follow: 216 B each.
- **The records** come last: 16 B each, `t, dur, a, info`.

### What it costs when it is off [V]

`checks/offcost.py` disassembles 094i's C build and this one and compares every function
(`checks/offcost_c.txt`).
- On the packet path the only addition is one `mov ON; test; je` per session, at its
  `GR_CHECK_SIZE`. The branch is hinted not-taken.
- The session-start hook sits inside `GR_CHECK_FOR_FENCE`'s branch, which runs once per 64K
  written dwords. When the trace is on, it sets the fence limit to `INT_MIN`, so that branch then
  runs on every room check.
- `__grDrawTriangleList@16` grows from 216 to 238 instructions and gains two tests of ON.
- `_grDrawTriangle@12` and `_grCullMode@4` are unchanged: 33 instructions, no test.
- The flag `_grFifoStatOn` is written only by `__grFifoStatOpen` and `_fsgPause`.
- 95 functions change; 475 tests of ON sit in shared functions and 4 in the trace's own. Five
  changed functions have no test and no reference to the MakeRoom counter: layout or register
  changes, one of them (`___mingw_fprintf`) only alignment padding after its last instruction.

`checks/session_walk.py` walks the 26 preprocessed h5 translation units lexically and counts:
- 234 session starts and 227 explicit ends;
- 4 starts while a session is open (recorded `NOEND`);
- 2 sessions closed by `GR_END`;
- 1 session open at its function's end: `grCheckForRoom`, whose caller writes.

The walk ran over `914cb72`'s source. It still holds for `a23e3d1`: none of the 56 lines that
commit changes holds a token the walk follows (`_grFifoStatStart(`, `_grFifoStatEnd(`,
`_fsApiEnd(`, `GR_END`, `GR_CHECK_SIZE`, `GR_SET_EXPECTED_SIZE`, `GR_CHECK_FOR_FENCE`, `GR_BEGIN`)
[V: `git diff 914cb72 a23e3d1`, 0 such lines].

### What it costs when it is on: unknown [I]

The header carries the hook cost measured at the open (`hook_cycles`, per session).
- `fifosim.py --subtract-hooks` takes `hook_cycles` times the sessions out of the **frame times**
  only. Both models still run on the traced timeline, the hooks' time between sessions included,
  so their stalls are the traced run's (the hooks lengthen the gaps the bus drains in) [I]. The
  README said before the review that it took the cost "out of the measured gaps"; it never did.
- Each title's traced cell (`*_fs`) against its untraced twin (`*_t`) gives an upper bound on the
  real cost on `.124`, once the step runs: it also holds the one write of the trace (above) and the
  order effect (the twin runs second).

## The simulator: `fifosim.py`

```
fifosim.py TRACE.bin [--bus-mbps 230] [--lead 940] [--slice 1024[,4096,...]] [--copy-mbps 2000]
                     [--trickle-cycles N] [--tol 0.25] [--frame-tol 0.5] [--fit] [--subtract-hooks]
                     [--csv FRAMES.csv] [--json SUMMARY.json] [--quiet]
```

**The reader** refuses a torn, short or foreign file, and a header whose frames seen are not its
rows plus its lost frames. Row i is frame i, except a partial last row after a full frame table:
that one is frame `frames_seen - 1` (review finding 9; before, it was numbered by its index).
The trace must be exactly `retro3dfx-094l-fifostat h5 glide3x c-trisetup v2` (`fifosim.BUILD_C`):
`v1` timed the swap's reads from another point (finding 7).

**TODAY: the write-combined path, as a self-check.**
- A session's intrinsic cost is `I(B) = a + c*B`. It is fitted only on sessions that cannot have
  stalled: the bus was idle when they started, and they wrote at most L bytes.
- **A session's measured stall is `dur - I(B) - delta`, signed.** `delta` is the clean sessions'
  mean residual. Timing noise then sums to about zero. Before the review it was
  `max(0, dur - I(B))`, which kept the positive half of every session's noise: on a stall-free
  synthetic trace with ±150 cycles of zero-mean noise that read as a 1.6 % stall and a FAIL
  (finding 3). That trace now reads NOTHING TO CHECK [V: `test_timing_noise_alone_is_not_a_stall`].
- A bus at R bytes/s carries each session's bytes. The CPU may be at most L bytes ahead of it.
- A read of the card clamps the modelled bus, because a PCI read waits for the posted writes [I].
  The reads are MakeRoom's polls, the status reads, an idle LFB lock and the swap's pending
  reads. The swap's reads end at its record's `t + a`: the `v2` build times `a` from the swap's
  entry, its `t`, to the return of the throttle's last read (`_grBufferNumPending` always reads
  the card). `v1` timed it from the throttle loop's start, so the clamp fell early (finding 6).
- The model must reproduce the stall the trace **measured**, in total and frame by frame:
  - `|sum(model) - sum(measured)| <= tol * sum(measured)` (`--tol`, 0.25);
  - `sum over frames |model - measured| <= frame_tol * sum(measured)` (`--frame-tol`, default
    `2 * tol`).
  If either fails, the verdict is FAIL (the report names which) and design (b)'s numbers are
  marked UNVERIFIED. A model that put the stall in the wrong frames passed the total alone
  (finding 2). The per-frame correlation r is reported and not judged, because frames that are
  alike make it noise [V: `test_the_stall_in_the_wrong_frames_fails_even_when_the_total_matches`].
- `--fit` searches the bus rate and lead that fit best: 19 rates × 12 leads. It is slow on a big
  trace.

**DESIGN (b): a cached shadow FIFO.**
- Packets are built in cached memory, so a session costs `I(B) + delta`: the stall removed is
  today's measured one, signed as above.
- At every session start, `min(slice, pending, L - Q)` bytes go into the real FIFO. Q is the bus
  backlog, which drains at R. That copy never stalls.
- At every sync point and swap, everything pending is copied, and the copy stalls when it does not
  fit.
- Copies cost bytes divided by the copy rate, and every session start pays a fixed bookkeeping
  cost.
- It reports the predicted stall and the frame time per frame, and the change against today, for
  each slice size.
- It does **not** model two things [I]:
  - MakeRoom's waits stay as measured: they wait for the card's FIFO, not the bus;
  - the GPU's own finish after the last byte is taken as today's.

**Exit codes:** 0 the trace was read and modelled; 1 the self-check FAILED; 2 the trace is
unreadable, or no frame could be modelled.

A frame that cannot be modelled is refused with its reason, never averaged in. The reasons are:
- a full buffer;
- the event cap;
- the frame the file was written in;
- a mode set;
- the trace's end.

## The step: `run_fifostat.sh`

It runs on one clean cfg 5 boot of `.124` (4 chips, no AA). There are five rounds, one per title.
Only the first reboots; the others use `--no-reboot`.
- Each round runs a warm-up, then the traced cell, then its untraced twin.
- The fifostat DLL sits beside the game through `V56K_CLEANROOM_GLIDE`, the '+ours' staging.
- The trace variables reach the game through the bench's `--env`.

| round | cell | mode | window | why there [I] |
|---|---|---|---|---|
| `round_rt` | `rtcw:allours` | 1024x768x16 | 150+100 | The demo's 421 frames start at frame 75-98 of the ICD's count (`perf_1221/rtmodes`); 150-249 is inside the body. |
| `round_tse` | `serioussam2:opengl-speed+ours` | 1024x768x32 | 2000+100 | 8252 frames in 166 s in the 094i gate. |
| `round_q3` | `quake3:allours`, `r_ext_compressed_textures=0` | 1024x768x16 | 500+100 | 1260 frames in 8.2 s in the 094i gate. |
| `round_ut` | `ut99:glide+ours`, plus `FX_G2ON3_GLIDE3` = the staged file and `FX_G2ON3_LOG` | 1024x768x16 | 1000+100 | 2937 frames in 45 s. g2on3 never loads a game-local Glide by itself (`perf_1221/ue1prof2`). |
| `round_d3` | `doom3:allours`, `--max-run 1800`, `image_useNormalCompression=1` | 640x480x32 | 500+12 | 2148 frames at 12.1 fps; 12 frames keep the trace small on a 255 MB box. |

Every traced cell also sets:
- `FX_GLIDE_FIFOSTAT=C:\RETRO_AGENT\cr\fifostat_<cell>.bin`;
- `FX_GLIDE_FIFOSTAT_MAX=1048576` (16 MB, touched only as records are written [I: `malloc`]);
- `FX_GLIDE_FIFOSTAT_EVCAP=8192`.

**What the script does** (`fifostep.py` does the box chores):
1. **Before.**
   - Checks the md5 of the fifostat DLL and both ICDs.
   - Works out the box's state with `box_state.py`. There are two known states:
     - **0100**: system32 094g `d2c099dc` + ICD 0.1.100 `aa5b20e2`;
     - **0104**: 094i `877684c2` + ICD 0.1.104 `c8a1f86d`, after `deploy0104`.
     Each lane stages the box's own ICD. Any other state is not run.
   - Runs `local_glides.py`: a game-local Glide already there means not run.
   - Takes a 150-minute deployhold and sets an EXIT trap.
   - `fifostep.py clear`: deletes the box's old copies of this step's files and any `fifostat.err`,
     and lists the folders to prove them gone.
2. **The rounds.** Each runs through `v56k_aa_round.py`. A failed round stops the rounds after it,
   because its failed cell may have wedged the board.
3. **After.** The same steps run from the EXIT trap if the script ends early (killed, a failed
   clear, a stopped round) - but only once the running step has ended (next section).
   - `fifostep.py close` waits up to 60 s for a game of the cells that is still running, then asks
     it to close with WM_CLOSE (`taskkill /im` without `/f`) and waits 120 s more. It never forces
     one: a Glide process killed outright never unmaps the board. A round stopped mid-cell leaves
     its game up, because v56k_bench closes a game only when its cell ends normally.
   - `fifostep.py fetch` fetches the traces, the g2on3 logs and any `fifostat.err`. It deletes each
     from the box only when its copy is the listed size, then lists the folder again.
   - `fifostep.py unstage 448c4535` removes a staged DLL left beside a game. A game still running
     is waited for, never stopped.
   - `restore_icd.py --local` puts the ICD back.
   - `local_glides.py` and `box_state.py` read the box back, and the hold is released.
4. **Host only.**
   - `fifostep.py check` checks each header:
     - the build string, the exe, the window;
     - the window ended;
     - the C build;
     - the mode, 4 chips, no AA.
   - `fifostep.py loads` checks that each bench log names the staged `448c4535`, and for UT that
     g2on3's log names it too.
   - `fifostep.py sim` runs fifosim on every trace, without `--fit`.
   - The script exits non-zero when anything failed, and its `RESULT` line says what.

**Stopping the step** (rewritten after the review; the reviewed script is
`checks/run_fifostat.pre-review.txt`). The review's major finding: the EXIT trap fetched,
unstaged, restored the ICD and released the deployhold while the round it had interrupted was
still driving the box, because the round ran in the foreground and nothing stopped it.
`checks/flow_test_pre_review.txt` reproduces that against the reviewed script ("ROUND OUTLIVED THE
STEP", 4 times; it is the flow test as it stood then, with 15 scenarios, before the signal set was
widened), and a second fault with it: a SIGTERM during the put-back skipped the ICD restore and the
step still printed a success. Now:
- **Every step that talks to the box runs in its own session** (`run_step`: `setsid env
  --default-signal=INT ... &`, then waited for). A Ctrl-C to the queue's process group never
  reaches it, and SIGINT is at its default in it (an asynchronous child of a non-interactive bash
  starts with SIGINT ignored, and Python would then never install its handler).
- **A signal to the script stops the running step first**, the way it ends cleanly: SIGINT to its
  process group, which `v56k_aa_round` and `v56k_bench` take as a cancel and run their `finally`
  blocks (the agent checked, the ring saved); after 180 s a second SIGINT, after 60 s more SIGTERM,
  after 20 s more nothing. Trapped: INT, TERM, HUP, QUIT, USR1, USR2, ALRM, PIPE, XCPU, XFSZ,
  VTALRM, PROF - every signal a person or another process is likely to send.
- **A step still running after all that is left alone**, and so is the box: nothing is fetched,
  unstaged or restored, and the deployhold is not released (it expires by itself). The step says
  so loudly and exits non-zero.
- **Only then is the box put back** (`close`, `fetch`, `unstage`, `restore_icd`, then the state read
  back and the hold released). From that point each of those signals is reported and ignored, PIPE
  and XFSZ silently (below). The step is marked clean only after its put-back, so anything that
  still ends it there makes the EXIT trap put the box back itself, from the start.
- **What still ends the put-back:** SIGKILL, and a fault signal (ILL, TRAP, ABRT, FPE, BUS, SEGV,
  SYS) sent by hand. They are not trapped, because a trapped fault in bash itself would fault again
  forever. One during the end path's put-back makes bash run the EXIT trap, which puts the box back
  from the start; one while the EXIT trap is putting the box back ends bash outright (bash does not
  run an EXIT trap that is already running) [V for SIGXCPU, which bash handles the same way:
  `checks/bash_signals.txt`; I for the fault signals themselves, never sent - one would leave a
  crash report. The flow test cuts the put-back with an unbound variable instead].
- The two windows a signal could slip through - after a step has started and before the script
  knows its pid, and before the step has made itself a session leader - are closed by `$!` and by
  waiting for the group to exist [V: the flow test's `race_start` scenario].
- Run it with stdout to a file (the queue does: `bash run_fifostat.sh > log 2>&1`). If the log's
  reader goes away (run by hand through `tee`, say) the step stops at its next write, as at
  SIGTERM, and puts the box back; what it prints from then on is lost [V: `log_reader_gone`, a real
  pipe].

**Found by the mutation check, after the review.** The mutant "CLEANED set before the put-back"
survived the first post-review run (`checks/mut_flow.txt` then: 33 of 34). No scenario ended the
step inside its put-back except by a signal it quiets there. A scenario that did, with one SIGXFSZ
(not trapped then), showed more than the mutant: bash ran the EXIT trap, started the put-back again,
and a second SIGXFSZ during that ended bash at once - "File size limit exceeded (core dumped)",
rc 153, the ICD not restored and the hold not released. Bash (5.3.9 here) ends the shell outright
when a second terminating signal arrives while it is still handling the first; the note on the
USR1/USR2/ALRM traps (perf_1222/icd0106q) had met the same rule. PROF was worse: bash does not
handle it, so it ends bash at once with no EXIT trap [V: `checks/bash_signals.txt`, rc 155, nothing
printed]. QUIT does the opposite: bash ignores an untrapped SIGQUIT, so one sent to the step did
nothing [V: `checks/bash_signals.txt`, the script ran to its end, rc 0; the "SIGQUIT not trapped"
mutant's `tse_quit` ran on to rc 1]. The second-signal rule is measured there too: a second SIGXCPU
inside the EXIT trap the first ran, or one SIGXCPU inside an EXIT trap a normal exit ran, ends bash
before the trap's next line (rc 152); trapped as an echo, the same SIGXCPU is reported and the trap
runs to its end - which is what `quiet_signals` relies on.
(The first draft of this note said QUIT ended bash at once, as PROF does. The mutant's rc said
otherwise, and a direct measurement settled it.) Hence the wider trapped set above. PIPE and XFSZ
are ignored outright during the put-back, not reported: a message about either can raise it again.
With PIPE reported or still stopping the step there, the dead-reader scenario ended in SIGSEGV
(rc 139) [V: `checks/mut_flow.txt`, the two PIPE/XFSZ mutants] - most likely each message raising a
new SIGPIPE, run as a nested trap, until bash's stack overflowed [I].

**Outputs:**
- `traces/`: the traces, the logs, and `<cell>.sim.txt|.sim.json|.frames.csv`;
- `round_<t>/` and `round_<t>.log`;
- `files.txt`, `box_state_*.txt`, `local_glides_*.txt`, `clear_before.txt` (with `prev/`: an old
  `fifostat.err` it found), `cleanup_after.txt`;
- `check.txt`, `loads.txt`, `sim.txt`;
- the queue's `run_fifostat.log`.

An earlier run's outputs are moved to `prev_<time>/`, never overwritten.

**Afterwards, by hand:**
```
python3 fifostep.py sim cells_*.json traces --fit
```
This fits the bus rate and lead to each trace.

**Time:** about an hour on the box [I, from the 094i gate's run lengths plus loads].

**Dry run** (`checks/dryrun.log`) [V]:
- `DRY_RUN=1 DRY_STATE=0100|0104 bash run_fifostat.sh` talks to nothing.
- Each round's plan goes through `v56k_aa_round.py --dry-run` under the guard
  (`perf_1221/glide094j_copyplan/checks/guard.py`: no socket, no child process).
- Each cell's launch batch is rebuilt offline by `fifostep.py bat`, with v56k_bench's own
  `launch_bat`. The dry run checks that:
  - each traced cell's batch sets the four trace variables;
  - no untraced cell's batch sets any;
  - every UT cell's batch points g2on3 at the staged Glide.
  The `set` lines come before the game's exe in all five lanes; that was checked by reading the
  batches, not by the dry run.
- `fifostep.py selftest` runs.
- Both states: exit 0, `DRY RESULT: every step planned`, 5 × "plan ok - 3 bench runs = 3 cells".
- `bash -n`: ok.
- Nothing is written into this folder.

**The real path's control flow** (`checks/flow_test.sh`, `checks/flow_test.txt`) [V]:
- `python3` is replaced by a stub that only logs, so nothing can reach the box. The stub's round
  **outlives** a signal to the step: it keeps "driving the box" until the step itself stops it
  (SIGINT; `STUB_DEAF=1` only SIGTERM; `STUB_DEAF=2` nothing). A round still running when the step
  has ended fails the scenario ("ROUND OUTLIVED THE STEP").
- 24 scenarios take the expected path, 111 checks of order, ICD, signals and exit code:
  - all ok in state 0100, and in state 0104;
  - an unknown state (no hold, no round);
  - a failed Q3 round (later rounds skipped, the rest fetched, the box put back);
  - TSE killed mid-round (SIGTERM to the step): the round is stopped with SIGINT and has ended
    before `close`, `fetch` of rt+tse, `unstage`, `restore`, the state read and one release;
  - a Ctrl-C to the step's whole process group (`tse_group_int`), and SIGUSR1 (`tse_usr1`);
  - a round that ignores SIGINT (`tse_deaf`: SIGTERM ends it) and one that ignores everything
    (`tse_stuck`: the box is left alone, the hold held, exit non-zero);
  - a signal that lands before the script knows the new step's pid, with a slow `setsid`
    (`race_start`);
  - two SIGTERMs during the put-back (`term_during_putback`): ignored, the put-back completes;
  - a failed clear, and a SIGTERM in the trap after it;
  - a failed fetch and a failed close (the cleanup still runs, exit 1);
  - QUIT, PIPE, XCPU, XFSZ, VTALRM and PROF each during a round (`tse_quit`, `tse_pipe`, `tse_XCPU`,
    ...): the step stops as at SIGTERM, with that signal's exit code;
  - the log's reader going away during a round (`log_reader_gone`: the step's stdout and stderr are
    a real pipe whose reader exits after 0.7 s): stopped at the next write, the box put back;
  - all six of those during the put-back (`putback_more_signals`): four reported, PIPE and XFSZ
    silent, the put-back completes, exit 0;
  - the put-back cut short after `unstage` by an unbound variable under `set -u`, in a test-only copy
    of the step (`putback_cut_short`): the EXIT trap closes, fetches, unstages and restores again,
    releases once, exit 1.

### Arming (coordinator)

Add this line to `perf_1221/QUEUE.txt`. The queue reads paths relative to `perf_1221`:

```
../perf_1222/glide094l_fifostat ../perf_1222/glide094l_fifostat/run_fifostat.sh
```

Then, after review, create `READY` in this folder. The step works on either box state, so it may
run before or after `deploy0104`. The queue writes its log to `run_fifostat.log` here.

## After the review (2026-12-22)

The review's verdict was "fix", with nine findings. All nine were right; none is disputed here.

| # | finding | what changed | what covers it |
|---|---|---|---|
| 1 | MAJOR: the EXIT trap put the box back while the round it interrupted still ran (the round ran in the foreground and nothing stopped it) | `run_fifostat.sh` rewritten: every box step in its own session, stopped (SIGINT, SIGINT, SIGTERM) before the box is put back, a game left up closed with WM_CLOSE (`fifostep.py close`), signals ignored during the put-back, a step that will not stop leaves the box alone | `checks/flow_test.sh`, 24 scenarios (17 new); `checks/flow_test_pre_review.txt` shows the reviewed script failing them; `checks/mut_flow.txt`; `close` in the selftest and `checks/mut_step.txt`. The mutation check then found the put-back could still be cut by a second untrapped signal: the trapped set was widened ("Found by the mutation check") |
| 2 | the self-check judged only the total; a stall in the wrong frames passed | a per-frame error bound beside the total one (`--frame-tol`, default `2 * tol`); r is reported, not judged | `test_the_stall_in_the_wrong_frames_fails_even_when_the_total_matches`; 5 mutants in `checks/mut_sim.txt` |
| 3 | `max(0, d - I)` read timing noise as a stall | the measured stall is signed and the clean sessions' mean residual comes off it, in today's model and in (b)'s removed stall | `test_timing_noise_alone_is_not_a_stall` (the review's ±150-cycle case and a skewed one); 7 mutants |
| 4 | the window's write is inside `grBufferSwap`, so "no I/O" was wrong and the traced cell's time holds it | the README says where the write is and what it confounds; `fifostep.py check` prints each trace's size beside that warning | 2 selftest cases; 2 mutants in `checks/mut_step.txt` |
| 5 | `--subtract-hooks` was described as taking the hooks out of the gaps; it only changes the frame times | the README, the option's help and the report line say what it does | `test_the_command_line` reads the report line; 1 mutant |
| 6 | the swap's read end was timed from the throttle loop's start but replayed from the swap's entry | fork `a23e3d1`: `a` is timed from the swap's entry (the record's `t`) to the end of the throttle's last read | `test_the_swap_ends_the_frame_after_its_packet_and_its_read_end_is_timed_from_its_entry`; 4 mutants in `checks/mut_fork.txt` (the reviewed `fsP0` among them) |
| 7 | fifostep's synthetic trace said "C v1" where the build writes "c-trisetup v1", and the check accepted any 094l build | the build string is `... c-trisetup v2`; `fifosim.BUILD_C` names it, and fifosim, `fifostep.py check` and the synthetic trace require exactly it | the source test compares the fork's macro with `BUILD_C`; the built-DLL test finds it in the image; mutants in all three checks |
| 8 | the close and detach rewrites from offset 0 could tear the complete window copy | fork `a23e3d1`: the window's copy counts as saved once its end is set and it is flushed, and a saved copy is never rewritten; a failed end or flush is reported | `test_the_window_copy_is_never_rewritten_once_it_is_whole`; 7 mutants |
| 9 | rows were numbered by their index even after a full frame table | a partial last row is frame `frames_seen - 1`; a header whose counts disagree is refused | `test_a_partial_row_after_a_full_frame_table_is_numbered_from_the_header`; 2 mutants |

**Found while fixing them:** the built-DLL test's import comparison parsed **no** imports at all.
Its regex wanted a number where `objdump -p` prints `<none>`, so it compared two empty sets and
could never fail. It now parses all 105, requires at least 100 from 6 DLLs, and fails on a DLL that
imports one name 094i does not [V: `checks/mut_fork.txt`, "a DLL importing a name 094i does not"].

## Tests and mutation checks

| what | where | result |
|---|---|---|
| the trace's logic, compiled from the pinned header on the host | `tests/native/test_h5_fifostat.c` | 15/15 |
| the fork source: hook placement, marked lines, off path, build string, the swap's read end, the window copy never rewritten; the built DLL's imports (name by name), build string and off-path cost | `tests/python/test_h5_glide_fifostat.py` | 14 passed |
| the reader and both models on synthetic traces, plus a file the true C code wrote (`tests/native/harness/h5_fifostat_writer.c`) | `tests/python/test_fifosim.py` | 27 passed |
| the step: selftest, cells, refusals, dry run in both states, flow, never arms | `tests/python/test_fifostep.py` | 11 passed |
| fifostep's chores against a simulated box (refused, lying and short DELETEs/downloads, a running game, a game that will not close, an unreadable PROCLIST) and synthetic traces | `fifostep.py selftest` | 56 cases |
| mutants of the trace header vs `test_h5_fifostat.c` | `checks/mut_native.txt` | 26/26 killed |
| mutants of the fork source and the built DLL vs `test_h5_glide_fifostat.py` | `checks/mut_fork.txt` | 43/43 killed |
| mutants of `fifosim.py` vs `test_fifosim.py` | `checks/mut_sim.txt` | 47/47 killed (one by an exception in the test) |
| mutants of `fifostep.py` vs its selftest | `checks/mut_step.txt` | 43/43 killed |
| mutants of `run_fifostat.sh` vs the flow test | `checks/mut_flow.txt` | 43/43 killed (unmutated: rc 0, 24 scenarios), 34 min |
| mutants of `fifostep.py`, the cells and the script vs `test_fifostep.py` (three added after the review: a selftest case dropped below the floor of 56, the round run in the foreground, the games not closed before the fetch) | `checks/mut_steptest.txt` | 15/15 killed (unmutated: 11 passed) |

After both mutation runs, comments in `run_fifostat.sh` were corrected:
- the fault-signal sentence (now as under "Stopping the step");
- "a fault in the put-back" in the flow test's description, which is an unbound variable, not a
  fault signal;
- "untrapped, QUIT ... ends bash outright", twice: bash ignores an untrapped QUIT
  (`checks/bash_signals.txt`).

The flow test's label for `tse_quit` said the same and was corrected too (a label: the check is
unchanged). Comments and that label only: no non-comment line of the step changed, `bash -n`
passes on both files, every one of the 43 + 7 mutant patterns still matches the step exactly once,
and the flow test (`checks/flow_test.txt`), the dry runs (`checks/dryrun.log`) and
`test_fifostep.py` were rerun on the final files [V].

The whole h5 set stays green.
- Native `tests/native/test_h5_*.c`: 10 files, 155/155.
- `python3 -m pytest tests/python/test_h5*.py tests/python/test_glide*.py tests/python/test_fifosim.py
  tests/python/test_fifostep.py -p no:cacheprovider`: 662 passed and 76 skipped (after the review;
  the shared tree also holds other tracks' new h5 tests). None of the skips is in this folder's
  three Python files, which alone give 52 passed (14 + 27 + 11).

**What the tests cannot catch:**
- the real cost of the hooks on a P6-class CPU's write-combining, and of the one write of the
  trace inside the traced cell;
- whether the agent's `taskkill` without `/f` reaches each game's window as WM_CLOSE, and how long
  each game takes to close;
- whether `v56k_aa_round` and `v56k_bench` really end within the step's waits after a SIGINT
  (the flow test's round is a stub);
- the put-back cut by a fault signal (ILL, ABRT, SEGV, ...): the flow test cuts it with an unbound
  variable instead, which bash handles through the same EXIT trap but which is not a signal;
- whether a game's own timing changes with the trace on;
- whether the box's agent, DIRLIST and DELETE behave as the simulated box does;
- whether the windows fall where the frame counts of other runs suggest.

## Unproven

- Nothing has run on `.124`. The DLL has never loaded on hardware, and no trace exists yet.
- The trace's cost when on. Each title's `*_fs` / `*_t` pair bounds it from above; the pair also
  holds the one write of the trace, which nothing times [I].
- The clean sessions' mean residual (`delta`) is taken as every session's mean noise. If a stalled
  session's timing noise differs from a clean one's, the measured stall is off by the difference
  per session [I].
- The per-frame tolerance (`2 * tol`) is a judgement, not a measurement [I].
- Model (b) assumes that MakeRoom's waits stay as measured and that the GPU finishes as it does
  today [I].
- The session walk is lexical, over preprocessed source. A writer reached in a way the walk cannot
  see would be a session the trace mis-brackets. The trace's `idle_ends`, `empty` and `noend`
  counts would show it [I].
- The windows' placement is inferred from other runs' frame counts. For RtCW it also assumes the
  ICD swaps once per Glide swap.
- DOOM 3 on a 255 MB box with 16+ MB more allocated. Only touched pages cost memory [I].
- If the game's current folder cannot be written, `fifostat.err` goes to `%TEMP%`, which
  `fifostep.py` does not search. The traced folders are the game folders, which are writable [I].
- The untraced twin runs after the traced cell, so the pair carries an order effect.

## Files

| file | what |
|---|---|
| `glide3x_h5_094l_fifostat_c_448c4535.dll` | the measurement build (C triangle setup), fork `a23e3d1` |
| `fifosim.py` | the reader and the two models |
| `fifostep.py` | the step's chores: `files`, `bat`, `clear`, `close`, `fetch`, `check`, `loads`, `sim`, `unstage`, `selftest` |
| `run_fifostat.sh` | the queue step (not armed) |
| `cells_{rt,tse,q3,ut,d3}.json` | the cells, one file per round |
| `checks/dllcheck_c.txt` | imports, exports, SSE2, against 094i C |
| `checks/offcost.py`, `checks/offcost_c.txt` | the off-path cost, by disassembly |
| `checks/session_walk.py`, `checks/session_walk.txt` | the lexical session walk |
| `checks/bash_signals.sh`, `checks/bash_signals.txt` | what this host's bash (5.3.9) does with an untrapped QUIT, PROF, XCPU and TERM under an EXIT trap, and with a signal inside that trap (after the review) |
| `checks/mut_*.py`, `checks/mut_*.txt` | the mutation checks |
| `checks/flow_test.sh`, `checks/flow_test.txt` | the real path's control flow over a stub (24 scenarios, a real dead pipe and a cut put-back among them) |
| `checks/run_fifostat.pre-review.txt`, `checks/flow_test_pre_review.txt` | the reviewed step, and the flow test run against it (the major finding reproduced) |
| `checks/dryrun.log` | `bash -n` and both dry runs |
