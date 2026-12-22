"""vcr-kmd: the Direct3D HAL's own command FIFO - Diag\\D3DCmdFifo (design
evidence/d3dplan_1112/designs/G47.md phase 1a, 2026-12-22, clean-room lane;
DEFAULT OFF, NOT YET RUN ON SILICON - not in 86Box either).

Why: the HAL wrote every 3D register as an uncached PCI write into chip 0's
31-entry PCI FIFO, with a status read whenever the FIFO might be short - the
UT2003 flyby ran at 9.4 fps on .124 and a System Shock 2 frame spent ~16 ms of
29.8 in that transport. Armed, chip 0 FETCHES the HAL's register writes
(packet 1) and triangles (packet 3, one per triangle) from a ring in video
memory, [0x18000, 0x117000) - h5 Glide's window - written through the
write-combined frame buffer mapping; the read pointer is read only when the
ring is short.

The header arithmetic (packets, the ring against a model chip, the arm
decision) is native: tests/native/test_vcr_kmd_cmdfifo.c. This file pins:
  - OFF MEANS OFF: the switch is one boot-time word (absent = 0), every hook
    in the display DLL tests pd->cf.on / armed / staging first, and with the
    word 0 nothing of vcrdd_cmdfifo.c runs - VcrDd2dInit clears the state and
    never calls VcrDdCfInit;
  - the TRUE triangle emitter (vcrdd_3d.c tri_pk3 / VcrDd3dTriangle / emit /
    vertex_seq) run on the host: armed, a triangle is ONE packet 3 whose
    header writes exactly the state's sSetupMode and whose words are the
    direct path's writes to sVx .. sTow1, in order, for every vertex format
    the HAL sends; anything packet 3 cannot carry (a half packed colour, a
    state it did not see) goes out as the direct path's own writes, staged;
  - the two levels (a drain keeps the ring, a direct writer disarms it), the
    hand-overs that disarm it, the heap floor, the integer-only rule, the
    bounded waits, and every 515 line whole in the ring (95 characters);
  - the 2026-12-22 review's fixes: a drain's read-pointer wait on a budget
    that restarts while the chip comes nearer the writer (VCR_CF_DRAIN_CAP in
    all) and an idle tail with a budget of its own; a tiled render target's
    resolve/unresolve copy disarming under its own reason (trt), reported in
    515/10 with every other reason.
"""
import re
import shutil
import subprocess
import sys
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


def _w(t):
    return re.sub(r"\s+", " ", t).strip()


def _c(src, sig):
    """a function's code: comments gone, whitespace collapsed"""
    return _w(_code(_fn(src, sig)))


def _order(hay, *needles):
    """each needle (whitespace collapsed) in hay, in this order; their positions"""
    pos = []
    for n in needles:
        n = _w(n)
        assert n in hay, n
        pos.append(hay.index(n))
    assert pos == sorted(pos), list(zip(needles, pos))
    return pos


IOH = _read("include/vcr_ioctl.h")
EVH = _read("include/vcr_events.h")
CFH = _read("include/vcr_cmdfifo.h")
CFC = _read("display/vcrdd_cmdfifo.c")
DDH = _read("display/vcrdd.h")
DDC = _read("display/vcrdd.c")
D2D = _read("display/vcrdd_2d.c")
E3D = _read("display/vcrdd_3d.c")
D3H = _read("display/vcrdd_3d.h")
D3D = _read("display/vcrdd_d3d.c")
ESC = _read("display/vcrdd_escape.c")
DDR = _read("display/vcrdd_ddraw.c")
MPC = _read("miniport/vcrmp.c")
MPH = _read("miniport/vcrmp.h")
MK = _read("Makefile")
README = _read("README.md")
TRT = _read("display/vcrdd_trt.c")


# ---- the switch ---------------------------------------------------------------------------

def test_the_switch_is_one_boot_time_word_off_by_default():
    # read once, at boot, in VcrFindAdapter, default 0 - and only passed on
    fa = MPC[MPC.index("static VP_STATUS NTAPI VcrFindAdapter(PVOID ext"):]
    fa = _w(_code(fa[:fa.index("hwinfo(x);") + len("hwinfo(x);")]))
    _order(fa, 'x->d3dcmdfifo = VcrDiagGet(L"D3DCmdFifo", 0);', "hwinfo(x);")
    reads = sum(_code(f.read_text(encoding="latin-1")).count('L"D3DCmdFifo"')
                for f in (KMD / "miniport").glob("*.c"))
    assert reads == 1, reads
    # the miniport never acts on it: no bit, no ring constant there
    mp = _code("".join(f.read_text(encoding="latin-1") for f in (KMD / "miniport").glob("*.[ch]")))
    assert "VCR_D3DCMDFIFO_" not in mp and "VCR_CF_" not in mp
    assert re.search(r"\bULONG\s+d3dcmdfifo;", _code(MPH))
    _order(_c(MPC, "static void fill_info("), "v->d3d_cmdfifo = x->d3dcmdfifo;")
    # vcrctl info reads it back before a command FIFO boot (null from an older miniport)
    _order(_w(_code(_read("tools/vcrctl.c"))), "if (VCR_INFO_HAS(v, d3d_fastsetup))",
           'if (VCR_INFO_HAS(v, d3d_cmdfifo)) printf(",\\"d3d_cmdfifo\\":%u", v.d3d_cmdfifo); '
           'else printf(",\\"d3d_cmdfifo\\":null");')
    # an APPENDED vcr_info field, the last one (tests/native/test_vcr_kmd_abi.c: @460, 464 bytes)
    info = IOH[IOH.index("typedef struct vcr_info {"):IOH.index("} vcr_info;")]
    fields = [ln.split() for ln in _code(info).splitlines() if ln.strip().endswith(";")]
    assert fields[-1] == ["vcr_u32", "d3d_cmdfifo;"]
    # no vcr_info flag bit for it: switch words are fields
    assert "CMDFIFO" not in "".join(re.findall(r"#define VCR_INFO_F_\w+[^\n]*", IOH)).upper()


