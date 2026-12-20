"""h5 Glide ENV-ONCE (fork voidsstr/retro3dfx-glide, branch retro3dfx-094g-envcache 7283c45 on
retro3dfx-094g cc72588f; clean-room lane, 2026-12-20).

3dfx's hwcSLIReadEnable/hwcSLIReadDisable asked GETENV("FX_GLIDE_A0_READ_ABORT") on EVERY call -
four per LFB read lock + unlock on a board in SLI - and GETENV is hwcGetenv: getenv, then a registry
open/query/close under HKCU and again under HKLM. Serious Sam TSE reads depth back for its lens
flares, and on the V5 6000 (4 chips) spent 4.9 % of its demo frame in those registry calls (the ICD's
stack profiler: voodoo-cleanroom/vcr-kmd/evidence/perf_1220/stkprof). 7283c45 reads it once, the way
hwcTraceCfgOn already read FX_GLIDE_TRACE_CFG.

Pinned, BOTH ways (the old code must still read as the old code, or the check proves nothing):
  * source: at cc72588f both toggles call GETENV themselves; at 7283c45 neither does, both ask
    hwcSliReadAbort(), and the one GETENV("FX_GLIDE_A0_READ_ABORT") sits behind `State < 0`;
  * the change is that and only that: one file, the helper plus the two lines;
  * the TRUE helper, extracted from 7283c45 and run natively: 1000 calls, one GETENV, the answer
    the environment gave (unset -> false, set -> true);
  * the BUILT DLLs: in the deployed 0.94g (d2c099dc) hwcSLIReadEnable's entry path calls hwcGetenv
    before its first hwcTrace; in the ENV-ONCE build (539da38f) it does not, and its one hwcGetenv
    call sits only behind a branch; and the evidence folder's MD5SUMS name the files it holds.

Source checks read any fork clone that has both commits (worktrees share one object store) and SKIP
loudly when none does; DLL checks SKIP loudly without mingw's objdump.
"""
import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
EVID = CR / "vcr-kmd/evidence/perf_1220/envonce"
DEPLOYED = CR / "vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll"
NEW_C = EVID / "glide3x_h5_094g_envonce_c_539da38f.dll"
BASE, FIX = "cc72588f044c465415eab924541e126215e2aa75", "7283c457324b2a3c3760d9ec6457283171b0f902"
MINIHWC = "glide3x/h5/minihwc/minihwc.c"
GIT = shutil.which("git")
CC = shutil.which("gcc") or shutil.which("cc")
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")


