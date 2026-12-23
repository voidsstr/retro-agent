#!/bin/bash
# cswarm - WHY does Counter-Strike 1.6's timedemo run slow on .124 after a reboot, after an ICD swap and
# after a Serious Sam TSE run? ONE measurement step (clean-room lane, Voodoo 5 6000, 2026-12-23). It
# MEASURES; it decides nothing about any driver. NOT RUN by its author and NOT armed: the coordinator
# queues it after the gates already queued and makes it READY. Queue line (relative to perf_1221):
#     ../perf_1223/cswarm ../perf_1223/cswarm/run_cswarm.sh
# The three slow situations (README.md, "Why"): after a reboot CS climbs 46.4 -> 131.0 fps over ~8 runs on
# ICD 0.1.105 while mem_avail_mb climbs 131 -> 175, and the fps keep climbing after memory stops
# (perf_1223/icd0106 round_cs_a1); after a swap to 0.1.106 and back, 0.1.105 ran 70.7 ... 100.3 at 168-169
# MB (round_cs_a2) - both over system32 Glide 094g d2c099dc, plain cs16; after one TSE run CS measured 63,
# 108, 133 (perf_1222/icd0105_rtcs - ANOTHER lane: cs16:allours with 094i beside the game, TSE +ours).
# Candidates, none proven: memory pressure at 255 MB, kernel-pool or system-cache growth (a vcr-kmd leak
# would be ours), the file cache emptied by a boot or a big game and refilling, CPU time taken by another
# process or by a driver's DPCs/interrupts, STPCLK throttling, a CS cvar written into cstrike\config.cfg.
#   A = ICD 0.1.105 a73eb2b5 (perf_1221/icd0105)   B = ICD 0.1.106 8b5f1da7 (perf_1223/icd0106); read-only
# The plan is plan.txt (cswsum.py --check-plan holds it to the brief): stage the two tools; A as the
# system ICD; ONE clean cfg 5 boot (v56k_aa_round's safe-reboot, a round that runs no cell: --only boot0);
# then Counter-Strike 1.6 1024x768x32 (cs16, the opengl-icd lane, 4 chips, cfg 5): A x10, B x4 (B as the
# system ICD first; the brief's 4 - icd0106's B round ran 8), A x6 (A again), the trim (memtrim.exe), A x3,
# Serious Sam TSE once (serioussam2:opengl-speed 1024x768x32 over system32 Glide, with FX_GLIDE_STATS set
# only for the bench's 60 s close - nothing on the box reads it: checked below; icd0106's TSE rounds used
# the 10 s close, observation 3's b2 the 60 s one), A x4; then calib. 27 CS cells + 1 TSE.
# Every cell is its OWN v56k_aa_round invocation (--cfg 5 --no-reboot --stop-on-cell-failure --no-shots
# --only <cell>), so that around EVERY cell cswbox.py takes a read set before and after: the agent's
# SYSINFO; cpuloop.exe (XP's counters read with no WMI, then a fixed integer + x87 workload at normal and
# time-critical priority - QPC wall, TSC cycles, own CPU time, the system's idle/kernel/user, DPC and
# interrupt time, TSC MHz -, then the counters again); XP's raw memory counters (ONE wmic EXEC of
# Win32_PerfRawData_PerfOS_Memory: AvailableBytes, CacheBytes, CacheBytesPeak, the two pools,
# CommittedBytes, the paging and fault counts, + five more); the process list (ONE wmic EXEC: working set,
# faults, private bytes, kernel and user time); md5s by DOWNLOAD of cstrike\config.cfg and every small
# Counter-Strike file the run rewrote, and REGREAD HKCU Software\Valve\Half-Life\Settings (recorded, never
# changed); a closing memory read; a closing counter read (cpuloop.exe ctr, no WMI). The cell's own
# numbers come from the counters (the BEFORE set's last read -> the AFTER set's first), because every
# AFTER set's first wmic read starts WMI again (the bench's quiesce kills wmiprvse.exe before each cell).
# The bench row gives fps, frames and seconds. A failed read is reported and never stops the step.
# cswsum.py makes the table (cswsum.txt, cswsum.csv); state.txt records the box state found.
# THE BOX GOES BACK HOWEVER THE STEP ENDS (icd0106's put-back): the found ICD (box_state.py: 0.1.100
# aa5b20e2 over 094g, or 0.1.104 c8a1f86d over 094i) goes back as the system ICD and every game-local
# copy (restore_icd.py --local, after games_gone.py: WM_CLOSE only, never /f), the two tools are deleted
# and listed gone (C:\RETRO_AGENT\cr itself only if this step made it and it is empty), then
# box_state.py and local_glides.py read the box. An autodeploy hold under this step's own name
# (perf_1221/icd0105/gatebox.py hold --by) is taken first (exit 3 = another job's hold: not run),
# refreshed to 300 min before every step and released by name only. Every box step runs in its own
# session (setsid, SIGINT at its default) and a signal stops it the way it stops cleanly (SIGINT: the
# round's finally blocks), then the box is put back - run_gate.sh's signal handling, unchanged.
# Nothing on the box changes but what the cells and rounds do as in every round (the bench's own HL
# Settings REGWRITE and its cfg 5 SSTH3_SLI_AA_CONFIGURATION write; each round's disarm: Diag\SliAA = 0
# and cfg 5 in both Glide keys, read back, and any AA-filter value removed - at cfg 5 the values the box
# already holds), the two staged tools (removed at the end), the trim (working sets only) and the ICD
# swaps (put back). This script's own code writes no Glide or Diag value; never AA, no mode switch
# outside the bench, no REGDELETE, no PROCKILL, no bare REBOOT (only v56k_aa_round's safe-reboot).
# About 45 min, 40-55 (README.md). Exit 1 when a step did not finish or the box was not put back as found.
# DRY_RUN=1: no box contact at all - every round's plan through v56k_aa_round.py --dry-run, every local
# tool's selftest and the plan check under icd0106/checks/guard.py (it stops any socket, child process
# or exec), exechk.py on the two tools, test_cswarm_recorder.py (THIS script run end to end with every box
# tool replaced by a recorder: the order, the put-back, signals), every box step printed instead of taken
# (DRY_STATE=0100|0104, DRY_OUT the scratch folder: default a new folder under $TMPDIR, else under .tmp/
# here); prints DRY RUN OK. Run it with stdout to a FILE.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
exec 7>&1 8>&2   # the step's own output: a trap writes here, whatever the interrupted step's redirection
export PYTHONDONTWRITEBYTECODE=1
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1223/cswarm
EV=voodoo-cleanroom/vcr-kmd/evidence
DA=$PWD/$EV/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll
DB=$PWD/$EV/perf_1223/icd0106/opengl32_retail_v0.1.106_8b5f1da7.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
D104=$PWD/$EV/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
G094G=$EV/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
G094I=$EV/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
CPU_EXE=$E/cpuloop_4041bdfa.exe
TRIM_EXE=$E/memtrim_105d6cc0.exe
TG=$EV/perf_1220/trilist/gate
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
GB=$EV/perf_1221/icd0105/gatebox.py
LG=$EV/perf_1221/glide094i/local_glides.py
GG=$EV/perf_1223/icd0106/games_gone.py
GUARD=$EV/perf_1223/icd0106/checks/guard.py
ROUND=scripts/benchmarks/v56k_aa_round.py
HOST=192.168.1.124
CELL_MIN=40          # v56k_aa_round --cell-timeout, in minutes (icd0106's)
HOLD_MIN=300         # the step's hold, refreshed before every step (a step's worst case is one cell's 40 min)
HOLDBY="cswarm/run_cswarm.sh pid $$"
HOLDWHY="CS slowness measurement (perf_1223/cswarm/run_cswarm.sh)"
DRY=${DRY_RUN:-0}
md5is() { [ "$(md5sum < "$1" | cut -c1-${#2})" = "$2" ] || { echo "!!! $1 is not $2 - not run"; exit 1; }; }
for f in $DA $DB $D100 $D104 $G094G $G094I; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
for f in $CPU_EXE $TRIM_EXE; do      # untracked: a fresh clone has only the source
  [ -f "$f" ] || { echo "!!! $f is missing - not run (bash $E/build.sh rebuilds it byte for byte)"; exit 1; }
