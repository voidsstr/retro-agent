"""vcr-kmd: the Direct3D frame profile counters (Diag\\D3DFeat bit 1, 2026-12-07).

The window rules are include/vcr_prof.h's (tests/native/test_vcr_kmd_prof.c);
this file pins the WIRING in the true sources:
  - the bit is D3DFeat bit 1, armed on any chip, and nothing reads the clock
    unless it is armed;
  - each timed place is the one the counters claim (the FIFO wait, the idle
    wait, the shadow copies, Lock, Flip, the D3D calls) and the timed wrappers
    are what DirectDraw and Direct3D call, each falling straight through to the
    original function when unarmed;
  - the profile code writes no register and reads no extra status: it is
    log-only, so arming it cannot change what the chip does;
  - the five report lines fit the ring's 95 characters even at 8 digits a value;
  - the Direct3D command FIFO's waits on the chip (D3DCmdFifo, G47; review
    2026-12-22) count where the direct path's do: its read-pointer polls for
    room and the arm's reads in room, a disarm's drain in sync - so the ring
    path never reads as a free one.
Why: System Shock 2's game thread spent 77 % of its time in this driver
(kernel mode) at ~33 fps on .124, and nothing could say where.
"""
import re
from pathlib import Path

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
PROF = _read("include/vcr_prof.h")
DDH = _code(_read("display/vcrdd.h"))
D2D = _code(_read("display/vcrdd_2d.c"))
D3D = _code(_read("display/vcrdd_d3d.c"))
DDR = _code(_read("display/vcrdd_ddraw.c"))
TRT = _code(_read("display/vcrdd_trt.c"))
CFC = _code(_read("display/vcrdd_cmdfifo.c"))
MPC = _code(_read("miniport/vcrmp.c"))
DISPLAY = {n: _code(_read(f"display/{n}")) for n in
           ("vcrdd.c", "vcrdd_2d.c", "vcrdd_3d.c", "vcrdd_d3d.c", "vcrdd_ddraw.c",
            "vcrdd_trt.c", "vcrdd_punt.c", "vcrdd_escape.c", "vcrdd_lab.c", "vcrdd_cmdfifo.c")}


def test_the_switch_is_d3dfeat_bit_1_armed_on_any_chip():
    assert re.search(r"#define VCR_D3DFEAT_PROF\s+0x2u\b", IOH)
    assert re.search(r"#define VCR_D3DFEAT_IMPLEMENTED\s+\(VCR_D3DFEAT_TILEDRT \| VCR_D3DFEAT_PROF\)", IOH)
    assert re.search(r"bit 1\s+VCR_D3DFEAT_PROF - ", IOH)
    # the miniport hands the whole word over; the display DLL alone reads bit 1
    assert 'x->d3dfeat = VcrDiagGet(L"D3DFeat", 0);' in MPC
    assert "VCR_D3DFEAT_PROF" not in MPC
    arm = "pd->prof_on = (feat & VCR_D3DFEAT_PROF) ? 1 : 0;"
    assert arm in D2D
    # any chip: the counters time the transport every chip shares (no napalm test)
    line = [ln for ln in D2D.splitlines() if "prof_on =" in ln]
    assert len(line) == 1 and "napalm" not in line[0]
    # armed after the word was read, and the window starts empty
    assert D2D.index("feat = VCR_INFO_HAS(info, d3dfeat)") < D2D.index(arm) < \
        D2D.index("vcr_prof_stop(&pd->prof);")
    # appended to the PDEV right after tiled targets' switch - and since
    # 2026-12-07 followed by the vertex transport's (D3DFastSetup, G48/G58:
    # its bits, its FIFO credit, and the count of the setup words written),
    # appended after it, then (2026-12-22) by the Direct3D command FIFO's
    # state (D3DCmdFifo, G47): no field before prof_on moved
    pdev = DDH[DDH.index("typedef struct VCR_PDEV {"):DDH.index("} VCR_PDEV;")]
    fields = [ln.split() for ln in pdev.splitlines() if ln.strip().endswith(";")]
    assert fields[-7:-4] == [["ULONG", "trt;"], ["ULONG", "prof_on;"], ["vcr_prof", "prof;"]]
    assert fields[-4:] == [["ULONG", "d3d_fast;"], ["vcr_credit", "cr;"], ["ULONG", "vtx_sent;"],
                           ["vcr_cf", "cf;"]]


