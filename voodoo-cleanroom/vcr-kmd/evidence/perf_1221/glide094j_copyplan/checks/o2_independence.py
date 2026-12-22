"""Can the python test's -O2 (strict aliasing on) harness pair fail on its own?

The test runs both pairs and checks the -O1 pair first, so a mutation that breaks both shows only
the -O1 failure. This builds the harness from the real branch texts and from mutated ones, then
hands check_harness an -O1 pair from the real texts and an -O2 pair from the mutated ones:
  A  the plan's copy of vertex c reads b (P1): the -O2 pair's own plan/no-plan check must fail;
  B  a shared change outside COPYPLAN (internal_trisetup's packet header), so plan and no-plan
     agree with each other: only the "-O2 writes the -O1 FIFO" check can catch it.
Scratch only; the test file is not edited.
"""
# [copied from the session's scratch tools into the 094j evidence folder, 2026-12-21; the
#  worktree is found from this file's place (parents[6]) and scratch output goes to
#  $COPYPLAN_WORK or a new temp dir. Talks to nothing outside this host.]

import sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "tests" / "python"))
import test_h5_glide_copyplan as t

good = t.branch_texts()


def mutated(path, old, new):
    tx = dict(good)
    k = f"{t.SRC}/{path}"
    assert tx[k].count(old) == 1, (path, old, tx[k].count(old))
    tx[k] = tx[k].replace(old, new)
    return tx


def build(texts):
    with tempfile.TemporaryDirectory() as d:
        return t.run_harness(texts, d)


og = build(good)
t.check_harness(og)
print("control: the real texts pass (both pairs)")

m1 = build(mutated("gxdraw.c", "        abc[2] = c;\n", "        abc[2] = b;\n"))
old = "    TRI_STRIP_BEGIN(kSetupStrip, 3, gc->curVertexSize, SSTCP_PKT3_BDDBDD);\n"
m2 = build(mutated("gxdraw.c", old, old.replace("SSTCP_PKT3_BDDBDD", "SSTCP_PKT3_BDDDDD")))
rc = 0
for tag, m in (("A (P1 in the -O2 pair only)", m1), ("B (shared header change in the -O2 pair only)", m2)):
    mix = {"plan": og["plan"], "noplan": og["noplan"], "plan_o2": m["plan_o2"], "noplan_o2": m["noplan_o2"]}
    try:
        t.check_harness(mix)
        print(f"{tag}: NOT caught")
        rc = 1
    except AssertionError as e:
        # which assertion: the -O2 pair's own check, or the cross-flag one
        lay_o2 = [l for l in m["plan_o2"].splitlines() if l.startswith("layout ")]
        lay_no2 = [l for l in m["noplan_o2"].splitlines() if l.startswith("layout ")]
        lay_o1 = [l for l in og["plan"].splitlines() if l.startswith("layout ")]
        mm = [l for l in m["plan_o2"].splitlines() if l.startswith("mismatches")]
        print(f"{tag}: caught. -O2 plan==no-plan digests: {lay_o2 == lay_no2}; "
              f"-O2 plan==-O1 plan: {lay_o2 == lay_o1}; {mm}")
sys.exit(rc)
