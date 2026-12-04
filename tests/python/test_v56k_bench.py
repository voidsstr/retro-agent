"""
v56k_bench / v56k_screen: the Voodoo 5 6000 benchmark campaign runner.

Each test here locks in a defect that was real on 2026-09-12 while measuring
the V5 6000 at .191, and most of them assert the NEGATIVE path - a checker that
can only say OK is the exact failure this project keeps paying for.

The defects, in the order they were found:

1. The old benchmark_runner.py iterated an `fsaa` axis and NEVER APPLIED it,
   writing the requested level into results.csv as though it had taken effect.
   v56k_bench applies SSTH3_SLI_AA_CONFIGURATION and reads it back.
2. Adding the `api` column mid-campaign wrote NEW rows in the NEW order under
   the OLD header, shifting every later field by one while the file stayed
   perfectly well-formed. Two rows were corrupted for real.
3. The stall detector gave up on a run whose log stopped growing - but an id
   engine prints nothing between loading the map and finishing the timedemo, so
   a healthy 4x-AA run at 1600x1200 is silent for minutes.
4. Two of the nine configurations the driver's control panel offers wedge the
   display driver and kill the agent (cfg 2 = 2-chip SLI, cfg 8 = 4-chip 8x AA),
   each costing a trip to the machine.
"""

import csv
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load(name):
    path = REPO / "scripts" / "benchmarks" / f"{name}.py"
    if not path.exists():
        pytest.skip(f"{path} not present")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def bench():
    return _load("v56k_bench")


@pytest.fixture(scope="module")
def screen():
    return _load("v56k_screen")


# --------------------------------------------------------------------------- #
# 1. the AA axis is the driver's own enumeration, not an invented scale
# --------------------------------------------------------------------------- #

def test_aa_configs_match_the_drivers_own_tweak_map(bench):
    """The chip/AA table is read out of 3dfx Tools' descriptors on the card.

    QuadChipAASLI's "Tweak Map" is 0,5,6,7,8 for Single Chip Only / Fastest
    Performance / 2,4,8 Sample AA; DualChipAASLI's is 0,2,3,4; SingleChip's is
    0,1. Anything that renumbers these is mislabeling every row in the article.
    """
    expect = {
        0: (1, 1), 1: (1, 2),
        2: (2, 1), 3: (2, 2), 4: (2, 4),
        5: (4, 1), 6: (4, 2), 7: (4, 4), 8: (4, 8),
    }
    got = {k: (v["chips"], v["samples"]) for k, v in bench.AA_CONFIGS.items()}
    assert got == expect


def test_eight_sample_aa_requires_four_chips(bench):
    """8x is the card's whole reason for existing and cannot exist on fewer
    chips - if this ever passes with chips<4 the table has been corrupted."""
    assert bench.AA_CONFIGS[8]["chips"] == 4
    assert bench.AA_CONFIGS[8]["samples"] == 8
    for cfg, meta in bench.AA_CONFIGS.items():
        if meta["samples"] == 8:
            assert meta["chips"] == 4, f"cfg {cfg} claims 8 samples on fewer chips"


# --------------------------------------------------------------------------- #
# 2. the CSV column migration - a defect that really corrupted rows
# --------------------------------------------------------------------------- #

def test_migrate_header_rewrites_an_older_header_without_losing_rows(bench, tmp_path):
    csv_path = tmp_path / "results.csv"
    old_cols = [c for c in bench.CSV_COLS if c != "api"]
    with csv_path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=old_cols)
        w.writeheader()
        w.writerow({c: "" for c in old_cols} | {
            "title": "Quake III Arena", "res": "640x480", "width": "640",
            "height": "480", "colordepth": "16", "aa_cfg": "5",
            "chips": "4", "samples": "1", "aa_label": "4chip-noaa",
            "avg_fps": "150.2", "status": "ok"})

    bench.migrate_header(csv_path)

    rows = list(csv.DictReader(csv_path.open()))
    assert len(rows) == 1, "migration must not lose measured rows"
    r = rows[0]
    # The whole point: fields did not shift. width is still a width.
    assert r["width"] == "640" and r["height"] == "480"
    assert r["avg_fps"] == "150.2" and r["status"] == "ok"
    assert r["api"] == "", "a column the old file lacked must read blank, not shifted"
    assert (tmp_path / "results.csv.pre-migration").exists(), \
        "the previous file must be kept, not silently replaced"


def test_migrate_header_is_a_noop_when_the_header_already_matches(bench, tmp_path):
    csv_path = tmp_path / "results.csv"
    with csv_path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=bench.CSV_COLS)
        w.writeheader()
    before = csv_path.read_bytes()
    bench.migrate_header(csv_path)
    assert csv_path.read_bytes() == before
    assert not (tmp_path / "results.csv.pre-migration").exists()


def test_append_row_writes_every_column_in_the_declared_order(bench, tmp_path):
    """append_row must key off CSV_COLS, so a row missing a field lands blank in
    the right place rather than shifting the ones after it."""
    csv_path = tmp_path / "results.csv"
    bench.append_row(csv_path, {"title": "T", "avg_fps": "1.5", "status": "ok"})
    with csv_path.open(newline="") as fh:
        rd = csv.reader(fh)
        assert next(rd) == bench.CSV_COLS
        row = next(rd)
    assert len(row) == len(bench.CSV_COLS)
    d = dict(zip(bench.CSV_COLS, row))
    assert d["title"] == "T" and d["avg_fps"] == "1.5" and d["status"] == "ok"


# --------------------------------------------------------------------------- #
# 3. a quiet log is not a hang until the renderer has identified itself
# --------------------------------------------------------------------------- #

def test_a_silent_log_after_the_renderer_came_up_is_not_a_wedge(bench):
    """id engines print NOTHING through the timedemo. Treating that silence as
    a hang would have recorded every slow high-resolution AA run as broken."""
    assert bench.renderer_up("GL_RENDERER: Mesa Glide v0.63 Voodoo5 6000 (tm)")
    assert bench.renderer_up("...Bound to GlideDrv.dll")
    assert bench.renderer_up("GR_RENDERER: Glide")


def test_a_log_that_never_reached_the_renderer_is_a_wedge(bench):
    """This is the real 8x-AA signature: the log ends at the OpenGL shutdown
    that precedes re-init and no renderer line ever appears."""
    assert not bench.renderer_up("")
    assert not bench.renderer_up(None)
    assert not bench.renderer_up(
        "...setting mode -1\nShutting down OpenGL subsystem\n"
        "...wglMakeCurrent( NULL, NULL ): success")


def test_the_fps_line_is_parsed_in_both_id_punctuation_styles(bench):
    """Quake III/II write '1260 frames, 8.2 seconds: 154.2 fps'; GLQuake writes
    the same numbers with no punctuation at all."""
    q3 = bench.Quake3()
    for raw in ("1260 frames, 8.2 seconds: 154.2 fps",
                "1260 frames 8.2 seconds 154.2 fps"):
        got = q3.parse(raw)
        assert got == {"frames": 1260, "seconds": 8.2, "avg_fps": 154.2}, raw


def test_the_last_timedemo_in_the_log_wins(bench):
    """A log can hold an earlier run; the measured one is the final line."""
    q3 = bench.Quake3()
    raw = ("1260 frames, 50.9 seconds: 24.7 fps\n"
           "...\n1260 frames, 8.2 seconds: 154.2 fps\n")
    assert q3.parse(raw)["avg_fps"] == 154.2


# --------------------------------------------------------------------------- #
# 4. the configurations that kill the box, and the ones merely suspected
# --------------------------------------------------------------------------- #

def test_the_measured_box_killers_are_excluded_by_default(bench):
    """cfg 2 and cfg 8 each took the agent down on .191. A campaign that needs
    someone at the machine halfway through is not a campaign."""
    assert 2 in bench.HAZARD_CONFIGS
    assert 8 in bench.HAZARD_CONFIGS
    for cfg, why in bench.HAZARD_CONFIGS.items():
        assert why.strip(), f"cfg {cfg} is excluded with no stated reason"


def test_suspected_and_measured_are_kept_apart(bench):
    """'We looked and it cannot work' and 'we never looked' are different facts
    and must not render the same - cfg 3 and 4 are the same DualChipAASLI
    family as cfg 2 but have never been tested."""
    assert set(bench.SUSPECT_CONFIGS) == {3, 4}
    assert not set(bench.SUSPECT_CONFIGS) & set(bench.HAZARD_CONFIGS)
    for why in bench.SUSPECT_CONFIGS.values():
        assert "UNTESTED" in why.upper()


def test_the_dangerous_game_local_glide_is_refused_not_merely_noted(bench):
    """989,027 bytes is the clean-room glide3x_h5, which hard-freezes this
    4-chip board (FINDINGS 2026-09-04) and is staged in Quake2Complete right
    now. 1,310,720 is the nGlide wrapper, which merely bypasses the card."""
    assert 989027 in bench.DANGEROUS_GLIDE
    assert 1310720 in bench.WRAPPER_GLIDE
    assert not set(bench.DANGEROUS_GLIDE) & set(bench.WRAPPER_GLIDE)


# --------------------------------------------------------------------------- #
# 5. the screener keeps refused and hung apart
# --------------------------------------------------------------------------- #

def test_screener_distinguishes_a_clean_refusal_from_a_hang(screen):
    """Both fail to render, but a clean refusal costs nothing and a hang costs a
    walk to the machine - collapsing them loses the only operational difference."""
    assert screen.classify("RESULT: ok")[0] == "open"
    assert screen.classify("RESULT: winopen-refused")[0] == "refused"
    assert screen.classify("RESULT: probe-ok-noopen")[0] == "noopen"

    verdict, detail = screen.classify(
        "step: grSstWinOpen(hWnd=0x00070123, res=640x480, 60Hz, ABGR, ...)")
    assert verdict == "hung"
    assert "grSstWinOpen" in detail, "a hang must name where it died"


def test_screener_reports_a_hang_when_there_is_no_result_line_at_all(screen):
    """The probe flushes each step to disk, so a truncated log IS the evidence;
    absence of RESULT must never be read as success."""
    assert screen.classify("")[0] == "hung"
    assert screen.classify("glideprobe: res=640x480\nstep: grGlideInit()")[0] == "hung"


