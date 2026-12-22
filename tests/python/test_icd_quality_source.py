"""voodoo-cleanroom ICD 0.1.106-quality candidate (fork voidsstr/retro3dfx-gl, branch
retro3dfx-0106-quality on retro3dfx-0104 372aa8a; clean-room lane, 2026-12-22): the source and
the DLL.

The candidate is five fixes, a build tag, one comment-only follow-up and the adversarial review's
I4 finding, one commit each:

  18e4f5d I5    fxsetup.c: the classic combine shadows are dropped wherever an Ext combine call
                goes out, RETROGL_EXT_SHADOW on or off (harness: test_icd_extshadow_classic_real.py)
  2e8d051 I8    fxddtex.c: FX_TRACE_TEX read once (fx_trace_tex) - fxDDTexImage2D called getenv
                at every glTexImage2D, twice for an unsupported format
  aad56e2 I10   fxwgl.c: the subclassed window is remembered and its procedure given back on IT
                (harness: test_icd_unsubclass_real.py)
  4ee3ce5 FXT1  fxddtex.c + main/texcompress_fxt1.c: every FXT1 texel fetch hands fxt1_decode_1
                the block-rounded row width (harness: test_icd_fxt1_fetch_real.py)
  48e89ad I4    fxddtex.c, fxdrv.h, fxlodbias.h (new), fxsetup.c, fxsetup.h: one LOD-bias rule
                for every TMU setup, per GL unit - the application's own bias wins
                (rule: tests/native/test_icd_lodbias_rule.c on the pin fxlodbias_pin.h)
  aeb95f4       fxdd.c: the build tag "[voodoo-cleanroom 0.1.106-quality]" - the DLL's source
  de2357b I4    fxsetup.c: the two TMU-setup signatures' comments moved inside the parameter
                lists (other source checks find a definition as ')' then '{'). Comments only,
                on the same lines: the same C tokens and line count as aeb95f4 (checked below),
                and fxsetup.o was byte-identical, so the DLL built from aeb95f4 is this commit's
  455aae9 I4    fxdrv.h, fxlodbias.h, fxsetup.c (the review): rule 3 - no bias asked for - is the
                bias the TMU's OWN board's Glide opened it with (fxlb_open_bias: 0.5 on the h5
                Voodoo 4/5, 0.0 on cvg/h3, whose gsst.c opens every TMU at 0.0F), and the shadow's
                reset fill counts as that bias until the context has written one (lodBiasWritten):
                the default configuration sends no grTexLodBiasValue, as 0.1.104. The first build
                (aeb95f4, DLL 9d55b460, removed) wrote 0.5 after every shadow reset - on a V2/V3 a
                half-mip-blurrier texture. True-code harness: test_icd_lodbias_real.py. The DLL
                (7cc87709) is built from this commit.

This file checks what the harnesses cannot:

* the commits change what they say and nothing else (no binary, no other file), and the
  follow-up changes no C token and no line number;
* I8: fxDDTexImage2D reads no environment any more, and EVERY getenv the ICD's own code
  (src/mesa/drivers/glide) makes sits in a function that runs once (load, context creation or
  destruction, pixel-format choice, process exit, a RETROGL_PROF profile) or behind a read-once
  guard, which is pinned per function - the list is exact, so a new getenv fails here;
* I4: no TMU's bias is written anywhere but fxSetupLodBias, which both single-TMU branches and
  both double-TMU TMUs call after their grTexMipMapMode with the GL unit they sample (the double
  path's tObj0 is unit 1's); fxDDTexEnv only marks the unit; the bias is shadowed per TMU and the
  shadow is dropped by fxSetupShadowReset's 0xff fill;
* I7: every line the ICD writes to C:\\retrogl.log (rgl_log, rgl_log_x, rgl_log_list) is listed
  per function, and the ones a running game can reach are pinned behind their gates (first time
  only, the first N, every 256th, failure only, FX_PROFILE every 100 frames); rgl_sync and
  rgl_sync_x return at once unless RETROGL_SYNCTRACE is set. With the defaults no line is
  written per frame - which is why I7 changed no code;
* "independent triangles are culled twice": the ICD culls only under RETROGL_CULL (off unless
  set, read once), and neither fxcull.h nor fxtris.c changed - the second test is the h5
  Glide's (its software _grTriCull, then the chip's cull bit in the strip header), see the
  evidence README;
* the DLL (7cc87709, built from 455aae9) carries the tag and the new log line, imports exactly
  what 0.1.104's DLL imports, and holds no SSE2 instruction anywhere (.124's Athlon XP: SSE1 +
  3DNow! only).

The scanner that attributes a call to its function is itself tested first, on a snippet with
every shape it must get right. Source checks read the commits from any fork clone that has them
(worktrees share one object store) and SKIP loudly when none does; the DLL checks SKIP loudly
without the DLL (never committed) or the mingw binutils.
"""
import collections
import functools
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
from fork_source_support import strip_comments  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
NATIVE = ROOT / "tests" / "native"
GLIDE = "src/mesa/drivers/glide"
FXT1C = "src/mesa/main/texcompress_fxt1.c"
BASE = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"      # retro3dfx-0104: ICD 0.1.104's build tag
I5 = "18e4f5d30394b24cc3f497a7142ba17cde371d99"
I8 = "2e8d051f6c85484604356a19434326a23b3d86a7"
I10 = "aad56e2d2d354ea50795823618edb1ca2055ce54"
FXT1 = "4ee3ce5068a7061717eb1b2d45d4fe9742013a21"
I4 = "48e89ad7be41737cc9b3a1a749279f7a3b0d4f57"
STAMP = "aeb95f4776982fd7fc6001ea081c563b454aeff5"     # the build tag: the first build's source
TIDY = "de2357bb35d3d353fd3873182205aec6b80560eb"      # comments moved
I4R = "455aae9b8db9f2c32cb265d460ce8a0df6c9c84e"       # the review's I4 finding: the branch head
SRC = I4R                                              # the source the DLL (7cc87709) is built from
BRANCH = "retro3dfx-0106-quality"
EVID = CR / "vcr-kmd/evidence/perf_1222/icd0106q"
DLL = EVID / "opengl32_retail_v0.1.106-quality_7cc87709.dll"
DLL104 = CR / "vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll"
GIT = shutil.which("git")
MOBJDUMP = shutil.which("i686-w64-mingw32-objdump")
MNM = shutil.which("i686-w64-mingw32-nm")


