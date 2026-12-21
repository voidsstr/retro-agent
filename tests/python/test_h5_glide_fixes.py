"""Our h5 (Voodoo 4/5) Glide carries H1-H7 (voodoo-cleanroom README 16.1).

Fork voidsstr/retro3dfx-glide 839143c (2026-09-24). Verified on .124 (Voodoo 5
6000): glideprobe --noopen -> grGlideInit OK, 1 board, 4 chips, GR_HARDWARE
"Voodoo5 6000 (tm)". Before H1, grGlideInit itself faulted: the gcc inline asm
in getThreadValueFast read fs:[eax] with eax uninitialised (365 such reads in
the old DLL). Reads the fork clone under voodoo-cleanroom/build/ (gitignored),
and SKIPS loudly when it is absent - run build-stack.sh to fetch it.
"""
import os
import re
import subprocess
from pathlib import Path

import pytest

CR = Path(__file__).resolve().parents[2] / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
TREE = next((p / "build/retro3dfx-glide/glide3x/h5" for p in (CR, MAIN_CR)
             if (p / "build/retro3dfx-glide/glide3x/h5").is_dir()), None)


def src(rel):
    if TREE is None:
        pytest.skip("retro3dfx-glide clone absent - H1-H7 NOT checked (run build-stack.sh)")
    return (TREE / rel).read_text(errors="replace")


def test_h1_tls_accessor_uses_tlsgetvalue_not_fs_asm():
    h = src("glide3/src/fxglide.h")
    body = h.split("static __inline unsigned long getThreadValueFast (void)", 1)[1][:2500]
    gcc = body.split("#else", 1)[0]
    assert "TlsGetValue(_GlideRoot.tlsIndex)" in gcc
    assert h1_gcc_accessor_ok(gcc), "getThreadValueFast reads %fs without TLSFAST's gate - the H1 bug"


def h1_gcc_accessor_ok(gcc):
    """The gcc branch of getThreadValueFast is H1-safe when it has no %fs read at all (H1, 2026-09-24),
    or when its only %fs read is TLSFAST's (fork a4b432b, 2026-12-20): inside `if (_grTlsFast) {`,
    with the slot offset passed IN as an input operand from _GlideRoot.tlsOffset, and TlsGetValue
    still returned on every other path. H1's fault was a %fs read whose register nobody loaded."""
    if "%%fs" not in gcc:
        return True
    if gcc.count("%%fs") != 1 or "if (_grTlsFast)" not in gcc:
        return False
    gated = gcc.split("if (_grTlsFast)", 1)[1].split("}", 1)[0]
    return ("%%fs" in gated and '"r" (_GlideRoot.tlsOffset)' in gated
            and "%%fs" not in gcc.split("if (_grTlsFast)", 1)[0])


def test_h1_accessor_rule_passes_tlsfast_and_fails_the_h1_bug():
    """Both directions of h1_gcc_accessor_ok, on the texts it judges."""
    h1_fixed = " return (unsigned long) TlsGetValue(_GlideRoot.tlsIndex);\n}"
    tlsfast = (' if (_grTlsFast) {\n  unsigned long v;\n  __asm__ __volatile__ ("movl %%fs:(%1), %0" : "=r" (v) '
               ': "r" (_GlideRoot.tlsOffset) : "memory");\n  return v;\n }\n'
               " return (unsigned long) TlsGetValue(_GlideRoot.tlsIndex);\n}")
    h1_bug = (' unsigned long t;\n __asm__ __volatile__ ("movl %%fs:(%%eax), %0" : "=r" (t));\n return t;\n}')
    ungated = (' unsigned long v;\n __asm__ __volatile__ ("movl %%fs:(%1), %0" : "=r" (v) '
               ': "r" (_GlideRoot.tlsOffset));\n return v;\n}')
    assert h1_gcc_accessor_ok(h1_fixed) and h1_gcc_accessor_ok(tlsfast)
    assert not h1_gcc_accessor_ok(h1_bug) and not h1_gcc_accessor_ok(ungated)


def test_h4_slave_regs_checked_and_zero_base_refused():
    c = src("minihwc/minihwc.c")
    blk = c.split("ctxReq.which = HWCEXT_GET_SLAVE_REGS", 1)[1][:1600]
    assert "memset(&ctxRes, 0, sizeof(ctxRes))" in blk
    assert "slaveRegRes.Regs[0] == 0" in blk