done
md5is "$DA" a73eb2b53d134e16d83e492016f6dbf2
md5is "$DB" 8b5f1da7c7a72098219d5c37441ffd48
md5is "$D100" aa5b20e2
md5is "$D104" c8a1f86d
md5is "$G094G" d2c099dc
md5is "$G094I" 877684c2
md5is "$CPU_EXE" 4041bdfa5351480137cea1c9773f4b00
md5is "$TRIM_EXE" 105d6cc01d56b956fe2efd440e62a1ae
grep -a -q -F "[voodoo-cleanroom 0.1.105]" "$DA" || { echo "!!! $DA does not name 0.1.105 - not run"; exit 1; }
grep -a -q -F "[voodoo-cleanroom 0.1.106]" "$DB" || { echo "!!! $DB does not name 0.1.106 - not run"; exit 1; }
# the TSE cell sets FX_GLIDE_STATS only for the bench's 60 s close: nothing it can load may read it
for f in $DA $DB $G094G $G094I; do
  if grep -a -q -F FX_GLIDE_STATS "$f"; then echo "!!! $f reads FX_GLIDE_STATS: the TSE cell's variable would not be inert - not run"; exit 1; fi
done
for f in $TG/box_state.py $RESTORE $GB $LG $GG $GUARD $ROUND scripts/benchmarks/v56k_bench.py scripts/fleet/deployhold.py \
         $E/cswbox.py $E/cswsum.py $E/exechk.py $E/plan.txt $E/cells_cs.json $E/cells_tse.json; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
