#!/usr/bin/env bash
# build.sh - g2shot, the frame-capture proxy for any Glide 2 DLL (README.md).
#
#   bash voodoo-cleanroom/voodoo2/tools/g2shot/build.sh      -> tools/g2shot/out/glide2x.dll
#
# Fails the build if the DLL:
#   - holds an instruction a P54C lacks (CMOV, MMX/SSE registers, FCOMI, SYSENTER) - .243 is one;
#   - does not export exactly the names in exports.txt;
#   - imports anything from G2STOCK.DLL that exports.txt does not name, or anything at all from a
#     DLL other than G2STOCK.DLL, KERNEL32.dll and USER32.dll.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$HERE/out"
X=i686-w64-mingw32-
mkdir -p "$OUT"
python3 "$HERE/gen.py" "$HERE/exports.txt" "$OUT"
${X}dlltool -m i386 -d "$OUT/g2stock.def" -l "$OUT/libg2stock.a"
${X}gcc -O2 -march=pentium -mtune=pentium -Wall -Wextra -Wno-unused-parameter -fno-builtin \
    -c "$HERE/g2shot.c" -o "$OUT/g2shot.o"
${X}as --32 "$OUT/stubs.s" -o "$OUT/stubs.o"
${X}gcc -shared -nostdlib -Wl,--no-insert-timestamp -Wl,--enable-auto-image-base -e _DllMain@12 \
    -o "$OUT/glide2x.dll" "$OUT/g2shot.o" "$OUT/stubs.o" "$OUT/proxy.def" \
    -L"$OUT" -lg2stock -lkernel32 -luser32
SOURCE_DATE_EPOCH=0 ${X}strip -s "$OUT/glide2x.dll"

python3 - "$OUT/glide2x.dll" "$HERE/exports.txt" <<'PY'
import re, subprocess, sys
dll, lst = sys.argv[1], sys.argv[2]
want = [l.strip() for l in open(lst) if l.strip() and not l.startswith("#")]
p = subprocess.run(["i686-w64-mingw32-objdump", "-p", dll], capture_output=True, text=True, check=True).stdout
d = subprocess.run(["i686-w64-mingw32-objdump", "-d", dll], capture_output=True, text=True, check=True).stdout
bad = [l for l in d.splitlines() if re.search(r"\bcmov|%xmm|%mm\d|\bfcomi|\bfucomi|sysenter|\bud2\b", l)]
if bad:
    sys.exit("build.sh: instructions a P54C lacks:\n" + "\n".join(bad[:10]))
sec = p.split("[Ordinal/Name Pointer] Table", 1)[1].split("\n\n", 1)[0]
got = sorted(re.findall(r"\]\s+\+base\[\s*\d+\]\s+[0-9a-f]+\s+(\S+)", sec))
if got != sorted(want):
    sys.exit("build.sh: exports differ from exports.txt: missing %s, extra %s"
             % (sorted(set(want) - set(got))[:5], sorted(set(got) - set(want))[:5]))
imports, dllname = {}, None
for line in p.splitlines():
    m = re.match(r"\s*DLL Name: (\S+)", line)
    if m:
        dllname = m.group(1); imports.setdefault(dllname, []); continue
    m = re.match(r"\s+[0-9a-f]+\s+(?:<none>\s+)?[0-9a-f]+\s+(\S+)\s*$", line)
    if dllname and m:
        imports[dllname].append(m.group(1))
extra_dlls = set(imports) - {"G2STOCK.DLL", "KERNEL32.dll", "USER32.dll"}
if extra_dlls:
    sys.exit("build.sh: unexpected import DLLs %s" % sorted(extra_dlls))
if set(imports.get("G2STOCK.DLL", [])) - set(want):
    sys.exit("build.sh: G2STOCK imports outside exports.txt: %s" % sorted(set(imports["G2STOCK.DLL"]) - set(want)))
if sorted(imports.get("G2STOCK.DLL", [])) != sorted(want):
    sys.exit("build.sh: G2STOCK.DLL imports %d names, exports.txt has %d" % (len(imports["G2STOCK.DLL"]), len(want)))
print("g2shot: %d exports, %d G2STOCK imports, kernel32 %d, user32 %d - P54C audit clean"
      % (len(got), len(imports["G2STOCK.DLL"]), len(imports.get("KERNEL32.dll", [])), len(imports.get("USER32.dll", []))))
PY
md5sum "$OUT/glide2x.dll"
