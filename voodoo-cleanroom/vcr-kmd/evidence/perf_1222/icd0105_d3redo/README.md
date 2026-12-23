# ICD 0.1.105 gate: its DOOM 3 speed step again (`.124`, clean-room lane, RAN 2026-12-22 21:04-21:57)

A queue step (`../../perf_1221/QUEUE.txt`) that runs the three DOOM 3 rounds of the ICD 0.1.105 release
gate (`../../perf_1221/icd0105`) again, in a clean boot of its own, and judges the whole gate with them.

## Result (21:57): DOOM 3 passes; 14 of the gate's 16 criteria pass, and the 2 left are not the driver's

All thirteen DOOM 3 runs played the timedemo. The key guard found the library's copy, read-only, before
every round and after it (`d3key.txt`), and the step's put-back left the box as the gate found it.

| criterion | before (gate alone) | now |
|---|---|---|
| speed d3 - DOOM 3 640x480x32 | no verdict (no 0.1.104 arm) | **PASS**: 0.1.105 12.536 fps (12.510, 12.561) against 0.1.104 12.239 (12.239, 12.239): **+2.42 %, faster in every cell** |
| doom3 pairs - COMPACT2 on against off | no verdict (one pair) | **PASS**: +1.69 % (d3_r1 12.510 / d3_c1 12.302) and +1.64 % (d3_r2 12.561 / d3_c2 12.359), beyond the 0.46 % noise in both |
| cells | FAIL (5 DOOM 3 cells sat at the menu) | **PASS**: 79 of 79, each on its arm's ICD and on 094i |
| ICD logs, compact2 on the card, DOOM 3 exit, box restored | PASS | PASS (this step's rounds and put-back) |
| speed rt16 - RtCW 1024x768x16 | no verdict | no verdict (the gate's rows, unchanged) |
| speed cs - Counter-Strike 1.6 1024x768x32 | no verdict | no verdict (the gate's rows, unchanged) |

- **What DOOM 3's +2.42 % is made of.** 0.1.105 with COMPACT2 off against 0.1.104: +0.75 %, the D3PALSSE
  palettes (627,256 of 747,126 built with SSE in the profiler run) and TEXROUND.
  COMPACT2's one-pass numbering adds +1.66 %: in the profiler run it drew 1,176,909 of 1,182,411 gathered
  draws, and numbered 5,502 chunk by chunk.
- **The two criteria left have no driver cause:**
  - **RtCW:** 0.1.104's `rt16_o4` demo body ran 45.97 fps, a stall; its other three bodies ran
    105.23-105.89.
    0.1.105's four ran 105.00-106.56 (mean 105.98, against 105.61 for 0.1.104's three: +0.35 %, inside
    0.1.105's own 1.5 % spread).
    A disturbed arm gives no verdict, never a wider allowance.
    *Corrected 2026-12-23: not a stall. The window finder needs a frame under 1 ms right after the map
    load, `rt16_o4` had none, and the finder took an earlier load. Re-aligned to the game's own clock
    (`gatesum.py` `RT_ALIGN_MAX`), `rt16_o4` ran 106.00 fps and RtCW PASSES: 0.1.105 105.980 against
    0.1.104 105.712 fps, +0.25 % (`reread_1223_summary.txt`, this step's merged view read again; nothing
    else changed). 15 of the 16 criteria pass; Counter-Strike is the one left
    (`../icd0105_rtcs/README.md`).*
  - **Counter-Strike:** the slow regime that follows a forced kill (`../../perf_1221/icd0105/README.md`,
    "Result"; retro-3dfx FINDINGS 2026-12-22 21:15).
    0.1.105 ran 130.1 and 130.5 fps before Serious Sam was force-killed, and 88.5 and 93.4 after it.
    0.1.104 ran only after it (92.5-101.0, climbing).
  - Both need runs in a boot with no forced kill before them: Counter-Strike first, then RtCW.
- **0.1.105 measured slower nowhere.** It was faster in Quake II (+0.30 %, every cell) and DOOM 3
  (+2.42 %, every cell), and level in Quake III (16 bpp +0.27 %, 32 bpp equal) and TSE (-0.17 %, inside
  the noise). The 16 bpp pictures differ where TEXROUND rounds (0 px with `RETROGL_TEXROUND=0`).

## Why: DOOM 3 lost its CD key, and every later run sat at its main menu

| time | what happened |
|---|---|
| 17:34 | the gate's first DOOM 3 run (`round_doom3_105a/d3_warm`) played the timedemo: **12.5 fps** |
| 17:38:57 | it was still running 10 s after the bench's WM_CLOSE and was **force-killed** |
| 17:39 to 19:44 | five runs (`d3_r1`, `d3_c1`, then `doom3_104`'s three): each opened the board, made its GL context current, initialised the game, printed `--- Common Initialization Complete ---`, and then **printed nothing more** for 30 minutes (`no-fps-line`) |
| 19:40 | `C:\Games\Doom3\base\doomkey` on the box: an **empty key line** (131 bytes); the library's copy has an 18-character one (`d3key.py`'s shape report; the key itself is never printed) |
| 19:44 | the hung run ended (PROCKILL), the library's `doomkey` put back with FILECOPY from the share (byte for byte, read back), and the file made **read-only** for the rest of the queue |
| 19:49 | `round_doom3_105b/d3_warm`: **12.5 fps** again. DOOM 3 printed `Couldn't write ../base/doomkey.` twice, once after its start-up commands and once after `guid set to ...` at the end of the demo |

- **Why a lost key hangs the bench.** A retail DOOM 3 1.3 adds no start-up command without a valid CD
  key, so `+gfxInfo +timedemo demo1 usecache` never runs. No `GL_VENDOR` line follows the warnings block,
  and the game waits at the menu, which prints nothing. The bench, waiting for an fps line, sees a game
  that is up and silent until its `--max-run` (30 minutes) expires.
- **The driver was not involved.** Every hung run's kernel ring shows a complete Glide open (a mode set,
  `SLI_AA_REQUEST` result 0, a gamma load; `../../perf_1221/icd0105/hang_diag/`). The `GET_SLAVE_REGS`
  failures in the failure dumps are the bench's fxscan, refused while the stuck game held the board.
- **How the key got emptied is not proven.**
  - DOOM 3 writes `DoomConfig.cfg` and `doomkey` together whenever an archived cvar changes: at start-up
    after the `+set`s, and at the end of a demo when it sets a new `com_guid`.
  - This box force-kills most DOOM 3 runs (the bench allows 10 s after WM_CLOSE). The run at 17:34 was
    one of them.
  - The first run after the repair had to make a new GUID, so `DoomConfig.cfg` had lost its `com_guid`
    as well.
  - A kill inside that write is the likely cause.
- **What it cost.** The gate's DOOM 3 criteria (speed d3, doom3 pairs, and the cells and ICD log of those
  rounds) have no 0.1.104 arm and only one 0.1.105 pair.

## What this step runs

The gate's own cells files (`cells_doom3_*.json`, checked byte for byte against the gate's), DLLs,
Glide 094i beside DOOM3.exe, and helpers, r o r by round as in the gate:

| round | cells | ICD |
|---|---|---|
| `doom3_105a` | d3_warm d3_r1 d3_c1 | 0.1.105 (a73eb2b5); this step's ONE clean cfg 5 boot (safe-reboot through v56k_aa_round.py) |
| `doom3_104` | d3_warm d3_o1 d3_o2 | 0.1.104 (c8a1f86d), same boot |
| `doom3_105b` | d3_warm d3_c2 d3_r2 d3_proof | 0.1.105, same boot; d3_proof is the untimed profiler run (60 s exit allowance) |

c = RETROGL_COMPACT2=0. Thirteen DOOM 3 runs; about 70 minutes with the boot.

- **The key guard.** `d3key.py guard --readonly` runs before each round. The file must hold the
  library copy's bytes AND be read-only, because the attribute is what stops a forced kill from emptying
  it again. If either is wrong, the guard puts the copy back and sets the attribute (cleared for the copy,
  set again in a `finally`), then reads both back. If that fails, the round does not run.
  - `d3key.py check` runs after each round.
  - An unreadable file is never taken for an absent one: `DOWNLOAD` refuses for many reasons, so "absent"
    needs `DIRLIST` not to list the file.
  - A library copy without a plausible key line is never copied.
  - All of it goes to `d3key.txt`, which never holds the key.
