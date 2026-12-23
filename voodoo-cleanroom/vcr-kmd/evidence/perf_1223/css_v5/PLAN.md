# Test plan: Counter-Strike: Source v34 on .124 (V5 6000, vcr-kmd D3D HAL), corrected after review

> **Note (2026-12-23, 16:30).** Written by a research workflow before run 7. Where it says "another session", it
> means this folder's own runs. The handle-table blocker it ranks is fixed and verified: see `README.md`, run 7.
> The rings over 500 KB are kept xz-compressed (`ring_runs5to6.txt.xz`, `ring_r56.tsv.xz`, `pre/ring_before.txt.xz`).

Lane: **clean-room** (the vcr-kmd D3D HAL). This plan was written on the host on 2026-12-23. Nothing in it has been
run by its author. The findings and the evidence are in `RESEARCH.md` beside it. Its review table maps each
reviewer issue to the step that fixes it.

The shorthands are the same as in `RESEARCH.md`:
- `R` is `/home/voidsstr/development/retro-agent/.claude/worktrees/css-v5`.
- `V` is `R/voodoo-cleanroom/vcr-kmd`.
- `E` is `V/evidence/perf_1223/css_v5`.
- `L` is `/mnt/retro-share/Files/Games-Library/CounterStrikeSourceV34`.
- `Q` is `/home/voidsstr/development/retro-agent/.claude/worktrees/q2once`.

Run every host command from `R`.

**Already done by another session (14:31-15:14); do not repeat it:**
- run 1, the staged launcher;
- runs 2, 3, 4 and 6, the Video Stress Test at 1280x960, 640x480 and 800x600;
- run 5, de_dust2 with 6 bots at 800x600.

**What this plan covers, in order:**
1. the map's CPU cost without bots;
2. a match at the mode the desktop shortcut uses (1280x960@85);
3. whether the game rewrites staged files;
4. after a G42 driver fix: textures, frame rate and a long run.

**Rules for every step:**
- D3D titles may run unattended (`V/docs/d3d-plan.md:161-163`, commit 31088869). So every stop condition below is
  one a script can check. Max Payne stays blocked; this plan does not touch it.
- Use one tool, with sequential calls, each on its own short connection. Run no second poller.
- Use LAUNCH for GUI programs, never EXEC.
- Never kill a process by image name. Never send ALT+F4: a script's ALT+F4 once restarted .124 (`F:3612`).
- Do not run vcrctl, vcrlog or fbshot while any process named hl2.exe exists (`d3d-plan.md:164`). "Gone" means
  PROCLIST shows no hl2.exe, matched case-insensitively, twice, 10 s apart.
- Keep mode switches at least 5 s apart (`d3d-plan.md:165`).
  - The game itself makes three per launch: 60 Hz, then the `-freq` rate 0.3-1.1 s later, then the desktop mode at
    exit (`RESEARCH.md` B7).
  - So keep launches few, and leave at least 30 s between an exit and the next launch.
- Reboot only through `scripts/fleet/safe-reboot.py`, after `LICSTATUS`.
- Never touch SliAA. Keep Source's mat_antialias and ScreenMSAA at 0.
- Use new names only: runs are called `plan_*` and write to `E/plan/`. Never overwrite a `css_run*` folder.

## Steps

### 1. Coordinate before touching .124

- **Run (host only):**
  - `python3 scripts/fleet/deployhold.py show 192.168.1.124`
  - `cat ~/.retro-fleet/autodeploy-holds/192.168.1.124.json`
  - `ls -lt --time-style=+%T E E/*/ | head -40`, to see new runs.
  - `ps -eo pid,args | grep -E '[q]ueue_main|[r]un_deploy|[g]amerun|[c]ss_bots|[p]lan_bots|[v]56k_|[s]afe-reboot|[v]crlog'`
  - `ls Q/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/deploy0104/READY`. It must be absent.
- **Expect:**
  - At 15:20 the hold read: by "deployhold.py (voidsstr)", why "CS:Source v34 D3D test on the V5 6000 (operator:
    launch it, unattended OK)", until 17:01:16. That is the other session's hold, not this plan's.
  - Its newest run was `css_run5_dust2_800`, which ended at 15:14:07.
  - At 15:20 none of those processes was running, and there was no READY file.
