"""The asm triangle-setup h5 Glide (glide3x_h5_x86.dll) for .124's Athlon XP.

2026-12-16 (clean-room lane): both h5 variants rebuilt from the DEPLOYED fork
commit 104fa84 (.124's system32 glide3x.dll is 0fa2da0a = the C variant of
104fa84) with build-stack.sh's own arguments, for an A/B on the box. Evidence:
voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/. Pinned here:

  1. build-stack.sh's h5 arguments - the asm variant is USE_X86=1 USE_3DNOW=1
     USE_MMX=1 USE_SSE=1 and NOT USE_SSE2, the Glide is compiled
     -march=pentium3 (SSE1, no SSE2: the Athlon XP has none), relinked with
     -static-libgcc; --h5-only stops before every other lane;
  2. from the fork source (SKIPPED loudly without the clone): what those flags
     select in Makefile.mingw, which procs gpci.c's CPUID dispatch installs on
     the box's CPU (3DNow!, checked AFTER SSE, so it wins on an Athlon XP), and
     that cpuid.c's one SSE2 encoding (the TEST_SSE2 probe) runs only when
     CPUID reports SSE2;
  3. the DLLs (the committed evidence copies, and out/ when a build is there;
     SKIPPED loudly when absent): no instruction that needs SSE2 or later but
     that probe, every import exported by XP SP3, the asm and C builds' exports
     identical;
  4. the classifier those checks rest on (voodoo-cleanroom/tools/
     glide_dll_check.py), against instructions assembled here, and its
     rebased same-code comparison against a relocated and a mutated copy.
"""
import hashlib
import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CR = REPO / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
BS = (CR / "build-stack.sh").read_text()
EVID = CR / "vcr-kmd" / "evidence" / "perf_1216" / "asmglide"
TREE = next((p / "build/retro3dfx-glide/glide3x/h5" for p in (CR, MAIN_CR)
             if (p / "build/retro3dfx-glide/glide3x/h5/glide3/src/gpci.c").is_file()), None)
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")
GAS = shutil.which("i686-w64-mingw32-as")


