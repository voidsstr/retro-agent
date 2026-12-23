# mglx milestone 1 on `.243`: the hardware phase of 2026-12-23

Clean-room lane, Voodoo 2 (`voodoo-cleanroom/minigl/` mglx, MIT, and our Glide 2 fork).
Workflow `v2-mglx-m1-243`, hardware phase, 06:50-07:23. Times are the host's; `.243`'s clock runs
about 19 s ahead. A deployhold covered the span: every `retro-gameindex` pass from 06:52 to 07:22
found one and left `.243` alone. Each tool released the shared hold in its `finally` and the next
took it again, so it lapsed twice, for seconds (see "Adversarial check").

**Summary.**
- pkttime ran on the P54C and passed. Its result: the x87 body for the unpacked layouts PAYS.
- The frame costs below are the P54C's per-vertex rates times a mix recorded under Wine. They are
  a best case (warm input) and leave out the FIFO's bus. [I] The emitter alone already costs more
  than the plan allows all of mglx for its speed gate.
- The `TIMER9X` window on the desktop is the agent's own console. It was not closed.
- The first `--reboot` (before `xport2_inert`) did not come back. `.243` has been off the network
  since about 07:08 and **needs a person at the machine**. It was still dark at 07:45.
- Nothing else ran: no inert check, no probe, no mglx run, no gate. No step C anywhere.
- An adversarial check after the phase reproduced every number and corrected 16 statements in
  this README (section "Adversarial check").

## What ran

| step | when | result | evidence |
|---|---|---|---|
| (0) preflight | 06:50:32 | PASS: PONG; `glide2x.dll` `cff8df2d`, `3dfxgl.dll` `4cfb7da7`, no `glide3x.dll`; no `#32770`; GAMESYNC done 179/227 (48 gated), 0 failed; no other hold on `.243` | `state/pre_065032.json`; the hold: the `retro-gameindex` journal |
| the `TIMER9X` window | 07:01:13 | the agent's own console; nothing to close; nothing sent but PING, PROCLIST, WINLIST | `timer9xclose/record.json`, `box_agent_0650-0707.txt` |
| (1) pkttime | 07:01:33-07:04:12 | PASS on a P54C (family 5 model 2 stepping 12); check PASS; this run's nonce `660d4ebc` and the recording's md5 in both reports | `pkttime/`, `box_agent_0650-0707.txt` |
| (2) `xport2_inert` `--reboot` | 07:07:36-07:23:10 | **STOPPED before the first cell**: `safe-reboot.py` exit 7, "went down but did NOT come back within 900s" | `../batch_20261223-070736_xport2_inert/` |
| (2) `xport2_inert_shot`, `xport2_probe`; (3) `mglx_m1load`, `mglx_shot`, `mglx_gate`, `gate.py` | - | **not run**: the box is unreachable | - |
| (4) the box put back | - | **not proven**: the box is unreachable (see "Box state") | - |

The stop rule applied at step (2): a lost agent. Nothing was improvised around it.

## The `TIMER9X` window is the agent's console

The task said a `TIMER9X.EXE` console was open at 02:45, and to find what started it before closing it.

- [V] Its WINLIST pid, -179333, is `RETRO_AGENT.EXE`'s PROCLIST pid 4294787963 (modulo 2^32).
- [V] Win9x runs an `EXEC`'s `command.com` in the agent's own console and retitles that window with
  the command. The 2026-12-21 timer study ran `TIMER9X.EXE` through `EXEC` (committed 18:53 that
  day, `fc6b7756`). The title is from this boot, and a title does not survive a restart: the box
  booted on 12-21 at about 16:20 (the 12-22 SYSINFO reads in
  `../dither1222/measure/state/pre_174635.json` and `../iter1222/measure/state/pre_211959.json`; the
  06:53 read of 138,795 s agrees but was not saved). No `RETRO_~2` window existed.
