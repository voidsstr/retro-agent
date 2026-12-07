"""Our h5 Glide's TLS64-GUARD (fork voidsstr/retro3dfx-glide 1ac2d04, branch
retro3dfx-tls64-guard, 2026-12-07) and build-stack.sh --h5-only.

initThreadStorage() (glide3x/h5/glide3/src/gthread.c) REPORTED a failed
TlsAlloc and a TLS index >= 64 through GrErrorCallback and then carried on.
The default callback exits on those, but our MesaFX ICD installs one that logs
and RETURNS (fxapi.c fxGlideErrorCallback), and then:

- TLS_OUT_OF_INDEXES: grGlideInit's own _grResetTriStats() writes through the
  NULL GC that TlsGetValue returns - in either build (objdump of the built
  grGlideInit: `call *TlsGetValue; movl $0x0,(%eax)`);
- an index >= 64 in the ASM triangle-setup build (glide3x_h5_x86.dll, GL_X86):
  xdrawtri.asm and xdraw3.asm read the GC as [fs:18h] + tlsOffset, and the TEB
  holds only 64 inline TlsSlots (slot 64+ is behind TlsExpansionSlots on
  2000/XP), so the first triangle would jump through garbage. The C build
  (glide3x_h5.dll) reads the GC with TlsGetValue and takes any index.

Both now withdraw every board (num_sst = 0, the honest failure Glide already
gives when it finds none) before tlsOffset is computed, and grGlideInit
returns before grSstSelect / _grResetTriStats. Never seen on .124 (h3
measured index 18); the guard is what makes the asm build safe to A/B in any
process. Checked here:

- the guard's source (both withdrawals, before the offset, index kept until
  DLL_PROCESS_DETACH, grGlideInit stops on it);
- the preprocessed initThreadStorage of each h5 variant: the asm build
  withdraws for both cases, the C build only for "no index" - and the
  pre-guard 0401004 source, when git has it, withdraws for neither (so the
  check tells them apart);
- an i686 -fsyntax-only compile of both edited files in both variants;
- build-stack.sh --h5-only stops after BOTH h5 variants and before the h3 lane.

Reads the fork clone under voodoo-cleanroom/build/ (gitignored; the main
tree's when this checkout has none). SKIPS loudly when it or the i686 cross
compiler is absent, and when that clone's HEAD predates TLS64-GUARD (the
branch is not merged there) - but FAILS when the history has the guard and
the source has lost it.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

CR = Path(__file__).resolve().parents[2] / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
TREE = next((p / "build/retro3dfx-glide/glide3x/h5" for p in (CR, MAIN_CR)
             if (p / "build/retro3dfx-glide/glide3x/h5").is_dir()), None)
CC = shutil.which("i686-w64-mingw32-gcc")
MARK = "[retro3dfx TLS64-GUARD]"
PRE_GUARD = "0401004"          # fork commit the guard sits on (= .124's glide3x 07c96fd9)

# glide3x/h5/glide3/src/Makefile.mingw CDEFS for a release h5 build, plus
# build-stack.sh's OPTFLAGS (same set as test_h5_glide_trace.py)
CDEFS = ("-D__WIN32__ -DFX_DLL_ENABLE -DHWC_ACCESS_DDRAW=1 -DHWC_EXT_INIT=1 -DGLIDE_ALT_TAB=1 "
         "-DBETA=1 -DHWC_MINIVDD_HACK=1 -DWIN40COMPAT=1 -DWINXP_ALT_TAB_FIX=1 "
         "-DWINXP_SAFER_ALT_TAB_FIX=1 -DNEED_MSGFILE_ASSIGN -UWINNT -DGLIDE3 -DGLIDE3_ALPHA "
         "-DGLIDE_HW_TRI_SETUP=1 -DGLIDE_INIT_HWC -DGLIDE_PACKED_RGB=0 "
         "-DGLIDE_PACKET3_TRI_SETUP=1 -DGLIDE_TRI_CULLING=1 -DUSE_PACKET_FIFO=1 "
         "-DGLIDE_CHECK_CONTEXT -DH3 -DFX_GLIDE_H5_CSIM=1 -DFX_GLIDE_NAPALM=1 "
         "-DGLIDE_PLUG -DGLIDE_SPLASH").split()
OPT = "-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse".split()
VARIANTS = {"c": ["-DGLIDE_USE_C_TRISETUP"],                              # glide3x_h5.dll
            "x86": ["-DGL_AMD3D", "-DGL_MMX", "-DGL_SSE", "-DGL_X86"]}    # glide3x_h5_x86.dll
EDITED = ("glide3/src/gthread.c", "glide3/src/diglide.c")
WITHDRAW = re.compile(r"_GlideRoot\.hwConfig\.num_sst\s*=\s*0\s*;")


def src(rel):
    if TREE is None:
        pytest.skip("retro3dfx-glide clone absent - TLS64-GUARD NOT checked (run build-stack.sh)")
    return (TREE / rel).read_text(encoding="latin-1")


def _need_guard():
    """Skip (loudly) only when this clone has never had the guard: neither its
    source nor its HEAD's history names TLS64-GUARD. History without the
    source is a REGRESSION, and the assertions that follow then fail."""
    if MARK in src("glide3/src/gthread.c"):
        return
    try:
        r = subprocess.run(["git", "-C", str(TREE), "log", "-1", "--format=%h",
                            "--grep=TLS64-GUARD", "HEAD"], capture_output=True, text=True)
        in_history = r.returncode == 0 and bool(r.stdout.strip())
    except OSError:
        in_history = False
    if not in_history:
        pytest.skip(f"{TREE.parent.parent} predates TLS64-GUARD (fork branch retro3dfx-tls64-guard "
                    "is not merged there) - the guard is NOT checked in this clone")


def _need_cc():
    if TREE is None or CC is None:
        pytest.skip("fork clone or i686-w64-mingw32-gcc absent - the h5 sources were NOT compiled")


def _flags(variant, extra_inc=()):
    sw = TREE.parent.parent / "swlibs"           # the real dir (glide3x/swlibs is a build-time link)
    inc = [TREE / "glide3/src", TREE / "incsrc", TREE / "minihwc", sw / "fxmisc",
           sw / "newpci/pcilib", sw / "fxmemmap", sw / "texus2/lib", *extra_inc]
    return ["-m32", "-Wall"] + [f"-I{p}" for p in inc] + CDEFS + VARIANTS[variant] + OPT


def _blank(text):
    """text with comments and string/char literals blanked (offsets kept)."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif text[i] in "\"'":
            j = i + 1
            while j < n and text[j] != text[i]:
                j += 2 if text[j] == "\\" else 1
            j += 1
        else:
            i += 1
            continue
        for k in range(i, min(j, n)):
            if out[k] != "\n":
                out[k] = " "
        i = j
    return "".join(out)


