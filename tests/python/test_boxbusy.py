"""Is a person (or another job) using the box? - scripts/fleet/boxbusy.py, and the two unattended
runs that must ask it before they touch .124.

2026-12-23, .124: an unattended NV10 step was benchmarking DOOM 3 when a person at the box closed
the agent's console and started Quake 2 to play. The step's put-back (games_gone.py) waited for
EVERY game image it knew and would have sent the person's Quake 2 a WM_CLOSE after five minutes;
the job queued behind it deploys a display driver and safe-reboots the box. Nothing asked whether
anyone was at the machine. The fix: boxbusy.py (one PROCLIST + one WINLIST, a pure decision where
UNSURE = BUSY), games_gone.py --mine (someone else's game: touch nothing, exit 4), the step's
preflight and put-back, and census_run.py's refusal before its hold.

The review that evening (fixed the same night): one preflight look was a snapshot taken 3 s before
the first piece safe-rebooted the box, so the step now takes two looks in a row and one more before
every piece, S4 for the pictures and each picture run; the agent's console counts as idle only while
it is minimized; --mine doom3.exe only while the step's own DOOM 3 may run (--mine none after); a
look before put_back writes anything; census_run.py looks again before its deploy, each play and
d3dprobe, and css_td.py refuses to launch over an hl2.exe that already runs. run_step.sh is RUN
here, whole, on stub tools - not only read.

Everything here is offline: fake connections, fake processes, stub tools, a fake box. Nothing talks
to a fleet box.
"""
import ast
import asyncio
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import types
from contextlib import redirect_stdout
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
BB_SRC = REPO / "scripts" / "fleet" / "boxbusy.py"
EV = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence"
S6A = EV / "perf_1223" / "icdnv10s6a"
RUN_STEP = S6A / "run_step.sh"
PUTBACK = S6A / "putback_after_user.py"
GG_SRC = EV / "perf_1223" / "icd0106" / "games_gone.py"
GUARD = EV / "perf_1223" / "icd0106" / "checks" / "guard.py"
CSS_FS = EV / "perf_1223" / "css_fs"
CENSUS = CSS_FS / "census_run.py"
SECRET = "retro-agent-secret"


def _load(name, path, extra_path=()):
    for p in extra_path:
        sys.path.insert(0, str(p))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bb = _load("boxbusy_under_test", BB_SRC)


class NoBox:
    """a RetroConnection stand-in for the offline tests: making one at all fails the test"""
    def __init__(self, *a, **k):
        raise AssertionError("a RetroConnection was made in an offline test")


def P(pid, name, parent=0):
    return {"pid": pid, "name": name, "threads": 1, "parent_pid": parent}


# .124 idle, as its PROCLIST read on 2026-12-22 (perf_1222/icd0105_rtcs/snap_S1/proclist.json)
IDLE = [P(0, "[System Process]"), P(4, "System"), P(584, "smss.exe", 4), P(648, "csrss.exe", 584),
        P(680, "winlogon.exe", 584), P(724, "services.exe", 680), P(740, "lsass.exe", 680),
        P(924, "svchost.exe", 724), P(1116, "svchost.exe", 724), P(1572, "spoolsv.exe", 724),
        P(1172, "explorer.exe", 1096), P(1612, "retro_agent.exe", 1172), P(1640, "NvMixerTray.exe", 1172),
        P(1652, "agentwd.exe", 1172), P(1688, "wscntfy.exe", 1116), P(1740, "alg.exe", 724),
        P(744, "wmiprvse.exe", 924)]


def W(cls, title, pid, hwnd="0001007A"):
    return {"windows": [], "foreground": {"hwnd": hwnd, "pid": pid, "class": cls, "title": title}}


def C(title, pid, rect=(-32000, -32000, -31840, -31969), hwnd="0020002E", listed=True):
    """the focus on a console window that WINLIST lists; minimized by default, at the rect .124's
    WINLIST gave the agent's own on 2026-11-12 (d3dplan_1112/onbox/state/winlist_start.json)"""
    w = W("ConsoleWindowClass", title, pid, hwnd)
    if listed:
        w["windows"] = [{"hwnd": hwnd, "title": title, "class": "ConsoleWindowClass", "visible": True, "pid": pid,
                         "rect": dict(zip(("left", "top", "right", "bottom"), rect))}]
    return w


DESKTOP = W("Progman", "Program Manager", 1172)


# ------------------------------------------------------------------------- the decision (pure)
def test_an_idle_box_reads_idle_whatever_ordinary_thing_has_the_focus():
    for win, kind in ((DESKTOP, "shell"), (W("Shell_TrayWnd", "", 1172), "shell"),
                      (W("WorkerW", "", 1172), "shell"),
                      (C("Retro Remote Agent Version 1.106.2", 1612), "agent_console"),
                      (W("", "", 0, "00000000"), "none")):
        v = bb.decide(IDLE, win)
        assert (v["verdict"], v["rc"], v["foreground"]["kind"]) == ("idle", 0, kind), (win, v)
    v = bb.decide(IDLE + [P(2400, "ssstars.scr", 1172)], W("WindowsScreenSaverClass", "", 2400))
    assert v["rc"] == 0 and v["foreground"]["kind"] == "screensaver"     # what an idle box shows after 10 min


def test_a_game_reads_busy_and_is_named():
    """2026-12-23: the person's Quake 2, started from its launcher."""
    v = bb.decide(IDLE + [P(2104, "quake2.exe", 1172)], W("Quake 2", "Quake 2", 2104))
    assert v["verdict"] == "busy" and v["rc"] == 1
    assert v["not_background"] == [{"name": "quake2.exe", "pid": 2104}]
    assert v["foreground"]["kind"] == "window"
    line = bb.summary(v)
    assert "quake2.exe" in line and "class Quake 2" in line and '"Quake 2"' in line


def test_unsure_is_busy_a_process_nobody_listed_is_a_persons():
    v = bb.decide(IDLE + [P(1900, "notepad.exe", 1172)], DESKTOP)
    assert v["rc"] == 1 and [p["name"] for p in v["not_background"]] == ["notepad.exe"]


def test_the_focused_window_counts_even_when_its_process_is_background():
    # an Explorer folder window: explorer.exe is background, the window a person opened is not
    v = bb.decide(IDLE, W("CabinetWClass", "C:\\Games\\Quake2", 1172))
    assert v["rc"] == 1 and v["not_background"] == [] and v["foreground"]["kind"] == "window"
    # a desktop-class window that explorer.exe does not own
    assert bb.decide(IDLE, W("Progman", "Program Manager", 3333))["rc"] == 1
    # a "screensaver" window no .scr owns
    assert bb.decide(IDLE, W("WindowsScreenSaverClass", "", 1612))["rc"] == 1


def test_only_the_agents_own_console_is_idle():
    # a console a person (or a desktop launcher's batch) opened
    procs = IDLE + [P(2200, "cmd.exe", 1172)]
    assert bb.decide(procs, C("C:\\WINDOWS\\system32\\cmd.exe", 2200))["rc"] == 1
    # the launcher's FAVAPPLY pass: retro_agent.exe -fav INSIDE the launcher's console
    procs = IDLE + [P(2200, "cmd.exe", 1172), P(2210, "retro_agent.exe", 2200)]
    assert bb.decide(procs, C("Play Quake II", 2210))["rc"] == 1
    # the agent itself (started by explorer's Run key or by agentwd), its console minimized
    assert bb.decide(IDLE, C("Retro Remote Agent", 1612))["rc"] == 0


