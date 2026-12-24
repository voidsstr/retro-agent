#!/bin/bash
# checks/dryrun.sh [A|B] - lever D's .124 steps' dry run, as its author ran it: run_step.sh with DRY_RUN=1 and
# HOME an EMPTY scratch folder, so deployhold.py and gatebox.py read and write holds there and never in
# ~/.retro-fleet (no real hold is read or written). Nothing here talks to a fleet box: every box-touching step
# is planned (v56k_aa_round.py --dry-run) or replayed under ../../../perf_1223/icd0106/checks/guard.py, which
# fails a check that tries to open a connection or start a process.
#     bash voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/checks/dryrun.sh        (both steps)
#     bash voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/checks/dryrun.sh B      (one)
# writes ../dryrun_a.txt and ../dryrun_b.txt (run_step.sh's output) and ../a/dryrun/, ../b/dryrun/ (the plans);
# exit 0 only when every step asked for ended "DRY RUN OK". PYTHONUSERBASE keeps the user's site-packages (numpy)
# importable once HOME moves; DEFER_ARCHIVE keeps the build archive's path (run_step.sh copies an absent DLL in
# from there, md5-checked against that archive's MD5SUMS).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124
UB=$(python3 -m site --user-base) || exit 1
ARCH=${DEFER_ARCHIVE:-$HOME/.retro-fleet/v5-builds/icd0108}
steps=${1:-A B}
bad=0
for s in $steps; do
  case $s in A|B) ;; *) echo "usage: dryrun.sh [A|B]"; exit 2;; esac
  l=$(tr AB ab <<< "$s")
  T=$(mktemp -d "${TMPDIR:-/tmp}/defer124-dryhome.XXXXXX") || exit 1
  env -u V56K_CLEANROOM_ICD -u V56K_CLEANROOM_GLIDE -u V56K_ALLOW_ICD_DOWNGRADE \
    HOME=$T PYTHONUSERBASE=$UB DEFER_ARCHIVE=$ARCH DRY_RUN=1 bash $D/run_step.sh $s > $D/dryrun_$l.txt 2>&1
  rc=$?
  echo "== step $s (exit $rc):"
  tail -n 3 $D/dryrun_$l.txt
  if [ -n "$(ls -A "$T")" ]; then
    echo "(the scratch HOME held after the run: $(cd "$T" && find . -mindepth 1 | head -n 5 | tr '\n' ' ')- removed)"
  fi
  rm -rf -- "$T"
  [ $rc = 0 ] && [ "$(tail -n 1 $D/dryrun_$l.txt)" = "DRY RUN OK" ] || bad=1
done
exit $bad
