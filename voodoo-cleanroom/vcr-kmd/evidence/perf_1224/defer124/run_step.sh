#!/bin/bash
# LEVER D (call deferral) on .124 - ICD candidate 0.1.108-defer, clean-room lane, 2026-12-24. Two queue
# steps, each in its own clean cfg 5 boot (4 chips, no AA), from perf_1223/rtlevers/README.md section 3.3:
#     run_step.sh A    the ICD candidate: rounds A0 A2-A8 (83 timed cells, 10 frames)
#     run_step.sh B    the Glide side, no new build: round B1 (Quake III x16 on P1's Glide 094m, 5 arms)
# NOT RUN by its author and NOT armed (no READY file in a/ or b/): the coordinator arms a step (README.md,
# "Arming it"). Queue lines (relative to perf_1221; documented, not added):
#     ../perf_1224/defer124/a ../perf_1224/defer124/run_a.sh
#     ../perf_1224/defer124/b ../perf_1224/defer124/run_b.sh
# THE DLLS - beside this file; when absent they are copied in from the build archive ($DEFER_ARCHIVE, default
# ~/.retro-fleet/v5-builds/icd0108) only if that archive's MD5SUMS names them with the md5 below; every copy
# is md5-checked (an ICD also tag-checked) before anything else runs (never committed: .gitignore):
#   C = opengl32_retail_v0.1.108-defer_171734cf.dll  the candidate (fork retro3dfx-0108-defer 736d51c), tag
#       [voodoo-cleanroom 0.1.108-defer]: RETROGL_DEFER, B's step-0 counters, RETROGL_TEST_WDEPTH/WHITE
#   L = opengl32_retail_v0.1.105_a73eb2b5.dll        A7's layout arm: the last ICD a gate measured whole
#   GM = glide3x_h5_094m_shadow_c_f202aa9a.dll       step B's Glide: P1's 094m (fork 7b4d28e), staged beside
#       quake3.exe by v56k_bench's quake3:allours (V56K_CLEANROOM_GLIDE)
#   P = ../../perf_1219/icd0100/opengl32_retail_v0.1.100.dll (tracked, aa5b20e2): step B's ICD, the box's own
# THE ARMS are cell environments (v56k_bench --env; checks/mkcells_def.py ENV): d0 = RETROGL_DEFER=0, d940 = 940,
#   c0/c940 the same with FX_PROFILE=1 (A0's counters), off/W/white/both = the byte-slope test knobs
#   RETROGL_TEST_WDEPTH / RETROGL_TEST_WHITE (A8: the picture is wrong ON PURPOSE), and in step B m0 =
#   FX_GLIDE_SHADOWFIFO=0, k<cap> = FX_GLIDE_SHADOWFIFO=2 with FX_GLIDE_SHADOWFIFO_CAP=<cap>. EVERY cell and frame
#   states all four ICD switches (FX_PROFILE= empty = unset), so nothing stored on the box can change an arm.
# ONE PIECE = ONE CELL = one v56k_aa_round.py invocation (--only <cell> against its round's cells file, whose
#   warm-up rule load_cells checks before --only filters; --stop-on-cell-failure --no-shots), in the order
#   checks/mkcells_def.py --list gives: ONE boxbusy.py LOOK before every cell, one game image a piece
#   (games_gone.py --mine knows it), the ICD log (C:\retrogl.log) cleared before and fetched after. Quake II/III
#   stage the DLL as the game-local retrogl.dll, RtCW and DOOM 3 as the system ICD (the bench, read back);
#   Serious Sam stages nothing, so a TSE piece the plan marks sysicd first gets its DLL as the SYSTEM ICD
#   (games_gone.py + boxbusy.py + restore_icd.py, read back). ALLOW is empty: C is suffixed, and L and P are
#   never staged over a newer build the guard compares (checks/icdpick_def.py --list replays every stage).
# ONE clean cfg 5 boot a step: its first piece safe-reboots through v56k_aa_round.py (activation check + PXE
#   hold); every later invocation is --no-reboot.
# STEP A's FRAMES (A2): trishot.py through xshot.py at 1024x768, frozen at demo frame 300, two vcrctl fbshot
#   --clut 3 s apart each, as TRIPLES d0 / d940 / d0r: RtCW x16, Quake III x16 and x32, and the control
#   a2_q3_16_d0L (FX_LOD_BIAS=1 as a triple's middle: it must come out specific). defsum.py decides: 0 px
#   d940-specific (differing from both d0 shots, less what the two d0 shots differ in); framecmp.py prints the
#   earlier gates' pairwise view.
# STEP B: before its first piece sfstep.py regcheck (read-only, before the hold: no FX_GLIDE_SHADOWFIFO* value
#   stored on the box), clear (no earlier shadow log can pass for one of this step's) and glidelog before; after
#   every piece fetch (the cell's shadow log off the box), closed (an ARMED cell must have closed Glide), the
#   bench's own cell log for a forced close, a wedge or an unkillable game (sfstep.py's FORCED: an armed one stops
#   the step - the board after a forced end is unproven) and glidelog <cell> (no Glide error line).
# REFUSES TO START unless: READY is in a/ (A) or b/ (B); the step's DLLs are the md5 (and tag) above; v56k_bench.py
#   has the 60 s DOOM 3 close and the CD-key guard (benchfeat.py); the cells and pieces files are mkcells_def.py's
#   plan; no evidence of an earlier run is in the step's folder; no other job holds .124 (deployhold.py show); no
#   CS:S job, no PGO / out-of-sample PGO / NV10 S6a step, no S6a waiter, no OTHER defer124 step and no other v56k
#   bench process for .124 runs (anchored pgrep: no pattern matches this step itself); NOBODY IS USING .124:
#   boxbusy.py --wait $BB_WAIT --every $BB_EVERY (two idle looks in a row), then the host side again; box_state.py
#   reads system32 glide3x d2c099dc + ICD 0.1.100 aa5b20e2 there and beside Quake II and III; no glide3x.dll beside
#   a game (local_glides_oos.py); the kernel pair readable (kmd_state.py); (B) regcheck finds no stored shadow knob.
#   And ONE boxbusy.py look before every piece, every system-ICD install and every frame: busy or no answer stops
#   the step, nothing more started. Right after that look the DLL is md5-checked again (arm_ok, its full md5).
# THE BOX GOES BACK HOWEVER THE STEP ENDS (the out-of-sample PGO step's put_back): games_gone.py --mine <the game
#   image of the piece or frame that may still run, else none> (wait, WM_CLOSE, never forced; exit 4 = someone
#   else's game: nothing closed, nothing written, no second try, the hold KEPT), ONE boxbusy.py look (busy or no
#   answer = as exit 4), restore_icd.py --icd 0.1.100 --want aa5b20e2 --local (three tries: system32 and each
#   game-local retrogl.dll, read back); once no game runs and nobody is there: (B) unstage_glides.py --arm GM
#   (the staged Glide copy beside quake3.exe deleted and listed gone; a copy still held is renamed aside), and
#   oosbox.py key when a DOOM 3 piece ran (v56k_bench's Doom3.ensure_key: a CANCELLED bench neither closes its
#   DOOM 3 nor checks the key after it); box_state.py (must equal box_state_before.txt) and local_glides_oos.py.
#   THEN THE HOLD, LAST: released BY NAME when the box is as found where it matters to the next job - otherwise
#   KEPT for 720 min (deployhold's maximum) as "NOT PUT BACK ...".
# DOOM 3's "guid set to" log line (derived from the CD key) is redacted in every file of the DOOM 3 pieces right
#   after them (sed, CRLF kept, read back: none left), again at the end and in the EXIT trap; defsum.py fails the
#   result on any one left. base\doomkey is never read, printed or kept by this step.
# SIGNALS: INT/TERM/HUP/USR1/USR2/ALRM stop the running step with SIGINT first (v56k_aa_round.py runs its finally
#   block; v56k_bench.py has none for a cancel and leaves its game running for put_back), then put the box back.
# THE END: put_back, kmd_state.py again, every kernel ring kept as ring_cfg5.txt.xz and (B) every Glide maplog copy
#   as .xz (xz -k, tested), defsum.py
#   (RESULT: VALID/INVALID; PROBLEMS void it, ANSWER NOTES and DECISIONS are the answer). About 2 h 25 min (A) and
#   29 min (B) (README.md, "Time"); the hold is 300 min, refreshed before every piece, install and frame. Exit 1 when
#   the step did not finish, the box was not put back as found, or defsum.py says RESULT: INVALID.
# DRY_RUN=1 (checks/dryrun.sh: HOME an empty scratch folder, so no real hold is read or written): NO BOX CONTACT.
#   Every piece planned through v56k_aa_round.py --dry-run, its planned bench line checked to carry the arm's
#   switches (checks/planenv_def.py), and every stage's ICD (and B's Glide) choice and downgrade guard replayed
#   (checks/icdpick_def.py), all under ../../perf_1223/icd0106/checks/guard.py; the
#   selftests of games_gone.py, boxbusy.py, oosbox.py, sfstep.py and unstage_glides.py; sfstep.py files on B's
#   cells; defsum.py on checks/mksyn_def.py's synthetic sets (good: VALID; faults: every planted fault reported,
#   INVALID; answers: the answer notes and decisions a set built to give them must give); the redaction on a
#   planted log; end_hold both ways through the real gatebox.py and deployhold.py against a scratch hold folder;
#   put_back's decisions on stub tools (python3 itself a shim that refuses anything else); the preflight's
#   host-side checks run for real and only REPORTED. It ends "DRY RUN OK" only when every check passed (<step
#   folder>/dryrun/ holds the plans; its stdout is dryrun_<a|b>.txt).
set -u
SELF=$(readlink -f "$0")   # this file, before the cd below (bash -n in the dry run)
STEP=${1:-}
case "$STEP" in
  A) OTHER=B;;
  B) OTHER=A;;
  *) echo "usage: run_step.sh A|B (README.md: A = the ICD candidate's rounds, B = the Glide side)"; exit 2;;
esac
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
exec 7>&1 8>&2   # the step's own output: a trap writes here, whatever the interrupted step's redirection
export PYTHONDONTWRITEBYTECODE=1   # no __pycache__ beside any script this step runs
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124
EV=voodoo-cleanroom/vcr-kmd/evidence
G=$D/$(tr AB ab <<< "$STEP")       # the step's folder: its READY, cells, pieces and every file it writes
DC=$PWD/$D/opengl32_retail_v0.1.108-defer_171734cf.dll
DL=$PWD/$D/opengl32_retail_v0.1.105_a73eb2b5.dll
GM=$PWD/$D/glide3x_h5_094m_shadow_c_f202aa9a.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
C_MD5=171734cf0ecc54e0d6f1af1066cc3512 C_TAG=0.1.108-defer
L_MD5=a73eb2b53d134e16d83e492016f6dbf2 L_TAG=0.1.105
P_MD5=aa5b20e20f4d8e4e973c2073b158aa31 P_TAG=0.1.100
GM_MD5=f202aa9ae2aad657577af63222a3388e
TS=$PWD/$EV/perf_1219/trilin/trishot.py
XSHOT=$PWD/$EV/perf_1221/icd0105_xstrips/xshot.py
FC=$EV/perf_1220/trilist/framecmp.py
UG=$EV/perf_1220/ubcolor/gate
TG=$EV/perf_1220/trilist/gate
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
GB=$EV/perf_1221/icd0105/gatebox.py
GG=$EV/perf_1223/icd0106/games_gone.py
GUARD=$EV/perf_1223/icd0106/checks/guard.py
BF=$EV/perf_1223/icd0106/checks/benchfeat.py
OO=$EV/perf_1223/icd0106pgo_oos
LG=$OO/local_glides_oos.py
KS=$OO/kmd_state.py
OB=$OO/oosbox.py
SF=$EV/perf_1223/glide094m_shadow/sfstep.py
UGL=$EV/perf_1222/glide094k/unstage_glides.py
PS=$EV/perf_1223/icd0106pgo/pgosum.py
BB=scripts/fleet/boxbusy.py
HOST=192.168.1.124
ICDW=aa5b20e2 SYSG=d2c099dc
GLARG=$SYSG          # the Glide every row of the step must show (defsum.py --glide): A the box's system32 one
[ "$STEP" = B ] && GLARG=${GM_MD5:0:8}   # B: P1's 094m, staged beside quake3.exe
CELL_MIN=40          # v56k_aa_round --cell-timeout, in minutes (the longest cell, TSE 1024x768x32, takes ~4)
HOLD_MIN=300         # the step's autodeploy hold; a piece gets more when its cells' timeouts need it (hold_min)
KEEP_MIN=720         # the hold KEPT when put_back left the box not as found: deployhold.MAX_MINUTES (12 h)
GBHDIR=""            # gatebox.py --hold-dir for the hold's end; empty = deployhold's own folder (the dry run's
                     # check of end_hold points it at a scratch folder)