def test_the_agents_console_is_idle_only_while_minimized():
    """review, 2026-12-23: the agent starts its console minimized (agent 1.90.0+). Restored and in the
    focus, somebody opened it - on 12-23 the person at .124 did, and then closed it."""
    restored = bb.decide(IDLE, C("Retro Remote Agent Version 1.106.2", 1612, rect=(123, 70, 791, 401)))
    assert (restored["rc"], restored["foreground"]["kind"]) == (1, "window")
    assert "NOT minimized (at 123,70): somebody opened it" in bb.summary(restored)
    # not in WINLIST's window list: not known to be minimized - unsure, so busy
    unlisted = bb.decide(IDLE, C("Retro Remote Agent Version 1.106.2", 1612, listed=False))
    assert unlisted["rc"] == 1 and "not known to be minimized" in bb.summary(unlisted)
    # the focused window's own rect counts, not a minimized one beside it
    beside = C("Retro Remote Agent", 1612, listed=False)
    beside["windows"] = [{"hwnd": "00190128", "title": "x", "class": "ConsoleWindowClass", "visible": True,
                          "pid": 1612, "rect": {"left": -32000, "top": -32000, "right": -31840, "bottom": -31969}}]
    assert bb.decide(IDLE, beside)["rc"] == 1
    assert bb.summary(bb.decide(IDLE, C("Retro Remote Agent", 1612))).endswith("the agent's own console, minimized")


@pytest.mark.parametrize("path,title", [
    (EV / "d3dplan_1112" / "onbox" / "state" / "winlist_start.json", "Retro Remote Agent Version 1.100.1"),   # .124
    (REPO / ".claude" / "evidence-1080p" / "review-jka-sof2-rtcw" / "240-before" / "winlist.txt",
     "Retro Remote Agent Version 1.91.0"),                                                                 # .240
])
def test_recorded_winlists_list_the_agents_console_minimized(path, title):
    """what WINLIST really answered on two boxes: the agent's console at (-32000, -32000)"""
    text = path.read_text()
    wl = json.loads(text[text.index("{"):])                    # the files start "[status 0]"
    con = next(w for w in wl["windows"] if w["title"] == title)
    assert bb.minimized(con["rect"]), con
    wl["foreground"] = {k: con[k] for k in ("hwnd", "pid", "class", "title")}
    procs = [p for p in IDLE if p["name"] != "retro_agent.exe"] + [P(con["pid"], "retro_agent.exe", 1172)]
    v = bb.decide(procs, wl)
    assert (v["rc"], v["foreground"]["kind"]) == (0, "agent_console"), v


@pytest.mark.parametrize("procs,win,why", [
    (None, DESKTOP, "PROCLIST"),
    (IDLE, None, "WINLIST"),
    ([], DESKTOP, "does not list the agent"),                           # Toolhelp failed: [] is not idle
    ([p for p in IDLE if p["name"] != "retro_agent.exe"], DESKTOP, "does not list the agent"),
    (IDLE, {"windows": []}, "older than 1.91.0"),                     # no "foreground": cannot be read
    ({"processes": "x"}, DESKTOP, "not a process list"),
])
def test_an_answer_that_cannot_be_judged_is_no_answer_never_idle(procs, win, why):
    v = bb.decide(procs, win)
    assert (v["verdict"], v["rc"]) == ("no_answer", 2) and why in v["why"][0], v


def test_an_answer_that_is_not_json_is_no_answer():
    assert bb.judge("[{oops", json.dumps(DESKTOP))["rc"] == 2
    assert bb.judge(json.dumps(IDLE), "<html>")["rc"] == 2
    assert bb.judge(json.dumps({"processes": IDLE}), json.dumps(DESKTOP))["rc"] == 0   # both PROCLIST shapes


def test_extra_background_names_a_boxs_own_harmless_process():
    procs = IDLE + [P(2500, "IgfxTray.exe", 1172)]
    assert bb.decide(procs, DESKTOP)["rc"] == 1
    extra = bb.parse_extra(["igfxtray.exe", "hkcmd.exe,  persistence.exe"])
    assert extra == {"igfxtray.exe", "hkcmd.exe", "persistence.exe"}
    assert bb.decide(procs, DESKTOP, extra)["rc"] == 0
    for bad in (["C:\\WINDOWS\\x.exe"], ["a/b.exe"], [".."]):
        with pytest.raises(ValueError):
            bb.parse_extra(bad)


def test_the_background_set_starts_from_the_coordinators_idle_test():
    """putback_after_user.py's set (read with ast: that script is running, it is not imported)."""
    tree = ast.parse(PUTBACK.read_text())
    sets = [ast.literal_eval(n.value) for n in ast.walk(tree)
            if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "BACKGROUND" for t in n.targets)]
    assert sets and sets[0] <= bb.BACKGROUND, sorted(sets[0] - bb.BACKGROUND)
    # an allow list, never a list of games: no game image is background
    for game in ("doom3.exe", "quake2.exe", "quake3.exe", "hl.exe", "hl2.exe", "unrealtournament.exe"):
        assert game not in bb.BACKGROUND


def test_windows_9x_names_and_pids_are_read():
    procs = [P(4294787963, "C:\\RETRO_AGENT\\RETRO_AGENT.EXE", 1), P(4294843367, "C:\\WINDOWS\\EXPLORER.EXE", 1)]
    assert bb.decide(procs, W("Progman", "Program Manager", -123929))["rc"] == 0     # -123929 = 4294843367
    procs.append(P(4294867335, "C:\\WINDOWS\\TASKMON.EXE", 4294843367))           # not in BACKGROUND:
    assert bb.decide(procs, W("Progman", "Program Manager", -123929))["rc"] == 1     # a 9x box needs extras


# ------------------------------------------------------------------------- the look (fake connection)
class FakeConn:
    def __init__(self, log, answers, connect_errors=()):
        self.log, self.answers, self.connect_errors = log, answers, list(connect_errors)

    async def connect(self, secret, timeout):
        self.log.append(("connect", timeout))
        if self.connect_errors:
            raise self.connect_errors.pop(0)

    async def send_command(self, cmd, timeout=60):
        self.log.append((cmd, timeout))
        return self.answers[cmd]

    async def close(self):
        self.log.append(("close",))


def _look(answers, connect_errors=()):
    calls, errs = [], list(connect_errors)

    def factory(host, port):
        return FakeConn(calls, answers, [errs.pop(0)] if errs else [])

    async def nosleep(s):
        calls.append(("sleep", s))
    v = asyncio.run(bb.look("192.0.2.1", conn_factory=factory, sleep=nosleep))
    return v, calls


