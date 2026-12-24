# The night of 2026-12-23 on `.243`: host-only prep (workflow v2-mglx-m1-243)

Nothing in this folder contacted a box. It is the prep for the hardware phase: the tools it uses,
the files it stages, the dry runs, and the order to run things in. [V] = verified here, [I] = inferred.

## The rule for the night: no reboot of any kind

No `--reboot`, no `safe-reboot.py`, no `REBOOT`, `SHUTDOWN` or `RESTART`. The boot `.243` is in
(powered on at about 19:42 by a person) counts as the clean boot only if nothing Glide ran in it
before the first cell. `tools/box243.py` proves that from the agent's own log. It is never assumed.

## What changed for it

| file | change | evidence |
|---|---|---|
| `v2run.py` | never stops `RETRO_CHAT.EXE`. `results.json` `chat_client` and a stdout line say it ran. If the chat client is gone or under a new pid afterwards, that is a `restore_error` and the batch stops. The DOS-box sweep is skipped, and says why in `dos_box_sweep`, when it could close the chat console, act on a window that must stay, press a Shut Down dialog's default button, or meet a blank title | [V] `tests/python/test_v2run_proves_its_driver.py`: the 10 chat tests fail on the old `v2run.py`, and the blank-title case fails without its guard |
| `tools/box243.py` (new) | read-only `pre` and `check` (PING, SYSINFO, PROCLIST, WINLIST, GAMESYNC STATUS, DIRLIST, DOWNLOAD). It gives the boot proof and the person check | [V] `tests/python/test_v2_box243.py`, 47 tests; mutation-checked |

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
  without `--step-c`): **none** for all six plans. Every pin is OK.
- [V] 90 cells. All 18 mglx cells are held at step B by their own `--env`: the probe by
  `MGLX_TRANSPORT=2`, the rest by `MGLX_TRANSPORT=0` and `FX_V2_CMD_TRANSPORT=0`. No cell carries
  `--step-c`, `--attended` or `--reboot`.
- [V] v2batch.py runs **without `--reboot`**. The last `.243` batch, `batch_20261223-070736_xport2_inert`,
  has `needs_reboot: false`: it stopped at `safe-reboot.py exit 7` before its first cell.
- [V] **gate.py and inertjudge.py FAIL one check, "one clean boot", on any batch run without `--reboot`.**
  They pass it only on `summary.json` `reboot: true` or on `safe-reboot` in the batch log. No flag
  accepts a proven power-on boot. probejudge.py and shotmatch.py have no boot check. Every other
  check passes on the synthetic batches.
- [V] F7: `run243.py out/pkttime_f7r --ux ...` (no `--go`) prints `plan/dryrun.txt` of `../../f7_1223`
  byte for byte.

## The order (from the worktree root; `S=voodoo-cleanroom/voodoo2/results/mglx1223/night/state`)

