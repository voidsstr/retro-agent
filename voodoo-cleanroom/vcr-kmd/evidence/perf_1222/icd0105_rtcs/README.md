# ICD 0.1.105: the Counter-Strike and RtCW verdicts, then Counter-Strike's slowdown diagnosed (`.124`, clean-room lane, NOT RUN)

A queue step for `.124` (V5 6000 on vcr-kmd), written and tested on the host on 2026-12-22. It has
two goals:

- **Goal A.** Give ICD 0.1.105 (`a73eb2b5`) the two verdicts its release gate (`../../perf_1221/icd0105`)
  could not give against 0.1.104 (`c8a1f86d`): Counter-Strike 1.6 1024x768x32 and RtCW 1024x768x16.
  Both run in one clean cfg 5 boot, with nothing that can be force-killed before them.
- **Goal B.** Then, on 0.1.105, diagnose Counter-Strike's slowdown after a Serious Sam TSE run. Boot 1
  closes TSE with the bench's normal 10 s. Boot 2, the control, gives TSE 60 s to exit.

## Status: NOT RUN

Nothing here has touched the box. The coordinator arms the step: it creates `READY` in this folder and
adds this line to `../../perf_1221/QUEUE.txt`:

    ../perf_1222/icd0105_rtcs ../perf_1222/icd0105_rtcs/run_gate.sh

The queue then writes the step's output to `run_gate.log` here. `run_gate.sh` does not count that file
as an earlier run's output.

## Why

