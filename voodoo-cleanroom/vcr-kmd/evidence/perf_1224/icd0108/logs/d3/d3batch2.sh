#!/bin/bash
# the integration's second live run (scratch): DOOM 3 1.3.1 demo1 under Wine on the merged DLL 2a627af5, in S4's
# flat mode (S5's run 8 is the same run on f4cc1a6b); S5's checker and S4's checker; the trace's md5 and size
# recorded and the trace deleted after the checks.
S=/tmp/claude-1000/s/853737761776/scratchpad/icd0108
T=/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom/tools
G=/tmp/claude-1000/s/853737761776/scratchpad/icd0108/wine/gen
M=/tmp/claude-1000/s/853737761776/scratchpad/icd0108/dlls/opengl32_retail_v0.1.108-int_2a627af5.dll
n=2
NV10S0E_ARM=icd NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' \
  bash $G/nv10s5_d3wine_icd0108.sh flat $M $S/d3w/d3 $S/d3w $n 2300 1000 > $S/d3log/run$n.log 2>&1
echo "harness rc=$?" >> $S/d3log/run$n.log
R=$S/d3w/run$n
( time python3 -I $T/nv10s5_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_check.json ) > $S/d3chk/run${n}_check.txt 2> $S/d3chk/run${n}_check.time
echo "rc=$?" >> $S/d3chk/run${n}_check.txt
python3 -I $T/nv10_trace_check.py $R/nv10.trace --totals $R/retrogl.log --json $S/d3chk/run${n}_s4checker.json > $S/d3chk/run${n}_s4checker.txt
echo "rc=$?" >> $S/d3chk/run${n}_s4checker.txt
python3 -I /home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10s2/logs/s0e/keyscan_s0e.py --key $S/d3w/d3/base/doomkey $R/nv10.trace $R/retrogl.log $R/qconsole.log $R/run.txt $R/wine.out > $S/d3chk/keyscan_trace2.txt 2>&1
echo "run $n: mode flat, dll $(md5sum < $M | cut -c1-32), trace $(stat -c %s $R/nv10.trace) bytes md5 $(md5sum < $R/nv10.trace | cut -c1-32) (key-scanned, then deleted after the checks)" >> $S/d3chk/traces.txt
rm -f $R/nv10.trace
echo "batch2 done" >> $S/d3chk/traces.txt
