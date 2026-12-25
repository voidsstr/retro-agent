# Lever D (call deferral) on `.124`, ICD candidate 0.1.108-defer: NOT RUN (built and dry-run on the host, 2026-12-24)

Clean-room lane. These are the two queue steps of `../../perf_1223/rtlevers/README.md` section 3.3. Step A
times the ICD candidate 0.1.108-defer with lever D off and on, and reads its counters, its frames, its
code layout and the byte slope of its two test knobs. Step B times the Glide side, P1's shadow-FIFO
Glide 094m, at five settings. It needs no new build.

**Nothing here has touched `.124`. NOT RUN ON SILICON.** Both steps were written and then dry-run on the
dev host, with HOME set to an empty scratch folder (`dryrun_a.txt` and `dryrun_b.txt`, each ending
`DRY RUN OK`). **Neither is armed: there is no `READY` file in `a/` or `b/`.** A real run refuses while
the box is in the NV10 S6a step's state (see "Before it runs").

The candidate's build, its host tests and its DOOM 3 runs under Wine are in `../icd0108/README.md`,
section "Lever D".

## The question

Lever D is `RETROGL_DEFER=<bytes>` (`interleave/README.md` "Build plan" D1, under `../../perf_1223/rtlevers/`).
With 940, the ICD holds each draw expected to send at least 1,880 B (about 26 triangles) at
`render_index` 0 in a delay line. It flushes that line at `fxRunPipeline`'s entry and before every other
Glide call the ICD makes. The model there expects RtCW 1024x768x16 to gain +1.6..+2.5 %, and Quake III
1024x768x16 +0.7..+1.2 % [I]. The steps ask five questions:

1. Does D gain that much on the card, cost nothing anywhere else and draw the same frames (A3-A6, A2)?
2. Does B's step 0 hold, so that B is worth building (A0)?
3. How much of a difference between two builds is code layout rather than the lever (A7)?
4. What does a clean byte cut buy on the card (A8, the two test knobs)?
5. On P1's Glide: what is c_u, the cost of an unfenced copy call, and what extra cost does mode 2 add at
   each cap (B1)?

Section 3.4 of the contract decides what each answer means. `defsum.py` prints those decisions.

## The arms

### The DLLs

None is committed (`.gitignore`). `MD5SUMS` lists C, L and GM.

| | file | md5 | what it is |
|---|---|---|---|
| C | `opengl32_retail_v0.1.108-defer_171734cf.dll` | `171734cf0ecc54e0d6f1af1066cc3512` | the candidate: fork `retro3dfx-0108-defer` at `736d51c` (413c1b2 + the review repair: glFlush makes what is held), tag `[voodoo-cleanroom 0.1.108-defer]`. It adds D, B's step-0 counters and the two test knobs, each off unless its environment variable is set |
| L | `opengl32_retail_v0.1.105_a73eb2b5.dll` | `a73eb2b53d134e16d83e492016f6dbf2` | A7's layout arm: ICD 0.1.105, the last ICD a gate measured whole |
| GM | `glide3x_h5_094m_shadow_c_f202aa9a.dll` | `f202aa9ae2aad657577af63222a3388e` | step B's Glide: P1's 094m (Glide fork `7b4d28e`). The bench's `quake3:allours` class stages it beside `quake3.exe` (`V56K_CLEANROOM_GLIDE`) |
| P | `../../perf_1219/icd0100/opengl32_retail_v0.1.100.dll` (tracked) | `aa5b20e20f4d8e4e973c2073b158aa31` | the box's own ICD: step B's ICD, and what both steps put back |

`run_step.sh` checks each DLL's full md5, and each ICD's tag, before anything else runs. When a DLL is
missing here, the step copies it in from the build archive (`$DEFER_ARCHIVE`, default
`~/.retro-fleet/v5-builds/icd0108`). It copies only a file that the archive's `MD5SUMS` names with the md5
above. The copy goes to `<name>.part` first and is then renamed.

### The arms are cell environments

Each arm is the cell's own environment (`v56k_bench --env`, which the bench writes into the game's
launch batch only), so both arms of a round run on one DLL, interleaved cell by cell
(`checks/mkcells_def.py`, `ENV` and `b_env`). A7 is the exception: its two arms are two DLLs, both at
`d0`.

| arm | environment | rounds |
|---|---|---|
| `d0` | `RETROGL_DEFER=0 RETROGL_TEST_WDEPTH=0 RETROGL_TEST_WHITE=0 FX_PROFILE=` | A2-A6 |
| `d940` | `d0` with `RETROGL_DEFER=940` | A2-A6 |
| `c0`, `c940` | `d0` and `d940` with `FX_PROFILE=1`: the counters on | A0 |
| `C`, `L` | `d0`, on the candidate (C) and on 0.1.105 (L) | A7 |
| `off`, `W`, `white`, `both` | `d0`; `RETROGL_TEST_WDEPTH=1`; `RETROGL_TEST_WHITE=1`; both knobs | A8 |
| `m0` | `FX_GLIDE_SHADOWFIFO=0` | B1 |
| `k<cap>` | `FX_GLIDE_SHADOWFIFO=2 FX_GLIDE_SHADOWFIFO_CAP=<cap>`, cap 16384 / 4096 / 1024 / 0 | B1 |

