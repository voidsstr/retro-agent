# NV10 stage S4 on `.124`, a reduced S6 step: run 2026-12-23, INVALID (a person took over the box)

Clean-room lane, 2026-12-23. Our MesaFX ICD over our h5 Glide on the Voodoo 5 6000 in `.124`, cfg 5
(4 chips, no AA), under our kernel driver `vcr-kmd`.

- **What it is:** the first run on silicon of DOOM 3's NV10 back end. The ICD emulates
  GL_NV_register_combiners, and the back end is opt-in through `RETROGL_NV10`. Stage S4 draws P4, the
  specular exponent pass, in the `flat` mode. Until now S4 has run on the host, in Wine and in Docker
  only (`q2once` worktree, `vcr-kmd/evidence/perf_1223/icdnv10s4/README.md`).
- **Why reduced:** this is the design's S6 gate (`voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md`
  §7, "The `.124` gate (S6)") cut to arms A, B and C at 640x480. Arms D, E and F need S5's `ratio`
  mode, and F needs `fold`; neither exists yet. The other items left out are listed under "Not in this
  step".
- **Run 2026-12-23 19:41-20:35: INVALID, no answer stands.** Only the warm-up ran. Then a person
  at `.124` took the box over, and the step stopped without arms A, B or C. Details in "The 12-23
  run" below.

## The 12-23 run

`run_step_1223_194146.log`, `round_s6a/d3_warm/`. The step waited in its preflight while the CS:S
A/B chain and the first census attempt used the box, and started at 20:13:47.

