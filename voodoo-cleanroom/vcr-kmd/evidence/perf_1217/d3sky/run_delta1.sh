#!/bin/bash
# DOOM 3 at delta1 again on ICD 0.1.95 with the defaults (RETROGL_CUBEMAP=skip, RETROGL_VBO=doom3),
# unattended, queued after the Quincunx batch, in a clean no-AA boot of its own.
# In the 0.1.95 skip arm (skip95) DOOM 3 ended by itself right after delta1 loaded - within the 300
# frames before the cfg's next command - with no Dr. Watson entry, none of the lines a quit prints in
# qconsole.log, and its GL context deleted and the process exiting normally; the agent's watchdog
# (which never kills DOOM3.exe) and the screensaver are ruled out. The face arm (face95) loaded
# delta1, drew it and quit cleanly. Two questions, each with memwatch.py logging commit and DOOM 3's
# memory every 5 s (.124: 255 MB of RAM, a 619 MB commit limit; DOOM 3 alone 255 MB private on hell1):
#   1. skip95d1: delta1 alone, in a fresh DOOM 3 - does delta1 itself end DOOM 3 in skip mode?
#   2. skip95r:  all five viewpoints again - does the five-map sequence?
# then .124's System and Application event logs (evlog.py), which reach back to skip95's exit.
# d1check.py pre refuses unless the batch left AA disarmed (Diag\SliAA 0, SliAALive 0, Glide's
# SSTH3_SLI_AA_CONFIGURATION 5 in both keys), system32 Glide d2c099dc (what skip95 ran on) and a
# known system ICD; it runs again after scripts/fleet/safe-reboot.py and a 240 s settle.
set -u
cd "$(dirname "$0")" || exit 1
ROOT=$(git rev-parse --show-toplevel)
DLL=$ROOT/voodoo-cleanroom/vcr-kmd/evidence/perf_1217/icd095/opengl32_retail_v0.1.95.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = 67f20412c8ed3349478358ddf233d6e5 ] || { echo "!!! $DLL is not 67f20412"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 d1check.py pre || { echo "!!! box not in the state skip95 ran in - not rebooting, not running"; exit 1; }
python3 "$ROOT/scripts/fleet/safe-reboot.py" 192.168.1.124 || { echo "!!! safe-reboot refused or failed"; exit 1; }
echo "rebooted $(date +%H:%M:%S)"
sleep 240
python3 d1check.py pre || { echo "!!! the new boot is not in the state skip95 ran in"; exit 1; }

C="--icd $DLL --res 1024x768 --settle 300 --hold 90 --cvar image_useNormalCompression=1 --cvar r_skipParticles=1"
for arm in "skip95d1 spots_delta1.json 1200" "skip95r spots.json 1800"; do
  set -- $arm
  echo "=== $1 start $(date +%H:%M:%S)"
  timeout 2400 python3 memwatch.py --out "mem_$1" > "mem_$1.out" 2>&1 &
  MW=$!
  # shellcheck disable=SC2086
  python3 d3shots_spots.py --tag "$1" $C --spots "$2" --timeout "$3" --env RETROGL_CUBEMAP=skip \
    || echo "!!! $1 rc=$?"
  # memwatch stops one segment (about 50 s) after DOOM 3 is gone; give it two
  for _ in $(seq 24); do kill -0 "$MW" 2>/dev/null || break; sleep 5; done
  kill "$MW" 2>/dev/null && echo "memwatch for $1 stopped by the script"
  wait "$MW" 2>/dev/null
  echo "memory: $(cat "mem_$1.txt" 2>/dev/null || echo 'no summary - see mem_'"$1"'.out')"
  echo "=== $1 end $(date +%H:%M:%S)"
done

timeout 1500 python3 evlog.py --out evlog_delta1 || echo "!!! evlog rc=$?"
python3 d1check.py post || echo "!!! post check failed"
echo "done $(date +%H:%M:%S)"
