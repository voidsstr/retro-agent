#!/bin/bash
# Where UE1's CPU goes on Glide (clean-room lane, 2026-12-21). UT 436, Unreal Gold and Deus Ex render
# through GlideDrv -> our g2on3 glide2x -> our h5 Glide on .124, never through our ICD, so the ICD's
# sampler (RETROGL_PROF) cannot see them; UT reads 65 fps at 1024x768x16 against 84 for the period
# Barton 3000+ review, and the research has it CPU-bound. vcrsamp (voodoo-cleanroom/tools/vcrsamp)
# samples the game's busiest thread from OUTSIDE the process - EIP, EBP chain, words at ESP - into
# fxprof's format, which icdprof.py reads unchanged.
# One clean cfg 5 boot (safe-reboot.py), then one round per title with --no-reboot: a warm-up, the
# profiled run and an unprofiled run (the sampler's cost). vcrsamp is started before the round with
# --nth 2, so it skips the warm-up's process and samples the second one; the window per title is in
# ue1prof.py (TITLES) and each run's timeline shows whether it caught a load. The system32 Glides are
# not touched (box_state.py before and after); vcrsamp's files are removed from C:\vcr at the end.
# The box must be in one of its two reviewed states - the gates' (094g d2c099dc + ICD 0.1.100
# aa5b20e2) or deploy0104's (094i 877684c2 + ICD 0.1.104 c8a1f86d) - and in the same one afterwards;
# modules_<t>.txt names the glide3x.dll that ran (UE1 on Glide should not load the ICD; the
# profile's # mod lines show whether it did).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1prof
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
VS=voodoo-cleanroom/tools/vcrsamp/vcrsamp.exe
VS_MD5=ab31fa865cf313b6828cef4de112988a
H="python3 $S/ue1prof.py"
[ "$(md5sum < $VS | cut -d' ' -f1)" = "$VS_MD5" ] || { echo "!!! $VS is not $VS_MD5, the build this script was reviewed with"; exit 1; }
grep -q "vcrsamp.exe md5 \`$VS_MD5\`" voodoo-cleanroom/tools/vcrsamp/README.md \
  || { echo "!!! voodoo-cleanroom/tools/vcrsamp/README.md names another vcrsamp.exe"; exit 1; }
for t in ut ug dx; do
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cells-file $S/cells_$t.json --outdir $S/round_$t --dry-run > /dev/null 2>&1 \
    || { echo "!!! cells_$t.json does not load"; exit 1; }
done
echo "start $(date +%H:%M:%S)"
GL=""
for st in "d2c099dc aa5b20e2" "877684c2 c8a1f86d"; do
  set -- $st
  if python3 $TG/box_state.py --glide $1 --icd $2 > $S/box_state_before.txt 2>&1; then GL=$1; ICD=$2; break; fi
done
[ -n "$GL" ] || { cat $S/box_state_before.txt; echo "!!! .124 is in neither reviewed state (094g+0.1.100, 094i+0.1.104) - not run"; exit 1; }
echo ".124 as found: system32 glide3x $GL, ICD $ICD"
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 120 "UE1 vcrsamp profiles (perf_1221/ue1prof/run_ue1prof.sh)" || exit 1
trap '$H cleanup >> $S/cleanup.txt 2>&1 || echo "!!! cleanup rc=$? (see $S/cleanup.txt)"; python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
python3 scripts/fleet/safe-reboot.py 192.168.1.124 > $S/reboot.txt 2>&1 \
  || { tail -8 $S/reboot.txt; echo "!!! safe-reboot refused or the box did not come back - not run"; exit 1; }
echo "rebooted $(date +%H:%M:%S); settling 150 s (the round's own settle after a reboot)"
sleep 150
$H upload || { echo "!!! vcrsamp.exe did not reach C:\\vcr intact - not run"; exit 1; }
for t in ut ug dx; do
  $H launch $t > $S/launch_$t.txt 2>&1 || { cat $S/launch_$t.txt; echo "!!! $t: vcrsamp did not start - round not run"; continue; }
  tail -1 $S/launch_$t.txt
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cell-timeout 1500 --cells-file $S/cells_$t.json --outdir $S/round_$t \
    > $S/round_$t.log 2>&1 || echo "!!! $t round rc=$?"
  grep -hE "\] +\[|STOP|REFUSED|PREFLIGHT|Traceback|wrong-|FORCE" $S/round_$t.log
  $H collect $t > $S/collect_$t.txt 2>&1 || echo "!!! $t collect rc=$?"
  cat $S/collect_$t.txt
done
$H cleanup > $S/cleanup.txt 2>&1; cat $S/cleanup.txt
python3 $LG > $S/local_glides_after.txt 2>&1; rl=$?; cat $S/local_glides_after.txt
python3 $TG/box_state.py --glide $GL --icd $ICD > $S/box_state_after.txt 2>&1; rb=$?; cat $S/box_state_after.txt
[ $rl = 0 ] && [ $rb = 0 ] && echo ".124 is as found (glide3x $GL, ICD $ICD, no game-local Glide)" \
  || echo "!!! .124 is NOT as found after the run (local_glides rc=$rl, box_state rc=$rb) - put it back by hand"
echo "ue1prof done $(date +%H:%M:%S)"