- **Every step-A cell and frame states all four ICD switches.** So a value stored on the box, where the
  agent's environment could hand it to a game, cannot arm a cell the plan did not arm. `FX_PROFILE=` with
  an empty value makes the bench write `set FX_PROFILE=`, which unsets it; the ICD tests it as set or
  not set.
- Every B1 cell also sets `FX_GLIDE_SHADOWFIFO_LOG=C:\RETRO_AGENT\cr\sf_<cell>.log`. 094m writes that log
  when the shadow FIFO is armed.
- A warm-up runs the arm of the cell after it, and is never counted.
- A8's knobs make the picture wrong on purpose. The ICD's switch line says so:
  `... (a test knob: the picture is wrong on purpose)`.

## The cells

The titles run as the ICD 0.1.106 gate (`../../perf_1223/icd0106`) and the shadow gate
(`../../perf_1223/glide094m_shadow`) ran them:

- **RtCW** 1024x768x16 (`rtcw:retrogl`): `r_textureMode GL_LINEAR_MIPMAP_NEAREST`,
  `r_ext_compressed_textures 1`.
- **Quake III** 1024x768x16 and x32 (`quake3:retrogl`): `r_ext_compressed_textures 0`.
- **Serious Sam TSE** 1024x768x32 (`serioussam2:opengl-speed`).
- **Quake II** 1024x768x32 (`quake2:retrogl`).
- **DOOM 3** 640x480x32 (`doom3:retrogl`): `--max-run 1800`, `image_useNormalCompression 1`.
- **Step B:** Quake III 1024x768x16 on our Glide (`quake3:allours`).

### Step A, in run order

| round | cells | arms, in order | DLL | contract |
|---|---|---|---|---|
| `a0`, untimed | RtCW x16, Quake III x16: a warm-up, then one cell of each arm | `c0`, `c940` | C | A0 |
| `a3` | RtCW x16 | `d0`/`d940` as `abba`, 6 + 6 | C | A3 |
| `a4` | Quake III x16, then x32 | `abba`, 4 + 4 each | C | A4 |
| `a8` | RtCW x16, then Quake III x16 | `off W white both`, then reversed, then in order: 3 each | C | A8 |
| `a7m` | RtCW x16, then Quake III x16 | `L L C C L L` | L, C | A7 |
| `a6q` | Quake II x32 | `d0 d940 d940 d0 d940 d0`: 3 + 3, d0 first and last | C | A6 |
| `a5` | TSE x32 | `abba`, 2 + 2 | C | A5 |
| `a7t` | TSE x32 | `L L C C L L` | L, C | A7 |
| `a6d` | DOOM 3 640x480x32 | `d0`, `d940`: 1 + 1 | C | A6 |
| A2, untimed | the 10 frames, after every cell (see "Frames") | `d0` / `d940` / `d0` triples | C | A2 |

Counted runs: a3 12, a4 16, a8 24, a7m 12, a6q 6, a5 4, a7t 6, a6d 2. That is 82, and the contract's 83
also counts A3's warm-up (its "6 + 6, 1 warm-up" is 13). With 13 warm-ups and A0's 4 counter cells,
step A runs **99 cells**. `abba` is `a b b a | a b b a ...`, so a drift linear in time cancels in every
four.

### Step B

| round | cells | arms, in order | DLL |
|---|---|---|---|
| `b1` | Quake III x16 on GM: a warm-up, then 20 cells | `m0 k16384 k4096 k1024 k0`, reversed, in order, reversed: 4 each | P over GM |

21 cells. Each arm has the same mean position in time. The contract asks for 3 or more runs of each arm.
The cell names (`q3_16_m0_<n>`, `q3_16_k<cap>_m2_<n>`) are the ones `sfstep.py` reads the arm from.

## Dropped, and why

