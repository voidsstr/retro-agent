"""The ICD 0.1.106-quality gate on .124 after its adversarial review (clean-room lane, 2026-12-22).

`voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icd0106q/run_gate.sh` times the candidate against ICD
0.1.104 on the V5 6000. The review found (minor) that the box was not reliably put back:

1. the EXIT trap ran restore_icd.py and released the hold - but restore_icd.py does nothing while a
   game that loads the ICD runs, which is exactly what an interrupted round or shot leaves, and the
   trap neither waited for nor closed that game, nor ran box_state.py;
2. SIGTERM/SIGHUP to the gate's process group killed v56k_aa_round / v56k_bench / trishot outright:
   Python's default SIGTERM runs no finally block (no disarm, no ring, no game closed);
3. SIGTERM to run_gate.sh alone ran the trap while the round's Python child carried on;
4. the end path swapped the trap to release-only BEFORE its final restore;
5. the sibling glide094k gate already had the on_exit/CLEANED shape.

The gate now runs every step that talks to the box in its own session (setsid) with SIGINT at its
default, ends a running step with SIGINT (the asyncio cancel those tools' finally blocks run for)
before anything else, and puts the box back - games_gone.py (waits for the games, WM_CLOSE, never
forced), restore_icd.py --local (three tries), box_state.py - from the end path before it marks the
gate CLEANED and from the EXIT trap otherwise. A signal during the put-back is reported and ignored.
USR1/USR2/ALRM are trapped like INT/TERM/HUP (untrapped, bash runs the EXIT trap mid-step for them,
and a second one inside the trap ends bash outright). Any other signal bash ends on (PIPE, XCPU,
VTALRM, ...) still runs the EXIT trap, which stops the step the same way before it puts the box back.

Each case runs the REAL run_gate.sh in a scratch repo with python3 replaced by a shell recorder; a
round or shot named in SHIM_FAKE_* runs a real-Python fake shaped like the tool it stands for
(asyncio.run + subprocess.run(capture_output) of an asyncio child, finally blocks logged). The
reviewed gate (checks/run_gate.pre-review.txt) is run the same way to show each finding on it.
Nothing here talks to a network: no recorder or fake opens a socket.
"""
import asyncio
import importlib.util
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
GREL = "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icd0106q"
G = REPO / GREL
GATE = G / "run_gate.sh"
PRE_GATE = G / "checks/run_gate.pre-review.txt"
GONE = G / "games_gone.py"
README = G / "README.md"
DLL = G / "opengl32_retail_v0.1.106-quality_7cc87709.dll"

# the three DLLs the gate md5-checks first: linked into the scratch repo, never copied
LINKS = (
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll",
    GREL + "/opengl32_retail_v0.1.106-quality_7cc87709.dll",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll",
)
# every other file the gate checks for (python3 is the recorder, so an empty stand-in is enough)
STANDINS = (
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105_xstrips/xshot.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/framecmp.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor/gate/icdlog.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate/box_state.py",
    "voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py",
    GREL + "/checks/guard.py", GREL + "/q106sum.py", GREL + "/checks/icdpick.py", GREL + "/checks/mksyn.py",
    GREL + "/games_gone.py", "scripts/fleet/deployhold.py", "scripts/benchmarks/v56k_aa_round.py",
) + tuple(f"{GREL}/cells_{r}.json" for r in
          "main_a1 d3_a1 tse_a1 main_b d3_b tse_b main_a2 d3_a2 tse_a2".split())

