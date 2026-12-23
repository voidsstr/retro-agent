"""The ICD 0.1.105 release gate on .124 after its adversarial review (clean-room lane, 2026-12-22).

`voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/` times 0.1.105 (TEXROUND + D3PALSSE + COMPACT2)
against 0.1.104 on the V5 6000; it has not run. The review's findings on the gate are pinned here,
and each test also shows that the reviewed version was wrong (the reviewed files are kept in that
folder's `checks/*.pre-review.txt`):

1. MAJOR - gatesum.py let every "doom3 frames" NO VERDICT through, so a gate with no DOOM 3 frames
   run at all, or with the "off" runs on COMPACT2, PASSED. A run that is missing, short of its seven
   frames or not its arm's now decides; only "no frame repeats exactly in both arms" does not.
2. MAJOR - speed's allowance was the wider arm's spread, so one disturbed run widened it: 0.1.105
   2.5 % slower PASSED beside one 0.1.104 run 12 % low. An arm spread beyond the title's ceiling
   (SPREAD_MAX, from the measured spreads) now gives NO VERDICT, which decides.
3. minor - a game log naming no build passed; in the lanes whose logs print GL_VERSION it is a problem.
4. minor - a wedged board did not stop the gate. run_gate.sh asks `gatebox.py alive` (the bench's
   PING and glideprobe checks) after every shot and DOOM 3 frames run, and stops on a wedge, a dead
   agent, or a shot or frames run that did not exit 0. d3frames.py exits 1 unless all seven frames
   were saved and the staged Glide is gone.
5. minor - nothing deciding proved COMPACT2 ran on the card. "compact2 on the card" is required: a
   COMPACT2 process must draw gathers from its one pass, every one's counters must add up, and no
   COMPACT2=0 or 0.1.104 process may print them. "doom3 pairs" gives NO VERDICT within the noise.
6. minor - the 240-min hold could expire, and the EXIT trap's release removed any hold. The gate holds
   under its own name, refreshes before every step, and releases by that name only.
8. minor - FOUND_* named one baseline. The gate accepts either (0.1.100 + 094g, or ../deploy0104's
   0.1.104 + 094i) and puts back the one it found.
(7 and 9 - pushing the fork branches, moving the pin - are the coordinator's.)

The synthetic runs are checks/mksyn.py's: real formats (the rtmodes runs' frame records, the release
source's totals lines, how often fxapi.c prints them). checks/runsyn.py holds what each must say.
Nothing here talks to a network: gatebox.py's hold and release write a scratch folder, its alive is
given fake probes, and the gate runs with every python3 it starts replaced by a shell recorder.
checks/mutate.py runs this file against planted faults (ICD0105_MUT_* name a mutated copy).
"""
import asyncio
import hashlib
import importlib.util
import os
import re
import signal
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
EREL = "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105"
G = REPO / EREL
GATE, GATESUM, GATEBOX, D3FRAMES = (G / n for n in ("run_gate.sh", "gatesum.py", "gatebox.py", "d3frames.py"))
CHECKS = G / "checks"
PRE = {n: CHECKS / f"{n}.pre-review.txt" for n in ("run_gate", "gatesum", "gatebox", "d3frames")}
HOLDER = r"icd0105/run_gate\.sh pid \d+"


def _mutated(var):
    """checks/mutate.py runs this file with a mutated copy of one tool named in an environment
    variable; unset (always, in the suite) means the real file"""
    path = os.environ.get(var)
    return Path(path).read_text() if path else None


def _module(name, path, text):
    spec = importlib.util.spec_from_loader(name, loader=None)
    m = importlib.util.module_from_spec(spec)
    m.__file__ = str(path)
    exec(compile(text, str(path), "exec"), m.__dict__)
    return m


RS = _module("icd0105_runsyn", CHECKS / "runsyn.py", (CHECKS / "runsyn.py").read_text())
CASE = {c[0]: c for c in RS.CASES}


# =================================================================== gatesum.py on synthetic runs
@pytest.fixture(scope="module")
def syn(tmp_path_factory):
    """case name -> its synthetic gate folder, built once for the module"""
    pytest.importorskip("PIL", reason="mksyn.py draws the shots with Pillow")
    work, built = tmp_path_factory.mktemp("syn"), {}

    def get(name):
        if name not in built:
            built[name] = RS.build(CASE[name], work)
        return built[name]
    return get


@pytest.fixture(scope="module")
def gatesum(tmp_path_factory):
    text = _mutated("ICD0105_MUT_GATESUM")
    return GATESUM if text is None else RS.runtime(tmp_path_factory.mktemp("gs"), text)


@pytest.fixture(scope="module")
def reviewed_gatesum(tmp_path_factory):
    return RS.runtime(tmp_path_factory.mktemp("gspre"), PRE["gatesum"].read_text())


@pytest.mark.parametrize("name", list(CASE))
def test_gs_every_synthetic_case_gets_its_verdicts(name, syn, gatesum):
    got, passed, out = RS.judge(gatesum, syn(name))
    bad = RS.compare(CASE[name], got, passed)
    assert not bad, f"{name}: {bad}\n{out[-3000:]}"


