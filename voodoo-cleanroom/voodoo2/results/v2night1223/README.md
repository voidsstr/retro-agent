# v2night1223: the V2 night job on `.243`, stopped before its first command

Workflow `v2-mglx-m1-243`, hardware phase, 2026-12-24 00:33-00:55 (host clock, EST). Clean-room lane,
Voodoo 2 box `.243` (N5R5L9, P166, Win98 SE, agent 1.106.2).

## Result

**Nothing ran on `.243`.** The box left the network at about 00:33, together with `.124`, `.145`,
`.186` and `.240`, before this phase sent it a single command. No file on the box changed, so
there is nothing to put back. The job's deployhold stays in place until 2026-12-24 12:40:23.

| step (prep's order) | what happened |
|---|---|
| 0 dryrun.py (host only) | ran 00:36, exit 0: every `plan_problems` none, every md5 pin OK (`dryrun_0036.txt`) |
| 1 deployhold | the coordinator's hold taken over at 00:40:23: `v2-mglx-m1-243 job`, 720 min |
| 2 box243.py pre | 00:40:34: `UNREADABLE: [Errno 113] Connect call failed`, exit 2, no JSON written |
| 3 F7 pkttime `--ux` | not run |
| 4-10 mglx_gate, mglx_shot, mglx_m1load, xport2_inert, xport2_inert_shot, xport2_probe | not run |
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

- [V] By 00:35 each one refused connects with "no route to host". At 00:38 retro-autodeploy logged
  all five as "no longer answers". `.110`, `.133` and `.171` stayed up.
- [V] `.243` did not answer ARP at 00:40:51 or at four checks from 00:44 to 00:50.
- [V] `.243`'s own log, as its share mirror shows it, ends normally at 00:32:53 with a PING. There
  is no REBOOT or SHUTDOWN line and no console control event in it.
- [I] Someone switched the boxes off for the night. A clean Windows shutdown closes the agents'
  sockets with a reset. The resets came 9-12 s apart, which fits a person going along the row
  pressing power buttons. No host tool sent SHUTDOWN: there is none in the host journals or in the
  agents' mirrored logs. Not proven: each mirror ends 25 s to 2 minutes before its box dropped.
- The task's rule for a lost agent or a person is to stop, close nothing, keep the hold and report.
  Waiting would not help. `.243` comes back only if someone powers it on, and that is a new boot
  with a person at the box, which is itself a stop.

## The box before and after

Before: the agent's share mirror (`box243_agent_excerpt.txt`, box clock).
- [V] One boot. AGENTRUN.BAT ran, then agent 1.106.2 started at 19:42:20.
- [V] 6,362 log lines since then. None is a LAUNCH, EXEC, EXECW, UICLICK, CLICKSHOT or UIKEY.
  The commands are DOWNLOAD, PING, DIRLIST, UPLOAD, GAMESYNC, PROCLIST, GAMEINDEX, FAVAPPLY,
  MKDIR, HWPROFILE, SYSINFO, WINLIST and REGREAD, plus the chat bus's LOG_*, PROXY_GET and
  PROMPT_WAIT.
- [V] The local chat client connected from 127.0.0.1 at 19:42:25, and the agent dropped that idle
  slot at 19:47:28. Whether RETRO_CHAT.EXE still ran at 00:33 is not in the log.
- [V] retro-autodeploy ran GAMESYNC at 22:10-22:14 because Painkiller was a new title. It finished
  with 0 file errors and 5 files written.
- [V] The library's `Quake2Win9x` has no `glide2x.dll`, so GAMESYNC cannot replace the box's
  `cff8df2d`. Its `3dfxgl.dll` is `4cfb7da7`.

After: **not read. The box is off the network.** [V] This phase sent `.243` nothing: box243's first
connect failed.

| read-back the task asks for | state |
|---|---|
| `glide2x.dll` = cff8df2d, `3dfxgl.dll` = 4cfb7da7 | not read (box off); this job wrote nothing |
| no mglx or test file in the game folder | not read; this job uploaded nothing |
| no #32770 | not read |
| the agent answers | **no**: ARP fails |
| RETRO_CHAT.EXE running, no orphaned WINOA386.MOD | not read; the log shows only the chat client's connection at 19:42:25 |

## For the next night: the boot proof would have failed anyway

- [V] retro-gameindex rewrote `E:\GAMES\Quake2Win9x\baseq2\autoexec.cfg` at 22:15:40 (box clock).
  It wrote 4 Quake II servers through an UPLOAD in the agent's log. That was before the
  coordinator's hold at 22:19:56. From 22:22 on, gameindex logged the hold and left `.243` alone.
- [V] Offline, `box243.boot_proof()` on the mirrored log (`bootproof_offline.txt`):
  - with no write in the folder it says PROVEN, with 0 commands that can start a program;
  - with that one write added it says UNPROVEN. Only `FLEETKEY.CFG` is exempt (`NOT_A_GAME_WRITE`).
- [I] So `box243.py pre` would have stopped the job at step 2 even with the box up. The agent's
  UPLOAD sets no file time (`agent/src/files.c`), so the file's write time is the upload time. This
  was never read from the box.
- Two ways to fix it:
  1. Take the deployhold before `.243` is powered on. Gameindex and autodeploy honour it from that
     moment, so nothing writes into the Quake II folder after the boot. This needs no code. Tonight's
     hold covers a power-on before 12:40:23; after that, take a new one first.
  2. Or let `box243.py` accept a write there that a logged UPLOAD of that exact path explains.

## What is proven and what is not

| | |
|---|---|
| [V] | no command from this phase reached `.243` |
| [V] | `.243` has been off the network since about 00:33, with four other boxes |
| [V] | the host side is ready: the dryrun matches the prep's (only the simulated holds' times differ) and every staged md5 matches its pin |
| [V] | the job's hold is in place: `deployhold.py (voidsstr)`, `v2-mglx-m1-243 job`, until 12:40:23 |
| [I] | why the boxes went off (a person, most likely) |
| not known | `.243`'s state now (not read) |
| not measured | F7 pkttime `--ux`, the step B M1 gate, the shot and load batches, the transport's inert check, the probe |

## Remaining-work lines to change (`docs/remaining-work.md`, not edited here)

- **Line 150, "Waiting on you" item 0.** `.243` was powered on 12-23 19:42 and switched off about
  00:33 12-24, with four other boxes, before the night job's first command (`v2night1223`). Power it
  on when the lane may run, but take the deployhold first. Otherwise gameindex rewrites the Quake II
  `autoexec.cfg` after the boot, and box243's boot proof counts that as a possible game run.
- **Lines 88-89.** "Not run: mglx's milestone-1 gate (step B) and the transport's inert check":
  add that they did not run on 12-24 either, because the box went dark before the job.
- Line 347 ("Everything waits for `.243` to come back") stands.

## tests/README.md rows

None new: this phase changed no code. The three rows the prep reported stand as the prep gave them.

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

## The hold

`python3 scripts/fleet/deployhold.py show 192.168.1.243` reads `deployhold.py (voidsstr)`
`v2-mglx-m1-243 job` until 2026-12-24 12:40:23. It is kept because a stop keeps the hold. While it
stands, retro-autodeploy and retro-gameindex leave `.243` alone. It ends by itself. Release it early
with `python3 scripts/fleet/deployhold.py release 192.168.1.243` if the box should rejoin them before
then.

Also seen, not touched: `.124` dropped at 00:33:16 while another session holds it until 08:35
(`icdnv10s6a/run_step.sh`, whose hold text says "NOT PUT BACK - S4 may still be the system ICD").
That session should know its box went dark.
