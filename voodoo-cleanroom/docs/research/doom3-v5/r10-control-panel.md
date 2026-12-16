# r10 - The 3dfx Control Panel: how it decides, and what DOOM 3 / ReinventFX parity needs from it

Research report, 2026-12-15. Key `r10-control-panel`. Clean-room lane (vcr-kmd + our h5 Glide + our
MesaFX 6.2.2 ICD). **Research only: nothing here was implemented, deployed or run on a fleet box.**
The user's request ("implement all the control panel changes you mentioned and i requested") is served
by giving the implementer a design precise enough to build from; section 9 is the build order.

Every load-bearing claim carries a source (a local `path:line` or a URL) and a confidence:
**H** high, **M** medium, **L** low. **FACT** = read in code/measurement/spec; **INFERENCE** = my
reasoning from facts; **PROPOSAL** = design, nothing exists yet.

Sources read (read-only):

| what | where | state |
|---|---|---|
| the panel | `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/scripts/3dfx/3dfxctl/` (`3dfxctl.c` 3960 lines, `ctl_logic.h` 1121, `DEPLOY.md` 407) | version 2.2.1, last panel commit `00dd0e04` |
| its tests | `tests/native/test_3dfxctl_logic.c`, `tests/python/test_3dfxctl_{settings,panel,clock,desktop_shortcut}.py`, `tests/python/test_v56k_bench.py` (same worktree) | |
| our ICD | `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl` (branch `retro3dfx-092`, `a82c7e1` = ICD 0.1.92) and the built DLLs `voodoo-cleanroom/out/opengl32_retail_v0.1.{86,89,91,92}.dll` in the v5-hw1214 worktree | |
| our Glide | main clone `.../build/retro3dfx-glide` (`e767d89`); HSR branch `retro3dfx-hsr` `4429ef6` (cloned from GitHub to scratch); stats branch `retro3dfx-stats` `04f57c2` (worktree `wf_46af03b3-600-1`) | |
| kernel | `.../worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/include/vcr_ioctl.h` | |
| measurements | `.../vcr-kmd/evidence/perf_1215/{doom3,reinventfx,forcefxt1}/README.md`, `doom3/prof_doom3v5_640.report.txt` | |
| article | "3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3" (HotHardware, 2026-11-25), PDF on the user's desktop, 11 pages | |
| DOOM 3 GPL source | https://github.com/id-Software/DOOM-3 at `a9c49da5` (`neo/renderer/*`) | |
| staged DOOM 3 1.3 | `/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe` (string scan only) | read-only share |

Relative paths below: `scripts/`, `tests/`, `docs/` and `CLAUDE.md` are in the v5-hw1214 worktree
(`/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/`); `fx*.c/h` and
`src/mesa/...` are in the ICD clone; `gpci.c`, `gglide.c`, `gbanner.c`, `diget.c`, `h3defs.h` are in the
main Glide clone (`.../build/retro3dfx-glide/glide3x/h5/`); `ghsr.c` is on branch `retro3dfx-hsr`
(https://github.com/voidsstr/retro3dfx-glide/blob/4429ef61aa89c35bd7092b6e3a66120ed772876e/glide3x/h5/glide3/src/ghsr.c);
`gstats.[ch]` on `retro3dfx-stats`; `*/README.md` with a `perf_1215` sub-directory name are under
`voodoo-cleanroom/vcr-kmd/evidence/perf_1215/`.

---

## 0. Summary (the conclusions that matter)

1. **The panel judges an ICD setting by its NAME only** (`ctl_icd_names`, `ctl_logic.h:495-515`): a
   row "only the ICD reads" is honoured iff the DLL contains the variable name as a whole C string. It
   cannot tell which VALUES a build understands, which is exactly why ICD 0.1.92's
   `RETROGL_TEXCOMPRESS=force` cannot be offered: 0.1.89-0.1.91 carry the name, read `force` as an
   unknown value and fall back to the default (0.1.91's parser, `git show 841ae17:...fxtexcomp.h`
   lines 157-168, has no `force` branch) while Apply would print `[OK]`
   (`forcefxt1/README.md:40-43`; `docs/v56k-benchmark-plan.md:209-210`). **H**
2. **Searching a DLL for the value word does not work** - measured on the real DLLs: `force\0` occurs
   6-7 times in EVERY build from 0.1.86 on (mingw CRT symbols `__mingw_initltsdrot_force` ...), and
   Mesa's extension table puts `GL_ARB_texture_cube_map`, `GL_ARB_texture_env_dot3` and
   `GL_EXT_stencil_two_side` in every image from 0.1.86 to 0.1.92 although none is implemented
   (section 4.1). **H**
3. **Proposed: per-choice capability markers.** Each choice gains a `cap` field naming a dedicated
   literal the reader must carry, `RETROGL_CAP:<VAR>=<value>` in the ICD and `RETRO3DFX_CAP:<VAR>=<value>`
   in Glide, plus a header literal `RETROGL_CAPS 1` / `RETRO3DFX_CAPS 1` and optional
   `RETROGL_DEFAULT:<VAR>=<value>` default markers. One linear scan per DLL collects them. A gated
   choice is offered only with positive evidence; the existing name check stays for legacy choices
   (section 4). The first user: ICD **0.1.93 = 0.1.92 + the caps table** (no behaviour change), then
   panel **2.3.0** offers "Force". **PROPOSAL**
4. **Four defects in the current panel**, independent of the new features (section 3): the OpenGL
   "Texture sharpness" row still calls -0.5 the default, but since ICD 0.1.86 the default is NO bias
   (`ctl_logic.h:230` vs `fxsetup.c:947-955`, commit `64f9764`) - and its "Neutral 0" choice is now
   identical to the default; the AA table's evidence (ghost image, "FROZE THE WHOLE PC", "8x never run")
   predates the 2026-09-30 AA fix and the unattended 2026-12-15 AA rounds (`ctl_logic.h:590-602` vs
   `CLAUDE.md:332`); Glide-only rows are never judged against the installed Glide (`G.glide_noplugin` is
   computed and unused, `3dfxctl.c:351,619-620`). The game-folder scans also ignore the agent's
   `GamesDir` (`3dfxctl.c:525,2377`). **H**
5. **Environment rows** are REG_SZ values in `HKCU\Environment`, announced with a
   `WM_SETTINGCHANGE("Environment")` broadcast; there is no per-process or per-game store - a game sees
   them only if started (from Explorer) after Apply, and a launcher `.bat` or the bench can override them
   (section 2.4). Per-game scope for the new emulation features therefore belongs in the ICD (exe-name
   match) or the title's launcher, not in a new panel store. **H** (mechanism) / **PROPOSAL** (scope)
6. **New rows** (section 5): Texture compression gains **Force** (exists in ICD 0.1.92; measured
   +9 to +35 %); a **real 16-bit colour** row for the existing `RETROGL_COLOR16` (measured big AA gains);
   an **Emulation** tab (who gets emulated features: none / DOOM 3 only / all; DOT3 mode; cube-map mode;
   two-sided stencil); **HSR** (experimental, default off, measured -4 to -20 % without AA, must pair
   `FX_GLIDE_HSR_SLI` on a 4-chip board or it does nothing; an "AA only" value only after a Glide that
   culls under AA); **Quincunx sharper/smoother** and an **AA texture-LOD bias** on the AA tab (gated on
   Glide caps and on the AA confirmation); **T&L switches** (CPU path, pass reuse, guard band) as
   experimental/off-switch rows; **statistics recording** and an **in-game overlay**.
7. **Dashboard** (section 6): a read-only tab - per-chip status from the escapes the panel already uses,
   the last game session from Glide's `FX_GLIDE_STATS` line and `C:\retrogl.log` (the post-condition of
   every environment row), and a CPU-vs-card "bottleneck meter" from Glide's wait counters that tells the
   user which settings are free on this box. Live fps belongs in an in-game overlay drawn by Glide at
   swap time, the way 3dfx's own `_grShamelessPlug` draws (`gbanner.c:130-185`). The panel must keep its
   rule of no escapes while a game has the foreground (`3dfxctl.c:3669-3672`).
8. **Balance CPU vs VSA-100 through the panel**: every new row moves work in one direction, and the
   help text must say which. Force-FXT1 and real-16-bit move cost OFF the card (and onto load time / image
   quality); HSR moves cost ONTO the CPU (a loss on this Athlon without AA); AA, Quincunx and a negative
   AA LOD bias move cost onto the card's texture/fill path; two-sided-stencil emulation and pass reuse
   take cost OFF the CPU at no card cost (section 7).

---

## 1. How the panel models a setting (FACT)

### 1.1 Rows, choices, lanes

- `ctl_choice` is `{ label, value }`; **`value == NULL` means ABSENT: the value is deleted and the
  stack's own default applies** (`ctl_logic.h:106-110`). **H**
- `ctl_row` is `{ id, lanes, tab, store, name, kind, when, flags, choices, fmin, fmax, fdef, group,
  label, help, vdflt }` (`ctl_logic.h:112-127`); the table is `ctl_rows[]` (`ctl_logic.h:314-457`),
  one row per control; tests parse its first line with a regex, so a row's first line must stay on one
  line (`ctl_logic.h:307-312`; `tests/python/test_3dfxctl_settings.py:103-104`). **H**
- **Lanes** (`ctl_logic.h:63-64`): `CTL_LANE_VCR` (our stack) and `CTL_LANE_VINTAGE` (3dfxvs). The lane is
  detected from the display driver answering `VCR_ESC_INFO`, else a `3dfxvs` service + a 3dfx adapter
  (`3dfxctl.c:603-613`); only rows of the live lane are loaded (`rows_load`, `3dfxctl.c:921-922`). **H**
