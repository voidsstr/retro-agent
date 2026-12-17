#!/usr/bin/env bash
# build-stack.sh - build the voodoo-cleanroom user-mode stack from OUR forks.
#
# Produces, from source we own and can optimize:
#   out/glide3x_h5.dll<- retro3dfx-glide  (our fork of sezero/glide)   [Voodoo4/5 h5]
#   out/glide3x_h3.dll<- retro3dfx-glide  (Voodoo3)
#   out/glide3x.dll   <- COPY of the h3 build (deploy artifact for .124/Voodoo3)
#
# NAMING TRAP (root-caused 2026-07-25, see retro-3dfx/FINDINGS.md): this script
# used to give the H5 build the deploy name out/glide3x.dll. The h5 tree lacks
# the four h3 bring-up fixes (TlsGetValue accessor, GETLINEARADDR prime, zero-
# base guard, lost-context fallback), so that DLL FAULTS at grGlideInit on the
# Voodoo3 — and it silently drop-in replaced the good build (identical exports).
# The deploy name now always carries the h3 (Voodoo3) build. Do NOT ship the h5
# artifact to .124; port the h3 fixes to the h5 tree before using it anywhere.
#   out/glide2x.dll   <- retro3dfx-glide  (Glide2, Win98 games)
#   out/opengl32.dll  <- retro3dfx-gl     (our MesaFX fork -> Q3 OpenGL ICD)
#   out/sdk/          <- Glide3 SDK (headers + import libs) both DLLs share
#
# The kernel/display layer (vcr-disp) needs the DDK and builds separately
# (disp/, via the fleet DDK). This script builds everything DDK-independent.
#
# Forks (created under github.com/voidsstr):
#   voidsstr/retro3dfx-glide <- sezero/glide
#   voidsstr/retro3dfx-gl    <- sezero/MesaFX-6.2
#
# Usage: ./build-stack.sh [workdir]   (default: ./build)   [--debug] [--h5-only]
#
#   --h5-only  build ONLY the two h5 (Voodoo 4/5) glide3x variants -
#              out/glide3x_h5.dll (C triangle setup) and out/glide3x_h5_x86.dll
#              (asm + 3DNow!/MMX/SSE) - with their import libs and the SDK
#              headers, then stop: no h3/cvg/glide2x lane, no MesaFX, and no
#              retro3dfx-gl clone. Same H5ARGS as a full run, so the two DLLs are
#              the ones a full run would emit (for the asm-vs-C A/B on the
#              V5 6000; written 2026-12-07, landed 2026-12-16 with the 104fa84
#              asm build in vcr-kmd/evidence/perf_1216/asmglide/).

set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CROSS=i686-w64-mingw32-
JOBS="$(nproc 2>/dev/null || echo 4)"
NASM_VER=2.16.03
CPU=pentium3            # -mtune target; override for the actual retro CPU
GLIDE_FORK=https://github.com/voidsstr/retro3dfx-glide.git
GL_FORK=https://github.com/voidsstr/retro3dfx-gl.git

DEBUGBUILD=""; H5ONLY=""; ARGS=()
for a in "$@"; do case "$a" in --debug) DEBUGBUILD="DEBUG=1";; --h5-only) H5ONLY=1;; *) ARGS+=("$a");; esac; done
WORK="${ARGS[0]:-$HERE/build}"; OUT="$HERE/out"
command -v ${CROSS}gcc >/dev/null || { echo "FATAL: ${CROSS}gcc missing"; exit 1; }
mkdir -p "$WORK" "$OUT" "$OUT/sdk/include" "$OUT/sdk/lib"
cd "$WORK"

# --- nasm (glide2x cpuid.asm; the h5 asm variant's xdraw*/xtexdl*.asm) ------
if ! command -v nasm >/dev/null && [ ! -x "$WORK/nasm-install/bin/nasm" ]; then
    echo "== building local nasm =="
    curl -sL --max-time 120 -o nasm.tar.xz \
        "https://www.nasm.us/pub/nasm/releasebuilds/$NASM_VER/nasm-$NASM_VER.tar.xz"
    tar xf nasm.tar.xz
    (cd "nasm-$NASM_VER" && ./configure --prefix="$WORK/nasm-install" >/dev/null \
        && make -j"$JOBS" >/dev/null && make install >/dev/null)
fi
[ -x "$WORK/nasm-install/bin/nasm" ] && export PATH="$WORK/nasm-install/bin:$PATH"

