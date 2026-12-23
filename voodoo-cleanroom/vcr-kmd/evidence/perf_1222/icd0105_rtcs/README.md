# ICD 0.1.105: the Counter-Strike and RtCW verdicts, then Counter-Strike's slowdown diagnosed (`.124`, clean-room lane, RAN 2026-12-23)

A queue step for `.124` (V5 6000 on vcr-kmd), written and tested on the host on 2026-12-22. It has
two goals:

- **Goal A.** Give ICD 0.1.105 (`a73eb2b5`) the two verdicts its release gate (`../../perf_1221/icd0105`)
  could not give against 0.1.104 (`c8a1f86d`): Counter-Strike 1.6 1024x768x32 and RtCW 1024x768x16.
  Both run in one clean cfg 5 boot of their own, with nothing that can be force-killed before them.
- **Goal B.** Then, on 0.1.105, diagnose Counter-Strike's slowdown after a Serious Sam TSE run, in two
  more boots. Each starts with its own safe-reboot. Boot 1 closes TSE with the bench's normal 10 s.
  Boot 2, the control, gives TSE 60 s to exit.

## Status: RAN on `.124`, 2026-12-23 01:58-03:11 (exit 1)

The queue ran it from 01:58:56 to 03:11:26: three safe-reboots, 34 timed and warm-up cells, six
snapshots, the put-back. **As run, both verdicts were NO VERDICT again. On the re-read the next day
(host only), RtCW PASSES; Counter-Strike is still NO VERDICT.** The box was put back as found.

## Result (2026-12-23)

**RtCW 1024x768x16: PASS on the re-read, +0.11 %.** As run, `rtcssum.py` gave NO VERDICT: two of
0.1.104's four demo bodies read 44.88 and 44.13 fps while the game printed 102.2 and 102.4. They were
not stalls. The frame-window finder (`../../perf_1221/rtmodes`) takes the map load to be the last frame
before 300 over 250 ms that is followed by one under 1 ms; in these two runs the frame after the load
took 86 and 40 ms, so the finder returned the earlier load near frame 12 and the window held the
loading screen. The same thing had happened to the release gate's `rt16_o4` (45.97 fps), and to
`../../perf_1221/rtstk`'s one run (41.51). `gatesum.py` now checks each window against the game's own
clock (`RT_ALIGN_MAX`, below), and the re-read (`reread_1223_summary.txt`) reads:

| | runs | demo body, fps | spread |
|---|---|---|---|
| 0.1.105 (`a73eb2b5`) | r1-r4 | 105.07, 105.82, 106.20, 106.58 (mean 105.92) | 1.43 % |
| 0.1.104 (`c8a1f86d`) | o1-o4 | **105.76**, **105.91**, 105.52, 106.02 (mean 105.80) | 0.48 % |

Bold: re-aligned (the load at frames 76 and 75, not 12). The game's own fps agrees: 101.1-104.4 for
0.1.105, 102.2-103.1 for 0.1.104.

**Counter-Strike 1.6 1024x768x32: NO VERDICT.** `gatesum.py`'s rule: a round whose first timed run
is more than 3 % below its fastest is still warming up. Two of the three goal-A rounds were:

| round | ICD | warm-ups | timed |
|---|---|---|---|
| `sys_105a` (fresh boot) | 0.1.105 | 43.1, 56.6, 60.4, 60.9, 69.8 | 80.4, 87.0 |
| `sys_104` | 0.1.104 | 108.1, 127.7, 122.8, 118.3, 128.3 | 127.4, 131.5, 130.6, 129.3 |
| `sys_105b` | 0.1.105 | 117.4, 130.1, 131.5, 106.3, 112.2 | 108.8, 110.5 |

`sys_104`'s first timed run is 3.1 % below its fastest. `sys_105b` ran 130-131 fps in its second and
third warm-ups, then 106-112 for the rest. Nothing in this step shows why.

**What the step found about Counter-Strike on this box.** After each of the three safe-reboots, CS
needed about eight runs to reach full speed, with no TSE run and no forced kill before it:

| boot | CS fps, run by run from the boot |
|---|---|
| goal A (`sys_105a`) | 43.1, 56.6, 60.4, 60.9, 69.8, 80.4, 87.0 (then 0.1.104 from 108.1) |
| boot 1 (`b1_pre`) | 46.7, 59.9, 62.7, 61.0, 76.6, 84.9, 103.8, 126.9 |
| boot 2 (`b2_pre`) | 43.5, 60.3, 60.3, 62.1, 67.4, 87.1, 111.7, 130.2 |

After one TSE run that closed by itself, the climb was shorter: 63.0, 108.1, 132.7 (boot 1) and 60.2,
104.3, 130.2 (boot 2).

The bench's `mem_avail_mb` on each row (host-side re-read of the `results.csv` files) climbs with the
first post-boot runs: 129-131 MB in the first, 157-171 by the fifth, 171-174 from the sixth on. But
the fps go on climbing after it stops (boot 1: 85, 104, 127 fps at 172-173 MB), and after the TSE run
the first two runs were slow with 174-177 MB available. So free memory is not what CS waits for. A
file cache that a cold boot, or a large game run in between, has emptied would fit both [I]; hard
page reads per run would show it. The fastest runs, 0.1.105 132.7 and 131.8 and 0.1.104 131.5, are within 1 %
of each other. The release gate's `sys_105a` was fast within four runs; it ran more than three hours
into its boot.

**Goal B: NOT REPRODUCED, no contrast.** In both boots the TSE run exited by itself (boot 1 inside its
10 s, boot 2 inside its 60 s), so no forced kill happened and the step could not set one against a
clean exit. CS's best run after the TSE run was 4.5 % (boot 1) and 1.2 % (boot 2) faster than its best
before. Between the snapshots no process appeared or went, `avail_mb` stayed 174-180, and the kernel
ring gained only `hwcext 17` warnings and a gamma-ramp line.