KEEP_HOLD=0          # set by put_back: 1 = the box is NOT as found where it matters to the next job
HOLDBY="defer124/run_step.sh $STEP pid $$"
HOLDWHY="ICD 0.1.108-defer lever D, step $STEP (perf_1224/defer124/run_step.sh $STEP)"
# the frame pairs defsum.py judges - checks/mkcells_def.py FRAME_PAIRS (the dry run checks they are the same)
PAIRS="a2_rt16_d0 a2_rt16_d940  a2_rt16_d0r a2_rt16_d940  a2_rt16_d0 a2_rt16_d0r  a2_q3_16_d0 a2_q3_16_d940  a2_q3_16_d0r a2_q3_16_d940  a2_q3_16_d0 a2_q3_16_d0r  a2_q3_32_d0 a2_q3_32_d940  a2_q3_32_d0r a2_q3_32_d940  a2_q3_32_d0 a2_q3_32_d0r  a2_q3_16_d0 a2_q3_16_d0L"
ALLOW=""             # the steps v56k_bench's downgrade guard would refuse: none (icdpick_def.py --list)
DRY=${DRY_RUN:-0}
STOP_WAIT=${GATE_STOP_WAIT:-180}
RETRY_WAIT=${GATE_RETRY_WAIT:-60}
ARCH=${DEFER_ARCHIVE:-$HOME/.retro-fleet/v5-builds/icd0108}
GLENV=""             # step B: the Glide v56k_bench stages beside quake3.exe (quake3:allours)
[ "$STEP" = B ] && GLENV="V56K_CLEANROOM_GLIDE=$GM"
MINE=""              # the game image the running (or last) piece or frame starts: games_gone.py --mine takes it
MAYRUN=0             # 1 while a game the STEP started may still run: set as a piece or frame starts, cleared when
                     # that ended with 0 (the bench and trishot.py close their own game) or games_gone.py found it
                     # gone. While it is 0 every game on the box is someone else's
D3RAN=0              # a DOOM 3 piece started: put_back checks the CD key
mine() {             # what games_gone.py --mine takes now
  if [ "$MAYRUN" = 1 ] && [ -n "$MINE" ]; then echo "$MINE"; else echo none; fi
}
arm_dll() { case $1 in C) echo "$DC";; L) echo "$DL";; P) echo "$D100";; esac; }
arm_md5() { case $1 in C) echo "$C_MD5";; L) echo "$L_MD5";; P) echo "$P_MD5";; esac; }
arm_md8() { local m; m=$(arm_md5 $1); echo "${m:0:8}"; }
arm_ok() {   # arm_ok <C|L|P> <before what>: the DLL is still the file arm_in checked at the start (its full md5),
             # right before the step stages or installs it - and in step B so is the Glide; anything else stops
  local dll want got
  case $1 in
    C|L|P) want=$(arm_md5 $1);;
    *) stop "before $2 DLL '$1' is neither C, L nor P"; return 1;;
  esac
  dll=$(arm_dll $1)
  got=$( { md5sum < "$dll"; } 2> /dev/null | cut -c1-32)
  if [ "$got" != "$want" ]; then
    stop "before $2 DLL $1's $(basename "$dll") is ${got:-unreadable}, not $want - it is not the file the step checked at its start"
    return 1
  fi
  if [ "$STEP" = B ]; then
    got=$( { md5sum < "$GM"; } 2> /dev/null | cut -c1-32)
    if [ "$got" != "$GM_MD5" ]; then
      stop "before $2 the Glide $(basename "$GM") is ${got:-unreadable}, not $GM_MD5 - not the file the step checked at its start"
      return 1
    fi
  fi
  return 0
}
image_of() {         # image_of <cell>: the one game image a piece of that cell starts (mkcells_def.py IMAGE)
  case $1 in
    rt16_*) echo wolfmp.exe;;
    q3_16_*|q3_32_*) echo quake3.exe;;
    tse_*) echo serioussam.exe;;
    q2_32_*) echo quake2.exe;;
    d3_*) echo doom3.exe;;
    *) echo "?";;
  esac
}

if [ "$DRY" != 1 ] && [ ! -f $G/READY ]; then
  echo "!!! $G/READY is missing: step $STEP is not armed (README.md, \"Arming it\") - not run"
  exit 1
fi
arm_in() {   # arm_in <file> <full md5> <tag or ->: the file beside this one - copied in from the build archive when
             # absent (only a file its MD5SUMS names with this md5), then md5- and (an ICD) tag-checked
  local f=$1 want=$2 tag=$3 name src got
  name=$(basename "$f")
  if [ ! -f "$f" ]; then
    src=$ARCH/$name
    if [ -f "$ARCH/MD5SUMS" ] && grep -q -x -F "$want  $name" "$ARCH/MD5SUMS" && [ -f "$src" ] \
       && [ "$(md5sum < "$src" | cut -c1-32)" = "$want" ]; then
      if cp -- "$src" "$f.part" && mv -- "$f.part" "$f"; then
        echo "copied in: $name from $ARCH (md5 $want - its MD5SUMS line)"
      else
        rm -f -- "$f.part"
        echo "!!! $name could not be copied in from $ARCH - not run"; exit 1
      fi
    else
      echo "!!! $f is missing, and $ARCH holds no copy its MD5SUMS names as \"$want  $name\" - not run"
      exit 1
    fi
  fi
  got=$(md5sum < "$f" | cut -c1-32)
  [ "$got" = "$want" ] || { echo "!!! $f is $got, not $want - not run"; exit 1; }
  if [ "$tag" != - ]; then
    grep -a -q -F "[voodoo-cleanroom $tag]" "$f" || { echo "!!! $f does not name [voodoo-cleanroom $tag] - not run"; exit 1; }
  else
    grep -a -q -F "h5shadow v" "$f" || { echo "!!! $f has no h5shadow log format - not P1's Glide - not run"; exit 1; }
  fi
}
if [ "$STEP" = A ]; then
  arm_in "$DC" $C_MD5 $C_TAG
  arm_in "$DL" $L_MD5 $L_TAG
else
  arm_in "$GM" $GM_MD5 -
fi
[ -f "$D100" ] || { echo "!!! $D100 is missing - not run"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-32)" = $P_MD5 ] || { echo "!!! $D100 is not $P_MD5 - not run"; exit 1; }
grep -a -q -F "[voodoo-cleanroom $P_TAG]" "$D100" || { echo "!!! $D100 does not name [voodoo-cleanroom $P_TAG] - not run"; exit 1; }
for f in $TS $XSHOT $FC $UG/icdlog.py $TG/box_state.py $RESTORE $GB $GG $GUARD $BF $LG $KS $OB $SF $UGL $PS \
         $EV/perf_1223/glide094m_shadow/golden_lines.txt $D/defsum.py $D/checks/mkcells_def.py \
         $D/checks/icdpick_def.py $D/checks/mksyn_def.py $D/checks/planenv_def.py $D/checks/dryrun.sh \
         scripts/benchmarks/v56k_aa_round.py scripts/benchmarks/v56k_bench.py scripts/fleet/deployhold.py $BB; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
command -v xz > /dev/null || { echo "!!! xz is missing here (the kernel rings are kept xz-compressed) - not run"; exit 1; }
python3 -c "import numpy, PIL" 2> /dev/null \
  || { echo "!!! python3 cannot import numpy and PIL here (defsum.py compares the frames with them) - not run"; exit 1; }
G0=; [ "$DRY" = 1 ] && G0=$GUARD     # a dry run runs these checks under the guard too
python3 $G0 $D/checks/mkcells_def.py --check > /dev/null 2>&1 \
  || { python3 $G0 $D/checks/mkcells_def.py --check; echo "!!! the cells/pieces files are not mkcells_def.py's plan - not run"; exit 1; }
python3 $G0 $BF \
  || { echo "!!! scripts/benchmarks/v56k_bench.py has no 60 s DOOM 3 close or no CD-key guard - not run"; exit 1; }
# benchfeat.py names the ICD 0.1.106 gate's md5s; this step's dry run ran on master 995ff447's bench (61d8bb3c):
# a different md5 is said, not refused - the dry run checks the plan against whatever bench is there
read -r BENCH_DRY AAR_DRY <<< "f8fe9477 b197dd02"
bm=$(md5sum < scripts/benchmarks/v56k_bench.py | cut -c1-8)
am=$(md5sum < scripts/benchmarks/v56k_aa_round.py | cut -c1-8)
echo "bench: v56k_bench.py $bm$([ "$bm" = $BENCH_DRY ] && echo ' (the one this step was dry-run with)' \
       || echo " - NOT the one this step was dry-run with ($BENCH_DRY): said, not refused"); v56k_aa_round.py" \
     "$am$([ "$am" = $AAR_DRY ] && echo ' (the one this step was dry-run with)' \
       || echo " - NOT the one this step was dry-run with ($AAR_DRY): said, not refused")"