def test_a_look_is_one_proclist_and_one_winlist_with_long_timeouts_and_a_graceful_close():
    v, calls = _look({"PROCLIST": (0, json.dumps(IDLE).encode()), "WINLIST": (0, json.dumps(DESKTOP).encode())})
    assert v["rc"] == 0
    assert [c[0] for c in calls] == ["connect", "PROCLIST", "WINLIST", "close"]
    assert all(c[1] >= 15 for c in calls if c[0] != "close")


def test_a_refused_connect_is_tried_again_and_then_is_no_answer():
    v, calls = _look({}, [ConnectionRefusedError("refused")] * 3)
    assert v["rc"] == 2 and "no connection" in v["why"][0]
    assert [c[0] for c in calls].count("connect") == 3 and SECRET not in json.dumps(v)


def test_an_error_status_or_a_lost_reply_is_no_answer_and_still_closes():
    v, calls = _look({"PROCLIST": (0xFF, b"ERR busy"), "WINLIST": (0, b"{}")})
    assert v["rc"] == 2 and calls[-1] == ("close",)
    v, calls = _look({"PROCLIST": (0, json.dumps(IDLE).encode())})          # WINLIST: KeyError in the fake
    assert v["rc"] == 2 and calls[-1] == ("close",)


def test_wait_wants_two_idle_looks_in_a_row():
    def run(seq, wait=600, every=100):
        t, it = [0.0], iter(seq + [seq[-1]] * 50)

        async def one():
            k = next(it)
            return {"verdict": k, "rc": {"idle": 0, "busy": 1, "no_answer": 2}[k], "why": [k],
                    "not_background": [], "processes": 18,
                    "foreground": {"kind": "shell", "class": "Progman", "title": "Program Manager",
                                   "pid": 1172, "name": "explorer.exe"}}

        async def sleep(s):
            t[0] += s
        rc, _, n = asyncio.run(bb.wait_idle(one, wait, every, clock=lambda: t[0], sleep=sleep, say=lambda s: None))
        return rc, n
    assert run(["idle", "idle"]) == (0, 2)
    assert run(["busy", "idle", "busy", "idle", "idle"]) == (0, 5)
    assert run(["idle", "no_answer", "idle", "idle"]) == (0, 4)       # no answer is not idle
    assert run(["idle", "busy"])[0] == 1                              # never twice in a row: exit 1


# ------------------------------------------------------------------------- the command line
def _main(monkeypatch, argv, verdict):
    async def fake_look(*a, **k):
        return verdict
    monkeypatch.setattr(bb, "look", fake_look)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = bb.main(argv)
    return rc, buf.getvalue()


def test_exit_codes_and_what_is_printed(monkeypatch):
    busy = bb.decide(IDLE + [P(2104, "quake2.exe", 1172)], W("Quake 2", "Quake 2", 2104))
    rc, out = _main(monkeypatch, ["192.0.2.1"], busy)
    assert rc == 1 and "quake2.exe" in out and "class Quake 2" in out
    rc, out = _main(monkeypatch, ["192.0.2.1"], bb.decide(IDLE, DESKTOP))
    assert rc == 0 and out.startswith("192.0.2.1: IDLE")
    rc, out = _main(monkeypatch, ["192.0.2.1", "--json"], bb.decide(None, DESKTOP))
    rec = json.loads(out)
    assert rc == 2 and rec["verdict"] == "no_answer" and rec["rc"] == 2 and rec["looks"] == 1
    assert SECRET not in out


def test_a_usage_error_is_never_read_as_idle_or_no_answer():
    for argv in ([], ["192.0.2.1", "--wait", "10", "--every", "60"], ["192.0.2.1", "--wait", "100", "--every", "1"],
                 ["192.0.2.1", "--extra-background", "C:\\x.exe"]):
        with pytest.raises(SystemExit) as e:
            bb.main(argv)
        assert e.value.code == 3, argv


def test_the_selftest_passes_and_talks_to_nothing():
    for script in (BB_SRC, GG_SRC):
        r = subprocess.run([sys.executable, str(GUARD), str(script), "--selftest"], capture_output=True,
                           text=True, timeout=120, cwd=REPO)
        assert r.returncode == 0 and "SELFTEST ok" in r.stdout, r.stdout + r.stderr
        assert "GUARD: nothing tried to leave the process (rc 0)" in r.stderr


# ------------------------------------------------------------------------- games_gone.py --mine
gg = _load("games_gone_under_test", GG_SRC)


def _settle(box, mine):
    t = [0.0]

    async def sleep(s):
        t[0] += s
    lines = []
    rc = asyncio.run(gg.settle(box, 300, 120, clock=lambda: t[0], sleep=sleep, say=lines.append, mine=mine))
    return rc, lines


def test_mine_someone_elses_game_is_never_closed_and_the_exit_is_4():
    mine = gg.parse_mine(["doom3.exe"])
    box = gg.FakeBox([{"quake2.exe", "explorer.exe"}], leaves_on_close=("quake2.exe",))
    rc, lines = _settle(box, mine)
    assert rc == 4 and box.sent == [] and any("quake2.exe" in ln and "someone else" in ln for ln in lines)
    # beside the step's own DOOM 3: NOTHING is sent - not even to DOOM 3 (the ICD must not be swapped
    # under their game anyway, and a fullscreen exit changes the mode and focus under it)
    box = gg.FakeBox([{"doom3.exe", "quake2.exe"}], leaves_on_close=("doom3.exe", "quake2.exe"))
    assert _settle(box, mine)[0] == 4 and box.sent == []
    # appearing after DOOM 3's WM_CLOSE: nothing more is sent
    box = gg.FakeBox([{"doom3.exe"}], appears_on_close=("quake2.exe",))
    assert _settle(box, mine)[0] == 4 and box.closed == ["doom3.exe"]


def test_mine_still_closes_the_callers_own_game_and_without_it_nothing_changed():
    box = gg.FakeBox([{"doom3.exe"}], leaves_on_close=("doom3.exe",))
    assert _settle(box, {"doom3.exe"})[0] == 0 and box.closed == ["doom3.exe"]
    box = gg.FakeBox([{"doom3.exe", "quake2.exe"}], leaves_on_close=("doom3.exe", "quake2.exe"))
    assert _settle(box, None)[0] == 0 and box.closed == ["doom3.exe", "quake2.exe"]    # as before


def test_mine_none_makes_every_game_someone_elses_a_doom3_too():
    """review, 2026-12-23: once the step's own DOOM 3 is known gone, a doom3.exe is a person's"""
    assert gg.parse_mine(["none"]) == set() and gg.parse_mine(["NONE"]) == set()
    box = gg.FakeBox([{"doom3.exe", "explorer.exe"}], leaves_on_close=("doom3.exe",))
    rc, lines = _settle(box, gg.parse_mine(["none"]))
    assert rc == 4 and box.sent == [] and any("--mine none" in ln for ln in lines)
    assert _settle(gg.FakeBox([{"explorer.exe"}]), set())[0] == 0          # no game: nothing to wait for
    assert _settle(gg.FakeBox([None]), set())[0] == 2                      # a silent agent is not "no game"


