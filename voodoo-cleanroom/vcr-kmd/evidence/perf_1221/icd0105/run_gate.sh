#!/bin/bash
# ICD 0.1.105 release gate on .124, the V5 6000 on vcr-kmd (clean-room lane, written 2026-12-22, NOT RUN).
#
# 0.1.105 = 0.1.104 + three candidates, each with its own switch, on by default: RETROGL_TEXROUND
# (../icd0105tr), RETROGL_D3PALSSE (../icd0105_d3sse) and RETROGL_COMPACT2 (../icd0105_compact2,
# never measured on the card before this gate). Fork voidsstr/retro3dfx-gl branch retro3dfx-0105
# (local), build tag b42ed8d, DLL opengl32_retail_v0.1.105_a73eb2b5.dll. Arms: r = 0.1.105 as built,
# c = r with RETROGL_COMPACT2=0, t = r with RETROGL_TEXROUND=0, o = 0.1.104 (../icd0104, c8a1f86d).
# Every run has our h5 Glide 094i (../glide094i, 877684c2) beside the game (V56K_CLEANROOM_GLIDE,
# the all-ours lanes); system32 keeps its own Glide.
#
#  0. the box must be in one of the two states it can be in when this runs (box_state.py; local_glides.py:
#     no glide3x.dll beside any game): A, as the 0.1.104 / d3sse gates leave it - system ICD and the
#     games' retrogl.dll 0.1.100 aa5b20e2, system32 Glide 094g d2c099dc - or B, as ../deploy0104 leaves
#     it - 0.1.104 c8a1f86d there and 094i 877684c2 in system32. The one found is the one put back
#     (box_state_before.txt ends "BASELINE: ..."). In B a cell's glide3x_md5 (877684c2) cannot tell the
#     Glide beside the game from system32's; only the ICD log's glide path does, for the processes the
#     logs keep (README). The cells files must be the plan (gatesum.py --plan). Autodeploy is held off
#     the box under the gate's own holder name, refreshed before every step (a hold expires by itself),
#     and released at the end by that name only (gatebox.py hold / release).
#  1. speed, r o r by round (the bench stages ONE ICD per process, so the arms alternate by round;
#     each o round holds as many timed cells as both r rounds, so every title runs r r o o o o r r):
#       main_105a (the gate's ONE clean cfg 5 boot, safe-reboot through v56k_aa_round.py),
#       main_104, main_105b - Quake III 1024x768 at 16 and 32 bpp (compression off, as 0.1.104's
#       gate), Quake II 1024x768x32, RtCW 1024x768x16 (no extra cvars, as ../rtmodes, each timed
#       run with the sampling profiler's frame records: the demo body's fps spreads 1.0 % where
#       the game's own spreads 4.2 %); 4 timed runs per title and arm.
#  2. Quake III pictures (trishot.py, demo frame 300 frozen, no HUD, compression off, r_texturebits =
#     the depth, two fbshot --clut captures each), two shots an arm in A B B A order:
#     r32 o32 o32b r32b, r16 o16 t16 t16b o16b r16b. Expected before the run: 32 bpp r = o (32-bit
#     textures reach no 16-bit packer; COMPACT2 and D3PALSSE do not change Quake III's draws);
#     16 bpp r != o (TEXROUND acting; ../icd0105tr: 18 % of the pixels at 16 bpp); t16 = o16.
#     The frame moves 1-3 rows in a third of runs with nothing changed (../../perf_1220/trilist),
#     so gatesum.py judges rows against that noise. C:\retrogl.log is cleared before and fetched
#     after each shot. After each shot, and each DOOM 3 frames run of step 4, gatebox.py alive asks
#     the agent for a PING and the board for Glide (the bench's glideprobe check): a wedged board or
#     a dead agent stops the gate there, as does a shot or frames run that did not exit 0.
#  3. DOOM 3 640x480x32 (image_useNormalCompression 1), r o r by round: doom3_105a d3_r1 d3_c1,
#     doom3_104 d3_o1 d3_o2, doom3_105b d3_c2 d3_r2 and d3_proof - an untimed 0.1.105 run with the
#     sampling profiler, which makes the bench give DOOM 3 60 s to exit after WM_CLOSE, so the
#     ICD's exit lines (compact2 totals, d3palsse totals) reach the log. Expected: r faster than
#     c in both pairs (COMPACT2) and r faster than o (+0.69 % from D3PALSSE alone, ../icd0105_d3sse).
#  4. DOOM 3 frames, COMPACT2 on against off (d3frames.py = ../../perf_1220/trilist/gate/d3shots_tl.py
#     writing here: demo1 with seven engine screenshots; it exits 1 unless all seven were saved and the
#     staged Glide is gone): on1 off1 off2 on2, judged by cmp_tl.py.
#     Expected: every frame that repeats within an arm is identical across the arms (COMPACT2
#     sends 0.1.104's draws byte for byte); DOOM 3's frames drift run to run on this box, so a
#     run with no repeating frame gives no verdict and the host proof stands.
#  5. CS 1.6 1024x768x32 and Serious Sam TSE 1024x768x32 through the SYSTEM ICD, installed with
#     restore_icd.py before each round: sys_105a, sys_104, sys_105b. CS's fps climbs with run order
#     (54 -> 110 -> 136 in 0.1.104's gate), so every round warms it up three or four times first.
#  6. the box put back: FOUND_DLL (the baseline found in step 0) as the system ICD and each game-local
#     retrogl.dll, no glide3x.dll beside any game, box_state.py and local_glides.py after - also from
#     the EXIT trap, which then releases the gate's own hold.
#  7. gatesum.py writes summary.txt: one PASS / FAIL / NO VERDICT line per criterion (its docstring).
#
# About 2.7 h: boot 5 min, main rounds 29, shots 12 (+2 for the board checks), DOOM 3 rounds 49,
# DOOM 3 frames 16 (+1), CS and TSE 40, restore 2. A step that does not finish ends the gate (every
# later step runs in its boot, and a wedged board must be rebooted before anything else is launched);
# the box is still put back. Exit 1 when a step did not finish, the box was not put back as found, or
# gatesum.py did not pass.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105
EV=voodoo-cleanroom/vcr-kmd/evidence
D105=$PWD/$E/opengl32_retail_v0.1.105_a73eb2b5.dll
D104=$PWD/$EV/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
G094I=$PWD/$EV/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
TS=$PWD/$EV/perf_1219/trilin/trishot.py
FC=$EV/perf_1220/trilist/framecmp.py
UG=$EV/perf_1220/ubcolor/gate
TG=$EV/perf_1220/trilist/gate
LG=$EV/perf_1221/glide094i/local_glides.py
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
HOST=192.168.1.124
# the states the gate may find the box in, and puts back (step 0): "<ICD dll> <its md5> <system32 Glide md5>"
BASE_A="$D100 aa5b20e2 d2c099dc"    # the 0.1.104 / d3sse gates' state
BASE_B="$D104 c8a1f86d 877684c2"    # ../deploy0104's: 0.1.104 everywhere, 094i in system32
HOLDBY="icd0105/run_gate.sh pid $$"
HOLDWHY="ICD 0.1.105 release gate (icd0105/run_gate.sh)"
ROUNDS="main_105a main_104 main_105b doom3_105a doom3_104 doom3_105b sys_105a sys_104 sys_105b"

