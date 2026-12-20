"""scripts/dosgames/stage_win9x_dos.py - a DOS game staged as a Windows 9x library title.

WHY (2026-09-29). .243 (Win98 SE, Pentium 166, SB16, a gameport flight stick)
keeps its games on a 72 GB E: that real-mode DOS cannot see, and the user asked
for every DOS flight simulator on it with a desktop icon of the game's own art.
A GAMESYNC title does that - the agent copies the tree and makes the shortcut -
so each game becomes a title whose `Play <name>.bat` runs it natively in a Win98
DOS box. These tests pin what was measured on .243, not what was assumed:

* The launcher ends with CLS. Windows 9x closes a DOS box on exit only when its
  screen is empty; a batch that left text behind stayed as a "Finished - ..."
  window, the same batch ending in CLS closed (three PIFs side by side on .243).
* The icon must be one a 9x desktop can draw - the validator's own rule: a
  32-bit-only .ico showed the generic MS-DOS icon there, 8- and 24-bit drew.
* The batch is COMMAND.COM dialect: no %~dp0, no cd /d, no blocks, and no
  parentheses anywhere (CLAUDE.md: a generated name or value never carries one).
"""
import importlib.util
import json
import os
import struct
import zipfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location(
    "stage_win9x_dos", os.path.join(REPO, "scripts", "dosgames", "stage_win9x_dos.py"))
sw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sw)


def _ico(bpp):
    dib = struct.pack("<IiiHH", 40, 32, 64, 1, bpp) + b"\0" * 64
    return struct.pack("<HHH", 0, 1, 1) + struct.pack(
        "<BBBBHHII", 32, 32, 0, 0, 1, bpp, len(dib), 22) + dib


def _spec(tmp_path, **kw):
    t = {"lib": "Flight-Falcon3", "title": "Falcon 3.0", "year": 1991,
         "launch": ["FALCON3.EXE"], "icon": str(tmp_path / "icon.ico")}
    t.update(kw)
    if not os.path.exists(t["icon"]):
        with open(t["icon"], "wb") as fh:
            fh.write(_ico(8))
    return t


def test_the_launcher_is_command_com_dialect_and_ends_with_cls(tmp_path):
    bat = sw.play_bat(_spec(tmp_path, launch=["CD FDUEL", "FD.EXE"])).decode("ascii")
    lines = bat.split("\r\n")
    assert lines[-1] == "" and lines[-2] == "cls", "CLS must be the last command"
    cmds = [l for l in lines if l and not l.lower().startswith("rem")]
    assert cmds == ["@echo off", "CD FDUEL", "FD.EXE", "cls"]
    for l in cmds:
        assert "%~" not in l and "cd /d" not in l.lower() and "start \"" not in l
    assert "(" not in bat and ")" not in bat
    assert "\n" not in bat.replace("\r\n", ""), "CRLF line ends only"


def test_a_batch_launcher_is_called_so_the_cls_after_it_runs(tmp_path):
    # Retribution starts through RET.BAT: without CALL, COMMAND.COM hands the
    # rest of the Play batch over to it and the closing CLS never runs.
    bat = sw.play_bat(_spec(tmp_path, launch=["RET.BAT", "CD X", "GAME.EXE"])).decode("ascii")
    cmds = [l for l in bat.split("\r\n") if l and not l.lower().startswith("rem")]
    assert cmds == ["@echo off", "call RET.BAT", "CD X", "GAME.EXE", "cls"]
    bat = sw.play_bat(_spec(tmp_path, launch=["call ret.bat"])).decode("ascii")
    assert "call call" not in bat.lower()


@pytest.mark.parametrize("bad", ["GAME.EXE > NUL", "GAME.EXE (x)", "TYPE < X"])
def test_a_launch_line_with_brackets_or_redirection_is_refused(tmp_path, bad):
    with pytest.raises(AssertionError):
        sw.play_bat(_spec(tmp_path, launch=[bad]))


def test_display_names_are_legal_filenames_without_parentheses():
    assert sw.clean_name("Aces of the Pacific + WWII:1946") == \
        "Aces of the Pacific and WWII - 1946"
    assert sw.clean_name("Comanche 2.0 (Werewolf vs Comanche 2.0 CD)") == \
        "Comanche 2.0 Werewolf vs Comanche 2.0 CD"
    assert sw.clean_name("Wing Commander & Secret Missions") == \
        "Wing Commander and Secret Missions"
    for n in ("A: B", "C/D", 'E"F', "G?H", "I*J", "K|L", "M<N>"):
        assert not any(c in sw.clean_name(n) for c in '\\/:*?"<>|()')


def test_8_3_names():
    assert sw.is_83("FALCON3.EXE") and sw.is_83("FDUEL/FD.EXE") and sw.is_83("A/B/C.D")
    assert not sw.is_83("Falcon 3.exe") and not sw.is_83("LONGNAME1.EXE")
    assert not sw.is_83("A.JPEG") and not sw.is_83("longdirname/x.y")
    assert sw.is_83("DIR.EXT/X.Y"), "a DOS directory may carry an extension"


def test_a_title_built_from_a_zip(tmp_path):
    z = tmp_path / "Falcon.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("FALCON3/FALCON3.EXE", b"MZ" + b"\0" * 100)
        zf.writestr("FALCON3/SOUND/SB.CFG", b"A220 I5")
        zf.writestr("FALCON3/Read Me.txt", b"dropped")
    t = _spec(tmp_path, zip=str(z), strip_top="FALCON3", drop_non83=["Read Me.txt"])
    work = tmp_path / "work"
    work.mkdir()
    root, mine = sw.build(t, str(work))
    names = sorted(os.path.relpath(os.path.join(d, f), root)
                   for d, _, fs in os.walk(root) for f in fs)
    assert names == sorted(["FALCON3.EXE", os.path.join("SOUND", "SB.CFG"),
                            "Play Falcon 3.0.bat", "FALCON3.ICO", "launch.txt",
                            "requires.json"])
    launch = open(os.path.join(root, "launch.txt"), "rb").read().decode("latin-1")
    assert launch.split("\r\n")[0] == "Play Falcon 3.0.bat\tFalcon 3.0\tFALCON3.ICO"
    req = json.load(open(os.path.join(root, "requires.json")))
    assert req["max_os"] == "win9x", "no DOSBox is staged: an NT box must not get it"
    assert req["title"] == "Flight-Falcon3" and req["disk_mb"] >= 1
    assert set(mine) == {"Play Falcon 3.0.bat", "FALCON3.ICO", "launch.txt", "requires.json"}