XZ=1; command -v xz > /dev/null || { XZ=0; echo "(no xz here: the kernel rings stay uncompressed)"; }
G0=; [ "$DRY" = 1 ] && G0=$GUARD     # a dry run runs these checks under the guard too
python3 $G0 $E/cswsum.py --check-plan $E > /dev/null 2>&1 \
  || { python3 $G0 $E/cswsum.py --check-plan $E; echo "!!! plan.txt / the cells files are not the brief's plan - not run"; exit 1; }
mapfile -t PLAN < <(sed -e 's/#.*//' -e '/^[[:space:]]*$/d' $E/plan.txt)
NCELLS=$(printf '%s\n' "${PLAN[@]}" | grep -c '^cell ')
STOP_WAIT=${GATE_STOP_WAIT:-180}      # tests shorten both waits
RETRY_WAIT=${GATE_RETRY_WAIT:-60}
arm_dll() { case $1 in A) echo $DA;; B) echo $DB;; esac; }
arm_md5() { case $1 in A) echo a73eb2b5;; B) echo 8b5f1da7;; esac; }
LEFT=""   # what a run that took the hold leaves (an attempt refused before it leaves only *_before.txt)
for x in $E/round_* $E/reads $E/steps.csv $E/cswsum.txt $E/cswsum.csv $E/box_state_after.txt $E/local_glides_after.txt; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
if [ -n "$LEFT" ] && [ "$DRY" != 1 ]; then
  echo "!!! evidence of an earlier run of this step is here - move it aside (it is evidence) - not run:$LEFT"
  exit 1
fi
echo "start $(date +%H:%M:%S)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box'): ${#PLAN[@]} plan steps, $NCELLS cells"

# ---- the box as found: which of the two known states, so which ICD goes back at the end ----
if [ "$DRY" = 1 ]; then
  STATE=${DRY_STATE:-0104}
  if [ -n "${DRY_OUT:-}" ]; then
    DRYDIR=$DRY_OUT
  else      # scratch: $TMPDIR when set, else .tmp/ in this folder (gitignored) - never a bare /tmp
    mkdir -p "${TMPDIR:-$PWD/$E/.tmp}" && DRYDIR=$(mktemp -d "${TMPDIR:-$PWD/$E/.tmp}/cswarm-dry.XXXXXX") || exit 1
  fi
  mkdir -p "$DRYDIR" || exit 1
  export TMPDIR=$DRYDIR      # every child's scratch (the selftests' temporary folders) lands there too
  OUT=$DRYDIR
  echo "DRY (not run): python3 $TG/box_state.py [--glide 877684c2 --icd c8a1f86d] > $E/box_state_before.txt"
  echo "DRY (not run): python3 $LG > $E/local_glides_before.txt (no glide3x.dll beside a game)"
  echo "DRY: planning for box state $STATE; scratch $DRYDIR"
