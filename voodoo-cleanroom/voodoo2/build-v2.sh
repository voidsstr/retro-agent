#!/usr/bin/env bash
# build-v2.sh - the Voodoo 2 lane: open-source Glide 2 + Glide 3 (3dfx's GPL
# "cvg" tree, via sezero/glide -> voidsstr/retro3dfx-glide branch `voodoo2`)
# built for the fleet's Voodoo 2 box, a PLAIN PENTIUM (.243: P54C, family 5,
# no MMX, no CMOV, no SSE, Windows 98 SE).
#
#   bash voodoo-cleanroom/voodoo2/build-v2.sh            # asm + C variants
#   GLIDE_V2_TREE=/path/to/clone bash ...                # another checkout
#   V2_FANSTAT=1 V2_OUT=<dir> bash ...                    # measurement build (make reads it
#                                                        # from the environment; gdraw.c)
#   V2_UNPACKPROCS=0 V2_OUT=<dir> bash ...                # no unpacked colour setup procs
#                                                        # (fork e2706dd+; = fork 3184842)
#
# Output: voodoo-cleanroom/voodoo2/out/
#   glide2x_v2.dll      Glide 2, 3dfx's x86 asm triangle setup (USE_X86=1)
#   glide2x_v2_c.dll    Glide 2, C triangle setup (the A/B control)
#   glide2x_v2_tc.dll   Glide 2, asm + vertex continuation: a triangle sharing two
#                       vertices (by value) with the last is sent as one vertex
#   glide2x_v2_tcs.dll  ... and also when the game swapped those two (A/B only)
#   glide2x_v2_tcn.dll  tc, but never across a y tie: frame-identical to plain asm
#                       in 86Box, whose setup rounds by slot order on a tie
#   glide3x_v2.dll      Glide 3, asm triangle setup
#   *.full              the same DLLs unstripped (the audit reads their symbols)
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
OUT="${V2_OUT:-$HERE/out}"        # V2_OUT: an experiment's DLLs go elsewhere
CROSS=i686-w64-mingw32-
export PATH="$BUILD/nasm-install/bin:$MAINVCR/build/nasm-install/bin:$PATH"   # nasm: built once, in the main checkout
mkdir -p "$OUT"
[ -d "$TREE/glide2x/cvg" ] || { echo "no glide tree at $TREE (git worktree add ... voodoo2)"; exit 1; }
ln -sfn ../swlibs "$TREE/glide2x/swlibs"
ln -sfn ../swlibs "$TREE/glide3x/swlibs"

# -march=pentium: P54C. -D__USE_MINGW_ANSI_STDIO=0: sscanf/sprintf from
# msvcrt.dll - mingw's own __mingw_sformat is built for i686 and is full of
# CMOV. pow() comes from init/p5math.c (x87 only) for the same reason.
CPUFLAGS='-march=pentium -mtune=pentium -D__USE_MINGW_ANSI_STDIO=0'
LIBS='-luser32 -lkernel32 -ladvapi32 -lmsvcrt'
# --no-insert-timestamp: the same source gives the same md5 (results quote md5s)
LDF='-shared -m32 -static-libgcc -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias -Wl,--no-insert-timestamp'

