# The NV10 program memo on `.124`, ICD 0.1.111-nv10memo: NOT RUN (written and dry-run on the host, 2026-12-25)

Clean-room lane. This step times DOOM 3's NV10 back end in the proposed mode (`RETROGL_NV10=ratio`, S6's
arm D, `../icd0108s6/`) with the classifier's **program memo** off (`RETROGL_NV10MEMO=0`, arm O) and on
(`=1`, arm M), on ONE DLL.

**Nothing here has touched `.124`. NOT RUN ON SILICON.** The step was written and then dry-run on the dev
host, with HOME set to an empty scratch folder (`dryrun.txt`, ending `DRY RUN OK`). **It is not armed:
there is no `READY` file here.** A real run refuses without one.

## The question, and the estimate

S6 measured the ratio mode at **8.418 fps** against ARB's 12.081 (ratio 8.4 fps; 11.5 without specular, so
the specular pass costs about 31 ms a frame). Its profile of that mode (`../icd0108s6/prof_d.txt`, 156,397
samples) puts most of that cost in the generic vertex, clip and emit path: the specular pass adds about 46 %
more vertices and indices. Nothing in that path is specular-only.

Two functions in that profile are NV10-only, and they cost something on every draw whatever it draws:

| function | samples | share |
|---|---|---|
| `fxnvClassify` | 3,562 | 2.28 % |
| `fxnvm_mark_read` | 1,076 | 0.69 % |
| **together** | **4,638** | **2.97 %** |

DOOM 3 sets the combiner program before every pass, so the classifier's serial moves on every draw. The
serial+mask fast path therefore never answers. In each S6 run, **4.33 M lookups found 4 misses**, and every
one of those lookups walked the liveness, built the 36-word key and hashed it: about 1.8 µs a classify
(2.97 % of the busy time over 4.33 M calls).

**The lever (fork `retro3dfx-0111-nv10memo` `8d2970f`, `fxnvmatch.h`):**
- The memo keeps 16 entries. Each is a program (its stages and final combiner, without constants or serial)
  plus a mask, and it names a cache slot and that slot's generation.
- A cache entry's generation is bumped on every write of the entry, in both modes.
- A memo answers only while its entry still holds the key it was made for. So its answer is the key path's
  answer, exactly.
- It is behind `RETROGL_NV10MEMO`, default **off**. Off, the classifier is 0.1.108-int's, and the memo's
  code is never entered.

On the host (`tests/native/harness/icd_nvmemo_real.c`), a classify of DOOM 3's five-pass stream costs
**145.5 ns off and about 20 ns on**. The box is far slower, so the ratio matters more than the numbers:
- the memo removes the key build and hash, about 1.5 of the 1.8 µs;
- it costs a program compare, about 0.2-0.4 µs;
- **the model gives +2 to +3 % fps** (8.42 to about 8.64).

This is a model, not a measurement. It is the reason the decision below asks for +1.5 %.

Rejected for this step:
- **Guard-band clipping** (`_clip_tri_4`, 2.7 %, and the clip path around it, about 5.4 % in all) changes
  which pixels are drawn at the screen edges, so the pictures would no longer be equal. It is the next
  candidate.
- **The LFB read-back** is DOOM 3's own `_currentRender` copy, and the ARB path makes it too.
- **Reusing the transform across passes** gained nothing when it was measured before.

## The ICD

| | file | md5 | what it is |
|---|---|---|---|
| the step's ICD | `opengl32_retail_v0.1.111-nv10memo_3dd4688d.dll` (not committed, `.gitignore`) | `3dd4688d4a49ec6c8cd3cdf43d1fac71` | fork `retro3dfx-0111-nv10memo` at `8d2970f` (on 0.1.108-int `15a6742`), 3,063,372 B, tag `[voodoo-cleanroom 0.1.111-nv10memo]`. With `RETROGL_NV10MEMO` unset or 0 it is 0.1.108-int's ICD |
| put back | `../../perf_1219/icd0100/opengl32_retail_v0.1.100.dll` (tracked) | `aa5b20e20f4d8e4e973c2073b158aa31` | the box's own system ICD |

- **The build.** It was built by hand from `git archive 8d2970f`, in a scratch copy, with
  `build-mesafx-retail.sh`'s steps. The main `voodoo-cleanroom/out/` was not written.
- **The archive.** `~/.retro-fleet/v5-builds/icd0111nv10memo/` holds the DLL, `MD5SUMS`, a `README.txt`
  and `dllcheck.txt`.
- **What `dllcheck.txt` found against 0.1.108-int `2a627af5`:**
  - the 195 imports and the 966 exports are the same;
  - no SSE2 function;
  - no function gained an `fldcw` or `ldmxcsr`;
  - 7 functions differ: `fxnvClassify`, `fxnvInstall` and `fxnvDestroy`, and four whose only change is
    their layout.