else
  OUT=$E
  rm -f $E/box_state_before.txt $E/box_state_before_not0100.txt $E/local_glides_before.txt   # a refused attempt's
  if python3 $TG/box_state.py > $E/box_state_before.txt 2>&1; then
    STATE=0100
  else
    mv $E/box_state_before.txt $E/box_state_before_not0100.txt
    if python3 $TG/box_state.py --glide 877684c2 --icd c8a1f86d > $E/box_state_before.txt 2>&1; then
      STATE=0104
    else
      cat $E/box_state_before_not0100.txt $E/box_state_before.txt
      echo "!!! .124 is neither 094g d2c099dc + ICD 0.1.100 aa5b20e2 nor 094i 877684c2 + ICD 0.1.104 c8a1f86d - not run"
      exit 1
    fi
  fi
fi
case $STATE in
  0100) ICD=$D100; ICDW=aa5b20e2; SYSG=d2c099dc; BS="";;
  0104) ICD=$D104; ICDW=c8a1f86d; SYSG=877684c2; BS="--glide 877684c2 --icd c8a1f86d";;
  *) echo "!!! DRY_STATE must be 0100 or 0104"; exit 1;;
esac
echo "box state $STATE: system32 glide3x $SYSG (every cell runs over it; never written here), ICD $ICDW (put back at the end)"
echo "state=$STATE glide=$SYSG icd=$ICDW" > $OUT/state.txt     # cswsum.py: this run's Glide before any bench row
if [ "$DRY" != 1 ]; then
  python3 $LG > $E/local_glides_before.txt 2>&1 \
    || { cat $E/local_glides_before.txt; echo "!!! a glide3x.dll is already beside a game - not run"; exit 1; }
  cat $E/local_glides_before.txt
fi

# ---- every box step in its own session; the box put back however the step ends (icd0106's) ----
CHILD=""      # the step running now: its pid = its process group = its session (setsid in a child)
CLEANED=0     # 1 once the end path has put the box back: the EXIT trap then only releases the hold
STAGED=0      # 1 from the moment the tools may be on the box: the put-back then removes them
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
    echo "!!! $1: SIGINT to the running step (process group $pg) - v56k_aa_round, v56k_bench and cswbox" \
         "take it as a cancel and run their finally blocks; waiting up to $STOP_WAIT s"
    kill -INT -- -$pg 2> /dev/null
    t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT ]; do sleep 1; t=$((t+1)); done
    if kill -0 -- -$pg 2> /dev/null; then
      echo "!!! still running after $STOP_WAIT s - a second SIGINT (KeyboardInterrupt: finally blocks still run)"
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
  exec 1>&7 2>&8   # a signal lands inside run_step, under the step's redirection (a round's log)
  quiet_signals
  echo "!!! SIG$1 at $(date +%H:%M:%S) - stopping the step"
  stop_child "SIG$1"
  exit $2
}
stamp() {   # stamp <plan step> <start|end> [ok]: the step's timeline, steps.csv (utc,step,event,ok)
  [ -f $OUT/steps.csv ] || echo "utc,step,event,ok" > $OUT/steps.csv
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ),$1,$2,${3:-}" >> $OUT/steps.csv
}
put_back() {    # no game holding the ICD, the found ICD back everywhere, the tools gone, the box read
  local bad=0 i g
  python3 $GB hold --by "$HOLDBY" 60 "$HOLDWHY - putting the box back" > /dev/null 2>&1 \
    || echo "!!! the step's hold could not be refreshed for the put-back (it goes on)"
  for i in 1 2 3; do
    run_step python3 $GG --host $HOST; g=$?
    if [ $g = 0 ]; then
      run_step python3 $RESTORE --icd $ICD --want $ICDW --local && break
      echo "!!! restore_icd.py rc=$? (try $i of 3)"
    else
      echo "!!! games_gone.py rc=$g (try $i of 3): $([ $g = 1 ] && echo 'a game that loads the ICD is still running' || echo 'the agent did not answer') - the ICD is not touched while that is so"
    fi
    if [ $i = 3 ]; then
      bad=1
      echo "!!! the ICD the step found ($ICDW) was NOT put back: close the game at the box, then" \
           "python3 $RESTORE --icd $ICD --want $ICDW --local and python3 $TG/box_state.py $BS"
      break
    fi
    sleep $RETRY_WAIT
  done
  if [ "$STAGED" = 1 ]; then
    run_step python3 $E/cswbox.py unstage --out $E/reads > $E/unstage_now.txt 2>&1 \
      || { bad=1; echo "!!! the staged tools were not all removed: delete C:\\RETRO_AGENT\\cr\\cswarm_cpuloop.exe and cswarm_memtrim.exe"; }
    sed 's/^/  /' $E/unstage_now.txt
    rm -f $E/unstage_now.txt
  fi
  run_step python3 $TG/box_state.py $BS > $E/box_state_after.txt 2>&1 || { echo "!!! .124 is NOT as the step found it"; bad=1; }
  cat $E/box_state_after.txt
  run_step python3 $LG > $E/local_glides_after.txt 2>&1 || { echo "!!! a glide3x.dll is left beside a game"; bad=1; }
  cat $E/local_glides_after.txt
  return $bad
}
on_exit() {
  local rc=$?
  exec 1>&7 2>&8
  quiet_signals
  if [ "$CLEANED" != 1 ]; then
    # status 0 here can only be a signal the step does not trap (PIPE, XCPU, VTALRM, ...): bash runs this
    # trap, then ends with that signal itself - the step is stopped and the box put back all the same
    echo "!!! the step is ending early ($([ $rc = 0 ] && echo 'a signal the step does not trap - bash ends with it after this' || echo "exit $rc")) at $(date +%H:%M:%S) - putting the box back"
    stop_child "the step is ending"
    put_back || echo "!!! the box was NOT put back as found - see above"
    [ $rc = 0 ] && rc=1
  fi
  run_step python3 $GB release --by "$HOLDBY" || echo "!!! the step's hold was not released (rc=$?)"
  exit $rc
}
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $GB hold --by \"cswarm/run_cswarm.sh pid <pid>\" $HOLD_MIN \"$HOLDWHY\"" \
       "(refreshed to $HOLD_MIN min before every step; exit 3 = another job's hold is live: not run) + traps: EXIT puts" \
       "the box back unless the end path did (games_gone.py; restore_icd.py --icd $(basename $ICD) --want $ICDW --local;" \
       "cswbox.py unstage; box_state.py${BS:+ $BS}; local_glides.py) and releases the hold by name; INT/TERM/HUP/USR1/" \
       "USR2/ALRM stop the running step with SIGINT first (any other signal bash ends on: the EXIT trap does, then bash ends with it)"
