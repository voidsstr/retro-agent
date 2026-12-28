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
import re
import shutil
import struct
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
    """989,027 bytes is the clean-room glide3x_h5 from before the H1-H7 fixes,
    which hard-freezes this 4-chip board (FINDINGS 2026-09-04). It stays keyed
    on SIZE: a refusal is the safe side, and a rebuild of the same source keeps
    its size but not its md5 (two such builds are on record). nGlide, which is
    moved aside, is keyed on md5 and covers both its glide2x and glide3x."""
    assert 989027 in bench.DANGEROUS_GLIDE
    assert set(bench.WRAPPER_GLIDE_SIZES) == {1310720, 1331200}
    assert all(len(k) == 32 for k in bench.WRAPPER_GLIDE)
    assert not set(bench.DANGEROUS_GLIDE) & set(bench.WRAPPER_GLIDE_SIZES)


def test_the_bench_knows_the_same_nglide_the_library_stages(bench):
    """The md5s the bench moves aside are the ones stage-fleetres.py stages as
    .nglide - read from that file, so the two cannot drift apart unnoticed."""
    src = (REPO / "scripts" / "fleet" / "stage-fleetres.py").read_text()
    block = src[src.index("NGLIDE_MD5 = {"):]
    block = block[:block.index("}") + 1]
    staged = dict(re.findall(r'"(glide[23]x\.dll)":\s*"([0-9a-f]{32})"', block))
    assert set(staged) == {"glide2x.dll", "glide3x.dll"}
    for name, md5 in staged.items():
        assert md5 in bench.WRAPPER_GLIDE, name
        assert bench.WRAPPER_GLIDE[md5][1] == name


class _GlideBox:
    """A box with one Glide DLL beside a title: what preflight_title_dlls reads and sends."""

    def __init__(self, path, data):
        self.path, self.data, self.sent, self.downloads, self.moved = path, data, [], [], False

    async def exec_(self, cmd, timeout=60):
        self.sent.append(cmd)
        if cmd.startswith("cmd /c dir /s /b"):
            return self.path + "\r\n"
        if "%~zI" in cmd:
            return f"{len(self.data)}\r\n"
        if cmd.startswith("cmd /c move /Y"):
            self.moved = True
            return "        1 file(s) moved.\r\n"
        if "echo STILL_THERE" in cmd:
            return "" if self.moved else "STILL_THERE\r\n"
        raise AssertionError(f"unexpected EXEC {cmd!r}")

    async def download(self, remote):
        self.downloads.append(remote)
        return self.data if remote == self.path else None


def _preflight(bench, data, allow_open_glide=False, path=r"C:\Games\T\glide3x.dll"):
    import asyncio
    import types
    box = _GlideBox(path, data)
    title = types.SimpleNamespace(root=r"C:\Games\T", name="T")
    ok, why = asyncio.run(bench.preflight_title_dlls(box, title, allow_open_glide))
    return ok, why, box


def test_a_dll_of_nglides_size_but_not_nglide_is_left_alone_and_the_title_refused(bench):
    """The fix: until 2026-12-24 any glide DLL of 1,310,720 B was renamed .v56kbak on
    the box, whatever it was, and the run then measured system32's Glide. Now a
    same-size file with another md5 is not moved, and the title is refused."""
    data = b"\x00" * 1310720                      # nGlide's size, not nGlide's bytes
    ok, why, box = _preflight(bench, data)
    assert not ok
    assert "left in place" in why
    assert not any(c.startswith("cmd /c move") for c in box.sent), "the old code moved this file"
    assert box.downloads == [r"C:\Games\T\glide3x.dll"]


def test_real_nglide_is_moved_aside_and_its_glide3x_is_recognised(bench, monkeypatch):
    """A file whose md5 IS nGlide's is moved aside, as before - and nGlide's
    1,331,200-byte glide3x.dll, which the old size table did not know, is too."""
    import hashlib
    for size, name in ((1310720, "glide2x.dll"), (1331200, "glide3x.dll")):
        data = bytes([7]) * size
        md5 = hashlib.md5(data).hexdigest()
        monkeypatch.setitem(bench.WRAPPER_GLIDE, md5,
                            ("nglide-wrapper", name, size, "test: stands in for nGlide 2.61"))
        monkeypatch.setattr(bench, "WRAPPER_GLIDE_SIZES", {v[2] for v in bench.WRAPPER_GLIDE.values()})
        ok, why, box = _preflight(bench, data, path=rf"C:\Games\T\{name}")
        assert ok, why
        assert "moved aside" in why
        assert any(c.startswith("cmd /c move /Y") and name in c for c in box.sent)


def test_the_open_glide_is_refused_by_size_and_the_refusal_names_its_md5(bench):
    """Any 989,027-byte glide3x is refused (a rebuild of the broken source keeps the
    size), and the refusal says which build it is so a person can tell."""
    import hashlib
    data = b"\x01" * 989027
    ok, why, box = _preflight(bench, data)
    assert not ok
    assert hashlib.md5(data).hexdigest() in why
    assert "a build of that size not on record" in why
    assert not any(c.startswith("cmd /c move") for c in box.sent)


def test_allow_open_glide_now_does_what_its_help_says(bench):
    """--allow-open-glide was accepted and ignored until 2026-12-24 (the refusal never
    looked at it). With it, the title runs and the notes say with what."""
    data = b"\x01" * 989027
    ok, why, _ = _preflight(bench, data, allow_open_glide=True)
    assert ok
    assert "--allow-open-glide: ran with the open-glide3x-h5" in why
    ok2, _, _ = _preflight(bench, data, allow_open_glide=False)
    assert not ok2


def test_an_ordinary_glide_is_neither_read_nor_touched(bench):
    """Our own builds are not those sizes: the preflight sizes them and moves on,
    with no DOWNLOAD and no move."""
    ok, why, box = _preflight(bench, b"\x02" * 1005435)
    assert ok and why == ""
    assert box.downloads == []
    assert not any(c.startswith("cmd /c move") for c in box.sent)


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


def _wd_src(watchdog):
    """agentwd.c with its comments removed: what the program DOES, not what its
    comments explain (they name tasklist, ping and taskkill on purpose)."""
    import re as _re
    src = watchdog.SOURCE.read_text()
    src = _re.sub(r"/\*.*?\*/", "", src, flags=_re.S)
    return _re.sub(r"//[^\n]*", "", src)


def _calls_only(src):
    """`src` with string literals blanked, so a log message that NAMES an API
    ("TerminateProcess(pid %lu) failed") is not counted as a call to it."""
    import re as _re
    return _re.sub(r'"(?:\\.|[^"\\])*"', '""', src)


def _c_function(src, name):
    """The body of a top-level C function in `src` (brace-matched)."""
    import re as _re
    m = _re.search(r"\n[^\n;]*\b" + name + r"\s*\([^;{]*\)\s*\{", src)
    assert m, name
    i, depth = m.end() - 1, 0
    for j in range(i, len(src)):
        depth += {"{": 1, "}": -1}.get(src[j], 0)
        if depth == 0:
            return src[i:j + 1]
    raise AssertionError(f"unbalanced {name}")


def test_the_watchdog_never_puts_a_password_in_argv(watchdog):
    """The reason this is a Run-key program and not `schtasks /ru <user> /rp
    <password>`. The console password is a documented fleet convention rather
    than a secret, but argv lands in transcripts regardless."""
    # Only what actually reaches the box - the module docstring EXPLAINS why
    # /rp is avoided, and scanning it fails the test for saying so.
    shipped = watchdog.RUN_DATA + watchdog.WD_EXE + watchdog.RUN_KEY + watchdog.RUN_VAL + _wd_src(watchdog)
    assert "/rp" not in shipped
    assert "password" not in shipped.lower()
    assert "schtasks" not in shipped.lower()


# --- 2026-12-05: a native program, because the batch loop made games stutter -
# The batch loop started six processes every 90 s (ping, tasklist - which wakes
# WMI - find, netstat, find, findstr). On .124 a CPU-bound spinner lost 15-23 ms
# slices for 2-5 s at every tick: 47 gaps (max 22.8 ms) in 200 s with the loop,
# 1 gap of 4.8 ms without it (voodoo-cleanroom/vcr-kmd/evidence/perf_1205/ut99/).
# The decisions are pinned by tests/native/test_agentwd.c (agent/shared/
# agentwd.h); these pin the Win32 half and the installer, and
# `install-agent-watchdog.py <ip> --simulate` runs the shipped exe on the box.

def test_the_watchdog_starts_nothing_to_look(watchdog):
    """The stutter fix itself: no tool is started to take a look. The one
    process the watchdog may create is the agent, in start_agent()."""
    src = _wd_src(watchdog)
    for spawn in ("WinExec", "ShellExecute", "system(", "_spawn", "_popen", "CreateProcessW"):
        assert spawn not in src, spawn
    assert _calls_only(src).count("CreateProcessA(") == 1
    assert "CreateProcessA(" in _calls_only(_c_function(src, "start_agent"))
    for tool in ("tasklist", "netstat", "ping", "findstr", "cmd.exe", "wmic"):
        assert tool not in src.lower(), tool
    assert "CreateToolhelp32Snapshot" in _c_function(src, "list_agent")
    assert "GetTcpTable" in src and "LoadLibraryA(\"iphlpapi.dll\")" in src


def test_the_watchdog_yields_to_games_and_starts_the_agent_at_normal_priority(watchdog):
    """IDLE priority, set only AFTER the start line is written (an IDLE thread
    on a busy single core may wait seconds for its first slice). A child of an
    IDLE-class process inherits IDLE unless a class is passed, which would leave
    the agent unable to serve while a game runs - so NORMAL_PRIORITY_CLASS is
    explicit. And the agent's new console is minimized WITHOUT activation, so a
    restart mid-game cannot pull the focus out of a fullscreen game. The comment
    must not promise more than XP does: the balance-set manager still runs a
    starved IDLE thread at priority 15 (2026-12-05 review)."""
    src = _wd_src(watchdog)
    assert "SetPriorityClass(GetCurrentProcess(), IDLE_PRIORITY_CLASS)" in src
    main = _c_function(src, "WinMain")
    assert main.index('started (pid %lu)') < main.index("IDLE_PRIORITY_CLASS")
    start = _c_function(src, "start_agent")
    assert "NORMAL_PRIORITY_CLASS" in start and "CREATE_NEW_CONSOLE" in start
    assert "SW_SHOWMINNOACTIVE" in start and "STARTF_USESHOWWINDOW" in start
    raw = watchdog.SOURCE.read_text()
    assert "never preempted" not in raw and "balance-set manager" in raw


def test_the_watchdog_sleeps_before_its_first_look(watchdog):
    """At boot the agent listens ~16 s after the Run key starts it; a look at
    once reads that as a wedge and kills a healthy agent (.124, 11:02)."""
    main = _c_function(_wd_src(watchdog), "WinMain")
    first_sleep = main.index("Sleep(first)")
    assert first_sleep < main.index("for (;;)") < main.index("look(&g_look[0]")
    assert "first = g_firstlook == FIRSTLOOK_ONE_PERIOD ? g_period : g_firstlook" in main


def test_the_watchdog_kills_and_starts_only_where_the_decision_says(watchdog):
    """TerminateProcess lives only in kill_agent(), which only the
    notlistening-twice action calls; start_agent() only follows a 'gone' second
    look or that kill. The table itself is test_agentwd.c's."""
    src = _wd_src(watchdog)
    code = _calls_only(src)
    assert code.count("TerminateProcess(") == 1 and "TerminateProcess(" in _calls_only(_c_function(src, "kill_agent"))
    main = _c_function(src, "WinMain")
    assert main.count("kill_agent(") == 1 and main.count("start_agent(") == 2
    cases = main.split("case WD_ACT_")
    by = {c.split(":", 1)[0]: c for c in cases[1:]}
    assert "kill_agent(" in by["KILL_START"] and "start_agent(" in by["KILL_START"]
    assert "start_agent(" in by["START"] and "kill_agent(" not in by["START"]
    for quiet in ("FALSE_ALARM", "UNKNOWN", "UNSETTLED"):
        seg = by[quiet].split("break;")[0]
        assert "wd_log(" in seg and "kill_agent(" not in seg and "start_agent(" not in seg, quiet
    assert "act = wd_decide(r1.state, r2.state)" in main
    assert "Sleep(g_recheck)" in main.split("look(&g_look[1]")[0], "the second look is taken AFTER the recheck wait"


def test_the_watchdog_keeps_supervising_after_it_acts(watchdog):
    """After a restart the watchdog must look again: start_agent() never waits
    on the agent, every action breaks back into the loop, the loop's only exit
    is -iterations, and -iterations is -sim only (an armed run refuses it).
    Without these a wedged-but-alive agent after the first restart is never
    killed (2026-12-05 review: two such mutants passed every other test)."""
    src = _wd_src(watchdog)
    assert "WaitFor" not in _calls_only(_c_function(src, "start_agent"))
    main = _c_function(src, "WinMain")
    loop = main[main.index("for (;;)"):]
    for seg in loop.split("case WD_ACT_")[1:]:
        body = re.split(r"\bdefault\s*:", seg)[0]
        assert body.rstrip().endswith("break;"), seg[:40]
    assert loop.count("return") == 1
    exit_if = loop.index("if (g_iterations > 0 && ++cycles >= g_iterations)")
    assert exit_if < loop.index("return") < exit_if + 140
    assert main.count("sim_only = 1;") == 2, "-iterations and every look override mark the run -sim only"
    it = main.index('else if (!strcmp(a, "-iterations")) {')
    assert main.index("sim_only = 1;", it) < it + 80
    k = _c_function(src, "kill_agent")
    assert "if (waited >= g_gonewait)" in k, "the kill wait is bounded"


def test_the_watchdog_waits_for_a_killed_agent_before_starting_one(watchdog):
    """TerminateProcess returns before the process is gone; a copy started
    into that window exits on the dying one's mutex (.124, 11:44:11)."""
    k = _c_function(_wd_src(watchdog), "kill_agent")
    assert k.index("TerminateProcess(") < k.index("for (;;)")
    loop = k[k.index("for (;;)"):]
    assert "WD_PROC_ABSENT" in loop and "g_gonewait" in loop and "Sleep(g_gonepoll)" in loop


def test_the_watchdog_reads_every_win32_answer_through_the_tested_classifiers(watchdog):
    """The Win32 calls only GATHER; agentwd.h's wd_listing_result and
    wd_table_result decide what the answers mean, and test_agentwd.c pins every
    combination - so an API error, an empty table or a process walk that ended
    early can never read as 'not listening' or 'gone'. XP's Process32Next
    returns FALSE both at the end of the list and when mapping the snapshot
    fails, so the walk counts as complete only on ERROR_NO_MORE_FILES."""
    src = _wd_src(watchdog)
    la = _c_function(src, "list_agent")
    rets = re.findall(r"return\s+([^;]+);", la)
    assert rets and all(r.startswith("wd_listing_result(") for r in rets), rets
    tail = la[la.index("Process32Next(s, &pe));"):]
    assert (tail.index("*err = cut ? ERROR_NOT_ENOUGH_MEMORY : GetLastError();")
            < tail.index("complete = (*err == ERROR_NO_MORE_FILES);") < tail.index("CloseHandle(s);"))
    assert "wd_listing_result(complete, self_seen, listed, found)" in la
    assert "if (pe.th32ProcessID == self)" in la and "DWORD self = GetCurrentProcessId();" in la
    al = _c_function(src, "agent_listening")
    rets = re.findall(r"return\s+([^;]+);", al)
    assert rets and all(r.startswith("wd_table_result(") for r in rets), rets
    assert [r for r in rets if not r.startswith("wd_table_result(0,")] == ["wd_table_result(1, any, ours)"], \
        "only the path after a successful GetTcpTable reports a usable table"


def test_the_watchdog_simulation_knobs_fail_answers_at_the_api_boundary(watchdog):
    """--simulate's knobs must make the box run the REAL branches that read a
    failed answer: failsnap turns the real snapshot call into
    INVALID_HANDLE_VALUE, failwalk ends the real walk with an error, failtcp
    replaces the real GetTcpTable result, emptytable empties a real table. In
    2.0 the knobs returned before any of that code, so the box tested only the
    knobs (2026-12-05 review). Every knob has a simulation case."""
    src = _wd_src(watchdog)
    la = _c_function(src, "list_agent")
    assert "s = (knobs & K_FAILSNAP) ? INVALID_HANDLE_VALUE : CreateToolhelp32Snapshot(" in la
    assert len(re.findall(r"\breturn\b", la)) == 2, "only the real snapshot-failure branch and the end return"
    assert "cut = (knobs & K_FAILWALK) && listed >= K_FAILWALK_AFTER;" in la
    assert "while (!cut && Process32Next(s, &pe));" in la
    al = _c_function(src, "agent_listening")
    assert "knobs" not in al[:al.index("rc = g_get_tcp_table(NULL, &size, FALSE);")].split("*err = 0;")[1], \
        "no knob may exit before the real calls"
    call = al.index("rc = g_get_tcp_table(t, &size, FALSE);")
    assert call < al.index("if (knobs & K_FAILTCP)") < al.index("if (rc != NO_ERROR) {", call)
    assert al.index("if (rc != NO_ERROR) {", call) < al.index("if (knobs & K_EMPTYTABLE)") \
        < al.index("for (i = 0; i < t->n; i++)")
    knobs = set(re.findall(r'":(\w+)"', _c_function(src, "parse_look")))
    assert knobs == {"failsnap", "failwalk", "failtcp", "emptytable"}, knobs
    used = {l.rsplit(":", 1)[1] for c in watchdog.SIM_CASES for l in c[1:3] if l and l.count(":") == 2}
    assert used == knobs, f"knobs without a simulation case: {knobs - used}"
    # the classification each knob leads to is agentwd.h's, pinned by test_agentwd.c
    assert "K_FAILWALK_AFTER 5ul" in src and "(error 8, 5 listed)" in " ".join(
        " ".join(c[3]) for c in watchdog.SIM_CASES), "failwalk's case expects the cut it makes"


def test_the_watchdog_parses_its_arguments_strictly(watchdog):
    """strtoul/atol read '20s' as 20 and '-5' as 4 billion; an armed recheck of
    20 (ms, meant as s) is the boot-time kill. Every number goes through
    wd_parse_ms (pinned by test_agentwd.c), and an unknown argument or a
    malformed number is REFUSED with a log line, never ignored."""
    src = _wd_src(watchdog)
    main = _c_function(src, "WinMain")
    parse = main[:main.index("first = g_firstlook")]
    for lax in ("atol(", "atoi(", "strtoul("):
        assert lax not in parse, lax
    assert parse.count("wd_parse_ms(v, &x)") == 2
    assert 'REFUSE("unknown argument' in parse and 'REFUSE("%s needs a value"' in parse
    pl = _c_function(src, "parse_look")
    assert "atoi(" not in pl and "port == 0 || port > 65535" in pl


def test_the_watchdog_is_nt_only_and_closes_first_at_shutdown(watchdog):
    """On Windows 9x a kill orphans the console program's DOS VM and Windows
    will not shut down past it - so the program exits on 9x before any mutex or
    look, and the installer refuses a 9x box before it stops anything. It also
    asks to be the FIRST process closed at shutdown (0x3FF), so it never
    restarts an agent a shutdown is closing - resolved at run time, so the exe
    still loads on 9x to say so."""
    src = _wd_src(watchdog)
    main = _c_function(src, "WinMain")
    nt = main.index("GetVersion() & 0x80000000UL")
    assert nt < main.index("CreateMutexA") < main.index("look(&g_look[0]")
    assert "return RC_WIN9X;" in main[nt:nt + 300]
    ssp = main.index('"SetProcessShutdownParameters"')
    assert "GetProcAddress(" in main[ssp - 140:ssp] and "ssp(0x3FF, SHUTDOWN_NORETRY)" in main[ssp:ssp + 200]
    assert ssp < main.index("Sleep(first)")
    assert "SetProcessShutdownParameters" not in watchdog.pe_import_functions(watchdog.BUILT.read_bytes())["kernel32.dll"]
    import inspect
    inst = inspect.getsource(watchdog.install)
    assert inst.index("platform_is_nt(ip)") < inst.index("await stop_loops(ip)")


def test_the_simulation_mode_is_disarmed_and_an_armed_override_is_refused(watchdog):
    """-sim turns the kill and the start into log lines and takes no mutex (so
    it runs beside the armed watchdog). An ARMED run refuses a look override,
    -iterations or a timing under its floor - before the mutex and any look -
    and writes a REFUSED line, so the refusal is positive evidence: the old
    'no log appeared' was also what an armed run exiting on the installed
    watchdog's mutex produced (2026-12-05 review)."""
    src = _wd_src(watchdog)
    k = _c_function(src, "kill_agent")
    assert k.index("if (g_sim)") < k.index('wd_log("SIM-KILL")') < k.index("} else {") < k.index("TerminateProcess(")
    st = _c_function(src, "start_agent")
    sim = st.index("if (g_sim)")
    assert sim < st.index('wd_log("SIM-START")') < st.index("return;") < st.index("CreateProcessA(")
    main = _c_function(src, "WinMain")
    ref = main.index("if (refused) {")
    armed = main.rindex("if (!g_sim) {", 0, ref)
    block = main[armed:ref]
    assert "if (sim_only)" in block
    assert "wd_armed_timing_refusal(first, g_period, g_recheck, g_gonewait, g_gonepoll)" in block
    assert (main.index('wd_log("REFUSED: %s', ref) < main.index("return RC_REFUSED;", ref)
            < main.index("CreateMutexA") < main.index("look(&g_look[0]"))
    assert main.index("if (!g_sim) {", ref) < main.index("CreateMutexA"), "the mutex is armed-only"
    mutex = main[main.index("CreateMutexA"):main.index("LoadLibraryA")]
    assert "another agentwd already runs" in mutex and "return RC_RUNNING;" in mutex


