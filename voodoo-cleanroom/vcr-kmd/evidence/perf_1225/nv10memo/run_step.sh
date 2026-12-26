#!/bin/bash
# The NV10 program-memo step for DOOM 3 on .124, on ICD 0.1.111-nv10memo (clean-room lane, written 2026-12-25):
# S6's proposed mode (RETROGL_NV10=ratio, perf_1225/icd0108s6 arm D, 8.418 fps) with the classifier's program
# memo off (arm O) and on (arm M, RETROGL_NV10MEMO=1) in ONE DLL. The memo is exact by construction (host test
# tests/python/test_icd_nvmemo_real.py: every classify's answer and the cache identical off and on); the step
# asks the card what it buys. Estimate before the run (README.md, "The question"): +2 to +3 % fps on arm O.
# NOT RUN by its author and NOT armed: a real run refuses without the READY file beside this script
# (README.md, "Arming it"; .gitignore'd, never committed). Run it detached, from a checkout that HAS this
# folder, scripts/fleet/boxbusy.py and games_gone.py's --mine (master since 2026-12-24):
#   cd <that checkout>
#   touch voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/READY
#   setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/run_step.sh \
#     > voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo/run_step_$(date +%m%d_%H%M%S).log 2>&1 < /dev/null &
#   The log is DATED because the shell opens (and with `>` truncates) it before the step runs: a second
#   launch refused for an earlier run's evidence must not have destroyed that run's log first.
# THE ICD: opengl32_retail_v0.1.111-nv10memo_3dd4688d.dll (fork retro3dfx-gl branch retro3dfx-0111-nv10memo
#   8d2970f on 0.1.108-int 15a6742, md5 3dd4688d4a49ec6c8cd3cdf43d1fac71, 3,063,372 B, tag
#   [voodoo-cleanroom 0.1.111-nv10memo]). Beside this file; when absent it is copied in from the build archive
#   ($MEMO_ARCHIVE, default ~/.retro-fleet/v5-builds/icd0111nv10memo) - only a file that archive's MD5SUMS names
#   with that md5 - and its full md5 and tag are checked. With RETROGL_NV10MEMO unset or 0 it is 0.1.108-int's
#   ICD. It goes on as the SYSTEM ICD (the bench's doom3:retrogl lane stages it, read back); right after every
#   look at the box, and before anything is staged or installed, its full md5 is checked again (di_ok). The
#   box's own ICD, 0.1.100 aa5b20e2 (perf_1219/icd0100), goes back at the end.
# ARMS (cells_memo.json, made by mkcells_memo.py; every cell doom3:retrogl 640x480x32, cfg 5, vsync off - the
#   bench's FX_GLIDE_SWAPINTERVAL=0 and +set r_swapInterval 0 -, --max-run 1800, image_useNormalCompression
#   1, RETROGL_NV10=ratio, r_renderer nv10, r_skipSpecular 0):
#     O = RETROGL_NV10MEMO=0   the memo off (S6's arm D)
#     M = RETROGL_NV10MEMO=1   the memo on
#   in this order: d3_warm (O's knobs; not a result), o1 m1 m2 o2 o3 m3 m4 o4 (ABBA twice), then the pictures
#   (O, M, then O again as the run-to-run control), then m_prof (M under
#   RETROGL_PROF=C:\RETRO_AGENT\cr\prof_memo_m.txt, RETROGL_PROF_FRAME=1000; resolved with
#   scripts/benchmarks/icdprof.py; NO_PROF=1 skips it, ~6 min).
# ONE clean cfg 5 boot (4 chips, no AA): the first piece (d3_warm) safe-reboots through v56k_aa_round.py
#   (activation check + PXE hold); every later piece is --no-reboot. One piece = one v56k_aa_round
#   invocation for ONE cell, --stop-on-cell-failure --no-shots, because the bench deletes C:\retrogl.log
#   as it stages a DOOM 3 cell: the ICD log ("nv10: mode", "nv10 memo:", "nv10 totals:", "nv10 memo
#   totals:", "nv10 ratio:") is fetched after each piece.
# V56K_ALLOW_ICD_DOWNGRADE is NOT set anywhere: 0.1.111-nv10memo is a suffixed version - v56k_bench's _ver_tuple
#   reads it as None, so icd_downgrade never compares it (icdpick_memo.py replays every stage and checks).
# PICTURES (d3shots_memo.py, perf_1219/lsplit/d3shots_ls.py's method, 0.1.111-nv10memo as the system ICD, read
#   back): arms O (tag o), M (tag m) and O again (tag o2), DOOM 3's own screenshots at demo1 frames 300, 900,
#   1500, 1800 and 2100 (S6's frames). No fbshot: the memo changes no colour, and S6 took D's.
# REFUSES TO START unless: READY is here; the DLL is the md5 and tag above; no other job holds .124
#   (scripts/fleet/deployhold.py show); no CS:S job, no queue step (icd0106pgo, icd0106pgo_oos, icdnv10s6a,
#   icd0108s6, defer124, c36), no putback_after_user.py and no other v56k bench process for .124 runs (anchored pgrep:
#   a pattern never matches its own pgrep or this step); NOBODY IS USING .124: scripts/fleet/boxbusy.py
#   --wait $BB_WAIT --every $BB_EVERY (300 and 60 s) - TWO looks in a row must find every process background
#   and the focus on the desktop, the agent's MINIMIZED console, the screensaver or nothing; not within
#   300 s = exit 1: refused. The host-side checks run again after the looks. And ONE MORE LOOK (boxbusy.py,
#   kept in boxbusy.txt) BEFORE EVERY PIECE, before the ICD goes on for the pictures and before each picture
#   run: busy or no answer stops the step, nothing more started; box_state.py reads the state the step
#   expects (system32 glide3x d2c099dc; ICD 0.1.100 aa5b20e2 in system32 and beside Quake II and III); no
#   glide3x.dll beside a game (local_glides_oos.py); the kernel pair readable (kmd_state.py); DoomConfig.cfg's
#   r_renderer and r_skipSpecular readable (d3cfg.py get); no evidence of an earlier run here.
# THE BOX GOES BACK HOWEVER THE STEP ENDS: put_back = games_gone.py --mine <doom3.exe while a DOOM 3 the
#   step started may still run (MAYRUN), else none> (the step's DOOM 3 only: wait, then WM_CLOSE; never
#   forced; exit 4 = a game the step did not start runs - nothing is closed, nothing written, no second try,
#   the hold KEPT), then ONE boxbusy.py look (busy or no answer = as exit 4), restore_icd.py --icd 0.1.100
#   --want aa5b20e2... --local (three tries: the system ICD and each game-local retrogl.dll, read back),
#   d3cfg.py key (the CD key, the bench's own Doom3.ensure_key: a CANCELLED bench neither closes its game nor
#   checks the key; never printed or copied), d3cfg.py put for r_renderer and for r_skipSpecular (as found;
#   every cell's +set r_skipSpecular 0 is archived at a clean quit, so it is put back as found), then
#   box_state.py (must equal box_state_before.txt), local_glides_oos.py and kmd_state.py (must equal
#   kmd_before.txt) - only read. The end path runs it before it marks the step CLEANED, the EXIT trap
#   whenever the step ends before that. DOOM 3's "guid set to" log line (derived from the CD key) is
#   redacted in every file of a DOOM 3 piece or picture run right after it, and again at the end
#   (redact_all); the kernel's ring of each piece is kept as ring_cfg5.txt.xz (the plain file is
#   .gitignored). THEN THE AUTODEPLOY HOLD, LAST: released BY NAME when put_back found the box as found
#   where it matters to the next job (the ICD back, box_state.py equal, no glide3x.dll beside a game) -
#   otherwise KEPT, refreshed to 720 min (deployhold's maximum) as "NOT PUT BACK ...". (A DoomConfig cvar,
#   the CD key or a changed kernel pair is said and fails the step, but releases.)
# SIGNALS: INT/TERM/HUP/USR1/USR2/ALRM stop the running step with SIGINT first, then put the box back
#   (v56k_aa_round.py and d3shots_memo.py run their finally blocks; v56k_bench.py has no cleanup for a cancel
#   and leaves DOOM 3 running for put_back's games_gone.py --mine doom3.exe and d3cfg.py key).
# A DOOM 3 close FORCE-killed after its WM_CLOSE (the bench's 60 s close) is REPORTED, not a fault of the
#   step, for the warm-up; for O, M and m_prof it loses the ICD's totals lines and memosum.py calls a timed
#   cell INVALID (the ICD writes its totals as the context closes) - perf_1224/defer124/a/defsum.txt section 6.
# About 1 h 35 min (1 h 29 min with NO_PROF=1); the hold is 300 min, refreshed before every step.
# Exit 1 when a step did not finish, the box was not put back as found, or memosum.py says RESULT: INVALID;
# a counter, a memo line, a frame or the speed not as the decision rule wants is the answer (RESULT: VALID,
# DECISION: NO-GO or NOT PASSED) - README.md, "What PASS means", written before the run.
# DRY_RUN=1 (checks/dryrun.sh runs it with HOME an empty scratch folder): NO BOX CONTACT AT ALL, no hold
# written, READY not needed. Every piece planned through v56k_aa_round.py --dry-run under
# ../../perf_1223/icd0106/checks/guard.py (which stops a run that tries to leave the process); every stage's
# ICD choice and downgrade guard replayed (icdpick_memo.py); the picture runs printed (d3shots_memo.py --plan);
# the selftests of d3shots_memo.py, d3cfg.py, memosum.py, games_gone.py and boxbusy.py; the redaction on a
# planted log; end_hold both ways through the real gatebox.py and deployhold.py against a SCRATCH hold
# folder (never the fleet's); put_back on stub tools (its decisions); the preflight's host-side checks run
# for real and only REPORTED; every box step printed instead of taken. It ends with "DRY RUN OK" only when
# every check passed. Its plans go to dryrun/ (.gitignored), its stdout to dryrun.txt.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
exec 7>&1 8>&2   # the step's own output: a trap writes here, whatever the interrupted step's redirection
export PYTHONDONTWRITEBYTECODE=1   # no __pycache__ beside any script this step runs
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1225/nv10memo
EV=voodoo-cleanroom/vcr-kmd/evidence
DI=$PWD/$E/opengl32_retail_v0.1.111-nv10memo_3dd4688d.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
G094G=$PWD/$EV/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll   # system32's Glide, for icdprof's names
UG=$EV/perf_1220/ubcolor/gate
TG=$EV/perf_1220/trilist/gate
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
GB=$EV/perf_1221/icd0105/gatebox.py
GG=$EV/perf_1223/icd0106/games_gone.py
OO=$EV/perf_1223/icd0106pgo_oos
LG=$OO/local_glides_oos.py
KS=$OO/kmd_state.py
MINE=doom3.exe       # games_gone.py --mine: the only game the step starts (doom3:retrogl cells, d3shots_memo.py)
MAYRUN=0             # 1 while a DOOM 3 the STEP started may still run: set as a piece or a picture run starts, cleared
                     # when that ended with 0 (v56k_bench and d3shots_memo.py close their own game) or games_gone.py
                     # found no DOOM 3. While it is 0 any doom3.exe on the box is someone else's
