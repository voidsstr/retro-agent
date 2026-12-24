# The night of 2026-12-23 on `.243`: host-only prep (workflow v2-mglx-m1-243)

Nothing in this folder contacted a box. It is the prep for the hardware phase: the tools it uses,
the files it stages, the dry runs, and the order to run things in. [V] = verified here, [I] = inferred.
It was reviewed on 2026-12-23 (verdict "fix": findings A, B, C). All three were real and are fixed
below.

## The rule for the night: no reboot of any kind

No `--reboot`, no `safe-reboot.py`, no `REBOOT`, `SHUTDOWN` or `RESTART`. The boot `.243` is in
(powered on at about 19:42 by a person) counts as a clean boot for ONE batch: the first that runs
Glide in it. `tools/box243.py` proves the boot Glide-free from the agent's own log, and
`tools/bootproof.py` proves that the batch was that first one. Neither is ever assumed.

## What changed for it

| file | change | evidence |
|---|---|---|
| `v2run.py` | never stops `RETRO_CHAT.EXE`. `results.json` `chat_client` and a stdout line say it ran. The chat client gone or under a new pid afterwards is a `restore_error`, so the batch stops | [V] `tests/python/test_v2run_proves_its_driver.py` |
| `v2run.py` (finding A) | **no DOS-box sweep any more.** The sweep (`scripts/fleet/win9xclose.py`) sent WM_CLOSE + `Y` to every tty window and pressed the default button of every dialog that was not the agent's or the chat client's, after each of the night's 90 cells. A run now closes, answers and types into no window but `quake2.exe`'s own. It reads WINLIST + PROCLIST before the launch and after the restore. A dialog, or a window that is not its own DOS box, the agent's console, the chat client's, Windows' shell or a screensaver, is a person or a fault: before the launch the run is REFUSED (exit 3, nothing on the box changed), after it a `restore_error` (the batch stops). The window is left alone. A WINLIST it cannot read, or one at its 64-window cap, stops it the same way. A fault dialog is closed only when it is `quake2.exe`'s | [V] 131 tests. 18 of the 19 new or changed ones fail on the prep commit's `v2run.py`. The real `win9xclose.py` on that code sent `WINKEY9X "System Settings Change" RETURN` and `"MS-DOS Prompt" CLOSE`, 10 times each, and reported no error. The new code sends nothing and stops |
| `v2batch.py` (finding C) | the batch's hold is decided once, before anything touches the box. A live hold by the job (`--job-hold`, default the CLI's holder, `deployhold.py ($USER)`): the batch runs under it and never refreshes, shortens or releases it, and stops before a cell the hold would not cover. No hold: it holds under its own name and releases only that (`deployhold.release(by=...)`). Anyone else's hold: REFUSED, nothing run, that hold left alone. `summary.json` `hold` records what happened | [V] 8 hold tests. 7 fail on the prep commit's `v2batch.py`, including "another job's hold was changed or lifted" |
| `tools/box243.py` | read-only `pre` and `check` (PING, SYSINFO, PROCLIST, WINLIST, GAMESYNC STATUS, DIRLIST, DOWNLOAD). It gives the boot proof and the person check. Each record now also says what it was for and when (`what`, `label`, `require_boot_proven`, `base`, `t`, `t_end`) | [V] `tests/python/test_v2_box243.py`, 47 tests |
| `tools/bootproof.py` (new), `gate.py`, `tools/inertjudge.py` (finding B) | "one clean boot" passes on `--reboot` as before, or with `--boot-proof BEFORE.json --boot-after AFTER.json`: the two box243 reads either side of the batch. See below | [V] `tests/python/test_v2_bootproof.py`, 10 tests. All fail or error on the prep commit's judges. 15 mutations of `bootproof.py`, one per condition, are each caught |

### What `--boot-proof` requires (`tools/bootproof.py`)

