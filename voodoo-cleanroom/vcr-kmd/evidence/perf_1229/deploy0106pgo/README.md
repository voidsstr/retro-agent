# Deploy ICD 0.1.106-pgo124h + h5 Glide 094k as `.124`'s system drivers (2026-12-29)

**Lane:** clean-room (`voodoo-cleanroom/`), the Voodoo 5 6000 on `.124`. Not the vintage `retro-3dfx` stack.
**Status:** built and dry-run on the host (`dryrun.txt`, `DRY RUN OK`). The result is added below when the step has run.

**Why.** The user decided on 2026-12-29 (remaining-work "Waiting on you" items 1 and 15) to make
ICD 0.1.106 PGO+LTO and Glide 094k the system drivers of the V5 6000 on `.124`. That is an
explicit request for a 3dfx driver change. It replaces item 1's pair, 0.1.104 + 094i: that deploy
step (`../../perf_1221/deploy0104/`) was never run. This step is adapted from it.

## The builds

| | file | md5 | where it comes from |
|---|---|---|---|
| ICD (new) | `opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll` | `5599d4d24d7e7fbc561f6a105bb03372` | `../../perf_1223/icd0106pgo` B arm, archived in `~/.retro-fleet/v5-builds/q2once-1223-full` (not in git) |
| Glide (new) | `glide3x_h5_094k_c_1a9c053b.dll` | `1a9c053b882edd6bbd012b5e774d1a4d` | `../../perf_1222/glide094k` (gate PASSED 2026-12-22), archived in `~/.retro-fleet/v5-builds/glide094k` (not in git) |
| ICD (replaced) | `opengl32_retail_v0.1.100.dll` | `aa5b20e2...` | `../../perf_1219/icd0100` (tracked) |
| Glide (rollback) | `glide3x_h5_094g_c_d2c099dc.dll` | `d2c099dc...` | `../../perf_1216/glide094` (tracked) |

`MD5SUMS` lists all four first, then the step's own files. `run_deploy.sh` checks each DLL's full md5,
and the ICDs' build tags, before anything else runs.

- **0.1.106-pgo124h.** It has the 0.1.106 source, built with PGO (profile trained on `.124`) + LTO. In-sample against plain 0.1.106:
  DOOM 3 +9.28 %, Quake III 1024x768x16 +4.17 %, TSE +4.15 % (confirmed), Quake II x32 +1.00 % and
  Quake III x32 +0.43 % (faster, not confirmed). The out-of-sample step (`../../perf_1223/icd0106pgo_oos`,
  2026-12-28) found B faster in all six cells the training never ran: three CONFIRMED (Quake II demo2
  +1.59 %, Quake II 16-bit +0.94 %, TFE +5.02 %), three faster but not confirmed (Quake III 640 +4.33 %,
  RtCW 640 +3.31 %, TSE demo0002 +6.76 %), with the same frames.
- **094k.** It is 094i plus the H9 fix, which sends both texels of a 32-bit row patch two dwords wide. In its gate against 094i, no title was slower, and Quake II frames were identical.

## Where it goes: every place our ICD is deployed