# the reviewed gatesum.py PASSED each of these; each must not pass (finding in brackets)
REVIEWED_PASSED = (("nod3", 1), ("offon", 1), ("d3short", 1), ("outlier", 2), ("rtgamewide", 2), ("notag", 3),
                   ("c2missing", 5), ("c2off", 5), ("c2sum", 5), ("c2chunked", 5), ("c2quiet", 5),
                   ("d3pairtiny", 5))


@pytest.mark.parametrize("name,finding", REVIEWED_PASSED)
def test_gs_the_reviewed_gatesum_passed_what_must_not_pass(name, finding, syn, reviewed_gatesum, gatesum):
    _, passed, out = RS.judge(reviewed_gatesum, syn(name))
    assert passed, f"the reviewed gatesum.py did not pass {name} - the finding's demonstration is gone\n{out[-2000:]}"
    _, passed, _ = RS.judge(gatesum, syn(name))
    assert not passed


def test_gs_the_reviewers_four_cases_say_why(syn, gatesum):
    """the review's synthetic cases (nod3, offon, outlier, notag), each on the criterion it named"""
    want = {"nod3": ("NO VERDICT", "doom3 frames: a run is missing"),
            "offon": ("NO VERDICT", "doom3 frames: a run is missing"),
            "outlier": ("NO VERDICT", "speed q3_16 - Quake III 1024x768x16: 0.1.104 spread beyond this "
                                      "title's 1 % ceiling"),
            "notag": ("FAIL", "cells: 74 of 79 planned cells ran")}
    for name, (v, text) in want.items():
        got, passed, out = RS.judge(gatesum, syn(name))
        hit = [gv for t, gv in got.items() if t.startswith(text)]
        assert hit == [v] and not passed, (name, hit, out[-2500:])
    out = RS.judge(gatesum, syn("offon"))[2]
    assert out.count("wrote compact2 totals - COMPACT2 ran in an arm where it is off") == 2
    assert "the game log names no build (this lane's log prints GL_VERSION)" in RS.judge(gatesum, syn("notag"))[2]


def test_gs_doom3s_totals_are_the_last_of_its_three_contexts(syn, gatesum):
    """DOOM 3 ends three GL contexts and the counters are process-wide: the first two lines are 0"""
    log = (syn("base") / "icdlog_doom3_105b.log").read_text()
    tn = [ln for ln in log.splitlines() if ln.startswith("tnl compact totals:")]
    assert len(tn) == 3 and " 0 gathered (0 chunk(s))" in tn[0] and " 1182384 gathered" in tn[-1]
    out = RS.judge(gatesum, syn("base"))[2]
    assert "PASS        doom3 exit: COMPACT2's one pass numbered 1180000 gathered draw(s)" in out
    assert "(last of 3) tnl compact totals" in out


def test_gs_a_disturbed_rtcw_game_fps_gives_no_verdict_not_a_wider_allowance(syn, gatesum, reviewed_gatesum):
    got, _, _ = RS.judge(gatesum, syn("rtgamewide"))
    assert [v for t, v in got.items() if t.startswith("speed rt16")] == ["NO VERDICT"]
    got, _, _ = RS.judge(reviewed_gatesum, syn("rtgamewide"))
    assert [v for t, v in got.items() if t.startswith("speed rt16")] == ["PASS"]


def test_gs_the_pairs_need_a_gain_beyond_the_noise(syn, gatesum, reviewed_gatesum):
    for name, v in (("d3pairnoise", "NO VERDICT"), ("d3pairtiny", "NO VERDICT"), ("d3pairslow", "FAIL"),
                    ("base", "PASS")):
        got, _, _ = RS.judge(gatesum, syn(name))
        assert [gv for t, gv in got.items() if t.startswith("doom3 pairs")] == [v], name
    # the reviewed rule, r > c in both pairs, is a coin toss when the gain is below the noise: it FAILED
    # +0.05 % / -0.05 % and PASSED +0.05 % / +0.15 % (an r spread of 0.10 % both times)
    for name, v in (("d3pairnoise", "FAIL"), ("d3pairtiny", "PASS")):
        got, _, _ = RS.judge(reviewed_gatesum, syn(name))
        assert [gv for t, gv in got.items() if t.startswith("doom3 pairs")] == [v], name


def test_gs_baseline_b_is_named_with_the_glide_caveat(syn, gatesum):
    out = RS.judge(gatesum, syn("baseB"))[2]
    assert "BASELINE: ICD c8a1f86d everywhere, system32 Glide 877684c2" in out
    assert "system32's Glide is 094i too" in out
    assert "system32's Glide is 094i too" not in RS.judge(gatesum, syn("base"))[2]


# =================================================================== d3frames.py
FAKE_D3SHOTS = r'''
import os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent


async def main(a):
    out = HERE / "shots_d3"
    out.mkdir(parents=True, exist_ok=True)
    print(f"system ICD {a.want_icd} (unchanged by this run)")
    for i in range(int(os.environ.get("FAKE_N", "7"))):
        (out / f"{a.tag}_{a.res}_{i}.png").write_bytes(b"png")
    if os.environ.get("FAKE_EXIT"):
        sys.exit("!!! the box's system ICD is not " + a.want_icd)
    if os.environ.get("FAKE_GONE", "1") == "1":
        print("removed C:\\Games\\Doom3\\glide3x.dll (folder listed: gone)")
    else:
        print("!!! C:\\Games\\Doom3\\glide3x.dll is STILL THERE (or the folder could not be listed)")
    print(f"system ICD after: {a.want_icd}")
'''


