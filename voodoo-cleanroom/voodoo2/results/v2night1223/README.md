# v2night1223: the V2 night job on `.243`, stopped before its first command

Workflow `v2-mglx-m1-243`, hardware phase, 2026-12-24 00:36-00:52 (host clock, EST: first command
00:36:05, commit 00:51:45). Clean-room lane, Voodoo 2 box `.243` (N5R5L9, P166, Win98 SE, agent
1.106.2). An adversarial check of every figure here follows at the end.

## Result

**Nothing ran on `.243`.** The box left the network at about 00:33, together with `.124`, `.145`,
`.186` and `.240`, before this phase sent it a single command. This phase changed no file on the box,
so there is nothing to put back. (Host services did write to it earlier in the boot: see "For the
next night".) The job's deployhold stays in place until 2026-12-24 12:40:23.

| step (prep's order) | what happened |
|---|---|
| 0 dryrun.py (host only) | ran 00:36:05: every `plan_problems` none, every md5 pin OK (`dryrun_0036.txt`). [I] exit 0: the raw output is complete, and the script sets no exit code of its own |
| 1 deployhold | the coordinator's hold taken over at 00:40:23: `v2-mglx-m1-243 job`, 720 min |
| 2 box243.py pre | 00:40:34: `UNREADABLE: [Errno 113] Connect call failed`, exit 2, no JSON written |
| 3 F7 pkttime `--ux` | not run |
| 4 box243.py check `--require-boot-proven` (the boot proof) | not run |
| 5 mglx_gate (the M1 gate) | not run |
| 6-10 mglx_shot, mglx_m1load, xport2_inert, xport2_inert_shot, xport2_probe | not run |
| 11 judges (gate.py, shotmatch, inertjudge, probejudge) | not run: no batch |
| 12 put back + release | nothing to put back; the hold is kept (the stop rule) |

The order would have been the prep's (mglx_gate first, so the gate gets the clean boot). Nothing
ran, so that choice was never tested.

## Why it stopped

- [V] Five boxes lost the chat daemon's connections within 65 s (`host_fleet_drop_0033.txt`):

  | box | time | how |
  |---|---|---|
  | `.240` | 00:32:43 | TCP reset |
  | `.145` | 00:32:52 | TCP reset |
  | `.186` | 00:33:04 | TCP reset |
  | `.124` | 00:33:16 | TCP reset |
  | `.243` | 00:33:48 | timeout |

- [V] The daemon last heard from `.243` at about 00:33:03. Its 00:35:08 line says "no reply for 125s".
- [V] The daemon's reconnects then failed with errno 113, from 00:34:24 (`.240`) to 00:35:10 (`.186`);
  `.243` at 00:35:08. Errno 113 is EHOSTUNREACH: no ARP reply. It is not a refusal (that is 111).
  At 00:38 retro-autodeploy logged all five as "no longer answers". `.110`, `.133` and `.171` stayed up.
- [V] `.243` did not answer ARP at 00:40:51 (TCP 9898, 9897 and 139: no route to host). Four more
  checks from 00:44 to 00:50 were reported, but they are not in the evidence.
- [V] It has answered no sweep since 00:35. The daemon has no "new agent online" line from 00:35 to
  01:10. Its claim lines at 00:46:25, 00:56:37 and 01:06:49 name only `.110`, `.133` and `.171`, and
  so do retro-gameindex's "agents up" lines to 01:07:30. The share mirror was unchanged at 01:05.
- [V] `.243`'s own log, as its share mirror shows it, ends normally at 00:32:53 (box clock) with a
  PING. There is no REBOOT or SHUTDOWN line and no console control event in it. The agent copies its
  log to the share at most once a minute, so at least the box's last half minute is not in the
  mirror.
- [I] Someone switched the boxes off for the night. A clean Windows shutdown closes the agents'
  sockets with a reset. The resets came 9-12 s apart, which fits a person going along the row
  pressing power buttons. `.243` timed out instead, which fits a power-off that sends no reset. No host
  tool sent SHUTDOWN: there is none in the host journals or in the agents' mirrored logs. Not proven:
  each mirror ends 25 s to 2 minutes before its box dropped (box clocks, as the logs give them).
- The task's rule for a lost agent or a person is to stop, close nothing, keep the hold and report.
  Waiting would not help. `.243` comes back only if someone powers it on, and that is a new boot
  with a person at the box, which is itself a stop.

## The box before and after

Before: the agent's share mirror (`box243_agent_excerpt.txt`). Box clock, which runs 19-20 s ahead
of the host.
- [V] One boot. AGENTRUN.BAT ran, then agent 1.106.2 started at 19:42:20.
- [V] 6,362 log lines from the AGENTRUN.BAT line on, with 1,084 commands. None is a LAUNCH, EXEC,
  EXECW, UICLICK, CLICKSHOT, UIKEY, PROCKILL, DELETE, REBOOT, SHUTDOWN, RESTART or QUIT. The commands
  are DOWNLOAD, PING, DIRLIST, UPLOAD, GAMESYNC, PROCLIST, GAMEINDEX, FAVAPPLY, MKDIR, HWPROFILE,
  SYSINFO, WINLIST and REGREAD, plus the chat bus's LOG_*, PROXY_GET and PROMPT_WAIT. 632
  connections came from the host and one from 127.0.0.1.
- [V] The local chat client connected from 127.0.0.1 at 19:42:25 and sent LOG_CLEAR, which
  `retro_chat.exe` sends when it starts. The agent dropped that idle slot at 19:47:28. Whether
  RETRO_CHAT.EXE still ran at 00:33 is not in the log.
- [V] At 21:54:50 a host tool read the box: SYSINFO, PROCLIST, WINLIST, a DIRLIST of the Quake II
  folder and a DOWNLOAD of both DLLs. It is the boot's only WINLIST. `glide2x.dll` was 238,606 B and
  `3dfxgl.dll` 141,824 B: the sizes of `cff8df2d` and `4cfb7da7`. No `mglx.dll` or `mgl*.dll` was
  listed. The log holds no md5, and no saved copy of that read was found. [I] It is the read that
  `remaining-work.md` on master reports as "Read at 22:05": Retro Chat in front, no dialog, the two
  md5s, no `mgl*.dll`.
- [V] The 50 UPLOADs all wrote game-server favourites: the two Quake II `autoexec.cfg` on E:, the C:
  copy of one, Unreal.ini, UnrealTournament.ini and files under `C:\RETRO_AGENT\FAVS`. [I] All are
  retro-gameindex's: the paths are its own, and each falls in one of its passes (19-20 s later by the
  box clock).
- [V] retro-autodeploy ran GAMESYNC at 22:10-22:14 because Painkiller was a new title. Painkiller is
  gated on this box (it needs XP). The run counted 179 copied + 49 gated = 228 titles, 0 file errors
  and 5 files written.
- [V] The library's `Quake2Win9x` has no `glide*.dll` and no `mgl*.dll` (searched case-insensitively),
  so GAMESYNC cannot replace the box's `cff8df2d`. Its `3dfxgl.dll` is `4cfb7da7`.

After: **not read. The box is off the network.** [V] This phase sent `.243` nothing: box243's first
connect failed.

| read-back the task asks for | state |
|---|---|
| `glide2x.dll` = cff8df2d, `3dfxgl.dll` = 4cfb7da7 | not read (box off); this job wrote nothing. The sizes matched at 21:54:50 |
| no mglx or test file in the game folder | not read; this job uploaded nothing |
| no #32770 | not read |
| the agent answers | **no**: ARP fails |
| RETRO_CHAT.EXE running, no orphaned WINOA386.MOD | not read; the log shows only the chat client's connection at 19:42:25 |

## For the next night: the boot proof would have failed anyway

- [V] retro-gameindex wrote `E:\GAMES\Quake2Win9x\baseq2\autoexec.cfg` four times in this boot, at
  19:45:10, 20:15:16, 20:25:34 and 22:15:40 (box clock). The first came three minutes after the agent
  started. Its journal (host clock) shows each pass: the first after the boot (19:44:50, 4 servers), a
  fifth Quake II server (20:14:57), four again (20:25:15), and 22:15:21, after a GAMESYNC.
- [V] That GAMESYNC (22:10-22:14) took the library's copies of Unreal.ini and UnrealTournament.ini
  back, and logged it. At 22:15:21 gameindex rewrote exactly the four E: files GAMESYNC can reach and
  left the C: copy "unchanged". [I] GAMESYNC had also put back the two Quake II `autoexec.cfg`. It
  does not log those copies, and the library's is 4,695 B against the box's 5,186 B.
- [V] The coordinator's hold was written between 22:19:52, gameindex's last pass to touch `.243`
  ("unchanged"), and 22:22:27, its first "holds" line. [I] 22:19:56: the hold's end, 03:19:56, minus
  300 minutes. From 22:20:59 (box clock) the box got only PINGs and connections that sent nothing.
- [V] Offline, `box243.boot_proof()` on the mirrored log (`bootproof_offline.txt`, re-run in the check):
  - with no write in the folder it says PROVEN, with 0 commands that can start a program;
  - with the 22:15:40 write it says UNPROVEN, and so it does with the first write (19:45:10) alone.
    Only `FLEETKEY.CFG` is exempt (`NOT_A_GAME_WRITE`);
  - with the file at the library's own time, as a GAMESYNC copy leaves it, it says PROVEN.
- [V] `judge_pre` stops on any boot verdict but PROVEN. [I] So `box243.py pre` would have stopped the
  job at step 2 even with the box up. The agent's UPLOAD sets no file time (`agent/src/files.c`; only
  `gamesync.c` calls SetFileTime), so the file's write time is the upload time. This was never read
  from the box.
