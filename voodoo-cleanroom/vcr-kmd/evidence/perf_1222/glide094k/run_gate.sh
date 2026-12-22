#!/bin/bash
# The h5 Glide 094k gate on .124 (clean-room lane, 2026-12-22). NOT RUN by its author: the coordinator
# reviews it and makes it READY. Candidate glide3x_h5_094k_c_1a9c053b.dll = 094i (877684c2's source,
# fork 2b5366c) + PARTIALROW-32BIT (H9), fork voidsstr/retro3dfx-glide branch retro3dfx-094k-h9
# 83a06f2, C triangle-setup build (not committed). H9: a 32-bit partial texture row of two texels
# (two at an even s, or one at an odd s aligned down) went to _grTexDownload_Default_32_1, which sends
# ONE dword, so the second texel never reached the card; 094k sends it with column 2, the two-dword
# routine the whole-level download already uses (tests/native/test_h5_partialrow_32bit.c,
# tests/python/test_h5_partialrow_32bit.py).
#   i = 094i C 877684c2 (perf_1221/glide094i), staged BESIDE each exe
#   k = 094k C 1a9c053b (this folder),           staged BESIDE each exe
# Both arms are staged (allours / +ours lanes), so the gate measures the same thing whether system32
# holds 094g d2c099dc (before deploy0104) or 094i 877684c2 (after it); system32 is never written. The
# ICD is the box's own - 0.1.100 aa5b20e2, or 0.1.104 c8a1f86d after deploy0104, as box_state.py finds
# it - and the lanes stage those same bytes. A round runs ONE Glide: v56k_bench takes it from its own
# V56K_CLEANROOM_GLIDE, v56k_aa_round starts every cell's v56k_bench with the round's environment
# (subprocess.run with no env=), and a cell's --env K=V reaches only the game's launch batch. So the
# arm changes only between rounds, and the timings are an A B B A BLOCK design (not interleaved cell
# by cell), three rounds in ONE boot:
#   round_a1  i  the clean cfg 5 boot (4 chips, no AA)   warm + 2 (Q2 x32, Q3 x16, RtCW x16), warm + 1 (TSE, DOOM 3)
#   round_b   k  --no-reboot                             warm + 4,                              warm + 2
#   round_a2  i  --no-reboot                             warm + 2,                              warm + 1
# ab_summary.py checks every cell loaded its round's Glide over the pinned ICD and pairs i1-k1 ...
# i4-k4 (the blocks are symmetric in time, so a drift linear in time cancels). Then Quake II
# 1024x768x32 frames at the end of demo1, three runs an arm, interleaved run by run (i k k i i k:
# each v56k_shots.py process gets its own Glide), judged by cmp_tl.py against the runs' own spread and
# drawn by q2diff.py. A difference there is EXPECTED where H9 bit; q2_dynamic.py first reads whether
# the box's Quake II re-uploads 32-bit lightmaps by surface rectangle at all, and after the rounds
# reads what Quake II really did from its cell logs (--console: the multitexture path); identical
# frames say only that the end-of-demo frame holds no such texel. After, and from the EXIT trap on
# any earlier exit: every game-local Glide the lanes staged taken away (unstage_glides.py: the md5
# must be an arm's, a game still running is waited for and never stopped, the folder listed again),
# the ICD put back (restore_icd.py --local), then local_glides.py and box_state.py read the box.
# About 1 h 45 min. DRY_RUN=1: no box contact at all - the rounds' plans through v56k_aa_round.py
# --dry-run under checks/guard.py (which stops any socket, child process or exec), the local tools on
# old or synthetic data, and every box step printed instead of taken (DRY_STATE=0100|0104 picks the
# box state to plan for, DRY_OUT the scratch folder).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
G=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094k
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
D104=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
GI=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
GK=$PWD/$G/glide3x_h5_094k_c_1a9c053b.dll
HOST=192.168.1.124
DRY=${DRY_RUN:-0}
for f in "$D100:aa5b20e2" "$D104:c8a1f86d" "$GI:877684c2" "$GK:1a9c053b"; do
  [ "$(md5sum < "${f%:*}" | cut -c1-8)" = "${f##*:}" ] || { echo "!!! ${f%:*} is not ${f##*:}"; exit 1; }
