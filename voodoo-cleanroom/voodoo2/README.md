# The Voodoo 2 lane — our Glide 2 and Glide 3 for a plain Pentium

Open-source Glide 2.x and Glide 3.x for the Voodoo 2 ("cvg"), from 3dfx's 1999
GPL release, via `sezero/glide` → fork **`voidsstr/retro3dfx-glide`**:
branch **`voodoo2`** (Glide 2) and branch **`voodoo2-g3`** (Glide 2 and Glide 3,
our own splash in both). **`voodoo2-g3-iter`** sits on `voodoo2-g3` and sends the
vertex colour unpacked; its `e2706dd` is what Quake II runs on `.243` since
2026-12-23. It is built for the fleet's Voodoo 2 box, **`.243`**: a
Compaq Deskpro 2000, Pentium P54C 166 (family 5: **no MMX, no CMOV, no FCOMI,
no SSE, no MTRRs**), Windows 98 SE, Voodoo 2 12 MB. It is also a debugging
codebase for the Voodoo 2: every init step can be traced to a file
(`FX_V2_TRACE`), any frame can be captured (`FX_V2_SHOT`), and in the Win98
build VM the emulated chip's command FIFO can be read at the moment it stops
(`tools/vmsup.py`).

Which game reaches which Glide on `.243`:

| path | DLL | game |
|---|---|---|
| Glide 2 directly | `glide2x.dll` | Glide titles (Hexen II, Unreal…) |
| 3dfx's MiniGL (`3dfxgl.dll`) | `glide2x.dll` | Quake II, SiN, GLQuake (`gl_driver 3dfxgl`), Half-Life (`-gldrv 3dfxgl.dll`) |
| 3dfx's OpenGL ICD (`3dfxvgl.dll`) | `glide3x.dll` | Quake II with `gl_driver 3dfxvgl`, any OpenGL title |

## Build

    git -C voodoo-cleanroom/build/retro3dfx-glide fetch origin   # or clone the fork
    git -C voodoo-cleanroom/build/retro3dfx-glide worktree add ../retro3dfx-glide-v2 voodoo2-g3-iter
    bash voodoo-cleanroom/voodoo2/build-v2.sh

`voodoo2-g3-iter` (`e2706dd`) is the deployed build's source and the tests' pin
(`V2_PIN` in `tests/python/fork_source_support.py`). `voodoo2-g3` is one step
behind it (`eb967c4`, packed colour).

`out/` (gitignored) gets:

| file | what |
|---|---|
| `glide2x_v2.dll` | Glide 2, 3dfx's x86 asm triangle setup (`USE_X86=1`) — the one to deploy |
| `glide2x_v2_c.dll` | Glide 2, C triangle setup — the A/B control |
| `glide2x_v2_tc.dll`, `_tcn`, `_tcs` | Glide 2 asm with the vertex continuation (`V2_TRICONT=1`, `3`, `2`; below) — candidates, not deployed |
| `glide3x_v2.dll` | Glide 3 (`USE_X86=1`, `FXGASM_CROSS=1`) |
| `*.full` | the same DLLs with symbols |
| `BUILD.txt` | commit, flags, md5s, the audits |

The script **fails the build**:
- if a DLL holds an instruction a P54C lacks outside the guarded CPU probes
  (`audit()`);
- if a DLL holds any of four 32-byte windows of 3dfx's splash or plug-banner
  art (`art-signatures.txt`). The check can fail: our old `glide2x_v2.dll`
  holds all four, 3dfx's own DLLs none.

It exports `_grFoo@N` aliases, because 3dfx's MiniGL (`3dfxgl.dll`, MSVC)
imports those names. `strip` runs with `SOURCE_DATE_EPOCH=0`, so two builds of
one tree have the same md5s. `V2_OUT=<dir>` builds somewhere else than `out/`
(for a build while a test is using `out/`); `G3_OPT` overrides Glide 3's
`-O2 -ffast-math`.

Why not `build-stack.sh`: it targets Pentium III (`-march=pentium3
-mfpmath=sse`) and runs `fxgasm` on the 64-bit host. Both are fatal here.

## What it took to run

Glide 2 (fork `voodoo2`, `38d0bfc`, `83ca6d9`); Glide 3 carries every one of
these too (`voodoo2-g3`, `efd5787`):

