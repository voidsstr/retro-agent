#!/bin/bash
# ICD 0.1.106 PGO OUT-OF-SAMPLE step on .124 (clean-room lane, 2026-12-24): is the in-sample step's PGO+LTO
# build still faster on cells its training NEVER RAN? NOT RUN by its author and NOT armed (no READY file):
# the coordinator arms it (README.md, "Arming it"). Queue line (relative to perf_1221; documented, not added):
#     ../perf_1223/icd0106pgo_oos ../perf_1223/icd0106pgo_oos/run_step.sh
# THE ARMS - the in-sample step's (perf_1223/icd0106pgo), unchanged; when a copy is not beside this file it
# is copied in from the in-sample archive ($PGO_OOS_ARCHIVE, default ~/.retro-fleet/v5-builds/q2once-1223-full)
# only if that archive's MD5SUMS names it at the in-sample path with the md5 below; every copy is md5- and
# tag-checked before anything else runs (never committed: .gitignore):
#   A = opengl32_retail_v0.1.106-plain_8b5f1da7.dll    plain 0.1.106 (8b5f1da7...), tag [voodoo-cleanroom 0.1.106]
#   B = opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll  the in-sample PGO+LTO build (5599d4d2...), trained on
#       .124 on cells_train.json, tag [voodoo-cleanroom 0.1.106-pgo124h]
# THE CELLS (checks/mkcells_oos.py; oos_plan.txt names each one's demo in the library): six, each differing
# from every training cell in its demo, its mode or its title (mkcells_oos.py --check derives what each
# cell plays from v56k_bench's own title classes and refuses one a training cell played):
#   q2d2 Quake II demo2.dm2 1024x768x32 (demo) - q2_16 Quake II demo1.dm2 1024x768x16 (mode) - q3_640
#   Quake III four 640x480x32 (mode) - rt_640 RtCW wolfbench 640x480x16 (mode) - tsed2 TSE auto-demo0002
#   1024x768x32 (demo; never played by the bench on .124 before) - tfe TFE auto-demoMP0001 1024x768x16
#   (title: never trained). DROPPED BY THE USER 2026-12-28, before the run: d3_1024 DOOM 3 demo1 1024x768x32
#   (mode) and its rounds d3_a1 d3_b d3_a2 - DOOM 3 (with CS:S) is abandoned on the V5 6000 (README.md,
#   "Dropped by the user"; mkcells_oos.py DROPPED; oossum.py reports it as dropped, never as a failure).
#   The DOOM 3 machinery below (image_of, the guid redaction, oosbox.py key) stays: with no DOOM 3 piece it
#   never fires, and it stays tested. quake2d2 and serioussam2_d2 are
#   v56k_bench titles added for this step (scripts/benchmarks/v56k_bench.py; tests/python/test_icd0106pgo_oos.py).
# ROUNDS, A B A per group as the in-sample: main_a1 main_b main_a2 (Quake II both cells, Quake III, RtCW;
#   runs a1 a2 | b1-b4 | a3 a4), then ss_a1 ss_b ss_a2 (Serious Sam TSE + TFE; a1 | b1 b2 | a2). A warm-up before every title in every round (never counted). ONE PIECE = ONE CELL =
#   one v56k_aa_round invocation (pieces_<round>.txt; --only <cell> against the round's whole cells file,
#   whose warm-up rule load_cells checks before --only filters), --stop-on-cell-failure --no-shots: so ONE
#   LOOK before every cell, and one game image a piece (games_gone.py --mine must know it); its ICD log
#   (C:\retrogl.log) cleared before and fetched after. Quake II/III stage the arm as the game-local
#   retrogl.dll, RtCW and DOOM 3 as the system ICD (the bench, read back); Serious Sam stages nothing,
#   so before each ss round games_gone.py + boxbusy.py + restore_icd.py make the arm the SYSTEM ICD (read
#   back). ALLOW is empty: B is suffixed, so the bench's downgrade guard never compares it
#   (checks/icdpick_oos.py --list replays every stage and says so).
# ONE clean cfg 5 boot (4 chips, no AA): the first piece safe-reboots through v56k_aa_round.py (activation
#   check + PXE hold); every later invocation is --no-reboot.
# FRAMES (pgosum.py's method, oossum.py): trishot.py through xshot.py at 640x480 - Quake III x32 q3a640 (A)
#   q3b640 (B) q3a640r (A), RtCW x16 rta640 rtb640 rta640r (texmode GL_LINEAR_MIPMAP_NEAREST), the
#   FX_LOD_BIAS=1 control q3a640L q3b640L -, then Quake II 1024x768x16 (v56k_shots.py's end-of-demo1 frame
#   through q2shot.py, which keeps the game log): q2a (A) q2b (B) q2ar (A) and the control q2aL (A,
#   FX_LOD_BIAS=1). No TSE, TFE or DOOM 3 frames (README.md, "Frames"). framecmp.py prints the earlier
#   gates' comparison; oossum.py decides.
# REFUSES TO START unless: READY is here; both arms are the md5 and tag above; v56k_bench.py has the 60 s
#   DOOM 3 close and the CD-key guard (benchfeat.py); the cells and pieces files are mkcells_oos.py's plan;
#   no evidence of an earlier run is here; no other job holds .124 (deployhold.py show); no CS:S job, no
#   in-sample PGO step, no NV10 S6a step or its put-back waiter (putback_after_user.py) and no other v56k
#   bench process for .124 runs (anchored pgrep: no pattern matches this step itself); NOBODY IS USING .124:
#   boxbusy.py --wait $BB_WAIT --every $BB_EVERY (300 and 60 s: TWO idle looks in a row), then the host side
#   again; box_state.py reads system32 glide3x d2c099dc + ICD 0.1.100 aa5b20e2 there and beside Quake II
#   and III (it reads 26623b36 while the NV10 S6a step's S4 is still the system ICD: said, and refused);
#   no glide3x.dll beside a game (local_glides_oos.py); the kernel pair readable (kmd_state.py).
#   And ONE boxbusy.py look before every piece (= every cell), every system-ICD install and every picture:
#   busy or no answer stops the step, nothing more started. Right after that look the arm's DLL is
#   md5-checked again (arm_ok, its full md5): a DLL that changed after the start stops the step too.
# THE BOX GOES BACK HOWEVER THE STEP ENDS (the NV10 S6a step's put_back, its tools): games_gone.py --mine
#   <the game image of the piece or picture that may still run - MAYRUN, set as it starts, cleared when it
#   ended with 0 or games_gone.py found it gone -, else none: then EVERY game is someone else's> (wait,
#   WM_CLOSE, never forced; exit 4 = someone else's game: nothing closed, nothing written, no second try,
#   the hold KEPT), ONE boxbusy.py look (busy or no answer = as exit 4), restore_icd.py --icd 0.1.100 --want
#   aa5b20e2 --local (three tries: system32 and each game-local retrogl.dll, read back); once no game runs:
#   oosbox.py key when a DOOM 3 piece ran (v56k_bench's Doom3.ensure_key: a CANCELLED bench neither closes
#   its DOOM 3 nor checks the key after it) and oosbox.py ssdemo when a Serious Sam piece ran (the named-demo
#   copy auto-0000v56k.dem a cut-off bench leaves in Demos is removed); box_state.py (must equal
#   box_state_before.txt) and local_glides_oos.py. The end path runs it before it marks the step CLEANED,
#   the EXIT trap whenever the step ends before that. THEN THE HOLD, LAST: released BY NAME when the box
#   is as found where it matters to the next job (the ICD back, box_state.py equal, no glide3x.dll beside a
#   game) - otherwise KEPT for 720 min (deployhold's maximum) as "NOT PUT BACK ...". (A key or demo copy
#   not put back fails the step but releases: the bench checks the key before every DOOM 3 launch, and
#   its verify_mode refuses a Serious Sam run that played a leftover copy.)
# DOOM 3's "guid set to" log line (derived from the CD key) is redacted in every file of every DOOM 3 piece
#   right after it (sed, CRLF kept, read back: none left), again at the end and in the EXIT trap; oossum.py
#   fails the result on any one left. base\doomkey is never read, printed or kept by this step.
# SIGNALS: INT/TERM/HUP/USR1/USR2/ALRM stop the running step with SIGINT first (v56k_aa_round.py runs its
#   finally block: the Diag read and the kernel's ring; v56k_bench.py has none for a cancel and leaves its
#   game running for put_back), then put the box back.
# THE END: put_back, kmd_state.py again (kmd_after.txt), every ring kept as ring_cfg5.txt.xz (xz -k, tested;
#   the plain ring is .gitignored), oossum.py (RESULT: VALID/INVALID; PROBLEMS void it, ANSWER NOTES are the
#   answer). About 1 h 44 min (README.md, "Time"); the hold is 300 min (one cell a piece: hold_min gives
#   every piece 300), refreshed before every step. Exit 1 when a step did not finish, the box was not put
#   back as found, or oossum.py says RESULT: INVALID; a B that is slower, unconfirmed or draws another
#   frame is the answer.
# DRY_RUN=1 (checks/dryrun.sh: HOME an empty scratch folder, so no real hold is read or written): NO BOX
#   CONTACT. Every piece planned through v56k_aa_round.py --dry-run and every stage's ICD choice and
#   downgrade guard replayed (checks/icdpick_oos.py), all under ../icd0106/checks/guard.py; the selftests
#   of games_gone.py, boxbusy.py, q2shot.py and oosbox.py; oossum.py on checks/mksyn_oos.py's synthetic sets
#   (good: VALID; faults: 8 problems, 2 notes, INVALID; answers: 5 notes, one CONFIRMED and one
#   unconfirmed gain, a cell whose A runs are all equal and B one resolution unit above them reads
#   "within", and DOOM 3 reads "DROPPED by the user"); the redaction on a planted log; end_hold both ways through the real gatebox.py and
#   deployhold.py against a scratch hold folder; put_back's decisions on stub tools (python3 itself a shim
#   that refuses anything else); the preflight's host-side checks run for real and only REPORTED. It ends
#   "DRY RUN OK" only when every check passed (dryrun/ beside it holds the plans; its stdout is dryrun.txt).
set -u
SELF=$(readlink -f "$0")   # this file, before the cd below (bash -n in the dry run)
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
exec 7>&1 8>&2   # the step's own output: a trap writes here, whatever the interrupted step's redirection
export PYTHONDONTWRITEBYTECODE=1   # no __pycache__ beside any script this step runs
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo_oos
EV=voodoo-cleanroom/vcr-kmd/evidence
IS=$EV/perf_1223/icd0106pgo
DA=$PWD/$E/opengl32_retail_v0.1.106-plain_8b5f1da7.dll
DB=$PWD/$E/opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll
A_MD5=8b5f1da7c7a72098219d5c37441ffd48 A_TAG=0.1.106
B_MD5=5599d4d24d7e7fbc561f6a105bb03372 B_TAG=0.1.106-pgo124h
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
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
LG=$E/local_glides_oos.py
KS=$E/kmd_state.py
OB=$E/oosbox.py
Q2S=$E/q2shot.py
BB=scripts/fleet/boxbusy.py
HOST=192.168.1.124
ICDW=aa5b20e2 SYSG=d2c099dc
CELL_MIN=40          # v56k_aa_round --cell-timeout, in minutes (the longest cell, TSE 1024x768, takes ~4)
HOLD_MIN=300         # the step's autodeploy hold; a piece gets more when its cells' timeouts need it (hold_min)
KEEP_MIN=720         # the hold KEPT when put_back left the box not as found: deployhold.MAX_MINUTES (12 h)
GBHDIR=""            # gatebox.py --hold-dir for the hold's end; empty = deployhold's own folder (the dry run's
                     # check of end_hold points it at a scratch folder)
