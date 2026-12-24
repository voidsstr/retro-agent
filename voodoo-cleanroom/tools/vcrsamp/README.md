# vcrsamp - sample another process's thread, in fxprof's format

`vcrsamp.exe` is a Windows XP sampling profiler that works from OUTSIDE the
profiled program. It finds a running game by its exe name, picks its busiest
thread and samples it about 1000 times a second: EIP, and with `--stack` the
EBP chain and the words at ESP. The profile it writes is the one our ICD's own
sampler writes (`fxprof.c`, `RETROGL_PROF` / `RETROGL_PROF_STACK`), so
`scripts/benchmarks/icdprof.py` reads it unchanged.

**Why it exists.** The ICD's sampler only sees programs that load our ICD.
Several titles on the Voodoo 5 6000 (`.124`, clean-room lane) never do:

- UT 436, Unreal Gold and Deus Ex render through GlideDrv, then our g2on3
  `glide2x.dll`, then our h5 Glide.
- System Shock 2 runs through `ddglide`.
- The D3D titles run on the vcr-kmd HAL.

UT reads 65 fps at 1024x768x16 on `.124`, against 84 for the period Barton
3000+ review, and the research has it CPU-bound. vcrsamp shows where that CPU
time goes.

    vcrsamp.exe md5 `ab31fa865cf313b6828cef4de112988a`

That is the build kept beside this file, 59,121 bytes.
`tests/python/test_vcrsamp_format.py` fails if the two disagree.
`perf_1221/ue1prof/run_ue1prof.sh` pins the same md5 and refuses any other
build.

## Build

    make            # vcrsamp.exe, then check_exe.sh on it
    make target     # test/vstarget.exe, the test target

- **Toolchain:** `i686-w64-mingw32-gcc` (GCC 13-win32, binutils 2.45.90).
- **Flags:** `-O2 -march=pentium3 -mtune=pentium3 -mno-sse2 -mfpmath=387`.
  There is no SSE2 anywhere, because `.124` is an Athlon XP.
- **No C runtime:** the build is freestanding (`-nostdlib`, entry
  `vs_entry`), with no msvcrt.
- **Imports:** KERNEL32, PSAPI (`EnumProcessModules`, `GetModuleInformation`,
  `GetModuleFileNameExA`) and WINMM (`timeBeginPeriod`/`timeEndPeriod`,
  `timeSetEvent`/`timeKillEvent`). That is 47 functions, all on XP SP3.
- **ntdll and advapi32 through `GetProcAddress` only:**
  - ntdll provides `NtQueryInformationThread`, for the thread's TEB;
  - advapi32 is `LoadLibrary`'d to enable SeDebugPrivilege when the account
    holds it.
- **Checks:** `check_exe.sh` fails the build on any other DLL, a `K32*`
  import, an SSE2 instruction, or a subsystem other than console 5.1.

## Use

    vcrsamp <exe-name|pid> <out-path> [--wait S] [--delay S] [--secs S] [--hz N]
            [--stack] [--thread busiest|first|<tid>] [--new] [--nth N]
            [--pick-ms MS] [--bucket-ms MS] [--chain N] [--raw N] [--snap BYTES]
            [--log FILE] [--quiet] [--stop-file FILE]
    vcrsamp --resume <tid>

It runs in this order:

1. **Find the process.** It waits up to `--wait` s for a process of that name
   (case-insensitive, Toolhelp32, a look every 250 ms). With several matches,
   the newest wins.
   - `--new` takes only a process that started after vcrsamp did.
   - `--nth N` takes the Nth of those. `--nth 2` skips a benchmark round's
     warm-up run and samples the next one.
2. **Wait out the load.** It waits `--delay` s, for a level load.
3. **Pick the thread.** By default (`busiest`) it times every thread for
   `--pick-ms` (default 1000 ms) and takes the one whose user plus kernel time
   grew most. Every thread's figure is printed and kept in the profile.
   - `first` takes the process's first thread; a number takes that thread id.
   - Under 2 % of one CPU in the window gets a WARNING. A thread waiting in
     the kernel read 0 ms on XP and under Wine.
   - Thread times move in clock ticks: 15.6 ms on XP, 10 ms under Wine. Keep
     `--pick-ms` well above that.