- **Do:**
  - Ask the holder, through the operator, whether its test is finished and whether it hands .124 over. Until it
    does, send nothing to .124.
    - If the holder cannot be asked and you must know whether a game is running, one read-only PROCLIST is allowed,
      and nothing else.
  - **Once it hands over,** take your own hold: `python3 scripts/fleet/deployhold.py hold 192.168.1.124 <min>
    "CS:S v34 PLAN.md runs (plan_*)"`. Write down the `why` and `until_text` it shows.
  - **Extending your own hold:** do it only when now + min is later than the current `until`, and keep the
    existing reason.
    - Every CLI hold has the same holder name, "deployhold.py (USER)" (`scripts/fleet/deployhold.py:115`).
    - A second hold rewrites the until and the reason without complaint (`:63-65`).
  - **The q2once queue:** ask the q2once session not to create `deploy0104/READY` until this plan is done.
    - Its `run_deploy.sh:38-39` takes a CLI hold under the same holder name, which replaces this one.
    - It releases on exit, which lifts whatever hold exists (`deployhold.py:119-120`).
    - It boots .124 clean (cfg 5).
- **Stop if:**
  - the holder does not hand over;
  - the READY file exists, or any of those processes is running;
  - the hold carries a `why` you did not write and its holder cannot be reached.

### 2. RAM upgrade: only if the operator fits more RAM before the runs

Skip this step if the RAM is not changing.

