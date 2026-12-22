"""voodoo-cleanroom ICD 0.1.106-quality, I5 (fork retro3dfx-gl, branch retro3dfx-0106-quality,
commit 18e4f5d on retro3dfx-0104 372aa8a): the classic combine shadow is dropped wherever a Napalm
combine-EXTENSION call goes out, RETROGL_EXT_SHADOW on or off - run through the REAL wrappers.

fxsetup.c shadows the classic grColorCombine / grAlphaCombine / grTexCombine (0.1.52) and, since
0.1.88, the extension calls (fxstatetex.h, RETROGL_EXT_SHADOW, on by default since 0.1.89). An
extension call changes what the classic shadow describes (grColorCombineExt / grAlphaCombineExt
turn GR_COMBINEEXT_MODE on; a grTex{Alpha,Color}CombineExt pair rewrites the bits grTexCombine set
on its TMU and ORs into the other TMU's mask bit), and up to 0.1.105 the wrappers dropped the
classic shadow only inside `if (fxst_on > 0)`: with RETROGL_EXT_SHADOW=0 a classic call repeating
the last one sent was skipped while the card was in the extended mode (on Napalm: the TMU1-texture
path's TMU0 passthrough after a multitextured setup stayed on the multitexture combine).

This test extracts VERBATIM from fxsetup.c the fxShadow declaration and the six wrappers, builds
tests/native/harness/icd_extshadow_classic_real.c with the fork's own fxstatetex.h, and runs it for:
  new  0.1.106-quality (18e4f5d): every check passes, shadow on and off;
  old  0.1.104 (372aa8a): with the shadow ON every check passes too, and with it OFF the five
       classic-after-extension checks and the random streams fail - the checks see the defect;
and compares the Glide call stream of the two builds with the shadow on (the default): it must be
the same call for call - the fix changes nothing a default configuration sends. With the shadow off
the new build sends MORE calls (the re-issues that were wrongly skipped).
Skips loudly without a fork clone holding both commits, or without a host C compiler.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_extshadow_classic_real.c"
NEW = "18e4f5d30394b24cc3f497a7142ba17cde371d99"     # I5
OLD = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"     # retro3dfx-0104, ICD 0.1.104
SETUP = "src/mesa/drivers/glide/fxsetup.c"
STATETEX = "src/mesa/drivers/glide/fxstatetex.h"
WRAPPERS = ("fx_sh_grTexCombine", "fx_sh_grAlphaCombine", "fx_sh_grColorCombine",
            "fx_sh_grColorCombineExt", "fx_sh_grAlphaCombineExt", "fx_sh_grTexCombineExtPair")
SCENARIOS = (
    "grColorCombine after grColorCombineExt reaches the card",
    "grAlphaCombine after grAlphaCombineExt reaches the card",
    "both classic combines after an alpha extension",
    "TMU0 passthrough after a multitextured setup reaches the card",
    "a pair on one TMU drops the classic shadow of the other",
)
RANDOM = "random streams leave the card as every call unshadowed would"


def _clone():
    if shutil.which("git") is None:
        pytest.skip("no git - the I5 real-wrapper test did NOT run")
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if (c / ".git").exists() and fss.has_ref(c, NEW) and fss.has_ref(c, OLD):
                return c
    pytest.skip(f"no retro3dfx-gl clone holds {NEW[:8]} (ICD 0.1.106-quality I5) and {OLD[:8]} - "
                "the real-wrapper test of the classic combine shadow did NOT run")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the I5 real-wrapper test did NOT run")
    return cc


def _func(src, name):
    """the whole definition of `name` (return type on the line before, or on the same line)"""
    pats = (r"(?m)^(?:static\s+)?[A-Za-z_][\w \t\*]*\n%s\s*\(" % re.escape(name),
            r"(?m)^(?:static\s+)?(?:[A-Za-z_]\w*[ \t]+\**)+%s\s*\(" % re.escape(name))
    for pat in pats:
        for m in re.finditer(pat, src):
            i, depth = m.end(), 1
            while depth:
                depth += {"(": 1, ")": -1}.get(src[i], 0)
                i += 1
            if not src[i:].lstrip().startswith("{"):
                continue
            j = src.index("{", i) + 1
            depth = 1
            while depth:
                depth += {"{": 1, "}": -1}.get(src[j], 0)
                j += 1
            return src[m.start():j]
    raise AssertionError(f"{name}: no definition found")


def _shadow_decl(src):
    m = re.search(r"(?ms)^static struct \{\n.*?^\} fxShadow;", src)
    assert m, "fxsetup.c: the fxShadow declaration was not found"
    return m.group(0)


def _extract(ref):
    c = _clone()
    setup = fss.show(c, ref, SETUP)
    statetex = fss.show(c, ref, STATETEX)
    assert setup and statetex, (ref, "fxsetup.c / fxstatetex.h not readable")
    parts = ['#include "fxstatetex.h"', "fxst_shadow fxst;", "int fxst_on = -1;", _shadow_decl(setup)]
    parts += [_func(setup, w) for w in WRAPPERS]
    return statetex, "\n\n".join(parts) + "\n"


def _run(tmp, tag, ref):
    cc = _cc()
    d = tmp / tag
    d.mkdir()
    statetex, inc = _extract(ref)
    (d / "fxstatetex.h").write_text(statetex)
    (d / "extshadow_extract.inc").write_text(inc)
    exe = d / "h"
    r = subprocess.run([cc, "-O0", "-std=gnu99", "-Wall", "-Wno-unused-function", "-I", str(d),
                        str(HARNESS), "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, f"{tag}: the harness did not build:\n{r.stderr[-3000:]}"
    out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    return out.returncode, out.stdout


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("extshadow")
    return {"new": _run(tmp, "new", NEW), "old": _run(tmp, "old", OLD)}


def _stream(out, mode):
    m = re.search(rf"^stream {mode} ([0-9a-f]{{16}}) (\d+)$", out, re.M)
    assert m, out
    return m.group(1), int(m.group(2))


def test_the_wrappers_extracted_are_the_ones_the_fix_changed():
    c = _clone()
    new, old = fss.show(c, NEW, SETUP), fss.show(c, OLD, SETUP)
    for w in ("fx_sh_grColorCombineExt", "fx_sh_grAlphaCombineExt", "fx_sh_grTexCombineExtPair"):
        fn_new, fn_old = _func(new, w), _func(old, w)
        assert fn_new != fn_old, w
        # 0.1.104: the drop lived inside the RETROGL_EXT_SHADOW block; 0.1.106: after it
        block_old = fn_old[fn_old.index("if (fxst_on > 0) {"):]
        block_old = block_old[:block_old.index("\n   }\n")]
        assert "memset(&fxShadow" in block_old, (w, "0.1.104 dropped the classic shadow only when on")
        block_new = fn_new[fn_new.index("if (fxst_on > 0) {"):]
        block_new = block_new[:block_new.index("\n   }\n")]
        assert "memset(&fxShadow" not in block_new, w
        tail = fn_new[fn_new.index(block_new) + len(block_new):]
        assert tail.index("memset(&fxShadow") < tail.index("fxMesa->Glide."), w
    for w in ("fx_sh_grTexCombine", "fx_sh_grAlphaCombine", "fx_sh_grColorCombine"):
        assert _func(new, w) == _func(old, w), (w, "the classic wrappers are unchanged")


def test_new_source_passes_every_check_shadow_on_and_off(runs):
    rc, out = runs["new"]
    assert rc == 0 and "PASSED: 0 failure(s)" in out, out
    for tag in ("shadow on", "shadow off"):
        for s in SCENARIOS:
            assert f"ok {tag}: {s}" in out, (tag, s, out)
    assert f"ok on: {RANDOM}" in out and f"ok off: {RANDOM}" in out, out


def test_old_source_fails_exactly_the_shadow_off_checks(runs):
    rc, out = runs["old"]
    assert rc == 1, out
    for s in SCENARIOS:
        assert f"ok shadow on: {s}" in out, ("0.1.104 with the shadow on was right", s, out)
        assert f"FAIL shadow off: {s}" in out, ("0.1.104 with the shadow off skipped it", s, out)
    assert f"ok on: {RANDOM}" in out, out
    assert f"FAIL off: {RANDOM}" in out, out


def test_default_configuration_sends_the_same_glide_calls(runs):
    """RETROGL_EXT_SHADOW on (the default): 0.1.104 and 0.1.106 send the same stream, call for call"""
    h_new, n_new = _stream(runs["new"][1], "on")
    h_old, n_old = _stream(runs["old"][1], "on")
    assert (h_new, n_new) == (h_old, n_old)


def test_shadow_off_the_new_build_resends_what_0_1_104_skipped(runs):
    h_new, n_new = _stream(runs["new"][1], "off")
    h_old, n_old = _stream(runs["old"][1], "off")
    assert h_new != h_old and n_new > n_old, (n_new, n_old)
