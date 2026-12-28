# Our Voodoo 2 Glide 2 in every applicable title on `.243` (2026-12-28)

Voodoo 2 lane, clean-room stack. The user asked on 2026-12-28: *"make sure the latest drivers you
tested on the voodoo 2 are installed on that computer for all applicable installed games"*. That
closes "Waiting on you" item 11 in `docs/remaining-work.md`.

**What is deployed.** Glide 2 **`cff8df2dc0681bf6608c34b6b32f42da`** (238,606 B). It is built from
fork `voodoo2-g3-iter` `e2706dd`. The host copy is
`~/.retro-fleet/v2-evidence/2026-12-23/deploy_20261223-010734/glide2x_v2.dll`, and its md5 was
checked before use. It is game-local, beside each exe that loads Glide, because the Win9x loader
searches the exe's folder first. SYSTEM's Glide (3dfx 3.02.02, `GLIDE2X.DLL` `33688d39`,
`GLIDE3X.DLL` `d3adeab7`) is untouched (`verify_final.txt`). The HKLM `Run` value `Voodoo2` calls
it at every logon.

**What is not deployed.**
- **Our Glide 3 (`39d495a5`)** goes nowhere. It measured -0.7 % against 3dfx's under 3dfxvgl in
  ab1220, so it is not better. Turok 2's `Video_3DFx.dll` and Need for Speed III's thrash driver
  (`nfs3.ini ThrashDriver=glide3x`) are Glide 3, and they stay on the kit.
- **MiniGL 1.48** (`4cfb7da7`) was already staged and is on the box as staged, so nothing changed
  there. It sits beside Quake II, both Quake II packs, Kingpin, GLQuake (`VOODOO\OPENGL32.DLL`)
  and Hexen II (`VOODOO\OPENGL32.DLL`). Half-Life keeps 1.45 (`d3d7c67f`, decision in the README),
  and SiN keeps its own `3dfxgl.dll` (`226edb25`).

## How the list was built

- **What is installed** was read from the box with DIRLIST only, two levels under `E:\GAMES` and
  `D:\GAMES`.
- **What loads Glide 2** was read from the staged library: a PE import scan of every exe and dll.
  Every one of these titles' glide2x imports is among our build's 528 exports, including the
  names the dynamic loaders `GetProcAddress`.
- **What can be started** was read from the desktop: a title counts only if it has a staged
  shortcut there.

