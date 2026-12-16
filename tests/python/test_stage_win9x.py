"""scripts/fleet/stage-win9x.py - the Windows 9x lane of titles that also serve NT.

WHY (2026-10-01). .243 (Win98 SE, Pentium 166 non-MMX, Voodoo 2, Cirrus GD5436
with 1 MB, SB16 A220 I5 D1 H5) gets the same staged trees as the XP fleet, and
none of their cmd.exe launchers start under COMMAND.COM. Its launchers used to
be hand-written on the share with nothing in the repo to regenerate or check
them. These tests pin what was MEASURED on .243 and in the Win98 build VM:

* GLQuake over the 3dfx MiniGL runs at 640x480x16 and 800x600x16 and REFUSES
  512x384 ("Specified video mode not available") - so a Voodoo launcher may
  only ever ask for the two measured modes, at 16 bpp.
* DOS QUAKE.EXE stops at "MSCDEX not loaded ... press a key" without
  -nocdaudio and at "CENTER the joystick" without -nojoy, in a Win98 DOS box.
* A Win98 DOS box closes on exit only when its screen is empty: CLS after the
  game, not merely somewhere in the file.
* The Win98 shell stores the 8.3 alias of a shortcut's target in its PIF - the
  Win9x launchers are 8.3 names.
"""
import importlib.util
import io
import json
import os
import re
import sys
import zipfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FLEET = os.path.join(REPO, "scripts", "fleet")
sys.path.insert(0, FLEET)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


lm = _load("libmeta", os.path.join(FLEET, "libmeta.py"))
ls = _load("libsource", os.path.join(FLEET, "libsource.py"))
sw9 = _load("stage_win9x", os.path.join(FLEET, "stage-win9x.py"))
sf = _load("stage_fleetres", os.path.join(FLEET, "stage-fleetres.py"))

LIB = "/mnt/retro-share/Files/Games-Library"
_share = pytest.mark.skipif(not os.path.isdir(LIB),
                            reason="staged library not mounted at %s - the share "
                                   "side was NOT checked" % LIB)
NAME83 = re.compile(r"^[A-Z0-9_\-]{1,8}\.(BAT|EXE|COM)$")


def _cmds(text):
    """Executed lines (no REM, no @echo off)."""
    return [l.strip() for l in text.replace("\r\n", "\n").split("\n")
            if l.strip() and not l.strip().lower().startswith(("rem", "@echo"))]


# --- the COMMAND.COM dialect check fires (a check that never fires is a lie) --

GOOD = "@echo off\r\nrem fine\r\nGAME.EXE -x\r\ncls\r\n"


def test_a_clean_command_com_launcher_passes():
    assert lm.command_com_problems(GOOD) == []


@pytest.mark.parametrize("bad,why", [
    ("@echo off\r\ncd /d X\r\n", "cd /d"),
    ('@echo off\r\nstart "" GAME.EXE\r\n', 'start "title"'),
    ("@echo off\r\ncall %~dp0X.BAT\r\n", "%~"),
    ("@echo off\r\nif exist X (\r\n", "parenthesis"),
    ("@echo off\r\nrem a -> b\r\n", "REM"),
    ("@echo off\r\nrem see %windir%\r\n", "REM"),
    ("@echo off\r\nsetlocal\r\n", "setlocal"),
    ("@echo off\r\nGAME.EXE || X\r\n", "||"),
    ("@echo off\r\nGAME.EXE 2>nul\r\n", "2>"),
    ("@echo off\nGAME.EXE\n", "CR"),
    ("@echo off\r\nrem " + "x" * 130 + "\r\n", "bytes"),
])
def test_the_command_com_check_rejects(bad, why):
    probs = lm.command_com_problems(bad)
    assert probs and any(why.lower() in p.lower() for p in probs), probs


def test_the_nt_only_region_is_exempt_and_must_close():
    """Quake's and Hexen II's Voodoo launchers serve .243 AND a Voodoo 4/5 XP
    box: the reg.exe lines sit behind `if not exist ...reg.exe goto novsa`, which
    COMMAND.COM jumps over without parsing (measured working on .243)."""
    body = ("@echo off\r\nif not exist %windir%\\system32\\reg.exe goto novsa\r\n"
            'reg query "HKLM\\X" 2>nul | find /i "A&B" >nul\r\n'
            "rem (NT) only\r\n:novsa\r\ncls\r\n")
    assert lm.command_com_problems(body) == []
    unclosed = body.replace(":novsa\r\n", "")
    assert any("never closed" in p for p in lm.command_com_problems(unclosed))


# --- launch.txt and requires.json are MERGED, never templated ------------------

LAUNCH = ("Play Quake.bat\tQuake\tGLQUAKE.EXE\r\n"
          "Play Quake - Voodoo.bat\tQuake - 3dfx Voodoo\tVOODOO\\GLQUAKE.EXE\r\n"
          "Other.bat\tOther\tX.ICO\r\n"
          "#\r\n# a comment\r\n")


def test_set_launch_rows_replaces_in_place_drops_and_appends_above_comments():
    out = lm.set_launch_rows(LAUNCH, [("Q1V640.BAT", "Quake - 3dfx Voodoo", "V.EXE"),
                                     ("other.BAT", "Other 2", "Y.ICO")],
                             drop=["Play Quake - Voodoo.bat"], note=["#", "# note 1"])
    lines = out.split("\r\n")
    assert lines[:3] == ["Play Quake.bat\tQuake\tGLQUAKE.EXE",
                         "other.BAT\tOther 2\tY.ICO",
                         "Q1V640.BAT\tQuake - 3dfx Voodoo\tV.EXE"], lines
    assert "# a comment" in lines and lines[-3:] == ["#", "# note 1", ""]
    assert lm.set_launch_rows(out, [("Q1V640.BAT", "Quake - 3dfx Voodoo", "V.EXE"),
                                    ("other.BAT", "Other 2", "Y.ICO")],
                              drop=["Play Quake - Voodoo.bat"],
                              note=["#", "# note 1"]) == out, "not idempotent"


def test_launch_problems_catch_what_loses_a_shortcut():
    assert lm.launch_problems(LAUNCH) == []
    assert any("1023" in p for p in lm.launch_problems("#" * 1100 + "\r\nA.BAT\tA\tA.ICO\r\n"))
    assert lm.launch_problems("A (x).BAT\tA\tI.ICO\r\n")
    assert lm.launch_problems("A.BAT\tA: B\tI.ICO\r\n")
    assert lm.launch_problems("A.BAT\tA\r\n"), "no icon field"


REQ = json.dumps({"requirements_version": 3, "title": "T", "notes": "old.",
                  "shortcuts": {"Play T.bat": {"min_os": "win2k", "notes": "keep"},
                                "Gone.bat": {"max_os": "win9x"}}}, indent=2) + "\n"