- **A1** (`glidelab`'s overlap mode with a spin that walks 64 KB to 1 MB of memory): the option is not
  built (section 3.1 item 4, and section 3.2 test 5 with it). So B waits for A1 whatever A0 says, and
  `defsum.py` prints that.
- **B2** (RtCW under Wicked3D over the FIFOSTAT Glide 094l): optional and untimed in the contract; not
  planned.
- **No TSE, Quake II or DOOM 3 frames.** The contract asks for frames of RtCW and Quake III only. The
  DOOM 3 frame tools do not fit as they are; the out-of-sample PGO step's README, "Frames", says why.
- **Quake III and RtCW under Wine.** No harness runs either title under Wine in this tree, and this step
  builds none. D has run under Wine in the repo's probes and in DOOM 3 only (`../icd0108/README.md`).

## Rounds

- **One piece is one cell.** A piece is one `v56k_aa_round.py` invocation, `--only <cell>` against the
  round's whole cells file, with `--stop-on-cell-failure --no-shots --cell-timeout 2400`.
  `v56k_aa_round.py`'s `load_cells` checks the warm-up rule on the whole file before `--only` filters it.
  `pieces_<round>.txt` lists the pieces; `checks/mkcells_def.py --list A|B` gives the whole step in run
  order, and `run_step.sh` reads it.
- So **one `boxbusy.py` look comes before every cell** (see "What protects the box").
- Each piece starts **one game image**, so `put_back` knows which game the step may have left running
  (`games_gone.py --mine`).
- **The ICD log** (`C:\retrogl.log`) is cleared before every piece and every frame, and fetched after
  it as `icdlog_<round>_<cell>.log` or `icdlog_shot_<label>.log`.
- **One clean cfg 5 boot a step** (4 chips, no AA). The first piece safe-reboots through
  `v56k_aa_round.py` (activation check and PXE hold). Every later piece is `--no-reboot`.

How each title gets its ICD:

- Quake II and Quake III: the bench stages the DLL as the game-local `retrogl.dll`.
- RtCW and DOOM 3: the bench stages it as the system ICD and reads it back. An RtCW frame (trishot's
  retrogl lane) does the same.
- Serious Sam stages nothing. Before a TSE piece the plan marks (the round's first, and each change of
  DLL in `a7t`: 4 in all), the step runs `games_gone.py`, one `boxbusy.py` look and then
  `restore_icd.py --icd <the piece's DLL> --want <its md5>`. That makes the DLL the system ICD and reads it
  back.
- Step B: P stays the system ICD and the bench stages GM beside `quake3.exe`.

`ALLOW` is empty. C's version is suffixed, so the bench's downgrade guard never compares it. L and P are
never staged over a newer build that the guard compares. `checks/icdpick_def.py --list A|B` replays every
stage's ICD choice and downgrade guard and says so.

## Frames

**Step A takes 10 frames, as triples. This differs from the contract**, whose A2 row reads "1 + 1".

- **The frames.** `trishot.py` through `xshot.py` (`../../perf_1221/icd0105_xstrips/xshot.py`) takes
  each one at 1024x768, frozen at demo frame 300. Each frame is two `vcrctl fbshot --clut` captures 3 s
  apart (xshot.py:9, :69-70), so each is the colours the DAC puts out, after the colour table. Rows that
  raced a flip differ between the two captures. In the in-sample PGO step trishot's own check said the
  frame MOVED for 8 of its 11 frames, and still 716 to 737 of the 768 rows were stable in all three frames
  of each triple (`../../perf_1223/icd0106pgo/run_step.log`, section 4).
- **The triples.** RtCW x16, Quake III x16 and Quake III x32 each get `d0`, `d940`, `d0r` (a second `d0`).
  Two runs of one build differ: the 0.1.106 gates measured 0 to 111 px between two runs at this frame. So
  a `d0`/`d940` pair would read that noise as D's.
- **The computation** is `pgosum.py`'s (`../../perf_1223/icd0106pgo`). It runs over the rows stable in
  all three frames. The d940-specific pixels are those where `d940` differs from **both** `d0` shots,
  less those where the two `d0` shots differ. 0 px is wanted.
- **No verdict** when under 90 % of the rows are stable, or when the two `d0` shots differ in more than
  1,000 px. A missing frame also gives no verdict for its triple; it is an ANSWER NOTE and a problem.
- **The control** is `a2_q3_16_d0L`: `d0` with `FX_LOD_BIAS=1`, as the middle of the Quake III x16
  triple. It must come out specific, or every frame verdict is void, because the comparison would be
  blind.
- `framecmp.py` prints the earlier gates' pairwise view for continuity. `defsum.py` decides.
- A8 has no frames. Its pictures are wrong by design.

## Time: about 2 h 25 min (A) and 29 min (B)

The contract estimated about 3 h and 45 min [I]. The per-cell times below are medians of earlier
`.124` cells of the same title and mode. Each is the time between consecutive `[i/n]` lines, left out
when another event (a round's start, a frame) came between them.

- Step A's times come from the in-sample PGO step's log (`../../perf_1223/icd0106pgo/run_step.log`,
  2026-12-23, cfg 5).
- Step B's come from the shadow gate's `run_gate.log` (`../../perf_1223/glide094m_shadow`).

| title and mode | earlier cells | median per cell |
|---|---|---|
| RtCW 1024x768x16 | 12 | 47 s |
| Quake III 1024x768x16 | 12 | 35 s |
| Quake III 1024x768x32 | 12 | 36 s |
| Quake II 1024x768x32 | 8 | 28.5 s |
| TSE 1024x768x32 | 5 | 221 s |
| DOOM 3 640x480x32 | 5 | 292 s |
| Quake III 1024x768x16 on `quake3:allours` (step B) | 9 | 35 s |

In that log a trishot frame took about 56 s (Quake III) and 81 s (RtCW). The first safe-reboot took about
5 min.

Every piece is one cell, so step A starts `v56k_aa_round.py` 99 times and step B 21 times. In the
in-sample step, starting and ending one invocation cost about 1 s. This step adds one `boxbusy.py` look,
an `arm_ok` md5 and an ICD-log clear and fetch to every piece. Those have not been timed on `.124`; the
tables take about 5 s a piece. Step B adds its own steps after every piece: the shadow-log fetch, the
close check and the Glide-log read. Those are taken as about 10 s, also untimed.

**Step A:**

| part | count | estimate |
|---|---|---|
| preflight: host checks and two `boxbusy.py` looks 60 s apart | | 1.5 min |
| the safe-reboot before the first piece | 1 | 6 min |
| RtCW x16 | 36 cells x 47 s | 28.2 min |
| Quake III x16 | 32 cells x 35 s | 18.7 min |
| Quake III x32 | 9 cells x 36 s | 5.4 min |
| Quake II x32 | 7 cells x 28.5 s | 3.3 min |
| TSE x32 | 12 cells x 221 s | 44.2 min |
| DOOM 3 640x480x32 | 3 cells x 292 s | 14.6 min |
| look, log and start-up | 99 pieces x ~5 s | 8.3 min |
| system-ICD installs before TSE pieces | 4 x ~15 s | 1 min |
| frames: 3 RtCW x 81 s and 7 Quake III x 56 s, a look before each | 10 | 11.4 min |
| put-back, kernel read, summary | | 2 min |
| **total** | | **about 145 min** |

**Step B:**

| part | count | estimate |
|---|---|---|
| preflight, `sfstep.py regcheck`, clear and the first Glide-log read | | 2 min |
| the safe-reboot before the first piece | 1 | 6 min |
| Quake III x16 on GM | 21 cells x 35 s | 12.3 min |
| look, log and start-up | 21 pieces x ~5 s | 1.8 min |
| shadow-log fetch, close check, Glide-log read | 21 x ~10 s | 3.5 min |
| put-back (with `unstage_glides.py`), kernel read, summary | | 3 min |
| **total** | | **about 29 min** |

The hold is 300 min, refreshed before every piece, system-ICD install and frame. `hold_min` would give
a piece more when its cells' timeouts need it (cells x 40 min + 30, at most 720 min). A one-cell piece
needs 70 min, so every piece gets 300.

## What a pass must be

`defsum.py A a/` and `defsum.py B b/` (`--glide d2c099dc` for A, `f202aa9a` for B) print three kinds of
line, as `pgosum.py` does:

- **PROBLEMS** (`  !!! `): the data are not whole or not right. Any one makes RESULT: INVALID and the
  exit 1.
- **ANSWER NOTES** (`  >>> `): what the answer says when the data are whole, for example a cost, no
  verdict, a frame that differs, the lever not engaging, or a stop rule met. They never void the result.
- **DECISIONS**: section 3.4's rows the data reach. They are always printed.

The rules, from section 3.4 and `defsum.py`'s docstring:

| what | the rule |
|---|---|
| **D passes** | RtCW `d940`'s mean at least +1.5 % over `d0`'s, **and** every `d940` run above `d0`'s median (interleave/README.md D3); **and** no other title slower (`pgosum.speed_verdict`, A = `d0`, B = `d940`); **and** every triple 0 px d940-specific with the control seeing; **and** no log growth (pgosum's I7 rule); **and** RESULT VALID. Then D can be the default in the next ICD. Making it `.124`'s system ICD waits for the operator's READY, as `deploy0104` does |
| D under about +1 % in RtCW | the stall model is wrong on the card: do not build B on it, and read A0 and A1 first |
| A0's stop rule | in RtCW `c0`, eligible draws carry under about half of the vertex bytes, or `kcyc_vtx + kcyc_emit` is under about 0.5 ms a frame (at 2,004.5 cycles a µs): do not build B. RtCW's DEFER counters are printed against `rt_defer.txt`'s 90.8 deferrals, 65.7 state flushes and 25.1 vertex-work flushes a frame. That model covers RtCW only, so Quake III's counters are printed with no model |
| A6, DOOM 3 | 1 + 1: printed, never judged (`speed_verdict` needs two A runs, one on each side of B) |
| A7 | C slower than L at `d0` is an ANSWER NOTE: code layout costs it. It never enters D's verdict, which compares C with C |
| A8, W | W in RtCW under about +2 %: drop W without asking. +2 % or more: question 2 in section 4 |
| A8, white | RtCW +1.7 % or more, and beyond `off`'s spread: C36 joins the build after next |
| B1, cap 0 | each of +0.376, +0.702 and +0.515 ms is read as "under" (delta + u below it), "over" (delta - u above it) or NOT SEPARATED (an ANSWER NOTE). u is half the range of `m0`'s runs plus half the range of the arm's |
| B1, caps 4096 and 1024 | wholly outside both prediction columns (H0, H1), each widened by 0.05 ms: the model's mode-2 physics is wrong, and its P3 numbers are not used |
| every B1 outcome | refit m, c_u and the extra cost on the four caps, and re-run `calib/calib.py`'s P3 step |

Two readings in `defsum.py` are mine [I]:

- **The contract's "every other title within d0's spread" is read as "not slower".** A title where D is
  faster is reported, not failed.
- **A8's rotation** (`off W white both both white W off off W white both`) does not put `off` on both
  sides of every arm, so `speed_verdict` cannot judge it. The arms' mean positions in time are printed
  beside the slopes.

`defsum.py` also checks, as the out-of-sample PGO step's `oossum.py` does:

- every cell's row: status ok, its DLL's md5, the Glide's md5 and every switch of its arm;
- the ICD's switch line in every log: none for `d0`, exactly the arm's line otherwise, and none for L;
- the kernel pair: `kmd_before.txt` equals `kmd_after.txt`, and every cell's `versions.json` names the
  same pair;
- DOOM 3: one exe in every cell, the CD key put back, and no `guid set to` line left unredacted.

In step B it checks the shadow logs and the box through `sfstep.py`: `regcheck`, `clear`, the
`judge_row` and `judge_log` rules, the Glide-log verdicts and `unstage_glides.py`'s result.

## Before it runs

- **The step needs tools that landed on `master` after this worktree's base** (`98f7e2d1`, behind
  `995ff447`): `perf_1223/icd0106pgo/pgosum.py`, `perf_1223/icd0106pgo_oos/` (`kmd_state.py`,
  `local_glides_oos.py`, `oosbox.py`), `scripts/fleet/boxbusy.py`, master's
  `perf_1223/icd0106/games_gone.py` and `v56k_bench.py` `f8fe9477`. The step refuses to start while one of its
  files is missing. With another `v56k_bench.py` it names the md5 and goes on. The dry run therefore ran in a scratch tree made from `git archive origin/master`
  (`995ff447`) plus this folder (see "The dry run"). Once this worktree is rebased onto `master`, run
  `checks/dryrun.sh` there; it must end `DRY RUN OK` for both steps. Then write `MD5SUMS` again.
