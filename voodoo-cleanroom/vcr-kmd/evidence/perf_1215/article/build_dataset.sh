#!/bin/bash
# Build the article dataset for the V5 6000 open-driver feature from the round directories.
# GENERATED tables only (scripts/benchmarks/v56k_dataset.py); one dataset per settings variant, so no
# median ever blends variants (scripts/benchmarks/v56k_virtual_round.py):
#   A  main     - the reviews' settings: the clean no-AA reference boot (pass B cfg 5, baseline cells)
#                 + the 2x/4x/8x rounds; AA screenshots from the read-back experiment when it produced
#                 real frames, otherwise none (the engines' own AA captures are refused read-backs)
#   B  fxt1     - Quake III with FXT1 texture compression (the lab's default), no-AA + 2x/4x/8x
#   C  q2real16 - Quake II at a REAL 16-bit buffer (ICD 0.1.90 RETROGL_COLOR16=1), no-AA + 2x/4x/8x
#   D  swap pending count A/B (no AA) - a small table from the CSVs
set -eu
cd "$(git rev-parse --show-toplevel)"
R=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/aa_rounds
O=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/article
V=$O/virtual_rounds
T=voodoo-cleanroom/vcr-kmd/evidence/perf_1205/targets.json
USE_READBACK=${USE_READBACK:-0}
rm -rf "$V"; mkdir -p "$V"
vr() { python3 scripts/benchmarks/v56k_virtual_round.py "$@" >/dev/null; }

