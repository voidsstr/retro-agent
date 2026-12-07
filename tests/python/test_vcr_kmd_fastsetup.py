"""vcr-kmd: the Direct3D vertex diet - Diag\\D3DFastSetup (designs G48 + G58
parts A and B, 2026-12-07, clean-room lane; DEFAULT OFF, NOT YET RUN ON SILICON).

Why: System Shock 2 on .124 (1024x768x16, one chip, the profile counters of
D3DFeat bit 1) spent 21.95 ms of a 31.3 ms frame in the Direct3D calls, 3.86 ms
of it waiting on 3912 PCI FIFO status reads for ~1058 triangles: one uncached
status read before every vertex, then up to 15 uncached register writes.
  bit 1 (0x02) the FIFO credit: one status read pays for every write it found
               room for above the low-water reserve (include/vcr_fifocredit.h);
  bit 0 (0x01) the colour as ONE packed sARGB write, not four floats;
  bit 4 (0x10) TMU1 takes W from W0: sSetupMode W1 clear, no sOow1
               (include/vcr_vtxplan.h);
  bit 5 (0x20) verify the credit at every take; bit 6 (0x40) no reserve.
The header arithmetic is native (tests/native/test_vcr_kmd_fifocredit.c,
test_vcr_kmd_vtxplan.c). This file pins the WIRING in the true sources, and
runs the TRUE vertex path - vcrdd_3d.c's builder and emitter, vcrdd_2d.c's
room loops and arming, vcrdd_d3d.c's vtx_plan - on the host beside the FROZEN
c41a4608 vertex(), VcrDd3dTriangle and VcrDdRoom (the build before it), both
driving one model chip whose every register write and status read is traced:
with the switch 0 the two traces are the same, write for write and read for
read.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"


def _read(rel):
    return (KMD / rel).read_text(encoding="latin-1")


def _code(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _fn(src, sig):
    i = src.index(sig)
    return src[i:src.index("\n}\n", i) + 3]


IOH = _read("include/vcr_ioctl.h")
FCH = _read("include/vcr_fifocredit.h")
VPH = _read("include/vcr_vtxplan.h")
DDH = _code(_read("display/vcrdd.h"))
D2D = _read("display/vcrdd_2d.c")
E3D = _read("display/vcrdd_3d.c")
D3H = _read("display/vcrdd_3d.h")
D3D = _read("display/vcrdd_d3d.c")
MPC = _read("miniport/vcrmp.c")
MPH = _read("miniport/vcrmp.h")
README = _read("README.md")


# ---- the switch ---------------------------------------------------------------------------

def test_the_switch_is_one_boot_time_word_off_by_default():
    # read once, at boot, in VcrFindAdapter, default 0 - and only passed on
    fa = MPC[MPC.index("static VP_STATUS NTAPI VcrFindAdapter("):]
    fa = fa[:fa.index("hwinfo(x);")]
    assert 'x->d3dfastsetup = VcrDiagGet(L"D3DFastSetup", 0);' in fa
    reads = sum(_code(f.read_text(encoding="latin-1")).count('L"D3DFastSetup"')
                for f in (KMD / "miniport").glob("*.c"))
    assert reads == 1, reads
    assert "VCR_FS_" not in _code("".join(f.read_text(encoding="latin-1")
                                          for f in (KMD / "miniport").glob("*.[ch]")))
    assert "ULONG     d3dfastsetup;" in MPH
    fill = _code(_fn(MPC, "static void fill_info("))
    assert "v->d3d_fastsetup = x->d3dfastsetup;" in fill
    # an APPENDED vcr_info field, the last one, after the log gate's
    info = IOH[IOH.index("typedef struct vcr_info {"):IOH.index("} vcr_info;")]
    fields = [ln.split() for ln in _code(info).splitlines() if ln.strip().endswith(";")]
    assert fields[-2:] == [["vcr_u32", "log_send;"], ["vcr_u32", "d3d_fastsetup;"]]
    # no vcr_info flag bit for it (the M0.1 rule: switch words are fields)
    assert "FASTSETUP" not in "".join(re.findall(r"#define VCR_INFO_F_\w+[^\n]*", IOH)).upper()


def test_the_bits_are_allocated_once_in_the_table():
    # perf.md P3's order; G49's 2/3 and G58 part C's 7 reserved; defined in
    # vcr_ioctl.h alone and documented in its M0.1 table
    bits = dict((n, int(v, 16)) for n, v in re.findall(r"#define (VCR_FS_\w+)\s+(0x[0-9a-f]+)u\b", IOH))
    assert bits == {"VCR_FS_PACKED": 0x01, "VCR_FS_CREDIT": 0x02, "VCR_FS_STRIP": 0x04,
                    "VCR_FS_AUTOSTRIP": 0x08, "VCR_FS_W1SHARE": 0x10, "VCR_FS_VERIFY": 0x20,
                    "VCR_FS_NORESERVE": 0x40, "VCR_FS_PRUNE": 0x80}
    table = IOH[IOH.index("Diag\\D3DFastSetup  ONE DWORD"):IOH.index("*   lab ")]
    for bit, name in ((0, "VCR_FS_PACKED"), (1, "VCR_FS_CREDIT"), (2, "VCR_FS_STRIP, reserved"),
                      (3, "VCR_FS_AUTOSTRIP, reserved"), (4, "VCR_FS_W1SHARE"),
                      (5, "VCR_FS_VERIFY"), (6, "VCR_FS_NORESERVE"), (7, "VCR_FS_PRUNE, reserved")):
        assert re.search(rf"bit {bit}\s+{name}", table), name
    assert "bits 8-31     free" in table
    defined = re.compile(r"#\s*define\s+(VCR_FS_\w+)")
    files = [f for part in ("include", "miniport", "display", "common", "tools")
             for f in (KMD / part).rglob("*.[ch]")] + list((REPO / "tests" / "native").glob("*.[ch]"))
    elsewhere = [(f.name, m) for f in files if f.name != "vcr_ioctl.h"
                 for m in defined.findall(f.read_text(encoding="latin-1"))]
    assert not elsewhere, elsewhere
    # 513 what 33-36, the next free one documented past them
    assert "33-36: Diag\\D3DFastSetup" in IOH and "next free 513 what 37" in IOH


def test_the_display_dll_arms_it_after_the_window_and_never_unarmed():
    init = re.sub(r"[ \t]+\n", "\n", _code(_fn(D2D, "void VcrDd2dInit(VCR_PDEV *pd)")))
    # cleared first, the word read through VCR_INFO_HAS (an older miniport's
    # shorter vcr_info arms nothing), armed only once the window is mapped
    order = [init.index(s) for s in (
        "pd->d3d_fast = 0;", "IOCTL_VCR_INFO",
        "fastword = VCR_INFO_HAS(info, d3d_fastsetup) ? info.d3d_fastsetup : 0;",
        "pd->pjRegs = (PUCHAR)r.VirtualAddress;", "pd->g2d_ok = pd->g2d_disabled",
        "if (fastword)\n        fast_arm(pd, fastword);")]
    assert order == sorted(order), order
    # the early return (no register window) comes before the arming: nothing armed
    assert init.index("2D in software") < init.index("fast_arm(pd, fastword);")
    arm = _code(_fn(D2D, "static void fast_arm(VCR_PDEV *pd, ULONG word)"))
    # IMPLEMENTED bits only, on an engine that is on; VERIFY/NORESERVE only with the credit
    assert "ULONG fast = pd->g2d_ok ? word & VCR_FS_IMPLEMENTED : 0;" in arm
    assert "if (!(fast & VCR_FS_CREDIT))\n        fast &= ~(VCR_FS_VERIFY | VCR_FS_NORESERVE);" in arm
    # any chip: no napalm gate on the arming (the mark's WIDTH is per chip)
    assert "pd->d3d_fast = fast;" in arm and "napalm ? 0x1fu : 0x0fu" in arm
    assert not re.search(r"if \([^)]*napalm", arm)
    # pciInit0 read ONLY with the credit armed (and a reserve wanted)
    pci = arm.index("rd(pd, VCR_R_PCIINIT0)")
    guard = arm.rfind("if (", 0, pci)
    assert arm[guard:pci].startswith("if ((fast & VCR_FS_CREDIT) && !(fast & VCR_FS_NORESERVE))")
    assert arm.count("rd(") == 1
    # every write to d3d_fast in the display DLL
    sets = sorted((f.name, m.group(0)) for f in (KMD / "display").glob("*.c")
                  for m in re.finditer(r"\bd3d_fast\s*(=[^=]|\|=|&=|\+\+)[^;]*;",
                                       _code(f.read_text(encoding="latin-1"))))
    assert sets == [("vcrdd_2d.c", "d3d_fast = 0;"), ("vcrdd_2d.c", "d3d_fast = fast;")], sets
    # appended LAST to the PDEV, after the profile counters
    pdev = DDH[DDH.index("typedef struct VCR_PDEV {"):DDH.index("} VCR_PDEV;")]
    fields = [ln.split() for ln in pdev.splitlines() if ln.strip().endswith(";")]
    assert fields[-4:] == [["ULONG", "prof_on;"], ["vcr_prof", "prof;"], ["ULONG", "d3d_fast;"],
                           ["vcr_credit", "cr;"]]


# ---- the proven path, with the switch 0 ----------------------------------------------------

def test_every_3d_room_check_goes_through_one_function():
    code = _code(E3D)
    assert "VcrDdRoom(" not in code
    # the same n as the proven driver at every site (G48 1.1: each over-reserves)
    asks = re.findall(r"VcrDd3dRoom\(pd, ([^)]+)\)", code)
    assert asks == ["n > 7 ? n : 7", "12", "8", "4", "5", "4", "3", "3", "2", "n", "0", "1", "7",
                    "n - i < 8 ? n - i : 8"], asks
    # and only the 3D emitters call it
    for f in (KMD / "display").glob("*.c"):
        if f.name in ("vcrdd_3d.c", "vcrdd_2d.c"):
            continue
        assert "VcrDd3dRoom(" not in _code(f.read_text(encoding="latin-1")), f.name


def test_the_proven_vertex_path_is_unchanged_with_the_switch_off():
    emit = _code(_fn(E3D, "static BOOL emit(VCR_PDEV *pd, const vcr_regw *w, ULONG n)"))
    off = emit[emit.index("if (!(pd->d3d_fast & VCR_FS_CREDIT)) {"):]
    off = off[:off.index("return TRUE;\n    }") + len("return TRUE;\n    }")]
    assert re.sub(r"\s+", " ", off) == (
        "if (!(pd->d3d_fast & VCR_FS_CREDIT)) { if (!VcrDd3dRoom(pd, n)) return FALSE; "
        "for (i = 0; i < n; i++) w3(pd, w[i].off, w[i].val); return TRUE; }")
    # the off test is emit's first statement
    assert emit.index("if (!(pd->d3d_fast & VCR_FS_CREDIT))") < emit.index("vcr_cr_charge")
    # the builder names the registers in the proven order, the command last
    seq = _code(_fn(E3D, "static ULONG vertex_seq("))
    regs = re.findall(r"w[uf]\(&q, (V3D_\w+|cmd)", seq)
    assert regs == ["V3D_SVX", "V3D_SVY", "V3D_SARGB", "V3D_SRED", "V3D_SGREEN", "V3D_SBLUE",
                    "V3D_SALPHA", "V3D_SVZ", "V3D_SOOWFBI", "V3D_SOOWFBI", "V3D_SOOW0", "V3D_SSOW0",
                    "V3D_STOW0", "V3D_SOOW1", "V3D_SSOW1", "V3D_STOW1", "cmd"], regs
    # every optional write is guarded by the sSetupMode bit, never d->textured
    assert "d->textured" not in seq
    for guard, regs_in in (("if (sm & SM_Z)", "V3D_SVZ"), ("if (sm & SM_W0)", "V3D_SOOW0"),
                           ("if (sm & SM_W1)", "V3D_SOOW1"), ("if (sm & SM_ST0) {", "V3D_SSOW0"),
                           ("if (sm & SM_ST1) {", "V3D_SSOW1"), ("if (sm & SM_WFBI) {", "V3D_SOOWFBI")):
        assert seq.index(guard) < seq.index(regs_in), guard
    assert "ULONG sm = d->sm;" in seq
    # the triangle: BEGIN after the first vertex, DRAW after the other two
    tri = _code(_fn(E3D, "BOOL VcrDd3dTriangle("))
    assert re.findall(r"vertex_seq\(d, (\w), (V3D_\w+), w\)", tri) == [
        ("a", "V3D_SBEGINTRICMD"), ("b", "V3D_SDRAWTRICMD"), ("c", "V3D_SDRAWTRICMD")]
    assert tri.index("pd->g2d_busy = 1;") > tri.rindex("emit(")
    assert "vcr_regw w[VCR_VTX_SEQ_MAX];" in tri


def test_setup_mode_and_vertex_payload_have_one_owner():
    plan = _code(_fn(D3D, "static void vtx_plan(dp2walk *w)"))
    assert "c->regs.setupMode = vcr_vtx_setup(c->regs.setupMode, fast, &f);" in plan
    order = [plan.index(s) for s in ("c->regs.setupMode = vcr_vtx_setup(",
                                     "w->d.sm = c->regs.setupMode & VCR_SM_PARAMS;",
                                     "w->d.packed = (fast & VCR_FS_PACKED) != 0;",
                                     "w->d.vwords = vcr_vtx_words(w->d.sm, w->d.packed);")]
    assert order == sorted(order)
    assert "f.tmu_own_w = 0;" in plan and "f.wfbi_is_rhw = !w->d.fog_vertex;" in plan
    # prepare(): after the texture-coordinate and fog edits, right before the
    # state send - the only place sm/packed/vwords are written
    prep = _code(_fn(D3D, "static BOOL prepare(dp2walk *w)"))
    assert prep.index("w->d.fog_vertex = c->fog_vertex && w->d.spec_off;") < \
        prep.index("vtx_plan(w);") < prep.index("VcrDd3dState(c->pd, &c->regs)")
    assert prep.index("c->regs.setupMode &= ~(SM_W0 | SM_ST0 | SM_W1 | SM_ST1);") < prep.index("vtx_plan(w);")
    for field in ("sm", "packed", "vwords"):
        writers = [m.group(0) for m in re.finditer(rf"\bd\.{field}\s*=[^=]", _code(D3D))]
        assert len(writers) == 1, (field, writers)
        assert re.search(rf"\bd->{field}\s*=[^=]", _code(E3D)) is None, field
    assert "ULONG sm;" in D3H and "ULONG packed;" in D3H and "ULONG vwords;" in D3H


# ---- the credit ---------------------------------------------------------------------------

def test_any_other_writer_voids_the_credit():
    code = _code(D2D)
    for sig in ("BOOL VcrDdRoom(VCR_PDEV *pd, ULONG n)", "void VcrDd2dSync(VCR_PDEV *pd)",
                "static void give_up(VCR_PDEV *pd, ULONG why, ULONG status)"):
        body = _fn(code, sig)
        first = body[body.index("{") + 1:].strip()
        decls = re.match(r"(?:(?:ULONG|vcr_cyc)[^;]*;\s*)*", first).end()
        assert first[decls:].startswith("vcr_cr_drop(&pd->cr);"), sig
    sync = _fn(code, "void VcrDd2dSync(VCR_PDEV *pd)")
    assert sync.index("vcr_cr_drop(&pd->cr);") < sync.index("if (!pd->g2d_busy)")
    reset = _fn(code, "void VcrDdEngineWasReset(VCR_PDEV *pd, ULONG idle)")
    assert "vcr_cr_drop(&pd->cr);" in reset and "pd->cr.full = pd->g2d_fifo_full;" in reset
    # DrawPrimitives2 and Clear2 - the ORIGINAL functions, not the timed
    # wrappers: dropped at the entry and before the final return; the only
    # other return is the bad-context one, before anything is written
    d3d = re.sub(r"[ \t]+\n", "\n", _code(D3D))
    for sig in ("static DWORD APIENTRY D3d_DrawPrimitives2(LPD3DNTHAL_DRAWPRIMITIVES2DATA p)",
                "static DWORD APIENTRY D3d_Clear2(LPD3DNTHAL_CLEAR2DATA p)"):
        body = _fn(d3d, sig)
        assert body.count("vcr_cr_drop(&c->pd->cr);") == 2, sig
        entry = body.index("if (c)\n        vcr_cr_drop(&c->pd->cr);")
        assert entry < body.index("D3DNTHAL_CONTEXT_BAD"), sig
        assert body.index("EngRestoreFloatingPointState(c->fpu);") < \
            body.rindex("vcr_cr_drop(&c->pd->cr);") < body.rindex("return DDHAL_DRIVER_HANDLED;"), sig
        assert body.count("return ") == 2, sig
    for sig in ("static DWORD APIENTRY D3d_DrawPrimitives2Timed(", "static DWORD APIENTRY D3d_Clear2Timed("):
        assert "vcr_cr_" not in _fn(d3d, sig)
    # the credit is CHARGED only by the 3D emitters (emit, VcrDd3dRoom)
    charges = sorted(f.name for f in (KMD / "display").glob("*.c")
                     if "vcr_cr_charge(" in _code(f.read_text(encoding="latin-1")))
    assert charges == ["vcrdd_2d.c", "vcrdd_3d.c"], charges
    assert "vcr_cr_charge(" in _fn(code, "BOOL VcrDd3dRoom(VCR_PDEV *pd, ULONG n)")


def test_the_credit_give_up_is_the_old_give_up():
    room = _code(_fn(D2D, "BOOL VcrDd3dRoom(VCR_PDEV *pd, ULONG n)"))
    # off: the proven loop, read for read, counting
    assert room.index("if (!(fast & VCR_FS_CREDIT))\n        return room_loop(pd, n, &pd->cr);") < \
        room.index("vcr_cr_charge")
    # armed: a given-up engine answers FALSE before any charge (the "returns
    # at once after a give-up" fix VcrDdRoom has always had)
    assert room.index("if (!pd->g2d_ok) {") < room.index("vcr_cr_charge(&pd->cr, n)")
    # SPIN_CAP reads, then the same give-up, reason 1
    assert "for (i = 0; i < SPIN_CAP; i++) {" in room
    assert room.index("for (i = 0; i < SPIN_CAP; i++)") < room.index("give_up(pd, 1, s);")
    assert room.count("give_up(") == 1
    # verify: checked on the FIRST read of a take, before the refill acts on it
    assert "if (i == 0 && (fast & VCR_FS_VERIFY) && !vcr_cr_honest(&pd->cr, s & ST_FIFO_FREE))" in room
    assert room.index("vcr_cr_honest") < room.index("vcr_cr_refill")
    # room_loop is VcrDdRoom's loop as it was proven (frozen below), plus counters
    loop = _code(_fn(D2D, "static BOOL room_loop(VCR_PDEV *pd, ULONG n, vcr_credit *k)"))
    old = re.sub(r"\s+", " ", _code(OLD_ROOM)).strip()
    new = re.sub(r"\s+", " ", loop).strip()
    new = re.sub(r" if \(k\) \{[^}]*\}", "", new)
    new = new.replace(" if (k) k->reads += SPIN_CAP;", "")
    assert new.replace("static BOOL room_loop(VCR_PDEV *pd, ULONG n, vcr_credit *k)",
                       "BOOL VcrDdRoom(VCR_PDEV *pd, ULONG n)") == old


def test_the_header_is_integer_only_and_win32_free():
    for name, src in (("vcr_fifocredit.h", FCH), ("vcr_vtxplan.h", VPH)):
        code = _code(src)
        for bad in ("float", "double", "#include <w", "ULONG", "pjRegs", "volatile"):
            assert bad not in code, (name, bad)
    # the floats stay in the one FPU object: the builder lives in vcrdd_3d.c
    for f in (KMD / "display").glob("*.c"):
        if f.name == "vcrdd_3d.c":
            continue
        assert "vertex_seq" not in _code(f.read_text(encoding="latin-1")), f.name


def test_the_log_lines_fit_the_ring():
    width = int(re.search(r"#define VCR_LOG_MSG_LEN\s+(\d+)", _read("include/vcr_log.h")).group(1)) - 1
    lit = r'"(?:[^"\\]|\\.)*"'

    def fmt_of(src, what):
        m = re.search(r"VCR_EV_DD_D3D, " + str(what) + r",[^\"]*?((?:" + lit + r"\s*)+),", src, re.S)
        assert m, what
        return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1))).replace("\\\\", "\\")

    armed = fmt_of(D2D, 33)
    worst = 0
    for fast in range(0x80):
        for rsv in (0, 9, 31):
            s = armed % (fast, "ON" if fast & 2 else "off", rsv, "ON" if fast & 0x20 else "off",
                         "ON" if fast & 1 else "off", "ON" if fast & 0x10 else "off")
            worst = max(worst, len(s))
    assert worst <= width, worst
    big = 4294967295
    assert len(fmt_of(D3D, 34) % (32, big, big, big, big)) <= width
    assert len(fmt_of(D3D, 35) % (32, big, big, 0x73)) <= width
    assert len(fmt_of(D2D, 36) % (4, big, 31, big, 31)) <= width
    # the four codes are used once each, past the profile report's 28-32
    for what in (33, 34, 35, 36):
        n = sum(len(re.findall(rf"VCR_EV_DD_D3D, {what},", _code(f.read_text(encoding="latin-1"))))
                for f in (KMD / "display").glob("*.c"))
        assert n == 1, what


def test_the_context_lines_are_logged_only_when_armed():
    fl = _code(_fn(D3D, "static void fast_log(vcr_d3dctx *c)"))
    first = fl.index("if (!pd || !(pd->d3d_fast || pd->prof_on))\n        return;")
    assert first < fl.index("VcrDd(")
    gone = _code(_fn(D3D, "static void ctx_free(vcr_d3dctx *c)"))
    assert gone.index("context %u gone") < gone.index("fast_log(c);") < gone.index("VcrDd2dSync(c->pd);")
    cc = _code(_fn(D3D, "static DWORD APIENTRY D3d_ContextCreate("))
    for n in ("reads", "waits", "entries", "misses"):
        assert f"g_ctx[i].cr_{n}0 = pd->cr.{n};" in cc
    assert cc.index("memset(&g_ctx[i], 0, sizeof g_ctx[i]);") < cc.index("g_ctx[i].cr_reads0")
    # the payload: counted on a SENT triangle, by both triangle paths, saturating
    pl = _code(_fn(D3D, "static void payload(dp2walk *w)"))
    assert "ULONG add = 3 * (w->d.vwords + 1);" in pl and "0xffffffffu - add" in pl
    for f in ("static void tri(", "static const UCHAR *imm_tri("):
        body = _code(_fn(D3D, f))
        assert body.index("w->c->tris++;") < body.index("payload(w);")


def test_the_readme_and_the_tests_readme_say_it():
    row = next(ln for ln in README.splitlines() if ln.startswith("| `D3DFastSetup` |"))
    assert "default OFF" in row and "NOT yet run on silicon" in row
    for s in ("0x02", "0x13", "0x22", "513 what 33", "pciInit0"):
        assert s in row, s
    tr = (REPO / "tests" / "README.md").read_text()
    assert "native/test_vcr_kmd_fifocredit.c" in tr and "native/test_vcr_kmd_vtxplan.c" in tr
    assert "python/test_vcr_kmd_fastsetup.py" in tr


# ---- the true source on the host, beside the build before it ------------------------------

# c41a4608 (the build before G48/G58): display/vcrdd_3d.c vertex() and
# VcrDd3dTriangle, display/vcrdd_2d.c VcrDdRoom - VERBATIM; the harness renames
# them (old_vertex, old_triangle, old_room, old_wf) to run beside today's
OLD_VERTEX = r'''
static BOOL vertex(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *v)
{
    const float *p = (const float *)v;          /* x, y, z, rhw: D3DFVF_XYZRHW */
    float oow = p[3];
    ULONG argb = d->diff_off ? *(const ULONG *)(v + d->diff_off) : 0xffffffffu;
    if (!VcrDdRoom(pd, 9 + (d->textured ? 3 : 0) + (d->textured1 ? 3 : 0)))
        return FALSE;
    wf(pd, V3D_SVX, p[0] + d->xy_bias);
    wf(pd, V3D_SVY, p[1] + d->xy_bias);
    /* The colour as four FLOATS (0..255), as 3dfx's h5 Glide feeds the setup
     * unit (built GLIDE_PACKED_RGB=0: sRed/sGreen/sBlue/sAlpha, gxdraw.c);
     * the vendor's D3D HAL sends the packed D3DCOLOR, and both work. (A
     * gouraud failure on .124 was blamed on sARGB first; it was the missing
     * PARMADJUST - vcrdd_d3d.c compute_regs.) */
    wf(pd, V3D_SRED, (float)((argb >> 16) & 0xff));
    wf(pd, V3D_SGREEN, (float)((argb >> 8) & 0xff));
    wf(pd, V3D_SBLUE, (float)(argb & 0xff));
    wf(pd, V3D_SALPHA, (float)(argb >> 24));
    wf(pd, V3D_SVZ, p[2] * d->z_scale);
    if (d->fog_vertex) {
        /* the fog factor rides in the specular alpha (255 = no fog): the
         * chip's fog table is a ramp, and 1/W is chosen to land on it */
        ULONG sa = (*(const ULONG *)(v + d->spec_off)) >> 24;
        wf(pd, V3D_SOOWFBI, vcr_fog_ramp_oow(1.0f - (float)sa * (1.0f / 255.0f)));
    } else {
        wf(pd, V3D_SOOWFBI, oow);
    }
    if (d->textured) {
        const float *uv = (const float *)(v + d->tex_off);
        wf(pd, V3D_SOOW0, oow);
        wf(pd, V3D_SSOW0, uv[0] * d->s_scale * oow);
        wf(pd, V3D_STOW0, uv[1] * d->t_scale * oow);
    }
    if (d->textured1) {
        const float *uv = (const float *)(v + d->tex1_off);
        wf(pd, V3D_SOOW1, oow);
        wf(pd, V3D_SSOW1, uv[0] * d->s_scale1 * oow);
        wf(pd, V3D_STOW1, uv[1] * d->t_scale1 * oow);
    }
    return TRUE;
}

BOOL VcrDd3dTriangle(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b,
                     const UCHAR *c)
{
    if (!vertex(pd, d, a))
        return FALSE;
    w3(pd, V3D_SBEGINTRICMD, 0);
    if (!vertex(pd, d, b))
        return FALSE;
    w3(pd, V3D_SDRAWTRICMD, 0);
    if (!vertex(pd, d, c))
        return FALSE;
    w3(pd, V3D_SDRAWTRICMD, 0);
    pd->g2d_busy = 1;
    return TRUE;
}
'''

OLD_ROOM = r'''
/* room for n register writes in the PCI FIFO (the 3D engine uses it too) */
BOOL VcrDdRoom(VCR_PDEV *pd, ULONG n)
{
    ULONG i, s = 0;
    vcr_cyc t0 = 0;
    /* the engine was given up (a FIFO that never drained or never went idle):
     * every caller checked g2d_ok when its batch began, so without this the
     * rest of a D3D batch spun a whole SPIN_CAP on EVERY triangle after the
     * give-up - seconds per batch on a wedged chip */
    if (!pd->g2d_ok)
        return FALSE;
    if (pd->prof_on)            /* D3DFeat bit 1: the clock only, nothing else */
        t0 = vcr_rdtsc();
    for (i = 0; i < SPIN_CAP; i++) {
        s = rd(pd, 0);
        if ((s & ST_FIFO_FREE) >= n) {
            if (pd->prof_on) {
                pd->prof.room_reads += i + 1;
                vcr_prof_add(&pd->prof, VCR_PROF_ROOM, vcr_rdtsc() - t0);
            }
            return TRUE;
        }
    }
    give_up(pd, 1, s);
    return FALSE;
}
'''.strip("\n")


def _old_code():
    room = OLD_ROOM.replace("BOOL VcrDdRoom(VCR_PDEV *pd, ULONG n)", "static BOOL old_room(VCR_PDEV *pd, ULONG n)")
    vtx = (OLD_VERTEX.replace("static BOOL vertex(", "static BOOL old_vertex(")
           .replace("!vertex(pd", "!old_vertex(pd").replace("wf(pd, ", "old_wf(pd, ")
           .replace("!VcrDdRoom(pd", "!old_room(pd")
           .replace("BOOL VcrDd3dTriangle(", "static BOOL old_triangle("))
    return room + "\n" + vtx


HARNESS = r'''
/* Diag\\D3DFastSetup's vertex path from its TRUE source (pasted in below by
 * tests/python/test_vcr_kmd_fastsetup.py) beside the FROZEN c41a4608 one,
 * both driving one model chip: a 31-entry PCI FIFO whose status reads return
 * the empty count, that retires an entry every `period` accesses (0 = at
 * once) and can stall. Every register write and status read is traced */
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include "vcr_fmt.c"
#include "vcr_fog.c"
#include "vcr_log.h"
#include "vcr_events.h"
#include "vcr_3dseq.h"
#include "vcr_prof.h"
#include "vcr_fifocredit.h"
#include "vcr_vtxplan.h"

typedef unsigned int ULONG;
typedef unsigned int DWORD;
typedef unsigned char UCHAR;
typedef int BOOL;
typedef void *PVOID;
typedef void *PDD_SURFACE_LOCAL;
typedef void *PDD_DIRECTDRAW_LOCAL;
#define TRUE 1
#define FALSE 0
/*@CONSTS@*/

typedef struct VCR_PDEV {
    ULONG g2d_ok, g2d_busy, g2d_fifo_full, napalm, prof_on, d3d_fast;
    vcr_prof prof;
    vcr_credit cr;
} VCR_PDEV;
/*@TYPES@*/

#define DEPTH 31u
#define MARK 10u
#define TRMAX 65536
enum { T_W = 1, T_R = 2 };
typedef struct { int k; ULONG off, val; } tr_ent;
static tr_ent tr[TRMAX];
static int ntr;
static ULONG used, period, tick, stalled, nzone, minfree, reg_pciinit0;
static void tr_add(int k, ULONG off, ULONG val)
{ if (ntr < TRMAX) { tr[ntr].k = k; tr[ntr].off = off; tr[ntr].val = val; } ntr++; }
static void chip_tick(void)
{ if (stalled) return;
  if (!period) { used = 0; return; }
  if (++tick >= period) { tick = 0; if (used) used--; } }
/* the register window: status (offset 0) = the empty count; pciInit0 */
static ULONG rd(VCR_PDEV *pd, ULONG off)
{ ULONG s = DEPTH - used; (void)pd;
  if (off == VCR_R_PCIINIT0) { tr_add(T_R, off, reg_pciinit0); return reg_pciinit0; }
  tr_add(T_R, off, s); chip_tick(); return s; }
/* chip 0's 3D block: one PCI FIFO entry each; a write that finds fewer
 * empty entries than the mark is one the chip would RETRY */
static void w3(VCR_PDEV *pd, ULONG off, ULONG v)
{ ULONG fr = DEPTH - used; (void)pd;
  if (fr < minfree) minfree = fr;
  if (fr < MARK) nzone++;
  if (fr) used++;
  tr_add(T_W, off, v); chip_tick(); }
/* the give-up (vcrdd_2d.c give_up: its first statement drops the credit -
 * pinned above; the guard and the log are not this harness's) */
static int give_ups;
static void give_up(VCR_PDEV *pd, ULONG why, ULONG status)
{ (void)why; (void)status; vcr_cr_drop(&pd->cr); pd->g2d_ok = 0; give_ups++; }
/* the log: what the ring keeps (msg) */
typedef struct { ULONG lv, code, a, b, c, d; char msg[VCR_LOG_MSG_LEN]; char full[512]; } log_ent;
static log_ent lg[16];
static int nlogs;
static void VcrDd(ULONG lv, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...)
{ va_list ap; log_ent *e = &lg[nlogs < 16 ? nlogs : 15];
  e->lv = lv; e->code = code; e->a = a; e->b = b; e->c = c; e->d = d;
  va_start(ap, fmt); vcr_vsnprintf(e->msg, sizeof e->msg, fmt, ap); va_end(ap);
  va_start(ap, fmt); vcr_vsnprintf(e->full, sizeof e->full, fmt, ap); va_end(ap);
  nlogs++; }

/*@FUNCS@*/

/* the build before it, verbatim, renamed */
static void old_wf(VCR_PDEV *pd, ULONG off, float f)
{ union { float f; ULONG u; } x; x.f = f; w3(pd, off, x.u); }
/*@OLD@*/

static int fails;
#define CHECK(c) do { if (!(c)) { printf("  FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

/* XYZRHW | DIFFUSE | SPECULAR | TEX2: 40 bytes */
typedef struct { float x, y, z, rhw; ULONG diff, spec; float u0, v0, u1, v1; } vtx;
#define NV 192
static vtx V[NV];
static VCR_PDEV P;
static vcr_d3dctx C;
static dp2walk W;
static tr_ent ref[TRMAX];
static int nref;

static void verts(void)
{ int i;
  for (i = 0; i < NV; i++) {
    V[i].x = 10.0f + (float)i * 3.25f; V[i].y = 200.0f - (float)i * 0.75f;
    V[i].z = (float)(i % 97) / 96.0f; V[i].rhw = 1.0f / (1.0f + (float)(i % 13) * 0.37f);
    V[i].diff = 0x01000000u * (ULONG)((i * 37) & 0xff) + 0x00010000u * (ULONG)((i * 11) & 0xff) +
                0x00000100u * (ULONG)((255 - i) & 0xff) + (ULONG)((i * 5) & 0xff);
    V[i].spec = (ULONG)((i * 23) & 0xff) << 24;
    V[i].u0 = (float)i / 50.0f; V[i].v0 = 1.0f - (float)i / 80.0f;
    V[i].u1 = (float)(i % 7) * 0.31f; V[i].v1 = (float)(i % 5) * 0.47f; } }
static void world(ULONG fast, ULONG per)
{ memset(&P, 0, sizeof P); P.g2d_ok = 1; P.g2d_fifo_full = DEPTH; P.napalm = 1; P.d3d_fast = fast;
  P.cr.full = DEPTH; P.cr.reserve = (fast & VCR_FS_NORESERVE) ? 0 : MARK;
  used = tick = stalled = nzone = 0; period = per; minfree = DEPTH; ntr = 0; give_ups = 0; nlogs = 0;
  reg_pciinit0 = 0x01841328u; }
static ULONG sm_of(int stages)
{ return SM_RGB | SM_A | SM_Z | SM_WFBI | (stages ? SM_W0 | SM_ST0 : 0) |
         (stages > 1 ? SM_W1 | SM_ST1 : 0) | SM_CULL | SM_CULL_NEGATIVE; }
/* what prepare() leaves in the draw for these vertices, then vtx_plan()'s plan */
static void draw_of(vcr3d_draw *d, int stages, int fog, int diffuse)
{ memset(d, 0, sizeof *d);
  d->diff_off = diffuse ? 16 : 0; d->spec_off = 20; d->tex_off = 24; d->tex1_off = 32;
  d->textured = stages >= 1; d->textured1 = stages >= 2; d->fog_vertex = fog;
  d->s_scale = 256.0f; d->t_scale = 128.0f; d->s_scale1 = 64.0f; d->t_scale1 = 256.0f;
  d->xy_bias = 0.5f; d->z_scale = 65535.0f;
  memset(&C, 0, sizeof C); memset(&W, 0, sizeof W);
  C.pd = &P; C.regs.setupMode = sm_of(stages); W.c = &C; W.d = *d;
  vtx_plan(&W);
  *d = W.d; }
static int count(int k) { int i, n = 0; for (i = 0; i < ntr && i < TRMAX; i++) n += tr[i].k == k; return n; }
static void keep(void) { memcpy(ref, tr, sizeof(tr_ent) * (size_t)(ntr < TRMAX ? ntr : TRMAX)); nref = ntr; }
static const UCHAR *vx(int i) { return (const UCHAR *)&V[i % NV]; }
/* ntri triangles through the OLD path, or the NEW one */
static int run_old(int stages, int fog, int diffuse, ULONG per, int ntri)
{ vcr3d_draw d; int t, ok = 1; world(0, per); draw_of(&d, stages, fog, diffuse);
  for (t = 0; t < ntri && ok; t++) ok = old_triangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2));
  return ok; }
static int run_new(ULONG fast, int stages, int fog, int diffuse, ULONG per, int ntri)
{ vcr3d_draw d; int t, ok = 1; world(fast, per); draw_of(&d, stages, fog, diffuse);
  for (t = 0; t < ntri && ok; t++) ok = VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2));
  return ok; }
static int same_all(void)
{ int i; if (ntr != nref) return 0;
  for (i = 0; i < ntr && i < TRMAX; i++)
    if (tr[i].k != ref[i].k || tr[i].off != ref[i].off || tr[i].val != ref[i].val) return 0;
  return 1; }
/* the writes of the trace, with the expected transport-free edits applied to
 * the reference: packed - the four colour floats become one sARGB of the
 * colour they encode; w1 - no sOow1 */
static int same_writes(int packed, int w1)
{ int i = 0, j = 0;
  while (1) {
    while (i < nref && ref[i].k != T_W) i++;
    while (j < ntr && tr[j].k != T_W) j++;
    if (i >= nref || j >= ntr) return i >= nref && j >= ntr;
    if (w1 && ref[i].off == V3D_SOOW1) { i++; continue; }
    if (packed && ref[i].off == V3D_SRED) {
      union { float f; ULONG u; } r, g, b, a; ULONG argb;
      if (i + 3 >= nref || ref[i + 3].off != V3D_SALPHA) return 0;
      r.u = ref[i].val; g.u = ref[i + 1].val; b.u = ref[i + 2].val; a.u = ref[i + 3].val;
      argb = ((ULONG)a.f << 24) | ((ULONG)r.f << 16) | ((ULONG)g.f << 8) | (ULONG)b.f;
      if (tr[j].off != V3D_SARGB || tr[j].val != argb) return 0;
      i += 4; j++; continue; }
    if (tr[j].off != ref[i].off || tr[j].val != ref[i].val) return 0;
    i++; j++; } }

int main(void)
{
    int st, fog, dif, per, k, n, w;
    static const ULONG pers[3] = { 0, 3, 7 };
    verts();

    /* 1. D3DFastSetup 0 is the proven traffic: every write AND every status
     * read, in order, for 0/1/2 stages, with and without vertex fog and a
     * diffuse colour, on a chip that keeps up and on two that do not (the
     * room loop then spins) */
    for (st = 0; st < 3; st++) for (fog = 0; fog < 2; fog++) for (dif = 0; dif < 2; dif++)
      for (per = 0; per < 3; per++) {
        CHECK(run_old(st, fog, dif, pers[per], 64)); keep();
        CHECK(run_new(0, st, fog, dif, pers[per], 64));
        CHECK(same_all());
        CHECK(P.g2d_busy == 1);
        CHECK((int)P.cr.reads == count(T_R));           /* the 3D reads, counted in both modes */
        CHECK(P.cr.entries == 64u * 3u * (9u + 3u * (ULONG)st));
        if (!pers[per]) CHECK(count(T_R) == 3 * 64);     /* three reads a triangle */
      }
    printf("OFF_SAME 1\n");

    /* 2. the profile counters count the 3D reads in both modes */
    for (k = 0; k < 2; k++) {
        run_new(k ? VCR_FS_CREDIT : 0, 2, 0, 1, 3, 64);
        P.prof_on = 1; P.prof.room_reads = 0; ntr = 0;
        { vcr3d_draw d; int t; draw_of(&d, 2, 0, 1);
          for (t = 0; t < 32; t++) VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2)); }
        CHECK((int)P.prof.room_reads == count(T_R));
        CHECK(P.prof.c[VCR_PROF_ROOM].n > 0);
    }

    /* 3. the credit (0x02): the same writes, fewer reads, never below the mark */
    for (st = 0; st < 3; st++) for (per = 0; per < 3; per++) {
        run_old(st, 1, 1, pers[per], 64); keep();
        CHECK(run_new(VCR_FS_CREDIT, st, 1, 1, pers[per], 64));
        CHECK(same_writes(0, 0));
        CHECK(nzone == 0 && minfree >= MARK);
        CHECK((int)P.cr.reads == count(T_R));
        /* a chip that keeps up: far fewer reads. A slow one is the bottleneck
         * either way - the proven path then writes into the retry zone (a
         * stall this model does not charge), the credit waits above the mark */
        if (!pers[per]) {
            CHECK(count(T_R) < nref - 64 * 3 * (9 + 3 * st));
            n = 64 * 3 * (9 + 3 * st);
            CHECK(count(T_R) == (n + 20) / 21);            /* one read per 21 writes */
            CHECK(P.cr.waits == 0);
        }
    }
    run_new(VCR_FS_CREDIT, 2, 0, 1, 0, 64);
    printf("CREDIT_READS_2STAGE %d %d\n", count(T_R), count(T_W));

    /* 4. packed (0x01): one sARGB of the colour the floats encoded, nothing
     * else changed; the room asked for is the shorter vertex */
    for (st = 0; st < 3; st++) for (dif = 0; dif < 2; dif++) {
        run_old(st, 0, dif, 0, 64); keep();
        CHECK(run_new(VCR_FS_PACKED, st, 0, dif, 0, 64));
        CHECK(same_writes(1, 0));
        CHECK(count(T_R) == 3 * 64);                       /* the proven transport: a read a vertex */
        CHECK(count(T_W) == 64 * 3 * (6 + 3 * st));
    }
    /* the raw D3DCOLOR, and white with no diffuse */
    run_new(VCR_FS_PACKED, 0, 0, 1, 0, 1);
    CHECK(tr[3].k == T_W && tr[3].off == V3D_SARGB && tr[3].val == V[0].diff);
    run_new(VCR_FS_PACKED, 0, 0, 0, 0, 1);
    CHECK(tr[3].off == V3D_SARGB && tr[3].val == 0xffffffffu);

    /* 5. TMU1's W from W0 (0x10): sSetupMode W1 clear and no sOow1, together */
    run_old(2, 0, 1, 0, 64); keep();
    CHECK(run_new(VCR_FS_W1SHARE, 2, 0, 1, 0, 64));
    CHECK(same_writes(0, 1));
    CHECK(!(C.regs.setupMode & SM_W1) && (C.regs.setupMode & SM_ST1) && (C.regs.setupMode & SM_W0));
    CHECK((C.regs.setupMode & ~VCR_SM_PARAMS) == (SM_CULL | SM_CULL_NEGATIVE));
    CHECK(count(T_W) == 64 * 3 * 14);
    run_new(VCR_FS_W1SHARE, 1, 0, 1, 0, 1);              /* one stage: nothing to share */
    CHECK(C.regs.setupMode == sm_of(1));

    /* 6. the vertex diet, 0x13: 33 writes a two-stage triangle, ceil(33/21) reads */
    run_old(2, 0, 1, 0, 64); keep();
    CHECK(run_new(VCR_FS_CREDIT | VCR_FS_PACKED | VCR_FS_W1SHARE, 2, 0, 1, 0, 64));
    CHECK(same_writes(1, 1));
    CHECK(count(T_W) == 64 * 33);
    CHECK(count(T_R) == (64 * 33 + 20) / 21);
    printf("DIET_2STAGE %d %d %d %d\n", nref - 3 * 64, 3 * 64, count(T_W), count(T_R));

    /* 7. verify (0x22): a checked read before every vertex, no miss with no
     * other writer, the same writes */
    for (per = 0; per < 3; per++) {
        run_old(2, 1, 1, pers[per], 64); keep();
        CHECK(run_new(VCR_FS_CREDIT | VCR_FS_VERIFY, 2, 1, 1, pers[per], 64));
        CHECK(same_writes(0, 0) && P.cr.misses == 0 && nzone == 0 && nlogs == 0);
    }
    /* entries written behind its back: the next vertex's read misses, logs
     * once (513 what 36, whole in the ring), and acts on what it read */
    { vcr3d_draw d; world(VCR_FS_CREDIT | VCR_FS_VERIFY, 2); draw_of(&d, 2, 0, 1);
      CHECK(VcrDd3dTriangle(&P, &d, vx(0), vx(1), vx(2)));
      used += (DEPTH - used) - (P.cr.credit + P.cr.held) + 1;   /* another writer */
      CHECK(VcrDd3dTriangle(&P, &d, vx(3), vx(4), vx(5)));
      CHECK(P.cr.misses == 1 && nlogs == 1 && lg[0].code == VCR_EV_DD_D3D && lg[0].a == 36);
      CHECK(lg[0].lv == VCR_LV_WARN && strcmp(lg[0].msg, lg[0].full) == 0);
      CHECK(nzone == 0);
      printf("MISS %s\n", lg[0].msg); }

    /* 8. another writer voids the credit: VcrDdRoom (the 2D engine) drops it
     * and the next 3D take reads */
    run_new(VCR_FS_CREDIT, 2, 0, 1, 0, 1);
    CHECK(P.cr.credit > 0);
    n = count(T_R);
    CHECK(VcrDdRoom(&P, 5));
    CHECK(P.cr.credit == 0 && P.cr.held == 0 && count(T_R) == n + 1);
    { vcr3d_draw d; draw_of(&d, 2, 0, 1); n = count(T_R);
      CHECK(VcrDd3dTriangle(&P, &d, vx(3), vx(4), vx(5)));
      CHECK(count(T_R) > n); }
    /* VcrDdRoom itself is the proven loop: its reads are the old one's */
    world(0, 3); used = 25;
    CHECK(old_room(&P, 15)); keep();
    world(VCR_FS_CREDIT, 3); used = 25;
    CHECK(VcrDdRoom(&P, 15));
    CHECK(same_all());

    /* 9. a stalled chip: the credit path gives up after SPIN_CAP reads of one
     * take, with the give-up the proven path has, and holds no credit after;
     * the next triangle on the given-up engine reads nothing at all */
    { vcr3d_draw d; ULONG r0; int ok = 1, t;
      world(VCR_FS_CREDIT, 0); draw_of(&d, 2, 0, 1); stalled = 1;
      for (t = 0; t < 8 && ok; t++) { r0 = P.cr.reads; ok = VcrDd3dTriangle(&P, &d, vx(0), vx(1), vx(2)); }
      CHECK(!ok && give_ups == 1 && P.g2d_ok == 0 && P.cr.credit == 0);
      CHECK(P.cr.reads - r0 >= (ULONG)SPIN_CAP);
      /* our last write arrived with MARK + 1 empty and left exactly MARK: one
       * entry to spare under the spec's "fewer than the mark" (G48 4.1) */
      CHECK(nzone == 0 && minfree == MARK + 1 && DEPTH - used == MARK);
      n = ntr; w = count(T_W);
      CHECK(!VcrDd3dTriangle(&P, &d, vx(3), vx(4), vx(5)) && ntr == n && give_ups == 1);
      CHECK(count(T_W) == w);
      /* the proven path on the same stall: the same single give-up, after its SPIN_CAP */
      world(0, 0); draw_of(&d, 2, 0, 1); stalled = 1; ok = 1;
      for (t = 0; t < 8 && ok; t++) ok = VcrDd3dTriangle(&P, &d, vx(0), vx(1), vx(2));
      CHECK(!ok && give_ups == 1 && P.g2d_ok == 0);
      run_old(2, 0, 1, 0, 0); stalled = 1; ok = 1;
      { vcr3d_draw o; draw_of(&o, 2, 0, 1);
        for (t = 0; t < 8 && ok; t++) ok = old_triangle(&P, &o, vx(0), vx(1), vx(2)); }
      CHECK(!ok && give_ups == 1); }

    /* 10. the arming (vcrdd_2d.c fast_arm): the implemented bits only, on an
     * engine that is on; pciInit0 read only with the credit; the line whole */
    world(0, 0); fast_arm(&P, VCR_FS_CREDIT | VCR_FS_PACKED | VCR_FS_W1SHARE);
    CHECK(P.d3d_fast == 0x13u && P.cr.reserve == 10 && P.cr.full == DEPTH);
    CHECK(count(T_R) == 1 && tr[0].off == VCR_R_PCIINIT0);
    CHECK(nlogs == 1 && lg[0].code == VCR_EV_DD_D3D && lg[0].a == 33 && lg[0].b == 0x13u &&
          lg[0].c == 0x13u && lg[0].d == 10);
    CHECK(strcmp(lg[0].msg, lg[0].full) == 0);
    printf("ARMED %s\n", lg[0].msg);
    world(0, 0); fast_arm(&P, VCR_FS_PACKED | VCR_FS_W1SHARE | VCR_FS_VERIFY | 0x8c);
    CHECK(P.d3d_fast == 0x11u && count(T_R) == 0 && P.cr.reserve == 0);   /* no credit: no read */
    CHECK(lg[0].c == (VCR_FS_PACKED | VCR_FS_W1SHARE | VCR_FS_VERIFY | 0x8cu));
    world(0, 0); fast_arm(&P, VCR_FS_CREDIT | VCR_FS_NORESERVE);
    CHECK(P.d3d_fast == 0x42u && P.cr.reserve == 0 && count(T_R) == 0);
    world(0, 0); P.g2d_ok = 0; fast_arm(&P, 0xffffffffu);
    CHECK(P.d3d_fast == 0 && count(T_R) == 0);                         /* an engine that is off */
    world(0, 0); P.napalm = 0; reg_pciinit0 = (0x1fu << 2) | 0x100u;  /* Voodoo3: bits 5:2 */
    fast_arm(&P, VCR_FS_CREDIT);
    CHECK(P.cr.reserve == 0xf);
    world(0, 0); reg_pciinit0 = 0xffffffffu;                           /* a dead bus: 31 */
    fast_arm(&P, VCR_FS_CREDIT);
    CHECK(P.cr.reserve == 31);
    /* ... and the credit still makes progress with it (the reserve is cut) */
    { vcr3d_draw d; int t, ok = 1; draw_of(&d, 2, 0, 1); ntr = 0;
      for (t = 0; t < 4 && ok; t++) ok = VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2));
      CHECK(ok && nzone == 0 && give_ups == 0); }
    /* every word, both chips, every mark: the ring keeps the whole line */
    { ULONG word, lwm; int worst = 0;
      for (word = 0; word < 0x100; word++) for (lwm = 0; lwm < 32; lwm += 9) {
        world(0, 0); reg_pciinit0 = lwm << 2; fast_arm(&P, word);
        CHECK(strcmp(lg[0].msg, lg[0].full) == 0);
        if ((int)strlen(lg[0].full) > worst) worst = (int)strlen(lg[0].full); }
      printf("ARMED_WORST %d\n", worst); }

    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''

H_FUNCS = (("display/vcrdd_2d.c", ("static BOOL room_loop(", "BOOL VcrDdRoom(", "static void credit_miss(",
                                   "BOOL VcrDd3dRoom(", "static void fast_arm(")),
           ("display/vcrdd_3d.c", ("static void wu(", "static void wf(", "static ULONG vertex_seq(",
                                   "static BOOL emit(", "BOOL VcrDd3dTriangle(")),
           ("display/vcrdd_d3d.c", ("static void vtx_plan(",)))
H_TYPES = (("display/vcrdd_3d.h", ("vcr3d_target", "vcr3d_regs", "vcr3d_draw")),
           ("display/vcrdd_d3d.c", ("vcr_d3dctx", "dp2walk")),
           ("display/vcrdd_3d.c", ("vtx_seq",)))
H_CONSTS = (("display/vcrdd_2d.c", ("ST_FIFO_FREE", "SPIN_CAP")),
            ("display/vcrdd_d3d.c", ("MAX_CTX", "RS_MAX", "TSS_MAX")))


def _program():
    funcs, types, consts = [], [], []
    for rel, sigs in H_FUNCS:
        src = _read(rel)
        funcs += [f"/* ---- {rel}: {sig.strip('(')} */\n" + _fn(src, sig) for sig in sigs]
    for rel, names in H_TYPES:
        src = _read(rel)
        for name in names:
            m = re.search(r"typedef struct " + name + r" \{.*?\n\} " + name + ";", src, re.S)
            assert m, f"{rel}: no struct {name}"
            types.append(f"/* ---- {rel}: {name} */\n" + m.group(0))
    for rel, names in H_CONSTS:
        src = _read(rel)
        consts += [re.search(rf"#define {name}\s+[^\n]+", src).group(0) for name in names]
    return (HARNESS.replace("/*@CONSTS@*/", "\n".join(consts)).replace("/*@TYPES@*/", "\n".join(types))
            .replace("/*@FUNCS@*/", "\n".join(funcs)).replace("/*@OLD@*/", _old_code()))


def test_the_vertex_path_runs_beside_the_build_before_it(tmp_path):
    """The TRUE vertex path (vcrdd_3d.c vertex_seq/emit/VcrDd3dTriangle,
    vcrdd_2d.c room_loop/VcrDdRoom/VcrDd3dRoom/credit_miss/fast_arm,
    vcrdd_d3d.c vtx_plan) and the FROZEN c41a4608 vertex()/VcrDd3dTriangle/
    VcrDdRoom on one traced model chip. Switch 0: the same traffic, every
    register write and every status read, in order (0/1/2 stages, vertex fog
    or not, a diffuse colour or not, a fast and two slow chips). 0x02: the
    same writes, one read per 21 entries, nothing below the low-water mark.
    0x01: one sARGB of exactly the colour the four floats encoded. 0x10: no
    sOow1 and sSetupMode W1 clear together. 0x13: 33 writes and 1.57 reads a
    two-stage triangle. 0x22: no miss without another writer, one miss (logged
    whole) with one. A stalled chip: the same single give-up. The arming:
    implemented bits only, pciInit0 read only with the credit, every armed
    line whole in the ring. Skips loudly without a host compiler."""
    import platform
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the D3DFastSetup vertex path was NOT run")
    src = tmp_path / "fastsetup.c"
    src.write_text(_program())
    # the host's own float unit, and - on an x86 host - the x87 with its excess
    # precision at -O2, as the kernel build of vcrdd_3d.c computes (it is built
    # without -mgeneral-regs-only and without SSE math): the builder's float
    # writes are the old vertex()'s bit for bit either way
    flags = [["-O0", "-g"]]
    if platform.machine().lower() in ("x86_64", "amd64", "i386", "i686"):
        flags.append(["-O2", "-mfpmath=387"])
    for i, extra in enumerate(flags):
        exe = tmp_path / f"fastsetup{i}"
        r = subprocess.run([cc, "-std=gnu11", *extra, "-Wall", "-I", str(KMD / "include"),
                            "-I", str(KMD / "common"), str(src), "-o", str(exe)],
                           capture_output=True, text=True)
        assert r.returncode == 0, f"the harness did not build ({extra}):\n{r.stderr}"
        assert "warning" not in r.stderr, r.stderr
        r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
        out = r.stdout + r.stderr
        assert r.returncode == 0 and "PASSED: 0 failure(s)" in out and "FAIL " not in out, (extra, out)
    got = dict(ln.split(" ", 1) for ln in out.splitlines()
               if ln.split(" ", 1)[0] in ("OFF_SAME", "CREDIT_READS_2STAGE", "DIET_2STAGE", "MISS",
                                          "ARMED", "ARMED_WORST"))
    # 64 two-stage triangles: 2880 writes - 192 reads before, ceil(2880/21) = 138 with the credit
    assert got["CREDIT_READS_2STAGE"].split() == ["138", "2880"]
    # 0x13: 2880 writes and 192 reads before; 2112 writes (33 a triangle) and 101 reads after
    assert got["DIET_2STAGE"].split() == ["2880", "192", "2112", "101"]
    assert got["ARMED"] == ("armed: Diag\\D3DFastSetup 13 - FIFO credit ON, reserve 10, verify off, "
                            "sARGB ON, TMU1 W=W0 ON")
    assert int(got["ARMED_WORST"]) <= 95
    assert got["MISS"].startswith("FIFO credit miss 1: status ")


# ---- d3dprobe texpersp / tex2persp: the pixel proof of bit 4 -------------------------------

PROBE = _read("tools/d3dprobe.c")

PERSP_HARNESS = r'''
/* tools/d3dprobe.c persp_check from its TRUE source, judging three
 * renderings of its quad: the perspective-correct one, an affine sampler's
 * and a TMU on a stale W of 1 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <math.h>
typedef unsigned int DWORD;
#define Q0 32
#define Q1 224
static int g_pass, g_fail, g_nent, model;
static char last[512];
static void say(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vprintf(fmt, ap); va_end(ap); printf("\n"); }
static void js(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vsnprintf(last, sizeof last, fmt, ap); va_end(ap); }
static const char *sep(void) { return g_nent++ ? "," : ""; }
/* the frame: model 0 perspective-correct, 1 affine (u = t), 2 W stuck at 1 (u = 0.25t) */
static DWORD px(int x, int y)
{ double t = (double)(x - Q0) / (Q1 - Q0), u = model == 0 ? 0.25 * t / (1.0 - 0.75 * t)
                                             : model == 1 ? t : 0.25 * t;
  int texel = (int)floor(64.0 * u);
  (void)y;
  return ((texel >> 3) & 1) ? 0x0000fe : 0xfe0000; }
/*@FUNC@*/
int main(void)
{ int fails = 0;
  model = 0; persp_check("tex2persp", 16);
  printf("IDEAL %d %d %s\n", g_pass, g_fail, last);
  fails += !(g_pass == 1 && g_fail == 0);
  model = 1; g_pass = g_fail = 0; persp_check("tex2persp", 16);
  printf("AFFINE %d %d %s\n", g_pass, g_fail, last);
  fails += !(g_pass == 0 && g_fail == 1);
  model = 2; g_pass = g_fail = 0; persp_check("tex2persp", 16);
  printf("W1 %d %d %s\n", g_pass, g_fail, last);
  fails += !(g_pass == 0 && g_fail == 1);
  printf("%s\n", fails ? "FAILED" : "PASSED");
  return fails != 0; }
'''


def test_the_perspective_probes_are_explicit_and_wired():
    # explicit: never in the default list (the 40/40 and 42/42 gates stay as they are)
    default = re.search(r'tests = "([^"]+)"', PROBE).group(1).split(",")
    assert not {"texpersp", "tex2persp", "tex2persp_fogv"} & set(default)
    assert 'test_persp(t, strcmp(t, "texpersp") != 0, !strcmp(t, "tex2persp_fogv"));' in PROBE
    tp = _code(_fn(PROBE, "static void test_persp(const char *t, int two, int fogv)"))
    # stage 0 is the stripes on coordinate set 0 (TMU1's, with two stages);
    # stage 1 a solid white texture modulated over it, on set 1
    assert "stripes64(0xffff0000, 0xff0000ff)" in tp and "checker(16, 0xffffffff, 0xffffffff)" in tp
    assert "D3DTSS_TEXCOORDINDEX, 0);" in tp and "D3DTSS_TEXCOORDINDEX, 1);" in tp
    assert "two ? D3DTOP_MODULATE : D3DTOP_DISABLE" in tp
    assert tp.index("quad_persp(fogv);") < tp.index("frame_end();") < \
        tp.index("persp_check(t, two ? 16 : 12);")
    # _fogv: vertex fog (the factor in the specular alpha, 0xff = none), fog
    # colour green - Wfbi is the ramp's, not the rhw - and off again after
    for rs in ("D3DRS_FOGENABLE, TRUE", "D3DRS_FOGCOLOR, 0xff00ff00", "D3DRS_FOGTABLEMODE, D3DFOG_NONE"):
        assert rs in tp, rs
    assert tp.index("quad_persp(fogv);") < tp.index("D3DRS_FOGENABLE, FALSE")
    q = _code(_fn(PROBE, "static void quad_persp(int spec)"))
    assert q.count("1.0f, 0xffffffff, 0xff000000") == 2 and q.count("0.25f, 0xffffffff, 0xff000000") == 2
    assert "FVF_T2S" in q and "FVF_T2);" in q
    st = _code(_fn(PROBE, "static IDirect3DTexture8 *stripes64(DWORD c0, DWORD c1)"))
    assert "(x >> 3) & 1 ? c1 : c0" in st                 # columns only: u alone decides


def test_the_perspective_probe_judges_right_on_the_host(tmp_path):
    """persp_check, true source: the perspective-correct frame passes with 92
    columns checked and 34 skipped; an affine sampler's frame and a stale-W
    frame (u = 0.25t: what TMU1 would show if it did not inherit W0) both
    fail - each with at least 10 discriminating samples, so the probe CAN
    tell. Skips loudly without a host compiler."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the perspective probe's judge was NOT run")
    src = tmp_path / "persp.c"
    src.write_text(PERSP_HARNESS.replace("/*@FUNC@*/", _fn(PROBE, "static void persp_check(")))
    exe = tmp_path / "persp"
    r = subprocess.run([cc, "-std=gnu11", "-O0", "-Wall", str(src), "-o", str(exe), "-lm"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "warning" not in r.stderr, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    out = r.stdout
    assert r.returncode == 0 and "PASSED" in out, out
    ideal = next(ln for ln in out.splitlines() if ln.startswith("IDEAL "))
    assert '"checked":92,"skipped":34,"mismatches":0,"discriminating":38,"discriminating_w1":36,"ok":1' \
        in ideal, ideal
    for name in ("AFFINE", "W1"):
        ln = next(x for x in out.splitlines() if x.startswith(name + " "))
        assert '"ok":0' in ln and '"mismatches":0' not in ln, ln