# --- clone/update our forks --------------------------------------------------
[ -d retro3dfx-glide ] || git clone -q "$GLIDE_FORK"
[ -d retro3dfx-gl ]    || [ -n "$H5ONLY" ] || git clone -q "$GL_FORK"

# ============================================================================
#  1) retro3dfx-glide  ->  glide3x.dll / glide2x.dll  (our Glide fork)
# ============================================================================
GTREE="$WORK/retro3dfx-glide"
ln -sfn ../swlibs "$GTREE/glide3x/swlibs"
ln -sfn ../swlibs "$GTREE/glide2x/swlibs"

# P6FENCE host-tool portability patch (64-bit build host) - idempotent
python3 - "$GTREE" <<'EOF'
import sys,glob,pathlib
for f in glob.glob(sys.argv[1]+"/glide2x/*/glide/src/fxglide.h"):
    p=pathlib.Path(f); s=p.read_text(encoding="latin-1")
    if "host-side offset-generator" in s: continue
    old='#elif defined(__GNUC__) && defined(__i386__)\n#define P6FENCE asm("xchg %%eax, %0" : : "m" (_GlideRoot.p6Fencer) : "eax");\n#else'
    if old in s:
        p.write_text(s.replace(old, old.replace('#else','#elif defined(__GNUC__)\n/* host-side offset-generator build */\n#define P6FENCE\n#else')), encoding="latin-1")
EOF

HOSTFIX='HOST_CFLAGS=$(filter-out -m32 -mcpu=% -mtune=% -DFX_DLL_ENABLE -DHWC_EXT_INIT=% -march=%,$(CFLAGS))'
# [retro3dfx] Glide render/FIFO/LFB path optimization: the stock Makefile.mingw
# default is `-O2 -ffast-math -mtune=pentium` (original P5, x87 FPU, no SSE). Our
# fleet Voodoo3 box (.124) is a Pentium III, and the MesaFX ICD already builds
# with P3+SSE. Match the glide to it so triangle setup / FIFO packing / LFB math
# use SSE + P3 scheduling instead of x87. (A/B-measured on .124; 2026-07-23.)
# ---------------------------------------------------------------------------
# SSE WARNING. These flags REQUIRE a CPU with SSE. Our shipped opengl32 carries
# ~54,000 SSE instructions (2,783 of them cvtsi2ss); glide3x_cvg ~2,800. On an
# SSE-less part (e.g. .143's Athlon K75, 3DNow!+MMX but no SSE) they fault with
# c000001d ILLEGAL INSTRUCTION and it reads as a broken driver rather than a
# wrong-CPU build. NVIDIA's ForceWare faults identically on that box.
#
# To target an SSE-less CPU, -mfpmath=387 IS NOT ENOUGH -- measured with this
# toolchain on float-heavy code:
#     -march=pentium3 -mfpmath=sse   11 SSE instrs
#     -march=pentium3 -mfpmath=387    4 SSE instrs   <-- still faults
#     -march=athlon   -mfpmath=387    0
# -march=pentium3 by itself declares SSE available and gcc keeps emitting it
# (auto-vectorisation is on at -O2 in gcc 12+). Lower -march TOO; prefer
# -march=athlon over i686 on a K7 so 3DNow!/MMX survive.
#
# VERIFY, do not trust the flags:
#   i686-w64-mingw32-objdump -d <dll> | grep -cE \
#     '\b(cvtsi2ss|cvtss2si|movss|mulss|addss|subss|divss|comiss|movaps|movups|shufps)\b'
# must be 0 before shipping to an SSE-less box.
# Fleetbook: our-icd-and-glide-need-sse-mfpmath-387-alone-does-not-make-a
# ---------------------------------------------------------------------------
GLIDEOPT='OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse'
# The Voodoo2 box (.171) is a Pentium 4 2.8GHz, not the P3 the other lanes
# target. Keep -march=pentium3 (SSE only, no SSE2 dependency) but tune the
# schedule for the P4 that actually runs it.
GLIDEOPT_CVG='OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse'
# glide2x's makefiles have NO OPTFLAGS variable - they take a FULL FLAG STRING in
# CPU (glide2x/*/glide/src/Makefile.mingw: `CPU ?= -mtune=pentium`, consumed by
# `CFLAGS += -DNDEBUG -O2 -ffast-math $(CPU)`). Passing OPTFLAGS= there is a
# silent no-op. NB: unrelated to the bare `CPU=pentium3` above (a MesaFX arg).
GLIDEOPT_CVG2='CPU=-march=pentium3 -mtune=pentium4 -mfpmath=sse'
# ABI fix: export both grFoo and grFoo@N; import lib w/o -U
LDFIX='LDFLAGS=-shared -m32 -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias'
DTFIX='DLLTOOL_FLAGS=--as-flags=--32 -m i386'

