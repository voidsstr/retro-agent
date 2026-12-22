"""Run the COPYPLAN FIFO harness (tests/python/test_h5_glide_copyplan.py) with other compiler flags.

The test builds the harness with -O1 -fno-strict-aliasing -ffp-contract=off. This swaps those three
for each flag set below, keeping everything else (the -std, the -W errors, the includes), then runs
the test's own check_harness on the outputs. Scratch only; the test file is not edited.
"""
# [copied from the session's scratch tools into the 094j evidence folder, 2026-12-21; the
#  worktree is found from this file's place (parents[6]) and scratch output goes to
#  $COPYPLAN_WORK or a new temp dir. Talks to nothing outside this host.]

import os, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "tests" / "python"))
import test_h5_glide_copyplan as t

ORIG = ["-O1", "-fno-strict-aliasing", "-ffp-contract=off"]
SETS = {
    "O2-fastmath-strict": ["-O2", "-ffast-math", "-mfpmath=sse"],
    "O3-fastmath-strict": ["-O3", "-ffast-math", "-mfpmath=sse"],
    "O2-strict": ["-O2"],
    "O0": ["-O0"],
}
real_run = subprocess.run


def run_with(flags):
    def patched(cmd, *a, **k):
        if isinstance(cmd, list) and cmd and cmd[0] == t.CC and all(f in cmd for f in ORIG):
            i = cmd.index(ORIG[0])
            assert cmd[i:i + 3] == ORIG, cmd
            cmd = cmd[:i] + flags + cmd[i + 3:]
            patched.cmds.append(cmd)
        return real_run(cmd, *a, **k)
    patched.cmds = []
    return patched


WORK = Path(os.environ.get("COPYPLAN_WORK") or tempfile.mkdtemp(prefix="copyplan-"))
texts = t.branch_texts()
rc = 0
for tag, flags in SETS.items():
    d = str(WORK / f"harness_{tag}")
    subprocess.run(["mkdir", "-p", d], check=True)
    p = run_with(flags)
    t.subprocess.run = p
    t0 = time.time()
    try:
        outs = t.run_harness(texts, d)
        t.check_harness(outs)
        mm = [l for l in outs["plan"].splitlines() if l.startswith(("mismatches", "plans"))]
        print(f"{tag:20} OK   {time.time() - t0:5.1f}s  builds={len(p.cmds)}  " + " | ".join(mm))
    except AssertionError as e:
        rc = 1
        print(f"{tag:20} FAIL {time.time() - t0:5.1f}s  builds={len(p.cmds)}  {str(e)[:600]}")
    finally:
        t.subprocess.run = real_run
    assert len(p.cmds) == 2, f"{tag}: expected 2 patched builds, saw {len(p.cmds)}"
    print("   flags:", " ".join(p.cmds[0][1:6]))
sys.exit(rc)