- **The put-back.**
  - A DOOM3.exe still running is asked to close (WM_CLOSE) and waited for, never forced. Only then are
    the Glide and the ICD put back (`box_state.py`, `local_glides.py`).
  - It ends with the same key guard, so the steps after this one find the key right and read-only.
  - It also runs from the EXIT trap. The step's own deployhold is released by its holder name only.
  - All twelve catchable terminating signals are trapped, and quieted during the put-back (retro-3dfx
    FINDINGS 2026-12-22 15:45).
- **The verdict.** The gate's own `gatesum.py` runs on `merged/`: every output of the gate, with its three
  DOOM 3 rounds, their ICD logs and the put-back files replaced by this step's. "Box restored" then judges
  this step's put-back; the gate's own was judged in its `summary.txt`. The result goes to `summary.txt`
  here, under a header naming what was merged, and `merged/` (symlinks only) is removed.
- **Reviewed before arming.** A reviewer read the step without touching the box. It found no blockers and
  three important findings: the read-only attribute was relied on but never enforced, the end checked the
  key without putting it back, and the merged verdict judged the gate's put-back. All are fixed, with the
  nits (game close, exit-code messages, absent against unreadable, trusting the library copy).
  - `merge()` was run on a scratch copy, and gatesum.py wrote only there.
  - Still open, in the round runner, which is not edited while the queue runs: `v56k_aa_round.py`'s
    `GLIDE_APPS` lacks doom3.exe, so a `--no-reboot` preflight would not see a DOOM 3 left by the round
    before.

## Files

| file | what |
|---|---|
| `run_gate.sh` | the step (needs the gate finished: `../../perf_1221/icd0105/summary.txt`) |
| `d3key.py` | `check` / `guard [--readonly]` / `close` / `attrib` for DOOM 3's key file; tests `tests/python/test_d3key_redo.py` (14) |
| `cells_doom3_105a.json`, `cells_doom3_104.json`, `cells_doom3_105b.json` | copies of the gate's |
| outputs | `round_doom3_*`, `icdlog_doom3_*.log`, `prof/`, `d3key.txt`, `box_state_*.txt`, `local_glides_*.txt`, `glides_after.txt`, `gatesum.log`, `summary.txt` |

## After the queue

- **`doomkey` on `.124` stays read-only until the bench guards the key itself.** That is a v56k_bench.py
  change, made outside the running queue (branch `worktree-d3keyfix`, reviewed 2026-12-22):
  - it checks the key before and after every DOOM 3 run;
  - it ends a cell that sits at the menu early;
  - it gives DOOM 3 60 s to exit instead of 10.

  Once the queue runs with it, clear the attribute: `attrib -r C:\Games\Doom3\base\doomkey`. A
  read-only file would make a later GAMESYNC of a changed library copy fail on it, loudly.
- **`d3key.py` judges more strictly than DOOM 3 does.** It wants the library copy's bytes. DOOM 3 1.3 reads
  only the first 16 characters of the key line. When the file is writable, it writes those 16 back with
  its own comment text (130 bytes).
  - Here the file stayed read-only, so the two never differed (the engine printed `Couldn't write`).
  - On a writable file, every healthy run would look like a lost key to `d3key.py`, so do not reuse it
    there. The bench's guard compares the 16 characters the engine reads (the review of that branch
    found the difference).
