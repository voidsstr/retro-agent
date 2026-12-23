# ringcost: the shadow FIFO's P0 microbench (an UNARMED queue step for .124)

Clean-room lane, V5 6000 on `.124`, 2026-12-22. This is the P0 row of
[`docs/research/v5-1222/shadow-fifo.md`](../../../../docs/research/v5-1222/shadow-fifo.md)
§9.2: *"a microbench: write cost into a 1 MB and a 64 KB ring, plain and aliased, with and
without `PREFETCHW`, and the copy loop's issue cost (`mov` vs `movq`)"*, with one `.124` gate.
It answers the two numbers the design leaves `[I]`:

- **what writing a cached mirror costs the Athlon XP** (§3.1, §3.3). Packets are written into
  memory instead of the card's FIFO. With 700 KB a frame and a 256 KB L2, every line misses.
  §3.5's rule decides from that number: a plain mirror over **0.3 ms per 700 KB** moves the
  aliased mirror (16 views of one 64 KB section) from a P4 knob into P1;
- **what the copy-out loop costs to issue**, with 32-bit `mov` against MMX `movq` (§3.4, P4's
  "MMX copy" knob).

Its output, `costs.json`, is the file `shadowsim.py --costs` takes. With it the simulator's
mirror costs are measured, and its predictions lose the PROVISIONAL tag
([`../shadowsim/README.md`](../shadowsim/README.md)). That holds only for a file that proves it:
`rcstep.py costs` writes `"measured": true` only under `--expect-cpu` (the step passes `.124`'s
CPU), and shadowsim.py also wants `site_cycles` and a `tsc_hz` within 2 % of the trace's clock.

**The step is UNARMED.** This folder has no `READY` file, and `perf_1221/QUEUE.txt` has no line
for it. Nothing here arms it. See "Arming it" below.

## Result (2026-12-23 01:58)

Ran in the `.124` queue, 01:54-01:58, and put the box back (`box_state_after.txt`). `summary.txt` is the full
table; `costs.json` (and its variants) feed `../shadowsim/`.

