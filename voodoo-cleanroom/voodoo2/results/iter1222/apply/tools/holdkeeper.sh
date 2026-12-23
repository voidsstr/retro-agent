#!/bin/bash
# re-takes the deploy hold on .243 every 2 s (v2batch.py releases it at the end of each batch).
# usage: holdkeeper.sh <deployhold.py> <log>   - stop it by its own pid when the stage ends
H="$1"; LOG="$2"
while true; do
  python3 "$H" hold 192.168.1.243 30 "iter1222 Apply stage: v2iter 3 + 4-arm Q2 speed + shots, candidate glide2x cff8df2d (Voodoo 2 lane workflow)" >> "$LOG" 2>&1
  sleep 2
done