# --------------------------------------------------------------------------- #
# v56k_sweep wedge recovery + the agent watchdog that makes it possible
#
# Added 2026-09-15. Until the watchdog existed, a wedge took the agent's
# process down with it and the box was gone until somebody walked to it - so
# the only safe thing the sweep could do was stop, which it did, after ONE
# measured cell of a nine-config matrix. These lock in the two halves of the
# fix: the box restarts its own agent, and the sweep spends another boot only
# when the last one actually measured something.
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def sweep():
    return _load("v56k_sweep")


@pytest.fixture(scope="module")
def watchdog():
    path = REPO / "scripts" / "fleet" / "install-agent-watchdog.py"
    if not path.exists():
        pytest.skip(f"{path} not present")
    spec = importlib.util.spec_from_file_location("install_agent_watchdog", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["install_agent_watchdog"] = mod
    spec.loader.exec_module(mod)
    return mod


def _write_csv(path, rows):
    cols = ["title", "api", "res", "colordepth", "aa_cfg", "status", "avg_fps"]
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def test_measured_cells_counts_only_verified_rows(sweep, tmp_path):
    """A wedged pass still APPENDS its failed cell, so counting rows would
    report progress on a pass that measured nothing and buy it another boot,
    forever."""
    _write_csv(tmp_path / "results.csv", [
        {"title": "Quake III Arena", "api": "opengl-icd", "res": "640x480",
         "colordepth": "16", "aa_cfg": "1", "status": "ok", "avg_fps": "106.9"},
        {"title": "Quake III Arena", "api": "opengl-icd", "res": "800x600",
         "colordepth": "16", "aa_cfg": "1", "status": "wedged", "avg_fps": ""},
    ])
    assert sweep.measured_cells(tmp_path) == 1


def test_measured_cells_is_zero_before_the_first_run(sweep, tmp_path):
    assert sweep.measured_cells(tmp_path) == 0


def test_a_config_gets_more_than_one_attempt_by_default(sweep):
    """One wedge must cost a reboot, not the sweep."""
    import argparse as _ap
    p = [a for a in _parser_actions(sweep) if a.dest == "attempts"]
    assert p and p[0].default > 1


def _parser_actions(mod):
    import argparse
    ap = argparse.ArgumentParser()
    # rebuild the parser the way main() does, without running it
    src = (REPO / "scripts" / "benchmarks" / "v56k_sweep.py").read_text()
    ns = {"argparse": argparse}
    body = src[src.index("    ap = argparse.ArgumentParser("):src.index("    a = ap.parse_args()")]
    exec("import argparse\n" + "\n".join(l[4:] for l in body.splitlines()), ns)
    return ns["ap"]._actions


def test_the_watchdog_is_a_separate_run_value_from_the_agent(watchdog):
    """Clobbering HKLM Run\\RetroAgent would replace the thing it exists to
    restart - and auto-login is what starts the agent after a reboot."""
    assert watchdog.RUN_VAL != "RetroAgent"


def test_the_watchdog_never_puts_a_password_in_argv(watchdog):
    """The reason this is a Run-key loop and not `schtasks /ru <user> /rp
    <password>`. The console password is a documented fleet convention rather
    than a secret, but argv lands in transcripts regardless."""
    # Only what actually reaches the box - the module docstring EXPLAINS why
    # /rp is avoided, and scanning it fails the test for saying so.
    shipped = watchdog.WATCHDOG + watchdog.WD_PATH + watchdog.RUN_KEY + watchdog.RUN_VAL
    assert "/rp" not in shipped
    assert "password" not in shipped.lower()
    assert "schtasks" not in shipped.lower()


def test_the_watchdog_relaunches_detached_and_keeps_looping(watchdog):
    """`start ""` so the loop does not block on the agent it just started, and
    a goto so one restart is not the end of the supervision."""
    assert 'start ""' in watchdog.WATCHDOG
    assert "goto loop" in watchdog.WATCHDOG
    assert "ping -n" in watchdog.WATCHDOG, "XP's shell has no `timeout` command"


def test_the_watchdog_batch_is_crlf(watchdog):
    """A LF-only .cmd is not reliably parsed by XP's command processor."""
    assert "\r\n" in watchdog.WATCHDOG
    assert "\n" not in watchdog.WATCHDOG.replace("\r\n", "")


def test_the_watchdog_starts_minimized_and_never_twice(watchdog):
    """Measured on .124 (2026-09-29): a bare .cmd in the Run key opened the loop
    in a normal console window at every logon, over the desktop icons. The Run
    data starts it minimized, install() reads the DATA back (the old bare path
    is still "present" by name), and a running loop is not started twice: since
    2026-12-04 install() stops every running loop by PID before it starts the
    new one, and fails unless exactly one runs afterwards."""
    import inspect
    assert watchdog.RUN_DATA == r"cmd /c start /min " + watchdog.WD_PATH
    src = inspect.getsource(watchdog.install)
    assert "REG_SZ {RUN_DATA}" in src and "if got != RUN_DATA:" in src
    assert src.index("await stop_loops(ip)") < src.index('LAUNCH {RUN_DATA}') < src.index("len(pids) != 1")
    # remove() deletes the VALUE: the agent's REGDELETE only deletes keys
    rm = inspect.getsource(watchdog.remove)
    assert "REGDELETE HKLM" not in rm and "reg delete" in rm and "/v {RUN_VAL}" in rm
    assert watchdog.run_data_of('{"values":[{"name":"RetroAgentWD","data":"x"}]}') == "x"
    assert watchdog.run_data_of('{"values":[]}') is None


def test_the_watchdog_logs_every_restart(watchdog):
    """A supervisor that silently fixes things hides how often the driver
    wedges - which is the measurement this campaign is actually for."""
    assert ">>" in watchdog.WATCHDOG and "agentwd.log" in watchdog.WATCHDOG


# --- 2026-12-04: the watchdog acts only on positive evidence, seen twice ----
# The first loop treated "tasklist printed no retro_agent.exe line" as "gone"
# and answered with taskkill /f. On .124 it killed the agent 1 s after boot
# (not listening YET) and again during a Halo timedemo on the 255 MB box (the
# process existed: the copy it started found its mutex held). These pin the
# rules; `install-agent-watchdog.py <ip> --simulate` proves the decisions on
# the box itself, since only cmd.exe can say what a batch file does.

def _wd_lines(watchdog):
    return watchdog.WATCHDOG.split("\r\n")


def test_the_watchdog_sleeps_before_its_first_look(watchdog):
    """At boot the agent listens ~16 s after the Run key starts it; a look at
    once reads that as a wedge and kills a healthy agent."""
    lines = _wd_lines(watchdog)
    assert lines[lines.index(":loop") + 1] == "ping -n 91 127.0.0.1 >nul"


def test_the_watchdog_kills_only_after_two_notlistening_looks(watchdog):
    """One taskkill, reachable only past: look 2 not ok / unknown / gone, and
    look 1 notlistening. A 'gone' verdict never kills anything."""
    lines = _wd_lines(watchdog)
    kills = [i for i, l in enumerate(lines) if "taskkill" in l]
    assert len(kills) == 1
    order = ["call :look 2", 'if "%WD_STATE%"=="ok" goto falsealarm',
             'if "%WD_STATE%"=="unknown" goto unknown', 'if "%WD_STATE%"=="gone" goto gone',
             'if not "%WD_FIRST%"=="notlistening" goto unsettled']
    idx = [lines.index(o) for o in order]
    assert idx == sorted(idx) and idx[-1] < kills[0]
    # nothing between the last guard and the kill can jump past the guards
    assert not any(l.startswith(":") for l in lines[idx[-1]:kills[0]])
    # 'gone' starts an agent and kills nothing
    g = lines.index(":gone")
    seg = lines[g:lines.index("goto loop", g)]
    assert not any("taskkill" in l for l in seg) and any('start ""' in l for l in seg)


def test_the_watchdog_never_acts_on_an_unusable_answer(watchdog):
    """A tool that failed (no 'retro_agent.exe', no 'No tasks', no LISTENING at
    all) leaves WD_STATE=unknown, and the unknown / unsettled / false-alarm
    paths log and go back to sleep - no kill, no start."""
    lines = _wd_lines(watchdog)
    for label in (":unknown", ":unsettled", ":falsealarm"):
        i = lines.index(label)
        seg = lines[i:lines.index("goto loop", i) + 1]
        assert any(">> %WD_LOG%" in l for l in seg), label
        assert not any("taskkill" in l or 'start ""' in l for l in seg), label
    look = lines[lines.index(":look"):]
    assert look[1] == "set WD_STATE=unknown"
    # 'gone' only from tasklist's own positive "No tasks" line
    gone = look.index("set WD_STATE=gone")
    assert 'find /i "No tasks"' in look[gone - 2] and look[gone - 1] == "if not %ERRORLEVEL%==0 goto :eof"


def test_the_watchdog_tests_exact_errorlevels_on_fresh_files(watchdog):
    """A crashed tool exits NEGATIVE, which `if errorlevel 1` reads as success
    (find crashed 0xC0000005 on .124). Every test is an exact %ERRORLEVEL%,
    every find reads a file through `<`, and every look deletes its files
    first so a failed redirect cannot leave the previous look's answer."""
    w = watchdog.WATCHDOG
    assert "if errorlevel" not in w.lower() and "if not errorlevel" not in w.lower()
    for l in _wd_lines(watchdog):
        if l.startswith(("find ", "findstr ")):
            assert " < %WD_DIR%\\" in l and l.endswith(">nul"), l
        assert "| find" not in l, l
    look = _wd_lines(watchdog)[_wd_lines(watchdog).index(":look"):]
    assert look.index("del %WD_DIR%\\agentwd_tl%1.txt >nul 2>&1") < \
        next(i for i, l in enumerate(look) if l.startswith("tasklist "))
    assert look.index("del %WD_DIR%\\agentwd_ns%1.txt >nul 2>&1") < \
        next(i for i, l in enumerate(look) if l.startswith("netstat "))


def test_the_watchdog_waits_for_a_killed_agent_before_starting_one(watchdog):
    """TerminateProcess returns before the process is gone; a copy started
    into that window exits on the dying one's mutex (.124, 11:44:11)."""
    lines = _wd_lines(watchdog)
    k = next(i for i, l in enumerate(lines) if "taskkill" in l)
    w = lines.index(":waitgone")
    assert k < w and "if %ERRORLEVEL%==1 goto start" in lines[w:lines.index(":gone")]


def test_the_watchdog_has_no_parentheses(watchdog):
    """No blocks, so no expanded value can close one (CLAUDE.md's rule)."""
    assert "(" not in watchdog.WATCHDOG and ")" not in watchdog.WATCHDOG


def test_install_stops_the_running_loop_before_rewriting_its_file(watchdog):
    """cmd.exe re-reads a running batch at a saved byte offset, so a loop asleep
    in `ping` when agentwd.cmd changes resumes mid-way through the NEW text -
    possibly on its taskkill line. Stop it by PID first, and never with /t:
    the agent is a child of the loop that last started it."""
    import inspect
    src = inspect.getsource(watchdog.install)
    assert src.index("await stop_loops(ip)") < src.index("await upload(ip, WD_PATH, WATCHDOG)")
    stop = inspect.getsource(watchdog.stop_loops)
    import re as _re
    kills = _re.findall(r'"EXEC taskkill[^"]*"', stop)
    assert kills == ['"EXEC taskkill /f /pid {pid}"'], kills   # by PID, and no /t
    assert "len(pids) != 1" in src, "install must verify exactly one loop runs afterwards"


def test_the_simulation_disarms_every_effect_and_covers_every_path(watchdog):
    """--simulate runs WATCHDOG's own text on the box. Every substitution must
    still match (or the simulation silently stops testing that line), nothing
    armed may survive, and every exit of the loop needs a case."""
    sim = watchdog.simulation_script()            # raises if a substitution went stale
    for armed in ("taskkill", 'start ""', "agentwd", "ping -n 91"):
        assert armed not in sim
    assert sim.count("echo SIM-KILL >> %WD_LOG%") == 1 and sim.count("echo SIM-START >> %WD_LOG%") == 1
    wants = " ".join(" ".join(c[5]) for c in watchdog.SIM_CASES)
    for path in ("listed but not listening on two looks", "second look: gone - starting it",
                 "no usable answer - left alone", "serving - left alone",
                 "not the same verdict twice", "still listed after"):
        assert path in wants, path
    # and the judge really judges
    assert watchdog.judge_simulation("x", "a SIM-START", ["a"], ["SIM-START"])
    assert not watchdog.judge_simulation("x", "a b SIMEND", ["a", "SIMEND"], ["SIM-KILL"])


# --------------------------------------------------------------------------- #
# v56k_shots - the image-quality pass
#
# The first version of that file carried its OWN copy of the cvar dialect, and
# the copy was wrong in two ways the fps campaign had already paid to learn: it
# set LATCHED cvars from a command-line exec (which lands after R_Init, so they
# either do nothing or need the vid_restart that hung the driver at 8x AA), and
# it wrote Quake III's cvars into Quake II. These pin the engine facts.
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def shots():
    return _load("v56k_shots")


def test_quake2_waits_one_frame_per_line_because_its_wait_takes_no_argument(shots):
    """id Tech 2's `wait` is not id Tech 3's. `wait 250` there delays a SINGLE
    frame and photographs the opening frame of the demo - a shot that looks
    perfectly fine and is the wrong scene at every AA level."""
    cfg = shots.Q2Shot(wait_frames=250).bench_cfg()
    lines = [l.strip() for l in cfg.splitlines()]
    assert lines.count("wait") >= 250
    assert not any(l.startswith("wait ") for l in lines), \
        "an argument to id Tech 2's wait is silently ignored"


def test_quake3_keeps_the_latched_cvars_out_of_the_exec_file(shots):
    """r_mode/r_customwidth/r_colorbits are CVAR_LATCH. In the file the command
    line execs they arrive after R_Init, and 'fixing' that with vid_restart is
    what wedged the board at 4 chips / 8x AA."""
    cfg = shots.Q3Shot().bench_cfg()
    for latched in ("r_mode", "r_customwidth", "r_customheight",
                    "r_colorbits", "r_texturebits", "r_fullscreen"):
        assert latched not in cfg, f"{latched} is latched - it belongs in fleetres.cfg"
    assert "vid_restart" not in cfg


def test_quake3_still_sets_the_latched_cvars_somewhere(shots):
    """The negative above is only safe because the launcher sets them BEFORE
    R_Init, by both routes that agree."""
    g = shots.Q3Shot()
    assert 'r_customwidth "800"' in g.fleetres_cfg(800, 600, 16)
    assert "+set r_customwidth 800" in g.setargs(800, 600, 16)


def test_rtcw_never_asks_for_r_mode_minus_one(shots):
    """RtCW's id Tech 3 fork has no r_mode -1 branch: it renders 640x480 rather
    than erroring, so the whole column would be the wrong resolution and look
    fine."""
    bat = shots.RTCWShot().launch_bat(1024, 768, 16, {})
    assert "+set r_mode 6" in bat
    assert "r_mode -1" not in bat
    assert "r_customwidth" not in bat


def test_rtcw_refuses_a_resolution_its_mode_table_does_not_have(shots):
    """Rounding to a nearby mode would silently mislabel the capture."""
    g = shots.RTCWShot()
    assert g.supports(1024, 768, 16) is None
    why = g.supports(1280, 960, 16)
    assert why and "mode table" in why


def test_every_shot_title_photographs_a_fixed_scene(shots):
    """A shot taken 'a few seconds in' lands on a different frame each run, and
    edge-quality differences are subtler than scene differences."""
    for make in shots.GAMES.values():
        g = make()
        cfg = g.bench_cfg() if hasattr(g, "bench_cfg") else g.shot_cfg()
        assert "screenshot" in cfg.lower()
        assert "wait" in cfg
        assert cfg.strip().endswith("quit")


def test_the_sweep_refuses_a_results_directory_that_will_not_survive(sweep, tmp_path, capsys):
    """A results path that can vanish is worse than none: every reboot the
    sweep spends is unrecoverable hardware time and the rows are the only
    record of it. A session scratchpad under /tmp is deleted when the session
    ends - which really happened, taking 14 measured rows with it."""
    import argparse
    ap = [a for a in _parser_actions(sweep) if a.dest == "allow_volatile_outdir"]
    assert ap, "the escape hatch must exist, and be explicit"
    assert ap[0].default is False, "volatile results must be opt-in"
    src = (REPO / "scripts" / "benchmarks" / "v56k_sweep.py").read_text()
    assert "/tmp/" in src and "REFUSING" in src


# --------------------------------------------------------------------------- #
# Version tracking (user requirement, 2026-09-15): every benchmark row must
# record WHAT WAS RUNNING - the game binary included - not just how fast it ran.
# --------------------------------------------------------------------------- #

def test_every_row_records_the_game_and_driver_under_test(bench):
    """A number without its versions cannot be compared against a later one."""
    for col in ("game_exe", "game_size", "game_md5",
                "driver_pkg", "driver_ver", "glide3x_md5", "icd_md5",
                "os_build", "agent_ver", "gpu"):
        assert col in bench.CSV_COLS, f"{col} must be stamped on every row"


def test_the_version_columns_are_at_the_end_so_older_rows_still_migrate(bench):
    """migrate_header rewrites an older CSV, but status/notes must stay last:
    they are what a reader scans for, and a column added AFTER them would put
    the failure reason in the middle of a hash soup."""
    assert bench.CSV_COLS[-2:] == ["status", "notes"]


def test_versions_are_identified_by_hash_not_only_by_version_string(bench):
    """A driver DLL here may carry no version resource, or carry the version of
    the package it was rebranded from - AmigaMerlin ships rebranded 3dfx
    binaries. Only a hash actually distinguishes two builds."""
    assert "glide3x" in bench.VERSION_FILES and "icd" in bench.VERSION_FILES
    src = (REPO / "scripts" / "benchmarks" / "v56k_bench.py").read_text()
    assert "hashlib.md5" in src


def test_a_retroactive_probe_never_overwrites_a_runtime_capture():
    """A value captured while the run happened is evidence; one probed days
    later is an assumption, and must not be able to replace the first."""
    path = REPO / "scripts" / "benchmarks" / "v56k_versions.py"
    if not path.exists():
        pytest.skip("v56k_versions.py not present")
    src = path.read_text()
    assert "retroactive" in src
    # the guard itself: only fill a cell that is empty
    assert 'not (r.get(k) or "").strip()' in src
    assert "versions backfilled retroactively" in src, \
        "a backfilled row must say so in the row"


# --------------------------------------------------------------------------- #
# The ported UT99 and RtCW routes (2026-09-16)
# --------------------------------------------------------------------------- #

def test_rtcw_refuses_the_4_3_high_mode_it_does_not_have(bench):
    """RtCW's fork has no r_mode -1 and no 1280x960; it would render 640x480
    and look fine."""
    t = bench.RTCW()
    assert t.supports(1024, 768, 16) is None
    assert t.supports(1280, 960, 16)
    assert "+set r_mode 6" in t.launch_bat(1024, 768, 16, {})
    assert "r_mode -1" not in t.launch_bat(1024, 768, 16, {})
    assert "+set r_glDriver 3dfxogl" in t.launch_bat(640, 480, 16, {})


def test_ut99_route_is_the_proven_keybind_timedemo(bench):
    """UE1's -benchmark never exits on this build; the fleet's route is F9 ->
    timedemo of UTbench.dem, F10 -> clean Exit (which flushes the locked log
    and leaves no Running.ini)."""
    t = bench.UT99Bench("opengl")
    assert "-log=bench.log" in t.launch_bat({})
    assert t.parse("Log: 2200 frames rendered in 31.9 seconds. Min 40.1 Max 120.2 Avg 68.9 fps.") == \
        {"frames": 2200, "seconds": 31.9, "avg_fps": 68.9}
    assert t.parse("no summary here") is None
    assert (bench.DEMOS / "UTbench.dem").exists() and (bench.DEMOS / "wolfbench.dm_60").exists()


def test_quiesce_closes_the_hardware_wizard(bench):
    """A modal dialog steals focus from a fullscreen game and eats the synthetic
    keystrokes the UE1 route depends on; .124 raises one after every boot."""
    import inspect
    assert "Found New Hardware Wizard" in inspect.getsource(bench.quiesce)


def test_the_new_titles_are_registered(bench):
    assert "ut99" in bench.TITLES and "rtcw" in bench.TITLES
    assert bench.TITLES["ut99"]("glide").tid == "ut99:glide"


def test_ue1_ini_patcher_drops_a_duplicated_managed_section(bench):
    """An earlier append left UnrealTournament.ini with two
    [WinDrv.WindowsClient] blocks; UE1 honours the first and the second only
    confuses the next reader. The patcher must merge, not patch twice."""
    import asyncio
    t = bench.UT99Bench("opengl")
    ini = ("[Engine.Engine]\nGameRenderDevice=GlideDrv.GlideRenderDevice\n\n"
           "[WinDrv.WindowsClient]\nFullscreenViewportX=1024\nFullscreenViewportY=768\nFullscreenColorBits=16\n\n"
           "[WinDrv.WindowsClient]\nFullscreenViewportX=640\nFullscreenViewportY=480\n")
    class FakeBox:
        def __init__(self): self.uploads = {}
        async def download(self, path): return ini.encode("latin-1") if path.endswith("UnrealTournament.ini") else b"x"
        async def upload(self, path, data): self.uploads[path] = data.decode("latin-1")
    box = FakeBox()
    asyncio.run(t._patch_ini(box, 800, 600, 32))
    new = box.uploads[t.ini]
    assert new.count("[WinDrv.WindowsClient]") == 1
    assert "FullscreenViewportX=800" in new and "FullscreenColorBits=32" in new
    assert "FullscreenViewportX=640" not in new
    assert "GameRenderDevice=OpenGLDrv.OpenGLRenderDevice" in new


def test_ut99_parse_takes_the_demo_not_the_toggle_blip(bench):
    """UE1 prints a summary every time timedemo is toggled: a '3 frames in
    0.11 s ... Avg 25.62 fps' blip precedes the real '2937 frames ... Avg 66.44
    fps'. Taking the first match published 25.6 fps for a 66 fps run."""
    t = bench.UT99Bench("glide")
    raw = ("ScriptLog: 3 frames rendered in 0.11 seconds. Min 0.00 Max 0.00 Avg 25.62 fps.\n"
           "ScriptLog: 2937 frames rendered in 44.19 seconds. Min 42.28 Max 113.74 Avg 66.44 fps.\n")
    assert t.parse(raw) == {"frames": 2937, "seconds": 44.19, "avg_fps": 66.44}


def test_rtcw_pins_the_driver_in_a_config_the_engine_reads(bench):
    """r_glDriver is latched and the staged build's config wins over +set: the
    engine loaded gl/openglv5.dll despite '+set r_glDriver 3dfxogl'. The pin
    goes into the config file, created when absent."""
    import asyncio
    t = bench.RTCW(api="amigamerlin")
    class FakeBox:
        def __init__(self): self.files = {}
        async def download(self, path): return self.files.get(path)
        async def upload(self, path, data): self.files[path] = data
    box = FakeBox()
    asyncio.run(t._pin_gldriver(box))
    for cfg in t.cfgs:
        # 2026-09-25: and r_glIgnoreWicked3D 1, without which RtCW 1.4 forces
        # gl/openglv5.dll on a 3dfx card whatever r_glDriver says
        assert box.files[cfg] == b'seta r_glDriver "3dfxogl"\r\nseta r_glIgnoreWicked3D "1"\r\n'
    t2 = bench.RTCW(api="openglv5")
    assert t2.gldriver == "gl/openglv5.dll" and t2.tid == "rtcw:openglv5" and t2.api == "opengl-3dfx-openglv5"

def test_rtcw_verify_driver_flags_wrong_icd(bench):
    """RtCW reads back GL_VENDOR: a mismatch between the ICD asked for and the
    one loaded (latched r_glDriver losing the first launch) is reported, not
    published as a clean number. Retiring the wrong ICD to force it wedged the
    box, so read-back is how honesty is kept."""
    am = bench.RTCW(api="amigamerlin")
    mesa = "GL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.63 Voodoo5 6000 (tm)\n"
    wick = "GL_VENDOR: METABYTE/WICKED3D\nGL_RENDERER: 3Dfx Interactive Voodoo5(tm)\n"
    assert am.verify_driver(mesa) == (True, "")
    ok, note = am.verify_driver(wick)
    assert ok is False and "driver-mismatch" in note
    ov5 = bench.RTCW(api="openglv5")
    assert ov5.verify_driver(wick)[0] is True
    assert ov5.verify_driver(mesa)[0] is False
    # no GL_VENDOR in the log -> cannot judge, do not fail the row
    assert am.verify_driver("nothing here")[0] is True


def _diag():
    import importlib.util, sys
    from pathlib import Path
    p = Path(__file__).resolve().parents[2] / "scripts" / "benchmarks" / "v56k_diag.py"
    sys.path.insert(0, str(p.parent))
    spec = importlib.util.spec_from_file_location("v56k_diag", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def test_watson_decode_names_the_faulting_glide_entry(tmp_path):
    """The Quake III 'hang' was an int3 inside AmigaMerlin's retail glide3x,
    reached from its Mesa ICD. Decoding that from drwtsn32.log is what turned a
    wedge into a diagnosis, so the parser is pinned to the real log shape."""
    log = tmp_path / "drwtsn32.log"
    log.write_text(
        "Application exception occurred:\n"
        "        App: C:\\Games\\Quake3-TeamArena\\quake3.exe (pid=1008)\n"
        "        When: 4/2/2003 @ 21:16:14.437\n"
        "        Exception number: 80000003 (hardcoded breakpoint)\n"
        "function: glide3x!grDrawTriangle\n"
        "*----> Stack Back Trace <----*\n"
        "ChildEBP RetAddr  Args to Child\n"
        "01469f98 61f465a1 0e300048 00000000 00000006 glide3x!grDrawTriangle+0x2d\n"
        "01469fd8 61f3a55a 0e300048 0e556acc 00000001 3dfxogl+0xc65a1\n"
        "0146a088 0046208d 00000004 00000006 00001405 3dfxogl+0xb9608\n"
        "00000000 00000000 00000000 00000000 00000000 quake3+0x6208d\n")
    d = _diag().watson_decode(log)
    assert d["records"][0]["exception"].startswith("80000003")
    assert "quake3.exe" in d["records"][0]["app"]
    assert d["fault_function"] == "glide3x!grDrawTriangle"
    assert d["frames"][0] == "glide3x!grDrawTriangle+0x2d"
    assert "quake3+0x6208d" in d["frames"]


def test_ring_summary_flags_a_stalled_crtc(tmp_path):
    """A CRTC that stops advancing is a wedge signature no register diff shows:
    nothing CHANGES, which reads identically to a healthy idle card."""
    m = _diag()
    good = tmp_path / "g.txt"
    good.write_text(
        "    6562  0   vidScreenSize        00300400 -> 001E0280\n"
        "    7003  HB   curline  c0= 312  c1= 311  c2= 313  c3= 312\n"
        "    8003  HB   curline  c0= 44  c1= 51  c2= 43  c3= 42\n"
        "    9003  HB   curline  c0= 180  c1= 181  c2= 179  c3= 180\n"
        "   10003  HB   curline  c0= 260  c1= 261  c2= 259  c3= 260\n")
    g = m.ring_summary(good)
    assert g["stalled"] is False
    assert "chip0 vidScreenSize" in g["changed"]
    bad = tmp_path / "b.txt"
    bad.write_text(
        "    7003  HB   curline  c0= 312  c1= 311  c2= 313  c3= 312\n"
        "    8003  HB   curline  c0= 312  c1= 311  c2= 313  c3= 312\n"
        "    9003  HB   curline  c0= 312  c1= 311  c2= 313  c3= 312\n"
        "   10003  HB   curline  c0= 312  c1= 311  c2= 313  c3= 312\n")
    assert m.ring_summary(bad)["stalled"] is True


def test_blocking_modal_titles_are_recognised():
    """UE1's Critical Error and Serious Sam's CD check both sit forever; each
    cost a stalled cell on .124 before the runner learned to fail fast."""
    d = _diag()
    for t in ("Critical Error", "CD check", "Found New Hardware Wizard",
              "Please insert the game CD", "Windows Script Host"):
        assert any(k in t.lower() for k in d.BLOCKING_MODALS), t
    for t in ("Unreal Tournament (Starting)", "Quake III Arena", "Program Manager"):
        assert not any(k in t.lower() for k in d.BLOCKING_MODALS), t


def test_watson_decode_reads_a_fresh_utf16_log(tmp_path):
    """Dr Watson writes UTF-16LE+BOM when it CREATES the log (every log after
    watson_clear) and ANSI when it appends. Decoding the fresh form as latin-1
    found zero markers in a 67 KB crash record and would have reported 'no
    crash'. The BOM is sniffed; both forms must decode to the same facts."""
    m = _diag()
    body = ("Application exception occurred:\n"
            "        App: C:\\Games\\Quake1\\glquake.exe (pid=1336)\n"
            "        When: 4/2/2003 @ 22:38:10.000\n"
            "        Exception number: c0000005 (access violation)\n"
            "function: 3dfxogl!DrvSetPixelFormat\n"
            "*----> Stack Back Trace <----*\n"
            "ChildEBP RetAddr  Args to Child\n"
            "0012f000 00401000 00000001 00000002 00000003 3dfxogl+0x1234\n"
            "0012f100 00402000 00000001 00000002 00000003 glquake+0x5678\n")
    ansi = tmp_path / "ansi.log"; ansi.write_bytes(body.encode("latin-1"))
    u16 = tmp_path / "u16.log"; u16.write_bytes(b"\xff\xfe" + body.encode("utf-16-le"))
    a, u = m.watson_decode(ansi), m.watson_decode(u16)
    assert a["records"][0]["exception"].startswith("c0000005")
    assert u["records"] == a["records"]
    assert u["fault_function"] == "3dfxogl!DrvSetPixelFormat"
    assert u["frames"][:2] == ["3dfxogl+0x1234", "glquake+0x5678"]


def test_runner_names_a_process_exit_instead_of_waiting_it_out():
    """GLQuake died 5 s after GL init and the runner waited the full max_run
    five times over. The status must say the process is gone, not 'no fps
    line' (which invites another attempt)."""
    import asyncio
    d = _diag()
    class FakeBox:
        def __init__(self, procs): self.procs = procs
        async def text(self, cmd, timeout=30):
            import json; return json.dumps([{"name": n} for n in self.procs])
    assert asyncio.run(d.process_alive(FakeBox(["glquake.exe", "explorer.exe"]), "GLQUAKE.EXE")) is True
    assert asyncio.run(d.process_alive(FakeBox(["explorer.exe"]), "glquake.exe")) is False
    class DeadAgent:
        async def text(self, cmd, timeout=30): raise ConnectionError()
    assert asyncio.run(d.process_alive(DeadAgent(), "glquake.exe")) is None


def test_watson_fetch_keeps_every_record(tmp_path):
    """The Quake III int3 record was overwritten by the next fetch. Evidence
    behind a finding must never be replaced silently: each fetch lands under
    its label, and a different record under the same label gets its own file."""
    import asyncio
    d = _diag()
    class Box:
        def __init__(self, blob): self.blob = blob
        async def download(self, remote): return self.blob if remote.endswith("drwtsn32.log") else None
    asyncio.run(d.watson_fetch(Box(b"first crash"), tmp_path, "q3"))
    asyncio.run(d.watson_fetch(Box(b"second, different crash"), tmp_path, "glq"))
    asyncio.run(d.watson_fetch(Box(b"second, different crash"), tmp_path, "glq"))   # same record again
    asyncio.run(d.watson_fetch(Box(b"third under a reused label"), tmp_path, "glq"))
    names = sorted(p.name for p in tmp_path.iterdir())
    assert "drwtsn32-q3.log" in names and "drwtsn32-glq.log" in names
    assert (tmp_path / "drwtsn32-q3.log").read_bytes() == b"first crash"
    assert (tmp_path / "drwtsn32-glq.log").read_bytes() == b"second, different crash"
    assert any(n.startswith("drwtsn32-glq-") for n in names), names   # the reused label did not clobber
    assert (tmp_path / "drwtsn32.log").read_bytes() == b"third under a reused label"


def test_quake2_label_never_defaults_to_a_named_driver(bench):
    """A failed 3dfxgl.dll size probe left the class default 'opengl-minigl' on
    two rows that ran on the Mesa ICD. An unmeasured identity must SAY so."""
    import asyncio
    class Box:
        def __init__(self, outs): self.outs = list(outs)
        async def exec_(self, cmd, timeout=90): return self.outs.pop(0) if self.outs else ""
        async def upload(self, *a): pass
    # the size probe only matters when the game-local 3dfxgl.dll is the driver
    # (since 2026-09-24 the retail lane loads 3dfxogl from system32 by name)
    t = bench.Quake2(); t.gl_driver = "3dfxgl"
    asyncio.run(t.prepare(Box(["", "", ""]), 640, 480, 16, {}))
    assert t.api == "opengl-3dfxgl-unmeasured"
    t2 = bench.Quake2(); t2.gl_driver = "3dfxgl"
    asyncio.run(t2.prepare(Box(["", "2646009\r\n"]), 640, 480, 16, {}))   # retry succeeds
    assert t2.api == "opengl-icd-gamelocal"
    t3 = bench.Quake2()
    asyncio.run(t3.prepare(Box([]), 640, 480, 16, {}))
    assert t3.api == "opengl-icd"


def test_watson_decode_reports_the_newest_record_consistently(tmp_path):
    """A log holds many records; function and frames must come from the SAME
    record as the exception - the newest - never a Quake III function under a
    GLQuake exception."""
    m = _diag()
    log = tmp_path / "w.log"
    log.write_text(
        "Application exception occurred:\n        App: C:\\Games\\Quake3-TeamArena\\quake3.exe (pid=1)\n"
        "        When: 4/2/2003 @ 21:16:14.437\n        Exception number: 80000003 (hardcoded breakpoint)\n"
        "function: glide3x!grDrawTriangle\n*----> Stack Back Trace <----*\n"
        "01469f98 61f465a1 0e300048 00000000 00000006 glide3x!grDrawTriangle+0x2d\n"
        "Application exception occurred:\n        App: C:\\Games\\Quake1\\GLQUAKE.EXE (pid=2)\n"
        "        When: 4/3/2003 @ 00:02:08.687\n        Exception number: c0000005 (access violation)\n"
        "function: GLQUAKE\n*----> Stack Back Trace <----*\n"
        "0012ede8 00408795 00000000 00000000 00000000 GLQUAKE+0x617c\n")
    d = m.watson_decode(log)
    assert [r["exception"][:8] for r in d["records"]] == ["80000003", "c0000005"]
    assert d["fault_function"] == "GLQUAKE" and d["frames"] == ["GLQUAKE+0x617c"]
    assert d["records"][0]["fault_function"] == "glide3x!grDrawTriangle"


def test_rtcw_amigamerlin_branch_requires_a_positive_mesa_match(bench):
    """'not Wicked3D' would pass a GDI Generic software fallback as the ICD."""
    am = bench.RTCW(api="amigamerlin")
    ok, note = am.verify_driver("GL_VENDOR: Microsoft Corporation\nGL_RENDERER: GDI Generic\n")
    assert ok is False and "GDI Generic" in note
    assert am.verify_driver("GL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.63 Voodoo5 6000 (tm)\n") == (True, "")


def test_ut99_glidedrv_declares_32bit_unsupported(bench):
    """Glide 2.x has no 32-bit framebuffer; a 32-bit request renders 16-bit.
    Ten 'ok' rows at colordepth 32 matched their 16-bit twins to within noise."""
    t = bench.UT99Bench("glide")
    assert t.supports(640, 480, 16) is None
    assert "no 32-bit" in (t.supports(640, 480, 32) or "")
    assert bench.UT99Bench("d3d").supports(800, 600, 32) is None


def test_box_lock_refuses_while_owner_is_alive(tmp_path, monkeypatch):
    import os, json
    d = _diag()
    monkeypatch.setattr(d, "__file__", str(tmp_path / "v56k_diag.py"))
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / ".box-1.2.3.4.lock").write_text(json.dumps({"pid": os.getpid(), "started": "now", "outdir": "x"}))
    import pytest
    with pytest.raises(SystemExit):
        d.refuse_if_owned("1.2.3.4")
    d.refuse_if_owned("1.2.3.4", force=True)
    (tmp_path / "results" / ".box-1.2.3.4.lock").write_text(json.dumps({"pid": 999999999, "started": "now", "outdir": "x"}))
    d.refuse_if_owned("1.2.3.4")          # stale lock: owner gone, not refused


def test_serioussam_bench_launcher_is_the_fleet_mount_template(bench):
    """The first harness launched Bin\\SeriousSam.exe directly and got the CD
    check the staged disc-mount launcher exists to prevent. The bench launcher
    is generated from the same template and spec, with the bench's args."""
    t = bench.SeriousSam("serioussam", "Serious Sam - The First Encounter", r"C:\Games\SeriousSamFirstEncounter")
    bat = t.launch_bat({"FX_GLIDE_SWAPINTERVAL": "0", "SSTH3_SLI_AA_CONFIGURATION": "5"})
    assert "_disc" in bat and "SeriousSamTFE.iso" in bat          # it mounts the staged image
    # with the bench's args - +script, which SE1 has (+exec is "Unknown option";
    # this line pinned +exec until the class first ran on .124, 2026-10-03)
    assert "+script Scripts\\v56kbench.ini" in bat
    assert "set FX_GLIDE_SWAPINTERVAL=0" in bat                     # and the bench's environment
    assert "mount-error.txt" in bat                                 # and reports a mount failure
    assert "(" not in bat.split("GTITLE=")[1].split("\n")[0]        # no parenthesis in a value cmd expands


# --------------------------------------------------------------------------- #
# Counter-Strike 1.6 (added 2026-09-23)
# --------------------------------------------------------------------------- #

def test_cs16_is_a_title_and_plays_its_demo_through_timedemo(bench):
    t = bench.TITLES["cs16"]()
    bat = t.launch_bat(1024, 768, 32, {})
    assert "+timedemo cs16_bench" in bat and "-gl" in bat and "-condebug" in bat
    # the Mesa ICD's SSE-exception probe kills GoldSrc without this
    assert bat.index("set MESA_FORCE_SSE=1") < bat.index("hl.exe")
    assert t.log.endswith(r"CounterStrike16\qconsole.log")    # CS ROOT, not cstrike\


def test_cs16_parse_skips_the_demo_load_priming_line(bench):
    """GoldSrc prints '-1 frames 1.000 seconds -1.000 fps' while a demo loads;
    that must never become a result."""
    t = bench.CS16()
    assert t.parse("-1 frames 1.000 seconds -1.000 fps\n") is None
    r = t.parse("-1 frames 1.000 seconds -1.000 fps\n1234 frames 18.2 seconds 67.8 fps\n")
    assert r == {"frames": 1234, "seconds": 18.2, "avg_fps": 67.8}


def test_cs16_mode_is_read_back_not_trusted(bench):
    """GoldSrc ignores -w/-h; the registry decides. A write that did not stick
    must fail the cell, not measure the wrong resolution."""
    import asyncio, json as _j
    class Box:
        def __init__(self, w): self.w = w
        async def text(self, cmd, timeout=60):
            if cmd.startswith("REGREAD"):
                return _j.dumps({"values": [{"name": "ScreenWidth", "data": self.w},
                                            {"name": "ScreenHeight", "data": 768},
                                            {"name": "ScreenBPP", "data": 32}]})
            return "OK"
    t = bench.CS16()
    asyncio.run(t._set_mode(Box(1024), 1024, 768, 32))           # stuck: fine
    with pytest.raises(bench.RetroProtocolError):
        asyncio.run(t._set_mode(Box(640), 1024, 768, 32))        # "OK" but did not stick


def test_cs16_label_says_which_opengl_it_loads(bench):
    import asyncio
    class Box:
        def __init__(self, out): self.out = out
        async def exec_(self, cmd, timeout=90): return self.out
    t = bench.CS16()
    t._ensure_demo = lambda box: asyncio.sleep(0)
    asyncio.run(t.identify(Box("\r\n")))
    assert t.api == "opengl-icd"
    t2 = bench.CS16()
    t2._ensure_demo = lambda box: asyncio.sleep(0)
    asyncio.run(t2.identify(Box("2757140\r\n")))
    assert t2.api == "opengl-gamelocal-2757140B"


def test_cs16_record_cfg_uses_aliases_and_flushes_before_quit(bench):
    cfg = bench.CS16.record_cfg()
    assert cfg.count("\n") < 80                  # no flat wait chain to overflow the buffer
    assert "record cs16_bench" in cfg
    i_stop, i_quit = cfg.index("stop"), cfg.index("quit")
    assert "w100" in cfg[i_stop:i_quit]           # flush waits between stop and quit


def test_cleanroom_variants_load_our_icd_by_name_and_never_the_retail_one(bench):
    q2 = bench.TITLES["quake2"]("retrogl")
    bat = q2.launch_bat(1024, 768, 16, {})
    assert "+set gl_driver retrogl" in bat and "3dfxgl" not in bat
    q3 = bench.TITLES["quake3"]("retrogl")
    assert "+set r_glDriver retrogl" in q3.setargs(1024, 768, 16)
    cfg = q3.fleetres_cfg(1024, 768, 16)
    assert 'r_glDriver "retrogl"' in cfg and "3dfxogl" not in cfg
    # the retail lane is untouched
    assert "+set gl_driver 3dfxogl" in bench.TITLES["quake2"]().launch_bat(1024, 768, 16, {})


def test_cleanroom_version_is_read_from_the_binary(bench):
    assert bench.cleanroom_version(b"x [voodoo-cleanroom 0.1.61] y") == "0.1.61"
    assert bench.cleanroom_version(b"no stamp") == "unknown"
    assert bench.CLEANROOM_ICD.name == "opengl32_retail.dll"


def test_quake2_writes_the_mode_into_fleetres_because_autoexec_runs_it_last(bench):
    """2026-09-24: every Quake II row had run at 640x480x16 - the staged
    autoexec.cfg execs fleetres.cfg last, which reset gl_mode and gl_driver
    and restarted the renderer before the timedemo."""
    q2 = bench.TITLES["quake2"]()
    cfg = q2.fleetres_cfg(1600, 1200, 32)
    assert 'set gl_mode "9"' in cfg and 'set gl_bitdepth "32"' in cfg
    assert 'set gl_driver "3dfxogl"' in cfg
    assert "+set gl_bitdepth 32" in q2.launch_bat(1600, 1200, 32, {})   # not 0 = desktop
    assert 'set gl_driver "retrogl"' in bench.TITLES["quake2"]("retrogl").fleetres_cfg(640, 480, 16)


def test_quake2_refuses_a_row_that_ran_at_another_mode(bench):
    q2 = bench.TITLES["quake2"]()
    old_buggy = ("...setting mode 9: 1600 1200 FS\n...using gl_bitdepth of 16\n"
                 "...setting mode 3: 640 480 FS\n...using gl_bitdepth of 16\n")
    assert "640x480" in q2.verify_mode(old_buggy, 1600, 1200, 16)
    good = "...setting mode 9: 1600 1200 FS\n...using gl_bitdepth of 32\n"
    assert q2.verify_mode(good, 1600, 1200, 32) is None
    assert "16-bit" in q2.verify_mode(good.replace("32", "16"), 1600, 1200, 32)


def test_quake3_mode_check_and_cleanroom_renderer_check(bench):
    q3 = bench.TITLES["quake3"]()
    assert q3.verify_mode("MODE: -1, 1024 x 768 fullscreen hz:60", 1024, 768, 32) is None
    assert q3.verify_mode("MODE: -1, 640 x 480 fullscreen", 1024, 768, 32)
    c = bench.TITLES["quake2"]("retrogl")
    assert c.verify_driver("GL_RENDERER: Mesa Glide v0.62 Voodoo5 [voodoo-cleanroom 0.1.61]")[0]
    assert not c.verify_driver("GL_RENDERER: Mesa Glide v0.63 Voodoo5 6000 (tm)")[0]


def test_rtcw_cleanroom_names_our_icd(bench):
    t = bench.TITLES["rtcw"]("retrogl")
    assert t.gldriver == "retrogl" and t.tid == "rtcw:retrogl"
    assert "+set r_glDriver retrogl" in t.launch_bat(640, 480, 16, {})
    assert not t.verify_driver("GL_VENDOR: METABYTE/WICKED3D\nGL_RENDERER: x\n")[0]


def test_allours_stages_our_glide_and_other_lanes_remove_it(bench):
    import asyncio
    calls = []
    class Box:
        async def exec_(self, cmd, timeout=90): calls.append(cmd); return ""
        async def upload(self, *a): calls.append(("upload", a[0]))
        async def download(self, p): return None
    # a retail / retrogl lane must delete a game-local glide3x.dll first
    for t in (bench.TITLES["quake2"](), bench.TITLES["quake3"]("retrogl")):
        calls.clear()
        asyncio.run(t.prepare(Box(), 640, 480, 16, {}) if t.tid.startswith("quake2")
                    else bench._stage_local_glide(Box(), t.root, False))
        assert any("glide3x.dll" in str(c) and "del /f /q" in str(c) for c in calls), t.tid
    a = bench.TITLES["quake2"]("allours")
    assert a.tid == "quake2:allours" and a.local_glide and a.gl_driver == "retrogl"
    assert bench.TITLES["quake3"]("allours").tid == "quake3:allours"


def test_rows_carry_the_cpu_clock(bench):
    """.124 came back from a power cycle at 1503 MHz instead of 2004 and every
    CPU-bound cell read ~20% low with nothing in the row saying why."""
    assert "cpu_mhz" in bench.CSV_COLS


def test_game_is_closed_gracefully_before_any_force_kill(bench):
    import asyncio
    calls = []
    class Box:
        def __init__(self): self.n = 0
        async def exec_(self, cmd, timeout=90):
            calls.append(cmd)
            if cmd.startswith("cmd /c tasklist"):
                self.n += 1
                return "" if self.n >= 2 else "quake2.exe  123 Console"
            return ""
    assert asyncio.run(bench.graceful_kill(Box(), "quake2.exe", wait_s=10)) is True
    assert "/f" not in calls[0] and not any("taskkill /f" in c for c in calls)
    import inspect
    src = inspect.getsource(bench)
    assert src.count("taskkill /f /im \"{title.proc}\"") == 0


def test_allours_rows_name_the_glide_build_variant(bench):
    vb = bench
    """The asm triangle-setup build of our h5 Glide (glide3x_h5_x86.dll) and
    the C build (glide3x_h5.dll) must land in different api labels."""
    from pathlib import Path
    assert vb.glide_variant(Path("out/glide3x_h5.dll")) == ""
    assert vb.glide_variant(Path("out/glide3x_h5_x86.dll")) == "x86"
    assert vb.allours_api("0.1.66", Path("out/glide3x_h5.dll")) == "opengl-allours-0.1.66"
    assert vb.allours_api("0.1.66", Path("out/glide3x_h5_x86.dll")) == "opengl-allours-0.1.66-x86"


def test_hang_stacks_are_symbolized_against_our_own_modules():
    vd = _diag()
    raw = ("ChildEBP RetAddr  Args to Child\n"
           "0012f8a0 6fcb09c5 00000000 00000001 0012f8f0 glide3x+0x309a0\n"
           "0012f8f0 7c80a0b7 00000000 00000000 00000000 kernel32!Sleep+0xf\n"
           "start    end        module name\n"
           "6fc80000 6fd7c000   glide3x    (export symbols)  glide3x.dll\n"
           "7c800000 7c8f4000   kernel32   (export symbols)  kernel32.dll\n")
    tables = {"glide3x": [(0x25f0, "_grGlideInit@0"), (0x309a0, "_hwcIdleHardwareWithTimeout")]}
    sym = vd.symbolize_ntsd(raw, {}, tables=tables)
    line = [l for l in sym.splitlines() if l.startswith("0012f8a0")][0]
    assert "glide3x!_hwcIdleHardwareWithTimeout+0x25" in line     # the return address
    assert "kernel32!" not in line.split("[", 1)[1]
    k = [l for l in sym.splitlines() if l.startswith("0012f8f0")][0]
    assert "[" not in k                                         # nothing we have symbols for


def test_hang_bat_logs_through_the_env_var_and_attaches_noninvasively():
    vd = _diag()
    bat = vd.hang_bat(r"C:\x\h.txt", r"C:\x\h.cmd").decode()
    assert "set _NT_DEBUG_LOG_FILE_OPEN=C:\\x\\h.txt" in bat
    assert "ntsd -pv -p %1" in bat and '$<C:\\x\\h.cmd' in bat
    assert "-logo" not in bat and "-cf" not in bat        # XP ntsd rejects both
    assert vd.NTSD_CMDS.rstrip().endswith("q")            # noninvasive q resumes the target


def test_allours_launches_always_carry_the_glide_maplog(bench):
    """The stale-slot fault leaves no trace unless our Glide's opt-in log is on;
    the all-ours lanes set it on every launch, and an explicit --env still wins."""
    for cls in (bench.Quake2AllOurs, bench.Quake3AllOurs):
        t = cls()
        bat = t.launch_bat(640, 480, 16, {})
        assert f"set RETRO_GLIDE_MAPLOG={bench.ALLOURS_MAPLOG}" in bat
        bat2 = t.launch_bat(640, 480, 16, {"RETRO_GLIDE_MAPLOG": r"C:\x.txt"})
        assert "set RETRO_GLIDE_MAPLOG=C:\\x.txt" in bat2 and bench.ALLOURS_MAPLOG not in bat2
    # the ICD-over-AmigaMerlin lanes do not load our Glide and must not claim to
    assert "RETRO_GLIDE_MAPLOG" not in bench.Quake2Cleanroom().launch_bat(640, 480, 16, {})


def test_quake2_sets_nextserver_after_demomap_so_quit_survives(bench):
    """Retail Quake II's SV_Map clears nextserver for a plain map name; set
    before demomap, the quit never ran and every cell ended in a force-kill."""
    cfg = bench.Quake2().bench_cfg().splitlines()
    dm = next(i for i, l in enumerate(cfg) if l.startswith("demomap "))
    ns = [i for i, l in enumerate(cfg) if l.startswith("set nextserver")]
    assert ns and all(i > dm for i in ns)
    assert 'quit' in cfg[ns[-1]] and 'killserver' in cfg[ns[-1]]


def test_rtcw_allours_lane_and_other_rtcw_lanes_drop_a_stray_glide(bench):
    t = bench.TITLES["rtcw"]("allours")
    assert t.tid == "rtcw:allours" and t.local_glide
    assert "RETRO_GLIDE_MAPLOG" in t.launch_bat(640, 480, 16, {})
    import inspect
    src = inspect.getsource(bench.RTCW.prepare)
    assert '_stage_local_glide(box, self.root, getattr(self, "local_glide", False))' in src
    assert not getattr(bench.TITLES["rtcw"]("retrogl"), "local_glide", False)
    assert not getattr(bench.TITLES["rtcw"](), "local_glide", False)


def test_frame_compare_screenshots_the_last_frame_after_demomap_and_quits():
    """icd_frame_compare.py: the screenshot rides nextserver, set AFTER
    demomap (SV_Map clears it), and ends in quit. No wait chain: that starved
    the demo's precache commands ("CM_InlineModel: bad number")."""
    import importlib.util
    p = REPO / "scripts" / "benchmarks" / "icd_frame_compare.py"
    spec = importlib.util.spec_from_file_location("icd_frame_compare", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    t = m.Quake2Frame()
    cfg = t.bench_cfg().splitlines()
    dm = next(i for i, l in enumerate(cfg) if l.startswith("demomap "))
    ns = next(i for i, l in enumerate(cfg) if l.startswith("set nextserver"))
    assert ns > dm and "screenshot" in cfg[ns] and cfg[ns].rstrip('"').endswith("quit")
    assert not any("wait" in l for l in cfg)
    assert t.local_glide     # the all-ours lane: our ICD over our Glide


def test_rtcw_lets_r_gldriver_stand_unless_it_is_the_wicked3d_lane(bench):
    """RtCW 1.4 forces gl/openglv5.dll on a 3dfx card while r_glIgnoreWicked3D
    is 0 (WolfMP.exe 0x477ff6), so every non-Wicked3D lane must set it to 1 -
    before this, AmigaMerlin-ICD and our-ICD RtCW cells ran on Wicked3D."""
    for api, want in (("amigamerlin", "1"), ("retrogl", "1"), ("openglv5", "0")):
        t = bench.TITLES["rtcw"](api)
        bat = t.launch_bat(640, 480, 16, {})
        assert f"+set r_glIgnoreWicked3D {want} " in bat, api
        assert bat.index("r_glIgnoreWicked3D") < bat.index("+set r_glDriver"), api
    assert "+set r_glIgnoreWicked3D 1 " in bench.TITLES["rtcw"]("allours").launch_bat(640, 480, 16, {})


def test_rtcw_cleanroom_rows_must_name_the_staged_build_and_am_rejects_ours(bench):
    """RtCW reaches our ICD only as the system ICD, so a stale system32 copy
    would render a row under the wrong version; and our Mesa must never pass
    as AmigaMerlin's."""
    t = bench.TITLES["rtcw"]("allours")
    t._ver = "0.1.74"
    ok, _ = t.verify_driver("GL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm) [voodoo-cleanroom 0.1.74]\n")
    assert ok
    ok, note = t.verify_driver("GL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm) [voodoo-cleanroom 0.1.66]\n")
    assert not ok and "0.1.74" in note
    am = bench.RTCW(api="amigamerlin")
    ours = "GL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm) [voodoo-cleanroom 0.1.66]\n"
    ok, note = am.verify_driver(ours)
    assert not ok and "voodoo-cleanroom" in note


def test_quake2_rows_say_whether_the_world_ran_single_or_two_pass(bench):
    q = bench.Quake2()
    assert q.attribution("...using GL_SGIS_multitexture\n")["notes"].startswith("world single-pass")
    assert q.attribution("...GL_SGIS_multitexture not found\n")["notes"].startswith("world two-pass")
    assert "notes" not in q.attribution("GL_RENDERER: x\n")


# --------------------------------------------------------------------------- #
# provenance: a row names the ICD/Glide the TITLE loads, not system32's
# --------------------------------------------------------------------------- #

def test_each_lane_names_the_driver_files_it_actually_loads(bench):
    """Found 2026-09-25: every all-ours 0.1.75 row carried AmigaMerlin's
    3dfxOGL.dll md5 while its GL_RENDERER said [voodoo-cleanroom 0.1.75]."""
    sys32_icd = bench.VERSION_FILES["icd"]
    sys32_glide = bench.VERSION_FILES["glide3x"]
    stock = bench.Quake2()
    assert bench.title_driver_paths(stock) == (sys32_icd, sys32_glide)

    q2c = bench.Quake2Cleanroom()
    icd, glide = bench.title_driver_paths(q2c)
    assert icd == rf"{q2c.root}\retrogl.dll" and glide == sys32_glide

    q2a = bench.Quake2AllOurs()
    icd, glide = bench.title_driver_paths(q2a)
    assert icd == rf"{q2a.root}\retrogl.dll"
    assert glide == rf"{q2a.root}\glide3x.dll"

    rtcw = bench.RTCWAllOurs()
    icd, glide = bench.title_driver_paths(rtcw)
    assert icd == bench.SYSTEM_ICD_DLL != sys32_icd       # via the registration
    assert glide == rf"{rtcw.root}\glide3x.dll"


def test_our_icd_is_recognised_by_its_tag_in_gl_version_or_gl_renderer(bench):
    """0.1.83 moved the build tag from GL_RENDERER to GL_VERSION (id Tech 3 and
    Torque reset their graphics whenever the renderer string changed). Rows
    from both generations must still be attributed to our ICD."""
    new = ("GL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm)\n"
           "GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.83]\n")
    old = "GL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm) [voodoo-cleanroom 0.1.82]\nGL_VERSION: 1.2 Mesa 6.2.2\n"
    amiga = "GL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.63 Voodoo5 6000 (tm)\nGL_VERSION: 1.2 Mesa 3.4.2\n"
    assert bench.cleanroom_tag_in_log(new) == "0.1.83"
    assert bench.cleanroom_tag_in_log(old) == "0.1.82"
    assert bench.cleanroom_tag_in_log(amiga) is None
    # the LAST init wins: a log that switched drivers names the one that drew
    assert bench.cleanroom_tag_in_log(amiga + new) == "0.1.83"
    q2c = bench.Quake2Cleanroom()
    assert q2c.verify_driver(new)[0] and q2c.verify_driver(old)[0]
    ok, note = q2c.verify_driver(amiga)
    assert not ok and "not our ICD" in note
    # RtCW's clean-room lane wants the EXACT staged build (measured on .124
    # 2026-10-03: a 0.1.83 row was flagged because the check read GL_RENDERER only)
    rt = bench.RTCWCleanroom()
    rt._ver = "0.1.83"
    assert rt.verify_driver(new) == (True, "")
    ok, note = rt.verify_driver(old)
    assert not ok and "0.1.82" in note and "0.1.83" in note
    assert not rt.verify_driver(amiga)[0]


def test_the_cleanroom_lanes_stage_this_checkouts_own_build(bench, tmp_path):
    """2026-10-03: run from a worktree that had just built 0.1.83, the bench
    staged the MAIN tree's 0.1.76 over .124's system32\\retroicd.dll, because
    the main tree's out/ was checked first."""
    wt = tmp_path / "repo" / ".claude" / "worktrees" / "wt"
    script = wt / "scripts" / "benchmarks" / "v56k_bench.py"
    main_icd = tmp_path / "repo" / "voodoo-cleanroom" / "out" / "opengl32_retail.dll"
    own_icd = wt / "voodoo-cleanroom" / "out" / "opengl32_retail.dll"
    for f in (main_icd, own_icd, script):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    assert bench._cleanroom_icd(env={}, here=script) == own_icd
    own_icd.unlink()                       # a fresh worktree: no gitignored out/
    assert bench._cleanroom_icd(env={}, here=script) == main_icd
    assert bench._cleanroom_icd(env={"V56K_CLEANROOM_ICD": "/x.dll"}, here=script) == Path("/x.dll")


class _RegBox:
    """REGREAD answers from a dict; exec_/download describe one 3-byte file."""
    def __init__(self, reg):
        self.reg = reg
        self.downloads = []

    async def text(self, cmd, timeout=60):
        if cmd not in self.reg:
            raise RuntimeError("Key not found")
        return self.reg[cmd]

    async def exec_(self, cmd, timeout=90):
        return "3"

    async def download(self, path):
        self.downloads.append(path)
        return b"icd"


_OGL = "REGREAD HKLM " + r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers"


def _one_icd(dll="retroicd.dll"):
    return {_OGL: '{"values":[],"subkeys":["3dfx"]}',
            _OGL + r"\3dfx": '{"values":[{"name":"DLL","type":"REG_SZ","data":"%s"},'
                              '{"name":"Flags","type":"REG_DWORD","data":1}],"subkeys":[]}' % dll}


def test_the_stock_lane_names_the_registered_icd_not_3dfxogl(bench):
    """Found 2026-10-02 on .124: OpenGLDrivers\\3dfx\\DLL = retroicd.dll (ours)
    while every stock-lane row was stamped with AmigaMerlin's 3dfxOGL.dll."""
    import asyncio
    box = _RegBox(_one_icd())
    path, how = asyncio.run(bench.registered_icd(box))
    assert path == r"C:\WINDOWS\system32\retroicd.dll"
    assert "OpenGLDrivers\\3dfx\\DLL = retroicd.dll" in how
    eff = asyncio.run(bench.collect_effective_drivers(box, bench.Quake2()))
    assert eff["icd"]["path"] == r"C:\WINDOWS\system32\retroicd.dll" != bench.VERSION_FILES["icd"]
    assert eff["icd_source"].startswith("registered:")


@pytest.mark.parametrize("reg,why", [
    ({_OGL: '{"values":[],"subkeys":["3dfx","nvidia"]}'}, "2 OpenGLDrivers keys"),
    ({_OGL: '{"values":[],"subkeys":[]}'}, "0 OpenGLDrivers keys"),
    ({_OGL: '{"values":[],"subkeys":["3dfx"]}',
      _OGL + r"\3dfx": '{"values":[{"name":"Flags","type":"REG_DWORD","data":1}]}'}, "no DLL value"),
    ({}, "unreadable")])
def test_an_unresolvable_registration_is_reported_never_guessed(bench, reg, why):
    import asyncio
    box = _RegBox(reg)
    path, how = asyncio.run(bench.registered_icd(box))
    assert path is None and why in how
    eff = asyncio.run(bench.collect_effective_drivers(box, bench.Quake2()))
    assert eff["icd_source"].startswith("UNKNOWN") and "not a reading" in eff["icd_source"]


def test_a_titles_own_icd_wins_over_the_registration(bench):
    import asyncio
    q2c = bench.Quake2Cleanroom()
    eff = asyncio.run(bench.collect_effective_drivers(_RegBox(_one_icd()), q2c))
    assert eff["icd"]["path"] == rf"{q2c.root}\retrogl.dll"
    assert eff["icd_source"] == "the title's own ICD"


def test_provenance_hashes_our_kernel_driver_pair_too(bench):
    """Both kernel pairs can be installed while only one is bound; the vcr-kmd
    rows of 2026-09-26 recorded the vendor's idle 3dfxvs.dll md5 as "display"."""
    assert bench.VERSION_FILES["vcr_display"].lower().endswith(r"system32\vcrdd.dll")
    assert bench.VERSION_FILES["vcr_miniport"].lower().endswith(r"drivers\vcrmp.sys")
    src = Path(bench.__file__).read_text()
    assert '"vcr-kmd" in str((versions.get("display_class")' in src


def test_run_files_have_windows_safe_names(bench):
    """A title id carries its variant after a colon; ':' in a committed file
    name breaks every Windows checkout of the repo (2026-10-01: 12 evidence
    logs named quake3:allours_* / quake2:allours_*)."""
    stem = bench.run_stem("quake3:allours", "1024x768", 32, 5)
    assert stem == "quake3-allours_1024x768_32_cfg5"
    assert not any(c in stem for c in '<>:"|?*')
    import inspect
    src = inspect.getsource(bench)
    assert "{title.tid}_{res}_{depth}_cfg{cfg}" not in src     # every run file goes through run_stem


def test_ut99_waits_out_the_demo_instead_of_reading_its_locked_log(bench):
    """UE1 holds its -log file open exclusively until it exits (DOWNLOAD:
    'Cannot open file: error 32'), so a live poll for the summary never sees
    it; the wait is sized from the demo's measured cost instead - 2937 frames
    took 68 s at 4x AA and 117 s at 8x AA, and a fixed 105 s cut the 8x demo
    short twice (2026-09-30). F10 was ignored twice after a demo; the console's
    exit worked."""
    import inspect
    t = bench.UT99Bench("glide")
    assert t.demo_wait_s(1024, 768, 5) == 105
    assert t.demo_wait_s(1024, 768, 7) >= 68 * 1.5
    assert t.demo_wait_s(1024, 768, 8) >= 117 * 1.5
    assert t.demo_wait_s(1600, 1200, 5) > t.demo_wait_s(1024, 768, 5)
    assert t.demo_wait_s(1600, 1200, 8) <= 600
    src = inspect.getsource(bench.UT99Bench.start)
    assert "download" not in src
    assert "TEXT:exit" in src and "process_alive" in src


def test_a_run_takes_its_staged_game_local_glide_away_again(bench):
    """A game-local glide3x.dll beats system32 at load time; the all-ours lanes
    stage one, and left behind it silently replaced .124's Glide in normal
    play (Quake II, Quake III - 2026-10-01). Staging records it, the end of
    the run deletes it, and a non-allours lane forgets it."""
    import asyncio, inspect
    class FakeBox:
        def __init__(self): self.cmds = []
        async def exec_(self, cmd): self.cmds.append(cmd); return ""
    bench.STAGED_LOCAL_GLIDE.clear()
    bench.STAGED_LOCAL_GLIDE.add(r"C:\Games\Quake2Complete\glide3x.dll")
    box = FakeBox()
    gone = asyncio.run(bench.unstage_local_glide(box))
    assert gone == [r"C:\Games\Quake2Complete\glide3x.dll"]
    assert any("del /f /q" in c and "Quake2Complete" in c for c in box.cmds)
    assert not bench.STAGED_LOCAL_GLIDE
    assert "unstage_local_glide(box)" in inspect.getsource(bench.amain)
    assert "STAGED_LOCAL_GLIDE.add(dest)" in inspect.getsource(bench._stage_local_glide)


# --------------------------------------------------------------------------- #
# Serious Sam (Serious Engine 1) - the class never ran on the box until
# 2026-10-03, and four of its lines were things the engine does not have.
# --------------------------------------------------------------------------- #

_SE1_REPORT = ("Started playing demo: Demos\\auto-demo0001.dem\n"
               "    Originally recorded: 6004 frames in 166.1 seconds =>  36.2 FPS average.\n"
               "Without excessive peaks: 5991 frames in 164.2 seconds =>  36.5 FPS average.\n")


def test_serioussam_bench_uses_only_what_the_engine_declares(bench):
    t = bench.TITLES["serioussam2"]("opengl-quality")
    cfg = t.bench_cfg(1280, 960, 32)
    # SE1's shell names (Croteam source + the staged v1.05 log on .124)
    for line in ("sam_bFullScreen=1;", "gap_iSwapInterval=0;", "sam_iVideoSetup=2;",
                 "sam_iDisplayDepth=2;", 'sam_strIntroLevel="";', "dem_bProfile=1;"):
        assert line in cfg, line
    # what the first harness wrote and the engine does not have
    for wrong in ("sam_bFullScreenActive", "sam_bWaitForVSync", "StartDemoPlay("):
        assert wrong not in cfg, wrong
    bat = t.launch_bat({"FX_GLIDE_SWAPINTERVAL": "0"})
    assert 'set "GAMEARGS=+script Scripts\\v56kbench.ini"' in bat
    assert "+exec" not in bat          # SE1: "Unknown option: '+exec'"
    # no preset given: the box's own is measured, not overwritten
    assert "sam_iVideoSetup" not in bench.TITLES["serioussam2"]("opengl").bench_cfg(1280, 960, 32)
    with pytest.raises(SystemExit):
        bench.TITLES["serioussam2"]("opengl-ultra")


def test_serioussam_reads_the_profiler_line_not_any_fps(bench):
    t = bench.TITLES["serioussam2"]("opengl-normal")
    assert t.parse(_SE1_REPORT)["avg_fps"] == 36.2
    assert t.parse("Mode: 120 fps cap\n") is None
    # the engine prints nothing while a demo plays: that is a live renderer
    import re
    assert re.search(t.up_re, _SE1_REPORT)


def test_serioussam_names_the_gl_renderer_not_the_cpu(bench):
    t = bench.TITLES["serioussam2"]("opengl")
    raw = ("  Vendor: AuthenticAMD\n"
           "  Starting display mode: 1280x960x32 (fullscreen)\n"
           "Detected: Brian Paul - Mesa Glide v0.62 Voodoo5 6000 (tm) - 1.2 Mesa 6.2.2 "
           "[voodoo-cleanroom 0.1.83]\n")
    a = t.attribution(raw)
    assert a["gl_renderer"] == "Mesa Glide v0.62 Voodoo5 6000 (tm)"
    assert t.verify_mode(raw, 1280, 960, 32) is None
    assert "1024" in t.verify_mode(raw, 1024, 768, 32)
    assert "recovery" in t.verify_mode("Requested display mode could not be set!\n", 1280, 960, 32)


class _PersistBox:
    """DOWNLOAD/UPLOAD of one file, optionally losing the upload."""
    def __init__(self, content, lose_upload=False):
        self.files = {} if content is None else {"P": content}
        self.lose = lose_upload
        self.cmds = []

    def _key(self, path):
        return "P" if path.endswith("PersistentSymbols.ini") else path

    async def download(self, path):
        return self.files.get(self._key(path))

    async def upload(self, path, data):
        if isinstance(data, str):
            data = data.encode("latin-1")
        if not (self.lose and self._key(path) == "P"):
            self.files[self._key(path)] = data

    async def exec_(self, cmd, timeout=90):
        self.cmds.append(cmd)
        return "ok"

    async def text(self, cmd, timeout=60):
        self.cmds.append(cmd)
        if cmd.startswith("DELETE ") and cmd.endswith("PersistentSymbols.ini"):
            self.files.pop("P", None)
        return "OK"


def test_serioussam_puts_the_players_settings_back(bench):
    """Every variable the run sets is persistent: without the restore the
    player's game would keep the bench's mode, preset and empty intro."""
    import asyncio
    t = bench.TITLES["serioussam2"]("opengl-quality")
    box = _PersistBox(b"sam_iVideoSetup=(INDEX)1;\r\n")
    asyncio.run(t.prepare(box, 1280, 960, 32, {}))
    box.files["P"] = b"sam_iVideoSetup=(INDEX)2;\r\n"        # what the game saved at exit
    what = asyncio.run(t.cleanup(box))
    assert box.files["P"] == b"sam_iVideoSetup=(INDEX)1;\r\n" and "restored" in what
    # an upload that does not land is said, never assumed
    t2 = bench.TITLES["serioussam2"]("opengl-quality")
    lossy = _PersistBox(b"x", lose_upload=True)
    asyncio.run(t2.prepare(lossy, 1280, 960, 32, {}))
    lossy.files["P"] = b"y"
    with pytest.raises(RuntimeError):
        asyncio.run(t2.cleanup(lossy))
    # a file that was not there before is removed again
    t3 = bench.TITLES["serioussam2"]("opengl")
    fresh = _PersistBox(None)
    asyncio.run(t3.prepare(fresh, 1280, 960, 32, {}))
    fresh.files["P"] = b"written by the run"
    assert "removed" in asyncio.run(t3.cleanup(fresh)) and "P" not in fresh.files


def test_the_runner_calls_a_titles_cleanup_after_the_kill(bench):
    import inspect
    src = inspect.getsource(bench.run_one)
    kill = src.index("await graceful_kill(box, title.proc)\n    except (asyncio.TimeoutError, TimeoutError):")
    clean = src.index('cleanup = getattr(title, "cleanup", None)')
    assert kill < clean
    assert "CLEANUP FAILED" in src
