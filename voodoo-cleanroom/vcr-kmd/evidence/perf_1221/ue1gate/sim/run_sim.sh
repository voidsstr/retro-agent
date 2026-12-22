#!/bin/bash
# ue1gate/sim/run_sim.sh - run ue1gate's or ue1prof3's step script end to end against a FAKE .124
# (clean-room lane, 2026-12-22). Nothing here talks to a box:
#   - every Python process loads sitecustomize.py: no socket connects, nothing under /mnt, fast sleeps;
#   - safe-reboot, deployhold, box_state, local_glides and ovstep are stubs;
#   - `sleep` is a 50 ms shim;
#   - the step runs in a scratch copy of the repo built from this worktree.
# The step's own code, ue1prof.py, ue1step.py, g2on3_check.py, tlsanswer.py, icdprof, and the bench's
# TITLES, bench_env, launch_bat, load_cells and cell_env all run for real. The agent, the round's
# game cells and vcrsamp are fakebox.py.
#
#   run_sim.sh [--again] ue1gate|ue1prof3 [VAR=value ...]      e.g.  run_sim.sh ue1gate SIM_FAULT=old
#
# --again: run the step a second time in the scratch tree an earlier run left in $SIM_DIR (only the fake
# box starts afresh) - a re-run in the same step folder, as the queue would do it. Its output goes to
# out_<step>_again.txt.
# Knobs (fakebox.py):
#   SIM_FAULT=old          B cells load system32's copy, as before the fix
#   SIM_NOLOG=<cell>[,...] those cells write no g2on3 log
#   SIM_REFUSE_B=1         B cells log a REFUSED call
#   SIM_B_DELTA=<fps>      B's fps offset
#   SIM_NOVCRCTL=1         no vcrctl.exe on the box
#   SIM_K32=0              kernel32.dll cannot be fetched
#   SIM_OLD_LOG=1          a stale g2on3 log for ut_b1
#   SIM_NOPROF=ut[,ug,dx]  vcrsamp ends with no profile for those titles
#   SIM_IGNORE_CLOSE=1     a game ignores WM_CLOSE (only taskkill /f ends it)
#   SIM_IMMORTAL=1         taskkill /f does not end a game either
# Knobs (fake_v56k_aa_round.py): SIM_BENCH_RC=<cell>=<rc|None>[,...] (a cell's v56k_bench exit; None =
# timed out), SIM_HANG=<cell> (that cell's game runs 600 s), SIM_LEAVE_GAME=<cell> (that cell's game is
# left running and its staged copy too - with SIM_IMMORTAL=1, a game nothing ends), SIM_SLOW_DEATH=<s> (after
# a TERM the round takes that long to end: the step must wait for it before its cleanup).
# SIM_SIGNAL=TERM|HUP|INT (with SIM_HANG): once the hang cell's game runs, that signal goes to the
# STEP'S bash alone - the case of review 2026-12-22's finding 3. With SIM_SIGNAL_GROUP=1 the step runs
# in a session of its own (setsid) and the signal goes to its whole process group instead, the round
# and the bench included (a terminal hangup or Ctrl-C, kill -- -<pgid>). The step starts with INT and
# QUIT at their defaults (env --default-signal), as a job a terminal started in the foreground does: a
# background child of this non-interactive script would otherwise start with them ignored, and bash
# cannot trap a signal ignored at its entry. The step must then end within 120 s; this
# prints whether the round's process outlived it ("ORPHAN") and the fake box's state afterwards.
# Knobs (stubs): SIM_BOXSTATE_RC (box_state's first call), SIM_BOXSTATE_AFTER_RC (every later call),
# SIM_REBOOT_RC.
# Prints the step's rc, where its output is and the fake box's final state ("[sim] box: {json}"). The
# scratch tree stays in $SIM_DIR (default: a new mktemp -d). It holds symlinks into this worktree, so
# delete it with rm -rf, which removes the links and never follows them.
set -u
again=0
[ "${1:-}" = --again ] && { again=1; shift; }
step=${1:?usage: run_sim.sh [--again] ue1gate|ue1prof3 [VAR=value ...]}; shift
case $step in ue1gate) sh=run_ue1gate.sh ;; ue1prof3) sh=run_ue1prof3.sh ;; *) echo "ue1gate or ue1prof3"; exit 2 ;; esac
HERE=$(cd "$(dirname "$0")" && pwd)
REAL=$(git -C "$HERE" rev-parse --show-toplevel)
EV=voodoo-cleanroom/vcr-kmd/evidence
W=${SIM_DIR:-$(mktemp -d)}
R=$W/repo
if [ $again = 1 ]; then
  [ -d "$R/$EV/perf_1221/$step" ] || { echo "--again needs SIM_DIR holding an earlier run's tree"; exit 2; }
