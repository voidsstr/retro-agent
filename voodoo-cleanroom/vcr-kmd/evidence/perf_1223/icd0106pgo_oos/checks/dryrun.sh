#!/bin/bash
# checks/dryrun.sh - the out-of-sample PGO step's dry run, as its author ran it: run_step.sh with DRY_RUN=1 and
# HOME an EMPTY scratch folder, so deployhold.py and gatebox.py read and write holds there and never in
# ~/.retro-fleet (no real hold is read or written). Nothing here talks to a fleet box: every box-touching
# step is planned (v56k_aa_round.py --dry-run) or replayed under ../icd0106/checks/guard.py, which fails a
# check that tries to open a connection.
#     bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos/checks/dryrun.sh
# writes ../dryrun.txt (run_step.sh's output) and ../dryrun/ (the plans); exit = run_step.sh's (0 = DRY RUN OK).
# PYTHONUSERBASE keeps the user's site-packages (numpy) importable once HOME moves; PGO_OOS_ARCHIVE keeps the
# in-sample archive's path (run_step.sh copies an absent arm DLL in from there, md5-checked).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos
UB=$(python3 -m site --user-base) || exit 1
ARCH=${PGO_OOS_ARCHIVE:-$HOME/.retro-fleet/v5-builds/q2once-1223-full}
T=$(mktemp -d "${TMPDIR:-/tmp}/pgo-oos-dryhome.XXXXXX") || exit 1
trap 'rm -rf -- "$T"' EXIT
HOME=$T PYTHONUSERBASE=$UB PGO_OOS_ARCHIVE=$ARCH DRY_RUN=1 bash $E/run_step.sh > $E/dryrun.txt 2>&1
rc=$?
tail -3 $E/dryrun.txt
if [ -n "$(ls -A "$T")" ]; then
  echo "(the scratch HOME held after the run: $(cd "$T" && find . -mindepth 1 | head -5 | tr '\n' ' ')- removed)"
fi
exit $rc
