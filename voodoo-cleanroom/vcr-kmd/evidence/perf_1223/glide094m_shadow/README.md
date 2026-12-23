# h5 Glide 094m: the shadow command FIFO, phase P1 ("correctness"). Built and host-tested 2026-12-23, reviewed twice and fixed the same day. The `.124` gate RAN 2026-12-23 08:14-09:06: every speed cell measured, the shadow 3-14 % SLOWER; stopped before TSE, DOOM 3, UE1 and AA by a capture-tool fault (not the shadow)

**Lane:** clean-room (`voodoo-cleanroom/`), OUR h5 Glide 3 on the Voodoo 5 6000 in `.124`. This is **not** the
vintage `retro-3dfx` Glide.
**Design:** `voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md`, design (b), phase P1 (§9.1-9.3). Its
simulator said GO for P1 with the aliased mirror (`../../perf_1222/shadowsim/README.md`).
**Status:** RAN on `.124` 2026-12-23 08:14-09:06, result below. Before that: the fork branch is built and pushed at `7b4d28e` (the reviews' fixes), the host tests pass, the glue
ran against XP SP3's own kernel32 in the build VM and under Wine, and the gate's dry run passed; the coordinator
reviewed `run_gate.sh` and made it READY. **"After the review"** (the end of this file)
lists every finding and what was done.

## Result (2026-12-23 09:06)

**Ran:** every speed cell of Counter-Strike 1.6, Quake II x32, Quake III x16 and x32 and RtCW x16 (m0, m2 and m3
interleaved cell by cell, 3 runs an arm, RtCW 5), the 9 Quake II captures and 2 of the 9 Quake III captures.
**Not run:** TSE (10 cells), DOOM 3 (7), the UE1 titles (21), the AA round (3) and 7 Quake III captures.
`judge.txt` lists them as "never ran". They are not failures of the shadow.

**Why it stopped: the capture tool, not the shadow.** `v56k_shots.py --stack allours` never put the candidate
Glide beside `quake3.exe`. The mixin staged it, then `Quake3Cleanroom.prepare()` called the base
`Quake3.prepare()`, which deletes any game-local `glide3x.dll` unless the title says it is all-ours
(`local_glide`), and the capture classes did not say so. Quake II escaped only by order: its `prepare()` deletes
first and stages after.
- Both Quake III captures ran on system32's Glide 094g `d2c099dc`: their TGAs are byte-identical (md5
  `d82edbcc...`) and neither log has the "removed the staged game-local Glide" line the Quake II ones have.
- The m2 capture therefore wrote no shadow log. The gate's rule (an armed capture with no `at=close` line leaves
  the board unproven) stopped the gate there, as it should.
- **Fixed** in `scripts/benchmarks/v56k_shots.py`: the all-ours capture classes set `local_glide`, and
  `prepare()` reads the pinned copy back, refusing to launch on any other bytes. Test:
  `tests/python/test_v56k_shots_allours_glide.py`. It fails on the old tool, 4 of 5.
- The shadow Glide itself ran in every Quake III speed cell (the bench's own `quake3:allours` class sets
  `local_glide`). Every armed cell closed, with an `at=close` line: 0 forced, 0 wedged, 0 Glide error lines, 0
  stored knobs, 0 discards.

**Speed** (`speed.txt`; three runs an arm, fps):

| title | m0 (off) | m2 (mirror, cap copies) | m3 (mirror, drained at every packet) | m2/m0 | m3/m0 | m0 spread |
|---|---|---|---|---|---|---|
| Counter-Strike 1.6 | 129.3 / 130.8 / 130.2 | 115.8 / 116.8 / 116.1 | 122.3 / 121.0 / 122.3 | **-10.7 %** | **-6.4 %** | 1.1 % |
| Quake II x32 | 173.2 / 172.9 / 172.9 | 152.2 / 152.5 / 152.9 | 164.6 / 164.2 / 164.4 | **-11.8 %** | **-5.0 %** | 0.2 % |
| Quake III x16 | 154.3 / 154.5 / 154.5 | 135.7 / 135.6 / 135.3 | 142.9 / 142.9 / 143.2 | **-12.2 %** | **-7.4 %** | 0.1 % |
| Quake III x32 | 122.3 / 122.4 / 122.2 | 115.4 / 115.4 / 115.4 | 119.1 / 119.0 / 119.1 | **-5.6 %** | **-2.6 %** | 0.2 % |
| RtCW x16 (5 runs) | 102.7 / 102.0 / 100.2 / 102.7 / 101.7 | 87.7 / 87.3 / 87.7 / 88.1 / 87.8 | 92.3 / 94.7 / 96.1 / 96.3 / 96.5 | **-13.9 %** | **-6.6 %** | 2.5 % |

- Every armed run is slower than every off run of its title.
- The simulator's cost bound for mode 2 was -1.1 % (Quake III x16) and -1.9 % (RtCW) (`perf_1222/shadowsim`).
  **The measured cost is 6-11 times that.**
- In RtCW m2 adds about 1.6 ms to a 9.8 ms frame, and m3 about 0.7 ms. The design budgeted 0.13-0.3 ms for the
  aliased mirror's copy and misses (`docs/research/v5-1222/shadow-fifo.md` §7.1).