def test_mine_refuses_an_image_it_does_not_know():
    assert gg.parse_mine(["DOOM3.EXE"]) == {"doom3.exe"}
    for bad in (["doom3"], [""], ["doom3.exe,notepad.exe"], ["none,doom3.exe"], ["none", "quake2.exe"]):
        with pytest.raises(ValueError):
            gg.parse_mine(bad)
    # a typo is exit 3 before any box is asked (192.0.2.1 is TEST-NET: never a fleet box), under the guard
    for mine in ("doom3", "none,doom3.exe"):
        r = subprocess.run([sys.executable, str(GUARD), str(GG_SRC), "--host", "192.0.2.1", "--mine", mine],
                           capture_output=True, text=True, timeout=60, cwd=REPO)
        assert r.returncode == 3 and "nothing checked, nothing sent (exit 3)" in r.stdout, mine
        assert "GUARD: nothing tried to leave the process (rc 3)" in r.stderr


# ------------------------------------------------------------------------- run_step.sh (source)
STEP = RUN_STEP.read_text()


def _func(src, name):
    m = re.search(rf"^{name}\(\) \{{.*?^}}", src, re.S | re.M)
    assert m, name
    return m.group(0)


def _joined(src):
    """an echo's "..." \\ "..." continuation joined, as echo joins it"""
    return re.sub(r'"[ \t]*\\\n\s*"', " ", src)


def test_the_steps_preflight_asks_boxbusy_twice_and_refuses_on_busy_or_no_answer():
    assert re.search(r"^BB=scripts/fleet/boxbusy\.py$", STEP, re.M)
    assert re.search(r"^BB_WAIT=\$\{BOXBUSY_WAIT:-300\}", STEP, re.M)
    assert re.search(r"^BB_EVERY=\$\{BOXBUSY_EVERY:-60\}", STEP, re.M)
    pf = _joined(_func(STEP, "preflight"))
    assert re.search(r'out=\$\(python3 \$BB \$HOST --wait \$BB_WAIT --every \$BB_EVERY 2>&1\); bb=\$\?', pf)
    # idle twice in a row: the host side again (a job may have started during the looks)
    assert re.search(r'^\s+0\) echo "  the host side again, after the looks:"\n\s+host_jobs \|\| why=1;;', pf, re.M)
    assert pf.count("host_jobs || why=1") == 2
    for code in ("1)", "*)"):
        assert re.search(rf"^\s*{re.escape(code)} echo .*why=1;;", pf, re.M), code
    # a job already found on the host: the box is not even asked
    assert re.search(r'elif \[ \$why != 0 \]; then\n\s+echo "  boxbusy: not asked', pf)
    # the preflight - and so boxbusy - runs before the step holds the box or touches it
    assert STEP.index("pf=$(preflight 2>&1)") < STEP.index('if ! python3 $GB hold --by "$HOLDBY" $HOLD_MIN')
    assert STEP.index("pf=$(preflight 2>&1)") < STEP.index("python3 $TG/box_state.py > $E/box_state_before.txt")
    # a dry run never takes the look, and runs boxbusy's selftest under the guard instead
    assert re.search(r'if \[ "\$DRY" = 1 \]; then\n\s+echo "  boxbusy: DRY \(not run\)', pf)
    assert "python3 $GUARD $BB --selftest" in STEP


def test_the_step_looks_again_before_every_piece_s4_and_picture_run():
    lk = _func(STEP, "look")
    assert "run_step python3 $BB $HOST > $E/boxbusy_now.txt 2>&1 || rc=$?" in lk
    assert re.search(r"^\s+0\) return 0;;\n\s+1\) stop .*\n\s+\*\) stop ", lk, re.M)
    for f, what in (("piece", "piece $cell"), ("sys_s4", "S4 for the pictures"), ("shots", "shots $tag")):
        assert f'look "{what}" || return 1' in _func(STEP, f), f
    assert "$E/boxbusy.txt" in STEP[:STEP.index("if [ -n \"$LEFT\" ]")]      # an earlier run's looks: evidence


def test_the_steps_put_back_closes_only_its_own_doom3_and_keeps_the_hold_on_exit_4():
    assert re.search(r"^MINE=doom3\.exe\b", STEP, re.M) and re.search(r"^MAYRUN=0\b", STEP, re.M)
    assert re.search(r'^mine\(\) \{.*\n\s+if \[ "\$MAYRUN" = 1 \]; then echo \$MINE; else echo none; fi\n\}', STEP, re.M)
    # every games_gone.py the step runs or prints passes --mine: what mine() says, or (printed) its rule
    calls = re.findall(r"python3 \$GG --host \$HOST[^;\n]*", _joined(STEP))
    assert len(calls) >= 6 and all(c.startswith(("python3 $GG --host $HOST --mine $(mine)",
                                                 "python3 $GG --host $HOST --mine <$MINE while"))
                                   for c in calls), calls
    for f in ("put_back", "gone", "sys_s4"):
        assert re.search(r"^\s+run_step python3 \$GG --host \$HOST --mine \$\(mine\); g=\$\?$", _func(STEP, f), re.M), f
    pb = _func(STEP, "put_back")
    four = re.search(r"elif \[ \$g = 4 \]; then(.*?)\n\s+else\n", pb, re.S)
    assert four, "put_back has no branch for games_gone.py rc 4"
    body = four.group(1)
    assert "KEEP_HOLD=1" in body and "inuse=1" in body and "bad=1" in body and re.search(r"^\s+break$", body, re.M)
    assert not re.search(r"^\s*run_step\b", body, re.M)       # rc 4 runs nothing: no restore_icd.py under them
    # no game left: ONE boxbusy.py look before anything is written; not idle is as rc 4
    zero = re.search(r"if \[ \$g = 0 \]; then(.*?)\n\s+elif \[ \$g = 4 \]", pb, re.S).group(1)
    assert zero.index("run_step python3 $BB $HOST; b=$?") < zero.index("run_step python3 $RESTORE")
    assert re.search(r"if \[ \$b != 0 \]; then\n\s+inuse=1 bad=1 KEEP_HOLD=1", zero)
    # someone else at the box: neither the CD key nor DoomConfig's r_renderer is written
    assert re.search(r'if \[ \$inuse = 1 \]; then\n\s+echo "!!! the CD key is NOT checked', pb)
    assert re.search(r'if \[ -n "\$D3CFG" \] && \[ \$inuse = 1 \]; then', pb)
    # during the run, rc 4 stops the step; MAYRUN is set as a piece or a picture run starts, cleared when
    # it ended 0 or games_gone.py found no game
    gone = _func(STEP, "gone")
    assert re.search(r"^\s+4\) stop ", gone, re.M) and re.search(r"^\s+0\) MAYRUN=0; return 0;;", gone, re.M)
    for f in ("piece", "shots"):
        body = _func(STEP, f)
        assert re.search(r"^\s+MAYRUN=1\b", body, re.M) and re.search(r"^\s+\[ \$rc = 0 \] && MAYRUN=0", body, re.M), f
    # the dry run's put_back simulator records --mine and has the rc 4 and boxbusy cases
    assert '"--mine" in sys.argv' in STEP
    for case in ("gatebox_hold:60=0 games_gone:doom3.exe=4 box_state=0 local_glides=0 gatebox_hold:720=0",
                 "gatebox_hold:60=0 games_gone:none=4 box_state=0 local_glides=0 gatebox_hold:720=0",
                 "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=1 box_state=0 local_glides=0 gatebox_hold:720=0",
                 "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=2 box_state=0 local_glides=0 gatebox_hold:720=0"):
        assert f'"{case}"' in STEP, case