def test_merge_requires_touches_only_what_it_is_told():
    out = lm.merge_requires(REQ, version=4, set_shortcuts={"NEW.BAT": {"max_os": "win9x"}},
                            patch_shortcuts={"play t.bat": {"cpu_features": ["cmov"]}},
                            drop_shortcuts=["gone.bat"], notes_add="New sentence.")
    doc = json.loads(out)
    assert doc["requirements_version"] == 4
    assert doc["shortcuts"] == {"Play T.bat": {"min_os": "win2k", "notes": "keep",
                                               "cpu_features": ["cmov"]},
                                "NEW.BAT": {"max_os": "win9x"}}
    assert doc["notes"] == "old. New sentence."
    again = lm.merge_requires(out, version=4, set_shortcuts={"NEW.BAT": {"max_os": "win9x"}},
                              patch_shortcuts={"play t.bat": {"cpu_features": ["cmov"]}},
                              drop_shortcuts=["gone.bat"], notes_add="New sentence.")
    assert again == out, "not idempotent"


def test_notes_add_takes_several_sentences_each_once():
    """HalfLife1 carries two notes (the Voodoo lane, then DirectX 7): a tuple
    appends each sentence once, keeps their order, and a re-run adds nothing."""
    out = lm.merge_requires(REQ, notes_add=("First.", "Second."))
    assert json.loads(out)["notes"] == "old. First. Second."
    assert lm.merge_requires(out, notes_add=("First.", "Second.")) == out
    # a sentence already present is not doubled when a new one joins it
    out2 = lm.merge_requires(out, notes_add=("First.", "Third."))
    assert json.loads(out2)["notes"] == "old. First. Second. Third."
    assert lm.merge_requires(REQ, notes_add="old.") == lm.merge_requires(REQ)


def test_half_life_brings_directx_7_for_the_voodoo_2():
    """The user, 2026-12-15: Half-Life must install the DirectX the box needs.
    The Voodoo 2's 3dfx 3.02.02 kit is a DirectX 7 driver - under 98 SE's 6.1a
    Direct3D offered only the RGB emulator (D3DPROBE, .243 and W98BUILD) - so
    the title asks for 7.0 from _redist\\DirectX7, not 6.1."""
    hl = sw9.TITLES["HalfLife1"]["requires"]
    assert hl["set_top"] == sw9.DX7_TOP
    assert sw9.DX7_TOP == {"min_directx": "4.07.00.0700", "directx_redist": "DirectX7"}
    notes = hl["notes"]
    assert isinstance(notes, tuple) and len(notes) == 2
    assert notes[0].startswith("WIN9X VOODOO LANE") and notes[1].startswith("DIRECTX 7")
    # the redist it names is the one the DirectX tests pin to that version
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "test_dxprereq", os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_dxprereq.py"))
    tdx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tdx)
    assert tdx.SHARE_REDISTS[sw9.DX7_TOP["directx_redist"]] == sw9.DX7_TOP["min_directx"]


# --- md5-pinned sources --------------------------------------------------------

def _zip(members):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return b.getvalue()


def test_a_source_is_refused_unless_it_is_the_pinned_file(tmp_path):
    lib = tmp_path / "Files" / "Games-Library" / "Title" / "Sub"
    lib.mkdir(parents=True)
    (lib / "FILE.EXE").write_bytes(b"MZ123")
    good = ls.md5(b"MZ123")
    assert ls.fetch({"lib": "title/sub/file.exe", "md5": good}, mnt=str(tmp_path)) == b"MZ123", \
        "lookup must be case-insensitive (a Windows tree)"
    with pytest.raises(ls.SourceError, match="not the pinned file"):
        ls.fetch({"lib": "Title/Sub/FILE.EXE", "md5": "0" * 32}, mnt=str(tmp_path))
    with pytest.raises(ls.SourceError, match="pin its md5"):
        ls.fetch({"lib": "Title/Sub/FILE.EXE"}, mnt=str(tmp_path))
    with pytest.raises(ls.SourceError, match="not on the share"):
        ls.fetch({"lib": "Title/NOPE.EXE", "md5": good}, mnt=str(tmp_path))


def test_a_zip_inside_a_zip_is_read(tmp_path):
    """TIE Fighter's dialog-free FRONT.OVL is crack.zip/FRONT.OVL inside the
    floppy-set zip - a member of a member."""
    inner = _zip({"FRONT.OVL": b"ovl-bytes"})
    outer = _zip({"crack.zip": inner, "tie.001": b"x"})
    d = tmp_path / "Files" / "Games"
    d.mkdir(parents=True)
    (d / "Tie.zip").write_bytes(outer)
    got = ls.fetch({"zip": "Files/Games/tie.zip", "member": "CRACK.ZIP/front.ovl",
                    "md5": ls.md5(b"ovl-bytes")}, mnt=str(tmp_path))
    assert got == b"ovl-bytes"


# --- Quake 1 --------------------------------------------------------------------

Q1 = sw9.TITLES["Quake1"]
Q1_BATS = {k: sw9.crlf(v) for k, v in Q1["bats"].items()}

# The executed lines of the 'Play Quake - Voodoo.bat' that ran on .243 (Voodoo 2)
# and redirected on .124 (V5 6000), 2026-09-28. Q1V640.BAT is that launcher with
# corrected comments - its behaviour must not change.
OLD_VOODOO_CMDS = [
    "if not exist VOODOO\\GLQUAKE.EXE goto notree",
    "if not exist %windir%\\system32\\reg.exe goto novsa",
    'reg query "HKLM\\SYSTEM\\CurrentControlSet\\Enum\\PCI" 2>nul | find /i "VEN_121A&DEV_0009" >nul',
    "if errorlevel 1 goto novsa",
    "echo This is a 3dfx Voodoo 4/5. The Voodoo 1/2 MiniGL cannot drive it, so",
    "echo Quake runs through the system OpenGL driver instead.",
    'call "Play Quake.bat"', "goto end", ":novsa",
    "if exist %windir%\\SYSTEM32\\GLIDE2X.DLL goto glide",
    "if exist %windir%\\SYSTEM\\GLIDE2X.DLL goto glide", "echo.",
    "echo  No 3dfx Glide driver is installed on this machine.",
    "echo  This shortcut is for a 3dfx Voodoo card - use Play Quake instead.",
    "echo.", "pause", "goto end", ":glide",
    "start /w VOODOO\\GLQUAKE.EXE -width 640 -height 480 -bpp 16",
    "if exist VOODOO\\DESKFIX9.EXE VOODOO\\DESKFIX9.EXE", "goto end", ":notree",
    "echo VOODOO\\GLQUAKE.EXE is missing - the Quake tree is incomplete.", "pause", ":end"]


def test_every_generated_win9x_launcher_is_command_com_dialect():
    for title, spec in sw9.TITLES.items():
        for rel, text in spec.get("bats", {}).items():
            assert lm.command_com_problems(sw9.crlf(text).encode("ascii")) == [], (title, rel)


def test_quake1_win9x_launchers_are_8_3_names():
    assert sorted(Q1_BATS) == ["Q1DOS.BAT", "Q1DOSM10.BAT", "Q1HIPD.BAT", "Q1HIPV.BAT",
                               "Q1ROGD.BAT", "Q1ROGV.BAT", "Q1V640.BAT", "Q1V800.BAT"]
    for name in Q1_BATS:
        assert NAME83.match(name), name


def test_q1v640_is_the_proven_voodoo_launcher_with_corrected_comments():
    assert _cmds(Q1_BATS["Q1V640.BAT"]) == OLD_VOODOO_CMDS
    assert "cannot hold" not in Q1_BATS["Q1V640.BAT"].split("800x600 with")[0][-200:], \
        "the wrong 'an 8 MB card cannot hold 800x600' reason must be gone"
    assert "Voodoo 1 has no 800x600" in Q1_BATS["Q1V640.BAT"]