| fix | symptom without it |
|---|---|
| MMIO `GET`/`SET` are `volatile`; gcc `P6FENCE` is `asm volatile` + `"memory"` | **every `grSstQueryBoards` hung forever.** gcc -O2 read the status register once, before `sst1InitIdleFBINoNOP`'s loop, and spun on the copy. 3dfx's MSVC never moved memory accesses across `_asm`. |
| every chip wait bounded (G3): ~4M status reads (seconds), then give up and trace; later waits use a short limit until the next init, or until the chip's FIFO read pointer moves again | a chip that never reports idle hangs the game, silently |
| `sst1InitCaching` skips MTRRs unless CPUID.1:EDX bit 12 | MSR access on a P5 (3dfx's own `family >= 6` guard is commented out) |
| `FXGASM_CROSS=1`: offsets from the **target** compiler (`fxgasm_cross.sh`) | 64-bit host `fxgasm`: `reg_ptr` 0x08 (not 0x04), fog table 0x80 (not 0x40) |
| `init/p5math.c`: x87-only `pow()`; stdio from msvcrt | libmingwex `pow`/`__mingw_sformat` carry CMOV/FCOMI: #UD on the first `grSstWinOpen` |
| video filter threshold **0x180c18** (3dfx's own alternative) | see image quality below |

Added on `voodoo2-g3` (2026-12-19):

| change | why |
|---|---|
| **our own splash**, compiled into both Glides; no splash-plugin `LoadLibrary`; 3dfx's `splshdat.c` and `banner.inc` deleted; `GLIDE_PLUG` off | no 3dfx artwork in our binaries (`art-signatures.txt` proves it) |
| **Glide 3: alpha-only packed colour also sets `SST_SETUP_RGB`** (`_grRebuildDataList`) | Quake II through `3dfxvgl` stopped 86Box at its first triangle — see "The command FIFO desync" below |
| the FIFO wait (`_FifoMakeRoom`) and the swap wait count only polls where the chip's FIFO read pointer did not move; a moving reader clears a declared wedge | a FIFO that drains slowly, behind a big texture upload, is busy, not hung. Counting every poll would give up on it and write over packets the chip had not read |
| `FX_V2_SHOT` frame capture | see Debugging |
| **Glide 3: COMMAND_TRANSPORT** (`grCommandTransportInfoExt2` / `MakeRoomExt2`, the struct's first eleven fields in 3dfx's published order) | 3dfx's own OpenGL ICD (`3dfxvgl`) draws its own strips into the FIFO only through it; without it, one `grDrawTriangle` a triangle, 7% slower. See "Matching 3dfx's Glide 3 under `3dfxvgl`" below |

Tests: `tests/python/test_voodoo2_glide_fixes.py` and, for the transport,
`tests/python/test_voodoo2_cmd_transport.py`:
- source invariants on the fork clone;
- the built idle loop's disassembly;
- `pow` against libm, the threshold;
- the packed-colour rule, as both 86Box and the chip size the faulting packet;
- a model of the progress-counted waits;
- COMMAND_TRANSPORT: the struct's field order and pinned offsets, the guarded
  entry points, `FX_V2_CMD_TRANSPORT=0`, the state flush before InfoExt2
  returns, the `__stdcall` MakeRoomExt2, and the extension string in the built
  DLL.

They skip loudly when the clone or the build is absent.

## Deploy / rollback

Game-local, beside the exe. It shadows `C:\WINDOWS\SYSTEM\GLIDE2X.DLL` /
`GLIDE3X.DLL` for that game only. The tool is `tools/deploy_glide243.py <dll> --title <T>
--expect-now <md5 prefix|absent>`; the rollback is `--title <T> --remove --expect-now cff8df2d`
(`--list` names the titles). SYSTEM's Glide stays 3dfx's 3.02.02 kit.

**Since 2026-12-28 every applicable Glide 2 title on `.243` runs our Glide 2 `cff8df2d`** (the
user's request; record and smoke frames in
[`results/deploy_all_1228/`](results/deploy_all_1228/README.md)). Each one was started from its
staged launcher, wrote our `FX_V2_TRACE` and rendered frames through our DLL:

| title | game-local Glide | loads it through | smoke |
|---|---|---|---|
| Quake II | `E:\GAMES\Quake2Win9x\glide2x.dll` (since 12-23) | MiniGL 1.48 | in game |
| Quake II mission packs | `E:\GAMES\Quake2Complete\glide2x.dll` | MiniGL 1.48 | in game (The Reckoning) |
| GLQuake (all four Voodoo shortcuts) | `E:\GAMES\Quake1\VOODOO\glide2x.dll` | MiniGL 1.48 | demo1 |
| Hexen II | `E:\GAMES\HexenII\VOODOO\glide2x.dll` | MiniGL 1.48 | main menu |
| Half-Life, TFC, DMC | `E:\GAMES\HalfLife1\glide2x.dll` | MiniGL 1.45 | console; the Half-Life residual below still applies |
| SiN, Wages of SiN | `E:\GAMES\SiNGold\glide2x.dll` | SiN's `3dfxgl.dll` | menu |
| Unreal Gold | `E:\GAMES\UnrealGold\System\glide2x.dll` + `GLIDE2X.KEP` | GlideDrv | flyby |
| Unreal Tournament 436 | `E:\GAMES\UnrealTournament436\System\glide2x.dll` | GlideDrv | intro flyby |
| Carmageddon 2 | `E:\GAMES\Carmageddon2\glide2x.dll` + `GLIDE2X.KEP` | BRender `hardware_3dfx.bdd` | intro |
| Wing Commander Prophecy / Secret Ops | `E:\GAMES\WCProphecy\PROPHECY\` and `\SECROPS\glide2x.dll` | `GL_00002.DLL` | title / callsign screen |

**Not deployed**, each with its reason in the record:
- Die by the Sword faults in `DINPUT.DLL` at 0167:7000f4b7 on 3dfx's kit as well.
- Rogue Squadron never loads Glide on `.243`, on either Glide.
- Kingpin, POD Gold, Motorhead, NFS II SE and Starsiege have no shortcut on `.243`: they need
  DAEMON Tools, and the box has no mounter.
- Turok 2 and NFS III are Glide 3, and our Glide 3 is not better than 3dfx's (ab1220 -0.7 %).
- The DOS `GLIDE2X.OVL` titles are a different binary.

**`GLIDE2X.KEP`.** The Unreal Gold and Carmageddon 2 Voodoo launchers delete any game-local
`GLIDE2X.DLL` at start (an older sync's nGlide). Since 2026-12-28 they keep one that has this
marker beside it (`scripts/fleet/stage-win9x.py`). Only the deploy tool writes the marker, on the
box; the library never ships one, so every other box is unchanged.

**Deployed on `.243` (2026-12-23 01:07): Quake II's `glide2x.dll` = `cff8df2d`** (fork
`voodoo2-g3-iter` `e2706dd`: the vertex colour sent unpacked, as 3dfx's Glide does, with setup
procs of its own; measured in [`results/iter1222/`](results/iter1222/apply/APPLY.md)). It replaced
`f469ceea` (below), which is kept in `results/deploy_20261223-010734/` (gitignored) and
`~/.retro-fleet/v2-evidence/2026-12-23/deploy_20261223-010734/`. A smoke run after the swap played
demo1 at 26.1 fps (688 frames) on our Glide. Rollback:
`tools/deploy_glide243.py ~/.retro-fleet/v2-evidence/2026-12-23/deploy_20261223-010734/glide2x_replaced_f469ceea.dll.original --expect-now cff8df2d`.

Before that, from 2026-12-22 20:07: `f469ceea` (fork `voodoo2-g3` `eb967c4`: 3dfx's dither for
every `grDitherMode` request, measured in [`results/dither1222/`](results/dither1222/README.md)).
It replaced `79b8644c` (below), which is kept in `results/deploy_20261222-200732/` (gitignored)
and `~/.retro-fleet/v2-evidence/2026-12-22/deploy_20261222-200732/`. A smoke run after the swap
played demo1 at 25.5 fps (688 frames) on our Glide.

Before that, from 2026-12-21 19:30: `79b8644c` (fork `voodoo2-g3` `9b594e6`: our splash, the
read-path idle). It replaced the hand-placed 12-05 build
`5d329798` (fork `38d0bfc` + uncommitted changes, 3dfx's splash path, not rebuildable). The swap
was timed first against `12edd324`, the build every 12-21 batch staged and timed (each run put
the 12-05 file back after it): `plans/deploy1221.json`, the launcher's DirectSound 22 kHz 16-bit,
demo1, `12edd324` 25.2 / 24.9 / 24.8, `79b8644c` 25.2 / 25.1 / 25.2. The tool is
`tools/deploy_glide243.py <dll> --expect-now <md5 prefix>`. It refuses while Quake II runs, reads
the file back and keeps what it replaced. The 12-05 build is in
`~/.retro-fleet/v2-evidence/rollback/` on the dev host. Not in the staged library, so a purge of
the title or a re-image removes it: put it back with the same tool. System Glide
(3dfx 3.02.02 reference, glide2x md5 `33688d39…`) is untouched. It must stay
so: `.243`'s HKLM `Run` value `Voodoo2` calls the system `GLIDE3X.DLL` at every
logon.

## Debugging: `FX_V2_TRACE` and `FX_V2_SHOT`

    set FX_V2_TRACE=E:\GAMES\Quake2Win9x\v2trace.log
    set FX_V2_SHOT=E:\GAMES\Quake2Win9x\shot
    set FX_V2_SHOT_SWAPS=2,30,400

`FX_V2_TRACE` appends every `V2TRACE()` line (tick count + step) and **flushes
it before the call returns**, so after a hang the last line is the last step
that finished. It covers:
- pciOpen, BAR mapping, board detect, caching, every `sst1Init*` entry;
- the DAC detect register snapshot, the filter threshold;
- `grSstWinClose`, `grGlideShutdown`, `DllMain` detach;
- every wait that gives up (`WEDGED`).

Unset, it costs one `GetEnvironmentVariable` per call.

`FX_V2_SHOT` reads the **back** buffer (the frame about to be shown) at the
listed `grBufferSwap` calls, counted from 1 per process (the splash's ~100
swaps count too). It writes `<prefix>_<swap>.bmp`, 24-bit. It sees the frame
before the video filter and the gamma table, not what the monitor gets. A
capture is a whole-screen LFB read, a fraction of a second, so **a run with
`FX_V2_SHOT` set is not a timing**.

A LAUNCH line on Win9x is capped at 127 characters, so set both in a `.bat`
wrapper. `v2run.py` does that.

### Where the frame goes: `FX_V2_PROF`

    set FX_V2_PROF=E:\GAMES\Quake2Win9x\P.TXT
    set FX_V2_PROF_SKIP=120              (Quake II demo1: start at the demo)
    set FX_V2_PROF_SWAPS=1200            (optional: stop early)

`.243` has no profiler, so both Glides carry one (fork `voodoo2-g3`,
`swlibs/fxmisc/v2prof.h`: `d75df1c`, then `FX_V2_PROF_SKIP` in `99b97af`).
- At the end of `grSstWinOpen`, after the splash, the calling thread becomes
  the target.
- A TIME_CRITICAL thread suspends it about once a millisecond, reads its EIP
  and resumes it.
- A sample counts only within 100 ms of a `grBufferSwap`.
- The final profile is written at `grGlideShutdown`, at DLL detach, or after
  `FX_V2_PROF_SWAPS` swaps.
- It is in our ICD's fxprof format, so `scripts/benchmarks/icdprof.py` reads
  it, with `--dll glide2x.dll=out/glide2x_v2.dll.full` for our Glide's
  symbols.
- `v2run.py --prof [--prof-skip N]` sets it up and fetches the result.
- The sampler costs about 8 % in the VM (31.4 and 31.9 fps against 34.5 for
  the same Glide unprofiled, `results/20261220-022017_vmb_o2`), so **a
  `--prof` run is not a timing**.

**A load that swaps gets past the gate, so skip it.** The gate keeps out a
load that draws nothing. Quake II's `CL_PrepRefresh` calls `SCR_UpdateScreen`
once per model it registers, inline models included, so its level load is a
run of swaps with the pak reads in between. Measured in the VM, our Glide 2
under 3dfx's MiniGL, demo1:

| run | swaps | kernel32 | at the Int 21h return | skipped |
|---|---|---|---|---|
| `results/20261220-003912_vm-prof1` (stopped at 300 swaps, after a killed run) | 300 | 12.7 % | 1,265 | - |
| `results/20261220-085717_vm-prof-whole` | 804 for 688 demo frames | 5.1 % | 668 | - |
| `results/20261220-090137_vm-prof-skip120` (`FX_V2_PROF_SKIP=120`) | 804 | 2.4 % | 40 | 2,519 ticks |

- **The Int 21h return.** The hot address is `bff712c5` in the VM's Win98 SE
  `KERNEL32.DLL` (`_FREQASM`, below every export). It is the return of
  kernel32's `VxDCall` for VWIN32 service `0x002A0010`, the Int 21h dispatch
  that file I/O on Windows 9x goes through.
- **Two costs survive the skip, so they belong to the frames.**
  - kernel32's `DeviceIoControl` return (`bff80df0`, VWIN32 `0x002A001F`;
    372 samples, 1.7 %), most likely DirectSound talking to its VxD.
  - Our 16-bit texture download, `__grTexDownload_Default_16_WideS` (539,
    2.5 %).
- **Use the skip in every Quake II profile.** demo1's 116 swaps outside the
  demo set 120. The `ab1220` plan's `--prof` cells use it.
- **With the load gone**, the frame's CPU on the VM's P166 splits as: 3dfx's
  MiniGL 41.4 %, Quake II's `ref_gl` 22.2 %, our Glide 2 24.4 % (the asm
  triangle setup ~19 %), `quake2.exe` 8.3 %. These are an emulator's cycle
  shares, the order of work for `.243`, not its numbers.
- Tests: `tests/python/test_voodoo2_glide_fixes.py` compiles the gate, the
  table, the number parse and the skip verdicts on the host, and checks the
  hooks in both trees and the header line `icdprof` reads.
- **A sample at a VxDCall's return is not that call's cost** (measured
  2026-12-21). Every `.243` profile of Quake II put 3.0-3.6 % of the frame on
  WINMM `timeGetTime`'s VxDCall return (`bfdf62ca`). Counted directly
  (`FX_V2_TGT`, below), Quake II calls it **2.00 times a frame at 8,214 clocks:
  0.30 % of the frame**, and 3dfx's 1.48 MiniGL the same. A thread inside a VxD
  is suspended only at its return to ring 3, and the TIME_CRITICAL sampler
  tends to run when the scheduler does, on the way out of such a call. Read
  a hot VxDCall return as "time near this call", and count it before you
  optimise it.

### Counting a game's timer calls: `FX_V2_TGT`

    set FX_V2_TGT=count                  (or fast)
    set FX_V2_TGT_SKIP=120               (Quake II demo1: report from the demo)

Fork `voodoo2-g3` `aaedcaf`, `swlibs/fxmisc/v2tgt.h`, in both Glides.
- At the end of the first successful `grSstWinOpen`, the import slots that the
  process's **non-system** modules hold for `timeGetTime`,
  `QueryPerformanceCounter` and `GetTickCount` point at counting wrappers.
  Modules under the Windows or system directory, or above 2 GB, are left alone.
- Each call still goes to Windows. Its RDTSC clocks are added up per caller
  module.
- `grGlideShutdown` and DLL detach put every slot back first, then report to
  `FX_V2_TRACE`: calls and clocks a frame from swap `FX_V2_TGT_SKIP`.
- `fast` also answers `timeGetTime` from the TSC. It is calibrated against the
  real call over the first second, re-anchored to it once a second, and never
  runs backwards. It is an A/B arm, not a default.

Measured on `.243`, Quake II demo1 640x480, sound off, `plans/tgt1221.json`
(`results/batch_*_tgt1221`):

| | `timeGetTime` a frame | clocks a call | share of the frame | fps (3 runs, interleaved) |
|---|---|---|---|---|
| Quake II's MiniGL, Windows' timer | 2.00 | 8,214 | 0.30 % | 29.6 / 29.4 / 29.5 |
| the same, `FX_V2_TGT=fast` | 2.00 | 1,176 | 0.03 % | 29.6 / 29.4 / 29.5 |
| MiniGL 1.48, Windows' timer | 2.00 | 8,225 | 0.32 % | (count run) |

- Nothing else calls a timer in the frame. `QueryPerformanceCounter` is never
  called. Our Glide calls `GetTickCount` 16 times in the whole run.
- In a tight loop the same call costs 2,008 clocks (`scripts/fleet/win9x/timer9x`,
  median of 2,000). In the game every call is cold.
- The fast clock worked: 166,168 clocks/ms, 25 re-anchors, worst disagreement
  1 ms, nothing held back. It saves 0.27 % of the frame, which is 0.08 fps, under
  what the bench resolves. **The timer is not worth replacing.**
- Tests: `tests/python/test_voodoo2_glide_fixes.py` (`test_v2tgt_*`) compiles
  the helpers on the host and checks the hooks and the unpatch order in both
  trees.

## Testing: `v2run.py`, and the Win98 build VM

`v2run.py` runs one Quake II timedemo on a Win9x Voodoo 2 box, real or the
86Box VM, with a chosen Glide, and brings back the results. `--dll`/`--dll3`
take `FILE`, `stock` or `keep`:

    python3 voodoo-cleanroom/voodoo2/v2run.py --port 19930 --gl-driver 3dfxvgl \
        --dll3 voodoo-cleanroom/voodoo2/out/glide3x_v2.dll --shots 2,30,400,1200 \
        --vmshot 30 --vmshot-every 1 --label vm-g3

It writes `results/<stamp>_<label>/`:
- `results.json`: the timedemo, the renderer, the md5 of every Glide used;
- the trace and the captured frames;
- with `--vmshot`, the 86Box display every second.

It also writes, as `"unverified"` lines starting `!!!` (printed by `v2run.py` and in
`v2batch.py`'s summary), anything the run cannot prove about which driver and
Glide drew it:
- the console log has no `GL_RENDERER` line;
- the line names another driver;
- our Glide was staged and wrote no trace.

The renderer's cvars (`vid_ref`, `gl_driver`, `gl_mode`) and `logfile` are early
`+set`s on the game's command line. The known-issue entry on the previous run's
driver explains why.

`python3 tools/contact.py results/<run>` turns those display frames into one
`contact.png` and moves the frames to `~/.retro-fleet/voodoo2-vm-runs/`, so the
repo keeps the sheet and the host keeps every frame.

**The VM** is W98BUILD (`scripts/vm/win98/`, agent on `127.0.0.1:19930`):
86Box with a Voodoo 2, Pentium 166, Windows 98 SE, the same 3dfx 3.02.02 kit as
`.243`. 86Box's Voodoo 2 is an emulation, not the chip:
- its fps is not `.243`'s;
- its command-FIFO parser sizes one kind of packet differently from the chip
  (below).

### What the runners refuse, and what each run must prove (review of 2026-12-23)

Two reviews of the transport work found ways a run on `.243` could write packets, or end
with the box not put back, and still look fine. The tools now refuse those.

| tool | rule | evidence |
|---|---|---|
| `v2run.py` | refuses (exit 3) to stage mglx over a `glide2x.dll` that exports `_fxV2XGetTransport@4` unless `MGLX_TRANSPORT` or `FX_V2_CMD_TRANSPORT` holds it at step B, or `--step-c` (and off the 86Box VMs `--attended OPERATOR`) is given. `MGLX_TRANSPORT=2` (the probe) counts as held. | [V] `test_v2run_proves_its_driver.py` |
| `v2run.py` | the mglx packet proof is strict: the log must be whole (no `!!! log truncated`), name a step for every context, and show `pkts 0`; a build without the emitter needs no counters. `results.json` `mglx_packet_proof`, `mglx_probe` | [V] `test_v2_gate_stepb.py` |
| `v2run.py` | the quit: a console `quit`, then TILDE `quit`, then a faulted game's dialog closed (never PROCKILL behind a dialog), then a kill only with no dialog up; a kill or fault close is recorded (`quit`, `killed`) and runs glreset9x | [V] `test_v2run_proves_its_driver.py` |
| `v2batch.py` | judges the plan before it touches the box: `--step-c`/`--attended` never in a cell; a plan with mglx names its `step`; a step B plan holds every mglx cell by the environment; every md5 pin matches the file here; a step C plan runs only with `--step-c`, and off the VMs only attended with `--stepc-record` | [V] `test_plan_problems`, `test_the_committed_plans_may_run_as_their_step_says` |
| `v2batch.py` | reads the game folder (`glide2x.dll`, `glide3x.dll`, `3dfxgl.dll` and the MiniGL names) before the first cell and after the last; refuses to start on a box that is not as the plan's `box_final` says; records `box_final` with a banner when it is wrong | [V] `test_the_batch_reads_the_game_folder_back_and_says_when_it_is_wrong` |
| `v2batch.py` | stops on any cell's nonzero exit, a kill, a fault close or a restore error; after such a batch the next one on that host refuses without `--reboot` (`needs_reboot`, carried by a refused batch too) | [V] `test_any_nonzero_exit_stops_the_batch_and_says_why`, `test_a_kill_or_a_fault_stops_the_batch_and_the_next_one_needs_a_reboot` |
| `gate.py` | a packet anywhere is a FAIL unless `--step-c`; on `.243` `--step-c` also needs the attended record (VM batch and gate, inert batch and verdict, the asm packet diff SAME); "box put back" from `box_final` | [V] `test_v2_gate_stepb.py`, `test_v2_gate.py` |
| `tools/inertjudge.py` | the speed rule is plan 6.5's: within 1 % AND inside R's spread, both numbers reported; an untimed sound-on warm-up (`sw_ref`) before `sref_1`; "box put back" | [V] `test_v2_gate_stepb.py` |
| `tools/probejudge.py` | `plans/xport2_probe.json`: PASS only when the transport answered with ABI 1, 44 bytes, flags 0 and a layout step C could use, no packet in any log, the box put back | [V] `test_v2_gate_stepb.py` (12 failure cases) |
| `tools/shotmatch.py --batch` | a window whose run is no evidence (an `unverified` line, no `results.json`, a packet) is UNVERIFIED | [V] `test_shotmatch.py` |
| `tools/timer9xclose.py` | closes a finished `TIMER9X.EXE` DOS box, gracefully, and only that; **never a window owned by the agent's own process**, whatever its title (below: on `.243` the TIMER9X window IS the agent's console) | [V] `test_v2_timer9xclose.py` |
| `v2run.py` | **never stops `RETRO_CHAT.EXE`** (below). `results.json` `chat_client` and a stdout line say it ran; the chat client gone or replaced after the run is a `restore_error`. It kills nothing but `QUAKE2.EXE` | [V] `test_v2run_proves_its_driver.py` (10 tests, each fails on the old `v2run.py`) |
| `v2run.py` | **closes, answers and types into no window but `quake2.exe`'s own** (second review of 2026-12-23, finding A). The DOS-box sweep (`scripts/fleet/win9xclose.py`) is gone: it sent WM_CLOSE + `Y` to any tty window and pressed the default button of any dialog not the agent's or the chat client's, after every cell. The run reads WINLIST + PROCLIST before the launch and after the restore, and judges each window as `box243.py` does: a dialog or a window that is not the job's DOS box, the agent's or chat client's console, the shell or a screensaver REFUSES the run before the launch (exit 3, nothing changed) and is a `restore_error` after it. A WINLIST it cannot read or at its 64-window cap does the same. A fault dialog is closed only when it is `quake2.exe`'s. `results.json` `windows_before`, `windows_after`, `windows_not_the_jobs`, `dos_boxes_left`, `launched` | [V] `test_v2run_proves_its_driver.py`: 18 of the 19 new or changed tests fail on the prep commit's `v2run.py`; a source test pins every UIKEY/UICLICK/CLICKSHOT/PROCKILL to `quit_game`, `fault_close` and `kill` |
| `v2batch.py` | the batch's deployhold (finding C): under a live hold by the job (`--job-hold`, default the CLI's holder) it runs and never refreshes, shortens or releases it, and stops before a cell the hold would not cover; with no hold it holds under its own name and releases only that (`deployhold.release(by=...)`); anyone else's hold REFUSES it, that hold left alone. `summary.json` `hold` | [V] `test_v2run_proves_its_driver.py`, 8 hold tests (7 fail on the prep commit's `v2batch.py`) |
| `tools/box243.py` | read-only, before a job and between its steps. `pre` PROVES "nothing Glide in this boot" from the agent's log after the last `AGENTRUN.BAT` boot line (a command clears only when it is known to run no Glide; a click or an unknown `EXEC` leaves it UNPROVEN) and from the Quake II folder's write times; both modes stop on a dialog, a game, an orphaned DOS VM, a busy GAMESYNC, the wrong box or no deployhold; `check` also stops on a new window or process, the agent or chat client gone or restarted, a lower uptime or a new console control event. Each record says what it was for and when (`what`, `label`, `require_boot_proven`, `base`, `t`, `t_end`) | [V] `test_v2_box243.py` (47 tests), `test_v2_bootproof.py` |
| `gate.py`, `tools/inertjudge.py`, `tools/bootproof.py` | "one clean boot" is `summary.json` `reboot: true` (or `safe-reboot` in the batch log), or (finding B) a proven boot: `--boot-proof BEFORE.json --boot-after AFTER.json`, the `box243.py` reads either side of a batch run without `--reboot`. It passes only for the FIRST Glide batch of a boot box243 PROVED Glide-free: BEFORE a `check --require-boot-proven` with no stop, ended at most 900 s before the first cell; AFTER a `check` with no stop, begun at most 900 s after the last cell; same box, same boot (boot start and uptime); every Glide LAUNCH in the boot the batch's own (one `RUN.BAT` per cell that `launched`, its `DESKFIX9`, `GLRESET9`) and every other program-starting command one `v2run.py` sends | [V] `test_v2_bootproof.py` (10 tests, all failing on the prep commit's judges; 15 mutations, one per condition, each caught); `results/mglx1223/night_prep/dryrun.txt` |
| `tools/pe_rebase_cmp.py` | a rebuild's md5 is not evidence it differs from the deployed DLL: `build-v2.sh` links with `--enable-auto-image-base` inside the fork tree, so another checkout gets another base. The tool moves the candidate to the reference's base with the candidate's own `.reloc` table (not pefile's `relocate_image()` + `write()`: `write()` stores pefile's adjusted import entries, so the saved image differs in its import table) and lists each byte that still differs. Exit 0 = the same DLL, 1 = bytes differ, 2 = not comparable. On 2026-12-24 it showed the `e2706dd` rebuild is `cff8df2d` and the G5 fix is `cff8df2d` plus one byte | [V] `test_v2_pe_rebase_cmp.py` |
| `ue1run.py` | (below) accepts an Unreal Gold run (exit 0) only when the run's own `Unreal.log` shows `Init: Version: 226`, this run's command line naming the run's own exec file (`V2Tnnnnn.TXT`, from the second it started, so no earlier run's log matches), `Unreal.unr` with game class `Intro`, that file exec'd, `GlideDrv` and no other render device, every `grSstOpen` at the asked resolution and none failed before it, the arm's own Glide banner, the asked sound, cycles 1..n with a cycle #2, `appRequestExit(0)` and no crash; the game must leave by itself with no dialog up afterwards. Otherwise exit 4, `refusals`. Before anything changes it refuses (exit 3): another job's deployhold, GAMESYNC busy or unreadable, `unreal.exe` running, a window that is not the job's, a `Default.ini` below `FirstRun=226`, and a batch or LAUNCH line COMMAND.COM would cut. It sends nothing during the flyby; a contact that may land in the warm cycles, or a poll that finds the game still up, gets a `!!!` line. GAMESYNC is read again after the run: a sync during the flyby refuses it. A poll that fails is tried again on a new connection (three tries); after any error the put-back runs on a fresh connection and first follows the game to its own end. It puts back `GLIDE2X.DLL`, `3DfxSpl2.dll` and `User.ini`, removes its own two files, reads each back, and counts a file gone only when `DIRLIST` lists `Unreal.exe` without it and its `DOWNLOAD` fails (exit 5 otherwise). A put-back that cannot run says what it left on the box and where each original is, and `v2batch.py` then keeps its hold. `glreset9x` runs after a kill, a fault, or a game that ended without the timedemo's exit. It leaves `RETRO_CHAT.EXE` running, sends no EXEC, never PROCKILLs a faulted game and closes no window but `unreal.exe`'s own | [V] `test_v2_ue1run.py` (119 tests against a fake Win98 box; 109 mutations of `ue1run.py` and `v2batch.py` - the review's 76, 14 of them re-anchored to the repaired code, and 33 for the repair's own - each caught by at least one test) |
| `v2batch.py` | a plan with `"runner": "ue1run"` (`plans/ue1p1224.json`) runs each cell through `ue1run.py`: the plan check includes ue1run's own argument check, each cell gets `--held-by` with the batch's holder, the game folder is read in `System`, and each row carries ue1run's fields (arm, sound, cycle 2, gap) and the cell's `HWPROFILE` clock and RAM (`cpu_mhz`, `ram_mb`). A plan that passes `--held-by` itself, or a cell that names another runner, is refused. The committed plan's `box_final` names `glide2x.dll` and `glide3x.dll` absent, so a `System` an earlier failed cell left changed is refused before the first cell, never taken as the baseline. A cell whose restore error says the game folder was not put back (`NOT_PUT_BACK`: the put-back never ran, or a file did not land) keeps the hold - the batch's own is refreshed for max(`--cell-hold`, 60) min, a job's is left as it is - and `needs_reboot` also reads ue1run's log facts (a crash, or an end without `appRequestExit(0)`) | [V] `test_v2_ue1run.py` (9 plan checks, 10 batch runs, `needs_reboot`/`box_left_unrestored`/`box_compare` read directly) |

**The `TIMER9X.EXE` window on `.243` is the AGENT'S OWN CONSOLE (corrected 2026-12-23, hardware phase).**
The review called it a finished DOS box and wrote `timer9xclose.py` to close it. It is not one, and
closing it would have stopped the agent (WM_CLOSE on the agent's console is `CTRL_CLOSE_EVENT`,
`agent/src/main.c` `console_handler`; nothing restarts an agent on Win9x).
- [V] Its WINLIST pid, -179333, is PROCLIST's `RETRO_AGENT.EXE` pid 4294787963 modulo 2^32
  (`results/mglx1223/state/pre_*.json`).
- [V] On Win9x the agent runs an `EXEC`'s `command.com` in its own console, and WinOldAp retitles that
  window with the last command it ran. The 2026-12-21 timer study ran
  `C:\RETRO_~1\TIMER9X.EXE 2000 C:\RETRO_AGENT\TIMER9X.TXT` through `EXEC`
  (`scripts/fleet/win9x/README.md`: "EXEC returns before it finishes").
- [V] The box has not rebooted since: SYSINFO uptime 138,795 s at 06:53 on 12-23 (booted 12-21 about
  16:20). No window titled `RETRO_~2`, the agent console's own title there (`agent/shared/consolemin.h`),
  exists. It sits minimized at (3000, 3000), as `AGENTRUN.BAT`'s `START /m` leaves the agent's console.
- [V] `scripts/fleet/win9xclose.py`, which `safe-reboot.py` and `v2run.py` use, already knew this: "The
  agent's console is retitled with its last command, so it can only be excluded by pid - closing it would
  kill the agent." That is why every 12-22/23 run left it alone.
- So `timer9xclose.py` now never closes a window the agent's process owns, refuses when `RETRO_AGENT.EXE`
  is not in PROCLIST, and refuses a second TIMER9X window beside the console (WINKEY9X finds a window by
  title). [V] Run against `.243` at 07:01 on 12-23: "nothing to close", after PING, PROCLIST and WINLIST
  only (`results/mglx1223/timer9xclose/record.json`).
- `minigl/tools/pkttime/run243.py` would have refused pkttime on that title. It now exempts the agent's
  own console by pid, never by title; a dialog still stops it whoever owns it. [V] pkttime then ran
  (`results/mglx1223/`).
- After the next reboot the console reads `RETRO_~2` again, until the next EXEC retitles it.

**`v2run.py` leaves the chat client running (2026-12-23, night).** It used to `PROCKILL RETRO_CHAT.EXE`
before each run and `LAUNCH` it again after.
- [V] On Win98 a Win32 console program's console is a DOS VM, `WINOA386.MOD`, whose PROCLIST parent is the
  program. The morning's PROCLIST on `.243` held a `WINOA386.MOD` (4294887043) whose parent was gone, and
  the untitled console in the foreground was its window (`results/mglx1223/state/pre_065032.json`).
- [I] Win98 will not shut down while a DOS VM runs, and the 07:07 `safe-reboot.py` reboot went down and
  never came back until someone was at the box. That orphan is the likely reason; it is not proven.
- So the run never stops it. Its polls wait parked in the agent (agent 1.85.0+). Timings taken with it
  running are compared only within their own batch: earlier `.243` rows had it stopped.
- [I] How WINLIST attributes a live chat client's console is not observed: the agent's console carries the
  agent's pid, so the chat console probably carries the chat client's. `v2run.py` and `box243.py` take
  the chat client's pid, its DOS VM's or the title `Retro Chat`. Since the second review of 2026-12-23
  no run closes any window, so a console judged wrongly REFUSES the run - a stop, never a close.

### Unreal Gold's castle flyby: `ue1run.py` (2026-12-24; run on `.243` 2026-12-25, results above)

`ue1run.py` times [S2]'s Unreal test on a Win9x Voodoo 2 box. [S2] is Phil's Computer Lab, Pentium
166: Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off. Its targets are 17.06 fps
at 640x480, 17.78 at 512x384 and 15.97 at 800x600. [S2] does not say whether sound was on, so the runner
measures both. What each setting matches, and what it cannot, is in
[`docs/research/v2-period-benchmarks.md`](../docs/research/v2-period-benchmarks.md) (Unreal Gold).
It has run only against the fake box in `tests/python/test_v2_ue1run.py`. Run these from the repo root,
under a deployhold:

    python3 scripts/fleet/deployhold.py hold 192.168.1.243 60 ue1run flyby
    python3 voodoo-cleanroom/voodoo2/ue1run.py --host 192.168.1.243 --dll stock --sound off --label ue1_stock_ns
    python3 voodoo-cleanroom/voodoo2/ue1run.py --host 192.168.1.243 --dll stock --sound on --label ue1_stock_snd
    mkdir -p voodoo-cleanroom/voodoo2/out && cp ~/.retro-fleet/v2-evidence/2026-12-23/deploy_20261223-010734/glide2x_v2.dll voodoo-cleanroom/voodoo2/out/
    python3 voodoo-cleanroom/voodoo2/ue1run.py --host 192.168.1.243 --dll voodoo-cleanroom/voodoo2/out/glide2x_v2.dll --sound off --label ue1_ours_ns
    python3 voodoo-cleanroom/voodoo2/ue1run.py --host 192.168.1.243 --dll voodoo-cleanroom/voodoo2/out/glide2x_v2.dll --sound on --label ue1_ours_snd
    python3 scripts/fleet/deployhold.py release 192.168.1.243

Or run the whole set from one plan, sound off then sound on, each set ABBA after an untimed warm-up
(10 cells, about an hour). The batch takes the hold itself:

    python3 voodoo-cleanroom/voodoo2/v2batch.py --host 192.168.1.243 --plan voodoo-cleanroom/voodoo2/plans/ue1p1224.json

- **The arms.**
  - `--dll stock` leaves no `System\GLIDE2X.DLL`: any game-local one is set aside, so the game loads
    3dfx's 3.02.02 kit from `C:\WINDOWS\SYSTEM`. The run says `!!!` if that file is not the kit's
    md5 (`33688d39`).
  - `--dll FILE` copies FILE in as `System\GLIDE2X.DLL`. `out/glide2x_v2.dll` is not tracked. The copy
    above is the build deployed on `.243` since 12-23 01:07 (`cff8df2d`, fork `voodoo2-g3-iter`
    `e2706dd`), and the plan pins that md5.
  - Both arms set aside 3dfx's splash plugin `System\3DfxSpl2.dll` (`.243` has it active). Both start
    `Unreal.exe` directly, not through the staged launcher, which deletes a game-local Glide.
- **The settings.** `V2UE1.INI` is the box's own `Default.ini` with exactly eight keys changed. The
  three render devices become `GlideDrv`. The resolution becomes the asked one at 16 bit.
  `StartupFullscreen` stays True, and `DisableVSync=True` is added (vsync off, as [S2]). The md5 of
  `Default.ini` is checked against the library's (`37ea958c`). The run's exec file `V2Tnnnnn.TXT` (`V2T` and the
  second the run started, mod 100000) holds `timedemo 1 0 <cycles>`. The timedemo logs every cycle to
  `Unreal.log` and ends the game itself.
- **What makes a figure [S2]-comparable** (`period_comparable`; an accepted run that misses one is still
  measured, with the reason): vsync off, no `--env`, the library's `Default.ini`, no contact in the warm
  cycles and no poll that found the game up, a live deployhold, `HWPROFILE` naming a GenuineIntel family 5
  at 150-180 MHz without MMX (and the log's `CPU Speed` in that band, no MMX in its `CPU Features`), `ram_mb` at most 64 (`.243` reads 63
  with `MaxPhysPage=4000`: "the cached box", worth 5.8-7.1 % in Quake II with sound off), and no Glide setting in
  `HKLM\Software\3Dfx Interactive\Voodoo2\Glide` or `...\Voodoo2` that both Glides would read (a
  `REGREAD` of each before the launch; the `SSTV2_*GAMMA` values are colour only and allowed).
- **What it found in the binaries** ([V], from the library's files and two tracked logs, except where marked):
  - `GlideDrv` 226 swaps the labels in its `grSstOpen Res=%i Ref=%i` line: `Res=` is the refresh and
    `Ref=` the resolution (7 = 640x480). `.243`'s log reads `Res=0 Ref=7`, which is 60 Hz at 640x480.
  - `DisableVSync` decides the swap interval. `Default.ini` does not set it, so the default is vsync
    on.
  - `Found Glide:` prints the DLL's `@#%` version string: `2.56.00.0459` for the kit ([V], `.243`'s log). For
    our fork the string is `2.56` - [V] in the deployed DLL's bytes (`@#%2.56`) and in the fork source
    (`diglide.c` `glideIdent`, `rcver.h` `VERSIONSTR`; `grGlideGetVersion` copies `glideIdent+3`) - but
    [I] as GlideDrv prints it, until a `.243` log shows it.
  - The cycle figure is a `ScriptLog: Cycle #k: F FPS (N frames, S seconds)` line in `Unreal.log`
    (`.124`'s log in `vcr-kmd/evidence/perf_1220/ue1_timedemo`).
- **Not proven yet:** a run on `.243`. The fake box replays what the logs show; only the box can show
  the real flyby, its timing and its dialogs.

### Reading the emulated chip when it stops: `tools/vmsup.py`

86Box parses the Voodoo 2's command FIFO itself. On a header it does not
understand it logs `Bad CMDFIFO packet <header> <read pointer>` and calls
`fatal()`, which stops the whole emulator. `vmsup.py` runs the VM as its own
child, which is required because Yama `ptrace_scope=1` lets only an ancestor
read `/proc/<pid>/mem`:

    systemd-run --user --unit=w98sup -p CPUQuota=200% -p MemoryMax=2G \
        /usr/bin/python3 voodoo-cleanroom/voodoo2/tools/vmsup.py <outdir>
    touch <outdir>/snap     # freeze 86Box for a moment: snapN.bin + snapN.json
    touch <outdir>/stop     # end the VM

At "Bad CMDFIFO" it SIGSTOPs 86Box at once, then writes into `<outdir>`:
- `fbmem.bin`: the 4 MB frame-buffer memory, which holds the FIFO;
- `fault.json`: the header, the read pointer, the FIFO base/end/depths.

It keeps the VM's NVR and `86box.cfg` from before the boot and puts them back
after a fault kill. A SIGSTOP inside `fatal()`'s NVR save once left the CMOS
truncated ("CMOS checksum error", an F1 prompt, no agent).

How it finds the FIFO in 86Box (this AppImage build): `voodoo_t` is located
by its own fields, `fb_size 4, fb_mask 0x3fffff, texture_size 4,
texture_mask 0x3fffff` back to back. `fb_mem` and both `tex_mem` pointers sit
0x1aa8 bytes before them. The CMDFIFO state is 9 ints at `+0x1ee064`: base,
end, ?, read pointer, return address, in-subroutine, ?, depth read, depth
written. Glibc chunk headers are the wrong way in: a 4 MB mmap chunk's size
word is 0x400ff2 here, and that search found false chunks. Thread-stack guard
pages inside rw mappings fail a read with EIO, so read page by page.

- `tools/fifoparse.py fbmem.bin --start <base> --stop <rp>` walks the FIFO
  sizing every packet exactly as 86Box does, and prints the packets before the
  stop and the words around it.
- `tools/fifoscan.py <dir>` tallies the packet-3 headers in a set of
  snapshots, by setup mask and packed-colour bit.

### The command FIFO desync (found 2026-12-19, fixed in `voodoo2-g3`)

Quake II through `3dfxvgl` on our Glide 3 drew the splash. Its first triangle
then stopped 86Box: `Bad CMDFIFO packet 437fffff`.
- The packet before the read pointer was `0x120228c3`: packet 3, 3 vertices,
  mask **A**+Wb+ST1 with the **packed-colour** bit, 6 words a vertex (x, y,
  ARGB, W, S, T). It was a full-screen textured quad with iterated alpha.
- The chip reads the packed word when RGB **or** A is in the mask. So do MAME
  and 3dfx's own register path (`gxdraw.c`, `if (hasColor || hasAlpha)`).
- 86Box (`vid_voodoo_fifo.c`) reads it only under RGB. It read 5 words a
  vertex, took the leftovers `3f800000` and `43800000` as no-ops, and stopped
  on the third vertex's T, 255.99998 = `437fffff`. The dump is in
  `results/20261219-123443_vm-g3-dump2/fifo_at_fault.txt`.
- 3dfx's GPL Glide 3 builds that header: `_grRebuildDataList` adds only
  `SST_SETUP_A` for alpha-only packed colour.
- **3dfx's shipped Glide 3 never sends it.** In 64 snapshots of its FIFO
  through the same run, `fifoscan.py` counted 0 alpha-only packed headers; the
  same draws go as `RGB+A+Wb+ST1 PC` (`results/20261219-130127_vm-g3-stock-snap/fifoscan.txt`).
  The GPL Glide 2 meets the rule the other way: it drops the packed bit when
  only alpha is iterated.
- **The fix** sets `SST_SETUP_RGB` too, as the shipped binary does. The packet
  keeps its size: one packed word a vertex either way. The colour path does not
  read iterated RGB in that state.
- After the fix, Quake II ran its timedemo through to the end. The splash, the
  game and the console were captured (`results/20261219-130817_vm-g3-packedfix/`).

### Matching 3dfx's Glide 3 under `3dfxvgl`: COMMAND_TRANSPORT (2026-12-19)

With the desync fixed, Quake II through `3dfxvgl` on our Glide 3 ran 7% behind
3dfx's (VM, three boots each: 33.1 / 33.1 / 33.3 against 36.2 / 36.0 / 34.8 fps).
The FIFO snapshots showed why. Under 3dfx's Glide the stream was mostly the
ICD's own 4-vertex strips (`RGB+A+Wb+ST1 PC cmd1`). Under ours it was
3-vertex independent triangles (`cmd0`), Glide's own `grDrawTriangle` packets.

`3dfxvgl` writes packets itself only when Glide offers **COMMAND_TRANSPORT**.
That means `grGetProcAddress("grCommandTransportInfoExt2")`, with a hardware
string of `Voodoo2` and `__GL_FORCE_HW` unset or non-zero. 3dfx's glide3x
3.03.00 has it. The GPL source has neither entry point, so the ICD fell back to
one `grDrawTriangle` per triangle. Read from the ICD itself:
- it keeps the struct pointer InfoExt2 returns;
- it writes whole packets at `fifoPtr` (+0x0c) and takes `fifoRoom` (+0x14) down;
- when the room is short it calls `MakeRoomExt2(bytes, file, line)` as
  `__stdcall`;
- it drops a draw while `**ptrLostContext` (+0x28) is non-zero;
- it calls InfoExt2 again after each batch of state changes, without using the
  result. That is where Glide's lazily-held state must reach the FIFO, ahead of
  the ICD's packets.

`voodoo2-g3` now does this:
- It reorders `struct cmdTransportInfo` so its first eleven fields are the ABI
  3dfx published: the H5 Glide 3 header's "not exposed via the
  COMMAND_TRANSPORT extension" line marks where they end. The offsets are
  pinned at compile time in `diget.c`.
- InfoExt2 flushes Glide's pending state before returning the struct.
  MakeRoomExt2 is Glide's own `_FifoMakeRoom`, so the ICD and Glide share one
  write pointer.
- `GR_EXTENSION` lists ` COMMAND_TRANSPORT ` (the ICD looks for it with a space
  on each side).
- `FX_V2_CMD_TRANSPORT=0` withdraws all of it.

Fork commit `26547be` (built `glide3x_v2.dll` `75c97f23`). Same VM, one boot
per run, Quake II demo1 640x480x16 through `3dfxvgl`:

| Glide 3 | fps | mean |
|---|---|---|
| ours with COMMAND_TRANSPORT (`26547be`) | 35.1, and 35.8 / 35.7 / 34.9 on the same code before the two call counters were added (`700908d6`) | 35.4 |
| 3dfx stock glide3x | 36.0 / 35.7, and 36.2 / 36.0 / 34.8 in the earlier set | 35.7 |
| ours before (`712630779`) | 33.1 / 33.1 / 33.3 | 33.2 |
| ours, `FX_V2_CMD_TRANSPORT=0` (`26547be`) | 32.9 | – |

No run raised a CMDFIFO error. Ours is 1% behind stock, which is inside the
spread of stock's own runs (34.8-36.2). With the switch off, the build is back
at the old speed, so the gain is the transport and nothing else in the build.

What the FIFO holds, counted by `tools/fifoscan.py` over 64 snapshots of each
run (packets by setup mask; `cmd1` is a strip, `cmd0` independent triangles):

| packet | 3dfx glide3x | ours before | ours with COMMAND_TRANSPORT |
|---|---|---|---|
| `RGB+A+Wb+ST1 PC` strips | 50,232 | – | 40,602 |
| `RGB+A+Z+Wb+ST1 PC` triangles | 12,171 | 17,058 | 16,568 |
| `RGB+A+Z+Wb+ST0+ST1 PC` triangles | 6,204 | – | 7,986 |
| `RGB+A+Z+Wb+ST0 PC` strips | 3,816 | – | 3,688 |
| `Wb+ST1` triangles | – | 64,102 | – |
| `Z+Wb+ST0+ST1` triangles | – | 10,300 | – |
| `RGB` triangles, only in the first two snapshots after Glide opens (the splash) | – | 3,666 | 3,838 |

With the transport the stream has the same kinds of packet as under 3dfx's
Glide. The totals differ because each snapshot catches a different stretch of
the FIFO. Results: `results/20261219-130127_vm-g3-stock-snap`,
`results/20261219-135202_vm-g3-ours-snap`, `results/20261219-150102_vm-g3-ct-snap`.

## Fewer FIFO words per triangle: the vertex continuation (2026-12-20, opt-in)

Glide 2 sends every `grDrawTriangle` as a three-vertex packet 3. The setup unit keeps the last
triangle's three vertices in slots s0 s1 s2. A one-vertex packet with a draw command makes
(s0 s2 c) in fan mode and (s1 s2 c) in strip mode. So when a and b are two of those vertices,
sending only c draws the same triangle. 3dfx's MiniGL hands every polygon to Glide 2 as
separate triangles, a fan of them for a GL polygon. Fork `voodoo2-g3` `7ab0eb3`.

**What it could save.** The measurement build (`V2_FANSTAT=1`: `grDrawTriangle` in C counts
and the asm procs draw; never deploy it) ran Quake II demo1 under MiniGL in the VM. 1,659,480
triangles were drawn, and 864,174 of them could continue the one before. Continuing them would
cut the triangle words in the FIFO from 39,126,417 to 25,971,411 (**-33.6 %**).
`results/20261220-100924_vm-fanstat`, `-101536_vm-fanstat-patterns`.
- **The compare must be by value.** In 724,133 calls a vertex pointer matched one in a slot
  while its values did not, because MiniGL reuses one small vertex array.
- **Four patterns cover 98.7 % of the continuations,** with c always the new vertex:

| pattern | triangles |
|---|---|
| fan, (a b) = (s0 s2) | 625,132 |
| strip, (a b) = (s2 s1) | 128,427 |
| strip, (a b) = (s1 s2) | 94,928 |
| fan, (a b) = (s2 s0) | 4,561 |

**How it works** (`xdraw2.inc`, the default x86 path, all six triangle procs):
- Each vertex the setup unit is sent leaves a record of what it got: x, y, the raw colour
  floats, and every data-list word.
- At the start of a triangle, a and b are compared with the slots' records, word for word.
- A match sends a one-vertex `DDDDDD` packet with the fan or strip bit, then rotates the
  slot-to-record map the way the setup unit shifts its slots.
- Every other packet-3 sender clears the records with `V2TC_FORGET()` (fxglide.h). So do a
  data-list rebuild, a clear, a swap, a window open or close, and a shutdown. The C senders are
  points, lines, AA and polygons, all through `TRI_*_BEGIN`. A board switch needs nothing,
  because the asm continues only for the gc whose triangle it recorded.

**Pictures (86Box, eight frames from the LFB, demo swaps 150-800):**

| build | frames against plain asm |
|---|---|
| plain asm, run again (twice) | identical; one run had a 6x6 block at swap 150 that a third run did not |
| `_tc` (=1, the game's own vertex order) | 123 pixels differ, each by 1 LSB of 565 (at most 0.022 % of a frame) |
| `_tcs` (=2, plus the two a/b-swapped patterns) | the same 123 pixels as `_tc`, and identical to `_tc` |
| `_tcn` (=3, `_tc` but never across a y tie) | **identical: 0 pixels** |

- **86Box does not shift its slots.** It replaces the oldest slot (strip) or the second oldest
  (fan). `vid_voodoo_reg.c` says *"I'm not sure this is the vertex selection algorithm actually
  used in the 3dfx chips"*. So a continued triangle reaches its setup with the right three
  vertices in another order.
- **Its setup sorts by y with strict compares,** so on a y tie it keeps that order and rounds
  from another reference vertex. A HUD quad's second triangle always has a tie.
- **`_tcn` refuses exactly those triangles, and its frames are plain asm's, every pixel.** So
  every continued triangle was the right one, and the 123 pixels are 86Box's tie order, not
  wrong geometry.
- How the real setup unit orders its slots is not known. `.243` answers it with `FX_V2_SHOT`
  (plan `tc1220`).

**Speed in the VM** (three interleaved rounds, fps): stock 2.56 34.7 / 33.4 / 33.6, plain asm
33.5 / 33.7 / 33.7, `_tc` 33.0 / 32.0 / 33.6, `_tcs` 32.6 / 32.8 / 34.5
(`results/20261220-10*_vm-tc-time-*`). That is no gain: `_tc` trails by about 2 %, inside a noise
band that moved stock 4 % between rounds. 86Box charges a sequential PCI write little, so the
VM sees the extra compares (about 25 instructions a vertex) and not the bus saving.

**On `.243` it is a loss of about 4 %, with the right picture** (2026-12-21,
`results/batch_20261221-153146_tc1220`, demo1, MiniGL, three interleaved rounds, fps):

| build | runs | mean | vs 3dfx's |
|---|---|---|---|
| 3dfx's 3.02.02 | 21.4 / 21.6 / 21.1 | 21.37 | - |
| ours, plain asm (`12edd324`) | 21.7 / 22.0 / 21.6 | 21.77 | +1.9 % |
| `_tc` (`5f1df6c4`) | 20.4 / 20.4 / 20.4 | 20.40 | -4.5 % |
| `_tcn` (`24b195bb`) | 20.7 / 20.4 / 20.6 | 20.57 | -3.7 % |

- The real chip's bus did not pay for the compares either. The continuation fires for about half
  of MiniGL's triangles and cuts the FIFO's triangle words by a third (the VM's count, above), and
  the frame still got slower. Most likely the P166's CPU, not the PCI bus, sets the pace: the
  Pentium's write buffers absorb the FIFO writes, and the by-value compares (about 25
  instructions a vertex) are paid on every vertex.
- **The real setup unit draws a continued triangle correctly.** `FX_V2_SHOT` frames 150 to 800
  of `_tc`, `_tcn` and `_tcs` match plain asm pixel for pixel. The two exceptions are the
  console cursor's blink at frame 150 and the random blood particles at frame 800, and those
  differ between the continuation builds too.
- **The default build stays plain asm.** The continuation code stays in the fork, off.

**The chip never culls a continued triangle, and that is required, not incidental.** With
culling on, Glide's own header asks the setup unit to cull with strip ping-pong correction
on. The setup unit then flips its cull sign by position in the strip: 86Box toggles
`cull_pingpong` after every triangle, in fan mode too, and MAME's model flips on strip
parity. Either would cull a continued triangle that Glide's software test had accepted.
Our build has `GLIDE_TRI_CULLING=1`: independent triangles are culled in software before
`.__triBegin`, and `_grUpdateTriPacketHdr` takes the cull bit out of `triPacketHdr`. The
continuation header is made from `triPacketHdr`, so it never asks the chip to cull. That
also makes the reversed winding of `_tcs`'s swapped patterns harmless. The VM's demo1
cannot have exercised culling: 3dfx's MiniGL imports `grCullMode`, but under 86Box's
model the 94,928 strip continuations would have been culled with the hardware bit on,
and the frames show no hole.

`tests/python/test_voodoo2_tricont.py` holds all of this:
- the header bits, read from `cvgdefs.h`;
- the slot rotations, read from the asm and run against the setup unit's shift model;
- the asm's match code run both ways at every branch: a fan or strip needs a and b
  compared in full;
- the forgets in every C sender and state change;
- the culling bit;
- `RET` in the source and `c3` in the built DLL.

Eleven deliberate breaks of the fork each fail it.

Two traps from writing it:
- **xos.inc's `ret` is a macro.** Inside a proc it expands to the proc's `RET 12`, so a local
  subroutine must end in a literal `RET`. The first build would have popped the caller's
  arguments on every compare. The disassembly showed it before anything ran.
- **The C variant compiles no dispatch block.** The `V2TC_FORGET()` macro must live outside
  `GLIDE_DISPATCH_SETUP`, or the C build fails to link.

## Results on `.243` (`results/q2.csv`)

**What "beating the period numbers" means here:** `../docs/research/v2-period-benchmarks.md` lists every
published Voodoo 2 number for the titles on `.243` (578 rows, each checked against its source) and picks
the fair ones - a Pentium 166 without MMX, 640x480. **Three of the four are beaten, on our Glide and on
3dfx's kit alike** (measured 2026-12-25, each run the way its target was):

| title | period P166 + Voodoo 2 | our Glide 2 | 3dfx 3.02.02 kit | evidence |
|---|---|---|---|---|
| Quake II `demo1`, sound off | 26.7 | **30.1-30.3** (+13 %) | 30.0-30.5 | `results/batch_20261225-130759_q2ns1225` |
| GLQuake `demo1`, `-nosound`, vsync off | 60.5 | **63.7** (+5.2 %) | 64.1 | `results/glq_nosound_1224/20261225-120205` |
| Unreal Gold flyby, cycle 2, sound off | 17.06 | **17.40** (+2.0 %) | 17.17 | `results/batch_20261225-122205_ue1p1224` |
| Incoming game index, `-nosound` | 23.02 | not run (Direct3D; needs DAEMON Tools on `.243`) | | |

Quake II is CPU-bound on the P166: 512x384, 640x480 and 800x600 all run at about 30 fps, and 8-bit
paletted textures change nothing (30.35 on against 30.15 off). GLQuake had always been run with vsync
on, which costs 9.8 fps (54.3); [S2] ran it off. With sound on, Unreal Gold runs 13.43 on ours and
13.14 on the kit.

Quake II 3.20, 3dfx MiniGL, timedemo, 640x480x16:

| Glide | sound | demo1 | demo2 | 800x600 demo1 |
|---|---|---|---|---|
| stock 3dfx 3.02.02 | 11 kHz 8-bit | 24.0 | 23.4 | 24.1 |
| ours `38d0bfc` | 11 kHz 8-bit | 25.2 | 23.6 | 24.2 |
| ours `83ca6d9` | **22 kHz 16-bit** | 24.4 | 23.3 | – |

The box is CPU-bound: 800x600 costs nothing. 22 kHz 16-bit sound costs 2-3%.

SiN 1.11 over the 3dfx MiniGL, timedemo, 640x480x16, 22 kHz 16-bit
(`results/sin.csv`):

| Glide | textures | demo1 | demo2 |
|---|---|---|---|
| stock | half-size 8-bit (`gl_picmip 1`, `con_texmode 1`) | 11.6 | 11.6 |
| ours `83ca6d9` | half-size 8-bit | 11.9 | – |
| ours `83ca6d9` | **full-size 16-bit** (`gl_picmip 0`, `con_texmode 2`) | 12.0 | – |
| stock | full-size 16-bit | 12.0 | 11.5 |

Full-size 16-bit textures cost nothing on the P166, so the SiN Voodoo launchers
now use them (`stage-win9x.py` `SIN_LOW`). The half-size 8-bit preset was the
likeliest grain in SiN. Also found: SiN's 10 KB `autoexec.cfg` overflowed the
engine's 8 KB command buffer and never ran (validator `config-too-big`).

### 2026-12-21: the first `voodoo2-g3` batch on `.243`, and what the sound costs

All rows below are Quake II 3.20 demo1 at 640x480x16, with one clean boot and the arms
interleaved. Every run ended by itself (`==== ShutdownGame ====`), so the `nextserver` fix is
proven on the chip: no kills and no reboots between cells.

**Ours against 3dfx's 3.02.02 kit** (`results/batch_20261221-143327_ab1220`, 22 kHz 16-bit):

| path | 3dfx's kit | ours | |
|---|---|---|---|
| MiniGL + Glide 2 (`12edd324`) | 21.6 / 21.3 | 21.7 / 22.0 | +1.6 % |
| 3dfxvgl + Glide 3 (`39d495a5`) | 14.9 / 14.9 | 14.8 / 14.8 | -0.7 % |
| MiniGL + Glide 2, demo2 | 20.7 | 20.7 | equal |
| MiniGL + Glide 2, sound off (`snd1221`) | 24.8 / 24.9 | 25.0 / 25.1 | +0.8 % |

**The sound is the biggest cost on this CPU** (stock Glide 2 under MiniGL;
`batch_20261221-145720_snd1221`, `-150801_snd1221b`, `-152016_snd1221c`):

| sound | fps | vs off |
|---|---|---|
| off (`s_initsound 0`) | 24.85 | - |
| 11 kHz, 8-bit samples (Quake II's defaults) | 23.2 | -6.6 % |
| 11 kHz, 16-bit samples | 22.6 | -9.1 % |
| 22 kHz, 8-bit samples | 21.9 | -11.9 % |
| 22 kHz, 16-bit samples (as staged since 12-05) | 21.55 | -13.3 % |
| 22 kHz 16-bit, primary buffer (`s_primary 1`) | 21.85 | -12.1 % |
| 11 kHz 16-bit, primary buffer | 23.5 | -5.4 % |
| waveOut (`s_wavonly 1`) at 22 kHz 16-bit | 23.2 | -6.6 % |

What these numbers show:
- **The 12-05 rows above most likely played at 11 kHz.**
  - Quake II reads `s_khz` once, in `S_Init`, which runs before `autoexec.cfg` and the
    `fleetres.cfg` it execs.
  - The 12-05 runs were killed, so no `config.cfg` ever saved the new rate.
  - `s_loadas8bit` did take effect, because sounds load at the map.
  - So that "22 kHz 16-bit" row (24.4) was 11 kHz with 16-bit samples. Today's runs set
    `s_khz` on the command line, before `S_Init`, and the console reads "sound sampling rate:
    22050".
- **3 % stays unexplained.** The 12-05 configuration exactly (11 kHz, 8-bit) reads 23.2 today
  against 24.0 then.
  - `.243` went from DirectX 6.1a to DirectX 7.0 around 12-15 for its Direct3D titles.
  - Quake II refuses an emulated DirectSound driver, so this is the Sound Blaster 16's own
    DirectSound driver.
  - The agent went from 1.101.0 to 1.106.2. The devices are the same as on 12-05.
- **waveOut beats DirectSound by 8 % at 22 kHz** on this DirectX 7 box. It is a launcher
  candidate for `.243`, once someone has listened to it.

**Where the frame goes on the chip** (gated `FX_V2_PROF`, demo1, 804 swaps, 120 skipped; a
`--prof` run is not a timing):

| part | MiniGL + our Glide 2 (`o2_prof`) | 3dfxvgl + our Glide 3 (`o3_prof`) |
|---|---|---|
| the GL layer (3dfx's) | 3dfxgl 33.8 % | 3dfxvgl 21.9 % + **33.2 % code it generates at run time** |
| Quake II's `ref_gl` | 32.2 % | 26.6 % |
| our Glide | 17.1 % (triangle setup 10.7 %, 16-bit texture download 2.1 %, `grTexSource` 0.8 %) | 4.8 % (texture download 1.6 %, `grTexSource` 1.5 %) |
| `quake2.exe` | 10.3 % | 8.8 % |
| `winmm` + `kernel32` | 6.5 % | 4.6 % |

- 3dfxvgl's run-time code sits in two private allocations (bases `00b80000` and `02730000`).
  The vintage SGL source carries the same `__GL_CODEGEN` vertex-shape generator
  (`retro-3dfx/.../SWLIBS/OPENGL/GLIDE3X/GLCORE/VC_CACHE.C`).
- MiniGL runs Quake II 44 % faster than 3dfxvgl here, so the ICD is not the path to tune for
  it.
- The largest share we do not own is the GL layer itself.

### 2026-12-21 (later): the L2 caches only 64 MB of the 128, and `MaxPhysPage=4000` fixes it

**Every row above was taken with Windows handing Quake II memory the L2 does not cache.**

- **The cause.** The Deskpro 2000's 430HX reads `CC[ECE]=0`, so its 256 KB L2 covers only the
  first 64 MB, and Windows 98 hands a fresh allocation the top of memory first.
- **The fix.** `MaxPhysPage=4000` in `SYSTEM.INI` `[386Enh]` keeps Windows inside the cached
  64 MB. Measured with `scripts/fleet/win9x/memlat9x`; detail and revert in
  `docs/machines/192.168.1.243-N5R5L9.md`. The box keeps it.
- **The runs.** Each arm had its own clean boot (`results/batch_20261221-160952_mpp1221a`,
  `-162224_mpp1221b`). Quake II demo1, 640x480x16, MiniGL:

| Glide | sound | 128 MB (as found) | 64 MB, all cached | |
|---|---|---|---|---|
| 3dfx's 3.02.02 kit | off | 27.8 / 27.4 | 29.3 / 29.1 | +5.8 % |
| ours `12edd324` | off | 27.7 / 27.3 | 29.4 / 29.5 | +7.1 % |
| 3dfx's 3.02.02 kit | 22 kHz 16-bit, DirectSound | 23.7 / 22.8 | 25.1 / 25.3 | +8.4 % |
| ours `12edd324` | 22 kHz 16-bit, DirectSound | 23.5 / 23.3 | 25.0 / 25.2 | +7.3 % |

- **Sound off, 29.3-29.5 fps beats every period P166 + Voodoo 2 Quake II demo1 number we
  have:** 26.7 and 25.8, both with sound off or in dispute.
- **The 128 MB column is not one number.** The same cells read 24.85 sound off earlier the
  same afternoon, depending on how much of Quake II's memory landed above 64 MB. This is the
  "3 % unexplained" above, and more.

**The sound paths, measured again on the cached box** (`batch_20261221-164150_snd1221e`;
`-163410_snd1221d` lost its waveOut and sound-off cells to a game line too long for
COMMAND.COM). Our Glide 2, 22 kHz 16-bit:

| sound path | runs | mean | vs DirectSound |
|---|---|---|---|
| DirectSound, secondary buffer (Quake II's default; staged) | 25.2, 25.0 (+ 24.9, 25.1 in snd1221d) | 25.05 | - |
| DirectSound, primary buffer (`s_primary 1`) | 25.7, 25.3 (+ 25.6, 25.7) | 25.6 | +2.1 % |
| waveOut (`s_wavonly 1`) | 25.5, 25.6 | 25.55 | +2.0 % |
| off (`s_initsound 0`) | 29.3, 29.3 | 29.3 | +17 % |

- **The 8 % waveOut lead was the memory lottery, not waveOut.** On the cached box the three
  sound paths sit within about 2 %.
- **What sound costs.** 22 kHz 16-bit costs 14 % of the frame, and that is the game's own
  mixer.
- **The launchers keep DirectSound at 22 kHz 16-bit.** 11 kHz 8-bit was the crackle on
  12-05. `s_primary` and `s_wavonly` trade latency and glitch risk for 2 %, which is not worth
  changing what players hear without someone listening to it first.

### 2026-12-21 (evening): four 3dfx MiniGL builds in Quake II, and ours against 3dfx's Glide again

**Kingpin's MiniGL 1.48 runs Quake II 4.3 % faster than Quake II's own MiniGL.** The library
holds four 3dfx MiniGL builds, and none had been compared on a Pentium.
`results/batch_20261221-165820_mgl1221`: Quake II demo1, 640x480, sound off, the cached box.
Interleaved: pass a in one order, pass b in the reverse order. Each build was staged beside
`quake2.exe` under its own name through `v2run.py --gl-dll` and loaded with `+set gl_driver`.

| MiniGL (where it ships) | md5 | our Glide 2 `12edd324` | 3dfx's 3.02.02 kit | ours vs stock |
|---|---|---|---|---|
| Quake II's own 3dfxgl | `332ee07b` | 29.2 / 29.0 | 29.3 / 29.1 | -0.3 % |
| SiN Gold | `226edb25` | 28.5 / 28.9 | 29.5 / 29.5 | -2.7 % |
| Half-Life, 1.45 | `d3d7c67f` | 29.3 / 29.1 | 29.4 / 29.7 | -1.2 % |
| **Kingpin, 1.48** | **`4cfb7da7`** | **30.5 / 30.2** | **30.6 / 30.6** | -0.8 % |

- **All four advertise the same extensions,** and Quake II takes the same paths with each
  (shared texture palette, SGIS multitexture, swap control). Each run rendered all 688 frames:
  1.48 took 22.6 s and 332ee07b 23.5 s.
- **The renderer strings differ.** 332ee07b prints `3Dfx Interactive Voodoo(tm)`; the other
  three print `3Dfx Interactive Voodoo^2(tm)`.
- **Ignore the batch's `!!! GL_RENDERER` flags.** `v2run.py`'s family check knew only the first
  string, so every staged build was flagged, and every flag is false. The check now accepts
  both (`MINIGL_RENDERERS`, `tests/python/test_v2run_gl_dll.py`). 3dfxvgl's
  `3Dfx/Voodoo2/...` still marks the ICD.
- **Pictures.** At swap 150 all four builds drew the same frame. The only difference was the
  console cursor's blink, 36 pixels: 1.45 and 1.48 caught it on, 332ee07b and SiN's build off.
  The shots at swaps 350, 550 and 750 landed on different demo frames. How many swaps a level
  load makes depends on timing, so a swap number does not name a demo frame. A second batch
  (`plans/mglshot1221.json`: 26 consecutive swaps around 350 and 550 for 332ee07b and 1.48)
  matches frames by content before anything is staged.
- **3dfx's Glide now leads ours by about 1 %.** On the cached box with sound off, stock was
  ahead in all four pairs, by 0.3 % to 2.7 %. The as-found and mpp1221b rows above had ours
  ahead (+1.6 %, +0.9 %), so with 332ee07b this is inside the noise. With the other three
  builds it is not. The open question is which Glide calls the older MiniGLs make that our
  setup serves more slowly; `tc1221` adds three more stock/ours pairs.

### 2026-12-21 (evening): 800x600 is free on `.243`, and what dynamic lights cost

**Quake II runs as fast at 800x600 as at 640x480 on this box.** `results/batch_20261221-171846_q2q1221`:
demo1, our Glide 2 `12edd324` under Quake II's own MiniGL, DirectSound at 22 kHz 16-bit (as
staged), the cached box. Two interleaved passes:

| arm | pass a | pass b |
|---|---|---|
| 640x480 (as staged) | 25.1 | 24.4 |
| 800x600 (`--mode 800x600`) | 25.0 | 25.0 |
| 640x480 + LOD dither (`FX_GLIDE_LOD_DITHER=1`) | 25.0 | 25.3 |
| 640x480, dynamic lights off (`gl_dynamic 0`) | 27.2 | 27.8 |

The warm-up run read 25.2 and the closing run 25.1.

- **The frame is CPU-bound, not fill-bound.** At 800x600 the card fills about 1.4 million
  pixels a frame. At 25 fps that is roughly 36 Mpixel/s, against the Voodoo 2's 90.
  - Quality: 800x600 draws 56 % more pixels for the same speed.
  - The Voodoo launchers stay at 640x480 (`gl_mode 3`). Moving `.243` to 800x600 is a launcher
    change: GAMERES writes no mode for Quake2Win9x, so the launcher is the only writer. It waits
    until someone has looked at `.243`'s monitor at 800x600. These runs scanned it out with
    nobody watching, and the captures are read from the card, not from the screen.
- **Dynamic lights cost about 10 %.** That is a ceiling, not a target: it covers the game
  rebuilding lightmaps, the MiniGL converting them, and our Glide downloading them. The
  profile above puts our Glide's 16-bit download at 2.1 % of the frame.
- **LOD dither is free in speed. Its picture is not judged yet.**
  - Frame 150 is the console during the level load, identical with and without it.
  - The later shots landed on different demo frames, as in the MiniGL batch.
  - The dense-window method of `plans/mglshot1221.json` is the way to compare it.

**Vertex continuation stays off, and our Glide equals 3dfx's under Quake II's MiniGL.**
`results/batch_20261221-173315_tc1221`: the cached box, sound off, MiniGL `332ee07b`, three
interleaved passes (the second reversed).

| Glide 2 | runs | mean | vs 3dfx's |
|---|---|---|---|
| 3dfx's 3.02.02 kit | 29.0 / 29.3 / 29.0 | 29.10 | - |
| ours, plain asm (`12edd324`) | 29.2 / 29.1 / 29.2 | 29.17 | +0.2 % |
| ours, continuation `V2_TRICONT=1` (`5f1df6c4`) | 27.7 / 27.7 / 27.5 | 27.63 | -5.0 % |
| ours, continuation never across a y tie, `=3` (`24b195bb`) | 27.4 / 27.5 / 27.5 | 27.47 | -5.6 % |

- The research bet was that, with memory cached, the setup's bus writes would weigh more and
  continuation would pay. It does not. On a P5 the extra compares cost more than the writes
  they save, cached or not.
- Under the older MiniGL builds 3dfx's Glide stays 0.8-2.7 % ahead (`mgl1221`); `prof1221`
  profiles ours under three of them.

### 2026-12-21 (evening): where `.243`'s frame goes with three MiniGLs, and what LOD dither does

**Profiles** (`results/batch_20261221-175229_prof1221`, our Glide 2 `12edd324`, demo1 640x480,
sound off, `FX_V2_PROF_SKIP=120`; fps here is not a timing, the sampler costs ~8 %):

| MiniGL | MiniGL | Quake II `ref_gl` | our Glide 2 | `quake2.exe` | `winmm` |
|---|---|---|---|---|---|
| Quake II's own `332ee07b` | 37.3 % | 35.5 % | 19.5 % | 3.7 % | 3.4 % |
| Kingpin's 1.48 | 34.7 % | 37.4 % | 20.0 % | 3.6 % | 3.6 % |
| SiN's `226edb25` | 37.2 % | 34.5 % | 21.1 % | 3.6 % | 3.0 % |

- **Our Glide is a fifth of the frame**, and half of that is the asm triangle setup
  (`_trisetup_cull_argb` and its vertex and parameter loops, ~10 %). The 16-bit texture
  download (`__grTexDownload_Default_16_WideS`, Quake II's dynamic lightmaps) is 2.5 %.
- **The `winmm` share is not the timer's cost.** Counted, `timeGetTime` is 0.30 % (`FX_V2_TGT`,
  below).
- The other three quarters are 3dfx's MiniGL and id's `ref_gl`, neither ours. A faster Quake II
  on this box mostly means a faster MiniGL: `voodoo-cleanroom/docs/v2-minigl-plan.md`.

**LOD dither** (`FX_GLIDE_LOD_DITHER=1`, the TMU's `SST_TLODDITHER`; `results/batch_20261221-175632_dithshot1221`):
26 consecutive frames each way, matched by content within each interleaved pair. It moves
12,353 / 15,398 pixels a frame (median of the two pairs), about 4-5 % of the screen. The mean
change over the frame is 0.15 / 0.17 levels, and ~500 pixels a frame move by more than 8: the
mip-level seams turn into a dithered band. It is free in speed (`q2q1221`: 25.0 / 25.3 against
25.1 / 24.4). **The default stays off**, as in 3dfx's Glide, until someone has judged it on
`.243`'s monitor. The video filter may already smooth that band.

### 2026-12-21 (night): the magenta stripes were our Glide's, and are fixed

**Three of the four 3dfx MiniGL builds drew magenta bands over every third frame we captured
over our Glide 2. The fault was ours, in `grLfbReadRegion`, and fork `voodoo2-g3` `9b594e6`
fixes it.** Quake II's own MiniGL was never affected.

![a striped frame (our Glide 2 12edd324, MiniGL 1.48, swap 251) beside the next, clean one](results/20261221-182643_ours148_n/shot_0251.png)

- **What it looked like.** Frames 251, 254 … 272 (with our splash: 359, 362, 365). One
  triangle of Quake II's full-screen damage blend was covered in diagonal magenta and violet
  bands, the HUD had cyan blocks, and the weapon was gone. MiniGL 1.45, 1.48 and SiN's showed
  it in the same frames every run.
- **Whose fault.** Until now 3dfx's Glide could not be photographed. `tools/g2shot` is a
  `glide2x.dll` that forwards every call to 3dfx's 3.02.02 (renamed `G2STOCK.DLL`) and captures
  at the swap the way `FX_V2_SHOT` does. Through it, 3dfx's Glide drew all 32 frames of the same
  window clean (`plans/tgt1221.json`, `results/*_stock148_n`). Our frames otherwise matched
  3dfx's within dither: our swap n is 3dfx's n+1, matched by content.
- **The cause.** The three MiniGLs open Glide with 3 colour buffers and 1 aux (the new
  `grSstWinOpen ok:` trace line). Quake II's own double-buffers. On a Voodoo 2 the third
  buffer's 32-pixel tiles read back swapped, so `grLfbReadRegion` switches the chip to
  "3 colour, 0 aux" (`fbiInit5`) for the read and switches it back afterwards. That register is
  written straight to the chip, not through the command FIFO, and upstream wrote it **before**
  `grLfbLock`'s idle. Whatever was still queued at the swap (the weapon, the damage blend, the
  HUD) was drawn with no depth buffer, and its depth writes landed in colour memory. The
  depth values of a tilted plane, read as RGB565, make diagonal colour bands.
- **The fix.** Glide 2 fences and idles the chip before the allocation changes. Glide 3's copy
  of the read never idled at all: it sets `fifoLfbP` so `grLfbLock` accepts the third buffer,
  and that flag also skips the lock's idle. It now idles before both the change and the read.
- **Who saw it.** A game reads the frame buffer only for a screenshot or `glReadPixels`. In play,
  the cost was one corrupted frame per read of the third buffer (a screenshot key in Kingpin,
  SiN or Half-Life over our Glide). It also spoiled every capture we took of those MiniGLs.

| MiniGL | buffers it opens | striped frames, before (`12edd324`) | after (`79b8644c`, `9b594e6`) |
|---|---|---|---|
| 1.48 (Kingpin) | 3 colour + 1 aux | 8 of 32 | **0 of 32** |
| 1.45 (Half-Life) | 3 colour + 1 aux | 3 of 26 | **0 of 32** |
| SiN's (`226edb25`) | 3 colour + 1 aux | 3 of 26 | **0 of 32** |
| 3dfx's 3.02.02 under 1.48, through `g2shot` | | 0 of 32 | |

After the fix, 30 of 31 frames match 3dfx's frame n+1 within a few pixels. In the remaining
one, the differences sit inside a blood spray, and Quake II places its particles at random.

- **Controls** (`plans/lfb1221.json`). Quake II's own MiniGL over the fixed Glide traces
  `2 colour buffer(s), 1 aux`. Its frames match 3dfx's (through `g2shot`) with a median of 0
  pixels more than 8 apart (max 333, the particles).
- **3dfx's ICD (`3dfxvgl`) over our Glide 3** also double-buffers (`2 colour buffer(s), 1 aux`),
  so its triple-buffer path is not exercised on `.243`. Its frames before (`22282f3f`) and after
  (`318596e2`) the idle are the same: 0 pixels more than 8 apart in all 29 matched frames. The
  idle closes the race without changing a frame.
The repo keeps the frames cited here. All 602 frames of the evening's runs are on the dev host
in `~/.retro-fleet/v2-evidence/2026-12-21/<run>/` (109 MB).
Tests: `tests/python/test_voodoo2_glide_fixes.py` (`test_glide2_read_region_*`,
`test_glide3_read_region_*`, `test_both_opens_trace_*`) and `tests/python/test_g2shot.py`.

### 2026-12-21 (night): both Quake II trees in the library now ship MiniGL 1.48

**Quake2Win9x and Quake2Complete now carry Kingpin's 3dfx MiniGL 1.48 as their `3dfxgl.dll`, in
place of Quake II's own `332ee07b`. Run as the staged launcher runs it, with DirectSound at 22
kHz, it is 1.2 % faster on `.243`, and every 1.48 run beat every 332ee07b run.**

- **The staging.** `scripts/fleet/stage-win9x.py` pins the file (`Q2_MINIGL`, md5 `4cfb7da7`,
  copied from `Games-Library/Kingpin`). `--only Quake2Win9x --only Quake2Complete` wrote both
  copies, and each was read back through `/mnt`. Only the two Win9x Voodoo launchers load it.
  They need the `glide` capability and Win9x, so no XP box uses it.
- **Proven through GAMESYNC, not by hand.** `.243` was re-synced (RESET + START):
  `state=done`, 179 titles copied and 48 gated (all 227 library titles), 0 failed files. Both
  trees on the box then read `4cfb7da7`. Quake II's game-local Glide was still ours,
  `79b8644c`. The first attempt planned 30 GB, because `MaxPhysPage=4000` had given the box a
  new gate profile hash with no verdicts published; that is fixed and written up in
  [`docs/machines/192.168.1.243-N5R5L9.md`](../../docs/machines/192.168.1.243-N5R5L9.md).
- **The timing** (`plans/ship148_1221.json`, `results/batch_20261221-200327_ship148_1221`):
  demo1 640x480x16, our Glide 2 `79b8644c`, the launcher's sound. 332ee07b was staged as
  `mgl332` through `--gl-dll`; the cells ran o n n o o n after a warm-up.

| MiniGL | runs | mean |
|---|---|---|
| Quake II's own `332ee07b` | 25.2 / 25.4 / 25.3 | 25.3 |
| **Kingpin's 1.48 `4cfb7da7`** (the tree's own, as staged) | **25.7 / 25.6 / 25.5** | **25.6** |

- **Sound takes most of the lead.** With sound off, 1.48 saved 1.4 ms a frame (`mgl1221`,
  +4.3 %). With the launcher's DirectSound it saves 0.5 ms (+1.2 %). Why the saving shrinks is
  not known.
- **The picture.** Over the fixed Glide, 1.48's frames 245-276 matched Quake II's own MiniGL
  frame for frame: median 0 pixels more than 8 apart, at most 11 of 307,200.
- **The renderer string** is `3Dfx Interactive Voodoo^2(tm)`. `v2run.py`'s `RENDERER_OF`
  expects it for `3dfxgl`, so a tree still on 332ee07b (`Voodoo(tm)`) is flagged as unsynced.
- **To undo it:** remove `"3dfxgl.dll": Q2_MINIGL` from both specs in `stage-win9x.py`, put
  Quake II's own file back from `Files/Games/Windows XP/Quake II v3.20/3dfxgl.dll` (`332ee07b`,
  the original media) with `sharewrite.py`, and re-sync `.243`.
- Tests: `tests/python/test_stage_win9x.py`
  (`test_both_quake2_trees_carry_kingpins_minigl_1_48`), `tests/python/test_v2run_gl_dll.py`
  (`test_quake2s_own_minigl_is_1_48_and_says_voodoo2_tm`) and
  `tests/python/test_v2run_proves_its_driver.py`.

### 2026-12-21 (night): GLQuake's MiniGL is 1.48 too, and the picture check that needed a control

**`Quake1\VOODOO\OPENGL32.DLL` is now the same MiniGL 1.48 (`4cfb7da7`) in place of Quake II
3.20's `332ee07b`. GLQuake runs 2.7 % faster in demo1 and 1.7 % in demo2 on `.243`, and every 1.48
run beat every 332ee07b run. The frames are the same.**

- **The timing** (`plans/glq148_1221.sh`, `results/glq148_1221/`): GLQuake 0.97 as `Q1V640.BAT`
  runs it, 640x480x16 with its own sound, over 3dfx's system Glide 2 3.02.02 (GLQuake has no
  game-local Glide). The runs went w o n n o o n. An "n" arm staged 1.48 through the new
  `glquake_win9x_bench.py --stage OPENGL32.DLL=...`, which keeps the original outside the repo
  and puts it back afterwards. Every n arm read back `332ee07b`, `ok: true`
  (`results_n*.json` `game_local_after`). `--expect-renderer` would have failed any run whose
  GL_RENDERER was not the MiniGL meant.

| MiniGL | demo1 | demo2 |
|---|---|---|
| Quake II 3.20's `332ee07b` (the folder's) | 49.9 / 50.1 / 50.4 = **50.1** | 51.3 / 51.5 / 51.1 = **51.3** |
| **Kingpin's 1.48 `4cfb7da7`** | 51.7 / 51.5 / 51.2 = **51.5** | 52.1 / 52.2 / 52.2 = **52.2** |

- **The picture needed a control, because a GLQuake timedemo is not frame-deterministic.**
  `q1shots.py` (new) stages our Glide 2 (`79b8644c`) beside `GLQUAKE.EXE` for one run, writes
  frames through `FX_V2_SHOT`, and compares runs (`compare --window N`).
  - First two runs (`shots/`): median 8,291 pixels apart per frame, 55,917 at most. The
    console sat at a different height in frames 60-62, and the ammo counter read 52 against 53.
  - Each MiniGL run twice (`plans/glq148_shots2_1221.sh`, `shots2/`): stock against stock
    differed MORE (median 32,511) than stock against 1.48 (6,279-29,690). Quake moves entities
    by real frame time, so frame N is a different moment in every run.
  - With the game's clock fixed (`+host_framerate 0.02 +con_notifytime 0`,
    `plans/glq148_shots3_1221.sh`, `shots3/`), all four runs show the same view. Walls, ceiling,
    weapon and HUD are pixel-identical between the MiniGLs. Particles differ, because Quake
    places them at random. A floor seen at a grazing angle speckles in the same region and
    density between two runs of ONE MiniGL as between the two MiniGLs, and its mean brightness
    is the same in all four (25, 18, 11). In frames where the runs' game state matched (195,
    196, 204, 205, 207, 890), 1.48 and 332ee07b were 6-34 pixels apart out of 307,200.
  - Medians: stock/stock 11,367, 1.48/1.48 8,885, stock/1.48 3,847 and 2,092
    (`shots3/cmp_*.json`). `shots3/residual.json` counts the pixels that differ in both
    stock/1.48 pairs and in neither same-MiniGL pair: median 320 a frame. The rest is the
    grazing floor in frames 899-902, which moves between runs of one MiniGL too.
  - The repo keeps frames 200, 898 and 900 of the four `shots3` runs and three comparison sheets
    (`sheets/`). All 306 frames are on the dev host in
    `~/.retro-fleet/v2-evidence/2026-12-21/glq148_1221/` (md5-checked copy).