emit(){ cp "$1/glide3x.dll" "$OUT/$2"; cp "$1/libglide3x.dll.a" "$OUT/sdk/lib/$3"; }

# -static-libgcc is REQUIRED: without it any libgcc helper (a 64-bit divide is
# enough) adds an import on libgcc_s_dw2-1.dll, which is NOT present on the retro
# boxes. The DLL then fails LoadLibrary with no diagnostic beyond the app saying
# it could not load the driver. Bit the ICD on 2026-08-29; the cvg glide had it
# too and would have failed the same way on first use.
# dual_abi_relink <glide-build-dir> — relink a freshly-built glide DLL so it
# exports BOTH `grFoo@N` (mingw) AND `_grFoo@N` (MSVC-style, underscore). Our
# MesaFX ICD (and the retail-linked build) IMPORT the underscore-decorated glide
# names (same as retail 3dfx glide exports); a pure-mingw glide exports only the
# non-underscore names, so the ICD fails LoadLibrary. Exporting both makes our
# glide a drop-in for either ICD. (Root cause proven 2026-07-21 by objdump: ICD
# imports _grBufferSwap@4, mingw glide exported grBufferSwap@4.)
dual_abi_relink(){
  local D="$1" EXTRA="${2:-}" def us objs
  def="$D/lib/glide3x.def"; us="$D/lib/glide3x_us.def"
  [ -f "$def" ] || { echo "  dual_abi: no def in $D, skipping"; return 0; }
  # augment the auto-generated def with `_NAME = NAME` underscore aliases
  python3 - "$def" "$us" <<'PY'
import re,sys
src=open(sys.argv[1]).read().splitlines(); out=list(src); al=[]
for line in src:
    m=re.match(r'\s*(\w+@\d+)\s+@\d+\s*$', line)
    if m: al.append("    _%s = %s"%(m.group(1), m.group(1)))
open(sys.argv[2],"w").write("\n".join(out+al)+"\n")
PY
  objs=$(find -L "$D" ${EXTRA:+"$EXTRA"} -name "*.o" | sort -u | tr '\n' ' ')
  ${CROSS}gcc -shared -m32 -static-libgcc -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias \
    -o "$D/lib/glide3x.dll" "$us" $objs \
    -luser32 -lkernel32 -lddraw -lgdi32 -ldxguid -ladvapi32 2>/tmp/dual_abi_relink.log \
    && echo "  dual_abi: $D/lib/glide3x.dll now exports grFoo@N + _grFoo@N" \
    || { echo "  dual_abi: relink FAILED for $D"; tail -20 /tmp/dual_abi_relink.log; exit 1; }
}

# h5 is built TWICE, from clean each time (the Makefile tracks no headers and
# the two variants share one object directory, so an incremental build would
# silently mix them):
#   glide3x_h5.dll      C triangle setup (GLIDE_USE_C_TRISETUP)
#   glide3x_h5_x86.dll  3dfx's asm triangle setup + 3DNow!/MMX/SSE, chosen at
#                       run time by CPUID (FX_GLIDE_NO_CPU_EXTENSIONS=1 forces
#                       the plain x86 asm). SSE2 is left out: no fleet Voodoo
#                       box has it.
# FXGASM_CROSS=1 is REQUIRED for the asm variant on this 64-bit host: without
# it fxgasm.exe runs as a 64-bit program and every GC offset the asm reads is
# wrong (fork c41b50d). The C variant takes it too - its fxinline.h is then the
# target's, not the host's.
H5ARGS=(CROSS="$CROSS" FX_GLIDE_HW=h5 FXGASM_CROSS=1 $DEBUGBUILD "$HOSTFIX" "$LDFIX" "$DTFIX" "$GLIDEOPT")
echo "== retro3dfx-glide: glide3x h5 (Voodoo4/5), C triangle setup =="
make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" clean >/dev/null 2>&1 || true
make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" >/dev/null
dual_abi_relink "$GTREE/glide3x/h5"
emit "$GTREE/glide3x/h5/lib" glide3x_h5.dll libglide3x.dll.a
echo "== retro3dfx-glide: glide3x h5 (Voodoo4/5), asm triangle setup (x86/3DNow!/MMX/SSE) =="
make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" clean >/dev/null 2>&1 || true
make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1 >/dev/null
dual_abi_relink "$GTREE/glide3x/h5"
emit "$GTREE/glide3x/h5/lib" glide3x_h5_x86.dll libglide3x_h5_x86.dll.a
make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" clean >/dev/null 2>&1 || true
cp "$GTREE"/glide3x/h5/glide3/src/{glide,g3ext,glidesys,glideutl}.h "$OUT/sdk/include/" 2>/dev/null || true
cp "$GTREE"/glide3x/h5/incsrc/sst1vid.h "$OUT/sdk/include/" 2>/dev/null || true
cp "$GTREE"/swlibs/fxmisc/3dfx.h "$OUT/sdk/include/" 2>/dev/null || true
if [ -n "$H5ONLY" ]; then
  echo; echo "== --h5-only: the two h5 variants (no h3/cvg/glide2x lane, no MesaFX) =="
  ls -la "$OUT/glide3x_h5.dll" "$OUT/glide3x_h5_x86.dll"
  exit 0
