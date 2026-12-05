"""vcr-kmd: the tiled buffer lab (2026-12-04) - MEASUREMENT ONLY, off unless an
operator arms it, NOT yet run on silicon.

One chip of the V5 6000 fills 0.24-0.96 px/clk under our Direct3D HAL and
1.89-1.98 under Glide on the same chip (evidence/ss2_1204); Glide renders into
TILED colour and aux buffers, the HAL into linear ones. `vcrctl lab set 1`
(the Z tiled) / `set 3` (the Z and the colour buffer) / `set 0` lets an
operator A/B exactly that between d3dprobe runs, with no reboot.

The rules - which buffer may be tiled, the stride word, every refusal's reason
- are include/vcr_tiled.h (tests/native/test_vcr_kmd_tiled.c), and that the
lab off leaves every target write as it was is tests/native/test_vcr_kmd_d3dseq.c.
This file pins the halves around them:

- OFF MEANS OFF: every hook in the HAL is behind `if (g_vcr_lab)`, the global
  has no initialiser and one writer, and nothing in the lab reads or writes the
  registry or talks to the miniport - so 0 at load, and a reboot clears it.
- The stride words are set in ONE place (VcrDdLabTarget) and reach the chip
  through ONE patch of the target sequence (VcrDd3dTarget).
- One 514/24 call site; the escape is wired and validates its input.
- vcrdd_lab.c itself is compiled from its TRUE source on the host, with the
  DDK types and VcrDd faked, and run: off decides nothing, a card that is not a
  VSA-100 is never armed, a bad request changes nothing, the counters and the
  once-per-context log, the refusals with their reasons, the warnings. It
  skips LOUDLY without a host C compiler.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
INC = KMD / "include"
DISP = KMD / "display"


def _read(rel):
    return (KMD / rel).read_text(encoding="latin-1")


def _code(src):
    """the C without its comments - a pin must hold in the code, not in prose"""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    src = re.sub(r"//[^\n]*", "", src)
    return re.sub(r"[ \t]+\n", "\n", src)


def _fn(src, sig):
    """the function DEFINED by sig - a line that starts with it - through its
    closing brace in column 0"""
    m = re.search(r"^" + re.escape(sig), src, re.M)
    assert m, f"no definition starting with {sig!r}"
    j = src.index("\n}\n", m.start())
    return src[m.start():j + 3]


def _display_sources():
    return {f.name: _code(f.read_text(encoding="latin-1")) for f in DISP.glob("*.c")}


def test_every_hal_hook_is_behind_the_switch():
    """The lab off is the proven driver: each place the HAL reaches into the
    lab tests g_vcr_lab first, and nothing else calls the lab's functions."""
    d3d = _code(_read("display/vcrdd_d3d.c"))
    tgt = _fn(d3d, "static ULONG target_of(vcr_d3dctx *c)")
    # target_of zeroes the target - both words - before anything can set them
    assert tgt.index("memset(t, 0, sizeof *t);") < tgt.index("if (g_vcr_lab)")
    assert re.search(r"if \(g_vcr_lab\)\n\s+VcrDdLabTarget\(c->pd, t, ", tgt), tgt
    dd = _code(_read("display/vcrdd_ddraw.c"))
    lock = _fn(dd, "static DWORD APIENTRY Dd_Lock(")
    assert re.search(r"if \(g_vcr_lab\)\n\s+lab_cpu\(pd, VCR_LABW_LOCK, p->lpDDSurface, 0\);", lock)
    blt = _fn(dd, "static DWORD APIENTRY Dd_Blt(")
    assert re.search(r"if \(g_vcr_lab\)\n\s+lab_blt\(pd, p\);", blt)
    # every call of the lab's entry points, everywhere in the display DLL
    calls = []
    for name, src in _display_sources().items():
        for m in re.finditer(r"\b(VcrDdLabTarget|VcrDdLabCpu|VcrDdLabEscape|lab_cpu|lab_blt)\(", src):
            line_start = src.rfind("\n", 0, m.start()) + 1
            if re.match(r"(static |ULONG |void )", src[line_start:]):
                continue                    # a definition, not a call
            calls.append((name, m.group(1)))
    assert sorted(calls) == sorted([
        ("vcrdd_d3d.c", "VcrDdLabTarget"),
        ("vcrdd_ddraw.c", "lab_cpu"),       # Dd_Lock
        ("vcrdd_ddraw.c", "lab_blt"),       # Dd_Blt
        ("vcrdd_ddraw.c", "lab_cpu"),       # lab_blt: depth fill
        ("vcrdd_ddraw.c", "lab_cpu"),       # lab_blt: dest
        ("vcrdd_ddraw.c", "lab_cpu"),       # lab_blt: source
        ("vcrdd_ddraw.c", "VcrDdLabCpu"),   # lab_cpu
        ("vcrdd_escape.c", "VcrDdLabEscape"),
    ]), calls