def test_nothing_reads_the_clock_unless_armed():
    # every function in the display DLL that reads the TSC tests prof_on first
    for name, src in DISPLAY.items():
        for m in re.finditer(r"\n(?:static\s+)?[A-Za-z_][\w \*]*?\b(\w+)\s*\([^;{]*\)\s*\{", src):
            body = _fn(src, m.group(0).lstrip("\n"))
            if "vcr_rdtsc()" in body:
                assert "prof_on" in body, f"{name}:{m.group(1)} reads the clock without the switch"
                first = body.index("prof_on")
                assert first < body.index("vcr_rdtsc()"), \
                    f"{name}:{m.group(1)} reads the clock before it tests the switch"
    # the clock is rdtsc, not the PM-timer-backed EngQueryPerformanceCounter
    # (a port read per call): cheap enough for every FIFO wait
    assert '__asm__ __volatile__("rdtsc"' in PROF


def test_each_counter_times_what_it_claims():
    # 2026-12-07 (D3DFastSetup, G48): VcrDdRoom's loop moved, unchanged, into
    # room_loop (VcrDdRoom and VcrDd3dRoom's proven path share it), and the
    # credit's refill loop in VcrDd3dRoom counts the same way - the 3D waits
    # and their status reads are counted in both modes
    assert "return room_loop(pd, n, NULL);" in _fn(D2D, "BOOL VcrDdRoom(VCR_PDEV *pd, ULONG n)")
    for sig in ("static BOOL room_loop(VCR_PDEV *pd, ULONG n, vcr_credit *k)",
                "BOOL VcrDd3dRoom(VCR_PDEV *pd, ULONG n)"):
        room = _fn(D2D, sig)
        assert "pd->prof.room_reads += i + 1;" in room, sig
        assert "vcr_prof_add(&pd->prof, VCR_PROF_ROOM, vcr_rdtsc() - t0);" in room, sig
        # the success path only: a give-up is not a measured wait
        assert room.index("VCR_PROF_ROOM") < room.index("give_up(pd, 1, s);"), sig
    sync = _fn(D2D, "void VcrDd2dSync(VCR_PDEV *pd)")
    assert sync.index("if (!pd->g2d_busy)") < sync.index("vcr_rdtsc()")   # only syncs with work
    assert "vcr_prof_add(&pd->prof, VCR_PROF_SYNC, vcr_rdtsc() - t0);" in sync
    copy = _fn(TRT, "static BOOL copy(VCR_PDEV *pd, trt_ent *e, ULONG what)")
    assert "vcr_prof_add(&pd->prof, VCR_PROF_COPY, vcr_rdtsc() - t0);" in copy
    assert copy.index("vcr_rdtsc()") < copy.index("VcrDd2dSync(pd);")       # both syncs inside
    lock = _fn(DDR, "static DWORD APIENTRY Dd_LockTimed(PDD_LOCKDATA p)")
    assert "VCR_PROF_LOCK" in lock and "rc = Dd_Lock(p);" in lock
    flip = _fn(DDR, "static DWORD APIENTRY Dd_FlipTimed(PDD_FLIPDATA p)")
    assert "VCR_PROF_FLIP" in flip and "rc = Dd_Flip(p);" in flip
    assert "if (p->ddRVal == DDERR_WASSTILLDRAWING)\n        pd->prof.flip_busy++;" in flip
    # a frame is an ACCEPTED flip; the 256th reports
    assert "else if (p->ddRVal == DD_OK && vcr_prof_frame(&pd->prof, t1))" in flip
    for sig, orig in (("static DWORD APIENTRY D3d_DrawPrimitives2Timed(", "D3d_DrawPrimitives2(p)"),
                      ("static DWORD APIENTRY D3d_Clear2Timed(", "D3d_Clear2(p)")):
        w = _fn(D3D, sig)
        assert "vcr_prof_add(&c->pd->prof, VCR_PROF_DP2, vcr_rdtsc() - t0);" in w
        assert f"rc = {orig};" in w
    # triangles: counted where the context counts them, on success only
    assert D3D.count("if (w->c->pd->prof_on)") == 2
    assert D3D.count("w->c->pd->prof.tris++;") == 2