mine() {             # what games_gone.py --mine takes now: the step's DOOM 3 while it may run, otherwise none
  if [ "$MAYRUN" = 1 ]; then echo $MINE; else echo none; fi
}
BB=scripts/fleet/boxbusy.py
GUARD=$EV/perf_1223/icd0106/checks/guard.py
BF=$EV/perf_1223/icd0106/checks/benchfeat.py
PROFSMOKE=$EV/perf_1222/icd0105_d3redo/prof/d3_proof.txt   # a real DOOM 3 profile (0.1.105): the dry run's icdprof smoke
HOST=192.168.1.124
DI_MD5=3dd4688d4a49ec6c8cd3cdf43d1fac71 DI_TAG=0.1.111-nv10memo
ICDW=aa5b20e20f4d8e4e973c2073b158aa31 ICDW_TAG=0.1.100
CELL_MIN=40          # v56k_aa_round --cell-timeout, in minutes (a cell takes 5-6)
HOLD_MIN=300         # the step's autodeploy hold, refreshed before every step
KEEP_MIN=720         # the hold KEPT when put_back left the box not as found: deployhold.MAX_MINUTES (12 h)
GBHDIR=""            # gatebox.py --hold-dir for the hold's end; empty = deployhold's own folder (the dry run's
                     # check of end_hold points it at a scratch folder, never at the fleet's)
KEEP_HOLD=0          # set by put_back: 1 = the box is NOT as found where it matters to the next job
HOLDBY="nv10memo/run_step.sh pid $$"
HOLDWHY="NV10 memo on ICD 0.1.111-nv10memo (perf_1225/nv10memo/run_step.sh)"
DRY=${DRY_RUN:-0}
NO_PROF=${NO_PROF:-0}
STOP_WAIT=${GATE_STOP_WAIT:-180}
RETRY_WAIT=${GATE_RETRY_WAIT:-60}
ARCH=${MEMO_ARCHIVE:-$HOME/.retro-fleet/v5-builds/icd0111nv10memo}

if [ "$DRY" != 1 ] && [ ! -f $E/READY ]; then
  echo "!!! $E/READY is missing: the step is not armed (README.md, \"Arming it\") - not run"
  exit 1
fi
arm_in() {   # arm_in <file> <full md5> <tag>: the file beside this one - copied in from the build archive when absent
             # (only a file its MD5SUMS names with this md5), then md5- and tag-checked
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
  grep -a -q -F "[voodoo-cleanroom $tag]" "$f" || { echo "!!! $f does not name [voodoo-cleanroom $tag] - not run"; exit 1; }
}
arm_in "$DI" $DI_MD5 $DI_TAG
for f in $D100 $G094G; do [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }; done
[ "$(md5sum < "$D100" | cut -c1-32)" = $ICDW ] || { echo "!!! $D100 is not $ICDW - not run"; exit 1; }
grep -a -q -F "[voodoo-cleanroom $ICDW_TAG]" "$D100" || { echo "!!! $D100 does not name [voodoo-cleanroom $ICDW_TAG] - not run"; exit 1; }
[ "$(md5sum < "$G094G" | cut -c1-8)" = d2c099dc ] || { echo "!!! $G094G is not d2c099dc - not run"; exit 1; }
for f in $UG/icdlog.py $TG/box_state.py $RESTORE $GB $LG $KS $GG $GUARD $BF $PROFSMOKE \
         $E/mkcells_memo.py $E/cells_memo.json $E/pieces_memo.txt $E/icdpick_memo.py $E/d3shots_memo.py \
         $E/d3cfg.py $E/memosum.py $E/checks/dryrun.sh scripts/benchmarks/v56k_aa_round.py scripts/benchmarks/v56k_bench.py \
         scripts/benchmarks/icdprof.py scripts/fleet/deployhold.py $BB; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
command -v xz > /dev/null || { echo "!!! xz is missing here (the kernel rings are kept xz-compressed) - not run"; exit 1; }
python3 -c "import numpy, PIL" 2> /dev/null \
  || { echo "!!! python3 cannot import numpy and PIL here (memosum.py compares the frames with them) - not run"; exit 1; }
G0=; [ "$DRY" = 1 ] && G0=$GUARD     # a dry run runs these checks under the guard too
python3 $G0 $E/mkcells_memo.py --check > /dev/null 2>&1 \
  || { python3 $G0 $E/mkcells_memo.py --check; echo "!!! cells_memo.json / pieces_memo.txt are not the plan - not run"; exit 1; }
python3 $G0 $BF \
  || { echo "!!! scripts/benchmarks/v56k_bench.py has no 60 s DOOM 3 close or no CD-key guard - not run"; exit 1; }
# this step's dry run ran on master e515f0f8's bench: a different md5 is said, not refused
read -r BENCH_DRY AAR_DRY <<< "f8fe9477 b197dd02"
bm=$(md5sum < scripts/benchmarks/v56k_bench.py | cut -c1-8)
am=$(md5sum < scripts/benchmarks/v56k_aa_round.py | cut -c1-8)
echo "bench: v56k_bench.py $bm$([ "$bm" = $BENCH_DRY ] && echo ' (the one this step was dry-run with)' \
       || echo " - NOT the one this step was dry-run with ($BENCH_DRY): said, not refused"); v56k_aa_round.py" \
     "$am$([ "$am" = $AAR_DRY ] && echo ' (the one this step was dry-run with)' \
       || echo " - NOT the one this step was dry-run with ($AAR_DRY): said, not refused")"
LEFT=""
for x in $E/round_memo $E/shots $E/shots_*.log $E/icdlog_*.log $E/prof $E/prof_*.txt $E/prof_cells_*.json $E/memosum.txt \
         $E/sheets $E/alive.txt $E/boxbusy.txt $E/box_state_*.txt $E/local_glides_*.txt $E/kmd_*.txt $E/d3cfg_*.txt \
         $E/preflight.txt; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
if [ -n "$LEFT" ] && [ "$DRY" != 1 ]; then
  echo "!!! evidence of an earlier run of this step is here - move it aside (it is evidence) - not run:$LEFT"
  exit 1
