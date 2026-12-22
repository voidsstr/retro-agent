# steplib.sh - sourced by run_ue1gate.sh and ../ue1prof3/run_ue1prof3.sh (perf_1221, 2026-12-22).
#
# 1. Stopping a step. Before this, a TERM or HUP sent to the step's bash ran its EXIT trap (finish) AT
#    ONCE while the foreground round kept running: finish released the hold and unstaged beside a live
#    round, the step exited 143, and the queue started its next READY step beside the orphan round
#    (review 2026-12-22, finding 3). Now:
#      stop_traps    TERM, HUP and INT only RECORD a stop request (stopped is then true), and end what
#                    this step runs in the background - the round (BG_PID) and the picture helper
#                    (BG_SIDE) - with every process below them, by their own pids. Never by name.
#      bgrun LOG CMD...  run CMD in the background (its output to LOG) and wait for it: a stop request
#                    ends it at once instead of after its last cell.
#      reap PID      wait for a background child, also across a stop request that interrupts the wait
#    The step then leaves at its next checkpoint (`stopped && exit 1`) through finish, which closes any
#    UE1 game left on the box (ue1step.py close) BEFORE it unstages the Glide that game holds.
#    A foreground command (safe-reboot, a short box call) is never interrupted: bash runs the trap
#    when it returns. A signal ignored when bash started (nohup's HUP, INT under a non-interactive
#    parent) cannot be trapped, and needs none. The processes stay in the caller's process group, so a
#    group-wide kill still reaches them as before.
# 2. move_aside DIR PATTERN...: an earlier run's outputs to DIR/prev_<stamp>/, so a re-run in the same
#    folder can never read a file the earlier run wrote (findings 1 and 4).

STOP_REQ=""      # the signals received, in order ("" = none)
BG_PID=""        # the background command bgrun waits for
BG_SIDE=""       # a second background process the step owns (the picture helper)
WAKE=0           # set by the trap: a wait it interrupted must be repeated

stopped() { [ -n "$STOP_REQ" ]; }

kill_tree() {    # kill_tree PID: stop it, end everything below it, then end it (SIGTERM; by pid only)
  local p=$1 k
  [ -n "$p" ] || return 0
  kill -STOP "$p" 2> /dev/null || return 0       # frozen first, so it cannot start a child after the listing
  for k in $(ps -o pid= --ppid "$p" 2> /dev/null); do kill_tree "$k"; done
  kill -TERM "$p" 2> /dev/null
  kill -CONT "$p" 2> /dev/null
  return 0
}

stop_request() {
  STOP_REQ="${STOP_REQ:+$STOP_REQ }$1"
  WAKE=1
  echo "!!! $1 received $(date +%H:%M:%S) - ending what this step runs (pids ${BG_PID:--}/${BG_SIDE:--} and below) and leaving through its cleanup"
  kill_tree "$BG_PID"
  kill_tree "$BG_SIDE"
}

stop_traps() {
  trap 'stop_request TERM' TERM
  trap 'stop_request HUP' HUP
  trap 'stop_request INT' INT
}

reap() {         # reap PID: its exit status; a wait a trap interrupted is repeated until the child is gone
  local rc
  while :; do
    WAKE=0
    wait "$1"
    rc=$?
    [ "$WAKE" = 1 ] || return $rc
  done
}

bgrun() {        # bgrun LOG CMD...: CMD in the background, its output to LOG; returns its exit status
  local log=$1 rc
  shift
  "$@" > "$log" 2>&1 &
  BG_PID=$!
  stopped && kill_tree "$BG_PID"                  # a request that came while it started
  reap "$BG_PID"
  rc=$?
  BG_PID=""
  return $rc
}

move_aside() {   # move_aside DIR PATTERN...: each match of DIR/PATTERN to DIR/prev_<stamp>/
  local d=$1 p f n=0 dest
  shift
  dest=$d/prev_$(date +%m%d_%H%M%S)
  for p in "$@"; do
    for f in $d/$p; do
      [ -e "$f" ] || continue
      mkdir -p "$dest" && mv "$f" "$dest"/ && n=$((n + 1))
    done
  done
  [ $n = 0 ] || echo "an earlier run's outputs ($n) moved to $dest/"
  return 0
}
