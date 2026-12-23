#!/usr/bin/env bash
# build.sh - v2iter, the iterated-colour and FPU black-box test for any Glide 2 or Glide 3 DLL
# (README.md).
#
#   bash voodoo-cleanroom/voodoo2/tools/v2iter/build.sh     -> tools/v2iter/out/V2ITER.EXE
#
# Fails the build if the exe:
#   - holds an instruction a P54C lacks (CMOV, MMX/SSE registers, FCOMI, SYSENTER) - .243 is one;
#   - imports anything but KERNEL32.dll and USER32.dll (no C runtime: Glide is LoadLibrary'd);
#   - names a Glide entry point other than the stdcall-decorated _grFoo@N that 3dfx's DLLs export.
# The scene's floats are computed once, in this one binary, before any Glide is loaded, so every
# DLL and every frame is handed the same bits whatever x87 precision gcc's code keeps them at.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$HERE/out"
X=i686-w64-mingw32-
mkdir -p "$OUT"
${X}gcc -O1 -march=pentium -mtune=pentium -Wall -Wextra -fno-builtin -mwindows -nostdlib \
    -fno-tree-loop-distribute-patterns -Wl,--no-insert-timestamp -e _start@0 \
    -o "$OUT/V2ITER.EXE" "$HERE/v2iter.c" -lkernel32 -luser32
SOURCE_DATE_EPOCH=0 ${X}strip -s "$OUT/V2ITER.EXE"

python3 - "$OUT/V2ITER.EXE" "$HERE/../g2shot/exports.txt" <<'PY'
import re, subprocess, sys
exe, g2 = sys.argv[1], sys.argv[2]
p = subprocess.run(["i686-w64-mingw32-objdump", "-p", exe], capture_output=True, text=True, check=True).stdout
d = subprocess.run(["i686-w64-mingw32-objdump", "-d", exe], capture_output=True, text=True, check=True).stdout
bad = [l for l in d.splitlines() if re.search(r"\bcmov|%xmm|%mm\d|\bfcomi|\bfucomi|sysenter|\bud2\b", l)]
if bad:
    sys.exit("build.sh: instructions a P54C lacks:\n" + "\n".join(bad[:10]))
dlls = sorted(set(re.findall(r"DLL Name: (\S+)", p)))
if dlls != ["KERNEL32.dll", "USER32.dll"]:
    sys.exit("build.sh: imports %s, want only KERNEL32.dll and USER32.dll" % dlls)
names = set(re.findall(rb"_gr[A-Za-z0-9]+@\d+", open(exe, "rb").read()))
g2x = {l.strip().encode() for l in open(g2) if l.strip() and not l.startswith("#")}
g3only = {b"_grVertexLayout@12", b"_grFinish@0", b"_grSstWinClose@4", b"_grGetString@4"}
unknown = sorted(n.decode() for n in names - g2x - g3only)
if unknown:
    sys.exit("build.sh: entry points 3dfx's glide2x.dll does not export: %s" % unknown)
print("v2iter: %d Glide names, imports %s, P54C audit clean" % (len(names), " ".join(dlls)))
PY
md5sum "$OUT/V2ITER.EXE"
