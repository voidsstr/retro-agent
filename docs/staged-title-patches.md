# Staged titles: patch level and stability register

**User directive, 2026-09-30:** every staged title must be patched to the
highest level available, so LAN and online play work and the game is stable -
and **the agent needs to install patches for the staged games**. A box must
never be left on an older build than the library carries, and the library must
never carry an older build than exists.

## How a patch reaches a box today

1. Install the patch **in the build VM** (CLAUDE.md "INSTALL IN THE BUILD VM"),
   never on a fleet box.
2. Capture the patched tree into the staged library (`Games-Library/<Title>`),
   verified file by file.
3. Bump `Games-Library/_deploy_generation.txt`. `retro-autodeploy` then runs
   `GAMESYNC RESET` + `START` on every box as it comes online, and GAMESYNC
   copies the changed files (size + write-time resume test).

So a patch staged in the library *does* reach every box - but only because
someone staged it and bumped the generation.

## What the agent still needs to do (open requirement)

- **Know each box's installed build per title** and report it - e.g. read
  `System\Build.ini` (UE2), the exe's version resource, or a per-title marker
  the stager writes - in `GAMESYNC STATUS` / `GAMERES VERIFY`-style JSON.
- **Flag drift**: a box whose installed build is older than the library's
  (a title synced before the patch landed, a sync that failed part-way) must
  say so loudly, and a sync must bring it up to the library build.
- **Flag a library that is behind**: this register is the record of the
  highest known build per title; a title below it is a finding, not a pass.

None of that is implemented yet. Until it is, the register below is checked by
hand when a title is staged or patched.

## Register