def test_the_command_fifos_waits_are_counted_too():
    """Diag\\D3DCmdFifo (G47) moves the HAL's register writes into a ring, and
    its waits on the chip move with them: the read-pointer polls when the ring
    is short (cf_ring_begin), the arm's register reads (VcrDdCfWant) and a
    disarm's drain (VcrDdRoom, the texture flush, a tiled target's copy). The
    first build timed none of them, so with D3DFeat bit 1 the ring path read
    as ~0 room (review 2026-12-22). Now: room and its reads, and sync."""
    prof = _fn(CFC, "static void cf_prof(VCR_PDEV *pd, ULONG k, vcr_cyc t0, ULONG reads)")
    assert prof.index("if (!pd->prof_on)") < prof.index("vcr_rdtsc()")
    assert re.search(r"if \(k == VCR_PROF_ROOM\)\s+pd->prof\.room_reads \+= reads;", prof)
    assert "vcr_prof_add(&pd->prof, k, vcr_rdtsc() - t0);" in prof
    # the ring short: the clock from the first poll's fence; counted when the
    # wait made room - every failure returns before (a give-up is no measured wait)
    begin = _fn(CFC, "static volatile vcr_u32 *cf_ring_begin(VCR_PDEV *pd, ULONG ndw)")
    t0 = begin.index("t0 = pd->prof_on ? vcr_rdtsc() : 0;")
    assert begin.index("if (!fenced) {") < t0 < begin.index("cf_fence(pd);", t0) < begin.index("fenced = 1;")
    add = begin.index("cf_prof(pd, VCR_PROF_ROOM, t0, VCR_CF_SPIN_CAP - budget);")
    assert re.search(r"if \(fenced\)\s+cf_prof\(pd, VCR_PROF_ROOM", begin)
    assert begin.rindex("return NULL;") < add < begin.index("return f->va + (f->ring.wofs >> 2);")
    # the arm: from its first register read; its reads counted, refused or armed
    want = _fn(CFC, "BOOL VcrDdCfWant(VCR_PDEV *pd)")
    w0 = want.index("t0 = pd->prof_on ? vcr_rdtsc() : 0;")
    assert want.index("VcrDd2dSync(pd);") < w0 < want.index("bs0 = cf_rd(pd, VCR_CF_BASESIZE0);")
    assert "reads = 2 + i;" in want
    assert want.index("cf_prof(pd, VCR_PROF_ROOM, t0, reads);") < want.index("cf_refused(pd, why, bs0, bs1);")
    full = want.index("cf_prof(pd, VCR_PROF_ROOM, t0, reads + (ARM_READS - budget) + 2);")
    assert want.index("bs = cf_rd(pd, VCR_CF_BASESIZE0);") < full < want.index("if (!vcr_cf_init_ok(")
    # a disarm's drain, when work was queued - as VcrDd2dSync times only those
    dis = _fn(CFC, "BOOL VcrDdCfDisarm(VCR_PDEV *pd, ULONG why)")
    assert "ULONG busy = pd->g2d_busy;" in dis
    d0 = dis.index("t0 = pd->prof_on && busy ? vcr_rdtsc() : 0;")
    assert d0 < dis.index("if (!VcrDdCfDrain(pd))") < dis.index("cf_prof(pd, VCR_PROF_SYNC, t0, 0);")
    assert re.search(r"if \(busy\)\s+cf_prof\(pd, VCR_PROF_SYNC, t0, 0\);", dis)
    # never counted twice: VcrDd2dSync times its own drain and never disarms
    sync = _fn(D2D, "void VcrDd2dSync(VCR_PDEV *pd)")
    assert "VcrDdCfDisarm" not in sync and "if (pd->cf.armed) {" in sync
    assert sync.index("vcr_rdtsc()") < sync.index("VcrDdCfDrain(pd);")
    # the drain itself reads no clock (its callers time it)
    assert "vcr_rdtsc" not in _fn(CFC, "BOOL VcrDdCfDrain(VCR_PDEV *pd)")
    # log-only: the profile helper touches no register
    for reg in ("cf_rd(", "cf_wr(", "pjRegs", "cf_fence("):
        assert reg not in prof, reg


