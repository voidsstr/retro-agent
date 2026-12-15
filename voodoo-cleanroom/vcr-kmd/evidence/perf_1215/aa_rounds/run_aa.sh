#!/bin/bash
# Unattended AA rounds on .124 (user, 2026-12-15: "the aa runs can be unsupervised").
# One AA setting per CLEAN boot (safe-reboot inside the tool), SliAA armed only for the round,
# disarmed + cfg 5 in a finally. Stops at the first round that does not end cleanly.
# Stack: vcr-kmd f8364ee6/a47e964c, Glide 0fa2da0a (samemode h5), ICD 0.1.89 d1bcbea3; 4 chips.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/aa_rounds
for spec in "6 cfg6_2x" "7 cfg7_4x" "8 cfg8_8x"; do
  set -- $spec
  echo "=== $(date +%T) cfg $1 -> $E/$2"
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg $1 --outdir $E/$2 > $E/$2.log 2>&1
  rc=$?
  echo "=== $(date +%T) cfg $1 exit $rc"
  tail -30 $E/$2.log
  if [ $rc -ne 0 ]; then echo "STOPPING: cfg $1 did not end cleanly"; exit $rc; fi
done
echo "=== all AA rounds done $(date +%T)"