| measured on the Athlon XP 2400+ (2,004.55 MHz, L1D 64 KB, L2 256 KB) | value |
|---|---|
| writing a 700 KB frame into a cached 16 KB ring (warm) | 0.090 ms |
| ... into a plain 1 MB ring | **1.011 ms** (2.64 cycles a byte of misses) |
| ... into a 64 KB section mapped 16 times (the aliased 1 MB mirror) | **0.097 ms** (0.02 cycles a byte) |
| copy-out from cached memory, 896-byte slices | 3,746 MB/s with `mov`, 4,715 MB/s with `movq` |
| a site check (stand-in for P1's fast path) | 34.9 cycles |
| write-combined user memory | refused by XP (`VirtualAlloc` error 87) |

- **Section 3.5's rule fires:** the plain mirror costs 0.92 ms a frame over the 0.3 ms budget, so the aliased
  mirror moves into P1.
- `PREFETCHW` does not help: "hook" costs more on a warm ring and "block" changes little.
- A polluted cache (the game's own data in the way) costs about 0.9 ms a frame whichever ring is used.

## .124's CPU

| | | source |
|---|---|---|
| CPU | AMD Athlon(tm) XP 2400+ (Thoroughbred K7), 1 CPU | `docs/fleet-inventory.md`, the box's own record of 2026-12-22 16:14 (agent 1.106.2) |
| CPUID | AuthenticAMD, family 6, model 8, stepping 1 | same |
| clock | 2005 MHz in the registry; TSC measured 2004.54-2004.55 MHz | same; perf_1221 overlap/overlap2 |
| ISA | FPU, MMX, CMOV, 3DNow!, SSE. **No SSE2** | the agent's `feature_bits` 271 |
| not probed by the agent | MMXExt, 3DNowExt, PRFCHW | ringcost reads them itself (below) |
| caches | L1D 64 KB 2-way, L2 256 KB exclusive, 64-byte lines | the K7 family; ringcost reads CPUID 0x80000005/6 on the box |
| RAM, OS | 255 MB; XP SP3 5.1.2600 | the box's record |

On a K7, **`PREFETCHW` comes with 3DNow!**. The separate PRFCHW bit (CPUID 0x80000001 ECX 8) is
clear on this CPU. A decode that read only that bit would skip every `PREFETCHW` row on `.124`.
`tests/native/test_ringcost_logic.c` pins this decode on the Athlon XP's CPUID values.
`rcstep.py read --expect-cpu AuthenticAMD:6:8` refuses a file whose header names another CPU.

## What runs on the box, and what it changes

Our own `ringcost.exe` runs: [`vcr-kmd/tools/ringcost.c`](../../../tools/ringcost.c), with its
Win32-free half in [`ringcost_logic.h`](../../../tools/ringcost_logic.h), both MIT. It runs once,
hidden, under `EXECW 600`. It uses no Glide, no game, no mode switch, no driver, no registry write
and no access to the card (the quiesce before it writes one agent value: below). It runs at `HIGH_PRIORITY_CLASS` for its measurements, with `Sleep(1)`
between repetitions so the agent still gets the CPU. A JSON line is flushed after every
measurement.

- **Write rows.** One frame of RtCW-sized packets (699,924 bytes in 1,523 packets, from a fixed
  seed) is written with 32-bit stores into each of five rings: `base_16k` (L1-resident, the
  no-miss reference), `plain_64k`, `alias_64k`, `plain_1m` and `alias_1m`. The last is one 64 KB
  page-file section mapped 16 times over 1 MB, built as §3.5 says: reserve, release, map, retry.
  Each ring is measured three ways:
  - `cold`: the caches are emptied before the frame;
  - `warm`: the previous frame is written untimed first;
  - `polluted`: warm, plus a read-modify-write of a 4 MB buffer after every packet, standing in
    for the ICD's own memory traffic `[I]`.

  Each of those runs without `PREFETCHW`, with §3.5's hook (prefetch the next 512 bytes at every
  packet start), and with a prefetch every 64-byte block. The prefetch rows run only if CPUID
  reports `PREFETCHW`. That gives 45 cells of 9 timed frames.
- **Copy rows.** Whole lines are copied from a warm 64 KB source with `mov` (16+16) and with
  `movq` (8+8, then `FEMMS`), in slices of 64, 896 and 4096 bytes. The destinations:
  - `cached_16k`: the issue cost alone;
  - `uncached_64k` (`PAGE_NOCACHE`);
  - `wc_64k` (`PAGE_WRITECOMBINE`), only if Windows grants it.

  **Whether XP gives user mode write-combined memory is decided on the box.** ringcost asks for
  it, reads the protection back with `VirtualQuery`, and times reads from the buffer. If the
  attribute was not granted, or is not in force, it writes a `skipped` line saying so. The copy's
  issue cost is then the `cached_16k` rows, as the design allows. User mode cannot map the card's
  own FIFO.
- **Site row.** `RDTSC`'s own cost, and a stand-in for a trickle site's fast path (`RDTSC` plus
  §5.2's arithmetic). It is not P1's code, which does not exist yet.

**The only things the step changes on the box:**
- `C:\RETRO_AGENT\cr\ringcost_<md8>.exe` and its `.jsonl`. They are deleted at the end and listed
  gone. The folder is the lane's shared step folder; `stage` refuses if it cannot be listed.
- The background processes that `v56k_bench`'s quiesce kills. They come back at the next boot.
- One registry value, by the same quiesce: its `AI_DISABLE` sets the agent's own
  `HKLM\Software\RetroAgent\AIEngine` to 0, which is that switch's default (off), so no
  `retro-infer.exe` runs beside the bench. Every bench in the lane does the same.
- One clean boot.

It writes nothing else: no other registry value, no Glide or ICD, no cfg, no AA switch.

## The run, step by step (`run_ringcost.sh`)

1. Check the exe. `ringcost.md5` names it, its md5 must match, and `exe_check.txt` must hold a
   PASS for it.
2. Move any earlier results to `prev_<mmdd_HHMMSS>/`.
3. Check `.124`'s state with `box_state.py`. It must be one of the two known states:
   - **0100**: 094g `d2c099dc` + ICD 0.1.100 `aa5b20e2`;
   - **0104**: 094i `877684c2` + ICD 0.1.104 `c8a1f86d` (after `deploy0104`).

   Check `local_glides.py` too: there must be no game-local `glide3x.dll`. If either check fails,
   nothing is run.
4. Take `deployhold.py hold 192.168.1.124 40`. If the hold is refused (another job holds `.124`),
   nothing is run. From here all 12 signal traps are set. The EXIT trap is set only after the hold
   is ours, on purpose: an exit before that must not put the box back under another job, and
   `deployhold.py`'s CLI `release` removes whatever hold names the box. A signal between the two
   lines leaves our own hold, which expires by itself.
5. `safe-reboot.py` (it arms the PXE hold and checks activation), then wait 150 s for XP to settle.
6. `rcstep.py clear --save prev_box`: an earlier run's files on the box are saved, then deleted and
   proven gone.
7. `rcstep.py stage`: upload the exe and read it back by md5.
8. `rcstep.py run`: quiesce the box, then `EXECW 600 ringcost.exe --out ...`. The `.jsonl` is
   downloaded whole and read. The header must name `.124`'s CPU, and there must be an `end` line.
   A run that dies leaves `ringcost_partial.jsonl`.
9. Put the box back. From here signals are reported and ignored. `rcstep.py clear --save leftover
   --wait-agent 300` waits for the agent and for a ringcost still running, then ends it and
   deletes this step's files. `local_glides.py` and `box_state.py` must show the state found in
   step 3. Only then is `CLEANED=1` set and the hold released.
10. On the host only: `rcstep.py read` writes `summary.txt` (the tables, and §3.5's verdict).
    `rcstep.py costs` writes `costs.json` (warm, no `PREFETCHW`, `mov`, slice 896) and the
    variants `costs_cold.json`, `costs_polluted.json`, `costs_movq.json`, and, when the CPU has
    `PREFETCHW`, `costs_warm_hook.json` and `costs_warm_block.json`.

**Signals.** These follow retro-3dfx `FINDINGS.md` 2026-12-22 15:45, as in
`glide094l_fifostat/run_fifostat.sh`:
- Every box step runs in its own session (`setsid`, SIGINT at its default).
- All of INT, TERM, HUP, QUIT, USR1, USR2, ALRM, PIPE, XCPU, XFSZ, VTALRM and PROF are trapped.
- An early end stops the running step before the put-back: SIGINT, then 180 s; SIGINT, then 60 s;
  SIGTERM, then 20 s. A step still running after that leaves the box alone and the hold held, and
  says so loudly.
- During the put-back every signal is reported and ignored. PIPE and XFSZ are ignored silently.

**How long.**
- The bench: about 10-20 s on `.124`. This is an estimate: most of it is XP's 10-16 ms
  `Sleep(1)` across about 500-600 repetitions. Under Wine on the dev host it took 1.2 s.
- The whole step: about 7-8 minutes (the reboot 2-3, the settle 2.5, the rest about 2).
- The 40-minute hold leaves a wide margin, and it expires by itself.

## The clean boot: the lane's convention, kept on purpose

`perf_1221/QUEUE.txt` says *"A step makes its own clean boot and takes and releases its own
deployhold"*, and this step does both. A CPU-only microbench might look as if it could skip the
reboot. It does not, for four reasons:

- **The previous queue step decides what is running.** A game left running, `glidelab`, a hung
  `EXECW` child or a half-finished sync would compete for the one CPU and its 256 KB L2 during a
  measurement of cache misses. That would show up as inflated miss costs, not as an error. A boot
  plus the bench quiesce gives the background every bench cell in this lane had.
- **These numbers are applied to measurements made after clean boots.** overlap/overlap2's
  940-byte lead was measured that way. The `glide094l_fifostat` traces will be too: its rounds
  start from one clean boot. Comparing a cost from a warm, aged session against them would mix
  two machines.
- **XP's memory state.** The aliased ring is a page-file-backed section, and the cold rows evict
  through a 4 MB buffer on a 255 MB box. After a boot and a 150 s settle, the standby list and
  the working sets are the same every time.
- **The cost is small and the risk is handled.** The reboot is `safe-reboot.py` (PXE hold armed,
  activation checked). No AA or `Diag\SliAA` state is involved: this step arms nothing.

## Arming it (the coordinator's decision, not done here)

1. Run `DRY_RUN=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_1222/ringcost/run_ringcost.sh`.
   It is fully offline: every box step is printed, not taken. rcstep's selftest, the reader on
   the Wine run (accepted, and refused as `.124`'s numbers), and the costs-to-`shadowsim` chain on
   a generated trace all run under `guard.py`, which blocks any socket, subprocess or exec. The
   Wine run's costs are made without `--expect-cpu`, so the chain must show them NOT MEASURED and
   shadowsim.py's overall line PROVISIONAL, with the reason printed. It ends `DRY RESULT: every
   step planned, nothing talked to the box`. `DRY_STATE=0104` plans for the other box state.
2. Make sure the exe is present. It is not committed: `bash .../ringcost/build.sh` rebuilds the
   same bytes from the same sources with the same mingw (two builds gave one md5). A different
   compiler makes a different md5, and the step refuses it. In that case run `build.sh`, then
   `wine_check.sh`, and commit the new `ringcost.md5`, `exe_check.txt` and `wine_check/`.
3. `touch voodoo-cleanroom/vcr-kmd/evidence/perf_1222/ringcost/READY`.
4. Append this line to `voodoo-cleanroom/vcr-kmd/evidence/perf_1221/QUEUE.txt`:

       ../perf_1222/ringcost ../perf_1222/ringcost/run_ringcost.sh

   The queue runner (`perf_1221/queue_main_1222.sh` on 2026-12-22) runs `bash <script> > <log>
   2>&1` from the repo top, one step at a time, and marks the step done whatever its exit code. It
   re-reads the list before every step and takes the first line not done whose folder holds
   `READY`; it ends when every line is done or nothing has been runnable for 3 hours. If its log
   already ends `queue-main-c done`, the line waits until the runner is started again.

The step accepts either box state and writes neither the Glide nor the ICD, so it can run
anywhere in the queue. It does not need the fifostat traces.

## Files

| file | what | committed |
|---|---|---|
| `build.sh` | builds `ringcost_<md8>.exe` with glidelab's compiler (`i686-w64-mingw32-gcc -O2 -march=i586 -static`, `-Wall -Wextra -Werror`, XP's WINVER), then runs `exe_check.py`. `RINGCOST_OUT=<dir>` writes the exe, `ringcost.md5` and `exe_check.txt` there instead (the test's rebuild comparison uses it) | yes |
| `ringcost_<md8>.exe` | the program | **no** (a binary); `build.sh` rebuilds it |
| `ringcost.md5` | the one exe the step runs | yes |
| `exe_check.py`, `exe_check.txt` | the exe's PE checks: PE32 i386 console, subsystem 5.1 or lower, imports only from `kernel32`/`msvcrt` and each one in XP SP3's export tables (`scripts/3dfx/3dfxctl/xp_exports/`), no SSE/SSE2 instruction at all, MMX/3DNow!/`PREFETCHW` only inside the four CPUID-gated functions | yes |
| `wine_check.sh`, `wine_check/` | the exe run under Wine 8 (`retro-wine:bookworm`, `--network none`) on the dev host: rc 0, exit 2 on a bad argument or output, the reader accepts its file and refuses it as `.124`'s, and NOCACHE/WC (not in force under Wine) are reported skipped, never measured | yes |
| `rcstep.py` | the box chores (`clear`, `stage`, `run`), the reader (`read`), `costs`, and `selftest` (every chore against a simulated box) | yes |
| `run_ringcost.sh` | the queue step (above) | yes |
| `checks/mut_step.py`, `checks/mut_step.txt` | breaks one rule of `run_ringcost.sh` at a time and runs the tests against the copy: 17 mutations, 17 caught | yes |

Tests:
- `tests/python/test_ringcost_step.py`, 38 tests, offline. They cover:
  - the selftest under the guard;
  - the reader's refusals and the CPU guard;
  - the costs, and `shadowsim.load_costs` on them: measured only with the CPU checked, and
    shadowsim.py MEASURED on a trace from the same clock, PROVISIONAL (with why) without;
  - the twelve traps and their order;
  - "never arms itself";
  - the dry run, with every `python3` under the guard and nothing written into the folders;
  - the real path over a logging `python3` stub in a scratch repo: every refusal, the put-back
    on every early exit, each of the 12 signals during the bench, signals during the put-back
    (after the end path, and after a failed step in the EXIT trap's own put-back), and a bench
    that will not stop;
  - the committed md5 against a rebuild;
  - `exe_check` failing planted SSE2 and ungated MMX instructions.
- `tests/native/test_ringcost_logic.c`, 6 tests: the CPUID decode on the Athlon XP's values
  (`PREFETCHW` from 3DNow! with the PRFCHW bit clear), the packet stream, the ring wrap, the
  median and the JSON text.

## The JSON lines (`ringcost.jsonl`, version "1")

The file starts with one `header` line: CPUID raw and decoded, `tsc_hz` (the median of three
200 ms calibrations against `QueryPerformanceCounter`), the OS, the arguments and the frame. Each
of the following kinds of line then appears one or more times:

- `ring`: how each ring was made, and its views;
- `dst`: each destination's protection, asked for and granted, its read cycles a line, and
  `in_force`;
- `rdtsc`;
- `write`: `ring`, `temp`, `pfw`, `pfw_dist`, `pollute_x`, `cycles_min/med/max`, `cpb_med`,
  `ms_med`;
- `copy`: `dst`, `insn`, `mmx_end`, `slice`, `cpb_med`, `mbps_med`, `cycles_per_slice_med`;
- `site`;
- `skipped`: what was not measured, and why.

The file ends with `end` (`lines`, `elapsed_ms`). A failed allocation writes an `error` line and
exits 1. `rcstep.py read` refuses any of these:
- an empty file, a torn last line, or a missing or second `header`;
- an unknown line type, a line after `end`, a missing `end`, or an `end` whose count does not
  match;
- no write rows, or a bad `tsc_hz`;
- with `--expect-cpu`, another CPU.

## Open until it runs

- **WC.** Every miss and copy number, and whether XP SP3 grants user-mode `PAGE_WRITECOMBINE`,
  is unknown until `.124` answers. Under Wine it was not granted.
- **Pollution.** The `polluted` rows' 4 MB read-modify-write is a stand-in for the ICD's traffic
  `[I]`. RtCW's real L2 pressure is only known from P1 on the box.
- **Site cost.** The site row is a stand-in. P1's real site cost replaces it.