- **The warm-up W (A's knobs, not a result) ran to the end on S4's ICD:** DOOM 3's timedemo, 2148
  frames in 179.7 s = **12.0 fps**, the same as the plain 0.1.106 build's 12.1 fps in the PGO step
  that afternoon (`round_s6a/d3_warm/qconsole_after_by_hand.log`). NV10 was mode 0, so
  GL_NV_register_combiners was not advertised. The ICD's shutdown was clean: context deleted,
  board closed, and `grGlideShutdown` returned (`round_s6a/d3_warm/icdlog_after_by_hand.log`).
- **DOOM 3 was slow to exit:** the bench sent WM_CLOSE at 20:23:15, and `DOOM3.exe` was still in
  the task list at 20:23:53, although both logs show its shutdown finished.
- **At 20:23:54 a person at the box closed the agent's console.** The agent logged
  `console control event 2` (CTRL_CLOSE_EVENT) and shut down. agentwd started it again at 20:25:04.
  The bench lost the agent mid-cell (`v56k_bench exit 3`), and the step skipped the rest.
- **At 20:24:11 the person started Quake 2 from its launcher,** while no agent ran. Its FAVAPPLY
  launch pass is in the agent log. Quake 2 loads the system ICD, so it runs on S4's build
  (`scope quake2.exe`, NV10 mode 0).
- **The put-back did not close their game.** `games_gone.py` then waited 300 s for every game on the
  box and then sent each a WM_CLOSE (no longer: see "Done before the re-run"). Its third try was
  paused (SIGSTOP at 20:30:43) and then killed (20:34:41) before it got that far. The end path then
  left the ICD alone and KEPT the hold for 720 min, until 08:35. `restore_icd.py` also refuses while
  `quake2.exe` runs.
- **The box at 20:35:** `system32\retroicd.dll` is S4's `26623b36`, not `aa5b20e2`. Everything
  else is as found: system32's Glide `d2c099dc`, both game-local retrogl copies `aa5b20e2`, no stray
  glide3x. DoomConfig.cfg's `r_renderer` is put back to `best`. DOOM 3's key was checked by hand at
  20:41 and is intact (`d3cfg_key_by_hand.txt`).
- **`putback_after_user.py`** (started 20:37, log `putback_by_hand.log`) checks `PROCLIST` every
  180 s. After two idle looks in a row it runs the restore below: `restore_icd.py --local`,
  `d3cfg.py key`, `box_state.py` against `box_state_before.txt`, and `local_glides.py`. A look is idle
  only when every process is one of the box's ordinary background ones. It never releases the hold.

**Done before the re-run (2026-12-23, after the run; not yet run on the box).** The put-back treated
every game on the box as the step's own, and nothing asked whether a person was using the box. Both are
fixed. A review that evening found the first fix too thin in several places; those are fixed too
(marked "review"). `tests/python/test_boxbusy.py` pins them, and it runs `run_step.sh` itself, whole,
on stub tools in a scratch tree: fifteen runs (an idle box; the refusals; a look that is not idle
before a piece or the pictures; a failed piece or picture run; someone else's game). All fifteen fail
against the 12-23 version of the step.
- **The preflight asks the box twice** with `scripts/fleet/boxbusy.py 192.168.1.124 --wait 300 --every
  60`: two looks in a row, 60 s apart, each one `PROCLIST` and one `WINLIST`, read-only (review: one
  look is a snapshot, and on 12-23 the first piece safe-rebooted the box 3 s after the preflight). A
  look is idle only when every process is one of the box's ordinary background ones
  (`putback_after_user.py`'s set, plus what idle boxes were measured to run) and the focus is on the
  desktop, the agent's own console while it is minimized, the screensaver, or nothing. Busy (the
  processes and the focused window are named) and "could not be asked" both count against the box:
  when unsure, the answer is busy. No two idle looks within 300 s means the step refuses
  (`BOXBUSY_WAIT`, `BOXBUSY_EVERY`). The host-side checks then run again. A dry run prints the looks
  instead of taking them, and runs `boxbusy.py --selftest`.
- **One more look before everything the step starts on the box** (review): one `boxbusy.py` look,
  kept in `boxbusy.txt`, before every piece, before S4 goes on for the pictures and before each picture
  run. Busy or no answer stops the step there, and nothing more is started. Between pieces the bench
  has closed its own DOOM 3, so an idle box reads idle.
- **The agent's console counts as idle only while it is minimized** (review, `boxbusy.py`). The agent
  starts its console minimized (agent 1.90.0+), and WINLIST lists a minimized window at
  (-32000,-32000). A restored agent console in the focus was opened by somebody, and on 12-23 the
  person did exactly that before closing it. It now reads busy, and so does a focused agent console
  that WINLIST does not list.
- **`games_gone.py --mine`** everywhere the step calls it: in `put_back`, before the pictures' ICD and
  after each picture run. Only DOOM 3, the one game the step starts, is waited for and asked to close.
  Any other game `games_gone.py` knows (Quake 2 here) means the box is in use by someone else: exit 4,
  the game is named, and **nothing** is sent to any game. The step's own DOOM 3 is not closed either
  while the other game runs, because the ICD must not be swapped under that game anyway. `put_back` then
  leaves the ICD as it is, makes no second try, and KEEPS the hold (`NOT PUT BACK`, 720 min), as for a
  game that will not close. During the run, exit 4 stops the step.
- **`--mine doom3.exe` only while the step's DOOM 3 may still run** (review). That window opens when a
  piece or a picture run starts. It closes when that run ends with 0 (the bench and `d3shots_s6a.py`
  close their own game) or when `games_gone.py` finds no DOOM 3. Outside it the step passes
  `--mine none` (new in `games_gone.py`): every game is then someone else's, a DOOM 3 too, and is never
  closed.
- **`put_back` asks `boxbusy.py` too** (review). Once `games_gone.py` finds no game, one look comes
  before anything is written to the box. Busy or no answer counts as exit 4: the ICD, the CD key and
  `r_renderer` are all left alone, and the hold is KEPT. On exit 4 `d3cfg.py put` no longer runs either
  (review: it could rewrite DoomConfig.cfg under them).
- **By image, not by pid:** the step never sees the pid of the bench's DOOM 3 (the bench starts it
  through its own batch file). So while that window is open, a DOOM 3 a person starts reads as the
  step's own: in the middle of a piece, or after a piece that failed. Outside the window, any DOOM 3 is
  someone else's. **Still not asked** (review): inside one `v56k_aa_round.py` invocation, between its
  safe-reboot and the bench's launch, and in `safe-reboot.py` itself. The first piece reboots seconds
  after a look. Both tools are shared by every bench, so this change does not touch them.
- **The census run** (`../css_fs/census_run.py`, stopped at 20:31 for the same reason: it deploys a
  display driver and restarts the box) refuses too when `boxbusy.py` says busy or cannot ask. With
  `--wait` it also waits until the box is idle. It looks once more before the deploy, before each play
  and before `d3dprobe` (review), and `css_td.py` refuses to launch over an `hl2.exe` that is already
  running.

## The ICD

`opengl32_retail_v0.1.107-nv10_26623b36.dll`. This is the S4 **review's** DLL:
- md5 `26623b36a70aae11c9b9b8530ebeac0d`, 3,039,823 bytes;
- fork `retro3dfx-gl` `6406e7a`; GL_VERSION tag `[voodoo-cleanroom 0.1.107-nv10]`;
- copied with `cp -p` from the `q2once` worktree's `perf_1223/icdnv10s4/`. Never committed (`.gitignore`);
  `MD5SUMS` records it.

S4's own DLL, `2f1a1a9c`, was superseded by that review and is not used here. With `RETROGL_NV10` unset,
S4's record shows this DLL equal to 0.1.105: the extension string, the ARB path's Glide recording, and
the log apart from one `nv10: mode 0` line.

The bench's `doom3:retrogl` lane installs it as the **system ICD** (`C:\WINDOWS\system32\retroicd.dll`)
for every cell and reads it back. Arm A is therefore this DLL with the switch unset, not the 0.1.105 DLL
itself. For scale: the 0.1.106 gate measured 0.1.105 on this box at 12.1 fps for the same cell
(`perf_1223/icd0106/round_d3_a1`: 2148 frames in 176.9 s).

**No `V56K_ALLOW_ICD_DOWNGRADE`.** That variable exists to let the bench stage a clean-room build OLDER
than the newest one already on the box, which its guard otherwise refuses. `0.1.107-nv10` carries a
suffix: `v56k_bench._ver_tuple()` reads it as `None`, so `icd_downgrade()` never compares it with
anything. `icdpick_s6a.py` replays every `stage_icd` of every piece through the bench's own code,
with the guard on, over the box's state (0.1.100). It finds 0 refusals. It also refuses to run with
the allowance set, so the step can never stage S4 with the guard off.

## The arms

Every cell: `doom3:retrogl`, `timedemo demo1`, 640x480x32, cfg 5, vsync off (the bench's
`FX_GLIDE_SWAPINTERVAL=0` and `+set r_swapInterval 0`), `--max-run 1800`. Every arm sets
`image_useNormalCompression 1` and an explicit `r_renderer`.

| arm | `RETROGL_NV10` | `r_renderer` | cells | purpose |
|---|---|---|---|---|
| A | unset (`--env RETROGL_NV10=`, which writes `set RETROGL_NV10=`) | `arb` | a1 a2 a3 | regression arm (0.1.105's ARB path) |
| B | `flat` | `arb` | b1 b2 b3 | **must equal A**: the switch alone changes nothing for ARB |
| C | `flat` | `nv10` | c1 c2 c3 | the first NV10 result on silicon |

The exact cell arguments (`cells_s6a.json`, written by `mkcells_s6a.py`):

    A, and d3_warm:  --max-run 1800 --cvar image_useNormalCompression=1 --env RETROGL_NV10= --cvar r_renderer=arb
    B:               --max-run 1800 --cvar image_useNormalCompression=1 --env RETROGL_NV10=flat --cvar r_renderer=arb
    C:               --max-run 1800 --cvar image_useNormalCompression=1 --env RETROGL_NV10=flat --cvar r_renderer=nv10
    c_prof:          C's, plus --env RETROGL_PROF=C:\RETRO_AGENT\cr\prof_s6a_c.txt --env RETROGL_PROF_FRAME=1000

The order is `d3_warm a1 b1 c1 a2 b2 c2 a3 b3 c3`. `d3_warm` (A's knobs) warms the caches after the
boot and is not a result. The three runs per arm alternate.

## What the step does, in order

1. **Refuses to start** (`run_step.sh`, preflight: host-side reads, then two read-only looks at the box,
   then the host-side reads again), unless all of these hold:
   - no other job holds `.124` (`scripts/fleet/deployhold.py show`);
   - no CS:S job runs (`css_fs/css_fs_ab.py`, `css_fs/census_run.py`);
   - no queue step `icd0106pgo/run_step.sh` runs;
   - no other `scripts/benchmarks/v56k_*.py --host 192.168.1.124` process runs;
   - **nobody is using `.124`**: `scripts/fleet/boxbusy.py 192.168.1.124 --wait 300 --every 60` exits 0,
     that is, two looks in a row, 60 s apart, both read idle. If they do not within 300 s, the step
     refuses: the box is busy, or it could not be asked. The output names the processes and the focused
     window.

   The process patterns are anchored, so a pattern never matches its own `pgrep`. Each match is shown
   with its PID and start time and is **never killed**. The step also refuses when:
   - `box_state.py` reads anything but the expected state: system32 glide3x `d2c099dc`, ICD 0.1.100
     `aa5b20e2` in system32 and beside Quake II and III, and no glide3x.dll beside DOOM 3, Quake II or III;
   - `local_glides.py` finds a glide3x.dll beside any game;
   - an earlier run's evidence is in the folder.

   A refusal before the hold leaves no file behind, so the next attempt is not refused for it.
2. **Holds `.124` off autodeploy:** `perf_1221/icd0105/gatebox.py hold --by "icdnv10s6a/run_step.sh pid
   <pid>" 300`, refreshed to 300 min before every step. It then sets the traps.
3. **Reads DoomConfig.cfg's `r_renderer`** (`d3cfg.py get`) so it can be put back. The arms'
   `+set r_renderer` is archived at every clean quit. The file itself is never printed or saved: it
   holds `com_guid`, which is derived from the CD key. A read that fails stops the step before any
   piece. The agent's DOWNLOAD returns nothing on any error, so `get` records `nofile` only when a
   DIRLIST of `C:\Games\Doom3\base` shows DOOM 3's `.pk4` files and no `DoomConfig.cfg` (names
   compared case-insensitively). The key stays where the box has it. The bench's `ensure_key` checks
   it before every launch, after the close and after the cell, and `put_back` checks it once more with
   the same code (`d3cfg.py key`), because a cancelled bench does neither the close nor the check
   after it.
4. **The nine timed cells plus the warm-up, one `v56k_aa_round.py` invocation each:**

       V56K_CLEANROOM_ICD=<S4 dll> python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
         [--no-reboot] --stop-on-cell-failure --no-shots --cell-timeout 2400 \
         --cells-file .../cells_s6a.json --only <cell> --outdir .../round_s6a/<cell>

   - Before every piece, one `boxbusy.py` look (kept in `boxbusy.txt`). Busy or no answer stops the
     step before the piece starts anything on the box.
   - Only the first piece, `d3_warm`, reboots: the step's one clean cfg 5 boot, through
     `safe-reboot.py` (the activation check and the PXE hold). Every later piece passes `--no-reboot`.
   - There is one invocation per cell because the bench deletes `C:\retrogl.log` as it stages a DOOM 3
     cell. The ICD log is cleared before each piece and fetched after it (`icdlog_<cell>.log`), with its
     `nv10: mode`, `nv10 totals:` and `nv10 p4:` lines.
   - After every C piece, `gatebox.py alive` asks whether the agent answers and the board still brings
     Glide up. A wedge stops the step.
5. **Pictures**, with S4 re-asserted as the system ICD and read back (`restore_icd.py --icd <S4> --want
   26623b36`). One `boxbusy.py` look comes before S4 goes on, and one before each picture run:
   - **arm A:** `d3shots_s6a.py --arm A --tag a`;
   - **arm C:** `d3shots_s6a.py --arm C --tag c --fbshot`.

   This is `perf_1219/lsplit/d3shots_ls.py`'s method: a batch file from the bench's own `launch_bat`
   with the arm's environment and cvars, ending `+timedemo demo1 +wait 300 +screenshot +wait 600
   +screenshot +wait 600 +screenshot +wait 300 +screenshot +wait 300 +screenshot`. That is five waits
   for demo frames 300, 900, 1500, 1800 and 2100, the fewest waits that reach them. DOOM 3's TGAs come
   back as `shots/<a|c>_640x480_<k>.png` and are deleted on the box.
   - The game is closed by its PID with WM_CLOSE (`taskkill /pid`, never `/f`, never by name).
   - For C, one `vcrctl fbshot --clut` is taken during play, after the second screenshot. It runs only
     when `vcrctl info` shows ClutRead armed (flags 0x2000) and Diag reads SliAA 0 and SliAALive 0.
     Otherwise it is skipped and the reason is recorded.
   - A moving demo photographs as horizontal bands from different frames, so the fbshot is a colour
     check (`tc_clut_applied` true, `tc_clut_kind` identity or ramp), not a still picture.
   - The engine screenshots are read before the colour table, so they show geometry and lighting, not
     colours.
   - The picture runs' own fps are not results. After each, `games_gone.py --mine doom3.exe` (`--mine
     none` once the run ended with 0, which means it closed its game) and `gatebox.py alive`. Exit 4
     (another game runs: someone else's) stops the step, untouched.
6. **`c_prof`:** one more C cell under `RETROGL_PROF`, with `gatebox.py profclear` first and
   `proffetch` after. The profile is resolved on the host with `scripts/benchmarks/icdprof.py` against
   S4's DLL and system32's Glide copy (`prof_c.txt`). Its fps are not a result: the profiler costs
   DOOM 3 about 1-2 % (`perf_1222/icd0105_d3redo`, one boot, the same knobs: 12.32 fps profiled
   against 12.47 and 12.56 unprofiled). It costs about 6 min; `NO_PROF=1` skips it.
7. **Puts the box back** (below), then writes `cmp_s6a.txt` with `cmp_s6a.py`.

## Run it

Not before `.124` is free. Start it by hand, detached, from a worktree that has this change: this
`run_step.sh`, `scripts/fleet/boxbusy.py` and `games_gone.py`'s `--mine none`. That is `master` once the
change has landed. **Not the css-v5 worktree as it stands** (at f9874b57): it has none of the three,
so a step started there is the unfixed 12-23 step, with no look at the box. Bring it up to that commit
first, or use a fresh worktree. A fresh checkout lacks two things:
- S4's DLL, which is never committed. Copy it in beside `run_step.sh` with `cp -p` from the q2once
  worktree's `perf_1223/icdnv10s4/` (md5 `26623b36`).
- Room for a new run. The 12-23 run's evidence is committed in this folder, and a real run refuses while
  it is there. Move it aside first: it is evidence.

    cd <that worktree>
    setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/run_step.sh \
      > voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/run_step_$(date +%m%d_%H%M%S).log 2>&1 < /dev/null &

- The log is dated because the shell opens the file, and with `>` truncates it, before the step runs.
  A second launch must not destroy an earlier run's log before the step refuses that run's evidence.
- `NO_PROF=1` skips `c_prof`; `NO_FBSHOT=1` skips the fbshot.
- The q2once queue runner (`perf_1221/queue_main_1222.sh`) resolves steps inside its own tree, so this
  step is not one of its queue lines.
- Exit 0 means the step ran whole and put the box back as found. Exit 1 means one of these:
  - a step did not finish;
  - the box was not put back as found;
  - `cmp_s6a.py` said `RESULT: INVALID`.

**Expected duration: about 1 h 25 min** (about 1 h 19 min with `NO_PROF=1`). The estimate is built
from the 0.1.106 gate's DOOM 3 cells (4:50-4:57 apart) and lsplit4's reboot piece (about 10 min):

| part | estimate |
|---|---|
| preflight, state reads, hold, DoomConfig read | 1 min |
| `d3_warm`, with the reboot | 10.5 min |
| a1-a3, b1-b3 at about 4.9 min each | 29.5 min |
| c1-c3 at about 6 min (C draws about 10 fps, plus a probe) | 18 min |
| pictures A, then C with its fbshot | 13 min |
| `c_prof` | 6 min |
| put-back, icdprof, compare | 4.5 min |

The hold is 300 min, refreshed before every step. The cells' own limit is 40 min each
(`--cell-timeout 2400`, in seconds). A picture run's own limits add up to about 46 min at worst.

## What PASS means

`cmp_s6a.py` (stdout to `cmp_s6a.txt`, sheets in `sheets/`) ends with one of three lines.

**`RESULT: VALID - PASSED on the numbers`** means all of these hold:
- **A = B:**
  - the mean fps differ by no more than the noise, which is the larger of the two arms' own spreads
    (max - min over three runs), with a floor of 0.5 %;
  - B drew nothing under combiners;
  - B's DOT3 draw count is within A's own run-to-run range, ±0.1 %.
- **C's `nv10 totals:` line** (the one with the most draws; the counters are cumulative) has:
  - draws above 0, and spec above 0;
  - `unknown 0` and no unknown program;
  - `soft 0` (both counts);
  - `to software 0` and `other 0`.
- **C's `nv10 p4:` line** has `drawn` equal to the spec count, and 0 setups outside TMU0.
- **Every picture is there:** all five frames of A and of C, at 640x480, none black.
- **The fbshot is clean**, if it was taken.

**The pictures still need eyes.** "C draws, with no black draws, seams or specks" is decided by looking
at the sheets. Each `sheets/s6a_<frame>.png` is a 2x2 sheet: A | C on top, the d3ref reference | |C - A|
x4 below. The reference is `perf_1217/d3ref`'s llvmpipe ARB2 frame, and it places the highlights only:
ARB2's lobe is a different curve. The numbers printed beside each frame say where to look:
- |A-ref| and |C-ref|;
- how bright the lit areas come out;
- the share of pixels lit in A and black in C;
- lone-pixel specks.

**`RESULT: VALID - NOT PASSED`:** the data is whole, and the answer is no. Examples: A != B, a bad
C counter, a missing or black frame, or a palette fbshot.

**`RESULT: INVALID`:** a result does not stand. Examples:
- a cell or log is missing, or a cell's status is not ok;
- the ICD drawing was not S4 (md5 and tag), or the Glide was not `d2c099dc`;
- a cell was not 640x480x32 cfg 5 on 4 chips, or did not render 2148 frames;
- an arm did not draw as its arm: for example, DOOM 3 did not report "NV10 path ENABLED (ACTIVE)" in C,
  or the ICD did not log `mode 0` in A;
- a B or C close was forced, which loses the totals the ICD writes as the context closes;
- a picture run was not on S4 or not on its arm.

**The cost of C against A is reported as measured, never judged.** The design's estimate is about
9.2-10.2 fps against ARB's 12.1 (§6.3, risk 2). Like LIGHTSPLIT, NV10 ships opt-in whatever it costs.
The design's "palette downloads close to 2 per specular interaction" is a `ratio`-mode (S5) criterion;
this step only reports the counts.

## The restore

`put_back` runs on every ending. The end path runs it before it marks the step clean. The EXIT trap
runs it whenever the step ends before that: on any failure, and on INT, TERM, HUP, USR1, USR2 or ALRM.
For a signal, the running step is first sent SIGINT, and a second SIGINT if it still runs after
180 s (`GATE_STOP_WAIT`). Only two of the step's tools clean up on it:
- `v56k_aa_round.py` runs its `finally` block: the diag read and the kernel's ring. Cfg 5 armed
  nothing, so there is nothing to disarm.
- `d3shots_s6a.py` runs its `finally` block: one WM_CLOSE to its own DOOM 3, by pid, if the game is
  still open, and its batch file deleted.

`v56k_bench.py` has **no cleanup on a cancel**. Its cell loop catches `Exception`, and the cancel
asyncio makes of a SIGINT is a `BaseException`, so the cancel goes straight through the bench. It does
not close DOOM 3, and it does not check the CD key after the close. `put_back` sees to both:
`games_gone.py --mine doom3.exe` closes the game and `d3cfg.py key` checks the key. The bench's only
`finally` blocks close its own agent connections, set the key file read-only again after a copy, and
remove its lock file (`v56k_bench.py` md5 54c0b054). A simulation of its cell loop on the host's
Python 3.14 showed the cancel skipping both the `except Exception` handler and the work after the
cell; only `main()`'s `finally` ran. On a second SIGINT, `v56k_aa_round.py` kills a `v56k_bench.py`
it is still waiting for.

Then the trap puts the box back. `put_back`:
1. refreshes the hold for 60 min;
2. up to three tries, 60 s apart, of `games_gone.py --mine doom3.exe` (`--mine none` once the step's
   DOOM 3 is known to be gone: see "Done before the re-run"), then one `boxbusy.py` look, then
   `restore_icd.py --icd perf_1219/icd0100/opengl32_retail_v0.1.100.dll --want aa5b20e2 --local`.
   `games_gone.py` waits up to 300 s for DOOM 3 to end, then sends WM_CLOSE and waits 120 s more; it
   never forces a close. `restore_icd.py` puts 0.1.100 back as the system ICD and as every game-local
   retrogl.dll that exists, each read back. The ICD is never touched while a game that loads it runs.
   **When someone else is using the box** (`games_gone.py` exit 4: another game runs; or no game runs
   and `boxbusy.py` does not read idle), nothing is closed and nothing is written to the box. There is
   no further try, and the hold is KEPT (below), as for a game that will not close;
3. `d3cfg.py key > d3cfg_key.txt`, once `games_gone.py` has found no DOOM 3 running and nobody else is
   using the box. It is the bench's own `Doom3.ensure_key`: it compares `base\doomkey` with the
   library's copy (read on the host), and copies the library's back on the box if they differ. It never
   prints the key;
4. `d3cfg.py put <the r_renderer it found>`, not while someone else is using the box. That edits only
   that line, keeps every other byte and the line endings, and reads the file back;
5. `box_state.py > box_state_after.txt`, which must exit 0 **and** equal `box_state_before.txt` byte
   for byte;
6. `local_glides.py`.

**The hold comes last**, and what happens to it depends on what `put_back` found:
- **Released** by name (`gatebox.py release --by`) when the box is as found where it matters to the
  next job: the ICD back, `box_state.py` equal to before, no `glide3x.dll` beside a game.
- **Kept** otherwise, and whenever someone else was using the box (a game the step did not start, or
  `boxbusy.py` not idle). It is refreshed to 720 min, deployhold's maximum, with a reason that starts
  `NOT PUT BACK`. Autodeploy and every job that checks holds then keep off `.124` until a person puts
  it back and releases the hold. The hold expires by itself after 720 min, like every hold. A stop at
  a look while someone uses the box ends the same way, even when the step had not yet changed the box:
  the step cannot tell that it is safe to release.
- A DoomConfig `r_renderer` or a CD key that could not be put back fails the step too, but the hold is
  released. DOOM 3 falls back to its best path when its renderer is missing. The bench checks the key
  before every DOOM 3 launch and refuses a launch it cannot put the key back for.

The step never touches another job's hold. It kills only the process groups it started itself
(`setsid` per step), and never by name. If the step itself is SIGKILLed, or it kept its hold, put the
box back by hand once nobody is using it. Work from the root of a worktree that has this change (see
"Run it"):

    python3 scripts/fleet/boxbusy.py 192.168.1.124 --wait 43200 --every 180     # exit 0 = idle twice in a row
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/games_gone.py --host 192.168.1.124 --mine none
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py \
      --icd voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll --want aa5b20e2 --local
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/d3cfg.py key
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/d3cfg.py put <value in d3cfg_before.txt>
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate/box_state.py
    python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/gatebox.py release --by "icdnv10s6a/run_step.sh pid <pid>"

`games_gone.py --mine none` exits 0 only when no game runs; it closes nothing. A DOOM 3 that the step
left open keeps `boxbusy.py` busy (the step was SIGKILLed in the middle of a piece, or the person's game
ran beside it). Once you know that DOOM 3 is the step's, `games_gone.py --mine doom3.exe` closes it
(WM_CLOSE, never forced). Then look again.

## The dry run

    cd <a worktree that has this change, with S4's DLL copied in (see "Run it")>
    DRY_RUN=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/run_step.sh \
      > voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/dryrun.txt 2>&1

It makes **no box contact** and writes no hold. What it does:
- runs the preflight's host-side checks for real and only reports them. `boxbusy.py`'s looks at the box
  (the preflight's two, and one before each piece, S4 for the pictures and each picture run) are
  printed, not taken;
- plans every piece through `v56k_aa_round.py --dry-run` under `perf_1223/icd0106/checks/guard.py`,
  which stops a run that tries to leave the process. Each plan must hold exactly one bench line;
- replays the ICD choice (`icdpick_s6a.py`, with the downgrade guard on, and its refusal of the
  allowance);
- prints both picture runs' batch files and box steps (`d3shots_s6a.py --plan`);
- runs the selftests of:
  - `d3shots_s6a.py` (9 simulated runs: the good C run and the good A run; refusals for a system ICD
    that is not S4's, a DOOM 3 already running and a CD key that cannot be put back; the fbshot
    skipped while multi-chip AA is live and while ClutRead is not armed; a game that does not close,
    never forced; a game stuck at its menu);
  - `d3cfg.py`: the `r_renderer` line edit; `get` against a simulated agent (a readable file, one
    listed but not readable, an empty listing, a DIRLIST refused, a file really absent); the CD key's
    exit status;
  - `cmp_s6a.py` (a good set built from real logs and frames, and a set with eleven planted faults);
  - `games_gone.py` (25 checks: the wait and close decisions as before, and `--mine`: someone else's
    game alone, beside DOOM 3, starting during the wait or after the close request - exit 4 and
    nothing sent to it; a `--mine` typo refused; `--mine none`: any game, DOOM 3 too, is exit 4 at
    once, no game is 0, a silent agent is 2, and `none` beside an image is refused);
  - `boxbusy.py` (24 checks on canned looks: idle `.124`, a game, an unknown process, Task Manager or an
    Explorer window in the focus, the agent's minimized console, the agent's console restored or not
    listed (busy), a launcher's console, the screensaver, no answer, an empty process list, a WINLIST
    without a focus, `--extra-background`, Win9x pids, and `--wait`'s two looks in a row);
- runs an `icdprof.py` smoke on a real DOOM 3 profile;
- runs `end_hold` both ways through the real `gatebox.py` and `deployhold.py`, under the guard, against
  a scratch hold folder in `dryrun/`. It never uses the fleet's hold folder, and removes the scratch one
  at the end. Box not as found: the hold is kept, 720 min, `NOT PUT BACK`. Box as found: the hold is
  released by name. Another job's hold is left alone both ways;
- runs `put_back` and `end_hold` on stub tools. Every tool they run is replaced by a stub, and
  `python3` by a shim that refuses any other script. The stub records `games_gone.py`'s `--mine`, so
  every case also checks that the put-back passes `--mine doom3.exe` while the step's DOOM 3 may run and
  `--mine none` once it is gone. Each of fifteen cases checks the exit status, the keep-or-release
  decision and the exact order of tool calls:
  - the box as found;
  - the box as found with the step's DOOM 3 known to be gone (`--mine none`);
  - DOOM 3 will not close;
  - the agent gone;
  - DOOM 3 closing on the second try;
  - `restore_icd.py` failing three times (`--mine none` after the first try found DOOM 3 gone);
  - `box_state.py` reading another state;
  - a `glide3x.dll` left beside a game;
  - only the `r_renderer` not put back;
  - the CD key not put back;
  - someone else's game (`games_gone.py` exit 4): no second try; the ICD, the key and `r_renderer`
    untouched; the hold kept;
  - DOOM 3 will not close, then someone else's game: no third try, the hold kept;
  - a DOOM 3 after the step's own was gone (`--mine none`, exit 4): a person's, never closed;
  - no game, but a person at the box (`boxbusy.py` exit 1): nothing written, the hold kept;
  - no game, and the box could not be asked (`boxbusy.py` exit 2): the same.

  Three deliberately broken copies of the step all failed the dry run: one always releasing the hold,
  one keeping it for 1440 min, and one not keeping it for a `glide3x.dll` left beside a game. Two
  more, on 2026-12-23 after the `--mine` change, failed it too: one not keeping the hold on
  `games_gone.py` exit 4 (both exit-4 cases read `gatebox_release` where the hold must be kept), and
  one calling `games_gone.py` without `--mine` in `put_back` (every case read `games_gone:ALL`);
- prints every box step in its place, and checks that the steps come in the plan's order.

Its output is `dryrun.txt`; the plans and selftest output are in `dryrun/`. It ends `DRY RUN OK` only
when every check passed.

The dry run recorded here was made on 2026-12-23 at 22:39, after the review's fixes, in the
`boxbusy` worktree, with `HOME` set to an empty scratch folder (and `PYTHONUSERBASE=~/.local`, so the
host's own Python packages still load). So its `deployhold.py show` read an empty hold folder, not the
fleet's. Its preflight's `no hold` is that scratch folder's state, not the fleet's.

## Not in this step, and why

From the design's S6:
- **Arms D (`ratio`), E (`ratio` + `r_skipSpecular 1`) and F (`fold`).** Those modes come with S5 and
  S7. With D gone, so are its pictures, its profiled run, and "D closer than C to the GeForce2".
- **C and D at 1024x768.** Left out to keep the step short and its one boot clean. It is a later step
  once C stands at 640x480.
- **cfg 7** (fps only). Left out for the same reason.
- **Still-view fbshots** (`map` + `setviewpos` + `g_stopTime 1`). Whether `g_stopTime` freezes the
  view on 1.3 is an open question in the design (§8). This step takes one fbshot during play instead.
- **Pictures of B.** The task scoped pictures to A and C. B = A is checked by fps and by B's counters
  (nothing drawn under combiners, the same DOT3 count). The design's "A = B in pictures" is not
  checked.
- **The GeForce2 reference** (`.184` was last listed with a GeForce2 GTS). It needs the operator's
  go-ahead and a fresh read of the inventory, because cards move. Only the d3ref llvmpipe reference is
  used.
- **S0d**, the Wine NV reference. It was never built.
- **The S4 review's R7 items** (S4 README, "R7 held, carried to S6"): `p4neg`, `p4cross`, `p4far` and
  `p4span` drawn by S4's probe on the box and captured with fbshot, and a texel-centre A/B (two lobe
  tables half a texel apart, judged against `nvref` within 3.02 + 2). These need the probe program and
  a harness for it on the box; this step runs DOOM 3 only.
- **The palette-downloads-per-interaction criterion.** It is meaningful for `ratio` (S5), so it is
  reported, not judged.
- **The design's ICD swap for the picture runs** (`d3shots_ls.py --icd/--expect/--keep`). Here S4 stays
  the system ICD through the whole step and is put back only once, at the end. `d3shots_s6a.py`
  refuses to run unless S4 is there.
- **The build and `bash tests/run_all.sh`.** These belong to S4's record (the review's DLL from
  `6406e7a`). They are not repeated here, because this folder may not change anything outside itself.

## Files

| file | what |
|---|---|
| `run_step.sh` | the step; `DRY_RUN=1` for the dry run |
| `mkcells_s6a.py` | writes `cells_s6a.json` and `pieces_s6a.txt`; `--check` (the step runs it first) |
| `cells_s6a.json`, `pieces_s6a.txt` | the 11 cells and their arms (W = the warm-up, P = the profiled C) |
| `icdpick_s6a.py` | replays every ICD stage through the bench's own code over the box's state |
| `d3shots_s6a.py` | the picture runs; `--plan`, `--selftest` |
| `d3cfg.py` | reads and puts back DoomConfig.cfg's `r_renderer` line; checks the CD key (`key`); `--selftest` |
| `cmp_s6a.py` | the compare; `--selftest` |
| `opengl32_retail_v0.1.107-nv10_26623b36.dll` | S4's DLL (not committed) |
| `MD5SUMS` | md5 of the DLL (with its source) and of every file above |
| `dryrun.txt`, `dryrun/` | the dry run's output, plans and selftest output |

Written by the run: `preflight.txt`, `box_state_{before,after}.txt`, `local_glides_{before,after}.txt`,
`d3cfg_{before,key,after}.txt`, `round_s6a/<cell>/` and `round_s6a/<cell>.log`, `icdlog_<cell>.log`,
`alive.txt`, `boxbusy.txt` (every look during the run), `shots/`, `shots_{a,c}.log`, `prof/`,
`prof_{clear,fetch}.txt`, `prof_c.txt`,
`cmp_s6a.txt`, and `sheets/`. The launch command writes `run_step_<MMDD_HHMMSS>.log`.
