"""voodoo-cleanroom ICD 0.1.105 candidate: RETROGL_COMPACT2 (fork voidsstr/retro3dfx-gl, branch
retro3dfx-0105-compact2: a3ae636 + e4ab146 sources, 472d311 build tag and 75bdf70 counters, on
retro3dfx-0104 372aa8a; src/mesa/tnl/t_array_api.c, the switch read in fxsetup.c
fxDoom3ReadSwitches and logged by fxapi.c; clean-room lane, 2026-12-22).

tests/python/test_icd_compact2_real_mesa.py runs the TRUE compaction code - 0.1.104's, the
candidate's and the candidate with RETROGL_COMPACT2=0 - over ~92,000 draws and finds every call
they hand Mesa identical. This file ties that to the source and to the code the ICD runs:

* the four commits change what they say and nothing else: a3ae636 t_array_api.c, fxsetup.c,
  fxapi.c and fxdrv.h; e4ab146 only marks tnlc_prefetch always-inline; 472d311 only the build tag;
  75bdf70 only grows tnl_compact2_n to five (a draw the one pass numbered that Mesa's range path
  or a REBASE then drew - the numbering thrown away - and its indices), counts them in those two
  places under `if (numbered)`, and prints them in the totals line, whose conversions match its
  arguments;
* RETROGL_COMPACT2=0 runs 0.1.104's code: with the inserted block cut and the _0104 name undone,
  t_array_api.c is 0.1.104's token for token, and the dispatcher sends 0 there and anything else
  (-1 included: a driver that never reads the switch) to the candidate;
* fxDoom3ReadSwitches (behind its read-once guard) reads RETROGL_COMPACT2 with fxdm_onoff - on
  unless 0 or an off word; fxdoom3.h is the pin tests/native/test_icd_doom3.c proves that on -
  into tnl_compact2_mode, which nothing else assigns; fxapi.c logs it and the compact2 totals with
  externs of the definitions' types;
* the candidate saves and puts back only the ENABLED arrays, which is the same as 0.1.104's
  all-15 save only if nothing a draw runs writes a client array: the functions that write one (or
  copy into the whole of ctx->Array) are pinned - GL entry points and context initialisers, plus
  t_array_api.c's own guard and compaction - and no draw-path file (tnl/, array_cache/, drivers/,
  swrast*, math/) names one of those entry points; the draw functions take the position array as
  const; api_arrayelt.c never writes through the pointers it keeps; no array decays to a pointer
  (an address is found bare or parenthesised - &(ctx->Array.Vertex), f(&(ctx->Array)) - and the
  patterns are checked against both spellings first);
* THE CODE MINGW BUILDS WITH THE ICD's FLAGS (-O2 -ffast-math -march=pentium3 -mtune=pentium4
  -mfpmath=sse): it compiles without a warning, the gather prefetches with prefetcht0/prefetchnta
  only (SSE1; GCC 13 deleted every call to tnlc_prefetch until e4ab146 - its first build had none),
  and nothing in t_array_api.o is an SSE2 instruction (.124's Athlon XP has SSE1 and 3DNow! only);
  the SSE2 classifier is checked against known instructions first;
* the candidate DLL (aef9f5ec, built from 75bdf70), when its evidence folder holds it: its
  t_array_api code is that object's byte for byte (relocated fields aside), its imports are
  0.1.104's DLL's, it carries the build tag, the switch's name and the five-count totals line,
  and the folder's MD5SUMS name what it holds.

All source checks read the commits from any fork clone that has them (worktrees share one object
store) and SKIP loudly when none does; the mingw checks SKIP loudly without i686-w64-mingw32-gcc,
objdump and nm, the DLL checks without the DLL.
"""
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
API = "src/mesa/tnl/t_array_api.c"
GLIDE = "src/mesa/drivers/glide"
BASE = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"      # retro3dfx-0104: ICD 0.1.104's build tag
SRC1 = "a3ae636e74a5a33b8e4fddba998a76a4e3897dbf"      # the candidate
SRC2 = "e4ab146d1929793c0906575c034f121632ccc8c7"      # its prefetch kept (always-inline)
STAMP = "472d31128b6441baf95fd056e53ce7bbd75ab684"     # its build tag
CNT = "75bdf70ad3eecc18ba99825c391d8da734dab5c4"       # tnl_compact2_n[3]/[4]: the DLL's source
BRANCH = "retro3dfx-0105-compact2"
EVID = CR / "vcr-kmd/evidence/perf_1221/icd0105_compact2"
DLL = EVID / "opengl32_retail_v0.1.105-compact2_aef9f5ec.dll"
DLL104 = CR / "vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll"
# build-mesafx-retail.sh's make compiles t_array_api.c with these
ICD_CFLAGS = ["-Wall", "-O2", "-ffast-math", "-march=pentium3", "-mtune=pentium4", "-mfpmath=sse",
              "-DNDEBUG", "-DBUILD_GL32", "-D_OPENGL32_", "-DFX", "-DUSE_X86_ASM", "-DUSE_MMX_ASM",
              "-DUSE_SSE_ASM", "-DUSE_3DNOW_ASM"]
