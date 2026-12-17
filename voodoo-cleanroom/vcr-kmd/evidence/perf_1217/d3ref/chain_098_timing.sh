#!/bin/bash
# Waits for run_uvid_fxt1e.sh (the picture run) to finish, then starts the 0.1.98 timing A/B.
cd "$(dirname "$0")"
while ! grep -q "^done " logs/uvid_fxt1e_098.log; do sleep 30; done
bash ../icd098/run_098.sh > ../icd098/run_098.out 2>&1