def _tool():
    spec = importlib.util.spec_from_file_location("glide_dll_check", CR / "tools" / "glide_dll_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GC = _tool()


def src(rel):
    if TREE is None:
        pytest.skip("retro3dfx-glide clone absent - the fork-source checks were NOT run (build-stack.sh fetches it)")
    return (TREE / rel).read_text(errors="replace")


# --- 1. build-stack.sh's arguments ------------------------------------------
def _h5_section():
    """build-stack.sh from H5ARGS to the h3 lane: everything that builds the two h5 DLLs"""
    return BS.split("H5ARGS=(", 1)[1].split("== retro3dfx-glide: glide3x h3", 1)[0]


MAKE = 'make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}"'


def test_h5_arguments_are_the_pentium3_sse1_set():
    assert "GLIDEOPT='OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse'" in BS
    assert ('H5ARGS=(CROSS="$CROSS" FX_GLIDE_HW=h5 FXGASM_CROSS=1 $DEBUGBUILD "$HOSTFIX" "$LDFIX" '
            '"$DTFIX" "$GLIDEOPT")') in BS
    # nothing in the h5 lane may raise the ISA above what the Athlon XP runs
    h5 = "H5ARGS=(" + _h5_section()
    glideopt = re.search(r"^GLIDEOPT='([^']*)'", BS, re.M).group(1)
    for bad in ("-msse2", "-msse3", "-mavx", "-march=pentium4", "-march=prescott", "-march=k8",
                "-march=athlon64", "-march=native", "-march=x86-64", "-march=core2", "-mbmi"):
        assert bad not in h5 and bad not in glideopt, bad


def test_the_c_and_asm_variants_are_built_from_clean_with_their_exact_flags():
    lines = [ln.strip() for ln in _h5_section().splitlines()]
    c_line = f"{MAKE} >/dev/null"
    asm_line = f"{MAKE} USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1 >/dev/null"
    clean = f"{MAKE} clean >/dev/null 2>&1 || true"
    assert lines.count(c_line) == 1 and lines.count(asm_line) == 1
    ci, ai = lines.index(c_line), lines.index(asm_line)
    assert lines[ci - 1] == clean and lines[ai - 1] == clean          # never mixes the two object sets
    assert lines[ci + 1] == 'dual_abi_relink "$GTREE/glide3x/h5"'
    assert lines[ci + 2] == 'emit "$GTREE/glide3x/h5/lib" glide3x_h5.dll libglide3x.dll.a'
    assert lines[ai + 1] == 'dual_abi_relink "$GTREE/glide3x/h5"'
    assert lines[ai + 2] == 'emit "$GTREE/glide3x/h5/lib" glide3x_h5_x86.dll libglide3x_h5_x86.dll.a'
    # no SSE2 specialisation: no fleet Voodoo box has SSE2 (and xtexdl_sse2.o would ship SSE2 code)
    assert not any("USE_SSE2" in ln for ln in lines if ln.startswith("make "))


def test_the_relink_is_static_libgcc_and_links_only_xp_dlls():
    body = BS.split("dual_abi_relink(){", 1)[1].split("\n}\n", 1)[0]
    assert "-static-libgcc" in body and "--enable-auto-image-base" in body and "--add-stdcall-alias" in body
    libs = re.findall(r"(?<![\w-])-l(\w+)", body)      # not the "-libgcc" inside -static-libgcc
    assert libs == ["user32", "kernel32", "ddraw", "gdi32", "dxguid", "advapi32"]


def test_h5_only_builds_both_variants_and_stops():
    assert "--h5-only) H5ONLY=1;;" in BS
    assert '[ -d retro3dfx-gl ]    || [ -n "$H5ONLY" ] || git clone -q "$GL_FORK"' in BS
    stop = BS.index('if [ -n "$H5ONLY" ]; then')
    assert BS.index("glide3x_h5_x86.dll libglide3x_h5_x86.dll.a") < stop < BS.index("glide3x h3 (Voodoo3)")
    assert "exit 0" in BS[stop:stop + 300]


def test_the_evidence_relink_script_uses_build_stacks_flags():
    """relink_at_base.sh (the forced-base comparison) must build what build-stack.sh builds"""
    rs = (EVID / "relink_at_base.sh").read_text()
    for name in ("HOSTFIX", "GLIDEOPT", "LDFIX", "DTFIX"):
        want = re.search(rf"^{name}='([^']*)'", BS, re.M).group(1)
        assert f"{name}='{want}'" in rs, name
    assert 'H5ARGS=(CROSS="$CROSS" FX_GLIDE_HW=h5 FXGASM_CROSS=1 "$HOSTFIX" "$LDFIX" "$DTFIX" "$GLIDEOPT")' in rs
    assert "EXTRA=(USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1)" in rs
    assert "-luser32 -lkernel32 -lddraw -lgdi32 -ldxguid -ladvapi32" in rs and "-static-libgcc" in rs


# --- 2. the fork source ------------------------------------------------------
def test_makefile_flags_select_these_objects_and_defines():
    mk = src("glide3/src/Makefile.mingw")
    blk = lambda var: mk.split(f"ifeq ($({var}),1)\nCFLAGS += ", 1)[1].split("endif", 1)[0]
    assert blk("USE_3DNOW").startswith("-DGL_AMD3D") and "override USE_X86 = 1" in blk("USE_3DNOW")
    assert blk("USE_MMX").startswith("-DGL_MMX") and blk("USE_SSE").startswith("-DGL_SSE\n")
    assert blk("USE_SSE2").startswith("-DGL_SSE2")
    x86 = mk.split("ifeq ($(USE_X86),1)\nCFLAGS += -DGL_X86\nelse\nCFLAGS += -DGLIDE_USE_C_TRISETUP\nendif", 1)
    assert len(x86) == 2                                    # C build = GLIDE_USE_C_TRISETUP
    objs = mk.split("ifeq ($(USE_X86),1)\nGLIDE_OBJECTS += \\", 1)[1].split("TEXUS_SOURCES", 1)[0]
    for flag, want in (("USE_3DNOW", ("xdraw2_3dnow.o", "xdraw3_3dnow.o", "xtexdl_3dnow.o")),
                       ("USE_MMX", ("xtexdl_mmx.o",)), ("USE_SSE", ("xdraw2_sse.o", "xdraw3_sse.o")),
                       ("USE_SSE2", ("xtexdl_sse2.o",))):
        part = objs.split(f"ifeq ($({flag}),1)", 1)[1].split("endif", 1)[0]
        assert all(o in part for o in want), flag
    assert "cpuid.o" in objs.split("ifeq ($(USE_3DNOW),1)", 1)[0]
    assert objs.split("else\nGLIDE_OBJECTS += \\", 1)[1].split("endif", 1)[0].split() == ["gxdraw.o"]
    # the asm sources assemble with the same offsets the compiler derives (fork c41b50d)
    assert "ifeq ($(FXGASM_CROSS),1)" in mk and "sh fxgasm_cross.sh" in mk


_ASSIGN = re.compile(r"_GlideRoot\.deviceArchProcs\.(cur\w+)\s*=\s*([^;]+);")


def _dispatch(defines, features):
    """gpci.c _GlideInitEnvironment's proc selection, replayed in source order"""
    g = src("glide3/src/gpci.c")
    region = g.split("/* Default case - rasterization routines */", 1)[1].split("/* constant pool */", 1)[0]
    head, rest = region.split("#if GL_", 1)
    state = dict(_ASSIGN.findall(head))
    blocks = re.findall(r"#if (GL_\w+)\s*\n\s*if \(_GlideRoot\.CPUType\.os_support & (_CPU_FEATURE_\w+)\)"
                        r"\s*\{(.*?)\}\s*\n#endif", "#if GL_" + rest, re.S)
    order = [(d, f) for d, f, _ in blocks]
    for d, f, body in blocks:
        if d in defines and f in features:
            state.update(dict(_ASSIGN.findall(body)))
    return {k: v.strip() for k, v in state.items()}, order


def _table_rows(table_decl, defines, pairs_per_row):
    """the rows of a gpci.c proc table that the given defines compile in, as tuples of names"""
    g = src("glide3/src/gpci.c")
    body = g.split(table_decl, 1)[1].split("};", 1)[0]
    entries, guard = [], None
    for line in body.splitlines():
        s = line.strip()
        m = re.match(r"#if (GL_\w+)", s)
        if m:
            guard = m.group(1)
            continue
        if s.startswith("#endif"):
            guard = None
            continue
        for name in re.findall(r"\b(_\w+)\b", re.sub(r"/\*.*?\*/|\(GrTriSetupProc\)", "", s)):
            entries.append((guard, name))
    rows = [entries[i:i + pairs_per_row] for i in range(0, len(entries), pairs_per_row)]
    return [tuple(n for _, n in r) for r in rows if r[0][0] in (None, *defines)]


ASM = {"GL_X86", "GL_AMD3D", "GL_MMX", "GL_SSE"}           # build-stack.sh's asm variant
ATHLON_XP = {"_CPU_FEATURE_MMX", "_CPU_FEATURE_3DNOW", "_CPU_FEATURE_3DNOWPLUS",
             "_CPU_FEATURE_MMXPLUS", "_CPU_FEATURE_SSE"}   # Thoroughbred/Barton: no SSE2


def test_athlon_xp_gets_the_3dnow_triangle_setup():
    state, order = _dispatch(ASM, ATHLON_XP)
    # 3DNow! is tested AFTER SSE, so on a CPU with both it is the one left installed
    assert [d for d, _ in order] == ["GL_MMX", "GL_SSE", "GL_AMD3D", "GL_SSE2"]
    assert state == {"curTriProcs": "_triSetupProcs + 1", "curDrawTrisProc": "_grDrawTriangles_3DNow",
                     "curVertexListProcs": "_vertexListProcs[1]", "curTexProcs": "_texDownloadProcs + 1"}
    tri = _table_rows("static GrTriSetupProc _triSetupProcs[][2][2][2] =", ASM, 8)
    assert [r[0] for r in tri] == ["_trisetup_Default_win_nocull_valid", "_trisetup_3DNow_win_nocull_valid",
                                   "_trisetup_SSE_win_nocull_valid", "_trisetup_null"]
    assert tri[1][:4] == ("_trisetup_3DNow_win_nocull_valid", "_trisetup_3DNow_win_cull_valid",
                          "_trisetup_3DNow_win_nocull_invalid", "_trisetup_3DNow_win_cull_invalid")
    g = src("glide3/src/gpci.c")
    vl = g.split("#else /* Use asm code */\nstatic GrVertexListProc _vertexListProcs[][2] = {", 1)[1].split("};", 1)[0]
    assert re.findall(r"\{ (_\w+), (_\w+) \}", vl)[1] == ("_grDrawVertexList_3DNow_Window", "_grDrawVertexList_3DNow_Clip")
    tex = _table_rows("static GrTexDownloadProc _texDownloadProcs[][4][5] =", ASM, 20)
    assert tex[1].count("_grTexDownload_3DNow_MMX") == 11


def test_other_cpus_and_the_c_build_take_the_other_procs():
    p3 = {"_CPU_FEATURE_MMX", "_CPU_FEATURE_SSE"}
    p4 = p3 | {"_CPU_FEATURE_SSE2"}
    sse = {"curTriProcs": "_triSetupProcs + 2", "curDrawTrisProc": "_grDrawTriangles_SSE",
           "curVertexListProcs": "_vertexListProcs[2]", "curTexProcs": "_texDownloadProcs + 2"}
    default = {"curTriProcs": "_triSetupProcs + 0", "curDrawTrisProc": "_grDrawTriangles_Default",
               "curVertexListProcs": "_vertexListProcs[0]", "curTexProcs": "_texDownloadProcs + 0"}
    assert _dispatch(ASM, p3)[0] == sse
    assert _dispatch(ASM, p4)[0] == sse          # no GL_SSE2 in the build: the SSE2 tex procs are not there
    assert _dispatch(ASM, set())[0] == default   # FX_GLIDE_NO_CPU_EXTENSIONS=1 zeroes os_support
    assert _dispatch(set(), ATHLON_XP)[0] == default   # the C build compiles none of the blocks
    g = src("glide3/src/gpci.c")
    x86 = g.split('#if GL_X86\n  /* No CPU Extensions Allowed */', 1)[1].split("#endif\n#endif", 1)[0]
    assert 'GLIDE_GETENV("FX_GLIDE_NO_CPU_EXTENSIONS", 0L)' in x86
    assert "_GlideRoot.CPUType.feature = _GlideRoot.CPUType.os_support = 0;" in x86
    assert g.split("_cpuid (&_GlideRoot.CPUType);", 1)[0].rstrip().endswith("#if GL_X86\n  /* Get CPU Info before we detect glide devices */".rstrip())


def test_cpuid_runs_the_sse2_probe_only_on_an_sse2_cpu():
    c = src("glide3/src/cpuid.c")
    assert "#define _SSE2_FEATURE_BIT\t0x04000000" in c and "#define _3DNOW_FEATURE_BIT\t0x80000000" in c
    assert '#define TEST_SSE2()      __asm __volatile (".byte 0x66, 0x0f, 0x57, 0xc0")' in c   # xorpd xmm0,xmm0
    assert "case _CPU_FEATURE_SSE2:      TEST_SSE2();      break;" in c
    # the only call that can reach TEST_SSE2 in the DLL (the other is in the CPUTEST
    # main(), never compiled in), under the CPUID.1:EDX bit 26 test
    assert c.split("#if CPUTEST", 1)[0].count("has_feature(_CPU_FEATURE_SSE2)") == 1
    assert ("if (dwFeature & _SSE2_FEATURE_BIT) {\n    feature |= _CPU_FEATURE_SSE2;\n"
            "    os_support |= has_feature(_CPU_FEATURE_SSE2);") in c
    # ...which is the (function, mnemonic, operands) the DLL check allows, and nothing else
    assert GC.ALLOWED_SSE2 == {("_check_feature", "xorpd", "%xmm0,%xmm0")}


# --- 3. the DLLs -------------------------------------------------------------
def _dlls(kind):
    name = "glide3x_h5_x86.dll" if kind == "asm" else "glide3x_h5.dll"
    found = [p for p in (EVID / name, CR / "out" / name) if p.is_file()]
    if not found:
        pytest.skip(f"no {name} (evidence copy or out/) - the {kind} DLL checks were NOT run")
    if OBJDUMP is None:
        pytest.skip("i686-w64-mingw32-objdump absent - the DLL instruction checks were NOT run")
    pytest.importorskip("pefile")
    return found


ASM_SYMBOLS = ("__trisetup_3DNow_win_cull_valid@12", "__trisetup_3DNow_win_nocull_valid@12",
               "__grDrawTriangles_3DNow@12", "__grDrawVertexList_3DNow_Window@20",
               "__grTexDownload_3DNow_MMX@24", "__cpuid", "_check_feature")


def _symbols(dll):
    out = subprocess.run([OBJDUMP, "-t", str(dll)], capture_output=True, text=True, check=True).stdout
    return {ln.split()[-1] for ln in out.splitlines() if ln.strip()}


def test_asm_dll_needs_nothing_past_sse1_but_the_guarded_probe():
    for dll in _dlls("asm"):
        isa = GC.isa_report(dll)
        assert isa["sse2_unexpected"] == [], (dll, isa["sse2_unexpected"])
        assert [h.split()[0] + " " + " ".join(h.split()[2:]) for h in isa["sse2_or_later"]] == \
            ["_check_feature xorpd %xmm0,%xmm0"], dll          # the probe, exactly once
        assert "avx" not in isa["classes"] and isa["undecodable"] == 0, dll
        assert isa["rep_bsf_outside_runtime"] == [], dll         # `tzcnt` = REP BSF only in mingw's gdtoa
        assert isa["classes"].get("3dnow", 0) >= 80 and isa["mnemonics"].get("femms", 0) >= 20, dll
        syms = _symbols(dll)
        assert all(s in syms for s in ASM_SYMBOLS), (dll, [s for s in ASM_SYMBOLS if s not in syms])
        assert not any("SSE2" in s for s in syms), dll          # xtexdl_sse2.o is not linked in


def test_c_dll_has_no_cpu_dispatch_and_no_sse2():
    for dll in _dlls("c"):
        isa = GC.isa_report(dll)
        assert isa["sse2_or_later"] == [], (dll, isa["sse2_or_later"])
        assert not {"3dnow", "mmx", "mmxext", "cpuid", "avx"} & set(isa["classes"]), (dll, isa["classes"])
        assert isa["rep_bsf_outside_runtime"] == [], dll
        assert not any("3DNow" in s or s == "__cpuid" for s in _symbols(dll)), dll


def test_every_import_is_exported_by_xp_sp3():
    for dll in _dlls("asm") + _dlls("c"):
        pe = GC._pe(dll)
        imps = GC.imports_of(pe)
        assert set(imps) <= GC.ALLOWED_DLLS, (dll, sorted(imps))
        assert GC.xp_problems(imps) == [], (dll, GC.xp_problems(imps))
        assert pe.OPTIONAL_HEADER.MajorSubsystemVersion < 6, dll      # XP's loader refuses 6.0


def test_xp_tables_cover_every_dll_a_glide_may_import():
    for dll in GC.ALLOWED_DLLS:
        table = GC.xp_table(dll)
        assert table and len(table) > 15, dll
    assert "DirectDrawCreate" in GC.xp_table("ddraw.dll")
    assert "DirectDrawCreateEx" in GC.xp_table("ddraw.dll") and "Direct3DCreate9" not in GC.xp_table("ddraw.dll")
    head = (CR / "tools" / "xp_exports" / "ddraw.dll.txt").read_text().splitlines()[0]
    assert head.startswith("# exports of XP SP3 ddraw.dll 5.03.2600.5512") and "(22 names)" in head


def test_evidence_asm_and_c_builds_export_the_same_and_differ_only_by_the_cpuid_probe_imports():
    asm, c = EVID / "glide3x_h5_x86.dll", EVID / "glide3x_h5.dll"
    if not (asm.is_file() and c.is_file()):
        pytest.skip("evidence DLLs absent - export/import equality NOT checked")
    pytest.importorskip("pefile")
    pa, pc = GC._pe(asm), GC._pe(c)
    ea, ec = GC.exports_of(pa), GC.exports_of(pc)
    assert ea == ec and len(ea) == 392                    # names AND ordinals
    flat = lambda d: {f"{k}!{n}" for k, v in d.items() for n in v}
    ia, ic = flat(GC.imports_of(pa)), flat(GC.imports_of(pc))
    assert ic <= ia and ia - ic == {"msvcrt.dll!_setjmp3", "msvcrt.dll!longjmp", "msvcrt.dll!signal"}


def test_evidence_md5sums_match_and_name_the_readme_builds():
    sums = (EVID / "MD5SUMS").read_text().split()
    pairs = dict(zip(sums[1::2], sums[0::2]))
    assert set(pairs) == {"glide3x_h5_x86.dll", "glide3x_h5.dll"}
    readme = (EVID / "README.md").read_text()
    for name, md5 in pairs.items():
        p = EVID / name
        if p.is_file():
            assert hashlib.md5(p.read_bytes()).hexdigest() == md5, name
        assert md5 in readme, name


def test_the_asm_offsets_built_in_equal_the_ones_fxgasm_printed_on_the_box():
    """fxgasm_104fa84_asm.h is what FXGASM_CROSS=1 generated for this build;
    fxgasm_box_run_20260925.h is fxgasm.c compiled for i686 and RUN on .124
    (fork c41b50d). GrGC has not changed since (fxglide.h: 839143c only)."""
    rd = lambda n: sorted(re.sub(r"\s+", " ", ln) for ln in (EVID / n).read_text().splitlines() if " equ " in ln
                          or "\tequ " in ln)
    assert rd("fxgasm_104fa84_asm.h") == rd("fxgasm_box_run_20260925.h") and len(rd("fxgasm_box_run_20260925.h")) == 65
    k = lambda n: re.findall(r"^#define (k\w+ \S+)", (EVID / n).read_text(), re.M)
    assert k("fxinline_104fa84_asm.h") == k("fxinline_box_run_20260925.h")
    assert "kTriProcOffset 0x9558UL" in k("fxinline_104fa84_asm.h")


# --- 4. the classifier itself ------------------------------------------------
@pytest.mark.parametrize("ins,cls", [
    ("xorps %xmm0,%xmm0", "sse1"), ("xorpd %xmm0,%xmm0", "sse2+"), ("movss 0x4(%eax),%xmm1", "sse1"),
    ("cvtsi2ss %eax,%xmm0", "sse1"), ("cvtsi2ssl 0x4(%esp),%xmm0", "sse1"), ("cvttss2si %xmm0,%eax", "sse1"),
    ("cvtss2sd %xmm0,%xmm1", "sse2+"), ("cvttps2dq %xmm0,%xmm1", "sse2+"), ("movd %eax,%xmm0", "sse2+"),
    ("movq %xmm0,%xmm1", "sse2+"), ("movsd %xmm0,%xmm1", "sse2+"), ("paddd %xmm0,%xmm1", "sse2+"),
    ("movd %eax,%mm0", "mmx"), ("movq %mm0,(%eax)", "mmx"), ("paddq %mm0,%mm1", "sse2+"),
    ("pmuludq %mm0,%mm1", "sse2+"), ("pminsw %mm0,%mm0", "mmxext"), ("pswapd %mm0,%mm0", "3dnow"),
    ("pfmul %mm1,%mm0", "3dnow"), ("femms", "3dnow"), ("prefetchw (%eax)", "3dnow"), ("emms", "mmx"),
    ("sfence", "sse1"), ("lfence", "sse2+"), ("mfence", "sse2+"), ("clflush (%eax)", "sse2+"),
    ("movnti %eax,(%edx)", "sse2+"), ("fisttpl (%eax)", "sse2+"), ("lzcnt %eax,%eax", "sse2+"),
    ("popcnt %eax,%eax", "sse2+"), ("tzcnt %eax,%ecx", "repbsf"), ("pshufb %mm1,%mm0", "sse2+"),
    ("vaddps %ymm0,%ymm1,%ymm2", "avx"), ("vmovss %xmm0,%xmm1,%xmm2", "avx"), ("movsl %ds:(%esi),%es:(%edi)", "base"),
    ("pause", "hint"), ("fldl (%eax)", "x87"), ("cpuid", "cpuid"), ("cmovne %eax,%ebx", "base"),
])
def test_classify(ins, cls):
    mnem, _, ops = ins.partition(" ")
    assert GC.classify(mnem, ops.strip()) == cls


def test_classifier_reads_objdumps_own_spelling(tmp_path):
    """assemble one instruction of each class and read it back through disassemble():
    the classifier must see objdump's spelling, not the assembler's"""
    if GAS is None or OBJDUMP is None:
        pytest.skip("i686-w64-mingw32-as/objdump absent - classifier round trip NOT checked")
    want = [("xorps %xmm0,%xmm0", "sse1"), ("xorpd %xmm0,%xmm0", "sse2+"), ("cvtsi2ss %eax,%xmm0", "sse1"),
            ("cvtsi2ssl 4(%esp),%xmm0", "sse1"), ("movd %eax,%xmm0", "sse2+"), ("movd %eax,%mm0", "mmx"),
            ("pfmul %mm1,%mm0", "3dnow"), ("femms", "3dnow"), ("pswapd %mm0,%mm0", "3dnow"),
            ("pminsw %mm0,%mm0", "mmxext"), ("paddq %mm0,%mm1", "sse2+"), ("lfence", "sse2+"),
            ("rep bsf %eax,%ecx", "repbsf"), ("lzcnt %eax,%eax", "sse2+"), ("rep movsl", "base"),
            ("lock cmpxchg %ecx,(%edx)", "base"), ("vaddps %ymm0,%ymm1,%ymm2", "avx"), ("cpuid", "cpuid")]
    (tmp_path / "t.s").write_text(".text\n.globl f\nf:\n" + "".join(f"  {i}\n" for i, _ in want))
    subprocess.run([GAS, "--32", "-o", str(tmp_path / "t.o"), str(tmp_path / "t.s")], check=True)
    rows = GC.disassemble(tmp_path / "t.o")
    got = [GC.classify(m, o) for _, _, m, o in rows]
    assert all(m == "nop" for _, _, m, _ in rows[len(want):])        # the section's alignment padding
    assert got[:len(want)] == [c for _, c in want], list(zip([i for i, _ in want], got))


def test_same_code_sees_through_a_rebase_and_catches_a_changed_byte(tmp_path):
    c = EVID / "glide3x_h5.dll"
    if not c.is_file():
        pytest.skip("evidence C DLL absent - the rebased comparison NOT checked")
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(c))
    base_off = pe.OPTIONAL_HEADER.get_field_absolute_offset("ImageBase")
    pe.relocate_image(0x10000000)          # applies .reloc to the image bytes, as a link at another base would
    data = bytearray(pe.__data__)          # (not pe.write(): that re-serialises pefile's adjusted import thunks)
    data[base_off:base_off + 4] = (0x10000000).to_bytes(4, "little")
    moved = tmp_path / "moved.dll"
    moved.write_bytes(bytes(data))
    r = GC.same_code(c, moved)
    assert r["loaded_sections_differ"] == {} and r["header_fields_differ"] == [], r
    assert r["image_base_delta"] != "0x00000000"
    # one changed instruction byte in .text is a code difference
    data = bytearray(moved.read_bytes())
    text = next(s for s in pefile.PE(str(moved)).sections if s.Name.startswith(b".text"))
    data[text.PointerToRawData + 0x100] ^= 0xFF
    bad = tmp_path / "bad.dll"
    bad.write_bytes(bytes(data))
    assert GC.same_code(c, bad)["loaded_sections_differ"] == {".text": 1}


