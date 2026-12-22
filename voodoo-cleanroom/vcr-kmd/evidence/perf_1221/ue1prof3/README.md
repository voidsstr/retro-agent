# UE1 profiles on 094i, with g2on3 pointed at it (clean-room lane, `.124`, written 2026-12-22, RUN 16:11-16:50)

**Status: RUN on 2026-12-22, 16:11-16:50, rc 0.** The result is below. The sections after it are
the step as it was written before the run.

## Result

**094i's TLSFAST removed `TlsGetValue` from every UE1 frame, but most of its time moved into our Glide
rather than disappearing.** Every cell ran over the Glide its arm names (g2on3's own log, "all 3
cell(s) ran over the Glide 3 their arm names" in each round). The box was put back as found.

| | UT 436 | Unreal Gold | Deus Ex |
|---|---|---|---|
| `kernel32!TlsGetValue` from glide3x: 094g (`../ue1prof/`) | 2.7 % | 2.2 % | 2.8 % |
| `kernel32!TlsGetValue`: 094i (this step) | not in the frame | not in the frame | not in the frame |
| `kernel32.dll`, whole module: 094g / 094i | 2.6 / 0.1 % | 2.0 / 0.1 % | 2.7 / 0.1 % |
| our `glide3x.dll`: 094g / 094i | 15.4 / 17.0 % | 23.4 / 25.6 % | 13.8 / 16.1 % |
| **glide3x + kernel32: 094g / 094i** | **18.0 / 17.1 %** | **25.4 / 25.7 %** | **16.5 / 16.2 %** |

- **The saving is under one point of the busiest thread**, against 2.2-2.8 % that `TlsGetValue` held.
  That matches `../ue1gate`'s fps: UT +0.2 %, Unreal Gold +0.3 %, Deus Ex +1.5 % (noise) [V].
- **So the lookup was not the call; it is the lookup's memory access** [I]. TLSFAST reads the slot
  through the TEB inline, and the samples that sat on `TlsGetValue` now sit on the Glide entry points
  that make the lookup (`GR_DCL_GC`). A single-context fast path (one global `gc`, guarded) is the
  remaining lever there. It is worth at most about 1-2 % of a UE1 frame, because the game's own
  modules take 71-80 %.
- **Our Glide's top functions under 094i** (`prof_*.flat.txt`):
  - UT: `__grValidateTMUState` 2.1 %, `__grTex2ppc` 1.9 %, `__grDrawVertexList` 1.7 %,
    `__grTexDownloadPalette` 1.4 %, `__grValidateState` 1.2 %, `__grChipMask` 1.0 % (already
    redundancy-checked: real changes only), `__grEnableSliCtrl` 0.8 % (called from `grLfbUnlock`);
  - Unreal Gold: `__grTexDownload_Default_8_WideS` 5.5 % (+ `_16_WideS` 1.0 %), `__grSstStatus` 3.0 %
    and `__grBufferNumPending` 2.3 % (waiting on the board at 180 fps), `__grValidateTMUState` 2.0 %;
  - Deus Ex: `prof_dx.flat.txt`.
- **`__grEnableSliCtrl` in UT means GlideDrv takes LFB locks in its steady frames** [I]. The FIFOSTAT
  trace step (`../../perf_1222/glide094l_fifostat`, queued) counts them, and the shadow-FIFO design
  treats each unlock as a drain.

**The question:** did 094i's TLSFAST remove `kernel32!TlsGetValue` from the UE1 titles' frame? On
0.94g it took 2.7 / 2.2 / 2.8 % of the game's thread (UT 436 / Unreal Gold / Deus Ex) in
`../ue1prof/`, and 2.8 / 2.2 / 2.8 % in `../ue1prof2/`. Both of those profiled 0.94g.

## Why again

- **`../ue1prof2/` was meant for 094i and ran 0.94g.**
  - These titles reach Glide 3 through system32's g2on3 (`2902ff25`).
  - g2on3 loads its Glide 3 by full path: `FX_G2ON3_GLIDE3`, else beside itself, else the system
    directory (`g2on3.c` `g3_open`). It never loads the copy the `+ours` lanes stage in
    `<root>\System\`. See `../ue1gate/README.md`.
- **ue1prof2's module check could never have passed, even with g2on3 pointed correctly.** It was
  what caught that run, and nobody had noticed this second problem:
  - `v56k_bench.py` removes the staged copy at the end of every cell (`v56k_bench.py:4815`).
  - `ue1prof.py collect` downloads the modules after the round, by which time the file is gone.
  - So a profile that really did run 094i would have recorded `could not be fetched` with no md5.
    The check would have said "NOT 094i's", and 094i's functions would have had no names.

## What changed from `../ue1prof2/`, and nothing else

- **Every cell** (`cells_{ut,ug,dx}.json`: warm-up, profiled, unprofiled, all `+ours`) adds:
  - `--env FX_G2ON3_GLIDE3=<root>\System\glide3x.dll`: the file the lane stages, 094i `877684c2`;
  - `--env FX_G2ON3_LOG=C:\vcr\g2on3_ue1prof3_<cell>.log`. The prefix does not start `ue1prof_`, so
    `ue1prof.py cleanup` leaves these logs alone.
- **The g2on3 logs** are removed before the first title and listed gone, because g2on3 appends.
  After each title's round they are fetched and checked with `../ue1gate/g2on3_check.py verify`.
  Every cell must say `over <root>\System\glide3x.dll`, or the title is marked "NOT all 094i's".
- **`ue1prof.py` (one change).** When the box's copy of a module is gone, the module is
  `<root>\System\glide3x.dll` of a UE1 title, and its `SizeOfImage` equals that of the file in
  `V56K_CLEANROOM_GLIDE`, the module is named from that local file.
  - 094i's `SizeOfImage` is `0x1e7000`; 0.94g's is `0x1e3000`. vcrsamp's module size column is
    `SizeOfImage`, so the two cannot be confused.
  - The note says so on the module's line, and it says that **the md5 there is the LOCAL file's**,
    not one read on the box: "named from V56K_CLEANROOM_GLIDE ... by path and SizeOfImage 0x1e7000;
    the md5 is that LOCAL file's, not read on the box".
  - Anything else not fetched stays `could not be fetched`.
  - With this change, `icdprof` names 094i's functions from the unstripped
    `glide094i/glide3x_h5_094i_c_877684c2.dll`.
  - **So the step's module check is a path and `SizeOfImage` match, not an md5 proof** (review
    2026-12-22, finding 5). It says so: "the profiled System\glide3x.dll matches 094i 877684c2 by
    path and SizeOfImage (md5 of the local file; the box's copy was gone) - with g2on3's check
    above, 094i's".
    - What proves which Glide ran is g2on3's own log, `over <root>\System\glide3x.dll` in every
      cell.
    - The bench also reads the staged copy back and compares its md5 with that local file before the
      game starts (v56k_bench.py:3436-3446).
    - A line whose md5 was read on the box (the copy still there) says "read from the box".
- **`tlsanswer.py` (new) gives each title's answer** (`tls_<t>.txt`): the TlsGetValue row, the
  `kernel32.dll` and `glide3x.dll` module rows, and one verdict.
  - A missing TlsGetValue row counts as "not in the frame" **only if kernel32's exports were read**
    (an md5 and `--exports` on its `modules_<t>.txt` line).
  - Without them icdprof cannot name a kernel32 address, so the row is missing whatever the code
    did. The offline simulation produced exactly that case (below). It now prints
    "NOT an answer" and exits 1.
  - "Not in the frame" is bounded, not zero: the flat file lists the top 60 functions, so the line
    names the last share listed and kernel32's whole share.
- **Other additions:**
  - system32's `glide2x.dll` must be g2on3 `2902ff25` before anything runs;
  - a staged copy a dead bench left behind is removed at the end, only if it is `877684c2`;
  - the script now **exits 1** when any title's profile is not 094i's or has no answer, or when the
    box is not as found afterwards, its own cleanup included. ue1prof2 exited 0 once past its
    opening checks, whatever its profiles said.
- **Added after review 2026-12-22:**
  - **A title whose `ue1prof.py collect` fails has no answer** (finding 1). collect returns 1 before
    `analyse()` when there is no profile, and `analyse()` is the only writer of `modules_<t>.txt` and
    `prof_<t>.flat.txt`. So the step prints "collect rc=1 - no profile collected and named: NO
    ANSWER for <t>", reads neither file, and exits 1.
  - **A re-run in the same folder first moves every output of the earlier run to
    `prev_<MMDD_HHMMSS>/`.** It used to move only `g2on3/`.
    - The reviewer's repro: a re-run in which dx's collect failed graded the earlier run's
      `modules_dx.txt` and `prof_dx.flat.txt` ("is 094i 877684c2", "STILL IN THE FRAME"), and the
      step exited 0. The sim reproduced exactly that on the original script, with
      `run_sim.sh --again ue1prof3 SIM_NOPROF=dx`.
    - The files the opening checks have just rewritten stay: `selftest.txt`, `cells_check.txt`,
      `box_state_before.txt`, `local_glides_before.txt` and `g2on3sys.txt`. The queue's
      `run_ue1prof3.log` is never moved.
    - The cells' dry run now writes into a scratch directory. It made its `round_<t>/` in this
      folder, which a first run would then have moved aside as "earlier".
  - **A TERM, HUP or INT is a stop request** (finding 3; `../ue1gate/steplib.sh`, as in
    `../ue1gate/README.md`, "Stopping it, and running it again").
    - The running round ends at once, with every process below it, by pid.
    - The cleanup closes any UE1 game first (`ue1step.py close`).
    - When the stop came inside a title's profile, `ue1prof.py collect <t>` takes what vcrsamp wrote
      and ends it the safe way: its stop file, and PROCKILL only once its game is gone.
    - It then removes vcrsamp's files and the g2on3 logs, unstages, checks the box as found and
      releases the hold.
    - It exits 1, "STOPPED on request (<signal>) - no answer from this run".
    - Before this, the sim showed (on the original script, TERM in `ut_warm`) the round orphaned, exit
      143, the hold released, and vcrsamp, the game and the staged copy all left on the box.
- **Everything else is ue1prof2's:**
  - one clean cfg 5 boot, `deployhold` for 120 min;
  - per title: warm-up, then the profiled run (vcrsamp at 1 kHz, the second game process), then an
    unprofiled run;
  - vcrsamp's files removed at the end;
  - the box checked as found before and after. Either reviewed state is accepted: 0.94g + ICD
    0.1.100, or 094i + ICD 0.1.104 after `deploy0104`. The profiled DLL is the staged 094i in both.

## Reading the answer

| `tls_<t>.txt` says | meaning | next |
|---|---|---|
| `NOT IN THE FRAME` (kernel32's exports read) | TLSFAST's fast path is taken under GlideDrv: the 2.2-2.8 % is gone | compare `glide3x.dll`'s module share with ue1prof2's 15.0 / 23.7 / 13.8 % |
| `STILL IN THE FRAME`, about 2.5 %, its callers in `glide3x.dll` (`prof_<t>.stacks.txt`) | the fast path is not taken | read `_GlideRoot.tlsIndex` on the box (see below) |
| `STILL IN THE FRAME`, a small share, other callers (the game, `msvcrt.dll`) | the fast path is taken; what is left is someone else's | nothing for Glide |
| `NOT an answer` (rc 1) | kernel32.dll was not fetched, or the profile is missing | look at `modules_<t>.txt` and `collect_<t>.txt` |
| no `tls_<t>.txt`; the step says `NO ANSWER for <t>` (rc 1) | collect failed: no profile to name | read `collect_<t>.txt` and `prof_<t>.log` (vcrsamp's own log) |

- **When 094i falls back to `TlsGetValue`** (fork `retro3dfx-094i` `2b5366c`, `gthread.c:41-43` and
  `h5tlsfast.h`): on Windows 9x, for a TLS index of 64 or more, with `FX_GLIDE_TLSFAST=0`, and
  before `initThreadStorage` or after `freeThreadStorage`. Only `.124`'s XP applies here, so a
  fallback means the index or the switch.

- icdprof names an address by the nearest export at or below it, so `~TlsGetValue` is TlsGetValue or
  code placed after it (`icdprof.py`'s docstring). That caveat applied to ue1prof and ue1prof2 too.
- ue1prof2 showed that the same DLL, one day apart, repeats within about half a point. A change smaller
  than that is not a result.

## Checked offline (no box, no network)

- **`test_ue1prof_staged.py`: 7 tests.**
  - The real builds' `SizeOfImage`.
  - A removed staged copy is named from `V56K_CLEANROOM_GLIDE`, and its note says the md5 is the
    local file's. One mutation is caught: the note in its old wording.
  - ue1prof2's own `ue1prof.py` leaves it unnamed: that is the latent bug.
  - A wrong size stays unnamed, and a copy still on the box is hashed from the box.
- **`test_tlsanswer.py`: 12 tests**, on ue1prof2's real profiles and edits of them. Five mutations are
  each caught: unread exports accepted, an md5 without `--exports` accepted, another module's
  TlsGetValue accepted, the function table never ending, and "no kernel32 sample" refused.
- **The ue1gate tools' tests** (`../ue1gate/`) and `bash -n run_ue1prof3.sh ../ue1gate/steplib.sh`.
- **The bench's dry run** on the three cells files under a socket guard: rc 0, both `--env` on every
  cell.
- **The whole script, simulated end to end:** `../ue1gate/sim/run_sim.sh ue1prof3 [SIM_...=...]`, in a
  scratch copy of the repo built from this worktree.
  - The fake agent emulates vcrsamp: a profile appears when the second game process starts, and it is
    ue1prof2's real profile with the module line rewritten. The fake also emulates g2on3 and the
    bench's removal of the staged copy.
  - The guards and stubs were: no sockets, no `/mnt`, stubbed reboot, deployhold and box-state tools,
    and fast sleeps. The fake kernel32 has a single export.
  - Outcomes:

    | case | rc | what the step printed |
    |---|---|---|
    | all right | 0 | "matches 094i 877684c2 by path and SizeOfImage (md5 of the local file; the box's copy was gone)" for all three titles, 094i's functions named, a TlsGetValue verdict per title |
    | the old fault | 1 | every cell FAILED its g2on3 check, every profile "NOT 094i's" |
    | kernel32 not fetchable | 1 | "NOT an answer" for all three |
    | box state wrong afterwards | 1 | "NOT as found" |
    | no profile for ug (`SIM_NOPROF=ug`) | 1 | "NO ANSWER for ug", nothing of ug graded; ut and dx answered |
    | the reviewer's case: a re-run in the same folder, dx with no profile | 1 | the earlier outputs moved to `prev_*/`, "NO ANSWER for dx", no dx verdict, no file of the first run left outside `prev_*/` |
    | TERM while ut's vcrsamp waits for its game (`ut_warm`) | 1 | STOPPED; the round ended with the step; the game closed; vcrsamp "ended by its stop file"; the box as found; the hold released |
    | HUP to the whole process group in ug's profiled cell | 1 | the same |
    | a game nothing ends, left running by `dx_t` | 1 | "STILL RUNNING after 3 pass(es)", "a glide3x.dll is left", "exit 1: the cleanup above left .124 not as found" |
    | TERM in `dx_warm`, the game nothing ends | 1 | the same, with STOPPED |

  `../ue1gate/sim/test_sim.py` runs all of them, with ue1gate's. The mutations it catches here: only
  `g2on3/` moved on a re-run, a failed collect not caught, a failed collect that does not fail the
  step, both reverted together (rc 0 again), the dry run writing into this folder, no stop traps,
  a stop that does not end the round, the cleanup without `close` or without the vcrsamp collect,
  CUR_T never set, and the cleanup's failures not reaching the exit code.

  The simulated TlsGetValue numbers are the replayed 0.94g profile seen through a fake kernel32.
  **They are not results.**
- **Not proven by any of that:** anything on `.124`; whether TLSFAST takes its fast path under UE1;
  and 094i's behaviour under g2on3 and GlideDrv. `../ue1gate/` is the first run of 094i under these
  titles, so run it first.

## Files

| file | what |
|---|---|
| `run_ue1prof3.sh` | the step (needs `../ue1gate/g2on3_check.py`, `../ue1gate/ue1step.py` and `../ue1gate/steplib.sh`) |
| `cells_{ut,ug,dx}.json` | ue1prof2's cells plus the two `--env` |
| `ue1prof.py`, `test_ue1prof_staged.py` | ue1prof2's helper with the one change above, and its tests |
| `tlsanswer.py`, `test_tlsanswer.py` | the per-title answer and its tests |
| written by a run | as `../ue1prof2/`, plus `g2on3/<cell>.log`, `g2on3_check*.txt`, `tls_<t>.txt`, `fetch_*.txt`, `clear_*.txt`, `unstage.txt`, `close.txt`, `collect_stop_<t>.txt` (a stop inside a profile), `g2on3sys.txt`, `selftest.txt`, `cells_check.txt`; an earlier run's in `prev_<MMDD_HHMMSS>/` |
