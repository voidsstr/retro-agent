#!/bin/bash
# lever D's live run (scratch): DOOM 3 1.3.1 demo1 under Wine in Docker on the 0.1.108-defer DLL ca101663
# (fork e80328b; the head 33b83ec builds the same code and data), RETROGL_NV10=ratio and RETROGL_DEFER=940 -
# the integration's run 1 configuration (logs/d3/d3batch.sh) with lever D on; run 12 adds FX_PROFILE=1 (D's
# and B0's counters). The harness copy is S5's tools/nv10s5_d3wine.sh with its container renamed
# icd0108d-d3-<n> and -e RETROGL_DEFER -e FX_PROFILE added (logs/defer/wine/gen_d3.txt). Each run: S5's checker,
# S4's checker, the key scan of its trace and logs (counts only), then the trace deleted.
S=/tmp/claude-1000/s/853737761776/scratchpad/icd0108
T=/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom/tools
K=/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10s2/logs/s0e/keyscan_s0e.py
G=$S/wine/gen
M=$S/dlls/opengl32_retail_v0.1.108-defer_ca101663.dll
date -u +%FT%TZ > $S/d3chk/copy.start
( time bash $G/nv10s5_d3wine_defer.sh copy $S/d3w ) > $S/d3chk/copy.log 2>&1
echo "copy rc=$?" >> $S/d3chk/copy.log
cp $S/d3w/tree_md5.txt $S/d3chk/tree_md5.txt 2>/dev/null
run() {
  n=$1; shift
  date -u +%FT%TZ > $S/d3chk/run$n.start
  env -u RETROGL_DEFER -u FX_PROFILE -u GLIDE3REC_FLAT "$@" NV10S0E_ARM=icd NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' \
    bash $G/nv10s5_d3wine_defer.sh ratio $M $S/d3w/d3 $S/d3w $n 2300 1000 > $S/d3log/run$n.log 2>&1
  echo "harness rc=$?" >> $S/d3log/run$n.log
  date -u +%FT%TZ > $S/d3chk/run$n.end
  R=$S/d3w/run$n
  ( time python3 -I $T/nv10s5_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_check.json ) > $S/d3chk/run${n}_check.txt 2> $S/d3chk/run${n}_check.time
  echo "rc=$?" >> $S/d3chk/run${n}_check.txt
  python3 -I $T/nv10_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_s4checker.json > $S/d3chk/run${n}_s4checker.txt
  echo "rc=$?" >> $S/d3chk/run${n}_s4checker.txt
  python3 -I $K --key $S/d3w/d3/base/doomkey $R/nv10.trace $R/retrogl.log $R/qconsole.log $R/run.txt $R/wine.out > $S/d3chk/keyscan_run$n.txt 2>&1
  echo "run $n: $*, mode ratio, dll $(md5sum < $M | cut -c1-32), trace $(stat -c %s $R/nv10.trace) bytes md5 $(md5sum < $R/nv10.trace | cut -c1-32) (checked, key-scanned, then deleted)" >> $S/d3chk/traces.txt
  rm -f $R/nv10.trace
  echo "run $n's trace deleted at $(date -u +%FT%TZ)" >> $S/d3chk/traces.txt
}
run 11 RETROGL_DEFER=940
run 12 RETROGL_DEFER=940 FX_PROFILE=1
echo "d3defer done $(date -u +%FT%TZ)" > $S/d3chk/d3defer.done
