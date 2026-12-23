"""Every Quake II bench config sets `nextserver` AFTER `demomap` (2026-12-20, Voodoo 2 lane).

Retail Quake II 3.20's SV_Map (sv_init.c) sets the nextserver cvar to "" for any map name without
a '+', and `demomap` goes through SV_Map. So a `set nextserver "quit"` written BEFORE demomap is
gone when the demo ends: SV_Nextserver finds it empty and runs killserver ("Server was killed."
in qconsole.log), and the game sits at its console with no server, waiting.

The V5 lane found this on 2026-09-25 (v56k_bench.Quake2.bench_cfg's comment: every cell was
force-killed). The Win9x lane was written later, and both of its Quake II configs put the set
first:
- glquake_win9x_bench.py
- voodoo-cleanroom/voodoo2/v2run.py
On .243 that read as "Quake II hangs on exit after a timedemo, with stock Glide and ours". The
bench killed the game every run, and every kill left DirectSound degraded until a reboot.

Measured in the W98BUILD VM, Quake II demo1 on the Voodoo 2:
- old order (results/20261220-015227_vm-quit-nosound): "Server was killed.", then a kill;
- set after demomap: the log ends "==== ShutdownGame ====" (the quit), and quake2.exe exits by
  itself, sound off and at 22 kHz (results/20261220-015531_vm-quit-after,
  results/20261220-015621_vm-quit-after-snd).

The model below is SV_Map's and SV_Nextserver's rule. It is checked against the old order first
(it must reproduce the bug), then against every generator that writes a Quake II bench.cfg.

Each runner's fallback for a game still running also types `quit` FIRST. A disconnected client's
console is already open, and TILDE there runs "d1" (Con_ToggleConsole_f starts the demo loop)
rather than opening the console.
"""
import importlib.util
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "scripts" / "benchmarks"
V2RUN = ROOT / "voodoo-cleanroom" / "voodoo2" / "v2run.py"
SLI = ROOT / "voodoo-cleanroom" / "vcr-kmd" / "tools" / "sli_golden.py"


def demo_end(cfg):
    """What Quake II runs when the timedemo ends, for a bench.cfg's text (or list of lines)."""
    lines = cfg.splitlines() if isinstance(cfg, str) else list(cfg)
    cvars = {}
    for ln in lines:
        ln = ln.strip()
        if not ln or ln.startswith("//"):
            continue
        m = re.match(r'set\s+(\S+)\s+"(.*)"\s*$', ln)
        if m:
            cvars[m.group(1)] = m.group(2)
            continue
        m = re.match(r"(?:demo)?map\s+(\S+)", ln)
        if m:
            level = m.group(1)
            # SV_Map: a '+' sets nextserver to the remainder as a gamemap, anything else clears it
            cvars["nextserver"] = ('gamemap "%s"' % level.split("+", 1)[1]) if "+" in level else ""
    # SV_Nextserver: an empty nextserver means killserver
    return cvars.get("nextserver", "") or "killserver"


def load(name, path):
    sys.path.insert(0, str(path.parent))
    sys.path.insert(0, str(BENCH))
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:  # pragma: no cover - a module that cannot load on this host
        pytest.skip(f"{path.name} does not import here ({e}) - NOT checked")
    return m


# ---- the model reproduces the bug before it is trusted to pass anything


def test_the_model_reproduces_the_old_order_bug():
    old = ['set timedemo "1"', 'set nextserver "quit"', "demomap demo1.dm2"]
    assert demo_end(old) == "killserver"


def test_the_model_quits_with_the_set_after_demomap():
    assert demo_end(['set timedemo "1"', "demomap demo1.dm2", 'set nextserver "quit"']) == "quit"


def test_the_model_knows_the_plus_form():
    assert demo_end(["demomap demo1.dm2+base1"]) == 'gamemap "base1"'


# ---- the Win9x lane (the two this fix is for)


def test_v2run_quits_after_the_demo():
    v2 = load("v2run", V2RUN)
    assert demo_end(v2.bench_cfg("demo1").decode("ascii")) == "quit"
    assert demo_end(v2.bench_cfg("demo1", "killserver; quit").decode("ascii")) == "killserver; quit"