done
echo "start $(date +%H:%M:%S)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"

# ---- the box as found: which of the two known states, and so which ICD the lanes stage ----
if [ "$DRY" = 1 ]; then
  STATE=${DRY_STATE:-0100}
  DRYDIR=${DRY_OUT:-$(mktemp -d)}
  mkdir -p "$DRYDIR" || exit 1
  export PYTHONDONTWRITEBYTECODE=1
  echo "DRY (not run): python3 $TG/box_state.py [--glide 877684c2 --icd c8a1f86d] > $G/box_state_before.txt"
  echo "DRY: planning for box state $STATE; scratch $DRYDIR"
elif python3 $TG/box_state.py > $G/box_state_before.txt 2>&1; then
  STATE=0100
else
  mv $G/box_state_before.txt $G/box_state_before_not0100.txt
  if python3 $TG/box_state.py --glide 877684c2 --icd c8a1f86d > $G/box_state_before.txt 2>&1; then
    STATE=0104
  else
    cat $G/box_state_before_not0100.txt $G/box_state_before.txt
    echo "!!! .124 is neither 094g d2c099dc + ICD 0.1.100 aa5b20e2 nor 094i 877684c2 + ICD 0.1.104 c8a1f86d - not run"
    exit 1
  fi
fi
case $STATE in
  0100) ICD=$D100; ICDW=aa5b20e2; SYSG=d2c099dc;;
  0104) ICD=$D104; ICDW=c8a1f86d; SYSG=877684c2;;
  *) echo "!!! DRY_STATE must be 0100 or 0104"; exit 1;;
esac
echo "box state $STATE: system32 glide3x $SYSG (never written here), ICD $ICDW (the lanes stage these same bytes)"

q2_banner() {   # q2_banner <q2_dynamic.py rc> <what it read>: the gate goes on either way
  case $1 in
    0) ;;
    1) echo "!!! Quake II on the box does not re-upload 32-bit lightmaps by surface rectangle ($2): its frames CANNOT show H9 - the timings still count";;
    3) echo "!!! Quake II on the box takes the SINGLE-TEXTURE path ($2): only a switchable light style re-uploads a lightmap rectangle, so its frames will very likely NOT show H9 - the timings still count";;
    *) echo "!!! q2_dynamic.py could not tell Quake II's lightmap path ($2) - whether its frames can show H9 is unknown";;
  esac
}
# What puts the box back, from the end path and from the EXIT trap on any earlier exit (a failed
# round, a stopped gate, v56k_aa_round's cell timeout - v56k_bench removes a cell's staged Glide only
# when its campaign ends normally). Game-local Glides first: unstage_glides.py waits for a game that
# still holds one (it never stops a game) and lists every folder again; then the ICD, which
# restore_icd.py refuses to touch while such a game runs.
box_cleanup() {
  python3 $G/unstage_glides.py --arm $GI --arm $GK
  local rc=$?
  case $rc in
    0) ;;
    3) echo "!!! unstage rc=3: nothing shadows system32's Glide any more, but a renamed copy a running game held is still there (it loads nowhere) - delete it by hand";;
    *) echo "!!! unstage rc=$rc: a game-local glide3x.dll may still load in place of system32's (see above) - delete it by hand";;
  esac
  python3 $RESTORE --icd $ICD --want $ICDW --local || echo "!!! restore rc=$?"
}
CLEANED=0
on_exit() {
  if [ "$CLEANED" != 1 ]; then
    echo "== the gate is ending before its end path ($(date +%H:%M:%S)): putting the box back"
    box_cleanup
  fi
  python3 scripts/fleet/deployhold.py release $HOST
}
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $G/local_glides.py > $G/local_glides_before.txt  (a game-local glide3x.dll = not run)"
  echo "DRY (not run): python3 $G/q2_dynamic.py > $G/q2_dynamic.txt  (Quake II's lightmap cvars, read-only)"
  echo "DRY (not run): python3 scripts/fleet/deployhold.py hold $HOST 300 ...  + EXIT trap until the end path has run: python3 $G/unstage_glides.py --arm $(basename $GI) --arm $(basename $GK); restore_icd.py --icd $(basename $ICD) --want $ICDW --local; then deployhold release"
