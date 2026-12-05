#!/usr/bin/env bash
# build-v2.sh - the Voodoo 2 lane: open-source Glide 2 + Glide 3 (3dfx's GPL
# "cvg" tree, via sezero/glide -> voidsstr/retro3dfx-glide branch `voodoo2`)
# built for the fleet's Voodoo 2 box, a PLAIN PENTIUM (.243: P54C, family 5,
# no MMX, no CMOV, no SSE, Windows 98 SE).
#
#   bash voodoo-cleanroom/voodoo2/build-v2.sh            # asm + C variants
#   GLIDE_V2_TREE=/path/to/clone bash ...                # another checkout
#
# Output: voodoo-cleanroom/voodoo2/out/
#   glide2x_v2.dll      Glide 2, 3dfx's x86 asm triangle setup (USE_X86=1)
#   glide2x_v2_c.dll    Glide 2, C triangle setup (the A/B control)
#   glide3x_v2.dll      Glide 3, asm triangle setup
#   BUILD.txt           commit, flags, md5s, the CPU-instruction audit
#
# Why a separate lane from build-stack.sh: that script targets Pentium III/4
# (-march=pentium3 -mfpmath=sse) and runs fxgasm on the 64-bit host. Both are
# fatal here - see README.md in this directory.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VCR="$(cd "$HERE/.." && pwd)"
# build/ is gitignored and lives in the MAIN checkout, not in a repo worktree
MAINVCR="$(cd "$(git -C "$VCR" rev-parse --git-common-dir)/.." && pwd)/voodoo-cleanroom"
BUILD="$VCR/build"; [ -d "$BUILD/retro3dfx-glide-v2" ] || BUILD="$MAINVCR/build"
TREE="${GLIDE_V2_TREE:-$BUILD/retro3dfx-glide-v2}"
OUT="$HERE/out"
CROSS=i686-w64-mingw32-
export PATH="$BUILD/nasm-install/bin:$PATH"
mkdir -p "$OUT"
[ -d "$TREE/glide2x/cvg" ] || { echo "no glide tree at $TREE (git worktree add ... voodoo2)"; exit 1; }
ln -sfn ../swlibs "$TREE/glide2x/swlibs"
ln -sfn ../swlibs "$TREE/glide3x/swlibs"

# -march=pentium: P54C. -D__USE_MINGW_ANSI_STDIO=0: sscanf/sprintf from
# msvcrt.dll - mingw's own __mingw_sformat is built for i686 and is full of
# CMOV. pow() comes from init/p5math.c (x87 only) for the same reason.
CPUFLAGS='-march=pentium -mtune=pentium -D__USE_MINGW_ANSI_STDIO=0'
LIBS='-luser32 -lkernel32 -ladvapi32 -lmsvcrt'
LDF='-shared -m32 -static-libgcc -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias'

# relink a freshly built glide so it exports grFoo@N AND _grFoo@N: 3dfx's
# MiniGL (3dfxgl.dll, MSVC) imports the underscore names.
relink(){ # <libdir> <dllbase> <objdirs...>
  local L="$1" B="$2"; shift 2
  python3 - "$L/$B.def" "$L/${B}_us.def" <<'PY'
import re,sys
src=open(sys.argv[1]).read().splitlines(); al=[]
for line in src:
    m=re.match(r'\s*(\w+@\d+)\s+@\d+\s*$', line)
    if m: al.append("    _%s = %s"%(m.group(1), m.group(1)))
open(sys.argv[2],"w").write("\n".join(src+al)+"\n")
PY
  local objs; objs=$(find -L "$@" -name '*.o' | sort -u | tr '\n' ' ')
  # shellcheck disable=SC2086
  ${CROSS}gcc $LDF -o "$L/$B.dll" "$L/${B}_us.def" $objs $LIBS "$L/../glide/src/glide.res" 2>"$OUT/relink.log" \
    || ${CROSS}gcc $LDF -o "$L/$B.dll" "$L/${B}_us.def" $objs $LIBS 2>>"$OUT/relink.log" \
    || { echo "relink FAILED"; tail -20 "$OUT/relink.log"; exit 1; }
}