- **Run:**
  1. `LICSTATUS`, and read its `wpa` entry.
  2. `python3 scripts/pxe/pxe_server.py --arm 00:d0:b7:40:96:a9`. The hold lasts 21600 s.
     - .124's MAC is not in `scripts/pxe/pxe_config.json` `never_offer`.
     - A power-off by hand cannot go through safe-reboot.py, so this armed hold is what keeps the box from being
       re-imaged.
     - Then the operator shuts the box down at the console and fits the RAM.
  3. At power-on, the operator checks the BIOS clock. .124's real-time clock resets after a power loss
     (`F:3566`, `F:3618`).
  4. After the boot: `PING`, `HWPROFILE` (ram_mb, profile_hash), and `LICSTATUS` again. XP's activation counts
     memory as one hardware component; whether that matters on this box is UNVERIFIED.
  5. Publish the new hash:
     - Add `<new hash>\t@follows\tdec95d42ad08a34d` to `scripts/gamegate/overrides.txt` (the syntax is on line 14).
     - Publish with `python3 scripts/gamegate/publish_all.py 192.168.1.124`.
     - Check with `python3 scripts/gamegate/publish_all.py --verify-only 192.168.1.124`. With ollama off, marginal
       titles go to SPARK (9defe940).
     - Commit and push before any GAMESYNC.
     - `ee277ab842acd71b\t@follows\tdec95d42ad08a34d` (for a 1024x768 desktop) applies only while the RAM is
       unchanged. After the upgrade, 1024x768 gives a third hash.
  6. Delete `HKCU\Software\Valve\Source\cstrike\Settings` (step 10's method), so the next launch runs the
     autoconfig again and picks the new memory band. Run 1 showed that the autoconfig runs when the key is absent.
- **Expect:**
  - ram_mb is above 255, and the profile hash is new.
  - `--verify-only` shows CS:S `run` and Halo `run`.
  - At 512 MB the next autoconfig writes mat_picmip 1 ("memory [256-512)", `L/bin/dxsupport.cfg:376-382`).
- **Stop if:**
  - any LICSTATUS shows ActivationRequired=1 or a grace period;
  - HWPROFILE does not show the new RAM;
  - `--verify-only` reports 0 rows;
  - PING does not answer within 10 minutes of power-on. The box then needs a person.

### 3. Checks before any launch (no game running)

- **Run,** in this order:
  - `PROCLIST`, twice, 10 s apart.
  - `PING`, `HWPROFILE` and `SYSINFO`; write down the free RAM.
  - `EXEC wmic pagefile get Name,AllocatedBaseSize,CurrentUsage /value`
  - `REGREAD HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag`. Record every value, LogEntries and LogLevel included.
  - `REGREAD HKLM Software\RetroAgent`, and note `AIEngine` so that step 10 can restore it.
  - `EXEC C:\vcr\vcrctl.exe info`, then `... fifo`, `... reg 0` and `... reg 80024`. Note `log_next_seq` as N0.
  - `python3 V/tools/vcrlog.py fetch 192.168.1.124 --after <N0 - 300> > E/plan/ring_before.txt`. This is a small reply.
  - `DISPLAYCFG get` and `GAMERES`.
  - `GAMESYNC STATUS`, which only reads.
  - `REGREAD HKCU Software\Valve\Source\cstrike\Settings`. Save it as `E/plan/settings_before.json`; it is the
    snapshot that step 10 restores.
  - `REGREAD HKCU Software\Valve\Source\Settings`, and record the value names only.
  - `REGREAD HKCU Control Panel\Desktop`, and note ScreenSaveActive and ScreenSaveTimeOut.
  - `DIRLIST C:\Games\CounterStrikeSourceV34\bin` and `DIRLIST C:\Games\CounterStrikeSourceV34\cstrike\cfg`.
    Note the size and time of `vidcfg.bin` and `config.cfg`.
  - `WINLIST`
- **Expect:**
  - **PROCLIST:** no process named hl2.exe, either time.
  - **RAM and pagefile:** 255 MB with about 124 MB available, and `C:\pagefile.sys` with 384 MB allocated
    (`E/pre/precheck_1430.txt`).
  - **Diag:** D3D32=1, D3DBigTex=7, D3DSafe=19, D3DFeat=3, SliAA=0, and no D3DCmdFifo. LogEntries is probably 16384
    (UNVERIFIED).
  - **vcrctl info:** cur 1280x1024x32@85, nchips 4, d3dsafe 19, d3dfeat 3, d3d_fastsetup 0, exclusive_pid 0
    (`E/css_run1_bat/vcrctl_info_after.txt`).
  - **fifo:** no ownerless FIFO.
  - **The ring:** no HWCSETEXCLUSIVE without a later HWCRLSEXCLUSIVE for the same pid.
    - The ring has wrapped, so it can no longer show the whole boot.
    - All 28 Glide sessions before 14:30 were paired (`E/pre/ring_before.txt`), and exclusive_pid 0 shows that
      nobody holds Glide now.
  - **Display:** DISPLAYCFG reads 1280x1024x32@85. GAMERES gives the target 1280x960@85 and lists 640x480@120,
    800x600@120, 1024x768@100 and 1280x960@85 (`E/pre/gameres.json`).
  - **GAMESYNC STATUS:** state=done, failed_files 0, titles_done = titles_total = 227 (52 copied plus 175 gated,
    which is the library), gameres_verify_wrong 0, dest C:\Games. Quote titles_skipped as well.
    - Do not run GAMESYNC RESET or START. They walk every title again and merge every install.reg again, Halo's
      library key included.
    - The tree is already whole: 47,648 files and 4,268,200,468 bytes, the same as `L`.
  - **cstrike\Settings:** present since run 1 (AutoConfigVersion 1, 1280x960, DXLevel_V1 60, ...).
  - **Source\Settings:** only "User Token 2" and "User Token 3", both empty. If a value there ever holds data, write
    "a key is present (N chars)" and never the data.
  - **WINLIST:** no #32770 dialog. If WindowsScreenSaverClass has the foreground, send `UIKEY SHIFT`.
- **Stop if:**
  - an hl2.exe exists: it is someone else's game;
  - a Diag value differs from the list, or D3DCmdFifo is present and not 0;
  - exclusive_pid is not 0, or the ring shows an unpaired Glide session. A killed Glide client needs a cold boot
    before a 32 bpp D3D test (`V/README.md:116`). That is a reboot, so ask, and run LICSTATUS first;
  - fifo reports an ownerless FIFO. Go to step 9, not to a launch;
  - GAMESYNC is not done, failed_files is not 0, or a sync is running;
  - there is a dialog you cannot identify.

### 4. Quiesce the box

This follows `R/docs/v56k-benchmark-plan.md:43-67`.

- **Run:**
  - `AI_DISABLE`
  - `PROCLIST`, then `PROCKILL <pid>` for each of these that is running: retro-infer.exe, rotate_wall.exe,
    wuauclt.exe, 3dfxMan.exe, wmiprvse.exe, dwwin.exe, dumprep.exe. Kill by PID, never by name.
  - Close any modal with its own button, for example the Found New Hardware Wizard.
  - Wait 150 s.
- **No instrumented boot and no Diag change.**
  - LogEntries appears to be at its maximum already, and the ring kept the profile entries of every run so far.
  - If LogEntries must ever change:
    - record the old value first;
    - revert it with `REGWRITE HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag LogEntries REG_DWORD <old>`, or, if
      it was absent, with `EXEC reg delete "HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag" /v LogEntries /f`;
    - read it back afterwards.
    - Never use REGDELETE: it deletes the whole Diag key, the SliAA=0 kill switch with it.
    - The value is read at boot (`V/miniport/vcrmp_log.c:284-286`), so changing it also costs a reboot.
- **Expect:** none of those processes in PROCLIST, and no dialog in WINLIST.
- **Stop if:** a process cannot be killed, or a dialog you cannot identify appears.

### 5. Prepare the runner

- **Run (host):** `cp E/css_bots.py E/plan_bots.py`. Keep it in the same folder, so that its `parents[5]` repo-root
  path still resolves. Then make four changes:
  1. **Arguments:** add `+sv_lan 1` (sv_lan exists in engine.dll), and keep `-condebug +cl_showfps 1`. Add nothing
     that turns on antialiasing.
  2. **The load loop:** every 30 s, add a `PING` round trip and a `SCREENSHOT 2` (quarter size) saved as
     `<name>_load_<t>s.png`. These time the load and give a second sign of life.
     - The PROCLIST and WINLIST checks stay. A new #32770 dialog or hl2.exe gone ends the run, as now.
     - Also end the run if more than one hl2.exe exists.
  3. **The close.** Use a one-shot call for these commands, not `call()`: that function re-sends a failed command
     for 120 s, as `gamerun.py:49-66` does, and so piles up taskkills.
     1. The console exit, as now: `keys(["TILDE", "TEXT:exit", "RETURN"], pids)`. `keys()` checks the foreground
        before each key.
     2. PROCLIST every 4 s for 40 s.
     3. If hl2.exe remains, send `EXECW 20 taskkill /pid <pid>` once. EXECW kills the taskkill if it times out, so
        none is left waiting (`history.md:347`).
     4. If it remains 20 s later, send `EXEC cmd /c start "" /high taskkill /f /pid <pid>` once (`history.md:351`).
     5. If it remains 10 s later, send `PROCKILL <pid>` once, record it, and end the plan (`RESEARCH.md` B1).
     6. **After any of steps 3-5,** once PROCLIST shows no hl2.exe twice, 10 s apart:
        - run `EXEC C:\vcr\vcrctl.exe pace-mark` (`V/tools/vcrctl.c:87-94`);
        - wait at least 5 s, then run `DISPLAYCFG get`;
        - only if the mode is not 1280x1024x32@85, run `EXECW 60 C:\vcr\vcrctl.exe restore` (paced, `vcrctl.c:85-86`)
          and `DISPLAYCFG get` again.
        - Never use `DISPLAYCFG set`, which is not paced.
     - The agent's watchdog does not cover hl2.exe (`R/agent/src/watchdog.c:38-40`). Leave it that way: its rescue
       is `taskkill /f /im` plus an unpaced mode reset (`:90-94`).
  4. **run.json:** record which close step ended the game.
- **Expect:** `python3 -m py_compile E/plan_bots.py` passes, and the diff against css_bots.py shows only these
  changes.
- **Stop if:** a run name does not start with `plan_`.

### 6. Run A: de_dust2 with no bots, 800x600@120

This measures the map's own CPU cost.

- **Run:** `python3 E/plan_bots.py --name plan_dust2_800_b0 --w 800 --h 600 --hz 120 --bots 0 --load 240 --shots 6 --gap 15 --outdir E/plan`
- **Expect:**
  - hl2.exe starts, and the CRT switches twice within about a second (60 Hz, then 120 Hz). That is normal for this game.
  - The quarter-size shots show the loading screen and then the map. Note when the map first appears: run 5's
    first shot, at 193 s, already showed it.
  - The map draws with most textures white (G42), and the text as blocks.
  - The console exit ends hl2.exe. DISPLAYCFG then reads 1280x1024x32@85, and no dialog is left.
  - The whole run takes about 6-7 minutes, which is under a 10-minute screensaver timeout (check it against step 3).
  - The frame rate comes from the ring in step 7. Compare the time outside the HAL with run 5's 146 ms per frame:
    the difference is what the 6 bots cost.
- **Stop if:** anything on the STOP list below.

### 7. After each run (hl2.exe gone: PROCLIST shows none twice, 10 s apart)

- **Run:**
  - `EXEC C:\vcr\vcrctl.exe info`: note log_next_seq, and check exclusive_pid 0.
  - **The ring, as a file and not as an EXEC reply:**
    - `EXEC cmd /c C:\vcr\vcrctl.exe log <N0> > C:\vcr\onbox\plan_<name>.ring`, where N0 is log_next_seq from before
      the run (vcrlog sends `vcrctl log <after>`, `V/tools/vcrlog.py:101`);
    - `DOWNLOAD C:\vcr\onbox\plan_<name>.ring`;
    - `python3 V/tools/vcrlog.py decode <file> > E/plan/<name>/ring.txt`.
  - **In the ring, note:**
    - the `prof 256 frames` entries. The TSC runs at about 1.955 GHz (`E/ring_profile_vst.txt`);
    - the counts of "surface handle table full" and "texture N refused";
    - ContextCreate lines and refusals;
    - the Z-pitch SETRENDERTARGET refusals;
    - give-up lines, and "tiled targets ... failed / refused";
    - the mode sets.
  - `EXEC C:\vcr\vcrctl.exe fifo`, `reg 0` and `reg 80024`; compare them with step 3.
  - `DISPLAYCFG get`, `WINLIST` and `PROCLIST`.
  - `REGREAD HKCU Software\Valve\Source\cstrike\Settings`, recording video values only.
  - `DOWNLOAD C:\Games\CounterStrikeSourceV34\cstrike\console.log`. It is appended to across runs, so keep each
    copy. Look for "Available memory less than 128MB", "Failed to set video mode" and material errors.
  - `DIRLIST` of `bin` and `cstrike\cfg`: compare `vidcfg.bin` and `config.cfg` with step 3 and with `L`, by size
    and time.
  - If anything crashed, `DOWNLOAD` drwtsn32.log only. Never commit a `.dmp`: four dumps held a CD key (commit
    2f0cc5e0 on master).
  - Wait at least 30 s after the exit before the next launch.
- **Expect:**
  - **The ring holds the end of the run.** The G42 warnings fill it (16,329 of 16,384 entries in run 5), so the
    start may be lost.
  - **Mode sets:** exactly three (60 Hz, the `-freq` rate, then 1280x1024x32@85).
  - No give-up line, and DISPLAYCFG reads 1280x1024x32@85.
  - `vidcfg.bin` and `config.cfg` are unchanged. If they changed, that is a library finding for all eight boxes
    that carry v34: GAMESYNC would copy them again on every sync.
- **Stop if:** anything on the STOP list below.

### 8. Run B: de_dust2 with 6 bots, 1280x960@85

This is the mode the desktop shortcut uses. Run it only if run A ended through the console exit, with nothing on
the STOP list.

- **Run:** `python3 E/plan_bots.py --name plan_dust2_1280_b6 --w 1280 --h 960 --hz 85 --bots 6 --load 300 --shots 6 --gap 15 --outdir E/plan`,
  then step 7.
- **Expect:**
  - About run 5's 3-4 fps or lower, and the surfaces untextured.
  - If the frame rate matches run 5's, the CPU is the limit at any resolution.
- **Stop if:** anything on the STOP list below.

### 9. Recovery and diagnosis: only after a failure, and only with hl2.exe gone

- **Black or partial frames while the game and the agent are healthy** (`RESEARCH.md` B8). Work down this list:
  1. `EXEC C:\vcr\vcrctl.exe fifo`, which only reads;
  2. `EXEC C:\vcr\vcrctl.exe fifo --guard`, which resets an ownerless FIFO (`vcrctl.c:22-32`, `V/README.md:117`);
  3. as a last resort, `EXECW 120 C:\vcr\vcrctl.exe modeseq 6000 1024 768 32 85` (run #9,
     `V/evidence/d3dplan_1112/onbox/README.md:34`). Then run `DISPLAYCFG get`, and if needed
     `EXECW 60 C:\vcr\vcrctl.exe restore`.
  - Keep each mode switch at least 5 s after the previous one.
- **A video-mode failure in a mode not yet tried** (`RESEARCH.md` B7).
  - Running unattended, stop at the first failure and ask the user.
  - With the user's go-ahead, launch each of these variants once, at least 30 s apart, and stop at the first that works:
    1. 640x480@120, fullscreen;
    2. the same with `-window` (a diagnosis only);
    3. add `-autoconfig`;
    4. `-dxlevel 50`, which persists (level 50 also carries "Unsupported" "1");
    5. `-safe`.
  - Each variant rewrites `cstrike\Settings`; restore it in step 10.
- **Expect:** one recovery step is enough.
- **Stop if:** none of them brings back a working frame, or a recovery step would need a reboot.

### 10. Undo

- **Source's settings.** Choose one:
  - Restore `HKCU\Software\Valve\Source\cstrike\Settings` from the step 3 snapshot: write each changed value back,
    then REGREAD and compare.
  - Or delete that one key with `REGDELETE HKCU Software\Valve\Source\cstrike\Settings`, and read it back absent.
    It holds only Source's video state and two empty User Token values, and the next launch runs the autoconfig again.
  - Never touch `HKCU\Software\Valve\Source\Settings`: GameUI.dll keeps EncryptedCDKey there.
- **Files on the box:** `DELETE` this plan's own files for each run, `C:\vcr\onbox\plan_<name>.bat` and
  `C:\vcr\onbox\plan_<name>.ring`.
  - Leave the other session's `css_*` files to it.
  - Delete the shared console.log only when both sessions agree.
- **LogEntries:** unchanged, unless step 4 changed it; in that case revert it as step 4 describes.
- **AI engine:** leave it off, unless step 3 found AIEngine=1; then send `AI_ENABLE`.
- **A PXE hold** armed in step 2 expires by itself after 21600 s.
- **The deployhold:** read it again.
  - Release it (`deployhold.py release 192.168.1.124`) only if its `why` and `until_text` are what you wrote.
    Otherwise leave it and tell its holder.
  - Never release it while hl2.exe runs: retro-autodeploy would then send GAMESYNC RESET+START to the box.
- **Expect:** `cstrike\Settings` equal to the snapshot, or absent; no `plan_` files on the box.
- **Stop if:** a read-back differs.

### 11. Final state check

- **Run:**
  - `PING` and `DISPLAYCFG get`;
  - `EXEC C:\vcr\vcrctl.exe info` and `EXEC C:\vcr\vcrctl.exe fifo`;
  - `REGREAD HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag`;
  - `WINLIST`, `PROCLIST` and `GAMESYNC STATUS`;
  - `SCREENSHOT 0` of the desktop.
- **Expect:**
  - DISPLAYCFG reads 1280x1024x32@85.
  - vcrctl info shows exclusive_pid 0, d3dsafe 19 and d3dfeat 3, and fifo shows no ownerless FIFO.
  - Diag is equal to step 3.
  - No #32770 dialog and no hl2.exe.
  - GAMESYNC is as it was in step 3.
  - The desktop shows its icons.
- **Stop if:** anything differs. Report it; do not fix it blind.

### 12. Record and commit

- **Evidence:**
  - `E/plan/<name>/`: run.json, the PNGs, the wrapper .bat, and the decoded ring, with raw ring dumps as `.xz`;
  - `E/plan/settings_before.json` and the reads from step 3;
  - a `.gitignore` containing `*.dmp`.
- **The verdict:** add the results to `E/README.md`, the other session's write-up, rather than writing a second
  verdict. Give the stack label: clean-room lane, vcr-kmd D3D HAL, and the Diag values.
- **Also record it in:**
  - a newest-first entry in `F`;
  - `V/evidence/perf_1205/reports/games.md`;
  - `V/docs/d3d-plan.md`: raise G42, with run 5's numbers;
  - the compat database, through `scripts/fleet/compat.py`. Mark the title verified only from a fullscreen
    screenshot, and say that de_dust2 draws without most of its textures. Then run
    `python3 scripts/fleet/gen-staged-library.py`;
  - the fleetbook: `scripts/retro_fleetbook.py log --host 192.168.1.124 --summary "..."`.
- **Commit:**
  1. Merge `Q`'s `RESEARCH.md` and `PLAN.md` into `E`, the same folder.
  2. Stage explicit paths.
  3. `git fetch origin && git rebase origin/master`
  4. `bash tests/run_all.sh`
  5. `git push origin HEAD:master`
- **Log the deployhold finding:** every CLI hold carries the same holder name, and `release` takes no owner.
- **Expect:** the tests pass and the push is accepted.
- **Stop if:** the rebase conflicts with the other session's uncommitted edits (`scripts/gamegate/overrides.txt`,
  `games.md`). Merge them by hand; never overwrite them.

