# ICD 0.1.106 PGO on `.124`, out of sample: RUN 2026-12-28 15:35-16:59, VALID

Clean-room lane. This step asks whether the in-sample step's PGO+LTO build (`../icd0106pgo`,
`0.1.106-pgo124h`) is still faster than plain 0.1.106 on cells its training never ran. It has the same
two arms, the same A B A rounds and the same confirm rule as the in-sample step. Its cells are new, and
it adds a Quake II frame comparison.

It was built and dry-run on the host on 2026-12-24. **DOOM 3 was dropped by the user on 2026-12-28,
before the run** (see "Dropped by the user"), leaving six cells and six rounds; the dry run was redone
(`dryrun.txt`, `DRY RUN OK`). It then ran once on `.124`, 2026-12-28 15:35:21-16:58:59
(`run_step_1228_153520.log`), and `oossum.py` read it **RESULT: VALID** with no problems and no answer
notes (`oossum.txt`).

## Result (2026-12-28)

B is faster than A in **all six** out-of-sample cells, and B and A draw the same frames wherever a frame
is compared. Under the confirm rule written before the run (below, unchanged), **three of the six are
CONFIRMED** and three are faster but not confirmed. None is within A's spread, and none is slower.

| cell (axis) | A mean (runs) | B mean (runs) | B - A | x A's spread | every B above every A | verdict | frame |
|---|---|---|---|---|---|---|---|
| Quake II demo2.dm2 1024x768x32 (demo) | 175.600 (4) | 178.400 (4) | +1.59 % | 14.00x | yes | **CONFIRMED faster** | not compared |
| Quake II demo1.dm2 1024x768x16 (mode) | 173.600 (4) | 175.225 (4) | +0.94 % | 8.13x | yes | **CONFIRMED faster** | same |
| Quake III four 640x480x32 (mode) | 149.525 (4) | 156.000 (4) | +4.33 % | 3.60x | yes | faster, not confirmed | same |
| RtCW wolfbench 640x480x16 (mode) | 107.875 (4) | 111.450 (4) | +3.31 % | 1.79x | no (b1 108.6 <= a4 108.7) | faster, not confirmed | same |
| Serious Sam TSE demo0002 1024x768x32 (demo) | 97.596 (2) | 104.193 (2) | +6.76 % | 2.12x | yes | faster, not confirmed | not compared |
| Serious Sam TFE demoMP0001 1024x768x16 (title) | 80.607 (2) | 84.653 (2) | +5.02 % | 59.12x | yes | **CONFIRMED faster** | not compared |
| DOOM 3 demo1 1024x768x32 (mode) | - | - | - | - | - | dropped by the user before the run | - |

- The confirmed cells include one of each axis that tests generalisation most: a **new demo** (Quake II
  demo2) and a **new title** (TFE, a game the training never ran). That is the evidence the step was
  built to get: the profile is not only fitting the code paths of its own cells.
- The three unconfirmed cells are not confirmed because A's own spread is wide there (Quake III 1.8 fps,
  RtCW 2.0, TSE 3.1 against 0.2 or less in the others), not because B is close to A. Quake III and TSE
  have every B run above every A run; RtCW has one B run (b1, 108.6) just under one A run (a4, 108.7).
- **Pictures.** Quake III 640x480x32, RtCW 640x480x16 and Quake II 1024x768x16: B against both A frames
  0 px, B-specific 0 px -> SAME FRAME; each control (`FX_LOD_BIAS=1`) shows a difference (93,613 px in
  Quake III, 12,321 counted px in Quake II), so the comparisons can see a change. There are no TSE, TFE
  or Quake II demo2 frames in this step (see "Frames").
- **The base.** All 58 cells ran on one kernel pair, the census pair (`vcrdd.dll` `f0ab04f8`,
  `vcrmp.sys` `acded001`), read the same before, after and in every cell's `versions.json`. Every cell
  loaded the ICD its arm names (part 1: 58 of 58 right). Glide was 094g `d2c099dc` throughout.
- **A note the step printed, not a problem:** `v56k_bench.py`'s md5 (`65e19b93`) is not the one
  `../icd0106/checks/benchfeat.py` records from its gate's dry run (`54c0b054`): the bench changed on
  `master` since (among others, `61d8bb3c` added this step's two bench titles and `454f658f` gave
  Serious Sam `--cvar`). `benchfeat.py` checked the features this step needs and passed them. Both arms of this step ran on the same bench.
- **The put-back.** The step ended with ICD 0.1.100 `aa5b20e2` as the system ICD and beside Quake II and
  Quake III (read back by md5), no glide3x beside any game, the hold released, and the box idle.
- **What this decides.** Under the rule, B's gain holds out of sample: confirmed in three cells of
  three kinds, faster in the other three, slower nowhere, the same frames. Whether 0.1.106 PGO+LTO
  becomes `.124`'s shipping ICD is the user's call (remaining-work item 15). Nothing was deployed
  beyond the step's own arms, and the box is back on 0.1.100.

## Dropped by the user (2026-12-28, before the run)

On 2026-12-28 the user said that DOOM 3 and Counter-Strike: Source are abandoned on the V5 6000. So
this step does not run its DOOM 3 cell. This was decided before the step ever ran on `.124`; the
decision rule below is unchanged.