def test_the_display_dll_judges_it_once_the_window_is_mapped():
    init = _c(D2D, "void VcrDd2dInit(")
    # cleared FIRST: an older miniport, a failed IOCTL, no register window -
    # every one leaves it all zero, and nothing of vcrdd_cmdfifo.c runs
    _order(init, "memset(&pd->cf, 0, sizeof pd->cf);", "pd->pjRegs = NULL;",
           "cfword = VCR_INFO_HAS(info, d3d_cmdfifo) ? info.d3d_cmdfifo : 0;",
           "cfsli = VCR_INFO_HAS(info, sli_chips) ? info.sli_chips : 0;",
           '"no register window - 2D in software"); return;',
           "if (fastword) fast_arm(pd, fastword);",
           "if (cfword) VcrDdCfInit(pd, cfword, cfdev, cfsli);")
    # the only callers of VcrDdCfInit, and the only writer of cf.on
    callers = sorted(f.name for f in (KMD / "display").glob("*.c")
                     if "VcrDdCfInit(" in _code(f.read_text(encoding="latin-1")))
    assert callers == ["vcrdd_2d.c", "vcrdd_cmdfifo.c"], callers
    sets = sorted((f.name, m.group(0)) for f in (KMD / "display").glob("*.c")
                  for m in re.finditer(r"\b(?:cf\.on|f->on)\s*=(?!=)[^;]*;",
                                       _w(_code(f.read_text(encoding="latin-1")))))
    assert sets == [("vcrdd_cmdfifo.c", "f->on = chip && pd->g2d_ok && pd->pjRegs && room;")], sets
    # on for a PDEV: this chip's bit, the 2D engine, and the window clear of the desktop
    ini = _c(CFC, "void VcrDdCfInit(")
    _order(ini, "ULONG chip = vcr_cf_switch_on(word, pd->napalm);",
           "ULONG room = pd->pvRamBase && vcr_cf_layout_ok(desk, pd->cjVram);",
           "f->thresh = device == 0x0003 ? VCR_CF_THRESH_H3 : VCR_CF_THRESH;",
           "f->on = chip && pd->g2d_ok && pd->pjRegs && room;")


def test_the_state_is_appended_last_to_the_pdev():
    pdev = _code(DDH[DDH.index("typedef struct VCR_PDEV {"):DDH.index("} VCR_PDEV;")])
    fields = [ln.split() for ln in pdev.splitlines() if ln.strip().endswith(";")]
    assert fields[-2:] == [["ULONG", "vtx_sent;"], ["vcr_cf", "cf;"]]
    assert '#include "../include/vcr_cmdfifo.h"' in DDH


# ---- off means off: every hook tests the state first --------------------------------------

def test_every_hook_tests_the_state_before_anything_else():
    # w3: a store, or - staging - collected; nothing else
    w3 = _c(E3D, "static void w3(")
    assert w3 == _w("static void w3(VCR_PDEV *pd, ULONG off, ULONG v) { if (pd->cf.staging) { "
                    "VcrDdCfStage(pd, off, v); return; } "
                    "*(volatile ULONG *)(pd->pjRegs + V3D_BASE + off) = v; }"), w3
    # the arm: at the first 3D write of a prepare, only when on and not armed
    _order(_c(E3D, "BOOL VcrDd3dTarget("), "if (pd->cf.on && !pd->cf.armed) VcrDdCfWant(pd);",
           "VcrDd3dRoom(pd,")
    assert sum(_code(f.read_text(encoding="latin-1")).count("VcrDdCfWant(pd)")
               for f in (KMD / "display").glob("*.c")) == 1
    # the triangle: packet 3 only when armed, the state seen, the format carried - first
    tri = _c(E3D, "BOOL VcrDd3dTriangle(")
    assert tri.startswith(_w(
        "BOOL VcrDd3dTriangle(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b, "
        "const UCHAR *c) { vcr_regw w[VCR_VTX_SEQ_MAX]; if (pd->cf.armed && pd->cf.smode_ok && "
        "vcr_cf_pk3_ok(pd->cf.smode, d->sm, d->packed)) return tri_pk3(pd, d, a, b, c);")), tri[:300]
    # VcrDd3dRoom: room in the stage while staging, before the credit
    _order(_c(D2D, "BOOL VcrDd3dRoom("), "if (pd->cf.staging) return VcrDdCfStageRoom(pd, n);",
           "if (!(fast & VCR_FS_CREDIT))")
    # the guard: cmdFifo0 armed is OURS - before the first register read
    _order(_c(D2D, "ULONG VcrDdFifoGuard("), "if (pd->cf.armed) return VCR_FG_NOTHING;", "rd(pd,")
    # the heap floor: above the ring while on
    _order(_c(DDR, "static void heap_range("),
           "pd->cf.on ? VCR_CF_HEAP_FLOOR : pd->dd_heap_floor ? VCR_DD_HEAP_FLOOR : 0")
    # the module is built, integer-only (not one of the two float objects)
    dd_src = MK[MK.index("DD_SRC  :="):MK.index("\n\n", MK.index("DD_SRC  :="))]
    assert "display/vcrdd_cmdfifo.c" in dd_src
    assert "vcrdd_cmdfifo.o" not in MK


