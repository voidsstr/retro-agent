# C36 (one-colour draws from the constant register) on `.124`, ICD candidate 0.1.110-c36: NOT RUN (written and dry-run on the host, 2026-12-25)

Clean-room lane. This is the `.124` step for the C36 lever. It times ICD 0.1.110-c36 with `RETROGL_C36`
off and on, reads its counters, and compares its frames. It is modelled on step A of `../../perf_1224/defer124`,
which is left unchanged.

**Nothing here has touched `.124`. NOT RUN ON SILICON.** The step was written and then dry-run on the dev
host, with HOME set to an empty scratch folder (`dryrun.txt`, ending `DRY RUN OK`). **It is not armed:
there is no `run/READY`.** While it was dry-run, the NV10 S6 step (`../icd0108s6`) was running on `.124`.
So the recorded dry run shows the preflight refusing a real run: it names that step's `run_step.sh` and its
v56k bench processes. That is the refusal working, as intended.

## The question

C36 is `RETROGL_C36=1` in fork `retro3dfx-gl`, branch `retro3dfx-0110-c36`, `dd2420c` (on 0.1.109-border
`b27a0b4`). A two-unit draw whose vertices all carry one RGBA value takes that colour from the constant
register, chosen in a texture setup that is pending anyway. The draw then sends no PARGB: 4 of a vertex's
36 bytes. With the switch unset or 0, the build sends 0.1.109-border's Glide stream call for call.

The step asks:

1. Does C36 gain enough on RtCW 1024x768x16, the title whose byte slope perf_1224/defer124 measured?
2. Does it cost Quake III (x16, x32), TSE x32 or Quake II x32 anything?
3. Does it draw the same frames (0 px wanted)?
4. Does it engage at all (its totals line), and how do the FX_PROFILE counters move?

**The expectation is a MODEL, not a measurement:** at most what A8's white knob bought in defer124
(RtCW +3.26 %, Quake III +2.08 %). C36 removes those same 4 bytes, but only on the draws it can prove are
one colour, and it adds validations for the draws that are not.

## The DLL and the arms

| | file | md5 | what it is |
|---|---|---|---|
| C | `opengl32_retail_v0.1.110-c36_94245806.dll` | `94245806a62c04a707e986a21d1b9cc1` (3,064,100 B) | the candidate, tag `[voodoo-cleanroom 0.1.110-c36]` |
| P | `../../perf_1219/icd0100/opengl32_retail_v0.1.100.dll` (tracked) | `aa5b20e20f4d8e4e973c2073b158aa31` | the box's own ICD, put back at the end |

C is not committed (`.gitignore`); `MD5SUMS` names it on its first line. When C is missing here, `run_step.sh`
copies it in from the build archive (`$C36_ARCHIVE`, default `~/.retro-fleet/v5-builds/icd0110c36`). It
copies only a file that the archive's `MD5SUMS` names with that md5, then checks the file's md5, its tag and
the `RETROGL_C36` string.

Both arms run on the ONE DLL, as cell environments (`v56k_bench --env`, `checks/mkcells_c36.py` `ENV`):

| arm | environment | rounds |
|---|---|---|
| `c0` | `RETROGL_C36=0 FX_PROFILE=` | r, q, t, q2, frames |
| `c1` | `RETROGL_C36=1 FX_PROFILE=` | r, q, t, q2, frames |
| `p0`, `p1` | `c0` and `c1` with `FX_PROFILE=1` (the counters on; untimed) | p |

Every cell and frame states both switches. A value stored on the box therefore cannot arm a cell the plan
did not arm. `FX_PROFILE=` with an empty value makes the bench write `set FX_PROFILE=`, which unsets it.

## Rounds

One clean cfg 5 boot (4 chips, no AA): the first piece safe-reboots through `v56k_aa_round.py`, and every
later piece runs with `--no-reboot`. Each piece is one cell (one `v56k_aa_round.py --only <cell>`
invocation). There are 54 pieces (40 timed cells, 9 warm-ups, 6 untimed counter cells) and 10 frames:

| round | title | cells | role |
|---|---|---|---|
| p | RtCW x16, Quake III x16, Quake III x32 | warm-up + `p0` + `p1` each | the FX_PROFILE counters, untimed |
| r | RtCW 1024x768x16 | warm-up + 6 `c0` + 6 `c1`, ABBA (`c0 c1 c1 c0 c0 c1 c1 c0 c0 c1 c1 c0`) | **the deciding title** |
| q | Quake III 1024x768x16, then x32 | warm-up + 4 + 4 ABBA each | regression |
| t | Serious Sam TSE 1024x768x32 | warm-up + 3 + 3 (`c0 c1 c1 c0 c1 c0`) | regression; the DLL goes in as the SYSTEM ICD first (TSE stages none) |
| q2 | Quake II 1024x768x32 | warm-up + 3 + 3 (`c0 c1 c1 c0 c1 c0`) | regression |

RtCW runs on the system ICD (the bench installs it and reads it back); Quake II and III use the game-local
`retrogl.dll`.

**Frames** (`trishot` through `xshot.py`, frozen at demo frame 300), as triples `c0` / `c1` / `c0r`: RtCW x16
(`--texmode GL_LINEAR_MIPMAP_NEAREST`), Quake III x16 and Quake III x32. There is also the control
`s_q3_16_c0L`: `c0` with `FX_LOD_BIAS=1`, as the middle of a triple. It must come out specific, or every
frame verdict is void.

`checks/mkcells_c36.py` writes the plan (`run/cells_*.json`, `run/pieces_*.txt`, `run/shots.txt`). Its `--check`
verifies the plan's rules: `c0` first and last in each timed round, at most two of an arm in a row, equal
counts, 6 + 6 for RtCW. `run_step.sh` refuses to run if the files are not exactly that plan.

## Not in this step: DOOM 3

DOOM 3 was optional and is left out, because RtCW and Quake III decide C36. So the step needs no CD-key
guard and no guid redaction. A DOOM 3 regression can be a later step if C36 passes.

## Time: about 1 h 20 min

Built from defer124's `run_a_1225.log` (the median seconds a piece took on `.124`, with its overhead):

| part | pieces | each | total |
|---|---|---|---|
| preflight (two idle looks 60 s apart, box reads) | - | - | ~2 min |
| the clean boot (first piece's safe-reboot) | 1 | ~6 min | 6 min |
| p: 3 RtCW + 6 Quake III | 9 | 47 s / 36 s | 6 min |
| r: RtCW x16 | 13 | 47 s | 10 min |
| q: Quake III x16 + x32 | 18 | 36 s | 11 min |
| t: TSE x32 (+ system ICD install) | 7 | 221 s | 26 min |
| q2: Quake II x32 | 7 | 30 s | 3.5 min |
| frames: 3 RtCW + 7 Quake III | 10 | 81 s / 54 s | 10.5 min |
| put back, kernel read, rings, summary | - | - | ~3 min |

That is about 78 minutes. The hold is 300 min, refreshed before every piece, install and frame.

## What a pass must be (`c36sum.py`)

`c36sum.py run --glide d2c099dc` prints: 1 CELLS, 2 ICD LOG, 3 SPEED, 4 FRAMES, 5 KERNEL PAIR, 6 CLOSES, and
7 DECISION. A line marked `!!!` is a PROBLEM: the data are not whole or not right (RESULT: INVALID, exit 1).
A line marked `>>>` is an ANSWER NOTE.

- **PASS** iff all of these hold:
  - RtCW's c1 mean is at least **+1.5 %** over c0's, AND every c1 run is above c0's median;
  - every other title is within c0's spread or faster (`pgosum.speed_verdict`, with A = c0 and B = c1;
    Quake II uses its pair rule);
  - every triple is **0 px** c1-specific, and the control sees a difference;
  - no ICD log grows (I7: no process over 400 lines, or with one line x100);
  - RESULT is VALID.
- **NO-GO** when RtCW's c1 gain is **under +1 %**: C36's byte cut does not buy speed on the card, so do not
  make it the default.
- **Otherwise** C36 does NOT pass but is not a NO-GO: RtCW is between +1 % and +1.5 %, or a frame, another
  title or the data fail. `c36sum.py` prints the reason.

The log checks are exact. Every cell's and frame's `C:\retrogl.log` must carry its arm's switch line
(`c36: RETROGL_C36=0 (fxc36.h) - every draw reads the iterated colour (0.1.109-border)` or the `=1` line).
A C36-off log must carry no `c36 totals:` line. The on logs' totals are summed per title. If every timed c1
cell of a title has 0 draws with the constant in force, that is a NOTE ("C36 did not engage"), not a problem.
Round p's PROF and STATETEX counters are printed and never judged.