- [V] **`.243` also owes a full GAMESYNC.** `~/.retro-fleet/autodeploy.json` still records the old
  deploy generation for N5R5L9. `.133` and `.171` carry the one published at 22:16:22 (DOOM 3 1.3.1
  and OpenCoop). retro-autodeploy works through the boxes one at a time. It reached `.243` at 00:36:26
  and left it alone for the coordinator's hold. [I] Without the hold it would have tried GAMESYNC
  RESET + START then, and found the box gone. It will try again when the job's hold ends at
  12:40:23, if the box answers.
- Two ways to fix the boot proof:
  1. Take the deployhold before `.243` is powered on, and keep it through the job. Gameindex and
     autodeploy honour it from that moment, so nothing writes into the Quake II folder after the
     boot, and the owed GAMESYNC waits for the release. This needs no code. Tonight's hold covers a
     power-on before 12:40:23; after that, take a new one first.
  2. Or let `box243.py` accept a write there that a logged UPLOAD of that exact path explains.

## What is proven and what is not

| | |
|---|---|
| [V] | no command from this phase reached `.243` |
| [V] | `.243` has been off the network since about 00:33, with four other boxes; it answered no sweep up to 01:10 |
| [V] | in this boot no command that starts a program reached the box (no LAUNCH, EXEC, EXECW, UICLICK, CLICKSHOT or UIKEY), and no PROCKILL, REBOOT or SHUTDOWN |
| [V] | host services wrote to the box in this boot: gameindex's 50 UPLOADs (the Quake II `autoexec.cfg` four times) and GAMESYNC's 5 files |
| [V] | the host side is ready: the dryrun matches the prep's (only the simulated holds' times differ) and every staged md5 matches its pin |
| [V] | the job's hold is in place: `deployhold.py (voidsstr)`, `v2-mglx-m1-243 job`, until 12:40:23 |
| [I] | why the boxes went off (a person, most likely) |
| not known | `.243`'s state now (not read) |
| not measured | F7 pkttime `--ux`, the step B M1 gate, the shot and load batches, the transport's inert check, the probe |

