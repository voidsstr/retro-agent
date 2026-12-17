"""The asm triangle-setup h5 Glide (glide3x_h5_x86.dll) for .124's Athlon XP.

2026-12-16 (clean-room lane), second pass after the review: the A/B's asm DLL
is built from fork branch retro3dfx-asm-104fa84 (BUILT_FROM: 104fa84 - the
commit .124's system32 glide3x.dll 0fa2da0a is the C build of - plus
TLS64-GUARD, PARTIALROW-4BIT (+ r2), CPU-PATH and, after the second review,
LFB-DSTALIGN - tests/python/test_h5_lfb_dstalign.py) with build-stack.sh's own
arguments; the C DLL kept beside it is 104fa84's. Evidence:
voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/. Pinned here:

  1. build-stack.sh's h5 arguments - the asm variant is USE_X86=1 USE_3DNOW=1
     USE_MMX=1 USE_SSE=1 and NOT USE_SSE2, the Glide is compiled
     -march=pentium3 (SSE1, no SSE2: the Athlon XP has none), relinked with
     -static-libgcc; --h5-only stops before every other lane;
  2. the fork source AS COMMITTED at the DLLs' commits (`git show
     <commit>:<path>` in a fork clone that has them - never a clone's
     checked-out files, which can be any commit; SKIPPED loudly without one):
     the asm commit is the deployed one plus exactly the reviewed files, and
     every other file these checks read has the deployed commit's blob id;
     what the build flags select in Makefile.mingw; which procs gpci.c's CPUID
     dispatch installs on the box's CPU (3DNow!, checked AFTER SSE, so it wins
     on an Athlon XP); cpuid.c's one SSE2 encoding runs only when CPUID reports
     SSE2; the TLS64 guard; the partial-row lines and tables the native test
     models (tests/native/test_h5_partialrow_4bit.c) and its pinned header; the
     CPU-PATH line ab_check.py parses;
  3. the DLLs (the committed evidence copies, and out/ when a build is there;
     SKIPPED loudly when absent): no instruction that needs SSE2 or later but
     that probe, every import exported by XP SP3, the asm and C builds' exports
     identical, the A/B DLL carrying the guard and the CPU-PATH line (the first
     A/B DLL, 08255677, carried neither);
  4. the classifier those checks rest on (voodoo-cleanroom/tools/
     glide_dll_check.py), against instructions assembled here, and its
     rebased same-code comparison against a relocated and a mutated copy.
The A/B scripts (run_ab.sh, ab_check.py, the cells files) are
tests/python/test_h5_glide_asm_ab.py.
"""
import functools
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
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")
GAS = shutil.which("i686-w64-mingw32-as")

# the commit each evidence DLL was built from, and the one .124 runs
BUILT_FROM = {ln.split()[0]: ln.split()[1] for ln in (EVID / "BUILT_FROM").read_text().splitlines()
              if ln.strip() and not ln.startswith("#")}
ASM_COMMIT = BUILT_FROM["glide3x_h5_x86.dll"]
C_COMMIT = BUILT_FROM["glide3x_h5.dll"]
DEPLOYED = "104fa843ea940f6f85a8eb65de2849e0a57ef2f1"   # its C build = .124's system32 glide3x.dll 0fa2da0a
CLONES = tuple(p / "build" / "retro3dfx-glide" for p in (CR, MAIN_CR))


def _git(clone, *args):
    return subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True)


@functools.lru_cache(maxsize=None)
def _clone_with(*commits):
    """the first fork clone (this checkout's, then the main tree's) that has every commit"""
    for c in CLONES:
        if (c / ".git").exists() and all(
                _git(c, "cat-file", "-e", f"{x}^{{commit}}").returncode == 0 for x in commits):
            return c
    return None


def _need(*commits):
    clone = _clone_with(*commits)
    if clone is None:
        pytest.skip(f"no retro3dfx-glide clone has {', '.join(x[:7] for x in commits)} - the fork-source checks "
                    "were NOT run (fetch fork branch retro3dfx-asm-104fa84 into voodoo-cleanroom/build/retro3dfx-glide)")
    return clone


def blob(rel, commit=ASM_COMMIT):
    """the blob id of glide3x/h5/<rel> at commit, or None when the file is not there"""
    r = _git(_need(commit), "rev-parse", "--verify", "-q", f"{commit}:glide3x/h5/{rel}")
    return r.stdout.strip() or None