- **The box is not ready now.** On 2026-12-24 at 11:27 the NV10 S6a step's waiter was running: pid
  3290909, `perf_1223/icdnv10s6a/putback_after_user.py --until 08:00`, started 08:35. Both dry runs
  report that a real run would refuse.
- The contract puts these steps after the steps already queued.

The step refuses to start:

- without `a/READY` (A) or `b/READY` (B);
- while a DLL is not the md5 (and tag) above, or `v56k_bench.py` lacks the 60 s DOOM 3 close or the CD-key
  guard (`../../perf_1223/icd0106/checks/benchfeat.py`);
- while the cells and pieces files are not `checks/mkcells_def.py`'s plan;
- while an earlier run's evidence is in `a/` or `b/`;
- while another job's hold is on `.124` (`deployhold.py show`);
- while the S6a waiter, the in-sample or out-of-sample PGO step, the S6a step, a CS:S job, the OTHER
  defer124 step or any other `v56k_*.py` process for `.124` is running. The patterns are anchored, so none
  matches this step itself;
- until `boxbusy.py` has read the box idle twice in a row, 60 s apart, within 300 s;
- while `box_state.py` reads anything but glide3x `d2c099dc` and ICD `aa5b20e2`, in system32 and beside
  Quake II and III;
- while a `glide3x.dll` sits beside a game (`local_glides_oos.py`), or the kernel pair cannot be read;
- (B) while `sfstep.py regcheck` finds an `FX_GLIDE_SHADOWFIFO*` value stored on the box.

