#!/bin/bash
# S5's live comparison runs (scratch): run, check with S5's and S4's checkers, record the trace's
# md5 and size, delete the trace. One run at a time, in the one tree.
S=/tmp/claude-1000/s/853737761776/scratchpad/nv10s5
T=/home/voidsstr/development/retro-agent/.claude/worktrees/nv10s5/voodoo-cleanroom/tools
D5=$S/dlls/opengl32_retail_v0.1.107-nv10s5_828d3c0a.dll
D4=$S/dlls/opengl32_retail_v0.1.107-nv10_26623b36.dll
one() {   # one <run no> <mode> <dll>
  n=$1; m=$2; d=$3
  NV10S0E_ARM=icd NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' \
    bash $T/nv10s5_d3wine.sh $m $d $S/d3w/d3 $S/d3w $n 2300 1000 > $S/d3run$n.log 2>&1
  echo "harness rc=$?" >> $S/d3run$n.log
  R=$S/d3w/run$n
  python3 -I $T/nv10s5_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_check.json > $S/d3chk/run${n}_check.txt
  echo "rc=$?" >> $S/d3chk/run${n}_check.txt
  python3 -I $T/nv10_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_s4checker.json > $S/d3chk/run${n}_s4checker.txt
  echo "rc=$?" >> $S/d3chk/run${n}_s4checker.txt
  echo "run $n: mode $m, dll $(md5sum < $d | cut -c1-32), trace $(stat -c %s $R/nv10.trace) bytes md5 $(md5sum < $R/nv10.trace | cut -c1-32) (deleted after the checks)" >> $S/d3chk/traces.txt
  rm -f $R/nv10.trace
}
one 2 flat $D5
one 3 flat $D4
one 4 ratio $D4
one 5 ratio $D5
echo "batch done" >> $S/d3chk/traces.txt
