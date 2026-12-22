#!/bin/bash
# The REAL (not DRY) path of run_fifostat.sh, offline: a copy of the step in a scratch git repo laid
# out like this one, with `python3` on PATH replaced by a stub that only logs its arguments (and the
# V56K_CLEANROOM_* environment of each round) and returns the exit code a scenario asks for. No real
# Python runs, so nothing can reach .124. Checks the order of the box steps, the ICD per box state,
# the exit code, and - the review's finding, 2026-12-22 - what happens when the step is stopped while
# a round runs: the stub's round OUTLIVES the signal to the step (it keeps "driving the box") and ends
# only when the step itself stops it (SIGINT, as v56k_aa_round's cancel; STUB_DEAF=1: only SIGTERM
# ends it; STUB_DEAF=2: nothing does). The box may be put back only after that round has ended, and
# no round may still run once the step has ended ("ROUND OUTLIVED THE STEP": the flow test then
# ends it itself, by its recorded pid).
#
# The step runs in its own session here, so a signal to its process group (STUB_GROUP=1, a Ctrl-C at
# a terminal) cannot reach this test. FLOW_RACE=<t> copies the step with one line added right after
# run_step starts a step - a SIGTERM to the step itself, which bash runs as a trap BEFORE CHILD=$! -
# and FLOW_SLOW_SETSID=<t> puts a setsid on PATH that waits 0.5 s before it makes that round a
# session leader: together they reproduce the two windows run_step and stop_child close.
#
# Added with the widened traps (2026-12-22): STUB_SIGS="<sig> ..." sends each of those signals to the
# step in turn while the box step named by STUB_SIG_AT runs (default: STUB_SIG twice); STUB_SLOW=<t>
# makes round <t> take 1.5 s; FLOW_PIPE=1 gives the step a stdout and stderr that are a pipe whose
# reader goes away after 0.7 s having read nothing (the step's output is then lost, so only the call
# log is checked); FLOW_CUT=<file> runs a copy of the step with one line added in its put-back, just
# before the ICD restore: while <file> exists it is deleted and an unbound variable is expanded, which
# under the step's set -u ends bash once, as a fault in its own put-back code would (no signal: every
# signal a person sends is now quieted there, and a fault signal would leave a crash report).
#
#   bash checks/flow_test.sh      (output: checks/flow_test.txt; checks/mut_flow.py mutation-checks it)
set -u
HERE=$(cd "$(dirname "$0")/.." && pwd)
ROOT=$(git -C "$HERE" rev-parse --show-toplevel)
REL=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
R=$W/repo
mkdir -p $R/$REL $R/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100 $R/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104 $W/bin
git -C $R init -q
SCRIPT=${FLOW_SCRIPT:-$HERE/run_fifostat.sh}   # FLOW_SCRIPT: checks/mut_flow.py's mutant
cp $SCRIPT $R/$REL/run_fifostat.sh
# the race copy: one line after the line that starts a step
RUNSTART='  setsid env --default-signal=INT "$@" 7>&- 8>&- &'
if grep -qxF "$RUNSTART" $SCRIPT; then
  awk -v l="$RUNSTART" '{print} $0 == l {print "  case \"$*\" in *v56k_aa_round.py*cells_${FLOW_RACE:-none}.json*) kill -TERM $$;; esac   # flow_test.sh FLOW_RACE"}' \
    $SCRIPT > $R/$REL/run_fifostat_race.sh
else
  cp $SCRIPT $R/$REL/run_fifostat_race.sh    # (the pre-review step has no run_step: nothing to add)
fi
# the cut copy: one line before the put-back's ICD restore (FLOW_CUT)
RESTORELINE='  run_step python3 $RESTORE --icd $ICD --want $ICDW --local || echo "!!! restore rc=$?"'
if grep -qxF "$RESTORELINE" $SCRIPT; then
  awk -v l="$RESTORELINE" '$0 == l {print "  if [ -n \"${FLOW_CUT:-}\" ] && [ -f \"$FLOW_CUT\" ]; then rm -f \"$FLOW_CUT\"; : \"$FLOW_UNBOUND_VARIABLE\"; fi   # flow_test.sh FLOW_CUT"} {print}' \
    $SCRIPT > $R/$REL/run_fifostat_cut.sh
