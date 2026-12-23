# ICD 0.1.105 release on `.124` - gate RUN 2026-12-22 16:50-21:04: NOT PASSED, with no driver regression found (clean-room lane)

**0.1.105 is 0.1.104 with the three candidates that passed or were proven on the host since: TEXROUND,
D3PALSSE and COMPACT2.** Each has its own switch, on by default. The DLL is built and checked on the host.
The `.124` gate in this folder decides whether it replaces 0.1.100/0.1.104. An adversarial review found
two major and seven minor problems before it ran; all are fixed ([The review](#the-review-2026-12-22)).

**It ran and did not pass, and no cell that ran undisturbed shows 0.1.105 slower or wrong**
([Result](#result-2026-12-22-2104)). Three causes:
- DOOM 3 lost its CD key, not frames to the driver. Its three rounds ran again behind a key guard in
  [`../../perf_1222/icd0105_d3redo`](../../perf_1222/icd0105_d3redo/README.md) (21:04-21:57) and **pass**:
  0.1.105 is **2.42 % faster** than 0.1.104 in DOOM 3, in every cell, and COMPACT2 alone is worth
  +1.66 %. With them, 14 of the 16 criteria pass.
- One RtCW run stalled. *(Corrected 2026-12-23: it did not. Its frame records were read from the wrong
  window, which held the map load; re-aligned to the game's clock it ran 106.00 fps, and RtCW passes,
  +0.25 % - `../../perf_1222/icd0105_d3redo/reread_1223_summary.txt`. That makes 15 of 16.)*
- Counter-Strike ran 22-32 % slower for the rest of the boot after Serious Sam was force-killed.

## What 0.1.105 is

| switch (on unless `0` or an off word) | what it does | evidence for the candidate | fork sources |
|---|---|---|---|
| `RETROGL_TEXROUND` | a 16-bit texel (565/4444/1555) is stored as the code nearest its source under the TMU's MSB replication, not truncated | [`../icd0105tr`](../icd0105tr/README.md): gate PASSED - Quake III's 16-bit-texture frames 2.1-3.3 dB closer to the 32-bit-texture reference, equal speed | `54b8096` (its tag `088f007` not used) |
| `RETROGL_D3PALSSE` | DOOM 3's DOT3 palettes built four entries at a time with SSE1/MMX, bit-exact to `fxd3pal.h`; only where CPUID reports SSE | [`../icd0105_d3sse`](../icd0105_d3sse/README.md): gate PASSED - DOOM 3 640x480x32 +0.69 %, faster in every cell; palette code 1.52 % -> 0.71 % of the samples; 627,045 of 746,857 palettes built with SSE | `23cec7e` (its tag `3e1020c` not used) |
| `RETROGL_COMPACT2` | `glDrawElements` compaction in fewer passes, the same draws byte for byte | [`../icd0105_compact2`](../icd0105_compact2/README.md): host proof only (model-checked counters, real-Mesa streams against 0.1.104's); **never run on the card** | `a3ae636`, `e4ab146`, `75bdf70` (its tag `472d311` not used) |

`retro3dfx-0105-xstrips` is **not** in the release.

## The fork: `voidsstr/retro3dfx-gl` branch `retro3dfx-0105` (on `origin` at `b42ed8d`)

On `origin/retro3dfx-0104` `372aa8a` (0.1.104), worktree `voodoo-cleanroom/build/cand-0105/build/retro3dfx-gl`
(gitignored), source commits only, no candidate build tag:

| commit | what |
|---|---|
| `13a3694` | merge `54b8096` (TEXROUND sources) |
| `a9981a0` | merge `23cec7e` (D3PALSSE sources) |
| `fe42fab` | merge `e4ab146` (COMPACT2 `a3ae636` + `e4ab146`) |
| `f2bf8de` | cherry-pick of `75bdf70` (COMPACT2's counter of thrown-away numberings; it sits on the candidate's tag, so it could not be merged without the tag). Same `git patch-id` as `75bdf70` |
| `01a3850` | the three switches declared in `fxcaps.h` (`RETROGL_CAP:<VAR>=0`, `=1`, `DEFAULT=1`), as the candidates read them |
| `b42ed8d` | the 0.1.105 build tag (only `fxdd.c`'s tag line: `[voodoo-cleanroom 0.1.105]`) |

`retro3dfx-0105` (`b42ed8d`) and `retro3dfx-0105-compact2` (`75bdf70`) are both on `origin` (checked
2026-12-22 21:10; review finding 7 done), so the build this gate names can be rebuilt from published sources.

## The build

- **`opengl32_retail_v0.1.105_a73eb2b5.dll`**: md5 `a73eb2b53d134e16d83e492016f6dbf2`, 2,940,243 B, from
  the release worktree with the retail build script, no `DRVSUFFIX` (543 compiler warnings). It is not
  committed and lives on the dev host only (`MD5SUMS`).
- **Imports: identical to 0.1.104's** (`objdump -p`): 195 entries - GDI32 17, glide3x 67, KERNEL32 43,
  msvcrt 52, USER32 16.
- **No SSE2** (`objdump -d`, both DLLs): 0 instructions, so `.124`'s Athlon XP (SSE1 + 3DNow!, no SSE2) can
  run it. New SIMD is SSE1/MMX only: `prefetcht0` 1 -> 5, `cvttps2pi` 0 -> 6, `cvtpi2ps` 0 -> 2,
  `packssdw` 0 -> 2, `punpcklwd` 0 -> 2, `emms` 5 -> 7, `addps` +7, `mulps` +10, `shufps` +11.
- **Each candidate's hot functions are machine-code identical to that candidate's own DLL**
  (`d5f799ba`, `68ab24f1`, `aef9f5ec`): the release runs the code each candidate was judged on.

## Host tests

- **New after the review: `tests/python/test_icd0105_gate.py`** (72 tests, about 20 s). It runs, on the host
  only: `gatesum.py` on the 32 synthetic gate folders; `run_gate.sh` in a scratch repo with a recorder for
  `python3`; `d3frames.py` over a fake `d3shots_tl.py`; `gatebox.py`'s hold, release and alive. Each test
  also shows what the reviewed file did ([The review](#the-review-2026-12-22)). It needs the four gate
  DLLs for the `run_gate.sh` tests and skips them loudly without them.
- **New: `tests/python/test_icd_0105_release_source.py`** (12 tests). It checks:
  - the release branch's history, and that its tree equals the three candidates' sources merged over 0.1.104;
  - the switches commit and the tag commit touch only what they say;
  - the DLL names 0.1.105 and declares the three switches;
  - imports equal 0.1.104's, and no SSE2 (with a classifier self-check);
  - the candidates' functions are byte-identical to their DLLs;
  - `MD5SUMS`.
- **Edited: `tests/python/test_icd_caps_source.py`**: three `PARSERS` rows (TEXROUND and COMPACT2 through
  `fxdm_onoff`; D3PALSSE through `fxd3s_mode` in `fxd3psse.h`).
- **With the clones as they are now** (`tests/run_all.sh`'s compile line, `pytest -p no:cacheprovider`):
  - native `tests/native/test_icd_*.c`: 19 of 19;
  - `tests/python/test_icd*.py`: 809 passed, 1 skipped. The skip is the main-tree pending-pin check, which
    a worktree cannot make.
- **Pointed at the release worktree**, where a test supports it:
  - native: 19 of 19;
  - Python: 796 passed, 1 failed, 1 skipped (run before the new file existed). The failure is
    `test_the_pin_is_the_forks_fxcaps_byte_for_byte`: `tests/native/fxcaps_pin.h` is still 0.1.104's.
  - With the release's `fxcaps.h` as the pin (simulated in scratch): the caps and panel tests read
    112 passed, 1 skipped, and native `test_3dfxctl_logic` 39 of 39.
- **The candidates' own tests pass against the release tree.** One caveat: `test_icd_compact2_source.py` and
  `test_icd_compact2_real_mesa.py` read COMPACT2 from its candidate branch in the shared object store, not
  from `retro3dfx-0105`.
- **Mutation checks (each planted in a scratch copy, seen to fail, restored):**
  - the `PARSERS` rows: 5 mutants (a wrong value, a missing DEFAULT, a renamed reader, a missing row, a
    misspelt word);
  - the new test's history checks, against 9 planted fork chains: the candidate tag merged instead of its
    sources, an evil merge, a switches commit that touches `fxapi.c`, a dropped `DEFAULT` marker, a tag
    commit that touches `fxsetup.c`, XSTRIPS merged, the picked counter commit changed by whitespace and
    by one token - each fails 2 to 4 of the 12 tests. The control is the same chain re-made with
    identical trees and new SHAs: only the commit-identity test fails, as it must;
  - the new test's DLL checks: 8 mutants - the TEXROUND and COMPACT2 candidate DLLs and 0.1.104's in place
    of the release, one SSE2 opcode (`movss` -> `movsd`), one renamed import, a file name without its md5,
    and an `MD5SUMS` that is wrong or does not name the DLL.

## The gate (`run_gate.sh`; verdict `gatesum.py` -> `summary.txt`)

**What it does:**
- **Before:** checks every DLL's md5, then finds which of two states the box is in (`box_state.py`,
  read-only, for each in turn; `local_glides.py`: no glide3x.dll beside any game):
  - A, as the 0.1.104 and d3sse gates leave it: system ICD and the games' `retrogl.dll` 0.1.100 `aa5b20e2`,
    system32 Glide 094g `d2c099dc`;
  - B, as `../deploy0104` leaves it (its queue runs it last): 0.1.104 `c8a1f86d` there, 094i `877684c2` in
    system32.
  - The one found is the one put back; `box_state_before.txt` ends with its `BASELINE:` line. In neither,
    the gate does not run.
- **Autodeploy hold:** under the gate's own holder name (`icd0105/run_gate.sh pid <pid>`, through
  `gatebox.py hold`), refreshed for 240 min before every step, released at the end by that name only
  (`gatebox.py release --by`). A hold expires by itself, and the `deployhold.py` CLI's `release` removes
  whatever hold is there. Another job's live hold is left alone: before the start the gate then does not
  run; before a step, it stops there.
- **Boot:** ONE clean cfg 5 boot through `v56k_aa_round.py`.
- **Arms:** our h5 Glide 094i `877684c2` beside every game (`V56K_CLEANROOM_GLIDE`).
  - r: 0.1.105 as built;
  - c: r with `RETROGL_COMPACT2=0`;
  - t: r with `RETROGL_TEXROUND=0`;
  - o: 0.1.104 `c8a1f86d`.
- **Order:** the bench stages one ICD per process, so the arms alternate by round, r o r, A B B A per title.
- **Board checks:** after every Quake III shot and every DOOM 3 frames run, `gatebox.py alive` asks the
  agent for a PING and the board for Glide - `v56k_bench.agent_alive` and `board_alive` (glideprobe
  `--noopen` on system32's Glide), the bench's own checks. `trishot.py` and `d3shots_tl.py` make none.
  - A wedged board or a dead agent stops the gate there, and so does a shot or frames run that did not
    exit 0.
  - glideprobe giving no verdict is logged and the gate goes on, as the bench does.
  - Every answer is in `alive.txt`.
- **After:** puts the box back exactly as found, at the end and from the EXIT trap, then releases its hold:
  - every 094i copy it left beside a game is removed;
  - `restore_icd.py --local` puts back the baseline's ICD (`FOUND_DLL`);
  - `box_state.py` and `local_glides.py` read the box afterwards.

| step | what | cells |
|---|---|---|
| 1 | Quake III 1024x768 16 and 32 bpp (compression off), Quake II 1024x768x32, RtCW 1024x768x16 (each timed run with frame records: demo-body fps) | `main_105a` (the boot), `main_104`, `main_105b`: 4 r + 4 o per title |
| 2 | Quake III pictures, frame 300 frozen, no HUD, `vcrctl fbshot --clut` x2 (`trishot.py`); the board checked after each | r32 o32 o32b r32b, r16 o16 t16 t16b o16b r16b |
| 3 | DOOM 3 640x480x32, `image_useNormalCompression 1`, ~5 min a run | `doom3_105a` (r1 c1), `doom3_104` (o1 o2), `doom3_105b` (c2 r2, then `d3_proof`: untimed, profiled, so DOOM 3 gets 60 s to exit and the ICD's totals reach the log) |
| 4 | DOOM 3 frames, COMPACT2 on vs off: seven screenshots of `demo1` a run (`d3frames.py` = `d3shots_tl.py` writing here; it exits 1 unless all seven were saved and the staged Glide is gone); the board checked after each | on1 off1 off2 on2 |
| 5 | CS 1.6 and Serious Sam TSE 1024x768x32 through the SYSTEM ICD (`restore_icd.py` before each round). CS warms up 3-4 times a round (its fps climbs with run order) | `sys_105a`, `sys_104`, `sys_105b`: CS 4 r + 4 o, TSE 2 + 2 |

C:\retrogl.log is cleared before, and fetched after, every round, every shot and every frame run.

About 2.6 h (158 min; the board checks add about 3):

| step | minutes |
|---|---|
| boot | 5 |
| main rounds | 30 |
| shots | 12, +2 for the board checks |
| DOOM 3 speed | 50 |
| DOOM 3 frames | 16, +1 |
| CS + TSE | 40 |
| restore | 2 |

A step that does not finish ends the gate, which then restores the box: a round that fails, a shot or
frames run that exits non-zero, a wedged board, a dead agent, or a hold that cannot be refreshed. **After a
wedge, the next job on `.124` must start from a clean boot** (a `v56k_aa_round.py` round with a reboot
does; the gate itself reboots nothing).

**Criteria.** One PASS / FAIL / NO VERDICT line each. The exact rules are in `gatesum.py`'s docstring.
- **speed, per title:** mean(r) / mean(o) - 1 >= -noise, where noise is the larger arm spread.
  - An arm whose spread is beyond the title's ceiling gives NO VERDICT, never a wider allowance (finding 2).
  - The ceilings come from the spreads measured on `.124` in the `perf_12*` gates. They sit above every
    arm measured there, except RtCW's own fps, which is a fallback:

    | title | ceiling | measured |
    |---|---|---|
    | Quake III 16 / 32 bpp, Quake II | 1 % | at most 0.58 %, 0.00 %, 0.29 % |
    | RtCW, demo-body fps | 2 % | 1.0 % over 14 runs |
    | RtCW, the game's own fps (a run without frame records) | 5 % | 4.2 % in `../rtmodes`, up to 19.9 % in earlier gates |
    | CS 1.6 | 3 % | 0.89-1.83 % after warm-up |
    | Serious Sam TSE | 3 % | 2.34 % |
    | DOOM 3 | 1 % | 0.28 % |

  - RtCW uses demo-body fps.
  - A CS round still warming up gives NO VERDICT.
- **doom3 pairs:** r against its c partner, noise = the larger of the r and c spreads (finding 5).
  - PASS: COMPACT2 faster beyond the noise in both pairs.
  - FAIL: slower beyond it in either.
  - NO VERDICT: a pair within the noise, a pair missing, or an arm beyond the 1 % ceiling.
- **cells:** each cell ran on its arm's ICD md5 and on 094i, and its game log names the right build.
  - In the lanes whose logs print GL_VERSION, a log that names no build is a problem (finding 3). These are
    Quake III, Quake II, RtCW and DOOM 3: every ok cell of theirs in `perf_12*` names one, except RtCW runs
    on the vendor ICD.
  - CS 1.6's and TSE's logs never name one.
- **icd log:** each process's switch lines are its arm's.
  - Main and DOOM 3 rounds keep only their last process, because those lanes delete the log each run.
  - CS and TSE keep every process, matched by exe.
- **pictures**, judged in rows against the frame's measured run-to-run noise of 3 rows
  (`../../perf_1220/trilist`):
  - 32 bpp: r = o;
  - 16 bpp: r != o (the positive control);
  - 16 bpp: t = o;
  - a repeat beyond the noise gives NO VERDICT, never a wider allowance.
- **compact2 on the card** (new, required; finding 5). Every process the ICD logs keep is read with its
  arm: each main and DOOM 3 round's last, every CS and TSE process, every shot and frames run.
  - FAIL if a c or o process prints `compact2 totals`.
  - FAIL if an r or t process that ended a GL context printed `tnl compact totals` and no
    `compact2 totals`, or ran with `RETROGL_TNL_COMPACT=0`.
  - FAIL if its one-pass and chunk-by-chunk counts do not add up to its gathered draws. In
    `t_array_api.c` every gathered draw is counted in exactly one of the two.
  - PASS when at least one process drew gathers from COMPACT2's one pass.
  - NO VERDICT otherwise: nothing gathered, every gather numbered chunk by chunk, or closed by force.
  - The counters are process-wide and printed at the end of every context, so each process's LAST line of
    each kind is its total. DOOM 3 ends three contexts, the first two at 0.
- **doom3 frames.** Every run must be whole, or the criterion gives NO VERDICT, and that decides
  (finding 1). A whole run has:
  - seven frames, `640x480_0` to `_6`;
  - a log naming the 0.1.105 system ICD and saying the staged Glide is gone;
  - a console log naming 0.1.105;
  - an ICD log of its arm's: COMPACT2 on for on1 and on2, `=0` for off1 and off2.

  Then the frames are judged:
  - A frame both arms repeat exactly must be identical across them (FAIL if not).
  - "Beyond spread" on a drifting frame is listed to look at, not a FAIL. With two runs per arm it happens
    about 2 times in 3 with nothing changed.
  - Only "no frame repeats exactly in both arms" leaves the gate to the other criteria.
- **doom3 exit** (informational): `d3_proof`'s last `compact2 totals` and `d3palsse totals` lines.
- **box restored:** as the gate found it, in whichever baseline that was.

The gate PASSES only when every deciding criterion is PASS.

**Validated without the box (2026-12-22, after the review):**
- `bash -n run_gate.sh`.
- `gatesum.py --plan`: PLAN OK, 9 rounds, 79 cells.
- Before the review: `v56k_aa_round.py --dry-run` on all nine cells files, rc 0 each, with the bench argv
  read. The review changed no cells file.
- The six lanes instantiated on the host. The bench reads both DLLs' versions, and its downgrade guard needs
  `V56K_ALLOW_ICD_DOWNGRADE=1` exactly where the script sets it.
- **`gatesum.py` on 32 synthetic gate folders** (`checks/runsyn.py`; the folders are built by
  `checks/mksyn.py`). The formats are real:
  - the rtmodes runs' frame records and game lines;
  - the release source's totals lines (`fxapi.c`), as often as it prints them;
  - DOOM 3's three contexts;
  - TSE's ~1,800 gathers a process (`../icd0104`);
  - the frames runs mostly closed by force (`../../perf_1220/trilist`).

  Every case gives its expected verdicts (table in `runsyn.py`):
  - **all good, in either baseline:** every criterion PASS;
  - **tolerated, gate PASS:** 2 noise rows; DOOM 3 frames that never repeat; RtCW without frame records;
    `d3_proof` killed by force;
  - **NOT PASSED on the right criterion:**
    - the reviewer's four: no frames run; the off runs on COMPACT2; one disturbed 0.1.104 run; untagged
      logs;
    - a frames run one frame short;
    - DOOM 3 pairs: one faster and one slower, both within the noise; both faster, one of them within
      it; slower beyond it;
    - one RtCW game fps 10 % low;
    - COMPACT2's totals missing where it is on, printed where it is off, not adding up, all chunked, or
      never written;
    - the first validation's planted faults.
  - **The reviewed `gatesum.py` (`checks/gatesum.pre-review.txt`) PASSES 12 of these** that must not pass:
    `nod3`, `offon`, `d3short`, `outlier`, `rtgamewide`, `notag`, `c2missing`, `c2off`, `c2sum`,
    `c2chunked`, `c2quiet`, `d3pairtiny`.
- **`run_gate.sh` run for real in a scratch repo**, with every `python3` it starts replaced by a recorder
  (`tests/python/test_icd0105_gate.py`):
  - a full run holds before every step and checks the board after all 14 shots and frames runs, then
    restores and releases by its own name, last;
  - a wedge after the third shot, a shot or a frames run exiting 1, or a refused hold refresh before
    `main_105b` stops it there, and the box is still put back;
  - a board check with no verdict goes on;
  - baseline B is found and put back;
  - neither baseline, or another job's hold at the start: nothing is touched;
  - SIGTERM mid-round: the EXIT trap restores and releases.

  The reviewed gate, on the same recorder:
  - never checked the board;
  - ran every later step after a failed shot and exited 0;
  - released whatever hold was there;
  - refused to run in baseline B.
- **`d3frames.py` over a fake `d3shots_tl.py`:** exit 0 only with all seven frames of this run and the
  Glide gone. Six frames, an earlier run's frames, or the Glide left behind give exit 1. The reviewed one
  exited 0 on six frames.
- **`gatebox.py`:**
  - `hold` and `release` were run on a scratch hold folder, including a hold written by the CLI's
    "deployhold.py (user)";
  - `alive` was given fake probes for all four outcomes.
- **Mutation check: `checks/mutate.py`** plants 30 faults, each one fix undone or a reviewed file whole, in
  scratch copies. The test file catches every one, and passes with none.

## Result (2026-12-22 21:04)

`summary.txt` (gatesum.py): **GATE: NOT PASSED - 5 of 16 required criteria are not PASS.** One boot,
16:50-21:04.

| criterion | verdict | what the runs say |
|---|---|---|
| speed Quake III 16 bpp | PASS | 158.68 against 158.25 fps (+0.27 %, noise 0.89 %) |
| speed Quake III 32 bpp | PASS | 122.33 = 122.33 (the frame cap) |
| speed Quake II 32 bpp | PASS | 173.50 against 172.98 fps (+0.30 %), 0.1.105 faster in every cell |
| speed RtCW 16 bpp, demo-body fps | NO VERDICT (PASS on the 2026-12-23 re-read, +0.25 %) | one 0.1.104 run (`rt16_o4`) stalled inside the demo: body 45.97 fps, game 103.1. The other seven: 0.1.105 105.0-106.6, 0.1.104 105.2-105.9. The gate never widens its allowance for a disturbed run (review finding 2). *Corrected 2026-12-23: no stall - the frame after the map load took over 1 ms, so the window finder took an earlier load and the window held the loading screen. `gatesum.py` now checks the window against the game's clock (`RT_ALIGN_MAX`); `rt16_o4` reads 106.00, and 0.1.105 105.980 against 0.1.104 105.712 fps, +0.25 %* |
| speed Counter-Strike 1.6 32 bpp | NO VERDICT | two speed regimes in one boot (below): the same 0.1.105 DLL ran 130.1 and 130.5 fps at 20:26, then 88.5 and 93.4 at 20:55 |
| speed TSE | PASS | 53.11 against 53.20 fps (-0.17 %, noise 1.76 %) |
| speed DOOM 3, doom3 pairs | NO VERDICT | DOOM 3's CD key file was emptied at 17:38 ([`hang_diag`](hang_diag/README.md)); one 0.1.105 cell and no 0.1.104 cell measured |
| cells | FAIL | 74 of 79: the five DOOM 3 cells lost to the key |
| icd logs, timed rounds | PASS | every process on its arm's switches |
| pictures 32 bpp | PASS | 0.1.105 = 0.1.104 within the frame's own noise (one row, 97 px, which also differs between repeats) |
| pictures 16 bpp | PASS (both) | TEXROUND acts: 138-140 k px in 745-754 rows differ from 0.1.104, repeats 0. With `RETROGL_TEXROUND=0`, 0 px differ |
| compact2 on the card | PASS | **COMPACT2's first run on the card**: in DOOM 3, 1,177,240 of 1,182,738 gathered draws were drawn from the one pass's numbering, and in TSE 1,875 of 1,876. Every process's counts add up |
| doom3 frames, doom3 exit | PASS | frames 5 and 6 repeat exactly and are identical across the arms. At exit, D3PALSSE had built 627,366 of 747,253 palettes with SSE |
| box restored | PASS | as found |

**Counter-Strike's two regimes.** The same 0.1.105 DLL measured both. The slow regime started after
Serious Sam was force-killed, so the regime belongs to the box's state, not to an ICD:

| round | time | ICD | warm-ups | timed |
|---|---|---|---|---|
| `sys_105a` | 20:23-20:27 | 0.1.105 | 51.2, 109.8, 129.5, 130.2 | **130.5, 130.1** |
| *(Serious Sam TSE runs; both force-killed 10 s after WM_CLOSE, the last at 20:35:23)* | | | | |
| `sys_104` | 20:35-20:40 | 0.1.104 | 54.4, 81.1, 84.7 | 92.5, 97.1, 100.0, 101.0 (still climbing) |
| *(TSE again, two of three runs force-killed)* | | | | |
| `sys_105b` | 20:52-20:56 | 0.1.105 | 53.7, 79.8, 82.8 | 88.5, 93.4 (still climbing) |

- **Earlier gates show the same.**
  - In `perf_1220/ubcolor/gate`, Counter-Strike right after a round with five force-killed DOOM 3 runs
    climbed from 47.6 to 105.0. After four force-killed TSE runs it held about 80.
  - In `../icd0104`, Counter-Strike ran after a Quake III round that followed three force-killed DOOM 3
    runs. It ran fast: 54, 110, then 133-136.
- **Other titles:**
  - Quake III was not slowed (`../icd0104`: 152-157 fps before the kills, 156 after).
  - DOOM 3 was not slowed either.
  - RtCW ran lower after the kills in `../icd0105_xstrips`: 95.6-104.3 fps against 102.9-107.8 before.
- **The cause is not known.**
  - At 20:35 the kernel ring holds `engine reset (stale command FIFO)` and `stale command FIFO guard at
    Glide's unmap: RESET` for the killed process (`round_sys_104/ring_cfg5.txt`).
  - The game logs of a fast and a slow Counter-Strike run differ only in their numbers.
  - A diagnosis step is to follow. It runs Counter-Strike, then a force-killed TSE, then Counter-Strike
    again, with process, memory, display-mode and kernel-ring snapshots between.
- **For the gate:** Counter-Strike's verdict needs rounds in which no title before it was force-killed in
  that boot.

**What it means for 0.1.105.** It cannot pass without DOOM 3, RtCW and Counter-Strike verdicts.
- DOOM 3 came from the redo step, and passes (`../../perf_1222/icd0105_d3redo/summary.txt`).
- RtCW and Counter-Strike need rounds of their own, with Counter-Strike before anything that can be
  force-killed. Its rounds could also go in 0.1.106's gate, since 0.1.106 is 0.1.105 plus the quality fixes.

## Expected before the run (written 2026-12-22, before any cell ran)

- **Quake III 16/32, Quake II, CS 1.6: equal within noise.** TEXROUND acts only while textures load.
  D3PALSSE runs only in DOOM 3. COMPACT2 never acts in Quake III: every Quake III ICD log so far reads
  `0 gathered`.
- **RtCW 16 bpp:** equal within about 1 % (demo-body fps). COMPACT2 does not act there either: all six
  RtCW ICD logs in `perf_12*` read `0 gathered` (`../icd0105_xstrips/icdlog_rt.log`, `../../perf_1220/strips`,
  `../../perf_1219/cull`). The first version of this line said it might help; corrected before any cell ran.
- **TSE:** equal, or COMPACT2 slightly faster.
- **DOOM 3:** r faster than o (D3PALSSE alone measured +0.69 %) and r faster than c in both pairs.
  - COMPACT2 targets the 8.1 % of DOOM 3's samples in `tnl_compact_drawelements` (`../d3stk`). Its gain on
    the card is unknown.
  - DOOM 3's run spread was 0.11-0.28 % in the d3sse gate. **If COMPACT2's real gain is below that, the
    pairs give NO VERDICT and the gate does not pass on them:** COMPACT2's gain on the card is then not
    shown. (The rule written first, r > c in both pairs, was a coin toss there: it would fail about 3 times
    in 4 and pass 1 in 4 - review finding 5.)
- **Pictures:**
  - 32 bpp r = o, within 3 rows. 32-bit textures reach no 16-bit packer. This is an expectation, not
    something a gate has shown: the texround gate's "32 bpp" was the framebuffer over 16-bit textures.
  - 16 bpp r != o in hundreds of rows. The texround gate measured 18 % of the pixels.
  - t16 = o16.
- **DOOM 3 frames:** frames 5 and 6 (1800 and 2100 of `demo1`) repeat exactly, as in the trilist gate, and
  are identical across the arms. Frames 0 and 2 (300 and 900) may repeat too, as in perf_1217's reference.
  The rest drift.

## The review (2026-12-22)

An adversarial review of the gate before it ran. Each finding was checked against the code and, where
it claims a behaviour, reproduced on the host before it was fixed. None turned out wrong.

| # | finding | checked | fix |
|---|---|---|---|
| 1 | MAJOR - every `doom3 frames` NO VERDICT was non-deciding: no frames run at all, or the off runs on COMPACT2, gave GATE: PASS | reproduced (cases `nod3`, `offon`) | a run that is missing, short of its seven frames, or not its arm's decides; only "no frame repeats exactly in both arms" does not. `d3frames.py` exits 1 on a short run |
| 2 | MAJOR - speed's noise was the wider arm's spread, so one disturbed run widened the allowance | reproduced: in `outlier` (0.1.105 2.5 % slower, one 0.1.104 run 12 % low) the reviewed version said PASS, "+0.43 %, noise 13.54 %"; also `rtgamewide` on RtCW's own fps | a per-title spread ceiling: beyond it, NO VERDICT |
| 3 | minor - a game log naming no build passed | reproduced (`notag`) | a problem in the GL_VERSION lanes (Quake III, Quake II, RtCW, DOOM 3) |
| 4 | minor - a wedged board did not stop the gate | read: `trishot.py` and `d3shots_tl.py` never probe; the reviewed gate went on after a failed shot and exited 0 (recorder) | `gatebox.py alive` after every shot and frames run; stop on a wedge, a dead agent or a non-zero rc |
| 5 | minor - nothing deciding proved COMPACT2 ran on the card; the pairs were a coin toss | reproduced: the reviewed pairs rule FAILED +0.05/-0.05 % and PASSED +0.05/+0.15 % with an r spread of 0.10 % | required `compact2 on the card`; pairs NO VERDICT within the noise |
| 6 | minor - the 240-min hold may expire; the EXIT trap's `deployhold.py release` removes any hold | read (`deployhold.release` with no `by`) | the gate's own holder, refreshed before every step, `release --by` |
| 7 | minor - `retro3dfx-0105` and `retro3dfx-0105-compact2` are not on GitHub | confirmed from the clone's remote-tracking refs | the coordinator's: push both before the gate runs |
| 8 | minor - `FOUND_*` named state A only; `../deploy0104` running first leaves state B | reproduced: the reviewed gate refuses B (recorder) | either baseline, read-only detection; the one found is put back; the 094i caveat is in `gatesum.py`'s notes |
| 9 | minor - `test_icd_caps_source.py`'s new `PARSERS` rows run only against the clone (`088f007`); `fxcaps_pin.h` and `PENDING_ICD_PIN_REF` are still 0.1.104's | confirmed | the coordinator's, after the push |

Also found and fixed while fixing these:
- **`doom3 exit` read the FIRST totals line.** The reviewed version used `.search` over `d3_proof`'s
  lines. In a real DOOM 3 log that is the zero line of its first GL context, so a clean exit with COMPACT2
  working would have read "numbered 0" (NO VERDICT, informational). It and the new criterion read each
  kind's last line.
- **A FAIL in `doom3 frames` crashed `gatesum.py`** in this round's own first version: it returned a nested
  tuple. Caught by the synthetic `d3changed` case before anything ran.

## Open

- **The gate ran (above).** DOOM 3 passed in the redo step. RtCW and Counter-Strike are still open: both need runs in a boot with no forced kill before them.
- **The review's fixes met the card:**
  - the board check ran after every shot and frames run;
  - the hold was refreshed through four hours;
  - the seven-frame check read four full runs;
  - COMPACT2's counters were read from real ICD logs.
- **Counter-Strike's slow regime after a forced kill** is unexplained, and it is a driver-quality question
  in its own right: a player who kills a hung game would get a slower machine until the next boot.
- The fork branches are pushed (finding 7, done).
- **In baseline B** (094i in system32), a cell's `glide3x_md5` cannot tell the Glide beside the game from
  system32's. Only the ICD log's glide path shows which loaded, and only for the processes the logs keep.
  `gatesum.py` says so in its notes when it reads B.
- **The Quake III and Quake II timed cells' switch lines are proven only through their ICD md5.** Their
  lanes delete C:\retrogl.log every run, so only the round's last process (an RtCW cell) is read. The
  shots' own logs cover Quake III.
- **The exit totals need a clean exit.** A `d3_proof` closed by force gives NO VERDICT there, which does
  not decide the gate. `compact2 on the card` can still pass on any other process with COMPACT2 on that
  ends a GL context cleanly - TSE's, or a frames run (most of the trilist gate's were closed by force).
  If none does, it gives NO VERDICT and the gate does not pass.
- **The pin moves with the push** (finding 9, the coordinator's). `fxcaps_pin.h` should become the
  release's `fxcaps.h`, and `PENDING_ICD_PIN_REF` should become `origin/retro3dfx-0105`, only once
  `retro3dfx-0105` is on `origin`. Until then the q2once clone (at `088f007`, not an ancestor of the
  release) cannot judge the release's pin, and the new `PARSERS` rows are checked only against it.

## Files

**The gate:**
- `run_gate.sh`;
- `cells_{main,doom3,sys}_{105a,104,105b}.json`;
- `gatebox.py`: profiles and game-local Glides on the box, the board check (`alive`), the gate's
  autodeploy hold (`hold`, `release`);
- `d3frames.py`;
- `gatesum.py`.

**The review's checks** (`checks/`):
- `*.pre-review.txt`: the files as reviewed (`gatesum.py`, `run_gate.sh`, `gatebox.py`, `d3frames.py`, `README.md`), each copied before its first fix;
- `mksyn.py`: a synthetic gate folder, base or with faults;
- `runsyn.py`: every synthetic case through a `gatesum.py`, against its expected verdicts;
- `mutate.py`: the test file against 30 planted faults;
- the test: `tests/python/test_icd0105_gate.py`.

**The build:**
- `opengl32_retail_v0.1.105_a73eb2b5.dll`, not committed;
- `MD5SUMS`.

**Written by the gate when it runs:**
- `round_*/`, `round_*.log`;
- `icdlog_*.log`;
- `prof/`, `prof_*.txt`;
- `shots/`, `trishot_*.log`, `framecmp.txt`;
- `shots_d3/`, `d3frames_*.log`, `cmp_d3.txt`;
- `alive.txt`;
- `box_state_{before,after}.txt`, `local_glides_{before,after}.txt`, `glides_after.txt`;
- `gatesum.log`, `summary.txt`.