- **The gate's two missing verdicts.** After the DOOM 3 redo (`../icd0105_d3redo/summary.txt`), 14 of
  the gate's 16 required criteria pass. The other two gave NO VERDICT:
  - **speed rt16.** One 0.1.104 run (`rt16_o4`) stalled inside the demo: its demo body ran 45.97 fps
    while the game reported 103.1. The other seven runs were 105.0-106.6. A disturbed arm gives no
    verdict, never a wider allowance.
  - **speed cs.** The same 0.1.105 DLL ran at two speeds in one boot (the gate's README, "Result"):

| round | ICD | warm-ups | timed |
|---|---|---|---|
| `sys_105a` | 0.1.105 | 51.2, 109.8, 129.5, 130.2 | **130.5, 130.1** |
| *TSE runs: both force-killed 10 s after WM_CLOSE* | | | |
| `sys_104` | 0.1.104 | 54.4, 81.1, 84.7 | 92.5, 97.1, 100.0, 101.0 (still climbing) |
| *TSE runs: two of three force-killed* | | | |
| `sys_105b` | 0.1.105 | 53.7, 79.8, 82.8 | 88.5, 93.4 (still climbing) |

  The slow runs were 22-32 % below the fast ones. The bench's `mem_avail_mb` read 173-174 MB in the
  fast timed runs and 168-170 MB in the slow ones. At 20:35, the second of
  `sys_105a`'s forced kills, the kernel ring holds `engine reset (stale command FIFO)` for the killed
  process (`../../perf_1221/icd0105/round_sys_104/ring_cfg5.txt`). Nothing shows a cause.

- **What this step changes.** Goal A puts Counter-Strike first in a fresh boot, then RtCW, and runs no
  TSE before them. Goal B tries to make the slowdown happen once (boot 1) and not happen once (boot 2),
  with read-only snapshots around each TSE run.

## What it runs

### The rounds

Every round goes through `scripts/benchmarks/v56k_aa_round.py --cfg 5` (cfg 5 = 4 chips, no AA). Only
`sys_105a` and `b2_pre` reboot, through the round's own `safe-reboot.py`; every other round is
`--no-reboot`. Our h5 Glide 094i (`877684c2`) is put beside every game (`V56K_CLEANROOM_GLIDE`), as the
gate had it.

| round | boot | ICD | cells | runs |
|---|---|---|---|---|
| `sys_105a` | 1 (reboot) | 0.1.105 as the system ICD (`restore_icd.py`, read back) | `cs_warm`..`cs_warm5`, `cs_r1`, `cs_r2` | 7 CS |
| `sys_104` | 1 | 0.1.104 as the system ICD | `cs_warm`..`cs_warm5`, `cs_o1`..`cs_o4` | 9 CS |
| `sys_105b` | 1 | 0.1.105 as the system ICD | `cs_warm`..`cs_warm5`, `cs_r3`, `cs_r4` | 7 CS |
| `rt_105a` | 1 | 0.1.105, staged by the rtcw lane (`V56K_CLEANROOM_ICD`) | the gate's `rt16_warm`, `rt16_r1`, `rt16_r2` | 3 RtCW |
| `rt_104` | 1 | 0.1.104 (`V56K_ALLOW_ICD_DOWNGRADE=1`) | `rt16_warm`, `rt16_o1`..`rt16_o4` | 5 RtCW |
| `rt_105b` | 1 | 0.1.105 | `rt16_warm`, `rt16_r3`, `rt16_r4` | 3 RtCW |
| *snapshot `S0`* | 1 | 0.1.105 as the system ICD (read back) | | |
| `b1_pre` | 1 | 0.1.105 | `cs_warm`..`cs_warm5`, `cs_pre1`..`cs_pre3` | 8 CS |
| *snapshot `S0T`* | 1 | | | |
| `b1_tse` | 1 | 0.1.105 | `tse_b1_warm`: the bench's normal 10 s close | 1 TSE |
| *snapshot `S1`* | 1 | | | |
| `b1_post` | 1 | 0.1.105 | `cs_post1_warm`, `cs_post2`..`cs_post5` (all five measured) | 5 CS |
| *snapshot `S2`* | 1 | | | |
| `b2_pre` | 2 (reboot) | 0.1.105 as the system ICD (read back) | `cs_warm`..`cs_warm5`, `cs_pre1`..`cs_pre3` | 8 CS |
| *snapshot `C0T`* | 2 | | | |
| `b2_tse` | 2 | 0.1.105 | `tse_b2_warm` with `FX_GLIDE_STATS` set: 60 s to exit | 1 TSE |
| *snapshot `C1`* | 2 | | | |
| `b2_post` | 2 | 0.1.105 | as `b1_post` | 5 CS |
| *snapshot `C2`* | 2 | | | |

Twelve rounds and 62 cells: goal A has 23 Counter-Strike and 11 RtCW runs, goal B has 26
Counter-Strike and 2 TSE runs. There are seven snapshots. No DOOM 3 runs anywhere.

- **Counter-Strike's warm-ups.** In a fresh boot Counter-Strike climbs 51, 110, 129, 130. The first run
  after another title or an ICD swap is slow again (about 54). gatesum calls a round "still warming up"
  when its first timed run is more than 3 % below that round's fastest. The gate gave `sys_105a` 4
  warm-ups and the other two CS rounds 3; this step gives every CS round 5.
- **RtCW.** The cells are the gate's own: `rtcssum.py --plan` compares them entry for entry with the
  gate's `main_*` RtCW cells. The timed runs write frame records (`RETROGL_PROF`, with
  `RETROGL_PROF_STACK=1`). They are fetched into `prof/` after each round, for the demo-body fps.
- **Names.** `v56k_aa_round.py` wants each title's first cell in a cells file to be a `*_warm`. That is
  why the lone TSE cells are `tse_b1_warm` and `tse_b2_warm`, and why `b1_post` starts with
  `cs_post1_warm`. The diagnosis measures `cs_post1_warm` like the other post runs.
- **Additions to the plan as asked.** The asked plan has three snapshots in boot 1 and two in boot 2.
  This step adds `S0T` and `C0T`, taken just before each TSE run. It also adds 5 Counter-Strike
  warm-ups before boot 1's three timed runs, because RtCW runs just before them.
- **Each round's ICD log.** `C:\retrogl.log` is emptied before every round and fetched after it into
  `icdlog_<round>.log`.

### The control (boot 2)

- `v56k_bench.py` gives a game 10 s to close after WM_CLOSE, then forces it. It gives 60 s when the cell
  sets `RETROGL_PROF` or `FX_GLIDE_STATS` (`close_wait_s`, `EXIT_FILE_ENV`). `b2_tse` sets
  `FX_GLIDE_STATS` only to get that 60 s.
- Nothing in this stack reads the variable. The string is in neither 094i (`877684c2`) nor 0.1.105
  (`a73eb2b5`), as ASCII or UTF-16, and the bench uses it only for the wait.
  `test_plan_the_control_tse_gets_60_s_to_exit_and_boot_1s_the_benchs_normal_10` checks all of this.