# python3 as the gate sees it: record every call; SHIM_RC_<tool>="rc1 rc2 ..." answers that tool's
# calls in order (the last repeats); a round in SHIM_FAKE_ROUNDS or a shot in SHIM_FAKE_SHOTS runs
# the real-Python fake instead; SHIM_SLOW_RESTORE=<s> makes the --local restore take that long.
SHIM = r'''#!/bin/bash
printf '%s\n' "$*" >> "$SHIM_LOG"
# own = this call is the leader of its own session (run_step), shared = it runs in the gate's
if [ "$(ps -o sid= -p $$ | tr -d ' ')" = "$$" ]; then o=own; else o=shared; fi
printf '%s %s\n' "$o" "$*" >> "$SHIM_LOG.sid"
rc_of() {   # rc_of <tool>: this call's answer from SHIM_RC_<tool>, counted per tool
  local var="SHIM_RC_${1^^}" n=0 list
  list=${!var:-0}
  [ -f "$SHIM_LOG.n.$1" ] && n=$(cat "$SHIM_LOG.n.$1")
  echo $((n + 1)) > "$SHIM_LOG.n.$1"
  set -- $list
  shift $(( n < $# ? n : $# - 1 ))
  return $1
}
case "$*" in
  *v56k_aa_round.py*)
    for r in $SHIM_FAKE_ROUNDS; do
      case "$*" in *"/round_$r "*|*"/round_$r") exec "$SHIM_REAL_PY" "$SHIM_FAKE" round "$r";; esac
    done
    for r in $SHIM_FAIL_ROUNDS; do case "$*" in *"/round_$r "*|*"/round_$r") exit 1;; esac; done
    exit 0;;
  *xshot.py*)
    for l in $SHIM_FAKE_SHOTS; do case "$*" in *"trishot.py $l "*) exec "$SHIM_REAL_PY" "$SHIM_FAKE" shot "$l";; esac; done
    exit 0;;
  *"deployhold.py hold"*) exit ${SHIM_HOLD_RC:-0};;
  *games_gone.py*) rc_of games_gone; exit $?;;
  *restore_icd.py*--local*)
    if [ -n "${SHIM_SLOW_RESTORE:-}" ]; then
      echo "RESTORE START" >> "$SHIM_LOG"; sleep "$SHIM_SLOW_RESTORE"; echo "RESTORE DONE" >> "$SHIM_LOG"
    fi
    rc_of restore_local; exit $?;;
  *restore_icd.py*) rc_of restore_sys; exit $?;;
  *box_state.py*)
    n=$(( $(cat "$SHIM_LOG.n.box_state" 2>/dev/null || echo 0) + 1 ))
    if [ -n "${SHIM_SLOW_BOX:-}" ]; then
      echo "BOXSTATE START $n" >> "$SHIM_LOG"; sleep "$SHIM_SLOW_BOX"; echo "BOXSTATE DONE $n" >> "$SHIM_LOG"
    fi
    echo "box_state.py says: call $n"     # what box_state.py prints, into the file the gate names
    rc_of box_state; exit $?;;
esac
exit 0
'''

# shaped like v56k_aa_round (asyncio.run, each cell a subprocess.run(capture_output=True) of an
# asyncio child - v56k_bench - and a finally around the cells) and like trishot (asyncio.run, the
# game closed in a finally). Logs where it runs and every finally it reaches.
FAKE = r'''import asyncio, os, signal, subprocess, sys
LOG = os.environ["SHIM_LOG"]
BENCH_S = float(os.environ.get("SHIM_BENCH_SECONDS", "60"))
def log(s):
    with open(LOG, "a") as f:
        f.write(s + "\n")
kind, name = sys.argv[1], sys.argv[2]
async def round_():
    log(f"FAKE ROUND START {name} pid={os.getpid()} pgid={os.getpgid(0)} sid={os.getsid(0)} "
        f"sigint={SIGINT0}")
    try:
        for i in range(3):
            r = subprocess.run([sys.executable, __file__, "bench", name], capture_output=True, text=True,
                               timeout=300)
            log(f"FAKE ROUND CELL {name} {i} bench rc={r.returncode}")
            await asyncio.sleep(0.2)
    finally:
        log(f"FAKE ROUND FINALLY {name}")
async def bench():
    log(f"FAKE BENCH RUNNING {name} pid={os.getpid()}")
    try:
        await asyncio.sleep(BENCH_S)
    finally:
        log(f"FAKE BENCH FINALLY {name}")
async def shot():
    log(f"FAKE SHOT START {name} pid={os.getpid()} sid={os.getsid(0)} sigint={SIGINT0}")
    try:
        await asyncio.sleep(BENCH_S)
    finally:
        log(f"FAKE SHOT FINALLY {name} (graceful_kill)")
SIGINT0 = getattr(signal.getsignal(signal.SIGINT), "__name__", str(signal.getsignal(signal.SIGINT)))
sys.exit(asyncio.run({"round": round_, "bench": bench, "shot": shot}[kind]()))
'''