`checks/mksyn_c36.py` builds four synthetic sets from real `perf_1223/icd0106` rows, logs and frames: `good`
(PASS), `faults` (13 planted problems, INVALID), `nogo` (NO-GO) and `between` (+1.28 %, NOT-PASS). The dry
run checks that `c36sum.py` gives each set exactly its expected counts and lines (`mksyn_c36.py --want`).

## Before it runs

A real run refuses unless all of these hold:

- `run/READY` exists;
- the DLL's md5, tag and switch are right;
- `v56k_bench.py` has the features `benchfeat.py` checks;
- the cells and pieces files are mkcells' plan;
- no evidence of an earlier run is in `run/`;
- no deployhold is on `.124`;
- none of these runs (anchored `pgrep`; no pattern matches this step itself): a CS:S job, the PGO,
  out-of-sample PGO, NV10 S6a or **NV10 S6 (`perf_1225/icd0108s6/run_step.sh`)** step, the S6a waiter,
  any **defer124** step, or any other v56k bench process for `.124`;
- `boxbusy.py` finds `.124` idle on two looks in a row;
- `box_state.py` reads system32 glide3x `d2c099dc` and ICD 0.1.100 `aa5b20e2` there and beside Quake II and III;
- no `glide3x.dll` sits beside a game;
- the kernel pair is readable.

`boxbusy.py` looks once more before every piece, the system-ICD install and every frame. Busy or no answer
stops the step.

## Arming it

    cd <a checkout that has this step>       # master, once it has landed
    touch voodoo-cleanroom/vcr-kmd/evidence/perf_1225/c36/run/READY
    setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/c36/run.sh \
      > voodoo-cleanroom/vcr-kmd/evidence/perf_1225/c36/run_step_$(date +%m%d_%H%M%S).log 2>&1 < /dev/null &

The log is dated because the shell opens the file, and with `>` truncates it, before the step runs. A
second launch that refuses must not have destroyed an earlier run's log first. For the queue
(`perf_1221/QUEUE.txt`) the line would be `../perf_1225/c36/run ../perf_1225/c36/run.sh`. It is **not**
added there.

Exit 0 means the step ran whole, the box went back as found, and `c36sum.py` said RESULT: VALID. A C36 that
does not pass is an answer, not a failure.

## The restore

`put_back` runs however the step ends (normal end, error, or signal INT/TERM/HUP/USR1/USR2/ALRM; a signal
first stops the running step with SIGINT). It does this, in order:

1. `games_gone.py --mine <the game that may still run>`: it waits, then sends WM_CLOSE, never forces. Exit 4
   means someone else's game is running: nothing is closed, nothing is written, and there is no retry.
2. One `boxbusy.py` look.
3. `restore_icd.py --icd 0.1.100 --want aa5b20e2 --local`, up to three tries: system32 and each game-local
   `retrogl.dll`, read back.
4. `box_state.py`, which must equal `run/box_state_before.txt`, and `local_glides_oos.py`.

Only then is the hold released, by name. If anything was not as found, the hold is KEPT for 720 min as
"NOT PUT BACK". The end then reads `kmd_state.py` again, keeps every kernel ring as `ring_cfg5.txt.xz`
(`xz -k`, tested), and writes `run/c36sum.txt`.

By hand, if a run were ever stranded: `python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
--icd voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll --want aa5b20e2 --local`,
and only once no game is running.

## The dry run

    bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/c36/checks/dryrun.sh

This runs `run_step.sh` with `DRY_RUN=1` and HOME set to an empty scratch folder. It makes NO box contact.
It checks:

- every piece is planned through `v56k_aa_round.py --dry-run`, and its bench line carries the arm's switches
  (`checks/planenv_c36.py`);
- every stage's ICD choice and downgrade guard is replayed (`checks/icdpick_c36.py`), under
  `../../perf_1223/icd0106/checks/guard.py`;
- the `games_gone.py` and `boxbusy.py` selftests;
- the four synthetic sets;
- `end_hold`, both ways, through the real `gatebox.py`/`deployhold.py` against a scratch hold folder;
- 14 `put_back` cases on stub tools;
- the preflight's host checks, run for real and only reported.

Its output is `dryrun.txt`; `run/dryrun/` (gitignored) holds the plans.

## Files

`run_step.sh` (the step), `run.sh` (what the queue starts), `c36sum.py` (the answer), `checks/` (the plan,
pick, plan-environment and synthetic-set tools, the dry run), `run/` (the plan files; a real run's evidence
goes here), `dryrun.txt`, `MD5SUMS`.
