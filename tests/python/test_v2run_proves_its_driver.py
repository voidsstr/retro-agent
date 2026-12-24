"""A Voodoo 2 Quake II run draws with the driver it asked for, and says when it cannot prove which
driver and Glide drew it (2026-12-20, Voodoo 2 lane, voodoo-cleanroom/voodoo2/v2run.py game_args,
run_checks).

**The run drew with the PREVIOUS run's driver.** Quake II saves config.cfg at every clean quit
(the bench quits cleanly since the nextserver fix, 2026-12-20 02:00) and loads the renderer in
VID_Init, from the gl_driver config.cfg and the command line's early +sets left it. The runner set
gl_driver only in fleetres.cfg, which autoexec.cfg execs AFTER the renderer is up, and a gl_driver
change on its own restarts nothing (a vid_ref or gl_mode change does). Measured in the W98BUILD VM:
- results/20261220-092701_vm-g3-prof-skip120 asked for 3dfxvgl after a MiniGL run: no trace from
  our staged glide3x, no profile, 33.3 fps, and results that said nothing was wrong;
- results/20261220-093637_vm-repro-latedriver asked for 3dfxgl (MiniGL) with config.cfg holding
  3dfxvgl, and GL_RENDERER read "3Dfx/Voodoo2/2 TMUs/4 MB/stand-alone (Jan 17 2000)" - 3dfxvgl's;
- with the driver an early +set: results/20261220-093741_vm-fix-early-vgl drew 3dfxvgl after a
  3dfxgl config (our glide3x traced 214 lines), and results/20261220-093845_vm-fix-early-minigl
  drew MiniGL with config.cfg reading gl_driver "3dfxvgl" (our glide2x traced 249 lines).
.243's plan (plans/ab1220.json) alternates the two drivers: seven of its fifteen cells follow a
switch, and each would have timed the other driver. It had not run (.243 was dark).

**Nothing said so.** qconsole.log started at bench.cfg's logfile, after the renderer, so a run had a
GL_RENDERER line only when the renderer restarted after the log began (from 2026-12-20 01:56,
results/20261220-015621_vm-quit-after-snd, every run read "renderer": null). logfile is an early +set now, and run_checks() puts an "!!!" line in
the results (v2batch.py prints it) when GL_RENDERER is missing or names another driver, or when our
Glide was staged and wrote no trace.

COMMAND.COM keeps 127 characters of a batch line, so run_bat() refuses a longer game line; the
renderer's +sets fit because the batch cds into the game folder and needs no +set basedir.
"""
import ast
import hashlib
import importlib.util
import json
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
VGL = "3Dfx/Voodoo2/2 TMUs/4 MB/stand-alone (Jan 17 2000)"
# Quake II's own 3dfxgl.dll: Kingpin's MiniGL 1.48 since 2026-12-21 (stage-win9x.py Q2_MINIGL);
# the 332ee07b it replaced printed "3Dfx Interactive Voodoo(tm)"
MINIGL = "3Dfx Interactive Voodoo^2(tm)"