def _d3frames(tmp, text=None, old_frames=0, **env):
    """d3frames.py (this text, else the real one) over a fake d3shots_tl.py; (rc, output, frames dir)"""
    ev = tmp / "ev"
    g = ev / "perf_1221/icd0105"
    g.mkdir(parents=True)
    (ev / "perf_1220/trilist/gate").mkdir(parents=True)
    (ev / "perf_1220/trilist/gate/d3shots_tl.py").write_text(FAKE_D3SHOTS)
    (g / "d3frames.py").write_text(text if text is not None else (_mutated("ICD0105_MUT_D3FRAMES")
                                                                  or D3FRAMES.read_text()))
    sd = g / "shots_d3"
    sd.mkdir()
    for i in range(old_frames):                 # an earlier run's frames, an hour old
        p = sd / f"on1_640x480_{i}.png"
        p.write_bytes(b"old")
        os.utime(p, (time.time() - 3600, time.time() - 3600))
    e = {k: v for k, v in os.environ.items() if not k.startswith(("FAKE_", "ICD0105_"))}
    e.update({f"FAKE_{k.upper()}": str(v) for k, v in env.items()})
    r = subprocess.run([sys.executable, str(g / "d3frames.py"), "--tag", "on1", "--glide", "/abs/glide3x.dll",
                        "--want-icd", "a73eb2b5", "--cvar", "image_useNormalCompression=1"],
                       capture_output=True, text=True, env=e, timeout=60)
    return r.returncode, r.stdout + r.stderr, sd


def test_d3f_seven_frames_and_the_glide_gone_is_exit_0(tmp_path):
    rc, out, sd = _d3frames(tmp_path)
    assert rc == 0, out
    assert "D3FRAMES on1: all 7 frames saved, the staged Glide gone" in out
    assert sorted(p.name for p in sd.iterdir()) == [f"on1_640x480_{i}.png" for i in range(7)]


def test_d3f_a_short_run_or_a_glide_left_behind_is_exit_1(tmp_path):
    for n, (env, says) in enumerate(((dict(n=6), "6 of the 7 frames saved (on1_640x480_6.png missing)"),
                                     (dict(gone=0), "did not say the staged Glide is gone"),
                                     (dict(n=0), "0 of the 7 frames saved"))):
        t = tmp_path / str(n)
        t.mkdir()
        rc, out, _ = _d3frames(t, **env)
        assert rc == 1 and says in out and "NOT WHOLE - this run cannot be judged" in out, (env, out)


def test_d3f_an_earlier_runs_frames_do_not_count(tmp_path):
    rc, out, _ = _d3frames(tmp_path, old_frames=7, n=0)
    assert rc == 1 and "0 of the 7 frames saved" in out, out


def test_d3f_d3shots_tls_own_refusal_still_ends_the_run(tmp_path):
    rc, out, _ = _d3frames(tmp_path, exit=1)
    assert rc == 1 and "the box's system ICD is not a73eb2b5" in out and "D3FRAMES" not in out, out


def test_d3f_the_reviewed_d3frames_exited_0_on_a_short_run(tmp_path):
    rc, out, _ = _d3frames(tmp_path, text=PRE["d3frames"].read_text(), n=6)
    assert rc == 0, out


# =================================================================== gatebox.py: hold, release, alive
def _gatebox(text=None):
    return _module("icd0105_gatebox", GATEBOX, text if text is not None else (_mutated("ICD0105_MUT_GATEBOX")
                                                                             or GATEBOX.read_text()))


def _box(gb, monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["gatebox.py", *argv])
    rc = gb.main()
    return rc, capsys.readouterr().out


def test_box_hold_refreshes_its_own_and_leaves_another_jobs_alone(tmp_path, monkeypatch, capsys):
    gb, hd = _gatebox(), str(tmp_path / "holds")
    me, cli = "icd0105/run_gate.sh pid 4242", "deployhold.py (voidsstr)"
    rc, out = _box(gb, monkeypatch, capsys, "--hold-dir", hd, "hold", "--by", me, "240", "the", "gate")
    assert rc == 0 and f"held by {me}" in out
    first = gb.deployhold.read("192.168.1.124", hold_dir=hd)[0]
    assert first["by"] == me and first["why"] == "the gate"
    time.sleep(0.02)
    rc, _ = _box(gb, monkeypatch, capsys, "--hold-dir", hd, "hold", "--by", me, "240", "again")
    assert rc == 0 and gb.deployhold.read("192.168.1.124", hold_dir=hd)[0]["until"] > first["until"]
    rc, out = _box(gb, monkeypatch, capsys, "--hold-dir", hd, "release", "--by", cli)
    assert rc == 0 and "left alone" in out and gb.deployhold.read("192.168.1.124", hold_dir=hd)[0]["by"] == me
    rc, out = _box(gb, monkeypatch, capsys, "--hold-dir", hd, "release", "--by", me)
    assert rc == 0 and "is removed" in out and gb.deployhold.read("192.168.1.124", hold_dir=hd)[0] is None
    # a hold the deployhold.py CLI wrote (by "deployhold.py (<user>)"): never taken over, never released
    gb.deployhold.hold("192.168.1.124", 60, cli, why="by hand", hold_dir=hd)
    rc, out = _box(gb, monkeypatch, capsys, "--hold-dir", hd, "hold", "--by", me, "240")
    assert rc == 3 and f"held by {cli}" in out and "another job's hold, left alone" in out
    rc, out = _box(gb, monkeypatch, capsys, "--hold-dir", hd, "release", "--by", me)
    assert rc == 0 and gb.deployhold.read("192.168.1.124", hold_dir=hd)[0]["by"] == cli