| # | step | command | why it cannot reboot |
|---|---|---|---|
| 0 | host | `python3 voodoo-cleanroom/voodoo2/results/mglx1223/night_prep/dryrun.py` must show every `plan_problems: none` and every pin `OK` | host only |
| 1 | hold | `python3 scripts/fleet/deployhold.py show 192.168.1.243` must show no hold, or the coordinator's own `v2-hw-1223-night` hold. Then `python3 scripts/fleet/deployhold.py hold 192.168.1.243 720 v2-mglx-m1-243 job` | a host file |
| 2 | preflight | `python3 voodoo-cleanroom/voodoo2/tools/box243.py pre --out $S --label pre_job`: exit 0, `boot PROVEN` | reads only |
| 3 | F7 | `cd voodoo-cleanroom/minigl && mkdir -p ../voodoo2/results/f7_1223/243 && python3 tools/pkttime/run243.py out/pkttime_f7r --go --ux --host 192.168.1.243 --reps 5 --wait 150 > ../voodoo2/results/f7_1223/243/run243.log 2>&1; rc=$?; python3 ../../scripts/fleet/deployhold.py hold 192.168.1.243 720 v2-mglx-m1-243 job; echo run243 exit $rc; cd ../..`, then copy `243_done.txt`, `243_time.txt`, `243_check.txt` into `f7_1223/243/` | no EXEC, no PROCKILL (`--ux`), no REBOOT; one `LAUNCH C:\PKTTIME\RUN.BAT <nonce>` (34 characters, ends with `cls`); CPU only |
| 4 | the boot proof | `python3 voodoo-cleanroom/voodoo2/tools/box243.py check --out $S --base $S/pre_job_<t>.json --require-boot-proven --plan voodoo-cleanroom/voodoo2/plans/xport2_inert.json --label before_xport2_inert`: exit 0, `PROVEN` | reads only |
| 5-10 | batches, in order: `xport2_inert`, `xport2_inert_shot`, `xport2_probe`, `mglx_m1load`, `mglx_shot`, `mglx_gate` | `python3 voodoo-cleanroom/voodoo2/v2batch.py --host 192.168.1.243 --plan voodoo-cleanroom/voodoo2/plans/<plan>.json; rc=$?; python3 scripts/fleet/deployhold.py hold 192.168.1.243 720 v2-mglx-m1-243 job; echo v2batch exit $rc`, then `python3 voodoo-cleanroom/voodoo2/tools/box243.py check --out $S --base $S/pre_job_<t>.json --plan voodoo-cleanroom/voodoo2/plans/<plan>.json --label after_<plan>` | no `--reboot`, so v2batch never calls `safe-reboot.py`. v2run sends no EXEC, REBOOT or RESTART. Its LAUNCHes are all short. The only process it kills is `QUAKE2.EXE`, after both quits fail and with no dialog up; that sets `needs_reboot` and the job stops |
| 11 | judges | `tools/inertjudge.py <inert batch>`; `tools/shotmatch.py --batch <inert_shot batch> -o $S/../inert_shots.json`; `tools/probejudge.py <probe batch>`; `tools/shotmatch.py --batch <mglx_shot batch> -o $S/../mglx_shots.json`; `gate.py <mglx_gate batch> --shots $S/../mglx_shots.json --other-batch <mglx_shot batch> --other-batch <mglx_m1load batch>` (all under `voodoo-cleanroom/voodoo2/`) | host only |
| 12 | put back | the last `check` (after `mglx_gate`) with exit 0 and the folder as `box_final`, then `python3 scripts/fleet/deployhold.py release 192.168.1.243` | a host file |

**STOP at once** on any of these: a nonzero exit from box243 (1 STOP, 2 unreadable), run243 or
v2batch; `summary.json` `stopped` or `needs_reboot: true`; `box_final.match` false. Then put back
only the job's own files, and only if that touches nothing of a person's. Keep the hold, and report.
A person at the box shows as a window, dialog, process or console control event the job did not
make. Close nothing of theirs.

**Raw frames.** `v2run.py` saves the shot runs' frames as `shot_*.png` in their run folders, which git
does not ignore. After shotmatch has read them, move them to
`~/.retro-fleet/v2-evidence/2026-12-23/<batch>/` and commit none.

## What is proven and what is not

- [V] Each tool's commands are listed in its own source and in the tests above. Only v2run kills
  anything, and only `QUAKE2.EXE`.
- [V] The hold: every `deployhold.py` CLI hold carries the same holder. A tool's own hold
  therefore refreshes this one, and the tool's release lifts it. The chained `hold ... 720` puts it
  back within one Python start, under a second. Each tool's run is held throughout by its own
  refreshes.
- [I] The chat console is judged by title and by pid. How WINLIST attributes it on `.243` has not
  been observed.
- [I] Timings taken with the chat client running are compared only within their own batch.
- Not covered: a Glide game a person starts from the desktop outside the Quake II folder, and the
  agent watchdog's kill of a game after a wedged 75 s command.
- Only batch 1 runs in a Glide-free boot. Batches 2 to 6 run after Glide in the same boot, which is
  why "one clean boot" FAILs for them by construction.