def _need_tools():
    if not shutil.which("setsid"):
        pytest.skip("SKIPPED LOUDLY: no setsid on this host - the gate refuses to run here, nothing checked")
    if subprocess.run(["env", "--default-signal=INT", "true"], capture_output=True).returncode != 0:
        pytest.skip("SKIPPED LOUDLY: env --default-signal is missing - the gate refuses to run here")
    missing = [rel for rel in LINKS if not (REPO / rel).is_file()]
    if missing:
        pytest.skip(f"SKIPPED LOUDLY: the gate md5-checks {missing} first and this tree does not have it - "
                    f"run_gate.sh's put-back and signal handling were NOT checked")


def _gate_repo(tmp, text):
    _need_tools()
    root = (tmp / "repo").resolve()
    g = root / GREL
    g.mkdir(parents=True)
    (g / "run_gate.sh").write_text(text)
    for rel in LINKS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            dst.symlink_to(REPO / rel)
    for rel in STANDINS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    bindir = tmp / "bin"
    bindir.mkdir()
    (bindir / "python3").write_text(SHIM)
    (bindir / "python3").chmod(0o755)
    (tmp / "fake.py").write_text(FAKE)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DRY_", "SHIM_", "GATE_"))}
    env.update(PATH=f"{bindir}:{os.environ['PATH']}", SHIM_LOG=str(tmp / "calls.log"),
               SHIM_REAL_PY=sys.executable, SHIM_FAKE=str(tmp / "fake.py"),
               GATE_STOP_WAIT="20", GATE_RETRY_WAIT="1")
    return root, g, env


def _calls(tmp):
    p = tmp / "calls.log"
    return p.read_text().splitlines() if p.exists() else []


def _pids(calls, tag):
    return [int(m.group(1)) for c in calls for m in [re.search(tag + r".* pid=(\d+)", c)] if m]


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _run_gate(tmp, text=None, signal_at=None, sig=signal.SIGTERM, whole_group=True, second=None, keep=False,
              burst=1, ignore=(), **shim):
    """Run the gate with python3 recorded. signal_at=<regex>: once a recorded line matches it, send
    sig to the gate's whole process group (whole_group) or to run_gate.sh alone, burst times 0.5 s
    apart. second=(regex, sig): one more signal, to the whole group, once that matches. Returns (rc,
    output, calls, gate pid, fake processes still running when the gate had ended - killed unless
    keep). The gate starts with SIGINT and SIGHUP at their defaults, as from an operator's shell,
    whatever this test inherited: an async job of a non-interactive shell inherits SIGINT ignored,
    and nohup SIGHUP, and bash cannot trap a signal ignored on entry. ignore= starts it with those
    ignored instead."""
    tmp = tmp.resolve()
    root, g, env = _gate_repo(tmp, text if text is not None else GATE.read_text())
    env.update({f"SHIM_{k.upper()}": str(v) for k, v in shim.items()})

    def dispositions():
        for s in (signal.SIGINT, signal.SIGHUP):
            signal.signal(s, signal.SIG_IGN if s in ignore else signal.SIG_DFL)
    p = subprocess.Popen(["bash", str(g / "run_gate.sh")], cwd=str(root), env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True, preexec_fn=dispositions)
    try:
        for want, s, group, n in ((signal_at, sig, whole_group, burst),
                                  (second or (None, None))[:2] + (True, 1)):
            if not want:
                continue
            end = time.time() + 60
            while not any(re.search(want, c) for c in _calls(tmp)):
                assert p.poll() is None and time.time() < end, f"the gate never reached {want}: {_calls(tmp)}"
                time.sleep(0.05)
            for k in range(n):
                time.sleep(0.3 if k == 0 else 0.5)
                (os.killpg if group else os.kill)(p.pid, s)
        out, _ = p.communicate(timeout=120)
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    calls = _calls(tmp)
    left = [pid for pid in _pids(calls, "FAKE (?:ROUND|BENCH|SHOT)") if _alive(pid)]
    if not keep:
        _kill(left)
    return p.returncode, out, calls, p.pid, left


