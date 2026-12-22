#!/bin/bash
# The xstrips gate's offline self-test (clean-room lane, 2026-12-21). Nothing here talks to a box, a VM
# or the network; every step writes only in its own temp dir (under $TMPDIR) and removes it.
#   xssum_cases.py    62 folders: the good one passes, the xstrips2 reviewer's vacuous one and one
#                     damaged copy per rule fail, each with the rule's own words
#   xssum_mutants.py  49 mutants of xssum.py, each weakening one rule: all must be KILLED
#   xshot_cases.sh    xshot.py raises the close to 60 s, passes trishot's arguments and exit status
#   xshot_mutants.py  5 mutants of xshot.py (and the unmutated control)
#   gate_cases.sh     the REAL run_gate.sh in a mock repo whose tools are stubs: 14 cases
#   gate_mutants.py   11 mutants of run_gate.sh, each dropping one safeguard: all must be KILLED
# and the mutation checks of the candidate's two host tests (tests/native/test_icd_xstrips.c on
# copies of its pin, tests/python/test_icd_xstrips_source.py on rewritten copies of the branch):
#   hosttest_native_mutants.py   31 mutants: exactly the 4 known survivors survive (README)
#   hosttest_source_mutants.py   31 mutants and the unmutated control: all killed, the control passes
# The fork's fxapi.c at 24232e6 (the DLL's source) is read through git from voodoo-cleanroom/build/
# retro3dfx-gl (this checkout's, else the main tree's); FXAPI=<path> uses that file instead.
# Exit 0 = every step as expected, 1 = a step failed, 2 = a step could not run.
S=$(dirname "$(readlink -f "$0")")
rc=0
step() {   # step <name> <command...>
  local name=$1 out r; shift
  out=$("$@" 2>&1); r=$?
  if [ $r = 0 ]; then echo "ok   $name: $(echo "$out" | tail -1)"
  else echo "FAIL $name (exit $r):"; echo "$out" | grep -E "^FAIL|FAIL:|SURVIVED|!!!|==" | head -20
       if [ $r = 2 ]; then [ $rc = 1 ] || rc=2; else rc=1; fi
  fi
}
step xssum_cases python3 $S/xssum_cases.py
step xssum_mutants python3 $S/xssum_mutants.py
step xshot_cases bash $S/xshot_cases.sh
step xshot_mutants python3 $S/xshot_mutants.py
step gate_cases bash $S/gate_cases.sh
step gate_mutants python3 $S/gate_mutants.py
step hosttest_native_mutants python3 $S/hosttest_native_mutants.py
step hosttest_source_mutants python3 $S/hosttest_source_mutants.py
exit $rc