def test_voodoo_launchers_ask_only_for_the_measured_modes():
    """.243's Voodoo 2: 640x480x16 and 800x600x16 run; 512x384 is refused."""
    seen = set()
    for name in ("Q1V640.BAT", "Q1V800.BAT"):
        for line in _cmds(Q1_BATS[name]):
            m = re.search(r"-width (\d+) -height (\d+) -bpp (\d+)", line)
            if m:
                seen.add(m.groups())
    assert seen == {("640", "480", "16"), ("800", "600", "16")}


@pytest.mark.parametrize("name,run", [
    ("Q1DOS.BAT", "QUAKE.EXE -nojoy -nocdaudio -winmem 16"),
    ("Q1DOSM10.BAT", "QUAKE.EXE -nojoy -nocdaudio -winmem 16 +vid_mode 10"),
])
def test_dos_launchers_skip_both_prompts_and_cls_after_the_game(name, run):
    cmds = _cmds(Q1_BATS[name])
    assert run in cmds, cmds
    i = cmds.index(run)
    assert cmds[i + 1] == "cls", "CLS must come straight after the game"


def test_quake1_rules_put_each_launcher_on_the_right_boxes():
    rules = Q1["requires"]["set"]
    assert rules["Q1V640.BAT"] == {"requires_capabilities": ["glide"]}, \
        "Q1V640 keeps reaching a Voodoo 4/5 NT box, which it redirects"
    assert rules["Q1V800.BAT"] == {"requires_capabilities": ["glide"], "max_os": "win9x"}
    assert rules["Q1DOS.BAT"] == {"max_os": "win9x"} == rules["Q1DOSM10.BAT"]
    for nt in ("Play Quake.bat", "Play Quake - Software.bat"):
        assert rules[nt]["min_os"] == "win2k", "cmd.exe dialect: never on Win9x"
    assert set(Q1["requires"]["drop"]) == {"Play Quake - Voodoo.bat", "Play Quake - DOS.bat"}, \
        "a rule for a target launch.txt no longer has FAILS gamegate lint"


def test_quake1_launch_rows_keep_line0_and_the_old_display_names():
    rows = Q1["launch"]["rows"]
    assert rows[0] == ("Play Quake.bat", "Quake", "GLQUAKE.EXE"), \
        "stage-fleetres.py pins line 0 (launch_txt_line0)"
    disp = {r[0]: r[1] for r in rows}
    assert disp["Q1V640.BAT"] == "Quake - 3dfx Voodoo"
    assert disp["Q1DOS.BAT"] == "Quake - DOS", \
        "same display name = the Win98 PIF is rewritten in place, not swept"
    fake = lm.set_launch_rows(LAUNCH, rows, Q1["launch"]["drop"], Q1["launch"]["note"])
    assert lm.launch_problems(fake) == []


# --- the runner -----------------------------------------------------------------

class _Rec:
    kind = "rec"

    def __init__(self):
        self.order = []

    def write_bytes(self, path, data):
        self.order.append(os.path.basename(path))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)


def _fake_lib(tmp_path):
    t = tmp_path / "Quake1"
    t.mkdir()
    (t / "launch.txt").write_bytes(LAUNCH.encode())
    (t / "requires.json").write_bytes(REQ.encode())
    return str(tmp_path)


def test_runner_writes_launch_txt_last_and_then_settles(tmp_path):
    lib = _fake_lib(tmp_path)
    rec = _Rec()
    r = sw9.Runner(lib, writer=rec, titles={"Quake1": Q1}).run()
    assert rec.order[-1] == "launch.txt", rec.order
    assert rec.order.index("requires.json") > rec.order.index("Q1V640.BAT")
    assert not r.problems
    rec2 = _Rec()
    r2 = sw9.Runner(lib, writer=rec2, titles={"Quake1": Q1}).run()
    assert rec2.order == [] and r2.current == len(rec.order), "a settled title writes nothing"
    chk = sw9.Runner(lib, check=True, writer=_Rec(), titles={"Quake1": Q1}).run()
    assert chk.problems == []


def test_runner_never_creates_a_title(tmp_path):
    rec = _Rec()
    r = sw9.Runner(str(tmp_path), writer=rec, titles={"Quake1": Q1}).run()
    assert rec.order == [] and r.problems == ["Quake1: not in the library"]


def test_runner_refuses_a_launcher_that_fails_the_dialect_check(tmp_path):
    lib = _fake_lib(tmp_path)
    bad = {"bats": {"BAD.BAT": "@echo off\ncd /d X\n"}}
    with pytest.raises(SystemExit, match="COMMAND.COM"):
        sw9.Runner(lib, writer=_Rec(), titles={"Quake1": bad}).run()


@_share
def test_the_share_is_what_the_generator_makes():
    r = sw9.Runner(LIB, check=True, writer=_Rec()).run()
    assert r.problems == [], ("the library differs from scripts/fleet/stage-win9x.py - "
                              "run it (or fix the generator, never the share): %s" % r.problems)


def test_quake1_mission_packs():
    """Scourge of Armagon and Dissolution of Eternity (2026-10-01): the packs'
    data from the share's TOSEC zips, md5-pinned; each pack gets a Win9x Voodoo
    and a DOS launcher (the -hipnotic / -rogue switch both engines carry) and
    an NT GLQuake launcher from stage-fleetres.py, whose rule it shares."""
    copies = Q1["copies"]
    assert copies["HIPNOTIC/PAK0.PAK"]["md5"] == "0ab83681aaf841c4320269e02941a14a"
    assert copies["ROGUE/PAK0.PAK"]["md5"] == "c38a4e04219c317cd1b02f386bdfe11f"
    assert copies["QROGUE.ICO"]["md5"] == "6fcc4d5491eb6ce40a81d6cdcda74c28"
    for switch, folder, name, vbat, dbat in sw9.Q1_PACKS:
        v, d = Q1_BATS[vbat], Q1_BATS[dbat]
        assert "start /w VOODOO\\GLQUAKE.EXE -%s -width 640 -height 480 -bpp 16" % switch in v
        assert "QUAKE.EXE -%s -nojoy -nocdaudio -winmem 16" % switch in d
        lines = d.replace("\r\n", "\n").split("\n")
        assert lines[lines.index("QUAKE.EXE -%s -nojoy -nocdaudio -winmem 16" % switch) + 2] == "cls"
        for bat in (v, d):
            assert "if not exist %s\\PAK0.PAK goto notree" % folder in bat
        rules = Q1["requires"]["set"]
        assert rules[vbat] == {"requires_capabilities": ["glide"], "max_os": "win9x"}
        assert rules[dbat] == {"max_os": "win9x"}
        nt = "Play Quake - %s.bat" % name
        assert rules[nt] == rules["Play Quake.bat"]
        rows = {r[0]: r for r in Q1["launch"]["rows"]}
        assert nt in rows and vbat in rows and dbat in rows
    assert Q1["requires"]["set_top"]["disk_mb"] >= 200


