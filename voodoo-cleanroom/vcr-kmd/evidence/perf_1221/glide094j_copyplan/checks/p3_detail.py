# [copied from the session's scratch tools into the 094j evidence folder, 2026-12-21; the
#  worktree is found from this file's place (parents[6]) and scratch output goes to
#  $COPYPLAN_WORK or a new temp dir. Talks to nothing outside this host.]
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "tests" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_h5_glide_copyplan as t
import mutate as m
for name in ("P3_plan_built_before_terminator", "P1_trisetup_c_is_b", "P2_vertexlist_reverse_order", "P4_header_t2_copies_t1_before_s1", "P6_3dfx_loop_c_reads_b", "P8_env_read_again_in_rebuild"):
    texts = t.branch_texts()
    for path, old, new in m.PY_MUTS[name]:
        assert texts[path].count(old) == 1
        texts[path] = texts[path].replace(old, new)
    with tempfile.TemporaryDirectory() as d:
        try:
            outs = t.run_harness(texts, d)
        except AssertionError as e:
            print(name, "->", str(e).splitlines()[0][:200]); continue
    plan = outs["plan"].splitlines(); noplan = outs["noplan"].splitlines()
    same = sum(1 for a, b in zip(plan, noplan) if a == b and a.startswith("layout"))
    print(name, "->", [l for l in plan if l.startswith(("plans", "mismatches"))], f"layout lines equal to compiled-out: {same}/11")
