"""Our h5 Glide's CPU-side hidden-geometry culler, FX_GLIDE_HSR (fork
voidsstr/retro3dfx-glide, branch retro3dfx-hsr, from 104fa84; clean-room lane).

The decisions live in glide3x/h5/glide3/src/ghsr.h and are proven by
tests/native/test_h5_glide_hsr.c against a brute-force per-pixel model of the
chip. This file pins the rest:

  (a) tests/native/ghsr_pin.h is byte-identical to the fork's ghsr.h, so the
      native test checks the code the DLL compiles;
  (b) OFF IS THE OLD CODE, CALL FOR CALL: every line the branch adds to an
      existing 104fa84 source carries the marker `/* [retro3dfx HSR] */`;
      deleting the marked lines gives 104fa84's file back byte for byte; and
      every marked statement is `if (_grHsrLevel ...)` around the new call -
      with FX_GLIDE_HSR unset _grHsrLevel stays 0, so no new call is made -
      except `_grHsrEnv();`, the one environment read at Glide's init
      (_GlideInitEnvironment), where every FX_GLIDE_* switch is read;
  (c) every hook the proof in ghsr.h relies on is where it must be: the
      triangle and strip/fan entry points, the end of _grValidateState (the
      class is decided from what was just sent), the clears, the swap, the LFB
      write locks, every render/aux/texture-buffer change, state restores,
      context selects, grEnable/grDisable (GR_AA_MULTI_SAMPLE moves the sample
      points), the open, the close and DLL detach;
  (d) the switch is read with plain getenv (process environment only) - never
      GLIDE_GETENV/hwcGetenv, whose registry fallback would turn it on for
      every Glide application on the box.

Reads the fork clone under voodoo-cleanroom/build/ (gitignored; the main
tree's when a worktree has none) and SKIPS loudly when no clone carries
ghsr.h or git cannot show 104fa84.
"""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CRS = (ROOT / "voodoo-cleanroom", Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom"))
SRC = "glide3x/h5/glide3/src"
PIN = ROOT / "tests/native/ghsr_pin.h"
BASE = "104fa84"
MARK = "/* [retro3dfx HSR] */"

CLONE = next((p / "build/retro3dfx-glide" for p in CRS
              if (p / "build/retro3dfx-glide" / SRC / "ghsr.h").is_file()), None)

# every hook: (file, the call, how many, the function it must sit in)
HOOKS = [
    ("gdraw.c", "if (!_grHsrLevel || !_grHsrDrawTri(gc, a, b, c))", 1, "grDrawTriangle"),
    ("gstrip.c", "if (_grHsrLevel && _grHsrDrawList(gc, pktype, type, mode, count, pointers)) return;",
     1, "_grDrawVertexList"),
    ("distate.c", "if (_grHsrLevel) _grHsrValidate(gc);", 1, "_grValidateState"),
    ("distate.c", "if (_grHsrLevel) _grHsrReset(gc);", 1, "grRenderBuffer"),
    ("distate.c", "if (_grHsrLevel) _grHsrEnable(gc, mode);", 2, ("grEnable", "grDisable")),
    ("gglide.c", "if (_grHsrLevel) _grHsrClear(gc);", 2, ("grBufferClear", "grBufferClearExt")),
    ("gglide.c", "if (_grHsrLevel) _grHsrSwap(gc);", 1, "grBufferSwap"),
    ("gglide.c", "if (_grHsrLevel) _grHsrReset(gc);", 1, "grGlideSetState"),
    ("glfb.c", "if (_grHsrLevel) _grHsrLfb(gc, type, 0);", 1, "_grLfbLock"),
    ("glfb.c", "if (_grHsrLevel) _grHsrLfb(gc, type, 1);", 1, "_grLfbUnlock"),
    ("gtex.c", "if (_grHsrLevel) _grHsrReset(gc);", 3,
     ("grTextureBuffer", "grTextureAuxBuffer", "grAuxBuffer")),
    ("gsst.c", "if (_grHsrLevel) _grHsrOpen(gc);", 1, "grSstWinOpenExt"),
    ("gsst.c", 'if (_grHsrLevel) _grHsrClose(gc, "close");', 1, "grSstWinClose"),
    ("gsst.c", "if (_grHsrLevel) _grHsrReset(gc);", 1, "grSelectContext"),
    ("gpci.c", "_grHsrEnv();", 1, "_GlideInitEnvironment"),
    ("gpci.c", "if (_grHsrLevel) _grHsrDetach(lpReserved != NULL);", 1, "DllMain"),
]
EDITED = sorted({h[0] for h in HOOKS} | {"fxglide.h"})

GUARDED = [
    re.compile(r"\s*if \(_grHsrLevel\) _grHsr\w+\([^;]*\);"),
    re.compile(r"\s*if \(_grHsrLevel && _grHsrDrawList\([^;]*\)\) return;"),
    re.compile(r"\s*if \(!_grHsrLevel \|\| !_grHsrDrawTri\([^;]*\)\)"),
]
DECLS = [
    re.compile(r"/\* FX_GLIDE_HSR: .*\*/"),
    re.compile(r"extern FxI32 _grHsrLevel;"),
    re.compile(r"(void|FxI32)\s+_grHsr\w+\([^;]*\);"),
]
FUNC_RE = re.compile(r"^(?:GR_\w*ENTRY\((\w+)|static \w+\s+(_gr\w+)\s*\(|(_gr\w+)\s*\(|"
                     r"(_GlideInitEnvironment)\(|DllMain\(|(\w+)\(GrGC)")


def need_clone():
    if CLONE is None:
        pytest.skip("no retro3dfx-glide clone carrying ghsr.h (fork branch retro3dfx-hsr) - "
                    "the FX_GLIDE_HSR hooks were NOT checked")


def base(rel):
    r = subprocess.run(["git", "-C", str(CLONE), "show", f"{BASE}:{rel}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"git cannot show {BASE}:{rel} in {CLONE} - the off path was NOT checked")
    return r.stdout.decode("latin-1")


def now(rel):
    return (CLONE / rel).read_text(encoding="latin-1")


def enclosing(lines, i):
    """the function a line sits in: the nearest definition above it"""
    for j in range(i, -1, -1):
        m = FUNC_RE.match(lines[j])
        if m:
            name = next((g for g in m.groups() if g), None)
            if name is None and lines[j].startswith("DllMain("):
                name = "DllMain"
            return name
    return None


def test_the_pin_exists():
    assert PIN.is_file(), "tests/native/ghsr_pin.h is missing"
    assert "#ifndef GHSR_H" in PIN.read_text(encoding="latin-1")


def test_pinned_header_is_the_source():
    need_clone()
    assert PIN.read_bytes() == (CLONE / SRC / "ghsr.h").read_bytes(), (
        "tests/native/ghsr_pin.h differs from the fork's ghsr.h - copy it over")


@pytest.mark.parametrize("name", EDITED)
def test_off_is_104fa84_call_for_call(name):
    need_clone()
    rel = f"{SRC}/{name}"
    new = now(rel)
    old = base(rel)
    lines = new.split("\n")
    kept = [l for l in lines if MARK not in l]
    assert "\n".join(kept) == old, f"{name}: outside the marked lines it is not {BASE}'s file"
    for l in lines:
        if MARK not in l:
            continue
        code = l.replace(MARK, "").rstrip()
        if name == "fxglide.h":
            assert any(p.fullmatch(code) for p in DECLS), f"{name}: not a declaration: {l!r}"
        elif code.strip() == "_grHsrEnv();":
            assert name == "gpci.c", f"{name}: the environment is read in gpci.c only"
        else:
            assert any(p.fullmatch(code) for p in GUARDED), f"{name}: an unguarded HSR line: {l!r}"


def test_the_triangle_guard_wraps_exactly_trisetup():
    need_clone()
    lines = now(f"{SRC}/gdraw.c").split("\n")
    i = next(k for k, l in enumerate(lines) if "_grHsrDrawTri" in l)
    assert lines[i + 1].strip() == "TRISETUP(a, b, c);"
    assert enclosing(lines, i) == "grDrawTriangle"


def test_the_makefile_adds_one_object():
    need_clone()
    rel = f"{SRC}/Makefile.mingw"
    old, new = base(rel).split("\n"), now(rel).split("\n")
    added = [l for l in new if l not in old]
    assert added == ["\tghsr.o \\"], added
    assert [l for l in new if l != "\tghsr.o \\"] == old


@pytest.mark.parametrize("hook", HOOKS, ids=[f"{h[0]}:{h[3] if isinstance(h[3], str) else '+'.join(h[3])}"
                                             for h in HOOKS])
def test_every_hook_is_where_the_proof_needs_it(hook):
    need_clone()
    name, call, count, where = hook
    lines = now(f"{SRC}/{name}").split("\n")
    hits = [i for i, l in enumerate(lines) if call in l and MARK in l]
    assert len(hits) == count, f"{name}: {call!r} found {len(hits)}x, want {count}"
    want = (where,) if isinstance(where, str) else where
    got = tuple(enclosing(lines, i) for i in hits)
    assert sorted(got) == sorted(want), f"{name}: {call!r} sits in {got}, want {want}"


def test_validation_hook_is_the_last_statement():
    """the class is decided from what _grValidateState has just sent"""
    need_clone()
    text = now(f"{SRC}/distate.c")
    body = text[text.index("_grValidateState()\n{"):text.index("} /* _grValidateState */")]
    tail = [l.strip() for l in body.split("\n") if l.strip() and not l.strip().startswith("#")]
    assert tail[-1].startswith("if (_grHsrLevel) _grHsrValidate(gc);")
    assert "gc->triSetupProc = CUR_TRI_PROC(FXFALSE" in tail[-2]


def code_only(text):
    """the C text without its comments"""
    return re.sub(r"/\*.*?\*/", " ", text, flags=re.S)


def test_the_switch_is_process_environment_only():
    need_clone()
    glue = code_only(now(f"{SRC}/ghsr.c"))
    for var in ("FX_GLIDE_HSR", "FX_GLIDE_HSR_SLI", "FX_GLIDE_HSR_MINAREA", "FX_GLIDE_HSR_STATS"):
        assert f'getenv("{var}")' in glue, var
    assert "GLIDE_GETENV" not in glue and "hwcGetenv" not in glue
    # the hook test is a plain global, set only by _grHsrEnv (and cleared on failure)
    sets = re.findall(r"_grHsrLevel\s*=\s*([^;]+);", glue)
    assert sorted(sets) == ["0", "hsrLevelEnv"], sets


def test_the_glue_imports_nothing_new():
    """QueryPerformanceCounter/Frequency and WriteFile are not glide3x imports:
    they come through GetProcAddress (tools/pe_compare.py checks the DLL)"""
    need_clone()
    glue = code_only(now(f"{SRC}/ghsr.c"))
    for fn in ("QueryPerformanceCounter", "QueryPerformanceFrequency", "WriteFile"):
        assert f'GetProcAddress(k32, "{fn}")' in glue, fn
        assert not re.search(r"\b%s\s*\(" % fn, glue), f"{fn} called directly"
    for fn in ("memcmp", "sprintf", "printf", "fopen", "ceil", "floor", "sqrt"):
        assert not re.search(r"(?<![\w.])%s\s*\(" % fn, glue + code_only(now(f"{SRC}/ghsr.h"))), fn
