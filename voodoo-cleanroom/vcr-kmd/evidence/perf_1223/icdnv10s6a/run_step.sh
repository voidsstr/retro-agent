#!/bin/bash
# The REDUCED S6 step for NV10 stage S4 on .124 (clean-room lane, 2026-12-23): DOOM 3's NV10 back end on
# our ICD (GL_NV_register_combiners emulated, opt-in RETROGL_NV10) ON SILICON FOR THE FIRST TIME. S4 draws
# P4, the specular exponent pass, in the "flat" mode; until now it has run on the host, in Wine and in
# Docker only (q2once perf_1223/icdnv10s4/README.md). Design: voodoo-cleanroom/docs/research/doom3-v5/
# impl-nv10-design.md section 7, "The .124 gate (S6)" - REDUCED to arms A, B and C at 640x480: D, E and F
# need S5's ratio and fold modes (README.md, "not in this step").
# Run once, 2026-12-23: INVALID, a person took the box over (README.md, "The 12-23 run"). NOT armed (no
#   READY file). Run it detached, from a worktree whose checkout HAS this run_step.sh, scripts/fleet/
#   boxbusy.py and games_gone.py's --mine none - NOT css-v5 at f9874b57, which has none of them (README.md,
#   "Run it") -, with S4's DLL copied in beside this file (never committed: md5 26623b36, from q2once's
#   perf_1223/icdnv10s4) and the 12-23 run's evidence moved aside (a real run refuses while it is here):
#   cd <that worktree>
#   setsid nohup bash voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/run_step.sh \
#     > voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a/run_step_$(date +%m%d_%H%M%S).log 2>&1 < /dev/null &
#   The log is DATED because the shell opens (and with `>` truncates) it before the step runs: a second
#   launch refused for an earlier run's evidence must not have destroyed that run's log first.
# THE ICD: opengl32_retail_v0.1.107-nv10_26623b36.dll, S4's DLL (copied here from q2once's
#   perf_1223/icdnv10s4, md5 26623b36, tag [voodoo-cleanroom 0.1.107-nv10]); with RETROGL_NV10 unset it
#   is 0.1.105. It goes on as the SYSTEM ICD (the bench's doom3:retrogl lane stages it, read back).
# ARMS (cells_s6a.json, made by mkcells_s6a.py; every cell doom3:retrogl 640x480x32, cfg 5, vsync off -
#   the bench's FX_GLIDE_SWAPINTERVAL=0 and +set r_swapInterval 0 -, --max-run 1800,
#   image_useNormalCompression 1 and an explicit r_renderer):
#     A = RETROGL_NV10 unset, r_renderer arb    regression arm (0.1.105's ARB path)
#     B = RETROGL_NV10=flat,  r_renderer arb    must equal A: the switch alone changes nothing for ARB
#     C = RETROGL_NV10=flat,  r_renderer nv10   the first NV10 result on silicon
#   in this order: d3_warm (A's knobs; not a result) a1 b1 c1 a2 b2 c2 a3 b3 c3, then the pictures, then
#   c_prof (C under RETROGL_PROF=C:\RETRO_AGENT\cr\prof_s6a_c.txt, RETROGL_PROF_FRAME=1000; resolved with
#   scripts/benchmarks/icdprof.py; NO_PROF=1 skips it, about 6 min).
# ONE clean cfg 5 boot (4 chips, no AA): the first piece (d3_warm) safe-reboots through v56k_aa_round.py
#   (activation check + PXE hold); every later piece is --no-reboot. One piece = one v56k_aa_round
#   invocation for ONE cell, --stop-on-cell-failure --no-shots, because the bench deletes C:\retrogl.log
#   as it stages a DOOM 3 cell: the ICD log ("nv10: mode", "nv10 totals:") is fetched after each piece.
# V56K_ALLOW_ICD_DOWNGRADE is NOT set anywhere: it exists to stop the bench staging an OLDER clean-room
#   build than one the box already runs, and 0.1.107-nv10 is a suffixed version - v56k_bench's _ver_tuple
#   reads it as None, so icd_downgrade never compares it (icdpick_s6a.py replays every stage and checks).
# PICTURES (d3shots_s6a.py, perf_1219/lsplit/d3shots_ls.py's method, S4 as the system ICD, read back):
#   arms A and C, DOOM 3's own screenshots at demo1 frames 300, 900, 1500, 1800 and 2100 (five waits,
#   +wait 300 600 600 300 300); for C one `vcrctl fbshot --clut` after the second screenshot, only when
#   Diag\ClutRead is armed and Diag reads SliAA 0 and SliAALive 0 (NO_FBSHOT=1 skips it).
# REFUSES TO START unless: no other job holds .124 (scripts/fleet/deployhold.py show); no CS:S job
#   (perf_1223/css_fs/css_fs_ab.py, css_fs/census_run.py), no queue step icd0106pgo/run_step.sh and no
#   other v56k bench process for .124 runs (anchored pgrep: a pattern never matches its own pgrep);
#   NOBODY IS USING .124: scripts/fleet/boxbusy.py --wait $BB_WAIT --every $BB_EVERY (300 and 60 s) - TWO
#   looks in a row, each one PROCLIST + one WINLIST, must find every process background and the focus on
#   the desktop, the agent's MINIMIZED console, the screensaver or nothing; not within 300 s (a person or
#   another job is there, or the box could not be asked) = exit 1: refused. One look is a snapshot, and
#   3 s after the 12-23 preflight the first piece safe-rebooted the box (2026-12-23: a person played
#   Quake 2 at the box while this step ran, and nothing had asked). The host-side checks run again after
#   the looks. And ONE MORE LOOK (boxbusy.py, kept in boxbusy.txt) BEFORE EVERY PIECE, before S4 goes on
#   for the pictures and before each picture run: busy or no answer stops the step, nothing more started;
#   box_state.py reads the state the step expects (system32 glide3x d2c099dc; ICD 0.1.100 aa5b20e2 in
#   system32 and beside Quake II and III); no glide3x.dll beside a game; no evidence of an earlier run here.
# THE BOX GOES BACK HOWEVER THE STEP ENDS: put_back = games_gone.py --mine <doom3.exe while a DOOM 3 the
#   step started may still run - MAYRUN: from the launch of a piece or a picture run until that ended with 0
#   or games_gone.py found no DOOM 3 -, else none: then EVERY game is someone else's, a person's DOOM 3
#   too> (the step's DOOM 3 only: wait, then WM_CLOSE; never forced; exit 4 = a game the step did not start
#   runs - the box is in use by someone else: nothing is closed, the ICD is NOT put back under them, no
#   second try, the hold is KEPT as below - the 2026-12-23 put-back would have closed a person's Quake 2),
#   then ONE boxbusy.py look (busy or no answer = as exit 4: nothing is written to the box), restore_icd.py
#   --icd 0.1.100 --want aa5b20e2 --local (three tries: the system ICD and each existing
#   game-local retrogl.dll, read back), d3cfg.py key (the CD key, the bench's own Doom3.ensure_key, once no
#   DOOM 3 runs), d3cfg.py put <the r_renderer DoomConfig.cfg held before> (neither while someone else uses
#   the box), box_state.py (its output must equal box_state_before.txt) and local_glides.py (both only read).
#   The end path runs it before it marks the step CLEANED,
#   the EXIT trap whenever the step ends before that. THEN THE AUTODEPLOY HOLD, LAST: released BY NAME
#   when put_back found the box as found where it matters to the next job (the ICD back, box_state.py
#   equal, no glide3x.dll beside a game) - and otherwise KEPT, refreshed to 720 min (deployhold's maximum)
#   as "NOT PUT BACK ...", so autodeploy and every job that checks holds keep off .124 until a person puts
#   it back and releases it. (A DoomConfig r_renderer or a CD key not put back is said and fails the step,
#   but releases: DOOM 3 falls back from a missing renderer, and the bench checks the key before every
#   DOOM 3 launch and refuses one it cannot fix.)
# SIGNALS: INT/TERM/HUP/USR1/USR2/ALRM stop the running step with SIGINT first, then put the box back. On
#   that SIGINT, v56k_aa_round.py and d3shots_s6a.py run their finally blocks (aa_round: the Diag read and
#   the kernel's ring - cfg 5 armed nothing; d3shots: one WM_CLOSE to its DOOM 3 by pid if it is still
#   open, its batch deleted).
#   v56k_bench.py HAS NO CLEANUP ON A CANCEL: its cell loop catches Exception only, and the cancel asyncio
#   makes of a SIGINT is a BaseException - so the cancel goes straight through it: DOOM 3 is left running,
#   not closed, and its CD key is not checked after it (the bench's finally blocks only close its agent
#   connections, set the key file read-only again and remove its lock). put_back's games_gone.py --mine
#   doom3.exe (MAYRUN is still 1 then) closes it (300 s, WM_CLOSE, 120 s; never forced) and its d3cfg.py
#   key checks the key. The step's own games_gone.py calls (before the pictures' ICD, after each picture
#   run) pass --mine the same way: someone else's game there stops the step, untouched.
# About 1 h 25 min (1 h 19 min with NO_PROF=1); the hold is 300 min, refreshed before every step.
# Exit 1 when a step did not finish, the box was not put back as found, or cmp_s6a.py says RESULT:
# INVALID; A != B, a C with a bad counter or a missing frame is the answer (RESULT: VALID - NOT PASSED).
# DRY_RUN=1: NO BOX CONTACT AT ALL, no hold written. Every piece planned through v56k_aa_round.py --dry-run
# under ../icd0106/checks/guard.py (which stops a run that tries to leave the process); every stage's ICD
# choice and downgrade guard replayed (icdpick_s6a.py); the picture runs printed (d3shots_s6a.py --plan);
# the selftests of d3shots_s6a.py, d3cfg.py, cmp_s6a.py, games_gone.py and boxbusy.py; end_hold both ways
# (kept / released) through the real gatebox.py and deployhold.py against a SCRATCH hold folder in dryrun/
# (never the fleet's; removed at the end); put_back on stub tools (its decisions, 15 cases); the preflight's
# host-side checks run for real and only REPORTED (boxbusy.py's looks at the box are printed, not taken);
# every box step printed instead of taken. It ends
# with "DRY RUN OK" only when every check passed. Output beside it in dryrun/ (the plans) and, by
# convention, its stdout in dryrun.txt.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
exec 7>&1 8>&2   # the step's own output: a trap writes here, whatever the interrupted step's redirection
export PYTHONDONTWRITEBYTECODE=1   # no __pycache__ beside any script this step runs
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s6a
EV=voodoo-cleanroom/vcr-kmd/evidence
DS4=$PWD/$E/opengl32_retail_v0.1.107-nv10_26623b36.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
G094G=$PWD/$EV/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll   # system32's Glide, for icdprof's names
UG=$EV/perf_1220/ubcolor/gate
TG=$EV/perf_1220/trilist/gate
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
GB=$EV/perf_1221/icd0105/gatebox.py
LG=$EV/perf_1221/glide094i/local_glides.py
GG=$EV/perf_1223/icd0106/games_gone.py
MINE=doom3.exe       # games_gone.py --mine: the only game the step starts (doom3:retrogl cells, d3shots_s6a.py)
MAYRUN=0             # 1 while a DOOM 3 the STEP started may still run: set as a piece or a picture run starts, cleared
                     # when that ended with 0 (v56k_bench and d3shots_s6a.py close their own game) or games_gone.py
                     # found no DOOM 3. While it is 0 any doom3.exe on the box is someone else's (an image name is
                     # all games_gone.py sees: the step never learns the bench's DOOM 3 pid)
