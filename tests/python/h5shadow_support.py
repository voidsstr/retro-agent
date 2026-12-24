"""Shared by the h5 Glide SHADOWFIFO P1 and P2 tests (test_h5_shadowfifo.py, test_h5_shadow_policy.py,
test_h5_shadow_coverage.py, test_h5_shadow_artifact.py): the pinned fork commits and the way the
TRUE fork source is read - from a clone's object store at test time (git show <commit>:<path>),
never copied into this repo.

OUR h5 (Voodoo 4/5) Glide 3 - fork voidsstr/retro3dfx-glide, branch retro3dfx-094m-shadow, the
clean-room lane (NOT the vintage retro-3dfx Glide). Design: voodoo-cleanroom/docs/research/
v5-1222/shadow-fifo.md. One pin for all four tests, so they always judge the same code.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "tests" / "native"
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-glide",
              ROOT / "voodoo-cleanroom/build/cand-shadow2/build/retro3dfx-glide",
              ROOT / "voodoo-cleanroom/build/cand-shadow/build/retro3dfx-glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide"))
SRC = "glide3x/h5/glide3/src"
# h5 SHADOWFIFO P1 (094m) after the two reviews: the commit the staged DLLs are built from
SHADOW = "7b4d28e4713cea19a3c82dc69509775eb3c90d17"
# the build the reviews read (e3c0992): the tests that encode a review fix run it too and must see it FAIL
SHADOW_R1 = "e3c0992d3b875a78622883572ef19d79e228bc26"
K094 = "83a06f24503bacbec7f947d5e684fcf7d21fa292"      # retro3dfx-094k-h9, the build 094m must equal when off
# h5 SHADOWFIFO P2 (094n, branch retro3dfx-094n-trickle): mode 1, the trickle, on top of SHADOW. The
# tests that judge P1 stay pinned to SHADOW; the P2 tests (and the P1 tests re-run on P2) use this.
# 6d23793 = 185e733 (the reviewed build) + the reviews' log fields (cyc_trickle, cyc_other, timed_copies) and comments
SHADOW_P2 = "6d2379380ed5c971abd4e0a5cc0186975c4c4ae4"
GIT = shutil.which("git")


def clones():
    for c in CANDIDATES:
        if (c / ".git").exists():
            yield c


def clone_with(commit):
    """the first clone whose object store has `commit`, or None"""
    if GIT is None:
        return None
    for c in clones():
        r = subprocess.run([GIT, "-C", str(c), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True)
        if r.returncode == 0:
            return c
    return None


def show(commit, rel):
    """the file `rel` at `commit`, or None"""
    if GIT is None:
        return None
    for c in clones():
        r = subprocess.run([GIT, "-C", str(c), "show", f"{commit}:{rel}"], capture_output=True)
        if r.returncode == 0:
            return r.stdout.decode("latin-1")
    return None


def need(commit, rel):
    text = show(commit, rel)
    if text is None:
        pytest.skip(f"no retro3dfx-glide clone has {commit[:7]}:{rel} - the shadow FIFO was NOT checked")
    return text
