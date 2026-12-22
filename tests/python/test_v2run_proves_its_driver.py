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