def test_the_watchdog_start_line_states_every_armed_default(watchdog):
    """--simulate overrides every timing, so nothing else exercises the ARMED
    defaults: the program prints them all at start and install() requires that
    line verbatim. These pin the program's defaults to that line, and the
    defaults to the armed floors."""
    src = _wd_src(watchdog)
    assert "g_period = 90000, g_recheck = 20000, g_gonewait = 60000, g_gonepoll = 2000" in src
    assert "g_firstlook = FIRSTLOOK_ONE_PERIOD" in src
    assert f'#define AGENTWD_VERSION "{watchdog.WD_VERSION}"' in src
    main = _c_function(src, "WinMain")
    assert '"agentwd %s started (pid %lu): watching %s:%u; first look in %s, then every %s; "' in main
    assert '"recheck %s; gone-wait %s; agent %s%s"' in main
    assert watchdog.expected_start_line(1234) == (
        f"agentwd {watchdog.WD_VERSION} started (pid 1234): watching retro_agent.exe:9898; first look in "
        r"90 s, then every 90 s; recheck 20 s; gone-wait 60 s; agent C:\RETRO_AGENT\retro_agent.exe")
    floors = {k: int(v) for k, v in
              re.findall(r"#define WD_ARMED_MIN_(\w+)_MS\s+(\d+)UL", watchdog.HEADER.read_text())}
    assert floors["FIRSTLOOK"] <= 90000 and floors["PERIOD"] <= 90000
    assert floors["RECHECK"] <= 20000 and floors["GONEWAIT"] <= 60000
    import inspect
    assert "line != expected_start_line(pid)" in inspect.getsource(watchdog._install_after_stop)


def test_the_committed_watchdog_exe_is_its_source(watchdog):
    """The deployed bytes are the committed exe, and the committed exe must be
    what the source builds (fixed flags incl. -Werror, no timestamp; build()
    first runs test_agentwd.c). Kernel32 + msvcrt only, every function on the
    XP-checked list, no delay imports, GUI subsystem (no console to close)."""
    exe = watchdog.BUILT.read_bytes()
    watchdog.check_imports(exe)
    assert watchdog.pe_subsystem(exe) == 2
    assert "-Werror" in watchdog.CFLAGS
    if not shutil.which(watchdog.CC):
        pytest.skip(f"{watchdog.CC} not on this host - cannot rebuild agentwd.exe to compare")
    assert watchdog.build() == exe, "agent/tools/agentwd.exe is stale: run install-agent-watchdog.py --build"
    assert watchdog.TOOLCHAIN.read_text().strip() == watchdog.toolchain()


def test_every_watchdog_import_resolves_on_windows_xp_sp3(watchdog):
    """The Run key starts agentwd.exe at every logon; an import XP SP3 lacks is
    a loader dialog there, before the program can log anything. KNOWN_IMPORTS,
    which build() enforces function by function, is checked against XP SP3's
    own kernel32.dll and msvcrt.dll."""
    if not (watchdog.XP_REF / "kernel32.dll").exists():
        pytest.skip(f"XP SP3 reference DLLs are not on this host ({watchdog.XP_REF}) - "
                    "the watchdog's imports were NOT checked against XP")
    for dll, names in watchdog.KNOWN_IMPORTS.items():
        exported = watchdog.pe_exports((watchdog.XP_REF / dll).read_bytes())
        missing = sorted(n for n in names if n not in exported)
        assert not missing, f"{dll}: {missing} are not exported by Windows XP SP3"


def test_the_pe_import_parser_reads_a_real_exe(watchdog):
    """The parser that guards the imports, checked against real images: exact
    DLL lists, an image with no import directory (nothing imported, not an
    exception), a delay-import directory (refused - its imports are invisible
    here) and a function nobody checked against XP (refused)."""
    chat = REPO / "agent" / "tools" / "retro_chat.exe"
    if chat.exists():
        assert watchdog.pe_imports(chat.read_bytes()) == ["kernel32.dll", "msvcrt.dll", "ws2_32.dll"]
    exe = watchdog.BUILT.read_bytes()
    assert watchdog.pe_imports(exe) == ["kernel32.dll", "msvcrt.dll"]
    opt = struct.unpack_from("<I", exe, 0x3C)[0] + 24
    noimp = bytearray(exe)
    struct.pack_into("<II", noimp, opt + 96 + 8, 0, 0)
    assert watchdog.pe_import_functions(bytes(noimp)) == {}
    delay = bytearray(exe)
    struct.pack_into("<II", delay, opt + 96 + 8 * 13, 0x1000, 0x40)
    assert watchdog.pe_delay_imports(bytes(delay)) and not watchdog.pe_delay_imports(exe)
    with pytest.raises(RuntimeError, match="delay-import"):
        watchdog.check_imports(bytes(delay))
    saved = watchdog.KNOWN_IMPORTS["kernel32.dll"]
    try:
        watchdog.KNOWN_IMPORTS["kernel32.dll"] = saved - {"Sleep"}
        with pytest.raises(RuntimeError, match=r"kernel32\.dll!Sleep"):
            watchdog.check_imports(exe)
    finally:
        watchdog.KNOWN_IMPORTS["kernel32.dll"] = saved
    with pytest.raises(ValueError):
        watchdog.pe_imports(b"MZ" + b"\0" * 0x3A + b"\x40\0\0\0" + b"NOTPE")


def test_install_stops_every_supervisor_by_pid_then_verifies_exactly_one(watchdog):
    """Install refuses before touching anything when the build is not
    committed, the box is not NT, or the running agent is not the one the
    watchdog would start. Then: stop the batch loop and any agentwd.exe BY PID
    (never /t - the agent is a child of whatever last started it), each
    re-checked until gone; replace the exe; read the upload and the Run DATA
    back; start it DETACHED (no cmd.exe left on the agent's console); require
    its start line verbatim (the armed defaults), exactly that one process, no
    live cmd.exe parent and no batch loop. ANY failure after the stop restores
    supervision - the native watchdog if it runs, else the batch loop and its
    Run value - or prints a banner that none runs."""
    import inspect
    assert watchdog.RUN_DATA == watchdog.WD_EXE
    src = inspect.getsource(watchdog.install)
    order = ["shipped_exe(require_committed=True)", "platform_is_nt(ip)", "agent_exe_path(ip)",
             "await simulate(ip, quiet=True, exe=exe)", "REFUSED: the simulation failed",
             "await stop_loops(ip)", "try:", "await stop_native(ip)", "await _install_after_stop(ip, exe)",
             "except Exception", "await restore_supervision(ip)"]
    idx = [src.index(o) for o in order]
    assert idx == sorted(idx), order
    steps = inspect.getsource(watchdog._install_after_stop)
    order = ["await upload(ip, WD_EXE, exe)", "await download(ip, WD_EXE) != exe", "REG_SZ {RUN_DATA}",
             "if got != RUN_DATA:", "before = len(await download(ip, WD_LOG)", 'LAUNCH start "" {RUN_DATA}',
             "wait_start_line(ip, before)", "line != expected_start_line(pid)", "pids != [pid]",
             "live_cmd_parent(ip, pid)", "await loop_pids(ip)"]
    idx = [steps.index(o) for o in order]
    assert idx == sorted(idx), order
    for fn in (watchdog.stop_loops, watchdog.stop_native):
        fsrc = inspect.getsource(fn)
        kills = re.findall(r'"EXEC taskkill[^"]*"', fsrc)
        assert kills == ['"EXEC taskkill /f /pid {pid}"'], kills   # by PID, and no /t
        assert "for _ in range(10):" in fsrc, "re-checked until gone, not looked at once"
    rb = inspect.getsource(watchdog.restore_supervision)
    assert rb.index("native_pids(ip)") < rb.index("REG_SZ {OLD_RUN_DATA}") < rb.index("LAUNCH {OLD_RUN_DATA}")
    assert "NO WATCHDOG IS RUNNING" in rb
    # remove() deletes the VALUE (the agent's REGDELETE only deletes keys), and fails when it did not
    rm = inspect.getsource(watchdog.remove)
    assert "REGDELETE HKLM" not in rm and "reg delete" in rm and "/v {RUN_VAL}" in rm
    assert "return 2 if present or left else 0" in rm
    assert watchdog.run_data_of('{"values":[{"name":"RetroAgentWD","data":"x"}]}') == "x"
    assert watchdog.run_data_of('{"values":[]}') is None


def test_the_watchdog_install_acts_only_after_a_passing_simulation_and_always_rolls_back(watchdog, monkeypatch):
    """BEHAVIOUR, against a fake box (a text check cannot see `if False and
    await simulate(...)`): a failed simulation returns 2 having stopped,
    uploaded and written nothing; a passing one goes on to stop the batch loop;
    and every failure after that stop - a returned reason or an exception -
    ends in restore_supervision()."""
    import asyncio

    class Reached(Exception):
        pass

    async def fake_cmd(ip, c, timeout=90):
        if c == "SYSINFO":
            return 0, '{"os": {"platform_id": 2}}'
        if c.startswith("EXEC wmic process where \"name='retro_agent.exe'\""):
            return 0, "ExecutablePath  \r\nC:\\RETRO_AGENT\\retro_agent.exe  \r\n"
        raise AssertionError(f"install sent {c!r}")

    async def forbidden(*a, **k):
        raise AssertionError("install touched the box after a failed simulation")

    def sim(rc):
        async def f(ip, verbose=False, quiet=False, exe=None):
            assert quiet and exe == b"MZ"
            return rc
        return f

    monkeypatch.setattr(watchdog, "shipped_exe", lambda require_committed=False: b"MZ")
    monkeypatch.setattr(watchdog, "head_commit", lambda: ("abc1234", True))
    monkeypatch.setattr(watchdog, "cmd", fake_cmd)
    for name in ("upload", "stop_loops", "stop_native", "restore_supervision", "_install_after_stop"):
        monkeypatch.setattr(watchdog, name, forbidden)
    monkeypatch.setattr(watchdog, "simulate", sim(1))
    assert asyncio.run(watchdog.install("192.0.2.1")) == 2

    async def reached(ip):
        raise Reached()
    monkeypatch.setattr(watchdog, "simulate", sim(0))
    monkeypatch.setattr(watchdog, "stop_loops", reached)
    with pytest.raises(Reached):
        asyncio.run(watchdog.install("192.0.2.1"))

    rolled = []

    async def stopped(ip):
        return [1208]

    async def rollback(ip):
        rolled.append(ip)
        return True
    monkeypatch.setattr(watchdog, "stop_loops", stopped)
    monkeypatch.setattr(watchdog, "stop_native", lambda ip: stopped(ip))
    monkeypatch.setattr(watchdog, "restore_supervision", rollback)
    for failure in ("a reason", RuntimeError("an exception")):
        async def after(ip, exe, failure=failure):
            if isinstance(failure, Exception):
                raise failure
            return failure
        monkeypatch.setattr(watchdog, "_install_after_stop", after)
        rolled.clear()
        assert asyncio.run(watchdog.install("192.0.2.1")) == 2
        assert rolled == ["192.0.2.1"], failure


def test_the_watchdog_installer_never_reads_a_failed_wmic_as_no_batch_loop(watchdog):
    """The batch loop is found through wmic; an EXEC error, a wmic killed at
    EXEC's limit or WMI not answering must raise, never read as 'no loop' -
    install's 'no loop beside the program' check would pass on nothing."""
    p = watchdog.parse_loop_pids
    header = "CommandLine                                                   ProcessId  \n"
    rows = (header + "cmd.exe /c wmic process where \"name='cmd.exe'\" get CommandLine,ProcessId  1200  \n"
            + '"C:\\WINDOWS\\system32\\cmd.exe" /K C:\\RETRO_AGENT\\agentwd.cmd                1208  \n')
    assert p(0, rows.replace("\n", "\r\n")) == [1208]
    assert p(0, header + "cmd.exe /c wmic  77\n") == []
    assert p(0, "No Instance(s) Available.\r\n") == []
    for status, out in ((1, rows), (0, ""), (0, "ERROR:\r\nDescription = The RPC server is unavailable.\r\n"),
                        (0, "\n[EXECW: timed out, process tree killed]\n"),
                        (0, header + "C:\\RETRO_AGENT\\agentwd.cmd (truncated\n")):
        with pytest.raises(RuntimeError):
            p(status, out)
    # A table that answers but leaves a process out: PROCLIST before and after
    # the wmic call names every cmd.exe alive throughout it
    miss = watchdog.wmic_misses
    rows_ = watchdog.parse_wmic_rows(0, rows)
    proc = lambda *pids: [{"pid": x, "name": "cmd.exe"} for x in pids] + [{"pid": 9, "name": "explorer.exe"}]
    assert miss(rows_, proc(1208), proc(1208)) == []
    assert miss(rows_, proc(1208, 1500), proc(1208, 1500)) == [1500], "a stable cmd.exe wmic did not list"
    assert miss(rows_, proc(1208, 1501), proc(1208)) == [], "one that exited during wmic is not a miss"
    assert miss(rows_, proc(1208), proc(1208, 1502)) == [], "one that started during wmic is not a miss"
    import inspect
    lp = inspect.getsource(watchdog.loop_pids)
    assert lp.index("before = await proclist(ip)") < lp.index("EXEC wmic") < lp.index("wmic_misses(rows, before, await proclist(ip))")
    assert "raise RuntimeError" in lp


def test_the_simulation_covers_every_action_and_judges(watchdog):
    """Every action the decision table can take has a --simulate case, every
    marker a case waits for is a string the program can actually log (a renamed
    log line must fail HERE, not silently on the box), every refusal an armed
    run must make has a probe judged by exit code AND its REFUSED line, each
    probe is harmless if the guard ever breaks, and the judges judge."""
    wants = " ".join(" ".join(c[3]) for c in watchdog.SIM_CASES)
    for path in ("listed but not listening on two looks", "second look: gone - starting it",
                 "no usable answer - left alone", "serving - left alone",
                 "not the same verdict twice", "still listed after", "SIM-KILL", "SIM-START"):
        assert path in wants, path
    src = watchdog.SOURCE.read_text()
    joined = re.sub(r'"\s*\n\s*"', "", src)      # C joins adjacent string literals; so must this
    for name, l1, l2, want, never in watchdog.SIM_CASES:
        for w in want:
            # what the program fills in at run time is not in its source
            m = re.sub(r"\d+", "\0", w)
            for var in ("wdsim_noimage.exe", "retro_agent.exe", "notlistening", "unknown", "gone"):
                m = m.replace(var, "\0")
            pieces = [x for x in m.split("\0") if len(x.strip()) >= 4]
            assert pieces, (name, w)
            for x in pieces:
                assert x in joined, (name, w, x)
    names = {c[0] for c in watchdog.SIM_CASES}
    assert {"defaults", "healthy", "gone", "notlistening", "listing_fails", "walk_ends_early", "tcptable_fails",
            "tcptable_empty", "gone_then_notlistening", "unknown_then_notlistening",
            "notlistening_then_gone"} <= names
    assert [c for c in watchdog.SIM_CASES if c[0] == "defaults"][0][1:3] == (None, None), \
        "one case runs on the program's OWN default image and port"
    assert watchdog.judge_simulation("a SIM-START", ["a"], ["SIM-START"])
    assert not watchdog.judge_simulation("a b SIMEND", ["a", "SIMEND"], ["SIM-KILL"])
    assert watchdog.judge_simulation("SIMEND a", ["a", "SIMEND"], []), "order matters"
    # the armed refusals: each reason is a string the program logs
    both = src + watchdog.HEADER.read_text()
    literal = {"armed_look_override": "may not override a look or set -iterations",
               "armed_iterations": "may not override a look or set -iterations",
               "armed_first_look_at_once": "first look under 30 s",
               "armed_recheck_in_ms": "recheck under 20 s",
               "bad_number": "is not a millisecond count",
               "unknown_argument": "unknown argument "}
    assert {c[0] for c in watchdog.REFUSAL_CASES} == set(literal)
    for name, args, reason in watchdog.REFUSAL_CASES:
        assert literal[name] in both and literal[name] in reason, name
        # harmless if the guard breaks: a 1-hour first look, or no override of what is looked at
        assert "-firstlook 3600000" in args or "-look" not in args, name
        assert "-agent" not in args, name
    exe_line = watchdog.armed_exec("-firstlook 0", r"C:\x.log")
    assert exe_line.startswith("EXECW 30 cmd /v:on /c \"") and exe_line.endswith('& echo rc=!errorlevel!"')
    j = watchdog.judge_refusal
    log = ("2026-12-05 12:00:00 REFUSED: an armed watchdog may not run with a recheck under 20 s - "
           "agentwd 2.1 (pid 5) exits without looking\r\n")
    assert j("rc=2\r\n", log, "recheck under 20 s") == ""
    assert j("rc=0\r\n", log, "recheck under 20 s"), "a wrong exit code fails"
    assert j("rc=4\r\n", "", "recheck under 20 s"), "the one-copy exit is not a refusal"
    assert j("", log, "recheck under 20 s"), "no exit code fails"
    assert j("rc=2\r\n", "", "recheck under 20 s"), "no log is never a pass"
    assert j("rc=2\r\n", log + "2026-12-05 12:00:01 agentwd 2.1 started (pid 5): ...\r\n", "recheck under 20 s")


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


def test_quake2_photographs_the_demo_end_and_never_stalls_the_precache(shots):
    """id Tech 2's `wait` (no argument, one line = one frame) put straight after
    `demomap` stalled the command buffer ahead of the demo's own `precache`
    stufftext, so every Quake II shot died with "CM_InlineModel: bad number"
    and 0 frames (.124, 2026-12-15). Nothing may follow demomap but the
    nextserver line, which runs at the demo's end - set AFTER demomap, because
    retail SV_Map clears a value set first."""
    cfg = shots.Q2Shot().bench_cfg()
    lines = [l.strip() for l in cfg.splitlines() if l.strip() and not l.startswith("//")]
    i = lines.index("demomap demo1.dm2")
    assert lines[i + 1:] and all(l.startswith("set nextserver") for l in lines[i + 1:]), lines[i + 1:]
    tail = lines[-1]
    assert "screenshot" in tail and tail.index("wait") < tail.index("screenshot") < tail.index("quit")
    assert not any(l.startswith("wait ") for l in lines), "an argument to id Tech 2's wait is silently ignored"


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
        # Quake II quits from its nextserver string (the demo's end), so the
        # last line is `set nextserver "...; quit"`.
        assert cfg.strip().rstrip('"').endswith("quit")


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
        {"frames": 2200, "seconds": 31.9, "avg_fps": 68.9,
         "notes": "UTbench min 40.1 max 120.2 fps"}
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
    assert t.parse(raw) == {"frames": 2937, "seconds": 44.19, "avg_fps": 66.44,
                            "notes": "UTbench min 42.28 max 113.74 fps"}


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


def test_watson_dumps_are_never_committable(tmp_path):
    """2026-12-23: four Dr Watson dumps of hl.exe, fetched into vcr-kmd evidence
    folders and committed, carried the Half-Life CD key (process memory). Every
    folder watson_fetch writes to ignores *.dmp, and an existing .gitignore keeps
    its own rules."""
    import asyncio, subprocess
    d = _diag()
    class Box:
        async def download(self, remote): return b"dump bytes" if remote.endswith("user.dmp") else b"log"
    fresh = tmp_path / "fresh"
    asyncio.run(d.watson_fetch(Box(), fresh, "q3"))
    assert (fresh / "user.dmp").exists() and (fresh / "user-q3.dmp").exists()
    assert "*.dmp" in (fresh / ".gitignore").read_text().splitlines()
    kept = tmp_path / "kept"
    kept.mkdir()
    (kept / ".gitignore").write_text("*.tga")            # no trailing newline
    asyncio.run(d.watson_fetch(Box(), kept, "cs"))
    asyncio.run(d.watson_fetch(Box(), kept, "cs2"))       # a second fetch adds nothing
    lines = (kept / ".gitignore").read_text().splitlines()
    assert lines[0] == "*.tga" and lines.count("*.dmp") == 1, lines
    # git itself agrees: the dumps are ignored, the log is not
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    ign = subprocess.run(["git", "-C", str(tmp_path), "check-ignore", "fresh/user.dmp", "fresh/user-q3.dmp",
                          "fresh/drwtsn32.log"], capture_output=True, text=True).stdout.split()
    assert ign == ["fresh/user.dmp", "fresh/user-q3.dmp"], ign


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
    stock = bench.Quake2()          # gl_driver 3dfxogl, loaded by name: system32's copy offline
    icd, glide = bench.title_driver_paths(stock)
    assert icd.lower() == sys32_icd.lower() and glide == sys32_glide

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


def test_a_title_whose_exe_sits_below_its_root_names_the_glide_it_stages(bench):
    """TSE's +ours lane stages our Glide in Bin\\, beside SeriousSam.exe, where the
    game loads it. The row's provenance named <root>\\glide3x.dll (absent, md5 "-")
    until 2026-12-20; the profile's module list showed Bin\\glide3x.dll loaded."""
    ours = bench.TITLES["serioussam2"]("opengl-speed+ours")
    assert ours.local_glide
    assert bench.title_driver_paths(ours)[1] == rf"{ours.root}\Bin\glide3x.dll"
    assert bench.title_driver_paths(ours)[1] != rf"{ours.root}\glide3x.dll"     # the old answer
    plain = bench.TITLES["serioussam2"]("opengl-speed")
    assert not plain.local_glide
    assert bench.title_driver_paths(plain)[1] == bench.VERSION_FILES["glide3x"]
    q2a = bench.Quake2AllOurs()                     # a title with no exe folder keeps its root
    assert bench.title_driver_paths(q2a)[1] == rf"{q2a.root}\glide3x.dll"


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
    # 2026-12-15: the main-tree fallback staged a stale 0.1.76 over Quake III's 0.1.86 on
    # .124 - a fresh worktree now gets its OWN (missing) path, and staging refuses
    assert bench._cleanroom_icd(env={}, here=script) == own_icd
    assert bench._cleanroom_icd(env={}, here=script) != main_icd
    with pytest.raises(bench.RetroProtocolError, match="build it in THIS checkout"):
        bench.require_icd_build(own_icd)
    assert bench._cleanroom_icd(env={"V56K_CLEANROOM_ICD": "/x.dll"}, here=script) == Path("/x.dll")


