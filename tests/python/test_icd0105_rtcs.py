"""ICD 0.1.105: the gate's two missing verdicts, then the Counter-Strike slowdown diagnosed, on .124
(V5 6000, clean-room lane; step `voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icd0105_rtcs/`, written
2026-12-22, reviewed and changed 2026-12-23, NOT RUN on the box).

The ICD 0.1.105 gate gave NO VERDICT on Counter-Strike 1.6 (its CS rounds ran 22-32 % slow for the rest
of the boot once Serious Sam TSE had been force-killed) and on RtCW 1024x768x16 (one 0.1.104 demo body
stalled). The step runs both again in one clean cfg 5 boot with nothing killable before them, judged by
the gate's own gatesum.py, and then puts ONE TSE run between Counter-Strike runs and read-only snapshots
- once with the bench's 10 s close and once (a second boot, the control) with 60 s.

Pinned here, all on the host, nothing reaching a network:
  run_gate.sh with every python3 it starts replaced by a recorder: the order (Counter-Strike, RtCW, then
    goal B; no TSE before goal A ends; the three safe-reboots, sys_105a's, b1_pre's and b2_pre's), the arms'
    DLLs, nothing running at the start or before an ICD swap, TSE's settings recorded first and checked in
    the put-back, the hold before every step and its release by name, the put-back from the EXIT trap and on
    a signal (a second signal during it ignored) - and NO swap and a kept hold while something still runs -
    and the stop after a round or snapshot that did not finish (a hung vcrctl, a board not well);
  run_gate.sh DRY_RUN=1 for real: every round planned by v56k_aa_round.py --dry-run, an audit hook in
    every python3 and ping/curl/nc/ssh/smbclient replaced - nothing reaches out, nothing is written in
    the step's folder;
  rtcssum.py on synthetic folders: gatesum.py's own verdicts (a clean fast regime passes, a round still
    warming up and a stalled RtCW demo body give NO VERDICT); its thresholds ARE gatesum's (patching
    gatesum's moves rtcssum's verdict); the full 0.1.105 verdict line (and a goal-A close that was not
    clean failing it); the diagnosis (reproduced, not reproduced, control void, no contrast when boot 1's
    run was not forced, no data), the Glide check, and the snapshot diffs;
  snap.py against a fake agent: it asks only the planned reads, stops when a game or tool runs or the agent
    is gone, says a hung vcrctl (5) and a board that is not well (6), parses typeperf by position, never
    overwrites an earlier snapshot, never keeps the monitor's serial;
  putback.py against a fake agent and a fake /proc: WM_CLOSE only (never /f, never PROCKILL), tools never
    closed, TSE's settings put back or removed and read back, nothing touched while TSE runs, and this
    step's own processes found by their arguments.
"""
import csv
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
EV = "voodoo-cleanroom/vcr-kmd/evidence"
EREL = f"{EV}/perf_1222/icd0105_rtcs"
STEP = REPO / EREL
RUN, SUM, SNAP, PUTBACK = STEP / "run_gate.sh", STEP / "rtcssum.py", STEP / "snap.py", STEP / "putback.py"
GATE = REPO / EV / "perf_1221" / "icd0105"
RTM = REPO / EV / "perf_1221" / "rtmodes"
D3REDO = REPO / EV / "perf_1222" / "icd0105_d3redo" / "summary.txt"
HOLDER = r"icd0105_rtcs/run_gate\.sh pid \d+"
GOAL_A = ("sys_105a", "sys_104", "sys_105b", "rt_105a", "rt_104", "rt_105b")
GOAL_B = ("b1_pre", "b1_tse", "b1_post", "b2_pre", "b2_tse", "b2_post")
SNAPS = ("S0T", "S1", "S2", "C0T", "C1", "C2")
REBOOTS = ("sys_105a", "b1_pre", "b2_pre")
# the four DLLs the step md5-checks first: linked into a scratch repo, never copied
LINKS = (f"{EV}/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll",
         f"{EV}/perf_1221/icd0104/opengl32_retail_v0.1.104.dll",
         f"{EV}/perf_1219/icd0100/opengl32_retail_v0.1.100.dll",
         f"{EV}/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll")
STUBS = (f"{EV}/perf_1220/ubcolor/gate/icdlog.py", f"{EV}/perf_1220/trilist/gate/box_state.py",
         f"{EV}/perf_1221/glide094i/local_glides.py", f"{EV}/perf_1219/lsplit/restore_icd.py",
         f"{EV}/perf_1221/glide094j_copyplan/checks/guard.py", "scripts/benchmarks/v56k_aa_round.py",
         "scripts/fleet/deployhold.py", f"{EV}/perf_1221/icd0105/gatebox.py",
         f"{EV}/perf_1221/icd0105/gatesum.py", f"{EV}/perf_1222/icd0105_d3redo/summary.txt")


def _load(name, path):
    """a module from a file, writing no bytecode beside it (another step's folder, scripts/)"""
    keep = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.dont_write_bytecode = keep


RS = _load("icd0105_rtcssum_t", SUM)        # rtcssum imports only the standard library at load
SN = _load("icd0105_snap_t", SNAP)          # so does snap.py (the round module only when it is asked)


def _need_dlls():
    missing = [rel for rel in LINKS if not (REPO / rel).is_file()]
    if missing:
        pytest.skip(f"SKIPPED LOUDLY: the step md5-checks {missing} first and this tree does not have it - "
                    f"run_gate.sh's order, holds, stops and put-back were NOT checked")


# =================================================================== a python3 that cannot reach out
NETGUARD = r'''
import os, sys
_hits = os.environ.get("RTCS_NET_HITS")
_BAD = ("socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo",
        "socket.gethostbyname", "socket.gethostbyaddr", "subprocess.Popen", "os.system", "os.exec",
        "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty", "http.client.connect", "urllib.Request",
        "smtplib.connect", "ftplib.connect", "telnetlib.Telnet.open")
def _hook(ev, args):
    if ev in _BAD:
        if _hits:
            with open(_hits, "a") as f:
                f.write(f"{os.getpid()} {ev} {str(args)[:200]}\n")
        raise RuntimeError("RTCS NET GUARD: " + ev)
sys.addaudithook(_hook)
if os.environ.get("RTCS_SITE_LOG"):
    with open(os.environ["RTCS_SITE_LOG"], "a") as f:
        f.write(f"loaded {os.getpid()}\n")
'''


@pytest.fixture(scope="module")
def netguard(tmp_path_factory):
    """(env for a python subprocess, hits file): sitecustomize refuses any socket or child process"""
    d = tmp_path_factory.mktemp("netguard")
    (d / "site").mkdir()
    (d / "site" / "sitecustomize.py").write_text(NETGUARD)
    hits = d / "hits.txt"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SHIM_", "RTCS_", "DRY_"))}
    env.update(PYTHONPATH=str(d / "site"), PYTHONDONTWRITEBYTECODE="1", RTCS_NET_HITS=str(hits))
    return env, hits


def _py(netguard, *args, timeout=180):
    env, hits = netguard
    r = subprocess.run([sys.executable, "-B", *map(str, args)], env=env, capture_output=True, text=True,
                       timeout=timeout)
    assert not (hits.exists() and hits.read_text().strip()), f"something reached out: {hits.read_text()}"
    return r


# =================================================================== the plan in the cells files
def _cells(rnd):
    return json.loads((STEP / f"cells_{rnd}.json").read_text())


def _env_of(cell):
    ex, env = cell[4], {}
    for i, a in enumerate(ex):
        if a == "--env":
            k, v = ex[i + 1].split("=", 1)
            env[k] = v
    return env


def test_plan_goal_a_runs_nothing_killable_and_counter_strike_before_rtcw():
    for rnd in GOAL_A:
        titles = {c[1] for c in _cells(rnd)}
        want = {"cs16:allours"} if rnd.startswith("sys_") else {"rtcw:allours"}
        assert titles == want, (rnd, titles)
    allc = [c for r in GOAL_A + GOAL_B for c in _cells(r)]
    assert not [c for c in allc if "doom3" in c[1].lower()]
    tse = [r for r in GOAL_A + GOAL_B if any(c[1].startswith("serioussam") for c in _cells(r))]
    assert tse == ["b1_tse", "b2_tse"]
    assert [len(_cells(r)) for r in GOAL_A] == [7, 9, 7, 3, 5, 3]
    assert [len(_cells(r)) for r in GOAL_B] == [8, 1, 5, 8, 1, 5]


def test_plan_rtcw_cells_are_the_gates_and_rtcssum_plan_check_agrees(netguard):
    for mine, gate in (("rt_105a", "main_105a"), ("rt_104", "main_104"), ("rt_105b", "main_105b")):
        theirs = [c for c in json.loads((GATE / f"cells_{gate}.json").read_text()) if c[0].startswith("rt16_")]
        assert _cells(mine) == theirs
    r = _py(netguard, SUM, "--plan", STEP)
    assert r.returncode == 0 and "PLAN OK: 12 rounds, 62 cells" in r.stdout, r.stdout + r.stderr


def test_plan_the_control_tse_gets_60_s_to_exit_and_boot_1s_the_benchs_normal_10():
    """the control's only change is FX_GLIDE_STATS, which v56k_bench's close_wait_s reads and nothing in
    this stack does: neither 094i nor 0.1.105 holds the string"""
    b1, b2 = _cells("b1_tse"), _cells("b2_tse")
    assert len(b1) == len(b2) == 1 and b1[0][1:4] == b2[0][1:4] == ["serioussam2:opengl-speed+ours", "1024x768", 32]
    e1, e2 = _env_of(b1[0]), _env_of(b2[0])
    assert e1 == {} and list(e2) == ["FX_GLIDE_STATS"]
    # v56k_bench imports its siblings by name, so it is asked in a python of its own
    code = ("import sys,json; sys.dont_write_bytecode=True; sys.path.insert(0, sys.argv[1]); import v56k_bench as v; "
            "print(json.dumps([v.close_wait_s(json.loads(sys.argv[2])), v.close_wait_s(json.loads(sys.argv[3]))]))")
    r = subprocess.run([sys.executable, "-B", "-c", code, str(REPO / "scripts" / "benchmarks"), json.dumps(e1),
                        json.dumps(e2)], capture_output=True, text=True, timeout=120)
    assert json.loads(r.stdout) == [10, 60], r.stderr
    for rel in (LINKS[0], LINKS[3]):
        p = REPO / rel
        if p.is_file():
            b = p.read_bytes()
            assert b"FX_GLIDE_STATS" not in b and "FX_GLIDE_STATS".encode("utf-16-le") not in b, rel


# =================================================================== run_gate.sh, python3 recorded
SHIM = r'''#!/bin/bash
# stands in for python3: records the command and answers like the tool would, talks to nothing
line="$*"
case "$*" in *v56k_aa_round.py*)
  line="$* #ENV G=${V56K_CLEANROOM_GLIDE:-} I=${V56K_CLEANROOM_ICD:-} D=${V56K_ALLOW_ICD_DOWNGRADE:-}";;
esac
printf '%s\n' "$line" >> "$SHIM_LOG"
count() { local f="$SHIM_DIR/$1.n" n; n=$(( $(cat "$f" 2>/dev/null || echo 0) + 1 )); echo $n > "$f"; echo $n; }
case "$*" in
  *"putback.py local "*) echo "LOCAL (shim)"; exit ${SHIM_PB_LOCAL_RC:-0};;
  *"putback.py running "*)
    n=$(count running)
    for k in ${SHIM_PB_RUNNING_FAIL_AT:-}; do
      [ "$k" = "$n" ] && { echo "RUNNING: hl.exe on 192.168.1.124 (shim)"; exit 1; }
    done
    echo "RUNNING: no game and no vcr-kmd tool (shim)"; exit 0;;
  *"putback.py close "*) echo "CLOSE (shim)"; exit ${SHIM_PB_CLOSE_RC:-0};;
  *"putback.py tse save "*)
    set -- $*
    while [ $# -gt 0 ] && [ "$1" != save ]; do shift; done
    rc=${SHIM_PB_SAVE_RC:-0}
    [ "$rc" = 0 ] && echo '{"shim": true}' > "$2.json"
    echo "TSE SAVE (shim)"; exit $rc;;
  *"putback.py tse check "*) echo "TSE CHECK (shim)"; exit ${SHIM_PB_TSE_RC:-0};;
  *"rtcssum.py --plan"*) echo "PLAN OK (shim)"; exit 0;;
  *rtcssum.py*) echo "summary (shim)" > "$(dirname "${@: -1}")/icd0105_rtcs/summary.txt" 2>/dev/null; exit ${SHIM_SUM_RC:-0};;
  *box_state.py*)
    case "${SHIM_BASE:-A}:$*" in
      A:*"--icd aa5b20e2"*|B:*"--icd c8a1f86d"*) echo "BOX STATE: as found (shim)"; exit 0;;
    esac
    echo "BOX STATE: 2 difference(s) (shim)"; exit 1;;
  *local_glides.py*) echo "LOCAL GLIDES: none (shim)"; exit 0;;
  *"gatebox.py hold"*)
    n=$(count hold)
    for k in ${SHIM_HOLD_FAIL_AT:-}; do
      [ "$k" = "$n" ] && { echo "HOLD: !!! 192.168.1.124 is held by someone else (shim)"; exit 3; }
    done
    echo "HOLD: held (shim)"; exit 0;;
  *restore_icd.py*--local)
    if [ -n "${SHIM_SLOW_RESTORE:-}" ]; then echo "RESTORING" >> "$SHIM_LOG"; sleep "$SHIM_SLOW_RESTORE"; fi
    exit 0;;
  *snap.py*)
    set -- $*
    while [ $# -gt 0 ] && [[ "$1" != *snap.py ]]; do shift; done
    tag=$3 rc=0
    for kv in ${SHIM_SNAP_RCS:-}; do [ "${kv%%=*}" = "$tag" ] && rc=${kv#*=}; done
    echo "SNAP $tag: exit $rc (shim)"; exit $rc;;
  *v56k_aa_round.py*)
    for r in ${SHIM_SLEEP_ROUNDS:-}; do
      case "$*" in *"/round_$r") echo "SLEEPING $r" >> "$SHIM_LOG"; sleep 60; exit 0;; esac
    done
    for kv in ${SHIM_FAIL_ROUNDS:-}; do
      r=${kv%%=*} rc=1; [ "$r" != "$kv" ] && rc=${kv#*=}
      case "$*" in *"/round_$r")
        [ "$rc" = 10 ] && echo "  !!! cs_post2 failed: THE BOARD IS WEDGED (shim)"
        exit $rc;;
      esac
    done
    exit 0;;
esac
exit 0
'''


