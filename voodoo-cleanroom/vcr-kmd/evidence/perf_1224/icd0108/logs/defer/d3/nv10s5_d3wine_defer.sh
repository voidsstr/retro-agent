#!/bin/bash
# nv10s5_d3wine.sh - NV10 stage S5's live run (clean-room lane, ICD 0.1.107-nv10s5): DOOM 3's demo1
# under Wine 8 on our ICD over the recording fake glide3x, by tools/nv10s0e_d3wine.sh - run from a
# copy made here with exactly four changes, everything else (the tree copy and its checks, the
# recorder, the command line, the container's half) as that script has it:
#
#   1. HERE is this tree's voodoo-cleanroom (the copy lives in the workdir);
#   2. the icd arm's RETROGL_NV10 is <mode> (nv10s0e_d3wine.sh: flat);
#   3. the container is nv10s5-d3-<run no> (nv10s0e_d3wine.sh: nv10s2-s0e-<run no>);
#   4. the exe it accepts is the staged tree's DOOM 3 1.3.1 DOOM3.exe,
#      md5 aeb70394c2fb93a8d16b727c66fcaf38 (nv10s0e_d3wine.sh pins 1.3's,
#      7cd77c22b38c223ef1047083e374875a): the library's Doom3 tree became 1.3.1 on 2026-12-23
#      21:14-21:26 (DOOM3.exe, base/gamex86.dll, game01-03.pk4, pak008.pk4, version.inf
#      ExtVersion=1.3.1), after S4's live runs, so 1.3's exe is in no staged tree any more.
#
#   nv10s5_d3wine.sh copy <workdir>
#   nv10s5_d3wine.sh <ratio|flat> <icd.dll> <workdir>/d3 <workdir> <run no> [frames] [trace MB]
#
# copy is nv10s0e_d3wine.sh's (from /mnt/retro-share/Files/Games-Library/Doom3, read only).
# base/doomkey is the CD key file: never print it, and delete the workdir when the runs are done.
# Outputs as nv10s0e_d3wine.sh's: <workdir>/run<no>/ (nv10.trace, retrogl.log, qconsole.log,
# wine.out, run.txt), and the copy it ran, <workdir>/nv10s5_d3wine_<mode>.sh. No fleet box is
# touched. Proves nothing about a real board, speed or the picture. Our own code (MIT, as the ICD).
set -euo pipefail
HERE="/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom"
SRC="$HERE/tools/nv10s0e_d3wine.sh"
EXE131=aeb70394c2fb93a8d16b727c66fcaf38
gen() {   # gen <mode> <dest>
  python3 -I - "$SRC" "$2" "$HERE" "$1" "$EXE131" <<'PY'
import sys
from pathlib import Path
src, dst, here, mode, exe = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
s = src.read_text()
REP = {'HERE="$(cd "$(dirname "$0")/.." && pwd)"\n': 'HERE="%s"\n' % here,
       "  export RETROGL_NV10=flat RETROGL_NV10_TRACE=":
           "  export RETROGL_NV10=%s RETROGL_NV10_TRACE=" % mode,
       '--name "nv10s2-s0e-$RUNNO"': '--name "icd0108d-d3-$RUNNO" -e RETROGL_DEFER -e FX_PROFILE',
       "EXE_MD5=7cd77c22b38c223ef1047083e374875a        # the staged DOOM 3 1.3 DOOM3.exe\n":
           "EXE_MD5=%s        # the staged DOOM 3 1.3.1 DOOM3.exe (nv10s5_d3wine.sh)\n" % exe}
for old, new in REP.items():
    if s.count(old) != 1:
        sys.exit("nv10s5_d3wine: nv10s0e_d3wine.sh has %d copies of %r" % (s.count(old), old))
    s = s.replace(old, new)
dst.write_text(s)
print("nv10s5_d3wine: nv10s0e_d3wine.sh copied to %s (HERE, RETROGL_NV10=%s, container "
      "nv10s5-d3-<n>, the 1.3.1 exe; nothing else changed)" % (dst, mode))
PY
}
if [ "${1:-}" = copy ]; then
  WORK="${2:-}"
  [ -n "$WORK" ] || { echo "usage: $0 copy <workdir>"; exit 2; }
  mkdir -p "$WORK"
  gen flat "$WORK/nv10s5_d3wine_copy.sh"
  exec bash "$WORK/nv10s5_d3wine_copy.sh" copy "$WORK"
fi
MODE="${1:-}"
case "$MODE" in ratio|flat) ;; *)
  echo "usage: $0 copy <workdir> | $0 <ratio|flat> <icd.dll> <workdir>/d3 <workdir> <run no> [frames] [trace MB]"
  exit 2;; esac
WORK="${4:-}"
[ -n "$WORK" ] && [ -d "$WORK" ] || { echo "usage: $0 <ratio|flat> <icd.dll> <workdir>/d3 <workdir> <run no> [frames] [trace MB]"; exit 2; }
gen "$MODE" "$WORK/nv10s5_d3wine_$MODE.sh"
shift
exec bash "$WORK/nv10s5_d3wine_$MODE.sh" "$@"