- **What was dropped:** the cell `d3_1024` (DOOM 3 demo1 1024x768x32, a mode cell) and its three
  rounds `d3_a1`, `d3_b` and `d3_a2` (7 cells, 7 pieces, about 40 min). `cells_d3_*.json` and
  `pieces_d3_*.txt` are deleted. `checks/mkcells_oos.py` keeps the row in `DROPPED`, outside `ROWS`
  and `ORDER`, and `--check` refuses a `cells_`/`pieces_` file of a round that is not in `ORDER`.
  `oos_plan.txt` names the row as dropped.
- **What did not change:** the arms, the other six cells, their rounds and pieces, the frames, the
  confirm rule, the guards and the put-back. The DOOM 3 machinery (the guid redaction, `oosbox.py key`,
  `image_of`'s `doom3.exe`) stays in `run_step.sh`. With no DOOM 3 piece it never fires, and it is
  still tested.
- **How the summary treats it:** `oossum.py` gives verdicts for the six remaining cells. It prints
  DOOM 3 in part 8 as `DROPPED by the user on 2026-12-28, before the run (...): not run, no verdict -
  not a failure`. Its absence is never a problem and never an answer note.
- **What the synthetic sets lost:** `checks/mksyn_oos.py`'s three DOOM 3 faults (another exe, an
  unredacted guid line, a key not put back) and its DOOM 3 floor case. The faults set now expects 8
  problems and 2 notes; the answers set still expects 5 notes. The dry run checks the dropped line in
  both the good and the answers set.

## The question