def _kill(pids):
    for pid in pids:                                     # nothing a test started outlives it
        if _alive(pid):
            os.kill(pid, signal.SIGKILL)


def _sids(tmp):
    p = tmp.resolve() / "calls.log.sid"
    return [ln.split(" ", 1) for ln in p.read_text().splitlines()] if p.exists() else []


def _idx(calls, pat, start=0):
    for i in range(max(start, 0), len(calls)):
        if re.search(pat, calls[i]):
            return i
    return -1


def _count(calls, pat):
    return sum(bool(re.search(pat, c)) for c in calls)


GONE_CALL = r"icd0106q/games_gone\.py --host 192\.168\.1\.124$"
RESTORE_LOCAL = r"restore_icd\.py --icd \S+opengl32_retail_v0\.1\.100\.dll --want aa5b20e2 --local$"
BOX_STATE_AFTER = r"box_state\.py ?$"
RELEASE = "scripts/fleet/deployhold.py release 192.168.1.124"


def _put_back_after(calls, start):
    """Index of games_gone, restore --local, box_state in that order after start (-1 if absent)."""
    g = _idx(calls, GONE_CALL, start)
    r = _idx(calls, RESTORE_LOCAL, g)
    b = _idx(calls, BOX_STATE_AFTER, r)
    return g, r, b


# =================================================================== the end path
def test_a_full_run_puts_the_box_back_before_it_is_marked_clean(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path)
    assert rc == 0, out
    g, r, b = _put_back_after(calls, _idx(calls, r"framecmp\.py"))
    assert 0 < g < r < b, calls
    assert _idx(calls, r"q106sum\.py", b) > b                       # the table after the box is back
    assert calls[-1] == RELEASE
    # the EXIT trap does not repeat it once CLEANED
    assert _count(calls, GONE_CALL) == 1 and _count(calls, RESTORE_LOCAL) == 1
    assert "putting the box back" not in out


def test_the_box_state_the_gate_found_decides_what_goes_back(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_box_state="1 0 0")     # not 0100, then 0104, then after ok
    assert rc == 0, out
    assert "box state 0104" in out
    r = _idx(calls, r"restore_icd\.py --icd \S+opengl32_retail_v0\.1\.104\.dll --want c8a1f86d --local$")
    assert r > 0 and _idx(calls, r"box_state\.py --glide 877684c2 --icd c8a1f86d$", r) > r


def test_a_failed_round_ends_the_gate_and_still_puts_the_box_back(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, fail_rounds="main_b")
    assert rc == 1, out
    assert "!!! round main_b rc=1" in out
    k = _idx(calls, r"v56k_aa_round\.py .*round_main_b ")
    assert _idx(calls, r"round_d3_b |xshot\.py", k) == -1                 # nothing after it is launched
    g, r, b = _put_back_after(calls, k)
    assert k < g < r < b, calls
    assert calls[-1] == RELEASE


def test_a_game_that_stays_keeps_the_icd_untouched_and_fails_the_gate_loudly(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_games_gone="1")
    assert rc == 1, out
    assert _count(calls, GONE_CALL) == 3                                  # three tries
    assert _idx(calls, r"restore_icd\.py .*--local") == -1                # never over a game holding it
    assert "was NOT put back" in out and "a game that loads the ICD is still running" in out
    assert _idx(calls, BOX_STATE_AFTER, _idx(calls, GONE_CALL)) > 0       # the box is still read
    assert calls[-1] == RELEASE


def test_a_failed_restore_is_tried_again_after_the_games_are_checked_again(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_restore_local="1 0")
    assert rc == 0, out
    first = _idx(calls, RESTORE_LOCAL)
    assert _idx(calls, GONE_CALL, first) > first and _count(calls, RESTORE_LOCAL) == 2
    assert "restore_icd.py rc=1 (try 1 of 3)" in out


