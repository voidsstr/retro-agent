#!/bin/bash
# RtCW 1024x768x32 (wolfbench), 4 chips, no AA, vsync off: does the samemode Glide's
# 16 bpp PDEV (vs the old 8 bpp one) cost frames? A/B/A on one boot.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/rtcw_samemode_ab
run() { python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles rtcw:retrogl \
  --resolutions 1024x768 --depths 32 --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 "$@"; }
run --outdir $E/A1_samemode16 > $E/A1.log 2>&1
run --env FX_GLIDE_SAMEMODE_BPP=8 --outdir $E/B_old8 > $E/B.log 2>&1
run --outdir $E/A2_samemode16 > $E/A2.log 2>&1
grep -h -- "-> " $E/A1.log $E/B.log $E/A2.log