| condition | why |
|---|---|
| BEFORE is a `box243.py check --require-boot-proven` (or a `pre`) with no stop, and its boot is PROVEN | the boot was Glide-free when the batch began |
| AFTER is a `box243.py check` with no stop | the box was as the job left it |
| both are of the batch's host and port, with the same hostname | the same box |
| BEFORE ended at most 900 s before the first cell; AFTER began at most 900 s after the last | short gaps: a game a person starts in a gap leaves no line in the agent's log |
| the same boot start (box clock) and an uptime that grew by the time that passed on the host, within 120 s | no restart in between |
| every Glide LAUNCH in AFTER's log is the batch's own: `C:\V2\RUN.BAT`, exactly one per cell whose `results.json` says `"launched": true`; `DESKFIX9.EXE` in the batch's game folder; `GLRESET9.EXE` | no other Glide work in the boot. A cell without `"launched"` fails it |
| every other command box243 counts as able to start a program is one `v2run.py` sends: `UIKEY TEXT:quit`, `UIKEY RETURN`, `UIKEY TILDE`, and two `UICLICK`s per fault dialog a cell closed | no click or EXEC from anyone else |

A batch after another Glide batch in the same boot fails it by construction: its BEFORE read is
DISPROVEN, and AFTER's log holds the earlier batch's launches too. If the boot's `AGENTRUN.BAT` line
has rolled out of `agent.log` + `agent.log.1` (512 KB each) by the AFTER read, the proof fails. It
never passes on a log it cannot read.

## Staged here (gitignored; md5 against each plan's pin)

| path (worktree `v2hw1223`) | md5 | pin |
|---|---|---|
| `voodoo2/out/glide2x_v2.dll` | `cff8df2d…` | OK |
| `voodoo2/out/glide2x_v2.dll.full` | `fd68d1b9…` | strips (`SOURCE_DATE_EPOCH=0 strip --strip-all`) to `cff8df2d` [V] |
| `voodoo2/out/minigl/mgl148.dll` | `4cfb7da7…` | OK |
| `voodoo2/out/minigl/q2_3dfxgl.dll` | `332ee07b…` | OK |
| `voodoo2/results/xport2_1223/out/glide2x_v2.dll` | `91c78e4a…` | OK |
| `minigl/out/mglx.dll` | `a271cca0…` | OK |
| `minigl/out/pkttime_f7r/pkttime.exe` | `ec926a6d…` | OK (`plan_243.md` precondition 4) |
| `minigl/out/pkttime_f7r/demo1.pktrec` | `e18f7e4a…` | OK |

All of them were copied with `cp -p` from the q2once worktree, which was only read.

## Dry runs: `dryrun.py` -> `dryrun.txt`

- [V] `v2batch.plan_problems` (v2batch's own plan judge, as it runs it for `192.168.1.243:9898`
  without `--step-c`): **none** for all six plans, in the night's order. Every pin is OK.
- [V] 90 cells. All 18 mglx cells are held at step B by their own `--env`: the probe by
  `MGLX_TRANSPORT=2`, the rest by `MGLX_TRANSPORT=0` and `FX_V2_CMD_TRANSPORT=0`. No cell carries
  `--step-c`, `--attended` or `--reboot`.
- [V] v2batch.py runs **without `--reboot`**. The last `.243` batch, `batch_20261223-070736_xport2_inert`,
  has `needs_reboot: false`: it stopped at `safe-reboot.py exit 7` before its first cell.
- [V] The judges on synthetic batches shaped as the night's, in four modes:

  | | `--reboot` | no reboot, no proof | no reboot, proof, first Glide batch | no reboot, proof, after another |
  |---|---|---|---|---|
  | `gate.py` (mglx_gate) | PASS | FAIL "one clean boot" | PASS | FAIL "one clean boot" |
  | `inertjudge.py` (xport2_inert) | PASS | FAIL "one clean boot" | PASS | FAIL "one clean boot" |
  | `probejudge.py` (xport2_probe) | PASS | PASS (no boot check) | - | - |

  Every other check passes. shotmatch.py has no boot check.
- [V] v2batch.py's holds, on the night's configuration, in a temporary hold folder: under the job's
  720-minute CLI hold it runs and leaves the hold as it was; with no hold it holds and releases its
  own; under another job's hold it REFUSES and leaves it; with 30 minutes left on the job's hold it
  stops before the first cell and keeps it. `~/.retro-fleet/autodeploy-holds/` read the same md5s
  before and after.
- [V] F7: `run243.py out/pkttime_f7r --ux ...` (no `--go`) prints `plan/dryrun.txt` of `../../f7_1223`
  byte for byte.

## The order (from the worktree root; `S=voodoo-cleanroom/voodoo2/results/mglx1223/night/state`)