def test_staging_an_older_icd_than_the_box_runs_is_refused(bench):
    """The 2026-12-15 incident in one line: 0.1.76 staged where 0.1.86 ran."""
    sys32 = r"C:\WINDOWS\system32\retroicd.dll"
    why = bench.icd_downgrade("0.1.76", {sys32: "0.1.86", r"C:\Games\Q3\retrogl.dll": "0.1.86"})
    assert why and "0.1.76" in why and "0.1.86" in why and "V56K_ALLOW_ICD_DOWNGRADE" in why
    assert bench.icd_downgrade("0.1.86", {sys32: "0.1.86"}) is None          # same build: fine
    assert bench.icd_downgrade("0.1.87", {sys32: "0.1.86"}) is None          # newer: fine
    assert bench.icd_downgrade("0.1.76", {sys32: "unknown"}) is None         # not ours there
    assert bench.icd_downgrade("0.1.76", {sys32: None}) is None              # nothing there
    assert bench.icd_downgrade("0.1.9", {sys32: "0.1.86"})                   # numeric, not text
    assert bench.icd_downgrade("unknown", {sys32: "0.1.86"}) is None         # cannot tell: no claim


def test_both_icd_staging_paths_check_for_a_downgrade_before_writing(bench):
    import inspect
    for cls in (bench._Cleanroom, bench.RTCWCleanroom):
        src = inspect.getsource(cls.stage_icd)
        assert "require_icd_build(CLEANROOM_ICD)" in src, cls
        g = src.index("guard_icd_downgrade(")
        assert g < src.index("box.upload("), cls          # the guard runs before any write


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
    eff = asyncio.run(bench.collect_effective_drivers(box, bench.CS16()))   # GoldSrc: opengl32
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
    eff = asyncio.run(bench.collect_effective_drivers(box, bench.CS16()))
    assert eff["icd_source"].startswith("UNKNOWN") and "not a reading" in eff["icd_source"]


class _ByNameBox(_RegBox):
    """_RegBox plus a set of files that exist: `if exist` answers from it."""
    def __init__(self, reg, files):
        super().__init__(reg)
        self.files = {f.lower() for f in files}
        self.probed = []

    async def exec_(self, cmd, timeout=90):
        m = re.search(r'if exist "([^"]+)" \(echo yes\)', cmd)
        if m:
            self.probed.append(m.group(1))
            return "yes" if m.group(1).lower() in self.files else "no"
        return "3"


def test_a_driver_loaded_by_name_is_the_file_on_the_row_not_the_registered_icd(bench):
    """Found 2026-12-19 on .124: every rtcw:openglv5 row carried our registered
    retroicd.dll's md5 (b28e5e02) while its own GL_RENDERER said "3Dfx Interactive
    Voodoo5(tm)" - id Tech 2/3 LoadLibrary() their driver cvar by name, so the
    registration is not what drew. RtCW 1.4's other lanes do go through opengl32."""
    import asyncio
    reg = _one_icd()
    registered = r"C:\WINDOWS\system32\retroicd.dll"
    w3d = bench.RTCW(api="openglv5")
    local = rf"{w3d.root}\gl\openglv5.dll"
    box = _ByNameBox(reg, [local])
    eff = asyncio.run(bench.collect_effective_drivers(box, w3d))
    assert eff["icd"]["path"] == local != registered           # the old value was `registered`
    assert eff["icd_source"].startswith("loaded by name: gl/openglv5.dll")
    eff = asyncio.run(bench.collect_effective_drivers(_ByNameBox(reg, [local]), bench.RTCWWickedOurGlide()))
    assert eff["icd"]["path"] == local
    assert eff["glide3x"]["path"] == rf"{w3d.root}\glide3x.dll"
    # Quake II's stock lane: the game folder first, then system32 (LoadLibrary's order)
    q2 = bench.Quake2()
    sys32 = r"C:\WINDOWS\system32\3dfxogl.dll"
    box = _ByNameBox(reg, [sys32])
    eff = asyncio.run(bench.collect_effective_drivers(box, q2))
    assert eff["icd"]["path"] == sys32 and box.probed == [rf"{q2.root}\3dfxogl.dll", sys32]
    box = _ByNameBox(reg, [sys32, rf"{q2.root}\3dfxogl.dll"])
    assert asyncio.run(bench.collect_effective_drivers(box, q2))["icd"]["path"] == rf"{q2.root}\3dfxogl.dll"
    # none of them there: said, never guessed
    eff = asyncio.run(bench.collect_effective_drivers(_ByNameBox(reg, []), q2))
    assert eff["icd_source"].startswith("UNKNOWN") and "not a reading" in eff["icd_source"]
    # RtCW's stock lane (r_glIgnoreWicked3D 1) and Quake III's
    for t, want in ((bench.RTCW(), registered), (bench.Quake3(), r"C:\WINDOWS\system32\3dfxogl.dll")):
        eff = asyncio.run(bench.collect_effective_drivers(_ByNameBox(reg, [want]), t))
        assert eff["icd"]["path"] == want, (t.tid, eff)
    assert bench.loads_through_opengl32("opengl32") and bench.loads_through_opengl32("OPENGL32.DLL")
    assert not bench.loads_through_opengl32("gl/openglv5.dll")
    assert bench.by_name_candidates(r"C:\G", "gl/openglv5.dll") == [r"C:\G\gl\openglv5.dll",
                                                                     r"C:\WINDOWS\system32\gl\openglv5.dll"]


def test_the_wicked3d_over_our_glide_lane_stages_its_glide_before_it_is_hashed(bench, monkeypatch):
    """round_rtcw_w3o (2026-12-19): staged only in prepare(), every row recorded glide3x "-" -
    the runner hashes a title's drivers right after identify(), before the first prepare()."""
    import asyncio
    calls = []

    async def fake_stage(box, root, want):
        calls.append((root, want))
        return "6f7937a6"
    monkeypatch.setattr(bench, "_stage_local_glide", fake_stage)
    t = bench.RTCWWickedOurGlide()
    asyncio.run(t.identify(object()))
    assert calls == [(t.root, True)]
    assert bench.title_driver_paths(t)[1] == rf"{t.root}\glide3x.dll"
    assert type(bench.TITLES["rtcw"]("openglv5ours")) is bench.RTCWWickedOurGlide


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


def test_ut99_engine_shot_is_opt_in_mid_demo_and_never_touches_a_players_shots(bench, tmp_path, monkeypatch):
    """--engine-shot (2026-12-20, queue H7): under live multi-chip AA vcrctl fbshot refuses
    to read, so the only picture is UE1's own `Shot` through GlideDrv's read lock - which our
    glide3x allows only with RETRO_GLIDE_AA_LFB_READ=1. The shot is F11 (UT's own bind), never
    F9's SShot (it sets the brightness and flushes the caches), it is taken mid-demo and SAID on
    the row, and a timed cell without the flag presses no extra key. Only the new Shot*.bmp is
    fetched and removed - .124 holds 26 earlier ones."""
    import asyncio, inspect, io, json
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (1024, 768), (40, 80, 120)).save(buf, "BMP")
    bmp = buf.getvalue()
    sysdir = bench.UT99Bench("glide").root + "\\System"

    class FakeBox:
        def __init__(self, names):
            self.names, self.keys, self.deleted = set(names), [], []
            self.files = {sysdir + "\\User.ini": b"[Engine.Input]\r\nF9=SShot\r\nF10=Cancel\r\nF11=\r\n"}
        async def cmd(self, c, timeout=60.0):
            if c.startswith("DIRLIST"):
                return 0, json.dumps([{"name": n} for n in sorted(self.names)])
            if c.startswith("DELETE"):
                self.deleted.append(c.split("\\")[-1]); self.names.discard(c.split("\\")[-1])
            return 0, "OK"
        async def text(self, c, timeout=60.0):
            if c.startswith("UIKEY"):
                self.keys.append(c.split()[1])
                if c.split()[1] == "F11":
                    self.names.add("Shot0026.bmp")
            return "OK"
        async def download(self, path):
            if path.endswith("Shot0026.bmp"):
                return bmp
            return self.files.get(path)
        async def upload(self, path, data):
            self.files[path] = data if isinstance(data, bytes) else data.encode()

    sleeps = []
    async def no_sleep(s):
        sleeps.append(s)
    async def gone(_box, _proc):
        return False
    monkeypatch.syspath_prepend(str(REPO / "scripts" / "benchmarks"))   # start() imports v56k_diag
    import v56k_diag
    monkeypatch.setattr(v56k_diag, "process_alive", gone)
    monkeypatch.setattr(bench.asyncio, "sleep", no_sleep)
    # the default: no shot key, no shot, nothing to fetch
    t = bench.UT99Bench("glide")
    box = FakeBox({"Shot0000.bmp", "Shot0025.bmp"})
    asyncio.run(t._ensure_binds(box))
    assert b"F11=\r\n" in box.files[sysdir + "\\User.ini"]       # a timed cell changes no shot bind
    t.wait_s = 100
    t.proc = "NoSuch.exe"
    asyncio.run(t.start(box))
    assert box.keys == ["F9", "F10"]
    assert asyncio.run(t.artifacts(box, tmp_path, "cell")) == ""

    # opt-in: F11=Shot bound, pressed between F9 and F10, mid-demo
    t2 = bench.UT99Bench("glide")
    t2.engine_shot = True
    box2 = FakeBox({"Shot0000.bmp", "Shot0025.bmp"})
    asyncio.run(t2._ensure_binds(box2))
    assert b"F11=Shot" in box2.files[sysdir + "\\User.ini"]
    assert b"F9=timedemo 1|demoplay UTbench.dem" in box2.files[sysdir + "\\User.ini"]
    t2._shots_before = asyncio.run(t2._list_shots(box2))
    t2.wait_s = 100
    t2.proc = "NoSuch.exe"
    sleeps.clear()
    asyncio.run(t2.start(box2))
    assert box2.keys == ["F9", "F11", "F10"]
    assert 25 in sleeps and 75 in sleeps                # 25 s in, then the rest of the wait
    note = asyncio.run(t2.artifacts(box2, tmp_path, "cell"))
    assert "cell-shot.png" in note and "1024x768" in note and "into the demo" in note
    assert (tmp_path / "cell-shot.png").exists() and not (tmp_path / "cell-shot.bmp").exists()
    assert box2.deleted == ["Shot0026.bmp"]             # only ours
    assert {"Shot0000.bmp", "Shot0025.bmp"} <= box2.names

    # a shot that never came is said, never silent
    t3 = bench.UT99Bench("glide")
    t3.engine_shot = True
    box3 = FakeBox({"Shot0000.bmp"})
    t3._shots_before = {"Shot0000.bmp"}
    t3._shot_at = 25
    assert "NONE written" in asyncio.run(t3.artifacts(box3, tmp_path, "c3"))
    # every other title refuses the flag; the note reaches the row on both paths
    src = inspect.getsource(bench.run_one)
    assert "--engine-shot is for Unreal Tournament 436" in src
    assert src.count("add_note(row, shot_note)") == 2
    assert not getattr(bench.TITLES["quake3"](), "supports_engine_shot", False)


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
    kill = src.index("await graceful_kill(box, title.proc, wait_s=wait)\n    except (asyncio.TimeoutError, TimeoutError):")
    clean = src.index('cleanup = getattr(title, "cleanup", None)')
    assert kill < clean
    assert "CLEANUP FAILED" in src


def test_a_failed_log_poll_does_not_end_the_run(bench):
    """2026-12-19, .124: one DOWNLOAD of DOOM 3's log timed out while the game
    loaded, the TimeoutError left run_one, and doom3.exe stayed running while
    the round's next two cells (Quake III, Quake II) were measured beside it.
    A poll that fails is counted, said on the row, and the loop polls on."""
    import inspect
    src = inspect.getsource(bench.run_one)
    loop = src.index("while time.time() < deadline:")
    call = src.index("data = await box.download(title.log)", loop)
    guard = src.rindex("try:", loop, call)
    assert src[guard:call].count("\n") == 1, "the poll's DOWNLOAD is not the first line of its try"
    handler = src.index("except (asyncio.TimeoutError, TimeoutError, OSError):", call)
    body = src[handler:src.index("if data:", handler)]
    assert "poll_failures += 1" in body and "data = None" in body
    assert "raise" not in body and "break" not in body, "a failed poll must not end the loop"
    assert "log poll(s) failed" in src, "a row from a run with failed polls must say so"


def test_a_cell_that_errors_closes_its_game(bench):
    """The same event from the other end: whatever ended a cell in an
    exception, the campaign closes that cell's game (WM_CLOSE first, as after
    every run) before the next cell starts, and the row says what it found."""
    import inspect
    src = inspect.getsource(bench.amain)
    keep = src.index("except Exception as e:                      # keep the campaign alive")
    kill = src.index("await graceful_kill(box, t.proc, wait_s=close_wait_s(None, t))", keep)
    assert kill < src.index("append_row(csv_path, row)", keep), \
        "the game must be closed before the error row is written and the next cell starts"
    assert "LATER CELLS MAY RUN BESIDE IT" in src, "a failed close must be said, never swallowed"


# --- --ini knobs (2026-12-05: the UT99 CacheSizeMegs / GlideDrv RefreshRate A/B) ---

def test_ini_knobs_parse_strictly(bench):
    """A knob that is malformed and quietly dropped is an A/B arm measured
    WITHOUT its variable while its row claims otherwise."""
    got = bench.parse_ini_args(["Engine.GameEngine:CacheSizeMegs=32",
                                "GlideDrv.GlideRenderDevice:RefreshRate=100Hz",
                                "Engine.GameEngine:UseSound=False"])
    assert got == {"Engine.GameEngine": {"CacheSizeMegs": "32", "UseSound": "False"},
                   "GlideDrv.GlideRenderDevice": {"RefreshRate": "100Hz"}}
    assert bench.parse_ini_args([]) == {} and bench.parse_ini_args(None) == {}
    for bad in ("CacheSizeMegs=32", "Engine.GameEngine:CacheSizeMegs", ":K=1",
                "Sec:=1", "Sec:K=a]b", "[Sec]:K=1"):
        with pytest.raises(ValueError):
            bench.parse_ini_args([bad])


def test_the_resume_key_carries_the_ab_knobs(bench, tmp_path):
    """The key used to ignore --env: a cell measured with one value made a later
    run with ANOTHER value in the same outdir skip it as 'already measured'."""
    import csv as _csv
    ini = {"Engine.GameEngine": {"CacheSizeMegs": "32"}}
    tag = bench.knob_tag({"FX_GLIDE_SWAPINTERVAL": "1"}, ini)
    assert tag == "[env FX_GLIDE_SWAPINTERVAL=1] [ini Engine.GameEngine:CacheSizeMegs=32]"
    assert bench.row_knobs("UnrealTournament.exe 436 (GlideDrv, UTbench.dem) " + tag) == tag
    assert bench.row_knobs("UnrealTournament.exe 436 (GlideDrv, UTbench.dem)") == ""
    assert bench.knob_tag({}, {}) == ""
    path = tmp_path / "results.csv"
    with path.open("w", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=bench.CSV_COLS)
        w.writeheader()
        base = {c: "" for c in bench.CSV_COLS}
        base.update(title="Unreal Tournament 436", api="glide", res="1024x768",
                    colordepth="16", aa_cfg="5", status="ok",
                    engine="UnrealTournament.exe 436 (GlideDrv, UTbench.dem) " + tag)
        w.writerow(base)
    done, _ = bench.load_done(path)
    cell = ("Unreal Tournament 436", "glide", "1024x768", "16", "5")
    assert cell + (tag,) in done
    assert cell + ("",) not in done                        # the no-knob arm still runs
    assert cell + (bench.knob_tag({"FX_GLIDE_SWAPINTERVAL": "0"}, ini),) not in done


# --- the 3dfx Control Panel's environment rows are STATED in every launch (2026-12-15) ---

def _panel_env_names():
    """Every name an our-stack row of the 3dfx Control Panel stores in the user
    environment (scripts/3dfx/3dfxctl/ctl_logic.h, store CTL_ST_ENV) - the table
    the panel itself is built from, parsed as tests/python/test_3dfxctl_settings.py
    parses it."""
    logic = (REPO / "scripts" / "3dfx" / "3dfxctl" / "ctl_logic.h").read_text()
    row = re.compile(r'\{\s*CTL_ID_(\w+),\s*(CTL_LANE_\w+),\s*(CTL_TAB_\w+),\s*(CTL_ST_\w+),\s*'
                     r'"([^"]*)",')
    names = set()
    for m in row.finditer(logic):
        if m.group(2) == "CTL_LANE_VCR" and m.group(4) == "CTL_ST_ENV":
            names.update(n for n in m.group(5).split("|") if n)
    return names


def test_every_launch_states_the_panels_environment_rows(bench):
    """Review of panel 2.2.0 (2026-12-15): its Texture compression row writes
    RETROGL_TEXCOMPRESS to HKCU\\Environment, the agent inherits it at its next
    logon, and every bench launch with it - so after the panel's "Off" (or its
    Maximum quality preset) a compressed A/B arm would store UNcompressed textures
    and pass every check (the game logs what it ASKED for). Every launch batch now
    states each of the panel's environment rows: vsync off as before, the rest
    unset (the stack's default), a cell's --env winning and tagged."""
    names = _panel_env_names()
    assert {"RETROGL_TEXCOMPRESS", "FX_LOD_BIAS", "FX_GLIDE_SWAPPENDINGCOUNT",
            "FX_GLIDE_SWAPINTERVAL"} <= names, "the panel's table no longer parses"
    # every row the panel can put in the environment is stated - a new panel row
    # fails here until the bench decides its value
    assert names <= set(bench.BENCH_ENV), sorted(names - set(bench.BENCH_ENV))
    assert bench.BENCH_ENV["FX_GLIDE_SWAPINTERVAL"] == "0"          # vsync off, as before
    for n in names - {"FX_GLIDE_SWAPINTERVAL"}:
        assert bench.BENCH_ENV[n] == "", f"{n}: the bench's default is the stack's (unset)"
    # the cell's AA configuration, BENCH_ENV, then the knobs - which win
    env = bench.bench_env(5)
    assert env == {"SSTH3_SLI_AA_CONFIGURATION": "5", **bench.BENCH_ENV}
    assert env["RETROGL_TEXCOMPRESS"] == "" and env["FX_GLIDE_SWAPINTERVAL"] == "0"
    off = bench.bench_env(5, {"RETROGL_TEXCOMPRESS": "0"})
    assert off["RETROGL_TEXCOMPRESS"] == "0" and off["SSTH3_SLI_AA_CONFIGURATION"] == "5"
    assert bench.bench_env(7, {"SSTH3_SLI_AA_CONFIGURATION": "6"})["SSTH3_SLI_AA_CONFIGURATION"] == "6"
    assert bench.BENCH_ENV["RETROGL_TEXCOMPRESS"] == ""                # bench_env copied, not aliased
    # a knob arm is tagged and keyed; the stated defaults are NOT a knob, so every
    # row recorded before keeps its resume key
    assert bench.knob_tag({"RETROGL_TEXCOMPRESS": "0"}, {}) == "[env RETROGL_TEXCOMPRESS=0]"
    assert bench.knob_tag({}, {}) == ""
    # what reaches the game: `set NAME=` - nothing after the '=', not even a blank
    # (`set NAME= ` would SET a space) - before the game starts, for every title kind
    for bat in (bench.Quake3().launch_bat(1024, 768, 32, env),
                bench.Quake2().launch_bat(1024, 768, 32, env),
                bench.RTCW().launch_bat(1024, 768, 32, env),
                bench.UT99Bench("opengl").launch_bat(env)):
        lines = bat.split("\r\n")
        assert "set RETROGL_TEXCOMPRESS=" in lines and "set FX_LOD_BIAS=" in lines
        assert "set FX_GLIDE_SWAPINTERVAL=0" in lines and "set SSTH3_SLI_AA_CONFIGURATION=5" in lines
        first_run = next(i for i, ln in enumerate(lines) if ln.lower().startswith("cd /d"))
        assert lines.index("set RETROGL_TEXCOMPRESS=") < first_run
    # the runner, the screenshot capture and the Q3 repro all launch with it
    import inspect
    src = inspect.getsource(bench.run_one)
    assert "env = bench_env(cfg, extra)" in src
    assert "tag = knob_tag(extra, ini, cvars, title)" in src
    assert '"FX_GLIDE_SWAPINTERVAL": "0"}' not in src, "run_one builds its own environment again"
    shots = (REPO / "scripts" / "benchmarks" / "v56k_shots.py").read_text()
    repro = (REPO / "scripts" / "benchmarks" / "v56k_repro_q3.py").read_text()
    assert "env = bench.bench_env(cfg)" in shots
    assert "env = bench_env(cfg)" in repro
    for who, text in (("v56k_shots", shots), ("v56k_repro_q3", repro)):
        assert not re.search(r'env = \{"(?:FX_GLIDE_SWAPINTERVAL|SSTH3_SLI_AA_CONFIGURATION)"', text), who
    # and the record says it: the registry's value for a stated name never reaches a run
    am = inspect.getsource(bench.amain)
    assert 'versions["launch_env"] = launch' in am
    assert "does not reach a run" in am


class _IniBox:
    def __init__(self, files, drop_writes=False):
        self.files, self.drop_writes = dict(files), drop_writes
    async def download(self, path):
        v = self.files.get(path)
        return v.encode("latin-1") if isinstance(v, str) else v
    async def upload(self, path, data):
        if not self.drop_writes:
            self.files[path] = data.decode("latin-1")


UT_INI = ("[Engine.Engine]\r\nGameRenderDevice=GlideDrv.GlideRenderDevice\r\n\r\n"
          "[Engine.GameEngine]\r\nCacheSizeMegs=4\r\nUseSound=True\r\n\r\n"
          "[WinDrv.WindowsClient]\r\nFullscreenViewportX=1024\r\n\r\n"
          "[GlideDrv.GlideRenderDevice]\r\nUseVSync=False\r\nRefreshRate=60Hz\r\n\r\n"
          "[Editor.EditorEngine]\r\nCacheSizeMegs=6\r\n")


