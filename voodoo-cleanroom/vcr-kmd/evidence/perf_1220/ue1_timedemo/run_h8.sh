#!/bin/bash
# H8 (clean-room lane, 2026-12-20): Unreal Gold and Deus Ex through GlideDrv on .124 at cfg 5 (four
# chips, no AA), each timed by the engine's own TimeDemo (v56k_bench): Unreal Gold's castle flyby
# (UnrealGoldFlyby: `timedemo 1 0 3` via -EXEC=, the two warm cycles, the game closes itself) and Deus
# Ex's opening cinematic (DeusExIntro: `timedemo 1` + `open 00_Intro`, the intro's summary at the level
# change, F10 bound to Exit for the run and User.ini put back). Our g2on3 glide2x (system32, 2902ff25)
# against AmigaMerlin's translator (glide2x_am31 a0d0841a, staged beside each game's exe for its arm
# only - game-local wins). One clean boot; arms interleaved ours - AmigaMerlin - ours - AmigaMerlin.
# Each game's own "Found Glide:" line names the DLL that ran (versions.json names only system32).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ue1_timedemo
DIRS=('C:\Games\UnrealGold\System' 'C:\Games\DeusEx\System')
stage_all()   { for d in "${DIRS[@]}"; do python3 $E/stage_glide2.py stage "$d" || return 1; done; }
unstage_all() { for d in "${DIRS[@]}"; do python3 $E/stage_glide2.py unstage "$d" || return 1; done; }
echo "start $(date +%H:%M:%S)"
python3 $E/stage_glide2.py check || { echo "!!! system32 is not as expected"; exit 1; }
unstage_all || exit 1
python3 scripts/fleet/deployhold.py hold 192.168.1.124 150 "H8 Unreal Gold + Deus Ex timedemos (run_h8.sh)" || exit 1
trap 'unstage_all; python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
R="python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots --cell-timeout 1500"
$R --cells-file $E/cells_ours.json --outdir $E/round_ours_a > $E/round_ours_a.log 2>&1 || echo "!!! ours_a rc=$?"
for arm in am_a ours_b am_b; do
  case $arm in
    am_*) stage_all || { echo "!!! stage failed"; break; } ;;
    *) unstage_all || { echo "!!! unstage failed"; break; } ;;
  esac
  $R --no-reboot --cells-file $E/cells_${arm%_*}.json --outdir $E/round_$arm > $E/round_$arm.log 2>&1 \
    || echo "!!! $arm rc=$?"
done
for f in $E/round_*.log; do grep -hE "\] +\[|STOP|REFUSED|Traceback|!!|cleanup" "$f"; done
for f in $(find $E/round_* -name 'unrealgold-glide*.log' -o -name 'deusex-glide*.log' | sort); do
  printf '%s: %s | %s cycles | %s\n' "${f#$E/}" "$(grep -a -o 'Found Glide: [^(]*' "$f" | tail -1)" \
    "$(grep -a -c 'Cycle #' "$f")" "$(grep -a -o '[0-9]* frames rendered in [0-9.]* seconds[^\r]*' "$f" | sort -n | tail -1)"
done
echo "done $(date +%H:%M:%S)"