def test_box_an_expired_hold_of_another_job_does_not_block(tmp_path, monkeypatch, capsys):
    gb, hd = _gatebox(), str(tmp_path / "holds")
    gb.deployhold.hold("192.168.1.124", 1, "someone", hold_dir=hd, now=time.time() - 3600)
    rc, _ = _box(gb, monkeypatch, capsys, "--hold-dir", hd, "hold", "--by", "icd0105/run_gate.sh pid 1", "240")
    assert rc == 0


def test_box_hold_needs_a_holder_name(tmp_path, monkeypatch, capsys):
    gb = _gatebox()
    for argv in (("hold", "--by", " ", "240"), ("release", "--by", ""), ("hold", "240")):
        monkeypatch.setattr(sys, "argv", ["gatebox.py", "--hold-dir", str(tmp_path), *argv])
        with pytest.raises(SystemExit) as e:
            gb.main()
        assert e.value.code == 2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("agent,board,rc,says", (
    (True, True, 0, "the board brings Glide up"),
    (True, False, 1, "THE BOARD IS WEDGED"),
    (True, None, 2, "could not be determined"),
    (False, True, 1, "the agent is not answering a PING")))
def test_box_alive_is_the_benchs_two_checks(agent, board, rc, says, capsys):
    gb, asked = _gatebox(), []

    async def agent_alive(box, tries=3):
        asked.append("agent")
        return agent

    async def board_alive(box, probe=None):
        asked.append("board")
        return board
    gb.Box, gb.agent_alive, gb.board_alive = (lambda host: types.SimpleNamespace(host=host)), agent_alive, board_alive
    got = asyncio.run(gb.alive(types.SimpleNamespace(host="192.168.1.124")))
    out = capsys.readouterr().out
    assert got == rc and says in out
    assert asked == (["agent", "board"] if agent else ["agent"])        # a dead agent: no glideprobe sent


def test_box_alive_uses_the_benchs_own_probes():
    gb = _gatebox()
    sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
    import v56k_bench
    assert gb.agent_alive is v56k_bench.agent_alive and gb.board_alive is v56k_bench.board_alive


def test_box_the_reviewed_gatebox_had_no_alive_hold_or_release(monkeypatch, capsys, tmp_path):
    gb = _gatebox(PRE["gatebox"].read_text())
    for argv in (("alive",), ("hold", "--by", "x", "240"), ("release", "--by", "x")):
        monkeypatch.setattr(sys, "argv", ["gatebox.py", *argv])
        with pytest.raises(SystemExit) as e:
            gb.main()
        assert e.value.code == 2


# =================================================================== run_gate.sh, run for real
SHIM = r'''#!/bin/bash
# stands in for python3: records the command and answers like the tool would, talks to nothing
printf '%s\n' "$*" >> "$SHIM_LOG"
count() { local f="$SHIM_DIR/$1.n" n; n=$(( $(cat "$f" 2>/dev/null || echo 0) + 1 )); echo $n > "$f"; echo $n; }
case "$*" in
  *"gatesum.py --plan"*) echo "PLAN OK (shim)"; exit 0;;
  *box_state.py*)
    case "${SHIM_BASE:-A}:$*" in
      A:*"--icd aa5b20e2"*|B:*"--icd c8a1f86d"*) echo "BOX STATE: as found (shim)"; exit 0;;
    esac
    echo "BOX STATE: 2 difference(s) (shim)"; exit 1;;
  *local_glides.py*) exit ${SHIM_LOCAL_RC:-0};;
  *"gatebox.py hold"*)
    n=$(count hold)
    for k in ${SHIM_HOLD_FAIL_AT:-}; do
      [ "$k" = "$n" ] && { echo "HOLD: !!! 192.168.1.124 is held by someone else (shim)"; exit 3; }
    done
    echo "HOLD: held (shim)"; exit 0;;
  *"gatebox.py alive"*)
    n=$(count alive)
    rc=$(echo "${SHIM_ALIVE_RCS:-}" | awk -v n=$n '{print (n <= NF ? $n : 0)}')
    case $rc in
      0) echo "ALIVE: the agent answers and the board brings Glide up (shim)";;
      1) echo "ALIVE: !!! THE BOARD IS WEDGED (shim)";;
      *) echo "ALIVE: no verdict (shim)";;
    esac
    exit $rc;;
  *v56k_aa_round.py*)
    for r in ${SHIM_SLEEP_ROUNDS:-}; do
      case "$*" in *"/round_$r") echo "SLEEPING $r" >> "$SHIM_LOG"; sleep 60; exit 0;; esac
    done
    for r in ${SHIM_FAIL_ROUNDS:-}; do case "$*" in *"/round_$r") exit 1;; esac; done
    exit 0;;
  *trishot.py*)
    for l in ${SHIM_TRISHOT_FAIL:-}; do case "$*" in *"trishot.py $l "*) exit 1;; esac; done
    exit 0;;
  *d3frames.py*)
    for t in ${SHIM_D3F_FAIL:-}; do case "$*" in *"--tag $t "*) exit 1;; esac; done
    exit 0;;
  *"gatesum.py "*) exit ${SHIM_GATESUM_RC:-0};;
esac
exit 0
'''
EV = "voodoo-cleanroom/vcr-kmd/evidence"
# the four DLLs the gate md5-checks first: linked into the scratch repo, never copied
LINKS = (f"{EREL}/opengl32_retail_v0.1.105_a73eb2b5.dll", f"{EV}/perf_1221/icd0104/opengl32_retail_v0.1.104.dll",
         f"{EV}/perf_1219/icd0100/opengl32_retail_v0.1.100.dll",
         f"{EV}/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll")
