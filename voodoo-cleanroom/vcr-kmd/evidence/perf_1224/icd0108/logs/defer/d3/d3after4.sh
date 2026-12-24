#!/bin/bash
S=/tmp/claude-1000/s/853737761776/scratchpad/icd0108
until [ -e $S/wine/log/batch4.done ]; do sleep 10; done
bash $S/wine/d3defer2.sh > $S/d3chk/d3defer2.out 2>&1