- **The control is VOID if** its TSE run was forced anyway, could not be killed, did not run, or its
  close cannot be confirmed. The summary says so.
- Boot 2 also differs from boot 1 in being a second boot. One boot of each is not a rate.

## How it is judged

### Goal A: the gate's own `gatesum.py`

- `rtcssum.py` loads `../../perf_1221/icd0105/gatesum.py` as a module and calls it. Nothing is copied.
- gatesum's functions take no list of rounds. `cells()`, `speed()` (with its Counter-Strike "still
  warming up" check), `icd_rounds()` and `plan_problems()` read the module globals `ROUNDS`, `PLAN` and
  `PLAN_PROOF`. So `rtcssum.py` rebinds those three, and nothing else, before calling:
  - `ROUNDS` = this step's six goal-A rounds;
  - `PLAN` = 4 timed runs per arm for `cs` and for `rt16`;
  - `PLAN_PROOF` = none.
- It then calls gatesum's `cells`, `speed` (for `cs` and `rt16`), `cells_criterion`, `icd_rounds`,
  `box_restored` and `plan_problems`. Every threshold is gatesum's:
  - CS_CLIMB 3 %;
  - SPREAD_MAX: 3 % for cs, 2 % for rt16;
  - RT_GAME_SPREAD_MAX 5 %;
  - PASS when 0.1.105 is no slower than the noise allows.
- The RtCW demo-body method is gatesum's too (`../../perf_1221/rtmodes`).
- `test_sum_its_thresholds_are_gatesums_not_copies` shows the reuse. It changes gatesum's `CS_CLIMB` and
  rt16 ceiling in a loaded copy, and rtcssum's verdicts move with them. The verdict lines in the summary
  are the lines gatesum's `speed()` returns when called directly on the same folder.

### The full verdict

The line `== ICD 0.1.105 FULL VERDICT: PASS - 16 of 16 ...` needs all of these:

- `../icd0105_d3redo/summary.txt` holds the gate's 16 required criteria. The 14 other than `speed rt16`
  and `speed cs` must be PASS.
- `speed cs` and `speed rt16` here are PASS.
- This step's own `cells` and `icd log` are PASS: the runs were on the arm's ICD and on 094i. The gate
  requires the same of its own runs.

Otherwise the line says `NOT PASSED` and why. `run_gate.sh` and `rtcssum.py` exit 1 unless it is PASS.

### Goal B: the DIAGNOSIS

The diagnosis is this step's own. It reports what the data shows and never claims a cause.

- **The table.** For each boot:
  - Counter-Strike fps in run order before the TSE run (`|` marks the timed runs) and after it;
  - the best run and the mean of the bench's `mem_avail_mb`;
  - the TSE run's fps and how it closed;
  - a run-by-run comparison from each round's start.
- **How the TSE run closed** is read from `v56k_bench.py`'s own words:
  - **forced:** the cell log says `... was still running <n> s after WM_CLOSE and was FORCE-killed`.
    A bare `FORCE` is never matched: every cell log carries `FX_GL_FORCE_16BPP_TEXTURES`.
  - **unkillable:** the row's status is `hung-unkillable`.
  - **clean:** the cell measured (bench exit 0, status ok), and Serious Sam's `cleanup:` line is in the
    cell log. The bench skips that cleanup only when taskkill itself timed out. A measured cell then
    has no other word for it, so without the line the close is **unknown**.
  - The ICD log's PROCESS_DETACH count is shown but not used. In the gate's `sys_104`, TSE processes
    the bench force-killed reached PROCESS_DETACH too.
- **The marks**, per boot. The best run after the TSE is compared with the best timed run before it:
  - **REPRODUCED:** more than 10 % below.
  - **NOT REPRODUCED:** within gatesum's CS spread ceiling (3 %).
  - **UNCLEAR:** between the two marks. Also UNCLEAR when the runs before the TSE were already more than
    10 % below this step's fastest goal-A 0.1.105 run: the boot was not in the fast regime.
  - **NO DATA:** no timed run before the TSE, or fewer than 3 runs after it.