# the plan, in run order: "piece <round> <cell> <C|L|P> <image> <sysicd 0|1>" and "shot <label> <C> <title> <depth> <args...>"
mapfile -t PLAN < <(python3 $G0 $D/checks/mkcells_def.py --list $STEP 2> /dev/null)
[ ${#PLAN[@]} -gt 0 ] || { echo "!!! checks/mkcells_def.py --list $STEP gave no plan - not run"; exit 1; }
for line in "${PLAN[@]}"; do
  read -r -a f <<< "$line"
  if [ "${f[0]}" = piece ] && [ "$(image_of ${f[2]})" != "${f[4]}" ]; then
    echo "!!! the plan's piece ${f[1]}/${f[2]} starts ${f[4]}, image_of says $(image_of ${f[2]}) - not run"; exit 1
  fi
done
LEFT=""
for x in $G/round_* $G/shots $G/icdlog_*.log $G/trishot_*.log $G/alive.txt $G/boxbusy.txt $G/box_state_*.txt \
         $G/local_glides_*.txt $G/kmd_*.txt $G/oosbox_*.txt $G/framecmp.txt $G/defsum.txt $G/preflight.txt \
         $G/sflogs $G/glidelog $G/regcheck.txt $G/sfclear.txt $G/unstage_*.txt $G/restore_*.txt; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
if [ -n "$LEFT" ] && [ "$DRY" != 1 ]; then
  echo "!!! evidence of an earlier run of step $STEP is here - move it aside (it is evidence) - not run:$LEFT"
  exit 1
fi
[ -n "$LEFT" ] && echo "DRY: a real run would REFUSE now - an earlier run's evidence is here:$LEFT"
echo "start $(date +%H:%M:%S) - step $STEP$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"
if [ "$STEP" = A ]; then
  echo "C = $(basename $DC) ($C_TAG), L = $(basename $DL) ($L_TAG); put back at the end: $(basename $D100) ($ICDW)"
else
  echo "P = $(basename $D100) ($P_TAG) over GM = $(basename $GM) (staged beside quake3.exe); put back at the end:" \
       "$(basename $D100) ($ICDW), no glide3x.dll beside any game"
fi
echo "plan: ${#PLAN[@]} step(s) - $(grep -c '^piece ' <<< "$(printf '%s\n' "${PLAN[@]}")") piece(s)," \
     "$(grep -c '^shot ' <<< "$(printf '%s\n' "${PLAN[@]}")") frame(s) (checks/mkcells_def.py --list $STEP)"

DRYBAD=0
if [ "$DRY" = 1 ]; then
  DRYDIR=$PWD/$G/dryrun
  case "$DRYDIR" in "$PWD/$G/dryrun") rm -rf -- "$DRYDIR";; esac
  mkdir -p "$DRYDIR" || exit 1
  : > $DRYDIR/steps.txt
  echo "DRY: plans and selftest output in $DRYDIR (HOME=$HOME: deployhold.py and gatebox.py read and write holds under it)"
fi

# ---- preflight: nothing else on .124 - the hold files and this host's processes, then TWO read-only looks
# at the box in a row (boxbusy.py --wait: a PROCLIST + a WINLIST each), then the host side again ----
BB_WAIT=${BOXBUSY_WAIT:-300}
BB_EVERY=${BOXBUSY_EVERY:-60}
host_jobs() {   # the hold files and this host's processes: prints what has .124; returns 1 when anything does
  local why=0 out pat pids lo
  lo=$(tr AB ab <<< "$OTHER")
  out=$(python3 scripts/fleet/deployhold.py show $HOST 2>&1) || { echo "  deployhold.py show failed: $out"; why=1; }
  echo "  deployhold: $out"
  case "$out" in *"held by"*) echo "  !!! another job holds .124"; why=1;; esac
  # anchored patterns: each needs the interpreter first, so none matches its own pgrep, this step's bash (the
  # OTHER step's argument, or its run_<other>.sh, is not this one's) or a subshell of it
  for pat in '^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?css_fs/css_fs_ab\.py( |$)' \
             '^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?css_fs/census_run\.py( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icd0106pgo/run_step\.sh( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icd0106pgo_oos/run_step\.sh( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icdnv10s6a/run_step\.sh( |$)' \
             "^([^ ]*/)?bash ([^ ]*/)?[^ ]*defer124/run_step\\.sh $OTHER( |\$)" \
             "^([^ ]*/)?bash ([^ ]*/)?[^ ]*defer124/run_$lo\\.sh( |\$)" \
             '^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?[^ ]*putback_after_user\.py( |$)' \
             '^([^ ]*/)?python[0-9.]*( [^ ]+)* ([^ ]*/)?scripts/benchmarks/v56k_[a-z0-9_]+\.py .*--host[ =]192\.168\.1\.124( |$)'; do
    pids=$(pgrep -f -- "$pat" | tr '\n' ' ')
    pids=${pids% }
    if [ -n "$pids" ]; then
      echo "  !!! running (pgrep -f '$pat'):"
      ps -o pid=,lstart=,args= -p "${pids// /,}" | cut -c1-200 | sed 's/^/      /'
      why=1
    fi
  done
  return $why
}
preflight() {   # prints why the step must not start now; returns 1 when there is a reason
  local why=0 out bb
  host_jobs || why=1
  if [ "$DRY" = 1 ]; then
    echo "  boxbusy: DRY (not run): python3 $BB $HOST --wait $BB_WAIT --every $BB_EVERY - exit 0 = two looks in a" \
         "row, $BB_EVERY s apart, found nobody using .124; 1 = not within $BB_WAIT s: a person or another job is" \
         "there (named), or .124 could not be asked - both refuse; then the host side again"
  elif [ $why != 0 ]; then
    echo "  boxbusy: not asked - the step is refused above already"
  else
    out=$(python3 $BB $HOST --wait $BB_WAIT --every $BB_EVERY 2>&1); bb=$?
    echo "$out" | sed 's/^/  boxbusy: /'
    case $bb in
      0) echo "  the host side again, after the looks:"
         host_jobs || why=1;;
      1) echo "  !!! .124 did not read idle twice in a row within $BB_WAIT s (boxbusy.py exit 1: a person or another" \
              "job is using it, or it could not be asked - the looks above) - not under them"; why=1;;
      *) echo "  !!! boxbusy.py exit $bb - not known to be free"; why=1;;
    esac
  fi
  [ $why = 0 ] && echo "  no other job on .124: no hold, no CS:S job, no PGO, out-of-sample or S6a step, no S6a waiter," \
    "no defer124 step $OTHER, no v56k bench for .124$([ "$DRY" = 1 ] && echo ' (nobody at the box: not asked in a dry run)' || echo ', nobody using the box (boxbusy.py: two idle looks in a row)')"
  return $why
}
# a refusal before the hold changed nothing on the box: it says why here (in this launch's run_<a|b>.log) and
# leaves no file behind, so the next attempt is not refused as "an earlier run's evidence"
refuse() {
  echo "!!! $1 - not run"
  rm -f $G/preflight.txt $G/box_state_before.txt $G/local_glides_before.txt $G/kmd_before.txt $G/regcheck.txt
  exit 1
}
echo "== preflight $(date +%H:%M:%S)"
if [ "$DRY" = 1 ]; then
  preflight > $DRYDIR/preflight.txt 2>&1
  rc=$?
  cat $DRYDIR/preflight.txt
  if [ $rc = 0 ]; then
    echo "DRY: the preflight's host-side checks would let a real run start now (boxbusy.py's looks at the box are not taken in a dry run)"
  else
    echo "DRY: the preflight would REFUSE a real run now (that is the check working: another job has .124 - see the lines above)"
  fi
else
  pf=$(preflight 2>&1) || { echo "$pf"; refuse ".124 is not free for step $STEP"; }
  echo "$pf" | tee $G/preflight.txt
fi

# ---- the box as found: the state the step expects, or not run ----
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $TG/box_state.py > $G/box_state_before.txt (glide3x $SYSG, ICD $ICDW in system32 and" \
       "beside Quake II and III, no glide3x.dll beside DOOM 3 / Quake II / III; any difference: not run - S4 26623b36" \
       "as the system ICD is named: the NV10 S6a step's put-back has not run)"
  echo "DRY (not run): python3 $LG > $G/local_glides_before.txt (no glide3x.dll beside any game the step runs, or not run)"
  echo "DRY (not run): python3 $KS > $G/kmd_before.txt (vcrdd.dll and vcrmp.sys md5 and size; unreadable: not run)"
  [ "$STEP" = B ] && echo "DRY (not run): python3 $SF regcheck --host $HOST > $G/regcheck.txt (REGREAD only: exit 1 = a" \
       "FX_GLIDE_SHADOWFIFO* value is stored in a Glide key or the environment - every armed cell would take it; 2 =" \
       "a key could not be read: both refuse)"
else
  if ! python3 $TG/box_state.py > $G/box_state_before.txt 2>&1; then
    cat $G/box_state_before.txt
    grep -q -F 'retroicd.dll: 26623b36 ' $G/box_state_before.txt \
      && echo "!!! the system ICD is S4 (26623b36), the NV10 S6a step's arm: that step's put-back has not run" \
              "(its waiter putback_after_user.py, or a person: README.md, \"Before it runs\")"
    refuse ".124 is not glide3x $SYSG + ICD 0.1.100 $ICDW (box_state.py)"
  fi
  cat $G/box_state_before.txt
  python3 $LG > $G/local_glides_before.txt 2>&1 \
    || { cat $G/local_glides_before.txt; refuse "a glide3x.dll is already beside a game"; }
  cat $G/local_glides_before.txt
  python3 $KS > $G/kmd_before.txt 2>&1 || { cat $G/kmd_before.txt; refuse "the kernel pair (vcrdd.dll, vcrmp.sys) could not be read"; }
  cat $G/kmd_before.txt
  if [ "$STEP" = B ]; then
    rc=0
    python3 $SF regcheck --host $HOST > $G/regcheck.txt 2>&1 < /dev/null || rc=$?
    cat $G/regcheck.txt
    case $rc in
      0) ;;
      1) refuse "a FX_GLIDE_SHADOWFIFO* value is stored on .124 (regcheck.txt) - a person deletes it, then the step runs";;
      *) refuse "the Glide keys could not be read (regcheck.txt, exit $rc) - not known to hold no shadow knob";;
    esac
  fi
fi

