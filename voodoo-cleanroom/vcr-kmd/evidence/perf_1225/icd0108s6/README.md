# NV10 stage S6 on `.124`, ICD 0.1.108-int: NOT RUN (written and dry-run on the host, 2026-12-25)

Clean-room lane. This is the S6 gate of DOOM 3's NV10 back end
(`voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md` section 7, "The .124 gate (S6)") on one
DLL that carries both P4 modes: S4's flat P4 and S5's ratio P4, merged as ICD 0.1.108-int
(`../../perf_1224/icd0108/README.md`). It replaces the reduced S6 of `../../perf_1223/icdnv10s6a/`
(S4 alone, arms A-C), whose one run on 2026-12-23 was INVALID because a person took over the box.

**Nothing here has touched `.124`. NOT RUN ON SILICON.** The step was written and then dry-run on the dev
host, with HOME set to an empty scratch folder (`dryrun.txt`, ending `DRY RUN OK`). **It is not armed:
there is no `READY` file here.** A real run refuses without one.

## The ICD

| | file | md5 | what it is |
|---|---|---|---|
| the step's ICD | `opengl32_retail_v0.1.108-int_2a627af5.dll` (not committed, `.gitignore`) | `2a627af581df26de0f240320f9d9705a` | fork `retro3dfx-0108-int` at `15a6742`, 3,059,590 B, tag `[voodoo-cleanroom 0.1.108-int]`. With `RETROGL_NV10` unset it is 0.1.106's ICD; `RETROGL_NV10=flat` is S4, `=ratio` is S5 |
| put back | `../../perf_1219/icd0100/opengl32_retail_v0.1.100.dll` (tracked) | `aa5b20e20f4d8e4e973c2073b158aa31` | the box's own system ICD |

`run_step.sh` checks the DLL's full md5 and its tag before anything else runs, and checks the md5 again
right after every look at the box, before anything is staged or installed (`di_ok`). When the DLL is not
here it is copied in from the build archive (`$S6_ARCHIVE`, default `~/.retro-fleet/v5-builds/icd0108`),
and only when that archive's `MD5SUMS` names it with that md5 (copied to `<name>.part`, then renamed).
`MD5SUMS` here lists it first.

`V56K_ALLOW_ICD_DOWNGRADE` is never set. `0.1.108-int` is a suffixed version: `v56k_bench`'s `_ver_tuple`
reads it as None, so `icd_downgrade` never compares it. `icdpick_s6.py` replays every `stage_icd` call of
every piece through the bench's own code and checks that, and that the guard still refuses a real
downgrade (`0.1.99` over `0.1.100`).

## The arms

Every cell is `doom3:retrogl` 640x480x32, cfg 5 (4 chips, no AA), vsync off (the bench's
`FX_GLIDE_SWAPINTERVAL=0` and `+set r_swapInterval 0`), `--max-run 1800`, `image_useNormalCompression 1`,
and an explicit `r_renderer` and `r_skipSpecular` (`mkcells_s6.py`, which writes `cells_s6.json` and
`pieces_s6.txt` and checks them with `--check`):

| arm | `RETROGL_NV10` | `r_renderer` | `r_skipSpecular` | what it asks |
|---|---|---|---|---|
| A | unset | arb | 0 | the regression arm: the ARB path, as 0.1.106 |
| B | flat | arb | 0 | must equal A: advertising the extension changes nothing while ARB draws |
| C | flat | nv10 | 0 | NV10 with P4 drawn flat (S4) |
| D | ratio | nv10 | 0 | NV10 with the ratio P4 (S5): the proposed mode |
| E | ratio | nv10 | 1 | NV10's cost without specular: reported, never judged |

