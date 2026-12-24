"""voodoo-cleanroom ICD 0.1.108-defer (clean-room lane): lever D's flush coverage and the off-by-default rule.

Fork voidsstr/retro3dfx-gl, branch retro3dfx-0108-defer (never pushed), on 15a6742 (retro3dfx-0108-int,
ICD 0.1.108-int, DLL 2a627af5):
  - e80328b: RETROGL_DEFER=<bytes> (fxdefer.h, fxtris.c), lever B's step-0 counters under FX_PROFILE, and
    the two environment-only test knobs RETROGL_TEST_WDEPTH=1 and RETROGL_TEST_WHITE=1;
  - 33b83ec: `make FXDF_CHECK=1`, the debug build (fxdfchk.c), never shipped;
  - 413c1b2: the vertex-stage timer counts the runs it timed (kcyc_vtx);
  - 736d51c (the review repair): glFlush makes what is held - _mesa_Flush calls only Driver.Flush, which
    was NULL, so the last calls stayed held until the ICD's next Glide call.
The release build is DLL 171734cf ("[voodoo-cleanroom 0.1.108-defer]"; 6ed90f9e, built at 413c1b2, is
superseded). Design:
voodoo-cleanroom/vcr-kmd/evidence/perf_1223/rtlevers/interleave/README.md, "Call deferral"; contract:
perf_1223/rtlevers/README.md section 3.2, tests 2 to 4. Evidence: perf_1224/icd0108/README.md, "Lever D".
Host, Wine and Docker only: NOT RUN ON SILICON.

A held draw is correct only if every Glide call the ICD makes after it first makes what is held: otherwise
the board sees the calls in another order. This file checks that, and each check also against the old
value (15a6742, where nothing is gated):
  - the gate: fxdefer.h defines a macro for every Glide function the ICD imports (64 gr* names; the DLL's
    glide3x import table also holds three gu* fog-table helpers, which compute a table and send nothing);
  - after the preprocessor, with the build's own flags: every call the 17 compiled driver files make to a
    Glide import is the gate's expansion, file for file the calls 15a6742 made, including the calls the
    tnl_dd and dri span templates expand. The only bare calls are a reviewed list, each with its reason:
    the delay line's own calls, written (grDrawVertexArray)(...), and fxg.c, the Glide wrapper, which
    never sees the gate (FX_TRAP_GLIDE_internal);
  - in the source, with no compiler: every direct gr* call line names a gated function (a Glide call
    added later fails here, compiled or not); fxsetup.c's #undef block points six names at wrappers that
    call the gated names; every extension call goes through a table pointer fxdf_hook_ext wraps; every
    call through a pointer grGetProcAddress returned comes after an explicit gate;
  - off by default: the three switches are read from the environment alone, default 0, and only "1"
    turns a knob on; nothing in the driver, the repo's launchers and generators or the 3dfx Control
    Panel's capability list sets them; each knob reaches only its own calls;
  - the counters (FX_PROFILE) do not change the Glide stream (the host harness and the Wine recorder, as
    the evidence folder records them);
  - glFlush: Driver.Flush is fxDDFlush, which makes what is held and calls no Glide function (old: NULL);
  - the release DLL: the 0.1.108-int imports and capability markers, no SSE2, no function with another
    fldcw/ldmxcsr count;
  - the planted faults: every check here reports the fault it guards against on a copy that has it.

Every check skips LOUDLY when the fork, a commit, a compiler, the DLL or the evidence it reads is absent.
`python3 tests/python/test_icd_defer_source.py <dir>` writes the scan, the reviewed list and the planted
faults' verdicts to <dir>/icd_defer_source.txt (the evidence folder's logs/defer/tests/).
"""
import bisect
import collections
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
import test_icd_nv10_source as nv  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
EVID = CR / "vcr-kmd" / "evidence" / "perf_1224" / "icd0108"
GLIDE = "src/mesa/drivers/glide"

INT = "15a6742d316f4e704d1d498f260a1e7c0ed22c19"    # retro3dfx-0108-int: ICD 0.1.108-int (2a627af5), the base
D1 = "e80328b340b77898fed4424ebfbeb48a627d641c"     # lever D, B's step-0 counters, the two test knobs
CHK = "33b83ecc0cf0b1f989e5aab3364e13d10989412d"    # make FXDF_CHECK=1 (fxdfchk.c)
KT = "413c1b29eac9ee605f6567d3a9146f972a2ca95a"     # the kcyc_vtx fix (the release 6ed90f9e, superseded)
PIN = "736d51c3e57cdb8fc6b701e7f28aee34a8a62da7"    # retro3dfx-0108-defer: glFlush's hook, the release
REFS = (INT, D1, CHK, KT, PIN)

DLL = EVID / "opengl32_retail_v0.1.108-defer_171734cf.dll"
DLL_MD5 = "171734cf0ecc54e0d6f1af1066cc3512"
DLL_OLD = EVID / "opengl32_retail_v0.1.108-defer_6ed90f9e.dll"     # 413c1b2's release, superseded by 171734cf
DLL_OLD_MD5 = "6ed90f9eb0ec3c10bf6cd2e34f2d779c"
FUNCS_N, INSNS_N = 6134, 421879                     # 171734cf (6ed90f9e: 6133, 421883 - fxDDFlush added, padding moved)
DLL_INT = EVID / "opengl32_retail_v0.1.108-int_2a627af5.dll"
DLL_DEBUG = EVID / "opengl32_retail_v0.1.108-defercheck_9f63b38a.dll"    # make FXDF_CHECK=1: never shipped
DLL_DEBUG_MD5 = "9f63b38ac6aa5d37715516045b19f80c"
DLL_INT_MD5 = "2a627af581df26de0f240320f9d9705a"
IMPORTS_MD5 = "8a3216ffc4bb6f20d06d9b86bdce3648"    # objdump -p "<dll> <name>" rows, en_US.UTF-8 sort, md5
MGCC = shutil.which("i686-w64-mingw32-gcc")
MOBJDUMP = shutil.which("i686-w64-mingw32-objdump")

# the gate: fxdefer.h's macro per Glide import, and the kind of site each flush counts under
GATE_KINDS = {
    "DRAW": "grAADrawTriangle grDrawLine grDrawPoint grDrawTriangle grDrawVertexArray grDrawVertexArrayContiguous",
    "CLEAR": "grBufferClear",
    "SWAP": "grBufferSwap",
    "FLUSH": "grFlush",
    "LFB": "grLfbLock grLfbReadRegion grLfbUnlock grLfbWriteColorFormat",
    "TEXDL": "grTexDownloadMipMapLevel grTexDownloadMipMapLevelPartial grTexDownloadTable "
             "grTexDownloadTablePartial grTexNCCTable",
    "CTX": "grErrorSetCallback grGlideGetState grGlideInit grGlideSetState grGlideShutdown grReset "
           "grSelectContext grSstSelect grSstWinClose grSstWinOpen",
    "QUERY": "grGet grGetProcAddress grGetString grQueryResolutions grTexMaxAddress grTexMinAddress "
             "grTexTextureMemRequired",
    "STATE": "grAlphaBlendFunction grAlphaCombine grAlphaTestFunction grAlphaTestReferenceValue grClipWindow "
             "grColorCombine grColorMask grConstantColorValue grCoordinateSpace grCullMode grDepthBiasLevel "
             "grDepthBufferFunction grDepthBufferMode grDepthMask grDisable grDitherMode grEnable "
             "grFogColorValue grFogMode grFogTable grLoadGammaTable grRenderBuffer grTexClampMode "
             "grTexCombine grTexFilterMode grTexLodBiasValue grTexMipMapMode grTexSource grVertexLayout",
}
GATE = {n: k for k, v in GATE_KINDS.items() for n in v.split()}
GU = {"guFogGenerateExp", "guFogGenerateExp2", "guFogGenerateLinear"}   # compute a table, send nothing
# the macros that do more than gate: a note to the line, or TEST_WHITE's rewrite of an argument
GATE_EXTRA = {"grReset": "fxdf_reset_note(w)", "grVertexLayout": "fxdf_layout_note((p), (m))",
              "grColorCombine": "fxdf_wl(l), fxdf_wo(o)", "grAlphaCombine": "fxdf_wl(l), fxdf_wo(o)",
              "grConstantColorValue": "fxdf_wc(c)"}

# the extension pointers of struct tdfx_glide that fxdf_hook_ext wraps (fxtris.c), and their kinds
HOOK_KINDS = {
    "STATE": "grSetNumPendingBuffers grChromaRangeModeExt grChromaRangeExt grTexChromaModeExt grTexChromaRangeExt "
             "grTextureBufferExt grTextureAuxBufferExt grAuxBufferExt grStencilFuncExt grStencilMaskExt "
             "grStencilOpExt grColorMaskExt grAlphaBlendFunctionExt grTBufferWriteMaskExt grColorCombineExt "
             "grAlphaCombineExt grTexColorCombineExt grTexAlphaCombineExt grConstantColorValueExt",
    "QUERY": "grGetRegistryOrEnvironmentStringExt grGetGammaTableExt",
    "TEXDL": "grTexDownloadTableExt grTexDownloadTablePartialExt grTexNCCTableExt",
    "CTX": "grSstWinOpenExt",
    "LFB": "grLfbConstantStencilExt",
    "CLEAR": "grBufferClearExt",
}
HOOK = {n: k for k, v in HOOK_KINDS.items() for n in v.split()}
# TEST_WHITE's thunks: which arguments each rewrites (fxdf_wx/fxdf_wtx: iterated -> constant; fxdf_wc: white)
WHITE_THUNKS = {"grColorCombineExt": "fxdf_wx", "grAlphaCombineExt": "fxdf_wx",
                "grTexColorCombineExt": "fxdf_wtx", "grTexAlphaCombineExt": "fxdf_wtx",
                "grConstantColorValueExt": "fxdf_wc"}
TEXUS = {"txImgQuantize", "txMipQuantize", "txPalToNcc"}   # struct tdfx_glide's CPU-only members: not hooked

# the bare Glide calls the compiled driver makes, each with its reason (file, function, name): count
REVIEWED_BARE = {
    ("fxtris.c", "fxdf_make", "grDrawTriangle"): (1, "the delay line making a held call: (name)(...) keeps "
                                                     "the gate away, which would make the line again"),
    ("fxtris.c", "fxdf_make", "grDrawVertexArray"): (1, "as above"),
    ("fxtris.c", "fxdf_push", "grDrawTriangle"): (1, "a call larger than the whole line, made right after "
                                                     "fxdf_flush_site(FXDF_K_FULL) made everything held"),
    ("fxtris.c", "fxdf_push", "grDrawVertexArray"): (1, "as above"),
    ("fxtris.c", "fxdf_hold_array", "grDrawVertexArray"): (1, "a split list's head, made right after "
                                                              "fxdf_make_all(): nothing is held then"),
    ("fxg.c", "fake_grTexDownloadTableExt", "grTexDownloadTable"): (1, "fxg.c never sees the gate "
        "(FX_TRAP_GLIDE_internal); this fake is reached only through Glide.grTexDownloadTableExt, which "
        "fxdf_hook_ext points at a gated thunk"),
    ("fxg.c", "fake_grTexDownloadTablePartialExt", "grTexDownloadTablePartial"): (1, "as above, through "
        "Glide.grTexDownloadTablePartialExt"),
    ("fxg.c", "fake_grTexNCCTableExt", "grTexNCCTable"): (1, "as above, through Glide.grTexNCCTableExt"),
    ("fxg.c", "tdfx_hook_glide", "grGetProcAddress"): (30, "GET_EXT_ADDR fills the extension table: an "
        "address is read, nothing reaches the FIFO and no held call changes it"),
}
REVIEWED_PAREN = {k: v for k, v in REVIEWED_BARE.items() if k[0] == "fxtris.c"}
# a Glide name in a macro body the gate does not reach, (file, macro, name): reason
REVIEWED_DEFINES = {("fxg.c", "GET_EXT_ADDR", "grGetProcAddress"): "the macro tdfx_hook_glide fills the extension "
                    "table with: its 30 expansions are tdfx_hook_glide's reviewed bare calls"}
# a variable that holds a pointer grGetProcAddress returned, called past fxdefer.h's macros: where it is
# called, and the gate each call comes after
REVIEWED_POINTERS = {
    ("fxtexman.c", "fn"): ("fxTMReloadSubRect", ("row",), "FXDF_K_TEXDL",
                           "RETRO3DFX_PARTIALROW: fxPartialRowExt returns it; fxTMReloadSubRect calls it as row"),
    ("fxwindow.c", "p_grSurfaceCreateContext"): (None, ("p_grSurfaceCreateContext",), "FXDF_K_CTX",
                                                 "the windowed surface extension"),
    ("fxwindow.c", "p_grSurfaceReleaseContext"): (None, ("p_grSurfaceReleaseContext",), "FXDF_K_CTX", "as above"),
    ("fxwindow.c", "p_grSurfaceSetRendering"): (None, ("p_grSurfaceSetRendering",), "FXDF_K_CTX", "as above"),
    ("fxwindow.c", "p_grSurfaceSetAux"): (None, ("p_grSurfaceSetAux",), "FXDF_K_CTX", "as above"),
}
# the switches: name -> the parse fxdf_read_switches must do
SWITCHES = ("RETROGL_DEFER", "RETROGL_TEST_WDEPTH", "RETROGL_TEST_WHITE")
PERF_DEFAULTS = {"FX_GLIDE_SWAPINTERVAL": "0", "SST_SWAP_EN_WAIT_ON_VIDSYNC": "0", "FX_GLIDE_SWAPPENDINGCOUNT": "2"}
# the build's preprocessor flags (logs/repair/build/mesa_build_171734cf.log.gz: fxdd.c's compile line, -c and -o
# left out, the fork's glide3/include taken from the exported tree)
PP_FLAGS = ["-Wall", "-O2", "-ffast-math", "-march=pentium3", "-mtune=pentium4", "-mfpmath=sse", "-DNDEBUG",
            "-DBUILD_GL32", "-D_OPENGL32_", "-I../../include", "-I../../src/mesa", "-I../../src/mesa/main",
            "-I../../src/mesa/glapi", "-I../../src/mesa/math", "-I../../src/mesa/tnl", "-I../../src/mesa/shader",
            "-I../../src/mesa/swrast", "-I../../src/mesa/swrast_setup", "-I../../glide3/include", "-DFX",
            "-DUSE_X86_ASM", "-DUSE_MMX_ASM", "-DUSE_SSE_ASM", "-DUSE_3DNOW_ASM"]