## Remaining-work lines to change (`voodoo-cleanroom/docs/remaining-work.md`, not edited here)

Master moved on while this worktree stood still: the clone's `origin/master` (`e45eb285`, 12-24
00:10) is 11 commits past this worktree's base (`a748a8b3`). The lines below are given on both. Find
them again after a fetch.

- **The `.243` status.** Master already says `.243` is back: line 29 ("`.243` is back (19:42)") and
  "Waiting on you" item 0 at line 177 ("Closed 2026-12-23 19:42"). The base copy still has item 0 open
  at line 150. Either way, add: `.243` went off the network again at about 00:33 12-24, with four
  other boxes, before the night job's first command (`v2night1223`). Power it on when the lane may
  run, but take the deployhold first. Otherwise gameindex rewrites the Quake II `autoexec.cfg` after
  the boot, and box243's boot proof counts that as a possible game run. The box also owes a GAMESYNC
  RESET + START for the 22:16:22 deploy generation, which runs when the hold ends. Master's "Read at
  22:05" is, [I], the read at 21:54:50 box clock (about 21:54:31 host).
- **"Not run: mglx's milestone-1 gate (step B) and the transport's inert check"** (master lines
  115-116, base 88-89): add that they did not run on 12-24 either, because the box went dark before
  the job.