| title | staged build | highest known | notes |
|---|---|---|---|
| UT2004 | **3369** (`Build.ini` `UT2004_Build_[2005-11-23_16.22]`, `Version: 3369 (128.29)`) | 3369 official final; OldUnreal's community **3374** is a release candidate (seen on internet servers as `v3374-RC1`) and is **not** staged - not on the share, and the fleet server runs 3369.3 | joins the fleet server and OpenSpy-listed internet servers |
| MaxPayne | **1.05**, no-CD exe (md5 `4dcc3274...`, entry point in `.text`; retail was SafeDisc 2.51.020) + UCyborg's Startup Hang Patch 1.01 (`e2mfc.dll`, `e2driver\e2_d3d8_driver_mfc.dll`) | 1.05 official final | Changed 2026-12-19: no disc mount any more (disc image moved to `_patches/MaxPayne-disc`). Not retail: `MaxPayne.exe` and the two e2 DLLs. Vista+ starts through the startup dialog (`-nodialog` hangs before any window on Win7 + GTX 1650). `README-FLEET.txt` in the tree |
| MaxPayne2 | **1.01** (retail install + official updater in the XP build VM), SecuROM-stripped exe (md5 `bbb9f279...`) + UCyborg's Startup Hang Patch 1.01 | 1.01 official final | Staged 2026-12-19, no disc. Not retail: `MaxPayne2.exe` and the two e2 DLLs. Single player only. Verified fullscreen on XP `.110` (1280x960) and Win7 `.186` (1920x1080) |
| UnrealTournament3 | **2.1** Black Edition (Inbox `Unreal.Tournament.3.Black.Edition-PROPHET`, installed in the XP build VM), PROPHET's `UT3.exe` (entry point in `.text`; retail exe kept off the share at `~/.retro-fleet/staging/ut3/`) + app-local VC++ 2005 SP1 CRT 8.0.50727.762 and d3dx9_35/d3dx10_35/d3dcompiler_35/xinput1_3 in `Binaries` | 2.1 official final | Staged 2026-12-19. Not retail: `UT3.exe`. CD key `fleet-gamekey-ut3` (from the release's nfo) is encrypted per box at launch by `FLEETUT3.EXE` (`provisioning/ut3key/`). GameSpy is gone: every start shows LOGIN, click PLAY OFFLINE. Win7 asks once to allow UT3 through Windows Firewall. Verified fullscreen and in a match on Win7 `.186` (1920x1080) and XP `.123` (1280x960). LAN two-box not yet proven |
| HalfLife2 | **2025-02-11 Steam build** (20th Anniversary: HL2 + Episode One + Episode Two in `hl2_complete`, Lost Coast), KaOs repack with Goldberg's Steam emulator; `hl2.exe` started directly, Language Packs and the repack's uninstaller left out | current Steam build | Staged 2026-12-19, `min_os win7`. Not retail: the Steam emulator DLLs. `xinput1_4.dll` = a copy of `bin\xinput1_3.dll` for Win7. Saves go to `path\relative\to\dll\` (Goldberg `local_save_path`). Verified fullscreen 1920x1080 on Win7 `.186` (HL2 menu frame via in-engine `jpeg`; Lost Coast window 1920x1080) |
| Crysis | **1.1.1.5767** (the menu's build; Inbox `crys.iso` already carries 1.1), administrative MSI install in the XP build VM; Razor 1911's SecuROM-free `Bin32\Crysis.exe` (entry point in its own `.text`, extra `.1911` section); `Bin64` and the retail SecuROM exes kept OFF the share (`~/.retro-fleet/staging/crysis/notlib`); VC++ 2005 SP1 CRT 8.0.50727.762 + d3dx9_34/d3dx10_34/xinput1_3 app-local in `Bin32` | 1.21 official (not on the share; would need a matching exe) | Staged 2026-12-19. Not retail: `Bin32\Crysis.exe`. No key: the admin install never asks for one and the exe never checks. Launcher passes `+r_Fullscreen 1 +r_Width %FR_W% +r_Height %FR_H%` (read back in the console). Verified fullscreen on XP `.123` (Athlon 64 4000+, HD 3850): menu, then `island` in-engine at 1280x960, DX9 MedSpec ~30 fps. **The Flash menu ignores synthetic clicks and Enter** (it tracks the pointer), so automation reaches a level only with `-devmode +map island`; a real mouse is fine. Single player only |
| EnemyTerritory | **2.60b** (GOG build, Inbox `Wolfenstein.Enemy.Territory-GOG.rar`, unpacked with innoextract - the GOG installer only copies files); `et.exe`/`etded.exe` are GOG's 2021 rebuilds (`ET 2.60b win-x86 Jul 20 2021`, protocol 84) whose PE header said SubsystemVersion **6.0**, which XP refuses to load. Every import was checked against XP SP3's own DLL exports and resolves, so the staged exes carry only a header change: subsystem/OS version **5.1** and a recomputed checksum (originals kept off-share in `~/.retro-fleet/staging/et/notlib`) | 2.60b final (ET was released free; 2.60b is the last official patch) | Staged 2026-12-20. Not retail-identical: the two exe headers. Freeware, no key; PunkBuster off on every launcher. Fullscreen via `r_mode -1` + FLEETRES (`etmain\fleetres.cfg`, exec'd by `etmain\autoexec.cfg`); `profiles\defaultprofile.dat` = `Player` skips the first-run profile screen; the player name is `%COMPUTERNAME%`. **LAN proven 2026-12-20, three boxes in one game**: `.240` (XP, 1920x1080) hosted Oasis from `Host Enemy Territory - LAN.bat`, `.110` (XP, 1280x960) and `.186` (Win7, 1920x1080) joined from `Join Enemy Territory - LAN.bat <ip>`; the server's getstatus listed all three. Win7 asks once to allow `et.exe` through Windows Firewall (Allow access, never Cancel). Proof in `~/.retro-fleet/staging/et/proof/` |
| RogueSpear | **Rogue Spear 2.05 + Urban Operations 2.50 + Covert Ops Essentials 2.52** (Inbox `Rogue Spear Collection`, the user's retail discs, each installed Full in the XP build VM); three exes, `RogueSpear.exe`, `UrbanOperations.exe`, `CovertOperations.exe`, none carries a SafeDisc marker; `InstallType=Full` keeps the disc out | Black Thorn (also in the Inbox) is a separate standalone game, not staged | Staged 2026-12-20, retail binaries. The ~37 asset-path values are absolute, so they are written at every launch by `RSPATH.INF` (advpack, `%01%` = the title folder); `install.reg` carries only the version/InstallType values. Capture: the first xcopy out of the VM silently dropped 853 of 15,898 files, caught by md5tree, re-copied with `/D`, then every md5 matched. Verified 2026-12-20: Rogue Spear and Urban Operations reach their menus fullscreen (640x480, the engine default) on XP `.110` and Win7 `.186`, no disc prompt (proof `~/.retro-fleet/staging/roguespear/proof/`). The Urban Operations shortcut shows the Covert Ops Essentials menu art (v2.50 build, CO installed over UO), as the retail install does. On Win7 the FIRST start once sat at one thread behind `gameux.dll,GameUXShim` (Games Explorer); a clean relaunch ran. **LAN not proven: the menus ignore the agent's synthetic clicks and keys** (DirectInput), and the exe has no host/connect switch (only `-client`, a lobby hand-off), so a two-box game needs a person at each keyboard once. **Black Thorn added 2026-12-21** as a fourth shortcut: installed from the user's disc in the XP build VM over the same folder (it lives in `mods\BLACK THORN` plus `BlackThorn.exe`, and changed only `license.txt` and `data\text\r6_color_table.txt`), patched to 2.61 with the disc's `BlackThorn261_US.exe` (registry `VersionBT=3.0`); no SafeDisc. Its installer also rewrote `Language` to 5 and `InstallType` to Typical; the library keeps 0 and Full (5 names a language folder that does not exist and breaks Urban Operations' text). Verified from the STAGED tree in the Win7 build VM: Black Thorn 2.61 menu fullscreen, no disc. The menu shows the raw key `MMW_CUSTOM_MIS` for Custom Mission at Language 0 (cosmetic, cause not found) |
| DOS-Keen4 | **Apogee v1.4** (27 Feb 1992; KEEN4E.EXE 105,108 B, EGAGRAPH.CK4 520,581 B, CONFIG.CK4 557 B with version word 0x0004) | 1.4 is the last SHAREWARE release; the retail Goodbye Galaxy episodes 4-6 are a different product and are not on the share | Raised from v1.0 on 2026-12-20 after artifacts in the levels on `.243` (Cirrus GD5436). The launcher runs `KEEN4E.EXE /NOPAN` - the switch that stops Keen panning the EGA registers, which exists only from v1.2, so v1.0 could not be told to stop. v1.4 also fixes the v1.0 save bug that loses the gems Keen is carrying, and adds Configure > Options > Fix jerky motion (`/JERK`) if the whole-screen redraw stutters. Source zip: `Files/Games/DOS/DOS Games Collection/1-C/Commander Keen 4 (1991)(Apogee Software Ltd).zip` (the one WITHOUT 'Secret Of The Oracle' in its name is the v1.4 one). Whether the artifacts are gone on `.243` is the player's own look |
| UT2003 | **2225** (`UT2003_Build_[2003-04-07_17.42]`) | 2225 official final | no CD check after the patch |
| CallOfDuty1 (+ United Offensive) - **NOT STAGED, blocked** | Only source: `Files/Games/Windows XP/Call of Duty/CallOfDuty1_UnitedOffensive.iso`, a 2015 MSI repack (`Data.cab`..`Data3.cab`), not retail media | not established | Checked 2026-12-15. `codsp.exe` carries SafeDisc **3.10.020** residue and `CoDUOSP.exe` carries `stxt774`/`stxt371` plus a `.money` section, but every exe's entry point is in `.text`: the wrapper was stripped, so this is a cracked copy. The user owns original CD keys and allowed staging it on 2026-12-15. `CoDMP.exe`/`CoDUOMP.exe` show no SafeDisc. No CoD CD key in the vault yet. Extracted cabs: `~/.retro-fleet/stage-work/cod/cod1-cab` |
| CallOfDuty2 - **NOT STAGED, blocked** | Retail DVD image `Files/Games/Windows XP/Call of Duty 2/CallOfDuty2.iso` (3.79 GB, 2005-10-07, v1.0). The second copy, `Call of Duty 2 (DVD).iso`, is **truncated**: 946,798,592 bytes of a declared 1,850,848 sectors, and neither 7-Zip nor xorriso can read its tree | 1.3 (2006-05-04, official), not on the share | Checked 2026-12-15. `COD2SP_s.exe` is **SafeDisc 4.60.000, live** (entry point in `stxt371`). A `.iso` cannot carry the protection, and the 1.3 patch is not reported to remove it. `CoD2MP_s.exe` has **no SafeDisc** (entry point in `.text`), so multiplayer can be staged from retail media alone. It still needs a CD key (none vaulted) |
| HalfLife2 (+ Counter-Strike: Source) - **NOT STAGED, blocked** | 2004-11-16 non-Steam rip, `Files/Games/Windows XP/Half-Life 2.ISO` (7-Zip stops at 2,158 files on "Incorrect big-endian headers"; `xorriso -osirrox on` extracts all 40,195). Uploaded to `Games-Library/_incoming/HalfLife2` (agents skip `_` dirs) | Valve's later updates ship only through Steam | Tested on `.240` 2026-10-04. Without `-steam`: "Unable to load filesystem_stdio.dll" - LoadLibrary error **127**, the stray 2004-10-07 `FileSystem_Stdio.dll` imports `g_ScopeTraceStack*`/`g_DLLChainRoot` that the 2004-11-02 `tier0.dll` lacks. With `-steam -steamlocal` (both in `launcher.dll`): **CS:Source works** (de_dust fullscreen 1920x1080) and **HL2 reaches its main menu fullscreen 1920x1080, then every level load dies "Connection to Steam servers lost. Could not acquire necessary game files"** - also with `-insecure +sv_lan 1` and `-nopreload`. The rip's emulator `bin\Steamy.dll` loads an `emporio.dll` that is in neither the ISO nor anywhere on the share (case-insensitive). Needs a different HL2 source. The launcher recipe was never landed: it is archived as `docs/unlanded-work/2026-12-02/hl2-stage/` (a `stage-fleetres.py` patch whose generated launchers still lack `-steam -steamlocal`, and which makes `stage-fleetres.py --check` fail while the title is only in `_incoming`). Screenshots and console log of the `.240` test: `.claude/evidence-hl2/` |
| Quake2Win9x, Quake2Complete (MiniGL) | **3.20**; `3dfxgl.dll` is **Kingpin's 3dfx MiniGL 1.48** (md5 `4cfb7da7`, 141,824 B), not Quake II's own (`332ee07b`) | 3.20 official final; 1.48 is the last 3dfx MiniGL in the library | Since 2026-12-21, from `Games-Library/Kingpin` by `scripts/fleet/stage-win9x.py` (`Q2_MINIGL`). Only the Win9x Voodoo launchers load it (glide + max_os win9x). +1.2 % on `.243` with sound, +4.3 % without; frames match Quake II's own. Quake II's own file stays on the share in `Files/Games/Windows XP/Quake II v3.20/` (`voodoo-cleanroom/voodoo2/README.md`). |

### UT2003 / UT2004 stability settings (2026-09-30)

Reported on `.123` (Athlon 64 4000+, Radeon HD 3850): both games stutter about
every 30 s and input hesitates. Measured there: nothing else on the box takes
CPU (`typeperf`, 150 s of a bot match - UT2004 held 87-100 %); both games were
already on their final patch. The staged inis carried settings known to cause
exactly this, now changed in the library (and warned on by
`validate-staged-library.py`, check `ue2-config`):

| setting | was | now | why |
|---|---|---|---|
| `[WinDrv.WindowsClient] UseSpeechRecognition` (UT2004) | True | False | Windows speech recognition on the mic all game |
| `[ALAudio.ALAudioSubsystem] UseVoIP` (UT2004) | True | False | voice-chat capture open; the fleet has no mics |
| `ReduceMouseLag` (render devices) | True | False | CPU waits on the GPU every frame |
| `[Engine.GameEngine] CacheSizeMegs` | 32 | 128 | cache thrash on large maps |
| UT2004 `MasterServerList` | `...,Group=N)` | no `Group` | 3369 logs `Unknown member Group` 12x per start |
| UT2003 `MasterServerAddress[0/1]` | `ut2003master1/2.epicgames.com` (dead) | `utmaster.openspy.net` | browser said `Connection Failed - Retrying`; now `Welcome to OpenSpy!`, `Ready` |

Whether the stutter is gone needs a person playing on `.123` - the agent
cannot measure frame pacing, and the counters showed no competing process.