KEEP_HOLD=0          # set by put_back: 1 = the box is NOT as found where it matters to the next job
HOLDBY="icd0106pgo_oos/run_step.sh pid $$"
HOLDWHY="ICD 0.1.106 PGO out-of-sample step (perf_1223/icd0106pgo_oos/run_step.sh)"
# the rounds in run order, round:arm - checks/mkcells_oos.py's ORDER (tests/python/test_icd0106pgo_oos.py)
# (d3_a1 d3_b d3_a2 were dropped by the user on 2026-12-28, before the run: README.md, "Dropped by the user")
ROUNDS="main_a1:A main_b:B main_a2:A ss_a1:A ss_b:B ss_a2:A"
ALLOW=""             # the steps v56k_bench's downgrade guard would refuse: none (icdpick_oos.py --list)
DRY=${DRY_RUN:-0}
STOP_WAIT=${GATE_STOP_WAIT:-180}
RETRY_WAIT=${GATE_RETRY_WAIT:-60}
ARCH=${PGO_OOS_ARCHIVE:-$HOME/.retro-fleet/v5-builds/q2once-1223-full}
MINE=""              # the game image the running (or last) piece or picture starts: games_gone.py --mine takes it
MAYRUN=0             # 1 while a game the STEP started may still run: set as a piece or picture starts, cleared when
                     # that ended with 0 (the bench and trishot.py close their own game) or games_gone.py found it
                     # gone. While it is 0 every game on the box is someone else's (an image name is all
                     # games_gone.py sees: the step never learns the bench's pid)
D3RAN=0 SSRAN=0      # a DOOM 3 / Serious Sam piece started: put_back checks the CD key / the named-demo copy
mine() {             # what games_gone.py --mine takes now
  if [ "$MAYRUN" = 1 ] && [ -n "$MINE" ]; then echo "$MINE"; else echo none; fi
}
arm_dll() { case $1 in A) echo "$DA";; B) echo "$DB";; esac; }
arm_md8() { case $1 in A) echo "${A_MD5:0:8}";; B) echo "${B_MD5:0:8}";; esac; }
arm_ok() {   # arm_ok <arm> <before what>: the arm's DLL is still the file arm_in checked at the start (its full
             # md5), right before the step stages or installs it; any other file (or none) stops the step
  local dll want got
  case $1 in
    A) want=$A_MD5;;
    B) want=$B_MD5;;
    *) stop "before $2 arm '$1' is neither A nor B"; return 1;;
  esac
  dll=$(arm_dll $1)
  got=$( { md5sum < "$dll"; } 2> /dev/null | cut -c1-32)
  [ "$got" = "$want" ] && return 0
  stop "before $2 arm $1's DLL $(basename "$dll") is ${got:-unreadable}, not $want - it is not the file the step checked at its start"
  return 1
}
image_of() {         # image_of <cell>: the one game image a piece of that cell starts (mkcells_oos.py IMAGE)
  case $1 in
    q2d2_*|q2_16_*) echo quake2.exe;;
    q3_640_*) echo quake3.exe;;
    rt_640_*) echo wolfmp.exe;;
    tsed2_*|tfe_*) echo serioussam.exe;;
    d3_1024_*) echo doom3.exe;;
    *) echo "?";;
  esac
}

if [ "$DRY" != 1 ] && [ ! -f $E/READY ]; then
  echo "!!! $E/READY is missing: the step is not armed (README.md, \"Arming it\") - not run"
  exit 1