def test_the_recorded_dry_run_is_whole():
    """dryrun.txt is the record of the step's DRY_RUN=1 run (it needs the gitignored S4 DLL and writes
    the evidence folder, so the suite reads the record instead of running it)."""
    txt = (S6A / "dryrun.txt").read_text()
    assert txt.rstrip().endswith("DRY RUN OK")
    assert "boxbusy: DRY (not run): python3 scripts/fleet/boxbusy.py 192.168.1.124 --wait 300 --every 60" in txt
    pieces = [ln for ln in (S6A / "pieces_s6a.txt").read_text().splitlines() if ln.strip()]
    looks = re.findall(r"^DRY \(not run\): python3 scripts/fleet/boxbusy\.py 192\.168\.1\.124 >> \S+/boxbusy\.txt "
                       r"\(before (.*?): exit 0", txt, re.M)
    assert looks == [f"piece {p.split()[0]}" for p in pieces if p.split()[1] != "P"] + [
        "S4 for the pictures", "shots a", "shots c"] + [f"piece {p.split()[0]}" for p in pieces if p.split()[1] == "P"]
    for tool in ("boxbusy", "games_gone"):
        assert re.search(rf"^DRY {tool}\.py --selftest .*: ok, nothing left the process$", txt, re.M), tool
    assert re.search(r"^DRY put_back \+ end_hold on stub tools: ok - 15 cases .*games_gone\.py rc 4 or boxbusy\.py "
                     r"not idle.*--mine doom3\.exe while the step's DOOM 3 may run, --mine none once it is gone", txt, re.M)


# ------------------------------------------------------------------------- run_step.sh, RUN on stub tools
# python3, for the step under test: it never runs a script. It names the tool it was asked for, writes
# "<name>=<rc>" to $SIM_LOG and exits with the rc the test chose - SIM_<TOOL>=rc,rc,... one per call of
# that tool, the last one repeating. Nothing it does can reach a box.
STUB_PYTHON3 = r'''#!/bin/bash
s=${1:-}; s=${s##*/}; shift
n=${s%.py}
case $n in
  boxbusy) case " $* " in *" --wait "*) n=boxbusy_wait;; esac;;
  games_gone) m=ALL p=; for a in "$@"; do [ "$p" = --mine ] && m=$a; p=$a; done; n=games_gone:$m;;
  gatebox|deployhold|d3cfg|icdlog)
    a=${1:-}; [ "$a" = --hold-dir ] && { shift 2; a=${1:-}; }
    n=${n}_$a; [ "$n" = gatebox_hold ] && n=$n:${4:-};;
  v56k_aa_round)
    o= p=; for a in "$@"; do [ "$p" = --only ] && o=$a; p=$a; done
    case " $* " in *" --no-reboot "*) n=$n:$o;; *) n=$n:$o:REBOOT;; esac;;
  restore_icd) case " $* " in *" --local"*) n=restore_icd:0.1.100;; *) n=restore_icd:S4;; esac;;
esac
key=${n%%:*}; key=SIM_${key^^}
i=$(cat "$SIM_DIR/$key.n" 2> /dev/null || echo 0); echo $((i + 1)) > "$SIM_DIR/$key.n"
IFS=, read -ra seq <<< "${!key:-0}"
c=$i; [ $c -lt ${#seq[@]} ] || c=$((${#seq[@]} - 1))
rc=${seq[$c]}
echo "$n=$rc" >> "$SIM_LOG"
case $n in
  deployhold_show)
    IFS='|' read -ra out <<< "${SIM_DEPLOYHOLD_SHOW_OUT:-192.168.1.124: no hold}"
    c=$i; [ $c -lt ${#out[@]} ] || c=$((${#out[@]} - 1)); echo "${out[$c]}";;
  boxbusy|boxbusy_wait) if [ "$rc" = 0 ]; then echo "192.168.1.124: IDLE (stub)"; else echo "192.168.1.124: BUSY (stub)"; fi;;
  d3cfg_get) echo "r_renderer: arb";;
  box_state) echo "state A";;
  gatebox_alive) echo "alive (stub)";;
esac
exit "$rc"
'''
STUBS = {
    "python3": STUB_PYTHON3,
    # no CS:S job, PGO step or bench runs - unless the test says one does
    "pgrep": '#!/bin/bash\n[ -n "${SIM_PGREP_PIDS:-}" ] && { echo "$SIM_PGREP_PIDS"; exit 0; }\nexit 1\n',
    "ps": '#!/bin/bash\necho "4242 Wed Dec 23 21:00:00 2026 python3 css_fs/census_run.py (a stub)"\n',
    # md5is reads 8 hex digits from md5sum: here the stand-in DLL's first 8 bytes ARE its "md5"
    "md5sum": '#!/bin/bash\nhead -c 8\necho\n',
}
STAND_INS = {"DS4": b"26623b36 [voodoo-cleanroom 0.1.107-nv10] (a stand-in: md5sum is a stub here)",
             "D100": b"aa5b20e2 (a stand-in)", "G094G": b"d2c099dc (a stand-in)"}


def _step_paths():
    """run_step.sh's own variables, and the files it checks for before it starts (its `for f in ...;
    [ -f ]` list), expanded - read from the script, so the copy below always has what it asks for"""
    v = {}
    for m in re.finditer(r"^([A-Z][A-Z0-9_]*)=([^\s#;]+)", STEP, re.M):
        v.setdefault(m.group(1), m.group(2))

    def expand(w):
        return re.sub(r"\$(\w+)", lambda m: expand(v.get(m.group(1), "")), w).lstrip("/")
    words = re.search(r"^for f in (\$UG/icdlog\.py.*?); do$", STEP, re.S | re.M).group(1)
    return {k: expand(v[k]) for k in STAND_INS}, [expand(w) for w in words.replace("\\\n", " ").split()]