EXPORT_PATHS = ("src/mesa", "include", "glide3/include")


# ------------------------------------------------------------------------------------------- the fork

_CLONE = []


def _clone():
    if _CLONE:
        return _CLONE[0]
    if shutil.which("git") is None:
        pytest.skip("no git - the ICD 0.1.108-defer source checks did NOT run")
    roots = []
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if b.is_dir():
            for d in sorted(b.iterdir()):
                roots += [d, d / "build" / "retro3dfx-gl"]
    for c in roots:
        if (c / ".git").exists() and all(fss.has_ref(c, r) for r in REFS):
            _CLONE.append(c)
            return c
    pytest.skip("no retro3dfx-gl clone holds " + ", ".join(r[:7] for r in REFS)
                + " - the ICD 0.1.108-defer source checks did NOT run")


def _git(*args):
    r = subprocess.run(["git", "-C", str(_clone())] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout


_SRCS = {}


def _srcs(ref):
    """{name: text} of every .c and .h in drivers/glide at ref"""
    if ref not in _SRCS:
        rc, out = _git("ls-tree", "--name-only", f"{ref}:{GLIDE}")
        assert rc == 0, f"ls-tree {ref[:7]}"
        _SRCS[ref] = {n: fss.show(_clone(), ref, f"{GLIDE}/{n}") for n in out.split()
                      if n.endswith((".c", ".h"))}
    return dict(_SRCS[ref])


def compiled_from(sources, makefile):
    """the driver files the shipping build compiles: src/mesa/sources' GLIDE_DRIVER_SOURCES and Makefile.mgw's
    FX=1 list (FXDF_CHECK=1's fxdfchk.c is the debug build's, left out)"""
    m = re.search(r"^GLIDE_DRIVER_SOURCES\s*=((?:[^\n]*\\\n)*[^\n]*)", sources, re.M)
    files = re.findall(r"drivers/glide/(\w+\.c)", m.group(1)) if m else []
    m = re.search(r"^ifeq \(\$\(FX\),1\)\nDRIVER_SOURCES = \\\n\t\$\(GLIDE_DRIVER_SOURCES\) \\\n((?:\t[^\n]*\\\n)*\t[^\n]*)",
                  makefile, re.M)
    files += re.findall(r"drivers/glide/(\w+\.c)", m.group(1)) if m else []
    return files


_COMPILED = {}


def _compiled(ref):
    if ref not in _COMPILED:
        _COMPILED[ref] = compiled_from(fss.show(_clone(), ref, "src/mesa/sources"),
                                       fss.show(_clone(), ref, "src/mesa/Makefile.mgw"))
    return list(_COMPILED[ref])


# ------------------------------------------------------------------------------- the source scanner

def _code(text):
    """comments AND string/char literals blanked: offsets and newlines kept"""
    out, i, n = list(text), 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            a, b = i, (n if j < 0 else j + 2)
            nxt = b
        elif text.startswith("//", i):
            j = text.find("\n", i)
            a, b = i, (n if j < 0 else j)
            nxt = b
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            a, b = i + 1, min(j, n)
            nxt = j + 1
        else:
            i += 1
            continue
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "
        i = nxt
    return "".join(out)


# the conditions this scan knows: FX_TRAP_GLIDE is 0 (fxg.h), and #if 0 is 0. True = the branch is dead
KNOWN_IF = {"if 0": True, "if FX_TRAP_GLIDE": True, "if !FX_TRAP_GLIDE": False}


def _live(code, lit=None):
    """(the code with every preprocessor line - continuations too - and every region a known-false
    condition leaves out blanked, [(line, directive text)] of the live directives; the directive text
    comes from `lit` - the same text with only the comments blanked - when given, so an #include keeps
    its file name)"""
    lines = code.split("\n")
    llines = lit.split("\n") if lit is not None else lines
    out, dirs, stack, i = list(lines), [], [], 0
    while i < len(lines):
        ln = lines[i]
        if ln.lstrip().startswith("#"):
            j, full, lfull = i, ln, llines[i]
            while full.endswith("\\") and j + 1 < len(lines):
                j += 1
                full = full[:-1] + " " + lines[j]
                lfull = lfull.rstrip()[:-1] + " " + llines[j]
            d = re.match(r"\s*#\s*(\w+)\s*(.*?)\s*$", full)
            kw, arg = (d.group(1), d.group(2)) if d else ("", "")
            if kw in ("if", "ifdef", "ifndef"):
                stack.append(KNOWN_IF.get(f"{kw} {re.sub(r' +', ' ', arg)}"))
            elif kw == "elif" and stack:
                stack[-1] = None if stack[-1] in (None, True) else True
            elif kw == "else" and stack:
                stack[-1] = None if stack[-1] is None else not stack[-1]
            elif kw == "endif" and stack:
                stack.pop()
            if not any(s is True for s in stack) and kw not in ("if", "ifdef", "ifndef", "elif", "else"):
                dirs.append((i + 1, re.sub(r"\s+", " ", lfull.strip())))
            for k in range(i, j + 1):
                out[k] = " " * len(lines[k])
            i = j + 1
            continue
        if any(s is True for s in stack):
            out[i] = " " * len(ln)
        i += 1
    return "\n".join(out), dirs


def _nl(text):
    return [m.start() for m in re.finditer("\n", text)]


def _line(nls, off):
    return bisect.bisect_left(nls, off) + 1


def _functions(live):
    """[(name, open brace offset, close brace offset)] of the top-level function bodies"""
    out, depth, hdr0, i, n = [], 0, 0, 0, len(live)
    name = open_i = None
    while i < n:
        c = live[i]
        if c == "{":
            if depth == 0:
                name, open_i = _fname(live[hdr0:i]), i
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                if name:
                    out.append((name, open_i, i))
                hdr0, name = i + 1, None
        elif c == ";" and depth == 0:
            hdr0 = i + 1
        i += 1
    return out


def _fname(hdr):
    """the function a header names - the identifier before its last parenthesised list - or None"""
    h = hdr.rstrip()
    if not h.endswith(")"):
        return None
    d, k = 0, len(h) - 1
    while k >= 0:
        if h[k] == ")":
            d += 1
        elif h[k] == "(":
            d -= 1
            if d == 0:
                break
        k -= 1
    m = re.search(r"(\w+)\s*$", h[:k])
    return m.group(1) if m and not re.match(r"(if|while|for|switch|return|sizeof)$", m.group(1)) else None


def _func_at(funcs, off):
    for name, a, b in funcs:
        if a <= off <= b:
            return name
    return None


def _sites(live):
    """[(offset, name, class)] of every gr* name in live code: call, paren (a name in parentheses,
    then an argument list: no macro call), member-call / member (after . or ->), or ref"""
    res = []
    for m in re.finditer(r"\bgr[A-Z]\w*\b", live):
        pre, post = live[max(0, m.start() - 120):m.start()], live[m.end():m.end() + 120]
        if re.search(r"(?:\.|->)\s*$", pre):
            cls = "member-call" if re.match(r"\s*\(", post) else "member"
        elif re.match(r"\s*\(", post):
            cls = "call"
        elif re.search(r"\(\s*$", pre) and re.match(r"\s*\)\s*\(", post):
            cls = "paren"
        else:
            cls = "ref"
        res.append((m.start(), m.group(0), cls))
    return res


class _Scan:
    """one source file, scanned: its live code, directives, functions and gr* sites"""

    def __init__(self, text):
        self.text = text
        self.lit = fss.strip_comments(text)            # comments blanked, literals kept
        self.live, self.dirs = _live(_code(text), self.lit)
        self.nls = _nl(self.live)
        self.funcs = _functions(self.live)
        self.sites = [(o, _line(self.nls, o), n, c, _func_at(self.funcs, o)) for o, n, c in _sites(self.live)]

    def body(self, fn):
        for name, a, b in self.funcs:
            if name == fn:
                return a, b
        return None


_SCANS = {}


def _scan(text):
    key = hashlib.md5(text.encode("latin-1", "replace")).hexdigest()
    if key not in _SCANS:
        _SCANS[key] = _Scan(text)
    return _SCANS[key]


# ------------------------------------------------------------------------------------- the checks
# Each takes the drivers/glide sources {name: text} (and what else it needs) and returns its problems:
# [] = it holds. The tests run them on the pin (want []), on 15a6742 (the old value) and on the planted
# faults (want the fault named).

def gate_macros(srcs):
    """{name: (kind, macro parameters, body)} of fxdefer.h's gate macros"""
    t = srcs.get("fxdefer.h")
    if t is None:
        return {}
    live, dirs = _live(_code(t), fss.strip_comments(t))
    out = {}
    for _, d in dirs:
        m = re.match(r"# ?define (gr\w+)\(([^)]*)\) (.*)$", d)
        if m:
            k = re.match(r"\(FXDF_GATE\(FXDF_K_(\w+)\), ", m.group(3))
            out[m.group(1)] = (k.group(1) if k else None, m.group(2), m.group(3))
    return out


def check_gate(srcs, dll_glide=None):
    """fxdefer.h gates every Glide function the ICD imports, each first, each calling itself"""
    p = []
    g = gate_macros(srcs)
    if not g:
        return ["fxdefer.h defines no gate macro"]
    if set(g) != set(GATE):
        p.append(f"the gate's names differ from the 64 imports: missing {sorted(set(GATE) - set(g))}, "
                 f"extra {sorted(set(g) - set(GATE))}")
    for n, (kind, par, body) in sorted(g.items()):
        if n not in GATE:
            continue
        if kind != GATE[n]:
            p.append(f"{n}: the gate counts it as {kind}, not {GATE[n]}")
        inner = re.search(r"\b" + n + r"\((.*)\)\)$", body)
        if not inner:
            p.append(f"{n}: the macro does not end in a call of {n} itself")
            continue
        extra = GATE_EXTRA.get(n)
        if extra is None and not (par == "..." and inner.group(1) == "__VA_ARGS__"
                                  and body == f"(FXDF_GATE(FXDF_K_{kind}), {n}(__VA_ARGS__))"):
            p.append(f"{n}: not the plain gate: {body}")
        if extra is not None and extra not in body:
            p.append(f"{n}: the macro lost {extra}: {body}")
    if dll_glide is not None and dll_glide != set(GATE) | GU:
        p.append(f"the DLL's glide3x imports differ from the gate + the three gu*: only in the DLL "
                 f"{sorted(dll_glide - set(GATE) - GU)}, only here {sorted((set(GATE) | GU) - dll_glide)}")
    return p


def _includes(srcs, name, seen=None):
    """the drivers/glide files `name` reaches through #include "..." (itself included)"""
    seen = set() if seen is None else seen
    if name in seen or name not in srcs:
        return seen
    seen.add(name)
    for _, d in _scan(srcs[name]).dirs:
        m = re.match(r'# ?include "([^"]+)"', d)
        if m:
            _includes(srcs, Path(m.group(1)).name, seen)
    return seen


def check_fxg_h(srcs):
    """fxg.h: FX_TRAP_GLIDE is 0, and fxdefer.h is its last include, for every file but fxg.c"""
    t = srcs.get("fxg.h", "")
    s = _scan(t)
    p = []
    if not any(re.match(r"# ?define FX_TRAP_GLIDE 0$", d) for _, d in s.dirs):
        p.append("fxg.h does not define FX_TRAP_GLIDE 0")
    lines = [ln.strip() for ln in fss.strip_comments(t).splitlines() if ln.strip()]
    tail = [ln for ln in lines if ln.startswith("#")][-4:]
    if tail != ['#ifndef FX_TRAP_GLIDE_internal', '#include "fxdefer.h"', '#endif', '#endif']:
        p.append(f"fxg.h does not end in '#ifndef FX_TRAP_GLIDE_internal / #include \"fxdefer.h\"': {tail}")
    defs = [n for n, txt in srcs.items() if re.search(r"^\s*#\s*define\s+FX_TRAP_GLIDE_internal\b",
                                                      fss.strip_comments(txt), re.M)]
    if defs != ["fxg.c"]:
        p.append(f"FX_TRAP_GLIDE_internal (no gate) is defined in {defs}, not fxg.c alone")
    return p


def check_source_calls(srcs, compiled):
    """every direct gr* call in the live code of the driver's files names a gated Glide function, in a
    file that reaches fxg.h; no #undef or #define of a gr* name but the reviewed ones; the only other gr*
    names are struct tdfx_glide's members, FXDF_TV/TR/HOOK's arguments and fxg.c's GET_EXT_* arguments"""
    p = []
    for name in sorted(srcs):
        if name == "glide3x_dxe.c":          # DJGPP's DXE glue: never in this build
            continue
        s = _scan(srcs[name])
        calls = [x for x in s.sites if x[3] == "call"]
        for off, ln, n, cls, fn in s.sites:
            if name == "fxg.c":
                if cls == "call" and (name, fn, n) not in REVIEWED_BARE:
                    p.append(f"{name}:{ln}: {n}() in {fn} - fxg.c sees no gate, and this call is not reviewed")
                continue
            if cls == "call" and n not in GATE:
                p.append(f"{name}:{ln}: {n}() in {fn} - not a function fxdefer.h gates")
            if cls == "paren" and (name, fn, n) not in REVIEWED_PAREN:
                p.append(f"{name}:{ln}: ({n})(...) in {fn} - a call past the gate that is not reviewed")
            if cls == "ref":
                ctx = s.live[max(0, off - 40):off]
                if not (re.search(r"\bFXDF_(?:TV|HOOK)\(\s*$", ctx) or re.search(r"\bFXDF_TR\([^,()]*,\s*$", ctx)
                        or _in_struct(s, off, "tdfx_glide")):
                    p.append(f"{name}:{ln}: {n} as a value in {fn} - a Glide address that is not reviewed")
        for ln, d in s.dirs:            # the bodies of the file's macros: a call there is a call too
            m = re.match(r"# ?define (\w+)(\([^)]*\))? ?(.*)$", d)
            if not m or name == "fxdefer.h":
                continue
            body = _code(m.group(3))
            for off, n, cls in _sites(body):
                key = (name, m.group(1), n)
                if key in REVIEWED_DEFINES:
                    continue
                if cls == "call" and (name == "fxg.c" or n not in GATE):
                    p.append(f"{name}:{ln}: {n}() in the macro {m.group(1)} - "
                             + ("fxg.c sees no gate" if name == "fxg.c" else "not a function fxdefer.h gates"))
                elif cls == "paren":
                    p.append(f"{name}:{ln}: ({n})(...) in the macro {m.group(1)} - a call past the gate")
                elif cls == "member-call" and n not in HOOK:
                    p.append(f"{name}:{ln}: Glide.{n}() in the macro {m.group(1)} - a pointer the hook does not wrap")
                elif cls in ("ref", "member") and not (name == "fxsetup.c" and m.group(1) in SHADOWED):
                    p.append(f"{name}:{ln}: {n} as a value in the macro {m.group(1)} - not reviewed")
        if calls and "fxg.h" not in _includes(srcs, name) and name not in ("fxg.h", "fxdefer.h"):
            p.append(f"{name}: calls Glide and never includes fxg.h (so never fxdefer.h)")
        for ln, d in s.dirs:
            m = re.match(r"# ?(undef|define) (gr[A-Z]\w*)\b(.*)$", d)
            if not m:
                continue
            kind, n, rest = m.groups()
            if name == "fxdefer.h" and kind == "define":
                continue
            if name == "fxsetup.c" and n in SHADOWED and (kind == "undef" or rest.strip() == f"fx_sh_{n}"):
                continue
            p.append(f"{name}:{ln}: #{kind} {n} - takes a name away from the gate and is not reviewed")
    for name in compiled:
        if name not in srcs:
            p.append(f"{name}: in the build's list and not in drivers/glide")
    return p


SHADOWED = ("grTexClampMode", "grTexFilterMode", "grTexMipMapMode", "grTexSource", "grAlphaCombine",
            "grColorCombine")


def _in_struct(s, off, tag):
    m = None
    for m in re.finditer(r"\bstruct\s+" + tag + r"\s*\{", s.live[:off]):
        pass
    if not m:
        return False
    d = 0
    for k in range(m.end() - 1, off):
        if s.live[k] == "{":
            d += 1
        elif s.live[k] == "}":
            d -= 1
            if d == 0:
                return False
    return True


def check_shadow(srcs):
    """fxsetup.c's shadow block: the six names #undef'd, then pointed at fx_sh_<name>, each defined above
    the block and calling the gated name"""
    t = srcs.get("fxsetup.c", "")
    s = _scan(t)
    p = []
    und = [(ln, d) for ln, d in s.dirs if re.match(r"# ?undef gr", d)]
    dfn = [(ln, d) for ln, d in s.dirs if re.match(r"# ?define gr\w+ fx_sh_", d)]
    if [d.split()[-1] for _, d in und] != list(SHADOWED):
        p.append(f"fxsetup.c #undefs {[d.split()[-1] for _, d in und]}, not the six shadowed names")
    if [d.split()[1:] for _, d in dfn] != [[n, f"fx_sh_{n}"] for n in SHADOWED]:
        p.append(f"fxsetup.c points {[d.split()[1:] for _, d in dfn]} at the shadows, not the six")
    if und and dfn and not max(ln for ln, _ in und) < min(ln for ln, _ in dfn):
        p.append("fxsetup.c defines a shadow name before it #undefs the gate's")
    first = min([ln for ln, _ in und + dfn], default=0)
    for n in SHADOWED:
        b = s.body(f"fx_sh_{n}")
        if b is None:
            p.append(f"fx_sh_{n} is not defined")
            continue
        if _line(s.nls, b[1]) > first:
            p.append(f"fx_sh_{n} is defined after the block")
        inner = [x for x in s.sites if x[4] == f"fx_sh_{n}" and x[2] == n and x[3] == "call"]
        if not inner:
            p.append(f"fx_sh_{n} does not call {n} (the gated name)")
    return p


def check_paren_calls(srcs):
    """the delay line's five bare calls, each where nothing can be held: inside fxdf_make's
    fxdf_flushing = 1 ... 0, after fxdf_push's flush of a full line, after fxdf_hold_array's make_all"""
    s = _scan(srcs.get("fxtris.c", ""))
    p = []
    got = collections.Counter((x[4], x[2]) for x in s.sites if x[3] == "paren")
    want = collections.Counter({(fn, n): c for (_, fn, n), (c, _) in REVIEWED_PAREN.items()})
    if got != want:
        p.append(f"fxtris.c's paren calls {dict(got)} are not the reviewed {dict(want)}")
    for fn, test in (("fxdf_make", "flushing"), ("fxdf_push", "full"), ("fxdf_hold_array", "make_all")):
        b = s.body(fn)
        if b is None:
            p.append(f"fxtris.c has no {fn}")
            continue
        body = s.live[b[0]:b[1]]
        offs = [x[0] - b[0] for x in s.sites if x[4] == fn and x[3] == "paren"]
        for o in offs:
            before, after = body[:o], body[o:]
            if test == "flushing":
                ok = ("fxdf_flushing = 1;" in before and "fxdf_flushing = 0;" in after
                      and before.rfind("fxdf_flushing = 1;") > before.rfind("fxdf_flushing = 0;"))
            elif test == "full":
                ok = "fxdf_flush_site(FXDF_K_FULL);" in before and re.search(r"^[^;]*;\s*(?:else[^;]*;\s*)?return;",
                                                                             after, re.S) is not None
            else:
                ok = re.search(r"fxdf_make_all\(\);\s*\(\s*$", before) is not None
            if not ok:
                p.append(f"fxtris.c {fn}: a bare call at body offset {o} is not where nothing is held ({test})")
    return p


def check_members(srcs):
    """every call through the Glide table names a pointer fxdf_hook_ext wraps; the hook list, the thunks
    and struct tdfx_glide's gr* members are one list; the hook runs right after tdfx_hook_glide fills the
    board's table, every context copies that table, and nothing else writes a gr* pointer"""
    p = []
    fxg_h, tris = srcs.get("fxg.h", ""), srcs.get("fxtris.c", "")
    sh, st = _scan(fxg_h), _scan(tris)
    m = re.search(r"\bstruct\s+tdfx_glide\s*\{(.*?)\};", sh.live, re.S)
    members = set(re.findall(r"\(\s*FX_CALL\s*\*\s*(\w+)\s*\)", m.group(1))) if m else set()
    if members - TEXUS != set(HOOK):
        p.append(f"struct tdfx_glide's gr* members differ from the hook list: only in the struct "
                 f"{sorted(members - TEXUS - set(HOOK))}, only in the list {sorted(set(HOOK) - members)}")
    b = st.body("fxdf_hook_ext")
    hooked = re.findall(r"\bFXDF_HOOK\((\w+)\);", st.lit[b[0]:b[1]]) if b else []
    if sorted(hooked) != sorted(HOOK) or len(hooked) != len(set(hooked)):
        p.append(f"fxdf_hook_ext hooks {sorted(hooked)}, not the {len(HOOK)} pointers")
    thunks = {}
    for mm in re.finditer(r"^FXDF_T([VR])\((?:([^,()]+),\s*)?(gr\w+),\s*FXDF_K_(\w+),", st.lit, re.M):
        thunks[mm.group(3)] = mm.group(4)
    if thunks != HOOK:
        p.append(f"the thunks and their kinds differ from the hook list: "
                 f"{sorted(set(thunks.items()) ^ set(HOOK.items()))}")
    body = st.lit[b[0]:b[1]] if b else ""
    if not re.search(r"fxdf_read_switches\(\);\s*if \(fxdf_budget <= 0 && !fxdf_white\)\s*return;", body):
        p.append("fxdf_hook_ext does not leave the table alone with both switches off")
    for name in sorted(srcs):
        if name == "glide3x_dxe.c":
            continue
        s = _scan(srcs[name])
        for off, ln, n, cls, fn in s.sites:
            if cls == "member-call" and n not in HOOK and n not in TEXUS:
                p.append(f"{name}:{ln}: Glide.{n}() in {fn} - a table pointer fxdf_hook_ext does not wrap")
        for mm in re.finditer(r"(?:\.|->)\s*(gr\w+|tx\w+)\s*=(?!=)", s.live):
            ok = ((name == "fxg.c" and _func_at(s.funcs, mm.start()) == "tdfx_hook_glide")
                  or (name == "fxtris.c" and _func_at(s.funcs, mm.start()) == "fxdf_hook_ext"))
            if not ok:
                p.append(f"{name}:{_line(s.nls, mm.start())}: writes the Glide table's {mm.group(1)} "
                         f"outside tdfx_hook_glide and fxdf_hook_ext")
    g = _scan(srcs.get("fxglidew.c", ""))
    seq = re.findall(r"\b(tdfx_hook_glide|fxdf_hook_ext)\s*\(\s*&config->Glide\b", g.live)
    if seq != ["tdfx_hook_glide", "fxdf_hook_ext"]:
        p.append(f"fxglidew.c calls {seq}, not tdfx_hook_glide then fxdf_hook_ext on config->Glide")
    else:
        a = g.live.find("tdfx_hook_glide(&config->Glide")
        z = g.live.find("fxdf_hook_ext(&config->Glide")
        if ";" in g.live[a:z] and re.sub(r"\s+", "", g.live[g.live.find(";", a) + 1:z]) != "":
            p.append("fxglidew.c runs something between tdfx_hook_glide and fxdf_hook_ext")
    a = _scan(srcs.get("fxapi.c", ""))
    if not re.search(r"fxMesa->Glide\s*=\s*glbHWConfig\.Glide\s*;", a.live):
        p.append("fxapi.c does not copy the hooked table into the context")
    return p


def check_pointers(srcs, compiled):
    """every variable that holds a Glide address grGetProcAddress returned (fxg.c's table aside) is a
    reviewed one, and every call through it comes after an explicit FXDF_GATE in its function"""
    p = []
    seen = set()
    for name in sorted(srcs):
        if name in ("fxg.c", "glide3x_dxe.c") or name not in compiled and not name.endswith(".h"):
            continue
        s = _scan(srcs[name])
        for off, ln, n, cls, fn in s.sites:      # every grGetProcAddress call: the right side of `var = `
            if n != "grGetProcAddress" or cls != "call":
                continue
            a = max(s.live.rfind(";", 0, off), s.live.rfind("{", 0, off), s.live.rfind("}", 0, off))
            m = re.match(r"\s*(?:[A-Za-z_][\w\s*]*?[\s*])?(\w+)\s*=(?!=)\s*(?:\((?:[^()]|\([^()]*\))*\)\s*)?$",
                         s.live[a + 1:off])
            if not m:
                p.append(f"{name}:{ln}: a Glide address from grGetProcAddress in {fn} that no variable holds "
                         f"(passed on, returned or compared)")
                continue
            seen.add((name, m.group(1)))
            if (name, m.group(1)) not in REVIEWED_POINTERS:
                p.append(f"{name}:{ln}: {m.group(1)} holds a Glide address and is not reviewed")
    for (name, var), (fn, callees, kind, _) in REVIEWED_POINTERS.items():
        if (name, var) not in seen:
            p.append(f"{name}: the reviewed pointer {var} is no longer assigned (review the list)")
            continue
        s = _scan(srcs[name])
        for cal in callees:
            hits = [m.start() for m in re.finditer(r"(?<![\w.>])" + cal + r"\s*\(", s.live)]
            if not hits:
                p.append(f"{name}: {cal}() is never called (review the list)")
            for o in hits:
                f = _func_at(s.funcs, o)
                if fn is not None and f != fn:
                    p.append(f"{name}:{_line(s.nls, o)}: {cal}() in {f}, not {fn}")
                b = s.body(f)
                if b is None or f"FXDF_GATE({kind});" not in s.live[b[0]:o]:
                    p.append(f"{name}:{_line(s.nls, o)}: {cal}() in {f} with no FXDF_GATE({kind}) before it")
    t = _scan(srcs.get("fxtexman.c", ""))
    uses = [(_func_at(t.funcs, m.start()), t.live[m.start() - 30:m.end()])
            for m in re.finditer(r"\bfxPartialRowExt\s*\(\s*\)", t.live)]
    if [u[0] for u in uses] != ["fxTMReloadSubRect"] or "row = fxPartialRowExt" not in uses[-1][1]:
        p.append(f"fxPartialRowExt's pointer reaches {uses}, not only fxTMReloadSubRect's row")
    return p


def check_switches(srcs, compiled):
    """the three switches: read from the environment once, default 0, RETROGL_DEFER clamped to
    [0, FXDF_MAXBUDGET], a knob on only for exactly "1"; forced off under the trace shim; the names
    appear in the compiled code only there and in two log lines; nothing in the driver sets them"""
    p = []
    t = srcs.get("fxtris.c", "")
    s = _scan(t)
    for v in ("fxdf_budget", "fxdf_wdepth", "fxdf_white"):
        if not re.search(r"^int " + v + r" = 0;", s.live, re.M):
            p.append(f"{v} does not start at 0")
    if not re.search(r"^#define FXDF_MAXBUDGET 16384$", fss.strip_comments(t), re.M):
        p.append("FXDF_MAXBUDGET is not 16384")
    b = s.body("fxdf_read_switches")
    body = re.sub(r"\s+", " ", fss.strip_comments(t)[b[0]:b[1]]) if b else ""
    want = ['if (fxdf_known) return; fxdf_known = 1;',
            'e = getenv("RETROGL_DEFER"); fxdf_budget = (e && *e) ? atoi(e) : 0; if (fxdf_budget < 0) '
            'fxdf_budget = 0; if (fxdf_budget > FXDF_MAXBUDGET) fxdf_budget = FXDF_MAXBUDGET;',
            'e = getenv("RETROGL_TEST_WDEPTH"); fxdf_wdepth = (e && e[0] == \'1\' && e[1] == 0);',
            'e = getenv("RETROGL_TEST_WHITE"); fxdf_white = (e && e[0] == \'1\' && e[1] == 0);',
            '#if FX_TRAP_GLIDE fxdf_budget = 0; fxdf_wdepth = 0; fxdf_white = 0; #endif']
    for w in want:
        if w not in body:
            p.append(f"fxdf_read_switches lost: {w}")
    for name in sorted(set(compiled) | {n for n in srcs if n.endswith(".h")}):
        if name not in srcs:
            continue
        lit = fss.strip_comments(srcs[name])
        sc = _scan(srcs[name])
        for m in fss.LITERAL.finditer(lit):
            if not any(sw in m.group(1) for sw in SWITCHES):
                continue
            ln, fn = _line(sc.nls, m.start()), _func_at(sc.funcs, m.start())
            if m.group(1) in SWITCHES:
                if not (name == "fxtris.c" and fn == "fxdf_read_switches"
                        and re.search(r"getenv\(\s*$", lit[max(0, m.start() - 20):m.start()])):
                    p.append(f"{name}:{ln}: \"{m.group(1)}\" outside fxdf_read_switches' getenv")
            elif not ((name, fn) in (("fxdd.c", "fxDDInitFxMesaContext"), ("fxtris.c", "fxdf_log_totals"))
                      and m.group(1).startswith("RETROGL_DEFER=%d")
                      and re.search(r"rgl_log_x\(\s*$", lit[max(0, m.start() - 20):m.start()])):
                p.append(f"{name}:{ln}: a literal naming a switch that is neither getenv's nor a log line's")
        for m in re.finditer(r"\b(_?putenv|SetEnvironmentVariable[AW]?|Reg\w+Value\w*|GetPrivateProfile\w+)\s*\(",
                             sc.live):
            fn = _func_at(sc.funcs, m.start())
            if not (name == "fxapi.c" and fn == "fxQueryHardware"
                    and m.group(1) in ("_putenv", "SetEnvironmentVariableA")):
                p.append(f"{name}:{_line(sc.nls, m.start())}: {m.group(1)}() in {fn} - the driver sets its "
                         f"environment only in fxQueryHardware, from the fx_perf_defaults table")
    a = fss.strip_comments(srcs.get("fxapi.c", ""))
    m = re.search(r"fx_perf_defaults\[\]\[2\]\s*=\s*\{(.*?)\};", a, re.S)
    got = dict(re.findall(r'\{\s*"(\w+)",\s*"(\w*)"\s*\}', m.group(1))) if m else {}
    if got != PERF_DEFAULTS:
        p.append(f"fx_perf_defaults is {got}, not {PERF_DEFAULTS}")
    return p


def check_knob_scope(srcs):
    """RETROGL_TEST_WDEPTH reaches one call (fxDDInitFxMesaContext's grDepthBufferMode); RETROGL_TEST_WHITE
    reaches the three classic combine/constant macros and the five extension thunks; the switch globals
    are read nowhere else"""
    p = []
    allowed = {"fxdf_wdepth": {("fxtris.c", None), ("fxtris.c", "fxdf_read_switches"), ("fxdefer.h", None),
                               ("fxdd.c", "fxDDInitFxMesaContext")},
               "fxdf_white": {("fxtris.c", None), ("fxtris.c", "fxdf_read_switches"), ("fxdefer.h", None),
                              ("fxdefer.h", "fxdf_wl"), ("fxdefer.h", "fxdf_wo"), ("fxdefer.h", "fxdf_wc"),
                              ("fxtris.c", "fxdf_wx"), ("fxtris.c", "fxdf_wtx"), ("fxtris.c", "fxdf_hook_ext"),
                              ("fxdd.c", "fxDDInitFxMesaContext")}}
    for name in sorted(srcs):
        if name in ("fxdfchk.c", "glide3x_dxe.c"):
            continue
        s = _scan(srcs[name])
        for v, ok in allowed.items():
            for m in re.finditer(r"\b" + v + r"\b", s.live):
                fn = _func_at(s.funcs, m.start())
                if (name, fn) not in ok:
                    p.append(f"{name}:{_line(s.nls, m.start())}: {v} read in {fn}")
            for ln, d in s.dirs:        # a macro that reads a knob takes it wherever the macro goes
                if re.search(r"\b" + v + r"\b", _code(d)):
                    p.append(f"{name}:{ln}: {v} read in a macro: {d[:80]}")
    d = _scan(srcs.get("fxdd.c", ""))
    b = d.body("fxDDInitFxMesaContext")
    body = d.live[b[0]:b[1]] if b else ""
    stmts = set()
    for m in re.finditer(r"\bfxdf_wdepth\b", body):
        a = max(body.rfind(";", 0, m.start()), body.rfind("{", 0, m.start()), body.rfind("}", 0, m.start()))
        stmts.add(re.sub(r"\s+", " ", body[a + 1:body.find(";", m.start())]).strip())
    shapes = {"log": r"^if \(fxdf_budget > 0 \|\| fxdf_wdepth \|\| fxdf_white\) rgl_log_x\(",
              "call": r"^grDepthBufferMode\(fxdf_wdepth \? GR_DEPTHBUFFER_WBUFFER : GR_DEPTHBUFFER_ZBUFFER\)$"}
    kinds = sorted(next((k for k, rx in shapes.items() if re.search(rx, x)), "other") for x in stmts)
    if kinds != ["call", "log"]:
        p.append(f"RETROGL_TEST_WDEPTH's use in fxDDInitFxMesaContext is not one log line and "
                 f"grDepthBufferMode(W : Z): {sorted(stmts)}")
    g = gate_macros(srcs)
    white = sorted(n for n, (_, _, body) in g.items() if re.search(r"\bfxdf_w[lowc]\(", body))
    if white != ["grAlphaCombine", "grColorCombine", "grConstantColorValue"]:
        p.append(f"TEST_WHITE rewrites the classic calls {white}")
    t = _scan(srcs.get("fxtris.c", ""))
    lit = fss.strip_comments(srcs.get("fxtris.c", ""))
    th = {}
    for mm in re.finditer(r"^FXDF_T[VR]\((?:[^,()]+,\s*)?(gr\w+),\s*FXDF_K_\w+,\s*(\([^()]*\)),\s*(\([^()]*(?:\([^()]*\)[^()]*)*\))\)",
                          lit, re.M):
        w = sorted(set(re.findall(r"\b(fxdf_w\w*)\(", mm.group(3))))
        if w:
            th[mm.group(1)] = w
    if th != {k: [v] for k, v in WHITE_THUNKS.items()}:
        p.append(f"TEST_WHITE's thunks are {th}, not {WHITE_THUNKS}")
    for fn, test in (("fxdf_wx", "!fxdf_white"), ("fxdf_wtx", "!fxdf_white")):
        b = t.body(fn)
        if b is None or not re.search(r"if \(" + re.escape(test) + r"\)\s*return x;", t.live[b[0]:b[1]]):
            p.append(f"{fn} does not return its argument untouched with the knob off")
    return p


# ------------------------------------------------------------------------- the preprocessed scan

def _pp(tree, rel):
    r = subprocess.run([MGCC, "-E"] + PP_FLAGS + [rel], cwd=tree / "src/mesa", capture_output=True, text=True,
                       errors="replace")
    assert r.returncode == 0, f"gcc -E {rel}: {r.stderr[-600:]}"
    return r.stdout


def _blank_lits(line):
    out, i, n = [], 0, len(line)
    while i < n:
        c = line[i]
        if c in "\"'":
            j = i + 1
            while j < n and line[j] != c:
                j += 2 if line[j] == "\\" else 1
            out.append(c + " " * (min(j, n) - i - 1) + c)
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


GATE_EXP = re.compile(r"\(\(\(void\) \(fxdf_n \? \(fxdf_flush_site\(FXDF_K_(\w+)\), 0\) : 0\)\), $")


def _gate_before(pre):
    """the gate's kind when `pre` (the text before a call) ends in fxdefer.h's expansion - with grReset's
    and grVertexLayout's note between them - else None"""
    s = re.sub(r"\s+", " ", pre)
    if s.endswith(", "):
        t = s[:-2]
        if t.endswith(")"):
            d, k = 0, len(t) - 1
            while k >= 0:
                d += {")": 1, "(": -1}.get(t[k], 0)
                if d == 0:
                    break
                k -= 1
            mm = re.search(r"fxdf_(?:layout|reset)_note\s*$", t[:k])
            if mm:
                s = t[:k][:mm.start()]
    g = GATE_EXP.search(s)
    return g.group(1) if g else None


def pp_sites(text):
    """[(file, line, name, class, gate kind)] of every gr* name in a preprocessed unit outside the Glide
    SDK headers (glide3/include): class gated, bare, paren, member-call, member, decl or ref"""
    lines, cur, ln = [], None, 0
    for raw in text.splitlines():
        m = re.match(r'^# (\d+) "([^"]*)"', raw)
        if m:
            ln, cur = int(m.group(1)), m.group(2)
            continue
        lines.append((cur, ln, _blank_lits(raw)))
        ln += 1
    joined = "\n".join(x[2] for x in lines)
    starts, o = [], 0
    for x in lines:
        starts.append(o)
        o += len(x[2]) + 1
    out = []
    for m in re.finditer(r"\bgr[A-Z]\w*\b", joined):
        f, line, _ = lines[bisect.bisect_right(starts, m.start()) - 1]
        if f is None or f.startswith("<") or "glide3/include" in f or f.startswith("/"):
            continue
        pre, post = joined[max(0, m.start() - 700):m.start()], joined[m.end():m.end() + 60]
        if re.search(r"(?:\.|->)\s*$", pre):
            cls, gk = ("member-call" if re.match(r"\s*\(", post) else "member"), None
        elif re.match(r"\s*\(", post):
            gk = _gate_before(pre)
            cls = "gated" if gk else "bare"
        elif re.search(r"\(\s*$", pre) and re.match(r"\s*\)\s*\(", post):
            cls, gk = "paren", None
        elif re.search(r"\(\s*FX_CALL\s*\*\s*$|\(\s*__attribute__\(\(__stdcall__\)\)\s*\*\s*$", pre):
            cls, gk = "decl", None
        else:
            cls, gk = "ref", None
        rel = os.path.normpath(os.path.join("src/mesa", f))
        out.append((rel, line, m.group(0), cls, gk))
    return out


def check_preprocessed(tree, compiled, base_bare=None):
    """(problems, per-file census): after gcc -E with the build's flags, every Glide call the compiled
    driver files make is the gate's expansion, with fxdefer.h's kind for its name, except the reviewed bare
    and paren calls; no Glide address is taken; with base_bare (15a6742's census) the gated calls are,
    file for file, the calls the base made"""
    p, census = [], collections.Counter()
    srcs = {}
    for rel in compiled:
        for f, line, n, cls, gk in pp_sites(_pp(tree, f"drivers/glide/{rel}")):
            census[(f, cls)] += 1
            if cls in ("gated", "bare", "paren", "ref"):
                if f not in srcs:
                    pth = tree / f
                    srcs[f] = _scan(pth.read_text(encoding="latin-1")) if pth.is_file() else None
                s = srcs[f]
                fn = None
                if s is not None and 0 < line <= len(s.nls) + 1:
                    off = s.nls[line - 2] + 1 if line > 1 else 0
                    fn = _func_at(s.funcs, off)
                key = (Path(f).name, fn, n)
            if cls == "member-call" and n not in HOOK and n not in TEXUS:
                p.append(f"{f}:{line}: Glide.{n}() - a table pointer fxdf_hook_ext does not wrap")
            if cls == "gated" and GATE.get(n) != gk:
                p.append(f"{f}:{line}: {n} is gated as {gk}, fxdefer.h's list says {GATE.get(n)}")
            elif cls == "bare":
                census[("bare-key",) + key] += 1
            elif cls == "paren":
                census[("paren-key",) + key] += 1
            elif cls == "ref":
                p.append(f"{f}:{line}: {n} as a value in {fn} - a Glide address taken past the gate")
    bare = {k[1:]: v for k, v in census.items() if k[0] in ("bare-key", "paren-key")}
    want = {k: c for k, (c, _) in REVIEWED_BARE.items()}
    if bare != want:
        extra = sorted(set(bare.items()) - set(want.items()))
        gone = sorted(set(want.items()) - set(bare.items()))
        p.append(f"the bare calls are not the reviewed list: not reviewed {extra[:12]}, reviewed and gone {gone}")
    if base_bare is not None:
        for f in sorted({k[0] for k in base_bare if len(k) == 2} | {k[0] for k in census if len(k) == 2}):
            b = base_bare.get((f, "bare"), 0) + base_bare.get((f, "gated"), 0)
            g = census.get((f, "gated"), 0)
            new_paren = census.get((f, "paren"), 0) - base_bare.get((f, "paren"), 0)
            if Path(f).name == "fxg.c":
                if census.get((f, "bare"), 0) != b or g:
                    p.append(f"{f}: {census.get((f, 'bare'), 0)} bare and {g} gated, the base had {b} bare")
            elif g != b:
                p.append(f"{f}: {g} gated calls where the base made {b} (and {new_paren} new bare)")
    return p, census


# ------------------------------------------------------------------------------------------- fixtures

@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return tmp_path_factory.mktemp("icd_defer_source")


def _tree(work, ref):
    return fss.export_tree(_clone(), ref, Path(work) / f"tree_{ref[:8]}", EXPORT_PATHS)


def _need_gcc():
    if MGCC is None:
        pytest.skip("no i686-w64-mingw32-gcc - the preprocessed flush-coverage scan did NOT run")


@pytest.fixture(scope="module")
def pp_census(work):
    _need_gcc()
    base_p, base = check_preprocessed(_tree(work, INT), _compiled(INT))
    pin_p, pin = check_preprocessed(_tree(work, PIN), _compiled(PIN), base)
    return base_p, base, pin_p, pin


def _mutant(work, name, edits, ref=PIN):
    """the export of `ref` with drivers/glide copied and edited ({file: (old, new)}, each old once); the rest
    linked"""
    src = _tree(work, ref)
    dst = Path(work) / f"mut_{name}"
    if dst.exists():
        shutil.rmtree(dst)
    for top in ("include", "glide3"):
        (dst).mkdir(parents=True, exist_ok=True)
        os.symlink(src / top, dst / top)
    (dst / "src" / "mesa" / "drivers").mkdir(parents=True)
    for c in (src / "src" / "mesa").iterdir():
        if c.name != "drivers":
            os.symlink(c, dst / "src" / "mesa" / c.name)
    for c in (src / "src" / "mesa" / "drivers").iterdir():
        if c.name != "glide":
            os.symlink(c, dst / "src" / "mesa" / "drivers" / c.name)
    shutil.copytree(src / GLIDE, dst / GLIDE)
    for f, (old, new) in edits.items():
        p = dst / GLIDE / f
        t = p.read_text(encoding="latin-1")
        assert t.count(old) == 1, f"mutant {name}: {f} holds {t.count(old)} copies of the text to replace"
        p.write_text(t.replace(old, new), encoding="latin-1")
    return dst


def _edit(srcs, f, old, new):
    t = srcs[f]
    assert t.count(old) == 1, f"{f} holds {t.count(old)} copies of {old!r}"
    s = dict(srcs)
    s[f] = t.replace(old, new)
    return s


# ---------------------------------------------------------------------------------------- the commits

CHAIN = ((PIN, KT), (KT, CHK), (CHK, D1), (D1, INT))
CHANGED = {
    (INT, D1): ["A\t" + GLIDE + "/fxdefer.h"] + ["M\t" + GLIDE + "/" + f for f in (
        "fxapi.c", "fxdd.c", "fxg.h", "fxglidew.c", "fxsetup.c", "fxtexman.c", "fxtris.c", "fxvb.c", "fxwindow.c")],
    (D1, CHK): ["A\t" + GLIDE + "/fxdfchk.c", "M\tsrc/mesa/Makefile.mgw", "M\t" + GLIDE + "/fxtris.c"],
    (CHK, KT): ["M\t" + GLIDE + "/fxdd.c", "M\t" + GLIDE + "/fxtris.c"],
    (KT, PIN): ["M\t" + GLIDE + "/fxdd.c", "M\t" + GLIDE + "/fxdefer.h"],
}


def check_chain(chain=CHAIN, changed=CHANGED):
    """each commit's one parent, and the files each commit changes"""
    p = []
    for child, parent in chain:
        rc, out = _git("rev-list", "--parents", "-n", "1", child)
        if rc != 0 or out.split()[1:] != [parent]:
            p.append(f"{child[:7]}'s parents are {[x[:7] for x in out.split()[1:]]}, not {parent[:7]}")
    for (a, b), want in changed.items():
        rc, out = _git("diff", "--name-status", a, b)
        got = sorted(out.split("\n")[:-1])
        if got != sorted(want):
            p.append(f"{a[:7]}..{b[:7]} changes {got}, not {sorted(want)}")
    return p


def test_the_branch_is_four_commits_on_the_integration_head():
    _clone()
    assert check_chain() == []
    # the check can fail: the pin named as e80328b's child, and the last commit claimed to touch fxapi.c
    assert check_chain(((PIN, D1),), {}) == ["736d51c's parents are ['413c1b2'], not e80328b"]
    assert check_chain((), {(KT, PIN): ["M\t" + GLIDE + "/fxapi.c"]})[0].startswith("413c1b2..736d51c changes")
    # old: the integration head has no gate at all
    assert "fxdefer.h" not in _srcs(INT) and "fxdefer.h" in _srcs(PIN)
    assert "FXDF_GATE" not in "".join(_srcs(INT).values())


COMPILED = sorted(["fxapi.c", "fxdd.c", "fxddspan.c", "fxddtex.c", "fxsetup.c", "fxtexman.c", "fxtris.c", "fxvb.c",
                   "fxglidew.c", "fxg.c", "fxwgl.c", "fxicd.c", "fxprof.c", "fxwindow.c", "fxcube.c", "fxlsplit.c",
                   "fxnvdraw.c"])


def test_the_build_compiles_the_seventeen_driver_files_the_log_names():
    files = _compiled(PIN)
    assert sorted(files) == COMPILED
    assert _compiled(INT) == files                   # old: the same list (D adds no shipping file)
    mk = fss.show(_clone(), PIN, "src/mesa/Makefile.mgw")
    # the reader can fail: a Makefile with fxlsplit.c taken out of the FX=1 list gives 16 files
    cut = compiled_from(fss.show(_clone(), PIN, "src/mesa/sources"), mk.replace("\tdrivers/glide/fxlsplit.c \\\n", ""))
    assert sorted(cut) == [f for f in COMPILED if f != "fxlsplit.c"]
    assert re.search(r"^ifeq \(\$\(FXDF_CHECK\),1\)\nCFLAGS \+= -DFXDF_CHECK=1\nDRIVER_SOURCES \+= "
                     r"drivers/glide/fxdfchk\.c\nendif$", mk, re.M)
    log = EVID / "logs" / "repair" / "build" / "mesa_build_171734cf.log.gz"
    if not log.exists():
        pytest.skip(f"{log} absent - the build log's file list and flags were NOT compared")
    import gzip
    text = gzip.decompress(log.read_bytes()).decode("latin-1")
    built = sorted(set(re.findall(r" -c drivers/glide/(\w+\.c)\b", text)))
    assert built == sorted(files), "the release build compiled another list"
    assert "fxdfchk" not in text                     # the debug file is not in the release
    line = next(ln for ln in text.splitlines() if ln.endswith(" -c drivers/glide/fxdd.c"))
    flags = line.split()[3:-2]
    flags = ["-I../../glide3/include" if f.endswith("/glide3/include") and f.startswith("-I/") else f for f in flags]
    assert flags == PP_FLAGS, "the scan's preprocessor flags are not the build's"


# -------------------------------------------------------------------------------------------- the gate

def _dll_glide(path):
    return {re.sub(r"^_|@\d+$", "", n) for d, n in nv._imports(path) if d == "glide3x.dll"}


def test_the_gate_names_every_glide_function_the_icd_imports():
    srcs = _srcs(PIN)
    g = gate_macros(srcs)
    assert len(g) == 64 and len(GATE) == 64
    dll = None
    if DLL.exists() and MOBJDUMP:
        assert hashlib.md5(DLL.read_bytes()).hexdigest() == DLL_MD5
        dll = _dll_glide(DLL)
        assert len(dll) == 67
    assert check_gate(srcs, dll) == []
    # the three gu* compute a table in memory: no gate macro, and fxdefer.h says why
    assert not any(n.startswith("gu") for n in g)
    assert "The three gu* fog-table helpers" in srcs["fxdefer.h"]
    # old: 15a6742 has no gate; its DLL imports the same 67 names (D adds no import)
    assert check_gate(_srcs(INT)) == ["fxdefer.h defines no gate macro"]
    if DLL_INT.exists() and MOBJDUMP and dll is not None:
        assert _dll_glide(DLL_INT) == dll
    if dll is None:
        pytest.skip(f"{DLL} or objdump absent - the gate was checked against fxdefer.h only, NOT the DLL")


def test_fxg_h_brings_the_gate_to_every_file_but_the_glide_wrapper():
    assert check_fxg_h(_srcs(PIN)) == []
    p = check_fxg_h(_srcs(INT))                      # old: fxg.h ended without fxdefer.h
    assert len(p) == 1 and "does not end in" in p[0]


# --------------------------------------------------------------------- after the preprocessor (gcc -E)

def test_after_the_preprocessor_every_glide_call_is_the_gates_expansion(pp_census):
    base_p, base, pin_p, pin = pp_census
    assert pin_p == [], "\n".join(pin_p[:30])
    gated = sum(v for k, v in pin.items() if len(k) == 2 and k[1] == "gated")
    bare = sum(v for k, v in pin.items() if len(k) == 2 and k[1] == "bare")
    paren = sum(v for k, v in pin.items() if len(k) == 2 and k[1] == "paren")
    assert (gated, bare, paren) == (494, 33, 5), (gated, bare, paren)
    # the template headers the driver expands: their Glide calls are gated too
    for f, n in (("src/mesa/tnl_dd/t_dd_tritmp.h", 160), ("src/mesa/tnl_dd/t_dd_rendertmp.h", 20),
                 ("src/mesa/tnl_dd/t_dd_unfilled.h", 17), ("src/mesa/drivers/dri/common/spantmp.h", 36),
                 ("src/mesa/drivers/dri/common/depthtmp.h", 12)):
        assert pin[(f, "gated")] == n and pin.get((f, "bare"), 0) == 0, f
    # old: at 15a6742 nothing is gated - 527 bare calls (fxg.c's 33 among them), no paren call
    bg = sum(v for k, v in base.items() if len(k) == 2 and k[1] == "gated")
    bb = sum(v for k, v in base.items() if len(k) == 2 and k[1] == "bare")
    assert (bg, bb) == (0, 527) and sum(v for k, v in base.items() if len(k) == 2 and k[1] == "paren") == 0
    assert bb == gated + bare
    assert any("the bare calls are not the reviewed list" in x for x in base_p)


def test_every_extension_call_after_the_preprocessor_is_a_hooked_pointer(pp_census):
    base_p, base, pin_p, pin = pp_census
    assert not any("a table pointer fxdf_hook_ext does not wrap" in x for x in pin_p + base_p)
    mc = [sum(v for k, v in c.items() if len(k) == 2 and k[1] == "member-call") for c in (base, pin)]
    assert mc == [41, 41], mc                         # D adds no extension call; old and new the same 41
    assert pin[("src/mesa/drivers/glide/fxdd.c", "member-call")] == 17


# -------------------------------------------------------------------------------------- in the source

def test_every_direct_glide_call_line_names_a_gated_function():
    srcs = _srcs(PIN)
    assert check_source_calls(srcs, _compiled(PIN)) == []
    # old: at 15a6742 the same scan finds nothing ungated by name - every call there names an import
    # that fxdefer.h now gates; what was missing was the gate, which test_fxg_h_... shows
    assert check_source_calls(_srcs(INT), _compiled(INT)) == []
    calls = sum(1 for n, t in srcs.items() if n not in ("fxg.c", "glide3x_dxe.c")
                for x in _scan(t).sites if x[3] == "call")
    assert calls == 278, calls
    assert sum(1 for n, t in _srcs(INT).items() if n not in ("fxg.c", "glide3x_dxe.c")
               for x in _scan(t).sites if x[3] == "call") == 278     # old: the same call lines, ungated


def test_the_shadow_block_points_six_names_at_wrappers_that_call_the_gate():
    assert check_shadow(_srcs(PIN)) == []
    p = check_shadow(_srcs(INT))                     # old: the six #defines with no #undef before them
    assert p == ["fxsetup.c #undefs [], not the six shadowed names"], p


def test_the_delay_lines_own_calls_are_made_where_nothing_is_held():
    assert check_paren_calls(_srcs(PIN)) == []
    p = check_paren_calls(_srcs(INT))                # old: no delay line
    assert any("are not the reviewed" in x for x in p) and any("has no fxdf_make" in x for x in p)


def test_every_extension_call_goes_through_a_pointer_the_hook_wraps():
    assert check_members(_srcs(PIN)) == []
    p = check_members(_srcs(INT))                    # old: no hook and no thunks
    assert any("fxdf_hook_ext hooks []" in x for x in p) and any("the thunks" in x for x in p)
    assert any("fxglidew.c calls ['tdfx_hook_glide']" in x for x in p)


def test_every_call_through_a_glide_pointer_comes_after_a_gate():
    assert check_pointers(_srcs(PIN), _compiled(PIN)) == []
    p = check_pointers(_srcs(INT), _compiled(INT))   # old: the same pointers, no gate before their calls
    assert len([x for x in p if "with no FXDF_GATE" in x]) == 9, p   # row() x5, the surface exts x4


def check_other_files(texts, compiled):
    """no .c or .h outside drivers/glide calls a gr* name, except the X11 driver's xm_api.c, which this build
    does not compile"""
    p = []
    for path, text in sorted(texts.items()):
        if path.startswith(GLIDE + "/") or not path.endswith((".c", ".h")):
            continue
        if re.search(r"\bgr[A-Z]\w*\s*\(", _code(text)):
            if path != "src/mesa/drivers/x11/xm_api.c":
                p.append(f"{path}: calls Glide outside drivers/glide")
            elif Path(path).name in compiled:
                p.append(f"{path}: the X11 driver's Glide calls are in this build")
    if "src/mesa/drivers/x11/xm_api.c" not in texts:
        p.append("src/mesa/drivers/x11/xm_api.c is gone (review the exception)")
    return p


_OTHERS = {}


def _others(ref):
    if ref not in _OTHERS:
        rc, out = _git("ls-tree", "-r", "--name-only", ref, "src/mesa")
        _OTHERS[ref] = {pth: fss.show(_clone(), ref, pth) for pth in out.split()
                        if pth.endswith((".c", ".h")) and not pth.startswith(GLIDE + "/")}
    return dict(_OTHERS[ref])


def test_no_other_file_in_the_tree_calls_glide():
    # the template headers hold no gr* call themselves: fxtris.c's and fxddspan.c's macros expand there
    texts = _others(PIN)
    assert check_other_files(texts, _compiled(PIN)) == []
    assert check_other_files(_others(INT), _compiled(INT)) == []        # old: the same
    # the check can fail: a Glide call planted in the core
    texts["src/mesa/main/context.c"] += "\nstatic void planted(void) { grFlush(); }\n"
    assert check_other_files(texts, _compiled(PIN)) == ["src/mesa/main/context.c: calls Glide outside drivers/glide"]


# ---------------------------------------------------------------------------------------- off by default

def test_the_switches_are_read_from_the_environment_only_and_default_off():
    srcs = _srcs(PIN)
    assert check_switches(srcs, _compiled(PIN)) == []
    p = check_switches(_srcs(INT), _compiled(INT))   # old: no switch at all
    assert any("fxdf_budget does not start at 0" in x for x in p)


def test_each_knob_reaches_only_its_own_calls_in_the_source():
    assert check_knob_scope(_srcs(PIN)) == []
    p = check_knob_scope(_srcs(INT))                 # old: neither knob exists
    assert any("RETROGL_TEST_WDEPTH's use" in x for x in p) and any("TEST_WHITE's thunks are {}" in x for x in p)


# ":(glob)" keeps voodoo-cleanroom/*.sh to the top-level build scripts: without it git's "*" crosses "/" and
# reaches every evidence script, and those set the switches on purpose (lever D's own probes and .124 steps)
LAUNCH_PATHS = ("provisioning", "scripts", "agent", ":(glob)voodoo-cleanroom/*.sh", "voodoo-cleanroom/tools",
                "*.bat", "*.cmd", "*.reg", "*.ini", "*.cfg", "*.inf")
EVIDENCE_SCRIPT = "voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/run_step.sh"   # sets RETROGL_DEFER=940
# tracked files that name a switch, and why that is not a setting
NAME_ONLY = {"voodoo-cleanroom/tools/glide3rec_gen.py": "GLIDE3REC_FLAT=1's help text cites the split",
             "voodoo-cleanroom/tools/glide3pal_gen.py": "as above"}


def check_launchers(grep_lines):
    """`git grep -n` lines naming a switch: each in a file NAME_ONLY lists, and none a setting (NAME=<n>,
    an environment write, a registry value)"""
    p = []
    for ln in grep_lines:
        f, n, text = ln.split(":", 2)
        if f not in NAME_ONLY:
            p.append(f"{f}:{n}: names a switch and is not reviewed: {text.strip()[:120]}")
        elif re.search(r"RETROGL_(?:DEFER|TEST_W\w+)\s*[=,]\s*['\"]?\d|environ|putenv|setenv|REG_", text):
            p.append(f"{f}:{n}: sets a switch: {text.strip()[:120]}")
    return p


def test_no_launcher_generator_or_panel_sets_the_switches():
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("this checkout is not a git work tree - the launchers were NOT searched")
    pat = "RETROGL_DEFER|RETROGL_TEST_WDEPTH|RETROGL_TEST_WHITE"

    def grep(paths, *opt, pat=pat):   # --untracked: the tree as it will be committed (the evidence is not yet)
        r = subprocess.run(["git", "-C", str(ROOT), "grep", "--untracked", *opt, "-I", "-E", pat, "--"]
                           + list(paths), capture_output=True, text=True)
        assert r.returncode in (0, 1), r.stderr       # 1 = no match; anything else is an error, not "none"
        return r.stdout.splitlines()
    lines = grep(LAUNCH_PATHS, "-n")
    assert check_launchers(lines) == [], check_launchers(lines)
    assert {ln.split(":", 1)[0] for ln in lines} <= set(NAME_ONLY), lines
    assert not [ln for ln in lines if "/evidence/" in ln], lines
    # the search is not empty by construction: it reaches a top-level build script and the tools
    reach = set(grep(LAUNCH_PATHS, "-l", pat="ICD_IMPLIB|GLIDE3REC_FLAT"))
    assert {"voodoo-cleanroom/build-mesafx-retail.sh", "voodoo-cleanroom/tools/glide3rec_gen.py"} <= reach, reach
    # the old pathspec, without ":(glob)", reaches the evidence scripts, which set the switch on purpose
    if (ROOT / EVIDENCE_SCRIPT).is_file():
        assert EVIDENCE_SCRIPT in grep(["voodoo-cleanroom/*.sh"], "-l")
        assert EVIDENCE_SCRIPT not in grep(LAUNCH_PATHS, "-l")
    else:
        print(f"NOTE: {EVIDENCE_SCRIPT} is absent - the pathspec's reach was NOT checked against it")
    # the check can fail: a launcher line that sets it, and a reviewed file that sets it
    assert check_launchers(['scripts/fleet/x.bat:3:set RETROGL_DEFER=940'])[0].startswith(
        "scripts/fleet/x.bat:3: names a switch and is not reviewed")
    assert check_launchers(['voodoo-cleanroom/tools/glide3rec_gen.py:9:os.environ["RETROGL_DEFER"] = "940"']) \
        [0].startswith("voodoo-cleanroom/tools/glide3rec_gen.py:9: sets a switch")
    # the 3dfx Control Panel builds its list from the DLL's markers: the release's are 0.1.108-int's
    if not (DLL.exists() and DLL_INT.exists()):
        pytest.skip("a DLL is absent - the Control Panel's capability markers were NOT compared")
    marks = [set(re.findall(rb"RETROGL_(?:CAPS 1|CAP:[\w.=*+-]+|DEFAULT:[\w.=*+-]+)", p.read_bytes()))
             for p in (DLL, DLL_INT)]
    assert marks[0] == marks[1] and len(marks[0]) == 83, len(marks[0])
    assert not any(b"DEFER" in m or b"TEST_W" in m for m in marks[0])
    data = DLL.read_bytes()
    assert b"RETROGL_DEFER\0" in data and b"RETROGL_DEFER\0" not in DLL_INT.read_bytes()  # the getenv name


# ---------------------------------------------------------------------------------- the DLL as built

def _named(path):
    out = subprocess.run([MOBJDUMP, "-p", str(path)], capture_output=True, text=True, check=True).stdout
    rows, dll = [], None
    for ln in out.splitlines():
        f = ln.split()
        if "DLL Name:" in ln and len(f) >= 3:
            dll = f[2]
        elif len(f) >= 4 and f[1] == "<none>":
            rows.append(f"{dll} {f[3]}")
    return rows


def _fpctl(funcs):
    return {f: n for f, v in funcs.items() for n in [sum(1 for i in v if i[1] in ("fldcw", "ldmxcsr"))] if n}


_DIS = {}


def _dis(path):
    key = hashlib.md5(Path(path).read_bytes()).hexdigest()
    if key not in _DIS:
        _DIS[key] = nv._disasm(path)
    return _DIS[key]


def check_dll(path, base=DLL_INT, tag=b"[voodoo-cleanroom 0.1.108-defer]"):
    """the release rules: its own tag, the base's named imports, no SSE2 instruction anywhere, and every
    function's fldcw/ldmxcsr count the base's"""
    p = []
    if tag not in Path(path).read_bytes():
        p.append(f"the tag is not {tag.decode()}")
    rows, brow = _named(path), _named(base)
    if sorted(rows) != sorted(brow):
        p.append(f"the named imports differ from the base's: added {sorted(set(rows) - set(brow))}, "
                 f"gone {sorted(set(brow) - set(rows))}")
    funcs = _dis(path)
    sse2 = sorted({f for f, v in funcs.items() for i in v if nv._sse2(i[1], i[2])})
    if sse2:
        p.append(f"SSE2 instructions in {sse2[:6]}")
    fp, fb = _fpctl(funcs), _fpctl(_dis(base))
    if fp != fb:
        p.append(f"fldcw/ldmxcsr counts differ from the base's in {sorted(set(fp.items()) ^ set(fb.items()))[:6]}")
    return p


def _need_dll(path, what):
    if not Path(path).exists():
        pytest.skip(f"{path} absent (DLLs are never committed) - {what} was NOT checked")
    if not MOBJDUMP:
        pytest.skip(f"no i686-w64-mingw32-objdump - {what} was NOT checked")


def check_glflush(srcs):
    """glFlush reaches the driver only through Driver.Flush (Mesa's _mesa_Flush): it must be fxDDFlush,
    which makes what is held and calls no Glide function; fxdefer.h must not claim glFlush reaches grFlush"""
    p = []
    dd = srcs.get("fxdd.c", "")
    sets = re.findall(r"ctx->Driver\.Flush\s*=\s*(\w+)\s*;", dd)
    if sets != ["fxDDFlush"]:
        p.append(f"fxdd.c: Driver.Flush is set to {sets}, not ['fxDDFlush']")
    m = re.search(r"\nfxDDFlush\(GLcontext \* ctx\)\n\{\n(.*?)\n\}\n", dd, re.S)
    if not m:
        p.append("fxdd.c: no fxDDFlush")
    else:
        body = m.group(1)
        if not re.search(r"if \(fxdf_n\)\s*fxdf_flush_site\(FXDF_K_FLUSH\);", body):
            p.append("fxDDFlush does not make what is held (fxdf_flush_site(FXDF_K_FLUSH) when fxdf_n)")
        calls = sorted(set(re.findall(r"\b(gr[A-Z]\w*|gu[A-Z]\w*)\s*\(", body)))
        if calls:
            p.append(f"fxDDFlush calls Glide: {calls}")
    if "/* grFlush (glFlush, glFinish) */" in srcs.get("fxdefer.h", ""):
        p.append("fxdefer.h: FXDF_K_FLUSH still says glFlush reaches grFlush")
    return p


def test_glflush_makes_what_is_held_and_calls_no_glide_function():
    assert check_glflush(_srcs(PIN)) == []
    # old: 413c1b2 left Driver.Flush NULL, so glFlush reached no gate, and the enum said otherwise
    assert check_glflush(_srcs(KT)) == ["fxdd.c: Driver.Flush is set to ['NULL'], not ['fxDDFlush']",
                                        "fxdd.c: no fxDDFlush",
                                        "fxdefer.h: FXDF_K_FLUSH still says glFlush reaches grFlush"]
    # the integration never had a hook either (nothing to flush there)
    assert check_glflush(_srcs(INT))[0] == "fxdd.c: Driver.Flush is set to ['NULL'], not ['fxDDFlush']"
    # fxDDFinish, the other route, stays the gated grFlush at every ref of the branch
    for ref in (KT, PIN):
        fin = re.search(r"\nfxDDFinish\(GLcontext \* ctx\)\n\{\n(.*?)\n\}\n", _srcs(ref)["fxdd.c"], re.S)
        assert fin and re.search(r"^   grFlush\(\);$", fin.group(1), re.M), ref


def test_the_release_dll_has_the_bases_imports_no_sse2_and_no_new_fpu_control():
    _need_dll(DLL, "the release DLL")
    _need_dll(DLL_INT, "the release against 0.1.108-int")
    data = DLL.read_bytes()
    assert hashlib.md5(data).hexdigest() == DLL_MD5
    assert hashlib.md5(DLL_INT.read_bytes()).hexdigest() == DLL_INT_MD5
    assert check_dll(DLL) == []
    assert b"[voodoo-cleanroom 0.1.108-int]" not in data
    # old: the superseded release 6ed90f9e (413c1b2) passes the same rules and has no fxDDFlush
    if DLL_OLD.exists():
        assert hashlib.md5(DLL_OLD.read_bytes()).hexdigest() == DLL_OLD_MD5
        assert check_dll(DLL_OLD) == [] and "_fxDDFlush" not in _dis(DLL_OLD)
    rows = _named(DLL)
    srt = subprocess.run(["sort"], input="\n".join(rows) + "\n", capture_output=True, text=True,
                         env=dict(os.environ, LC_ALL="en_US.UTF-8")).stdout
    assert len(rows) == 195 and hashlib.md5(srt.encode()).hexdigest() == IMPORTS_MD5
    funcs = _dis(DLL)
    assert len(funcs) == FUNCS_N and sum(len(v) for v in funcs.values()) == INSNS_N
    assert "_fxDDFlush" in funcs                     # the review repair's one new function
    fp = _fpctl(funcs)
    assert (sum(fp.values()), len(fp)) == (604, 58)
    # old: 0.1.108-int itself passes every rule but the tag
    assert check_dll(DLL_INT) == ["the tag is not [voodoo-cleanroom 0.1.108-defer]"]
    assert b"[voodoo-cleanroom 0.1.108-int]" in DLL_INT.read_bytes()
    # the check can fail: the debug build (make FXDF_CHECK=1) imports _stricmp and wears its own tag
    _need_dll(DLL_DEBUG, "the check against the debug build")
    assert hashlib.md5(DLL_DEBUG.read_bytes()).hexdigest() == DLL_DEBUG_MD5
    assert check_dll(DLL_DEBUG) == ["the tag is not [voodoo-cleanroom 0.1.108-defer]",
                                    "the named imports differ from the base's: added ['msvcrt.dll _stricmp'], gone []"]
    log = EVID / "logs" / "defer" / "build" / "imports_release_check.txt"
    if log.exists():   # the debug build's one extra import, recorded beside the release's
        t = log.read_text()
        assert "ab62fa1b5c1a34c5a4ac4f85f5d7c6b4  opengl32_retail_v0.1.108-defercheck_9f63b38a.dll (196 names)" in t
        assert "> msvcrt.dll _stricmp" in t


# ------------------------------------------------------------------------- what the evidence records

def _ev(rel):
    p = EVID / rel
    if not p.exists():
        pytest.skip(f"{p} absent - that evidence was NOT checked")
    return p.read_text(encoding="latin-1")


def _runs(text, logs=None):
    """{(tree, config): {sequence: {field: value}}} from icd_defer_real_runs.txt; with logs = {}, also each
    configuration's LOG lines into it"""
    out, cur, key = {}, None, None
    for ln in text.splitlines():
        m = re.match(r"^== (pin|base) (\w+) env=", ln)
        if m:
            key = (m.group(1), m.group(2))
            cur = out.setdefault(key, {})
            continue
        if ln.startswith("== "):
            cur = key = None
        elif ln.startswith("SEQ ") and cur is not None:
            f = ln.split()
            cur[f[1]] = dict(x.split("=", 1) for x in f[2:] if "=" in x)
        elif ln.startswith("LOG ") and key is not None and logs is not None:
            logs.setdefault(key, []).append(ln[4:])
    return out


# the harness run the checks below read: test_icd_defer_real.py's main() at the pin (736d51c), with the
# repaired harness (31 sequences, 33 contexts a configuration); logs/defer/tests/ keeps 413c1b2's run (28, 30)
RUNS_LOG = "logs/repair/tests/icd_defer_real_runs.txt"
NSEQ, NCTX = 31, 33


def check_default_off(text):
    """the harness run with no switch set: every sequence holds nothing at budget 0 and the driver logs no
    switch; with each switch set, it logs that one alone"""
    logs = {}
    runs = _runs(text, logs)
    p = []
    for cfg in ("c0", "c0prof"):
        seqs = runs.get(("pin", cfg), {})
        if len(seqs) != NSEQ:
            p.append(f"pin {cfg}: {len(seqs)} sequences, not {NSEQ}")
        bad = sorted(s for s, f in seqs.items() if f.get("budget") != "0" or f.get("holds") != "0")
        if bad:
            p.append(f"pin {cfg}: with no switch set these sequences held calls: {bad}")
        named = [x for x in logs.get(("pin", cfg), []) if "RETROGL_" in x]
        if named:
            p.append(f"pin {cfg}: with no switch set the driver logged {named[:2]}")
    want = {"c940": "RETROGL_DEFER=940 RETROGL_TEST_WDEPTH=0 RETROGL_TEST_WHITE=0",
            "wdepth": "RETROGL_DEFER=0 RETROGL_TEST_WDEPTH=1 RETROGL_TEST_WHITE=0 (a test knob: the picture is "
                      "wrong on purpose)",
            "white": "RETROGL_DEFER=0 RETROGL_TEST_WDEPTH=0 RETROGL_TEST_WHITE=1 (a test knob: the picture is "
                     "wrong on purpose)"}
    for cfg, line in want.items():
        got = [x for x in logs.get(("pin", cfg), []) if x.startswith("RETROGL_DEFER=") and "totals" not in x]
        if len(got) != NCTX or set(got) != {line}:
            p.append(f"pin {cfg}: the switch line is {sorted(set(got))[:2]} x{len(got)}, not {line!r} x{NCTX}")
    return p


def test_no_switch_set_means_nothing_is_held_and_nothing_is_logged():
    text = _ev(RUNS_LOG)
    assert check_default_off(text) == []
    # old: the check can fail - a run that held a call with no switch set, and one that logged a switch
    held = text.replace("== pin c0 env={} rc=0\n", "== pin c0 env={} rc=0\nSEQ fake budget=940 holds=1\n", 1)
    assert any("held calls: ['fake']" in x for x in check_default_off(held))
    logged = text.replace("== pin c0 env={} rc=0\n", "== pin c0 env={} rc=0\nLOG RETROGL_DEFER=940 x\n", 1)
    assert any("the driver logged" in x for x in check_default_off(logged))


def check_counters(text):
    """the harness: with FX_PROFILE (the counters) on and off, every sequence's Glide stream is the same, at
    budget 0 and at 940; and 940 against no switch moves draw calls without changing the stream"""
    runs, p = _runs(text), []
    for a, b in (("c0", "c0prof"), ("c940", "c940prof"), ("c0", "c940")):
        ra, rb = runs.get(("pin", a), {}), runs.get(("pin", b), {})
        if len(ra) != NSEQ or set(ra) != set(rb):
            p.append(f"{a}/{b}: {len(ra)} and {len(rb)} sequences, not the same {NSEQ}")
            continue
        keys = ("hash", "events", "tris", "viol") + (("drawcalls",) if b.endswith("prof") else ())
        for s in sorted(ra):
            for k in keys:
                if ra[s].get(k) != rb[s].get(k):
                    p.append(f"{a}/{b} {s}: {k} {ra[s].get(k)} against {rb[s].get(k)}")
            if ra[s].get("viol") != "0":
                p.append(f"{a} {s}: viol={ra[s].get('viol')}")
    return p


WINE_CMP = {"logs/defer/wine/cmp_W3_V2.txt": "defercmp: 42 arm(s), 3420 hash field(s) compared, 20 line(s) with "
                                             "another calls=, every out and dump EQUAL",
            "logs/defer/wine/cmp_W3_V3.txt": "defercmp: 42 arm(s), 3420 hash field(s) compared, 20 line(s) with "
                                             "another calls=, every out and dump EQUAL",
            "logs/defer/wine/cmp_W3t_V2t.txt": "defercmp: 9 arm(s), 436 hash field(s) compared, 144 line(s) with "
                                               "another calls=, every out and dump EQUAL",
            "logs/defer/wine/cmp_W3t_V3t.txt": "defercmp: 9 arm(s), 436 hash field(s) compared, 144 line(s) with "
                                               "another calls=, every out and dump EQUAL"}
KNOB_LOGS = {"logs/defer/knobs/knob_V1_K1.txt": ("allowed ids [21]", "changed slots {21: 3066}", "every arm PASSES"),
             "logs/defer/knobs/knob_V1_K2.txt": ("changed slots {6: 2155, 7: 2155, 8: 3906, 36: 724, 37: 570}",
                                                 "every arm PASSES"),
             "logs/defer/knobs/knob_V1_K3.txt": ("every arm PASSES",),
             "logs/defer/knobs/knob_negctl_V1_K1_whiteids.txt": ("27 arm(s) FAIL",),
             "logs/defer/knobs/knob_negctl_V1_K2_wdepthid.txt": ("27 arm(s) FAIL",)}


def check_recorded(read):
    """the Wine recorder (0.1.108-int W3 against the release at 940 without, V2, and with FX_PROFILE, V3) and
    the knob comparisons: each log's verdict, read with read(rel)"""
    p = []
    for rel, last in WINE_CMP.items():
        got = read(rel).rstrip().splitlines()[-1]
        if got != last:
            p.append(f"{rel}: ends {got!r}")
    for rel, wants in KNOB_LOGS.items():
        t = read(rel)
        p += [f"{rel}: lacks {w!r}" for w in wants if w not in t]
    neg = read("logs/defer/wine/armref_negctl_R1_V2flat.txt")
    if "0/42 arm(s) equal" not in neg:
        p.append("armref_negctl_R1_V2flat: the comparison no longer tells two streams apart")
    return p


def test_the_counters_do_not_change_the_glide_stream_in_the_evidence():
    text = _ev(RUNS_LOG)
    assert check_counters(text) == []
    runs = _runs(text)
    # the delay line moves calls (draw calls split) without changing the stream: c0 against c940
    assert runs[("pin", "c0")]["cva2"]["drawcalls"] == "3" and runs[("pin", "c940")]["cva2"]["drawcalls"] == "6"
    # the check can fail: one counters-on run with another stream hash
    h = runs[("pin", "c0prof")]["cva2"]["hash"]
    sec = text.index("== pin c0prof env=")
    bad = text[:sec] + text[sec:].replace(f"hash={h} ", "hash=deadbeef ", 1)
    assert check_counters(bad) == [f"c0/c0prof cva2: hash {h} against deadbeef"]


def test_each_knob_changes_only_its_own_calls_in_the_recorded_streams():
    assert check_recorded(_ev) == []
    # old: with each knob's ids swapped for the other's, every arm fails (the negative controls above); and
    # the check can fail: a knob comparison that failed, and a Wine comparison that differed
    def planted(rel):
        t = _ev(rel)
        if rel.endswith("knob_V1_K3.txt"):
            return t.replace("every arm PASSES", "1 arm(s) FAIL")
        if rel.endswith("cmp_W3_V3.txt"):
            return t.replace("every out and dump EQUAL", "1 dump DIFFERS")
        return t
    got = check_recorded(planted)
    assert got[0].startswith("logs/defer/wine/cmp_W3_V3.txt: ends") and \
        got[1] == "logs/defer/knobs/knob_V1_K3.txt: lacks 'every arm PASSES'" and len(got) == 2, got


# the evidence files the checks above read: each must be under the folder's MD5SUMS
EVIDENCE_READ = (RUNS_LOG, "logs/defer/wine/cmp_W3_V2.txt",
                 "logs/defer/wine/cmp_W3_V3.txt", "logs/defer/wine/cmp_W3t_V2t.txt", "logs/defer/wine/cmp_W3t_V3t.txt",
                 "logs/defer/wine/armref_negctl_R1_V2flat.txt", "logs/defer/knobs/knob_V1_K1.txt",
                 "logs/defer/knobs/knob_V1_K2.txt", "logs/defer/knobs/knob_V1_K3.txt",
                 "logs/defer/knobs/knob_negctl_V1_K1_whiteids.txt", "logs/defer/knobs/knob_negctl_V1_K2_wdepthid.txt",
                 "logs/repair/build/mesa_build_171734cf.log.gz", "logs/defer/build/imports_release_check.txt")


def check_md5sums(text, root, reads=EVIDENCE_READ):
    """every file MD5SUMS lists is there with that md5, no DLL is listed, and every file in `reads` is listed"""
    p, listed = [], {}
    for ln in text.splitlines():
        md5, rel = ln.split(None, 1)
        rel = rel.lstrip("*")
        listed[rel] = md5
        f = Path(root) / rel
        if not f.is_file():
            p.append(f"{rel}: listed and absent")
        elif hashlib.md5(f.read_bytes()).hexdigest() != md5:
            p.append(f"{rel}: its md5 is not the listed one")
        if rel.lower().endswith(".dll"):
            p.append(f"{rel}: a DLL is listed (DLLs are never committed)")
    p += [f"{r}: read by this file and not under MD5SUMS" for r in reads if r not in listed]
    return p


def test_the_evidence_folder_holds_what_its_md5sums_say():
    t = _ev("MD5SUMS")
    assert check_md5sums(t, EVID) == []
    # the check can fail: one listed md5 changed, and one file this test reads left off the list
    ln0 = t.splitlines()[0]
    flip = ("0" if ln0[0] != "0" else "1") + ln0[1:]
    assert check_md5sums("\n".join([flip] + t.splitlines()[1:]), EVID)[0].endswith("its md5 is not the listed one")
    drop = "\n".join(ln for ln in t.splitlines() if not ln.endswith("  " + EVIDENCE_READ[1]))
    assert check_md5sums(drop, EVID) == [f"{EVIDENCE_READ[1]}: read by this file and not under MD5SUMS"]


# -------------------------------------------------------------------------------- the planted faults
# Each is a copy of the pin's sources with one fault; the check that guards against it must name it.

SRC_MUTANTS = {
    "unreviewed_paren_call": ("fxdd.c", "   fxdf_read_switches();\n", "   fxdf_read_switches();\n   (grFlush)();\n",
                              check_source_calls, "(grFlush)(...) in fxDDInitFxMesaContext"),
    "ungated_import": ("fxdd.c", "   fxdf_read_switches();\n",
                       "   fxdf_read_switches();\n   grSstOrigin(GR_ORIGIN_UPPER_LEFT);\n",
                       check_source_calls, "grSstOrigin() in fxDDInitFxMesaContext - not a function fxdefer.h gates"),
    "paren_in_a_macro": ("fxtris.c", "#define RENDER_TRI( v0, v1, v2 )  \\\n   grDrawTriangle( VERT(v0)",
                         "#define RENDER_TRI( v0, v1, v2 )  \\\n   (grDrawTriangle)( VERT(v0)",
                         check_source_calls, "(grDrawTriangle)(...) in the macro RENDER_TRI"),
    "ungated_in_a_macro": ("fxtris.c", "   grDrawLine( VERT(v0), VERT(v1) )\n",
                           "   grDrawLine( VERT(v0), VERT(v1) ), grSstOrigin(0)\n",
                           check_source_calls, "grSstOrigin() in the macro RENDER_LINE - not a function fxdefer.h gates"),
    "undef_a_gate": ("fxdd.c", '#include "fxdrv.h"\n', '#include "fxdrv.h"\n#undef grDepthMask\n',
                     check_source_calls, "#undef grDepthMask - takes a name away from the gate"),
    "glide_address": ("fxdd.c", "   fxdf_read_switches();\n",
                      "   fxdf_read_switches();\n   { void *q = (void *) grFlush; (void) q; }\n",
                      check_source_calls, "grFlush as a value in fxDDInitFxMesaContext"),
    "unhooked_pointer": ("fxtris.c", "   FXDF_HOOK(grBufferClearExt);\n", "", check_members,
                         "fxdf_hook_ext hooks"),
    "table_write": ("fxdd.c", "   fxdf_read_switches();\n",
                    "   fxdf_read_switches();\n   fxMesa->Glide.grBufferClearExt = NULL;\n",
                    check_members, "writes the Glide table's grBufferClearExt outside"),
    "hook_before_fill": ("fxglidew.c", "   fxdf_hook_ext(&config->Glide);\n", "", check_members,
                         "fxglidew.c calls ['tdfx_hook_glide']"),
    "pointer_without_gate": ("fxtexman.c", "   FXDF_GATE(FXDF_K_TEXDL);\n", "", check_pointers,
                             "row() in fxTMReloadSubRect with no FXDF_GATE(FXDF_K_TEXDL) before it"),
    "address_passed_on": ("fxdd.c", "   fxdf_read_switches();\n",
                          "   fxdf_read_switches();\n   (void) fxDDQueryProc((void *) grGetProcAddress(\"grFooExt\"));\n",
                          check_pointers, "a Glide address from grGetProcAddress in fxDDInitFxMesaContext that no "
                                          "variable holds"),
    "new_pointer": ("fxdd.c", "   fxdf_read_switches();\n",
                    "   fxdf_read_switches();\n   { GrProc pp = grGetProcAddress(\"grFooExt\"); (void) pp; }\n",
                    check_pointers, "pp holds a Glide address and is not reviewed"),
    "defer_on_by_default": ("fxtris.c", "fxdf_budget = (e && *e) ? atoi(e) : 0;",
                            "fxdf_budget = (e && *e) ? atoi(e) : 940;", check_switches, "fxdf_read_switches lost"),
    "knob_any_value": ("fxtris.c", "fxdf_white = (e && e[0] == '1' && e[1] == 0);", "fxdf_white = (e && *e);",
                       check_switches, "fxdf_read_switches lost"),
    "switch_from_the_registry": ("fxdd.c", "   fxdf_read_switches();\n",
                                 "   fxdf_read_switches();\n   RegQueryValueExA(0, \"RETROGL_DEFER\", 0, 0, 0, 0);\n",
                                 check_switches, "RegQueryValueExA() in fxDDInitFxMesaContext"),
    "wdepth_elsewhere": ("fxdd.c", "   fxdf_read_switches();\n",
                         "   fxdf_read_switches();\n   if (fxdf_wdepth) grDepthMask(FXFALSE);\n",
                         check_knob_scope, "RETROGL_TEST_WDEPTH's use in fxDDInitFxMesaContext is not"),
    "knob_in_a_macro": ("fxtris.c", "#define FXDF_MAXBUDGET 16384\n",
                        "#define FXDF_MAXBUDGET 16384\n#define FXDF_PLANTED (fxdf_wdepth ? 1 : 0)\n",
                        check_knob_scope, "fxdf_wdepth read in a macro: #define FXDF_PLANTED"),
    "white_on_fog": ("fxdefer.h",
                     "#define grFogColorValue(...)             (FXDF_GATE(FXDF_K_STATE), grFogColorValue(__VA_ARGS__))",
                     "#define grFogColorValue(c) (FXDF_GATE(FXDF_K_STATE), grFogColorValue(fxdf_wc(c)))",
                     check_knob_scope, "TEST_WHITE rewrites the classic calls"),
    "gate_missing_a_name": ("fxdefer.h",
                            "#define grLfbLock(...)                   (FXDF_GATE(FXDF_K_LFB), grLfbLock(__VA_ARGS__))\n",
                            "", check_gate, "missing ['grLfbLock']"),
    "gate_after_the_call": ("fxdefer.h",
                            "#define grBufferSwap(...)                (FXDF_GATE(FXDF_K_SWAP), grBufferSwap(__VA_ARGS__))",
                            "#define grBufferSwap(...)                (grBufferSwap(__VA_ARGS__), FXDF_GATE(FXDF_K_SWAP))",
                            check_gate, "grBufferSwap: the gate counts it as None"),
    "make_outside_flushing": ("fxtris.c", "   fxdf_flushing = 1;\n   if (c->tri)",
                              "   if (c->tri)", check_paren_calls, "fxdf_make: a bare call at body offset"),
    "shadow_before_undef": ("fxsetup.c", "#undef grColorCombine\n", "", check_shadow,
                            "fxsetup.c #undefs"),
    "fxdefer_not_included": ("fxg.h", '#include "fxdefer.h"\n', "", check_fxg_h, "does not end in"),
    "glflush_hook_gone": ("fxdd.c", "   ctx->Driver.Flush = fxDDFlush;", "   ctx->Driver.Flush = NULL;",
                          check_glflush, "Driver.Flush is set to ['NULL']"),
    "glflush_calls_glide": ("fxdd.c", "      fxdf_flush_site(FXDF_K_FLUSH);\n}",
                            "      fxdf_flush_site(FXDF_K_FLUSH);\n   grFlush();\n}",
                            check_glflush, "fxDDFlush calls Glide: ['grFlush']"),
}
PP_MUTANTS = {
    "pp_undef_a_gate": ({"fxdd.c": ('#include "fxdrv.h"\n', '#include "fxdrv.h"\n#undef grDepthMask\n')},
                        "('fxdd.c', 'fxDDClear_impl', 'grDepthMask')"),
    "pp_no_gate_header": ({"fxg.h": ('#include "fxdefer.h"\n', "")}, "the bare calls are not the reviewed list"),
    "pp_unhooked_member": ({"fxdd.c": ("   fxdf_read_switches();\n",
                                       "   fxdf_read_switches();\n   fxMesa->Glide.grFooExt(0);\n")},
                           "Glide.grFooExt() - a table pointer fxdf_hook_ext does not wrap"),
    "pp_template_bare": ({"fxtris.c": ("#define IND (0)\n#define TAG(x) x\n",
                                       "#define IND (0)\n#undef grDrawTriangle\n#define TAG(x) x\n")},
                         "t_dd_tritmp.h"),
}


def _src_mutant(name):
    f, old, new, check, want = SRC_MUTANTS[name]
    srcs = _edit(_srcs(PIN), f, old, new)
    args = (srcs, _compiled(PIN)) if check in (check_source_calls, check_pointers, check_switches) else (srcs,)
    return check(*args), want


@pytest.mark.parametrize("name", sorted(SRC_MUTANTS))
def test_each_source_check_reports_its_planted_fault(name):
    f, old, new, check, want = SRC_MUTANTS[name]
    args = (_srcs(PIN), _compiled(PIN)) if check in (check_source_calls, check_pointers, check_switches) \
        else (_srcs(PIN),)
    assert check(*args) == []                         # the pin passes the same check
    got, want = _src_mutant(name)
    assert got and any(want in x for x in got), (name, got)


@pytest.mark.parametrize("name", sorted(PP_MUTANTS))
def test_the_preprocessed_scan_reports_its_planted_fault(work, pp_census, name):
    edits, want = PP_MUTANTS[name]
    tree = _mutant(work, name, edits)
    p, _ = check_preprocessed(tree, _compiled(PIN), pp_census[1])
    assert p and any(want in x for x in p), (name, p[:5])


# -------------------------------------------------------------------------------------------------- main

def main(outdir):
    """the scan at the pin and at 15a6742, the reviewed list and every planted fault's verdict"""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    lines = []
    w = lines.append
    w(f"clone {_clone()}")
    w(f"pin {PIN}  base {INT}")
    w(f"compiled ({len(_compiled(PIN))}): {' '.join(_compiled(PIN))}")
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as wk:
        for nm, chk in (("gate", lambda r: check_gate(_srcs(r))), ("fxg.h", lambda r: check_fxg_h(_srcs(r))),
                        ("source calls", lambda r: check_source_calls(_srcs(r), _compiled(r))),
                        ("shadow", lambda r: check_shadow(_srcs(r))),
                        ("paren calls", lambda r: check_paren_calls(_srcs(r))),
                        ("members", lambda r: check_members(_srcs(r))),
                        ("pointers", lambda r: check_pointers(_srcs(r), _compiled(r))),
                        ("switches", lambda r: check_switches(_srcs(r), _compiled(r))),
                        ("knob scope", lambda r: check_knob_scope(_srcs(r))),
                        ("glflush", lambda r: check_glflush(_srcs(r)))):
            for tag, ref in (("pin", PIN), ("base", INT)):
                p = chk(ref)
                w(f"CHECK {nm} at {tag}: {'ok' if not p else str(len(p)) + ' problem(s)'}")
                for x in p[:8]:
                    w(f"    {x}")
        if MGCC:
            bp, base = check_preprocessed(_tree(wk, INT), _compiled(INT))
            pp, pin = check_preprocessed(_tree(wk, PIN), _compiled(PIN), base)
            for tag, c, p in (("base", base, bp), ("pin", pin, pp)):
                w(f"PREPROCESSED at {tag}: {'ok' if not p else str(len(p)) + ' problem(s)'}")
                for x in p[:6]:
                    w(f"    {x[:300]}")
                for k, v in sorted((k, v) for k, v in c.items() if len(k) == 2):
                    w(f"    {k[0]:48s} {k[1]:12s} {v}")
            w("REVIEWED bare calls (file, function, name): count - reason")
            for k, (c, why) in sorted(REVIEWED_BARE.items()):
                w(f"    {k}: {c} - {why}")
            w("REVIEWED pointers (file, variable): called in - callees - gate - reason")
            for k, v in sorted(REVIEWED_POINTERS.items()):
                w(f"    {k}: {v}")
            for name, (edits, want) in sorted(PP_MUTANTS.items()):
                p, _ = check_preprocessed(_mutant(wk, name, edits), _compiled(PIN), base)
                hit = any(want in x for x in p)
                w(f"MUTANT {name} (check_preprocessed): {'CAUGHT' if hit else 'MISSED'} - {len(p)} problem(s): "
                  f"{(next((x for x in p if want in x), p[0] if p else ''))[:240]}")
        else:
            w("PREPROCESSED: no i686-w64-mingw32-gcc - NOT RUN")
        for name in sorted(SRC_MUTANTS):
            got, want = _src_mutant(name)
            hit = any(want in x for x in got)
            w(f"MUTANT {name} ({SRC_MUTANTS[name][3].__name__}): {'CAUGHT' if hit else 'MISSED'} - "
              f"{(next((x for x in got if want in x), got[0] if got else ''))[:240]}")
    (out / "icd_defer_source.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if not any(" MISSED " in ln or ": MISSED" in ln for ln in lines) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