def test_the_words_are_set_in_one_place_and_patched_in_one_place():
    """col_word/aux_word: written by VcrDdLabTarget alone; read by the one
    patch in VcrDd3dTarget, which runs before the writes are sent."""
    writers = []
    for name, src in _display_sources().items():
        writers += [(name, m) for m in re.findall(r"\b(?:col|aux)_word\s*=[^=]", src)]
    assert [n for n, _ in writers] == ["vcrdd_lab.c", "vcrdd_lab.c"], writers
    tgt = _fn(_code(_read("display/vcrdd_3d.c")), "BOOL VcrDd3dTarget(")
    assert tgt.count("vcr_tiled_patch(") == 1
    assert "tiled = vcr_tiled_patch(w, n, t->col_word, t->aux_word);" in tgt
    assert tgt.index("vcr_tiled_patch(") < tgt.index("w3(pd, w[i].off, w[i].val);")
    assert re.search(r"if \(tiled\)\n\s+g_vcr_lab_writes\+\+;", tgt)
    # the patch replaces the two stride writes' VALUES and nothing else
    tiled_h = _code((INC / "vcr_tiled.h").read_text(encoding="latin-1"))
    patch = _fn(tiled_h, "static __inline unsigned vcr_tiled_patch(")
    assert "w[i].off ==" in patch and "w[i].off =" not in patch.replace("w[i].off ==", "")


def test_the_lab_is_ram_only_and_zero_at_load():
    """No registry, no IOCTL, no miniport: the bits live in one display-DLL
    global with no initialiser (0 when the DLL loads) and one writer."""
    lab = _read("display/vcrdd_lab.c")
    code = _code(lab)
    for banned in ("EngQueryRegistry", "RtlQueryRegistryValues", "RtlWriteRegistryValue",
                   "ZwOpenKey", "ZwSetValueKey", "RegOpenKey", "RegSetValue", "VcrIoctl",
                   "EngDeviceIoControl", "IOCTL_VCR_", "Diag"):
        assert banned not in code, f"vcrdd_lab.c uses {banned}"
    assert re.search(r"^ULONG g_vcr_lab;", code, re.M), "g_vcr_lab must have no initialiser"
    every = "".join(_display_sources().values())
    assert len(re.findall(r"\bg_vcr_lab\s*=[^=]", every)) == 1
    assert "g_vcr_lab = after;" in _fn(code, "static void lab_set(")
    # the miniport and the shared code know nothing of it
    for part in ("miniport", "common"):
        for f in (KMD / part).glob("*.[ch]"):
            assert "g_vcr_lab" not in f.read_text(encoding="latin-1"), f


