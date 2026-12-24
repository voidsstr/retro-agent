#!/bin/bash
# flagx.sh <name> <extra flags> : pgo-host's exact make line (logs/pgo-host-2*.log, line 5) with <extra flags> added to
# both CC and LD (LTO decides at the link); the DLL goes to experiments/opengl32_v0.1.106-<name>_<md5 8>.dll.
# Experiments only - nothing here is a candidate. fxdd.c's tag is set to 0.1.106-x-<name>.
set -euo pipefail
C=/home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/build/cand-pgo
G=$C/build/retro3dfx-gl
NAME=$1; EXTRA=$2
L=$(ls -t $C/logs/pgo-host-2*.log | grep -v check | head -1)
MKLINE=$(sed -n '5s/^make: //p' "$L")
EXP=${MKLINE/CC=i686-w64-mingw32-gcc\\ -flto/CC=i686-w64-mingw32-gcc\\ -flto\\ ${EXTRA// /\\ }}
EXP=${EXP/LD=i686-w64-mingw32-gcc\\ /LD=i686-w64-mingw32-gcc\\ ${EXTRA// /\\ }\\ }
[ "$(grep -o -- "${EXTRA%% *}" <<<"$EXP" | wc -l)" = 2 ] || { echo "flagx: flags not placed in CC and LD" >&2; exit 1; }
sed -i "s/\[voodoo-cleanroom [^]]*\]/[voodoo-cleanroom 0.1.106-x-$NAME]/" $G/src/mesa/drivers/glide/fxdd.c
cd $C/experiments
unset MAKEFLAGS CFLAGS LDFLAGS
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1798009680
{ echo "flagx $NAME: $EXTRA (from $L)"; echo "$EXP"; } > $NAME.log
make -C $G -f Makefile.mgw clean >> $NAME.log 2>&1
rm -f $G/lib/opengl32.dll
eval "$EXP -j$(nproc)" >> $NAME.log 2>&1 || { echo "flagx: make failed, see $C/experiments/$NAME.log" >&2; exit 1; }
M=$(md5sum < $G/lib/opengl32.dll | cut -c1-32)
cp $G/lib/opengl32.dll $C/experiments/opengl32_v0.1.106-${NAME}_${M:0:8}.dll
echo "$C/experiments/opengl32_v0.1.106-${NAME}_${M:0:8}.dll $M"