else
  cp $SCRIPT $R/$REL/run_fifostat_cut.sh     # (no such line: nothing to add)
fi
cp $HERE/cells_*.json $R/$REL/
ln -s $HERE/glide3x_h5_094l_fifostat_c_448c4535.dll $R/$REL/
ln -s $ROOT/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll $R/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/
ln -s $ROOT/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll $R/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/
cat > $W/bin/python3 <<'EOF'
#!/bin/bash
# stub: log, then the scenario's exit code. Never runs Python.
args="$*"
short=$(echo "$args" | sed -E 's#[^ ]*/##g')
case "$args" in
  *v56k_aa_round.py*) echo "CALL $short [GLIDE=$(basename "${V56K_CLEANROOM_GLIDE:-}") ICD=$(basename "${V56K_CLEANROOM_ICD:-}")]" >> $STUBLOG;;
  *) echo "CALL $short" >> $STUBLOG;;
esac
# signals to the step while one of its box steps runs (STUB_SIG_AT: a word of that step's command;
# STUB_SIGS: the signals in turn, default STUB_SIG twice)
if [ -n "${STUB_SIG_AT:-}" ] && [[ "$args" == *"$STUB_SIG_AT"* ]]; then
  for s in ${STUB_SIGS:-${STUB_SIG:-TERM} ${STUB_SIG:-TERM}}; do kill -$s $PPID; sleep 0.3; done
  echo "STEP $STUB_SIG_AT ended" >> $STUBLOG
fi
case "$args" in
  *box_state.py*--glide\ 877684c2*) [ "$STUB_STATE" = 0104 ] && exit 0 || exit 1;;
  *box_state.py*--glide\ d2c099dc*) [ "$STUB_STATE" = 0100 ] && exit 0 || exit 1;;
  *box_state.py*) [ "$STUB_STATE" = 0100 ] && exit 0 || exit 1;;
  *fifostep.py\ clear*) [ "${STUB_CLEAR_RC:-0}" = 0 ] && { echo "CLEAR: ok"; exit 0; } || { echo "CLEAR: !!! 1 problem(s) above"; exit 1; };;
  *v56k_aa_round.py*cells_${STUB_KILL:-none}.json*|*v56k_aa_round.py*cells_${STUB_HANG:-none}.json*)
    # a round that OUTLIVES the signal to the step: it stops only when the step stops it
    echo $$ > $STUBLOG.round
    stop=0
    trap 'echo "ROUND got INT" >> $STUBLOG; [ "${STUB_DEAF:-0}" = 0 ] && stop=1' INT
    trap 'echo "ROUND got TERM" >> $STUBLOG; [ "${STUB_DEAF:-0}" = 2 ] || stop=2' TERM
    case "$args" in
      *cells_${STUB_KILL:-none}.json*)
        if [ "${STUB_GROUP:-0}" = 1 ]; then kill -${STUB_SIG:-TERM} -- -$PPID; else kill -${STUB_SIG:-TERM} $PPID; fi;;
    esac
    n=0
    while [ $stop = 0 ] && [ $n -lt 150 ]; do sleep 0.2; n=$((n+1)); done
    [ $stop = 0 ] && { echo "ROUND never stopped" >> $STUBLOG; exit 99; }
    [ $stop = 1 ] && sleep 1     # its finally: the agent checked, the ring saved
    echo "ROUND ended" >> $STUBLOG
    [ $stop = 1 ] && exit 130 || exit 143;;
  *v56k_aa_round.py*cells_${STUB_FAIL:-none}.json*) echo "[00:00:01] STOP: a cell failed"; exit 1;;
  *v56k_aa_round.py*cells_${STUB_SLOW:-none}.json*) sleep 1.5; echo "ROUND slow ended" >> $STUBLOG; exit 0;;
  *fifostep.py\ close*) exit ${STUB_CLOSE_RC:-0};;
  *fifostep.py\ fetch*) exit ${STUB_FETCH_RC:-0};;
esac
exit 0
EOF
cat > $W/bin/setsid <<'EOF'
#!/bin/bash
# FLOW_SLOW_SETSID=<t>: the round of <t> becomes a session leader only 0.5 s after it was started
case "$*" in *v56k_aa_round.py*cells_${FLOW_SLOW_SETSID:-none}.json*) sleep 0.5;; esac
exec /usr/bin/setsid "$@"
EOF
chmod +x $W/bin/python3 $W/bin/setsid