# relink a freshly built glide so it exports grFoo@N AND _grFoo@N: 3dfx's
# MiniGL (3dfxgl.dll, MSVC) imports the underscore names.
relink(){ # <libdir> <dllbase> <glide.res> <objdirs...>
  local L="$1" B="$2" RES="$3"; shift 3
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
  ${CROSS}gcc $LDF -o "$L/$B.dll" "$L/${B}_us.def" $objs $LIBS "$RES" 2>"$OUT/relink.log" \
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

# No 3dfx art may reach a box (the user's directive: our own splash). The
# signatures are 32-byte windows of 3dfx's splash textures and logo mesh
# (splshdat.c) and of the "shameless plug" banner (banner.inc), deleted from
# the fork's cvg trees on branch voodoo2-g3; our 2026-12-05 glide2x_v2.dll,
# built before that, contains all four - the control that shows the check bites.
artcheck(){ # <dll>
  python3 - "$1" "$HERE/art-signatures.txt" <<'PY' || { echo "ART CHECK FAILED for $1"; exit 1; }
import sys
dll = open(sys.argv[1], 'rb').read()
bad = [l.split()[0] for l in open(sys.argv[2])
       if l.strip() and not l.startswith('#') and bytes.fromhex(l.split()[1]) in dll]
if bad:
    print("3dfx art in", sys.argv[1], ":", ", ".join(bad)); sys.exit(1)
PY
}

# audit + art check the unstripped DLL (the audit names functions), then ship
# it stripped: debug sections are most of the size, and the exports are untouched
ship(){ # <built dll> <out name>
  cp "$1" "$OUT/$2.full"
  audit "$OUT/$2.full"; mv "$OUT/$2.full.audit" "$OUT/$2.audit"
  artcheck "$OUT/$2.full"
  # strip stamps the current time unless told otherwise: keep the md5 stable
  SOURCE_DATE_EPOCH=0 ${CROSS}strip --strip-all -o "$OUT/$2" "$OUT/$2.full"
}

g2(){ # <variant: asm|asmtc|asmtcs|asmtcn|c> <out name>
  local extra=() ; [ "$1" = asm ] && extra=(USE_X86=1)
  [ "$1" = asmtc ] && extra=(USE_X86=1 V2_TRICONT=1)   # + vertex continuation (xdraw2.inc)
  [ "$1" = asmtcs ] && extra=(USE_X86=1 V2_TRICONT=2)  # + the a/b-swapped patterns
  [ "$1" = asmtcn ] && extra=(USE_X86=1 V2_TRICONT=3)  # ... but never across a y tie
  local A=(CROSS=$CROSS FX_GLIDE_HW=cvg FXGASM_CROSS=1 "${extra[@]}" "CPU=$CPUFLAGS" "LDFLAGS=$LDF" "LDLIBS=$LIBS" 'DLLTOOL_FLAGS=--as-flags=--32 -m i386')
  make -C "$TREE/glide2x" -f Makefile.mingw "${A[@]}" clean >/dev/null 2>&1 || true
  make -C "$TREE/glide2x" -f Makefile.mingw "${A[@]}" > "$OUT/build-$2.log" 2>&1 || { tail -30 "$OUT/build-$2.log"; exit 1; }
  local C="$TREE/glide2x/cvg"
  relink "$C/lib" glide2x "$C/glide/src/glide.res" "$C/glide/src" "$C/init" "$TREE/swlibs/newpci/pcilib"
  ship "$C/lib/glide2x.dll" "$2"
  echo "built $2"
}

g3(){ # glide3x cvg, asm triangle setup (the same P5 fixes, FXGASM_CROSS offsets)
  local A=(CROSS=$CROSS FX_GLIDE_HW=cvg USE_X86=1 FXGASM_CROSS=1 "OPTFLAGS=${G3_OPT:--O2 -ffast-math} $CPUFLAGS" "LDFLAGS=$LDF" "LDLIBS=$LIBS" 'DLLTOOL_FLAGS=--as-flags=--32 -m i386')
  make -C "$TREE/glide3x" -f Makefile.mingw "${A[@]}" clean >/dev/null 2>&1 || true
  make -C "$TREE/glide3x" -f Makefile.mingw "${A[@]}" > "$OUT/build-glide3x_v2.dll.log" 2>&1 || { tail -30 "$OUT/build-glide3x_v2.dll.log"; exit 1; }
  local C="$TREE/glide3x/cvg"
  relink "$C/lib" glide3x "$C/glide3/src/glide.res" "$C/glide3/src" "$C/init" "$TREE/swlibs/newpci/pcilib"
  ship "$C/lib/glide3x.dll" glide3x_v2.dll
  echo "built glide3x_v2.dll"
}

rm -f "$OUT"/*.dll "$OUT"/*.full "$OUT"/*.audit
g2 c   glide2x_v2_c.dll
g2 asmtc glide2x_v2_tc.dll
g2 asmtcs glide2x_v2_tcs.dll
g2 asmtcn glide2x_v2_tcn.dll
g2 asm glide2x_v2.dll
g3

{
  echo "voodoo2 lane build $(date -u +%FT%TZ)"
  # uncommitted = a tracked file changed OR a file git does not know (the fork's .gitignore covers
  # what the build itself writes, so anything left is source that is in no commit)
  echo "tree: $TREE @ $(git -C "$TREE" rev-parse --short HEAD) ($(git -C "$TREE" rev-parse --abbrev-ref HEAD))$([ -z "$(git -C "$TREE" status --porcelain --untracked-files=normal)" ] || echo ' +uncommitted')"
  echo "cpu flags: $CPUFLAGS"
  [ -n "${V2_FANSTAT:-}" ] && echo "V2_FANSTAT=$V2_FANSTAT: a MEASUREMENT build (glide2x_v2.dll counts vertex continuations) - never ship it"
  # make reads V2_UNPACKPROCS from the environment (fork e2706dd+): 0 = the one generic setup proc
  [ -n "${V2_UNPACKPROCS:-}" ] && echo "V2_UNPACKPROCS=$V2_UNPACKPROCS (0: no unpacked colour setup procs, as fork 3184842)"
  for f in "$OUT"/*.dll; do echo "$(md5sum "$f" | cut -c1-32)  $(stat -c %s "$f")  $(basename "$f")"; done
  echo "3dfx art signatures found: none (art-signatures.txt)"
  echo "audit (allowed functions only):"; for a in "$OUT"/*.audit; do echo "  $(basename "$a"):"; sed 's/^/    /' "$a"; done
} > "$OUT/BUILD.txt"
cat "$OUT/BUILD.txt"
