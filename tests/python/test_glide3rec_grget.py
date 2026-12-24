"""grGet in the recording fake glide3x (clean-room lane, our evidence tools: voodoo-cleanroom/tools/
glide3rec_gen.py and glide3pal_gen.py, MIT as the ICD), 2026-12-24.

Until this fix both generators' grGet wrote only params[0] and returned 4 for every query. A query that
answers more than one int therefore left the rest as the caller's stack: NV10 stage 2 found the ICD's
GR_VIEWPORT query reading three ints of garbage as its screen size, and every NV10 Wine harness had to
patch its own copy of the recorder (perf_1222/icdnv10s2 README, "Bugs found for other tracks").

The fix answers the six multi-int queries in full, as h5 Glide's diget.c does: GR_BITS_RGBA (5 6 5 0,
the 16 bpp screen GR_BITS_DEPTH already says), GR_FIFO_FULLNESS (idle), GR_VIDEO_POSITION (0 0),
GR_VIEWPORT (0 0 640 480, grQueryResolutions' screen), GR_WDEPTH_MIN_MAX (0 0xffff) and
GR_ZDEPTH_MIN_MAX (0xffff 0); a buffer too small for one gets nothing and a return of 0. Single-int
queries are unchanged.

Each recorder is generated from the committed 0.1.94 ICD, compiled natively with a small driver that
fills params with a sentinel before every call, and checked for BOTH the fixed answers and - from the
generator at its last commit before the fix - the old garbage. The NV10 harnesses' string patch of the
grGet prefix must still find exactly one copy, or those committed steps would refuse to run.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "voodoo-cleanroom" / "tools"
ICD = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/tnlreuse_1216/opengl32_retail_v0.1.94_tnlreuse_dfce8fe3.dll"
OLD_COMMIT = "8bfac7bf"          # both generators' last commit before the fix
GENS = {"rec": ("glide3rec_gen.py", "glide3rec.c"), "pal": ("glide3pal_gen.py", "glide3pal.c")}
# the prefix perf_1222/icdnv10s2's and later NV10 harnesses replace (nv10s3_wine.sh: GET)
NV10_GET = ("unsigned __stdcall grGet(unsigned pname, unsigned plength, int *params)\n"
            "{\n   int v = 0;\n")

S = 0x5a5a5a5a
# pname -> (plength, the answer expected after the fix)
WANT = {
    0x02: (16, [5, 6, 5, 0]),            # GR_BITS_RGBA
    0x03: (8, [0x1f, 0x1f]),             # GR_FIFO_FULLNESS
    0x25: (8, [0, 0]),                   # GR_VIDEO_POSITION
    0x26: (16, [0, 0, 640, 480]),        # GR_VIEWPORT
    0x27: (8, [0, 0xffff]),              # GR_WDEPTH_MIN_MAX
    0x28: (8, [0xffff, 0]),              # GR_ZDEPTH_MIN_MAX
    0x01: (4, [16]),                     # GR_BITS_DEPTH (single int, unchanged)
    0x13: (4, [2]),                      # GR_NUM_TMU (single int, unchanged)
}

DRIVER = r"""
#include <stdio.h>
#include "%s"
int main(void)
{
   static const unsigned q[][2] = { %s };
   unsigned i, j;
   for (i = 0; i < sizeof q / sizeof q[0]; i++) {
      int p[6];
      unsigned r;
      for (j = 0; j < 6; j++) p[j] = 0x5a5a5a5a;
      r = grGet(q[i][0], q[i][1], p);
      printf("%%u %%u %%u", q[i][0], q[i][1], r);
      for (j = 0; j < 6; j++) printf(" %%d", p[j]);
      printf("\n");
   }
   return 0;
}
"""


def _queries():
    q = [(p, n) for p, (n, _) in WANT.items()]
    q += [(0x26, 8), (0x02, 4)]          # too small for the answer
    return q


def _run(gen_path, work, kind):
    work.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["python3", "-I", str(gen_path), str(ICD), str(work)], capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    c = work / GENS[kind][1]
    assert c.is_file()
    drv = work / "drv.c"
    drv.write_text(DRIVER % (c.name, ", ".join("{ %d, %d }" % x for x in _queries())))
    exe = work / "drv"
    r = subprocess.run([shutil.which("cc"), "-O1", "-w", "-D__stdcall=", "-D__cdecl=", "-o", str(exe),
                        str(drv)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60, check=True).stdout
    res = {}
    for line in out.split("\n"):
        if line.strip():
            f = [int(x) for x in line.split()]
            res[(f[0], f[1])] = (f[2], f[3:])
    return c.read_text(), res


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    for tool in ("i686-w64-mingw32-objdump", "cc", "git"):
        if not shutil.which(tool):
            pytest.skip(f"no {tool} - the recorder grGet checks did NOT run")
    if not ICD.is_file():
        pytest.skip(f"{ICD} is absent - the recorder grGet checks did NOT run")
    if not (ROOT / ".git").exists():
        pytest.skip("not a git work tree - the old generators cannot be read, NOT checked")
    base = tmp_path_factory.mktemp("glide3rec_grget")
    out = {}
    for kind, (gen, _) in GENS.items():
        out[(kind, "new")] = _run(TOOLS / gen, base / f"{kind}_new", kind)
        old = base / f"{gen}.old"
        old.write_text(subprocess.run(["git", "-C", str(ROOT), "show", f"{OLD_COMMIT}:voodoo-cleanroom/tools/{gen}"],
                                      capture_output=True, text=True, check=True).stdout)
        out[(kind, "old")] = _run(old, base / f"{kind}_old", kind)
    return out


@pytest.mark.parametrize("kind", GENS)
def test_every_multi_int_query_is_answered_in_full(runs, kind):
    _, res = runs[(kind, "new")]
    for pname, (n, want) in WANT.items():
        r, p = res[(pname, n)]
        assert r == n, (hex(pname), r)
        assert p[:len(want)] == want, (hex(pname), p)
        assert all(x == S for x in p[len(want):]), ("wrote past its answer", hex(pname), p)


@pytest.mark.parametrize("kind", GENS)
def test_a_buffer_too_small_gets_nothing(runs, kind):
    _, res = runs[(kind, "new")]
    for key in ((0x26, 8), (0x02, 4)):
        r, p = res[key]
        assert r == 0 and all(x == S for x in p), (key, r, p)


@pytest.mark.parametrize("kind", GENS)
def test_the_old_recorder_left_the_viewport_as_garbage(runs, kind):
    """the bug, measured on the generator before the fix: params[0] written, three sentinels left"""
    _, res = runs[(kind, "old")]
    r, p = res[(0x26, 16)]
    assert r == 4 and p[0] == 0 and p[1:4] == [S, S, S], p
    # single-int answers are the same before and after
    _, new = runs[(kind, "new")]
    for key in ((0x01, 4), (0x13, 4)):
        assert res[key] == new[key]


@pytest.mark.parametrize("kind", GENS)
def test_the_nv10_harness_patch_still_applies(runs, kind):
    c, _ = runs[(kind, "new")]
    assert c.count(NV10_GET) == 1