else
  python3 $G/local_glides.py > $G/local_glides_before.txt 2>&1 \
    || { cat $G/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
  python3 $G/q2_dynamic.py > $G/q2_dynamic.txt 2>&1
  q2_banner $? "its configs, q2_dynamic.txt"
  cat $G/q2_dynamic.txt
  python3 scripts/fleet/deployhold.py hold $HOST 300 "h5 Glide 094k H9 gate (perf_1222/glide094k/run_gate.sh)" || exit 1
  trap on_exit EXIT
fi

# ---- the timing rounds: A B B A in one boot ----
DRYBAD=0
round() {   # round <dir> <glide dll> <cells file> [--no-reboot]; returns the round's rc
  local name=$1 gl=$2 cells=$3; shift 3
  echo "== $name $(date +%H:%M:%S): V56K_CLEANROOM_GLIDE=$(basename $gl) ($(md5sum < $gl | cut -c1-8))," \
       "V56K_CLEANROOM_ICD=$(basename $ICD) ($ICDW), $cells${1:+ $*}"
  if [ "$DRY" = 1 ]; then
    local want n
    V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$gl python3 $G/checks/guard.py scripts/benchmarks/v56k_aa_round.py \
      --host $HOST --cfg 5 --no-shots --cell-timeout 2400 --cells-file $G/$cells --outdir $DRYDIR/$name "$@" \
      --dry-run > $DRYDIR/$name.plan 2>&1
    local rc=$?
    cat $DRYDIR/$name.plan
    want=$(python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))))" $G/$cells)
    n=$(grep -c "v56k_bench.py --host $HOST " $DRYDIR/$name.plan)
    if [ $rc != 0 ] || [ "$n" != "$want" ] || ! grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/$name.plan; then
      echo "!!! DRY $name: rc $rc, $n planned bench run(s) of $want"; DRYBAD=1
    else
      echo "DRY $name: plan ok - $n bench runs = $want cells, nothing left the process"
    fi
    return 0
  fi
  V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$gl python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 \
    --no-shots --cell-timeout 2400 --cells-file $G/$cells --outdir $G/$name "$@" > $G/$name.log 2>&1
  local rc=$?
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT" $G/$name.log
  for f in $(find $G/$name -maxdepth 1 -name '*.log' | sort); do
    printf '%s: %s | %s\n' "${f#$G/}" "$(grep -a -o 'glide3x[^ ]* md5 [0-9a-f]*' "$f" | tail -1)" \
      "$(grep -a -oE '[0-9]+ frames, [0-9.]+ seconds: [0-9.]+ fps|Avg [0-9.]+ fps|[0-9.]+ fps' "$f" | tail -1)"
  done
  [ $rc = 0 ] || echo "!!! $name rc=$rc"
  return $rc
}
ROUNDS_OK=0
if round round_a1 $GI cells_a1.json \
   && round round_b $GK cells_b.json --no-reboot \
   && round round_a2 $GI cells_a2.json --no-reboot; then
  ROUNDS_OK=1
else
  echo "!!! a round failed: the rounds after it and the Quake II frames were NOT run (an A B B A with a hole is no A/B)"
fi

