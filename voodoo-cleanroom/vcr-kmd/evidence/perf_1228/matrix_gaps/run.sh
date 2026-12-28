#!/bin/bash
# The never-measured V5 6000 matrix cells (voodoo-cleanroom/docs/remaining-work.md, "Speed against
# the published rows"), clean-room lane, on .124 as found 2026-12-28: system ICD 0.1.100 aa5b20e2
# (the retrogl lanes stage that same build, V56K_CLEANROOM_ICD below), system32 h5 Glide, vcr-kmd
# vcrdd f0ab04f8 / vcrmp acded001. One AA setting per clean safe-reboot boot (v56k_aa_round.py),
# cfg 5 first as the same-stack no-AA reference. Stops at the first round that does not end
# cleanly, or when the box is not idle (a person on it).
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1228/matrix_gaps
export V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
for spec in "5 cfg5_noaa" "6 cfg6_2x" "7 cfg7_4x" "8 cfg8_8x"; do
  set -- $spec
  if ! python3 scripts/fleet/boxbusy.py 192.168.1.124; then echo "STOPPING: .124 is not idle"; exit 20; fi
  python3 scripts/fleet/deployhold.py hold 192.168.1.124 240 "matrix_gaps round cfg $1" >/dev/null 2>&1 || true
  echo "=== $(date +%T) cfg $1 -> $E/$2"
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg $1 --cells-file $E/cells.json \
      --no-shots --outdir $E/$2 > $E/$2.log 2>&1
  rc=$?
  echo "=== $(date +%T) cfg $1 exit $rc"
  tail -25 $E/$2.log
  if [ $rc -ne 0 ]; then echo "STOPPING: cfg $1 did not end cleanly"; exit $rc; fi
done
echo "=== all rounds done $(date +%T)"