@pytest.fixture(scope="module")
def v2():
    sys.path.insert(0, str(V2))
    sys.path.insert(0, str(ROOT / "scripts" / "benchmarks"))
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("v2run", V2 / "v2run.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:  # pragma: no cover
        pytest.skip(f"v2run.py does not import here ({e}) - NOT checked")
    return m


def test_the_run_that_hid_it_now_says_so(v2):
    # 20261220-092701: our glide3x staged, trace requested, none came back, no GL_RENDERER line
    got = v2.run_checks("3dfxvgl", None, {"glide3x.dll": True}, True, None)
    assert len(got) == 2
    assert "no GL_RENDERER line" in got[0]
    assert "our glide3x.dll was staged and no trace came back" in got[1]


def test_the_runs_that_were_right_say_nothing(v2):
    # 20261220-093254_vm-g3-prof2: 3dfxvgl drew, our Glide traced 218 lines
    assert v2.run_checks("3dfxvgl", VGL, {"glide3x.dll": True}, True, 218) == []
    # 20261220-093010_vm-g3-logcheck: trace off, so a missing trace proves nothing
    assert v2.run_checks("3dfxvgl", VGL, {"glide3x.dll": True}, False, None) == []
    # a MiniGL run over our glide2x, traced
    assert v2.run_checks("3dfxgl", MINIGL, {"glide2x.dll": True}, True, 253) == []


def test_another_driver_drawing_is_named(v2):
    got = v2.run_checks("3dfxvgl", MINIGL, {"glide3x.dll": True}, True, 200)
    assert got and "another driver drew" in got[0] and MINIGL in got[0]
    got = v2.run_checks("3dfxgl", VGL, {"glide2x.dll": True}, True, 200)
    assert got and "another driver drew" in got[0]


def test_a_stock_glide_needs_no_trace(v2):
    assert v2.run_checks("3dfxgl", MINIGL, {"glide2x.dll": False}, True, None) == []
    assert v2.run_checks("3dfxvgl", VGL, {}, True, None) == []


def test_only_the_glide_the_driver_imports_is_held_to_a_trace(v2):
    # our glide2x beside a 3dfxvgl run is never loaded: 3dfxvgl imports glide3x
    assert v2.run_checks("3dfxvgl", VGL, {"glide2x.dll": True, "glide3x.dll": False}, True, None) == []
    assert v2.GLIDE_OF == {"3dfxgl": "glide2x.dll", "3dfxvgl": "glide3x.dll"}


def loaded_driver(cmdline, config_cfg, fleetres_cfg):
    """The gl_driver Quake II 3.20 draws with: early +sets, config.cfg, early +sets again, VID_Init
    loads the renderer, then autoexec.cfg (execing fleetres.cfg) - which reloads the renderer only
    when it changes vid_ref, gl_mode or vid_fullscreen. The order the VM measured (docstring)."""
    early = re.findall(r"\+set (\S+) (\S+)", cmdline)
    cv = {"vid_ref": "soft", "gl_driver": "opengl32", "gl_mode": "3", "vid_fullscreen": "0"}
    cv.update(early)
    cv.update(config_cfg)
    cv.update(early)
    loaded = cv["gl_driver"] if cv["vid_ref"] == "gl" else None
    before = dict(cv)
    cv.update(fleetres_cfg)
    if any(cv[k] != before[k] for k in ("vid_ref", "gl_mode", "vid_fullscreen")):
        loaded = cv["gl_driver"] if cv["vid_ref"] == "gl" else None
    return loaded


SAVED = {"vid_ref": "gl", "gl_mode": "3", "vid_fullscreen": "1"}   # a clean quit's config.cfg


def test_the_model_reproduces_the_late_driver_bug():
    old = "+set logfile 2 +set basedir C:\\Games\\Quake2Win9x +exec bench.cfg +set s_khz 22"
    fleet = dict(SAVED, gl_driver="3dfxgl")
    # 20261220-093637: asked for 3dfxgl, config.cfg said 3dfxvgl, 3dfxvgl drew
    assert loaded_driver(old, dict(SAVED, gl_driver="3dfxvgl"), fleet) == "3dfxvgl"
    # a first run (no config.cfg: vid_ref soft) restarts into the asked driver - why it hid
    assert loaded_driver(old, {}, fleet) == "3dfxgl"


@pytest.mark.parametrize("asked,saved", [("3dfxgl", "3dfxvgl"), ("3dfxvgl", "3dfxgl"),
                                         ("3dfxvgl", "opengl32"), ("3dfxgl", None)])
def test_the_runner_draws_with_the_driver_it_asked_for(v2, asked, saved):
    line = v2.game_args(asked, 3, [("s_khz", "22")])
    cfg = {} if saved is None else dict(SAVED, gl_driver=saved)
    fleet = dict(SAVED, gl_driver=asked)
    assert loaded_driver(line, cfg, fleet) == asked


def test_the_command_line_carries_the_renderer_and_the_log(v2):
    line = v2.game_args("3dfxvgl", 3, [("s_khz", "22")])
    assert line == ("+set logfile 2 +set vid_ref gl +set gl_driver 3dfxvgl +set gl_mode 3 "
                    "+exec bench.cfg +set s_khz 22")
    assert "basedir" not in line        # the batch cds into the game folder
    src = (V2 / "v2run.py").read_text()
    assert "args = game_args(a.gl_driver, Q2_MODES[(w, h)], a.cvar)" in src


def test_every_cell_of_the_243_plan_fits_command_com(v2):
    plan = json.loads((V2 / "plans" / "ab1220.json").read_text())
    for c in plan["cells"]:
        args = plan.get("common", []) + c["args"]
        cv = [tuple(args[i + 1].split("=", 1)) for i, x in enumerate(args) if x == "--cvar"]
        game = "quake2.exe " + v2.game_args(args[args.index("--gl-driver") + 1], 3, cv)
        assert len(game) <= 126, (c["label"], len(game))


def test_a_batch_line_command_com_would_cut_is_refused(v2):
    ok = v2.run_bat("C:\\Games\\Quake2Win9x", "quake2.exe",
                    "+set logfile 2 +set basedir C:\\Games\\Quake2Win9x +exec bench.cfg +set s_khz 22",
                    "C:\\V2\\T.LOG", "C:\\V2\\S", "", [])
    assert b"quake2.exe +set logfile 2" in ok
    with pytest.raises(ValueError, match="127"):
        v2.run_bat("C:\\Games\\Quake2Win9x", "quake2.exe", "+set x " + "y" * 120, None, "", "", [])


# ---- the other Win9x Quake II bench: scripts/benchmarks/glquake_win9x_bench.py ------------------


@pytest.fixture(scope="module")
def glq():
    sys.path.insert(0, str(ROOT / "scripts" / "benchmarks"))
    spec = importlib.util.spec_from_file_location("glquake_win9x_bench",
                                                  ROOT / "scripts" / "benchmarks" / "glquake_win9x_bench.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("asked,saved", [("3dfxgl", "3dfxvgl"), ("3dfxvgl", "3dfxgl"), ("3dfxgl", None)])
def test_the_win9x_bench_draws_with_the_driver_it_asked_for(glq, asked, saved):
    # results/20261220-094408_glqbench-vm-early-vgl: asked 3dfxvgl with config.cfg holding
    # 3dfxgl (the run before was MiniGL), and 3dfxvgl drew
    line = glq.q2_game_args("gl", asked, 3, [("s_khz", "22")])
    cfg = {} if saved is None else dict(SAVED, gl_driver=saved)
    assert loaded_driver(line, cfg, dict(SAVED, gl_driver=asked)) == asked


def test_the_win9x_bench_line_fits_on_the_243_tree(glq):
    for ref in ("gl", "soft"):
        bat = glq.q2_run_bat("E:\\GAMES\\Quake2Win9x",
                             glq.q2_game_args(ref, "3dfxvgl", 6, [("s_khz", "22")]))
        lines = bat.decode("ascii").split("\r\n")
        assert lines[2:4] == ["E:", "cd \\GAMES\\Quake2Win9x"]
        assert lines[4].startswith("quake2.exe +set logfile 2 +set vid_ref %s" % ref)
        assert "basedir" not in lines[4] and len(lines[4]) <= 126
    with pytest.raises(ValueError, match="127"):
        glq.q2_run_bat("C:\\Q", "+set x " + "y" * 120)


def test_the_win9x_bench_fails_a_run_another_driver_drew(glq, monkeypatch):
    import asyncio
    import types
    log = ("------- Loading ref_gl.dll -------\nGL_RENDERER: 3Dfx/Voodoo2/2 TMUs/4 MB/stand-alone (Jan 17 2000)\n"
           "setting mode 3:  640 480\n688 frames, 19.5 seconds: 35.2 fps\n")
    sent = []

    async def fake_cmd(c, text, **kw):
        sent.append(text)
        if text.startswith("DOWNLOAD") and text.endswith("qconsole.log"):
            return 1, log.encode("latin-1")
        return 0, b"OK"

    async def not_running(c, image):
        return False

    async def no_sleep(_):
        return None
    monkeypatch.setattr(glq, "cmd", fake_cmd)
    monkeypatch.setattr(glq, "running", not_running)
    monkeypatch.setattr(glq.asyncio, "sleep", no_sleep)
    a = types.SimpleNamespace(game="quake2", ref="gl", gl_driver="3dfxgl", basedir=r"C:\Games\Quake2Win9x",
                              bpp=16, timeout=5, poll=0, settle=0, cvars=[("s_khz", "22")])
    res = asyncio.run(glq.one_run_q2(None, a, 640, 480, "demo1"))
    assert res["fps"] == 35.2 and "another driver drew" in res["error"], res
    assert any(t.startswith("UPLOAD C:\\Q2B\\RUN.BAT") for t in sent)
    assert "LAUNCH C:\\WINDOWS\\COMMAND.COM /E:4096 /C C:\\Q2B\\RUN.BAT" in sent
    a.gl_driver = "3dfxvgl"
    res = asyncio.run(glq.one_run_q2(None, a, 640, 480, "demo1"))
    assert res["fps"] == 35.2 and "error" not in res, res


# ---- mglx (WP10, docs/v2-minigl-plan.md 1.3, 4.4, 6.5): its log is the proof it drew ------------
# mglx's personality 332 prints "3Dfx Interactive Voodoo(tm)" exactly as Quake II's own 332ee07b
# does (DN2), so a run cannot be credited to mglx from GL_RENDERER. The proof is mglx's log: v2run
# deletes C:\V2\mglx.log before the launch, points MGLX_LOG at it, and holds the run to a first line
# naming the staged RT_VERSION, with no STUB, UNSUPPORTED or 'log truncated' line in it.
import asyncio  # noqa: E402
import struct  # noqa: E402
import types  # noqa: E402

GOOD_LOG = b"mglx 0.1.7 1a2b3c4 2026-12-21 personality=332 exe=quake2.exe\r\nmglx: grSstWinOpen ok\r\n"


def test_a_log_from_the_staged_build_is_clean(v2):
    info, lines = v2.mglx_log_checks("mglx 0.1.7", GOOD_LOG)
    assert lines == [] and info["first_line_ok"] is True and info["lines"] == 2


def test_no_log_proves_nothing(v2):
    info, lines = v2.mglx_log_checks("mglx 0.1.7", None)
    assert info["first_line_ok"] is False
    assert lines == ["!!! mglx was staged and no log came back (C:\\V2\\mglx.log) - nothing proves "
                     "mglx drew this run"]


@pytest.mark.parametrize("first", [b"mglx 0.1.70 1a2b3c4 x", b"mglx 0.1.6 1a2b3c4 x", b"mglx  ", b"",
                                   b"3Dfx OpenGL"])
def test_a_log_another_build_wrote_is_named(v2, first):
    # whole words: "mglx 0.1.70" starts with "mglx 0.1.7" and was not written by it
    info, lines = v2.mglx_log_checks("mglx 0.1.7", first + b"\r\n")
    assert info["first_line_ok"] is False and any("first line" in x for x in lines)


@pytest.mark.parametrize("line,word", [(b"!!! STUB glArrayElement", "stub(s) - glArrayElement"),
                                       (b"!!! UNSUPPORTED glTexEnvi GL_BLEND", "UNSUPPORTED"),
                                       (b"!!! validate: packet 4 differs", "other '!!!'"),
                                       (b"log truncated", "MGLX_LOG_MAX")])
def test_a_stub_unsupported_or_cap_line_fails_the_run(v2, line, word):
    clean = v2.mglx_log_checks("mglx 0.1.7", GOOD_LOG)[1]
    info, lines = v2.mglx_log_checks("mglx 0.1.7", GOOD_LOG + line + b"\r\n")
    assert clean == [] and len(lines) == 1 and word in lines[0]


def test_the_stub_lines_name_the_entry_points(v2):
    log = GOOD_LOG + b"".join(b"!!! STUB gl%s\r\n" % n for n in (b"ArrayElement", b"DrawElements"))
    info, lines = v2.mglx_log_checks("mglx 0.1.7", log)
    assert info["stub_lines"] == ["!!! STUB glArrayElement", "!!! STUB glDrawElements"]
    assert "2 stub(s) - glArrayElement, glDrawElements" in lines[0]


def winlist(*dlg):
    wins = [{"hwnd": "00010010", "title": "Program Manager", "class": "Progman", "pid": 1}]
    wins += [{"hwnd": h, "title": t, "class": "#32770", "pid": p} for h, t, p in dlg]
    return json.dumps({"windows": wins, "foreground": {"hwnd": "00010010", "pid": 1}})


def test_a_dialog_left_open_fails_the_run(v2):
    assert v2.dialogs(winlist()) == []
    after = v2.dialogs(winlist(("00020020", "QUAKE2 caused an invalid page fault", 7)))
    assert after == [{"hwnd": "00020020", "title": "QUAKE2 caused an invalid page fault", "pid": 7}]
    assert v2.dialog_checks([], []) == []
    got = v2.dialog_checks([], after)
    assert len(got) == 1 and "left open" in got[0] and "before the launch" not in got[0]
    # one that was up before the launch still fails the run (a benchmark box has none), and says so
    assert "before the launch too" in v2.dialog_checks(after, after)[0]
    assert v2.dialog_checks([], None) == ["!!! WINLIST could not be read after the run - no dialog check"]
    # an older agent's bare list
    assert v2.dialogs(json.dumps([{"hwnd": "1", "title": "x", "class": "#32770", "pid": 2}]))[0]["title"] == "x"


# ---- v2run.main() against a fake box: a Quake II that runs config.cfg as 3.20 does --------------

GD = "E:\\GAMES\\Quake2Win9x"
BOX_CFG = (b'// generated by quake, do not modify\r\nbind w "+forward"\r\nset hand "1"\r\n'
           b'set gl_ext_multitexture "0"\r\nset gl_texturemode "GL_LINEAR_MIPMAP_LINEAR"\r\n'
           b'set gl_driver "3dfxgl"\r\nset vid_ref "gl"\r\n')
Q2_DEFAULTS = {"gl_ext_multitexture": "1", "gl_ext_palettedtexture": "1", "gl_ext_swapinterval": "1",
               "gl_ext_compiled_vertex_array": "1", "gl_ext_pointparameters": "1",
               "gl_vertex_arrays": "0", "gl_finish": "0", "gl_texturemode": "GL_LINEAR_MIPMAP_NEAREST",
               "gl_texturealphamode": "default", "gl_texturesolidmode": "default", "gl_modulate": "1",
               "gl_shadows": "0", "gl_driver": "opengl32", "vid_ref": "soft", "gl_mode": "3", "hand": "0"}


def _node(key, value=b"", vtype=0, children=(), vlen=None):
    k = key.encode("utf-16-le") + b"\0\0"
    body = b"\0" * ((-(6 + len(k))) % 4) + value
    for c in children:
        body += b"\0" * ((-(6 + len(k) + len(body))) % 4) + c
    return struct.pack("<HHH", 6 + len(k) + len(body), len(value) if vlen is None else vlen, vtype) + k + body


def mglx_dll(build=7):
    ffi = struct.pack("<13I", 0xFEEF04BD, 0x10000, 1, build << 16, 1, build << 16, 0x3F, 0, 4, 2, 0, 0, 0)
    strs = [_node(n, (t + "\0").encode("utf-16-le"), 1, vlen=len(t) + 1)
            for n, t in (("FileVersion", "0.1.%d.0" % build), ("ProductName", "mglx"))]
    vs = _node("VS_VERSION_INFO", ffi, 0, [_node("StringFileInfo", children=[_node("040904B0", children=strs, vtype=1)],
                                                vtype=1)])
    return b"MZ" + bytes(300) + vs + bytes(32)


class FakeBox:
    """What v2run.main() talks to: an agent's files, processes and windows, and a quake2.exe that
    reads config.cfg (and what it execs) the way 3.20's Qcommon_Init does - early +sets, config.cfg,
    early +sets again, then VID_Init - and rewrites config.cfg at a clean quit."""

    def __init__(self, files, mglx=None, glide=None, *, log=b"", rewrite=True, dialog=False):
        self.files = {k.lower(): v for k, v in files.items()}
        self.dirs = {GD.lower(), (GD + "\\baseq2").lower(), "c:\\windows"}
        self.mglx, self.glide, self.log, self.rewrite, self.dialog = mglx, glide, log, rewrite, dialog
        self.running, self.up, self.at_vid_init, self.bat = False, False, None, None

    async def connect(self, secret, timeout=None):
        pass

    async def close(self):
        pass

    def get(self, path):
        return self.files.get(path.lower())

    def _exec(self, name, cv, depth=0):
        data = self.get(GD + "\\baseq2\\" + name)
        if data is None or depth > 3:
            return
        for line in data.decode("latin-1").splitlines():
            line = line.split("//", 1)[0].strip()
            m = re.match(r'set\s+(\S+)\s+"([^"]*)"', line) or re.match(r"set\s+(\S+)\s+(\S+)", line)
            if m:
                cv[m.group(1)] = m.group(2)
            elif line.startswith("exec "):
                self._exec(line.split()[1], cv, depth + 1)

    def run_game(self):
        bat = self.get("C:\\V2\\RUN.BAT").decode("ascii")
        self.bat = bat
        env = dict(re.findall(r"^set ([A-Z0-9_]+)=(.*?)\r?$", bat, re.M))
        game = [x for x in bat.splitlines() if x.startswith("quake2.exe ")][0]
        early = re.findall(r"\+set (\S+) (\S+)", game)
        cv = dict(Q2_DEFAULTS)
        cv.update(early)
        self._exec("config.cfg", cv)
        cv.update(early)
        self.at_vid_init = dict(cv)
        dll = self.get(GD + "\\" + cv["gl_driver"] + ".dll")
        if self.mglx is not None and dll == self.mglx and env.get("MGLX_LOG", "off") != "off":
            self.files[env["MGLX_LOG"].lower()] = self.log
        if self.glide is not None and self.get(GD + "\\glide2x.dll") == self.glide and "FX_V2_TRACE" in env:
            self.files[env["FX_V2_TRACE"].lower()] = b"grSstWinOpen ok\r\nswap 1\r\nswap 2\r\n"
        self.files[(GD + "\\baseq2\\qconsole.log").lower()] = (
            b"GL_RENDERER: 3Dfx Interactive Voodoo(tm)\r\n------- setting mode 3:  640 480\r\n"
            b"688 frames, 30.1 seconds: 22.9 fps\r\n")
        if self.rewrite:
            keep = sorted(k for k in Q2_DEFAULTS)
            self.files[(GD + "\\baseq2\\config.cfg").lower()] = (
                "// generated by quake, do not modify\r\nbind w \"+forward\"\r\n"
                + "".join('set %s "%s"\r\n' % (k, cv[k]) for k in keep)).encode("latin-1")
        self.up = self.dialog

    async def send_command(self, text, binary_payload=None):
        verb, _, arg = text.partition(" ")
        if verb == "HWPROFILE":
            return 0, b'{"cpu": "fake P54C"}'
        if verb == "PROCLIST":
            ps = [{"name": "C:\\WINDOWS\\EXPLORER.EXE", "pid": 1}]
            return 0, json.dumps(ps + ([{"name": "C:\\Q\\QUAKE2.EXE", "pid": 7}] if self.running else [])).encode()
        if verb == "DIRLIST":
            if arg.lower() not in self.dirs:
                return 0xFF, b"ERR no such folder"
            return 0, json.dumps([{"name": k.rsplit("\\", 1)[1]} for k in self.files
                                  if k.rsplit("\\", 1)[0] == arg.lower()]).encode()
        if verb == "DOWNLOAD":
            d = self.get(arg)
            return (1, d) if d is not None else (0xFF, b"ERR cannot open")
        if verb == "DELETE":
            self.files.pop(arg.lower(), None)
            return 0, b"OK"
        if verb == "UPLOAD":
            self.files[arg.lower()] = bytes(binary_payload)
            return 0, b"OK"
        if verb == "MKDIR":
            self.dirs.add(arg.lower())
            return 0, b"OK"
        if verb == "WINLIST":
            return 0, winlist(*([("00020020", "QUAKE2 caused an invalid page fault", 7)] if self.up else [])).encode()
        if verb == "LAUNCH":
            if arg.upper().endswith("RUN.BAT"):
                self.run_game()
            return 0, b'{"pid": 9}'
        if verb in ("UIKEY", "PROCKILL"):
            return 0, b"OK"
        return 0xFF, b"ERR unknown command " + verb.encode()


def _win9xclose_real():
    """scripts/fleet/win9xclose.py itself: v2run's sweep check uses its agent_pids and foreign"""
    spec = importlib.util.spec_from_file_location("win9xclose_real", ROOT / "scripts" / "fleet" / "win9xclose.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run_main(v2, monkeypatch, tmp_path, box, args):
    """v2run.main() against `box`; win9xclose's close_dos_boxes does nothing and is recorded in
    box.sweeps (its agent_pids and foreign are the real ones)"""
    async def at_once(*a, **k):
        return None
    real = _win9xclose_real()
    box.sweeps = []

    async def no_dos_boxes(c, log=None, **kw):
        box.sweeps.append(kw)
        return []
    monkeypatch.setattr(v2, "RetroConnection", lambda host, port: box)
    monkeypatch.setattr(v2, "HERE", str(tmp_path))
    monkeypatch.setattr(v2, "asyncio", types.SimpleNamespace(sleep=at_once))
    monkeypatch.setitem(sys.modules, "win9xclose", types.SimpleNamespace(
        close_dos_boxes=no_dos_boxes, agent_pids=real.agent_pids, foreign=real.foreign))
    monkeypatch.setattr(sys, "argv", ["v2run.py", "--host", "fake", "--poll", "0", "--timeout", "5",
                                      "--game-dir", GD] + args)
    try:
        asyncio.run(v2.main())
    finally:
        runs = sorted((tmp_path / "results").iterdir())
    assert len(runs) == 1
    return json.loads((runs[0] / "results.json").read_text()), runs[0]


def tiny_pe(exports=("_grGlideInit@0", "_grSstWinOpen@28"), tag=b""):
    """a minimal PE32 DLL whose export table names `exports` (the step C guard reads it)"""
    names = [n.encode() for n in exports]
    n = len(names)
    edir, eat = 0x1000, 0x1000 + 40
    npt, ords = eat + 4 * n, eat + 8 * n
    strs, rvas = b"", []
    for nm in names:
        rvas.append(ords + 2 * n + len(strs))
        strs += nm + b"\0"
    body = (struct.pack("<IIHHIIIIIII", 0, 0, 0, 0, 0, 1, n, n, eat, npt, ords)
            + struct.pack("<%dI" % n, *([0x1000] * n)) + struct.pack("<%dI" % n, *rvas)
            + struct.pack("<%dH" % n, *range(n)) + strs)
    raw = body.ljust(0x200, b"\0")
    opt = bytearray(0xE0)
    struct.pack_into("<H", opt, 0, 0x10B)
    struct.pack_into("<I", opt, 92, 16)                       # NumberOfRvaAndSizes
    struct.pack_into("<II", opt, 96, edir, len(body))         # DataDirectory[0]: exports
    sec = b".edata\0\0" + struct.pack("<IIII", len(body), 0x1000, 0x200, 0x200) + bytes(16)
    hdr = (b"MZ" + bytes(0x3A) + struct.pack("<I", 0x40) + b"PE\0\0"
           + struct.pack("<HHIIIHH", 0x14C, 1, 0, 0, 0, 0xE0, 0x2102) + bytes(opt) + sec)
    return hdr.ljust(0x200, b"\0") + raw + tag


XPORT = ("_fxV2XGetTransport", "_fxV2XGetTransport@4", "_grGlideInit@0", "fxV2XGetTransport",
         "fxV2XGetTransport@4")


def staged(tmp_path, mglx=True, glide=None):
    (tmp_path / "glide2x_v2.dll").write_bytes(glide if glide is not None else tiny_pe(tag=b"our glide2x"))
    (tmp_path / "gl.dll").write_bytes(mglx_dll() if mglx else b"MZ a 3dfx MiniGL" + bytes(200))
    return str(tmp_path / "glide2x_v2.dll"), str(tmp_path / "gl.dll")


def box_files(cfg=BOX_CFG):
    f = {GD + "\\quake2.exe": b"MZ q2", GD + "\\3dfxgl.dll": b"MZ 1.48", GD + "\\glide2x.dll": b"MZ box glide2x"}
    if cfg is not None:
        f[GD + "\\baseq2\\config.cfg"] = cfg
    return f


def mglx_args(glide, gl, pins=True):
    pin = [x for kv in (_PINS if pins else ()) for x in ("--pin", "%s=%s" % kv)]
    return ["--gl-driver", "mglx", "--gl-dll", gl, "--dll", glide, "--cvar", "s_initsound=0"] + pin


# the plan's twelve (6.5), written out here so the fake box does not take them from v2run
_PINS = (("gl_ext_multitexture", "1"), ("gl_ext_palettedtexture", "1"), ("gl_ext_swapinterval", "1"),
         ("gl_ext_compiled_vertex_array", "1"), ("gl_ext_pointparameters", "1"), ("gl_vertex_arrays", "0"),
         ("gl_finish", "0"), ("gl_texturemode", "GL_LINEAR_MIPMAP_NEAREST"), ("gl_texturealphamode", "default"),
         ("gl_texturesolidmode", "default"), ("gl_modulate", "1"), ("gl_shadows", "0"))


def test_the_fake_pins_are_v2runs(v2):
    assert tuple(v2.MGLX_PINS) == _PINS


def test_a_clean_mglx_run_is_proven_and_leaves_the_box_as_it_was(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path)
    box = FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG)
    res, out = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert res["unverified"] == [] and "restore_error" not in res, res.get("unverified")
    assert res["mglx"]["expected"] == "mglx 0.1.7" and res["mglx"]["first_line_ok"] is True
    assert "set MGLX_LOG=C:\\V2\\mglx.log" in box.bat
    # the pins reached the renderer over the box's own gl_ext_multitexture 0 and trilinear mode,
    # and the rest of the box's config.cfg still applied
    assert {k: box.at_vid_init[k] for k, _ in _PINS} == dict(_PINS)
    assert box.at_vid_init["hand"] == "1" and box.at_vid_init["gl_driver"] == "mglx"
    # the box as it was: config.cfg byte for byte, no v2pins.cfg, no mglx.dll, its own glide2x
    assert box.get(GD + "\\baseq2\\config.cfg") == BOX_CFG
    assert box.get(GD + "\\baseq2\\v2pins.cfg") is None and box.get(GD + "\\mglx.dll") is None
    assert box.get(GD + "\\glide2x.dll") == b"MZ box glide2x"
    cc = res["config_cfg"]
    assert cc["restored"] is True and cc["pins_held"] is True and cc["pinned"] is True
    assert cc["before"]["gl_driver"] == "3dfxgl" and cc["after_run"]["gl_driver"] == "mglx"
    assert (out / "config.cfg.original").read_bytes() == BOX_CFG
    assert b'set gl_ext_multitexture "1"' in (out / "config.cfg.after_run").read_bytes()
    assert (out / "mglx.log").read_bytes() == GOOD_LOG
    assert res["dialogs_before"] == [] and res["dialogs_after"] == []
    assert res["pins"] == dict(_PINS)


def test_without_the_pins_the_box_decides_the_renderer_cvars(v2, monkeypatch, tmp_path):
    # the wrong value the pins prevent: .243's config.cfg would choose the GL stream
    glide, gl = staged(tmp_path)
    box = FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG)
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl, pins=False))
    assert box.at_vid_init["gl_ext_multitexture"] == "0"
    assert box.at_vid_init["gl_texturemode"] == "GL_LINEAR_MIPMAP_LINEAR"
    # a --gl-dll run without pins still has its config.cfg put back (R21: it names mglx at quit)
    assert box.get(GD + "\\baseq2\\config.cfg") == BOX_CFG and res["config_cfg"]["restored"] is True
    assert res["config_cfg"]["pins_held"] is None and res["unverified"] == []