def test_ini_knobs_apply_then_restore_exactly_and_read_back(bench):
    import asyncio
    t = bench.UT99Bench("glide")
    t.ini_overrides = bench.parse_ini_args(["Engine.GameEngine:cachesizemegs=32",
                                            "GlideDrv.GlideRenderDevice:RefreshRate=100Hz",
                                            "Engine.GameEngine:NewKey=7"])
    box = _IniBox({t.ini: UT_INI, t.ini + ".v56kbak": "x"})
    asyncio.run(t._patch_ini(box, 1024, 768, 16))
    run = box.files[t.ini]
    # case-insensitive REPLACE, not a second key
    assert bench.ini_value(run, "Engine.GameEngine", "CacheSizeMegs") == "32"
    assert run.lower().count("cachesizemegs=") == 2          # GameEngine + EditorEngine, no duplicate
    assert bench.ini_value(run, "Editor.EditorEngine", "CacheSizeMegs") == "6"
    assert bench.ini_value(run, "GlideDrv.GlideRenderDevice", "RefreshRate") == "100Hz"
    assert bench.ini_value(run, "Engine.GameEngine", "NewKey") == "7"
    # the glide3x-fault path runs a cell twice: the originals must not become the knob
    asyncio.run(t._patch_ini(box, 1024, 768, 16))
    assert t._ini_override_orig["Engine.GameEngine"]["cachesizemegs"] == "4"
    msg = asyncio.run(t.restore_ini_overrides(box))
    back = box.files[t.ini]
    assert "restored" in msg
    assert bench.ini_value(back, "Engine.GameEngine", "CacheSizeMegs") == "4"
    assert bench.ini_value(back, "GlideDrv.GlideRenderDevice", "RefreshRate") == "60Hz"
    assert bench.ini_value(back, "Engine.GameEngine", "NewKey") is None     # absent before -> removed
    assert bench.ini_value(back, "Editor.EditorEngine", "CacheSizeMegs") == "6"
    assert t._ini_override_orig is None
    assert asyncio.run(t.restore_ini_overrides(box)) == "ini knobs: none applied"


def test_an_ini_restore_that_does_not_land_raises(bench):
    """'Restored' is a read-back, never the upload's return value."""
    import asyncio
    t = bench.UT99Bench("glide")
    t.ini_overrides = bench.parse_ini_args(["Engine.GameEngine:CacheSizeMegs=32"])
    box = _IniBox({t.ini: UT_INI, t.ini + ".v56kbak": "x"})
    asyncio.run(t._patch_ini(box, 1024, 768, 16))
    box.drop_writes = True
    with pytest.raises(bench.RetroProtocolError):
        asyncio.run(t.restore_ini_overrides(box))


def test_ini_knobs_are_refused_for_a_title_that_cannot_apply_them(bench):
    import inspect
    assert bench.UT99Bench("glide").supports_ini_overrides is True
    assert not getattr(bench.TITLES["quake3"](), "supports_ini_overrides", False)
    src = inspect.getsource(bench.amain)
    assert "cannot apply ini" in src and "return 2" in src
    # restored after EVERY cell, from the loop - not from the title's cleanup,
    # which a failed launch never reaches
    assert src.index("append_row(csv_path, row)\n\n        # An --ini knob") > 0
    assert "INI KNOBS NOT RESTORED" in src and "return 5" in src


def test_cvar_knob_is_strict_tagged_and_reaches_the_id_tech_3_command_lines(bench):
    """--cvar NAME=VAL (2026-12-15, the r_primitives strip A/B): strict parsing, part of the
    row's knob tag and resume key, and +set on the Quake III and RtCW command lines."""
    cv = bench.parse_cvar_args(["r_primitives=1", "r_finish=0"])
    assert cv == {"r_primitives": "1", "r_finish": "0"}
    for bad in ("r_primitives", "=1", "r primitives=1", 'r_x="a b"', "r_x=a b"):
        with pytest.raises(SystemExit):
            bench.parse_cvar_args([bad])
    assert bench.cvar_args(cv) == " +set r_primitives 1 +set r_finish 0"
    assert bench.cvar_args({}) == "" and bench.cvar_args(None) == ""
    tag = bench.knob_tag({}, {}, cv)
    assert tag == "[cvar r_primitives=1 r_finish=0]"
    assert bench.row_knobs("quake3.exe " + tag) == tag              # survives into the resume key
    assert bench.knob_tag({}, {}) == ""                              # no knob: no tag
    q3 = bench.Quake3()
    q3.cvars = {"r_primitives": "1"}
    bat = q3.launch_bat(1024, 768, 32, {})
    assert "+set r_primitives 1 +exec bench.cfg" in bat              # before the script runs the demo
    rt = bench.RTCW()
    rt.cvars = {"r_primitives": "1"}
    bat = rt.launch_bat(1024, 768, 32, {})
    assert "+set r_primitives 1 " in bat and bat.index("r_primitives") < bat.index("+set timedemo 1")
    assert bench.Quake3.takes_cvars and bench.RTCW.takes_cvars
    assert not getattr(bench.CS16, "takes_cvars", False)            # refused there, never ignored


def test_every_run_records_the_glide_settings_that_live_outside_the_dlls(bench):
    """2026-12-15: FX_GLIDE_LOD_DITHER=1 in HKLM ...\\3dfxvs\\Device0\\glide (the 3dfx Control
    Panel's "MIP Map Dithering") cost Quake III 11% at 1024x768x32 and no row recorded it.
    versions.json now carries every Glide/ICD value from the four places Glide reads, and the
    effective value by Glide's precedence (environment > HKCU > HKLM)."""
    hk = r"HKLM\SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
    env_m = r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
    env_u = r"HKCU\Environment"
    reads = {hk: {"FX_GLIDE_LOD_DITHER": "1", "FX_GLIDE_SWAPINTERVAL": "0", "Localisation": "OpenGL/Glide"},
             env_m: {"FX_GLIDE_SWAPINTERVAL": "1", "Path": "C:\\x"},
             env_u: {}, r"HKCU\Software\3Dfx Interactive\Voodoo5\glide": None}
    g = bench.glide_settings_from(reads)
    assert g["sources"][hk] == {"FX_GLIDE_LOD_DITHER": "1", "FX_GLIDE_SWAPINTERVAL": "0"}   # non-Glide values dropped
    assert g["sources"][env_m] == {"FX_GLIDE_SWAPINTERVAL": "1"}
    assert g["effective"]["FX_GLIDE_LOD_DITHER"] == "1"
    assert g["effective"]["FX_GLIDE_SWAPINTERVAL"] == "1"          # the environment beats the HKLM key
    assert g["sources"][r"HKCU\Software\3Dfx Interactive\Voodoo5\glide"] is None   # unreadable, said so
    import inspect
    assert "collect_glide_settings(box)" in inspect.getsource(bench.collect_versions)