mine() {             # what games_gone.py --mine takes now: the step's DOOM 3 while it may run, otherwise none
  if [ "$MAYRUN" = 1 ]; then echo $MINE; else echo none; fi
}
BB=scripts/fleet/boxbusy.py
GUARD=$EV/perf_1223/icd0106/checks/guard.py
BF=$EV/perf_1223/icd0106/checks/benchfeat.py
PROFSMOKE=$EV/perf_1222/icd0105_d3redo/prof/d3_proof.txt   # a real DOOM 3 profile (0.1.105): the dry run's icdprof smoke
HOST=192.168.1.124
S4_MD5=26623b36 S4_TAG=0.1.107-nv10 ICDW=aa5b20e2
CELL_MIN=40          # v56k_aa_round --cell-timeout, in minutes (a cell takes 5-6)
HOLD_MIN=300         # the step's autodeploy hold, refreshed before every step
KEEP_MIN=720         # the hold KEPT when put_back left the box not as found: deployhold.MAX_MINUTES (12 h);
                     # it expires by itself after that, as every hold does
GBHDIR=""            # gatebox.py --hold-dir for the hold's end; empty = deployhold's own folder (the dry run's
                     # check of end_hold points it at a scratch folder, never at the fleet's)
KEEP_HOLD=0          # set by put_back: 1 = the box is NOT as found where it matters to the next job
HOLDBY="icdnv10s6a/run_step.sh pid $$"
HOLDWHY="NV10 S4 reduced S6 step (perf_1223/icdnv10s6a/run_step.sh)"
DRY=${DRY_RUN:-0}
NO_PROF=${NO_PROF:-0}
NO_FBSHOT=${NO_FBSHOT:-0}
STOP_WAIT=${GATE_STOP_WAIT:-180}
RETRY_WAIT=${GATE_RETRY_WAIT:-60}
md5is() { [ "$(md5sum < "$1" | cut -c1-8)" = "$2" ] || { echo "!!! $1 is not $2 - not run"; exit 1; }; }
for f in $DS4 $D100 $G094G; do [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }; done
md5is "$DS4" $S4_MD5
md5is "$D100" $ICDW
md5is "$G094G" d2c099dc
grep -a -q -F "[voodoo-cleanroom $S4_TAG]" "$DS4" || { echo "!!! $DS4 does not name $S4_TAG - not run"; exit 1; }
for f in $UG/icdlog.py $TG/box_state.py $RESTORE $GB $LG $GG $GUARD $BF $PROFSMOKE \
         $E/mkcells_s6a.py $E/cells_s6a.json $E/pieces_s6a.txt $E/icdpick_s6a.py $E/d3shots_s6a.py \
         $E/d3cfg.py $E/cmp_s6a.py scripts/benchmarks/v56k_aa_round.py scripts/benchmarks/v56k_bench.py \
         scripts/benchmarks/icdprof.py scripts/fleet/deployhold.py $BB; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
