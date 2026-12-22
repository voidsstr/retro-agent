#!/bin/bash
# re-takes the deploy hold on .243 every 20 s (v2batch releases it at the end of a batch)
H=/tmp/claude-1000/s/853737761776/scratchpad/m1222/v2clean/scripts/fleet/deployhold.py
while true; do
  python3 "$H" hold 192.168.1.243 30 "dither1222 Measure stage: Q2 speed A/B + Q2/HL shot runs (Voodoo 2 lane workflow)" >> holdkeeper.log 2>&1
  sleep 2
done
