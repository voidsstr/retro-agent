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
import importlib.util
import json
import re
import sys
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


async def _no_dos_boxes(c, log=None):
    return []


def run_main(v2, monkeypatch, tmp_path, box, args):
    async def at_once(*a, **k):
        return None
    monkeypatch.setattr(v2, "RetroConnection", lambda host, port: box)
    monkeypatch.setattr(v2, "HERE", str(tmp_path))
    monkeypatch.setattr(v2, "asyncio", types.SimpleNamespace(sleep=at_once))
    monkeypatch.setitem(sys.modules, "win9xclose", types.SimpleNamespace(close_dos_boxes=_no_dos_boxes))
    monkeypatch.setattr(sys, "argv", ["v2run.py", "--host", "fake", "--poll", "0", "--timeout", "5",
                                      "--game-dir", GD] + args)
    try:
        asyncio.run(v2.main())
    finally:
        runs = sorted((tmp_path / "results").iterdir())
    assert len(runs) == 1
    return json.loads((runs[0] / "results.json").read_text()), runs[0]


def staged(tmp_path, mglx=True):
    (tmp_path / "glide2x_v2.dll").write_bytes(b"MZ our glide2x" + bytes(100))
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


@pytest.mark.parametrize("kw,want", [
    ({"log": None}, "no log came back"),
    ({"log": GOOD_LOG + b"!!! STUB glArrayElement\r\n"}, "stub(s) - glArrayElement"),
    ({"log": GOOD_LOG.replace(b"0.1.7", b"0.1.6")}, "first line"),
    ({"log": GOOD_LOG, "dialog": True}, "left open"),
    ({"log": GOOD_LOG, "rewrite": False}, "still ours"),
])
def test_what_mglx_cannot_prove_is_said_and_the_box_is_still_put_back(v2, monkeypatch, tmp_path, kw, want):
    glide, gl = staged(tmp_path)
    box = FakeBox(box_files(), mglx_dll(), open(glide, "rb").read(), **kw)
    if box.log is None:
        box.mglx = b"never matches"
    res, _ = run_main(v2, monkeypatch, tmp_path, box, mglx_args(glide, gl))
    assert any(want in x for x in res["unverified"]), res["unverified"]
    assert box.get(GD + "\\baseq2\\config.cfg") == BOX_CFG and res["config_cfg"]["restored"] is True
    assert box.get(GD + "\\baseq2\\v2pins.cfg") is None and "restore_error" not in res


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


def run_batch(v2b, monkeypatch, tmp_path, box, plan, after_cell=None):
    """v2batch.main() with the box faked, each v2run.py cell faked (it writes a results.json) and
    no deployhold.py, safe-reboot.py or GAMESYNC: what is left is the batch's own bookkeeping"""
    events = []
    real_send = box.send_command

    async def send(text, binary_payload=None):
        events.append(("agent", text))
        return await real_send(text, binary_payload)

    box.send_command = send
    count = [0]

    def run(args, **kw):
        if "deployhold.py" in " ".join(map(str, args)):
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        label = args[args.index("--label") + 1]
        count[0] += 1
        events.append(("cell", label))
        d = tmp_path / "results" / ("20261222-0100%02d_%s" % (count[0], label))
        d.mkdir()
        res = {"label": label, "fps": 22.0, "gl_driver": "mglx", "glide": {"glide2x.dll": "g md5 " + "c" * 32},
               "gl_dll": {"md5": "b" * 32}, "mglx": {"expected": "mglx 0.1.7"}, "pins": dict(_PINS),
               "dialogs_after": [], "unverified": []}
        (d / "results.json").write_text(json.dumps(res))
        if after_cell:
            after_cell(label, box)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    async def idle(*a, **k):
        return {"state": "idle"}

    monkeypatch.setattr(v2b, "HERE", str(tmp_path))
    monkeypatch.setattr(v2b, "RetroConnection", lambda host, port: box)
    monkeypatch.setattr(v2b, "subprocess", types.SimpleNamespace(run=run))
    monkeypatch.setattr(v2b, "wait_sync_idle", idle)
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(plan))
    monkeypatch.setattr(sys, "argv", ["v2batch.py", "--host", "fake", "--plan", str(p)])
    rc = asyncio.run(v2b.main())
    (bdir,) = (tmp_path / "results").glob("batch_*")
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
