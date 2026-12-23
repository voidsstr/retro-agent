# F7 on `.243`: the plan to time the new bodies on the P54C (NOT RUN)

**Status: prepared, never run.** No step of F7 contacted `.243` or any other fleet box. This
file says how to run it. It uses plan c's method and plan c's runner
(`minigl/tools/pkttime/run243.py`), which ran on `.243` on 2026-12-23 and passed
(`../mglx1223/README.md`). F7 adds one option, `--ux`.

**Updated after the review (2026-12-23).** The build is now `out/pkttime_f7r`. Under `--ux` the
chat client is left running. A run that never finishes keeps its hold. C.1 and C.3 now allow for
the FIFO bus, which pkttime cannot see. The bands are the new ones. `README.md` lists the
findings.

`.243` has been unreachable since plan c's reboot step on 2026-12-23 at 07:07 (`../mglx1223/README.md`,
"Box state"). A person has to bring it back first.

## What it measures

pkttime is a plain Win32 console program. It replays demo1's 19,160 recorded step C calls
through mglx's own emitter bodies into a buffer in memory and times each call with RDTSC. It
loads no Glide and draws nothing.

With `--ux`, `RUN.BAT` runs `checku` and `timeu` instead of `check` and `time`. Those are the same
four passes plus pass UX: `MGLX_EMIT=asmu`, which runs `emit_x87u.S`'s bodies. `checku` compares
UX's words with the C body's for every call, on the P54C itself.

## Preconditions

1. `.243` answers PING on 9898. It needs a person first (see above): plan c's README lists what to
   look at on its screen before powering it on.
2. Someone can get to `.243` while the run is on. Recovering a Win9x box needs a person. The run
   sends no EXEC and no reboot.
3. Nothing else is using `.243`. run243 takes a 30-minute deployhold and refuses if
   `scripts/fleet/deployhold.py hold` fails.
4. The two input files are the ones tested here:

       cd /home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/minigl
       md5sum out/pkttime_f7r/pkttime.exe out/pkttime_f7r/demo1.pktrec
       # ec926a6d80131d92818138f2199e274f  out/pkttime_f7r/pkttime.exe
       # e18f7e4a2d8376f62b61bed1e8691bc7  out/pkttime_f7r/demo1.pktrec

   If `out/pkttime_f7r` is gone:
   - Rebuild with `sh tools/pkttime/build.sh out/pkttime_f7r`. pkttime.exe is reproducible: a
     rebuild into a scratch folder at HEAD 410d521d+ gave `ec926a6d` again [M]. mglx.dll's md5
     changes with the git hash, because `log.c` prints it; pkttime.exe does not link `log.c`.
   - Copy the recording from `~/.retro-fleet/v2-evidence/2026-12-23/mglx1223/demo1.pktrec`, which
     has the same md5 [M]. Read it; never write there.
   - `out/pkttime_f7` is the build as it was reviewed (pkttime.exe `fbfd85b2`). Do not time it:
     it has the drain, the FXCHs, the loop and the placement the review found wanting.
5. The dry run prints the same 12 steps as `plan/dryrun.txt` (checked again after the review:
   the same bytes).

## The invocation

From `voodoo-cleanroom/minigl`:

    python3 tools/pkttime/run243.py out/pkttime_f7r --ux --host 192.168.1.243 --reps 5 --wait 150
    python3 tools/pkttime/run243.py out/pkttime_f7r --go --ux --host 192.168.1.243 --reps 5 --wait 150

- The first line is the dry run. It contacts nothing (`plan/dryrun.txt`, exit 0).
- The second line is the run. `--reps 5` and `--wait 150` are plan c's values (the defaults).
- `--ux` is the only change from plan c.

## What it uploads, to `C:\PKTTIME`

| file | bytes | what it is |
|---|---|---|
| `PKTTIME.EXE` | 53,248 | `out/pkttime_f7r/pkttime.exe`, md5 `ec926a6d80131d92818138f2199e274f` |
| `D0` ... `D6` | 1,048,576 each | the recording in 1 MiB pieces |
| `D7` | 794,616 | the last piece; D0-D7 join to 8,134,648 bytes, md5 `e18f7e4a2d8376f62b61bed1e8691bc7` |
| `RUN.BAT` | 187 | `plan/RUN_BAT.txt`: COMMAND.COM dialect, CRLF; `%1` is the run's nonce |

`RUN.BAT` does the following:

    copy /b D0+D1+D2+D3+D4+D5+D6+D7 DEMO1.PKR
    PKTTIME.EXE checku DEMO1.PKR CHECK.TXT 1 %1
    PKTTIME.EXE timeu DEMO1.PKR TIME.TXT 5 %1
    echo done %1>DONE.TXT
    cls