fi
[ -n "$LEFT" ] && echo "DRY: a real run would REFUSE now - an earlier run's evidence is here:$LEFT"
echo "start $(date +%H:%M:%S)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"
echo "ICD = $(basename $DI) ($DI_MD5, $DI_TAG); put back at the end: $(basename $D100) ($ICDW)"
di_ok() {   # di_ok <before what>: the DLL is still the file arm_in checked at the start (its full md5), right before
            # the step stages or installs it; anything else stops the step
  local got
  got=$( { md5sum < "$DI"; } 2> /dev/null | cut -c1-32)
  if [ "$got" != "$DI_MD5" ]; then
    stop "before $1 $(basename "$DI") is ${got:-unreadable}, not $DI_MD5 - it is not the file the step checked at its start"
    return 1
  fi
  return 0
}

DRYBAD=0
if [ "$DRY" = 1 ]; then
  DRYDIR=$PWD/$E/dryrun
  case "$DRYDIR" in "$PWD/$E/dryrun") rm -rf -- "$DRYDIR";; esac
  mkdir -p "$DRYDIR" || exit 1
  : > $DRYDIR/steps.txt
  echo "DRY: plans and selftest output in $DRYDIR"
fi

# ---- preflight: nothing else on .124 - the hold files and this host's processes, then TWO read-only looks
# at the box in a row (boxbusy.py --wait: a PROCLIST + a WINLIST each), then the host side again ----
BB_WAIT=${BOXBUSY_WAIT:-300}    # the preflight's looks: two idle ones in a row, BB_EVERY s apart, within BB_WAIT s
BB_EVERY=${BOXBUSY_EVERY:-60}
host_jobs() {   # the hold files and this host's processes: prints what has .124; returns 1 when anything does
  local why=0 out pat pids
  out=$(python3 scripts/fleet/deployhold.py show $HOST 2>&1) || { echo "  deployhold.py show failed: $out"; why=1; }
  echo "  deployhold: $out"
  case "$out" in *"held by"*) echo "  !!! another job holds .124"; why=1;; esac
  # anchored patterns: each needs the interpreter first, so none matches its own pgrep, this step's bash
  # (nv10memo/run_step.sh is in none of them) or a subshell of it
  for pat in '^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?css_fs/css_fs_ab\.py( |$)' \
             '^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?css_fs/census_run\.py( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icd0106pgo/run_step\.sh( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icd0106pgo_oos/run_step\.sh( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icdnv10s6a/run_step\.sh( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icd0108s6/run_step\.sh( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*defer124/run_(step|a|b)\.sh( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*c36/[^ ]*run[^ /]*\.sh( |$)' \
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
  # is a person (or a job of another host) using the box? TWO idle looks in a row, BB_EVERY s apart: one look
  # is a snapshot, and the first piece safe-reboots the box (on 2026-12-23 3 s after the preflight's look).
  # Unsure = busy: anything but exit 0 refuses. Then the host side again: a job may have started meanwhile.
  if [ "$DRY" = 1 ]; then
    echo "  boxbusy: DRY (not run): python3 $BB $HOST --wait $BB_WAIT --every $BB_EVERY - exit 0 = two looks in a" \
         "row, $BB_EVERY s apart, found nobody using .124 (every process background, the focus on the desktop, the" \
         "agent's minimized console, the screensaver or nothing); 1 = not within $BB_WAIT s: a person or another" \
         "job is there (named), or .124 could not be asked - both refuse; then the host side again"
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
  [ $why = 0 ] && echo "  no other job on .124: no hold, no CS:S job, no queue step, no put-back job, no v56k bench for .124$([ "$DRY" = 1 ] \
    && echo ' (nobody at the box: not asked in a dry run)' || echo ', nobody using the box (boxbusy.py: two idle looks in a row)')"
  return $why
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
  # a refusal before the hold changed nothing on the box: it says why here (in this launch's dated
  # run_step_<date>.log) and leaves no file behind, so the next attempt is not refused as "an earlier
  # run's evidence"
  refuse() { echo "!!! $1 - not run"; rm -f $E/preflight.txt $E/box_state_before.txt $E/local_glides_before.txt \
                                          $E/kmd_before.txt $E/d3cfg_before.txt; exit 1; }
  pf=$(preflight 2>&1) || { echo "$pf"; refuse ".124 is not free for this step"; }
  echo "$pf" | tee $E/preflight.txt
fi

# ---- the box as found: the state the step expects, or not run ----
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $TG/box_state.py > $E/box_state_before.txt (glide3x d2c099dc, ICD $ICDW in" \
       "system32 and beside Quake II and III, no glide3x.dll beside DOOM 3 / Quake II / III; any difference: not run)"
  echo "DRY (not run): python3 $LG > $E/local_glides_before.txt (no glide3x.dll beside any game, or not run)"
  echo "DRY (not run): python3 $KS > $E/kmd_before.txt (vcrdd.dll and vcrmp.sys md5 and size; unreadable: not run)"
else
  python3 $TG/box_state.py > $E/box_state_before.txt 2>&1 \
    || { cat $E/box_state_before.txt; refuse ".124 is not glide3x d2c099dc + ICD 0.1.100 $ICDW"; }
  cat $E/box_state_before.txt
  python3 $LG > $E/local_glides_before.txt 2>&1 \
    || { cat $E/local_glides_before.txt; refuse "a glide3x.dll is already beside a game"; }
  cat $E/local_glides_before.txt
  python3 $KS > $E/kmd_before.txt 2>&1 || { cat $E/kmd_before.txt; refuse "the kernel pair (vcrdd.dll, vcrmp.sys) could not be read"; }
  cat $E/kmd_before.txt
fi

# ---- every box step in its own session; the box put back however the step ends ----
CHILD=""      # the step running now: its pid = its process group = its session (setsid in a child)
CLEANED=0     # 1 once the end path has put the box back: the EXIT trap then only ends the hold (end_hold:
              # released, or kept when that put_back left the box not as found)