# ---- the commits ------------------------------------------------------------------------------

def _git(c, *args):
    r = subprocess.run([GIT, "-C", str(c), *args], capture_output=True)
    return r.returncode, r.stdout.decode("latin-1")


def _clones():
    out, seen = [], set()
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if (c / ".git").exists() and c.resolve() not in seen:
                seen.add(c.resolve())
                out.append(c)
        # the candidate's own worktree lives one level down (build/cand-quality/build/...)
        for c in sorted(b.glob("cand-*/build/retro3dfx-gl")):
            if (c / ".git").exists() and c.resolve() not in seen:
                seen.add(c.resolve())
                out.append(c)
    return out


@functools.lru_cache(maxsize=None)
def _clone():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in (BASE, I5, I8, I10, FXT1, I4, STAMP, TIDY, I4R)):
            return c
    return None


def _need():
    c = _clone()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{BASE[:8]}..{I4R[:8]} (branch {BRANCH}) - the ICD 0.1.106-quality "
                    "source checks did NOT run")
    return c


@functools.lru_cache(maxsize=None)
def _src(ref, path):
    return fss.show(_need(), ref, path)


def _norm(text):
    return re.sub(r"\s+", " ", text).strip()


def _changed(c, a, b):
    rc, out = _git(c, "diff", "--name-only", a, b)
    assert rc == 0, f"git diff {a[:8]} {b[:8]}"
    return set(out.split())


def _parent(c, ref):
    rc, out = _git(c, "rev-parse", ref + "^")
    assert rc == 0
    return out.strip()


@functools.lru_cache(maxsize=None)
def _driver_files(ref):
    rc, out = _git(_need(), "ls-tree", "--name-only", ref, GLIDE + "/")
    assert rc == 0
    return tuple(p for p in out.split() if p.endswith((".c", ".h")))


