#!/bin/bash
# lever D's Wine probes, batch 4 (scratch): the final defer DLL 6ed90f9e (fork 413c1b2, the kcyc_vtx fix)
# re-verified - V1 strict unset, V2 FLAT 940, V3 FLAT 940 + FX_PROFILE - and the two byte-slope test knobs
# on the strict recorder with DEFER unset: K1 WDEPTH, K2 WHITE, K3 both. Four at a time.
S=/tmp/claude-1000/s/853737761776/scratchpad/icd0108
G=$S/wine/gen
DL=$S/dlls
FIN=$DL/opengl32_retail_v0.1.108-defer_6ed90f9e.dll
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
nv V1 41 $FIN 0.1.108-defer &
tn V1t $FIN &
nv V2 42 $FIN 0.1.108-defer GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
tn V2t $FIN GLIDE3REC_FLAT=1 RETROGL_DEFER=940 &
wait
nv V3 43 $FIN 0.1.108-defer GLIDE3REC_FLAT=1 RETROGL_DEFER=940 FX_PROFILE=1 &
tn V3t $FIN GLIDE3REC_FLAT=1 RETROGL_DEFER=940 FX_PROFILE=1 &
nv K1 44 $FIN 0.1.108-defer RETROGL_TEST_WDEPTH=1 &
tn K1t $FIN RETROGL_TEST_WDEPTH=1 &
wait
nv K2 45 $FIN 0.1.108-defer RETROGL_TEST_WHITE=1 &
tn K2t $FIN RETROGL_TEST_WHITE=1 &
nv K3 46 $FIN 0.1.108-defer RETROGL_TEST_WDEPTH=1 RETROGL_TEST_WHITE=1 &
tn K3t $FIN RETROGL_TEST_WDEPTH=1 RETROGL_TEST_WHITE=1 &
wait
echo "batch4 done $(date -u +%FT%TZ)" > $L/batch4.done