run() {   # run <name> <want rc> [VAR=value...]
  local name=$1 want=$2 script=run_fifostat.sh pid rc a; shift 2
  case " $* " in *" FLOW_RACE="*) script=run_fifostat_race.sh;; esac
  for a in "$@"; do case "$a" in FLOW_CUT=*) script=run_fifostat_cut.sh; : > "${a#FLOW_CUT=}";; esac; done
  rm -rf $R/$REL/traces $R/$REL/prev* $R/$REL/round_* $R/$REL/*.txt
  export STUBLOG=$W/$name.log
  : > $STUBLOG
  rm -f $STUBLOG.round
  if [[ " $* " == *" FLOW_PIPE=1 "* ]]; then
    # the log's reader goes away after 0.7 s, having read nothing: the step's output is lost
    env FIFOSTAT_STOP_WAIT=8 FIFOSTAT_STOP_WAIT2=4 FIFOSTAT_TERM_WAIT=4 "$@" PATH=$W/bin:$PATH STUBLOG=$STUBLOG \
      /usr/bin/setsid bash $R/$REL/$script 2>&1 | { sleep 0.7; }
    rc=${PIPESTATUS[0]}
    : > $W/$name.out
  else
    env FIFOSTAT_STOP_WAIT=8 FIFOSTAT_STOP_WAIT2=4 FIFOSTAT_TERM_WAIT=4 "$@" PATH=$W/bin:$PATH STUBLOG=$STUBLOG \
      /usr/bin/setsid bash $R/$REL/$script > $W/$name.out 2>&1
    rc=$?
  fi
  # a round still running once the step has ended: the defect the review found - said, then ended
  if [ -f $STUBLOG.round ]; then
    pid=$(cat $STUBLOG.round)
    if kill -0 $pid 2> /dev/null; then
      echo "ROUND OUTLIVED THE STEP" >> $STUBLOG
      kill -KILL -- -$pid 2> /dev/null || kill -KILL $pid 2> /dev/null
    fi
  fi
  echo "== $name: rc $rc (want $want) $([ $rc = $want ] && echo ok || echo '!!! WRONG')"
  [ $rc = $want ] || BAD=1
  sed 's/^/   /' $STUBLOG
  grep -E "^RESULT|^!!!|^== the step|^== putting" $W/$name.out | sed 's/^/   out: /'
}
expect() {   # expect <name> <description> <grep -E pattern on the call log> <want count>
  local n
  n=$(grep -cE "$3" $W/$1.log)
  echo "   check: $2: $n (want $4) $([ "$n" = "$4" ] && echo ok || echo '!!! WRONG')"
  [ "$n" = "$4" ] || BAD=1
}
expect_out() {   # expect_out <name> <description> <grep -E pattern on the step's output> <want count>
  local n
  n=$(grep -cE "$3" $W/$1.out)
  echo "   check: $2: $n (want $4) $([ "$n" = "$4" ] && echo ok || echo '!!! WRONG')"
  [ "$n" = "$4" ] || BAD=1
}
order() {    # order <name> <description> <pattern>... : each pattern matches a line after the previous one's
  local name=$1 what=$2; shift 2
  local last=0 p l okk=1
  for p in "$@"; do
    l=$(awk -v s=$last -v p="$p" 'NR > s && $0 ~ p {print NR; exit}' $W/$name.log)
    if [ -z "$l" ]; then okk=0; break; fi
    last=$l
  done
  echo "   check: $what: $([ $okk = 1 ] && echo ok || echo "!!! WRONG at /$p/")"
  [ $okk = 1 ] || BAD=1
}
PUTBACK=("fifostep.py close cells_rt.json" "fifostep.py fetch" "fifostep.py unstage 448c4535"
         "restore_icd.py --icd opengl32_retail_v0.1.100.dll --want aa5b20e2 --local" "local_glides.py$"
         "box_state.py --glide d2c099dc --icd aa5b20e2" "deployhold.py release")
stopped() {  # stopped <name>: the round ended before the box was touched, and nothing outlived the step
  order $1 "the round ENDED before any of the box was put back, in order" "ROUND ended" "${PUTBACK[@]}"
  expect $1 "the box is put back once" "fifostep.py close|restore_icd.py|deployhold.py release" 3
  expect $1 "no round outlived the step" "ROUND (OUTLIVED THE STEP|never stopped)" 0
  expect $1 "no host checks after a stopped step" "fifostep.py (check|loads|sim)" 0
}
BAD=0
run all_ok_0100 0 STUB_STATE=0100
order all_ok_0100 "box steps in order" "box_state.py$" "local_glides.py$" "deployhold.py hold" "fifostep.py clear" \
  "cells_rt.json" "cells_tse.json.*--no-reboot" "cells_q3.json.*--no-reboot" "cells_ut.json.*--no-reboot" \
  "cells_d3.json.*--no-reboot" "${PUTBACK[@]}" "fifostep.py check" "fifostep.py loads" "fifostep.py sim"
expect all_ok_0100 "the first round reboots (no --no-reboot)" "cells_rt.json.*--no-reboot" 0
expect all_ok_0100 "every round stages the fifostat DLL and the 0.1.100 ICD" "GLIDE=glide3x_h5_094l_fifostat_c_448c4535.dll ICD=opengl32_retail_v0.1.100.dll" 5
expect all_ok_0100 "close names every cells file" "fifostep.py close cells_rt.json cells_tse.json cells_q3.json cells_ut.json cells_d3.json$" 1
expect all_ok_0100 "fetch names every cells file" "fifostep.py fetch cells_rt.json cells_tse.json cells_q3.json cells_ut.json cells_d3.json traces" 1
expect all_ok_0100 "unstage waits at most 60 s for a game" "fifostep.py unstage 448c4535 .* --wait 60$" 1
expect all_ok_0100 "released once" "deployhold.py release" 1
run all_ok_0104 0 STUB_STATE=0104
expect all_ok_0104 "every round stages the 0.1.104 ICD" "ICD=opengl32_retail_v0.1.104.dll" 5
expect all_ok_0104 "restore puts 0.1.104 back" "restore_icd.py --icd opengl32_retail_v0.1.104.dll --want c8a1f86d --local" 1
expect all_ok_0104 "the after-state read is 0104's" "box_state.py --glide 877684c2 --icd c8a1f86d" 2
run neither_state 1 STUB_STATE=other
expect neither_state "no hold taken" "deployhold.py" 0
expect neither_state "no round" "v56k_aa_round.py" 0
run q3_fails 1 STUB_STATE=0100 STUB_FAIL=q3
expect q3_fails "rounds after q3 not run" "cells_(ut|d3).json --outdir" 0
expect q3_fails "fetch names the rounds that ran" "fifostep.py fetch cells_rt.json cells_tse.json cells_q3.json traces" 1
expect q3_fails "the box still put back" "restore_icd.py" 1
expect q3_fails "released once" "deployhold.py release" 1
# the review's case: SIGTERM to the step while the tse round runs; the round keeps running until the
# step stops it
run tse_killed 143 STUB_STATE=0100 STUB_KILL=tse
expect tse_killed "rounds after tse not run" "cells_(q3|ut|d3).json --outdir" 0
expect tse_killed "the round was stopped with ONE SIGINT" "ROUND got INT" 1
expect tse_killed "no SIGTERM was needed" "ROUND got TERM" 0
expect tse_killed "the trap fetches the rounds that started" "fifostep.py fetch cells_rt.json cells_tse.json traces" 1
stopped tse_killed
# a Ctrl-C at a terminal: SIGINT to the step's whole process group - the round is in its own session,
# so only the step's own SIGINT reaches it
run tse_group_int 130 STUB_STATE=0100 STUB_KILL=tse STUB_SIG=INT STUB_GROUP=1
expect tse_group_int "the round got one SIGINT, the step's" "ROUND got INT" 1
expect_out tse_group_int "the step said which signal stopped it" "^!!! SIGINT at" 1
stopped tse_group_int
run tse_usr1 138 STUB_STATE=0100 STUB_KILL=tse STUB_SIG=USR1
expect_out tse_usr1 "SIGUSR1 is trapped, not fatal to bash" "^!!! SIGUSR1 at" 1
stopped tse_usr1
# a round that ignores SIGINT: SIGINT, SIGINT, then SIGTERM
run tse_deaf 143 STUB_STATE=0100 STUB_KILL=tse STUB_DEAF=1 FIFOSTAT_STOP_WAIT=1 FIFOSTAT_STOP_WAIT2=1
order tse_deaf "SIGINT, SIGINT, SIGTERM, in that order" "ROUND got INT" "ROUND got INT" "ROUND got TERM" "ROUND ended"
expect tse_deaf "two SIGINTs" "ROUND got INT" 2
stopped tse_deaf
# a round that nothing stops: the box is NOT touched beside it and the hold is NOT released
run tse_stuck 143 STUB_STATE=0100 STUB_KILL=tse STUB_DEAF=2 FIFOSTAT_STOP_WAIT=1 FIFOSTAT_STOP_WAIT2=1 FIFOSTAT_TERM_WAIT=2
order tse_stuck "SIGINT, SIGINT, SIGTERM, in that order" "ROUND got INT" "ROUND got INT" "ROUND got TERM"
expect tse_stuck "nothing put back beside a round still running" "fifostep.py (close|fetch|unstage)|restore_icd.py|box_state.py --glide" 0
expect tse_stuck "the hold is not released beside it" "deployhold.py release" 0
expect_out tse_stuck "the step says the round is STILL running" "STILL running" 2
expect tse_stuck "the round did outlive the step (this test ended it)" "ROUND OUTLIVED THE STEP" 1
# the windows: a signal between run_step's start of the round and CHILD=$!, while that round is not
# yet a session leader
run race_start 143 STUB_STATE=0100 STUB_HANG=tse FLOW_RACE=tse FLOW_SLOW_SETSID=tse
expect race_start "the round was stopped with ONE SIGINT" "ROUND got INT" 1
stopped race_start
# signals while the box is put back are reported and ignored, and the step they land in is waited
# for to its end - from the end path and from the trap
run term_during_putback 0 STUB_STATE=0100 STUB_SIG_AT="fifostep.py unstage"
order term_during_putback "the interrupted step ended before the next began" "fifostep.py unstage" \
  "STEP fifostep.py unstage ended" "restore_icd.py" "box_state.py --glide d2c099dc" "deployhold.py release" "fifostep.py sim"
expect term_during_putback "the box put back once" "CALL (fifostep.py unstage|restore_icd.py)" 2
expect_out term_during_putback "both signals reported and ignored" "^!!! a signal came while the box is being put back - ignored" 2
expect_out term_during_putback "the put-back is not marked failed" "^!!! unstage rc" 0
run clear_fails_term_in_trap 1 STUB_STATE=0100 STUB_CLEAR_RC=1 STUB_SIG_AT="fifostep.py unstage"
order clear_fails_term_in_trap "the trap's put-back finished, in order" "fifostep.py unstage" \
  "STEP fifostep.py unstage ended" "restore_icd.py" "box_state.py --glide d2c099dc" "deployhold.py release"
expect clear_fails_term_in_trap "the box put back once" "CALL (fifostep.py unstage|restore_icd.py)" 2
expect_out clear_fails_term_in_trap "both signals reported and ignored" "^!!! a signal came while the box is being put back - ignored" 2
# the widened traps (2026-12-22): QUIT and PIPE during a round stop the step as SIGTERM does
run tse_quit 131 STUB_STATE=0100 STUB_KILL=tse STUB_SIG=QUIT
expect_out tse_quit "SIGQUIT is trapped (untrapped, bash ignores it and the step goes on)" "^!!! SIGQUIT at" 1
stopped tse_quit
run tse_pipe 141 STUB_STATE=0100 STUB_KILL=tse STUB_SIG=PIPE
expect_out tse_pipe "SIGPIPE is trapped" "^!!! SIGPIPE at" 1
stopped tse_pipe
for sg in XCPU:152 XFSZ:153 VTALRM:154 PROF:155; do   # PROF untrapped ends bash at once; the others via the EXIT trap
  run tse_${sg%%:*} ${sg##*:} STUB_STATE=0100 STUB_KILL=tse STUB_SIG=${sg%%:*}
  expect_out tse_${sg%%:*} "SIG${sg%%:*} is trapped" "^!!! SIG${sg%%:*} at" 1
  stopped tse_${sg%%:*}
done
# the log's reader goes away while round_rt runs: the step's next write raises SIGPIPE, the step stops
# and puts the box back - with PIPE untrapped, bash's EXIT trap would write to the dead pipe at once
# and a second SIGPIPE would end bash outright (bash 5), the box left as it was
run log_reader_gone 141 STUB_STATE=0100 STUB_SLOW=rt FLOW_PIPE=1
expect log_reader_gone "round_rt ran to its end" "ROUND slow ended" 1
expect log_reader_gone "no round after rt" "cells_(tse|q3|ut|d3).json --outdir" 0
order log_reader_gone "the box put back, in order" "ROUND slow ended" "fifostep.py close cells_rt.json" \
  "fifostep.py fetch cells_rt.json cells_tse.json traces" "fifostep.py unstage 448c4535" \
  "restore_icd.py --icd opengl32_retail_v0.1.100.dll --want aa5b20e2 --local" "local_glides.py$" \
  "box_state.py --glide d2c099dc --icd aa5b20e2" "deployhold.py release"
expect log_reader_gone "the ICD restored once" "restore_icd.py" 1
expect log_reader_gone "released once" "deployhold.py release" 1
# every other trapped signal during the put-back: reported (PIPE and XFSZ silently) and ignored
run putback_more_signals 0 STUB_STATE=0100 STUB_SIG_AT="fifostep.py unstage" STUB_SIGS="QUIT PIPE XCPU XFSZ VTALRM PROF"
order putback_more_signals "the interrupted step ended before the next began" "fifostep.py unstage" \
  "STEP fifostep.py unstage ended" "restore_icd.py" "box_state.py --glide d2c099dc" "deployhold.py release" "fifostep.py sim"
expect putback_more_signals "the box put back once" "CALL (fifostep.py unstage|restore_icd.py)" 2
expect_out putback_more_signals "QUIT, XCPU, VTALRM and PROF reported; PIPE and XFSZ ignored silently" \
  "^!!! a signal came while the box is being put back - ignored" 4
expect_out putback_more_signals "the put-back is not marked failed" "^!!! unstage rc" 0
# the put-back cut short by something no trap can quiet (a fault in its own code: FLOW_CUT): the step
# is marked clean only after its put-back, so the EXIT trap puts the box back itself, from the start
run putback_cut_short 1 STUB_STATE=0100 FLOW_CUT=$W/cut.flag
order putback_cut_short "the trap put the box back after the cut-off put-back, in order" "fifostep.py unstage" \
  "fifostep.py close" "fifostep.py fetch" "fifostep.py unstage" "restore_icd.py" "local_glides.py$" \
  "box_state.py --glide d2c099dc" "deployhold.py release"
expect putback_cut_short "the ICD restored once, by the trap" "restore_icd.py" 1
expect putback_cut_short "the games asked to close twice (end path, then the trap)" "CALL fifostep.py close" 2
expect putback_cut_short "released once" "deployhold.py release" 1
expect putback_cut_short "no host checks" "fifostep.py (check|loads|sim)" 0
expect_out putback_cut_short "the step says it ended before its end path" "^== the step is ending before its end path" 1
expect_out putback_cut_short "the step says it did not finish" "^!!! the step did NOT finish" 1
run clear_fails 1 STUB_STATE=0100 STUB_CLEAR_RC=1
expect clear_fails "no round" "v56k_aa_round.py" 0
expect clear_fails "nothing fetched (no round started)" "fifostep.py fetch" 0
expect clear_fails "the trap still closes, unstages and restores" "fifostep.py (close|unstage)|restore_icd.py" 3
expect clear_fails "released once" "deployhold.py release" 1
run fetch_fails 1 STUB_STATE=0100 STUB_FETCH_RC=1
expect fetch_fails "the rest of the cleanup still runs" "fifostep.py unstage|restore_icd.py|deployhold.py release" 3
run close_fails 1 STUB_STATE=0100 STUB_CLOSE_RC=1
expect close_fails "the rest of the cleanup still runs" "fifostep.py (fetch|unstage)|restore_icd.py|deployhold.py release" 4
expect_out close_fails "the result names the cleanup" "^RESULT: !!! FAILED: cleanup" 1
echo "FLOW: $([ $BAD = 0 ] && echo 'every scenario took the expected path' || echo '!!! SOME SCENARIOS WRONG')"
exit $BAD
