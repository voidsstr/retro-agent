# The ICD's stack profiler, and what it found in Serious Sam TSE (clean-room lane, 2026-12-20)

**Result:** 4.9 % of TSE's demo frame on the V5 6000 went to the **registry**, inside our h5
Glide. 3dfx's `hwcSLIReadEnable`/`hwcSLIReadDisable` look up `FX_GLIDE_A0_READ_ABORT` on every call.
They are called four times per LFB read lock + unlock on a board in SLI, and each lookup is
`getenv` plus a registry open, query and close under HKCU and again under HKLM. TSE reads depth back
for its lens flares, so that happens several times a frame. The fix (read it once) is
[`../envonce/`](../envonce/README.md).

This folder also **corrects** [`../tse_prof/`](../tse_prof/prof_tse.report.txt). That profile was
taken on ICD 0.1.100, which ignores `RETROGL_PROF_FRAME` (the frame gate came in 0.1.101), so it was
not frame-gated: it counted level loading with the demo. Its "ntdll 9.1 %" mixed the two. The ntdll
heap-walk loop it showed (0x7c91a9f0-0x7c91aa0b, about 1.4 %) is loading: 60 samples during the demo
frames here against 1,871 outside them.

## The candidate: ICD 0.1.100-stkprof1

| | |
|---|---|
| build | `retroicd_0.1.100-stkprof1_c5d20c52.dll`, md5 `c5d20c524bc8f423a84ade790a9f84b7`, 2,907,029 B (not committed: a candidate DLL) |
| source | fork `voidsstr/retro3dfx-gl` branch `retro3dfx-0100-stkprof`, `e257237` = the 0.1.100 tag `4488b57` with only `src/mesa/drivers/glide/fxprof.c` changed: 0.1.101's frame gate (`d36116b`) plus the stack recorder. Copy: [`fxprof_stkprof1.c`](fxprof_stkprof1.c) |
| off | identical to 0.1.100 (`aa5b20e2`) unless `RETROGL_PROF` is set |
| on | `RETROGL_PROF=<file>` + `RETROGL_PROF_STACK=1` (+ `RETROGL_PROF_FRAME=<ms>` to keep only frames up to that long) |

What the recorder keeps, per sample (the sampler thread suspends the render thread every ~2 ms and
reads its context): the frame number, EIP, ESP, EBP, four return addresses up the EBP chain and the
first 12 words at ESP. It also keeps every frame's length in microseconds. It all goes to
`<profile>.stk` (`RGLSTK1`; layout in `fxprof_stkprof1.c` `stk_write`) beside a module list in the
profile (`# mod <base> <size> <path>`).

While the render thread is suspended, the recorder makes no call, takes no lock and touches no heap.
Its stack reads stay between that sample's ESP and the StackBase the thread's TEB holds at that
moment, so it never touches the guard page. `tests/python/test_icd_stack_profiler.py` pins this
against the source copy.

The reader is `scripts/benchmarks/icdprof.py --stacks <profile>.stk`, with these frame selectors:

- `--frames steady:MS`: the timedemo, without the loading screen before it or the menu after it;
- `last:N`, `max:MS`, `min:MS`, `from:N`, `to:N`, joined by commas (all must hold).

Pass `--dll`/`--exports` copies of the modules for names and for the CALL test. A word on the stack
counts as a return address only when the module's own bytes show a CALL ending just before it (E8,
or FF /2 in every addressing form). OS time is charged to the first game or driver module on the
path, found through the EBP chain first (the OS keeps frame pointers), then the ESP words.

## Validation in the XP build VM (XPBUILD, `vm/`)

The harness is [`stktest.c`](stktest.c), linked with the candidate's `fxprof.c` and run 600 frames:

- `main` -> `level1` -> `level2` -> `spin_leaf`;
- a second thread sleeps;
- frames 300-309 also `Sleep(150)` (the "loading" the gate must drop).

`icdprof.py --stacks --frames max:100` gave:

- 590 frames kept, the 10 long ones dropped, 983 samples;
- `spin_leaf` 100 % <- `level2` <- `level1` <- `main`;
- the time in a system call, 96.4 % `ZwDelayExecution` <- `SleepEx` <- `Sleep`.

The profile, the `.stk` (as `.xz`) and the report are in [`vm/`](vm/). The test executable and the VM's
Microsoft DLLs are not committed.

## The run on `.124` (one clean boot, 14:27-14:43)

Setup: the candidate as the system ICD, Glide 0.94g C `d2c099dc`, cfg 5 (4 chips, no AA), TSE
1024x768x32 at its Speed preset. Script: [`run_stkprof.sh`](run_stkprof.sh); cells:
[`cells_stkprof.json`](cells_stkprof.json); log: [`round.log`](round.log).

| cell | fps |
|---|---|
| tse_warm | 47.5 |
| tse_stk (profiled: RETROGL_PROF + STACK + FRAME=100) | 48.9 |
| tse_t (unprofiled) | 49.7 |

The box ended as found ([`box_state_after.txt`](box_state_after.txt)): ICD `aa5b20e2` back,
system32 Glide `d2c099dc`, no game-local Glide.