- So closing it would have stopped the agent. `timer9xclose.py` would have done exactly that: it found
  windows by title only. It now never closes a window owned by the agent's process. Run on `.243` it
  answered "nothing to close" (`timer9xclose/record.json`).
- `run243.py` (pkttime) would have refused on that title (its window check matched "TIMER9X"). It now
  exempts the agent's own console by pid, never by title. A dialog still stops it, whoever owns it.
- Tests: `tests/python/test_v2_timer9xclose.py` (2 new tests: the real `.243` pids, no
  `RETRO_AGENT.EXE` in PROCLIST, a leftover beside the agent's console, the pids kept through the
  dialog loop),
  `tests/python/test_minigl_pkttime.py::test_run243_exempts_the_agents_own_console_by_pid_and_nothing_else`.
  Each new test fails when its fix is removed (checked).
- The lane README's paragraph said "a finished DOS box [V]". It is corrected.

## pkttime on the P54C

`PKTTIME.EXE` `08d9bc25` (imports KERNEL32 and USER32 only: no Glide, no card), recording
`demo1.pktrec` `e18f7e4a` (8,134,648 B, 19,160 batches from 20 Quake II demo1 frames: 300-303,
400-403, 500-503, 600-603 and 700-703; the reports' `frames=300-703` is the span), mglx git `3e915aa5`.
It is a CPU program. Its "step C" log lines are its own in-memory transport: nothing reached the Voodoo 2.
Uploaded in eight pieces (seven of 1 MiB, one of 794,616 B) to `C:\PKTTIME`, joined by `RUN.BAT`, one
`LAUNCH` (34 characters).

[V] Clocks per vertex (`pkttime/243_time.txt`). Each call ran 5 times and its fastest run was kept.
Those minima are summed over the layout's calls (refused calls included) and divided by the vertices
written. The input is in the cache and the FIFO is cached memory, so this is the best case for the CPU
work:

| pass | colour | emitters | all layouts | 10-word | 9-word | 7-word packed | 5-word |
|---|---|---|---|---|---|---|---|
| UA | unpacked | as built (x87 for 7/9) | **762.2** | 807.7 | 551.2 | - | 545.0 |
| UC | unpacked | all C | 815.8 | 808.5 | 863.6 | - | 544.9 |
| PA | packed | as built | **589.0** | - | 562.3 | 594.7 | 546.5 |
| PC | packed | all C | 803.2 | - | 863.0 | 793.3 | 544.4 |

- [V] Check pass: 0 return mismatches, 0 count mismatches, passes agree, 0 words differ, verdict PASS
  (`pkttime/243_check.txt`). The x87 and C bodies wrote the same words, so the passes compare like
  with like.
- [V] The x87 body of the 9-word layout is 36 % cheaper than its C (551 against 864 clocks a vertex).
  On each call's first run it is 19 % cheaper (854 against 1,057).
- [V] Each call's first run (`clocks_first`, its input not yet in the cache) costs 21-29 % more than
  the kept minimum: UA 965.3, UC 1,000.9, PA 761.0, PC 973.3 clocks a vertex.
- [V] The 7-word unpacked layout has no rate: all 12 of its calls were refused, so it drew no vertex.

[V] `pktcost.py cost` (`pkttime/cost243.txt`, `cost243.json`). The reference frame is 5,496,689
clocks (30.2 fps, MiniGL 1.48 over `cff8df2d` on `.243`, sound off). No frame was timed: a frame's
cost is each layout's rate times its vertices in the `q2pkt-u` mix, which was recorded under Wine
(688 frames; 3,776 vertices and 37,433 FIFO words a frame).

| emitter set | clocks a frame | ms | share of the frame | first runs (cold) |
|---|---|---|---|---|
| as built | 2,826,631 | 17.03 | 51.4 % | 3,610,046 (65.7 %) |
| all C | 3,086,550 | 18.59 | 56.2 % | 3,787,935 (68.9 %) |
| x87 for every unpacked layout | 2,245,314 | 13.53 | 40.8 % [I] | 3,009,683 (54.8 %) [I] |
| packed colour, as built | 2,216,507 | 13.35 | 40.3 % | 2,869,661 (52.2 %) |

[I] on the x87 row: the 10-word rate is estimated from the packed twin's x87 saving (200 clocks a
vertex; 207 on first runs). The first-run column is the adversarial check's: `clocks_first` put in
place of `clocks_min`, then the same two `pktcost.py` commands (see "Adversarial check").

