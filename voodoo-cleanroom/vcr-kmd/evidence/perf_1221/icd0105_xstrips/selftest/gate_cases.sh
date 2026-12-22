#!/bin/bash
# run_gate.sh's control flow, offline (part of run_selftest.sh): each case runs the REAL run_gate.sh in
# a fresh mock repo (mkmock.sh) whose tools are stubs answering from a good folder (mkgood.py), and
# checks its exit status, its output and the order of its tool calls. Nothing touches a box.
#   gate_cases.sh            FXAPI=<path> uses that fxapi.c instead of git; KEEP=1 keeps the temp dir
S=$(dirname "$(readlink -f "$0")")
W=$(git -C "$S" rev-parse --show-toplevel) || exit 2
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105_xstrips
H=$(mktemp -d "${TMPDIR:-/tmp}/xs-gate-cases-XXXXXX") || exit 2
[ "${KEEP:-}" = 1 ] && echo "(the mock runs are in $H)" || trap 'rm -rf "$H"' EXIT
if [ -n "${FXAPI:-}" ]; then cp "$FXAPI" $H/fxapi.c
else
  for c in "$W/voodoo-cleanroom/build/retro3dfx-gl" /home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl; do
    git -C "$c" show 24232e6:src/mesa/drivers/glide/fxapi.c > $H/fxapi.c 2>/dev/null && break
  done
fi
[ -s $H/fxapi.c ] || { echo "!!! no fork clone holds 24232e6: the gate cases did NOT run"; exit 2; }
G=$H/good
python3 $S/mkgood.py $G $H/fxapi.c $S/.. > /dev/null || exit 2
fail=0 ncases=0
case_() {   # case_ <name> <want exit> <grep in the gate's output> <grep in the calls log> [env...]
  local name=$1 want=$2 pat=$3 cpat=$4; shift 4
  ncases=$((ncases + 1))
  bash $S/mkmock.sh $H/repo > /dev/null
  [ -n "${PRE:-}" ] && (cd $H/repo && eval "$PRE")
  : > $H/calls_$name.log
  env MOCK_CALLS=$H/calls_$name.log MOCK_GOOD=$G "$@" bash $H/repo/$E/run_gate.sh > $H/run_$name.log 2>&1
  local rc=$?
  local ok=1
  [ $rc = $want ] || ok=0
  grep -q -- "$pat" $H/run_$name.log || ok=0
  [ -z "$cpat" ] || grep -q -- "$cpat" $H/calls_$name.log || ok=0
  if [ $ok = 1 ]; then echo "ok   $name: exit $rc"; else echo "FAIL $name: exit $rc (want $want, '$pat', '$cpat')"; fail=1; fi
}
case_ ok 0 "every required result is there" "graceful_kill game.exe wait_s=60"
n=$(grep -c "^trishot " $H/calls_ok.log); w=$(grep -c "wait_s=60" $H/calls_ok.log); w10=$(grep -c "wait_s=10" $H/calls_ok.log)
c=$(grep -c "^icdlog clear" $H/calls_ok.log); f=$(grep -c "^icdlog fetch .*icdlog_shot_" $H/calls_ok.log)
echo "     ok: $n trishot runs, $w closes waiting 60 s, $w10 waiting 10 s, $c log clears, $f shot log fetches"
[ "$n $w $w10 $c $f" = "10 10 0 14 10" ] || { echo "FAIL the counts"; fail=1; }
# every shot: clear, trishot, fetch of its own log, in that order
python3 - "$H/calls_ok.log" <<'PY' || fail=1
import re, sys
L = open(sys.argv[1]).read().splitlines()
labels = [l.split()[1] for l in L if l.startswith("trishot ")]
for lab in labels:
    i = next(k for k, l in enumerate(L) if l.startswith(f"trishot {lab} "))
    assert L[i - 1] == "icdlog clear", (lab, L[i - 1])
    assert L[i + 1].startswith("graceful_kill"), (lab, L[i + 1])
    assert L[i + 2].endswith(f"icdlog_shot_{lab}.log"), (lab, L[i + 2])
print("     ok: every shot is clear -> trishot -> its own fetch")
PY
case_ fetch_fail 1 "icdlog_shot_q3x16.log is missing" "" MOCK_FETCH_FAIL=icdlog_shot_q3x16.log
PRE="cp $G/icdlog_shot_q3x16.log $E/icdlog_shot_q3x16.log" case_ stale_log 1 "icdlog_shot_q3x16.log is missing" "" MOCK_FETCH_FAIL=icdlog_shot_q3x16.log
PRE="mkdir -p $E/shots/rtx16 && cp $G/shots/rtx16/run.json $E/shots/rtx16/" case_ stale_shot 1 "shots/rtx16/run.json unreadable" "" MOCK_TRISHOT_NOWRITE=rtx16
case_ main_round_fails 1 "the rest of the gate is skipped" "" MOCK_RC_round_xs_main=1
grep -q "^trishot" $H/calls_main_round_fails.log && { echo "FAIL shots ran after a failed round"; fail=1; }
case_ xo_differs 1 "FAIL: 3 pixel(s) differ" "" MOCK_XO_PX=3
case_ tse_log_fail 1 "icdlog_tse.log is missing" "" MOCK_FETCH_FAIL=icdlog_tse.log
PRE="echo x >> $E/opengl32_retail_v0.1.105-xstrips3_d8de66ed.dll" case_ wrong_dll 1 "is not d8de66ed" ""
grep -q "^deployhold" $H/calls_wrong_dll.log && { echo "FAIL the gate went on with a wrong DLL"; fail=1; }
# a wedged DOOM 3 round: TSE is skipped, the box is still put back and checked, the hold released
case_ d3_round_fails 1 "round xs_d3 did not finish - the rest of the gate is skipped" "" MOCK_RC_round_xs_d3=1
grep -q "cells_xs_tse.json" $H/calls_d3_round_fails.log && { echo "FAIL TSE ran after a failed round"; fail=1; }
tail -3 $H/calls_d3_round_fails.log | tr '\n' '|' | grep -q "restore_icd.py .*--local|box_state.py |deployhold release" \
  || { echo "FAIL d3_round_fails: not restored, checked and released last"; fail=1; }
case_ restore_fails 1 "!!! restore rc=1" "" MOCK_RESTORE_FAIL=--local
case_ tse_install_fails 1 "could not be installed as the system ICD" "" MOCK_RESTORE_FAIL="--want d8de66ed"
grep -q "cells_xs_tse.json" $H/calls_tse_install_fails.log && { echo "FAIL TSE ran without the candidate"; fail=1; }
case_ box_not_as_found 1 "is not as the gate expects - not run" "" MOCK_BOXSTATE_FAIL=1
grep -q "^deployhold" $H/calls_box_not_as_found.log && { echo "FAIL the gate took the hold on a box not as found"; fail=1; }
case_ box_not_put_back 1 "is NOT as the gate found it" "deployhold release" MOCK_BOXSTATE_FAIL=2
# a DOOM 3 log that shows the exact rule (its own good folder)
cp -r $G $H/good_d3exact && sed -i 's/(fxstrip.h) off/(fxstrip.h) exact/' $H/good_d3exact/icdlog_d3.log
case_ d3_exact 1 "!!! xssum: a required result is missing or wrong" "" MOCK_GOOD=$H/good_d3exact
grep -q "ran exact, not off" $H/run_d3_exact.log || { echo "FAIL d3_exact: xssum did not say why"; fail=1; }
echo "== $ncases case(s), $([ $fail = 0 ] && echo "all as expected" || echo "SOME NOT AS EXPECTED")"
exit $fail