**18 cells**, in this order: `d3_warm` (A's knobs, a warm-up, not a result), `a1 b1 c1 d1 e1`,
`a2 ... e2`, `a3 ... e3`, then the pictures, then `c_prof` and `d_prof` (C and D under
`RETROGL_PROF=C:\RETRO_AGENT\cr\prof_s6_{c,d}.txt`, `RETROGL_PROF_FRAME=1000`; their fps are not results;
`NO_PROF=1` skips both). The arms alternate within each round, so drift hits every arm alike.

**The pictures** (`d3shots_s6.py`, the method of `../../perf_1219/lsplit/d3shots_ls.py`, 0.1.108-int as
the system ICD, read back): arms A, C and D, DOOM 3's own screenshots at demo1 frames 300, 900, 1500,
1800 and 2100. For C and D, one `vcrctl fbshot --clut` after the second screenshot, only when
`Diag\ClutRead` is armed and Diag reads `SliAA 0` and `SliAALive 0` (`NO_FBSHOT=1` skips both).

## What the step does, in order

1. **Host-side refusals**: no `READY`; the DLL not the md5 and tag above; the cells not the plan; the
   bench without its 60 s DOOM 3 close or its CD-key guard (`benchfeat.py`); evidence of an earlier run
   here; another job's hold on `.124` (`deployhold.py show`); a CS:S job, a queue step (`icd0106pgo`,
   `icd0106pgo_oos`, `icdnv10s6a`, `defer124`, `c36`), `putback_after_user.py` or another v56k bench for
   `.124` running (anchored `pgrep` patterns: none matches its own pgrep or this step).
2. **Nobody at the box**: `boxbusy.py --wait 300 --every 60`, two looks in a row idle. Then the host-side
   checks again.
3. **The box as found**: `box_state.py` (system32 glide3x d2c099dc; ICD 0.1.100 in system32 and beside
   Quake II and III), `local_glides_oos.py` (no `glide3x.dll` beside a game), `kmd_state.py` (the kernel
   pair's md5 and size), `d3cfg.py get` for `r_renderer` and `r_skipSpecular` (each line only; the file
   is never printed or saved: it holds `com_guid`, derived from the CD key). Any of them unreadable: not
   run.
4. **The hold**: `gatebox.py hold --by "icd0108s6/run_step.sh pid <pid>" 300`, refreshed before every
   step; the traps.
5. **The timed pieces**, one `v56k_aa_round.py` invocation per cell (`--only <cell>
   --stop-on-cell-failure --no-shots --cell-timeout 2400`). The first (`d3_warm`) safe-reboots through
   `safe-reboot.py` (activation check + PXE hold): the one clean cfg 5 boot. Every later piece is
   `--no-reboot`. Before each piece: one `boxbusy.py` look (busy or no answer stops the step) and the
   DLL's md5. After each: the ICD log (`icdlog.py fetch`; the bench deletes `C:\retrogl.log` as it stages
   a cell), the `guid set to` lines redacted, the ring kept as `ring_cfg5.txt.xz`, and after C, D and E a
   probe (`gatebox.py alive`).
6. **The pictures**: 0.1.108-int as the system ICD (`restore_icd.py`, read back), then A, C and D.
7. **The profiles**: `c_prof`, then `d_prof`. Each gets a cells file of its own
   (`prof_cells_<cell>.json`), because `gatebox.py profclear` and `proffetch` act on every profiled cell
   a file names, and the other one has not run yet. `proffetch` writes `prof/<cell>.txt`.
8. **The put-back** (below), then `icdprof.py` on each profile and `cmp_s6.py`.

About **2 h 15 min** (2 h 3 min with `NO_PROF=1`): preflight ~2 min, the warm-up with its reboot
~10 min, A and B ~5 min a cell, C, D and E ~6, the pictures ~22, the two profiles ~12, the put-back
~5. The hold is 300 min, refreshed before every step.

## What PASS means

`cmp_s6.py` decides, from what `run_step.sh` fetched. Two lists:

**PROBLEMS** make the run INVALID (`RESULT: INVALID`, exit 1): a timed cell missing or not `ok`; its row
not on 0.1.108-int (the full md5 above) over glide d2c099dc at 640x480x32, cfg 5, 4 chips; demo1 not 2148
frames; the row's fps not the log's; a cell not on its arm (A: `nv10: mode 0`, ARB with the combiners not
found; B: `mode flat ... ADVERTISED`, ARB active; C: `mode flat`, NV10 active; D and E: `mode ratio`, the
`nv10: ratio mode - ...` line, NV10 active); an ICD log missing; a B-E close FORCED (the ICD writes its
totals as the context closes); a picture run not on this build or arm, or C's or D's with no draw under
combiners; the kernel pair changed during the step.

