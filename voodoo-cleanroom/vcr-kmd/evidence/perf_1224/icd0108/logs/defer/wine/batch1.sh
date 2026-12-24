#!/bin/bash
# lever D's Wine probes (scratch): the strict runs (W1 defer DLL, switches unset; W2 the integration
# DLL on the changed recorder, switches unset) and the FLAT runs (W3 int, W4 defer at 940, W6 defer
# at 1), plus W7 (defer at 940, strict recorder). Four at a time; each run's harness log in log/.
S=/tmp/claude-1000/s/853737761776/scratchpad/icd0108
G=$S/wine/gen
DL=$S/dlls
DEF=$DL/opengl32_retail_v0.1.108-defer_ca101663.dll
INT=$DL/opengl32_retail_v0.1.108-int_2a627af5.dll
S4=$DL/opengl32_retail_v0.1.107-nv10_26623b36.dll
R105=$DL/opengl32_retail_v0.1.105_a73eb2b5.dll
R106=$DL/opengl32_retail_v0.1.106_8b5f1da7.dll
L=$S/wine/log
nv() {  # nv <name> <run no> <dll> <tag> [VAR=value ...]
  n=$1; r=$2; d=$3; t=$4; shift 4
  date -u +%FT%TZ > $L/$n.start
  env -u RETROGL_DEFER -u GLIDE3REC_FLAT -u FX_PROFILE "$@" ICD_TAG=$t NV10_ICD_TAG=$t NV10S5_RUN=$r \
      timeout 1800 bash $G/nv10s5_wine_defer.sh $d $S/wine/$n $S4 $R105 > $L/$n.log 2>&1
  echo "rc=$?" >> $L/$n.log
  date -u +%FT%TZ > $L/$n.end
}
tn() {  # tn <name> <dll> [VAR=value ...]
  n=$1; d=$2; shift 2
  date -u +%FT%TZ > $L/$n.start
  env -u RETROGL_DEFER -u GLIDE3REC_FLAT -u FX_PROFILE "$@" \
      timeout 900 bash $G/tnlreuse_wine_defer.sh $d $S/wine/$n $R106 > $L/$n.log 2>&1
  echo "rc=$?" >> $L/$n.log
  date -u +%FT%TZ > $L/$n.end
}
nv W1 21 $DEF 0.1.108-defer &
nv W2 22 $INT 0.1.108-int &
tn W1t $DEF &
tn W2t $INT &
wait
nv W3 23 $INT 0.1.108-int GLIDE3REC_FLAT=1 &
nv W4 24 $DEF 0.1.108-defer GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
tn W3t $INT GLIDE3REC_FLAT=1 &
tn W4t $DEF GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
wait
nv W6 26 $DEF 0.1.108-defer GLIDE3REC_FLAT=1 RETROGL_DEFER=1 &
nv W7 27 $DEF 0.1.108-defer RETROGL_DEFER=940 &
tn W6t $DEF GLIDE3REC_FLAT=1 RETROGL_DEFER=1 &
tn W7t $DEF RETROGL_DEFER=940 &
wait
echo "batch1 done $(date -u +%FT%TZ)" > $L/batch1.done