# what the gate checks is there before it starts (python3 is the recorder, so these may be empty)
STUBS = (f"{EV}/perf_1219/trilin/trishot.py", f"{EV}/perf_1220/trilist/framecmp.py",
         f"{EV}/perf_1220/ubcolor/gate/icdlog.py", f"{EV}/perf_1220/trilist/gate/box_state.py",
         f"{EV}/perf_1220/trilist/gate/cmp_tl.py", f"{EV}/perf_1220/trilist/gate/d3shots_tl.py",
         f"{EV}/perf_1221/glide094i/local_glides.py", f"{EV}/perf_1219/lsplit/restore_icd.py",
         "scripts/benchmarks/v56k_aa_round.py", "scripts/fleet/deployhold.py",
         f"{EREL}/gatebox.py", f"{EREL}/gatesum.py", f"{EREL}/d3frames.py")
SHOTS = ("q3r32", "q3o32", "q3o32b", "q3r32b", "q3r16", "q3o16", "q3t16", "q3t16b", "q3o16b", "q3r16b")
D3F = ("on1", "off1", "off2", "on2")


def _gate_repo(tmp, text):
    missing = [rel for rel in LINKS if not (REPO / rel).is_file()]
    if missing:
        pytest.skip(f"SKIPPED LOUDLY: the gate md5-checks {missing} first and this tree does not have it - "
                    f"run_gate.sh's steps, probes, holds and restore were NOT checked")
    root = (tmp / "repo").resolve()
    g = root / EREL
    g.mkdir(parents=True)
    (g / "run_gate.sh").write_text(text)
    for rel in LINKS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).symlink_to(REPO / rel)
    for rel in STUBS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("")
    for f in G.glob("cells_*.json"):
        (g / f.name).write_text(f.read_text())
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    bindir = tmp / "bin"
    bindir.mkdir()
    (bindir / "python3").write_text(SHIM)
    (bindir / "python3").chmod(0o755)
    (tmp / "shim").mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SHIM_", "ICD0105_"))}
    env.update(PATH=f"{bindir}:{os.environ['PATH']}", SHIM_LOG=str(tmp / "calls.log"), SHIM_DIR=str(tmp / "shim"))
    return root, g, env


def _calls(tmp):
    p = tmp / "calls.log"
    return p.read_text().splitlines() if p.exists() else []