EXPORT = ("include", "src/mesa/main", "src/mesa/glapi", "src/mesa/math", "src/mesa/tnl",
          "src/mesa/array_cache")
GIT = shutil.which("git")
MINGW = shutil.which("i686-w64-mingw32-gcc")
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
    return out


@functools.lru_cache(maxsize=None)
def _clone():
    if GIT is None:
        return None
    for c in _clones():
        if all(fss.has_ref(c, r) for r in (BASE, SRC1, SRC2, STAMP, CNT)):
            return c
    return None


def _need():
    c = _clone()
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{BASE[:8]}, {SRC1[:8]}, {SRC2[:8]}, {STAMP[:8]} and {CNT[:8]} - the "
                    "ICD 0.1.105 "
                    "RETROGL_COMPACT2 source checks did NOT run")
    return c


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


def _block_end(text, brace):
    """The index just past the } that closes the { at `brace` (comments already stripped)."""
    depth = 0
    for i in range(brace, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    raise AssertionError("unbalanced braces")


def _function(text, name):
    """A top-level function's definition, from its name at the start of a line to its }."""
    m = re.search(r"^" + re.escape(name) + r"\s*\([^;{]*\)\s*\{", text, re.M)
    assert m, f"no definition of {name}"
    return text[m.start():_block_end(text, m.end() - 1)]


def test_the_commits_change_what_they_say_and_nothing_else():
    c = _need()
    assert (_parent(c, SRC1), _parent(c, SRC2), _parent(c, STAMP), _parent(c, CNT)) == (
        BASE, SRC1, SRC2, STAMP)
    assert _changed(c, BASE, SRC1) == {API, f"{GLIDE}/fxsetup.c", f"{GLIDE}/fxapi.c",
                                       f"{GLIDE}/fxdrv.h"}
    assert _changed(c, SRC1, SRC2) == {API}
    assert _changed(c, SRC2, STAMP) == {f"{GLIDE}/fxdd.c"}
    assert _changed(c, STAMP, CNT) == {API, f"{GLIDE}/fxapi.c"}
    # e4ab146: tnlc_prefetch always inlined (GCC; an empty macro elsewhere), nothing else
    a, b = strip_comments(_src(SRC1, API)), strip_comments(_src(SRC2, API))
    assert re.findall(r"^#define TNLC_ALWAYS_INLINE\b.*$", b, re.M) == [
        "#define TNLC_ALWAYS_INLINE __inline__ __attribute__((always_inline))",
        "#define TNLC_ALWAYS_INLINE"]
    gnu = b[b.index("#if defined(__GNUC__)\n#define TNLC_PREFETCH"):]
    assert gnu.index("__attribute__((always_inline))") < gnu.index("#else") < gnu.index(
        "#define TNLC_ALWAYS_INLINE\n") < gnu.index("#endif")
    assert re.search(r"^static TNLC_ALWAYS_INLINE void\ntnlc_prefetch\(", b, re.M)
    b2 = re.sub(r"^#define TNLC_ALWAYS_INLINE\b.*\n", "", b, flags=re.M)
    b2 = b2.replace("static TNLC_ALWAYS_INLINE void\ntnlc_prefetch(", "static void\ntnlc_prefetch(")
    assert _norm(b2) == _norm(a), "e4ab146 changed more than tnlc_prefetch's inlining"
    # 472d311: the one line the build script refreshes
    rc, d = _git(c, "diff", "-U0", SRC2, STAMP, "--", f"{GLIDE}/fxdd.c")
    lines = [ln for ln in d.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
    assert lines == ['-static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.104]";',
                     '+static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.105-compact2]";']
    # 75bdf70: tnl_compact2_n grows from three to five, one guarded count of a thrown numbering
    # on Mesa's range path and one in a REBASE, and the totals line prints them - nothing else
    a, b = _norm(strip_comments(_src(STAMP, API))), _norm(strip_comments(_src(CNT, API)))
    block = "if (numbered) { tnl_compact2_n[3]++; tnl_compact2_n[4] += n; } "
    assert b.count(block) == 2 and b.count("unsigned long long tnl_compact2_n[5];") == 1
    assert ("tnl_compact_n[0]++; " + block + "_tnl_draw_range_elements(ctx, mode, maxv + 1, "
            "count, (GLuint *) ind, &ctx->Array.Vertex, 0, NULL);") in b
    assert ("tnl_compact_range += range; " + block + "_tnl_draw_range_elements(ctx, mode, range, "
            "count, elts, &saved[0], minv, NULL);") in b
    assert b.replace(block, "").replace("unsigned long long tnl_compact2_n[5];",
                                        "unsigned long long tnl_compact2_n[3];") == a, \
        "75bdf70 changed more of t_array_api.c than the counters"
    a = _norm(strip_comments(_src(STAMP, f"{GLIDE}/fxapi.c")))
    b = _norm(strip_comments(_src(CNT, f"{GLIDE}/fxapi.c")))
    old = ('"pass(es) ran again after the map grew", (double) tnl_compact2_n[0], '
           '(double) tnl_compact2_n[1], (double) tnl_compact2_n[2]);')
    new = ('"pass(es) ran again after the map grew; %.0f draw(s) numbered by the one " "pass '
           'then went to Mesa\'s range path or a rebase (%.0f indices numbered " "for nothing)", '
           '(double) tnl_compact2_n[0], (double) tnl_compact2_n[1], (double) tnl_compact2_n[2], '
           '(double) tnl_compact2_n[3], (double) tnl_compact2_n[4]);')
    assert b.count(new) == 1 and b.count("extern unsigned long long tnl_compact2_n[5];") == 1
    assert b.replace(new, old).replace("extern unsigned long long tnl_compact2_n[5];",
                                       "extern unsigned long long tnl_compact2_n[3];") == a, \
        "75bdf70 changed more of fxapi.c than the totals line"


def test_retrogl_compact2_0_runs_0_1_104s_code():
    base = strip_comments(_src(BASE, API))
    cand = strip_comments(_src(CNT, API))
    start = cand.index("int tnl_compact2_mode = -1;")
    disp = cand.index("\ntnl_compact_drawelements(GLcontext *ctx", start) + 1
    head = cand.rindex("static GLboolean", start, disp)
    end = _block_end(cand, cand.index("{", disp))
    assert _norm(cand[head:end]) == _norm(
        "static GLboolean tnl_compact_drawelements(GLcontext *ctx, GLenum mode, GLsizei count, "
        "const GLuint *ind) { if (tnl_compact2_mode == 0) return "
        "tnl_compact_drawelements_0104(ctx, mode, count, ind); return "
        "tnl_compact2_drawelements(ctx, mode, count, ind); }"), "the dispatcher changed"
    rest = cand[:start] + cand[end:]
    assert "compact2" not in rest
    assert rest.count("tnl_compact_drawelements_0104(") == 1        # its definition only
    rest = rest.replace("tnl_compact_drawelements_0104(", "tnl_compact_drawelements(")
    assert _norm(rest) == _norm(base), (
        "outside the inserted block, t_array_api.c is not 0.1.104's code token for token")


def test_the_switch_is_read_once_logged_and_assigned_nowhere_else():
    c = _need()
    setup = strip_comments(_src(CNT, f"{GLIDE}/fxsetup.c"))
    rd = _function(setup, "fxDoom3ReadSwitches")
    guard = rd.index("if (fxem_mode_cur >= 0)\n      return;")
    tnlc = rd.index('tnl_compact_mode = fxdm_onoff(getenv("RETROGL_TNL_COMPACT"), &fxtnlc_known);')
    read = rd.index('tnl_compact2_mode = fxdm_onoff(getenv("RETROGL_COMPACT2"), &fxtnlc2_known);')
    assert guard < tnlc < read
    assert rd.count("RETROGL_COMPACT2") == 1 and "extern int tnl_compact2_mode;" in rd
    assert re.search(r"^int fxtnlc2_known = 1;", setup, re.M)
    assert "extern int fxtnlc2_known;" in strip_comments(_src(CNT, f"{GLIDE}/fxdrv.h"))
    d3 = _src(CNT, f"{GLIDE}/fxdoom3.h")
    assert re.search(r"^#define FXDM_OFF\s+0\b", d3, re.M), "off is not 0: the dispatcher's test"
    assert d3 == (NATIVE / "fxdoom3_pin.h").read_text(encoding="latin-1"), (
        "fxdoom3.h (fxdm_onoff) is not the pin tests/native/test_icd_doom3.c proves")
    api = strip_comments(_src(CNT, API))
    assert re.search(r"^int tnl_compact2_mode = -1;", api, re.M)
    assert re.search(r"^unsigned long long tnl_compact2_n\[5\];", api, re.M)
    # the code that names tnl_compact2_mode (comments aside), and every assignment to it: the
    # definition and the read
    rc, out = _git(c, "grep", "-l", "-F", "tnl_compact2_mode", CNT, "--", "src")
    files = [ln.split(":", 1)[1] for ln in out.splitlines() if ln]
    code = {f: strip_comments(_src(CNT, f)) for f in files}
    code = {f: t for f, t in code.items() if re.search(r"\btnl_compact2_mode\b", t)}
    assert sorted(code) == sorted([f"{GLIDE}/fxapi.c", f"{GLIDE}/fxsetup.c", API])
    writes = sorted(f for f, t in code.items()
                    for _ in re.finditer(r"\btnl_compact2_mode\s*([-+*/|&^]?=(?!=)|\+\+|--)", t))
    assert writes == sorted([API, f"{GLIDE}/fxsetup.c"])
    fxapi = strip_comments(_src(CNT, f"{GLIDE}/fxapi.c"))
    create = _function(fxapi, "fxMesaCreateContext")
    destroy = _function(fxapi, "fxMesaDestroyContext")
    assert '"compact2: RETROGL_COMPACT2=%d%s (tnl/t_array_api.c) - %s", tnl_compact2_mode != 0,' \
        in create
    assert "extern int tnl_compact_mode, tnl_compact2_mode;" in create
    assert '"compact2 totals: RETROGL_COMPACT2=1' in destroy
    assert "extern unsigned long long tnl_compact2_n[5];" in destroy
    assert "if (tnl_compact_mode > 0 && tnl_compact2_mode != 0)" in destroy
    # the totals line: one conversion per argument, each counter once, in order; every index
    # into tnl_compact2_n anywhere is inside its five
    call = destroy[destroy.index('rgl_log("compact2 totals:'):]
    call = call[:call.index(");") + 2]
    fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', call))
    convs = re.findall(r"%[-+ #0]*\d*(?:\.\d+)?[a-zA-Z]", fmt.replace("%%", ""))
    args = re.findall(r"\(double\) tnl_compact2_n\[(\d)\]", call)
    assert convs == ["%.0f"] * 5 and args == ["0", "1", "2", "3", "4"], (convs, args)
    for f, t in (("api", api), ("fxapi", fxapi)):
        t = re.sub(r"\bunsigned long long tnl_compact2_n\[5\];", "", t)   # the declarations
        idx = {int(i) for i in re.findall(r"\btnl_compact2_n\[(\d+)\]", t)}
        assert idx == {0, 1, 2, 3, 4}, (f, sorted(idx))
    # [3]/[4]: counted twice each, only where the pass numbered
    assert api.count("tnl_compact2_n[3]++;") == 2 and api.count("tnl_compact2_n[4] += n;") == 2
    assert len(re.findall(r"if \(numbered\) \{\s*tnl_compact2_n\[3\]\+\+;\s*"
                          r"tnl_compact2_n\[4\] \+= n;\s*\}", api)) == 2


# ---- nothing a draw runs writes a client array ------------------------------------------------

ARR = r"(?:Vertex|Normal|Color|SecondaryColor|FogCoord|Index|EdgeFlag|TexCoord|VertexAttrib)"
ASSIGN = re.compile(r"\bArray\." + ARR + r"\b(?:\[[^]]*\])?(?:\.[A-Za-z_]+)?\s*"
                    r"(?:[-+*/|&^]?=(?!=)|\+\+|--)")
# an address may be written &(ctx->Array.X) or f(&(ctx->Array)): the parenthesis is optional
ADDRESS = re.compile(r"(?<![&\w)\]])&\s*\(?\s*(?:ctx->|\(ctx\)->|[A-Za-z_]+->)Array\."
                     + ARR + r"\b")
WHOLE = re.compile(r"(?<![&\w)\]])&\s*\(?\s*(?:ctx->|\(ctx\)->|[A-Za-z_]+->)Array\b(?!\.)")
DECAY = re.compile(r"\bArray\.(?:TexCoord|VertexAttrib)\b(?!\s*\[)")
# file -> the functions that write a client array of ctx->Array, take one's address, or copy the
# whole struct, at the candidate. Outside t_array_api.c: GL entry points and context set-up
# (and _ae_update_state, which keeps the addresses and only reads through them).
TOUCHERS = {
    "main/api_arrayelt.c": {"_ae_update_state"},
    "main/attrib.c": {"_mesa_PushClientAttrib", "_mesa_PopClientAttrib"},
    "main/bufferobj.c": {"_mesa_init_buffer_objects", "_mesa_DeleteBuffersARB"},
    "main/enable.c": {"client_state"},
    "main/varray.c": {"_mesa_init_varray", "_mesa_VertexPointer", "_mesa_NormalPointer",
                      "_mesa_ColorPointer", "_mesa_SecondaryColorPointerEXT",
                      "_mesa_FogCoordPointerEXT", "_mesa_IndexPointer", "_mesa_TexCoordPointer",
                      "_mesa_EdgeFlagPointer", "_mesa_VertexAttribPointerNV",
                      "_mesa_VertexAttribPointerARB"},
    "shader/arbprogram.c": {"_mesa_EnableVertexAttribArrayARB",
                            "_mesa_DisableVertexAttribArrayARB"},
    "tnl/t_array_api.c": {"_tnl_DrawArrays", "_tnl_DrawElements", "_tnl_DrawRangeElements",
                          "tnlv_arrays", "tnlc_arrays", "tnl_compact_drawelements_0104",
                          "tnl_compact2_drawelements"},
}
# the entry points among them, and the only files that name one: their own, the context's
# set-up, the dispatch tables (state.c, dlist.c) and glInterleavedArrays (varray.c)
ENTRY = sorted(set().union(*(v for k, v in TOUCHERS.items()
                             if k not in ("main/api_arrayelt.c", "tnl/t_array_api.c")))
               | {"_mesa_EnableClientState", "_mesa_DisableClientState",
                  "_mesa_InterleavedArrays"})
NAMERS = {"main/attrib.c", "main/attrib.h", "main/bufferobj.c", "main/bufferobj.h",
          "main/context.c", "main/dlist.c", "main/enable.c", "main/enable.h", "main/state.c",
          "main/varray.c", "main/varray.h", "shader/arbprogram.c", "shader/arbprogram.h"}


def test_the_patterns_find_every_spelling_of_an_address():
    """ADDRESS/WHOLE must see a parenthesised address as well as a bare one, and no logical &&
    or a field read"""
    addr = ["p = &ctx->Array.Vertex;", "p = &(ctx->Array.Vertex);", "f(& ( ctx->Array.Normal ));",
            "p = &((ctx)->Array.TexCoord[0]);", "p = &ctx->Array.VertexAttrib[i];",
            "p = &(c->Array.Color);", "p = &(ctx)->Array.Index;"]
    whole = ["f(&ctx->Array);", "f(&(ctx->Array));", "MEMCPY(&(ctx)->Array, a, n);",
             "MEMCPY( &( ctx->Array ), a, n);"]
    neither = ["if (a && ctx->Array.Vertex.Enabled)", "x = ctx->Array.Vertex.Ptr;",
               "if (a &&(ctx->Array.Vertex.Enabled))", "p = &ctx->Array.LockCount;",
               "y = ctx->Array;"]
    assert [t for t in addr if not ADDRESS.search(t)] == []
    assert [t for t in whole if not WHOLE.search(t)] == []
    assert [t for t in neither if ADDRESS.search(t) or WHOLE.search(t)] == []
    assert [t for t in addr if WHOLE.search(t)] == []          # an array's address is not the whole


@pytest.fixture(scope="module")
def trees(tmp_path_factory):
    c = _need()
    out = {}
    for ref in (BASE, CNT):
        d = fss.export_tree(c, ref, tmp_path_factory.mktemp("mesa") / ref[:8], ("src/mesa",))
        out[ref] = {str(p.relative_to(d / "src/mesa")): strip_comments(
            p.read_text(encoding="latin-1")) for p in sorted((d / "src/mesa").rglob("*"))
            if p.suffix in (".c", ".h")}
    return out


def _touchers(files):
    found = {}
    for f, text in files.items():
        if not f.endswith(".c"):
            continue
        cur, depth = None, 0
        for ln in text.splitlines():
            if depth == 0:
                m = re.match(r"^(?:[A-Za-z_][\w \t*]*?[\s*])?([A-Za-z_]\w*)\s*\(", ln)
                if m and not ln.rstrip().endswith(";"):
                    cur = m.group(1)
            if ASSIGN.search(ln) or ADDRESS.search(ln) or WHOLE.search(ln):
                found.setdefault(f, set()).add(cur if depth else None)
            depth += ln.count("{") - ln.count("}")
    return found


def test_nothing_a_draw_runs_writes_a_client_array(trees):
    cand, base = trees[CNT], trees[BASE]
    assert _touchers(cand) == TOUCHERS, "a function now writes (or takes) a client array"
    old = {k: set(v) for k, v in TOUCHERS.items()}
    old["tnl/t_array_api.c"] = (old["tnl/t_array_api.c"] - {"tnl_compact_drawelements_0104",
                                                            "tnl_compact2_drawelements"}
                                | {"tnl_compact_drawelements"})
    assert _touchers(base) == old, "0.1.104's set is not what the candidate was compared with"
    # direct assignments only in entry points and set-up (the t_array_api.c ones go through
    # pointers the guard and the compaction put back before the draw returns)
    for f, text in cand.items():
        if ASSIGN.search(text):
            assert f in ("main/bufferobj.c", "main/varray.c", "shader/arbprogram.c"), f
        assert not DECAY.search(text), f"{f}: a client-array table decays to a pointer"
    # no draw-path file names an entry point that writes one
    rx = re.compile(r"\b(?:" + "|".join(map(re.escape, ENTRY)) + r")\b")
    assert {f for f, text in cand.items() if rx.search(text)} == NAMERS
    # the draw functions read the position array through const pointers; api_arrayelt.c reads
    # through the ones it keeps
    api = cand["tnl/t_array_api.c"]
    assert re.search(r"^tnlr_arm\(GLcontext \*ctx, const struct gl_client_array \*pos,", api, re.M)
    assert re.search(r"^static void _tnl_draw_range_elements\( GLcontext \*ctx, GLenum mode,\s+"
                     r"GLuint max_index,\s+GLsizei index_count, GLuint \*indices,\s+"
                     r"const struct gl_client_array \*pos,", api, re.M)
    ae = cand["main/api_arrayelt.c"]
    assert len(re.findall(r"^\s*const struct gl_client_array \*array;", ae, re.M)) == 2
    assert not re.search(r"^\s*struct gl_client_array \*array;", ae, re.M)
    assert not re.search(r"\(\s*struct gl_client_array\s*\*\s*\)", ae), "a cast drops the const"
    assert not re.search(r"(?:->array|attribArray)\)*->\w+(?:\[[^]]*\])?\s*(?:[-+*/|&^]?=(?!=)|"
                         r"\+\+|--)", ae)
    # attrib.c copies INTO ctx->Array only in glPopClientAttrib
    pop = _function(cand["main/attrib.c"], "_mesa_PopClientAttrib")
    push = _function(cand["main/attrib.c"], "_mesa_PushClientAttrib")
    assert re.search(r"MEMCPY\(\s*&ctx->Array\s*,", pop)
    assert not re.search(r"MEMCPY\(\s*&ctx->Array\s*,", push)


# ---- what mingw builds ------------------------------------------------------------------------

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
            ("movsl", "%ds:(%esi),%es:(%edi)"), ("cmpsl", "%es:(%edi),%ds:(%esi)"),
            ("pfadd", "%mm1,%mm0"), ("femms", ""), ("prefetchw", "(%eax)")]
    assert [i for i in sse2 if not _sse2(*i)] == []
    assert [i for i in sse1 if _sse2(*i)] == []


def _disasm(path, extra=()):
    """{function: [(address, mnemonic, operands)]} from objdump -d (an object or the DLL)."""
    out = subprocess.run([MOBJDUMP, "-d", "--no-show-raw-insn", *extra, str(path)],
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


def _symbols(path, kinds="tT"):
    """{name: address} of the symbols nm lists with a type in `kinds` (text by default)."""
    out = subprocess.run([MNM, str(path)], capture_output=True, text=True, check=True).stdout
    return {p[2]: int(p[0], 16) for p in (ln.split() for ln in out.splitlines())
            if len(p) == 3 and p[1] in kinds}


def _text_relocs(obj):
    out = subprocess.run([MOBJDUMP, "-r", str(obj)], capture_output=True, text=True,
                         check=True).stdout
    rel, on = [], False
    for ln in out.splitlines():
        if ln.startswith("RELOCATION RECORDS FOR"):
            on = ln.strip() == "RELOCATION RECORDS FOR [.text]:"
            continue
        m = re.match(r"^([0-9a-f]{8})\s+(\S+)\s+(\S+)", ln)
        if on and m:
            rel.append((int(m.group(1), 16), m.group(2), m.group(3)))
    return rel


def _sections(path):
    hdr = subprocess.run([MOBJDUMP, "-h", str(path)], capture_output=True, text=True).stdout
    return {m.group(1): (int(m.group(2), 16), int(m.group(3), 16), int(m.group(4), 16))
            for m in re.finditer(r"^\s*\d+\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+[0-9a-f]+\s+"
                                 r"([0-9a-f]+)\s+2\*\*\d+", hdr, re.M)}   # name: (size, vma, off)


@pytest.fixture(scope="module")
def mingw_obj(tmp_path_factory):
    if not (MINGW and MOBJDUMP and MNM):
        pytest.skip("no i686-w64-mingw32-gcc/objdump/nm - the candidate was NOT compiled with the "
                    "ICD's compiler and flags, its prefetch and SSE2 checks did NOT run")
    c = _need()
    d = fss.export_tree(c, CNT, tmp_path_factory.mktemp("mingw") / CNT[:8], EXPORT)
    obj = d / "t_array_api.o"
    inc = [f"-I{d / p}" for p in ("include", "src/mesa", "src/mesa/main", "src/mesa/glapi",
                                  "src/mesa/math", "src/mesa/tnl")]
    r = subprocess.run([MINGW, *ICD_CFLAGS, *inc, "-c", str(d / API), "-o", str(obj)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    return obj, r.stderr


def test_mingw_builds_it_without_a_warning(mingw_obj):
    _, err = mingw_obj
    assert "warning" not in err, err[-3000:]


def test_the_gather_mingw_builds_prefetches_with_sse1_only(mingw_obj):
    obj, _ = mingw_obj
    funcs = _disasm(obj)
    gather = [k for k in funcs if k.startswith("_tnlc_gather2")]
    assert len(gather) == 1, sorted(funcs)
    pf = [mn for _, mn, _ in funcs[gather[0]] if mn.startswith("prefetch")]
    assert pf, ("the gather has no prefetch instruction: GCC dropped tnlc_prefetch (a3ae636's "
                "first build) - keep it inlined")
    assert set(pf) <= {"prefetcht0", "prefetchnta"}, pf
    assert len(pf) >= 2, pf                       # both call sites, each a line or two a vertex
    others = {k: [mn for _, mn, _ in v if mn.startswith("prefetch")] for k, v in funcs.items()
              if k != gather[0]}
    assert not any(others.values()), others


def test_nothing_mingw_builds_from_t_array_api_is_sse2(mingw_obj):
    obj, _ = mingw_obj
    funcs = _disasm(obj)
    for fn in ("_tnl_compact2_drawelements", "_tnl_compact_drawelements_0104", "_tnlc_put_back",
               "_tnlc_grow", "_tnlc_grow_map", "__tnl_DrawElements@16"):
        assert fn in funcs, (fn, sorted(funcs))
    bad = {k: [f"{mn} {ops}" for _, mn, ops in v if _sse2(mn, ops)] for k, v in funcs.items()}
    assert not any(bad.values()), {k: v for k, v in bad.items() if v}
    assert sum(len(v) for v in funcs.values()) > 2000      # the whole file was read


# ---- the DLL ----------------------------------------------------------------------------------

def _need_dll():
    if not DLL.exists():
        pytest.skip(f"{DLL} absent (it is never committed) - the candidate DLL was NOT checked")
    if not (MOBJDUMP and MNM):
        pytest.skip("no i686-w64-mingw32-objdump/nm - the candidate DLL was NOT checked")
    data = DLL.read_bytes()
    assert hashlib.md5(data).hexdigest()[:8] == "aef9f5ec", "not the candidate DLL"
    return data


def test_the_candidate_dll_is_that_code(mingw_obj):
    data = _need_dll()
    obj, _ = mingw_obj
    osec, dsec = _sections(obj), _sections(DLL)
    size, _, off = osec[".text"]
    mine = bytearray(obj.read_bytes()[off:off + size])
    osym, dsym = _symbols(obj), _symbols(DLL)
    anchor = "_tnl_compact2_drawelements"
    va = dsym[anchor] - osym[anchor]                  # where t_array_api.o's .text landed
    theirs = None
    for dsize, vma, doff in dsec.values():
        if vma <= va and va + size <= vma + dsize:
            theirs = bytearray(data[doff + va - vma:doff + va - vma + size])
    assert theirs is not None, "t_array_api.o's text is in no section of the DLL"
    rel = _text_relocs(obj)
    assert rel and {t for _, t, _ in rel} <= {"dir32", "DISP32"}, {t for _, t, _ in rel}
    for o, _, _ in rel:
        mine[o:o + 4] = theirs[o:o + 4] = b"\0\0\0\0"
    assert mine == theirs, "the DLL's t_array_api code is not what mingw builds from 75bdf70"
    out = subprocess.run([MNM, str(DLL)], capture_output=True, text=True, check=True).stdout
    every = {}                                        # the DLL's text symbols, statics repeated
    for p in (ln.split() for ln in out.splitlines()):
        if len(p) == 3 and p[1] in "tT":
            every.setdefault(p[2], set()).add(int(p[0], 16))
    moved = [fn for fn in osym if not fn.startswith(".") and va + osym[fn] not in every.get(fn, ())]
    assert not moved, f"functions of t_array_api.o not where its text landed in the DLL: {moved}"
    funcs = _disasm(DLL, (f"--start-address=0x{va:x}", f"--stop-address=0x{va + size:x}"))
    gather = [k for k in funcs if k.startswith("_tnlc_gather2")]
    assert len(gather) == 1 and any(mn == "prefetcht0" or mn == "prefetchnta"
                                    for _, mn, _ in funcs[gather[0]])
    assert not [i for v in funcs.values() for i in v if _sse2(i[1], i[2])]
    assert b"[voodoo-cleanroom 0.1.105-compact2]" in data and b"RETROGL_COMPACT2" in data
    assert (b"pass(es) ran again after the map grew; %.0f draw(s) numbered by the one pass then "
            b"went to Mesa's range path or a rebase (%.0f indices numbered for nothing)") in data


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
        pytest.skip("perf_1221/icd0105_compact2/MD5SUMS absent - NOT checked")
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
        pytest.skip("perf_1221/icd0105_compact2: no file MD5SUMS names is in this checkout "
                    "(the DLL lives on the dev host only) - NOT checked")
