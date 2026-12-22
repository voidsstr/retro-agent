#!/bin/sh
# wine_check.sh - vcrsamp against vstarget.exe under Wine, in a throwaway
# container (the host has no Wine of its own):
#
#   make && make target
#   W=$(mktemp -d); cp vcrsamp.exe test/vstarget.exe test/wine_check.sh "$W"/
#   docker run --rm --init -v "$W:/w" retro-wine:bookworm sh /w/wine_check.sh
#   python3 test/eval_run.py "$W/out" --target test/vstarget.exe
#
# Never run it against a container that something else uses: it starts and
# ends its own wineserver in its own prefix. Results: /w/out/<case>.* and
# /w/out/rc.txt (one "case rc" line each).
set -u
export WINEDEBUG=-all WINEPREFIX=/tmp/wp WINEDLLOVERRIDES="mscoree,mshtml="
cd /w || exit 1
rm -rf out && mkdir -p out
wineboot -i >/dev/null 2>&1
wine cmd /c ver >/dev/null 2>&1
echo "wine: $(wine --version)" > out/env.txt

rc_of() { echo "$1 $2" >> out/rc.txt; }
# the target's vstarget.txt (deleted before it starts), up to 20 s
wait_txt() {
    i=0
    while [ ! -s vstarget.txt ]; do
        sleep 1; i=$((i + 1)); [ $i -gt 20 ] && break
    done
    sleep 1
}

# vcrsamp waits (--new --wait) for a process started after it - the order the
# .124 script uses - then samples the busiest thread with stacks
run_case() { # name, vstarget args, vcrsamp extra args...
    name=$1; targs=$2; shift 2
    wine vcrsamp.exe vstarget.exe "Z:\\w\\out\\$name.txt" --new --wait 30 --log "Z:\\w\\out\\$name.log" "$@" \
        > "out/$name.stdout" 2>&1 &
    vs=$!
    sleep 2
    # shellcheck disable=SC2086
    wine vstarget.exe $targs > "out/$name.target.stdout" 2>&1 &
    tg=$!
    wait $vs; r=$?
    rc_of "$name" "$r"
    wait $tg
    cp vstarget.txt "out/$name.vstarget.txt" 2>/dev/null
    cp vstarget.log "out/$name.vstarget.log" 2>/dev/null
}

# 1. busiest thread, stacks: spin_leaf, chain back to main; the target runs on
#    after sampling stops, so vstarget.log holds iter/s with and without vcrsamp
run_case spin "24 spin" --delay 2 --secs 8 --stack
# 2. the target exits while sampled: end=process-exit, rc 0
run_case exit "7 spin" --delay 1 --secs 60 --stack
# 3. a chain deeper than --chain: every walk stops at the depth limit
run_case deep "14 deep" --delay 2 --secs 6 --stack --chain 32 --raw 32
# 4. a thread inside a system call, sampled by --thread first (the main thread)
run_case wait "14 wait" --delay 2 --secs 6 --stack --thread first
# 5. an idle process: busiest must refuse (rc 7)
run_case idle "8 idle" --delay 1 --secs 4
# 6. one named thread: the decoy, read from vstarget.txt once the target is up
rm -f vstarget.txt
wine vstarget.exe 16 spin > out/decoy.target.stdout 2>&1 &
tg=$!
wait_txt
dtid=$(sed -n 's/.*decoy_tid=\([0-9]*\).*/\1/p' vstarget.txt)
wine vcrsamp.exe vstarget.exe 'Z:\w\out\decoy.txt' --delay 1 --secs 6 --stack --thread "$dtid" \
    --log 'Z:\w\out\decoy.log' > out/decoy.stdout 2>&1
rc_of decoy $?
wait $tg
cp vstarget.txt out/decoy.vstarget.txt
# 7. refusals: no such process (rc 4), bad arguments (rc 2)
wine vcrsamp.exe nosuch.exe 'Z:\w\out\none.txt' --wait 1 > out/none.stdout 2>&1
rc_of none $?
wine vcrsamp.exe vstarget.exe 'Z:\w\out\args.txt' --hz 5000 > out/args.stdout 2>&1
rc_of args $?
# 8. the stop file ends a run early, rc 0
wine vstarget.exe 20 spin > out/stopf.target.stdout 2>&1 &
tg=$!
sleep 2
wine vcrsamp.exe vstarget.exe 'Z:\w\out\stopf.txt' --delay 1 --secs 60 > out/stopf.stdout 2>&1 &
vs=$!
sleep 6
: > out/stopf.txt.stop
wait $vs
rc_of stopf $?
wait $tg
# 9. --resume on a thread that is running: nothing to undo, rc 0, and it says so
rm -f vstarget.txt
wine vstarget.exe 8 spin > out/resume.target.stdout 2>&1 &
tg=$!
wait_txt
mtid=$(sed -n 's/.*main_tid=\([0-9]*\).*/\1/p' vstarget.txt)
wine vcrsamp.exe --resume "$mtid" > out/resume.stdout 2>&1
rc_of resume $?
wait $tg
# 10. --nth 2: a warm-up run first (seen and skipped), then the one sampled
rm -f vstarget.txt vstarget.log
wine vcrsamp.exe vstarget.exe "Z:\\w\\out\\nth.txt" --nth 2 --wait 60 --delay 1 --secs 4 --stack \
    --log "Z:\\w\\out\\nth.log" > out/nth.stdout 2>&1 &
vs=$!
sleep 2
wine vstarget.exe 5 spin > out/nth1.target.stdout 2>&1
cp vstarget.txt out/nth1.vstarget.txt 2>/dev/null
rm -f vstarget.txt vstarget.log
sleep 1
wine vstarget.exe 12 spin > out/nth.target.stdout 2>&1 &
tg=$!
wait $vs; rc_of nth $?
wait $tg
cp vstarget.txt out/nth.vstarget.txt 2>/dev/null
cp vstarget.log out/nth.vstarget.log 2>/dev/null
# Wine's own ntdll/kernel32, for icdprof --exports (system-call naming)
for d in ntdll kernel32 kernelbase; do
    cp "/usr/lib/i386-linux-gnu/wine/i386-windows/$d.dll" "out/wine_$d.dll" 2>/dev/null
done
wineserver -k 2>/dev/null
cat out/rc.txt