`H` below is `python3 scripts/fleet/deployhold.py hold 192.168.1.243 720 v2-mglx-m1-243 job`. It
refreshes the job's hold, and exits 1 without touching anything when another holder has the box.
Every `H` must exit 0, or the night STOPS.

| # | step | command | why it cannot reboot |
|---|---|---|---|
| 0 | host | `python3 voodoo-cleanroom/voodoo2/results/mglx1223/night_prep/dryrun.py`: every `plan_problems: none` and every pin `OK` | host only |
| 1 | hold | `python3 scripts/fleet/deployhold.py show 192.168.1.243` must show no hold, or one by `deployhold.py ($USER)` (the coordinator's `v2-hw-1223-night` hold is one). Then `H` | a host file |
| 2 | preflight | `python3 voodoo-cleanroom/voodoo2/tools/box243.py pre --out $S --label pre_job`: exit 0, `boot PROVEN` | reads only |
| 3 | F7 | `cd voodoo-cleanroom/minigl && mkdir -p ../voodoo2/results/f7_1223/243 && python3 tools/pkttime/run243.py out/pkttime_f7r --go --ux --host 192.168.1.243 --reps 5 --wait 150 > ../voodoo2/results/f7_1223/243/run243.log 2>&1; rc=$?; grep -q "deployhold refused" ../voodoo2/results/f7_1223/243/run243.log && echo "STOP: another job holds .243" \|\| python3 ../../scripts/fleet/deployhold.py hold 192.168.1.243 720 v2-mglx-m1-243 job; echo run243 exit $rc; cd ../..`. Then copy `243_done.txt`, `243_time.txt`, `243_check.txt` into `f7_1223/243/` | no EXEC, no PROCKILL (`--ux`), no REBOOT; one `LAUNCH C:\PKTTIME\RUN.BAT <nonce>` (34 characters, ends with `cls`); CPU only. box243 clears that LAUNCH, so the boot stays PROVEN |
| 4 | the boot proof | `python3 voodoo-cleanroom/voodoo2/tools/box243.py check --out $S --base $S/pre_job_<t>.json --require-boot-proven --plan voodoo-cleanroom/voodoo2/plans/mglx_gate.json --label before_mglx_gate`: exit 0, `PROVEN`. Start step 5 at once (the 900 s window) | reads only |
| 5 | **the M1 gate**, first | `python3 voodoo-cleanroom/voodoo2/v2batch.py --host 192.168.1.243 --plan voodoo-cleanroom/voodoo2/plans/mglx_gate.json`: exit 0. At once after it: `python3 voodoo-cleanroom/voodoo2/tools/box243.py check --out $S --base $S/pre_job_<t>.json --plan voodoo-cleanroom/voodoo2/plans/mglx_gate.json --label after_mglx_gate`: exit 0 (its boot now reads DISPROVEN: expected) | no `--reboot`, so v2batch never calls `safe-reboot.py`. v2run sends no EXEC, REBOOT or RESTART. Its LAUNCHes are all short. The only process it kills is `QUAKE2.EXE`, after both quits fail and with no dialog up; that sets `needs_reboot` and the job stops |
| 6-10 | the rest, in order: `mglx_shot`, `mglx_m1load`, `xport2_inert`, `xport2_inert_shot`, `xport2_probe` | for each: `H`; `python3 voodoo-cleanroom/voodoo2/v2batch.py --host 192.168.1.243 --plan voodoo-cleanroom/voodoo2/plans/<plan>.json`; then `python3 voodoo-cleanroom/voodoo2/tools/box243.py check --out $S --base $S/pre_job_<t>.json --plan voodoo-cleanroom/voodoo2/plans/<plan>.json --label after_<plan>` | as 5 |
| 11 | judges | `tools/shotmatch.py --batch <mglx_shot batch> -o $S/../mglx_shots.json`; `gate.py <mglx_gate batch> --shots $S/../mglx_shots.json --other-batch <mglx_shot batch> --other-batch <mglx_m1load batch> --boot-proof $S/before_mglx_gate_<t>.json --boot-after $S/after_mglx_gate_<t>.json`; `tools/inertjudge.py <inert batch>`; `tools/shotmatch.py --batch <inert_shot batch> -o $S/../inert_shots.json`; `tools/probejudge.py <probe batch>` (all under `voodoo-cleanroom/voodoo2/`) | host only |
| 12 | put back | the last `check` (after `xport2_probe`) with exit 0 and the folder as `box_final`. Then `python3 scripts/fleet/deployhold.py show 192.168.1.243` must name `deployhold.py ($USER)` and `v2-mglx-m1-243 job`; only then `python3 scripts/fleet/deployhold.py release 192.168.1.243` | a host file |

**STOP at once** on any of these: a nonzero exit from box243 (1 STOP, 2 unreadable), run243, `H` or
v2batch; `summary.json` `stopped` or `needs_reboot: true`; `box_final.match` false. Then put back
only the job's own files, and only if that touches nothing of a person's. Keep the hold, and report.
A person at the box shows as a window, dialog, process or console control event the job did not
make. Close nothing of theirs. v2run now stops on such a window by itself, before or after any cell.

**The hold over the night.** [V] v2batch runs under the job's hold and never touches it. [V] run243
takes it over (the same CLI holder), shortens it to 30 minutes, refreshes it before every wait, and
releases it at its end. So **the job's hold lapses once, at the end of step 3**, from run243's
release until the `deployhold.py hold` on the same shell line: one Python start [I]. That re-hold is
skipped when run243 said `deployhold refused` (another job held the box). box243's step 4 stops on
no hold, so a re-hold that failed cannot go unseen.

**Raw frames.** `v2run.py` saves the shot runs' frames as `shot_*.png` in their run folders, which git
does not ignore. After shotmatch has read them, move them to
`~/.retro-fleet/v2-evidence/2026-12-23/<batch>/` and commit none.

## Which batch gets the clean boot: a decision for the coordinator

There is one Glide-free boot tonight and one batch can be its first. This order gives it to
`mglx_gate`, the M1 gate the workflow is named for (finding B: the prep had spent it on
`xport2_inert` and run the gate sixth).

- [V] So `gate.py` can PASS tonight: with the step 4 and step 5 reads, "one clean boot" passes.
- [V] **`inertjudge.py` cannot PASS tonight.** `xport2_inert` runs after Glide in the same boot, so
  "one clean boot" FAILS for it by construction, with or without `--boot-proof`. Its other checks are
  real. The inert verdict is PROVISIONAL until `xport2_inert` runs as the first Glide batch of a
  boot (a supervised reboot, or the next power-on).
- The other order (`xport2_inert` at step 5, `mglx_gate` later) gives the inert check its boot, and
  then the gate cannot pass. Swapping them changes only steps 4-10's plan names.

## What is proven and what is not

- [V] Each tool's commands are listed in its own source and in the tests above. Only v2run kills
  anything, and only `QUAKE2.EXE`. v2run closes, answers and types into no window but
  `quake2.exe`'s own: a source test pins its `UIKEY`, `UICLICK`, `CLICKSHOT` and `PROCKILL` lines
  to `quit_game`, `fault_close` and `kill`, and it no longer imports `win9xclose.py`.
- [V] The hold: see "The hold over the night". v2batch can no longer lift another job's hold, or the
  job's.
- [V] "one clean boot" without a reboot rests on the two box243 reads and the batch's own records,
  never on the batch's word.
- [I] The job's own DOS box closes by itself: `RUN.BAT` echoes nothing, `quake2.exe` is a GUI
  program, and Win98 closes a DOS box whose screen is empty. Not observed on `.243` without the
  sweep. If one stays, `results.json` `dos_boxes_left` names it, and it is left open. The window
  check counts it as the job's, so it stops nothing. If every run left one, WINLIST would reach its
  64-window cap after about 60 runs, and v2run would then stop the batch (a stop, never a close).
- [I] The chat console is judged by title and by pid (the chat client's or its DOS VM's). How WINLIST
  attributes it on `.243` has not been observed. Any other attribution makes it a foreign window,
  and the run REFUSES: a stop, never a close.
- [I] Timings taken with the chat client running are compared only within their own batch.
- Not covered: a Glide game a person starts from the desktop and quits inside a gap between the
  box243 reads and the batch; and the agent watchdog's kill of a game after a wedged 75 s command.
- Only the batch at step 5 runs in a Glide-free boot. The five after it run after Glide in the same
  boot, which is why "one clean boot" FAILs for every one of them that has the check (`inertjudge.py`;
  `gate.py` judges only `mglx_gate`; `probejudge.py` and `shotmatch.py` have none).
