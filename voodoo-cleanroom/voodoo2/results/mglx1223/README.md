# mglx milestone 1 on `.243`: the hardware phase of 2026-12-23

Clean-room lane, Voodoo 2 (`voodoo-cleanroom/minigl/` mglx, MIT, and our Glide 2 fork).
Workflow `v2-mglx-m1-243`, hardware phase, 06:50-07:23. One deployhold for the whole span.

**Summary.**
- pkttime ran on the P54C and passed. Its result: the x87 body for the unpacked layouts PAYS.
- The `TIMER9X` window on the desktop is the agent's own console. It was not closed.
- The first `--reboot` (before `xport2_inert`) did not come back. `.243` has been off the network
  since about 07:08 and **needs a person at the machine**.
- Nothing else ran: no inert check, no probe, no mglx run, no gate. No step C anywhere.

## What ran

| step | when | result | evidence |
|---|---|---|---|
| (0) preflight | 06:50:32 | PASS: PONG; `glide2x.dll` `cff8df2d`, `3dfxgl.dll` `4cfb7da7`, no `glide3x.dll`; no `#32770`; GAMESYNC done 179/227 (48 gated), 0 failed; no other hold on `.243` | `state/pre_065032.json` |
| the `TIMER9X` window | 07:01:13 | the agent's own console; nothing to close; nothing sent but PING, PROCLIST, WINLIST | `timer9xclose/record.json` |
| (1) pkttime | 07:01:33-07:04:12 | PASS on a P54C (family 5 model 2 stepping 12); check PASS; this run's nonce `660d4ebc` and the recording's md5 in both reports | `pkttime/` |
| (2) `xport2_inert` `--reboot` | 07:07:36-07:23:10 | **STOPPED before the first cell**: `safe-reboot.py` exit 7, "went down but did NOT come back within 900s" | `../batch_20261223-070736_xport2_inert/` |
| (2) `xport2_inert_shot`, `xport2_probe`; (3) `mglx_m1load`, `mglx_shot`, `mglx_gate`, `gate.py` | - | **not run**: the box is unreachable | - |
| (4) the box put back | - | **not proven**: the box is unreachable (see "Box state") | - |

The stop rule applied at step (2): a lost agent. Nothing was improvised around it.

## The `TIMER9X` window is the agent's console

The task said a `TIMER9X.EXE` console was open at 02:45, and to find what started it before closing it.

- [V] Its WINLIST pid, -179333, is `RETRO_AGENT.EXE`'s PROCLIST pid 4294787963 (modulo 2^32).
- [V] Win9x runs an `EXEC`'s `command.com` in the agent's own console and retitles that window with the
  command. The 2026-12-21 timer study ran `TIMER9X.EXE` through `EXEC`. The box had not rebooted since
  (uptime 138,795 s at 06:53), and no `RETRO_~2` window existed.
- So closing it would have stopped the agent. `timer9xclose.py` would have done exactly that: it found
  windows by title only. It now never closes a window owned by the agent's process. Run on `.243` it
  answered "nothing to close" (`timer9xclose/record.json`).
- `run243.py` (pkttime) would have refused on that title (its window check matched "TIMER9X"). It now
  exempts the agent's own console by pid, never by title. A dialog still stops it, whoever owns it.
