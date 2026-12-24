#!/bin/bash
# the S5 review's live runs (scratch): DOOM 3 demo1 on the review's DLL f4cc1a6b (30e2152), run 7 in
# the ratio mode (THE RUN) and run 8 in the flat mode; each checked with S5's and S4's checkers, the
# trace's md5 and size recorded, the trace deleted (run 7's kept until the key scan and the checks
# are done, then deleted by hand). One run at a time, in the one tree.
S=/tmp/claude-1000/s/853737761776/scratchpad/nv10s5
T=/home/voidsstr/development/retro-agent/.claude/worktrees/nv10s5/voodoo-cleanroom/tools
D5=$S/dlls/opengl32_retail_v0.1.107-nv10s5_f4cc1a6b.dll
mkdir -p $S/d3chk
one() {   # one <run no> <mode> <dll> <keep trace: 1|0>
  n=$1; m=$2; d=$3
  NV10S0E_ARM=icd NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' \
    bash $T/nv10s5_d3wine.sh $m $d $S/d3w/d3 $S/d3w $n 2300 1000 > $S/d3run$n.log 2>&1
  echo "harness rc=$?" >> $S/d3run$n.log
  R=$S/d3w/run$n
  ( time python3 -I $T/nv10s5_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_check.json ) > $S/d3chk/run${n}_check.txt 2> $S/d3chk/run${n}_check.time
  echo "rc=$?" >> $S/d3chk/run${n}_check.txt
  python3 -I $T/nv10_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_s4checker.json > $S/d3chk/run${n}_s4checker.txt
  echo "rc=$?" >> $S/d3chk/run${n}_s4checker.txt
  echo "run $n: mode $m, dll $(md5sum < $d | cut -c1-32), trace $(stat -c %s $R/nv10.trace) bytes md5 $(md5sum < $R/nv10.trace | cut -c1-32)$([ $4 = 1 ] && echo ' (kept for the key scan, then deleted)' || echo ' (deleted after the checks)')" >> $S/d3chk/traces.txt
  [ $4 = 1 ] || rm -f $R/nv10.trace
}
one 7 ratio $D5 1
one 8 flat $D5 0
echo "batch3 done" >> $S/d3chk/traces.txt