def test_one_514_24_call_site_and_the_escape_is_wired():
    lab = _code(_read("display/vcrdd_lab.c"))
    assert lab.count("VCR_EV_DD_ENGINE") == 1
    assert "VcrDd(lv, VCR_EV_DD_ENGINE, VCR_DDE_LAB, b, c, d, \"%s\", msg);" in lab
    for name, src in _display_sources().items():
        if name != "vcrdd_lab.c":
            assert "VCR_DDE_LAB" not in src, name
    esc = _code(_read("display/vcrdd_escape.c"))
    sup = _fn(esc, "static BOOL supported(")
    assert "case VCR_ESC_LAB:" in sup
    assert re.search(r"case VCR_ESC_LAB:\n\s+return VcrDdLabEscape\(pd, cjIn, pvIn, cjOut, pvOut\);",
                     esc)
    # the request is validated in full before anything changes, and the
    # VSA-100 test is the last word
    fn = _fn(lab, "ULONG VcrDdLabEscape(")
    order = [fn.index(s) for s in ("VCR_LABR_BAD_SIZE", "VCR_LABR_BAD_MASK", "VCR_LABR_BAD_VALUE",
                                   "VCR_LABR_BAD_RESERVED", "!pd->napalm", "lab_set(before, after)")]
    assert order == sorted(order), order
    mk = _read("Makefile")
    dd_src = mk[mk.index("DD_SRC  :="):]
    dd_src = dd_src[:dd_src.index("\n\n")]
    assert "display/vcrdd_lab.c" in dd_src


def test_vcrctl_lab_speaks_the_header():
    """vcrctl lab's reasons are vcr_tiled.h's, word for word, and it sets the
    whole word (mask = VCR_LAB_MASK) or reads (mask 0)."""
    tiled_h = (INC / "vcr_tiled.h").read_text(encoding="latin-1")
    why = _fn(_code(tiled_h), "static __inline const char *vcr_tiled_why(")
    header = re.findall(r'return "([^"]+)";', why)
    ctl = _code(_read("tools/vcrctl.c"))
    mine = _fn(ctl, "static const char *lab_why(")
    ctl_reasons = re.findall(r'return "([^"]+)";', mine)
    # vcrctl adds "none" for 0 and "?" for an unknown code
    assert [r for r in ctl_reasons if r not in ("none", "?")] == \
        [r for r in header if r not in ("ok", "?")], (ctl_reasons, header)
    cmd = _fn(ctl, "static int cmd_lab(")
    assert "rq.mask = set ? VCR_LAB_MASK : 0;" in cmd
    assert "esc(VCR_ESC_LAB, &rq, sizeof rq, &rs, sizeof rs)" in cmd
    assert '\\"measurement_only\\":true' in cmd
    assert re.search(r'else if \(!strcmp\(cmd, "lab"\)\)\n\s+rc = cmd_lab\(argc, argv\);', ctl)


# --- vcrdd_lab.c from its TRUE source, on the host ----------------------------

FAKE_VCRDD_H = r"""
/* the host fake of display/vcrdd.h for vcrdd_lab.c (test_vcr_kmd_tiledlab.py):
 * the DDK types it uses, a VCR_PDEV with the fields it reads, VcrDd recorded */
#include <stddef.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int ULONG;
typedef int LONG;
typedef unsigned char UCHAR, *PUCHAR;
typedef void *PVOID, *HANDLE;
typedef uintptr_t ULONG_PTR;
typedef int BOOL;
typedef struct { LONG left, top, right, bottom; } RECTL;
#include "../include/vcr_types.h"
#include "../include/vcr_events.h"
#include "../include/vcr_ioctl.h"
#include "../include/vcr_fmt.h"
#include "../include/vcr_ddheap.h"
typedef struct {
    ULONG cx, cy, bpp;
    LONG lDelta;
    PVOID pvRamBase;
    PUCHAR pjScreen;
    ULONG cjVram;
    ULONG napalm;
    ULONG dd_heap_floor;
} VCR_PDEV;
void VcrDd(ULONG level, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...);
static HANDLE EngGetCurrentProcessId(void) { return (HANDLE)(ULONG_PTR)4242; }
"""

