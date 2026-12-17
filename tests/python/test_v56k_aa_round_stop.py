"""v56k_aa_round.py stops after a failed cell (2026-12-16, second review of the
asm Glide A/B; bench tooling, no hardware).

The round never read v56k_bench's exit status. When a cell's v56k_bench said
"THE BOARD IS WEDGED - Glide will not initialise at all ... Reboot the box" and
exited 4, the round launched every remaining cell anyway - each one a fullscreen
mode switch and a grGlideInit on a VSA-100 just called wedged - and returned 0.
Shown offline by the review on the asm A/B's own cells file: the first asm cell
wedges, 15 more cells run (8 on the asm DLL), exit 0. A wedge one safe-reboot
would have cleared can become a frozen box that needs its power cut.

Now (v56k_aa_round.cell_failure / stops_round, CELL_FAILED_RC = 10):
  * THE BOARD IS WEDGED stops the round ALWAYS - continuing can only fail again
    on a board that will not initialise;
  * --stop-on-cell-failure (run_ab.sh passes it) stops it after ANY failed cell:
    a non-zero v56k_bench exit, a timeout, no fps;
  * without the flag an ordinary failed cell still does not stop an AA round
    (the AA rounds' behaviour is unchanged there).

The round runs here for real - its amain, its cells file, a REAL subprocess per
cell - against a stub v56k_bench.py in a temporary directory (the round's HERE),
with every agent call replaced: alive/read_diag/procs/glide_class_key/save_ring
answer from the test, and cmd/text/reboot RAISE, so nothing can reach a box
(the host is TEST-NET 192.0.2.1 besides).

On the 094g integration (worktree-glide094, 2026-12-16) the round also carries
the Quincunx track's --aaf work: its preflight reads every key a FX_GLIDE_AA_*
value - or a stored FX_GLIDE_OSD* / FX_GLIDE_NO_CPU_EXTENSIONS - could hide in
(read_aaf, through `text`, which raises here: every key would read UNREADABLE
and the preflight would refuse), and amain reads --attended / --filter-proven /
--no-trace / --remove-aaf-leftovers. So read_aaf answers from the test too - a
clean box, every key "Cannot open key", unless a test plants a value - and the
namespace carries those four, off.
"""
import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
BENCH = REPO / "scripts" / "benchmarks"
CELLS_AB = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1216" / "asmglide" / "cells_ab_quake.json"

STUB_BENCH = r'''
import json, os, sys, time
from pathlib import Path
argv = sys.argv[1:]
name = Path(argv[argv.index("--outdir") + 1]).name
plan = json.loads(Path(__file__).with_name("plan.json").read_text())
with open(Path(__file__).with_name("launched.log"), "a") as f:
    f.write(name + "\n")
rc, text, sleep = plan.get(name, [0, "-> 100.0 fps", 0])
if sleep:
    time.sleep(sleep)
print("[12:00:00] [1/1]")
print(text)
sys.exit(rc)
'''

WEDGED_OUT = ("[12:00:00]     !! status=process-exited\n"
              "[12:00:01] THE BOARD IS WEDGED - Glide will not initialise at all.\n"
              "[12:00:01]   Every later cell would fail for this reason and be blamed on its own config, "
              "so stopping here.\n[12:00:01]   Reboot the box, then re-run to resume.")