D3CFG=""      # DoomConfig.cfg's r_renderer as found (d3cfg.py get), put back by put_back
D3SKIP=""     # and its r_skipSpecular (d3cfg.py get --cvar r_skipSpecular): every arm's +set r_skipSpecular 0 is archived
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
    echo "!!! $1: SIGINT to the running step (process group $pg) - v56k_aa_round.py and d3shots_memo.py" \
         "run their finally blocks on it; v56k_bench.py has none for a cancel and leaves DOOM 3 running" \
         "for put_back (games_gone.py, then the CD key); waiting up to $STOP_WAIT s"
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
redact_all() {   # every file a DOOM 3 piece or picture run wrote here
  local x d=()
  for x in $E/round_memo $E/icdlog_*.log $E/shots $E/shots_*.log; do [ -e "$x" ] && d+=("$x"); done
  [ ${#d[@]} = 0 ] && return 0
  redact "${d[@]}"
}
keep_rings() {   # every kernel ring a piece saved, kept xz-compressed beside itself (the plain file is .gitignored)
  local r
  for r in $E/round_memo/*/ring_cfg5.txt; do
    [ -f "$r" ] || continue
    [ -f "$r.xz" ] && continue
    { xz -k -- "$r" && xz -t -- "$r.xz"; } || echo "!!! $r could not be kept as $r.xz (the plain ring stays)"
  done
}
put_back() {    # no game holding the ICD and nobody at the box, 0.1.100 back everywhere, the CD key, DoomConfig's
                # r_renderer and r_skipSpecular back, the box read; 0 = as found. KEEP_HOLD=1 when what is not as
                # found matters to the next job
  local bad=0 i g gone=0 inuse=0 b cv val
  local byhand="python3 $RESTORE --icd $D100 --want $ICDW --local, python3 $E/d3cfg.py key, python3 $E/d3cfg.py put ${D3CFG:-<r_renderer in d3cfg_before.txt>}, python3 $E/d3cfg.py put ${D3SKIP:-<r_skipSpecular in d3cfg_before.txt>} --cvar r_skipSpecular and python3 $TG/box_state.py"
  KEEP_HOLD=0
  python3 $GB hold --by "$HOLDBY" 60 "$HOLDWHY - putting the box back" > /dev/null 2>&1 \
    || echo "!!! the step's hold could not be refreshed for the put-back (it goes on)"
  for i in 1 2 3; do
    # --mine doom3.exe only while a DOOM 3 the step started may still run; once it is known gone, --mine none:
    # every game on the box is then someone else's, a person's DOOM 3 included
    run_step python3 $GG --host $HOST --mine $(mine); g=$?
    if [ $g = 0 ]; then
      gone=1 MAYRUN=0
      # nobody at the box before anything is written to it: one look - busy or no answer is as exit 4 below
      run_step python3 $BB $HOST; b=$?
      if [ $b != 0 ]; then
        inuse=1 bad=1 KEEP_HOLD=1
        echo "!!! boxbusy.py rc=$b (try $i of 3): $([ $b = 1 ] && echo 'a person or another job is using .124 (named above)' \
             || echo '.124 could not be asked whether anyone is using it') - nothing is written to the box under them:" \
             "the ICD the step found (${ICDW:0:8}) is NOT put back (no more tries). Once nobody is (python3 $BB $HOST --wait" \
             "43200 --every 180 says IDLE): $byhand - and only then python3 $GB release --by \"$HOLDBY\" (the hold is KEPT until then)"
        break
      fi
      run_step python3 $RESTORE --icd $D100 --want $ICDW --local && break
      echo "!!! restore_icd.py rc=$? (try $i of 3)"
    elif [ $g = 4 ]; then
      # someone else's game (named above by games_gone.py): nothing was closed - not even the step's own
      # DOOM 3 - and nothing is put on the box under them; no second try either: a person who quits one
      # game is often about to start the next. Left as for a game that will not close: the hold KEPT.
      gone=0 inuse=1 bad=1 KEEP_HOLD=1
      echo "!!! games_gone.py rc=4 (try $i of 3): .124 IS IN USE BY SOMEONE ELSE - a game the step did not start" \
           "runs. Nothing was closed and the ICD the step found (${ICDW:0:8}) is NOT put back under them (no more tries)." \
           "Once they are done (python3 $BB $HOST --wait 43200 --every 180 says IDLE): python3 $GG --host $HOST" \
           "--mine $(mine), $byhand - and only then python3 $GB release --by \"$HOLDBY\" (the hold is KEPT until then)"
      break
    else
      gone=0
      echo "!!! games_gone.py rc=$g (try $i of 3): $(case $g in 1) echo 'a game that loads the ICD is still running';; 2) echo 'the agent did not answer';; *) echo 'it did not finish';; esac) - the ICD is not touched while that is so"
    fi
    if [ $i = 3 ]; then
      bad=1 KEEP_HOLD=1
      echo "!!! the ICD the step found (${ICDW:0:8}) was NOT put back: close DOOM 3 at the box, then $byhand -" \
           "and only then python3 $GB release --by \"$HOLDBY\" (the hold is KEPT until then)"
      break
    fi
    sleep $RETRY_WAIT
  done
  # the CD key, once no DOOM 3 runs: a cancelled v56k_bench (SIGINT) neither closes its game nor checks
  # the key after the close, and a forced close is what once emptied it (Doom3.ensure_key, as the bench)
  if [ $inuse = 1 ]; then
    echo "!!! the CD key is NOT checked: someone else is using .124, and nothing is written to the box under" \
         "them - python3 $E/d3cfg.py key once they are done"; bad=1
  elif [ $gone = 1 ]; then
    run_step python3 $E/d3cfg.py key > $E/d3cfg_key.txt 2>&1 \
      || { echo "!!! d3cfg.py key rc=$? - base\\doomkey is not known to be intact (a DOOM 3 bench cell checks it again before its launch, and refuses one it cannot put back)"; bad=1; }
    sed 's/^/  /' $E/d3cfg_key.txt
  else
    echo "!!! the CD key is NOT checked: games_gone.py did not find DOOM 3 gone (rc $g$(case $g in 2) echo ': the agent did not answer';; esac))" \
         "- python3 $E/d3cfg.py key once it is closed"; bad=1
  fi
  # DoomConfig.cfg's two archived cvars the arms set, each back to what d3cfg_before.txt read
  : > $E/d3cfg_after.txt
  for cv in r_renderer r_skipSpecular; do
    if [ $cv = r_renderer ]; then val=$D3CFG; else val=$D3SKIP; fi
    [ -n "$val" ] || continue
    if [ $inuse = 1 ]; then
      echo "!!! DoomConfig.cfg's $cv is NOT put back to $val: someone else is using .124, and nothing is" \
           "written to the box under them - python3 $E/d3cfg.py put $val --cvar $cv once they are done"; bad=1
      continue
    fi
    run_step python3 $E/d3cfg.py put "$val" --cvar $cv >> $E/d3cfg_after.txt 2>&1 \
      || { echo "!!! d3cfg.py put $val --cvar $cv rc=$? - DoomConfig.cfg's $cv is not as found$([ $cv = r_skipSpecular ] \
           && echo ' (DOOM 3 would draw no specular until it is: python3 '"$E"'/d3cfg.py put '"$val"' --cvar r_skipSpecular)' \
           || echo ' (harmless: DOOM 3 falls back to its best path)')"; bad=1; }
  done
  sed 's/^/  /' $E/d3cfg_after.txt
  run_step python3 $TG/box_state.py > $E/box_state_after.txt 2>&1 || { echo "!!! .124 is NOT as the step found it"; bad=1 KEEP_HOLD=1; }
  cat $E/box_state_after.txt
  if [ -f $E/box_state_before.txt ] && ! cmp -s $E/box_state_before.txt $E/box_state_after.txt; then
    echo "!!! box_state_after.txt differs from box_state_before.txt"; bad=1 KEEP_HOLD=1
  fi
  run_step python3 $LG > $E/local_glides_after.txt 2>&1 || { echo "!!! a glide3x.dll is left beside a game"; bad=1 KEEP_HOLD=1; }
  cat $E/local_glides_after.txt
  # the kernel pair: the step never touches it, so a change is said and fails the step (memosum.py: INVALID),
  # but it is nothing the step could put back - the hold is not kept for it
  run_step python3 $KS > $E/kmd_after.txt 2>&1 || { echo "!!! kmd_state.py could not read the kernel pair after the step"; bad=1; }
  cat $E/kmd_after.txt
  if [ -f $E/kmd_before.txt ] && ! cmp -s $E/kmd_before.txt $E/kmd_after.txt; then
    echo "!!! kmd_after.txt differs from kmd_before.txt: the kernel pair changed during the step"; bad=1
  fi
  return $bad
}
end_hold() {    # the step's hold at its end: released by name - or KEPT, when put_back left the box not as found
  local rc
  if [ "$KEEP_HOLD" = 1 ]; then
    # 0.1.111-nv10memo may still be the system ICD (DOOM 3 would not close), or box_state.py / local_glides_oos.py did not
    # read the box as found: autodeploy, the q2once queue's next step and every job that checks holds must
    # keep off it until a person has put it back - so the hold stays, for as long as deployhold allows
    run_step python3 $G0 $GB ${GBHDIR:+--hold-dir "$GBHDIR"} hold --by "$HOLDBY" $KEEP_MIN \
      "NOT PUT BACK - 0.1.111-nv10memo may still be the system ICD: $HOLDWHY - see its run_step log"
    rc=$?
    if [ $rc = 0 ]; then
      echo "!!! the box is NOT as the step found it: the hold is KEPT for $KEEP_MIN min (deployhold's maximum;" \
           "it expires by itself after that). Put the box back by hand (README.md, \"The restore\"), then" \
           "python3 $GB release --by \"$HOLDBY\""
    elif [ $rc = 3 ]; then
      echo "!!! the box is NOT as the step found it, and its hold could NOT be kept: another job holds .124" \
           "now (gatebox.py hold rc=3; that hold is left alone), and autodeploy keeps off the box only until" \
           "that hold ends - put the box back by hand (README.md, \"The restore\") before then"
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
dry_cleanup() {   # a dry run's bulky, regenerable output: the planned (empty) round folders, selftest sets and
                  # the scratch hold folder end_hold's check used
  [ -n "${DRYDIR:-}" ] || return 0
  rm -rf -- "$DRYDIR/round_memo" "$DRYDIR/d3shots_selftest" "$DRYDIR/cmp_selftest" "$DRYDIR/holds" "$DRYDIR/redact"
}
if [ "$DRY" = 1 ]; then
  trap dry_cleanup EXIT
  echo "DRY (not run): python3 $GB hold --by \"nv10memo/run_step.sh pid <pid>\" $HOLD_MIN \"$HOLDWHY\"" \
       "(refreshed to $HOLD_MIN min before every step; exit 3 = another job's hold is live: not run) + traps:" \
       "EXIT puts the box back unless the end path did (games_gone.py --mine <$MINE while the step's DOOM 3 may run," \
       "else none>; boxbusy.py; restore_icd.py --icd $(basename $D100) --want $ICDW --local, three tries; d3cfg.py key;" \
       "d3cfg.py put <r_renderer found>; d3cfg.py put <r_skipSpecular found> --cvar r_skipSpecular; box_state.py =" \
       "before; local_glides_oos.py; kmd_state.py = before; the guid lines redacted, the rings kept as .xz), then releases the hold by name - or" \
       "KEEPS it for $KEEP_MIN min (NOT PUT BACK) when the ICD, box_state.py or local_glides_oos.py is not as found, or" \
       "someone else uses the box (games_gone.py rc 4, or boxbusy.py not idle: nothing is written then);" \
       "INT/TERM/HUP/USR1/USR2/ALRM stop the running step with SIGINT first (v56k_aa_round.py and d3shots_memo.py run their finally blocks; v56k_bench.py has none" \
       "for a cancel and leaves DOOM 3 to put_back)"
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
refresh() {   # refresh <before what>: the step's hold, HOLD_MIN from now; false (and the step stops) if not
  [ "$DRY" = 1 ] && return 0
  local out
  out=$(python3 $GB hold --by "$HOLDBY" $HOLD_MIN "$HOLDWHY" 2>&1) \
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
    echo "DRY $what: ok${want:+ - $n bench run = $want cell}, nothing left the process"
  fi
}
fetch() {   # fetch <local log>: C:\retrogl.log now, never an older copy left from an earlier run
  rm -f "$1"
  run_step python3 $UG/icdlog.py fetch "$1" > /dev/null 2>&1 || echo "!!! icdlog fetch $(basename "$1")"
  if [ -f "$1" ]; then
    echo "  $(basename "$1"): $(grep -a -c 'DllMain PROCESS_ATTACH' "$1") process(es), $(wc -l < "$1") lines," \
         "$(grep -a -c '^nv10 totals:' "$1") 'nv10 totals:' line(s)"
    grep -a -m1 '^nv10: mode ' "$1" | cut -c1-170 | sed 's/^/    /'
    grep -a -m1 '^nv10 memo: ' "$1" | cut -c1-120 | sed 's/^/    /'
    grep -a '^nv10 memo totals: ' "$1" | tail -1 | cut -c1-240 | sed 's/^/    /'
    grep -a '^nv10 totals:' "$1" | tail -1 | sed 's/^nv10 totals: [^)]*) - /nv10 totals (last): /' | cut -c1-330 | sed 's/^/    /'
    grep -a '^nv10 p4:' "$1" | tail -1 | cut -c1-200 | sed 's/^/    /'
    grep -a '^nv10 ratio:' "$1" | tail -1 | sed 's/^.*Not drawn: /nv10 ratio (last), not drawn: /' | cut -c1-200 | sed 's/^/    /'
  fi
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
look() {   # look <before what>: ONE boxbusy.py look before the step starts something on the box (a piece - the
           # first one safe-reboots it -, the ICD for the pictures, a picture run); anything but idle stops the step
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
    echo "DRY (not run): python3 $GG --host $HOST --mine <$MINE while the step's DOOM 3 may run, else none> (after $1;" \
         "exit 1 = DOOM 3 still running, 4 = a game the step did not start runs - someone else's, never closed: the step stops)"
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
prof_cells() {   # prof_cells <cell>: a cells file holding that profiled cell only, for gatebox.py profclear/proffetch
                 # (they act on every RETROGL_PROF cell a file names, and the other profiled cell has not run yet)
  python3 -c "import json,sys; c=[x for x in json.load(open(sys.argv[1])) if x[0]==sys.argv[2]]
assert len(c)==1, sys.argv[2]; json.dump(c, open(sys.argv[3], 'w'), indent=1)" $E/cells_memo.json "$1" "$2"
}
piece() {   # piece <cell> <arm> [--no-reboot]: one v56k_aa_round invocation for ONE cell, its ICD log, (O, M, Q) a probe
  local cell=$1 arm=$2 nr=${3:-} rc=0 what pc=""
  case $arm in
    W) what="warm-up, O's knobs - not a result";;
    Q) what="M under RETROGL_PROF - not a result";;
    *) what="arm $arm";;
  esac
  case $arm in Q) pc=$E/prof_cells_$cell.json;; esac
  echo "== piece $cell $(date +%H:%M:%S): $what, V56K_CLEANROOM_ICD=$(basename $DI)${nr:+ $nr}$([ -z "$nr" ] && echo ' - safe-reboots first (cfg 5, the one clean boot)')"
  if [ "$DRY" = 1 ]; then
    echo "$cell" >> $DRYDIR/steps.txt
    look "piece $cell"
    echo "DRY (not run): the DLL's full md5 again (di_ok: $DI_MD5, or the step stops)"
    if [ -n "$pc" ]; then
      prof_cells $cell $DRYDIR/prof_cells_$cell.json \
        || { echo "!!! DRY: prof_cells $cell gave no single-cell file"; DRYBAD=1; }
      echo "DRY (not run): prof_cells $cell $pc ($(python3 -c "import json,sys; c=json.load(open(sys.argv[1])); e=c[0][4]; print(len(c), 'cell,', [e[k+1] for k in range(len(e)-1) if e[k]=='--env' and e[k+1].startswith('RETROGL_PROF=')][0])" $DRYDIR/prof_cells_$cell.json));" \
           "python3 $GB profclear $pc > $E/prof_clear_$cell.txt (C:\\RETRO_AGENT\\cr listed, the profile and its .stk not" \
           "there; else $cell is skipped, said)"
    fi
    echo "DRY (not run): python3 $UG/icdlog.py clear"
    V56K_CLEANROOM_ICD=$DI python3 $GUARD scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
      --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_memo.json \
      --only $cell --outdir $DRYDIR/round_memo/$cell --dry-run > $DRYDIR/round_memo.$cell.plan 2>&1
    rc=$?
    dry_check "piece $cell plan ($what${nr:+, $nr}, hold $HOLD_MIN min)" $DRYDIR/round_memo.$cell.plan $rc 1
    echo "DRY (not run): V56K_CLEANROOM_ICD=$DI python3 scripts/benchmarks/v56k_aa_round.py --host $HOST" \
         "--cfg 5 $nr${nr:+ }--stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file" \
         "$E/cells_memo.json --only $cell --outdir $E/round_memo/$cell > $E/round_memo/$cell.log 2>&1"
    [ -z "$nr" ] && echo "    which first: holds the box (its own name, another job's hold left alone), runs" \
                         "scripts/fleet/safe-reboot.py $HOST (activation check + PXE hold; refused = exit 2), waits" \
                         "for a PING, settles, waits out a GAMESYNC, reads Diag (SliAA, SliAALive, SliPersistAll, ClutRead ...)," \
                         "refuses on a running Glide game or a live AA session; cfg 5 arms nothing"
    echo "    and then runs, as the bench (planned under the guard, sed from the plan):"
    grep "v56k_bench.py --host $HOST " $DRYDIR/round_memo.$cell.plan | sed "s|$DRYDIR/round_memo|$E/round_memo|; s|^ *|      |"
    echo "    v56k_bench stages 0.1.111-nv10memo as C:\\WINDOWS\\system32\\retroicd.dll (read back), deletes C:\\retrogl.log, puts the CD key" \
         "back if needed, writes C:\\Games\\Doom3\\V56KBENCH.BAT and runs it; then v56k_aa_round's finally: diag read," \
         "the kernel's ring saved"
    echo "DRY (not run): python3 $UG/icdlog.py fetch $E/icdlog_$cell.log; redact $E/round_memo/$cell $E/round_memo/$cell.log" \
         "$E/icdlog_$cell.log (every 'guid set to' line; read back: none left); xz -k the piece's ring_cfg5.txt (xz -t)"
    [ -n "$pc" ] && echo "DRY (not run): python3 $GB proffetch $E/prof $pc > $E/prof_fetch_$cell.txt (DOWNLOAD" \
                         "the profile -> prof/$cell.txt, must start '# retrogl fxprof'; then DELETEd on the box)"
    case $arm in O|M|Q) probe "piece $cell";; esac
    return 0
  fi
  refresh "piece $cell" || return 1
  look "piece $cell" || return 1
  di_ok "piece $cell" || return 1
  if [ -n "$pc" ]; then
    prof_cells $cell $pc || { echo "!!! prof_cells $cell failed - $cell is SKIPPED"; return 0; }
    run_step python3 $GB profclear $pc > $E/prof_clear_$cell.txt 2>&1 \
      || { sed 's/^/  /' $E/prof_clear_$cell.txt; echo "!!! gatebox.py profclear rc=$? - $cell is SKIPPED (a profile there could not be told from this run's)"; return 0; }
    sed 's/^/  /' $E/prof_clear_$cell.txt
  fi
  run_step python3 $UG/icdlog.py clear > /dev/null 2>&1 || echo "!!! icdlog clear ($cell)"
  mkdir -p $E/round_memo
  MAYRUN=1      # the bench starts DOOM 3: from here until the piece ends with 0, a doom3.exe on the box may be the step's
  run_step V56K_CLEANROOM_ICD=$DI python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
    --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_memo.json \
    --only $cell --outdir $E/round_memo/$cell > $E/round_memo/$cell.log 2>&1 || { rc=$?; echo "!!! piece $cell rc=$rc"; }
  [ $rc = 0 ] && MAYRUN=0       # a cell that ran whole: the bench closed its DOOM 3 (graceful_kill) before it returned
  redact $E/round_memo/$cell $E/round_memo/$cell.log || fail=1
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT|safe-reboot|agent back" $E/round_memo/$cell.log | cut -c1-220
  fetch $E/icdlog_$cell.log
  [ -f $E/icdlog_$cell.log ] && { redact $E/icdlog_$cell.log || fail=1; }
  keep_rings
  if [ -n "$pc" ]; then
    run_step python3 $GB proffetch $E/prof $pc > $E/prof_fetch_$cell.txt 2>&1 \
      || echo "!!! gatebox.py proffetch rc=$? - the profile is reported missing (the fps are not results anyway)"
    sed 's/^/  /' $E/prof_fetch_$cell.txt
  fi
  case $arm in O|M|Q) probe "piece $cell";; esac
  return $rc
}
sys_di() {   # 0.1.111-nv10memo as the SYSTEM ICD for the pictures, read back (the last timed piece left it there: idempotent)
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $GG --host $HOST --mine <$MINE while the step's DOOM 3 may run, else none>" \
         "(games_gone.py exit 4 = someone else's game: not touched, the step stops)"
    look "the ICD for the pictures"
    echo "DRY (not run): the DLL's full md5 again (di_ok), then python3 $RESTORE --icd $DI --want $DI_MD5 (the system ICD only; read back)"
    return 0
  fi
  refresh "installing the ICD for the pictures" || return 1
  local g
  run_step python3 $GG --host $HOST --mine $(mine); g=$?
  if [ $g != 0 ]; then
    echo "!!! games_gone.py rc=$g$([ $g = 4 ] && echo ": a game the step did not start runs - someone else is using .124") - the system ICD is not touched"
    return 1
  fi
  MAYRUN=0
  look "the ICD for the pictures" || return 1
  di_ok "the ICD for the pictures" || return 1
  run_step python3 $RESTORE --icd $DI --want $DI_MD5
}
shots() {   # shots <arm> <tag> [--fbshot]: DOOM 3's own screenshots for one arm (d3shots_memo.py), then gone + probe
  local arm=$1 tag=$2 rc=0; shift 2
  echo "== shots $tag $(date +%H:%M:%S): arm $arm $*"
  if [ "$DRY" = 1 ]; then
    echo "shots:$tag" >> $DRYDIR/steps.txt
    look "shots $tag"
    python3 $GUARD $E/d3shots_memo.py --arm $arm --tag $tag "$@" --plan > $DRYDIR/shots_$tag.plan 2>&1
    rc=$?
    dry_check "shots $tag plan (arm $arm$([ $# -gt 0 ] && echo " $*"))" $DRYDIR/shots_$tag.plan $rc
    echo "DRY (not run): python3 $E/d3shots_memo.py --arm $arm --tag $tag $*${*:+ }--out $E/shots > $E/shots_$tag.log 2>&1, which sends:"
    sed -n '2,$p' $DRYDIR/shots_$tag.plan | grep -v "^GUARD:" | grep -v "^    | set " | cut -c1-260 | sed 's/^/    /'
    echo "DRY (not run): redact $E/shots $E/shots_$tag.log (DOOM 3's qconsole.log holds the 'guid set to' line)"
    gone "shots $tag"
    probe "shots $tag"
    return 0
  fi
  refresh "shots $tag" || return 1
  look "shots $tag" || return 1
  mkdir -p $E/shots
  MAYRUN=1      # d3shots_memo.py starts DOOM 3; it exits 0 only once it has closed it
  run_step python3 $E/d3shots_memo.py --arm $arm --tag $tag "$@" --out $E/shots > $E/shots_$tag.log 2>&1 \
    || { rc=$?; echo "!!! d3shots_memo.py $tag rc=$rc"; fail=1; }
  [ $rc = 0 ] && MAYRUN=0
  redact $E/shots $E/shots_$tag.log || fail=1
  grep -hE "^(system ICD|DOOM3|fbshot|[0-9] of 5|game log|closed|!!!|  nv10)" $E/shots_$tag.log | cut -c1-220
  gone "shots $tag" || return 1
  probe "shots $tag"
  return 0
}

# ---- DoomConfig.cfg's r_renderer and r_skipSpecular as found: the arms' +set of both is archived at every clean quit ----
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $E/d3cfg.py get > $E/d3cfg_before.txt and python3 $E/d3cfg.py get --cvar r_skipSpecular" \
       ">> $E/d3cfg_before.txt (each prints <cvar>: <value|absent|nofile>; the file itself is never printed or saved - it" \
       "holds com_guid, derived from the CD key; nofile only when DIRLIST of base\\ shows DOOM 3's .pk4 files and no" \
       "DoomConfig.cfg; a read that failed is exit 1: the step stops before any piece)"
else
  { run_step python3 $E/d3cfg.py get && run_step python3 $E/d3cfg.py get --cvar r_skipSpecular; } > $E/d3cfg_before.txt 2>&1 \
    && { D3CFG=$(sed -n 's/^r_renderer: \([A-Za-z0-9_]*\)$/\1/p' $E/d3cfg_before.txt | tail -1)
         D3SKIP=$(sed -n 's/^r_skipSpecular: \([A-Za-z0-9_]*\)$/\1/p' $E/d3cfg_before.txt | tail -1); }
  cat $E/d3cfg_before.txt
  [ -n "$D3CFG" ] && [ -n "$D3SKIP" ] \
    || stop "DoomConfig.cfg's r_renderer or r_skipSpecular could not be read, so it could not be put back"
fi

# ---- the timed pieces, then the pictures, then the profiled run ----
mapfile -t PIECES < $E/pieces_memo.txt
nr=""          # the first piece safe-reboots (the one clean cfg 5 boot); every later one is --no-reboot
for line in "${PIECES[@]}"; do
  read -r cell arm <<< "$line"
  case $arm in Q) continue;; esac
  [ $ok = 1 ] || break
  piece $cell $arm $nr || stop "piece $cell (arm $arm) did not finish"
  nr=--no-reboot
done
if [ $ok = 1 ]; then sys_di || stop "0.1.111-nv10memo could not be made the system ICD for the pictures"; fi
for st in "O o" "M m" "O o2"; do     # O, M, then O again: the run-to-run control memosum.py needs
  [ $ok = 1 ] || break
  shots $st
done
for line in "${PIECES[@]}"; do
  read -r cell arm <<< "$line"
  case $arm in Q) ;; *) continue;; esac
  [ $ok = 1 ] || break
  if [ "$NO_PROF" = 1 ]; then echo "== piece $cell skipped (NO_PROF=1)"; continue; fi
  piece $cell $arm --no-reboot || stop "piece $cell (arm $arm) did not finish"
done

if [ "$DRY" = 1 ]; then
  echo "== the dry run's own checks $(date +%H:%M:%S)"
  want_steps=$( { awk '$2 != "Q" {print $1}' $E/pieces_memo.txt; echo shots:o; echo shots:m; echo shots:o2
                  [ "$NO_PROF" = 1 ] || awk '$2 == "Q" {print $1}' $E/pieces_memo.txt; } )
  if [ "$want_steps" = "$(cat $DRYDIR/steps.txt)" ]; then
    echo "DRY: the steps run in the plan's order: $(tr '\n' ' ' < $DRYDIR/steps.txt)"
  else
    echo "!!! DRY: the steps planned are not the plan's: $(tr '\n' ' ' < $DRYDIR/steps.txt)"; DRYBAD=1
  fi
  V56K_CLEANROOM_ICD=$DI python3 $GUARD $E/icdpick_memo.py > $DRYDIR/icdpick.txt 2>&1
  rc=$?
  grep -E "^(  md5|replay|icd_downgrade|verify_driver|ICD PICK)" $DRYDIR/icdpick.txt | cut -c1-220 | sed 's/^/  /'
  grep -q "^ICD PICK: ok" $DRYDIR/icdpick.txt || rc=1
  dry_check "icdpick_memo.py (every stage_icd of every piece through the bench's own code, the downgrade guard ON)" $DRYDIR/icdpick.txt $rc
  V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$DI python3 $GUARD $E/icdpick_memo.py > $DRYDIR/icdpick_allow.txt 2>&1
  rc=$?
  if [ $rc = 1 ] && grep -q "V56K_ALLOW_ICD_DOWNGRADE=1 is set" $DRYDIR/icdpick_allow.txt; then
    echo "DRY icdpick_memo.py refuses V56K_ALLOW_ICD_DOWNGRADE=1 (this step must stage 0.1.111-nv10memo with the guard on): ok"
  else
    echo "!!! DRY icdpick_memo.py with V56K_ALLOW_ICD_DOWNGRADE=1: rc $rc, not the refusal"; DRYBAD=1
  fi
  for t in "d3shots_memo.py --selftest --work $DRYDIR/d3shots_selftest|the picture runner against a simulated box" \
           "d3cfg.py --selftest|the r_renderer and r_skipSpecular line edits, get against a simulated agent, the CD key's exit status" \
           "memosum.py --selftest --work $DRYDIR/cmp_selftest|the decision on good sets and the planted faults"; do
    cmdl=${t%%|*} why=${t#*|}
    python3 $GUARD $E/$cmdl > $DRYDIR/selftest_${cmdl%%.py*}.txt 2>&1
    rc=$?
    grep -E "^SELFTEST" $DRYDIR/selftest_${cmdl%%.py*}.txt | sed 's/^/  /'
    grep -q "^SELFTEST ok" $DRYDIR/selftest_${cmdl%%.py*}.txt || rc=1
    dry_check "${cmdl%% *} --selftest ($why)" $DRYDIR/selftest_${cmdl%%.py*}.txt $rc
  done
  python3 $GUARD $GG --selftest > $DRYDIR/selftest_games_gone.txt 2>&1
  rc=$?
  grep -E "^SELFTEST" $DRYDIR/selftest_games_gone.txt | sed 's/^/  /'
  grep -q "^SELFTEST ok" $DRYDIR/selftest_games_gone.txt || rc=1
  dry_check "games_gone.py --selftest (every wait/close decision, simulated box)" $DRYDIR/selftest_games_gone.txt $rc
  python3 $GUARD $BB --selftest > $DRYDIR/selftest_boxbusy.txt 2>&1
  rc=$?
  grep -E "^SELFTEST" $DRYDIR/selftest_boxbusy.txt | sed 's/^/  /'
  grep -q "^SELFTEST ok" $DRYDIR/selftest_boxbusy.txt || rc=1
  dry_check "boxbusy.py --selftest (every idle/busy/no-answer decision on canned looks: the preflight's box check)" $DRYDIR/selftest_boxbusy.txt $rc
  # icdprof runs i686-w64-mingw32-nm, a subprocess, so not under the guard; it reads files only
  python3 scripts/benchmarks/icdprof.py $PROFSMOKE --dll retroicd.dll=$DI --dll glide3x.dll=$G094G --top 5 \
    > $DRYDIR/icdprof_smoke.txt 2>&1
  rc=$?
  if [ $rc = 0 ] && grep -q "samples" $DRYDIR/icdprof_smoke.txt; then
    echo "DRY icdprof.py smoke on $(basename $PROFSMOKE) (a 0.1.105 DOOM 3 profile; resolved with 0.1.111-nv10memo's and system32's" \
         "symbol tables only to prove the path - the names are not that build's): ok, $(wc -l < $DRYDIR/icdprof_smoke.txt) lines"
  else
    echo "!!! DRY icdprof.py smoke: rc $rc"; DRYBAD=1; tail -3 $DRYDIR/icdprof_smoke.txt | sed 's/^/    /'
  fi
  for f in $UG/icdlog.py $TG/box_state.py $RESTORE $GB $LG $KS $GG $BB scripts/fleet/deployhold.py scripts/benchmarks/icdprof.py \
           $E/mkcells_memo.py $E/icdpick_memo.py $E/d3shots_memo.py $E/d3cfg.py $E/memosum.py; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  bash -n "$0" || { echo "!!! DRY: run_step.sh does not parse"; DRYBAD=1; }
  bash -n $E/checks/dryrun.sh || { echo "!!! DRY: checks/dryrun.sh does not parse"; DRYBAD=1; }
  echo "DRY: every script the step runs parses (ast; bash -n)"
  # the redaction on a planted DOOM 3 log: CRLF kept, every guid line replaced (one holding r and a backslash),
  # a second pass a no-op - and the step's own redact_all reaches a piece's round folder, its ICD log and a picture run
  RD=$DRYDIR/redact
  rm -rf -- "$RD"; mkdir -p "$RD/round_memo/a1/a1" "$RD/shots"
  printf 'a line\r\nguid set to Arxr\\zQ9r\r\nnext\r\n' > $RD/round_memo/a1/a1/doom3-retrogl_640x480_32_cfg5.log
  printf 'guid set to ZZr9\n' > $RD/round_memo/a1.log
  printf 'x\nguid set to QQ\n' > $RD/icdlog_a1.log
  printf 'guid set to WW\r\n' > $RD/shots/d_qconsole.log
  out=$( E=$RD; redact_all 2>&1 ); rc=$?
  sum1=$(cat $RD/round_memo/a1/a1/doom3-retrogl_640x480_32_cfg5.log $RD/round_memo/a1.log $RD/icdlog_a1.log $RD/shots/d_qconsole.log | md5sum)
  ( E=$RD; redact_all ) > /dev/null 2>&1 || rc=1
  sum2=$(cat $RD/round_memo/a1/a1/doom3-retrogl_640x480_32_cfg5.log $RD/round_memo/a1.log $RD/icdlog_a1.log $RD/shots/d_qconsole.log | md5sum)
  if [ $rc = 0 ] && [ "$sum1" = "$sum2" ] \
     && [ "$(cat $RD/round_memo/a1/a1/doom3-retrogl_640x480_32_cfg5.log)" = "$(printf 'a line\r\nguid set to <redacted>\r\nnext\r')" ] \
     && [ "$(cat $RD/round_memo/a1.log)" = "guid set to <redacted>" ] \
     && [ "$(cat $RD/icdlog_a1.log)" = "$(printf 'x\nguid set to <redacted>')" ] \
     && [ "$(cat $RD/shots/d_qconsole.log)" = "$(printf 'guid set to <redacted>\r')" ] \
     && ! grep -rqa 'Arxr\|ZZr9\|QQ\|WW' $RD; then
    echo "DRY redact_all on planted DOOM 3 logs (a round, its log, an ICD log, a picture run's qconsole.log): ok -" \
         "every guid line replaced (CRLF kept), a second pass changes nothing"
  else
    echo "!!! DRY redact_all on planted DOOM 3 logs: rc $rc - $out"; DRYBAD=1
  fi
  rm -rf -- "$RD"
  # end_hold both ways, through the REAL gatebox.py and deployhold.py under the guard, against a scratch hold
  # folder (GBHDIR; never the fleet's): deployhold itself checks KEEP_MIN against its maximum (it refuses a
  # hold over 720 min - a 1440 min "keep" would silently leave only put_back's 60 min one)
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
  # boxbusy.py, restore_icd.py, d3cfg.py, box_state.py, local_glides_oos.py, gatebox.py) and python3 itself by a
  # shim that refuses any script that is not a stub - so nothing real runs and nothing can reach the box.
  # MAYRUN is 1 in a case unless it says MAYRUN=0 (the step's DOOM 3 known gone: games_gone.py --mine none)
  SIM=$DRYDIR/putback_sim
  rm -rf -- "$SIM"; mkdir -p "$SIM/bin"
  cat > $SIM/stub.py <<'STUB'
import os, sys
name = os.path.basename(sys.argv[0])[:-3]
if name == "d3cfg":
    name += "_" + sys.argv[1]
    if sys.argv[1] == "put":
        name += ":" + (sys.argv[sys.argv.index("--cvar") + 1] if "--cvar" in sys.argv else "r_renderer")
elif name == "games_gone":
    name += (":" + sys.argv[sys.argv.index("--mine") + 1]) if "--mine" in sys.argv else ":ALL"
elif name == "gatebox":
    name += "_" + sys.argv[1] + (":" + sys.argv[4] if sys.argv[1] == "hold" else "")
# SIM_<NAME> for one call's own name (SIM_D3CFG_PUT_R_SKIPSPECULAR), else SIM_<TOOL> (SIM_D3CFG_PUT)
seq = os.environ.get("SIM_" + name.replace(":", "_").upper(),
                     os.environ.get("SIM_" + name.split(":")[0].upper(), "0")).split(",")
n_path = os.path.join(os.environ["SIM_DIR"], name.replace(":", "_") + ".n")
n = int(open(n_path).read()) if os.path.exists(n_path) else 0
open(n_path, "w").write(str(n + 1))
rc = int(seq[min(n, len(seq) - 1)])
with open(os.environ["SIM_LOG"], "a") as fh:
    fh.write(f"{name}={rc}\n")
if name == "box_state":
    print(os.environ.get("SIM_BOX_STATE_OUT", "state A"))
if name == "kmd_state":
    print(os.environ.get("SIM_KMD_OUT", "kmd A"))
sys.exit(rc)
STUB
  for n in games_gone boxbusy restore_icd d3cfg box_state local_glides_oos kmd_state gatebox; do cp $SIM/stub.py $SIM/$n.py; done
  printf '#!/bin/bash\ncase "$1" in "%s"/*.py) exec "%s" "$@";; esac\necho "REFUSED=python3 $*" >> "%s/calls.txt"\nexit 97\n' \
    "$SIM" "$(command -v python3)" "$SIM" > $SIM/bin/python3
  chmod +x $SIM/bin/python3
  sim() {   # sim <what> <want put_back rc> <want KEEP_HOLD> <want calls> [SIM_<TOOL>=rc,rc... ...]
    local what=$1 wkeep=$3 want="$2 $3 $4" got; shift 4
    rm -f $SIM/*.n $SIM/calls.txt
    echo "state A" > $SIM/box_state_before.txt
    echo "kmd A" > $SIM/kmd_before.txt
    got=$( MAYRUN=1; export SIM_DIR=$SIM SIM_LOG=$SIM/calls.txt "$@"; PATH=$SIM/bin:$PATH
           E=$SIM GG=$SIM/games_gone.py BB=$SIM/boxbusy.py RESTORE=$SIM/restore_icd.py TG=$SIM LG=$SIM/local_glides_oos.py
           KS=$SIM/kmd_state.py GB=$SIM/gatebox.py G0= GBHDIR= RETRY_WAIT=0 D3CFG=best D3SKIP=0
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
  puts="d3cfg_put:r_renderer=0 d3cfg_put:r_skipSpecular=0"
  read_tail="box_state=0 local_glides_oos=0 kmd_state=0"
  ok_tail="d3cfg_key=0 $puts $read_tail"
  sim "the box as found: released" 0 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0"
  sim "the step's DOOM 3 known gone (MAYRUN=0: --mine none), the box as found: released" 0 0 \
      "gatebox_hold:60=0 games_gone:none=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0" MAYRUN=0
  sim "DOOM 3 will not close (WM_CLOSE ignored): ICD untouched, key unchecked, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=1 games_gone:doom3.exe=1 $puts box_state=1 local_glides_oos=0 kmd_state=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=1 SIM_BOX_STATE=1
  sim "the agent gone: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=2 games_gone:doom3.exe=2 games_gone:doom3.exe=2 d3cfg_put:r_renderer=2 d3cfg_put:r_skipSpecular=2 box_state=2 local_glides_oos=2 kmd_state=2 gatebox_hold:720=0" \
      SIM_GAMES_GONE=2 SIM_D3CFG_PUT=2 SIM_BOX_STATE=2 SIM_LOCAL_GLIDES_OOS=2 SIM_KMD_STATE=2
  sim "DOOM 3 closes on the second try: restored, released" 0 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0" SIM_GAMES_GONE=1,0
  sim "restore_icd.py fails three times (DOOM 3 gone at the first try, so --mine none after it): hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=1 games_gone:none=0 boxbusy=0 restore_icd=1 games_gone:none=0 boxbusy=0 restore_icd=1 $ok_tail gatebox_hold:720=0" \
      SIM_RESTORE_ICD=1
  sim "box_state.py reads another state than before: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_hold:720=0" SIM_BOX_STATE_OUT="state B"
  sim "a glide3x.dll left beside a game: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 d3cfg_key=0 $puts box_state=0 local_glides_oos=1 kmd_state=0 gatebox_hold:720=0" \
      SIM_LOCAL_GLIDES_OOS=1
  sim "only DoomConfig's r_renderer not put back: a failure, released" 1 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 d3cfg_key=0 d3cfg_put:r_renderer=1 d3cfg_put:r_skipSpecular=0 $read_tail gatebox_release=0" \
      SIM_D3CFG_PUT_R_RENDERER=1
  sim "only DoomConfig's r_skipSpecular not put back: a failure, released" 1 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 d3cfg_key=0 d3cfg_put:r_renderer=0 d3cfg_put:r_skipSpecular=1 $read_tail gatebox_release=0" \
      SIM_D3CFG_PUT_R_SKIPSPECULAR=1
  sim "the CD key could not be put back: a failure, released" 1 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 d3cfg_key=1 $puts $read_tail gatebox_release=0" \
      SIM_D3CFG_KEY=1
  sim "the kernel pair reads otherwise than before (kmd_state.py): a failure, released" 1 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0" SIM_KMD_OUT="kmd B"
  sim "someone else's game runs (games_gone.py rc 4): nothing closed, nothing written (ICD, key, both cvars), no retry, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=4 $read_tail gatebox_hold:720=0" \
      SIM_GAMES_GONE=4
  sim "DOOM 3 will not close, then someone else's game (rc 1, then 4): no third try, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=4 $read_tail gatebox_hold:720=0" \
      SIM_GAMES_GONE=1,4
  sim "a DOOM 3 once the step's own was gone (MAYRUN=0, --mine none rc 4: a person's): nothing closed, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:none=4 $read_tail gatebox_hold:720=0" \
      MAYRUN=0 SIM_GAMES_GONE=4
  sim "no game, but a person at the box (boxbusy.py rc 1): nothing written, no retry, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=1 $read_tail gatebox_hold:720=0" \
      SIM_BOXBUSY=1
  sim "no game, the box could not be asked (boxbusy.py rc 2): nothing written, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=2 $read_tail gatebox_hold:720=0" \
      SIM_BOXBUSY=2
  if [ $SIMBAD = 0 ] && ! grep -q "REFUSED=" $DRYDIR/putback_sim.txt; then
    echo "DRY put_back + end_hold on stub tools: ok - $(grep -c '^  ok ' $DRYDIR/putback_sim.txt) cases (the hold KEPT" \
         "when the ICD, box_state.py or local_glides_oos.py is not as found, or someone else uses the box - games_gone.py" \
         "rc 4 or boxbusy.py not idle: nothing closed, nothing written, no retry; --mine $MINE while the step's DOOM 3" \
         "may run, --mine none once it is gone; the CD key checked once no DOOM 3 runs; r_renderer and r_skipSpecular" \
         "each put back; a changed kernel pair a failure)"
  else
    echo "!!! DRY put_back + end_hold on stub tools:"; DRYBAD=1
    sed 's/^/  /' $DRYDIR/putback_sim.txt
  fi
  rm -rf -- "$SIM"
  echo "DRY (not run): the end path - put_back: python3 $GB hold --by \"nv10memo/run_step.sh pid <pid>\" 60;" \
       "up to 3 x [python3 $GG --host $HOST --mine <$MINE while the step's DOOM 3 may run, else none>; python3 $BB $HOST;" \
       "python3 $RESTORE --icd $D100 --want $ICDW --local], $RETRY_WAIT s apart (games_gone.py exit 4 = someone else's" \
       "game runs, boxbusy.py not idle = someone at the box: no more tries, nothing closed, nothing written - the ICD," \
       "the key, the two cvars -, the hold KEPT); once no DOOM 3 runs: python3 $E/d3cfg.py key > $E/d3cfg_key.txt" \
       "(Doom3.ensure_key: the library's copy put back if base\\doomkey is not intact; never printed);" \
       "python3 $E/d3cfg.py put <r_renderer from d3cfg_before.txt> and python3 $E/d3cfg.py put <r_skipSpecular from" \
       "d3cfg_before.txt> --cvar r_skipSpecular >> $E/d3cfg_after.txt; python3 $TG/box_state.py > $E/box_state_after.txt" \
       "(cmp with box_state_before.txt); python3 $LG > $E/local_glides_after.txt; python3 $KS > $E/kmd_after.txt (cmp" \
       "with kmd_before.txt)"
  echo "DRY (not run): then CLEANED=1; redact_all; keep_rings; for p in m: [ -f $E/prof/\${p}_prof.txt ] && python3" \
       "scripts/benchmarks/icdprof.py $E/prof/\${p}_prof.txt --dll retroicd.dll=$DI --dll glide3x.dll=$G094G --top 200 >" \
       "$E/prof_\$p.txt; python3 $E/memosum.py $E > $E/memosum.txt"
  echo "DRY (not run): the EXIT trap - end_hold: python3 $GB release --by \"nv10memo/run_step.sh pid <pid>\" when" \
       "put_back found the box as found; when the ICD, box_state.py or local_glides_oos.py was not, or someone else used" \
       "the box: python3 $GB hold --by" \
       "\"nv10memo/run_step.sh pid <pid>\" $KEEP_MIN \"NOT PUT BACK - ...\" (the hold KEPT; exit 1)"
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
CLEANED=1
redact_all || fail=1
keep_rings
for p in m; do
  [ -f $E/prof/${p}_prof.txt ] || continue
  python3 scripts/benchmarks/icdprof.py $E/prof/${p}_prof.txt --dll retroicd.dll=$DI --dll glide3x.dll=$G094G --top 200 \
    > $E/prof_$p.txt 2>&1 || echo "!!! icdprof.py rc=$? (the profile stays in prof/${p}_prof.txt)"
  head -12 $E/prof_$p.txt | sed 's/^/  /'
done
python3 $E/memosum.py $E > $E/memosum.txt 2>&1 \
  || { echo "!!! memosum.py: RESULT INVALID - a cell, a log or a picture is missing or wrong (the answer does not stand)"; fail=1; }
cat $E/memosum.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