def test_the_checker_flags_a_real_sse2_dll_and_a_post_xp_import(tmp_path):
    """positive controls: a DLL compiled for SSE2 is caught, and so are a Vista-only
    import and a DLL the fleet does not have - a checker that can only say OK proves nothing"""
    gcc = shutil.which("i686-w64-mingw32-gcc")
    assert GC.xp_problems({"kernel32.dll": ["GetTickCount64"]}) == \
        ["kernel32.dll!GetTickCount64 does not exist on XP SP3"]
    assert GC.xp_problems({"libgcc_s_dw2-1.dll": ["__udivdi3"]})[0].startswith("imports from libgcc_s_dw2-1.dll")
    assert GC.xp_problems({"user32.dll": ["#12"]}) == ["user32.dll: import by ordinal #12"]
    if gcc is None or OBJDUMP is None:
        pytest.skip("i686-w64-mingw32-gcc/objdump absent - the SSE2 positive control NOT run")
    (tmp_path / "d.c").write_text(
        "__declspec(dllexport) double mix(double a, double b, int n)\n"
        "{ double s = 0; for (int i = 0; i < n; i++) s += a * i + b / (i + 1); return s; }\n")
    for flags, sse2 in (("-march=pentium4 -mfpmath=sse", True), ("-march=pentium3 -mfpmath=sse", False)):
        dll = tmp_path / f"d_{int(sse2)}.dll"
        subprocess.run([gcc, "-shared", "-O2", *flags.split(), "-static-libgcc", "-o", str(dll),
                        str(tmp_path / "d.c")], check=True)
        isa = GC.isa_report(dll)
        assert bool(isa["sse2_unexpected"]) == sse2, (flags, isa["sse2_unexpected"][:5])
        if sse2:
            assert any(" mix " in f" {h} " or h.startswith("_mix") for h in isa["sse2_unexpected"]), \
                isa["sse2_unexpected"][:5]