| title | exe and Glide path | what loads Glide 2 | deployed | smoke on the staged launcher (fullscreen, 640x480) | fps on this build |
|---|---|---|---|---|---|
| Quake II | `E:\GAMES\Quake2Win9x\glide2x.dll` (since 12-23) | `3dfxgl.dll` MiniGL 1.48 | `cff8df2d` | trace + frames 250/600 in game (`Quake2Win9x/`), console quit | demo1, sound off: 30.2 / 30.0 (512x384), 30.1 / 30.3 (800x600); kit 30.0-30.5 (`../batch_20261225-130759_q2ns1225`) |
| Quake II - The Reckoning, Ground Zero | `E:\GAMES\Quake2Complete\glide2x.dll` | `3dfxgl.dll` MiniGL 1.48 | `cff8df2d` | The Reckoning: trace + frames in game, console quit. Ground Zero shares the exe and DLL | - |
| Quake (GLQuake, both packs, 640 and 800) | `E:\GAMES\Quake1\VOODOO\glide2x.dll` | `VOODOO\OPENGL32.DLL` MiniGL 1.48 | `cff8df2d` | `Q1V640.BAT`: trace + frames in demo1, console quit | demo1, `-nosound`, vsync off: 63.0-64.0, kit 63.8-64.6 (`../glq_nosound_1224/20261225-120205`) |
| Hexen II | `E:\GAMES\HexenII\VOODOO\glide2x.dll` | `VOODOO\OPENGL32.DLL` MiniGL 1.48 | `cff8df2d` | trace + main menu frames. Its console `quit` did not end it (no dialog), so it was killed and GLRESET9 said OK | - |
| Half-Life, TFC, DMC (one launcher pattern, one `hl.exe`) | `E:\GAMES\HalfLife1\glide2x.dll` | `3dfxgl.dll` MiniGL 1.45 | `cff8df2d` | try 2: trace + console frames ("hw build 1792"), console quit, no fault. Try 1 faulted at quit, see below | not faster than the kit (README decision 11) |
| SiN, Wages of SiN | `E:\GAMES\SiNGold\glide2x.dll` | `3dfxgl.dll` (SiN's) | `cff8df2d` | trace + HARDCORPS menu frames, console quit | - |
| Unreal Gold | `E:\GAMES\UnrealGold\System\glide2x.dll` + `GLIDE2X.KEP` | `System\GlideDrv.dll` | `cff8df2d` | trace + castle flyby frames, console exit. The DLL **survived the launcher** (below) | flyby cycle 2: sound off 17.49 / 17.30, sound on 13.39 / 13.47 (`../batch_20261225-122205_ue1p1224`) |
| Unreal Tournament 436 | `E:\GAMES\UnrealTournament436\System\glide2x.dll` | `System\GlideDrv.dll` | `cff8df2d` | trace + intro flyby frames, console exit | - |
| Carmageddon 2 | `E:\GAMES\Carmageddon2\glide2x.dll` + `GLIDE2X.KEP` | `CARMA2_HW.EXE` BRender `hardware_3dfx.bdd` | `cff8df2d` | trace + intro movie frames, through Glide. WM_CLOSE was ignored in the intro, so it was killed (no dialog) and GLRESET9 said OK. The DLL survived the launcher | - |
| Wing Commander Prophecy | `E:\GAMES\WCProphecy\PROPHECY\glide2x.dll` | `GL_00002.DLL` | `cff8df2d` | trace + title frames. It was killed in the intro (no window to close), and GLRESET9 said OK | - |
| Wing Commander Secret Ops | `E:\GAMES\WCProphecy\SECROPS\glide2x.dll` | `GL_00002.DLL` | `cff8df2d` | trace + callsign screen frames, killed as above | - |
| **Die by the Sword** | `E:\GAMES\DieByTheSword` | `rl3dfx.dll` | **excluded (removed)** | With ours: `grSstWinOpen ok` 640x480, then "WINDIE caused an invalid page fault in module DINPUT.DLL at 0167:7000f4b7" before any frame (`DieByTheSword_ours/`). With 3dfx's kit (ours removed): **the same fault at the same address** (`DieByTheSword_kit/`). So the title is broken on `.243` whatever the Glide, and our Glide never drew a frame there to be judged | - |
| **Star Wars Rogue Squadron 3D** | `E:\GAMES\RogueSquadron\ROGUE` | `Rogue Squadron.EXE` (`LoadLibrary`) | **excluded (removed)** | `glide2x.dll` was never loaded: no trace in 151 s or in 423 s, and no window. The kit run behaves the same in 241 s (`RogueSquadron_kit/`). So the title never reaches Glide on `.243` | - |
| Kingpin, POD Gold, Motorhead, NFS II SE, Starsiege | (would be beside each exe) | MiniGL / `WPOD3DFX.EXE` / `motor.exe` / `NFS2SEA.EXE` / `Starsiege.exe` | **excluded (removed)** | **No desktop shortcut on `.243`.** Each launcher mounts a disc image with DAEMON Tools, and `.243` has no mounter (`C:\PROGRA~1\D-TOOLS` is empty), so GAMESYNC suppresses their shortcuts. They cannot be started the staged way, so a deploy could not be smoked. Deploy them once a mounter is on the box | - |
| Turok 2, Need for Speed III | - | Glide 3 | not ours to deploy (Glide 3) | - | - |
| GTA (DOS), Wreckin Crew (DOS) | `D:\GAMES\GRANDQZ2`, `E:\GAMES\DOS-GTA\GTADOS`, `D:\GAMES\WRECK4N4` | DOS `GLIDE2X.OVL` | left alone (a real-DOS binary) | - | - |

Shogo, Thief Gold, Tomb Raider II/III, Dungeon Keeper Gold, Jedi Knight/MotS, Rainbow Six,
Incoming, Re-Volt and Midtown Madness hold no glide2x reference in any binary. Thief's ddglide is
Glide 3. They are not Glide 2 titles.

**How the smoke worked** (`smoke_all.py`; per-title `record.json`, `trace.log` and `s<nn>_<swap>.png`):
- `C:\V2S\R.BAT` sets `FX_V2_TRACE`, `FX_V2_SHOT` and `FX_V2_SHOT_SWAPS`, then `cd`s into the
  title and CALLs the staged launcher, the same `.bat` the desktop shortcut runs.
- Only our Glide reads those variables; 3dfx's kit has none of them. So **a trace file proves our
  `glide2x.dll` was the one loaded**, and a shot is the back buffer of a frame it rendered
  (pre-filter, pre-gamma).
- Closing followed the lane's runners: the console quit when the game had the focus, otherwise
  WM_CLOSE through WINKEY9X. A fault dialog was closed with its own Close button, never with
  PROCKILL. A game still up with no dialog was killed, and then GLRESET9 ran.
- These runs are not timings, because FX_V2_SHOT reads the whole framebuffer. The fps column
  quotes the 12-25 runner batches, which ran this same `cff8df2d`.
- The box's scratch folder `C:\V2S` is empty again.

## Half-Life: what the deploy carries

- **Pictures.** The known residual from `../iter1222/apply/APPLY.md` still applies. In Half-Life's
  worst shots, the glows and the right edge (x 608-639 of shots 419-421: 187-212 px) differ from
  3dfx's by more than 3dfx's own run-to-run spread (53 px). Given the same calls, our build and
  3dfx's draw the same frame, but the game's call stream varies from run to run, and why it varies
  is open.
- **Speed.** Our build is not faster there: 17.975 against the kit's 17.812 fps in the shot runs.
- **Why it is deployed anyway.** The user asked for every applicable title, so decision 11 is
  overridden for `.243` only.
- **The library rule is unchanged.** No live `glide2x.dll` goes into `HalfLife1` in the library.
- **The quit fault.** Smoke try 1 (`HalfLife1_try1/`) took the WON launcher window (class
  `#32770`, titled "Half-Life") for a dialog. It sent WM_CLOSE, and `hl.exe` then hit the known
  quit fault: "invalid page fault in module KERNEL32.DLL at 0167:bff9dfff". That fault is in the
  README, it came up in 26 of 60 runs on the kit as well, and its cause is not found. It was
  closed with its own Close button, and GLRESET9 said OK. Try 2 quit cleanly.

## The launcher change: GLIDE2X.KEP

Two staged launchers delete any game-local `GLIDE2X.DLL` at every start, because an older sync
left nGlide there: `UnrealGold\Play Unreal Gold - Voodoo.bat` and
`Carmageddon2\Play Carmageddon 2 - Voodoo.bat`.
- Their generator is `scripts/fleet/stage-win9x.py`. They now read
  `if not exist GLIDE2X.KEP if exist GLIDE2X.DLL del GLIDE2X.DLL` (with `System\` for Unreal).
- Only `tools/deploy_glide243.py` writes the marker, on the box. The library never ships one.
- So every box but `.243` behaves exactly as before. GLIDE3X/GLIDE.DLL and the splash plugins are
  still deleted.
- Both launchers were republished through libwrite (md5 read back through `/mnt`), with no
  `_deploy_generation.txt` bump. They were put on `.243` with the library's bytes (Unreal Gold
  `89dae7a8`, Carmageddon 2 `d7b1e4ab`; the old ones were `1bf2c38b` and `833cb0dc`).
- **Proven on the box.** Both titles started through the new launcher with our DLL in place, and
  they wrote our trace. The DLL is still there afterwards.
- Tests are in `tests/python/test_win9x_voodoo.py`: a COMMAND.COM model run both ways (marker kept,
  no marker removed), the marker guards only glide2x, and no generator ships a `.KEP`.

## Rollback (per title)

    python3 voodoo-cleanroom/voodoo2/tools/deploy_glide243.py --title <Title> --remove --expect-now cff8df2d

`<Title>` is one of the names `tools/deploy_glide243.py --list` prints. The command deletes the
DLL, and the marker where there is one, and then lists the folder to prove both are gone. Nothing
was replaced: every target except Quake II's was absent before (`deploy_log.txt`). Quake II's
rollback to `f469ceea` is in the README. Copies of the removed DLLs are in
`~/.retro-fleet/v2-evidence/2026-12-28/deploy_all/`. None of these DLLs are in the library, so a
purge of a title or a re-image removes them; put them back with the same tool.

## Box state at the end

Read at about 16:15 host time:
- agent 1.106.2, uptime about 4 days, no reboot;
- no game running, no dialog, focus on the shell (`boxbusy.py` IDLE);
- GAMESYNC idle (`state=done`, `failed_files` 0);
- the deployhold taken at the start has been released;
- `verify_final.txt` reads back every target.

`pre_152303.json` is box243.py's pre-check. Its only STOP was "boot UNPROVEN", which is a rule for
timed batches, not for a deploy.
