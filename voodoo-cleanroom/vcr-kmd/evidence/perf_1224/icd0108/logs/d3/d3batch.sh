#!/bin/bash
# the integration's live run (scratch): DOOM 3 1.3.1 demo1 under Wine on the merged DLL 2a627af5 (fork 15a6742,
# ICD 0.1.108-int), RETROGL_NV10=ratio - S5's run 7 configuration, S5's harness copy (tools/nv10s5_d3wine.sh)
# with its container renamed icd0108-d3-<n>; then S5's checker and S4's checker on the trace. One run.
S=/tmp/claude-1000/s/853737761776/scratchpad/icd0108
T=/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom/tools
G=/tmp/claude-1000/s/853737761776/scratchpad/icd0108/wine/gen
M=/tmp/claude-1000/s/853737761776/scratchpad/icd0108/dlls/opengl32_retail_v0.1.108-int_2a627af5.dll
n=1
NV10S0E_ARM=icd NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' \
  bash $G/nv10s5_d3wine_icd0108.sh ratio $M $S/d3w/d3 $S/d3w $n 2300 1000 > $S/d3log/run$n.log 2>&1
echo "harness rc=$?" >> $S/d3log/run$n.log
R=$S/d3w/run$n
( time python3 -I $T/nv10s5_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_check.json ) > $S/d3chk/run${n}_check.txt 2> $S/d3chk/run${n}_check.time
echo "rc=$?" >> $S/d3chk/run${n}_check.txt
python3 -I $T/nv10_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_s4checker.json > $S/d3chk/run${n}_s4checker.txt
echo "rc=$?" >> $S/d3chk/run${n}_s4checker.txt
echo "run $n: mode ratio, dll $(md5sum < $M | cut -c1-32), trace $(stat -c %s $R/nv10.trace) bytes md5 $(md5sum < $R/nv10.trace | cut -c1-32) (kept for the key scan, then deleted)" >> $S/d3chk/traces.txt
echo "batch done" >> $S/d3chk/traces.txt
