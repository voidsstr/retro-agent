#!/bin/bash
# bash_signals.sh - what this host's bash does with a signal a script has NOT trapped while it has an
# EXIT trap, and with a second one while that trap runs (clean-room lane, perf_1222/glide094l_fifostat).
# run_fifostat.sh's trapped set and its comments rest on these. Host only. No fault signal (ILL, ABRT,
# SEGV, ...) is sent: one would leave a crash report.
#
#     bash checks/bash_signals.sh > checks/bash_signals.txt 2>&1
bash --version | head -1
one() {   # one <label> <script for bash -c>
  local out rc
  out=$(bash -c "$2" 2>&1)
  rc=$?
  echo "$1: rc $rc; printed: $(echo "$out" | tr '\n' '|')"
}
for s in QUIT PROF XCPU TERM; do
  one "SIG$s, untrapped, EXIT trap set" \
    "trap 'echo EXIT-trap-ran' EXIT; kill -$s \$\$; echo went-on; sleep 0.2; echo reached-its-end"
done
one "SIGXCPU, then a second SIGXCPU inside the EXIT trap the first ran" \
  "trap 'echo EXIT-trap-start; kill -XCPU \$\$; sleep 0.2; echo EXIT-trap-end' EXIT; kill -XCPU \$\$; echo went-on"
one "a normal exit, then SIGXCPU inside the EXIT trap" \
  "trap 'echo EXIT-trap-start; kill -XCPU \$\$; sleep 0.2; echo EXIT-trap-end' EXIT; exit 0"
one "SIGXCPU trapped as an echo, sent inside the EXIT trap" \
  "trap 'echo XCPU-reported' XCPU; trap 'echo EXIT-trap-start; kill -XCPU \$\$; sleep 0.2; echo EXIT-trap-end' EXIT; exit 0"