# A - main
BASE5=q3_warm,q3_640x32,q3_800x32,q3_1024x16,q3_1024x32,q3_1280x32,q3_1600x32,q2_warm,q2_800x32,q2_1024x32,q2_1280x32,q2_1600x32,ut_warm,ut_800x16,ut_1024x16,tse_warm,tse_1024x32,tse_1024x16,cs_warm,cs_1024x32_a,cs_1024x32_b,cs_1024x32_c,rtcw_warm,rtcw_1024x32
vr $R/passB_cfg5 $V/A_cfg5 --cells $BASE5
ALL_AA=q3_warm,q3_640x32,q3_800x32,q3_1024x16,q3_1024x32,q3_1280x32,q2_warm,q2_800x16,q2_1024x16,q2_1024x32,q2_1280x32,ut_warm,ut_800x16,ut_1024x16,tse_warm,tse_1024x32,tse_1024x16,cs_warm,cs_1024x32,rtcw_warm,rtcw_1024x32,q3_1600x32,q2_1600x16
for c in 6:cfg6_2x 7:cfg7_4x 8:cfg8_8x; do
  n=${c%%:*}; d=${c#*:}
  vr $R/$d $V/A_$d --cells $ALL_AA --no-shots      # the engines' AA captures are refused read-backs
done
ROUNDS_A="--round $V/A_cfg5 --round $V/A_cfg6_2x --round $V/A_cfg7_4x --round $V/A_cfg8_8x"
if [ "$USE_READBACK" = 1 ]; then
  # 2x only: the 4x/8x read-backs return ONE chip's sample (as sharp as no AA - the card
  # blends the four chips only in its video output), so they are not 4x/8x images
  # (method-and-corrections.md, "The AA read-back experiment")
  [ -f $R/readback_cfg6_2x/round.json ] && ROUNDS_A="$ROUNDS_A --round $R/readback_cfg6_2x"
fi
# The 2x/4x/8x rounds ran ICD 0.1.89 (d1bcbea3); the clean no-AA reference (pass B cfg 5) ran 0.1.90
# (88cda2af). The pairing is DECLARED, with its evidence, never implied (v56k_dataset.py --same-icd-path).
SAME_8990="d1bcbea3b8768bfad998438def1b7481,88cda2af6bf1469c7bd90bfa77e1baca:ICD 0.1.90 is 0.1.89 plus one opt-in switch (RETROGL_COLOR16, fork d10bcc6), unset in every cell paired here; measured in one boot, 0.1.89 and 0.1.91 (0.1.90 + the 0.1.89 review fixes) ran Quake III at 147.4 vs 147.6 fps (640x480x32) and 122.1 vs 122.1 (1024x768x32), and 0.1.91 reproduced 0.1.90's clean-boot 121.8 at 1024x768x32 (aa_rounds/icd_ab_089, icd_ab_091, icd091_cfg5)."
python3 scripts/benchmarks/v56k_dataset.py $ROUNDS_A --targets $T --no-plan --same-icd-path "$SAME_8990" \
    --out-md $O/dataset_A_main.md --out-json $O/dataset_A_main.json

# B - Quake III with FXT1 compression
vr $R/passB_cfg5 $V/B_cfg5 --cells q3_warm,q3_800x32_tc,q3_1024x32_tc --no-shots
for d in passB_cfg6_2x passB_cfg7_4x passB_cfg8_8x; do
  vr $R/$d $V/B_$d --cells q3_warm,q3_800x32_tc,q3_1024x32_tc --no-shots
done
python3 scripts/benchmarks/v56k_dataset.py --round $V/B_cfg5 --round $V/B_passB_cfg6_2x --round $V/B_passB_cfg7_4x \
    --round $V/B_passB_cfg8_8x --targets $T --no-plan --out-md $O/dataset_B_fxt1.md --out-json $O/dataset_B_fxt1.json

# C - Quake II at a real 16-bit buffer
vr $R/passB_cfg5 $V/C_cfg5 --cells q2_warm,q2_640x16_c16,q2_800x16_c16,q2_1024x16_c16,q2_1280x16_c16,q2_1600x16_c16 --no-shots
for d in passB_cfg6_2x passB_cfg7_4x passB_cfg8_8x; do
  vr $R/$d $V/C_$d --cells q2_warm,q2_800x16_c16,q2_1024x16_c16,q2_1600x16_c16 --no-shots
done
python3 scripts/benchmarks/v56k_dataset.py --round $V/C_cfg5 --round $V/C_passB_cfg6_2x --round $V/C_passB_cfg7_4x \
    --round $V/C_passB_cfg8_8x --targets $T --no-plan --out-md $O/dataset_C_q2real16.md --out-json $O/dataset_C_q2real16.json

# D - the swap-pending A/B, straight from the CSVs
python3 - "$R/passB_cfg5" "$O/dataset_D_swappending.md" <<'PY'
import csv, sys
from pathlib import Path
rd, out = Path(sys.argv[1]), Path(sys.argv[2])
def fps(name):
    p = rd / name / "results.csv"
    rows = [r for r in csv.DictReader(open(p)) if r.get("status") == "ok"] if p.exists() else []
    return float(rows[-1]["avg_fps"]) if rows else None
L = ["## Glide's buffered-frames setting (no AA, Quake III, 32-bit)", "",
     "`FX_GLIDE_SWAPPENDINGCOUNT` is how many swaps the CPU may run ahead of the card. The box's Glide registry "
     "key holds 1 (the old 3dfx Control Panel's \"Maximum Buffered Frames\"); the Glide source's own default is 3. "
     "Same boot, same build, the setting the only difference (passB_cfg5).", "",
     "| cell | 1 (the box's key) | 3 (Glide's default) | change |", "|---|--:|--:|--:|"]
for res, a, b in (("640x480", "q3_640x32", "q3_640x32_spc3"), ("800x600", "q3_800x32", "q3_800x32_spc3"),
                  ("1024x768", "q3_1024x32", "q3_1024x32_spc3")):
    x, y = fps(a), fps(b)
    ch = f"{(y / x - 1) * 100:+.1f}%" if x and y else "-"
    L.append(f"| {res}x32 | {x if x is not None else '-'} | {y if y is not None else '-'} | {ch} |")
out.write_text("\n".join(L) + "\n")
print("D ->", out)
PY
echo "datasets built in $O"
