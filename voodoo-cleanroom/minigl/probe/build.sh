#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# build.sh - mglprobe.exe, WP2's probe (README.md). Part of mglx (voodoo-cleanroom/minigl),
# MIT licence.
#
#   bash voodoo-cleanroom/minigl/probe/build.sh [outdir]
#
# outdir defaults to voodoo-cleanroom/minigl/out/probe (gitignored). It gets mglprobe.exe
# (stripped: the one to run), mglprobe.exe.full (with symbols) and build.txt (the audit's
# findings). The lane's toolchain: mingw i686-w64-mingw32-gcc 13, -march=pentium, no C runtime.
# The entry point is probe_start; OpenGL comes from the DLL the probe loads, and GDI32's
# pixel-format functions are loaded by name, so the static imports are KERNEL32 and USER32.
#
# The build FAILS (exit 1) when the exe:
#   - draws a compiler warning (-Werror);
#   - holds an instruction a P54C lacks (CMOV, FCOMI/FUCOMI, MMX or SSE registers, SYSENTER,
#     UD2): .243 is a Pentium 166 without MMX;
#   - imports from a DLL other than KERNEL32.dll and USER32.dll, or imports a wide-character
#     (...W) function;
#   - is not a GUI program for Windows 4.0 (Windows 98's loader refuses a newer subsystem
#     version, before a single instruction runs).
# Two builds of one tree are byte-identical (--no-insert-timestamp, strip under
# SOURCE_DATE_EPOCH=0, no paths in the stripped exe).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="${1:-$HERE/../out/probe}"
X="${CROSS:-i686-w64-mingw32-}"
command -v "${X}gcc" >/dev/null || { echo "build.sh: NO MINGW (${X}gcc not found) - nothing built" >&2; exit 2; }
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
rm -f "$OUT/mglprobe.exe" "$OUT/mglprobe.exe.full" "$OUT/mglprobe.o" "$OUT/build.txt"

CFLAGS=(-std=gnu11 -O2 -march=pentium -mtune=pentium -mfpmath=387 -mno-mmx -mno-sse -mno-sse2
        -mno-3dnow -ffreestanding -fno-builtin -fno-stack-protector
        -fno-asynchronous-unwind-tables -fno-ident -Wall -Wextra -Wno-unused-parameter -Werror
        "-ffile-prefix-map=$HERE/=")
"${X}gcc" "${CFLAGS[@]}" -c "$HERE/mglprobe.c" -o "$OUT/mglprobe.o"
# -lgcc: the compiler's helpers (64-bit division, ___chkstk_ms), not a C runtime
"${X}gcc" -nostdlib -e _probe_start -Wl,--subsystem,windows:4.0 -Wl,--major-os-version,4 \
    -Wl,--minor-os-version,0 -Wl,--no-insert-timestamp -o "$OUT/mglprobe.exe.full" \
    "$OUT/mglprobe.o" -lgcc -lkernel32 -luser32
SOURCE_DATE_EPOCH=0 "${X}strip" -s -o "$OUT/mglprobe.exe.new" "$OUT/mglprobe.exe.full"

python3 - "$OUT/mglprobe.exe.new" "${X}objdump" "$OUT/build.txt" <<'PY' || { rm -f "$OUT/mglprobe.exe.new"; exit 1; }
import re, subprocess, sys
exe, objdump, report = sys.argv[1], sys.argv[2], sys.argv[3]
p = subprocess.run([objdump, "-p", exe], capture_output=True, text=True, check=True).stdout
d = subprocess.run([objdump, "-d", exe], capture_output=True, text=True, check=True).stdout
fail = []
bad = [l for l in d.splitlines() if re.search(r"\bcmov|%xmm|%mm\d|\bfcomi|\bfucomi|sysenter|\bud2\b", l)]
if bad:
    fail.append("instructions a P54C lacks:\n  " + "\n  ".join(bad[:10]))
imports, dll = {}, None
for line in p.splitlines():
    m = re.match(r"\s*DLL Name: (\S+)", line)
    if m:
        dll = m.group(1)
        imports.setdefault(dll, [])
        continue
    m = re.match(r"\s+[0-9a-f]+\s+(?:<none>\s+)?[0-9a-f]+\s+(\S+)\s*$", line)
    if dll and m:
        imports[dll].append(m.group(1))
extra = sorted(set(imports) - {"KERNEL32.dll", "USER32.dll"})
if extra:
    fail.append("imports from %s (only KERNEL32.dll and USER32.dll are allowed)" % extra)
wide = sorted(n for v in imports.values() for n in v if n.endswith("W"))
if wide:
    fail.append("wide-character imports %s" % wide)
sub = re.search(r"^Subsystem\s+0*(\d+)", p, re.M)
maj = re.search(r"^MajorSubsystemVersion\s+(\d+)", p, re.M)
if not sub or sub.group(1) != "2":
    fail.append("not a Windows GUI program (Subsystem %s)" % (sub.group(1) if sub else "?"))
if not maj or int(maj.group(1)) != 4:
    fail.append("MajorSubsystemVersion %s, Windows 98 needs 4" % (maj.group(1) if maj else "?"))
with open(report, "w") as f:
    for k in sorted(imports):
        f.write("import %s %s\n" % (k, ",".join(sorted(imports[k]))))
    f.write("subsystem %s major %s\n" % (sub.group(1) if sub else "?", maj.group(1) if maj else "?"))
    f.write("fail %d\n" % len(fail))
if fail:
    sys.exit("build.sh: " + "\nbuild.sh: ".join(fail))
print("mglprobe: KERNEL32 %d, USER32 %d imports; GUI subsystem 4.x; P54C audit clean"
      % (len(imports.get("KERNEL32.dll", [])), len(imports.get("USER32.dll", []))))
PY
mv -f "$OUT/mglprobe.exe.new" "$OUT/mglprobe.exe"
md5sum "$OUT/mglprobe.exe"