4. **Sample.** It samples at about `--hz` (default 1000, a winmm periodic
   timer) for `--secs` (default 30, max 3600). It stops early when the thread
   or the process ends, when the stop file appears (`<out-path>.stop` unless
   `--stop-file` names another), or on Ctrl+C or a closed console.
5. **Write.** It writes the profile and exits.

**Outputs, beside `<out-path>`:**

| file | what |
|---|---|
| `<out-path>` | the profile (below) |
| `<out-path>.stk` | `--stack`: RGLSTK1 stack records, the layout `fxprof.c` writes |
| `<out-path>.done` | written LAST on every path, success or failure: `rc=N end=<why> taken= records= pid= tid=[ warn=low-cpu]`, then the reason in words |
| `--log FILE` | everything printed, even under `--quiet` |

**Exit codes:**

| rc | meaning |
|---|---|
| 0 | ok |
| 2 | bad arguments, or a stop file already there at the start |
| 3 | the output or log file cannot be created |
| 4 | no such process (`--wait` ran out, or it was stopped while waiting) |
| 5 | the process exited before sampling began |
| 6 | the process or thread cannot be opened |
| 7 | no thread to sample: an idle process under `busiest`, or no such `--thread` |
| 8 | the thread's TEB cannot be read |
| 9 | a sampling failure: no sample taken, `ResumeThread` failed, the sampler hung |
| 10 | the profile was not written whole |
| 11 | out of memory |
| 12 | the console closed. The profile holds what was sampled. |
| 13 | vcrsamp itself crashed. Its crash handler resumed the target first. |

Every refusal prints `vcrsamp: ERROR: <why>` and exits non-zero. A run never
fails silently.

### Reading the profile

    python3 scripts/benchmarks/icdprof.py prof.txt --exports core.dll=Core.dll ...
    python3 scripts/benchmarks/icdprof.py prof.txt --stacks prof.txt.stk \
        --exports ntdll.dll=<that box's ntdll.dll> --dll glide3x.dll=<our unstripped build>

Use `--dll` for our own builds that carry symbols, and `--exports` for
everything else.

**Names from an export table carry a `~`.** Such a name is the nearest export
at or below the address. The library's UT 436 shows how much that covers:

| DLL | exports | what a `~name` means |
|---|---|---|
| `Engine.dll` | 2,355 | usually the function itself, MSVC-mangled |
| `Core.dll` | 2,003 | usually the function itself, MSVC-mangled |
| `Render.dll` | 90 | only "somewhere after this export" |
| `GlideDrv.dll` | 43 | only "somewhere after this export" |

**System calls.** Give `ntdll.dll` with `--exports` and icdprof names the
call. A thread waiting in the kernel samples at `ntdll!KiFastSystemCallRet`,
and icdprof's "inside a system call" section names it. In the XP test that
section read `ZwWaitForSingleObject <- WaitForSingleObjectEx`.

Microsoft's DLLs are fetched for this from the same box and never committed.

**The profile file:**

- The header is fxprof's: `# retrogl fxprof v1 samples= idle= dropped=`.
  After those come `src=vcrsamp v=1 pid= tid= exe= pick= hz= bucket_ms=
  ticks= wall_ms= end=`. icdprof reads only the first three. `idle=` counts
  ticks whose thread context could not be read.
- Then the `# vcrsamp ...` info lines:
  - the run's settings, including `nth=`, `instance=` and `instances_seen=`;
  - one line per thread, with its CPU time during the pick;
  - `end=`, `rate_hz=` (real samples a second), `timer=mm|sleep`, and
    `suspended_us_mean/max`, which is how long the target was stopped per
    sample;
  - the stack-walk counters;
  - the module count.

  No info line contains `samples=`, so none can shadow the header. The writer
  refuses a block that would.