- **"Everything waits for `.243` to come back"** (master lines 380-381, base 346-347) stands.

## tests/README.md rows

None new: this phase changed no code. The prep's tests, `test_v2_box243.py` and `test_v2_bootproof.py`,
pass on the host (57 tests, re-run in the check). `tests/README.md` has no rows for them yet. The rows
the prep reported are not in the tree, so this check could not compare them.

## Files

| file | what |
|---|---|
| `box243_agent_excerpt.txt` | `.243`'s agent log since the boot, from its share mirror: the boot, every command counted, the 22:10 GAMESYNC, the 22:15:40 UPLOAD, the last lines |
| `host_fleet_drop_0033.txt` | daemon, autodeploy and gameindex lines, plus this job's commands, host clock |
| `bootproof_offline.txt` | the offline boot-proof check: script and output |
| `dryrun_0036.txt` | the dryrun's pins and plan checks, and its diff against the prep's run |

Raw copies, outside the repo: `~/.retro-fleet/v2-evidence/2026-12-23/v2night1223/`. The agent log
mirrors there have md5 `26ca2b1e` (`.log.1`) and `3d85994f` (`.log`), the full dryrun `68e2a184`,
and the daemon journal for 00:20-00:45. No frames and no batch folders exist.

The evidence files are kept as written. Three of their lines are wrong, and the check below corrects
them: `dryrun_0036.txt` ends "(diff exit 0)", but a raw diff of the two runs exits 1 (only the
simulated holds' times differ). `box243_agent_excerpt.txt` calls 00:32:58 "host time", and
`bootproof_offline.txt` calls it "the mirror's write time". It is the box log's own write time, box
clock, which the agent's copy carries over. (That is the time `box243.py` expects there, so the
offline result stands.)

## The hold

`python3 scripts/fleet/deployhold.py show 192.168.1.243` reads `deployhold.py (voidsstr)`
`v2-mglx-m1-243 job` until 2026-12-24 12:40:23. It is kept because a stop keeps the hold. While it
stands, retro-autodeploy and retro-gameindex leave `.243` alone. It ends by itself. When it ends,
and if the box answers, autodeploy offers it the owed GAMESYNC and gameindex starts writing
favourites again. Release it early with `python3 scripts/fleet/deployhold.py release 192.168.1.243`
if the box should rejoin them before then.

Also seen, not touched: `.124` dropped at 00:33:16 while another session holds it until 08:35
(`icdnv10s6a/run_step.sh`, whose hold text says "NOT PUT BACK - S4 may still be the system ICD").
That session should know its box went dark.

## Adversarial check

Done after the phase, read-only; finished 2026-12-24 about 01:20 (host clock). There was no fleet
contact; the share was only read, through `/mnt/retro-share`. Each figure was re-derived from the
evidence files, the raw archive, the host's journals (`retro-chat-daemon`, `retro-gameindex`),
`~/.retro-fleet/autodeploy.log` and `autodeploy.json`, the hold file, the fleetbook, the code, and
`.243`'s own log as mirrored.

