"""hlrun.py: Half-Life 1.1.0.8 timedemos on .243's Voodoo 2 (2026-12-22, Voodoo 2 lane,
voodoo-cleanroom/voodoo2/hlrun.py; design results/hl1222/DESIGN.md section 7.2).

What these pin, each measured in the XP build VM before .243 saw the runner
(results/hl1222/vm/experiments/):

- every game line of the matrix fits COMMAND.COM's 127-character batch line;
- the registry mode the runner writes is the one the staged Voodoo launcher's HLV9X.REG writes;
- v2hl.cfg runs timedemo and then hideconsole: with -toconsole the console stays half down for
  the whole demo otherwise (console_down_frame120.png), a cost no player sees;
- v2hl.cfg carries no quit and no bind: the engine execs valve\\config.cfg at the demo's
  serverinfo, whose unbindall drops any bind made before, and after the demo a bound F12 did
  nothing at the forced-up console (console_after_demo_f12_did_nothing.png). The runner types quit;
- the settings on record are the post-demo print (v2post.cfg): config.cfg changed brightness from
  0.0 to 1.0 at the serverinfo, so the pre-demo print is not what the demo ran with;
- no line of v2hl.cfg is long: a 307-character alias line was dropped without a word;
- snapshots land in the tree root, not valve\\;
- the registry restore never writes a key/serial value through a logged command and never deletes;
- a leftover Glide or MiniGL in the root is caught (one there changes every GoldSrc Voodoo launch).
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
STAGE = ROOT / "scripts" / "fleet" / "stage-win9x.py"


@pytest.fixture(scope="module")
def hl():
    sys.path.insert(0, str(V2))
    sys.path.insert(0, str(ROOT / "scripts" / "benchmarks"))
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("hlrun", V2 / "hlrun.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:  # pragma: no cover
        pytest.skip(f"hlrun.py does not import here ({e}) - NOT checked")
    return m


# ---- the game lines ---------------------------------------------------------------------------
ARMS = {
    "a 1.45": dict(renderer="gl", gldrv="3dfxgl.dll"),
    "b 1.48": dict(renderer="gl", gldrv="mgl148.dll"),
    "d d3d": dict(renderer="d3d"),
    "e soft": dict(renderer="soft"),
}


@pytest.mark.parametrize("arm", sorted(ARMS))
@pytest.mark.parametrize("nosound", [False, True])
@pytest.mark.parametrize("mode", [(640, 480), (800, 600)])
def test_every_game_line_fits_command_com(hl, arm, nosound, mode):
    kw = dict(ARMS[arm])
    args = hl.hl_args(kw.pop("renderer"), w=mode[0], h=mode[1], nosound=nosound, **kw)
    line = hl.game_line(args)
    assert len(line) <= 126, line
    # and run_bat (v2run's, unchanged) accepts it
    hl.run_bat(r"E:\GAMES\HalfLife1", hl.EXE, args, None, r"C:\V2\S", "", [("SSTV2_GAMMA", "1.000000")])


def test_the_gl_line_is_the_launchers_plus_the_runs_switches(hl):
    args = hl.hl_args("gl", "3dfxgl.dll", 640, 480, nosound=True)
    # the staged Voodoo launcher: hl.exe -nosierra -full -gl -gldrv 3dfxgl.dll -w 640 -h 480 -toconsole
    assert args.startswith("-nosierra -full -gl -gldrv 3dfxgl.dll -w 640 -h 480 -toconsole ")
    assert "-nocdaudio" in args and "-condebug" in args and "-nosound" in args
    assert args.endswith("+exec v2hl.cfg")


def test_a_bad_gldrv_or_renderer_is_refused(hl):
    with pytest.raises(ValueError):
        hl.hl_args("gl", "../x.dll")
    with pytest.raises(ValueError):
        hl.hl_args("gl", "toolongname.dll")
    with pytest.raises(ValueError):
        hl.hl_args("glide")


def test_gl_dll_still_refuses_the_games_own_names(hl, tmp_path):
    p = tmp_path / "x.dll"
    p.write_bytes(b"MZ" + bytes(64))
    for name in ("3dfxgl", "opengl32", "glide2x"):
        with pytest.raises(ValueError):
            hl.gl_dll_stage(name, str(p))
    assert hl.gl_dll_stage("mgl148", str(p))[0] == "mgl148.dll"


# ---- the registry -----------------------------------------------------------------------------
def test_the_mode_values_are_hlv9x_reg(hl):
    """the runner writes what the staged Voodoo launcher's HLV9X.REG writes (stage-win9x.HL_REG)"""
    spec = importlib.util.spec_from_file_location("stage_win9x", STAGE)
    st = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(st)
    except Exception as e:  # pragma: no cover
        pytest.skip(f"stage-win9x.py does not import here ({e}) - NOT checked")
    reg = st.HL_REG.replace("\r", "")
    vals = {}
    for line in reg.splitlines():
        if line.startswith('"') and "=dword:" in line:
            k, v = line.split("=dword:")
            vals[k.strip('"')] = int(v, 16)
    assert vals == hl.mode_values(640, 480, 16)