def _body(text, head_re):
    """The brace-balanced body of the first DEFINITION matching head_re (a
    prototype ends in ';' and is passed over)."""
    b = _blank(text)
    m = re.search(head_re + r"\s*\{", b)
    assert m, f"no definition matching {head_re!r}"
    o = m.end() - 1
    depth = 0
    for i in range(o, len(b)):
        depth += {"{": 1, "}": -1}.get(b[i], 0)
        if depth == 0:
            return text[o:i + 1]
    raise AssertionError(f"unbalanced braces after {head_re!r}")


INIT_TLS = r"\binitThreadStorage\s*\(\s*void\s*\)"


def _win32_init_tls(text):
    """The Win32 initThreadStorage: the first definition in gthread.c (the
    Mac/Unix/DOS ones follow it under #elif)."""
    return _body(text, INIT_TLS)


# ---- the source ---------------------------------------------------------------------


def test_an_unusable_tls_index_withdraws_every_board_before_any_offset_is_computed():
    _need_guard()
    g = src("glide3/src/gthread.c")
    body = _win32_init_tls(g)
    code = _blank(body)
    # still reported first (the default callback exits there, as before)
    assert code.index("TlsAlloc()") < code.index("tlsIndex >= TLS_MINIMUM_AVAILABLE)")
    # no index at all: every build
    none = re.search(r"if \(_GlideRoot\.tlsIndex == TLS_OUT_OF_INDEXES\) \{\s*"
                     r"_GlideRoot\.hwConfig\.num_sst = 0;\s*return;\s*\}", code)
    assert none, "TLS_OUT_OF_INDEXES must withdraw the boards and return"
    # index >= 64: the asm build only, behind the same switch xos.inc mirrors
    hi = re.search(r"#if GL_X86 && !USE_STANDARD_TLS_FUNC\s*"
                   r"if \(_GlideRoot\.tlsIndex >= TLS_MINIMUM_AVAILABLE\) \{\s*"
                   r"GrErrorCallback\(\s*\"[^\"]*asm triangle setup[^\"]*\",\s*FXTRUE\s*\);\s*"
                   r"_GlideRoot\.hwConfig\.num_sst = 0;\s*return;\s*\}\s*#endif", body)
    assert hi, "an index >= 64 must withdraw the boards in the GL_X86 build (with its message)"
    # both before the TEB offset is derived from the index (the old code went
    # straight from the >= 64 REPORT to this)
    off = code.index("W95_TLS_INDEX_TO_OFFSET(")
    assert none.end() < off and code.index("tlsIndex >= TLS_MINIMUM_AVAILABLE) {") < off
    # the slot stays reserved until DLL_PROCESS_DETACH: freeing it here would let
    # another DLL take it while GR_DCL_GC (TlsGetValue) still names it
    assert "TlsFree" not in code
    assert MARK in body