else
  python3 $GB hold --by "$HOLDBY" $HOLD_MIN "$HOLDWHY" || { echo "!!! .124 could not be held off autodeploy for the step - not run"; exit 1; }
  trap on_exit EXIT
  trap 'on_signal INT 130' INT
  trap 'on_signal TERM 143' TERM
  trap 'on_signal HUP 129' HUP
  trap 'on_signal USR1 138' USR1     # untrapped, these three would end bash through the EXIT trap
  trap 'on_signal USR2 140' USR2     # without stopping the step first - and, during that trap's
  trap 'on_signal ALRM 142' ALRM     # own put-back, end bash outright (measured on icd0106, bash 5.3)
fi

ok=1 fail=0
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the step is skipped"; }
refresh() {   # refresh <before what>: the step's hold, HOLD_MIN from now; false (and the step stops) if not
  [ "$DRY" = 1 ] && return 0
  local out
  out=$(python3 $GB hold --by "$HOLDBY" $HOLD_MIN "$HOLDWHY" 2>&1) \
    || { echo "$out"; stop "the step's autodeploy hold could not be refreshed before $1"; return 1; }
}
DRYBAD=0
dry_check() {   # dry_check <what> <file> <rc> [<want bench runs>]
  local what=$1 plan=$2 rc=$3 want=${4:-} n
  if [ -n "$want" ]; then
    n=$(grep -c "v56k_bench.py --host $HOST " "$plan")
  else
    n=$want
  fi
  if [ "$rc" != 0 ] || [ "$n" != "$want" ] || ! grep -q "GUARD: nothing tried to leave the process (rc 0)" "$plan"; then
    echo "!!! DRY $what: rc $rc${want:+, $n planned bench run(s) of $want}"; DRYBAD=1
    grep "!!!\|FAIL\|Error" "$plan" | head -3 | sed 's/^/    /'
  else
    echo "DRY $what: ok${want:+ - $n bench run(s) = $want}, nothing left the process"
  fi
}
ring_xz() {   # ring_xz <round dir>: the kernel ring kept xz-compressed (ring_cfg5.txt stays, gitignored)
  [ "$XZ" = 1 ] && [ -f "$1/ring_cfg5.txt" ] && xz -kf -T1 "$1/ring_cfg5.txt" 2> /dev/null
  return 0
}
reads() {   # reads <step> before|after: one cswbox.py read set (reported only, never stops the step)
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $E/cswbox.py around --out $E/reads --step $1 --when $2"
    return 0
  fi
  run_step python3 $E/cswbox.py around --out $E/reads --step $1 --when $2 > $E/reads_now.txt 2>&1 \
    || echo "!!! cswbox.py around rc=$? ($1 $2) - reported only, the step goes on"
  sed 's/^/  /' $E/reads_now.txt
  rm -f $E/reads_now.txt
}
stage_tools() {
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $E/cswbox.py stage --out $E/reads --cpuloop $CPU_EXE --memtrim $TRIM_EXE" \
         "(MKDIR C:\\RETRO_AGENT\\cr if absent, UPLOAD both, DOWNLOAD each back: md5 must match)"
    return 0
  fi
  STAGED=1
  run_step python3 $E/cswbox.py stage --out $E/reads --cpuloop $CPU_EXE --memtrim $TRIM_EXE > $E/stage_now.txt 2>&1
  local rc=$?
  sed 's/^/  /' $E/stage_now.txt
  rm -f $E/stage_now.txt
  return $rc
}
sysicd() {   # sysicd <arm>: no game holding the ICD, then the arm as the SYSTEM ICD, read back
  local dll; dll=$(arm_dll $1)
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $GG --host $HOST; python3 $RESTORE --icd $(basename $dll) --want $(arm_md5 $1)"
    return 0
  fi
  run_step python3 $GG --host $HOST || { echo "!!! games_gone.py rc=$? - the system ICD is not touched"; return 1; }
  run_step python3 $RESTORE --icd $dll --want $(arm_md5 $1)
}
NROUND=0
aaround() {   # aaround <name> <arm> <cells file> <--only> [--no-reboot]: ONE v56k_aa_round invocation
  local name=$1 arm=$2 cf=$3 only=$4 nr=${5:-} rc=0 want=1 dll
  dll=$(arm_dll $arm)
  [ "$only" = boot0 ] && want=0
  if [ "$DRY" = 1 ]; then
    env V56K_CLEANROOM_ICD=$dll python3 $GUARD $ROUND --host $HOST --cfg 5 $nr --stop-on-cell-failure --no-shots \
      --cell-timeout $((CELL_MIN * 60)) --cells-file $cf --only $only --outdir $DRYDIR/round_$name --dry-run \
      > $DRYDIR/round_$name.plan 2>&1
    rc=$?
    grep -q ": $want timed cell(s)" $DRYDIR/round_$name.plan || { echo "!!! DRY round_$name: not '$want timed cell(s)'"; DRYBAD=1; }
    if [ $want = 1 ]; then
      grep "v56k_bench.py --host $HOST " $DRYDIR/round_$name.plan | grep -q -- "--configs 5 .*--outdir $DRYDIR/round_$name/$name" \
        || { echo "!!! DRY round_$name: the bench line is not cfg 5 into round_$name/$name"; DRYBAD=1; }
    fi
    dry_check "round_$name plan ($([ -n "$nr" ] && echo "--no-reboot" || echo "THE safe-reboot"), arm $arm)" \
      $DRYDIR/round_$name.plan $rc $want
    return 0
  fi
  run_step V56K_CLEANROOM_ICD=$dll python3 $ROUND --host $HOST --cfg 5 $nr --stop-on-cell-failure --no-shots \
    --cell-timeout $((CELL_MIN * 60)) --cells-file $cf --only $only --outdir $E/round_$name > $E/round_$name.log 2>&1 \
    || { rc=$?; echo "!!! round $name rc=$rc"; }
  grep -hE "\] +\[|safe-reboot|agent back|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT" $E/round_$name.log
  ring_xz $E/round_$name
  return $rc
}
cell_step() {   # cell_step <cell> <arm>: reads, the cell's own round (--no-reboot), reads
  local cell=$1 arm=$2 cf rc=0
  case $cell in tse*) cf=$E/cells_tse.json;; *) cf=$E/cells_cs.json;; esac
  NROUND=$((NROUND + 1))
  echo "== [$NROUND/$NCELLS] $cell $(date +%H:%M:%S): arm $arm ($(arm_md5 $arm)), $(basename $cf)"
  reads $cell before
  aaround $cell $arm $cf $cell --no-reboot || rc=$?
  case $rc in
    3|6) echo "!!! the agent is not answering after round $cell (rc $rc) - no after-reads" ;;
    *) reads $cell after ;;
  esac
  return $rc
}
trim_step() {
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $E/cswbox.py trim --out $E/reads (PROCLIST + WINLIST: refused if a game runs;" \
         "a mem read, a counter read, memtrim.exe trim, a counter read, a mem read)"
    return 0
  fi
  run_step python3 $E/cswbox.py trim --out $E/reads > $E/trim_now.txt 2>&1
  local rc=$?
  sed 's/^/  /' $E/trim_now.txt
  rm -f $E/trim_now.txt
  [ $rc = 0 ] || echo "!!! the trim did not run (rc $rc: 3 = refused, a game was running) - reported only, the step goes on"
  return 0
}
calib_step() {
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $E/cswbox.py calib --out $E/reads --label end (a counter read between every" \
         "two reads: k0 k1, mem, k2, wmiprvse killed as the bench's quiesce does, k3, mem (starts WMI), k4, mem," \
         "k5, procs, k6, the CPU loop, k7, files, k8)"
    return 0
  fi
  run_step python3 $E/cswbox.py calib --out $E/reads --label end > $E/calib_now.txt 2>&1 \
    || echo "!!! cswbox.py calib rc=$? - reported only"
  sed 's/^/  /' $E/calib_now.txt
  rm -f $E/calib_now.txt
}

# ---- the plan, step by step: a step that does not finish ends the run (the box is still put back) ----
[ "$DRY" = 1 ] && rm -f $DRYDIR/steps.csv
for line in "${PLAN[@]}"; do
  [ $ok = 1 ] || break
  read -r kind a1 a2 <<< "$line"
  stamp "$kind${a1:+ $a1}${a2:+ $a2}" start
  case $kind in
    stage)
      refresh "staging the tools" || break
      echo "== stage $(date +%H:%M:%S)"
      stage_tools || stop "the tools could not be staged (md5 read back) - nothing else was changed" ;;
    icd)
      refresh "the system ICD $a1" || break
      echo "== system ICD $a1 ($(arm_md5 $a1)) $(date +%H:%M:%S)"
      sysicd $a1 || stop "the $a1 ICD could not be installed as the system ICD" ;;
    boot)
      refresh "the boot round" || break
      echo "== boot $(date +%H:%M:%S): the step's ONE clean cfg 5 boot (v56k_aa_round safe-reboot, no cell)"
      aaround boot A $E/cells_cs.json boot0 || stop "the clean cfg 5 boot did not finish" ;;
    cell)
      refresh "cell $a1" || break
      cell_step $a1 $a2 || stop "cell $a1 did not finish" ;;
    trim)
      refresh "the trim" || break
      echo "== trim $(date +%H:%M:%S)"
      trim_step ;;
    calib)
      refresh "the calibration" || break
      echo "== calib $(date +%H:%M:%S)"
      calib_step ;;
    *) stop "unknown plan step: $line" ;;
  esac
  stamp "$kind${a1:+ $a1}${a2:+ $a2}" end $ok