def test_a_title_built_from_a_prepared_tree(tmp_path):
    # The icon agent's stage/ dirs: a game's own setup run in DOSBox with the
    # target's SB16 (A220 I5 D1 H5), copied as it stands.
    tree = tmp_path / "stage"
    (tree / "FDUEL").mkdir(parents=True)
    (tree / "FDUEL" / "FD.EXE").write_bytes(b"MZ")
    (tree / "FDUEL" / "SOUND.CFG").write_bytes(b"irq=5")
    t = _spec(tmp_path, lib="Flight-FighterDuel", title="Fighter Duel SE",
              tree=str(tree), launch=["CD FDUEL", "FD.EXE"])
    work = tmp_path / "work"
    work.mkdir()
    root, _ = sw.build(t, str(work))
    assert open(os.path.join(root, "FDUEL", "SOUND.CFG"), "rb").read() == b"irq=5"
    assert "Source: stage" in open(os.path.join(root, "launch.txt"), encoding="latin-1").read()


def test_a_long_name_in_the_source_stops_the_build(tmp_path):
    tree = tmp_path / "stage"
    tree.mkdir()
    (tree / "LONGFILENAME.DAT").write_bytes(b"x")
    t = _spec(tmp_path, tree=str(tree))
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(SystemExit, match="non-8.3"):
        sw.build(t, str(work))


def test_an_icon_9x_cannot_draw_stops_the_build(tmp_path):
    ico = tmp_path / "xp_only.ico"
    ico.write_bytes(_ico(32))
    tree = tmp_path / "stage"
    tree.mkdir()
    (tree / "GAME.EXE").write_bytes(b"MZ")
    t = _spec(tmp_path, tree=str(tree), icon=str(ico), launch=["GAME.EXE"])
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(SystemExit, match="generic MS-DOS icon"):
        sw.build(t, str(work))


# --- the hand-written Win9x DOS launchers in the live library ----------------

LIB = "/mnt/retro-share/Files/Games-Library"
_share = pytest.mark.skipif(not os.path.isdir(LIB),
                            reason="staged library not mounted at %s - the "
                                   "share side was NOT checked" % LIB)

# (title, launcher, the game's own program line, UPPERCASED) - measured on .243.
# Quake's are generated by scripts/fleet/stage-win9x.py since 2026-10-01: 8.3
# names, and -nojoy / -nocdaudio because QUAKE.EXE in a Win98 DOS box stops at
# "CENTER the joystick" (gameport stick fitted) and "MSCDEX not loaded ... press
# a key" without them. 'Play Quake - DOS.bat' is superseded by Q1DOS.BAT.
WIN9X_DOS_LAUNCHERS = (
    ("Quake1", "Q1DOS.BAT", "QUAKE.EXE -NOJOY -NOCDAUDIO -WINMEM 16"),
    ("Quake1", "Q1DOSM10.BAT", "QUAKE.EXE -NOJOY -NOCDAUDIO -WINMEM 16 +VID_MODE 10"),
    ("Descent1", "Play Descent - DOS.bat", "DESCENTR.EXE"),
    ("ShadowWarrior", "Play Shadow Warrior - DOS.bat", "SW.EXE -NOCD"),
    # generated by scripts/fleet/stage-win9x.py (research R2, 2026-10-01)
    ("Descent2", "D2DOS.BAT", "DESCENT2.EXE -NOREDBOOK"),
)


@_share
def test_shadow_warrior_s_dos_launcher_skips_cd_audio():
    """Win98 build VM, 2026-09-30: SW.EXE starts CD audio before its logo and,
    with a DATA disc in the drive (one track), CDAudio_Play jumps back to its
    own start asking for track 2 - forever, on a black screen. -nocd is checked
    before anything else in its CD setup; with it the game reached its menu."""
    bat = open(os.path.join(LIB, "ShadowWarrior", "Play Shadow Warrior - DOS.bat"), "rb").read().decode("latin-1")
    cmds = [l for l in bat.split("\r\n") if l and not l.lower().startswith("rem")]
    assert "SW.EXE -nocd" in cmds and "SW.EXE" not in cmds


@_share
@pytest.mark.parametrize("title,bat,exe", WIN9X_DOS_LAUNCHERS)
def test_every_win9x_dos_launcher_clears_the_screen_after_the_game(title, bat, exe):
    """Descent's quit left "Finished - Descent - DOS" on .243's desktop; CLS
    after the game closes the window. It must come AFTER the game runs, not
    merely somewhere in the file."""
    lines = [l.strip() for l in open(os.path.join(LIB, title, bat), "rb").read()
             .decode("latin-1").splitlines()]
    cmds = [l for l in lines if l and not l.lower().startswith(("rem", "@echo"))]
    run = next(i for i, l in enumerate(cmds) if l.upper() == exe)
    assert "cls" in [c.lower() for c in cmds[run + 1:]], cmds
    req = json.load(open(os.path.join(LIB, title, "requires.json")))
    assert req["shortcuts"][bat]["max_os"] == "win9x", \
        "an NT box has no DOS box to run it: the shortcut must be 9x-only"