# Every instruction a P54C does not have. A hit inside a function Glide can
# reach is a crash on .243. cpuid.c's check_feature probes MMX/3DNow!/SSE on
# purpose, under an exception guard, and is allowed.
audit(){ # <dll>
  local d="$1"
  ${CROSS}objdump -d "$d" | awk '
    /^[0-9a-f]+ <.*>:$/ {fn=$2}
    /\t(cmov[a-z]*|fcomip?|fucomip?|fcmov[a-z]*|emms|femms|pswapd|movq|movd|pminsw|xorps|xorpd|sysenter|rdpmc)[ \t]/ {c[fn]++}
    END {for (f in c) print c[f], f}' | sort -rn > "$d.audit"
  # allowed: the guarded CPU probes, and mingw pseudo-reloc helpers that only
  # run when the pseudo-reloc list is non-empty (checked below)
  grep -vE '<_check_feature>|<__GetPEImageBase>|<_mark_section_writable>' "$d.audit" > "$d.bad" || true
  local lo hi
  lo=$(${CROSS}objdump -t "$d" | awk '$NF=="__RUNTIME_PSEUDO_RELOC_LIST__"{print $(NF-1)}')
  hi=$(${CROSS}objdump -t "$d" | awk '$NF=="__RUNTIME_PSEUDO_RELOC_LIST_END__"{print $(NF-1)}')
  if [ "$lo" != "$hi" ]; then echo "pseudo-relocs present ($lo..$hi): mark_section_writable WILL run" >> "$d.bad"; fi
  if [ -s "$d.bad" ]; then echo "AUDIT FAILED for $d - instructions a P54C lacks:"; cat "$d.bad"; exit 1; fi
  rm -f "$d.bad"
}

g2(){ # <variant: asm|c> <out name>
  local extra=() ; [ "$1" = asm ] && extra=(USE_X86=1)
  local A=(CROSS=$CROSS FX_GLIDE_HW=cvg FXGASM_CROSS=1 "${extra[@]}" "CPU=$CPUFLAGS" "LDFLAGS=$LDF" "LDLIBS=$LIBS" 'DLLTOOL_FLAGS=--as-flags=--32 -m i386')
  make -C "$TREE/glide2x" -f Makefile.mingw "${A[@]}" clean >/dev/null 2>&1 || true
  make -C "$TREE/glide2x" -f Makefile.mingw "${A[@]}" > "$OUT/build-$2.log" 2>&1 || { tail -30 "$OUT/build-$2.log"; exit 1; }
  local C="$TREE/glide2x/cvg"
  relink "$C/lib" glide2x "$C/glide/src" "$C/init" "$TREE/swlibs/newpci/pcilib"
  cp "$C/lib/glide2x.dll" "$OUT/$2"
  audit "$OUT/$2"
  echo "built $2"
}

g3(){ # glide3x cvg, asm triangle setup
  local A=(CROSS=$CROSS FX_GLIDE_HW=cvg USE_X86=1 "OPTFLAGS=-O2 -ffast-math $CPUFLAGS" "LDFLAGS=$LDF" 'DLLTOOL_FLAGS=--as-flags=--32 -m i386')
  make -C "$TREE/glide3x" -f Makefile.mingw "${A[@]}" clean >/dev/null 2>&1 || true
  if make -C "$TREE/glide3x" -f Makefile.mingw "${A[@]}" > "$OUT/build-g3.log" 2>&1; then
    echo "glide3x cvg built (not yet relinked/audited for P5 - Glide 2 is what the MiniGL games use)"
  else
    echo "glide3x cvg build failed - see $OUT/build-g3.log (Glide 2 is unaffected)"
  fi
}

g2 c   glide2x_v2_c.dll
g2 asm glide2x_v2.dll
[ "${V2_GLIDE3:-0}" = 1 ] && g3

{
  echo "voodoo2 lane build $(date -u +%FT%TZ)"
  echo "tree: $TREE @ $(git -C "$TREE" rev-parse --short HEAD) ($(git -C "$TREE" rev-parse --abbrev-ref HEAD))$(git -C "$TREE" diff --quiet || echo ' +uncommitted')"
  echo "cpu flags: $CPUFLAGS"
  for f in "$OUT"/*.dll; do echo "$(md5sum "$f" | cut -c1-32)  $(stat -c %s "$f")  $(basename "$f")"; done
  echo "audit (allowed functions only):"; cat "$OUT"/*.audit
} > "$OUT/BUILD.txt"
cat "$OUT/BUILD.txt"