md5is() { [ "$(md5sum < "$1" | cut -c1-8)" = "$2" ] || { echo "!!! $1 is not $2 - not run"; exit 1; }; }
md5is "$D105" a73eb2b5
md5is "$D104" c8a1f86d
md5is "$D100" aa5b20e2
md5is "$G094I" 877684c2
grep -a -q -F "[voodoo-cleanroom 0.1.105]" "$D105" || { echo "!!! $D105 does not name 0.1.105 - not run"; exit 1; }
grep -a -q -F "[voodoo-cleanroom 0.1.104]" "$D104" || { echo "!!! $D104 does not name 0.1.104 - not run"; exit 1; }
for f in $TS $FC $UG/icdlog.py $TG/box_state.py $TG/cmp_tl.py $TG/d3shots_tl.py $LG $RESTORE \
         scripts/benchmarks/v56k_aa_round.py scripts/fleet/deployhold.py \
         $E/gatebox.py $E/gatesum.py $E/d3frames.py; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
for r in $ROUNDS; do [ -f $E/cells_$r.json ] || { echo "!!! $E/cells_$r.json is missing - not run"; exit 1; }; done
python3 $E/gatesum.py --plan $PWD/$E || { echo "!!! the cells files are not the gate's plan - not run"; exit 1; }
for x in $E/round_* $E/shots $E/shots_d3 $E/prof $E/summary.txt $E/alive.txt; do
  [ -e "$x" ] && { echo "!!! $x is from an earlier run of this gate - move it aside (it is evidence) - not run"; exit 1; }