def test_a_box_not_as_found_fails_the_gate(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, rc_box_state="0 1")
    assert rc == 1 and "!!! .124 is NOT as the gate found it" in out


def test_a_refused_hold_touches_nothing(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, hold_rc=1)
    assert rc == 1, out
    assert _idx(calls, r"games_gone|restore_icd|deployhold\.py release|v56k_aa_round") == -1, calls


# =================================================================== signals
@pytest.mark.parametrize("sig,rc_want", [(signal.SIGTERM, 143), (signal.SIGINT, 130), (signal.SIGHUP, 129),
                                         (signal.SIGUSR1, 138), (signal.SIGALRM, 142)])
def test_a_signal_to_the_gates_group_mid_round_ends_the_round_cleanly_then_puts_the_box_back(tmp_path, sig,
                                                                                                rc_want):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", sig=sig,
                                  fake_rounds="main_b")
    assert rc == rc_want, out
    bf, rf = _idx(calls, r"FAKE BENCH FINALLY main_b"), _idx(calls, r"FAKE ROUND FINALLY main_b")
    assert 0 < bf < rf, calls                       # v56k_bench's and v56k_aa_round's finally both ran
    g, r, b = _put_back_after(calls, rf)
    assert rf < g < r < b, calls                    # ... and only then the box was put back
    assert calls[-1] == RELEASE
    assert _idx(calls, r"round_d3_b |xshot\.py", rf) == -1
    assert "putting the box back" in out and "SIGINT to the running step" in out
    # the signal lands while the round's output goes to its log: the gate's own messages must not
    rlog = (tmp_path.resolve() / "repo" / GREL / "round_main_b.log").read_text()
    assert "putting the box back" not in rlog and "SIGINT to the running step" not in rlog
    assert left == []
    sids = _sids(tmp_path)                                           # the trap's steps run alone too
    k = max(i for i, (o, c) in enumerate(sids) if "round_main_b" in c)
    late = [(o, c) for o, c in sids[k + 1:] if re.search(BOX_STEP, c)]
    assert len(late) >= 4 and [c for o, c in late if o != "own"] == [], sids[k:]


def test_sigterm_to_the_gate_alone_stops_its_round_before_the_box_is_touched(tmp_path):
    rc, out, calls, gate, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", whole_group=False,
                                     fake_rounds="main_b")
    assert rc == 143, out
    rf = _idx(calls, r"FAKE ROUND FINALLY main_b")
    assert rf > 0 and _idx(calls, r"games_gone|restore_icd", _idx(calls, r"FAKE BENCH RUNNING main_b")) > rf
    assert _count(calls, r"FAKE ROUND CELL main_b") == 1             # the round did not carry on
    assert left == []                                                # and nothing of it is left running


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGHUP])
def test_a_signal_ignored_when_the_gate_started_changes_nothing_and_the_box_still_goes_back(tmp_path, sig):
    # SIGINT is ignored in an async job of a non-interactive shell, SIGHUP under nohup; bash cannot
    # trap either then, and the steps (own sessions) never see one sent to the gate's group: the gate
    # carries on to its own end and puts the box back there
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", sig=sig,
                                        fake_rounds="main_b", bench_seconds="1", ignore=(sig,))
    assert rc == 0, out
    assert _count(calls, r"FAKE ROUND CELL main_b \d bench rc=0") == 3, calls      # the round ran out
    assert _idx(calls, r"FAKE BENCH FINALLY main_b") > 0 and _idx(calls, r"round_d3_b") > 0
    g, r, b = _put_back_after(calls, _idx(calls, r"framecmp\.py"))
    assert 0 < g < r < b and calls[-1] == RELEASE, calls
    assert _count(calls, GONE_CALL) == 1 and "stopping the gate" not in out and left == []