- **The DLL check.** `run_step.sh` checks the DLL's full md5 and its tag before anything else runs. It
  checks the md5 again right after every look at the box (`di_ok`).
- **Fetching the DLL.** When the DLL is not here, it is copied in from `$MEMO_ARCHIVE`, and only when that
  archive's `MD5SUMS` names it with that md5. `MD5SUMS` here lists the DLL first.

`V56K_ALLOW_ICD_DOWNGRADE` is never set. The bench reads `0.1.111-nv10memo` as None, so its downgrade guard
never compares it. `icdpick_memo.py` replays every `stage_icd` call of every piece through the bench's own
code and checks that.

## The arms

Every cell is `doom3:retrogl` 640x480x32, cfg 5 (4 chips, no AA), vsync off, `--max-run 1800`,
`image_useNormalCompression 1`, `RETROGL_NV10=ratio`, `r_renderer nv10` and `r_skipSpecular 0`.
`mkcells_memo.py` writes `cells_memo.json` and `pieces_memo.txt`, and `--check` checks them.

| arm | `RETROGL_NV10MEMO` | what it is |
|---|---|---|
| O | 0 | the memo off: S6's arm D |
| M | 1 | the memo on |
| W | 0 | the warm-up, O's knobs: not a result |
| Q | 1 | M under `RETROGL_PROF=C:\RETRO_AGENT\cr\prof_memo_m.txt`, `RETROGL_PROF_FRAME=1000`: not a result |

The order is **`d3_warm`, then `o1 m1 m2 o2 o3 m3 m4 o4` (ABBA twice, 4 runs an arm), the pictures, then
`m_prof`**. `NO_PROF=1` skips `m_prof`.

**The pictures** come from `d3shots_memo.py`, with 0.1.111-nv10memo as the system ICD, read back. These
are DOOM 3's own screenshots at demo1 frames 300, 900, 1500, 1800 and 2100, S6's frames.
- They are taken for O (`o`), then M (`m`), then O again (`o2`). The second O is the control for
  run-to-run noise.
- There is no fbshot. The memo cannot change a colour, and S6 already took the colour table of this mode.

## What the step does, in order

It is S6's step with S6's safety net, unchanged (`../icd0108s6/README.md`, "What the step does").

1. **The host-side refusals.** The step refuses while S6's step or C36's runs.
2. **Nobody at the box.** Two idle looks in a row, then one look before every piece.
3. **The box as found.** `box_state.py`, `local_glides_oos.py`, `kmd_state.py`, and `d3cfg.py get` for
   both cvars.
4. **The hold.** 300 min, refreshed before every step.
5. **The nine timed pieces.** The warm-up safe-reboots (the one clean cfg 5 boot), and the other pieces
   are `--no-reboot`. The ICD log is fetched after each piece, then redacted, and a probe follows each O
   and M piece.
6. **The pictures** O, M, O2.
7. **The profile.**
8. **The put-back**, then `icdprof.py --top 200` and `memosum.py`.

**About 1 h 35 min** (1 h 29 min with `NO_PROF=1`):

| part | time |
|---|---|
| preflight | ~2 min |
| warm-up with its reboot | ~10 min |
| each timed cell | ~6 min, ~48 min for eight |
| the pictures | ~22 min |
| the profile | ~6 min |
| the put-back | ~5 min |

## What PASS means (written before any run)

`memosum.py` decides from what `run_step.sh` fetched. Its docstring is the rule, and `--selftest` proves
it on three synthetic sets built from S6's real `.124` data: a PASS, a NO-GO and a set between the two.
It also plants 15 faults and checks that each one is named.

**PROBLEMS** make the run INVALID (`RESULT: INVALID`, exit 1):
- A timed cell or the warm-up is missing or not `ok`.
- A row is not on this DLL (`3dd4688d`, `0.1.111-nv10memo`), or not over glide d2c099dc.
- A row is not 640x480x32 at cfg 5 on 4 chips.
- demo1 did not run 2148 frames, or a row's fps is not its log's.
- A row's `[env]` tag does not carry `RETROGL_NV10=ratio` and its arm's `RETROGL_NV10MEMO`.
- DOOM 3 is not on NV10.
- An ICD log is missing, or is not `mode ratio`.
- A cell's **`nv10 memo:` line** is missing, is not exactly its arm's value, or says `[unknown value`.
- A timed cell has no `nv10 totals:` or no `nv10 memo totals:` line: its close was forced.
- An O cell's memo answered, made or found stale any memo. The switch off must be 0.1.108-int's classifier.
- A picture run is not on this build, its arm, NV10 and combiner draws.
- The kernel pair changed.

**ANSWER NOTES** mean the data is whole and the answer is not a pass:
1. **The same work.** The counters checked are draws under combiners, spec, colour, lookups, P4 drawn,
   culled calls and P5 runs skipped.
   - M's mean of each must sit inside O's own range, widened by 0.1 %. S6's three D runs differ by up to
     0.05 %, because demo timing changes a few hundred draws.
   - unknown, to-software and other must be 0.
   - No M run may have more classifier misses than O's most.
