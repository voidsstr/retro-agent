#!/bin/bash
# hybrid.sh <name> : rebuild pgo-host's exact make line with CC=ccwrap.sh (env CCW_* chooses the files); the DLL
# goes to experiments/opengl32_v0.1.106-<name>_<md5 8>.dll. Experiments only - nothing here is a candidate.
set -euo pipefail
C=/home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/build/cand-pgo
G=$C/build/retro3dfx-gl
NAME=$1
L=$(ls -t $C/logs/pgo-host-2*.log | grep -v check | head -1)   # pgo-host-<stamp>.log only, never pgo-host-tg/-hot
MKLINE=$(sed -n '5s/^make: //p' "$L")
EXP=${MKLINE/CC=i686-w64-mingw32-gcc\\ -flto/CC=$C/experiments/ccwrap.sh\\ -flto}
[ "$EXP" != "$MKLINE" ] || { echo "hybrid: CC not found in $L" >&2; exit 1; }
cd $C/experiments
export CCW_LOG=$C/experiments/$NAME.ccw
: > "$CCW_LOG"
unset MAKEFLAGS CFLAGS LDFLAGS
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1798009680
make -C $G -f Makefile.mgw clean > $NAME.log 2>&1
rm -f $G/lib/opengl32.dll
eval "$EXP -j$(nproc)" >> $NAME.log 2>&1 || { echo "hybrid: make failed, see $C/experiments/$NAME.log" >&2; exit 1; }
M=$(md5sum < $G/lib/opengl32.dll | cut -c1-32)
cp $G/lib/opengl32.dll $C/experiments/opengl32_v0.1.106-${NAME}_${M:0:8}.dll
echo "$C/experiments/opengl32_v0.1.106-${NAME}_${M:0:8}.dll $M (log from $L; $(grep -c . $CCW_LOG) wrapped compiles)"