done

# ---- the box as found, then the table ----
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): put_back - gatebox.py hold (60 min); python3 $GG --host $HOST (wait, WM_CLOSE, never" \
       "forced); python3 $RESTORE --icd $(basename $ICD) --want $ICDW --local (up to 3 tries); python3 $E/cswbox.py" \
       "unstage --out $E/reads; python3 $TG/box_state.py${BS:+ $BS} > $E/box_state_after.txt; python3 $LG >" \
       "$E/local_glides_after.txt; then CLEANED=1"
  if [ -n "$LEFT" ]; then
    echo "!!! DRY: evidence of an earlier run is in the folder - the real run would refuse:$LEFT"; DRYBAD=1
  else
    echo "DRY: no evidence of an earlier run in the folder"
  fi
  [ $NROUND = $NCELLS ] && [ "$NCELLS" = 28 ] || { echo "!!! DRY: $NROUND cell rounds planned of $NCELLS (28 wanted)"; DRYBAD=1; }
  for t in "cswbox.py --selftest" "cswsum.py --selftest" "exechk.py --selftest"; do
    python3 $GUARD $E/$t > $DRYDIR/selftest_${t%%.py*}.txt 2>&1
    rc=$?
    grep -E "^SELFTEST" $DRYDIR/selftest_${t%%.py*}.txt | sed 's/^/  /'
    grep -q "^SELFTEST ok" $DRYDIR/selftest_${t%%.py*}.txt || rc=1
    dry_check "$t" $DRYDIR/selftest_${t%%.py*}.txt $rc
  done
  python3 $GUARD $GG --selftest > $DRYDIR/selftest_games_gone.txt 2>&1
  rc=$?
  grep -E "^SELFTEST" $DRYDIR/selftest_games_gone.txt | sed 's/^/  /'
  grep -q "^SELFTEST ok" $DRYDIR/selftest_games_gone.txt || rc=1
  dry_check "games_gone.py --selftest (icd0106's, reused by path)" $DRYDIR/selftest_games_gone.txt $rc
  python3 $GUARD $E/cswsum.py --check-plan $E > $DRYDIR/check_plan.txt 2>&1
  rc=$?
  sed 's/^/  /' $DRYDIR/check_plan.txt | grep -v GUARD
  dry_check "cswsum.py --check-plan (plan.txt = the brief, and the cells files agree)" $DRYDIR/check_plan.txt $rc
  python3 $GUARD $E/cswsum.py $DRYDIR --csv $DRYDIR/cswsum.csv > $DRYDIR/cswsum_partial.txt 2>&1
  rc=$?
  head -2 $DRYDIR/cswsum_partial.txt | sed 's/^/  /'
  dry_check "cswsum.py on the dry run's own (empty) results - it must run on partial results" $DRYDIR/cswsum_partial.txt $rc
  for x in "$CPU_EXE:cpuloop v%d" "$TRIM_EXE:memtrim v%d"; do       # objdump is a local child process: no guard
    python3 $E/exechk.py "${x%%:*}" --expect "${x#*:}" > $DRYDIR/exechk.txt 2>&1
    rc=$?
    tail -1 $DRYDIR/exechk.txt | sed 's/^/  /'
    [ $rc = 0 ] && echo "DRY exechk.py $(basename ${x%%:*}): ok" || { echo "!!! DRY exechk.py $(basename ${x%%:*}): rc $rc"; DRYBAD=1; }
  done
  # this script itself, run end to end with every box tool a recorder (host only: no python3 reaches a box)
  TMPDIR=$DRYDIR timeout 900 python3 $E/test_cswarm_recorder.py > $DRYDIR/recorder.txt 2>&1
  rc=$?
  grep -E "^(ok|FAIL|SKIP|RECORDER)" $DRYDIR/recorder.txt | sed 's/^/  /'
  if [ $rc = 0 ] && grep -q "^RECORDER TEST OK" $DRYDIR/recorder.txt; then
    echo "DRY test_cswarm_recorder.py (run_cswarm.sh itself, box tools recorded): ok"
  else
    echo "!!! DRY test_cswarm_recorder.py: rc $rc"; DRYBAD=1
    tail -5 $DRYDIR/recorder.txt | sed 's/^/    /'
  fi
  for f in $TG/box_state.py $RESTORE $GB $LG $GG scripts/fleet/deployhold.py $ROUND scripts/benchmarks/v56k_bench.py; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  echo "DRY (not run): python3 $E/cswsum.py $E --csv $E/cswsum.csv > $E/cswsum.txt"
  echo "DRY (not run): the EXIT trap - python3 $GB release --by \"cswarm/run_cswarm.sh pid <pid>\""
  echo "done $(date +%H:%M:%S)"
  if [ $DRYBAD = 0 ]; then echo "DRY RUN OK - every step planned, every local tool tested, nothing talked to the box"
  else echo "DRY RUN FAILED - PROBLEMS above"; fi
  exit $DRYBAD
fi
# the box as found BEFORE the step is marked clean: a signal now is reported and ignored, and an ending
# here leaves CLEANED at 0, so the EXIT trap puts the box back itself
quiet_signals
echo "== put back $(date +%H:%M:%S)"
put_back || fail=1
CLEANED=1
python3 $E/cswsum.py $E --csv $E/cswsum.csv > $E/cswsum.txt 2>&1 || echo "!!! cswsum.py rc=$? (the table is incomplete; the step's result is not)"
cat $E/cswsum.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