fi
arm_in() {   # arm_in <dll> <full md5> <tag>: the arm beside this file - copied in from the in-sample archive when
             # absent (only a file its MD5SUMS names at the in-sample path with this md5), then md5- and tag-checked
  local dll=$1 want=$2 tag=$3 name src got
  name=$(basename "$dll")
  if [ ! -f "$dll" ]; then
    src=$ARCH/$IS/$name
    if [ -f "$ARCH/MD5SUMS" ] && grep -q -x -F "$want  $IS/$name" "$ARCH/MD5SUMS" && [ -f "$src" ] \
       && [ "$(md5sum < "$src" | cut -c1-32)" = "$want" ]; then
      if cp -- "$src" "$dll.part" && mv -- "$dll.part" "$dll"; then
        echo "copied in: $name from $ARCH ($IS/$name, md5 $want - its MD5SUMS line)"
      else
        rm -f -- "$dll.part"
        echo "!!! $name could not be copied in from $ARCH - not run"; exit 1
      fi
    else
      echo "!!! $dll is missing, and $ARCH holds no copy its MD5SUMS names as \"$want  $IS/$name\" - not run"
      exit 1
    fi
  fi
  got=$(md5sum < "$dll" | cut -c1-32)
  [ "$got" = "$want" ] || { echo "!!! $dll is $got, not $want - not run"; exit 1; }
  grep -a -q -F "[voodoo-cleanroom $tag]" "$dll" || { echo "!!! $dll does not name [voodoo-cleanroom $tag] - not run"; exit 1; }
}
arm_in "$DA" $A_MD5 $A_TAG
arm_in "$DB" $B_MD5 $B_TAG
[ -f "$D100" ] || { echo "!!! $D100 is missing - not run"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = $ICDW ] || { echo "!!! $D100 is not $ICDW - not run"; exit 1; }
for f in $TS $XSHOT $FC $UG/icdlog.py $TG/box_state.py $RESTORE $GB $GG $GUARD $BF $LG $KS $OB $Q2S \
         $E/oossum.py $E/checks/mkcells_oos.py $E/checks/icdpick_oos.py $E/checks/mksyn_oos.py $IS/pgosum.py \
         $IS/cells_train.json scripts/benchmarks/v56k_aa_round.py scripts/benchmarks/v56k_bench.py \
         scripts/benchmarks/v56k_shots.py scripts/fleet/deployhold.py $BB; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
command -v xz > /dev/null || { echo "!!! xz is missing here (the kernel rings are kept xz-compressed) - not run"; exit 1; }
python3 -c "import numpy, PIL" 2> /dev/null \
  || { echo "!!! python3 cannot import numpy and PIL here (oossum.py compares the frames with them) - not run"; exit 1; }
G0=; [ "$DRY" = 1 ] && G0=$GUARD     # a dry run runs these two checks under the guard too
python3 $G0 $E/checks/mkcells_oos.py --check > /dev/null 2>&1 \
  || { python3 $G0 $E/checks/mkcells_oos.py --check; echo "!!! the cells/pieces files are not mkcells_oos.py's plan - not run"; exit 1; }
python3 $G0 $BF \
  || { echo "!!! scripts/benchmarks/v56k_bench.py has no 60 s DOOM 3 close or no CD-key guard - not run"; exit 1; }
LEFT=""
for x in $E/round_* $E/shots $E/shots_q2 $E/icdlog_*.log $E/trishot_*.log $E/alive.txt $E/boxbusy.txt \
         $E/box_state_*.txt $E/local_glides_*.txt $E/kmd_*.txt $E/oosbox_*.txt $E/framecmp.txt $E/oossum.txt \
         $E/preflight.txt; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
if [ -n "$LEFT" ] && [ "$DRY" != 1 ]; then
  echo "!!! evidence of an earlier run of this step is here - move it aside (it is evidence) - not run:$LEFT"
  exit 1
fi
[ -n "$LEFT" ] && echo "DRY: a real run would REFUSE now - an earlier run's evidence is here:$LEFT"
echo "start $(date +%H:%M:%S)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"
echo "A = $(basename $DA) ($A_TAG), B = $(basename $DB) ($B_TAG); put back at the end: $(basename $D100) ($ICDW)"

DRYBAD=0
if [ "$DRY" = 1 ]; then
  DRYDIR=$PWD/$E/dryrun
  case "$DRYDIR" in "$PWD/$E/dryrun") rm -rf -- "$DRYDIR";; esac
  mkdir -p "$DRYDIR" || exit 1
  : > $DRYDIR/steps.txt
  echo "DRY: plans and selftest output in $DRYDIR (HOME=$HOME: deployhold.py and gatebox.py read and write holds under it)"
fi

