"""voodoo-cleanroom ICD 0.1.107-nv10, stage S1 of the NV10 design (fork voidsstr/retro3dfx-gl,
branch retro3dfx-0107-nv10 on retro3dfx-0105 b42ed8d, the 0.1.105 build tag; clean-room lane,
2026-12-22): the source and the DLL.

The design is voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, section 7, S1:
GL_NV_register_combiners' state, its entry points, enable, the four Get forms, Push/PopAttrib and
display lists, behind RETROGL_NV10, with no classifier yet - every draw under combiners takes the
defined fallback of section 5.5. One commit each:

  6dbb0bc  fxnv10.h: the state, validation, queries and the switch, pure C (the native test's pin)
  f48f18b  main/nvcombine.c/.h: the 13 entry points, the per-context state (GLcontext.NVCombine,
           last member), display lists, the extension's row (OFF), the sources list
  9a658bc  main/enable.c, get.c, attrib.c: enable/IsEnabled, the four Get forms, Push/PopAttrib
  0a13b3c  RETROGL_NV10: read once (fxDoom3ReadSwitches), the entry points installed only when it
           names a mode, the extension only in RETROGL_EMULATE's scope with cube maps and DOT3;
           the log line and the fxcaps.h markers
  2691858  the S1 fallback: a draw under combiners that writes R, G or B is dropped, any other is
           drawn untextured with source alpha 0; a software-fallback bit under combiners is
           converted, never taken
  bfda3c6  fxdd.c: the build tag "[voodoo-cleanroom 0.1.107-nv10]"

and, after the build tag (which stays the source's), the review's fixes (2026-12-22):

  ab396af  review F1: fxnv10.h - COLOR_SUM_CLAMP_NV starts TRUE, as the spec's New State table
           says (bfda3c6 started it FALSE)
  638ce20  review F6: fxsetup.c, comments only - the S1 zero setup's comments say what each
           combine gives (the colour is the iterated colour; only alpha is 0)
  cff1231  fxnv10.h: NUM_GENERAL_COMBINERS_NV given as a float rounds on the float itself -
           0x1.fffffep-2 is 0 (GL's rule, and S0b's nvref.h), which (int) (v + 0.5f) made 1;
           found by the native test's cross-check against nvref.h - the DLL's source

Not pushed. The rules themselves run in tests/native/test_icd_nv10_state.c (on the true
fxnv10.h, or the pin fxnv10_pin.h this file keeps equal to the fork's); the wiring runs in the
real DLL under Wine (voodoo-cleanroom/tools/nv10_wine.sh). This file checks what neither can:

* the commits change what they say and nothing else (no binary), and the new files are ours (MIT);
* with RETROGL_NV10 unset nothing new can run: the only enabler of the extension and the only
  installer of the entry points sit behind fxnv10_installs/fxnv10_advertise, the extension's row
  is OFF, every entry point checks the extension first, glEnable checks it before it writes, the
  state is last in GLcontext (calloc'd: 0), and every new reference in the code a game reaches is
  pinned per function - a test of a flag that cannot be set, or of a d3state only that flag sets;
* the switch is read once, at load, and its fxcaps.h markers are words its parser reads;
* the S1 fallback sits where section 5.4 puts the matcher: after the render-mode and stencil
  tests, in place of the cube/DOT3 classifier, before the frame-buffer tests, and an NV draw
  skips the texture tests;
* the DLL (3451e92b, built from cff1231; d4048c97, built from bfda3c6, is withdrawn) carries
  the tag and the log line, imports and exports exactly what 0.1.105's DLL does, and holds no
  SSE2 instruction (.124's Athlon XP).

Source checks read the commits from any fork clone that has them (worktrees share one object
store) and SKIP loudly when none does; the DLL checks SKIP loudly without the DLL (never
committed) or the mingw binutils.
"""
import collections
import difflib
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
MAIN = "src/mesa/main"
BASE = "b42ed8da30da757a88d430e12394751b4f8ef2da"      # retro3dfx-0105: ICD 0.1.105's build tag
HDR = "6dbb0bc2deb426d7ee1f00a90d18138ff4f1f4ee"
CORE = "f48f18b194ad54d26928ee1bc7ab96a1f83a0a00"
HOOKS = "9a658bc71122fdfaa835069079495ee89851a932"
SWITCH = "0a13b3c78942ec525b1adb6d77942b84dd05f671"
S1 = "2691858347cda49d282610eb8e6df7ef0b0efae7"
STAMP = "bfda3c6c12c04e92388abe874f47895a116a2104"     # the build tag
F1FIX = "ab396afd47855cd8307cbba70b901212a312182c"     # review F1: the colour-sum clamp starts TRUE
F6FIX = "638ce20318b4ea3adc7f57d34eb3ec8c8fa3824f"     # review F6: the zero setup's comments
ROUND = "cff1231c2bfc342711e9a413a3587c18b22ef056"     # NUM from a float: the branch head
SRC = ROUND                                            # the source the DLL (3451e92b) is built from
REFS = (BASE, HDR, CORE, HOOKS, SWITCH, S1, STAMP, F1FIX, F6FIX, ROUND)
BRANCH = "retro3dfx-0107-nv10"
EVID = CR / "vcr-kmd/evidence/perf_1222/icdnv10"
DLL = EVID / "opengl32_retail_v0.1.107-nv10_3451e92b.dll"
DLL105 = CR / "vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll"
GIT = shutil.which("git")
MOBJDUMP = shutil.which("i686-w64-mingw32-objdump")
MNM = shutil.which("i686-w64-mingw32-nm")

# the 13 entry points (the design's Appendix A)
ENTRY = ("CombinerParameterfvNV", "CombinerParameterfNV", "CombinerParameterivNV",
         "CombinerParameteriNV", "CombinerInputNV", "CombinerOutputNV", "FinalCombinerInputNV",
         "GetCombinerInputParameterfvNV", "GetCombinerInputParameterivNV",
         "GetCombinerOutputParameterfvNV", "GetCombinerOutputParameterivNV",
         "GetFinalCombinerInputParameterfvNV", "GetFinalCombinerInputParameterivNV")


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
        # the candidate's own worktree lives one level down (build/cand-nv10/build/...)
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
        if all(fss.has_ref(c, r) for r in REFS):
            return c
    return None


def _need():
    c = _clone()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{BASE[:8]}..{SRC[:8]} (branch {BRANCH}) - the ICD 0.1.107-nv10 source "
                    "checks did NOT run")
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


def _files(ref, path):
    rc, out = _git(_need(), "ls-tree", "-r", "--name-only", ref, path + "/")
    assert rc == 0
    return tuple(p for p in out.split() if p.endswith((".c", ".h")))


def test_the_commits_change_what_they_say_and_nothing_else():
    c = _need()
    assert [_parent(c, r) for r in (HDR, CORE, HOOKS, SWITCH, S1, STAMP, F1FIX, F6FIX, ROUND)] == [
        BASE, HDR, CORE, HOOKS, SWITCH, S1, STAMP, F1FIX, F6FIX]
    g = lambda *n: {f"{GLIDE}/{x}" for x in n}                       # noqa: E731
    m = lambda *n: {f"{MAIN}/{x}" for x in n}                        # noqa: E731
    assert _changed(c, BASE, HDR) == g("fxnv10.h")
    assert _changed(c, HDR, CORE) == m("dlist.c", "dlist.h", "extensions.c", "mtypes.h",
                                        "nvcombine.c", "nvcombine.h") | {"src/mesa/sources"}
    assert _changed(c, CORE, HOOKS) == m("attrib.c", "enable.c", "get.c")
    assert _changed(c, HOOKS, SWITCH) == g("fxapi.c", "fxcaps.h", "fxdd.c", "fxdrv.h", "fxnv10.h",
                                           "fxsetup.c")
    assert _changed(c, SWITCH, S1) == g("fxdd.c", "fxsetup.c", "fxtris.c", "fxvb.c")
    assert _changed(c, S1, STAMP) == g("fxdd.c")
    rc, d = _git(c, "diff", "-U0", S1, STAMP, "--", f"{GLIDE}/fxdd.c")
    lines = [ln for ln in d.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
    assert lines == ['-static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.105]";',
                     '+static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10]";']
    # the review's fixes, after the tag: one file each, and only what each says
    hdr = f"{GLIDE}/fxnv10.h"
    assert _changed(c, STAMP, F1FIX) == g("fxnv10.h")
    old, new = _norm(_code(_src(STAMP, hdr))), _norm(_code(_src(F1FIX, hdr)))
    assert old.count("s->colorSumClamp = 0u;") == 1 and "s->colorSumClamp = 1u;" not in old
    assert new == old.replace("s->colorSumClamp = 0u;", "s->colorSumClamp = 1u;")
    assert _changed(c, F1FIX, F6FIX) == g("fxsetup.c")
    st = f"{GLIDE}/fxsetup.c"
    assert _src(F6FIX, st) != _src(F1FIX, st)
    assert _norm(_code(_src(F6FIX, st))) == _norm(_code(_src(F1FIX, st)))     # comments only
    assert _changed(c, F6FIX, ROUND) == g("fxnv10.h")
    fa, fb = (_code(_src(r, hdr)) for r in (F6FIX, ROUND))
    ba = [(n, _norm(fa[i:j])) for n, i, j in _functions(fa)]       # every { } block, in order
    bb = [(n, _norm(fb[i:j])) for n, i, j in _functions(fb)]
    assert [n for n, _ in ba] == [n for n, _ in bb]
    assert [n for (n, x), (_, y) in zip(ba, bb) if x != y] == ["fxnv_round_count"]

    def outside(s):                                            # the text between the blocks
        f = _functions(s)
        return _norm("".join(s[j:k] for j, k in zip([0] + [e for _, _, e in f],
                                                     [b for _, b, _ in f] + [len(s)])))
    assert outside(fa) == outside(fb)
    pa, pb = dict(ba), dict(bb)
    assert pb["fxnv_round_count"] == (
        "{ int n; if ((fxnv_fbits(v) & 0x7F800000u) == 0x7F800000u) return -1; if (v <= -1000.0f "
        "|| v >= 1000.0f) return -1; n = (int) v; if (v >= 0.0f) { if (v - (float) n >= 0.5f) "
        "n++; } else if ((float) n - v >= 0.5f) n--; return n; }")
    assert "(int) (v + 0.5f)" in pa["fxnv_round_count"]                     # the reviewed one
    # no binary: C source, and the one line the build's source list gained
    assert all(p.endswith((".c", ".h")) for p in _changed(c, BASE, SRC) - {"src/mesa/sources"})
    rc, d = _git(c, "diff", "-U0", BASE, SRC, "--", "src/mesa/sources")
    assert [ln for ln in d.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---"))] \
        == ["+\tmain/nvcombine.c \\"]


def test_the_pin_is_the_forks_fxnv10_h_and_the_new_files_are_ours():
    pin = (NATIVE / "fxnv10_pin.h").read_bytes()
    assert pin == _src(SRC, f"{GLIDE}/fxnv10.h").encode("latin-1"), (
        "tests/native/fxnv10_pin.h differs from the fork's fxnv10.h - copy it again")
    hdr = strip_comments(pin.decode("latin-1"))
    # pure C: the host test compiles it on its own
    assert re.findall(r"^\s*#\s*include\s*(\S+)", hdr, re.M) == ["<stddef.h>"]
    for path in (f"{GLIDE}/fxnv10.h", f"{MAIN}/nvcombine.c", f"{MAIN}/nvcombine.h"):
        t = _src(SRC, path)
        # the core files carry Mesa's own MIT text; the driver header says so, as the driver's
        # other new headers do (fxd3psse.h, fxlsplit.h)
        assert ("Permission is hereby granted, free of charge" in t
                or "Our own code (MIT" in t[:400]), f"{path}: no MIT statement"
        assert not re.search(r"\bGNU\b|General Public License|\bGPL\b", t), path
        assert _git(_need(), "cat-file", "-e", f"{BASE}:{path}")[0] != 0, f"{path} is not new"


# ---- a function-attributing scanner (test_icd_quality_source.py's, copied: the two candidates
# land separately) ------------------------------------------------------------------------------

LITERAL = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')


def _code(text):
    """Comments, preprocessor lines and the insides of string and character literals blanked,
    offsets kept."""
    lines, directive, cont = text.split("\n"), [], False
    for ln in lines:
        d = cont or ln.lstrip().startswith("#")
        directive.append(d)
        cont = d and ln.rstrip().endswith("\\")
    t = strip_comments(text)
    t = LITERAL.sub(lambda mm: mm.group(0)[0] + " " * (len(mm.group(0)) - 2) + mm.group(0)[-1], t)
    return "\n".join(" " * len(ln) if d else ln for ln, d in zip(t.split("\n"), directive))


def _functions(code):
    """[(name, open, close)] for every top-level { } block; name None for a block that is not a
    function body."""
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
                    mm = re.search(r"([A-Za-z_]\w*)\s*$", s[:j])
                    name = mm.group(1) if mm else None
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


def _refs(text, rx):
    """{function or None: Counter(name)} of every match of rx outside comments and literals;
    None = outside any function body."""
    code = _code(text)
    funcs = [f for f in _functions(code) if f[0]]
    out = collections.defaultdict(collections.Counter)
    for mm in re.finditer(rx, code):
        owner = [f for f, a, b in funcs if a < mm.start() < b]
        out[owner[0] if owner else None][mm.group(0)] += 1
    return {k: dict(v) for k, v in out.items()}


DECL = re.compile(r"\b(?:void|int|char|float|extern)\s*\**\s*$")


def _sites(text, call):
    """Counter{function: n} of the calls `call` (a regex of names) makes inside function bodies;
    a declaration is not a call."""
    code = _code(text)
    funcs = [f for f in _functions(code) if f[0]]
    n = collections.Counter()
    for mm in re.finditer(r"(?<![\w>.])(?:" + call + r")\s*\(", code):
        if DECL.search(code[max(0, mm.start() - 40):mm.start()]):
            continue
        owner = [f for f, a, b in funcs if a < mm.start() < b]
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


def _if_region(nbody, cond, kw="if"):
    """(start, end) of what `<kw> (<cond>)` controls in a whitespace-normalised body."""
    mm = re.search(r"\b" + kw + r" \(" + re.escape(cond) + r"\) ?", nbody)
    assert mm, f"no `{kw} ({cond})`"
    j = mm.end()
    if nbody[j] == "{":
        return j, _block_end(nbody, j)
    d = 0
    for k in range(j, len(nbody)):
        d += {"(": 1, ")": -1}.get(nbody[k], 0)
        if nbody[k] == ";" and d == 0:
            return j, k + 1
    raise AssertionError("statement never ends")


def test_the_scanner_attributes_references_to_their_function():
    snippet = ('#define X(c) (c)->NVCombine.enabled\n'
               'static int g = 0; /* NVCombine */\n'
               'static void f(GLcontext *ctx)\n{\n   if (ctx->NVCombine.enabled) { g = 1; }\n'
               '   const char *s = "NVCombine";\n}\n'
               'int h(void)\n{\n   return FXD3S_NV_ZERO;\n}\n')
    assert _refs(snippet, NVREF) == {"f": {"NVCombine": 1}, "h": {"FXD3S_NV_ZERO": 1}}
    nb = _norm(_code(_body(snippet, "f")))
    a, b = _if_region(nb, "ctx->NVCombine.enabled")
    assert nb[a:b] == "{ g = 1; }"


# ---- with RETROGL_NV10 unset nothing new can run ----------------------------------------------

# every name the candidate added that code can reach
NVREF = (r"\bNVCombine\b|\bNV_register_combiners\b|\bRegisterCombiners\b|\bFXD3S_NV_ZERO\b|"
         r"\bFXD3_WHY_NV_\w+|\bfxnv\w*|\b_mesa_nvcombine_\w+|\b_mesa_dlist_init_nvcombine\b|"
         r"\bATTRIB_NV_COMBINERS\b|\bOPCODE_(?:COMBINER_\w+|FINAL_COMBINER_INPUT)_NV\b|"
         r"\bsave_(?:Combiner\w*NV|FinalCombinerInputNV|combiner_parameter)\b")
# file -> {function (None = file scope): {name: n}} in every .c under src/mesa but nvcombine.c,
# whose every function is new. Load-time (fxDoom3ReadSwitches, fxDDInitExtensions, context
# creation and destruction) or unreachable without the switch (dlist.c's save_* and their
# opcodes: installed only by _mesa_nvcombine_install). The rest is the residual a game reaches
# with the switch unset, each a test that is false there: see the next test.
NVREFS = {
    "attrib.c": {
        "_mesa_PopAttrib": {"ATTRIB_NV_COMBINERS": 1, "NVCombine": 2, "fxnv_restore": 2,
                            "fxnv_state": 2},
        "_mesa_PushAttrib": {"ATTRIB_NV_COMBINERS": 1, "NVCombine": 2, "NV_register_combiners": 1,
                             "RegisterCombiners": 1, "fxnv_state": 2},
        "pop_enable_group": {"NVCombine": 1, "NV_register_combiners": 1, "RegisterCombiners": 1}},
    "dlist.c": {
        None: {"OPCODE_COMBINER_INPUT_NV": 1, "OPCODE_COMBINER_OUTPUT_NV": 1,
               "OPCODE_COMBINER_PARAMETER_NV": 1, "OPCODE_FINAL_COMBINER_INPUT_NV": 1,
               "_mesa_dlist_init_nvcombine": 1, "save_CombinerInputNV": 1,
               "save_CombinerOutputNV": 1, "save_CombinerParameterfNV": 1,
               "save_CombinerParameterfvNV": 1, "save_CombinerParameteriNV": 1,
               "save_CombinerParameterivNV": 1, "save_FinalCombinerInputNV": 1,
               "save_combiner_parameter": 1},
        "_mesa_dlist_init_nvcombine": {"save_CombinerInputNV": 1, "save_CombinerOutputNV": 1,
                                       "save_CombinerParameterfNV": 1,
                                       "save_CombinerParameterfvNV": 1,
                                       "save_CombinerParameteriNV": 1,
                                       "save_CombinerParameterivNV": 1,
                                       "save_FinalCombinerInputNV": 1},
        "_mesa_init_lists": {"OPCODE_COMBINER_INPUT_NV": 1, "OPCODE_COMBINER_OUTPUT_NV": 1,
                             "OPCODE_COMBINER_PARAMETER_NV": 1,
                             "OPCODE_FINAL_COMBINER_INPUT_NV": 1},
        "execute_list": {"OPCODE_COMBINER_INPUT_NV": 1, "OPCODE_COMBINER_OUTPUT_NV": 1,
                         "OPCODE_COMBINER_PARAMETER_NV": 1, "OPCODE_FINAL_COMBINER_INPUT_NV": 1},
        "save_CombinerInputNV": {"OPCODE_COMBINER_INPUT_NV": 1},
        "save_CombinerOutputNV": {"OPCODE_COMBINER_OUTPUT_NV": 1},
        "save_CombinerParameterfNV": {"save_combiner_parameter": 1},
        "save_CombinerParameterfvNV": {"save_combiner_parameter": 1},
        "save_CombinerParameteriNV": {"save_combiner_parameter": 1},
        "save_CombinerParameterivNV": {"save_combiner_parameter": 1},
        "save_FinalCombinerInputNV": {"OPCODE_FINAL_COMBINER_INPUT_NV": 1},
        "save_combiner_parameter": {"OPCODE_COMBINER_PARAMETER_NV": 1}},
    "enable.c": {
        "_mesa_IsEnabled": {"NVCombine": 1, "NV_register_combiners": 1},
        "_mesa_set_enable": {"NVCombine": 2, "NV_register_combiners": 1, "fxnv_set_enable": 2}},
    "extensions.c": {None: {"NV_register_combiners": 1}},
    "fxapi.c": {
        "fxMesaCreateContext": {"fxnv10_advertise": 1, "fxnv10_exe_name": 1, "fxnv10_installs": 1,
                                "fxnv10_known": 1, "fxnv10_mode_cur": 3, "fxnv10_mode_name": 1},
        "fxMesaDestroyContext": {"fxnv10_adv": 1, "fxnv10_mode_cur": 1, "fxnv10_mode_name": 1,
                                 "fxnv_soft": 1, "fxnv_softdrop": 1, "fxnv_unknown": 1,
                                 "fxnv_zero": 1}},
    "fxdd.c": {
        "fxDDInitExtensions": {"_mesa_nvcombine_install": 1, "fxnv10_adv": 1,
                               "fxnv10_advertise": 1, "fxnv10_installs": 1, "fxnv10_mode_cur": 2},
        "fx_check_IsInHardware": {"FXD3S_NV_ZERO": 2, "FXD3_WHY_NV_UNKNOWN": 1, "NVCombine": 1,
                                  "fxnv_s1_fallback": 1}},
    "fxsetup.c": {
        None: {"fxnv10_adv": 1, "fxnv10_known": 1, "fxnv10_mode_cur": 1, "fxnv_soft": 1,
               "fxnv_softdrop": 1, "fxnv_unknown": 1, "fxnv_zero": 1},
        "fxDoom3ReadSwitches": {"fxnv10_known": 1, "fxnv10_mode": 1, "fxnv10_mode_cur": 1},
        "fxSetupTexture_NoLock": {"FXD3S_NV_ZERO": 1}},
    "fxtris.c": {
        "fxCheckIsInHardware": {"FXD3S_NV_ZERO": 2, "FXD3_WHY_NV_SOFT": 1, "NVCombine": 1,
                                "fxnv_s1_convert": 1, "fxnv_soft": 1, "fxnv_zero": 1},
        "fxRunPipeline": {"FXD3_WHY_NV_SOFT": 1, "FXD3_WHY_NV_UNKNOWN": 1, "fxnv_softdrop": 1,
                          "fxnv_unknown": 1}},
    "fxvb.c": {"fxChooseVertexState": {"FXD3S_NV_ZERO": 1}},
    "get.c": {f: {"_mesa_nvcombine_get": 1}
              for f in ("_mesa_GetBooleanv", "_mesa_GetDoublev", "_mesa_GetFloatv",
                        "_mesa_GetIntegerv")},
}


def _nv_map(ref):
    out = {}
    for p in _files(ref, "src/mesa"):
        if not p.endswith(".c") or p == f"{MAIN}/nvcombine.c":
            continue
        t = _src(ref, p)
        if not re.search(NVREF, t):
            continue
        r = _refs(t, NVREF)
        if r:
            out[p.rsplit("/", 1)[1]] = r
    return out


def test_every_new_reference_is_where_it_is_pinned():
    assert _nv_map(BASE) == {}, "0.1.105 already names the candidate's state"
    got = _nv_map(SRC)
    assert got == NVREFS, sorted(set(got) ^ set(NVREFS)) or {
        f: (got.get(f), NVREFS.get(f)) for f in got if got.get(f) != NVREFS.get(f)}


def test_the_extension_is_enabled_and_the_entry_points_installed_only_by_the_switch():
    ext = strip_comments(_src(SRC, f"{MAIN}/extensions.c"))
    assert re.findall(r'\{\s*(\w+),\s*"GL_NV_register_combiners",\s*F\(NV_register_combiners\)\s*\}',
                      ext) == ["OFF"]
    assert ext.count('"GL_NV_register_combiners"') == 1           # in no enable-list
    assert "GL_NV_register_combiners" not in _src(BASE, f"{MAIN}/extensions.c")
    # nothing assigns the flag; the one enabler by name is the driver's
    for p in _files(SRC, "src/mesa"):
        code = _code(_src(SRC, p))
        assert not re.search(r"Extensions\.NV_register_combiners\s*=[^=]", code), p
    users = fss.files_containing(_need(), SRC, "_mesa_enable_extension", ["src/mesa"])
    hits = {p: n for p in users
            for n in [len(re.findall(r'_mesa_enable_extension\(\s*ctx,\s*"GL_NV_register_combiners"',
                                     strip_comments(_src(SRC, p))))] if n}
    assert hits == {f"{GLIDE}/fxdd.c": 1}
    dd = _src(SRC, f"{GLIDE}/fxdd.c")
    assert _sites(dd, "_mesa_nvcombine_install") == {"fxDDInitExtensions": 1}
    body = _norm(_code(_body(dd, "fxDDInitExtensions")))
    a, b = _if_region(body, "fxnv10_installs(fxnv10_mode_cur)")
    inst = body[a:b]
    assert inst.startswith("{ _mesa_nvcombine_install(ctx); if (fxnv10_advertise(fxnv10_mode_cur, "
                           "fxem_scope, ctx->Extensions.ARB_texture_cube_map, "
                           "ctx->Extensions.ARB_texture_env_dot3)) {")
    raw = _norm(strip_comments(_body(dd, "fxDDInitExtensions")))
    i = raw.index('_mesa_enable_extension(ctx, "GL_NV_register_combiners"); fxnv10_adv = 1;')
    assert raw.index('_mesa_enable_extension(ctx, "GL_ARB_texture_cube_map");') < i
    assert raw.index('_mesa_enable_extension(ctx, "GL_ARB_texture_env_dot3");') < i
    # the installer is called from nowhere else, and it alone fills the dispatch slots (files
    # that do not name it are not scanned: some of Mesa's balance their braces only per #if arm)
    for p in fss.files_containing(_need(), SRC, "_mesa_nvcombine_install", ["src/mesa"]):
        if p.endswith(".c") and p != f"{GLIDE}/fxdd.c":
            assert not _sites(_src(SRC, p), "_mesa_nvcombine_install"), p
    nvc = _src(SRC, f"{MAIN}/nvcombine.c")
    inst = _norm(_code(_body(nvc, "_mesa_nvcombine_install")))
    assert inst == ("{ struct _glapi_table *exec = ctx->Exec; fxnv_init(&ctx->NVCombine); "
                    + " ".join(f"exec->{e} = _mesa_{e};" for e in ENTRY)
                    + " if (ctx->Save) _mesa_dlist_init_nvcombine(ctx->Save); }")
    for p in fss.files_containing(_need(), SRC, "_mesa_dlist_init_nvcombine", ["src/mesa"]):
        if p.endswith(".c") and p != f"{MAIN}/nvcombine.c":
            assert not _sites(_src(SRC, p), "_mesa_dlist_init_nvcombine"), p
    # GLcontext: the state is its last member, so no member before it moves
    mt = strip_comments(_src(SRC, f"{MAIN}/mtypes.h"))
    ctxrec = mt[mt.index("struct __GLcontextRec {"):]
    ctxrec = ctxrec[:_block_end(ctxrec, ctxrec.index("{"))]
    assert re.search(r"struct fxnv_state NVCombine;\s*\}$", ctxrec)
    assert "_mesa_calloc(sizeof(GLcontext))" in _norm(_body(_src(SRC, f"{MAIN}/context.c"),
                                                         "_mesa_create_context"))


def test_every_entry_point_checks_the_extension_first_and_a_no_change_returns_before_the_flush():
    nvc = _src(SRC, f"{MAIN}/nvcombine.c")
    macro = _norm(strip_comments(nvc)[strip_comments(nvc).index("#define NVC_ENTER"):])
    assert macro.startswith(
        '#define NVC_ENTER(ctx, name) \\ do { \\ if (!(ctx)->Extensions.NV_register_combiners) { '
        '\\ _mesa_error(ctx, GL_INVALID_OPERATION, \\ name "(GL_NV_register_combiners is not '
        'advertised)"); \\ return; \\ } \\ ASSERT_OUTSIDE_BEGIN_END(ctx); \\ } while (0)')
    for e in ENTRY:
        b = _norm(_code(_body(nvc, "_mesa_" + e)))
        decl = r"(?:GLfloat v\[4\]; |GLuint v, err; |GLuint err; |int changed; |GLuint err; int changed; )*"
        assert re.match(r"\{ GET_CURRENT_CONTEXT\(ctx\); " + decl + r"NVC_ENTER\(ctx, \"[ ]*\"\);",
                        b), (e, b[:160])
        raw = _norm(strip_comments(_body(nvc, "_mesa_" + e)))
        assert f'NVC_ENTER(ctx, "gl{e}");' in raw, e
    # the setters: validate, return when nothing changes, flush, commit - in that order
    for fn, call in (("nvc_param", "fxnv_set_param"), ("_mesa_CombinerInputNV", "fxnv_set_input"),
                     ("_mesa_CombinerOutputNV", "fxnv_set_output"),
                     ("_mesa_FinalCombinerInputNV", "fxnv_set_final")):
        b = _norm(_code(_body(nvc, fn)))
        i0 = b.index(call + "(")
        i1 = b.index("if (!changed) return;")
        i2 = b.index("FLUSH_VERTICES(ctx, _NEW_TEXTURE);")
        i3 = b.index("(void) " + call + "(")
        assert i0 < i1 < i2 < i3, fn
        assert re.search(re.escape(call) + r"\([^;]*, 0, &changed\)", b[i0:i1]), fn
        assert re.search(re.escape(call) + r"\([^;]*, 1, &changed\)", b[i3:]), fn
        assert b.count("FLUSH_VERTICES") == 1, fn
    get = _norm(_code(_body(nvc, "_mesa_nvcombine_get")))
    assert get.startswith("{ int c = 0, n; *color = 0; if (!ctx->Extensions.NV_register_combiners) "
                          "return 0;")
    # glEnable/glDisable: the extension before any write, no change before the flush
    en = _norm(_code(_body(_src(SRC, f"{MAIN}/enable.c"), "_mesa_set_enable")))
    assert ("case GL_REGISTER_COMBINERS_NV: CHECK_EXTENSION(NV_register_combiners, cap); "
            "if (!fxnv_set_enable(&ctx->NVCombine, state, 0)) return; "
            "FLUSH_VERTICES(ctx, _NEW_TEXTURE); (void) fxnv_set_enable(&ctx->NVCombine, state, 1); "
            "break;") in en
    hdr = _norm(strip_comments(_src(SRC, f"{MAIN}/enable.c")))
    assert ('#define CHECK_EXTENSION(EXTNAME, CAP) \\ if (!ctx->Extensions.EXTNAME) { \\ '
            '_mesa_error(ctx, GL_INVALID_ENUM, "gl%s(0x%x)", \\ state ? "Enable" : "Disable", '
            'CAP); \\ return; \\ }') in hdr
    ie = _norm(_code(_body(_src(SRC, f"{MAIN}/enable.c"), "_mesa_IsEnabled")))
    assert ("case GL_REGISTER_COMBINERS_NV: if (!ctx->Extensions.NV_register_combiners) { "
            "_mesa_error(ctx, GL_INVALID_ENUM, \"") in ie
    # the four Get forms: off, INVALID_ENUM and nothing written
    gc = _src(SRC, f"{MAIN}/get.c")
    for fn in ("_mesa_GetBooleanv", "_mesa_GetDoublev", "_mesa_GetFloatv", "_mesa_GetIntegerv"):
        b = _norm(_code(_body(gc, fn)))
        assert re.search(r"nvn = _mesa_nvcombine_get\(ctx, pname, nv, &nvColor\); "
                         r"if \(!nvn\) \{ _mesa_error\(ctx, GL_INVALID_ENUM, \"[ ]*\", pname\); "
                         r"break; \} for \(nvk = 0; nvk < nvn; nvk\+\+\) params\[nvk\] = ", b), fn
    # Push/PopAttrib: a node only while the extension is on; the enable group the same
    at = _src(SRC, f"{MAIN}/attrib.c")
    push = _norm(_code(_body(at, "_mesa_PushAttrib")))
    a, b = _if_region(push, "ctx->Extensions.NV_register_combiners")
    assert "new_attrib_node( ATTRIB_NV_COMBINERS )" in push[a:b]
    assert push.count("ATTRIB_NV_COMBINERS") == 1
    pe = _norm(_code(_body(at, "pop_enable_group")))
    a, b = _if_region(pe, "ctx->Extensions.NV_register_combiners")
    assert "GL_REGISTER_COMBINERS_NV" in _norm(strip_comments(_body(at, "pop_enable_group")))
    assert pe[a:b].startswith("{ TEST_AND_UPDATE(ctx->NVCombine.enabled ? GL_TRUE : GL_FALSE, "
                              "enable->RegisterCombiners,")
    pop = _norm(_code(_body(at, "_mesa_PopAttrib")))
    assert ("case ATTRIB_NV_COMBINERS: { const struct fxnv_state *nv = (const struct fxnv_state *) "
            "attr->data; if (fxnv_restore(&ctx->NVCombine, nv, 0)) { "
            "FLUSH_VERTICES(ctx, _NEW_TEXTURE); (void) fxnv_restore(&ctx->NVCombine, nv, 1); } } "
            "break;") in pop


def test_the_code_a_game_reaches_tests_only_what_the_switch_alone_can_set():
    """With RETROGL_NV10 unset, NVCombine.enabled is 0 for good (calloc'd; only glEnable after
    CHECK_EXTENSION, a pushed node - only pushed while the extension is on - and the installer
    write it), and FXD3S_NV_ZERO is set only under it. So every new test below is false there."""
    dd = _norm(_code(_body(_src(SRC, f"{GLIDE}/fxdd.c"), "fx_check_IsInHardware")))
    a, b = _if_region(dd, "ctx->NVCombine.enabled")
    nv = dd[a:b]
    assert nv == ("{ if (fxnv_s1_fallback(ctx->Color.ColorMask[RCOMP], ctx->Color.ColorMask[GCOMP], "
                  "ctx->Color.ColorMask[BCOMP]) == FXNV_S1_DROP) { fxMesa->d3state = FXD3S_SKIP; "
                  "fxMesa->d3why = FXD3_WHY_NV_UNKNOWN; fxMesa->s2split = GL_FALSE; return 0; } "
                  "fxMesa->d3state = FXD3S_NV_ZERO; }")
    # the 0.1.93 cube/DOT3 classifier is the else: not asked under combiners (section 5.4)
    assert dd[b:].startswith(" else if (((ctx->Texture.Unit[0]._ReallyEnabled | "
                             "ctx->Texture.Unit[1]._ReallyEnabled) & TEXTURE_CUBE_BIT)")
    old = _norm(_code(_body(_src(BASE, f"{GLIDE}/fxdd.c"), "fx_check_IsInHardware")))
    assert old.count("if (((ctx->Texture.Unit[0]._ReallyEnabled | ctx->Texture.Unit[1]."
                     "_ReallyEnabled) & TEXTURE_CUBE_BIT)") == 1
    # order: render mode, stencil, NV, the frame-buffer tests, the NV exit, the texture tests
    i_rm = dd.index("return FX_FALLBACK_RENDER_MODE;")
    i_st = dd.rindex("return FX_FALLBACK_STENCIL;")
    i_db = dd.index("return FX_FALLBACK_DRAW_BUFFER;")
    i_cm = dd.index("return FX_FALLBACK_COLORMASK;")
    i_ex = dd.index("if (fxMesa->d3state == FXD3S_NV_ZERO) return 0;")
    i_tx = dd.index("return FX_FALLBACK_TEXTURE_MAP;")
    assert i_rm < i_st < a < i_db < i_cm < i_ex < i_tx
    assert dd.count("FXD3S_NV_ZERO") == 2 and "d3state = FXD3S_NONE" in dd[:a]
    # fxCheckIsInHardware: the conversion only under combiners
    tr = _norm(_code(_body(_src(SRC, f"{GLIDE}/fxtris.c"), "fxCheckIsInHardware")))
    a, b = _if_region(tr, "ctx->NVCombine.enabled", kw="else if")
    assert tr.count("FXD3S_NV_ZERO") == 2 and all(a < m.start() < b for m in
                                                   re.finditer("FXD3S_NV_ZERO", tr))
    # the whole block (review F4: a prefix let `newfallback = 0;` go unpinned) - a converted bit
    # is dropped from newfallback, so the software fallback is never taken under combiners
    assert tr[a:b] == ("{ const int act = fxnv_s1_convert(newfallback, FX_FALLBACK_RENDER_MODE, "
                       "ctx->Color.ColorMask[RCOMP], ctx->Color.ColorMask[GCOMP], "
                       "ctx->Color.ColorMask[BCOMP]); if (act == FXNV_S1_DROP) { fxMesa->d3state "
                       "= FXD3S_SKIP; fxMesa->d3why = FXD3_WHY_NV_SOFT; fxMesa->s2split = "
                       "GL_FALSE; } else if (act == FXNV_S1_ZERO) fxMesa->d3state = FXD3S_NV_ZERO; "
                       "if (act) { newfallback = 0; fxnv_soft++; } if (fxMesa->d3state == "
                       "FXD3S_NV_ZERO) fxnv_zero++; }")
    # ... and the cleared newfallback is what the context takes
    assert tr[b:].startswith(" fxMesa->fallback = newfallback;")
    # it hangs off the face-mode drop (0.1.94), which d3state FXD3S_CUBE alone reaches
    assert tr[:a].rstrip().endswith("{ fxMesa->d3state = FXD3S_SKIP; fxMesa->d3why = "
                                    "FXD3_WHY_CF_SOFT; newfallback = 0; } else if "
                                    "(ctx->NVCombine.enabled)")
    # only those two places set the state
    for p in _files(SRC, GLIDE):
        if p.endswith(".c"):
            code = _code(_src(SRC, p))
            n = len(re.findall(r"d3state\s*=\s*FXD3S_NV_ZERO", code))
            assert n == {f"{GLIDE}/fxdd.c": 1, f"{GLIDE}/fxtris.c": 1}.get(p, 0), p
    # ... and the driver only reads NVCombine.enabled
    for p in _files(SRC, GLIDE):
        code = _code(_src(SRC, p))
        assert re.findall(r"[\w>.-]*NVCombine[\w.]*", code) == (
            ["ctx->NVCombine.enabled"] if p in (f"{GLIDE}/fxdd.c", f"{GLIDE}/fxtris.c") else []), p
    # the per-state readers of the state the conversion sets
    su = _norm(_code(_body(_src(SRC, f"{GLIDE}/fxsetup.c"), "fxSetupTexture_NoLock")))
    assert "if (fxMesa->d3state == FXD3S_NV_ZERO) { fxSetupTextureNvZero_NoLock(ctx); return; }" in su
    vb = _norm(_code(_body(_src(SRC, f"{GLIDE}/fxvb.c"), "fxChooseVertexState")))
    assert ("fxd3_emit_units(ctx->Texture._EnabledUnits, fxMesa->d3state == FXD3S_DOT3, "
            "fxMesa->d3state == FXD3S_DOT3V || fxMesa->d3state == FXD3S_NV_ZERO);") in vb
    # the why-chain: two more else-ifs on the skip path, before the catch-all
    rp = _norm(_code(_body(_src(SRC, f"{GLIDE}/fxtris.c"), "fxRunPipeline")))
    assert ("else if (fxMesa->d3why == FXD3_WHY_NV_UNKNOWN) fxnv_unknown++; else if (fxMesa->d3why "
            "== FXD3_WHY_NV_SOFT) fxnv_softdrop++; else fxcm_skipped++;") in rp
    # the write PushAttrib(GL_ENABLE_BIT) gained: one byte, read back only while the extension is on
    push = _norm(_code(_body(_src(SRC, f"{MAIN}/attrib.c"), "_mesa_PushAttrib")))
    assert push.count("attr->RegisterCombiners = ctx->NVCombine.enabled ? GL_TRUE : GL_FALSE;") == 1


def test_the_s1_zero_setup_writes_source_alpha_0_untextured():
    su = _norm(_code(_body(_src(SRC, f"{GLIDE}/fxsetup.c"), "fxSetupTextureNvZero_NoLock")))
    assert su == ("{ fxMesaContext fxMesa = FX_CONTEXT(ctx); if (fxMesa->HaveCmbExt) { "
                  "fx_sh_grColorCombineExt(fxMesa, GR_CMBX_ITRGB, GR_FUNC_MODE_X, GR_CMBX_ZERO, "
                  "GR_FUNC_MODE_ZERO, GR_CMBX_ZERO, FXTRUE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE); "
                  "fx_sh_grAlphaCombineExt(fxMesa, GR_CMBX_ZERO, GR_FUNC_MODE_ZERO, GR_CMBX_ZERO, "
                  "GR_FUNC_MODE_ZERO, GR_CMBX_ZERO, FXFALSE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE); } "
                  "else { grColorCombine(GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, "
                  "GR_COMBINE_LOCAL_ITERATED, GR_COMBINE_OTHER_NONE, FXFALSE); "
                  "grAlphaCombine(GR_COMBINE_FUNCTION_ZERO, GR_COMBINE_FACTOR_NONE, "
                  "GR_COMBINE_LOCAL_ITERATED, GR_COMBINE_OTHER_NONE, FXFALSE); } "
                  "fxMesa->lastUnitsMode = FX_UM_NONE; }")


def _comments(ref, path, name):
    """[(offset, comment text normalised)] of every comment inside a function's body."""
    text = _src(ref, path)
    hits = [(a, b) for f, a, b in _functions(_code(text)) if f == name]
    assert len(hits) == 1, f"{len(hits)} definitions of {name}"
    a, b = hits[0]
    return [(a + mm.start(), _norm(mm.group(1)))
            for mm in re.finditer(r"/\*(.*?)\*/", text[a:b], re.S)]


def test_the_s1_zero_setup_says_what_each_combine_gives():
    """Review F6: bfda3c6's one comment called the colour combine all zero - it passes the
    iterated colour (ITRGB, not inverted, times 1 - 0); only alpha is 0. Each call now carries a
    comment saying what it gives, on the call it describes."""
    st = f"{GLIDE}/fxsetup.c"
    name = "fxSetupTextureNvZero_NoLock"
    got = _comments(SRC, st, name)
    assert [c for _, c in got] == [
        "colour, (A + B) * C + D: (ITRGB + 0) * (1 - 0) + 0, the iterated colour",
        "alpha, (A + B) * C + D: (0 + 0) * 0 + 0 = 0, source alpha 0",
        "colour LOCAL, the local colour being the iterated one; alpha ZERO"]
    text = _src(SRC, st)
    calls = [text.index(k, got[0][0]) for k in ("fx_sh_grColorCombineExt(", "fx_sh_grAlphaCombineExt(",
                                                "grColorCombine(")]
    assert got[0][0] < calls[0] < got[1][0] < calls[1] < got[2][0] < calls[2]
    # the reviewed text, and that nothing but comments changed (the code test above pins the code)
    assert [c for _, c in _comments(STAMP, st, name)] == [
        "(A + B) * C + D with every operand zero, C not inverted: 0"]
    assert _norm(_code(_body(_src(SRC, st), name))) == _norm(_code(_body(_src(STAMP, st), name)))


# ---- the switch --------------------------------------------------------------------------------

def test_the_switch_is_read_once_at_load_and_its_markers_are_words_it_reads():
    st = _src(SRC, f"{GLIDE}/fxsetup.c")
    for p in _files(SRC, GLIDE):
        code = strip_comments(_src(SRC, p))
        n = len(re.findall(r'getenv\(\s*"RETROGL_NV10"\s*\)', code))
        assert n == (1 if p == f"{GLIDE}/fxsetup.c" else 0), p
    body = _norm(strip_comments(_body(st, "fxDoom3ReadSwitches")))
    assert body.endswith('fxnv10_mode_cur = fxnv10_mode(getenv("RETROGL_NV10"), &fxnv10_known); }')
    assert _sites(st, "getenv")["fxDoom3ReadSwitches"] == 19
    assert _sites(_src(BASE, f"{GLIDE}/fxsetup.c"), "getenv")["fxDoom3ReadSwitches"] == 18
    assert re.findall(r"^int fxnv10_mode_cur\b.*$", strip_comments(st), re.M) == [
        "int fxnv10_mode_cur = FXNV_OFF, fxnv10_known = 1, fxnv10_adv = 0;"]
    for p in _files(SRC, GLIDE):
        code = _code(_src(SRC, p))
        sets = re.findall(r"\b(fxnv10_mode_cur|fxnv10_adv)\s*=[^=]", code)
        want = {f"{GLIDE}/fxsetup.c": ["fxnv10_mode_cur", "fxnv10_mode_cur", "fxnv10_adv"],
                f"{GLIDE}/fxdd.c": ["fxnv10_adv"]}.get(p, [])
        assert sorted(sets) == sorted(want), (p, sets)
    # fxDoom3ReadSwitches runs once per process
    assert sum(_sites(_src(SRC, p), "fxDoom3ReadSwitches")[f]
               for p in _files(SRC, GLIDE) if p.endswith(".c")
               for f in _sites(_src(SRC, p), "fxDoom3ReadSwitches")) == sum(
        sum(_sites(_src(BASE, p), "fxDoom3ReadSwitches").values())
        for p in _files(BASE, GLIDE) if p.endswith(".c"))
    # the fxcaps.h markers: the four modes and off, default off; each a word fxnv10_mode reads
    caps = fss.declared_markers(_src(SRC, f"{GLIDE}/fxcaps.h"), "RETROGL_")
    nv = sorted(m for m in caps if "RETROGL_NV10=" in m)
    assert nv == sorted(["RETROGL_CAP:RETROGL_NV10=0", "RETROGL_CAP:RETROGL_NV10=flat",
                         "RETROGL_CAP:RETROGL_NV10=ratio", "RETROGL_CAP:RETROGL_NV10=fold",
                         "RETROGL_CAP:RETROGL_NV10=nospec", "RETROGL_DEFAULT:RETROGL_NV10=0"])
    words = set(re.findall(r'fxnv10_word\(e, "([^"]*)"\)',
                           _body(_src(SRC, f"{GLIDE}/fxnv10.h"), "fxnv10_mode")))
    assert words == {"", "0", "off", "flat", "1", "on", "ratio", "fold", "nospec"}
    assert {m.split("=", 1)[1] for m in nv} <= words
    assert not [m for m in fss.declared_markers(_src(BASE, f"{GLIDE}/fxcaps.h"), "RETROGL_")
                if "NV10" in m]
    # the log line names the mode, the scope and whether it is advertised - from the facts
    # fxDDInitExtensions decides cube maps and DOT3 on (the Wine run checks the five outcomes)
    cc = _norm(strip_comments(_body(_src(SRC, f"{GLIDE}/fxapi.c"), "fxMesaCreateContext")))
    i = cc.index('rgl_log("nv10: mode %s%s, scope %s (%s RETROGL_EMULATE\'s scope) - %s '
                 '(fxnv10.h)", fxnv10_mode_name(fxnv10_mode_cur), fxnv10_known ? "" : ')
    assert cc.rindex("const int nv_cube = fxem_scope && fxcm_mode_cur != FXCM_OFF; "
                     "const int nv_dot3 = fxem_scope && fxd3_mode_cur != FXD3_OFF && "
                     "fxMesa->HaveCmbExt;", 0, i) < i
    ie = _norm(strip_comments(_body(_src(SRC, f"{GLIDE}/fxdd.c"), "fxDDInitExtensions")))
    assert ('if (fxem_scope) { if (fxcm_mode_cur != FXCM_OFF) { _mesa_enable_extension(ctx, '
            '"GL_ARB_texture_cube_map"); } if (fxd3_mode_cur != FXD3_OFF && fxMesa->HaveCmbExt) { '
            '_mesa_enable_extension(ctx, "GL_ARB_texture_env_dot3");') in ie
    assert ie.count('"GL_ARB_texture_cube_map"') == 1 and ie.count('"GL_ARB_texture_env_dot3"') == 1
    # the totals line only where the extension was advertised
    dc = _norm(strip_comments(_body(_src(SRC, f"{GLIDE}/fxapi.c"), "fxMesaDestroyContext")))
    assert 'if (fxnv10_adv) rgl_log("nv10 totals: RETROGL_NV10=%s (S1, no classifier)' in dc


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
        return True
    return xmm and mn in ("movd", "movq")


def test_the_sse2_check_knows_sse2_from_sse1():
    sse2 = [("addsd", "%xmm1,%xmm0"), ("movsd", "0x10(%esp),%xmm0"), ("mulpd", "%xmm1,%xmm0"),
            ("ucomisd", "%xmm1,%xmm0"), ("paddd", "%xmm1,%xmm0"), ("pxor", "%xmm0,%xmm0"),
            ("movdqu", "%xmm0,(%eax)"), ("movd", "%eax,%xmm0"), ("movq", "%xmm0,(%eax)"),
            ("pmuludq", "%mm1,%mm0"), ("cvtsi2sd", "%eax,%xmm0"), ("cvttsd2si", "%xmm0,%eax"),
            ("cvtps2pd", "%xmm0,%xmm1"), ("mfence", ""), ("lfence", "")]
    sse1 = [("addss", "%xmm1,%xmm0"), ("movss", "(%eax),%xmm0"), ("mulps", "%xmm1,%xmm0"),
            ("movups", "%xmm0,(%eax)"), ("cvtsi2ss", "%eax,%xmm0"), ("cvttss2si", "%xmm0,%eax"),
            ("prefetcht0", "(%eax)"), ("sfence", ""), ("paddd", "%mm1,%mm0"),
            ("movd", "%eax,%mm0"), ("pshufw", "$0x0,%mm1,%mm0"), ("pfadd", "%mm1,%mm0")]
    assert [i for i in sse2 if not _sse2(*i)] == []
    assert [i for i in sse1 if _sse2(*i)] == []


def _disasm(path):
    """{function: [(address, mnemonic, operands)]} from objdump -d."""
    out = subprocess.run([MOBJDUMP, "-d", "--no-show-raw-insn", str(path)],
                         capture_output=True, text=True, check=True).stdout
    funcs, cur = {}, None
    for ln in out.splitlines():
        mm = re.match(r"^([0-9a-f]+) <([^>]+)>:$", ln)
        if mm:
            cur = funcs.setdefault(mm.group(2), [])
            continue
        mm = re.match(r"^\s*([0-9a-f]+):\s+(\S+)\s*(.*)$", ln)
        if mm and cur is not None:
            mn, ops = mm.group(2), mm.group(3)
            if mn in ("rep", "repz", "repnz", "lock", "data16") and ops:
                mn, _, ops = ops.partition(" ")
            cur.append((int(mm.group(1), 16), mn, ops.strip()))
    return funcs


def _need_dll():
    if not DLL.exists():
        pytest.skip(f"{DLL} absent (it is never committed) - the candidate DLL was NOT checked")
    if not (MOBJDUMP and MNM):
        pytest.skip("no i686-w64-mingw32-objdump/nm - the candidate DLL was NOT checked")
    data = DLL.read_bytes()
    assert hashlib.md5(data).hexdigest()[:8] == "3451e92b", "not the candidate DLL"
    return data


def test_the_candidate_dll_carries_the_build_and_no_sse2():
    data = _need_dll()
    assert b"[voodoo-cleanroom 0.1.107-nv10]" in data
    assert b"[voodoo-cleanroom 0.1.105]" not in data
    assert b"nv10: mode %s%s, scope %s (%s RETROGL_EMULATE's scope) - %s (fxnv10.h)" in data
    assert b"RETROGL_CAP:RETROGL_NV10=nospec" in data and b"RETROGL_DEFAULT:RETROGL_NV10=0" in data
    out = subprocess.run([MNM, str(DLL)], capture_output=True, text=True, check=True).stdout
    syms = {p[2] for p in (ln.split() for ln in out.splitlines()) if len(p) == 3 and p[1] in "tT"}
    for s in ("__mesa_CombinerInputNV@24", "__mesa_CombinerOutputNV@40",
              "__mesa_FinalCombinerInputNV@16", "__mesa_GetCombinerOutputParameterivNV@16",
              "__mesa_nvcombine_install", "__mesa_nvcombine_get", "__mesa_dlist_init_nvcombine",
              "_fxCheckIsInHardware", "_fxDDInitExtensions"):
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
        mm = re.match(r"\s*DLL Name:\s*(\S+)", ln)
        if mm:
            dll = mm.group(1).lower()
            continue
        if dll is None:
            continue
        mm = re.match(r"\s+[0-9a-f]{8}\s+(?:<none>|\d+)\s+[0-9a-f]+\s+(\S+)\s*$", ln)
        if mm:
            res.add((dll, mm.group(1)))
        elif re.match(r"\S", ln):
            dll = None
    return res


def _exports(path):
    out = subprocess.run([MOBJDUMP, "-p", str(path)], capture_output=True, text=True,
                         check=True).stdout
    names, on = set(), False
    for ln in out.splitlines():
        if ln.startswith("[Ordinal/Name Pointer] Table"):
            on = True
            continue
        if on:
            mm = re.match(r"\s+\[\s*\d+\] \+base\[\s*\d+\]\s+[0-9a-f]+\s+(\S+)\s*$", ln)
            if mm:
                names.add(mm.group(1))
            elif not ln.strip():
                on = False
    return names


def test_the_candidate_dll_imports_and_exports_what_0_1_105_does():
    _need_dll()
    if not DLL105.exists():
        pytest.skip(f"{DLL105} absent - the import and export tables were NOT compared")
    mine, theirs = _imports(DLL), _imports(DLL105)
    assert len(theirs) == 195, "0.1.105's import table was not read"
    per = collections.Counter(d for d, _ in theirs)
    assert per == {"gdi32.dll": 17, "kernel32.dll": 43, "msvcrt.dll": 52, "user32.dll": 16,
                   "glide3x.dll": 67}, per
    assert mine == theirs, (sorted(mine - theirs), sorted(theirs - mine))
    ex, ex105 = _exports(DLL), _exports(DLL105)
    assert len(ex105) > 900 and {"gl" + e for e in ENTRY} <= ex105
    assert ex == ex105, (sorted(ex - ex105), sorted(ex105 - ex))


def test_the_evidence_folder_holds_what_its_md5sums_say():
    sums = EVID / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1222/icdnv10/MD5SUMS absent - NOT checked")
    n = 0
    for line in sums.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        md5, name = line.split(None, 1)
        name = name.strip().lstrip("*")
        p = EVID / name
        if name.endswith(".dll"):
            assert md5[:8] in name, f"{name}: its name does not carry its md5"
        if not p.exists():
            continue                                   # a DLL is untracked: not in a plain clone
        assert hashlib.md5(p.read_bytes()).hexdigest() == md5, name
        n += 1
    if not n:
        pytest.skip("perf_1222/icdnv10: no file MD5SUMS names is in this checkout - NOT checked")


# ==== S2: the matcher, the per-draw counts and RETROGL_NV10_TRACE (2026-12-22) ===================
#
# Two more commits on retro3dfx-0107-nv10, after S1's cff1231 (not pushed):
#
#   c0b482e  fxnvmatch.h: the matcher of the design's section 5.4, pure C - which of DOOM 3's five
#            combiner programs a state computes under a colour mask, the structural cache, the
#            units each kind reads (the native test's pin, tests/native/fxnvmatch_pin.h; the
#            rules run in tests/native/test_icd_nv10_match.c against nvref.h)
#   883994f  fxnvdraw.c and its wiring: fxnvClassify in the place of the cube/DOT3 classifier
#            while the combiners are on, the seven texture-rule exemptions of section 5.4,
#            fxnvNoteFallback after the S1 conversion (section 5.5's soft), fxnvInstall and
#            fxnvDestroy, RETROGL_NV10_TRACE (section 5.1) and the per-kind "nv10 totals" line
#
# The DLL is eb55aa08 (built from 883994f; superseded by 16d935a0, built from the review's
# 436316a - the last section of this file). Its behaviour runs under Wine
# (voodoo-cleanroom/tools/nv10s2_wine.sh, nv10s2_probe.c, nv10s2_check.py). This file checks what
# a run cannot: the commits change only what they say; with RETROGL_NV10 unset nothing new is
# reachable (every new call sits behind fxnv10_installs or NVCombine.enabled); each exemption is
# the last conjunct of exactly the seven rules the design names, and no other rule moved; the DLL
# imports and exports what 0.1.105's does and holds no SSE2. The S2 checks SKIP loudly on a clone
# without c0b482e..883994f.

MATCH = "c0b482e7cf22c1ae842e6b459290943e3250b574"     # fxnvmatch.h
S2 = "883994f127981d345b33c2748db3746577a60743"        # fxnvdraw.c and the wiring: the branch head
S2REFS = REFS + (MATCH, S2)
EVID2 = CR / "vcr-kmd/evidence/perf_1222/icdnv10s2"
DLL2 = EVID2 / "opengl32_retail_v0.1.107-nv10_eb55aa08.dll"
DLL2_MD5 = "eb55aa08114678eb11d70e9ec78c7787"
EXEMPT = " && !FXD3S_IS_NV(fxMesa->d3state)"


@functools.lru_cache(maxsize=None)
def _clone2():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in S2REFS):
            return c
    return None


def _need2():
    c = _clone2()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{MATCH[:8]}..{S2[:8]} (branch {BRANCH}, on S1's {ROUND[:8]}) - the ICD "
                    "0.1.107-nv10 S2 source checks did NOT run")
    return c


@functools.lru_cache(maxsize=None)
def _src2(ref, path):
    return fss.show(_need2(), ref, path)


def _files2(ref, path):
    rc, out = _git(_need2(), "ls-tree", "-r", "--name-only", ref, path + "/")
    assert rc == 0
    return tuple(p for p in out.split() if p.endswith((".c", ".h")))


def _diff_lines(c, a, b, path):
    rc, d = _git(c, "diff", "-U0", a, b, "--", path)
    assert rc == 0
    return [ln for ln in d.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]


def test_s2_the_commits_change_what_they_say_and_nothing_else():
    c = _need2()
    assert [_parent(c, r) for r in (MATCH, S2)] == [ROUND, MATCH]
    g = lambda *n: {f"{GLIDE}/{x}" for x in n}                       # noqa: E731
    assert _changed(c, ROUND, MATCH) == g("fxnvmatch.h")
    assert _changed(c, MATCH, S2) == g("fxapi.c", "fxdd.c", "fxdrv.h", "fxnvdraw.c",
                                       "fxtris.c") | {"src/mesa/Makefile.mgw"}
    # the build's FX=1 source list gained the one file (the ICD is built with FX=1)
    assert _diff_lines(c, MATCH, S2, "src/mesa/Makefile.mgw") == [
        "-\tdrivers/glide/fxlsplit.c", "+\tdrivers/glide/fxlsplit.c \\", "+\tdrivers/glide/fxnvdraw.c"]
    mk = _src2(S2, "src/mesa/Makefile.mgw")
    i = mk.index("ifeq ($(FX),1)\nDRIVER_SOURCES = \\")        # the driver list, not the flags
    fx = mk[i:mk.index("ifeq ($(ICD),1)", i)]
    assert "drivers/glide/fxnvdraw.c" in fx and mk.count("fxnvdraw.c") == 1
    # small and local for the later merge with retro3dfx-0106-quality (which conflicts in fxdd.c's
    # build-tag line and fxsetup.c's switch block): S2 touches neither
    assert f"{GLIDE}/fxsetup.c" not in _changed(c, ROUND, S2)
    tag = re.compile(r"^static const char rgl_build_tag\[\] = .*$", re.M)
    assert tag.findall(_src2(S2, f"{GLIDE}/fxdd.c")) == tag.findall(_src2(ROUND, f"{GLIDE}/fxdd.c")) \
        == ['static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10]";']
    # fxnv10.h (S1's state, the S1 fallback) is untouched: S2 reads it, never changes it
    assert f"{GLIDE}/fxnv10.h" not in _changed(c, ROUND, S2)
    # no binary: C source and the one Makefile line
    assert all(p.endswith((".c", ".h")) for p in _changed(c, ROUND, S2) - {"src/mesa/Makefile.mgw"})


def test_s2_the_pin_is_the_forks_fxnvmatch_h_and_the_new_files_are_ours():
    pin = (NATIVE / "fxnvmatch_pin.h").read_bytes()
    assert pin == _src2(S2, f"{GLIDE}/fxnvmatch.h").encode("latin-1"), (
        "tests/native/fxnvmatch_pin.h differs from the fork's fxnvmatch.h - copy it again")
    assert _src2(MATCH, f"{GLIDE}/fxnvmatch.h") == _src2(S2, f"{GLIDE}/fxnvmatch.h")
    # pure C: its one include is fxnv10.h (whose pin sits beside it), and only when not yet in
    hdr = strip_comments(pin.decode("latin-1"))
    assert re.findall(r"^\s*#\s*include\s*(\S+)", hdr, re.M) == ['"fxnv10.h"']
    assert re.search(r"#ifndef FXNV10_H\s*#include \"fxnv10.h\"\s*#endif", hdr)
    # no Mesa, Glide or GL type: the host test compiles it on its own
    assert not re.search(r"\bGL(?:enum|uint|int|float|boolean|context)\b|\bGr\w+_t\b|\bctx->", hdr)
    for path in (f"{GLIDE}/fxnvmatch.h", f"{GLIDE}/fxnvdraw.c"):
        t = _src2(S2, path)
        assert "Our own code (MIT" in t[:600] or "MIT licence" in t[:600], f"{path}: no MIT statement"
        assert not re.search(r"\bGNU\b|General Public License|\bGPL\b", t), path
        assert _git(_need2(), "cat-file", "-e", f"{ROUND}:{path}")[0] != 0, f"{path} is not new"


# every name S2 added that code can reach, beside S1's (fxnvdraw.c is all new, as nvcombine.c)
NVREF2 = NVREF + r"|\bFXD3S_IS_NV\b|\bnvm\b"


def _nvrefs2():
    """S1's map (NVREFS) with S2's changes, each named."""
    m = {f: {k: dict(v) for k, v in d.items()} for f, d in NVREFS.items()}
    # the totals line moved to fxnvdraw.c; fxapi.c calls it where fxnv10_installs()
    m["fxapi.c"]["fxMesaDestroyContext"] = {"fxnv10_installs": 1, "fxnv10_mode_cur": 1,
                                            "fxnvDestroy": 1}
    # fxnvInstall, inside the fxnv10_installs block, told whether the extension is advertised
    m["fxdd.c"]["fxDDInitExtensions"].update(fxnvInstall=1, NV_register_combiners=1)
    # the classifier in the NV block, the NV exit before the texture rules gone, seven exemptions
    m["fxdd.c"]["fx_check_IsInHardware"] = {"FXD3S_IS_NV": 7, "FXD3S_NV_ZERO": 1,
                                            "FXD3_WHY_NV_UNKNOWN": 1, "NVCombine": 1,
                                            "fxnvClassify": 1, "fxnv_s1_fallback": 1}
    # the fallback bits, inside the NV conversion
    m["fxtris.c"]["fxCheckIsInHardware"]["fxnvNoteFallback"] = 1
    return m


def _nv_map2(ref):
    out = {}
    for p in _files2(ref, "src/mesa"):
        if not p.endswith(".c") or p in (f"{MAIN}/nvcombine.c", f"{GLIDE}/fxnvdraw.c"):
            continue
        t = _src2(ref, p)
        if not re.search(NVREF2, t):
            continue
        r = _refs(t, NVREF2)
        if r:
            out[p.rsplit("/", 1)[1]] = r
    return out


def test_s2_every_new_reference_is_where_it_is_pinned():
    # old: at S1's head the wider pattern finds exactly S1's map (no IS_NV, no nvm anywhere)
    assert _nv_map2(ROUND) == NVREFS
    got, want = _nv_map2(S2), _nvrefs2()
    assert got == want, sorted(set(got) ^ set(want)) or {
        f: (got.get(f), want.get(f)) for f in got if got.get(f) != want.get(f)}


def test_s2_the_classifier_sits_where_section_5_4_puts_it():
    new = _norm(_code(_body(_src2(S2, f"{GLIDE}/fxdd.c"), "fx_check_IsInHardware")))
    old = _norm(_code(_body(_src2(ROUND, f"{GLIDE}/fxdd.c"), "fx_check_IsInHardware")))
    blk = ("if (fxnv_s1_fallback(ctx->Color.ColorMask[RCOMP], ctx->Color.ColorMask[GCOMP], "
           "ctx->Color.ColorMask[BCOMP]) == FXNV_S1_DROP) { fxMesa->d3state = FXD3S_SKIP; "
           "fxMesa->d3why = FXD3_WHY_NV_UNKNOWN; fxMesa->s2split = GL_FALSE; return 0; } "
           "fxMesa->d3state = FXD3S_NV_ZERO; }")
    a, b = _if_region(new, "ctx->NVCombine.enabled")
    assert new[a:b] == "{ fxnvClassify(ctx); " + blk                  # S2: classified first
    a0, b0 = _if_region(old, "ctx->NVCombine.enabled")
    assert old[a0:b0] == "{ " + blk                                   # S1: no classifier
    # ... in the place of the cube/DOT3 classifier, which stays the else (never under combiners)
    assert new[b:].startswith(" else if (((ctx->Texture.Unit[0]._ReallyEnabled | "
                              "ctx->Texture.Unit[1]._ReallyEnabled) & TEXTURE_CUBE_BIT)")
    # ... after the render-mode and stencil tests (fxtris.c classifies a draw those return)
    assert new.index("return FX_FALLBACK_RENDER_MODE;") < new.rindex("return FX_FALLBACK_STENCIL;") < a
    # S1's exit before the texture rules is gone: an NV draw now meets them, with the exemptions
    exit_ = "if (fxMesa->d3state == FXD3S_NV_ZERO) return 0;"
    assert exit_ in old and exit_ not in new
    # nothing else in the function changed
    assert new.replace(EXEMPT, "").replace("{ fxnvClassify(ctx); ", "{ ", 1) \
        == old.replace(" " + exit_, "")
    # the state the exemptions test: FXD3S_NV_ZERO only (S3 adds the program states)
    dh = strip_comments(_src2(S2, f"{GLIDE}/fxdrv.h"))
    assert re.findall(r"#define FXD3S_IS_NV\(st\) .*", dh) == [
        "#define FXD3S_IS_NV(st) ((st) == FXD3S_NV_ZERO)"]
    assert "FXD3S_IS_NV" not in _src2(ROUND, f"{GLIDE}/fxdrv.h")


def _drop_if0(text):
    """The text with every `#if 0` ... `#endif` region blanked (newlines kept): dead code is not
    a rule."""
    out, depth = [], 0
    for ln in text.split("\n"):
        s = ln.strip()
        if depth:
            if re.match(r"#\s*if", s):
                depth += 1
            elif re.match(r"#\s*endif", s):
                depth -= 1
            out.append("")
        elif re.match(r"#\s*if\s+0\b", s):
            depth = 1
            out.append("")
        else:
            out.append(ln)
    return "\n".join(out)


def _ifs(nb):
    """[(cond, region_start, region_end)] of every `if (...)` in a normalised body."""
    res = []
    for m in re.finditer(r"\bif \(", nb):
        k, d = m.end() - 1, 0
        for j in range(k, len(nb)):
            d += {"(": 1, ")": -1}.get(nb[j], 0)
            if d == 0:
                break
        cond, r, d = nb[k + 1:j], j + 1, 0
        for e in range(r, len(nb)):
            ch = nb[e]
            d += {"(": 1, ")": -1}.get(ch, 0)
            if d == 0 and ch == "{":
                end = _block_end(nb, e)
                break
            if d == 0 and ch == ";":
                end = e + 1
                break
        res.append((cond, r, end))
    return res


def _top_ops(cond):
    """The operators at parenthesis depth 0 of a condition."""
    d, out, i = 0, [], 0
    while i < len(cond):
        ch = cond[i]
        d += {"(": 1, ")": -1}.get(ch, 0)
        if d == 0 and cond[i:i + 2] in ("&&", "||"):
            out.append(cond[i:i + 2])
            i += 2
            continue
        if d == 0 and ch == "?":
            out.append("?")
        i += 1
    return out


def _texture_rules(ref):
    """[(bit, exempted)] of every live `return FX_FALLBACK_*` after the colour-mask test: exempted
    when its innermost if's condition ends with the exemption as a top-level conjunct."""
    nb = _norm(_code(_body(_drop_if0(_src2(ref, f"{GLIDE}/fxdd.c")), "fx_check_IsInHardware")))
    i0 = nb.index("return FX_FALLBACK_COLORMASK;") + 1
    ifs = _ifs(nb)
    out = []
    for m in re.finditer(r"return FX_FALLBACK_(\w+);", nb[i0:]):
        p = i0 + m.start()
        own = [x for x in ifs if x[1] <= p < x[2]]
        cond = max(own, key=lambda x: x[1])[0]
        ex = cond.endswith(EXEMPT) and \
            "||" not in _top_ops(cond) and "?" not in _top_ops(cond)
        assert cond.count("FXD3S_IS_NV") == (1 if ex else 0), cond
        out.append((m.group(1), ex))
    return out


def test_s2_each_exemption_is_the_last_conjunct_of_the_seven_rules_the_design_names():
    rules = _texture_rules(S2)
    assert rules == [("TEXTURE_MAP", True),        # unit 0's target (a cube on unit 0)
                     ("TEXTURE_ENV", True),        # fxcb_unit_served (an unserved combine)
                     ("TEXTURE_MAP", True),        # unit 1's target (P2/P4's normalisation cube)
                     ("TEXTURE_ENV", True),        # unit 0 BLEND before Voodoo 2
                     ("TEXTURE_BORDER", False),    # unit 0's border: converted, counted soft
                     ("TEXTURE_ENV", True),        # unit 1 BLEND before Voodoo 2
                     ("TEXTURE_BORDER", False),    # unit 1's border: converted, counted soft
                     ("TEXTURE_MULTI", True),      # two environments the board cannot combine
                     ("TEXTURE_MULTI", False),     # more units than TMUs: converted, counted soft
                     ("TEXTURE_ENV", True)]        # one-TMU BLEND
    # old: S1 had no exemption (an NV draw left before these rules), the same ten rules
    assert _texture_rules(ROUND) == [(b, False) for b, _ in rules]
    # the analysis sees a misplaced exemption: first instead of last, or under a top-level ||
    assert not ("!FXD3S_IS_NV(fxMesa->d3state) && a".endswith(EXEMPT))
    assert "||" in _top_ops("a || b && !FXD3S_IS_NV(fxMesa->d3state)")
    assert _top_ops("(a || b) && c") == ["&&"]
    nb = _norm(_code("void f(void)\n{\n   if (a)\n      if (b && c) { return 1; }\n   if (d) x;\n}\n"))
    assert [(c, nb[r:e]) for c, r, e in _ifs(nb)] == [
        ("a", " if (b && c) { return 1; }"), ("b && c", " { return 1; }"), ("d", " x;")]
    # #if 0 code is no rule: fxdd.c holds one (the one-TMU blend rule), blanked here
    raw = _body(_src2(S2, f"{GLIDE}/fxdd.c"), "fx_check_IsInHardware")
    assert "!fxMesa->haveTwoTMUs && ctx->Color.BlendEnabled" in raw
    assert "!fxMesa->haveTwoTMUs && ctx->Color.BlendEnabled" not in _drop_if0(raw)


def test_s2_the_hooks_run_only_under_combiners_or_where_the_switch_installed_them():
    """With RETROGL_NV10 unset: fxnvInstall and fxnvDestroy are behind fxnv10_installs, which is
    false there; fxnvClassify and fxnvNoteFallback are behind NVCombine.enabled, which only an
    advertised extension can set (S1's tests); fxnv_run is put into the pipeline only by
    fxnvInstall. So no new code runs on any path a game reaches."""
    sites = {}
    for p in _files2(S2, GLIDE):
        if p.endswith(".c"):
            t = _src2(S2, p)
            for name in ("fxnvInstall", "fxnvClassify", "fxnvNoteFallback", "fxnvDestroy"):
                for f, n in _sites(t, name).items():
                    sites[(p.rsplit("/", 1)[1], f, name)] = n
    assert sites == {("fxdd.c", "fxDDInitExtensions", "fxnvInstall"): 1,
                     ("fxdd.c", "fx_check_IsInHardware", "fxnvClassify"): 1,
                     ("fxnvdraw.c", "fxnvNoteFallback", "fxnvClassify"): 1,
                     ("fxtris.c", "fxCheckIsInHardware", "fxnvNoteFallback"): 1,
                     ("fxapi.c", "fxMesaDestroyContext", "fxnvDestroy"): 1}
    # fxnvInstall: the last statement of the fxnv10_installs block, told what was advertised
    ie = _norm(_code(_body(_src2(S2, f"{GLIDE}/fxdd.c"), "fxDDInitExtensions")))
    a, b = _if_region(ie, "fxnv10_installs(fxnv10_mode_cur)")
    assert ie[a:b].endswith("fxnv10_adv = 1; } fxnvInstall(ctx, ctx->Extensions.NV_register_combiners); }")
    old = _norm(_code(_body(_src2(ROUND, f"{GLIDE}/fxdd.c"), "fxDDInitExtensions")))
    a0, b0 = _if_region(old, "fxnv10_installs(fxnv10_mode_cur)")
    assert old[a0:b0].endswith("fxnv10_adv = 1; } }") and "fxnvInstall" not in old
    # fxnvDestroy: where fxnv10_installs, in the place of S1's totals line
    dc = _norm(_code(_body(_src2(S2, f"{GLIDE}/fxapi.c"), "fxMesaDestroyContext")))
    a, b = _if_region(dc, "fxnv10_installs(fxnv10_mode_cur)")
    assert dc[a:b] == "fxnvDestroy(fxMesa);"
    od = _norm(_code(_body(_src2(ROUND, f"{GLIDE}/fxapi.c"), "fxMesaDestroyContext")))
    assert "if (fxnv10_adv) rgl_log(" in od and "fxnv10_adv" not in dc
    # fxnvNoteFallback: inside the NV conversion, given the bits before they are cleared
    tr = _norm(_code(_body(_src2(S2, f"{GLIDE}/fxtris.c"), "fxCheckIsInHardware")))
    a, b = _if_region(tr, "ctx->NVCombine.enabled", kw="else if")
    assert tr[a:b].startswith("{ const int act = fxnv_s1_convert(newfallback, FX_FALLBACK_RENDER_MODE, "
                              "ctx->Color.ColorMask[RCOMP], ctx->Color.ColorMask[GCOMP], "
                              "ctx->Color.ColorMask[BCOMP]); fxnvNoteFallback(ctx, newfallback, act); "
                              "if (act == FXNV_S1_DROP) {")
    assert tr[a:b].index("fxnvNoteFallback") < tr[a:b].index("newfallback = 0;")
    ot = _norm(_code(_body(_src2(ROUND, f"{GLIDE}/fxtris.c"), "fxCheckIsInHardware")))
    assert tr.replace("fxnvNoteFallback(ctx, newfallback, act); ", "") == ot
    # the pipeline hook: one new assignment, in fxnvInstall, only where advertised or traced
    nd = _src2(S2, f"{GLIDE}/fxnvdraw.c")
    hook = re.compile(r"RunPipeline\s*=[^=]")
    for p in _files2(S2, GLIDE):
        if p.endswith(".c"):
            n_new = len(hook.findall(_code(_src2(S2, p))))
            n_old = len(hook.findall(_code(_src2(ROUND, p)))) if p != f"{GLIDE}/fxnvdraw.c" else 0
            assert n_new == n_old + (1 if p == f"{GLIDE}/fxnvdraw.c" else 0), p
    inst = _norm(_code(_body(nd, "fxnvInstall")))
    a, b = _if_region(inst, "advertised || nvt_f")
    assert inst[a:b] == ("{ if (!nvd_prev) nvd_prev = tnl->Driver.RunPipeline; if "
                         "(tnl->Driver.RunPipeline == nvd_prev) tnl->Driver.RunPipeline = fxnv_run; }")
    # the wrapper calls the pipeline first, then only reads; it counts only under combiners
    run = _norm(_code(_body(nd, "fxnv_run")))
    assert run.startswith("{ fxMesaContext fxMesa = FX_CONTEXT(ctx); int nv, act; nvd_prev(ctx); "
                          "nv = ctx->NVCombine.enabled != 0; if (!nv && !nvt_f) return;")
    # the trace: read once per process, in fxnvInstall alone
    for p in _files2(S2, GLIDE):
        code = strip_comments(_src2(S2, p))
        n = len(re.findall(r'getenv\(\s*"RETROGL_NV10_TRACE(?:_MB)?"\s*\)', code))
        assert n == (2 if p == f"{GLIDE}/fxnvdraw.c" else 0), p
    assert _sites(nd, "getenv") == {"fxnvInstall": 2}
    assert re.search(r"TNL_CONTEXT\(ctx\); if \(!nvt_read\) \{ const char \*p = getenv\(\" *\"\); nvt_read = 1; if "
                     r"\(p && \*p\) \{ const char \*mb = getenv\(", inst)
    # the matcher's memory: the context's last member, NULL (calloc'd) until fxnvInstall
    for ref, last in ((S2, r"struct fxnvm_ctx \*nvm;"), (ROUND, r"char rendererString\[96\];")):
        dh = strip_comments(_src2(ref, f"{GLIDE}/fxdrv.h"))
        rec = dh[dh.index("struct tfxMesaContext\n{"):]
        rec = rec[:_block_end(rec, rec.index("{"))]
        assert re.search(last + r"\s*\}$", rec), ref[:8]
    assert "fxMesa = (fxMesaContext)CALLOC_STRUCT(tfxMesaContext);" in _src2(S2, f"{GLIDE}/fxapi.c")
    assert _sites(nd, "CALLOC") == {"fxnvInstall": 1} and _sites(nd, "FREE") == {"fxnvDestroy": 1}


def test_s2_the_totals_line_and_the_trace_records_are_the_documented_ones():
    nd = _src2(S2, f"{GLIDE}/fxnvdraw.c")
    code = strip_comments(nd)
    # the record tags the writer emits: X (install, destroy, a context switch), C (a call), K
    # (every glClear, whatever its mask - not a frame mark: the review's F2, below), S (GL state),
    # N (combiner state), D (a draw), T (truncated)
    tags = set(re.findall(r"nvt_put\(ctx, '([A-Z])'", code)) | set(re.findall(r"nvt_write\('([A-Z])'", code))
    assert tags == {"X", "C", "K", "S", "N", "D"}
    joined = re.sub(r'"\s*"', "", code)                    # adjacent literals, as the compiler joins them
    # T: written once, by nvt_write itself, when the cap is reached
    assert joined.count('"T %lu truncated: RETROGL_NV10_TRACE_MB=%lu reached, nothing after this '
                        'line is traced\\n"') == 1
    tags.add("T")
    assert joined.count('"# retrogl nv10 trace v1 - exe %s, RETROGL_NV10=%s, at most %lu MB '
                        '(icdnv10s2/README.md)\\n"') == 1
    # the README the header names documents every record (S0e parses the trace from it)
    readme = EVID2 / "README.md"
    if not readme.exists():
        pytest.skip(f"{readme} absent - the trace format's documentation was NOT checked")
    doc = readme.read_text()
    assert "# retrogl nv10 trace v1 - exe <exe>, RETROGL_NV10=<mode>, at most <n> MB" in doc
    for t in sorted(tags):
        assert re.search(r"^\| `%s <seq> " % t, doc, re.M), f"record {t} is not documented"
    # the totals line names every kind, reason and action the writer counts
    tot = re.search(r'rgl_log\("nv10 totals: (.*?)",\s*fxnv10_mode_name', nd, re.S).group(1)
    tot = re.sub(r'"\s*"', "", tot)
    for w in ("falloff %lu", "bump_l %lu", "spec %lu", "amb %lu", "color %lu (modulate %lu, "
              "inverse %lu, ignore %lu)", "unknown %lu", "why: s2 %lu, form %lu, unit0 %lu, "
              "unit1 %lu, soft %lu", "to software %lu (must be 0)", "unknown programs (first 8): %s",
              "classifier: %lu lookup(s), %lu miss(es)", "soft %lu"):
        assert w in tot, w
    assert "nv10 totals: RETROGL_NV10=%s (S1, no classifier)" not in nd             # S1's line


def _need_s2dll(path, md5):
    if not path.exists():
        pytest.skip(f"{path} absent (it is never committed) - that S2 DLL was NOT checked")
    if not (MOBJDUMP and MNM):
        pytest.skip("no i686-w64-mingw32-objdump/nm - the S2 DLL was NOT checked")
    data = path.read_bytes()
    assert hashlib.md5(data).hexdigest() == md5, f"{path.name}: not that S2 candidate DLL"
    return data


def _need_dll2():
    return _need_s2dll(DLL2, DLL2_MD5)


def test_s2_the_dll_carries_the_build_the_trace_and_no_sse2():
    _s2_dll_checks(DLL2, DLL2_MD5)


def _s2_dll_checks(path, md5):
    """What both S2 DLLs carry (eb55aa08 from 883994f, 16d935a0 from the review's 436316a)."""
    data = _need_s2dll(path, md5)
    assert b"[voodoo-cleanroom 0.1.107-nv10]" in data and b"[voodoo-cleanroom 0.1.105]" not in data
    for s in (b"# retrogl nv10 trace v1 - exe %s, RETROGL_NV10=%s, at most %lu MB (icdnv10s2/README.md)\n",
              b"nv10 totals: RETROGL_NV10=%s (S2: classified, drawn by S1's rule - no program on "
              b"the card yet)",
              b"nv10: RETROGL_NV10_TRACE=%s - every combiner call and every draw is traced "
              b"(format v1), at most %lu MB",
              b"RETROGL_NV10_TRACE", b"RETROGL_NV10_TRACE_MB",
              b"GL_NV_register_combiners ADVERTISED. S2: every draw under combiners is classified "
              b"and counted (fxnvmatch.h)"):
        assert s in data, s
    assert b"(S1, no classifier)" not in data                    # S1's totals line is gone
    if DLL.exists():                                             # ... and was in S1's DLL
        s1 = DLL.read_bytes()
        assert b"(S1, no classifier)" in s1 and b"nv10 trace v1" not in s1
    out = subprocess.run([MNM, str(path)], capture_output=True, text=True, check=True).stdout
    syms = {p[2]: p[1] for p in (ln.split() for ln in out.splitlines()) if len(p) == 3}
    for s in ("_fxnvInstall", "_fxnvClassify", "_fxnvNoteFallback", "_fxnvDestroy"):
        assert syms.get(s) == "T", s
    assert syms.get("_fxnv_run") == "t"                          # static: only fxnvInstall hooks it
    funcs = _disasm(path)
    n = sum(len(v) for v in funcs.values())
    assert len(funcs) > 3000 and n > 200000, "the DLL was not disassembled"
    assert {"_fxnvClassify", "_fxnvInstall", "_fxnv_run"} <= set(funcs)
    bad = sorted({f for f, v in funcs.items() for i in v if _sse2(i[1], i[2])})
    assert bad == [], f"SSE2 in {bad[:20]}"


def test_s2_the_dll_imports_and_exports_what_0_1_105_does():
    _s2_dll_tables(DLL2, DLL2_MD5)


def _s2_dll_tables(path, md5):
    _need_s2dll(path, md5)
    if not DLL105.exists():
        pytest.skip(f"{DLL105} absent - the import and export tables were NOT compared")
    mine, theirs = _imports(path), _imports(DLL105)
    assert len(theirs) == 195 and collections.Counter(d for d, _ in theirs) == {
        "gdi32.dll": 17, "kernel32.dll": 43, "msvcrt.dll": 52, "user32.dll": 16, "glide3x.dll": 67}
    assert mine == theirs, (sorted(mine - theirs), sorted(theirs - mine))
    ex, ex105 = _exports(path), _exports(DLL105)
    assert len(ex105) > 900 and ex == ex105, (sorted(ex - ex105), sorted(ex105 - ex))


def test_s2_the_evidence_folder_holds_what_its_md5sums_say():
    sums = EVID2 / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1222/icdnv10s2/MD5SUMS absent - NOT checked")
    n, names = 0, []
    for line in sums.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        md5, name = line.split(None, 1)
        name = name.strip().lstrip("*")
        names.append(name)
        p = EVID2 / name
        if name.endswith(".dll"):
            assert md5[:8] in name, f"{name}: its name does not carry its md5"
        if not p.exists():
            continue                                   # a DLL is untracked: not in a plain clone
        assert hashlib.md5(p.read_bytes()).hexdigest() == md5, name
        n += 1
    # both S2 DLLs: 883994f's (superseded) and the review's 436316a's (the candidate)
    assert "README.md" in names and DLL2.name in names and DLL3.name in names
    if not n:
        pytest.skip("perf_1222/icdnv10s2: no file MD5SUMS names is in this checkout - NOT checked")


# ==== the S2 review's fixes (2026-12-22) ==========================================================
#
# One more commit on retro3dfx-0107-nv10, after S2's 883994f (not pushed):
#
#   436316a  fxnvdraw.c and fxdrv.h. Review F2: the trace's K line is written for every glClear,
#            whatever its mask (the code never changed; its comments, and the README's K row,
#            called it the frame mark - and DOOM 3 clears the stencil alone before each shadowed
#            light). Review F3: S2 moved the totals line from fxapi.c to fxnvdraw.c and left S1's
#            counters (fxnv_zero, fxnv_unknown, fxnv_softdrop) counted by fxtris.c and printed by
#            nothing; fxnvDestroy prints them again, and fxdrv.h says in a comment that
#            FXD3_WHY_NV_UNKNOWN marks every draw S1's colour-mask rule drops, a COLOR one too
#            (fxdd.c is left alone: the later merge with retro3dfx-0106-quality conflicts there)
#
# The DLL is 16d935a0 (built from 436316a). Review F1 (six one-line mutants of fxnvmatch.h's key
# and liveness code survived the native test) is a test change only: tests/native/
# test_icd_nv10_match.c's last two tests. These checks SKIP loudly on a clone without 436316a.

S2FIX = "436316ab4b36c0753f835a1974bd5189fd186c93"     # review F2 and F3: the branch head
S2FIXREFS = S2REFS + (S2FIX,)
DLL3 = EVID2 / "opengl32_retail_v0.1.107-nv10_16d935a0.dll"
DLL3_MD5 = "16d935a01413855e0319abebc65cb59e"
S1CTR = ("fxnv_zero", "fxnv_unknown", "fxnv_softdrop")
S1TAIL = ("; S1's counters: %lu check(s) ending in source alpha 0, %lu draw(s) dropped by S1's "
          "colour-mask rule (they write R, G or B, whatever their kind), %lu dropped after a "
          "software-fallback bit")
# the K row the review found (S2's README, line 203): the frame mark
K_ROW_S2 = ("| `K <seq> Clear 0x<mask>` | after each `glClear` | the frame mark: the mask in hex, "
            "`0x4500` for colour, depth and stencil. The file is flushed. |")


@functools.lru_cache(maxsize=None)
def _clone3():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in S2FIXREFS):
            return c
    return None


def _need3():
    c = _clone3()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{S2FIX[:8]} (branch {BRANCH}, on S2's {S2[:8]}) - the S2 review's source "
                    "checks did NOT run")
    return c


@functools.lru_cache(maxsize=None)
def _src3(ref, path):
    return fss.show(_need3(), ref, path)


def _files3(ref, path):
    rc, out = _git(_need3(), "ls-tree", "-r", "--name-only", ref, path + "/")
    assert rc == 0
    return tuple(p for p in out.split() if p.endswith((".c", ".h")))


def _comment_text(text):
    """A file's comment text, normalised: the ' * ' leaders of block comments dropped."""
    parts = re.findall(r"/\*(.*?)\*/", text, re.S)
    return _norm(" ".join(re.sub(r"\n[ \t]*\*(?!/)", " ", p) for p in parts))


def _call(text, at):
    """The arguments of the call whose name ends at text[at] (the '(' follows), split at top-level
    commas, a string literal kept whole (a ',' or ')' inside one is text), and the end of the call."""
    args, cur, d, i = [], [], 0, text.index("(", at)
    while True:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            cur.append(text[i:j + 1])
            i = j + 1
            continue
        if ch == "(":
            d += 1
            if d == 1:
                i += 1
                continue
        elif ch == ")":
            d -= 1
            if d == 0:
                args.append("".join(cur))
                return [_norm(a) for a in args], i + 1
        elif ch == "," and d == 1:
            args.append("".join(cur))
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1


def _totals_call(ref):
    """fxnvDestroy's totals line at ref: (its format, adjacent literals joined as the compiler
    joins them; its arguments; the body with the call cut out)."""
    b = _body(_src3(ref, f"{GLIDE}/fxnvdraw.c"), "fxnvDestroy")    # comments blanked, strings kept
    i = b.index('rgl_log("nv10 totals: ')
    args, end = _call(b, i + len("rgl_log"))
    fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', args[0]))
    return fmt, args[1:], _norm(b[:i] + "@" + b[end:])


def test_s2r_the_review_commit_changes_only_what_it_says():
    c = _need3()
    assert _parent(c, S2FIX) == S2
    assert _changed(c, S2, S2FIX) == {f"{GLIDE}/fxnvdraw.c", f"{GLIDE}/fxdrv.h"}
    # small and local for the later merge with retro3dfx-0106-quality: fxdd.c and fxsetup.c, where
    # that merge already conflicts, are untouched since S1's head
    assert not {f"{GLIDE}/fxdd.c", f"{GLIDE}/fxsetup.c"} & _changed(c, S2, S2FIX)
    # fxdrv.h: comments only (code, literals and preprocessor lines equal), and the one comment
    # change is the note on what FXD3_WHY_NV_UNKNOWN means since S2 (review F3), whole, after
    # S1's comment on FXD3S_NV_ZERO
    dh = f"{GLIDE}/fxdrv.h"
    old, new = _src3(S2, dh), _src3(S2FIX, dh)
    assert old != new and _norm(strip_comments(old)) == _norm(strip_comments(new))
    note = ("[S2] The name is S1's: S2 classifies first, yet still drops by S1's rule alone, so "
            "FXD3_WHY_NV_UNKNOWN marks every draw under combiners that writes R, G or B - a COLOR "
            "one too - and means \"dropped by S1's colour-mask rule\", not \"an unknown program\". "
            "fxtris.c counts it in fxnv_unknown, which fxnvdraw.c's totals line prints as that "
            "(with fxnv_zero and fxnv_softdrop, S1's other counters)")
    at = "(fxCheckIsInHardware: swrast has no combiners)"
    assert _comment_text(old).count(at) == 1 and "[S2]" not in _comment_text(old)
    assert _comment_text(new) == _comment_text(old).replace(at, at + ". " + note, 1)
    # fxnvdraw.c: every block but fxnvDestroy equal with its string literals (a K format or a
    # trace header changed would show), and the text between the blocks too
    nd = f"{GLIDE}/fxnvdraw.c"
    ta, tb = _src3(S2, nd), _src3(S2FIX, nd)
    ka, kb = strip_comments(ta), strip_comments(tb)
    fa, fb = _functions(_code(ta)), _functions(_code(tb))
    assert [n for n, _, _ in fa] == [n for n, _, _ in fb]
    assert [n for (n, i, j), (_, k, m) in zip(fa, fb)
            if _norm(ka[i:j]) != _norm(kb[k:m])] == ["fxnvDestroy"]

    def outside(t, f):
        return _norm("".join(t[j:k] for j, k in zip([0] + [e for _, _, e in f],
                                                     [b for _, b, _ in f] + [len(t)])))
    assert outside(ka, fa) == outside(kb, fb)
    # fxnvDestroy: the totals line gained S1's three counters at its end, nothing else changed
    f2, a2, rest2 = _totals_call(S2)
    f3, a3, rest3 = _totals_call(S2FIX)
    assert f3 == f2 + S1TAIL and a3 == a2 + list(S1CTR) and rest3 == rest2
    assert f2.endswith("; %lu conversion(s))") and a2[-1] == "fxnv_soft"


def test_s2r_s1s_counters_are_printed_where_they_are_counted():
    """Review F3: S2 left fxnv_zero, fxnv_unknown and fxnv_softdrop counted and printed by
    nothing; 436316a prints each once, in fxnvDestroy's totals line, with the conversion %lu
    (they are unsigned long)."""
    def uses(ref):
        out = {}
        for p in _files3(ref, GLIDE):
            if p.endswith(".c"):
                r = _refs(_src3(ref, p), r"\bfxnv_(?:zero|unknown|softdrop)\b(?:\s*\+\+)?")
                r.pop(None, None)                              # fxsetup.c's three definitions
                if r:
                    out[p.rsplit("/", 1)[1]] = r
        return out
    counted = {"fxtris.c": {"fxRunPipeline": {"fxnv_unknown++": 1, "fxnv_softdrop++": 1},
                            "fxCheckIsInHardware": {"fxnv_zero++": 1}}}
    each = {n: 1 for n in S1CTR}
    assert uses(ROUND) == dict(counted, **{"fxapi.c": {"fxMesaDestroyContext": each}})   # S1
    assert uses(S2) == counted                                       # S2: counted, never read
    assert uses(S2FIX) == dict(counted, **{"fxnvdraw.c": {"fxnvDestroy": each}})       # the fix
    # declared unsigned long (fxdrv.h), printed as such: as many conversions as arguments, the
    # last three %lu for the three counters
    dh = strip_comments(_src3(S2FIX, f"{GLIDE}/fxdrv.h"))
    assert re.findall(r"extern unsigned long fxnv_zero, fxnv_unknown, fxnv_soft, fxnv_softdrop;",
                      dh)
    for ref in (S2, S2FIX):
        fmt, args, _ = _totals_call(ref)
        conv = [m for m in re.findall(r"%(?:%|l?[udx]|s)", fmt) if m != "%%"]
        assert len(conv) == len(args), (ref[:8], len(conv), len(args))
    assert conv[-3:] == ["%lu"] * 3 and args[-3:] == list(S1CTR)
    # the counters' sites are S1's: the same increments, in the same functions, at every ref
    for ref in (ROUND, S2, S2FIX):
        tr = _code(_src3(ref, f"{GLIDE}/fxtris.c"))
        assert len(re.findall(r"\bfxnv_(?:zero|unknown|softdrop)\s*\+\+", tr)) == 3, ref[:8]


def test_s2r_k_is_written_for_every_clear():
    """Review F2: nvt_Clear writes K for every glClear, whatever its mask (the code is S2's: the
    comments called K the frame mark); a K only for colour or depth clears would hide DOOM 3's
    per-light stencil clears from S0e's parser."""
    nd = f"{GLIDE}/fxnvdraw.c"
    want = ("{ GET_CURRENT_CONTEXT(ctx); char b[48]; nvt_o.Clear(mask); _snprintf(b, sizeof(b), "
            "\"Clear 0x%x\", (unsigned) mask); b[sizeof(b) - 1] = '\\0'; nvt_put(ctx, 'K', b); "
            "if (nvt_f && !nvt_cut) fflush(nvt_f); }")
    for ref in (S2, S2FIX):
        t = _src3(ref, nd)
        assert _norm(_body(t, "nvt_Clear")) == want, ref[:8]
        # the one K writer, and the wrapper installed for glClear
        code = strip_comments(t)
        assert len(re.findall(r"nvt_put\(ctx, 'K'", code)) == 1, ref[:8]
        assert len(re.findall(r"NVT_WRAP\(x, Clear\);", code)) == 1, ref[:8]
    # the comments: S2's said frame mark; the fix's say a K for every clear, whatever its mask
    old, new = _comment_text(_src3(S2, nd)), _comment_text(_src3(S2FIX, nd))
    assert "glClear: the frame mark (K)" in old and "(a frame mark, and a flush)" in old
    assert "frame mark (K)" not in new and "(a frame mark, and a flush)" not in new
    assert "glClear (a K line for every clear, whatever its mask, and a flush - not a frame mark " \
           "by itself: DOOM 3 clears the stencil alone before each shadowed light" in new
    assert "glClear, whatever its mask: a K line, and the trace goes to the file. Not a frame " \
           "mark by itself" in new


def _k_row_ok(row):
    """The README's K row says what nvt_Clear does: a K for every glClear whatever its mask, the
    stencil-only 0x400 DOOM 3 writes per shadowed light, a view starting at the depth bit, no frame
    mark and no swap record."""
    return (all(w in row for w in ("after every `glClear`, whatever its mask", "`0x400` for the "
                                   "stencil alone", "Not a frame mark", "(`0x100`)",
                                   "the trace records no swap"))
            and "the frame mark" not in row)


def test_s2r_the_readme_documents_k_as_every_clear():
    readme = EVID2 / "README.md"
    if not readme.exists():
        pytest.skip(f"{readme} absent - the K row was NOT checked")
    rows = re.findall(r"^\| `K <seq> .*$", readme.read_text(), re.M)
    assert len(rows) == 1 and _k_row_ok(rows[0]), rows
    assert not _k_row_ok(K_ROW_S2)                   # the row the review found


def test_s2r_the_dll_carries_s1s_counters_and_no_sse2():
    """16d935a0 (436316a): what eb55aa08 carries, plus S1's counters on the totals line."""
    _s2_dll_checks(DLL3, DLL3_MD5)
    data = DLL3.read_bytes()
    line = b"%lu conversion(s))" + S1TAIL.encode("ascii")
    assert data.count(line) == 1
    if DLL2.exists():                                            # ... and eb55aa08 did not
        assert b"S1's counters:" not in DLL2.read_bytes()
    # nothing else moved: the same functions as eb55aa08 (a text symbol per function)
    if DLL2.exists():
        def text_syms(p):
            out = subprocess.run([MNM, str(p)], capture_output=True, text=True, check=True).stdout
            return {q[2] for q in (ln.split() for ln in out.splitlines())
                    if len(q) == 3 and q[1] in "Tt"}
        assert text_syms(DLL3) == text_syms(DLL2)


def test_s2r_the_dll_imports_and_exports_what_0_1_105_does():
    _s2_dll_tables(DLL3, DLL3_MD5)


# ==== NV10 stage S3 (2026-12-23) ==================================================================
#
# One commit on retro3dfx-0107-nv10, after the S2 review's 436316a (not pushed):
#
#   b7a040f  "NV10 S3: P1, A and P3/P5 drawn with programs of their own, P2 as the DOT3 pass with
#            a white primary, the palette owner".
#            - fxnvhw.h (new, pure C; the native test's pin tests/native/fxnvhw_pin.h): the state
#              each kind is drawn with, each state's Glide program, A's table and constant, and
#              the palette owner's keys;
#            - fxnvsetup.h (new, included by fxsetup.c alone): the texture setup of P1, A and
#              P3/P5, A's table through the palette record, P2's combine, and compile-time checks
#              that fxnvhw.h's mirrors are Glide's and the driver's numbers;
#            - fxdd.c: the draw's state from fxnvHwState where S1's rule was; the
#              combine-extension rule exempts a draw under combiners by the combiners themselves
#              (P2's state is FXD3S_DOT3, not an NV state);
#            - fxsetup.c: the palette owner at the DOT3 setup and at the render start, the NV
#              setup, P2's white colours with no light; fxsetup.h: P2's combine;
#            - fxvb.c: the units an NV state's vertices carry; fxtris.c: the units chosen again
#              after a state change that raised no vertex-setup bit;
#            - fxdrv.h: four program states, FXD3S_IS_NV over all five NV states, three context
#              members after nvm;
#            - fxnvdraw.c: fxnvHwState, fxnvEmitUnits, the program counts and the
#              "nv10 programs" line; fxapi.c: the ADVERTISED log line.
#
# The DLL is aed1d79c (built from b7a040f). The programs themselves run in
# tests/native/test_icd_nv10_hw.c (through the r04 integer model, against nvref.h) and in the real
# DLL under Wine (voodoo-cleanroom/tools/nv10s3_wine.sh, whose verdict is in the evidence folder);
# this part checks the commit, the wiring, the code the unset path reaches, and the DLL. These
# checks SKIP loudly on a clone without b7a040f.

S3 = "b7a040fea86f4fae1159486d67aa8a0b48c5c66d"
S3REFS = S2FIXREFS + (S3,)
DLL4 = EVID2 / "opengl32_retail_v0.1.107-nv10_aed1d79c.dll"
DLL4_MD5 = "aed1d79c01380289a1157257e473418b"
DLL105_MD5 = "a73eb2b53d134e16d83e492016f6dbf2"
WINE3 = EVID2 / "logs/s3/wine/results.txt"
S3FILES = ("fxapi.c", "fxdd.c", "fxdrv.h", "fxnvdraw.c", "fxnvhw.h", "fxnvsetup.h", "fxsetup.c",
           "fxsetup.h", "fxtris.c", "fxvb.c")
EXEMPT3 = " && !ctx->NVCombine.enabled"           # S3: the combine-extension rule's exemption
ADV_S2 = ("GL_NV_register_combiners ADVERTISED. S2: every draw under combiners is classified and "
          "counted (fxnvmatch.h), none is drawn as its program yet: one that writes R, G or B is "
          "dropped, any other is drawn untextured with source alpha 0")
ADV_S3 = ("GL_NV_register_combiners ADVERTISED. S3: every draw under combiners is classified and "
          "counted (fxnvmatch.h); P1, A and P3/P5 are drawn with programs of their own and P2 as "
          "the DOT3 pass (fxnvhw.h); P4 and any unknown program are not yet: one that writes R, G "
          "or B is dropped, any other is drawn untextured with source alpha 0")
TOT_S2 = "(S2: classified, drawn by S1's rule - no program on the card yet)"
TOT_S3 = ("(S3: P1, P2, A and P3/P5 drawn by programs of their own - the next line; P4 and unknown "
          "programs by S1's rule)")
PROG_S3 = ("nv10 programs: drawn p1 %lu, a %lu, a unpaletted %lu, p3/p5 %lu, p2 %lu, p2 per vertex "
           "%lu; texture setups p1 %lu, a %lu, a unpaletted %lu, p3/p5 %lu, p2 %lu; A's table sent "
           "%lu, kept %lu; DOT3 setups that found an NV table %lu (a P2's or an ARB draw's: each "
           "sends at its render start), DOT3 render starts with no light: after an NV table %lu "
           "(sent the last DOT3 key), P2 ones in the vertex mode %lu (drawn white); P2 draws whose "
           "primary colour is not white %lu (P2 reads none)")
PROG_ARGS = ["nvd_prog[0]", "nvd_prog[1]", "nvd_prog[2]", "nvd_prog[3]", "nvd_prog[4]",
             "nvd_prog[5]", "fxnv_setups[0]", "fxnv_setups[1]", "fxnv_setups[2]", "fxnv_setups[3]",
             "fxnv_setups[4]", "fxnv_amb_sent", "fxnv_amb_kept", "fxnv_p2_defer", "fxnv_p2_nolight",
             "fxnv_p2_white_n", "fxnv_p2tint"]


@functools.lru_cache(maxsize=None)
def _clone4():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in S3REFS):
            return c
    return None


def _need4():
    c = _clone4()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{S3[:8]} (branch {BRANCH}, on the S2 review's {S2FIX[:8]}) - the ICD "
                    "0.1.107-nv10 S3 source checks did NOT run")
    return c


@functools.lru_cache(maxsize=None)
def _src4(ref, path):
    return fss.show(_need4(), ref, path)


def _files4(ref, path):
    rc, out = _git(_need4(), "ls-tree", "-r", "--name-only", ref, path + "/")
    assert rc == 0
    return tuple(p for p in out.split() if p.endswith((".c", ".h")))


def _fspans(text):
    """[(name, start, end)] of every top-level { } block, its declaration included: start is the
    first code character after the previous top-level item (comments, preprocessor lines and
    literals blanked as in _code); name None for a block that is not a function body."""
    code = _code(text)
    out, depth, seg, opened = [], 0, 0, 0
    for i, ch in enumerate(code):
        if ch == "{":
            if depth == 0:
                opened = i
            depth += 1
        elif ch == "}":
            depth -= 1
            assert depth >= 0, "unbalanced }"
            if depth == 0:
                name, s = None, code[seg:opened].rstrip()
                if s.endswith(")"):
                    d, j = 0, len(s) - 1
                    while j >= 0:
                        d += {")": 1, "(": -1}.get(s[j], 0)
                        if d == 0:
                            break
                        j -= 1
                    mm = re.search(r"([A-Za-z_]\w*)\s*$", s[:j])
                    name = mm.group(1) if mm else None
                head = code[seg:opened]
                out.append((name, seg + len(head) - len(head.lstrip()), i + 1))
                seg = i + 1
        elif ch == ";" and depth == 0:
            seg = i + 1
    assert depth == 0, "unbalanced {"
    return out


def _fn_diff(old, new):
    """What changed between two versions of a C file, comments stripped, literals kept, each line's
    whitespace normalised: (changed, added, removed, (top_removed, top_added)) - the functions
    (declaration and body, by name; a second definition of a name is name#2) whose code differs,
    those only in the new or only in the old version, and the code lines outside every function
    that differ (a struct's members are outside)."""
    def parts(text):
        ks, fns, top, last, seen = strip_comments(text), {}, [], 0, collections.Counter()
        for name, a, b in _fspans(text):
            if not name:
                continue
            seen[name] += 1
            fns[name if seen[name] == 1 else f"{name}#{seen[name]}"] = _norm(ks[a:b])
            top.append(ks[last:a])
            last = b
        top.append(ks[last:])
        return fns, [x for x in (_norm(ln) for ln in "\n".join(top).split("\n")) if x]
    (fo, to), (fn, tn) = parts(old), parts(new)
    rem, add = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, to, tn, autojunk=False).get_opcodes():
        if op != "equal":
            rem += to[i1:i2]
            add += tn[j1:j2]
    return ({n for n in fo.keys() & fn.keys() if fo[n] != fn[n]}, set(fn) - set(fo),
            set(fo) - set(fn), (rem, add))


def _literals_joined(text):
    """The text with every run of adjacent string literals joined into one, as the compiler joins
    them."""
    lit = r'"(?:[^"\\\n]|\\.)*"'
    return re.sub(lit + r"(?:\s*" + lit + r")+",
                  lambda m: '"' + "".join(re.findall(r'"((?:[^"\\\n]|\\.)*)"', m.group(0))) + '"',
                  text)


def test_s3_the_scanner_finds_what_each_function_changed():
    old = ("#include \"a.h\"\nstatic int x;\nstatic void\nf(int a)\n{\n   g(a);\n}\n"
           "int h(void)\n{\n   return \"p\" \"q\";\n}\nstruct s { int m; };\n")
    new = ("#include \"a.h\"\n#include \"b.h\"\nstatic int x;\nstatic void\nf(int a)\n{\n   g(a + 1);\n}\n"
           "static int k(void)\n{\n   return 0;\n}\n"
           "int h(void)\n{\n   return \"p\" /* c */ \"q\";\n}\nstruct s { int m; int n; };\n")
    assert _fn_diff(old, new) == ({"f"}, {"k"}, set(), (["struct s { int m; };"],
                                                        ['#include "b.h"', "struct s { int m; int n; };"]))
    assert _fn_diff(new, old)[:3] == ({"f"}, set(), {"k"})
    assert _fn_diff(old, old) == (set(), set(), set(), ([], []))
    # a struct is no function: its block is file scope
    assert [(n, old[a:b]) for n, a, b in _fspans(old)] == [
        ("f", "static void\nf(int a)\n{\n   g(a);\n}"),
        ("h", 'int h(void)\n{\n   return "p" "q";\n}'), (None, "struct s { int m; }")]
    # the declaration belongs to its function: a changed return type is the function's
    assert _fn_diff(old, old.replace("static void\nf", "static int\nf"))[:3] == ({"f"}, set(), set())
    assert _literals_joined('x("a" "b"\n  "c", "d")') == 'x("abc", "d")'


def test_s3_the_commit_changes_what_it_says_and_nothing_else():
    c = _need4()
    assert _parent(c, S3) == S2FIX
    assert _changed(c, S2FIX, S3) == {f"{GLIDE}/{f}" for f in S3FILES}
    # two new headers and no new .c: the build's source list is S2's
    for f in ("fxnvhw.h", "fxnvsetup.h"):
        assert _git(c, "cat-file", "-e", f"{S2FIX}:{GLIDE}/{f}")[0] != 0, f"{f} is not new"
        assert _git(c, "cat-file", "-e", f"{S3}:{GLIDE}/{f}")[0] == 0, f
    assert "src/mesa/Makefile.mgw" not in _changed(c, S2FIX, S3)
    # S1's state and S2's matcher are read, never changed
    assert not {f"{GLIDE}/fxnv10.h", f"{GLIDE}/fxnvmatch.h"} & _changed(c, S2FIX, S3)
    # what each changed file changed, function by function (comments do not count)
    want = {
        "fxapi.c": ({"fxMesaCreateContext"}, set(), set(), ([], [])),
        "fxdd.c": ({"fx_check_IsInHardware"}, set(), set(), ([], [])),
        "fxsetup.c": ({"fxd3_palette_for_setup", "fxd3PaletteForDraw", "fxSetupTexture_NoLock"},
                      {"fxnv_p2_white"}, set(), ([], ['#include "fxnvsetup.h"'])),
        "fxsetup.h": ({"fxSetupTextureEnvNapalm_NoLock"}, set(), set(), ([], [])),
        "fxtris.c": ({"fxCheckIsInHardware"}, set(), set(), ([], [])),
        "fxvb.c": ({"fxChooseVertexState"}, {"fx_emit_units", "fxnvVertexUnits"}, set(), ([], [])),
        "fxnvdraw.c": ({"nvd_act", "nvd_count", "fxnv_run", "fxnvDestroy"},
                       {"nvd_paletted", "fxnvHwState", "fxnvEmitUnits"}, set(),
                       (['static const char *const nvd_actname[] = { "zero", "drop", "rm", "sw", '
                         '"hw", "?" };'],
                        ['#include "fxnvhw.h"', "static unsigned long nvd_prog[6];",
                         "#define NVD_P1 6", "#define NVD_A 7", "#define NVD_AV 8",
                         "#define NVD_P35 9", "#define NVD_P2 10", "#define NVD_P2V 11",
                         'static const char *const nvd_actname[] = { "zero", "drop", "rm", "sw", '
                         '"hw", "?",', '"p1", "a", "av", "p35", "p2", "p2v" };'])),
        "fxdrv.h": (set(), set(), set(),
                    (["#define FXD3S_IS_NV(st) ((st) == FXD3S_NV_ZERO)"],
                     ["GLuint d3palDot3Key;", "int d3palNvLq[3];", "GLuint nvSerial;",
                      "#define FXD3S_NV_FALLOFF 6", "#define FXD3S_NV_AMB 7",
                      "#define FXD3S_NV_AMBV 8", "#define FXD3S_NV_COLOR 9",
                      "#define FXD3S_IS_NV(st) ((st) >= FXD3S_NV_ZERO)", '#include "fxnvhw.h"',
                      "extern GLuint fxnvHwState(GLcontext *ctx, GLuint *why);",
                      "extern GLuint fxnvEmitUnits(GLuint st, GLuint enabled);",
                      "extern GLboolean fxnvVertexUnits(GLcontext *ctx);",
                      "extern unsigned long fxnv_amb_sent, fxnv_amb_kept, fxnv_p2_defer, "
                      "fxnv_p2_nolight,", "fxnv_p2tint, fxnv_p2_white_n,", "fxnv_setups[5];"])),
    }
    for f, w in want.items():
        assert _fn_diff(_src4(S2FIX, f"{GLIDE}/{f}"), _src4(S3, f"{GLIDE}/{f}")) == w, f
    # old: the S2 review changed fxnvdraw.c's fxnvDestroy and fxdrv.h's comments, nothing else
    assert _fn_diff(_src4(S2, f"{GLIDE}/fxnvdraw.c"), _src4(S2FIX, f"{GLIDE}/fxnvdraw.c")) == (
        {"fxnvDestroy"}, set(), set(), ([], []))
    assert _fn_diff(_src4(S2, f"{GLIDE}/fxdrv.h"), _src4(S2FIX, f"{GLIDE}/fxdrv.h")) == (
        set(), set(), set(), ([], []))
    # fxapi.c: the ADVERTISED line's text, and nothing else in fxMesaCreateContext
    bo = _literals_joined(_body(_src4(S2FIX, f"{GLIDE}/fxapi.c"), "fxMesaCreateContext"))
    bn = _literals_joined(_body(_src4(S3, f"{GLIDE}/fxapi.c"), "fxMesaCreateContext"))
    assert bo.count(f'"{ADV_S2}"') == 1 and ADV_S3 not in bo
    assert _norm(bn) == _norm(bo.replace(f'"{ADV_S2}"', f'"{ADV_S3}"'))
    # small and local for the later merge with retro3dfx-0106-quality, which conflicts in fxdd.c's
    # build-tag line and fxsetup.c's include block: both as at S2, and the switch reader too
    tag = re.compile(r"^static const char rgl_build_tag\[\] = .*$", re.M)
    assert tag.findall(_src4(S3, f"{GLIDE}/fxdd.c")) == tag.findall(_src4(S2FIX, f"{GLIDE}/fxdd.c")) \
        == ['static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10]";']
    head = "/* [retro3dfx] Glide state shadow cache."
    so, sn = _src4(S2FIX, f"{GLIDE}/fxsetup.c"), _src4(S3, f"{GLIDE}/fxsetup.c")
    assert so.count(head) == sn.count(head) == 1 and so[:so.index(head)] == sn[:sn.index(head)]
    assert _body(so, "fxDoom3ReadSwitches") == _body(sn, "fxDoom3ReadSwitches")
    # ... and the one new include sits beside fxsetup.h's, far below that block
    assert re.search(r'^#include "fxnvsetup.h"[^\n]*\n#include "fxsetup.h"', sn, re.M)
    assert "fxnvsetup.h" not in so
    # no binary: C source only
    assert all(p.endswith((".c", ".h")) for p in _changed(c, S2FIX, S3))


def test_s3_the_pin_is_the_forks_fxnvhw_h_and_the_new_files_are_ours():
    pin = (NATIVE / "fxnvhw_pin.h").read_bytes()
    assert pin == _src4(S3, f"{GLIDE}/fxnvhw.h").encode("latin-1"), (
        "tests/native/fxnvhw_pin.h differs from the fork's fxnvhw.h - copy it again")
    # old: no fxnvhw.h before S3 (the native test then has only the pin)
    assert _git(_need4(), "cat-file", "-e", f"{S2FIX}:{GLIDE}/fxnvhw.h")[0] != 0
    # pure C: its includes are fxd3pal.h and fxnvmatch.h (whose pins sit beside it), each only
    # when not yet in
    hdr = strip_comments(pin.decode("latin-1"))
    assert re.findall(r"^\s*#\s*include\s*(\S+)", hdr, re.M) == ['"fxd3pal.h"', '"fxnvmatch.h"']
    assert re.search(r'#ifndef FXD3PAL_H\s*#include "fxd3pal.h"\s*#endif', hdr)
    assert re.search(r'#ifndef FXNVMATCH_H\s*#include "fxnvmatch.h"\s*#endif', hdr)
    # no Mesa, Glide or GL type or call: the host test compiles it on its own
    assert not re.search(r"\bGL(?:enum|uint|int|float|boolean|ubyte|context)\b|\bGr\w+_t\b|"
                         r"\bFx(?:U32|Bool)\b|\bctx->|\bfxMesa\b|\bgr[A-Z]\w*\s*\(", hdr)
    # fxnvsetup.h, the half that calls Glide: included by fxsetup.c alone, once; fxnvhw.h by
    # fxdrv.h (after fxnv10.h), fxnvdraw.c and fxnvsetup.h
    inc = collections.defaultdict(set)
    for p in _files4(S3, GLIDE):
        for h in re.findall(r'^\s*#\s*include\s*"(fxnv(?:hw|setup)\.h)"', strip_comments(_src4(S3, p)), re.M):
            inc[h].add(p.rsplit("/", 1)[1])
    assert dict(inc) == {"fxnvsetup.h": {"fxsetup.c"},
                         "fxnvhw.h": {"fxdrv.h", "fxnvdraw.c", "fxnvsetup.h"}}
    dh = strip_comments(_src4(S3, f"{GLIDE}/fxdrv.h"))
    assert re.search(r'#include "fxnv10.h"\s*#include "fxnvhw.h"', dh)
    for path in (f"{GLIDE}/fxnvhw.h", f"{GLIDE}/fxnvsetup.h"):
        t = _src4(S3, path)
        assert "Our own code (MIT, like the" in _norm(t[:600]), f"{path}: no MIT statement"
        assert not re.search(r"\bGNU\b|General Public License|\bGPL\b", t), path
    # the lines S3 added to the other files carry no GPL text either
    for f in S3FILES:
        p = f"{GLIDE}/{f}"
        before = (set(_src4(S2FIX, p).splitlines())
                  if _git(_need4(), "cat-file", "-e", f"{S2FIX}:{p}")[0] == 0 else set())
        added = "\n".join(ln for ln in _src4(S3, p).splitlines() if ln not in before)
        assert added and not re.search(r"\bGNU\b|General Public License|\bGPL\b", added), f


def test_s3_fxnvhw_hs_mirrors_are_checked_against_glide_and_the_driver_at_compile_time():
    """fxnvhw.h is pure C, so it mirrors Glide's combine sources and modes and the driver's state
    and mode numbers; fxnvsetup.h, compiled into the DLL, checks every mirror against the real
    number (a negative array size fails the build). A mirror without a check would be a number
    nothing ties to Glide."""
    hw = strip_comments(_src4(S3, f"{GLIDE}/fxnvhw.h"))
    st = strip_comments(_src4(S3, f"{GLIDE}/fxnvsetup.h"))
    real = {"CMBX": "GR_CMBX_", "MODE": "GR_FUNC_MODE_", "ST": "FXD3S_", "D3": "FXD3_"}
    mirrors = re.findall(r"^#define FXNVH_(CMBX|MODE|ST|D3)_(\w+)\s", hw, re.M)
    assert len(mirrors) >= 25
    checks = re.findall(r"^FXNV_CHK\((\w+),(.*?)\);", st, re.S | re.M)
    assert [n for n, _ in checks] == ["cmbx_a", "cmbx_b", "cmbx_c", "mode", "st_a", "st_b", "why",
                                      "d3mode", "key"]
    text = _norm(" ".join(b for _, b in checks))
    for grp, name in mirrors:
        pair = rf"\bFXNVH_{grp}_{name} == {real[grp]}{name}\b"
        assert len(re.findall(pair, text)) == 1, f"FXNVH_{grp}_{name} unchecked"
    # whole names: a mirror checked against the wrong number (FXNVH_ST_DOT3 == FXD3S_DOT3V) holds
    # the right pair as a prefix, and a substring test took it for the check (py mutant W21)
    assert re.search(r"\bFXNVH_ST_DOT3 == FXD3S_DOT3\b", "FXNVH_ST_DOT3 == FXD3S_DOT3V") is None
    assert "FXNVH_ST_DOT3 == FXD3S_DOT3" in "FXNVH_ST_DOT3 == FXD3S_DOT3V"
    assert "#define FXNV_CHK(name, cond) typedef char fxnv_chk_##name[(cond) ? 1 : -1]" in _norm(st)
    # the kind tags may never meet a DOT3 key's bits, and the drop reason is the driver's
    assert "!(FXNVH_PAL_KIND & (FXD3P_KEY_RGB | FXD3P_KEY_VALID | FXD3P_KEY_COHERENT))" in text
    assert "FXNVH_WHY_UNKNOWN == FXD3_WHY_NV_UNKNOWN" in text
    # old: S2 had no mirror to check (the states were the driver's own, S1's FXD3S_NV_ZERO)
    assert not any(_git(_need4(), "cat-file", "-e", f"{S2FIX}:{GLIDE}/{f}")[0] == 0
                   for f in ("fxnvhw.h", "fxnvsetup.h"))


# every name S3 added that code can reach, beside S1's and S2's (fxnvdraw.c and the two new
# headers are all S2's or new)
NVREF3 = (NVREF2 + r"|\bFXNVH_\w+|\bFXD3S_NV_\w+|\bd3palDot3Key\b|\bd3palNvLq\b|\bnvSerial\b|"
          r"\bfx_emit_units\b")


def _nvrefs3():
    """S2's map (_nvrefs2) with S3's changes, each named."""
    m = _nvrefs2()
    # the state from fxnvHwState where S1's rule was; the combine-extension rule's exemption on
    # the combiners themselves (six d3state exemptions are left)
    m["fxdd.c"]["fx_check_IsInHardware"] = {"FXD3S_IS_NV": 6, "NVCombine": 2, "fxnvClassify": 1,
                                            "fxnvHwState": 1}
    # the NV setup for the program states; the palette owner; P2's white colours
    m["fxsetup.c"][None]["fxnv_p2_white"] = 1
    m["fxsetup.c"]["fxSetupTexture_NoLock"] = {"FXD3S_IS_NV": 1, "FXD3S_NV_ZERO": 1,
                                               "fxnvSetupTexture_NoLock": 1}
    m["fxsetup.c"]["fxd3_palette_for_setup"] = {"FXNVH_PAL_KIND": 1, "fxnv_p2_defer": 1}
    m["fxsetup.c"]["fxd3PaletteForDraw"] = {"FXNVH_PAL_KIND": 1, "NVCombine": 1,
                                            "d3palDot3Key": 1, "fxnv_p2_nolight": 1,
                                            "fxnv_p2_white": 1, "fxnvh_dot3_key": 1}
    m["fxsetup.c"]["fxnv_p2_white"] = {"fxnv_p2_white_n": 1}
    # the units chosen again after a state change with no vertex-setup bit
    m["fxtris.c"]["fxCheckIsInHardware"]["fxnvVertexUnits"] = 1
    m["fxvb.c"] = {None: {"fx_emit_units": 1, "fxnvVertexUnits": 1},
                   "fxChooseVertexState": {"fx_emit_units": 1},
                   "fx_emit_units": {"FXD3S_IS_NV": 1, "fxnvEmitUnits": 1},
                   "fxnvVertexUnits": {"fx_emit_units": 1}}
    return m


def _nv_map3(ref):
    out = {}
    for p in _files4(ref, "src/mesa"):
        if not p.endswith(".c") or p in (f"{MAIN}/nvcombine.c", f"{GLIDE}/fxnvdraw.c"):
            continue
        t = _src4(ref, p)
        if not re.search(NVREF3, t):
            continue
        r = _refs(t, NVREF3)
        if r:
            out[p.rsplit("/", 1)[1]] = r
    return out


def test_s3_every_new_reference_is_where_it_is_pinned():
    """With RETROGL_NV10 unset each new reference is a test that is false there, or code only such
    a test reaches: NVCombine.enabled (only an advertised extension sets it), an NV state (only
    fxnvHwState under combiners, or fxtris.c's conversion under combiners, sets one: next tests),
    a kind tag in the palette record (only A's setup writes one), and fx_emit_units, which for
    every other state passes 0.1.105's arguments."""
    # old: at the S2 review's head the wider pattern finds exactly S2's map
    assert _nv_map3(S2FIX) == _nvrefs2()
    got, want = _nv_map3(S3), _nvrefs3()
    assert got == want, sorted(set(got) ^ set(want)) or {
        f: (got.get(f), want.get(f)) for f in got if got.get(f) != want.get(f)}


def test_s3_the_draw_state_comes_from_fxnvhw_h_where_s1s_rule_was():
    new = _norm(_code(_body(_src4(S3, f"{GLIDE}/fxdd.c"), "fx_check_IsInHardware")))
    old = _norm(_code(_body(_src4(S2FIX, f"{GLIDE}/fxdd.c"), "fx_check_IsInHardware")))
    a, b = _if_region(new, "ctx->NVCombine.enabled")
    assert new[a:b] == ("{ GLuint why, st; fxnvClassify(ctx); st = fxnvHwState(ctx, &why); if (st "
                        "== FXD3S_SKIP) { fxMesa->d3state = FXD3S_SKIP; fxMesa->d3why = why; "
                        "fxMesa->s2split = GL_FALSE; return 0; } fxMesa->d3state = st; }")
    a0, b0 = _if_region(old, "ctx->NVCombine.enabled")
    assert old[a0:b0] == ("{ fxnvClassify(ctx); if (fxnv_s1_fallback(ctx->Color.ColorMask[RCOMP], "
                          "ctx->Color.ColorMask[GCOMP], ctx->Color.ColorMask[BCOMP]) == "
                          "FXNV_S1_DROP) { fxMesa->d3state = FXD3S_SKIP; fxMesa->d3why = "
                          "FXD3_WHY_NV_UNKNOWN; fxMesa->s2split = GL_FALSE; return 0; } "
                          "fxMesa->d3state = FXD3S_NV_ZERO; }")
    # in the same place: the cube/DOT3 classifier is still the else, never under combiners
    els = (" else if (((ctx->Texture.Unit[0]._ReallyEnabled | ctx->Texture.Unit[1]._ReallyEnabled)"
           " & TEXTURE_CUBE_BIT)")
    assert new[b:].startswith(els) and old[b0:].startswith(els)
    # nothing else in the function changed but the combine-extension rule's exemption
    fxcb = lambda ex: "!fxcb_unit_served(&ctx->Texture.Unit[1])))" + ex + ") { fxcb_soft++;"  # noqa: E731
    assert old[b0:].count(fxcb(EXEMPT)) == 1 and fxcb(EXEMPT3) not in old
    assert new[b:].count(fxcb(EXEMPT3)) == 1 and fxcb(EXEMPT) not in new
    assert new[:a] + "@" + new[b:] == (old[:a0] + "@" + old[b0:]).replace(
        fxcb(EXEMPT), fxcb(EXEMPT3), 1)
    # fxnvHwState: the matcher's kind (no matcher: S1's rule), the hardware, the textures' palettes,
    # the DOT3 mode and S1's own colour-mask input, through fxnvh_state; a changed combiner state
    # sets the texturing up again (a constant changes no d3state)
    hs = _norm(_code(_body(_src4(S3, f"{GLIDE}/fxnvdraw.c"), "fxnvHwState")))
    for s in ("in.kind = c ? c->kind : FXNVM_UNKNOWN;", "in.why = c ? c->why : FXNVM_WHY_FORM;",
              "in.cmbext = fxMesa->HaveCmbExt != 0;", "in.two_tmus = fxMesa->haveTwoTMUs != 0;",
              "in.u0_pal = nvd_paletted(ctx, 0);", "in.u1_pal = nvd_paletted(ctx, 1);",
              "in.shared = fxMesa->haveGlobalPaletteTexture != 0;", "in.d3mode = fxd3_mode_cur;",
              "in.rgb = fxnv_s1_fallback(m[RCOMP], m[GCOMP], m[BCOMP]) == FXNV_S1_DROP;",
              "st = fxnvh_state(&in, &w); *why = w;",
              "if (ctx->NVCombine.serial != fxMesa->nvSerial) { fxMesa->nvSerial = "
              "ctx->NVCombine.serial; fxMesa->new_state |= FX_NEW_TEXTURING; } return (GLuint) st; }"):
        assert s in hs, s
    # its one caller is that block (S2: no such function)
    sites = collections.Counter()
    for p in _files4(S3, GLIDE):
        for f, n in _sites(_src4(S3, p), "fxnvHwState").items():
            sites[(p.rsplit("/", 1)[1], f)] += n
    assert sites == {("fxdd.c", "fx_check_IsInHardware"): 1}
    assert "fxnvHwState" not in _src4(S2FIX, f"{GLIDE}/fxnvdraw.c")


def _texture_rules3(ref):
    """[(bit, exemption)] of every live `return FX_FALLBACK_*` after the colour-mask test:
    exemption 'state' when its innermost if's condition ends with S2's d3state exemption as a
    top-level conjunct, 'comb' when it ends with S3's NVCombine one, None otherwise."""
    nb = _norm(_code(_body(_drop_if0(_src4(ref, f"{GLIDE}/fxdd.c")), "fx_check_IsInHardware")))
    i0 = nb.index("return FX_FALLBACK_COLORMASK;") + 1
    ifs = _ifs(nb)
    out = []
    for m in re.finditer(r"return FX_FALLBACK_(\w+);", nb[i0:]):
        p = i0 + m.start()
        cond = max([x for x in ifs if x[1] <= p < x[2]], key=lambda x: x[1])[0]
        top = "||" not in _top_ops(cond) and "?" not in _top_ops(cond)
        ex = ("state" if cond.endswith(EXEMPT) and top else
              "comb" if cond.endswith(EXEMPT3) and top else None)
        assert cond.count("FXD3S_IS_NV") + cond.count("NVCombine") == (1 if ex else 0), cond
        out.append((m.group(1), ex))
    return out


def test_s3_the_combine_extension_rule_exempts_p2_by_the_combiners_themselves():
    """P2 is drawn as FXD3S_DOT3, which is no NV state: S2's exemption on the combine-extension
    rule (an environment the board cannot combine) would send it to software, though the combiners
    replace the environment. S3 exempts that rule on NVCombine.enabled - every NV state is under
    combiners, so no draw S2 exempted loses it - and leaves the target rules on the state: P2's
    normalisation cube on unit 1 is 0.1.105's DOT3 path's, not an NV exemption."""
    s2 = [("TEXTURE_MAP", "state"), ("TEXTURE_ENV", "state"), ("TEXTURE_MAP", "state"),
          ("TEXTURE_ENV", "state"), ("TEXTURE_BORDER", None), ("TEXTURE_ENV", "state"),
          ("TEXTURE_BORDER", None), ("TEXTURE_MULTI", "state"), ("TEXTURE_MULTI", None),
          ("TEXTURE_ENV", "state")]
    s3 = list(s2)
    s3[1] = ("TEXTURE_ENV", "comb")                      # fxcb_unit_served: the one rule moved
    assert _texture_rules3(S3) == s3
    assert _texture_rules3(S2FIX) == s2                  # old: all seven on the state
    assert [(b, e is not None) for b, e in _texture_rules3(S2FIX)] == [
        (b, e is not None) for b, e in s3]               # the same seven rules exempt
    # the analysis tells the two conjuncts apart, and sees a misplaced one
    assert "a && !ctx->NVCombine.enabled".endswith(EXEMPT3) and not "a".endswith(EXEMPT3)
    assert "||" in _top_ops("a || b && !ctx->NVCombine.enabled")


def test_s3_the_palette_owner_acts_only_on_an_nv_table():
    """The record's kind tag (FXNVH_PAL_KIND) is written by A's table alone (fxnvsetup.h
    fxnv_amb_ensure, reached only from the NV setup), so the two new branches in 0.1.105's DOT3
    code - the setup that finds an NV table, and the render start with no light after one - are
    tests that are false on the unset path, as is the white colour array (under combiners)."""
    so, sn = _src4(S2FIX, f"{GLIDE}/fxsetup.c"), _src4(S3, f"{GLIDE}/fxsetup.c")
    # the DOT3 setup: a DOT3 draw that finds an NV table sends nothing - its render start sends
    # its key (the table is marked unknown, so it does even in nodl mode)
    cond = "fxMesa->d3state == FXD3S_DOT3 && tObj == ctx->Texture.Unit[0]._Current"
    new = _norm(_code(_body(sn, "fxd3_palette_for_setup")))
    old = _norm(_code(_body(so, "fxd3_palette_for_setup")))
    a, b = _if_region(new, cond)
    a0, b0 = _if_region(old, cond)
    assert new[a:b] == ("{ const FxU32 *src = fxd3_src_palette(fxMesa, ti); GLuint key; if "
                        "(fxMesa->d3palKey & FXD3_KEY_VALID) key = fxMesa->d3palKey & (0xffffffu | "
                        "FXD3_KEY_COHERENT); else if (fxMesa->d3palKey & FXNVH_PAL_KIND) { "
                        "fxMesa->d3palInHw = GL_FALSE; fxnv_p2_defer++; "
                        "fxShadowInvalidateTexSource(); return GL_TRUE; } else key = 0x8080ffu | "
                        "FXD3_KEY_COHERENT; fxd3_ensure(fxMesa, tmu, src, key); "
                        "fxShadowInvalidateTexSource(); return GL_TRUE; }")
    assert old[a0:b0] == ("{ const FxU32 *src = fxd3_src_palette(fxMesa, ti); GLuint key = "
                          "(fxMesa->d3palKey & FXD3_KEY_VALID) ? (fxMesa->d3palKey & (0xffffffu | "
                          "FXD3_KEY_COHERENT)) : (0x8080ffu | FXD3_KEY_COHERENT); fxd3_ensure(fxMesa, "
                          "tmu, src, key); fxShadowInvalidateTexSource(); return GL_TRUE; }")
    assert new[:a] == old[:a0] and new[b:] == old[b0:]   # the global-palette restore is 0.1.105's
    # the render start with no light: after an NV table, the last DOT3 key; a P2 in the vertex
    # mode, white colours (its program modulates by the iterated colour)
    new = _norm(_code(_body(sn, "fxd3PaletteForDraw")))
    old = _norm(_code(_body(so, "fxd3PaletteForDraw")))
    i, i0 = new.index("{ fxd3_noL++;"), old.index("{ fxd3_noL++;")
    e, e0 = _block_end(new, i), _block_end(old, i0)
    assert new[i:e] == ("{ fxd3_noL++; if ((fxMesa->d3palKey & FXNVH_PAL_KIND) && fxMesa->d3state "
                        "== FXD3S_DOT3) { fxnv_p2_nolight++; fxd3_ensure(fxMesa, ti->whichTMU == "
                        "FX_TMU1 ? GR_TMU1 : GR_TMU0, fxd3_src_palette(fxMesa, ti), "
                        "fxnvh_dot3_key(fxMesa->d3palKey, fxMesa->d3palDot3Key)); } if "
                        "(ctx->NVCombine.enabled && fxd3_mode_cur == FXD3_VERTEX && fxMesa->d3state "
                        "== FXD3S_DOT3) fxnv_p2_white(VB); return; }")
    assert old[i0:e0] == "{ fxd3_noL++; return; }"
    assert new[:i] == old[:i0] and new[e:] == old[e0:]
    # the kind tag is written once, by A's table; 0.1.105's writers are untouched; no P4 tag (S4)
    def writes(ref):
        w = collections.defaultdict(list)
        for p in _files4(ref, GLIDE):
            for m in re.finditer(r"\bd3palKey\s*=(?!=)\s*([^;]*);", strip_comments(_src4(ref, p))):
                w[p.rsplit("/", 1)[1]].append(_norm(m.group(1)))
        return dict(w)
    w105 = {"fxdd.c": ["0"], "fxddtex.c": ["0"],
            "fxsetup.c": ["(key & (0xffffffu | FXD3_KEY_COHERENT)) | FXD3_KEY_VALID",
                          "fxd3p_canon(key, vertex) | FXD3_KEY_VALID"]}
    assert writes(BASE) == writes(S2FIX) == w105
    assert writes(S3) == dict(w105, **{"fxnvsetup.h": ["FXNVH_PAL_AMB"]})
    ns = _norm(_code(_body(_src4(S3, f"{GLIDE}/fxnvsetup.h"), "fxnv_amb_ensure")))
    assert ("fxMesa->d3palDot3Key = fxnvh_saved_key(fxMesa->d3palKey, fxMesa->d3palDot3Key); "
            "fxMesa->d3palInHw = GL_TRUE; fxMesa->d3palKey = FXNVH_PAL_AMB;") in ns
    assert not re.search(r"\bFXNVH_PAL_SPEC\b", "".join(
        strip_comments(_src4(S3, p)) for p in _files4(S3, GLIDE) if not p.endswith("fxnvhw.h")))
    # fxnv_amb_ensure's one caller is the NV setup, which only an NV program state reaches
    assert _sites(_src4(S3, f"{GLIDE}/fxnvsetup.h"), "fxnv_amb_ensure") == {
        "fxnvSetupTexture_NoLock": 1}
    # the white colour array: its one caller is that render start, under combiners
    assert _sites(sn, "fxnv_p2_white") == {"fxd3PaletteForDraw": 1}


def test_s3_p2s_combine_is_0_1_105s_dot3_pass_with_a_white_primary_only_under_combiners():
    """fxsetup.h: a DOT3 draw's unit-0 combine is 0.1.105's (the vertex mode's doubled alpha) with
    combiners off, and P2's (fxnvhw.h fxnvh_program for FXNVH_ST_DOT3: MODULATE by white) under
    them; fxnv_run moves a P2's "tinted" count off the ARB path's counter, under combiners only."""
    new = _norm(_code(_src4(S3, f"{GLIDE}/fxsetup.h")))
    old = _norm(_code(_src4(S2FIX, f"{GLIDE}/fxsetup.h")))
    tail = " fx_sh_grTexCombineExtPair(fxMesa, tmu, &alphaComb, &colorComb); }"
    s3 = ("if (fxMesa->d3state == FXD3S_DOT3) { if (ctx->NVCombine.enabled) { if (textureset == 0) "
          "fxnv_p2_comb(&alphaComb, &colorComb); } else if (fxd3_mode_cur == FXD3_VERTEX && "
          "textureset == 0) alphaComb.Shift = 1; }")
    s2 = ("if (fxMesa->d3state == FXD3S_DOT3 && fxd3_mode_cur == FXD3_VERTEX && textureset == 0) "
          "alphaComb.Shift = 1;")
    assert new.count(s3 + tail) == 1 and old.count(s2 + tail) == 1
    assert new.replace(s3 + tail, s2 + tail) == old
    assert _sites(_src4(S3, f"{GLIDE}/fxsetup.h"), "fxnv_p2_comb") == {
        "fxSetupTextureEnvNapalm_NoLock": 1}
    pc = _norm(_code(_body(_src4(S3, f"{GLIDE}/fxnvsetup.h"), "fxnv_p2_comb")))
    assert pc == ("{ struct fxnvh_prog p; fxnvh_program(FXNVH_ST_DOT3, FXNVM_V_NONE, fxd3_mode_cur "
                  "== FXD3_VERTEX, &p); fxnv_ext_alpha(a, &p.up_a); fxnv_ext_color(c, &p.up_c); "
                  "fxnv_setups[4]++; }")
    # fxnv_run (installed only by the switch): the count moves only under combiners
    run = _norm(_code(_body(_src4(S3, f"{GLIDE}/fxnvdraw.c"), "fxnv_run")))
    run2 = _norm(_code(_body(_src4(S2FIX, f"{GLIDE}/fxnvdraw.c"), "fxnv_run")))
    mv = ("if (nv && fxd3_tinted != tinted) { fxnv_p2tint += fxd3_tinted - tinted; fxd3_tinted = "
          "tinted; } ")
    assert run.startswith("{ fxMesaContext fxMesa = FX_CONTEXT(ctx); const unsigned long tinted = "
                          "fxd3_tinted; int nv, act; nvd_prev(ctx); nv = ctx->NVCombine.enabled != "
                          "0; " + mv + "if (!nv && !nvt_f) return;")
    assert run.replace("const unsigned long tinted = fxd3_tinted; ", "").replace(mv, "") == run2
    # the ARB path's counter is 0.1.105's: fxd3_tinted counted where it was, and read by S3 only
    # in fxnv_run
    tinted = lambda r: _refs(_src4(r, f"{GLIDE}/fxsetup.c"), r"\bfxd3_tinted\b")  # noqa: E731
    assert tinted(S3) == tinted(BASE) == {None: {"fxd3_tinted": 1},
                                          "fxd3PaletteForDraw": {"fxd3_tinted": 1}}
    assert _refs(_src4(S3, f"{GLIDE}/fxnvdraw.c"), r"\bfxd3_tinted\b") == {
        "fxnv_run": {"fxd3_tinted": 4}}
    assert "fxd3_tinted" not in _src4(S2FIX, f"{GLIDE}/fxnvdraw.c")


def test_s3_the_vertices_carry_the_units_of_the_state_they_are_drawn_with():
    vb, vb2, vb105 = (_src4(r, f"{GLIDE}/fxvb.c") for r in (S3, S2FIX, BASE))

    def stmt(t):
        b = _norm(_code(_body(t, "fxChooseVertexState")))
        i = b.index("GLuint units = ")
        return b[i:b.index(";", i) + 1]
    assert stmt(vb) == "GLuint units = fx_emit_units(ctx);"
    assert stmt(vb2) == ("GLuint units = fxd3_emit_units(ctx->Texture._EnabledUnits, fxMesa->d3state "
                         "== FXD3S_DOT3, fxMesa->d3state == FXD3S_DOT3V || fxMesa->d3state == "
                         "FXD3S_NV_ZERO);")
    assert stmt(vb105) == ("GLuint units = fxd3_emit_units(ctx->Texture._EnabledUnits, "
                           "fxMesa->d3state == FXD3S_DOT3, fxMesa->d3state == FXD3S_DOT3V);")
    # any state but an NV one: 0.1.105's arguments exactly; an NV state: fxnvhw.h's units
    # (S1's rule, FXD3S_NV_ZERO, untextured as S2 had it: the native test)
    assert _norm(_code(_body(vb, "fx_emit_units"))) == (
        "{ const GLuint st = FX_CONTEXT(ctx)->d3state; if (FXD3S_IS_NV(st)) return "
        "fxnvEmitUnits(st, ctx->Texture._EnabledUnits); return fxd3_emit_units("
        "ctx->Texture._EnabledUnits, st == FXD3S_DOT3, st == FXD3S_DOT3V); }")
    assert _norm(_code(_body(_src4(S3, f"{GLIDE}/fxnvdraw.c"), "fxnvEmitUnits"))) == (
        "{ return fxnvh_emit_units((int) st, enabled); }")
    assert _sites(vb, "fx_emit_units") == {"fxChooseVertexState": 1, "fxnvVertexUnits": 1}
    # the units chosen again when they differ from the ones in use
    assert _norm(_code(_body(vb, "fxnvVertexUnits"))) == (
        "{ fxMesaContext fxMesa = FX_CONTEXT(ctx); const GLuint want = fx_emit_units(ctx); const "
        "GLuint have = !(fxMesa->SetupIndex & SETUP_TMU0) ? 0u : fxMesa->tmu_source[0] == 1 ? 2u "
        "| ((fxMesa->SetupIndex & SETUP_TMU1) ? 1u : 0u) : 1u; if (want == have) return GL_FALSE; "
        "fxChooseVertexState(ctx); return GL_TRUE; }")
    # ... from fxCheckIsInHardware's NV block alone, after the conversion: a state change that
    # raised no vertex-setup bit
    tr = _norm(_code(_body(_src4(S3, f"{GLIDE}/fxtris.c"), "fxCheckIsInHardware")))
    tr2 = _norm(_code(_body(_src4(S2FIX, f"{GLIDE}/fxtris.c"), "fxCheckIsInHardware")))
    call = ("if (!newfallback && !oldfallback && fxMesa->d3state != oldd3 && fxMesa->d3state != "
            "FXD3S_SKIP) fxnvVertexUnits(ctx); ")
    a, b = _if_region(tr, "ctx->NVCombine.enabled", kw="else if")
    assert tr[a:b].endswith("if (fxMesa->d3state == FXD3S_NV_ZERO) fxnv_zero++; " + call + "}")
    assert tr.replace(call, "") == tr2 and "fxnvVertexUnits" not in tr2
    assert "GLuint oldfallback = fxMesa->fallback; GLuint oldd3 = fxMesa->d3state;" in tr2
    sites = collections.Counter()
    for p in _files4(S3, GLIDE):
        for name in ("fxnvVertexUnits", "fxnvEmitUnits"):
            for f, n in _sites(_src4(S3, p), name).items():
                sites[(p.rsplit("/", 1)[1], f, name)] += n
    assert sites == {("fxtris.c", "fxCheckIsInHardware", "fxnvVertexUnits"): 1,
                     ("fxvb.c", "fx_emit_units", "fxnvEmitUnits"): 1}


def test_s3_the_program_states_and_the_context_members_are_new_and_last():
    dh, dh2 = (strip_comments(_src4(r, f"{GLIDE}/fxdrv.h")) for r in (S3, S2FIX))
    defs = lambda t: re.findall(r"^#define (FXD3S_\w+)(?:\(st\))?\s+(.*?)\s*$", t, re.M)
    assert defs(dh) == [("FXD3S_NONE", "0"), ("FXD3S_DOT3", "1"), ("FXD3S_SKIP", "2"),
                        ("FXD3S_DOT3V", "3"), ("FXD3S_CUBE", "4"), ("FXD3S_NV_ZERO", "5"),
                        ("FXD3S_NV_FALLOFF", "6"), ("FXD3S_NV_AMB", "7"), ("FXD3S_NV_AMBV", "8"),
                        ("FXD3S_NV_COLOR", "9"), ("FXD3S_IS_NV", "((st) >= FXD3S_NV_ZERO)")]
    assert defs(dh2) == defs(dh)[:6] + [("FXD3S_IS_NV", "((st) == FXD3S_NV_ZERO)")]
    # the new states are set by fxnvHwState's result alone (the NV block's `= st`), read by the
    # setup, the units and the counts: no other .c names one (fxnvdraw.c's nvd_act counts them)
    for p in _files4(S3, GLIDE):
        if p.endswith(".c") and not p.endswith("fxnvdraw.c"):
            assert not re.search(r"\bFXD3S_NV_(?:FALLOFF|AMB|AMBV|COLOR)\b",
                                 _code(_src4(S3, p))), p
    # the context: three members after nvm, which stays where S2 put it; calloc'd, zero
    for ref, tail in ((S3, r"struct fxnvm_ctx \*nvm;\s*GLuint d3palDot3Key;\s*int d3palNvLq\[3\];"
                           r"\s*GLuint nvSerial;\s*\}$"),
                      (S2FIX, r"char rendererString\[96\];\s*struct fxnvm_ctx \*nvm;\s*\}$")):
        d = strip_comments(_src4(ref, f"{GLIDE}/fxdrv.h"))
        rec = d[d.index("struct tfxMesaContext\n{"):]
        rec = rec[:_block_end(rec, rec.index("{"))]
        assert re.search(tail, rec), ref[:8]
    # the NV setup: only for a program state (S1's NV_ZERO keeps its own), only from the texture
    # setup
    new = _norm(_code(_body(_src4(S3, f"{GLIDE}/fxsetup.c"), "fxSetupTexture_NoLock")))
    old = _norm(_code(_body(_src4(S2FIX, f"{GLIDE}/fxsetup.c"), "fxSetupTexture_NoLock")))
    s3 = ("if (FXD3S_IS_NV(fxMesa->d3state)) { if (fxMesa->d3state == FXD3S_NV_ZERO) "
          "fxSetupTextureNvZero_NoLock(ctx); else fxnvSetupTexture_NoLock(ctx); return; }")
    s2 = "if (fxMesa->d3state == FXD3S_NV_ZERO) { fxSetupTextureNvZero_NoLock(ctx); return; }"
    assert new.count(s3) == 1 and old.count(s2) == 1 and new.replace(s3, s2) == old
    sites = collections.Counter()
    for p in _files4(S3, GLIDE):
        for f, n in _sites(_src4(S3, p), "fxnvSetupTexture_NoLock").items():
            sites[(p.rsplit("/", 1)[1], f)] += n
    assert sites == {("fxsetup.c", "fxSetupTexture_NoLock"): 1}


def _rgl_call(ref, fn, prefix):
    """The rgl_log call in function fn at ref whose format starts with prefix: (the format,
    adjacent literals joined; the arguments; the body with the call cut out)."""
    b = _body(_src4(ref, f"{GLIDE}/fxnvdraw.c"), fn)
    i = b.index('rgl_log("' + prefix)
    args, end = _call(b, i + len("rgl_log"))
    fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', args[0]))
    return fmt, args[1:], _norm(b[:i] + "@" + b[end:])


def test_s3_the_programs_line_prints_what_it_counts():
    fmt, args, rest = _rgl_call(S3, "fxnvDestroy", "nv10 programs: ")
    assert fmt == PROG_S3 and args == PROG_ARGS
    conv = [m for m in re.findall(r"%(?:%|l?[udx]|s)", fmt) if m != "%%"]
    assert conv == ["%lu"] * 17 and len(args) == 17
    # old: S2 printed no programs line
    assert "nv10 programs" not in _src4(S2FIX, f"{GLIDE}/fxnvdraw.c")
    # the totals line names S3, and is otherwise S2's (its arguments too)
    f3, a3, r3 = _rgl_call(S3, "fxnvDestroy", "nv10 totals: ")
    f2, a2, r2 = _rgl_call(S2FIX, "fxnvDestroy", "nv10 totals: ")
    assert f2.count(TOT_S2) == 1 and TOT_S3 not in f2
    assert f3 == f2.replace(TOT_S2, TOT_S3) and a3 == a2
    # the drawn counts are nvd_act's program actions, in the line's order
    nd = strip_comments(_src4(S3, f"{GLIDE}/fxnvdraw.c"))
    nvd = dict((k, int(v)) for k, v in re.findall(r"^#define NVD_(\w+) (\d+)$", nd, re.M))
    assert nvd == {"UNK": 8, "ZERO": 0, "DROP": 1, "RM": 2, "SW": 3, "HW": 4, "ODD": 5, "P1": 6,
                   "A": 7, "AV": 8, "P35": 9, "P2": 10, "P2V": 11}   # UNK: S2's unknown-hash slots
    names = re.search(r"nvd_actname\[\] = \{(.*?)\};", nd, re.S).group(1)
    assert re.findall(r'"([^"]*)"', names) == ["zero", "drop", "rm", "sw", "hw", "?", "p1", "a",
                                               "av", "p35", "p2", "p2v"]
    act = _norm(_code(_body(_src4(S3, f"{GLIDE}/fxnvdraw.c"), "nvd_act")))
    assert ("switch (fxMesa->d3state) { case FXD3S_SKIP: return NVD_DROP; case FXD3S_NV_ZERO: "
            "return NVD_ZERO; case FXD3S_NV_FALLOFF: return NVD_P1; case FXD3S_NV_AMB: return "
            "NVD_A; case FXD3S_NV_AMBV: return NVD_AV; case FXD3S_NV_COLOR: return NVD_P35; "
            "default: break; } if (ctx->NVCombine.enabled && fxMesa->d3state == FXD3S_DOT3) "
            "return NVD_P2; if (ctx->NVCombine.enabled && fxMesa->d3state == FXD3S_DOT3V) return "
            "NVD_P2V; return NVD_HW; }") in act
    cnt = _norm(_code(_body(_src4(S3, f"{GLIDE}/fxnvdraw.c"), "nvd_count")))
    assert ("case NVD_P1: case NVD_A: case NVD_AV: case NVD_P35: case NVD_P2: case NVD_P2V: "
            "nvd_prog[act - NVD_P1]++; break;") in cnt
    old_act = _norm(_code(_body(_src4(S2FIX, f"{GLIDE}/fxnvdraw.c"), "nvd_act")))
    assert "NVD_P1" not in old_act and "if (fxMesa->d3state == FXD3S_NV_ZERO) return NVD_ZERO;" in old_act
    # each counter the line prints is declared unsigned long and counted somewhere
    dh = _norm(strip_comments(_src4(S3, f"{GLIDE}/fxdrv.h")))
    assert ("extern unsigned long fxnv_amb_sent, fxnv_amb_kept, fxnv_p2_defer, fxnv_p2_nolight, "
            "fxnv_p2tint, fxnv_p2_white_n, fxnv_setups[5];") in dh
    allcode = "".join(strip_comments(_src4(S3, p)) for p in _files4(S3, GLIDE))
    for a in PROG_ARGS[11:]:
        assert re.search(r"\b" + a + r"\s*(?:\+\+|\+=)", allcode), f"{a} is never counted"
    assert re.search(r"\bfxnv_setups\[st - FXD3S_NV_FALLOFF\]\+\+", allcode)
    assert re.search(r"\bfxnv_setups\[4\]\+\+", allcode)


def _s3_dll_checks(path, md5):
    data = _need_s2dll(path, md5)
    assert b"[voodoo-cleanroom 0.1.107-nv10]" in data and b"[voodoo-cleanroom 0.1.105]" not in data
    for s in (ADV_S3.encode(), b"nv10 totals: RETROGL_NV10=%s " + TOT_S3.encode(),
              PROG_S3.encode(), S1TAIL.encode(),
              b"# retrogl nv10 trace v1 - exe %s, RETROGL_NV10=%s, at most %lu MB (icdnv10s2/README.md)\n"):
        assert data.count(s) == 1, s[:60]
    for s in (ADV_S2.encode(), TOT_S2.encode()):
        assert s not in data, s[:60]
    if DLL3.exists():                                           # ... which S2's DLL carries
        s2 = DLL3.read_bytes()
        assert ADV_S2.encode() in s2 and TOT_S2.encode() in s2 and PROG_S3.encode() not in s2
    out = subprocess.run([MNM, str(path)], capture_output=True, text=True, check=True).stdout
    syms = {p[2]: p[1] for p in (ln.split() for ln in out.splitlines()) if len(p) == 3}
    for s in ("_fxnvHwState", "_fxnvEmitUnits", "_fxnvVertexUnits", "_fxnvInstall",
              "_fxnvClassify", "_fxnvNoteFallback", "_fxnvDestroy", "_fxd3PaletteForDraw"):
        assert syms.get(s) == "T", s
    assert syms.get("_fxnvSetupTexture_NoLock") == "t" and syms.get("_fxnv_run") == "t"
    for s in ("_fxnv_amb_sent", "_fxnv_amb_kept", "_fxnv_p2_defer", "_fxnv_p2_nolight",
              "_fxnv_p2tint", "_fxnv_p2_white_n", "_fxnv_setups"):
        assert syms.get(s) == "B", s                            # zero-initialised counters
    funcs = _disasm(path)
    n = sum(len(v) for v in funcs.values())
    assert len(funcs) > 3000 and n > 200000, "the DLL was not disassembled"
    assert {"_fxnvHwState", "_fxnvVertexUnits", "_fxnvSetupTexture_NoLock"} <= set(funcs)
    bad = sorted({f for f, v in funcs.items() for i in v if _sse2(i[1], i[2])})
    assert bad == [], f"SSE2 in {bad[:20]}"


def test_s3_the_dll_carries_the_programs_and_no_sse2():
    _s3_dll_checks(DLL4, DLL4_MD5)
    # old: S2's DLL has none of S3's functions
    if DLL3.exists():
        out = subprocess.run([MNM, str(DLL3)], capture_output=True, text=True, check=True).stdout
        assert "_fxnvHwState" not in out and "_fxnvVertexUnits" not in out


def test_s3_the_dll_imports_and_exports_what_0_1_105_does():
    _s2_dll_tables(DLL4, DLL4_MD5)


def test_s3_the_wine_run_passed_on_this_dll():
    """The verdict of voodoo-cleanroom/tools/nv10s3_check.py on aed1d79c against 0.1.105's DLL:
    every check passed - the unset path (the extension string, the ARB path's Glide recording and
    the log equal to 0.1.105's), each kind's programming, the palette record, the counts and the
    integer model's error bounds, and the two state changes S3's wiring answers (O6: P2 under an
    environment the board cannot combine; O7: A sent to S1's rule by a stencil change alone)."""
    if not WINE3.exists():
        pytest.skip(f"{WINE3} absent - the S3 Wine verdict was NOT checked")
    lines = WINE3.read_text().splitlines()
    assert lines[0] == (f"nv10s3_check: ICD md5 {DLL4_MD5}, reference (0.1.105) md5 {DLL105_MD5}")
    assert lines[-1] == "RESULT: PASS"
    assert not [ln for ln in lines if re.match(r"\s*FAIL\b", ln)]
    for arm in ("u1   r1", "u1d  r1d", "u3   r3", "u3d  r3d", "pu   pr", "pud  prd"):
        assert any(ln.startswith(f"same {arm}") for ln in lines), arm
    for arm in ("s3v", "s3d"):
        assert any(ln.startswith(f"{arm}  programming: 30 of 30 draws") for ln in lines), arm
    # the two state changes the S3 wiring answers (the probe's O6 and O7, added after the DLL
    # mutation run's first round left D25 and D29 alive)
    for s in ("s3v.o6_p2env=p2c_arb", "s3d.o6_p2env=p2c_arb", "s3v.o7_a ", "s3d.o7_a2 "):
        assert any(ln.startswith(s) for ln in lines), s
    # old: S2's verdict (logs/wine) is on its own DLL, 16d935a0
    s2 = EVID2 / "logs/wine/results.txt"
    if s2.exists():
        head = s2.read_text().splitlines()[:3]
        assert any(DLL3_MD5 in ln for ln in head) and not any(DLL4_MD5 in ln for ln in head)


def test_s3_the_evidence_folder_lists_s3s_files():
    sums = EVID2 / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1222/icdnv10s2/MD5SUMS absent - NOT checked")
    names = {}
    for line in sums.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            md5, name = line.split(None, 1)
            names[name.strip().lstrip("*")] = md5
    # S3's DLL and logs beside S2's, whose entries stay
    for n in (DLL4.name, "logs/s3/wine/results.txt", "logs/s3/mutation/dll_mutants_s3.txt",
              "logs/s3/mutation/native_mutants_s3.txt", "logs/s3/mutation/py_mutants_s3.txt",
              DLL3.name, DLL2.name, "README.md"):
        assert n in names, n
    assert names[DLL4.name] == DLL4_MD5 and names[DLL3.name] == DLL3_MD5
    checked = 0
    for n, md5 in names.items():
        p = EVID2 / n
        if n.startswith("logs/s3/") and p.exists():
            assert hashlib.md5(p.read_bytes()).hexdigest() == md5, n
            checked += 1
    if not checked:
        pytest.skip("perf_1222/icdnv10s2/logs/s3: no file MD5SUMS names is in this checkout - NOT "
                    "checked")


# ==== NV10 stage S3 review (2026-12-23) ===========================================================
#
# One commit on retro3dfx-0107-nv10, after S3's b7a040f (not pushed):
#
#   7e8a6e2  "NV10 S3 review: the global-palette restore is skipped for A alone (comment)".
#            Finding F5: fxnvsetup.h fxnvSetupTexture_NoLock's comment said the restore is skipped
#            "for an NV kind" (design 5.6's wording); the code skips it for A alone
#            (fxnvh_owns_unit0), and P3/P5 keep 0.1.105's. Comment only, the line count kept: the
#            DLL 65630394 is aed1d79c's bytes but for the PE and export time stamps and the
#            checksum.
#
# The review's other findings changed the tests and the Wine harness alone: F1, P2's vertex mode
# bounded by region (tests/native/test_icd_nv10_hw.c; the probe's cubes cg and cb, where section
# 4.2's ratio clamps); F2, the RETROGL_TNL_REUSE arms s3vr and s3dr (with O9's moved modelview);
# F5, a paletted P3 after a DOT3 table and after A's (O8, and the native model's rec_p3_setup).
# Their verdict is logs/s3fix/wine/results.txt. The commit checks SKIP loudly on a clone without
# 7e8a6e2, the harness check on a checkout without the tools.

S3FIX = "7e8a6e24795d9df8083ad4c9e4c622ace8036498"
S3FIXREFS = S3REFS + (S3FIX,)
DLL5 = EVID2 / "opengl32_retail_v0.1.107-nv10_65630394.dll"
DLL5_MD5 = "6563039410fea0b77eb179e002dc3e67"
WINE4 = EVID2 / "logs/s3fix/wine/results.txt"
OWNER_OLD = ('A: the record says "no DOT3 table" for the setup, so it restores no global palette '
             '(design 5.6: none for an NV kind) - its own table goes next */')
OWNER_NEW = ('A alone (fxnvh_owns_unit0): the record says "no DOT3 table" for the setup, so no '
             'global palette goes back - its own table goes next. P3/P5 keep 0.1.105\'s restore '
             'for a paletted texture */')


@functools.lru_cache(maxsize=None)
def _clone5():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in S3FIXREFS):
            return c
    return None


def _need5():
    c = _clone5()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{S3FIX[:8]} (branch {BRANCH}, on S3's {S3[:8]}) - the ICD 0.1.107-nv10 S3 "
                    "review's source checks did NOT run")
    return c


def test_s3fix_the_commit_is_one_comment_in_fxnvsetup_h():
    c = _need5()
    assert _parent(c, S3FIX) == S3
    assert _changed(c, S3, S3FIX) == {f"{GLIDE}/fxnvsetup.h"}
    old = fss.show(c, S3, f"{GLIDE}/fxnvsetup.h")
    new = fss.show(c, S3FIX, f"{GLIDE}/fxnvsetup.h")
    # the comment, and nothing a compiler reads: no function, no file-scope line, the same code
    # once the comments are out, the same number of lines (no __LINE__ moves)
    assert _fn_diff(old, new) == (set(), set(), set(), ([], []))
    assert _norm(strip_comments(old)) == _norm(strip_comments(new))
    assert old.count("\n") == new.count("\n")
    def prose(t):                                   # a comment's text, its lines joined
        return _norm(re.sub(r"\n[ \t]*\* ?", " ", t))
    assert prose(old).count(OWNER_OLD) == 1 and OWNER_NEW not in prose(old)
    assert prose(new).count(OWNER_NEW) == 1 and OWNER_OLD not in prose(new)
    # what the comment now says is what the code does: the restore is hidden for the owner alone,
    # and the owner is A alone (fxnvhw.h, unchanged since S3: the pin is still the fork's file)
    body = _norm(strip_comments(_body(new, "fxnvSetupTexture_NoLock")))
    assert body.count("if (fxnvh_owns_unit0(st)) fxMesa->d3palInHw = GL_FALSE;") == 1
    hw = fss.show(c, S3FIX, f"{GLIDE}/fxnvhw.h")
    assert hw == fss.show(c, S3, f"{GLIDE}/fxnvhw.h")
    assert (NATIVE / "fxnvhw_pin.h").read_bytes() == hw.encode("latin-1")
    owns = _norm(strip_comments(_body(hw, "fxnvh_owns_unit0")))
    assert owns == "{ return st == FXNVH_ST_NV_AMB; }", owns
    # no GPL text in what it added
    added = "\n".join(ln for ln in new.splitlines() if ln not in set(old.splitlines()))
    assert added and not re.search(r"\bGNU\b|General Public License|\bGPL\b", added)


def _pe_stamp_offsets(data):
    """the file offsets of the PE header's time stamp and checksum and the export directory's time
    stamp: what a rebuild of the same source changes"""
    pe = int.from_bytes(data[0x3C:0x40], "little")
    opt = pe + 24
    offs = set(range(pe + 8, pe + 12)) | set(range(opt + 64, opt + 68))
    erva = int.from_bytes(data[opt + 96:opt + 100], "little")
    nsec = int.from_bytes(data[pe + 6:pe + 8], "little")
    optsz = int.from_bytes(data[pe + 20:pe + 22], "little")
    for i in range(nsec):
        s = opt + optsz + 40 * i
        vsz, va, rsz, rptr = (int.from_bytes(data[s + 8 + 4 * k:s + 12 + 4 * k], "little")
                              for k in range(4))
        if va <= erva < va + max(vsz, rsz):
            off = erva - va + rptr
            offs |= set(range(off + 4, off + 8))
            break
    return offs


def test_s3fix_the_dll_is_s3s_but_for_the_time_stamps():
    _s3_dll_checks(DLL5, DLL5_MD5)
    _s2_dll_tables(DLL5, DLL5_MD5)
    if not DLL4.exists():
        pytest.skip(f"{DLL4} absent - the rebuild was NOT compared with S3's DLL")
    a, b = DLL5.read_bytes(), DLL4.read_bytes()
    assert hashlib.md5(b).hexdigest() == DLL4_MD5 and a != b
    assert len(a) == len(b)
    diff = {i for i, (x, y) in enumerate(zip(a, b)) if x != y}
    assert diff and diff <= _pe_stamp_offsets(a) == _pe_stamp_offsets(b), sorted(diff)


def _vline(lines, name):
    """the verdict line of one evaluated case, and its max"""
    got = [ln for ln in lines if ln.startswith(name + " ")]
    assert len(got) == 1, name
    return got[0], float(re.search(r" max (\S+) ", got[0]).group(1))


def test_s3fix_the_wine_run_passed_on_this_dll():
    """nv10s3_check.py's verdict on 65630394 against 0.1.105's DLL, with the review's cases: the
    unset path as before, P2's vertex mode over 100 LSB from GL where section 4.2's ratio clamps
    (F1), the reuse arms (F2) and the paletted P3 (F5)."""
    if not WINE4.exists():
        pytest.skip(f"{WINE4} absent - the S3 review's Wine verdict was NOT checked")
    lines = WINE4.read_text().splitlines()
    assert lines[0] == f"nv10s3_check: ICD md5 {DLL5_MD5}, reference (0.1.105) md5 {DLL105_MD5}"
    assert lines[-1] == "RESULT: PASS"
    assert not [ln for ln in lines if re.match(r"\s*FAIL\b", ln)]
    for arm in ("u1   r1", "u1d  r1d", "u3   r3", "u3d  r3d", "f3   r3", "f3d  r3d", "pu   pr",
                "pf   pr", "pud  prd", "pfd  prd", "s3v  u3", "s3d  u3d", "s3vr s3v", "s3dr s3d"):
        assert any(ln.startswith(f"same {arm}") for ln in lines), arm
    for arm in ("s3v", "s3d"):
        assert any(ln.startswith(f"{arm}  programming: 39 of 39 draws") for ln in lines), arm
        assert any(ln.startswith(f"{arm}  P2 under section 4.2's model: 13 of 13 draws")
                   for ln in lines), arm
        assert any(ln.startswith(f"{arm}  palette record") and "a P3 whose unit-0 texture is "
                   "paletted sends it back" in ln for ln in lines), arm
    # F1: the draw mode within 4 everywhere; the vertex mode under 10 where the ratio fits (and
    # over 4 - the old claim), over 100 where it clamps
    for n in ("p2c", "p2f", "p2n1", "p2g", "p2b", "o8_p2", "o9_p2"):
        ln, mx = _vline(lines, f"s3d.{n}")
        assert ln.endswith("<= 4.000") and mx <= 4.0, ln
    for n in ("p2c", "p2f", "p2n1", "o8_p2", "o9_p2"):
        ln, mx = _vline(lines, f"s3v.{n}")
        assert ln.endswith("<= 10.000") and mx <= 10.0, ln
    assert max(_vline(lines, f"s3v.{n}")[1] for n in ("p2c", "p2f", "p2n1")) > 4.0
    for n in ("p2g", "p2b"):
        ln, mx = _vline(lines, f"s3v.{n}")
        assert "the ratio clamps" in ln and ">= 100.000" in ln and mx >= 100.0, ln
        for arm in ("s3v", "s3d"):
            ln, mx = _vline(lines, f"{arm}.{n}={n}_arb")
            assert ln.endswith("(neq 0)") and mx == 0.0, ln
    # F2: every draw keyed, three new keys, the rest reused - and the same recorded draws
    for arm in ("s3vr s3v", "s3dr s3d"):
        ln = [x for x in lines if x.startswith(f"same {arm}")][0]
        assert "49 of 52 draws reused" in ln and "3 transformed" in ln and "byte for byte" in ln
    # F5: the paletted P3 against the shared palette as the card holds it
    for arm in ("s3v", "s3d"):
        for n in ("o8_p3pal", "o8_p3pal2"):
            ln, mx = _vline(lines, f"{arm}.{n}")
            assert "the shared palette at 6666" in ln and ln.endswith("<= 3.000"), ln
    # old: S3's own verdict, on aed1d79c, has none of the review's cases or arms
    if WINE3.exists():
        s3 = WINE3.read_text()
        assert DLL4_MD5 in s3.splitlines()[0]
        assert not re.search(r"^(?:s3v\.p2g|s3v\.o8_|same s3vr)", s3, re.M)
        assert "programming: 30 of 30 draws" in s3


def test_s3fix_the_harness_runs_the_reviews_cases():
    tools = CR / "tools"
    paths = [tools / f for f in ("nv10s3_probe.c", "nv10s3_check.py", "nv10s3_wine.sh")]
    if not all(p.exists() for p in paths):
        pytest.skip(f"{tools}: the nv10s3 harness is absent - NOT checked")
    probe, check, wine = (p.read_text() for p in paths)
    # F1: the two cubes where section 4.2's ratio clamps, and their ARB twins
    assert re.search(r"\{ 250, 128, 140 \},\s*/\* G: grazing, the flat term 26", probe)
    assert re.search(r"\{ 250, 140, 150 \} \};\s*/\* B: the flat term 46", probe)
    for n in ("p2g", "p2b", "p2g_arb", "p2b_arb"):
        assert probe.count(f'p2_draw("{n}", ') == 1, n
    assert 'CLAMPCUBES = {"cg", "cb"}' in check and "CLAMPLIM = 100.0" in check
    # F5 and F2: O8's paletted P3s, O9's moved modelview
    for n in ("o8_p2", "o8_p3pal", "o8_a", "o8_p3pal2", "o9_p1m", "o9_am", "o9_p2"):
        assert len(re.findall(r'_draw\("%s"[,)]' % n, probe)) == 1, n
    assert re.search(r'p3_draw\("o8_p3pal", 0, tx_bump_s, C1_D\)', probe)
    assert re.search(r"p_glTranslatef\(0\.25f, 0\.0f, 0\.0f\);\s*p1_draw\(\"o9_p1m\"\)", probe)
    assert re.search(r"^run s3vr \$P3 retrogl\.dll --nv \$N \$IN RETROGL_NV10=flat \$R$", wine, re.M)
    assert re.search(r"^run s3dr \$P3 retrogl\.dll --nv \$N \$IN \$D RETROGL_NV10=flat \$R$", wine,
                     re.M)
    assert 'R="RETROGL_TNL_REUSE=1 RETROGL_VBO=1"' in wine
    assert 'REUSE = {"s3vr": "s3v", "s3dr": "s3d"}' in check
    # old: S3's arms were s3v and s3d alone, and its cubes four
    assert 'NVARMS = ["s3v", "s3d"]' in check
    assert 'static const char *const ck_name[CK_N] = { "cp", "cf", "c0", "c1", "cg", "cb" };' in probe


def test_s3fix_the_evidence_folder_lists_the_reviews_files():
    sums = EVID2 / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1222/icdnv10s2/MD5SUMS absent - NOT checked")
    names = {}
    for line in sums.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            md5, name = line.split(None, 1)
            names[name.strip().lstrip("*")] = md5
    for n in (DLL5.name, "logs/s3fix/wine/results.txt", "logs/s3fix/build.txt",
              "logs/s3fix/mergetree.txt", "logs/s3fix/mutation/native_mutants_s3fix.txt",
              "logs/s3fix/mutation/dll_mutants_s3fix.txt", "logs/s3fix/mutation/py_mutants_s3fix.txt",
              "logs/s3fix/mutation/check_mutants_s3fix.txt",
              DLL4.name, "logs/s3/wine/results.txt", "README.md"):
        assert n in names, n
    assert names[DLL5.name] == DLL5_MD5 and names[DLL4.name] == DLL4_MD5
    checked = 0
    for n, md5 in names.items():
        p = EVID2 / n
        if n.startswith("logs/s3fix/") and p.exists():
            assert hashlib.md5(p.read_bytes()).hexdigest() == md5, n
            checked += 1
    if not checked:
        pytest.skip("perf_1222/icdnv10s2/logs/s3fix: no file MD5SUMS names is in this checkout - "
                    "NOT checked")


# ==== NV10 stage 2: the integration (2026-12-23) ==================================================
#
# No fork change: the final head is the S3 review's 7e8a6e2 and the final DLL its 65630394. The
# integration re-ran every NV10 test on them, and S0e's live check on two new DOOM 3 runs of the
# final DLL (71, a 1000 MB trace; 72, a 1 MB one, the same run again). Its evidence is logs/integ/,
# which this folder's MD5SUMS lists.

INTEG = EVID2 / "logs/integ"
INTEG_FILES = ("run71_check.txt", "run71_check.json", "check_run71_asis.txt",
               "check_run71_asis.json", "run71_harness.txt", "run71_run.txt", "run71_retrogl.log",
               "run71_qconsole.log", "run71_trace_digest.txt", "run72_harness.txt",
               "run72_check.txt", "run72_retrogl.log", "wine_s1_harness.txt",
               "wine_s2_harness.txt", "wine_s3_harness.txt", "wine_fail_classes.txt",
               "mergetree.txt", "reduce_run71.txt", "keyscan.txt", "s0e_tools.diff",
               "mutation/trace_check_mutants.txt", "tests/test_icd_nv10_hw.txt")
RUN71_PROGRAMS = {"p1": 912387, "a": 0, "av": 0, "p35": 1706233, "p2": 804986, "p2v": 107401}


def test_integ_the_evidence_folder_lists_the_integrations_files():
    sums = EVID2 / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1222/icdnv10s2/MD5SUMS absent - NOT checked")
    names = {}
    for line in sums.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            md5, name = line.split(None, 1)
            names[name.strip().lstrip("*")] = md5
    # the integration's files beside every stage's, whose entries stay
    for n in tuple("logs/integ/" + f for f in INTEG_FILES) + (
            DLL5.name, DLL4.name, DLL3.name, DLL2.name, "logs/s3fix/wine/results.txt",
            "logs/s3/wine/results.txt", "README.md"):
        assert n in names, n
    assert names[DLL5.name] == DLL5_MD5
    # no new DLL: the integration changed no fork code
    assert sorted(n for n in names if n.endswith(".dll")) == sorted(
        (DLL2.name, DLL3.name, DLL4.name, DLL5.name))
    checked = 0
    for n, md5 in names.items():
        p = EVID2 / n
        if n.startswith("logs/integ/") and p.exists():
            assert hashlib.md5(p.read_bytes()).hexdigest() == md5, n
            checked += 1
    if not checked:
        pytest.skip("perf_1222/icdnv10s2/logs/integ: no file MD5SUMS names is in this checkout - "
                    "NOT checked")


def test_integ_the_final_dlls_live_run_passes_s0es_check_with_s3s_acts():
    """Run 71: DOOM 3 demo1 under Wine on the final DLL. S0e's checker as S0e left it fails its
    kinds check alone, on every draw S3 gives a program (the old value); with S3's acts it passes
    every check, and the totals and programs lines add up."""
    import json
    new, old, run = (INTEG / "run71_check.json", INTEG / "check_run71_asis.json",
                     INTEG / "run71_run.txt")
    if not (new.exists() and old.exists() and run.exists()):
        pytest.skip("perf_1222/icdnv10s2/logs/integ: run 71's checks absent - NOT checked")
    r, a = json.loads(new.read_text()), json.loads(old.read_text())
    # the run is the final DLL's, and the trace S0e's harness made of it
    txt = run.read_text()
    assert ("icd %s 3035232 " % DLL5_MD5) in txt
    assert ("opengl32.dll in the tree %s" % DLL5_MD5) in txt
    assert "cfg wait 2300;vid_restart;wait 120;quit" in txt and "doom3: exited rc=0" in txt
    assert r["header"] == a["header"] == {"exe": "DOOM3.exe", "mode": "flat", "cap_mb": 1000}
    # new: every check passes; S3's acts, each on its own kind; P4 (spec) on S1's zero
    assert r["pass"] and r["failed"] == [] and r["stage"] == "S3"
    assert sorted(r["checks"]) == sorted(a["checks"]) and len(r["checks"]) == 12
    assert r["act_by_kind"] == {"falloff p1": 65229, "bump_l p2": 62712, "bump_l p2v": 2517,
                                "color p35": 127207, "spec zero": 62306}
    assert r["programs_drawn"] == {"P1 -": 65229, "P2 -": 65229, "P3/P5 ignore": 127207,
                                   "P4 -": 62306}
    assert r["p2_primary_colour"] == {"0,0,0,1": 65229}
    t = r["totals"]
    assert r["programs_line"] == RUN71_PROGRAMS
    assert t["draws"] == 4330746 and t["unknown"] == t["unclassified"] == t["soft"] == 0
    assert t["act_zero"] == t["spec"] == 799739 and t["act_drop"] == 0
    assert t["act_zero"] + sum(RUN71_PROGRAMS.values()) == t["draws"]
    assert RUN71_PROGRAMS["p2"] + RUN71_PROGRAMS["p2v"] == t["bump_l"] == t["falloff"]
    # old: S0e's checker fails kinds alone, once for each draw a program drew, and reads no stage
    assert not a["pass"] and a["failed"] == ["kinds"]
    assert a["checks"]["kinds"]["failures"] == sum(v for k, v in r["act"].items() if k != "zero")
    assert a["checks"]["kinds"]["failures"] == 257665
    assert "stage" not in a and "programs_line" not in a and a["act"] == r["act"]


def test_integ_the_whole_run_counts_vary_with_the_run_not_the_dll():
    """Run 72 is run 71 again (the same DLL and cfg; a 1 MB trace): its check passes, and its
    totals line differs from run 71's, as S0e's run 3 (S2's DLL) differs from both - the whole-run
    counts are not a constant of the DLL, so stage-to-stage differences there are no finding."""
    chk, rl = INTEG / "run72_check.txt", INTEG / "run72_retrogl.log"
    if not (chk.exists() and rl.exists()):
        pytest.skip("perf_1222/icdnv10s2/logs/integ: run 72's files absent - NOT checked")
    out = chk.read_text()
    assert "RESULT: PASS" in out and "totals line stage: S3; programs line: drawn p1 912592," in out
    totals = re.compile(r"nv10 totals: .*? - (\d+) draw\(s\) under combiners")
    draws = [int(m.group(1)) for m in totals.finditer(rl.read_text())]
    assert draws[-1] == 4331768 and draws[-1] != 4330746 and draws[-1] != 4332147


# ==== NV10 stage S4 (2026-12-23) ==================================================================
#
# One commit on retro3dfx-0107-nv10, after the S3 review's 7e8a6e2 (not pushed):
#
#   97ad2f9  "NV10 S4: P4 in the flat mode - the true lobe, a projective table read from H".
#            fxnvspec.h (new, pure C: the lobe tables, the coordinates from H, P4's state and
#            program), fxnvsetup.h (the lobe as a hidden ALPHA_8 texture on TMU0, its setup, the
#            render start that writes unit 1's coordinates), fxnvdraw.c (fxnvs_state where
#            fxnvh_state was, the p4 act, the "nv10 p4" line, the lobes freed), fxvb.c (the
#            render-start hook), fxdrv.h (the state, the context's lobes, the externs) and
#            fxapi.c (the ADVERTISED line).
#
# The DLL is perf_1223/icdnv10s4/opengl32_retail_v0.1.107-nv10_2f1a1a9c.dll; the evidence folder
# beside it holds its Wine verdicts (tools/nv10s4_wine.sh: nv10s3_check.py on S3's arms and
# nv10s4_check.py on S4's), its live DOOM 3 run (logs/d3/) and the mutation logs. The commit checks
# SKIP loudly on a clone without 97ad2f9, the DLL checks without the DLL, the evidence checks on a
# checkout without the folder.

S4 = "97ad2f93784acfc352d18af13367b029396dcfea"
S4REFS = S3FIXREFS + (S4,)
EVID4 = CR / "vcr-kmd/evidence/perf_1223/icdnv10s4"
DLL6 = EVID4 / "opengl32_retail_v0.1.107-nv10_2f1a1a9c.dll"
DLL6_MD5 = "2f1a1a9c3f6ab832c1d106ccebfd989c"
WINE5 = EVID4 / "logs/wine/s4_results.txt"       # nv10s4_check.py on S4's arms
WINE5_S3 = EVID4 / "logs/wine/s3_results.txt"    # nv10s3_check.py on S3's arms, this DLL
D3RUN = EVID4 / "logs/d3"
S4FILES = ("fxapi.c", "fxdrv.h", "fxnvdraw.c", "fxnvsetup.h", "fxnvspec.h", "fxvb.c")
ADV_S4 = ("GL_NV_register_combiners ADVERTISED. S4: every draw under combiners is classified and "
          "counted (fxnvmatch.h); P1, A and P3/P5 are drawn with programs of their own and P2 as "
          "the DOT3 pass (fxnvhw.h), and P4 in the flat mode with the true lobe (fxnvspec.h); P4 "
          "in the other modes and any unknown program are not yet: one that writes R, G or B is "
          "dropped, any other is drawn untextured with source alpha 0")
TOT_S4 = ("(S4: P1, P2, A, P3/P5 and, in the flat mode, P4 drawn by programs of their own - the "
          "next two lines; unknown programs, and P4 in the other modes, by S1's rule)")
P4_S4 = ("nv10 p4: drawn %lu (the flat mode's true lobe); texture setups %lu; lobe tables made %lu; "
         "lobe downloads into TMU0 %lu (the first, and each after an eviction); setups that left "
         "it outside TMU0 %lu (must be 0); render starts %lu, of those at the table's zero corner "
         "(source alpha 0): unit 1 not the normalisation cube %lu, fewer than 3 coordinates %lu, "
         "no table %lu; render starts with no TMU0 scale %lu")
P4_ARGS = ["nvd_prog[6]", "fxnv_p4_setups", "fxnv_p4_built", "fxnv_p4_loads", "fxnv_p4_tmu1",
           "fxnv_p4_starts", "fxnv_p4_fb[FXNVS_FB_NOTNORM]", "fxnv_p4_fb[FXNVS_FB_SIZE]",
           "fxnv_p4_fb[FXNVS_FB_NOTABLE]", "fxnv_p4_noscale"]
HOOK4 = ("if (fxMesa->d3state == FXD3S_NV_SPEC) fxnvSpecRenderStart(ctx);")


@functools.lru_cache(maxsize=None)
def _clone6():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in S4REFS):
            return c
    return None


def _need6():
    c = _clone6()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{S4[:8]} (branch {BRANCH}, on the S3 review's {S3FIX[:8]}) - the ICD "
                    "0.1.107-nv10 S4 source checks did NOT run")
    return c


@functools.lru_cache(maxsize=None)
def _src6(ref, path):
    return fss.show(_need6(), ref, path)


def _files6(ref, path):
    rc, out = _git(_need6(), "ls-tree", "-r", "--name-only", ref, path + "/")
    assert rc == 0
    return tuple(p for p in out.split() if p.endswith((".c", ".h")))


def _rgl_call6(ref, fn, prefix):
    """_rgl_call on the S4 clone"""
    b = _body(_src6(ref, f"{GLIDE}/fxnvdraw.c"), fn)
    i = b.index('rgl_log("' + prefix)
    args, end = _call(b, i + len("rgl_log"))
    fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', args[0]))
    return fmt, args[1:], _norm(b[:i] + "@" + b[end:])


def test_s4_the_commit_changes_what_it_says_and_nothing_else():
    c = _need6()
    assert _parent(c, S4) == S3FIX
    assert _changed(c, S3FIX, S4) == {f"{GLIDE}/{f}" for f in S4FILES}
    # one new header and no new .c: the build's source list is S3's
    assert _git(c, "cat-file", "-e", f"{S3FIX}:{GLIDE}/fxnvspec.h")[0] != 0
    assert _git(c, "cat-file", "-e", f"{S4}:{GLIDE}/fxnvspec.h")[0] == 0
    # S1's state, S2's matcher and S3's programs are read, never changed; and the files the
    # rebase onto 0.1.106 meets (fxdd.c, fxsetup.c, fxddtex.c) are not touched at all
    for f in ("fxnv10.h", "fxnvmatch.h", "fxnvhw.h", "fxdd.c", "fxsetup.c", "fxsetup.h",
              "fxddtex.c", "fxtris.c"):
        assert f"{GLIDE}/{f}" not in _changed(c, S3FIX, S4), f
    assert "src/mesa/Makefile.mgw" not in _changed(c, S3FIX, S4)
    want = {
        "fxapi.c": ({"fxMesaCreateContext"}, set(), set(), ([], [])),
        "fxvb.c": ({"fxCheckTexSizes"}, set(), set(), ([], [])),
        "fxnvdraw.c": ({"fxnvHwState", "fxnvEmitUnits", "nvd_act", "nvd_count", "fxnvDestroy"},
                       set(), set(),
                       (["static unsigned long nvd_prog[6];",
                         '"p1", "a", "av", "p35", "p2", "p2v" };'],
                        ['#include "fxnvspec.h"', "static unsigned long nvd_prog[7];",
                         "#define NVD_P4 12", '"p1", "a", "av", "p35", "p2", "p2v", "p4" };'])),
        "fxnvsetup.h": ({"fxnvSetupTexture_NoLock"},
                        {"fxnvSpecFree", "fxnvSpecRenderStart", "fxnv_lobe", "fxnv_p4_setup"},
                        set(),
                        ([], ['#include "fxnvspec.h"', '#include "teximage.h"',
                              "FXNV_CHK(st_s4, FXNVS_ST_NV_SPEC == FXD3S_NV_SPEC && FXD3S_NV_SPEC "
                              "== FXD3S_NV_COLOR + 1);",
                              "unsigned long fxnv_p4_setups, fxnv_p4_built, fxnv_p4_loads, "
                              "fxnv_p4_tmu1, fxnv_p4_starts,",
                              "fxnv_p4_fb[FXNVS_NFB], fxnv_p4_noscale;",
                              "static void fxSetupTextureNvZero_NoLock(GLcontext * ctx);",
                              "static GLvector4f fxnv_p4_vec, fxnv_p4_zero;",
                              "static GLuint fxnv_p4_cap;", "static GLfloat fxnv_p4_zc[4];"])),
        # additions only: a member after S3's last, the state after P3/P5's, the externs
        "fxdrv.h": (set(), set(), set(),
                    ([], ["struct gl_texture_object *nvLobe[4];", "#define FXD3S_NV_SPEC 10",
                          "extern void fxnvSpecRenderStart(GLcontext *ctx);",
                          "extern void fxnvSpecFree(GLcontext *ctx);",
                          "extern unsigned long fxnv_p4_setups, fxnv_p4_built, fxnv_p4_loads, "
                          "fxnv_p4_tmu1,", "fxnv_p4_starts, fxnv_p4_fb[3], fxnv_p4_noscale;"])),
    }
    for f, w in want.items():
        assert _fn_diff(_src6(S3FIX, f"{GLIDE}/{f}"), _src6(S4, f"{GLIDE}/{f}")) == w, f
    # fxapi.c: the ADVERTISED line's text, and nothing else in fxMesaCreateContext
    bo = _literals_joined(_body(_src6(S3FIX, f"{GLIDE}/fxapi.c"), "fxMesaCreateContext"))
    bn = _literals_joined(_body(_src6(S4, f"{GLIDE}/fxapi.c"), "fxMesaCreateContext"))
    assert bo.count(f'"{ADV_S3}"') == 1 and ADV_S4 not in bo
    assert _norm(bn) == _norm(bo.replace(f'"{ADV_S3}"', f'"{ADV_S4}"'))
    # fxvb.c: the render-start hook after the DOT3 palette's, and nothing else
    vo = _norm(_code(_body(_src6(S3FIX, f"{GLIDE}/fxvb.c"), "fxCheckTexSizes")))
    vn = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxvb.c"), "fxCheckTexSizes")))
    pal = "if (fxMesa->d3state == FXD3S_DOT3 || fxMesa->d3state == FXD3S_DOT3V) fxd3PaletteForDraw(ctx);"
    assert vo.count(pal) == 1 and HOOK4 not in vo
    assert vn == vo.replace(pal, pal + " " + HOOK4)
    # ... before the projective check (which reads unit 1's coordinates as they are then)
    assert vn.index(HOOK4) < vn.index("if (!setup_tab[fxMesa->SetupIndex].check_tex_sizes(ctx))")
    # fxnvdraw.c: the emit's units and the state through fxnvspec.h, one line each
    eo = _norm(_code(_body(_src6(S3FIX, f"{GLIDE}/fxnvdraw.c"), "fxnvEmitUnits")))
    en = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxnvdraw.c"), "fxnvEmitUnits")))
    assert eo == "{ return fxnvh_emit_units((int) st, enabled); }"
    assert en == "{ return fxnvs_emit_units((int) st, enabled); }"
    ho = _norm(_code(_body(_src6(S3FIX, f"{GLIDE}/fxnvdraw.c"), "fxnvHwState")))
    hn = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxnvdraw.c"), "fxnvHwState")))
    old_st, new_st = ("st = fxnvh_state(&in, &w);",
                      "st = fxnvs_state(&in, fxnv10_mode_cur == FXNV_FLAT ? FXNVS_P4_FLAT : "
                      "FXNVS_P4_ZERO, &w);")
    assert ho.count(old_st) == 1 and hn == ho.replace(old_st, new_st)
    # the build tag is S3's: the rebase's one known conflict stays the one line
    tag = re.compile(r"^static const char rgl_build_tag\[\] = .*$", re.M)
    assert tag.findall(_src6(S4, f"{GLIDE}/fxdd.c")) == [
        'static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10]";']
    # old: the S3 review's commit changed fxnvsetup.h alone
    assert _changed(c, S3, S3FIX) == {f"{GLIDE}/fxnvsetup.h"}
    assert all(p.endswith((".c", ".h")) for p in _changed(c, S3FIX, S4))


def test_s4_the_pin_is_the_forks_fxnvspec_h_and_the_new_code_is_ours():
    pin = (NATIVE / "fxnvspec_pin.h").read_bytes()
    assert pin == _src6(S4, f"{GLIDE}/fxnvspec.h").encode("latin-1"), (
        "tests/native/fxnvspec_pin.h differs from the fork's fxnvspec.h - copy it again")
    # old: no fxnvspec.h before S4 (the S3 pin, fxnvhw_pin.h, is still the fork's fxnvhw.h)
    assert _git(_need6(), "cat-file", "-e", f"{S3FIX}:{GLIDE}/fxnvspec.h")[0] != 0
    assert (NATIVE / "fxnvhw_pin.h").read_bytes() == _src6(S4, f"{GLIDE}/fxnvhw.h").encode(
        "latin-1")
    # pure C: <math.h>, and fxnvhw.h (whose pin sits beside it) only when not yet in
    hdr = strip_comments(pin.decode("latin-1"))
    assert re.findall(r"^\s*#\s*include\s*(\S+)", hdr, re.M) == ["<math.h>", '"fxnvhw.h"']
    assert re.search(r'#ifndef FXNVHW_H\s*#include "fxnvhw.h"\s*#endif', hdr)
    assert not re.search(r"\bGL(?:enum|uint|int|float|boolean|ubyte|context)\b|\bGr\w+_t\b|"
                         r"\bFx(?:U32|Bool)\b|\bctx->|\bfxMesa\b|\bgr[A-Z]\w*\s*\(", hdr)
    # every function static inline: a file that includes it and reads none gets no code
    fns = re.findall(r"^static __inline \w[\w\s\*]*?\n(\w+)\(", hdr, re.M)
    assert len(fns) == 15 and not re.search(r"^(?!static __inline)\w[\w\s\*]*\n\w+\(", hdr, re.M)
    # included by fxnvdraw.c and fxnvsetup.h alone
    inc = collections.defaultdict(set)
    for p in _files6(S4, GLIDE):
        for h in re.findall(r'^\s*#\s*include\s*"(fxnvspec\.h)"', strip_comments(_src6(S4, p)), re.M):
            inc[h].add(p.rsplit("/", 1)[1])
    assert dict(inc) == {"fxnvspec.h": {"fxnvdraw.c", "fxnvsetup.h"}}
    t = _src6(S4, f"{GLIDE}/fxnvspec.h")
    assert "Our own code (MIT, like the rest of the ICD)" in _norm(t[:600])
    assert not re.search(r"\bGNU\b|General Public License|\bGPL\b", t)
    # the lines S4 added to the other files carry no GPL text either
    for f in S4FILES:
        p = f"{GLIDE}/{f}"
        before = (set(_src6(S3FIX, p).splitlines())
                  if _git(_need6(), "cat-file", "-e", f"{S3FIX}:{p}")[0] == 0 else set())
        added = "\n".join(ln for ln in _src6(S4, p).splitlines() if ln not in before)
        assert added and not re.search(r"\bGNU\b|General Public License|\bGPL\b", added), f


def test_s4_p4s_state_is_reached_only_in_the_flat_mode_under_combiners():
    """With RETROGL_NV10 unset no draw is under combiners (the extension is not advertised), so
    fxnvHwState never runs (S3's test pins its one caller under ctx->NVCombine.enabled); under
    combiners its P4 state needs the flat mode, the combine extension, the matcher's S2 shape,
    kind spec and no R, G or B write. Every S4 code path hangs off that state."""
    spec = strip_comments(_src6(S4, f"{GLIDE}/fxnvspec.h"))
    st = _norm(_code(_body(spec, "fxnvs_state")))
    assert st == ("{ if (p4 == FXNVS_P4_FLAT && in->cmbext && in->why == FXNVM_WHY_S2 && "
                  "in->kind == FXNVM_SPEC && !in->rgb) { *why = 0; return FXNVS_ST_NV_SPEC; } "
                  "return fxnvh_state(in, why); }"), st
    # the only place the state is produced
    assert len(re.findall(r"return FXNVS_ST_NV_SPEC;", spec)) == 1
    allcode = {p.rsplit("/", 1)[1]: strip_comments(_src6(S4, p)) for p in _files6(S4, "src/mesa")}
    assert not [f for f, t in allcode.items() if re.search(r"d3state\s*=\s*FXD3S_NV_SPEC\b", t)]
    # fxnvs_state's one caller: fxnvHwState, whose one caller is S3's block under combiners
    def sites(name):
        n = collections.Counter()
        for p in _files6(S4, GLIDE):
            for f, k in _sites(_src6(S4, p), name).items():
                n[(p.rsplit("/", 1)[1], f)] += k
        return dict(n)
    assert sites("fxnvs_state") == {("fxnvdraw.c", "fxnvHwState"): 1}
    assert sites("fxnvHwState") == {("fxdd.c", "fx_check_IsInHardware"): 1}
    a, b = _if_region(_norm(_code(_body(_src6(S4, f"{GLIDE}/fxdd.c"), "fx_check_IsInHardware"))),
                      "ctx->NVCombine.enabled")
    assert "st = fxnvHwState(ctx, &why);" in _norm(_code(_body(_src6(S4, f"{GLIDE}/fxdd.c"),
                                                              "fx_check_IsInHardware")))[a:b]
    # every S4 path is behind the state, or behind fxnv10_installs (the lobes' free)
    assert sites("fxnvSpecRenderStart") == {("fxvb.c", "fxCheckTexSizes"): 1}
    assert sites("fxnv_p4_setup") == {("fxnvsetup.h", "fxnvSetupTexture_NoLock"): 1}
    assert sites("fxnv_lobe") == {("fxnvsetup.h", "fxnv_p4_setup"): 1}
    assert sites("fxnvSpecFree") == {("fxnvdraw.c", "fxnvDestroy"): 1}
    assert sites("fxnvDestroy") == {("fxapi.c", "fxMesaDestroyContext"): 1}
    ns = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxnvsetup.h"), "fxnvSetupTexture_NoLock")))
    assert ns.count("if (st == FXD3S_NV_SPEC) { fxnv_p4_setup(ctx); return; }") == 1
    dn = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxnvdraw.c"), "fxnvDestroy")))
    assert dn.count("if (fxMesa->glCtx) fxnvSpecFree(fxMesa->glCtx);") == 1
    da = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxapi.c"), "fxMesaDestroyContext")))
    assert "if (fxnv10_installs(fxnv10_mode_cur)) fxnvDestroy(fxMesa);" in da
    # the setup dispatch reaches fxnvSetupTexture_NoLock only for an NV state (S3's, unchanged)
    sd = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxsetup.c"), "fxSetupTexture_NoLock")))
    assert sd == _norm(_code(_body(_src6(S3FIX, f"{GLIDE}/fxsetup.c"), "fxSetupTexture_NoLock")))
    assert "if (FXD3S_IS_NV(fxMesa->d3state)) {" in sd
    # old: S3 drew P4 by fxnvh_state alone (S1's rule) - no P4 state existed
    s3 = strip_comments(_src6(S3FIX, f"{GLIDE}/fxdrv.h"))
    assert "FXD3S_NV_SPEC" not in s3 and "#define FXD3S_NV_COLOR 9" in _norm(s3)


# every name S4 added that code can reach, beside S1's, S2's and S3's
NVREF4 = NVREF3 + r"|\bFXNVS_\w+|\bfxnvs_\w+|\bfxnvSpec\w+|\bfxnv_p4_\w+|\bnvLobe\b"


def _nv_map4(ref):
    out = {}
    for p in _files6(ref, "src/mesa"):
        if not p.endswith(".c") or p in (f"{MAIN}/nvcombine.c", f"{GLIDE}/fxnvdraw.c"):
            continue
        t = _src6(ref, p)
        if not re.search(NVREF4, t):
            continue
        r = _refs(t, NVREF4)
        if r:
            out[p.rsplit("/", 1)[1]] = r
    return out


def test_s4_every_new_reference_is_where_it_is_pinned():
    """The .c files a game reaches gained one reference pair: fxvb.c's render-start hook, a test
    of a state only RETROGL_NV10 sets (fxnvdraw.c and the headers are pinned above)."""
    # old: at the S3 review's head the wider pattern finds exactly S3's map
    assert _nv_map4(S3FIX) == _nvrefs3()
    want = _nvrefs3()
    want["fxvb.c"]["fxCheckTexSizes"] = {"FXD3S_NV_SPEC": 1, "fxnvSpecRenderStart": 1}
    got = _nv_map4(S4)
    assert got == want, sorted(set(got) ^ set(want)) or {
        f: (got.get(f), want.get(f)) for f in got if got.get(f) != want.get(f)}


def test_s4_the_p4_line_prints_what_it_counts():
    fmt, args, rest = _rgl_call6(S4, "fxnvDestroy", "nv10 p4: ")
    assert fmt == P4_S4 and args == P4_ARGS
    conv = [m for m in re.findall(r"%(?:%|l?[udx]|s)", fmt) if m != "%%"]
    assert conv == ["%lu"] * 10 and len(args) == 10
    # old: S3 printed no p4 line
    assert "nv10 p4" not in _src6(S3FIX, f"{GLIDE}/fxnvdraw.c")
    # the totals line names S4, and is otherwise S3's (its arguments too); the programs line is S3's
    f4, a4, _ = _rgl_call6(S4, "fxnvDestroy", "nv10 totals: ")
    f3, a3, _ = _rgl_call6(S3FIX, "fxnvDestroy", "nv10 totals: ")
    assert f3.count(TOT_S3) == 1 and TOT_S4 not in f3
    assert f4 == f3.replace(TOT_S3, TOT_S4) and a4 == a3
    fp, ap, _ = _rgl_call6(S4, "fxnvDestroy", "nv10 programs: ")
    assert fp == PROG_S3 and ap == PROG_ARGS
    # P4 is nvd_act's 12, nvd_prog's 6 (12 - NVD_P1), named "p4"
    nd = strip_comments(_src6(S4, f"{GLIDE}/fxnvdraw.c"))
    nvd = dict((k, int(v)) for k, v in re.findall(r"^#define NVD_(\w+) (\d+)$", nd, re.M))
    assert nvd == {"UNK": 8, "ZERO": 0, "DROP": 1, "RM": 2, "SW": 3, "HW": 4, "ODD": 5, "P1": 6,
                   "A": 7, "AV": 8, "P35": 9, "P2": 10, "P2V": 11, "P4": 12}
    names = re.search(r"nvd_actname\[\] = \{(.*?)\};", nd, re.S).group(1)
    assert re.findall(r'"([^"]*)"', names) == ["zero", "drop", "rm", "sw", "hw", "?", "p1", "a",
                                               "av", "p35", "p2", "p2v", "p4"]
    assert "static unsigned long nvd_prog[7];" in _norm(nd)
    act = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxnvdraw.c"), "nvd_act")))
    assert ("case FXD3S_NV_COLOR: return NVD_P35; case FXD3S_NV_SPEC: return NVD_P4; "
            "default: break; }") in act
    cnt = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxnvdraw.c"), "nvd_count")))
    assert ("case NVD_P1: case NVD_A: case NVD_AV: case NVD_P35: case NVD_P2: case NVD_P2V: "
            "case NVD_P4: nvd_prog[act - NVD_P1]++; break;") in cnt
    # each counter is declared in fxdrv.h, defined in fxnvsetup.h and counted there
    dh = _norm(strip_comments(_src6(S4, f"{GLIDE}/fxdrv.h")))
    assert ("extern unsigned long fxnv_p4_setups, fxnv_p4_built, fxnv_p4_loads, fxnv_p4_tmu1, "
            "fxnv_p4_starts, fxnv_p4_fb[3], fxnv_p4_noscale;") in dh
    su = strip_comments(_src6(S4, f"{GLIDE}/fxnvsetup.h"))
    for a in ("fxnv_p4_setups", "fxnv_p4_built", "fxnv_p4_loads", "fxnv_p4_tmu1",
              "fxnv_p4_starts", "fxnv_p4_noscale"):
        assert len(re.findall(r"\b" + a + r"\+\+", su)) == 1, f"{a} is not counted once"
    assert len(re.findall(r"\bfxnv_p4_fb\[fb\]\+\+", su)) == 1
    # the reasons are fxnvspec.h's, and the array as long as they are
    spec = _norm(strip_comments(_src6(S4, f"{GLIDE}/fxnvspec.h")))
    for s in ("#define FXNVS_FB_NOTNORM 0", "#define FXNVS_FB_SIZE 1", "#define FXNVS_FB_NOTABLE 2",
              "#define FXNVS_NFB 3"):
        assert s in spec, s


def test_s4_the_coordinates_and_the_setup_are_the_designs():
    """The coordinates the render start writes (fxnvs_coord: s, t from H and k = 1/(2R), q = Hz,
    the TMU's scale over the emit's), the zero corner of every fallback, and the setup: the lobe
    on TMU0, P4's program (P1's Glide program with the lobe as the texture), no palette."""
    rs = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxnvsetup.h"), "fxnvSpecRenderStart")))
    for s in ("const GLvector4f *in = VB->TexCoordPtr[1];",
              "if (!ti || !ti->validated) fb = FXNVS_FB_NOTABLE;",
              "else if (!in || in->size < 3) fb = FXNVS_FB_SIZE;",
              "else if (!cube || cube->Target != GL_TEXTURE_CUBE_MAP_ARB || fxcm_kind(cube) != "
              "FXCM_KIND_NORM) fb = FXNVS_FB_NOTNORM;",
              "const GLfloat k = fxnvs_k(FXNVS_LOBE_FLAT);",
              # no TMU0 scale (S1's rule left it at 0 - the probe's p4noscale): the lobe's
              "if (!(fxMesa->s0scale > 0.0f) || !(fxMesa->t0scale > 0.0f)) { fxMesa->s0scale = "
              "ti->sScale; fxMesa->t0scale = ti->tScale; fxMesa->inv_s0scale = 1.0F / ti->sScale; "
              "fxMesa->inv_t0scale = 1.0F / ti->tScale; fxnv_p4_noscale++; }",
              "as = ti->sScale * fxMesa->inv_s0scale; at = ti->tScale * fxMesa->inv_t0scale;",
              "fxnvs_coord((const GLfloat *) h, k, c); out[i][0] = c[0] * as; out[i][1] = c[1] * "
              "at; out[i][2] = c[2]; out[i][3] = c[3];",
              "fxnv_p4_fb[fb]++; fxnvs_coord_zero(fxnv_p4_zc);",
              "v->count = n; VB->TexCoordPtr[1] = v; VB->TexCoordPtr[0] = v; }"):
        assert s in rs, s
    spec = strip_comments(_src6(S4, f"{GLIDE}/fxnvspec.h"))
    assert _norm(_code(_body(spec, "fxnvs_coord"))) == (
        "{ out[0] = h[0] * k + h[2] * 0.5f; out[1] = h[1] * k + h[2] * 0.5f; out[2] = 0.0f; "
        "out[3] = h[2]; }")
    assert _norm(_code(_body(spec, "fxnvs_coord_zero"))) == (
        "{ out[0] = 0.0f; out[1] = 0.0f; out[2] = 0.0f; out[3] = 1.0f; }")
    assert _norm(_code(_body(spec, "fxnvs_emit_units"))) == (
        "{ return st == FXNVS_ST_NV_SPEC ? (enabled & 2u) : fxnvh_emit_units(st, enabled); }")
    assert _norm(_code(_body(spec, "fxnvs_program"))) == (
        "{ if (st == FXNVS_ST_NV_SPEC) return fxnvh_program(FXNVH_ST_NV_FALLOFF, FXNVM_V_NONE, 0, "
        "p); return fxnvh_program(st, variant, vertex, p); }")
    p4 = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxnvsetup.h"), "fxnv_p4_setup")))
    for s in ("lobe = fxnv_lobe(ctx, FXNVS_LOBE_FLAT); if (!lobe) { fxSetupTextureNvZero_NoLock(ctx); "
              "return; }", "fxnvs_program(FXNVS_ST_NV_SPEC, FXNVM_V_NONE, 0, &p);",
              "if (ti->isInTM && ti->whichTMU != FX_TMU0) fxTMMoveOutTM(fxMesa, lobe);",
              "if (!ti->isInTM) { fxTMMoveInTM_NoLock(fxMesa, lobe, FX_TMU0); fxnv_p4_loads++; }",
              "u1->_Current = lobe; u1->_ReallyEnabled = TEXTURE_2D_BIT; "
              "fxSetupTextureSingleTMUNapalm_NoLock(ctx, 1); u1->_Current = cur; "
              "u1->_ReallyEnabled = re;"):
        assert s in p4, s
    # no palette and no record: the lobe is ALPHA_8 (fxnv_lobe), and the setup never names them
    lo = _norm(_code(_body(_src6(S4, f"{GLIDE}/fxnvsetup.h"), "fxnv_lobe")))
    for s in ("const GLint n = fxnvs_lobe_size(lobe);", "fxnvs_table(lobe, tab);",
              "_mesa_init_teximage_fields(ctx, GL_TEXTURE_2D, img, n, n, 1, 0, GL_ALPHA8);",
              "fxDDTexImage2D(ctx, GL_TEXTURE_2D, 0, GL_ALPHA8, n, n, 0, GL_ALPHA, "
              "GL_UNSIGNED_BYTE, tab, &ctx->DefaultPacking, o, img);",
              "v = (GLfloat) GL_LINEAR; fxDDTexParam(ctx, GL_TEXTURE_2D, o, GL_TEXTURE_MIN_FILTER, "
              "&v); fxDDTexParam(ctx, GL_TEXTURE_2D, o, GL_TEXTURE_MAG_FILTER, &v); v = (GLfloat) "
              "GL_CLAMP_TO_EDGE; fxDDTexParam(ctx, GL_TEXTURE_2D, o, GL_TEXTURE_WRAP_S, &v); "
              "fxDDTexParam(ctx, GL_TEXTURE_2D, o, GL_TEXTURE_WRAP_T, &v);",
              "fxMesa->nvLobe[lobe] = o; fxnv_p4_built++; return o;"):
        assert s in lo, s
    assert lo.count("GL_NEAREST") == lo.count("GL_REPEAT") == 0
    assert not re.search(r"d3pal|Palette|palette", p4 + lo)
    # old: S3's setup had no P4 branch
    assert "FXD3S_NV_SPEC" not in _src6(S3FIX, f"{GLIDE}/fxnvsetup.h")


def _s4_dll_checks(path, md5):
    data = _need_s2dll(path, md5)
    assert b"[voodoo-cleanroom 0.1.107-nv10]" in data and b"[voodoo-cleanroom 0.1.105]" not in data
    for s in (ADV_S4.encode(), b"nv10 totals: RETROGL_NV10=%s " + TOT_S4.encode(),
              PROG_S3.encode(), P4_S4.encode(), S1TAIL.encode(),
              b"# retrogl nv10 trace v1 - exe %s, RETROGL_NV10=%s, at most %lu MB (icdnv10s2/README.md)\n"):
        assert data.count(s) == 1, s[:60]
    for s in (ADV_S3.encode(), TOT_S3.encode(), ADV_S2.encode(), TOT_S2.encode()):
        assert s not in data, s[:60]
    out = subprocess.run([MNM, str(path)], capture_output=True, text=True, check=True).stdout
    syms = {p[2]: p[1] for p in (ln.split() for ln in out.splitlines()) if len(p) == 3}
    for s in ("_fxnvSpecRenderStart", "_fxnvSpecFree", "_fxnvHwState", "_fxnvEmitUnits",
              "_fxnvVertexUnits", "_fxnvInstall", "_fxnvClassify", "_fxnvDestroy",
              "_fxd3PaletteForDraw"):
        assert syms.get(s) == "T", s
    assert syms.get("_fxnvSetupTexture_NoLock") == "t"
    for s in ("_fxnv_p4_setups", "_fxnv_p4_built", "_fxnv_p4_loads", "_fxnv_p4_tmu1",
              "_fxnv_p4_starts", "_fxnv_p4_fb", "_fxnv_p4_noscale", "_fxnv_amb_sent",
              "_fxnv_setups"):
        assert syms.get(s) == "B", s                            # zero-initialised counters
    funcs = _disasm(path)
    n = sum(len(v) for v in funcs.values())
    assert len(funcs) > 3000 and n > 200000, "the DLL was not disassembled"
    assert {"_fxnvSpecRenderStart", "_fxnvSpecFree", "_fxnvSetupTexture_NoLock"} <= set(funcs)
    bad = sorted({f for f, v in funcs.items() for i in v if _sse2(i[1], i[2])})
    assert bad == [], f"SSE2 in {bad[:20]}"


def test_s4_the_dll_carries_p4_and_no_sse2():
    _s4_dll_checks(DLL6, DLL6_MD5)
    # old: the S3 review's DLL has none of S4's functions or lines
    if DLL5.exists():
        d5 = DLL5.read_bytes()
        assert P4_S4.encode() not in d5 and ADV_S3.encode() in d5 and TOT_S3.encode() in d5
        out = subprocess.run([MNM, str(DLL5)], capture_output=True, text=True, check=True).stdout
        assert "_fxnvSpecRenderStart" not in out and "_fxnv_p4_noscale" not in out


def test_s4_the_dll_imports_and_exports_what_0_1_105_does():
    _s2_dll_tables(DLL6, DLL6_MD5)


E2E = re.compile(r"^(s4[a-z]+)\s+(\w+)\s+(\d+) samples \(\s*(\d+) lit\) through the recorded "
                 r"state, against nvref: source alpha max\s+(\S+) LSB, destination max\s+(\S+)"
                 r"(.*)$")
P4FLAT = ("p4n", "p4span", "p4flat", "p4h3", "p4neg", "p4cross", "p4far", "p4stale", "p4noscale",
          "o1p4_p4", "o3p4_p4", "p4m")


def test_s4_the_wine_run_passed_on_this_dll():
    """nv10s4_check.py's verdict on 2f1a1a9c against 0.1.105's DLL: the unset path (u4/u4d equal
    to r4/r4d: the extension string, the ARB recording byte for byte, the log beyond the one nv10
    line and the six caps markers), P4's programming, its table and coordinates, the end-to-end
    bound (the lobe's 3.02 + 2 LSB, through the doubling blend), the zero corner, the palette
    owner with P4 by its own program (F3), the other modes' S1 rule, the reuse arms (F2); and
    nv10s3_check.py's on S3's arms, run on the same DLL."""
    if not (WINE5.exists() and WINE5_S3.exists()):
        pytest.skip(f"{WINE5} or {WINE5_S3} absent - the S4 Wine verdicts were NOT checked")
    lines = WINE5.read_text().splitlines()
    assert lines[0] == f"nv10s4_check: ICD md5 {DLL6_MD5}, reference (0.1.105) md5 {DLL105_MD5}"
    assert lines[-1] == "RESULT: PASS"
    assert not [ln for ln in lines if re.match(r"\s*FAIL\b", ln)]
    for arm in ("u4    r4  ", "u4d   r4d ", "f4    r4  ", "f4d   r4d ", "s4v   u4  ",
                "s4d   u4d ", "s4on  s4v ", "s4rat s4v ", "s4fold s4v ", "s4nos s4v ",
                "s4vr  s4v ", "s4dr  s4d "):
        assert any(ln.startswith(f"same {arm}") for ln in lines), arm
    for arm in ("u4    r4  ", "u4d   r4d "):     # the unset path: byte for byte, the log too
        got = [ln for ln in lines if ln.startswith(f"same {arm}")]
        assert len(got) == 2 and all("byte for byte" in ln for ln in got), got
        assert 'beyond the candidate\'s one line "nv10: mode 0 ... GL_NV_register_combiners not ' \
               'advertised, none of its entry points installed (0.1.105)"' in got[1]
    for arm in ("s4v", "s4d"):
        # 14 P4 draws: the probe's 13 of the first S4 run (logs/d3's DLL, the same bytes) and
        # p4noscale, after the draw by S1's rule that leaves TMU0's scale at 0
        assert any(ln.startswith(f"{arm}   P4 programming: 14 of 14 P4 draws") for ln in lines)
        assert any(ln.startswith(f"{arm}   P4 coordinates: 14 of 14 P4 draws") for ln in lines)
        assert not any(" 13 of 13 P4 draws" in ln for ln in lines)
        for n in ("p4flat", "p4h3", "p4stale", "p4noscale", "o1p4_p4", "o3p4_p4"):
            assert any(re.match(rf"{arm}\s+{n}\s+= p4span's draw", ln) for ln in lines), (arm, n)
        assert f"{arm}   s4_pre_zero by S1's rule: untextured, the frame buffer's alpha 0 (A " \
            "under a two-sided stencil, unit 0 a texture never validated)" in lines, arm
        cnt = [ln for ln in lines if ln.startswith(f"{arm}   the ICD's own counts: ")]
        assert len(cnt) == 1 and "58 draws under combiners, spec 14, bump_l 20; drawn with " \
            "source alpha 0 2;" in cnt[0] and "1 render start(s) found no TMU0 scale" in cnt[0], cnt
        for n in ("p4h2", "p4cc"):
            assert any(re.match(rf"{arm}\s+{n}\s+3528 samples: the zero corner .* source alpha 0 "
                                r"at every one", ln) for ln in lines), (arm, n)
        assert any(ln.startswith(f"{arm}   palette record with P4 by its own program (the S3 "
                                 "review's F3): O1 = P2 flat key, P4, P2 flat key sends 1, 0, 0")
                   for ln in lines), arm
    for c, r in (("s4vr", "s4v"), ("s4dr", "s4d")):
        ln = [x for x in lines if x.startswith(f"same {c}")][0]
        assert "71 of 75 draws reused" in ln and "4 transformed" in ln, ln
        assert "69 of 73" not in ln         # the first run's, before s4_pre_zero and p4noscale
    for arm, mode in (("s4rat", "ratio"), ("s4fold", "fold"), ("s4nos", "nospec")):
        assert any(ln.startswith(f"{arm} RETROGL_NV10={mode}: all 14 P4 draws by S1's rule") and
                   "and s4_pre_zero as in the flat mode; O1/O3 send 1, 0, 0" in ln
                   for ln in lines), arm
        assert any(ln.startswith(f"{arm} the ICD's own counts: 58 draws under combiners, spec 14,"
                                 " bump_l 20; drawn with source alpha 0 16;") and
                   ln.endswith("p4: nothing (P4 by S1's rule)") for ln in lines), arm
    # end to end: within the bound in the flat mode, >= 250 LSB from GL (S1's rule, the old
    # behaviour) in the others; nothing lit where H points away
    e2e = {}
    for ln in lines:
        m = E2E.match(ln)
        if m:
            e2e[(m.group(1), m.group(2))] = (int(m.group(4)), float(m.group(5)), float(m.group(6)),
                                             m.group(7))
    for arm in ("s4v", "s4d", "s4rat", "s4fold", "s4nos"):
        for n in P4FLAT:
            assert (arm, n) in e2e, (arm, n)
    for arm in ("s4v", "s4d"):
        for n in P4FLAT:
            lit, src, dst, tail = e2e[(arm, n)]
            assert src <= 5.02 and dst <= 2 * 5.02 + 2 and tail.startswith(" - within 3.02 + 2"), (
                arm, n, src, dst, tail)
        assert e2e[(arm, "p4n")][1] > 2.0 and e2e[(arm, "p4n")][0] > 2000
        assert e2e[(arm, "p4neg")][0] == e2e[(arm, "p4far")][0] == 0
    for arm in ("s4rat", "s4fold", "s4nos"):
        for n in P4FLAT:
            lit, src, dst, tail = e2e[(arm, n)]
            if n in ("p4neg", "p4far"):
                assert lit == 0 and "nothing lit" in tail
            else:
                assert src >= 250.0 and "(S1's rule, the old behaviour: >= 250, outside)" in tail
    # S3's arms on this DLL: S3's checker passes them
    s3 = WINE5_S3.read_text().splitlines()
    assert s3[0] == f"nv10s3_check: ICD md5 {DLL6_MD5}, reference (0.1.105) md5 {DLL105_MD5}"
    assert s3[-1] == "RESULT: PASS" and not [ln for ln in s3 if re.match(r"\s*FAIL\b", ln)]
    for arm in ("u1   r1", "u1d  r1d", "u3   r3", "u3d  r3d", "f3   r3", "f3d  r3d", "pu   pr",
                "pf   pr", "pud  prd", "pfd  prd", "s3v  u3", "s3d  u3d", "s3vr s3v", "s3dr s3d"):
        assert any(ln.startswith(f"same {arm}") for ln in s3), arm
    # old: the S3 review's verdict is on its own DLL, 65630394, with no S4 arm
    if WINE4.exists():
        t4 = WINE4.read_text()
        assert DLL5_MD5 in t4.splitlines()[0] and DLL6_MD5 not in t4
        assert not re.search(r"^(?:same s4|s4v )", t4, re.M)


def test_s4_the_harness_runs_s4s_cases():
    tools = CR / "tools"
    paths = [tools / f for f in ("nv10s4_probe.c", "nv10s4_check.py", "nv10s4_wine.sh",
                                 "nv10s4_eval.c", "nv10s3_probe.c")]
    if not all(p.exists() for p in paths):
        pytest.skip(f"{tools}: the nv10s4 harness is absent - NOT checked")
    probe, check, wine, ev, p3 = (p.read_text() for p in paths)
    # S4's probe is S3's with its cases at S3's two hooks; S3's probe defines neither
    assert '#include "nv10s3_probe.c"' in probe
    assert "#define NV10S3_ARB s4_arb" in probe and "#define NV10S3_THEN s4_nv" in probe
    hooks = re.findall(r"#ifdef (NV10S3_\w+)\n(?:\s*/\*.*?\*/\n)?\s*(NV10S3_\w+)\(([^)]*)\);\n#endif",
                       p3, re.S)
    assert hooks == [("NV10S3_ARB", "NV10S3_ARB", ""),
                     ("NV10S3_THEN", "NV10S3_THEN", "nvarg && nvext && nproc == 13")]
    assert len(re.findall(r"NV10S3_", strip_comments(p3))) == 4
    for n in ("p4n", "p4span", "p4flat", "p4h3", "p4h2", "p4cc", "p4neg", "p4cross", "p4far",
              "p4stale", "s4_pre_zero", "p4noscale", "o1p4_p4", "o3p4_p4", "p4m", "s4a_p4shape",
              "s4a_u1proj", "s4a_2dq"):
        assert re.search(r'"%s"' % n, probe), n
    # p4noscale: S1's rule over a texture never validated leaves TMU0's scale at 0 just before
    i, j = probe.index('tex_rgba(&tx_fresh, 8, 8, t_flat);'), probe.index('case_end("s4_pre_zero", 1);')
    assert i < j < probe.index('p4_draw("p4noscale", 1, tx_bump_s, tx_ncube, hspan, 4, 0);')
    assert "p_glEnable(P_GL_STENCIL_TWO_SIDE);" in probe[i:j] and "u2d(0, tx_fresh);" in probe[i:j]
    # the S4 review appended p4noscale2 (R1) and counts the render starts with no TMU0 scale per
    # arm (test_s4r_the_harness_runs_the_reviews_cases); S4's harness had six and 1
    assert 'P4SAME = ["p4flat", "p4h3", "p4stale", "p4noscale", "o1p4_p4", "o3p4_p4", "p4noscale2"]' \
        in check
    assert 'S1S4 = ["s4_pre_zero"]' in check and 'NOSCALE = {"s4v": 3, "s4d": 2}' in check
    assert 'P4SAME = ["p4flat", "p4h3", "p4stale", "p4noscale", "o1p4_p4", "o3p4_p4"]' not in check
    assert "NOSCALE = 1" not in check
    # every arm, the unset ones against 0.1.105's DLL
    for arm, dll, rest in (("u4", "retrogl.dll", '"" $N $IN'), ("r4", "retrogl_ref.dll", '"" $N $IN'),
                           ("u4d", "retrogl.dll", '"" $N $IN $D'),
                           ("r4d", "retrogl_ref.dll", '"" $N $IN $D'),
                           ("s4v", "retrogl.dll", "--nv $N $IN RETROGL_NV10=flat"),
                           ("s4d", "retrogl.dll", "--nv $N $IN $D RETROGL_NV10=flat"),
                           ("s4vr", "retrogl.dll", "--nv $N $IN RETROGL_NV10=flat $R"),
                           ("s4dr", "retrogl.dll", "--nv $N $IN $D RETROGL_NV10=flat $R"),
                           ("s4on", "retrogl.dll", "--nv $N $IN RETROGL_NV10=1"),
                           ("s4rat", "retrogl.dll", "--nv $N $IN RETROGL_NV10=ratio"),
                           ("s4fold", "retrogl.dll", "--nv $N $IN RETROGL_NV10=fold"),
                           ("s4nos", "retrogl.dll", "--nv $N $IN RETROGL_NV10=nospec")):
        assert re.search(r"^s4 %s\s+%s\s+%s$" % (re.escape(arm), re.escape(dll), re.escape(rest)),
                         wine, re.M), arm
    assert 'python3 -I "$HERE/tools/nv10s3_check.py" "$OUT"' in wine
    assert 'python3 -I "$HERE/tools/nv10s4_check.py" "$OUT/s4"' in wine
    assert '--name "nv10s4-wine-$RUNNO"' in wine
    assert "BOUND = 3.02" in check and 'P4ZERO = ' in check
    assert "nvref.h" in ev
    # old: S3's harness runs S3's arms alone, and its probe compiles to S3's cases
    s3w = (tools / "nv10s3_wine.sh").read_text()
    assert "s4v" not in s3w and "nv10s4" not in s3w


def test_s4_the_live_run_passes_s4s_check():
    """DOOM 3 demo1 under Wine on 2f1a1a9c (logs/d3/): S4's trace checker passes it, every spec
    draw is P4's, and the whole run's lines add up within the run (whole-run totals differ by
    about 1,000 draws between identical runs: no exact total is compared across runs). S3's
    checker (the old value) fails it on every P4 draw and on the stage."""
    import json
    new, old, run, log = (D3RUN / "run1_check.json", D3RUN / "check_run1_s3checker.json",
                          D3RUN / "run1_run.txt", D3RUN / "run1_retrogl.log")
    if not all(p.exists() for p in (new, old, run, log)):
        pytest.skip(f"{D3RUN}: the live run's files are absent - NOT checked")
    r, a = json.loads(new.read_text()), json.loads(old.read_text())
    txt = run.read_text()
    assert ("icd %s 3039390 " % DLL6_MD5) in txt
    assert ("opengl32.dll in the tree %s" % DLL6_MD5) in txt
    assert "cfg wait 2300;vid_restart;wait 120;quit" in txt and "doom3: exited rc=0" in txt
    assert r["header"] == a["header"] == {"exe": "DOOM3.exe", "mode": "flat", "cap_mb": 1000}
    assert r["pass"] and r["failed"] == [] and r["stage"] == "S4"
    # per draw: every spec draw P4's lobe, each other kind its S3 program
    abk = r["act_by_kind"]
    assert set(abk) == {"falloff p1", "bump_l p2", "bump_l p2v", "color p35", "spec p4"}
    assert abk["spec p4"] == r["kinds"]["spec"] == r["programs_drawn"]["P4 -"] > 50000
    assert r["state_checked"]["spec"] == abk["spec p4"]
    # within the run: the lines add up, nothing drawn with source alpha 0
    t = r["totals"]
    assert t["act_zero"] == t["act_drop"] == 0 and t["unknown"] == t["soft"] == 0
    assert t["spec"] == r["p4_line"]
    assert sum(r["programs_line"].values()) + r["p4_line"] == t["draws"]
    assert r["programs_line"]["p2"] + r["programs_line"]["p2v"] == t["bump_l"] == t["falloff"]
    # the p4 line: one table, downloaded once, never outside TMU0, no zero-corner render start
    p4 = [ln for ln in log.read_text().splitlines() if ln.startswith("nv10 p4: ")][-1]
    m = re.match(r"nv10 p4: drawn (\d+) .*?; texture setups (\d+); lobe tables made (\d+); lobe "
                 r"downloads into TMU0 (\d+) .*?; setups that left it outside TMU0 (\d+) .*?; "
                 r"render starts (\d+), of those at the table's zero corner .*?: unit 1 not the "
                 r"normalisation cube (\d+), fewer than 3 coordinates (\d+), no table (\d+); render "
                 r"starts with no TMU0 scale (\d+)$", p4)
    d, setups, made, loads, out, starts, fb0, fb1, fb2, nosc = (int(x) for x in m.groups())
    assert d == r["p4_line"] and made == loads == 1 and out == fb0 == fb1 == fb2 == 0
    assert 0 < starts <= d and 0 < setups <= d
    # old: S3's checker fails it - kinds on each P4 draw, totals on the stage it does not know
    assert not a["pass"] and a["failed"] == ["kinds", "totals"]
    assert a["checks"]["kinds"]["failures"] == abk["spec p4"]
    assert any("names stage S4: this checker knows the acts of S2, S3 only" in e
               for e in a["checks"]["totals"]["examples"])


def test_s4_the_evidence_folder_holds_what_its_md5sums_say():
    sums = EVID4 / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1223/icdnv10s4/MD5SUMS absent - NOT checked")
    names = {}
    for line in sums.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            md5, name = line.split(None, 1)
            names[name.strip().lstrip("*")] = md5
    for n in (DLL6.name, "README.md", "logs/build.txt", "logs/mergetree.txt",
              "logs/wine/s3_results.txt", "logs/wine/s4_results.txt", "logs/wine/harness.txt",
              "logs/tests/native_spec.txt", "logs/tests/python.txt",
              "logs/d3/run1_check.txt", "logs/d3/run1_check.json",
              "logs/d3/check_run1_s3checker.txt", "logs/d3/check_run1_s3checker.json",
              "logs/d3/run1_run.txt", "logs/d3/run1_retrogl.log", "logs/d3/keyscan.txt",
              "logs/d3/reduce_run1.txt", "logs/mutation/native_mutants_s4.txt",
              "logs/mutation/dll_mutants_s4.txt", "logs/mutation/check_mutants_s4.txt",
              "logs/mutation/trace_mutants_s4.txt", "logs/mutation/py_mutants_s4.txt"):
        assert n in names, n
    # the S4 review's DLL beside S4's (S4's stays: the review's old-value checks read it)
    for n in (DLL7.name, "logs/review/build.txt", "logs/review/mergetree.txt",
              "logs/review/harness.diff", "logs/wine_review/s3_results.txt",
              "logs/wine_review/s4_results.txt", "logs/wine_review/harness.txt",
              "logs/wine_review/s4_results_old_dll_2f1a1a9c.txt",
              "logs/wine_review/harness_old_dll_2f1a1a9c.txt", "logs/d3_review/run43_check.json",
              "logs/d3_review/run43_check.txt", "logs/d3_review/run43_run.txt",
              "logs/d3_review/run43_retrogl.log", "logs/r2/run41_retrogl.log",
              "logs/r2/run42_retrogl.log", "logs/r2/instrument.py",
              "logs/mutation/dll_mutants_review.txt", "logs/mutation/check_mutants_review.txt",
              "logs/mutation/py_mutants_review.txt", "logs/tests/python_review.txt",
              "logs/tests/native_review.txt", "logs/keyscan_review.txt"):
        assert n in names, n
    assert names[DLL6.name] == DLL6_MD5 and names[DLL7.name] == DLL7_MD5
    assert sorted(n for n in names if n.endswith(".dll")) == sorted([DLL6.name, DLL7.name])
    assert "MD5SUMS" not in names
    checked = 0
    for n, md5 in names.items():
        p = EVID4 / n
        if p.exists():
            assert hashlib.md5(p.read_bytes()).hexdigest() == md5, n
            checked += 1
    if not checked:
        pytest.skip("perf_1223/icdnv10s4: no file MD5SUMS names is in this checkout - NOT checked")


# ---- the S4 review (2026-12-23): R1 TMU0's scale put back, R3 P4's arrays per context, R4 P4's
# render start in front of fxCheckTexSizes (0.1.105's again) - commit 6406e7a; R2, R6 and R8 in the
# harness (tools/nv10s4_probe.c, nv10s4_check.py). Evidence: perf_1223/icdnv10s4 (README.md,
# "The S4 review"), logs/review, logs/wine_review, logs/d3_review.
S4R = "6406e7aecc838a8dfbc6796dea9b67caf8bd4db6"
S4RREFS = S4REFS + (S4R,)
DLL7 = EVID4 / "opengl32_retail_v0.1.107-nv10_26623b36.dll"
DLL7_MD5 = "26623b36a70aae11c9b9b8530ebeac0d"
WINE6 = EVID4 / "logs/wine_review/s4_results.txt"          # the review's harness on this DLL
WINE6_S3 = EVID4 / "logs/wine_review/s3_results.txt"       # S3's arms on this DLL
WINE6_OLD = EVID4 / "logs/wine_review/s4_results_old_dll_2f1a1a9c.txt"   # ... on S4's DLL
D3RUN7 = EVID4 / "logs/d3_review"
S4RFILES = ("fxdrv.h", "fxnvdraw.c", "fxnvsetup.h", "fxvb.c")
REVIEW_CASES = ("p4noscale2", "s4_pre_sw", "p4sw", "p4rgb", "p4ev_fill", "p4evict", "p2flat_v",
                "p4afterv")


@functools.lru_cache(maxsize=None)
def _clone7():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in S4RREFS):
            return c
    return None


def _need7():
    c = _clone7()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{S4R[:8]} (branch {BRANCH}, the S4 review on {S4[:8]}) - the S4 review's "
                    "source checks did NOT run")
    return c


@functools.lru_cache(maxsize=None)
def _src7(ref, path):
    return fss.show(_need7(), ref, path)


def _files7(ref, path):
    rc, out = _git(_need7(), "ls-tree", "-r", "--name-only", ref, path + "/")
    assert rc == 0
    return tuple(p for p in out.split() if p.endswith((".c", ".h")))


def _sites7(ref, name, path=GLIDE):
    n = collections.Counter()
    for p in _files7(ref, path):
        for f, k in _sites(_src7(ref, p), name).items():
            n[(p.rsplit("/", 1)[1], f)] += k
    return dict(n)


def _writes7(ref, rx, path=GLIDE):
    """{(file, function or None): n} of every match of rx (an assignment) outside comments"""
    n = collections.Counter()
    for p in _files7(ref, path):
        t = _src7(ref, p)
        if not re.search(rx, strip_comments(t)):
            continue
        for f, k in _refs(t, rx).items():
            n[(p.rsplit("/", 1)[1], f)] += sum(k.values())
    return dict(n)


def test_s4r_the_commit_changes_what_it_says_and_nothing_else():
    c = _need7()
    assert _parent(c, S4R) == S4
    assert _changed(c, S4, S4R) == {f"{GLIDE}/{f}" for f in S4RFILES}
    # S4's lobe, coordinates and state (fxnvspec.h) and every file the rebase onto 0.1.106 meets
    # beside fxdrv.h are not touched
    for f in ("fxnvspec.h", "fxnvmatch.h", "fxnvhw.h", "fxnv10.h", "fxapi.c", "fxdd.c", "fxsetup.c",
              "fxsetup.h", "fxddtex.c", "fxtris.c"):
        assert f"{GLIDE}/{f}" not in _changed(c, S4, S4R), f
    want = {
        "fxvb.c": ({"fxCheckTexSizes"}, set(), set(), ([], [])),
        "fxnvdraw.c": ({"fxnv_run"}, set(), set(), ([], [])),
        "fxnvsetup.h": ({"fxnvSpecRenderStart", "fxnv_p4_setup", "fxnvSpecFree"},
                        {"fxnv_p4_start", "fxnvSpecDrawn"}, set(),
                        (["static GLvector4f fxnv_p4_vec, fxnv_p4_zero;", "static GLuint fxnv_p4_cap;",
                          "static GLfloat fxnv_p4_zc[4];"],
                         ["static void fxnv_p4_start(GLcontext *ctx);"])),
        # additions after S4's last member, and S4's render-start extern exchanged for the restore's
        "fxdrv.h": (set(), set(), set(),
                    (["extern void fxnvSpecRenderStart(GLcontext *ctx);"],
                     ["GLvector4f nvP4Vec, nvP4Zero;", "GLuint nvP4Cap;", "GLfloat nvP4Zc[4];",
                      "GLfloat nvP4Scale[4];", "GLboolean nvP4Put;",
                      "extern void fxnvSpecDrawn(GLcontext *ctx);"])),
    }
    for f, w in want.items():
        assert _fn_diff(_src7(S4, f"{GLIDE}/{f}"), _src7(S4R, f"{GLIDE}/{f}")) == w, f
    # fxvb.c is the S3 review's again, byte for byte, and fxCheckTexSizes 0.1.105's (R4)
    vb = f"{GLIDE}/fxvb.c"
    assert _src7(S4R, vb) == _src7(S3FIX, vb)
    assert _body(_src7(S4R, vb), "fxCheckTexSizes") == _body(_src7(BASE, vb), "fxCheckTexSizes")
    assert HOOK4 not in _norm(_code(_body(_src7(S4R, vb), "fxCheckTexSizes")))
    # old: S4's render start sat in it
    assert HOOK4 in _norm(_code(_body(_src7(S4, vb), "fxCheckTexSizes")))
    # fxnvdraw.c fxnv_run: the restore straight after the pipeline, and nothing else
    ro = _norm(_code(_body(_src7(S4, f"{GLIDE}/fxnvdraw.c"), "fxnv_run")))
    rn = _norm(_code(_body(_src7(S4R, f"{GLIDE}/fxnvdraw.c"), "fxnv_run")))
    assert ro.count("nvd_prev(ctx);") == 1 and "nvP4" not in ro
    assert rn == ro.replace("nvd_prev(ctx);",
                            "nvd_prev(ctx); if (fxMesa->nvP4Put) fxnvSpecDrawn(ctx);")
    # the members are the context's last (0.1.106's I4 fields sit after fsaa: logs/review/mergetree.txt)
    tail = ("struct gl_texture_object *nvLobe[4]; GLvector4f nvP4Vec, nvP4Zero; GLuint nvP4Cap; "
            "GLfloat nvP4Zc[4]; GLfloat nvP4Scale[4]; GLboolean nvP4Put; };")
    assert _norm(strip_comments(_src7(S4R, f"{GLIDE}/fxdrv.h"))).count(tail) == 1
    assert _norm(strip_comments(_src7(S4, f"{GLIDE}/fxdrv.h"))).count(
        "struct gl_texture_object *nvLobe[4]; };") == 1
    assert all(p.endswith((".c", ".h")) for p in _changed(c, S4, S4R))
    # no GPL text in what the review added
    for f in S4RFILES:
        p = f"{GLIDE}/{f}"
        before = set(_src7(S4, p).splitlines())
        added = "\n".join(ln for ln in _src7(S4R, p).splitlines() if ln not in before)
        assert not re.search(r"\bGNU\b|General Public License|\bGPL\b", added), f


def test_s4r_p4s_render_start_goes_in_front_of_fxchecktexsizes_from_p4s_setup():
    """R4: fxCheckTexSizes is 0.1.105's again; a P4 setup puts fxnv_p4_start in front of it, which
    takes itself out at the first render start of any other state. The setup runs after fxtris.c
    fxCheckIsInHardware has put fxCheckTexSizes back on leaving software (fxRunPipeline calls it
    before fxSetupFXUnits), so a P4 right after a software draw finds it (the probe's p4sw)."""
    w = r"\bRender\.Start\s*=(?!=)"
    base = {("fxtris.c", "fxCheckIsInHardware"): 1, ("fxtris.c", "fxDDInitTriFuncs"): 1,
            ("ss_context.c", "_swsetup_Wakeup"): 1}
    assert _writes7(BASE, w, "src/mesa") == base
    assert _writes7(S4R, w, "src/mesa") == {**base, ("fxnvsetup.h", "fxnv_p4_setup"): 1,
                                             ("fxnvsetup.h", "fxnv_p4_start"): 1}
    # old: S4 set no render start - its hook was a call inside fxCheckTexSizes
    assert _writes7(S4, w, "src/mesa") == base
    su = _src7(S4R, f"{GLIDE}/fxnvsetup.h")
    p4 = _norm(_code(_body(su, "fxnv_p4_setup")))
    assert ("fxnv_p4_setups++; if (tnl->Driver.Render.Start == fxCheckTexSizes) "
            "tnl->Driver.Render.Start = fxnv_p4_start; lobe = fxnv_lobe(ctx, FXNVS_LOBE_FLAT);") in p4
    assert _norm(_code(_body(su, "fxnv_p4_start"))) == (
        "{ if (FX_CONTEXT(ctx)->d3state == FXD3S_NV_SPEC) fxnvSpecRenderStart(ctx); else "
        "TNL_CONTEXT(ctx)->Driver.Render.Start = fxCheckTexSizes; fxCheckTexSizes(ctx); }")
    # fxnvSpecRenderStart: static now, called from fxnv_p4_start alone
    assert _sites7(S4R, "fxnvSpecRenderStart") == {("fxnvsetup.h", "fxnv_p4_start"): 1}
    assert re.search(r"^static void\nfxnvSpecRenderStart\(GLcontext \*ctx\)$", su, re.M)
    assert "fxnvSpecRenderStart" not in strip_comments(_src7(S4R, f"{GLIDE}/fxdrv.h"))
    # old: S4's was extern, called from fxvb.c fxCheckTexSizes
    assert _sites7(S4, "fxnvSpecRenderStart") == {("fxvb.c", "fxCheckTexSizes"): 1}
    assert re.search(r"^void\nfxnvSpecRenderStart\(GLcontext \*ctx\)$", _src7(S4, f"{GLIDE}/fxnvsetup.h"),
                     re.M)
    # fxnv_p4_start is named in fxnvsetup.h alone: its declaration, its definition, the install
    assert _refs(su, r"\bfxnv_p4_start\b") == {None: {"fxnv_p4_start": 2},
                                               "fxnv_p4_setup": {"fxnv_p4_start": 1}}
    assert [p for p in _files7(S4R, "src/mesa") if not p.endswith("/fxnvsetup.h")
            and re.search(r"\bfxnv_p4_start\b", _src7(S4R, p))] == []
    # the order the install relies on (fxtris.c, not changed since S3): the hardware check, whose
    # leave-software block puts fxCheckTexSizes back, before the units' setup
    tr = _src7(S4R, f"{GLIDE}/fxtris.c")
    rp = _norm(_code(_body(tr, "fxRunPipeline")))
    assert rp.count("fxCheckIsInHardware(ctx);") == rp.count("fxSetupFXUnits(ctx);") == 1
    assert rp.index("fxCheckIsInHardware(ctx);") < rp.index("fxSetupFXUnits(ctx);")
    ci = _norm(_code(_body(tr, "fxCheckIsInHardware")))
    assert "} else { if (oldfallback) { _swrast_flush( ctx ); tnl->Driver.Render.Start = " \
           "fxCheckTexSizes;" in ci
    assert _sites7(S4R, "fxnv_p4_setup") == {("fxnvsetup.h", "fxnvSetupTexture_NoLock"): 1}


def test_s4r_tmu0s_scale_is_the_lobes_for_p4s_draw_alone():
    """R1: a P4 render start sets TMU0's scale to the lobe's for its own vertices (the coordinates
    are fxnvs_coord's, unscaled) after saving the one it found, once per draw; fxnvdraw.c fxnv_run
    puts that back once the draw is done. A render start that finds no scale is still counted (the
    probe's p4noscale, p4noscale2, p4afterv)."""
    su = _src7(S4R, f"{GLIDE}/fxnvsetup.h")
    rs = _norm(_code(_body(su, "fxnvSpecRenderStart")))
    assert ("if (!(fxMesa->s0scale > 0.0f) || !(fxMesa->t0scale > 0.0f)) fxnv_p4_noscale++; "
            "if (!fxMesa->nvP4Put) { fxMesa->nvP4Scale[0] = fxMesa->s0scale; fxMesa->nvP4Scale[1] = "
            "fxMesa->t0scale; fxMesa->nvP4Scale[2] = fxMesa->inv_s0scale; fxMesa->nvP4Scale[3] = "
            "fxMesa->inv_t0scale; fxMesa->nvP4Put = GL_TRUE; } fxMesa->s0scale = ti->sScale; "
            "fxMesa->t0scale = ti->tScale; fxMesa->inv_s0scale = 1.0F / ti->sScale; "
            "fxMesa->inv_t0scale = 1.0F / ti->tScale; for (i = 0; i < n; i++, h += in->stride) "
            "fxnvs_coord((const GLfloat *) h, k, out[i]);") in rs
    assert _norm(_code(_body(su, "fxnvSpecDrawn"))) == (
        "{ fxMesaContext fxMesa = FX_CONTEXT(ctx); fxMesa->s0scale = fxMesa->nvP4Scale[0]; "
        "fxMesa->t0scale = fxMesa->nvP4Scale[1]; fxMesa->inv_s0scale = fxMesa->nvP4Scale[2]; "
        "fxMesa->inv_t0scale = fxMesa->nvP4Scale[3]; fxMesa->nvP4Put = GL_FALSE; }")
    assert _sites7(S4R, "fxnvSpecDrawn") == {("fxnvdraw.c", "fxnv_run"): 1}
    # who writes TMU0's scale: fxtris.c fxRunPipeline (0.1.105's, from tmu_source[0]'s texture),
    # P4's render start and its restore
    w = r"\b(?:inv_)?[st]0scale\s*=(?!=)"
    base = {("fxtris.c", "fxRunPipeline"): 4}
    assert _writes7(BASE, w) == base
    assert _writes7(S4R, w) == {**base, ("fxnvsetup.h", "fxnvSpecRenderStart"): 4,
                                ("fxnvsetup.h", "fxnvSpecDrawn"): 4}
    # nvP4Put: set by the render start, cleared by the restore; the restore's one test in fxnv_run
    assert _writes7(S4R, r"\bnvP4Put\s*=(?!=)") == {("fxnvsetup.h", "fxnvSpecRenderStart"): 1,
                                                     ("fxnvsetup.h", "fxnvSpecDrawn"): 1}
    # old: S4 set the lobe's scale only where it found none - and left it there for good
    s4 = _norm(_code(_body(_src7(S4, f"{GLIDE}/fxnvsetup.h"), "fxnvSpecRenderStart")))
    assert ("if (!(fxMesa->s0scale > 0.0f) || !(fxMesa->t0scale > 0.0f)) { fxMesa->s0scale = "
            "ti->sScale; fxMesa->t0scale = ti->tScale; fxMesa->inv_s0scale = 1.0F / ti->sScale; "
            "fxMesa->inv_t0scale = 1.0F / ti->tScale; fxnv_p4_noscale++; }") in s4
    assert "as = ti->sScale * fxMesa->inv_s0scale;" in s4 and "as = " not in rs
    assert _writes7(S4, w) == {**base, ("fxnvsetup.h", "fxnvSpecRenderStart"): 4}
    assert not [f for f in S4RFILES if "nvP4" in _src7(S4, f"{GLIDE}/{f}")]


def test_s4r_p4s_arrays_are_each_contexts_own():
    """R3: P4's coordinate array, its zero corner and TMU0's saved scale are members of the
    context (fxdrv.h, zero from its calloc); no file-scope variable but S4's counters (counts
    only) is left in fxnvsetup.h."""
    for g in ("fxnv_p4_vec", "fxnv_p4_zero", "fxnv_p4_cap", "fxnv_p4_zc"):
        assert [p for p in _files7(S4R, "src/mesa") if re.search(r"\b" + g + r"\b", _src7(S4R, p))] == [], g
        # old: S4's file-scope statics
        assert re.search(r"^static \w+ [^;(]*\b" + g + r"\b",
                         strip_comments(_src7(S4, f"{GLIDE}/fxnvsetup.h")), re.M), g
    su = _src7(S4R, f"{GLIDE}/fxnvsetup.h")
    rs = _norm(_code(_body(su, "fxnvSpecRenderStart")))
    for s in ("GLvector4f *v = &fxMesa->nvP4Zero;", "else if (fxMesa->nvP4Cap < VB->Size) { if "
              "(fxMesa->nvP4Cap) _mesa_vector4f_free(&fxMesa->nvP4Vec); _mesa_vector4f_alloc("
              "&fxMesa->nvP4Vec, 0, VB->Size, 32); fxMesa->nvP4Cap = fxMesa->nvP4Vec.storage ? "
              "VB->Size : 0;", "GLfloat (*out)[4] = fxMesa->nvP4Vec.data;", "v = &fxMesa->nvP4Vec;",
              "fxnvs_coord_zero(fxMesa->nvP4Zc); v->data = (GLfloat (*)[4]) fxMesa->nvP4Zc; "
              "v->start = fxMesa->nvP4Zc;"):
        assert s in rs, s
    assert ("if (fxMesa->nvP4Cap) { _mesa_vector4f_free(&fxMesa->nvP4Vec); fxMesa->nvP4Cap = 0; }"
            in _norm(_code(_body(su, "fxnvSpecFree"))))
    # every reference to the members: fxdrv.h's declaration, fxnvsetup.h's three functions, fxnv_run
    rx = r"\bnvP4\w+"
    got = {p.rsplit("/", 1)[1]: _refs(_src7(S4R, p), rx) for p in _files7(S4R, "src/mesa")
           if re.search(rx, _src7(S4R, p))}
    assert got == {
        "fxdrv.h": {None: {"nvP4Vec": 1, "nvP4Zero": 1, "nvP4Cap": 1, "nvP4Zc": 1, "nvP4Scale": 1,
                           "nvP4Put": 1}},
        "fxnvdraw.c": {"fxnv_run": {"nvP4Put": 1}},
        "fxnvsetup.h": {"fxnvSpecRenderStart": {"nvP4Zero": 1, "nvP4Cap": 4, "nvP4Vec": 5,
                                                "nvP4Put": 2, "nvP4Scale": 4, "nvP4Zc": 3},
                        "fxnvSpecDrawn": {"nvP4Scale": 4, "nvP4Put": 1},
                        "fxnvSpecFree": {"nvP4Cap": 2, "nvP4Vec": 1}}}
    # fxnvsetup.h's file scope beside S3's: S4's includes, check, counters and declarations - no
    # static variable
    assert _fn_diff(_src7(S3FIX, f"{GLIDE}/fxnvsetup.h"), su)[3] == ([], [
        '#include "fxnvspec.h"', '#include "teximage.h"',
        "FXNV_CHK(st_s4, FXNVS_ST_NV_SPEC == FXD3S_NV_SPEC && FXD3S_NV_SPEC == FXD3S_NV_COLOR + 1);",
        "unsigned long fxnv_p4_setups, fxnv_p4_built, fxnv_p4_loads, fxnv_p4_tmu1, fxnv_p4_starts,",
        "fxnv_p4_fb[FXNVS_NFB], fxnv_p4_noscale;",
        "static void fxSetupTextureNvZero_NoLock(GLcontext * ctx);",
        "static void fxnv_p4_start(GLcontext *ctx);"])


# every name the review added that code can reach, beside S1's, S2's, S3's and S4's
NVREF4R = NVREF4 + r"|\bnvP4\w+|\bfxnv_p4_start\b"


def _nv_map4r(ref):
    out = {}
    for p in _files7(ref, "src/mesa"):
        if not p.endswith(".c") or p in (f"{MAIN}/nvcombine.c", f"{GLIDE}/fxnvdraw.c"):
            continue
        t = _src7(ref, p)
        if not re.search(NVREF4R, t):
            continue
        r = _refs(t, NVREF4R)
        if r:
            out[p.rsplit("/", 1)[1]] = r
    return out


def test_s4r_every_new_reference_is_where_it_is_pinned():
    """The .c files a game reaches hold S3's references again: S4's one reference pair, fxvb.c's
    hook, is gone (R4); the review's names live in fxnvsetup.h, fxnvdraw.c fxnv_run and fxdrv.h,
    pinned above."""
    assert _nv_map4r(S4R) == _nvrefs3()
    # old: S4's map, with fxvb.c's hook
    want = _nvrefs3()
    want["fxvb.c"]["fxCheckTexSizes"] = {"FXD3S_NV_SPEC": 1, "fxnvSpecRenderStart": 1}
    assert _nv_map4r(S4) == want


def _fn_norm(path, name):
    """a function's instructions with in-function jump targets as offsets from its start and
    every other address in the image (calls, tables) as ADDR"""
    out = subprocess.run([MOBJDUMP, "-p", str(path)], capture_output=True, text=True,
                         check=True).stdout
    base = int(re.search(r"^ImageBase\s+([0-9a-f]+)$", out, re.M).group(1), 16)
    size = int(re.search(r"^SizeOfImage\s+([0-9a-f]+)$", out, re.M).group(1), 16)
    fn = _disasm(path)[name]
    a0, a1 = fn[0][0], fn[-1][0] + 16

    def addr(m):
        x = int(m.group(1), 16)
        if a0 <= x < a1:
            return "F+%x" % (x - a0)
        return "ADDR" if base <= x < base + size else m.group(0)
    return [("%s %s" % (mn, re.sub(r"\b(?:0x)?([0-9a-f]{6,8})\b", addr,
                                   re.sub(r"\s*<[^>]*>", "", ops)))).strip() for _, mn, ops in fn]


def test_s4r_the_unset_render_start_is_0_1_105s_code():
    """R4 in the binary: _fxCheckTexSizes is the S3 review's instruction for instruction, and
    0.1.105's but for two GLcontext displacements S1's mtypes.h moved (logs/review/build.txt);
    S4's carried its hook - 7 instructions more."""
    for p, m in ((DLL7, DLL7_MD5), (DLL6, DLL6_MD5), (DLL5, DLL5_MD5), (DLL105, DLL105_MD5)):
        _need_s2dll(p, m)
    f7, f6, f5, f105 = (_fn_norm(p, "_fxCheckTexSizes") for p in (DLL7, DLL6, DLL5, DLL105))
    assert len(f7) == 72 and f7 == f5
    assert len(f105) == len(f7) and [(a, b) for a, b in zip(f105, f7) if a != b] == [
        ("mov 0x16fd4(%edi),%esi", "mov 0x16fdc(%edi),%esi"),
        ("testb $0x18,0x16c84(%edi)", "testb $0x18,0x16c8c(%edi)")]
    calls = lambda f: sum(x.startswith("call ") for x in f)
    nvspec = lambda f: f.count("cmp $0xa,%eax")             # d3state == FXD3S_NV_SPEC (10)
    assert calls(f7) == calls(f105) == 5 and nvspec(f7) == nvspec(f105) == 0
    # old: S4's - its hook's d3state test (twice: before and after the palette call) and the
    # call to fxnvSpecRenderStart besides
    assert len(f6) == 79 and calls(f6) == 6 and nvspec(f6) == 2


def _s4r_dll_checks(path, md5):
    data = _need_s2dll(path, md5)
    assert b"[voodoo-cleanroom 0.1.107-nv10]" in data and b"[voodoo-cleanroom 0.1.105]" not in data
    for s in (ADV_S4.encode(), b"nv10 totals: RETROGL_NV10=%s " + TOT_S4.encode(),
              PROG_S3.encode(), P4_S4.encode(), S1TAIL.encode(),
              b"# retrogl nv10 trace v1 - exe %s, RETROGL_NV10=%s, at most %lu MB (icdnv10s2/README.md)\n"):
        assert data.count(s) == 1, s[:60]
    out = subprocess.run([MNM, str(path)], capture_output=True, text=True, check=True).stdout
    syms = {p[2]: p[1] for p in (ln.split() for ln in out.splitlines()) if len(p) == 3}
    for s in ("_fxnvSpecDrawn", "_fxnvSpecFree", "_fxnvHwState", "_fxnvEmitUnits", "_fxnvInstall",
              "_fxnvClassify", "_fxnvDestroy", "_fxCheckTexSizes", "_fxd3PaletteForDraw"):
        assert syms.get(s) == "T", s
    assert syms.get("_fxnv_p4_start") == "t" and syms.get("_fxnvSetupTexture_NoLock") == "t"
    for s in ("_fxnv_p4_setups", "_fxnv_p4_built", "_fxnv_p4_loads", "_fxnv_p4_tmu1",
              "_fxnv_p4_starts", "_fxnv_p4_fb", "_fxnv_p4_noscale"):
        assert syms.get(s) == "B", s                            # the counters: counts only
    # fxnvSpecRenderStart is static (inlined into fxnv_p4_start); no file-scope array of P4's
    for s in ("_fxnvSpecRenderStart", "_fxnv_p4_vec", "_fxnv_p4_zero", "_fxnv_p4_cap", "_fxnv_p4_zc"):
        assert s not in syms, s
    funcs = _disasm(path)
    assert len(funcs) > 3000 and sum(len(v) for v in funcs.values()) > 200000
    bad = sorted({f for f, v in funcs.items() for i in v if _sse2(i[1], i[2])})
    assert bad == [], f"SSE2 in {bad[:20]}"


def test_s4r_the_dll_carries_the_review_and_no_sse2():
    _s4r_dll_checks(DLL7, DLL7_MD5)
    # old: S4's DLL - the render start extern, the arrays file-scope statics, no restore
    out = subprocess.run([MNM, str(DLL6)], capture_output=True, text=True, check=True).stdout
    s6 = {p[2]: p[1] for p in (ln.split() for ln in out.splitlines()) if len(p) == 3}
    assert s6.get("_fxnvSpecRenderStart") == "T" and "_fxnvSpecDrawn" not in s6
    assert "_fxnv_p4_start" not in s6
    assert all(s6.get(s) == "b" for s in ("_fxnv_p4_vec", "_fxnv_p4_zero", "_fxnv_p4_cap",
                                          "_fxnv_p4_zc"))


def test_s4r_the_dll_imports_and_exports_what_0_1_105_does():
    _s2_dll_tables(DLL7, DLL7_MD5)


E2E7 = re.compile(r"^(s4[a-z]+)\s+(\w+)\s+(\d+) samples \(\s*(\d+) lit\) through the recorded "
                  r"state, against nvref: source alpha max\s+(\S+) LSB \(lit\s+(\S+)\), destination "
                  r"max\s+(\S+)(.*)$")
P4FLAT7 = P4FLAT + ("p4noscale2", "p4sw", "p4evict", "p4afterv")


def test_s4r_the_wine_run_passed_on_this_dll():
    """nv10s4_check.py (the review's) on 26623b36 against 0.1.105's DLL: S4's arms with the
    review's cases - the unset path byte for byte, P4 after a software draw (R4), an RGB-writing P4
    dropped (R6a), the lobe evicted and downloaded again (R6b), DOOM 3's road to TMU0's scale 0
    (R2), the restore's count (R1), the model's own error (R8); S3's checker on S3's arms. The same
    harness on S4's DLL fails on the restore's count alone (the old value)."""
    if not (WINE6.exists() and WINE6_S3.exists() and WINE6_OLD.exists()):
        pytest.skip(f"{WINE6.parent}: the S4 review's Wine verdicts are absent - NOT checked")
    lines = WINE6.read_text().splitlines()
    assert lines[0] == f"nv10s4_check: ICD md5 {DLL7_MD5}, reference (0.1.105) md5 {DLL105_MD5}"
    assert lines[-1] == "RESULT: PASS" and not [ln for ln in lines if re.match(r"\s*FAIL\b", ln)]
    for arm in ("u4    r4  ", "u4d   r4d "):     # the unset path: byte for byte, the log too
        got = [ln for ln in lines if ln.startswith(f"same {arm}")]
        assert len(got) == 2 and all("byte for byte" in ln for ln in got), got
        assert "the S4 probe's 15 ARB cases" in got[0]
        assert 'beyond the candidate\'s one line "nv10: mode 0 ... GL_NV_register_combiners not ' \
               'advertised, none of its entry points installed (0.1.105)"' in got[1]
    for arm in ("f4    r4  ", "f4d   r4d ", "s4v   u4  ", "s4d   u4d ", "s4on  s4v ", "s4rat s4v ",
                "s4fold s4v ", "s4nos s4v ", "s4vr  s4v ", "s4dr  s4d "):
        assert any(ln.startswith(f"same {arm}") for ln in lines), arm
    for arm in ("s4v", "s4d"):
        assert any(ln.startswith(f"{arm}   P4 programming: 18 of 18 P4 draws") for ln in lines)
        assert any(ln.startswith(f"{arm}   P4 coordinates: 18 of 18 P4 draws") for ln in lines)
        for n in ("p4flat", "p4h3", "p4stale", "p4noscale", "p4noscale2", "o1p4_p4", "o3p4_p4"):
            assert any(re.match(rf"{arm}\s+{n}\s+= p4span's draw", ln) for ln in lines), (arm, n)
        assert f"{arm}   p4sw       = p4span's draw: every state but TMU1's and the palette tables " \
            "(the draw before's; P4 reads neither), every vertex's coordinates and colour" in lines
        assert f"{arm}   p4sw      after s4_pre_sw (GL_FEEDBACK, drawn in software - no draw " \
            "recorded): P4's program, the lobe and its coordinates (section 2; R4)" in lines
        ev = [ln for ln in lines if ln.startswith(f"{arm}   p4evict   the lobe evicted from TMU0")]
        assert len(ev) == 1 and "2 downloads of its texels into TMU0" in ev[0], ev
        cnt = [ln for ln in lines if ln.startswith(f"{arm}   the ICD's own counts: ")]
        assert len(cnt) == 1 and ("64 draws under combiners, spec 18, bump_l 21, unknown 1 (p4rgb: "
                                  "no form writes alpha and R, G, B); drawn with source alpha 0 2, "
                                  "dropped ") in cnt[0], cnt
        assert "one table made, downloaded twice (the first, and after p4ev_fill evicted it), " \
               "never outside TMU0, 18 render starts" in cnt[0]
        nos = {"s4v": "3 render start(s) found no TMU0 scale (p4noscale's after S1's rule left 0, "
                      "p4noscale2's after p4noscale's draw put that 0 back, p4afterv's after a P2 "
                      "drawn per vertex left 0)",
               "s4d": "2 render start(s) found no TMU0 scale (p4noscale's after S1's rule left 0, "
                      "p4noscale2's after p4noscale's draw put that 0 back; p4afterv's P2 was "
                      "dropped and left p4ev_fill's)"}[arm]
        assert cnt[0].endswith(nos), cnt[0][-300:]
    for c, nd, dk in (("s4vr", 209, 1), ("s4dr", 208, 2)):
        ln = [x for x in lines if x.startswith(f"same {c}")][0]
        assert f"{nd} of 218 draws reused" in ln and "8 transformed" in ln and \
            f"{dk} dropped before the transform" in ln, ln
    for arm in ("s4rat", "s4fold", "s4nos"):
        assert any(ln.startswith(f"{arm} the ICD's own counts: 64 draws under combiners, spec 18,") and
                   ln.endswith("p4: nothing (P4 by S1's rule)") for ln in lines), arm
    # end to end, R8: every flat P4 within the lobe's bilinear error + the rounding (lit: where
    # F > 0.1), and within the design's outer bound; the other modes are S1's rule (>= 250)
    e2e = {}
    for ln in lines:
        m = E2E7.match(ln)
        if m:
            e2e[(m.group(1), m.group(2))] = (int(m.group(4)), float(m.group(5)), float(m.group(6)),
                                             m.group(8))
    for arm in ("s4v", "s4d"):
        for n in P4FLAT7:
            lit, src, srclit, tail = e2e[(arm, n)]
            assert src <= 3.02 + 0.5 and srclit <= 0.68 + 0.5, (arm, n, src, srclit)
            assert tail.startswith(" - within 3.02 + 2 (each destination within 2d/255 x that + 2), "
                                   "and within the model's own error: 3.02 + 0.5, lit 0.68 + 0.5;"), tail
        assert e2e[(arm, "p4n")][1] > 2.0 and e2e[(arm, "p4neg")][0] == e2e[(arm, "p4far")][0] == 0
    for arm in ("s4rat", "s4fold", "s4nos"):
        for n in P4FLAT7:
            lit, src, srclit, tail = e2e[(arm, n)]
            assert (lit == 0 and "nothing lit" in tail) if n in ("p4neg", "p4far") else (
                src >= 250.0 and "(S1's rule, the old behaviour: >= 250, outside)" in tail), (arm, n)
    s3 = WINE6_S3.read_text().splitlines()
    assert s3[0] == f"nv10s3_check: ICD md5 {DLL7_MD5}, reference (0.1.105) md5 {DLL105_MD5}"
    assert s3[-1] == "RESULT: PASS" and not [ln for ln in s3 if re.match(r"\s*FAIL\b", ln)]
    for arm in ("u1   r1", "u1d  r1d", "u3   r3", "u3d  r3d", "f3   r3", "f3d  r3d", "s3v  u3",
                "s3d  u3d", "s3vr s3v", "s3dr s3d"):
        assert any(ln.startswith(f"same {arm}") for ln in s3), arm
    # old: S4's DLL through the same harness - the counts' last number (render starts with no
    # TMU0 scale: p4noscale2's start found the lobe's scale S4 left behind) and nothing else
    old = WINE6_OLD.read_text().splitlines()
    assert old[0] == f"nv10s4_check: ICD md5 {DLL6_MD5}, reference (0.1.105) md5 {DLL105_MD5}"
    assert old[-3:-2] == ["RESULT: FAIL"] and "RESULT: PASS" not in old
    of = [ln.strip() for ln in old if re.match(r"\s*FAIL\b", ln)]
    pv = "[2, 12, 2, 6, 20, 1, 2, 12, 2, 6, 20, 9, 3, 6, 1, 2, 21]"
    pd = "[2, 12, 2, 6, 20, 0, 2, 12, 2, 6, 20, 9, 3, 6, 1, 0, 20]"
    assert of == [ln.strip() for ln in old[-2:]] == [
        f"FAIL s4v: the ICD's counts - programs {pv} (want {pv}), p4 [18, 18, 1, 2, 0, 18, 1, 1, 0, "
        "2] (want [18, 18, 1, 2, 0, 18, 1, 1, 0, 3]), totals line lacks []",
        f"FAIL s4d: the ICD's counts - programs {pd} (want {pd}), p4 [18, 18, 1, 2, 0, 18, 1, 1, 0, "
        "1] (want [18, 18, 1, 2, 0, 18, 1, 1, 0, 2]), totals line lacks []"], of
    keep = lambda t: [ln for ln in t if not re.match(r"\s*FAIL\b|nv10s4_check: |RESULT: |"
                                                     r"s4[vd]   the ICD's own counts: ", ln)]
    assert keep(old) == keep(lines)


def test_s4r_the_harness_runs_the_reviews_cases():
    tools = CR / "tools"
    paths = [tools / f for f in ("nv10s4_probe.c", "nv10s4_check.py")]
    if not all(p.exists() for p in paths):
        pytest.skip(f"{tools}: the nv10s4 harness is absent - NOT checked")
    probe, check = (p.read_text() for p in paths)
    for n in REVIEW_CASES:
        assert re.search(r'"%s"' % n, probe), n
    # S3's main loads neither feedback entry point: the review's cases load their own
    rv = probe[probe.index("static void s4_review_cases(void)\n{"):]
    assert "LOAD(glFeedbackBuffer);" in rv and "LOAD(glRenderMode);" in rv
    assert rv.index("p_glRenderMode(P_GL_FEEDBACK);") < rv.index('case_end("s4_pre_sw", 0);') < \
        rv.index('p4_draw("p4sw", 1, tx_bump_s, tx_ncube, hspan, 4, 0);')
    # p4rgb: P4's program and blend with R, G, B and alpha written
    i = rv.index('case_end("p4rgb", 1);')
    assert "state(1, P_GL_DST_ALPHA, P_GL_SRC_ALPHA, 1, 1);" in rv[:i] and "prog_P4();" in rv[:i]
    assert "#define NEV 136" in probe and "for (i = 0; i < NEV; i++) {" in rv
    assert 'tex_rgba(&tx_flatv, 8, 8, t_flat);\n   p2_draw("p2flat_v", 1, tx_flatv, tx_ncube, ' \
           'lv_var);\n   p4_draw("p4afterv",' in rv
    for s in ('P4SAME = ["p4flat", "p4h3", "p4stale", "p4noscale", "o1p4_p4", "o3p4_p4", "p4noscale2"]',
              'P4SAME0 = ["p4sw"]', 'NOSCALE = {"s4v": 3, "s4d": 2}', "NEV = 136",
              'NDRAWS = {"o1p4_reset": 0, "s4_pre_sw": 0, "p4rgb": 0, "p4ev_fill": NEV}',
              'NDRAWS_V = {"p2flat_v": 1}', 'NDRAWS_D = {"p2flat_v": 0}', 'DROP = ["p4rgb"]',
              "BOUND = 3.02 ", "ROUND = 0.5", "LIT = 0.68 ", "LIT_F = 0.1",
              "elif wa > BOUND + ROUND or wl > LIT + ROUND:"):
        assert s in check, s
    # old: S4's harness ran none of the review's cases, and its verdict carries none of them
    assert "NOSCALE = 1" not in check
    if WINE5.exists():
        t5 = WINE5.read_text()
        assert not [n for n in REVIEW_CASES if re.search(r"\b%s\b" % n, t5)]


def test_s4r_the_live_run_passes_s4s_check():
    """DOOM 3 demo1 under Wine on 26623b36 (logs/d3_review): S4's trace checker passes it, every
    spec draw is P4's, one lobe downloaded once; P4's render starts reach the lobe's coordinates in
    the same share of P4 draws as on S4's DLL (logs/d3: the fraction, not a whole-run count, which
    differs by about 1,000 draws between identical runs)."""
    import json
    new, run, log = (D3RUN7 / "run43_check.json", D3RUN7 / "run43_run.txt",
                     D3RUN7 / "run43_retrogl.log")
    old_log = D3RUN / "run1_retrogl.log"
    if not all(p.exists() for p in (new, run, log, old_log)):
        pytest.skip(f"{D3RUN7}: the review's live run is absent - NOT checked")
    r = json.loads(new.read_text())
    txt = run.read_text()
    assert ("icd %s 3039823 " % DLL7_MD5) in txt and ("opengl32.dll in the tree %s" % DLL7_MD5) in txt
    assert "cfg wait 2300;vid_restart;wait 120;quit" in txt and "doom3: exited rc=0" in txt
    assert r["header"] == {"exe": "DOOM3.exe", "mode": "flat", "cap_mb": 1000}
    assert r["pass"] and r["failed"] == [] and r["stage"] == "S4"
    abk = r["act_by_kind"]
    assert set(abk) == {"falloff p1", "bump_l p2", "bump_l p2v", "color p35", "spec p4"}
    assert abk["spec p4"] == r["kinds"]["spec"] == r["programs_drawn"]["P4 -"] > 50000
    t = r["totals"]
    assert t["act_zero"] == t["act_drop"] == 0 and t["unknown"] == t["soft"] == 0
    assert t["spec"] == r["p4_line"]

    def p4(path):
        ln = [x for x in path.read_text().splitlines() if x.startswith("nv10 p4: ")][-1]
        m = re.match(r"nv10 p4: drawn (\d+) .*?; texture setups (\d+); lobe tables made (\d+); lobe "
                     r"downloads into TMU0 (\d+) .*?; setups that left it outside TMU0 (\d+) .*?; "
                     r"render starts (\d+), of those at the table's zero corner .*?: unit 1 not the "
                     r"normalisation cube (\d+), fewer than 3 coordinates (\d+), no table (\d+); "
                     r"render starts with no TMU0 scale (\d+)$", ln)
        return [int(x) for x in m.groups()]
    d, setups, made, loads, out, starts, fb0, fb1, fb2, nosc = p4(log)
    assert d == r["p4_line"] and made == loads == 1 and out == fb0 == fb1 == fb2 == 0
    assert 0 < starts <= d and 0 < setups <= d and 0 < nosc < starts
    # the old value, S4's DLL (logs/d3, run 1): the same shares of P4 draws
    d6, _, _, _, _, starts6, _, _, _, nosc6 = p4(old_log)
    assert abs(starts / d - starts6 / d6) < 0.001 and abs(nosc / d - nosc6 / d6) < 0.001


R2RUN = EVID4 / "logs/r2"
R2_DLL_MD5 = "1a7874278b12305b8c86663f8eb06d46"   # 6406e7a + logs/r2/instrument.py (scratch, not kept)
R2LINE = re.compile(r"^r2 state (\d+): _NEW_TEXTURE TMU0 scale writes (\d+) \(of them 0: (\d+)\), not "
                    r"written \(no driver data\) (\d+); render starts (\d+), with TMU0 scale not > 0 "
                    r"(\d+), of those carrying TMU0 coordinates (\d+)$")


def _r2_block(path):
    """{state: (writes, zero writes, kept, render starts, scale-0 starts, ... with TMU0 coordinates)}
    and [(state, kind, n)] of the r2 p4 lines, from the last context's block of a log"""
    lines = path.read_text().splitlines()
    first = max(i for i, ln in enumerate(lines) if ln.startswith("r2 state 0: "))
    st, p4 = {}, []
    for ln in lines[first:]:
        m = R2LINE.match(ln)
        if m:
            st[int(m.group(1))] = tuple(int(x) for x in m.groups()[1:])
            continue
        m = re.match(r"^r2 p4 render starts with no TMU0 scale, the last scale write by state (\d+) "
                     r"\((0|not 0|none yet)\): (\d+)$", ln)
        if m:
            p4.append((int(m.group(1)), m.group(2), int(m.group(3))))
        elif ln.startswith("r2 "):
            raise AssertionError(ln)
    return st, p4


def test_s4r_dooms_p4_starts_with_no_tmu0_scale_follow_a_p2_drawn_per_vertex():
    """R2 measured (logs/r2): the instrumented review DLL on DOOM 3 demo1. Every P4 render start
    that found no TMU0 scale came after a scale write by state 3 (FXD3S_DOT3V: a P2 drawn per
    vertex, untextured), and every scale write in that state is 0; no other state writes a 0. On
    the unset ARB path (run 42) 0.1.105's own DOT3 vertex mode writes the same zeros and never
    draws TMU0 coordinates with them. The probe's p4afterv reproduces it (Wine)."""
    paths = [R2RUN / f for f in ("instrument.py", "run41_run.txt", "run41_retrogl.log",
                                 "run42_run.txt", "run42_retrogl.log")]
    if not all(p.exists() for p in paths):
        pytest.skip(f"{R2RUN}: the R2 runs are absent - NOT checked")
    import ast
    ins, run41, _, run42, _ = (p.read_text() for p in paths)
    # the instrumentation patches the review's source - every needle once; S4's lacks P4's
    subs = [tuple(ast.literal_eval(a) for a in n.args[:2])
            for n in ast.walk(ast.parse(ins)) if isinstance(n, ast.Call)
            and getattr(n.func, "id", None) == "sub"]
    assert [f for f, _ in subs] == ["fxvb.c", "fxvb.c", "fxtris.c", "fxnvsetup.h", "fxapi.c"]
    for f, old in subs:
        assert _src7(S4R, f"{GLIDE}/{f}").count(old) == 1, (f, old[:60])
    assert _src7(S4, f"{GLIDE}/fxnvsetup.h").count(subs[3][1]) == 0      # old: S4's no-scale branch
    for txt, arm in ((run41, "icdnt"), (run42, "icdarb")):
        assert txt.startswith(f"icd {R2_DLL_MD5} ") and f"arm {arm}, cfg wait 2300;vid_restart;" \
            "wait 120;quit" in txt and f"opengl32.dll in the tree {R2_DLL_MD5}" in txt
        assert "doom3: exited rc=0" in txt
    st, p4 = _r2_block(paths[2])
    # state 3: every TMU0 scale write 0, every render start with no scale and no TMU0 coordinates
    w, z, kept, rs, rs0, rs0t = st[3]
    assert w == z > 100000 and kept == 0 and rs == rs0 > 100000 and rs0t == 0
    assert {s: v[1] for s, v in st.items() if s != 3} == {s: 0 for s in st if s != 3}
    assert {s: v[5] for s, v in st.items()} == {s: 0 for s in st}   # no TMU0 coordinates at scale 0
    assert {0, 1, 3, 9, 10}.issubset(st) and st[10][0] == 0 and st[10][2] > 0   # P4 writes none
    # P4: one line, the last write by state 3, a zero - as many as the p4 line counts
    nl = [x for x in paths[2].read_text().splitlines() if x.startswith("nv10 p4: ")][-1]
    nos = int(re.search(r"render starts with no TMU0 scale (\d+)$", nl).group(1))
    assert p4 == [(3, "0", nos)] and nos > 0
    # the unset ARB path: 0.1.105's DOT3 vertex mode, the same zeros, never drawn with TMU0
    # coordinates; no P4, no r2 p4 line
    sa, pa = _r2_block(paths[4])
    w, z, kept, rs, rs0, rs0t = sa[3]
    assert w == z > 100000 and rs == rs0 > 100000 and rs0t == 0 and pa == []
    assert {s: v[5] for s, v in sa.items()} == {s: 0 for s in sa} and 10 not in sa
    assert "nv10 p4: " not in paths[4].read_text()
    # old: S4's DLL (logs/d3 run 1) - the same share of P4 render starts found no scale
    old = (D3RUN / "run1_retrogl.log").read_text().splitlines()
    ol = [x for x in old if x.startswith("nv10 p4: ")][-1]
    d6 = int(re.match(r"nv10 p4: drawn (\d+) ", ol).group(1))
    n6 = int(re.search(r"render starts with no TMU0 scale (\d+)$", ol).group(1))
    d41 = int(re.match(r"nv10 p4: drawn (\d+) ", nl).group(1))
    assert n6 > 0 and abs(n6 / d6 - nos / d41) < 0.001


# ==== S5: P4 in the ratio mode (2026-12-24) =======================================================
#
# Three commits on retro3dfx-0108-nv10s5, after the S4 review's 6406e7a (not pushed by the stage):
#
#   2dfbe4a  fxnvratio.h (new, pure C: H0 over the index list, the spread over every referenced
#            vertex, the lobe pick with the x4 rule, the G table, the F = 0 cull with beta_max over
#            every level, the effective lobe's classes, the partner skip's state machine - the
#            native test's pin), fxnvsetup.h (the decision per GL call, the setup, the render
#            start, the G download, the class tables), fxnvdraw.c (the recorded calls, the
#            pipeline-run wrapper, the hooks, the ratio line), fxdrv.h (two members, a reason,
#            the externs), fxvb.c (fxnvEmitUnits takes ctx), fxtris.c (the culled count),
#            fxsetup.c (its definition), fxdd.c (the build tag "[voodoo-cleanroom 0.1.107-nv10s5]")
#   5f1b383  fxdd.c fxSetupDDPointers puts the ratio mode's ctx->Driver hooks back after a
#            make-current reassigns those slots (fxnvRatioHooks): 2dfbe4a lost them at the
#            context's first make-current - its Wine run (logs/wine) drew k_p5c, r_resp1 and
#            r_sub1 wrongly
#   30e2152  the review (finding 1): the effective lobe's class tables 256 x 256 over a per-class
#            half-width - fxnvratio.h fxnvr_class_deg / fxnvr_R_cls / fxnvr_k_cls (tan 52, 73.5,
#            80, 80) for fxnvr_R_eff / fxnvr_k_eff (tan 80), fxnvr_class_table by the class and by
#            one octant; fxnvsetup.h builds each table with its class and sets the effective draw's
#            k from it. The design's 64 x 64 over tan 80 read the 10- and 20-degree classes' peaks
#            13.5 and 6.2 LSB low
#
# The DLL is f4cc1a6b (built from 30e2152; evidence/perf_1223/icdnv10s5). S5's 828d3c0a (built
# from 5f1b383, not kept in the folder) is the review's old value: under the review's eval its
# Wine verdict fails at every effective draw's table and k. The rules run in
# tests/native/test_icd_nv10_ratio.c (on fxnvratio_pin.h); the wiring under Wine
# (tools/nv10s5_wine.sh) and in DOOM 3 (tools/nv10s5_d3wine.sh, tests/python/test_nv10s5_trace.py).
# These checks SKIP loudly on a clone without both commits.

S5 = "2dfbe4ad6b7c19e04d1205b114ac821314adddcc"
S5H = "5f1b383595394e51f4797a88d69e46680d6d2566"     # the hooks after a make-current
S5R = "30e2152ed39d0e1c6881d18470a3c057a2f945ab"     # the review's class tables: the head
S5REFS = S4RREFS + (S5, S5H, S5R)
BRANCH5 = "retro3dfx-0108-nv10s5"
EVID5 = CR / "vcr-kmd/evidence/perf_1223/icdnv10s5"
DLL8 = EVID5 / "opengl32_retail_v0.1.107-nv10s5_f4cc1a6b.dll"
DLL8_MD5 = "f4cc1a6b857671ebb929ab5fbad2334a"
DLL8S_MD5 = "828d3c0ac712c6faf5fb8424b665ccf5"      # built from 5f1b383: S5 before its review (not kept)
DLL8B1_MD5 = "0ea633ca90b6ea4b9374dde57acfc96f"     # built from 2dfbe4a: the hooks lost (never kept)
WINE8 = EVID5 / "logs/wine"
D3RUN8 = EVID5 / "logs/d3"
S5FILES = ("fxdd.c", "fxdrv.h", "fxnvdraw.c", "fxnvratio.h", "fxnvsetup.h", "fxsetup.c",
           "fxtris.c", "fxvb.c")
S5HFILES = ("fxdd.c", "fxdrv.h", "fxnvdraw.c")
S5RFILES = ("fxnvratio.h", "fxnvsetup.h")
RATIO_ARGS = [
    "n[FXNVR_C_RATIO2]", "n[FXNVR_C_RATIO2 + 1]", "n[FXNVR_C_RATIO2 + 2]", "n[FXNVR_C_RATIO2 + 3]",
    "n[FXNVR_C_RATIO4]", "n[FXNVR_C_EFF]", "n[FXNVR_C_EFF + 1]", "n[FXNVR_C_EFF + 2]",
    "n[FXNVR_C_EFF + 3]", "n[FXNVR_C_EFFWHY + FXNVR_EFF_INCOH]", "n[FXNVR_C_EFFWHY + FXNVR_EFF_FAR]",
    "n[FXNVR_C_EFFWHY + FXNVR_EFF_UNPAL]", "n[FXNVR_C_EFFWHY + FXNVR_EFF_ONE]", "n[FXNVR_C_FLAT]",
    "n[FXNVR_C_ZERO]", "n[FXNVR_C_NOTAB]", "n[FXNVR_C_CULLCALL]", "n[FXNVR_C_CULLRUN]",
    "n[FXNVR_C_SKIP]", "n[FXNVR_C_CULLRUN] + n[FXNVR_C_SKIP]", "nvd_cull", "fxnv_culled",
    "n[FXNVR_C_DISARM]", "n[FXNVR_C_NOKEY]", "n[FXNVR_C_CALLS]", "n[FXNVR_C_IDX]",
    "n[FXNVR_C_VTX]", "n[FXNVR_C_BADH]", "n[FXNVR_C_BIG]", "n[FXNVR_C_RUNS]", "n[FXNVR_C_REUSE]",
    "n[FXNVR_C_GSENT]", "n[FXNVR_C_GKEPT]", "n[FXNVR_C_CLASS]", "n[FXNVR_C_SCANS]",
    "n[FXNVR_C_PLACE]", "n[FXNVR_C_NOTP8]", "n[FXNVR_C_OUTRUN]"]
MODE5 = ("nv10: ratio mode - P4 by its call (H0 over the index list, the cull, the partner skip, "
         "the ratio x2 / x4, the effective lobe's classes; fxnvratio.h)")


@functools.lru_cache(maxsize=None)
def _clone8():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in S5REFS):
            return c
    return None


def _need8():
    c = _clone8()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{S5[:8]}..{S5R[:8]} (branch {BRANCH5}, on the S4 review's {S4R[:8]}) - the "
                    "ICD 0.1.107-nv10s5 S5 source checks did NOT run")
    return c


@functools.lru_cache(maxsize=None)
def _src8(ref, path):
    return fss.show(_need8(), ref, path)


def _files8(ref, path):
    rc, out = _git(_need8(), "ls-tree", "-r", "--name-only", ref, path + "/")
    assert rc == 0
    return tuple(p for p in out.split() if p.endswith((".c", ".h")))


def _sites8(ref, name, path=GLIDE):
    n = collections.Counter()
    for p in _files8(ref, path):
        for f, k in _sites(_src8(ref, p), name).items():
            n[(p.rsplit("/", 1)[1], f)] += k
    return dict(n)


def _c_call(text, head):
    """(format string, [argument expressions]) of the one call `head(` whose first argument
    starts with a literal: the literals concatenated, the arguments split at depth 0, each
    whitespace-normalised."""
    i = text.index(head)
    j, depth, strs, args, cur, fmt_done = i + len(head), 1, [], [], "", False
    while depth:
        ch = text[j]
        if ch == '"':
            k = j + 1
            while text[k] != '"':
                k += 2 if text[k] == "\\" else 1
            if not fmt_done:
                strs.append(text[j + 1:k])
            else:
                cur += text[j:k + 1]
            j = k + 1
            continue
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if depth == 1 and ch == ",":
            if fmt_done:
                args.append(_norm(cur))
            fmt_done, cur = True, ""
        elif depth >= 1 and fmt_done:
            cur += ch
        j += 1
    args.append(_norm(cur))
    return "".join(strs).replace('\\"', '"'), args


def _ratio_call():
    """fxnvDestroy's ratio line: (its format, its arguments)"""
    body = _body(_src8(S5R, f"{GLIDE}/fxnvdraw.c"), "fxnvDestroy")
    return _c_call(body[body.index('rgl_log("nv10 ratio: '):], "rgl_log(")


def test_s5_the_commits_change_their_files_and_no_other():
    c = _need8()
    assert _parent(c, S5) == S4R and _parent(c, S5H) == S5
    assert _changed(c, S4R, S5) == {f"{GLIDE}/{f}" for f in S5FILES}
    assert _changed(c, S5, S5H) == {f"{GLIDE}/{f}" for f in S5HFILES}
    # fxdd.c: the build tag, then the hooks' one call at the end of fxSetupDDPointers
    a, b, h = (_src8(r, f"{GLIDE}/fxdd.c") for r in (S4R, S5, S5H))
    assert _fn_diff(a, b) == (set(), set(), set(), (
        ['static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10]";'],
        ['static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10s5]";']))
    assert _fn_diff(b, h) == ({"fxSetupDDPointers"}, set(), set(), ([], []))
    old, new = (_norm(_code(_body(t, "fxSetupDDPointers"))) for t in (b, h))
    assert old.endswith(" fxDDUpdateDDPointers(ctx, ~0); }")
    assert new == old[:-1] + "if (fxMesa->nvr) fxnvRatioHooks(ctx); }"
    # fxsetup.c: the culled counter's definition, nothing else
    assert _fn_diff(*(_src8(r, f"{GLIDE}/fxsetup.c") for r in (S4R, S5))) == (
        set(), set(), set(), ([], ["unsigned long fxnv_culled;"]))
    # fxtris.c fxRunPipeline: the reasons 8 and 9 under one test, and 10 (the cull) counted
    t0, t1 = (_norm(_code(_body(_src8(r, f"{GLIDE}/fxtris.c"), "fxRunPipeline"))) for r in (S4R, S5))
    o = ("else if (fxMesa->d3why == FXD3_WHY_NV_UNKNOWN) fxnv_unknown++; else if (fxMesa->d3why "
         "== FXD3_WHY_NV_SOFT) fxnv_softdrop++; else fxcm_skipped++")
    n = ("else if (fxMesa->d3why >= FXD3_WHY_NV_UNKNOWN) { if (fxMesa->d3why == FXD3_WHY_NV_UNKNOWN) "
         "fxnv_unknown++; else if (fxMesa->d3why == FXD3_WHY_NV_SOFT) fxnv_softdrop++; else "
         "fxnv_culled++; } else fxcm_skipped++")
    assert t0.count(o) == 1 and t1 == t0.replace(o, n)
    # ... which counts nothing new unless the reason is 10: no reason above it exists
    hdr = _src8(S5H, f"{GLIDE}/fxdrv.h")
    why = {m.group(1): int(m.group(2)) for m in re.finditer(r"#define (FXD3_WHY_\w+)\s+(\d+)", hdr)}
    assert max(why.values()) == why["FXD3_WHY_NV_CULL"] == 10 and why["FXD3_WHY_NV_UNKNOWN"] == 8
    assert why["FXD3_WHY_NV_SOFT"] == 9
    # fxvb.c: fxnvEmitUnits takes the context (the ratio mode's setup decides the units)
    v0, v1 = (_norm(_code(_body(_src8(r, f"{GLIDE}/fxvb.c"), "fx_emit_units"))) for r in (S4R, S5))
    assert v1 == v0.replace("return fxnvEmitUnits(st, ", "return fxnvEmitUnits(ctx, st, ") != v0
    # fxdrv.h: the declarations S5 added, and fxnvEmitUnits' new signature
    assert _fn_diff(*(_src8(r, f"{GLIDE}/fxdrv.h") for r in (S4R, S5))) == (set(), set(), set(), (
        ["extern GLuint fxnvEmitUnits(GLuint st, GLuint enabled);"],
        ["void *nvrTex;", "struct fxnvr_ctx;", "struct fxnvr_ctx *nvr;", "#define FXD3_WHY_NV_CULL 10",
         "extern unsigned long fxnv_culled;", "extern unsigned long fxnvr_n[];",
         "extern int fxnvRatioRun(GLcontext *ctx, GLuint st);",
         "extern void fxnvRatioDrawn(GLcontext *ctx);", "extern void fxnvRatioFree(GLcontext *ctx);",
         "extern GLuint fxnvEmitUnits(GLcontext *ctx, GLuint st, GLuint enabled);"]))
    assert _fn_diff(*(_src8(r, f"{GLIDE}/fxdrv.h") for r in (S5, S5H))) == (set(), set(), set(), (
        [], ["extern void fxnvRatioHooks(GLcontext *ctx);"]))
    # the members are the structs' last: every other member keeps its offset
    ti = re.search(r"\btypedef struct tfxTexInfo_t\s*\{(.*?)\}\s*tfxTexInfo;", strip_comments(hdr), re.S)
    assert ti and _norm(ti.group(1)).endswith("void *nvrTex;")
    mc = re.search(r"\bstruct tfxMesaContext\s*\{(.*?)\};", strip_comments(hdr), re.S)
    assert mc and _norm(mc.group(1)).endswith("struct fxnvr_ctx *nvr;")
    # 30e2152, the review: fxnvratio.h's class-table code and two lines of fxnvsetup.h, nothing else
    assert _parent(c, S5R) == S5H
    assert _changed(c, S5H, S5R) == {f"{GLIDE}/{f}" for f in S5RFILES}
    for f in set(S5FILES) - set(S5RFILES):
        assert _src8(S5H, f"{GLIDE}/{f}") == _src8(S5R, f"{GLIDE}/{f}"), f
    r0, r1 = (_src8(r, f"{GLIDE}/fxnvratio.h") for r in (S5H, S5R))
    assert _fn_diff(r0, r1) == ({"fxnvr_class_table"}, {"fxnvr_class_deg", "fxnvr_R_cls", "fxnvr_k_cls"},
                                {"fxnvr_R_eff", "fxnvr_k_eff"},
                                (["#define FXNVR_CLASS_SIZE 64"], ["#define FXNVR_CLASS_SIZE 256"]))
    # the half-widths (old: tan 80 for every class) and k = 1 / (2 R_c) (old: 1 / (2 tan 80))
    assert _norm(_code(_body(r1, "fxnvr_class_deg"))) == \
        "{ return c == 0 ? 52.0 : c == 1 ? 73.5 : FXNVR_EFF_DEG; }"
    assert _norm(_code(_body(r1, "fxnvr_k_cls"))) == "{ return (float) (1.0 / (2.0 * fxnvr_R_cls(c))); }"
    assert _norm(_code(_body(r0, "fxnvr_R_eff"))) == "{ return tan(FXNVR_EFF_DEG * (FXNVS_PI / 180.0)); }"
    assert re.search(r"#define FXNVR_EFF_DEG\s+80\.0\b", r0) and re.search(r"#define FXNVR_EFF_DEG\s+80\.0\b", r1)
    u0, u1 = (_src8(r, f"{GLIDE}/fxnvsetup.h") for r in (S5H, S5R))
    assert _fn_diff(u0, u1) == ({"fxnvr_class_obj", "fxnvr_p4_setup"}, set(), set(), ([], []))
    for fn, old, new in (("fxnvr_class_obj", "fxnvr_class_table(curve, fxnvr_cls_bytes[c]);",
                          "fxnvr_class_table(curve, c, fxnvr_cls_bytes[c]);"),
                         ("fxnvr_p4_setup", "r->setk = fxnvr_k_eff();", "r->setk = fxnvr_k_cls(d.cls);")):
        o, n = (_norm(_code(_body(x, fn))) for x in (u0, u1))
        assert o.count(old) == 1 and n == o.replace(old, new), fn


def test_s5_the_pin_is_the_forks_fxnvratio_h_and_the_new_code_is_ours():
    pin = (NATIVE / "fxnvratio_pin.h").read_bytes()
    assert pin == _src8(S5R, f"{GLIDE}/fxnvratio.h").encode("latin-1"), (
        "tests/native/fxnvratio_pin.h differs from the fork's fxnvratio.h - copy it again")
    assert _src8(S5, f"{GLIDE}/fxnvratio.h") == _src8(S5H, f"{GLIDE}/fxnvratio.h")
    # old: S5's fxnvratio.h before the review (the 64 x 64 class tables over tan 80) is not the pin
    assert _src8(S5H, f"{GLIDE}/fxnvratio.h").encode("latin-1") != pin
    # old: no fxnvratio.h before S5; S4's pin is still the fork's fxnvspec.h
    assert _git(_need8(), "cat-file", "-e", f"{S4R}:{GLIDE}/fxnvratio.h")[0] != 0
    assert (NATIVE / "fxnvspec_pin.h").read_bytes() == _src8(S5R, f"{GLIDE}/fxnvspec.h").encode(
        "latin-1")
    # pure C: <math.h>, <string.h>, and fxnvspec.h (whose pin sits beside it) only when not yet in
    hdr = strip_comments(pin.decode("latin-1"))
    assert re.findall(r"^\s*#\s*include\s*(\S+)", hdr, re.M) == ["<math.h>", "<string.h>",
                                                                 '"fxnvspec.h"']
    assert re.search(r'#ifndef FXNVSPEC_H\s*#include "fxnvspec.h"\s*#endif', hdr)
    assert not re.search(r"\bGL(?:enum|uint|int|float|boolean|ubyte|context)\b|\bGr\w+_t\b|"
                         r"\bFx(?:U32|Bool)\b|\bctx->|\bfxMesa\b|\bgr[A-Z]\w*\s*\(", hdr)
    # every function static inline: a file that includes it and reads none gets no code
    fns = re.findall(r"^static __inline \w[\w\s\*]*?\n(\w+)\(", hdr, re.M)
    assert len(fns) == 40 and not re.search(r"^(?!static __inline)\w[\w\s\*]*\n\w+\(", hdr, re.M)
    old_fns = re.findall(r"^static __inline \w[\w\s\*]*?\n(\w+)\(",
                         strip_comments(_src8(S5H, f"{GLIDE}/fxnvratio.h")), re.M)
    assert len(old_fns) == 39 and set(fns) - set(old_fns) == {"fxnvr_class_deg", "fxnvr_R_cls",
                                                             "fxnvr_k_cls"}
    assert set(old_fns) - set(fns) == {"fxnvr_R_eff", "fxnvr_k_eff"}
    # no file-scope object (the state is the context's: fxnvsetup.h, fxnvdraw.c): every line at
    # column 0 that ends a statement closes a struct, and every static is a static inline function
    assert set(ln for ln in hdr.split("\n") if re.match(r"\S.*;\s*$", ln)) == {"};"}
    assert not re.findall(r"\bstatic\b(?!\s+__inline)", hdr)
    # included by fxnvdraw.c and fxnvsetup.h alone
    inc = collections.defaultdict(set)
    for p in _files8(S5R, GLIDE):
        for h in re.findall(r'^\s*#\s*include\s*"(fxnvratio\.h)"', strip_comments(_src8(S5R, p)),
                            re.M):
            inc[h].add(p.rsplit("/", 1)[1])
    assert dict(inc) == {"fxnvratio.h": {"fxnvdraw.c", "fxnvsetup.h"}}
    t = _src8(S5R, f"{GLIDE}/fxnvratio.h")
    assert "Our own code (MIT, like the rest of the ICD)" in _norm(t[:600])
    assert not re.search(r"\bGNU\b|General Public License|\bGPL\b", t)
    # the lines S5 and its review added to the other files carry no GPL text either
    for f in S5FILES:
        p = f"{GLIDE}/{f}"
        before = (set(_src8(S4R, p).splitlines())
                  if _git(_need8(), "cat-file", "-e", f"{S4R}:{p}")[0] == 0 else set())
        added = "\n".join(ln for ln in _src8(S5R, p).splitlines() if ln not in before)
        assert added and not re.search(r"\bGNU\b|General Public License|\bGPL\b", added), f


def test_s5_the_ratio_state_exists_only_in_the_ratio_mode():
    """The ratio mode's state (fxMesa->nvr) is made in one place, fxnvRatioInit, whose one caller
    is fxnvInstall under `advertised && fxnv10_mode_cur == FXNV_RATIO`; every S5 path tests it
    first, so with RETROGL_NV10 unset or flat none of S5's code runs but those tests."""
    dr = strip_comments(_src8(S5R, f"{GLIDE}/fxnvdraw.c"))
    allcode = {p.rsplit("/", 1)[1]: strip_comments(_src8(S5R, p)) for p in _files8(S5R, "src/mesa")}
    sets = {f: re.findall(r"->nvr\s*=(?!=)\s*([^;]+);", t) for f, t in allcode.items()}
    assert {f: v for f, v in sets.items() if v} == {"fxnvdraw.c": ["r"], "fxnvsetup.h": ["NULL"]}
    assert "fxMesa->nvr = r;" in _norm(_code(_body(_src8(S5R, f"{GLIDE}/fxnvdraw.c"),
                                                   "fxnvRatioInit")))
    assert "fxMesa->nvr = NULL;" in _norm(_code(_body(_src8(S5R, f"{GLIDE}/fxnvsetup.h"),
                                                      "fxnvRatioFree")))
    assert _sites8(S5R, "fxnvRatioInit") == {("fxnvdraw.c", "fxnvInstall"): 1}
    inst = _norm(_code(_body(_src8(S5R, f"{GLIDE}/fxnvdraw.c"), "fxnvInstall")))
    a, b = _if_region(inst, "advertised && fxnv10_mode_cur == FXNV_RATIO")
    assert inst[a:b] == "fxnvRatioInit(ctx);"
    # the entry points, each behind the state (or in a hook only fxnvRatioInit installs)
    assert _sites8(S5R, "fxnvRatioHooks") == {("fxnvdraw.c", "fxnvRatioInit"): 1,
                                              ("fxdd.c", "fxSetupDDPointers"): 1}
    assert _sites8(S5R, "fxnvRatioRun") == {("fxnvdraw.c", "fxnvHwState"): 1}
    hw = _norm(_code(_body(_src8(S5R, f"{GLIDE}/fxnvdraw.c"), "fxnvHwState")))
    assert "if (fxMesa->nvr && fxnvRatioRun(ctx, (GLuint) st)) { *why = FXD3_WHY_NV_CULL; return " \
           "FXD3S_SKIP; }" in hw
    assert _sites8(S5R, "fxnvRatioDrawn") == {("fxnvdraw.c", "fxnvr_run"): 1}
    assert _sites8(S5R, "fxnvRatioRenderStart") == {("fxnvsetup.h", "fxnv_p4_start"): 1}
    st = _norm(_code(_body(_src8(S5R, f"{GLIDE}/fxnvsetup.h"), "fxnv_p4_start")))
    assert "if (FX_CONTEXT(ctx)->nvr) fxnvRatioRenderStart(ctx); else fxnvSpecRenderStart(ctx);" in st
    assert _sites8(S5R, "fxnvr_p4_setup") == {("fxnvsetup.h", "fxnvSetupTexture_NoLock"): 1}
    su = _norm(_code(_body(_src8(S5R, f"{GLIDE}/fxnvsetup.h"), "fxnvSetupTexture_NoLock")))
    assert "if (fxMesa->nvr) fxnvr_p4_setup(ctx); else fxnv_p4_setup(ctx);" in su
    assert _sites8(S5R, "fxnvRatioFree") == {("fxnvdraw.c", "fxnvDestroy"): 1}
    fr = _norm(_code(_body(_src8(S5R, f"{GLIDE}/fxnvsetup.h"), "fxnvRatioFree")))
    assert fr.startswith("{ fxMesaContext fxMesa = FX_CONTEXT(ctx); struct fxnvr_ctx *r = "
                         "fxMesa->nvr;") and "if (!r) return;" in fr
    # the pipeline wrapper and the GL hooks are installed by fxnvRatioInit alone
    for name in ("fxnvr_run", "nvr_DrawElements", "nvr_DrawRangeElements", "nvr_Clear",
                 "nvr_TexImage2D", "nvr_TexSubImage2D", "nvr_CompressedTexImage2D",
                 "nvr_CompressedTexSubImage2D", "nvr_DeleteTexture"):
        uses = [f for f, t in allcode.items() if re.search(r"\b%s\b" % name, t)]
        assert uses == ["fxnvdraw.c"], (name, uses)
        own = [m.start() for m in re.finditer(r"\b%s\b" % name, dr)]
        defs = [f for f, a, b in _functions(_code(dr)) if f and any(a < x < b for x in own)]
        assert set(defs) <= {name, "fxnvRatioInit", "fxnvRatioHooks"}, (name, defs)
    # S4's rule in every mode but flat and ratio: the ratio mode is P4's state too (old: flat only)
    rule = _norm(_code(_body(_src8(S5R, f"{GLIDE}/fxnvratio.h"), "fxnvr_p4_rule")))
    assert rule == "{ return (m == FXNVR_MODE_FLAT || m == FXNVR_MODE_RATIO) ? FXNVS_P4_FLAT : " \
                   "FXNVS_P4_ZERO; }"
    hw4 = _norm(_code(_body(_src8(S4R, f"{GLIDE}/fxnvdraw.c"), "fxnvHwState")))
    assert "fxnvs_state(&in, fxnv10_mode_cur == FXNV_FLAT ? FXNVS_P4_FLAT : FXNVS_P4_ZERO, &w);" in hw4
    assert "st = fxnvs_state(&in, fxnvr_p4_rule(fxnv10_mode_cur), &w);" in hw
    # the S5 check ties fxnvratio.h's modes to fxnv10.h's
    assert re.search(r"FXNV_CHK\(s5, FXNVR_MODE_FLAT == FXNV_FLAT && FXNVR_MODE_RATIO == FXNV_RATIO",
                     _src8(S5R, f"{GLIDE}/fxnvsetup.h"))


NVREF5 = NVREF4R + r"|\bfxnvr_\w+|\bFXNVR_\w+|\bfxnvRatio\w+|\bnvr\b|\bnvrTex\b|\bnvr_\w+"


def _nv_map5(ref):
    out = {}
    for p in _files8(ref, "src/mesa"):
        if not p.endswith(".c") or p in (f"{MAIN}/nvcombine.c", f"{GLIDE}/fxnvdraw.c"):
            continue
        t = _src8(ref, p)
        if not re.search(NVREF5, t):
            continue
        r = _refs(t, NVREF5)
        if r:
            out[p.rsplit("/", 1)[1]] = r
    return out


def test_s5_every_new_reference_is_where_it_is_pinned():
    """The .c files a game reaches hold S3's references and three more: fxdd.c fxSetupDDPointers'
    test of the ratio state (one per make-current, outside every draw), fxtris.c's culled count
    (reached only by a draw with reason 10, which only the ratio state sets) and fxsetup.c's
    definition of that counter. The rest lives in fxnvdraw.c, fxnvsetup.h and fxnvratio.h."""
    want = _nvrefs3()
    want["fxdd.c"]["fxSetupDDPointers"] = {"nvr": 1, "fxnvRatioHooks": 1}
    want["fxtris.c"]["fxRunPipeline"] = dict(want["fxtris.c"]["fxRunPipeline"],
                                             FXD3_WHY_NV_UNKNOWN=2, fxnv_culled=1)
    want["fxsetup.c"][None] = dict(want["fxsetup.c"][None], fxnv_culled=1)
    assert _nv_map5(S5R) == _nv_map5(S5H) == want      # the review changed no .c file
    # 2dfbe4a: no hook call in fxSetupDDPointers yet; S4R: S3's map (the S4 review's)
    del want["fxdd.c"]["fxSetupDDPointers"]
    assert _nv_map5(S5) == want
    assert _nv_map5(S4R) == _nvrefs3()


def test_s5_the_ratio_line_prints_what_the_checkers_read():
    """fxnvDestroy's ratio line, its 38 counters in order, parsed by the S5 trace checker and the
    Wine checker with one expression; printed only in the ratio mode, after the p4 line."""
    src = strip_comments(_src8(S5R, f"{GLIDE}/fxnvdraw.c"))
    body = _body(_src8(S5R, f"{GLIDE}/fxnvdraw.c"), "fxnvDestroy")
    assert body.count('rgl_log("nv10 ratio: ') == 1 and src.count('"nv10 ratio: ') == 1
    fmt, args = _ratio_call()
    assert args == RATIO_ARGS, args
    assert fmt.count("%lu") == len(RATIO_ARGS) == 38 and "%" not in fmt.replace("%lu", "")
    nb = _norm(body)                                    # comments blanked, strings kept
    a, b = _if_region(nb, "fxnv10_mode_cur == FXNV_RATIO")
    assert 'rgl_log("nv10 ratio: ' in nb[a:b] and nb.index('rgl_log("nv10 p4: ') < a
    # the checkers: one expression, one key list, every counter in its place
    tools = CR / "tools"
    paths = [tools / f for f in ("nv10s5_trace_check.py", "nv10s5_check.py")]
    if not all(p.exists() for p in paths):
        pytest.skip(f"{tools}: the S5 checkers are absent - the ratio line's readers NOT checked")
    import ast

    def assigned(path, name):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == [name]:
                return node.value
        raise AssertionError((path.name, name))
    pats = [ast.literal_eval(assigned(p, "RATIO").args[0]) for p in paths]
    keys = [ast.literal_eval(assigned(p, "KEYS").func.value).split() for p in paths]
    assert pats[0] == pats[1] and keys[0] == keys[1] and len(keys[0]) == 38
    sample = fmt.replace("%lu", "{}").format(*(1000 + i for i in range(38)))
    m = re.match(pats[0], sample)
    assert m and [int(x) for x in m.groups()] == [1000 + i for i in range(38)]
    got = dict(zip(keys[0], RATIO_ARGS))
    assert (got["cullcall"], got["cullrun"], got["skip"], got["runs"], got["nvdcull"],
            got["fxcull"], got["tex"], got["place"], got["notp8"], got["outrun"]) == (
        "n[FXNVR_C_CULLCALL]", "n[FXNVR_C_CULLRUN]", "n[FXNVR_C_SKIP]",
        "n[FXNVR_C_CULLRUN] + n[FXNVR_C_SKIP]", "nvd_cull", "fxnv_culled", "n[FXNVR_C_RUNS]",
        "n[FXNVR_C_PLACE]", "n[FXNVR_C_NOTP8]", "n[FXNVR_C_OUTRUN]")
    # old: S4's fxnvDestroy prints no ratio line, and S4's checker has no expression for one
    assert '"nv10 ratio: ' not in _src8(S4R, f"{GLIDE}/fxnvdraw.c")
    assert "nv10 ratio: " not in (tools / "nv10_trace_check.py").read_text()


def _s5_dll_checks(path, md5):
    data = _need_s2dll(path, md5)
    assert data.count(b"[voodoo-cleanroom 0.1.107-nv10s5]") == 1
    assert b"[voodoo-cleanroom 0.1.107-nv10]" not in data and b"[voodoo-cleanroom 0.1.105]" not in data
    fmt = _ratio_call()[0]
    # S4's lines unchanged (the totals line still names S4), S5's two once each
    for s in (ADV_S4.encode(), b"nv10 totals: RETROGL_NV10=%s " + TOT_S4.encode(),
              PROG_S3.encode(), P4_S4.encode(), S1TAIL.encode(), fmt.encode(), MODE5.encode(),
              b"# retrogl nv10 trace v1 - exe %s, RETROGL_NV10=%s, at most %lu MB (icdnv10s2/README.md)\n"):
        assert data.count(s) == 1, s[:60]
    out = subprocess.run([MNM, str(path)], capture_output=True, text=True, check=True).stdout
    syms = {p[2]: p[1] for p in (ln.split() for ln in out.splitlines()) if len(p) == 3}
    for s in ("_fxnvRatioRun", "_fxnvRatioDrawn", "_fxnvRatioFree", "_fxnvRatioHooks",
              "_fxnvEmitUnits", "_fxnvHwState", "_fxnvInstall", "_fxnvDestroy", "_fxnvSpecFree"):
        assert syms.get(s) == "T", s
    for s in ("_fxnvr_run", "_nvr_begin", "_nvr_Clear", "_nvr_TexImage2D", "_nvr_DeleteTexture",
              "_fxnvr_g_ensure", "_fxnvr_decide_now"):
        assert syms.get(s) == "t", s                            # static: reached through a hook
    for s in ("_fxnv_culled", "_fxnvr_n"):
        assert syms.get(s) == "B", s                            # the counters: counts only
    funcs = _disasm(path)
    assert len(funcs) > 3000 and sum(len(v) for v in funcs.values()) > 200000
    bad = sorted({f for f, v in funcs.items() for i in v if _sse2(i[1], i[2])})
    assert bad == [], f"SSE2 in {bad[:20]}"
    return data, syms


def test_s5_the_dll_carries_s5_and_no_sse2():
    _s5_dll_checks(DLL8, DLL8_MD5)
    # old: the S4 review's DLL - no ratio line, no ratio state, the S4 tag
    d7 = _need_s2dll(DLL7, DLL7_MD5)
    assert b"nv10 ratio: " not in d7 and MODE5.encode() not in d7
    assert b"[voodoo-cleanroom 0.1.107-nv10]" in d7
    out = subprocess.run([MNM, str(DLL7)], capture_output=True, text=True, check=True).stdout
    assert not re.search(r"\b_(?:fxnvRatio\w+|fxnvr_\w+|nvr_\w+|fxnv_culled)\b", out)


def test_s5_the_dll_imports_and_exports_what_0_1_105_does():
    _s2_dll_tables(DLL8, DLL8_MD5)


def test_s5_the_wine_run_passed_on_this_dll():
    """tools/nv10s5_wine.sh on f4cc1a6b (logs/wine run 14): S3's and S4's arms (S4's checker at
    stage s5: s4rat is the ratio mode's now) and S5's - unset and flat byte for byte as S4's DLL,
    the 25 P4 cases decided by the rule, the cull never where nvref lights a used normal, a case
    inside the cull's margin drawn, an effective lobe of class 2, the partner skip, the end-to-end
    integer model, every effective draw on its class's 256 x 256 table at its class's k. Two old
    values: S5's pre-review 828d3c0a (5f1b383) under the review's eval fails at every effective
    draw's table (64 x 64) and k (run 15); 0ea633ca (2dfbe4a, the hooks lost at the first
    make-current) fails on the skip's clear and the texture re-specification (run 13)."""
    s5, s4, s3, b1, s8, h5 = (WINE8 / f for f in (
        "s5_results.txt", "s4_results.txt", "s3_results.txt", "s5_results_old_dll_0ea633ca.txt",
        "s5_results_old_dll_828d3c0a.txt", "s5_828d3c0a/s5_results.txt"))
    if not all(p.exists() for p in (s5, s4, s3, b1, s8, h5)):
        pytest.skip(f"{WINE8}: S5's Wine verdicts are absent - NOT checked")
    lines = s5.read_text().splitlines()
    assert lines[0] == f"nv10s5_check: ICD md5 {DLL8_MD5}, S4's md5 {DLL7_MD5}"
    assert lines[-1] == "RESULT: PASS" and not [ln for ln in lines if re.match(r"\s*FAIL\b", ln)]
    for arm, what in (("u5  ou5", "unset"), ("f5  of5", "RETROGL_NV10=flat")):
        got = [ln for ln in lines if ln.startswith(f"same {arm}: {what} - ")]
        assert len(got) == 1 and "dump (" in got[0] and "and C:\\retrogl.log are S4's DLL's" in got[0]
    rule = [ln for ln in lines if ln.startswith("rule: 25 P4 cases - ")]
    assert len(rule) == 1 and "r_x4 ratio/3/4 (H0 60.0)" in rule[0] and \
        "r_far eff/1 (H0 78.0)" in rule[0] and "r_cull cull (H0 78.0)" in rule[0] and \
        "r_farB eff/1 (H0 78.0)" in rule[0] and "r_band eff/0 (H0 78.0)" in rule[0]
    # an H inside the cull's 2-degree margin: drawn although nvref's F is 0 at every pair (old: a
    # cull with no margin drops it); the effective lobe's class the map's (old: class 0 for all)
    band = [ln for ln in lines if ln.startswith("band r_band  : its farthest referenced H ")]
    m = re.search(r"H (\S+) deg from H0, past the cull's t (\S+) \(31\.4 \+ the 2-degree margin\), "
                  r"inside (\S+) \(31\.4 alone\): drawn \(eff/0\), not culled - and nvref's F = 0 at "
                  r"all (\d+) used", band[0]) if len(band) == 1 else None
    assert m and float(m.group(2)) < float(m.group(1)) < float(m.group(3)) and int(m.group(4)) > 0
    cls = ("class r_farB: the effective lobe's class 2 (mB's texels' median tilt), r_far's class 0 "
           "(mA255's) - two different tables (sums %s)")
    assert cls % "276732, 1403716" in lines          # 256 x 256 tables (old: 64 x 64, below)
    hist = h5.read_text().splitlines()
    assert hist[0] == f"nv10s5_check: ICD md5 {DLL8S_MD5}, S4's md5 {DLL7_MD5}"
    assert cls % "16940, 4468" in hist and hist[-1] == "RESULT: PASS"     # S5's own run, its own eval
    culls = [ln for ln in lines if ln.startswith("cull ")]
    assert len(culls) == 5 and all(re.search(r": nvref's F = 0 at all \d+ used normal x referenced "
                                             r"H pairs$", ln) for ln in culls)
    for c in ("r_mip", "r_far"):     # the old rule: a cull where nvref lights 252 pairs
        assert any(ln.startswith(f"old  {c}   : the old rule's cull would drop a draw nvref "
                                 "lights at 252 of 2268") for ln in lines), c
    for arm in ("r5", "r5d", "r5r"):
        e = [ln for ln in lines if ln.startswith(f"{arm:3s}: S5's 30 cases - culled r_flat78 r_cull "
                                                  "r_cull2 r_resp0 r_sub0 and skipped k_p5 k_p5b")]
        assert len(e) == 1 and "the recorded pipeline = the rule's integer model" in e[0], arm
        rl = [ln for ln in lines if ln.startswith(f"{arm} ratio line: ")]
        assert len(rl) == 1 and "culled calls 5, runs 5, P5 skipped 2 = the cull counts 7 and 7" \
            in rl[0] and "wrong TMUs 0, not P_8 0" in rl[0] and "effective 8/2/1/0 " in rl[0] \
            and "class tables 3;" in rl[0], rl
    for ln in (x for x in lines if re.match(r"r5 r_\w+\s+against nvref's exact P4", x)):
        m = re.search(r"mean\s+(\S+), max\s+(\S+) LSB - the old value, the flat mode's true lobe "
                      r"there: mean\s+(\S+), max\s+(\S+)$", ln)
        assert m and float(m.group(1)) < float(m.group(3)), ln     # nearer nvref than S4's lobe
    assert any(ln.startswith("o5  old value: S4's DLL in the ratio mode draws all 30 S5 cases") for
               ln in lines)
    for p, head in ((s4, "nv10s4_check"), (s3, "nv10s3_check")):
        t = p.read_text().splitlines()
        assert t[0] == f"{head}: ICD md5 {DLL8_MD5}, reference (0.1.105) md5 {DLL105_MD5}"
        assert t[-1] == "RESULT: PASS" and not [ln for ln in t if re.match(r"\s*FAIL\b", ln)]
    t4 = s4.read_text()
    assert "stage s5 (NV10_STAGE): s4rat (RETROGL_NV10=ratio) runs and is checked for its end and " \
           "build tag only" in t4
    for arm in ("u4    r4  ", "u4d   r4d ", "f4    r4  ", "f4d   r4d ", "s4v   u4  ", "s4d   u4d "):
        assert re.search(r"^same %s" % re.escape(arm), t4, re.M), arm
    # old: S5's DLL before the review (828d3c0a) under the review's eval - each of the 11 effective
    # draws in each ratio arm reads a 64 x 64 table where the rule's is 256 x 256 (and, but for class
    # 2's, at tan 80's k); everything else passes
    o8 = s8.read_text().splitlines()
    assert o8[0] == f"nv10s5_check: ICD md5 {DLL8S_MD5}, S4's md5 {DLL7_MD5}"
    assert "RESULT: FAIL" in o8 and "RESULT: PASS" not in o8
    f8 = [ln.strip() for ln in o8 if re.match(r"\s*FAIL\b", ln)]
    eff = {"r_far", "r_mip", "r_inc", "r_unpal", "r_unpal78", "r_nan", "r_zero", "r_farB", "r_band",
           "r_resp1", "r_sub1"}
    assert len(f8) == 33 and {tuple(x.split()[1:3]) for x in f8} == {
        (a, c) for a in ("r5", "r5d", "r5r") for c in eff}
    assert all(": TMU0 reads a 64x64 format 2 table (FNV " in x and ", not the rule's 256x256 (FNV " in x
               for x in f8)
    assert all(("TMU0 s/w t/w q/w" in x) == (x.split()[2] != "r_farB") for x in f8)
    for arm in ("u5  ou5", "f5  of5"):
        assert any(ln.startswith(f"same {arm}: ") for ln in o8), arm
    # old: 2dfbe4a's DLL - the clear that ends the skip and the re-specified textures not seen
    old = b1.read_text().splitlines()
    assert old[0] == f"nv10s5_check: ICD md5 {DLL8B1_MD5}, S4's md5 {DLL7_MD5}"
    assert "RESULT: FAIL" in old and "RESULT: PASS" not in old
    of = [ln.strip() for ln in old if re.match(r"\s*FAIL\b", ln)]
    for arm in ("r5", "r5d", "r5r"):
        assert f"FAIL {arm} k_p5c: 0 draw(s), not 1 (the partner skip)" in of, (arm, of)
        assert f"FAIL {arm} r_resp1: 0 draw(s), not 1" in of and \
            f"FAIL {arm} r_sub1: 0 draw(s), not 1" in of
        assert f"FAIL {arm} ratio line: far 3 < 5 (S5's cases alone)" in of


def test_s5_the_live_run_passes_s5s_trace_check_and_fails_s4s():
    """DOOM 3 1.3.1 demo1 under Wine on f4cc1a6b with RETROGL_NV10=ratio (logs/d3 run 7): S5's
    trace checker passes the whole 1000 MB trace; S4's fails it (act=cull, act=p4 in the ratio
    mode, and the totals line's sum without the culled runs). Whole-run counts differ by about
    1,000 draws between identical runs, so the counts are pinned as relations and bounds. Run 1,
    S5's own run on its pre-review 828d3c0a, decided the same draws within that variance: the
    review changed the class tables' texels and k, not a decision."""
    import json
    paths = [D3RUN8 / f for f in ("run7_check.json", "run7_s4checker.json", "run7_run.txt",
                                  "run7_retrogl.log", "run1_check.json", "run1_run.txt")]
    if not all(p.exists() for p in paths):
        pytest.skip(f"{D3RUN8}: S5's live run is absent - NOT checked")
    r, old, r1 = (json.loads(p.read_text()) for p in (paths[0], paths[1], paths[4]))
    txt, log = paths[2].read_text(), paths[3].read_text()
    assert ("opengl32.dll in the tree %s" % DLL8_MD5) in txt and "doom3: exited rc=0" in txt
    assert "cfg wait 2300;vid_restart;wait 120;quit" in txt
    assert r["header"] == {"exe": "DOOM3.exe", "mode": "ratio", "cap_mb": 1000}
    assert r["pass"] and r["failed"] == [] and r["stage"] == "S4"
    c = r["s5"]["counts"]
    assert c["spec_culls"] == c["color_culls"] == c["color_culls_judged"] > 1000
    assert c.get("color_culls_unjudged", 0) == 0
    q = r["s5"]["ratio_line"]
    assert q["runs"] == q["cullrun"] + q["skip"] == q["nvdcull"] == q["fxcull"] > 40000
    assert q["cullcall"] == q["cullrun"] and q["place"] == q["notp8"] == q["outrun"] == 0
    assert q["e0"] + q["e1"] + q["e2"] + q["e3"] == q["incoh"] + q["far"] + q["unpal"] + q["one"]
    assert min(q["l0"], q["l1"], q["l2"], q["l3"], q["x4"]) > 0 and q["calls"] > 700000
    t = r["totals"]
    assert t["unknown"] == t["soft"] == t["unclassified"] == 0 and t["draws"] > 4000000
    assert t["spec"] - q["cullrun"] == r["p4_line"]
    assert t["color"] - q["skip"] == r["programs_line"]["p35"]
    assert "nv10 ratio: P4 render starts" in log and MODE5 in log
    # old: S4's checker on the same trace
    assert old["failed"] == ["kinds", "totals"] and not old["pass"]
    assert old["checks"]["kinds"]["failures"] == r["act"]["p4"] + r["act"]["cull"]
    assert r["s5"]["s4_sum_without_cull"] == old["checks"]["totals"]["examples"][0][len("seq -: "):]
    # old: run 1 on 828d3c0a (5f1b383) - the same decisions within the run-to-run variance, the
    # same four class tables made (their texels are what changed, which the Wine arms judge)
    assert ("opengl32.dll in the tree %s" % DLL8S_MD5) in paths[5].read_text() and r1["pass"]
    q1 = r1["s5"]["ratio_line"]
    assert q["cls"] == q1["cls"] == 4 and q["one"] == q1["one"] == 0
    for k in ("l0", "l1", "l2", "l3", "x4", "e0", "e1", "e2", "e3", "incoh", "far", "flat", "cullcall"):
        assert abs(q[k] - q1[k]) <= max(50, q1[k] // 1000), (k, q[k], q1[k])


S5EVID = (DLL8.name, "README.md", ".gitignore", "logs/build.txt", "logs/mergetree.txt",
          "logs/wine/commands.txt", "logs/wine/s3_results.txt", "logs/wine/s4_results.txt",
          "logs/wine/s5_results.txt", "logs/wine/s5_results_old_dll_0ea633ca.txt",
          "logs/wine/s5_results_old_dll_828d3c0a.txt", "logs/wine/run14.log",
          "logs/wine/run13_old_dll_0ea633ca.log", "logs/wine/run15_old_dll_828d3c0a.log",
          "logs/wine/r5_retrogl.log", "logs/wine/s5_828d3c0a/run12.log",
          "logs/wine/s5_828d3c0a/s5_results.txt", "logs/tests/native_ratio.txt",
          "logs/tests/python.txt", "logs/d3/commands.txt", "logs/d3/run7_check.txt",
          "logs/d3/run7_check.json", "logs/d3/run7_s4checker.txt", "logs/d3/run7_s4checker.json",
          "logs/d3/run7_run.txt", "logs/d3/run7_retrogl.log", "logs/d3/run1_check.json",
          "logs/d3/run1_run.txt", "logs/d3/reduce_run1.txt", "logs/d3/traces.txt",
          "logs/keyscan.txt", "logs/mutation/native_mutants_s5.txt",
          "logs/mutation/native_mutants_s5_5f1b383.txt", "logs/mutation/dll_mutants_s5.txt",
          "logs/mutation/dll_mutants_s5_review.txt", "logs/mutation/dll_mutants_s5_first_run.txt",
          "logs/mutation/trace_mutants_s5.txt", "logs/mutation/py_mutants_s5.txt",
          "logs/mutation/py_mutants_s5_5f1b383.txt", "partial/BASE", "partial/fxnvratio.h",
          "partial/s5_partial_tracked.diff")


def test_s5_the_evidence_folder_holds_what_its_md5sums_say():
    sums = EVID5 / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1223/icdnv10s5/MD5SUMS absent - NOT checked")
    names = {}
    for line in sums.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            md5, name = line.split(None, 1)
            names[name.strip().lstrip("*")] = md5
    for n in S5EVID:
        assert n in names, n
    assert names[DLL8.name] == DLL8_MD5
    assert sorted(n for n in names if n.endswith(".dll")) == [DLL8.name]   # never another DLL
    assert "MD5SUMS" not in names
    assert (EVID5 / ".gitignore").read_text().split() == ["*.dll"]
    # old: the dead implementer's header is kept as history, and it is not the shipped one
    assert names["partial/fxnvratio.h"] != hashlib.md5(
        (NATIVE / "fxnvratio_pin.h").read_bytes()).hexdigest()
    checked = 0
    for n, md5 in names.items():
        p = EVID5 / n
        if p.exists():
            assert hashlib.md5(p.read_bytes()).hexdigest() == md5, n
            checked += 1
    if not checked:
        pytest.skip("perf_1223/icdnv10s5: no file MD5SUMS names is in this checkout - NOT checked")