## Arming it

    cd <a worktree that has this step>       # master, once it has landed
    touch voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/a/READY     # step A
    touch voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/b/READY     # step B

A step refuses to run without its `READY`; a dry run does not need it. The DLLs are copied in from the
archive when they are not here (see "The arms"). **By hand, detached:**

    setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/run_a.sh \
      > voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/run_a_$(date +%m%d_%H%M%S).log 2>&1 < /dev/null &

(`run_b.sh` likewise.) The log is dated because the shell opens the file, and with `>` truncates it,
before the step runs. A second launch must not destroy an earlier run's log before the step refuses that
run.

**Through the queue:** `perf_1221/queue_main_*.sh` runs, in order, the first line of
`perf_1221/QUEUE.txt` whose folder holds `READY` and that is not yet in `QUEUE.done`. The lines for these
steps would be:

    ../perf_1224/defer124/a ../perf_1224/defer124/run_a.sh
    ../perf_1224/defer124/b ../perf_1224/defer124/run_b.sh

They are **not** added to the queue. The runner resolves paths inside its own tree, so the lines work
only in a queue tree that has these steps. The logs are then `perf_1224/defer124/run_a.log` and
`run_b.log`.

Exit 0 means the step ran whole, the box went back as found and `defsum.py` said `RESULT: VALID`.
A D that does not pass is an answer, not a failure.

