# ICD 0.1.105 gate: its DOOM 3 speed step again (`.124`, clean-room lane, 2026-12-22)

A queue step (`../../perf_1221/QUEUE.txt`) that runs the three DOOM 3 rounds of the ICD 0.1.105 release
gate (`../../perf_1221/icd0105`) again, in a clean boot of its own, and judges the whole gate with them.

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

`doomkey` on `.124` stays read-only until the bench guards the key itself. That is a v56k_bench.py change,
made outside the running queue: it checks the key before and after every DOOM 3 run, and ends a cell that
sits at the menu early. Then clear the attribute: `attrib -r C:\Games\Doom3\base\doomkey`. A read-only
file would make a later GAMESYNC of a changed library copy fail on it, loudly.