def _tool():
    spec = importlib.util.spec_from_file_location("glide_dll_check", CR / "tools" / "glide_dll_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GC = _tool()


def src(rel, commit=ASM_COMMIT):
    """glide3x/h5/<rel> AS COMMITTED at `commit` (the asm DLL's commit by default) - never a clone's
    checked-out file: the shared clone sat at e767d89 when the first version of this test read it"""
    r = _git(_need(commit), "show", f"{commit}:glide3x/h5/{rel}")
    assert r.returncode == 0, r.stderr
    return r.stdout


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


def _dispatch(defines, features, commit=ASM_COMMIT):
    """gpci.c _GlideInitEnvironment's proc selection, replayed in source order"""
    g = src("glide3/src/gpci.c", commit)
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


def _table_rows(table_decl, defines, pairs_per_row, commit=ASM_COMMIT):
    """the rows of a gpci.c proc table that the given defines compile in, as tuples of names"""
    g = src("glide3/src/gpci.c", commit)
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
    assert _dispatch(set(), ATHLON_XP, C_COMMIT)[0] == default   # the C build compiles none of the blocks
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


# --- 5. the A/B DLL's commit: the deployed one plus the reviewed changes only ------------
# the files retro3dfx-asm-104fa84 changes over 104fa84 (compare_commits.txt lists their objects)
CHANGED = {"glide3/src/diglide.c", "glide3/src/gthread.c",             # TLS64-GUARD
           "glide3/src/gtexdl.c", "glide3/src/h5partialrow.h",         # PARTIALROW-4BIT (+ r2)
           "glide3/src/gpci.c", "minihwc/minihwc.c", "minihwc/minihwc.h",  # CPU-PATH
           "glide3/src/glfb.c"}                                        # LFB-DSTALIGN (b11235b)
# files these checks read or the asm build's triangle path is assembled from: the deployed blob
SAME_AS_DEPLOYED = ("glide3/src/Makefile.mingw", "glide3/src/cpuid.c", "glide3/src/fxglide.h",
                    "glide3/src/fxgasm.c", "glide3/src/xdraw2.asm", "glide3/src/xdraw3.asm",
                    "glide3/src/xdrawtri.asm", "glide3/src/xtexdl.asm", "glide3/src/xos.inc",
                    "glide3/src/gdraw.c", "glide3/src/gstrip.c", "glide3/src/xtexdl_def.c")


def test_built_from_names_the_commits_and_the_c_dll_is_the_deployed_commit():
    assert set(BUILT_FROM) == {"glide3x_h5_x86.dll", "glide3x_h5.dll"}
    assert C_COMMIT == DEPLOYED
    assert re.fullmatch(r"[0-9a-f]{40}", ASM_COMMIT) and ASM_COMMIT != DEPLOYED
    readme = (EVID / "README.md").read_text()
    assert ASM_COMMIT[:7] in readme and DEPLOYED[:7] in readme


def test_the_asm_commit_is_the_deployed_commit_plus_the_reviewed_files_only():
    """compares BLOB IDS (the review's ask): the asm DLL's commit changes exactly the
    reviewed files over 104fa84, only by adding lines - but for glfb.c, whose two
    alignment-test immediates LFB-DSTALIGN changes in place (2 lines, nothing else) -
    and every other file the checks here read is the deployed commit's byte for byte"""
    clone = _need(DEPLOYED, ASM_COMMIT)
    names = _git(clone, "diff", "--name-only", DEPLOYED, ASM_COMMIT).stdout.split()
    assert {n.split("glide3x/h5/", 1)[1] for n in names if n.startswith("glide3x/h5/")} == CHANGED
    assert all(n.startswith("glide3x/h5/") for n in names), names
    for ln in filter(None, _git(clone, "diff", "--numstat", DEPLOYED, ASM_COMMIT).stdout.splitlines()):
        added, removed, path = ln.split("\t")
        if path == "glide3x/h5/glide3/src/glfb.c":
            assert (added, removed) == ("2", "2"), ln
            continue
        assert removed == "0" and int(added) > 0, ln            # the branch only adds
    old, new = (src("glide3/src/glfb.c", c).splitlines() for c in (DEPLOYED, ASM_COMMIT))
    changed = [(a, b) for a, b in zip(old, new) if a != b]
    assert len(old) == len(new) and len(changed) == 2, changed  # in place: no __LINE__ moves
    for a, b in changed:                                        # `testl $1, %%edi` -> `$4` (H11)
        assert re.fullmatch(r"\s*testl\s+\$1, %%edi\s*\\n\\", a) and b == a.replace("$1,", "$4,"), (a, b)
    for rel in SAME_AS_DEPLOYED:
        assert blob(rel, DEPLOYED) is not None and blob(rel, DEPLOYED) == blob(rel, ASM_COMMIT), rel
    assert blob("glide3/src/h5partialrow.h", DEPLOYED) is None
    # gpci.c gains the CPU-PATH lines; the CPU dispatch itself is the deployed one
    region = lambda c: src("glide3/src/gpci.c", c).split("/* Default case - rasterization routines */", 1)[1] \
        .split("/* constant pool */", 1)[0]
    assert region(DEPLOYED) == region(ASM_COMMIT)


def test_tls64_guard_is_in_the_asm_commit_and_not_in_the_deployed_one():
    """1ac2d04 cherry-picked unchanged (383140a): an index the asm build cannot use
    (>= 64: xdrawtri.asm/xdraw3.asm read the GC at [fs:18h] + tlsOffset, inside the
    TEB's 64 inline slots only) or none at all withdraws every board, and grGlideInit
    stops before grSstSelect - the ICD then fails the context instead of the first
    triangle jumping through garbage while Glide holds the screen"""
    init = src("glide3/src/gthread.c").split("initThreadStorage( void )", 1)[1].split("\n}\n", 1)[0]
    assert ("if (_GlideRoot.tlsIndex == TLS_OUT_OF_INDEXES) {\n      _GlideRoot.hwConfig.num_sst = 0;\n"
            "      return;\n    }") in init
    asm_guard = init.split("#if GL_X86 && !USE_STANDARD_TLS_FUNC", 1)[1].split("#endif", 1)[0]
    assert "if (_GlideRoot.tlsIndex >= TLS_MINIMUM_AVAILABLE) {" in asm_guard
    assert "_GlideRoot.hwConfig.num_sst = 0;\n      return;" in asm_guard
    # compiled into the asm build: the C side's USE_STANDARD_TLS_FUNC is 0
    assert "#define USE_STANDARD_TLS_FUNC 0" in src("glide3/src/fxglide.h")
    gi = src("glide3/src/diglide.c").split("GR_DIENTRY(grGlideInit, void, (void))", 1)[1]
    i = gi.index("initThreadStorage();")
    assert gi.index("if (!_GlideRoot.hwConfig.num_sst) {", i) < gi.index("initCriticalSection();", i) \
        < gi.index("grSstSelect(0);", i)
    old = src("glide3/src/gthread.c", DEPLOYED).split("initThreadStorage( void )", 1)[1].split("\n}\n", 1)[0]
    assert "num_sst = 0" not in old and "TLS index higher than 64" in old     # 104fa84 only REPORTED it
    gd = src("glide3/src/diglide.c", DEPLOYED).split("GR_DIENTRY(grGlideInit, void, (void))", 1)[1]
    j = gd.index("initThreadStorage();")
    assert "num_sst" not in gd[j:gd.index("initCriticalSection();", j)]      # nothing between them in 104fa84


TLS_GUARD_MSG = b"the asm triangle setup reads TLS slots 0-63 only"
CPU_PATH_FMT = b"cpu: pid=%lu %.12s family %d model %d stepping %d features=0x%x "


def test_the_ab_dll_carries_the_guard_and_the_cpu_line_and_the_first_one_did_not():
    asm, c = EVID / "glide3x_h5_x86.dll", EVID / "glide3x_h5.dll"
    if not (asm.is_file() and c.is_file()):
        pytest.skip("evidence DLLs absent - the built-in guard NOT checked")
    a, cb = asm.read_bytes(), c.read_bytes()
    assert TLS_GUARD_MSG in a and CPU_PATH_FMT in a
    assert TLS_GUARD_MSG not in cb and CPU_PATH_FMT not in cb          # 104fa84's C build
    assert b"FX_GLIDE_NO_CPU_EXTENSIONS" in a and b"FX_GLIDE_NO_CPU_EXTENSIONS" not in cb
    # the first A/B DLL (08255677, 104fa84 unchanged; this directory at 2fb4f01b) had neither
    r = subprocess.run(["git", "-C", str(REPO), "show",
                        "2fb4f01b:voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/glide3x_h5_x86.dll"],
                       capture_output=True)
    if r.returncode != 0:
        pytest.skip("commit 2fb4f01b not in this clone - the first A/B DLL NOT compared")
    assert hashlib.md5(r.stdout).hexdigest() == "08255677c6f3727912633e094385eb32"
    assert TLS_GUARD_MSG not in r.stdout and CPU_PATH_FMT not in r.stdout


# --- 6. what the native partial-row test models is the source -----------------------------
def test_the_pinned_partialrow_header_is_the_asm_commits():
    assert (REPO / "tests" / "native" / "h5partialrow_pin.h").read_text() == src("glide3/src/h5partialrow.h")


GTEXDL_SELECTION = (            # grTexDownloadMipMapLevelPartialRowExt, in order (pr_select in the C test)
    "// We increment this\n  max_s++;",
    "width = max_s;",
    "if (bitsPerTexel == 8) min_s &= ~7;", "else if (bitsPerTexel == 16) min_s &= ~3;",
    "else if (bitsPerTexel == 32) min_s &= ~1;",
    "width -= min_s;",
    "if (bitsPerTexel == 8 && width == 3) width = (width+3)&(~3);",
    "else if (bitsPerTexel == 8 && width > 4) width = (width+7)&(~7);",
    "else if (bitsPerTexel == 16 && width > 2) width = (width+3)&(~3);",
    "else if (bitsPerTexel == 32 && width > 1) width = (width+1)&(~1);",
    "if (min_s + (int) width > real_width && real_width > min_s)", "width = real_width - min_s;",
    "if (!width) goto all_done;",
    "widthSel = (width >> 1);",
    "formatSel = 0;\n          max_s = width >> 3;", "formatSel = 1;\n          max_s = width >> 2;",
    "formatSel = 2;\n          max_s = width >> 1;", "formatSel = 3;\n          max_s = width;",
    "if (max_s <= 0) max_s = 1;",
    "if (widthSel > 3) widthSel = 4;",
    "widthSel = (FxU32) h5PartialRowWidthSel(formatSel, widthSel, (unsigned long) max_s);",
    "(*((*gc->archDispatchProcs.texDownloadProcs)[formatSel][widthSel]))",
)


@pytest.mark.parametrize("commit", ["asm", "deployed"])
def test_the_partial_row_selection_is_what_the_native_test_replicates(commit):
    c = ASM_COMMIT if commit == "asm" else DEPLOYED
    fn = src("glide3/src/gtexdl.c", c).split("GR_EXT_ENTRY(grTexDownloadMipMapLevelPartialRowExt", 1)[1]
    fn = fn.split("\nGR_", 1)[0]
    pos = 0
    for line in GTEXDL_SELECTION:
        if commit == "deployed" and "h5PartialRowWidthSel" in line:
            assert "h5PartialRowWidthSel" not in fn          # the old rule: no column fix at all
            continue
        pos = fn.index(line, pos)                            # present, and in this order
    if commit == "asm":
        assert '#include "h5partialrow.h"' in src("glide3/src/gtexdl.c")


KIND = {"D4_4": "_grTexDownload_Default_4_4", "D4_8": "_grTexDownload_Default_4_8",
        "D4_WIDE": "_grTexDownload_Default_4_WideS", "D8_1": "_grTexDownload_Default_8_1",
        "D8_2": "_grTexDownload_Default_8_2", "D8_4": "_grTexDownload_Default_8_4",
        "D8_WIDE": "_grTexDownload_Default_8_WideS", "D16_1": "_grTexDownload_Default_16_1",
        "D16_2": "_grTexDownload_Default_16_2", "D16_WIDE": "_grTexDownload_Default_16_WideS",
        "D32_1": "_grTexDownload_Default_32_1", "D32_WIDE": "_grTexDownload_Default_32_WideS",
        "NULLP": "_grTexDownload_null"}
ASM_X = {"ASM_X2": ("_grTexDownload_3DNow_MMX", "_grTexDownload_MMX", "_grTexDownload_SSE2_64"),
         "ASM_X4": ("_grTexDownload_SSE2_128",)}


def test_the_native_tests_proc_tables_are_gpcis():
    """tests/native/test_h5_partialrow_4bit.c models _texDownloadProcs as four CPU
    tables (C, 3DNow!, MMX, SSE2) and the null one; each entry must be the routine
    gpci.c puts there, and each asm routine the copy-width class the model gives it
    (xtexdl.asm: two dwords a step for 3DNow!/MMX/SSE2_64, four for SSE2_128)"""
    t = (REPO / "tests" / "native" / "test_h5_partialrow_4bit.c").read_text()
    model = re.findall(r"\b(D\d+_\w+|ASM_X\d|NULLP)\b",
                       t.split("static const enum rk procs[NTAB][4][5] = {", 1)[1].split("};", 1)[0])
    nulls = re.findall(r"\bNULLP\b", t.split("static const enum rk null_procs[4][5] = {", 1)[1].split("};", 1)[0])
    assert len(model) == 80 and len(nulls) == 20
    rows = _table_rows("static GrTexDownloadProc _texDownloadProcs[][4][5] =", ASM | {"GL_SSE2"}, 20)
    assert len(rows) == 5                                    # C, 3DNow!, MMX, SSE2, null
    for tab in range(4):
        for i, kind in enumerate(model[tab * 20:(tab + 1) * 20]):
            name = rows[tab][i]
            if kind in ASM_X:
                assert name in ASM_X[kind], (tab, i, kind, name)
            else:
                assert name == KIND[kind], (tab, i, kind, name)
    assert set(rows[4]) == {KIND["NULLP"]}


# --- 7. the CPU-PATH line is what ab_check.py parses -----------------------------------------
def _guarded_strings(body, array):
    """the string literals of `static const char *const <array>[] = {...}` with the #if guard
    each sits under"""
    part = body.split(f"{array}[] = {{", 1)[1].split("};", 1)[0]
    out, guard = [], None
    for line in part.splitlines():
        s = line.strip()
        m = re.match(r"#if (GL_\w+)", s)
        if m:
            guard = m.group(1)
        elif s.startswith("#endif"):
            guard = None
        else:
            out += [(guard, x) for x in re.findall(r'"([^"]*)"', s)]
    return out


def test_the_cpu_path_line_is_the_one_ab_check_parses_and_names_the_3dnow_routines():
    spec = importlib.util.spec_from_file_location("ab_check", EVID / "ab_check.py")
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    g = src("glide3/src/gpci.c")
    body = g.split("retroLogCpuPath(void)\n{", 1)[1].split("} /* retroLogCpuPath */", 1)[0]
    fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', body.split("sprintf(line,", 1)[1]
                             .split("(unsigned long) GetCurrentProcessId()", 1)[0])).replace("\\n", "\n")
    arch = [x for gd, x in _guarded_strings(body, "archRow") if gd in (None, *ASM)]
    tex = [x for gd, x in _guarded_strings(body, "texRow") if gd in (None, *ASM)]
    assert arch == ["x86 asm", "3DNow!", "SSE", "null"] and tex == ["C", "3DNow!+MMX", "MMX", "null"]
    dt = dict(re.findall(r"curDrawTrisProc == (\w+)\)\s*\n\s*dt = \"([^\"]+)\";", body))
    noext = re.search(r'retroNoCpuExt \? "([^"]+)" : ""', body).group(1)
    assert re.search(r'\(_GlideRoot\.CPUType\.os_support & _CPU_FEATURE_MMX\) \? "MMX" : "x87"', body)
    idx = lambda v: int(re.search(r"(\d+)\]?$", v).group(1))
    for features, suffix, want in ((ATHLON_XP, "", ab.EXPECT_AUTO), (set(), noext, ab.EXPECT_NOEXT)):
        state = _dispatch(ASM, features)[0]
        line = fmt % (1234, "AuthenticAMD", 6, 8, 1, 0x3b if features else 0, 0x3b if features else 0, suffix,
                      arch[idx(state["curTriProcs"])], dt[state["curDrawTrisProc"]],
                      arch[idx(state["curVertexListProcs"])], tex[idx(state["curTexProcs"])],
                      "MMX" if "_CPU_FEATURE_MMX" in features else "x87")
        m = ab.CPU_LINE.match(line.strip())
        assert m, line
        assert {k: m.group(k) for k in want} == want, line
        assert bool(m.group("noext")) == bool(suffix)
    # written once per process at init, to RETRO_GLIDE_MAPLOG from the PROCESS environment
    assert g.split("} /* _GlideInitEnvironment */", 1)[0].rstrip().endswith(
        "#if GL_X86 && (GLIDE_PLATFORM & GLIDE_OS_WIN32)\n  retroLogCpuPath();            /* [retro3dfx CPU-PATH] */\n#endif")
    mh = src("minihwc/minihwc.c")
    assert 'hwcLogCpuPath(const char *line)\n{\n  hwcLogLine("%s", line);\n}' in mh
    assert 'const char *path = getenv("RETRO_GLIDE_MAPLOG");' in mh.split("hwcLogLine(const char *fmt, ...)", 1)[1][:200]
