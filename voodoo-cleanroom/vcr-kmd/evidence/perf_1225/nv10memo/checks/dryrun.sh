#!/bin/bash
# checks/dryrun.sh - the NV10 memo step's dry run, as its author ran it: run_step.sh with DRY_RUN=1 and HOME an EMPTY
# scratch folder, so deployhold.py and gatebox.py read and write holds there and never in ~/.retro-fleet (no real
# hold is read or written). Nothing here talks to a fleet box: every box-touching step is planned
# (v56k_aa_round.py --dry-run) or replayed under ../../../perf_1223/icd0106/checks/guard.py, which fails a check
# that tries to open a connection or start a process.
#     bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/checks/dryrun.sh
# writes ../dryrun.txt (run_step.sh's output) and ../dryrun/ (the plans, .gitignored); exit 0 only when the run
# ended "DRY RUN OK". PYTHONUSERBASE keeps the user's site-packages (numpy, PIL) importable once HOME moves;
# MEMO_ARCHIVE keeps the build archive's path (run_step.sh copies an absent DLL in from there, md5-checked against
# that archive's MD5SUMS).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo
UB=$(python3 -m site --user-base) || exit 1
ARCH=${MEMO_ARCHIVE:-$HOME/.retro-fleet/v5-builds/icd0111nv10memo}
T=$(mktemp -d "${TMPDIR:-/tmp}/nv10memo-dryhome.XXXXXX") || exit 1
env -u V56K_CLEANROOM_ICD -u V56K_CLEANROOM_GLIDE -u V56K_ALLOW_ICD_DOWNGRADE \
  HOME=$T PYTHONUSERBASE=$UB MEMO_ARCHIVE=$ARCH DRY_RUN=1 bash $D/run_step.sh > $D/dryrun.txt 2>&1
rc=$?
echo "== the NV10 memo step's dry run (exit $rc):"
tail -n 3 $D/dryrun.txt
if [ -n "$(ls -A "$T")" ]; then
  echo "(the scratch HOME held after the run: $(cd "$T" && find . -mindepth 1 | head -n 5 | tr '\n' ' ')- removed)"
fi
rm -rf -- "$T"
[ $rc = 0 ] && [ "$(tail -n 1 $D/dryrun.txt)" = "DRY RUN OK" ]
