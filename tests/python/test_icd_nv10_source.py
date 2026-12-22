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