def test_h5_sli_aa_result_is_recorded():
    assert "retVal = ExtEscape" in src("minihwc/minihwc.c").split("HWCEXT_SLI_AA_REQUEST ;", 1)[1][:3000]


def test_sli_aa_request_is_traced_by_one_helper_call_just_before_the_escape():
    """Fork AA-TRACE (2026-09-27): the SLI/AA request is written to the step
    trace, flushed, before the escape that programs every chip. That dump sat
    inline and pushed the escape out of the window above (3241 chars); it is
    one call to a static helper now, between the request and the escape."""
    c = src("minihwc/minihwc.c")
    after = c.split("HWCEXT_SLI_AA_REQUEST ;", 1)[1]
    call = after.index("hwcTraceSliAAReq(&ctxReq);")
    esc = after.index("retVal = ExtEscape")
    assert call < esc
    # nothing that reaches the hardware between the trace and the escape
    assert "ExtEscape" not in after[call:esc] and "HWC_IO_" not in after[call:esc]
    assert "static void\nhwcTraceSliAAReq(const hwcExtRequest_t *q)" in c
    # and the trace line itself is on the disk before the call returns
    body = c.split("\nhwcTrace(const char *step, FxU32 reg, FxU32 val)", 1)[1][:900]
    assert "fflush(f);" in body and "FlushFileBuffers(" in body


def test_h6_xp_escape_probed_and_h7_bpp_condition():
    assert "EXT_HWC_WXP, sizeof(ctxReq)" in src("minihwc/minihwc.c")
    g = src("glide3/src/gpci.c")
    assert "outputBpp != 32 &&" in g and "outputBpp != 32 ||" not in g


TEB_READ = re.compile(r"mov\s+%fs:\((%e[a-z]{2})\),%e[a-z]{2}")
LOAD_GLOBAL = re.compile(r"mov\s+0x([0-9a-f]+),(%e[a-z]{2})\s*$")
FUNC = re.compile(r"^[0-9a-f]+ <([^>]+)>:\s*$")


def raw_teb_reads(dis_lines, gate_addr=None):
    """(crt, tlsfast, bad) TEB reads in an objdump -d listing. crt: the C runtime's own (the TEB
    self-pointer at fs:0x18, in a CRT function). tlsfast: a read whose register the instruction
    before loaded from ONE global (TLSFAST's _GlideRoot.tlsOffset), in a function that tests the
    _grTlsFast gate. bad: anything else - H1's fault was `mov %fs:(%eax),%eax` with eax loaded by
    nobody (365 such reads)."""
    crt, ok, bad, offsets = [], [], [], set()
    starts = [i for i, l in enumerate(dis_lines) if FUNC.match(l)]
    def func_of(i):
        s = max((x for x in starts if x <= i), default=0)
        e = min((x for x in starts if x > i), default=len(dis_lines))
        return FUNC.match(dis_lines[s]).group(1) if FUNC.match(dis_lines[s]) else "", dis_lines[s:e]
    for i, l in enumerate(dis_lines):
        m = TEB_READ.search(l)
        if not m:
            continue
        name, body = func_of(i)
        prev = dis_lines[i - 1] if i else ""
        if "$0x18," in prev and "CRT" in name.upper():
            crt.append(i)
            continue
        lg = LOAD_GLOBAL.search(prev)
        gated = gate_addr is not None and any(("0x%x" % gate_addr) in b for b in body)
        if lg and lg.group(2) == m.group(1) and gated:
            ok.append(i)
            offsets.add(lg.group(1))
        else:
            bad.append(i)
    if len(offsets) > 1:              # every TLSFAST read loads the SAME global
        bad.extend(ok)
        ok = []
    return crt, ok, bad


def tlsfast_gate_addr(dll):
    """The VMA of __grTlsFast in a built DLL, from its symbol and section tables (None: no gate)."""
    h = subprocess.run(["i686-w64-mingw32-objdump", "-h", str(dll)], capture_output=True, text=True).stdout
    vma = {int(m.group(1)) + 1: int(m.group(2), 16)
           for m in re.finditer(r"^\s*(\d+)\s+\S+\s+[0-9a-f]+\s+([0-9a-f]+)", h, re.M)}
    t = subprocess.run(["i686-w64-mingw32-objdump", "-t", str(dll)], capture_output=True, text=True).stdout
    m = re.search(r"\(sec\s+(\d+)\).*\(nx \d\) 0x([0-9a-f]+) __grTlsFast$", t, re.M)
    return vma[int(m.group(1))] + int(m.group(2), 16) if m and int(m.group(1)) in vma else None