def test_a_shot_interrupted_closes_its_game_in_its_finally_first(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE SHOT START q3b16", fake_shots="q3b16")
    assert rc == 143, out
    sf = _idx(calls, r"FAKE SHOT FINALLY q3b16 \(graceful_kill\)")
    g, r, b = _put_back_after(calls, sf)
    assert 0 < sf < g < r < b, calls
    assert _idx(calls, r"trishot\.py q3a16r ", sf) == -1


def test_every_box_step_runs_in_its_own_session_with_sigint_at_its_default(tmp_path):
    rc, out, calls, gate, left = _run_gate(tmp_path, fake_rounds="main_a1", bench_seconds="0.1")
    assert rc == 0, out
    line = calls[_idx(calls, r"FAKE ROUND START main_a1")]
    pid, pgid, sid = (int(re.search(k + r"=(\d+)", line).group(1)) for k in ("pid", "pgid", "sid"))
    assert pid == pgid == sid and sid != gate        # its own session: a signal to the gate's never reaches it
    # an asynchronous child of a non-interactive shell starts with SIGINT ignored; the gate resets it,
    # so Python installs its handler (and asyncio its cancel-on-SIGINT)
    assert "sigint=default_int_handler" in line, line


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGUSR1])
def test_a_signal_during_the_final_put_back_is_reported_and_the_restore_finishes(tmp_path, sig):
    # SIGUSR1 untrapped: bash would run the EXIT trap at once (the end path cut short mid-restore)
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"^RESTORE START$", sig=sig, slow_restore="3")
    assert rc == 0, out
    assert _count(calls, r"^RESTORE START$") == _count(calls, r"^RESTORE DONE$") == 1, calls
    assert _idx(calls, BOX_STATE_AFTER, _idx(calls, r"^RESTORE DONE$")) > 0
    assert calls[-1] == RELEASE
    assert "a signal came while the box is being put back - ignored" in out


def test_three_signals_during_one_put_back_step_neither_cut_it_short_nor_start_it_twice(tmp_path):
    # each signal ends one `wait`; only the step's own exit may end run_step's (a single `wait`
    # would hand the second signal's 143 to put_back, which would start a second restore beside
    # the first one, still running)
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"^RESTORE START$", burst=3, slow_restore="4")
    assert rc == 0, out
    assert _count(calls, r"^RESTORE START$") == _count(calls, r"^RESTORE DONE$") == 1, calls
    assert _count(calls, GONE_CALL) == 1, calls
    assert out.count("a signal came while the box is being put back - ignored") == 3, out
    assert "restore_icd.py rc=" not in out and "NOT put back" not in out, out


def test_a_signal_during_the_last_box_state_reaches_neither_it_nor_its_file(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"^BOXSTATE START 2$", slow_box="2")
    assert rc == 0, out
    assert _count(calls, r"^BOXSTATE DONE 2$") == 1
    after = (tmp_path.resolve() / "repo" / GREL / "box_state_after.txt").read_text()
    assert after == "box_state.py says: call 2\n", after                  # nothing of the gate's in it
    assert "a signal came while the box is being put back - ignored" in out


UNTRAPPED = "a signal the gate does not trap - bash ends with it after this"


@pytest.mark.parametrize("sig", [signal.SIGPIPE, signal.SIGXCPU, signal.SIGVTALRM])
def test_a_signal_the_gate_does_not_trap_still_stops_the_round_before_the_box_is_touched(tmp_path, sig):
    # bash's own handler for these runs the EXIT trap at once, with the step still running, and then
    # ends bash with the signal: on_exit's stop_child is all that stops the round before put_back
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", sig=sig,
                                        whole_group=False, fake_rounds="main_b", bench_seconds="2")
    assert rc == -sig, out                                   # bash ends with the signal, after the trap
    run, rf = _idx(calls, r"FAKE BENCH RUNNING main_b"), _idx(calls, r"FAKE ROUND FINALLY main_b")
    assert run < rf, calls                                   # the round ran its finally (SIGINT) ...
    g, r, b = _put_back_after(calls, rf)
    assert rf < g < r < b and _idx(calls, r"games_gone|restore_icd", run) == g, calls  # ... before the box
    assert calls[-1] == RELEASE
    assert left == []                                        # nothing of the round outlives the gate
    assert UNTRAPPED in out, out