@pytest.mark.parametrize("kw,want,err", [
    ({"log": None}, "no log came back", None),
    ({"log": GOOD_LOG + b"!!! STUB glArrayElement\r\n"}, "stub(s) - glArrayElement", None),
    ({"log": GOOD_LOG.replace(b"0.1.7", b"0.1.6")}, "first line", None),
    # a dialog up once quake2.exe has gone is not the job's: since 2026-12-23 (finding A) it also
    # stops the batch, and it is left alone
    ({"log": GOOD_LOG, "dialog": True}, "left open",
     "a window this run did not open is up after it: 'QUAKE2 caused an invalid page fault' (class #32770"),
    ({"log": GOOD_LOG, "rewrite": False}, "still ours", None),
])
def test_what_mglx_cannot_prove_is_said_and_the_box_is_still_put_back(v2, monkeypatch, tmp_path, kw, want, err):
    glide, gl = staged(tmp_path)
    box = FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), **kw)
    if box.log is None:
        box.mglx = b"never matches"
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert any(want in x for x in res["unverified"]), res["unverified"]
    assert box.get(GD + "\\baseq2\\config.cfg") == BOX_CFG and res["config_cfg"]["restored"] is True
    assert box.get(GD + "\\baseq2\\v2pins.cfg") is None
    if err is None:
        assert "restore_error" not in res
    else:
        assert err in res["restore_error"] and "dos_boxes_closed" not in res
        assert res["windows_not_the_jobs"][0]["title"] == "QUAKE2 caused an invalid page fault"


def test_a_log_an_earlier_run_left_does_not_stand_as_this_runs(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path)
    files = dict(box_files(), **{"C:\\V2\\mglx.log": GOOD_LOG})
    box = FakeBox(files, b"this mglx never starts", open(glide, "rb").read())
    box.dirs.add("c:\\v2")
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert any("no log came back" in x for x in res["unverified"])


def test_a_box_with_no_config_cfg_is_left_with_none(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path)
    box = FakeBox(box_files(cfg=None), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG)
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert box.get(GD + "\\baseq2\\config.cfg") is None
    assert res["config_cfg"]["before"] is None and res["config_cfg"]["restored"] is True
    assert {k: box.at_vid_init[k] for k, _ in _PINS} == dict(_PINS) and res["unverified"] == []


def test_a_3dfx_minigl_run_backs_up_config_cfg_and_fetches_no_mglx_log(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path, mglx=False)
    box = FakeBox(box_files(), None, open(glide, "rb").read())
    res, _ = run_main(v2, monkeypatch, tmp_path, box,
                      ["--gl-driver", "mgl332", "--gl-dll", gl, "--dll", glide, "--cvar", "s_initsound=0"])
    assert "MGLX_LOG" not in box.bat and "mglx" not in res and "mglx_log" not in res
    assert box.at_vid_init["gl_driver"] == "mgl332"
    assert box.get(GD + "\\baseq2\\config.cfg") == BOX_CFG and res["config_cfg"]["restored"] is True
    assert res["unverified"] == []


def test_mglx_by_name_with_other_bytes_is_not_mglx(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path, mglx=False)
    box = FakeBox(box_files(), None, open(glide, "rb").read())
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert any("carries no mglx RT_VERSION" in x for x in res["unverified"])


def test_a_config_cfg_too_big_for_the_command_buffer_is_refused_untouched(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path)
    big = BOX_CFG + b"// pad\r\n" * 1000      # 8 KB with the exec line and the command line
    box = FakeBox(box_files(cfg=big), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG)
    with pytest.raises(RuntimeError, match="command buffer"):
        run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    (out,) = sorted((tmp_path / "results").iterdir())
    res = json.loads((out / "results.json").read_text())
    assert box.at_vid_init is None, "the game must not have been started"
    assert box.get(GD + "\\baseq2\\config.cfg") == big and box.get(GD + "\\baseq2\\v2pins.cfg") is None
    assert res["config_cfg"]["restored"] is True and res["config_cfg"]["pins_held"] is None
    assert not [x for x in res.get("unverified", []) if "pins" in x]


# ---- the step C guard (the review of 2026-12-23, R1 1 / R2 1): no packet on silicon by accident -----
# mglx writes CMDFIFO packets itself whenever its glide2x exports the transport and nothing holds it
# at step B. v2run judges the glide2x the game will load BEFORE anything on the box changes.

def test_the_export_table_is_read(v2):
    assert v2.pe_exports(tiny_pe(XPORT)) == list(XPORT)
    assert v2.transport_exports(tiny_pe(XPORT)) == [x for x in XPORT if "Transport" in x]
    assert v2.transport_exports(tiny_pe()) == []
    assert v2.transport_exports(tiny_pe(())) == []
    for junk in (None, b"", b"MZ our glide2x" + bytes(100), b"PK\3\4", tiny_pe(XPORT)[:0x210]):
        assert v2.transport_exports(junk) is None          # unreadable: nothing shows it lacks one


@pytest.mark.parametrize("path,want", [
    ("results/xport2_1223/out/glide2x_v2.dll", ["_fxV2XGetTransport", "_fxV2XGetTransport@4",
                                                "fxV2XGetTransport", "fxV2XGetTransport@4"]),
    ("out/glide2x_v2.dll", [])])
def test_the_real_builds_read_as_they_are(v2, path, want):
    f = V2 / path
    if not f.exists():
        pytest.skip("%s is not built here - NOT checked" % path)
    assert v2.transport_exports(f.read_bytes()) == want


@pytest.mark.parametrize("value,num", [("0", 0), ("00", 0), ("0x0", 0), ("-0", 0), ("2", 2), ("0x2", 2),
                                       ("1", 1), ("", None), (" 0", None), ("0 ", None), ("0x", None),
                                       ("x", None), ("9" * 40, None), (None, None)])
