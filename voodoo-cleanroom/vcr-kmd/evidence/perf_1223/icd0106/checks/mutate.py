#!/usr/bin/env python3
"""mutate.py - the ICD 0.1.106 gate's mutation check (clean-room lane, 2026-12-23).

Each mutant is a scratch copy of run_gate.sh with one deliberate fault. It runs against every case of
tests/python/test_icd0106_gate.py that runs the gate (ICD0106_GATE_UNDER_TEST=<copy>, stopping at the
first failure). A mutant is KILLED when a case fails, and SURVIVES when every case passes.

    python3 checks/mutate.py [--only <name>,...] [--keep <dir>]

Prints one line per mutant and exits 1 when any mutant survives. Nothing here talks to a network:
the cases run the gate with python3 replaced by a recorder.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE.parent / "run_gate.sh"
REPO = HERE.parents[5]
TEST = REPO / "tests/python/test_icd0106_gate.py"
# the cases that do not run run_gate.sh (or run only the real one): left out
NOT_GATE = ("dll", "sse2", "merge", "conflicts", "md5sums", "dry_run", "speed_rule", "icdpick", "selftests",
            "readme", "g106sum", "benchfeat")

# (name, what it breaks, old text, new text): old must occur exactly once
MUTANTS = [
    ("no-setsid", "a step runs in the gate's own session",
     'setsid env --default-signal=INT "$@" 7>&- 8>&- &', 'env --default-signal=INT "$@" 7>&- 8>&- &'),
    ("sigint-ignored", "a step starts with SIGINT ignored (no --default-signal)",
     'setsid env --default-signal=INT "$@" 7>&- 8>&- &', 'setsid env "$@" 7>&- 8>&- &'),
    ("stop-with-term", "the running step is stopped with SIGTERM (no finally blocks)",
     '    kill -INT -- -$pg 2> /dev/null\n    t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT ]',
     '    kill -TERM -- -$pg 2> /dev/null\n    t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT ]'),
    ("no-exit-trap", "no EXIT trap", "  trap on_exit EXIT\n", ""),
    ("no-term-trap", "SIGTERM untrapped", "  trap 'on_signal TERM 143' TERM\n", ""),
    ("cleaned-early", "the end path marks the gate CLEANED before it puts the box back",
     "quiet_signals\nput_back || fail=1\nCLEANED=1\n", "quiet_signals\nCLEANED=1\nput_back || fail=1\n"),
    ("no-quiet-end", "a signal during the final put-back stops it",
     "quiet_signals\nput_back || fail=1\nCLEANED=1\n", "put_back || fail=1\nCLEANED=1\n"),
    ("no-games-gone", "the put-back restores without waiting for the games",
     "    run_step python3 $E/games_gone.py --host $HOST; g=$?\n", "    g=0\n"),
    ("no-local-glides-after", "the put-back does not look for a Glide left beside a game",
     '  run_step python3 $LG > $E/local_glides_after.txt 2>&1 || { echo "!!! a glide3x.dll is left beside a game"; bad=1; }\n',
     ""),
    ("release-any", "the hold is released without its name",
     'run_step python3 $GB release --by "$HOLDBY"', "run_step python3 scripts/fleet/deployhold.py release $HOST"),
    ("no-refresh", "the hold is not refreshed before a piece",
     '    refresh "round_$name/$piece" $hm || return 1\n', ""),
    ("hold-300", "a piece's hold is 300 min whatever its cells (review 1, finding 6)",
     '    refresh "round_$name/$piece" $hm || return 1\n', '    refresh "round_$name/$piece" || return 1\n'),
    ("allow-wide", "the downgrade permission is given to a B piece too",
     'ALLOW=" main_a2/q2rt', 'ALLOW=" main_b/q2rt main_a2/q2rt'),
    ("allow-narrow", "a shot that needs the downgrade permission does not get it",
     ' shot:rta16r "', ' "'),
    ("no-tse-sysicd", "TSE rounds run on whatever system ICD is there", "    cs_*|tse_*)\n", "    cs_*)\n"),
    ("reboot-every-round", "every round's first piece may reboot", '    round $name $arm --no-reboot || stop',
     '    round $name $arm || stop'),
    ("no-pagereads-after", "no page read after a P piece", '    [ "$pr" = P ] && pagereads "$name/$piece" after\n',
     ""),
    ("no-calib-d3", "no calibration after the DOOM 3 rounds", "if [ $ok = 1 ]; then calib after_d3; fi\n", ""),
    ("no-probe", "no board check after a shot", '  probe "shot $label"\n', ""),
    ("piece-fail-goes-on", "a failed piece does not end its round",
     "    [ $rc = 0 ] || break\n", ""),
    ("no-evidence-check", "evidence of an earlier run is not refused",
     'if [ -n "$LEFT" ] && [ "$DRY" != 1 ]; then', 'if false; then'),
    ("no-mkcells-check", "the plan files are not checked",
     "python3 $G0 $E/checks/mkcells.py --check $E > /dev/null 2>&1 \\\n  ||", "true \\\n  ||"),
    ("no-bench-check", "a bench without master's DOOM 3 close and CD-key guard is not refused (review 1, finding 4)",
     "python3 $G0 $E/checks/benchfeat.py \\\n  ||", "true \\\n  ||"),
    ("no-md5-db", "the candidate DLL's md5 is not checked (review 2, finding 3)", 'md5is "$DB" 8b5f1da7\n', ""),
    ("sysicd-ignores-restore", "a system ICD that did not install is ignored (review 2, finding 3)",
     "  run_step python3 $RESTORE --icd $dll --want $(arm_md5 $1)\n}",
     "  run_step python3 $RESTORE --icd $dll --want $(arm_md5 $1); return 0\n}"),
    ("arm-swap", "round main_b runs on A", "main_b:B", "main_b:A"),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="")
    ap.add_argument("--keep", default=None, help="write the mutants here (default: a temp dir, deleted)")
    a = ap.parse_args()
    text = GATE.read_text()
    only = set(filter(None, a.only.split(",")))
    tmp = Path(a.keep) if a.keep else Path(tempfile.mkdtemp(prefix="icd0106mut."))
    tmp.mkdir(parents=True, exist_ok=True)
    survived = 0
    sel = "not (" + " or ".join(NOT_GATE) + ")"
    for name, what, old, new in MUTANTS:
        if only and name not in only:
            continue
        n = text.count(old)
        if n != 1:
            print(f"{name:22s} BAD MUTANT: its text occurs {n} times")
            survived += 1
            continue
        m = tmp / f"run_gate.{name}.sh"
        m.write_text(text.replace(old, new))
        t0 = time.time()
        env = {**os.environ, "ICD0106_GATE_UNDER_TEST": str(m), "PYTHONDONTWRITEBYTECODE": "1"}
        r = subprocess.run([sys.executable, "-m", "pytest", str(TEST), "-p", "no:cacheprovider", "-x", "-q",
                            "-o", "console_output_style=classic", "-k", sel], cwd=str(REPO), env=env,
                           capture_output=True, text=True, timeout=3600)
        first = re.search(r"^FAILED \S+::(\S+)", r.stdout, re.M)
        if r.returncode == 0:
            survived += 1
            print(f"{name:22s} SURVIVED ({what}) {time.time() - t0:.0f} s")
        else:
            print(f"{name:22s} killed by {first.group(1) if first else '(rc %d)' % r.returncode}"
                  f" ({what}) {time.time() - t0:.0f} s")
        sys.stdout.flush()
    if not a.keep:
        for f in tmp.iterdir():
            f.unlink()
        tmp.rmdir()
    print(f"{len(only) or len(MUTANTS)} mutant(s), {survived} survived")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