| # | check | result | source |
|---|---|---|---|
| 1 | commit `12c791b5` | PASS: voidsstr, only the 5 text files here, the one trailer. Its message calls the resets "an orderly shutdown" and says "nothing on it changed"; both say more than the evidence (the [I] under "Why it stopped"; rows 13 and 18). Not amended | `git show` |
| 2 | the five drops | PASS: the times; four `ConnectionResetError(104)` and one `TimeoutError`; 64.9 s first to last | daemon journal (archive) |
| 3 | "refused connects with no route to host" | WRONG: errno 113 (EHOSTUNREACH), 00:34:24-00:35:10. Fixed | daemon journal |
| 4 | when `.243` was last heard | about 00:33:03: "no reply for 125s" at 00:35:08, counted from the daemon's `mark_seen`. Added | daemon journal, `retro_chat_daemon.py` |
| 5 | still off | PASS: no "new agent online" 00:35-01:10; claim lines 00:36:13, 00:46:25, 00:56:37, 01:06:49 and gameindex's "agents up" to 01:07:30 name only `.110`, `.133`, `.171`; mirror unchanged at 01:05. The 00:44-00:50 ARP checks are not in the evidence | journals, `/mnt` |
| 6 | the mirrors' md5s | PASS: `26ca2b1e` and `3d85994f` in the archive and on the share, unchanged | md5sum |
| 7 | the mirror's time | box clock: the agent copies with `CopyFileA`, which keeps the source's write time, in FAT's 2-s steps. The excerpt's "host time" is wrong | `agent/src/main.c` sharelog, `stat` |
| 8 | the box clock | 19-20 s ahead: gameindex's 22:15:21 "wrote" against the 22:15:40 UPLOAD; its 22:19:52 pass against the 22:20:11 PROCLIST; autodeploy's 22:10:15 decision against the 22:10:35 RESET | journals, box log |
| 9 | one boot | PASS: one AGENTRUN.BAT line (`.log.1` line 4040), one agent start (19:42:20) | box log |
| 10 | what the box was sent | PASS: 6,362 lines, 1,084 commands, every per-command count; none can start a program; no PROCKILL, DELETE, REBOOT, SHUTDOWN, RESTART or QUIT; no console event | box log |
| 11 | who connected | 632 connections from `.132`, one from 127.0.0.1: the chat client (LOG_CLEAR at 19:42:25, dropped idle 19:47:28). Added | box log, `agent/tools/retro_chat.c` |
| 12 | the 21:54:50 read | sizes 238,606 and 141,824 B = the pinned files; no mglx DLL listed; no md5 in the log; no saved copy in the repo or the archive. Added | box log, `find` |
| 13 | the UPLOADs | all 50 are favourites; gameindex wrote the E: Quake2Win9x `autoexec.cfg` 4 times, not once. Fixed | box log, gameindex journal |
| 14 | why gameindex wrote at 22:15 | [I] the 22:10 GAMESYNC put the library's copies back: 2 logged, the 4 E: files rewritten, the C: copy untouched | box log, gameindex journal |
| 15 | UPLOAD and file time | PASS: no SetFileTime in `agent/src/files.c`; only `gamesync.c` sets one | grep |
| 16 | when the coordinator's hold began | between 22:19:52 and 22:22:27 [V]; 22:19:56 [I] | gameindex journal |
| 17 | after that hold | PASS: from 22:20:59 only PINGs (132) and empty connections | box log |
| 18 | the 22:10 GAMESYNC | PASS: 179 + 49 = 228, 0 file errors, 5 written; Painkiller gated (needs XP) | box log, autodeploy.log |
| 19 | the owed sync | `.243` is on the old generation in `autodeploy.json`; reached at 00:36:26 and left alone for the hold. Added | autodeploy.json, autodeploy.log |
| 20 | the library tree | PASS: no `glide*.dll`, no `mgl*.dll` (case-insensitive); `3dfxgl.dll` `4cfb7da7`, 141,824 B; `baseq2\autoexec.cfg` 4,695 B | `/mnt/retro-share` |
| 21 | the offline boot proof | PASS: the re-run gives the file's A and B; also the 19:45:10 write UNPROVEN, the library's time PROVEN | `box243.boot_proof()` |
| 22 | "would have stopped at step 2" | [I] holds: `judge_pre` stops on any verdict but PROVEN | `tools/box243.py` |
| 23 | box243's failure path | PASS: an unreadable box returns 2 before `write()`, so no JSON and no evidence folder; none exists | code, `find` |
| 24 | the step table | step 4 is the boot proof and step 5 the gate; the table had "4-10" for six batches. Fixed | prep README |
| 25 | the dryrun against the prep's | PASS: only the simulated holds' lines differ (156-158, 160-163). The raw diff exits 1, not "(diff exit 0)" | `diff` |
| 26 | the dryrun's exit code | [I] 0: not in the raw output, which is complete and has no traceback; `dryrun.py` sets no exit code | archive, `dryrun.py` |
| 27 | the md5 pins | PASS: all 7 staged files = their pins = q2once's copies | md5sum |
| 28 | step B, never C | PASS: 90 cells, 18 of them mglx, all held at B (17 `MGLX_TRANSPORT=0` with `FX_V2_CMD_TRANSPORT=0`; the probe `MGLX_TRANSPORT=2`, "the zero-packet probe"); 0 `--step-c` | archive dryrun |
| 29 | like with like | PASS: each cell's command line equals its partner's apart from the GL driver, the DLLs and the mglx env; the inert arms differ only in the Glide DLL (`cff8df2d` against `91c78e4a`) | archive dryrun |
| 30 | the order | PASS at plan level: inert ABBA (ref x2 x2 ref ref x2 x2 ref ref x2) in both sound halves; the gate's three arms in mirrored blocks (q332 mglx m148, m148 mglx q332, ...). No cell ran, so there is no run order to check | archive dryrun |
| 31 | nothing ran | PASS: no `batch_20261224*` in any tree, no `mglx1223/night/`, no `f7_1223/243/`, no frames | `find` |
| 32 | step C, a reboot | PASS: nothing here claims that step C ran or that a reboot happened | the files |
| 33 | the chat client | PASS: this phase killed nothing (it sent nothing), and the whole boot has no PROCKILL | box log |
| 34 | the box after | PASS: marked not read; nothing assumed | this README |
| 35 | the hold | PASS: the file reads `deployhold.py (voidsstr)`, `v2-mglx-m1-243 job`, 12:40:23 (written 00:40:23). Gameindex saw a hold on `.243` at every pass from 22:22:27 to 01:07:27, so no pass found it unheld | hold file, gameindex journal |
| 36 | no SHUTDOWN sent | PASS: none in the last 400 lines of the five mirrors, or in the host journals 00:25-00:36 | mirrors, journals |
| 37 | each mirror's end before its drop | 25-119 s, box clocks as written (offsets known only for `.243` and `.240`, which reads 3 h behind); the mirror is copied at most once a minute | mirrors, `SHARELOG_PERIOD_MS` |
| 38 | fleetbook #412 | present (00:51:51). It says "= orderly shutdowns" and "nothing on the box changed"; both say more than the evidence. Not edited | fleetbook |
| 39 | the remaining-work lines | 150 and 88-89 are right for the base copy and "347" is 346-347; master has moved (lines 29, 177, 115-116, 380-381) and already calls `.243` back. Fixed | both copies |
| 40 | the tests | `test_v2_box243.py` and `test_v2_bootproof.py`: 57 pass; no tests/README rows for them yet; the rows the prep reported are not in the tree | pytest |