- **Tabs** (`ctl_logic.h:66-67`): Overview, 3D & Glide, AA & SLI, OpenGL, Display & 2D, Clock, Advanced;
  a tab with no rows is not shown (`3dfxctl.c:3620-3626`, MainProc's `has` loop). **H**
- **Stores** (`ctl_logic.h:69-77` + the header comment `ctl_logic.h:14-44`):
  `CTL_ST_GLIDE` = REG_SZ under `HKLM\<getRegPath()>` (Glide's `hwcGetenv`: process environment, then
  HKCU, then HKLM - pinned by `test_3dfxctl_settings.py:168-180`); `CTL_ST_ENV` = REG_SZ in
  `HKCU\Environment` for names our ICD reads with `getenv()`; `CTL_ST_DIAG` = REG_DWORD under
  `Services\vcrmp\Diag`, only `SliAA`, `Accel2DText/Pattern/Line` (`ctl_diag_name_ok`,
  `ctl_logic.h:176-186`); `CTL_ST_DISPLAY` = the desktop refresh rate; `CTL_ST_V_*` the vintage keys. **H**
- **Kinds** (`ctl_logic.h:79-88`): CHOICE (combo), CHECK (checkbox: `choices[0]` off, `choices[1]` on;
  a default-ON row inverts it via `ctl_check_index`, `ctl_logic.h:266-269`), FLOAT (slider; the
  default is written as ABSENT, `ctl_float_value`), GLIDE_REFRESH / DESK_REFRESH (only rates the driver
  enumerates), AA (the SLI/AA configurations), vintage INT / GAMMA. **H**
- **When** (`ctl_logic.h:90-95`): LAUNCH (Glide key: the next game), EXPLORER (environment: games
  started from the desktop/Start menu after Apply), NOW (paced display change), REBOOT (vintage only;
  forbidden for our lane by `t_table_is_well_formed`, `tests/native/test_3dfxctl_logic.c:335-337`). **H**
- **Flags** (`ctl_logic.h:97-104`): who reads it (`R_GLIDE`, `R_ICD`, `R_KERNEL` - every our-lane row
  must name a reader, `test_3dfxctl_logic.c:352-354`), `EXPERIMENTAL`, `DWORD`, `NEEDS_PLUGIN`, `TRIPLE`
  (name `"A|B|C"`, one value written to all three), `DESKTOP_GAMMA`. **H**
- Rules the native test enforces (`test_3dfxctl_logic.c:322-371`): unique ids; our-lane rows write only
  our stores; ENV rows are `CTL_WHEN_EXPLORER`; DIAG/DISPLAY rows are `CTL_WHEN_NOW`; a checkbox has
  exactly off/on with off = default; **an our-lane CHOICE row's first item is the default (NULL)**;
  new ids go last (`ctl_logic.h:134`, pinned at `test_3dfxctl_logic.c:526-531`); each tab's groups are
  contiguous (`t_the_table_keeps_each_tabs_groups_together`, `:536-558`). **H**

### 1.2 Runtime state

- `STACK G` (`3dfxctl.c:336-370`) holds what the machine says: `vcr_info`, DD/2D stats, chip count, the
  Glide key, the system Glide's markers (`glide_guard`, `glide_trace`, `glide_noplugin`), the system
  ICD (`icd_dll`, `icd_ver`, `icd_reads[64]` - one byte per `ctl_rows[]` index), up to 16 game-local
  ICD copies `gicd[]` (`MAXGAMEICD`, `3dfxctl.c:329-335`), the mode list, `Diag\SliAA`, the clock. A
  compile-time check keeps the table <= 64 rows (`3dfxctl.c:373`). **H**
- `ROWSTATE R[MAXROWS=48]` (`3dfxctl.c:696-711`): `present/cur` (machine), `pend_present/pend`
  (controls), a `note` (overrides, reasons, ignoring ICDs) with a level (0 info, 1 warning, 2 an
  override that wins), `disabled`, and the combo's item values. `row_changed` compares pending with
  current (`3dfxctl.c:1088-1093`). **H**

---

## 2. How the panel decides a setting is honoured, and how it writes (FACT)

### 2.1 The installed OpenGL driver: a per-NAME check

- **Which rows are judged:** `ctl_icd_only(r)` = our lane, `CTL_ST_ENV`, `CTL_F_R_ICD` and NOT
  `CTL_F_R_GLIDE` (`ctl_logic.h:478-482`) - today the four OpenGL-tab rows FX_GAMMA, FX_DITHER,
  FX_LOD_BIAS, RETROGL_TEXCOMPRESS (`test_3dfxctl_logic.c:630-635`). Rows Glide also reads (vsync,
  queue) are never judged: they still work in every Glide game. **H**
- **The test:** `ctl_icd_names(r, img, len)` - every `|`-separated name must occur in the DLL image as a
  **whole C string: the name followed by a NUL inside the image; the byte BEFORE is deliberately not
  judged** (`ctl_logic.h:484-515`), because in real builds two getenv literals follow a pointer table
  whose last byte is `0x63 'c'` (`ctl_logic.h:490-494`). A log line that merely mentions the name
  (`"...RETROGL_TEXCOMPRESS=%s"`) does not count. Pinned with synthetic images in
  `test_3dfxctl_logic.c:603-714`. **H**
- **The verdict:** `ctl_icd_ignores(r, icd_read, names)` = an ICD was read AND the row is judged AND the
  name is missing (`ctl_logic.h:517-523`); "no ICD read proves nothing". `ctl_icd_warn` adds the Apply
  `[WARN]` only when a value was WRITTEN (a deletion asks for the default an old ICD already gives)
  (`ctl_logic.h:525-532`). **H**
- **Which DLLs:** the system ICD named by the display driver (`vcr_info.ogl_name` ->
  `OpenGLDrivers\<name>\Dll`, `3dfxctl.c:631-657`) and every game-local copy of OUR ICD,
  `C:\Games\*\retrogl.dll` and `D:\Games\*\retrogl.dll`, max 16, counted only when it carries the
  `voodoo-cleanroom ` tag (`scan_game_icds`, `3dfxctl.c:523-559`). `icd_examine` searches only the
  judged rows' names (each search walks a ~2.7 MB DLL) and copies the version tag
  (`3dfxctl.c:504-521`; commit `300047c0`). **H**
- **What the user sees:** an orange note on the row naming the system ICD and/or the game-local copies
  that ignore it, and the copies that do read it (`3dfxctl.c:1026-1053`); Apply's `[WARN]` lines
  (`3dfxctl.c:2796-2810`); `/report` lists every copy as `game-local ICD:` (`3dfxctl.c:3786-3787`). **H**

### 2.2 The installed Glide: markers, but no per-row judging

- `glide_dll_check` substring-searches the system `glide3x.dll` for `RETRO3DFX_SLIAA_GUARD`,
  `RETRO3DFX_AA_TRACE` and `FX_GLIDE_NO_PLUGIN` (`3dfxctl.c:483-502`). The first two are tokens of
  Glide's app-visible `GR_EXTENSION` string (`diget.c:883`). **H**
- `glide_guard` drives the Overview note and the AA warning; the AA tab's "Check game folders" button
  scans `C:\Games\*\glide3x.dll` / `D:\Games\*\glide3x.dll` for the guard (`scan_glide_dirs`,
  `3dfxctl.c:2375-2412`). **H**
- **`G.glide_noplugin` is computed and never used** (only `3dfxctl.c:351,619-620` mention it): the
  "Skip the 3dfx splash plugin" row is gated on `3dfxspl3.dll` being present (`CTL_F_NEEDS_PLUGIN`,
  `3dfxctl.c:1014-1018`) but not on the installed Glide reading `FX_GLIDE_NO_PLUGIN` (added in our fork
  at `e767d89`). No Glide-read row is judged against any Glide image. **H**

### 2.3 Kernel and display

- Kernel `Diag` writes go only to the four live switches; `write_value` refuses any other Diag name
  before writing (`3dfxctl.c:2621-2624`); values are deleted, never the key (DEPLOY.md:230-235). The 2D
  switches are confirmed from `VCR_ESC_2D_STATS` after a paced mode bounce (`3dfxctl.c` `on_disp_done`
  `:3099-3116`). **H**
- Display changes go through `tools/vcr_pace.h` (>= 3 s apart, box-wide) and only to listed modes
  (`ctl_desk_rates`, `ctl_mode_listed`, `ctl_bounce_mode`, `ctl_logic.h:841-934`). **H**

### 2.4 How environment rows are written (the answer to "HKCU\Environment? per-process?")

- **Store:** REG_SZ values in `HKCU\Environment` (`store_root` returns HKCU for `CTL_ST_ENV`,
  `3dfxctl.c:786-789`; `store_path` -> `"Environment"`, `:791-802`). Never the system environment,
  never REG_EXPAND_SZ; a value of the wrong type is reported and rewritten
  (`3dfxctl.c:968-973`). **H**
- **Announcement:** after any environment write the panel broadcasts
  `SendMessageTimeoutA(HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment", SMTO_ABORTIFHUNG, 5000)` and
  reports `[OK]`/`[WARN]` (`3dfxctl.c:2840-2849`; pinned by `test_3dfxctl_panel.py:289-293`). Microsoft:
  "broadcast a WM_SETTINGCHANGE message with lParam set to the string 'Environment'. This allows
  applications, such as the shell, to pick up your updates" and "By default, a child process inherits
  the environment variables of its parent process"
  (https://learn.microsoft.com/en-us/windows/win32/procthread/environment-variables). **H**
- **Consequence: NOT per process and not per game.** A game started from the desktop/Start menu after
  Apply sees the value; anything started by an already-running parent (the retro agent's
  `LAUNCH`/`EXEC`, an old command prompt) keeps its old environment (DEPLOY.md:67-71). A launcher
  `.bat` that `set`s a name overrides the panel for that game. The bench states every panel
  environment row in each launch batch, and a new row FAILS `test_every_launch_states_the_panels_environment_rows`
  until `BENCH_ENV` lists it (`tests/python/test_v56k_bench.py:2003-2019`). **H**
- **Why the ICD's rows are environment rows:** the ICD reads them with plain `getenv()` (never the
  registry), and it `_putenv()`s its own defaults for `FX_GLIDE_SWAPINTERVAL=0` and
  `FX_GLIDE_SWAPPENDINGCOUNT=2` when unset (`fxapi.c:179-191`), which would shadow a Glide-registry value
  in every OpenGL game (`ctl_logic.h:24-29`; `test_3dfxctl_settings.py:238-252`). **H**
- **Overrides:** for Glide rows the panel lists copies that WIN (HKCU env, system env, HKCU Glide key)
  and can delete them on Apply; for ENV rows it notes a system-environment copy ("it applies whenever
  this is Default") and a Glide-key copy (`row_scan_elsewhere`, `3dfxctl.c:843-911`). Hidden AA
  overrides `FX_GLIDE_AA_SAMPLE` / `FX_GLIDE_NUM_CHIPS` are listed, never written (`3dfxctl.c:1056-1078`).
  **H**

### 2.5 The Texture compression row today

- Row `CTL_ID_GL_TEXCOMPRESS` (`ctl_logic.h:384-392`): OpenGL tab, group "OpenGL image", `CTL_ST_ENV`,
  `RETROGL_TEXCOMPRESS`, CHOICE, EXPLORER, flags exactly `CTL_F_R_ICD`. Choices: "Game decides
  (default)" = absent, "Off - full-quality textures" = `"0"` (`ctl_logic.h:244-247`). The comment says
  "There is deliberately no 'force it on' value ... the ICD has no such mode" (`ctl_logic.h:236-243`) -
  **stale since ICD 0.1.92**, which has `force` (`fxtexcomp.h:44-110`). **H**
- The tests encode "nothing forces it on": exactly two choices and no value but `"0"`
  (`test_3dfxctl_logic.c:486-493`; `test_3dfxctl_settings.py:300-304`). Adding Force means changing
  them deliberately. **H**
- The help states each game's own default and ICD 0.1.89's 116.7 / 109.7 fps (`ctl_logic.h:386-392`,
  pinned at `test_3dfxctl_logic.c:494-525`). The ICD reads the value once at the first board open
  (`fxsetup.c:169-177`) and logs the mode at every context (`fxapi.c:887-899`). **H**

### 2.6 Presets

- Three presets (Defaults / Maximum quality / Maximum speed) only FILL the controls; nothing is
  written until Apply (`ctl_logic.h:762-766`, `preset_apply` `3dfxctl.c:2444-2471`). Values per row in
  `ctl_presets[]` (`ctl_logic.h:777-800`): `CTL_KEEP`, `CTL_SLI` (this board's SLI value), `CTL_ABSENT`
  or a literal; a row not listed is kept. **No preset selects AA**, and any AA choice left pending is
  reset (`3dfxctl.c:2463-2467`; `test_3dfxctl_logic.c:62-101`). Driver defaults deletes every stored
  value except the desktop refresh (`test_3dfxctl_logic.c:560-602`). Texture compression: quality
  `"0"`, speed and defaults absent (`ctl_logic.h:794`). **H**

### 2.7 Apply and read-back

`apply_all` (`3dfxctl.c:2683-2909`), per changed, enabled row: display rows are deferred to one paced
job; the AA row goes through `ctl_aa_make_plan` (refuse a value not offered for the board, refuse an AA
value without this session's confirmation, arm/disarm `Diag\SliAA` with it); every other row writes
each `|`-name through `write_value`, which deletes-and-verifies-absent or writes-and-reads-back
(`3dfxctl.c:2614-2656`; pinned by `test_3dfxctl_panel.py:296-300`), then an `[OK]` line naming where
and when, plus `[WARN]` lines for ICDs that ignore a written value; then overrides removal if ticked,
the environment broadcast, the paced display job with keep-or-revert, and finally `reload()` re-detects
the stack and every row and shows the summary (`on_disp_done`, `3dfxctl.c:3024-3135`). Every line also
goes to `3dfxctl.log`. **H**

---

## 3. Defects found in the current panel (FACT unless marked)

| # | defect | evidence | fix |
|---|---|---|---|
| D1 | **Texture sharpness says "-0.5 (default)"; since ICD 0.1.86 the default is no bias.** `"Neutral - exactly what the game asks", "0"` is now the same as absent, and -0.5 is offered by no choice at all. | `ctl_logic.h:229-233,374-377`; `DEPLOY.md:61` ("absent (-0.5)"); ICD `fxsetup.c:947-955,993-999` (`e ? atof(e) : 0.0f`, applied only if non-zero); commit `64f9764` "no forced LOD bias by default (was -0.5 ...)"; `tests/python/test_icd_lodbias_default.py:1-40` (RtCW 52.5/63.6/52.2, Quake III 94.0/97.5/94.1 with -0.5/0/-0.5) | choices: Default = none; Sharp -0.5 (cost measured); Sharper -1.0; Softer +0.5; drop "Neutral 0". Better: the RETROGL_DEFAULT marker (4.6) so the label follows the installed build. **H** |
| D2 | **AA evidence is from before the AA fix.** cfg 6 "draws a ghost", cfg 7 "FROZE THE WHOLE PC", cfg 8 "never run on this board" (2026-09-26/27). | `ctl_logic.h:586-603`, `aa_confirm` `3dfxctl.c:2414-2442`; vs `CLAUDE.md:332` ("in-game AA works (2026-09-30)... AA may run UNATTENDED since 2026-12-15" through `v56k_aa_round.py`); unattended 2x/4x rounds in `forcefxt1/README.md:28-36` | refresh the evidence strings and decide (user) whether 2x/4x stay "EXPERIMENTAL"; the warning text is pinned by `test_3dfxctl_panel.py:268-271` ("FROZE THE WHOLE PC", "ghost"). **H** (stale) / user decision |
| D3 | **Glide-read rows are never judged against the installed Glide**; `G.glide_noplugin` unused. | `3dfxctl.c:351,619-620` (no other use); `ctl_icd_only` excludes every `R_GLIDE` row (`ctl_logic.h:478-482`) | generalise judging to Glide images (4.5). **H** |
| D4 | **Game-folder scans hard-code `C:\Games` and `D:\Games`**, but the agent can place titles under `HKLM\Software\RetroAgent\GamesDir`. | `3dfxctl.c:525,2377`; `CLAUDE.md:1044-1056` | add the `GamesDir` root (read-only REGREAD). **H** |
| D5 | The texcompress comment and DEPLOY note 2 say no force mode exists. | `ctl_logic.h:236-243`, `DEPLOY.md:101-111` vs `fxtexcomp.h:44-110` | rewrite with the Force choice. **H** |
| D6 | DEPLOY.md says 2.2.1 is "built and committed, NOT published"; the plan says 2.2.1 is on the share and `.124` runs it. Line references to the ICD cite 0.1.75 lines (e.g. FX_GAMMA "fxapi.c:858", now `fxapi.c:930`). | `DEPLOY.md:264-272,49-62` vs `docs/v56k-benchmark-plan.md:219-220` | refresh the doc in the 2.3.0 change. **H** (inconsistency) |

---

## 4. Design: per-choice capability markers (PROPOSAL)

### 4.1 Why not search for the value, or for the extension name - measured

The panel's existing rule applied to value words, on the real DLLs in
`.../v5-hw1214/voodoo-cleanroom/out/` (my scan, whole-C-string rule = word + NUL, byte before not judged;
"exact" = NUL on both sides):

| DLL (md5 prefix) | `force` (rule) | `force` exact | `off` exact | `game` exact | `GL_ARB_texture_cube_map` | `GL_ARB_texture_env_dot3` | `GL_EXT_stencil_two_side` |
|---|---|---|---|---|---|---|---|
| 0.1.86 (`97ac2aae`) | 6 | 0 | 0 | 0 | **1** | **1** | **1** |
| 0.1.89 (`d1bcbea3`) | 6 | 0 | 2 | 2 | **1** | **1** | **1** |
| 0.1.91 (`ecfe084e`) | 6 | 0 | 2 | 2 | **1** | **1** | **1** |
| 0.1.92 (`e51a87e9`) | 7 | 1 | 2 | 2 | **1** | **1** | **1** |

- The six non-exact `force` hits are mingw CRT symbol names (`__mingw_initltsdrot_force`,
  `..._initltsdyn_force`, `..._initltssuo_force`) left in the unstripped image: the panel's own rule
  would report every ICD since 0.1.86 as supporting `force`. **H** (measured, scratch script)
- An "exact string" rule would have happened to work for 0.1.92, but the panel deliberately does not
  judge the byte before a literal, because genuine literals follow binary data: in 0.1.91/0.1.92
  `RETROGL_COLOR16` itself is preceded by a pointer table (exact count 0, rule count 1). **H**
- The extension names are in Mesa's table of every extension it knows, enabled or not
  (`src/mesa/main/extensions.c:67,71,108` - `{ OFF, "GL_ARB_texture_cube_map", ... }`), while the driver
  enables only what it implements (`fxdd.c:1978-2047`). A DLL search cannot tell implemented from known.
  **H**
- Conclusion (**INFERENCE, H**): capability must be declared by the reader in a form no unrelated byte
  sequence can produce, and checked with the panel's existing whole-C-string rule.

### 4.2 The marker grammar

```
RETROGL_CAPS 1                         header: this ICD declares capabilities (format version 1)
RETROGL_CAP:<VARIABLE>=<value>         this build implements <value> of <VARIABLE> as documented
RETROGL_CAP:<VARIABLE>=*               any value of the documented type (a number: a bias, a path)
RETROGL_DEFAULT:<VARIABLE>=<value>     what this build does when <VARIABLE> is absent
RETRO3DFX_CAPS 1 / RETRO3DFX_CAP:... / RETRO3DFX_DEFAULT:...      the same, declared by our Glide
```

Rules (each one prevents a failure that the current code already guards against elsewhere):

1. **Use the real variable name**, so the panel can build the marker from `(row name, choice value)` and a
   test can prove every marker matches a table row. **PROPOSAL**
2. **A marker always ends in `=value` (or `=*`), never in a bare variable name.** `ctl_icd_names` does
   not judge the byte before a name, so a marker `RETROGL_CAP:FX_GAMMA` would satisfy the NAME check
   for `FX_GAMMA` even in a build that dropped `getenv("FX_GAMMA")`. **INFERENCE, H** (from
   `ctl_logic.h:484-494`)
3. **Characters `[A-Za-z0-9_.:=*+-]` only**, <= 96 bytes, NUL-terminated inside the image; anything else
   is not a marker (a log format such as `"caps: RETROGL_CAP:%s"` would otherwise be collected as one).
   The reader source must contain the prefix ONLY in its caps table (a source test enforces it).
   **PROPOSAL**
4. **Not in `GR_EXTENSION` / `GL_EXTENSIONS`.** Those strings are application-visible; old OpenGL games
   copy the extension string into fixed buffers and crash when it grows (Mesa:
   "Some old OpenGL games (approx. ten years or older) may crash during start-up because of an extension
   string buffer-overflow problem", https://sources.debian.org/src/mesa/26.0.0-1/docs/application-issues.rst).
   Capability literals live in `.rdata` only. **H** (risk documented) / **PROPOSAL**
5. **The table must be referenced so the linker keeps it**: ICD - log it in the context-creation lines
   beside `statetex:`/`texcompress:` (`fxapi.c:880-899`), which also puts it in `C:\retrogl.log` for the
   dashboard; Glide - `static const char *const _grCaps[] __attribute__((used))`. **PROPOSAL**
6. **A marker is a promise checked by a source test**: every `RETROGL_CAP:V=x` must be a value the
   reader's parser maps to a known, distinct mode (`fxtc_mode("force", &known)` -> known=1,
   `FXTC_FORCE`; `fxtexcomp.h:245-258`). Same pattern as `tests/python/test_icd_texcompress_source.py`.
   **PROPOSAL**

Proposed first ICD table (ICD **0.1.93** = 0.1.92 call for call + `fxcaps.h`):

```c
/* fxcaps.h - what this build implements, for the 3dfx Control Panel (retro-agent
 * scripts/3dfx/3dfxctl). Every entry is checked against its parser by
 * tests/python/test_icd_caps_source.py. Never put the prefix in any other literal. */
static const char *const rgl_caps[] = {
   "RETROGL_CAPS 1",
   "RETROGL_CAP:RETROGL_TEXCOMPRESS=0",     "RETROGL_CAP:RETROGL_TEXCOMPRESS=game",
   "RETROGL_CAP:RETROGL_TEXCOMPRESS=force", "RETROGL_DEFAULT:RETROGL_TEXCOMPRESS=game",
   "RETROGL_CAP:RETROGL_COLOR16=1",         "RETROGL_DEFAULT:RETROGL_COLOR16=0",
   "RETROGL_CAP:RETROGL_EXT_SHADOW=0",      "RETROGL_DEFAULT:RETROGL_EXT_SHADOW=1",
   "RETROGL_CAP:FX_LOD_BIAS=*",             "RETROGL_DEFAULT:FX_LOD_BIAS=0",
   "RETROGL_DEFAULT:FX_GAMMA=1.3",          "RETROGL_DEFAULT:FX_DITHER=4x4",
   0 };
```

(sources of each value: `fxtexcomp.h:171-174,245-258`; `fxcolor16.h:47-56,76-96`;
`fxstatetex.h:109-124`; `fxsetup.c:947-955`; `fxapi.c:930-958`.)

### 4.3 Data model change in `ctl_logic.h`

```c
typedef struct ctl_choice {
    const char *label;
    const char *value;   /* NULL = ABSENT; a CTL_F_MULTI row: "a|b" positional (4.7) */
    const char *cap;     /* NULL = honoured by every reader that carries the row's NAME
                          * (every choice that predates 2.3.0); else the marker a reader
                          * must carry: CTL_CAP_ICD(...) / CTL_CAP_GLIDE(...) */
} ctl_choice;
#define CTL_CAP_ICD(var, val)   "RETROGL_CAP:" var "=" val
#define CTL_CAP_GLIDE(var, val) "RETRO3DFX_CAP:" var "=" val

static const ctl_choice ctl_c_texcompress[] = {
    { "Game decides (default)",                           NULL,    NULL },
    { "Off - full-quality textures",                      "0",     NULL },
    { "Force - every texture compressed (FXT1, fastest)", "force",
      CTL_CAP_ICD("RETROGL_TEXCOMPRESS", "force") },
    { NULL, NULL, NULL } };
```

Every existing `{ "label", "value" }` initialiser stays valid (the third member is zero-filled by C
aggregate initialisation), so no legacy row changes. **H** (C semantics) / **PROPOSAL**

Pure decision functions (testable natively like the rest of `ctl_logic.h`):

```c
/* every whole C string in img starting with prefix (rule 3), NUL-separated into out,
 * double-NUL terminated; returns the count, -1 if out overflowed. One pass over img. */
CTL_FN int ctl_caps_collect(const char *img, unsigned long len, const char *prefix,
                            char *out, unsigned outlen);
CTL_FN int ctl_caps_has(const char *caps, const char *marker);        /* exact match */
CTL_FN const char *ctl_caps_default(const char *caps, const char *var); /* RETRO*_DEFAULT value */

enum { CTL_CS_UNGATED, CTL_CS_ALL, CTL_CS_SOME, CTL_CS_NONE, CTL_CS_UNKNOWN };
/* over the images of the reader the marker names (ICD prefix -> ICD images, Glide prefix ->
 * Glide images); an image that declares no caps header counts as "has none" */
CTL_FN int ctl_choice_state(const ctl_choice *c, int nimg, const char *const *img_caps);
CTL_FN int ctl_choice_offered(int state) { return state == CTL_CS_UNGATED ||
                                           state == CTL_CS_ALL || state == CTL_CS_SOME; }
CTL_FN int ctl_choice_warn(const ctl_choice *c, const char *img_caps); /* Apply [WARN] per image */
```

### 4.4 Decision rules (the part that keeps "applied" honest)

| situation | the panel does | why |
|---|---|---|
| choice `cap == NULL` | as today: judged by the row NAME (ICD-only rows), or not judged | backward compatibility with 0.1.86-0.1.92 |
| gated choice, ALL images of its reader carry the marker | offered normally | positive evidence |
| gated, SOME carry it | offered; orange note naming the copies that treat it as the default, e.g. "Quake III's own `retrogl.dll` (0.1.89) treats Force as Game decides" | a game reads what ITS copy reads (as today, `3dfxctl.c:1036-1053`) |
| gated, NONE carry it (or no header anywhere) | **not listed**; gray note "Force: not offered - no installed OpenGL driver implements it (system 0.1.92 has no capability list; 0.1.93+ does)" | fail-CLOSED for offering a new value: offering an unverifiable value IS the signature failure |
| gated, no image could be read at all | not listed; note "the OpenGL driver could not be read" | the existing "no ICD read proves nothing" rule (`ctl_logic.h:517-519`) protects JUDGING a legacy row; it must not be used to OFFER an unproven value |
| the stored value is a gated choice no image supports (set by hand, or the driver was rolled back) | combo shows "Current: force - not implemented by the installed OpenGL driver: it behaves as Game decides" (orange); Apply never rewrites an unchanged row | the existing "Current: ... (set outside this panel)" path (`3dfxctl.c:1446-1452`) |
| Apply wrote a gated value | `[OK]` + `[WARN]` per image lacking the marker | generalises `ctl_icd_warn` |
| a preset names a gated value that is not offered | the row falls back to its default (ABSENT) and the status line says so ("Maximum speed: Force needs ICD 0.1.93+ - left at Game decides") | presets never write an unproven value |

**INFERENCE (H):** the fail-closed rule is the only one consistent with the table's stated rule
"a control whose value the stack never reads is not in the table" (`ctl_logic.h:8-13`).

### 4.5 Discovery and cost

- **ICD images:** unchanged list (system ICD + game-local `retrogl.dll`), plus the `GamesDir` root (D4).
  `icd_examine` already holds each image in memory; it adds one `ctl_caps_collect` pass.
- **Glide images (new):** the system `glide3x.dll` and every game-local `glide3x.dll` that is ours
  (carries a `RETRO3DFX_` token), max 16, same roots. `glide_dll_check` becomes `glide_examine`
  (guard, trace, caps, and the NAME check for Glide-read rows - closes D3).
- **Panel CPU cost (INFERENCE, M):** one linear pass per image; a first-byte test plus `memcmp` costs on
  the order of 1-3 cycles per byte, i.e. ~1.5-4 ms per 2.8 MB ICD image and ~0.5-1.5 ms per ~1 MB Glide
  image on the 2 GHz Athlon XP - small beside the file reads the panel already does at start (17 ICD
  images worst case). Cold disk reads dominate; if they hurt, cache `(path, size, last-write) -> caps`
  in `HKCU\Software\3dfxctl\CapCache` (the same size+mtime rule GAMESYNC trusts). Measure it on `.124`
  with a `GetTickCount` pair around `stack_detect` logged to `3dfxctl.log`. **Game-side cost: zero**
  (literals in `.rdata`, one log line per context).
- **Memory:** ~1 KB of caps per image, 34 images worst case; the 64-row guard (`3dfxctl.c:373`) still
  holds with the rows in section 5 (32 today + ~15).

### 4.6 Default markers (fixes the D1 class of bug)

`RETROGL_DEFAULT:FX_LOD_BIAS=0` lets the first choice's label follow the installed build: the panel
maps the declared default onto the row's choices and shows "Default - none (this driver's default)".
Without a default marker (an older build) the label says "Default - as the installed OpenGL driver
decides" instead of claiming a number. The same mechanism carries a future change of default
(e.g. a T&L optimisation graduating to default-on: the row becomes a default-ON checkbox like
`ctl_c_2d_on`, `ctl_logic.h:255-269`, only for builds that declare it). **PROPOSAL**

### 4.7 Compound (multi-name) choices

Some features need two variables written together, and the table can only write ONE value to several
names (`CTL_F_TRIPLE`, `ctl_logic.h:103`; Apply loop `3dfxctl.c:2767-2786`):

- HSR on a 4-chip board needs `FX_GLIDE_HSR=<level>` AND `FX_GLIDE_HSR_SLI=1`; without the second the
  culler leaves every SLI session alone ("SLI session - not culled (FX_GLIDE_HSR_SLI=1 allows it)",
  `ghsr.c:482-483` on `retro3dfx-hsr` `4429ef6`). The V5 6000 runs SLI by default (cfg 5), so an
  HSR row writing one variable would do nothing on the box it exists for. **H**
- Mesa's CPU-path switches are separate names (`MESA_NO_SSE`, `MESA_NO_3DNOW`, `MESA_NO_ASM`,
  `src/mesa/x86/common_x86.c:322-366`). **H**

Proposed `CTL_F_MULTI`: the row's name is `"A|B"`, a choice's value is `"a|b"` positionally, an empty
part deletes that name; matching the current state requires every part to match, else "Current:
A=2 without B - does nothing on this board" via the existing "set outside this panel" item.
Read-back is per name (`write_value` unchanged). **PROPOSAL**

### 4.8 Tests the change needs

- native (`test_3dfxctl_logic.c`): `ctl_caps_collect` (prefix inside a longer string; `%` and blanks
  rejected; NUL past the end; duplicates; overflow -> -1; an image with only the mingw `_force` symbols
  yields nothing); `ctl_choice_state` for ALL/SOME/NONE/UNKNOWN; fail-closed offering; preset fallback;
  `ctl_choice_warn` only for a written gated value; "a marker never ends in a bare name"; every gated
  choice's `cap` equals `prefix + row name + "=" + value`.
- python (`test_3dfxctl_settings.py`): every `RETROGL_CAP:` the panel names is declared in the ICD
  source's `fxcaps.h` and vice versa for rows in the table; the ICD source contains the prefix only in
  `fxcaps.h`; same for Glide. The real-DLL check of section 4.1 as a regression test (0.1.92 must be
  judged "no caps", 0.1.93 "has force").
- bench: every new environment row in `BENCH_ENV` (`test_v56k_bench.py:2003-2019` fails otherwise).

---

## 5. Every new row the coming features need

Conventions: all rows are `CTL_LANE_VCR`; ICD switches are environment rows (`CTL_ST_ENV`,
`CTL_WHEN_EXPLORER`, `CTL_F_R_ICD`, judged per ICD image); Glide switches read through `hwcGetenv` are
Glide-key rows (`CTL_ST_GLIDE`, `CTL_WHEN_LAUNCH`), Glide `getenv`-only switches are environment rows
with `CTL_F_R_GLIDE` (the settings test requires a registry-capable Glide-only name to live in the Glide
key, `test_3dfxctl_settings.py:231-235`). Every non-default choice of a 2.3.0+ row carries a `cap`.
Names marked *(proposed)* do not exist yet - the panel row lands only with (or after) its reader, because
`test_every_environment_row_is_read_from_the_environment` / `..._glide_registry_row_...` check the fork
sources (`test_3dfxctl_settings.py:205-235`), which must be the branch that has the reader.

### 5.1 Summary table

| # | tab / group | label | store: name(s) | choices (value) | reader / status | gate | default | presets D/Q/S |
|---|---|---|---|---|---|---|---|---|
| R1 | OpenGL / OpenGL image | Texture compression | ENV `RETROGL_TEXCOMPRESS` | Game decides (absent) / Off (`0`) / **Force** (`force`) | ICD 0.1.92 (`fxtexcomp.h:44-110`) - EXISTS | Force: `RETROGL_CAP:RETROGL_TEXCOMPRESS=force` (ICD 0.1.93) | absent | absent / `0` / `force` (fallback absent) |
| R2 | OpenGL / OpenGL image | Real 16-bit colour in 16-bit games | ENV `RETROGL_COLOR16` | Off (absent) / On (`1`) | ICD 0.1.90+ (`fxcolor16.h:1-56`) - EXISTS | name (every reader knows `1`) | absent | absent / keep / `1` |
| R3 | Emulation / Who gets it | Emulated DOOM 3-class features | ENV `RETROGL_EMULATE` *(proposed)* | No game (absent) / DOOM 3 only (`doom3`) / Every OpenGL game (`all`) | ICD, new | each value capped | absent | absent / keep / keep |
| R4 | Emulation / How | DOT3 bump mapping | ENV `RETROGL_DOT3` *(proposed)* | build default (absent) / Flat (`flat`) / Per vertex (`vertex`) / Baked (`bake`) | ICD, new (DOT3 research) | each capped | per build (`RETROGL_DEFAULT`) | absent / keep / keep |
| R5 | Emulation / How | Cube maps | ENV `RETROGL_CUBEMAP` *(proposed)* | build default / Stub (`stub`) / Face select (`face`) / Paraboloid (`paraboloid`) | ICD, new (cube research) | each capped | per build | absent / keep / keep |
| R6 | Emulation / How | Two-sided stencil (one pass for shadow volumes) | ENV `RETROGL_STENCIL2S` *(proposed)* | Off (absent) / On (`1`) | ICD, new | capped | absent | absent / keep / keep |
| R7 | 3D & Glide / Geometry (experimental) | Hidden-geometry culling (HSR) | ENV, MULTI `FX_GLIDE_HSR\|FX_GLIDE_HSR_SLI` | Off (absent) / Large only (`1\|1`) / Every triangle (`2\|1`) / + quad pairs (`3\|1`) / Only under AA (`aa\|1`, future) | Glide `retro3dfx-hsr` (`ghsr.c:10-37,296-328`) - BRANCH, not deployed | name for 1-3; `aa` capped | absent | absent / keep / keep (measured slower) |
| R8 | AA & SLI / Anti-aliasing quality | AA filter | GLIDE `FX_GLIDE_AA_FILTER` *(proposed)* | Standard 2-tap (absent) / Quincunx - sharper (`qx_sharp`) / Quincunx - smoother (`qx_smooth`) | Glide, new | each capped | absent | keep / keep / keep (AA) |
| R9 | AA & SLI / Anti-aliasing quality | Texture sharpness under AA | GLIDE `FX_GLIDE_AA_LOD_BIAS` *(proposed)* | None (absent) / -0.5 / -1 / -2 | Glide, new | `=*` | absent | keep / keep / keep (AA) |
| R10 | OpenGL / Performance (experimental) | CPU vertex path | ENV, MULTI `MESA_NO_SSE\|MESA_NO_ASM` | Automatic - SSE (absent) / 3DNow! (`1\|`) / x87 (`\|1`) | Mesa core (`common_x86.c:322-366`) - EXISTS | name | absent | absent / keep / keep |
| R11 | OpenGL / Performance (experimental) | Reuse transformed vertices across passes | ENV `RETROGL_TNL_REUSE` *(proposed)* | build default / On / Off | ICD, new (T&L research) | capped | per build | absent / keep / keep until measured |
| R12 | OpenGL / Performance (experimental) | Guard-band clipping | ENV `RETROGL_GUARDBAND` *(proposed)* | build default / On / Off | ICD, new | capped | per build | absent / keep / keep until measured |
| R13 | Dashboard / Recording | Record game statistics for the dashboard | ENV `FX_GLIDE_STATS` | Off (absent) / On (a fixed path, e.g. `C:\RETRO_AGENT\glidestats.jsonl`) | Glide `retro3dfx-stats` (`gstats.c:202`, getenv) - BRANCH | name | absent | absent / keep / keep |
| R14 | Dashboard / In game | On-screen statistics | GLIDE `FX_GLIDE_OSD` *(proposed)* | Off (absent) / Frame rate (`fps`) / Full (`full`) | Glide, new | each capped | absent | absent / keep / keep |

Deliberately NOT proposed as rows: fragment-program ("pixel shader") emulation for DOOM 3's ARB2 path,
and `MESA_FX_ALLOW_VP` (Mesa's software vertex programs, marked "dangerous" in `fxdd.c:2037-2043`) -
see 5.4. Boot-time vcr-kmd switches (e.g. `Diag\D3DFeat` tiled render targets) stay out under the
existing no-reboot rule (`test_3dfxctl_logic.c:335-337`).

### 5.2 Texture compression (R1) - the first gated choice

- **Reader:** ICD 0.1.92 `force`: "game mode for every compressed request, and on a Voodoo4/5 a PLAIN
  RGB or RGBA request of a 2D texture is stored as FXT1 too", textures the game updates in place go back
  to uncompressed (`fxtexcomp.h:44-110`). Only a Voodoo4/5 advertises compression
  (`fxdd.c:1978-1983`). **H**
- **Measured on `.124`** (4 chips, ICD 0.1.92, `forcefxt1/README.md:9-36`): no AA Quake II +9.4 %
  (1024x768x32) / +18.1 % (1600x1200), Quake III +10.9 % / +30.6 %; 2x AA +13.0 to +31.8 %; 4x AA
  +20.3 to +34.7 %; image 35.4 dB PSNR (Quake II) / 32.0 dB (Quake III), "lightmaps a little
  blotchier". **H**
- **CPU side not measured:** Mesa's FXT1 encoder runs Lloyd vector quantisation per 8x4 block with up
  to `LL_N_REP 50` iterations (`src/mesa/main/texcompress_fxt1.c:282-286,496-520`); force moves
  EVERY plain texture through it at upload. **INFERENCE (M):** level-load time grows (tens of ms per
  large texture worst case); measure load time before any talk of making Force the default.
- **Help text should say:** lossy (4 bits a texel), the measured gains, "faster most where the card is
  the limit - high resolutions and anti-aliasing", "longer level loads (not yet measured)", and that
  DOOM 3 already asks for compression by default (`image_useCompression` "1" and
  `image_usePrecompressedTextures` "1", i.e. its `.dds` files, `Image_init.cpp:52-55`) whenever
  `GL_ARB_texture_compression` + `GL_EXT_texture_compression_s3tc` exist (`RenderSystem_init.cpp:370-378`;
  both are advertised on a V4/5), and precompressed uploads are stored as they arrive in every mode
  (`fxtexcomp.h:120-124`), so Force changes little there. **H** (facts) / **M** (DOOM 3 effect, not
  measured)
- **Presets:** Maximum speed -> Force when offered, else absent; Maximum quality keeps `"0"` (an open
  question since 2.2.0, `DEPLOY.md:132-134`); Defaults -> absent. The user decided "default to
  compressed, but allow me to change it" (`DEPLOY.md:73-74`); the box default stays Game decides
  (`forcefxt1/README.md:40-41`) unless the user says otherwise.
- **Tests to change deliberately:** `test_3dfxctl_logic.c:486-493`, `test_3dfxctl_settings.py:300-304`
  (they encode "nothing forces it on").

### 5.3 Real 16-bit colour (R2) - an existing ICD feature with no row

- `RETROGL_COLOR16=1`: a 24/32-bit pixel-format request is matched as 16-bit (RGB565, 16-bit Z) when
  the game's display mode is 16 bpp or less; any other value or unset = 0.1.89 behaviour; read once from
  the process environment (`fxcolor16.h:21-56`). Only affects games that go through the ICD's own
  `wglChoosePixelFormat` (Quake II's `gl_bitdepth 16`), not games that pick a format themselves (Quake
  III) or reach it as the SYSTEM ICD (`fxcolor16.h:37-41`). **H**
- Measured: Quake II 1024x768 real 16-bit 219.5 fps vs 174 at 32-bit (no AA), with Force at 4x AA
  51.5 -> 92.5 fps (`forcefxt1/README.md:12,38-39`); "+32-53 %" for Quake II under AA
  (`reinventfx/README.md:48`). Cost: 16-bit colour and Z (banding/dither; no stencil - `fxcolor16.h:42-45`).
  **H**
- Gate: name only (every build that reads it knows `1`). Help must say "no stencil in 16-bit: never for
  DOOM 3" (DOOM 3 needs stencil for its shadows; DOOM 3 asks 32-bit with 8-bit stencil,
  `doom3/README.md:16-18,47-48`). **H**

### 5.4 Emulation tab (R3-R6) - "DOOM 3 compatibility"

What DOOM 3 needs (FACT, **H**): `R_CheckPortableExtensions` errors out unless `GL_ARB_multitexture`,
`GL_ARB_texture_env_combine`, `GL_ARB_texture_cube_map` and `GL_ARB_texture_env_dot3` are all present
(`RenderSystem_init.cpp:334-362,527-530`,
https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderSystem_init.cpp#L527-L530);
with both DOT3 and cube maps the ARB back end draws an extra bump pass per light interaction - DOT3 of
the bump map with a normalisation cube map into destination ALPHA, colour writes masked
(`draw_arb.cpp:153-200`). Our ICD has neither feature (`doom3/README.md:35-39`).

Design (PROPOSAL):

- **R3 "who gets emulated features" is separate from R4-R6 "how".** Advertising cube maps/DOT3 changes
  the path every game that checks for them takes (an extra pass, emulated slowly), and the extension
  string grows (4.2 rule 4). So the default is **No game**. "DOOM 3 only" is implemented by the ICD
  matching its process image name (`DOOM3.exe`, `DOOM3_V5.exe`, ...) at context creation - the only
  place that works however DOOM 3 is started (desktop `.bat`, agent `LAUNCH`, the bench); the panel
  cannot scope an environment value to one process (2.4). Alternative: the staged DOOM 3 launcher sets
  `RETROGL_EMULATE=all` (a library change per the staged-game rules); then the panel should detect it
  (5.7). DOOM 3 uses the SYSTEM ICD whatever `r_glDriver` says (`doom3/README.md:20-22`), so for DOOM 3
  only the system ICD's caps matter.
- **R4 DOT3 modes:** `flat` only lets the stock exe start - it still costs the bump pass unless the ICD
  recognises and drops it (the bypass exe, `doom3/README.md:40-46`, skips it for free); `vertex` and
  `bake` are the quality options. **Costs belong to the DOT3 research**; the row's help states them
  per mode, with the CPU/card split. **INFERENCE (H)** for the flat-mode cost from `draw_arb.cpp:153-200`.
- **R5 cube map modes:** affect the normalisation cube map (only needed by real per-pixel DOT3) and
  material stages that bind cube maps (skies, reflections draw nothing today, `doom3/README.md:42-45`).
  Costs from the cube-map research.
- **R6 two-sided stencil:** the retail 1.3 exe resolves `glActiveStencilFaceEXT` and has
  `r_useTwoSidedStencil` (string scan of the staged `DOOM3.exe`, 5,832,704 bytes - read-only), but id's
  GPL renderer draws every shadow volume twice, front then back faces, and references the extension only
  for `gfxInfo` (`draw_common.cpp:1146-1164`; `RenderSystem_init.cpp:448-457,1853-1858`). Whether the
  retail renderer uses one pass is **unknown** (L). Offer R6 only after an A/B with
  `r_useTwoSidedStencil 0/1` shows an effect; the CPU win comes from transforming each shadow vertex once
  instead of twice (the ICD splits each batch by facing, which its cull/two-side code already computes -
  the `FX_TWOSIDE_BIT` triangle templates, `fxtris.c:501-516`), at identical fill. An ICD pass-reuse
  cache (R11) gets the same CPU saving without advertising anything. **INFERENCE (M)**
- **Pixel-shader emulation:** the article's D3-4-V5 gets its speed from CONTENT - "The shaders have been
  stripped and replaced with fixed function calls. The textures have been combined into a single layer
  containing all the details of what used to be 3-8 layers" (PDF p.5) - which no driver switch can
  reproduce for id's stock data. Advertising `ARB_fragment_program` would send DOOM 3 to its ARB2 path
  with per-pixel programs the VSA-100 cannot run. **H** (article quote) / **INFERENCE (H)** (ARB2)

### 5.5 HSR (R7) and "AA-only culling"

- Reader: `FX_GLIDE_HSR` levels 1/2/3 (large primitives / every triangle / + quad pairs), read with
  plain `getenv` ON PURPOSE ("so a value left under the 3dfx key cannot turn it on for every Glide
  application on the box", `ghsr.c:10-13`); `FX_GLIDE_HSR_SLI=1` needed for multi-chip sessions
  (`ghsr.c:24-25,482-483`); it hands off for the session when `GR_AA_MULTI_SAMPLE` is enabled
  (`ghsr.c:562-573`). Branch `retro3dfx-hsr` `4429ef6`, NOT deployed
  (`docs/v56k-benchmark-plan.md:211-214`). **H**
- Measured (4 chips, no AA, `reinventfx/README.md:117-158`): TFE 75.0 -> 64.1 (-14.5 %, level 2) / 60.3
  (level 3); Quake III 122.0 -> 117.5 / 113.3; Quake II 174.0 -> 166.1; break-even at Quake III 1600x1200;
  culler CPU 0.8-2.7 ms a frame; only 1.4-4 % of triangles wholly hidden; frames bit-identical. **H**
- **Panel consequences:** an environment row (the Glide author's choice) - note that `HKCU\Environment`
  also reaches every game started from Explorer, so the row must stay experimental and off by default;
  compound with `_SLI` (4.7); never in a preset (it is slower here); help quotes the measured losses.
  `aa` ("only under AA") is offered only when a Glide declares `RETRO3DFX_CAP:FX_GLIDE_HSR=aa`: today's
  build turns itself off under AA, and its model still lacks T-buffer masks and secondary buffers
  (`reinventfx/README.md:154-158`). **H** (facts) / **PROPOSAL**
- **What AA-only could buy (INFERENCE, L):** under AA the CPU waits on the card, so the culler's CPU
  time is hidden and the gain is the fill of wholly hidden triangles - bounded by their pixel share
  (unknown; the triangle share is 1.4-4 %). Expect a few percent at best; measure before building.
- Precedent: 3dfx's own 1.04.01 driver had a hidden HSR setting, registry values "from 0 (disable) to 4
  (aggressive tiling)" exposed on the Advanced Features tab by a third-party tweak, with "the removal of
  the front surface" artifacts and gains mostly on the Voodoo4 (AnandTech, Dec 2000,
  https://anandtech.com/show/683/7 and following pages, via search; site now redirects). **M**

### 5.6 Quincunx sharper/smoother (R8) and AA texture LOD bias (R9)

- **What ReinventFX shows:** "Quincunx Sharper" 57.8 / 45.1 fps and "Quincunx Smoother" 56.4 / 43.9
  (HSR on / off) against 103.2 / 81.0 without FSAA, "Smoother LOD -1" 51.2 / 40.0 and "LOD -2" 44.9 /
  35.1, "-9 % / -20 % cost of LOD bias -1 and -2", on a Voodoo5 **5500**, 1024x768 **16-bit**, TFE 1.05
  (PDF p.8 chart; `reinventfx/README.md:28`). Nothing says how the modes are built. **H** (numbers)
- **What Quincunx means:** NVIDIA's 2-sample mode resolved with 5 taps: "GL_NICEST uses 5-tap Quincunx
  multisample filtering while GL_FASTEST uses standard even-weighted 2-tap multisample filtering of the
  pixel's 2 samples"; "Three of the five taps source samples outside the pixel's footprint of two
  samples" (https://registry.khronos.org/OpenGL/extensions/NV/NV_multisample_filter_hint.txt). **H**
- **What our stack has:** 2x AA = two chip pairs rendering the same frame at different sample offsets,
  blended per pixel at scan-out (cfg 6 on 4 chips, `ctl_logic.h:534-540,586-591`); the offsets are already
  registry-capable Glide names `FX_GLIDE_AA2_OFFSET_X0/Y0/X1/Y1` (GLIDE_34GETENV -> hwcGetenv,
  `gpci.c:1335-1336,1464-1495`; defaults -0.25/+0.25 diagonal, `incsrc/h3defs.h:573-651`); the 2x2 / 4x1
  scan-out filter exists only for 16-bit output (`ctl_logic.h:211-216,341-344`). **H**
- **Hypothesis (L):** on a VSA-100 a "Quincunx" can only be 2x AA with a centre+corner sample pair plus
  the 16-bit scan-out filter supplying neighbour taps - "smoother" 2x2, "sharper" 4x1 - consistent with
  ReinventFX benchmarking at 16-bit. Unverified; the AA researcher owns it.
- **Panel design (PROPOSAL):** R8 lists only the modes a Glide declares (`RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=qx_sharp`
  / `=qx_smooth`), is enabled only while the chip mode is an AA mode, and inherits the AA confirmation
  rules (no preset; the confirmation dialog). Avoid "Sharper/Smoother" alone in the label - the 3D tab
  already uses those words for 16-bit alpha blending (`ctl_logic.h:207-210`). R9 is a Glide-key number
  applied only when `aaSample > 0`, in Glide's texture setup (so OpenGL games through our ICD get it
  too; the ICD only calls `grTexLodBiasValue` when `FX_LOD_BIAS` is non-zero, `fxsetup.c:947-955`).
  Help: "sharper textures under AA; costs texture bandwidth" with our numbers once measured (a -0.5
  bias already cost RtCW 17 % without AA, `test_icd_lodbias_default.py:5-8`). Period precedent: reviewers
  paired the Voodoo5's LOD bias with the FSAA level (AnandTech V5 review, https://www.anandtech.com/show/580/22,
  via search). **M**

### 5.7 T&L switches (R10-R12), statistics (R13), overlay (R14), launcher overrides

- **R10** exposes switches that exist in every build: `MESA_NO_SSE` (3DNow! transforms instead),
  `MESA_NO_ASM` (x87 C) (`common_x86.c:322-366`); the profile shows the SSE transforms in use
  (`__mesa_sse_transform_points3_general` 3.2 %, `doom3/prof_doom3v5_640.report.txt`). A diagnostic A/B
  row, experimental, never in a preset. **H**
- **R11/R12** are placeholders for the T&L research's switches (the DOOM 3 README names the levers:
  reuse transformed vertices across passes, the immediate-mode loopback ~3 %, per-triangle polygon offset
  2.3 %, and a guard band that cannot help infinite shadow volumes; `doom3/README.md:54-71`). Pattern:
  each ships opt-in as a capped checkbox; when it graduates to default-on in the ICD it declares
  `RETROGL_DEFAULT:<VAR>=1` and the row turns into a default-ON "off switch for diagnosis", the
  `RETROGL_EXT_SHADOW=0` precedent (`fxapi.c:872-879`). **PROPOSAL**
- **R13** `FX_GLIDE_STATS=<file>`: one JSON line per fullscreen session (frames, triangles by path,
  FIFO bytes, MakeRoom/swap/idle waits in rdtsc cycles, texture downloads), off = one test per hook
  (`gstats.h:1-48`, branch `retro3dfx-stats` `04f57c2`, read with `getenv`, `gstats.c:202`); measured
  cost < 1 % (TFE 74.7 vs 75.3, Quake III 121.9 vs 122.1, `reinventfx/README.md:96-98`). The panel
  writes a fixed path it then reads for the dashboard. **H**
- **R14** an in-game overlay (proposed `FX_GLIDE_OSD`), drawn at swap time like 3dfx's own logo:
  `_grShamelessPlug` saves state, writes a 565 image through the pixel pipeline into the back buffer
  with `_grLfbWriteRegion(FXTRUE, GR_BUFFER_BACKBUFFER, ...)` and restores state, called from
  `grBufferSwap` (`gbanner.c:130-185`, `gglide.c:2675`). An LFB write needs no texture memory, which a
  Glide application owns. **INFERENCE (M)** cost: a 160x16 strip is 5 KB a frame plus a state save and
  restore - well under 0.1 ms. SLI/AA behaviour of pipeline LFB writes is **unverified** on our stack
  (our Glide refuses multi-chip AA LFB *reads*, `e767d89` "refuse multi-chip AA LFB reads"). No hotkey
  that changes rendering (the panel deliberately offers no live AA toggle keys, `DEPLOY.md:246`).
- **Launcher overrides (PROPOSAL):** scan `<games roots>\*\*.bat` for `set <panel env name>=` lines and
  say on the row "DOOM 3's launcher sets RETROGL_EMULATE=all - this row does not apply to it" (a few
  dozen small files; negligible cost). Same honesty rule as the override list for Glide keys.

---

## 6. The dashboard (PROPOSAL, with what exists)

What ReinventFX shows (**L-M**, read from a JPEG photo on PDF p.7, a `cmd.exe` menu behind 3DMark):
"1 = driver normale (niente HSR, niente dashboard)", "2 = dashboard, driver normale (l'HSR resta
bloccat...)", "3 = dashboard, HSR con rimozione (BLOC MAIUSC: rim...)" - i.e. a launcher choosing a
driver variant with or without a "dashboard", and Caps Lock ("BLOC MAIUSC") apparently toggling HSR
removal at run time. Nothing more is published.

Constraint (**H**): the panel's live timer reads the driver only while the panel itself is the
foreground window - "no driver escapes at all while a fullscreen game (or anything else) has the
foreground" (`3dfxctl.c:3668-3697`). A fullscreen game also hides the panel. So:

1. **Dashboard tab (panel, foreground only):**
   - per chip: PCI slot, memory (`vcr_info.chip_slot[]`, `fb_per_chip`), core clock from each chip's
     PLL word (`vcr_clock_res.cur_pll[]`, `vcr_ioctl.h:504-517`; the Clock tab's GET writes nothing,
     `3dfxctl.c:437-440`), SLI membership (`sli_chips`, `sli_result`), whether each slave's command FIFO
     is on (`VCR_ESC_FIFO` QUERY "writes no register", `vcr_ioctl.h:519-583`), the Glide owner process.
     No temperature or per-chip load exists in the interface. **H**
   - **last game session:** the last line of the stats file (R13) and the last context block of
     `C:\retrogl.log` (`fxrlog.h:25-41`), i.e. which build, pixel format and switch values the game ran
     with - the post-condition of every environment row, which the project's rules ask for instead of
     trusting Apply. Per-chip pixel share needs the pixel-counter branch (`retro3dfx-pixstats`
     `b187da7`, "an even four-way chip split", `reinventfx/README.md:92-98`). **H** (data exists) /
     **PROPOSAL** (view)
   - **bottleneck meter:** from the stats line's wait cycles, "the CPU waited on the card N % of the
     last session". INFERENCE (H): a high value means quality settings that load the card (AA,
     Quincunx, AA LOD bias, Off compression) cost fps and Force/real-16-bit gain it; a low value means
     the game is CPU-bound (DOOM 3: ICD software T&L 42.7 %, `doom3/README.md:54-63`) and card-side
     quality is nearly free. This is the panel's way of showing "the right balance" per game.