def test_the_timed_wrappers_are_what_the_runtime_calls():
    assert "scb->Lock = Dd_LockTimed;" in DDR
    assert "scb->Flip = Dd_FlipTimed;" in DDR
    assert "c.DrawPrimitives2 = D3d_DrawPrimitives2Timed;" in D3D
    assert "c.Clear2 = D3d_Clear2Timed;" in D3D
    for src, sig, orig in ((DDR, "static DWORD APIENTRY Dd_LockTimed(", "return Dd_Lock(p);"),
                           (DDR, "static DWORD APIENTRY Dd_FlipTimed(", "return Dd_Flip(p);"),
                           (D3D, "static DWORD APIENTRY D3d_DrawPrimitives2Timed(",
                            "return D3d_DrawPrimitives2(p);"),
                           (D3D, "static DWORD APIENTRY D3d_Clear2Timed(", "return D3d_Clear2(p);")):
        w = _fn(src, sig)
        # unarmed: straight through to the original, before anything else is done
        first_if = w.index("if (")
        assert w.index("prof_on", first_if) < w.index(orig), sig
        stmt = w[first_if:w.index(";", first_if) + 1]
        assert "prof_on" in stmt and orig in stmt, sig
    # the originals are unchanged in name and still the only bodies
    assert "static DWORD APIENTRY Dd_Lock(PDD_LOCKDATA p)" in DDR
    assert "static DWORD APIENTRY Dd_Flip(PDD_FLIPDATA p)" in DDR


def test_the_profile_code_is_log_only():
    for src, sig in ((DDR, "static void prof_report(VCR_PDEV *pd, const char *at, vcr_cyc now)"),
                     (DDR, "void VcrDdProfLog(VCR_PDEV *pd, const char *at)"),
                     (DDR, "static DWORD APIENTRY Dd_LockTimed("),
                     (DDR, "static DWORD APIENTRY Dd_FlipTimed("),
                     (D3D, "static DWORD APIENTRY D3d_DrawPrimitives2Timed("),
                     (D3D, "static DWORD APIENTRY D3d_Clear2Timed(")):
        body = _fn(src, sig)
        for reg in ("pjRegs", "w3(", " wr(", " rd(", "VcrDdRoom", "VcrDd2dSync", "dd_ioctl"):
            assert reg not in body, f"{sig} touches the chip ({reg})"
    # the header holds no Win32 and no register access
    code = _code(PROF)
    for bad in ("#include <w", "ULONG", "pjRegs", "volatile ULONG"):
        assert bad not in code
    # reported at the points the flip counters are, and when a context ends
    stats = _fn(DDR, "static void flip_stats_log(VCR_PDEV *pd, const char *at)")
    assert stats.index("VcrDdProfLog(pd, at);") < stats.index("if (!vcr_flip_stats_any(s))")
    gone = _fn(D3D, "static void ctx_free(vcr_d3dctx *c)")
    assert 'VcrDdProfLog(c->pd, "context gone");' in gone


def test_the_report_lines_fit_the_ring():
    rep = _read("display/vcrdd_ddraw.c")
    rep = rep[rep.index("static void prof_report("):]
    rep = rep[:rep.index("\n}\n")]
    fmts = re.findall(r'"(prof [^"]*)"', rep)
    assert len(fmts) == 5
    whats = re.findall(r"VCR_EV_DD_D3D, (\d+),", rep)
    assert whats == ["28", "29", "30", "31", "32"]
    # realistic maxima for a 256-flip window on .124: frames 3 digits, kc 8,
    # counts 7, the longest `at` label
    at = max(re.findall(r'(?:prof_report|VcrDdProfLog)\([^,]+, "([^"]+)"', _read("display/vcrdd_ddraw.c") +
                        _read("display/vcrdd_d3d.c")) + ["exclusive end", "DD local gone"], key=len)
    for f in fmts:
        n = f.count("%u")
        text = f.replace("%s", at)
        # the first %u is the frame count in line 1; give every %u 8 digits to be safe
        text = text.replace("%u", "12345678")
        assert len(text) <= 95, (f, len(text))
    # the next free 'what' is documented past them - 38 since 2026-12-07:
    # D3DFastSetup (G48/G58) took 33-37 right after them (was 33)
    # 38-40 went to the tiled render targets (2026-12-08): the register moved on
    # (41-44 the surface handle table, 45-50 G49's census, 2026-12-23,
    # 51-52 G49 part A and 53-54 G49 part B, 2026-12-24)
    assert "next free 513 what 55" in IOH
