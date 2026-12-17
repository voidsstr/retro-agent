#!/bin/bash
# NOT RUN - written 2026-12-16 by the Glide integrator (no hardware access); for the lead.
#
# The asm-vs-C A/B of the 094g INTEGRATION pair on .124 - the asm track's own A/B
# (../asmglide/run_ab.sh, its checks ../asmglide/ab_check.py, its cells files and its
# two stages), pointed at this directory's DLLs instead of the asm track's:
#
#   C   = system32\glide3x.dll = glide3x_h5_094g_c_<md5>.dll   (`retrogl` lanes)
#   asm = glide3x_h5_094g_x86_<md5>.dll, staged beside the game exe by v56k_bench
#         (`allours` lanes) and removed again
#
# Both arms carry TLS64-GUARD here (the asm track's pair did not: its C arm was 104fa84's
# 0fa2da0a). OSD and AA filters are off in both (no FX_GLIDE_OSD* / FX_GLIDE_AA_* set) -
# the preflight of the AA round tool refuses an FX_GLIDE_AA_* leftover; check for a stored
# FX_GLIDE_OSD* by hand (impl-glide094.md, step 0).
#
# PRECONDITION: the 094g C build is system32's glide3x.dll (impl-glide094.md, deploy) -
# ab_check.py preflight refuses otherwise (AB_C_MD5 below).
#
#   ICD=<icd> bash run_ab_094g.sh quake
#   ICD=<icd> SUPERVISED=1 bash run_ab_094g.sh doom3      # only after the quake stage passed
#
# Results go to ./ab_quake and ./ab_doom3 here (OUTROOT); every stop rule of run_ab.sh
# applies unchanged (the first failed step stops everything; SUSPECT stops too).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
G=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094
( cd "$G" && md5sum -c --quiet MD5SUMS ) || { echo "MD5SUMS do not match: not the DLLs the README describes"; exit 1; }
C=$(ls "$G"/glide3x_h5_094g_c_*.dll)
X=$(ls "$G"/glide3x_h5_094g_x86_*.dll)
[ "$(echo "$C" | wc -l)" = 1 ] && [ "$(echo "$X" | wc -l)" = 1 ] || { echo "expected one C and one x86 094g DLL in $G"; exit 1; }
export C_DLL=$PWD/$C ASM_DLL=$PWD/$X
export AB_C_MD5=$(md5sum "$C" | cut -d' ' -f1)
export OUTROOT=${OUTROOT:-$PWD/$G}
echo "094g A/B: C arm system32 = $(basename "$C") ($AB_C_MD5), asm arm = $(basename "$X")"
exec bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh "$@"