# ---- Quake II 1024x768x32 frames, i k k i i k, in the same boot ----
SHOTS="i1 k1 k2 i2 i3 k3"
if [ "$DRY" = 1 ]; then
  for s in $SHOTS; do
    case $s in i*) gl=$GI;; k*) gl=$GK;; esac
    echo "DRY (not run): V56K_CLEANROOM_ICD=$(basename $ICD) V56K_CLEANROOM_GLIDE=$(basename $gl) python3" \
         "scripts/benchmarks/v56k_shots.py --host $HOST --configs 5 --games quake2 --res 1024x768 --depth 32" \
         "--no-reboot --stack allours --outdir $G/shots_q2_$s"
  done
  python3 $G/checks/guard.py scripts/benchmarks/v56k_shots.py --help > $DRYDIR/shots_help.txt 2>&1
  for o in --host --configs --games --res --depth --no-reboot --stack --outdir allours; do
    grep -q -- "$o" $DRYDIR/shots_help.txt || { echo "!!! DRY: v56k_shots.py --help does not know $o"; DRYBAD=1; }
  done
  grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/shots_help.txt \
    && echo "DRY: v56k_shots.py takes every option the frame step passes (its --help, under the guard)" \
    || { echo "!!! DRY: v56k_shots.py --help did not finish under the guard"; DRYBAD=1; }
  # the comparison step, end to end, on the TRILIST gate's real Quake II frames (two arms of one build)
  T=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
  python3 $G/checks/guard.py $TG/cmp_tl.py --arm i $T/shots_q2_off1 $T/shots_q2_off2 $T/shots_q2_off3 \
    --arm k $T/shots_q2_on1 $T/shots_q2_on2 $T/shots_q2_on3 || { echo "!!! DRY: cmp_tl.py rc=$?"; DRYBAD=1; }
  python3 $G/checks/guard.py $G/q2diff.py --arm i $T/shots_q2_off1 $T/shots_q2_off2 $T/shots_q2_off3 \
    --arm k $T/shots_q2_on1 $T/shots_q2_on2 $T/shots_q2_on3 --out $DRYDIR/q2diff \
    || { echo "!!! DRY: q2diff.py rc=$?"; DRYBAD=1; }
  # the lightmap-path check after the rounds, on the 094i gate's real Quake II cell logs (all multitexture)
  echo "DRY: q2_dynamic.py --console on the 094i gate's Quake II cell logs (the step reads \$G/round_*/q2_*/quake2-*.log)"
  python3 $G/checks/guard.py $G/q2_dynamic.py --console \
    $(find voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/round -path '*/q2_*/quake2-*.log' | sort) \
    || { echo "!!! DRY: q2_dynamic.py --console rc=$?"; DRYBAD=1; }
elif [ $ROUNDS_OK = 1 ]; then
  # what Quake II really did in the rounds: R_Init's "...using GL_SGIS_multitexture" line in every
  # Quake II cell's log (the multitexture path re-uploads every lightmap by surface rectangle)
  python3 $G/q2_dynamic.py --console $(find $G/round_a1 $G/round_b $G/round_a2 -path '*/q2_*/quake2-*.log' 2>/dev/null | sort) \
    > $G/q2_console.txt 2>&1
  q2_banner $? "the rounds' Quake II logs, q2_console.txt"
  tail -1 $G/q2_console.txt
  for s in $SHOTS; do
    case $s in i*) gl=$GI;; k*) gl=$GK;; esac
    echo "shots $s $(date +%H:%M:%S): V56K_CLEANROOM_GLIDE=$(basename $gl) ($(md5sum < $gl | cut -c1-8))"
    V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$gl python3 scripts/benchmarks/v56k_shots.py --host $HOST \
      --configs 5 --games quake2 --res 1024x768 --depth 32 --no-reboot --stack allours \
      --outdir $G/shots_q2_$s > $G/shots_q2_$s.log 2>&1 || echo "!!! q2 shots $s rc=$?"
    tail -2 $G/shots_q2_$s.log
  done
  python3 $TG/cmp_tl.py --arm i $G/shots_q2_i1 $G/shots_q2_i2 $G/shots_q2_i3 \
    --arm k $G/shots_q2_k1 $G/shots_q2_k2 $G/shots_q2_k3 | tee $G/cmp_q2.txt
  python3 $G/q2diff.py --arm i $G/shots_q2_i1 $G/shots_q2_i2 $G/shots_q2_i3 \
    --arm k $G/shots_q2_k1 $G/shots_q2_k2 $G/shots_q2_k3 --out $G/q2diff | tee $G/q2diff.txt
  echo "(a CHANGED Quake II frame is EXPECTED where H9 bit: look at q2diff/*_tiles.png - lightmapped texels only)"
fi