def test_built_dll_has_no_raw_teb_tls_reads():
    dll = next((p / "out/glide3x_h5.dll" for p in (CR, MAIN_CR) if (p / "out/glide3x_h5.dll").exists()), None)
    if dll is None or not shutil_which("i686-w64-mingw32-objdump"):
        pytest.skip("no built glide3x_h5.dll or objdump - artifact NOT checked")
    dis = subprocess.run(["i686-w64-mingw32-objdump", "-d", str(dll)], capture_output=True, text=True).stdout
    crt, tlsfast, bad = raw_teb_reads(dis.splitlines(), tlsfast_gate_addr(dll))
    # 2 = the C runtime's own reads, same as the working h3 build; 365 = the H1 bug.
    # A TLSFAST build (2026-12-21: 094i 877684c2 has 2 + 375) passes only when every other
    # read is TLSFAST's gated load.
    assert len(crt) <= 2 and not bad, f"{len(bad)} TEB read(s) that are neither the CRT's nor TLSFAST's"


def test_teb_read_classifier_passes_tlsfast_and_fails_the_h1_bug():
    """raw_teb_reads on hand-made listings: TLSFAST's shape passes, H1's (no load of the register)
    and a hard-coded offset fail, and two different offset globals fail."""
    crt = ["63041000 <__CRT_INIT@12>:", "63041028:\tb8 18 00 00 00\tmov    $0x18,%eax",
           "6304102d:\t64 8b 00\tmov    %fs:(%eax),%eax"]
    fast = ["63041500 <_grGet@12>:", "6304156b:\ta1 90 a8 17 63\tmov    0x6317a890,%eax",
            "63041570:\t85 c0\ttest   %eax,%eax", "63041578:\ta1 48 70 0b 63\tmov    0x630b7048,%eax",
            "6304157d:\t64 8b 00\tmov    %fs:(%eax),%eax"]
    h1 = ["63041600 <_grGetString@4>:", "63041610:\t55\tpush   %ebp",
          "63041611:\t64 8b 00\tmov    %fs:(%eax),%eax"]
    hard = ["63041700 <_grFoo@4>:", "63041701:\ta1 90 a8 17 63\tmov    0x6317a890,%eax",
            "63041706:\tb8 10 0e 00 00\tmov    $0xe10,%eax", "6304170b:\t64 8b 00\tmov    %fs:(%eax),%eax"]
    other = ["63041800 <_grBar@4>:", "63041801:\ta1 90 a8 17 63\tmov    0x6317a890,%eax",
             "63041806:\ta1 4c 70 0b 63\tmov    0x630b704c,%eax", "6304180b:\t64 8b 00\tmov    %fs:(%eax),%eax"]
    g = 0x6317a890
    assert raw_teb_reads(crt + fast, g) == ([2], [7], [])
    assert raw_teb_reads(crt + h1, g)[2] == [5]                     # H1: nobody loaded eax
    assert raw_teb_reads(fast, None)[2] == [4]                      # no gate in the DLL
    assert raw_teb_reads(fast + hard, g)[2] == [8]                  # a hard-coded slot offset
    assert raw_teb_reads(fast + other, g)[1] == []                  # two offset globals: neither passes


def shutil_which(x):
    import shutil
    return shutil.which(x)


def test_g3_fifo_and_idle_spins_are_bounded():
    f = src("glide3/src/fifo.c")
    assert "stuckPolls > 4000000UL" in f and "roomToReadPtr = blockSize;" in f
    g = src("glide3/src/gsst.c")
    assert "busyPolls > 4000000UL" in g


def test_audit_fixes_2026_09_24_are_in_the_source():
    """The pre-flight audit of the board-open path (see
    tests/native/test_h5_glide_guards.c for the logic mirrors)."""
    c = src("minihwc/minihwc.c")
    # bounded idle wait that reports, and both callers act on it
    assert "FxBool hwcIdleHardwareWithTimeout(hwcBoardInfo *bInfo)" in c
    assert "if (!hwcIdleHardwareWithTimeout(bInfo)) {" in c
    assert c.count("if (!hwcIdleHardwareWithTimeout(bInfo))") == 2
    assert "goto hwcRestoreVideo_release;" in c and "hwcRestoreVideo_release:" in c
    assert "timeout >= 1000000000" not in c
    # FX_GLIDE_NUM_CHIPS only as 1 or the real count, at every override site
    assert c.count("hwcClampNumChipsOverride(") == 4        # definition + 3 sites
    # mappings validated before the first MMIO
    assert "if (!hwcValidateMappings(bInfo))" in c
    assert "mbi.Type != MEM_MAPPED" in c