done

echo "start $(date +%H:%M:%S)"
FOUND_DLL= FOUND_ICD= FOUND_GLIDE=
: > $E/box_state_before.txt
for base in "$BASE_A" "$BASE_B"; do   # read-only: which baseline is the box in?
  read -r dll icd glide <<< "$base"
  echo "== baseline ICD $icd, system32 Glide $glide:" >> $E/box_state_before.txt
  if python3 $TG/box_state.py --glide $glide --icd $icd >> $E/box_state_before.txt 2>&1; then
    FOUND_DLL=$dll FOUND_ICD=$icd FOUND_GLIDE=$glide
    break
  fi
done
if [ -z "$FOUND_ICD" ]; then
  cat $E/box_state_before.txt
  echo "!!! .124 is in neither baseline the gate knows (0.1.100 + 094g, or 0.1.104 + 094i), or could not be read - not run"
  exit 1
fi
echo "BASELINE: ICD $FOUND_ICD everywhere, system32 Glide $FOUND_GLIDE - put back at the end" >> $E/box_state_before.txt
cat $E/box_state_before.txt
python3 $LG > $E/local_glides_before.txt 2>&1 \
  || { cat $E/local_glides_before.txt; echo "!!! a glide3x.dll is already beside a game - not run"; exit 1; }
cat $E/local_glides_before.txt
python3 $E/gatebox.py hold --by "$HOLDBY" 240 "$HOLDWHY" \
  || { echo "!!! .124 could not be held off autodeploy for the gate - not run"; exit 1; }

fail=0 ok=1 restored=0
restore() {   # put the box back as the gate found it, once; from the end of the script or the EXIT trap
  [ $restored = 1 ] && return 0
  restored=1
  echo "restore $(date +%H:%M:%S)"
  python3 $E/gatebox.py hold --by "$HOLDBY" 30 "$HOLDWHY - putting the box back" \
    || echo "!!! the gate's hold could not be refreshed for the restore (it goes on)"
  python3 $E/gatebox.py glides --clean > $E/glides_after.txt 2>&1 || fail=1
  cat $E/glides_after.txt
  if ! python3 $RESTORE --icd $FOUND_DLL --want $FOUND_ICD --local; then
    echo "!!! $FOUND_ICD is NOT back on .124 - once no game runs there:"
    echo "!!!   python3 $RESTORE --icd $FOUND_DLL --want $FOUND_ICD --local"
    fail=1
  fi
  python3 $TG/box_state.py --glide $FOUND_GLIDE --icd $FOUND_ICD > $E/box_state_after.txt 2>&1 \
    || { echo "!!! .124 is NOT as the gate found it"; fail=1; }
  cat $E/box_state_after.txt
  python3 $LG > $E/local_glides_after.txt 2>&1 || { echo "!!! a glide3x.dll is left beside a game"; fail=1; }
  cat $E/local_glides_after.txt
}
trap 'exit 130' INT TERM HUP
trap 'restore; python3 $E/gatebox.py release --by "$HOLDBY"' EXIT
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the gate is skipped"; }
step() {   # step <name>: false once the gate has stopped; else the gate's hold, 240 min from now
  [ $ok = 1 ] || return 1
  local out
  out=$(python3 $E/gatebox.py hold --by "$HOLDBY" 240 "$HOLDWHY" 2>&1) \
    || { echo "$out"; stop "the gate's autodeploy hold could not be refreshed before $1"; return 1; }
}
probe() {   # probe <step>: does the agent answer, and does the board still bring Glide up?
  local out rc=0
  out=$(python3 $E/gatebox.py alive 2>&1) || rc=$?
  { echo "== after $1 $(date +%H:%M:%S) (exit $rc)"; echo "$out"; } >> $E/alive.txt
  echo "$out" | tail -1
  case $rc in
    0) ;;
    2) echo "!!! after $1 the board's health could not be determined - going on, as the bench does" ;;
    *) stop "after $1: $(echo "$out" | tail -1)" ;;
  esac
}

