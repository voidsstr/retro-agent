#!/usr/bin/env python3
"""mutate2.py - break each rule of shadowsim2.py in turn and confirm a test catches it.

For every mutation below: copy shadowsim2.py to a temporary folder with ONE rule broken, run
tests/python/test_shadowsim2.py against the copy (SHADOWSIM2_PATH), and record whether a test fails.
The original is never edited. A mutation whose text is not found exactly once is reported BAD (the
table is stale), and one whose copy does not load is BROKEN; one that no test catches is SURVIVED.
Any of the three makes the run exit 1. The mutations marked
"traces" are caught only by the tests that need the archived FIFOSTAT traces.

  python3 -B mutate2.py [--only S1,R3] [--jobs N]

Nothing here talks to a network or a fleet box.
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
TEST = REPO / "tests/python/test_shadowsim2.py"

MUTATIONS = [
    # (id, the rule it breaks, needs the traces, old text, new text)
    ("S1", "mode 2 does not trickle", False,
     '    trickle = policy == "p2"\n', '    trickle = policy in ("p2", "m2")\n'),
    ("S2", "mode 3 drains and fences at every packet end", False,
     '    every_end = policy in ("m3", "m3nf")\n', '    every_end = False\n'),
    ("S3", "cb is charged for every byte through the mirror", False,
     '                if K.cb > 0:\n', '                if False:\n'),
    ("S4", "a fence waits for the bus to drain to qf bytes", False,
     '            w = (st["Q"] - K.qf) / P.R if st["Q"] > K.qf else 0.0\n', '            w = 0.0\n'),
    ("S5", "a counted wrap copies the lap's tail", False,
     '        wset = wraps.get(row["frame"], ()) if wraps else ()\n', '        wset = ()\n'),
    ("S6", "mode 2's cap copies the whole backlog (keep 0)", False,
     '                    n = st["pending"] if not trickle else st["pending"] - max(0.0, S.cap - S.policy_lead)\n',
     '                    n = st["pending"] - max(0.0, S.cap - ss.POLICY_LEAD)\n'),
    ("S7", "FIFOSTAT's hook is taken out of both frames", True,
     '    return {"rate_pct": 100.0 * (T.meas / (fb - T.hooks) - 1.0),',
     '    return {"rate_pct": 100.0 * (T.raw / fb - 1.0),'),
    ("S8", "the stall a shadow mode removes is the session's measured one", False,
     '                        gone = d - I - delta\n', '                        gone = 0.5 * (d - I - delta)\n'),
    ("S9", "the sensitivity run's slice fence follows every trickle copy", False,
     '                if slice_fence:                            # against sec. 3.3: a fence after every slice\n'
     '                    fence()\n',
     '                if slice_fence:                            # against sec. 3.3: a fence after every slice\n'
     '                    pass\n'),
    # the fit, the range and the decision (the review of 2026-12-24: R1-R4 passed every test then)
    ("R1", "cb is the titles' MEAN, not one title's", False,
     '        K = K.copy(cb=sum(v[0] for v in cbs.values()) / len(cbs))\n',
     '        K = K.copy(cb=cbs["rt"][0])\n'),
    ("R2", "cb is fitted on mode 2", False,
     'cbs[key] = solve(lambda v: run(ss, T, K.copy(cb=v), "m2", removed=removed',
     'cbs[key] = solve(lambda v: run(ss, T, K.copy(cb=v), "m3", removed=removed'),
    ("R3", "the decision's range and robustness count only calibrations within the tolerance", False,
     '    wt = sorted(v for v in rates if info[v]["within_tol"])\n', '    wt = sorted(rates)\n'),
    ("R4", "the joint split's range ends at the smaller title's call alone, found per run", False,
     '    return 0.0, min(v[0] for v in call_alone.values())\n', '    return 0.0, 50.0\n'),
    ("R5", "a calibration whose solve did not converge is not within the tolerance", False,
     '    cal["within_tol"] = worst <= tol and cal["solves_ok"]\n', '    cal["within_tol"] = worst <= tol\n'),
    ("R6", "a packet-bounded trickle rounds down to a packet end", False,
     '                n = whole(n, False)\n', '                n = n\n'),
    ("R7", "m3nf takes no fence at a packet end", False,
     '    end_fence = policy == "m3"\n', '    end_fence = policy in ("m3", "m3nf")\n'),
    ("R8", "a last-N target uses the LATEST runs", False,
     '            moved = rate_of(r[0], r[cm][-n:])\n', '            moved = rate_of(r[0], r[cm][:n])\n'),
    ("R9", "the decision is robust only when no calibration within the tolerance disagrees", False,
     '    other = [v for v in wt if go[v] != go[central]]\n', '    other = []\n'),
    ("R10", "a packet-bounded cap copy rounds up to a packet end", False,
     '                        n = whole(n, True)\n', '                        n = whole(n, False)\n'),
]


def judge_one(mut, src):
    """(verdict, line): run the tests against a copy with this one mutation"""
    mid, rule, traces, old, new = mut
    if src.count(old) != 1:
        return "BAD", f"{mid} BAD: its text is found {src.count(old)} times ({rule})"
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "shadowsim2.py"
        p.write_text(src.replace(old, new))
        env = dict(os.environ, SHADOWSIM2_PATH=str(p), SHADOWSIM2_EVIDENCE=str(HERE.parent.parent),
                   PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", str(TEST)],
                           capture_output=True, text=True, env=env, timeout=1800)
    out = r.stdout + r.stderr
    failed = [ln.split(" ")[1] for ln in out.splitlines() if ln.startswith("FAILED ")]
    errors = [ln for ln in out.splitlines() if ln.startswith("ERROR ")]
    skipped_all = "skipped" in out and "passed" not in out and not failed
    if r.returncode != 0 and failed:
        return "CAUGHT", f"{mid} CAUGHT by {failed[0].split('::')[-1]} ({rule})"
    if errors:                                 # the copy did not even load: no test judged the rule
        return "BAD", f"{mid} BROKEN: {errors[0][:160]} ({rule})"
    if skipped_all:
        return "BAD", f"{mid} NOT RUN: every test skipped ({rule})"
    note = " - it needs the FIFOSTAT traces" if traces else ""
    return "SURVIVED", f"{mid} SURVIVED ({rule}){note}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", default="")
    ap.add_argument("--jobs", type=int, default=1, help="mutants tested at once (each its own pytest)")
    a = ap.parse_args(argv)
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    src = (HERE / "shadowsim2.py").read_text()
    todo = [m for m in MUTATIONS if not only or m[0] in only]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max(1, a.jobs)) as ex:
        res = list(ex.map(lambda m: judge_one(m, src), todo))
    for _, line in res:
        print(line)
    bad = sum(v == "BAD" for v, _ in res)
    survived = sum(v == "SURVIVED" for v, _ in res)
    print(f"{len(res)} mutations: {sum(v == 'CAUGHT' for v, _ in res)} caught, {survived} survived, {bad} bad")
    return 1 if (bad or survived) else 0


if __name__ == "__main__":
    sys.exit(main())