def test_new_voodoo2_titles_keep_what_the_vm_proved():
    """WCProphecy, DieByTheSword and RogueSquadron (2026-10-01) were each proven
    in the W98BUILD VM with these exact values - and every path in their
    install.reg is RELATIVE to the folder the .bat starts the game in, so one
    staged file serves C:\\GAMES (the VM) and E:\\GAMES (.243)."""
    t = sw9.TITLES
    for name in ("WCProphecy", "DieByTheSword", "RogueSquadron"):
        spec = t[name]
        assert spec["requires"]["set_top"]["max_os"] == "win9x"
        for bat, text in spec["bats"].items():
            assert lm.command_com_problems(sw9.crlf(text).encode("ascii")) == [], (name, bat)
            assert spec["requires"]["set"][bat] == sw9.GLIDE_RULE
        assert not re.search(r'"[A-Z]:\\\\', spec["files"]["install.reg"]), \
            "%s: an absolute drive path in install.reg breaks .243's E:\\GAMES" % name

    dbts = t["DieByTheSword"]
    reg = dbts["files"]["install.reg"]
    # windie.exe builds SrcPath + "\data\" - "." works from the launcher's folder
    assert reg.count('"SrcPath"="."') == 2
    assert '"RL_DLL_NAME"="RL3DFX.DLL"' in reg      # no 3D-hardware dialog
    assert "start /w WINDIE.EXE -3dfx -nocd" in dbts["bats"]["DBTS.BAT"]

    rs = t["RogueSquadron"]
    reg = rs["files"]["install.reg"]
    # ROGUE.EXE checks CD Path + "\rogue\data\out\data.dat": CD Path is the
    # folder ABOVE ROGUE, which the .bat makes the current directory
    assert '"CD Path"=".."' in reg and '"Install Path"="."' in reg
    assert '"Driver"="GLIDE"' in reg and '"VDEVICE"="Voodoo (Glide)"' in reg
    lines = _cmds(rs["bats"]["ROGUESQ.BAT"])
    i = lines.index("cd ROGUE")
    assert lines[i + 1] == 'start /w "Rogue Squadron.EXE"' and lines[i + 2] == "cd .."
    assert rs["launch"]["rows"][0][2] == "ROGUESQ.ICO"


# --- the Voodoo 2 release-era titles (2026-12-15) ------------------------------

ERA_DISC = {"Motorhead": ("MOTORV.BAT", "_DISC\\MOTORHD.CUE"),
            "NeedForSpeed2SE": ("NFS2V.BAT", "_DISC\\NFSIISE.CUE"),
            "PODGold": ("PODV.BAT", "_DISC\\PODGOLD.CUE"),
            "Starsiege": ("SSV.BAT", "_DISC\\STARSIEG.ISO"),
            "Incoming": ("INCOMV.BAT", "_DISC\\INCOMING.CUE"),
            "ReVolt": ("REVOLTV.BAT", "_DISC\\REVOLT.CUE"),
            "MidtownMadness": ("MIDTOWNV.BAT", "_DISC\\MIDTOWN.CUE")}
GDIR_CMDS = [l for l in sw9.GDIR_LINES if not l.startswith("rem")]


def test_gdir_is_the_prompt_idiom_the_vm_measured():
    """COMMAND.COM has no %~dp0. PROMPT $p printed by a child shell is the
    current folder; $_ ends the line, so GDIR2.BAT is one `set GDIR=...` line.
    Measured in the Win98 VM 2026-12-15: GDIR=C:\\GTITLE\\Starsiege - the LONG
    name (advpack's %01% for the same folder is the 8.3 C:\\GTITLE\\STARSI~1)."""
    assert GDIR_CMDS == ["echo @prompt set GDIR=$p$_> %TEMP%\\GDIR1.BAT",
                         "%COMSPEC% /c %TEMP%\\GDIR1.BAT> %TEMP%\\GDIR2.BAT",
                         "call %TEMP%\\GDIR2.BAT",
                         "del %TEMP%\\GDIR1.BAT",
                         "del %TEMP%\\GDIR2.BAT"]


@pytest.mark.parametrize("name", sorted(ERA_DISC))
def test_disc_titles_mount_the_image_in_their_own_folder(name):
    """.243 keeps its games on E:\\GAMES, the build VM on C:\\GAMES, and a
    launcher is copied byte-identically to both - so the image path is read at
    run time, never written into the .bat."""
    bat, disc = ERA_DISC[name]
    spec = sw9.TITLES[name]
    text = spec["bats"][bat]
    lines = _cmds(text)
    i = lines.index(GDIR_CMDS[0])
    assert lines[i:i + len(GDIR_CMDS)] == GDIR_CMDS
    assert lines[i + len(GDIR_CMDS)] == "set DISC=%GDIR%\\" + disc
    assert not re.search(r"[A-Z]:\\GAMES", text, re.I), "a GamesDir path baked into %s" % bat
    # COMMAND.COM runs a batch line of at most 127 characters AFTER expansion:
    # GDIR is the long name, so measure every line with .243's longest folder
    for line in lines:
        x = line.replace("%GDIR%", "E:\\GAMES\\" + name).replace("%DISC%", "E:\\GAMES\\%s\\%s" % (name, disc))
        assert len(x) <= 127, (bat, len(x), x)
    mount = "C:\\PROGRA~1\\D-TOOLS\\DAEMON.EXE -mount 0,%DISC%"
    m = [j for j, l in enumerate(lines) if l.endswith(mount)]
    assert m and m[0] > i, "the mount must come after GDIR is set"
    # a missing mounter is said out loud, and the game still starts
    assert any("MOUNT FAILED" in l for l in lines)
    # disc_mount = a mounter is installed (DAEMON Tools 3.47 on .243): without one
    # the shortcut is withheld and the log names the remedy (CLAUDE.md, capabilities)
    assert spec["requires"]["set"][bat] == {"requires_capabilities": ["glide", "disc_mount"],
                                            "max_os": "win9x"}
    assert spec["launch"]["rows"][0][0] == bat and NAME83.match(bat)


def test_starsiege_writes_its_registry_path_through_advpack():
    """A Starsiege mission page-faults without HKLM SOFTWARE Dynamix Starsiege
    Path. Three ways to write it from a Win98 .bat were measured in the VM:
    regedit silently drops a REG_SZ with single backslashes (key made, values
    not); setupapi's InstallHinfSection gives %01% = C:\\WINDOWS\\OPTIONS\\CABS
    and returns before it has run; advpack's LaunchINFSection under start /w,
    with AdvancedINF=2.5, waits, shows nothing, and gives %01% = the INF's own
    folder. Only the last is right."""
    ss = sw9.TITLES["Starsiege"]
    inf = ss["files"]["SSPATH.INF"].splitlines()
    assert inf[inf.index("[Version]"):inf.index("[Version]") + 3] == [
        "[Version]", 'Signature="$CHICAGO$"', "AdvancedINF=2.5"]
    assert 'HKLM,"SOFTWARE\\Dynamix\\Starsiege","Path",,"%01%"' in inf
    assert not any(re.search(r"[A-Z]:\\", l) for l in inf if not l.startswith(";"))
    lines = _cmds(ss["bats"]["SSV.BAT"])
    run = "start /w rundll32.exe advpack.dll,LaunchINFSection %GDIR%\\SSPATH.INF,DefaultInstall,1"
    assert lines.index(GDIR_CMDS[2]) < lines.index(run) < lines.index("start /w Starsiege.exe")
    assert "install.reg" not in ss.get("files", {}), "regedit cannot write this value on Win98"