- Tests: `tests/python/test_v2_timer9xclose.py` (2 new tests: the real `.243` pids, no `RETRO_AGENT.EXE` in
  PROCLIST, a leftover beside the agent's console, the pids kept through the dialog loop),
  `tests/python/test_minigl_pkttime.py::test_run243_exempts_the_agents_own_console_by_pid_and_nothing_else`.
  Each new test fails when its fix is removed (checked).
- The lane README's paragraph said "a finished DOS box [V]". It is corrected.

## pkttime on the P54C

`PKTTIME.EXE` `08d9bc25` (imports KERNEL32 and USER32 only: no Glide, no card), recording
`demo1.pktrec` `e18f7e4a` (8,134,648 B, Quake II demo1 frames 300-703, 19,160 batches), mglx `3e915aa5`.
It is a CPU program. Its "step C" log lines are its own in-memory transport: nothing reached the Voodoo 2.
Uploaded in eight 1 MiB pieces to `C:\PKTTIME`, joined by `RUN.BAT`, one `LAUNCH` (34 characters).

[V] Clocks per vertex, the minimum of 5 repeats (`pkttime/243_time.txt`):

| pass | colour | emitters | all layouts | 10-word | 9-word | 7-word packed | 5-word |
|---|---|---|---|---|---|---|---|
| UA | unpacked | as built (x87 for 7/9) | **762.2** | 807.7 | 551.2 | - | 545.0 |
| UC | unpacked | all C | 815.8 | 808.5 | 863.6 | - | 544.9 |
| PA | packed | as built | **589.0** | - | 562.3 | 594.7 | 546.5 |
| PC | packed | all C | 803.2 | - | 863.0 | 793.3 | 544.4 |

- [V] Check pass: 0 return mismatches, 0 count mismatches, passes agree, 0 words differ, verdict PASS
  (`pkttime/243_check.txt`).
- [V] The x87 body of the 9-word layout is 36 % cheaper than its C (551 against 864 clocks a vertex).

[V] `pktcost.py cost` against the `q2pkt-u` mix (`pkttime/cost243.txt`, `cost243.json`). The reference
frame is 5,496,689 clocks (30.2 fps, MiniGL 1.48 over `cff8df2d` on `.243`):

| emitter set | clocks a frame | ms | share of the frame |
|---|---|---|---|
| as built | 2,826,631 | 17.03 | 51.4 % |
| all C | 3,086,550 | 18.59 | 56.2 % |
| x87 for every unpacked layout | 2,245,314 | 13.53 | 40.8 % [I] (the 10-word rate is estimated from the packed twin's x87 saving) |
| packed colour, as built | 2,216,507 | 13.35 | 40.3 % |

- **Decision (rule: at least 3 % of the frame): PAYS.** x87 bodies for every unpacked layout save
  581,317 clocks a frame, 10.6 % of the reference frame. Write the unpacked x87 body (open item F7).
- [V] The measured cost is above the plan's P5-table estimate (1.9-2.4M clocks a frame) and about 3x
  the 0.90M planned (`docs/remaining-work.md`).
- The 7-word unpacked layout has no rate: all 12 of its calls were refused, so it drew no vertex.

## The reboot that did not come back

| time | what | source |
|---|---|---|
| 07:07:36 | batch start; GAMESYNC done 179/227, 0 failed | `batch.log` |
| ~07:07:40 | `safe-reboot.py`: MAC `00:a0:24:b9:e9:fb`, PXE hold armed, "no DOS boxes left open", REBOOT `OK` | `batch.log` |
| ~07:08 | the agent gone after 18 s | `batch.log` |
| 07:09:15 | the chat daemon: connect to :9898 fails with EHOSTUNREACH (no ARP answer) | `summary.json` `host_contacts` |
| 07:17-07:21 | the host's ARP entry for `.243`: FAILED, then INCOMPLETE | `ip neigh` |
| 07:23:10 | 900 s without the agent: exit 7, batch STOPPED, hold released by v2batch | `batch.log` |

- [V] The network went quiet within about 90 s (no ARP answer from 07:09). [I] So it stopped after
  Windows closed its network, or while the machine restarted. Where (late shutdown, POST, ScanDisk,
  IO.SYS) cannot be seen from here.
- [V] An **orphaned console VM** was on the box at the reboot: `WINOA386.MOD` pid 4294887043, its parent
  4294791855 no longer running, its window `0000039C` (class `tty`, no title) the foreground window since
  at least 12-22 17:46 (`results/dither1222/measure/state/pre_174635.json`).
- [V] safe-reboot's DOS-box close cannot see such a window. It works from WINLIST, and the agent's WINLIST
  leaves out invisible and untitled windows (`agent/src/input.c`). WINKEY9X also finds windows by title only.
- [I] That VM is a candidate cause, not a proven one. Fleetbook recipe #64 records the mechanism on this
  box: a console app killed on Win98 orphans its `WINOA386.MOD` VM, and Win98 will not shut down past a
  running DOS VM. A POST stop is the other candidate the recipe names.
- [V] The same signature (the agent gone, the box never back) on this box: 2026-12-05, 2026-12-15,
  2026-12-20 (`batch_20261220-022209_ab1220`), and now 2026-12-23 (fleetbook `history --host
  192.168.1.243`). Each needed a person. The two safe-reboots of 12-21 around the `MaxPhysPage` change
  came back (`docs/machines/192.168.1.243-N5R5L9.md`).

## Box state

| | before (06:50, read) | after (07:23) |
|---|---|---|
| agent | 1.106.2, PONG, up 138,795 s | **unreachable** (no ARP answer) |
| `E:\GAMES\Quake2Win9x\glide2x.dll` | `cff8df2d` [V] | [I] `cff8df2d`: no cell ran, so nothing was staged |
| `E:\GAMES\Quake2Win9x\3dfxgl.dll` | `4cfb7da7` [V] | [I] `4cfb7da7`, same reason |
| mglx / `mgl332` / `mgl148` DLLs in the game folder | absent [V] | [I] absent |
| `C:\PKTTIME` | did not exist | [V] every file deleted (run243's DIRLIST after the DELETEs listed nothing); [I] the empty folder stays |
| `#32770` dialogs | none [V] | unknown |
| `TIMER9X`-titled agent console | present (the agent's own) | gone with the reboot |
| deployhold | taken 06:50 | released (v2batch's finally at 07:23, then `deployhold.py release` again) |
| PXE boot hold for `00:a0:24:b9:e9:fb` | - | armed by safe-reboot, left armed (and `.243` cannot network boot) |

**What a person needs to do:** look at `.243`'s screen and note where it stopped (that is the
evidence the next reboot needs), then power it on. After it is back, check the game folder's two md5s
above and that no `mgl*.dll` or `mglx.dll` is there (DOWNLOAD each file and md5 it, as v2batch's
box read does at the start of every batch).

## What is proven and what is not

- **Proven:** pkttime's numbers on the P54C and the x87 decision; the `TIMER9X` window's owner; the two
  tool fixes against fakes and against the real box (`timer9xclose` read-only; `run243` ran).
- **Not proven:** xport2 inert (speed and pixels), the transport probe, mglx loading under Quake II on
  silicon, mglx's frames against 332ee07b, the milestone-1 speed gate. **No `gate_verdict`, no
  `inert_verdict`.** No step C ran anywhere; no mglx run happened at all.
- **Not proven:** why the reboot did not come back, and the box's state after it.

## Files

| path | what |
|---|---|
| `state/pre_065032.json` | the preflight read: PING, WINLIST, PROCLIST, GAMESYNC, game folder, md5s |
| `timer9xclose/record.json` | the TIMER9X answer from the box |
| `pkttime/243_time.txt`, `243_check.txt`, `243_done.txt` | pkttime's reports, as downloaded |
| `pkttime/tsc243.json`, `tsc243.txt` | `pktcost.py pkttime` |
| `pkttime/cost243.json`, `cost243.txt` | `pktcost.py cost` against `out/q2pkt-u/mix.json`, twins `out/pkttime3/p5.json` |
| `pkttime/run243.log` | the runner's own log |
| `../batch_20261223-070736_xport2_inert/` | the stopped batch: `batch.log`, `summary.json` (with host contacts), `plan.json` |

**Archive (not in git):** `~/.retro-fleet/v2-evidence/2026-12-23/mglx1223/`: `pkttime.exe`,
`demo1.pktrec`, `RUN.BAT` as generated, `MANIFEST.md5`. No frames were taken.
