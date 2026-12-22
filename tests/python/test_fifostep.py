"""fifostep.py and run_fifostat.sh - the FIFOSTAT measurement step on .124 (clean-room lane, 2026-12-22).

`voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat/` holds a queue step that runs OUR h5
Glide's measurement build (retro3dfx-094l-fifostat, FX_GLIDE_FIFOSTAT=<file>) beside RtCW, TSE,
Quake III, UT 436 and DOOM 3 on one clean cfg 5 boot, fetches the traces and models them with
fifosim.py. It is NOT armed by this test or by its author. What is pinned here, all offline:

* fifostep.py's selftest passes: every box chore (clear, fetch, unstage) against a simulated box
  with the agent's failure shapes (a DELETE that is refused, one that answers OK and leaves the
  file, a short download, an unlistable folder, a game still running, an unreadable PROCLIST), and
  check / loads / sim on synthetic traces - under a guard that refuses any socket or child process;
* the cells files: each title a warm-up, a traced and an untraced cell; the traced one names its
  own trace file under C:\\RETRO_AGENT\\cr, a <first>,<count> window and the buffer sizes; the UE1
  cells point g2on3 at the staged Glide; fifostep refuses a cell that writes anywhere else;
* the step's DRY run plans every round through v56k_aa_round's own --dry-run, for both box states,
  touches nothing in the evidence folder, and says so;
* the REAL path's control flow (python3 replaced by a logging stub: checks/flow_test.sh) - order,
  the EXIT trap after a failed or killed round, a signal stopping the round's whole process group
  (its game closed, never forced, before anything is fetched or unstaged), a step that will not
  stop leaving the box alone, the ICD per box state, the exit code; every signal the step traps
  (INT TERM HUP QUIT USR1 USR2 ALRM PIPE XCPU XFSZ VTALRM PROF) stopping it during a round and
  ignored while the box is put back, the log's reader going away (a real pipe), and a put-back cut
  short by an error in its own code (an unbound variable under set -u, in a test-only copy: the
  EXIT trap puts the box back itself, from the start);
* the script never writes a READY file: arming is the coordinator's decision.

FIFOSTEP_DIR overrides the folder (the mutation check runs these tests against planted faults);
FIFOSTEP_SCRIPT overrides run_fifostat.sh alone. Nothing here talks to a network or a fleet box.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat"
DIR = Path(os.environ.get("FIFOSTEP_DIR") or EV)
STEP = DIR / "fifostep.py"
SCRIPT = Path(os.environ.get("FIFOSTEP_SCRIPT") or DIR / "run_fifostat.sh")
GUARD = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094j_copyplan/checks/guard.py"
TITLES = {"rt": "rtcw:allours", "tse": "serioussam2:opengl-speed+ours", "q3": "quake3:allours",
          "ut": "ut99:glide+ours", "d3": "doom3:allours"}
UT_STAGED = r"C:\Games\UnrealTournament436\System\glide3x.dll"
GUARD_OK = "GUARD: nothing tried to leave the process (rc 0)"

pytestmark = pytest.mark.skipif(not STEP.is_file(), reason=f"{STEP} is not there")

# The step refuses to plan without the DLL it stages, and DLLs are never committed: in a clean
# checkout (the push worktree, a fresh clone) the dry run and the flow test cannot run. They skip
# LOUDLY there; a DLL that is present but wrong still fails them, because then the step is broken.
FIFOSTAT_DLL = DIR / "glide3x_h5_094l_fifostat_c_448c4535.dll"


def _need_the_dll():
    if not FIFOSTAT_DLL.is_file():
        pytest.skip(f"{FIFOSTAT_DLL.name} is not in this checkout (DLLs are never committed): "
                    "the step's dry run and flow test were NOT run here")


def guarded(*args):
    return subprocess.run([sys.executable, str(GUARD), str(STEP), *map(str, args)], capture_output=True,
                          text=True, timeout=300, cwd=str(ROOT), env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))


def cells_files():
    return [DIR / f"cells_{t}.json" for t in TITLES]


def env_of(extra):
    out = {}
    for i, x in enumerate(extra):
        if x == "--env":
            k, _, v = extra[i + 1].partition("=")
            out[k] = v
    return out


def untraced_args(cell):
    """a cell's arguments without the FX_GLIDE_FIFOSTAT* pairs, its own name replaced by CELL"""
    extra, out, i = cell[4], [], 0
    while i < len(extra):
        if extra[i] == "--env" and extra[i + 1].startswith("FX_GLIDE_FIFOSTAT"):
            i += 2
            continue
        out.append(extra[i].replace(cell[0], "CELL"))
        i += 1
    return out


def test_the_selftest_passes_every_case_and_leaves_the_process_never():
    r = guarded("selftest")
    m = re.search(r"SELFTEST: all (\d+) cases pass", r.stdout)
    assert r.returncode == 0 and m, r.stdout[-2000:] + r.stderr[-500:]
    # 56 since the review (094l): the close command, the exact v2 build, the window copy's write
    assert int(m.group(1)) >= 56
    assert not [l for l in r.stdout.splitlines() if l.lstrip().startswith("FAIL")]
    assert GUARD_OK in r.stderr