G0=; [ "$DRY" = 1 ] && G0=$GUARD     # a dry run runs these two checks under the guard too
python3 $G0 $E/mkcells_s6a.py --check > /dev/null 2>&1 \
  || { python3 $G0 $E/mkcells_s6a.py --check; echo "!!! cells_s6a.json / pieces_s6a.txt are not the plan - not run"; exit 1; }
python3 $G0 $BF \
  || { echo "!!! scripts/benchmarks/v56k_bench.py is not master's: no 60 s DOOM 3 close or no CD-key guard - not run"; exit 1; }
LEFT=""
for x in $E/round_s6a $E/shots $E/shots_*.log $E/icdlog_*.log $E/prof $E/prof_*.txt $E/cmp_s6a.txt $E/sheets \
         $E/alive.txt $E/boxbusy.txt $E/box_state_*.txt $E/local_glides_*.txt $E/d3cfg_*.txt $E/preflight.txt; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
if [ -n "$LEFT" ] && [ "$DRY" != 1 ]; then
  echo "!!! evidence of an earlier run of this step is here - move it aside (it is evidence) - not run:$LEFT"
  exit 1
fi
[ -n "$LEFT" ] && echo "DRY: a real run would REFUSE now - an earlier run's evidence is here:$LEFT"
echo "start $(date +%H:%M:%S)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"
echo "S4 = $(basename $DS4) ($S4_MD5, $S4_TAG); put back at the end: $(basename $D100) ($ICDW)"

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
  for pat in '^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?css_fs/css_fs_ab\.py( |$)' \
             '^([^ ]*/)?python[0-9.]*( -[^ ]+)* ([^ ]*/)?css_fs/census_run\.py( |$)' \
             '^([^ ]*/)?bash ([^ ]*/)?[^ ]*icd0106pgo/run_step\.sh( |$)' \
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
  [ $why = 0 ] && echo "  no other job on .124: no hold, no CS:S job, no PGO step, no v56k bench for .124$([ "$DRY" = 1 ] \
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
  refuse() { echo "!!! $1 - not run"; rm -f $E/preflight.txt $E/box_state_before.txt $E/local_glides_before.txt; exit 1; }
  pf=$(preflight 2>&1) || { echo "$pf"; refuse ".124 is not free for this step"; }
  echo "$pf" | tee $E/preflight.txt
fi

# ---- the box as found: the state the step expects, or not run ----
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $TG/box_state.py > $E/box_state_before.txt (glide3x d2c099dc, ICD $ICDW in" \
       "system32 and beside Quake II and III, no glide3x.dll beside DOOM 3 / Quake II / III; any difference: not run)"
  echo "DRY (not run): python3 $LG > $E/local_glides_before.txt (no glide3x.dll beside any game, or not run)"
else
  python3 $TG/box_state.py > $E/box_state_before.txt 2>&1 \
    || { cat $E/box_state_before.txt; refuse ".124 is not glide3x d2c099dc + ICD 0.1.100 $ICDW"; }
  cat $E/box_state_before.txt
  python3 $LG > $E/local_glides_before.txt 2>&1 \
    || { cat $E/local_glides_before.txt; refuse "a glide3x.dll is already beside a game"; }
  cat $E/local_glides_before.txt
fi

# ---- every box step in its own session; the box put back however the step ends ----
CHILD=""      # the step running now: its pid = its process group = its session (setsid in a child)
CLEANED=0     # 1 once the end path has put the box back: the EXIT trap then only ends the hold (end_hold:
              # released, or kept when that put_back left the box not as found)