def _load():
    spec = importlib.util.spec_from_file_location("v56k_aa_round_stop_t", BENCH / "v56k_aa_round.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def rnd(tmp_path, monkeypatch):
    """the round module with a stub v56k_bench.py beside a plan, and no way to reach a box"""
    R = _load()
    stub = tmp_path / "bench"
    stub.mkdir()
    (stub / "v56k_bench.py").write_text(STUB_BENCH)
    (stub / "plan.json").write_text("{}")
    monkeypatch.setattr(R, "HERE", stub)
    calls = {"ring": 0}

    async def alive(ip, tries=3):
        return True

    async def read_diag(ip):
        return {"SliAALive": 0}

    async def procs(ip):
        return ["explorer.exe"]

    async def class_key(ip):
        return r"SYSTEM\fake\Settings\Glide"

    async def save_ring(ip, outdir, tag):
        calls["ring"] += 1
        return 0

    async def no_network(*a, **k):
        raise AssertionError(f"the test reached for the box: {a!r}")

    def no_reboot(*a, **k):
        raise AssertionError("the test reached for safe-reboot")

    planted = {}                    # {(root, path): {name: data}} - a test may plant a stored value

    async def read_aaf(ip, class_key):
        keys = R.AAF_KEYS + (("HKLM", class_key),)
        return {k: dict(planted[k]) if k in planted else R.AAF_KEY_ABSENT for k in keys}

    for n, f in (("alive", alive), ("read_diag", read_diag), ("procs", procs),
                 ("glide_class_key", class_key), ("save_ring", save_ring), ("read_aaf", read_aaf),
                 ("cmd", no_network), ("text", no_network), ("reboot", no_reboot)):
        monkeypatch.setattr(R, n, f)
    R._t_stub, R._t_calls, R._t_planted = stub, calls, planted
    return R


def _round(R, tmp_path, plan, stop_on_cell_failure=False, cell_timeout=600):
    (R._t_stub / "plan.json").write_text(json.dumps(plan))
    (R._t_stub / "launched.log").write_text("")
    out = tmp_path / "round"
    a = types.SimpleNamespace(outdir=str(out), cfg=5, cells_file=str(CELLS_AB), only=[], host="192.0.2.1",
                              dry_run=False, no_reboot=True, settle=0, cell_timeout=cell_timeout,
                              no_shots=True, shots_games=None, shots_env=[], shots_res=None,
                              stop_on_cell_failure=stop_on_cell_failure,
                              attended=False, filter_proven=False, no_trace=False, remove_aaf_leftovers=False)
    rc = asyncio.run(R.amain(a))
    launched = (R._t_stub / "launched.log").read_text().split()
    rec = json.loads((out / "round.json").read_text())
    return rc, launched, rec


def _names():
    return [c[0] for c in json.loads(CELLS_AB.read_text())]


@pytest.mark.parametrize("flag", [False, True])
def test_a_wedged_board_stops_the_round_after_that_cell(rnd, tmp_path, flag):
    """the review's case: the first asm cell's v56k_bench says THE BOARD IS WEDGED
    and exits 4 - nothing after it may launch, with or without the flag"""
    names = _names()
    rc, launched, rec = _round(rnd, tmp_path, {"q3_x86_640": [4, WEDGED_OUT, 0]}, stop_on_cell_failure=flag)
    assert rc == rnd.CELL_FAILED_RC == 10
    assert launched == names[:names.index("q3_x86_640") + 1], launched
    assert "q3_x86_640 failed" in rec["stopped"] and "WEDGED" in rec["stopped"], rec["stopped"]
    assert rec["cells"][-1]["name"] == "q3_x86_640" and rec["cells"][-1]["bench_rc"] == 4
    assert rnd._t_calls["ring"] == 1 and rec.get("finished")          # the round's finally still ran


@pytest.mark.parametrize("plan,why", [
    ({"q2_c_640": [3, "AGENT IS NOT ANSWERING - stopping the campaign here.", 0]}, "v56k_bench exit 3"),
    ({"q2_c_640": [0, "[12:00:00]    no result line", 0]}, "no fps"),
    ({"q2_c_640": [5, "-> 140.0 fps\n!! INI KNOBS NOT RESTORED", 0]}, "v56k_bench exit 5"),
])
def test_stop_on_cell_failure_stops_after_any_failed_cell(rnd, tmp_path, plan, why):
    names = _names()
    rc, launched, rec = _round(rnd, tmp_path, plan, stop_on_cell_failure=True)
    assert rc == 10, rec
    assert launched == names[:names.index("q2_c_640") + 1], launched
    assert rec["stopped"] == f"q2_c_640 failed: {why}", rec["stopped"]


def test_stop_on_cell_failure_stops_after_a_timed_out_cell(rnd, tmp_path):
    """a cell the round had to kill (subprocess timeout): rc None, a failure"""
    names = _names()
    rc, launched, rec = _round(rnd, tmp_path, {"q3_warm": [0, "-> 100.0 fps", 60]},
                               stop_on_cell_failure=True, cell_timeout=3)
    # (on a loaded host the stub may be killed before it logs its own launch)
    assert rc == 10 and launched in ([], names[:1]) and len(rec["cells"]) == 1, (rc, launched)
    assert rec["stopped"] == "q3_warm failed: the cell timed out"
    assert rec["cells"][0]["bench_rc"] is None


def test_without_the_flag_an_ordinary_failed_cell_does_not_stop_an_aa_round(rnd, tmp_path):
    """the AA rounds keep their behaviour for a cell that merely failed (no wedge)"""
    rc, launched, rec = _round(rnd, tmp_path, {"q2_c_640": [3, "AGENT IS NOT ANSWERING", 0],
                                               "q2_c_640_b": [0, "no result", 0]})
    assert rc == 0 and launched == _names(), (rc, launched)
    assert rec["stopped"] is None
    assert [c["bench_rc"] for c in rec["cells"] if c["name"] in ("q2_c_640", "q2_c_640_b")] == [3, 0]


def test_a_clean_round_runs_every_cell(rnd, tmp_path):
    rc, launched, rec = _round(rnd, tmp_path, {}, stop_on_cell_failure=True)
    assert rc == 0 and launched == _names() and rec["stopped"] is None
    assert all(c["fps"] == 100.0 and c["bench_rc"] == 0 for c in rec["cells"])
    assert rec["glide_switches_stored_before"] == []


@pytest.mark.parametrize("root,path,name,data", [
    ("HKLM", None, "FX_GLIDE_OSD", "fps"),                            # the overlay in every cell
    ("HKCU", "Environment", "fx_glide_no_cpu_extensions", "1"),       # the asm arm's 3DNow! off
    ("HKCU", None, "FX_GLIDE_OSD_POS", "br"),
])
def test_a_stored_glide_switch_stops_the_round_at_its_preflight(rnd, tmp_path, root, path, name, data):
    """the 094g integration (2026-12-16): one DLL reads the overlay's switches and the asm
    build's CPU dispatch beside the AA filters', through the same hwcGetenv - a STORED value
    of any reaches every cell of the round on no row (the A/B's C arm would draw the panel,
    the old DLL would not; the asm arm would run without 3DNow!). The preflight refuses it,
    nothing is armed and NO cell launches; the round never deletes it."""
    key = (root, path or rnd.GLIDE_SVC_KEY)
    rnd._t_planted[key] = {name: data, "SSTH3_SLI_AA_CONFIGURATION": "5"}
    rc, launched, rec = _round(rnd, tmp_path, {}, stop_on_cell_failure=True)
    assert rc == 4 and launched == [], (rc, launched)
    assert rec["stopped"].startswith("preflight: ") and f"{name}={data!r} is stored in {key[0]}\\{key[1]}" \
        in rec["stopped"], rec["stopped"]
    assert rec["glide_switches_stored_before"] == [f"{key[0]}\\{key[1]}:{name}={data}"]
    assert "arm" not in rec and rec["cells"] == []
    assert rnd._t_planted[key][name] == data                          # refused, never deleted


def test_the_plain_x86_cells_run_last(rnd, tmp_path):
    """the plain-x86 path (no CPU extension: _trisetup_Default_*, x87 LFB copies) has
    never run on silicon: its cells come after everything else, so a failure there
    costs no other cell"""
    names = _names()
    noext = [n for n in names if "noext" in n]
    assert noext and names[-len(noext):] == noext, names
    rc, launched, _ = _round(rnd, tmp_path, {noext[0]: [4, WEDGED_OUT, 0]}, stop_on_cell_failure=True)
    assert rc == 10 and launched == names[:names.index(noext[0]) + 1]


def test_cell_failure_decisions(rnd):
    R = rnd
    assert R.cell_failure(0, "-> 99.1 fps", 99.1) is None
    assert R.cell_failure(4, WEDGED_OUT, None).startswith("v56k_bench: THE BOARD IS WEDGED")
    assert R.cell_failure(0, WEDGED_OUT, 50.0).startswith("v56k_bench: THE BOARD IS WEDGED")
    assert R.cell_failure(None, "", None) == "the cell timed out"
    assert R.cell_failure(2, "REFUSING", None) == "v56k_bench exit 2"
    assert R.cell_failure(0, "", None) == "no fps"
    assert R.stops_round("v56k_bench exit 3", "x", False) is False
    assert R.stops_round("v56k_bench exit 3", "x", True) is True
    assert R.stops_round("v56k_bench: THE BOARD IS WEDGED", WEDGED_OUT, False) is True
    assert R.stops_round(None, WEDGED_OUT, True) is False


def test_the_wedge_text_is_v56k_benchs_own_and_the_flag_is_an_option(rnd, monkeypatch, capsys):
    """the string the round keys on is the one v56k_bench prints before its exit 4,
    and --stop-on-cell-failure is a real option of the round's command line (its
    own parser, in process, --help: it exits before anything is sent)"""
    bench = (BENCH / "v56k_bench.py").read_text()
    assert 'log("THE BOARD IS WEDGED - Glide will not initialise at all.")' in bench
    i = bench.index('log("THE BOARD IS WEDGED')
    assert "return 4" in bench[i:i + 800]
    monkeypatch.setattr(sys, "argv", ["v56k_aa_round.py", "--help"])
    with pytest.raises(SystemExit) as e:
        rnd.main()
    assert e.value.code == 0 and "--stop-on-cell-failure" in capsys.readouterr().out


# --- an --aaf round, end to end (the 094g final review, 2026-12-16) ----------------------------------- #
# The round judged an AAF cell's C:\glideaa.log, but only "BOARD STATE CHANGED" stopped it: an open
# whose read-back mismatched and rolled back clean (no banner), a close-time restore the chip did
# not take, a failed resume - each left the next cell (a new process, the same scaler writes) to run,
# and the round exited 0 when any other cell went ACTIVE. And its screenshot phase ran six more
# filter-on Glide opens (640x480 among them, in no cell) that nothing judged. Here the round runs
# with --aaf (cfg 7, qx_sharp/qx_smooth, attended) against the stub bench, a stub v56k_shots.py and
# a box whose C:\glideaa.log is the Quincunx track's real round B/C log - edited, per launch, with
# the DLL's own failure strings.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aaf_q4_logs as Q4  # noqa: E402

STUB_SHOTS = r'''
import json, sys
from pathlib import Path
argv = sys.argv[1:]
out = Path(argv[argv.index("--outdir") + 1])
games, res = argv[argv.index("--games") + 1], argv[argv.index("--res") + 1]
here = Path(__file__).parent
with open(here / "shots_launched.log", "a") as f:
    f.write(" ".join(argv) + "\n")
for r in res.split(","):
    for g in games.split(","):
        tag = f"shot_{g}_{r}"
        with open(here / "events.log", "a") as f:
            f.write("launch " + tag + "\n")
        (here / "current.txt").write_text(tag)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{g}_{r}x32_cfg7_4chip-4xaa.png").write_bytes(b"\x89PNG fake")
print("1 capture(s)")
'''


@pytest.fixture
def aaf_rnd(rnd):
    """rnd, plus a box that answers an --aaf round: SliAA armed and disarmed, C:\\glideaa.log
    deleted (proven) before each launch and read after it - whatever logs.json names for the
    launch that ran last ("*" = any other) - and a stub v56k_shots.py"""
    R, stub = rnd, rnd._t_stub
    (stub / "v56k_shots.py").write_text(STUB_SHOTS)
    bench = (stub / "v56k_bench.py").read_text()
    if "current.txt" not in bench:            # the bench stub names the cell it ran, for the box
        bench = bench.replace('with open(Path(__file__).with_name("launched.log"), "a") as f:',
                              'Path(__file__).with_name("current.txt").write_text(name)\n'
                              'with open(Path(__file__).with_name("events.log"), "a") as e:\n'
                              '    e.write("launch " + name + "\\n")\n'
                              'with open(Path(__file__).with_name("launched.log"), "a") as f:')
        (stub / "v56k_bench.py").write_text(bench)

    def event(s):
        with open(stub / "events.log", "a") as f:
            f.write(s + "\n")

    async def set_dword(ip, key, name, value):
        return True, value

    async def delete_file(ip, path):
        event("delete " + path)
        if path == R.AAF_LOG:
            (stub / "current.txt").write_text("")
        return True

    async def probe_file(ip, path):
        event("probe " + path)
        cur = (stub / "current.txt").read_text().strip() if (stub / "current.txt").exists() else ""
        if path != R.AAF_LOG or not cur:
            return "absent", None
        logs = json.loads((stub / "logs.json").read_text())
        text = logs.get(cur, logs.get("*"))
        return ("absent", None) if text is None else ("present", text.encode("latin-1"))

    async def fetch_file(ip, path):
        return None

    async def disarm(ip, class_key, rec):
        rec["disarm"] = {"ok": True}

    for n, f in (("set_dword", set_dword), ("delete_file", delete_file), ("probe_file", probe_file),
                 ("fetch_file", fetch_file), ("disarm", disarm)):
        setattr(R, n, f)
    return R


def _aaf_round(R, tmp_path, logs, filt="qx_sharp", aaf_shots=False, no_shots=False, plan=None):
    stub = R._t_stub
    for f in ("launched.log", "shots_launched.log", "events.log", "current.txt"):
        (stub / f).write_text("")
    (stub / "plan.json").write_text(json.dumps(plan or {}))
    (stub / "logs.json").write_text(json.dumps(logs))
    out = tmp_path / "round"
    a = types.SimpleNamespace(outdir=str(out), cfg=7, cells_file=None, only=[], host="192.0.2.1",
                              dry_run=False, no_reboot=True, settle=0, cell_timeout=600,
                              no_shots=no_shots, shots_games=None, shots_env=[], shots_res=None,
                              stop_on_cell_failure=False, attended=True, filter_proven=False, no_trace=False,
                              remove_aaf_leftovers=False, aaf_shots=aaf_shots,
                              aaf_map={"FX_GLIDE_AA_FILTER": filt})
    rc = asyncio.run(R.amain(a))
    rec = json.loads((out / "round.json").read_text())
    read = lambda n: (stub / n).read_text().split("\n")              # noqa: E731
    return rc, [x for x in read("launched.log") if x], [x for x in read("shots_launched.log") if x], \
        [x for x in read("events.log") if x], rec


def _cells(R):
    return [c[0] for c in R.AAF_CELLS]


def test_a_clean_filter_round_passes_and_takes_no_screenshots(aaf_rnd, tmp_path):
    """every cell ACTIVE with a full close: exit 0; the screenshots are SKIPPED (said why), so no
    filter-on Glide open goes unjudged"""
    R = aaf_rnd
    rc, launched, shots, events, rec = _aaf_round(R, tmp_path, {"*": Q4.Q4_SHARP_800x32})
    assert rc == 0 and launched == _cells(R) and rec["stopped"] is None, (rc, launched, rec["stopped"])
    assert all(c["aaf"]["ok"] and c["aaf"]["close_proof"] for c in rec["cells"])
    assert shots == [] and rec["shots"] == {"skipped": R.AAF_SHOTS_SKIPPED}
    assert "aaf_cells_failed" not in rec
    # each cell: its log deleted before it ran and read after it
    for name in _cells(R):
        i = events.index("launch " + name)
        assert events[i - 1].startswith("delete ") and f"probe {R.AAF_LOG}" in events[i + 1:i + 3], events


@pytest.mark.parametrize("filt,edit,why", [
    ("qx_sharp", Q4.with_rollback_at_the_open, "open: chip3 feeder -> chip 2 point"),
    ("qx_smooth", lambda t: Q4.with_close_restore_mismatch(t, 3), "close: chip3 feeder -> chip 2 restored"),
    ("qx_sharp", Q4.with_resume_failed, "resume: FAILED"),
])
def test_a_register_failure_stops_the_round_at_that_cell(aaf_rnd, tmp_path, filt, edit, why):
    """the review's round 5/6 case: the second timed cell's log records a failure the DLL wrote no
    banner for - the round stops there (exit 8) and launches nothing more, though the other cells
    are ACTIVE. Before: every cell ran and the round exited 0."""
    R = aaf_rnd
    clean = Q4.Q4_SHARP_800x32 if filt == "qx_sharp" else Q4.Q4_SMOOTH_800x32
    bad = _cells(R)[1]
    rc, launched, shots, _, rec = _aaf_round(R, tmp_path, {"*": clean, bad: edit(clean)}, filt=filt)
    assert rc == 8 and launched == _cells(R)[:2], (rc, launched)
    assert rec["stopped"].startswith(f"AAF after {bad}: the Glide logged") and why in rec["stopped"], rec["stopped"]
    assert rec["cells"][1]["aaf"]["failures"] and not rec["cells"][1]["aaf"]["ok"]
    assert shots == [] and rec.get("finished")                     # the finally still ran (the disarm)


def test_a_cell_that_cannot_prove_its_close_fails_the_round_at_its_end(aaf_rnd, tmp_path):
    """qx_smooth: one cell's log lost chip 3's close lines (a log cut short) - no register failure,
    so the round goes on, but it may not end in exit 0: aaf_cells_failed names the cell"""
    R = aaf_rnd
    bad = _cells(R)[2]
    rc, launched, _, _, rec = _aaf_round(R, tmp_path, {"*": Q4.Q4_SMOOTH_800x32,
                                                       bad: Q4.drop_lines(Q4.Q4_SMOOTH_800x32, r"close: chip3 ")},
                                         filt="qx_smooth")
    assert launched == _cells(R) and rec["stopped"] is None, (launched, rec["stopped"])
    assert rc == 8 and rec["aaf_cells_failed"] == [bad], (rc, rec.get("aaf_cells_failed"))
    assert "close-time proof INCOMPLETE" in rec["cells"][2]["aaf"]["why"]


def test_aaf_shots_are_judged_one_launch_at_a_time_and_stop_on_a_changed_board(aaf_rnd, tmp_path):
    """--aaf-shots: one v56k_shots launch per game and resolution, each wrapped like a cell. The
    review's round 6 case: the first capture (Quake III 640x480, in no cell) logs BOARD STATE
    CHANGED - the round stops there: one capture launched, its log deleted before and read after"""
    R = aaf_rnd
    banner = Q4.Q4_SMOOTH_800x32.replace(
        "open: ACTIVE ", "rollback: !!! BOARD STATE CHANGED - an unfiltered chip did not read back what it "
        "held before the first write.\r\n2026-12-16 15:50:01.843 pid=1936 open: ACTIVE ", 1)
    rc, launched, shots, events, rec = _aaf_round(
        R, tmp_path, {"*": Q4.Q4_SMOOTH_800x32, "shot_quake3_640x480": banner}, filt="qx_smooth", aaf_shots=True)
    assert launched == _cells(R), launched
    assert rc == 8 and len(shots) == 1, (rc, shots)
    assert "--games quake3 --res 640x480" in shots[0] and "--env FX_GLIDE_AA_FILTER=qx_smooth" in shots[0], shots
    i = events.index("launch shot_quake3_640x480")
    assert events[i - 1].startswith("delete ") and f"probe {R.AAF_LOG}" in events[i + 1:i + 3], events
    assert rec["stopped"].startswith("AAF after shot_quake3_640x480: BOARD STATE CHANGED"), rec["stopped"]
    assert rec["shots"]["aaf"][0]["shot"] == "shot_quake3_640x480" and rec["shots"]["aaf"][0]["aaf"]["board_changed"]


def test_aaf_shots_clean_run_every_capture_once_each_judged(aaf_rnd, tmp_path):
    R = aaf_rnd
    rc, launched, shots, _, rec = _aaf_round(R, tmp_path, {"*": Q4.Q4_SHARP_800x32}, aaf_shots=True)
    want = [f"shot_{g}_{r}" for r in R.DEFAULT_SHOTS["res"].split(",") for g in R.DEFAULT_SHOTS["games"].split(",")]
    assert rc == 0 and [s["shot"] for s in rec["shots"]["aaf"]] == want, (rc, rec["shots"])
    assert len(shots) == len(want) and all(s["aaf"]["ok"] and s["files"] for s in rec["shots"]["aaf"])
    assert len(rec["shots"]["files"]) == len(want)


def test_a_shot_with_a_picture_and_no_log_stops_the_round(aaf_rnd, tmp_path):
    """a capture that produced its PNG while the AAF Glide wrote no log ran without the filter"""
    R = aaf_rnd
    rc, _, shots, _, rec = _aaf_round(R, tmp_path, {"*": Q4.Q4_SHARP_800x32, "shot_quake3_640x480": None},
                                      aaf_shots=True)
    assert rc == 8 and len(shots) == 1 and rec["stopped"].startswith("AAF after shot_quake3_640x480: NO C:"), \
        (rc, rec["stopped"])


def test_an_aaf_shot_that_says_not_applied_reaches_round_json(aaf_rnd, tmp_path):
    """panel 2.4.2's rule (master) on the --aaf-shots path too - the merge of worktree-glide094 with
    master, 2026-12-17: a capture whose v56k_shots said "!!! NOT APPLIED" shows the build's DEFAULT
    path for that name, so its line goes into round.json, per capture and once for the shots; the
    shots' environment is recorded, led by the round's --aaf switches"""
    R = aaf_rnd
    stub = R._t_stub / "v56k_shots.py"
    said = "!!! NOT APPLIED: FX_GLIDE_OSD is set (HKLM/x=fps), but every launch blanks it"
    stub.write_text(stub.read_text().replace('print("1 capture(s)")',
                                             f'print("[12:00:00]   {said}")\nprint("1 capture(s)")'))
    rc, _, shots, _, rec = _aaf_round(R, tmp_path, {"*": Q4.Q4_SHARP_800x32}, aaf_shots=True)
    assert rc == 0 and shots and rec["stopped"] is None, (rc, rec["stopped"])
    assert rec["shots"]["not_applied"] == [said], rec["shots"].get("not_applied")
    assert all(s["not_applied"] == [said] and s["aaf"]["ok"] for s in rec["shots"]["aaf"])
    assert rec["shots"]["env"]["FX_GLIDE_AA_FILTER"] == "qx_sharp" and rec["shots_env"] == rec["shots"]["env"]
    # a capture that says nothing carries no not_applied (the clean run above it)
    stub.write_text(stub.read_text().replace(f'print("[12:00:00]   {said}")\n', ""))
    rc, _, _, _, rec = _aaf_round(R, tmp_path, {"*": Q4.Q4_SHARP_800x32}, aaf_shots=True)
    assert rc == 0 and "not_applied" not in rec["shots"] and not any("not_applied" in s for s in rec["shots"]["aaf"])
