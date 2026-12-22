#!/usr/bin/env python3
"""Per-test outcomes of the ICD python suites (junit XML from runall.sh, and the candidate root with
expected_test_changes.diff applied), and how they differ. Usage: compare.py <runs dir>"""
import sys, xml.etree.ElementTree as ET
RUNS = sys.argv[1]
def load(label):
    r = ET.parse(f"{RUNS}/{label}/py.xml").getroot()
    ts = r if r.tag == "testsuite" else r.find("testsuite")
    out = {}
    for tc in ts.iter("testcase"):
        k = f"{tc.get('classname')}::{tc.get('name')}"
        if tc.find("failure") is not None or tc.find("error") is not None:
            out[k] = "FAILED"
        elif tc.find("skipped") is not None:
            out[k] = "skipped"
        else:
            out[k] = "passed"
    return ts, out
runs = {}
for label, name in (("intree", "intree"), ("ctl", "ctl"), ("cand", "cand"), ("cand_exp", "cand+expected")):
    ts, out = load(label)
    runs[label] = out
    n = len(out)
    c = {s: sum(1 for v in out.values() if v == s) for s in ("passed", "FAILED", "skipped")}
    print(f"{name}: {n} tests - {c['passed']} passed, {c['FAILED']} failed, {c['skipped']} skipped "
          f"({float(ts.get('time')):.3f} s)")
def diff(a, b, title):
    ks = sorted(set(runs[a]) | set(runs[b]))
    d = [(k, runs[a].get(k, "absent"), runs[b].get(k, "absent")) for k in ks
         if runs[a].get(k) != runs[b].get(k)]
    print(f"{title}: {len(d)} tests differ" if not d else f"{title}:")
    for k, x, y in d:
        print(f"  {x} -> {y}  {k}")
diff("intree", "ctl", "in-tree vs control root")
diff("ctl", "cand", "control root -> candidate root (only the clone differs)")
diff("cand", "cand_exp", "candidate root -> candidate root + expected_test_changes.diff")