@_share
def test_descent_s_dos_launcher_fixes_the_irq_only_while_it_is_wrong():
    """DESCENT.CFG is DOSBox's (IRQ 7, the other boxes' launchers); .243's SB16
    is on IRQ 5. The launcher copies DESCENT.SB5 over only while the config
    still says 7, so what the game saves on exit survives."""
    d = os.path.join(LIB, "Descent1")
    cfg = open(os.path.join(d, "DESCENT.CFG"), "rb").read()
    sb5 = open(os.path.join(d, "DESCENT.SB5"), "rb").read()
    assert b"DigiIrq=7\r\n" in cfg
    assert sb5 == cfg.replace(b"DigiIrq=7\r\n", b"DigiIrq=5\r\n"), \
        "DESCENT.SB5 must be DESCENT.CFG with only the IRQ changed"
    bat = open(os.path.join(d, "Play Descent - DOS.bat"), "rb").read().decode("latin-1")
    assert 'find "DigiIrq=7" DESCENT.CFG > nul\r\nif not errorlevel 1 copy DESCENT.SB5 DESCENT.CFG > nul' in bat


@_share
def test_descent2_s_dos_launcher_fixes_the_irq_exactly_like_descent1():
    """Descent II's DESCENT.CFG is the DOSBox lane's SB16 (IRQ 7, HMI ids
    0xe016/0xe018 from D2's own SETUP.EXE); .243's SB16 is on IRQ 5."""
    d = os.path.join(LIB, "Descent2")
    cfg = open(os.path.join(d, "DESCENT.CFG"), "rb").read()
    sb5 = open(os.path.join(d, "DESCENT.SB5"), "rb").read()
    assert b"DigiIrq=7\r\n" in cfg and b"DigiDeviceID16=0xe018\r\n" in cfg
    assert sb5 == cfg.replace(b"DigiIrq=7\r\n", b"DigiIrq=5\r\n"), \
        "DESCENT.SB5 must be DESCENT.CFG with only the IRQ changed"
    bat = open(os.path.join(d, "D2DOS.BAT"), "rb").read().decode("latin-1")
    assert 'find "DigiIrq=7" DESCENT.CFG > nul\r\nif not errorlevel 1 copy DESCENT.SB5 DESCENT.CFG > nul' in bat


# --- a title that runs ONLY in real MS-DOS ----------------------------------------

def _real_dos_title(tmp_path, ems=False):
    tree = tmp_path / "stage"
    tree.mkdir(exist_ok=True)
    (tree / "PRIV.EXE").write_bytes(b"MZ")
    (tree / "JEMM.OVL").write_bytes(b"x")
    rd = {"dir": "PRIV"}
    if ems:
        rd["ems"] = True
    return _spec(tmp_path, lib="Flight-Privateer", title="Privateer", tree=str(tree),
                 launch=["PRIV.EXE"], real_dos=rd)


def _cmds(b):
    return [l for l in b.decode("ascii").split("\r\n") if l and not l.lower().startswith("rem")]