else
rm -rf "$R" "$W/bin" "$W/sim"
mkdir -p "$R"/scripts/benchmarks "$R"/scripts/fleet "$R"/voodoo-cleanroom/tools/vcrsamp "$R"/$EV/perf_1220/trilist/gate \
  "$R"/$EV/perf_1221/glide094i "$R"/$EV/perf_1221/overlap "$R"/$EV/perf_1221/ue1gate "$R"/$EV/perf_1221/ue1prof3 \
  "$R"/$EV/perf_1221/ue1prof2 "$W"/bin
git -C "$R" init -q
ln -s "$REAL"/client "$R"/client
ln -s "$REAL"/$EV/perf_1219 "$R"/$EV/perf_1219
cp "$REAL"/scripts/benchmarks/*.py "$R"/scripts/benchmarks/
cp "$HERE"/fake_v56k_bench.py "$R"/scripts/benchmarks/v56k_bench.py
cp "$HERE"/fake_v56k_aa_round.py "$R"/scripts/benchmarks/v56k_aa_round.py
cp "$HERE"/fakebox.py "$R"/scripts/benchmarks/fakebox.py
mkdir -p "$W"/sim                          # the import path is a scratch copy: no folder of the real tree is
cp "$HERE"/sitecustomize.py "$HERE"/fakebox.py "$W"/sim/   # ever on PYTHONPATH, so no cache can land there
ln -s "$REAL"/voodoo-cleanroom/tools/vcrsamp/vcrsamp.exe "$REAL"/voodoo-cleanroom/tools/vcrsamp/README.md \
  "$R"/voodoo-cleanroom/tools/vcrsamp/
ln -s "$REAL"/$EV/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll "$R"/$EV/perf_1221/glide094i/
for f in ue1prof.py prof_ut.flat.txt prof_ug.flat.txt prof_dx.flat.txt modules_ut.txt modules_ug.txt modules_dx.txt; do
  cp "$REAL"/$EV/perf_1221/ue1prof2/$f "$R"/$EV/perf_1221/ue1prof2/
done
for d in ue1gate ue1prof3; do
  for f in "$REAL"/$EV/perf_1221/$d/*.py "$REAL"/$EV/perf_1221/$d/*.sh "$REAL"/$EV/perf_1221/$d/*.json; do
    [ -f "$f" ] && cp "$f" "$R"/$EV/perf_1221/$d/
  done
done
cat > "$R"/$EV/perf_1220/trilist/gate/box_state.py <<'PY'
# sim stub: the first call is the step's "before" check (SIM_BOXSTATE_RC), every later one SIM_BOXSTATE_AFTER_RC
import os, sys
from pathlib import Path
m = Path(os.environ["FAKEBOX"] + ".bsn")
n = int(m.read_text()) + 1 if m.exists() else 1
m.write_text(str(n))
print("BOX STATE (sim) call", n, sys.argv[1:])
sys.exit(int(os.environ.get("SIM_BOXSTATE_RC" if n == 1 else "SIM_BOXSTATE_AFTER_RC", "0")))
PY
printf 'import sys\nprint("LOCAL GLIDES (sim): none - as found", sys.argv[1:])\n' \
  > "$R"/$EV/perf_1221/glide094i/local_glides.py
printf 'import os, sys\nprint("safe-reboot (sim)", sys.argv[1:])\nsys.exit(int(os.environ.get("SIM_REBOOT_RC", "0")))\n' \
  > "$R"/scripts/fleet/safe-reboot.py
printf 'import sys\nprint("deployhold (sim)", sys.argv[1:])\n' > "$R"/scripts/fleet/deployhold.py
printf 'import sys\nprint(5 if sys.argv[1] == "aa" else "aa-ensure (sim): " + " ".join(sys.argv[1:]))\n' \
  > "$R"/$EV/perf_1221/overlap/ovstep.py
printf '#!/bin/bash\nexec /usr/bin/sleep 0.05\n' > "$W"/bin/sleep
chmod +x "$W"/bin/sleep
fi
export REAL_REPO="$REAL" FAKEBOX="$W/box.json" PYTHONPATH="$W/sim" PATH="$W/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
for kv in "$@"; do export "$kv"; done
rm -f "$FAKEBOX".bsn "$FAKEBOX".hang
python3 "$W"/sim/fakebox.py init || { echo "!!! fakebox init failed"; exit 2; }
out=$W/out_$step.txt
[ $again = 1 ] && out=$W/out_${step}_again.txt
kill_tree() {    # as ../steplib.sh: by pid, frozen before its children are listed
  local p=$1 k
  kill -STOP "$p" 2> /dev/null || return 0
  for k in $(ps -o pid= --ppid "$p" 2> /dev/null); do kill_tree "$k"; done
  kill -TERM "$p" 2> /dev/null; kill -CONT "$p" 2> /dev/null
}
if [ -n "${SIM_SIGNAL:-}" ]; then
  if [ -n "${SIM_SIGNAL_GROUP:-}" ]; then      # not a group leader here: setsid execs, the pid stays
    setsid env --default-signal=INT,QUIT bash "$R"/$EV/perf_1221/$step/$sh > "$out" 2>&1 &
  else
    env --default-signal=INT,QUIT bash "$R"/$EV/perf_1221/$step/$sh > "$out" 2>&1 &
  fi
  spid=$!
  for i in $(seq 1200); do [ -s "$FAKEBOX".hang ] && break; kill -0 $spid 2> /dev/null || break; /usr/bin/sleep 0.1; done
  rp=$(head -1 "$FAKEBOX".hang 2> /dev/null)
  if [ -n "$rp" ] && [ -n "${SIM_SIGNAL_GROUP:-}" ]; then
    [ "$(ps -o pgid= -p $spid | tr -d ' ')" = $spid ] || { echo "[sim] !!! the step is not its own group"; kill_tree $spid; exit 2; }
    kill -"$SIM_SIGNAL" -- -$spid
    echo "[sim] $SIM_SIGNAL sent to the step's whole process group ($spid) while ${SIM_HANG:-?} ran in pid $rp"
  elif [ -n "$rp" ]; then
    kill -"$SIM_SIGNAL" $spid
    echo "[sim] $SIM_SIGNAL sent to the step's bash (pid $spid) while ${SIM_HANG:-?} ran in pid $rp"
  else
    echo "[sim] !!! the hang cell never started - no signal sent"
  fi
  for i in $(seq 1200); do kill -0 $spid 2> /dev/null || break; /usr/bin/sleep 0.1; done
  if kill -0 $spid 2> /dev/null; then
    echo "[sim] !!! STUCK: the step still ran 120 s after the signal - ending it and what it runs (their own pids)"
    kill_tree $spid
    wait $spid
    rc=124
  else
    wait $spid
    rc=$?
  fi
  if [ -n "$rp" ] && kill -0 "$rp" 2> /dev/null; then
    echo "[sim] !!! ORPHAN: the round (pid $rp) still ran after the step had ended - ending it now"
    kill_tree "$rp"
  elif [ -n "$rp" ]; then
    echo "[sim] the round (pid $rp) had ended when the step did"
  fi
else
  bash "$R"/$EV/perf_1221/$step/$sh > "$out" 2>&1
  rc=$?
fi
echo "[sim] box: $(python3 "$W"/sim/fakebox.py state)"
echo "[sim] $step rc=$rc - output $out (scratch tree $W)"
exit $rc