def test_parse_mode(hl):
    assert hl.parse_mode("640x480") == (640, 480, 16)
    assert hl.parse_mode("800x600x16") == (800, 600, 16)
    with pytest.raises(ValueError):
        hl.parse_mode("640*480")


BEFORE = {"Key": ("REG_SZ", "1234567890123"), "ScreenWidth": ("REG_DWORD", 640),
          "EngineDLL": ("REG_SZ", "hw.dll"), "User Token 2": ("REG_SZ", ""),
          "Blob": ("REG_BINARY", "00 01")}


def test_restore_plan_writes_what_changed(hl):
    after = dict(BEFORE, ScreenWidth=("REG_DWORD", 800), EngineDLL=("REG_SZ", "sw.dll"),
                 EngineD3DDevice=("REG_SZ", "Default"))
    writes, cannot, new = hl.reg_restore_plan(BEFORE, after)
    assert sorted(n for n, _, _ in writes) == ["EngineDLL", "ScreenWidth"]
    assert cannot == []
    assert new == ["EngineD3DDevice"]          # reported, never deleted


def test_restore_plan_never_writes_a_key_through_a_logged_command(hl):
    after = dict(BEFORE, Key=("REG_SZ", "9999999999999"), Blob=("REG_BINARY", "02"))
    after.pop("User Token 2")
    writes, cannot, _ = hl.reg_restore_plan(BEFORE, after)
    assert writes == []
    assert sorted(cannot) == ["Blob", "Key", "User Token 2"]
    with pytest.raises(ValueError):
        hl.regwrite_cmd("Key", "REG_SZ", "1234567890123")


def test_regwrite_is_five_tokens(hl):
    c = hl.regwrite_cmd("ScreenWidth", "REG_DWORD", 640)
    assert c == r"REGWRITE HKCU Software\Valve\Half-Life\Settings ScreenWidth REG_DWORD 640"
    assert hl.regwrite_cmd("EngineGLDriver", "REG_SZ", "3dfxgl.dll").split(" ")[3:] == \
        ["EngineGLDriver", "REG_SZ", "3dfxgl.dll"]


K = b"k" * 32          # a test key, so the tests never touch ~/.retro-fleet/hlrun-fp.key


def test_redacted_keeps_no_key_text_and_no_plain_hash(hl):
    """the repo is public: a 13-digit WON key's md5 falls to a brute force in minutes, so a secret
    value is kept only as a fingerprint keyed by a host-local secret"""
    import hashlib
    r = hl.redacted(BEFORE, key=K)
    assert r["Key"]["redacted"] and "data" not in r["Key"] and r["Key"]["len"] == 13
    assert "md5" not in r["Key"] and len(r["Key"]["fp"]) == 16
    text = json.dumps(r)
    assert "1234567890123" not in text
    assert hashlib.md5(b"1234567890123").hexdigest() not in text
    assert hl.redacted(BEFORE, key=b"j" * 32)["Key"]["fp"] != r["Key"]["fp"]    # keyed, not a hash
    assert r["ScreenWidth"]["data"] == 640