def test_each_title_is_a_warm_up_a_traced_and_an_untraced_cell():
    for t, tid in TITLES.items():
        cells = json.loads((DIR / f"cells_{t}.json").read_text())
        assert [c[0] for c in cells] == [f"{t}_warm", f"{t}_fs", f"{t}_t"], t
        assert {c[1] for c in cells} == {tid}, t
        assert len({(c[2], c[3]) for c in cells}) == 1, f"{t}: one mode for all three cells"
        # the three cells are the same run but for the trace's variables and their own file names
        assert len({json.dumps(untraced_args(c)) for c in cells}) == 1, t
        for c in (cells[0], cells[2]):
            assert not [k for k in env_of(c[4]) if k.startswith("FX_GLIDE_FIFOSTAT")], c[0]
        e = env_of(cells[1][4])
        assert e["FX_GLIDE_FIFOSTAT"] == rf"C:\RETRO_AGENT\cr\fifostat_{t}_fs.bin"
        assert re.fullmatch(r"\d+,\d+", e["FX_GLIDE_FIFOSTAT_FRAMES"]), e
        assert e["FX_GLIDE_FIFOSTAT_MAX"] == "1048576" and e["FX_GLIDE_FIFOSTAT_EVCAP"] == "8192"
        if t == "ut":
            for c in cells:
                ec = env_of(c[4])
                assert ec["FX_G2ON3_GLIDE3"] == UT_STAGED, c[0]
                assert ec["FX_G2ON3_LOG"] == rf"C:\RETRO_AGENT\cr\g2on3_fs_{c[0]}.log", c[0]


def test_fifostep_reads_the_cells_files_as_the_step_will():
    r = guarded("files", *cells_files())
    assert r.returncode == 0, r.stdout + r.stderr
    assert "15 cell(s), 5 traced" in r.stdout
    for t in TITLES:
        assert rf"trace C:\RETRO_AGENT\cr\fifostat_{t}_fs.bin window" in r.stdout, t
    assert GUARD_OK in r.stderr


@pytest.mark.parametrize("bad", [
    {"FX_GLIDE_FIFOSTAT": r"C:\WINDOWS\fifostat_rt_fs.bin"},
    {"FX_GLIDE_FIFOSTAT": r"C:\RETRO_AGENT\cr\fifostat_rt_t.bin"},
    {"FX_GLIDE_FIFOSTAT_FRAMES": "150"},
])
def test_a_cell_that_writes_where_the_step_does_not_look_is_refused(tmp_path, bad):
    cells = json.loads((DIR / "cells_rt.json").read_text())
    e = env_of(cells[1][4])
    e.update(bad)
    cells[1][4] = [x for k, v in e.items() for x in ("--env", f"{k}={v}")]
    f = tmp_path / "cells_bad.json"
    f.write_text(json.dumps(cells))
    r = guarded("files", f)
    assert r.returncode == 2 and "!!!" in r.stdout, r.stdout + r.stderr


def test_a_ue1_cell_that_lets_g2on3_load_system32s_glide_is_refused(tmp_path):
    cells = json.loads((DIR / "cells_ut.json").read_text())
    cells[1][4] = [x.replace(UT_STAGED, r"C:\WINDOWS\system32\glide3x.dll") for x in cells[1][4]]
    f = tmp_path / "cells_bad.json"
    f.write_text(json.dumps(cells))
    r = guarded("files", f)
    assert r.returncode == 2, r.stdout + r.stderr


def listing(d):
    return sorted(str(p.relative_to(d)) for p in d.rglob("*"))


@pytest.mark.parametrize("state, icd", [("0100", "opengl32_retail_v0.1.100.dll (aa5b20e2)"),
                                        ("0104", "opengl32_retail_v0.1.104.dll (c8a1f86d)")])
def test_the_dry_run_plans_every_round_and_touches_nothing(tmp_path, state, icd):
    _need_the_dll()
    before = listing(DIR)
    r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True, timeout=600, cwd=str(ROOT),
                       env=dict(os.environ, DRY_RUN="1", DRY_STATE=state, DRY_OUT=str(tmp_path / "dry"),
                                PYTHONDONTWRITEBYTECODE="1"))
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-3000:]
    assert "DRY RESULT: every step planned, nothing talked to the box" in out
    for t in TITLES:
        assert f"DRY round_{t}: plan ok - 3 bench runs = 3 cells, nothing left the process" in out, t
        assert re.search(rf"== round_{t} .*V56K_CLEANROOM_ICD={re.escape(icd)}", out), t
    assert out.count("--no-reboot\n") == 4 and "cells_rt.json\n" in out, "one reboot: the first round"
    assert "!!!" not in out
    assert listing(DIR) == before, "the dry run wrote into the evidence folder"


def test_the_real_paths_control_flow_over_a_stub():
    _need_the_dll()
    flow = DIR / "checks/flow_test.sh"
    env = dict(os.environ)
    if os.environ.get("FIFOSTEP_SCRIPT"):
        env["FLOW_SCRIPT"] = os.environ["FIFOSTEP_SCRIPT"]
    r = subprocess.run(["bash", str(flow)], capture_output=True, text=True, timeout=600, env=env)
    assert r.returncode == 0 and "FLOW: every scenario took the expected path" in r.stdout, r.stdout[-3000:]


def test_the_script_never_arms_itself():
    code = [l for l in SCRIPT.read_text().splitlines() if not l.lstrip().startswith("#")]
    assert not [l for l in code if "READY" in l], "only the coordinator makes the step READY"
    assert "192.168.1.124" in SCRIPT.read_text()
    r = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
