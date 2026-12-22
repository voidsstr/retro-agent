#!/bin/bash
# the ICD tests, three ways: in-tree (the shared clone 088f007), a scratch root reading the
# same clone (control), a scratch root reading the candidate worktree (cff1231 since the review;
# bfda3c6 before it)
S=$SCRATCH
WT=/home/voidsstr/development/retro-agent/.claude/worktrees/q2once
mkdir -p $S/runs
for spec in "intree:$WT" "ctl:$S/root_ctl" "cand:$S/root_cand"; do
  label=${spec%%:*}; root=${spec#*:}
  out=$S/runs/$label; rm -rf $out; mkdir -p $out/nat
  {
    echo "### $label: root $root"
    echo "### clone: $(readlink -f $root/voodoo-cleanroom/build/retro3dfx-gl) at $(git -C $root/voodoo-cleanroom/build/retro3dfx-gl log -1 --format='%h %s')"
    echo "### native: gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs <test> -lm"
    nb=0; nbf=0; nt=0; ntp=0; nw=0
    for src in $root/tests/native/test_icd_*.c; do
      name=$(basename $src .c); nb=$((nb+1))
      ( cd $root && gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs tests/native/$name.c -lm -o $out/nat/$name ) 2> $out/nat/$name.cc.log
      if [ $? -ne 0 ]; then echo "  [BUILD FAIL] $name"; cat $out/nat/$name.cc.log; nbf=$((nbf+1)); continue; fi
      w=$(grep -c "warning:" $out/nat/$name.cc.log); nw=$((nw+w))
      $out/nat/$name > $out/nat/$name.run.log 2>&1; rc=$?
      sum=$(grep -E "^-- .*: [0-9]+/[0-9]+ tests passed --" $out/nat/$name.run.log | tail -1)
      p=$(echo "$sum" | sed -E 's/.*: ([0-9]+)\/([0-9]+) tests passed.*/\1/'); t=$(echo "$sum" | sed -E 's/.*: ([0-9]+)\/([0-9]+) tests passed.*/\2/')
      nt=$((nt+t)); ntp=$((ntp+p))
      [ $rc -ne 0 ] && nbf=$((nbf+1))
      printf "  %-40s rc=%d warnings=%d %s\n" $name $rc $w "$sum"
    done
    echo "### native $label: $nb binaries, $nbf failed or did not build, tests $ntp/$nt passed, $nw compiler warnings"
    echo "### python: python3 -m pytest tests/python/test_icd*.py -p no:cacheprovider -q -rfEs"
    ( cd $root && PYTHONDONTWRITEBYTECODE=1 timeout 5400 python3 -m pytest tests/python/test_icd*.py -p no:cacheprovider -q -rfEs --junitxml=$out/py.xml ) > $out/py.log 2>&1
    echo "### python $label rc=$?: $(tail -1 $out/py.log)"
  } > $out/summary.log 2>&1
  cat $out/summary.log | grep "^###"
done
echo ALLDONE
