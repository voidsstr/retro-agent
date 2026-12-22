# UE1 gate for 094i: the first time 094i runs under UT 436, Unreal Gold and Deus Ex (clean-room lane, `.124`, written 2026-12-22, RUN 14:23-16:11: PASSED)

**Status: written and checked offline only. Not armed:** no `READY`, and no line in `../QUEUE.txt`.
It must run **before** `../deploy0104/`: arm A is system32's Glide, and that deploy replaces it.

**The question:** under the three UE1 Glide titles, is 094i (`877684c2`) at least as fast as 0.94g
(`d2c099dc`), and does it refuse anything 0.94g does not? The answer is information for the
`deploy0104` decision. The step deploys nothing.

## Result (run 2026-12-22 14:23-16:11, rc 0)

**094i passes under every UE1 title, and the result rests on proof, not inference.** Each of the 20
timed cells was verified from g2on3's own log: arm A ran `C:\WINDOWS\system32\glide3x.dll`
(094g `d2c099dc`, contexts at `0x6e4b3574`, inside 094g's image) and arm B ran the staged
`<game>\System\glide3x.dll` (094i `877684c2`, contexts at `0x630b7574`, inside 094i's image). Every
cell had one open, no REFUSED line and no per-call line (`per_call` 0).

| title (1024x768x16, cfg 5, 4 chips, no AA) | A: 094g, fps | B: 094i, fps | B vs A |
|---|---|---|---|
| UT 436 | 65.7 / 65.3 / 65.2 (mean 65.44) | 65.9 / 65.2 / 65.6 (mean 65.58) | +0.2 %, inside the spread |
| Unreal Gold | 180.5 / 180.2 / 180.3 (mean 180.33) | 181.1 / 180.8 / 180.8 (mean 180.88) | +0.3 %, every B run above every A run |
| Deus Ex | 133.1 / 141.6 / 153.5 / 131.7 (mean 139.99) | 146.8 / 140.4 / 138.3 / 142.7 (mean 142.08) | +1.5 %, NOT significant: A alone spans 131.7-153.5 |

- **For `deploy0104`:** 094i costs nothing under UE1, so its UT floor (63.2 = 65.2 x 0.97) stands.
  The UE1 rows the 094i gate never ran are now covered.
- **Deus Ex's timedemo is too noisy to rank Glides** at this run count (21.8 fps spread in arm A). A
  Deus Ex A/B needs more runs, or the frame-time log, before any claim smaller than about 10 %.
- **Pictures** (`pic_ut.png`, `pic_ug.png`, `pic_dx.png`, one untimed B cell each, `fbshot --clut`):
  all three render correctly with the colours the monitor gets (`clut_applied` true, `clut_kind`
  ramp). The horizontal bands are the capture spanning 15-18 flips of a moving scene, not a fault.
- **The box** was put back as found: no UE1 game running, system32 Glide `d2c099dc`, ICD
  `aa5b20e2`, no game-local Glide in any of the nine folders, AA value 5, no step log left in
  `C:\vcr`. The hold was released, and `ue1prof3` started at 16:10:59.

## Why this step exists

- **094i has never run under a UE1 title** (`../glide094i/README.md`, "Correction").
  - UT 436, Unreal Gold and Deus Ex (GlideDrv) load system32's `glide2x.dll`. On `.124` that is our
    g2on3, `2902ff25` (fork `voidsstr/retro3dfx-glide`, branch `retro3dfx-g2on3`, `79983c9`).
  - g2on3 loads its Glide 3 **by full path**, in this order (`glide2x/g2on3/g2on3.c` `g3_open`):
    1. `FX_G2ON3_GLIDE3`, when it is set and not empty, with no fallback;
    2. `glide3x.dll` beside itself (system32);
    3. the system directory.
  - It never looks in the game's folder. So the `+ours` lanes' copy in `<root>\System\` was never
    loaded.
- **What that voided.** The 094i gate's UE1 rows (cfg 5, and UT at cfg 7 and 8), COPYPLAN's UT row
  and `../ue1prof2/` all ran 0.94g in both arms.
- **The bench reported the staged file, not the loaded one:**

      ut99:glide+ours loads icd ...retroicd.dll md5 aa5b20e20f4d, glide3x C:\Games\UnrealTournament436\System\glide3x.dll md5 877684c2b8fd

  That line is `v56k_bench.py:4692-4694`. The comment at `v56k_bench.py:1879-1883` says "whose
  glide3x.dll import resolves from the exe's folder first". For g2on3 that is false.
- **`deploy0104` would be 094i's first UE1 run.** Its smoke round has one `ut99:glide` cell.
  - Its floor is 3 % under `A_MIN` ut 65.2 (`deploy0104/smoke_check.py:18`).
  - That number is valid: it is the gate's lowest **A**, and A was 0.94g.
  - What no run has measured is the 094i side, and Unreal Gold and Deus Ex are not checked at all.

## The cells (`cells_ue1gate.json`: 23 cells, 20 timed and 3 warm-ups)

One clean cfg 5 boot (4 chips, no AA). All cells are 1024x768x16, as in the gate. Each title gets a
warm-up, then interleaved A/B pairs, with the first arm alternating:

| title (lane) | order |
|---|---|
| UT 436 (`ut99`) | `ut_warm`(A) `ut_a1 ut_b1` `ut_b2 ut_a2` `ut_a3 ut_b3` |
| Unreal Gold (`unrealgold`) | `ug_warm`(A) `ug_a1 ug_b1` `ug_b2 ug_a2` `ug_a3 ug_b3` |
| Deus Ex (`deusex`) | `dx_warm`(A) `dx_a1 dx_b1` `dx_b2 dx_a2` `dx_a3 dx_b3` `dx_b4 dx_a4` |

- **Why Deus Ex gets a fourth pair.** In the gate, one DLL against itself read 130.9 to 148.9 fps.
- **Every cell carries its own `--env` pair:**

  | arm | lane | `FX_G2ON3_GLIDE3` | `FX_G2ON3_LOG` |
  |---|---|---|---|
  | A | `<title>:glide`: the lane deletes any stray `System\glide3x.dll` | **empty** | `C:\vcr\g2on3_ue1gate_<cell>.log` |
  | B | `<title>:glide+ours`: the bench stages `V56K_CLEANROOM_GLIDE` = 094i at `<root>\System\glide3x.dll` | `<root>\System\glide3x.dll` | `C:\vcr\g2on3_ue1gate_<cell>.log` |

- **Why A's value is set, and set empty.**
  - The launch batch writes `set FX_G2ON3_GLIDE3=`, which removes the variable from the game's
    environment [I: standard cmd]. The bench clears its own unset knobs the same way, for example
    `set FX_GLIDE_SWAPPENDINGCOUNT=`.
  - g2on3 also treats an empty value as unset [V: `g3_open`].
  - So A loads system32's copy even if the box's environment ever carries the variable.
  - **A parallel bench change may add `FX_G2ON3_*` only where a cell does not set them.**
    - B is unaffected either way: its values are explicit and non-empty.
    - If the change reads A's empty value as "not set" and fills it in, the per-cell check still
      shows which copy A loaded, and fails the cell unless it is system32's.
- **The batch the bench writes for `ut_b1`** (printed offline by `ue1step.py bat`, from the bench's
  own `bench_env` and `launch_bat`):

      set FX_G2ON3_GLIDE3=C:\Games\UnrealTournament436\System\glide3x.dll
      set FX_G2ON3_LOG=C:\vcr\g2on3_ue1gate_ut_b1.log
      cd /d "C:\Games\UnrealTournament436\System"
      UnrealTournament.exe -log=bench.log -nosound

  The bench's own lines (`FX_GLIDE_SWAPINTERVAL=0` and the cfg's variables) come before these.
  `ut_a1` has `set FX_G2ON3_GLIDE3=` in that place.

## How each cell proves which Glide it ran

- **g2on3 writes one line when it loads Glide 3:** `g2on3 0.1 over <the path it loaded>`
  (`g3_load`). The log is opened in **append** mode.
- **Before the round**, `ue1step.py clear` deletes every `C:\vcr\g2on3_ue1gate_*` and
  `C:\vcr\ue1gate_pic_*`, then lists the folder to prove they are gone. Any file left stops the step
  before the round. A stale log would otherwise hold two runs.
- **After the round**, `ue1step.py fetch` downloads every cell's log into `g2on3/`. A missing log is
  reported as `MISSING`. `clear --fetched` then deletes a box copy only once the local copy has the
  same size.
- **`g2on3_check.py` judges every cell.** A cell **FAILS** when:
  - it has no log ("the cell never ran g2on3, or FX_G2ON3_LOG never reached it");
  - g2on3 could not load a Glide 3 (`NOT FOUND`, or entry points missing);
  - the log has no `over` line;
  - any `over` path differs from its arm's path: system32's `glide3x.dll` for A, the cell's
    `FX_G2ON3_GLIDE3` for B. Paths are compared without case.
- **What a failed cell does.** It is printed with `!!!`, in the per-cell list and again in the run
  table, and it is kept out of every mean.
- **A run v56k_bench failed is kept out of every mean too**, whatever its g2on3 log says. The test is
  `v56k_aa_round`'s own `cell_failure` (`round.json`'s `bench_rc` and the cell's output in
  `round/<cell>.log`): it timed out (`bench_rc` null, its fps parsed from partial output), exited
  non-zero, found THE BOARD IS WEDGED, or gave no fps. The round counts such a cell FAILED, and so
  does the table now ("timed out", "v56k_bench exit N"). Before review 2026-12-22 (finding 2), its fps
  went into the mean.
- **Other lines:** the checker lists every `REFUSED <call>` line (one per refused call). It counts
  the per-call lines ("N per-call line(s), each an fflush"); those are not rate-limited in g2on3.

## The table and the pass rule

- **`g2on3_check.txt` prints:**
  - every run in order (cell, arm, warm-up or timed, fps, verdict);
  - per title, over **verified timed cells only**: the A and B means, n, A's spread, B against A
    in %, each cell's fps, and the `REFUSED` calls of each arm.
- **The pass rule, per title (information, not an automatic block):**
  - B's mean ≥ A's mean − A's spread (max − min of the A cells), and
  - no `REFUSED` call that appears only in B.
  - Both arms need at least two verified timed cells.
- **Exit codes** (the step's exit is the checker's):

  | rc | meaning |
  |---|---|
  | 0 | every cell verified, rule met for UT, UG and DX |
  | 3 | every cell verified, rule NOT met for at least one title |
  | 1 | INCOMPLETE: a cell failed its g2on3 check, never ran, FAILED in v56k_bench (warm-ups included), or has no fps. Read the table, give no verdict. Also: STOPPED on request (below) |
  | 2 | the checker's inputs could not be read |
  | 4 | the box is not as found afterwards. This wins over the gate's rc, which is printed beside it |

  A refusal before the round (a wrong box state, a failed reboot, a tool failing its own tests)
  also exits 1. The queue runner only prints a non-zero rc.

## Pictures (optional, untimed)

- **When:** only if the timed round ended cleanly.
- **What:** for each title, one extra B cell (`cells_pic_<t>.json`, 094i) runs while
  `ue1step.py picture` waits for the game's new process. After 50 s (UT), 75 s (UG) or 90 s (DX) it
  runs `vcrctl fbshot --clut`. Those times sit inside each title's demo window as ue1prof describes
  it (`../ue1prof2/launch_<t>.txt`). For UT, for example: F9 24 s after the launch, the map load,
  then about 45 s of demo.
- **Files:** it writes `pic_<t>.json` (fbshot's JSON) and `pic_<t>.png`, then deletes the BMP from
  the box.
- **Two refusals:** it refuses unless fbshot says `ok` and `tc_clut_applied`, and it refuses if the
  game is already gone.
- **The colours are what the monitor gets.** A moving scene comes out in bands from several frames
  (`flips` in the JSON), so judge the colours and the detail within a band.
- **Precedents:** `../../perf_1217/g2on3/` (`dx_g2on3_fbshot.json`/`.png` and `run_ut99_pictures.sh`:
  fbshots of UE1 titles running through g2on3).
- **Start order:** the helper notes the game processes that are already running, then writes a ready
  file. Only then does the picture round start, so the helper cannot mistake its own round's game for
  an old one. If the helper ends first (for example, `vcrctl.exe` is missing), that title's round is
  skipped and the step says so.
- **Checked like the timed cells:** each picture cell's log goes through the same g2on3 check
  (`g2on3_check_pic.txt`), but only for cells whose round ran.
- **A missing picture does not change the exit code.**

## The box

- **Checked before anything runs.** If any check fails, the step refuses:
  - `box_state.py`: system32 `glide3x.dll` is 0.94g `d2c099dc`, and the ICD is 0.1.100 `aa5b20e2`;
  - `local_glides.py`: no game-local `glide3x.dll`;
  - `ue1step.py g2on3sys`: system32's `glide2x.dll` is g2on3 `2902ff25`, and no other `glide2x.dll`
    is in a UE1 `System\` folder. nGlide's 1,310,720-byte wrapper is the exception: the bench moves
    it aside (`preflight_title_dlls`);
  - `ovstep.py aa` reads AA value 5;
  - the candidate's md5 is the full `877684c2b8fd60dd92fa6a5c9699aeb0`.
- **During:** `deployhold` for 240 min, then one `safe-reboot.py` boot and 150 s to settle.
- **After, also on any early exit (`trap ... EXIT`):**
  - any UE1 game still running on the box is closed first (`ue1step.py close`: the bench's own
    `graceful_kill`, WM_CLOSE then `taskkill /f`, up to three passes). A running game holds its
    `System\glide3x.dll`, and the unstage below cannot delete that. A game that will not end is
    named, and the box is "NOT as found" (rc 4);
  - logs are fetched and cleared, and pictures cleared;
  - `ue1step.py unstage 877684c2` deletes a staged copy only if its md5 matches, and proves it gone;
  - `ovstep.py aa-ensure 5`;
  - `local_glides.py` and `box_state.py` again, and one "as found" line;
  - the hold is released.
- **Time:** about 92 min of timed cells. The estimate comes from the gate's cell lengths: UT 167 s,
  UG 178 s, DX 339 s per cell. Add about 12 min of pictures and about 5 min of reboot and settle.

## Stopping it, and running it again (review 2026-12-22, findings 3 and 4)

- **A TERM, HUP or INT is a stop request** (`steplib.sh`, shared with `../ue1prof3/`). That covers
  `kill <the step's pid>`, a terminal hangup or Ctrl-C, and a kill of the whole process group.
  - The round and the picture helper running at that moment end at once, with every process below
    them. They are ended by their own pids, never by name.
  - The step then leaves at its next checkpoint, through the cleanup above: the game closed first, the
    copy unstaged, the box checked, and the hold released last.
  - It exits 1, "STOPPED on request (<signal>) - no verdict from this run", or 4 if the box is not
    as found.
  - A stop during the timed round or the pictures still prints the table of what ran, marked "the
    table above holds only what ran; no verdict". A stop before the round exits at the next
    checkpoint, with no table.
  - **Before this**, a TERM ran the cleanup at once while the round kept running in the foreground.
    The hold was released and the copy unstaged beside a live round. The step then died of the
    signal (143 on TERM, 129 on HUP: bash re-raises it after the EXIT trap, whatever that trap
    exits with), and the queue could start its next READY step beside the orphan round.
    - The sim reproduced this on the original script (TERM during `ut_b2`): ORPHAN, and exit 143
      although its cleanup printed rc=4.
    - The hold was released while the round ran. The unstage failed, because the running game held
      the copy, so the game and the copy were both left on the box.
  - A signal sent to the step alone does not interrupt a short foreground command (a box call,
    `safe-reboot.py`): the stop takes effect when it returns. A signal sent to the whole process
    group reaches that command as well, as any group kill would.
  - A signal ignored when the step started (nohup's HUP; INT in a step that a non-interactive shell
    started in the background) cannot be trapped. The step never sees it, so it needs no handling.
  - **What a killed round leaves.** The round installs no signal handler, so a round killed by
    SIGTERM runs none of its `finally` blocks.
    - That costs no hold. The step held the box first, so the round never wrote a hold of its own
      (`hold_box` meets `HoldTaken`, v56k_aa_round.py:962-975). The step's `deployhold.py release`
      removes the box's one hold file.
    - The game's ini stays as the bench patched it for the cell, with its first state beside it as
      `.v56kbak`, and `V56KBENCH.BAT` stays too. A completed bench leaves the same: the UE1 runner
      puts no config back after a cell (`Unreal1.prepare` in v56k_bench.py), and no cell has an
      `--ini` knob.
    - A cfg 5 round never arms `Diag\SliAA` (`AA_CFGS = {6, 7, 8}`, v56k_aa_round.py:143), so its
      skipped disarm leaves nothing armed.
    - The AA value stays 5: every cell is cfg 5, and the cleanup runs `aa-ensure 5`.
- **A re-run in the same folder** first moves every output of the earlier run to
  `prev_<MMDD_HHMMSS>/`, right after its opening checks. The files those checks have just rewritten
  stay: `selftest.txt`, `cells_check.txt`, `box_state_before.txt`, `local_glides_before.txt`,
  `g2on3sys.txt` and `aa_before.txt`.
  - Before this, only `g2on3/`, `round/` and `round_pic_*/` were moved. A re-run without pictures
    left the earlier run's `pic_<t>.json`/`.png`, `g2on3_check_pic.txt` and `fetch_pic.txt` beside
    its own results.
  - The queue's own log, `run_ue1gate.log`, is never moved.

## Checked offline (no box, no network)

- **`test_g2on3_check.py`: 36 tests.** They include g2on3's real Unreal Gold log
  (`../../perf_1219/library_b3/h5_ugold/g2on3.log`) as an A pass and a B failure. They also
  cross-check `cell_env` against `v56k_aa_round` and the UE1 roots against `v56k_bench.TITLES`.
  - Six mutations of the checker are each caught: any path accepted, failed cells in the means, no
    spread, A without a blank, load failures ignored, REFUSED ignored.
  - Four tests are for a run v56k_bench failed. They include the reviewer's case (a timed-out B cell
    at 80 fps), and they check `bench_failure` against `v56k_aa_round.cell_failure` over 11 cases.
    Eight mutations are each caught: failed runs averaged, the old `rc in (0, None)` test, no
    INCOMPLETE, the wedged text ignored, `<cell>.log` not read, a timeout read as clean, a row
    without `bench_rc` read as clean, and failed warm-ups not counted.
- **`test_ue1step.py`: 18 tests against a fake agent.** Three mutations are each caught: `clear
  --fetched` ignoring sizes, `unstage` ignoring the md5, and `picture` skipping the liveness check.
  - Five tests are for `close`. Three mutations are each caught: one pass only, no re-check after a
    pass, and other processes closed too.
- **`bash -n run_ue1gate.sh steplib.sh`.**
- **The bench's own dry run** (`v56k_aa_round.py --dry-run`) on all four cells files, with a socket
  guard that refuses every connect: rc 0. The plan shows both `--env` on every cell.
- **The whole script, simulated end to end:** `sim/run_sim.sh ue1gate [SIM_...=...]`. Re-run it after
  any change.
  - It builds a scratch copy of the repo from this worktree (`mktemp -d`, or `SIM_DIR`). It runs the
    step there with a fake agent, `sim/fakebox.py`.
  - The fake follows the g2on3 rules above, and the bench's staging and removal of the copy.
  - The step's own tools run for real, and so do the bench's `TITLES`, `bench_env`, `launch_bat`,
    `load_cells` and `cell_env`.
  - Guards and stubs (`sim/sitecustomize.py`): no socket connects, nothing under `/mnt`, no bytecode
    written, fast sleeps. Reboot, deployhold and the box-state tools are stubbed. The script's header
    lists the knobs.
  - Outcomes:

    | case | rc | what the step printed |
    |---|---|---|
    | all cells right | 0 | three pictures |
    | the old fault (B loads system32) | 1 | every B cell FAILED and none averaged |
    | B 3 fps slower | 3 | rule NOT met |
    | a REFUSED call only in B | 3 | rule NOT met |
    | two logs missing | 1 | INCOMPLETE, both cells named |
    | a stale log on the box | 0 | removed before the round |
    | wrong box state | 1 | refused, before the hold |
    | failed reboot | 1 | cleanup ran, box "as found" |
    | no `vcrctl.exe` | 0 | three "no picture" lines |
    | box state wrong afterwards | 4 | "NOT as found", with the gate's rc=0 beside it |
    | `ut_b2` timed out, `dx_a3` exited 2 (`SIM_BENCH_RC`) | 1 | INCOMPLETE, "2 run(s) FAILED in v56k_bench", neither in a mean |
    | a re-run in the same folder, the second without `vcrctl.exe` | 0 | the earlier outputs in `prev_*/`, no file of the first run left outside it |
    | TERM to the step during `ut_b2` | 1 | STOPPED; the round ended with the step; the game closed by WM_CLOSE, the copy unstaged, the hold released |
    | HUP to the whole process group during `dx_a1` | 1 | the same |
    | Ctrl-C (INT) to the whole group during the UG picture cell | 1 | the same |
    | TERM during `ug_a1`, the game ignores WM_CLOSE | 1 | "taskkill /f sent", the box as found |
    | a game nothing ends, left running by `dx_a4` | 4 | "STILL RUNNING after 3 pass(es)", NOT as found |
    | TERM during `ut_b1`, the game nothing ends | 4 | the same, and the unstage refused ("Access is denied") |
    | TERM during `ut_b2`, the round takes 15 s to end (`SIM_SLOW_DEATH=15`) | 1 | the step waits for the round, then cleans up as above; no ORPHAN |

    `sim/test_sim.py` runs every case of both tables (this one and `../ue1prof3/`'s): 29 cases, about
    5 minutes. For each stop, it checks that no process whose working directory is in the scratch
    tree outlives the step. It also checks that the real step folders are left unchanged. The steps'
    own selftests do not run it.
  - The sim-based mutations (16) are each caught:
    - `../ue1prof3/`: only `g2on3/` moved on a re-run; a failed collect not caught; a failed collect
      that does not fail the step; both halves reverted together (the reviewer's repro); the dry run
      writing into the step folder;
    - ue1gate: only `g2on3`, `round` and `round_pic_*` moved; failed bench runs averaged;
    - both steps (`steplib.sh`): no stop traps; a stop that does not end the round; `bgrun` in the
      foreground; `reap` not repeating a wait the trap interrupted.
      - Only the slow-round case catches that last one. Under it, the step said ".124 is as found",
        released the hold and exited 1 while the round still ran.
    - each step's cleanup without `close`; ue1prof3's cleanup without its vcrsamp collect, or with
      CUR_T never set; finish's own failures not reaching ue1prof3's exit code.
- **Not proven by any of that:**
  - anything on `.124`;
  - g2on3's per-call log volume under UT and Deus Ex. The only real UE1 log, Unreal Gold's, has
    four lines;
  - whether 094i, with TRILIST, runs cleanly under GlideDrv;
  - whether `fbshot` during UT or Deus Ex disturbs the game. The pictures are untimed;
  - the parallel bench fix's exact behaviour;
  - the stop path against the real agent and games. That covers `graceful_kill` on a UE1 game under
    g2on3, how long a real round and bench take to die on TERM, and a picture's `fbshot` racing the
    cleanup.

## Files

| file | what |
|---|---|
| `run_ue1gate.sh` | the step |
| `steplib.sh` | stop requests, `bgrun`, `kill_tree` (by pid) and `move_aside`, for this step and `../ue1prof3/` |
| `cells_ue1gate.json`, `cells_pic_{ut,ug,dx}.json` | the timed cells and the three picture cells |
| `g2on3_check.py`, `test_g2on3_check.py` | the checker (`cells`, `verify`, `report`) and its tests |
| `ue1step.py`, `test_ue1step.py` | the box helpers (`clear`, `fetch`, `unstage`, `close`, `g2on3sys`, `picture`, `bat`) and their tests |
| `sim/` | the offline end-to-end simulation of this step and of `../ue1prof3/`. `run_sim.sh` runs one case and `test_sim.py` runs them all. It talks to no box |
| written by a run | `g2on3/<cell>.log`, `g2on3_check.txt`, `g2on3_check_pic.txt`, `round/`, `round.log`, `pic_<t>.{json,png,txt}`, `round_pic_<t>/`, `round_pic_<t>.log`, `box_state_*.txt`, `local_glides_*.txt`, `aa_*.txt`, `clear_*.txt`, `fetch*.txt`, `pic_clear.txt`, `unstage.txt`, `close.txt`, `reboot.txt`, `selftest.txt`, `cells_check.txt`, `g2on3sys.txt`; an earlier run's in `prev_<MMDD_HHMMSS>/` |
