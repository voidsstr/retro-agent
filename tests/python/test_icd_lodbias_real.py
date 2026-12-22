"""voodoo-cleanroom ICD 0.1.106-quality, I4 (fork retro3dfx-gl, branch retro3dfx-0106-quality): the
texture LOD bias every TMU ends up with - run through the REAL setup code, on a Voodoo 3 and a
Voodoo 5.

I4 gives every TMU the bias of the GL unit whose texture it samples, by one rule (fxlodbias.h):
the application's own GL_TEXTURE_LOD_BIAS_EXT on that unit, else a non-zero forced bias
(FX_LOD_BIAS, RETROGL_AA_LOD_BIAS under AA), else the bias the board's Glide opened the TMU with.
The review of the first build (fork de2357b) found rule 3 wrong off the Voodoo 4/5: it was h5's
0.5 on every board, written after every shadow reset - while the Voodoo 2 and 3 Glides (cvg, h3)
open every TMU at 0.0 and write the bias raw. So in the DEFAULT configuration a Voodoo 2/3 got
half a mip level of blur that 0.1.104 never gave it. Fork 455aae9 makes rule 3 the board's own
open-time bias (0.5 on a Voodoo 4/5, 0.0 elsewhere) and reads the shadow's reset fill as that
value until the context has written a bias, so a context that asks for none writes none.

This test extracts VERBATIM from the fork, at each commit - fxsetup.c's fxShadow, fxSetupShadowReset,
fxForcedLodBias, fxSetupLodBias, fxSetupSingleTMU_NoLock and fxSetupDoubleTMU_NoLock; fxddtex.c's
fxDDTexEnv; fxapi.c's fxMesaCurrentCtx and fxMesaMakeCurrent; fxlodbias.h - builds
tests/native/harness/icd_lodbias_real.c over a model of Glide's bias registers (the board open,
grTexLodBiasValue, grGlideGetState/SetState), and runs six scenarios on each board:
  1 the default configuration, 2 an application bias on one unit, 3 a forced FX_LOD_BIAS with the
  application's own on top, 4 anti-aliasing's forced bias, 5 two contexts through the exported
  fxMesa API (fxMesaMakeCurrent saves one's registers and restores the other's), 6 random streams.
  NEW 0.1.106-quality after the review (455aae9): every check passes on both boards, and the
       default configuration sends the SAME Glide calls as 0.1.104 - no grTexLodBiasValue at all.
  PRE 0.1.106-quality as first built (de2357b): fails exactly the review's finding - on the
       Voodoo 3 the default configuration's TMUs hold 0.5, not the 0.0 its Glide opened them with;
       on the Voodoo 5 it writes the 0.5 already there (no TMU wrong, but not 0.1.104's calls).
  OLD 0.1.104 (372aa8a): the default configuration right (no write), the I4 defects everywhere a
       bias is asked for.
And two mutants of NEW's own text are built and must fail: the reset fill read as the open-time
bias even after the context wrote one (scenario 5: a restored bias is never put back), and
h5's 0.5 as every board's open-time bias (scenario 2 on the Voodoo 3).
Skips loudly without a fork clone holding the three commits, or without a host C compiler.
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
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_lodbias_real.c"
NEW = "455aae9b8db9f2c32cb265d460ce8a0df6c9c84e"     # I4 (review)
PRE = "de2357bb35d3d353fd3873182205aec6b80560eb"     # 0.1.106-quality as first built
OLD = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"     # retro3dfx-0104, ICD 0.1.104
G = "src/mesa/drivers/glide/"
SETUP, DDTEX, API, DD, LODBIAS = (G + "fxsetup.c", G + "fxddtex.c", G + "fxapi.c", G + "fxdd.c",
                                  G + "fxlodbias.h")
SCENARIOS = range(1, 7)
BOARDS = ("v3", "v5")
DEFAULT_TMUS = "default configuration: every TMU keeps the board's open-time bias"
DEFAULT_WRITES = "default configuration: no grTexLodBiasValue at all, as 0.1.104"
# what OLD (0.1.104) gets wrong, per scenario - the same on both boards
OLD_WRONG = {
    2: ("a bias on unit 0: multitexture - each TMU its own unit's",
        "a bias on unit 0: a TMU given back to an unbiased unit gets the open-time bias",
        "a bias on unit 0: the split path, both TMUs, both ways",
        "biases on both units: every setup path"),
    3: ("a forced bias: every TMU of every path gets it",
        "a forced bias: the application's own bias wins on its unit"),
    4: ("anti-aliasing: the AA LOD bias on every TMU of every path",),
    5: ("two contexts: A, back, gives a TMU its unbiased unit's open-time bias again",),
    6: ("random streams: every TMU holds its unit's bias after every setup",),
}
# what PRE (de2357b) gets wrong: the review's finding, per board
PRE_WRONG = {
    ("v3", 1): (DEFAULT_TMUS, DEFAULT_WRITES),
    # (with a bias on BOTH units no TMU falls back to rule 3, so PRE is right there)
    ("v3", 2): ("a bias on unit 0: multitexture - each TMU its own unit's",
                "a bias on unit 0: a TMU given back to an unbiased unit gets the open-time bias",
                "a bias on unit 0: the split path, both TMUs, both ways"),
    ("v3", 5): ("two contexts: B, which set nothing, keeps the open-time bias",
                "two contexts: B writes no bias",
                "two contexts: A, back, gives a TMU its unbiased unit's open-time bias again"),
    ("v3", 6): ("random streams: every TMU holds its unit's bias after every setup",),
    ("v5", 1): (DEFAULT_WRITES,),
    ("v5", 5): ("two contexts: B writes no bias",),
}


def _clone():
    if shutil.which("git") is None:
        pytest.skip("no git - the I4 real-setup LOD bias test did NOT run")
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if (c / ".git").exists() and all(fss.has_ref(c, r) for r in (NEW, PRE, OLD)):
                return c
    pytest.skip(f"no retro3dfx-gl clone holds {NEW[:8]}, {PRE[:8]} (ICD 0.1.106-quality I4) and "
                f"{OLD[:8]} - the real-setup LOD bias test did NOT run")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the I4 real-setup LOD bias test did NOT run")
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


def _extract(c, ref):
    """(fxlodbias.h text or None, the extract) at `ref`"""
    setup, ddtex, api = (fss.show(c, ref, p) for p in (SETUP, DDTEX, API))
    try:
        lodbias = fss.show(c, ref, LODBIAS)
    except FileNotFoundError:
        lodbias = None
    cur = re.search(r"(?m)^static fxMesaContext fxMesaCurrentCtx = NULL;$", api)
    assert cur, "fxapi.c: fxMesaCurrentCtx not found"
    names = ["fxSetupShadowReset", "fxForcedLodBias"]
    names += ["fxSetupLodBias"] if lodbias is not None else []
    names += ["fxSetupSingleTMU_NoLock", "fxSetupDoubleTMU_NoLock"]
    parts = ['#include "fxlodbias.h"'] if lodbias is not None else []
    parts += [_shadow_decl(setup)] + [_func(setup, n) for n in names]
    parts += [_func(ddtex, "fxDDTexEnv"), cur.group(0), _func(api, "fxMesaMakeCurrent")]
    return lodbias, "\n\n".join(parts) + "\n"


def _build(tmp, tag, lodbias, extract):
    d = tmp / tag
    d.mkdir()
    if lodbias is not None:
        (d / "fxlodbias.h").write_text(lodbias)
    (d / "lodbias_extract.inc").write_text(extract)
    exe = d / "h"
    unit_args = "1" if "GLuint unit0, GLuint unit1" in extract else "0"
    r = subprocess.run([_cc(), "-O0", "-std=gnu99", "-w", f"-DHAVE_UNIT_ARGS={unit_args}", "-I", str(d),
                        str(HARNESS), "-o", str(exe), "-lm"], capture_output=True, text=True)
    assert r.returncode == 0, f"{tag}: the harness did not build:\n{r.stderr[-3000:]}"
    return exe


def _scenarios(exe, only=None):
    out = {}
    for board in BOARDS:
        for s in (only or SCENARIOS):
            r = subprocess.run([str(exe), str(s), board], capture_output=True, text=True, timeout=120)
            out[(board, s)] = (r.returncode, r.stdout)
    return out


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    c = _clone()
    tmp = tmp_path_factory.mktemp("lodbias_real")
    return {tag: _scenarios(_build(tmp, tag, *_extract(c, ref)))
            for tag, ref in (("new", NEW), ("pre", PRE), ("old", OLD))}


def _failed(out):
    """the checks a run failed ("FAIL <check> | <why>": a check's name may hold a colon)"""
    return {ln[5:ln.index(" | ")] for ln in out.splitlines() if ln.startswith("FAIL ")}


def _stream(out):
    m = re.search(r"^stream ([0-9a-f]{16}) (\d+)$", out, re.M)
    assert m, out
    return m.group(1), int(m.group(2))


def _writes(out):
    m = re.search(r"^writes (\d+)$", out, re.M)
    assert m, out
    return int(m.group(1))


def test_the_new_rule_takes_each_boards_own_open_time_bias():
    c = _clone()
    body = fss.strip_comments(_func(fss.show(c, NEW, SETUP), "fxSetupLodBias"))
    assert "fxlb_open_bias(fxMesa->type >= GR_SSTTYPE_Voodoo4)" in body
    assert "!fxMesa->lodBiasWritten" in body and "fxMesa->lodBiasWritten = GL_TRUE;" in body
    assert body.index("fxMesa->lodBiasWritten = GL_TRUE;") < body.index("grTexLodBiasValue(tmu, bias);")
    hdr = fss.show(c, NEW, LODBIAS)
    assert re.search(r"#define FXLB_OPEN_NAPALM 0\.5f", hdr) and re.search(r"#define FXLB_OPEN_OTHER  0\.0f", hdr)
    assert "FXLB_GLIDE_DEFAULT" not in hdr
    assert "GLboolean lodBiasWritten;" in fss.show(c, NEW, G + "fxdrv.h")


def test_the_board_open_resets_the_shadow_before_the_state_is_captured():
    """the order the harness models fxMesaCreateContext in: the open, fxSetupShadowReset, then
    fxDDInitFxMesaContext's grGlideGetState - and nothing between them writes a TMU's bias
    (grTexLodBiasValue's only caller is fxSetupLodBias: test_icd_quality_source.py)"""
    c = _clone()
    api = fss.strip_comments(fss.show(c, NEW, API))
    create = api[api.index("fxMesaCreateContext("):]
    create = create[:create.index("\nerrorhandler:")]
    i_open = create.index("grSstWinOpen(")
    i_reset = create.index("fxSetupShadowReset();")
    i_init = create.index("fxDDInitFxMesaContext(")
    assert i_open < i_reset < i_init
    dd = fss.strip_comments(_func(fss.show(c, NEW, DD), "fxDDInitFxMesaContext"))
    assert "grGlideGetState((GrState *) fxMesa->state);" in dd
    mk = fss.strip_comments(_func(api, "fxMesaMakeCurrent"))
    assert mk.index("grGlideSetState(") < mk.index("fxSetupShadowReset();")
    for ref in (NEW, PRE, OLD):
        assert "grTexLodBiasValue" not in fss.strip_comments(fss.show(c, ref, API)), ref


def test_new_source_passes_every_scenario_on_both_boards(runs):
    for key, (rc, out) in runs["new"].items():
        assert rc == 0 and "PASSED: 0 failure(s)" in out, (key, out)


def test_the_default_configuration_sends_0_1_104s_glide_calls_on_both_boards(runs):
    for board in BOARDS:
        new, old = runs["new"][(board, 1)][1], runs["old"][(board, 1)][1]
        assert _writes(new) == 0 and _writes(old) == 0, board
        assert _stream(new) == _stream(old), (board, "the same calls, call for call")


def test_the_first_build_fails_exactly_the_reviews_finding(runs):
    for key, (rc, out) in runs["pre"].items():
        want = set(PRE_WRONG.get(key, ()))
        assert _failed(out) == want, (key, out)
        assert rc == (1 if want else 0), (key, out)
    # in the default configuration it wrote: 0.5 on every board, after each shadow reset
    for board in BOARDS:
        out = runs["pre"][(board, 1)][1]
        assert _writes(out) > 0 and _stream(out) != _stream(runs["old"][(board, 1)][1]), board


def test_0_1_104_is_right_by_default_and_wrong_wherever_a_bias_is_asked_for(runs):
    for key, (rc, out) in runs["old"].items():
        want = set(OLD_WRONG.get(key[1], ()))
        assert _failed(out) == want, (key, out)
        assert rc == (1 if want else 0), (key, out)


@pytest.mark.parametrize("mutant,pattern,replacement,board,scenario,check", [
    ("the reset fill read as the open-time bias after the context wrote one",
     "!fxMesa->lodBiasWritten", "1", "v3", 5,
     "two contexts: A, back, gives a TMU its unbiased unit's open-time bias again"),
    ("h5's 0.5 as every board's open-time bias",
     "fxlb_open_bias(fxMesa->type >= GR_SSTTYPE_Voodoo4)", "fxlb_open_bias(1)", "v3", 2,
     "a bias on unit 0: a TMU given back to an unbiased unit gets the open-time bias"),
])
def test_a_mutant_of_the_new_source_fails(tmp_path, mutant, pattern, replacement, board, scenario, check):
    c = _clone()
    lodbias, extract = _extract(c, NEW)
    assert extract.count(pattern) == 1, mutant
    exe = _build(tmp_path, "mutant", lodbias, extract.replace(pattern, replacement))
    rc, out = _scenarios(exe, only=(scenario,))[(board, scenario)]
    assert rc == 1 and check in _failed(out), (mutant, out)