- **The staging.** `stage-win9x.py` pins the file once (`MINIGL_148`; `Q2_MINIGL` is the same
  object). `--only Quake1` wrote `VOODOO/OPENGL32.DLL` and the new `Q1V640.BAT` text, each read
  back through `/mnt`. The mission-pack launchers (`-hipnotic`, `-rogue`) use the same folder and
  so get it too.
- **To undo it:** drop `"VOODOO/OPENGL32.DLL"` from `QUAKE1["copies"]` and put `332ee07b` back
  from `Files/Games/Windows XP/Quake II v3.20/3dfxgl.dll` with `sharewrite.py`.

### 2026-12-21 (night): Hexen II's MiniGL is 1.48 as well, 15-17 % faster

**`HexenII\VOODOO\OPENGL32.DLL` is now MiniGL 1.48 (`4cfb7da7`) in place of Quake II 3.20's
`332ee07b`. On `.243`, GLH2.EXE runs demo1 17 % faster and demo2 15 % faster, and every 1.48 run
beat every 332ee07b run. The frames are the same.** That is a much larger gain than GLQuake's +2.7 %.

- **The timing** (`plans/glh148_1221.sh`, `results/glh148_1221/`): GLH2.EXE as
  `Play Hexen II - Voodoo.bat` runs it, 640x480x16, `-heapsize 32768 -nocdaudio`, its own sound,
  over 3dfx's system Glide 2 3.02.02. The arms ran w o n n o o n. Each "n" arm staged 1.48 with
  `glquake_win9x_bench.py --stage` and put the original back; `--expect-renderer` checked each
  arm's GL_RENDERER (1.48 reports "...Voodoo^2(tm)", 332ee07b "...Voodoo(tm)").