# ---- the cfgs ---------------------------------------------------------------------------------
def test_v2hl_cfg_runs_timedemo_then_hideconsole_and_never_quits(hl):
    t = hl.hl_cfg("v2hl1").decode("ascii")
    lines = [ln for ln in t.split("\r\n") if ln]
    assert lines[-2:] == ["timedemo v2hl1", "hideconsole"]
    assert not any(ln.split()[0] == "quit" for ln in lines if not ln.startswith("//"))
    assert not any(ln.startswith("bind") for ln in lines)
    assert all(len(ln) <= 200 for ln in lines)


def test_v2hl_cfg_shot_run(hl):
    t = hl.hl_cfg("v2hl1", shots=[120, 240, 360]).decode("ascii")
    lines = [ln for ln in t.split("\r\n") if ln]
    assert 'host_framerate "0.04"' in lines
    assert lines[-3:] == ["timedemo v2hl1", "hideconsole", "v2s1"]
    al = {ln.split()[1]: ln for ln in lines if ln.startswith("alias ")}
    assert al["v2s1"] == 'alias v2s1 "w100;w10;w10;snapshot;v2s2"'
    assert al["v2s3"].endswith('snapshot;echo V2HL_SHOTS_DONE"')
    assert all(len(ln) <= 200 for ln in lines)


def test_wait_words_count_frames(hl):
    for n in (1, 9, 10, 99, 100, 120, 1234):
        w = hl.wait_words(n)
        assert w.count("w100") * 100 + w.count("w10") * 10 + w.count("wait") == n


def test_cvars_with_quotes_or_separators_are_refused(hl):
    for bad in [("gamma", '1"'), ("gamma", "1;quit"), ("ga mma", "1"), ("gamma", " 1")]:
        with pytest.raises(ValueError):
            hl.hl_cfg("v2hl1", cvars=[bad])
    with pytest.raises(ValueError):
        hl.hl_cfg("../x")


def test_post_cfg_prints_the_cvars_again(hl):
    t = hl.post_cfg([("gl_dither", "0")]).decode("ascii")
    lines = [ln for ln in t.split("\r\n") if ln]
    assert lines[1] == "echo V2HL post" and lines[-1] == "echo V2HL post end"
    assert "gl_dump" in lines and "gl_dither" in lines and "brightness" in lines


def test_overrides_are_appended_to_config_cfg(hl):
    orig = b'unbindall\r\nbrightness "1.000000"\r\n'
    out = hl.config_with_overrides(orig, [("brightness", "0")])
    assert out.startswith(orig) and out.endswith(b'brightness "0"\r\n')
    assert hl.config_with_overrides(orig, []) == orig


# ---- the log ----------------------------------------------------------------------------------
LOG = """3587k surface cache
V2HL begin
Protocol version 45
Exe version 1.1.0.8
Exe build: 21:53:21 Sep 14 2001 (1786)
GL Vendor: 3Dfx Interactive Inc.
GL Renderer: 3Dfx Interactive Voodoo^2(tm)
"fps_max" is "72.0"
"brightness" is "0.0"
V2HL timedemo
Playing demo from v2hl1.dem.
1102 frames 41.250 seconds 26.715 fps
No demos listed with startdemos
]exec v2post.cfg
V2HL post
GL Vendor: 3Dfx Interactive Inc.
GL Renderer: 3Dfx Interactive Voodoo^2(tm)
"fps_max" is "72.0"
"brightness" is "1.000000"
V2HL post end
]quit
"""


def test_parse_log(hl):
    r = hl.parse_log(LOG)
    assert (r["frames"], r["seconds"], r["fps"]) == (1102, 41.25, 26.715)
    assert r["exe_version"] == "1.1.0.8"
    assert r["gl_renderer"] == "3Dfx Interactive Voodoo^2(tm)"
    assert r["cvars"]["brightness"] == "1.000000"        # what the demo ran with
    assert r["cvars_pre"]["brightness"] == "0.0"
    assert r["post_printed"]