def test_nfs3_and_turok2_keep_what_the_vm_proved():
    """Need for Speed III (Hot Pursuit, Modern Patch tree) and Turok 2's
    multiplayer exe each rendered on the Voodoo 2 in the P166 W98BUILD VM
    through these launchers (2026-12-15)."""
    nfs3 = sw9.TITLES["NeedForSpeed3"]
    assert "start /w nfs3.exe" in _cmds(nfs3["bats"]["NFS3V.BAT"])
    assert nfs3["requires"]["set"]["NFS3V.BAT"] == sw9.GLIDE_RULE
    assert nfs3["requires"]["set_top"]["max_os"] == "win9x"
    assert nfs3["launch"]["rows"] == [("NFS3V.BAT", "Need for Speed III - 3dfx Voodoo", "NFS3HP.ICO")]

    t2 = sw9.TITLES["Turok2"]
    lines = _cmds(t2["bats"]["T2MPV.BAT"])
    # the Voodoo settings go in before the exe reads them
    assert lines.index("if exist T2V9X.NED copy T2V9X.NED Data\\config.ned > NUL") < \
        lines.index("start /w Turok2MPEnglish.exe")
    assert t2["requires"]["set"]["T2MPV.BAT"] == sw9.GLIDE_RULE
    # the title-level GPU floor would keep the whole tree off a Voodoo 2 box,
    # so it moved onto the NT shortcuts that need it (SCHEMA rule 6)
    assert set(t2["requires"]["drop_top"]) == {"gpu_feature_level", "min_vram_mb"}
    for nt in ("Play Turok 2.bat", "Play Turok 2 - Multiplayer.bat", "Join Turok 2 - LAN.bat"):
        assert t2["requires"]["patch"][nt]["min_os"] == "win2k"