- **The sentences.** The summary says plainly whether the slowdown reproduced and whether the
  clean-exit control avoided it, or that the control is VOID.
  - It also says when boot 1's TSE run exited by itself: that boot then did not test a forced kill.
    In the gate, 3 of 7 TSE closes were clean.
  - It names any other forced close in the same boot, before or after the TSE run.
  - It ends with `No cause is claimed`.
- **The snapshot tables.** Per boot:
  - every field that differs between the snapshots, with the unchanged ones listed on one line;
  - processes that appeared or went, and the same name under a new pid;
  - thread counts that changed;
  - the kernel ring lines between two snapshots: WARN and ERROR grouped by their text with the numbers
    taken out, INFO lines new in this boot, and the snapshot's own query lines labelled as such.

## The snapshots (`snap.py`)

A snapshot is taken only while no game runs. It reads, writes each item to its own file in
`snap_<tag>/`, and records how each item answered in `snap.json`.

| order | agent command | file | why it changes nothing on the box |
|---|---|---|---|
| 1 | `PING` | | the agent answers |
| 2 | `PROCLIST` | `proclist.json` | `agent/src/process.c` handle_proclist: one CreateToolhelp32Snapshot walk. A game running (`v56k_aa_round.GLIDE_APPS`, plus doom3.exe and maxpayne.exe) stops the snapshot here: exit 3, nothing more asked |
| 3 | `SYSINFO` | `sysinfo.json` | `agent/src/sysinfo.c` add_memory_info: GlobalMemoryStatus inside the agent. This is the "physical memory free" item |
| 4 | `DISPLAYCFG get` | `displaycfg.json` | `agent/src/display.c` display_get: EnumDisplaySettings(ENUM_CURRENT_SETTINGS) |
| 5 | `EXEC C:\vcr\vcrctl.exe info` | `vcrctl_info.txt` | below. The monitor's EDID serial is blanked (`tools/silicon_battery.blank_edid_serial`), or the whole EDID dropped |
| 6 | `EXEC C:\vcr\vcrctl.exe clock` | `vcrctl_clock.txt` | below (no argument = GET) |
| 7 | `EXEC C:\vcr\vcrctl.exe fifo` | `vcrctl_fifo.txt` | below (no `--guard` = QUERY) |
| 8 | `EXEC cmd /c C:\vcr\vcrctl.exe log > C:\vcr\ring_rtcs_<tag>.txt 2>&1`, then `DOWNLOAD` | `ring_rtcs_<tag>.txt` | `v56k_aa_round.save_ring`, the same call every round makes at its end |
| 9 | `PING` | | the agent still answers; if not, exit 2 and the step stops |

- **Physical memory comes from SYSINFO, not wmic.** A `wmic` one-liner would start `wmiprvse.exe`. The
  bench quiesces that process before every cell, so the snapshot would change what the next snapshot
  reads.
- **The vcrctl queries.** `vcrctl` talks to the display driver through ExtEscape on `GetDC(NULL)`
  (`tools/vcrctl.c` main, 2486/2506):
  - **`info`** (`vcrctl.c` cmd_info 218-293; `VCR_ESC_INFO` at 223, `VCR_ESC_DD_STATS` at 286):
    - `display/vcrdd_escape.c` 326-328 passes INFO straight to `IOCTL_VCR_INFO`.
    - `miniport/vcrmp.c` 818-828 answers with `fill_info` (397-505), which copies driver state and has
      no `VcrRd`, `VcrWr` or mapping in it.
    - DD_STATS (`vcrdd_escape.c` 414-421) copies four PDEV fields.
  - **`log`** (`vcrctl.c` cmd_log 301-329): `VCR_ESC_LOG_READ` goes to `IOCTL_VCR_LOG_READ`
    (`vcrdd_escape.c` 330-332, `vcrmp.c` 833-845, `VcrLogRead`). Of the IOCTLs vcrctl sends here, it is
    the only one the miniport does not log (`vcrmp.c` 932).
  - **`fifo`** (`vcrctl.c` cmd_fifo 2335-2396): line 2351 sets `rq.op = guard ? GUARD : QUERY`, and
    the snapshot passes no `--guard`.
    - The display DLL (`display/vcrdd_2d.c` VcrDdFifoEscape 896-936) quiesces only for a GUARD (917).
      For a QUERY it returns at 925.
    - The miniport (`miniport/vcrmp_hw.c` VcrFifoGuard 260-360) reads `STATUS`, both FIFOs' registers
      and the slaves' baseSize with `VcrRd` (277-309).
    - It counts live Glide owners with forget = 0, so none is dropped (289; `vcrmp_map.c` 204-235).
    - The only register write and the engine reset are under `if (guard && r == VCR_FG_RESET)` (294).
  - **`clock`** (`vcrctl.c` cmd_clock 2228-2268): line 2238 sets `VCR_CLOCK_OP_GET`.
    - The display DLL (`vcrdd_escape.c` 361-397) turns only a SET or RESTORE into a GET.
    - The miniport's `VcrCoreClock` (`vcrmp_clock.c` 184-207) reads `pllCtrl1` per chip (`clk_fill`
      173-182) and returns at 206-207 for a GET.
  - None of the four writes a register, maps the LFB, or needs a `Diag` switch.