fi

echo "== retro3dfx-glide: glide3x h3 (Voodoo3) =="
make -C "$GTREE/glide3x" -f Makefile.mingw CROSS="$CROSS" FX_GLIDE_HW=h3 $DEBUGBUILD "$HOSTFIX" "$LDFIX" "$DTFIX" "$GLIDEOPT" >/dev/null
dual_abi_relink "$GTREE/glide3x/h3"
cp "$GTREE/glide3x/h3/lib/glide3x.dll" "$OUT/glide3x_h3.dll"
# deploy name = the Voodoo3-safe h3 build (see NAMING TRAP note in the header)
cp "$OUT/glide3x_h3.dll" "$OUT/glide3x.dll"

echo "== retro3dfx-glide: glide3x cvg (Voodoo2) =="
# CVG is 3dfx's codename for the Voodoo 2 (SST-1 family, 2 TMUs). Target box is
# .171. Unlike h3/h5 there is NO display driver: a Voodoo2 is a 3D-only
# passthrough card, so this glide reaches the hardware through the stock 3dfx
# kernel drivers already installed there -- fxgpio.sys (\\.\GpdDev) and
# fxptl.sys (\\.\MAPMEM) -- via swlibs/newpci/pcilib/fxnt.c.
make -C "$GTREE/glide3x" -f Makefile.mingw CROSS="$CROSS" FX_GLIDE_HW=cvg $DEBUGBUILD "$HOSTFIX" "$LDFIX" "$DTFIX" "$GLIDEOPT_CVG" >/dev/null
dual_abi_relink "$GTREE/glide3x/cvg" "$GTREE/swlibs/newpci/pcilib"
cp "$GTREE/glide3x/cvg/lib/glide3x.dll" "$OUT/glide3x_cvg.dll"
cp "$GTREE/glide3x/cvg/lib/libglide3x.dll.a" "$OUT/sdk/lib/libglide3x_cvg.dll.a" 2>/dev/null || true

echo "== retro3dfx-glide: glide2x (Napalm) =="
make -C "$GTREE/glide2x" -f Makefile.mingw CROSS="$CROSS" FX_GLIDE_HW=h3 H4=1 "$HOSTFIX" "$LDFIX" "$DTFIX" "$GLIDEOPT" >/dev/null
# dual-ABI relink for glide2x too: Glide2-era games (Unreal GlideDrv, Carma2)
# are MSVC-linked and import _grFoo@N; without the underscore aliases
# LoadLibrary binds nothing and the 3dfx renderer fails (found 2026-08-04 via
# Unreal Gold on .124 — the GOG nGlide glide2x it shipped instead wedged the box).
dual_abi_relink2(){
  local D="$1" EXTRA="${2:-}" def us objs
  def="$D/lib/glide2x.def"; us="$D/lib/glide2x_us.def"
  [ -f "$def" ] || { echo "  dual_abi2: no def in $D, skipping"; return 0; }
  python3 - "$def" "$us" <<'PY'
import re,sys
src=open(sys.argv[1]).read().splitlines(); out=list(src); al=[]
for line in src:
    m=re.match(r'\s*(\w+@\d+)\s+@\d+\s*$', line)
    if m: al.append("    _%s = %s"%(m.group(1), m.group(1)))
open(sys.argv[2],"w").write("\n".join(out+al)+"\n")
PY
  objs=$(find -L "$D" ${EXTRA:+"$EXTRA"} -name "*.o" | sort -u | tr '\n' ' ')
  ${CROSS}gcc -shared -m32 -static-libgcc -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias \
    -o "$D/lib/glide2x.dll" "$us" $objs \
    -luser32 -lkernel32 -lddraw -lgdi32 -ldxguid -ladvapi32 2>/tmp/dual_abi_relink2.log \
    && echo "  dual_abi2: $D/lib/glide2x.dll now exports grFoo@N + _grFoo@N" \
    || { echo "  dual_abi2: relink FAILED for $D"; tail -20 /tmp/dual_abi_relink2.log; exit 1; }
}
dual_abi_relink2 "$GTREE/glide2x/h3"
cp "$GTREE/glide2x/h3/lib/glide2x.dll" "$OUT/glide2x.dll"

