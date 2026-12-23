#!/usr/bin/env bash
# build.sh - V2PLAY.EXE, the Glide 2 call-stream replayer (README.md). Same rules as ../v2iter:
# no C runtime (kernel32 + user32), no instruction a P54C lacks, only stdcall-decorated Glide 2
# names looked up at run time.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$HERE/out"
X=i686-w64-mingw32-
mkdir -p "$OUT"
${X}gcc -O1 -march=pentium -mtune=pentium -Wall -Wextra -fno-builtin -mwindows -nostdlib \
    -fno-tree-loop-distribute-patterns -Wl,--no-insert-timestamp -e _start@0 \
    -o "$OUT/V2PLAY.EXE" "$HERE/v2play.c" -lkernel32 -luser32
SOURCE_DATE_EPOCH=0 ${X}strip -s "$OUT/V2PLAY.EXE"
python3 - "$OUT/V2PLAY.EXE" <<'PY'
import re, subprocess, sys
exe = sys.argv[1]
p = subprocess.run(["i686-w64-mingw32-objdump", "-p", exe], capture_output=True, text=True, check=True).stdout
d = subprocess.run(["i686-w64-mingw32-objdump", "-d", exe], capture_output=True, text=True, check=True).stdout
bad = [l for l in d.splitlines() if re.search(r"\bcmov|%xmm|%mm\d|\bfcomi|\bfucomi|sysenter|\bud2\b", l)]
if bad:
    sys.exit("build.sh: instructions a P54C lacks:\n" + "\n".join(bad[:10]))
dlls = sorted(set(re.findall(r"DLL Name: (\S+)", p)))
if dlls != ["KERNEL32.dll", "USER32.dll"]:
    sys.exit("build.sh: imports %s, want only KERNEL32.dll and USER32.dll" % dlls)
print("v2play: imports %s, P54C audit clean" % " ".join(dlls))
PY
md5sum "$OUT/V2PLAY.EXE"
