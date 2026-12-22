#!/bin/bash
# mkmock.sh <dir>: a fake repo at <dir> holding run_gate.sh's real files (the script, xssum.py, xshot.py,
# the cells files, both DLLs) and stubs for every tool that would touch the box: the AA round, trishot,
# framecmp, icdlog, deployhold, restore_icd, box_state. Each stub logs its call to $MOCK_CALLS and
# answers from the good folder $MOCK_GOOD (mkgood.py). Part of run_selftest.sh (gate_cases.sh).
set -e
W=$(git -C "$(dirname "$(readlink -f "$0")")" rev-parse --show-toplevel)
M=${1:?usage: mkmock.sh <dir>}
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105_xstrips
rm -rf "$M"; mkdir -p "$M"; git init -q "$M"
mk() { mkdir -p "$(dirname "$M/$1")"; cat > "$M/$1"; }
mk scripts/benchmarks/v56k_aa_round.py <<'PY'
#!/usr/bin/env python3
import json, os, shutil, sys
from pathlib import Path
a = sys.argv[1:]
open(os.environ["MOCK_CALLS"], "a").write("round " + " ".join(a) + " ICD=" + os.environ.get("V56K_CLEANROOM_ICD", "-") + "\n")
out = Path(a[a.index("--outdir") + 1]); out.mkdir(parents=True, exist_ok=True)
good = Path(os.environ["MOCK_GOOD"]) / out.name
for f in good.iterdir():
    shutil.copy(f, out / f.name)
print(f"[00:00:00]   [1/1] mock cell -> mock")
sys.exit(int(os.environ.get("MOCK_RC_" + out.name, "0")))
PY
mk scripts/benchmarks/v56k_bench.py <<'PY'
"""a stub of v56k_bench for the gate's mock: graceful_kill records the wait it was given"""
import os
EXIT_FILE_WAIT_S = 60
async def graceful_kill(box, image, wait_s=10):
    open(os.environ["MOCK_CALLS"], "a").write(f"graceful_kill {image} wait_s={wait_s}\n")
    return True
PY
mk scripts/fleet/deployhold.py <<'PY'
#!/usr/bin/env python3
import os, sys
open(os.environ["MOCK_CALLS"], "a").write("deployhold " + " ".join(sys.argv[1:]) + "\n")
PY
mk voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py <<'PY'
#!/usr/bin/env python3
import asyncio, json, os, shutil, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
import v56k_bench as b
label = sys.argv[1]
open(os.environ["MOCK_CALLS"], "a").write("trishot " + " ".join(sys.argv[1:]) + "\n")
asyncio.run(b.graceful_kill(None, "game.exe"))
if os.environ.get("MOCK_TRISHOT_NOWRITE") != label:
    out = Path(os.environ["TRISHOT_DIR"]) / label
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(Path(os.environ["MOCK_GOOD"]) / "shots" / label / "run.json", out / "run.json")
print("still: True")
sys.exit(int(os.environ.get("MOCK_RC_trishot", "0")))
PY
mk voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/framecmp.py <<'PY'
#!/usr/bin/env python3
import os, re, sys
from pathlib import Path
open(os.environ["MOCK_CALLS"], "a").write("framecmp " + " ".join(sys.argv[1:]) + "\n")
lines = {l.split(":")[0]: l for l in (Path(os.environ["MOCK_GOOD"]) / "framecmp.txt").read_text().splitlines()}
for a, b in zip(sys.argv[2::2], sys.argv[3::2]):
    l = lines[f"{a} vs {b}"]
    if os.environ.get("MOCK_XO_PX") and a[2] == "x":
        l = re.sub(r": \d+ pixel", f": {os.environ['MOCK_XO_PX']} pixel", l)
    print(l)
PY
mk voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor/gate/icdlog.py <<'PY'
#!/usr/bin/env python3
import os, shutil, sys
from pathlib import Path
open(os.environ["MOCK_CALLS"], "a").write("icdlog " + " ".join(sys.argv[1:]) + "\n")
if sys.argv[1] == "fetch":
    name = os.path.basename(sys.argv[2])
    if name in os.environ.get("MOCK_FETCH_FAIL", "").split(","):
        print("!!! C:\\retrogl.log: mock failure"); sys.exit(1)
    shutil.copy(Path(os.environ["MOCK_GOOD"]) / name, sys.argv[2])
    print(f"{sys.argv[2]}: fetched")
PY
# box_state.py fails its Nth call when MOCK_BOXSTATE_FAIL=N; restore_icd.py fails a call whose
# arguments contain MOCK_RESTORE_FAIL
for s in voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate/box_state.py \
         voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py; do
  mk $s <<'PY'
#!/usr/bin/env python3
import os, sys
me, args = os.path.basename(sys.argv[0]), " ".join(sys.argv[1:])
calls = os.environ["MOCK_CALLS"]
n = 1 + sum(1 for l in open(calls) if l.startswith(me + " "))
open(calls, "a").write(f"{me} {args}\n")
if me == "box_state.py" and os.environ.get("MOCK_BOXSTATE_FAIL") == str(n):
    print("!!! mock: the box is not as found"); sys.exit(1)
if me == "restore_icd.py" and os.environ.get("MOCK_RESTORE_FAIL") and os.environ["MOCK_RESTORE_FAIL"] in args:
    print("!!! mock: restore failed"); sys.exit(1)
PY
done
mkdir -p "$M/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100" "$M/$E"
cp $W/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll "$M/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/"
for f in run_gate.sh xssum.py xshot.py cells_xs_main.json cells_xs_rt.json cells_xs_d3.json cells_xs_tse.json \
         opengl32_retail_v0.1.105-xstrips3_d8de66ed.dll; do
  cp "$W/$E/$f" "$M/$E/"
done
# GATE=<path>: that copy of run_gate.sh instead (the gate's mutation check, gate_mutants.py)
[ -n "${GATE:-}" ] && cp "$GATE" "$M/$E/run_gate.sh"
echo "mock repo: $M"