D3CFG=""      # DoomConfig.cfg's r_renderer as found (d3cfg.py get), put back by put_back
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
    echo "!!! $1: SIGINT to the running step (process group $pg) - v56k_aa_round.py and d3shots_s6a.py" \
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
put_back() {    # no game holding the ICD and nobody at the box, 0.1.100 back everywhere, the CD key, DoomConfig's
                # r_renderer back, the box read; 0 = as found. KEEP_HOLD=1 when what is not as found matters to the next job
  local bad=0 i g gone=0 inuse=0 b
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
             "the ICD the step found ($ICDW) is NOT put back (no more tries). Once nobody is (python3 $BB $HOST --wait" \
             "43200 --every 180 says IDLE): python3 $RESTORE --icd $D100 --want $ICDW --local, python3 $E/d3cfg.py key," \
             "python3 $E/d3cfg.py put ${D3CFG:-<r_renderer in d3cfg_before.txt>} and python3 $TG/box_state.py - and only" \
             "then python3 $GB release --by \"$HOLDBY\" (the hold is KEPT until then)"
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
           "runs. Nothing was closed and the ICD the step found ($ICDW) is NOT put back under them (no more tries)." \
           "Once they are done (python3 $BB $HOST --wait 43200 --every 180 says IDLE): python3 $GG --host $HOST" \
           "--mine $(mine), python3 $RESTORE --icd $D100 --want $ICDW --local, python3 $E/d3cfg.py key, python3" \
           "$E/d3cfg.py put ${D3CFG:-<r_renderer in d3cfg_before.txt>} and python3 $TG/box_state.py - and only then" \
           "python3 $GB release --by \"$HOLDBY\" (the hold is KEPT until then)"
      break
    else
      gone=0
      echo "!!! games_gone.py rc=$g (try $i of 3): $(case $g in 1) echo 'a game that loads the ICD is still running';; 2) echo 'the agent did not answer';; *) echo 'it did not finish';; esac) - the ICD is not touched while that is so"
    fi
    if [ $i = 3 ]; then
      bad=1 KEEP_HOLD=1
      echo "!!! the ICD the step found ($ICDW) was NOT put back: close DOOM 3 at the box, then" \
           "python3 $RESTORE --icd $D100 --want $ICDW --local, python3 $E/d3cfg.py key and python3" \
           "$TG/box_state.py - and only then python3 $GB release --by \"$HOLDBY\" (the hold is KEPT until then)"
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
  if [ -n "$D3CFG" ] && [ $inuse = 1 ]; then
    echo "!!! DoomConfig.cfg's r_renderer is NOT put back to $D3CFG: someone else is using .124, and nothing is" \
         "written to the box under them - python3 $E/d3cfg.py put $D3CFG once they are done"; bad=1
  elif [ -n "$D3CFG" ]; then
    run_step python3 $E/d3cfg.py put "$D3CFG" > $E/d3cfg_after.txt 2>&1 \
      || { echo "!!! d3cfg.py put $D3CFG rc=$? - DoomConfig.cfg's r_renderer is not as found (harmless: DOOM 3 falls back to its best path)"; bad=1; }
    sed 's/^/  /' $E/d3cfg_after.txt
  fi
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
    # S4 may still be the system ICD (DOOM 3 would not close), or box_state.py / local_glides.py did not
    # read the box as found: autodeploy, the q2once queue's next step and every job that checks holds must
    # keep off it until a person has put it back - so the hold stays, for as long as deployhold allows
    run_step python3 $G0 $GB ${GBHDIR:+--hold-dir "$GBHDIR"} hold --by "$HOLDBY" $KEEP_MIN \
      "NOT PUT BACK - S4 may still be the system ICD: $HOLDWHY - see its run_step log"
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
    [ $rc = 0 ] && rc=1
  fi
  end_hold
  exit $rc
}
dry_cleanup() {   # a dry run's bulky, regenerable output: the planned (empty) round folders, selftest sets and
                  # the scratch hold folder end_hold's check used
  [ -n "${DRYDIR:-}" ] || return 0
  rm -rf -- "$DRYDIR/round_s6a" "$DRYDIR/d3shots_selftest" "$DRYDIR/cmp_selftest" "$DRYDIR/holds"
}
if [ "$DRY" = 1 ]; then
  trap dry_cleanup EXIT
  echo "DRY (not run): python3 $GB hold --by \"icdnv10s6a/run_step.sh pid <pid>\" $HOLD_MIN \"$HOLDWHY\"" \
       "(refreshed to $HOLD_MIN min before every step; exit 3 = another job's hold is live: not run) + traps:" \
       "EXIT puts the box back unless the end path did (games_gone.py --mine <$MINE while the step's DOOM 3 may run," \
       "else none>; boxbusy.py; restore_icd.py --icd $(basename $D100) --want $ICDW --local, three tries; d3cfg.py key;" \
       "d3cfg.py put <r_renderer found>; box_state.py = before; local_glides.py), then releases the hold by name - or" \
       "KEEPS it for $KEEP_MIN min (NOT PUT BACK) when the ICD, box_state.py or local_glides.py is not as found, or" \
       "someone else uses the box (games_gone.py rc 4, or boxbusy.py not idle: nothing is written then);" \
       "INT/TERM/HUP/USR1/USR2/ALRM stop the running step with SIGINT first (v56k_aa_round.py and d3shots_s6a.py run their finally blocks; v56k_bench.py has none" \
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
    grep -a '^nv10 totals:' "$1" | tail -1 | sed 's/^nv10 totals: [^)]*) - /nv10 totals (last): /' | cut -c1-330 | sed 's/^/    /'
    grep -a '^nv10 p4:' "$1" | tail -1 | cut -c1-200 | sed 's/^/    /'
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
           # first one safe-reboots it -, S4 for the pictures, a picture run); anything but idle stops the step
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
piece() {   # piece <cell> <arm> [--no-reboot]: one v56k_aa_round invocation for ONE cell, its ICD log, (C) a probe
  local cell=$1 arm=$2 nr=${3:-} rc=0 what
  case $arm in
    W) what="warm-up, A's knobs - not a result";;
    P) what="C under RETROGL_PROF - not a result";;
    *) what="arm $arm";;
  esac
  echo "== piece $cell $(date +%H:%M:%S): $what, V56K_CLEANROOM_ICD=$(basename $DS4)${nr:+ $nr}$([ -z "$nr" ] && echo ' - safe-reboots first (cfg 5, the one clean boot)')"
  if [ "$DRY" = 1 ]; then
    echo "$cell" >> $DRYDIR/steps.txt
    look "piece $cell"
    [ $arm = P ] && echo "DRY (not run): python3 $GB profclear $E/cells_s6a.json > $E/prof_clear.txt" \
                         "(C:\\RETRO_AGENT\\cr listed, prof_s6a_c.txt and its .stk not there; else c_prof is skipped, said)"
    echo "DRY (not run): python3 $UG/icdlog.py clear"
    V56K_CLEANROOM_ICD=$DS4 python3 $GUARD scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
      --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_s6a.json \
      --only $cell --outdir $DRYDIR/round_s6a/$cell --dry-run > $DRYDIR/round_s6a.$cell.plan 2>&1
    rc=$?
    dry_check "piece $cell plan ($what${nr:+, $nr}, hold $HOLD_MIN min)" $DRYDIR/round_s6a.$cell.plan $rc 1
    echo "DRY (not run): V56K_CLEANROOM_ICD=$DS4 python3 scripts/benchmarks/v56k_aa_round.py --host $HOST" \
         "--cfg 5 $nr${nr:+ }--stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file" \
         "$E/cells_s6a.json --only $cell --outdir $E/round_s6a/$cell > $E/round_s6a/$cell.log 2>&1"
    [ -z "$nr" ] && echo "    which first: holds the box (its own name, another job's hold left alone), runs" \
                         "scripts/fleet/safe-reboot.py $HOST (activation check + PXE hold; refused = exit 2), waits" \
                         "for a PING, settles, waits out a GAMESYNC, reads Diag (SliAA, SliAALive, SliPersistAll, ClutRead ...)," \
                         "refuses on a running Glide game or a live AA session; cfg 5 arms nothing"
    echo "    and then runs, as the bench (planned under the guard, sed from the plan):"
    grep "v56k_bench.py --host $HOST " $DRYDIR/round_s6a.$cell.plan | sed "s|$DRYDIR/round_s6a|$E/round_s6a|; s|^ *|      |"
    echo "    v56k_bench stages S4 as C:\\WINDOWS\\system32\\retroicd.dll (read back), deletes C:\\retrogl.log, puts the CD key" \
         "back if needed, writes C:\\Games\\Doom3\\V56KBENCH.BAT and runs it; then v56k_aa_round's finally: diag read," \
         "the kernel's ring saved"
    echo "DRY (not run): python3 $UG/icdlog.py fetch $E/icdlog_$cell.log"
    [ $arm = P ] && echo "DRY (not run): python3 $GB proffetch $E/prof $E/cells_s6a.json > $E/prof_fetch.txt (DOWNLOAD" \
                         "C:\\RETRO_AGENT\\cr\\prof_s6a_c.txt -> prof/c_prof.txt, must start '# retrogl fxprof'; then DELETEd on the box)"
    case $arm in C|P) probe "piece $cell";; esac
    return 0
  fi
  refresh "piece $cell" || return 1
  look "piece $cell" || return 1
  if [ $arm = P ]; then
    run_step python3 $GB profclear $E/cells_s6a.json > $E/prof_clear.txt 2>&1 \
      || { sed 's/^/  /' $E/prof_clear.txt; echo "!!! gatebox.py profclear rc=$? - c_prof is SKIPPED (a profile there could not be told from this run's)"; return 0; }
    sed 's/^/  /' $E/prof_clear.txt
  fi
  run_step python3 $UG/icdlog.py clear > /dev/null 2>&1 || echo "!!! icdlog clear ($cell)"
  mkdir -p $E/round_s6a
  MAYRUN=1      # the bench starts DOOM 3: from here until the piece ends with 0, a doom3.exe on the box may be the step's
  run_step V56K_CLEANROOM_ICD=$DS4 python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
    --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_s6a.json \
    --only $cell --outdir $E/round_s6a/$cell > $E/round_s6a/$cell.log 2>&1 || { rc=$?; echo "!!! piece $cell rc=$rc"; }
  [ $rc = 0 ] && MAYRUN=0       # a cell that ran whole: the bench closed its DOOM 3 (graceful_kill) before it returned
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT|safe-reboot|agent back" $E/round_s6a/$cell.log | cut -c1-220
  fetch $E/icdlog_$cell.log
  if [ $arm = P ]; then
    run_step python3 $GB proffetch $E/prof $E/cells_s6a.json > $E/prof_fetch.txt 2>&1 \
      || echo "!!! gatebox.py proffetch rc=$? - the profile is reported missing (the fps are not results anyway)"
    sed 's/^/  /' $E/prof_fetch.txt
  fi
  case $arm in C|P) probe "piece $cell";; esac
  return $rc
}
sys_s4() {   # S4 as the SYSTEM ICD for the pictures, read back (the last timed piece left it there: idempotent)
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $GG --host $HOST --mine <$MINE while the step's DOOM 3 may run, else none>" \
         "(games_gone.py exit 4 = someone else's game: not touched, the step stops)"
    look "S4 for the pictures"
    echo "DRY (not run): python3 $RESTORE --icd $DS4 --want $S4_MD5 (the system ICD only; read back)"
    return 0
  fi
  refresh "installing S4 for the pictures" || return 1
  local g
  run_step python3 $GG --host $HOST --mine $(mine); g=$?
  if [ $g != 0 ]; then
    echo "!!! games_gone.py rc=$g$([ $g = 4 ] && echo ": a game the step did not start runs - someone else is using .124") - the system ICD is not touched"
    return 1
  fi
  MAYRUN=0
  look "S4 for the pictures" || return 1
  run_step python3 $RESTORE --icd $DS4 --want $S4_MD5
}
shots() {   # shots <arm> <tag> [--fbshot]: DOOM 3's own screenshots for one arm (d3shots_s6a.py), then gone + probe
  local arm=$1 tag=$2 rc=0; shift 2
  echo "== shots $tag $(date +%H:%M:%S): arm $arm $*"
  if [ "$DRY" = 1 ]; then
    echo "shots:$tag" >> $DRYDIR/steps.txt
    look "shots $tag"
    python3 $GUARD $E/d3shots_s6a.py --arm $arm --tag $tag "$@" --plan > $DRYDIR/shots_$tag.plan 2>&1
    rc=$?
    dry_check "shots $tag plan (arm $arm$([ $# -gt 0 ] && echo " $*"))" $DRYDIR/shots_$tag.plan $rc
    echo "DRY (not run): python3 $E/d3shots_s6a.py --arm $arm --tag $tag $*${*:+ }--out $E/shots > $E/shots_$tag.log 2>&1, which sends:"
    sed -n '2,$p' $DRYDIR/shots_$tag.plan | grep -v "^GUARD:" | grep -v "^    | set " | cut -c1-260 | sed 's/^/    /'
    gone "shots $tag"
    probe "shots $tag"
    return 0
  fi
  refresh "shots $tag" || return 1
  look "shots $tag" || return 1
  mkdir -p $E/shots
  MAYRUN=1      # d3shots_s6a.py starts DOOM 3; it exits 0 only once it has closed it
  run_step python3 $E/d3shots_s6a.py --arm $arm --tag $tag "$@" --out $E/shots > $E/shots_$tag.log 2>&1 \
    || { rc=$?; echo "!!! d3shots_s6a.py $tag rc=$rc"; fail=1; }
  [ $rc = 0 ] && MAYRUN=0
  grep -hE "^(system ICD|DOOM3|fbshot|[0-9] of 5|game log|closed|!!!|  nv10)" $E/shots_$tag.log | cut -c1-220
  gone "shots $tag" || return 1
  probe "shots $tag"
  return 0
}

