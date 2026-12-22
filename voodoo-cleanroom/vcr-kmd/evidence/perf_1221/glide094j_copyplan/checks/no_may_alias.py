"""Scratch: the header without may_alias on its word type, through the harness at -O1 and -O2."""
# [copied from the session's scratch tools into the 094j evidence folder, 2026-12-21; the
#  worktree is found from this file's place (parents[6]) and scratch output goes to
#  $COPYPLAN_WORK or a new temp dir. Talks to nothing outside this host.]

import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "tests" / "python"))
import test_h5_glide_copyplan as t
tx = t.branch_texts()
k = f"{t.SRC}/h5copyplan.h"
old = "typedef unsigned int __attribute__((__may_alias__)) h5cpWord;"
assert tx[k].count(old) == 1
tx[k] = tx[k].replace(old, "typedef unsigned int h5cpWord;")
with tempfile.TemporaryDirectory() as d:
    o = t.run_harness(tx, d)
try:
    t.check_harness(o)
    print("without may_alias: the harness still passes at -O1 and -O2 (no difference visible on this host)")
except AssertionError as e:
    print("without may_alias: the harness FAILS:", str(e)[:300])
