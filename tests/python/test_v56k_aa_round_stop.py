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
