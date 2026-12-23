#!/usr/bin/env python3
"""test_cswarm_recorder.py - run_cswarm.sh ITSELF, end to end, with every box tool replaced by a recorder
(cswarm step, clean-room lane, 2026-12-23). Host only: nothing here can reach a box.

Each scenario builds a scratch git repo that holds a COPY of run_cswarm.sh at its real relative path; the
files it md5-checks as symlinks to the real ones (the six DLLs and the two exes); copies of plan.txt, the
cells files, cswbox.py, cswsum.py and exechk.py; and empty stand-ins for every box tool it calls by path
(box_state.py, restore_icd.py, gatebox.py, local_glides.py, games_gone.py, guard.py, v56k_aa_round.py,
v56k_bench.py, deployhold.py). Those paths are read from run_cswarm.sh itself. A bash `python3` first in
PATH records every call and whether it ran in its own session, and answers each tool with the exit status
the scenario chooses (SHIM_RC_<TOOL>="rc1 rc2 ...", the last repeating). cswsum.py alone runs for real,
under icd0106's guard.py. A round named in SHIM_FAKE_ROUNDS runs a real-Python fake shaped like
v56k_aa_round (asyncio, a child bench, finally blocks) so that a signal can arrive while a cell runs. Any
other python3 call is recorded as UNEXPECTED and fails the scenario.

  full          every step in the plan's order, the arms' ICDs, each box step in its own session, the
                put-back, cswsum, the hold released last; steps.csv, state.txt and cswsum.txt written
  sigint        SIGINT while cell cs03 runs: the round's and the bench's finally blocks run, nothing after
                cs03 runs, the box is put back (tools removed), the hold released, exit 130
  stage_fail    the stage fails: no ICD is swapped, nothing runs, the put-back still removes the tools, exit 1
  hold_refused  another job holds the box: exit 1 before anything changes - no put-back, no release
  round_fail    cs05's round fails: its after-reads are still taken, nothing after it runs, put back, exit 1
  agent_dead    cs07's round says the agent is gone (rc 3): no after-reads, put back, exit 1
  putback_game  a game is still up at the put-back: games_gone refuses 3 times, the ICD is not touched, the
                run says the box was NOT put back, exit 1, the hold still released
  state_0104    the box is in state 0104: 0.1.104 c8a1f86d goes back, box_state.py is asked for 094i
  neither       the box is in neither known state: exit 1 before the hold

Usage: python3 test_cswarm_recorder.py [scenario ...]   prints one line per scenario and RECORDER TEST OK;
exit 1 on a failure, 2 when this tree cannot run it (a DLL or exe missing, no setsid/env --default-signal,
no git) - said loudly, never as a pass. pytest runs the same scenarios (the test_* functions).
Scratch: $TMPDIR when set, else .tmp/ in this folder (gitignored); removed afterwards.
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
EV = "voodoo-cleanroom/vcr-kmd/evidence"
E = f"{EV}/perf_1223/cswarm"
SCRIPT = HERE / "run_cswarm.sh"
GUARD = REPO / EV / "perf_1223/icd0106/checks/guard.py"
COPIES = ("plan.txt", "cells_cs.json", "cells_tse.json", "cswbox.py", "cswsum.py", "exechk.py")


class Skip(Exception):
    pass


def script_paths():
    """(links, standins): the repo-relative files run_cswarm.sh md5-checks (linked to the real ones) and
    the box tools it calls by path (empty stand-ins), read from its variable lines."""
    text = SCRIPT.read_text()
    links, stand = [], []
    for var in ("DA", "DB", "D100", "D104"):
        m = re.search(rf"^{var}=\$PWD/\$EV/(\S+)$", text, re.M)
        if not m:
            raise AssertionError(f"run_cswarm.sh has no {var}= line")
        links.append(f"{EV}/{m.group(1)}")
    for var in ("G094G", "G094I"):
        m = re.search(rf"^{var}=\$EV/(\S+)$", text, re.M)
        if not m:
            raise AssertionError(f"run_cswarm.sh has no {var}= line")
        links.append(f"{EV}/{m.group(1)}")
    for var in ("CPU_EXE", "TRIM_EXE"):
        m = re.search(rf"^{var}=\$E/(\S+)$", text, re.M)
        if not m:
            raise AssertionError(f"run_cswarm.sh has no {var}= line")
        links.append(f"{E}/{m.group(1)}")
    for var in ("RESTORE", "GB", "LG", "GG", "GUARD"):
        m = re.search(rf"^{var}=\$EV/(\S+)$", text, re.M)
        if not m:
            raise AssertionError(f"run_cswarm.sh has no {var}= line")
        stand.append(f"{EV}/{m.group(1)}")
    m = re.search(r"^TG=\$EV/(\S+)$", text, re.M)
    stand.append(f"{EV}/{m.group(1)}/box_state.py")
    m = re.search(r"^ROUND=(\S+)$", text, re.M)
    stand += [m.group(1), "scripts/benchmarks/v56k_bench.py", "scripts/fleet/deployhold.py"]
    return links, stand


# python3 as run_cswarm.sh sees it
SHIM = r'''#!/bin/bash
printf '%s\n' "$*" >> "$SHIM_LOG"
if [ "$(ps -o sid= -p $$ | tr -d ' ')" = "$$" ]; then o=own; else o=shared; fi
printf '%s %s\n' "$o" "$*" >> "$SHIM_LOG.sid"
rc_of() {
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
    printf 'icd=%s %s\n' "$(basename "${V56K_CLEANROOM_ICD:-none}")" "$*" >> "$SHIM_LOG.env"
    for r in $SHIM_FAKE_ROUNDS; do case " $* " in *" --only $r "*) exec "$SHIM_REAL_PY" "$SHIM_FAKE" round "$r";; esac; done
    for r in $SHIM_FAIL_ROUNDS; do case " $* " in *" --only $r "*) echo "round $r: FAILED (shim)"; exit 1;; esac; done
    for r in $SHIM_DEAD_ROUNDS; do case " $* " in *" --only $r "*) echo "round $r: agent gone (shim)"; exit 3;; esac; done
    echo "[x] [round] ok (shim)"; exit 0;;
  *cswsum.py*) exec "$SHIM_REAL_PY" "$SHIM_GUARD" "$@";;
  *"cswbox.py stage"*) echo "stage (shim)"; rc_of stage; exit $?;;
  *"cswbox.py around"*) echo "around (shim)"; rc_of around; exit $?;;
  *"cswbox.py trim"*) echo "trim (shim)"; rc_of trim; exit $?;;
  *"cswbox.py calib"*) echo "calib (shim)"; rc_of calib; exit $?;;
  *"cswbox.py unstage"*) echo "unstage (shim)"; rc_of unstage; exit $?;;
  *"gatebox.py hold"*) rc_of hold; exit $?;;
  *"gatebox.py release"*) exit 0;;
  *games_gone.py*) rc_of games_gone; exit $?;;
  *restore_icd.py*--local*) rc_of restore_local; exit $?;;
  *restore_icd.py*) rc_of restore_sys; exit $?;;
  *box_state.py*) echo "box_state.py (shim)"; rc_of box_state; exit $?;;
  *local_glides.py*) echo "LOCAL GLIDES: none (shim)"; rc_of local_glides; exit $?;;
esac
printf 'UNEXPECTED %s\n' "$*" >> "$SHIM_LOG"
exit 97
'''

# shaped like v56k_aa_round: asyncio.run, the cell a subprocess.run of an asyncio child (the bench), finally
FAKE = r'''import asyncio, os, subprocess, sys
LOG = os.environ["SHIM_LOG"]
def log(s):
    with open(LOG, "a") as f:
        f.write(s + "\n")
kind, name = sys.argv[1], sys.argv[2]
async def round_():
    log(f"FAKE ROUND START {name} pid={os.getpid()} sid={os.getsid(0)}")
    try:
        r = subprocess.run([sys.executable, __file__, "bench", name], capture_output=True, text=True, timeout=300)
        log(f"FAKE ROUND CELL {name} bench rc={r.returncode}")
    finally:
        log(f"FAKE ROUND FINALLY {name}")
async def bench():
    log(f"FAKE BENCH RUNNING {name} pid={os.getpid()}")
    try:
        await asyncio.sleep(float(os.environ.get("SHIM_BENCH_SECONDS", "60")))
    finally:
        log(f"FAKE BENCH FINALLY {name}")
sys.exit(asyncio.run({"round": round_, "bench": bench}[kind]()))
'''


def need_tools():
    if not shutil.which("setsid") or not shutil.which("git") or not shutil.which("ps"):
        raise Skip("no setsid, git or ps on this host - run_cswarm.sh was NOT exercised")
    if subprocess.run(["env", "--default-signal=INT", "true"], capture_output=True).returncode != 0:
        raise Skip("env --default-signal is missing here - run_cswarm.sh refuses to run, nothing checked")
    links, _ = script_paths()
    missing = [rel for rel in links if not (REPO / rel).is_file()]
    if missing or not GUARD.is_file():
        raise Skip(f"this tree lacks {missing or GUARD} (run_cswarm.sh md5-checks them first) - NOT exercised")


def build_repo(tmp):
    links, stand = script_paths()
    root = tmp / "repo"
    e = root / E
    e.mkdir(parents=True)
    shutil.copyfile(SCRIPT, e / "run_cswarm.sh")
    for name in COPIES:
        shutil.copyfile(HERE / name, e / name)
    for rel in links:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            dst.symlink_to(REPO / rel)
    for rel in stand:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    bindir = tmp / "bin"
    bindir.mkdir()
    (bindir / "python3").write_text(SHIM)
    (bindir / "python3").chmod(0o755)
    (tmp / "fake.py").write_text(FAKE)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DRY_", "SHIM_", "GATE_", "V56K_"))}
    env.update(PATH=f"{bindir}:{os.environ['PATH']}", SHIM_LOG=str(tmp / "calls.log"), SHIM_REAL_PY=sys.executable,
               SHIM_FAKE=str(tmp / "fake.py"), SHIM_GUARD=str(GUARD), GATE_STOP_WAIT="20", GATE_RETRY_WAIT="1",
               PYTHONDONTWRITEBYTECODE="1")
    return root, e, env


def read_log(tmp, suffix=""):
    p = tmp / f"calls.log{suffix}"
    return p.read_text().splitlines() if p.exists() else []


def run(tmp, signal_at=None, sig=signal.SIGINT, **shim):
    """Run the copied run_cswarm.sh; signal_at=<regex>: once a recorded line matches, send sig to its
    process group (as an operator's ^C does). Returns (rc, output, calls, root, e, fakes left running)."""
    tmp = tmp.resolve()
    root, e, env = build_repo(tmp)
    env.update({f"SHIM_{k.upper()}": str(v) for k, v in shim.items()})

    def dispositions():
        for s in (signal.SIGINT, signal.SIGHUP):
            signal.signal(s, signal.SIG_DFL)
    p = subprocess.Popen(["bash", str(e / "run_cswarm.sh")], cwd=str(root), env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True, preexec_fn=dispositions)
    try:
        if signal_at:
            end = time.time() + 120
            while not any(re.search(signal_at, c) for c in read_log(tmp)):
                if p.poll() is not None or time.time() > end:
                    raise AssertionError(f"the step never reached {signal_at}: {read_log(tmp)[-4:]}")
                time.sleep(0.05)
            time.sleep(0.3)
            os.killpg(p.pid, sig)
        out, _ = p.communicate(timeout=600)
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    calls = read_log(tmp)
    left = []
    for c in calls:
        m = re.search(r"FAKE (?:ROUND START|BENCH RUNNING) \S+ pid=(\d+)", c)
        if m:
            pid = int(m.group(1))
            try:
                os.kill(pid, 0)
                left.append(pid)
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    return p.returncode, out, calls, root, e, left


def events(calls):
    """The recorded calls as short events, in order (FAKE lines kept as they are)."""
    ev = []
    for c in calls:
        if c.startswith(("FAKE ", "UNEXPECTED ")):
            ev.append(c.split(" pid=")[0])
            continue
        m = re.search(r"gatebox\.py hold --by cswarm/run_cswarm\.sh pid \d+ (\d+) ", c)
        if m:
            ev.append(f"hold{m.group(1)}")
        elif re.search(r"gatebox\.py release --by cswarm/run_cswarm\.sh pid \d+$", c):
            ev.append("release")
        elif "cswsum.py --check-plan" in c:
            ev.append("check_plan")
        elif re.search(r"cswsum\.py \S+ --csv \S+cswsum\.csv$", c):
            ev.append("cswsum")
        elif "box_state.py" in c:
            ev.append("box_state" + (" 0104" if "--glide 877684c2 --icd c8a1f86d" in c else ""))
        elif "local_glides.py" in c:
            ev.append("local_glides")
        elif "games_gone.py --host 192.168.1.124" in c:
            ev.append("games_gone")
        elif "restore_icd.py" in c:
            m = re.search(r"--want (\w+)", c)
            ev.append(("restore_local " if c.endswith(" --local") else "icd ") + (m.group(1) if m else "?"))
        elif "v56k_aa_round.py" in c:
            m = re.search(r"--only (\S+)", c)
            ev.append(f"round {m.group(1) if m else '?'}" + (" noreboot" if " --no-reboot " in c else ""))
        elif "cswbox.py around" in c:
            m = re.search(r"--step (\S+) --when (\S+)", c)
            ev.append(f"around {m.group(1)} {m.group(2)}" if m else "around ?")
        elif re.search(r"cswbox\.py (stage|trim|calib|unstage)", c):
            ev.append(re.search(r"cswbox\.py (\w+)", c).group(1))
        else:
            ev.append("OTHER " + c[:80])
    return ev


def plan_events(e, state="0100", upto=None, stage_rc=0):
    """What the copied plan should produce, up to and including the step that fails (upto=(cell, how))."""
    md5 = {"A": "a73eb2b5", "B": "8b5f1da7"}
    ev = ["check_plan"]
    ev += ["box_state"] if state == "0100" else ["box_state", "box_state 0104"]
    ev += ["local_glides", "hold300"]
    for line in (e / "plan.txt").read_text().splitlines():
        st = line.split("#", 1)[0].split()
        if not st:
            continue
        ev.append("hold300")
        if st[0] == "stage":
            ev.append("stage")
            if stage_rc:
                break
        elif st[0] == "icd":
            ev += ["games_gone", f"icd {md5[st[1]]}"]
        elif st[0] == "boot":
            ev.append("round boot0")
        elif st[0] == "cell":
            ev += [f"around {st[1]} before", f"round {st[1]} noreboot"]
            if upto and upto[0] == st[1]:
                if upto[1] == "fail":
                    ev.append(f"around {st[1]} after")
                break
            ev.append(f"around {st[1]} after")
        elif st[0] in ("trim", "calib"):
            ev.append(st[0])
    return ev


def put_back_events(state="0100", end_path=True):
    want = "aa5b20e2" if state == "0100" else "c8a1f86d"
    ev = ["hold60", "games_gone", f"restore_local {want}", "unstage", "box_state" + ("" if state == "0100" else " 0104"),
          "local_glides"]
    return ev + (["cswsum"] if end_path else []) + ["release"]


class Check:
    def __init__(self, name):
        self.name, self.bad = name, []

    def __call__(self, cond, what):
        if not cond:
            self.bad.append(what)

    def done(self, out=""):
        if self.bad:
            tail = "\n".join("      " + ln for ln in out.splitlines()[-12:])
            raise AssertionError(f"{self.name}: " + "; ".join(self.bad) + (f"\n    output tail:\n{tail}" if out else ""))


def same(check, got, want, what):
    if got != want:
        i = next((k for k, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
        check(False, f"{what}: first difference at event {i}: got {got[i:i + 4]}, want {want[i:i + 4]} "
                     f"({len(got)} events, {len(want)} wanted)")


def text(path):
    """A file's text, or "" when it is not there (a missing file is a failed check, never a crash)."""
    try:
        return path.read_text()
    except OSError:
        return ""


def common(check, calls, left):
    check(not [c for c in calls if c.startswith("UNEXPECTED")], f"unexpected python3 calls: "
          f"{[c for c in calls if c.startswith('UNEXPECTED')][:3]}")
    check(not left, f"fake processes still running after the step ended: {left}")


# ------------------------------------------------------------------ scenarios
def scenario_full(tmp):
    rc, out, calls, root, e, left = run(tmp)
    check = Check("full")
    common(check, calls, left)
    check(rc == 0, f"rc {rc}")
    same(check, events(calls), plan_events(e) + put_back_events(), "the order")
    # the arms: every round got its arm's DLL as V56K_CLEANROOM_ICD
    arm = {}
    for line in (e / "plan.txt").read_text().splitlines():
        st = line.split("#", 1)[0].split()
        if st and st[0] == "cell":
            arm[st[1]] = st[2]
    dll = {"A": "opengl32_retail_v0.1.105_a73eb2b5.dll", "B": "opengl32_retail_v0.1.106_8b5f1da7.dll"}
    envs = read_log(tmp.resolve(), ".env")
    for ln in envs:
        m = re.search(r"--only (\S+)", ln)
        cell = m.group(1) if m else "?"
        want = dll[arm.get(cell, "A")]
        check(ln.startswith(f"icd={want} "), f"round {cell} ran with {ln.split()[0]}, not icd={want}")
        cf = "cells_tse.json" if cell.startswith("tse") else "cells_cs.json"
        check(f"/{cf} " in ln and " --cfg 5 " in ln and " --stop-on-cell-failure --no-shots --cell-timeout 2400 " in ln,
              f"round {cell}: {ln[:160]}")
    check(len(envs) == 29, f"{len(envs)} rounds (28 cells + the boot wanted)")
    # every box step in its own session (run_step); the hold, the plan check and the table are not box steps
    for ln in read_log(tmp.resolve(), ".sid"):
        own, rest = ln.split(" ", 1)
        boxstep = re.search(r"v56k_aa_round\.py|cswbox\.py|games_gone\.py|restore_icd\.py|gatebox\.py release", rest)
        if boxstep:
            check(own == "own", f"not in its own session: {rest[:90]}")
    nplan = sum(1 for ln in (e / "plan.txt").read_text().splitlines() if ln.split("#", 1)[0].split())
    steps = text(e / "steps.csv").splitlines()
    check(nplan == 35 and len(steps) == 1 + 2 * nplan and all(s.endswith(",1") for s in steps[1:] if ",end," in s),
          f"steps.csv: {len(steps)} lines for {nplan} plan steps")
    check(text(e / "state.txt").strip() == "state=0100 glide=d2c099dc icd=aa5b20e2", "state.txt")
    txt = text(e / "cswsum.txt")
    check("0 of 28 cells have a bench row" in txt and "Glide d2c099dc (from state.txt" in txt, "cswsum.txt")
    check(re.search(r"done \d\d:\d\d:\d\d \(exit 0\)", out), "no 'done ... (exit 0)'")
    check.done(out)


def scenario_sigint(tmp):
    rc, out, calls, root, e, left = run(tmp, signal_at=r"FAKE BENCH RUNNING cs03", fake_rounds="cs03")
    check = Check("sigint")
    common(check, calls, left)
    check(rc == 130, f"rc {rc}")
    ev = events(calls)
    want = plan_events(e, upto=("cs03", "stopped"))
    same(check, ev[:len(want)], want, "the order up to cs03")
    rest = ev[len(want):]
    fin = [x for x in rest if x.startswith("FAKE")]
    check(set(fin) >= {"FAKE ROUND FINALLY cs03", "FAKE BENCH FINALLY cs03"}, f"finally blocks: {fin}")
    check([x for x in rest if not x.startswith("FAKE")] == put_back_events(end_path=False),
          f"after the signal: {[x for x in rest if not x.startswith('FAKE')]}")
    gi = ev.index("games_gone", len(want))
    check(all(ev.index(x) < gi for x in ("FAKE ROUND FINALLY cs03", "FAKE BENCH FINALLY cs03") if x in ev),
          "the round ended before the put-back began")
    check("SIGINT at" in out and "SIGINT to the running step" in out, "the signal is reported")
    check.done(out)


def scenario_stage_fail(tmp):
    rc, out, calls, root, e, left = run(tmp, rc_stage="1")
    check = Check("stage_fail")
    common(check, calls, left)
    check(rc == 1, f"rc {rc}")
    same(check, events(calls), plan_events(e, stage_rc=1) + put_back_events(), "the order")
    check("the tools could not be staged" in out, "the stop is reported")
    check.done(out)


def scenario_hold_refused(tmp):
    rc, out, calls, root, e, left = run(tmp, rc_hold="3")
    check = Check("hold_refused")
    common(check, calls, left)
    check(rc == 1, f"rc {rc}")
    same(check, events(calls), ["check_plan", "box_state", "local_glides", "hold300"], "the order")
    check("could not be held off autodeploy" in out, "the refusal is reported")
    check.done(out)


def scenario_round_fail(tmp):
    rc, out, calls, root, e, left = run(tmp, fail_rounds="cs05")
    check = Check("round_fail")
    common(check, calls, left)
    check(rc == 1, f"rc {rc}")
    same(check, events(calls), plan_events(e, upto=("cs05", "fail")) + put_back_events(), "the order")
    check("cell cs05 did not finish" in out, "the stop is reported")
    check.done(out)


def scenario_agent_dead(tmp):
    rc, out, calls, root, e, left = run(tmp, dead_rounds="cs07")
    check = Check("agent_dead")
    common(check, calls, left)
    check(rc == 1, f"rc {rc}")
    same(check, events(calls), plan_events(e, upto=("cs07", "dead")) + put_back_events(), "the order")
    check("the agent is not answering after round cs07 (rc 3) - no after-reads" in out, "the reason is reported")
    check.done(out)


def scenario_putback_game(tmp):
    # games_gone answers 0 for the three ICD swaps, then 1 (a game is up) from the put-back on
    rc, out, calls, root, e, left = run(tmp, rc_games_gone="0 0 0 1")
    check = Check("putback_game")
    common(check, calls, left)
    check(rc == 1, f"rc {rc}")
    ev = events(calls)
    want = plan_events(e)
    same(check, ev[:len(want)], want, "the plan")
    check(ev[len(want):] == ["hold60", "games_gone", "games_gone", "games_gone", "unstage", "box_state", "local_glides",
                             "cswsum", "release"], f"the put-back: {ev[len(want):]}")
    check("was NOT put back" in out and "restore_icd.py" in out, "the operator is told how to put it back")
    check.done(out)


def scenario_state_0104(tmp):
    rc, out, calls, root, e, left = run(tmp, rc_box_state="1 0")
    check = Check("state_0104")
    common(check, calls, left)
    check(rc == 0, f"rc {rc}")
    same(check, events(calls), plan_events(e, state="0104") + put_back_events(state="0104"), "the order")
    check(any(re.search(r"restore_icd\.py --icd \S+opengl32_retail_v0\.1\.104\.dll --want c8a1f86d --local$", c)
              for c in calls), "0.1.104 goes back")
    check(text(e / "state.txt").strip() == "state=0104 glide=877684c2 icd=c8a1f86d", "state.txt")
    txt = text(e / "cswsum.txt")
    check("!!! this run's Glide is 877684c2, NOT observations 1 and 2's d2c099dc" in txt, "cswsum flags 0104")
    check.done(out)


def scenario_neither(tmp):
    rc, out, calls, root, e, left = run(tmp, rc_box_state="1")
    check = Check("neither")
    common(check, calls, left)
    check(rc == 1, f"rc {rc}")
    same(check, events(calls), ["check_plan", "box_state", "box_state 0104"], "the order")
    check("is neither 094g" in out, "the refusal is reported")
    check.done(out)


SCENARIOS = {"full": scenario_full, "sigint": scenario_sigint, "stage_fail": scenario_stage_fail,
             "hold_refused": scenario_hold_refused, "round_fail": scenario_round_fail,
             "agent_dead": scenario_agent_dead, "putback_game": scenario_putback_game,
             "state_0104": scenario_state_0104, "neither": scenario_neither}


def _scratch():
    base = Path(os.environ.get("TMPDIR") or HERE / ".tmp")
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="cswarm-rec.", dir=base))


def _pytest(name, tmp_path):
    try:
        need_tools()
    except Skip as s:
        import pytest
        pytest.skip(f"SKIPPED LOUDLY: {s}")
    SCENARIOS[name](tmp_path)


def test_full(tmp_path):
    _pytest("full", tmp_path)


def test_sigint(tmp_path):
    _pytest("sigint", tmp_path)


def test_stage_fail(tmp_path):
    _pytest("stage_fail", tmp_path)


def test_hold_refused(tmp_path):
    _pytest("hold_refused", tmp_path)


def test_round_fail(tmp_path):
    _pytest("round_fail", tmp_path)


def test_agent_dead(tmp_path):
    _pytest("agent_dead", tmp_path)


def test_putback_game(tmp_path):
    _pytest("putback_game", tmp_path)


def test_state_0104(tmp_path):
    _pytest("state_0104", tmp_path)


def test_neither(tmp_path):
    _pytest("neither", tmp_path)


def main():
    names = sys.argv[1:] or list(SCENARIOS)
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        print(f"unknown scenario(s) {unknown}; known: {', '.join(SCENARIOS)}")
        return 2
    try:
        need_tools()
    except Skip as s:
        print(f"SKIP (LOUDLY): {s}")
        print("RECORDER TEST NOT RUN")
        return 2
    bad = 0
    for n in names:
        tmp = _scratch()
        t0 = time.time()
        try:
            SCENARIOS[n](tmp)
            print(f"ok   {n} ({time.time() - t0:.1f} s)")
        except AssertionError as e:
            bad += 1
            print(f"FAIL {n} ({time.time() - t0:.1f} s): {e}")
        except Exception as e:                      # a crash in the test is a failure, said as one
            bad += 1
            print(f"FAIL {n} ({time.time() - t0:.1f} s): the test itself raised {type(e).__name__}: {e}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("RECORDER TEST OK" if not bad else f"RECORDER TEST FAILED ({bad} of {len(names)})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