round() {   # round <name> <reboot|same-boot> [env assignment...]; returns the round's exit status
  local name=$1 boot=$2 rc=0; shift 2
  local nr=--no-reboot; [ "$boot" = reboot ] && nr=
  echo "round $name $(date +%H:%M:%S)"
  env "$@" python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr --no-shots \
    --cell-timeout 2400 --cells-file $E/cells_$name.json --outdir $E/round_$name > $E/round_$name.log 2>&1 \
    || { rc=$?; echo "!!! round $name rc=$rc"; }
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_$name.log
  return $rc
}
switches() {   # switches <icd log>: its processes and the 0.1.105 switch lines they printed
  grep -a -c "DllMain PROCESS_ATTACH" "$1" | sed 's/^/  processes: /'
  grep -a -c "DllMain PROCESS_DETACH" "$1" | sed 's/^/  exits: /'
  grep -a -E "^(texround|d3palsse|compact2|ubcolor): RETROGL_[A-Z0-9]+=[0-9]" "$1" | cut -c1-90 | sort | uniq -c
  grep -a -E "^(compact2|d3palsse) totals:" "$1" | cut -c1-200
}
fetch() {   # fetch <local log>: C:\retrogl.log, never an older copy left from an earlier run
  rm -f "$1"
  python3 $UG/icdlog.py fetch "$1" > /dev/null || echo "!!! icdlog fetch $(basename "$1")"
  [ -f "$1" ] && { echo "$(basename "$1"):"; switches "$1"; }
}
clearlog() { python3 $UG/icdlog.py clear > /dev/null || echo "!!! icdlog clear ($1)"; }
prof() {   # prof <round>: that round's profiles off the box into prof/ (and deleted there)
  python3 $E/gatebox.py proffetch $E/prof $E/cells_$1.json > $E/prof_$1.txt 2>&1 \
    || echo "!!! profiles of round $1: see prof_$1.txt"
  grep -h "!!!" $E/prof_$1.txt | head -4
}
shot() {   # shot <label> <depth> <r|t|o>: one frozen Quake III frame, with its own ICD log; then the board
  step "shot $1" || return 0
  local label=$1 depth=$2 arm=$3 icd=$D105 down=0 extra=() rc=0
  [ $arm = o ] && { icd=$D104; down=1; }
  [ $arm = t ] && extra=(--env RETROGL_TEXROUND=0)
  rm -rf "$E/shots/$label"
  clearlog "shot $label"
  V56K_ALLOW_ICD_DOWNGRADE=$down V56K_CLEANROOM_ICD=$icd TRISHOT_DIR=$PWD/$E/shots \
    python3 $TS $label --title quake3 --lane allours --depth $depth --at 300 \
    --cvar r_ext_compressed_textures=0 --cvar r_texturebits=$depth "${extra[@]}" \
    > $E/trishot_$label.log 2>&1 || { rc=$?; echo "!!! trishot $label rc=$rc"; }
  grep -hE "^still:|Traceback|Error" $E/trishot_$label.log | head -3
  fetch $E/icdlog_shot_$label.log
  probe "shot $label"
  [ $rc = 0 ] || [ $ok = 0 ] || stop "trishot $label exited $rc"
}
d3f() {   # d3f <tag> [d3frames.py args...]: one DOOM 3 demo with seven screenshots, own ICD log; then the board
  step "d3frames $1" || return 0
  local tag=$1 rc=0; shift
  rm -f $E/shots_d3/${tag}_*
  clearlog "d3frames $tag"
  python3 $E/d3frames.py --tag $tag --glide $G094I --want-icd a73eb2b5 \
    --cvar image_useNormalCompression=1 "$@" > $E/d3frames_$tag.log 2>&1 || { rc=$?; echo "!!! d3frames $tag rc=$rc"; }
  grep -hE "^!!!|system ICD|GL_VERSION|closed cleanly|forcing|folder listed|Traceback" $E/d3frames_$tag.log
  fetch $E/icdlog_d3f_$tag.log
  probe "d3frames $tag"
  [ $rc = 0 ] || [ $ok = 0 ] || stop "d3frames $tag exited $rc"
}
# the RtCW runs' and d3_proof's profiles are named after their cells: none may be left from an
# earlier attempt, or it would pass for this run's
step profclear && { python3 $E/gatebox.py profclear $E/cells_main_105a.json $E/cells_main_104.json \
  $E/cells_main_105b.json $E/cells_doom3_105b.json || stop "old profiles could not be cleared off the box"; }
export V56K_CLEANROOM_GLIDE=$G094I