def test_the_switch_is_read_as_mglx_reads_it(v2, value, num):
    assert v2.mglx_env_int(value) == num


def test_what_holds_mglx_at_step_b(v2):
    sb = v2.step_b_by_env
    assert sb([("MGLX_TRANSPORT", "0")]) == "MGLX_TRANSPORT=0"
    assert sb([("mglx_transport", "0x0")]) == "MGLX_TRANSPORT=0"          # COMMAND.COM upper-cases it
    assert "probe" in sb([("MGLX_TRANSPORT", "2")])
    assert sb([("FX_V2_CMD_TRANSPORT", "0")]) == "FX_V2_CMD_TRANSPORT=0"
    # the fork reads its switch as exactly "0" (gsst.c fxV2XGetTransport): "00" leaves it on
    assert sb([("FX_V2_CMD_TRANSPORT", "00")]) is None
    assert sb([("MGLX_TRANSPORT", "1")]) is None and sb([]) is None
    assert sb([("MGLX_TRANSPORT", "0"), ("MGLX_TRANSPORT", "1")]) is None   # the last one wins
    assert sb([("MGLX_TRANSPORT",)]) is None                                 # a bare --env NAME


def test_the_guard_decides(v2):
    g = v2.step_c_guard
    xp = ["_fxV2XGetTransport@4"]
    assert g(False, xp, [])[0] is True                                       # no mglx: no step C
    assert g(True, [], [])[0] is True                                        # cff8df2d: no transport
    may, why = g(True, xp, [])
    assert may is False and "REFUSED" in why and "_fxV2XGetTransport@4" in why
    assert g(True, None, [])[0] is False                                     # unreadable glide2x
    assert g(True, xp, [("MGLX_TRANSPORT", "0")]) == (True, "step B: MGLX_TRANSPORT=0")
    assert g(True, xp, [("FX_V2_CMD_TRANSPORT", "0")])[0] is True
    assert g(True, xp, [("MGLX_TRANSPORT", "2")])[0] is True
    # --step-c: an 86Box VM may; real hardware needs the person at it
    assert g(True, xp, [], True, "", "127.0.0.1", 19930)[0] is True
    assert g(True, xp, [], True, "", "127.0.0.1", 19931)[0] is True
    may, why = g(True, xp, [], True, "", "192.168.1.243", 9898)
    assert may is False and "--attended" in why
    assert g(True, xp, [], True, "  ", "192.168.1.243", 9898)[0] is False
    may, why = g(True, xp, [], True, "perry", "192.168.1.243", 9898)
    assert may is True and "attended by perry" in why
    # --step-c refuses a non-VM host even when the run would be step B anyway
    assert g(False, [], [], True, "", "192.168.1.243", 9898)[0] is False


def test_mglx_over_a_transport_glide2x_is_refused_before_anything_changes(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path, glide=tiny_pe(XPORT))
    files = box_files()
    box = FakeBox(files, mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG)
    sent = []
    real = box.send_command

    async def spy(text, binary_payload=None):
        sent.append(text)
        return await real(text, binary_payload)

    box.send_command = spy
    with pytest.raises(v2.Refused, match="CMDFIFO"):
        run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert sent == ["HWPROFILE"], sent                     # read the profile; changed nothing
    assert box.files == {k.lower(): v for k, v in files.items()} and box.bat is None
    (out,) = sorted((tmp_path / "results").iterdir())
    res = json.loads((out / "results.json").read_text())
    g = res["step_c_guard"]
    assert g["may_run"] is False and g["mglx_staged"] is True and "REFUSED" in res["refused"]
    assert g["transport_exports"] == ["_fxV2XGetTransport", "_fxV2XGetTransport@4", "fxV2XGetTransport",
                                      "fxV2XGetTransport@4"]


@pytest.mark.parametrize("env,ok", [(["--env", "MGLX_TRANSPORT=0"], True),
                                    (["--env", "FX_V2_CMD_TRANSPORT=0"], True),
                                    (["--env", "MGLX_TRANSPORT=2"], True),
                                    (["--env", "FX_V2_CMD_TRANSPORT=00"], False),
                                    (["--step-c"], False),
                                    (["--step-c", "--attended", "perry"], True)])
def test_step_b_by_switch_or_an_attended_step_c(v2, monkeypatch, tmp_path, env, ok):
    glide, gl = staged(tmp_path, glide=tiny_pe(XPORT))
    box = FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG)
    if not ok:
        with pytest.raises(v2.Refused):
            run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl) + env)
        assert box.bat is None
        return
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl) + env)
    assert res["step_c_guard"]["may_run"] is True and box.bat is not None
    assert ("STEP C" in res["step_c_guard"]["verdict"]) == ("--step-c" in env)
    assert box.get(GD + "\\glide2x.dll") == b"MZ box glide2x" and "restore_error" not in res


@pytest.mark.parametrize("local", [True, False])
def test_keep_judges_the_glide2x_on_the_box(v2, monkeypatch, tmp_path, local):
    _, gl = staged(tmp_path)
    files = box_files()
    if local:
        files[GD + "\\glide2x.dll"] = tiny_pe(XPORT)
    else:
        del files[GD + "\\glide2x.dll"]
        files[v2.SYSTEM_GLIDE2X] = tiny_pe(XPORT)
    box = FakeBox(files, mglx_dll(), None, log=GOOD_LOG)
    with pytest.raises(v2.Refused):
        run_main(v2, monkeypatch, tmp_path, box, ["--gl-driver", "mglx", "--gl-dll", gl, "--dll", "keep"])
    (out,) = sorted((tmp_path / "results").iterdir())
    g = json.loads((out / "results.json").read_text())["step_c_guard"]
    assert g["source"] == (GD + "\\glide2x.dll" if local else v2.SYSTEM_GLIDE2X)


def test_a_run_without_mglx_reads_no_glide2x_for_the_guard(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path, mglx=False, glide=tiny_pe(XPORT))
    box = FakeBox(box_files(), None, open(glide, "rb").read())
    res, _ = run_main(v2, monkeypatch, tmp_path, box,
                      ["--gl-driver", "mgl148", "--gl-dll", gl, "--dll", glide, "--cvar", "s_initsound=0"])
    assert res["step_c_guard"]["mglx_staged"] is False and res["step_c_guard"]["may_run"] is True
    assert res["unverified"] == []


def test_mglx_staged_under_another_name_is_still_mglx(v2, monkeypatch, tmp_path):
    glide, _ = staged(tmp_path, glide=tiny_pe(XPORT))
    (tmp_path / "x.dll").write_bytes(mglx_dll())
    box = FakeBox(box_files(), None, open(glide, "rb").read())
    with pytest.raises(v2.Refused):
        run_main(v2, monkeypatch, tmp_path, box, ["--gl-driver", "3dfxgl", "--dll", glide,
                                                  "--stage", "MGLX2.DLL=%s" % (tmp_path / "x.dll")])


# ---- a Quake II that will not quit (R2 2): typed only with the focus, a fault dialog closed with
# its own Close button, any other dialog left alone, a kill only with no dialog up, then glreset9x

# wintext9x's format (tests/python/test_v2run_hl.py has a real one from .243)
FAULT_TEXT = ('DIALOG hwnd=00020020 "QUAKE2" rect=100,100,500,300 fg=1\r\n'
              '  [Button] id=1  rect=300,250,380,270 text="&Close"\r\n'
              '  [Button] id=4  rect=400,250,480,270 text="&Details>>"\r\n'
              '  [Static] id=3  rect=110,110,490,130 text="This program has performed an illegal '
              'operation and will be shut down."\r\n--end--\r\n')


class StuckBox(FakeBox):
    """quake2.exe stays up after the timedemo: `focus` gives it the foreground, `quits` makes a
    typed quit end it, `dlg` puts a #32770 over it ('fault' with WINTEXT9 on the box, or 'other')"""

    def __init__(self, files, *, focus=False, quits=False, dlg=None, glreset=b"OK passthrough to 2D"):
        super().__init__(files)
        self.focus, self.quits, self.dlg, self.glreset_out = focus, quits, dlg, glreset
        self.sent, self.typed = [], ""
        if dlg == "fault":
            self.files[r"c:\retro_agent\wintext9.exe"] = b"MZ"
        self.files[r"c:\retro_agent\glreset9.exe"] = b"MZ"
        self.dirs.add(r"c:\retro_agent")

    def run_game(self):
        super().run_game()
        self.running = True

    async def send_command(self, text, binary_payload=None):
        self.sent.append(text)
        verb, _, arg = text.partition(" ")
        if verb == "WINLIST":
            wins = [{"hwnd": "00010010", "title": "Program Manager", "class": "Progman", "pid": 1}]
            fg = {"hwnd": "00010010", "pid": 1, "class": "Progman"}
            if self.running:
                wins.append({"hwnd": "00030030", "title": "Quake 2", "class": "Quake 2", "pid": -2 ** 32 + 7})
                if self.focus and not self.dlg:
                    fg = {"hwnd": "00030030", "pid": -2 ** 32 + 7, "class": "Quake 2"}
            if self.dlg and self.running:
                wins.append({"hwnd": "00020020", "title": "QUAKE2", "class": "#32770", "pid": 7})
                fg = {"hwnd": "00020020", "pid": 7, "class": "#32770"}
            return 0, json.dumps({"windows": wins, "foreground": fg}).encode()
        if verb == "UIKEY":
            self.typed += arg + "|"
            if self.quits and self.typed.endswith("TEXT:quit|RETURN|"):
                self.running = False
            return 0, b"OK"
        if verb == "UICLICK":
            if self.dlg == "fault" and arg == "340 260":       # its Close button
                self.running, self.dlg = False, None
            return 0, b"OK"
        if verb == "SCREENSHOT":
            return 0xFF, b"ERR no screen here"
        if verb == "PROCKILL":
            self.running = False
            return 0, b"OK"
        if verb == "LAUNCH" and arg.upper().endswith("WINTEXT9.EXE"):
            self.files[r"c:\retro_agent\wintext.txt"] = getattr(self, "fault_text", FAULT_TEXT).encode()
            return 0, b'{"pid": 11}'
        if verb == "LAUNCH" and arg.upper().endswith("GLRESET9.EXE"):
            self.files[r"c:\retro_agent\glreset.txt"] = self.glreset_out
            return 0, b'{"pid": 12}'
        return await super().send_command(text, binary_payload)


def stuck_run(v2, monkeypatch, tmp_path, **kw):
    glide, gl = staged(tmp_path, mglx=False)
    box = StuckBox(box_files(), **kw)
    res, _ = run_main(v2, monkeypatch, tmp_path, box,
                      ["--gl-driver", "mgl148", "--gl-dll", gl, "--dll", glide, "--cvar", "s_initsound=0"])
    return res, box


def test_a_quit_is_typed_only_while_quake2_has_the_focus(v2, monkeypatch, tmp_path):
    res, box = stuck_run(v2, monkeypatch, tmp_path, focus=True, quits=True)
    assert res["quit"] == "console quit" and box.typed == "TEXT:quit|RETURN|"
    assert not [t for t in box.sent if t.startswith("PROCKILL")] and "glreset" not in res
    assert "restore_error" not in res and box.get(GD + "\\glide2x.dll") == b"MZ box glide2x"


def test_no_focus_no_keys_no_dialog_a_kill_and_glreset(v2, monkeypatch, tmp_path):
    res, box = stuck_run(v2, monkeypatch, tmp_path, focus=False)
    assert box.typed == "" and res["quit_focus"][0]["class"] == "Progman"
    assert res["quit"] == "killed" and res["killed"] is True and "killed" in res["note"]
    assert [t for t in box.sent if t.startswith("PROCKILL")] == ["PROCKILL 7"]
    assert res["glreset"] == "OK passthrough to 2D" and "restore_error" not in res
    assert box.sent.index("PROCKILL 7") < box.sent.index("LAUNCH C:\\RETRO_AGENT\\GLRESET9.EXE")


def test_a_failed_glreset_after_a_kill_is_a_restore_error(v2, monkeypatch, tmp_path):
    res, _ = stuck_run(v2, monkeypatch, tmp_path, glreset=b"FAIL grSstOpen")
    assert res["quit"] == "killed" and "glreset9x after the kill: FAIL grSstOpen" in res["restore_error"]


def test_a_fault_dialog_is_closed_with_its_own_button_never_prockilled(v2, monkeypatch, tmp_path):
    res, box = stuck_run(v2, monkeypatch, tmp_path, focus=True, dlg="fault")
    assert box.typed == ""                                   # the dialog had the focus: no keys
    assert not [t for t in box.sent if t.startswith("PROCKILL")]
    assert res["quit"] == "fault closed" and res["fault_close"]["closed_with"] == "its Close button"
    assert "UICLICK 340 260" in box.sent and res["glreset"].startswith("OK")
    assert box.get(GD + "\\glide2x.dll") == b"MZ box glide2x" and "restore_error" not in res