def test_v2run_late_cvars_land_before_demomap_and_still_quit():
    """--late (2026-12-21): a cvar Quake II reads at map load (s_loadas8bit, which S_LoadSound
    reads when demomap registers the sounds) must be set in bench.cfg BEFORE demomap - after it
    the demo's sounds are already loaded - and must not cost the quit set after demomap. An early
    --cvar +set would lose to autoexec.cfg -> fleetres.cfg, which sets s_loadas8bit 0."""
    v2 = load("v2run", V2RUN)
    lines = v2.bench_cfg("demo1", late=[("s_loadas8bit", "1")]).decode("ascii").splitlines()
    assert 's_loadas8bit "1"' in lines[lines.index('set s_loadas8bit "1"')]
    assert lines.index('set s_loadas8bit "1"') < lines.index("demomap demo1.dm2")
    assert demo_end(lines) == "quit"
    assert v2.bench_cfg("demo1") == v2.bench_cfg("demo1", late=())  # no --late: as before
    for bad in [("s_loadas8bit", '1"; quit'), ("bad name", "1"), ('x"', "1")]:
        with pytest.raises(ValueError):
            v2.bench_cfg("demo1", late=[bad])


def test_glquake_win9x_bench_quits_after_the_demo():
    g = load("glquake_win9x_bench", BENCH / "glquake_win9x_bench.py")
    assert demo_end(g.q2_bench_cfg("demo1").decode("ascii")) == "quit"


def _quake2_runner(path):
    """The source of the coroutine that runs ONE Quake II timedemo (GLQuake's has its own rules:
    after a Quake 1 timedemo the demo loop plays, and TILDE does open the console there)."""
    t = path.read_text()
    m = re.search(r"\nasync def (main|one_run_q2)\(.*?(?=\n(?:async )?def |\Z)", t, re.S)
    assert m, f"{path.name}: the Quake II runner is not where this test looks"
    # v2run.py ends the game in its own coroutine since 2026-12-23 (quit_game: the fault dialog is
    # closed, never killed under); the order of the keys is read there
    q = re.search(r"\nasync def quit_game\(.*?(?=\n(?:async )?def |\Z)", t, re.S)
    return (q.group(0) if q and "quit_game(" in m.group(0) else "") + m.group(0)


@pytest.mark.parametrize("path", [V2RUN, BENCH / "glquake_win9x_bench.py"], ids=lambda p: p.name)
def test_the_fallback_types_quit_before_tilde(path):
    t = _quake2_runner(path)
    first = t.find('("UIKEY TEXT:quit", "UIKEY RETURN")')
    tilde = t.find('"UIKEY TILDE"')
    assert first != -1, f"{path.name}: the fallback no longer tries quit at the open console first"
    assert tilde == -1 or first < tilde, f"{path.name}: TILDE is sent before quit is typed"


# ---- the V5 lane's writers stay right


def test_v56k_bench_quake2_quits_after_the_demo():
    b = load("v56k_bench", BENCH / "v56k_bench.py")
    assert demo_end(b.Quake2.bench_cfg(types.SimpleNamespace())) == "killserver; quit"


def test_v56k_shots_quake2_ends_in_its_screenshot_and_quit():
    s = load("v56k_shots", BENCH / "v56k_shots.py")
    end = demo_end(s.Q2Shot.bench_cfg(types.SimpleNamespace(settle_frames=8)))
    assert "screenshot" in end and end.endswith("quit")


def test_icd_frame_compare_quits_after_the_demo():
    f = load("icd_frame_compare", BENCH / "icd_frame_compare.py")
    assert demo_end(f.Quake2Frame.bench_cfg(types.SimpleNamespace())) == "screenshot; killserver; quit"


def test_lan_check_quits_after_the_timedemo():
    lc = load("lan_check", BENCH / "lan_check.py")
    assert demo_end(lc.IdTech2.script(types.SimpleNamespace(), "timedemo", 0, [])) == "killserver; quit"


def test_sli_golden_loops_the_demo():
    sg = load("sli_golden", SLI)
    assert demo_end(sg.Quake2Loop.bench_cfg(types.SimpleNamespace())) == "demomap demo1.dm2"