**ANSWER NOTES** mean the data is whole and the answer is "not passed" (`RESULT: VALID - NOT PASSED`):
- A != B: the means differ by more than the larger arm's own spread (floor 0.5 %), or B drew under
  combiners, or B's DOT3 draw count is outside A's range by more than 0.1 %;
- C's, D's or E's `nv10 totals:` counters not clean (no draws, unknown not 0, soft or to-software not 0,
  a P4 setup outside TMU0); C: P4 drawn != spec; D and E: no `nv10 ratio:` line, P4 drawn + culled calls
  != spec, colour - P5 runs skipped != p3/p5 drawn, or a ratio setup with the textures on the wrong TMUs
  (the relations of `../../perf_1224/icd0108/README.md` 4d, checked there on its Wine run: spec 799,836 =
  773,359 + 26,477, colour 1,706,427 - 26,559 = 1,679,868);
- a picture of A, C or D missing, not 640x480, or black; an fbshot not clean.

`RESULT: VALID - PASSED on the numbers` needs none of either. **The sheets (`sheets/s6_<frame>.png`: A |
C | D over the llvmpipe reference, |C - A| x4, |D - A| x4) are a call for eyes**: "C and D draw, with no
black draws, seams or specks" is not decided by a number. The costs (C, D and E against A, D against C,
E against D) are reported as measured; NV10 ships opt-in. **E is reported, never judged**: retail DOOM 3
1.3's binary carries `r_skipSpecular` ("use black for specular1"), but whether its NV10 back end honours it
is not known here [I]. E's spec count against D's says what it did.