def test_any_other_dialog_leaves_the_box_alone(v2, monkeypatch, tmp_path):
    res, box = stuck_run(v2, monkeypatch, tmp_path, focus=True, dlg="other")
    assert not [t for t in box.sent if t.startswith(("PROCKILL", "UICLICK", "UIKEY"))]
    assert res["quit"] == "left" and box.running is True
    assert "a dialog is up" in res["restore_error"] and "still running" in res["restore_error"]
    assert res["dialogs_at_quit"][0]["title"] == "QUAKE2"
    # the game folder is left as it is: our glide2x stays until a person has looked
    assert box.get(GD + "\\glide2x.dll") != b"MZ box glide2x"


def test_an_exception_before_the_save_loop_touches_no_file(v2, monkeypatch, tmp_path):
    # a box that dies after the guard: nothing was deleted, so nothing is "put back" over it
    glide, gl = staged(tmp_path, mglx=False)
    files = box_files()
    box = FakeBox(files, None, open(glide, "rb").read())
    real = box.send_command

    async def dies(text, binary_payload=None):
        if text == "PROCLIST":
            raise ConnectionResetError("box gone")
        return await real(text, binary_payload)

    box.send_command = dies
    with pytest.raises(ConnectionResetError):
        run_main(v2, monkeypatch, tmp_path, box,
                 ["--gl-driver", "mgl148", "--gl-dll", gl, "--dll", glide, "--cvar", "s_initsound=0"])
    assert box.files == {k.lower(): v for k, v in files.items()}


# ---- the box's chat client is never stopped (.243, 2026-12-23) ---------------------------------
# v2run.py stopped RETRO_CHAT.EXE with a PROCKILL before every run and started it again after. It
# is a console program: on Win98 its console is a WINOA386.MOD DOS VM, a PROCKILL orphans that VM,
# and Windows then will not shut down until someone is at the box. On .243 at 06:50 an orphaned
# WINOA386.MOD (pid 4294887043, its parent gone) was up, and the 07:07 reboot never came back
# (results/mglx1223/README.md). So the chat client is left running and every run records it.
# Each test below fails on the v2run.py before this change: a "PROCKILL <chat pid>" at the start,
# a "LAUNCH C:\RETRO_AGENT\retro_chat.exe" at the end, no "chat_client" record, and a DOS-box
# sweep that ran whatever window it would close.

CHAT_PID, CHAT_VM, AGENT_PID = 4294836000, 4294836100, 4294787963


def signed(pid):
    """WINLIST's view of a Win9x pid (PROCLIST's is unsigned)"""
    return pid - 2 ** 32 if pid >= 2 ** 31 else pid


def with_chat(box, window_pid=CHAT_PID, title="Retro Chat"):
    """`box` with the chat client running: RETRO_CHAT.EXE, the WINOA386.MOD VM its console lives in
    (PROCLIST, parent_pid) and its console window (WINLIST, signed pid: window_pid says which pid
    WINLIST gives it). A PROCKILL of it stops it, as on Win98. Every command is kept in box.cmds."""
    box.chat_up, box.cmds = True, []
    real = box.send_command

    async def send(text, binary_payload=None):
        box.cmds.append(text)
        verb, _, arg = text.partition(" ")
        st, d = await real(text, binary_payload)
        if verb == "PROCLIST" and st != 0xFF:
            ps = json.loads(d) + [
                {"name": "C:\\RETRO_AGENT\\RETRO_AGENT.EXE", "pid": AGENT_PID, "parent_pid": 4294780459}]
            if box.chat_up:
                ps += [{"name": "C:\\RETRO_AGENT\\RETRO_CHAT.EXE", "pid": CHAT_PID, "parent_pid": AGENT_PID},
                       {"name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "pid": CHAT_VM, "parent_pid": CHAT_PID}]
            d = json.dumps(ps).encode()
        elif verb == "WINLIST" and box.chat_up and st != 0xFF:
            j = json.loads(d)
            j["windows"].append({"hwnd": "0000039C", "title": title, "class": "tty", "pid": signed(window_pid)})
            d = json.dumps(j).encode()
        elif verb == "PROCKILL" and arg.strip() == str(CHAT_PID):
            box.chat_up = False
        return st, d

    box.send_command = send
    return box


def chat_cmds(box):
    return [t for t in box.cmds if t.startswith("PROCKILL %d" % CHAT_PID) or "retro_chat" in t.lower()]


def recording(box):
    """`box` with every command it is sent kept in box.cmds (with_chat keeps them already)"""
    if hasattr(box, "cmds"):
        return box
    box.cmds = []
    real = box.send_command

    async def send(text, binary_payload=None):
        box.cmds.append(text)
        return await real(text, binary_payload)
    box.send_command = send
    return box


def closes_nothing(box):
    """no window closed, answered or typed into: no UIKEY, UICLICK, CLICKSHOT or PROCKILL, and no
    WINKEY9X (win9xclose's closer) uploaded or started"""
    acts = [t for t in box.cmds if t.split(" ", 1)[0] in ("UIKEY", "UICLICK", "CLICKSHOT", "PROCKILL")
            or "WINKEY9X" in t.upper()]
    assert acts == [], acts
    return True


A_PERSON = [  # windows a person at .243 may have up (finding A of the review of 2026-12-23)
    {"hwnd": "00000A10", "title": "System Settings Change", "class": "#32770", "pid": -91234},
    {"hwnd": "00000A20", "title": "Confirm File Delete", "class": "#32770", "pid": -123929},
    {"hwnd": "00000A30", "title": "MS-DOS Prompt", "class": "tty", "pid": -80253},
]


def with_windows(box, before=(), after=()):
    """`box` whose WINLIST also shows `before` from the start and `after` once the game has run (a
    person who came to the box during the run); every command is kept in box.cmds"""
    recording(box)
    real = box.send_command

    async def send(text, binary_payload=None):
        st, d = await real(text, binary_payload)
        if text == "WINLIST" and st != 0xFF:
            j = json.loads(d)
            j["windows"] += list(before) + (list(after) if box.bat is not None else [])
            d = json.dumps(j).encode()
        return st, d
    box.send_command = send
    return box


def test_the_chat_client_is_left_running_and_the_run_says_so(v2, monkeypatch, tmp_path, capsys):
    glide, gl = staged(tmp_path)
    box = with_chat(FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG))
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert not [t for t in box.cmds if t.startswith("PROCKILL")], box.cmds   # a clean run kills nothing
    assert chat_cmds(box) == [] and box.chat_up                               # nor starts it again
    cc = res["chat_client"]
    assert cc["running"] is True and cc["pids"] == [CHAT_PID] and cc["vm_pids"] == [CHAT_VM]
    assert cc["image"] == "RETRO_CHAT.EXE" and cc["left_running"] is True and "WINOA386.MOD" in cc["why"]
    assert cc["after"] == {"running": True, "pids": [CHAT_PID], "vm_pids": [CHAT_VM]}
    # how WINLIST named its console (here: by the program's own pid)
    assert cc["windows"] == [{"hwnd": "0000039C", "title": "Retro Chat", "class": "tty", "pid": CHAT_PID}]
    assert res["dos_box_sweep"] == v2.SWEEP_NOT_RUN and box.sweeps == [] and closes_nothing(box)
    assert "restore_error" not in res and res["unverified"] == []
    assert "RETRO_CHAT.EXE runs (pid %d): left running" % CHAT_PID in capsys.readouterr().out


def test_a_box_without_the_chat_client_says_so_and_nothing_is_closed(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path)
    box = recording(FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG))
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    cc = res["chat_client"]
    assert cc["running"] is False and cc["pids"] == [] and cc["after"]["running"] is False
    assert res["dos_box_sweep"] == v2.SWEEP_NOT_RUN and box.sweeps == [] and "restore_error" not in res
    assert closes_nothing(box) and res["windows_before"] == res["windows_after"] == [
        {"kind": "shell", "hwnd": "00010010", "title": "Program Manager", "class": "Progman", "pid": 1}]


def test_a_kill_after_the_timedemo_kills_quake2_and_never_the_chat_client(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path, mglx=False)
    box = with_chat(StuckBox(box_files(), focus=False))
    res, _ = run_main(v2, monkeypatch, tmp_path, box,
                      ["--gl-driver", "mgl148", "--gl-dll", gl, "--dll", glide, "--cvar", "s_initsound=0"])
    assert res["quit"] == "killed" and res["glreset"].startswith("OK")
    assert [t for t in box.cmds if t.startswith("PROCKILL")] == ["PROCKILL 7"]   # quake2.exe only
    assert chat_cmds(box) == [] and box.chat_up and res["chat_client"]["after"]["running"] is True


def test_a_box_left_as_it_is_keeps_its_chat_client_and_the_error_says_nothing_of_it(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path, mglx=False)
    box = with_chat(StuckBox(box_files(), focus=True, dlg="other"))
    res, _ = run_main(v2, monkeypatch, tmp_path, box,
                      ["--gl-driver", "mgl148", "--gl-dll", gl, "--dll", glide, "--cvar", "s_initsound=0"])
    assert res["quit"] == "left" and "still running" in res["restore_error"]
    assert not [t for t in box.cmds if t.startswith(("PROCKILL", "UICLICK", "UIKEY"))]
    assert "retro_chat" not in res["restore_error"].lower() and chat_cmds(box) == []
    assert box.chat_up and res["chat_client"]["after"]["running"] is True and box.sweeps == []