While it runs, `C:` holds about 16.3 MB more: the pieces, the joined `DEMO1.PKR`, the exe and the
reports.

## What it deletes, stops and leaves

- **Before the upload:** `DONE.TXT`, `TIME.TXT`, `CHECK.TXT` and `DEMO1.PKR`. DIRLIST must then
  show none of them, so a report left by an earlier run cannot be read for this one.
- **After the fetch:** 14 DELETEs, one for every file above plus the three reports and
  `DEMO1.PKR`. DIRLIST should then list nothing. The empty folder stays, as it did after plan c.
- **Nothing else.** It sends no EXEC and, with `--ux`, no PROCKILL. `RETRO_CHAT.EXE` is left
  running, and the log says so. It is a console program, and on Win98 killing one orphans its DOS
  VM (`WINOA386.MOD`); Windows then will not shut down or restart until someone is at the box.
  Plan c's run stopped and restarted it, and `.243` carried an orphaned `WINOA386.MOD` at the
  reboot that did not come back (`../mglx1223/README.md`). Its polls wait parked in the agent,
  and pkttime keeps the fastest of its repeats, so they cost the timing nothing that matters.
- It closes no window and kills no process. A dialog, a game or `TIMER9X.EXE` stops it before any
  upload. The agent's own console is exempt by pid.

## How long it takes

- **About 3 minutes of box contact [M, plan c].** Plan c's run, with the same `--wait`:
  - connected at 07:01:52;
  - uploaded everything in 9 s and launched at 07:02:01;
  - fetched and cleaned up at 07:04:31, on the first try;
  - all in `../mglx1223/box_agent_0650-0707.txt`.
- **The run on the box itself: well under the 150 s wait [I].**
  - Plan c's four time passes' minima add up to 254M clocks a rep [M] (`../mglx1223/pkttime/243_time.txt`).
  - Pass UX should add about 36-37M a rep: the bands below times the recording's 70,259 ten-word
    and 14,482 nine-word vertices, with the 5-word calls at 545 a vertex.
  - Five reps of five passes come to 1.45-1.82G clocks: between five times the minima and five
    times the first runs. That is 9-11 s at 166 MHz, plus pkttime's own work between calls.
    `checku` runs each pass once: about 0.36G clocks, roughly 2.2 s.
  - The copy and the two reads of the 8 MB recording add some seconds. Nobody has timed them.
  - Plan c's four passes had finished before its first fetch [M].
- **If `DONE.TXT` is not there at 150 s,** run243 waits up to 4 × 60 s more, one DOWNLOAD each.
  After that it gives up. It logs one WINLIST and one PROCLIST, closes and kills nothing, starts
  nothing, and leaves the files on the box. It keeps the deployhold for 720 minutes, the longest
  deployhold gives, instead of releasing it, so that no other job touches the box until a person
  has looked. Then release it with `scripts/fleet/deployhold.py release 192.168.1.243`.
- Otherwise the deployhold lasts 30 minutes, is refreshed before every wait and is released at
  the end.

## What comes back

`out/pkttime_f7r/243_done.txt`, `243_time.txt` and `243_check.txt`. Copy them into this
folder's `243/` (plan c kept its copies in `../mglx1223/pkttime/`), with run243's own output as
`243/run243.log`.

## The pass rule

All of A, B and C must hold. D is recorded either way.

**A. run243 exits 0.** Its own checks are:
- `DONE.TXT` carries this run's nonce.
- Both reports have `END` and `verdict=PASS`.
- Both reports' `run` line has the nonce, `recording_bytes=8134648` and
  `recording_md5=e18f7e4a2d8376f62b61bed1e8691bc7`.
- `TIME.TXT` says `family=5`.
- With `--ux`, the first line says `mode=checku` in `CHECK.TXT` and `mode=timeu` in `TIME.TXT`,
  and both reports carry a `pass UX` line.

**B. The words on the P54C.**
- `CHECK.TXT`'s check line reads `passes_disagree=0 words_differ=0 first_bad_batch=-1`.
- That is what `verdict=PASS` already requires: UX's words hash and count equal UC's (the C
  body) for every one of the 19,160 calls (`pkttime.c` `pt_checks`).