@pytest.fixture
def step(tmp_path):
    """run_step(**SIM_...) -> (exit status, output, the stub tools' calls): run_step.sh, byte for byte,
    in a scratch git tree that has every file it checks for, with python3, pgrep, ps and md5sum
    replaced by stubs at the front of PATH. Not a dry run: the real path, preflight to end_hold."""
    tree = tmp_path / "tree"
    rel = RUN_STEP.relative_to(REPO)
    (tree / rel).parent.mkdir(parents=True)
    shutil.copy2(RUN_STEP, tree / rel)
    dlls, files = _step_paths()
    for f in files:
        (tree / f).parent.mkdir(parents=True, exist_ok=True)
        (tree / f).touch()
    shutil.copy2(S6A / "pieces_s6a.txt", tree / rel.parent / "pieces_s6a.txt")
    for k, path in dlls.items():
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        (tree / path).write_bytes(STAND_INS[k])
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, body in STUBS.items():
        (stubs / name).write_text(body)
        (stubs / name).chmod(0o755)
    (tmp_path / "home").mkdir()
    runs = [0]

    def run(**sim):
        runs[0] += 1
        simdir = tmp_path / f"sim{runs[0]}"
        simdir.mkdir()
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("SIM_", "BOXBUSY_", "GATE_"))
               and k not in ("DRY_RUN", "NO_PROF", "NO_FBSHOT", "BASH_ENV", "ENV")}
        env.update(PATH=f"{stubs}:{env.get('PATH', '/usr/bin:/bin')}", HOME=str(tmp_path / "home"),
                   SIM_DIR=str(simdir), SIM_LOG=str(simdir / "calls.txt"), GATE_RETRY_WAIT="0",
                   GATE_STOP_WAIT="5", NO_PROF="1", NO_FBSHOT="1")
        env.update({k: str(v) for k, v in sim.items()})
        r = subprocess.run(["bash", str(tree / rel)], cwd=tree, env=env, capture_output=True, text=True,
                           timeout=120)
        log = simdir / "calls.txt"
        calls = [c.rsplit("=", 1)[0] for c in log.read_text().split()] if log.exists() else []
        out = r.stdout + r.stderr
        boxbusy_txt = tree / rel.parent / "boxbusy.txt"
        looks = boxbusy_txt.read_text() if boxbusy_txt.exists() else ""
        # the run's evidence goes, so the next run of this test is not refused as an earlier run's
        for x in (rel.parent / "round_s6a", rel.parent / "shots"):
            shutil.rmtree(tree / x, ignore_errors=True)
        for x in (tree / rel.parent).glob("*.txt"):
            if x.name != "pieces_s6a.txt":
                x.unlink()
        for x in (tree / rel.parent).glob("*.log"):
            x.unlink()
        return r.returncode, out, calls, looks
    return run


PRELUDE = ["mkcells_s6a", "benchfeat"]               # the plan check and benchfeat: host-only, before the preflight
PIECES = ["d3_warm", "a1", "b1", "c1", "a2", "b2", "c2", "a3", "b3", "c3"]


def test_run_step_on_stub_tools_an_idle_box_runs_the_whole_step_and_looks_before_everything(step):
    rc, out, calls, looks = step()
    assert rc == 0, out[-4000:]
    # the preflight: the host side, two looks in a row (boxbusy.py --wait), the host side again - and only
    # then anything that reads or touches the box
    assert calls[:5] == PRELUDE + ["deployhold_show", "boxbusy_wait", "deployhold_show"]
    assert calls[5:9] == ["box_state", "local_glides", "gatebox_hold:300", "d3cfg_get"]
    # every bench run, S4 for the pictures and every picture run: one look right before it (only the
    # ICD log's clear in between)
    starts = [k for k, c in enumerate(calls) if c.startswith(("v56k_aa_round:", "restore_icd:S4", "d3shots_s6a"))]
    assert len(starts) == len(PIECES) + 1 + 2
    for k in starts:
        j = k - 1
        while calls[j] == "icdlog_clear":
            j -= 1
        assert calls[j] == "boxbusy", calls[max(0, k - 4):k + 1]
    runs = [c for c in calls if c.startswith("v56k_aa_round:")]
    assert runs == [f"v56k_aa_round:{p}" + (":REBOOT" if p == "d3_warm" else "") for p in PIECES]
    # every piece and picture run ended 0, so the step's DOOM 3 was gone each time: --mine none throughout
    assert {c for c in calls if c.startswith("games_gone")} == {"games_gone:none"}
    assert calls[-10:] == ["gatebox_hold:60", "games_gone:none", "boxbusy", "restore_icd:0.1.100", "d3cfg_key",
                           "d3cfg_put", "box_state", "local_glides", "cmp_s6a", "gatebox_release"]
    # each look is kept, in order, in boxbusy.txt
    assert re.findall(r"^== before (.*?) \d\d:\d\d:\d\d \(exit 0\)$", looks, re.M) == [
        f"piece {p}" for p in PIECES] + ["S4 for the pictures", "shots a", "shots c"]


@pytest.mark.parametrize("sim,why", [
    ({"SIM_BOXBUSY_WAIT": 1}, "!!! .124 did not read idle twice in a row within 300 s"),
    ({"SIM_BOXBUSY_WAIT": 2}, "!!! boxbusy.py exit 2 - not known to be free"),
    ({"SIM_DEPLOYHOLD_SHOW_OUT": "192.168.1.124: no hold|192.168.1.124: held by census_run (a stub) until 23:59"},
     "!!! another job holds .124"),             # a job that started during the looks: the host side again
])
def test_run_step_on_stub_tools_refuses_before_it_holds_or_reads_the_box(step, sim, why):
    rc, out, calls, looks = step(**sim)
    assert rc == 1 and why in out and "!!! .124 is not free for this step - not run" in out, out[-3000:]
    want = PRELUDE + ["deployhold_show", "boxbusy_wait"]
    assert calls == want + (["deployhold_show"] if "SIM_DEPLOYHOLD_SHOW_OUT" in sim else []), calls
    assert looks == ""


def test_run_step_on_stub_tools_a_job_on_the_host_means_the_box_is_not_even_asked(step):
    rc, out, calls, looks = step(SIM_PGREP_PIDS="4242")
    assert rc == 1 and "boxbusy: not asked - the step is refused above already" in out
    assert calls == PRELUDE + ["deployhold_show"]


@pytest.mark.parametrize("seq,ran,why", [
    ("1", [], "!!! before piece d3_warm a person or another job is using .124"),
    ("2", [], "!!! before piece d3_warm .124 could not be asked whether anyone is using it (boxbusy.py exit 2)"),
    ("0,0,0,1", PIECES[:3], "!!! before piece c1 a person or another job is using .124"),
])
def test_run_step_on_stub_tools_a_look_that_is_not_idle_stops_the_step_before_the_next_piece(step, seq, ran, why):
    rc, out, calls, looks = step(SIM_BOXBUSY=seq)
    assert rc == 1 and why in out, out[-3000:]
    assert [c.split(":")[1] for c in calls if c.startswith("v56k_aa_round:")] == ran
    assert not any(c.startswith(("restore_icd", "d3shots_s6a", "d3cfg_key", "d3cfg_put")) for c in calls), calls
    # the put-back: the step's DOOM 3 is not running (the last piece ended 0, or none ran), so --mine none;
    # its look is not idle either (the last value repeats): nothing written to the box, the hold KEPT
    assert calls[-7:] == ["gatebox_hold:60", "games_gone:none", "boxbusy", "box_state", "local_glides", "cmp_s6a",
                          "gatebox_hold:720"]
    assert "the CD key is NOT checked: someone else is using .124" in out
    assert "DoomConfig.cfg's r_renderer is NOT put back to arb" in out