| MiniGL | demo1 (668 frames) | demo2 (2,111 frames) |
|---|---|---|
| Quake II 3.20's `332ee07b` (the folder's) | 24.1 / 25.0 / 25.0 = **24.7** | 20.1 / 20.2 / 20.0 = **20.1** |
| **Kingpin's 1.48 `4cfb7da7`** | 29.0 / 28.9 / 28.9 = **28.9** | 23.1 / 23.2 / 23.1 = **23.1** |

- **The picture** (`plans/glh148_shots_1221.sh`, `results/glh148_1221/shots_fixed/`): four
  runs of demo2 with the game clock fixed (`+host_framerate 0.02`): 332ee07b, 1.48, 332ee07b,
  1.48. Each run had our Glide 2 staged beside GLH2.EXE so `FX_V2_SHOT` could write frames
  195-207 and 890-910.
  - Fixing the clock does not make Hexen II repeat itself. One MiniGL against itself differed
    by a median of 55,085 pixels a frame (332ee07b) and 49,547 (1.48); the two MiniGLs, 66,900
    and 67,239.
  - The difference is the same kind of difference. There is no colour bias: the mean per-channel
    difference is under 0.8 levels in every pair. The status bar differs by a median of 3,457-3,716
    pixels between runs of one MiniGL and 3,675-3,927 between the two, because it animates.
  - The difference images have the same block pattern in both kinds of pair. The blocks are
    Hexen II's lightmaps, whose light styles animate with game time, and the menu's spinning
    cursor. The menu is up during this demo. `shots_fixed/f200_stock_m148_and_diffs.png` shows
    frame 200: 332ee07b, 1.48, and below them each one's difference from the other 332ee07b run,
    amplified six times.
  - At frame 200 the two MiniGLs differ less than two runs of 332ee07b do (mean |d| 1.69 against
    1.79). At frame 900, a moving scene, they differ more (3.91-4.04 against 3.37-3.47), with the
    same pattern.
  - The repo keeps frames 200 and 900 of the four runs. All 128 frames, and the 32 of an earlier
    check whose clock was not fixed (`shots/`), are on the dev host in
    `~/.retro-fleet/v2-evidence/2026-12-21/glh148_1221/` (copy checked with `diff -r`).