- The `pass UX` line carries plan c's totals: `calls=19160 refused=8096 vertices=85445
  packets=14192 fifo_words=850640 culled=20431`.

**C. The speed.** It is read from `TIME.TXT`, within this one run: every body is compared with the
same report's UA rows, not with plan c's figures. pkttime writes to cached memory, so its
figures have no FIFO bus. The model puts `x87_10`'s bus wait at 25.1 clocks a vertex and the C
path's at 0 (`model/p5u.txt`, clk/v+bus less clk/v; `WHY.md` sections 5 and 7). In game, then,
the 10-word body saves 25.1 a vertex less than pkttime shows: 73,000 clocks a frame, 1.33 % of
the reference frame. Both 9-word bodies wait 33.0, so the 9-word comparison needs no
allowance. C.1 and C.3 carry the allowance. The arithmetic behind the bars and the predictions
below is `model/frame.txt` (`tools/frame.py`, from plan c's `cost243.json`).

1. **The 10-word body.** `layout UX pmask=0x0000bc00` must have `clocks_per_vertex` at least
   82 below `layout UA pmask=0x0000bc00`.
   - That is the 3 % rule for this layout alone, in game. 3 % of the 5,496,689-clock reference
     frame is 164,901 clocks; over 2,907.1 ten-word vertices a frame that is 56.7 a vertex. Add
     the bus allowance, 25.1, and the bar is 81.8.
   - Before the review the bar was 56.7, with no allowance (finding p5-gate-ignores-bus).
   - Predicted: UX 405-418 against about 808, about 390-403 below.
2. **The 9-word body.** `layout UX pmask=0x0002b800` must have a lower `clocks_per_vertex` than
   `layout UA pmask=0x0002b800`, which is emit_x87.S's `x87_9`.
   - Predicted: 489-505 against about 551. The model gives `a9` no code-cache misses in this
     pkttime.exe, with the fill (`WHY.md` section 4).
   - If it is not lower, the 9-word layout keeps `x87_9` under `asmu`: `a9` is not used. That is a
     one-line change in `pk_choose`, then `checku` again under Wine.
3. **The frame.** From `voodoo-cleanroom`:

       python3 -B minigl/tools/pktcost.py pkttime voodoo2/results/f7_1223/243/243_time.txt \
           --json voodoo2/results/f7_1223/243/tsc243u.json
       python3 -B minigl/tools/pktcost.py cost voodoo2/results/pkttime1223/mix.json \
           voodoo2/results/f7_1223/243/tsc243u.json --twins voodoo2/results/pkttime1223/p5.json

   The line `emit_x87u.S's bodies (pass UX, MGLX_EMIT=asmu) save N clocks a frame against as
   built (X% of the reference frame)` must say X ≥ 4.4: 3.0, plus the 1.33 points of bus,
   rounded up. Predicted: 21.3-22.3 %, so about 20.0-20.9 % in game. The same two commands
   rebuild plan c's `tsc243.json` and `cost243.txt` byte for byte from plan c's `243_time.txt`
   [M, rerun for this plan].

**D. The prediction (recorded, not a pass condition).** Predicted per vertex: UX 10-word
405-418, UX 9-word 489-505 (`WHY.md` section 5).
- A figure outside its band means the model's factor (section 4 of `WHY.md`) does not carry over
  to the new bodies. Say so in the results before any other estimate in `WHY.md` is used.
- Also record UX's `clocks_first` against UA's: the cold cost, which pkttime keeps but does not
  judge.

## If it does not pass

| what happened | what it means | next |
|---|---|---|
| run243 REFUSED before the LAUNCH (a dialog, a game, `TIMER9X.EXE`, the hold) | nothing ran; nothing to clean | fix the cause it names; never close or kill something you have not identified |
| `CHECK.TXT` `verdict=FAILED` | the words differ on the P54C, or the passes disagree | do not use `asmu`. Reproduce under Wine with `checku`, then `traceu` at `first_bad_batch` |
| no `DONE.TXT` after 390 s | the program is still running, or stuck | the files stay on the box and so does the 720-minute hold; read run243's WINLIST and PROCLIST lines, then a person looks at `.243`'s screen. Never PROCKILL a faulted Win9x process: close its dialog. Release the hold after that |
| the agent stops answering | the box is down | stop; a person is needed; this plan has no reboot step |
| C.1 or C.3 fails | the 10-word body does not pay on the P54C | `asmu` stays opt-in; `WHY.md` section 7 lists what else costs |
| only C.2 fails | `a9` is no faster than `x87_9` there | keep `x87_9` for the 9-word layout under `asmu` |

## After a pass

- Commit the reports and the pktcost output in `243/`.
- Making `asmu` the default is a separate change in `pk_read_emit` or `pk_choose`, and pkttime
  draws nothing. A game run of mglx on `.243` has to come first: plan c's step 3 cells
  (`mglx_m1load`, `mglx_shot`, `mglx_gate`), which did not run on 2026-12-23 because the box
  went dark. Its frame times include the FIFO bus, which C.1 and C.3 can only allow for.