def test_two_levels_a_drain_keeps_the_ring_a_direct_writer_disarms_it():
    # VcrDd2dSync: the credit drop and the early return stay first; armed, the
    # ring is DRAINED (it stays armed) and the proven idle loop is not run again
    _order(_c(D2D, "void VcrDd2dSync("), "vcr_cr_drop(&pd->cr);", "if (!pd->g2d_busy)",
           "if (pd->cf.armed) { VcrDdCfDrain(pd); idle = 3; }")
    # VcrDdRoom: the credit drop first (G48), then the disarm, then the proven loop
    _order(_c(D2D, "BOOL VcrDdRoom("), "vcr_cr_drop(&pd->cr);",
           "if (pd->cf.armed) VcrDdCfDisarm(pd, VCR_CF_D_DIRECT);", "return room_loop(pd, n, NULL);")
    # the texture flush writes 2D and the texture port directly: disarmed first,
    # and the flush itself always runs (its callers ignore FALSE)
    _order(_c(E3D, "BOOL VcrDd3dTexFlush("), "if (pd->cf.armed) VcrDdCfDisarm(pd, VCR_CF_D_TEXFLUSH);",
           "if (!VcrDd3dRoom(pd, 7))")
    # the end of every DrawPrimitives2 / Clear2: nothing left behind, before the credit drop
    for sig in ("static DWORD APIENTRY D3d_DrawPrimitives2(", "static DWORD APIENTRY D3d_Clear2("):
        f = _c(D3D, sig)
        pos = _order(f, "EngRestoreFloatingPointState(c->fpu);",
                     "if (c->pd->cf.armed) VcrDdCfFlush(c->pd);")
        assert f.rindex("vcr_cr_drop(&c->pd->cr);") > pos[-1], sig
    # the drain: staged out, a fence, the read pointer at the write position,
    # the budget restarted only on progress (review 2026-12-22), then idle
    _order(_c(CFC, "BOOL VcrDdCfDrain("), "cf_stage_out(pd)", "cf_fence(pd);",
           "left = vcr_cf_outstanding(&f->ring);", "vcr_cf_update_read(&f->ring, rp);",
           "if (vcr_cf_drained(&f->ring, rp)) break;",
           "budget = vcr_cf_drain_budget(&f->ring, &left, budget, total);", "vcr_idle_run(")
    # a tiled render target's resolve/unresolve copy (vcrdd_trt.c copy(), D3DFeat
    # bit 0) is the 2D engine's, written direct: disarmed after the first sync,
    # under its OWN reason - VcrDdRoom would count it as `direct` - so 515/10
    # shows what it costs (every fullscreen flip of a drawn target on .124)
    cp = _c(TRT, "static BOOL copy(")
    first = cp.index("VcrDd2dSync(pd);")
    dis = cp.index("if (pd->cf.armed) VcrDdCfDisarm(pd, VCR_CF_D_TRT);")
    assert first < dis < cp.index("ok = VcrDd2dCopyTiled(") < cp.rindex("VcrDd2dSync(pd);")
    assert cp.count("VcrDdCfDisarm(") == 1 and "VcrDdQuiesce(" not in cp
    # its only caller of the 2D copy: no other way round the reason
    for name, src in (("vcrdd_trt.c", TRT), ("vcrdd_2d.c", D2D), ("vcrdd_3d.c", E3D), ("vcrdd_d3d.c", D3D),
                      ("vcrdd_ddraw.c", DDR), ("vcrdd_escape.c", ESC), ("vcrdd.c", DDC)):
        calls = len(re.findall(r"\bVcrDd2dCopyTiled\(", _code(src)))
        assert calls == (1 if name == "vcrdd_trt.c" else 1 if name == "vcrdd_2d.c" else 0), (name, calls)
    # the disarm: drained, cmdFifo0 off, read back
    _order(_c(CFC, "BOOL VcrDdCfDisarm("), "VcrDdCfDrain(pd)", "cf_wr(pd, VCR_CF_BASESIZE0, 0);",
           "cf_rd(pd, VCR_CF_BASESIZE0) & VCR_CMDFIFO_EN")


def test_every_hand_over_stops_the_ring():
    # Glide: whatever the HWCEXT request, after the credit is marked stale
    hwc = _c(ESC, "static void hwc(")
    _order(hwc, "vcr_cr_reserve_stale(&pd->cr);", "if (pd->cf.armed) VcrDdQuiesce(pd, VCR_CF_D_GLIDE);",
           "switch (rq->which)")
    _order(hwc, "if (pd->cf.on && !rc) pd->cf.sli_chips = sr.sli_chips;")
    # every tool escape that reaches the chip, none that only reads the DLL's RAM
    tool = _c(ESC, "static int cf_tool_escape(")
    named = set(re.findall(r"VCR_ESC_\w+", tool))
    assert named == {"VCR_ESC_REG", "VCR_ESC_PCI", "VCR_ESC_SNAPSHOT", "VCR_ESC_RESET_ENGINE",
                     "VCR_ESC_CLOCK", "VCR_ESC_FIFO", "VCR_ESC_LAB"}, named
    every = set(re.findall(r"#define (VCR_ESC_\w+)\s+\(VCR_ESC_BASE", IOH))
    assert every - named == {"VCR_ESC_INFO", "VCR_ESC_LOG_READ", "VCR_ESC_LOG_MARK", "VCR_ESC_BOOT_OK",
                             "VCR_ESC_DD_STATS", "VCR_ESC_2D_STATS"}, every - named
    _order(_c(ESC, "ULONG APIENTRY DrvEscape("), "if (!pd) return 0;",
           "if (pd->cf.armed && cf_tool_escape(iEsc)) VcrDdQuiesce(pd, VCR_CF_D_TOOL);", "switch (iEsc)")
    # DrvAssertMode: TRUE refreshes the SLI count; FALSE stops the ring and
    # says the counters, before the proven sync and RESET_DEVICE
    am = _c(DDC, "BOOL APIENTRY DrvAssertMode(")
    _order(am, "if (pd->cf.on) VcrDdCfSliRefresh(pd);", "if (pd->cf.on) VcrDdCfIdle(pd, VCR_CF_D_ASSERT);",
           "VcrDd2dSync(pd);", "IOCTL_VIDEO_RESET_DEVICE")
    # the teardown, before the register window goes
    _order(_c(D2D, "void VcrDd2dTerm("), "if (pd->cf.on) VcrDdCfIdle(pd, VCR_CF_D_TERM);",
           "VcrDd2dSync(pd);", "IOCTL_VIDEO_FREE_PUBLIC_ACCESS_RANGES")
    # the PDEV's last Direct3D context
    _order(_c(D3D, "static void cf_ctx_gone("), "if (!pd || !pd->cf.on) return;",
           "if (g_ctx[i].in_use && g_ctx[i].pd == pd) return;", "VcrDdCfIdle(pd, VCR_CF_D_CTXGONE);")
    _order(_c(D3D, "static DWORD APIENTRY D3d_ContextDestroy("), "ctx_free(c);", "cf_ctx_gone(pd);")
    _order(_c(D3D, "static DWORD APIENTRY D3d_ContextDestroyAll("), "VCR_PDEV *pd = g_ctx[i].pd;",
           "ctx_free(&g_ctx[i]);", "cf_ctx_gone(pd);")