- **The staging.** `stage-win9x.py` gained `HEXENII`: the `MINIGL_148` pin as
  `VOODOO/OPENGL32.DLL`, and `Play Hexen II - Voodoo.bat`. The hand-staged launcher failed the
  COMMAND.COM check: its REM lines held parentheses and a percent-tilde. The generator's text has
  the same 26 command lines and rewritten REM lines. Both files were written with `--only HexenII`
  and read back through `/mnt`; `--check` reports both current.
- **To undo it:** drop `"VOODOO/OPENGL32.DLL"` from `HEXENII["copies"]` and put `332ee07b` back
  from `Files/Games/Windows XP/Quake II v3.20/3dfxgl.dll` with `sharewrite.py`.
- Tests: `tests/python/test_stage_win9x.py` (`test_glquakes_voodoo_folder_carries_the_same_minigl_1_48`),
  `tests/python/test_glquake_win9x_bench.py` (the `--stage` save/restore, a part-way failure
  restoring everything, Hexen II's `DATA1` log, and the Quake II check accepting both MiniGL
  builds) and `tests/python/test_q1shots.py`.

### 2026-12-22: Half-Life in OpenGL, Glide and Direct3D - the staged launcher stays

**Half-Life 1.1.0.8 keeps its Voodoo launcher as staged: `hl.exe -gl -gldrv 3dfxgl.dll`, the
tree's MiniGL 1.45 (`d3d7c67f`) over 3dfx's system Glide 2, 640x480x16. The three GL paths
measured no different in speed, and the staged one draws the best picture, so the library does
not change.** An adversarial review re-derived the work the same day and accepted no library
change. Write-up, method and evidence: [`results/hl1222/README.md`](results/hl1222/README.md).
Runner `hlrun.py`, batches `hlbatch.py`, tree check `hlverify.py`, tests
`tests/python/test_v2run_hl.py`.