# ---- the table, then the box as found ----
if [ "$DRY" = 1 ]; then
  python3 $G/checks/guard.py $G/q2_dynamic.py --selftest || { echo "!!! DRY: q2_dynamic.py selftest rc=$?"; DRYBAD=1; }
  python3 $G/checks/guard.py $G/checks/mkround.py $DRYDIR/syn_good \
    && python3 $G/checks/guard.py $G/ab_summary.py --icd $ICDW $DRYDIR/syn_good > $DRYDIR/ab_good.txt 2>&1
  rc=$?
  tail -3 $DRYDIR/ab_good.txt
  if [ "$STATE" = 0104 ]; then
    # the synthetic rounds are built from 0.1.100 cells, so under 0104 every cell must fail the ICD check
    [ $rc = 1 ] && grep -q "icd md5 aa5b20e2 (want c8a1f86d)" $DRYDIR/ab_good.txt \
      && echo "DRY: ab_summary.py refuses 0.1.100 rows against the 0104 pin, as it must" \
      || { echo "!!! DRY: ab_summary.py did not refuse the wrong ICD (rc $rc)"; DRYBAD=1; }
  else
    [ $rc = 0 ] && echo "DRY: ab_summary.py passes a synthetic good set (094i gate cells, md5s swapped for k)" \
      || { echo "!!! DRY: ab_summary.py on the synthetic good set rc=$rc"; DRYBAD=1; }
  fi
  python3 $G/checks/guard.py $G/checks/mkround.py $DRYDIR/syn_faults faults \
    && python3 $G/checks/guard.py $G/ab_summary.py --icd aa5b20e2 $DRYDIR/syn_faults > $DRYDIR/ab_faults.txt 2>&1
  rc=$?
  grep -E "^  round_" $DRYDIR/ab_faults.txt
  [ $rc = 1 ] && [ "$(grep -cE '^  round_' $DRYDIR/ab_faults.txt)" -ge 5 ] \
    && echo "DRY: ab_summary.py reports every planted fault and exits 1" \
    || { echo "!!! DRY: ab_summary.py missed a planted fault (rc $rc)"; DRYBAD=1; }
  python3 $G/checks/guard.py $G/unstage_glides.py --selftest > $DRYDIR/unstage_selftest.txt 2>&1
  rc=$?
  tail -2 $DRYDIR/unstage_selftest.txt
  [ $rc = 0 ] && grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/unstage_selftest.txt \
    && echo "DRY: unstage_glides.py decides every simulated case right, with nothing leaving the process" \
    || { echo "!!! DRY: unstage_glides.py selftest rc=$rc"; DRYBAD=1; }
  for f in $G/local_glides.py $G/unstage_glides.py $TG/box_state.py $RESTORE scripts/fleet/deployhold.py; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  echo "DRY (not run): python3 $G/ab_summary.py --icd $ICDW $G > $G/ab_summary.txt"
  echo "DRY (not run): box_cleanup > $G/cleanup_after.txt: python3 $G/unstage_glides.py --arm $(basename $GI) --arm $(basename $GK); python3 $RESTORE --icd $(basename $ICD) --want $ICDW --local; then CLEANED=1 (the EXIT trap only releases the hold)"
  echo "DRY (not run): python3 $G/local_glides.py > $G/local_glides_after.txt"
  echo "DRY (not run): python3 $TG/box_state.py --glide $SYSG --icd $ICDW > $G/box_state_after.txt"
  echo "DRY RESULT: $([ $DRYBAD = 0 ] && echo 'every step planned, nothing talked to the box' || echo 'PROBLEMS above')"
  echo "done $(date +%H:%M:%S)"
  exit $DRYBAD
fi
python3 $G/ab_summary.py --icd $ICDW $G > $G/ab_summary.txt 2>&1 || echo "!!! ab_summary rc=$? (see ab_summary.txt)"
cat $G/ab_summary.txt
box_cleanup 2>&1 | tee $G/cleanup_after.txt
CLEANED=1
python3 $G/local_glides.py | tee $G/local_glides_after.txt
python3 $TG/box_state.py --glide $SYSG --icd $ICDW | tee $G/box_state_after.txt
echo "done $(date +%H:%M:%S)"