2. **In-game overlay (R14):** live fps / frame time / chips / AA mode, drawn by Glide.

---

## 7. CPU vs VSA-100 balance of each row (estimates for the help texts)

| row | CPU (2 GHz Athlon XP) | VSA-100 | quality vs a DX8 card | source / confidence |
|---|---|---|---|---|
| Panel caps scan | ~1.5-4 ms per ICD image at panel start, 0 in games | 0 | n/a | INFERENCE M |
| R1 Force FXT1 | FXT1 encode at upload (Lloyd VQ, <= 50 iterations per 8x4 block) - load time, unmeasured | texel bandwidth / memory 1/4-1/8 of 16/32-bit; +9 to +35 % fps | 32-35 dB; S3TC-class artefacts (DX8 cards used DXT) | `forcefxt1/README.md` H; encoder cost M |
| R2 real 16-bit | ~0 | half the colour+Z bandwidth; Quake II 1024x768 174.3 -> 219.5 fps (+26 %) without AA, more under AA | 16-bit banding, no stencil | `fxcolor16.h`, `forcefxt1/README.md:11-12,38-39` H |
| R3-R5 emulation | per mode, from the DOT3/cube research; `flat` adds a full extra pass per light interaction (T&L again) unless dropped | extra pass fill | flat = no bumps (as today); vertex = Gouraud-lit bumps; bake = closest | `draw_arb.cpp:153-200` H; costs pending |
| R6 two-sided stencil | saves the second transform of every shadow-volume vertex IF the game uses it | same fill, a few register writes per facing change | identical | `draw_common.cpp:1146-1164` H; effect on retail L |
| R7 HSR | +0.8-2.7 ms per frame | -1.4-4 % triangles | identical (pixel-exact) | `reinventfx/README.md` H |
| R8 Quincunx | ~0 | 2x AA fill (~-48 % fps on our 4 chips: Quake II 174.3 -> 89.8 at 2x) + scan-out filter (free) | blurrier than box 2x by design (3 of 5 taps outside the pixel) | `forcefxt1/README.md:31-36` H; NV spec H; VSA mapping L |
| R9 AA LOD bias | 0 | more texel bandwidth (their -9 %/-20 % at -1/-2) | sharper textures, shimmer | article chart H; ours unmeasured |
| R10-R12 T&L | the lever: ICD T&L is 42.7 % of DOOM 3's CPU | 0 | identical | `doom3/README.md` H |
| R13 stats | < 1 % | 0 | n/a | `reinventfx/README.md:96-98` H |
| R14 overlay | < 0.1 ms/frame (5 KB LFB write + state save/restore) | a small pipeline write | n/a | INFERENCE M |

