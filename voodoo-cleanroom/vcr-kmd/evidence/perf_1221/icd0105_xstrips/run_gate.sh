#!/bin/bash
# ICD 0.1.105 candidate: RETROGL_STRIPS' exact rule as the default, on .124 (clean-room lane, 2026-12-21).
# One DLL (fork retro3dfx-gl retro3dfx-0105-xstrips 5e8bcdf + 887dd1b + 0963f10 + 384814b + 3b19bdf, stamp
# 24232e6 = 0.1.105-xstrips3, built d8de66ed: xstrips2's rule, plus an exit line naming what the LAST
# WHOLE FRAME sent - "strip last frame: swap N sent F of T listed triangles in K fan(s) ..."),
# three arms of one switch: x = RETROGL_STRIPS unset (the exact rule: an indexed GL_TRIANGLES list goes
# to Glide as fans of its own triples, cut at a y tie, an area in doubt or a triangle Glide culls),
# o = RETROGL_STRIPS=0 (the list path: 0.1.101-cull3's renderer token for token, as 0.1.104 has it),
# s = RETROGL_STRIPS=2 (0.1.102's strips, not exact, kept for the A/B).
#
#  1. round xs_main makes the gate's ONE clean cfg 5 boot (safe-reboot through v56k_aa_round.py):
#     Quake III 1024x768 at 16 bpp (3 triads) and 32 bpp (2 triads), compression off as the 0.1.104
#     gate; Quake II (retail 3.20 draws in immediate mode, so it is expected never to reach the
#     strip block and to read equal - a control, not proven by a log); a last
#     default-arm Quake III cell whose C:\retrogl.log is fetched (the Quake classes delete the log
#     at every run, so only the last cell's block is left).
#  2. round xs_rt, same boot: RtCW 1024x768x16 and 640x480x16 (3 triads each, bilinear +
#     compressed + nextdemo quit, as perf_1219/cull), a last default-arm cell for the log.
#  3. frozen frames (trishot.py through xshot.py, demo frame 300, no HUD, two fbshot --clut captures
#     a label): Quake III at 32 and 16 bpp and RtCW at 16 bpp, each arm; Quake III 32 bpp's o arm
#     twice. xshot.py gives the game 60 s to close after WM_CLOSE before trishot forces it (10 s
#     before): a forced close loses the ICD's exit lines. C:\retrogl.log is cleared before every
#     shot and fetched after it, so each label has its own log: x's "strip last frame:" line says
#     how many fans the frozen frame sent. framecmp.py: x against o must be 0 pixels; o against its
#     repeat 0; o against s is the positive control of each title and depth (0.1.102's strips moved
#     7 pixels at 32 bpp in perf_1220/ubcolor) - a control that sees no change gives no verdict.
#  4. round xs_d3, same boot: DOOM 3 640x480x32, s x x s. Strips must stay off in DOOM 3 whatever
#     RETROGL_STRIPS says: the s arm must read the x arm's fps (0.1.102's strips cost 3.4 % there,
#     perf_1220/d3split), and the last cell's log must say "strips stay off in DOOM 3".
#  5. round xs_tse, same boot: Serious Sam TSE draws through the SYSTEM ICD, so the candidate is
#     installed there first; 2 triads. TSE keeps every run's log block.
#  6. 0.1.100 (aa5b20e2) back as the system ICD and as each game-local retrogl.dll; box_state.py.
#  7. xssum.py: every arm's runs, medians and difference from o; every log cut into its processes
#     (builder, exited or terminated, totals, last frame); the pictures, each claim counted only
#     where its x frame sent a fan and its control saw a change.
#
# Arms are interleaved as a Latin square (x o s / o s x / s x o): every arm once in every position.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105_xstrips
DX=$PWD/$E/opengl32_retail_v0.1.105-xstrips3_d8de66ed.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
TS=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py
FC=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/framecmp.py
UG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor/gate
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
[ "$(md5sum < "$DX" | cut -c1-8)" = d8de66ed ] || { echo "!!! $DX is not d8de66ed"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
for f in $TS $FC $UG/icdlog.py $TG/box_state.py $RESTORE $E/xssum.py $E/xshot.py \
         $E/cells_xs_main.json $E/cells_xs_rt.json $E/cells_xs_d3.json $E/cells_xs_tse.json; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $E/box_state_before.txt 2>&1 \
  || { cat $E/box_state_before.txt; echo "!!! .124 is not as the gate expects - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 210 "ICD 0.1.105 xstrips gate (icd0105_xstrips/run_gate.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT

round() {   # round <name> <reboot|same-boot> [env assignment...]; returns the round's exit status
  local name=$1 boot=$2 rc=0; shift 2
  local nr=--no-reboot; [ "$boot" = reboot ] && nr=
  env "$@" python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 $nr --no-shots \
    --cell-timeout 2400 --cells-file $E/cells_$name.json --outdir $E/round_$name > $E/round_$name.log 2>&1 \
    || { rc=$?; echo "!!! round $name rc=$rc"; }
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_$name.log
  return $rc
}
builders() {   # builders <icd log>: which strip builder the contexts ran, and the exit lines
  grep -a -c "DllMain PROCESS_ATTACH" "$1" | sed 's/^/  processes: /'
  grep -a -c "DllMain PROCESS_DETACH" "$1" | sed 's/^/  exits: /'
  grep -a -c "(fxstrip.h) exact" "$1" | sed 's/^/  contexts with the exact rule: /'
  grep -a -c "(fxstrip.h) off" "$1" | sed 's/^/  contexts with strips off: /'
  grep -a -c "(fxstrip.h) 0.1.102" "$1" | sed 's/^/  contexts with 0.1.102 strips: /'
  grep -a -E "strip totals:|strip last frame:" "$1" | cut -c1-260
}
fetch() {   # fetch <local log>: C:\retrogl.log, never an older copy left from an earlier run
  rm -f "$1"
  python3 $UG/icdlog.py fetch "$1" > /dev/null || echo "!!! icdlog fetch $(basename "$1")"
  [ -f "$1" ] && { echo "$(basename "$1"):"; builders "$1"; }
}
shot() {   # shot <label> <title> <depth> [trishot args...]: one frozen frame, with its own ICD log
  local label=$1 title=$2 depth=$3; shift 3
  rm -rf "$E/shots/$label"
  python3 $UG/icdlog.py clear > /dev/null || echo "!!! icdlog clear (shot $label)"
  V56K_CLEANROOM_ICD=$DX TRISHOT_DIR=$PWD/$E/shots python3 $E/xshot.py $TS $label --title $title \
    --depth $depth "$@" --lane retrogl --at 300 > $E/trishot_$label.log 2>&1 || echo "!!! trishot $label rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$label.log | head -3
  fetch $E/icdlog_shot_$label.log
}

# A round that does not finish (refused reboot, preflight, a frozen or wedged board) ends the gate:
# every later round runs in this boot (--no-reboot), and a wedged board must be rebooted before
# anything else is launched. The box is still put back and checked. The script exits 1 when a round
# did not finish, the box was not put back as found, or xssum.py found a result missing or wrong (the
# queue logs "!!! icd0105_xstrips rc=1"); the deployhold is released either way (the EXIT trap).
ok=1 fail=0
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the gate is skipped"; }
python3 $UG/icdlog.py clear || echo "!!! icdlog clear (main)"
round xs_main reboot V56K_CLEANROOM_ICD=$DX || stop "the round that makes the gate's clean boot did not finish"
fetch $E/icdlog_main.log

if [ $ok = 1 ]; then
  python3 $UG/icdlog.py clear || echo "!!! icdlog clear (rt)"
  round xs_rt same-boot V56K_CLEANROOM_ICD=$DX || stop "round xs_rt did not finish"
  fetch $E/icdlog_rt.log
fi

if [ $ok = 1 ]; then
  shot q3x32 quake3 32
  shot q3o32 quake3 32 --env RETROGL_STRIPS=0
  shot q3s32 quake3 32 --env RETROGL_STRIPS=2
  shot q3o32b quake3 32 --env RETROGL_STRIPS=0
  shot q3x16 quake3 16
  shot q3o16 quake3 16 --env RETROGL_STRIPS=0
  shot q3s16 quake3 16 --env RETROGL_STRIPS=2
  shot rtx16 rtcw 16 --texmode GL_LINEAR_MIPMAP_NEAREST
  shot rto16 rtcw 16 --texmode GL_LINEAR_MIPMAP_NEAREST --env RETROGL_STRIPS=0
  shot rts16 rtcw 16 --texmode GL_LINEAR_MIPMAP_NEAREST --env RETROGL_STRIPS=2
  # a frozen demo still flips: framecmp compares only the rows both labels' captures agree on.
  # The pairs are xssum.py's REPEATS, CLAIMS and CONTROLS.
  python3 $FC $E/shots q3o32 q3o32b  q3x32 q3o32  q3o32 q3s32  q3x16 q3o16  q3o16 q3s16 \
    rtx16 rto16  rto16 rts16 > $E/framecmp.txt 2>&1 || echo "!!! framecmp rc=$?"
  cat $E/framecmp.txt
fi

if [ $ok = 1 ]; then
  python3 $UG/icdlog.py clear || echo "!!! icdlog clear (d3)"
  round xs_d3 same-boot V56K_CLEANROOM_ICD=$DX || stop "round xs_d3 did not finish"
  fetch $E/icdlog_d3.log
  grep -a -q "strips stay off in DOOM 3" $E/icdlog_d3.log \
    && echo "DOOM 3: the log says strips stay off in DOOM 3" \
    || echo "!!! DOOM 3: the log does not say strips stay off in DOOM 3"
fi

if [ $ok = 1 ]; then
  if python3 $RESTORE --icd $DX --want d8de66ed; then
    python3 $UG/icdlog.py clear || echo "!!! icdlog clear (tse)"
    round xs_tse same-boot || stop "round xs_tse did not finish"
    fetch $E/icdlog_tse.log
  else
    echo "!!! the candidate could not be installed as the system ICD - Serious Sam TSE not run"
    fail=1
  fi
fi

python3 $RESTORE --icd $D100 --want aa5b20e2 --local || { echo "!!! restore rc=$?"; fail=1; }
python3 $TG/box_state.py > $E/box_state_after.txt 2>&1 || { echo "!!! .124 is NOT as the gate found it"; fail=1; }
cat $E/box_state_after.txt
python3 $E/xssum.py $PWD/$E > $E/xssum.txt 2>&1 || { echo "!!! xssum: a required result is missing or wrong"; fail=1; }
cat $E/xssum.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