def test_the_chat_console_on_its_vm_is_the_chat_clients_and_nothing_closes_it(v2, monkeypatch, tmp_path):
    # Which pid WINLIST gives a live console program's window on .243 is not observed for the chat
    # client (the agent's console carries the agent's pid; an orphaned console its WINOA386.MOD's).
    # The premise, on scripts/fleet/win9xclose.py itself: it spares the pids of RETRO_AGENT and
    # RETRO_CHAT and the title 'retro_chat', and the chat client titles its console "Retro Chat" -
    # so a console WINLIST pins on the VM is one its sweep would close (WINKEY9X ... CLOSE). That is
    # one reason v2run no longer runs the sweep at all (finding A of the review of 2026-12-23).
    real = _win9xclose_real()
    mine = real.agent_pids(json.dumps([
        {"name": "C:\\RETRO_AGENT\\RETRO_AGENT.EXE", "pid": AGENT_PID},
        {"name": "C:\\RETRO_AGENT\\RETRO_CHAT.EXE", "pid": CHAT_PID},
        {"name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "pid": CHAT_VM, "parent_pid": CHAT_PID}]))
    console = {"title": "Retro Chat", "class": "tty"}
    assert real.foreign([dict(console, pid=signed(CHAT_VM))], mine) == [console]     # it would close it
    assert real.foreign([dict(console, pid=signed(CHAT_PID))], mine) == []          # by the program's pid: spared
    glide, gl = staged(tmp_path)
    box = with_chat(FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG),
                    window_pid=CHAT_VM)
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert box.sweeps == [] and closes_nothing(box) and res["dos_box_sweep"] == v2.SWEEP_NOT_RUN
    assert res["chat_client"]["windows"][0]["pid"] == CHAT_VM                   # unsigned, as box243 gives it
    assert [w["kind"] for w in res["windows_after"]] == ["shell", "chat"]       # the chat client's: no stop
    assert box.chat_up and chat_cmds(box) == [] and "restore_error" not in res


def test_a_chat_client_gone_after_the_run_is_a_restore_error_and_nothing_starts_it(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path)
    box = with_chat(FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG))
    game = box.run_game

    def a_person_closes_the_chat_client():
        game()
        box.chat_up = False
    box.run_game = a_person_closes_the_chat_client
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert "RETRO_CHAT.EXE was running when the run began (pid %d) and is not now" % CHAT_PID \
        in res["restore_error"]
    assert res["dos_box_sweep"] == v2.SWEEP_NOT_RUN and box.sweeps == [] and closes_nothing(box)
    assert chat_cmds(box) == [] and res["chat_client"]["after"]["running"] is False


def test_another_chat_client_after_the_run_is_a_restore_error(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path)
    box = with_chat(FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG))
    real = box.send_command

    async def restarted(text, binary_payload=None):
        st, d = await real(text, binary_payload)
        if text == "PROCLIST" and box.bat is not None:          # after the game ran
            d = d.replace(str(CHAT_PID).encode(), b"4294836444")
        return st, d
    box.send_command = restarted
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert "ran as pid %d when the run began and as pid 4294836444 now" % CHAT_PID in res["restore_error"]


def _box243():
    spec = importlib.util.spec_from_file_location("box243_for_v2run", V2 / "tools" / "box243.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


WINDOW_PROCS = [
    {"name": "C:\\WINDOWS\\EXPLORER.EXE", "pid": 4294843367},
    {"name": "C:\\RETRO_AGENT\\RETRO_AGENT.EXE", "pid": AGENT_PID, "parent_pid": 4294780459},
    {"name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "pid": 4294787719, "parent_pid": AGENT_PID},
    {"name": "C:\\RETRO_AGENT\\RETRO_CHAT.EXE", "pid": CHAT_PID, "parent_pid": 4294843367},
    {"name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "pid": CHAT_VM, "parent_pid": CHAT_PID},
    {"name": "C:\\WINDOWS\\SYSTEM\\BLANK SCREEN.SCR", "pid": 4294700000, "parent_pid": 4294843367},
]
EVERY_KIND = [   # .243's own windows (2026-12-23 06:50) and the ones a person or the job may add
    {"hwnd": "00000190", "title": "C:\\RETRO_~1\\TIMER9X.EXE 2000 C:\\RETRO_AGENT\\TIMER9X.TXT", "class": "tty",
     "pid": signed(AGENT_PID)},
    {"hwnd": "00000191", "title": "NETMAP \\\\nas\\files Z: fleet password123", "class": "tty",
     "pid": signed(AGENT_PID)},
    {"hwnd": "000001A0", "title": "Retro Chat", "class": "tty", "pid": signed(CHAT_PID)},
    {"hwnd": "000001A1", "title": "", "class": "tty", "pid": signed(CHAT_VM)},
    {"hwnd": "000001A2", "title": "Retro Chat", "class": "tty", "pid": 77},
    {"hwnd": "00000104", "title": "Program Manager", "class": "Progman", "pid": -123929},
    {"hwnd": "00000105", "title": "Welcome to Windows 98", "class": "Welcome", "pid": -123929},
    {"hwnd": "00000106", "title": "", "class": "WindowsScreenSaverClass", "pid": 5},
    {"hwnd": "00000107", "title": "Blank Screen", "class": "X", "pid": signed(4294700000)},
    {"hwnd": "00000108", "title": "Finished - RUN", "class": "tty", "pid": -80000},
    {"hwnd": "00000109", "title": "COMMAND", "class": "tty", "pid": -80001},
    {"hwnd": "0000010A", "title": "finished - command ", "class": "tty", "pid": -80002},
    {"hwnd": "0000010B", "title": "Program Manager", "class": "tty", "pid": -80003},
    {"hwnd": "0000010C", "title": "Shut Down Windows", "class": "#32770", "pid": -123929},
    {"hwnd": "0000010D", "title": "Notepad - README.TXT", "class": "Notepad", "pid": -80004},
    {"hwnd": "0000010E", "title": "", "class": "tty", "pid": -80005},
] + A_PERSON


def test_v2run_judges_windows_as_box243_does(v2):
    """the window kinds v2run stops on are box243's (its check before and after each batch): the
    same constants, and the same kind and masked title for every window"""
    b = _box243()
    assert set(v2.JOB_TITLES) == b.JOB_WINDOWS and set(v2.SHELL_WINDOWS) == b.SHELL_WINDOWS
    assert set(v2.SHELL_TITLES) == b.SHELL_TITLES and v2.TITLE_SECRET_RE.pattern == b.SECRET_RE.pattern
    assert (v2.AGENT_IMAGE, v2.CHAT_IMAGE, v2.CHAT_TITLE.upper()) == (b.AGENT, b.CHAT, "RETRO CHAT")
    for procs in (WINDOW_PROCS, [p for p in WINDOW_PROCS if "RETRO_CHAT" not in p["name"]]):
        assert v2.window_kinds(EVERY_KIND, procs) == b.classify_windows(EVERY_KIND, procs)
    kinds = [k["kind"] for k in v2.window_kinds(EVERY_KIND, WINDOW_PROCS)]
    assert kinds == ["agent", "agent", "chat", "chat", "chat", "shell", "shell", "screensaver", "screensaver",
                     "job", "job", "job", "other", "dialog", "other", "other", "dialog", "dialog", "other"]
    assert v2.window_kinds(EVERY_KIND, WINDOW_PROCS)[1]["title"] == "<masked>"     # a NETMAP line, password and all
    # with no chat client running, its title alone is a person's window, not the chat client's
    nochat = [p for p in WINDOW_PROCS if "RETRO_CHAT" not in p["name"]]
    assert v2.window_kinds([EVERY_KIND[4]], nochat)[0]["kind"] == "other"


def test_the_window_verdict_reads_and_never_guesses(v2):
    ps = json.dumps(WINDOW_PROCS)
    wl = lambda ws: json.dumps({"windows": ws, "foreground": {}})
    v = v2.window_verdict(wl(EVERY_KIND), ps)
    assert v["unreadable"] is None and [w["kind"] for w in v["windows"]].count("agent") == 0
    assert [w["title"] for w in v["foreign"]] == ["Program Manager", "Shut Down Windows", "Notepad - README.TXT",
                                                  "", "System Settings Change", "Confirm File Delete",
                                                  "MS-DOS Prompt"]
    assert [w["title"] for w in v["job"]] == ["Finished - RUN", "COMMAND", "finished - command "]
    quiet = v2.window_verdict(wl(EVERY_KIND[:3] + EVERY_KIND[5:6]), ps)
    assert quiet["foreign"] == [] and quiet["job"] == [] and quiet["unreadable"] is None
    assert v2.window_verdict(json.dumps(EVERY_KIND[:1]), ps)["unreadable"] is None     # an older agent's bare list
    assert v2.window_verdict(None, ps)["unreadable"] == "WINLIST could not be read"
    assert v2.window_verdict("not json", ps)["unreadable"].startswith("WINLIST could not be read (")
    assert v2.window_verdict(wl(EVERY_KIND), "not json")["unreadable"].startswith("PROCLIST could not be read (")
    full = [dict(EVERY_KIND[5], hwnd="%08X" % i) for i in range(v2.WINLIST_CAP)]
    assert "its cap" in v2.window_verdict(wl(full), ps)["unreadable"]
    assert v2.window_verdict(wl(full[:-1]), ps)["unreadable"] is None


@pytest.mark.parametrize("win", A_PERSON, ids=lambda w: w["title"])
def test_a_window_a_person_opened_during_the_run_is_left_alone_and_stops_the_batch(v2, monkeypatch, tmp_path, win):
    """Finding A of the review of 2026-12-23: until then win9xclose's sweep ran after every cell -
    WM_CLOSE + "Y" to a person's DOS prompt, RETURN to their "System Settings Change" (restart now?)
    or "Confirm File Delete". Now nothing is closed, answered or typed, and the run is a
    restore_error (v2batch stops); everything the run changed is still put back."""
    glide, gl = staged(tmp_path)
    box = with_windows(with_chat(FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG)),
                       after=[win])
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert box.sweeps == [] and closes_nothing(box) and res["dos_box_sweep"] == v2.SWEEP_NOT_RUN
    assert not [t for t in box.cmds if t.startswith("UPLOAD") and "WINKEY" in t.upper()]
    assert "a window this run did not open is up after it: %r (class %s" % (win["title"], win["class"]) \
        in res["restore_error"] and "left alone, nothing closed" in res["restore_error"]
    assert [w["title"] for w in res["windows_not_the_jobs"]] == [win["title"]]
    assert box.get(GD + "\\baseq2\\config.cfg") == BOX_CFG and box.get(GD + "\\glide2x.dll") == b"MZ box glide2x"
    assert box.chat_up and chat_cmds(box) == []


@pytest.mark.parametrize("win", A_PERSON, ids=lambda w: w["title"])
def test_a_window_not_the_jobs_before_the_launch_refuses_the_run_with_nothing_changed(v2, monkeypatch, tmp_path, win):
    glide, gl = staged(tmp_path)
    files = box_files()
    box = with_windows(FakeBox(files, mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG), before=[win])
    with pytest.raises(v2.Refused, match="before the launch"):
        run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert box.cmds == ["HWPROFILE", "PROCLIST", "WINLIST"], box.cmds      # read only; changed nothing
    assert box.files == {k.lower(): v for k, v in files.items()} and box.bat is None and box.sweeps == []
    (out,) = sorted((tmp_path / "results").iterdir())
    res = json.loads((out / "results.json").read_text())
    assert "a window this run did not open is up: %r" % win["title"] in res["refused"]
    assert res["launched"] is False and "restore_error" not in res
    assert [w["title"] for w in res["windows_before"] if w["kind"] in ("dialog", "other")] == [win["title"]]


def test_the_jobs_own_dos_box_left_open_is_reported_and_left_alone(v2, monkeypatch, tmp_path):
    glide, gl = staged(tmp_path)
    left = {"hwnd": "00000B10", "title": "Finished - RUN", "class": "tty", "pid": -80253}
    saver = {"hwnd": "00000B20", "title": "", "class": "WindowsScreenSaverClass", "pid": -80300}
    box = with_windows(with_chat(FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG)),
                       after=[left, saver])
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert res["dos_boxes_left"] == ["Finished - RUN"] and "restore_error" not in res
    assert closes_nothing(box) and res["unverified"] == [] and res["launched"] is True
    assert [w["kind"] for w in res["windows_after"]] == ["shell", "chat", "job", "screensaver"]


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("how", ["error", "full"])
def test_a_winlist_that_cannot_show_a_persons_window_stops_the_run(v2, monkeypatch, tmp_path, when, how):
    glide, gl = staged(tmp_path)
    box = recording(FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), log=GOOD_LOG))
    real = box.send_command

    async def send(text, binary_payload=None):
        st, d = await real(text, binary_payload)
        if text == "WINLIST" and (when == "before" or box.bat is not None):
            if how == "error":
                return 0xFF, b"ERR WINLIST failed"
            j = json.loads(d)
            j["windows"] += [{"hwnd": "%08X" % i, "title": "Finished - RUN", "class": "tty", "pid": -9}
                             for i in range(70)]
            return st, json.dumps(j).encode()
        return st, d
    box.send_command = send
    want = "WINLIST could not be read" if how == "error" else "its cap"
    if when == "before":
        with pytest.raises(v2.Refused, match=want):
            run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
        assert box.bat is None
        return
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert want in res["restore_error"] and "restore not verified" in res["restore_error"]
    assert closes_nothing(box) and box.get(GD + "\\glide2x.dll") == b"MZ box glide2x"


def test_a_fault_dialog_that_is_not_quake2s_is_left_alone(v2, monkeypatch, tmp_path):
    """quake2.exe will not quit and a fault dialog is up - another program's (a person's): it is
    left alone, quake2.exe is not killed under it, and the batch stops"""
    glide, gl = staged(tmp_path, mglx=False)
    box = StuckBox(box_files(), focus=True, dlg="fault")
    box.fault_text = FAULT_TEXT.replace('"QUAKE2"', '"Notepad"')
    res, _ = run_main(v2, monkeypatch, tmp_path, box,
                      ["--gl-driver", "mgl148", "--gl-dll", gl, "--dll", glide, "--cvar", "s_initsound=0"])
    assert not [t for t in box.sent if t.startswith(("PROCKILL", "UICLICK", "UIKEY"))]
    assert res["quit"] == "left" and box.running is True
    assert "not quake2.exe's" in res["fault_close"]["what"] and "still running" in res["restore_error"]