def test_h6_escape_field_is_32_bit():
    h = src("minihwc/minihwc.h")
    assert re.search(r"^\s*FxI32 hwcEscape ;", h, re.M)
    assert "FxI16/*FxI32*/ hwcEscape" not in h


def test_a_refused_board_is_skipped_not_touched():
    g = src("glide3/src/gpci.c")
    blk = g.split("if (!hwcMapBoard(bInfo, HWC_BASE_ADDR_MASK)) {", 1)[1][:400]
    assert "continue;" in blk.split("}", 1)[0]


def test_swap_pending_bookkeeping_is_bounded_and_in_range():
    g = src("glide3/src/gglide.c")        # Latin-1 file: src() reads with errors='replace'
    assert "for(i = MAX_BUFF_PENDING; i >= 0; --i)" not in g
    assert g.count("for(i = MAX_BUFF_PENDING - 1; i >= 0; --i)") == 3
    assert g.count("++swapSpins > 4000000UL") == 2
    assert "++stableTries < 1000" in g and "++stableTries < 2000" in g


# --- asm triangle-setup build: offsets from the TARGET, not the host --------
# Fork c41b50d (2026-09-25). fxgasm.c prints GrGC offsets by being RUN; on this
# 64-bit host that made every one of the 50 offsets the asm reads wrong
# (kTriProcOffset 0x95c0 for 0x9558). fxgasm_cross.sh folds them with the
# i686 compiler instead; its output matched fxgasm.exe run on .124 value for
# value, and the USE_X86=1 DLL built from it rendered Quake II on the V5 6000.

_OFF_RE = re.compile(r'^\s*OFFSET\s*\(\s*(\w+)\s*,\s*([\w.\[\]]+)\s*,\s*"(\w+)', re.M)


def test_build_stack_builds_the_asm_variant_with_target_offsets():
    bs = (CR / "build-stack.sh").read_text()
    h5 = bs.split("H5ARGS=(", 1)[1].split(")", 1)[0]
    assert "FXGASM_CROSS=1" in h5
    assert "USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1" in bs
    assert "glide3x_h5_x86.dll" in bs
    assert "USE_SSE2=1" not in bs.split("H5ARGS=(", 1)[1]     # no fleet Voodoo box has SSE2
    mk = src("glide3/src/Makefile.mingw")
    assert "ifeq ($(FXGASM_CROSS),1)" in mk and "sh fxgasm_cross.sh" in mk


