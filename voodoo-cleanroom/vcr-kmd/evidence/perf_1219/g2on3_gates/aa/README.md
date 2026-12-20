# Queue H7: g2on3 under plain multi-chip AA (2x, 4x, 8x) on the Voodoo 5 6000

**Clean-room lane, 2026-12-20, `.124`.** Our Glide 2 translator `g2on3` (system32 `glide2x.dll`,
`2902ff25`) over our h5 Glide (system32 `glide3x.dll`, the 094g C build `d2c099dc`) on our kernel
driver (vcrmp `a47e964c`, vcrdd `f8364ee6`). UT 436 on its native Glide renderer (GlideDrv), 1024x768x16,
four chips. **Result: all three AA levels run without a wedge, at 59.0-59.2 fps (2x), 43.0 fps (4x) and
24.4-24.5 fps (8x). The engine's own screenshot under live AA came back as a correct frame at every level.**

## How it ran

`run_h7.sh` drives `scripts/benchmarks/v56k_aa_round.py`, one AA setting per clean `safe-reboot.py`
boot: 2x is cfg 6, 4x cfg 7 and 8x cfg 8. The round arms `Diag\SliAA` and reads it back, runs the
cells in `cells_h7.json`, then disarms it and sets Glide back to cfg 5 in a `finally`. Each round
had four cells, all `ut99:glide` 1024x768x16 with UTbench.dem:

- a warm-up;
- two timed cells;
- a shot cell (`--engine-shot`, below).

Every cell's log names our DLL: `Found Glide: 2.60.00.0415 g2on3 0.1 (glide3 3.10.00.40404)`.

**Box state after:** `SliAA` 0, `SliAALive` 0, Glide cfg 5 in both keys (`diag after` in
`round_cfg8.log`). The rounds took `.124` for 04:00-04:39 with the autodeploy hold held and released
each time.

## Results (UTbench.dem average fps; min and max from the demo's own summary)

| AA | cfg | warm-up | timed | timed, repeat | shot cell | min / max (timed) | 2026-09-30 |
|---|---|---|---|---|---|---|---|
| none | 5 | - | 65.4 | 66.0 | - | - | (2026-12-17, `perf_1217/g2on3`) |
| 2x | 6 | 59.13 | 59.18 | 58.98 | 58.99 | 37.3-38.8 / 91.2-91.8 | not run |
| 4x | 7 | 43.00 | 43.03 | 43.00 | 42.93 | 30.7 / 65.2-65.5 | 43.0 / 43.0 |
| 8x | 8 | 24.37 | 24.42 | 24.47 | 24.42 | 16.9-17.1 / 33.6 | 25.0 |

- **The repeats agree to 0.2 fps** at every level.
- **The cost of AA** against the no-AA rows from 2026-12-17 (same stack, a different boot):
  2x -10 %, 4x -34 %, 8x -63 %. On four chips, 2x costs a tenth of the frame rate.
- **Against 2026-09-30** (`docs/v56k-benchmark-plan.md`, "AA works in FOUR games"): 4x is identical,
  and 8x is 0.6 fps (2.4 %) lower. That is not a like-for-like comparison: the September rows ran
  AmigaMerlin's `glide2x.dll` over the h5 Glide of that day on that day's kernel, and the 8x row was
  one run. A like-for-like AmigaMerlin arm needs its own AA rounds (one AA setting per boot), so it
  was not run here. At cfg 5 our translator is 2.5-3.1 % faster than AmigaMerlin's (2026-12-17).

**The values the README's AA chart draws.** These are one decimal: the first timed cell of each
round, and the no-AA cell from 2026-12-17 (the same g2on3, glide3x and kernel driver, another boot).

| cell | no AA | 2x | 4x | 8x |
|---|---|---|---|---|
| 1024x768x16 | 65.4 | 59.2 | 43.0 | 24.4 |

## The engine screenshot under live AA (`--engine-shot`)

`v56k_shots.py` has no UT route, and `vcrctl fbshot` refuses to read under multi-chip AA (its read
through memBase1 froze the board). So the fourth cell of each round asked UT itself for a picture.
`v56k_bench.py --engine-shot` binds F11 to `Shot` for that cell only and presses it 25 s into the
demo. The cell runs with `RETRO_GLIDE_AA_LFB_READ=1`: our h5 Glide allows a READ lock of the frame
buffer under AA only when that variable is set.

| AA | picture | what it shows |
|---|---|---|
| 2x | `round_cfg6/ut_aa_shot/ut99-glide_1024x768_16_cfg6-shot.png` | HUD, a "Multi Kill!" message, effects |
| 4x | `round_cfg7/ut_aa_shot/ut99-glide_1024x768_16_cfg7-shot.png` | a purple-lit courtyard, a bot, the HUD, `Avg 47.37` |
| 8x | `round_cfg8/ut_aa_shot/ut99-glide_1024x768_16_cfg8-shot.png` | lantern coronas, the flak cannon, "You killed Drimacus" |

All three are whole, correct 1024x768 frames. No wedge followed any read.

- **The shot does not perturb the number.** Each shot cell counts 2936 frames instead of 2937. UT's
  `TimeDemoCalc` (`Engine.u`, read from the staged tree) drops any frame longer than half a second
  from both the frame count and the time. The readback frame is very likely the one it dropped. The
  shot cell's fps is within 0.1 of the timed cells.
- **What the pictures do NOT prove: the AA itself.** Which buffer, or which sample, a READ lock returns
  under AA is not established, and the edges in these pictures cannot settle it. The pictures prove
  that the stack renders correctly under live AA and that the read is safe. The AA quality verdict is
  still the operator's eyes, as on 2026-09-30 ("looked right", "looked good").

## Files

- `run_h7.sh`, `cells_h7.json`: the runner and its cells.
- `round_cfg{6,7,8}.log`: each round's log (reboot, preflight, arm, cells, disarm).
- `round_cfg{6,7,8}/<cell>/`: the bench's `results.csv`, the game log, `versions.json` and `diag/`
  for each cell, plus the shot PNG.
- `run_h7.log`: the runner's summary.
