#!/usr/bin/env python3
"""mutate2.py - break each rule of shadowsim2.py in turn and confirm a test catches it.

For every mutation below: copy shadowsim2.py to a temporary folder with ONE rule broken, run
tests/python/test_shadowsim2.py against the copy (SHADOWSIM2_PATH), and record whether a test fails.
The original is never edited. A mutation whose text is not found exactly once is reported BAD (the
table is stale), and one whose copy does not load is BROKEN; one that no test catches is SURVIVED.
Any of the three makes the run exit 1. The mutations marked
"traces" are caught only by the tests that need the archived FIFOSTAT traces.

  python3 -B mutate2.py [--only S1,S3]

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
     '    every_end = policy == "m3"\n', '    every_end = False\n'),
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
     '                if slice_fence:                            # against sec. 5.3: a fence after every slice\n'
     '                    fence()\n',
     '                if slice_fence:                            # against sec. 5.3: a fence after every slice\n'
     '                    pass\n'),
]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", default="")
    a = ap.parse_args(argv)
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    src = (HERE / "shadowsim2.py").read_text()
    bad = survived = 0
    for mid, rule, traces, old, new in MUTATIONS:
        if only and mid not in only:
            continue
        if src.count(old) != 1:
            print(f"{mid} BAD: its text is found {src.count(old)} times ({rule})")
            bad += 1
            continue
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "shadowsim2.py"
            p.write_text(src.replace(old, new))
            env = dict(os.environ, SHADOWSIM2_PATH=str(p), SHADOWSIM2_EVIDENCE=str(HERE.parent.parent),
                       PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", str(TEST)],
                               capture_output=True, text=True, env=env, timeout=900)
            out = r.stdout + r.stderr
            failed = [ln.split(" ")[1] for ln in out.splitlines() if ln.startswith("FAILED ")]
            errors = [ln for ln in out.splitlines() if ln.startswith("ERROR ")]
            skipped_all = "skipped" in out and "passed" not in out and not failed
            if r.returncode != 0 and failed:
                print(f"{mid} CAUGHT by {failed[0].split('::')[-1]} ({rule})")
            elif errors:                       # the copy did not even load: no test judged the rule
                print(f"{mid} BROKEN: {errors[0][:160]} ({rule})")
                bad += 1
            elif skipped_all:
                print(f"{mid} NOT RUN: every test skipped ({rule})")
                bad += 1
            else:
                note = " - it needs the FIFOSTAT traces" if traces else ""
                print(f"{mid} SURVIVED ({rule}){note}")
                survived += 1
    return 1 if (bad or survived) else 0


if __name__ == "__main__":
    sys.exit(main())