def test_fxgasm_cross_offsets_are_the_i686_layout(tmp_path):
    import shutil
    cc = shutil.which("i686-w64-mingw32-gcc")
    if TREE is None or cc is None or not (TREE / "glide3/src/fxgasm_cross.sh").exists():
        pytest.skip("fork clone / fxgasm_cross.sh / i686 gcc absent - asm offsets NOT checked")
    s = TREE / "glide3/src"
    for f in ("fxgasm.c", "fxgasm_cross.sh"):
        shutil.copy(s / f, tmp_path / f)
    inc = " ".join(f"-I{p}" for p in (s, TREE / "incsrc", TREE / "minihwc",
                                       TREE.parent / "swlibs/fxmisc", TREE.parent / "swlibs/newpci/pcilib",
                                       TREE.parent / "swlibs/fxmemmap", TREE.parent / "swlibs/texus2/lib"))
    flags = (f"-m32 {inc} -D__WIN32__ -DFX_DLL_ENABLE -DHWC_ACCESS_DDRAW=1 -DHWC_EXT_INIT=1 "
             "-DGLIDE_ALT_TAB=1 -DBETA=1 -DHWC_MINIVDD_HACK=1 -DWIN40COMPAT=1 -DWINXP_ALT_TAB_FIX=1 "
             "-DWINXP_SAFER_ALT_TAB_FIX=1 -DNEED_MSGFILE_ASSIGN -UWINNT -DGLIDE3 -DGLIDE3_ALPHA "
             "-DGLIDE_HW_TRI_SETUP=1 -DGLIDE_INIT_HWC -DGLIDE_PACKED_RGB=0 -DGLIDE_PACKET3_TRI_SETUP=1 "
             "-DGLIDE_TRI_CULLING=1 -DUSE_PACKET_FIFO=1 -DGLIDE_CHECK_CONTEXT -DH3 -DFX_GLIDE_H5_CSIM=1 "
             "-DFX_GLIDE_NAPALM=1 -DGL_AMD3D -DGL_MMX -DGL_SSE -DGL_X86")
    r = subprocess.run(["sh", "fxgasm_cross.sh", cc, flags], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    gen = dict(re.findall(r"^(\w+)\tequ ([0-9a-f]{8})h$", (tmp_path / "fxgasm.h").read_text(), re.M))
    inl = dict(re.findall(r"^#define (k\w+) (0x[0-9A-Fa-f]+)", (tmp_path / "fxinline.h").read_text(), re.M))
    assert len(gen) >= 40 and "fifoPtr" in gen and "kTriProcOffset" in inl
    # Every OFFSET() in fxgasm.c, asserted against offsetof() in a 32-bit compile.
    body = (s / "fxgasm.c").read_text(errors="replace")
    checks = []
    for inst, path, name in _OFF_RE.findall(body):
        if name in gen:
            typ = {"gc": "GrGC", "gr": "struct _GlideRoot_s"}.get(inst)
            if typ:
                checks.append(f"_Static_assert(__builtin_offsetof({typ}, {path}) == 0x{gen[name]}, \"{name}\");")
    assert len(checks) >= 40
    checks.append(f"_Static_assert(__builtin_offsetof(struct GrGC_s, triSetupProc) == {inl['kTriProcOffset'].rstrip('UL')}, \"kTriProcOffset\");")
    checks.append(f"_Static_assert(__builtin_offsetof(GrGC, lostContext) == {inl['kLostContextOffset'].rstrip('UL')}, \"kLostContextOffset\");")
    (tmp_path / "chk.c").write_text('#include <stddef.h>\n#include <glide.h>\n#include "fxglide.h"\n' + "\n".join(checks) + "\n")
    r = subprocess.run([cc] + flags.split() + ["-fsyntax-only", "chk.c"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]


# --- fork 5439bb8 (2026-09-25): the "hang in grGlideInit" was a hidden dialog --
def test_a_callback_installed_before_grglideinit_survives_it():
    g = src("glide3/src/gpci.c")
    blk = g.split("dBorca - play safe", 1)[1][:1200]
    assert "if (!GrErrorCallback)" in blk
    assert blk.index("if (!GrErrorCallback)") < blk.index("grErrorSetCallback(_grErrorDefaultCallback)")


def test_default_fatal_box_is_in_front_and_logged():
    e = src("glide3/src/gerror.c")
    body = e.split("_grErrorDefaultCallback( const char *s, FxBool fatal )", 1)[1][:1500]
    assert "MB_TOPMOST" in body and "MB_SETFOREGROUND" in body
    assert 'getenv("RETRO_GLIDE_MAPLOG")' in body


def test_unmap_falls_back_to_the_pid_the_mapping_was_filed_under():
    c = src("minihwc/minihwc.c")
    for fn in ("hwcUnmapMemory() ", "hwcUnmapMemory9x(hwcBoardInfo *bInfo) "):
        body = c.split(fn, 1)[1][:2500]
        assert "contextHandle\n" in body.replace(" ", "").replace("?", "\n") or "contextHandle" in body
        assert "procHandle;" in body or ": hInfo.boardInfo[i].procHandle" in body
        assert "hwcLogLine(\"UNMAP" in body
    assert 'hwcLogLine("REFUSED pid=%lu %s\\n"' in c


def test_partial_row_ext_aligns_min_s_and_is_advertised():
    """Fork (2026-09-25): the row extension's min_s masks kept one bit; fixed,
    and the Glide says so with RETRO3DFX_PARTIALROW so an ICD only sends sub-row
    patches to a Glide that gets them right."""
    g = src("glide3/src/gtexdl.c")
    body = g.split("GR_EXT_ENTRY(grTexDownloadMipMapLevelPartialRowExt", 1)[1][:12000]
    assert "min_s &= ~7;" in body and "min_s &= ~3;" in body and "min_s &= ~1;" in body
    for bad in ("min_s &= 8;", "min_s &= 4;", "min_s &= 2;"):
        assert bad not in body
    assert "width = real_width - min_s;" in body
    assert "RETRO3DFX_PARTIALROW" in src("glide3/src/diget.c").split("#define NAPALM_EXT_STR", 1)[1][:120]


# ---- SAMEMODE-TRUECOLOR (fork branch retro3dfx-samemode 104fa84, 2026-12-14) -------------
# The "DDraw communication hack" asked DirectDraw for 8 bpp whenever Glide's
# resolution equalled the saved desktop's. On vcr-kmd that 8 bpp PDEV's palette
# shares colour-table bank 0 with the Glide overlay: the most likely cause of the
# inverted colours in Quake III on .124 (vcr-kmd include/vcr_palguard.h). The
# depth rule runs in tests/native/test_h5_glide_guards.c (samemode_*), and this
# test ties that copy to the shipped function, so the two cannot drift apart.
SAMEMODE_SUBJECT = "SAMEMODE-TRUECOLOR"
GUARDS_C = Path(__file__).resolve().parents[1] / "native" / "test_h5_glide_guards.c"


def _clone_subjects():
    """Commit subjects of the clone's checked-out line. Whether the fix has
    landed is decided by its CONTENT and its subject, never one SHA: a rebase
    or cherry-pick onto glide-devel-sezero changes the SHA, and a SHA gate
    would then skip forever while saying the clone 'predates' the fix."""
    root = TREE.parents[1]
    r = subprocess.run(["git", "-C", str(root), "log", "--format=%s", "-n", "2000", "HEAD"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def _c_function(text, head):
    i = text.index(head)
    return text[i:text.index("\n}\n", i) + 2]


def _normalised(fn, name):
    fn = fn.replace(name, "F").replace("FxU32", "uint32_t").replace("static", "")
    return " ".join(fn.split())


def test_samemode_hack_asks_for_a_truecolour_depth_not_8bpp():
    if TREE is None:
        pytest.skip("retro3dfx-glide clone absent - SAMEMODE-TRUECOLOR NOT checked")
    w = src("minihwc/win_mode.c")
    landed_subject = SAMEMODE_SUBJECT in _clone_subjects()
    if "hwcSameModeBpp" not in w:
        # a clone whose history names the fix but whose source lacks it was REVERTED
        assert not landed_subject, ("win_mode.c lacks hwcSameModeBpp although the clone's "
                                    "history carries SAMEMODE-TRUECOLOR - the fix was reverted")
        pytest.skip(f"the retro3dfx-glide clone at {TREE.parents[1]} predates SAMEMODE-TRUECOLOR "
                    "(branch retro3dfx-samemode) - NOT checked")
    hack = w.split("/* KoolSmoky - what would happen if we run from 8bpp? */", 1)[1][:1500]
    assert "bpp = 8;" not in hack
    assert "bpp = hwcSameModeBpp(deskBpp, glideBpp, 0, forced);" in hack
    assert "deskBpp = devMode.dmBitsPerPel;" in hack
    # the forcing variable is the process environment only - never hwcGetenv's
    # registry fallback, which would steer every Glide program on the box
    forced = w.split("sameModeForced(void)", 1)[1][:200]
    assert 'getenv("FX_GLIDE_SAMEMODE_BPP")' in forced and "GETENV" not in forced
    # a first choice DirectDraw does not list falls to the next candidate
    after = w.split("[retro3dfx SAMEMODE-TRUECOLOR] the same-mode depth DirectDraw does not", 1)[1][:1200]
    assert "hwcSameModeBpp(deskBpp, glideBpp, k, forced)" in after
    assert "IDirectDraw2_EnumDisplayModes(" in after
    # the native test's copy IS the shipped rule (review, 2026-12-14): an edit to
    # one that is not made to the other fails here
    shipped = _normalised(_c_function(w, "static FxU32\nhwcSameModeBpp("), "hwcSameModeBpp")
    mirror = _normalised(_c_function(GUARDS_C.read_text(), "static uint32_t samemode_new("),
                         "samemode_new")
    assert shipped == mirror, "tests/native/test_h5_glide_guards.c samemode_new() no longer " \
                              "mirrors win_mode.c hwcSameModeBpp()"