## What protects the box

- **One look before every cell, every system-ICD install and every frame.** If the box is busy or does
  not answer, the step stops and starts nothing more. A person who sits down at `.124` meets at most the
  rest of the one cell that is running: about 5 min for a DOOM 3 cell, and the cell timeout is 40 min.
- **The DLL, again.** Right after each look the step md5-checks the piece's DLL (`arm_ok`, its full
  md5), and in step B also GM. It stops if a file is not the one it checked at its start.
- **Its own process groups only.** Every box step runs in its own session (`setsid`). A signal (INT,
  TERM, HUP, USR1, USR2, ALRM) sends that session SIGINT, and a second SIGINT after 180 s.
  `v56k_aa_round.py` runs its `finally` block. `v56k_bench.py` has no cleanup for a cancel and leaves its
  game running; `put_back` closes it. The step never kills by name.
- **The guid lines.** DOOM 3's `guid set to` line is derived from the CD key. It is redacted in every
  file of a DOOM 3 piece right after the piece, and in that piece's ICD log. The redaction is `sed`, keeps
  CRLF and is read back to show none is left. It runs again at the end and in the EXIT trap.
  `base\doomkey` is never read, printed or kept.
- **Step B's shadow knobs** are read from the environment only. `sfstep.py regcheck` (REGREAD only, before
  the hold) refuses a run when one is stored on the box. An ARMED cell that ended in a forced close stops
  the step, because the board after a forced end is unproven.
- **The kernel rings** are kept as `ring_cfg5.txt.xz` (`xz -k`, then `xz -t`), and so are step B's copies
  of our Glide's map log (`glidelog/maplog_*.txt`, up to about 1.5 MB each). The plain files are
  `.gitignore`d, and `xz -dk` restores the file that `pgosum.py` and `sfstep.py` read. Every piece saves a
  ring. Going by the in-sample step's 37 rings (2.0 MB as `.xz`), step A leaves about 5.4 MB to commit and
  step B about 1.1 MB, plus its ICD and Glide logs.

## The restore

`put_back` runs however the step ends. The end path runs it before it marks the step clean, and the EXIT
trap runs it whenever the step ends before that. It is the out-of-sample PGO step's `put_back`, with
step B's Glide copy added.

1. It refreshes the hold for 60 min.
2. It tries up to three times, 60 s apart:
   - `games_gone.py --mine <image>`. The image is the game of the piece or frame that may still run;
     once that game is known to be gone, it is `none`. `games_gone.py` waits, then sends WM_CLOSE. It never
     forces a close.
   - one `boxbusy.py` look;
   - `restore_icd.py --icd 0.1.100 --want aa5b20e2 --local`: the system ICD and each game-local
     `retrogl.dll`, each read back.
3. **When someone else is using the box**, nothing is closed, nothing is written and there is no further
   try. "Someone else" means `games_gone.py` exit 4 (a game the step did not start), or no game running
   and `boxbusy.py` not idle. The hold is then KEPT.
4. Once no game runs and nobody is there:
   - (B) `unstage_glides.py --arm <GM>`: the staged Glide copy beside `quake3.exe` is deleted and listed
     gone. A copy still held is renamed aside.
   - (A) `oosbox.py key`, when a DOOM 3 piece ran. This is `Doom3.ensure_key`: it puts `base\doomkey` back
     from the library if the file differs, and never prints the key. A cancelled bench checks the key
     neither after its close nor after the cell.
5. `box_state.py` must exit 0 and equal `box_state_before.txt`. `local_glides_oos.py` must find no
   `glide3x.dll` beside a game.
6. **The hold comes last.** It is released by name when the box is as found where it matters to the next
   job. Otherwise, and whenever someone else was using the box, it is KEPT for 720 min as
   `NOT PUT BACK ...`.