**What the shadow logs show** (`sflogs/`, one run an arm and title; the pattern holds across runs):
- **Mode 2 copies almost everything at the cap.** Copies made at the cap carry 91 % (CS), 95 % (Quake II and
  Quake III x16), 93 % (Quake III x32) and 97 % (RtCW) of the bytes. The peak backlog is 17.2-17.9 KB (the 16 KB
  cap plus a packet). RtCW makes about 48 cap copies a frame (20,421 in 421 frames).
- **Mode 3 drains every packet as it ends:** 1.3-2.2 million drains a run (RtCW about 3,200 a frame, 260 B
  each). Nothing is forced.

**Reading [I]: the mirror's own copy is the cost, and batching the copy costs more.**
- m3 does the same bus stores as off, plus a cached store and a load per dword and a drain call per packet. That
  costs 2.6-7.4 %.
- m2 packs 16 KB into the mirror and then copies it at bus speed, about 72 us at 230 B/us, with nothing to
  overlap it. Off, Glide's own packing runs between the stores and hides part of the transfer.
- So the design's P2 ("Glide sites alone gain nothing and pay the costs", §7.1) is now measured, and the costs
  are several times the estimate.
- P3 (trickle sites in the ICD's gaps) has to pay at least m3's per-byte cost, and its gain has to come from gaps
  the CPU would otherwise spend stalled.

**Pictures:** Quake II x32 is the same in all three arms. cmp_tl gives 0.000 % in both pairs. q2diff finds no
pixel that differs where an arm's runs agree; 65 px are unstable inside each arm. The Quake III comparison is
void, because both frames came from 094g.

**Box:** as found (`box_state_after.txt`, `local_glides_after.txt`): system32 Glide `d2c099dc`, ICD `aa5b20e2`
system and game-local, no game-local Glide anywhere, no stored shadow knob.

**Next:**
- No P2 or P3 code is written on the old estimates. The simulator is re-run with these measured costs:
  - per byte, m3;
  - the cap-burst serialization, m2;
  - the off arm's overlap.
- P3 is built only if it still predicts at least +3 % for RtCW with the ICD's real sites.
- The rest of P1 (TSE, DOOM 3, UE1, AA, Quake III's pictures) waits on that decision. It proves correctness
  only, and is run only if the shadow has a future.

## What the shadow does

Off (the default), the DLL stores exactly what 094k stores to the card. On, Glide writes its command FIFO into a
**cached mirror** at the card's offsets instead. The mirror is copied to the card in order, once, before anything
reads the card or writes it directly (a "sync point"), and whenever the backlog reaches the cap. **Every copy
ends at `fifoPtr`**, which Glide moves only at a packet's end. So the card never holds part of a packet whose
rest is still in the mirror (since `7b4d28e`; the reviewed build's cap copy could stop inside a packet).

P1 is about correctness only. It cannot be faster than off: every byte still crosses the bus, and the copy is
extra work. The speed gain is P2 and P3 (a trickle at Glide's own room checks, then ICD hooks).

## The fork

| | |
|---|---|
| repo, branch | `voidsstr/retro3dfx-glide`, **`retro3dfx-094m-shadow`** at **`7b4d28e`** (pushed to `origin`, read back with `git ls-remote`) |
| base | 094k-h9 `83a06f2` merged with 094l-fifostat `a23e3d1` (merge `f2ee3a8`) |
| P1 | `bca0a48` (the shadow), `e3c0992` (`FX_GLIDE_SHADOWFIFO=00` or `0x0` is off, like `0`): **the reviewed build** |
| the reviews' fixes | `7b4d28e`: the cap copies the whole backlog (keep 0); each knob copied out of `hwcGetenv`'s one buffer; the aliased section's handle closed once mapped; a log path over `MAX_PATH` gives no log; comments corrected. Only `h5shadow.h`, `h5shadowx.h` and `shadowfifo.c` changed |
| files | new `h5shadow.h` (the policy, Win32-free), `h5shadowx.h` (the engine, Win32-free), `shadowfifo.c` (the glue); hooks in `fxcmd.h`, `fxglide.h`, `fifo.c`, `gsst.c`, `gglide.c`, `glfb.c`, `diget.c`, `diglide.c`, each tagged `[retro3dfx SHADOWFIFO]` |
| build | `voodoo-cleanroom/build/cand-shadow2/build-stack.sh --h5-only` (byte-identical to `voodoo-cleanroom/build-stack.sh`), mingw gcc-13, `-march=pentium3 -mtune=pentium3`, the flags of 094k (`BUILT_FROM.txt`). `cand-shadow2/build/retro3dfx-glide` is a git worktree of the shared clone on local branch `retro3dfx-094m-shadow-r2` |

## The switch

`FX_GLIDE_SHADOWFIFO` is read once per process, at the first fullscreen `grSstWinOpen`, through `hwcGetenv`: the
process environment first, then the Glide registry key [V source]. `hwcGetenv` answers every registry value in ONE
static buffer, so since `7b4d28e` each knob is copied into its own buffer before the next call [V host, the glue
harness]. The shadow arms at the END of `grSstWinOpen`, after the open's own commands. `grSstWinClose`, and a
reopen, take it off first. So the open and the close run as in 094k.

| value | what it does |
|---|---|
| unset, empty, `0`, `00`, `0x0` | off: 094k's card stores; no kernel32 call, no log line |
| `2` | the shadow; copied only at the sync points and at the cap - the largest backlogs, a correctness stress |
| `3` | the shadow, also drained at every packet end: every exported call returns drained (bisect mode) |
| `1` | the trickle: phase P2, **not in this build**; refused, logged `refused=trickle-is-p2` |
| anything else, or longer than 63 characters | refused, logged `refused=badvalue` |

| knob | default | note |
|---|---|---|
| `FX_GLIDE_SHADOWFIFO_CAP` | 16384 B | clamped so the cap and the largest packet fit the alias window. At the cap the whole backlog is copied, to `fifoPtr` |
| `FX_GLIDE_SHADOWFIFO_SLICE` | 896 B | P2's (the trickle's lead). P1 reads and logs it, and does not use it |
| `FX_GLIDE_SHADOWFIFO_ALIAS` | 1 | one 64 KB section mapped back to back over the ring, plus one view past its end (slack, not a guard: it maps the same section). 17 views for `.124`'s 1,020 KB ring. Proved aliased at the open; the section's handle is closed once mapped (the views keep it). `0` = a plain ring |
| `FX_GLIDE_SHADOWFIFO_LOG` | none | one line at the open and one at the close (below). A path over `MAX_PATH` gives no log, never a cut one |

A CAP, SLICE or ALIAS value over 63 characters is a bad knob (`badknob=1`), never a value cut short.

**Refusals.** The context stays direct, with the reason in the log line: the asm triangle setup
(`asm-build`: the x86 DLL never arms), windowed, `FX_GLIDE_BUMP`, `grPixelSample > 1` (`aa`), the AA filter
(`aaf`), `FX_GLIDE_NO_HW`, a fence limit already taken (`fence-taken`: FIFOSTAT, or a second armed context), a
FIFO that does not fit, and any failed kernel32 call (`kernel32`, `section`, `views`, `alias-proof`, `plain-alloc`).

**The log line** (`h5sfFormat`, one per open and per close):
`h5shadow v1 pid= at=open|close|reopen open= mode= armed= refused= disarm= alias= views= cap= slice= fence= badknob= bytes_sites= bytes_forced= d_<drain>=<count>/<bytes>... maxbacklog= maxpacket= fences= wraps= discards= discard_bytes= recycles=`.
A normal close reads `disarm=-` and `views=0` (the views are gone by then). `disarm=packet-over-window` or
`disarm=transport` means the shadow went off mid-run. Forced bytes are the cap's and the alias window's; every
other drain counts as a site. Drains of 0 are left out. `golden_lines.txt` here holds lines the TRUE glue writes.

## Where the mirror is drained

The 26 `H5SF_DRAIN` sites, at fork `7b4d28e` (the same lines as `e3c0992`):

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
| `fxcmd.h` `GR_CHECK_FOR_FENCE` (room hook, `fxcmd.h:298-327`) | the cap and the alias window (`cap`, `alias`), at every room check while armed - each copy to `fifoPtr` |
| `fxcmd.h:377, 410-412`, `fxglide.h:3207` (`GR_CHECK_SIZE`, `GR_END`) | a packet end: drains in mode 3 (`packet`), and in any mode while an LFB lock is held (`lockwt`, the lock window's write-through) |
| `fifo.c:1186` | the wrap: the backlog out, a fence, the jump at the card's address, a fence (`wrap`). MakeRoom's own `P6FENCE` after it still runs: a third fence once a lap, left so the off path stays 094k's code |
| `gsst.c:3165` / `gsst.c:3226` / `gsst.c:1590` | open (arm) / close / reopen: drained, or discarded if the context was lost |
| `fifo.c:785` | `grCommandTransportInfo`: disarm, every pointer back on the card (`disarm=transport`) |

## The DLLs (beside this file, never committed)

| file | md5 | bytes | what |
|---|---|---|---|
| `glide3x_h5_094m_shadow_c_f202aa9a.dll` | `f202aa9ae2aad657577af63222a3388e` | 1196552 | the C triangle setup: **the gate's candidate** |
| `glide3x_h5_094m_shadow_x86_349c79d5.dll` | `349c79d52611b7915ed5d69c4911761b` | 1257081 | the asm triangle setup: the shadow refuses to arm in it (`asm-build`). Not staged by the gate |

Both from `7b4d28e`. The reviewed build's DLLs (`1cc1e525`, `685e773f`, from `e3c0992`) are deleted from this
folder. A rebuild of the same commit gives another md5 (the PE link time changes). `checks/fndiff.py` compares code.

## Checks done here (`checks/`)

| file | result |
|---|---|
| `dllcheck_c.txt` | exports 392 and imports equal to 094k's (no new import); every import present on XP SP3; **no SSE2 instruction**; 2 `cpuid` (FIFOSTAT's open). RESULT OK [V] |
| `dllcheck_x86.txt` | the same; one SSE2 instruction (`xorpd` in `_check_feature`), inside the CPUID-guarded probe 094k has too. RESULT OK [V] |
| `fndiff_c.txt`, `fndiff_x86.txt` | against 094k: 42 new functions (FIFOSTAT's, the shadow's, and libgcc's `___udivmoddi4`); 147 (C) and 142 (x86) changed. The hooks are macros inlined in every packet writer; some differ only in alignment padding (`___mingw_fprintf`). The list is [V]; each change was not read one by one |
| `offdiff_c.txt`, `offdiff_x86.txt` | **the off path.** `7b4d28e` built with both switches compiled out (`-DGLIDE_SHADOWFIFO=0 -DGLIDE_FIFOSTAT=0`, `build_off.sh`, at 094k's image base) has 094k's functions: 596 = 596 (C), 1050 = 1050 (x86). All 47 instructions that differ are a room check's `__LINE__` that moved. RESULT OK [V] |
| `glue_xpvm.txt` | **the glue against XP SP3's own kernel32** (the build VM `XPBUILD`, 5.1.2600): 47 of 47 cases (below). The VM's work folder was removed and read back absent [V] |
| `glue_wine.txt` | the same 47 cases under Wine 8 (docker `retro-wine:bookworm`): 47 of 47 [V] |
| `dryrun.log` | both dry runs of `run_gate.sh` (below): `DRY RUN OK` [V] |

With the switch unset at run time, every hook is a test that is false. The harness shows that half: off, the
simulated chip sees 094k's card stores and fences, in order [V host].

## Host tests (retro-agent `tests/`)

Each compiles the TRUE fork code, read from a clone's object store at test time (`git show` / `git archive`; no
fork source is copied into retro-agent). Each skips loudly without the clone or the toolchain. Each was
mutation-checked: every mutation listed must make it fail. All pass at `7b4d28e` (2026-12-23).

| test | what it runs | count | mutations |
|---|---|---|---|
| `native/harness/h5_shadowfifo.c` + `python/test_h5_shadowfifo.py` | the true room check, packet macros, MakeRoom, `_grHwFifoPtr(Slave)`, `h5shadow.h`, `h5shadowx.h` against 1 or 4 simulated chips that consume a dword only once stored, following the jump. The aliased mirror is a memfd mapped back to back. Since the reviews also: the copy pointer on a packet boundary whenever a packet starts; at a lost context every chip stops on a packet boundary; the fence limit back after every disarm; the arm's cap clamped, keep 0. The reviewed build `e3c0992` must fail the boundary checks | 58 | 22 (a copy past `fifoPtr`, a skipped line, a dropped store, a wrap with no fences, a lost context that still copies, no cap, the cap keeping cap - slice, the fence limit not restored, the cap not clamped, ...) |
| `native/test_h5_shadow_policy.c` + `python/test_h5_shadow_policy.py` | `h5shadow.h`: the switch's spellings, the knobs, the refusals and their order, the cap's end, the alias window, the views, the log line | 12 munit + 37 | 35 |
| `python/test_h5_shadow_coverage.py` (+ `h5shadow_flow.py`) | the C build's preprocessed source: on every path, every card read or direct write runs with nothing unsent in the mirror, or is on an allow-list with a reason. 094k (no drains) must fail. Since the reviews also: `grPixelSample` set only before the shadow's open; the transport hand-out disarms | 28 | 22 |
| `python/test_h5_shadow_artifact.py` | the built DLLs: exports and imports = 094k's, no SSE2, the switch's strings, `BUILT_FROM.txt`, and the off build = 094k's code (`offdiff.py`) | 15 | an SSE2 instruction, a new import, a changed function, a build keeping either switch |
| `native/harness/h5_shadowglue.c` + `python/test_h5_shadowglue.py` (new) | **the glue**: the TRUE `shadowfifo.c`, `h5shadow.h`, `h5shadowx.h` and minihwc's `hwcGetenv` against a simulated kernel32 and registry that follow Win32's rules (64 KB granularity, a view only into free space, a section alive while a view maps it). 49 cases: off in every spelling, from the environment and the registry; arm aliased, plain, mode 3; every kernel32 failure; the knobs from the registry; long values; the log path; open, close, reopen, two contexts, the transport. Each case checks every handle, view and allocation released and the log lines. `golden_lines.txt` must be what this glue writes. The reviewed build must fail the section leak and the one-buffer knobs | 73 | 21 |
| `python/test_h5_shadowglue_win32.py` (new, opt-in) | the same harness built with mingw and run against a REAL kernel32, with one more check: a word written through the first view is read through the last after the section's handle is closed. `H5SHADOW_WINE=1` runs it under Wine in docker; `--xpvm --record` through the XP build VM's agent (`checks/glue_xpvm.txt`). 47 of the 49 cases (the two `MAX_PATH` cases are host-only) | 1 | the host run's |

## The gate (`run_gate.sh`) - RAN 2026-12-23 08:14-09:06 (the result is at the top)

Queue line, once READY: `../perf_1223/glide094m_shadow ../perf_1223/glide094m_shadow/run_gate.sh`

**One DLL, three arms.** Every cell stages `f202aa9a` beside its game (`V56K_CLEANROOM_GLIDE`); system32 is never
written. The arm is the cell's own process environment (`v56k_bench --env`):

| arm | environment |
|---|---|
| m0 | `FX_GLIDE_SHADOWFIFO=0`: off, said explicitly, so no value in a Glide key can arm it |
| m2 | `FX_GLIDE_SHADOWFIFO=2` |
| m3 | `FX_GLIDE_SHADOWFIFO=3` |

Every cell also sets `FX_GLIDE_SHADOWFIFO_LOG=C:\RETRO_AGENT\cr\sf_<cell>.log`. The cells pass nothing else, so
the CAP, SLICE and ALIAS defaults must hold: **`sfstep.py regcheck`** reads (`REGREAD`, read-only) the seven keys
`hwcGetenv` and a reboot's environment read, before the rounds, and stops the gate when an `FX_GLIDE_SHADOWFIFO*`
value is stored in one (exit 1) or a key cannot be read (exit 2). The arms interleave cell by cell:
m0 m2 m3 | m3 m2 m0 | ... (`mkcells.py`, which also checks the files: `mkcells.py --check`).

### The plan

All speed rounds are `v56k_aa_round.py --cfg 5 --stop-on-cell-failure` (4 chips, no AA) in ONE clean boot (the
first round's safe-reboot). The ICD is the box's own (0.1.100 `aa5b20e2`, or 0.1.104 `c8a1f86d` after deploy0104;
`box_state.py` finds which).

| round | title, mode, lane | cells | judged |
|---|---|---|---|
| `cs` (reboot) | Counter-Strike 1.6 1024x768x32, `cs16:allours` | 9 warm + 3 an arm = 18 | rows, logs, frame count (timedemo) |
| `q2` | Quake II 1024x768x32, `quake2:allours` | warm + 3 an arm = 10 | rows, logs, frame count |
| `q3` | Quake III 1024x768 x16 and x32, `quake3:allours` | (warm + 3 an arm) x 2 = 20 | rows, logs, frame count |
| `rt` | RtCW 1024x768x16, `rtcw:allours`, 094k's cvars | warm + 5 an arm = 16 | rows, logs, frame count |
| frames | Quake II x32 and Quake III x16, `v56k_shots.py --stack allours`, m0 m2 m3 m3 m2 m0 m0 m2 m3 each | 18 captures (3 an arm) | `cmp_tl.py` and `q2diff.py`: off against m2 and off against m3 |
| `tse` | Serious Sam TSE 1024x768x32, `serioussam2:opengl-speed+ours` | warm + 3 an arm = 10 | rows, logs |
| `d3` | DOOM 3 640x480x32, `doom3:allours` | warm + 2 an arm = 7 | rows, logs, frame count |
| `ue1` | UT 436, Unreal Gold, Deus Ex 1024x768x16, GlideDrv through g2on3 onto ours (`glide+ours`) | (warm + 2 an arm) x 3 = 21 | rows, logs; UT's frame count |
| `aa` | Quake III x16 at cfg 7 (4 chips, 4x AA), its own clean boot; every cell asks for the shadow | 3 | the shadow must REFUSE (`refused=aa` or `aaf`) |

123 cells in all. After each round, `sfstep.py fetch` downloads the round's shadow logs into `sflogs/`, deletes
them on the box, and lists them gone. `sfstep.py glidelog` reads the ICD's `C:\retrogl.log` and our Glide's
maplog for Glide error lines added since the last read.

**Order.** The speed titles go first, then the captures. TSE, DOOM 3 and UE1 go last:
- TSE and DOOM 3 are the titles whose closes the bench has had to force. A forced kill has slowed later
  Counter-Strike runs (`../../perf_1222/glide094k/README.md`).
- UE1 is the longest round. A failure late in the gate should not cost the speed titles' data.
- Counter-Strike climbs for about eight runs after a reboot (`remaining-work.md`), so its 9 warm-ups come first.

**Closes.** A forced close writes no `at=close` line, so every forced close of an armed cell fails its cell.
- DOOM 3 gets 60 s after WM_CLOSE in this worktree's bench (`b1ad4f58`).
- TSE cells set `FX_GLIDE_STATS=1`. Nothing in this stack reads it (`strings`: 0 hits in this DLL and in ICDs
  0.1.100 and 0.1.104) [V]. It only makes the bench wait 60 s instead of 10 s (`EXIT_FILE_ENV`). `icd0105_rtcs`
  used the same trick.
- UE1 quits through the game, never with `-benchmark` (it never exits on UE1): UT 436 starts at the menu, then F9
  (bound to `timedemo 1|demoplay UTbench.dem`) and, after the demo, F10 (bound to `Exit`); Unreal Gold's castle
  flyby exec file ends with the game's own exit; Deus Ex runs `timedemo 1` and `open 00_Intro`, then F10 (`Exit`)
  [V `v56k_bench.py`, read only].

**Stops.** A round that does not finish stops the gate - no further launch - and a frozen box (exit 6) or a wedged
board (exit 10) is said. A failed cell stops its round (`--stop-on-cell-failure`). After each round,
**`sfstep.py forced`** stops the gate when an ARMED cell's own log says `FORCE-killed`, `WEDGE` or
`hung-unkillable`: the next open would go on an unproven board. After each capture, **`sfstep.py closed`** stops
the gate when an armed capture's shadow log has no `at=close` line (`v56k_shots` does not say when it forced a game).

**The AA round is in by default** (since review 1). `AA_ROUND=0` in the environment, or a file `NO_AA_ROUND` in
this folder, leaves it out. It needs a second clean boot with `Diag\SliAA` armed, through `v56k_aa_round.py`
only. The board has frozen under AA before; this round is the one where the shadow must stay off for board
safety. The refusal is proven on the host (policy mutations `aa_armed`, `aaf_armed`; coverage mutations
`pixel_sample_after_the_arm`, `pixel_sample_not_handed`; glue mutation `pixel_sample_not_handed`) [V host].

### The judges (`summary.txt`; exit 1 on any)

| check | tool | fails when |
|---|---|---|
| each arm proven | `sfstep.py judge`, `sflogs/` | an off cell left a log; an on cell has no `at=open` line, or no `at=close`/`at=reopen` line; a line not `mode=<arm> armed=1 refused=- badknob=0 alias=1 cap=16384 slice=896 fence>0`; an open line with `views=0`; a close with no bytes, or with `disarm=packet-over-window` or `disarm=transport` (off mid-run: the rest ran direct); mode 3 with no `d_packet`; mode 2 with `d_packet`. `discards` > 0 is said, not failed |
| the AA round | `sfstep.py judge --aa` | a line not `armed=0 refused=aa` (or `aaf`) |
| each row | `sfstep.py judge`, `round_*/<cell>/results.csv` | status not ok, no fps, a Glide other than `f202aa9a` loaded, the row's environment lacks its arm, a forced close |
| each cell's log | `round_*/<cell>.log` | `FORCE-killed`, `WEDGE`, `hung-unkillable`, `Traceback`, `wrong-`, a `!!!` line naming Glide |
| lost frames | `sfstep.py judge` | the frame counts of one title differ, or a cell of a fixed-demo title has no count (Unreal Gold and Deus Ex are timed flybys, reported). The judge prints how many cells recorded one |
| each capture | `shots/<cell>.log` and its PNG | no log, no `FX_GLIDE_SHADOWFIFO=<v>` on its `--env` line, no PNG |
| the pictures | `cmp_tl.py` | a frame CHANGED, or beyond the off runs' spread, or missing |
| the pictures | `q2diff.py` | a pixel where every run of each arm agrees with its own arm and the arms differ (`CHANGED:`), or a frame missing in a run. The shadow carries the same commands, so it may change none |
| the board | `sfstep.py forced`, `sfstep.py closed` | above ("Stops") |
| stored knobs | `sfstep.py regcheck` | above |
| Glide errors | `sfstep.py glidelog` | a `GLIDE FATAL`/`GLIDE non-fatal ERROR` line added during the gate |
| the box | `box_state.py`, `local_glides.py` | not as found: the ICD, system32's Glide, a `glide3x.dll` left beside a game |

The judge ends with what this gate cannot prove on silicon (`UNPROVEN` in `sfstep.py`): drawing inside an LFB
lock window, a lost context, a transient ordering fault, the transport hand-out, a second context.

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
4. `unstage_glides.py --arm f202aa9a` removes every staged copy and lists it gone.
5. `restore_icd.py --local` reads the ICD back.
6. `box_state.py` and `local_glides.py` read the box.

All twelve catchable terminating signals are trapped. The hold (240 min, refreshed before every step) is released
by its holder name only.

### Time

From earlier gates' per-cell medians (094i gate; captures from the 094k gate):

| part | minutes |
|---|---|
| start checks, `regcheck`, safe-reboot and preflight | 10 |
| CS 18 x 42 s, Q2 10 x 29 s, Q3 20 x 35 s, RtCW 16 x 48 s | 42 |
| 18 captures x ~20 s | 6 |
| TSE 10 x ~240 s (219 s plus the longer close) | 40 |
| DOOM 3 7 x ~310 s (292 s plus the longer close) | 36 |
| UE1: 7 x (UT 166 + UG 178 + DX 339 s) | 80 |
| logs after each round, the put-back, the judges | 7 |
| the AA round (its own clean boot, 3 cells) | 10 |
| **total** | **about 3 h 51 min (231 min)**; 3 h 41 min (221) without the AA round |

### The dry run

`DRY_RUN=1 bash run_gate.sh` makes no box contact (`checks/dryrun.log`, both variants, exit 0, 2026-12-23 at
`7b4d28e`'s files):
- every round planned by `v56k_aa_round.py --dry-run` under `guard.py`, cell counts checked: 8 of 8 by default
  (with the AA round), 7 of 7 with `AA_ROUND=0` and the 0.1.104 baseline (`DRY_STATE=0104`);
- `sfstep.py selftest`: 81 checks against a fake agent and the TRUE glue's lines (`golden_lines.txt`) - files,
  regcheck, clear, fetch, glidelog, judge, judge --aa, forced, closed, sum, each failure path;
- `putback.py --plan`, `unstage_glides.py --selftest`, `v56k_shots.py --help`;
- `cmp_tl.py` and `q2diff.py` end to end on the trilist gate's real Quake II frames (3 runs an arm).

## What this gate does not cover, and why

| design item (§9.2) | here |
|---|---|
| a `glidelab` lock cell (lock, draw, LFB write, unlock, draw, read back) | **not added.** `glidelab_run.py` has no `--env`. `glidelab.c` has no `grLfbLock` mode (its band and texmem modes use `grLfbReadRegion`). The only other way to arm it is a Glide-key value, which `sfstep.py regcheck` now refuses (and nothing else did: `v56k_aa_round` refuses only `FX_GLIDE_OSD*`, `NO_CPU_EXTENSIONS` and the AA-filter names). The captures do take an LFB lock: MesaFX's `glReadPixels` calls `grLfbLock(GR_LFB_READ_ONLY)` (`fxdd.c`) [V], and both engines' screenshots call `glReadPixels` [I]. A drawing lock window (`d_lockwt`) is covered on the host only |
| TSE flare stills, DOOM 3 and a UE1 HUD through `vcrctl fbshot --clut` | not added: no still-frame path for them in the bench; an fbshot of a moving demo comes out in bands |
| one alt-tab cell | not added: nothing in the bench drives one safely. The lost context is covered on the host (the engine harness, including where the chips stop) |
| AA rounds | in by default (above) |

## Proven, and not

| claim | status |
|---|---|
| off: 094k's code, but for 47 moved `__LINE__` immediates | [V] `offdiff_*.txt` |
| off: 094k's card stores and fences, in order | [V host] the engine harness |
| off: no kernel32 call, `gc->sf` left zero, no log line | [V host] the glue harness; [V] XP SP3 and Wine |
| on: every simulated chip consumes direct mode's stream; no store to an unconsumed dword; fences around the jump; drained at every sync point, swap, LFB access, mode-3 packet end | [V host] the engine harness |
| on: no part of a packet on the card while its rest is in the mirror (whenever a packet starts, and where the chips stop at a lost context) | [V host] the engine harness; the reviewed build fails it |
| on: every card read or direct write on every C-build path runs drained | [V host] the coverage model, which does not follow return values |
| the switch, knobs, refusals, cap, alias window, log line | [V host] policy tests |
| the glue: the section, 17 views at chosen addresses, the alias proof, the handle closed under live views, every view and handle released, the refusals, the knobs from the registry, the log | **[V] on XP SP3's own kernel32** (the build VM) and under Wine, 47 of 47 each; [V host] 49 cases |
| no SSE2 in the C DLL; imports = 094k's; XP SP3 has every import | [V] `dllcheck_c.txt` |
| anything on the V5 6000 (frames, speed, AA refusal, no hang) | **not run** |

## Open questions

- The surface API (`grSurfaceCreateContext`, `grSurfaceReleaseContext`) touches the board with no drain. It
  works on another, windowed context, which the shadow never arms. A dirty mirror there needs one process to mix
  an armed fullscreen context with the surface API on one board. Our ICD opens one or the other (`fxapi.c`), and
  no title is known to call it [I]. The coverage test allows it with that reason, and catches an armed surface
  context as a mutation.
- Mode 1 (the trickle) is P2 and is not in this build. P2 must end its trickle on a packet boundary, or prove the
  gap safe: `h5sfCapEnd` with a keep > 0 can end inside a packet.
- The C DLL's two `cpuid` are FIFOSTAT's (094l), not the shadow's.
- The coverage model joins a function's exits whatever they return.
- Counter-Strike's "frames" are its timedemo count; there is no CS picture tool.
- `C:\retrogl.log` is deleted by the bench at each Quake II, Quake III, RtCW and DOOM 3 run, so after those
  rounds it holds the last cell only. The UE1 cells have no ICD and no maplog: a Glide error there shows only as
  a failed cell [I].
- TSE's 60 s close rides on `FX_GLIDE_STATS=1`; a `close_allowance_s` on TSE in the bench would be cleaner. The
  bench is not edited here: the queue runner is using it.
- The simulator has no mode-2 row; the bound is the copy cost only.
- `tests/python/test_h5_glide_osd.py` checks the OSD hooks of the integration clone only. Review 2 ran a copy
  against the candidate: every placement check passed; 7 branch-shape assertions failed. Not changed here (below).

## After the review

Two adversarial reviews read the builder's `e3c0992` and this gate on 2026-12-23. Both said **fix-then-arm**.
Every major and minor finding is applied. Of the nits, one is rejected with evidence and one is left open.

### The findings

| # | review, severity | finding | done | proof |
|---|---|---|---|---|
| 1 | R1 minor, R2 minor | The judge expected `disarm=close`; the DLL writes `disarm=-`. Every healthy cell got a NOTE, and a real mid-run disarm passed. The selftest judged a made-up line | `judge_log`: `disarm=-` is the normal close; `packet-over-window` or `transport` FAILS the cell. The selftest judges `golden_lines.txt`, lines the TRUE glue writes, kept current by `test_golden_lines_are_current` | [V host] selftest 81 ok; the judge fed real lines |
| 2 | R1 minor | Mode 2's cap copy stopped on a 64 B line inside the backlog (keep = cap - slice): the card held a packet's head while its tail waited in the mirror. A forced end or a lost context could leave every chip waiting mid-packet | **Fork `7b4d28e`: keep 0** - every copy ends at `fifoPtr`, a packet end. Engine harness: (5b) the copy pointer on a packet boundary whenever a packet starts; (7b) at a lost context every chip stops on a packet boundary. The gate: `sfstep.py forced` after each round, `sfstep.py closed` after each capture, `--stop-on-cell-failure`. The hazard is written up here and in the design | [V host] the reviewed build fails both checks (`test_the_reviewed_build_splits_packets`: 5b; and 8 to 16 chip stops mid-packet with each of 5 seeds of `m2_lost_fast`'s workload, 0 with `7b4d28e`); `7b4d28e` passes every config; mutation `keep_cap_minus_slice` caught |
| 3 | R1 minor, R2 minor | The Windows glue had never run anywhere; its off path and log gating had no host test | New glue harness (73 tests: 49 cases, 21 mutations, 2 against the reviewed build, the golden lines). The same harness against a REAL kernel32: **XP SP3 in the build VM, 47 of 47**; Wine, 47 of 47 | [V] `checks/glue_xpvm.txt`, `checks/glue_wine.txt`. It found two defects in `e3c0992` (rows 4 and 5) |
| 4 | R2 minor | `hwcGetenv` answers every registry value in one static buffer, and four knobs went to one call: stored knobs would all read as the last one. A stored knob is neither refused nor judged, and this README said `v56k_aa_round` refuses it | `7b4d28e`: each knob copied into its own buffer (a value over 63 characters: refused or `badknob=1`, never cut). `sfstep.py regcheck` before the rounds (7 keys, read-only). The judge requires `cap=16384 slice=896 fence>0`, `views>0` at the open. The README sentence is corrected | [V host] glue case `reg_knobs`; the reviewed build fails it; mutations `knobs_share_one_buffer`, `knob_cut_not_refused` caught |
| 5 | (found by 3) | `e3c0992` kept the aliased section's handle in one global. Context 1 armed and handed the transport out; context 2 armed and overwrote the global. Context 1's handle was never closed, and context 1's close closed context 2's | `7b4d28e`: the handle is closed once the views are mapped (the views keep the section). XP and Wine: still aliased after the close (check 6) | [V host] case `second_after_transport`, the reviewed build fails it; [V] XP SP3 |
| 6 | R1 minor | The AA round was opt-in; the host-only claims were not in the verdict | The AA round is in by default. The judge prints the UNPROVEN list | [V] dry run: 8 of 8 rounds by default |
| 7 | R2 minor | Counter-Strike had 2 warm-ups after the reboot; it climbs for about 8 runs | 9 warm-ups (18 CS cells) | [V] `mkcells.py --check` |
| 8 | R2 minor | The frame judge was cmp_tl alone with 2 runs an arm, weaker than 094k's; a cell with no frame count passed as equal | `q2diff.py` beside `cmp_tl.py` for Quake II and Quake III, 3 runs an arm (18 captures). A fixed-demo title fails when any cell has no count | [V] dry run, both tools end to end; selftest |
| 9 | R2 minor | The transport hand-out's disarm was untested | Coverage premise: every function that exposes `&gc->cmdTransportInfo` disarms first; glue case `transport` | [V host] mutations `transport_handed_out_armed` (coverage), `transport_not_disarming` (glue) caught |
| 10 | R2 nit | The fence limit restore at disarm and the cap clamp were not asserted | Engine harness (9): INT_MIN only while armed, `FX_GLIDE_FENCE_LIMIT` after every disarm; `cap = min(cap, h5sfCapMax)` | [V host] both mutations caught |
| 11 | R2 nit | The AA round's premise (`grPixelSample` set before the shadow's open) was [I] | Coverage premise `e.pixelSample`, and a rule: `grPixelSample` is assigned only in `grSstWinOpenExt` before `_grShadowOpen` | [V host] mutations `pixel_sample_after_the_arm`, `pixel_sample_not_handed` caught |
| 12 | R1 nit | `_grShadowArm`'s comment said it runs before the open's first command; the plain mirror's "guard page" is slack | Comments corrected in `7b4d28e` (it arms at the end of `grSstWinOpenExt`; the extra page and view are slack) | [V] read |
| 13 | R1 nit | MakeRoom's own `P6FENCE` runs after `_grShadowWrap`'s two fences | Left on purpose (the off path stays 094k's code) and said in `_grShadowWrap`'s comment | [V] `offdiff_*.txt` |
| 14 | R1 nit | The x86 DLL has one SSE2 instruction | Recorded: 094k's CPUID-guarded probe (`_check_feature`), run only where CPUID reports SSE2. The gate never stages the x86 DLL | [V] `dllcheck_x86.txt`, `BUILT_FROM.txt` |
| 15 | R2 nit | This README said UT quits through `-benchmark` | Corrected (F9 and F10, above) | [V] `v56k_bench.py`, read only |
| 16 | R1 nit | Arming assumes one context; nothing enforces it | **Rejected: already enforced.** The first armed context takes the fence limit (`INT_MIN`), and `h5sfRefusal` refuses `fence-taken` while it is taken (`h5shadow.h`, `H5SF_R_FENCE`) | [V host] glue case `second_refused` (host, XP SP3, Wine); policy test |
| 17 | R2 nit | The OSD hook test checks only the integration clone | **Left open, not done here.** `test_h5_glide_osd.py` is shared with other jobs and pinned to `build/retro3dfx-glide`, which this task may not switch. Review 2's own run against the candidate passed every placement check | open |

R1 also asked for a board check after any FORCE-killed or WEDGE armed cell, before the next armed cell. **Done
in part.** `sfstep.py forced` stops the gate after such a round, and `sfstep.py closed` stops it at once after
such a capture. Inside a round there is no new step: that needs `v56k_bench.py` or `v56k_aa_round.py`, which may
not be edited while the queue runner uses them. Every cell's open still runs direct, because the shadow arms at
the END of `grSstWinOpen`. So the next cell's open is itself a board check: a wedged board fails that cell, and
`--stop-on-cell-failure` stops the round [I: by reading `v56k_aa_round.py`; no wedged board has been tried].

### What is proven, and what is not

- [V host] With keep 0, the card never holds part of a packet whose rest is in the mirror, when a packet starts
  or when a context is lost. A normal close or detach drains to `fifoPtr`, so only whole packets reach the card.
- [I] A `TerminateProcess` (the bench's FORCE kill, a crash ended by WER) DURING a copy can still stop it inside
  a packet. The copy is a run of stores; nothing makes it atomic. 094k has the same hazard while a packet is
  being written. The window is the copy, up to the cap (16 KB) in mode 2.
- [I] After such an end, recovery depends on vcr-kmd's mode-set reset (chip 0 only) and on an SLI enable resetting
  the slaves' command streams - not tested here. This is why the gate stops after a forced armed cell.
- [V] The glue on XP SP3's own kernel32, in the build VM. Not on `.124`: the VM's kernel32 is the same OS build,
  not the same machine.
- On the V5 6000 (2026-12-23): every armed speed cell closed cleanly, and the Quake II frames are the same in all
  three arms. TSE, DOOM 3, UE1, AA and Quake III's frames were not reached (see Result).