def test_a_failure_resets_through_the_miniport_and_stays_out_of_g01s_guard():
    fail = _c(CFC, "static void cf_fail(")
    # the fingerprint first, then cmdFifo0 off, then the proven reset
    _order(fail, "VCR_CFE_FAILED", "VCR_CFE_PRINT", "cf_wr(pd, VCR_CF_BASESIZE0, 0);",
           "IOCTL_VCR_RESET_ENGINE")
    # what this PDEV knew of the chip is forgotten, as after G01's reset
    _order(fail, "f->failed = 1;")
    _order(fail, "pd->fog_valid = 0;")
    _order(fail, "pd->g2d_busy = 0;")
    _order(fail, "IOCTL_VCR_RESET_ENGINE", "vcr_cr_reserve_stale(&pd->cr);",
           "pd->cr.full = pd->g2d_fifo_full;", "g_vcr_eng_resets++;")
    # a reset that did not come back idle: acceleration off - inline, never
    # give_up or VcrDdEngineWasReset (G01's way to its guard, out of
    # DrvAssertMode's reach: tests/python/test_vcr_kmd_fifoguard.py)
    _order(fail, "if (rc) pd->g2d_ok = 0;")
    code = _code(CFC)
    for name in ("give_up(", "VcrDdEngineWasReset(", "VcrDdFifoGuard(", "VcrDdFifoEscape("):
        assert name not in code, name
    # a failure is for good on this PDEV: the arm decision refuses it first
    assert "vcr_cf_arm_why(f->on, f->failed," in _w(code)


def test_every_wait_is_bounded_and_the_module_is_integer_only():
    code = _w(_code(CFC))
    assert re.search(r"#define VCR_CF_SPIN_CAP\s+2000000u", CFH)
    assert re.search(r"#define SPIN_CAP\s+2000000\b", D2D)       # the same bound as the direct path
    # every open loop counts one budget down
    rp = _c(CFC, "static BOOL cf_readptr(")
    _order(rp, "if (!*budget) return FALSE;", "while (*budget) {")
    assert rp.count("(*budget)--;") == 2, rp
    _order(_c(CFC, "static volatile vcr_u32 *cf_ring_begin("), "ULONG budget = VCR_CF_SPIN_CAP",
           "cf_readptr(pd, &budget, &rp)")
    # the drain (review 2026-12-22): the read-pointer wait's SPIN_CAP restarts
    # only while the chip comes nearer the writer, every read also spent from
    # VCR_CF_DRAIN_CAP; the idle tail has a SPIN_CAP of its own
    assert re.search(r"#define VCR_CF_DRAIN_CAP\s+\(8u \* VCR_CF_SPIN_CAP\)", CFH)
    _order(_c(CFC, "BOOL VcrDdCfDrain("),
           "ULONG budget = VCR_CF_SPIN_CAP, total = VCR_CF_DRAIN_CAP, had, idle = VCR_CF_SPIN_CAP;",
           "had = budget;", "if (!cf_readptr(pd, &budget, &rp)) {", "cf_fail(pd, VCR_CF_E_DRAIN, rp);",
           "total -= had - budget;", "budget = vcr_cf_drain_budget(&f->ring, &left, budget, total);",
           "while (idle && run < VCR_IDLE_READS) {", "idle--;")
    # the helper never hands out more than SPIN_CAP, nor more than the cap leaves
    db = _c(CFH, "static __inline vcr_u32 vcr_cf_drain_budget(")
    _order(db, "vcr_i32 now = vcr_cf_outstanding(r);", "if (now >= 0 && now < *left) {", "*left = now;",
           "return total < VCR_CF_SPIN_CAP ? total : VCR_CF_SPIN_CAP;", "return budget;")
    # the loops: two for(;;) (cf_ring_begin, the drain) and two while (cf_readptr,
    # the drain's idle run) on a SPIN_CAP budget; the arm's bounded idle wait;
    # two counted copies (a packet into the ring, the stage). Nothing else loops.
    assert code.count("for (;;)") == 2
    assert re.findall(r"\bwhile \([^)]*\)", code) == ["while (*budget)",
                                                     "while (idle && run < VCR_IDLE_READS)"]
    assert sorted(re.findall(r"\bfor \((\w[^;)]*;[^;)]*);", code)) == sorted(
        ["i = 0; i < ndw", "i = 0; i < 4 * VCR_IDLE_READS && run < VCR_IDLE_READS", "i = 0; i < n"])
    assert len(re.findall(r"\bfor \(", code)) == 5
    assert "goto " not in code and "do {" not in code
    _order(_c(CFC, "BOOL VcrDdCfWant("), "for (i = 0; i < 4 * VCR_IDLE_READS && run < VCR_IDLE_READS; i++)")
    # integer only: no float type in the module or its header
    for src in (code, _code(CFH)):
        assert not re.search(r"\b(float|double)\b", src)
    # the fence is one locked xchg (fifo.c P6FENCE), no SSE
    assert "xchgl %%eax, %0" in CFC and "sfence" not in CFC and "mfence" not in CFC
    # the header is pure: no system include, so the host test compiles the same file
    assert "#include <" not in CFH