- Then the rows `<eip> <count> <module base> <module path>`.
- Then `# mod <base> <size> <path>` for every module of the TARGET. The list
  is refreshed every 2 s and at the end.
- Then `# stk ...`.

## Frames: what a .stk "frame" is here

fxprof gates frames on the game's swaps. vcrsamp is outside the process and
sees no swap. So **a frame is a wall-clock slice of `--bucket-ms`** (default
1000 ms), counted from the start of sampling. The last slice is partial and
is included. A run that ends on `--secs` is cut at exactly `--secs`, so there
is no sliver slice.

How icdprof's `--frames` selectors behave on these slices:

| selector | what it does here |
|---|---|
| `all`, `last:N`, `from:N`, `to:N` | time windows (`from:30,to:60` = seconds 30 to 60) |
| `max:MS`, `min:MS` | all slices or none: every slice is the same length |
| `steady:MS` | needs a run of 30 slices (30 s at the default bucket), so a shorter run selects nothing |
| fps line | slices a second (1.0), not the game's frame rate |

**What cannot be expressed:**

- real frame boundaries, or a per-frame time distribution;
- picking slow frames;
- dropping a loading screen by its frame length.

Use `--delay`/`--secs`, or `from:`/`to:`, to keep a load out of the window.
The `.124` script also writes a per-slice timeline: each slice's three
busiest modules. A slice that caught a level load should stand out from the
rendering slices around it. This is not yet seen on `.124`.

## Safety rules (the target is somebody's game)

- **Always resumed.** Each sample is `SuspendThread` → `GetThreadContext`
  (`CONTEXT_CONTROL | CONTEXT_INTEGER`; it also waits for the suspension to
  take effect) → with `--stack`, `ReadProcessMemory` → `ResumeThread`. The
  thread is resumed on every path:
  - when the target exits mid-sample;
  - from the crash handler (`SetUnhandledExceptionFilter`, rc 13);
  - from the console handler: Ctrl+C stops the run, and a closed console
    resumes the target before Windows ends vcrsamp;
  - from the main thread, if the sampler ever hangs.
- **No heap or lock while the target is stopped.** Only kernel calls and
  vcrsamp's own preallocated buffers are used. The histogram, the records and
  the module list are filled after `ResumeThread`.
- **The stack is read inside its bounds only.** On every sample vcrsamp
  re-reads the thread's `StackBase` and `StackLimit`, 8 bytes at TEB+4. The
  TEB comes from `NtQueryInformationThread` and its `Self` field is checked.
  - A copy is taken only from ESP ≥ StackLimit up to `StackBase`, at most
    `--snap` bytes. It never touches the guard page and never passes the
    base.
  - The EBP chain is walked inside that copy with fxprof's rules. It must
    climb, and a frame pointer outside the copy ends the walk. Cyclic,
    downward and runaway chains are counted, not followed.
  - A bad `StackBase`/`StackLimit` pair skips the stack for that sample.
