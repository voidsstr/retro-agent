# h5 Glide 094m: the shadow command FIFO, phase P1 ("correctness"). Built and host-tested 2026-12-23. The `.124` gate is written and dry-run only: NOT RUN, NOT READY

**Lane:** clean-room (`voodoo-cleanroom/`), OUR h5 Glide 3 on the Voodoo 5 6000 in `.124`. This is **not** the
vintage `retro-3dfx` Glide.
**Design:** `voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md`, design (b), phase P1 (§9.1-9.3). Its
simulator said GO for P1 with the aliased mirror (`../../perf_1222/shadowsim/README.md`).
**Status:** the fork branch is built and pushed, the host tests pass, the gate's dry run passes. Nothing has run on
`.124`. The coordinator reviews `run_gate.sh` and makes it READY.

## What the shadow does

Off (the default), the DLL stores exactly what 094k stores to the card. On, Glide writes its command FIFO into a
**cached mirror** at the card's offsets instead. The mirror is copied to the card in order, once, before anything
reads the card or writes it directly (a "sync point"), and whenever the backlog reaches the cap.

P1 is about correctness only. It cannot be faster than off: every byte still crosses the bus, and the copy is
extra work. The speed gain is P2 and P3 (a trickle at Glide's own room checks, then ICD hooks).

## The fork

| | |
|---|---|
| repo, branch | `voidsstr/retro3dfx-glide`, **`retro3dfx-094m-shadow`** (pushed to `origin`) |
| base | 094k-h9 `83a06f2` merged with 094l-fifostat `a23e3d1` (merge `f2ee3a8`) |
| P1 | `bca0a48` (the shadow), `e3c0992` (`FX_GLIDE_SHADOWFIFO=00` or `0x0` is off, like `0`) |
| files | new `h5shadow.h` (the policy, Win32-free), `h5shadowx.h` (the engine, Win32-free), `shadowfifo.c` (the glue); hooks in `fxcmd.h`, `fxglide.h`, `fifo.c`, `gsst.c`, `gglide.c`, `glfb.c`, `diget.c`, `diglide.c`, each tagged `[retro3dfx SHADOWFIFO]` |
| build | `voodoo-cleanroom/build/cand-shadow/build-stack.sh --h5-only`, mingw gcc-13, `-march=pentium3 -mtune=pentium3`, the flags of 094k (`BUILT_FROM.txt`) |

## The switch

`FX_GLIDE_SHADOWFIFO` is read once per process, at the first fullscreen `grSstWinOpen`, through `hwcGetenv`: the
process environment first, then the Glide registry key [V source]. The shadow arms at the END of `grSstWinOpen`,
after the open's own commands. `grSstWinClose`, and a reopen, take it off first. So the open and the close run as
in 094k.

| value | what it does |
|---|---|
| unset, empty, `0`, `00`, `0x0` | off: 094k's card stores |
| `2` | the shadow; copied only at the sync points and at the cap - the largest backlogs, a correctness stress |
| `3` | the shadow, also drained at every packet end: every exported call returns drained (bisect mode) |
| `1` | the trickle: phase P2, **not in this build**; refused, logged `refused=trickle-is-p2` |
| anything else | refused, logged `refused=badvalue` |

| knob | default | note |
|---|---|---|
| `FX_GLIDE_SHADOWFIFO_CAP` | 16384 B | clamped so the cap and the largest packet fit the alias window |
| `FX_GLIDE_SHADOWFIFO_SLICE` | 896 B | whole 64 B lines |
| `FX_GLIDE_SHADOWFIFO_ALIAS` | 1 | one 64 KB section mapped 17 times back to back, proved aliased at the open; `0` = a plain ring |
| `FX_GLIDE_SHADOWFIFO_LOG` | none | one line at the open and one at the close (below) |

**Refusals.** The context stays direct, with the reason in the log line: the asm triangle setup
(`asm-build`: the x86 DLL never arms), windowed, `FX_GLIDE_BUMP`, `grPixelSample > 1` (`aa`), the AA filter
(`aaf`), `FX_GLIDE_NO_HW`, a fence limit already taken (FIFOSTAT, another context), a FIFO that does not fit, and
any failed kernel32 call (`kernel32`, `section`, `views`, `alias-proof`, `plain-alloc`).

**The log line** (`h5sfFormat`, one per open and per close):
`h5shadow v1 pid= at=open|close|reopen open= mode= armed= refused= disarm= alias= views= cap= slice= fence= badknob= bytes_sites= bytes_forced= d_<drain>=<count>/<bytes>... maxbacklog= maxpacket= fences= wraps= discards= discard_bytes= recycles=`.
Forced bytes are the cap's and the alias window's; every other drain counts as a site. Drains of 0 are left out.

## Where the mirror is drained

The 26 `H5SF_DRAIN` sites, at fork `e3c0992`:

| file:line | function | drain |
|---|---|---|
| `diget.c:671, 682, 693, 704, 715, 741, 756` | `grGet` (its register reads) | `get` |
| `diglide.c:291` | `grGlideGetState` | `state` |
| `fifo.c:728` | `_grGet32` | `get` |
| `fifo.c:1307`, `fifo.c:1375` | `_grHwFifoPtr`, `_grHwFifoPtrSlave` | `hwptr` |
| `gglide.c:2917` | `grBufferSwap` (its end) | `swap` |
| `gglide.c:3145` | `_grBufferNumPending` | `pending` |
| `gglide.c:4263` | `grGlideSetState` | `state` |
| `glfb.c:1373`, `glfb.c:1880` | `_grLfbLock` (entry; before its idle block) | `lock` |
| `glfb.c:2079`, `glfb.c:2163` | `_grLfbUnlock` | `unlock` |
| `gsst.c:3541`, `gsst.c:3592` | `_grSstStatus`, `_grSstVRetraceOn` | `status` |
| `gsst.c:3633` | `grFlush` | `flush` |
| `gsst.c:3732` | `_grSstIsBusy` (after its nop) | `busy` |
| `gsst.c:3783, 3820, 3855, 3879` | `guGammaCorrectionRGB`, `grLoadGammaTable`, `grGetGammaTable`, `grGammaCorrectionValue` | `gamma` |

And:

| where | what |
|---|---|
| `fifo.c:1032` | `_grCommandTransportMakeRoom`'s stall entry: a `room` drain before it polls the card |
| `fxcmd.h` `GR_CHECK_FOR_FENCE` (room hook, `fxcmd.h:298-327`) | the cap and the alias window (`cap`, `alias`), at every room check while armed |
| `fxcmd.h:377, 410-412`, `fxglide.h:3207` (`GR_CHECK_SIZE`, `GR_END`) | a packet end: drains in mode 3 (`packet`), and in any mode while an LFB lock is held (`lockwt`, the lock window's write-through) |
| `fifo.c:1186` | the wrap: the backlog out, a fence, the jump at the card's address, a fence (`wrap`) |
| `gsst.c:3165` / `gsst.c:3226` / `gsst.c:1590` | open (arm) / close / reopen: drained, or discarded if the context was lost |
| `fifo.c:785` | `grCommandTransportInfo`: disarm, every pointer back on the card (`disarm=transport`) |

## The DLLs (beside this file, never committed)

| file | md5 | bytes | what |
|---|---|---|---|
| `glide3x_h5_094m_shadow_c_1cc1e525.dll` | `1cc1e5253d64461841d1800268e18cfd` | 1196474 | the C triangle setup: **the gate's candidate** |
| `glide3x_h5_094m_shadow_x86_685e773f.dll` | `685e773ffaa73ec5365735da12af26b7` | 1257003 | the asm triangle setup: the shadow refuses to arm in it (`asm-build`) |

A rebuild of the same commit gives another md5 (the PE link time changes). `checks/fndiff.py` compares code.

## Checks done here (`checks/`)

| file | result |
|---|---|
| `dllcheck_c.txt` | exports 392 and imports equal to 094k's (no new import); every import present on XP SP3; **no SSE2 instruction**; 2 `cpuid` (FIFOSTAT's open). RESULT OK [V] |
| `dllcheck_x86.txt` | the same; one SSE2 instruction, inside the CPUID-guarded probe 094k has too. RESULT OK [V] |
| `fndiff_c.txt`, `fndiff_x86.txt` | the functions that differ from 094k: FIFOSTAT's and the shadow's [V] |
| `offdiff_c.txt`, `offdiff_x86.txt` | **the off path.** `e3c0992` built with both switches compiled out (`-DGLIDE_SHADOWFIFO=0 -DGLIDE_FIFOSTAT=0`, `build_off.sh`, at 094k's image base `0x6f180000`) has 094k's functions: 596 = 596 (C), 1050 = 1050 (x86). All 47 instructions that differ are a room check's `__LINE__` that moved. RESULT OK [V] |
| `dryrun.log` | both dry runs of `run_gate.sh` (below): `DRY RUN OK` [V] |

With the switch unset at run time, every hook is a test that is false. The harness shows that half: off, the
simulated chip sees 094k's card stores and fences, in order [V host].

## Host tests (retro-agent `tests/`)

Each compiles the TRUE fork code, read from a clone's object store at test time (`git show` / `git archive`; no
fork source is copied into retro-agent). Each skips loudly without the clone or the toolchain. Each was
mutation-checked: every mutation below must make it fail.

| test | what it runs | count | mutations |
|---|---|---|---|
| `native/harness/h5_shadowfifo.c` + `python/test_h5_shadowfifo.py` | the true room check, packet macros, MakeRoom, `_grHwFifoPtr(Slave)`, `h5shadow.h`, `h5shadowx.h` against 1 or 4 simulated chips that consume a dword only once stored, following the jump. The aliased mirror is a memfd mapped back to back | 54 | 19 (a copy past `fifoPtr`, a skipped line, a dropped store, a wrap with no fences, a lost context that still copies, no cap, no packet end in `GR_CHECK_SIZE` or `GR_END`, no write-through under a lock, no drain before MakeRoom polls, no drain in `_grHwFifoPtr(Slave)`, ...) |
| `native/test_h5_shadow_policy.c` + `python/test_h5_shadow_policy.py` | `h5shadow.h`: the switch's spellings, the knobs, the refusals and their order, the cap's end, the alias window, the views, the log line | 12 munit + 37 | 35 |
| `python/test_h5_shadow_coverage.py` (+ `h5shadow_flow.py`) | the C build's preprocessed source: on every path, every card read or direct write runs with nothing unsent in the mirror, or is on an allow-list with a reason. 094k (no drains) must fail | 25 | 19 |
| `python/test_h5_shadow_artifact.py` | the built DLLs: exports and imports = 094k's, no SSE2, the switch's strings, `BUILT_FROM.txt`, and the off build = 094k's code (`offdiff.py`) | 15 | an SSE2 instruction, a new import, a changed function, a build keeping either switch |

## The gate (`run_gate.sh`) - written, dry-run, NOT RUN

Queue line, once READY: `../perf_1223/glide094m_shadow ../perf_1223/glide094m_shadow/run_gate.sh`

**One DLL, three arms.** Every cell stages `1cc1e525` beside its game (`V56K_CLEANROOM_GLIDE`); system32 is never
written. The arm is the cell's own process environment (`v56k_bench --env`):

| arm | environment |
|---|---|
| m0 | `FX_GLIDE_SHADOWFIFO=0`: off, said explicitly, so no value in a Glide key can arm it |
| m2 | `FX_GLIDE_SHADOWFIFO=2` |
| m3 | `FX_GLIDE_SHADOWFIFO=3` |

Every cell also sets `FX_GLIDE_SHADOWFIFO_LOG=C:\RETRO_AGENT\cr\sf_<cell>.log`. The arms interleave cell by cell:
m0 m2 m3 | m3 m2 m0 | ... (`mkcells.py`, which also checks the files: `mkcells.py --check`).

### The plan

All rounds are `v56k_aa_round.py --cfg 5` (4 chips, no AA) in ONE clean boot (the first round's safe-reboot).
The ICD is the box's own (0.1.100 `aa5b20e2`, or 0.1.104 `c8a1f86d` after deploy0104; `box_state.py` finds which).

| round | title, mode, lane | cells | judged |
|---|---|---|---|
| `cs` (reboot) | Counter-Strike 1.6 1024x768x32, `cs16:allours` | 2 warm + 3 an arm = 11 | rows, logs, frame count (timedemo) |
| `q2` | Quake II 1024x768x32, `quake2:allours` | warm + 3 an arm = 10 | rows, logs, frame count |
| `q3` | Quake III 1024x768 x16 and x32, `quake3:allours` | (warm + 3 an arm) x 2 = 20 | rows, logs, frame count |
| `rt` | RtCW 1024x768x16, `rtcw:allours`, 094k's cvars | warm + 5 an arm = 16 | rows, logs, frame count |
| frames | Quake II x32 and Quake III x16, `v56k_shots.py --stack allours`, m0 m2 m3 m3 m2 m0 each | 12 captures | `cmp_tl.py`: off against m2 and off against m3, against the off runs' own spread |
| `tse` | Serious Sam TSE 1024x768x32, `serioussam2:opengl-speed+ours` | warm + 3 an arm = 10 | rows, logs |
| `d3` | DOOM 3 640x480x32, `doom3:allours` | warm + 2 an arm = 7 | rows, logs, frame count |
| `ue1` | UT 436, Unreal Gold, Deus Ex 1024x768x16, GlideDrv through g2on3 onto ours (`glide+ours`) | (warm + 2 an arm) x 3 = 21 | rows, logs; UT's frame count |
| `aa`, **opt-in** | Quake III x16 at cfg 7 (4 chips, 4x AA), its own clean boot; every cell asks for the shadow | 3 | the shadow must REFUSE (`refused=aa` or `aaf`) |

After each round, `sfstep.py fetch` downloads the round's shadow logs into `sflogs/`, deletes them on the box, and
lists them gone. `sfstep.py glidelog` reads the ICD's `C:\retrogl.log` and our Glide's maplog for Glide error
lines added since the last read.

**Order.** The speed titles go first, then the captures. TSE, DOOM 3 and UE1 go last:
- TSE and DOOM 3 are the titles whose closes the bench has had to force. A forced kill has slowed later
  Counter-Strike runs (`../../perf_1222/glide094k/README.md`).
- UE1 is the longest round. A failure late in the gate should not cost the speed titles' data.

**Closes.** A forced close writes no `at=close` line, so every forced close fails its cell.
- DOOM 3 gets 60 s after WM_CLOSE in this worktree's bench (`b1ad4f58`).
- TSE cells set `FX_GLIDE_STATS=1`. Nothing in this stack reads it (`strings`: 0 hits in this DLL and in ICDs
  0.1.100 and 0.1.104) [V]. It only makes the bench wait 60 s instead of 10 s (`EXIT_FILE_ENV`). `icd0105_rtcs`
  used the same trick.
- UE1 quits through the game: UT's `-benchmark`, Unreal Gold's timedemo exit, Deus Ex's exit key.

**The AA round is opt-in**: a file `AA_ROUND` in this folder, or `AA_ROUND=1` in the environment. It needs a second
clean boot with `Diag\SliAA` armed, and the board has frozen under AA before. The refusal is proven on the host
(policy mutations `aa_armed`, `aaf_armed`) [V host]. That cfg 7 reaches `grPixelSample = 4` before the shadow's
open (`h5SliAaForcedSample`, `gsst.c`) is read from source only [I].

### The judges (`summary.txt`; exit 1 on any)

| check | tool | fails when |
|---|---|---|
| each arm proven | `sfstep.py judge`, `sflogs/` | an off cell left a log; an on cell has no `at=open` line or no `at=close`, the wrong mode, `armed=0`, a refusal, `badknob`, `alias` not 1, or no bytes; mode 3 with no `d_packet`; mode 2 with `d_packet` (mode 3's path) |
| each row | `sfstep.py judge`, `round_*/<cell>/results.csv` | status not ok, no fps, a Glide other than `1cc1e525` loaded, the row's environment lacks its arm, a forced close |
| each cell's log | `round_*/<cell>.log` | `FORCE-killed`, `WEDGE`, `hung-unkillable`, `Traceback`, `wrong-`, a `!!!` line naming Glide |
| lost frames | `sfstep.py judge` | the frame counts of one title differ (titles with a fixed demo only; Unreal Gold and Deus Ex are timed flybys, reported) |
| each capture | `shots/<cell>.log` and its PNG | no log, no `FX_GLIDE_SHADOWFIFO=<v>` on its `--env` line, no PNG |
| the pictures | `cmp_tl.py` | a frame CHANGED, or beyond the off runs' spread, or missing |
| Glide errors | `sfstep.py glidelog` | a `GLIDE FATAL`/`GLIDE non-fatal ERROR` line added during the gate |
| the box | `box_state.py`, `local_glides.py` | not as found: the ICD, system32's Glide, a `glide3x.dll` left beside a game |

Not judged, reported: `speed.txt` (`sfstep.py sum`). Each title's m2 and m3 against m0, the off arm's spread,
and the simulator's mode-2 cost: copy plus misses per frame, from shadowsim's aliased P2 row (RtCW -1.9 %,
Q3 x16 -1.1 %, TSE -0.9 %, UT -0.6 %, DOOM 3 -0.0 %; no trace for CS, Q2, Q3 x32, UG, DX) [I]. The design's P1
reading is "modes 2/3 no slower than off by more than the copy cost"; `speed.txt` marks each arm `within` or
`BEYOND` that, less the off arm's spread. The model has no overlap loss from the cap, so mode 2 may read lower.

`judge.txt` also lists each cell's LFB lock drains (`d_lock`, `d_unlock`, `d_lockwt`), said only.

### The put-back (the end, or the EXIT trap)

icd0105_rtcs's pattern:
1. `putback.py local` waits for this step's own v56k processes on this host.
2. `putback.py close` WM_CLOSEs any game on the box, never `/f`. If one still runs, nothing is swapped, the hold is
   KEPT for 720 min, and the manual commands are printed.
3. `putback.py tse check` puts TSE's `PersistentSymbols.ini` back as found.
4. `unstage_glides.py --arm 1cc1e525` removes every staged copy and lists it gone.
5. `restore_icd.py --local` reads the ICD back.
6. `box_state.py` and `local_glides.py` read the box.

All twelve catchable terminating signals are trapped. The hold is released by its holder name only.

### Time

From earlier gates' per-cell medians (094i gate; captures from the 094k gate):

| part | minutes |
|---|---|
| start checks, safe-reboot and preflight | 9 |
| CS 11 x 42 s, Q2 10 x 29 s, Q3 20 x 35 s, RtCW 16 x 48 s | 37 |
| 12 captures x ~20 s | 4 |
| TSE 10 x ~240 s (219 s plus the longer close) | 40 |
| DOOM 3 7 x ~310 s (292 s plus the longer close) | 36 |
| UE1: 7 x (UT 166 + UG 178 + DX 339 s) | 80 |
| logs after each round, the put-back, the judges | 6 |
| **total** | **about 3 h 35 min (215 min)**; the AA round adds about 10 |

### The dry run

`DRY_RUN=1 bash run_gate.sh` makes no box contact (`checks/dryrun.log`, both variants, exit 0):
- every round planned by `v56k_aa_round.py --dry-run` under `guard.py`, cell counts checked: 7 of 7, and 8 of 8
  with the AA round and the 0.1.104 baseline;
- `sfstep.py selftest` (44 checks against a fake agent: clear, fetch, glidelog, judge, sum, each failure path);
- `putback.py --plan`, `unstage_glides.py --selftest`, `v56k_shots.py --help`;
- `cmp_tl.py` end to end on the trilist gate's real Quake II frames.

## What this gate does not cover, and why

| design item (§9.2) | here |
|---|---|
| a `glidelab` lock cell (lock, draw, LFB write, unlock, draw, read back) | **not added.** `glidelab_run.py` has no `--env`. `glidelab.c` has no `grLfbLock` mode (its band and texmem modes use `grLfbReadRegion`). The only other way to arm it is a Glide-key value, the leftover kind `v56k_aa_round` refuses. The captures do take an LFB lock: MesaFX's `glReadPixels` calls `grLfbLock(GR_LFB_READ_ONLY)` (`fxdd.c`) [V], and both engines' screenshots call `glReadPixels` [I]. A drawing lock window (`d_lockwt`) is covered on the host only |
| TSE flare stills, DOOM 3 and a UE1 HUD through `vcrctl fbshot --clut` | not added: no still-frame path for them in the bench; an fbshot of a moving demo comes out in bands |
| one alt-tab cell | not added: nothing in the bench drives one safely. The lost context is covered on the host (the harness) |
| AA rounds | opt-in (above) |

## Proven, and not

| claim | status |
|---|---|
| off: 094k's code, but for 47 moved `__LINE__` immediates | [V] `offdiff_*.txt` |
| off: 094k's card stores and fences, in order | [V host] the harness |
| on: every simulated chip consumes direct mode's stream; no store to an unconsumed dword; fences around the jump; drained at every sync point, swap, LFB access, mode-3 packet end | [V host] the harness |
| on: every card read or direct write on every C-build path runs drained | [V host] the coverage model, which does not follow return values |
| the switch, knobs, refusals, cap, alias window, log line | [V host] policy tests |
| no SSE2 in the C DLL; imports = 094k's; XP SP3 has every import | [V] `dllcheck_c.txt` |
| anything on the V5 6000 (frames, speed, AA refusal, no hang) | **not run** |
| the Windows glue: the section, 17 views, the alias proof | **not run anywhere.** A failure refuses (`section`, `views`, `alias-proof`) and leaves the context direct; the judge fails those cells. `_ALIAS=0` is the fallback |

## Open questions

- The surface API (`grSurfaceCreateContext`, `grSurfaceReleaseContext`) touches the board with no drain. It
  works on another, windowed context, which the shadow never arms. A dirty mirror there needs one process to mix
  an armed fullscreen context with the surface API on one board. Our ICD opens one or the other (`fxapi.c`), and
  no title is known to call it [I]. The coverage test allows it with that reason, and catches an armed surface
  context as a mutation.
- Mode 1 (the trickle) is P2 and is not in this build.
- The C DLL's two `cpuid` are FIFOSTAT's (094l), not the shadow's.
- The coverage model joins a function's exits whatever they return.
- Counter-Strike's "frames" are its timedemo count; there is no CS picture tool.
- `C:\retrogl.log` is deleted by the bench at each Quake II, Quake III, RtCW and DOOM 3 run, so after those
  rounds it holds the last cell only. The UE1 cells have no ICD and no maplog: a Glide error there shows only as
  a failed cell [I].
- TSE's 60 s close rides on `FX_GLIDE_STATS=1`; a `close_allowance_s` on TSE in the bench would be cleaner. The
  bench is not edited here: the queue runner is using it.
- The simulator has no mode-2 row; the bound is the copy cost only.