Step B's shadow logs stay in `C:\RETRO_AGENT\cr\` on the box as text files. `sfstep.py clear --host
192.168.1.124 voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/b/cells_b1.json` removes the ones that
cells file names.

By hand, once nobody is using the box (from the root of a worktree that has this step):

    python3 scripts/fleet/boxbusy.py 192.168.1.124 --wait 43200 --every 180     # exit 0 = idle twice in a row
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/games_gone.py --host 192.168.1.124 --mine none
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py \
      --icd voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll --want aa5b20e2 --local
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094k/unstage_glides.py --host 192.168.1.124 \
      --arm voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/glide3x_h5_094m_shadow_c_f202aa9a.dll   # step B
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/oosbox.py key                  # step A
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate/box_state.py
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/local_glides_oos.py
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/gatebox.py release --by "defer124/run_step.sh A pid <pid>"

`games_gone.py --mine none` exits 0 only when no game runs, and it closes nothing. Once you know a game on
the box is the step's, `--mine <its image>` closes it (WM_CLOSE, never forced).

## Risks

- **Cap 0 has never run on the card.** It parses, and it copies every packet with no packet fence
  (`calib/README.md`, from fork `7b4d28e`). Every armed P1 cell so far closed cleanly
  (`../../perf_1223/glide094m_shadow/README.md`). An armed cell's forced close stops step B.
- **D is new code on the card.** On the host it passed the deferral harness, the flush-coverage test and
  DOOM 3 under Wine (`../icd0108/README.md`). Its debug build, which asserts that nothing is held at
  every Glide entry, ran only under Wine. A missed flush could draw a frame wrong or leave a draw unsent.
  The triples would show the first, and the cells' rows and logs the second.
- **A8's pictures are wrong on purpose.** The knobs exist only for the byte slope. The ICD reads them
  from the environment only, and every cell states them, so no other run can pick them up.
- The per-piece cost on `.124` is untimed; see "Time".

## The dry run

    bash voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/checks/dryrun.sh        # both steps; or A, or B

It runs `run_step.sh` with `DRY_RUN=1` and HOME set to an empty scratch folder, so no real hold is read
or written. It sets `PYTHONUSERBASE` so that numpy can still be imported. Nothing contacts the box:

- **The plan.** Every piece is planned through `v56k_aa_round.py --dry-run`. Its planned bench line is
  checked to carry the arm's switches, each exactly once, with no other value of a switch this step varies
  (`checks/planenv_def.py`: 99 of 99 ok in A, 21 of 21 in B). Every stage's ICD choice and downgrade guard
  is replayed with `checks/icdpick_def.py`. All of these run under `../../perf_1223/icd0106/checks/guard.py`,
  which fails a check that tries to open a connection or start a process. The steps (A: 99 pieces and 10
  frames, 109 in all; B: 21) must be `icdpick_def.py --list`'s plan, in its order.
- **The refusals.** `icdpick_def.py` refuses `V56K_ALLOW_ICD_DOWNGRADE=1` where no stage needs it,
  refuses L's DLL for a C piece (A), and refuses a B piece with no `V56K_CLEANROOM_GLIDE`.
- **The selftests** of `games_gone.py` (25 checks), `boxbusy.py` (24), `oosbox.py`, `sfstep.py` (81 ok, 0
  FAIL) and `unstage_glides.py` (17 cases). In B, also `sfstep.py files` on the cells: every B cell's
  shadow log is `C:\RETRO_AGENT\cr\sf_<cell>.log`, once, and its mode is its arm's.
- **`defsum.py` on `checks/mksyn_def.py`'s synthetic sets.** These are built from real `.124` rows, logs
  and frames of earlier gates, with this step's lines planted in the fork's formats:

  | set | step A | step B |
  |---|---|---|
  | good | VALID, exit 0: no problem, no note; D PASSES, B "A0 holds" (waits for A1), W question 2 (+2.50 %), C36 joins (+1.87 %) | VALID: cap 0 +0.199 ms, under +0.376 and +0.702 |
  | faults | INVALID, exit 1: each of 16 planted faults is one problem line, and the missing frame adds 1 note | INVALID, exit 1: each of 11 planted faults is one problem line |
  | answers | VALID: 8 notes. The stop rule is met (0.400), D fails RtCW's rule (+0.59 %, under +1 %), Quake III x32 is slower (-0.45 %), layout -0.65 %, a 256 px frame difference, D not engaging in Quake III x16; W dropped (+1.56 %), C36 not shown (+0.94 %) | VALID: 2 notes. Cap 4096 is off both columns (the mode-2 decision), and cap 0 (+0.516) is not separated from +0.515 |

  Each set must also print every line that `mksyn_def.py --want` names for it (A: 12, 18 and 13 lines; B:
  9, 12 and 6).
- **The redaction** on a planted DOOM 3 log; trishot's and `unstage_glides.py`'s options; `framecmp.py` on
  the xstrips gate's real frames; every script parses (`ast`, `bash -n`).
- **`end_hold` both ways**, through the real `gatebox.py` and `deployhold.py`, against a scratch hold
  folder. **`put_back`'s decisions in 20 cases** on stub tools.
- **The preflight's host-side checks run for real**, and their result is only reported. On 2026-12-24 they
  found the S6a waiter running (see "Before it runs").
- **The bench.** The dry run ran against master's `v56k_bench.py` `f8fe9477` and `v56k_aa_round.py`
  `b197dd02`. A real run names the md5s it finds and says when they differ; it does not refuse.

**It was run in a scratch tree**, not in this worktree, because the worktree's base lacks the tools
listed in "Before it runs". The tree was `git archive origin/master` (`995ff447`) of `client/`,
`scripts/`, `voodoo-cleanroom/vcr-kmd/tools` and the evidence folders the step reads, plus this folder
and the three DLLs from the archive. So `dryrun_a.txt` and `dryrun_b.txt` name that tree's paths.

`MD5SUMS` pins both outputs too, and they record the times of their run. So after a new dry run,
`md5sum -c MD5SUMS` fails on those lines until `MD5SUMS` is written again. In the step's folder:

    { printf '%s  %s\n' 171734cf0ecc54e0d6f1af1066cc3512 opengl32_retail_v0.1.108-defer_171734cf.dll \
        a73eb2b53d134e16d83e492016f6dbf2 opengl32_retail_v0.1.105_a73eb2b5.dll \
        f202aa9ae2aad657577af63222a3388e glide3x_h5_094m_shadow_c_f202aa9a.dll
      git ls-files --cached --others --exclude-standard . | grep -vx MD5SUMS | LC_ALL=C sort \
        | xargs md5sum; } > MD5SUMS.new && mv MD5SUMS.new MD5SUMS

Every committed file, a run's evidence under `a/` and `b/` included (`test_md5sums_cover_every_file_and_hold`
wants all of them). The recorded dry runs stay the author's, the ones the tests read; a later dry run goes in
the run's own folder (step A's of 2026-12-25: `a/dryrun_1225/`).

In a clone without the DLLs, check it with `md5sum -c --ignore-missing MD5SUMS`.

## Files

| file | what it is |
|---|---|
| `run_step.sh` | the step: `run_step.sh A` or `B` |
| `run_a.sh`, `run_b.sh` | what the queue starts: `run_step.sh A`, `run_step.sh B` |
| `defsum.py` | the summary: `pgosum.py`'s and `sfstep.py`'s functions, section 3.4's decisions |
| `checks/mkcells_def.py` | the plan: writes and `--check`s `a/` and `b/`, and `--list`s each step in run order |
| `checks/icdpick_def.py` | replays each stage's ICD choice and downgrade guard (`--list A|B`: all of them) |
| `checks/planenv_def.py` | does a piece's planned bench line carry its arm's switches |
| `checks/mksyn_def.py` | `defsum.py`'s synthetic sets, good, faults and answers, for each step; `--want` |
| `checks/dryrun.sh` | the dry run, as run |
| `a/cells_<round>.json`, `a/pieces_<round>.txt`, `a/shots.txt` | step A's rounds, pieces and frames |
| `b/cells_b1.json`, `b/pieces_b1.txt` | step B's round |
| `dryrun_a.txt`, `dryrun_b.txt` | the dry runs' output |
| `MD5SUMS` | the three DLLs first, then every committed file (`md5sum -c MD5SUMS`; "The dry run" says how to write it again) |
| `.gitignore` | `*.dll *.exe *.tga *.bmp ring_cfg5.txt b/glidelog/maplog_*.txt b/glidelog/maplog.txt.last READY dryrun/` |

The step reuses, unchanged, the helpers of the gates before it: `trishot.py`, `xshot.py`, `framecmp.py`,
`icdlog.py`, `box_state.py`, `restore_icd.py`, `gatebox.py`, `games_gone.py`, `guard.py`, `benchfeat.py`,
the out-of-sample PGO step's `local_glides_oos.py`, `kmd_state.py` and `oosbox.py`, `sfstep.py`,
`unstage_glides.py`, `pgosum.py` and `scripts/fleet/boxbusy.py`.

## Tests

`tests/python/test_defer124_step.py`. It covers the plan against the contract (the old 1 + 1 frames
included), `mkcells_def.py --check` on a drifted cells file, every cell's switches, `planenv_def.py` on
real plans and on tampered ones, `icdpick_def.py --list`, `defsum.py` on all six synthetic sets,
`keep_rings` with step B's map logs, the refusal without `READY`, the recorded dry runs and `MD5SUMS`.
Nothing in it talks to a box. The tests that need master's tools skip loudly in a tree without them;
`DEFER124_TREE=<tree>` runs them in a tree that has them. The mutants each test was proved against are in
`../icd0108/logs/defer/mutants/defer124_test_mutants.txt`.

## Not verified

- No part of either step has run on `.124`. NOT RUN ON SILICON.
- The dry run passed in a scratch tree of master's files, not in this worktree, which lacks them
  (see "Before it runs").
- `defsum.py` has read only synthetic sets.
- What a piece's look, md5 and ICD-log clear and fetch cost on `.124`, and what step B's after-piece
  steps cost. "Time" takes about 5 s and 10 s.
- Cap 0 on the card.
- Whether `FX_LOD_BIAS=1` changes the Quake III x16 frame at demo frame 300 enough to serve as the
  control. The synthetic set stands in for it with a 64x64 block raised 40 levels.
- D in Quake III, RtCW, TSE and Quake II: it has run under Wine in the repo's probes and in DOOM 3 only.
- A1 (`glidelab`) is not built, so B's decision waits for it in every outcome.
- Which DOOM 3 exe `.124` has now, 1.3 or 1.3.1. Either is accepted, as long as every DOOM 3 cell runs
  the same one.