@pytest.mark.parametrize("seq,s4,shots,why", [
    (",".join(["0"] * 10 + ["1"]), False, 0, "!!! before S4 for the pictures a person or another job"),
    (",".join(["0"] * 11 + ["1"]), True, 0, "!!! before shots a a person or another job"),
    (",".join(["0"] * 12 + ["1"]), True, 1, "!!! before shots c a person or another job"),
])
def test_run_step_on_stub_tools_a_look_before_the_pictures_stops_them(step, seq, s4, shots, why):
    rc, out, calls, looks = step(SIM_BOXBUSY=seq)
    assert rc == 1 and why in out, out[-3000:]
    assert ("restore_icd:S4" in calls) == s4 and calls.count("d3shots_s6a") == shots
    assert calls[-1] == "gatebox_hold:720" and "restore_icd:0.1.100" not in calls


def test_run_step_on_stub_tools_a_piece_that_failed_leaves_its_doom3_the_steps_to_close(step):
    """the bench did not end 0, so its DOOM 3 may still run: put_back passes --mine doom3.exe"""
    rc, out, calls, looks = step(SIM_V56K_AA_ROUND="0,1")
    assert rc == 1 and "!!! piece a1 rc=1" in out
    assert [c for c in calls if c.startswith("v56k_aa_round:")] == ["v56k_aa_round:d3_warm:REBOOT", "v56k_aa_round:a1"]
    assert calls[-10:] == ["gatebox_hold:60", "games_gone:doom3.exe", "boxbusy", "restore_icd:0.1.100", "d3cfg_key",
                           "d3cfg_put", "box_state", "local_glides", "cmp_s6a", "gatebox_release"]


def test_run_step_on_stub_tools_a_picture_run_that_failed_is_followed_by_mine_doom3_once(step):
    rc, out, calls, looks = step(SIM_D3SHOTS_S6A="1")
    assert rc == 1
    after = [calls[k + 1] for k, c in enumerate(calls) if c == "d3shots_s6a"]
    assert after == ["games_gone:doom3.exe", "games_gone:doom3.exe"]    # it found no DOOM 3: MAYRUN 0 again
    assert calls[-9] == "games_gone:none"                                # so the put-back's is none


@pytest.mark.parametrize("seq,s4,why", [
    ("4", False, "a game the step did not start runs - someone else is using .124"),     # before S4 goes on
    ("0,4", True, "!!! after shots a a game the step did not start runs (games_gone.py rc 4)"),
])
def test_run_step_on_stub_tools_someone_elses_game_stops_the_step_and_nothing_of_theirs_is_touched(step, seq, s4, why):
    rc, out, calls, looks = step(SIM_GAMES_GONE=seq)
    assert rc == 1 and why in out, out[-3000:]
    assert ("restore_icd:S4" in calls) == s4
    # put_back: the same answer (the last value repeats) - nothing closed, nothing written, the hold KEPT
    assert calls[-6:] == ["gatebox_hold:60", "games_gone:none", "box_state", "local_glides", "cmp_s6a",
                          "gatebox_hold:720"]


# ------------------------------------------------------------------------- census_run.py
@pytest.fixture
def census(tmp_path, monkeypatch):
    for p in (CSS_FS, CSS_FS.parent / "css_v5"):
        monkeypatch.syspath_prepend(str(p))
    mod = _load("census_run_under_test", CENSUS)
    tree = tmp_path / "tree"
    (tree / "voodoo-cleanroom" / "vcr-kmd" / "out").mkdir(parents=True)
    (tree / "voodoo-cleanroom" / "vcr-kmd" / "out" / "vcrdd.dll").write_bytes(b"census build")
    # the tree's miniport: census_run installs it with the DLL and reads the word it latched
    (tree / "voodoo-cleanroom" / "vcr-kmd" / "out" / "vcrmp.sys").write_bytes(b"census miniport")
    calls, state = [], {"boxbusy": 0, "box": []}

    def run(cmd, *a, **k):              # every process census_run.py starts: recorded, none started
        cmd = [str(c) for c in cmd]
        calls.append(cmd)
        rc, out = 0, ""
        if cmd[0] == "pgrep":
            rc = 1                                                       # no CS:S chain, no S6a step
        elif any(c.endswith("boxbusy.py") for c in cmd):
            seq = state["boxbusy"] if isinstance(state["boxbusy"], list) else [state["boxbusy"]]
            rc = seq.pop(0) if len(seq) > 1 else seq[0]                  # one per look, the last repeats
            if rc == "timeout":
                raise subprocess.TimeoutExpired(cmd, k.get("timeout"))
        elif any(c.endswith("deployhold.py") for c in cmd) and "show" in cmd:
            out = "no holds"                                             # deployhold.py show, nothing held
        return subprocess.CompletedProcess(cmd, rc, out, "")
    # the module's own names only: the real subprocess and time modules stay as they are
    monkeypatch.setattr(mod, "subprocess", types.SimpleNamespace(
        run=run, TimeoutExpired=subprocess.TimeoutExpired, CompletedProcess=subprocess.CompletedProcess))
    monkeypatch.setattr(mod, "time", types.SimpleNamespace(sleep=lambda s: None, strftime=time.strftime))

    async def fake_call(cmd, timeout=60, payload=None):    # every agent command: recorded, none sent
        state["box"].append(cmd)
        return 0, b""
    monkeypatch.setattr(mod.cb, "call", fake_call)
    monkeypatch.setattr(mod.cb, "RetroConnection", NoBox)

    async def no_demo(name):
        return False                                                     # stops the run right after its hold
    monkeypatch.setattr(mod.css_fab, "demo_present", no_demo)

    def go(*extra):
        # the script's parser lives under __main__: this is the namespace it makes (its defaults are
        # pinned by test_census_source_asks_before_it_holds)
        a = types.SimpleNamespace(tree=str(tree), want="", out=str(tmp_path / "out"), demo="fsab_d2b",
                                  settle=150, hold_min=120, wait="--wait" in extra,
                                  idle_wait=43200, idle_every=180)
        return asyncio.run(mod.main(a))
    return mod, calls, state, go, tmp_path


def _kinds(calls):
    out = []
    for c in calls:
        if c[0] == "pgrep":
            out.append("pgrep")
        elif any(x.endswith("boxbusy.py") for x in c):
            out.append("boxbusy" + (" --wait" if "--wait" in c else ""))
        elif any(x.endswith("deployhold.py") for x in c):
            out.append("deployhold " + next(x for x in ("show", "hold", "release") if x in c))
        elif any(x.endswith(("deploy_box.py", "d3dprobe_run.py")) for x in c):
            out.append(next(x for x in c if x.endswith(".py")).rsplit("/", 1)[-1])
    return out


def _census_box(mod, monkeypatch, installed):
    """the box side of a run that gets past its first checks: the demo there, no D3DFastSetup, the
    box's vcrdd.dll the census build (installed) or another one; the plays and the ring faked"""
    async def present(name):
        return True

    async def diag():
        return {}
    want = hashlib.md5(b"census build").hexdigest()
    want_mp = hashlib.md5(b"census miniport").hexdigest()

    async def md5(path):
        if path == mod.VCRMP:
            return (want_mp, b"census miniport") if installed else ("1" * 32, b"the box's own vcrmp.sys")
        return (want, b"census build") if installed else ("0" * 32, b"the box's own vcrdd.dll")

    async def info():                   # the word the miniport latched: one the committed chain ran
        return {"d3d_fastsetup": 0x11}
    played = []

    async def play(a):
        played.append(a.tag)
        return {"fps": 100.0, "ok": True}

    async def ring(out, tag):
        return []
    monkeypatch.setattr(mod.css_fab, "demo_present", present)
    monkeypatch.setattr(mod.css_fab, "diag_values", diag)
    monkeypatch.setattr(mod, "box_md5", md5)
    monkeypatch.setattr(mod.css_fab, "vcrctl_info", info)
    monkeypatch.setattr(mod.css_td, "play", play)
    monkeypatch.setattr(mod, "fetch_ring", ring)
    return played