# ---- every box step in its own session; the box put back however the step ends ----
CHILD=""      # the step running now: its pid = its process group = its session (setsid in a child)
CLEANED=0     # 1 once the end path has put the box back: the EXIT trap then only ends the hold
run_step() {  # run_step [VAR=value...] <command...>: waited for to its own end, whatever signal comes
  setsid env --default-signal=INT "$@" 7>&- 8>&- &
  local pid=$!
  CHILD=$pid
  # a trapped signal ends `wait` early (status > 128) with the step still running: wait again
  until wait $pid; ! kill -0 $pid 2> /dev/null; do :; done
  wait $pid                         # the step's own status, also when a signal ended the last wait
  local rc=$?
  CHILD=""
  return $rc
}
stop_child() {   # stop_child <why>: the running step asked to end the way it ends cleanly, waited for
  local pg=$CHILD t
  [ -n "$pg" ] || return 0
  if kill -0 -- -$pg 2> /dev/null; then
    echo "!!! $1: SIGINT to the running step (process group $pg) - v56k_aa_round.py runs its finally block on" \
         "it; v56k_bench.py has none for a cancel and leaves its game running for put_back; waiting up to $STOP_WAIT s"
    kill -INT -- -$pg 2> /dev/null
    t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT ]; do sleep 1; t=$((t+1)); done
    if kill -0 -- -$pg 2> /dev/null; then
      echo "!!! still running after $STOP_WAIT s - a second SIGINT (KeyboardInterrupt: aa_round kills a" \
           "v56k_bench it still waits for; a finally block still waiting on the box is cut off where it stands)"
      kill -INT -- -$pg 2> /dev/null
      t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt 60 ]; do sleep 1; t=$((t+1)); done
    fi
    if kill -0 -- -$pg 2> /dev/null; then
      echo "!!! still running 60 s later - SIGTERM (no finally blocks: what it was doing on the box is cut off)"
      kill -TERM -- -$pg 2> /dev/null
      t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt 20 ]; do sleep 1; t=$((t+1)); done
      kill -0 -- -$pg 2> /dev/null && echo "!!! process group $pg is STILL running - left as it is; the box is put back beside it"
    fi
  fi
  kill -0 $pg 2> /dev/null || wait $pg 2> /dev/null
  CHILD=""
}
quiet_signals() {   # from here on a signal only says it came
  trap 'echo "!!! a signal came while the box is being put back - ignored (only SIGKILL stops this, and leaves the box as it is)" >&7' INT TERM HUP USR1 USR2 ALRM
}
on_signal() {   # on_signal <SIG> <exit status>: end the running step cleanly, then exit (-> on_exit)
  exec 1>&7 2>&8   # a signal lands inside run_step, under the step's redirection (a piece's log)
  quiet_signals
  echo "!!! SIG$1 at $(date +%H:%M:%S) - stopping the step"
  stop_child "SIG$1"
  exit $2
}
redact() {   # redact <file or folder...>: every DOOM 3 "guid set to" line there replaced (CRLF kept), read back
  local f left
  [ $# -gt 0 ] || return 0
  grep -rl -a -F 'guid set to' -- "$@" 2> /dev/null | while IFS= read -r f; do
    sed -i 's/guid set to [^\r]*/guid set to <redacted>/' "$f"
  done
  left=$(grep -rl -a -P 'guid set to (?!<redacted>)' -- "$@" 2> /dev/null | tr '\n' ' ')
  if [ -n "$left" ]; then
    echo "!!! a DOOM 3 'guid set to' line is still NOT redacted in: $left- do not commit those files"
    return 1
  fi
  return 0
}
redact_all() {   # the DOOM 3 round's files and the DOOM 3 pieces' ICD logs
  local x d=()
  for x in $G/round_a6d $G/icdlog_a6d_*.log; do [ -e "$x" ] && d+=("$x"); done
  [ ${#d[@]} = 0 ] && return 0
  redact "${d[@]}"
}
keep_rings() {   # every kernel ring a piece saved, and (B) every copy of our Glide's maplog sfstep.py glidelog kept
                 # (up to ~1.5 MB each), kept xz-compressed beside itself (the plain files are .gitignored)
  local r
  for r in $G/round_*/*/ring_cfg5.txt $G/glidelog/maplog_*.txt $G/glidelog/maplog.txt.last; do
    [ -f "$r" ] || continue
    [ -f "$r.xz" ] && continue
    { xz -k -- "$r" && xz -t -- "$r.xz"; } || echo "!!! $r could not be kept as $r.xz (the plain ring stays)"
  done
}
put_back() {    # no game the step started holding the ICD and nobody at the box, 0.1.100 back everywhere, (B) no
                # staged Glide copy left, the CD key when DOOM 3 ran, the box read; 0 = as found. KEEP_HOLD=1 when
                # what is not as found matters to the next job
  local bad=0 i g gone=0 inuse=0 b u
  KEEP_HOLD=0
  python3 $GB hold --by "$HOLDBY" 60 "$HOLDWHY - putting the box back" > /dev/null 2>&1 \
    || echo "!!! the step's hold could not be refreshed for the put-back (it goes on)"
  for i in 1 2 3; do
    # --mine <image> only while a game the step started may still run; once it is known gone, --mine none
    run_step python3 $GG --host $HOST --mine $(mine); g=$?
    if [ $g = 0 ]; then
      gone=1 MAYRUN=0
      # nobody at the box before anything is written to it: one look - busy or no answer is as exit 4 below
      run_step python3 $BB $HOST; b=$?
      if [ $b != 0 ]; then
        inuse=1 bad=1 KEEP_HOLD=1
        echo "!!! boxbusy.py rc=$b (try $i of 3): $([ $b = 1 ] && echo 'a person or another job is using .124 (named above)' \
             || echo '.124 could not be asked whether anyone is using it') - nothing is written to the box under them:" \
             "the ICD the step found ($ICDW) is NOT put back (no more tries). Once nobody is (python3 $BB $HOST --wait" \
             "43200 --every 180 says IDLE): README.md, \"The restore\" - and only then python3 $GB release --by" \
             "\"$HOLDBY\" (the hold is KEPT until then)"
        break
      fi
      run_step python3 $RESTORE --icd $D100 --want $ICDW --local && break
      echo "!!! restore_icd.py rc=$? (try $i of 3)"
    elif [ $g = 4 ]; then
      # someone else's game (named above by games_gone.py): nothing was closed - not even the step's own
      # game - and nothing is put on the box under them; no second try either
      gone=0 inuse=1 bad=1 KEEP_HOLD=1
      echo "!!! games_gone.py rc=4 (try $i of 3): .124 IS IN USE BY SOMEONE ELSE - a game the step did not start" \
           "runs. Nothing was closed and the ICD the step found ($ICDW) is NOT put back under them (no more tries)." \
           "Once they are done (python3 $BB $HOST --wait 43200 --every 180 says IDLE): README.md, \"The restore\"" \
           "(games_gone.py --mine $(mine) first) - and only then python3 $GB release --by \"$HOLDBY\" (the hold is KEPT until then)"
      break
    else
      gone=0
      echo "!!! games_gone.py rc=$g (try $i of 3): $(case $g in 1) echo 'a game that loads the ICD is still running';; 2) echo 'the agent did not answer';; *) echo 'it did not finish';; esac) - the ICD is not touched while that is so"
    fi
    if [ $i = 3 ]; then
      bad=1 KEEP_HOLD=1
      echo "!!! the ICD the step found ($ICDW) was NOT put back: close the game at the box, then README.md," \
           "\"The restore\" - and only then python3 $GB release --by \"$HOLDBY\" (the hold is KEPT until then)"
      break
    fi
    sleep $RETRY_WAIT
  done
  # step B: the Glide copy v56k_bench staged beside quake3.exe, once no game runs and nobody is there (a cancelled
  # bench, or one killed at v56k_aa_round's cell timeout, never reaches its unstage_local_glide)
  if [ "$STEP" = B ]; then
    if [ $inuse = 1 ]; then
      echo "!!! unstage_glides.py NOT run: someone else is using .124, and nothing is written to the box under them -" \
           "python3 $UGL --arm $GM once they are done"; bad=1
    elif [ $gone = 1 ]; then
      u=0
      run_step python3 $UGL --arm $GM --host $HOST > $G/unstage_after.txt 2>&1 || u=$?
      sed 's/^/  /' $G/unstage_after.txt
      case $u in
        0) ;;
        3) bad=1; echo "!!! unstage_glides.py rc=3: nothing shadows system32's Glide any more, but a renamed copy" \
                       "(glide3x.dll.unstaged-*) is still held - delete it by hand once nothing runs";;
        *) bad=1 KEEP_HOLD=1; echo "!!! unstage_glides.py rc=$u: a game-local glide3x.dll may still load in place of" \
                       "system32's Glide - README.md, \"The restore\"";;
      esac
    else
      echo "!!! unstage_glides.py NOT run: games_gone.py did not find the step's games gone (rc $g) -" \
           "python3 $UGL --arm $GM once they are closed"; bad=1
    fi
  fi
  # the CD key, once no game runs: a cancelled v56k_bench (SIGINT) does not reach its DOOM 3 key check after the close
  if [ "$D3RAN" = 1 ]; then
    if [ $inuse = 1 ]; then
      echo "!!! oosbox.py key NOT run: someone else is using .124, and nothing is written to the box under them -" \
           "python3 $OB key once they are done"; bad=1
    elif [ $gone = 1 ]; then
      run_step python3 $OB key > $G/oosbox_key.txt 2>&1 \
        || { echo "!!! oosbox.py key rc=$? - base\\doomkey is not known to be intact (a DOOM 3 bench cell checks it" \
                  "again before its launch, and refuses one it cannot put back)"; bad=1; }
      sed 's/^/  /' $G/oosbox_key.txt
    else
      echo "!!! oosbox.py key NOT run: games_gone.py did not find the step's games gone (rc $g) -" \
           "python3 $OB key once they are closed"; bad=1
    fi
  fi
  run_step python3 $TG/box_state.py > $G/box_state_after.txt 2>&1 || { echo "!!! .124 is NOT as the step found it"; bad=1 KEEP_HOLD=1; }
  cat $G/box_state_after.txt
  if [ -f $G/box_state_before.txt ] && ! cmp -s $G/box_state_before.txt $G/box_state_after.txt; then
    echo "!!! box_state_after.txt differs from box_state_before.txt"; bad=1 KEEP_HOLD=1
  fi
  run_step python3 $LG > $G/local_glides_after.txt 2>&1 || { echo "!!! a glide3x.dll is left beside a game"; bad=1 KEEP_HOLD=1; }
  cat $G/local_glides_after.txt
  return $bad
}
end_hold() {    # the step's hold at its end: released by name - or KEPT, when put_back left the box not as found
  local rc
  if [ "$KEEP_HOLD" = 1 ]; then
    run_step python3 $G0 $GB ${GBHDIR:+--hold-dir "$GBHDIR"} hold --by "$HOLDBY" $KEEP_MIN \
      "NOT PUT BACK - the candidate, 0.1.105 or P1's Glide may still be on the box: $HOLDWHY - see its run_$(tr AB ab <<< "$STEP").log"
    rc=$?
    if [ $rc = 0 ]; then
      echo "!!! the box is NOT as the step found it: the hold is KEPT for $KEEP_MIN min (deployhold's maximum;" \
           "it expires by itself after that). Put the box back by hand (README.md, \"The restore\"), then" \
           "python3 $GB release --by \"$HOLDBY\""
    elif [ $rc = 3 ]; then
      echo "!!! the box is NOT as the step found it, and its hold could NOT be kept: another job holds .124" \
           "now (gatebox.py hold rc=3; that hold is left alone) - put the box back by hand (README.md, \"The" \
           "restore\") before that hold ends"
    else
      echo "!!! the box is NOT as the step found it, and its hold could NOT be kept (gatebox.py hold rc=$rc -" \
           "see above): the step's hold ends when put_back's 60 min refresh runs out - put the box back by" \
           "hand (README.md, \"The restore\") before then"
    fi
    return 1
  fi
  run_step python3 $G0 $GB ${GBHDIR:+--hold-dir "$GBHDIR"} release --by "$HOLDBY" \
    || { echo "!!! the step's hold was not released (rc=$?)"; return 1; }
}
on_exit() {
  local rc=$?
  exec 1>&7 2>&8
  quiet_signals
  if [ "$CLEANED" != 1 ]; then
    # status 0 here can only be a signal the step does not trap (PIPE, XCPU, VTALRM, ...): bash runs this
    # trap, then ends with that signal itself - the running step is stopped and the box put back all the same
    echo "!!! the step is ending early ($([ $rc = 0 ] && echo 'a signal the step does not trap - bash ends with it after this' || echo "exit $rc")) at $(date +%H:%M:%S) - putting the box back"
    stop_child "the step is ending"
    put_back || echo "!!! the box was NOT put back as found - see above"
    redact_all
    keep_rings
    [ $rc = 0 ] && rc=1
  fi
  end_hold
  exit $rc
}
dry_cleanup() {   # a dry run's bulky, regenerable output: the planned (empty) round folders, the synthetic sets,
                  # the scratch hold folder end_hold's check used and the put-back simulation
  [ -n "${DRYDIR:-}" ] || return 0
  rm -rf -- "$DRYDIR"/round_* "$DRYDIR"/syn_* "$DRYDIR/holds" "$DRYDIR/putback_sim" "$DRYDIR/redact"
}
if [ "$DRY" = 1 ]; then
  trap dry_cleanup EXIT
  echo "DRY (not run): python3 $GB hold --by \"defer124/run_step.sh $STEP pid <pid>\" $HOLD_MIN \"$HOLDWHY\"" \
       "(refreshed before every piece, install and frame; exit 3 = another job's hold is live: not run) + traps: EXIT" \
       "puts the box back unless the end path did (games_gone.py --mine <the step's game while it may run, else none>;" \
       "boxbusy.py; restore_icd.py --icd $(basename $D100) --want $ICDW --local, three tries;$([ "$STEP" = B ] && echo " unstage_glides.py --arm $(basename $GM);") oosbox.py key when" \
       "DOOM 3 ran; box_state.py = before; local_glides_oos.py), redacts DOOM 3's guid lines, keeps the rings as .xz," \
       "then releases the hold by name - or KEEPS it for $KEEP_MIN min (NOT PUT BACK) when the ICD, the staged Glide," \
       "box_state.py or local_glides_oos.py is not as found, or someone else uses the box; INT/TERM/HUP/USR1/USR2/ALRM" \
       "stop the running step with SIGINT first"
else
  if ! python3 $GB hold --by "$HOLDBY" $HOLD_MIN "$HOLDWHY"; then
    python3 $GB release --by "$HOLDBY" > /dev/null 2>&1   # only a hold of this step's own name, never another job's
    refuse ".124 could not be held off autodeploy for the step"
  fi
  trap on_exit EXIT
  trap 'on_signal INT 130' INT
  trap 'on_signal TERM 143' TERM
  trap 'on_signal HUP 129' HUP
  trap 'on_signal USR1 138' USR1     # untrapped, these three would end bash through the EXIT trap
  trap 'on_signal USR2 140' USR2     # without stopping the step first
  trap 'on_signal ALRM 142' ALRM
fi

ok=1 fail=0
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the step is skipped"; }
hold_min() {   # hold_min <cells>: a piece's worst case - every cell to its timeout - plus 30 min, in 300..720
  local m=$(( $1 * CELL_MIN + 30 ))
  [ $m -lt $HOLD_MIN ] && m=$HOLD_MIN
  [ $m -gt $KEEP_MIN ] && m=$KEEP_MIN
  echo $m
}
refresh() {   # refresh <before what> [minutes]: the step's hold from now; false (and the step stops) if not
  [ "$DRY" = 1 ] && return 0
  local out
  out=$(python3 $GB hold --by "$HOLDBY" ${2:-$HOLD_MIN} "$HOLDWHY" 2>&1) \
    || { echo "$out"; stop "the step's autodeploy hold could not be refreshed before $1"; return 1; }
}
dry_check() {   # dry_check <what> <plan file> <rc> [<want bench runs>]
  local what=$1 plan=$2 rc=$3 want=${4:-} n
  if [ -n "$want" ]; then
    n=$(grep -c "v56k_bench.py --host $HOST " "$plan")
  else
    n=$want
  fi
  if [ "$rc" != 0 ] || [ "$n" != "$want" ] || ! grep -q "GUARD: nothing tried to leave the process (rc 0)" "$plan"; then
    echo "!!! DRY $what: rc $rc${want:+, $n planned bench run(s) of $want}"; DRYBAD=1
    grep "!!!" "$plan" | head -n 3 | sed 's/^/    /'
  else
    echo "DRY $what: ok${want:+ - $n bench run(s) = $want cell(s)}, nothing left the process"
  fi
}
fetch() {   # fetch <local log>: C:\retrogl.log now, never an older copy left from an earlier run
  rm -f "$1"
  run_step python3 $UG/icdlog.py fetch "$1" > /dev/null 2>&1 || echo "!!! icdlog fetch $(basename "$1")"
  [ -f "$1" ] && echo "  $(basename "$1"): $(grep -a -c 'DllMain PROCESS_ATTACH' "$1") process(es)," \
    "$(wc -l < "$1") lines, $(grep -a -c '^RETROGL_DEFER=[0-9]* RETROGL_TEST' "$1") switch line(s)," \
    "$(grep -a -c '^RETROGL_DEFER=[0-9]* totals:' "$1") D totals line(s)"
}
probe() {   # probe <after what>: does the agent answer, and does the board still bring Glide up?
  local rc=0 last
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $GB alive >> $G/alive.txt (exit 1 = agent gone or board wedged: the step stops)"
    return 0
  fi
  run_step python3 $GB alive > $G/alive_now.txt 2>&1 || rc=$?
  { echo "== after $1 $(date +%H:%M:%S) (exit $rc)"; cat $G/alive_now.txt; } >> $G/alive.txt
  last=$(tail -n 1 $G/alive_now.txt)
  rm -f $G/alive_now.txt
  echo "  $last"
  case $rc in
    0) ;;
    2) echo "!!! after $1 the board's health could not be determined - going on, as the bench does" ;;
    *) stop "after $1: $last" ;;
  esac
}
look() {   # look <before what>: ONE boxbusy.py look before the step starts something on the box; not idle stops it
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $BB $HOST >> $G/boxbusy.txt (before $1: exit 0 = nobody is using .124; 1 = a person" \
         "or another job is - named -, 2 = .124 could not be asked: both stop the step, nothing more is started)"
    return 0
  fi
  local rc=0
  run_step python3 $BB $HOST > $G/boxbusy_now.txt 2>&1 || rc=$?
  { echo "== before $1 $(date +%H:%M:%S) (exit $rc)"; cat $G/boxbusy_now.txt; } >> $G/boxbusy.txt
  sed 's/^/  boxbusy: /' $G/boxbusy_now.txt
  rm -f $G/boxbusy_now.txt
  case $rc in
    0) return 0;;
    1) stop "before $1 a person or another job is using .124 (boxbusy.py exit 1, named above) - nothing is started under them";;
    *) stop "before $1 .124 could not be asked whether anyone is using it (boxbusy.py exit $rc) - not known to be free";;
  esac
  return 1
}
gone() {   # gone <after what>: no game holding the ICD (games_gone.py --mine: wait, WM_CLOSE, never forced), or stop
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $GG --host $HOST --mine <${MINE:-the game the step started} while it may run, else none> (after $1;" \
         "exit 1 = it is still running, 4 = a game the step did not start runs - someone else's, never closed: the step stops)"
    return 0
  fi
  local g
  run_step python3 $GG --host $HOST --mine $(mine); g=$?
  case $g in
    0) MAYRUN=0; return 0;;
    4) stop "after $1 a game the step did not start runs (games_gone.py rc 4): someone else is using .124 - nothing of theirs is touched";;
    *) stop "after $1 a game that loads the ICD is still running (games_gone.py rc $g)";;
  esac
  return 1
}
sysicd() {   # sysicd <round> <cell> <C|L>: Serious Sam stages no ICD - the piece's DLL goes in as the SYSTEM ICD first
  local rnd=$1 cell=$2 arm=$3 dll md8
  dll=$(arm_dll $arm) md8=$(arm_md8 $arm)
  echo "== the system ICD for $rnd/$cell $(date +%H:%M:%S): $arm ($(basename $dll), $md8)"
  if [ "$DRY" = 1 ]; then
    gone "the previous piece, before the system ICD for $rnd/$cell"
    look "the system ICD for $rnd/$cell"
    arm_ok $arm "the system ICD for $rnd/$cell" || return 1
    echo "DRY (not run): python3 $RESTORE --icd $(basename $dll) --want $md8 (system32\\retroicd.dll only; read back;" \
         "it refuses while a game that loads the ICD runs)"
    return 0
  fi
  refresh "the system ICD for $rnd/$cell" || return 1
  gone "the previous piece, before the system ICD for $rnd/$cell" || return 1
  look "the system ICD for $rnd/$cell" || return 1
  arm_ok $arm "the system ICD for $rnd/$cell" || return 1
  run_step python3 $RESTORE --icd $dll --want $md8 || { echo "!!! restore_icd.py rc=$? - $arm is not the system ICD"; return 1; }
}
b_before() {   # step B, before its first piece, held: no old shadow log on the box, and the Glide logs as found
  local rc=0
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $SF clear --host $HOST $G/cells_b1.json > $G/sfclear.txt (every old" \
         "C:\\RETRO_AGENT\\cr\\sf_<cell>.log deleted and listed gone: none can pass for this step's; not cleared = the step stops)"
    echo "DRY (not run): python3 $SF glidelog $G/glidelog before --host $HOST > $G/glidelog/before.verdict (2 = the Glide" \
         "logs could not be read: the step stops; 1 = an old Glide error line, said and not counted)"
    return 0
  fi
  run_step python3 $SF clear --host $HOST $G/cells_b1.json > $G/sfclear.txt 2>&1 < /dev/null || rc=$?
  cat $G/sfclear.txt
  [ $rc = 0 ] || { stop "old shadow logs could not be cleared off the box (sfstep.py clear exit $rc)"; return 1; }
  mkdir -p $G/glidelog
  rc=0
  run_step python3 $SF glidelog $G/glidelog before --host $HOST > $G/glidelog/before.verdict 2>&1 < /dev/null || rc=$?
  cat $G/glidelog/before.verdict
  [ $rc = 2 ] && { stop "the Glide logs could not be read before the first piece"; return 1; }
  [ $rc = 1 ] && echo "(the Glide error lines above were on the box before this step - not counted)"
  return 0
}
b_after() {   # b_after <cell>: step B after a piece - its shadow log off the box, closed, no forced close, Glide logs
  local cell=$1 rc=0 armed=1
  case $cell in *_m0_*|*_warm) armed=0;; esac
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $SF fetch $G/sflogs --host $HOST $G/cells_b1.json (the cell's shadow log saved and" \
         "deleted on the box); python3 $SF closed $G/sflogs $cell $G/cells_b1.json$([ $armed = 1 ] && echo ' (ARMED: no at=close = the step stops)' || echo ' (an off cell: no log expected)');" \
         "the bench's cell log $G/round_b1/$cell/$cell.log for FORCE-killed|WEDGE|hung-unkillable$([ $armed = 1 ] && echo ' (ARMED: the step stops)');" \
         "python3 $SF glidelog $G/glidelog $cell --host $HOST > $G/glidelog/$cell.verdict"
    return 0
  fi
  run_step python3 $SF fetch $G/sflogs --host $HOST $G/cells_b1.json < /dev/null || rc=$?
  [ $rc = 0 ] || { echo "!!! $cell: sfstep.py fetch exit $rc (above) - defsum.py will say which cell has no log"; fail=1; }
  rc=0
  python3 $SF closed $G/sflogs $cell $G/cells_b1.json || rc=$?
  [ $rc = 0 ] || { stop "$cell: an ARMED cell's shadow log shows no close of Glide (or none was fetched): the board after it is unproven - safe-reboot .124 before any other Glide program"; return 1; }
  if [ $armed = 1 ] && grep -q -E "FORCE-killed|WEDGE|hung-unkillable" $G/round_b1/$cell/$cell.log 2> /dev/null; then
    grep -E "FORCE-killed|WEDGE|hung-unkillable" $G/round_b1/$cell/$cell.log | head -n 2 | cut -c1-200
    stop "$cell: an ARMED cell was forced closed, wedged or unkillable: the board is unproven - safe-reboot .124 before any other Glide program"
    return 1
  fi
  mkdir -p $G/glidelog
  rc=0
  run_step python3 $SF glidelog $G/glidelog $cell --host $HOST > $G/glidelog/$cell.verdict 2>&1 < /dev/null || rc=$?
  tail -n 1 $G/glidelog/$cell.verdict
  case $rc in
    0) ;;
    1) fail=1; echo "!!! $cell: a Glide error line in the ICD's log or our Glide's maplog (glidelog/)";;
    *) fail=1; echo "!!! $cell: the Glide logs could not be read (glidelog exit $rc)";;
  esac
  return 0
}
piece() {   # piece <round> <cell> <C|L|P> <image> [--no-reboot]: ONE v56k_aa_round invocation, its ICD log
  local rnd=$1 cell=$2 arm=$3 img=$4 nr=${5:-} rc=0 hm dll
  dll=$(arm_dll $arm)
  hm=$(hold_min 1)
  [ "$img" = "?" ] && { echo "!!! piece $rnd/$cell: no known game image"; return 1; }
  echo "== piece $rnd/$cell $(date +%H:%M:%S): $arm ($(basename $dll)), $img, hold $hm min${nr:+, $nr}$([ -z "$nr" ] && echo ' - safe-reboots first (cfg 5, the step'"'"'s one clean boot)')"
  if [ "$DRY" = 1 ]; then
    echo "$rnd/$cell" >> $DRYDIR/steps.txt
    look "piece $rnd/$cell"
    arm_ok $arm "piece $rnd/$cell" || return 1
    echo "DRY (not run): python3 $UG/icdlog.py clear"
    env V56K_CLEANROOM_ICD=$dll $GLENV python3 $GUARD $D/checks/icdpick_def.py $STEP $rnd/$cell $arm > $DRYDIR/$rnd.$cell.pick 2>&1
    rc=$?
    dry_check "$rnd/$cell ICD choice$([ "$STEP" = B ] && echo ', the Glide') and downgrade guard" $DRYDIR/$rnd.$cell.pick $rc
    env V56K_CLEANROOM_ICD=$dll $GLENV python3 $GUARD scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
      --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $G/cells_$rnd.json \
      --only $cell --outdir $DRYDIR/round_$rnd/$cell --dry-run > $DRYDIR/round_$rnd.$cell.plan 2>&1
    rc=$?
    dry_check "round_$rnd/$cell plan (hold $hm min${nr:+, $nr})" $DRYDIR/round_$rnd.$cell.plan $rc 1
    python3 $GUARD $D/checks/planenv_def.py $STEP $rnd $cell $DRYDIR/round_$rnd.$cell.plan > $DRYDIR/$rnd.$cell.env 2>&1
    rc=$?
    if [ $rc = 0 ] && grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/$rnd.$cell.env; then
      echo "DRY $(grep '^planenv ' $DRYDIR/$rnd.$cell.env | cut -c1-200)"
    else
      echo "!!! DRY $rnd/$cell: the planned bench line does not carry the arm's switches (rc $rc):"; DRYBAD=1
      grep -v "^GUARD" $DRYDIR/$rnd.$cell.env | head -n 4 | sed 's/^/    /'
    fi
    echo "DRY (not run): MINE=$img MAYRUN=1; V56K_CLEANROOM_ICD=$(basename $dll)$([ "$STEP" = B ] && echo " V56K_CLEANROOM_GLIDE=$(basename $GM)") python3" \
         "scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr${nr:+ }--stop-on-cell-failure --no-shots" \
         "--cell-timeout $((CELL_MIN * 60)) --cells-file $G/cells_$rnd.json --only $cell --outdir $G/round_$rnd/$cell >" \
         "$G/round_$rnd/$cell.log 2>&1, which runs:"
    grep "v56k_bench.py --host $HOST " $DRYDIR/round_$rnd.$cell.plan | sed "s|$DRYDIR/round_$rnd|$G/round_$rnd|; s|^ *|      |" | cut -c1-300
    [ -z "$nr" ] && echo "    which first: holds the box (its own name, another job's hold left alone), runs" \
                         "scripts/fleet/safe-reboot.py $HOST (activation check + PXE hold; refused = exit 2), waits" \
                         "for a PING, settles, waits out a GAMESYNC, reads Diag, refuses on a running Glide game or" \
                         "a live AA session; cfg 5 arms nothing"
    [ $img = doom3.exe ] && echo "DRY (not run): redact $G/round_$rnd (every 'guid set to' line; read back: none left)"
    echo "DRY (not run): python3 $UG/icdlog.py fetch $G/icdlog_${rnd}_$cell.log$([ $img = doom3.exe ] && echo ', then redact it')"
    [ "$STEP" = B ] && b_after $cell
    return 0
  fi
  refresh "piece $rnd/$cell" $hm || return 1
  look "piece $rnd/$cell" || return 1
  arm_ok $arm "piece $rnd/$cell" || return 1
  run_step python3 $UG/icdlog.py clear > /dev/null 2>&1 || echo "!!! icdlog clear ($rnd/$cell)"
  mkdir -p $G/round_$rnd
  [ $img = doom3.exe ] && D3RAN=1
  MINE=$img MAYRUN=1      # the bench starts $img: until the piece ends with 0, an $img on the box may be the step's
  run_step V56K_CLEANROOM_ICD=$dll $GLENV python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
    --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $G/cells_$rnd.json \
    --only $cell --outdir $G/round_$rnd/$cell > $G/round_$rnd/$cell.log 2>&1 || { rc=$?; echo "!!! piece $rnd/$cell rc=$rc"; }
  [ $rc = 0 ] && MAYRUN=0       # the cell ran whole: the bench closed its game (graceful_kill) before it returned
  if [ $img = doom3.exe ]; then
    redact $G/round_$rnd || fail=1
  fi
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT|safe-reboot|agent back" $G/round_$rnd/$cell.log | cut -c1-220
  if [ "$STEP" = A ]; then
    fetch $G/icdlog_${rnd}_$cell.log
    if [ $img = doom3.exe ] && [ -f $G/icdlog_${rnd}_$cell.log ]; then
      redact $G/icdlog_${rnd}_$cell.log || fail=1
    fi
  else
    b_after $cell || return 1     # its glidelog keeps the cell's C:\retrogl.log as glidelog/retrogl_<cell>.log
  fi
  return $rc
}
shot() {   # shot <label> <C> <title> <depth> [trishot args...]: one frozen 1024x768 frame pair, its own ICD log
  local label=$1 arm=$2 title=$3 depth=$4 rc=0 dll img; shift 4
  [ $ok = 1 ] || return 0
  dll=$(arm_dll $arm)
  case $title in quake3) img=quake3.exe;; rtcw) img=wolfmp.exe;; *) stop "shot $label: unknown title $title"; return 1;; esac
  echo "== shot $label $(date +%H:%M:%S): $arm $title 1024x768x$depth $*"
  if [ "$DRY" = 1 ]; then
    echo "shot:$label" >> $DRYDIR/steps.txt
    look "shot $label"
    arm_ok $arm "shot $label" || return 1
    env V56K_CLEANROOM_ICD=$dll python3 $GUARD $D/checks/icdpick_def.py $STEP shot:$label $arm > $DRYDIR/shot_$label.pick 2>&1
    rc=$?
    dry_check "shot $label ICD choice and downgrade guard" $DRYDIR/shot_$label.pick $rc
    echo "DRY (not run): icdlog clear; MINE=$img MAYRUN=1; V56K_CLEANROOM_ICD=$(basename $dll) TRISHOT_DIR=$G/shots" \
         "python3 xshot.py trishot.py $label --title $title --res 1024x768 --depth $depth $*${*:+ }--lane retrogl --at 300" \
         "> $G/trishot_$label.log; icdlog fetch $G/icdlog_shot_$label.log"
    MINE=$img gone "shot $label"
    probe "shot $label"
    return 0
  fi
  refresh "shot $label" || return 1
  look "shot $label" || return 1
  arm_ok $arm "shot $label" || return 1
  rm -rf "$G/shots/$label"
  run_step python3 $UG/icdlog.py clear > /dev/null 2>&1 || echo "!!! icdlog clear (shot $label)"
  MINE=$img MAYRUN=1
  run_step V56K_CLEANROOM_ICD=$dll TRISHOT_DIR=$PWD/$G/shots python3 $XSHOT $TS $label --title $title --res 1024x768 \
    --depth $depth "$@" --lane retrogl --at 300 > $G/trishot_$label.log 2>&1 || { rc=$?; echo "!!! trishot $label rc=$rc"; }
  [ $rc = 0 ] && MAYRUN=0      # trishot.py closes its game (graceful_kill) in its finally block
  grep -hE "^still:|Traceback|Error" $G/trishot_$label.log | head -n 3
  fetch $G/icdlog_shot_$label.log
  gone "shot $label" || return 1
  probe "shot $label"
  return 0
}

# ---- the plan, in mkcells_def.py's order: ONE clean cfg 5 boot (the first piece's) ----
if [ "$STEP" = B ]; then
  b_before || stop "step B could not start its rounds"
fi
nr=""          # the first piece safe-reboots; every later one is --no-reboot
cur=""
for line in "${PLAN[@]}"; do
  [ $ok = 1 ] || break
  read -r -a f <<< "$line"
  case ${f[0]} in
    piece)
      rnd=${f[1]} cell=${f[2]} arm=${f[3]} img=${f[4]} sys=${f[5]}
      if [ "$rnd" != "$cur" ]; then
        echo "== round_$rnd $(date +%H:%M:%S): $(grep -c "^piece $rnd " <<< "$(printf '%s\n' "${PLAN[@]}")") piece(s)"
        cur=$rnd
      fi
      if [ "$sys" = 1 ]; then
        sysicd $rnd $cell $arm || { stop "the system ICD for $rnd/$cell could not be installed"; break; }
      fi
      piece $rnd $cell $arm $img $nr || { stop "piece $rnd/$cell did not finish"; break; }
      nr=--no-reboot;;
    shot)
      shot "${f[@]:1}";;
    *) stop "the plan has a line this step does not know: $line"; break;;
  esac
done
# the earlier gates' frame comparison, for continuity; defsum.py decides
if [ "$STEP" = A ]; then
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $FC $G/shots $PAIRS > $G/framecmp.txt"
  elif [ $ok = 1 ]; then
    python3 $FC $G/shots $PAIRS > $G/framecmp.txt 2>&1 || echo "!!! framecmp rc=$? (defsum.py judges the frames)"
    cat $G/framecmp.txt
  fi
fi

if [ "$DRY" = 1 ]; then
  echo "== the dry run's own checks $(date +%H:%M:%S)"
  [ $ok = 1 ] || { echo "!!! DRY: the plan stopped early (above)"; DRYBAD=1; }
  python3 $GUARD $D/checks/icdpick_def.py --list $STEP > $DRYDIR/icdpick_list.txt 2>&1
  rc=$?
  if [ $rc = 0 ] && grep -q "^ICD PICK: ok" $DRYDIR/icdpick_list.txt \
     && diff <(awk '$2 ~ /^[CLP]:$/ {print $1}' $DRYDIR/icdpick_list.txt) $DRYDIR/steps.txt > /dev/null \
     && [ "$(grep -c 'NEEDS' $DRYDIR/icdpick_list.txt)" = 0 ] && [ -z "$ALLOW" ]; then
    echo "DRY: the step's $(wc -l < $DRYDIR/steps.txt) steps are icdpick_def.py --list's plan in its order, none needs" \
         "the downgrade allow (ALLOW is empty), and the bench checks the build that drew (ICD PICK: ok)"
  else
    echo "!!! DRY: the step's steps or ALLOW differ from icdpick_def.py --list (rc $rc):"; DRYBAD=1
    diff <(awk '$2 ~ /^[CLP]:$/ {print $1}' $DRYDIR/icdpick_list.txt) $DRYDIR/steps.txt | head -n 5 | sed 's/^/    /'
  fi
  read -r -a f <<< "${PLAN[0]}"
  first=${f[1]}/${f[2]} farm=${f[3]}
  env V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$(arm_dll $farm) $GLENV python3 $GUARD $D/checks/icdpick_def.py \
    $STEP $first $farm > $DRYDIR/icdpick_allow.txt 2>&1
  rc=$?
  if [ $rc = 1 ] && grep -q "V56K_ALLOW_ICD_DOWNGRADE=1 is set but no stage needs it" $DRYDIR/icdpick_allow.txt; then
    echo "DRY icdpick_def.py refuses V56K_ALLOW_ICD_DOWNGRADE=1 where no stage needs it (the guard stays on): ok"
  else
    echo "!!! DRY icdpick_def.py with V56K_ALLOW_ICD_DOWNGRADE=1: rc $rc, not the refusal"; DRYBAD=1
  fi
  if [ "$STEP" = A ]; then
    V56K_CLEANROOM_ICD=$DL python3 $GUARD $D/checks/icdpick_def.py A a3/rt16_d0_1 C > $DRYDIR/icdpick_wrongdll.txt 2>&1
    rc=$?
    want="want C 171734cf"
  else
    env -u V56K_CLEANROOM_GLIDE V56K_CLEANROOM_ICD=$D100 python3 $GUARD $D/checks/icdpick_def.py B b1/q3_16_warm P \
      > $DRYDIR/icdpick_wrongdll.txt 2>&1
    rc=$?
    want="V56K_CLEANROOM_GLIDE is not set"
  fi
  if [ $rc = 1 ] && grep -q -F "$want" $DRYDIR/icdpick_wrongdll.txt; then
    echo "DRY icdpick_def.py refuses $([ "$STEP" = A ] && echo "L's DLL for a C piece" || echo "a B piece with no V56K_CLEANROOM_GLIDE (the bench would stage this checkout's Glide)"): ok"
  else
    echo "!!! DRY icdpick_def.py's wrong-DLL check: rc $rc, not the refusal ($want)"; DRYBAD=1
  fi
  # one game image a piece, and image_of agrees with the plan (the put-back's --mine depends on it)
  bad_img=""
  for line in "${PLAN[@]}"; do
    read -r -a f <<< "$line"
    [ "${f[0]}" = piece ] || continue
    [ "$(image_of ${f[2]})" = "${f[4]}" ] && [ "${f[4]}" != "?" ] || bad_img="$bad_img ${f[1]}/${f[2]}"
  done
  if [ -z "$bad_img" ]; then
    echo "DRY: every piece starts one game image, and image_of knows each cell's"
  else
    echo "!!! DRY: image_of does not give the plan's image for:$bad_img"; DRYBAD=1
  fi
  # the frame pairs run_step.sh hands framecmp.py are mkcells_def.py's FRAME_PAIRS (defsum.py's)
  mkpairs=$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import mkcells_def as m; print('  '.join(a + ' ' + b for a, b in m.FRAME_PAIRS))" $D/checks)
  if [ "$mkpairs" = "$PAIRS" ]; then
    echo "DRY: run_step.sh's frame pairs are mkcells_def.py's FRAME_PAIRS"
  else
    echo "!!! DRY: PAIRS ($PAIRS) is not mkcells_def.py's FRAME_PAIRS ($mkpairs)"; DRYBAD=1
  fi
  for t in "$GG --selftest|games_gone.py: every wait/close decision, simulated box|^SELFTEST ok" \
           "$BB --selftest|boxbusy.py: every idle/busy/no-answer decision on canned looks|^SELFTEST ok" \
           "$OB --selftest|oosbox.py: the CD key's exit status (and the demo-copy put-back), simulated box|^SELFTEST ok" \
           "$SF selftest|sfstep.py: the shadow-log judge on the true glue's lines|^SELFTEST: [0-9]* ok, 0 FAIL" \
           "$UGL --selftest|unstage_glides.py: every staged-copy decision, simulated box|^SELFTEST: all [0-9]* cases pass"; do
    cmdl=${t%%|*} rest=${t#*|}
    why=${rest%%|*} pat=${rest#*|}
    nm=$(basename ${cmdl%% *} .py)
    python3 $GUARD $cmdl > $DRYDIR/selftest_$nm.txt 2>&1
    rc=$?
    grep -E "^SELFTEST" $DRYDIR/selftest_$nm.txt | tail -n 1 | cut -c1-200 | sed 's/^/  /'
    grep -q -E "$pat" $DRYDIR/selftest_$nm.txt || rc=1
    dry_check "selftest - $why" $DRYDIR/selftest_$nm.txt $rc
  done
  if [ "$STEP" = B ]; then
    python3 $GUARD $SF files $G/cells_b1.json > $DRYDIR/sfstep_files.txt 2>&1
    rc=$?
    grep -q ": ok$" $DRYDIR/sfstep_files.txt || rc=1
    tail -n 2 $DRYDIR/sfstep_files.txt | head -n 1 | sed 's/^/  /'
    dry_check "sfstep.py files: every B cell's shadow log is C:\\RETRO_AGENT\\cr\\sf_<cell>.log, once, and its mode its arm's" \
      $DRYDIR/sfstep_files.txt $rc
  fi
  # defsum.py on checkout-built synthetic sets: the counts each set must give, and the lines it must print (its
  # decisions, its notes, each planted fault's problem), are mksyn_def.py's own (EXPECTED_*_<step>, --want)
  wantp=$(sed -n "s/^EXPECTED_FAULT_LINES_$STEP = \([0-9]*\).*/\1/p" $D/checks/mksyn_def.py)
  wantn=$(sed -n "s/^EXPECTED_FAULT_NOTES_$STEP = \([0-9]*\).*/\1/p" $D/checks/mksyn_def.py)
  wanta=$(sed -n "s/^EXPECTED_ANSWER_NOTES_$STEP = \([0-9]*\).*/\1/p" $D/checks/mksyn_def.py)
  for set in good faults answers; do
    rm -f -- $DRYDIR/mksyn_$set.txt $DRYDIR/defsum_$set.txt $DRYDIR/want_$set.txt
    python3 $GUARD $D/checks/mksyn_def.py $STEP $DRYDIR/syn_$set $set > $DRYDIR/mksyn_$set.txt 2>&1 \
      && python3 $GUARD $D/defsum.py $STEP $DRYDIR/syn_$set --glide $GLARG > $DRYDIR/defsum_$set.txt 2>&1
    rc=$?
    n=$(grep -c "^  !!! " $DRYDIR/defsum_$set.txt) m=$(grep -c "^  >>> " $DRYDIR/defsum_$set.txt)
    case $set in
      good) wrc=0 wn=0 wm=0 wres=VALID;;
      faults) wrc=1 wn=${wantp:-?} wm=${wantn:-?} wres=INVALID;;
      answers) wrc=0 wn=0 wm=${wanta:-?} wres=VALID;;
    esac
    python3 $GUARD $D/checks/mksyn_def.py $STEP --want $set $DRYDIR/defsum_$set.txt > $DRYDIR/want_$set.txt 2>&1
    wr=$?
    grep "^  !!! \|^  >>> \|^  DECISION\|^RESULT" $DRYDIR/defsum_$set.txt | cut -c1-200 | sed 's/^/  /'
    if [ $rc = $wrc ] && [ "$n" = "$wn" ] && [ "$m" = "$wm" ] && grep -q "^RESULT: $wres" $DRYDIR/defsum_$set.txt \
       && grep -q "GUARD: nothing tried to leave the process (rc $wrc)" $DRYDIR/defsum_$set.txt && [ $wr = 0 ]; then
      echo "DRY: defsum.py on the synthetic $set set: RESULT: $wres, exit $rc, $n problem line(s), $m answer note(s)," \
           "and the $(grep -c '^  ok ' $DRYDIR/want_$set.txt) lines mksyn_def.py --want $set names"
    else
      echo "!!! DRY: defsum.py on the synthetic $set set: rc $rc (want $wrc), $n problem line(s) (want $wn), $m answer" \
           "note(s) (want $wm), --want rc $wr:"; DRYBAD=1
      grep -v "^  ok " $DRYDIR/want_$set.txt 2> /dev/null | head -n 8 | sed 's/^/    /'
    fi
  done
  # the redaction on a planted DOOM 3 log: CRLF kept, every guid line replaced (one holding r and a backslash),
  # a second pass a no-op
  RD=$DRYDIR/redact
  rm -rf -- "$RD"; mkdir -p "$RD/round_a6d/d3_d0_1"
  printf 'a line\r\nguid set to Arxr\\zQ9r\r\nnext\r\n' > $RD/round_a6d/d3_d0_1/doom3-retrogl_640x480_32_cfg5.log
  printf 'guid set to ZZr9\n' > $RD/round_a6d/d3_d0_1.log
  out=$(redact $RD/round_a6d 2>&1); rc=$?
  sum1=$(cat $RD/round_a6d/d3_d0_1/doom3-retrogl_640x480_32_cfg5.log $RD/round_a6d/d3_d0_1.log | md5sum)
  redact $RD/round_a6d > /dev/null 2>&1 || rc=1
  sum2=$(cat $RD/round_a6d/d3_d0_1/doom3-retrogl_640x480_32_cfg5.log $RD/round_a6d/d3_d0_1.log | md5sum)
  if [ $rc = 0 ] && [ "$sum1" = "$sum2" ] \
     && [ "$(cat $RD/round_a6d/d3_d0_1/doom3-retrogl_640x480_32_cfg5.log)" = "$(printf 'a line\r\nguid set to <redacted>\r\nnext\r')" ] \
     && [ "$(cat $RD/round_a6d/d3_d0_1.log)" = "guid set to <redacted>" ]; then
    echo "DRY redact on a planted DOOM 3 log: ok - both guid lines replaced (CRLF kept), a second pass changes nothing"
  else
    echo "!!! DRY redact on a planted DOOM 3 log: rc $rc - $out"; DRYBAD=1
  fi
  # the tools' own options, as the step passes them
  python3 $GUARD $XSHOT $TS --help > $DRYDIR/trishot_help.txt 2>&1
  rc=$?
  for o in --title --res --depth --lane --at --env --texmode quake3 rtcw retrogl; do
    grep -q -- "$o" $DRYDIR/trishot_help.txt || { echo "!!! DRY: trishot.py --help does not know $o"; rc=1; }
  done
  dry_check "trishot.py (through xshot.py) takes every option the frames pass" $DRYDIR/trishot_help.txt $rc
  python3 $GUARD $UGL --help > $DRYDIR/unstage_help.txt 2>&1
  rc=$?
  for o in --arm --host --wait; do
    grep -q -- "$o" $DRYDIR/unstage_help.txt || { echo "!!! DRY: unstage_glides.py --help does not know $o"; rc=1; }
  done
  dry_check "unstage_glides.py takes every option the put-back passes" $DRYDIR/unstage_help.txt $rc
  X=$EV/perf_1221/icd0105_xstrips/shots
  python3 $GUARD $FC $X q3o32 q3x32  q3o32 q3o32b > $DRYDIR/framecmp.txt 2>&1
  rc=$?
  sed 's/^/  /' $DRYDIR/framecmp.txt | head -n 2 | cut -c1-200
  dry_check "framecmp.py on the xstrips gate's real frames" $DRYDIR/framecmp.txt $rc
  for f in $UG/icdlog.py $TG/box_state.py $RESTORE $GB $GG $BB $LG $KS $OB $SF $UGL $PS scripts/fleet/deployhold.py \
           $FC $TS $XSHOT $D/defsum.py $D/checks/mkcells_def.py $D/checks/icdpick_def.py $D/checks/mksyn_def.py \
           $D/checks/planenv_def.py; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  bash -n "$SELF" && bash -n $D/run_a.sh && bash -n $D/run_b.sh && bash -n $D/checks/dryrun.sh \
    || { echo "!!! DRY: run_step.sh, run_a.sh, run_b.sh or checks/dryrun.sh does not parse"; DRYBAD=1; }
  echo "DRY: every script the step runs parses (ast; bash -n)"
  # end_hold both ways, through the REAL gatebox.py and deployhold.py under the guard, against a scratch hold
  # folder (GBHDIR; never the fleet's): deployhold itself checks KEEP_MIN against its maximum
  HD=$DRYDIR/holds
  rm -rf -- "$HD"; mkdir -p "$HD"
  hold_rec() {   # what deployhold has on file for the box in the scratch folder: by|why-start|minutes left, or none
    python3 -c "import json,sys,time
try: r = json.load(open(sys.argv[1]))
except FileNotFoundError: print('none'); sys.exit()
print('%s|%s|%d' % (r['by'], r['why'][:12], round((r['until'] - time.time()) / 60)))" "$HD/$HOST.json"
  }
  {
    echo "== put_back's own refresh (60 min), then end_hold with KEEP_HOLD=1"
    python3 $GUARD $GB --hold-dir $HD hold --by "$HOLDBY" 60 "$HOLDWHY - putting the box back"
    ( GBHDIR=$HD KEEP_HOLD=1; end_hold; echo "end_hold rc=$?" )
    echo "on file: $(hold_rec)"
    echo "== end_hold with KEEP_HOLD=0"
    ( GBHDIR=$HD KEEP_HOLD=0; end_hold; echo "end_hold rc=$?" )
    echo "on file: $(hold_rec)"
    echo "== another job's hold on the box, then end_hold with KEEP_HOLD=0 and with KEEP_HOLD=1"
    python3 $GUARD $GB --hold-dir $HD hold --by "another job" 30 "dry run check"
    ( GBHDIR=$HD KEEP_HOLD=0; end_hold; echo "end_hold rc=$?" )
    echo "on file: $(hold_rec)"
    ( GBHDIR=$HD KEEP_HOLD=1; end_hold; echo "end_hold rc=$?" )
    echo "on file: $(hold_rec)"
  } > $DRYDIR/endhold.txt 2>&1
  want_end=$(printf '%s\n' "on file: $HOLDBY|NOT PUT BACK|$KEEP_MIN" "on file: none" \
             "on file: another job|dry run chec|30" "on file: another job|dry run chec|30")
  if [ "$(grep '^on file: ' $DRYDIR/endhold.txt)" = "$want_end" ] \
     && [ "$(grep -c '^end_hold rc=' $DRYDIR/endhold.txt)" = 4 ] \
     && [ "$(grep -c 'GUARD: nothing tried to leave the process (rc [03])' $DRYDIR/endhold.txt)" = 6 ] \
     && ! grep -q "GUARD BLOCKED" $DRYDIR/endhold.txt; then
    echo "DRY end_hold (the real gatebox.py + deployhold.py, a scratch hold folder): ok - box not as found: the hold" \
         "KEPT, $KEEP_MIN min, 'NOT PUT BACK'; as found: released by name; another job's hold left alone both ways"
  else
    echo "!!! DRY end_hold: not what the step must do:"; DRYBAD=1
    sed 's/^/    /' $DRYDIR/endhold.txt
  fi
  # put_back's own decisions, then end_hold, with every tool it runs replaced by a stub (games_gone.py,
  # boxbusy.py, restore_icd.py, unstage_glides.py, oosbox.py, box_state.py, local_glides_oos.py, gatebox.py) and
  # python3 itself by a shim that refuses any script that is not a stub - so nothing real runs and nothing can
  # reach the box. Both steps' cases run here (STEP is set per case); a case runs with MINE=doom3.exe MAYRUN=1
  # D3RAN=1 STEP=A unless it says otherwise
  SIM=$DRYDIR/putback_sim
  rm -rf -- "$SIM"; mkdir -p "$SIM/bin"
  cat > $SIM/stub.py <<'STUB'
import os, sys
base = name = os.path.basename(sys.argv[0])[:-3]
if name == "oosbox":
    name += "_" + sys.argv[1]
elif name == "games_gone":
    name += (":" + sys.argv[sys.argv.index("--mine") + 1]) if "--mine" in sys.argv else ":ALL"
elif name == "gatebox":
    name += "_" + sys.argv[1] + (":" + sys.argv[4] if sys.argv[1] == "hold" else "")
elif name == "unstage_glides":
    name += ":" + os.path.basename(sys.argv[sys.argv.index("--arm") + 1])[:-4] if "--arm" in sys.argv else ":NOARM"
# SIM_<TOOL>: that tool's exit statuses in call order (the last repeats), counted per tool
seq = os.environ.get("SIM_" + base.upper(), "0").split(",")
n_path = os.path.join(os.environ["SIM_DIR"], base + ".n")
n = int(open(n_path).read()) if os.path.exists(n_path) else 0
open(n_path, "w").write(str(n + 1))
rc = int(seq[min(n, len(seq) - 1)])
with open(os.environ["SIM_LOG"], "a") as fh:
    fh.write(f"{name}={rc}\n")
if name == "box_state":
    print(os.environ.get("SIM_BOX_STATE_OUT", "state A"))
sys.exit(rc)
STUB
  for n in games_gone boxbusy restore_icd unstage_glides oosbox box_state local_glides_oos gatebox; do cp $SIM/stub.py $SIM/$n.py; done
  printf '#!/bin/bash\ncase "$1" in "%s"/*.py) exec "%s" "$@";; esac\necho "REFUSED=python3 $*" >> "%s/calls.txt"\nexit 97\n' \
    "$SIM" "$(command -v python3)" "$SIM" > $SIM/bin/python3
  chmod +x $SIM/bin/python3
  sim() {   # sim <what> <want put_back rc> <want KEEP_HOLD> <want calls> [VAR=value ...]
    local what=$1 wkeep=$3 want="$2 $3 $4" got; shift 4
    rm -f $SIM/*.n $SIM/calls.txt
    mkdir -p $SIM/g
    echo "state A" > $SIM/g/box_state_before.txt
    got=$( MINE=doom3.exe MAYRUN=1 D3RAN=1 STEP=A; export SIM_DIR=$SIM SIM_LOG=$SIM/calls.txt "$@"; PATH=$SIM/bin:$PATH
           G=$SIM/g GG=$SIM/games_gone.py BB=$SIM/boxbusy.py RESTORE=$SIM/restore_icd.py TG=$SIM LG=$SIM/local_glides_oos.py
           OB=$SIM/oosbox.py UGL=$SIM/unstage_glides.py GB=$SIM/gatebox.py G0= GBHDIR= RETRY_WAIT=0
           put_back > $SIM/out.txt 2>&1; prc=$?
           end_hold >> $SIM/out.txt 2>&1
           echo "$prc $KEEP_HOLD $(tr '\n' ' ' < $SIM/calls.txt)" )
    if [ "$got" = "$want " ]; then
      echo "  ok   $what: put_back rc ${got%% *}, KEEP_HOLD $wkeep - $(grep -o 'gatebox_[a-z]*[:0-9]*=0$' <<< "${got% }")" \
        >> $DRYDIR/putback_sim.txt
    else
      { echo "  BAD  $what"; echo "       want: $want"; echo "       got:  $got"; sed 's/^/       | /' $SIM/out.txt; } >> $DRYDIR/putback_sim.txt
      SIMBAD=1
    fi
  }
  SIMBAD=0; : > $DRYDIR/putback_sim.txt
  ok_tail="oosbox_key=0 box_state=0 local_glides_oos=0"
  ug="unstage_glides:glide3x_h5_094m_shadow_c_f202aa9a"
  sim "A: the box as found: released" 0 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0"
  sim "A: the step's game known gone (MAYRUN=0: --mine none), the box as found: released" 0 0 \
      "gatebox_hold:60=0 games_gone:none=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0" MAYRUN=0
  sim "A: no DOOM 3 piece ran: no key check, released" 0 0 \
      "gatebox_hold:60=0 games_gone:quake3.exe=0 boxbusy=0 restore_icd=0 box_state=0 local_glides_oos=0 gatebox_release=0" \
      MINE=quake3.exe D3RAN=0
  sim "A: the game will not close (WM_CLOSE ignored): ICD untouched, key unchecked, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=1 games_gone:doom3.exe=1 box_state=1 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=1 SIM_BOX_STATE=1
  sim "A: the agent gone: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=2 games_gone:doom3.exe=2 games_gone:doom3.exe=2 box_state=2 local_glides_oos=2 gatebox_hold:720=0" \
      SIM_GAMES_GONE=2 SIM_BOX_STATE=2 SIM_LOCAL_GLIDES_OOS=2
  sim "A: the game closes on the second try: restored, released" 0 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0" SIM_GAMES_GONE=1,0
  sim "A: restore_icd.py fails three times (the game gone at the first try, so --mine none after it): hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=1 games_gone:none=0 boxbusy=0 restore_icd=1 games_gone:none=0 boxbusy=0 restore_icd=1 $ok_tail gatebox_hold:720=0" \
      SIM_RESTORE_ICD=1
  sim "A: box_state.py reads another state than before: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_hold:720=0" SIM_BOX_STATE_OUT="state B"
  sim "A: a glide3x.dll left beside a game: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 oosbox_key=0 box_state=0 local_glides_oos=1 gatebox_hold:720=0" \
      SIM_LOCAL_GLIDES_OOS=1
  sim "A: the CD key not put back (oosbox.py rc 1): a failure, released" 1 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 oosbox_key=1 box_state=0 local_glides_oos=0 gatebox_release=0" \
      SIM_OOSBOX=1
  sim "A: someone else's game runs (games_gone.py rc 4): nothing closed, nothing written, no retry, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=4 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=4
  sim "A: the game will not close, then someone else's game (rc 1, then 4): no third try, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=4 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=1,4
  sim "A: a game once the step's own was gone (MAYRUN=0, --mine none rc 4: a person's): nothing closed, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:none=4 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      MAYRUN=0 SIM_GAMES_GONE=4
  sim "A: no game, but a person at the box (boxbusy.py rc 1): nothing written, no retry, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=1 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_BOXBUSY=1
  sim "A: no game, the box could not be asked (boxbusy.py rc 2): nothing written, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=2 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_BOXBUSY=2
  sim "B: the box as found, the staged Glide taken away: released" 0 0 \
      "gatebox_hold:60=0 games_gone:quake3.exe=0 boxbusy=0 restore_icd=0 $ug=0 box_state=0 local_glides_oos=0 gatebox_release=0" \
      STEP=B MINE=quake3.exe D3RAN=0
  sim "B: a renamed Glide copy still held (unstage_glides.py rc 3): a failure, released" 1 0 \
      "gatebox_hold:60=0 games_gone:quake3.exe=0 boxbusy=0 restore_icd=0 $ug=3 box_state=0 local_glides_oos=0 gatebox_release=0" \
      STEP=B MINE=quake3.exe D3RAN=0 SIM_UNSTAGE_GLIDES=3
  sim "B: the staged Glide copy not taken away (unstage_glides.py rc 1): hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:quake3.exe=0 boxbusy=0 restore_icd=0 $ug=1 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      STEP=B MINE=quake3.exe D3RAN=0 SIM_UNSTAGE_GLIDES=1
  sim "B: someone else's game runs: no unstage, nothing written, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:quake3.exe=4 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      STEP=B MINE=quake3.exe D3RAN=0 SIM_GAMES_GONE=4
  sim "B: the game will not close: no unstage, ICD untouched, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:quake3.exe=1 games_gone:quake3.exe=1 games_gone:quake3.exe=1 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      STEP=B MINE=quake3.exe D3RAN=0 SIM_GAMES_GONE=1
  if [ $SIMBAD = 0 ] && ! grep -q "REFUSED=" $DRYDIR/putback_sim.txt; then
    echo "DRY put_back + end_hold on stub tools: ok - $(grep -c '^  ok ' $DRYDIR/putback_sim.txt) cases (the hold KEPT" \
         "when the ICD, the staged Glide, box_state.py or local_glides_oos.py is not as found, or someone else uses the" \
         "box - games_gone.py rc 4 or boxbusy.py not idle: nothing closed, nothing written, no retry; --mine <the step's" \
         "game> while it may run, --mine none once it is gone; the CD key checked once no game runs, only when DOOM 3" \
         "ran; step B's Glide copy taken away once no game runs)"
  else
    echo "!!! DRY put_back + end_hold on stub tools:"; DRYBAD=1
    sed 's/^/  /' $DRYDIR/putback_sim.txt
  fi
  rm -rf -- "$SIM"
  echo "DRY (not run): the end path - put_back (above), then python3 $KS > $G/kmd_after.txt; CLEANED=1; redact" \
       "$G/round_a6d; xz -k every round_*/*/ring_cfg5.txt$([ "$STEP" = B ] && echo ' and glidelog/maplog_*.txt, maplog.txt.last') (xz -t); python3 $D/defsum.py $STEP $G --glide $GLARG > $G/defsum.txt"
  echo "DRY (not run): the EXIT trap - end_hold: python3 $GB release --by \"defer124/run_step.sh $STEP pid <pid>\" when" \
       "put_back found the box as found; otherwise python3 $GB hold --by \"defer124/run_step.sh $STEP pid <pid>\"" \
       "$KEEP_MIN \"NOT PUT BACK - ...\" (the hold KEPT; exit 1)"
  echo "DRY RESULT: $([ $DRYBAD = 0 ] && echo 'every step planned and every check passed; nothing talked to the box, no hold was written' || echo 'PROBLEMS above')"
  echo "done $(date +%H:%M:%S)"
  [ $DRYBAD = 0 ] && echo "DRY RUN OK"
  exit $DRYBAD
fi
# the box as found BEFORE the step is marked clean: a signal now is reported and ignored, and an
# ending here leaves CLEANED at 0, so the EXIT trap puts the box back itself
quiet_signals
echo "== put back $(date +%H:%M:%S)"
put_back || fail=1
run_step python3 $KS > $G/kmd_after.txt 2>&1 || { echo "!!! kmd_state.py rc=$? - the kernel pair could not be read after the step"; fail=1; }
cat $G/kmd_after.txt
CLEANED=1
redact_all || fail=1
keep_rings
python3 $D/defsum.py $STEP $G --glide $GLARG > $G/defsum.txt 2>&1 \
  || { echo "!!! defsum.py: RESULT INVALID - a cell, a log, a frame, the kernel pair or DOOM 3's exe, key or guid lines are missing or wrong (the answer does not stand)"; fail=1; }
cat $G/defsum.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