def _step_repo(tmp):
    _need_dlls()
    root = (tmp / "repo").resolve()
    e = root / EREL
    e.mkdir(parents=True)
    for f in ("run_gate.sh", "snap.py", "putback.py", "rtcssum.py"):
        shutil.copy(STEP / f, e / f)
    for f in STEP.glob("cells_*.json"):
        shutil.copy(f, e / f.name)
    for rel in LINKS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).symlink_to(REPO / rel)
    for rel in STUBS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    bindir = tmp / "bin"
    bindir.mkdir()
    (bindir / "python3").write_text(SHIM)
    (bindir / "python3").chmod(0o755)
    (tmp / "shim").mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SHIM_", "DRY_", "V56K_", "RTCS_"))}
    env.update(PATH=f"{bindir}:{os.environ['PATH']}", SHIM_LOG=str(tmp / "calls.log"), SHIM_DIR=str(tmp / "shim"))
    return root, e, env


def _calls(tmp):
    p = tmp / "calls.log"
    return p.read_text().splitlines() if p.exists() else []


def _run_step(tmp, kill_in=None, sig=signal.SIGTERM, second=False, **shim):
    """run_gate.sh with python3 recorded; kill_in=<round>: <sig> to the whole step once that round's
    v56k_aa_round runs; second=True: then (or, with no kill_in, at the end of a whole run) <sig> to bash
    alone while the put-back restores the ICD"""
    tmp = tmp.resolve()
    root, e, env = _step_repo(tmp)
    env.update({f"SHIM_{k.upper()}": str(v) for k, v in shim.items()})
    if kill_in:
        env["SHIM_SLEEP_ROUNDS"] = kill_in
    p = subprocess.Popen(["bash", str(e / "run_gate.sh")], cwd=str(root), env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        if kill_in:
            end = time.time() + 60
            while f"SLEEPING {kill_in}" not in _calls(tmp):
                assert p.poll() is None and time.time() < end, "the step never reached " + kill_in
                time.sleep(0.05)
            os.killpg(p.pid, sig)
        if second:
            end = time.time() + 60
            while "RESTORING" not in _calls(tmp):
                assert p.poll() is None and time.time() < end, "the put-back never restored the ICD"
                time.sleep(0.05)
            os.kill(p.pid, sig)
        out, _ = p.communicate(timeout=180)
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    return p.returncode, out, _calls(tmp), e


def _tokens(calls):
    """the calls that matter, in order: H (the step's 240-min hold), R30 (the put-back's), R720 (the hold kept
    when the box is not put back), REL (release by name), RUN? (putback.py running), W (a step's work: tse
    save, profclear, sysicd <md5>, round <name> <reboot|same>, snap <tag>, prof <round>), the put-back's
    LOCAL, CLOSE, TSECHECK (putback.py), GLIDES (gatebox.py glides --clean) and RESTORE <md5> (its ICD),
    SUM (rtcssum.py)"""
    out, holders, envs = [], set(), {}
    for c in calls:
        m = re.search(rf"gatebox\.py hold --by ({HOLDER}) (\d+) ", c)
        if m:
            holders.add(m[1])
            out.append(("H",) if m[2] == "240" else (f"R{m[2]}",))
            continue
        m = re.search(rf"gatebox\.py release --by ({HOLDER})$", c)
        if m:
            holders.add(m[1])
            out.append(("REL",))
            continue
        if re.search(r"gatebox\.py (hold|release)|deployhold\.py", c):
            out.append(("HOLD?", c))
            continue
        m = re.search(r"v56k_aa_round\.py (.*)--outdir \S*/round_(\S+) #ENV G=(\S*) I=(\S*) D=(\S*)$", c)
        if m:
            out.append(("W", f"round {m[2]}", "same" if "--no-reboot" in m[1] else "reboot"))
            envs[m[2]] = (m[3], m[4], m[5], "--cfg 5 " in m[1])
            continue
        m = re.search(r"restore_icd\.py --icd \S+ --want (\S+)( --local)?$", c)
        if m:
            out.append(("RESTORE", m[1]) if m[2] else ("W", f"sysicd {m[1]}"))
            continue
        m = re.search(r"snap\.py \S*/snap_(\S+) (\S+) --host 192\.168\.1\.124$", c)
        if m:
            assert m[1] == m[2], c
            out.append(("W", f"snap {m[2]}"))
            continue
        for pat, tok in ((r"putback\.py running --host 192\.168\.1\.124$", ("RUN?",)),
                         (r"putback\.py tse save \S*/tse_persist_before\.ini --host 192\.168\.1\.124$",
                          ("W", "tse save")),
                         (r"putback\.py local /\S*/icd0105_rtcs$", ("LOCAL",)),
                         (r"putback\.py close --host 192\.168\.1\.124$", ("CLOSE",)),
                         (r"putback\.py tse check \S*/tse_persist_before\.ini --host 192\.168\.1\.124$",
                          ("TSECHECK",)),
                         (r"putback\.py", ("PUTBACK?",)),
                         (r"gatebox\.py glides --clean$", ("GLIDES",)),
                         (r"gatebox\.py profclear", ("W", "profclear")),
                         (r"gatebox\.py proffetch \S+ \S*/cells_(\S+)\.json$", "prof"),
                         (r"rtcssum\.py --plan", ("PLAN",)), (r"rtcssum\.py ", ("SUM",)),
                         (r"gatebox\.py alive", ("ALIVE",))):
            m = re.search(pat, c)
            if m:
                out.append(("W", f"prof {m[1]}") if tok == "prof" else tok)
                break
    return out, holders, envs


def _plan():
    """the full step, in order: nothing may run at the start (RUN?, before the hold), TSE's settings
    recorded first, and every ICD swap after a check that nothing runs"""
    t = [("PLAN",), ("RUN?",), ("H",), ("H",), ("W", "tse save"), ("H",), ("W", "profclear")]
    for r, md5, boot in (("sys_105a", "a73eb2b5", "reboot"), ("sys_104", "c8a1f86d", "same"),
                         ("sys_105b", "a73eb2b5", "same")):
        t += [("H",), ("RUN?",), ("W", f"sysicd {md5}"), ("W", f"round {r}", boot)]
    for r in ("rt_105a", "rt_104", "rt_105b"):
        t += [("H",), ("W", f"round {r}", "same"), ("W", f"prof {r}")]
    for b, xs in ((1, ("b1_pre", "S0T", "b1_tse", "S1", "b1_post", "S2")),
                  (2, ("b2_pre", "C0T", "b2_tse", "C1", "b2_post", "C2"))):
        t += [("H",), ("RUN?",), ("W", "sysicd a73eb2b5")]
        for x in xs:
            t += [("H",), ("W", f"snap {x}") if x[0] in "SC" else
                  ("W", f"round {x}", "reboot" if x in REBOOTS else "same")]
    return t


# the put-back as it should run: this host's processes, the box's games, TSE's settings, then the swap
PUTBACK_OK = [("R30",), ("LOCAL",), ("CLOSE",), ("TSECHECK",), ("GLIDES",)]
END_OK = PUTBACK_OK + [("RESTORE", "aa5b20e2"), ("SUM",), ("REL",)]


def _upto(tok, nth=1):
    """the plan up to its nth `tok`"""
    p = _plan()
    at = [i for i, t in enumerate(p) if t == tok][nth - 1]
    return p[:at + 1]


def _split(toks):
    r = toks.index(("R30",))
    return toks[:r], toks[r:]


def test_step_full_run_order_holds_reboots_and_arms(tmp_path):
    rc, out, calls, e = _run_step(tmp_path)
    assert rc == 0, out
    toks, holders, envs = _tokens(calls)
    run, end = _split(toks)
    assert run == _plan()
    assert end == END_OK
    assert len(holders) == 1, holders
    assert not [t for t in toks if t[0] in ("HOLD?", "ALIVE")]   # no other hold, no glideprobe between rounds
    rounds = [t[1].split()[1] for t in run if t[0] == "W" and t[1].startswith("round ")]
    assert rounds == list(GOAL_A + GOAL_B)
    # three safe-reboots: goal A's boot, and one at the start of each goal-B boot - so the two boots of the
    # diagnosis differ only in the TSE cell's FX_GLIDE_STATS (finding 5 of the 2026-12-23 review)
    assert [t[1].split()[1] for t in run if t[0] == "W" and t[1].startswith("round ") and t[2] == "reboot"] \
        == list(REBOOTS)
    # every ICD swap follows a check that nothing runs on the box, and TSE's settings are recorded before
    # any round
    for i, t in enumerate(run):
        if t[0] == "W" and t[1].startswith("sysicd "):
            assert run[i - 1] == ("RUN?",), (i, run[i - 3:i + 1])
    assert run.index(("W", "tse save")) < min(i for i, t in enumerate(run) if t[0] == "W" and t[1].startswith("round "))
    # no TSE round before goal A has ended, and Counter-Strike's rounds before RtCW's
    assert rounds.index("b1_tse") > max(rounds.index(r) for r in GOAL_A)
    assert max(rounds.index(r) for r in GOAL_A[:3]) < min(rounds.index(r) for r in GOAL_A[3:])
    g094i = str(REPO / LINKS[3]).replace(str(REPO), "")
    for r, (g, i, d, cfg5) in envs.items():
        assert g.endswith(g094i) and cfg5, (r, g)
        want_i = {"rt_105a": "opengl32_retail_v0.1.105_a73eb2b5.dll", "rt_105b": "opengl32_retail_v0.1.105_a73eb2b5.dll",
                  "rt_104": "opengl32_retail_v0.1.104.dll"}.get(r)
        assert (i.endswith(want_i) if want_i else i == ""), (r, i)
        assert d == ("1" if r == "rt_104" else ""), (r, d)


def test_step_puts_back_the_baseline_it_found(tmp_path):
    rc, out, calls, e = _run_step(tmp_path, base="B")
    assert rc == 0, out
    toks, _, _ = _tokens(calls)
    assert _split(toks)[1] == PUTBACK_OK + [("RESTORE", "c8a1f86d"), ("SUM",), ("REL",)]


@pytest.mark.parametrize("rnd,rc,said", [("sys_104", 1, "round sys_104 did not finish"),
                                         ("rt_104", 6, "FROZEN"),
                                         ("b1_tse", 1, "round b1_tse did not finish"),
                                         ("b2_pre", 2, "safe-reboot refused"),
                                         ("b1_post", 10, "THE BOARD IS WEDGED")])
def test_step_stops_after_a_round_that_did_not_finish(tmp_path, rnd, rc, said):
    rc_, out, calls, e = _run_step(tmp_path, fail_rounds=f"{rnd}={rc}")
    assert rc_ == 1, out
    assert said in out, out
    run, end = _split(_tokens(calls)[0])
    want = _upto(("W", f"round {rnd}", "reboot" if rnd in REBOOTS else "same"))
    if rnd.startswith("rt_"):
        want += [("W", f"prof {rnd}")]      # the failed round's frame records are still fetched: no launch
    assert run == want
    assert end == END_OK
    assert "the rest of the step is skipped (no further launch)" in out


@pytest.mark.parametrize("tag,rc,stops,said", [("S0T", 3, True, "a game or a vcr-kmd tool is running"),
                                                ("S1", 2, True, "FROZEN"),
                                                ("C1", 4, True, "snapshot C1 exit 4"),
                                                ("C0T", 5, True, "vcrctl did not answer - it may be stuck in the kernel"),
                                                ("S2", 6, True, "THE BOARD IS NOT WELL"),
                                                ("C2", 1, False, "an item could not be read")])
def test_step_snapshot_that_finds_the_box_wrong_stops_the_step(tmp_path, tag, rc, stops, said):
    rc_, out, calls, e = _run_step(tmp_path, snap_rcs=f"{tag}={rc}")
    assert said in out, out
    run, end = _split(_tokens(calls)[0])
    if stops:
        assert rc_ == 1
        assert run == _upto(("W", f"snap {tag}"))
    else:
        assert rc_ == 0
        assert run == _plan()
    assert end == END_OK


@pytest.mark.parametrize("local,close,tse,swap,kept,said", [
    (1, 0, 0, False, True, "are NOT swapped back under it"),          # this step's own round/bench still runs
    (0, 1, 0, False, True, "are NOT swapped back under it"),          # a game would not close on WM_CLOSE
    (0, 2, 0, False, True, "are NOT swapped back under it"),          # PROCLIST could not say
    (0, 3, 0, True, True, "a vcr-kmd tool still runs on .124"),       # only a tool: the files are put back
    (0, 0, 3, False, True, "TSE's settings are NOT known to be as found"),   # Serious Sam runs again
    (0, 0, 1, True, False, "TSE's settings are NOT known to be as found"),   # not put back: said, exit 1
])
def test_step_put_back_never_swaps_under_a_running_game_and_keeps_the_hold(tmp_path, local, close, tse, swap,
                                                                             kept, said):
    """finding 1 of the 2026-12-23 review: the put-back swapped the ICD and deleted the Glide copies with no
    look at what still ran, then released the hold"""
    rc, out, calls, e = _run_step(tmp_path, pb_local_rc=local, pb_close_rc=close, pb_tse_rc=tse)
    assert rc == 1, out
    assert said in out, out
    run, end = _split(_tokens(calls)[0])
    assert run == _plan()
    want = [("R30",), ("LOCAL",)] + ([] if local else [("CLOSE",)]) \
        + ([("TSECHECK",)] if not local and close in (0, 3) else [])
    if swap:
        want += [("GLIDES",), ("RESTORE", "aa5b20e2")]
    want += [("R720",)] if kept else []
    want += [("SUM",)] + ([] if kept else [("REL",)])
    assert end == want
    assert any("box_state.py" in c for c in calls) and any("local_glides.py" in c for c in calls)
    if not swap:
        # the commands to finish it by hand, the release by this step's holder name last
        assert re.search(r"!!!   python3 \S*/restore_icd\.py --icd \S+ --want aa5b20e2 --local", out), out
        assert re.search(rf'!!!   python3 \S*/gatebox\.py release --by "{HOLDER}"', out), out


def test_step_refuses_to_start_while_something_runs_on_the_box(tmp_path):
    rc, out, calls, e = _run_step(tmp_path, pb_running_fail_at="1")
    assert rc == 1 and "a game or a vcr-kmd tool runs on .124, or it could not be asked - not run" in out, out
    assert _tokens(calls)[0] == [("PLAN",), ("RUN?",)]              # no hold, no put-back: nothing was touched


def test_step_never_swaps_the_icd_while_something_runs(tmp_path):
    """the 3rd look (1 = the start, 2 = sys_105a's swap, 3 = sys_104's) finds a game: no swap, no round"""
    rc, out, calls, e = _run_step(tmp_path, pb_running_fail_at="3")
    assert rc == 1 and "the ICD is not swapped under it - the rest of the step is skipped" in out, out
    run, end = _split(_tokens(calls)[0])
    assert run == _upto(("RUN?",), 3)
    assert end == END_OK


def test_step_tse_settings_that_cannot_be_recorded_stop_it_before_any_round(tmp_path):
    rc, out, calls, e = _run_step(tmp_path, pb_save_rc=2)
    assert rc == 1 and "TSE's settings could not be recorded before any run" in out, out
    run, end = _split(_tokens(calls)[0])
    assert run == _upto(("W", "tse save"))
    assert end == [t for t in END_OK if t != ("TSECHECK",)]     # no record: nothing to check against


def test_step_hold_refused_before_a_round_stops_it(tmp_path):
    # hold 1 = the start, 2 = TSE's settings' step, 3 = profclear's, 4 = sys_105a's, 5 = sys_104's
    rc, out, calls, e = _run_step(tmp_path, hold_fail_at="5")
    assert rc == 1 and "autodeploy hold could not be refreshed before sys_104" in out, out
    run, end = _split(_tokens(calls)[0])
    assert run == _upto(("W", "round sys_105a", "reboot")) + [("H",)]
    assert end[-1] == ("REL",)


@pytest.mark.parametrize("sig,code", [(signal.SIGTERM, 143), (signal.SIGINT, 130), (signal.SIGHUP, 129),
                                      (signal.SIGUSR1, 138), (signal.SIGALRM, 142), (signal.SIGPROF, 155)])
def test_step_signal_mid_round_puts_the_box_back_from_the_exit_trap(tmp_path, sig, code):
    rc, out, calls, e = _run_step(tmp_path, kill_in="b1_tse", sig=sig)
    assert rc == code, out
    run, end = _split(_tokens(calls)[0])
    assert run == _upto(("W", "round b1_tse", "same"))       # nothing launched after the signal
    assert end == PUTBACK_OK + [("RESTORE", "aa5b20e2"), ("REL",)]
    assert f"SIG{sig.name[3:]} at" in out


def test_step_a_second_signal_during_the_put_back_is_ignored(tmp_path):
    rc, out, calls, e = _run_step(tmp_path, kill_in="rt_104", second=True, slow_restore="3")
    assert rc == 143, out
    assert "a signal came while the box is being put back - ignored" in out
    toks = _tokens(calls)[0]
    assert _split(toks)[1] == PUTBACK_OK + [("RESTORE", "aa5b20e2"), ("REL",)]
    assert any("box_state.py" in c for c in calls[calls.index("RESTORING"):])   # the put-back went on


def test_step_a_signal_during_the_put_back_at_the_end_is_ignored(tmp_path):
    """no signal before it: the put-back at the end of a whole run quiets the signals itself"""
    rc, out, calls, e = _run_step(tmp_path, second=True, slow_restore="3")
    assert rc == 0, out
    assert "a signal came while the box is being put back - ignored" in out
    toks = _tokens(calls)[0]
    assert _split(toks)[1] == END_OK
    assert any("box_state.py" in c for c in calls[calls.index("RESTORING"):])   # the put-back went on


@pytest.mark.parametrize("left", ["round_sys_105a", "tse_persist_before.ini.json", "putback_close.txt"])
def test_step_refuses_a_folder_holding_an_earlier_run(tmp_path, left):
    root, e, env = _step_repo(tmp_path.resolve())
    (e / left).mkdir() if left.startswith("round_") else (e / left).write_text("{}")
    r = subprocess.run(["bash", str(e / "run_gate.sh")], cwd=str(root), env=env, capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 1 and "is from an earlier run of this step" in r.stdout
    assert not [c for c in _calls(tmp_path.resolve()) if re.search(r"v56k_aa_round|gatebox\.py hold|putback\.py", c)]


# =================================================================== DRY_RUN=1, for real
NETCMDS = ("ping", "curl", "wget", "nc", "ncat", "ssh", "scp", "smbclient", "nmap", "telnet", "rsync")


def test_dry_run_plans_every_round_and_reaches_nothing(tmp_path, netguard):
    _need_dlls()
    tmp = tmp_path.resolve()
    bindir = tmp / "bin"
    bindir.mkdir()
    pylog, hits, sitelog = tmp / "py.log", tmp / "hits.txt", tmp / "site.log"
    (bindir / "python3").write_text(
        "#!/bin/bash\nprintf '%s\\n' \"$*\" >> \"$RTCS_PY_LOG\"\n"
        f"export PYTHONPATH=\"{netguard[0]['PYTHONPATH']}\" PYTHONDONTWRITEBYTECODE=1\n"
        f"exec \"{sys.executable}\" \"$@\"\n")
    for n in NETCMDS:
        (bindir / n).write_text(f"#!/bin/bash\nprintf '%s %s\\n' {n} \"$*\" >> \"$RTCS_NET_HITS\"\nexit 1\n")
    for f in bindir.iterdir():
        f.chmod(0o755)
    listing = lambda: sorted((str(p.relative_to(STEP)), p.stat().st_size, p.stat().st_mtime_ns)  # noqa: E731
                             for p in STEP.rglob("*"))
    before = listing()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SHIM_", "DRY_", "V56K_", "RTCS_"))}
    env.update(PATH=f"{bindir}:{os.environ['PATH']}", DRY_RUN="1", DRY_OUT=str(tmp / "out"), RTCS_PY_LOG=str(pylog),
               RTCS_NET_HITS=str(hits), RTCS_SITE_LOG=str(sitelog))
    r = subprocess.run(["bash", str(RUN)], cwd=str(tmp), env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "DRY RUN OK: 12 of 12 rounds planned, 6 snapshots, no box contact" in r.stdout
    assert "GUARD: nothing tried to leave the process (rc 0)" in (tmp / "out" / "putback_plan.txt").read_text()
    assert len(re.findall(r"^PUTBACK PLAN: ", r.stdout, re.M)) == 5
    assert not (hits.exists() and hits.read_text().strip()), hits.read_text()
    calls = pylog.read_text().splitlines()
    assert len(sitelog.read_text().splitlines()) == len(calls)     # the audit hook was in every python3
    assert not [c for c in calls if re.search(r"box_state|gatebox|restore_icd|icdlog|deployhold|local_glides", c)]
    guarded = [c for c in calls if not c.startswith("-c ")]
    assert guarded and all(c.split()[0].endswith("checks/guard.py") for c in guarded), guarded
    for rnd in GOAL_A + GOAL_B:
        log = (tmp / "out" / f"round_{rnd}.log").read_text()
        assert "GUARD: nothing tried to leave the process (rc 0)" in log, rnd
        assert len(re.findall(r"v56k_bench\.py --host 192\.168\.1\.124 ", log)) == len(_cells(rnd)), rnd
        boot = "with its safe-reboot" if rnd in REBOOTS else "--no-reboot"
        assert re.search(rf"DRY \(planned, not run\): round {rnd} - {len(_cells(rnd))} cell\(s\), {boot}", r.stdout)
    assert "FX_GLIDE_STATS=" in (tmp / "out" / "round_b2_tse.log").read_text()
    assert "FX_GLIDE_STATS" not in (tmp / "out" / "round_b1_tse.log").read_text()
    assert listing() == before                                       # nothing written in the step's folder


# =================================================================== rtcssum.py on synthetic folders
FIELDS = ["title", "engine", "api", "avg_fps", "frames", "seconds", "glide3x_md5", "icd_md5", "status", "notes",
          "mem_avail_mb"]
MD5 = {"r": "a73eb2b53d134e16d83e492016f6dbf2", "o": "c8a1f86d84f149cb9de5e269db243ae5"}
G094I = "877684c2b8fd60dd92fa6a5c9699aeb0"
VER = {"r": "0.1.105", "o": "0.1.104"}
# Counter-Strike by position in a round: the gate's sys_105a (fast) and sys_104 (after the forced kills)
CS_FAST = (51.2, 109.8, 129.5, 130.2, 130.4, 130.5, 130.1, 130.6, 130.3)
CS_SLOW = (54.4, 81.1, 84.7, 92.5, 97.1, 100.0, 101.0, 101.4, 101.9)
BASE_PROCS = ("System", "smss.exe", "csrss.exe", "winlogon.exe", "services.exe", "lsass.exe", "svchost.exe",
              "explorer.exe", "retro_agent.exe")


@pytest.fixture(scope="module")
def mk():
    pytest.importorskip("PIL", reason="checks/mksyn.py, whose ICD-log blocks these use, imports Pillow")
    for p in (GATE / "checks" / "mksyn.py", RTM / "prof_rtm_08.txt.stk.xz", GATE / "prof" / "rt16_o4.txt.stk.xz"):
        if not p.is_file():
            pytest.skip(f"SKIPPED LOUDLY: {p} is not in this tree - rtcssum.py's verdicts were NOT checked")
    return _load("icd0105_mksyn_t", GATE / "checks" / "mksyn.py")


def _cell(rd, cell, fps, icd, *, tse=False, game_log=None, log="", notes="", status="ok", rc=0, mem=174):
    name = cell[0]
    d = rd / name
    d.mkdir()
    glide, engine = (("-", f"SeriousSam.exe (OUR h5 glide3x md5 {G094I[:8]} game-local in Bin)") if tse
                     else (G094I, "x"))
    with open(d / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerow({"title": cell[1], "engine": engine, "api": "x", "avg_fps": f"{fps:.3f}", "frames": "",
                    "seconds": "", "glide3x_md5": glide, "icd_md5": icd, "status": status, "notes": notes,
                    "mem_avail_mb": mem})
    if game_log:
        (d / "game.log").write_text(game_log)
    (rd / f"{name}.log").write_text(f"[20:00:00] {name}\n{log}")
    return {"name": name, "title": cell[1], "res": cell[2], "depth": cell[3], "extra": cell[4],
            "fps": round(fps, 1), "seconds": 45.0, "bench_rc": rc}


# run_one's line after a RtCW cell (perf_1221/icd0105/round_main_105a/rt16_r1.log): its cleanup always says
# something, so a measured RtCW cell without it had its taskkill time out
RT_CLEANUP = ("[17:02:45]     cleanup: wolfconfig_mp.cfg: put back, 8927 bytes, read back; wolfconfig.cfg: as it "
              "was\n")


def _tse_close(close, wait):
    """(cell log, notes, status, detached) as v56k_bench's run_one leaves them"""
    forced = f"SeriousSam.exe was still running {wait} s after WM_CLOSE and was FORCE-killed"
    cleanup = "[20:10:00]     cleanup: PersistentSymbols.ini restored (21539 B, read back)\n"
    return {"forced": (f"[20:09:57]     !! {forced}\n{cleanup}", forced, "ok", False),
            "clean": (cleanup, "", "ok", True),
            "nocleanup": ("", "", "ok", False),           # measured, taskkill timed out: no word on the row
            "unkillable": ("    -> hung-unkillable  SeriousSam.exe ignored taskkill for 30 s\n",
                           "SeriousSam.exe ignored taskkill for 30 s; log stopped at: x", "hung-unkillable",
                           False)}[close]


def _ring(boot_count, lines):
    hdr = (f"#vcrlog boot_count={boot_count} version=1 entries=16384 next_seq={len(lines) + 1} "
           f"created=01dd925ea664cb2c\n")
    body = "".join(f"{i}\t{1000 * i}\t{src}\t{lvl}\t300\t{pid}\t00000000\t00000000\t00000000\t00000000\t{msg}\n"
                   for i, (src, lvl, pid, msg) in enumerate(lines, 1))
    return hdr + body


def _snaps(root, b1, b2):
    """the six snapshots: S1 (after a forced TSE run) shows a new process, less memory, more CPU, the FIFO
    guard's resets and the zombie lines in the ring; C0T has no CPU sample (typeperf failed)"""
    ring = {1: [(1, 2, 4, "boot: miniport up"), (1, 2, 4, "mode set done")], 2: [(1, 2, 4, "boot: miniport up")]}
    runs = {"S0T": 8, "S1": 0, "S2": 5, "C0T": 8, "C1": 0, "C2": 5}
    for tag in SNAPS:
        boot = 1 if tag.startswith("S") else 2
        forced = (b1 if boot == 1 else b2)[0] == "forced"
        after = tag in ("S1", "S2", "C1", "C2")
        for i in range(runs[tag]):
            ring[boot] += [(1, 1, 600 + i, "hwcext 17"), (1, 2, 600 + i, "mode set done")]
        if tag in ("S1", "C1"):
            ring[boot] += [(1, 2, 380, "SLI/AA off: display reset")]
            if forced:
                ring[boot] += [(1, 1, 380, "Glide pid 380 gone (exited - a zombie): slot forgotten, its 14 views died "
                                           "with it"),
                               (1, 1, 380, "engine reset (stale command FIFO): idle again")]
        ring[boot] += [(1, 3 if tag != "S2" else 1, 900, "FIFO query @6: both FIFOs off")]
        d = root / f"snap_{tag}"
        d.mkdir()
        procs = [{"pid": 4 + 8 * i, "name": n, "threads": 10, "parent_pid": 0} for i, n in enumerate(BASE_PROCS)]
        if boot == 1 and after and forced:
            procs.append({"pid": 1500, "name": "dwwin.exe", "threads": 3, "parent_pid": 4})
        (d / "proclist.json").write_text(json.dumps(procs))
        slow = after and forced
        (d / "sysinfo.json").write_text(json.dumps({"memory": {"total_mb": 255, "avail_mb": 169 if slow else 174,
                                                               "load_percent": 33 if slow else 31,
                                                               "total_page_mb": 620, "avail_page_mb": 480}}))
        (d / "displaycfg.json").write_text(json.dumps({"width": 1024, "height": 768, "bpp": 32, "refresh": 85}))
        if tag != "C0T":
            cpu = (14.5, 12.0, 17.0) if slow else (3.2, 2.0, 5.0)
            (d / "perf.json").write_text(json.dumps({"samples": 6, "used": 5, "counters": dict(
                {k: {"mean": 0.4, "min": 0.0, "max": 1.0, "n": 5} for k in RS.PERF_KEYS},
                cpu_pct={"mean": cpu[0], "min": cpu[1], "max": cpu[2], "n": 5}, dpc_pct=None)}))
        (d / "vcrctl_info.txt").write_text(json.dumps({"cmd": "info", "ok": True, "cur": 5, "exclusive_pid": 0,
                                                       "hwc_requests": 40 + len(ring[boot]), "flags": "0x2000",
                                                       "log_next_seq": len(ring[boot]) + 1, "edid": "(dropped)"}) + "\n")
        (d / "vcrctl_fifo.txt").write_text(json.dumps({"cmd": "fifo", "ok": True, "op": "query", "answer": "idle",
                                                       "owners": 0, "forgotten": 0, "slots": [],
                                                       "resets": 1 if slow else 0, "fails": 0, "refusals": 0}) + "\n")
        (d / "vcrctl_clock.txt").write_text(json.dumps({"cmd": "clock", "ok": False,
                                                        "error": "unknown command or missing arguments"}) + "\n")
        (d / f"ring_rtcs_{tag}.txt").write_text(_ring(200 + boot, ring[boot]))
        (d / "snap.json").write_text(json.dumps({"tag": tag, "items": {"proclist.json": {"status": "ok"}}}))


def _syn(tmp, mk, *, sys104_first=None, rt_stall=False, b1=("forced", "slow"), b2=("clean", "fast"),
         pre1="fast", post1_runs=5):
    """a synthetic step folder; b1/b2 = (how the boot's TSE run closed, the CS regime after it)"""
    root = tmp / "step"
    root.mkdir(parents=True)
    for f in STEP.glob("cells_*.json"):
        shutil.copy(f, root / f.name)
    lg = mk.Log()
    rt_i = iter(range(1, 9))
    for rnd, dll in (("sys_105a", "r"), ("sys_104", "o"), ("sys_105b", "r"), ("rt_105a", "r"), ("rt_104", "o"),
                     ("rt_105b", "r")):
        rd = root / f"round_{rnd}"
        rd.mkdir()
        rec, logb = [], []
        for pos, cell in enumerate(_cells(rnd)):
            name = cell[0]
            if rnd.startswith("sys_"):
                fps = sys104_first if (name == "cs_o1" and sys104_first) else CS_FAST[pos]
                rec.append(_cell(rd, cell, fps, MD5[dll]))
                logb += lg.block("cs", dll, [mk.ZERO], detach=True)
                continue
            game = "421 frames, 4.1 seconds: 101.0 fps"
            if name != "rt16_warm":
                i = next(rt_i)
                src, gl = RTM / f"prof_rtm_{i:02d}.txt.stk.xz", RTM / "round" / f"rtm_{i:02d}"
                if rt_stall and name == "rt16_o4":       # the gate's own stalled 0.1.104 run (body 46 fps)
                    src, gl = GATE / "prof" / "rt16_o4.txt.stk.xz", GATE / "round_main_104" / "rt16_o4"
                text = sorted(gl.glob("*.log"))[0].read_text(errors="replace")
                game = [x for x in text.splitlines() if " frames, " in x and "seconds:" in x][-1].strip()
                (root / "prof").mkdir(exist_ok=True)
                shutil.copy(src, root / "prof" / f"{name}.txt.stk.xz")
            rec.append(_cell(rd, cell, float(game.split()[-2]), MD5[dll], log=RT_CLEANUP,
                             game_log=f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {VER[dll]}]\n{game}\n"))
            logb += lg.block("rt16", dll, [mk.ZERO], detach=True)
        (rd / "round.json").write_text(json.dumps({"cells": rec}))
        (root / f"icdlog_{rnd}.log").write_text("\n".join(logb) + "\n")
    for boot, (close, regime) in ((1, b1), (2, b2)):
        for phase in ("pre", "tse", "post"):
            rnd = f"b{boot}_{phase}"
            if phase == "tse" and close == "notrun":
                continue
            rd = root / f"round_{rnd}"
            rd.mkdir()
            rec, logb = [], []
            cells = _cells(rnd)
            if phase == "post" and boot == 1:
                cells = cells[:post1_runs]
            for pos, cell in enumerate(cells):
                if phase == "tse":
                    log, notes, status, detach = _tse_close(close, 10 if boot == 1 else 60)
                    rec.append(_cell(rd, cell, 53.4, MD5["r"], tse=True, log=log, notes=notes, status=status))
                    logb += lg.block("tse", "r", [mk.TSE_END] if detach else [], detach=detach)
                    continue
                slow = (phase == "post" and regime == "slow") or (phase == "pre" and boot == 1 and pre1 == "slow")
                rec.append(_cell(rd, cell, (CS_SLOW if slow else CS_FAST)[pos], MD5["r"], mem=169 if slow else 174))
                logb += lg.block("cs", "r", [mk.ZERO], detach=True)
            (rd / "round.json").write_text(json.dumps({"cells": rec}))
            (root / f"icdlog_{rnd}.log").write_text("\n".join(logb) + "\n")
    _snaps(root, b1, b2)
    (root / "box_state_before.txt").write_text("BASELINE: ICD aa5b20e2 everywhere, system32 Glide d2c099dc - put "
                                               "back at the end\n")
    (root / "box_state_after.txt").write_text("BOX STATE: as found\n")
    (root / "local_glides_after.txt").write_text("LOCAL GLIDES: none - as found\n")
    return root


def _sum(netguard, root, d3=None):
    if d3 is None:
        if not D3REDO.is_file():
            pytest.skip(f"SKIPPED LOUDLY: {D3REDO} is not in this tree - the full verdict was NOT checked")
        d3 = D3REDO
    r = _py(netguard, SUM, root, "--d3redo", d3)
    text = (root / "summary.txt").read_text() if (root / "summary.txt").exists() else ""
    assert text, r.stdout + r.stderr
    return r.returncode, text


def _crit(text, name):
    rows = [x for x in text.splitlines() if re.match(rf"^(PASS|FAIL|NO VERDICT) +{re.escape(name)}\b", x)]
    assert len(rows) == 1, (name, rows)
    return rows[0]


def _diag(text):
    return text[text.index("== DIAGNOSIS"):text.index("== snapshots, boot 1")]


GATE_DRIVER = r'''
import json, sys, importlib.util
from pathlib import Path
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("gs_t", sys.argv[1])
gs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gs)
gs.ROUNDS = (("sys_105a", "r"), ("sys_104", "o"), ("sys_105b", "r"), ("rt_105a", "r"), ("rt_104", "o"), ("rt_105b", "r"))
gs.PLAN = {("cs", "r"): 4, ("cs", "o"): 4, ("rt16", "r"): 4, ("rt16", "o"): 4}
gs.PLAN_PROOF = {}
rtm = gs.load_module("analyse_rtmodes", gs.EVID / "perf_1221" / "rtmodes" / "analyse_rtmodes.py")
cs = gs.cells(Path(sys.argv[2]), rtm)
lab = dict(gs.GROUPS)
out = []
for g in ("cs", "rt16"):
    v, t = gs.speed(cs, g, lab[g], [])
    out.append(f"{v:<10s}  {t}")
print(json.dumps(out))
'''


def test_sum_a_clean_fast_regime_gets_gatesums_own_verdicts_and_the_full_pass(tmp_path, mk, netguard):
    root = _syn(tmp_path, mk)
    rc, text = _sum(netguard, root)
    assert rc == 0, text[-3000:]
    assert _crit(text, "speed cs").startswith("PASS")
    assert _crit(text, "speed rt16").startswith("PASS")
    assert "(demo-body fps from the frame records)" in _crit(text, "speed rt16")
    assert _crit(text, "cells").startswith("PASS") and _crit(text, "icd log").startswith("PASS")
    assert text.rstrip().splitlines()[-1].startswith("== ICD 0.1.105 FULL VERDICT: PASS - 16 of 16")
    # the very lines gatesum.py's speed() gives for these rounds, called by the test on its own
    drv = tmp_path / "gatedrv.py"
    drv.write_text(GATE_DRIVER)
    r = _py(netguard, drv, GATE / "gatesum.py", root)
    for line in json.loads(r.stdout):
        assert line in text.splitlines(), line


def test_sum_a_round_still_warming_up_is_no_verdict(tmp_path, mk, netguard):
    root = _syn(tmp_path, mk, sys104_first=120.0)                   # 8 % below the round's fastest
    rc, text = _sum(netguard, root)
    assert rc == 1
    row = _crit(text, "speed cs")
    assert row.startswith("NO VERDICT") and "still warming up in sys_104" in row
    assert re.search(r"FULL VERDICT: NOT PASSED - .*speed cs - Counter-Strike 1\.6 1024x768x32 here: NO VERDICT",
                     text)


def test_sum_the_gates_misread_rtcw_record_is_re_aligned_not_a_stall(tmp_path, mk, netguard):
    """0.1.104's rt16_o4 in the release gate read 45.97 fps and was called a stall: its window held the
    map load, because the frame after the load was not under 1 ms (gatesum.py RT_ALIGN_MAX,
    2026-12-23). Re-aligned to the game's own clock it reads 106.00, and RtCW gets its verdict"""
    root = _syn(tmp_path, mk, rt_stall=True)
    rc, text = _sum(netguard, root)
    row = _crit(text, "speed rt16")
    assert row.startswith("PASS") and "re-aligned to the game's clock: rt16_o4" in row, row
    assert re.search(r"^rt16_o4 +game +[\d.]+ +body +106\.00  \(re-aligned to the game's clock: load frame 76, "
                     r"not the finder's 12", text, re.M), text
    assert not re.search(r"speed rt16[^;]* here: NO VERDICT", text.splitlines()[-1]), text.splitlines()[-1]


TWEAK = r'''
import sys, importlib.util
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("rtcssum_t", sys.argv[1])
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
orig = rs.gatesum
def tweaked():
    gs = orig()
    gs.CS_CLIMB = float(sys.argv[4])
    gs.SPREAD_MAX = dict(gs.SPREAD_MAX, rt16=float(sys.argv[5]))
    return gs
rs.gatesum = tweaked
sys.exit(rs.main(["rtcssum.py", sys.argv[2], "--d3redo", sys.argv[3]]))
'''


def test_sum_its_thresholds_are_gatesums_not_copies(tmp_path, mk, netguard):
    """a first timed run 2.5 % below its round's fastest passes gatesum's 3 % CS_CLIMB; with gatesum's
    CS_CLIMB at 1 % (and its rt16 ceiling at 0.01 %) rtcssum's verdicts move with it"""
    if not D3REDO.is_file():
        pytest.skip(f"SKIPPED LOUDLY: {D3REDO} is not in this tree")
    root = _syn(tmp_path, mk, sys104_first=127.3)
    _, text = _sum(netguard, root)
    assert _crit(text, "speed cs").startswith("PASS") and _crit(text, "speed rt16").startswith("PASS")
    drv = tmp_path / "tweak.py"
    drv.write_text(TWEAK)
    _py(netguard, drv, SUM, root, D3REDO, "0.01", "0.0001")
    text = (root / "summary.txt").read_text()
    assert _crit(text, "speed cs").startswith("NO VERDICT") and "still warming up in sys_104" in _crit(text, "speed cs")
    assert _crit(text, "speed rt16").startswith("NO VERDICT")


def test_sum_the_full_verdict_needs_the_d3redos_fourteen(tmp_path, mk, netguard):
    if not D3REDO.is_file():
        pytest.skip(f"SKIPPED LOUDLY: {D3REDO} is not in this tree")
    root = _syn(tmp_path, mk)
    bad = tmp_path / "d3_fail.txt"
    bad.write_text(D3REDO.read_text().replace("PASS        speed q2 -", "FAIL        speed q2 -"))
    rc, text = _sum(netguard, root, bad)
    assert rc == 1 and "not PASS in the d3redo summary: speed q2 - Quake II 1024x768x32" in text.splitlines()[-1]
    short = tmp_path / "d3_short.txt"
    short.write_text("\n".join(x for x in D3REDO.read_text().splitlines() if not x.startswith("PASS        speed q2")))
    rc, text = _sum(netguard, root, short)
    assert rc == 1 and "holds 15 required criteria" in text.splitlines()[-1]
    rc, text = _sum(netguard, root, tmp_path / "absent.txt")
    assert rc == 1 and "unreadable" in text.splitlines()[-1]


@pytest.mark.parametrize("b1,b2,head,says", [
    (("forced", "slow"), ("clean", "fast"),
     "boot 1 - TSE forced, Counter-Strike after it REPRODUCED; boot 2 (control) - TSE clean, Counter-Strike after "
     "it NOT REPRODUCED; control valid",
     ("REPRODUCED: Counter-Strike was slower after boot 1's FORCE-killed TSE run",
      "The clean-exit control AVOIDED the slowdown",
      "Together: the slowdown followed the forced kill and not the clean exit")),
    (("forced", "fast"), ("clean", "fast"),
     "boot 1 - TSE forced, Counter-Strike after it NOT REPRODUCED; boot 2 (control) - TSE clean",
     ("NOT REPRODUCED: Counter-Strike kept its speed after boot 1's FORCE-killed TSE run",
      "one forced TSE kill did not slow Counter-Strike")),
    (("forced", "slow"), ("forced", "fast"), "boot 2 (control) - TSE forced, Counter-Strike after it NOT REPRODUCED; "
     "control void", ("CONTROL VOID: boot 2's TSE run FORCE-killed even with 60 s to exit",)),
    (("forced", "slow"), ("nocleanup", "fast"), "boot 2 (control) - TSE kill-timeout",
     ("CONTROL VOID: boot 2's TSE run measured, but its taskkill timed out",)),
    (("forced", "slow"), ("unkillable", "fast"), "control void", ("could not be killed (hung-unkillable)",)),
    (("forced", "slow"), ("notrun", "fast"), "boot 2 (control) - TSE not run", ("CONTROL VOID: boot 2's TSE run did not run",)),
    (("forced", "slow"), ("forced", "slow"), "control void",
     ("CONTROL VOID: boot 2's TSE run FORCE-killed even with 60 s to exit",)),
    (("forced", "slow"), ("clean", "slow"), "boot 2 (control) - TSE clean, Counter-Strike after it REPRODUCED; "
     "control valid", ("The clean-exit control did NOT avoid the slowdown",
                       "Together: Counter-Strike slowed after a TSE run whether or not that run was force-killed")),
    # finding 6 of the 2026-12-23 review: with boot 1's run NOT forced there is no contrast - the old wording
    # called boot 2 a control that "AVOIDED the slowdown" here
    (("clean", "slow"), ("clean", "fast"), "boot 1 - TSE clean, Counter-Strike after it REPRODUCED; boot 2 "
     "(control) - TSE clean, Counter-Strike after it NOT REPRODUCED; control no contrast",
     ("so this run did NOT test a forced kill",
      "NO CONTRAST: boot 2's TSE run exited by itself, but boot 1's was not a FORCE-killed run either: it exited "
      "by itself too",
      "Together: both TSE runs exited by themselves and only boot 1 slowed, so what differed between the boots "
      "was not a forced kill")),
    (("clean", "slow"), ("clean", "slow"), "boot 1 - TSE clean, Counter-Strike after it REPRODUCED; boot 2 "
     "(control) - TSE clean, Counter-Strike after it REPRODUCED; control no contrast",
     ("so this run did NOT test a forced kill", "NO CONTRAST",
      "Together: Counter-Strike slowed after both TSE runs and neither was force-killed")),
    (("clean", "fast"), ("clean", "fast"), "control no contrast", ("NO CONTRAST",)),
    (("nocleanup", "slow"), ("clean", "fast"), "boot 1 - TSE kill-timeout",
     ("Boot 1's TSE run: measured, but its taskkill timed out",
      "NO CONTRAST: boot 2's TSE run exited by itself, but boot 1's was not a FORCE-killed run either (measured, "
      "but its taskkill timed out")),
])
def test_sum_diagnosis(tmp_path, mk, netguard, b1, b2, head, says):
    root = _syn(tmp_path, mk, b1=b1, b2=b2)
    _, text = _sum(netguard, root)
    d = _diag(text)
    heads = [x for x in text.splitlines() if x.startswith("== DIAGNOSIS RESULT:")]
    assert len(heads) == 2 and heads[0] == heads[1] and head in heads[0], heads
    for s in says:
        assert s in d, (s, d)
    if "control valid" not in heads[0]:                 # no control: nothing is said to be avoided or not
        assert "AVOIDED" not in d and "did NOT avoid" not in d, d
    assert "No cause is claimed" in d
    assert not re.search(r"\bbecause\b|\bcaused by\b|\bthe cause is\b", d, re.I)


def test_sum_diagnosis_unclear_and_no_data(tmp_path, mk, netguard):
    root = _syn(tmp_path / "a", mk, pre1="slow")                    # boot 1 already slow before the TSE
    _, text = _sum(netguard, root)
    assert "boot 1 - TSE forced, Counter-Strike after it UNCLEAR" in text
    assert "the boot was not in the fast regime before the TSE" in _diag(text)
    root = _syn(tmp_path / "b", mk, post1_runs=2)
    _, text = _sum(netguard, root)
    assert "boot 1 - TSE forced, Counter-Strike after it NO DATA" in text


def test_sum_snapshot_differences_are_shown_and_not_explained(tmp_path, mk, netguard):
    root = _syn(tmp_path, mk)
    _, text = _sum(netguard, root)
    snaps = text[text.index("== snapshots, boot 1"):text.index("== snapshots, boot 2")]
    blk = snaps[snaps.index("-- S0T -> S1"):snaps.index("-- S1 -> S2")]
    assert "appeared: dwwin.exe" in blk
    assert "WARN x1: Glide pid 380 gone (exited - a zombie)" in blk
    assert "new in this boot's ring (INFO): SLI/AA off: display reset" in blk
    assert re.search(r"memory avail_mb +174 +169 +169 *\n", snaps)
    assert re.search(r"fifo resets +0 +1 +1 *\n", snaps)
    assert "clock result=(ok:false)" in snaps.split("unchanged:")[1]    # an old vcrctl: said, not compared
    s2 = snaps[snaps.index("-- S1 -> S2"):]
    assert "(the snapshot's own) FIFO query @6" in s2           # the snapshot's own WARN-level query line
    assert re.search(r"perf cpu_pct +3\.2 \(2-5\) +14\.5 \(12-17\) +14\.5 \(12-17\) *\n", snaps)
    assert "perf dpc_pct=-" in snaps.split("unchanged:")[1]          # a counter typeperf could not read
    boot2 = text[text.index("== snapshots, boot 2"):]
    assert re.search(r"perf cpu_pct +- +3\.2 \(2-5\) +3\.2 \(2-5\) *\n", boot2)   # C0T's sample failed: "-"
    # no S0: b1_pre's safe-reboot would leave it in goal A's boot
    assert "== snapshots, boot 1: S0T after b1_pre, S1 after the TSE run, S2 after b1_post  (S0T and C0T" in text
    assert "== snapshots, boot 2: C0T after b2_pre, C1 after the TSE run, C2 after b2_post\n" in text


def test_close_of_reads_the_benchs_own_words(tmp_path):
    rd = tmp_path / "round_x"
    rd.mkdir()
    rec = []
    for name, close in (("a", "forced"), ("b", "clean"), ("c", "nocleanup"), ("d", "unkillable")):
        log, notes, status, _ = _tse_close(close, 10)
        rec.append(_cell(rd, [name, "serioussam2:opengl-speed+ours", "1024x768", 32, []], 53.0, MD5["r"], tse=True,
                         log=log, notes=notes, status=status))
    rec.append(_cell(rd, ["e", "serioussam2:opengl-speed+ours", "1024x768", 32, []], 53.0, MD5["r"], tse=True,
                     log=_tse_close("clean", 10)[0], rc=1))
    (rd / "f.log").write_text("FX_GL_FORCE_16BPP_TEXTURES=0\n    cleanup: x\n")   # a bare FORCE is no kill
    rec.append({"name": "f", "bench_rc": 0})
    (rd / "round.json").write_text(json.dumps({"cells": rec}))
    got = {n: RS.close_of(rd, n, cleanup=True) for n in "abcde"}
    assert got == {"a": "forced", "b": "clean", "c": "kill-timeout", "d": "unkillable", "e": "unknown"}
    assert RS.close_of(rd, "c") == "clean"              # without the cleanup rule: a title with no cleanup step
    assert RS.close_of(rd, "zz") == "not run"
    assert RS.close_of(rd, "f", cleanup=True) == "unknown"   # no results.csv: never "forced", never "clean"


CLEANUP_DRIVER = r'''
import json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import v56k_bench as v
out = {}
for spec in json.loads(sys.argv[2]):
    tid, _, api = spec.partition(":")
    t = v.TITLES[tid](api) if api else v.TITLES[tid]()
    c = getattr(t, "cleanup", None)
    out[tid] = {"cleanup": c is not None, "kept": len(getattr(t, "kept_cfgs", ()) or ()),
                "seriousSam": isinstance(t, v.SeriousSam)}
print(json.dumps(out))
'''


def test_close_of_cleanup_titles_are_the_benchs(tmp_path, netguard):
    """CLEANUP_TIDS (a measured cell with no cleanup line = its taskkill timed out) holds exactly the titles
    of this step whose v56k_bench title has a cleanup step that always says something: SeriousSam.cleanup
    ("restored", "removed again", "nothing kept"), and RtCW's put_back_configs, one phrase per kept config"""
    specs = sorted({c[1] for f in STEP.glob("cells_*.json") for c in json.loads(f.read_text())})
    drv = tmp_path / "cleanupdrv.py"
    drv.write_text(CLEANUP_DRIVER)
    r = _py(netguard, drv, REPO / "scripts" / "benchmarks", json.dumps(specs + ["serioussam"]))
    got = json.loads(r.stdout.strip().splitlines()[-1])
    assert set(got) == {"cs16", "rtcw", "serioussam2", "serioussam"}, got
    for tid, g in got.items():
        assert g["cleanup"] == (tid in RS.CLEANUP_TIDS), (tid, g)
        if g["cleanup"]:
            assert g["seriousSam"] or g["kept"] > 0, (tid, g)


def test_sum_a_goal_a_close_that_was_not_clean_fails_the_full_verdict(tmp_path, mk, netguard):
    """finding 7 of the 2026-12-23 review: goal A must run in a boot free of forced kills - a forced RtCW
    close, or a RtCW cell whose taskkill timed out (no cleanup line), was only a note"""
    root = _syn(tmp_path, mk)
    assert RS.forced_in(root, list(GOAL_A)) == []
    log = root / "round_rt_104" / "rt16_o2.log"
    log.write_text(log.read_text().replace(
        "    cleanup:", "    !! WolfMP.exe was still running 10 s after WM_CLOSE and was FORCE-killed\n"
        "[17:02:45]     cleanup:"))
    log = root / "round_rt_105b" / "rt16_r3.log"
    log.write_text(log.read_text().replace(RT_CLEANUP, ""))
    log = root / "round_sys_104" / "cs_o2.log"                        # Counter-Strike has no cleanup step:
    assert "cleanup" not in log.read_text()                          # no line there is no finding
    assert RS.forced_in(root, list(GOAL_A)) == [("rt_104", "rt16_o2", "forced"),
                                                ("rt_105b", "rt16_r3", "kill-timeout")]
    rc, text = _sum(netguard, root)
    assert rc == 1, text[-3000:]
    assert _crit(text, "speed cs").startswith("PASS") and _crit(text, "speed rt16").startswith("PASS")
    last = text.rstrip().splitlines()[-1]
    assert last.startswith("== ICD 0.1.105 FULL VERDICT: NOT PASSED - ")
    assert "a goal-A close was not clean (rt_104/rt16_o2 forced, rt_105b/rt16_r3 kill-timeout)" in last, last


def test_sum_a_goal_b_run_on_another_glide_is_left_out(tmp_path, mk, netguard):
    """finding 10 of the 2026-12-23 review: phase_runs takes gatesum.cells' Glide check - 094i by the row's
    md5, or (TSE's row carries none) by the engine text"""
    root = _syn(tmp_path, mk)
    p = root / "round_b1_post" / "cs_post3" / "results.csv"
    p.write_text(p.read_text().replace(G094I, "d2c099dc" + "0" * 24))
    p = root / "round_b2_tse" / RS.TSE_NAME[2] / "results.csv"
    p.write_text(p.read_text().replace(f"OUR h5 glide3x md5 {G094I[:8]}", "glide3x from system32"))
    _, text = _sum(netguard, root)
    d = _diag(text)
    assert "cs_post3: Glide d2c099dc is not 094i 877684c2" in d, d
    assert re.search(r"2 +tse +b2_tse .*problems: Glide - is not 094i 877684c2", d), d
    assert d.count("is not 094i") == 2                               # the other runs: 094i, by md5 or by name


def test_regime_marks():
    assert RS.regime([130.0], [54, 80, 84, 92, 97], 130.6)[0] == "REPRODUCED"
    assert RS.regime([130.0], [54, 110, 129, 130, 128.5], 130.6)[0] == "NOT REPRODUCED"
    assert RS.regime([130.0], [54, 110, 120, 121, 122], 130.6)[0] == "UNCLEAR"      # 6 % below: between marks
    assert RS.regime([100.0], [54, 110, 129, 130, 130], 130.6)[0] == "UNCLEAR"      # slow before the TSE
    assert RS.regime([], [54, 110, 129, 130, 130], 130.6)[0] == "NO DATA"
    assert RS.regime([130.0], [54, 110], 130.6)[0] == "NO DATA"


# =================================================================== snap.py against a fake agent
SNAP_DRIVER = r"""
import asyncio, json, sys, importlib.util
from pathlib import Path
sys.dont_write_bytecode = True
step, out, tag, scenario, EDID = sys.argv[1:6]
opts = dict(a.split("=", 1) for a in sys.argv[6:])
spec = importlib.util.spec_from_file_location("rtcs_snap_t", step + "/snap.py")
snap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(snap)
ar = snap.load_round_module()
sent, nproc = [], [0]
if "limit" in opts:
    snap.EXEC_LIMIT_S = float(opts["limit"])
HDR = '"(PDH-CSV 4.0) (Pacific Standard Time)(480)",' + ",".join(
    '"\\\\XP124' + p + '"' for p, _ in snap.PERF_COUNTERS)
# % processor time's first row is no interval (100 %); the rest: 3 4 3 5 2
ROWS = [[99.99999582575137, 9, 1, 1, 1500, 62914560, 4299161]] + [
    [c, 1, 0.2, 0.4, 1200, 62914560, 4299161] for c in (3, 4, 3, 5, 2)]
def perf_csv():
    out = ["", HDR]
    for i, r in enumerate(ROWS):
        vals = [("-1" if (scenario == "perfneg" and k == 3) else repr(float(v))) for k, v in enumerate(r)]
        out.append('"12/23/2026 10:00:%02d.125",' % i + ",".join('"%s"' % v for v in vals))
    return "\r\n".join(out + ["", "Exiting, please wait...", "The command completed successfully.", ""])
async def cmd(ip, c, timeout=90, payload=None):
    sent.append(c)
    if c == "PING":
        return 0x01, b"PONG"
    if c == "PROCLIST":
        nproc[0] += 1
        first = nproc[0] == 1
        if scenario == "badproc" and first:
            return ar.RESP_ERROR, b"ERR"
        extra = {("game", True): ["hl.exe"], ("tool", True): ["glideprobe.exe"],
                 ("toolend", False): ["vcrctl.exe"], ("gameend", False): ["SeriousSam.exe"],
                 ("hangtool", False): ["vcrctl.exe"]}.get((scenario, first), [])
        names = ["System", "explorer.exe", "retro_agent.exe"] + extra
        return 0x01, json.dumps([{"pid": 4 * i + 4, "name": n, "threads": 5, "parent_pid": 0}
                                 for i, n in enumerate(names)]).encode()
    if c == "SYSINFO":
        return 0x01, b'{"memory":{"total_mb":255,"avail_mb":174,"load_percent":31}}'
    if c == "DISPLAYCFG get":
        return 0x01, b'{"width":1024,"height":768,"bpp":32,"refresh":85}'
    if c == snap.PERF_CMD:
        if scenario == "perfraise":
            raise ConnectionResetError("reset")
        if scenario == "perffail":
            return 0x01, b"Error: No valid counters.\r\n"
        return 0x01, perf_csv().encode()
    if c.startswith("EXEC C:\\vcr\\vcrctl.exe "):
        sub = c.split()[-1]
        if scenario in ("hang", "hangtool") and sub == "info":
            raise asyncio.TimeoutError()
        if scenario == "nojson" and sub == "info":
            return 0x01, b"(no output)"
        if scenario == "oldvcrctl" and sub == "fifo":
            return 0x01, b'{"cmd":"fifo","ok":false,"error":"unknown command or missing arguments"}\r\n'
        if sub == "fifo" and "fifo" in opts:
            return 0x01, (opts["fifo"] + "\r\n").encode()
        extra = ',"edid":"%s"' % EDID if sub == "info" else ""
        return 0x01, ('{"cmd":"%s","ok":true%s}\r\n' % (sub, extra)).encode()
    if c.startswith("EXEC cmd /c C:\\vcr\\vcrctl.exe log > "):
        return 0x01, b""
    if c.startswith("DOWNLOAD C:\\vcr\\ring_"):
        return 0x01, b"#vcrlog boot_count=7 version=1 entries=16384 next_seq=2 created=0\n1\t1\t1\t2\t1\t4\t0\t0\t0\t0\tup\n"
    raise AssertionError("not a planned query: " + c)
ar.cmd = cmd
if scenario in ("dead", "diesafter"):
    pings = []
    async def alive(ip, tries=3):
        sent.append("PING")
        pings.append(1)
        return scenario == "diesafter" and len(pings) == 1     # diesafter: gone only by the closing PING
    ar.alive = alive
rc = asyncio.run(snap.snapshot("192.0.2.1", Path(out), tag, ar))
print(json.dumps({"rc": rc, "sent": sent}))
"""
SERIAL = b"SERIAL123456"


def _edid():
    b = bytearray(128)
    b[0:8] = bytes([0, 255, 255, 255, 255, 255, 255, 0])
    b[72:90] = bytes([0, 0, 0, 0xFF, 0]) + SERIAL + b"\n"
    b[127] = (-sum(b[:127])) & 0xFF
    return b.hex()


def _snap(tmp, netguard, scenario, tag="S1", **opts):
    tmp.mkdir(parents=True, exist_ok=True)
    drv = tmp / "snapdrv.py"
    drv.write_text(SNAP_DRIVER)
    out = tmp / f"snap_{tag}"
    r = _py(netguard, drv, STEP, out, tag, scenario, _edid(), *(f"{k}={v}" for k, v in opts.items()))
    assert r.returncode == 0, r.stderr[-3000:]
    res = json.loads(r.stdout.strip().splitlines()[-1])
    rec = json.loads((out / "snap.json").read_text())
    return res["rc"], res["sent"], rec, out


PLANNED = ["PING", "PROCLIST", "SYSINFO", "DISPLAYCFG get", SN.PERF_CMD, r"EXEC C:\vcr\vcrctl.exe info",
           r"EXEC C:\vcr\vcrctl.exe clock", r"EXEC C:\vcr\vcrctl.exe fifo",
           r"EXEC cmd /c C:\vcr\vcrctl.exe log > C:\vcr\ring_rtcs_S1.txt 2>&1", r"DOWNLOAD C:\vcr\ring_rtcs_S1.txt",
           "PROCLIST", "PING"]
AFTER_HANG = PLANNED[:6] + ["PROCLIST", "PING"]       # no clock, fifo or ring after a hung info


def test_snap_asks_only_the_planned_reads_and_never_keeps_the_serial(tmp_path, netguard):
    rc, sent, rec, out = _snap(tmp_path, netguard, "ok")
    assert rc == 0 and sent == PLANNED
    vc = [c.split("vcrctl.exe ")[1].split()[0] for c in sent if "vcrctl.exe " in c]
    assert vc == ["info", "clock", "fifo", "log"]           # no --guard, no set/restore/mark/reset-engine
    assert not [c for c in sent if re.match(r"(REGWRITE|REGDELETE|UPLOAD|DELETE|LAUNCH|REBOOT|FILECOPY)", c)]
    # typeperf reads PDH counters to its stdout: no -o file, no -cf list, no WMI (no wmic, so no wmiprvse.exe)
    assert re.fullmatch(r'EXEC cmd /c typeperf( "\\[^"]+")+ -si 1 -sc 6', SN.PERF_CMD), SN.PERF_CMD
    assert {k: v["status"] for k, v in rec["items"].items()} == {
        "proclist.json": "ok", "sysinfo.json": "ok", "displaycfg.json": "ok", "perf.csv": "ok",
        "vcrctl_info.txt": "ok", "vcrctl_clock.txt": "ok", "vcrctl_fifo.txt": "ok", "ring_rtcs_S1.txt": "ok",
        "proclist_end.json": "ok"}
    info = (out / "vcrctl_info.txt").read_text()
    assert SERIAL.hex() not in info.lower() and SERIAL.decode() not in info
    assert '"edid"' in info and (out / "ring_rtcs_S1.txt").read_text().startswith("#vcrlog")
    pf = json.loads((out / "perf.json").read_text())
    assert pf["samples"] == 6 and pf["used"] == 5
    assert pf["counters"]["cpu_pct"] == {"mean": 3.4, "min": 2.0, "max": 5.0, "n": 5}   # the 100 % row left out
    assert pf["counters"]["cache_mb"]["mean"] == 60.0 and pf["counters"]["interrupts_per_s"]["mean"] == 1200.0
    assert "board_alarm" not in rec and "hung" not in rec and "stuck" not in rec


@pytest.mark.parametrize("scenario,rc,sent,word", [("game", 3, ["PING", "PROCLIST"], "hl.exe running"),
                                                   ("tool", 3, ["PING", "PROCLIST"], "glideprobe.exe running"),
                                                   ("badproc", 3, ["PING", "PROCLIST"], "could not say"),
                                                   ("dead", 2, ["PING"], "did not answer")])
def test_snap_stops_when_a_game_or_tool_runs_or_the_agent_is_gone(tmp_path, netguard, scenario, rc, sent, word):
    """finding 2 of the 2026-12-23 review: a vcrctl.exe or glideprobe.exe left running (one stuck in the
    kernel) was not in the running set"""
    rc_, sent_, rec, out = _snap(tmp_path, netguard, scenario)
    assert (rc_, sent_) == (rc, sent)
    assert word in rec["stopped"]
    assert not (out / "vcrctl_info.txt").exists()


def test_snap_an_agent_gone_by_the_end_of_the_reads_stops_the_step(tmp_path, netguard):
    rc, sent, rec, out = _snap(tmp_path, netguard, "diesafter")
    assert (rc, sent) == (2, PLANNED)
    assert "stopped answering during the snapshot" in rec["stopped"]


@pytest.mark.parametrize("scenario,rc,key,word", [("toolend", 5, "stuck", "vcrctl.exe still running"),
                                                  ("gameend", 3, "stopped", "serioussam.exe running at the end")])
def test_snap_a_tool_or_game_at_the_closing_proclist(tmp_path, netguard, scenario, rc, key, word):
    rc_, sent, rec, out = _snap(tmp_path, netguard, scenario)
    assert (rc_, sent) == (rc, PLANNED)
    assert word in rec[key]
    assert json.loads((out / "proclist_end.json").read_text())


def test_snap_an_old_or_hung_vcrctl_is_recorded_and_not_retried(tmp_path, netguard):
    """finding 2 of the 2026-12-23 review: a hung vcrctl was exit 1 and the step went on"""
    rc, sent, rec, out = _snap(tmp_path / "a", netguard, "oldvcrctl")
    assert rc == 1 and sent == PLANNED
    assert rec["items"]["vcrctl_fifo.txt"]["status"] == "UNREADABLE" and "ok:false" in rec["items"]["vcrctl_fifo.txt"]["why"]
    assert "board_alarm" not in rec                         # an old vcrctl's answer is never judged
    rc, sent, rec, out = _snap(tmp_path / "b", netguard, "hang")
    assert rc == 5 and "vcrctl info did not answer" in rec["hung"]
    assert sent == AFTER_HANG                               # clock, fifo and the ring not asked after a hang
    assert rec["items"]["vcrctl_fifo.txt"]["status"] == "NOT ASKED"
    assert rec["items"]["ring_rtcs_S1.txt"]["status"] == "NOT ASKED"
    rc, sent, rec, out = _snap(tmp_path / "e", netguard, "hangtool")    # ... and still running at the end
    assert rc == 5 and rec["hung"] and "vcrctl.exe still running" in rec["stuck"]
    # the agent's EXEC answers a command it ended at its 60 s limit with whatever it printed, no marker:
    # an answer with no JSON is a hang when it took that long (here the limit is moved to 5 s: 0 s counts)
    rc, sent, rec, out = _snap(tmp_path / "c", netguard, "nojson", limit=5)
    assert rc == 5 and sent == AFTER_HANG
    assert "counted as a hang" in rec["items"]["vcrctl_info.txt"]["why"]
    assert rec["items"]["vcrctl_clock.txt"]["status"] == "NOT ASKED"
    rc, sent, rec, out = _snap(tmp_path / "d", netguard, "nojson")      # a quick answer with no JSON: go on
    assert rc == 1 and sent == PLANNED
    assert rec["items"]["vcrctl_info.txt"]["status"] == "UNREADABLE"
    assert rec["items"]["vcrctl_fifo.txt"]["status"] == "ok"


ALARMS = [  # (fifo answer, alarm?, what the alarm names) - vcrctl.c cmd_fifo's fields
    ({"cmd": "fifo", "ok": True, "op": "query", "result": 0, "answer": "nothing", "fails": 0, "owners": 0}, False, ""),
    ({"cmd": "fifo", "ok": True, "result": 1, "answer": "reset"}, False, ""),       # recorded: the guard's @1
    ({"cmd": "fifo", "ok": True, "result": 2, "owners": 0}, False, ""),
    ({"cmd": "fifo", "ok": True, "result": 3}, False, ""),
    ({"cmd": "fifo", "ok": True, "result": 4}, False, ""),
    ({"cmd": "fifo", "ok": False, "result": 5, "fails": 1}, True, "result 5 RESET_FAILED"),
    ({"cmd": "fifo", "ok": True, "result": 6}, True, "result 6 GAVE_UP"),
    ({"cmd": "fifo", "ok": True, "result": 7}, True, "result 7 NO_BUS"),
    ({"cmd": "fifo", "ok": False, "result": 8}, True, "result 8 BAD_REQUEST"),
    ({"cmd": "fifo", "ok": True, "result": 9}, True, "result 9 NOT_VOODOO"),
    ({"cmd": "fifo", "ok": True, "result": 12}, True, "not a result this step knows"),
    ({"cmd": "fifo", "ok": True, "result": "x"}, True, "is not a number"),
    ({"cmd": "fifo", "ok": True, "result": 0, "fails": 2}, True, "fails 2"),
    ({"cmd": "fifo", "ok": True, "result": 2, "owners": 1, "owner_pid": 1234}, True, "owners 1 (pid 1234)"),
    ({"cmd": "fifo", "ok": True, "result": 0, "status_before": {"raw": "0xa1f", "busy": 1, "cmd0_busy": 1},
      "status_after": {"raw": "0xa1f", "busy": 1, "cmd0_busy": 1}}, True, "busy in both status reads (0xa1f, 0xa1f)"),
    ({"cmd": "fifo", "ok": True, "result": 0, "status_before": {"raw": "0x1f", "cmd1_busy": 1},
      "status_after": {"raw": "0x1f", "cmd1_busy": 1}}, True, "busy in both status reads"),
    ({"cmd": "fifo", "ok": True, "result": 0, "status_before": {"raw": "0xa1f", "cmd0_busy": 1},
      "status_after": {"raw": "0x1f", "cmd0_busy": 0}}, False, ""),                # drained between the reads
    ({"cmd": "fifo", "ok": False, "error": "unknown command or missing arguments"}, False, ""),   # an old vcrctl
]


@pytest.mark.parametrize("answer,alarm,word", ALARMS)
def test_snap_board_alarm_judges_the_fifo_answer(answer, alarm, word):
    """finding 3 of the 2026-12-23 review: nothing looked at the board between rounds (the bench's
    board_alive runs only after a failed cell); the snapshot's FIFO query is that look"""
    got = SN.board_alarm(answer)
    assert bool(got) == alarm, (answer, got)
    assert word in (got or ""), got


def test_snap_a_board_that_is_not_well_is_exit_6_and_said(tmp_path, netguard):
    bad = json.dumps({"cmd": "fifo", "ok": False, "op": "query", "result": 5, "answer": "reset failed", "fails": 1,
                      "owners": 0})
    rc, sent, rec, out = _snap(tmp_path / "a", netguard, "ok", fifo=bad)
    assert rc == 6 and sent == PLANNED                       # every read still taken, the ring too
    assert "RESET_FAILED" in rec["board_alarm"] and rec["items"]["vcrctl_fifo.txt"]["status"] == "ok"
    rc, sent, rec, out = _snap(tmp_path / "b", netguard, "ok", fifo=json.dumps({"cmd": "fifo", "ok": True, "result": 1}))
    assert rc == 0 and "board_alarm" not in rec
    # several at once: the worst is the exit (2 > 5 > 3 > 6), and each is in snap.json
    rc, sent, rec, out = _snap(tmp_path / "c", netguard, "gameend", fifo=bad)
    assert rc == 3 and rec["board_alarm"] and rec["stopped"]
    rc, sent, rec, out = _snap(tmp_path / "d", netguard, "toolend", fifo=bad)
    assert rc == 5 and rec["board_alarm"] and rec["stuck"]
    assert [SN.worse(a, b) for a, b in ((0, 6), (6, 3), (3, 5), (5, 2), (1, 0), (6, 1))] == [6, 3, 5, 2, 1, 6]


@pytest.mark.parametrize("scenario,why", [("perffail", "fewer than 2 typeperf data rows: Error: No valid counters."),
                                          ("perfraise", "ConnectionResetError")])
def test_snap_a_cpu_sample_that_fails_is_recorded_and_the_snapshot_goes_on(tmp_path, netguard, scenario, why):
    rc, sent, rec, out = _snap(tmp_path, netguard, scenario)
    assert rc == 1 and sent == PLANNED
    assert rec["items"]["perf.csv"]["status"] == "UNREADABLE" and why in rec["items"]["perf.csv"]["why"]
    assert not (out / "perf.json").exists()


def test_snap_typeperf_is_read_by_position(tmp_path, netguard):
    """finding 9 of the 2026-12-23 review (no CPU item): a counter typeperf cannot read gives -1 in its column
    (and leaves the header) - read by position, it is None and the others keep their place"""
    rc, sent, rec, out = _snap(tmp_path, netguard, "perfneg")
    assert rc == 0
    c = json.loads((out / "perf.json").read_text())["counters"]
    assert c["dpc_pct"] is None and c["cpu_pct"]["mean"] == 3.4 and c["interrupts_per_s"]["mean"] == 1200.0
    assert [k for _, k in SN.PERF_COUNTERS] == list(RS.PERF_KEYS)          # rtcssum's rows are snap's counters
    hdr = '"(PDH-CSV 4.0)","a","b"\r\n'
    assert SN.parse_perf(hdr) is None and SN.parse_perf("") is None
    one = hdr + '"12/23/2026 10:00:00.1","5","6"\r\n'
    assert SN.parse_perf(one) is None                                      # one row: no measured interval
    two = one + '"12/23/2026 10:00:01.1","7"," "\r\n'
    p = SN.parse_perf(two)
    assert p["used"] == 1 and p["counters"]["cpu_pct"]["mean"] == 7.0 and p["counters"]["privileged_pct"] is None


def test_snap_never_overwrites_an_earlier_snapshot(tmp_path, netguard):
    out = tmp_path / "snap_S1"
    out.mkdir()
    (out / "snap.json").write_text("{}")
    r = _py(netguard, SNAP, out, "S1", "--host", "192.0.2.1")
    assert r.returncode == 4 and "not overwritten" in r.stdout
    assert (out / "snap.json").read_text() == "{}"
    r = _py(netguard, SNAP, tmp_path / "x", "S1;y")
    assert r.returncode == 2                                 # a tag of letters and digits only


# =================================================================== putback.py against a fake agent, and /proc
PUTBACK_DRIVER = r"""
import asyncio, json, sys, importlib.util
sys.dont_write_bytecode = True
step, spec_ = sys.argv[1], json.loads(sys.argv[2])
spec = importlib.util.spec_from_file_location("rtcs_putback_t", step + "/putback.py")
pb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pb)
ar = pb.snap.load_round_module()
ar.AAF_RETRY_S = 0.01
procs = spec_.get("procs", [[]])        # PROCLIST answers in turn, the last repeated; "ERR": an error answer
files = dict(spec_.get("files", {}))    # path -> hex (present), None (absent), "?" (a read that fails)
sticky = spec_.get("sticky", [])        # paths an UPLOAD or a delete does not change
sent, n = [], [0]
async def cmd(ip, c, timeout=90, payload=None):
    sent.append(c if payload is None else f"{c} <{payload.hex()}>")
    if c == "PROCLIST":
        i = min(n[0], len(procs) - 1)
        n[0] += 1
        if procs[i] == "ERR":
            return ar.RESP_ERROR, b"ERR"
        names = ["System", "explorer.exe", "retro_agent.exe"] + procs[i]
        return 0x01, json.dumps([{"pid": 8 + 4 * k, "name": x} for k, x in enumerate(names)]).encode()
    if c.startswith("DOWNLOAD "):
        v = files.get(c[len("DOWNLOAD "):])
        if v == "?":
            return ar.RESP_ERROR, b"Cannot open file: error 32"
        if v is None:
            return ar.RESP_ERROR, b"Cannot open file: error 2"
        return ar.RESP_OK_BINARY, bytes.fromhex(v)
    if c.startswith("UPLOAD "):
        if c[len("UPLOAD "):] not in sticky:
            files[c[len("UPLOAD "):]] = payload.hex()
        return ar.RESP_OK_TEXT, b"OK"
    if c.startswith('EXEC cmd /c if exist "'):
        if c.split('"')[1] not in sticky:
            files[c.split('"')[1]] = None
        return 0x00, b""
    if c.startswith('EXEC cmd /c taskkill /im "') and c.endswith('" 2>nul'):
        return 0x00, b"SUCCESS: Sent termination signal to the process."
    raise AssertionError("not a planned request: " + c)
ar.cmd = cmd
rc = pb.main(spec_["args"])
print(json.dumps({"rc": rc, "sent": sent, "files": files}))
"""
TSE_ROOT = r"C:\Games\SeriousSamSecondEncounter"
PERSIST, BENCH_INI, BENCH_BAT = (TSE_ROOT + r"\Scripts\PersistentSymbols.ini", TSE_ROOT + r"\Scripts\v56kbench.ini",
                                 TSE_ROOT + r"\V56KBENCH.BAT")
MINE, BENCHS = b"player: gfx_iRefreshRate=85; the player's own settings".hex(), b"bench: 1024x768 speed".hex()


def _pb(tmp, netguard, args, **spec):
    tmp.mkdir(parents=True, exist_ok=True)
    drv = tmp / "pbdrv.py"
    drv.write_text(PUTBACK_DRIVER)
    r = _py(netguard, drv, STEP, json.dumps(dict(spec, args=args)))
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-3000:]
    res = json.loads(r.stdout.strip().splitlines()[-1])
    no_force = [c for c in res["sent"] if re.search(r"(?i)(^|\s)/f(\s|$)|^PROCKILL|^DELETE |^REBOOT", c)
                and not c.startswith('EXEC cmd /c if exist "')]
    assert not no_force, no_force                       # never /f, never PROCKILL; the only /f is del's, below
    return res["rc"], res["sent"], res["files"], r.stdout


@pytest.mark.parametrize("procs,rc", [([[]], 0), ([["hl.exe"]], 1), ([["SeriousSam.exe"]], 1), ([["WolfMP.exe"]], 1),
                                      ([["doom3.exe"]], 1), ([["vcrctl.exe"]], 3), ([["glideprobe.exe"]], 3),
                                      ([["hl.exe", "vcrctl.exe"]], 1), (["ERR"], 2)])
def test_putback_running_names_games_and_tools(tmp_path, netguard, procs, rc):
    """findings 1 and 2 of the 2026-12-23 review: restore_icd.py's own list lacks serioussam.exe, wolfmp.exe
    and wolfsp.exe, and nothing counted a vcrctl.exe or glideprobe.exe left running"""
    rc_, sent, _, out = _pb(tmp_path, netguard, ["running", "--host", "192.0.2.1"], procs=procs)
    assert rc_ == rc and sent == ["PROCLIST"], out


def test_putback_close_sends_wm_close_only_and_waits(tmp_path, netguard):
    rc, sent, _, out = _pb(tmp_path / "a", netguard, ["close", "--host", "192.0.2.1", "--wait", "5", "--poll", "0.05"],
                           procs=[["hl.exe", "glideprobe.exe"], ["hl.exe", "glideprobe.exe"], ["glideprobe.exe"]])
    assert rc == 3, out                                  # the game ended; the tool is never closed
    assert sent == ["PROCLIST", 'EXEC cmd /c taskkill /im "hl.exe" 2>nul', "PROCLIST", "PROCLIST"]
    rc, sent, _, out = _pb(tmp_path / "b", netguard, ["close", "--host", "192.0.2.1", "--wait", "5", "--poll", "0.05"],
                           procs=[["SeriousSam.exe"], []])
    assert rc == 0 and sent == ["PROCLIST", 'EXEC cmd /c taskkill /im "serioussam.exe" 2>nul', "PROCLIST"], out
    rc, sent, _, out = _pb(tmp_path / "c", netguard, ["close", "--host", "192.0.2.1", "--wait", "0.3", "--poll", "0.05"],
                           procs=[["WolfMP.exe"]])
    assert rc == 1 and "still running 0 s after WM_CLOSE - NOT forced" in out, out
    assert sent.count('EXEC cmd /c taskkill /im "wolfmp.exe" 2>nul') == 1 and sent.count("PROCLIST") >= 3
    rc, sent, _, out = _pb(tmp_path / "d", netguard, ["close", "--host", "192.0.2.1"], procs=[["vcrctl.exe"]])
    assert rc == 3 and sent == ["PROCLIST"], out         # only a tool: nothing is sent to it
    rc, sent, _, out = _pb(tmp_path / "e", netguard, ["close", "--host", "192.0.2.1"], procs=["ERR"])
    assert rc == 2 and sent == ["PROCLIST"], out
    rc, sent, _, out = _pb(tmp_path / "f", netguard, ["close", "--host", "192.0.2.1", "--wait", "0.3", "--poll", "0.05"],
                           procs=[["hl.exe"], "ERR"])
    assert rc == 2 and "could not be read after the WM_CLOSE" in out, out


def _tse_saved(tmp, netguard, files):
    rec = tmp / "rec" / "tse_persist_before.ini"
    rec.parent.mkdir(parents=True, exist_ok=True)
    rc, sent, _, out = _pb(tmp / "save", netguard, ["tse", "save", str(rec), "--host", "192.0.2.1"], files=files)
    return rc, sent, rec, out


def test_putback_tse_save_records_what_it_finds_and_never_overwrites(tmp_path, netguard):
    rc, sent, rec, out = _tse_saved(tmp_path / "a", netguard, {PERSIST: MINE, BENCH_INI: None, BENCH_BAT: None})
    assert rc == 0, out
    assert sent == [f"DOWNLOAD {PERSIST}", f"DOWNLOAD {BENCH_INI}", f"DOWNLOAD {BENCH_BAT}"]     # reads only
    assert rec.read_bytes() == bytes.fromhex(MINE)
    j = json.loads(rec.with_name(rec.name + ".json").read_text())
    assert j["title"] == "serioussam2:opengl-speed+ours" and j["persist"]["state"] == "present"
    assert j["persist"]["md5"] == hashlib.md5(bytes.fromhex(MINE)).hexdigest()
    assert {k: v["state"] for k, v in j["bench_files"].items()} == {"cfg": "absent", "bat": "absent"}
    rc, sent, _, out = _pb(tmp_path / "a2", netguard, ["tse", "save", str(rec), "--host", "192.0.2.1"],
                           files={PERSIST: BENCHS})
    assert rc == 4 and sent == [] and rec.read_bytes() == bytes.fromhex(MINE)      # evidence: not overwritten
    rc, sent, rec, out = _tse_saved(tmp_path / "b", netguard, {PERSIST: None})
    assert rc == 0 and not rec.exists() and json.loads(rec.with_name(rec.name + ".json").read_text())["persist"] \
        == {"path": PERSIST, "state": "absent"}
    for files in ({PERSIST: "?"}, {PERSIST: MINE, BENCH_BAT: "?"}):        # a read that failed: nothing recorded
        rc, sent, rec, out = _tse_saved(tmp_path / ("c" if files[PERSIST] == "?" else "d"), netguard, files)
        assert rc == 2 and not rec.exists() and not rec.with_name(rec.name + ".json").exists(), out


@pytest.mark.parametrize("at_start,now,procs,sticky,rc,final,said", [
    # as found: read, nothing written
    ({PERSIST: MINE}, {PERSIST: MINE}, [[]], [], 0, {PERSIST: MINE}, "as found"),
    # a TSE run that was not cleaned up: the bench's settings in the file, its ini and bat left
    ({PERSIST: MINE}, {PERSIST: BENCHS, BENCH_INI: BENCHS, BENCH_BAT: BENCHS}, [[]], [], 0,
     {PERSIST: MINE, BENCH_INI: None, BENCH_BAT: None}, "put back"),
    ({PERSIST: MINE}, {PERSIST: None}, [[]], [], 0, {PERSIST: MINE}, "put back"),
    ({PERSIST: None}, {PERSIST: BENCHS}, [[]], [], 0, {PERSIST: None}, "removed again"),
    ({PERSIST: None}, {PERSIST: None}, [[]], [], 0, {PERSIST: None}, "absent, as found"),
    # the bench's files there BEFORE the step are not the step's to remove
    ({PERSIST: MINE, BENCH_INI: BENCHS}, {PERSIST: MINE, BENCH_INI: BENCHS}, [[]], [], 0,
     {PERSIST: MINE, BENCH_INI: BENCHS}, "as found"),
    # TSE running: nothing touched
    ({PERSIST: MINE}, {PERSIST: BENCHS}, [["SeriousSam.exe"]], [], 3, {PERSIST: BENCHS}, "is running - nothing touched"),
    ({PERSIST: MINE}, {PERSIST: BENCHS}, ["ERR"], [], 2, {PERSIST: BENCHS}, "PROCLIST could not be read"),
    # a put-back or a removal that does not read back is said, exit 1
    ({PERSIST: MINE}, {PERSIST: BENCHS}, [[]], [PERSIST], 1, {PERSIST: BENCHS}, "NOT put back"),
    ({PERSIST: MINE}, {PERSIST: MINE, BENCH_BAT: BENCHS}, [[]], [BENCH_BAT], 1, {BENCH_BAT: BENCHS},
     "could NOT be removed"),
    ({PERSIST: MINE}, {PERSIST: "?"}, [[]], [], 2, {PERSIST: "?"}, "could not be read"),
])
def test_putback_tse_check_puts_the_players_settings_back(tmp_path, netguard, at_start, now, procs, sticky, rc,
                                                           final, said):
    """finding 1 of the 2026-12-23 review: the bench puts TSE's PersistentSymbols.ini back after a run it
    could close, not after one it could not, nor after a killed round"""
    rc0, _, rec, out = _tse_saved(tmp_path, netguard, dict({BENCH_INI: None, BENCH_BAT: None}, **at_start))
    assert rc0 == 0, out
    rc_, sent, files, out = _pb(tmp_path / "check", netguard, ["tse", "check", str(rec), "--host", "192.0.2.1"],
                                files=dict({BENCH_INI: None, BENCH_BAT: None}, **now), procs=procs, sticky=sticky)
    assert rc_ == rc and said in out, out
    for k, v in final.items():
        assert files.get(k) == v, (k, files.get(k), out)
    if procs != [[]]:
        assert sent == ["PROCLIST"], sent                  # TSE running or no PROCLIST: nothing else asked
    uploads = [c for c in sent if c.startswith("UPLOAD ")]
    assert all(c == f"UPLOAD {PERSIST} <{MINE}>" for c in uploads), uploads   # only ever the recorded bytes
    if not (set(now.values()) - {MINE, None}) and now.get(PERSIST) == at_start.get(PERSIST):
        assert not uploads and not [c for c in sent if c.startswith("EXEC ")]   # as found: read only


def test_putback_tse_check_refuses_a_record_that_is_not_the_copy_saved(tmp_path, netguard):
    rc0, _, rec, out = _tse_saved(tmp_path, netguard, {PERSIST: MINE, BENCH_INI: None, BENCH_BAT: None})
    rec.write_bytes(b"something else")
    rc, sent, files, out = _pb(tmp_path / "check", netguard, ["tse", "check", str(rec), "--host", "192.0.2.1"],
                               files={PERSIST: BENCHS, BENCH_INI: None, BENCH_BAT: None})
    assert rc == 1 and "is not the copy recorded" in out and not [c for c in sent if c.startswith("UPLOAD")], out
    rc, sent, files, out = _pb(tmp_path / "none", netguard, ["tse", "check", str(tmp_path / "absent.ini"),
                                                             "--host", "192.0.2.1"], files={PERSIST: BENCHS})
    assert rc == 2 and sent == [] and "no usable record" in out


def _fake_proc(root, pid, argv, cwd=None):
    d = root / str(pid)
    d.mkdir(parents=True)
    (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    if cwd is not None:
        (d / "cwd").symlink_to(cwd)


def test_putback_local_finds_this_steps_own_round_and_bench_by_their_arguments(tmp_path, netguard):
    repo = tmp_path / "repo"
    step = repo / EREL
    other = repo / EV / "perf_1221" / "icd0105"
    for d in (step, other, repo / "scripts" / "benchmarks"):
        d.mkdir(parents=True)
    proc = tmp_path / "proc"
    _fake_proc(proc, 100, ["python3", "scripts/benchmarks/v56k_aa_round.py", "--host", "192.168.1.124",
                           "--cells-file", f"{EREL}/cells_b1_tse.json", "--outdir", f"{EREL}/round_b1_tse"], repo)
    _fake_proc(proc, 101, ["/usr/bin/python3", str(repo / "scripts/benchmarks/v56k_bench.py"), "--host",
                           "192.168.1.124", "--outdir", f"{EREL}/round_b1_tse/tse_b1_warm"], repo)
    _fake_proc(proc, 102, ["python3", "scripts/benchmarks/v56k_aa_round.py", "--outdir",
                           f"{EV}/perf_1221/icd0105/round_main_105a"], repo)       # another step's round
    _fake_proc(proc, 103, ["bash", f"{EREL}/run_gate.sh"], repo)                    # not a round or a bench
    _fake_proc(proc, 104, ["python3", "scripts/benchmarks/v56k_aa_round.py", f"--outdir={step}/round_b2_tse"])
    _fake_proc(proc, 105, ["python3", "v56k_bench.py", "--outdir", f"{EREL}/round_b2_tse/x"])   # no cwd: unknown
    _fake_proc(proc, 106, ["python3", "scripts/benchmarks/v56k_aa_round.py", "--outdir", f"{EREL}x/round_y"], repo)
    (proc / "self").mkdir()
    r = _py(netguard, PUTBACK, "local", step, "--proc-root", proc, "--wait", "0")
    assert r.returncode == 1, r.stdout + r.stderr
    found = sorted(int(x) for x in re.findall(r"LOCAL: pid (\d+) still running", r.stdout))
    assert found == [100, 101, 104], r.stdout
    assert "nothing is killed" in r.stdout and "is NOT put back under it" in r.stdout
    r = _py(netguard, PUTBACK, "local", other / "nothing_here", "--proc-root", proc, "--wait", "0")
    assert r.returncode == 0 and "LOCAL: no " in r.stdout


def test_putback_local_waits_for_a_real_process_and_never_kills_it(tmp_path, netguard):
    step = tmp_path / "step"
    (step / "round_b1_tse").mkdir(parents=True)
    dummy = tmp_path / "bin" / "v56k_bench.py"
    dummy.parent.mkdir()
    dummy.write_text("import sys, time\ntime.sleep(float(sys.argv[1]))\n")
    p = subprocess.Popen([sys.executable, "-B", str(dummy), "4", "--outdir", str(step / "round_b1_tse" / "x")])
    try:
        r = _py(netguard, PUTBACK, "local", step, "--wait", "0.3", "--poll", "0.1")
        assert r.returncode == 1 and f"LOCAL: pid {p.pid} still running" in r.stdout, r.stdout + r.stderr
        assert p.poll() is None                                   # still running: nothing was killed
        r = _py(netguard, PUTBACK, "local", step, "--wait", "30", "--poll", "0.1")
        assert r.returncode == 0 and "any more" in r.stdout, r.stdout
        assert p.poll() == 0                                      # it ended by itself
    finally:
        if p.poll() is None:
            p.kill()                                              # this test's own process, by its PID
            p.wait()


def test_putback_plan_touches_nothing(tmp_path, netguard):
    guard = REPO / EV / "perf_1221" / "glide094j_copyplan" / "checks" / "guard.py"
    if not guard.is_file():
        pytest.skip(f"SKIPPED LOUDLY: {guard} is not in this tree")
    r = _py(netguard, guard, PUTBACK, "--plan")
    assert r.returncode == 0 and "GUARD: nothing tried to leave the process (rc 0)" in r.stderr, r.stdout + r.stderr
    lines = [x for x in r.stdout.splitlines() if x.startswith("PUTBACK PLAN: ")]
    assert len(lines) == 5 and PERSIST in r.stdout and BENCH_INI in r.stdout and BENCH_BAT in r.stdout
    assert "(no /f, no PROCKILL)" in r.stdout
    assert not list(STEP.glob("__pycache__"))