What was corrected:

| # | was | now | why |
|---|---|---|---|
| 1 | "No file on the box changed" | this phase changed no file | gameindex and GAMESYNC wrote in this boot (rows 13, 18) |
| 2 | "4-10 mglx_gate, ..." (six names) | 4 the boot proof, 5 mglx_gate, 6-10 the rest | the prep's order |
| 3 | "refused connects with no route to host" | errno 113, no ARP reply, 00:34:24-00:35:10 | a refusal is errno 111 |
| 4 | "[V] four checks from 00:44 to 00:50" | reported, not in the evidence; the sweeps to 01:10 instead | no record of them |
| 5 | gameindex "rewrote ... at 22:15:40" | four writes, the first at 19:45:10 | box log |
| 6 | the dryrun's "exit 0" | [I] | not in the raw output |
| 7 | (missing) | `.243` owes a GAMESYNC for the 22:16:22 generation | autodeploy.json |
| 8 | (missing) | the 21:54:50 read, and when `.243` was last heard | box log, daemon journal |
| 9 | "Line 150", "Lines 88-89", "Line 347" | both copies' lines; 346-347; master already says `.243` is back | the files |
| 10 | "The three rows the prep reported stand" | not in the tree, so not checked | - |
| 11 | in the evidence files, kept as written: "(diff exit 0)"; "written 00:32:58 host time"; "the mirror's write time" | exit 1; box clock; the box log's own write time | `diff`; `CopyFileA` |
