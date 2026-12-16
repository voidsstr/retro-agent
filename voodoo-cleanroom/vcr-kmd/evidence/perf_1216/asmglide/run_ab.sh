#!/bin/bash
# NOT RUN - written 2026-12-16 by the asmglide build (no hardware access); for the lead.
#
# The asm-vs-C h5 Glide A/B on .124, in TWO stages; each is one clean safe-reboot round
# (v56k_aa_round.py --cfg 5: 4 chips, no AA, 32-bit, vsync off = the bench's BENCH_ENV):
#
#   ICD=<icd> bash run_ab.sh quake
#       Quake III 1.32c demo four + Quake II timedemo: A-B-A-B at 640x480, one pair at
#       1024x768, a plain-x86 arm (FX_GLIDE_NO_CPU_EXTENSIONS=1: no CPU extension anywhere),
#       two RETROGL_PROF Quake III cells; then matched frames of both arms (v56k_shots, same
#       boot). Writes ab_quake/STAGE_OK only when every check passed.
#   ICD=<icd> SUPERVISED=1 bash run_ab.sh doom3
#       DOOM 3 1.3 (DOOM3_V5.exe) A-B-A-B at 640x480. Only after the quake stage passed, and
#       with someone able to power-cycle .124: no asm Glide has ever run DOOM 3.
#
# Arms:
#   C   = the `retrogl` lanes: system32\glide3x.dll, the deployed C build of fork 104fa84
#         (md5 0fa2da0a)
#   asm = the `allours` lanes: THIS directory's glide3x_h5_x86.dll (fork branch
#         retro3dfx-asm-104fa84, 7af6bd5 = 104fa84 + TLS64-GUARD + PARTIALROW-4BIT (+ r2) +
#         CPU-PATH; md5 in MD5SUMS), staged beside the game exe by v56k_bench (md5 read back)
#         and removed again; system32 is never touched
# Both arms run the same ICD (V56K_CLEANROOM_ICD: game-local retrogl.dll for Quake II/III,
# system32\retroicd.dll for DOOM 3) - set ICD to the build the box runs now.
#
# Every step's exit status is checked and the first failure STOPS the script, so nothing
# else touches the board after a refused or broken round:
#   ab_check.py commands   prints every read-only agent command the checks send (the REGREADs
#                          of the Glide and Environment keys first) - to run by hand if wanted
#   ab_check.py preflight  FX_GLIDE_NO_CPU_EXTENSIONS in the Glide key (HKCU/HKLM, 3dfxvs or
#                          banshee), the persisted environment or the agent's, system32's md5,
#                          a glide3x.dll left beside a game exe -> refuse
#   v56k_aa_round.py       its own preflight + safe-reboot; exit 4 refused, 6 agent gone,
#                          7 AA session never ended - any non-zero stops here
#   ab_check.py post       this round's "cpu:" lines from maplog.txt, leftovers, system32 md5
#   ab_check.py report     a result per cell, each row's Glide md5, the same demo frame count
#                          in every cell of a title, the routines the asm arm ran, fps per
#                          pair; SUSPECT (exit 3) also stops
# The quake stage's profiles and shots run only after all of that passed.
#
# OUTROOT (default: this directory) is where ab_quake/ and ab_doom3/ go;
# tests/python/test_h5_glide_asm_build.py points it at a temporary directory and PYTHON at a
# stub to prove the stop-on-failure behaviour without a box.
set -euo pipefail
STAGE=${1:-}
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide
HOST=${HOST:-192.168.1.124}
PY=${PYTHON:-python3}
ICD=${ICD:?set ICD=<path of the ICD build .124 runs, e.g. voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll>}
OUTROOT=${OUTROOT:-$D}
case $ICD in /*) ;; *) ICD=$PWD/$ICD;; esac
[ -f "$ICD" ] || { echo "no ICD build at $ICD"; exit 1; }
( cd "$D" && md5sum -c --quiet MD5SUMS ) || { echo "MD5SUMS do not match: not the DLLs the README describes"; exit 1; }
# The arms' DLLs: this directory's pair by default. perf_1216/glide094/run_ab_094g.sh runs the
# same A/B on the 094g integration pair (2026-12-16) by setting ASM_DLL (the asm arm, staged
# game-local), C_DLL (the C arm's code, for the profile's symbols) and AB_C_MD5 (the C arm's
# system32 md5, which ab_check.py demands); unset, nothing changes.
ASM_DLL=${ASM_DLL:-$PWD/$D/glide3x_h5_x86.dll}
C_DLL=${C_DLL:-$PWD/$D/glide3x_h5.dll}
[ -f "$ASM_DLL" ] && [ -f "$C_DLL" ] || { echo "no asm or C arm DLL at $ASM_DLL / $C_DLL"; exit 1; }
export V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$ASM_DLL AB_ASM_DLL=$ASM_DLL

stop(){ echo "!!! $1 - STOPPING (nothing more is run on $HOST)"; exit "${2:-1}"; }

case $STAGE in
  quake) OUT=$OUTROOT/ab_quake; CELLS=$D/cells_ab_quake.json; GAMES=quake3,quake2 ;;
  doom3)
    [ "${SUPERVISED:-}" = 1 ] || stop "the doom3 stage is the first DOOM 3 run on an asm Glide: run it with someone able to power-cycle $HOST, as SUPERVISED=1 bash $0 doom3"
    [ -f "$OUTROOT/ab_quake/STAGE_OK" ] || stop "the quake stage has not passed (no $OUTROOT/ab_quake/STAGE_OK)"
    OUT=$OUTROOT/ab_doom3; CELLS=$D/cells_ab_doom3.json; GAMES=doom3v5 ;;
  *) echo "usage: ICD=<icd> bash run_ab.sh quake | ICD=<icd> SUPERVISED=1 bash run_ab.sh doom3"; exit 1 ;;
esac
mkdir -p "$OUT"
rm -f "$OUT/STAGE_OK"

"$PY" "$D/ab_check.py" commands --host "$HOST" --games "$GAMES" | tee "$OUT/commands.txt" \
  || stop "ab_check.py commands failed"
"$PY" "$D/ab_check.py" preflight --host "$HOST" --out "$OUT" --games "$GAMES" \
  || stop "ab_check.py preflight refused (exit $?)"

rc=0
"$PY" scripts/benchmarks/v56k_aa_round.py --host "$HOST" --cfg 5 --no-shots --cell-timeout 2400 \
  --cells-file "$CELLS" --outdir "$OUT" > "$OUT/round.log" 2>&1 || rc=$?
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!|PREFLIGHT" "$OUT/round.log" || true
[ "$rc" = 0 ] || stop "v56k_aa_round.py exit $rc (see $OUT/round.log)" "$rc"

"$PY" "$D/ab_check.py" post --host "$HOST" --out "$OUT" --games "$GAMES" \
  || stop "ab_check.py post found a problem (exit $?)"
"$PY" "$D/ab_check.py" report --out "$OUT" --cells "$CELLS" \
  || stop "ab_check.py report: exit $? (1 = a check failed, 3 = SUSPECT gain)"

if [ "$STAGE" = quake ]; then
  # which routines ran, from the two profiled Quake III cells (symbols: the C arm's Glide is
  # code-identical to glide3x_h5.dll at the same RVAs - check_c_vs_deployed.txt)
  for arm in c x86; do
    g=$C_DLL; [ $arm = x86 ] && g=$ASM_DLL
    "$PY" scripts/benchmarks/icdprof.py --fetch "$HOST" "C:\\RETRO_AGENT\\cr\\prof_q3_$arm.txt" \
      --top 200 --out "$OUT/prof_q3_$arm.txt" --dll "retrogl.dll=$ICD" --dll "glide3x.dll=$g" \
      > "$OUT/prof_q3_$arm.report.txt" 2>&1 || stop "icdprof.py --fetch prof_q3_$arm failed"
  done
  # matched frames, same boot (cfg 5 only, so --no-reboot is safe after the checked round):
  # the engine's own lossless capture of Quake III / Quake II at a fixed demo frame
  for stack in retrogl allours; do
    "$PY" scripts/benchmarks/v56k_shots.py --host "$HOST" --configs 5 --games quake3,quake2 \
      --res 640x480 --depth 32 --stack $stack --no-reboot --outdir "$OUT/shots_$stack" \
      > "$OUT/shots_$stack.log" 2>&1 || stop "v56k_shots.py --stack $stack exit $?"
  done
  "$PY" "$D/ab_check.py" post --host "$HOST" --out "$OUT" --games "$GAMES" \
    || stop "ab_check.py post after the shots found a problem (exit $?)"
  "$PY" "$D/ab_check.py" report --out "$OUT" --cells "$CELLS" --prof "$OUT" --shots "$OUT" \
    || stop "ab_check.py report (profiles, frames): exit $?"
fi
date -Iseconds > "$OUT/STAGE_OK"
echo "stage $STAGE: every check passed -> $OUT/ab_report.txt"