The in-sample step trained B on `../icd0106pgo/cells_train.json`, then timed B against A on the same
titles, demos and modes. B was CONFIRMED faster in Quake III 1024x768x16 (+4.17 %, 7.22x A's spread),
Serious Sam TSE (+4.15 %, 20.03x) and DOOM 3 640x480 (+9.28 %, 78.40x). It was faster but not
confirmed in Quake II 1024x768x32 (+1.00 %, 4.31x) and Quake III 1024x768x32 (+0.43 %, 5.25x), within
the spread in RtCW (+2.24 %), and got no verdict in Counter-Strike. Those gains are in-sample: a
profile can fit the code paths of the cells it was trained on. This step runs B where the training
never went.

## The arms

The in-sample step's two DLLs, unchanged. Neither is committed (`.gitignore`); `MD5SUMS` lists both.

| arm | file | md5 | tag in the DLL |
|---|---|---|---|
| A | `opengl32_retail_v0.1.106-plain_8b5f1da7.dll` | `8b5f1da7c7a72098219d5c37441ffd48` | `[voodoo-cleanroom 0.1.106]` |
| B | `opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll` | `5599d4d24d7e7fbc561f6a105bb03372` | `[voodoo-cleanroom 0.1.106-pgo124h]` |

`run_step.sh` checks each DLL's full md5 and tag before anything else runs. When a DLL is missing from
this folder, the step copies it in from the in-sample archive (`$PGO_OOS_ARCHIVE`, default
`~/.retro-fleet/v5-builds/q2once-1223-full`). It copies only a file that the archive's `MD5SUMS` names
at the in-sample path, `voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/<name>`, with the md5
above. The copy goes to `<name>.part` first and is then renamed. At the end the step puts back ICD
0.1.100 (`../../perf_1219/icd0100/opengl32_retail_v0.1.100.dll`, `aa5b20e2`, tracked in git).

## The cells

Six cells (a seventh, DOOM 3, was dropped by the user on 2026-12-28). Each one differs from every training cell in its demo, its mode or its title.
`checks/mkcells_oos.py --check` derives what each cell plays from `v56k_bench.py`'s own title classes:
the config or launch line each class sends. It refuses a cell that a training cell played.
`oos_plan.txt` names each cell's demo and where that demo is in the library.

| key | bench title | mode | axis | the nearest training cell | the demo, in the library |
|---|---|---|---|---|---|
| `q2d2` | `quake2d2:retrogl` | 1024x768x32 | demo | `tq2_32_warm`: demo1.dm2 1024x768x32 | `Games-Library\Quake2Complete\baseq2\pak0.pak`: `demos/demo2.dm2`, 140,969 B (protocol 26, map `waste2`) |
| `q2_16` | `quake2:retrogl` | 1024x768x16 | mode | `tq2_32_warm`: demo1.dm2 at 32 bpp | the same pak: `demos/demo1.dm2`, 132,293 B (map `base2`) |
| `q3_640` | `quake3:retrogl` | 640x480x32 | mode | `tq3_32_warm`, `tq3_16_warm`: four at 1024x768 | `Games-Library\Quake3-TeamArena\baseq3\pak6.pk3` `demos/four.dm_66` and `pak8.pk3` `demos/four.dm_68`, 152,158 B each, the same bytes (md5 `889b2e3e`) |
| `rt_640` | `rtcw:retrogl` | 640x480x16 | mode | `trt16_warm`: wolfbench at 1024x768x16 | `scripts/benchmarks/demos/wolfbench.dm_60`, 27,146 B (the bench's own demo) |
| `tsed2` | `serioussam2_d2:opengl-speed` | 1024x768x32 | demo | `ttse_warm`: auto-demo0001 | `Games-Library\SeriousSamSecondEncounter\Demos\auto-demo0002.dem`, 2,592,877 B |
| `tfe` | `serioussam_mp1:opengl-quality` | 1024x768x16 | title | none: no training cell plays The First Encounter | `Games-Library\SeriousSamFirstEncounter\Demos\auto-demoMP0001.dem`, 1,645,431 B |
| ~~`d3_1024`~~ | `doom3:retrogl` | 1024x768x32 | mode | `td3_warm`: demo1 at 640x480x32 | **dropped by the user, 2026-12-28** (was `pak000.pk4`: `demos/demo1.demo`) |

**A MODE cell says less than a DEMO or TITLE cell.** It runs the training's own demo at another size or
depth. That is mostly the same code; 16 bpp does take other pixel paths in the ICD than 32. A gain on a
new demo or a new game is the stronger evidence that the profile generalises. `oossum.py` prints each
cell's axis beside its answer.

`tsed2` has **never been played by the bench on `.124`**. If it fails, the step stops in `ss_a1`
(any failed piece ends the step).

### Two bench titles added for this step (`scripts/benchmarks/v56k_bench.py`)

- **`quake2d2`** is the clean-room Quake II class (`retrogl` or `allours` only) with
  `demomap demo2.dm2`. Its title id is `quake2d2:<api>`, so its rows and files are never filed as
  demo1's. `Quake2.verify_mode` gained a map check: when a class sets `demo_map`, the log must name
  that map in its last `Map: <name>` line (`waste2` for demo2.dm2). A demo name the box does not have
  therefore cannot pass as demo1. `quake2` itself is unchanged (`demo_map = None`).
- **`serioussam2_d2`** is TSE with `demo="auto-demo0002"`. That is the named-demo route
  `serioussam_mp1` has used since 2026-12-15: the demo is copied to `Demos\auto-0000v56k.dem` in
  `prepare` so it plays first, and is deleted again in `cleanup`.
- **A leftover copy is now refused.** A bench that is cancelled (SIGINT), or killed at the cell
  timeout, never reaches `cleanup`, so `auto-0000v56k.dem` stays in `Demos`. The title's next
  default-demo run would then time that demo instead of its own. `SeriousSam.verify_mode` now refuses a
  default-demo run whose attract loop played `auto-0000v56k.dem` first. `put_back` also removes the
  copy (`oosbox.py ssdemo`).

## Dropped, and why

Every in-sample title was searched for a demo, mode or title the training never ran. The library was
read through `/mnt/retro-share`, case-insensitively, on 2026-12-24. These were left out:

- **Counter-Strike.** Its only bench demo is `scripts/benchmarks/demos/cs16_bench.dem` (632,641 B, map
  `de_dust`), and the training played it. `CounterStrike16` and `HalfLife1` in the library hold no
  `.dem` at all. A new CS cell could only change the mode, and the in-sample step got no CS verdict
  even on the training's own mode: one of its three CS rounds was not warm when it was timed
  (`../icd0106pgo/README.md`, "The answer note"). Those rounds needed 4 to 9 warm-ups of about 41 s
  each.
- **GLQuake.** It would be a title cell: no training cell plays it. The bench reads GLQuake's fps from
  the `-condebug` log, and `-condebug` crashes GLQuake on our ICD
  (`docs/v56k-benchmark-plan.md`, the GLQuake row). The ICD's extension string overruns the 1 KB
  static buffer of `Con_DebugLog`. 0.1.106's string is still 1,364 bytes in the in-sample step's
  Quake II log. No GLQuake row from `.124` is in the tree. The two GLQuake result sets there,
  `voodoo-cleanroom/voodoo2/results/glh148_1221` and `glq148_1221`, are the Voodoo 2 lane's: Win98
  and 3dfx's MiniGL.
- **A second Quake III demo.** The retail 1.32c `quake3.exe` plays demo protocols 66, 67 and 68 only:
  its `demo_protocols` table is at file offset `0xce7d0`, and it prints "Protocol %d not supported for
  demos" for any other. The only stock demo in those protocols is `four`: `pak6.pk3`'s `four.dm_66` and
  `pak8.pk3`'s `four.dm_68` are the same bytes. The other stock demos use older protocols:
  `demo001.dm3` and `demo002.dm3` (`pak0.pk3`), `demo000.dm_48` and `demo001.dm_48` (`pak4.pk3`),
  `demo127.dm_48` (`pak5.pk3`), and `mpdemo1.dm3`, `MPDEMO1.dm_48` and `MPDEMO2.dm_48`
  (`missionpack\pak0.pk3`). The 161 `.dm_68` files in `defrag\demos` name 60 custom maps, and none of
  those maps is in the tree, which holds 64 maps. Their file names also contain `(`, `)`, `[` and `]`.
  So the Quake III cell changes the mode.
- **A second RtCW demo.** None of the tree's 22 `.pk3` files holds a demo, and there is no loose
  `.dm_*`, `.dem` or `.demo` file. The bench's own `wolfbench.dm_60` is the only one, so the RtCW cell
  changes the mode.
- **A second DOOM 3 demo.** `pak000.pk4` holds `demos/demo1.demo` and two `demoShot` demos,
  `shot_demo001.demo` (217,746 B, map `game/mars_city1`) and `shot_demo002.demo` (297,181 B, map
  `game/caverns1`). Counted in each file, the frame ends (a render message followed by an end-of-frame
  message): `demo1` has 2,148, the frame count the bench's timedemo reports. Each shot demo has one: a
  single frame, which cannot be timed. So the DOOM 3 cell changes the mode.
- **More Serious Sam demos.** Each Encounter ships five (`auto-demo0001` to `0003`, `auto-demoMP0001`
  and `auto-demoMP0002`). One demo per Encounter keeps the Serious Sam rounds at about 49 min. Each
  further demo adds 7 cells, warm-ups included: about 25 min at TSE's 218 s a cell.
- **TSE, TFE and DOOM 3 frames.** See "Frames".

## Rounds

A B A, in the in-sample step's order. The arm is the ICD that every cell of a round stages or finds.

| rounds | arm | cells |
|---|---|---|
| `main_a1`, `main_b`, `main_a2` | A, B, A | Quake II (both cells), Quake III, RtCW. Runs a1 a2, then b1-b4, then a3 a4 (the in-sample's 2-4-2) |
| `ss_a1`, `ss_b`, `ss_a2` | A, B, A | TSE and TFE. Runs a1, then b1 b2, then a2 (`d3_a1`, `d3_b`, `d3_a2` dropped 2026-12-28) |

- Every title in every round starts with a warm-up (`*_warm`), which is never counted.
  `v56k_aa_round.py` refuses a cell list whose first cell for a title is not `*_warm`.
- **One piece is one cell**, in every round: 58 pieces in all (65 before DOOM 3 was dropped). A piece is one `v56k_aa_round.py`
  invocation (`pieces_<round>.txt`, one line a cell). It runs with `--only <cell>` against the round's
  whole cells file and with `--stop-on-cell-failure --no-shots --cell-timeout 2400`.
  `v56k_aa_round.py`'s `load_cells` checks the warm-up rule on the whole file before `--only` filters
  it, so the rule still holds.
- So a `boxbusy.py` look comes before every cell (see "What protects the box"). A person who sits down
  at `.124` during the step meets at most the rest of the one cell that is running.
- Each piece starts **one game image**, because `put_back` must know which game the step may have left
  running (`games_gone.py --mine`).
- The ICD log (`C:\retrogl.log`) is cleared before every piece and fetched after it, as
  `icdlog_<round>_<piece>.log`.
- **One clean cfg 5 boot** (4 chips, no AA). The first piece safe-reboots through `v56k_aa_round.py`
  (activation check plus PXE hold); every later invocation is `--no-reboot`.

How each title gets its ICD:

- Quake II and Quake III: the bench stages the arm as the game-local `retrogl.dll`.
- RtCW: the bench stages the arm as the system ICD and reads it back.
- Serious Sam stages nothing. Before each `ss_` round the step runs `games_gone.py`, one `boxbusy.py`
  look and then `restore_icd.py --icd <arm> --want <md5>`, which makes the arm the system ICD and
  reads it back.

`ALLOW` is empty. B's version is suffixed, so the bench's downgrade guard never compares it.
`checks/icdpick_oos.py --list` replays every stage's ICD choice and downgrade guard and says so.

## Frames

`oossum.py` uses the in-sample `pgosum.py` method for frozen frames. It loads that file as a module
and runs its functions:

- **Quake III 640x480x32 and RtCW 640x480x16** (`trishot.py` through `xshot.py`): `q3a640` (A),
  `q3b640` (B), `q3a640r` (A); `rta640`, `rtb640`, `rta640r`, with texmode `GL_LINEAR_MIPMAP_NEAREST`.
  The `FX_LOD_BIAS=1` control is `q3a640L` (A) and `q3b640L` (B).
- **Quake II 1024x768x16**: one picture per label. `q2shot.py` runs `v56k_shots.py` unchanged; that
  picture is the last frame of the demo1.dm2 timedemo. `q2shot.py` adds one thing: it keeps the game's
  log, so `oossum.py` can read which build drew the picture. The labels are `q2a` (A), `q2b` (B),
  `q2ar` (A), and the control `q2aL` (A with `FX_LOD_BIAS=1`).
  - Two Quake II runs of one build do not give the same picture. Measured at this mode on three
    same-build pairs of the ubcolor gate (`perf_1220/ubcolor/gate/shots_q2_*`), they differed in 0 or
    30 pixels, by 1 level at most. At 1024x768x32, three runs of one build
    (`perf_1223/glide094m_shadow`) differed in 0 to 65 pixels. In every pair, no pixel differed by
    more than 8 levels.
  - So a Quake II pixel counts only when a channel differs by more than 8 levels (`Q2_STRONG`). The
    in-sample B-specific rule then runs on those counted pixels.
  - The exact counts are printed but never judged. The control must show B-specific pixels; otherwise
    the Quake II frame verdict is none.
- `framecmp.py` prints the earlier gates' comparison for continuity. `oossum.py` decides.
- These frames are taken before the colour table (CLUT). They can show which build drew a frame and
  how a frame changed. They cannot show a colour fault on the monitor.

**There are no TSE, TFE or DOOM 3 frames.** Serious Sam has no frame tool in this tree. The DOOM 3
frame tools do not fit as they are:

- `icdnv10s6a/d3shots_s6a.py` refuses any system ICD but S4's `26623b36`.
- `perf_1219/lsplit/d3shots_ls.py` and `perf_1219/icd100/d3shots_100.py` keep the game's
  `qconsole.log` with its `guid set to` line unredacted.
- The host route `icd0106pgo/d3wine.sh` copies `base\doomkey`.

Adapting one of them is a step of its own.

## Time: about 1 h 44 min (2 h 24 min before DOOM 3 was dropped)

Per cell, these are medians of earlier `.124` cells of the same title and mode. Each is the time
between consecutive `[i/n]` lines in earlier `v56k_aa_round.py` piece logs, December 2026, cfg 5:

| title and mode | earlier cells | median per cell |
|---|---|---|
| DOOM 3 demo1 1024x768x32 | 37 | 335 s |
| Quake II 1024x768x16 | 71 | 29 s |
| Quake II 1024x768x32 | 143 | 29 s |
| Quake III four 640x480x32 | 30 | 42 s |
| RtCW wolfbench 640x480x16 | 54 | 45 s |
| TSE 1024x768x32 | 122 | 218 s |
| TFE 1024x768x16 | 2 | 207 s and 188 s |

The demo2.dm2 cells are taken at demo1's 29 s and TSE's demo0002 at demo0001's 218 s. Neither has been
timed on `.124`, so both are guesses.

Every piece is one cell, so the step starts `v56k_aa_round.py` 58 times. In the in-sample step a
one-cell piece took 35-36 s from its start to the next piece's start. A cell inside a three-cell piece
took 35 s (Quake III 1024x768x32 and x16, 17:43:55-17:47:38 in `../icd0106pgo/run_step.log`).
Starting and ending one `v56k_aa_round.py`, with two agent reads between pieces, therefore cost about
1 s there. This step adds one `boxbusy.py` look and an ICD-log clear and fetch to every piece. Those
have not been timed on `.124`; the table takes about 5 s a piece in all.

| part | count | estimate |
|---|---|---|
| preflight: host checks and two `boxbusy.py` looks 60 s apart | | 1.5 min |
| the safe-reboot before the first piece | 1 | 6 min |
| main rounds: Quake II 22 cells x 29 s, Quake III 11 x 42 s, RtCW 11 x 45 s, and 44 pieces x ~5 s of look, log and start-up | 44 cells | 30 min |
| Serious Sam rounds: TSE 7 x 218 s, TFE 7 x ~190 s, 14 pieces x ~5 s and 3 system-ICD installs x ~10 s | 14 cells | 49 min |
| ~~DOOM 3 rounds: 7 x 335 s and 7 pieces x ~5 s~~ | dropped | ~~40 min~~ |
| trishot frames: 8 x ~65 s | 8 | 9 min |
| Quake II frames: 4 x ~60 s | 4 | 4 min |
| looks and probes between the frames | | 2 min |
| put-back, kernel read, summary | | 2 min |
| **total** | | **about 104 min** |

If a piece's look, log and start-up took the ~40 s an earlier draft of this table guessed, the 58 pieces
would add about 34 min, for about 2 h 18 min.

The hold is 300 min, refreshed before every piece, system-ICD install and picture. `hold_min` gives a
piece more when its cells' timeouts need it (cells x 40 min + 30, at most 720 min). A one-cell piece
needs 70 min, so every piece gets 300.

## What a gain must be before the step calls it confirmed

This is the in-sample step's rule, unchanged; `oossum.py` runs `pgosum.speed_verdict` itself. See
`../icd0106pgo/README.md`, "What a gain must be before the step calls it confirmed".

- A needs at least two runs, B at least one, and A must have a run on each side of B.
- The spread is A's range, with a floor.
- B is **slower** when the gap is larger than the spread in that direction.
- B is **CONFIRMED faster** when the gain is more than K x the spread
  (K = sqrt(1.5) / (sqrt(2) x tan(0.05 pi)) = 5.468, derived in `../icd0106pgo/checks/kconfirm.py`)
  **and** every B run is above every A run.
- B is **faster, not confirmed** when it is above the spread but not by that much. Inside the spread
  the answer is "within".
- Quake II also runs the pair rule (`pgosum.Q2_KEY`), on both Quake II cells.

PROBLEMS (`  !!! `) make the RESULT INVALID and the exit 1. ANSWER NOTES (`  >>> `) are part of the
answer and never void it: a slower B, no verdict, or a different frame.

`oossum.py` adds four checks the in-sample step did not have:

- **the kernel pair.** `kmd_state.py` reads `vcrdd.dll` and `vcrmp.sys` before and after the cells, and
  every cell's `versions.json` is read. A change during the step, or a cell without `versions.json`, is
  a problem: the A/B compares two ICDs on one kernel.
- **DOOM 3's exe.** Every DOOM 3 row must name one exe, either the library's 1.3.1 (`aeb70394`) or 1.3
  (`7cd77c22`).
- **the guid lines.** A DOOM 3 `guid set to` line left unredacted is a problem.
- **the answer per cell**, with its axis.

## Before it runs

**The box is not ready now.** The NV10 S6a step (`../icdnv10s6a`) ended with S4 (`26623b36`) as the
system ICD. Its `box_state_after.txt` reads `retroicd.dll: 26623b36 !!! want aa5b20e2`, and its hold
was kept as `NOT PUT BACK`. Its waiter, `putback_after_user.py`, was still running on 2026-12-24 at
01:45 (pid 171213, started 12-23 20:37). The waiter puts the box back once the person using it is done.

This step refuses to start:

- while `box_state.py` reads anything but glide3x `d2c099dc` and ICD `aa5b20e2`. It names the case
  where the ICD is still S4's.
- while another job's hold is on `.124`.
- while the waiter, the in-sample or S6a step, a CS:S job or any other `v56k_*.py` process for `.124`
  is running. The patterns are anchored, so none of them matches this step itself.
- until `boxbusy.py` has read the box idle twice in a row, 60 s apart, within 300 s.

### The guard on 2026-12-28, read before the run

The box has left the S6a state since this was written. A matrix agent had just finished with `.124`,
leaving ICD 0.1.100 `aa5b20e2`, glide3x 094g `d2c099dc`, the g2on3 glide2x `2902ff25`, the census
kernel pair (`vcrdd.dll` `f0ab04f8`, `vcrmp.sys` `acded001`), cfg 5, AA disarmed and no hold. Read
on the host at 15:20 on 2026-12-28:

- **What the guard tests.** `box_state.py` checks system32's `glide3x.dll` against `d2c099dc` and the
  system `retroicd.dll` and each game-local `retrogl.dll` (Quake II, Quake III) against `aa5b20e2`,
  and that no `glide3x.dll` sits beside DOOM 3, Quake II or Quake III. The S6a case (`26623b36`) is
  only the wording of a refusal. It is not a separate test. The process patterns refuse a live S6a
  step or its waiter; none is running (`ps`), and `deployhold.py show` reads "no hold".
- **It passes for the right reason.** `box_state.py` reads all seven lines `ok` and "BOX STATE: as
  found": the ICD the step expects (0.1.100) is there. The ICD is not merely something other than S4.
  `local_glides_oos.py` reads none beside the ten game folders. The guard is unchanged.
- **The census kernel pair is a valid base for this A/B, and the guard does not reject it.**
  `kmd_state.py` only REPORTS the pair; it requires no value (see "What a gain must be", the kernel
  pair). Both arms run on the same pair, and `oossum.py` makes it a problem if the pair changes during
  the step or if any cell's `versions.json` names another one. The census `vcrdd.dll` is the deployed
  D3D HAL with G49's strip/fan planner running in shadow, log-only. It touches only Direct3D draws
  (`perf_1223/css_fs/README.md`; FINDINGS 2026-12-25 19:58: it cost nothing measurable in CS:S).
  Every cell here is OpenGL through the ICD and Glide, so the census code is not on their path, and
  it is identical in both arms either way. The step runs on it. Its numbers are filed against that
  pair, and `kmd_before.txt` names it.
- The g2on3 `glide2x.dll` is not read by any guard and is not used by any cell here (every cell is
  Glide 3 through the ICD). The step does not touch it.

## Arming it

    cd <a worktree that has this step>       # master, once it has landed
    touch voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/READY

The step refuses to run without `READY`; a dry run does not need it. The DLLs are copied in from the
archive if they are not here (see "The arms"). **By hand, detached:**

    setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/run_step.sh \
      > voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/run_step_$(date +%m%d_%H%M%S).log 2>&1 < /dev/null &

The log is dated because the shell opens the file, and with `>` truncates it, before the step runs.
A second launch must not destroy an earlier run's log before the step refuses that run's evidence.

**Through the queue:** `perf_1221/queue_main_*.sh` runs, in order, the first line of
`perf_1221/QUEUE.txt` whose folder holds `READY` and that is not yet in `QUEUE.done`. The line for this
step would be:

    ../perf_1223/icd0106pgo_oos ../perf_1223/icd0106pgo_oos/run_step.sh

It is **not** added to the queue. The runner resolves paths inside its own tree, so the line works
only in a queue tree that has this step. Its log is then `perf_1223/icd0106pgo_oos/run_step.log`.

Exit 0 means the step ran whole, the box went back as found and `oossum.py` said `RESULT: VALID`.
A slower, unconfirmed or different B is an answer, not a failure.

## What protects the box

- **One look before every cell and every picture.** Every piece is one cell, so a single `boxbusy.py`
  look comes before every cell, every system-ICD install and every picture. If the box is busy or does
  not answer, the step stops and starts nothing more. A person who sits down at `.124` meets at most the
  rest of the one cell that is running (about 4 min at most for a TSE cell; the cell timeout is
  40 min).
- **The arm's DLL, again.** Right after each of those looks, the step md5-checks the arm's DLL again
  (`arm_ok`, its full md5) and stops if the file is not the one it checked at its start.
- **Its own process groups only.** Every box step runs in its own session (`setsid`). A signal
  (INT, TERM, HUP, USR1, USR2, ALRM) sends that session SIGINT, and a second SIGINT after 180 s.
  `v56k_aa_round.py` runs its `finally` block on it. `v56k_bench.py` has no cleanup for a cancel and
  leaves its game running; `put_back` closes it. The step never kills by name.
- **The guid lines.** DOOM 3's `guid set to` line is derived from the CD key. It is redacted in every
  file of a DOOM 3 piece right after the piece, and in that piece's ICD log. The redaction is `sed`,
  keeps CRLF and is read back to show none is left. It runs again at the end and in the EXIT trap.
  `base\doomkey` is never read, printed or kept.
- **The kernel rings** are kept as `ring_cfg5.txt.xz` (`xz -k`, then `xz -t`). The plain ring is
  `.gitignore`d; `xz -dk` restores the file `pgosum.py` reads. Every piece saves one, so a whole run
  leaves 58. Going by the in-sample step's 37 (2.0 MB as `.xz`), that is about 3.1 MB to commit.

## The restore

`put_back` runs however the step ends. The end path runs it before it marks the step clean, and the
EXIT trap runs it whenever the step ends before that.

1. It refreshes the hold for 60 min.
2. It tries up to three times, 60 s apart:
   - `games_gone.py --mine <image>`. The image is the game of the piece or picture that may still
     run; once that game is known to be gone, it is `none`. `games_gone.py` waits, then sends
     WM_CLOSE. It never forces a close.
   - one `boxbusy.py` look.
   - `restore_icd.py --icd 0.1.100 --want aa5b20e2 --local`: the system ICD and each game-local
     `retrogl.dll`, each read back.
3. **When someone else is using the box**, nothing is closed and nothing is written, and there is no
   further try. "Someone else" means `games_gone.py` exit 4 (a game the step did not start), or no
   game running and `boxbusy.py` not idle. The hold is then KEPT.
4. Once no game runs:
   - `oosbox.py key`, when a DOOM 3 piece ran. This is `Doom3.ensure_key`: it puts `base\doomkey`
     back from the library if the file differs, and never prints the key. A cancelled bench checks
     the key neither after its close nor after the cell.
   - `oosbox.py ssdemo`, when a Serious Sam piece ran. It deletes a leftover `auto-0000v56k.dem` from
     each Serious Sam `Demos` folder, and lists the folder again to check. It refuses while
     SeriousSam.exe runs.
5. `box_state.py` must exit 0 and equal `box_state_before.txt`. `local_glides_oos.py` must find no
   `glide3x.dll` beside DOOM 3, Quake II, Quake III, TFE or TSE.
6. **The hold comes last.**
   - It is released by name when the ICD is back, `box_state.py` is unchanged and no glide is left.
   - Otherwise, and whenever someone else was using the box, it is KEPT for 720 min as
     `NOT PUT BACK ...`.
   - A key or demo copy that could not be put back fails the step but releases the hold. The bench
     checks the key before every DOOM 3 launch, and refuses a Serious Sam run that played a leftover
     copy.

By hand, once nobody is using the box (from the root of a worktree that has this step):

    python3 scripts/fleet/boxbusy.py 192.168.1.124 --wait 43200 --every 180     # exit 0 = idle twice in a row
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/games_gone.py --host 192.168.1.124 --mine none
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py \
      --icd voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll --want aa5b20e2 --local
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/oosbox.py key
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/oosbox.py ssdemo
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate/box_state.py
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/local_glides_oos.py
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/gatebox.py release --by "icd0106pgo_oos/run_step.sh pid <pid>"

`games_gone.py --mine none` exits 0 only when no game runs, and it closes nothing. Once you know a game
on the box is the step's, `--mine <its image>` closes it (WM_CLOSE, never forced). `oosbox.py key` and
`ssdemo` exit 0 when all is right, 1 when something is not, and 2 when the agent did not answer.

## Risks

- **The Quake II frames write the AA configuration again.** `v56k_shots.py` writes
  `SSTH3_SLI_AA_CONFIGURATION` = `5` (REG_SZ) to the Glide key before each capture and reads it back.
  That is four more writes of the value already there. `v56k_bench.py` warns that writing it
  "repeatedly within one boot is what breaks it", but every case it records CHANGED the value (for
  example cfg 0, 1, 5 hung `.124`). The bench itself writes the same value before every cell
  (`apply_aa_config`). The in-sample gate's 83 cells ran in one boot (2026-12-23 22:21-00:03 UTC), each
  row reads `aa_verified reg-readback-only` for cfg 5, and the board did not wedge. The four writes here
  are that same write. If one wedged the board anyway, the `gatebox.py alive` probe after the picture
  stops the step and `put_back` runs. The Quake II frames come last, after every timed cell.
- `tsed2` and `q2d2` have never been timed on `.124`; see "The cells".
- The frames are pre-CLUT (see "Frames").

## The dry run

    bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/checks/dryrun.sh

It runs `run_step.sh` with `DRY_RUN=1` and HOME set to an empty scratch folder, so no real hold is read
or written. It sets `PYTHONUSERBASE` so that numpy can still be imported. Nothing contacts the box:

- Every piece is planned through `v56k_aa_round.py --dry-run`, and every stage's ICD choice and
  downgrade guard is replayed with `checks/icdpick_oos.py`. Both run under `../icd0106/checks/guard.py`,
  which fails a check that tries to open a connection. The step's 77 steps (65 pieces and 12 pictures)
  must be `icdpick_oos.py --list`'s plan, in its order. (They were 77 before DOOM 3 was dropped; now 70:
  58 pieces and 12 pictures.)
- The selftests of `games_gone.py`, `boxbusy.py`, `q2shot.py` and `oosbox.py`.
- `oossum.py` on `checks/mksyn_oos.py`'s synthetic sets:
  - good: VALID;
  - faults: 8 problems and 2 notes, INVALID (11 before the DOOM 3 faults went with its cell);
  - answers: 5 notes, with one CONFIRMED and one unconfirmed gain. One cell tests the spread's floor:
    every A run is equal, and B is one unit of the title's resolution above A. It must read "within
    A's spread". It is Quake II 1024x768x16 (avg_fps, 0.1); DOOM 3's floor case (frames/seconds) went
    with its cell. With no floor, a spread of 0 would make that one unit a CONFIRMED gain. DOOM 3 must
    read "DROPPED by the user" in the good and the answers set.
- The redaction on a planted log.
- `end_hold` both ways, through the real `gatebox.py` and `deployhold.py`, against a scratch hold
  folder.
- `put_back`'s decisions in 15 cases on stub tools, with `python3` itself a shim that refuses any
  other script.
- The preflight's host-side checks run for real, and their result is only reported.

The output is `dryrun.txt`; the plans are in `dryrun/` (`.gitignore`d). On 2026-12-24 the preflight
reported the S6a waiter running, so a real run would have refused.

`MD5SUMS` pins `dryrun.txt` too, and that file records the times of its run. So after a new dry run,
`md5sum -c MD5SUMS` fails on that line until `MD5SUMS` is written again. In the step's folder:

    { printf '%s  %s\n' 8b5f1da7c7a72098219d5c37441ffd48 opengl32_retail_v0.1.106-plain_8b5f1da7.dll \
        5599d4d24d7e7fbc561f6a105bb03372 opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll
      find .gitignore README.md run_step.sh dryrun.txt oos_plan.txt *.py cells_*.json pieces_*.txt \
        checks -maxdepth 1 -type f | LC_ALL=C sort | xargs md5sum; } > MD5SUMS.new && mv MD5SUMS.new MD5SUMS

In a clone without the DLLs, check it with `md5sum -c --ignore-missing MD5SUMS`.

## Files

| file | what it is |
|---|---|
| `run_step.sh` | the step |
| `checks/dryrun.sh` | the dry run, as run |
| `checks/mkcells_oos.py` | writes and `--check`s `cells_<round>.json`, `pieces_<round>.txt` and `oos_plan.txt` |
| `checks/icdpick_oos.py` | replays each step's ICD stage and downgrade guard (`--list`: all of them) |
| `checks/mksyn_oos.py` | `oossum.py`'s synthetic sets: good, faults and answers |
| `oossum.py` | the summary: `pgosum.py`'s functions, this step's tables, the Quake II frames, the kernel pair, DOOM 3's exe and guid lines |
| `q2shot.py` | `v56k_shots.py` unchanged, plus the game log kept beside the picture |
| `oosbox.py` | `key` (DOOM 3's CD key, `Doom3.ensure_key`) and `ssdemo` (Serious Sam's leftover demo copy) for `put_back`; `--selftest` |
| `kmd_state.py` | md5 and size of `vcrdd.dll` and `vcrmp.sys` on the box |
| `local_glides_oos.py` | `local_glides.py` plus the TFE and TSE `Bin` folders |
| `MD5SUMS` | the two arms first, then every text file of the step (`md5sum -c MD5SUMS`; the DLLs are untracked; "The dry run" says how to write it again) |
| `dryrun.txt` | the dry run's output |
| `.gitignore` | `*.dll *.exe *.tga *.bmp ring_cfg5.txt READY dryrun/` |

Tests: `tests/python/test_icd0106pgo_oos.py`, 68 tests (after the DOOM 3 drop of 2026-12-28: the DOOM 3
run-path tests became Serious Sam ones, and two tests pin the drop itself). They run `run_step.sh` whole on stub tools:
python3, pgrep, ps and md5sum go first on PATH, and HOME is a scratch folder. They also cover the
bench additions both ways, the redaction, the host-side refusals, the plan and `oossum.py`'s
synthetic sets. On 2026-12-24, 20 mutations of `run_step.sh`, the bench and `oossum.py` were run by
hand, and each one failed its test. After the review, 10 more were run, and each one failed its test
too:

- each look before a piece, a trishot frame and a Quake II frame changed to `|| true`;
- `arm_dll` giving B's rounds A's DLL;
- `arm_ok` passing any file, and each of its calls changed to `|| true`;
- the spread's floor replaced by `1e-9`.

The promises are listed in `tests/README.md`, last section.

## Not verified

Settled by the run of 2026-12-28: the step ran on `.124` whole; `quake2d2` and `serioussam2_d2` played
demo2.dm2 and auto-demo0002 on the box (58 of 58 cells with a row, the ICD each arm names);
`oosbox.py ssdemo` ran against the real box; `FX_LOD_BIAS=1` does change the Quake II picture (12,321
counted px), so it serves as the control. The step took 1 h 24 min, against the 1 h 44 min estimated.

Still not verified:

- Frames for TSE, TFE and Quake II demo2.dm2: none are taken (see "Frames").
- `oosbox.py key` (DOOM 3's CD key check) and the guid redaction have run only against a simulated box:
  the DOOM 3 cell was dropped before the run.
- Whether the gain holds on other boxes or cards: this is one box, the V5 6000 on `.124`.
