#!/bin/bash
# Queued behind ../icd097/run_097.sh: when it prints "run_097 done", capture the uvid cube set on
# ICD 0.1.97 (the faceid/black/white sets ran at 08:02-08:17), for the per-pixel (s, t) check at
# frame 1700 x 448-458 (out/st_perpixel_1700.txt).
cd "$(dirname "$0")"
until grep -q "run_097 done" ../icd097/run_097.out 2>/dev/null; do sleep 30; done
SETS=uvid bash run_cubesets_v5_097.sh > logs/cubesets_v5_097_uvid.log 2>&1
echo "uvid done $(date +%H:%M:%S)" >> logs/cubesets_v5_097_uvid.log