@pytest.mark.parametrize("rc", [1, 2, 3])
def test_census_refuses_before_its_hold_when_the_box_is_busy_or_cannot_be_asked(census, rc):
    mod, calls, state, go, tmp = census
    state["boxbusy"] = rc
    assert go() == 1
    assert _kinds(calls) == ["boxbusy"]                                  # no hold shown, taken or released
    assert not (tmp / "out" / "summary.json").exists()


def test_census_a_boxbusy_that_gives_no_verdict_in_time_is_no_answer(census):
    mod, calls, state, go, tmp = census
    state["boxbusy"] = ["timeout"]
    assert mod.box_free() == 2
    calls.clear()
    assert go() == 1 and _kinds(calls) == ["boxbusy"]                    # refused: no hold, nothing deployed


def test_census_asks_boxbusy_first_then_holds(census):
    mod, calls, state, go, tmp = census
    assert go() == 1                                                     # stopped by the fake: no demo
    assert _kinds(calls) == ["boxbusy", "deployhold show", "deployhold hold", "deployhold release"]
    assert json.loads((tmp / "out" / "summary.json").read_text())["error"].startswith("RuntimeError: no fsab_d2b")


def test_census_looks_again_before_the_deploy_and_stops_there(census, monkeypatch):
    """review, 2026-12-23: the first look can be long before the deploy (a safe-reboot of the box)"""
    mod, calls, state, go, tmp = census
    _census_box(mod, monkeypatch, installed=False)
    state["boxbusy"] = [0, 1]                    # idle at the start, a person by the time of the deploy
    assert go() == 1
    assert _kinds(calls) == ["boxbusy", "deployhold show", "deployhold hold", "boxbusy", "deployhold release"]
    assert state["box"] == []                    # not even the copy of the box's own DLL
    err = json.loads((tmp / "out" / "summary.json").read_text())["error"]
    assert err.startswith("RuntimeError: before the deploy") and "a person or another job" in err
    calls.clear()
    state["boxbusy"] = [0, 0]                    # idle both times: the deploy runs, after its look
    go()
    assert _kinds(calls)[:5] == ["boxbusy", "deployhold show", "deployhold hold", "boxbusy", "deploy_box.py"]


def test_census_looks_again_before_each_play_and_before_d3dprobe(census, monkeypatch):
    mod, calls, state, go, tmp = census
    played = _census_box(mod, monkeypatch, installed=True)
    state["boxbusy"] = [0, 1]                    # a person before the first play
    assert go() == 1 and played == []
    calls.clear()
    state["boxbusy"] = [0, 0, 0, 0, 1]           # ... before d3dprobe: three plays, no d3dprobe
    assert go() == 1 and played == ["census_warm", "census_t1", "census_t2"]
    assert "d3dprobe_run.py" not in _kinds(calls)
    calls.clear()
    played.clear()
    state["boxbusy"] = [0]                       # idle every time: one look before each, the whole run
    assert go() == 0 and played == ["census_warm", "census_t1", "census_t2"]
    assert _kinds(calls) == ["boxbusy", "deployhold show", "deployhold hold", "boxbusy", "boxbusy", "boxbusy",
                             "boxbusy", "d3dprobe_run.py", "deployhold release"]


def test_census_wait_waits_for_the_jobs_and_then_for_an_idle_box(census):
    mod, calls, state, go, tmp = census
    go("--wait")
    assert _kinds(calls)[:4] == ["pgrep", "pgrep", "boxbusy --wait", "pgrep"]
    bbcall = next(c for c in calls if any(x.endswith("boxbusy.py") for x in c))
    assert bbcall[-5:] == ["192.168.1.124", "--wait", "43200", "--every", "180"]
    calls.clear()
    state["boxbusy"] = 1                                                 # never idle within the wait
    assert go("--wait") == 1 and "deployhold hold" not in _kinds(calls)


def test_census_source_asks_before_it_holds():
    src = CENSUS.read_text()
    main = src[src.index("async def main(a):"):src.index('if __name__ == "__main__":')]
    assert main.index("box_free(") < main.index('deployhold.py", "hold"') < main.index('/ "deploy_box.py"')
    assert re.search(r'if busy != 0:\n\s+log\(.*\n.*\n\s+return 1', main)
    # and one look right before each thing it starts on the box
    assert main.index('deployhold.py", "hold"') < main.index('still_free("the deploy') < main.index('/ "deploy_box.py"')
    assert main.index('still_free(f"play {tag}")') < main.index("css_td.play(")
    assert main.index('still_free("d3dprobe_run.py render")') < main.index('tools/d3dprobe_run.py", IP')
    assert re.search(r'^BOXBUSY = "scripts/fleet/boxbusy\.py"', src, re.M)
    assert re.search(r'"--idle-wait", type=int, default=43200,', src)
    assert re.search(r'"--idle-every", type=int, default=180,', src)


# ------------------------------------------------------------------------- css_td.py: not over someone's CS:S
def test_css_td_refuses_to_launch_over_an_hl2_that_already_runs(monkeypatch, tmp_path):
    """review, 2026-12-23: play collected every hl2.exe it saw and closed it at its bound - a person's too"""
    for p in (CSS_FS, CSS_FS.parent / "css_v5"):
        monkeypatch.syspath_prepend(str(p))
    td = _load("css_td_under_test", CSS_FS / "css_td.py")
    sent = []

    async def someone_plays(cmd, timeout=60, payload=None):
        sent.append(cmd)
        if cmd == "PROCLIST":
            return 0, json.dumps(IDLE + [P(2104, "hl2.exe", 1172)]).encode()
        raise AssertionError(f"sent {cmd!r} while someone else's hl2.exe runs")
    monkeypatch.setattr(td.cb, "call", someone_plays)
    monkeypatch.setattr(td.cb, "RetroConnection", NoBox)
    for mode, fn in (("play", td.play), ("record", td.record)):
        sent.clear()
        with pytest.raises(RuntimeError, match=r"hl2\.exe already runs \(pid 2104\) - not launched"):
            asyncio.run(fn(td.parser().parse_args([mode, "--out", str(tmp_path)])))
        assert sent == ["PROCLIST"], mode                # no DISPLAYCFG, DELETE, UPLOAD, LAUNCH or key

    async def silent(cmd, timeout=60, payload=None):     # a PROCLIST that cannot be read is never "none"
        raise RuntimeError("agent silent for 120 s (a stub)")
    monkeypatch.setattr(td.cb, "call", silent)
    with pytest.raises(RuntimeError, match="agent silent"):
        asyncio.run(td.play(td.parser().parse_args(["play", "--out", str(tmp_path)])))