def test_the_chat_client_is_read_from_proclist(v2):
    ps = json.dumps([{"name": "C:\\RETRO_AGENT\\retro_chat.exe", "pid": CHAT_PID, "parent_pid": AGENT_PID},
                     {"name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "pid": CHAT_VM, "parent_pid": CHAT_PID},
                     {"name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "pid": 4294787719, "parent_pid": AGENT_PID}])
    assert v2.chat_client(ps) == {"running": True, "pids": [CHAT_PID], "vm_pids": [CHAT_VM]}
    assert v2.chat_client(json.dumps({"processes": []})) == {"running": False, "pids": [], "vm_pids": []}
    chat = v2.chat_client(ps)
    assert v2.is_chat_window({"title": "x", "pid": signed(CHAT_VM)}, chat)
    assert not v2.is_chat_window({"title": "x", "pid": signed(4294787719)}, chat)   # the agent's VM
    assert not v2.is_chat_window({"title": "Retro Chat", "pid": 1}, v2.chat_client("[]"))


def test_v2run_kills_nothing_but_quake2_and_starts_no_chat_client():
    src = (V2 / "v2run.py").read_text()
    assert src.count('"PROCKILL %d"') == 1                      # Box.kill, the one PROCKILL
    assert re.findall(r"box\.kill\(([^)]*)\)", src) == ["IMAGE"]   # and it is called for quake2.exe
    assert not re.search(r"LAUNCH[^\n]*retro_chat", src, re.I)


def test_v2run_closes_answers_and_types_into_no_window_but_quake2s():
    """finding A of the review of 2026-12-23: no win9xclose, no WINKEY9X, and every command that
    clicks, types or kills sits in the one place that acts on quake2.exe (quit_game: typed only
    while it has the focus; fault_close: its own fault dialog's buttons; Box.kill)"""
    src = (V2 / "v2run.py").read_text()
    tree = ast.parse(src)
    imported = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names] + \
        [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert "hlrun" in imported and not [m for m in imported if "win9xclose" in m], imported
    assert "close_dos_boxes(" not in src and not re.search(r"LAUNCH[^\n]*WINKEY", src, re.I)
    acts = {}

    def walk(node, fn):
        for ch in ast.iter_child_nodes(node):
            f = ch.name if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn
            if isinstance(ch, ast.Constant) and isinstance(ch.value, str) and \
                    re.match(r"(UIKEY|UICLICK|CLICKSHOT|PROCKILL)\b", ch.value):
                acts.setdefault(f, []).append(ch.value)
            walk(ch, f)
    walk(tree, None)
    assert set(acts) == {"quit_game", "fault_close", "kill"}, acts


# ---- v2batch.py: the box's own config.cfg, before the first cell and after the last -------------

@pytest.fixture(scope="module")
def v2b():
    sys.path.insert(0, str(V2))
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("v2batch", V2 / "v2batch.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:  # pragma: no cover
        pytest.skip(f"v2batch.py does not import here ({e}) - NOT checked")
    return m


def test_the_batch_reads_the_game_dir_its_cells_run_in(v2b):
    assert v2b.game_dir_of({"common": ["--game-dir", "E:\\GAMES\\Quake2Win9x\\"], "cells": []}) == GD
    assert v2b.game_dir_of({"cells": [{"label": "x", "args": []}]}) == "C:\\Games\\Quake2Win9x"
    assert v2b.game_dir_of({"common": ["--game-dir", "C:\\Q2"],
                            "cells": [{"label": "x", "args": ["--game-dir", "D:\\Q2"]}]}) == "D:\\Q2"
    for name in ("mglx_m1load", "mglx_shot", "mglx_gate"):
        assert v2b.game_dir_of(json.loads((V2 / "plans" / (name + ".json")).read_text())) == GD


def _deployhold():
    sys.path.insert(0, str(ROOT / "scripts" / "fleet"))
    import deployhold
    return deployhold


def run_batch(v2b, monkeypatch, tmp_path, box, plan, after_cell=None, cell_res=None, argv=()):
    """v2batch.main() with the box faked, each v2run.py cell faked (it writes a results.json), no
    safe-reboot.py or GAMESYNC, and the deployhold files in tmp_path/holds (a `deployhold.py`
    subprocess is run as the CLI would run it, there): what is left is the batch's own bookkeeping.
    cell_res(label) -> (rc, extra results) for a cell that ends otherwise than well"""
    import subprocess as real_subprocess
    events = []
    real_send = box.send_command
    dh = _deployhold()
    monkeypatch.setattr(dh, "HOLD_DIR", str(tmp_path / "holds"))
    monkeypatch.setattr(v2b, "HOLD_DIR", str(tmp_path / "holds"), raising=False)

    async def send(text, binary_payload=None):
        events.append(("agent", text))
        return await real_send(text, binary_payload)

    box.send_command = send
    count = [0]

    def run(args, **kw):
        if "deployhold.py" in " ".join(map(str, args)):
            k = [i for i, x in enumerate(args) if str(x).endswith("deployhold.py")][0]
            events.append(("deployhold", [str(x) for x in args[k + 1:]]))
            try:
                rc = dh.main([str(x) for x in args[k + 1:]])
            except Exception:  # noqa: BLE001 - the CLI dies with a traceback: exit 1
                rc = 1
            if kw.get("check") and rc:
                raise real_subprocess.CalledProcessError(rc, args)
            return types.SimpleNamespace(returncode=rc, stdout="", stderr="")
        if args[0] == "journalctl":
            events.append(("journal", args))
            return types.SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(
                {"MESSAGE": "claimed fake:9898", "_SYSTEMD_USER_UNIT": "retro-chat-daemon.service",
                 "__REALTIME_TIMESTAMP": str(int(1e6 * (time.time() - 1)))}) + "\n")
        events.append(("argv", args))
        label = args[args.index("--label") + 1]
        count[0] += 1
        events.append(("cell", label))
        d = tmp_path / "results" / ("20261222-0100%02d_%s" % (count[0], label))
        d.mkdir()
        res = {"label": label, "fps": 22.0, "gl_driver": "mglx", "glide": {"glide2x.dll": "g md5 " + "c" * 32},
               "gl_dll": {"md5": "b" * 32}, "mglx": {"expected": "mglx 0.1.7"}, "pins": dict(_PINS),
               "dialogs_after": [], "unverified": []}
        rc = 0
        if cell_res:
            rc, extra = cell_res(label)
            res.update(extra)
        (d / "results.json").write_text(json.dumps(res))
        if after_cell:
            after_cell(label, box)
        return types.SimpleNamespace(returncode=rc, stdout="", stderr="")

    async def idle(*a, **k):
        return {"state": "idle"}

    monkeypatch.setattr(v2b, "HERE", str(tmp_path))
    monkeypatch.setattr(v2b, "RetroConnection", lambda host, port: box)
    monkeypatch.setattr(v2b, "subprocess", types.SimpleNamespace(run=run))
    monkeypatch.setattr(v2b, "wait_sync_idle", idle)
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(plan))
    monkeypatch.setattr(sys, "argv", ["v2batch.py", "--host", "fake", "--plan", str(p)] + list(argv))
    before = set((tmp_path / "results").glob("batch_*")) if (tmp_path / "results").is_dir() else set()
    rc = asyncio.run(v2b.main())
    (bdir,) = set((tmp_path / "results").glob("batch_*")) - before
    return rc, bdir, events


PLAN = {"name": "t", "why": "test", "common": ["--game-dir", GD],
        "cells": [{"label": "mglx_1", "args": []}, {"label": "z_restore", "timing": False, "args": []}]}


def test_the_batch_keeps_the_boxs_config_cfg_from_before_the_first_cell(v2b, monkeypatch, tmp_path):
    box = FakeBox(box_files())
    restored = b'// generated by quake, do not modify\r\nset gl_driver "3dfxgl"\r\nset vid_ref "gl"\r\n'

    def z(label, b):
        if label == "z_restore":
            b.files[(GD + "\\baseq2\\config.cfg").lower()] = restored

    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, box, PLAN, z)
    assert rc == 0
    cfg = "DOWNLOAD " + GD + "\\baseq2\\config.cfg"
    # before the first cell, and after the last
    assert events.index(("agent", cfg)) < events.index(("cell", "mglx_1"))
    assert [e for e in events if e[0] == "agent"][-1] == ("agent", cfg)
    assert events.index(("cell", "z_restore")) < len(events) - 1
    assert (bdir / "config_before.cfg").read_bytes() == BOX_CFG
    assert (bdir / "config_after.cfg").read_bytes() == restored
    summ = json.loads((bdir / "summary.json").read_text())
    assert summ["reboot"] is False and summ["config_cfg"]["path"] == GD + "\\baseq2\\config.cfg"
    assert summ["config_cfg"]["before"]["gl_driver"] == "3dfxgl"
    assert summ["config_cfg"]["before"]["pins_seen"]["gl_ext_multitexture"] == "0"
    assert summ["config_cfg"]["after"]["file"] == "config_after.cfg"
    row = summ["cells"][0]
    assert row["gl_dll_md5"] == "b" * 32 and row["mglx"] == "mglx 0.1.7"
    assert row["pins"] == dict(_PINS) and row["dialogs_after"] == []
    md = (bdir / "summary.md").read_text()
    assert "config.cfg before: gl_driver 3dfxgl" in md and "config.cfg after: gl_driver 3dfxgl" in md


def test_a_box_with_no_config_cfg_is_recorded_as_none(v2b, monkeypatch, tmp_path):
    rc, bdir, _ = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files(cfg=None)), PLAN)
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 0 and summ["config_cfg"]["before"] is None and summ["config_cfg"]["after"] is None
    assert not (bdir / "config_before.cfg").exists()
    assert "config.cfg before: none" in (bdir / "summary.md").read_text()


def test_no_cell_runs_when_the_boxs_config_cfg_cannot_be_read(v2b, monkeypatch, tmp_path):
    box = FakeBox(box_files())

    async def dead(text, binary_payload=None):
        raise ConnectionResetError("box gone")

    box.send_command = dead
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, box, PLAN)
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 1 and "could not be read before the first cell" in summ["stopped"]
    assert summ["cells"] == [] and not [e for e in events if e[0] == "cell"]
    assert "error" in summ["config_cfg"]["after"]


# ---- v2batch.py: the review of 2026-12-23 (R2 1, 2, 3) ------------------------------------------
GOOD_BOX = {"glide2x.dll": hashlib.md5(b"MZ box glide2x").hexdigest(), "3dfxgl.dll": hashlib.md5(b"MZ 1.48").hexdigest(),
            "absent": ["mglx.dll", "mgl332.dll", "mgl148.dll"]}


def plan_with(**kw):
    p = dict(PLAN, **kw)
    return json.loads(json.dumps(p))


# ---- the batch's deployhold (finding C of the review of 2026-12-23) -----------------------------

def hold_file(tmp_path, ip="fake"):
    p = tmp_path / "holds" / (ip + ".json")
    return json.loads(p.read_text()) if p.exists() else None


def put_hold(tmp_path, by, minutes, why="x", ip="fake"):
    (tmp_path / "holds").mkdir(exist_ok=True)
    until = time.time() + minutes * 60
    rec = {"ip": ip, "by": by, "why": why, "until": until,
           "until_text": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(until))}
    (tmp_path / "holds" / (ip + ".json")).write_text(json.dumps(rec))
    return rec


def test_the_batchs_cli_holder_is_the_one_deployhold_writes(v2b, monkeypatch, tmp_path):
    dh = _deployhold()
    monkeypatch.setattr(dh, "HOLD_DIR", str(tmp_path / "holds"))
    assert dh.main(["hold", "1.2.3.4", "5", "a", "job"]) == 0
    assert dh.read("1.2.3.4")[0]["by"] == v2b.cli_holder()


def test_with_no_hold_the_batch_holds_the_box_itself_and_releases_only_that(v2b, monkeypatch, tmp_path):
    seen = []
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files()), PLAN,
                                 after_cell=lambda label, b: seen.append(hold_file(tmp_path)))
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 0 and len(seen) == 2 and all(h["by"].startswith("v2batch.py pid ") for h in seen)
    assert summ["hold"]["mode"] == "own" and summ["hold"]["released"] is True
    assert hold_file(tmp_path) is None and summ["hold"]["after"] == "no hold"
    assert not [e for e in events if e[0] == "deployhold"]          # in-process, never the CLI


@pytest.mark.parametrize("by,argv", [(None, ()), ("coordinator v2-hw-1223-night", ("--job-hold",
                                                                                 "coordinator v2-hw-1223-night"))])
def test_the_jobs_hold_survives_the_batch_untouched(v2b, monkeypatch, tmp_path, by, argv):
    job = put_hold(tmp_path, by or v2b.cli_holder(), 720, why="v2-mglx-m1-243 job")
    seen = []
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files()), PLAN,
                                 after_cell=lambda label, b: seen.append(hold_file(tmp_path)), argv=argv)
    summ = json.loads((bdir / "summary.json").read_text())
    assert seen == [job, job] and hold_file(tmp_path) == job, "the job's hold was shortened or released"
    assert rc == 0
    assert summ["hold"]["mode"] == "job" and summ["hold"]["released"] is False
    assert summ["hold"]["after"].startswith("held by %s until " % job["by"])


def test_another_jobs_hold_refuses_the_batch_and_is_left_alone(v2b, monkeypatch, tmp_path):
    other = put_hold(tmp_path, "v56k_aa_round.py pid 4242", 30, why="benchmark round cfg 5")
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files()), PLAN)
    summ = json.loads((bdir / "summary.json").read_text())
    assert hold_file(tmp_path) == other, "another job's hold was changed or lifted"
    assert rc == 1 and "REFUSED: fake is held by v56k_aa_round.py pid 4242" in summ["stopped"]
    assert summ["hold"]["released"] is False
    assert not [e for e in events if e[0] in ("cell", "agent")]              # nothing touched the box