echo "== retro3dfx-glide: glide2x cvg (Voodoo2) =="
make -C "$GTREE/glide2x" -f Makefile.mingw CROSS="$CROSS" FX_GLIDE_HW=cvg "$HOSTFIX" "$LDFIX" "$DTFIX" "$GLIDEOPT_CVG2" >/dev/null
dual_abi_relink2 "$GTREE/glide2x/cvg" "$GTREE/swlibs/newpci/pcilib"
cp "$GTREE/glide2x/cvg/lib/glide2x.dll" "$OUT/glide2x_cvg.dll"

# ============================================================================
#  2) retro3dfx-gl (MesaFX)  ->  opengl32.dll  (OpenGL ICD over our Glide)
# ============================================================================
GLTREE="$WORK/retro3dfx-gl"

# Our MesaFX source patches, applied idempotently (the fork is a plain clone, so
# keep local changes here rather than requiring push access to the fork).
for pf in "$HERE"/patches/mesafx-*.patch; do
  [ -e "$pf" ] || continue
  if git -C "$GLTREE" apply --check "$pf" 2>/dev/null; then
      git -C "$GLTREE" apply "$pf" && echo "   applied $(basename "$pf")"
  else
      echo "   $(basename "$pf") already applied (or does not fit) - skipping"
  fi
done
# lay out the Glide3 SDK where MesaFX's Makefile.mgw expects it: $TOP/glide3
mkdir -p "$GLTREE/glide3/include" "$GLTREE/glide3/lib"
cp "$OUT/sdk/include/"*.h "$GLTREE/glide3/include/"
# MesaFX links -lglide3x -> provide libglide3x.a (h5 import lib)
cp "$OUT/sdk/lib/libglide3x.dll.a" "$GLTREE/glide3/lib/libglide3x.a"

echo "== retro3dfx-gl: MesaFX ICD (FX=1) over our Glide =="
# Modernize for gcc 13 (era code assumes ~gcc 3): drop -Werror, allow common
# symbols. Our fork's build fix; idempotent.
sed -i 's/CFLAGS = -Wall -Werror/CFLAGS = -Wall -Wno-array-bounds -Wno-stringop-overflow -fcommon/' "$GLTREE/Makefile.mgw"
# Makefile.mgw hardcodes native tool names (CC=gcc, RC=windres, ...); point every
# one at the cross toolchain so it builds Win32 on this Linux host.
make -C "$GLTREE" -f Makefile.mgw FX=1 X86=1 CPU="$CPU" GLIDE="$GLTREE/glide3" \
     CC="${CROSS}gcc" AR="${CROSS}ar rcu" RANLIB="${CROSS}ranlib" \
     DLLTOOL="${CROSS}dlltool" AS="${CROSS}gcc -c -x assembler-with-cpp" \
     RC="${CROSS}windres" >/tmp/mesa_build.log 2>&1 \
  && { cp "$GLTREE"/lib/*mesa32.dll "$OUT/opengl32.dll" 2>/dev/null \
         || find "$GLTREE" -iname "opengl32.dll" -exec cp {} "$OUT/opengl32.dll" \; ; \
       echo "   opengl32.dll (MesaFX over our Glide) built"; } \
  || { echo "   MesaFX build needs iteration - see /tmp/mesa_build.log (tail):"; tail -12 /tmp/mesa_build.log; }

echo; echo "== voodoo-cleanroom user-mode stack artifacts =="
ls -la "$OUT"/*.dll 2>/dev/null