The 12-21 step wrote the ICD to three named places (the system ICD and Quake II/III's `retrogl.dll`).
This step **finds the copies first** (`icd_sites.py census`):

- `dir /s /b` on every fixed drive for `retrogl.dll`, `retroicd.dll`, `opengl32.dll` and `3dfxvgl.dll`;
- `findstr /s /m "voodoo-cleanroom 0.1."` over every `.dll` under `C:\Games`.

The output is written to a file on the box and fetched with `DOWNLOAD`. Every file found is downloaded.
A file is a **site** when its bytes carry our build tag and it is either the system ICD
(`C:\WINDOWS\system32\retroicd.dll`) or inside a `X:\Games\` folder. A tagged copy anywhere else (a
test build left in `C:\vcr` or `C:\pgo`) is listed and not touched. Microsoft's `opengl32.dll` and
AmigaMerlin's files have no tag and are never touched. If the system ICD is not among the sites, the
census is refused. Every site's BEFORE bytes are saved outside git
(`~/.retro-fleet/v5-builds/deploy0106pgo-backup/`), and the rollback puts back exactly those bytes.

**Glide 3** replaces `system32\glide3x.dll` only (`qx_glide.py stage --expect-now d2c099dc`).
g2on3 (`glide2x.dll` `2902ff25`) loads glide3x from system32 by full path, so UT99, Unreal Gold and Deus Ex get 094k too.
**Not touched:** `3dfxOGL.dll`, `3dfxvs.dll`/`3dfxvsm.sys`, `glide2x_am31`, `glide2x.dll`, `vcrdd.dll`/`vcrmp.sys`,
`Services\vcrmp\Diag`.

## The order (`run_deploy.sh`)

0. Check the four DLLs (md5, tags) and run the tools' selftests. The smoke cells must pass `v56k_aa_round.py --dry-run`.
1. `boxbusy.py --wait 7200 --every 60`: two idle looks in a row, or no deploy.
2. The step's own deployhold (by name, 240 min, refreshed after the round, released by name at exit).
3. `box_state.py`: system32 glide3x `d2c099dc`, ICD `aa5b20e2` in system32 and beside Quake II/III. `local_glides.py`: no game-local glide3x in nine folders. If either fails, nothing is deployed.
4. The census (above).
5. `games_gone.py --mine none`: if any game is running, nothing is deployed. Someone else's game is never closed.
6. Glide := 094k, read back. 7. Every site := 0.1.106-pgo124h, read back. Then `box_state.py --glide 1a9c053b --icd 5599d4d2`.
8. One `boxbusy.py` look. Then the smoke round: `v56k_aa_round.py --cfg 5 --no-shots`, one clean cfg 5 boot
   through `safe-reboot.py` (activation check, PXE hold), and one warm-up plus one cell per title on the deployed lanes
   (`cells_smoke.json`). `V56K_CLEANROOM_ICD` is the same `5599d4d2`, so a lane's own staging writes bytes that are already there.
9. `smoke_check.py` decides (below). 10. A failure rolls BOTH back (094g, every site's own bytes) and
   re-reads `box_state.py`.

## Decision (written before the run)

The deploy is **kept** only when all three hold (`smoke_check.py`). Otherwise it is rolled back:

1. Every cell printed an fps line.
2. No title's `_a1` cell reads below its FLOOR. The FLOOR is the lowest A arm of the 094i no-AA gate (the 0.1.100 +
   094g state being replaced), less 3 %:

   | title | 0.1.100 + 094g A min | floor |
   |---|---|---|
   | Serious Sam TSE 1024x768x32 | 48.6 | 47.1 |
   | RtCW 1024x768x16 | 90.1 | 87.4 |
   | Quake III 1024x768x16 | 153.0 | 148.4 |
   | Quake III 1024x768x32 | 122.0 | 118.3 |
   | UT99 Glide 1024x768x16 | 65.2 | 63.2 |
   | Quake II 1024x768x32 | 173.2 | 168.0 |
   | Counter-Strike 1.6 | - | none: CS cells climb run after run in every round, so one cell shows only that it ran |

3. Every row must name the DEPLOYED pair: `icd_md5` = `5599d4d2` (except UT99, which loads no ICD) and
   `glide3x_md5` = `1a9c053b`. A row that records no md5 is only a note. But a round in which NO row
   records the deployed ICD, or NO row records the deployed Glide, fails.

**DOOM 3 is not in the smoke round.** The user abandoned DOOM 3 and CS:Source on the V5 6000 on 2026-12-28.
DOOM 3 still loads the system ICD, so it gets the new build. It is not gated.

A smoke round is a **sanity check, not an A/B**: one cell per title, against floors that sit 3 % below the old
state's worst run. It shows that the pair runs every title at no less than the old speed. It does not measure the gain.

## Not covered

- **Other steps' put-backs.** The steps written for the old baseline (the OOS step, which has run, and the unarmed ones)
  refuse a box that is not 0.1.100 + 094g (`box_state.py` defaults). So after this deploy they stop
  before touching `.124`; they do not silently revert it. Re-baseline one before it runs.
- **The bench's default ICD** (`v56k_bench.py`, `_cleanroom_icd`) is still `$V56K_CLEANROOM_ICD` or the
  checkout's own `out/` build. A later bench lane that stages another build beside Quake II/III replaces
  the deployed copy there, as it always has. Point `V56K_CLEANROOM_ICD` at the archived
  `5599d4d2` to bench the deployed build.
- `retro-3dfx/tests/predeploy.sh` gates the VINTAGE display driver artifact (`3dfxvs.dll` source
  invariants and markers). It has nothing to say about this lane's ICD or Glide. Its run on 2026-12-29 is in
  `predeploy.txt`: FAIL, on the vintage tree's own state (`PALETTE.C` not synced to its build tree, no
  `3dfxvs.dll` built). That artifact is not deployed here, so the FAIL does not bear on this step. The smoke round is this step's post-deploy gate.

## Run of 2027-01-02 00:32-01:04: PASS - DEPLOYED (the current system drivers of `.124`)

Re-run at full speed after the user restored the BIOS bus: `wmic cpu` CurrentClockSpeed=MaxClockSpeed=2004,
ExtClock=133 (HWPROFILE 2004 MHz, "Athlon XP 2400+"), agent 1.107.0, the ACPI temperature watch running
(30 C idle). `run_0102.log`, `smoke_check.txt`, `round_smoke/` (ring `ring_cfg5.txt.xz`).

**SMOKE OK: 14 of 14 cells, every floor met, every recorded ICD/Glide the deployed pair.** The step kept the
deploy: `system32\glide3x.dll` = `1a9c053b` (094k C) and our ICD = `5599d4d2` (0.1.106-pgo124h) at every census
site - `system32\retroicd.dll` and the game-local `retrogl.dll` in Quake2Complete, Quake3-TeamArena and
ReturnToCastleWolfenstein - each read back (`sites_after.txt`, `box_state_after.txt`; no game-local
`glide3x.dll` in the nine folders, `local_glides_after.txt`).

| title (1024x768, cfg 5, no AA) | deployed `_a1` | floor | 0.1.100 + 094g A min | vs A min |
|---|---|---|---|---|
| Serious Sam TSE x32 | 54.2 | 47.1 | 48.6 | +11.5 % |
| RtCW x16 | 105.0 | 87.4 | 90.1 | +16.5 % |
| Quake III x16 | 164.3 | 148.4 | 153.0 | +7.4 % |
| Quake III x32 | 122.2 | 118.3 | 122.0 | +0.2 % |
| UT99 Glide x16 (no ICD) | 65.4 | 63.2 | 65.2 | +0.3 % |
| Quake II x32 | 175.2 | 168.0 | 173.2 | +1.2 % |
| Counter-Strike 1.6 | 107.8 | - | - | ran |

The "vs A min" column compares one smoke cell against the old state's WORST gate run, so it overstates the
gain; the measured gains are the OOS step's (perf_1223 / `e81c21d4`, `782de70d`: +0.9 to +6.8 %). It shows the
pair is at least as fast as what it replaced in every title, at the box's real clock.

**Rollback** (not needed): `bash run_deploy.sh` step 10 by hand, or restore each site from the census backup
`~/.retro-fleet/v5-builds/deploy0106pgo-backup` and stage 094g (`d2c099dc`) with `qx_glide.py`.

The invalid 2026-12-31 run below is kept in `run_1231_invalid/`.

## Run of 2026-12-31 13:48-14:21: INVALID (the box changed), rolled back

The step ran after the user's cooler work on `.124` and failed its smoke round in five cells
(Quake II x32 162.5 vs floor 168.0, Quake III x16 132.7 vs 148.4, x32 112.1 vs 118.3, TSE 45.9 vs
47.1, UT99 Glide 56.2 vs 63.2), so it rolled both drivers back by itself, every site read back
(in `run_1231_invalid/`: `run_1231.log`, `smoke_check.txt`, `box_state_after_rollback.txt`: BOX STATE as found).

**The verdict says nothing about the drivers.** Read after the rollback, the CPU runs at
**1503 MHz on a 100 MHz bus** (`wmic cpu`: CurrentClockSpeed=MaxClockSpeed=1503, ExtClock=100;
it now names itself "Athlon XP 1800+"), against 2004 MHz (15 x 133) in every earlier run. The box
had shut off with a failed CPU cooler, and its BIOS came back at the 100 MHz bus. UT99's Glide
cell does not load the ICD at all and fell 14 %, which a CPU 25 % slower explains. The floors are
baselines measured at 2004 MHz. Re-run once the BIOS is back at 133 MHz and HWPROFILE reads
~2004 MHz.

A host-side temperature watch (ACPI `THRM_0`, shutdown at 70 C) ran throughout: 32.1 C idle,
40.1 C under the smoke round's load, never near the limit.