def test_mots_reaches_the_voodoo_2_through_direct3d_under_directx_7():
    """Mysteries of the Sith has no Glide; its 3D is Direct3D. Under 98 SE's 6.1a
    the 3dfx 3.02.02 kit offers no Direct3D device at all; under DirectX 7 the
    game's Setup lists '[HW:3D] Voodoo2 DirectX 7 Driver' + '[HW] Direct3D HAL'
    and level 1 rendered fullscreen at 640x480x16 in the P166 VM (2026-12-15).
    What it saved at a clean Quit - HKLM, not HKCU - goes in MOTSPATH.INF, so the
    first launch on a Voodoo 2 box is already accelerated."""
    mots = sw9.TITLES["JediKnightMotS"]
    # the title floor decides whether the tree is copied at all: the library's 200
    # MHz kept MotS off the P166 it was proven on - README.TXT's Pentium 133 is the
    # title's, and the 200 stays on the XP launcher (gamegate SCHEMA rule 6)
    assert mots["requires"]["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=133)
    # ...in the rule stage-fleetres.py owns: a patch from here was undone by its next run
    assert "patch" not in mots["requires"]
    assert sf.TITLES["JediKnightMotS"]["requires"]["set"] == {
        "Play Mysteries of the Sith.bat": {"min_os": "win2k", "min_cpu_mhz": 200}}
    assert mots["requires"]["set"]["MOTSV.BAT"] == sw9.GLIDE_RULE
    inf = mots["files"]["MOTSPATH.INF"].splitlines()
    key = 'HKLM,"SOFTWARE\\LucasArts Entertainment Company LLC\\Mysteries of the Sith\\v1.0",'
    want = {
        # JKM.EXE formats "%sGAMEDATA\RESOURCE\%s": CD Path keeps its trailing backslash
        '"CD Path",,"%01%\\Resource\\"', '"InstallType",,"Full"', '"InstallData",,"%01%"',
        '"viewSize",1,0a,00,00,00',
        '"b3DAccel",1,01,00,00,00',
        # the DirectDraw driver the kit's VOODOO2.INF registers - the same on every box
        # with that kit: hardware\DirectDrawDrivers\472BEA00-40DF-11D1-A9DF-006097C2EDB2
        '"displayDeviceGUID",1,00,ea,2b,47,df,40,d1,11,a9,df,00,60,97,c2,ed,b2',
        # IID_IDirect3DHALDevice {84E63DE0-46AA-11CF-816F-0000C020156E}
        '"3DDeviceGUID",1,e0,3d,e6,84,aa,46,cf,11,81,6f,00,00,c0,20,15,6e',
        # the third mode listed: 512x384, 640x400, 640x480 (16 bpp)
        '"displayMode",1,02,00,00,00'}
    got = {l[len(key):] for l in inf if l.startswith(key)}
    assert got == want
    assert inf[inf.index("[Version]") + 2] == "AdvancedINF=2.5"
    lines = _cmds(mots["bats"]["MOTSV.BAT"])
    run = "start /w rundll32.exe advpack.dll,LaunchINFSection %GDIR%\\MOTSPATH.INF,DefaultInstall,1"
    assert lines.index(GDIR_CMDS[2]) < lines.index(run) < lines.index("start /w JKM.EXE")
    assert mots["launch"]["rows"] == [("MOTSV.BAT", "Mysteries of the Sith - 3dfx Voodoo", "JKM.EXE")]


def test_jedi_knight_reaches_the_voodoo_2_through_direct3d_under_directx_7():
    """Jedi Knight is MotS's engine: under 98 SE's 6.1a JK.EXE hung inside
    DirectDrawEnumerate in the VM; under DirectX 7, purged, resynced and started from
    its desktop shortcut, level 1 ran at 640x480x16 on the Voodoo 2's Direct3D HAL
    (2026-12-15). Two things differ from MotS and are pinned here: the key has no
    'LLC' and no InstallData, and CD Path has NO trailing backslash - JK.EXE adds its
    own ("%s\\gamedata\\resource")."""
    jk = sw9.TITLES["JediKnightDF2"]
    assert jk["requires"]["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=90)
    assert "patch" not in jk["requires"]       # the XP launcher's rule is stage-fleetres.py's
    assert sf.TITLES["JediKnightDF2"]["requires"]["set"] == {
        "Play Jedi Knight.bat": {"min_os": "win2k", "min_cpu_mhz": 166}}
    assert jk["requires"]["set"]["JKV.BAT"] == sw9.GLIDE_RULE
    inf = jk["files"]["JKPATH.INF"].splitlines()
    key = 'HKLM,"SOFTWARE\\LucasArts Entertainment Company\\JediKnight\\v1.0",'
    got = {l[len(key):] for l in inf if l.startswith(key)}
    assert got == {
        '"CD Path",,"%01%\\Resource"', '"InstallType",,"Full"', '"viewSize",1,0a,00,00,00',
        '"b3DAccel",1,01,00,00,00',
        '"displayDeviceGUID",1,00,ea,2b,47,df,40,d1,11,a9,df,00,60,97,c2,ed,b2',
        '"3DDeviceGUID",1,e0,3d,e6,84,aa,46,cf,11,81,6f,00,00,c0,20,15,6e',
        '"displayMode",1,02,00,00,00'}
    # the display values are the very ones MotS proved - one engine, one kit
    mots = sw9.TITLES["JediKnightMotS"]["files"]["MOTSPATH.INF"]
    for v in ("b3DAccel", "displayDeviceGUID", "3DDeviceGUID", "displayMode"):
        line = next(l[len(key):] for l in inf if l.startswith(key) and '"%s"' % v in l)
        assert line in mots
    assert inf[inf.index("[Version]") + 2] == "AdvancedINF=2.5"
    lines = _cmds(jk["bats"]["JKV.BAT"])
    run = "start /w rundll32.exe advpack.dll,LaunchINFSection %GDIR%\\JKPATH.INF,DefaultInstall,1"
    assert lines.index(GDIR_CMDS[2]) < lines.index(run) < lines.index("start /w JK.EXE")
    assert jk["launch"]["rows"] == [("JKV.BAT", "Jedi Knight - 3dfx Voodoo", "JK.EXE")]


def test_thief_gold_reaches_the_voodoo_2_through_direct3d_under_directx_7():
    """The Dark Engine has no Glide - Direct3D, or its own software renderer when no
    3D device is found. Under DirectX 7, from its desktop shortcut, the training
    mission rendered at 640x480 on the Voodoo 2's Direct3D HAL (2026-12-15), and the
    engine picked that HAL by itself: THIEFV.BAT carries no d3d_driver_index line and
    no INF. A GDI capture of the 2D card showed the desktop while the Voodoo output
    showed the scene, which rules the software renderer out. The title floor is the
    published P166 WITH a 3D card; the library's 200 (the no-3D-card figure) moved to
    Play Thief Gold.bat - which is cmd.exe dialect, so NT only: on 98 at 165 MHz it
    was MARGINAL, deployed, and opened onto 'Invalid switch - /D'."""
    tg = sw9.TITLES["ThiefGold"]
    assert tg["requires"]["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=166)
    assert tg["requires"]["patch"] == {"Play Thief Gold.bat": {"min_os": "win2k", "min_cpu_mhz": 200}}
    assert tg["requires"]["set"]["THIEFV.BAT"] == sw9.GLIDE_RULE
    lines = _cmds(tg["bats"]["THIEFV.BAT"])
    assert "start /w THIEF.EXE" in lines
    assert not any("d3d_driver_index" in l.lower() for l in lines)
    assert "files" not in tg
    assert tg["launch"]["rows"] == [("THIEFV.BAT", "Thief Gold - 3dfx Voodoo", "THIEF.EXE")]



def test_rainbow_six_reaches_the_voodoo_2_through_direct3d_under_directx_7():
    """Rainbow Six (GOG 1.04) has no Glide - Direct3D or its software renderer.
    Under DirectX 7, from its desktop shortcut after a fresh test-library sync,
    the Shooting Range tutorial rendered at 640x480 on the Voodoo 2's HAL
    (2026-12-15), and the engine chose it alone: its first run wrote
    UsePrimaryDisplay=FALSE. A GDI capture of the 2D card held one colour while
    the Voodoo showed the range, so not the software renderer. install.reg names
    37 data paths under C:\\Games\\RainbowSix and 33 of the 34 paths compiled
    into the exe point at the CD, so R6PATH.INF (advpack, %01% = the INF's own
    folder) rewrites every one BEFORE each start; InstallationPath read back as
    C:\\GAMES\\RAINBO~1\\\\ in the VM."""
    r6 = sw9.TITLES["RainbowSix"]
    assert r6["requires"]["set_top"] == sw9.DX7_TOP
    assert r6["requires"]["set"]["R6V.BAT"] == sw9.GLIDE_RULE
    assert r6["requires"]["patch"] == {"Play Rainbow Six.bat": {"min_os": "win2k"}}
    lines = _cmds(r6["bats"]["R6V.BAT"])
    inf_line = "start /w rundll32.exe advpack.dll,LaunchINFSection %GDIR%\\R6PATH.INF,DefaultInstall,1"
    assert lines.index(inf_line) < lines.index("start /w RainbowSix.exe")
    assert lines.index("call %TEMP%\\GDIR2.BAT") < lines.index(inf_line), "GDIR must be known first"
    regs = [l for l in r6["files"]["R6PATH.INF"].splitlines() if l.startswith("HKLM,")]
    assert len(regs) == len(sw9.R6_PATHS) == 37
    assert all(',,"%01%\\' in l for l in regs)
    assert 'HKLM,"%s","InstallationPath",,"%%01%%\\\\"' % sw9.R6_KEY in regs, "GOG's double trailing backslash"
    assert r6["launch"]["rows"] == [("R6V.BAT", "Rainbow Six - 3dfx Voodoo", "RainbowSix.exe")]
    assert "UsePrimaryDisplay=FALSE" in r6["requires"]["notes"]
    assert "UNPROVEN" not in r6["requires"]["notes"]



def test_shogo_reaches_the_voodoo_2_through_direct3d_under_directx_7():
    """Shogo (LithTech 1, patch 2.2) has no Glide - Direct3D or soft.ren. Under
    DirectX 7, from its desktop shortcut after a fresh test-library sync and with
    NO disc mounted, the main menu and the first mission rendered at 640x480x16 on
    the Voodoo 2's HAL (2026-12-15): autoexec.cfg names no carddesc and LithTech
    took the Voodoo by itself - GDI saw an empty LithTech window. Client.exe needs
    no CD (only Shogo.exe checks), so the title-level disc_mount - which hid EVERY
    shortcut on a box with no mounter - moves to Play Shogo.bat alone; and the 200
    MHz software figure moves to the XP launchers so the P166 gets the tree."""
    sh = sw9.TITLES["Shogo"]
    req = sh["requires"]
    assert req["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=166)
    assert req["drop_top"] == ["requires_capabilities"]
    assert req["set"] == {"SHOGOV.BAT": sw9.GLIDE_RULE}
    assert req["patch"] == {
        "Play Shogo.bat": {"min_os": "win2k", "min_cpu_mhz": 200, "requires_capabilities": ["disc_mount"]},
        "Play Shogo - direct engine.bat": {"min_os": "win2k", "min_cpu_mhz": 200}}
    lines = _cmds(sh["bats"]["SHOGOV.BAT"])
    # LithTech -rez is LAST-WINS: CShell.dll v3 lives in SHOGOP3.REZ, so the chain is
    # the XP direct-engine launcher's, base archives first and newest patch last
    assert ("start /w Client.exe -rez shogo.rez -rez sound.rez -rez ShogoP.rez "
            "-rez ShogoP2.rez -rez ShogoP3.rez -rez ShogoP4.rez") in lines
    assert not any("shogo.exe" in l.lower() for l in lines), "Shogo.exe is the launcher that wants the CD"
    assert sh["launch"]["rows"] == [("SHOGOV.BAT", "Shogo - 3dfx Voodoo", "Shogo.exe")]
    assert "UNPROVEN" not in req["notes"] and "NO disc mounted" in req["notes"]


def test_tomb_raider_ii_reaches_the_voodoo_2_through_direct3d_under_directx_7():
    """Tomb Raider II (GOG) on the Voodoo 2's Direct3D HAL under DirectX 7, 640x480x16 at
    the engine's 30 fps cap (W98BUILD clone, 2026-12-15). Windows 98 refuses GOG's
    sound.dll (a Visual C++ 2008 winmm proxy: "expects a newer version of Windows"),
    and every function Tomb2.exe takes from it is a winmm export - so the staged exe's
    import is renamed back to WINMM.dll. That exe belongs on Win9x only, and so does
    the whole tree: max_os win9x at TITLE level. The renderer is HKCU; the launcher
    merges TR2V.REG before every start, so the game's setup dialog never opens."""
    tr = sw9.TITLES["TombRaider2"]
    req = tr["requires"]
    assert req["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=90, min_ram_mb=16, disk_mb=240, max_os="win9x")
    assert req["set"] == {"TR2V.BAT": sw9.GLIDE_RULE}
    lines = _cmds(tr["bats"]["TR2V.BAT"])
    assert lines.index("if exist TR2V.REG start /w regedit /s TR2V.REG") < lines.index("start /w Tomb2.exe")
    reg = tr["files"]["TR2V.REG"]
    assert reg.startswith("REGEDIT4\n"), "REGEDIT5 does nothing at all on Win9x"
    assert "[HKEY_CURRENT_USER\\Software\\Core Design\\Tomb Raider II\\System]" in reg
    # the Voodoo 2's DirectDraw device as VOODOO2.INF registers it, in the game's spelling
    assert '"PreferredDisplayAdapterGUID"="{472BEA00-40DF-11D1-A9DF006097C2EDB2}"' in reg
    for v in ('"RenderMode"=dword:00000002', '"FullScreen"=dword:00000001',
              '"FullScreenWidth"=dword:00000280', '"FullScreenHeight"=dword:000001e0',
              '"FullScreenBPP"=dword:00000010'):
        assert v in reg, v
    assert tr["launch"]["rows"] == [("TR2V.BAT", "Tomb Raider II - 3dfx Voodoo", "Tomb2.exe")]


def test_tomb_raider_iii_reaches_the_voodoo_2_through_direct3d_under_directx_7():
    """Tomb Raider III (GOG) keeps its renderer in config.txt beside tomb3.exe, never the
    registry: GOG ships DD 0 - the Primary Display Driver, the Cirrus, no 3D - and with
    that file tomb3.exe exits in 6 s with no window and no message. The staged tree
    carries the config.txt the game itself wrote after its setup picked the Voodoo 2
    (DD 1, D3D 1, VM 2, MMX 0), and 640x480x16 ran at the engine's 30 fps cap on the
    non-MMX P54C (W98BUILD clone, 2026-12-15). DD and VM are list positions, so the
    tree is Win9x-only at TITLE level: an XP box lists other devices."""
    tr = sw9.TITLES["TombRaider3"]
    req = tr["requires"]
    assert req["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=133, min_ram_mb=16, disk_mb=500, max_os="win9x")
    assert req["set"] == {"TR3V.BAT": sw9.GLIDE_RULE}
    lines = _cmds(tr["bats"]["TR3V.BAT"])
    assert "start /w tomb3.exe" in lines
    # the game rewrites config.txt at exit and keeps the player's keys there (USERKEY):
    # the launcher must not overwrite it, and the generator does not own it
    assert not any("config.txt" in l.lower() for l in lines)
    assert "config.txt" not in {k.lower() for k in tr.get("files", {})}
    assert tr["launch"]["rows"] == [("TR3V.BAT", "Tomb Raider III - 3dfx Voodoo", "tomb3.exe")]


def test_dungeon_keeper_gold_reaches_the_voodoo_2_with_no_disc():
    """Dungeon Keeper Gold's Direct3D build, keepd3d.exe, on the Voodoo 2's HAL under
    DirectX 7 (W98BUILD clone, 2026-12-15) with NO disc: its CD test only looks for
    INSTALL_PATH\\LDATA\\DKWIND00.DAT, so the disc's LDATA and LEVELS are in the tree
    and DKV.BAT writes keeper.cfg with this folder's ABSOLUTE path before every start
    (a relative .\\ passed the check before the intro and failed the one after it).
    Save\\ ships empty and GAMESYNC copies files, never an empty folder, so the
    launcher makes it. keepd3d.exe -fps divides by a zero frame time - never passed."""
    dk = sw9.TITLES["DungeonKeeperGold"]
    req = dk["requires"]
    assert req["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=150, min_ram_mb=16, disk_mb=180, max_os="win9x")
    assert req["set"] == {"DKV.BAT": sw9.GLIDE_RULE}
    lines = _cmds(dk["bats"]["DKV.BAT"])
    start = lines.index("start /w keepd3d.exe")
    assert lines.index("call %TEMP%\\GDIR2.BAT") < lines.index("echo INSTALL_PATH=%GDIR%\\> KEEPER.CFG") < start
    assert lines.index("if not exist SAVE\\NUL md SAVE") < start
    assert lines.index("if exist DKV.REG start /w regedit /s DKV.REG") < start
    assert not any("-fps" in l.lower() for l in lines)
    assert '"DeviceNumber"="0"' in dk["files"]["DKV.REG"] and dk["files"]["DKV.REG"].startswith("REGEDIT4\n")
    assert dk["launch"]["rows"] == [("DKV.BAT", "Dungeon Keeper Gold - 3dfx Voodoo", "keepd3d.exe")], \
        "deepd3d.exe (Deeper Dungeons) checks the CD's volume label - no row until DAEMON Tools"


def _mci_unit(lines, tmp):
    """The Default Drive value each MCI cdaudio .reg the launcher writes sets, in order."""
    return [l.split("=hex:")[1].split(",")[0] for l in lines
            if l.startswith('echo "Default Drive"=hex:') and l.endswith(">> %TEMP%\\" + tmp)]


def test_incoming_points_the_cd_audio_device_at_daemon_tools_for_the_run_only():
    """Incoming (Rage, 1998) checks its disc - "CD not present." - and plays its music
    through the MCI cdaudio device, which opens the drive HKLM ... mci\\cdaudio
    Default Drive names (a CD-drive INDEX, not a letter). .243 has a physical CD
    drive first, so DAEMON Tools is unit 1: the launcher points the device there for
    the run and back at 0 afterwards (the Kingpin pattern). The engine reads no
    registry and takes the Voodoo 2's Direct3D HAL by itself, 23-32 fps in-game in
    the P166 clone (h2, 2026-12-15) - so no install.reg."""
    inc = sw9.TITLES["Incoming"]
    req = inc["requires"]
    assert req["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=133, min_ram_mb=16, disk_mb=600, max_os="win9x")
    lines = _cmds(inc["bats"]["INCOMV.BAT"])
    start = lines.index("start /w incoming.exe")
    assert "set DTUNIT=1" in lines
    assert _mci_unit(lines, "INCCD.REG") == ["0%DTUNIT%", "00"]
    merges = [j for j, l in enumerate(lines) if l == "start /w %windir%\\REGEDIT.EXE /s %TEMP%\\INCCD.REG"]
    assert len(merges) == 2 and merges[0] < start < merges[1], "set for the run, put back after"
    assert inc["copies"]["_DISC/INCOMING.BIN"]["md5"] == "583d48ff993ecb18b39a873c8d0487ca"
    cue = inc["files"]["_DISC/INCOMING.CUE"]
    assert cue.startswith('FILE "INCOMING.BIN" BINARY') and cue.count("TRACK ") == 12
    assert "install.reg" not in inc["files"]
    assert inc["launch"]["rows"] == [("INCOMV.BAT", "Incoming - 3dfx Voodoo", "incoming.exe")]


def test_revolt_takes_the_voodoo_2_as_device_1_with_its_disc_mounted():
    """Re-Volt (Acclaim, 1999, v1.00): device 0 is the 2D card and stops at "No
    Zbuffer", so the launcher passes -device 1 and install.reg sets DrawDevice 1 and
    640x480x16. It looks for a CD labelled REVOLT on any drive: DAEMON Tools mounts
    the fifteen-track image (CD-audio music played through DT, r 0.99 against the
    disc). The best-lap and editor folders ship empty and GAMESYNC copies files,
    never an empty folder, so the launcher makes them. The setup asks for a P200;
    the P166 clone raced at 28-48 fps (h2, 2026-12-15)."""
    rv = sw9.TITLES["ReVolt"]
    req = rv["requires"]
    assert req["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=200, min_ram_mb=32, disk_mb=760, max_os="win9x")
    lines = _cmds(rv["bats"]["REVOLTV.BAT"])
    start = lines.index("start /w revolt.exe -device 1")
    for d in ("TIMES\\NORMAL", "TIMES\\REVERSE", "TIMES\\MIRROR", "EDITOR\\TDF"):
        assert lines.index("if not exist %s\\NUL md %s" % (d, d)) < start, d
    reg = rv["files"]["install.reg"]
    assert reg.startswith("REGEDIT4\n"), "REGEDIT5 does nothing at all on Win9x"
    assert "[HKEY_LOCAL_MACHINE\\SOFTWARE\\Acclaim\\Re-Volt\\1.0]" in reg
    for v in ('"DrawDevice"=dword:00000001', '"ScreenWidth"=dword:00000280',
              '"ScreenHeight"=dword:000001e0', '"ScreenBpp"=dword:00000010'):
        assert v in reg, v
    tracks = sorted(k for k in rv["copies"] if k.startswith("_DISC/"))
    assert tracks == ["_DISC/RV%02d.BIN" % n for n in range(1, 16)]
    assert all(re.fullmatch(r"[0-9a-f]{32}", rv["copies"][k]["md5"]) for k in tracks)
    assert rv["files"]["_DISC/REVOLT.CUE"].count("FILE ") == 15
    assert rv["launch"]["rows"] == [("REVOLTV.BAT", "Re-Volt - 3dfx Voodoo", "revolt.exe")]


def test_midtown_madness_runs_safedisc_off_a_daemon_tools_mount():
    """Midtown Madness (1999): SafeDisc 1 needs the disc, so DAEMON Tools mounts the
    sixteen-track image; the music is CD audio through MCI cdaudio, pointed at DT's
    unit for the run. The renderer lives in video.cfg (the Voodoo 2's DirectDraw
    GUID, 640x480): VIDEOV2.CFG is what the game's own detection wrote, copied in
    only when there is no video.cfg, so a player's later changes stay. A Quick Race
    ran at 26.6 fps in the P166 clone (h2, 2026-12-15), with DT's Auto insert
    notification OFF - otherwise the disc's menu holds the game's mutex."""
    mm = sw9.TITLES["MidtownMadness"]
    req = mm["requires"]
    assert req["set_top"] == dict(sw9.DX7_TOP, min_cpu_mhz=166, min_ram_mb=32, disk_mb=850, max_os="win9x")
    lines = _cmds(mm["bats"]["MIDTOWNV.BAT"])
    start = lines.index("start /w midtown.exe")
    assert lines.index("if not exist video.cfg copy VIDEOV2.CFG video.cfg > NUL") < start
    assert _mci_unit(lines, "MMCD.REG") == ["0%DTUNIT%", "00"]
    merges = [j for j, l in enumerate(lines) if l == "start /w %windir%\\REGEDIT.EXE /s %TEMP%\\MMCD.REG"]
    assert len(merges) == 2 and merges[0] < start < merges[1]
    reg = mm["files"]["install.reg"]
    assert reg.startswith("REGEDIT4\n")
    assert "[HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Microsoft Games\\Midtown Madness\\1.0]" in reg
    assert '"PID"' not in reg, "a Microsoft product ID carries the CD key's digits"
    tracks = sorted(k for k in mm["copies"] if k.startswith("_DISC/"))
    assert tracks == ["_DISC/MM%02d.BIN" % n for n in range(1, 17)]
    assert mm["files"]["_DISC/MIDTOWN.CUE"].count("FILE ") == 16
    assert mm["launch"]["rows"] == [("MIDTOWNV.BAT", "Midtown Madness - 3dfx Voodoo", "midtown.exe")]


def _rule_owners(req):
    """{launcher, lower case: [set|patch|drop]} - the launcher rules one generator writes."""
    out = {}
    for how in ("set", "patch", "drop"):
        v = req.get(how) or {}
        for name in (v if isinstance(v, (list, tuple)) else list(v)):
            out.setdefault(name.lower(), []).append(how)
    return out


def test_no_launcher_rule_is_written_by_two_generators():
    """stage-fleetres.py SETS the XP launcher rule of Jedi Knight and MotS whole;
    stage-win9x.py PATCHED a min_cpu_mhz into that same rule (2026-12-15, 16:56).
    Each run of one undid the other, and merge_requires stamps its caller's
    requirements_version, so stage-fleetres.py's 3 downgraded the file as well:
    the favourites rollout at 19:04 reverted both titles and no tool said so -
    test_the_share_is_what_the_generator_makes found it in the next suite run.
    One rule, one owner; and a title both write carries ONE version, or every
    run of either flips the gate's verdict-cache key."""
    shared = sorted(t for t in set(sw9.TITLES) & set(sf.TITLES)
                    if sw9.TITLES[t].get("requires") and sf.TITLES[t].get("requires"))
    assert {"JediKnightDF2", "JediKnightMotS"} <= set(shared)      # the case that bit
    for t in shared:
        a, b = sw9.TITLES[t]["requires"], sf.TITLES[t]["requires"]
        both = set(_rule_owners(a)) & set(_rule_owners(b))
        assert not both, "%s: %s written by stage-win9x.py AND stage-fleetres.py" % (t, sorted(both))
        tops = (set(a.get("set_top") or {}) | set(a.get("drop_top") or ())) & \
               (set(b.get("set_top") or {}) | set(b.get("drop_top") or ()))
        assert not tops, "%s: title-level %s written by both generators" % (t, sorted(tops))
        if a.get("version") is not None and b.get("version") is not None:
            assert a["version"] == b["version"], (
                "%s: stage-win9x.py stamps requirements_version %s and stage-fleetres.py %s"
                % (t, a["version"], b["version"]))


def test_every_patched_launcher_is_kept_off_win9x():
    """Every staged Play *.bat is cmd.exe dialect (cd /d, %~dp0) and Win9x runs
    COMMAND.COM. A title floor this generator moves onto such a launcher can be
    MARGINAL on the P166 - and MARGINAL deploys - so the patch itself must say NT,
    not rely on whatever the library happened to hold: Thief Gold's did not, and
    its icon on 98 opened onto 'Invalid switch - /D' (2026-12-15)."""
    for title, t in sw9.TITLES.items():
        for sc, rule in t.get("requires", {}).get("patch", {}).items():
            assert rule.get("min_os") == "win2k", (title, sc, rule)
