#!/usr/bin/env python3
r"""Stage Serious Sam - The First and Second Encounter - as disc-mount titles.

    python3 scripts/fleet/stage-serioussam.py <library>          # apply
    python3 scripts/fleet/stage-serioussam.py <library> --check  # verify only

THE FINDING THIS TITLE EXISTS TO ENCODE
---------------------------------------
Both Encounters were staged once before, hit a modal "Please insert the game
CD", and were WITHDRAWN as disc-locked and unfixable. The withdrawal was right
about the symptom and wrong about the cause, and the difference is the whole
title.

``SeriousSam.exe`` carries **no copy protection at all** - no ``stxt774``, no
``stxt371``, no ``BoG_`` marker, no ``secdrv``. It is not SafeDisc. The check is
forty bytes of ordinary code at ``0x420950`` in the retail TFE binary:

    for ch in 'C'..'Z':
        if GetDriveTypeA("<ch>:\\") == DRIVE_CDROM:        # 5
            _fnmCDPath[0] = ch                             # patch the letter
            f = fopen(_fnmCDPath + "Bin\\SeriousSam.exe", "rb")
            if f: fclose(f); return TRUE
    return FALSE

``_fnmCDPath`` starts out as the literal ``"C:\Install\"``, so the predicate is
exactly: **some drive reporting DRIVE_CDROM holds ``Install\Bin\SeriousSam.exe``.**
The identical loop is in the retail TSE binary (two ``GetDriveTypeA`` xrefs at
``0x423358`` / ``0x427f2e``).

Two consequences, and BOTH were needed to get this title back:

1. **A CD-ROM-typed drive is necessary and NOT sufficient.** Six of the seven
   live boxes already had DRIVE_CDROM volumes - and every one of them held some
   other game's disc (SYSTEMSHOCK2, SHOGO, RF_2, STARCRAFT) or nothing at all.
   That is why the first attempt failed on hardware while the static evidence
   said a mounter would be enough. Measured on .240: a mounted SHOGO disc,
   ``F:\Install\Bin\SeriousSam.exe`` absent, modal raised.

2. **It needs no SafeDisc emulation whatsoever**, which is what separates it
   from Generals and BF1942. DAEMON Tools 3.47 - the fleet's only mounter, and
   provably unable to satisfy SafeDisc 2.80 - satisfies this completely.

DO NOT APPLY THE OFFICIAL TSE 1.07 PATCH
----------------------------------------
``serious-sam-tse-1.07.exe`` on the share replaces the 442,434-byte retail
``SeriousSam.exe`` with a 1,777,634-byte one carrying ``stxt774``, ``stxt371``
and the ``BoG_ *90.0&!!  Yy>`` marker, and ships ``secdrv.sys`` + ``drvmgt.dll``
beside it. **The patch ADDS SafeDisc 2 where retail had none**, and it drops
``GetDriveTypeA`` entirely - so it would convert a title this fleet can run into
one it demonstrably cannot. This is the exact inverse of the Doom 3 case, where
the official 1.3 patch REMOVED the wrapper: "apply the latest official patch" is
not a rule, it is a thing to measure each time.

The TFE 1.05 patch is clean (442,368 bytes, ``GetDriveTypeA`` and "Please insert
the game CD" both still present, no SafeDisc markers) and is safe to apply.
Neither is applied here: both boxes in a LAN pair only have to agree with each
other, and retail-vs-retail agrees.

WHY THE MOUNT MACHINERY IS A SEPARATE ``MOUNTDISC.BAT``
------------------------------------------------------
It is System Shock 2's "fleet template v2" mount logic, unchanged in behaviour -
same probe order, same one-call-per-flavour Daemon Tools rule, same loud
``mount-error.txt``. It lives in one file per title instead of being pasted into
three launchers, for the reason ``FLEETRES.BAT`` gives for itself: six copies of
a 200-line block is six chances to fix a bug five times. It is CALLed, so unlike
the System Shock 2 launcher it must never ``exit`` (that would kill the caller's
console) and it must not ``setlocal`` away the variables the caller needs - its
own variables are all ``MD_``-prefixed instead.

WHY ``Host`` DOES NOT REQUIRE THE DISC
--------------------------------------
``DedicatedServer.exe`` has no ``GetDriveTypeA`` import, no "+cdpath" and no
"Please insert the game CD" string: **the dedicated server has no CD check.**
So the disc requirement is declared PER SHORTCUT and the Host shortcut is
exempt, which is what lets .123 - the one box on the fleet with no optical
drive and no mounter at all - still serve a game to the others. A title-level
``requires_capabilities`` would have suppressed all three shortcuts and left
.123 with no icon, which is precisely how Descent 2 lost both of its.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libwrite  # noqa: E402  (one verified file per write - see libwrite.py)

# --------------------------------------------------------------------------
# Per-title facts. Everything that differs between the two Encounters is here;
# the templates below are shared.
# --------------------------------------------------------------------------
TITLES = {
    'SeriousSamFirstEncounter': dict(
        pretty='Serious Sam - The First Encounter',
        short='Serious Sam TFE',
        iso='SeriousSamTFE.iso',
        # The label vol SHOWS for the ISO - its Joliet label when it has one,
        # else its PVD's (validate-staged-library.py iso_volume_label). Here the
        # two agree, which is luck, not a rule: Max Payne's do not. Documentation
        # only - the launchers' VOLID comes from provisioning/discmount/specs/.
        volid='SERIOUS_SAM_RC2',
        # A marker must exist ONLY on this disc. Install\Bin\SeriousSam.exe -
        # the file the CD CHECK opens - is on BOTH discs and is therefore
        # exactly the wrong choice here: it would let the Second Encounter's
        # disc satisfy the First's launcher and be reported as a success.
        marker=r'Install\1_00.gro',
        gro='1_00.gro',
        play='Play Serious Sam - The First Encounter.bat',
        host='Host Serious Sam TFE - LAN.bat',
        join='Join Serious Sam TFE - LAN.bat',
        year=2001,
        disk_mb=900,
    ),
    'SeriousSamSecondEncounter': dict(
        pretty='Serious Sam - The Second Encounter',
        short='Serious Sam TSE',
        iso='SeriousSamTSE.iso',
        volid='SamSE',
        marker=r'Install\SE1_00.gro',
        gro='SE1_00.gro',
        play='Play Serious Sam - The Second Encounter.bat',
        host='Host Serious Sam TSE - LAN.bat',
        join='Join Serious Sam TSE - LAN.bat',
        year=2001,
        disk_mb=1050,
        extra_note='''THE TITLE SCREEN SAYS "THE FIRST ENCOUNTER". THE TREE IS CORRECT.
    This release's SE1_00.gro ships The FIRST Encounter's menu-logo textures
    BYTE FOR BYTE - Textures/Logo/sam_menulogo256a.tex and 256b.tex are md5
    a703371889b7... and 1571785bea78... in both games' archives - so the main
    menu reads "SERIOUS SAM - THE FIRST ENCOUNTER - v1.05" while running the
    Second Encounter. It is a Croteam packaging quirk, not a staging error.

    What settles it, and what to check if you ever doubt this again:
      * the campaign. SINGLE PLAYER loads a SNOWY ALPINE VILLAGE
        (Levels/LevelsMP/1_0_InTheLastEpisode) - The First Encounter is
        entirely Egyptian, and its levels are 01_Hatshepsut .. 10_Metropolis.
      * SE1_00_Levels.gro carries Palenque, Teotihuacan, Ziggurrat,
        Persepolis, TowerOfBabylon, GothicCastle, LandOfDamned - all TSE.
      * the tree's only .gro files are SE1_00*.gro, and the running exe is
        this tree's own Bin\\SeriousSam.exe (checked with wmic
        ExecutablePath, because a leftover process from the other Encounter
        would look exactly like this).
    Do NOT "fix" the menu art. It is what the disc ships.'''),
}

ICON = 'SeriousSamLogo.ico'

#: Files the CD's Install\ directory contains that MUST NOT be staged, because
#: they are PER-BOX STATE the engine rewrites on exit.
#:
#: `Scripts\PersistentSymbols.ini` is where Serious Engine saves its persistent
#: cvars when it quits - the resolution, the renderer it detected, and
#: `sam_bFirstStarted`. Staged, it is copied back over every box's own copy on
#: the next GAMESYNC (the engine's write changes size AND mtime, so the resume
#: test always fires), which:
#:   * resets sam_bFirstStarted, so the modal "SeriousSam is starting for the
#:     first time" returns after EVERY sync - on a headless box that is a
#:     dialog with nobody to click it; and
#:   * would carry one machine's detected renderer onto all eight.
#:
#: This is the same rule Doom 3 already carries for DoomConfig.cfg and
#: config.spec, and the engine recreates the file by itself - its own shipped
#: contents are the single line "// initially, this file is empty".
#:
#: GAMESYNC never DELETES, so a box that already took a copy keeps it. That is
#: correct: the copy on the box is the live one.
PER_BOX_STATE = (
    os.path.join('Scripts', 'PersistentSymbols.ini'),
)

# The share path a box falls back to when GAMESYNC could not fit _disc\ on it.
# Z: is the fleet's mapping convention and NOT a guarantee, so the launcher
# reports the fallback rather than relying on it silently.
SHARE_ISO = r'Z:\Files\Games-Library\%s\_disc\%s'


#: The three launchers are NO LONGER GENERATED HERE. They come from the fleet's
#: one canonical mount launcher - provisioning/discmount/mount-launcher-template.bat
#: plus provisioning/discmount/specs/SeriousSam*-{Play,Host,Join}.json - the same
#: generator ten other disc titles use:
#:
#:     python3 scripts/fleet/make-mount-launcher.py \
#:         --spec provisioning/discmount/specs/SeriousSamFirstEncounter-Play.json \
#:         --out  "<library>/SeriousSamFirstEncounter/Play Serious Sam - The First Encounter.bat"
#:
#: This script owned a MOUNTDISC.BAT that was the same logic factored into one
#: CALLable file per title, and a locked-DAEMON-Tools-unit fix had to be applied
#: to BOTH - which is exactly the drift a second copy guarantees. It is gone.
#:
#: What stays here is what the generator has no opinion about: launch.txt, the
#: icon, requires.json, NOTES.txt, and removing per-box state from the tree.
_REMOVED_PLAY_TEMPLATE = r'''@echo off
rem %(pretty)s - fleet launcher (single player / co-op client).
rem
rem The exe lives in Bin\ but the engine resolves everything else relative to
rem the CURRENT DIRECTORY, so this .bat cd's to the tree root first. A shortcut
rem straight to Bin\SeriousSam.exe with the wrong "start in" finds no .gro
rem files and dies on a black screen.
rem
rem The disc mount has to happen BEFORE the game starts: SeriousSam.exe runs
rem its CD check in WinMain, before it opens a window, and answers a failure
rem with a modal that nothing on a headless box will ever dismiss.
call "%%~dp0MOUNTDISC.BAT"

cd /d "%%~dp0"

start "" "Bin\SeriousSam.exe"

rem Close this console. A .bat that ends at "start" leaves its window open for
rem the life of the game; a dozen launches leaves a dozen of them stacked on
rem the desktop, and a screenshot then cannot tell "fullscreen game GDI cannot
rem capture" from "the game never started".
exit
'''

HOST = r'''@echo off
rem %(pretty)s - HOST a LAN game.   [fleet LAN pattern]
rem
rem Serious Engine 1 cannot be told to open a listen server from the command
rem line - SeriousSam.exe accepts only +level/+game/+cdpath/+password/+connect/
rem +script/+goto (read out of the binary, not guessed). So the host runs the
rem DEDICATED SERVER that ships with the game and then joins its own server on
rem the loopback, which puts a player at this end too - a two-box proof needs a
rem game on BOTH screens, not a console window on one of them.
rem
rem "DefaultCoop" is Croteam's own config, staged unmodified at
rem Scripts\Dedicated\DefaultCoop\init.ini: co-op, 8 players, infinite credits,
rem UDP 25600, waits for the first player.
rem
rem *** THE SERVER HALF NEEDS NO DISC. *** DedicatedServer.exe has no
rem GetDriveTypeA import, no +cdpath and no "Please insert the game CD" string -
rem the CD check is in SeriousSam.exe only. That is why this shortcut carries no
rem disc_mount requirement and still appears on .123, the one box with no
rem optical drive and no mounter: it can serve a game it cannot itself play.
rem The mount below is therefore best-effort, and the local client is started
rem only if it actually produced a disc.
echo.
echo  Other players need THIS machine's address:
ipconfig | findstr /i "IPv4 Address"
echo.
echo  On every other machine: put that address on the first line of
echo  C:\Games\lanhost.txt and run "Join %(short)s - LAN.bat".
echo.
call "%%~dp0MOUNTDISC.BAT"

cd /d "%%~dp0"

start "%(pretty)s dedicated server" "Bin\DedicatedServer.exe" DefaultCoop
rem Give the server time to load the level and open UDP 25600 before the local
rem client tries to connect. Serious Sam's client does NOT retry - it reports
rem "server not responding" and drops to the menu, which reads exactly like a
rem server that never started.
ping -n 16 127.0.0.1 >nul

if not defined DISCDRV (
    echo.
    echo  ============================================================
    echo   The dedicated server is UP and other machines can join it.
    echo   This machine has no %(pretty)s disc mounted, so the game
    echo   itself cannot start here - see mount-error.txt. That is
    echo   expected on a box with no disc mounter.
    echo  ============================================================
    ping -n 11 127.0.0.1 >nul
    exit
)
start "" "Bin\SeriousSam.exe" +connect 127.0.0.1

exit
'''

JOIN = r'''@echo off
rem %(pretty)s - JOIN a LAN game.   [fleet LAN pattern]
rem
rem WHERE THE HOST ADDRESS COMES FROM - first one that exists wins:
rem   1. the first argument to this .bat
rem   2. lanhost.txt beside this file        (per-title override)
rem   3. C:\Games\lanhost.txt                (fleet-wide; one line, the host IP)
rem   4. only then, ask at the console
rem
rem The file forms are not a convenience, they are the point. A fleet box is
rem normally driven by an agent with nobody at the keyboard, and a bare "set /p"
rem prompt HANGS THE LAUNCHER FOREVER - which looks exactly like a game that
rem failed to start and gets diagnosed as a broken staged tree.
rem
rem The game ALSO has "search local network for servers" in its own menu; this
rem shortcut exists because a broadcast that does not arrive is
rem indistinguishable from a server that never started.
set "HOSTIP=%%~1"
if not defined HOSTIP if exist "%%~dp0lanhost.txt" for /f "usebackq eol=; tokens=1 delims= " %%%%A in ("%%~dp0lanhost.txt") do if not defined HOSTIP set "HOSTIP=%%%%A"
if not defined HOSTIP if exist "C:\Games\lanhost.txt" for /f "usebackq eol=; tokens=1 delims= " %%%%A in ("C:\Games\lanhost.txt") do if not defined HOSTIP set "HOSTIP=%%%%A"
if not defined HOSTIP set /p "HOSTIP=IP address of the machine hosting the game: "
if not defined HOSTIP (
    echo.
    echo  No host address given - nothing to join.
    echo  Put the host machine's IP on the first line of C:\Games\lanhost.txt
    echo  and run this shortcut again.
    ping -n 6 127.0.0.1 >nul
    exit
)
echo  Connecting to %%HOSTIP%% ...
call "%%~dp0MOUNTDISC.BAT"

cd /d "%%~dp0"

start "" "Bin\SeriousSam.exe" +connect %%HOSTIP%%
exit
'''

NOTES = r'''%(pretty)s - staged tree notes
%(rule)s

WHAT THIS TITLE NEEDS THAT MOST DO NOT
    A mounted copy of its own disc image. _disc\%(iso)s is that image, and
    every one of this title's launchers mounts it before starting anything.
    Those launchers are GENERATED - they are the fleet's one canonical mount
    launcher (provisioning/discmount/mount-launcher-template.bat) plus this
    title's spec (provisioning/discmount/specs/%(dir)s-{Play,Host,Join}.json)
    in the retro-agent repo. Do not hand-edit one; fix the spec and regenerate,
    or the next disc title you touch will disagree with this one. The image is the retail disc,
    converted from the share's MODE2/2352 .bin at sector offset 24 (not 16 -
    a Mode 2 Form 1 sector carries an 8-byte subheader before the payload, and
    reading it at 16 produces a full-size ISO with no filesystem at all).

WHY - the exact predicate, read out of the binary
    SeriousSam.exe walks drive letters C to Z. For each drive whose
    GetDriveTypeA is DRIVE_CDROM it opens "<drive>:\Install\Bin\SeriousSam.exe"
    and passes if that succeeds. There is NO copy protection - no stxt774,
    no stxt371, no BoG_ marker, no secdrv. It is not SafeDisc, and it needs no
    SafeDisc emulation, which is why DAEMON Tools 3.47 satisfies it completely
    where it cannot satisfy Generals or BF1942.

    A CD-ROM-typed drive is NECESSARY BUT NOT SUFFICIENT. An empty drive, or
    one holding another game's disc, fails the check. That is why this title
    was once withdrawn as "disc-locked and unfixable": the boxes it was tested
    on did have optical drives, holding other games' discs.

DO NOT APPLY THE OFFICIAL TSE 1.07 PATCH
    It replaces the retail SeriousSam.exe with a SafeDisc 2 wrapped one and
    ships secdrv.sys beside it - it ADDS the protection retail never had, and
    would make the title unrunnable on this fleet. The TFE 1.05 patch is clean.
    Neither is applied: a LAN pair only has to agree with itself.

%(extra)s
WHAT IS NOT STAGED, and why
    Bin\SeriousEditor.exe, Bin\SeriousModeler.exe, Bin\eview3d.dll and the
    whole Bin\3DExplorationPlugins\ directory. Four of those plug-ins carry an
    impossible PE TimeDateStamp (DWG.X3D and lwo.x3d decode to 2069, archive.x3d
    to 1971) and none of them is needed to play. Every remaining binary in this
    tree is PE32 subsystem 4.0 - nothing Vista-only, which XP's loader would
    refuse before a single instruction ran.

THE ICON
    Serious Sam ships NO icon anywhere: SeriousSam.exe, DedicatedServer.exe,
    the disc's Setup.exe, both official patch installers and both demo
    installers all have an entirely empty PE resource directory, and there is
    no .ico on either disc. %(icon)s is therefore generated from the game's own
    main-menu logo texture (Textures/Logo/sam_menulogo256b.tex inside %(gro)s)
    by scripts/fleet/make-ssam-icon.py in the retro-agent repo.

THE RENDERER IS THE ENGINE'S CHOICE, NOT THE LAUNCHER'S
    The launcher writes the RESOLUTION and deliberately does NOT write
    sam_iDriver. The engine auto-detects its renderer on first run and saves
    the answer in Scripts\PersistentSymbols.ini. In this build sam_iDriver=0
    is OpenGL and sam_iDriver=1 is the 3dfx MiniGL (3DFXVGL.DLL) - NOT
    Direct3D, as an earlier version of these notes said. An earlier launcher
    pinned sam_iDriver=0 at EVERY start, which also overwrote the engine's own
    persisted answer, so a box fixed by hand was un-fixed on its next launch.

    To pin a renderer on one box, put it in THAT BOX'S
    Scripts\PersistentSymbols.ini - that file is per-box state and is
    deliberately not staged, so it survives GAMESYNC.

WINDOWS 7: gfx_iRefreshRate MUST BE 0
    On Windows 7 the game used to die before opening a window with

        Fatal Error: Cannot set display mode!
        Serious Sam was unable to find display mode with OpenGL acceleration.

    That is NOT the display driver or the OpenGL ICD. With a non-zero
    gfx_iRefreshRate the engine hands ChangeDisplaySettings a refresh together
    with dmDisplayFlags 4; XP ignores the flag and Windows 7 refuses the
    request at every resolution. Proven 2026-09-29 on .195 (Win7, Radeon HD
    5450, Catalyst 15.7.1): a test program failed only with the flag AND a
    rate, and the game ran fullscreen 1920x1080 with gfx_iRefreshRate=0.
    The launcher therefore writes FR_SE1HZ - 0 on Vista and later, the
    persisted desktop refresh on XP, so CRTs keep 85/100 Hz - and GAMERES
    writes the same number (agent/shared/gameres.h gr_se1_hz).

    BEFORE VISTA THE RATE MUST EXIST AT THE MODE THE GAME RUNS AT (2026-12-28).
    A resolution/rate pair the driver does not list makes the engine's mode
    switch fail, and it silently runs its 640x480 "recovery mode 0" instead:
    on .124 (Voodoo 5 6000) the desktop's 100 Hz at 1600x1200, where the
    driver offers 70 at most. FR_SE1HZ is the desktop rate only where the
    driver lists it at FR_W x FR_H, else the best listed rate there (FR_HZW),
    else 0 (gameres.h gr_se1_rate). A resolution picked later in the game's
    own Video menu is NOT covered: the launcher cannot know it, and a mode
    that lacks this rate still falls back to 640x480 for that session.

    THE SECOND ENCOUNTER CALLS IT gap_iRefreshRate. The First Encounter's
    Engine.dll declares gfx_iRefreshRate; the Second Encounter's declares
    gap_iRefreshRate and no gfx_ one, so until 2026-10-03 TSE logged
    "Identifier 'gfx_iRefreshRate' is not declared" at every start and took
    the driver's default rate. TSE's launchers now write both lines - the
    gap_ one is what the engine reads, the gfx_ one is what GAMERES checks.

RESOLUTION
    Scripts\Game_startup.ini, which the engine documents as "executed each time
    SeriousSam is started", is rewritten by each launcher from FLEETRES.
    Scripts\PersistentSymbols.ini must NOT be used for this: the engine
    rewrites it on exit, so a resolution staged there is overwritten by the
    first box that runs the game and was wrong on the other seven before that.

NO install.reg
    The game needs no registry key to run. The CD's Install\ directory IS the
    installed tree - a pure copy install, no CD key, no serial, no wizard.
'''


def launch_txt(t):
    """Data lines FIRST - the agent reads only the first 1023 bytes."""
    rows = [
        (t['play'], t['pretty'], ICON),
        (t['host'], '%s - Host LAN Game' % t['pretty'], ICON),
        (t['join'], '%s - Join LAN Game' % t['pretty'], ICON),
    ]
    out = ['\t'.join(r) for r in rows]
    out += [
        '#',
        '# DATA LINES FIRST - the agent reads only the first 1023 bytes of this',
        '# file, so a comment block above the data silently costs a shortcut.',
        '#',
        '# The third column is the EXPLICIT icon and it has to be. All three',
        '# shortcuts reach the same two binaries, so auto-resolution could not',
        '# tell them apart - and it would find no icon at all either way:',
        '# SeriousSam.exe and DedicatedServer.exe both have an EMPTY PE',
        '# resource directory. SeriousSamLogo.ico is generated from the game\'s own',
        '# menu-logo texture by scripts/fleet/make-ssam-icon.py.',
        '',
    ]
    return '\r\n'.join(out)


def requires_json(t):
    return '''{
  "requirements_version": 2,
  "title": "%(dir)s",
  "year": %(year)d,
  "min_cpu_mhz": 233,
  "min_ram_mb": 64,
  "min_vram_mb": 8,
  "gpu_feature_level": "fixed",
  "disk_mb": %(disk_mb)d,
  "notes": "Croteam Serious Engine 1. Published minimum is a Pentium 233 MMX with 64 MB and an 8 MB 3D card; the engine has an OpenGL and a Direct3D renderer and NO software rasteriser, so a machine with no 3D pipeline cannot run it - gpu_feature_level 'fixed', not 'none'. THE DISC REQUIREMENT IS PER SHORTCUT, NOT PER TITLE. SeriousSam.exe checks for Install\\\\Bin\\\\SeriousSam.exe on a DRIVE_CDROM volume (plain GetDriveTypeA + fopen - no SafeDisc, no secdrv, so DAEMON Tools 3.47 satisfies it), but DedicatedServer.exe has no such check at all. Declaring disc_mount at the TITLE level would suppress all three shortcuts and leave .123 - no optical drive, no mounter - with no icon, which is exactly how Descent 2 lost both of its. disk_mb covers the ~%(tree_mb)d MB tree plus the ~%(iso_mb)d MB disc image in _disc\\\\.",
  "shortcuts": {
    "%(play)s": {
      "requires_capabilities": ["disc_mount"]
    },
    "%(join)s": {
      "requires_capabilities": ["disc_mount"]
    },
    "%(host)s": {
      "min_ram_mb": 96,
      "notes": "No disc_mount: the dedicated server has no CD check, so a box with no mounter can still host for the fleet."
    }
  }
}
'''


#: THE FIRST ENCOUNTER ON THE CLEAN-ROOM ICD (2026-10-03, .124). TFE's
#: GLSettings.lst knows a 3dfx card only by a "3Dfx*" VENDOR; the MesaFX ICD
#: says "Brian Paul", so TFE took its generic "*Voodoo*" line - the Voodoo
#: Graphics profile, textures capped at quality 2 - and, through Default.ini,
#: Initial.ini's ogl_bExclusive = 0: a WS_CHILD canvas, which Glide's
#: DirectDraw exclusive mode refuses (DDERR_INVALIDPARAMS). From the next start
#: on the game made no GL context and exited ~20 s in. The launchers now write
#: ogl_bExclusive=1 at every start on a 3dfx box (stage-fleetres.py); these
#: entries make the engine's OWN auto-adjust agree, so an in-game mode change
#: keeps an exclusive canvas, and give each card its own profile. TSE matches
#: the renderer alone ("*Voodoo5*") and its Initial.ini already says 1.
#: They go BEFORE the first "3Dfx*" line; "Brian Paul" can never match those.
TFE_GLSET_LST = 'Scripts/GLSettings/GLSettings.lst'
TFE_GLSET_ENTRIES = (
    '"Brian Paul" "*Voodoo5*"          "*" "3Dfx Voodoo5 - Mesa Glide ICD"        "3Dfx-V5-Mesa.ini"',
    '"Brian Paul" "*Voodoo4*"          "*" "3Dfx Voodoo4 - Mesa Glide ICD"        "3Dfx-V5-Mesa.ini"',
    '"Brian Paul" "*Voodoo3*"          "*" "3Dfx Voodoo3 - Mesa Glide ICD"        "3Dfx-V3-Mesa.ini"',
    '"Brian Paul" "*Voodoo*Banshee*"   "*" "3Dfx Voodoo Banshee - Mesa Glide ICD" "3Dfx-V3-Mesa.ini"',
    '"Brian Paul" "*Voodoo2*"          "*" "3Dfx Voodoo2 - Mesa Glide ICD"        "3Dfx-V2-Mesa.ini"',
    '"Brian Paul" "*Voodoo*"           "*" "3Dfx Voodoo - Mesa Glide ICD"         "3Dfx-V1-Mesa.ini"',
)


def tfe_mesa_script(base):
    """One profile per card family: the card's own TFE script, then an
    exclusive canvas. Comments only - the .ini is engine shell script."""
    return ('\n// written by scripts/fleet/stage-serioussam.py: the clean-room Mesa Glide\n'
            '// ICD on a Voodoo. TFE matches a 3dfx card by a "3Dfx*" vendor and ours\n'
            '// says Brian Paul, so GLSettings.lst names this file instead of %s.\n'
            '// Same profile, plus an EXCLUSIVE canvas: a Voodoo ICD is fullscreen-only\n'
            '// and Glide cannot take the WS_CHILD canvas Initial.ini asks for.\n\n'
            'include "Scripts\\GLSettings\\%s";\n\n'
            'ogl_bExclusive = 1;\n' % (base, base))


TFE_GLSET_SCRIPTS = {
    'Scripts/GLSettings/3Dfx-V5-Mesa.ini': tfe_mesa_script('3Dfx-V5.ini'),
    'Scripts/GLSettings/3Dfx-V3-Mesa.ini': tfe_mesa_script('3Dfx-V3.ini'),
    'Scripts/GLSettings/3Dfx-V2-Mesa.ini': tfe_mesa_script('3Dfx-V2.ini'),
    'Scripts/GLSettings/3Dfx-V1-Mesa.ini': tfe_mesa_script('3Dfx-V1.ini'),
}


def tfe_glsettings_lst(text):
    """TFE's GLSettings.lst with TFE_GLSET_ENTRIES before its first "3Dfx*"
    line - unchanged when they are already there, in that order."""
    nl = '\r\n' if '\r\n' in text else '\n'
    lines = text.split(nl)
    want = list(TFE_GLSET_ENTRIES)
    have = [l for l in lines if l.startswith('"Brian Paul"')]
    if have == want:
        return text
    lines = [l for l in lines if not l.startswith('"Brian Paul"')]
    at = next(i for i, l in enumerate(lines) if l.startswith('"3Dfx*"'))
    return nl.join(lines[:at] + want + [''] + lines[at:])


#: The launchers are generated elsewhere (see above), so --check asserts what
#: this script still cares about: that they EXIST, that they came from the
#: canonical template, and that MOUNTDISC.BAT - the second implementation this
#: script used to ship - is gone rather than lingering beside them.
LAUNCHER_MARKS = (
    ':md_finddisc' , # NOT this: the old MOUNTDISC label. Asserted ABSENT below.
)
#: Present in every launcher the canonical template generates.
TEMPLATE_MARKS = (
    'set "REQUIREDISC=',
    'start "" /b "%DT%" -mount 0,',
    'if not defined DISCDRV taskkill /f /im daemon.exe',
)
#: The file this script used to ship. Its presence means a stale second copy of
#: the mount logic is still on the share or the box.
SUPERSEDED = ('MOUNTDISC.BAT',)


def files_for(name, t):
    t = dict(t, _dir=name)
    tree_mb = {'SeriousSamFirstEncounter': 369, 'SeriousSamSecondEncounter': 485}[name]
    iso_mb = {'SeriousSamFirstEncounter': 479, 'SeriousSamSecondEncounter': 512}[name]
    extra = t.get('extra_note')
    sub = dict(t, dir=name, icon=ICON, tree_mb=tree_mb, iso_mb=iso_mb,
               rule='=' * 60,
               extra=('\n' + extra + '\n') if extra else '')
    files = {
        'launch.txt': launch_txt(t),
        'requires.json': requires_json(t) % sub,
        'NOTES.txt': NOTES % sub,
    }
    if name == 'SeriousSamFirstEncounter':
        files.update(TFE_GLSET_SCRIPTS)
    return files


def crlf(text):
    return text.replace('\r\n', '\n').replace('\n', '\r\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('library')
    ap.add_argument('--check', action='store_true')
    libwrite.add_arguments(ap)
    args = ap.parse_args()

    # A library on the read-only /mnt share (or --via-smb) is published one
    # verified file at a time; the first write that does not land ends the run.
    try:
        writer = libwrite.writer_for(args.library, via_smb=args.via_smb)
    except libwrite.LibWriteError as e:
        print(str(e), file=sys.stderr)       # a usage error: nothing was tried
        raise SystemExit(2)
    try:
        with writer:
            rc = _stage(args, writer)
    except libwrite.LibWriteError as e:
        print(libwrite.failure_banner(e, writer), file=sys.stderr)
        rc = 3
    raise SystemExit(rc)


def _stage(args, writer):
    rc = 0
    for name, t in sorted(TITLES.items()):
        tree = os.path.join(args.library, name)
        if not os.path.isdir(tree):
            print('%-28s MISSING TREE' % name)
            rc = 1
            continue
        for rel in PER_BOX_STATE:
            sp = os.path.join(tree, rel)
            if os.path.exists(sp):
                if args.check:
                    print('%-28s %-46s MUST NOT BE STAGED' % (name, rel))
                    rc = 1
                else:
                    writer.remove(sp)
                    print('%-28s %-46s removed (per-box state)' % (name, rel))
            else:
                print('%-28s %-46s absent (correct)' % (name, rel))

        for fn in SUPERSEDED:
            sp = os.path.join(tree, fn)
            if os.path.exists(sp):
                if args.check:
                    print('%-28s %-46s SUPERSEDED, still present' % (name, fn))
                    rc = 1
                else:
                    writer.remove(sp)
                    print('%-28s %-46s removed (superseded by the generator)'
                          % (name, fn))

        for fn in (t['play'], t['host'], t['join']):
            lp = os.path.join(tree, fn)
            if not os.path.isfile(lp):
                print('%-28s %-46s ABSENT - generate it with '
                      'make-mount-launcher.py' % (name, fn))
                rc = 1
                continue
            lb = open(lp, 'rb').read().decode('latin1')
            missing = [m for m in TEMPLATE_MARKS if m not in lb]
            if missing:
                print('%-28s %-46s NOT FROM THE TEMPLATE (missing %s)'
                      % (name, fn, ', '.join(repr(m) for m in missing)))
                rc = 1
            elif any(m in lb for m in LAUNCHER_MARKS):
                print('%-28s %-46s still calls the old MOUNTDISC logic'
                      % (name, fn))
                rc = 1
            else:
                print('%-28s %-46s ok (generated from the template)' % (name, fn))

        for fn, body in sorted(files_for(name, t).items()):
            p = os.path.join(tree, fn)
            want = crlf(body).encode('latin1')
            have = open(p, 'rb').read() if os.path.exists(p) else None

            if have == want:
                print('%-28s %-46s ok' % (name, fn))
                continue
            if args.check:
                print('%-28s %-46s STALE/ABSENT' % (name, fn))
                rc = 1
                continue
            writer.write_bytes(p, want)
            print('%-28s %-46s written (%d bytes)' % (name, fn, len(want)))

        if name == 'SeriousSamFirstEncounter':
            p = os.path.join(tree, TFE_GLSET_LST)
            have = open(p, 'rb').read().decode('latin1')
            want = tfe_glsettings_lst(have)
            if want == have:
                print('%-28s %-46s ok' % (name, TFE_GLSET_LST))
            elif args.check:
                print('%-28s %-46s MISSING the Mesa Glide entries' % (name, TFE_GLSET_LST))
                rc = 1
            else:
                writer.write_bytes(p, want.encode('latin1'))
                print('%-28s %-46s written (Mesa Glide entries)' % (name, TFE_GLSET_LST))
    return rc


if __name__ == '__main__':
    main()