HARNESS = r"""
#include "vcrdd_lab.c"
#include "../common/vcr_fmt.c"

static int fails, checks;
#define CHECK(c, m) do { checks++; if (!(c)) { fails++; printf("FAIL line %d: %s\n", __LINE__, m); } } while (0)

static int nlog;
static ULONG lg_lv, lg_code, lg_a, lg_b, lg_c, lg_d;
static char lg_msg[256];
void VcrDd(ULONG level, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...)
{
    va_list ap;
    nlog++;
    lg_lv = level; lg_code = code; lg_a = a; lg_b = b; lg_c = c; lg_d = d;
    va_start(ap, fmt);
    vcr_vsnprintf(lg_msg, sizeof lg_msg, fmt, ap);
    va_end(ap);
    printf("log %u %u/%u b=%x c=%x d=%x: %s\n", level, code, a, b, c, d, lg_msg);
}

static vcr_lab_res rs;
static ULONG esc(VCR_PDEV *pd, ULONG mask, ULONG value, ULONG reserved, ULONG size)
{
    vcr_lab_req rq;
    memset(&rq, 0, sizeof rq);
    rq.size = size; rq.mask = mask; rq.value = value; rq.reserved = reserved;
    memset(&rs, 0xcc, sizeof rs);
    return VcrDdLabEscape(pd, sizeof rq, &rq, sizeof rs, &rs);
}

static vcr3d_target tgt(ULONG rt, ULONG pitch, ULONG w, ULONG h, ULONG z_on, ULONG z)
{
    vcr3d_target t;
    memset(&t, 0, sizeof t);    /* as target_of: both words 0 */
    t.fmt = VCR_RT_16;
    t.rt_off = rt; t.rt_pitch = pitch; t.width = w; t.height = h;
    t.z_on = z_on; t.z_off = z; t.z_pitch = z_on ? pitch : 0;
    return t;
}

static void board(VCR_PDEV *pd, ULONG napalm, ULONG cx, ULONG cy, ULONG pitch, ULONG desk)
{
    memset(pd, 0, sizeof *pd);
    pd->napalm = napalm;
    pd->cx = cx; pd->cy = cy; pd->bpp = 16; pd->lDelta = (LONG)pitch;
    pd->cjVram = 64u << 20;
    pd->pvRamBase = (PVOID)(ULONG_PTR)0x10000000u;
    pd->pjScreen = (PUCHAR)(ULONG_PTR)(0x10000000u + desk);
}

int main(void)
{
    VCR_PDEV v5, v3, deskhi, desklo;
    vcr3d_target t;
    vcr_lab_req rq;
    ULONG lab0[14], lab1[14], small[3], n;
    /* the V5 at 1280x1024x16, the desktop at the top of 64 MB */
    board(&v5, 1, 1280, 1024, 2560, (64u << 20) - 2560u * 1024u);
    board(&v3, 0, 1280, 1024, 2560, (64u << 20) - 2560u * 1024u);
    memset(lab0, 0, sizeof lab0);
    memset(lab1, 0, sizeof lab1);

    /* at load: off, and off decides nothing, warns of nothing, logs nothing */
    CHECK(g_vcr_lab == 0 && g_vcr_lab_writes == 0, "0 when the DLL loads");
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 2560u * 1024u, 0, lab0, 14);
    CHECK(t.col_word == 0 && t.aux_word == 0, "off: both words 0 - linear");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x500000, 2560u * 1024u, 0);
    CHECK(nlog == 0, "off: silent");

    /* a read changes nothing */
    CHECK(esc(&v5, 0, 0, 0, sizeof(vcr_lab_req)) == sizeof rs, "answered: the answer's size");
    CHECK(rs.size == sizeof rs && rs.result == VCR_LABR_OK && rs.bits == 0 && rs.before == 0 &&
          rs.changes == 0 && rs.targets == 0 && rs.regions == 0, "a read: nothing armed");
    /* a card that is not a VSA-100 is never armed */
    esc(&v3, VCR_LAB_MASK, 3, 0, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_NOT_VSA100 && rs.bits == 0 && g_vcr_lab == 0, "Voodoo3: refused");
    /* a bad request changes nothing and says what is wrong */
    esc(&v5, VCR_LAB_MASK, 1, 0, sizeof(vcr_lab_req) - 4);
    CHECK(rs.result == VCR_LABR_BAD_SIZE && g_vcr_lab == 0, "size");
    esc(&v5, 0x4, 0x4, 0, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_BAD_MASK && g_vcr_lab == 0, "a bit outside the lab's");
    esc(&v5, VCR_LAB_TILED_Z, VCR_LAB_TILED_RT, 0, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_BAD_VALUE && g_vcr_lab == 0, "a value outside the mask");
    esc(&v5, VCR_LAB_MASK, 1, 1, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_BAD_RESERVED && g_vcr_lab == 0, "reserved");
    memset(&rq, 0, sizeof rq);
    rq.size = sizeof rq; rq.mask = VCR_LAB_MASK; rq.value = 1;
    CHECK(VcrDdLabEscape(&v5, sizeof rq, &rq, sizeof rs - 1, &rs) == 0 && g_vcr_lab == 0,
          "nowhere to answer: refused, nothing changed");
    CHECK(VcrDdLabEscape(&v5, sizeof rq - 1, &rq, sizeof rs, &rs) == sizeof rs &&
          rs.result == VCR_LABR_BAD_SIZE && g_vcr_lab == 0, "a short request");
    CHECK(nlog == 0, "no refusal changes anything to log");

    /* set 1: the Z tiled - one line, at WARN, the bits before and after */
    esc(&v5, VCR_LAB_MASK, VCR_LAB_TILED_Z, 0, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_OK && rs.bits == 1 && rs.before == 0 && rs.changes == 1 &&
          g_vcr_lab == 1, "set 1");
    CHECK(nlog == 1 && lg_code == VCR_EV_DD_ENGINE && lg_a == VCR_DDE_LAB && lg_b == VCR_LABE_BITS &&
          lg_c == 0 && lg_d == 1 && lg_lv == VCR_LV_WARN, "514/24: the bits");
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 2560u * 1024u, 0, lab0, 14);
    CHECK(t.aux_word == 0x8014u && t.col_word == 0, "the Z 20 tiles, the colour linear");
    CHECK(nlog == 2 && lg_a == VCR_DDE_LAB &&
          lg_b == (VCR_LABE_TARGET | VCR_LABT_LINEAR << 8 | VCR_LABT_TILED << 16 | 0u << 24) &&
          lg_c == 0x280000 && lg_d == 0x500000 && lg_lv == VCR_LV_INFO, "514/24: the target");
    /* every DP2 asks again: one line per context and target */
    VcrDdLabTarget(&v5, &t, 2560u * 1024u, 0, lab0, 14);
    CHECK(nlog == 2 && t.aux_word == 0x8014u, "the same target again: decided, not logged");
    t = tgt(0x500000 + 0x280000, 2560, 1280, 1024, 1, 0x500000);  /* the flip chain's other buffer */
    VcrDdLabTarget(&v5, &t, 2560u * 1024u, 0, lab0, 14);
    CHECK(nlog == 3, "another target of the context: logged");
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 2560u * 1024u, 1, lab1, 14);
    CHECK(nlog == 4 && (lg_b >> 24) == 1, "another context: logged, with its index");
    esc(&v5, 0, 0, 0, sizeof(vcr_lab_req));
    CHECK(rs.bits == 1 && rs.changes == 1 && rs.targets == 3 && rs.z_tiled == 3 && rs.rt_tiled == 0 &&
          rs.rt_refused == 0 && rs.z_refused == 0 && rs.regions == 1 && rs.last_why == 0,
          "the counters: three targets, one tiled buffer");
    CHECK(nlog == 4, "a read logs nothing");

    /* the CPU over the tiled Z: warned once, counted; elsewhere silent */
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x501000, 128, 0);
    CHECK(nlog == 5 && lg_b == (VCR_LABE_CPU | VCR_LABW_LOCK << 8) && lg_c == 0x501000 &&
          lg_d == 128 && lg_lv == VCR_LV_WARN, "514/24: a Lock on the tiled Z");
    VcrDdLabCpu(&v5, VCR_LABW_DEPTHFILL, 0x500000, 2560u * 1024u, 1);
    CHECK(nlog == 6 && lg_b == (VCR_LABE_CPU | VCR_LABW_DEPTHFILL << 8 | 1u << 16),
          "a whole depth fill: warned, whole");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x500000, 2560u * 1024u, 0);
    VcrDdLabCpu(&v5, VCR_LABW_BLT, 0x280000, 2560u * 1024u, 0);     /* the linear colour */
    VcrDdLabCpu(&v5, VCR_LABW_BLT, 0x500000 - 16, 16, 0);           /* just below the Z */
    VcrDdLabCpu(&v3, VCR_LABW_LOCK, 0x500000, 16, 0);               /* another PDEV */
    VcrDdLabCpu(&v5, 0, 0x500000, 16, 0);
    VcrDdLabCpu(&v5, VCR_LABW_COUNT, 0x500000, 16, 0);
    CHECK(nlog == 6, "the rest counted, not logged");
    esc(&v5, 0, 0, 0, sizeof(vcr_lab_req));
    CHECK(rs.warn[VCR_LABW_LOCK] == 2 && rs.warn[VCR_LABW_DEPTHFILL] == 1 && rs.warn[VCR_LABW_BLT] == 0 &&
          rs.warn[0] == 0, "the warnings counted by kind");

    /* set 3: both; a change starts the counters again, not `changes` */
    esc(&v5, VCR_LAB_MASK, VCR_LAB_TILED_Z | VCR_LAB_TILED_RT, 0, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_OK && rs.bits == 3 && rs.before == 1 && rs.changes == 2 &&
          rs.targets == 0 && rs.warn[VCR_LABW_LOCK] == 0 && rs.regions == 0 && rs.writes_tiled == 0,
          "set 3");
    CHECK(nlog == 7 && lg_b == VCR_LABE_BITS && lg_c == 1 && lg_d == 3, "514/24: 1 -> 3");
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 2560u * 1024u, 0, lab0, 14);
    CHECK(t.col_word == 0x8014u && t.aux_word == 0x8014u && nlog == 8,
          "both 20 tiles - and the context logs again after the change");

    /* the refusals, each with its reason; a refused buffer stays linear */
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500010);
    VcrDdLabTarget(&v5, &t, 2560u * 1024u, 0, lab0, 14);
    CHECK(t.col_word == 0x8014u && t.aux_word == 0, "a Z off its page: refused alone");
    CHECK(lg_lv == VCR_LV_WARN && ((lg_b >> 16) & 0xff) == (VCR_LABT_REFUSED | VCR_TILED_WHY_BASE),
          "logged at WARN with its reason");
    esc(&v5, 0, 0, 0, sizeof(vcr_lab_req));
    CHECK(rs.z_refused == 1 && rs.last_why == VCR_TILED_WHY_BASE && rs.last_off == 0x500010 &&
          rs.last_pitch == 2560 && rs.last_rows == 1024, "last_refusal: the Z");
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x280000, 1600, 800, 600, 1, 0x500000);                 /* 800x600x16 */
    VcrDdLabTarget(&v5, &t, 1600u * 600u, 0, lab0, 14);
    CHECK(t.col_word == 0 && t.aux_word == 0, "800x600x16: both refused");
    esc(&v5, 0, 0, 0, sizeof(vcr_lab_req));
    CHECK(rs.last_why == VCR_TILED_WHY_PITCH && rs.last_off == 0x280000, "pitch not n*128");
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x280000, 3200, 1600, 1200, 1, 0x700000);               /* 1600x1200x16 */
    VcrDdLabTarget(&v5, &t, 3200u * 1200u, 0, lab0, 14);
    CHECK(t.col_word == 0 && t.aux_word == 0, "1600x1200: a part tile row past a heap block");
    esc(&v5, 0, 0, 0, sizeof(vcr_lab_req));
    CHECK(rs.last_why == VCR_TILED_WHY_HEIGHT, "rows not n*32");
    /* ... unless the allocation holds it: a Z surface taller than the target */
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x280000, 3200, 1600, 1200, 1, 0x700000);
    VcrDdLabTarget(&v5, &t, 3200u * 1216u, 0, lab0, 14);
    CHECK(t.aux_word == (25u | 0x8000u) && t.col_word == 0, "the Z's 38 tile rows fit its block");

    /* the desktop as the target: the room it has, not its rows */
    n = 3200u * 1200u;
    board(&deskhi, 1, 1600, 1200, 3200, (64u << 20) - ((n + 0xfffu) & ~0xfffu));
    memset(lab0, 0, sizeof lab0);
    t = tgt((64u << 20) - ((n + 0xfffu) & ~0xfffu), 3200, 1600, 1200, 0, 0);
    VcrDdLabTarget(&deskhi, &t, 0, 0, lab0, 14);
    CHECK(t.col_word == 0, "the desktop at the very top: no room for the last tile row");
    board(&desklo, 1, 1600, 1200, 3200, 32u << 20);                 /* Diag\DesktopOffset */
    memset(lab0, 0, sizeof lab0);
    t = tgt(32u << 20, 3200, 1600, 1200, 0, 0);
    VcrDdLabTarget(&desklo, &t, 0, 0, lab0, 14);
    CHECK(t.col_word == (25u | 0x8000u), "the desktop with video memory above it: room");

    /* a full record stops the lines, never the lab */
    n = nlog;
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 2560u * 1024u, 2, small, 3);
    CHECK(t.col_word == 0x8014u && t.aux_word == 0x8014u && nlog == n, "no room to record: decided");

    /* set 0: off again - linear and silent, INFO */
    esc(&v5, VCR_LAB_MASK, 0, 0, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_OK && rs.bits == 0 && rs.before == 3 && rs.changes == 3 &&
          g_vcr_lab == 0, "set 0");
    CHECK(lg_b == VCR_LABE_BITS && lg_c == 3 && lg_d == 0 && lg_lv == VCR_LV_INFO, "514/24: 3 -> 0");
    n = nlog;
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 2560u * 1024u, 0, lab1, 14);
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x500000, 16, 0);
    CHECK(t.col_word == 0 && t.aux_word == 0 && nlog == n, "off again: linear, silent");
    /* the same bits twice is not a change */
    esc(&v5, VCR_LAB_MASK, 0, 0, sizeof(vcr_lab_req));
    CHECK(rs.changes == 3 && nlog == n, "0 -> 0: no change");

    printf("%s %d checks, %d failed\n", fails ? "FAILED" : "ALL OK", checks, fails);
    return fails != 0;
}
"""


def test_the_lab_from_its_true_source(tmp_path):
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("SKIPPED LOUDLY: no host C compiler - vcrdd_lab.c was not run")
    disp = tmp_path / "display"
    disp.mkdir()
    (tmp_path / "include").symlink_to(INC)
    (tmp_path / "common").symlink_to(KMD / "common")
    shutil.copy(DISP / "vcrdd_lab.c", disp / "vcrdd_lab.c")      # the TRUE source
    shutil.copy(DISP / "vcrdd_3d.h", disp / "vcrdd_3d.h")        # the TRUE vcr3d_target
    (disp / "vcrdd.h").write_text(FAKE_VCRDD_H)
    (disp / "harness.c").write_text(HARNESS)
    exe = tmp_path / "harness"
    r = subprocess.run([cc, "-std=c11", "-O0", "-g", "-Wall", "-Werror", str(disp / "harness.c"),
                        "-o", str(exe)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "ALL OK" in r.stdout, r.stdout + r.stderr