- **What a snapshot does change**, all of it outside the card:
  - **The FIFO query's bookkeeping.** It updates the miniport's failed-reset count (`vcrmp_hw.c` 308): a
    query that finds both FIFOs off ends a give-up count. It also updates the display DLL's copy of
    that count (`vcrdd_2d.c` 923). The query logs at DEBUG, or at WARN when it ends a count
    (`vcrmp_hw.c` 324-334).
  - **The clock's boot word.** The first clock request caches each chip's boot `pllCtrl1` if boot did
    not (`VcrCoreClockCapture`, `vcrmp_clock.c` 102-119; boot captures it at `vcrmp.c` 222). That
    logs `core clock at first request`.
  - **The ring and the box.** Every other IOCTL the snapshot sends logs one TRACE line (`vcrmp.c`
    932-934). The ring dump stays on the box as `C:\vcr\ring_rtcs_<tag>.txt`, as every round's does.
    Each `EXEC` starts `vcrctl.exe`, or `cmd` for the ring.
  - `rtcssum.py` labels the snapshot's own lines in the ring windows.
  - **The clock query goes beyond the task's list** (info, fifo, ring). It reads only, and an older
    vcrctl that does not know it answers `ok:false`.
- **Exit codes.**
  - 0: every item answered.
  - 1: an item could not be read, or a vcrctl query hung. The item is recorded and the step goes on.
    After a hang (an exception, or no JSON after the agent's 60 s EXEC limit) the remaining queries are
    NOT ASKED.
  - 2: the agent did not answer. The step stops: the box may have frozen.
  - 3: a game runs, or PROCLIST could not say. The step stops.
  - 4: `snap.json` exists already. Nothing is overwritten.

## Safety, as the gate and the redo do it

- **The deployhold.** The step holds `.124` off autodeploy before every step (240 min). It refreshes the
  hold to 30 min for the put-back and releases it by holder name only.
- **The put-back.** The box is put back as found: `gatebox.py glides --clean`, `restore_icd.py --local`
  with the baseline found at the start (0.1.100 + 094g, or 0.1.104 + 094i), then `box_state.py` and
  `local_glides.py`. The put-back runs at the end and from the EXIT trap.
- **Signals.** All twelve catchable terminating signals are trapped. The put-back quiets them before it
  starts, so a second signal cannot end it halfway.
- **A round that does not finish stops the step.** Nothing is launched after it. A frozen box (round
  exit 6), a wedged board (exit 10 with `THE BOARD IS WEDGED`), a refused safe-reboot (exit 2) and the
  other exits are each said by name. A snapshot that finds the agent dead or a game running stops the
  step too.
  - After a failed round, its ICD log and (RtCW) frame records are still fetched. Those are reads, not
    launches.
- **AA and reboots.** cfg 5 only, so there is no AA. A reboot happens only through `v56k_aa_round.py`'s
  safe-reboot, never a bare `REBOOT`.
- **No glideprobe between rounds.** The gate's `gatebox.py alive` launches glideprobe, which would
  change the state being diagnosed. The rounds' own preflight and the snapshots' PROCLIST do that job.
- **Refusing an old run.** The step refuses to start when this folder already holds an earlier run's
  outputs.

## Time

Estimated from the gate's cell times:

- a Counter-Strike cell: 63-69 s first in a round, then 41-48 s;
- a TSE cell: 217-224 s;
- an RtCW cell: 57-64 s;
- a reboot: about 4.8 min before a round's first cell;
- a snapshot: about 1 min (an estimate; it is new).

| part | estimate |
|---|---|
| start checks, baseline, hold | 1 min |
| `sys_105a` (reboot + 7 CS) | 10.4 min |
| `sys_104` (9 CS) | 7.3 min |
| `sys_105b` (7 CS) | 5.8 min |
| RtCW, 11 cells and the frame records | 12 min |
| goal B boot 1 (4 snapshots, 8 CS, 1 TSE, 5 CS) | 18.4 min |
| goal B boot 2 (reboot, 8 CS, 3 snapshots, 1 TSE with up to 60 s to exit, 5 CS) | 22.6 min |
| put-back and summary | 1 min |
| **total** | **about 80 minutes (70-95)** |

## DRY_RUN=1

`DRY_RUN=1 bash run_gate.sh` makes no box contact:

- The local checks run.
- Every box step is printed `DRY (not run): ...`.
- Every round is planned by `v56k_aa_round.py --dry-run`, and `snap.py` and `rtcssum.py` by `--plan`,
  each under `../../perf_1221/glide094j_copyplan/checks/guard.py`, which refuses any socket or child
  process.
- Outputs go to `DRY_OUT` (a temp folder by default). Nothing is written here and no hold is taken.

It ends `DRY RUN OK: 12 of 12 rounds planned, 7 snapshots, no box contact`.

## Tests

`tests/python/test_icd0105_rtcs.py` (48 tests, host only, nothing reaches a network):

- **The plan.** Order, cells and the control's wait.
- **`run_gate.sh` with every `python3` recorded.** These tests cover:
  - the order;
  - the holds;
  - the two reboots;
  - the arms' DLLs and environment;
  - the put-back at the end, from the EXIT trap and on six signals;
  - a second signal during the put-back, and a signal during the end-of-run put-back with none before it;
  - the stop after a failed round, a refused hold and a bad snapshot;
  - the refusal of an earlier run's outputs.
- **The real DRY run.** It runs with an audit hook in every `python3` and the network commands replaced.
  Nothing reaches out and nothing is written here.
- **`rtcssum.py` on synthetic folders** (from the gate's `checks/mksyn.py` and the real rtmodes frame
  records):
  - a clean fast regime gets gatesum's PASS;
  - a round still warming up gives NO VERDICT;
  - the gate's real stalled `rt16_o4` gives NO VERDICT;
  - the full verdict line;
  - every diagnosis case and the snapshot diffs.
- **`snap.py` against a fake agent.** Only the planned reads are sent, and the EDID serial is never kept.
  Also covered: a running game, an agent dead at the start or gone by the closing PING, an old vcrctl, and
  a hung vcrctl (an exception, or no JSON at the EXEC limit).

## Files

| file | what |
|---|---|
| `run_gate.sh` | the step |
| `snap.py` | one read-only snapshot (`--plan` prints what it asks) |
| `rtcssum.py` | `summary.txt`: goal A by gatesum.py, the full verdict line, the DIAGNOSIS (`--plan` checks the cells files) |
| `cells_<round>.json` | the twelve rounds' cells |
| outputs | `round_<round>/` and `round_<round>.log` (each with `ring_cfg5.txt`), `icdlog_<round>.log`, `prof/` and `prof_rt_*.txt`, `snap_<tag>/`, `box_state_*.txt`, `local_glides_*.txt`, `glides_after.txt`, `rtcssum.log`, `summary.txt`, and the queue's `run_gate.log` |

## Not known in advance

- **The box's vcrctl.** `C:\vcr\vcrctl.exe` may be older than this tree. `fifo` or `clock` may then
  answer `ok:false`. That is recorded and the step goes on.
- **Boot 1's TSE run may exit by itself within 10 s.** That happened in 3 of the gate's 7 TSE runs.
  Boot 1 then does not test a forced kill, and the summary says so. The gate's slow regime followed
  two forced kills in a row; this step forces at most one.
- **A run the bench measured but could not kill** (taskkill timed out) is read as an unknown close,
  never as a clean one.