def test_the_commits_change_what_they_say_and_nothing_else():
    c = _need()
    assert [_parent(c, r) for r in (I5, I8, I10, FXT1, I4, STAMP)] == [BASE, I5, I8, I10, FXT1, I4]
    g = lambda *n: {f"{GLIDE}/{x}" for x in n}                       # noqa: E731
    assert _changed(c, BASE, I5) == g("fxsetup.c")
    assert _changed(c, I5, I8) == g("fxddtex.c")
    assert _changed(c, I8, I10) == g("fxwgl.c")
    assert _changed(c, I10, FXT1) == g("fxddtex.c") | {FXT1C}
    assert _changed(c, FXT1, I4) == g("fxddtex.c", "fxdrv.h", "fxlodbias.h", "fxsetup.c",
                                      "fxsetup.h")
    assert _changed(c, I4, STAMP) == g("fxdd.c")
    rc, d = _git(c, "diff", "-U0", I4, STAMP, "--", f"{GLIDE}/fxdd.c")
    lines = [ln for ln in d.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
    assert lines == ['-static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.104]";',
                     '+static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.106-quality]";']
    # no binary: every changed path is C source
    assert all(p.endswith((".c", ".h")) for p in _changed(c, BASE, TIDY))
    # the follow-up: one file, the same C tokens and the same line count as the built source,
    # so the same code and the same __LINE__ values - the DLL built from STAMP is TIDY's
    assert _parent(c, TIDY) == STAMP
    assert _changed(c, STAMP, TIDY) == g("fxsetup.c")
    built, head = _src(STAMP, f"{GLIDE}/fxsetup.c"), _src(TIDY, f"{GLIDE}/fxsetup.c")
    assert built != head
    assert _tokens(head) == _tokens(built)
    assert head.count("\n") == built.count("\n")
    # the review's I4 finding: the LOD-bias rule and the per-context flag it needs, nothing else
    assert _parent(c, I4R) == TIDY
    assert _changed(c, TIDY, I4R) == g("fxdrv.h", "fxlodbias.h", "fxsetup.c")
    assert all(p.endswith((".c", ".h")) for p in _changed(c, BASE, I4R))


def _tokens(text):
    """C tokens with comments gone, literals kept whole"""
    return re.findall(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|\w+|[^\w\s]',
                      strip_comments(text))


# ---- a function-attributing scanner -------------------------------------------------------------

LITERAL = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')


def _code(text):
    """Comments, preprocessor lines and the insides of string and character literals blanked,
    offsets kept: what is left is code whose braces and parentheses balance. A directive's
    continuation lines are found in the ORIGINAL text: a comment inside a multi-line macro
    (fxsetup.h's TEXENV_SETUP_ARG_A) carries backslashes that blanking would take away."""
    lines, directive, cont = text.split("\n"), [], False
    for ln in lines:
        d = cont or ln.lstrip().startswith("#")
        directive.append(d)
        cont = d and ln.rstrip().endswith("\\")
    t = strip_comments(text)
    t = LITERAL.sub(lambda m: m.group(0)[0] + " " * (len(m.group(0)) - 2) + m.group(0)[-1], t)
    return "\n".join(" " * len(ln) if d else ln for ln, d in zip(t.split("\n"), directive))


def _functions(code):
    """[(name, open, close)] for every top-level { } block; name None for a block that is not a
    function body (an initialiser, a struct). Unbalanced braces fail."""
    out, depth, seg, opened, name = [], 0, 0, 0, None
    for i, ch in enumerate(code):
        if ch == "{":
            if depth == 0:
                opened, name = i, None
                s = code[seg:i].rstrip()
                if s.endswith(")"):
                    d, j = 0, len(s) - 1
                    while j >= 0:
                        d += {")": 1, "(": -1}.get(s[j], 0)
                        if d == 0:
                            break
                        j -= 1
                    m = re.search(r"([A-Za-z_]\w*)\s*$", s[:j])
                    name = m.group(1) if m else None
            depth += 1
        elif ch == "}":
            depth -= 1
            assert depth >= 0, "unbalanced }"
            if depth == 0:
                out.append((name, opened, i + 1))
                seg = i + 1
        elif ch == ";" and depth == 0:
            seg = i + 1
    assert depth == 0, "unbalanced {"
    return out


DECL = re.compile(r"\b(?:void|int|char|float|extern)\s*\**\s*$")


def _sites(text, call, lead=r"(?<![\w>.])"):
    """Counter{function: n} of the calls `call` (a regex of names) makes inside function bodies;
    a declaration (`extern void rgl_log_x(...)`, a prototype) is not a call. `lead` is what may
    precede the name: by default not a member (`->name(`), which `(?<=->)` asks for instead."""
    code = _code(text)
    funcs = [f for f in _functions(code) if f[0]]
    n = collections.Counter()
    for m in re.finditer(lead + r"(?:" + call + r")\s*\(", code):
        if DECL.search(code[max(0, m.start() - 40):m.start()]):
            continue
        owner = [f for f, a, b in funcs if a < m.start() < b]
        if owner:
            n[owner[0]] += 1
    return n


def _body(text, name):
    """A function's body ({...}), comments blanked, strings kept."""
    code = _code(text)
    hits = [(a, b) for f, a, b in _functions(code) if f == name]
    assert len(hits) == 1, f"{len(hits)} definitions of {name}"
    a, b = hits[0]
    return strip_comments(text)[a:b]


def _block_end(text, brace):
    depth = 0
    for i in range(brace, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    raise AssertionError("unbalanced braces")


def _if_region(nbody, cond):
    """(start, end) of what `if (<cond>)` controls in a whitespace-normalised body: its { } block
    or its one statement."""
    m = re.search(r"\bif \(" + re.escape(cond) + r"\) ?", nbody)
    assert m, f"no `if ({cond})`"
    j = m.end()
    if nbody[j] == "{":
        return j, _block_end(nbody, j)
    d = 0
    for k in range(j, len(nbody)):
        d += {"(": 1, ")": -1}.get(nbody[k], 0)
        if nbody[k] == ";" and d == 0:
            return j, k + 1
    raise AssertionError("statement never ends")


LOG = r"rgl_log|rgl_log_x|rgl_log_list"
ENV = r"getenv|_mesa_getenv|env_check"


def test_the_scanner_attributes_calls_to_their_function():
    snippet = (
        '#define TRACE(x) { rgl_log("macro {"); }\n'
        'static const int tbl[] = { 1, 2 };\n'
        'extern void rgl_log_x(const char *fmt, ...);\n'
        'static void __attribute__((unused))\nhelper(void (*cb)(int), int k)\n{\n'
        '   if (k) { rgl_log("a {"); }\n   /* rgl_log("comment"); */\n'
        "   char c = '{';\n   rgl_log_x(\"b\");\n}\n"
        'DRV BOOL APIENTRY DrvThing(HDC hdc)\n{\n   if (!ok(hdc))\n      rgl_log("c");\n'
        '   return getenv("X") != NULL;\n}\n'
        'int other(void)\n{\n   extern void rgl_log_x(const char *, ...);\n   return 0;\n}\n')
    assert _sites(snippet, LOG) == {"helper": 2, "DrvThing": 1}
    assert _sites(snippet, ENV) == {"DrvThing": 1}
    assert [f for f, _, _ in _functions(_code(snippet))] == [None, "helper", "DrvThing", "other"]
    body = _norm(_code(_body(snippet, "DrvThing")))
    a, b = _if_region(body, "!ok(hdc)")
    assert body[a:b].startswith("rgl_log(") and body[a:b].endswith(";")
    with pytest.raises(AssertionError):
        _functions("void f(void) { {")


# ---- I8: every getenv in the ICD's own code ---------------------------------------------------

# (file, function): getenv/_mesa_getenv/env_check calls at the candidate. INIT = runs once per
# load, context or process (or only under RETROGL_PROF); the rest are read-once, pinned below.
ENV_INIT = {
    ("fxapi.c", "fxBestRefresh"): 3, ("fxapi.c", "fxCloseHardware"): 1,
    ("fxapi.c", "fxMesaCreateContext"): 17, ("fxapi.c", "fxMesaDestroyContext"): 1,
    ("fxapi.c", "fxQueryHardware"): 2, ("fxdd.c", "fxDDInitExtensions"): 5,
    ("fxdd.c", "fxDDInitFxMesaContext"): 1,
    ("fxg.c", "fake_grGetRegistryOrEnvironmentStringExt"): 1,  # Glide's env query, below
    ("fxglidew.c", "FX_grSstQueryHardware"): 1, ("fxprof.c", "fxProfStart"): 3,
    ("fxwgl.c", "env_check"): 1, ("fxwgl.c", "wglCreateContext"): 3,
    ("fxwindow.c", "fxWinLog"): 1, ("fxwindow.c", "fxWinOpen"): 2,
}
ENV_ONCE = {
    ("fxapi.c", "fxMesaSwapBuffers"): 1, ("fxddtex.c", "fxDDTexSubImage2D"): 1,
    ("fxddtex.c", "fx_trace_tex"): 1, ("fxsetup.c", "fxColor16Switch"): 1,
    ("fxsetup.c", "fxDoom3ReadSwitches"): 15, ("fxsetup.c", "fxForcedLodBias"): 1,
    ("fxsetup.c", "fxSetupShadowReset"): 2, ("fxsetup.c", "fxst_env_is_1"): 1,
    ("fxtexman.c", "fxPartialRowExt"): 1, ("fxwgl.c", "fx_glSelectTextureSGIS"): 1,
    ("fxrlog.h", "rgl_sync_level"): 1, ("fxrlog.h", "rgl_sync"): 1,
}


def _scan(ref, call):
    n = collections.Counter()
    for p in _driver_files(ref):
        for fn, k in _sites(_src(ref, p), call).items():
            n[(p.rsplit("/", 1)[1], fn)] += k
    return n


def test_i8_fx_trace_tex_is_read_once():
    base = _body(_src(BASE, f"{GLIDE}/fxddtex.c"), "fxDDTexImage2D")
    cand = _body(_src(SRC, f"{GLIDE}/fxddtex.c"), "fxDDTexImage2D")
    assert base.count('getenv("FX_TRACE_TEX")') == 2          # 0.1.104: per glTexImage2D
    assert "getenv" not in cand and cand.count("fx_trace_tex()") == 2
    assert _norm(_body(_src(SRC, f"{GLIDE}/fxddtex.c"), "fx_trace_tex")) == _norm(
        '{ static int on = -1; if (on < 0) on = getenv("FX_TRACE_TEX") != NULL; return on; }')


def test_i8_every_getenv_the_icd_makes_is_once_or_read_once():
    cand, base = _scan(SRC, ENV), _scan(BASE, ENV)
    assert dict(cand) == {**ENV_INIT, **ENV_ONCE}, sorted(set(cand.items()) ^ set(
        {**ENV_INIT, **ENV_ONCE}.items()))
    want_base = dict(cand)
    del want_base[("fxddtex.c", "fx_trace_tex")]
    want_base[("fxddtex.c", "fxDDTexImage2D")] = 2
    assert dict(base) == want_base, "0.1.104's getenv sites are not the candidate's plus I8"
    s = lambda p: _src(SRC, f"{GLIDE}/{p}")                       # noqa: E731
    once = {   # the read-once guard each ENV_ONCE function sits behind
        ("fxapi.c", "fxMesaSwapBuffers"):
            'if (fxp_enabled < 0) fxp_enabled = getenv("FX_PROFILE") ? 1 : 0;',
        ("fxddtex.c", "fxDDTexSubImage2D"):
            'static int fullTexSub = -1; if (fullTexSub < 0) fullTexSub = getenv("FX_FULL_TEXSUB") '
            '!= NULL;',
        ("fxddtex.c", "fx_trace_tex"): 'static int on = -1; if (on < 0) on = getenv(',
        ("fxsetup.c", "fxColor16Switch"):
            'if (fxc16_on_cur < 0) fxc16_on_cur = fxc16_switch(getenv("RETROGL_COLOR16"), '
            '&fxc16_known);',
        ("fxsetup.c", "fxDoom3ReadSwitches"):
            '{ if (fxem_mode_cur >= 0) return; fxem_mode_cur = fxem_mode(getenv("RETROGL_EMULATE"),',
        ("fxsetup.c", "fxForcedLodBias"):
            '{ static float lodbias = 1e30f; if (lodbias > 1e29f) { const char *e = '
            'getenv("FX_LOD_BIAS");',
        ("fxtexman.c", "fxPartialRowExt"): 'static int state = -1;',
        ("fxwgl.c", "fx_glSelectTextureSGIS"):
            'static int noClientTex = -1; if (noClientTex < 0) noClientTex = '
            'getenv("FX_SGIS_NO_CLIENTTEX") != NULL;',
        ("fxrlog.h", "rgl_sync_level"):
            '{ static int level = -1; if (level < 0) { const char *e = getenv("RETROGL_SYNCTRACE");',
    }
    for (f, fn), guard in once.items():
        assert _norm(guard) in _norm(_body(s(f), fn)), f"{f} {fn}: its read-once guard is gone"
    # the getenvs of the two shadow-reset functions only inside `if (fxst_on < 0)`, and
    # fxst_env_is_1 called only there; fxPartialRowExt's inside `if (state < 0)`
    for f, fn, cond, k in (("fxsetup.c", "fxSetupShadowReset", "fxst_on < 0", 3),
                           ("fxtexman.c", "fxPartialRowExt", "state < 0", 1)):
        nb = _norm(_code(_body(s(f), fn)))
        a, b = _if_region(nb, cond)
        calls = len(re.findall(r"(?<![\w>.])(?:getenv|fxst_env_is_1)\s*\(", nb))
        assert calls == k and len(re.findall(r"(?<![\w>.])(?:getenv|fxst_env_is_1)\s*\(",
                                             nb[a:b])) == k, (f, fn)
    assert _sites(s("fxsetup.c"), "fxst_env_is_1") == {"fxSetupShadowReset": 1}
    # rgl_sync: no environment read unless RETROGL_SYNCTRACE asked for the sync trace
    rs = _norm(_code(_body(s("fxrlog.h"), "rgl_sync")))
    assert rs.index("if (!rgl_sync_level()) return;") < rs.index("getenv(")
    # the helpers' callers: all init
    assert _sites(s("fxwgl.c"), "env_check") == {"wglCreateContext": 3}
    assert _sites(s("fxwindow.c"), "fxWinLog") == {"fxWinOpen": 17}
    glide_env = collections.Counter()
    for p in _driver_files(SRC):
        if p.endswith(".c"):
            glide_env.update(_sites(_src(SRC, p), "grGetRegistryOrEnvironmentStringExt",
                                    lead=r"(?<=->)"))
    assert dict(glide_env) == {"fxMesaCreateContext": 3}
    # fxp_enabled: -1 until FX_PROFILE is read; nothing else assigns it
    defs = [ln for p in _driver_files(SRC) for ln in strip_comments(_src(SRC, p)).splitlines()
            if re.search(r"\bfxp_enabled\s*=[^=]", ln)]
    assert [_norm(d) for d in defs] == [
        'if (fxp_enabled < 0) fxp_enabled = getenv("FX_PROFILE") ? 1 : 0;',
        "int fxp_enabled = -1;"], defs


# ---- I4: one rule for every TMU ---------------------------------------------------------------

def test_i4_every_tmu_bias_goes_through_the_one_rule():
    skip = ("fxg.c", "fxg.h", "glide3x_dxe.c")     # the trap wrappers and the DOS stubs
    def writes(ref):
        n = collections.Counter()
        for p in _driver_files(ref):
            f = p.rsplit("/", 1)[1]
            if f not in skip:
                for fn, k in _sites(_src(ref, p), "grTexLodBiasValue").items():
                    n[(f, fn)] += k
        return dict(n)
    assert writes(BASE) == {("fxddtex.c", "fxDDTexEnv"): 2,
                            ("fxsetup.c", "fxSetupSingleTMU_NoLock"): 3}
    assert writes(STAMP) == writes(SRC) == {("fxsetup.c", "fxSetupLodBias"): 1}
    # the first build's body: rule 3 was FXLB_GLIDE_DEFAULT (0.5, h5's open value) on every board
    # and the reset fill was always written - the review's I4 finding
    assert _norm(_body(_src(STAMP, f"{GLIDE}/fxsetup.c"), "fxSetupLodBias")) == _norm(
        "{ GLcontext *ctx = fxMesa->glCtx; const int app_set = unit < 2 && "
        "fxMesa->lodBiasSet[unit]; const float bias = fxlb_pick(app_set, app_set ? "
        "ctx->Texture.Unit[unit].LodBias : 0.0f, fxForcedLodBias(fxMesa), (float) "
        "ctx->Const.MaxTextureLodBias); if (tmu < 2 && !fxlb_changed(&fxShadow.sh_lodbias[tmu], "
        "bias)) return; grTexLodBiasValue(tmu, bias); }")
    setup = _src(SRC, f"{GLIDE}/fxsetup.c")
    # 455aae9: rule 3 is the TMU's own board's open-time bias (h5 = Voodoo 4/5: 0.5; cvg, h3: 0.0),
    # and a context that has written no bias reads the reset fill as that bias, so writes none
    assert _norm(_body(setup, "fxSetupLodBias")) == _norm(
        "{ GLcontext *ctx = fxMesa->glCtx; const float open = fxlb_open_bias(fxMesa->type >= "
        "GR_SSTTYPE_Voodoo4); const int app_set = unit < 2 && fxMesa->lodBiasSet[unit]; const "
        "float bias = fxlb_pick(app_set, app_set ? ctx->Texture.Unit[unit].LodBias : 0.0f, "
        "fxForcedLodBias(fxMesa), (float) ctx->Const.MaxTextureLodBias, open); if (tmu < 2 && "
        "!fxlb_changed(&fxShadow.sh_lodbias[tmu], bias, open, !fxMesa->lodBiasWritten)) return; "
        "fxMesa->lodBiasWritten = GL_TRUE; grTexLodBiasValue(tmu, bias); }")
    for fn in ("fxlb_open_bias", "fxlb_pick", "fxlb_changed"):
        assert _sites(setup, fn) == {"fxSetupLodBias": 1}, fn
    # the per-context "has written a bias" flag: declared once, used only by fxSetupLodBias (the
    # context is CALLOC'd, so a new context starts at GL_FALSE: nothing written)
    uses = {p.rsplit("/", 1)[1]: len(re.findall(r"\blodBiasWritten\b", strip_comments(_src(SRC, p))))
            for p in _driver_files(SRC)}
    assert {f: n for f, n in uses.items() if n} == {"fxdrv.h": 1, "fxsetup.c": 2}
    assert re.search(r"^\s*GLboolean lodBiasWritten;", _src(SRC, f"{GLIDE}/fxdrv.h"), re.M)
    assert len(re.findall(r"\blodBiasWritten\b", strip_comments(_body(setup, "fxSetupLodBias")))) == 2
    assert re.search(r"^fxSetupLodBias\(fxMesaContext fxMesa, GrChipID_t tmu, GLuint unit\)",
                     setup, re.M)
    assert _sites(setup, "fxForcedLodBias") == {"fxSetupLodBias": 1}
    # each call right after the TMU's grTexMipMapMode, with the GL unit it samples
    single = _norm(_code(_body(setup, "fxSetupSingleTMU_NoLock")))
    double = _norm(_code(_body(setup, "fxSetupDoubleTMU_NoLock")))
    assert re.findall(r"fxSetupLodBias\([^;]*\);", single) == [
        "fxSetupLodBias(fxMesa, GR_TMU0, unit);", "fxSetupLodBias(fxMesa, GR_TMU1, unit);",
        "fxSetupLodBias(fxMesa, tmu, unit);"]
    assert ("grTexMipMapMode(GR_TMU0, ti->mmMode, ti->LODblend); grTexMipMapMode(GR_TMU1, "
            "ti->mmMode, ti->LODblend); fxSetupLodBias(fxMesa, GR_TMU0, unit); "
            "fxSetupLodBias(fxMesa, GR_TMU1, unit);") in single
    assert "grTexMipMapMode(tmu, ti->mmMode, FXFALSE); fxSetupLodBias(fxMesa, tmu, unit);" in single
    assert re.findall(r"fxSetupLodBias\([^;]*\);", double) == [
        "fxSetupLodBias(fxMesa, tmu0, unit0);", "fxSetupLodBias(fxMesa, tmu1, unit1);"]
    assert "grTexMipMapMode(tmu0, ti0->mmMode, FXFALSE); fxSetupLodBias(fxMesa, tmu0, unit0);" in double
    assert "grTexMipMapMode(tmu1, ti1->mmMode, FXFALSE); fxSetupLodBias(fxMesa, tmu1, unit1);" in double
    # (de2357b put a comment inside each parameter list: the signatures are read without comments)
    bare = strip_comments(setup)
    assert re.search(r"fxSetupSingleTMU_NoLock\(fxMesaContext fxMesa, struct gl_texture_object "
                     r"\*tObj,\s*GLuint unit\s*\)", bare)
    assert re.search(r"fxSetupDoubleTMU_NoLock\(fxMesaContext fxMesa,\s*struct gl_texture_object "
                     r"\*tObj0,\s*struct gl_texture_object \*tObj1,\s*GLuint unit0, GLuint unit1\s*\)",
                     bare)
    # the callers: the single setups pass their unit; the double ones (fxsetup.c and its Napalm
    # copy in fxsetup.h) pass 1, 0 - tObj0 is unit 1's texture, tObj1 unit 0's
    for f, fn in (("fxsetup.c", "fxSetupTextureSingleTMU_NoLock"),
                  ("fxsetup.h", "fxSetupTextureSingleTMUNapalm_NoLock")):
        b = _norm(_code(_body(_src(SRC, f"{GLIDE}/{f}"), fn)))
        assert "struct gl_texture_object *tObj = ctx->Texture.Unit[textureset]._Current;" in b
        assert re.findall(r"fxSetupSingleTMU_NoLock\([^;]*\);", b) == [
            "fxSetupSingleTMU_NoLock(fxMesa, tObj, textureset);"], (f, fn)
    for f, fn in (("fxsetup.c", "fxSetupTextureDoubleTMU_NoLock"),
                  ("fxsetup.h", "fxSetupTextureDoubleTMUNapalm_NoLock")):
        b = _norm(_code(_body(_src(SRC, f"{GLIDE}/{f}"), fn)))
        assert ("struct gl_texture_object *tObj0 = ctx->Texture.Unit[1]._Current; struct "
                "gl_texture_object *tObj1 = ctx->Texture.Unit[0]._Current;") in b
        assert re.findall(r"fxSetupDoubleTMU_NoLock\([^;]*\);", b) == [
            "fxSetupDoubleTMU_NoLock(fxMesa, tObj0, tObj1, 1, 0);"], (f, fn)
    n = collections.Counter()
    for p in _driver_files(SRC):
        n.update(_sites(_src(SRC, p), "fxSetupSingleTMU_NoLock|fxSetupDoubleTMU_NoLock"))
    assert dict(n) == {"fxSetupTextureSingleTMU_NoLock": 1, "fxSetupTextureSingleTMUNapalm_NoLock": 1,
                       "fxSetupTextureDoubleTMU_NoLock": 1, "fxSetupTextureDoubleTMUNapalm_NoLock": 1}
    # fxDDTexEnv marks the current unit (once) and asks for the texture setup; it writes nothing
    env = _norm(_code(_body(_src(SRC, f"{GLIDE}/fxddtex.c"), "fxDDTexEnv")))
    assert ("if (pname == GL_TEXTURE_LOD_BIAS_EXT) { const GLuint u = ctx->Texture.CurrentUnit; "
            "if (u < 2 && !fxMesa->lodBiasSet[u]) { fxMesa->lodBiasSet[u] = GL_TRUE; rgl_log_x(") in env
    assert env.endswith("fxMesa->new_state |= FX_NEW_TEXTURING; }")
    # the per-context flag (the context is CALLOC'd: false until the application sets a bias),
    # the per-TMU shadow inside fxShadow, which the 0xff fill drops
    assert re.search(r"^\s*GLboolean lodBiasSet\[2\];", _src(SRC, f"{GLIDE}/fxdrv.h"), re.M)
    assert re.search(r"fxMesa = \(fxMesaContext\) ?CALLOC_STRUCT\(tfxMesaContext\);",
                     _norm(_code(_body(_src(SRC, f"{GLIDE}/fxapi.c"), "fxMesaCreateContext"))))
    sh = _code(setup)
    st = sh.index("static struct")
    shadow = _norm(sh[st:_block_end(sh, sh.index("{", st))])
    assert "unsigned int sh_lodbias[2];" in shadow
    assert "memset(&fxShadow, 0xff, sizeof(fxShadow));" in _norm(_body(setup, "fxSetupShadowReset"))
    assert '#include "fxlodbias.h"' in setup


def test_i4_the_native_pin_is_the_candidates_header():
    pin = (NATIVE / "fxlodbias_pin.h").read_bytes()
    assert pin == _src(SRC, f"{GLIDE}/fxlodbias.h").encode("latin-1"), (
        "tests/native/fxlodbias_pin.h is not the candidate's fxlodbias.h")
    assert _src(I4, f"{GLIDE}/fxlodbias.h") == _src(STAMP, f"{GLIDE}/fxlodbias.h")
    # the review changed it: one open value for every board (h5's) became one per board
    first, now = (strip_comments(_src(r, f"{GLIDE}/fxlodbias.h")) for r in (STAMP, SRC))
    assert re.search(r"#define FXLB_GLIDE_DEFAULT 0\.5f", first) and "FXLB_GLIDE_DEFAULT" not in now
    assert re.search(r"#define FXLB_OPEN_NAPALM 0\.5f", now) and re.search(r"#define FXLB_OPEN_OTHER\s+0\.0f", now)


# ---- I7: what the ICD writes to C:\retrogl.log ------------------------------------------------

# (file, function): rgl_log/rgl_log_x/rgl_log_list calls. INIT = load, context creation or
# destruction, pixel-format choice, process exit, or RETROGL_PROF only (fxprof.c).
LOG_INIT = {
    ("fxapi.c", "cleangraphics"): 4, ("fxapi.c", "fxBestRefresh"): 1,
    ("fxapi.c", "fxBestResolution"): 2, ("fxapi.c", "fxCloseHardware"): 2,
    ("fxapi.c", "fxMesaCreateBestContext"): 1, ("fxapi.c", "fxMesaCreateContext"): 39,
    ("fxapi.c", "fxMesaDestroyContext"): 16, ("fxapi.c", "fxQueryHardware"): 3,
    ("fxicd.c", "DrvCreateContext"): 1, ("fxicd.c", "DrvSetPixelFormat"): 1,
    ("fxicd.c", "DrvValidateVersion"): 1, ("fxlsplit.c", "fxlsLogTotals"): 1,
    ("fxprof.c", "fxProfStart"): 4, ("fxprof.c", "fxProfStop"): 2, ("fxprof.c", "stk_write"): 3,
    ("fxwgl.c", "DllMain"): 2, ("fxwgl.c", "wglChoosePixelFormat"): 6,
    ("fxwgl.c", "wglCreateContext"): 12, ("fxwgl.c", "wglDeleteContext"): 2,
    ("fxwgl.c", "wglSetPixelFormat"): 4,
    ("fxwgl.c", "rgl_log_x"): 1,          # the wrapper itself: its callers are counted
}
# reachable while a game runs: each call inside the region its gate controls
LOG_GATED = {
    ("fxapi.c", "fxGlideErrorCallback"): [("glbGlideErrors++ < 32", 1)],
    ("fxapi.c", "fxMesaSwapBuffers"): [("fxp_enabled > 0 && ++frames % 100 == 0", 2)],
    ("fxcube.c", "fxcf_mark_stale"): [("fxcf_stale <= 4", 1)],
    ("fxcube.c", "fxcfRenderStart"): [("fxcf_layout <= 4", 1)],
    ("fxddtex.c", "fxDDTexEnv"): [("u < 2 && !fxMesa->lodBiasSet[u]", 1)],
    ("fxddtex.c", "fxtc_force_apply"): [("!fxtc_forced", 1),
                                        ("fxtc_reforced <= 16 || (fxtc_reforced & 255) == 0", 1)],
    ("fxddtex.c", "fxtc_unforce_object"): [
        ("fxtc_unforce_fail <= 4", 1),
        ("fxtc_unforced_tex <= 16 || (fxtc_unforced_tex & 255) == 0", 1)],
    ("fxicd.c", "DrvSetContext"): [("!wglMakeCurrent(hdc, rc)", 1)],
}
# reachable, gated by a once-only guard before the first line / in the caller
LOG_ONCE = {("fxwgl.c", "rgl_first_entry"): 5, ("fxapi.c", "fx_vboguard_note"): 1}


def test_i7_the_icd_writes_no_log_line_per_frame_by_default():
    want = {**LOG_INIT, **{k: sum(n for _, n in v) for k, v in LOG_GATED.items()}, **LOG_ONCE}
    cand = _scan(SRC, LOG)
    assert dict(cand) == want, sorted(set(cand.items()) ^ set(want.items()))
    base = dict(_scan(BASE, LOG))
    assert base == {k: v for k, v in want.items() if k != ("fxddtex.c", "fxDDTexEnv")}, (
        "0.1.104's log sites are not the candidate's less I4's one line")
    for (f, fn), gates in LOG_GATED.items():
        nb = _norm(_code(_body(_src(SRC, f"{GLIDE}/{f}"), fn)))
        for cond, k in gates:
            a, b = _if_region(nb, cond)
            assert len(re.findall(r"(?<![\w>.])(?:" + LOG + r")\s*\(", nb[a:b])) == k, (fn, cond)
    env = _norm(_code(_body(_src(SRC, f"{GLIDE}/fxddtex.c"), "fxDDTexEnv")))
    a, b = _if_region(env, "u < 2 && !fxMesa->lodBiasSet[u]")
    assert env[a:b].index("fxMesa->lodBiasSet[u] = GL_TRUE;") < env[a:b].index("rgl_log_x(")
    first = _norm(_code(_body(_src(SRC, f"{GLIDE}/fxwgl.c"), "rgl_first_entry")))
    assert first.index("if (done) return; done = 1;") < first.index("rgl_log(")
    assert "static int done = 0;" in first
    # fx_vboguard_note is reached only through tnl's hook, once per kind
    api = _src(SRC, "src/mesa/tnl/t_array_api.c")
    tell = _norm(_code(_body(api, "tnlv_tell")))
    assert ("if (tnlv.noted[i] || !tnl_vboguard_note) return; tnlv.noted[i] = 1; "
            "tnl_vboguard_note(") in tell
    assert _sites(api, "tnl_vboguard_note") == {"tnlv_tell": 1}
    assert _sites(_src(SRC, f"{GLIDE}/fxapi.c"), "fx_vboguard_note") == {}
    # the sync trace: nothing unless RETROGL_SYNCTRACE (read once, rgl_sync_level)
    rl = _src(SRC, f"{GLIDE}/fxrlog.h")
    assert _norm(_code(_body(rl, "rgl_sync"))).startswith(
        "{ va_list ap; const char *path; FILE *f; if (!rgl_sync_level()) return;")
    assert _norm(_code(_body(_src(SRC, f"{GLIDE}/fxwgl.c"), "rgl_sync_x"))).startswith(
        "{ char buf[512]; va_list ap; if (!rgl_sync_level()) return;")
    # nothing outside the driver writes the log
    outside = fss.files_containing(_need(), SRC, "rgl_log", ["src/mesa"])
    assert sorted(p for p in outside if not p.startswith(GLIDE + "/")) == []


# ---- the second cull ---------------------------------------------------------------------------

def test_the_icd_culls_only_under_retrogl_cull_and_that_code_did_not_change():
    c = _need()
    assert not ({f"{GLIDE}/fxcull.h", f"{GLIDE}/fxtris.c"} & _changed(c, BASE, SRC))
    tris = strip_comments(_src(SRC, f"{GLIDE}/fxtris.c"))
    assert re.findall(r"^int fxcull_on\b.*$", tris, re.M) == ["int fxcull_on = 0, fxcull_known = 1;"]
    sets = [(p, ln.strip()) for p in _driver_files(SRC)
            for ln in strip_comments(_src(SRC, p)).splitlines()
            if re.search(r"\bfxcull_on\s*=[^=]", ln)]
    assert sets == [(f"{GLIDE}/fxsetup.c",
                     'fxcull_on = fxdm_offon(getenv("RETROGL_CULL"), &fxcull_known) == FXDM_ON;'),
                    (f"{GLIDE}/fxtris.c", "int fxcull_on = 0, fxcull_known = 1;")], sets
    assert _sites(_src(SRC, f"{GLIDE}/fxsetup.c"), "getenv")["fxDoom3ReadSwitches"] == 15


# ---- the DLL -----------------------------------------------------------------------------------

PD_SD = re.compile(r"^(?:add|sub|mul|div|sqrt|max|min|and|andn|or|xor|cmp\w*|u?comi|shuf|"
                   r"unpck[hl]|mov[auhl]?|movmsk|movnt)(?:pd|sd)$")
CVT2 = re.compile(r"^cvtt?(?:dq2pd|dq2ps|pd2dq|pd2pi|pd2ps|pi2pd|ps2dq|ps2pd|sd2si|sd2ss|si2sd|"
                  r"ss2sd)[lq]?$")
SSE2_ALWAYS = {"movdqa", "movdqu", "movq2dq", "movdq2q", "pshufd", "pshufhw", "pshuflw",
               "punpckhqdq", "punpcklqdq", "pslldq", "psrldq", "paddq", "psubq", "pmuludq",
               "clflush", "lfence", "mfence", "movnti", "maskmovdqu", "movntdq", "movntpd",
               "pause"}


def _sse2(mn, ops):
    """1 = an SSE2 instruction (AT&T, objdump's spelling): on the Athlon XP it is #UD."""
    if mn in SSE2_ALWAYS or CVT2.match(mn):
        return True
    xmm = "%xmm" in ops
    if xmm and PD_SD.match(mn):
        return True
    if xmm and mn.startswith("p") and not mn.startswith("prefetch"):
        return True                                  # integer SIMD on xmm registers
    return xmm and mn in ("movd", "movq")


def test_the_sse2_check_knows_sse2_from_sse1():
    sse2 = [("addsd", "%xmm1,%xmm0"), ("movsd", "0x10(%esp),%xmm0"), ("mulpd", "%xmm1,%xmm0"),
            ("ucomisd", "%xmm1,%xmm0"), ("paddd", "%xmm1,%xmm0"), ("pxor", "%xmm0,%xmm0"),
            ("movdqu", "%xmm0,(%eax)"), ("movd", "%eax,%xmm0"), ("movq", "%xmm0,(%eax)"),
            ("pmuludq", "%mm1,%mm0"), ("paddq", "%mm1,%mm0"), ("cvtsi2sd", "%eax,%xmm0"),
            ("cvttsd2si", "%xmm0,%eax"), ("cvtps2pd", "%xmm0,%xmm1"), ("mfence", ""),
            ("lfence", ""), ("clflush", "(%eax)"), ("movnti", "%eax,(%edx)")]
    sse1 = [("addss", "%xmm1,%xmm0"), ("movss", "(%eax),%xmm0"), ("mulps", "%xmm1,%xmm0"),
            ("movups", "%xmm0,(%eax)"), ("movaps", "%xmm0,%xmm1"), ("cvtsi2ss", "%eax,%xmm0"),
            ("cvttss2si", "%xmm0,%eax"), ("prefetcht0", "(%eax)"), ("prefetchnta", "(%eax)"),
            ("sfence", ""), ("paddd", "%mm1,%mm0"), ("pxor", "%mm0,%mm0"),
            ("movd", "%eax,%mm0"), ("movq", "%mm0,(%eax)"), ("pshufw", "$0x0,%mm1,%mm0"),
            ("movsl", "%ds:(%esi),%es:(%edi)"), ("pfadd", "%mm1,%mm0"), ("femms", ""),
            ("prefetchw", "(%eax)")]
    assert [i for i in sse2 if not _sse2(*i)] == []
    assert [i for i in sse1 if _sse2(*i)] == []


def _disasm(path):
    """{function: [(address, mnemonic, operands)]} from objdump -d."""
    out = subprocess.run([MOBJDUMP, "-d", "--no-show-raw-insn", str(path)],
                         capture_output=True, text=True, check=True).stdout
    funcs, cur = {}, None
    for ln in out.splitlines():
        m = re.match(r"^([0-9a-f]+) <([^>]+)>:$", ln)
        if m:
            cur = funcs.setdefault(m.group(2), [])
            continue
        m = re.match(r"^\s*([0-9a-f]+):\s+(\S+)\s*(.*)$", ln)
        if m and cur is not None:
            mn, ops = m.group(2), m.group(3)
            if mn in ("rep", "repz", "repnz", "lock", "data16") and ops:
                mn, _, ops = ops.partition(" ")
            cur.append((int(m.group(1), 16), mn, ops.strip()))
    return funcs


def _need_dll():
    if not DLL.exists():
        pytest.skip(f"{DLL} absent (it is never committed) - the candidate DLL was NOT checked")
    if not (MOBJDUMP and MNM):
        pytest.skip("no i686-w64-mingw32-objdump/nm - the candidate DLL was NOT checked")
    data = DLL.read_bytes()
    assert hashlib.md5(data).hexdigest()[:8] == "7cc87709", "not the candidate DLL"
    return data


def test_the_candidate_dll_carries_the_build_and_no_sse2():
    data = _need_dll()
    assert b"[voodoo-cleanroom 0.1.106-quality]" in data
    assert (b"lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT %g on unit %u - that unit's "
            b"texture gets it from now on (0.1.106 I4)") in data
    out = subprocess.run([MNM, str(DLL)], capture_output=True, text=True, check=True).stdout
    syms = {p[2] for p in (ln.split() for ln in out.splitlines()) if len(p) == 3 and p[1] in "tT"}
    for s in ("_fxSetupLodBias", "_rgl_unsubclass", "_fxDDTexEnv", "_fxDDTexImage2D",
              "_fetch_rgb_fxt1", "_fetch_rgba_fxt1", "_wglCreateContext@4", "_wglDeleteContext@4"):
        assert s in syms, s
    funcs = _disasm(DLL)
    n = sum(len(v) for v in funcs.values())
    assert len(funcs) > 3000 and n > 200000, "the DLL was not disassembled"
    bad = sorted({f for f, v in funcs.items() for i in v if _sse2(i[1], i[2])})
    assert bad == [], f"SSE2 in {bad[:20]}"


def _imports(path):
    out = subprocess.run([MOBJDUMP, "-p", str(path)], capture_output=True, text=True,
                         check=True).stdout
    dll, res = None, set()
    for ln in out.splitlines():
        m = re.match(r"\s*DLL Name:\s*(\S+)", ln)
        if m:
            dll = m.group(1).lower()
            continue
        if dll is None:
            continue
        m = re.match(r"\s+[0-9a-f]{8}\s+(?:<none>|\d+)\s+[0-9a-f]+\s+(\S+)\s*$", ln)
        if m:
            res.add((dll, m.group(1)))
        elif re.match(r"\S", ln):
            dll = None
    return res


def test_the_candidate_dll_imports_what_0_1_104_imports():
    _need_dll()
    if not DLL104.exists():
        pytest.skip(f"{DLL104} absent - the imports were NOT compared")
    mine, theirs = _imports(DLL), _imports(DLL104)
    assert len(theirs) > 150, "0.1.104's import table was not read"
    assert mine == theirs, (sorted(mine - theirs), sorted(theirs - mine))


def test_the_evidence_folder_holds_what_its_md5sums_say():
    sums = EVID / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1222/icd0106q/MD5SUMS absent - NOT checked")
    n = 0
    for line in sums.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        md5, name = line.split(None, 1)
        p = EVID / name.strip()
        if name.strip().endswith(".dll"):
            assert md5[:8] in name, f"{name}: its name does not carry its md5"
        if not p.exists():
            continue                                   # a DLL is untracked: not in a plain clone
        assert hashlib.md5(p.read_bytes()).hexdigest() == md5, name
        n += 1
    if not n:
        pytest.skip("perf_1222/icd0106q: no file MD5SUMS names is in this checkout "
                    "(the DLL lives on the dev host only) - NOT checked")