def test_a_signal_the_gate_does_not_trap_mid_put_back_starts_the_put_back_over(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"^RESTORE START$", sig=signal.SIGVTALRM,
                                        whole_group=False, slow_restore="3")
    assert rc == -signal.SIGVTALRM, out
    assert _count(calls, r"^RESTORE START$") == 2 and _count(calls, r"^RESTORE DONE$") == 1, calls  # stopped,
    assert _count(calls, GONE_CALL) == 2, calls                                    # then begun again
    assert _idx(calls, r"^RESTORE START$", _idx(calls, GONE_CALL, _idx(calls, r"^RESTORE START$") + 1)) > 0
    assert _idx(calls, BOX_STATE_AFTER, _idx(calls, r"^RESTORE DONE$")) > 0
    after = (tmp_path.resolve() / "repo" / GREL / "box_state_after.txt").read_text()
    assert after == "box_state.py says: call 2\n", after
    assert calls[-1] == RELEASE
    assert UNTRAPPED in out and "SIGINT to the running step" in out, out


@pytest.mark.parametrize("sig2", [signal.SIGTERM, signal.SIGUSR1])
def test_a_second_signal_while_the_exit_trap_puts_the_box_back_does_not_cut_it_short(tmp_path, sig2):
    # an untrapped SIGUSR1 inside the EXIT trap would end bash outright (no put-back, no release)
    rc, out, calls, _, left = _run_gate(tmp_path, signal_at=r"FAKE BENCH RUNNING main_b", fake_rounds="main_b",
                                  second=(r"^RESTORE START$", sig2), slow_restore="3")
    assert rc == 143, out
    assert _count(calls, r"^RESTORE START$") == _count(calls, r"^RESTORE DONE$") == 1, calls
    assert _idx(calls, BOX_STATE_AFTER, _idx(calls, r"^RESTORE DONE$")) > 0
    assert calls[-1] == RELEASE


# =================================================================== the reviewed gate, shown wrong
def _pre_text():
    # the reviewed file names the build this review replaced (9d55b460, no longer in the folder); only
    # the candidate's name changes here so it gets past its md5 check - its traps are what is tested
    return PRE_GATE.read_text().replace("9d55b460", "7cc87709")


def test_the_reviewed_gate_let_a_group_sigterm_kill_the_round_with_no_finally(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, text=_pre_text(), signal_at=r"FAKE BENCH RUNNING main_b",
                                  fake_rounds="main_b")
    assert _idx(calls, r"FAKE (?:ROUND|BENCH) FINALLY") == -1, calls    # killed: no finally at all
    assert _idx(calls, r"games_gone|box_state\.py ?$", _idx(calls, r"FAKE BENCH RUNNING")) == -1


def test_the_reviewed_gate_restored_while_its_round_still_ran(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, text=_pre_text(), signal_at=r"FAKE BENCH RUNNING main_b",
                                        whole_group=False, fake_rounds="main_b", bench_seconds="2", keep=True)
    try:
        r = _idx(calls, r"restore_icd\.py .*--local")
        assert r > 0, calls
        assert left, "the reviewed gate's round should still be running when the gate has ended"
        end = time.time() + 30                   # the orphaned round carries on after the gate is gone
        while _idx(_calls(tmp_path.resolve()), r"FAKE ROUND FINALLY") == -1 and time.time() < end:
            time.sleep(0.2)
        calls = _calls(tmp_path.resolve())
        assert _idx(calls, r"FAKE ROUND CELL main_b", r) > r, calls      # it ran cells AFTER the restore
    finally:
        _kill(_pids(_calls(tmp_path.resolve()), "FAKE (?:ROUND|BENCH|SHOT)"))


def test_the_reviewed_gates_end_path_lost_its_restore_to_a_group_signal(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path, text=_pre_text(), signal_at=r"^RESTORE START$", slow_restore="3")
    assert _count(calls, r"^RESTORE DONE$") == 0, calls                  # cut off mid-restore
    assert _idx(calls, r"box_state\.py", _idx(calls, r"^RESTORE START$")) == -1   # and never checked