- **The runs.** Each figure is one `timedemo` of our own demo (`v2hl1.dem`, the c0a0 tram ride,
  1,102 frames) on the cached box.
  - Renderer only (ro) is `-nosound` plus `FX_GLIDE_SWAPINTERVAL=0`. As played (ap) is the
    launcher's sound and vsync.
  - Arm a ran in all three batches (`h1vp`, `h2` as x, `h4` as v).
  - The demo is ours, so these numbers do not compare with the 1998-99 reviews' figures.

| arm | ro fps | ap fps | picture against a (like frames) |
|---|---|---|---|
| **a: MiniGL 1.45 over 3dfx's Glide (staged)** | 25.602, 25.436, 25.661, 25.459, 24.944, 25.536 = **25.44** | 19.567, 20.347, 19.647, 20.545, 19.517, 19.540 = **19.86** | the reference: smooth white light glows, 4x4 dither |
| b: Kingpin's MiniGL 1.48 (`4cfb7da7`) over 3dfx's Glide | 25.328, 25.381 = 25.35 | 19.973, 20.559 = 20.27 | **worse**: glows banded and orange-brown (median 2, worst 732 of 307,200 px) |
| c: MiniGL 1.45 over our Glide 2 (`79b8644c`) | 25.147, 25.229 = 25.19 | 19.922, 20.520 = 20.22 | **worse**: 2x2 dither, glows banded and warm (median 22, worst 601) |
| d: `-d3d` | not timed | not timed | draws on the Cirrus 2D card (`cirrusmm.dll`), not the Voodoo 2: under 0.74 fps |
| e: software (`sw.dll`) | 10.030, 10.006 = 10.02 | 8.371, 8.582 = 8.48 | point-sampled texels, 8-bit banding, no filtering |
| a at 800x600x16 | 25.555, 25.466 = 25.51 | 19.611, 19.499 = 19.56 | as a, finer polygon edges |