def test_a_triangle_is_built_whole_before_the_first_ring_store():
    tri = _c(E3D, "static BOOL tri_pk3(")
    # nothing read from the chip, ever: no status poll per triangle
    assert not re.search(r"\b(rd|r3|cf_rd|rd3)\(", tri), tri
    # the header and the words into a LOCAL array; the ring only after Begin
    _order(tri, "vcr_u32 pk[1 + 3 * VCR_VTX_WORDS_MAX];",
           "pk[0] = vcr_cf_pk3(pd->cf.smode, 3, VCR_CF_PK3_INDEPENDENT, d->packed);",
           "p = VcrDdCfBegin(pd, ndw);", "p[i] = pk[i];", "VcrDdCfEnd(pd, ndw);")
    assert "memcpy" not in tri
    # the transport copies a packet whole too (cf_stage_out: packed, then stored)
    _order(_c(CFC, "static BOOL cf_stage_out("), "vcr_cf_pack(f->stage, n, out)", "cf_ring_begin(pd, ndw)",
           "p[i] = out[i];")
    assert "memcpy" not in _code(CFC)


# ---- the TRUE triangle emitter on the host --------------------------------------------------

HARNESS = r'''
/* vcrdd_3d.c's triangle path from its TRUE source (wu, wf, vertex_seq, emit,
 * tri_pk3, VcrDd3dTriangle - pasted in below by
 * tests/python/test_vcr_kmd_cmdfifo.py): the direct path's register writes,
 * the staged writes and the ring words, all traced */
#include <stdio.h>
#include <string.h>
#include "vcr_fog.c"
#include "vcr_3dseq.h"
#include "vcr_fifocredit.h"
#include "vcr_vtxplan.h"
#include "vcr_cmdfifo.h"

typedef unsigned int ULONG;
typedef unsigned int DWORD;
typedef unsigned char UCHAR;
typedef int BOOL;
#define TRUE 1
#define FALSE 0

typedef struct VCR_PDEV {
    ULONG g2d_busy, d3d_fast, prof_on, vtx_sent;
    vcr_credit cr;
    vcr_cf cf;
} VCR_PDEV;
/*@TYPES@*/

enum { T_DIRECT = 1, T_STAGE = 2 };
typedef struct { int k; ULONG off, val; } ent;
static ent tr[4096];
static int ntr;
static void trace(int k, ULONG off, ULONG v)
{ if (ntr < 4096) { tr[ntr].k = k; tr[ntr].off = off; tr[ntr].val = v; } ntr++; }
/* vcrdd_3d.c w3 - its staging branch is pinned in the true source; the store traced */
static void VcrDdCfStage(VCR_PDEV *pd, ULONG off, ULONG v) { (void)pd; trace(T_STAGE, off, v); }
static void w3(VCR_PDEV *pd, ULONG off, ULONG v)
{ if (pd->cf.staging) { VcrDdCfStage(pd, off, v); return; } trace(T_DIRECT, off, v); }
/* vcrdd_2d.c VcrDd3dRoom's first statement (pinned), then the proven room */
static int nstageroom, nroom;
static BOOL VcrDdCfStageRoom(VCR_PDEV *pd, ULONG n) { (void)pd; (void)n; nstageroom++; return TRUE; }
static BOOL VcrDd3dRoom(VCR_PDEV *pd, ULONG n)
{ if (pd->cf.staging) return VcrDdCfStageRoom(pd, n); (void)n; nroom++; return TRUE; }
/* the ring: what VcrDdCfBegin hands out and VcrDdCfEnd commits */
static vcr_u32 ring[4096];
static ULONG rn, begins, ends, begin_fail;
static volatile vcr_u32 *VcrDdCfBegin(VCR_PDEV *pd, ULONG ndw)
{ (void)pd; begins++; if (begin_fail || rn + ndw > 4096) return NULL; return ring + rn; }
static void VcrDdCfEnd(VCR_PDEV *pd, ULONG ndw) { (void)pd; ends++; rn += ndw; }

/*@FUNCS@*/

static int fails;
#define CHECK(c) do { if (!(c)) { printf("  FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

/* XYZRHW | DIFFUSE | SPECULAR | TEX2: 40 bytes */
typedef struct { float x, y, z, rhw; ULONG diff, spec; float u0, v0, u1, v1; } vtx;
static vtx V[3];
static VCR_PDEV P;
static ent D[256];
static int nd;

static void draw_of(vcr3d_draw *d, ULONG sm, ULONG packed, int fog, int diffuse)
{
    memset(d, 0, sizeof *d);
    d->sm = sm;
    d->packed = packed;
    d->diff_off = diffuse ? 16 : 0;
    d->spec_off = 20;
    d->tex_off = 24;
    d->tex1_off = 32;
    d->textured = (sm & SM_ST0) != 0;
    d->textured1 = (sm & SM_ST1) != 0;
    d->fog_vertex = fog;
    d->s_scale = 256.0f; d->t_scale = 128.0f; d->s_scale1 = 64.0f; d->t_scale1 = 256.0f;
    d->xy_bias = 0.5f;
    d->z_scale = 65535.0f;
}

static void world(void)
{
    int i;
    memset(&P, 0, sizeof P);
    ntr = 0; rn = 0; begins = ends = 0; begin_fail = 0; nstageroom = nroom = 0;
    for (i = 0; i < 3; i++) {
        V[i].x = 10.25f + 37.0f * i; V[i].y = 20.5f + 11.0f * i * i; V[i].z = 0.125f + 0.25f * i;
        V[i].rhw = 1.0f / (1.0f + i); V[i].diff = 0x80402010u + 0x01030507u * (ULONG)i;
        V[i].spec = 0x40ffeeddu - 0x20000000u * (ULONG)i; V[i].u0 = 0.25f * i; V[i].v0 = 0.75f - 0.125f * i;
        V[i].u1 = 1.5f - i; V[i].v1 = 0.0625f * i;
    }
}

#define VX(i) ((const UCHAR *)&V[i])
static int is_cmd(ULONG off) { return off == V3D_SBEGINTRICMD || off == V3D_SDRAWTRICMD; }

int main(void)
{
    static const ULONG sms[] = { 0x00, 0x01, 0x02, 0x03, 0x0f, 0x3f, 0x3d, 0x3e, 0x3b, 0x7f, 0xbf,
                                 0xff, 0xfd, 0x1f, 0x37 };
    int packed, fog, dif, k, n_pk3 = 0, n_fallback = 0, cases = 0;
    for (k = 0; k < (int)(sizeof sms / sizeof sms[0]); k++)
    for (packed = 0; packed < 2; packed++)
    for (fog = 0; fog < 2; fog++)
    for (dif = 0; dif < 2; dif++) {
        vcr3d_draw d;
        ULONG sm = sms[k], smode = sm | SM_CULL | SM_CULL_NEGATIVE, nw, i, j, ok3;
        int m;
        if (fog && !(sm & SM_WFBI))
            continue;
        cases++;
        draw_of(&d, sm, (ULONG)packed, fog, dif);
        nw = vcr_vtx_words(sm, (ULONG)packed);
        /* 1. the direct path: the switch absent */
        world();
        CHECK(VcrDd3dTriangle(&P, &d, VX(0), VX(1), VX(2)));
        CHECK(rn == 0 && begins == 0);
        CHECK(ntr == (int)(3 * (nw + 1)));
        nd = ntr;
        memcpy(D, tr, sizeof D);
        for (m = 0; m < nd; m++)
            CHECK(D[m].k == T_DIRECT);
        CHECK(D[nw].off == V3D_SBEGINTRICMD && D[2 * nw + 1].off == V3D_SDRAWTRICMD &&
              D[3 * nw + 2].off == V3D_SDRAWTRICMD);
        /* 2. armed, the state's sSetupMode seen */
        world();
        P.cf.on = P.cf.armed = P.cf.staging = 1;
        P.cf.smode = smode;
        P.cf.smode_ok = 1;
        P.prof_on = 1;
        ok3 = vcr_cf_pk3_ok(smode, sm, (ULONG)packed);
        CHECK(VcrDd3dTriangle(&P, &d, VX(0), VX(1), VX(2)));
        if (ok3) {
            n_pk3++;
            /* ONE packet 3: nothing staged, nothing stored direct, no room asked */
            CHECK(ntr == 0 && nroom == 0 && nstageroom == 0);
            CHECK(begins == 1 && ends == 1 && rn == 1 + 3 * nw);
            CHECK(ring[0] == vcr_cf_pk3(smode, 3, VCR_CF_PK3_INDEPENDENT, (ULONG)packed));
            CHECK(((ring[0] >> 22) & 0xf) == ((smode >> 16) & 0xf) && ((ring[0] >> 10) & 0xff) == sm);
            /* the words: the direct path's writes, in order, the commands left out */
            for (i = 0, j = 1, m = 0; m < nd; m++) {
                if (is_cmd(D[m].off))
                    continue;
                CHECK(j < rn && ring[j] == D[m].val);
                j++; i++;
            }
            CHECK(i == 3 * nw && j == rn);
            CHECK(P.cf.cnt[VCR_CF_C_TRIS] == 1 && P.g2d_busy == 1);
            CHECK(P.vtx_sent == 1 + 3 * nw);
        } else {
            n_fallback++;
            /* the direct path's own writes, every one, staged in order */
            CHECK(rn == 0 && begins == 0 && ntr == nd);
            for (m = 0; m < nd && m < ntr; m++)
                CHECK(tr[m].k == T_STAGE && tr[m].off == D[m].off && tr[m].val == D[m].val);
            CHECK(P.cf.cnt[VCR_CF_C_TRIS] == 0 && nroom == 0 && nstageroom == 3);
        }
        /* 3. armed, but no sSetupMode staged since the arm: the staged direct writes */
        world();
        P.cf.on = P.cf.armed = P.cf.staging = 1;
        P.cf.smode = smode;
        CHECK(VcrDd3dTriangle(&P, &d, VX(0), VX(1), VX(2)));
        CHECK(rn == 0 && ntr == nd);
        for (m = 0; m < nd && m < ntr; m++)
            CHECK(tr[m].k == T_STAGE && tr[m].off == D[m].off && tr[m].val == D[m].val);
        /* 4. a state for another vertex format: never a header that rewrites it */
        world();
        P.cf.on = P.cf.armed = P.cf.staging = 1;
        P.cf.smode = smode ^ SM_Z;
        P.cf.smode_ok = 1;
        CHECK(VcrDd3dTriangle(&P, &d, VX(0), VX(1), VX(2)));
        CHECK(rn == 0 && ntr == nd);
        /* 5. the ring refused (a failure in VcrDdCfBegin): FALSE, nothing stored */
        if (ok3) {
            world();
            P.cf.on = P.cf.armed = P.cf.staging = 1;
            P.cf.smode = smode;
            P.cf.smode_ok = 1;
            begin_fail = 1;
            CHECK(!VcrDd3dTriangle(&P, &d, VX(0), VX(1), VX(2)));
            CHECK(rn == 0 && ntr == 0 && ends == 0 && P.cf.cnt[VCR_CF_C_TRIS] == 0 && P.g2d_busy == 0);
        }
    }
    printf("CASES %d\nPK3 %d\nFALLBACK %d\n", cases, n_pk3, n_fallback);
    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''

H_FUNCS = (("display/vcrdd_3d.c", ("static void wu(", "static void wf(", "static ULONG vertex_seq(",
                                   "static BOOL emit(", "static BOOL tri_pk3(", "BOOL VcrDd3dTriangle(")),)
H_TYPES = (("display/vcrdd_3d.h", ("vcr3d_draw",)), ("display/vcrdd_3d.c", ("vtx_seq",)))


def _program():
    funcs, types = [], []
    for rel, sigs in H_FUNCS:
        src = _read(rel)
        funcs += [f"/* ---- {rel}: {sig.strip('(')} */\n" + _fn(src, sig) for sig in sigs]
    for rel, names in H_TYPES:
        src = _read(rel)
        for name in names:
            m = re.search(r"typedef struct " + name + r" \{.*?\n\} " + name + ";", src, re.S)
            assert m, f"{rel}: no struct {name}"
            types.append(f"/* ---- {rel}: {name} */\n" + m.group(0))
    return HARNESS.replace("/*@TYPES@*/", "\n".join(types)).replace("/*@FUNCS@*/", "\n".join(funcs))


def test_a_triangle_is_one_packet_three_of_the_direct_paths_words(tmp_path):
    """The TRUE vcrdd_3d.c triangle path on the host, for 15 vertex formats x
    packed or float colour x vertex fog x a diffuse colour or none. Absent: the
    direct path's 3 x (words + command) register writes. Armed with the
    state's sSetupMode seen: ONE packet 3 - its header carries exactly that
    sSetupMode ([19:16] at [25:22], the parameter mask at [17:10]) and its
    3 x words are the direct path's writes, in order, the commands left out -
    no room check, no status read, no register store. Anything packet 3
    cannot carry (a packed colour with only one of RGB and A; no sSetupMode
    staged since the arm; a state for another vertex format) goes out as the
    direct path's own writes, every one, staged in order. A ring that refuses
    (a failure): FALSE, nothing stored, nothing counted. Skips loudly without
    a host compiler."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the D3DCmdFifo triangle path was NOT run")
    src = tmp_path / "cmdfifo_tri.c"
    src.write_text(_program())
    exe = tmp_path / "cmdfifo_tri"
    r = subprocess.run([cc, "-std=gnu11", "-O0", "-g", "-Wall", "-I", str(KMD / "include"),
                        "-I", str(KMD / "common"), str(src), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build:\n{r.stderr}"
    assert "warning" not in r.stderr, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    out = r.stdout + r.stderr
    assert r.returncode == 0 and "PASSED: 0 failure(s)" in out and "FAIL " not in out, out
    got = dict(ln.split(" ", 1) for ln in out.splitlines() if ln.split(" ", 1)[0] in ("CASES", "PK3", "FALLBACK"))
    # 15 formats x 2 colour forms x diffuse or not, plus vertex fog for the 10 with Wfbi
    assert int(got["CASES"]) == 15 * 2 * 2 + 10 * 2 * 2, got
    # refused only for a packed colour with one of RGB, A: 0x01 0x02 (no Wfbi) and
    # 0x3d 0x3e 0xfd (Wfbi: fog or not), each with a diffuse colour or none
    assert int(got["FALLBACK"]) == 2 * 2 + 3 * 2 * 2, got
    assert int(got["PK3"]) + int(got["FALLBACK"]) == int(got["CASES"]), got


# ---- the log --------------------------------------------------------------------------------

def _vcrdd_calls(src):
    """every VcrDd(...) call: (level, code, [args]) - args split at top-level commas"""
    out = []
    for m in re.finditer(r"\bVcrDd\(", src):
        i, depth, args, cur, s = m.end(), 1, [], "", None
        while depth:
            ch = src[i]
            if s:
                cur += ch
                if ch == "\\":
                    cur += src[i + 1]
                    i += 1
                elif ch == s:
                    s = None
            elif ch in "\"'":
                s = ch
                cur += ch
            elif ch == "(":
                depth += 1
                cur += ch
            elif ch == ")":
                depth -= 1
                if depth:
                    cur += ch
            elif ch == "," and depth == 1:
                args.append(cur.strip())
                cur = ""
            else:
                cur += ch
            i += 1
        args.append(cur.strip())
        out.append(args)
    return out


def _cstr(expr):
    """the concatenated string literal(s) of an expression that is only literals"""
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"', expr)
    s = "".join(parts)
    return s.replace("\\\\", "\\").replace('\\"', '"')


def _longest_literal(expr, src):
    """the longest string a %s argument can be: any literal in it (a ternary of
    literals) and any string a cf_refusal / cf_failure it calls can return"""
    cands = [len(_cstr(f'"{x}"')) for x in re.findall(r'"((?:[^"\\]|\\.)*)"', expr)]
    for fn in ("cf_refusal", "cf_failure"):
        if fn + "(" in expr:
            body = _fn(src, f"static const char *{fn}(")
            cands += [len(_cstr(f'"{x}"')) for x in re.findall(r'return "((?:[^"\\]|\\.)*)";', body)]
    assert cands, expr
    return max(cands)


def test_every_515_line_is_whole_in_the_ring():
    """The ring keeps 95 characters a message (VCR_LOG_MSG_LEN 96): every
    vcrdd_cmdfifo.c line, expanded at its worst (%x 8, %u 10 - every counter
    at 2^32 - 1 - %s the longest string it can be), fits, so no line is ever
    cut. That is why the disarm reasons have a line of their own (what 10):
    beside the four counters of what 8 they came to 175 characters - and
    eight is all that line holds (95 exactly)."""
    src = CFC
    width = int(re.search(r"#define VCR_LOG_MSG_LEN\s+(\d+)", _read("include/vcr_log.h")).group(1)) - 1
    assert width == 95
    calls = _vcrdd_calls(_code(src))
    # 515 what 1-10, what 3 twice (a failure, and the arm's read-back) and 9 twice (on, unused)
    assert len(calls) == 12, len(calls)
    worst = {}
    for args in calls:
        assert args[1] == "VCR_EV_DD_CMDFIFO", args[:2]
        fmt_i = next(i for i, a in enumerate(args) if a.startswith('"'))
        fmt = _cstr(args[fmt_i])
        rest = args[fmt_i + 1:]
        specs = re.findall(r"%[-0-9]*[a-z]", fmt)
        assert len(specs) == len(rest), (fmt, rest)
        n = len(re.sub(r"%[-0-9]*[a-z]", "", fmt))
        for sp, a in zip(specs, rest):
            n += {"%x": 8, "%u": 10, "%d": 11}.get(sp) or _longest_literal(a, src)
        worst[fmt] = n
        assert n <= width, (fmt, n)
    whats = sorted({a[2] for a in calls})
    assert whats == sorted(f"VCR_CFE_{w}" for w in ("FIRST_ARM", "REFUSED", "FAILED", "PRINT", "RESET",
                                                  "COUNT_A", "COUNT_B", "COUNT_C", "SWITCH", "DISARMS"))


def test_the_disarm_reasons_are_appended_and_all_reported():
    """VCR_CF_D_TRT (review 2026-12-22) went on the END of the reasons, so the
    seven before it keep their numbers, and 515 what 10 reports every reason
    in enum order - b..d the three a frame can cost (direct, texflush, trt)."""
    enum = CFH[CFH.index("VCR_CF_D_DIRECT = 0,"):]
    enum = enum[:enum.index("};")]
    names = re.findall(r"\b(VCR_CF_D_\w+)", _code(enum))
    assert names == ["VCR_CF_D_DIRECT", "VCR_CF_D_TEXFLUSH", "VCR_CF_D_ASSERT", "VCR_CF_D_TERM",
                     "VCR_CF_D_GLIDE", "VCR_CF_D_TOOL", "VCR_CF_D_CTXGONE", "VCR_CF_D_TRT", "VCR_CF_D_N"]
    call = next(a for a in _vcrdd_calls(_code(CFC)) if a[2] == "VCR_CFE_DISARMS")
    assert call[3:6] == ["d[VCR_CF_D_DIRECT]", "d[VCR_CF_D_TEXFLUSH]", "d[VCR_CF_D_TRT]"], call
    assert _cstr(call[6]) == "disarms " + "/".join(["%u"] * (len(names) - 1))
    assert call[7:] == [f"d[{n}]" for n in names[:-1]], call
    # the disarm counts every reason below VCR_CF_D_N
    assert "if (why < VCR_CF_D_N) f->disarms[why]++;" in _c(CFC, "BOOL VcrDdCfDisarm(")
    # the decode table and the ABI comment name it
    line = next(ln for ln in EVH.splitlines() if "VCR_EV_DD_CMDFIFO" in ln)
    assert "direct/texflush/assert/term/glide/tool/ctxgone/trt" in line and "d=trt" in line
    assert re.search(r"#define VCR_CFE_DISARMS\s+10u\s+/\*[^\n]*\bd=trt \*/", IOH)


def test_event_515_is_decoded_and_its_switch_word_named_bit_by_bit():
    sys.path.insert(0, str(KMD / "tools"))
    import vcrlog  # noqa: E402
    ev = vcrlog.load_events()
    assert ev[515][0] == "DD_CMDFIFO"
    for what in range(1, 11):
        assert f"{what} " in ev[515][1]
    e = {"seq": 1, "ms": 1, "src": 2, "level": 2, "code": 515, "pid": 4, "a": 9, "b": 0x1b,
         "c": 1, "d": 0xff000, "msg": "m"}
    assert vcrlog.bit_detail(e) == "D3DCmdFifo: arm v3 paranoid bisect"
    e["b"] = 0x24
    assert vcrlog.bit_detail(e) == "D3DCmdFifo: texflush 0x20"
    e["a"] = 1
    assert vcrlog.bit_detail(e) == ""
    # no double quote inside the event text (the table is a C string)
    line = next(ln for ln in EVH.splitlines() if "VCR_EV_DD_CMDFIFO" in ln)
    assert line.count('"') == 2


def test_the_readme_says_off_and_not_on_silicon():
    row = next(ln for ln in README.splitlines() if ln.startswith("| `D3DCmdFifo` |"))
    assert "default OFF (absent = 0)" in row and "NOT yet run on silicon" in row
    assert "nor on the 86Box bed" in row
    for fact in ("`[0x18000, 0x117000)`", "0x118000", "event **515**", "Bit 0 (0x01)", "bit 1 (0x02)",
                 "bit 2 RESERVED", "bit 3 (0x08)", "bit 4 (0x10)", "`IOCTL_VCR_RESET_ENGINE`"):
        assert fact in row, fact
    # the old "no command FIFO of our own" bullet is corrected, not left beside the row
    assert "CMDFIFO is Glide's alone" not in README
    plan = _read("docs/d3d-plan.md")
    assert "Phase 1a implemented 2026-12-22 behind" in plan and "NOT yet run on the" in plan
