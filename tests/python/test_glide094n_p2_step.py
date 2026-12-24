"""The h5 Glide 094n shadow-FIFO P2 step on .124 (clean-room lane, OUR h5 Glide 3; 2026-12-24): its tools, host only.

voodoo-cleanroom/vcr-kmd/evidence/perf_1224/glide094n_p2/ is an UNARMED measurement step: run_gate.sh does
nothing until a READY file exists in its folder. This checks, with no box contact:
  * run_gate.sh parses, and without READY says UNARMED and exits 0 before any box step (skipped - loudly - when a
    READY file is there, because then the script would really run);
  * the dry run (DRY_RUN=1: every round planned by v56k_aa_round.py --dry-run, every local tool under guard.py,
    which refuses any socket or child process) ends DRY RUN OK;
  * the cells files are mkcells.py's, and every cell's arm and log path is right (sfstep.py files);
  * sfstep.py's selftest: every verdict on the TRUE glue's v2 lines (golden_lines.txt, kept current by
    test_h5_shadowglue_p2.py) and synthetic rows - each judge rule broken in turn must fail, the right input pass;
  * results/predictions.json is predict_p2.py's over the COMMITTED shadowsim2.py (md5), its `sim` arm reproduces
    the re-calibration's own packet-bounded P2 numbers for RtCW (central +5.93 %, the five NO-GO calibrations
    +0.6 to +1.2 %), and predictions.txt is the text of that json.
Recomputing the predictions takes about a minute and needs the archived FIFOSTAT traces: `predict_p2.py --check`.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STEP = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1224/glide094n_p2"
SIM2 = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1224/shadowsim2"


def _py(*args, timeout=300, cwd=None):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, timeout=timeout, cwd=cwd, env=env)


def test_run_gate_parses():
    r = subprocess.run(["bash", "-n", str(STEP / "run_gate.sh")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_unarmed_without_ready():
    if (STEP / "READY").exists():
        pytest.skip("a READY file is in the step's folder: run_gate.sh would RUN - the unarmed check was NOT made")
    r = subprocess.run(["bash", str(STEP / "run_gate.sh")], capture_output=True, text=True, timeout=60,
                       env={k: v for k, v in os.environ.items() if k != "DRY_RUN"})
    assert r.returncode == 0 and r.stdout.startswith("UNARMED:"), r.stdout + r.stderr
    assert "!!!" not in r.stdout and "start " not in r.stdout


def test_ready_is_checked_before_the_box():
    """the READY test sits before the first box step (box_state.py) in the script's text; and (review 2026-12-24) the
    hold - a host file that exits 3 on another job's hold - comes before every box contact, each early stop before the
    EXIT trap releasing it"""
    t = (STEP / "run_gate.sh").read_text()
    i = t.index('[ ! -f "$E/READY" ]')
    hold = t.index('python3 $GB hold --by "$HOLDBY" 240')
    assert i < hold < t.index("python3 $TG/box_state.py --glide")
    assert hold < t.index("python3 $K/local_glides.py") and hold < t.index("python3 $PB running")
    rel = t.index("trap 'python3 $GB release --by \"$HOLDBY\"", hold)
    assert rel < t.index("python3 $TG/box_state.py --glide"), "the hold's own EXIT trap must precede the first box step"
    pre_trap = t[rel:t.index("trap 'restore;")]
    assert pre_trap.count("early_stop;") + pre_trap.count("    early_stop\n") == 3, pre_trap
    assert (STEP / ".gitignore").read_text().count("READY") == 1


def test_dry_run(tmp_path):
    if not (STEP / "glide3x_h5_094n_p2_c_415b3dda.dll").exists():
        pytest.skip("the P2 DLL is not staged in the step folder (it is not committed) - the dry run was NOT made")
    env = dict(os.environ, DRY_RUN="1", DRY_OUT=str(tmp_path / "out"), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run(["bash", str(STEP / "run_gate.sh")], capture_output=True, text=True, timeout=900, env=env)
    assert r.returncode == 0 and "DRY RUN OK: 4 of 4 rounds planned" in r.stdout, r.stdout[-3000:] + r.stderr[-2000:]
    assert r.stdout.count("\nshot shot_quake2_") == 6


def test_cells():
    assert _py(str(STEP / "mkcells.py"), "--check").returncode == 0
    files = sorted(str(p) for p in STEP.glob("cells_*.json")) + [str(STEP / "shots.json")]
    r = _py(str(STEP / "sfstep.py"), "files", *files)
    assert r.returncode == 0, r.stdout
    cells = {c[0]: c for f in STEP.glob("cells_*.json") for c in json.loads(f.read_text())}
    arms = {n: c[4][c[4].index("--env") + 1] for n, c in cells.items()}
    assert sum(1 for n in cells if n.startswith("rt16_m1_")) == 5 and sum(1 for n in cells if n.startswith("rt16_m0_")) == 5
    assert sum(1 for n in cells if n.startswith("q3_16_m1_")) == 3 and sum(1 for n in cells if n.startswith("tse_m1_")) == 3
    assert sum(1 for n in cells if n.startswith("ug_m1_")) == 2
    # Unreal Gold's two arms carry the same knobs; no other title passes one
    for n, c in cells.items():
        knobs = [x for x in c[4] if x.startswith("FX_GLIDE_SHADOWFIFO_") and not x.startswith("FX_GLIDE_SHADOWFIFO_LOG")]
        assert knobs == (["FX_GLIDE_SHADOWFIFO_ALIAS=0", "FX_GLIDE_SHADOWFIFO_CAP=0x40000"] if n.startswith("ug") else []), n
    assert all(v in ("FX_GLIDE_SHADOWFIFO=0", "FX_GLIDE_SHADOWFIFO=1") or v.startswith(("FX_GLIDE_STATS", "FX_GLIDE_SHADOWFIFO_ALIAS"))
               for v in arms.values()), arms


def test_sfstep_selftest():
    if not (STEP / "golden_lines.txt").exists():
        pytest.fail("golden_lines.txt is missing: python3 tests/python/test_h5_shadowglue_p2.py --golden")
    r = _py(str(STEP / "sfstep.py"), "selftest")
    assert r.returncode == 0 and "SELFTEST: 62 ok, 0 FAIL" in r.stdout, r.stdout[-3000:]


def _load_predict():
    spec = importlib.util.spec_from_file_location("predict_p2_t", STEP / "predict_p2.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_predictions_are_the_committed_simulator():
    import hashlib
    p = json.loads((STEP / "results/predictions.json").read_text())
    assert p["shadowsim2_md5"] == hashlib.md5((SIM2 / "shadowsim2.py").read_bytes()).hexdigest()
    assert p["shadowsim2_json_md5"] == hashlib.md5((SIM2 / "results/shadowsim2.json").read_bytes()).hexdigest()
    d = json.loads((SIM2 / "results/shadowsim2.json").read_text())
    pb = d["decision"]["packet_bounded"]
    assert p["calibrations"][0] == "A" and set(p["calibrations"]) == set(pb["within_tol"])
    rt = p["summary"]["rt"]
    # the `sim` arm IS the re-calibration's packet-bounded P2 (its README: central +5.9 %, NO-GO +0.6 to +1.2 %)
    assert abs(rt["sim"]["central_pct"] - pb["central_P2_pct"]) < 1e-6, (rt["sim"], pb["central_P2_pct"])
    assert 0.5 < rt["sim"]["nogo_range_pct"][0] < 0.7 and 1.1 < rt["sim"]["nogo_range_pct"][1] < 1.3
    for key in ("rt", "q3", "tse", "ut"):
        for arm, s in p["summary"][key].items():
            sp = s["central_split"]
            assert abs(sp["site_pct"] + sp["forced_pct"] + sp["sync_pct"] - 100.0) < 1e-6, (key, arm, sp)
            assert s["within_range_pct"][0] <= s["central_pct"] <= s["within_range_pct"][1], (key, arm)
    assert set(p["summary"]["ut"]) == {"sim", "built", "built_ug"}
    # review 2026-12-24: RtCW at the as-built cost - each dearer copy call costs the central prediction, monotonically
    costs = ("built_cost_c100", "built_cost_c200", "built_cost_c300")
    assert set(rt) == {"sim", "built", "built_cost_c200_s60", *costs}, set(rt)
    cen = [rt["built"]["central_pct"]] + [rt[a]["central_pct"] for a in costs]
    assert cen == sorted(cen, reverse=True) and cen[0] > cen[-1], cen
    assert rt["built_cost_c200_s60"]["central_pct"] <= rt["built_cost_c200"]["central_pct"]
    assert (STEP / "results/predictions.txt").read_text() == _load_predict().text_of(p)


def test_predict_p2_edits_still_fit_the_simulator():
    """the as-built arm is shadowsim2.py with two exact edits; each must occur once in the committed file"""
    m = _load_predict()
    text = (SIM2 / "shadowsim2.py").read_text()
    for old, _new in m.BUILT_EDITS:
        assert text.count(old) == 1, old[:80]