# ---- DoomConfig.cfg's r_renderer as found: the arms' +set r_renderer is archived at every clean quit ----
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $E/d3cfg.py get > $E/d3cfg_before.txt (prints r_renderer: <value|absent|nofile>; the file itself" \
       "is never printed or saved - it holds com_guid, derived from the CD key; nofile only when DIRLIST of base\\ shows" \
       "DOOM 3's .pk4 files and no DoomConfig.cfg; a read that failed is exit 1: the step stops before any piece)"
else
  run_step python3 $E/d3cfg.py get > $E/d3cfg_before.txt 2>&1 \
    && D3CFG=$(sed -n 's/^r_renderer: \([A-Za-z0-9_]*\)$/\1/p' $E/d3cfg_before.txt | tail -1)
  cat $E/d3cfg_before.txt
  [ -n "$D3CFG" ] || stop "DoomConfig.cfg's r_renderer could not be read, so it could not be put back"
fi

# ---- the timed pieces, then the pictures, then the profiled run ----
mapfile -t PIECES < $E/pieces_s6a.txt
nr=""          # the first piece safe-reboots (the one clean cfg 5 boot); every later one is --no-reboot
for line in "${PIECES[@]}"; do
  read -r cell arm <<< "$line"
  [ "$arm" = P ] && continue
  [ $ok = 1 ] || break
  piece $cell $arm $nr || stop "piece $cell (arm $arm) did not finish"
  nr=--no-reboot
done
if [ $ok = 1 ]; then sys_s4 || stop "S4 could not be made the system ICD for the pictures"; fi
if [ $ok = 1 ]; then shots A a; fi
if [ $ok = 1 ]; then
  if [ "$NO_FBSHOT" = 1 ]; then shots C c; else shots C c --fbshot; fi
fi
for line in "${PIECES[@]}"; do
  read -r cell arm <<< "$line"
  [ "$arm" = P ] || continue
  [ $ok = 1 ] || break
  if [ "$NO_PROF" = 1 ]; then echo "== piece $cell skipped (NO_PROF=1)"; continue; fi
  piece $cell $arm --no-reboot || stop "piece $cell (arm $arm) did not finish"
done

if [ "$DRY" = 1 ]; then
  echo "== the dry run's own checks $(date +%H:%M:%S)"
  want_steps=$( { awk '$2 != "P" {print $1}' $E/pieces_s6a.txt; echo shots:a; echo shots:c
                  [ "$NO_PROF" = 1 ] || awk '$2 == "P" {print $1}' $E/pieces_s6a.txt; } )
  if [ "$want_steps" = "$(cat $DRYDIR/steps.txt)" ]; then
    echo "DRY: the steps run in the plan's order: $(tr '\n' ' ' < $DRYDIR/steps.txt)"
  else
    echo "!!! DRY: the steps planned are not the plan's: $(tr '\n' ' ' < $DRYDIR/steps.txt)"; DRYBAD=1
  fi
  V56K_CLEANROOM_ICD=$DS4 python3 $GUARD $E/icdpick_s6a.py > $DRYDIR/icdpick.txt 2>&1
  rc=$?
  grep -E "^(  md5|replay|icd_downgrade|verify_driver|ICD PICK)" $DRYDIR/icdpick.txt | cut -c1-220 | sed 's/^/  /'
  grep -q "^ICD PICK: ok" $DRYDIR/icdpick.txt || rc=1
  dry_check "icdpick_s6a.py (every stage_icd of every piece through the bench's own code, the downgrade guard ON)" $DRYDIR/icdpick.txt $rc
  V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$DS4 python3 $GUARD $E/icdpick_s6a.py > $DRYDIR/icdpick_allow.txt 2>&1
  rc=$?
  if [ $rc = 1 ] && grep -q "V56K_ALLOW_ICD_DOWNGRADE=1 is set" $DRYDIR/icdpick_allow.txt; then
    echo "DRY icdpick_s6a.py refuses V56K_ALLOW_ICD_DOWNGRADE=1 (this step must stage S4 with the guard on): ok"
  else
    echo "!!! DRY icdpick_s6a.py with V56K_ALLOW_ICD_DOWNGRADE=1: rc $rc, not the refusal"; DRYBAD=1
  fi
  for t in "d3shots_s6a.py --selftest --work $DRYDIR/d3shots_selftest|the picture runner against a simulated box" \
           "d3cfg.py --selftest|the r_renderer line edit, get against a simulated agent, the CD key's exit status" \
           "cmp_s6a.py --selftest --work $DRYDIR/cmp_selftest|the compare on a good set and eleven planted faults"; do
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
  python3 scripts/benchmarks/icdprof.py $PROFSMOKE --dll retroicd.dll=$DS4 --dll glide3x.dll=$G094G --top 5 \
    > $DRYDIR/icdprof_smoke.txt 2>&1
  rc=$?
  if [ $rc = 0 ] && grep -q "samples" $DRYDIR/icdprof_smoke.txt; then
    echo "DRY icdprof.py smoke on $(basename $PROFSMOKE) (a 0.1.105 DOOM 3 profile; resolved with S4's and system32's" \
         "symbol tables only to prove the path - the names are not that build's): ok, $(wc -l < $DRYDIR/icdprof_smoke.txt) lines"
  else
    echo "!!! DRY icdprof.py smoke: rc $rc"; DRYBAD=1; tail -3 $DRYDIR/icdprof_smoke.txt | sed 's/^/    /'
  fi
  for f in $UG/icdlog.py $TG/box_state.py $RESTORE $GB $LG $GG $BB scripts/fleet/deployhold.py scripts/benchmarks/icdprof.py \
           $E/mkcells_s6a.py $E/icdpick_s6a.py $E/d3shots_s6a.py $E/d3cfg.py $E/cmp_s6a.py; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  bash -n "$0" || { echo "!!! DRY: run_step.sh does not parse"; DRYBAD=1; }
  echo "DRY: every script the step runs parses (ast; bash -n)"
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
  # boxbusy.py, restore_icd.py, d3cfg.py, box_state.py, local_glides.py, gatebox.py) and python3 itself by a
  # shim that refuses any script that is not a stub - so nothing real runs and nothing can reach the box.
  # MAYRUN is 1 in a case unless it says MAYRUN=0 (the step's DOOM 3 known gone: games_gone.py --mine none)
  SIM=$DRYDIR/putback_sim
  rm -rf -- "$SIM"; mkdir -p "$SIM/bin"
  cat > $SIM/stub.py <<'STUB'
import os, sys
name = os.path.basename(sys.argv[0])[:-3]
if name == "d3cfg":
    name += "_" + sys.argv[1]
elif name == "games_gone":
    name += (":" + sys.argv[sys.argv.index("--mine") + 1]) if "--mine" in sys.argv else ":ALL"
elif name == "gatebox":
    name += "_" + sys.argv[1] + (":" + sys.argv[4] if sys.argv[1] == "hold" else "")
seq = os.environ.get("SIM_" + name.split(":")[0].upper(), "0").split(",")
n_path = os.path.join(os.environ["SIM_DIR"], name.replace(":", "_") + ".n")
n = int(open(n_path).read()) if os.path.exists(n_path) else 0
open(n_path, "w").write(str(n + 1))
rc = int(seq[min(n, len(seq) - 1)])
with open(os.environ["SIM_LOG"], "a") as fh:
    fh.write(f"{name}={rc}\n")
if name == "box_state":
    print(os.environ.get("SIM_BOX_STATE_OUT", "state A"))
sys.exit(rc)
STUB
  for n in games_gone boxbusy restore_icd d3cfg box_state local_glides gatebox; do cp $SIM/stub.py $SIM/$n.py; done
  printf '#!/bin/bash\ncase "$1" in "%s"/*.py) exec "%s" "$@";; esac\necho "REFUSED=python3 $*" >> "%s/calls.txt"\nexit 97\n' \
    "$SIM" "$(command -v python3)" "$SIM" > $SIM/bin/python3
  chmod +x $SIM/bin/python3
  sim() {   # sim <what> <want put_back rc> <want KEEP_HOLD> <want calls> [SIM_<TOOL>=rc,rc... ...]
    local what=$1 wkeep=$3 want="$2 $3 $4" got; shift 4
    rm -f $SIM/*.n $SIM/calls.txt
    echo "state A" > $SIM/box_state_before.txt
    got=$( MAYRUN=1; export SIM_DIR=$SIM SIM_LOG=$SIM/calls.txt "$@"; PATH=$SIM/bin:$PATH
           E=$SIM GG=$SIM/games_gone.py BB=$SIM/boxbusy.py RESTORE=$SIM/restore_icd.py TG=$SIM LG=$SIM/local_glides.py
           GB=$SIM/gatebox.py G0= GBHDIR= RETRY_WAIT=0 D3CFG=best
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
  ok_tail="d3cfg_key=0 d3cfg_put=0 box_state=0 local_glides=0"
  sim "the box as found: released" 0 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0"
  sim "the step's DOOM 3 known gone (MAYRUN=0: --mine none), the box as found: released" 0 0 \
      "gatebox_hold:60=0 games_gone:none=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0" MAYRUN=0
  sim "DOOM 3 will not close (WM_CLOSE ignored): ICD untouched, key unchecked, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=1 games_gone:doom3.exe=1 d3cfg_put=0 box_state=1 local_glides=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=1 SIM_BOX_STATE=1
  sim "the agent gone: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=2 games_gone:doom3.exe=2 games_gone:doom3.exe=2 d3cfg_put=2 box_state=2 local_glides=2 gatebox_hold:720=0" \
      SIM_GAMES_GONE=2 SIM_D3CFG_PUT=2 SIM_BOX_STATE=2 SIM_LOCAL_GLIDES=2
  sim "DOOM 3 closes on the second try: restored, released" 0 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_release=0" SIM_GAMES_GONE=1,0
  sim "restore_icd.py fails three times (DOOM 3 gone at the first try, so --mine none after it): hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=1 games_gone:none=0 boxbusy=0 restore_icd=1 games_gone:none=0 boxbusy=0 restore_icd=1 $ok_tail gatebox_hold:720=0" \
      SIM_RESTORE_ICD=1
  sim "box_state.py reads another state than before: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 $ok_tail gatebox_hold:720=0" SIM_BOX_STATE_OUT="state B"
  sim "a glide3x.dll left beside a game: hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 d3cfg_key=0 d3cfg_put=0 box_state=0 local_glides=1 gatebox_hold:720=0" \
      SIM_LOCAL_GLIDES=1
  sim "only DoomConfig's r_renderer not put back: a failure, released" 1 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 d3cfg_key=0 d3cfg_put=1 box_state=0 local_glides=0 gatebox_release=0" \
      SIM_D3CFG_PUT=1
  sim "the CD key could not be put back: a failure, released" 1 0 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=0 restore_icd=0 d3cfg_key=1 d3cfg_put=0 box_state=0 local_glides=0 gatebox_release=0" \
      SIM_D3CFG_KEY=1
  sim "someone else's game runs (games_gone.py rc 4): nothing closed, nothing written (ICD, key, r_renderer), no retry, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=4 box_state=0 local_glides=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=4
  sim "DOOM 3 will not close, then someone else's game (rc 1, then 4): no third try, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=1 games_gone:doom3.exe=4 box_state=0 local_glides=0 gatebox_hold:720=0" \
      SIM_GAMES_GONE=1,4
  sim "a DOOM 3 once the step's own was gone (MAYRUN=0, --mine none rc 4: a person's): nothing closed, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:none=4 box_state=0 local_glides=0 gatebox_hold:720=0" \
      MAYRUN=0 SIM_GAMES_GONE=4
  sim "no game, but a person at the box (boxbusy.py rc 1): nothing written, no retry, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=1 box_state=0 local_glides=0 gatebox_hold:720=0" \
      SIM_BOXBUSY=1
  sim "no game, the box could not be asked (boxbusy.py rc 2): nothing written, hold KEPT" 1 1 \
      "gatebox_hold:60=0 games_gone:doom3.exe=0 boxbusy=2 box_state=0 local_glides=0 gatebox_hold:720=0" \
      SIM_BOXBUSY=2
  if [ $SIMBAD = 0 ] && ! grep -q "REFUSED=" $DRYDIR/putback_sim.txt; then
    echo "DRY put_back + end_hold on stub tools: ok - $(grep -c '^  ok ' $DRYDIR/putback_sim.txt) cases (the hold KEPT" \
         "when the ICD, box_state.py or local_glides.py is not as found, or someone else uses the box - games_gone.py" \
         "rc 4 or boxbusy.py not idle: nothing closed, nothing written, no retry; --mine $MINE while the step's DOOM 3" \
         "may run, --mine none once it is gone; the CD key checked once no DOOM 3 runs)"
  else
    echo "!!! DRY put_back + end_hold on stub tools:"; DRYBAD=1
    sed 's/^/  /' $DRYDIR/putback_sim.txt
  fi
  rm -rf -- "$SIM"
  echo "DRY (not run): the end path - put_back: python3 $GB hold --by \"icdnv10s6a/run_step.sh pid <pid>\" 60;" \
       "up to 3 x [python3 $GG --host $HOST --mine <$MINE while the step's DOOM 3 may run, else none>; python3 $BB $HOST;" \
       "python3 $RESTORE --icd $D100 --want $ICDW --local], $RETRY_WAIT s apart (games_gone.py exit 4 = someone else's" \
       "game runs, boxbusy.py not idle = someone at the box: no more tries, nothing closed, nothing written - the ICD," \
       "the key, r_renderer -, the hold KEPT); once no DOOM 3 runs: python3 $E/d3cfg.py key > $E/d3cfg_key.txt" \
       "(Doom3.ensure_key: the library's copy put back if base\\doomkey is not intact; never printed);" \
       "python3 $E/d3cfg.py put <r_renderer from d3cfg_before.txt> > $E/d3cfg_after.txt;" \
       "python3 $TG/box_state.py > $E/box_state_after.txt (cmp with box_state_before.txt); python3 $LG > $E/local_glides_after.txt"
  echo "DRY (not run): then CLEANED=1; [ -f $E/prof/c_prof.txt ] && python3 scripts/benchmarks/icdprof.py $E/prof/c_prof.txt" \
       "--dll retroicd.dll=$DS4 --dll glide3x.dll=$G094G > $E/prof_c.txt; python3 $E/cmp_s6a.py $E > $E/cmp_s6a.txt (sheets/ beside it)"
  echo "DRY (not run): the EXIT trap - end_hold: python3 $GB release --by \"icdnv10s6a/run_step.sh pid <pid>\" when" \
       "put_back found the box as found; when the ICD, box_state.py or local_glides.py was not, or someone else used" \
       "the box: python3 $GB hold --by" \
       "\"icdnv10s6a/run_step.sh pid <pid>\" $KEEP_MIN \"NOT PUT BACK - ...\" (the hold KEPT; exit 1)"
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
if [ -f $E/prof/c_prof.txt ]; then
  python3 scripts/benchmarks/icdprof.py $E/prof/c_prof.txt --dll retroicd.dll=$DS4 --dll glide3x.dll=$G094G \
    > $E/prof_c.txt 2>&1 || echo "!!! icdprof.py rc=$? (the profile stays in prof/c_prof.txt)"
  head -12 $E/prof_c.txt | sed 's/^/  /'
fi
python3 $E/cmp_s6a.py $E > $E/cmp_s6a.txt 2>&1 \
  || { echo "!!! cmp_s6a.py: RESULT INVALID - a cell, a log or a picture is missing or wrong (the answer does not stand)"; fail=1; }
cat $E/cmp_s6a.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