def test_the_per_user_glide_key_glide_reads_is_recorded_and_said(bench):
    """Review of panel 2.4.1: hwcGetenv (our h5 Glide's minihwc.c) reads the process
    environment, then HKCU\\<getRegPath()>, then HKLM\\<getRegPath()> - on XP
    SYSTEM\\...\\Services\\3dfxvs\\Device0\\glide under BOTH roots. GLIDE_SETTING_KEYS
    recorded HKCU\\Software\\3Dfx Interactive\\Voodoo5\\glide instead, which no Glide of
    ours reads: FX_GLIDE_AA_FILTER=qx_sharp in the per-user Glide key (read before the
    panel's HKLM value) was neither recorded nor said "NOT APPLIED"."""
    hk = bench.GLIDE_REG_PATH
    assert hk == r"SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
    assert ("HKCU", hk) in bench.GLIDE_SETTING_KEYS and ("HKLM", hk) in bench.GLIDE_SETTING_KEYS
    env_m = r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
    env_u = r"HKCU\Environment"
    v5 = r"HKCU\Software\3Dfx Interactive\Voodoo5\glide"
    # Glide's precedence, by NAME (an added key must not slide into a slot): HKLM key <
    # HKCU key < the machine environment < the user environment; the Voodoo5 key nowhere
    assert [f"{r}\\{p}" for r, p in bench.GLIDE_PRECEDENCE] == [f"HKLM\\{hk}", f"HKCU\\{hk}", env_m, env_u]
    reads = {f"HKLM\\{hk}": {"FX_GLIDE_AA_FILTER": "stock", "FX_GLIDE_LOD_DITHER": "1"},
             f"HKCU\\{hk}": {"FX_GLIDE_AA_FILTER": "qx_sharp", "FX_GLIDE_LOD_DITHER": "0"},
             v5: {"FX_GLIDE_AA_FILTER": "qx_smooth", "FX_GLIDE_OSD": "full"},
             env_m: {"FX_GLIDE_LOD_DITHER": "2"}, env_u: {}}
    g = bench.glide_settings_from(reads)
    assert g["sources"][f"HKCU\\{hk}"] == {"FX_GLIDE_AA_FILTER": "qx_sharp", "FX_GLIDE_LOD_DITHER": "0"}
    assert g["effective"]["FX_GLIDE_AA_FILTER"] == "qx_sharp"          # HKCU key over HKLM key
    assert g["effective"]["FX_GLIDE_LOD_DITHER"] == "2"                # the environment over both
    assert "FX_GLIDE_OSD" not in g["effective"], "a key Glide never reads counted in force"
    assert g["sources"][v5] == {"FX_GLIDE_AA_FILTER": "qx_smooth", "FX_GLIDE_OSD": "full"}  # still recorded
    # said: both Glide keys' values; the Voodoo5 key's not (it never reaches a run anyway)
    got = bench.glide_key_values_blanked(g, bench.bench_env(7))
    assert got == {"FX_GLIDE_AA_FILTER": [f"HKLM\\{hk}=stock", f"HKCU\\{hk}=qx_sharp"]}, got
    # nothing Glide reads could be read: "not checked", never "nothing blanked"
    none = bench.glide_settings_from({})
    assert bench.glide_key_values_blanked(none, bench.bench_env(7)) == {}
    assert bench.glide_settings_unread(none) and bench.glide_settings_unread(None)
    assert not bench.glide_settings_unread(bench.glide_settings_from({env_m: {}}))
    assert not bench.glide_settings_unread(g)
    src = (REPO / "scripts" / "benchmarks" / "v56k_bench.py").read_text()
    k = src.index('versions["glide_key_blanked"] = blanked')
    assert src.index("if glide_settings_unread(versions.get(\"glide_settings\")):", k) < k + 200
    # the Glide source says the same (minihwc.c hwcGetenv / getRegPath), when a clone is here
    mh = None
    for cr in (REPO / "voodoo-cleanroom", Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")):
        f = cr / "build" / "retro3dfx-glide" / "glide3x" / "h5" / "minihwc" / "minihwc.c"
        if f.exists():
            mh = f.read_text(errors="replace")
            break
    if mh is None:
        pytest.skip("no retro3dfx-glide clone: hwcGetenv's key order not re-read from the source")
    body = mh[mh.index("hwcGetenv(const char *a)"):]
    body = body[:body.index("return (char*)retVal;")]
    assert body.index("getenv(a)") < body.index("RegOpenKey(HKEY_CURRENT_USER, regPath") \
        < body.index("RegOpenKey(HKEY_LOCAL_MACHINE, regPath")
    rp = mh[mh.index("getRegPath() "):mh.index("} /* getRegPath */")]
    assert 'retVal = "' + hk.replace("\\", "\\\\") + '";' in rp


# --------------------------------------------------------------------------- #
# DOOM 3 (2026-12-15): the industry-standard `timedemo demo1 usecache`, on our
# ICD through the SYSTEM ICD route.
# --------------------------------------------------------------------------- #

def test_doom3_runs_the_cached_timedemo_on_our_system_icd():
    """id Tech 4 sets its pixel format through GDI -> Microsoft's opengl32 ->
    the REGISTERED ICD whatever r_glDriver names, so a game-local ICD loaded by
    name would never see its own pixel format. The lane must be the system ICD
    (the RtCW route), never a game-local retrogl.dll, and the run must be the
    cached timedemo the 2004 reviews reported."""
    b = _load("v56k_bench")
    d = b.TITLES["doom3"]("retrogl")
    assert type(d).__name__ == "Doom3Cleanroom"
    assert d.icd_path == b.SYSTEM_ICD_DLL
    assert d.tid == "doom3:retrogl" and d.proc == "DOOM3.exe"
    line = [l for l in d.launch_bat(1024, 768, 32, {}).splitlines() if l.startswith("DOOM3.exe")][0]
    assert "r_glDriver" not in line, "a game-local ICD by name never gets its pixel format in id Tech 4"
    for need in ("+set r_mode -1", "+set r_customWidth 1024", "+set r_customHeight 768",
                 "+set r_fullscreen 1", "+set r_swapInterval 0", "+set logFile 2"):
        assert need in line, need
    assert line.endswith("+gfxInfo +timedemo demo1 usecache"), \
        "gfxInfo names the ICD build in the log; the cached run last, so it starts after the spec"
    assert line.index("+set com_machineSpec 0") < line.index("+execMachineSpec") < line.index("+timedemo")
    # 32-bit only (8-bit stencil for the shadow volumes): a 16-bit cell is refused, not mislabelled
    assert d.supports(1024, 768, 16) and d.supports(1024, 768, 32) is None


# A stand-in for base\doomkey (NOT a key): prepare() checks the CD key against the library's
# copy before every launch (test_v56k_doom3_key.py), so a fake box has to hold an intact one -
# 16 characters from DOOM 3's key alphabet (the library's copy must hold a key DOOM 3 would
# accept to be the reference) and two check characters.
_D3_STANDIN_KEY = b"AAAABBBBCCCCDDDD00\r\n// a stand-in for the tests, not a CD key\r\n"


def _d3_library(b, monkeypatch, tmp_path):
    lib = tmp_path / "doomkey"
    lib.write_bytes(_D3_STANDIN_KEY)
    monkeypatch.setattr(b, "DOOM3_KEY_LIBRARY", lib)


def test_doom3_writes_config_spec_before_it_launches(monkeypatch, tmp_path):
    """Without base\\config.spec the first-run machine-spec detection sets
    r_mode 3 inside InitGame, after the command line's startup variables and
    before R_Init - the run would draw 640x480 whatever the cell asked."""
    import asyncio
    b = _load("v56k_bench")
    _d3_library(b, monkeypatch, tmp_path)
    d = b.Doom3()
    calls = []

    class FakeBox:
        async def download(self, path):
            calls.append(("download", path))
            return _D3_STANDIN_KEY if path == r"C:\Games\Doom3\base\doomkey" else None

        async def upload(self, path, data):
            calls.append(("upload", path, data))

        async def exec_(self, cmd, timeout=60):
            calls.append(("exec", cmd))
            return ""

    asyncio.run(d.prepare(FakeBox(), 1024, 768, 32, {}))
    ups = [c[1] for c in calls if c[0] == "upload"]
    assert ups[0] == r"C:\Games\Doom3\base\config.spec"
    assert ups[1] == r"C:\Games\Doom3\V56KBENCH.BAT"
    assert any(c[0] == "exec" and r"C:\Games\Doom3\base\qconsole.log" in c[1] for c in calls)


def test_doom3_parses_the_timed_pass_and_reports_the_refusal():
    b = _load("v56k_bench")
    d = b.Doom3()
    assert d.parse("Precaching...\n") is None
    got = d.parse("x\n1000 frames rendered in 99.0 seconds = 10.1 fps\n2062 frames rendered in 51.2 seconds = 40.3 fps\n")
    assert got == {"frames": 2062, "seconds": 51.2, "avg_fps": 40.3}
    att = d.attribution("GL_RENDERER: Mesa Glide v0.62 Voodoo5 (tm)\n"
                        "ERROR: The current video card / driver combination does not support the necessary features.\n")
    assert "does not support the necessary features" in att["fatal"]


def _d3patch():
    sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
    import doom3_v5patch
    return doom3_v5patch


def test_doom3_v5_patch_changes_exactly_the_start_check():
    """Two bytes, at the cube-map compare, turned into `jmp 0x4aac88` (the
    'all present' label); multitexture and texture_env_combine stay required.
    Anything but the stock bytes is refused, never patched blind."""
    p = _d3patch()
    blob = bytearray(b"\x90" * (p.OFF + 64))
    blob[p.OFF:p.OFF + len(p.ORIG)] = p.ORIG
    out = p.patch(bytes(blob), check_md5=False)
    assert sum(a != b for a, b in zip(out, blob)) == 2
    assert out[p.OFF:p.OFF + 2] == b"\xeb\x35" and 0x4aac51 + 2 + 0x35 == 0x4aac88
    with pytest.raises(p.NotStock):
        p.patch(bytes(blob))                       # not the stock exe's md5
    bad = bytearray(blob)
    bad[p.OFF] = 0
    with pytest.raises(p.NotStock):
        p.patch(bytes(bad), check_md5=False)       # not the expected instruction


def test_doom3_v5_patch_against_the_library_exe():
    import hashlib
    p = _d3patch()
    stock = Path("/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe")
    if not stock.exists():
        pytest.skip("SHARE NOT MOUNTED: the stock DOOM3.exe half of the patch is untested")
    data = stock.read_bytes()
    out = p.patch(data)
    want = {p.STOCK_MD5: p.PATCHED_MD5, p.STOCK_131_MD5: p.PATCHED_131_MD5}
    assert hashlib.md5(out).hexdigest() == want[hashlib.md5(data).hexdigest()]


def test_doom3_v5_is_made_on_the_box_and_read_back(monkeypatch, tmp_path):
    """The patched exe is built from the BOX's own stock DOOM3.exe and its md5
    read back before the run; a box that already has it is not rewritten."""
    import asyncio
    import hashlib
    b = _load("v56k_bench")
    _d3_library(b, monkeypatch, tmp_path)
    p = _d3patch()
    monkeypatch.setattr(p, "patch", lambda data: b"patched:" + data)
    monkeypatch.setattr(p, "PATCHED_MD5", hashlib.md5(b"patched:stock").hexdigest())
    d = b.TITLES["doom3v5"]("retrogl")
    assert d.proc == "DOOM3_V5.exe" and d.tid == "doom3v5:retrogl"
    line = [l for l in d.launch_bat(800, 600, 32, {}).splitlines() if "timedemo" in l][0]
    assert line.startswith("DOOM3_V5.exe ")
    files = {r"C:\Games\Doom3\DOOM3.exe": b"stock", r"C:\Games\Doom3\base\doomkey": _D3_STANDIN_KEY}
    ups = []

    class FakeBox:
        async def download(self, path):
            return files.get(path)

        async def upload(self, path, data):
            ups.append(path)
            files[path] = data if isinstance(data, bytes) else data.encode()

        async def exec_(self, cmd, timeout=60):
            return ""

    asyncio.run(b.Doom3.prepare(d, FakeBox(), 800, 600, 32, {}))
    assert ups[0] == r"C:\Games\Doom3\DOOM3_V5.exe" and files[ups[0]] == b"patched:stock"
    ups.clear()
    asyncio.run(b.Doom3.prepare(d, FakeBox(), 800, 600, 32, {}))
    assert r"C:\Games\Doom3\DOOM3_V5.exe" not in ups, "an intact patched exe is not rewritten"


def test_doom3_up_detector_reads_an_error_as_not_up():
    """id Tech 4 is silent through a timedemo AND at its error console; the
    stall detector must keep waiting on the first and give up on the second."""
    b = _load("v56k_bench")
    d = b.Doom3()
    up = "x\n...making context current: succeeded\n...using GL_ARB_multitexture\n"
    assert re.search(d.up_re, up)
    assert not re.search(d.up_re, up + "********************\nERROR: The current video card / driver "
                                        "combination does not support the necessary features.\n")
    assert not re.search(d.up_re, "Initializing OpenGL subsystem\n")


# --------------------------------------------------------------------------- #
# id Tech 3 (Quake III, RtCW) texture pins and config put-back (2026-12-15).
# The user made COMPRESSED the box's own default (v56k_tune.py: our ICD stores
# S3TC as FXT1, Quake III +6%); the rows stay uncompressed. Until then the
# Quake III fleetres.cfg wrote `r_ext_compress_textures` - a name quake3.exe
# does not have - so every row took whatever q3config.cfg held. Texture
# FILTERING moved under the rows the same way (trilinear rows on 12-05,
# bilinear on 12-15, one renderer string), and every ARCHIVE cvar a run set
# stayed in the box's config: the engine writes it on its first frame.
# --------------------------------------------------------------------------- #

TEXCOMP_LOGS = {
    # committed campaign logs: what the engine really prints
    "q3_off": "voodoo-cleanroom/vcr-kmd/evidence/perf_1215/baseline_bench/quake3-retrogl_1024x768_32_cfg5.log",
    "rtcw_off": "voodoo-cleanroom/vcr-kmd/evidence/perf_1215/baseline_bench/rtcw-retrogl_1024x768_32_cfg5.log",
    # RtCW on .124 before the tune pinned 0 (WolfMP.exe's own default is 1)
    "rtcw_on": ".claude/evidence-refresh/idtech-q3-ja-sof2-rtcw-d3/files_124/"
               "C_Games_ReturnToCastleWolfenstein_Main_rtcwconsole.log",
    # THE ROW THIS PREVENTS: a bench run of 2026-12-15 under the misspelled
    # pin, while an earlier A/B had left "1" in q3config.cfg - 114.5 fps,
    # compressed, labelled like every uncompressed row
    "q3_on_unpinned": "voodoo-cleanroom/vcr-kmd/evidence/perf_1215/matrix_noaa/aborted_compressed/"
                      "q3_warm/quake3-retrogl_1024x768_32_cfg5.log",
    # the non-AA matrix of 2026-12-15, the rows the pins keep like-for-like
    "q3_matrix": "voodoo-cleanroom/vcr-kmd/evidence/perf_1215/matrix_noaa/q3_1024x32/"
                 "quake3-retrogl_1024x768_32_cfg5.log",
    "rtcw_matrix": "voodoo-cleanroom/vcr-kmd/evidence/perf_1215/matrix_noaa/rtcw_1024x32/"
                   "rtcw-retrogl_1024x768_32_cfg5.log",
    # the compression A/B that set the box's default (compressed arm)
    "q3_compressed_ab": "voodoo-cleanroom/vcr-kmd/evidence/perf_1215/q3_compress/c1a/"
                        "quake3-retrogl_1024x768_32_cfg5.log",
    # a Quake III row of 2026-12-05: TRILINEAR, same renderer string
    "q3_trilinear_1205": "voodoo-cleanroom/vcr-kmd/evidence/perf_1205/lodbias_ab/icd_0186/"
                         "quake3-allours_1024x768_32_cfg5.log",
}


def _texcomp_log(key):
    p = REPO / TEXCOMP_LOGS[key]
    if not p.exists():
        pytest.skip(f"SKIPPED LOUDLY: {p} is not in this checkout - the parser was NOT "
                    f"checked against a real engine log")
    return p.read_bytes().decode("ascii", errors="replace")


def _sets(line, name):
    return re.findall(r"\+set " + re.escape(name) + r" (\S*)", line)


def test_quake3_pins_the_real_texture_settings_by_both_routes(bench):
    """r_ext_compressed_textures is LATCH like r_mode, so the pins ride both
    routes the latched cvars take (fleetres.cfg, which the staged autoexec
    execs, and `+set`): the box's q3config.cfg asks for "1" and trilinear."""
    assert bench.TEXCOMP_CVAR == "r_ext_compressed_textures" and bench.TEXCOMP_BENCH == "0"
    assert bench.TEXMODE_CVAR == "r_textureMode"
    assert (bench.BILINEAR, bench.TRILINEAR) == ("GL_LINEAR_MIPMAP_NEAREST", "GL_LINEAR_MIPMAP_LINEAR")
    for api in (None, "retrogl", "allours"):
        t = bench.TITLES["quake3"](api)
        assert t.texmode_pin == bench.BILINEAR
        cfg = t.fleetres_cfg(1024, 768, 32).splitlines()
        assert 'seta r_ext_compressed_textures "0"' in cfg
        assert 'seta r_textureMode "GL_LINEAR_MIPMAP_NEAREST"' in cfg
        assert not any("r_ext_compress_textures" in line for line in cfg), "the misspelling"
        assert _sets(t.setargs(1024, 768, 32), "r_ext_compressed_textures") == ["0"]
        bat = t.launch_bat(1024, 768, 32, {})
        assert _sets(bat, "r_ext_compressed_textures") == ["0"]
        assert _sets(bat, "r_textureMode") == ["GL_LINEAR_MIPMAP_NEAREST"]
        assert bat.index("+set r_textureMode") < bat.index("+exec bench.cfg")
        assert "r_ext_compress_textures" not in bat
        # the engine's config AND the fleetres.cfg the staged autoexec execs
        assert [p.rsplit("\\", 1)[-1] for p in t.kept_cfgs] == ["q3config.cfg", "fleetres.cfg"]
        assert t.texcomp_cfg == t.kept_cfgs[0] and t.texcomp_cfg.endswith(r"\baseq3\q3config.cfg")


def test_rtcw_pins_them_on_the_command_line_on_every_lane(bench):
    """WolfMP.exe inherits the box's wolfconfig_mp.cfg ("1" since 2026-12-15,
    and its own default is "1" too). A `+set` beats that file on this engine:
    on .240 `+set r_mode -1` ran at mode -1 over a saved r_mode 7. RtCW rows
    run TRILINEAR - what every RtCW row since 2026-12-05 logged."""
    for api in ("amigamerlin", "openglv5", "retrogl", "allours"):
        t = bench.TITLES["rtcw"](api)
        assert t.texmode_pin == bench.TRILINEAR, api
        bat = t.launch_bat(1024, 768, 32, {})
        assert _sets(bat, "r_ext_compressed_textures") == ["0"], api
        assert _sets(bat, "r_textureMode") == ["GL_LINEAR_MIPMAP_LINEAR"], api
        assert bat.index("r_ext_compressed_textures") < bat.index("+set timedemo 1")
        assert t.texcomp_cfg.endswith(r"\main\wolfconfig_mp.cfg") and t.texcomp_default == "1"
        # the engine writes the MP config, _pin_gldriver both
        assert [p.rsplit("\\", 1)[-1] for p in t.kept_cfgs] == ["wolfconfig_mp.cfg", "wolfconfig.cfg"]


def test_each_titles_filtering_pin_is_what_its_committed_rows_ran_with(bench):
    """The pin is not a taste: it keeps the rows comparable with the ones on
    record. Quake III's 2026-12-15 rows - the non-AA matrix and the compression
    A/B that set the box's default - ran bilinear; RtCW's rows ran trilinear.
    A Quake III row of 2026-12-05 ran trilinear with the same renderer string,
    which is the drift the pin ends: it is refused now."""
    q3, rt = bench.Quake3(), bench.RTCW()
    for key, t in (("q3_matrix", q3), ("q3_compressed_ab", q3), ("q3_off", q3),
                   ("rtcw_matrix", rt), ("rtcw_off", rt)):
        raw = _texcomp_log(key)
        assert bench.texmode_logged(raw).lower() == t.texmode_pin.lower(), key
        assert t.verify_texmode(raw) is None, key
    old = _texcomp_log("q3_trilinear_1205")
    assert bench.texmode_logged(old) == bench.TRILINEAR
    assert "asked r_textureMode GL_LINEAR_MIPMAP_NEAREST" in q3.verify_texmode(old)
    assert "unknown" in q3.verify_texmode("GL_RENDERER: Mesa Glide v0.62\r\n")
    # the demo load runs R_Init again: the LAST line is the run's, after the
    # command line's `set` lines ran again from the command buffer
    two = "texturemode: GL_LINEAR_MIPMAP_NEAREST\r\nRE_Shutdown( 0 )\r\ntexturemode: GL_LINEAR_MIPMAP_LINEAR\r\n"
    assert bench.texmode_logged(two) == bench.TRILINEAR and rt.verify_texmode(two) is None


def test_a_knob_replaces_a_pin_on_both_routes_with_one_value(bench):
    """--cvar NAME=V replaces the pin on BOTH routes - a fleetres.cfg left at
    the pin can beat the command line - and the command line carries one value,
    not the pin and the knob that happen to agree. The engine ignores the
    case of a cvar's name, and so does the pin."""
    q3 = bench.Quake3()
    q3.cvars = bench.parse_cvar_args(["r_ext_compressed_textures=1", "r_primitives=2",
                                      "R_TEXTUREMODE=GL_LINEAR_MIPMAP_LINEAR"])
    cfg = q3.fleetres_cfg(1024, 768, 32).splitlines()
    assert 'seta r_ext_compressed_textures "1"' in cfg
    assert 'seta r_textureMode "GL_LINEAR_MIPMAP_LINEAR"' in cfg
    bat = q3.launch_bat(1024, 768, 32, {})
    assert _sets(bat, "r_ext_compressed_textures") == ["1"]
    assert len(re.findall(r"(?i)\+set r_texturemode ", bat)) == 1
    assert "+set r_primitives 2 +exec bench.cfg" in bat                # the other knobs still ride
    rt = bench.TITLES["rtcw"]("retrogl")
    rt.cvars = {"r_ext_compressed_textures": "1"}
    assert _sets(rt.launch_bat(1024, 768, 32, {}), "r_ext_compressed_textures") == ["1"]


def test_a_knob_that_asks_for_the_pin_is_the_pinned_measurement(bench):
    """An explicit `--cvar r_ext_compressed_textures=0`, in any case, is what a
    row without it measures: one row group and one resume key, not two. A
    pinned name is spelled as the pin is; RtCW's trilinear is its pin, Quake
    III's is not. Rows an earlier run tagged `[cvar r_ext_compressed_textures=0]`
    (the 2026-12-15 matrix) resume as the pinned ones."""
    q3, rt = bench.Quake3(), bench.RTCW()
    assert bench.knob_tag({}, {}, {"r_ext_compressed_textures": "1"}, q3) == \
        "[cvar r_ext_compressed_textures=1]"
    assert bench.knob_tag({}, {}, {"R_EXT_COMPRESSED_TEXTURES": "1"}, q3) == \
        "[cvar r_ext_compressed_textures=1]"
    for knob in ({"r_ext_compressed_textures": "0"}, {"R_Ext_Compressed_Textures": "0"}, None):
        assert bench.knob_tag({}, {}, knob, q3) == "", knob
    tri = {"r_texturemode": "gl_linear_mipmap_linear"}
    assert bench.knob_tag({}, {}, tri, q3) == "[cvar r_textureMode=gl_linear_mipmap_linear]"
    assert bench.knob_tag({}, {}, tri, rt) == ""
    assert bench.knob_tag({}, {}, {"r_primitives": "2", "r_ext_compressed_textures": "0"}, q3) == \
        "[cvar r_primitives=2]"
    assert bench.row_knobs("quake3.exe (retail 1.32c) [cvar r_ext_compressed_textures=0]") == ""
    assert bench.row_knobs("x [env A=1] [cvar r_ext_compressed_textures=0 r_primitives=2]") == \
        "[env A=1] [cvar r_primitives=2]"
    assert bench.row_knobs("x [cvar R_EXT_COMPRESSED_TEXTURES=1]") == "[cvar r_ext_compressed_textures=1]"
    import inspect
    assert "knob_tag(extra, ini, cvars, title)" in inspect.getsource(bench.run_one)
    assert 'parse_cvar_args(getattr(args, "cvar", None)), t))' in inspect.getsource(bench.amain)


def test_a_row_whose_log_shows_other_textures_is_refused(bench):
    """The engine decides compression at GL init from the cvar AND the ICD's
    extensions, and prints `compressed textures: enabled|disabled` and
    `texturemode: <mode>` at every R_Init. The LAST block is the run's. A
    missing line is unknown, never a pass."""
    off_q3, off_rt, on_rt = _texcomp_log("q3_off"), _texcomp_log("rtcw_off"), _texcomp_log("rtcw_on")
    assert bench.texcomp_logged(off_q3) == "disabled" and "...ignoring GL_S3_s3tc" in off_q3
    assert bench.texcomp_logged(off_rt) == "disabled"
    assert bench.texcomp_logged(on_rt) == "enabled" and "...using GL_EXT_texture_compression_s3tc" in on_rt
    q3, rt = bench.Quake3(), bench.RTCW()
    assert q3.verify_texcomp(off_q3) is None and rt.verify_texcomp(off_rt) is None
    bad = rt.verify_texcomp(on_rt)
    assert bad and "asked r_ext_compressed_textures 0" in bad and "enabled" in bad
    rt.cvars = {"r_ext_compressed_textures": "1"}
    assert rt.verify_texcomp(on_rt) is None
    assert "disabled" in rt.verify_texcomp(off_rt)                     # a knob that did not take
    unpinned = _texcomp_log("q3_on_unpinned")
    assert "114.5 fps" in unpinned and "...using GL_S3_s3tc" in unpinned
    assert "enabled" in bench.Quake3().verify_texcomp(unpinned)        # refused now
    two = "compressed textures: enabled\r\nRE_Shutdown( 0 )\r\ncompressed textures: disabled\r\n"
    assert bench.texcomp_logged(two) == "disabled"
    assert "unknown" in q3.verify_texcomp("GL_RENDERER: Mesa Glide v0.62\r\n")
    import inspect
    src = inspect.getsource(bench.run_one)
    loop = src[src.index('for hook, status in (("verify_texcomp", "wrong-texture-compression"),'):]
    assert '("verify_texmode", "wrong-texture-mode")' in loop[:200]
    assert src.index("verify_texcomp") > src.index('getattr(title, "verify_mode", None)')
    assert '"wrong-texture-mode",' in src and '"wrong-texture-depth") else ""' in src  # said in the run log too


def test_a_texture_depth_knob_replaces_the_depth_pin_on_both_routes(bench):
    """r_texturebits is pinned to the row's colour depth, and `--cvar
    r_texturebits=N` replaces that pin in fleetres.cfg AND on the command line,
    one value each. Until 2026-12-19 the knob went on the command line after
    `+set r_texturebits <depth>` while fleetres.cfg still said <depth>, and a
    latched cvar in a cfg the staged autoexec execs can beat the command line on
    id Tech 3 - so a 16-bit-texture arm could run 32-bit textures unflagged."""
    assert bench.TEXBITS_CVAR == "r_texturebits"
    for depth in (16, 32):
        q3 = bench.Quake3()
        assert f'seta r_texturebits "{depth}"' in q3.fleetres_cfg(1024, 768, depth).splitlines()
        assert _sets(q3.launch_bat(1024, 768, depth, {}), "r_texturebits") == [str(depth)]
    for name in ("r_texturebits", "R_TextureBits"):
        q3 = bench.Quake3()
        q3.cvars = bench.parse_cvar_args([f"{name}=16", "r_primitives=2"])
        cfg = q3.fleetres_cfg(1024, 768, 32).splitlines()
        assert 'seta r_texturebits "16"' in cfg and 'seta r_texturebits "32"' not in cfg, name
        bat = q3.launch_bat(1024, 768, 32, {})
        assert len(re.findall(r"(?i)\+set r_texturebits ", bat)) == 1, name
        assert _sets(bat, "r_texturebits") == ["16"], name
        assert "+set r_primitives 2 +exec bench.cfg" in bat             # the other knobs still ride
        assert 'r_colorbits "32"' in q3.fleetres_cfg(1024, 768, 32)    # the colour depth is not touched
    for api in ("amigamerlin", "retrogl", "allours"):
        rt = bench.TITLES["rtcw"](api)
        assert _sets(rt.launch_bat(1024, 768, 32, {}), "r_texturebits") == ["32"], api
        rt.cvars = {"r_texturebits": "16"}
        bat = rt.launch_bat(1024, 768, 32, {})
        assert len(re.findall(r"(?i)\+set r_texturebits ", bat)) == 1, api
        assert _sets(bat, "r_texturebits") == ["16"] and _sets(bat, "r_colorbits") == ["32"], api
    assert bench.knob_tag({}, {}, {"r_texturebits": "16"}, bench.Quake3()) == "[cvar r_texturebits=16]"


def test_the_texture_depth_a_row_ran_with_is_read_from_the_log(bench):
    """The engine prints "texture bits: %d" at every R_Init and the demo load
    runs R_Init again, so the LAST line is the row's. A row whose depth did not
    take is refused as wrong-texture-depth, said in the run log too."""
    raw = _texcomp_log("q3_matrix")
    assert bench.texbits_logged(raw) == "32"
    q3, rt = bench.Quake3(), bench.RTCW()
    assert q3.verify_texbits(raw, 32) is None
    bad = q3.verify_texbits(raw, 16)
    assert bad and "asked r_texturebits 16" in bad and "texture bits 32" in bad
    q3.cvars = {"r_texturebits": "16"}
    assert "asked r_texturebits 16" in q3.verify_texbits(raw, 32)      # a knob that did not take
    two = "texture bits: 32\r\nRE_Shutdown( 0 )\r\ntexture bits: 16\r\n"
    assert bench.texbits_logged(two) == "16" and q3.verify_texbits(two, 32) is None
    assert rt.verify_texbits(two, 16) is None
    assert "unknown" in rt.verify_texbits("GL_RENDERER: Mesa Glide v0.62\r\n", 32)
    import inspect
    src = inspect.getsource(bench.run_one)
    assert 'getattr(title, "verify_texbits", None)' in src
    assert src.index('getattr(title, "verify_texbits", None)') > src.index('getattr(title, "verify_mode", None)')
    assert 'row["status"] = "wrong-texture-depth"' in src


def test_a_row_records_the_texture_settings_it_ran_with(bench):
    """What the engine REPORTED, on the row (like gl_renderer and mode_line):
    the CSV a reader has without this file cannot tell a trilinear row from a
    bilinear one."""
    i = bench.CSV_COLS.index("status")
    assert bench.CSV_COLS[i - 2:i] == ["texture_mode", "texture_compression"]
    raw = _texcomp_log("q3_matrix")
    for t in (bench.Quake3(), bench.RTCW()):
        got = t.attribution(raw)
        assert got["texture_mode"] == "GL_LINEAR_MIPMAP_NEAREST" and got["texture_compression"] == "disabled"
    assert bench.texture_attribution("nothing") == {}


def test_cfg_cvar_never_confuses_the_two_spellings(bench):
    text = ('seta r_picmip "0"\r\nseta r_ext_compressed_textures "1"\r\n'
            'seta r_ext_compress_textures "0"\r\nset r_ext_compressed_textures_x "9"\r\n')
    assert bench.cfg_cvar(text, "r_ext_compressed_textures") == "1"
    assert bench.cfg_cvar(text, "r_ext_compress_textures") == "0"
    assert bench.cfg_cvar(text, "r_ext_compress") is None
    assert bench.cfg_cvar('seta r_ext_compressed_textures 1 // x\n', "r_ext_compressed_textures") == "1"


def test_the_keep_file_says_absent_or_carries_the_exact_bytes(bench):
    """The keep file is the only copy once a run has written the config, so a
    torn or foreign one is never taken for it."""
    for data in (b"", b'seta r_mode "4"\r\n', bytes(range(256)) * 3):
        blob = bench.keep_blob("q3config.cfg", data)
        assert blob.startswith(bench.KEEP_MAGIC) and bench.parse_keep_blob(blob) == (True, data)
    absent = bench.keep_blob("fleetres.cfg", None)
    assert bench.parse_keep_blob(absent) == (True, None)
    blob = bench.keep_blob("q3config.cfg", b'seta r_mode "4"\r\nseta r_picmip "0"\r\n')
    for bad in (blob[:-3], blob[:20], absent + b"x", b"seta r_mode 4", b"", None,
                blob.replace(b"present", b"presnet")):
        ok, why = bench.parse_keep_blob(bad)
        assert ok is False and why, bad


class _CfgBox:
    """An agent over an in-memory file table: every call recorded in order,
    uploads to `drop` lost (an upload that does not land), files in
    `unreadable` there but never handed over (DOWNLOAD fails; Box.download
    then answers None, exactly as for a missing file)."""
    def __init__(self, files=None, ip="10.0.0.9"):
        self.files, self.ip, self.drop, self.calls = dict(files or {}), ip, None, []
        self.unreadable, self.undeletable = set(), set()

    async def download(self, path):
        self.calls.append(("download", path))
        return None if path in self.unreadable else self.files.get(path)

    async def upload(self, path, data):
        self.calls.append(("upload", path))
        if path != self.drop:
            self.files[path] = data.encode("latin-1") if isinstance(data, str) else data

    async def exec_(self, cmd, timeout=90):
        self.calls.append(("exec", cmd))
        m = re.search(r'if exist "([^"]+)" \(echo V56K-CFG-PRESENT\)', cmd)
        if m:   # the pin's own existence probe, answered from the file table
            there = m.group(1) in self.files or m.group(1) in self.unreadable
            return "V56K-CFG-PRESENT\r\n" if there else "V56K-CFG-ABSENT\r\n"
        m = re.search(r'del /f /q "([^"]+)"', cmd)
        if m:
            if m.group(1) not in self.undeletable:
                self.files.pop(m.group(1), None)
            return ""
        return "Y"

    async def text(self, cmd, timeout=60):
        self.calls.append(("text", cmd))
        return "OK"


def _fresh(bench):
    bench.KEPT.clear()
    bench.KEEP_LIVE.clear()


OWN_Q3 = (b'seta r_mode "4"\r\nseta r_ext_compressed_textures "1"\r\n'
          b'seta r_textureMode "GL_LINEAR_MIPMAP_LINEAR"\r\nseta r_colorbits "32"\r\n')
RUN_Q3 = (b'seta r_mode "-1"\r\nseta r_ext_compressed_textures "0"\r\n'
          b'seta r_textureMode "GL_LINEAR_MIPMAP_NEAREST"\r\nseta r_colorbits "16"\r\n')
OWN_FR = b'// written by the launcher at every start - do not edit\r\nseta r_customwidth "1280"\r\n'


def test_a_run_puts_the_configs_back_byte_for_byte(bench):
    """Every ARCHIVE cvar a run sets is in the box's config after its first
    frame - the pins, r_mode, r_colorbits (.124's q3config.cfg was found at
    r_colorbits 16, r_glDriver 3dfxogl) - and prepare() overwrites fleetres.cfg,
    which the staged autoexec execs at every start. prepare() keeps both
    before anything else touches the box, with a keep file beside each;
    cleanup() puts both back exactly, reads them back and removes the keep
    files."""
    import asyncio
    _fresh(bench)
    q3 = bench.Quake3()
    cfg, fr = q3.kept_cfgs
    box = _CfgBox({cfg: OWN_Q3, fr: OWN_FR})
    asyncio.run(q3.prepare(box, 1024, 768, 16, {}))
    keep = cfg + bench.KEEP_SUFFIX
    assert [c[0] for c in box.calls[:4]] == ["download", "exec", "download", "upload"]
    assert box.calls[0] == ("download", keep) and f'if exist "{keep}"' in box.calls[1][1]
    assert box.calls[2:4] == [("download", cfg), ("upload", keep)], "kept before the run can touch it"
    for p in (cfg, fr):
        assert bench.parse_keep_blob(box.files[p + bench.KEEP_SUFFIX]) == (True, {cfg: OWN_Q3, fr: OWN_FR}[p])
    assert box.files[fr] != OWN_FR                       # the bench's fleetres.cfg is staged
    box.files[cfg] = RUN_Q3                              # the engine's first frame
    what = asyncio.run(q3.cleanup(box))
    assert box.files[cfg] == OWN_Q3 and box.files[fr] == OWN_FR
    assert not [p for p in box.files if p.endswith(bench.KEEP_SUFFIX)]
    assert "q3config.cfg: put back" in what and "read back" in what
    assert "r_ext_compressed_textures '0' -> '1'" in what and "r_textureMode" in what
    # a run that never got its renderer up: q3config.cfg as it was - only the
    # staged fleetres.cfg goes back
    asyncio.run(q3.prepare(box, 1024, 768, 16, {}))
    uploads = box.calls.count(("upload", cfg))
    what = asyncio.run(q3.cleanup(box))
    assert "q3config.cfg: as it was" in what and box.calls.count(("upload", cfg)) == uploads
    assert box.files[fr] == OWN_FR


def test_a_config_that_was_not_there_is_removed_again(bench):
    """A config the run created was not the box's: it goes again. WolfMP.exe's
    default is compressed, and a wolfconfig_mp.cfg the run leaves would hold
    its pinned 0."""
    import asyncio
    _fresh(bench)
    rt = bench.RTCW()
    mp, sp = rt.kept_cfgs
    box = _CfgBox({sp: b'seta r_glDriver "gl/openglv5.dll"\r\n'})
    asyncio.run(rt.prepare(box, 1024, 768, 32, {}))
    assert bench.parse_keep_blob(box.files[mp + bench.KEEP_SUFFIX]) == (True, None)
    assert b'r_glDriver "3dfxogl"' in box.files[mp] and b'r_glDriver "3dfxogl"' in box.files[sp]
    box.files[mp] += b'seta r_ext_compressed_textures "0"\r\n'          # saved once the engine was up
    what = asyncio.run(rt.cleanup(box))
    assert mp not in box.files and "removed (there was none before)" in what
    assert box.files[sp] == b'seta r_glDriver "gl/openglv5.dll"\r\n'
    assert not [p for p in box.files if p.endswith(bench.KEEP_SUFFIX)]
    # one that will not go (a running game holds it) is said, its keep file kept
    asyncio.run(rt.prepare(box, 1024, 768, 32, {}))
    box.files[mp] = b'seta r_ext_compressed_textures "0"\r\n'
    box.undeletable.add(mp)
    with pytest.raises(RuntimeError, match="could not be removed"):
        asyncio.run(rt.cleanup(box))
    assert bench.parse_keep_blob(box.files[mp + bench.KEEP_SUFFIX]) == (True, None)
    box.undeletable.clear()
    # absent before and after: nothing to do, no write
    _fresh(bench)
    fresh = _CfgBox({})
    rt2 = bench.RTCW()
    asyncio.run(rt2.keep_configs(fresh))
    for p in rt2.kept_cfgs:
        fresh.files.pop(p, None)
    changed, what = asyncio.run(rt2.put_back_configs(fresh))
    assert changed is False and what.count("as it was") == 2
    assert "nothing kept" in asyncio.run(bench.RTCW().cleanup(_CfgBox({}, ip="10.0.0.10")))


def test_a_keep_file_left_by_a_run_that_died_is_the_boxs_own(bench, capsys):
    """An agent that dies mid-cell (routine on .124), a Ctrl-C or a host crash
    ends a process before its put-back: the config holds the dead run's
    settings. The next process restores from the keep file the dead one left,
    instead of keeping those settings as the box's own - and never rewrites a
    good keep file, so a write torn by a dying agent cannot cost the only
    copy."""
    import asyncio
    _fresh(bench)
    q3 = bench.Quake3()
    cfg, fr = q3.kept_cfgs
    box = _CfgBox({cfg: OWN_Q3, fr: OWN_FR})
    asyncio.run(q3.prepare(box, 1024, 768, 16, {}))
    box.files[cfg] = RUN_Q3                              # first frame - then the agent died
    _fresh(bench)                                        # a new process
    capsys.readouterr()
    q3b = bench.Quake3()
    n = len(box.calls)
    asyncio.run(q3b.keep_configs(box))
    assert ("upload", cfg + bench.KEEP_SUFFIX) not in box.calls[n:], "a good keep file is never rewritten"
    out = capsys.readouterr().out
    assert "an earlier run never put the file back" in out
    assert "the box asks for r_ext_compressed_textures '1'" in out and "UNCOMPRESSED" not in out
    box.files[cfg] = RUN_Q3
    asyncio.run(q3b.cleanup(box))
    assert box.files[cfg] == OWN_Q3 and box.files[fr] == OWN_FR
    assert not [p for p in box.files if p.endswith(bench.KEEP_SUFFIX)]


def test_a_keep_file_that_cannot_be_trusted_stops_the_cell(bench):
    """A torn or foreign keep file is not the box's config, and nothing else
    on the box is either once the config holds a run's settings: the cell
    does not run (nothing staged), and the operator is told what to check."""
    import asyncio
    _fresh(bench)
    q3 = bench.Quake3()
    cfg, fr = q3.kept_cfgs
    blob = bench.keep_blob("q3config.cfg", OWN_Q3)
    box = _CfgBox({cfg: RUN_Q3, cfg + bench.KEEP_SUFFIX: blob[:-5]})
    with pytest.raises(RuntimeError, match="cannot be trusted"):
        asyncio.run(q3.prepare(box, 1024, 768, 16, {}))
    assert not [c for c in box.calls if c[0] == "upload"], "nothing staged for a cell it cannot undo"
    assert box.files[cfg + bench.KEEP_SUFFIX] == blob[:-5] and box.files[cfg] == RUN_Q3


def test_a_config_that_is_there_but_cannot_be_read_is_never_taken_for_not_there(bench):
    """Box.download answers None for a missing file AND for one the agent could
    not read. Only the first is 'not there': a guessed one put back would
    DELETE the box's config. So the pin asks whether the file exists before it
    believes a None, when it keeps it and after the run, and a cell whose
    config it could not keep does not run."""
    import asyncio
    _fresh(bench)
    q3 = bench.Quake3()
    cfg, fr = q3.kept_cfgs
    box = _CfgBox({cfg: OWN_Q3})
    box.unreadable.add(cfg)
    with pytest.raises(RuntimeError, match="could not be read"):
        asyncio.run(q3.prepare(box, 1024, 768, 32, {}))
    assert bench._IdTech3Bench._key(box, cfg) not in bench.KEPT                # nothing guessed
    assert not [c for c in box.calls if c[0] == "upload"], "nothing staged for a cell it cannot undo"
    # kept while readable, unreadable after the run: said - never 'not there'
    box.unreadable.clear()
    asyncio.run(q3.keep_configs(box))
    box.unreadable.add(cfg)
    with pytest.raises(RuntimeError, match="could not be read"):
        asyncio.run(q3.cleanup(box))
    assert cfg in box.files and cfg + bench.KEEP_SUFFIX in box.files      # the keep file stays


def test_a_put_back_that_does_not_land_keeps_the_keep_file(bench):
    """The keep file goes only once the config is back: a put-back that does
    not read back raises, and the next run - this process or the next -
    restores from the keep file."""
    import asyncio
    _fresh(bench)
    q3 = bench.Quake3()
    cfg, fr = q3.kept_cfgs
    box = _CfgBox({cfg: OWN_Q3, fr: OWN_FR})
    asyncio.run(q3.prepare(box, 1024, 768, 16, {}))
    box.files[cfg] = RUN_Q3
    box.drop = cfg
    with pytest.raises(RuntimeError, match="did not read back"):
        asyncio.run(q3.cleanup(box))
    assert bench.parse_keep_blob(box.files[cfg + bench.KEEP_SUFFIX]) == (True, OWN_Q3)
    box.drop = None
    _fresh(bench)                                        # the next process
    asyncio.run(bench.Quake3().prepare(box, 1024, 768, 16, {}))
    asyncio.run(bench.Quake3().cleanup(box))
    assert box.files[cfg] == OWN_Q3


def test_the_keep_says_what_the_box_asks_for_and_says_uncompressed_loudly(bench, capsys):
    """The box's own compression is logged once, when the config is kept. An
    UNCOMPRESSED box is said with the fix: one nobody re-tuned since
    2026-12-15 (a run that died no longer leaves one: its keep file holds the
    box's own)."""
    import asyncio
    _fresh(bench)
    q3, rt = bench.Quake3(), bench.RTCW()
    box = _CfgBox({q3.texcomp_cfg: b'seta r_ext_compressed_textures "1"\r\n',
                   rt.texcomp_cfg: b'seta r_picmip "0"\r\n'})
    asyncio.run(q3.keep_configs(box))
    asyncio.run(rt.keep_configs(box))
    out = capsys.readouterr().out
    assert "q3config.cfg: the box asks for r_ext_compressed_textures '1'" in out
    assert "wolfconfig_mp.cfg: no r_ext_compressed_textures line (the engine's own default, '1')" in out
    assert "kept, put back byte for byte after every run" in out and "UNCOMPRESSED" not in out
    for files in ({q3.texcomp_cfg: b'seta r_ext_compressed_textures "0"\r\n'}, {}):
        _fresh(bench)
        stale = _CfgBox(files)
        asyncio.run(q3.keep_configs(stale))
        out = capsys.readouterr().out
        assert "!! that is UNCOMPRESSED" in out and "re-run v56k_tune.py" in out, files
        asyncio.run(q3.keep_configs(stale))                     # once per process and config
        assert "UNCOMPRESSED" not in capsys.readouterr().out


def test_put_back_says_whether_it_changed_anything(bench):
    """The loop's second look after run_one's cleanup is one read per config
    and says nothing; only a put-back that changed a file - a run whose
    cleanup was never reached - is logged."""
    import asyncio
    _fresh(bench)
    q3 = bench.Quake3()
    cfg, fr = q3.kept_cfgs
    box = _CfgBox({cfg: OWN_Q3, fr: OWN_FR})
    asyncio.run(q3.prepare(box, 1024, 768, 16, {}))
    assert asyncio.run(q3.put_back_configs(box))[0] is True          # fleetres.cfg was staged
    n = len(box.calls)
    assert asyncio.run(q3.put_back_configs(box)) == (False, "q3config.cfg: as it was; fleetres.cfg: as it was")
    assert box.calls[n:] == [("download", cfg), ("download", fr)], "the second look is one read each"


def test_every_caller_of_a_pinned_title_puts_the_configs_back(bench):
    """A tool that runs Quake III / RtCW through these classes and never calls
    cleanup() leaves the box with the run's settings after one run."""
    import inspect
    for cls in (bench.Quake3, bench.Quake3Cleanroom, bench.Quake3AllOurs,
                bench.RTCW, bench.RTCWCleanroom, bench.RTCWAllOurs):
        assert issubclass(cls, bench._IdTech3Bench) and cls.cleanup is bench._IdTech3Bench.cleanup, cls
    for cls in (bench.Quake3, bench.RTCW):
        prep = inspect.getsource(cls.prepare)
        assert prep.index("await self.keep_configs(box)") < prep.index("await box."), cls
    run = inspect.getsource(bench.run_one)
    assert run.index("await graceful_kill(box, title.proc, wait_s=wait)\n    except") < \
        run.index('cleanup = getattr(title, "cleanup", None)') < run.index("    if not parsed:\n")
    shots = _load("v56k_shots")
    for cls in (shots.Q3Shot, shots.RTCWShot):
        assert issubclass(cls, shots.bench._IdTech3Bench), cls
        prep = inspect.getsource(cls.prepare if cls is shots.RTCWShot else shots.bench.Quake3.prepare)
        assert prep.index("await self.keep_configs(box)") < prep.index("await box.upload("), cls
    cap = inspect.getsource(shots.ShotTitle.capture)
    assert cap.count("await self._put_back(box)") == 2                 # the run and the failed launch
    assert cap.index("await self._run(box, timeout)") < cap.index("await self._put_back(box)")
    assert "CLEANUP FAILED" in inspect.getsource(shots.ShotTitle._put_back)
    repro = (REPO / "scripts" / "benchmarks" / "v56k_repro_q3.py").read_text()
    assert repro.index("await t.cleanup(box)") > repro.index("await t.start(box)")


def _amain_box(bench, monkeypatch, tmp_path, run_one):
    """amain() over a fake agent and stubbed probes: only the campaign loop
    and the title's configs are real."""
    import argparse
    import types
    q3 = bench.Quake3()
    cfg, fr = q3.kept_cfgs
    box = _CfgBox({cfg: OWN_Q3, fr: OWN_FR})

    async def yes(*a, **k):
        return True

    async def nothing(*a, **k):
        return {}

    async def fdi(b):
        return "0000", {"hostname": "T", "agent_version": "x",
                        "gpu": {"name": "3dfx Voodoo5", "pci_ven": "121a", "pci_dev": "0009"}}

    async def versions(b, k):
        return {"files": {}, "glide_settings": {"effective": {}}}

    async def preflight(b, t, allow=False):
        return True, ""

    async def effective(b, t):
        return {"icd": {"path": "x", "md5": "y"}, "glide3x": {"path": "x", "md5": "y"}}

    async def aa(b, k, c):
        return True, str(c)

    async def quiet(b):
        return "stub"

    monkeypatch.setitem(sys.modules, "v56k_diag", types.SimpleNamespace(errors_quiet=quiet))
    for name, fn in (("Box", lambda ip: box), ("_take_box_lock", lambda ip, outdir: None),
                     ("find_display_instance", fdi), ("collect_versions", versions),
                     ("title_identity", nothing), ("preflight_title_dlls", preflight),
                     ("collect_effective_drivers", effective), ("run_one", run_one),
                     ("board_alive", yes), ("agent_alive", yes), ("apply_aa_config", aa)):
        monkeypatch.setattr(bench, name, fn)
    args = argparse.Namespace(host="10.0.0.9", outdir=tmp_path, no_quiesce=True,
                              titles=[("quake3", None)], env=[], ini=[], cvar=[],
                              allow_hazards=False, configs=[5],
                              resolutions=[(1024, 768), (800, 600)], depths=[32],
                              resume=False, allow_open_glide=False, max_run=1, stall_after=1)
    return box, cfg, fr, args


def test_the_campaign_loop_puts_the_configs_back_after_a_cell_that_raised(bench, monkeypatch,
                                                                          tmp_path, capsys):
    """run_one's cleanup is never reached when the launch or the run raised -
    and the engine has saved the run's settings by then (its first frame). So
    amain puts the configs back after EVERY cell, whatever the row's status,
    and a failed put-back is said and never ends the campaign: driven through
    amain() itself, with run_one raising after the engine 'wrote' q3config.cfg."""
    import asyncio
    _fresh(bench)
    runs = []

    async def run_one(b, title, w, h, d, c, glide_key, args, versions=None):
        runs.append((w, h))
        await title.keep_configs(b)                             # what prepare() does first
        b.files[title.kept_cfgs[0]] = RUN_Q3                    # the engine's first frame
        b.files[title.kept_cfgs[1]] = b"// the bench's fleetres.cfg\r\n"
        raise RuntimeError("the launch failed after the engine came up")

    box, cfg, fr, args = _amain_box(bench, monkeypatch, tmp_path, run_one)
    assert asyncio.run(bench.amain(args)) == 0
    assert runs == [(1024, 768), (800, 600)]
    assert box.files[cfg] == OWN_Q3 and box.files[fr] == OWN_FR
    assert not [p for p in box.files if p.endswith(bench.KEEP_SUFFIX)]
    assert "q3config.cfg: put back" in capsys.readouterr().out
    # a put-back that does not land: said, the keep file stays, the campaign goes on
    _fresh(bench)
    runs.clear()
    box, cfg, fr, args = _amain_box(bench, monkeypatch, tmp_path / "b", run_one)
    box.drop = cfg
    assert asyncio.run(bench.amain(args)) == 0
    assert runs == [(1024, 768), (800, 600)], "a failed put-back never ends the campaign"
    assert bench.parse_keep_blob(box.files[cfg + bench.KEEP_SUFFIX]) == (True, OWN_Q3)
    assert box.files[fr] == OWN_FR, "every file is tried: the one that failed stops no other"
    assert capsys.readouterr().out.count("GAME CONFIG NOT PUT BACK") == 2


def test_put_back_after_cell_is_silent_when_back_and_never_raises(bench, capsys):
    """The loop's helper: '' when everything is already back (nothing logged),
    the line it logged when it changed something, and a failure said - never
    raised, which would end the campaign."""
    import asyncio
    import types
    _fresh(bench)
    q3 = bench.Quake3()
    cfg, fr = q3.kept_cfgs
    box = _CfgBox({cfg: OWN_Q3, fr: OWN_FR})
    asyncio.run(q3.keep_configs(box))
    capsys.readouterr()
    assert asyncio.run(bench.put_back_after_cell(box, q3)) == "" and capsys.readouterr().out == ""
    assert not [p for p in box.files if p.endswith(bench.KEEP_SUFFIX)], "the keep files go once all is back"
    box.files[cfg] = RUN_Q3
    assert "q3config.cfg: put back" in asyncio.run(bench.put_back_after_cell(box, q3))
    box.files[cfg] = RUN_Q3
    box.drop = cfg
    line = asyncio.run(bench.put_back_after_cell(box, q3))
    assert line.startswith("!! GAME CONFIG NOT PUT BACK") and "did not read back" in line
    assert asyncio.run(bench.put_back_after_cell(box, types.SimpleNamespace(name="Quake II"))) == ""
    import inspect
    loop = inspect.getsource(bench.amain)
    loop = loop[loop.index("for i, (t, w, h, d, c) in enumerate(matrix, 1):"):]
    call = loop.index("\n        await put_back_after_cell(box, t)\n")      # the loop body, unconditional
    assert loop.index("append_row(csv_path, row)\n\n        # An --ini knob") < call
    assert call < loop.index("health = await board_alive(box)") < loop.index("return 4")
    assert call < loop.index("AGENT IS NOT ANSWERING - stopping the campaign here.")


def test_the_bench_puts_back_the_files_v56k_tune_tunes(bench):
    """The two tools must name the same file: the tune asks for compression
    there, the bench pins its rows off and restores exactly that file. The
    RtCW capture of v56k_shots (WolfSP.exe) restores the SP config."""
    tune = _load("v56k_tune")
    rows = {p.lower(): w for p, w in tune.TUNING}
    shots = _load("v56k_shots")
    for t in (bench.Quake3(), bench.RTCW(), shots.RTCWShot()):
        assert t.texcomp_cfg.lower() in rows, t.texcomp_cfg
        assert rows[t.texcomp_cfg.lower()]["r_ext_compressed_textures"] == "1"
        assert t.texcomp_cfg in t.kept_cfgs
    assert bench.TEXCOMP_BENCH == "0"
    assert (bench.Quake3().texcomp_default, bench.RTCW().texcomp_default,
            shots.RTCWShot().texcomp_default) == ("0", "1", "1")
    assert shots.RTCWShot().texmode_pin == bench.RTCW().texmode_pin == bench.TRILINEAR


LIB = Path("/mnt/retro-share/Files/Games-Library")


def _pe_layout(data):
    """(image base, [(rva, raw offset, raw size)]) of a PE image."""
    e = struct.unpack_from("<I", data, 0x3C)[0]
    nsec, opt = struct.unpack_from("<H", data, e + 6)[0], struct.unpack_from("<H", data, e + 20)[0]
    base = struct.unpack_from("<I", data, e + 24 + 28)[0]
    secs = []
    for i in range(nsec):
        rva, rsize, roff = struct.unpack_from("<III", data, e + 24 + opt + 40 * i + 12)
        secs.append((rva, roff, rsize))
    return base, secs


def cvar_pushes(data, name):
    """What the MSVC id Tech 3 binaries pass with `name`: [(default, flags)] for
    every `push flags; push "default"; push "name"` (Cvar_Get - flags None for
    a two-argument call such as Cvar_Set), read from the image itself."""
    base, secs = _pe_layout(data)

    def va(off):
        for rva, roff, rsize in secs:
            if roff <= off < roff + rsize:
                return base + rva + off - roff
        return None

    def cstr(v):
        for rva, roff, rsize in secs:
            if rva <= v - base < rva + rsize:
                o = roff + v - base - rva
                return data[o:data.index(b"\0", o)].decode("latin-1")
        return None

    out = []
    i = data.find(b"\0" + name.encode() + b"\0")
    while i >= 0:
        v = va(i + 1)
        j = data.find(b"\x68" + struct.pack("<I", v)) if v else -1
        while j >= 0:
            if data[j - 5] == 0x68:
                flags = data[j - 6] if data[j - 7] == 0x6A else None
                out.append((cstr(struct.unpack_from("<I", data, j - 4)[0]), flags))
            j = data.find(b"\x68" + struct.pack("<I", v), j + 1)
        i = data.find(b"\0" + name.encode() + b"\0", i + 1)
    return out


def test_each_engine_default_the_bench_assumes_is_in_its_binary(bench):
    """texcomp_default decides what a config with no line means (whether a
    'no line' put back is compressed), and the filtering reset is why the
    texture mode must be pinned: both read out of the staged binaries, not
    remembered. quake3.exe registers r_ext_compressed_textures "0", WolfMP.exe
    and WolfSP.exe "1" (all ARCHIVE|LATCH, 0x21); each registers r_textureMode
    GL_LINEAR_MIPMAP_NEAREST and sets it back to that on a new renderer."""
    if not LIB.is_dir():
        pytest.skip(f"SKIPPED LOUDLY: {LIB} is not mounted - the engines' defaults were NOT "
                    f"checked against their binaries")
    shots = _load("v56k_shots")
    for rel, t in (("Quake3-TeamArena/quake3.exe", bench.Quake3()),
                   ("ReturnToCastleWolfenstein/WolfMP.exe", bench.RTCW()),
                   ("ReturnToCastleWolfenstein/WolfSP.exe", shots.RTCWShot())):
        exe = LIB / rel
        if not exe.is_file():
            pytest.skip(f"SKIPPED LOUDLY: {exe} absent - not checked")
        data = exe.read_bytes()
        assert cvar_pushes(data, bench.TEXCOMP_CVAR) == [(t.texcomp_default, 0x21)], rel
        modes = cvar_pushes(data, bench.TEXMODE_CVAR)
        assert (bench.BILINEAR, 1) in modes, (rel, modes)               # Cvar_Get, ARCHIVE
        assert (bench.BILINEAR, None) in modes, (rel, modes)            # the new-renderer reset


def test_the_rtcw_capture_pins_like_the_rtcw_rows_and_puts_wolfconfig_back(bench):
    """v56k_shots' RtCW capture runs WolfSP.exe, which reads main\\wolfconfig.cfg -
    compressed on the box since 2026-12-15, and WolfSP.exe's default too. Its
    shots are taken with the RtCW rows' textures (uncompressed, trilinear), and
    the box's config goes back afterwards, byte for byte."""
    import asyncio
    shots = _load("v56k_shots")
    sb = shots.bench
    t = shots.RTCWShot()
    assert isinstance(t, sb._IdTech3Bench) and t.cleanup.__func__ is sb._IdTech3Bench.cleanup
    bat = t.launch_bat(1024, 768, 32, {})
    assert _sets(bat, "r_ext_compressed_textures") == ["0"]
    assert _sets(bat, "r_textureMode") == ["GL_LINEAR_MIPMAP_LINEAR"]
    assert bat.index("r_ext_compressed_textures") < bat.index("+exec v56kshot.cfg")
    sb.KEPT.clear()
    sb.KEEP_LIVE.clear()
    own = b'seta r_ext_compressed_textures "1"\r\nseta r_mode "6"\r\n'
    box = _CfgBox({t.texcomp_cfg: own})
    asyncio.run(t.prepare(box, 1024, 768, 32, {}))
    assert box.calls[0] == ("download", t.texcomp_cfg + sb.KEEP_SUFFIX), "kept before anything is staged"
    box.files[t.texcomp_cfg] = b'seta r_ext_compressed_textures "0"\r\nseta r_mode "6"\r\n'
    assert "wolfconfig.cfg: put back" in asyncio.run(t.cleanup(box))
    assert box.files[t.texcomp_cfg] == own


def _panel_gated_glide_key_names():
    """Every name an our-stack row of the 3dfx Control Panel stores in the GLIDE KEY
    whose every written value is gated on our h5 Glide's capability markers
    (CTL_CAP_GLIDE - panel 2.4.0's on-screen statistics and AA resolve filters),
    parsed from scripts/3dfx/3dfxctl/ctl_logic.h, the table the panel is built from."""
    logic = (REPO / "scripts" / "3dfx" / "3dfxctl" / "ctl_logic.h").read_text()
    logic = re.sub(r"/\*.*?\*/", "", logic, flags=re.S)
    row = re.compile(r'\{\s*CTL_ID_\w+,\s*(CTL_LANE_\w+),\s*CTL_TAB_\w+,\s*(CTL_ST_\w+),\s*'
                     r'"([^"]*)",\s*CTL_K_\w+,\s*CTL_WHEN_\w+,\s*[^,]+,\s*(ctl_c_\w+|NULL)\s*,')
    names = set()
    for m in row.finditer(logic):
        if m.group(1) != "CTL_LANE_VCR" or m.group(2) != "CTL_ST_GLIDE" or m.group(4) == "NULL":
            continue
        block = logic[logic.index("static const ctl_choice %s[]" % m.group(4)):]
        block = block[:block.index("};")]
        written = re.findall(r'\{\s*"[^"]+",\s*"[^"]*"\s*(,\s*CTL_CAP_GLIDE\()?', block)
        if written and all(w for w in written):
            names.add(m.group(3))
    return names


def test_a_glide_key_value_the_pins_blank_is_said_not_silently_dropped(bench):
    """Review of panel 2.4.0: the quincunx and OSD tracks' hw plans set their switches
    (FX_GLIDE_AA_FILTER=qx_sharp, FX_GLIDE_OSD=fps) in the Glide key and run the rounds
    through v56k_bench / v56k_aa_round - and GLIDE_KEY_PINS blanks those names in every
    launch, so each round would have run the stock path, no C:\\glideaa.log, fps equal
    to the control, read as "the filter does nothing". The pins stay (a value the panel
    left must not leak into a run); the campaign now says, per name, where the box holds
    a value the runs will NOT get, and records it in versions.json."""
    hklm = "HKLM\\SYSTEM\\CurrentControlSet\\Services\\3dfxvs\\Device0\\glide"
    hkcu_env = "HKCU\\Environment"
    gs = {"sources": {hklm: {"FX_GLIDE_AA_FILTER": "qx_sharp", "FX_GLIDE_LOD_DITHER": "1",
                             "FX_GLIDE_AA8_ROOKS": " ", "FX_GLIDE_OSD_POS": ""},
                      hkcu_env: {"fx_glide_osd": "fps"},
                      "HKCU\\Software\\3Dfx Interactive\\Voodoo5\\glide": None}}
    launch = bench.bench_env(7)
    got = bench.glide_key_values_blanked(gs, launch)
    assert got == {"FX_GLIDE_AA_FILTER": [f"{hklm}=qx_sharp"], "FX_GLIDE_OSD": [f"{hkcu_env}=fps"]}, got
    # a cell that arms it per cell is not reported for that name (its --env wins)
    armed = bench.bench_env(7, {"FX_GLIDE_AA_FILTER": "qx_sharp"})
    assert set(bench.glide_key_values_blanked(gs, armed)) == {"FX_GLIDE_OSD"}
    # nothing collected, nothing set: nothing said
    assert bench.glide_key_values_blanked(None, launch) == {}
    assert bench.glide_key_values_blanked({"sources": {hklm: {}}}, launch) == {}
    # main says it, loudly, right after the launch environment, and records it
    src = (REPO / "scripts" / "benchmarks" / "v56k_bench.py").read_text()
    i = src.index('versions["launch_env"] = launch')
    j = src.index('blanked = glide_key_values_blanked(versions.get("glide_settings"), launch)')
    k = src.index('versions["glide_key_blanked"] = blanked')
    assert i < j < k
    loop = src.index("for name, where in sorted(blanked.items()):", k)
    assert loop < k + 600, "the NOT APPLIED loop moved away from the record"
    assert "!!! NOT APPLIED: {name} is set" in src[loop:loop + 400]
    assert "--env {name}=<value> per cell" in src[loop:loop + 400]


def test_every_launch_blanks_the_panels_gated_glide_key_rows(bench):
    """Panel 2.4.0 adds Glide-KEY rows (FX_GLIDE_OSD*, FX_GLIDE_AA_FILTER,
    FX_GLIDE_AA_LOD_BIAS, FX_GLIDE_AA8_ROOKS) that the panel stores in the HKLM Glide
    key, and Glide reads through hwcGetenv - the environment first. `set NAME=`
    REMOVES a name from the game's environment and lets the panel's value through,
    so each is SET to one blank: a set variable is what hwcGetenv answers before the
    registry, and our Glide reads an all-blank value as unset - the build's absent
    path exactly. (Not its default words: any written FX_GLIDE_AA_* value arms the
    filter hooks.) A cell's --env replaces one and is tagged."""
    names = _panel_gated_glide_key_names()
    assert {"FX_GLIDE_OSD", "FX_GLIDE_OSD_KEY", "FX_GLIDE_OSD_POS", "FX_GLIDE_AA_FILTER",
            "FX_GLIDE_AA_LOD_BIAS", "FX_GLIDE_AA8_ROOKS"} <= names, "the panel's table no longer parses"
    # every such row is pinned - a new gated Glide-key row fails here until the bench decides
    assert names == set(bench.GLIDE_KEY_PINS), sorted(names ^ set(bench.GLIDE_KEY_PINS))
    for n, v in bench.GLIDE_KEY_PINS.items():
        assert v == " ", f"{n}: a blank (set, read as unset), not {v!r} - '' would unset it"
    assert bench.GLIDE_KEY_PINS.items() <= bench.BENCH_ENV.items()
    env = bench.bench_env(7)
    assert bench.GLIDE_KEY_PINS.items() <= env.items()
    arm = bench.bench_env(7, {"FX_GLIDE_AA_FILTER": "qx_sharp"})
    assert arm["FX_GLIDE_AA_FILTER"] == "qx_sharp" and arm["FX_GLIDE_OSD"] == " "
    assert bench.knob_tag({"FX_GLIDE_AA_FILTER": "qx_sharp"}, {}) == "[env FX_GLIDE_AA_FILTER=qx_sharp]"
    assert bench.knob_tag({}, {}) == ""                  # a pin is not a knob: resume keys kept
    # the blank reaches the game: `set NAME= ` (one space), before the game starts
    for bat in (bench.Quake3().launch_bat(1024, 768, 32, env),
                bench.Quake2().launch_bat(1024, 768, 32, env),
                bench.UT99Bench("opengl").launch_bat(env)):
        lines = bat.split("\r\n")
        first_run = next(i for i, ln in enumerate(lines) if ln.lower().startswith("cd /d"))
        for n in bench.GLIDE_KEY_PINS:
            assert f"set {n}= " in lines, f"{n}: the blank was lost - the Glide key would win"
            assert f"set {n}=" not in lines
            assert lines.index(f"set {n}= ") < first_run
    # what makes the blank "unset" is our Glide's own parsing, at the builds that read
    # these names (fork branches until merged: tests/python/fork_source_support.py)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fork_source_support as fss
    root = fss.clone_root("retro3dfx-glide", "glide3x/h5/glide3/src", REPO)
    checked = 0
    for ref, path, needles in (
            ("origin/retro3dfx-osd", "glide3x/h5/glide3/src/gosd.h",
             ("if (s == 0 || gosd_empty(s) || gosd_word(s, \"0\") || gosd_word(s, \"off\"))",
              "if (s == 0 || gosd_empty(s))",
              "if (s == 0 || gosd_empty(s) || gosd_word(s, \"tl\"))",
              "gosd_empty(const char *s)\n{\n  while (gosd_blank(*s))\n    s++;\n  return *s == 0;",
              "return c == ' ' || c == '\\t' || c == '\\r' || c == '\\n';")),
            ("origin/retro3dfx-quincunx", "glide3x/h5/minihwc/hwcaaf.c",
             ("hwcAafOn = (!h5AafUnset(aafRawFilter) || !h5AafUnset(aafRawLod) || "
              "!h5AafUnset(aafRawRooks))",)),
            ("origin/retro3dfx-quincunx", "glide3x/h5/minihwc/h5aafilter.h",
             ("while (*s == ' ' || *s == '\\t')\n    s++;\n  return *s == '\\0';",))):
        if not fss.has_ref(root, ref):
            continue
        src = fss.show(root, ref, path)
        for nd in needles:
            assert nd in src, f"{ref}:{path} no longer reads a blank as unset ({nd!r})"
        checked += 1
    if not checked:
        pytest.skip("no retro3dfx-glide clone with the OSD / AA-filter branches - that a blank "
                    "reads as unset was NOT checked in Glide's source")


def test_every_launch_pins_the_icds_texture_storage(bench):
    """Our ICD (0.1.89+) stores a compressed request as the 3dfx Control
    Panel's RETROGL_TEXCOMPRESS says - read with getenv, from the environment
    the AGENT started with (LAUNCH passes no environment block), not from
    HKCU\\Environment as it is now. So every launch says it: unset (`set X=`
    removes it from the game's environment) = what the game asks for; --env
    replaces it and is tagged on the row. versions.json's glide_settings is the
    box's own value, which the runs do not inherit."""
    import inspect
    # (panel 2.3.0: its real 16-bit colour and DOOM 3-class rows are pinned unset too)
    # (panel 2.4.0: RETROGL_TNL_REUSE, ICD 0.1.94 - unset = off)
    # (panel 2.4.4: RETROGL_VBO, ICD 0.1.95 - unset = "doom3", DOOM 3 without them)
    assert bench.ICD_ENV_PINS == {"RETROGL_TEXCOMPRESS": "", "RETROGL_COLOR16": "",
                                  "RETROGL_EMULATE": "", "RETROGL_DOT3": "",
                                  "RETROGL_CUBEMAP": "", "RETROGL_STENCIL2S": "",
                                  "RETROGL_ZBIAS": "", "RETROGL_AA_LOD_BIAS": "",
                                  "RETROGL_TNL_COMPACT": "", "RETROGL_TNL_REUSE": "",
                                  "RETROGL_VBO": ""}
    # the pin rides in BENCH_ENV (the panel's environment rows, stated in every
    # launch batch - test_every_launch_states_the_panels_environment_rows), so
    # bench_env() carries it and a cell's --env still replaces it
    assert bench.ICD_ENV_PINS.items() <= bench.BENCH_ENV.items()
    src = inspect.getsource(bench)
    assert "**ICD_ENV_PINS," in src[src.index("BENCH_ENV = {"):src.index("def bench_env(")]
    run = inspect.getsource(bench.run_one)
    assert "env = bench_env(cfg, extra)" in run
    assert run.index("env = bench_env(cfg, extra)") < run.index("title.prepare(")
    env = bench.bench_env(5)
    assert env["FX_GLIDE_SWAPINTERVAL"] == "0" and bench.ICD_ENV_PINS.items() <= env.items()
    for t in (bench.Quake3(), bench.RTCW(), bench.TITLES["quake2"]("retrogl")):
        assert "set RETROGL_TEXCOMPRESS=\r\n" in t.launch_bat(1024, 768, 32, env), t.tid
    env = bench.bench_env(5, {"RETROGL_TEXCOMPRESS": "0"})       # --env RETROGL_TEXCOMPRESS=0
    assert "set RETROGL_TEXCOMPRESS=0\r\n" in bench.Quake3().launch_bat(1024, 768, 32, env)
    assert bench.knob_tag({"RETROGL_TEXCOMPRESS": "0"}, {}) == "[env RETROGL_TEXCOMPRESS=0]"
    # every capture's environment carries the pin (bench_env), and the
    # campaign's --env pass-through still wins over it
    shots = (REPO / "scripts" / "benchmarks" / "v56k_shots.py").read_text()
    am = shots[shots.index("async def amain"):]
    assert "env = bench.bench_env(cfg)\n        env.update(a.env)\n" in am, \
        "every capture's environment carries the pin, an explicit --env replacing it"
    assert am.index("env.update(a.env)") < am.index("g.capture(")
    repro = (REPO / "scripts" / "benchmarks" / "v56k_repro_q3.py").read_text()
    assert "env = bench_env(cfg)" in repro and "from v56k_bench import" in repro


def test_doom3_checks_the_mode_gfxinfo_reports():
    """The first DOOM3_V5 cell with gfxInfo printed `MODE: 3, 800 x 600 fullscreen`
    (r_mode reads 3 after execMachineSpec; the size is the opened mode) and
    `PIXELFORMAT: color(32-bits) Z(24-bit) stencil(8-bits)`."""
    b = _load("v56k_bench")
    d = b.Doom3()
    ok = "MODE: 3, 800 x 600 fullscreen hz:N/A\nPIXELFORMAT: color(32-bits) Z(24-bit) stencil(8-bits)\n"
    assert d.verify_mode(ok, 800, 600, 32) is None
    assert "ran at 800x600" in d.verify_mode(ok, 1024, 768, 32)
    assert "no gfxInfo" in d.verify_mode("x\n", 800, 600, 32)
    assert "16-bit" in d.verify_mode(ok.replace("color(32-bits)", "color(16-bits)"), 800, 600, 32)
    assert d.attribution(ok)["pixelformat"].startswith("PIXELFORMAT: color(32-bits)")


def test_serious_sam_plays_a_named_demo_first_and_takes_the_copy_away():
    """ReinventFX's Serious Sam chart is TFE's auto-demoMP0001. The shell has no
    command to start a named demo and the exe no +demo switch, so the lane copies
    it to a name the engine's Demos\\Auto-*.dem scan puts first, checks the copy
    landed, refuses a run that played another demo, and deletes the copy after."""
    import asyncio
    import json as _j
    b = _load("v56k_bench")
    t = b.TITLES["serioussam_mp1"]("opengl-quality")
    first = t.DEMO_FIRST
    assert sorted([first, "auto-demo0001.dem", "auto-demomp0001.dem"], key=str.lower)[0] == first
    files = {"auto-demo0001.dem": 100, "auto-demomp0001.dem": 777}
    calls = []

    class FakeBox:
        async def download(self, path):
            return None

        async def upload(self, path, data):
            calls.append(("upload", path))

        async def exec_(self, cmd, timeout=60):
            calls.append(("exec", cmd))
            if " copy /Y " in cmd and "auto-demoMP0001.dem" in cmd:
                files[first] = files["auto-demomp0001.dem"]
            if " del /f /q " in cmd and first in cmd:
                files.pop(first, None)
            return "ok"

        async def text(self, cmd, timeout=60):
            if cmd.startswith("DELETE "):          # the player's settings file, absent before the run
                calls.append(("delete", cmd))
                return "OK"
            assert cmd.startswith("DIRLIST ") and cmd.endswith(r"\Demos")
            return _j.dumps([{"name": n, "size": z} for n, z in files.items()])

    asyncio.run(t.prepare(FakeBox(), 1024, 768, 16, {}))
    assert files.get(first) == 777, "the copy is made and checked before the launcher is written"
    assert asyncio.run(t.cleanup(FakeBox())) and first not in files
    assert "the attract loop played" in t.verify_mode("Started playing demo: Demos\\auto-demo0001.dem\n", 1024, 768, 16)
    assert t.verify_mode(f"Started playing demo: Demos\\{first}\nStarting display mode: 1024x768x16\n",
                         1024, 768, 16) is None
    # the default lane is untouched: no copy, any first demo is fine
    plain = b.TITLES["serioussam"]("opengl")
    assert plain.demo is None and plain.demo_copy is None
    assert plain.verify_mode("Started playing demo: Demos\\auto-demo0001.dem\n", 1024, 768, 32) is None


def test_local_glide_variants_stage_beside_the_exe_and_plain_lanes_remove_strays(monkeypatch):
    """The pixel-counter Glide (and any pinned h5 build) is staged beside the EXE -
    DOOM 3's root, Serious Sam's Bin - where it shadows system32's for the system
    ICD's import; a plain lane removes a stray copy instead of silently using it."""
    import asyncio
    b = _load("v56k_bench")
    seen = []

    async def fake_stage(box, root, want):
        seen.append((root, want))
        return "deadbeef" if want else None
    monkeypatch.setattr(b, "_stage_local_glide", fake_stage)

    class FakeBox:
        async def download(self, path):
            return None

        async def upload(self, path, data):
            pass

        async def exec_(self, cmd, timeout=60):
            return "ok"

        async def text(self, cmd, timeout=60):
            return "OK"

    ss = b.TITLES["serioussam"]("opengl-quality+ours")
    assert ss.local_glide and ss.tid.endswith("+ours")
    asyncio.run(ss.prepare(FakeBox(), 1024, 768, 16, {}))
    assert seen[-1] == (r"C:\Games\SeriousSamFirstEncounter\Bin", True)
    assert "OUR h5 glide3x md5 deadbeef game-local in Bin" in ss.engine
    plain = b.TITLES["serioussam"]("opengl")
    asyncio.run(plain.prepare(FakeBox(), 1024, 768, 32, {}))
    assert seen[-1] == (r"C:\Games\SeriousSamFirstEncounter\Bin", False)
    with pytest.raises(SystemExit):
        b.TITLES["serioussam"]("opengl+theirs")
    d3 = b.TITLES["doom3v5"]("allours")
    assert d3.local_glide and d3.tid == "doom3v5:allours"
    assert not b.TITLES["doom3v5"]("retrogl").local_glide
    # stock DOOM3.exe has the lane too (2026-12-20); "doom3:allours" used to fall through to
    # Doom3(), AmigaMerlin's lane, silently
    d3s = b.TITLES["doom3"]("allours")
    assert type(d3s).__name__ == "Doom3Cleanroom" and d3s.local_glide
    assert d3s.tid == "doom3:allours" and d3s.proc == "DOOM3.exe"
    assert not b.TITLES["doom3"]("retrogl").local_glide
    assert type(b.TITLES["doom3"]()).__name__ == "Doom3"


def test_a_cell_that_asks_for_an_exit_file_waits_longer_and_a_forced_close_is_said(bench):
    """2026-12-19, .124: revision 4's light-split round lost both DOOM 3 profiles. RETROGL_PROF
    is written by the ICD's atexit handler, graceful_kill forces a game 10 s after WM_CLOSE, and
    nothing recorded whether the close was forced. Such a cell now waits EXIT_FILE_WAIT_S, and a
    forced close is noted on the row (after attribution, which may replace the notes)."""
    import asyncio, inspect
    assert bench.close_wait_s({}) == 10 and bench.close_wait_s(None) == 10
    assert bench.close_wait_s({"RETROGL_PROF": r"C:\RETRO_AGENT\cr\p.txt"}) == bench.EXIT_FILE_WAIT_S
    assert bench.close_wait_s({"FX_GLIDE_STATS": r"C:\x.jsonl"}) == bench.EXIT_FILE_WAIT_S
    assert bench.close_wait_s({"FX_GLIDE_STATS": ""}) == 10          # an empty value unsets it
    assert bench.EXIT_FILE_WAIT_S > 10
    calls = []
    class Stuck:
        async def exec_(self, cmd, timeout=90):
            calls.append(cmd)
            return "doom3.exe  452 Console" if cmd.startswith("cmd /c tasklist") else ""
    assert asyncio.run(bench.graceful_kill(Stuck(), "doom3.exe", wait_s=0)) is False
    assert calls[0].startswith('cmd /c taskkill /im "doom3.exe"') and "taskkill /f" in calls[-1]
    row = {"notes": ""}
    bench.add_note(row, "")
    assert row["notes"] == ""
    bench.add_note(row, "a")
    bench.add_note(row, "b")
    assert row["notes"] == "a; b"
    run = inspect.getsource(bench.run_one)
    assert "wait = close_wait_s(env, title)" in run       # and the title's own allowance (DOOM 3: 60 s)
    assert run.index("wait = close_wait_s(env, title)") < run.index("await graceful_kill(box, title.proc, wait_s=wait)")
    assert "FORCE-killed" in run
    # the note follows EVERY attribution update, so neither path drops it
    att = "row.update(title.attribution(raw))\n"
    assert run.count(att) == 2
    i = 0
    for _ in range(2):
        i = run.index(att, i) + len(att)
        assert run[i:].lstrip().startswith("add_note(row, close_note)")


def test_a_candidate_builds_suffixed_tag_is_read_as_that_build(bench):
    """2026-12-19, .124: every row the RETROGL_LIGHTSPLIT candidates (`[voodoo-cleanroom
    0.1.100-lsplit4]`) and RETROGL_TEXREVAL drew was filed `driver-mismatch` - 'not our ICD
    unknown' - because the tag readers took only `0.1.N]`. A candidate is now read as itself;
    it still does not compare as a version (no downgrade guard either way); and RtCW's
    AmigaMerlin check, which accepts a Mesa log naming no build of ours, no longer accepts one."""
    assert bench.cleanroom_version(b"x [voodoo-cleanroom 0.1.100-lsplit4] y") == "0.1.100-lsplit4"
    assert bench.cleanroom_version(b"x [voodoo-cleanroom 0.1.100] y") == "0.1.100"
    assert bench.cleanroom_version(b"x [voodoo-cleanroom 0.1.100-] y") == "unknown"
    log = "GL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm)\nGL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.100-lsplit4]\n"
    assert bench.cleanroom_tag_in_log(log) == "0.1.100-lsplit4"
    sys32 = r"C:\WINDOWS\system32\retroicd.dll"
    assert bench.icd_downgrade("0.1.100-lsplit4", {sys32: "0.1.99"}) is None
    assert bench.icd_downgrade("0.1.99", {sys32: "0.1.100-lsplit4"}) is None   # the rollback stays allowed
    am = bench.RTCW(api="amigamerlin")
    ok, note = am.verify_driver("GL_VENDOR: Brian Paul\n" + log)
    assert ok is False and "0.1.100-lsplit4" in note
    assert am.verify_driver("GL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.63 Voodoo5 6000 (tm)\n") == (True, "")


def test_a_gamesync_during_a_cell_is_said_on_the_row(bench):
    """2026-12-19, .124: retro-autodeploy started a GAMESYNC at 20:45 inside a DOOM 3 round (three
    new library titles, 8 files written) and two cells ran during it with nothing on their rows.
    GAMESYNC STATUS is read before the launch and after the close; elapsed_s counts from the START
    of the last run and keeps counting after it ends."""
    ov = bench.gamesync_overlap
    quiet_b = {"state": "done", "elapsed_s": 5000}
    assert ov(quiet_b, {"state": "done", "elapsed_s": 5061}, 60) == ""          # the same old run
    assert ov({"state": "idle", "elapsed_s": 0}, {"state": "idle", "elapsed_s": 0}, 60) == ""   # never ran
    # started and FINISHED inside the cell: only elapsed_s shows it
    note = ov(quiet_b, {"state": "done", "elapsed_s": 40, "files_written": 8}, 60)
    assert "ran during the cell" in note and "8 file(s)" in note
    assert "ran during the cell" in ov({"state": "idle", "elapsed_s": 0},
                                      {"state": "done", "elapsed_s": 30, "files_written": 0}, 60)
    # busy at either end
    assert "copying as the cell started (Crysis)" in ov({"state": "copying", "current_title": "Crysis",
                                                          "elapsed_s": 9}, {"state": "done", "elapsed_s": 80}, 60)
    assert "sizing as the cell ended" in ov(quiet_b, {"state": "sizing", "elapsed_s": 3}, 60)
    # an agent that restarted mid-cell (elapsed_s back to 0) is not a sync
    assert ov(quiet_b, {"state": "idle", "elapsed_s": 0}, 60) == ""
    # unreadable is not "no sync"
    assert "could not be read" in ov({"unreadable": "refused"}, quiet_b, 60)

    import asyncio

    class Box:
        def __init__(self, reply):
            self.reply = reply

        async def cmd(self, command, timeout=60.0):
            assert command == "GAMESYNC STATUS"
            if isinstance(self.reply, Exception):
                raise self.reply
            return self.reply
    snap = lambda r: asyncio.run(bench.gamesync_snapshot(Box(r)))  # noqa: E731
    assert snap((0, '{"state": "done", "elapsed_s": 7}')) == {"state": "done", "elapsed_s": 7}
    assert "unreadable" in snap((0xFF, "Unknown command"))
    assert "unreadable" in snap((0, "not json"))
    assert "unreadable" in snap(TimeoutError("slow"))

    src = (REPO / "scripts" / "benchmarks" / "v56k_bench.py").read_text()
    run_one = src[src.index("async def run_one("):]
    run_one = run_one[:run_one.index("\nasync def ", 10)] if "\nasync def " in run_one[10:] else run_one
    assert run_one.index("gs_before = await gamesync_snapshot(box)") < run_one.index("# 3. go")
    assert run_one.index("closed = await graceful_kill(box, title.proc, wait_s=wait)") < \
        run_one.index("gs_note = gamesync_overlap(gs_before, await gamesync_snapshot(box)")
    assert run_one.count("add_note(row, close_note)\n") == 2
    for i in [m for m in range(len(run_one)) if run_one.startswith("add_note(row, close_note)\n", m)]:
        rest = run_one[i + len("add_note(row, close_note)\n"):].lstrip(" ")
        assert rest.startswith("add_note(row, gs_note)"), rest[:60]


def test_unreal_gold_is_timed_by_its_own_castle_flyby_and_closes_itself(bench, monkeypatch):
    """Unreal Gold (queue H8, 2026-12-20): `-benchmark` never exits on UE1, so the title is timed
    by Engine.TimeDemo's castle flyby, started through -EXEC= and ended by the engine's own `exit`
    after the last cycle - never a keypress, never WM_CLOSE (which drops GlideDrv into a failing
    windowed re-open). The row is the WARM cycles: cycle 1 carries the texture uploads. The exec
    file is the bench's own and is removed again after the cell (_KeptFiles)."""
    import asyncio
    _fresh(bench)
    t = bench.TITLES["unrealgold"]("glide")
    assert type(t).__name__ == "UnrealGoldFlyby" and t.tid == "unrealgold:glide"
    assert t.proc == "Unreal.exe" and t.log.endswith(r"System\Unreal.log")
    bat = t.launch_bat({"FX_GLIDE_SWAPINTERVAL": "0"})
    assert "set FX_GLIDE_SWAPINTERVAL=0" in bat
    assert "Unreal.exe Unreal.unr -nosound -EXEC=V56KTD.TXT" in bat
    assert "-benchmark" not in bat
    # Glide 2 has no 32-bit framebuffer: the glide lane refuses 32, the others do not
    assert t.supports(1024, 768, 16) is None
    assert "no 32-bit" in (t.supports(1024, 768, 32) or "")
    assert bench.TITLES["unrealgold"]("d3d").supports(1024, 768, 32) is None
    # ... and UT 436 says the same, from the same helper
    assert bench.TITLES["ut99"]("glide").supports(1024, 768, 32) == t.supports(1024, 768, 32)

    # the log lines the engine writes (Wine, software renderer, 2026-12-20)
    raw = ("Log: Execing V56KTD.TXT\nScriptLog: *************************\n"
           "ScriptLog: Cycle #1: 535.005554 FPS (10381 frames, 19.403538 seconds)\n"
           "ScriptLog: Cycle #2: 525.882385 FPS (10383 frames, 19.743959 seconds)\n"
           "ScriptLog: Cycle #3: 530.000000 FPS (10400 frames, 19.622642 seconds)\n"
           "Log: appRequestExit(0)\n")
    t3 = bench.UnrealGoldFlyby("glide", cycles=3)
    p = t3.parse(raw)
    assert p["frames"] == 10383 + 10400
    assert abs(p["seconds"] - (19.743959 + 19.622642)) < 0.01
    assert abs(p["avg_fps"] - (10383 + 10400) / (19.743959 + 19.622642)) < 0.01
    assert "#1 535.01 (cold)" in p["notes"] and "#3 530.00" in p["notes"]
    assert "only" not in p["notes"]
    # a run cut short: one warm cycle still counts and says what is missing; no warm cycle -> None
    short = t3.parse(raw.split("ScriptLog: Cycle #3")[0])
    assert short["frames"] == 10383 and "only 2 of 3 cycles" in short["notes"]
    assert t.parse("ScriptLog: Cycle #1: 500.0 FPS (100 frames, 0.2 seconds)\n") is None
    assert t.parse("Log: no cycles at all\n") is None

    # prepare: the exec file is kept (it was not there), then written with the cycle count
    ini = r"C:\Games\UnrealGold\System\Unreal.ini"
    exe_file = r"C:\Games\UnrealGold\System\V56KTD.TXT"
    box = _CfgBox({ini: b"[Engine.Engine]\r\nGameRenderDevice=D3DDrv.D3DRenderDevice\r\n"})
    asyncio.run(t.prepare(box, 1024, 768, 16, {}))
    assert box.files[exe_file] == f"timedemo 1 0 {t.cycles}\r\n".encode()
    assert box.files[exe_file + bench.KEEP_SUFFIX].endswith(b"absent\r\n")
    assert any("Running.ini" in c[1] for c in box.calls if c[0] == "exec")
    assert b"GameRenderDevice=GlideDrv.GlideRenderDevice" in box.files[ini]

    # start: launch, then wait for the game to close itself - no key, no WM_CLOSE
    monkeypatch.syspath_prepend(str(REPO / "scripts" / "benchmarks"))
    import v56k_diag
    alive = iter([True, True, False])
    async def fake_alive(b, image):
        return next(alive)
    async def no_sleep(s):
        return None
    monkeypatch.setattr(v56k_diag, "process_alive", fake_alive)
    monkeypatch.setattr(bench.asyncio, "sleep", no_sleep)
    box.calls.clear()
    asyncio.run(t.start(box))
    assert [c[1] for c in box.calls if c[0] == "text"] == [r"LAUNCH C:\Games\UnrealGold\System\V56KBENCH.BAT"]
    assert t.closed_itself is True
    assert "did not close itself" not in t.parse(raw)["notes"]

    # after the cell the bench's exec file is gone again, and its keep file with it
    assert asyncio.run(t.cleanup(box))
    assert exe_file not in box.files and exe_file + bench.KEEP_SUFFIX not in box.files

    # past the budget the game is quit through its console, still never WM_CLOSE, and the row says so
    async def still_alive(b, image):
        return True
    monkeypatch.setattr(v56k_diag, "process_alive", still_alive)
    clock = iter(range(0, 100000, 400))
    monkeypatch.setattr(bench.time, "time", lambda: next(clock))
    box.calls.clear()
    asyncio.run(t.start(box))
    assert t.closed_itself is False
    assert [c[1] for c in box.calls if c[0] == "text"][1:] == ["UIKEY TILDE", "UIKEY TEXT:exit", "UIKEY RETURN"]
    assert "did not close itself" in t.parse(raw)["notes"]


def test_deus_ex_is_timed_over_its_opening_cinematic_and_its_keys_are_put_back(bench, monkeypatch):
    """Deus Ex (queue H8, 2026-12-20) ignores a map on its command line and starts at DX.dx, so the
    -EXEC= file starts the timedemo and then opens the intro (`open 00_Intro`); the console logs the
    intro's summary at the level change that ends it. F10 is bound to Exit for the run only - it is
    the player's augmentation key - and User.ini is kept and put back byte for byte afterwards
    (_KeptFiles), from a keep file on the box."""
    import asyncio
    _fresh(bench)
    t = bench.TITLES["deusex"]("glide")
    assert type(t).__name__ == "DeusExIntro" and t.tid == "deusex:glide"
    assert t.proc == "DeusEx.exe"
    bat = t.launch_bat({})
    assert "DeusEx.exe -nosound -EXEC=V56KTD.TXT" in bat and "-benchmark" not in bat
    assert "no 32-bit" in (t.supports(1024, 768, 32) or "")
    # the menu's few frames before the intro, the intro, then the menu again (Wine, 2026-12-20:
    # `0 frames rendered in 10.04 seconds`, then the intro's `26717 frames rendered in 49.12`).
    # F10 waits out the whole intro: 133.6 s of real time below 200 fps, plus the loads.
    assert t.INTRO_WAIT_S >= 240
    raw = ("ScriptLog: 0 frames rendered in 10.04 seconds. Min 0.00 Max 0.00 Avg 0.00 fps.\n"
           "ScriptLog: 6512 frames rendered in 101.37 seconds. Min 41.22 Max 88.10 Avg 64.24 fps.\n"
           "ScriptLog: 300 frames rendered in 5.00 seconds. Min 55.00 Max 66.00 Avg 60.00 fps.\n")
    p = t.parse(raw)
    assert p == {"frames": 6512, "seconds": 101.37, "avg_fps": 64.24,
                 "notes": "00_Intro min 41.22 max 88.10 fps"}
    assert t.parse("ScriptLog: 12 frames rendered in 0.40 seconds. Min 0.00 Max 0.00 Avg 30.00 fps.\n") is None

    sysdir = r"C:\Games\DeusEx\System"
    user = b"[Engine.Input]\r\nF9=ActivateAugmentation 6\r\nF10=ActivateAugmentation 7\r\nF11=Shot\r\n"
    box = _CfgBox({sysdir + r"\User.ini": user,
                   sysdir + r"\DeusEx.ini": b"[Engine.Engine]\r\nGameRenderDevice=D3DDrv.D3DRenderDevice\r\n"})
    asyncio.run(t.prepare(box, 1024, 768, 16, {}))
    assert box.files[sysdir + r"\V56KTD.TXT"] == b"timedemo 1\r\nopen 00_Intro\r\n"
    run_user = box.files[sysdir + r"\User.ini"]
    assert b"F10=Exit\r\nF11=Shot\r\n" in run_user and b"F9=ActivateAugmentation 6\r\n" in run_user
    assert b"ActivateAugmentation 7" not in run_user
    # the player's own bytes are in the keep file on the box before the run can change them
    ok, kept = bench.parse_keep_blob(box.files[sysdir + r"\User.ini" + bench.KEEP_SUFFIX])
    assert ok and kept == user
    # a second prepare (the runner retries a cell) keeps the player's file, not the bench's bind
    asyncio.run(t.prepare(box, 1024, 768, 16, {}))
    ok, kept = bench.parse_keep_blob(box.files[sysdir + r"\User.ini" + bench.KEEP_SUFFIX])
    assert ok and kept == user

    monkeypatch.syspath_prepend(str(REPO / "scripts" / "benchmarks"))
    import v56k_diag
    async def gone(b, image):
        return False
    async def no_sleep(s):
        return None
    monkeypatch.setattr(v56k_diag, "process_alive", gone)
    monkeypatch.setattr(bench.asyncio, "sleep", no_sleep)
    box.calls.clear()
    asyncio.run(t.start(box))
    assert [c[1] for c in box.calls if c[0] == "text"] == [rf"LAUNCH {sysdir}\V56KBENCH.BAT", "UIKEY F10"]
    assert t.closed_itself is True
    # after the cell: the player's User.ini byte for byte, the exec file and both keep files gone
    assert asyncio.run(t.cleanup(box))
    assert box.files[sysdir + r"\User.ini"] == user
    assert sysdir + r"\V56KTD.TXT" not in box.files
    assert not [f for f in box.files if f.endswith(bench.KEEP_SUFFIX)]

    # F10 that does not close the game: pressed twice, then the row says so
    async def alive(b, image):
        return True
    monkeypatch.setattr(v56k_diag, "process_alive", alive)
    box.calls.clear()
    asyncio.run(t.start(box))
    assert [c[1] for c in box.calls if c[0] == "text"].count("UIKEY F10") == 2
    assert t.closed_itself is False
    assert "F10 (Exit) did not close the game" in t.parse(raw)["notes"]


# --- a UE1 ini the game saved as UTF-16 (2026-12-20, .124) -------------------------------------

class _BytesBox:
    def __init__(self, files):
        self.files = dict(files)
    async def download(self, path):
        return self.files.get(path)
    async def upload(self, path, data):
        self.files[path] = bytes(data)


def _latin1_merge(raw):
    """What the bench (and the favourites agent) did to such a file before the fix."""
    return ("\n".join(raw.decode("latin-1").splitlines()) + "\n").replace("\n", "\r\n").encode("latin-1")


def test_a_ue1_ini_the_game_saved_as_utf16_is_patched_as_utf16(bench):
    """Unreal engine 1 saves an ini as UTF-16LE once it holds one non-ASCII character
    (.124, 2026-12-20: latin-1 server names in Unreal.ini were enough). Read as latin-1,
    every CR LF of that file splits in two, and Unreal Gold opened its first-run wizard
    instead of H8's benchmark. The patch keeps the game's codec. A file already damaged
    that way stops the cell, before anything is backed up or written."""
    import asyncio
    t = bench.TITLES["unrealgold"]("glide")
    save = ("[FirstRun]\r\nFirstRun=226\r\n\r\n"
            "[Engine.Engine]\r\nGameRenderDevice=D3DDrv.D3DRenderDevice\r\n\r\n"
            "[WinDrv.WindowsClient]\r\nFullscreenViewportX=1280\r\n\r\n"
            "[UBrowser.UBrowserFavoritesFact]\r\nFavoriteCount=1\r\n"
            "Favorites[0]=\xff Tom's\\1.2.3.4\\7778\\False\r\n")
    raw = b"\xff\xfe" + save.encode("utf-16-le")
    box = _BytesBox({t.ini: raw})
    asyncio.run(t._patch_ini(box, 1024, 768, 16))
    got = box.files[t.ini]
    assert got[:2] == b"\xff\xfe" and b"\r\n\x00\r\n\x00" not in got
    text = got[2:].decode("utf-16-le")
    assert "FirstRun=226" in text and "FullscreenViewportX=1024" in text
    assert "GameRenderDevice=GlideDrv.GlideRenderDevice" in text
    assert text.count("[WinDrv.WindowsClient]") == 1
    assert text.replace("\r\n", "").count("\n") == 0, "every line break is a CR LF pair"
    assert box.files[t.ini + ".v56kbak"] == raw, "the backup is the game's own bytes"

    broken = _latin1_merge(raw)
    assert b"\r\n\x00\r\n\x00" in broken, "the shape .124's Unreal.ini had"
    box2 = _BytesBox({t.ini: broken})
    with pytest.raises(bench.RetroProtocolError, match="not CR LF pairs"):
        asyncio.run(t._patch_ini(box2, 1024, 768, 16))
    assert box2.files == {t.ini: broken}, "nothing backed up, nothing written"


def test_ue1_key_binds_keep_a_utf16_user_ini_utf16(bench):
    """UT 436's F9/F10 binds: `.*$` used to swallow the CR of a CRLF line, which leaves a
    bare LF - harmless in ANSI, and a damaged file in UTF-16 - so the binds use
    [^\\r\\n]* like Deus Ex's, and the file goes back in its own codec."""
    import asyncio
    t = bench.UT99Bench("glide")
    ini = "[Engine.Input]\r\nF9=Shot\r\nF10=Cancel\r\nF11=Brightness\r\n"
    for raw in (ini.encode("latin-1"), b"\xff\xfe" + ini.encode("utf-16-le")):
        box = _BytesBox({t.user_ini: raw})
        asyncio.run(t._ensure_binds(box))
        text, codec = bench.cfgtext.decode(box.files[t.user_ini])
        assert (codec == bench.cfgtext.UTF16LE) == raw.startswith(b"\xff\xfe")
        assert f"F9=timedemo 1|demoplay {t.demo}\r\n" in text and "F10=Exit\r\n" in text
        assert bench.cfgtext.mixed(text, codec) is None
        assert text.replace("\r\n", "").count("\n") == 0


def test_cs16_and_the_ue1_titles_have_a_lane_that_stages_our_glide_beside_the_exe(bench):
    """2026-12-21: CS 1.6 (registered ICD -> glide3x.dll) and the UE1 Glide titles (system32
    glide2x.dll = g2on3 -> glide3x.dll) had no lane that put a candidate h5 Glide under them, so a
    Glide gate could only reach them by swapping system32. An ICD's glide3x.dll import resolves
    from the exe's own folder first, so `cs16:allours` stages it beside hl.exe. `<ue1>:<api>+ours`
    stages it in System\\ - but g2on3 has no such import (it loads by full path: FX_G2ON3_GLIDE3,
    else beside itself), so a GlideDrv cell reaches the staged file only through FX_G2ON3_GLIDE3,
    which the bench sets and then checks in g2on3's log (2026-12-22, test_v56k_bench_g2on3.py)."""
    cs = bench.TITLES["cs16"]("allours")
    assert cs.local_glide and cs.tid == "cs16:allours"
    assert bench.title_driver_paths(cs)[1] == rf"{cs.root}\glide3x.dll"
    plain = bench.TITLES["cs16"]()
    assert not plain.local_glide and plain.tid == "cs16"
    assert bench.title_driver_paths(plain)[1] == bench.VERSION_FILES["glide3x"]
    for key in ("ut99", "unrealgold", "deusex"):
        ours = bench.TITLES[key]("glide+ours")
        assert ours.local_glide, key
        assert ours.api == "glide", key                   # the render device is still GlideDrv
        assert ours.tid.endswith(":glide+ours"), (key, ours.tid)
        assert "GlideDrv" in ours.engine, key
        assert bench.title_driver_paths(ours)[1] == rf"{ours.root}\System\glide3x.dll", key
        stock = bench.TITLES[key]("glide")
        assert not stock.local_glide and stock.tid.endswith(":glide"), key
        assert bench.title_driver_paths(stock)[1] == bench.VERSION_FILES["glide3x"], key


def test_every_ue1_and_cs16_prepare_stages_or_clears_the_local_glide(bench):
    """A lane that stages a game-local Glide must also be the thing that removes a stray one: every
    prepare() of these titles starts by staging (want=True) or deleting (want=False) System\\glide3x.dll
    (CS 1.6: beside hl.exe) - the same rule the id Tech titles follow."""
    import inspect
    for cls in (bench.Unreal1, bench.UnrealGoldFlyby, bench.DeusExIntro, bench.UT99Bench):
        src = inspect.getsource(cls.prepare)
        assert "_stage_glide(box)" in src, cls.__name__
    assert "_stage_local_glide(box, self.local_glide_dir, self.local_glide)" in inspect.getsource(bench.CS16.identify)


def test_serious_sam_takes_a_cvar_into_its_script_for_the_refresh_it_cannot_set(bench):
    """2026-12-28, .124 (perf_1228/matrix_gaps): TSE at 1600x1200x16 and 1280x1024x16 asked the
    driver for the launcher's persisted 100 Hz (gap_iRefreshRate = FR_SE1HZ), got
    DISP_CHANGE_BADMODE and ran its 640x480 recovery mode, which verify_mode refuses
    (wrong-mode). A cell can now state the rate: --cvar gap_iRefreshRate=0 becomes one more line
    of the run's own +script (it runs after Game_startup.ini, so it wins), tagged on the row."""
    t = bench.TITLES["serioussam2"]()
    assert t.takes_cvars
    assert "gap_iRefreshRate" not in t.bench_cfg(1600, 1200, 16)          # no knob: the box's own rate
    t.cvars = {"gap_iRefreshRate": "0"}
    lines = t.bench_cfg(1600, 1200, 16).split("\r\n")
    assert "gap_iRefreshRate=0;" in lines
    assert lines.index("gap_iRefreshRate=0;") > lines.index("sam_iScreenSizeJ=1200;")
    assert bench.knob_tag({}, {}, t.cvars, t) == "[cvar gap_iRefreshRate=0]"   # on the row and the resume key
    t.cvars = {"gap_iRefreshRate": "0; Quit()"}                               # a script line, not a value
    with pytest.raises(SystemExit):
        t.bench_cfg(1600, 1200, 16)
    # the recovery mode it fell back to is still refused, never a number
    raw = ("  Starting display mode: 1600x1200x16 (fullscreen)\nCDS error: DISP_CHANGE_BADMODE\n"
           "Requested display mode could not be set!\n  Starting display mode: 640x480xdesktop (fullscreen)\n")
    assert t.verify_mode(raw, 1600, 1200, 16)