The picture bar is the Quake II one above: median 0 and at most 11 of 307,200 pixels more than
8 apart. 1.45 was not run against itself in GL, so that noise floor is borrowed.

- **Speed: no measurable difference between the GL paths.** By the rule that moved Quake,
  Quake II and Hexen II (every run of one arm above every run of the other, in both
  conditions), no Glide arm is faster.
  - 1.45 led 1.48 and our Glide on both renderer-only runs of each batch, by 0.2 % and 0.9 %
    at the closest. Two runs against two land in a named order by chance one time in six.
  - As played, the staged arm had the lower mean both times (1.48 +1.5 %, ours +0.6 %).
  - The six as-played runs of a spread over 5.2 % of their mean, more than three times the
    largest difference between two GL arms' means in one batch.
- **The picture decides, for 1.45.** 1.48's glows band into warm contour stripes, and so do
  our Glide's as it ships. That also overrides the design's tie-break toward one MiniGL 1.48 pin
  for Quake, Quake II, Hexen II and Half-Life.
- **Software is 2.5x slower, and Direct3D never reaches the card.** `hw.dll` calls
  `DirectDrawCreate(NULL, ...)`, the primary display, which on `.243` is the Cirrus. Valve's
  readme says the same.
- **800x600 cost nothing and is not adopted (decision 12, the user's).**
  - The P166 is the limit, as in Quake II.
  - Nobody has seen 800x600 on `.243`'s monitor.
  - The launcher is shared by Half-Life, TFC and DMC, and gated on `glide`, which admits any
    present 3dfx card with a driver. A Voodoo 1 with 2 MB of framebuffer cannot hold
    800x600x16 with two buffers and Z (2.88 MB).
  - If the user approves it after the monitor check, it ships as an additional "Half-Life -
    3dfx Voodoo 800x600" shortcut with its own `.reg`, generated in `stage-win9x.py` as Quake's
    `Q1V800.BAT` is. The 640x480 launchers and `HLV9X.REG` stay.
- **Our Glide is not deployed for Half-Life (decision 11).** *Overridden on `.243` on
  2026-12-28 by the user's "all applicable installed games": `cff8df2d` is now game-local in
  `E:\GAMES\HalfLife1` there, with the residual below carried into the record
  (`results/deploy_all_1228/`). The library rule at the end of this list is unchanged.*
  - It is not faster. Its default dither was 2x2 with no blend dither-subtraction, where
    3dfx's kit draws 4x4: `gpci.c` read `SSTH3_ALPHADITHERMODE` (any value but 3, and unset) as
    `disableDitherSub`, and `grDitherMode` then picked `SST_DITHER2x2`.
    - **Fixed in fork `eb967c4`** (next section): its dither is 3dfx's in every test scene, and
      its glows match 3dfx's in the two crops measured.
    - That build is deployed for Quake II only (2026-12-22 20:07). Its Quake II pictures
      still miss the lane's bar, by far less than the build it replaced. At three lights in
      Half-Life it departs where `79b8644c` does not, so this reason alone would not reopen
      decision 11.
    - Its successor `cff8df2d` (2026-12-23, deployed for Quake II only as well) draws Quake II's
      frames exactly as 3dfx's do. In Half-Life its worst shots still differ from 3dfx's more
      than 3dfx's own runs do (`results/iter1222/apply/APPLY.md`), so decision 11 stands.
  - With `SSTH3_ALPHADITHERMODE=3` the glows came out smooth and white (median 3, worst 319):
    close, but not under the bar. Its speed was not measured.
  - **A live `glide2x.dll` - ours or anyone's - never goes into `HalfLife1`.**
    - The game folder is searched before SYSTEM, so it would bind both `3dfxgl.dll` copies on
      every box with the title.
    - Our Voodoo 2-only Glide would break all three Voodoo shortcuts on any other 3dfx card.
    - NT boxes would reach it through the "3Dfx Mini Driver" option and through `hl.exe`'s own
      `glide2x` probe.
    - GAMESYNC never deletes it, and it breaks `stage-fleetres.py`'s INERT NAMES rule.

Found on the way (detail in the results README):
- **The demo carries a 400x300 view.** The software renderer recorded it at 400x300, and
  `hw.dll` (GL and Direct3D) draws into the recorded `ref_params.viewport`. Played as recorded,
  every GL frame was a 400x300 corner of the screen. `hlrun.py` now plays a per-run copy with
  the viewport rewritten to the run's mode. GL batches before 13:44 are superseded; speed was
  the same either way.
- **Half-Life faults at quit on `.243`, in every renderer.** "Invalid page fault in module
  KERNEL32.DLL at 0167:bff9dfff" came up in 26 of 60 runs, always after the fps line and the
  config write. The staged path (1.45 over 3dfx's Glide, 640x480) faulted in 4 of its 14
  quits with the rewritten demo, and at 800x600 in 5 of 6.
  - bff9dfff is the `int3` after kernel32's own `push 0; push 0; push 1; push C0000005h;
    call bff767d3`, the call that re-raises an access violation. So the dialog does not name
    the code that faulted.
  - The cause is not found. It is an open defect of the staged launcher on `.243`.
  - The runner closes the dialog with its own Close button, and runs `glreset9x` after a GL
    fault.
- **Gamma is not in any frame**, because the captures read the framebuffer before the gamma
  table.
  - `hw.dll`'s `QGL_Init` sets `SSTV2_GAMMA`, `SST_GAMMA` and `SSTH3_GAMMA` to 1.0 only when its
    second argument contains `3dfxgamma`. Nothing here supplies that string, so each Glide
    should apply the 1.30 that `.243` keeps in its registry.
  - That is not confirmed at the monitor, and our Glide's ramp was not compared with 3dfx's.
- **MiniGL 1.48 special-cases `hl.exe` and `heretic2.exe`** (`GetModuleFileNameA`, flag
  `0x10021c78`). For them it closes Glide when the window loses the focus and reopens it on
  regaining it, where other programs get `grSstControl`. Its tests of the flag in
  `glBegin`/`glEnd` are dead code, so the flag does not change what it draws. Its only Glide
  import beyond 1.45's is `grTexMaxAddress`. So arm b is 1.48 as `hl.exe` really gets it.
- **Two host services were not held off.** `deployhold.py` holds only `retro-autodeploy`.
  `retro-gameindex` (every 5 minutes) and `retro-chat-daemon` (every ~10 minutes) touched
  `.243` inside 10 of the 28 timed demos for certain and up to 20 possibly, with no arm bias
  visible (`results/hl1222/host_contacts.json`). Hold them off too for the next timed run.
  - Since 2026-12-22 `deployhold.py` holds `retro-gameindex` too.
  - `retro-chat-daemon` is still not held, by decision (review of 2026-12-23, R2 4). It is
    a shared service with no hold support, and stopping it while Win98 agents are connected is
    what CLAUDE.md forbids (the Win98 RST crash). Its contacts are the same for every arm.
    `v2batch.py` records them instead: `summary.json` `host_contacts` (the journal lines
    naming the host, per cell). A contact inside a timed cell is evidence to weigh, not a
    refusal.
- **The box was put back.** The tree matches the library (`verify_after.json`), SYSTEM's
  Glide is the kit's, the Valve registry settings read as before, and no dialog is up.

### 2026-12-22 (evening): the dither fix - 3dfx's dither in every test scene, not yet 3dfx's picture in the games

**Deployed for Quake II on 2026-12-22 at 20:07** (`f469ceea`, replacing `79b8644c`). The
Apply stage did not deploy it, because Quake II's pictures still miss the lane's bar. The
coordinator deployed it anyway: the build it replaced misses the same bar by far more (median
15,313 px against 127), and it is no slower. The records are
[`results/dither1222/README.md`](results/dither1222/README.md) (the black-box test and the deploy
decision) and [`results/dither1222/MEASURE.md`](results/dither1222/MEASURE.md) (the games).

**What 3dfx's Glide does** (3.02.02, Glide 2 and Glide 3 alike). This was learned black-box with
our own `tools/v2dither`; nothing of 3dfx's was disassembled. It does what the application asks:
- `GR_DITHER_4x4` draws 4x4 with alpha-blend dither subtraction;
- `GR_DITHER_2x2` draws 2x2 without it;
- `GR_DITHER_DISABLE` draws no dither;
- `grSstWinOpen` asks for 4x4.

**What ours did:** 2x2 without subtraction for every request. Only `SSTH3_ALPHADITHERMODE=3`
(Glide 2) or `FX_GLIDE_NO_DITHER_SUB=0` (Glide 3) forced 4x4. Quake II and Half-Life keep 4x4,
so their frames got 2x2 dither where 3dfx's draw 4x4, and their blends lost the dither
subtraction.

**The fix:** fork `voidsstr/retro3dfx-glide`, branch `voodoo2-g3-dither`, commit `eb967c4`.
- It is one commit on `9b594e6`, pushed on 2026-12-22 and not merged into `voodoo2-g3`.
- `swlibs/fxmisc/v2dither.h` decides the dither bits from the request, as 3dfx's Glide does.
- Both environment variables stay as explicit overrides with their old meanings.
- Candidates: glide2x `f469ceea` (the asm build, the variant deployed for Quake II) and glide3x
  `029ae06c`.

Pixels of 307,200 differing from 3dfx's Glide 2 frame of the same scene (`V2DITH.EXE`, 640x480).
The full 22-run table is in the results README:

| Glide | build | environment | no call | 4x4 | 2x2 | DISABLE |
|---|---|---|---|---|---|---|
| 3dfx 2 and 3 | 2.56.00.0459 / 3.03.00.0670 | unset | 0 | 0 | 0 | 0 |
| ours 2 | `79b8644c` (deployed) | unset | 106,890 | 106,890 | 0 | 0 |
| ours 3 | `318596e2` | unset | 106,890 | 106,890 | 0 | 0 |
| ours 2 | `f469ceea` (candidate) | unset | **0** | **0** | **0** | **0** |
| ours 3 | `029ae06c` (candidate) | unset | **0** | **0** | **0** | **0** |
| ours 2 | `f469ceea` | `SSTH3_ALPHADITHERMODE=3` | 0 | 0 | 106,890 | 0 |
| ours 3 | `029ae06c` | `FX_GLIDE_NO_DITHER_SUB=1` | 106,890 | 106,890 | 0 | 0 |

**Speed:** Quake II `demo1`, 688 frames, A = `79b8644c` and B = `f469ceea`, run alternately.

| condition | A runs | A mean (spread) | B runs | B mean | B >= A mean - A spread? |
|---|---|---|---|---|---|
| sound (DirectSound 22 kHz, as the launcher) | 25.7, 25.7, 25.9, 25.2 | 25.625 (0.7) | 25.8, 25.8, 25.5, 25.0 | 25.525 | yes (25.525 >= 24.925) |
| renderer only (`s_initsound 0`) | 29.7, 30.1 | 29.90 (0.4) | 29.7, 29.9 | 29.80 | yes (29.80 >= 29.50) |

B is not slower, and not faster either: the arms differ by 0.1 fps, one step of Quake II's
timer.

**Pictures:** pixels of 307,200 differing from 3dfx's frame by more than 8 in a channel. The
lane's bar is median 0 and at most 11.

| | A `79b8644c` | B `f469ceea` | 3dfx against itself |
|---|---|---|---|
| Quake II, fixed frame clock, 28 frames (our n against 3dfx's n+1) | median 15,313, max 48,106 | median **127**, max **605**; within 11 in 3 frames | 0 in all 32 |
| Half-Life, 24 frames (`host_framerate 0.04`) | median 26.5, max 615 | median **2.5**, max **340** | median 2, max 77 |
| Half-Life glow crops f360 and f420 | 57 and 272 | **0 and 0** | 0 and 0 |

- **Quake II:** B removes 99 % of the difference. The world, the HUD and the full-screen blends
  are now exact.
- **What is left in Quake II is not dither.** It is one 565 step, almost always down in red and
  green, on vertex-coloured models and particles only.
- **Half-Life:** B is close to 3dfx's run-to-run floor except in frames 419-421 (328-340 against
  61-77). There are two parts:
  - runs of lit wall pixels at the right edge, where A departs more than B;
  - three lights where only B departs: up to 66 px, gaps up to 32, darker in red on average.
- The causes of both are not known.

**Deploy decision (the Apply stage's four gates):**
- Gates 1-3 held:
  - the review's blocker (the unpushed branch) is fixed;
  - the black-box match is pixel for pixel;
  - B is not slower.
- **Gate 4 failed:** "the pictures are within the bar where the old default was not". B misses
  the bar in Quake II, where 3dfx meets it against itself.

So nothing changed on `.243`.

When the residual is found, the deploy is `tools/deploy_glide243.py
results/dither1222/out/glide2x_v2.dll --expect-now 79b8644c`. Adopting the fix also means:
- fast-forwarding the fork's `voodoo2-g3` to `eb967c4`;
- moving `V2_PIN`;
- rebuilding `out/`.

The results README lists all of it under "Deploy decision".

**Tests:**
- `tests/native/test_v2dither.c`;
- `tests/python/test_voodoo2_dither.py`: the source at `eb967c4`, and the old decision at
  `9b594e6`;
- `tests/python/test_voodoo2_dither_measure.py`: every number above, recounted from the
  committed frames and run records.

### 2026-12-22/23: the unpacked colour - 3dfx's Quake II picture exactly, and faster (iter1222)

**Deployed for Quake II on 2026-12-23 at 01:07** (`cff8df2d`, replacing `f469ceea`). The
records are [`results/iter1222/README.md`](results/iter1222/README.md) (Build: the cause, the
black-box test), [`results/iter1222/MEASURE.md`](results/iter1222/MEASURE.md) (the first
candidate in the games) and [`results/iter1222/apply/APPLY.md`](results/iter1222/apply/APPLY.md)
(the review's fixes, the gate, the deploy).

**What 3dfx's Glide does**, learned black-box with our own `tools/v2iter`: it hands the chip each
vertex colour as the application's float, fraction and all. Ours packed R, G, B and A into one
32-bit word per vertex first, which dropped the fraction of R, G and A and rounded B. So our
vertex-coloured models and particles came out one 565 step off. That was the residual the dither
fix left (median 127 px > 8 of 307,200, max 605).

**The fix:** fork `voidsstr/retro3dfx-glide`, branch `voodoo2-g3-iter`, two commits on
`eb967c4`, pushed on 2026-12-23:
- `3184842` builds Glide 2 cvg with the packed colour off. Alone it drew 3dfx's pictures but was
  3-5 % slower: every coloured triangle went through the generic setup proc (glide2x
  `593e9493`, never deployed).
- `e2706dd` gives the unpacked colour setup procs of its own again (glide2x `cff8df2d`).
  `V2_UNPACKPROCS=0` builds the generic proc, byte-identical to `593e9493`.

**Result on `.243`:**
- Equal to 3dfx's Glide in every black-box scene: v2iter 3, 21 of 21 frames, points and lines
  with out-of-range colours included; v2dither, 6 of 6.
- Quake II, fixed frame clock: 0 px off 3dfx's frames in all 28 (the lane's bar: median 0, at
  most 11 px > 8).
- Quake II demo1 speed, four arms interleaved:
  - with sound: 26.025 fps, against 25.700 for `f469ceea`, 24.750 for `593e9493` and 26.350
    for 3dfx's own Glide;
  - renderer only: 30.200, against 29.900, 29.050 and 30.400.
- Half-Life (not deployed there): replaying a 3dfx-recorded call stream, `cff8df2d` draws 3dfx's
  picture exactly. In a game run its median shot is 1 px > 8 off 3dfx's (two 3dfx runs: 1.5-2.5),
  but its worst is 271 px, where two 3dfx runs differ by at most 53-77. Two 3dfx runs of the same
  demo get different lightmaps, so the game's calls vary from run to run. Why the run beside our
  DLL varies more is open.

**Tests:**
- `tests/python/test_voodoo2_iter.py`: the source at the pin, and the black-box frames;
- `tests/python/test_voodoo2_iter1222_measure.py` and `tests/python/test_voodoo2_iter1222_apply.py`:
  every number in MEASURE.md and APPLY.md, recounted from the committed records.

## Results in the VM (86Box, not the chip)

Quake II 3.20 demo1, 640x480x16. Each row is one VM boot; VM fps is an
emulator's fps, useful only against the other arm in the same table.

| path | Glide | fps |
|---|---|---|
| MiniGL | stock 3dfx glide2x | 33.4 |
| MiniGL | ours (`efd5787`, with frame captures: not a timing) | 34.5 |
| MiniGL | ours (`efd5787`) | 33.7 |
| 3dfxvgl | stock 3dfx glide3x | 36.4; later 36.2 / 36.0 / 34.8 and 36.0 / 35.7 |
| 3dfxvgl | ours before the packed-colour fix | stopped at the first triangle |
| 3dfxvgl | ours with the fix (`be6b321`) | 33.1 / 33.1 / 33.3 (32.1 with frame captures, not a timing) |
| 3dfxvgl | ours with COMMAND_TRANSPORT (`26547be`) | 35.8 / 35.7 / 34.9 / 35.1 |
| MiniGL | stock 3dfx glide2x (2026-12-20, interleaved with the next three) | 34.7 / 33.4 / 33.6 |
| MiniGL | ours, plain asm (`7ab0eb3`) | 33.5 / 33.7 / 33.7 |
| MiniGL | ours, vertex continuation `_tc` | 33.0 / 32.0 / 33.6 |
| MiniGL | ours, vertex continuation `_tcs` | 32.6 / 32.8 / 34.5 |

## Image quality — what is and is not proven

The Voodoo 2 output filter blends neighbouring pixels only when they differ by
less than `videoFilterRgbThreshold`. One RGB565 dither step is 8/4/8 in 8-bit
terms, and 3dfx's shipped default 0x080408 sits exactly on it. 0x180c18 smooths
dither and shallow gradients and leaves real texture edges. **There is no
capture of the analog output**, so this has not been judged by eye yet;
`SSTV2_VIDEO_FILTER_THRESHOLD=0x080408` restores 3dfx's value for an A/B, and
the same variable works with the stock 3.02.02 Glide.

## Known issues

- **Fixed 2026-12-23: Quake II's pictures differed from 3dfx's by one 565 step** on
  vertex-coloured models and particles (median 127 px of 307,200 more than 8 off, max 605, after
  the dither fix). The cause was the packed vertex colour. `cff8df2d` (fork `e2706dd`, deployed
  2026-12-23 01:07) draws all 28 fixed-clock frames as 3dfx's do. Details: `results/iter1222/`.
- **Fixed on the host 2026-12-24, not yet on `.243`: our `grLfbReadRegion` dropped the last
  column of some reads** (found 2026-12-23). With three colour buffers, reading the third, a region
  that starts part-way into a 64-pixel (128-byte) group and ends in its second half got one pixel
  short a row: x 608, width 32 got 31. 3dfx's Glide returns all 32. Whole-width reads (the games'
  screenshots) were never affected. The cause was one term in 3dfx's source,
  `end - kTileSize - sizeof(FxU16)`, in the Glide 2 and the Glide 3 cvg trees. Fork
  `voodoo2-g3-lfbread` (`efde34c`) removes it.
  - On the host, every (x, width) of a 1024-pixel row is right: 1,049,600 reads, where the deployed
    source gets 48,640 wrong (`tests/python/test_voodoo2_lfbread.py`).
  - The candidate is the running `cff8df2d` plus one byte (`dc305adb`).
  - Still owed: the v2play replay on `.243`. Details: `results/lfbread1224/`.
- **The unpacked colour also changed the AA paths (`grAADraw*`) and the polygon paths
  (`grDrawPolygon*`), and those are untested.** Quake II and Half-Life call neither: a whole
  timedemo of each draws only `grDrawTriangle`. Points and lines are tested.
- **The fork's `Makefile.DJ`, `Makefile.win32` and `Makefile.linux` still build Glide 2 cvg with
  the packed colour.** The lane builds only with `Makefile.mingw`.
- **Quake II never hung on exit after a timedemo. The bench never asked it to quit**
  (found 2026-12-20). Retail 3.20's `SV_Map` sets `nextserver` to "" for any map
  name without a `+`, and `demomap` goes through `SV_Map`. So the `set nextserver
  "quit"` that `bench.cfg` wrote BEFORE `demomap` was gone by the end of the demo.
  The server ran `killserver` ("Server was killed." in `qconsole.log`), and the
  game sat at its console. The fallback's TILDE then started the demo loop (`d1`),
  because on a disconnected client TILDE runs `d1` instead of opening the console.
  - The V5 lane had found the same thing on 2026-09-25 (`v56k_bench.Quake2.bench_cfg`).
    Both Win9x tools (`v2run.py`, `glquake_win9x_bench.py`) now set it after
    `demomap`, and their fallback types `quit` before any TILDE.
  - Measured in the W98BUILD VM: the log now ends `==== ShutdownGame ====` and
    `quake2.exe` exits by itself, with sound off and at 22 kHz
    (`results/20261220-0155*`, `-0156*`). **Proven on `.243` on 2026-12-21**: 44
    consecutive runs in four batches (15 + 9 + 10 + 10), every one ending by itself, with no reboot
    between them.
  - A kill still leaves DirectSound and the CPU worse (fps 25 → 16.6, then
    "Initializing DirectSound" hangs). So a run whose `results.json` carries the
    kill note still needs a reboot of `.243` (`scripts/fleet/safe-reboot.py`)
    before the next batch.
  - Test: `tests/python/test_q2_bench_nextserver.py`.
- **A run that changed only the GL driver drew with the PREVIOUS run's** (found
  2026-12-20). The bench quits cleanly now, so Quake II saves `config.cfg` at
  the end of each run. It loads the renderer in `VID_Init` from that file and
  from the command line's early `+set`s. The `gl_driver` in `fleetres.cfg`
  arrives too late: `autoexec.cfg` execs that file after `VID_Init`. A
  `gl_driver` change alone restarts nothing (a `vid_ref` or `gl_mode` change
  does).
  - Measured in the W98BUILD VM: `results/20261220-093637_vm-repro-latedriver`
    asked for MiniGL with `config.cfg` holding `3dfxvgl`, and `3dfxvgl` drew.
  - The 09:27 profile run of our Glide 3 (`-092701_vm-g3-prof-skip120`) had
    drawn MiniGL over the stock Glide. It left no trace and no profile, and its
    results said nothing.
  - `.243`'s plan alternates the two drivers. Seven of its fifteen cells follow
    a switch, so each would have timed the other driver. It had not run yet.
  - Both Win9x tools now put the renderer on the command line as early `+set`s:
    `v2run.py` `game_args`, and `glquake_win9x_bench.py` `q2_game_args`, which
    starts the game from a batch in the tree. Both check `GL_RENDERER`
    afterwards. Proof: `-093741_vm-fix-early-vgl`, `-093845_vm-fix-early-minigl`
    and `-094408_glqbench-vm-early-vgl`.
  - Test: `tests/python/test_v2run_proves_its_driver.py`.
  - **The staged Win9x Quake II launchers had the same trap - FIXED
    2026-12-20.** `Quake2Win9x`'s two launchers and the two mission-pack ones
    in `Quake2Complete` named their renderer only in `fleetres.cfg`, whose
    `autoexec.cfg` comment says it runs before `VID_Init` (it does not).
    Measured in the VM with the shipped files
    (`results/20261220-113925_vm-q2launcher-latedriver`, tool
    `tools/q2launcher_check.py`, which plants another run's `config.cfg` and
    starts the real desktop shortcut). After a run of 3dfx's ICD, the Voodoo
    shortcut drew with `3dfxvgl`, not the MiniGL it asks for. After a Voodoo
    run, the software shortcut loaded the MiniGL first. Every one of them now
    carries its renderer on the start line, as SiN's always did, and all four
    come from `scripts/fleet/stage-win9x.py`; `Quake2Win9x`'s were hand-staged
    until then. Test: `tests/python/test_win9x_voodoo.py`
    (`test_every_win9x_quake2_launcher_loads_its_own_renderer_first`, which
    runs each launcher through the measured start-up order for five saved
    configs).
  - Proved after the fix in the same VM, with the launchers GAMESYNC brought
    back from the library (both byte-identical to it). After a `3dfxvgl` run
    the Voodoo shortcut loads only the MiniGL (`new_after_vgl`). After a
    Voodoo run the software shortcut goes straight to `ref_soft` at 640x480
    (`new_soft_after_minigl`). The Voodoo shortcut, photographed fullscreen at
    30 and 50 s, draws `base2`'s attract demo through the Voodoo 2
    (`new_frames_after_vgl_50s.png`).
  - That run shows a restart the launcher does not cause. The VM's first
    `ChangeDisplaySettings` fails, the engine clears `vid_fullscreen`, and
    `autoexec.cfg` sets it back. The renderer reloads once ("CDS: ok"), with
    the same MiniGL. The old launchers did the same.
- Quake II reads `s_khz`/`s_initsound` when DirectSound opens, **before** any
  cfg: they must be early `+set`s on the command line
  (`glquake_win9x_bench.py --cvar` does that).