def test_grglideinit_stops_when_initthreadstorage_withdrew_the_boards():
    _need_guard()
    d = src("glide3/src/diglide.c")
    body = _blank(_body(d, r"GR_DIENTRY\(grGlideInit, void, \(void\)\)"))
    after = body[body.index("initThreadStorage();"):]
    m = re.match(r"initThreadStorage\(\);\s*if \(!_GlideRoot\.hwConfig\.num_sst\) \{\s*return;\s*\}"
                 r"\s*initCriticalSection\(\);", after)
    assert m, "grGlideInit must re-check num_sst right after initThreadStorage()"
    # and that is before anything that reads or writes through the TLS GC
    rest = after[m.end():]
    assert "grSstSelect(0);" in rest and "_grResetTriStats();" in rest
    assert "[retro3dfx TLS64-GUARD]" in _body(d, r"GR_DIENTRY\(grGlideInit, void, \(void\)\)")


# ---- what each h5 variant actually compiles -----------------------------------------


def _preprocessed_init_tls(path, variant, cwd):
    r = subprocess.run([CC] + _flags(variant) + ["-E", "-P", str(path)], cwd=cwd,
                       capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, r.stderr[-3000:]
    return _win32_init_tls(r.stdout)


@pytest.mark.parametrize("variant,want", [("c", 1), ("x86", 2)])
def test_the_asm_build_refuses_a_high_index_and_the_c_build_takes_it(variant, want, tmp_path):
    """Preprocessed with each variant's defines: the asm build withdraws the
    boards for TLS_OUT_OF_INDEXES and for an index >= 64; the C build (whose
    GR_DCL_GC is TlsGetValue) only for TLS_OUT_OF_INDEXES. The pre-guard
    source withdraws for neither - checked too, when git has it, so this test
    is shown to tell the two apart."""
    _need_guard()
    _need_cc()
    s = TREE / "glide3/src"
    body = _preprocessed_init_tls(s / "gthread.c", variant, s)
    assert len(WITHDRAW.findall(body)) == want, body
    # every refusal sits before the TEB offset is derived (0x88 / 0xE10 + 4 * index)
    assert all(m.start() < body.index("0xE10") for m in WITHDRAW.finditer(body))
    assert ("asm triangle setup reads TLS slots 0-63 only" in body) == (variant == "x86")
    old = subprocess.run(["git", "-C", str(TREE), "show", f"{PRE_GUARD}:glide3x/h5/glide3/src/gthread.c"],
                         capture_output=True, text=True, errors="replace")
    if old.returncode != 0 or not old.stdout:
        return                              # no history here: the new source was still checked
    (tmp_path / "gthread.c").write_text(old.stdout, encoding="latin-1")
    assert MARK not in old.stdout
    obody = _preprocessed_init_tls(tmp_path / "gthread.c", variant, s)
    assert len(WITHDRAW.findall(obody)) == 0       # the old-buggy code: report, then carry on
    assert "TLS index higher than 64" in obody


@pytest.mark.parametrize("variant", sorted(VARIANTS))
@pytest.mark.parametrize("rel", EDITED)
def test_the_guard_edited_sources_compile_for_i686(rel, variant, tmp_path):
    """An -fsyntax-only compile of each edited file in both h5 variants, with
    the Makefile's release defines (diglide.c includes the generated
    fxbldno.h: the Makefile's pinned BUILD_NUMBER 40404 is written for it)."""
    _need_guard()
    _need_cc()
    (tmp_path / "fxbldno.h").write_text('#define BUILD_NUMBER\t\t40404\n#define BUILD_NUMBER_STR\t"40404"\n')
    r = subprocess.run([CC] + _flags(variant, (tmp_path,)) + ["-fsyntax-only", str(TREE / rel)],
                       cwd=TREE / "glide3/src", capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, r.stderr[-3000:]


# ---- build-stack.sh --h5-only --------------------------------------------------------


def test_build_stack_h5_only_builds_both_h5_variants_and_stops():
    """--h5-only (2026-12-07): the A/B needs the two h5 DLLs from one source,
    with the full run's H5ARGS, and nothing else - no MesaFX build, no
    retro3dfx-gl clone. Its exit sits after BOTH h5 emits and before the h3
    lane, and a plain run still reaches every lane."""
    bs = (CR / "build-stack.sh").read_text()
    assert subprocess.run(["bash", "-n", str(CR / "build-stack.sh")]).returncode == 0
    assert re.search(r'--h5-only\) H5ONLY=1;;', bs)
    assert '[ -d retro3dfx-gl ]    || [ -n "$H5ONLY" ] || git clone -q "$GL_FORK"' in bs
    blk = re.search(r'\nif \[ -n "\$H5ONLY" \]; then\n(.*?)\nfi\n', bs, re.S)
    assert blk and re.search(r"^\s*exit 0$", blk.group(1), re.M)
    stop = blk.start()
    assert bs.index("glide3x_h5.dll libglide3x.dll.a") < stop
    assert bs.index("glide3x_h5_x86.dll libglide3x_h5_x86.dll.a") < stop
    assert stop < bs.index('== retro3dfx-glide: glide3x h3 (Voodoo3) ==')
    assert stop < bs.index("== retro3dfx-gl: MesaFX ICD")
    assert bs.count('"$H5ONLY"') == 2          # the gl clone and the stop - nothing else changes