def test_parse_log_without_a_post_print_falls_back(hl):
    r = hl.parse_log(LOG.split("]exec")[0])
    assert r["cvars"]["brightness"] == "0.0" and not r["post_printed"]


def test_the_frames_line_has_no_comma(hl):
    """GoldSrc prints '%i frames %5.3f seconds %5.3f fps' - not Quake II's 'frames, ... seconds:'"""
    assert hl.HL_FPS_RE.search("1102 frames 3.319 seconds 332.001 fps")
    assert not hl.HL_FPS_RE.search("688 frames, 21.2 seconds: 32.4 fps")


def test_run_checks(hl):
    good = {"engine_dll": "hw.dll", "gl_renderer": "3Dfx Interactive Voodoo^2(tm)", "fps": 26.7,
            "post_printed": True, "minigl": {"md5": "abc"}}
    assert hl.run_checks(good, "gl", False, False, "abc") == []
    bad = dict(good, engine_dll="sw.dll", post_printed=False, polls_during_demo=2)
    out = "\n".join(hl.run_checks(bad, "gl", True, True, "def"))
    assert "EngineDLL=sw.dll" in out and "v2post" in out and "2 poll" in out
    assert "no trace" in out and "md5" in out
    soft = {"engine_dll": "sw.dll", "fps": 50.0, "post_printed": True}
    assert hl.run_checks(soft, "soft", False, False) == []


def test_polls_during_demo(hl):
    # demo of 40 s seen at 100 s with 8 s polls: a miss at 50 s cannot have overlapped, one at 60 s may
    assert hl.polls_during_demo([50.0, 60.0], 100.0, 40.0, 8) == 1
    assert hl.polls_during_demo([10.0], None, None, 8) == 1


# ---- the box ----------------------------------------------------------------------------------
def test_leftovers(hl):
    entries = [{"name": n, "is_dir": False} for n in
               ("hl.exe", "3dfxgl.dll", "GLIDE2X.DLL", "mgl148.dll", "G2STOCK.DLL", "opengl32.dll",
                "Mss32.dll", "vgui.dll", "glide3x.dll")]
    assert hl.leftovers(entries) == ["G2STOCK.DLL", "GLIDE2X.DLL", "glide3x.dll", "mgl148.dll", "opengl32.dll"]
    assert hl.leftovers(entries, allowed=["mgl148.dll"]) == ["G2STOCK.DLL", "GLIDE2X.DLL", "glide3x.dll",
                                                             "opengl32.dll"]


def test_new_shots_are_the_new_map_bmps(hl):
    after = [{"name": n, "is_dir": False} for n in ("c0a00000.bmp", "c0a00001.bmp", "logo.bmp", "C0A00002.BMP")]
    assert hl.new_shots(["c0a00000.bmp", "logo.bmp"], after) == ["c0a00001.bmp", "C0A00002.BMP"]


def test_dialogs_and_focus(hl):
    wl = json.dumps({"windows": [
        {"hwnd": "1", "class": "#32770", "title": "Windows - Wrong Volume", "pid": 468},
        {"hwnd": "2", "class": "Half-Life", "title": "Half-Life", "pid": -12345}],
        "foreground": {"hwnd": "2", "class": "Half-Life", "title": "Half-Life", "pid": -12345}})
    assert [d["hwnd"] for d in hl.dialogs(wl)] == ["1"]
    assert hl.dialogs(wl, [{"hwnd": "1"}]) == []
    pid = -12345 & 0xFFFFFFFF                    # WINLIST signed, PROCLIST unsigned on 9x
    procs = json.dumps([{"pid": pid, "name": "HL.EXE"}, {"pid": 7, "name": "EXPLORER.EXE"}])
    pids = hl.pids_of(procs)
    assert pids == {pid}
    assert hl.game_has_focus(wl, pids)
    fg_dialog = json.dumps({"windows": [], "foreground": {"hwnd": "3", "class": "#32770", "pid": -12345}})
    assert not hl.game_has_focus(fg_dialog, pids)    # hl.exe's own message box: never type into it