- **Decision (rule: at least 3 % of the frame): PAYS.** x87 bodies for every unpacked layout save
  581,317 clocks a frame, 10.6 % of the reference frame. Write the unpacked x87 body (open item F7).
- [V] The decision holds on the first runs too (600,363 clocks, 10.9 %). It needs a 10-word saving
  of only 56.7 clocks a vertex; the estimate is 200.
- [V] No FIFO bus is in these figures. `pktcost.py`'s `rates()` takes pkttime's rate as it is (each
  line of `cost243.txt` is rate x vertices), and pkttime writes cached memory. At `pktcost.py`'s own
  rates the 37,433 words a frame add about 61,000 clocks (1.1 %, 1.64 clocks a word, spread) to
  283,000 (5.1 %, 7.56, back to back). Both bodies write the same words, so the decision does not
  change.
- [V] Like with like, the measurement is 11-17 % above the plan's P5 model of the same code, the same
  mix and the same scope (`mgl_emit_pkt` and everything it calls: `voodoo-cleanroom/docs/v2-minigl-plan.md` "Under
  unpacked colour", `../pkttime1223/cost_p5.txt`). As built 2.83M against 2.43M, all C 3.09M against
  2.64M, packed 2.22M against 1.99M (and the two x87-everywhere estimates, 2.25M against 2.02M). Per
  vertex, the 10-word C body is 808 against 680 and the 9-word x87 body 551 against 491 (the model
  without its bus term).
- [V] The 2.83M is about 3x the 0.90M the plan gave all of step C. The plan's 1.9-2.4M is its
  estimate of mglx as a whole under packed colour ("As built"), not of this emitter. This README
  compared the emitter with it before; that was not like with like.
- [I] The speed gate. The plan's base case needs mglx as a whole under about 2.53M clocks a frame
  (3dfx's MiniGL plus Glide's setup cost 2.95M; +8 % removes 0.42M). The emitter alone costs 2.83M
  as built. With x87 bodies everywhere it would cost about 2.25M, which leaves 0.28M for the rest of
  mglx. The plan puts the rest at 0.55-0.8M (part of it, `emit_pkt.c`'s C around the loops, may be
  inside what pkttime timed). On these numbers the base case does not pass. PAYS says the x87 body is
  worth writing. It does not say the gate can pass.
- [I] The 20 recorded frames are not the mix: 4,272 vertices a frame against 3,776, and the 10-word
  layout has 82 % of the vertices against 77 %, at 6.46 vertices a packet against 5.52. A cost per
  packet would make the mix's frame dearer than the per-vertex rates say. Not measured.

## The reboot that did not come back

| time | what | source |
|---|---|---|
| 07:07:36 | batch start; GAMESYNC done 179/227, 0 failed | `batch.log` |
| 07:07:36.8 | `safe-reboot.py` arms the PXE boot hold for MAC `00:a0:24:b9:e9:fb` | `/srv/retro-pxe/pxe_state.json` |
| about 07:07:37 | "no DOS boxes left open"; REBOOT answered `OK` | `batch.log` |
| 07:07:38 | the chat daemon's connection to the agent is reset: the agent has closed | `summary.json` `host_contacts` |
| about 07:07:56 | "agent gone after 18s": 10 s of waiting, then a probe with no answer in its 8 s timeout | `batch.log`, `safe-reboot.py` `confirm_cycle` |
| 07:09:15 | the chat daemon: connect to :9898 fails with EHOSTUNREACH (no ARP answer) | `summary.json` `host_contacts` |
| 07:17-07:21 | the host's ARP entry for `.243`: FAILED, then INCOMPLETE | `ip neigh` (read, not saved) |
| 07:23:10 | 900 s without the agent: exit 7, batch STOPPED, hold released by v2batch | `batch.log` |
| 07:30, 07:40 | the chat daemon's discovery claims `.124` only | the daemon's journal |
| 07:45:53 | ARP entry FAILED; no deployhold on `.243` | `ip neigh`, `deployhold.py` (the adversarial check) |

- [V] The agent closed within about 2 s of the REBOOT. [V] The first probe, 10 s later, got no
  answer in 8 s. A refused connection would have read "gone after 10s". [V] By 07:09:15 there was
  no ARP answer. [I] So the box stopped answering on the network within about 20 s and never came
  back. Where it stopped (late shutdown, POST, ScanDisk, IO.SYS, the Windows boot) cannot be seen
  from here.
- [V] An **orphaned console VM** was on the box at 06:50: `WINOA386.MOD` pid 4294887043, its parent
  4294791855 no longer running, its window `0000039C` (class `tty`, no title) the foreground window
  since at least 12-22 17:46 (`../dither1222/measure/state/pre_174635.json`). [I] It was still there
  at the reboot. No read after 06:50 could see it.
- [V] safe-reboot's DOS-box close cannot see such a window. It works from WINLIST, and the agent's
  WINLIST leaves out invisible and untitled windows (`agent/src/input.c`). WINKEY9X also finds windows
  by title only.
- [I] That VM is a weak candidate. Fleetbook recipes #64 and #121 describe Win98 refusing to shut down
  past a running DOS VM: Windows stays up, the agent keeps answering, and safe-reboot ends with exit 6
  ("REBOOT DID NOT HAPPEN"). Here the agent closed at once and the network went within about 20 s.
  That fits a stop later in the shutdown or in the restart (POST, the disk, the boot); #64 names a POST
  stop too. This VM began in the boot of 12-21, so it is not what the 12-15 and 12-20 failures had in
  common.
- [V] The same signature (REBOOT `OK`, "agent gone after 18s", never back in 900 s) on this box:
  2026-12-15 (fleetbook: "safe-reboot: agent went down after 18s and did NOT come back in 900s (ARP
  FAILED)", after a DirectX 7 install), 2026-12-20 (`batch_20261220-022209_ab1220`) and
  2026-12-23. [I] Each time the box stayed dark until a person restarted it. Reboots that came back:
  2026-12-05 (`safe-reboot.py` exit 0, back in 85 s; fleetbook) and the two of 12-21 around the
  `MaxPhysPage` change (`docs/machines/192.168.1.243-N5R5L9.md`). v2batch's `--reboot` has run twice on
  this box and failed both times.

## Box state

| | before (06:50, read) | after (07:23) |
|---|---|---|
| agent | PONG [V]; 1.106.2, up 138,795 s at 06:53 (read, not saved; the share's `retro_agent.exe.ver` and `fleet-inventory\N5R5L9.json` say 1.106.2) | **unreachable** (no ARP answer) |
| `E:\GAMES\Quake2Win9x\glide2x.dll` | `cff8df2d` [V] | [I] `cff8df2d`: no cell ran, so nothing was staged |
| `E:\GAMES\Quake2Win9x\3dfxgl.dll` | `4cfb7da7` [V] | [I] `4cfb7da7`, same reason |
| mglx / `mgl332` / `mgl148` DLLs in the game folder | absent [V] | [I] absent |
| `C:\PKTTIME` | not read (`MKDIR` answers OK for an existing folder too) | [V] every file deleted (run243's DIRLIST after the 14 DELETEs listed nothing, `box_agent_0650-0707.txt`); [I] the empty folder stays |
| `#32770` dialogs | none [V] | unknown |
| `TIMER9X`-titled agent console | present (the agent's own) [V] | unknown (gone if the box restarted) |
| orphaned `WINOA386.MOD` console VM | present [V] | unknown |
| deployhold | taken 06:50 | [V] released: none at the 07:27 `retro-gameindex` pass or at 07:45:53 |
| PXE boot hold for `00:a0:24:b9:e9:fb` | - | [V] armed at 07:07:36 for 6 h, so it lapses about 13:07 (`pxe_state.json`); `.243` cannot network boot |

**What a person needs to do:** look at `.243`'s screen and note where it stopped (that is the
evidence the next reboot needs), then power it on. After it is back, check the game folder's two md5s
above and that no `mgl*.dll` or `mglx.dll` is there (DOWNLOAD each file and md5 it, as v2batch's
box read does at the start of every batch).

## What is proven and what is not

- **Proven:** pkttime's per-vertex rates on the P54C (the warm minimum and the first run) and the
  x87 decision on both; the `TIMER9X` window's owner; the two tool fixes against fakes and against
  the real box (`timer9xclose` read-only; `run243` ran).
- **Not proven:** what a real frame costs. The frame figures are rates times a Wine mix, with no bus.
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
| `pkttime/tsc243.json`, `tsc243.txt` | `pktcost.py pkttime` (line 1 names the copy it was run on, under `out/`) |
| `pkttime/cost243.json`, `cost243.txt` | `pktcost.py cost` against the `q2pkt-u` mix, twins from the P5 model. The run used `out/q2pkt-u/mix.json` and `out/pkttime3/p5.json` (not in git); `../pkttime1223/mix.json` (it differs only in a log path) and `../pkttime1223/p5.json` (the same bytes) rebuild both files byte for byte |
| `pkttime/run243.log` | the runner's own log |
| `box_agent_0650-0707.txt` | `.243`'s own agent log, 06:50:05-07:07:04 box time (CRs removed), from the share's copy `Utility\Retro Automation\agent logs\N5R5L9-agent.log`; it ends before the REBOOT |
| `../batch_20261223-070736_xport2_inert/` | the stopped batch: `batch.log`, `summary.json` (with host contacts), `plan.json` |

**Archive (not in git):** `~/.retro-fleet/v2-evidence/2026-12-23/mglx1223/`: `pkttime.exe`,
`demo1.pktrec`, `RUN.BAT` as generated, `MANIFEST.md5`. No frames were taken.

## Adversarial check

Done after the phase, read-only: no fleet contact and nothing written to the share. Each figure was
re-derived from the files above, the host's journals (`retro-chat-daemon`, `retro-gameindex`), the
fleetbook and `.243`'s own log.

To rebuild the costs (from `voodoo-cleanroom/`):

    python3 -B minigl/tools/pktcost.py pkttime voodoo2/results/mglx1223/pkttime/243_time.txt --json T.json
    python3 -B minigl/tools/pktcost.py cost voodoo2/results/pkttime1223/mix.json T.json \
        --twins voodoo2/results/pkttime1223/p5.json --json C.json

For the first-run column, run the same two commands on a copy of `243_time.txt` with each
`clocks_min` replaced by its `clocks_first`.

| # | check | result | source |
|---|---|---|---|
| 1 | every rate in the pkttime table = `clocks_min` / `vertices` (16 rows) | PASS | `pkttime/243_time.txt` |
| 2 | the committed outputs rebuilt from committed inputs | PASS: `tsc243.json`, `cost243.json`, `cost243.txt` byte for byte; `tsc243.txt` differs only in the input path on line 1 | the commands above |
| 3 | the check report | PASS: 0 mismatches, passes agree, 0 words differ; P54C family 5 model 2 stepping 12, tsc overhead 13 | `pkttime/243_check.txt` |
| 4 | the reports are this run's | PASS: nonce `660d4ebc` in both reports and `DONE.TXT`; recording md5 `e18f7e4a`, which pkttime computes on the box from the joined bytes; the files' sizes (4,850, 4,854 and 15 B) = the box's DOWNLOADs | reports, box log |
| 5 | what was staged | PASS: `PKTTIME.EXE` 40,960 B and `RUN.BAT` 185 B = the archive's (`08d9bc25`, `bc73b811`, `MANIFEST.md5`); D0-D7 = 7 x 1,048,576 + 794,616 = 8,134,648 B; `RUN.BAT` runs the `check` and `time` modes, never `trace` | box log, archive |
| 6 | pkttime cannot reach the card | PASS: it imports KERNEL32 (files, heap, the debug calls of `trace`) and USER32 (`wsprintfA`) only: no `LoadLibrary`, no `DeviceIoControl`, no Glide | `objdump -p` |
| 7 | what the host sent `.243` from 06:50 to 07:07 | PING, PROCLIST, WINLIST, GAMESYNC STATUS, SYSINFO, DIRLIST, DOWNLOAD, MKDIR, DELETE, UPLOAD, one LAUNCH. No EXEC | `box_agent_0650-0707.txt` |
| 8 | the box's own work during the timed run | none: its one scan (GAMEINDEX) was at 07:06:14 box time, after pkttime. Host services' PINGs (every 90 s) and connect-only probes (every 49 s) went on; [I] one can slow one of a call's 5 runs, which the minimum drops | box log |
| 9 | cold input | first runs cost 21-29 % more; PAYS holds (10.9 %) | the first-run column |
| 10 | the bus | not in the figures; 1.1-5.1 % of the frame; the decision does not change | `pktcost.py` `rates()`, `cost243.txt` |
| 11 | the plan's figures, like with like | measured 11-17 % above the P5 model of the same code; the old comparison was with all of mglx | `../pkttime1223/cost_p5.txt`, `voodoo-cleanroom/docs/v2-minigl-plan.md` |
| 12 | the recording against the mix | [I] a different shape (see above) | `243_time.txt`, the plan |
| 13 | `xport2_inert`'s arms | PASS: `plan.json`'s md5 pins = the host's files (`cff8df2d`, `4cfb7da7`, `91c78e4a`); the arms differ only in the Glide DLL; ABBA order (ref x2 x2 ref ref x2 x2 ref ref x2) in both sound halves. No cell ran, so nothing was staged | `plan.json`, `md5sum` |
| 14 | no claim of step C, an mglx run, a frame or a verdict | PASS: none here or in the batch's `summary.json` (cells empty); no frames in the archive | the files |
| 15 | the `TIMER9X` window's owner and the orphan | PASS: -179333 = 4294787963 (the agent) and -80253 = 4294887043 (`WINOA386.MOD`), modulo 2^32 | the state files |
| 16 | the fixes' tests | PASS: `test_v2_timer9xclose.py` and `test_minigl_pkttime.py` pass (21 pkttime tests with `MGLX_PKTTIME_OUT` set); each new test fails with its fix reverted (a scratch copy) | pytest |
| 17 | the reboot timeline | corrected: PXE arm 07:07:36.8, reset 07:07:38, the probe's meaning, EHOSTUNREACH 07:09:15 | `pxe_state.json`, `safe-reboot.py`, journals |
| 18 | "the same signature" history | corrected: 12-05 came back; 12-15, 12-20 and 12-23 did not | fleetbook `history --host 192.168.1.243` |
| 19 | the box after the phase | not read back (unreachable); every "after" cell is now [I] or unknown; still dark at 07:45:53 | `ip neigh`, daemon journal |
| 20 | the deployhold | PASS: held at every pass from 06:52 to 07:22, none at 07:27. Two gaps, about 07:01:15-07:01:33 and 07:04:12-07:04:26: in them the box saw only one connect-only probe | `retro-gameindex` journal, box log, `deployhold.py` |
| 21 | the PXE hold | armed 07:07:36.83 for 6 h (`boot_hold_seconds` 21600) | `pxe_state.json` |
| 22 | the archive | PASS: `MANIFEST.md5` matches `pkttime.exe`, `demo1.pktrec`, `RUN.BAT` | `md5sum -c` |
| 23 | the box's boot time | 12-21 about 16:20 from both 12-22 SYSINFO reads (uptimes 91,573 and 104,379 s); the unsaved 06:53 read agrees | the 12-22 state files |

What was corrected in this README:

| # | was | now | why |
|---|---|---|---|
| 1 | "One deployhold for the whole span" | two gaps of seconds | each tool's `finally` releases the shared hold |
| 2 | "frames 300-703"; "eight 1 MiB pieces"; "mglx `3e915aa5`" | 20 frames; seven of 1 MiB and one of 794,616 B; mglx git `3e915aa5` | the reports, the box log |
| 3 | "the minimum of 5 repeats" | each call's fastest of 5, summed; a warm best case | `pkttime.c`, `243_time.txt` |
| 4 | the 9-word x87 body "36 % cheaper" | 36 % warm, 19 % on first runs | `clocks_first` |
| 5 | (missing) | first-run costs, and PAYS holds on them | check 9 |
| 6 | (missing) | the frame costs are rates times a Wine mix, with no bus | `pktcost.py` |
| 7 | "above the plan's P5-table estimate (1.9-2.4M)" | 11-17 % above the P5 model of the same code; 1.9-2.4M is all of mglx | check 11 |
| 8 | (missing) | [I] the emitter alone is above the gate's base-case bar | the plan |
| 9 | "~07:07:40", "~07:08 the agent gone after 18 s" | 07:07:36.8 PXE arm, 07:07:38 reset, about 07:07:56 the probe | check 17 |
| 10 | "the network went quiet within about 90 s" | no answer about 20 s after the REBOOT | `safe-reboot.py` |
| 11 | `ip neigh` 07:17-07:21 as a source | read, not saved; 07:45:53 re-read | - |
| 12 | "[V] An orphaned console VM was on the box at the reboot" | [V] at 06:50, [I] at the reboot | only the 06:50 read sees it |
| 13 | the VM as a candidate with POST "the other" | a weak candidate: its recipes leave Windows up (exit 6) | recipes #64 and #121 |
| 14 | "the same signature ... 2026-12-05" | 12-15, 12-20, 12-23; 12-05 came back | fleetbook |
| 15 | agent version and uptime; `C:\PKTTIME` "did not exist"; the `TIMER9X` console "gone with the reboot"; "then `deployhold.py release` again" | read but not saved; not read; unknown; released (the post-condition, read) | box log, journals |
| 16 | the Files table's `out/` inputs | the committed copies in `../pkttime1223/` | `out/` is not in git |

Stale elsewhere, NOT changed here (other files; paths from `voodoo-cleanroom/`):
- `minigl/tools/README.md`: lines 21 and 102 say run243 "NOT RUN" (it ran on 12-23); line 67 says
  `pktcost.py` adds the FIFO's bus to pkttime's figures (it does not).
- `minigl/tools/pkttime/pkttime.c` line 29: the same claim about the bus.
- `docs/v2-minigl-plan.md` line 417: run243 "prepared, NOT RUN".
- `docs/remaining-work.md` line 68: "Running now (workflow `v2-mglx-m1-243`)". The phase ended at
  07:23 with the box dark.
- `README.md` (the lane's own) line 67: "The loops' own P5 estimate is 1.9-2.4M" (the plan gives the
  loops 1.3-1.6M and 1.9-2.4M to all of mglx), and "Being run (2026-12-23 ...)".
- `voodoo2/results/dither1222/README.md` line 251: the `TIMER9X` window "belongs to another job". It is
  the agent's own console.