def test_a_job_hold_too_short_for_the_next_cell_stops_the_batch_and_is_kept(v2b, monkeypatch, tmp_path):
    put_hold(tmp_path, v2b.cli_holder(), 720)
    plan = plan_with(cells=[{"label": "a_1", "args": []}, {"label": "a_2", "args": []},
                            {"label": "z_restore", "timing": False, "args": []}])

    def nearly_out(label, b):
        if label == "a_1":
            put_hold(tmp_path, v2b.cli_holder(), 5)
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files()), plan, after_cell=nearly_out)
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 1 and "the job's hold on fake ends at" in summ["stopped"] and "refresh it" in summ["stopped"]
    assert [e[1] for e in events if e[0] == "cell"] == ["a_1"]
    assert hold_file(tmp_path)["by"] == v2b.cli_holder() and summ["hold"]["released"] is False


def test_a_hold_another_job_took_after_ours_lapsed_is_never_released_by_us(v2b, monkeypatch, tmp_path):
    plan = plan_with(cells=[{"label": "a_1", "args": []}, {"label": "a_2", "args": []},
                            {"label": "z_restore", "timing": False, "args": []}])
    taken = {}

    def lapse_and_take(label, b):
        if label == "a_1":
            taken.update(put_hold(tmp_path, "someone else", 60))
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files()), plan, after_cell=lapse_and_take)
    summ = json.loads((bdir / "summary.json").read_text())
    assert hold_file(tmp_path) == taken, "the hold another job took was lifted"
    assert rc == 1 and "could not be refreshed" in summ["stopped"] and "someone else" in summ["stopped"]
    assert summ["hold"]["released"] is False


def test_the_batch_reads_the_game_folder_back_and_says_when_it_is_wrong(v2b, monkeypatch, tmp_path):
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files()), plan_with(box_final=GOOD_BOX))
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 0 and summ["box_final"]["match"] is True and summ["box_final"]["why"] == []
    assert summ["box_initial"]["md5"]["glide2x.dll"] == GOOD_BOX["glide2x.dll"]
    # the downloads of the game folder: before the first cell and after the last
    dl = [i for i, e in enumerate(events) if e == ("agent", "DOWNLOAD " + GD + "\\GLIDE2X.DLL")
          or e == ("agent", "DOWNLOAD " + GD + "\\glide2x.dll")]
    cells = [i for i, e in enumerate(events) if e[0] == "cell"]
    assert dl and dl[0] < cells[0] and dl[-1] > cells[-1]
    # host contacts are recorded, per cell too
    assert summ["host_contacts"]["counts"] == {"retro-chat-daemon": 1}
    # a stale DLL left after the last cell: summary, banner, gate
    sub2 = tmp_path / "two"
    sub2.mkdir()

    def stale(label, b):
        if label == "z_restore":
            b.files[(GD + "\\mglx.dll").lower()] = b"MZ left"
            b.files[(GD + "\\glide2x.dll").lower()] = b"MZ other glide2x"
    rc, bdir, _ = run_batch(v2b, monkeypatch, sub2, FakeBox(box_files()), plan_with(box_final=GOOD_BOX), stale)
    summ = json.loads((bdir / "summary.json").read_text())
    assert summ["box_final"]["match"] is False
    why = "; ".join(summ["box_final"]["why"])
    assert "glide2x.dll is" in why and "mglx.dll is in the game folder" in why
    assert "THE GAME FOLDER IS NOT AS IT SHOULD BE" in (bdir / "batch.log").read_text()
    sys.path.insert(0, str(V2))
    import gate
    assert gate.box_final_problems(summ)


def test_the_batch_refuses_a_box_that_is_not_as_the_plan_expects(v2b, monkeypatch, tmp_path):
    files = box_files()
    files[GD + "\\mgl148.dll"] = b"MZ stale"
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(files), plan_with(box_final=GOOD_BOX))
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 1 and "not as the plan expects before the first cell" in summ["stopped"]
    assert not [e for e in events if e[0] == "cell"]


def test_any_nonzero_exit_stops_the_batch_and_says_why(v2b, monkeypatch, tmp_path):
    plan = plan_with(cells=[{"label": "a_1", "args": []}, {"label": "a_2", "args": []},
                            {"label": "z_restore", "timing": False, "args": []}])
    refused = "REFUSED: this run stages mglx over a glide2x.dll that exports _fxV2XGetTransport@4"
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files()), plan,
                                 cell_res=lambda l: (3, {"refused": refused}) if l == "a_1" else (0, {}))
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 1 and "v2run exit 3" in summ["stopped"] and refused in summ["stopped"]
    assert [e[1] for e in events if e[0] == "cell"] == ["a_1"]


def test_a_kill_or_a_fault_stops_the_batch_and_the_next_one_needs_a_reboot(v2b, monkeypatch, tmp_path):
    plan = plan_with(cells=[{"label": "a_1", "args": []}, {"label": "a_2", "args": []},
                            {"label": "z_restore", "timing": False, "args": []}])
    for sub_, extra, word in (("k", {"killed": True, "quit": "killed", "note": "quake2.exe had to be killed"},
                               "needed a kill"),
                              ("f", {"quit": "fault closed", "note": "quake2.exe faulted"}, "faulted")):
        d = tmp_path / sub_
        d.mkdir()
        rc, bdir, events = run_batch(v2b, monkeypatch, d, FakeBox(box_files()), plan,
                                     cell_res=lambda l, e=extra: (0, e) if l == "a_1" else (0, {}))
        summ = json.loads((bdir / "summary.json").read_text())
        assert rc == 1 and word in summ["stopped"] and summ["needs_reboot"] is True, sub_
        # the next batch on that host refuses without --reboot, and passes the need on
        rc2, bdir2, ev2 = run_batch(v2b, monkeypatch, d, FakeBox(box_files()), PLAN)
        summ2 = json.loads((bdir2 / "summary.json").read_text())
        assert rc2 == 1 and "run this one with --reboot" in summ2["stopped"] and summ2["needs_reboot"] is True
        assert not [e for e in ev2 if e[0] == "cell"]
        # a refused plan does not lose it either
        rc3, bdir3, _ = run_batch(v2b, monkeypatch, d, FakeBox(box_files()), plan_with(step="X"))
        summ3 = json.loads((bdir3 / "summary.json").read_text())
        assert rc3 == 1 and "REFUSED" in summ3["stopped"] and summ3["needs_reboot"] is True


def test_a_window_that_is_not_the_jobs_after_a_cell_stops_the_batch(v2b, monkeypatch, tmp_path):
    """finding A of the review of 2026-12-23: v2run leaves a person's window alone and says so in
    restore_error - the batch must stop there, before its next cell, and keep the hold rules"""
    plan = plan_with(cells=[{"label": "a_1", "args": []}, {"label": "a_2", "args": []},
                            {"label": "z_restore", "timing": False, "args": []}])
    err = ("a window this run did not open is up after it: 'System Settings Change' (class #32770, pid "
           "4294876062) - left alone, nothing closed (a person at the box, or a fault)")
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files()), plan,
                                 cell_res=lambda l: (0, {"restore_error": err}) if l == "a_1" else (0, {}))
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 1 and summ["stopped"] == "cell 1 (a_1): " + err and summ["needs_reboot"] is False
    assert [e[1] for e in events if e[0] == "cell"] == ["a_1"]


def test_a_batch_from_before_the_field_that_needed_a_kill_counts(v2b):
    assert v2b.previous_needs_reboot({"stopped": "cell 4 (mglx_2) needed a kill: DirectSound ..."}) is True
    assert v2b.previous_needs_reboot({"stopped": None}) is False and v2b.previous_needs_reboot(None) is False
    assert v2b.previous_needs_reboot({"needs_reboot": False, "stopped": "x needed a kill"}) is False
    for res, want in (({"killed": True}, True), ({"quit": "fault closed"}, True), ({"quit": "left"}, True),
                      ({"restore_error": "glreset9x answered ERR"}, True), ({"quit": "console quit"}, False),
                      ({}, False)):
        assert v2b.needs_reboot(res) is want, res


def test_the_plan_is_judged_before_the_box_is_touched(v2b, monkeypatch, tmp_path):
    rc, bdir, events = run_batch(v2b, monkeypatch, tmp_path, FakeBox(box_files()),
                                 plan_with(cells=[{"label": "m_1", "args": ["--gl-driver", "mglx"]},
                                                  {"label": "z_restore", "timing": False, "args": []}]))
    summ = json.loads((bdir / "summary.json").read_text())
    assert rc == 1 and 'says no "step"' in summ["stopped"]
    assert not [e for e in events if e[0] in ("cell", "agent")]


def write_pinned(tmp_path, name, data):
    (tmp_path / name).write_bytes(data)
    return hashlib.md5(data).hexdigest()


def test_plan_problems(v2b, monkeypatch, tmp_path):
    monkeypatch.setattr(v2b, "HERE", str(tmp_path))
    g = write_pinned(tmp_path, "g.dll", b"MZ glide")
    m = write_pinned(tmp_path, "m.dll", b"MZ mglx")
    mg = ["--gl-driver", "mglx", "--gl-dll", "m.dll", "--dll", "g.dll"]
    held = mg + ["--env", "MGLX_TRANSPORT=0", "--env", "FX_V2_CMD_TRANSPORT=0"]

    def P(cells, **kw):
        return dict({"name": "t", "common": [], "cells": [{"label": "c%d" % i, "args": a} for i, a in enumerate(cells)]},
                    **kw)
    pp = v2b.plan_problems
    pins = {"g.dll": g, "m.dll": m}
    assert pp(P([held], step="B", md5=pins), host="192.168.1.243", port=9898) == []
    # a plan never carries the operator's switches
    assert "never carries --step-c" in "; ".join(pp(P([held + ["--step-c"]], step="B", md5=pins)))
    assert "never carries --attended" in "; ".join(pp(P([held + ["--attended", "x"]], step="B", md5=pins)))
    # mglx without a step; a step B plan whose cell does not hold itself
    assert 'says no "step"' in "; ".join(pp(P([held], md5=pins)))
    assert "do not hold themselves" in "; ".join(pp(P([mg], step="B", md5=pins)))
    assert pp(P([mg + ["--env", "MGLX_TRANSPORT=2"]], step="B", md5=pins)) == []        # the probe holds too
    # pins: absent, missing for one file, wrong
    assert "pins the md5" in "; ".join(pp(P([held], step="B")))
    assert "has no md5 pin" in "; ".join(pp(P([held], step="B", md5={"g.dll": g})))
    assert "the plan pins" in "; ".join(pp(P([held], step="B", md5={"g.dll": g, "m.dll": "0" * 32})))
    # step C: only with --step-c; off the VMs only attended, with "attended": true and a record
    c = P([mg], step="C", md5=pins)
    assert "--step-c, never by accident" in "; ".join(pp(c))
    assert pp(c, True, host="127.0.0.1", port=19930) == []
    bad = "; ".join(pp(c, True, host="192.168.1.243", port=9898))
    assert "--attended OPERATOR" in bad and '"attended": true' in bad and "--stepc-record" in bad
    ca = dict(c, attended=True)
    assert "--stepc-record FILE is required" in "; ".join(pp(ca, True, "voidsstr", None, "192.168.1.243", 9898))
    assert "cannot be read" in "; ".join(pp(ca, True, "voidsstr", str(tmp_path / "none.json"), "192.168.1.243", 9898))
    assert "not a step C plan" in "; ".join(pp(P([held], step="B", md5=pins), True))


@pytest.mark.parametrize("name", ["mglx_gate", "mglx_shot", "mglx_m1load", "xport2_inert", "xport2_inert_shot",
                                  "xport2_probe", "mglx_gate_c", "mglx_shot_c"])
def test_the_committed_plans_may_run_as_their_step_says(v2b, name):
    """every pinned file as built here matches its pin (the plans name the final md5s), the step B
    and pin-only plans pass on .243 as they stand, and the step C plans do not"""
    plan = json.loads((V2 / "plans" / (name + ".json")).read_text())
    missing = [f for f in plan["md5"] if not (V2 / f).is_file()]
    if missing:
        pytest.skip("not built here: %s - the pins NOT checked against the files" % ", ".join(missing))
    probs = v2b.plan_problems(plan, host="192.168.1.243", port=9898)
    if plan.get("step") == "C":
        assert plan.get("attended") is True and any("--step-c, never by accident" in x for x in probs), probs
        assert v2b.plan_problems(plan, True, host="127.0.0.1", port=19930) == []
    else:
        assert probs == [], probs
