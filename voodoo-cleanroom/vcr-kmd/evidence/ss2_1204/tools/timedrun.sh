#!/bin/bash
# timedrun.sh <tag> <ingame_seconds> - launch SS2, new game, wait, ESC, quit (all via ss2.py)
set -e
T=$1; N=$2
cd "$(dirname "$0")"
timeout 60 python3 -u ss2.py fifo
timeout 90 python3 -u ss2.py launch
sleep 40
timeout 60 python3 -u ss2.py click 489 51 ${T}_02_newgame 5
timeout 60 python3 -u ss2.py click 375 297 ${T}_03_start 3
sleep $N
timeout 60 python3 -u ss2.py shot ${T}_04_end
timeout 60 python3 -u ss2.py key ESCAPE ${T}_50_esc 3
timeout 60 python3 -u ss2.py click 489 427 ${T}_51_tomain 4
timeout 60 python3 -u ss2.py click 489 431 ${T}_52_quit 8
timeout 60 python3 -u ss2.py state
