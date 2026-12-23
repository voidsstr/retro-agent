#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""mutlines.py - host/mutants.txt's MUT lines from the mutant harnesses that
tests/python/test_mglx_f7_bodies.py builds (plan F7's evidence, clean-room lane, mglx, 2026-12-23).

    python3 mutlines.py <the test's f7 build folder>

Run the test with --basetemp=<dir> first; the folder is <dir>/f70. For each mutant it runs
./f7_mut_<name> there and prints one line: the EDGE line's bad and gbad, and each pass's
words_bad and disp_bad, the passes in name order. Exit 0 printed all six, 1 a harness is
missing or printed no EDGE line."""
import os
import subprocess
import sys

MUTANTS = ("a_from_b", "b_from_g", "h1_lim0", "last_pair_after_xy", "ortho_no_pair0", "t1_by_s1")


def kv(line):
    head = line.split(" emitter=")[0]
    return dict(p.split("=", 1) for p in head.split()[1:] if "=" in p)


def main():
    d = sys.argv[1]
    for name in MUTANTS:
        exe = os.path.join(d, "f7_mut_" + name)
        if not os.path.exists(exe):
            print("no %s" % exe, file=sys.stderr)
            return 1
        out = subprocess.run([exe], cwd=d, capture_output=True, text=True, timeout=600).stdout
        lines = out.splitlines()
        edge = [kv(ln) for ln in lines if ln.startswith("EDGE ")]
        if not edge:
            print("%s printed no EDGE line" % exe, file=sys.stderr)
            return 1
        passes = {kv(ln)["env"]: kv(ln) for ln in lines if ln.startswith(("PASS ", "FAIL "))}
        print("MUT %s edge_bad=%s gbad=%s %s" % (
            name, edge[0]["bad"], edge[0]["gbad"],
            " ".join("%s:words_bad=%s,disp_bad=%s" % (e, passes[e]["words_bad"], passes[e]["disp_bad"])
                     for e in sorted(passes))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
