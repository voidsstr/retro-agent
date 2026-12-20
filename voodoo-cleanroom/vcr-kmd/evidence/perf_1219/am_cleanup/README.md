# AmigaMerlin removal, step 2 on `.124`: `3dfxSpl2.dll` retired (2026-12-20, clean-room lane)

Research queue item **H9** (`voodoo-cleanroom/docs/research/v5-1219/04-queue.json`), from the plan in
[`docs/amigamerlin-removal.md`](../../../../docs/amigamerlin-removal.md) §4. It is hand-driven and
explicit, as CLAUDE.md's "3dfx drivers are never changed automatically" requires. One class of file
was changed, in one clean boot.

`h9_gate.sh` is the whole run (02:40-02:55), and `h9_gate.log` is its output.
- `h9_spl2.py` does the check, retire and rollback.
- `h9_modules.py` lists a running game's DLLs.
- `title_run.py` (from `../../perf_1218/g2on3_sys32/`) runs each title from its launcher, takes an
  `fbshot --clut` at 60 s, then sends WM_CLOSE.

**Before (`h9_check_before.json`).** Every AmigaMerlin file still in system32 matches the R11
package's md5 (`Utility\Drivers\AmigaMerlin-3.1-R11-xp-x86\MD5SUMS`). This includes the three
the plan still had to read: `3dfxSpl2.dll` `b453996b`, `3dfxSpl3_am31.dll` `28cb1868` and
`glide3x_am31.dll` `8c376063`. `tasklist /m` found none of them loaded by any process.

**Retire (`h9_retire.json`).**
- `3dfxSpl2.dll` was copied to `3dfxSpl2_am31.dll`, and the copy read back with the original's md5.
- Only then was the original deleted.
- Afterwards the original reads as absent and the kept copy is still `b453996b`.

**The clean boot.** `safe-reboot.py` passed its activation check, and the agent was back in 101 s.
The start-up GAMESYNC was idle.

**The gate: four Glide 2 titles, each from its own launcher, one at a time.**

| title | launcher | loaded while running (`*_modules.txt`) | frame at 60 s | close |
|---|---|---|---|---|
| UT 436 | `Play Unreal Tournament 436 - Voodoo.bat` | GlideDrv, glide2x (g2on3), glide3x, 3dfxspl3 (ours); **no AmigaMerlin DLL** | intro flyby, 640x480 | WM_CLOSE, 2 s |
| Unreal Gold | `Play Unreal Gold - Voodoo.bat` | the same; no AmigaMerlin DLL | castle intro, 640x480 | ignored WM_CLOSE, ended |
| Deus Ex | `Play Deus Ex.bat` | the same; no AmigaMerlin DLL | logo scene, 1024x768 | ignored WM_CLOSE, ended |
| Carmageddon 2 | `Play Carmageddon 2 - Voodoo.bat` (`CARMA2_HW.EXE`) | glide2x (g2on3), glide3x, 3dfxspl3; no AmigaMerlin DLL | intro film, 640x480 | WM_CLOSE, 58 s |

- **Pictures.** Every frame came through the colour table the DAC uses (`tc_clut_applied`, kind
  `ramp`). Each one is the right scene in the right colours: `h9_*/fbshot.png`.
- **Glide.** Every game log names `g2on3 0.1 (glide3 3.10.00.40404)`. System32's `glide2x.dll` read
  `2902ff25` before each run.
- **Closing.** Unreal Gold and Deus Ex ignored WM_CLOSE on 2026-12-18 too, with `3dfxSpl2.dll`
  still in place (`../../perf_1218/g2on3_sys32/*/run.json`: "STILL RUNNING - not forced"). Their
  intros ignore it, so this is not a change. Here the gate ended them with `taskkill /f` before the
  next title.

**Whose splash.** `tasklist /m` gives module names, not paths, and Glide loads its splash plugin from the
game's folder before system32. So the game folders were listed after the gate (`h9_dirlist_after.txt`).
None holds a live `3DfxSpl*.dll` or `glide*.dll`: the library ships AmigaMerlin's copies as `*.game` and
nGlide's as `*.nglide`. The `3dfxspl3.dll` each game loaded is therefore system32's, which is our
vcrsplash.

**After (`h9_check_after.json`).** `3dfxSpl2.dll` is absent. The other four AmigaMerlin files are
unchanged and loaded by nothing.

**Rollback:** `python3 h9_spl2.py rollback`. It is a FILECOPY from `3dfxSpl2_am31.dll`, read back.
Nothing loads the file, so no reboot is needed.

**Still to do in the plan:**
- Step 3 (`3dfxOGL.dll`) waits on the bench harness fix and a user decision.
- Step 5 (`3dfxvs.dll`, `3dfxvsm.sys`, the service key) is the user's call.
- `glide2x_am31.dll` stays until the g2on3 gates H6-H8 have run.