- **The sampler thread runs at TIME_CRITICAL.**
- **Never force-kill vcrsamp while it samples.** A kill between
  `SuspendThread` and `ResumeThread` leaves the game frozen. The recovery is
  `vcrsamp --resume <tid>`, which resumes that thread once (rc 0 and "not
  suspended" when nothing needed undoing). Stop a run with its stop file
  instead.

## Limits

- **A thread in a kernel call** is sampled at its user-mode return address
  (`KiFastSystemCallRet`). Time inside a driver, for example a vcr-kmd escape
  or a page fault, is charged to the call or instruction that entered it.
- **A frameless function** (GCC omits the frame in a leaf even with
  `-fno-omit-frame-pointer`) has its caller in the words at ESP, not in the
  EBP chain. icdprof's call path finds it there. In the test, the leaf's
  caller was `raw[0]` and the chain started one frame up.
- **`--nth` counts the instances vcrsamp saw.** A process that lives less
  than one look (250 ms) can go uncounted. An instance is a (pid, creation
  time) pair, so a reused pid counts as new.
- **One thread.** vcrsamp samples one thread only. A title that renders on
  another thread than the busiest one needs `--thread`.
- **Stack records are kept in memory, at most 64 MB.** Each record is 112
  bytes with the default `--chain 8 --raw 16`. That is about 600,000 records,
  about 10 minutes at 1000 Hz. Records past that are not written; they are
  counted in `records_dropped=` and in the `.stk` header. The EIP histogram
  still counts every sample. Only an address it cannot place in its table is
  dropped, and that shows in the header's `dropped=`.
- **The cost to the target:**
  - about 30 µs stopped per sample on XP (`suspended_us_mean`), so about 3 %
    at 1000 Hz;
  - measured on the XP build VM: −2.9 % against the same run's unsampled
    tail, −4.5 % against the target run alone;
  - −11 % under Wine;
  - on `.124`'s single CPU the sampler's own time also comes out of the
    game's, so the `.124` script runs an unprofiled cell right after the
    profiled one.
- **`Sleep(1)` sleeps two ticks on XP** even under `timeBeginPeriod(1)`. The
  first build reached only 511 Hz there, so sampling now runs on a winmm
  periodic timer (`timer=mm`, 996-1000 Hz measured on XP and under Wine).
  `Sleep` is the fallback if the timer cannot be had.

## Tests and evidence (2026-12-21)

All of these ran against build `ab31fa86`.

**Native: 26/26.** Run `tests/native/test_vcrsamp.c`, which the suite
compiles like every `tests/native/test_*.c`. It covers the pure logic in
`vcrsamp.h`, which makes no Win32 calls:

- argument parsing and refusals, `--nth`;
- the thread pick, including ties, idle and a born-in-window thread, and the
  2 % warning;
- the stack walk: cyclic, downward and past-StackBase chains, a short copy,
  guard-page bounds;
- the histogram, including a full table;
- modules: gaps, an EIP in no module, a module replaced at the same base;
- slices, the writer and the RGLSTK1 layout.

Seven mutations of the final `vcrsamp.h` were each caught by exactly one
test:

- the walk's climb rule;
- the ESP ≥ StackLimit bound;
- the delta of a thread born in the window;
- the pick's tie-break;
- the hash shift;
- an instance known by its pid alone;
- the instance order.

**Python: `tests/python/test_vcrsamp_format.py`, 10 tests.** It drives the
writer with scenarios and parses the output with icdprof's own functions:

- rows and modules;
- a full histogram's drops;
- the info block cannot shadow the header;
- `.stk` round trip;
- every `--frames` selector;
- folding of late records;
- zero samples;
- a cut-short or mislabelled `.stk` is refused;
- the exe builds with XP-only imports;
- this README names the kept exe.

Four mutations of `vcrsamp.h` were each caught: the info check always passing,
the last slice given full length, an unknown module's base, and no record
fold.

**Wine 8.0 (`test/wine_check.sh` in a throwaway `retro-wine:bookworm`
container): 11/11 cases ok.** Wine CAN do cross-process `SuspendThread`,
`GetThreadContext`, `ReadProcessMemory`, `NtQueryInformationThread` and
`EnumProcessModules`.

- **spin:** `main -> level1 -> level2 -> spin_leaf`, with a decoy thread.
  - It picked the main thread.
  - 100 % of 7979 samples were in `spin_leaf`.
  - icdprof's call path read `spin_leaf <- level2 <- level1 <- main` in
    100 %, and the EBP chain reached `main` in 100 %.
  - Rate 997 Hz. The target lost 11 % while sampled.
- **Other cases:**
  - a target exiting mid-run: `end=process-exit`, rc 0;
  - a 60-deep recursion: 32-frame chains in 5989/5991;
  - a thread in `WaitForSingleObject`;
  - `--thread <decoy tid>`;
  - an idle process: rc 7;
  - no such process: rc 4;
  - bad `--hz`: rc 2;
  - the stop file;
  - `--resume`;
  - `--nth 2`: the first run was skipped and logged, the second sampled.

**Windows XP SP3 (the XPBUILD build VM, `test/xp_check.py` +
`test/xp_cases.bat`): 12/12 ok.** Everything ran in `C:\vcrsamp_test`, which
was removed and checked gone afterwards.

- **spin:** 7983 samples, 99.9 % in `spin_leaf`, and the full call path in
  99.9 %.
- **Rate:** 997 Hz (`timer=mm`), stopped 31 µs per sample (max 1.2 ms).
- **Cost:** −2.9 % / −4.5 %.
- **Other cases:**
  - exit: `end=process-exit`;
  - deep: 5993/5997 32-frame chains;
  - wait: 99.9 % named `ZwWaitForSingleObject <- WaitForSingleObjectEx`;
  - decoy: the chain reached `decoy_main` in 100 %;
  - `--nth 2`, idle, none, args, resume and stop file, as under Wine.

**The `.124` script's box steps, against the same VM
(`test/ue1prof_vmcheck.py`): ok.** It ran `ue1prof.py`'s own `upload`,
`launch`, `collect` and `cleanup`, with `vstarget.exe` standing in for the
game and two runs standing in for a warm-up cell and the profiled cell.

- The upload's md5 was read back.
- vcrsamp `--nth 2` skipped the first run (logged) and sampled the second:
  3998 samples at 999 Hz.
- The collect step fetched the profile, `.stk`, `.done` and log, and wrote
  the module list and icdprof's flat and stack reports and the timeline.
- The cleanup deleted its 5 files and checked they were gone, and
  `C:\vcrsamp_test` was removed.

**Kept evidence:** `test/evidence/2026-12-21/` holds the text outputs of the
XP (`xp/`), Wine (`wine/`) and script (`ue1prof_vm/`) runs. That covers
profiles, `.done` files, logs, `rc.txt` and the `eval_run.py` verdicts
(`eval.txt`). The `.stk` binaries (about 20 MB) and the system DLLs used for
names are not kept: Microsoft's DLLs are never committed.

To repeat:

    make && make target
    python3 test/xp_check.py <dir> && python3 test/eval_run.py <dir>/out --target test/vstarget.exe \
        --exports ntdll.dll=<dir>/sys/ntdll.dll --exports kernel32.dll=<dir>/sys/kernel32.dll
    python3 test/ue1prof_vmcheck.py <dir2>
    # Wine: see the header of test/wine_check.sh

The VM checks only work when the build VM's agent answers PING at
127.0.0.1:19898. They use only `C:\vcrsamp_test` and never start, stop or
reboot the VM.

**Run on `.124` on 2026-12-22, 02:28-03:04**, with this build (the script refuses any other md5):
`voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1prof/` holds the step (`run_ue1prof.sh`,
`ue1prof.py`, `cells_{ut,ug,dx}.json`) and its results. Profiled against unprofiled, the
sampler cost 3.8 % in UT 436 (63.1 / 65.6 fps), 4.4 % in Unreal Gold (172.7 / 180.7) and 7.7 %
in Deus Ex (126.7 / 137.2). The box was left as found (`box_state_after.txt`).

- It takes one clean cfg 5 boot.
- Then one round per title: a warm-up, the profiled run (`--nth 2`), and an
  unprofiled run that measures the sampler's cost.
- The output is icdprof's flat and stack reports and a timeline per title.
- Before that run, its cells were checked only with `v56k_aa_round.py --dry-run`,
  with every socket connect refused: 0 attempts.
- The script's offline pre-checks (the md5, this README's md5 line, the three
  cells files) pass as written.
- It runs only when `.124` is in one of its two reviewed states, and it
  checks the same state afterwards. Its state test was checked against a
  stub: both states accepted, a mixed pair refused.
  - the gates' state: Glide 094g `d2c099dc` + ICD 0.1.100 `aa5b20e2`;
  - `deploy0104`'s state: Glide 094i `877684c2` + ICD 0.1.104 `c8a1f86d`.

  UE1 on Glide should not load the ICD; the profile's `# mod` lines show
  whether it did. `modules_<t>.txt` names the `glide3x.dll` that ran, with
  its md5, whenever samples fall in it.