# =================================================================== games_gone.py
def _gone():
    spec = importlib.util.spec_from_file_location("games_gone_0106q", GONE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_games_gone_selftest_passes():
    r = subprocess.run([sys.executable, str(GONE), "--selftest"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "SELFTEST ok" in r.stdout, r.stdout + r.stderr


def test_games_gone_knows_the_system_icd_games_restore_icd_does_not():
    m = _gone()
    restore_games = ("doom3.exe", "quake3.exe", "quake2.exe", "ioquake3.x86.exe", "hl.exe", "unrealtournament.exe")
    assert set(restore_games) <= set(m.GAMES)
    # RtCW and DOOM 3's second exe load the system ICD this gate stages; TSE draws through it
    assert {"wolfmp.exe", "wolfsp.exe", "doom3_v5.exe", "serioussam.exe"} <= set(m.GAMES)
    assert all(g == g.lower() for g in m.GAMES)


def test_games_gone_waits_the_whole_wait_then_asks_with_wm_close_and_never_forces():
    m = _gone()
    t = [0.0]

    async def sleep(s):
        t[0] += s
    box = m.FakeBox([{"quake3.exe"}])                    # never leaves
    rc = asyncio.run(m.settle(box, 300, 120, clock=lambda: t[0], sleep=sleep, say=lambda s: None))
    assert rc == 1
    assert box.closed == ["quake3.exe"] and t[0] >= 420
    assert all("/f" not in s for s in box.sent)
    assert m.close_command("quake3.exe") == 'cmd /c taskkill /im "quake3.exe" 2>nul'   # graceful_kill's first half


def test_games_gone_reads_proclist_as_the_agent_spells_it():
    m = _gone()
    assert m.parse_proclist('{"processes": [{"name": "WolfMP.exe"}, {"name": "DOOM3.exe"}]}') == \
        {"wolfmp.exe", "doom3.exe"}
    assert m.parse_proclist('[{"name": "SeriousSam.exe"}]') == {"serioussam.exe"}


# =================================================================== the dry run and the text
def test_the_dry_run_plans_every_step_and_talks_to_nothing(tmp_path):
    _need_tools()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DRY_", "SHIM_", "GATE_"))}
    env.update(DRY_RUN="1", DRY_STATE="0104", DRY_OUT=str(tmp_path / "dry"))
    r = subprocess.run(["bash", str(GATE)], cwd=str(REPO), env=env, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert "DRY RESULT: every step planned, nothing talked to the box" in r.stdout
    assert "DRY games_gone.py --selftest (every wait/close decision, simulated box): ok" in r.stdout
    assert "GUARD BLOCKED" not in r.stdout + r.stderr


BOX_STEP = r"icdlog\.py|v56k_aa_round\.py|restore_icd\.py|xshot\.py|games_gone\.py|box_state\.py|deployhold\.py release"


def test_every_step_that_talks_to_the_box_after_the_hold_runs_in_its_own_session(tmp_path):
    rc, out, calls, _, left = _run_gate(tmp_path)                   # rounds, system ICDs, shots, put-back, release
    assert rc == 0, out
    sids = _sids(tmp_path)
    hold = next(i for i, (o, c) in enumerate(sids) if "deployhold.py hold" in c)
    steps = [(o, c) for o, c in sids[hold + 1:] if re.search(BOX_STEP, c)]
    assert len(steps) > 40, steps                                             # the whole gate is in here
    assert [c for o, c in steps if o != "own"] == []
    # the steps before the hold are read-only and plain (a signal then ends the gate at once)
    assert all(o == "shared" for o, c in sids[:hold + 1])


def test_the_readme_names_the_current_candidate_and_the_put_back():
    t = README.read_text()
    assert "7cc87709b664f8ea484494c02dc07ad9" in t and "455aae9" in t
    assert "games_gone.py" in t and "CLEANED" in t
    assert not DLL.with_name("opengl32_retail_v0.1.106-quality_9d55b460.dll").exists()