def test_hlrun_leaves_v2run_alone(hl):
    """the Quake II runner is not changed by importing the Half-Life one"""
    import v2run
    assert hl.run_bat is v2run.run_bat and hl.gl_dll_stage is v2run.gl_dll_stage
    assert not hasattr(v2run, "hl_cfg") and not hasattr(v2run, "HL_FPS_RE")


# ---- after a run that stopped with a dialog up (--restore-from) --------------------------------
def test_reg_before_from_results(hl):
    saved = hl.redacted(BEFORE, key=K)
    now = dict(BEFORE, ScreenWidth=("REG_DWORD", 800))
    back = hl.reg_before_from_results(saved, now, key=K)
    assert back["ScreenWidth"] == ("REG_DWORD", 640)            # what to write back
    assert back["Key"] == BEFORE["Key"]                         # unchanged: its md5 still matches
    writes, cannot, _ = hl.reg_restore_plan(back, now)
    assert writes == [("ScreenWidth", "REG_DWORD", 640)] and cannot == []
    changed = dict(now, Key=("REG_SZ", "9999999999999"))
    back = hl.reg_before_from_results(saved, changed, key=K)
    _, cannot, _ = hl.reg_restore_plan(back, changed)
    assert cannot == ["Key"]                                    # reported, never written


# ---- hlbatch.py ---------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def hb(hl):
    spec = importlib.util.spec_from_file_location("hlbatch", V2 / "hlbatch.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_batch_cells(hb):
    label, args, timed, gl, key = hb.parse_cell("Wa.ro", "b", "b")
    assert (label, timed, gl, key) == ("Wa_ro", False, True, ("a", "640x480"))
    assert "--nosound" in args and "FX_GLIDE_SWAPINTERVAL=0" in args and "--gl-dll" not in args
    label, args, timed, gl, _ = hb.parse_cell("b.ap", "b", "b")
    assert timed and "--nosound" not in args and "FX_GLIDE_SWAPINTERVAL=0" not in args
    assert args[args.index("--gl-driver") + 1] == "mgl148"
    _, args, _, gl, _ = hb.parse_cell("e.ro", "b", "b")
    assert args[:2] == ["--renderer", "soft"] and "FX_GLIDE_SWAPINTERVAL=0" not in args and not gl
    _, args, _, _, _ = hb.parse_cell("c.ro", "a", "b")
    assert args[args.index("--dll") + 1].endswith("glide2x_v2.dll") and "--gl-dll" not in args
    _, args, _, _, _ = hb.parse_cell("x.ro", "b", "b")
    assert "mgl148" in args and "--dll" not in args             # x = M* over 3dfx's Glide
    label, args, _, _, key = hb.parse_cell("v.ap@800x600", "b", "c")
    assert label == "v_ap_800x600" and "800x600x16" in args and "--dll" in args and key == ("v", "800x600")
    with pytest.raises(ValueError):
        hb.parse_cell("q.ro", "b", "b")


def test_batch_shots_and_proof(hb):
    assert hb.shot_list((120, 900)) == [119, 120, 121, 899, 900, 901]
    label, args, timed, _, _ = hb.parse_cell("Sb", "b", "b")
    assert label == "Sb" and not timed and "--shots-at" in args
    label, args, timed, _, _ = hb.parse_cell("dproof", "b", "b")
    assert not timed and "--read-quake-key" in args and "--screenshot-at" in args


def test_batch_stops(hb):
    assert hb.stop_reason({"fps": 30.0, "unverified": ["!!! x"]}, True) is None
    assert hb.stop_reason({"fps": None}, True)
    assert hb.stop_reason({"fps": None}, False) is None
    for bad in ({"killed": True}, {"restore_error": "x"}, {"dialogs_after": [{"hwnd": "1"}]},
                {"root_dlls_after": ["mgl148.dll"]}, {"error": "a dialog came up"}):
        assert hb.stop_reason(dict(bad, fps=30.0), True)