def test_a_real_dos_title_copies_to_c_arms_the_hook_and_restarts_with_force(tmp_path):
    """Privateer's JEMM, USNF's Phar Lap TNT - and in a Win98 DOS box RET8's
    DOS/4GW 1.92 and EF2000's X-32VM page-fault near 2 GB - so the game runs in
    real DOS. Real DOS sees only C: on .243. An MS-DOS mode PIF is NOT the
    route: Windows leaves for it WITHOUT force and the agent's console (a DOS
    VM on Win98) stops the shutdown with a dialog."""
    t = _real_dos_title(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    root, mine = sw.build(t, str(work))
    assert os.path.isfile(os.path.join(root, "PRIV.EXE")), "the game stays where GAMESYNC puts every title"
    assert set(mine) == {"Play Privateer.bat", "RDGAME.BAT", "RDHOOK.TXT", "PRIVATEE.ICO",
                         "launch.txt", "requires.json"}
    cmds = _cmds(open(os.path.join(root, "Play Privateer.bat"), "rb").read())
    assert "choice /c:yn /t:y,10 Restart now" in cmds and cmds[cmds.index("choice /c:yn /t:y,10 Restart now") + 1] == "if errorlevel 2 goto end"
    assert "xcopy *.* C:\\GAMES\\PRIV\\ /E /I /D /Y /Q > nul" in cmds
    x = cmds.index("xcopy *.* C:\\GAMES\\PRIV\\ /E /I /D /Y /Q > nul")
    assert cmds[x + 1] == "if errorlevel 4 goto nocopy", "a full C: must not arm a half-copied game"
    arm = cmds.index("echo call C:\\GAMES\\PRIV\\RDGAME.BAT> C:\\RUNDOS\\NEXT.BAT")
    boot = cmds.index("rundll32.exe shell32.dll,SHExitWindowsEx 6")      # 2 reboot + 4 FORCE
    assert cmds.index("if not exist C:\\GAMES\\PRIV\\RDGAME.BAT goto nocopy") < arm < boot, \
        "never restart for a copy that did not land"
    assert 'find "rundos v2" C:\\AUTOEXEC.BAT > nul' in cmds, "a hook from an older launcher is not this one"
    assert "if errorlevel 1 type RDHOOK.TXT >> C:\\AUTOEXEC.BAT" in cmds, "appended ONCE, never overwritten"
    assert cmds[-1] == "cls" and "pause" in cmds[cmds.index(":nocopy"):]
    run = _cmds(open(os.path.join(root, "RDGAME.BAT"), "rb").read())
    assert run[:4] == ["@echo off", "C:", "cd \\GAMES\\PRIV", "PRIV.EXE"]
    req = json.load(open(os.path.join(root, "requires.json")))
    assert req["max_os"] == "win9x" and "REAL DOS ONLY" in req["notes"]


def test_the_autoexec_hook_runs_a_game_once_even_if_it_hangs_the_pc():
    """A game that hangs the PC must not run again at every boot after: the
    stale RAN.BAT is deleted BEFORE this boot's NEXT.BAT becomes RAN.BAT. And
    an EMS title's CONFIG.SYS goes back before its game can hang anything."""
    hook = [l for l in sw.RD_HOOK.split("\r\n") if l and not l.startswith("rem")]
    assert hook == ["if exist C:\\RUNDOS\\CONFIG.SAV copy C:\\RUNDOS\\CONFIG.SAV C:\\CONFIG.SYS > nul",
                    "if exist C:\\RUNDOS\\CONFIG.SAV del C:\\RUNDOS\\CONFIG.SAV",
                    "if exist C:\\RUNDOS\\RAN.BAT del C:\\RUNDOS\\RAN.BAT",
                    "if exist C:\\RUNDOS\\NEXT.BAT ren C:\\RUNDOS\\NEXT.BAT RAN.BAT",
                    "if exist C:\\RUNDOS\\RAN.BAT call C:\\RUNDOS\\RAN.BAT"]
    assert sw.RD_HOOK.startswith("\r\n"), "appended after a last line that may lack its CRLF"
    assert "rundos v2" in sw.RD_HOOK, "the launcher finds the hook by this marker"
    for l in sw.RD_HOOK.split("\r\n"):
        if l.startswith("rem"):
            assert "<" not in l and ">" not in l, "COMMAND.COM parses redirection on rem lines"


def test_an_ems_title_picks_the_ems_boot_entry_for_one_boot(tmp_path):
    """Falcon 3.0 and Pacific Strike want EMS; Tornado wants the same entry's
    upper memory (its AMP must LOADHIGH). Measured in the Win98 build VM:
    Falcon 3.0 and Tornado run in real DOS with CONFIG.SYS's EMS block, and
    Tornado reports a conventional-memory shortage without it."""
    t = _real_dos_title(tmp_path, ems=True)
    files = sw.generated(t, 0)
    cmds = _cmds(files["Play Privateer.bat"])
    save = cmds.index("copy C:\\CONFIG.SYS C:\\RUNDOS\\CONFIG.SAV > nul")
    assert cmds[save + 1] == "start /w MENUDEF9.EXE EMS", "START /W: a DOS box does not wait for a Windows program"
    assert save < cmds.index("rundll32.exe shell32.dll,SHExitWindowsEx 6")
    assert files["MENUDEF9.EXE"][:2] == b"MZ"
    assert "MENUDEF9.EXE" not in sw.generated(_real_dos_title(tmp_path), 0), "only an EMS title ships it"


def test_an_ems_title_checks_the_boot_menu_choice_first(tmp_path):
    t = _real_dos_title(tmp_path, ems=True)
    run = _cmds(sw.rd_game_bat(t))
    assert run[2:4] == ["cd \\GAMES\\PRIV", 'if "%CONFIG%"=="EMS" goto run']
    assert run.index(":run") < run.index("PRIV.EXE") < run.index(":done")
    assert "boot menu 2" in sw.generated(t, 0)["requires.json"].decode()


def test_every_title_ships_its_icon_under_its_own_name(tmp_path):
    """.243, 2026-09-29: 39 Flight-* titles each shipped ICON.ICO, at 39
    different paths, and Windows 98 drew F-14 Fleet Defender's art on every
    one of them - its shell caches an icon by FILE NAME. Uniquely named icons
    (DESCENT9.ICO, hexen2.ico, Q2.ico) drew correctly on the same desktop."""
    assert sw.icon_file_name({"lib": "Flight-Falcon3"}) == "FALCON3.ICO"
    assert sw.icon_file_name({"lib": "Flight-PacificAirWar1942"}) == "PACIFICA.ICO"
    assert sw.icon_file_name({"lib": "DOS-Duke3D"}) == "DUKE3D.ICO"
    assert sw.icon_file_name({"lib": "X", "icon_name": "pstrike.ico"}) == "PSTRIKE.ICO"
    with pytest.raises(AssertionError):
        sw.icon_file_name({"lib": "X", "icon_name": "ICON.ICO"})
    src = open(os.path.join(REPO, "scripts", "dosgames", "stage_win9x_dos.py")).read()
    assert "would both ship %s" in src, "two titles in one spec may not share an icon name"


def test_the_icon_never_overwrites_a_file_the_game_ships(tmp_path):
    # Flight-F14 ships F14.ICO and Flight-Longbow LONGBOW.ICO of their own.
    tree = tmp_path / "stage"
    tree.mkdir()
    (tree / "F14.COM").write_bytes(b"x")
    (tree / "F14.ICO").write_bytes(b"the game's own")
    t = _spec(tmp_path, lib="Flight-F14", tree=str(tree), launch=["F14.COM"])
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(SystemExit, match="already has a file F14.ICO"):
        sw.build(t, str(work))


# --- fixing a title that is ALREADY staged: --update + the spec rebuilt from the library ---
# 2026-09-30: the 54 Win9x DOS titles' specs and prepared trees lived in a
# session scratchpad that host reboots wiped, and build() never overwrites a
# staged title - so a launcher fix had no route through the generator at all.

_lspec = importlib.util.spec_from_file_location(
    "spec_from_library", os.path.join(REPO, "scripts", "dosgames", "spec_from_library.py"))
sfl = importlib.util.module_from_spec(_lspec)
_lspec.loader.exec_module(sfl)


def _staged(tmp_path, t):
    lib_root = tmp_path / "library"
    lib_root.mkdir()
    root, _ = sw.build(t, str(lib_root))
    return str(lib_root), root


def _recorder():
    wrote = {}
    return wrote, (lambda p, d: wrote.__setitem__(p, d))


def test_an_update_of_an_unchanged_title_writes_nothing(tmp_path):
    t = _spec(tmp_path, tree=str(tmp_path), launch=["FALCON3.EXE"])
    tree = tmp_path / "stage"
    tree.mkdir()
    (tree / "FALCON3.EXE").write_bytes(b"MZ" + b"\0" * 5000)
    t["tree"] = str(tree)
    lib_root, _ = _staged(tmp_path, t)
    wrote, rec = _recorder()
    assert sw.update(t, rec, lib_root=lib_root) == [] and wrote == {}


def test_an_update_rewrites_only_the_launcher_it_changed(tmp_path):
    tree = tmp_path / "stage"
    tree.mkdir()
    (tree / "F19.COM").write_bytes(b"MZ")
    t = _spec(tmp_path, lib="Flight-F19", title="F-19 Stealth Fighter", tree=str(tree),
              launch=["F19.COM"])
    lib_root, root = _staged(tmp_path, t)
    t["launch"] = ["F19.COM /NJ /GM"]          # the fix measured in the Win98 VM
    wrote, rec = _recorder()
    changed = sw.update(t, rec, lib_root=lib_root)
    assert changed == ["Play F-19 Stealth Fighter.bat"], changed
    (path, data), = wrote.items()
    assert path == os.path.join(root, "Play F-19 Stealth Fighter.bat")
    assert b"\r\nF19.COM /NJ /GM\r\n" in data and data.endswith(b"cls\r\n")
    assert open(os.path.join(root, "F19.COM"), "rb").read() == b"MZ", "the game is never touched"


def test_an_update_refuses_a_title_that_is_not_staged(tmp_path):
    t = _spec(tmp_path, lib="Flight-Nothing", tree=str(tmp_path))
    with pytest.raises(SystemExit, match="not staged yet"):
        sw.update(t, lambda p, d: None, lib_root=str(tmp_path))


@pytest.mark.parametrize("real_dos", [False, True])
def test_the_spec_rebuilt_from_a_title_regenerates_it_byte_for_byte(tmp_path, real_dos):
    """spec_from_library.py reads a title's spec back out of what the generator
    wrote. The proof it is faithful: generated() from the rebuilt spec equals
    every file build() wrote - so --update of an unfixed title changes nothing."""
    if real_dos:
        t = _real_dos_title(tmp_path, ems=True)
    else:
        tree = tmp_path / "stage"
        tree.mkdir()
        (tree / "RET.BAT").write_bytes(b"x")
        t = _spec(tmp_path, lib="Flight-Retribution", title="Retribution", tree=str(tree),
                  launch=["RET.BAT", "SET DID=."], notes="needs XMS")
    lib_root, root = _staged(tmp_path, t)
    back = sfl.one(root)
    assert back["launch"] == ["call RET.BAT", "SET DID=."] if not real_dos else back["launch"] == ["PRIV.EXE"]
    assert back["source_label"] == "stage" and back["year"] == t["year"]
    assert bool(back.get("real_dos")) == real_dos
    wrote, rec = _recorder()
    assert sw.update(back, rec, lib_root=lib_root) == [], wrote


def test_retree_replaces_the_game_files_and_leaves_the_generators_own(tmp_path):
    """Aces Over Europe was staged from the FRENCH zip; the English Rev1 zip is
    the same game. --retree writes what is new or changed, removes what the new
    tree lacks, and never touches the launcher, icon, launch.txt or requires.json
    (update() regenerates those)."""
    old = tmp_path / "stage"
    old.mkdir()
    (old / "AOE.COM").write_bytes(b"same")
    (old / "SHELL1.DYN").write_bytes(b"francais")
    (old / "NO-ACES.DOC").write_bytes(b"french only")
    t = _spec(tmp_path, lib="Flight-AcesOverEurope", title="Aces Over Europe", tree=str(old),
              launch=["AOE.COM"])
    lib_root, root = _staged(tmp_path, t)
    new = tmp_path / "english"
    (new / "TAPES").mkdir(parents=True)
    (new / "AOE.COM").write_bytes(b"same")
    (new / "SHELL1.DYN").write_bytes(b"english")
    (new / "TAPES" / "WHAT.VCR").write_bytes(b"new")
    wrote, rec = _recorder()
    gone = []
    written, removed = sw.retree(t, str(new), rec, gone.append, lib_root=lib_root)
    assert sorted(written) == ["SHELL1.DYN", "TAPES/WHAT.VCR"], written
    assert removed == ["NO-ACES.DOC"] and gone == [os.path.join(root, "NO-ACES.DOC")]
    assert os.path.join(root, "SHELL1.DYN") in wrote and wrote[os.path.join(root, "SHELL1.DYN")] == b"english"
    for rel in ("Play Aces Over Europe.bat", "launch.txt", "requires.json", "ACESOVER.ICO"):
        assert os.path.join(root, rel) not in wrote and rel.upper() not in removed


# --- a spec "files" entry can name an md5-pinned share file (2026-10-01) ------
# TIE Fighter's fix is a game binary - the dialog-free FRONT.OVL from crack.zip
# in the share's floppy set - which has no business in git. The source names
# its md5, and anything else stops the build rather than being staged on trust.

def _zip_bytes(members):
    import io
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return b.getvalue()


def test_a_files_entry_can_be_a_pinned_member_of_a_zip_inside_a_zip(tmp_path, monkeypatch):
    import hashlib
    inner = _zip_bytes({"FRONT.OVL": b"fixed overlay"})
    share = tmp_path / "share"
    (share / "Files" / "Games").mkdir(parents=True)
    (share / "Files" / "Games" / "Tie.zip").write_bytes(_zip_bytes({"crack.zip": inner}))
    ls = sw._libsource()
    real_fetch = ls.fetch
    monkeypatch.setattr(sw, "_libsource", lambda: type("L", (), {
        "fetch": staticmethod(lambda src: real_fetch(src, mnt=str(share))),
        "SourceError": ls.SourceError}))
    good = {"zip": "Files/Games/Tie.zip", "member": "crack.zip/FRONT.OVL",
            "md5": hashlib.md5(b"fixed overlay").hexdigest()}
    t = _spec(tmp_path, lib="Flight-TieFighter", files={"FRONT.OVL": good})
    assert sw.spec_files(t) == {"FRONT.OVL": b"fixed overlay"}
    bad = dict(good, md5="0" * 32)
    with pytest.raises(SystemExit, match="not the pinned file"):
        sw.spec_files(_spec(tmp_path, lib="Flight-TieFighter", files={"FRONT.OVL": bad}))


def _spec_title(lib):
    return next(t for t in json.load(open(os.path.join(REPO, "scripts", "dosgames", "specs",
                                                       "win9x-dos.json")))
                if t["lib"] == lib)


def test_tie_fighter_ships_the_dialog_free_front_ovl():
    """R6, measured in DOSBox: the staged FRONT.OVL raised the manual-word
    dialog at every launch, and Enter where the game leaves the pointer (Exit
    to DOS) quit to DOS. crack.zip's FRONT.OVL (same size, 3 bytes apart)
    shows no dialog; Battle 1 flew with it."""
    src = _spec_title("Flight-TieFighter")["files"]["FRONT.OVL"]
    assert src["md5"] == "8882c6cd9da251949c0eed1b1457e4da"
    assert src["member"].lower() == "crack.zip/front.ovl"
    assert "COPY PROTECTION FIXED" in _spec_title("Flight-TieFighter")["notes"]


def test_x_wing_carries_its_manual_answers():
    t = _spec_title("Flight-XWing")
    rel = t["files"]["XWINGANS.TXT"]
    body = open(os.path.join(REPO, rel), "rb").read()
    assert b"\n" not in body.replace(b"\r\n", b""), "CRLF - it is read on a Win9x box"
    for page, word in ((3, b"mantooine"), (10, b"bimmisaari"), (18, b"atrivis")):
        assert (b"%5d  " % page) in body and word in body
    assert b"XWINGPAT.COM" in body and "XWINGPAT.COM" in t["notes"]


@_share
def test_the_staged_tie_fighter_front_ovl_is_the_pinned_one():
    import hashlib
    data = open(os.path.join(LIB, "Flight-TieFighter", "FRONT.OVL"), "rb").read()
    assert hashlib.md5(data).hexdigest() == "8882c6cd9da251949c0eed1b1457e4da", \
        "run stage_win9x_dos.py --update --only Flight-TieFighter"
    assert os.path.isfile(os.path.join(LIB, "Flight-XWing", "XWINGANS.TXT"))


# --- Flight Simulator 5.0 is the 5.0a update (2026-09-30) ---------------------

def _msfs50():
    return next(t for t in json.load(open(os.path.join(REPO, "scripts", "dosgames", "specs", "win9x-dos.json")))
                if t["lib"] == "Flight-MSFS50")


def test_flight_simulator_5_launches_the_5_0a_loader():
    """Retail 5.0 stops on ANY Pentium at "Fatal Error 039/+00901" in its VGA
    320x400 mode (KB Q107983); reproduced in DOSBox with cputype=pentium_slow,
    seen on the Win98 build VM's P166. The fix is Microsoft's 5.0a update, whose
    INSTALL deletes FS5.EXE - the launcher must start the new FS5.COM, or the
    shortcut runs nothing (or a stale 5.0 loader left behind on a box)."""
    t = _msfs50()
    assert t["launch"] == ["FS5.COM X"], t["launch"]
    assert "Q107983" in t["notes"] and "5.0a" in t["notes"]


def _ci(root, rel):
    """A Windows path under root, looked up case-insensitively (CLAUDE.md)."""
    cur = root
    for part in rel.split("/"):
        names = {n.upper(): n for n in os.listdir(cur)}
        if part.upper() not in names:
            return None
        cur = os.path.join(cur, names[part.upper()])
    return cur


@_share
def test_the_staged_flight_simulator_5_is_5_0a_with_a_crlf_ini():
    """The staged tree is the 5.0a update applied by its own INSTALL.EXE, and
    FS5.INI is the 5.0a default set for .243's SB16. Every line must end in
    CRLF: an edit whose regex ate the CR made FS5 read 'g2d=vgb.gra' and the
    next line as one value - "Disk error, VGB.GRA G3D=FSOG3D.FSO" - and the
    shortcut closed at once with nothing on screen (2026-09-30)."""
    root = os.path.join(LIB, "Flight-MSFS50")
    assert _ci(root, "FS5.COM") and not _ci(root, "FS5.EXE"), "5.0a's loader, not 5.0's"
    import hashlib
    vgb = open(_ci(root, "VGB.GRA"), "rb").read()
    assert hashlib.md5(vgb).hexdigest() == "9087b92539091121c5e3ca60a85c9c7c", \
        "VGB.GRA is not 5.0a's - 5.0's dies on a Pentium (error 039)"
    ini = open(_ci(root, "FS5.INI"), "rb").read()
    assert b"\n" not in ini.replace(b"\r\n", b"") and b"\r" not in ini.replace(b"\r\n", b""), \
        "every FS5.INI line ends in CRLF"
    keys = dict(l.split(b"=", 1) for l in ini.split(b"\r\n") if b"=" in l and not l.upper().startswith(b"INCLUDE"))
    keys = {k.upper(): v for k, v in keys.items()}
    assert keys[b"G2D"].upper() == b"VGB.GRA"
    assert keys[b"SOUND_BOARD"] == b"004", "Sound Blaster/SB Pro; 5.0a's default 008 is the Pro Audio Spectrum"
    assert keys[b"SOUND_INTERRUPT"] == b"005" and keys[b"SOUND_XMS"] == b"000"
    assert keys[b"LOG_FILE"].upper() == b"PILOTS\\LOGBOOK.LOG"
    assert _ci(root, "PILOTS/LOGBOOK.LOG"), "without it every start opens a 'logbook file was unusable' dialog"


# --- desktop folders (agent 1.102.0) -----------------------------------------
# The user, 2026-12-15: install "as many of the popular dos games as possible"
# on .243, and "the dos game links can be in a subfolder on the desktop".
# launch.txt's optional 4th column names the folder (agent/shared/deskset.h);
# every DOS-* title goes in "DOS Games", the Flight-* sims stay where the user
# asked for them on 2026-09-29 - on the desktop itself.

def _first_launch_line(t):
    t.setdefault("source_label", "stage")
    return sw.generated(t, 0)["launch.txt"].decode("latin-1").split("\r\n")[0].split("\t")


def test_a_dos_title_s_shortcut_goes_in_the_dos_games_folder(tmp_path):
    cols = _first_launch_line(_spec(tmp_path, lib="DOS-DarkForces", title="Dark Forces",
                                    icon_name="DARKFRC.ICO"))
    assert cols == ["Play Dark Forces.bat", "Dark Forces", "DARKFRC.ICO", "DOS Games"]


def test_a_flight_sim_stays_on_the_desktop(tmp_path):
    cols = _first_launch_line(_spec(tmp_path))
    assert cols == ["Play Falcon 3.0.bat", "Falcon 3.0", "FALCON3.ICO"]


@pytest.mark.parametrize("folder,cols", [("", 3), ("Sims", 4)])
def test_the_spec_can_override_the_folder(tmp_path, folder, cols):
    lib = "DOS-Doom" if folder == "" else "Flight-Falcon3"
    got = _first_launch_line(_spec(tmp_path, lib=lib, desktop_folder=folder))
    assert len(got) == cols and (cols == 3 or got[3] == folder)


@pytest.mark.parametrize("bad", ["a\\b", "x/y", "..", "Games.", " Games", "C:", "a" * 65])
def test_an_unusable_folder_name_stops_the_build(tmp_path, bad):
    with pytest.raises(AssertionError):
        sw.generated(_spec(tmp_path, lib="DOS-Doom", desktop_folder=bad, source_label="stage"), 0)


def test_the_validator_and_the_agent_agree_on_folder_names():
    """The validator's rule is the agent's ds_folder_ok - same cases as
    tests/native/test_desk_folders.c."""
    vspec = importlib.util.spec_from_file_location(
        "vsl", os.path.join(REPO, "scripts", "validate-staged-library.py"))
    vsl = importlib.util.module_from_spec(vspec)
    vspec.loader.exec_module(vsl)
    for ok in ("DOS Games", "DOS Flight Sims", "x" * 64):
        assert vsl.desktop_folder_ok(ok), ok
    for bad in ("", "a\\b", "a/b", "..", ".h", "G.", " G", "G ", "C:", "W?", "a\tb", "x" * 65):
        assert not vsl.desktop_folder_ok(bad), bad
    src = open(os.path.join(REPO, "agent", "shared", "deskset.h")).read()
    assert "#define DS_FOLDER_MAX   %d" % vsl.DESKTOP_FOLDER_MAX in src


def test_the_spec_rebuilt_from_a_dos_title_keeps_its_folder(tmp_path):
    tree = tmp_path / "stage"
    tree.mkdir()
    (tree / "DARK.EXE").write_bytes(b"MZ")
    for folder in (None, "", "Shooters"):
        kw = {} if folder is None else {"desktop_folder": folder}
        t = _spec(tmp_path, lib="DOS-DarkForces", title="Dark Forces", tree=str(tree),
                  launch=["DARK.EXE"], icon_name="DARKFRC.ICO", **kw)
        sub = tmp_path / ("s%s" % folder)
        sub.mkdir()
        lib_root, root = _staged(sub, t)
        back = sfl.one(root)
        assert sw.desktop_folder(back) == sw.desktop_folder(t)
        wrote, rec = _recorder()
        assert sw.update(back, rec, lib_root=lib_root) == [], wrote


def test_dark_forces_is_in_the_spec_as_the_hard_disk_build():
    spec_ = json.load(open(os.path.join(REPO, "scripts", "dosgames", "specs", "win9x-dos.json")))
    df = [t for t in spec_ if t["lib"] == "DOS-DarkForces"]
    assert len(df) == 1, "Dark Forces is the user's first DOS title (2026-12-15)"
    df = df[0]
    assert df["launch"] == ["DARK.EXE"]
    assert "(Rev1)" in df["source_label"], "the CD build stops at CD-ROM ACCESS ERROR from a hard disk"
    assert sw.desktop_folder(df) == "DOS Games"
    assert sw.icon_file_name(df) == "DARKFRC.ICO"


def test_make_icon_writes_an_icon_windows_98_can_draw(tmp_path):
    from PIL import Image
    mspec = importlib.util.spec_from_file_location(
        "make_icon", os.path.join(REPO, "scripts", "dosgames", "make_icon.py"))
    mi = importlib.util.module_from_spec(mspec)
    mspec.loader.exec_module(mi)
    pic = Image.new("RGB", (320, 200), (0, 0, 0))
    for x in range(100, 220):
        for y in range(60, 140):
            pic.putpixel((x, y), (230, 190, 40))
    data = mi.build_ico(mi.square(pic, (90, 50, 230, 150)))
    p = tmp_path / "GAME.ICO"
    p.write_bytes(data)
    assert sw.icon_problem(str(p)) is None
    count = struct.unpack_from("<H", data, 4)[0]
    assert count == 3
    for i in range(count):
        w, h, _c, _r, _p, bpp, size, off = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        assert bpp == 8 and w == h and w in (48, 32, 16)
        assert struct.unpack_from("<H", data, off + 14)[0] == 8, "BMP entry, 8-bit"
        assert off + size <= len(data)


def test_game_data_may_use_parentheses_but_generated_names_may_not():
    """Tyrian's level graphics are SHAPES).DAT - legal DOS 8.3 - and the stager
    refused the whole title (2026-12-15). Parentheses stay banned where WE
    choose the name or a shell parses it (icon names, launch lines)."""
    assert sw.is_83_data("SHAPES).DAT") and sw.is_83_data("DATA/SHAPES(.DAT")
    assert not sw.is_83("SHAPES).DAT")
    assert not sw.is_83_data("LONGNAME12.DAT") and not sw.is_83_data("A.LONG")
    with pytest.raises(AssertionError):
        sw.icon_file_name({"lib": "DOS-X", "icon_name": "A(B).ICO"})


# --- EMS-only titles play in a Win98 DOS box, not real DOS (2026-12-15) --------

# Each went real_dos on a DOSBox ems=false model of .243's DOS box and was
# measured in the w98dx7 clone instead: Windows gives every DOS box EMS with no
# EMM386 (MEM /C on the BASE boot entry: Total EMS 64M) and answers the DOS
# mouse calls itself. Real DOS on .243 has no mouse at all (USB, no legacy
# support - CuteMouse 'device not found'), and both are mouse-driven, so as
# real-DOS titles they would start and could not be played.
EMS_ONLY_IN_A_DOS_BOX = {
    # lib: (launcher, game exe, facts its notes must keep)
    "DOS-MasterOfOrion": ("Play Master of Orion.bat", "ORION.EXE",
                          ("Total EMS 64M", "mouse=*vmouse", "NO DOS mouse driver", "Mentar")),
    "DOS-UltimaUnderworld": ("Play Ultima Underworld - The Stygian Abyss.bat", "UW.EXE",
                             ("Total EMS 64M", "NO DOS mouse driver", "You see a sack.")),
}


@pytest.mark.parametrize("lib", sorted(EMS_ONLY_IN_A_DOS_BOX))
def test_an_ems_only_title_runs_in_a_win98_dos_box_where_windows_gives_ems_and_the_mouse(tmp_path, lib):
    """MOO1 reached STARMAP.EXE's galaxy and UW1 the Abyss ('You see a sack.')
    from the generated DOS-box shortcut, full screen, by mouse clicks - with NO
    DOS mouse driver loaded, which is .243's case."""
    bat, exe, facts = EMS_ONLY_IN_A_DOS_BOX[lib]
    t = dict(_spec_title(lib))
    assert not t.get("real_dos"), "real DOS on .243 has no mouse; a Win98 DOS box has EMS and Windows' mouse"
    assert t["launch"] == [exe]
    for fact in facts + ("NOT yet seen on .243",):
        assert fact in t["notes"], fact
    (tmp_path / "GAME.ICO").write_bytes(_ico(8))
    t["icon"] = str(tmp_path / "GAME.ICO")
    files = sw.generated(t, 0)
    assert not {"RDGAME.BAT", "RDHOOK.TXT", "MENUDEF9.EXE"} & set(files)
    assert _cmds(files[bat]) == ["@echo off", exe, "cls"]
    assert "REAL DOS ONLY" not in json.loads(files["requires.json"])["notes"]


@_share
@pytest.mark.parametrize("lib", sorted(EMS_ONLY_IN_A_DOS_BOX))
def test_the_staged_ems_only_title_carries_no_real_dos_files(lib):
    """retree took them out of the library. GAMESYNC never deletes, so a box
    that synced the real-DOS build keeps them - harmless, since only that
    build's launcher ever called them."""
    bat, exe, _facts = EMS_ONLY_IN_A_DOS_BOX[lib]
    names = {n.upper() for n in os.listdir(os.path.join(LIB, lib))}
    assert not {"RDGAME.BAT", "RDHOOK.TXT", "MENUDEF9.EXE"} & names, \
        "run stage_win9x_dos.py --update --only %s --retree <its tree>" % lib
    assert _cmds(open(_ci(LIB, "%s/%s" % (lib, bat)), "rb").read()) == ["@echo off", exe, "cls"]


# A title a Win98 DOS box REFUSES keeps its real-DOS route - each one run there
# in the w98dx7 clone on 2026-12-15, with what it printed. Pacific Strike wants
# VCPI; Privateer and Righteous Fire (Origin's JEMM, like Pacific Strike) get
# no answer from Windows' EMS; the EA/Jane's two check for Windows and quit.
REFUSED_BY_A_WIN98_DOS_BOX = {
    # lib: (its real_dos route, what it printed in the DOS box)
    "Flight-PacificStrike": ({"dir": "PSTRIKE", "ems": True}, "EMS driver is not VCPI compliant."),
    "Flight-Privateer": ({"dir": "PRIVATER"}, "Protected mode driver is not responding to EMS function calls."),
    "Flight-RighteousFire": ({"dir": "PRIVRF"}, "Protected mode driver is not responding to EMS function calls."),
    "Flight-USNF": ({"dir": "USNF"}, "Marine Fighters cannot run under Windows."),
    "Flight-JanesATF": ({"dir": "ATF"}, "Advanced Tactical Fighters cannot run under Windows."),
}


@pytest.mark.parametrize("lib", sorted(REFUSED_BY_A_WIN98_DOS_BOX))
def test_a_title_a_win98_dos_box_refuses_keeps_its_real_dos_route(lib):
    """The counterpart of the EMS-only pair above: these were measured in the
    DOS box too, and refused there, so real DOS is right for them - only its
    missing mouse on .243 is not (a PS/2 mouse in .243's port would give real
    DOS one)."""
    route, said = REFUSED_BY_A_WIN98_DOS_BOX[lib]
    t = _spec_title(lib)
    assert t["real_dos"] == route
    assert said in t["notes"]
    assert "CANNOT run it (measured 2026-12-15" in t["notes"]


def test_a_real_dos_dos16m_cap_is_set_for_the_game_only(tmp_path):
    """DOS/4GW 1.97 reset .243 (128 MB) the moment Descent started in real DOS;
    the cap is the fix (CLAUDE.md, DALI). A real_dos title can carry it: set just
    before the game, cleared after, so the rest of real DOS never sees it. A
    title without one gets no DOS16M line at all."""
    t = _real_dos_title(tmp_path)
    assert not any("DOS16M" in c for c in _cmds(sw.rd_game_bat(t)))
    t["real_dos"]["dos16m"] = ":32M"
    cmds = _cmds(sw.rd_game_bat(t))
    g = cmds.index("PRIV.EXE")
    assert cmds[g - 1] == "set DOS16M=:32M" and cmds[g + 1] == "set DOS16M="
    t["real_dos"]["dos16m"] = ":32M & del C:\\AUTOEXEC.BAT"
    with pytest.raises(AssertionError):
        sw.rd_game_bat(t)