2. **The memo engaged.** Every M run's memo answers at least 99 % of its lookups. On the host stream it
   answers all but 11 of 96,268.
3. **The pictures.** M-specific pixels are those where m differs from BOTH o and o2, less those where o
   and o2 differ: C36's computation. The step wants **0 px at every frame**.
   - A frame is not judged when o and o2 differ in more than 1,000 px.
   - A frame that is missing, not 640x480, or black is a note.
4. **The speed.** gain = mean M / mean O - 1, over 4 runs an arm.

**DECISION:**
- **PASS** when the run is VALID, there are no notes, the gain is **at least +1.5 %**, and **every M run is
  above O's median**.
- **NO-GO** when the run is VALID and the gain is **under +1.0 %**. The classifier's 3 % does not reach the
  frame rate: keep `RETROGL_NV10MEMO` off and go to the clip path.
- **NOT PASSED** otherwise, with the reasons printed.

These are reported and never judged: the warm-up's and `m_prof`'s fps, and `m_prof`'s `fxnvClassify` and
`fxnvm_mark_read` shares against S6's 2.28 % and 0.69 %.

## Arming it

    cd <a checkout that has this folder>     # master, once it has landed
    touch voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/READY
    setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/run_step.sh \
      > voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/run_step_$(date +%m%d_%H%M%S).log 2>&1 < /dev/null &

`READY` is `.gitignore`d and never committed. The log is dated so that a second launch cannot truncate an
earlier run's log. Exit 0 means three things:
- the step ran whole;
- the box went back as found;
- `memosum.py` said `RESULT: VALID`, whether the decision was PASS, NOT PASSED or NO-GO.

## The restore

`put_back` is S6's (`../icd0108s6/README.md`, "The restore"). It runs on every ending:
1. `games_gone.py --mine doom3.exe`, then one `boxbusy.py` look.
2. `restore_icd.py` puts 0.1.100 `aa5b20e2` back in system32 and in each game-local copy, read back.
3. `d3cfg.py key`, which never prints the key.
4. `d3cfg.py put` for `r_renderer` and `r_skipSpecular`, as found. Every cell's `+set` is archived at a
   clean quit.
5. `box_state.py`, `local_glides_oos.py` and `kmd_state.py` are read and compared.

The hold is released by name when the box is as found, and otherwise kept for 720 min as `NOT PUT BACK`.

By hand, once nobody is using the box:

    python3 scripts/fleet/boxbusy.py 192.168.1.124 --wait 43200 --every 180
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/games_gone.py --host 192.168.1.124 --mine none
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py \
      --icd voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll --want aa5b20e2 --local
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/d3cfg.py key
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/d3cfg.py put <r_renderer in d3cfg_before.txt>
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/d3cfg.py put <r_skipSpecular in d3cfg_before.txt> --cvar r_skipSpecular
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate/box_state.py
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/gatebox.py release --by "nv10memo/run_step.sh pid <pid>"

**The CD key.** This step never prints or copies `base\doomkey`. DOOM 3's `guid set to` line is redacted in
every file a piece or a picture run wrote, right after it and again at the end.

## The dry run

    bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/checks/dryrun.sh

This runs `run_step.sh` with `DRY_RUN=1` and HOME set to an empty scratch folder. Nothing contacts the box
and no hold is written. It checks:
- every piece, planned through `v56k_aa_round.py --dry-run` under the network/process guard;
- the stage replay (`icdpick_memo.py`), and its refusal of `V56K_ALLOW_ICD_DOWNGRADE=1`;
- the selftests of `d3shots_memo.py` (11 simulated runs), `d3cfg.py`, `memosum.py`, `games_gone.py` and
  `boxbusy.py`;
- `icdprof.py` on a real DOOM 3 profile;
- the redaction;
- `end_hold`, both ways;
- `put_back` on stub tools (17 cases).

Its output is `dryrun.txt` (2026-12-25: `DRY RUN OK`). `tests/python/test_nv10memo_step.py` pins the plan,
the DLL, the refusal without `READY`, the recorded dry run and `MD5SUMS`.
`tests/python/test_icd_nvmemo_real.py` runs the fork's own `fxnvmatch.h` in a native harness against its
base and seven mutants.

## Files

| file | what |
|---|---|
| `run_step.sh` | the step |
| `mkcells_memo.py`, `cells_memo.json`, `pieces_memo.txt` | the plan |
| `icdpick_memo.py` | the stage replay and the downgrade guard check |
| `d3shots_memo.py` | the picture runs |
| `d3cfg.py` | DoomConfig's `r_renderer` / `r_skipSpecular` lines and the CD key check |
| `memosum.py` | the answer: the decision rule and its selftest |
| `checks/dryrun.sh`, `dryrun.txt` | the dry run and its recorded output |
| `MD5SUMS` | the DLL first, then every committed file |