---

## 8. Where the rows go, presets, `/report`

- **Tabs:** add `CTL_TAB_EMU` ("Emulation") and `CTL_TAB_DASH` ("Dashboard") before `CTL_NTABS`
  (`ctl_logic.h:66-67`) and their names in MainProc's table; keep groups contiguous (the native test).
  New ids go last after `CTL_ID_GL_TEXCOMPRESS` (`ctl_logic.h:134`).
- **Presets:** extend `ctl_presets[]`: gated values fall back (4.4); presets never touch AA rows (R8,
  R9 - the existing pin `test_3dfxctl_panel.py:282-286` covers SliAA only; add the new AA rows),
  emulation rows (R3-R6), HSR (R7) or diagnostics (R10); Driver defaults still deletes everything.
- **`/report`:** per image a `caps:` line (the collected markers) and per row `offered:` / `not
  offered (why):` - the agent reads `/report` (`DEPLOY.md:12`), so fleet tooling can verify the panel's
  view without a screenshot.
- **Bench:** every new environment row into `BENCH_ENV` with `""` (the stack default) - enforced.
- **Version:** panel 2.3.0, `VERSIONINFO` in step (`check_pe`, `DEPLOY.md:264-272`); the agent ships it
  from the share at the next agent start (`DEPLOY.md:274-283`).

