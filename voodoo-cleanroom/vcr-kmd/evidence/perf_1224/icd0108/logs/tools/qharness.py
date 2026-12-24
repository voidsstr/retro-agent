#!/usr/bin/env python3
"""qharness.py <scratch dir>: the 0.1.106-quality harnesses (I4, I5, I10, the FXT1 fetch row) run through
tests/python/test_icd_0108_int_source.py's own helpers at the merge (15a6742), at each change's own ref,
at S5 (30e2152) and at 0.1.104 (372aa8a), and their numbers printed: what the README's table quotes. The
test asserts the relations; this prints the values. Clean-room lane, our code (MIT, as the ICD).
Usage: python3 qharness.py <scratch dir>   (not under -I: pytest is a user-site install here)"""
import hashlib
import importlib.util
import sys
from pathlib import Path

WT = Path("/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108")
sys.path.insert(0, str(WT / "tests" / "python"))
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("t0108", WT / "tests/python/test_icd_0108_int_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
lbr, lbx, i5r, i10r = t.lbr, t.lbx, t.i5r, t.i10r
TMP = Path(sys.argv[1])
TMP.mkdir(parents=True, exist_ok=True)
REFS = {"int": t.INT, "s5": t.S5R, "0.1.106": t.CAND, "i4": t.Q, "i5": i5r.NEW, "i10": i10r.NEW,
        "0.1.104": t.OLD104}
print("# refs: " + ", ".join(f"{k} {v[:7]}" for k, v in REFS.items()))
c = t._clone()


def summary(out):
    for ln in reversed(out.strip().splitlines()):
        if ln.startswith(("PASSED", "FAILED")):
            return ln
    return "(no summary line)"


# I4: every board x scenario; the Glide call stream (hash, count) and the bias writes
print("\n== I4: test_icd_lodbias_real's setup paths (12 = 2 boards x 6 scenarios)")
i4 = {"i4 (455aae9)": t._i4(TMP, "q", *lbr._extract(c, t.Q)),
      "0.1.106 (88d45a2)": t._i4(TMP, "cand", *lbx._extract_cand(c, t.CAND)),
      "int (15a6742)": t._i4(TMP, "int", *lbx._extract_cand(c, t.INT)),
      "s5 (30e2152)": t._i4(TMP, "s5", *lbr._extract(c, t.S5R)),
      "0.1.104 (372aa8a)": t._i4(TMP, "old", *lbr._extract(c, t.OLD104))}
for name, runs in i4.items():
    bad = sum(1 for rc, _ in runs.values() if rc != 0)
    print(f"{name:18s} {len(runs)} runs, {bad} with a failure")
    for k in sorted(runs):
        rc, out = runs[k]
        h, n = lbr._stream(out)
        print(f"   {k[0]:8s} {k[1]}: rc {rc}  stream {h} ({n} calls)  writes {lbr._writes(out):3d}  "
              f"failed {sorted(lbr._failed(out))}  {summary(out)}")

# I5: the classic-shadow harness, its two random streams
print("\n== I5: test_icd_extshadow_classic_real's harness")
for name, ref in (("int (15a6742)", t.INT), ("i5 (18e4f5d)", i5r.NEW), ("s5 (30e2152)", t.S5R),
                  ("0.1.104 (372aa8a)", t.OLD104)):
    rc, out = t._i5(TMP, "i5_" + name.split()[0], *i5r._extract(ref))
    on, off = i5r._stream(out, "on"), i5r._stream(out, "off")
    print(f"{name:18s} rc {rc}  stream on {on[0]} ({on[1]})  off {off[0]} ({off[1]})  {summary(out)}")
    for ln in out.splitlines():
        if ln.startswith("FAIL "):
            print("   " + ln[:220])

# I10: wglDeleteContext's unsubclass, scenario by scenario
print("\n== I10: test_icd_unsubclass_real's scenarios (BOTH_RIGHT %s, OLD_WRONG %s)"
      % (list(i10r.BOTH_RIGHT), sorted(i10r.OLD_WRONG)))
for name, ref in (("int (15a6742)", t.INT), ("s5 (30e2152)", t.S5R)):
    runs = t._i10(TMP, "i10_" + name.split()[0], t._show(ref, i10r.WGL))
    failed = [s for s, (rc, _) in sorted(runs.items()) if rc != 0]
    print(f"{name:18s} {len(runs)} scenarios, failing: {failed}")
    for s, (rc, out) in sorted(runs.items()):
        fl = [ln.split(":")[0][5:] for ln in out.splitlines() if ln.startswith("FAIL ")]
        print(f"   {s:2d}: rc {rc}  {summary(out)}  {('FAIL checks ' + str(sorted(set(fl)))) if fl else ''}")

# FXT1: the six fetches over 49 sizes each
print("\n== the FXT1 fetch row: test_icd_fxt1_fetch_real's harness (6 fetches x 49 sizes)")
for name, ref in (("int (15a6742)", t.INT), ("s5 (30e2152)", t.S5R)):
    rows = t._fxt1(TMP, "fxt1_" + name.split()[0], ref)
    bad = [r for r in rows if r[3]]
    print(f"{name:18s} {len(rows)} fetches, {len(bad)} bad; widths {sorted({r[1] for r in bad})}, "
          f"heights {sorted({r[2] for r in bad})}; per fetch "
          + str({f: sum(1 for r in bad if r[0] == f) for f in sorted({r[0] for r in rows})}))
print("\nqharness: done (%s)" % hashlib.md5(Path(__file__).read_bytes()).hexdigest())
