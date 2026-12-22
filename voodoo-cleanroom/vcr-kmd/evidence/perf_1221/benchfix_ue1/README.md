# Bench fix: a UE1 Glide cell proves which Glide 3 it ran on (clean-room lane, written 2026-12-22, offline review evidence)

The review record for the two `v56k_bench.py` commits that make the UE1 GlideDrv lanes honest:
- round 1: `f7c93309`, landed as `06f4d79f`;
- round 2 (after review): `62c54c54`, landed as `638f24dc`.

Both are on master since 2026-12-22. Nothing here touched a box. The first hardware run is
`../ue1gate/`.

## The fault it fixes

- UT 436, Unreal Gold and Deus Ex (GlideDrv) load system32's `glide2x.dll`, our g2on3 `2902ff25`.
- g2on3 loads its Glide 3 **by full path**, in this order (`glide2x/g2on3/g2on3.c` `g3_open`):
  1. `FX_G2ON3_GLIDE3`;
  2. beside itself, in system32;
  3. the system directory.
- It never looks in the game's folder. So every `+ours` row before this fix ran system32's Glide, while
  the bench named the staged copy. See `../glide094i/README.md` "Correction".

## What the bench does now

- **On `+ours`**, `FX_G2ON3_GLIDE3` points at the staged file.
- **Every GlideDrv cell** sets a per-cell `FX_G2ON3_LOG`. A cell's own `--env` wins, and a blank value
  unsets the name.
- **After the run**, the bench reads the log back. The cell fails unless the log shows:
  - g2on3 ran **over** the expected Glide 3 (path, then md5 of that file);
  - **and** it opened a window: `grSstWinOpen` returned a non-zero ctx. Loaded is not drawing.
- **The verdict is recorded** in `versions.json`: `g2on3` with `over`, `opens`, `ctx`, `refused` and
  `per_call`.
- **A cell's own value is refused** before the box is touched unless it names one file by an absolute
  `X:\` path. The names are matched case-insensitively, as cmd matches them.
- **The log's delete never empties a folder.** It runs `if exist "<log>\*" (...) else del`.

## Files

| file | what it shows |
|---|---|
| `mutation3_results.txt` | round 2: 92 of 92 mutants killed. 38 are round 1's, 8 cover moved code, 37 (N01-N37) this round's fixes, 5 (P01-P05) the `versions.json` pointer, and 4 (R01-R04) the reviewer's survivors |
| `mutation2b_f7c_results.txt` | R01-R04 against round 1's tests (`f7c93309`): 0 of 4 killed, which is why round 2 added tests |
| `mutation2_results.txt`, `mutation2b_results.txt` | round 1's own mutation runs |
| `mutate3.py` | the mutation driver (scratch paths, kept as a record) |
| `check_cells.py` + `check_cells_result_r2b.txt` | every queued `cells*.json` under perf_1219..perf_1222 (103 files, 1071 cells, 38 naming `FX_G2ON3_*`) put through `main()` on the old and the new bench: they disagree on 0, and neither refuses any |
| `check_bats.py` + `check_bats_result_r2b.txt` | the same cells' launch batches: rounds 1 and 2 are byte-identical; the old bench and round 2 differ on 73 cells, all UE1 GlideDrv (`ut99:glide` 26, `unrealgold:glide` 12, `deusex:glide` 10, and `+ours` 15/5/5), with 0 exceptions |
| `compare_lanes.py` + `compare_lanes_r2b.txt` | all 141 lanes: 129 identical, and the 12 that differ are exactly the UE1 GlideDrv lanes |
| `after_r2b.txt` | the wide bench test set after round 2: 1186 tests, 0 failures, 45 skipped |
| `merged_wide.txt` | the merged tree (q2once `bc0915fa` + both commits, from `git archive`). Its 19 failures are the same 19 a plain `bc0915fa` extraction gives: `test_h5_glide_094g`/`asm_ab` need a work tree |

The junit XML files (2.3 MB each) and the bench copies the mutation runs used were not kept.

## First hardware proof (`../ue1gate/`, 2026-12-22 14:27)

From `../ue1gate/round/ut_b1/versions.json`, for the first 094i cell under a UE1 title:

    g2on3 0.1 over C:\Games\UnrealTournament436\System\glide3x.dll
    grSstWinOpen(hwnd 001100ce, res 12, ref 7, cf 1, org 0, 3+1) -> ctx 630b7574

- md5 `877684c2b8fd` = 094i. `per_call` 0, so the log adds no per-frame writes under UT.
- The ctx `630b7574` lies inside 094i's image: ImageBase 0x63040000, SizeOfImage 0x1e7000.
- The A arm's `6e4b3574` lies inside 094g's image, loaded at 0x6e440000.