A DOOM 3 close FORCE-killed after its WM_CLOSE (the bench's 60 s close), on arm A or the warm-up, and
Serious Sam TSE "never came back" lines are reported, not faults of the step.

## Arming it

    cd <a checkout that has this folder>     # master, once it has landed
    touch voodoo-cleanroom/vcr-kmd/evidence/perf_1225/icd0108s6/READY
    setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/icd0108s6/run_step.sh \
      > voodoo-cleanroom/vcr-kmd/evidence/perf_1225/icd0108s6/run_step_$(date +%m%d_%H%M%S).log 2>&1 < /dev/null &

`READY` is `.gitignore`d and never committed. The log is dated because the shell opens (and with `>`
truncates) it before the step runs: a second launch must not destroy an earlier run's log before the step
refuses it. Exit 0 means the step ran whole, the box went back as found and `cmp_s6.py` said
`RESULT: VALID` (PASSED or NOT PASSED).

## The restore

`put_back` runs on every ending: the end path runs it before it marks the step clean, the EXIT trap
whenever the step ends before that (any failure; INT, TERM, HUP, USR1, USR2, ALRM - the running step gets
SIGINT first, a second after 180 s). `v56k_aa_round.py` and `d3shots_s6.py` run their `finally` blocks;
`v56k_bench.py` has no cleanup for a cancel and leaves DOOM 3 to `put_back`. `put_back`:

1. refreshes the hold for 60 min;
2. up to three tries, 60 s apart, of `games_gone.py --mine doom3.exe` (`--mine none` once the step's
   DOOM 3 is known gone), one `boxbusy.py` look, then `restore_icd.py --icd <0.1.100> --want aa5b20e2...
   --local` (system32 and every game-local retrogl.dll, read back). When someone else uses the box
   (`games_gone.py` exit 4, or `boxbusy.py` not idle) nothing is closed or written, there is no further
   try, and the hold is KEPT;
3. `d3cfg.py key` (the bench's own `Doom3.ensure_key`; never prints the key);
4. `d3cfg.py put <r_renderer found>` and `d3cfg.py put <r_skipSpecular found> --cvar r_skipSpecular`.
   **The second matters**: DOOM 3 archives a `+set` cvar at a clean quit, so arm E's `r_skipSpecular 1`
   would black every later run's specular;
5. `box_state.py` (must equal `box_state_before.txt`), `local_glides_oos.py`, `kmd_state.py` (must equal
   `kmd_before.txt`).

The hold is **released** by name when the ICD is back, `box_state.py` is equal and no `glide3x.dll` sits
beside a game; otherwise it is **kept**, refreshed to 720 min with a reason starting `NOT PUT BACK`. A
DoomConfig cvar, the CD key or a changed kernel pair fails the step but releases the hold.

By hand (a SIGKILLed step, or a kept hold), once nobody is using the box:

    python3 scripts/fleet/boxbusy.py 192.168.1.124 --wait 43200 --every 180
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/games_gone.py --host 192.168.1.124 --mine none
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py \
      --icd voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll --want aa5b20e2 --local
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1225/icd0108s6/d3cfg.py key
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1225/icd0108s6/d3cfg.py put <r_renderer in d3cfg_before.txt>
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1225/icd0108s6/d3cfg.py put <r_skipSpecular in d3cfg_before.txt> --cvar r_skipSpecular
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate/box_state.py
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/gatebox.py release --by "icd0108s6/run_step.sh pid <pid>"

**The CD key**: `base\doomkey` is never printed or copied by this step; `d3cfg.py key` only compares it
with the library's copy and puts that back if they differ. DOOM 3's `guid set to` log line (derived from
the key) is redacted in every file a piece or a picture run wrote, right after it and again at the end;
a line left unredacted is said, and those files must not be committed.

## The dry run

    bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/icd0108s6/checks/dryrun.sh

runs `run_step.sh` with `DRY_RUN=1` and HOME an empty scratch folder: no box contact, no real hold read or
written, `READY` not needed. Every piece is planned through `v56k_aa_round.py --dry-run` under
`../../perf_1223/icd0106/checks/guard.py` (which fails anything that tries to leave the process); the
stage replay (`icdpick_s6.py`, and its refusal of `V56K_ALLOW_ICD_DOWNGRADE=1`); the picture runs
printed (`d3shots_s6.py --plan`); the selftests of `d3shots_s6.py` (11 simulated runs), `d3cfg.py`,
`cmp_s6.py` (a good set and 19 planted faults), `games_gone.py` and `boxbusy.py`; `icdprof.py` on a real
DOOM 3 profile; the redaction on planted logs; `end_hold` both ways through the real `gatebox.py` against
a scratch hold folder; `put_back` on stub tools (17 cases); the preflight's host-side checks for real,
only reported. Its output is `dryrun.txt` (2026-12-25: `DRY RUN OK`), its plans `dryrun/` (ignored).
`tests/python/test_icd0108s6_step.py` pins the plan, the DLL, the refusal without `READY`, the recorded
dry run and `MD5SUMS`.

## Not in this step

- **Arm F (the fold)** is S7 and not built: there is no DLL to time.
- **1024x768 for C and D**: the gate is 640x480, where the NV10 path's own cost is not hidden by fill.
- **Still-view fbshots**: one fbshot per arm during demo1; a moving scene bands across flips.
- **A GeForce2 reference**: `.124`'s GeForce2 is gone; the reference frames are llvmpipe ARB2.
- **cfg 7 (AA)**: one setting per clean boot, and the gate measures the path, not AA.

## Files

| file | what |
|---|---|
| `run_step.sh` | the step |
| `mkcells_s6.py`, `cells_s6.json`, `pieces_s6.txt` | the plan |
| `icdpick_s6.py` | the stage replay and the downgrade guard check |
| `d3shots_s6.py` | the picture runs |
| `d3cfg.py` | DoomConfig's `r_renderer` / `r_skipSpecular` lines and the CD key check |
| `cmp_s6.py` | the answer |
| `checks/dryrun.sh`, `dryrun.txt` | the dry run and its recorded output |
| `MD5SUMS` | the DLL first, then every committed file |
