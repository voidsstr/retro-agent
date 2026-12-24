#!/bin/bash
# lever D's debug build in the Wine probes (scratch), built from fork 33b83ec: X1/X2 the
# FXDF_CHECK build at DEFER=940 and DEFER=1 (FLAT recorder: its hashes must equal W3's); M1 the
# same build with grFlush's gate removed (the check must count the calls made while calls are held).
S=/tmp/claude-1000/s/853737761776/scratchpad/icd0108
G=$S/wine/gen
DL=$S/dlls
CHK=$(ls $DL/opengl32_retail_v0.1.108-defercheck_*.dll)
MUT=$(ls $DL/opengl32_retail_v0.1.108-defercheckm1_*.dll)
S4=$DL/opengl32_retail_v0.1.107-nv10_26623b36.dll
R105=$DL/opengl32_retail_v0.1.105_a73eb2b5.dll
R106=$DL/opengl32_retail_v0.1.106_8b5f1da7.dll
L=$S/wine/log
nv() {
  n=$1; r=$2; d=$3; t=$4; shift 4
  date -u +%FT%TZ > $L/$n.start
  env -u RETROGL_DEFER -u GLIDE3REC_FLAT -u FX_PROFILE "$@" ICD_TAG=$t NV10_ICD_TAG=$t NV10S5_RUN=$r \
      timeout 1800 bash $G/nv10s5_wine_defer.sh $d $S/wine/$n $S4 $R105 > $L/$n.log 2>&1
  echo "rc=$?" >> $L/$n.log
  date -u +%FT%TZ > $L/$n.end
}
tn() {
  n=$1; d=$2; shift 2
  date -u +%FT%TZ > $L/$n.start
  env -u RETROGL_DEFER -u GLIDE3REC_FLAT -u FX_PROFILE "$@" \
      timeout 900 bash $G/tnlreuse_wine_defer.sh $d $S/wine/$n $R106 > $L/$n.log 2>&1
  echo "rc=$?" >> $L/$n.log
  date -u +%FT%TZ > $L/$n.end
}
nv X1 34 $CHK 0.1.108-defercheck GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
nv X2 35 $CHK 0.1.108-defercheck GLIDE3REC_FLAT=1 RETROGL_DEFER=1 &
tn X1t $CHK GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
tn X2t $CHK GLIDE3REC_FLAT=1 RETROGL_DEFER=1 &
wait
nv M1 36 $MUT 0.1.108-defercheckm1 GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
tn M1t $MUT GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
wait
echo "batch3 done $(date -u +%FT%TZ)" > $L/batch3.done