# ---- preflight: nothing else on .124 - the hold files and this host's processes, then TWO read-only looks
# at the box in a row (boxbusy.py --wait: a PROCLIST + a WINLIST each), then the host side again ----
BB_WAIT=${BOXBUSY_WAIT:-300}
BB_EVERY=${BOXBUSY_EVERY:-60}
host_jobs() {   # the hold files and this host's processes: prints what has .124; returns 1 when anything does
  local why=0 out pat pids
  out=$(python3 scripts/fleet/deployhold.py show $HOST 2>&1) || { echo "  deployhold.py show failed: $out"; why=1; }
  echo "  deployhold: $out"
  case "$out" in *"held by"*) echo "  !!! another job holds .124"; why=1;; esac
  # anchored patterns: each needs the interpreter first, so none matches its own pgrep, this step's bash
  # (icd0106pgo_oos/run_step.sh is not icd0106pgo/run_step.sh) or a subshell of it
  for pat in '^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?css_fs/css_fs_ab\.py( |$)' \
             '^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?css_fs/census_run\.py( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icd0106pgo/run_step\.sh( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icdnv10s6a/run_step\.sh( |$)' \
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
  [ $why = 0 ] && echo "  no other job on .124: no hold, no CS:S job, no PGO or S6a step, no S6a waiter, no v56k bench" \
    "for .124$([ "$DRY" = 1 ] && echo ' (nobody at the box: not asked in a dry run)' || echo ', nobody using the box (boxbusy.py: two idle looks in a row)')"
  return $why
}
# a refusal before the hold changed nothing on the box: it says why here (in this launch's dated
# run_step_<date>.log) and leaves no file behind, so the next attempt is not refused as "an earlier
# run's evidence"
refuse() {
  echo "!!! $1 - not run"
  rm -f $E/preflight.txt $E/box_state_before.txt $E/local_glides_before.txt $E/kmd_before.txt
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
  pf=$(preflight 2>&1) || { echo "$pf"; refuse ".124 is not free for this step"; }
  echo "$pf" | tee $E/preflight.txt
fi

# ---- the box as found: the state the step expects, or not run ----
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $TG/box_state.py > $E/box_state_before.txt (glide3x $SYSG, ICD $ICDW in system32 and" \
       "beside Quake II and III, no glide3x.dll beside DOOM 3 / Quake II / III; any difference: not run - S4 26623b36" \
       "as the system ICD is named: the NV10 S6a step's put-back has not run)"
  echo "DRY (not run): python3 $LG > $E/local_glides_before.txt (no glide3x.dll beside any game the step runs, or not run)"
  echo "DRY (not run): python3 $KS > $E/kmd_before.txt (vcrdd.dll and vcrmp.sys md5 and size; unreadable: not run)"
else
  if ! python3 $TG/box_state.py > $E/box_state_before.txt 2>&1; then
    cat $E/box_state_before.txt
    grep -q -F 'retroicd.dll: 26623b36 ' $E/box_state_before.txt \
      && echo "!!! the system ICD is S4 (26623b36), the NV10 S6a step's arm: that step's put-back has not run" \
              "(its waiter putback_after_user.py, or a person: README.md, \"Before it runs\")"
    refuse ".124 is not glide3x $SYSG + ICD 0.1.100 $ICDW (box_state.py)"
  fi
  cat $E/box_state_before.txt
  python3 $LG > $E/local_glides_before.txt 2>&1 \
    || { cat $E/local_glides_before.txt; refuse "a glide3x.dll is already beside a game"; }
  cat $E/local_glides_before.txt
  python3 $KS > $E/kmd_before.txt 2>&1 || { cat $E/kmd_before.txt; refuse "the kernel pair (vcrdd.dll, vcrmp.sys) could not be read"; }
  cat $E/kmd_before.txt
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
redact_all() {   # every DOOM 3 round's files and DOOM 3 pieces' ICD logs
  local x d=()
  for x in $E/round_d3_* $E/icdlog_d3_*.log; do [ -e "$x" ] && d+=("$x"); done
  [ ${#d[@]} = 0 ] && return 0
  redact "${d[@]}"
}
keep_rings() {   # every kernel ring a piece saved, kept xz-compressed beside itself (the plain ring is .gitignored)
  local r
  for r in $E/round_*/*/ring_cfg5.txt; do
    [ -f "$r" ] || continue
    [ -f "$r.xz" ] && continue
    { xz -k -- "$r" && xz -t -- "$r.xz"; } || echo "!!! $r could not be kept as $r.xz (the plain ring stays)"
  done
}
put_back() {    # no game the step started holding the ICD and nobody at the box, 0.1.100 back everywhere, the CD key
                # and the demo copy when those games ran, the box read; 0 = as found. KEEP_HOLD=1 when what is not
                # as found matters to the next job
  local bad=0 i g gone=0 inuse=0 b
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
  # the CD key and Serious Sam's named-demo copy, once no game runs: a cancelled v56k_bench (SIGINT) reaches
  # neither its DOOM 3 key check after the close nor its Serious Sam cleanup()
  local what file
  for what in key ssdemo; do
    case $what in
      key) [ "$D3RAN" = 1 ] || continue;;
      ssdemo) [ "$SSRAN" = 1 ] || continue;;
    esac
    file=$E/oosbox_$what.txt
    if [ $inuse = 1 ]; then
      echo "!!! oosbox.py $what NOT run: someone else is using .124, and nothing is written to the box under them -" \
           "python3 $OB $what once they are done"; bad=1
    elif [ $gone = 1 ]; then
      run_step python3 $OB $what > $file 2>&1 \
        || { echo "!!! oosbox.py $what rc=$? - $([ $what = key ] && echo "base\\doomkey is not known to be intact (a DOOM 3 bench cell checks it again before its launch, and refuses one it cannot put back)" \
             || echo "a Serious Sam named-demo copy may be left in Demos (the bench's verify_mode refuses a run that plays it)")"; bad=1; }
      sed 's/^/  /' $file
    else
      echo "!!! oosbox.py $what NOT run: games_gone.py did not find the step's games gone (rc $g) -" \
           "python3 $OB $what once they are closed"; bad=1
    fi
  done
  run_step python3 $TG/box_state.py > $E/box_state_after.txt 2>&1 || { echo "!!! .124 is NOT as the step found it"; bad=1 KEEP_HOLD=1; }
  cat $E/box_state_after.txt
  if [ -f $E/box_state_before.txt ] && ! cmp -s $E/box_state_before.txt $E/box_state_after.txt; then
    echo "!!! box_state_after.txt differs from box_state_before.txt"; bad=1 KEEP_HOLD=1
  fi
  run_step python3 $LG > $E/local_glides_after.txt 2>&1 || { echo "!!! a glide3x.dll is left beside a game"; bad=1 KEEP_HOLD=1; }
  cat $E/local_glides_after.txt
  return $bad
}
end_hold() {    # the step's hold at its end: released by name - or KEPT, when put_back left the box not as found
  local rc
  if [ "$KEEP_HOLD" = 1 ]; then
    run_step python3 $G0 $GB ${GBHDIR:+--hold-dir "$GBHDIR"} hold --by "$HOLDBY" $KEEP_MIN \
      "NOT PUT BACK - arm A or B may still be the ICD: $HOLDWHY - see its run_step log"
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
                  # selftest folders and the scratch hold folder end_hold's check used
  [ -n "${DRYDIR:-}" ] || return 0
  rm -rf -- "$DRYDIR"/round_* "$DRYDIR"/syn_* "$DRYDIR/holds" "$DRYDIR/q2shot_selftest" "$DRYDIR/putback_sim" \
            "$DRYDIR/redact"
}
if [ "$DRY" = 1 ]; then
  trap dry_cleanup EXIT
  echo "DRY (not run): python3 $GB hold --by \"icd0106pgo_oos/run_step.sh pid <pid>\" $HOLD_MIN \"$HOLDWHY\"" \
       "(refreshed before every step; exit 3 = another job's hold is live: not run) + traps: EXIT puts the box back" \
       "unless the end path did (games_gone.py --mine <the step's game while it may run, else none>; boxbusy.py;" \
       "restore_icd.py --icd $(basename $D100) --want $ICDW --local, three tries; oosbox.py key / ssdemo when DOOM 3 /" \
       "Serious Sam ran; box_state.py = before; local_glides_oos.py), redacts DOOM 3's guid lines, keeps the rings" \
       "as .xz, then releases the hold by name - or KEEPS it for $KEEP_MIN min (NOT PUT BACK) when the ICD," \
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
    grep "!!!" "$plan" | head -3 | sed 's/^/    /'
  else
    echo "DRY $what: ok${want:+ - $n bench run(s) = $want cell(s)}, nothing left the process"
  fi
}
fetch() {   # fetch <local log>: C:\retrogl.log now, never an older copy left from an earlier run
  rm -f "$1"
  run_step python3 $UG/icdlog.py fetch "$1" > /dev/null 2>&1 || echo "!!! icdlog fetch $(basename "$1")"
  [ -f "$1" ] && echo "  $(basename "$1"): $(grep -a -c 'DllMain PROCESS_ATTACH' "$1") process(es)," \
    "$(wc -l < "$1") lines, $(grep -a -c 'lodbias:' "$1") 'lodbias:' line(s)"
}
probe() {   # probe <after what>: does the agent answer, and does the board still bring Glide up?
  local rc=0 last
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $GB alive >> $E/alive.txt (exit 1 = agent gone or board wedged: the step stops)"
    return 0
  fi
  run_step python3 $GB alive > $E/alive_now.txt 2>&1 || rc=$?
  { echo "== after $1 $(date +%H:%M:%S) (exit $rc)"; cat $E/alive_now.txt; } >> $E/alive.txt
  last=$(tail -1 $E/alive_now.txt)
  rm -f $E/alive_now.txt
  echo "  $last"
  case $rc in
    0) ;;
    2) echo "!!! after $1 the board's health could not be determined - going on, as the bench does" ;;
    *) stop "after $1: $last" ;;
  esac
}
look() {   # look <before what>: ONE boxbusy.py look before the step starts something on the box; not idle stops it
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $BB $HOST >> $E/boxbusy.txt (before $1: exit 0 = nobody is using .124; 1 = a person" \
         "or another job is - named -, 2 = .124 could not be asked: both stop the step, nothing more is started)"
    return 0
  fi
  local rc=0
  run_step python3 $BB $HOST > $E/boxbusy_now.txt 2>&1 || rc=$?
  { echo "== before $1 $(date +%H:%M:%S) (exit $rc)"; cat $E/boxbusy_now.txt; } >> $E/boxbusy.txt
  sed 's/^/  boxbusy: /' $E/boxbusy_now.txt
  rm -f $E/boxbusy_now.txt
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
sysicd() {   # sysicd <round> <arm>: Serious Sam stages no ICD - the arm goes in as the SYSTEM ICD first, read back
  local rnd=$1 arm=$2 dll md8
  dll=$(arm_dll $arm) md8=$(arm_md8 $arm)
  echo "== the system ICD for round $rnd $(date +%H:%M:%S): arm $arm ($(basename $dll), $md8)"
  if [ "$DRY" = 1 ]; then
    gone "the previous piece, before the system ICD for round $rnd"
    look "the system ICD for round $rnd"
    arm_ok $arm "the system ICD for round $rnd" || return 1
    echo "DRY (not run): python3 $RESTORE --icd $(basename $dll) --want $md8 (system32\\retroicd.dll only; read back;" \
         "it refuses while a game that loads the ICD runs)"
    return 0
  fi
  refresh "the system ICD for round $rnd" || return 1
  gone "the previous piece, before the system ICD for round $rnd" || return 1
  look "the system ICD for round $rnd" || return 1
  arm_ok $arm "the system ICD for round $rnd" || return 1
  run_step python3 $RESTORE --icd $dll --want $md8 || { echo "!!! restore_icd.py rc=$? - arm $arm is not the system ICD"; return 1; }
}
piece() {   # piece <round> <arm> <piece> <cells> [--no-reboot]: ONE v56k_aa_round invocation, its ICD log
  local rnd=$1 arm=$2 pc=$3 cells=$4 nr=${5:-} rc=0 n hm img dll c
  dll=$(arm_dll $arm)
  n=$(awk -F, '{print NF}' <<< "$cells")
  hm=$(hold_min $n)
  img=$(image_of ${cells%%,*})
  for c in ${cells//,/ }; do
    [ "$(image_of $c)" = "$img" ] || { echo "!!! piece $rnd/$pc: cell $c is not a $img cell - one game image a piece"; return 1; }
  done
  [ "$img" = "?" ] && { echo "!!! piece $rnd/$pc: no known game image for cell ${cells%%,*}"; return 1; }
  echo "== piece $rnd/$pc $(date +%H:%M:%S): arm $arm, $n cell(s) ($cells), $img, hold $hm min${nr:+, $nr}$([ -z "$nr" ] && echo ' - safe-reboots first (cfg 5, the one clean boot)')"
  if [ "$DRY" = 1 ]; then
    echo "$rnd/$pc" >> $DRYDIR/steps.txt
    look "piece $rnd/$pc"
    arm_ok $arm "piece $rnd/$pc" || return 1
    echo "DRY (not run): python3 $UG/icdlog.py clear"
    env V56K_CLEANROOM_ICD=$dll python3 $GUARD $E/checks/icdpick_oos.py $rnd/$pc $arm > $DRYDIR/$rnd.$pc.pick 2>&1
    rc=$?
    dry_check "$rnd/$pc ICD choice and downgrade guard" $DRYDIR/$rnd.$pc.pick $rc
    V56K_CLEANROOM_ICD=$dll python3 $GUARD scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
      --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_$rnd.json \
      --only $cells --outdir $DRYDIR/round_$rnd/$pc --dry-run > $DRYDIR/round_$rnd.$pc.plan 2>&1
    rc=$?
    dry_check "round_$rnd/$pc plan (hold $hm min${nr:+, $nr})" $DRYDIR/round_$rnd.$pc.plan $rc $n
    echo "DRY (not run): MINE=$img MAYRUN=1; V56K_CLEANROOM_ICD=$(basename $dll) python3 scripts/benchmarks/v56k_aa_round.py" \
         "--host $HOST --cfg 5 $nr${nr:+ }--stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60))" \
         "--cells-file $E/cells_$rnd.json --only $cells --outdir $E/round_$rnd/$pc > $E/round_$rnd/$pc.log 2>&1, which runs:"
    grep "v56k_bench.py --host $HOST " $DRYDIR/round_$rnd.$pc.plan | sed "s|$DRYDIR/round_$rnd|$E/round_$rnd|; s|^ *|      |" | cut -c1-300
    [ -z "$nr" ] && echo "    which first: holds the box (its own name, another job's hold left alone), runs" \
                         "scripts/fleet/safe-reboot.py $HOST (activation check + PXE hold; refused = exit 2), waits" \
                         "for a PING, settles, waits out a GAMESYNC, reads Diag, refuses on a running Glide game or" \
                         "a live AA session; cfg 5 arms nothing"
    [ $img = doom3.exe ] && echo "DRY (not run): redact $E/round_$rnd (every 'guid set to' line; read back: none left)"
    echo "DRY (not run): python3 $UG/icdlog.py fetch $E/icdlog_${rnd}_$pc.log$([ $img = doom3.exe ] && echo ', then redact it')"
    return 0
  fi
  refresh "piece $rnd/$pc" $hm || return 1
  look "piece $rnd/$pc" || return 1
  arm_ok $arm "piece $rnd/$pc" || return 1
  run_step python3 $UG/icdlog.py clear > /dev/null 2>&1 || echo "!!! icdlog clear ($rnd/$pc)"
  mkdir -p $E/round_$rnd
  case $img in doom3.exe) D3RAN=1;; serioussam.exe) SSRAN=1;; esac
  MINE=$img MAYRUN=1      # the bench starts $img: until the piece ends with 0, an $img on the box may be the step's
  run_step V56K_CLEANROOM_ICD=$dll python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
    --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_$rnd.json \
    --only $cells --outdir $E/round_$rnd/$pc > $E/round_$rnd/$pc.log 2>&1 || { rc=$?; echo "!!! piece $rnd/$pc rc=$rc"; }
  [ $rc = 0 ] && MAYRUN=0       # every cell ran whole: the bench closed its game (graceful_kill) before it returned
  if [ $img = doom3.exe ]; then
    redact $E/round_$rnd || fail=1
  fi
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT|safe-reboot|agent back" $E/round_$rnd/$pc.log | cut -c1-220
  fetch $E/icdlog_${rnd}_$pc.log
  if [ $img = doom3.exe ] && [ -f $E/icdlog_${rnd}_$pc.log ]; then
    redact $E/icdlog_${rnd}_$pc.log || fail=1
  fi
  return $rc
}
round() {   # round <name> <arm> [--no-reboot]: its pieces in order (pieces_<name>.txt); the first failed piece ends it
  local rnd=$1 arm=$2 nr=${3:-} line pc pr cells i=0
  local -a pieces
  mapfile -t pieces < $E/pieces_$rnd.txt
  echo "== round_$rnd $(date +%H:%M:%S): arm $arm, V56K_CLEANROOM_ICD=$(basename $(arm_dll $arm)) ($(arm_md8 $arm))," \
       "${#pieces[@]} piece(s)"
  for line in "${pieces[@]}"; do
    read -r pc pr cells <<< "$line"
    if [ $i = 0 ]; then
      case $rnd in ss_*) sysicd $rnd $arm || return 1;; esac
    fi
    piece $rnd $arm $pc $cells $nr || return 1
    nr=--no-reboot          # the step reboots before its first piece only
    i=$((i + 1))
  done
  return 0
}
shot() {   # shot <label> <arm> <title> <depth> [trishot args...]: one frozen 640x480 frame, with its own ICD log
  local label=$1 arm=$2 title=$3 depth=$4 rc=0 dll img; shift 4
  [ $ok = 1 ] || return 0
  dll=$(arm_dll $arm)
  case $title in quake3) img=quake3.exe;; rtcw) img=wolfmp.exe;; *) stop "shot $label: unknown title $title"; return 1;; esac
  echo "== shot $label $(date +%H:%M:%S): arm $arm $title 640x480x$depth $*"
  if [ "$DRY" = 1 ]; then
    echo "shot:$label" >> $DRYDIR/steps.txt
    look "shot $label"
    arm_ok $arm "shot $label" || return 1
    env V56K_CLEANROOM_ICD=$dll python3 $GUARD $E/checks/icdpick_oos.py shot:$label $arm $title > $DRYDIR/shot_$label.pick 2>&1
    rc=$?
    dry_check "shot $label ICD choice and downgrade guard" $DRYDIR/shot_$label.pick $rc
    echo "DRY (not run): icdlog clear; MINE=$img MAYRUN=1; V56K_CLEANROOM_ICD=$(basename $dll) TRISHOT_DIR=$E/shots" \
         "python3 xshot.py trishot.py $label --title $title --res 640x480 --depth $depth $*${*:+ }--lane retrogl --at 300" \
         "> $E/trishot_$label.log; icdlog fetch $E/icdlog_shot_$label.log"
    MINE=$img gone "shot $label"
    probe "shot $label"
    return 0
  fi
  refresh "shot $label" || return 1
  look "shot $label" || return 1
  arm_ok $arm "shot $label" || return 1
  rm -rf "$E/shots/$label"
  run_step python3 $UG/icdlog.py clear > /dev/null 2>&1 || echo "!!! icdlog clear (shot $label)"
  MINE=$img MAYRUN=1
  run_step V56K_CLEANROOM_ICD=$dll TRISHOT_DIR=$PWD/$E/shots python3 $XSHOT $TS $label --title $title --res 640x480 \
    --depth $depth "$@" --lane retrogl --at 300 > $E/trishot_$label.log 2>&1 || { rc=$?; echo "!!! trishot $label rc=$rc"; }
  [ $rc = 0 ] && MAYRUN=0      # trishot.py closes its game (graceful_kill) in its finally block
  grep -hE "^still:|Traceback|Error" $E/trishot_$label.log | head -3
  fetch $E/icdlog_shot_$label.log
  gone "shot $label" || return 1
  probe "shot $label"
  return 0
}
q2shot() {   # q2shot <label> <arm> [v56k_shots args...]: ONE Quake II 1024x768x16 frame (q2shot.py), its ICD log
  local label=$1 arm=$2 rc=0 dll; shift 2
  [ $ok = 1 ] || return 0
  dll=$(arm_dll $arm)
  echo "== q2shot $label $(date +%H:%M:%S): arm $arm quake2 1024x768x16 $*"
  if [ "$DRY" = 1 ]; then
    echo "q2shot:$label" >> $DRYDIR/steps.txt
    look "q2shot $label"
    arm_ok $arm "q2shot $label" || return 1
    env V56K_CLEANROOM_ICD=$dll python3 $GUARD $E/checks/icdpick_oos.py q2shot:$label $arm > $DRYDIR/q2shot_$label.pick 2>&1
    rc=$?
    dry_check "q2shot $label ICD choice and downgrade guard" $DRYDIR/q2shot_$label.pick $rc
    echo "DRY (not run): icdlog clear; MINE=quake2.exe MAYRUN=1; V56K_CLEANROOM_ICD=$(basename $dll) python3 $Q2S --host $HOST" \
         "--configs 5 --games quake2 --res 1024x768 --depth 16 --no-reboot --stack retrogl $*${*:+ }--outdir" \
         "$E/shots_q2/$label > $E/shots_q2/$label.log (one capture of one wanted); icdlog fetch $E/icdlog_shot_$label.log"
    MINE=quake2.exe gone "q2shot $label"
    probe "q2shot $label"
    return 0
  fi
  refresh "q2shot $label" || return 1
  look "q2shot $label" || return 1
  arm_ok $arm "q2shot $label" || return 1
  rm -rf "$E/shots_q2/$label"
  mkdir -p $E/shots_q2
  run_step python3 $UG/icdlog.py clear > /dev/null 2>&1 || echo "!!! icdlog clear (q2shot $label)"
  MINE=quake2.exe MAYRUN=1
  run_step V56K_CLEANROOM_ICD=$dll python3 $Q2S --host $HOST --configs 5 --games quake2 --res 1024x768 --depth 16 \
    --no-reboot --stack retrogl "$@" --outdir $E/shots_q2/$label > $E/shots_q2/$label.log 2>&1 \
    || { rc=$?; echo "!!! q2shot $label rc=$rc"; }
  [ $rc = 0 ] && MAYRUN=0      # v56k_shots closes its game (graceful_kill) after every capture
  grep -q -F "] 1 capture(s) of 1 attempted" $E/shots_q2/$label.log \
    || echo "!!! q2shot $label: not one capture of one attempted (shots_q2/$label.log)"
  grep -hE "capture\(s\) of|FAILED|Traceback|WEDGED|skipping|stopping|not our ICD" $E/shots_q2/$label.log | cut -c1-220
  fetch $E/icdlog_shot_$label.log
  gone "q2shot $label" || return 1
  probe "q2shot $label"
  return 0
}

# ---- the rounds: A B A per group, ONE clean cfg 5 boot (the first piece's) ----
nr=""          # the first piece safe-reboots; every later one is --no-reboot
for step in $ROUNDS; do
  [ $ok = 1 ] || break
  rnd=${step%:*} arm=${step#*:}
  round $rnd $arm $nr || stop "round $rnd did not finish"
  nr=--no-reboot
done

# ---- the frames: Quake III and RtCW at 640x480 (trishot.py), Quake II 1024x768x16 (q2shot.py) ----
if [ $ok = 1 ]; then
  RT="--texmode GL_LINEAR_MIPMAP_NEAREST"
  shot q3a640 A quake3 32
  shot q3b640 B quake3 32
  shot q3a640r A quake3 32
  shot rta640 A rtcw 16 $RT
  shot rtb640 B rtcw 16 $RT
  shot rta640r A rtcw 16 $RT
  shot q3a640L A quake3 32 --env FX_LOD_BIAS=1
  shot q3b640L B quake3 32 --env FX_LOD_BIAS=1
  q2shot q2a A
  q2shot q2b B
  q2shot q2ar A
  q2shot q2aL A --env FX_LOD_BIAS=1
fi
# the earlier gates' frame comparison, for continuity; oossum.py decides
PAIRS="q3a640 q3b640  q3a640 q3a640r  rta640 rtb640  rta640 rta640r  q3a640 q3a640L  q3a640L q3b640L"
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $FC $E/shots $PAIRS > $E/framecmp.txt"
elif [ $ok = 1 ]; then
  python3 $FC $E/shots $PAIRS > $E/framecmp.txt 2>&1 || echo "!!! framecmp rc=$? (oossum.py judges the frames)"
  cat $E/framecmp.txt
fi

if [ "$DRY" = 1 ]; then
  echo "== the dry run's own checks $(date +%H:%M:%S)"
  [ $ok = 1 ] || { echo "!!! DRY: the plan stopped early (above)"; DRYBAD=1; }
  python3 $GUARD $E/checks/icdpick_oos.py --list > $DRYDIR/icdpick_list.txt 2>&1
  rc=$?
  if [ $rc = 0 ] && grep -q "^ICD PICK: ok" $DRYDIR/icdpick_list.txt \
     && diff <(awk '$2 ~ /^[AB]:?$/ {print $1}' $DRYDIR/icdpick_list.txt) $DRYDIR/steps.txt > /dev/null \
     && [ "$(grep -c 'NEEDS' $DRYDIR/icdpick_list.txt)" = 0 ] && [ -z "$ALLOW" ]; then
    echo "DRY: the step's $(wc -l < $DRYDIR/steps.txt) steps are icdpick_oos.py --list's plan in its order, none needs" \
         "the downgrade allow (ALLOW is empty), and the bench checks the build that drew (ICD PICK: ok)"
  else
    echo "!!! DRY: the step's steps or ALLOW differ from icdpick_oos.py --list (rc $rc):"; DRYBAD=1
    diff <(awk '$2 ~ /^[AB]:?$/ {print $1}' $DRYDIR/icdpick_list.txt) $DRYDIR/steps.txt | head -5 | sed 's/^/    /'
  fi
  V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$DA python3 $GUARD $E/checks/icdpick_oos.py ss_a2/tsed2_warm A \
    > $DRYDIR/icdpick_allow.txt 2>&1
  rc=$?
  if [ $rc = 1 ] && grep -q "V56K_ALLOW_ICD_DOWNGRADE=1 is set but no stage needs it" $DRYDIR/icdpick_allow.txt; then
    echo "DRY icdpick_oos.py refuses V56K_ALLOW_ICD_DOWNGRADE=1 where no stage needs it (the guard stays on): ok"
  else
    echo "!!! DRY icdpick_oos.py with V56K_ALLOW_ICD_DOWNGRADE=1: rc $rc, not the refusal"; DRYBAD=1
  fi
  V56K_CLEANROOM_ICD=$DA python3 $GUARD $E/checks/icdpick_oos.py main_b/q2d2_warm B > $DRYDIR/icdpick_wrongarm.txt 2>&1
  rc=$?
  if [ $rc = 1 ] && grep -q "want arm B" $DRYDIR/icdpick_wrongarm.txt; then
    echo "DRY icdpick_oos.py refuses arm A's DLL for a B step: ok"
  else
    echo "!!! DRY icdpick_oos.py with A's DLL for main_b/q2d2_warm: rc $rc, not the refusal"; DRYBAD=1
  fi
  # one game image a piece, and image_of agrees with every cell of it (the put-back's --mine depends on it)
  bad_img=""
  for pf in $E/pieces_*.txt; do
    while read -r pc pr cells; do
      first=$(image_of ${cells%%,*})
      for c in ${cells//,/ }; do
        [ "$(image_of $c)" = "$first" ] && [ "$first" != "?" ] || bad_img="$bad_img $(basename $pf .txt)/$pc:$c"
      done
    done < $pf
  done
  if [ -z "$bad_img" ]; then
    echo "DRY: every piece starts one game image, and image_of knows each cell's"
  else
    echo "!!! DRY: image_of does not give one known image a piece:$bad_img"; DRYBAD=1
  fi
  for t in "$GG --selftest|games_gone.py: every wait/close decision, simulated box" \
           "$BB --selftest|boxbusy.py: every idle/busy/no-answer decision on canned looks" \
           "$Q2S --selftest $DRYDIR/q2shot_selftest|q2shot.py: the game log kept and its tag read, through v56k_shots' own class" \
           "$OB --selftest|oosbox.py: the Serious Sam demo-copy put-back and the CD key's exit status, simulated box"; do
    cmdl=${t%%|*} why=${t#*|}
    nm=$(basename ${cmdl%% *} .py)
    python3 $GUARD $cmdl > $DRYDIR/selftest_$nm.txt 2>&1
    rc=$?
    grep -E "^SELFTEST" $DRYDIR/selftest_$nm.txt | tail -2 | cut -c1-200 | sed 's/^/  /'
    grep -q "^SELFTEST ok" $DRYDIR/selftest_$nm.txt || rc=1
    dry_check "selftest - $why" $DRYDIR/selftest_$nm.txt $rc
  done
  # oossum.py on checkout-built synthetic sets: the counts the planted sets must give are mksyn_oos.py's own
  python3 $GUARD $E/checks/mksyn_oos.py $DRYDIR/syn_good good > $DRYDIR/mksyn_good.txt 2>&1 \
    && python3 $GUARD $E/oossum.py $DRYDIR/syn_good --glide $SYSG > $DRYDIR/oossum_good.txt 2>&1
  rc=$?
  grep -q "^RESULT: VALID" $DRYDIR/oossum_good.txt && ! grep -q "^  >>> " $DRYDIR/oossum_good.txt || rc=1
  grep "^RESULT" $DRYDIR/oossum_good.txt | cut -c1-160 | sed 's/^/  /'
  dry_check "oossum.py on a synthetic good set (RESULT: VALID, no answer note, exit 0 wanted)" $DRYDIR/oossum_good.txt $rc
  wantp=$(sed -n 's/^EXPECTED_FAULT_LINES = \([0-9]*\).*/\1/p' $E/checks/mksyn_oos.py)
  wantn=$(sed -n 's/^EXPECTED_FAULT_NOTES = \([0-9]*\).*/\1/p' $E/checks/mksyn_oos.py)
  wanta=$(sed -n 's/^EXPECTED_ANSWER_NOTES = \([0-9]*\).*/\1/p' $E/checks/mksyn_oos.py)
  python3 $GUARD $E/checks/mksyn_oos.py $DRYDIR/syn_faults faults > $DRYDIR/mksyn_faults.txt 2>&1 \
    && python3 $GUARD $E/oossum.py $DRYDIR/syn_faults --glide $SYSG > $DRYDIR/oossum_faults.txt 2>&1
  rc=$?
  grep "^  !!! \|^  >>> " $DRYDIR/oossum_faults.txt | cut -c1-200
  n=$(grep -c "^  !!! " $DRYDIR/oossum_faults.txt) m=$(grep -c "^  >>> " $DRYDIR/oossum_faults.txt)
  if [ $rc = 1 ] && [ -n "$wantp" ] && [ "$n" = "$wantp" ] && [ "$m" = "$wantn" ] \
     && grep -q "^RESULT: INVALID" $DRYDIR/oossum_faults.txt \
     && grep -q "GUARD: nothing tried to leave the process (rc 1)" $DRYDIR/oossum_faults.txt; then
    echo "DRY: oossum.py reports every planted fault ($n problem lines, $m answer notes - mksyn_oos.py's EXPECTED_*), RESULT: INVALID, exit 1"
  else
    echo "!!! DRY: oossum.py on the planted faults: rc $rc, $n problem line(s) of ${wantp:-?}, $m answer note(s) of ${wantn:-?}"; DRYBAD=1
  fi
  python3 $GUARD $E/checks/mksyn_oos.py $DRYDIR/syn_answers answers > $DRYDIR/mksyn_answers.txt 2>&1 \
    && python3 $GUARD $E/oossum.py $DRYDIR/syn_answers --glide $SYSG > $DRYDIR/oossum_answers.txt 2>&1
  rc=$?
  grep -E "^  (Quake III four 640x480x32|Serious Sam TSE|Quake II demo1.dm2 1024x768x16|DOOM 3 demo1)|^RESULT" \
    $DRYDIR/oossum_answers.txt | cut -c1-200
  n=$(grep -c "^  !!! " $DRYDIR/oossum_answers.txt) m=$(grep -c "^  >>> " $DRYDIR/oossum_answers.txt)
  if [ $rc = 0 ] && [ "$n" = 0 ] && [ -n "$wanta" ] && [ "$m" = "$wanta" ] && grep -q "^RESULT: VALID" $DRYDIR/oossum_answers.txt \
     && grep -q "Quake III four 640x480x32 .*B FASTER, confirmed" $DRYDIR/oossum_answers.txt \
     && grep -q "Serious Sam TSE demo0002 .*faster, NOT confirmed" $DRYDIR/oossum_answers.txt \
     && grep -q "^  Quake II demo1.dm2 1024x768x16 .*within A's spread" $DRYDIR/oossum_answers.txt \
     && grep -q "^  DOOM 3 demo1 1024x768x32 .*DROPPED by the user on 2026-12-28.*not a failure" $DRYDIR/oossum_answers.txt \
     && grep -q "^  DOOM 3 demo1 1024x768x32 .*DROPPED by the user on 2026-12-28.*not a failure" $DRYDIR/oossum_good.txt \
     && grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/oossum_answers.txt; then
    echo "DRY: oossum.py on the answers set: $m answer notes, no problem, one CONFIRMED and one unconfirmed gain, the" \
         "floor case (A's range 0, B one resolution unit above it) within A's spread, DOOM 3 DROPPED by the user (not" \
         "a failure, in this set and the good one), RESULT: VALID, exit 0"
  else
    echo "!!! DRY: oossum.py on the answers set: rc $rc, $n problem line(s) of 0, $m answer note(s) of ${wanta:-?}"; DRYBAD=1
  fi
  # the redaction on a planted DOOM 3 log: CRLF kept, every guid line replaced (one holding r and a backslash),
  # a second pass a no-op
  RD=$DRYDIR/redact
  rm -rf -- "$RD"; mkdir -p "$RD/round_d3_x/d3_1024_x"
  printf 'a line\r\nguid set to Arxr\\zQ9r\r\nnext\r\n' > $RD/round_d3_x/d3_1024_x/doom3-retrogl_1024x768_32_cfg5.log
  printf 'guid set to ZZr9\n' > $RD/round_d3_x/d3_1024_x.log
  out=$(redact $RD/round_d3_x 2>&1); rc=$?
  sum1=$(cat $RD/round_d3_x/d3_1024_x/doom3-retrogl_1024x768_32_cfg5.log $RD/round_d3_x/d3_1024_x.log | md5sum)
  redact $RD/round_d3_x > /dev/null 2>&1 || rc=1
  sum2=$(cat $RD/round_d3_x/d3_1024_x/doom3-retrogl_1024x768_32_cfg5.log $RD/round_d3_x/d3_1024_x.log | md5sum)
  if [ $rc = 0 ] && [ "$sum1" = "$sum2" ] \
     && [ "$(cat $RD/round_d3_x/d3_1024_x/doom3-retrogl_1024x768_32_cfg5.log)" = "$(printf 'a line\r\nguid set to <redacted>\r\nnext\r')" ] \
     && [ "$(cat $RD/round_d3_x/d3_1024_x.log)" = "guid set to <redacted>" ]; then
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
  dry_check "trishot.py (through xshot.py) takes every option the shots pass" $DRYDIR/trishot_help.txt $rc
  python3 $GUARD scripts/benchmarks/v56k_shots.py --help > $DRYDIR/v56k_shots_help.txt 2>&1
  rc=$?
  for o in --host --configs --games --res --depth --no-reboot --stack --env --outdir; do
    grep -q -- "$o" $DRYDIR/v56k_shots_help.txt || { echo "!!! DRY: v56k_shots.py --help does not know $o"; rc=1; }
  done
  dry_check "v56k_shots.py (q2shot.py runs it unchanged) takes every option the Quake II frames pass" $DRYDIR/v56k_shots_help.txt $rc
  X=$EV/perf_1221/icd0105_xstrips/shots
  python3 $GUARD $FC $X q3o32 q3x32  q3o32 q3o32b > $DRYDIR/framecmp.txt 2>&1
  rc=$?
  sed 's/^/  /' $DRYDIR/framecmp.txt | head -2 | cut -c1-200
  dry_check "framecmp.py on the xstrips gate's real frames" $DRYDIR/framecmp.txt $rc
  for f in $UG/icdlog.py $TG/box_state.py $RESTORE $GB $GG $BB $LG $KS $OB $Q2S scripts/fleet/deployhold.py $FC $TS $XSHOT \
           $E/oossum.py $E/checks/mkcells_oos.py $E/checks/icdpick_oos.py $E/checks/mksyn_oos.py; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  bash -n "$SELF" && bash -n $E/checks/dryrun.sh || { echo "!!! DRY: run_step.sh or checks/dryrun.sh does not parse"; DRYBAD=1; }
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
  # boxbusy.py, restore_icd.py, oosbox.py, box_state.py, local_glides_oos.py, gatebox.py) and python3 itself by
  # a shim that refuses any script that is not a stub - so nothing real runs and nothing can reach the box.
  # A case runs with MINE=doom3.exe MAYRUN=1 D3RAN=1 SSRAN=1 unless it says otherwise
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
  for n in games_gone boxbusy restore_icd oosbox box_state local_glides_oos gatebox; do cp $SIM/stub.py $SIM/$n.py; done
  printf '#!/bin/bash\ncase "$1" in "%s"/*.py) exec "%s" "$@";; esac\necho "REFUSED=python3 $*" >> "%s/calls.txt"\nexit 97\n' \
    "$SIM" "$(command -v python3)" "$SIM" > $SIM/bin/python3
  chmod +x $SIM/bin/python3
  sim() {   # sim <what> <want put_back rc> <want KEEP_HOLD> <want calls> [VAR=value ...]
    local what=$1 wkeep=$3 want="$2 $3 $4" got; shift 4
    rm -f $SIM/*.n $SIM/calls.txt
    echo "state A" > $SIM/box_state_before.txt
    got=$( MINE=doom3.exe MAYRUN=1 D3RAN=1 SSRAN=1; export SIM_DIR=$SIM SIM_LOG=$SIM/calls.txt "$@"; PATH=$SIM/bin:$PATH
           E=$SIM GG=$SIM/games_gone.py BB=$SIM/boxbusy.py RESTORE=$SIM/restore_icd.py TG=$SIM LG=$SIM/local_glides_oos.py
           OB=$SIM/oosbox.py GB=$SIM/gatebox.py G0= GBHDIR= RETRY_WAIT=0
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
  ok_tail="oosbox_key=0 oosbox_ssdemo=0 box_state=0 local_glides_oos=0"
  sim "the box as found: released" 0 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0"
  sim "the step's game known gone (MAYRUN=0: --mine none), the box as found: released" 0 0 \
      "gatebox_hold:60=0 games_gone:none=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0" MAYRUN=0
  sim "only Quake/RtCW pieces ran (no DOOM 3, no Serious Sam): no key, no demo-copy check, released" 0 0 \
      "gatebox_hold:60=0 games_gone:quake2.exe=0 boxbusy=0 restore_icd=0 box_state=0 local_glides_oos=0 gatebox_release=0" \
      MINE=quake2.exe D3RAN=0 SSRAN=0
  sim "the game will not close (WM_CLOSE ignored): ICD untouched, key and demo copy unchecked, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=1 games_gone:doom3.exe=1 box_state=1 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=1 SIM_BOX_STATE=1
  sim "the agent gone: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=2 games_gone:doom3.exe=2 games_gone:doom3.exe=2 box_state=2 local_glides_oos=2 gatebox_hold:720=0" \
      SIM_GAMES_GONE=2 SIM_BOX_STATE=2 SIM_LOCAL_GLIDES_OOS=2
  sim "the game closes on the second try: restored, released" 0 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0" SIM_GAMES_GONE=1,0
  sim "restore_icd.py fails three times (the game gone at the first try, so --mine none after it): hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=1 games_gone:none=0 boxbusy=0 restore_icd=1 games_gone:none=0 boxbusy=0 restore_icd=1 $ok_tail gatebox_hold:720=0" \
      SIM_RESTORE_ICD=1
  sim "box_state.py reads another state than before: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_hold:720=0" SIM_BOX_STATE_OUT="state B"
  sim "a glide3x.dll left beside a game: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 oosbox_key=0 oosbox_ssdemo=0 box_state=0 local_glides_oos=1 gatebox_hold:720=0" \
      SIM_LOCAL_GLIDES_OOS=1
  sim "the CD key or the demo copy not put back (oosbox.py rc 1): a failure, released" 1 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 oosbox_key=1 oosbox_ssdemo=1 box_state=0 local_glides_oos=0 gatebox_release=0" \
      SIM_OOSBOX=1
  sim "someone else's game runs (games_gone.py rc 4): nothing closed, nothing written, no retry, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=4 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=4
  sim "the game will not close, then someone else's game (rc 1, then 4): no third try, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=4 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=1,4
  sim "a game once the step's own was gone (MAYRUN=0, --mine none rc 4: a person's): nothing closed, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:none=4 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      MAYRUN=0 SIM_GAMES_GONE=4
  sim "no game, but a person at the box (boxbusy.py rc 1): nothing written, no retry, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=1 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_BOXBUSY=1
  sim "no game, the box could not be asked (boxbusy.py rc 2): nothing written, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=2 box_state=0 local_glides_oos=0 gatebox_hold:720=0" \
      SIM_BOXBUSY=2
  if [ $SIMBAD = 0 ] && ! grep -q "REFUSED=" $DRYDIR/putback_sim.txt; then
    echo "DRY put_back + end_hold on stub tools: ok - $(grep -c '^  ok ' $DRYDIR/putback_sim.txt) cases (the hold KEPT" \
         "when the ICD, box_state.py or local_glides_oos.py is not as found, or someone else uses the box - games_gone.py" \
         "rc 4 or boxbusy.py not idle: nothing closed, nothing written, no retry; --mine <the step's game> while it may" \
         "run, --mine none once it is gone; the CD key and the demo copy checked once no game runs, only when DOOM 3 /" \
         "Serious Sam ran)"
  else
    echo "!!! DRY put_back + end_hold on stub tools:"; DRYBAD=1
    sed 's/^/  /' $DRYDIR/putback_sim.txt
  fi
  rm -rf -- "$SIM"
  echo "DRY (not run): the end path - put_back (above), then python3 $KS > $E/kmd_after.txt; CLEANED=1; redact" \
       "$E/round_d3_*; xz -k every round_*/*/ring_cfg5.txt (xz -t); python3 $E/oossum.py $E --glide $SYSG > $E/oossum.txt"
  echo "DRY (not run): the EXIT trap - end_hold: python3 $GB release --by \"icd0106pgo_oos/run_step.sh pid <pid>\" when" \
       "put_back found the box as found; otherwise python3 $GB hold --by \"icd0106pgo_oos/run_step.sh pid <pid>\"" \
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
run_step python3 $KS > $E/kmd_after.txt 2>&1 || { echo "!!! kmd_state.py rc=$? - the kernel pair could not be read after the step"; fail=1; }
cat $E/kmd_after.txt
CLEANED=1
redact_all || fail=1
keep_rings
python3 $E/oossum.py $E --glide $SYSG > $E/oossum.txt 2>&1 \
  || { echo "!!! oossum.py: RESULT INVALID - a cell, a log, a shot, the kernel pair or DOOM 3's exe, key or guid lines are missing or wrong (the answer does not stand)"; fail=1; }
cat $E/oossum.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