# 1. speed: Quake III, Quake II, RtCW
if step main_105a; then
  clearlog main_105a
  round main_105a reboot V56K_CLEANROOM_ICD=$D105 || stop "the round that makes the gate's clean boot did not finish"
  fetch $E/icdlog_main_105a.log
  prof main_105a
fi
if step main_104; then
  clearlog main_104
  round main_104 same-boot V56K_CLEANROOM_ICD=$D104 V56K_ALLOW_ICD_DOWNGRADE=1 || stop "round main_104 did not finish"
  fetch $E/icdlog_main_104.log
  prof main_104
fi
if step main_105b; then
  clearlog main_105b
  round main_105b same-boot V56K_CLEANROOM_ICD=$D105 || stop "round main_105b did not finish"
  fetch $E/icdlog_main_105b.log
  prof main_105b
fi

# 2. Quake III pictures. A frozen demo still flips: framecmp compares only the rows both labels'
#    captures agree on; gatesum.py judges the claims against the repeats
if step shots; then
  echo "shots $(date +%H:%M:%S)"
  shot q3r32 32 r
  shot q3o32 32 o
  shot q3o32b 32 o
  shot q3r32b 32 r
  shot q3r16 16 r
  shot q3o16 16 o
  shot q3t16 16 t
  shot q3t16b 16 t
  shot q3o16b 16 o
  shot q3r16b 16 r
  if [ $ok = 1 ]; then
    python3 $FC $E/shots q3r32 q3o32  q3r32b q3o32b  q3r32 q3r32b  q3o32 q3o32b \
      q3r16 q3o16  q3r16b q3o16b  q3r16 q3r16b  q3o16 q3o16b  q3t16 q3o16  q3t16b q3o16b  q3t16 q3t16b \
      > $E/framecmp.txt 2>&1 || echo "!!! framecmp rc=$?"
    cat $E/framecmp.txt
  fi
fi

# 3. DOOM 3 speed
if step doom3_105a; then
  clearlog doom3_105a
  round doom3_105a same-boot V56K_CLEANROOM_ICD=$D105 || stop "round doom3_105a did not finish"
  fetch $E/icdlog_doom3_105a.log
fi
if step doom3_104; then
  clearlog doom3_104
  round doom3_104 same-boot V56K_CLEANROOM_ICD=$D104 V56K_ALLOW_ICD_DOWNGRADE=1 || stop "round doom3_104 did not finish"
  fetch $E/icdlog_doom3_104.log
fi
if step doom3_105b; then
  clearlog doom3_105b
  round doom3_105b same-boot V56K_CLEANROOM_ICD=$D105 || stop "round doom3_105b did not finish"
  fetch $E/icdlog_doom3_105b.log
  prof doom3_105b
fi

# 4. DOOM 3 frames, COMPACT2 on and off (the system ICD is 0.1.105 since doom3_105b)
if step "doom3 frames"; then
  echo "doom3 frames $(date +%H:%M:%S)"
  d3f on1
  d3f off1 --env RETROGL_COMPACT2=0
  d3f off2 --env RETROGL_COMPACT2=0
  d3f on2
  if [ $ok = 1 ]; then
    python3 $TG/cmp_tl.py --arm on $E/shots_d3/on1_ $E/shots_d3/on2_ --arm off $E/shots_d3/off1_ \
      $E/shots_d3/off2_ > $E/cmp_d3.txt 2>&1 || echo "!!! cmp_tl: a frame to look at (gatesum.py judges it)"
    cat $E/cmp_d3.txt
  fi
fi

# 5. CS 1.6 and Serious Sam TSE through the system ICD
sysround() {   # sysround <round> <dll> <md5 prefix>
  step $1 || return 0
  python3 $RESTORE --icd $2 --want $3 || { stop "the $3 build could not be installed as the system ICD"; return 0; }
  clearlog $1
  round $1 same-boot || stop "round $1 did not finish"
  fetch $E/icdlog_$1.log
}
sysround sys_105a $D105 a73eb2b5
sysround sys_104 $D104 c8a1f86d
sysround sys_105b $D105 a73eb2b5

# 6. the box put back; 7. the verdict
restore
python3 $E/gatesum.py $PWD/$E > $E/gatesum.log 2>&1 || { echo "!!! gatesum.py: the gate did not pass"; fail=1; }
cat $E/summary.txt 2>/dev/null || cat $E/gatesum.log
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
