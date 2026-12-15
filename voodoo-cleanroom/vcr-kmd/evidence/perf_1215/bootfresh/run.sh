#!/bin/bash
# Boot-fresh effect (clock_oc_1001: 123.2 first run after a boot vs 104.2 later).
# safe-reboot .124, settle, then Quake III 1024x768x32 cfg 5 vsync-off x4, a register
# snapshot before the first run and after every run.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/bootfresh
python3 scripts/fleet/safe-reboot.py 192.168.1.124 > $E/reboot.log 2>&1 || { echo "REBOOT REFUSED"; cat $E/reboot.log; exit 1; }
echo "rebooted $(date +%T)"
sleep 200                                   # agent startup threads, GAMERES, the plan's settle
python3 $E/snap.py $E/snap_0_fresh.json && echo "snap 0 $(date +%T)"
for i in 1 2 3 4; do
  python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles quake3:retrogl --resolutions 1024x768 \
    --depths 32 --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume --outdir $E/run$i > $E/run$i.log 2>&1
  grep -h -- "-> " $E/run$i.log
  python3 $E/snap.py $E/snap_${i}.json && echo "snap $i $(date +%T)"
done
