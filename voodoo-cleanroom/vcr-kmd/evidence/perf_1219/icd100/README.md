# ICD candidate `RETROGL_TEXREVAL` on `.124` (2026-12-19, clean-room lane): REJECTED

**Result:** no measurable gain anywhere, so it is not released. The validations it skips are almost
never skippable in DOOM 3's stream.

## What was tested

- **The change:** ICD queue item B4. Mesa raises `_NEW_TEXTURE` for a `glTexGen` plane change and for
  `glActiveTexture`. `fxRunPipeline` then reruns three validations:
  - the hardware check, `fxCheckIsInHardware`;
  - the render state, `fxDDChooseRenderState`;
  - the vertex state, `fxChooseVertexState`.
  With `RETROGL_TEXREVAL=1` they are skipped when nothing they read changed (`fxtexreval.h`).
- **Fork:** branch `retro3dfx-texgen`, `c4bbd9e` (the change) and `db9b3d2` (the hold update moved
  above the skip block's counter chain, for the drop-reason guard; same behaviour). Fork master is
  unchanged: `7018a68`, ICD 0.1.99.
- **DLL:** `opengl32_retail_v0.1.100t.dll`, md5 `49bc99d38ce89da4193311ef5033a6b5`, stamped
  `[voodoo-cleanroom 0.1.100-texreval2]`. It is a test build: `.buildnum` stays 99 and the next
  release is still 0.1.100.
- **Run:** `run_icd100.sh`. Cells are in `cells_100.json`. One clean boot, cfg 5 (four chips, no AA),
  32 bpp, vsync off. Every arm states `RETROGL_TEXREVAL` (0 = 0.1.99's validations).

## Round A: one boot, A-B-A-B

| cell | `RETROGL_TEXREVAL=0` | `RETROGL_TEXREVAL=1` |
|---|---|---|
| DOOM 3 640x480x32, bump (warm-up 11.7) | 11.8 / 11.8 | 11.8 / 11.8 |
| DOOM 3 1024x768x32, bump | 9.5 | 9.5 |
| Quake III 1024x768x32, compressed textures (warm-up 131.2) | 132.8 / 132.6 | 132.6 / 132.6 |
| Quake II 1024x768x32 (warm-up 165.9) | 167.2 / 167.3 | 167.0 / 167.5 |

The keep rule was DOOM 3 640x480 bump at least 1.5 % faster. It is 0.0 %.

## Why there is nothing to gain

From the ICD's own counters, in the `texreval totals:` line of `shots/tr0_retrogl.log` and
`shots/tr1_retrogl.log` (DOOM 3 demo1, 2,148 frames):

| | `=0` | `=1` |
|---|---|---|
| texture-state updates | 3,023,611 | 3,042,239 |
| "clean" updates (planes, the active unit, or nothing the validations read) | 6,815 | 6,815 |
| hardware checks run / skipped | 3,294,811 / 0 | 3,305,792 / 6,749 |
| render-state choices run / skipped | 3,294,811 / 0 | 3,305,792 / 6,749 |
| vertex-state choices run / skipped | 3,004,006 / 0 | 3,015,028 / 6,749 |

- The switch skips 0.2 % of the validations, about 3 per frame.
- The queue item expected about 4,872 skippable revalidations per frame.
- The updates DOOM 3 makes nearly always change something the validations read.

## Pictures

- **Quake III 1024x768x32:** identical (`shots_q_0/`, `shots_q_1/`).
- **Quake II 1024x768x32:** 46 pixels differ, all in one 24x14 box. It holds one animated model in a
  slightly different pose, so this is capture timing.
- **DOOM 3, frames 300 / 900 / 1500** (`shots/`):
  - 58,491 / 18,571 / 118,104 of 307,200 pixels differ;
  - the differences are low (median 8 levels, maximum 103) and sit on one light's area and a
    monster.
  - DOOM 3 captures on this box drift between two runs of one build (`../../perf_1217/d3ref/`
    section 2, "facesky's run-to-run drift"). No second capture of one arm was taken, because the
    speed gate had already failed. **So it is not established whether the switch changes any
    pixel.** That matters only if the change is ever revived.

## Round B: 0.1.99 in the same boot

The first attempt was refused before it started: its cells file had no `*_warm` cell, and
`v56k_aa_round.py` requires one before each title's first cell (`round_099ref_refused.log`). Because
of that, the box kept the test build as its ICD until the re-run. The re-run (`round_099ref.log`)
measures 0.1.99 `b28e5e02` and leaves it as the box's system ICD and the games' `retrogl.dll`.

| cell | 0.1.99 |
|---|---|
| DOOM 3 640x480x32, bump (warm-up 12.1) | 12.0 |
| Quake III 1024x768x32, compressed textures (warm-up 133.5) | 134.0 |
| Quake II 1024x768x32 (warm-up 169.1) | 173.2 |

- These are the reference numbers for the next ICD candidate on this box. They are not a second
  A-B: round A already compared the two arms within one boot, and between these rounds the box ran
  the DOOM 3 captures.
- **The second attempt is not evidence** (`round_099ref_doom3left.log` and its folder). Its DOOM 3
  cell hit a `TimeoutError` while the bench downloaded the game's log, and the bench left
  `doom3.exe` running. The other four cells ran beside it: Quake III 123.4 / 125.0 and Quake II
  165.4 / 167.9 fps, against 133.5 / 134.0 and 169.1 / 173.2 here.
  The bench was fixed before the third attempt (`scripts/benchmarks/v56k_bench.py`, 2026-12-19):
  - a log poll that times out is counted and retried, and the cell's note says how many failed;
  - a cell that errors closes its game (WM_CLOSE first, as every cell ends) and the log says
    whether that worked.
  The tests are `test_a_failed_log_poll_does_not_end_the_run` and
  `test_a_cell_that_errors_closes_its_game` in `tests/python/test_v56k_bench.py`.
- After the third attempt the box was read back: no game running, the system ICD
  `C:\WINDOWS\system32\retroicd.dll` md5 `b28e5e02cb9803d48d20b3faa5ad1b3a` (0.1.99), and no
  game-local ICD beside DOOM 3.

## Files

- `run_icd100.sh`, `cells_100.json`, `cells_099ref.json`, `d3shots_100.py`: the run.
- `round_100/`, `round_100.log`: round A.
- `shots_q_0/`, `shots_q_1/` and their logs: Quake frames.
- `shots/`, `d3shots_tr0.log`, `d3shots_tr1.log`: DOOM 3 frames, each run's ICD log and console.
- `round_099ref*`: round B (`round_099ref.log` and `round_099ref/` are the run that counts).
- `opengl32_retail_v0.1.100t.dll`: the test build. The engine's own `.tga` screenshots are not
  committed; the `.png` beside each is the same frame.
- `tests/`: the candidate's tests. `test_icd_texreval.c` with `fxtexreval_pin.h` is a model of
  `fxRunPipeline` under 0.1.99 and under the switch. `test_icd_texreval_source.py` holds the source
  assertions. They are NOT in the suite: they need `fxtexreval.h`, which exists only on the fork
  branch.