def _run_gate(tmp, text=None, kill_in=None, **shim):
    """Run the gate with python3 recorded; kill_in=<round>: SIGTERM the whole gate once that round's
    v56k_aa_round is running. Returns (rc, output, recorded calls, the scratch icd0105 folder)."""
    tmp = tmp.resolve()
    root, g, env = _gate_repo(tmp, text if text is not None else (_mutated("ICD0105_MUT_GATE") or GATE.read_text()))
    env.update({f"SHIM_{k.upper()}": str(v) for k, v in shim.items()})
    if kill_in:
        env["SHIM_SLEEP_ROUNDS"] = kill_in
    p = subprocess.Popen(["bash", str(g / "run_gate.sh")], cwd=str(root), env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        if kill_in:
            end = time.time() + 60
            while f"SLEEPING {kill_in}" not in _calls(tmp):
                assert p.poll() is None and time.time() < end, "the gate never reached " + kill_in
                time.sleep(0.05)
            os.killpg(p.pid, signal.SIGTERM)
        out, _ = p.communicate(timeout=120)
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    return p.returncode, out, _calls(tmp), g


def _tokens(calls):
    """the calls that matter, in order: H (the gate's 240-min hold), R30 (the restore's), REL (release by
    name), ANYREL (deployhold.py release: any hold), A (alive), W (a step's work), RESTORE (the put-back)"""
    out, holders = [], set()
    for c in calls:
        m = re.search(rf"gatebox\.py hold --by ({HOLDER}) (\d+) ", c)
        if m:
            holders.add(m[1])
            out.append(("H",) if m[2] == "240" else (f"R{m[2]}",))
            continue
        for pat, tok in ((r"gatebox\.py hold", ("H?",)), (rf"gatebox\.py release --by ({HOLDER})$", ("REL",)),
                         (r"gatebox\.py release", ("REL?",)), (r"deployhold\.py release", ("ANYREL",)),
                         (r"deployhold\.py hold", ("OLDHOLD",)), (r"gatebox\.py alive", ("A",)),
                         (r"gatebox\.py profclear", ("W", "profclear"))):
            m = re.search(pat, c)
            if m:
                if tok == ("REL",):
                    holders.add(m[1])
                out.append(tok)
                break
        else:
            for pat, kind in ((r"v56k_aa_round\.py .*--outdir \S*/round_(\S+)$", "round "),
                              (r"trishot\.py (\S+) ", "trishot "), (r"d3frames\.py --tag (\S+) ", "d3f "),
                              (r"restore_icd\.py --icd \S+ --want (\S+)$", "sysicd ")):
                m = re.search(pat, c)
                if m:
                    out.append(("W", kind + m[1]))
                    break
            else:
                m = re.search(r"restore_icd\.py --icd \S+ --want (\S+) --local$", c)
                if m:
                    out.append(("RESTORE", m[1]))
    return out, holders


def _plan():
    """the full gate: a hold before every step, the board asked after every shot and frames run"""
    t = [("H",), ("H",), ("W", "profclear")]
    for r in ("main_105a", "main_104", "main_105b"):
        t += [("H",), ("W", "round " + r)]
    t += [("H",)]
    for s in SHOTS:
        t += [("H",), ("W", "trishot " + s), ("A",)]
    for r in ("doom3_105a", "doom3_104", "doom3_105b"):
        t += [("H",), ("W", "round " + r)]
    t += [("H",)]
    for f in D3F:
        t += [("H",), ("W", "d3f " + f), ("A",)]
    for r, md5 in (("sys_105a", "a73eb2b5"), ("sys_104", "c8a1f86d"), ("sys_105b", "a73eb2b5")):
        t += [("H",), ("W", "sysicd " + md5), ("W", "round " + r)]
    return t


def _upto(plan, tok):
    """the plan up to and including tok's probe (a shot's or frames run's A after it)"""
    i = plan.index(tok) + 1
    return plan[:i + 1] if i < len(plan) and plan[i] == ("A",) else plan[:i]


def _split(toks):
    r = toks.index(("R30",))
    return toks[:r], toks[r:]


def test_gate_a_full_run_holds_before_every_step_probes_the_board_and_releases_its_own_hold(tmp_path):
    rc, out, calls, g = _run_gate(tmp_path)
    assert rc == 0, out
    toks, holders = _tokens(calls)
    run, end = _split(toks)
    assert run == _plan()
    assert end == [("R30",), ("RESTORE", "aa5b20e2"), ("REL",)]
    assert len(holders) == 1, holders                       # one holder name, the gate's own, throughout
    assert re.fullmatch(rf"{EREL}/gatebox\.py release --by {HOLDER}", calls[-1]), calls[-1]
    assert re.fullmatch(rf"{EREL}/gatesum\.py \S+/{EREL}", calls[-2]), calls[-2]     # the verdict, then the trap
    assert (g / "alive.txt").read_text().count("== after ") == 14
    assert "BASELINE: ICD aa5b20e2 everywhere, system32 Glide d2c099dc" in (g / "box_state_before.txt").read_text()


def test_gate_a_wedged_board_after_a_shot_stops_the_gate_and_the_box_is_still_put_back(tmp_path):
    rc, out, calls, _ = _run_gate(tmp_path, alive_rcs="0 0 1")
    toks, _ = _tokens(calls)
    run, end = _split(toks)
    assert run == _upto(_plan(), ("W", "trishot q3o32b")), run[-6:]
    assert end == [("R30",), ("RESTORE", "aa5b20e2"), ("REL",)]
    assert rc == 1
    assert "!!! after shot q3o32b: ALIVE: !!! THE BOARD IS WEDGED (shim) - the rest of the gate is skipped" in out


def test_gate_a_board_check_with_no_verdict_goes_on_as_the_bench_does(tmp_path):
    rc, out, calls, _ = _run_gate(tmp_path, alive_rcs=" ".join(["2"] * 14))
    assert rc == 0, out
    assert _split(_tokens(calls)[0])[0] == _plan()
    assert out.count("the board's health could not be determined - going on, as the bench does") == 14


def test_gate_a_shot_or_frames_run_that_did_not_exit_0_stops_it_after_the_board_check(tmp_path):
    for n, (shim, tok, says, cmp_ran) in enumerate((
            ({"trishot_fail": "q3r16"}, ("W", "trishot q3r16"), "!!! trishot q3r16 exited 1 - the rest", ()),
            ({"d3f_fail": "off1"}, ("W", "d3f off1"), "!!! d3frames off1 exited 1 - the rest", ("framecmp",)))):
        t = tmp_path / str(n)
        t.mkdir()
        rc, out, calls, _ = _run_gate(t, **shim)
        toks, _ = _tokens(calls)
        run, end = _split(toks)
        assert run == _upto(_plan(), tok), (shim, run[-6:])
        assert end == [("R30",), ("RESTORE", "aa5b20e2"), ("REL",)]
        assert rc == 1 and says in out, out
        ran = tuple(x for x in ("framecmp", "cmp_tl") if any(f"{x}.py" in c for c in calls))
        assert ran == cmp_ran, (shim, ran)                  # nothing compares a step that was cut short


def test_gate_a_hold_that_cannot_be_refreshed_stops_it_before_the_step(tmp_path):
    rc, out, calls, _ = _run_gate(tmp_path, hold_fail_at=5)      # 5th hold: before main_105b
    toks, _ = _tokens(calls)
    run, end = _split(toks)
    assert run == _plan()[:8] and run[-1] == ("H",) and _plan()[8] == ("W", "round main_105b")
    assert end == [("R30",), ("RESTORE", "aa5b20e2"), ("REL",)]
    assert rc == 1 and "could not be refreshed before main_105b - the rest of the gate is skipped" in out


def test_gate_baseline_b_is_found_and_put_back(tmp_path):
    rc, out, calls, g = _run_gate(tmp_path, base="B")
    assert rc == 0, out
    toks, _ = _tokens(calls)
    run, end = _split(toks)
    assert run == _plan() and end == [("R30",), ("RESTORE", "c8a1f86d"), ("REL",)]
    put = [c for c in calls if re.search(r"restore_icd\.py .* --local$", c)]
    assert len(put) == 1 and "/perf_1221/icd0104/opengl32_retail_v0.1.104.dll --want c8a1f86d" in put[0]
    bs = [c for c in calls if "box_state.py" in c]
    assert bs[0].endswith("--glide d2c099dc --icd aa5b20e2") and bs[1].endswith("--glide 877684c2 --icd c8a1f86d")
    assert bs[-1].endswith("--glide 877684c2 --icd c8a1f86d")
    before = (g / "box_state_before.txt").read_text().splitlines()
    assert before[-1] == "BASELINE: ICD c8a1f86d everywhere, system32 Glide 877684c2 - put back at the end"


def test_gate_a_box_in_neither_baseline_or_held_by_another_job_is_left_untouched(tmp_path):
    for n, shim, says in ((0, {"base": "none"}, "is in neither baseline the gate knows"),
                          (1, {"hold_fail_at": 1}, "could not be held off autodeploy for the gate - not run")):
        t = tmp_path / str(n)
        t.mkdir()
        rc, out, calls, _ = _run_gate(t, **shim)
        toks, _ = _tokens(calls)
        assert rc == 1 and says in out, out
        assert toks == ([] if n == 0 else [("H",)]), toks          # no step, no restore, no release


def test_gate_killed_mid_round_restores_and_releases_its_own_hold_from_the_exit_trap(tmp_path):
    rc, out, calls, _ = _run_gate(tmp_path, kill_in="main_104")
    k = calls.index("SLEEPING main_104")
    toks, _ = _tokens(calls[k + 1:])
    assert toks == [("R30",), ("RESTORE", "aa5b20e2"), ("REL",)], toks
    assert rc != 0 and "restore " in out


def test_gate_the_reviewed_gate_never_asked_the_board_went_on_after_a_failed_shot_and_released_any_hold(tmp_path):
    text = PRE["run_gate"].read_text()
    a = tmp_path / "a"
    a.mkdir()
    rc, out, calls, _ = _run_gate(a, text=text, trishot_fail="q3r16")
    toks, _ = _tokens(calls)
    assert rc == 0, out                                               # a failed shot, and exit 0
    assert ("A",) not in toks and ("W", "trishot q3r16b") in toks and ("W", "round sys_105b") in toks
    assert toks.count(("OLDHOLD",)) == 1 and ("H",) not in toks       # held once, never refreshed
    assert toks[-1] == ("ANYREL",)                                    # release: whoever's hold it is
    b = tmp_path / "b"
    b.mkdir()
    rc, out, calls, _ = _run_gate(b, text=text, base="B")
    assert rc == 1 and "not as the gate expects - not run" in out


# =================================================================== gatesum.py's RtCW frame window
# 2026-12-23. The demo body is read from the frame records after the map load, which the rtmodes
# finder takes to be the last frame before 300 over 250 ms that is FOLLOWED BY ONE UNDER 1 ms. Some
# runs have no such follow-up; the finder then returns an earlier long frame, and the window holds the
# load: 0.1.104's rt16_o4 here read 45.97 fps for a 106.0 fps demo body and was called a stall, which
# took the gate's RtCW verdict (and two more runs did the same in ../../perf_1222/icd0105_rtcs).
# rt_body now checks the window against the game's own clock (RT_ALIGN_MAX) and re-aligns it.
import lzma  # noqa: E402
import struct  # noqa: E402


def _no_bytecode(load):
    """load a module without leaving a __pycache__ in an evidence folder"""
    was = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        return load()
    finally:
        sys.dont_write_bytecode = was


@pytest.fixture(scope="module")
def gsm(gatesum):
    def load():
        spec = importlib.util.spec_from_file_location("icd0105_gatesum_rt", gatesum)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    return _no_bytecode(load)


@pytest.fixture(scope="module")
def rtm(gsm):
    return _no_bytecode(lambda: gsm.load_module("icd0105_rtmodes_t",
                                                gsm.EVID / "perf_1221" / "rtmodes" / "analyse_rtmodes.py"))


def _stk(root, name, durs_ms):
    """an RGLSTK1 file with these frame durations and no stack records: the 40-byte header (magic,
    record words, records, frames, chain, raw, dropped, 8 bytes more), then the frames in us"""
    (root / "prof").mkdir(exist_ok=True)
    data = (b"RGLSTK1\0" + struct.pack("<8I", 4, 0, len(durs_ms), 0, 0, 0, 0, 0)
            + struct.pack(f"<{len(durs_ms)}I", *[round(x * 1000) for x in durs_ms]))
    (root / "prof" / f"{name}.txt.stk.xz").write_bytes(lzma.compress(data))


def _rt(after_load, first=150.0, frame=9.5, stall=None):
    """a run shaped like the real ones: frame 0 the 4.5 s start, frame 12 a 2.2 s load with a sub-ms
    frame after it, the map load at 76, then `after_load` ms (0.2 in most runs, 86 and 40 in the two
    the finder misread), the slow first demo frame at 78, 420 demo frames, and 300 menu frames"""
    d = [4500.0] + [16.0] * 11 + [2200.0, 0.2] + [16.0] * 62 + [600.0, after_load, first] + [frame] * 420
    d += [16.0] * 300
    if stall:
        d[79 + 200] = stall
    return d


def _game(secs):
    return f"421 frames, {secs:.1f} seconds: {421 / secs:.1f} fps\n"


def test_rt_window_a_run_with_the_sub_ms_frame_keeps_the_finders_window(tmp_path, gsm, rtm):
    d = _rt(0.2)
    _stk(tmp_path, "r", d)
    assert rtm.load_frame(d) == 76
    body, how = gsm.rt_body(tmp_path, "r", _game(4.0), rtm)
    assert how == "" and body == pytest.approx(1000 / 9.5, abs=0.01)


def test_rt_window_without_it_the_finders_window_holds_the_load_and_is_re_aligned(tmp_path, gsm, rtm):
    d = _rt(80.0)
    _stk(tmp_path, "r", d)
    x = rtm.load_frame(d)
    assert x == 12                                     # the finder's own answer: the earlier load
    old = 1000.0 * 419 / sum(d[x + 3:x + 422])         # what the gate read: the load in the body
    assert old < 0.8 * 1000 / 9.5
    body, how = gsm.rt_body(tmp_path, "r", _game(4.0), rtm)
    assert body == pytest.approx(1000 / 9.5, abs=0.01)
    assert "re-aligned to the game's clock: load frame 76, not the finder's 12" in how


def test_rt_window_the_load_wins_over_a_slow_first_demo_frame_that_also_lines_up(tmp_path, gsm, rtm):
    """frame 78 (280 ms) is over 250 ms and its window lines up with the game's clock too; the load
    (600 ms) is the longer - taking the LAST such frame would have shifted the body by two frames"""
    d = _rt(80.0, first=280.0)
    _stk(tmp_path, "r", d)
    assert gsm.rt_align(d, 78, 421 / 4.0) <= gsm.RT_ALIGN_MAX
    body, how = gsm.rt_body(tmp_path, "r", _game(4.0), rtm)
    assert "load frame 76," in how and body == pytest.approx(1000 / 9.5, abs=0.01)


def test_rt_window_a_real_stall_the_game_also_timed_stays_a_stall(tmp_path, gsm, rtm):
    d = _rt(0.2, stall=2000.0)
    _stk(tmp_path, "r", d)
    secs = sum(d[79:79 + 421]) / 1000.0
    body, how = gsm.rt_body(tmp_path, "r", _game(secs), rtm)
    assert how == "" and body < 75                     # reported as it ran; the spread rule decides


def test_rt_window_records_no_window_of_which_lines_up_give_no_body(tmp_path, gsm, rtm):
    """the game says 50 fps, the records a 105 fps demo: no window is the game's - frame 0's lines up
    within 13 % by chance, but its body holds the loads, so it is refused too"""
    d = _rt(0.2)
    _stk(tmp_path, "r", d)
    assert gsm.rt_align(d, 0, 50.0) <= gsm.RT_ALIGN_MAX
    body, why = gsm.rt_body(tmp_path, "r", _game(421 / 50.0), rtm)
    assert body is None and "do not line up with the game's own demo time" in why


# the gate's own eight RtCW records (prof/, run 2026-12-21): (finder's frame, body as the gate read
# it, body now, re-aligned to)
RT_GATE = {"rt16_o1": (77, 105.23, 105.23, None), "rt16_o2": (76, 105.72, 105.72, None),
           "rt16_o3": (77, 105.89, 105.89, None), "rt16_o4": (12, 45.97, 106.00, 76),
           "rt16_r1": (75, 106.47, 106.47, None), "rt16_r2": (85, 105.00, 105.00, None),
           "rt16_r3": (76, 106.56, 106.56, None), "rt16_r4": (77, 105.88, 105.88, None)}


@pytest.mark.parametrize("name", sorted(RT_GATE))
def test_rt_window_the_gates_own_records(name, gsm, rtm):
    stk = G / "prof" / f"{name}.txt.stk.xz"
    logs = sorted(G.glob(f"round_*/{name}/*.log"))
    if not stk.is_file() or not logs:
        pytest.skip(f"SKIPPED LOUDLY: {stk} or its game log is not in this tree")
    x0, was, now, moved = RT_GATE[name]
    d = [v / 1000.0 for v in rtm.icdprof.parse_stk(rtm.icdprof.read_stk(stk))["durs"]]
    assert rtm.load_frame(d) == x0
    assert 1000.0 * 419 / sum(d[x0 + 3:x0 + 422]) == pytest.approx(was, abs=0.005)
    body, how = gsm.rt_body(G, name, "".join(p.read_text(errors="replace") for p in logs), rtm)
    assert body == pytest.approx(now, abs=0.005)
    assert (how == "") == (moved is None) and (moved is None or f"load frame {moved}," in how)
