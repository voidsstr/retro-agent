#!/bin/bash
# arm.sh <tag> <ingame_seconds> - one SS2 A/B arm on .124: launch through the staged
# launcher, New Game, Start, N seconds of the opening tram ride, a burst of 6 frames,
# ESC, Quit to Main Menu, Quit; then the flight-recorder ring. Coordinates are the
# 640x480 menus' (ss2_1204/tools/timedrun.sh). NO vcrctl while the title runs.
set -e
T=$1; N=$2
cd "$(dirname "$0")"
timeout 60 python3 -u ss2.py state
timeout 90 python3 -u ss2.py launch
python3 -c "import time; time.sleep(40)"
timeout 60 python3 -u ss2.py click 489 51 ${T}_02_newgame 5
timeout 60 python3 -u ss2.py click 375 297 ${T}_03_start 3
python3 -c "import time; time.sleep($N)"
for i in 1 2 3 4 5 6; do timeout 60 python3 -u ss2.py shot ${T}_run_$i; done
timeout 60 python3 -u ss2.py key ESCAPE ${T}_50_esc 3
timeout 60 python3 -u ss2.py click 489 427 ${T}_51_tomain 4
timeout 60 python3 -u ss2.py click 489 431 ${T}_52_quit 8
timeout 60 python3 -u ss2.py state
python3 -c "import time; time.sleep(5)"
timeout 180 python3 -u ss2.py ring 0 ring_${T}
python3 fpsring.py ../ring_${T}.tsv