def test_the_ab_round_is_a_fair_pairing():
    """cells_ab.json (the lead's round, run_ab.sh): every asm (allours) cell has a C (retrogl) cell
    of the same title, size and arguments; the plain-x86 switch only on asm cells; the profiled
    cells apart; a warm-up first per title (v56k_aa_round.load_cells refuses a list without)"""
    import json
    cells = json.loads((EVID / "cells_ab.json").read_text())
    names = [c[0] for c in cells]
    assert len(names) == len(set(names))
    first = {}
    for name, title, res, depth, extra in cells:
        first.setdefault(title.split(":")[0], name)
        assert depth == 32 and title.split(":")[1] in ("retrogl", "allours"), name
        assert ("FX_GLIDE_NO_CPU_EXTENSIONS=1" in extra) == ("noext" in name), name
        assert ("FX_GLIDE_NO_CPU_EXTENSIONS=1" not in extra) or title.endswith(":allours"), name
        assert any("RETROGL_PROF=" in x for x in extra) == name.endswith("_prof"), name
    assert all(n.endswith("_warm") for n in first.values()), first
    assert set(first) == {"quake3", "quake2", "doom3v5"}
    def key(c):        # title, size and the bench arguments, without a profiler --env pair
        args, out = list(c[4]), []
        while args:
            x = args.pop(0)
            if x == "--env" and args and args[0].startswith("RETROGL_PROF="):
                args.pop(0)
                continue
            out.append(x)
        return c[1].split(":")[0], c[2], tuple(out)
    c_arms = [key(c) for c in cells if c[1].endswith(":retrogl") and not c[0].endswith("_warm")]
    asm = [c for c in cells if c[1].endswith(":allours") and "noext" not in c[0]]
    assert len(asm) >= 9 and all(key(c) in c_arms for c in asm), [c[0] for c in asm if key(c) not in c_arms]
    rs = (EVID / "run_ab.sh").read_text()
    assert "V56K_CLEANROOM_GLIDE=$PWD/$D/glide3x_h5_x86.dll" in rs and "--cfg 5" in rs
    assert "--cells-file $D/cells_ab.json" in rs and "md5sum -c MD5SUMS" in rs