def _clone():
    if GIT is None:
        return None
    for cr in (CR, MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if not (c / ".git").exists():
                continue
            ok = all(subprocess.run([GIT, "-C", str(c), "cat-file", "-e", f"{h}^{{commit}}"],
                                    capture_output=True).returncode == 0 for h in (BASE, FIX))
            if ok:
                return c
    return None


CLONE = _clone()


def show(rev, path=MINIHWC):
    if CLONE is None:
        pytest.skip(f"no retro3dfx-glide clone under voodoo-cleanroom/build/ has {BASE[:8]} and "
                    f"{FIX[:8]} - ENV-ONCE's source was NOT checked")
    r = subprocess.run([GIT, "-C", str(CLONE), "show", f"{rev}:{path}"], capture_output=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.decode("latin-1")


def body(src, head):
    i = src.index(head)
    j = src.index("\n}\n", i)
    return src[i:j]


def test_the_toggles_read_the_switch_through_a_once_helper_and_the_old_code_did_not():
    old, new = show(BASE), show(FIX)
    for fn in ("void hwcSLIReadEnable(hwcBoardInfo *bInfo)", "void hwcSLIReadDisable(hwcBoardInfo *bInfo)"):
        assert 'GETENV("FX_GLIDE_A0_READ_ABORT")' in body(old, fn), f"{fn} at {BASE[:8]} (the old-buggy read)"
        b = body(new, fn)
        assert "GETENV" not in b and "hwcGetenv" not in b, fn
        assert "const FxBool readAbort = hwcSliReadAbort();" in b, fn
    assert new.count('GETENV("FX_GLIDE_A0_READ_ABORT")') == 1
    helper = body(new, "hwcSliReadAbort(void)\n{")
    assert "if (hwcSliReadAbortState < 0)" in helper and 'GETENV("FX_GLIDE_A0_READ_ABORT")' in helper
    assert "static int hwcSliReadAbortState = -1;" in new
    assert new.index("hwcSliReadAbort(void)") < new.index("void hwcSLIReadEnable(hwcBoardInfo *bInfo)")


def test_the_commit_changes_that_and_nothing_else():
    show(FIX)                                                     # skips without a clone
    names = subprocess.run([GIT, "-C", str(CLONE), "diff", "--name-only", BASE, FIX],
                           capture_output=True, text=True).stdout.split()
    assert names == [MINIHWC]
    diff = subprocess.run([GIT, "-C", str(CLONE), "diff", "-U0", BASE, FIX], capture_output=True,
                          text=True).stdout
    removed = [l for l in diff.splitlines() if l.startswith("-") and not l.startswith("---")]
    assert removed == ['-  const char *readAbort = GETENV("FX_GLIDE_A0_READ_ABORT");'] * 2, removed


def test_the_true_helper_asks_the_environment_once_and_answers_what_it_said():
    if CC is None:
        pytest.skip("no host C compiler - the helper was NOT run")
    new = show(FIX)
    i = new.index("static int hwcSliReadAbortState = -1;")
    j = new.index("\n}\n", new.index("hwcSliReadAbort(void)")) + 3
    helper = new[i:j]
    harness = r"""
#include <stdio.h>
#include <string.h>
typedef int FxBool;
#define FXTRUE 1
#define FXFALSE 0
static int calls; static const char *answer;
static const char *fake_getenv(const char *n) { calls++; return strcmp(n, "FX_GLIDE_A0_READ_ABORT") ? 0 : answer; }
#define GETENV(a) fake_getenv(a)
""" + helper + r"""
int main(int argc, char **argv) {
  int i, r = 0;
  answer = argc > 1 ? "1" : 0;
  for (i = 0; i < 1000; i++) r |= hwcSliReadAbort() << (i ? 1 : 0);
  printf("%d %d\n", calls, hwcSliReadAbort());
  return 0;
}
"""
    with tempfile.TemporaryDirectory() as d:
        c, exe = Path(d) / "h.c", Path(d) / "h"
        c.write_text(harness)
        r = subprocess.run([CC, "-O2", "-Wall", "-o", str(exe), str(c)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        unset = subprocess.run([str(exe)], capture_output=True, text=True).stdout.split()
        setv = subprocess.run([str(exe), "set"], capture_output=True, text=True).stdout.split()
    assert unset == ["1", "0"], unset
    assert setv == ["1", "1"], setv


def _disasm(dll, fn):
    if OBJDUMP is None:
        pytest.skip("i686-w64-mingw32-objdump absent - the built DLLs were NOT checked")
    if not dll.exists():
        pytest.skip(f"{dll} absent - NOT checked")
    out = subprocess.run([OBJDUMP, "-d", "--no-show-raw-insn", str(dll)], capture_output=True,
                         text=True).stdout
    m = re.search(rf"^[0-9a-f]+ <{re.escape(fn)}>:\n(.*?)(?=^[0-9a-f]+ <|\Z)", out, re.S | re.M)
    assert m, f"{fn} not in {dll.name}"
    return [l for l in m.group(1).splitlines() if l.strip()]


def _entry_path(lines):
    """the straight-line code from the entry to the first hwcTrace call"""
    out = []
    for l in lines:
        out.append(l)
        if "call" in l and "<_hwcTrace>" in l:
            return out
    return out


def test_the_built_toggle_asks_the_registry_only_on_first_use_and_the_deployed_one_every_time():
    for fn in ("_hwcSLIReadEnable", "_hwcSLIReadDisable"):
        old = _entry_path(_disasm(DEPLOYED, fn))
        assert any("<_hwcGetenv>" in l for l in old), f"d2c099dc {fn}: the old per-call read is gone?"
        lines = _disasm(NEW_C, fn)
        new = _entry_path(lines)
        assert not any("<_hwcGetenv>" in l for l in new), f"539da38f {fn} still asks on every call"
        calls = [i for i, l in enumerate(lines) if "<_hwcGetenv>" in l]
        assert len(calls) == 1, f"{fn}: {len(calls)} hwcGetenv calls"
        # the one call is reached only through the sign test on the cached state
        assert any(re.search(r"\bjs\b", l) for l in new), f"{fn}: no branch on the cached state"


def test_the_evidence_folder_holds_what_its_md5sums_say():
    sums = EVID / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1220/envonce/MD5SUMS absent - NOT checked")
    for line in sums.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        md5, name = line.split(None, 1)
        p = EVID / name.strip()
        if not p.exists():
            continue                                   # a DLL is untracked: not in a plain clone
        assert hashlib.md5(p.read_bytes()).hexdigest() == md5, name
        if name.strip().endswith(".dll"):
            assert md5[:8] in name, f"{name}: its name does not carry its md5"