### 13. After a G42 fix (a separate change)

- **The fix is a driver change.** It goes through the D3D plan, the predeploy gates (CLAUDE.md, "Driver Regression
  Tests") and the user's approval, and is never part of this plan. Deploying it needs a reboot through safe-reboot.py, after LICSTATUS.
- **Then run:**
  1. run 5 again, exactly: `--name plan_dust2_800_b6_g42 --w 800 --h 600 --hz 120 --bots 6`;
  2. run B again;
  3. one long run for stability: `--name plan_dust2_800_long --bots 6 --load 300 --shots 40 --gap 15`, which is
     about 15 minutes.
- **Expect:**
  - textures in the frames, and no "surface handle table full" line;
  - cl_showfps readable;
  - roughly 3-7 fps with 6 bots (`RESEARCH.md` A, the prediction).
- **Stop if:** anything on the STOP list, including the screensaver during the long run.

## STOP list

Every item is something a script can check. On any of them: finish the close in step 5 if a game is still running,
record what happened, and stop.

- **Someone else is working on .124:** the hold is not yours; or the q2once READY file exists; or a queue,
  run_deploy, gamerun, css_bots, v56k, safe-reboot or vcrlog process is running.
- **The agent does not answer:** PING unanswered for more than 120 s.
  - With TCP 139 still answering, that is the wedged-agent case, which has needed a person before.
  - Do not power-cycle the box without the user.
- **The box restarts by itself:** PING fails, and the agent comes back with a new boot_count (in `vcrctl info` or
  the ring header).
- **A new #32770 dialog:** record its title and owner; do not click through it.
- **A crash:** more than one hl2.exe, or hl2.exe gone before the exit keys. `DOWNLOAD` drwtsn32.log.
- **B1's signature:** the console exit and one WM_CLOSE do not end hl2.exe.
- **After a run:**
  - DISPLAYCFG is not 1280x1024x32@85 after one paced `vcrctl restore`;
  - the ring shows more than three mode sets for one launch, or a mode GAMERES does not list;
  - the ring shows an engine give-up, a ContextCreate refusal, or a tiled-target failure.
- **The map never loads:** no in-map frame after 10 minutes.
- **The screensaver:** WindowsScreenSaverClass takes the foreground during a run.
- **The next step needs more than this plan allows:** a driver change; any Diag change other than LogEntries
  (SliAA is never touched in this test); or a reboot nobody planned.
- **Activation:** LICSTATUS shows ActivationRequired=1, or a grace period, before any reboot.