**So, for H16 (the release gate's CS runs 22-32 % slower after forced TSE kills):** the slow runs it
recorded (53.7-101.0 fps) sit inside the warm-up this step measured after every reboot, which had no
forced kill before it. A warm-up after a cold boot, or after another large game took the memory, may
be all H16 is [I, inference]. That a forced kill makes it longer is neither shown nor ruled out: this
step never forced one.

**ICD 0.1.105's standing:** with the re-read, 15 of its 16 release criteria pass
(`../icd0105_d3redo/reread_1223_summary.txt`: RtCW +0.25 % in the release gate's own runs). Only
Counter-Strike is left, and the 0.1.106 merge (0.1.105 + 0.1.106-quality) gets its own gate.

### The frame-window fix (`../../perf_1221/icd0105/gatesum.py`, `RT_ALIGN_MAX`)

`rt_body` now requires the window's 421 frames, from the frame two after the load, to take the time
the game printed for its demo (421 / fps) within 15 %. Where the finder's window does not, the load is
the longest frame before 300 over 250 ms whose window does and whose body holds no frame over 250 ms;
where none does, the run has no body (`the frame records do not line up with the game's own demo
time`). On all 31 RtCW records in `perf_1221` and `perf_1222`, the finder's window is 1.6-7.7 % longer
than the game's time in the 27 where it is right, and 123-131 % longer in the 4 where it is wrong.
Nothing else moves: the re-read of the release gate changes only `rt16_o4` (45.97 -> 106.00 fps), and
this step's only `rt16_o1` and `rt16_o2`. Tests: `tests/python/test_icd0105_gate.py`
(`test_rt_window_*`: synthetic records with and without the sub-ms frame, a slow first demo frame, a
real stall the game also timed, records that line up with nothing, and the gate's own eight records,
old and new readings) and `tests/python/test_icd0105_rtcs.py`
(`test_sum_the_gates_misread_rtcw_record_is_re_aligned_not_a_stall`).

## Arming it (as it was armed)

The coordinator armed the step: it created `READY` in this folder and added this line to
`../../perf_1221/QUEUE.txt`:

    ../perf_1222/icd0105_rtcs ../perf_1222/icd0105_rtcs/run_gate.sh

The queue then writes the step's output to `run_gate.log` here. `run_gate.sh` does not count that file
as an earlier run's output.

## Why

- **The gate's two missing verdicts.** After the DOOM 3 redo (`../icd0105_d3redo/summary.txt`), 14 of
  the gate's 16 required criteria pass. The other two gave NO VERDICT:
  - **speed rt16.** One 0.1.104 run (`rt16_o4`) stalled inside the demo: its demo body ran 45.97 fps
    while the game reported 103.1. The other seven runs were 105.0-106.6. A disturbed arm gives no
    verdict, never a wider allowance. *(Corrected 2026-12-23: it did not stall. Its frame records were
    read from the wrong window; re-aligned to the game's clock it ran 106.00 fps. See "Result".)*
  - **speed cs.** The same 0.1.105 DLL ran at two speeds in one boot (the gate's README, "Result"):

| round | ICD | warm-ups | timed |
|---|---|---|---|
| `sys_105a` | 0.1.105 | 51.2, 109.8, 129.5, 130.2 | **130.5, 130.1** |
| *TSE runs: both force-killed 10 s after WM_CLOSE* | | | |
| `sys_104` | 0.1.104 | 54.4, 81.1, 84.7 | 92.5, 97.1, 100.0, 101.0 (still climbing) |
| *TSE runs: two of three force-killed* | | | |
| `sys_105b` | 0.1.105 | 53.7, 79.8, 82.8 | 88.5, 93.4 (still climbing) |

  The slow runs were 22-32 % below the fast ones. The bench's `mem_avail_mb` read 173-174 MB in the
  fast timed runs and 168-170 MB in the slow ones. Nothing shows a cause.

- **What the gate's kernel ring shows, and what it does not.** This is read from
  `../../perf_1221/icd0105/round_sys_105a/ring_cfg5.txt` and the two later rings. The ring's times are
  converted through its `created` stamp.
  - An earlier version of this README pointed at the `engine reset (stale command FIFO)` line logged at
    20:35, at the second of `sys_105a`'s forced TSE kills. That line is no sign of a forced kill.
    `sys_105a`'s ring holds 27 of them: 25 `@1` resets at Glide's unmap and 2 `@2` resets at a mode set.
    26 of the 27 were logged before `sys_105a` started, and `sys_105a` was fast.
  - The 20:35 line follows `Glide pid 380 gone (exited - a zombie): slot forgotten, its 14 views died
    with it`. That was logged at the next mode set, seconds after the bench force-killed that TSE run
    (20:35:23 by the bench's clock).
  - The other three forced TSE kills (20:31:45, 20:44:48 and 20:52:07) show only `released 14 views`,
    with no reset after it. So do 79 of the ring's 104 releases. The ring does not mark every forced
    kill.
  - The same boot had four forced DOOM 3 kills before `sys_105a` (17:38:57, 19:49:38, 19:54:30 and
    19:59:27). `sys_105a` ran more than 3 h into that boot (`main_105a`'s reboot was at 16:50), and it
    was fast.

- **What this step changes.** Goal A puts Counter-Strike first in a fresh boot, then RtCW, and runs no
  TSE before them. Goal B tries to make the slowdown happen once (boot 1) and not happen once (boot 2),
  with read-only snapshots around each TSE run. The two boots start the same way.

## What it runs

### The rounds

Every round goes through `scripts/benchmarks/v56k_aa_round.py --cfg 5` (cfg 5 = 4 chips, no AA).
`sys_105a`, `b1_pre` and `b2_pre` reboot, each through the round's own `safe-reboot.py`; every other
round is `--no-reboot`. So the step runs in three boots: A (goal A), then B1 and B2 (goal B's boot 1 and
boot 2). Our h5 Glide 094i (`877684c2`) is put beside every game (`V56K_CLEANROOM_GLIDE`), as the gate
had it.

| round | boot | ICD | cells | runs |
|---|---|---|---|---|
| `sys_105a` | A (reboot) | 0.1.105 as the system ICD (`restore_icd.py`, read back) | `cs_warm`..`cs_warm5`, `cs_r1`, `cs_r2` | 7 CS |
| `sys_104` | A | 0.1.104 as the system ICD | `cs_warm`..`cs_warm5`, `cs_o1`..`cs_o4` | 9 CS |
| `sys_105b` | A | 0.1.105 as the system ICD | `cs_warm`..`cs_warm5`, `cs_r3`, `cs_r4` | 7 CS |
| `rt_105a` | A | 0.1.105, staged by the rtcw lane (`V56K_CLEANROOM_ICD`) | the gate's `rt16_warm`, `rt16_r1`, `rt16_r2` | 3 RtCW |
| `rt_104` | A | 0.1.104 (`V56K_ALLOW_ICD_DOWNGRADE=1`) | `rt16_warm`, `rt16_o1`..`rt16_o4` | 5 RtCW |
| `rt_105b` | A | 0.1.105 | `rt16_warm`, `rt16_r3`, `rt16_r4` | 3 RtCW |
| `b1_pre` | B1 (reboot) | 0.1.105 as the system ICD (read back) | `cs_warm`..`cs_warm5`, `cs_pre1`..`cs_pre3` | 8 CS |
| *snapshot `S0T`* | B1 | | | |
| `b1_tse` | B1 | 0.1.105 | `tse_b1_warm`: the bench's normal 10 s close | 1 TSE |
| *snapshot `S1`* | B1 | | | |
| `b1_post` | B1 | 0.1.105 | `cs_post1_warm`, `cs_post2`..`cs_post5` (all five measured) | 5 CS |
| *snapshot `S2`* | B1 | | | |
| `b2_pre` | B2 (reboot) | 0.1.105 as the system ICD (read back) | `cs_warm`..`cs_warm5`, `cs_pre1`..`cs_pre3` | 8 CS |
| *snapshot `C0T`* | B2 | | | |
| `b2_tse` | B2 | 0.1.105 | `tse_b2_warm` with `FX_GLIDE_STATS` set: 60 s to exit | 1 TSE |
| *snapshot `C1`* | B2 | | | |
| `b2_post` | B2 | 0.1.105 | as `b1_post` | 5 CS |
| *snapshot `C2`* | B2 | | | |

Twelve rounds and 62 cells: goal A has 23 Counter-Strike and 11 RtCW runs, goal B has 26
Counter-Strike and 2 TSE runs. There are six snapshots. No DOOM 3 runs anywhere.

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
- **Changes to the plan as asked.**
  - This step as first written ran boot 1 in goal A's boot, after its 34 runs and its ICD swaps, and
    boot 2 in a fresh boot. The two boots then differed in their history as well as in the TSE close.
    Now boot 1 starts with `b1_pre`'s own safe-reboot, so both boots start the same way.
  - The asked plan has three snapshots in boot 1 (S0, S1, S2) and two in boot 2 (C1, C2). An S0 taken
    after goal A would now sit in goal A's boot, so it is dropped. `S0T` and `C0T`, taken just before
    each TSE run, stand in for it.
  - Each pre round has 5 Counter-Strike warm-ups before its three timed runs: a fresh boot climbs 51,
    110, 129, 130.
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
- **NO CONTRAST** when boot 1's TSE run was not force-killed: it exited by itself, or its close is not
  known. There is then no forced kill to set boot 2's clean exit against. The summary says so, and it
  says neither "AVOIDED" nor "did NOT avoid". The step does not retry. "Not known in advance" says how
  often that can happen.
- Both boots start the same way: 0.1.105 is put in place as the system ICD, then the pre round's own
  safe-reboot, then the same 8 Counter-Strike runs. They differ in the TSE cell's `FX_GLIDE_STATS`, and
  in being two different boots. One boot of each is not a rate.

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
- No goal-A close was forced, unkillable or kill-timeout. Each is read the same way as the TSE runs'
  closes (below). Goal A is judged only in a boot free of forced kills, so one forced RtCW close makes
  the line `NOT PASSED`. Counter-Strike has no cleanup line, so for it only a forced or an unkillable
  close can be seen.

Otherwise the line says `NOT PASSED` and why. `run_gate.sh` and `rtcssum.py` exit 1 unless it is PASS.

### Goal B: the DIAGNOSIS

The diagnosis is this step's own. It reports what the data shows and never claims a cause.

- **The runs.** A goal-B run counts only when it ran on 0.1.105 and on 094i, measured (bench exit 0,
  status ok) and has a `results.csv`. Any other run is shown with its problem and left out of the marks.
  The Glide check is gatesum's: 094i by the row's md5, or by the engine text when the row has none.
- **The table.** For each boot:
  - Counter-Strike fps in run order before the TSE run (`|` marks the timed runs) and after it;
  - the best run and the mean of the bench's `mem_avail_mb`;
  - the TSE run's fps and how it closed;
  - a run-by-run comparison from each round's start.
- **How the TSE run closed** is read from `v56k_bench.py`'s own words:
  - **forced:** the cell log says `... was still running <n> s after WM_CLOSE and was FORCE-killed`.
    A bare `FORCE` is never matched: every cell log carries `FX_GL_FORCE_16BPP_TEXTURES`.
  - **unkillable:** the row's status is `hung-unkillable`.
  - **kill-timeout:** the cell measured (bench exit 0, status ok), but neither Serious Sam's `cleanup:`
    line nor `CLEANUP FAILED` is in the cell log. The bench skips that cleanup only when its taskkill
    timed out, and a measured cell has no other word for that. The game may have outlived the run.
  - **clean:** the cell measured, and the `cleanup:` line is there.
  - **unknown:** the cell did not measure.
  - The ICD log's PROCESS_DETACH count is shown but not used. In the gate's `sys_104`, TSE processes
    the bench force-killed reached PROCESS_DETACH too.
- **The marks**, per boot. The best run after the TSE is compared with the best timed run before it:
  - **REPRODUCED:** more than 10 % below.
  - **NOT REPRODUCED:** within gatesum's CS spread ceiling (3 %).
  - **UNCLEAR:** between the two marks. Also UNCLEAR when the runs before the TSE were already more than
    10 % below this step's fastest goal-A 0.1.105 run: the boot was not in the fast regime.
  - **NO DATA:** no timed run before the TSE, or fewer than 3 runs after it.
- **The sentences.** The summary says plainly whether the slowdown reproduced and whether the
  clean-exit control avoided it, or that the control is VOID, or that there is NO CONTRAST.
  - It also says when boot 1's TSE run exited by itself: that boot then did not test a forced kill.
  - When both TSE runs exited by themselves, it says what that leaves: only boot 1 slowed (what
    differed was not a forced kill), or both slowed (the slowdown did not need one).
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
| 2 | `PROCLIST` | `proclist.json` | `agent/src/process.c` handle_proclist: one CreateToolhelp32Snapshot walk. A game (`v56k_aa_round.GLIDE_APPS`, plus doom3.exe and maxpayne.exe) or a vcr-kmd tool (vcrctl.exe, glideprobe.exe) running stops the snapshot here: exit 3, nothing more asked |
| 3 | `SYSINFO` | `sysinfo.json` | `agent/src/sysinfo.c` add_memory_info: GlobalMemoryStatus inside the agent. This is the "physical memory free" item |
| 4 | `DISPLAYCFG get` | `displaycfg.json` | `agent/src/display.c` display_get: EnumDisplaySettings(ENUM_CURRENT_SETTINGS) |
| 5 | `EXEC cmd /c typeperf "<7 counters>" -si 1 -sc 6` | `perf.csv`, `perf.json` | XP's own PDH counter reader, no WMI; below |
| 6 | `EXEC C:\vcr\vcrctl.exe info` | `vcrctl_info.txt` | below. The monitor's EDID serial is blanked (`tools/silicon_battery.blank_edid_serial`), or the whole EDID dropped |
| 7 | `EXEC C:\vcr\vcrctl.exe clock` | `vcrctl_clock.txt` | below (no argument = GET) |
| 8 | `EXEC C:\vcr\vcrctl.exe fifo` | `vcrctl_fifo.txt` | below (no `--guard` = QUERY). Its answer is the board check |
| 9 | `EXEC cmd /c C:\vcr\vcrctl.exe log > C:\vcr\ring_rtcs_<tag>.txt 2>&1`, then `DOWNLOAD` | `ring_rtcs_<tag>.txt` | `v56k_aa_round.save_ring`, the same call every round makes at its end |
| 10 | `PROCLIST` | `proclist_end.json` | again: a vcrctl.exe or glideprobe.exe still running after the queries may be stuck in the kernel (exit 5); a game running then is exit 3 |
| 11 | `PING` | | the agent still answers; if not, exit 2 and the step stops |

- **Physical memory comes from SYSINFO, not wmic.** A `wmic` one-liner would start `wmiprvse.exe`. The
  bench quiesces that process before every cell, so the snapshot would change what the next snapshot
  reads.
- **The CPU sample.** `typeperf` is XP's own PDH counter reader. It prints to its stdout (no `-o` file,
  no `-cf` list) and starts no WMI provider.
  - Seven counters, 6 samples 1 s apart: processor, privileged, interrupt and DPC time, interrupts/s,
    the system cache and the nonpaged pool.
  - `perf.json` holds the mean, min and max of samples 2-6. A rate counter's first row is no measured
    interval: it read 100 % CPU on .124 (`../../perf_1215/cpu_account/run1/perf.csv`).
  - The columns are read by position. A counter typeperf could not read (-1) is left out, and shows as
    `-` in the summary.
  - A failed sample is recorded (UNREADABLE, exit 1) and the snapshot goes on.
  - That typeperf changes nothing that matters to the diagnosis is likely, not proven. It is one more
    user-mode process, reading counters for 6 s.
- **The board check.** Nothing else looks at the board between rounds. A round's preflight
  (`v56k_aa_round.preflight_problems`) checks the processes and the `Diag` switches, not the board. The
  bench's `board_alive` (glideprobe) runs only after a cell that failed (`v56k_bench.py` 4218, called at
  5321). So the FIFO query's answer is judged (`snap.board_alarm`), and the step stops with `THE BOARD
  IS NOT WELL` (exit 6) when:
  - its result is 5-9 (RESET_FAILED, GAVE_UP, NO_BUS, BAD_REQUEST, NOT_VOODOO), a result this step does
    not know, or not a number;
  - `fails` is above 0: a guard reset failed and nothing has answered NOTHING since;
  - `owners` is above 0: a live process holds Glide mappings while no game runs;
  - a command FIFO is busy in both status reads.

  Results 0-4 are recorded and never an alarm. An old vcrctl's `ok:false` with no result is never
  judged. The goal-A rounds have no snapshots between them: a board that goes bad there shows as a
  failed cell, and the bench's `board_alive` then stops the round.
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
- **Exit codes.** `run_gate.sh` stops the step on 2, 3, 5 and 6. When several hold, the most severe
  is returned (2, then 5, then 3, then 6), and every one is recorded in `snap.json`.
  - 0: every item answered.
  - 1: an item could not be read, or an old vcrctl answered `ok:false`. The item is recorded and the
    step goes on.
  - 2: the agent did not answer, at the start or at the end. The box may have frozen.
  - 3: a game or a vcr-kmd tool runs, or PROCLIST could not say.
  - 4: `snap.json` exists already. Nothing is overwritten.
  - 5: a vcrctl query hung (an exception, or no JSON after the agent's 60 s EXEC limit), or a
    vcrctl.exe or glideprobe.exe still runs at the closing PROCLIST. It may be stuck in the kernel,
    where TerminateProcess cannot end it. After a hang, the remaining queries and the ring are NOT
    ASKED.
  - 6: the board is not well (above).

## Safety, as the gate and the redo do it

- **The deployhold.** The step holds `.124` off autodeploy before every step (240 min). It refreshes the
  hold to 30 min for the put-back and releases it by holder name only, unless something still runs
  (below).
- **Nothing runs when it starts.** `putback.py running` must find no game and no vcr-kmd tool on the
  box before the first hold, and again before each system-ICD swap (`restore_icd.py`). Otherwise the
  step does not run, or stops. `restore_icd.py`'s own list of games lacks serioussam.exe, wolfmp.exe and
  wolfsp.exe; that file belongs to another step and is not changed here.
- **TSE's settings.** Before any round, `putback.py tse save` records TSE's
  `Scripts\PersistentSymbols.ini` as found (`tse_persist_before.ini` and its `.json`), and whether the
  bench's own `v56kbench.ini` and `V56KBENCH.BAT` were there. A record that cannot be made stops the step
  before any round. The bench puts those settings back after each run, a force-killed one too, but not
  after a run whose taskkill timed out, nor after a round that was killed.
- **The put-back.** It runs at the end and from the EXIT trap. In order:
  - `putback.py local`: this host's own `v56k_aa_round.py` or `v56k_bench.py` of this step (one with an
    argument inside this folder) still running? A round ended by a signal can leave its bench behind.
    It waits up to 900 s and kills nothing.
  - `putback.py close`: WM_CLOSE to every game still running on the box (taskkill without `/f`, never
    PROCKILL), then PROCLIST every 5 s for 120 s. A tool is never closed: one still running may be
    stuck in the kernel.
  - `putback.py tse check`: TSE's settings as found. A file that differs is put back (UPLOAD, read
    back); one that was absent is removed again (proven gone); a bench file the step left is removed.
    Nothing is touched while SeriousSam.exe runs.
  - Then, as before: `gatebox.py glides --clean`, `restore_icd.py --local` with the baseline found at the
    start (0.1.100 + 094g, or 0.1.104 + 094i), `box_state.py` and `local_glides.py`.
- **When something still runs.** This host's round or bench may still run, or a game on the box that
  did not close, or SeriousSam.exe at the settings check, or PROCLIST may not answer. Then the ICD and
  the Glide copies are NOT swapped under it. The step fails, prints the commands that finish the
  put-back once it has ended, and KEEPS `.124`'s hold for 720 min instead of releasing it. A box with a
  game still running is never handed to autodeploy.
- **When only a vcr-kmd tool still runs**, which may be stuck in the kernel, no game holds the files, so
  they are put back. The step fails and the hold is kept for 720 min.
- **When TSE's settings were not put back** (an UPLOAD that did not read back), the step fails and
  prints the command to try again. The rest of the put-back goes on, and the hold is released.
- **Signals.** All twelve catchable terminating signals are trapped. The put-back quiets them before it
  starts, so a second signal cannot end it halfway.
- **A round that does not finish stops the step.** Nothing is launched after it. A frozen box (round
  exit 6), a wedged board (exit 10 with `THE BOARD IS WEDGED`), a refused safe-reboot (exit 2) and the
  other exits are each said by name. A snapshot that finds the agent dead, a game or a tool running, a
  hung vcrctl or a board that is not well stops the step too.
  - After a failed round, its ICD log and (RtCW) frame records are still fetched. Those are reads, not
    launches.
- **AA and reboots.** cfg 5 only, so there is no AA. A reboot happens only through `v56k_aa_round.py`'s
  safe-reboot, never a bare `REBOOT`.
- **No glideprobe between rounds.** The gate's `gatebox.py alive` launches glideprobe, which would
  change the state being diagnosed. An earlier version of this README said the rounds' preflight and the
  snapshots' PROCLIST did that job. They do not look at the board: the snapshots' FIFO query does
  (above).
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
| start checks, baseline, hold, TSE's settings | 1 min |
| `sys_105a` (reboot + 7 CS) | 10.4 min |
| `sys_104` (9 CS) | 7.3 min |
| `sys_105b` (7 CS) | 5.8 min |
| RtCW, 11 cells and the frame records | 12 min |
| goal B boot 1 (reboot, 8 CS, 3 snapshots, 1 TSE, 5 CS) | 21.8 min |
| goal B boot 2 (reboot, 8 CS, 3 snapshots, 1 TSE with up to 60 s to exit, 5 CS) | 22.6 min |
| put-back and summary | 1.5 min |
| **total** | **about 83 minutes (75-100)** |

The put-back can wait up to 900 s for this host's own rounds and 120 s for a game to close.

## DRY_RUN=1

`DRY_RUN=1 bash run_gate.sh` makes no box contact:

- The local checks run.
- Every box step is printed `DRY (not run): ...`.
- Every round is planned by `v56k_aa_round.py --dry-run`, and `snap.py`, `putback.py` and `rtcssum.py`
  by `--plan`, each under `../../perf_1221/glide094j_copyplan/checks/guard.py`, which refuses any socket
  or child process.
- Outputs go to `DRY_OUT` (a temp folder by default). Nothing is written here and no hold is taken.

It ends `DRY RUN OK: 12 of 12 rounds planned, 6 snapshots, no box contact`.

## Tests

`tests/python/test_icd0105_rtcs.py` (120 tests, host only, nothing reaches a network):

- **The plan.** Order, cells and the control's wait.
- **`run_gate.sh` with every `python3` recorded.** These tests cover:
  - the order;
  - the holds;
  - the three reboots, one per boot;
  - the arms' DLLs and environment;
  - the start check, and the running check before every ICD swap;
  - TSE's settings recorded before any round, and a record that cannot be made;
  - the put-back at the end, from the EXIT trap and on six signals;
  - a put-back that finds this host's round, a game that does not close, no PROCLIST answer or
    SeriousSam.exe: no swap, the commands printed, the 720 min hold kept. Only a tool: the files put
    back and the hold kept. Settings not put back: said, and the step fails;
  - a second signal during the put-back, and a signal during the end-of-run put-back with none before it;
  - the stop after a failed round, a refused hold and each bad snapshot exit;
  - the refusal of an earlier run's outputs.
- **The real DRY run.** It runs with an audit hook in every `python3` and the network commands replaced.
  Nothing reaches out and nothing is written here.
- **`rtcssum.py` on synthetic folders** (from the gate's `checks/mksyn.py` and the real rtmodes frame
  records):
  - a clean fast regime gets gatesum's PASS;
  - a round still warming up gives NO VERDICT;
  - the gate's real stalled `rt16_o4` gives NO VERDICT;
  - the full verdict line, and a goal-A close that was forced or kill-timeout failing it;
  - every diagnosis case, NO CONTRAST included, and the snapshot diffs with the CPU rows;
  - a goal-B run on another Glide left out;
  - the close titles: which cells have a cleanup line is read from `v56k_bench.py` itself.
- **`snap.py` against a fake agent.** Only the planned reads are sent, and the EDID serial is never kept.
  Also covered: a game or a tool running at the start or at the end, an agent dead at the start or gone
  by the closing PING, an old vcrctl, a hung vcrctl (an exception, or no JSON at the EXEC limit), the
  board check on every FIFO answer, the exit precedence, and the CPU sample (read by position, a failed
  one, a counter that reads -1).
- **`putback.py` against a fake agent and a fake `/proc`.** The running and close checks (WM_CLOSE only,
  never `/f`), TSE's settings saved and checked in every state, and this host's rounds found by their
  arguments, including a real process it waits for and does not kill.

## Files

| file | what |
|---|---|
| `run_gate.sh` | the step |
| `snap.py` | one read-only snapshot (`--plan` prints what it asks) |
| `putback.py` | the checks around the put-back: this host's rounds, the box's games and tools, TSE's settings (`--plan` prints what it asks) |
| `rtcssum.py` | `summary.txt`: goal A by gatesum.py, the full verdict line, the DIAGNOSIS (`--plan` checks the cells files) |
| `cells_<round>.json` | the twelve rounds' cells |
| outputs | `round_<round>/` and `round_<round>.log` (each with `ring_cfg5.txt`), `icdlog_<round>.log`, `prof/` and `prof_rt_*.txt`, `snap_<tag>/`, `tse_persist_before.ini` and its `.json`, `putback_*.txt`, `box_state_*.txt`, `local_glides_*.txt`, `glides_after.txt`, `rtcssum.log`, `summary.txt`, and the queue's `run_gate.log` |
| the arms' DLLs | not in git, and never to be: 0.1.105 is `../../perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll`, untracked, with byte-identical copies in the gitignored `voodoo-cleanroom/build/cand-0105/out/`; 0.1.104 is found as the gate's `run_gate.sh` finds it. `run_gate.sh` checks both by md5 before anything else |

## Not known in advance

- **The box's vcrctl.** `C:\vcr\vcrctl.exe` may be older than this tree. `fifo` or `clock` may then
  answer `ok:false`. That is recorded and the step goes on.
- **Boot 1's TSE run may exit by itself within 10 s.** In the rounds under `perf_1220`-`perf_1222`
  (counted 2026-12-23 from their `round.json` and cell logs), the bench force-killed 46 of 89 Serious
  Sam closes at its normal 10 s, and 0 of 5 at 60 s. It force-killed 17 of the 22 that were the first
  Serious Sam cell of their round, and 19 of 38 `serioussam2:opengl-speed+ours` cells at 10 s. So boot
  1's TSE run exits by itself roughly a quarter to a half of the time. There is then NO CONTRAST, the
  summary says so, and the step does not retry. The gate's slow regime followed two forced kills in a
  row; this step forces at most one.
- **A goal-A RtCW close can be forced.** 2 of the 210 RtCW cells in those rounds were
  (`../../perf_1221/rtmodes/round/rtm_warm`, `../../perf_1221/rtstk/round/rt_warm`). One here makes the
  full verdict `NOT PASSED`, by design.
- **A run the bench measured but could not kill** (taskkill timed out) is read as kill-timeout, never
  as a clean one. For Counter-Strike that case leaves no trace on the row: it has no cleanup line, and
  the bench writes nothing else for it. Seeing it would need a change to `v56k_bench.py`, which this
  step does not make while the queue runs.