The profile ([`prof_tse_stk.txt`](prof_tse_stk.txt) plus [`prof_tse_stk.txt.stk.xz`](prof_tse_stk.txt.stk.xz))
holds 85,825 samples, 96,894 stack records and 8,340 frames. `steady:60` picks frames 120-8243:
8,124 frames in 164.9 s. The demo itself reports 8,125 frames in 166.1 s. The report on those
frames is [`prof_tse_stk.report.txt`](prof_tse_stk.report.txt).

| module | share of the demo's samples |
|---|---|
| `engine.dll` (the game) | 40.4 % |
| `retroicd.dll` (our ICD) | 22.3 % |
| `glide3x.dll` (our h5 Glide) | 20.6 % |
| `ntdll.dll` | 6.1 % |
| `msvcrt.dll` | 4.6 % |
| `entitiesmp.dll` | 3.6 % |
| `kernel32.dll` | 1.7 % |

### Where the OS time goes

| system calls (EIP at `KiFastSystemCallRet`) | | caller |
|---|---|---|
| `ZwOpenKey` | 2.8 % | advapi32 `RegOpenKeyExA` <- `RegOpenKeyA` <- **glide3x `hwcGetenv`** |
| `ZwClose` | 0.7 % | advapi32 `RegCloseKey` <- glide3x `hwcGetenv` |
| `ZwQueryValueKey` | 0.6 % | advapi32 `RegQueryValueExA` <- glide3x `hwcGetenv` |
| everything else | 0.5 % | |

Samples with `hwcGetenv` on their path come to **4.87 %** (4,114). That includes the user-mode
registry code in advapi32 and ntdll, and `getenv` itself.

The chain stops at `hwcGetenv`: the Glide is built without frame pointers, so its caller is not on
the EBP chain. The caller came from the source instead. In the deployed source (fork `cc72588f`),
`hwcGetenv` is reached at run time from the SLI read toggles, from gamma loads (`hwcGammaTable`, on
`grLoadGammaTable` only) and from `grGetRegistryOrEnvironmentString`. Everything else is init.
`grLfbLock`/`grLfbUnlock` call the toggles around every READ lock when `sliCount > 1`. The A/B in
`../envonce/` settles it: with the toggles reading once, the registry samples go.

### The rest of the LFB-read cost

The same reads also drain the pipeline: `grLfbLock` READ calls `grFinish`. Samples under `grFinish`
come to 4.7 %, nearly all of them `__grSstStatus` polls waiting for the board to go idle. That
drain is inherent in reading back a frame the board has not finished.

TSE's own `glFinish` is not that drain. Serious Engine calls it every frame
(`ogl_iFinish = 1` is the engine's default in `Scripts\GLSettings\Initial.ini`, for every card), but
our ICD answers it with `grFlush`. 3dfx's own SGL ICD answered it with `grFinish`
(`retro-3dfx` `SWLIBS/OPENGL/GLIDE3X/SST/sst_export.c` `Finish`).

TSE's settings on `.124`, read from its `PersistentSymbols.ini`:

- `ogl_iFinish=1`;
- `gfx_iLensFlareQuality=3` (the Speed preset the bench uses sets 2; `Default.ini`);
- `gap_iOptimizeDepthReads=1`.

These are the engine's defaults, the same under every driver measured, so they stay.

## Files

| file | what |
|---|---|
| `run_stkprof.sh`, `cells_stkprof.json`, `run_stkprof.log`, `round.log`, `round/` | the `.124` run |
| `box_state_before.txt`, `box_state_after.txt` | the box as found, before and after |
| `prof_tse_stk.txt`, `prof_tse_stk.txt.stk.xz`, `prof_tse_stk.flat.txt` | the raw profile, its stacks (7.8 MB raw, kept as `.xz`; `icdprof.py` reads it as it is), the flat report |
| `prof_tse_stk.report.txt` | the stack report on the demo frames (`--frames steady:60`) |
| `fxprof_stkprof1.c` | the candidate's profiler source |
| `stktest.c`, `vm/` | the VM harness and its run |

The report was made with:

    python3 scripts/benchmarks/icdprof.py prof_tse_stk.txt --stacks prof_tse_stk.txt.stk.xz \
        --frames steady:60 --top 40 --callers 5 \
        --dll retroicd.dll=retroicd_0.1.100-stkprof1_c5d20c52.dll \
        --dll glide3x.dll=../../perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll \
        --exports engine.dll=<library>/SeriousSamSecondEncounter/Bin/Engine.dll  (also EntitiesMP, GameMP) \
        --exports ntdll.dll=<.124's ntdll.dll>  (also kernel32, msvcrt; advapi32, user32, gdi32,
                                                 opengl32, dsound, winmm from XP SP3)

Not committed: the candidate DLL (`retroicd_0.1.100-stkprof1_c5d20c52.dll`, kept beside these files
for the scripts) and Microsoft's DLLs used for export names (`.124`'s ntdll, kernel32 and msvcrt;
the VM's advapi32 and others).
