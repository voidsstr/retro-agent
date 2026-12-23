#!/bin/bash
# re-takes the deploy hold on .243 every 2 s (v2batch.py releases it at the end of each batch).
# usage: holdkeeper.sh <deployhold.py> <log>   - stop it by its own pid when the stage ends
H="$1"; LOG="$2"
while true; do
  python3 "$H" hold 192.168.1.243 30 "iter1222 Measure stage: Q2 speed A/B + Q2/HL shot runs, candidate glide2x 593e9493 (Voodoo 2 lane workflow)" >> "$LOG" 2>&1
  sleep 2
done