---

## 9. Build order for the implementer

1. **ICD 0.1.93** = 0.1.92 + `fxcaps.h` + one context-creation log line listing the caps (no rendering
   change; `unset` = 0.1.92 call for call). Source test: caps vs parsers; prefix only in `fxcaps.h`.
2. **Panel 2.3.0 mechanism:** `ctl_choice.cap`, `ctl_caps_collect`, `ctl_choice_state`, fail-closed
   offering, preset fallback, `[WARN]` per image, `/report caps:`; Glide image judging (D3) incl.
   game-local `glide3x.dll`; `GamesDir` root (D4). Tests from 4.8.
3. **Rows that need no new reader:** R1 Force (with ICD 0.1.93 installed), R2 real 16-bit, R10 CPU
   path; fix D1 (LOD bias labels; with `RETROGL_DEFAULT`), refresh D2 only with the user's decision on
   the AA wording, D5/D6 docs.
4. **Dashboard tab** (read-only) and R13 once the stats branch is the deployed Glide.
5. **Rows that wait for readers** (R3-R9, R11, R12, R14) - each lands in the change that ships its
   reader and its caps, never before.

Verification on `.124` (owning session, per DEPLOY.md's steps): with 0.1.92 installed the Force choice
must be absent with the "no capability list" note; after deploying 0.1.93 it must appear; Apply Force ->
`REGREAD HKCU Environment` shows `RETROGL_TEXCOMPRESS=force`; start Quake II from its desktop icon
(not `LAUNCH`) and `DOWNLOAD C:\retrogl.log`: the `texcompress: RETROGL_TEXCOMPRESS=force` line.

---

## 10. Open questions (need the user or a measurement)

1. Should Force become the box default for Voodoo4/5 (the user's "default to compressed")? It costs
   lightmap quality and (unmeasured) load time.
2. Should Maximum quality keep turning compression Off (the panel author's choice, `DEPLOY.md:132-134`)?
3. AA wording: are 2x/4x/8x still "EXPERIMENTAL" in a person's tool now that AA runs unattended
   through `v56k_aa_round.py`? (The confirmation and SliAA arming would stay either way.)
4. Per-game scope: ICD exe-name matching ("DOOM 3 only") or library launcher `set` lines - or a general
   ICD app-profile file (a bigger feature)?
5. Does retail DOOM 3 1.3 draw shadow volumes in one pass with `GL_EXT_stencil_two_side`? (GPL source:
   no.) Decides whether R6 is worth building before R11.
6. Force's level-load cost (FXT1 encode) - measure before recommending it widely.
7. What exactly a VSA-100 "Quincunx" is (the 5-tap resolve has no direct hardware equivalent).
8. Can the HSR culler be made correct under AA (T-buffer masks, secondary buffers), and does it pay there?

---

## 11. Load-bearing claims, kept apart

| # | claim | kind | source | conf. |
|---|---|---|---|---|
| C1 | The panel judges an ICD-only row by the variable NAME as a whole C string, byte before not judged | FACT | `scripts/3dfx/3dfxctl/ctl_logic.h:478-532` | H |
| C2 | ICD 0.1.89-0.1.91 read `RETROGL_TEXCOMPRESS` but treat `force` as unknown = the default | FACT | ICD 0.1.91 `git show 841ae17:src/mesa/drivers/glide/fxtexcomp.h` lines 157-168 (no `force` branch: unknown -> `FXTC_GAME`); 0.1.92 adds it, `fxtexcomp.h:245-258` | H |
| C3 | `force\0` occurs 6-7x in every ICD image since 0.1.86 (mingw CRT symbols), so a value-word search reports false support | FACT (measured here) | the four DLLs in `voodoo-cleanroom/out/`, scratch scan | H |
| C4 | Mesa's extension table puts cube-map/DOT3/two-sided-stencil names into every ICD image (0.1.86-0.1.92) without implementing them | FACT | `src/mesa/main/extensions.c:67,71,108`; scan | H |
| C5 | Environment rows = REG_SZ in `HKCU\Environment` + `WM_SETTINGCHANGE("Environment")`; children inherit the parent's environment | FACT | `3dfxctl.c:786-802,2840-2849`; https://learn.microsoft.com/en-us/windows/win32/procthread/environment-variables | H |
| C6 | Since ICD 0.1.86 an absent `FX_LOD_BIAS` means no bias; the panel labels -0.5 the default | FACT | `fxsetup.c:947-955`; `ctl_logic.h:230`; `tests/python/test_icd_lodbias_default.py` | H |
| C7 | The panel's AA evidence predates the 2026-09-30 AA fix and the unattended 2026-12-15 AA rounds | FACT | `ctl_logic.h:586-603`; `CLAUDE.md:332`; `forcefxt1/README.md:28-36` | H |
| C8 | Glide-read rows are not judged against the installed Glide (`glide_noplugin` unused) | FACT | `3dfxctl.c:351,619-620`, `ctl_logic.h:478-482` | H |
| C9 | Forced FXT1 measured +9.4 to +34.7 %, 32-35 dB | FACT | `forcefxt1/README.md:9-36` | H |
| C10 | The FXT1 encoder iterates up to 50 Lloyd passes per block, so Force costs load time | FACT (code) / INFERENCE (cost size) | `texcompress_fxt1.c:282-286,496` | M |
| C11 | HSR needs `FX_GLIDE_HSR_SLI=1` on multi-chip sessions and hands off under AA; measured -4 to -20 % | FACT | `ghsr.c:24-25,482-483,562-573`; `reinventfx/README.md:117-158` | H |
| C12 | Stock DOOM 3 requires cube maps and DOT3; with both, the ARB path adds a DOT3 bump pass per interaction | FACT | `RenderSystem_init.cpp:527-530`; `draw_arb.cpp:153-200` | H |
| C13 | id's GPL renderer draws shadow volumes in two passes; retail 1.3 resolves `glActiveStencilFaceEXT` | FACT (both) / INFERENCE (whether retail uses it: unknown) | `draw_common.cpp:1146-1164`; string scan of the staged `DOOM3.exe` | H / L |
| C14 | Quincunx = 2 samples, 5 taps, 3 taps outside the pixel | FACT | https://registry.khronos.org/OpenGL/extensions/NV/NV_multisample_filter_hint.txt | H |
| C15 | A VSA-100 "Quincunx" can only be 2x AA + the 16-bit scan-out filter | INFERENCE | `ctl_logic.h:211-216,341-344`; `gpci.c:1464-1495`; article chart is 16-bit | L |
| C16 | ReinventFX's D3-4-V5 speed comes from content changes (shaders stripped, layers merged) | FACT (their words) | article PDF p.5 | H |
| C17 | ReinventFX's "dashboard" is a launcher-selected driver mode; Caps Lock toggles HSR | INFERENCE from a blurry photo | article PDF p.7 (3DMark screenshot, `cmd.exe` menu) | L-M |
| C18 | Growing an application-visible extension string can crash old games | FACT (documented) | https://sources.debian.org/src/mesa/26.0.0-1/docs/application-issues.rst | H |
| C19 | 3dfx's 1.04.01 driver had a hidden HSR setting, values 0-4, with front-surface artifacts | FACT (secondary, via search; page not fetchable now) | https://anandtech.com/show/683/7 (and /12-/19) | M |
| C20 | 3dfx's own overlay draws via an LFB write through the pixel pipeline at every swap | FACT | `gbanner.c:130-185`, `gglide.c:2675` | H |
| C21 | Glide statistics cost < 1 % | FACT | `reinventfx/README.md:96-98` | H |
| C22 | The panel scan for caps costs a few ms per image on the Athlon | INFERENCE | first-byte + memcmp scan, ~1-3 cycles/byte | M |

Not verified here (would need the box or a build): the panel's real start-up time with many game-local
copies; pipeline LFB writes under SLI/AA; Force's load time; whether retail DOOM 3 uses two-sided
stencil; any number for R3-R6, R8, R9, R11, R12, R14 (no reader exists yet).

---

## Verification (independent)

Fact-check, 2026-12-15, by a separate checker (workflow step); read-only, appended - nothing above was
changed. Twelve claims were picked: the ones sections 4, 5, 6 and 9 build on. Each was re-read at its
source: the panel and evidence files in the v5-hw1214 worktree at the cited lines; the ICD clone's git
objects (`.../voodoo-cleanroom/build/retro3dfx-gl`, HEAD `a82c7e1`); the DLLs in
`.../v5-hw1214/voodoo-cleanroom/out/`, re-scanned with my own script (0.1.90 added); `ghsr.c`/`ghsr.h`
fetched from GitHub at `4429ef61` through the API; the DOOM-3 GPL renderer at `a9c49da5` (API plus a
sparse clone of `neo/renderer`); two Microsoft Learn pages. Verdicts: CONFIRMED / REFUTED / UNVERIFIABLE.

| # | claim (report ref) | verdict |
|---|---|---|
| V1 | ICD-only environment rows are judged by NAME only: whole C string, byte before not judged (C1) | CONFIRMED |
| V2 | ICD 0.1.91 has no `force` in its parser: `force` is an unknown value = the default, game (C2) | CONFIRMED |
| V3 | `force\0` occurs 6-7 times in every image since 0.1.86, from mingw symbols (C3) | CONFIRMED |
| V4 | the cube-map / DOT3 / two-sided-stencil names are in every image but not implemented (C4) | CONFIRMED, one precision |
| V5 | environment rows: REG_SZ in `HKCU\Environment` + the broadcast; children inherit; no per-game store (C5) | CONFIRMED, citation context |
| V6 | absent `FX_LOD_BIAS` = no bias since 0.1.86; the panel calls -0.5 the default (C6 / D1) | CONFIRMED |
| V7 | the AA evidence strings predate the 2026-09-30 fix and the 2026-12-15 rounds (C7 / D2) | CONFIRMED |
| V8 | Glide-read rows are never judged; `G.glide_noplugin` is unused (C8 / D3) | CONFIRMED |
| V9 | Force FXT1: +9.4 to +34.7 %, 32-35 dB (C9) | CONFIRMED, the range needs a qualifier |
| V10 | HSR needs `FX_GLIDE_HSR_SLI=1`, is off under AA, measured -4 to -20 % without AA (C11) | CONFIRMED, two qualifiers |
| V11 | stock DOOM 3 errors out without cube maps + DOT3; the ARB path adds a DOT3 pass into destination alpha (C12) | CONFIRMED |
| V12 | the live timer issues no escapes unless the panel is the foreground window (sec. 6) | CONFIRMED, one precision |

Evidence, claim by claim:

- **V1 CONFIRMED.** `ctl_logic.h:478-482` `ctl_icd_only` = `r->lanes == CTL_LANE_VCR && r->store ==
  CTL_ST_ENV && (r->flags & CTL_F_R_ICD) && !(r->flags & CTL_F_R_GLIDE)`. `ctl_logic.h:495-515`
  `ctl_icd_names` matches `img[i] == p[0] && memcmp(img + i, p, n) == 0 && img[i + n] == 0` with
  `i < len - n` (the NUL must be inside the image), never reads `img[i - 1]`, and requires every
  `|`-separated name. `3dfxctl.c:504-518` `icd_examine` searches only the `ctl_icd_only` rows.
  `tests/native/test_3dfxctl_logic.c:628-634` pins exactly the four OpenGL rows (GAMMA, DITHER, LODBIAS,
  TEXCOMPRESS), and vsync/AA are asserted not judged.
- **V2 CONFIRMED.** `git show 841ae17:src/mesa/drivers/glide/fxtexcomp.h` lines 156-168: `fxtc_mode`
  maps "0"/"off" to `FXTC_OFF`; any other non-empty value that is not "1" or "game" sets `known = 0`
  and leaves `mode = FXTC_GAME`. The file at 841ae17 contains no `"force"` at all. Only four commits
  ever touched the file (`git log --all`): `676acf3`/`eda63f9` (0.1.89) and `3200a5f`/`a82c7e1` (0.1.92),
  and only the 0.1.92 versions contain `"force"`. So 0.1.89, 0.1.90 and 0.1.91 all read `force` as the
  default. 0.1.91 reads the value once, at `fxsetup.c:164`. 0.1.92's `fxtexcomp.h:245-258` adds
  `else if (fxtc_word(e, "force")) mode = FXTC_FORCE;` at lines 251-252. Side note: the clone's
  checked-out branch is `master` (HEAD `a82c7e1`, the same commit as `origin/retro3dfx-092`), not a local
  `retro3dfx-092` as the sources table says. It is the same code.
- **V3 CONFIRMED.** I ran my own scan with the panel's rule (the word plus a NUL inside the image; the
  byte before is not judged). `force` hits: 6 / 6 / 6 / 6 / 7 in 0.1.86 / 0.1.89 / 0.1.90 / 0.1.91 /
  0.1.92 (md5 `97ac2aae` / `d1bcbea3` / `88cda2af` / `ecfe084e` / `e51a87e9`). With a NUL on both sides
  the counts are 0 / 0 / 0 / 0 / 1. The non-exact hits are `__mingw_initltsdrot_force`,
  `__mingw_initltsdyn_force` and `__mingw_initltssuo_force`, plus their `___` copies in the symbol
  table. The scan also reproduced the rest of the 4.1 table: `off` exact 0/2/2/2 and `game` exact 0/2/2/2
  (86/89/91/92), and `RETROGL_COLOR16` rule 1 / exact 0 in 0.1.91 and 0.1.92. 0.1.90, which the report did
  not scan, gives the same values as 0.1.91.
- **V4 CONFIRMED, one precision.** `src/mesa/main/extensions.c:67,71,108` are the `{ OFF, ... }` entries
  for `GL_ARB_texture_cube_map`, `GL_ARB_texture_env_dot3` and `GL_EXT_stencil_two_side`.
  `fxDDInitExtensions` (`fxdd.c:1906-2049`) enables none of them. The glide driver never calls
  `_mesa_enable_sw_extensions` or `_mesa_enable_1_3_extensions` (these would enable them,
  `extensions.c:188,191,223,291,293`), and `git log --all -S<name> -- src/mesa/drivers/glide` returns no
  commit for any of the three names. Each name is a whole C string exactly once in all five DLLs.
  Precision: "not implemented" means our driver never enables or advertises them. Mesa's generic code
  for them is compiled into the image but switched off (DOT3 combine in `swrast/s_texture.c` and
  `main/texstate.c`, cube-map targets in `teximage.c`). This supports the report's point that a string
  search cannot tell an implemented extension from a known one.
- **V5 CONFIRMED, citation context.** `3dfxctl.c:786-789` `store_root` is HKCU for `CTL_ST_ENV`.
  `:791-802` `store_path` gives `CTL_KEY_USER_ENV` = `"Environment"` (`ctl_logic.h:150`). Writes go
  through `reg_set_sz`, which is `RegSetValueExA(..., REG_SZ, ...)` (`3dfxctl.c:243-249`). `env_changed`
  is set after any environment-row write (`:2811-2812`) and after an environment override is removed
  (`:2830-2832`). Then `SendMessageTimeoutA(HWND_BROADCAST, WM_SETTINGCHANGE, 0, (LPARAM)"Environment",
  SMTO_ABORTIFHUNG, 5000, &res)` runs (`:2840-2849`). The store enum (`ctl_logic.h:69-77`) has no
  per-process or per-game store. Microsoft Learn's environment-variables page (fetched) says verbatim:
  "By default, a child process inherits the environment variables of its parent process." The
  WM_SETTINGCHANGE sentence the report quotes is also verbatim, but on that page it refers to SYSTEM
  variables in `HKLM\System\CurrentControlSet\Control\Session Manager\Environment`. The user case,
  which is what the panel writes, is on the WM_SETTINGCHANGE page
  (https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-settingchange): "To effect a change in the
  environment variables for the system or the user, broadcast this message with lParam set to the
  string "Environment"." The mechanism and the report's conclusion both stand.
- **V6 CONFIRMED.** ICD `fxsetup.c:947-955` and `:993-999` (at `a82c7e1`):
  `fx_default_lodbias = e ? (float) atof(e) : 0.0f;` and `grTexLodBiasValue` is called only when the
  value is `!= 0.0f`. Commit `64f9764` (2026-12-06): "voodoo-cleanroom ICD 0.1.86: no forced LOD bias by
  default (was -0.5 at every texture setup)". The panel's `ctl_logic.h:229-234` has
  `{ "Sharp - a -0.5 bias (default)", NULL }`, so absent is labelled -0.5. Its
  `{ "Neutral - exactly what the game asks", "0" }` behaves exactly like absent in the ICD, because 0.0 is
  never applied. No choice writes -0.5. `DEPLOY.md:61` says "absent (-0.5)". The label is only right for
  an ICD older than 0.1.86.
- **V7 CONFIRMED.** `ctl_logic.h:587-603` holds the evidence strings. cfg 6: "draws a ghost / double
  image ... (supervised, 2026-09-27)". cfg 7: "FROZE THE WHOLE PC inside Glide's open (2026-09-26 ...;
  not re-run since)". cfg 8: "never run on this board". v5-hw1214 `CLAUDE.md:332` says: "in-game AA
  works (2026-09-30): 2x/4x/8x in Quake II, 4x in Quake III, CS 1.6 and UT99 Glide, 8x in Quake III and
  UT99 ... AA may run UNATTENDED since 2026-12-15 ... only through
  scripts/benchmarks/v56k_aa_round.py". That contradicts the 8x string outright, and the other two
  strings predate the fix. `forcefxt1/force_cfg6_2x.log` and `force_cfg7_4x.log` (2026-12-15
  18:25-18:49) are `v56k_aa_round.py` rounds on 192.168.1.124. Each arms `Diag\SliAA = 1 (read back)`,
  runs 9 cells, then disarms. The logs do not say whether anyone was present; the CLAUDE.md line is the
  authority for the policy.
- **V8 CONFIRMED.** `glide_noplugin` occurs exactly twice in the panel source: the declaration at
  `3dfxctl.c:351` and the out-parameter of `glide_dll_check` at `:620`. It is never read.
  `CTL_F_NEEDS_PLUGIN` disables its row only on `!G.plugin_present` (`:1014-1018`). The only other
  `CTL_F_R_GLIDE` test in `3dfxctl.c` (`:900`) adds a note about a copy in the Glide key, and
  `ctl_icd_only` excludes every R_GLIDE row. `glide_dll_check` (`:483-496`) searches for its three
  marker literals and no row name.
- **V9 CONFIRMED, the range needs a qualifier.** `forcefxt1/README.md:9-36` agrees cell for cell with
  the raw round logs (`force_noaa_cfg5.log`, `force_cfg6_2x.log`, `force_cfg7_4x.log`; host
  192.168.1.124; DLL `e51a87e9` = 0.1.92). No AA: Quake II 174.3 -> 190.6 (+9.4 %), Quake II 1600x1200
  88.5 -> 104.5 (+18.1 %), Quake III 121.6 -> 134.8 (+10.9 %), Quake III 1600x1200 54.3 -> 70.9
  (+30.6 %). 2x: 89.8 -> 107.1, 124.6 -> 140.8, 61.7 -> 81.3. 4x: 51.5 -> 63.9, 76.9 -> 92.5,
  32.9 -> 44.3 (+34.7 %). PSNR: 35.4 dB (Quake II 1024x768), 34.3 dB (640x480), 32.0 dB (Quake III;
  part of that is timing, because its frame is not deterministic). However, the same table has two
  smaller gains that "+9.4 to +34.7 %" (and "+9 to +35 %" in sections 0, 5.1 and 7) leaves out. Force on
  top of real 16-bit without AA gains only +2.6 % (219.5 -> 225.1). Against Quake III's own S3TC request
  it gains only +1.2 % (134.8 vs 133.2). The help text should say "+3 to +35 %" or name the 32-bit
  cells. Each cell was timed once; the only repeat is the Quake II default, 174.3 / 174.2.
- **V10 CONFIRMED, two qualifiers.** `ghsr.c` at `4429ef61` (675 lines, fetched through the API;
  identical md5 to the researcher's scratch copy): lines 10-13, process environment only; lines 25-26
  (the report says 24-25), "FX_GLIDE_HSR_SLI=1 also run with SLI (more than one chip, no AA). Unset: an
  SLI session is left alone."; lines 482-483, the "SLI session - not culled" message; lines 562-573,
  `GR_AA_MULTI_SAMPLE` -> `tainted = 1; cull = record = 0`. The enforcement is in `ghsr.h:449-460`:
  `cull` requires `!h->tainted`, `pixelSample <= 1`, `!taa` and `sliCount <= 1 || allowSli`, so the
  culler is off under any multi-sample or temporal AA, not only after `grEnable`. Measured results
  (`reinventfx/README.md:117-158` and `hsr_noaa_cfg5.log`, 192.168.1.124): -3.7 % (Quake III, level 2),
  -4.5 % (Quake II), -7.2 % (Quake III, level 3), -14.5 % (TFE, level 2), -19.6 % (TFE, level 3), and
  break-even (54.3 -> 54.4) at Quake III 1600x1200. Qualifier 1: these numbers were measured with branch
  commit `be8c774` (DLL `f3ed938c`, `run_hsr_noaa.sh`), not with `4429ef6`, which is a later review fix
  (`GHSR_JIT` 0.25 -> 1.0). Qualifier 2: "-4 to -20 %" rounds -3.7..-19.6 % and leaves out the 0 %
  fill-bound cell.
- **V11 CONFIRMED.** DOOM-3 at `a9c49da5`: `RenderSystem_init.cpp:526-530`, "// check for minimum set",
  `if (!multitextureAvailable || !textureEnvCombineAvailable || !cubeMapAvailable || !envDot3Available)`
  -> `common->Error(...)`. `draw_arb.cpp:153-200` is inside `RB_ARB_DrawInteraction` (line 80), so it
  runs once per interaction: `if (glConfig.envDot3Available && glConfig.cubeMapAvailable)` draws the
  bump map DOT3 the normalisation cube map (`GL_DOT3_RGBA_ARB`) with `GLS_COLORMASK | GLS_DEPTHMASK` and
  `GLS_SRCBLEND_DST_ALPHA | GLS_DSTBLEND_ZERO`. The result is multiplied into destination alpha with
  colour writes masked.
- **V12 CONFIRMED, one precision.** `3dfxctl.c:3668-3697`: `case WM_TIMER: if (wp == TIMER_LIVE &&
  !g_busy && G.lane == CTL_LANE_VCR && GetForegroundWindow() == h)` -> `stack_live()`. That function
  (`:415`) is where the escapes are made (`esc_call(VCR_ESC_INFO / VCR_ESC_DD_STATS / VCR_ESC_2D_STATS
  ...)`). TIMER_LIVE fires every 2 s (`:3650`); the only other timer is the keep-or-revert countdown
  (`:2956`). Precision: the test is for the panel's MAIN window, so while one of the panel's own child
  dialogs is in front (the AA confirmation, for example) the live refresh also stops.

Outside the twelve, recorded so it is not lost (bears on C13 / R6): the GPL source itself declares
`r_useTwoSidedStencil` (`RenderSystem_init.cpp:69`, default "1", "do stencil shadows in one pass with
different ops on each side") and resolves `glActiveStencilFaceEXT` (`:449-451`). It reads the cvar only
in `GfxInfo_f` (`:1855`) and never calls the pointer. A case-insensitive grep of `neo/renderer` finds
`activestencilface` only in `glext.h`, `qgl.h:142` and `RenderSystem_init.cpp:277,451`. So finding the
same two strings in the retail 1.3 exe cannot tell the retail renderer from the GPL one. Only the
`r_useTwoSidedStencil 0/1` A/B that 5.4 proposes can settle that.

**Result: 12 checked: 12 CONFIRMED, 0 REFUTED, 0 UNVERIFIABLE.** Five of them carry precisions or
qualifiers (V4, V5, V9, V10, V12) and none of those changes a design decision. Corrections an
implementer should carry:

- Force's measured range for help text: +2.6 % (over real 16-bit, no AA) to +34.7 % (V9).
- The HSR numbers belong to `be8c774`, not `4429ef6` (V10).
- `ghsr.c:24-25` is lines 25-26 (V10).
