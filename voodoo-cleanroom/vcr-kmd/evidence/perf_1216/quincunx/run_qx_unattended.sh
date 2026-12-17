#!/bin/bash
# Quincunx rounds on .124 that impl-quincunx.md allows unattended once round B ran clean (it did,
# attended, 2026-12-16 15:19): A (control, cfg 7), D (qx_sharp + LOD bias auto, cfg 7), E (8-rooks,
# cfg 8), F (qx_sharp at cfg 6: a refusal) - plus B2 and C2, rounds B and C again --filter-proven
# (untraced), so the four cfg-7 rounds run on one ICD with no trace and compare like for like.
# Quake III on our ICD 0.1.94 (679f8c11, game-local retrogl.dll staged by the bench), the AAF cells
# (a warm-up, 800x600x32, 1024x768x32, 1024x768x16), no shots. Each round makes its own clean
# safe-reboot boot, arms Diag\SliAA for the round only and disarms it (v56k_aa_round.py).
# system32 Glide = the round B/C build 13812fea for the batch; the box's own (Glide 094 C d2c099dc)
# goes back at the end, whatever happened. A failed round stops the batch.
set -u
cd "$(dirname "$0")/../../../../.."                      # the worktree root
Q=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/quincunx
MAIN=/home/voidsstr/development/retro-agent
SCR=/tmp/claude-1000/s/853737761776/scratchpad/qxbatch
mkdir -p "$SCR"
git -C "$MAIN" show origin/master:voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll > "$SCR/icd094.dll"
git -C "$MAIN" show origin/master:voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll > "$SCR/glide_d2c099dc.dll"
md5sum "$SCR/icd094.dll" | grep -q '^679f8c11' || { echo "!!! icd094 copy md5"; exit 1; }
md5sum "$SCR/glide_d2c099dc.dll" | grep -q '^d2c099dc' || { echo "!!! d2c099dc copy md5"; exit 1; }
export V56K_CLEANROOM_ICD="$SCR/icd094.dll"
H=192.168.1.124
QG="python3 $Q/qx_glide.py"

round() {
    local name=$1; shift
    echo "=== $name start $(date +%H:%M:%S)"
    python3 scripts/benchmarks/v56k_aa_round.py --host $H --no-shots --outdir "$Q/$name" "$@" > "$Q/$name.log" 2>&1
    local r=$?
    echo "=== $name exit $r $(date +%H:%M:%S)"
    grep -E "fps|AAF:|disarmed|STOP|REFUSED|!!!|Traceback|Error" "$Q/$name.log" | tail -14
    return $r
}

$QG stage "$Q/glide3x_h5_aaf_1addbe8_13812fea.dll" --expect-now d2c099dc || exit 1
rc=0
$QG glideaa delete || rc=1
[ $rc = 0 ] && { round A_control_cfg7 --cfg 7 --cells-file "$Q/aaf_cells_q3.json" || rc=1; }
[ $rc = 0 ] && { $QG glideaa absent || echo "NOTE: round A ran with no filter switch and C:\\glideaa.log exists"; }
[ $rc = 0 ] && { round B2_qx_sharp_cfg7 --cfg 7 --aaf FX_GLIDE_AA_FILTER=qx_sharp --filter-proven || rc=1; }
[ $rc = 0 ] && { round C2_qx_smooth_cfg7 --cfg 7 --aaf FX_GLIDE_AA_FILTER=qx_smooth --filter-proven || rc=1; }
[ $rc = 0 ] && { round D_lod_cfg7 --cfg 7 --aaf FX_GLIDE_AA_FILTER=qx_sharp --aaf FX_GLIDE_AA_LOD_BIAS=auto --filter-proven || rc=1; }
[ $rc = 0 ] && { round E_rooks_cfg8 --cfg 8 --aaf FX_GLIDE_AA8_ROOKS=1 || rc=1; }
[ $rc = 0 ] && { round F_refusal_cfg6 --cfg 6 --aaf FX_GLIDE_AA_FILTER=qx_sharp || rc=1; }

echo "=== restoring the box's Glide (094 C d2c099dc) $(date +%H:%M:%S)"
$QG stage "$SCR/glide_d2c099dc.dll" || { echo "!!! system32 Glide NOT restored - do it before anything else runs"; rc=1; }
$QG check
echo "qx batch done rc=$rc $(date +%H:%M:%S)"
exit $rc
