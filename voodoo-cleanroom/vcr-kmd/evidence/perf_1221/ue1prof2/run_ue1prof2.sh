#!/bin/bash
# ue1prof again with 094i (clean-room lane, 2026-12-22). ue1prof (2026-12-22 02:28) profiled UT 436, Unreal
# Gold and Deus Ex on system32's 094g and found kernel32!TlsGetValue, called from our Glide, at 2.2-2.8 % in
# every title. 094i's TLSFAST reads the context slot from the TEB instead, but 094i's gate read UT 65.4
# both ways. This run answers whether TlsGetValue is gone from the frame on 094i and what replaced it.
# The same three titles, the same cells and windows, through the "+ours" lanes: v56k_bench stages
# V56K_CLEANROOM_GLIDE (094i 877684c2) in each title's System\ folder, where g2on3's glide3x.dll import
# resolves first, and removes it after the rows. system32 is not touched. modules_<t>.txt must name a
# glide3x.dll in the title's System folder with 094i's md5, or the title's profile is not 094i's.
# Everything else as run_ue1prof.sh (reviewed 12-21): one clean cfg 5 boot, per title a warm-up, the
# profiled run and an unprofiled run, vcrsamp's files removed at the end, the box left as found.
set -u
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1prof2
GC=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
VS=voodoo-cleanroom/tools/vcrsamp/vcrsamp.exe
VS_MD5=ab31fa865cf313b6828cef4de112988a
H="python3 $S/ue1prof.py"
[ "$(md5sum < "$GC" | cut -c1-8)" = 877684c2 ] || { echo "!!! $GC is not 877684c2"; exit 1; }
export V56K_CLEANROOM_GLIDE=$GC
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
python3 scripts/fleet/deployhold.py hold 192.168.1.124 120 "UE1 vcrsamp profiles on 094i (perf_1221/ue1prof2/run_ue1prof2.sh)" || exit 1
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
  if grep -i "877684c2" $S/modules_$t.txt | grep -qiF 'System\glide3x.dll'; then
    echo "$t: glide3x.dll in System\\ is 094i 877684c2 - this profile is 094i's"
  else
    echo "!!! $t: modules_$t.txt names no 094i glide3x.dll in System\\ - this profile is NOT 094i's"
    grep -i "glide3x" $S/modules_$t.txt
  fi
done
$H cleanup > $S/cleanup.txt 2>&1; cat $S/cleanup.txt
python3 $LG > $S/local_glides_after.txt 2>&1; rl=$?; cat $S/local_glides_after.txt
python3 $TG/box_state.py --glide $GL --icd $ICD > $S/box_state_after.txt 2>&1; rb=$?; cat $S/box_state_after.txt
[ $rl = 0 ] && [ $rb = 0 ] && echo ".124 is as found (glide3x $GL, ICD $ICD, no game-local Glide)" \
  || echo "!!! .124 is NOT as found after the run (local_glides rc=$rl, box_state rc=$rb) - put it back by hand"
echo "ue1prof2 done $(date +%H:%M:%S)"
