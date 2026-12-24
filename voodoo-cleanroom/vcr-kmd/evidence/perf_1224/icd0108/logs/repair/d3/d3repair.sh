#!/bin/bash
# lever D's review repair, DOOM 3 (scratch): DOOM 3 1.3.1 demo1 under Wine in Docker on the REPAIRED release
# 171734cf (fork 736d51c: 413c1b2 + glFlush's hook), RETROGL_NV10=ratio and RETROGL_DEFER=940; run 16 adds
# FX_PROFILE=1 - runs 13 and 14's configurations on the new DLL. The harness copy is batch d3defer.sh's
# (logs/defer/d3/nv10s5_d3wine_defer.sh, verbatim). The scratch game copy is made fresh, and deleted after.
# Each run: S5's checker, S4's checker, the key scan of its trace and logs (counts only), then the trace
# deleted.
S=/tmp/claude-1000/s/853737761776/scratchpad/icd0108
T=/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom/tools
K=/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10s2/logs/s0e/keyscan_s0e.py
G=$S/wine/gen
M=$S/dlls/opengl32_retail_v0.1.108-defer_171734cf.dll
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
run 15 RETROGL_DEFER=940
run 16 RETROGL_DEFER=940 FX_PROFILE=1
echo "d3repair done $(date -u +%FT%TZ)" > $S/d3chk/d3repair.done
