#!/bin/bash
# lever D's Wine probes, batch 5 (review repair, scratch): the repaired release 171734cf (fork 736d51c, glFlush)
# - Y1 strict unset, Y2 FLAT 940, Y3 FLAT 940 + FX_PROFILE, each with its tnlreuse twin - against batch 4's
# V1-V3 on 6ed90f9e (logs/defer/wine/arms_md5_batch4.txt) and the integration's R1/R5 (logs/wine/arms_md5.txt).
S=/tmp/claude-1000/s/853737761776/scratchpad/icd0108
G=$S/wine/gen
DL=$S/dlls
FIN=$DL/opengl32_retail_v0.1.108-defer_171734cf.dll
S4=$DL/opengl32_retail_v0.1.107-nv10_26623b36.dll
R105=$DL/opengl32_retail_v0.1.105_a73eb2b5.dll
R106=$DL/opengl32_retail_v0.1.106_8b5f1da7.dll
L=$S/wine/log
nv() {  # nv <name> <run no> <dll> <tag> [VAR=value ...]
  n=$1; r=$2; d=$3; t=$4; shift 4
  date -u +%FT%TZ > $L/$n.start
  env -u RETROGL_DEFER -u GLIDE3REC_FLAT -u FX_PROFILE -u RETROGL_TEST_WDEPTH -u RETROGL_TEST_WHITE "$@" \
      ICD_TAG=$t NV10_ICD_TAG=$t NV10S5_RUN=$r \
      timeout 1800 bash $G/nv10s5_wine_knob.sh $d $S/wine/$n $S4 $R105 > $L/$n.log 2>&1
  echo "rc=$?" >> $L/$n.log
  date -u +%FT%TZ > $L/$n.end
}
tn() {  # tn <name> <dll> [VAR=value ...]
  n=$1; d=$2; shift 2
  date -u +%FT%TZ > $L/$n.start
  env -u RETROGL_DEFER -u GLIDE3REC_FLAT -u FX_PROFILE -u RETROGL_TEST_WDEPTH -u RETROGL_TEST_WHITE "$@" \
      timeout 900 bash $G/tnlreuse_wine_knob.sh $d $S/wine/$n $R106 > $L/$n.log 2>&1
  echo "rc=$?" >> $L/$n.log
  date -u +%FT%TZ > $L/$n.end
}
nv Y1 51 $FIN 0.1.108-defer &
tn Y1t $FIN &
nv Y2 52 $FIN 0.1.108-defer GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
tn Y2t $FIN GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
wait
nv Y3 53 $FIN 0.1.108-defer GLIDE3REC_FLAT=1 RETROGL_DEFER=940 FX_PROFILE=1 &
tn Y3t $FIN GLIDE3REC_FLAT=1 RETROGL_DEFER=940 FX_PROFILE=1 &
wait
echo "batch5 done $(date -u +%FT%TZ)" > $L/batch5.done
