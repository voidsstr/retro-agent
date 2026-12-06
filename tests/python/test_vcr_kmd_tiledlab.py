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
  VSA-100 is never armed, a bad request changes nothing, arming waits for no
  Direct3D context and no Glide owner (BUSY), the counters and the
  once-per-context log, the refusals with their reasons (a texture, the
  desktop's own pages on every layout, the Z by its own pitch), the warnings,
  the whole fills, the region table (evicted, forgotten, bounded).
- vcrdd_ddraw.c's lab helpers (lab_cpu, lab_fill_uniform, lab_blt, lab_gone)
  run from their TRUE source against fake DDI types: what reaches VcrDdLabCpu
  for a Lock, a fill, a copy, a system-memory or a compressed surface.
- vcrctl's `lab` runs from its TRUE source against a fake escape: the exit
  code a script reads for every answer.
The harnesses skip LOUDLY without a host C compiler.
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


def _squash(src):
    """one space for every run of white space: a statement pinned whole, line
    breaks and indentation aside"""
    return re.sub(r"\s+", " ", src)


def _display_sources():
    return {f.name: _code(f.read_text(encoding="latin-1")) for f in DISP.glob("*.c")}


def test_every_hal_hook_is_behind_the_switch():
    """The lab off is the proven driver: each place the HAL reaches into the
    lab tests g_vcr_lab first, and nothing else calls the lab's functions."""
    d3d = _code(_read("display/vcrdd_d3d.c"))
    tgt = _fn(d3d, "static ULONG target_of(vcr_d3dctx *c)")
    # target_of zeroes the target - both words - before anything can set them
    assert tgt.index("memset(t, 0, sizeof *t);") < tgt.index("if (g_vcr_lab)")
    # the WHOLE call, every argument: a z_alloc larger than the Z's own bytes
    # lets its last tile row run past the surface; an nlab under 4 decides
    # with no counter moving; the context goes by its handle, 1-based like
    # every other context line; a colour target that is a texture says so
    assert _squash(
        "if (g_vcr_lab) VcrDdLabTarget(c->pd, t, (c->rt->ddsCaps.dwCaps & DDSCAPS_TEXTURE) != 0, "
        "t->z_on ? z_pitch * z_h : 0, (ULONG)(c - g_ctx) + 1, c->lab, "
        "sizeof c->lab / sizeof c->lab[0]);") in _squash(tgt), tgt
    # ... and z_pitch x z_h are the Z surface's own bytes, set nowhere else
    assert re.findall(r"(?<![\w>.])z_pitch\s*=\s*([^,;]+)", tgt) == \
        ["0", "(ULONG)c->zb->lpGbl->lPitch"], tgt
    assert re.findall(r"(?<![\w>.])z_h\s*=\s*([^,;]+)", tgt) == ["0", "c->zb->lpGbl->wHeight"], tgt
    assert re.search(r"^\s+ULONG\s+lab\[(\d+)\];", d3d, re.M).group(1) == "14"
    dd = _code(_read("display/vcrdd_ddraw.c"))
    lock = _fn(dd, "static DWORD APIENTRY Dd_Lock(")
    assert re.search(r"if \(g_vcr_lab\)\n\s+lab_cpu\(pd, VCR_LABW_LOCK, p->lpDDSurface, 0\);", lock)
    blt = _fn(dd, "static DWORD APIENTRY Dd_Blt(")
    assert re.search(r"if \(g_vcr_lab\)\n\s+lab_blt\(pd, p\);", blt)
    gone = _fn(dd, "static DWORD APIENTRY Dd_DestroySurface(")
    assert re.search(r"if \(g_vcr_lab\)\n\s+lab_gone\(pd, p->lpDDSurface\);", gone)
    # every call of the lab's entry points, everywhere in the display DLL
    calls = []
    for name, src in _display_sources().items():
        for m in re.finditer(r"\b(VcrDdLabTarget|VcrDdLabCpu|VcrDdLabEscape|VcrDdLabForget|"
                             r"VcrDdD3dContexts|lab_cpu|lab_blt|lab_fill_uniform|lab_gone)\(", src):
            line_start = src.rfind("\n", 0, m.start()) + 1
            if re.match(r"(static |ULONG |void )", src[line_start:]):
                continue                    # a definition, not a call
            calls.append((name, m.group(1)))
    assert sorted(calls) == sorted([
        ("vcrdd_d3d.c", "VcrDdLabTarget"),
        ("vcrdd_ddraw.c", "lab_cpu"),       # Dd_Lock
        ("vcrdd_ddraw.c", "lab_blt"),       # Dd_Blt
        ("vcrdd_ddraw.c", "lab_fill_uniform"),  # lab_blt
        ("vcrdd_ddraw.c", "lab_cpu"),       # lab_blt: depth fill
        ("vcrdd_ddraw.c", "lab_cpu"),       # lab_blt: dest
        ("vcrdd_ddraw.c", "lab_cpu"),       # lab_blt: source
        ("vcrdd_ddraw.c", "VcrDdLabCpu"),   # lab_cpu
        ("vcrdd_ddraw.c", "lab_gone"),      # Dd_DestroySurface
        ("vcrdd_ddraw.c", "VcrDdLabForget"),  # lab_gone
        ("vcrdd_escape.c", "VcrDdLabEscape"),
        ("vcrdd_lab.c", "VcrDdD3dContexts"),  # LAB_CONTEXTS(): the escape's BUSY test
    ]), calls
    # what LAB_CONTEXTS() counts: every context slot in use, any PDEV
    ctxs = _fn(d3d, "ULONG VcrDdD3dContexts(void)")
    assert "for (i = 0; i < MAX_CTX; i++)" in ctxs and "n += g_ctx[i].in_use != 0;" in ctxs


def test_the_words_are_set_in_one_place_and_patched_in_one_place():
    """col_word/aux_word: written by VcrDdLabTarget, and since 2026-12-06 by
    target_of's tiled-render-target branch (Diag\\D3DFeat bit 0, on the shadow's
    own memory) - an `else` of the lab, so the two never both set them; read by
    the one patch in VcrDd3dTarget, which runs before the writes are sent."""
    writers = []
    for name, src in _display_sources().items():
        writers += [(name, m) for m in re.findall(r"\b(?:col|aux)_word\s*=[^=]", src)]
    assert sorted(n for n, _ in writers) == ["vcrdd_d3d.c", "vcrdd_d3d.c", "vcrdd_lab.c",
                                             "vcrdd_lab.c"], writers
    tof = _fn(_code(_read("display/vcrdd_d3d.c")), "static ULONG target_of(")
    assert tof.index("if (g_vcr_lab)") < tof.index("else if (c->pd->trt) {") < \
        tof.index("t->col_word = VCR_BS_TILED | tiles;")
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
            # every other 514 call site NAMES its 'what' (VCR_DDE_*, pinned by
            # test_vcr_kmd_fifoguard.py's allocation test); a bare 24 there
            # would be the lab's code taken by a second line
            assert not re.search(r"VCR_EV_DD_ENGINE,\s*(?:24|0x18)u?\b", src), name
    esc = _code(_read("display/vcrdd_escape.c"))
    sup = _fn(esc, "static BOOL supported(")
    assert "case VCR_ESC_LAB:" in sup
    assert re.search(r"case VCR_ESC_LAB:\n\s+return VcrDdLabEscape\(pd, cjIn, pvIn, cjOut, pvOut\);",
                     esc)
    # the request is validated in full before anything changes, the VSA-100
    # test last; only then whether a change must wait (BUSY)
    fn = _fn(lab, "ULONG VcrDdLabEscape(")
    order = [fn.index(s) for s in ("VCR_LABR_BAD_SIZE", "VCR_LABR_BAD_MASK", "VCR_LABR_BAD_VALUE",
                                   "VCR_LABR_BAD_RESERVED", "!pd->napalm", "VCR_LABR_BUSY",
                                   "lab_set(before, after)")]
    assert order == sorted(order), order
    # a change to non-zero bits waits for no context and no Glide owner; off
    # (and no change) is always taken
    assert re.search(r"if \(after != before && after && \(contexts \|\| pd->exclusive_pid\)\)\n"
                     r"\s+result = VCR_LABR_BUSY;\n\s+else if \(after != before\)\n"
                     r"\s+lab_set\(before, after\);", fn), fn
    assert "contexts = LAB_CONTEXTS();" in fn
    assert re.search(r"#ifdef VCR_HAVE_DDI\n#define LAB_CONTEXTS\(\)\s+VcrDdD3dContexts\(\)\n#else\n"
                     r"#define LAB_CONTEXTS\(\)\s+0u\n#endif", lab), lab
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
 * the DDK types it uses, a VCR_PDEV with the fields it reads, VcrDd recorded.
 * VCR_HAVE_DDI as the real build: the escape asks VcrDdD3dContexts, which the
 * harness answers */
#include <stddef.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define VCR_HAVE_DDI 1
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
    ULONG exclusive_pid;
} VCR_PDEV;
void VcrDd(ULONG level, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...);
ULONG VcrDdD3dContexts(void);
static HANDLE EngGetCurrentProcessId(void) { return (HANDLE)(ULONG_PTR)4242; }
"""

HARNESS = r"""
#include "vcrdd_lab.c"
#include "../common/vcr_fmt.c"

static int fails, checks;
#define CHECK(c, m) do { checks++; if (!(c)) { fails++; printf("FAIL line %d: %s\n", __LINE__, m); } } while (0)

/* the Direct3D contexts open now (vcrdd_d3d.c VcrDdD3dContexts), as the
 * test sets them */
static ULONG fake_contexts;
ULONG VcrDdD3dContexts(void)
{
    return fake_contexts;
}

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

/* `vcrctl lab` and `vcrctl lab set <bits>` */
static ULONG rd(VCR_PDEV *pd)
{
    return esc(pd, 0, 0, 0, sizeof(vcr_lab_req));
}

static ULONG arm(VCR_PDEV *pd, ULONG bits)
{
    esc(pd, VCR_LAB_MASK, bits, 0, sizeof(vcr_lab_req));
    return rs.result;
}

/* a target as target_of hands it to the lab: both words 0; the Z with its
 * own pitch (tgt: the colour's) */
static vcr3d_target tgtz(ULONG rt, ULONG pitch, ULONG w, ULONG h, ULONG z_on, ULONG z, ULONG zpitch)
{
    vcr3d_target t;
    memset(&t, 0, sizeof t);
    t.fmt = VCR_RT_16;
    t.rt_off = rt; t.rt_pitch = pitch; t.width = w; t.height = h;
    t.z_on = z_on; t.z_off = z; t.z_pitch = z_on ? zpitch : 0;
    return t;
}

static vcr3d_target tgt(ULONG rt, ULONG pitch, ULONG w, ULONG h, ULONG z_on, ULONG z)
{
    return tgtz(rt, pitch, w, h, z_on, z, pitch);
}

/* the warnings of one kind so far */
static ULONG warns(VCR_PDEV *pd, ULONG kind)
{
    rd(pd);
    return rs.warn[kind];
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
    VCR_PDEV v5, v3, deskhi, deskpin, deskvm, desk1k, deskodd;
    vcr3d_target t;
    vcr_lab_req rq;
    ULONG lab0[14], lab1[14], lab2[14], small[3], two[6], n, i, w, f;
    /* the V5 at 1280x1024x16, the desktop at the top of 64 MB */
    board(&v5, 1, 1280, 1024, 2560, (64u << 20) - 2560u * 1024u);
    board(&v3, 0, 1280, 1024, 2560, (64u << 20) - 2560u * 1024u);
    memset(lab0, 0, sizeof lab0);
    memset(lab1, 0, sizeof lab1);

    /* at load: off, and off decides nothing, warns of nothing, logs nothing */
    CHECK(g_vcr_lab == 0 && g_vcr_lab_writes == 0, "0 when the DLL loads");
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab0, 14);
    CHECK(t.col_word == 0 && t.aux_word == 0, "off: both words 0 - linear");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x500000, 2560u * 1024u, 0);
    VcrDdLabForget(&v5, 0x500000);
    CHECK(nlog == 0, "off: silent");

    /* a read changes nothing */
    CHECK(rd(&v5) == sizeof rs, "answered: the answer's size");
    CHECK(rs.size == sizeof rs && rs.result == VCR_LABR_OK && rs.bits == 0 && rs.before == 0 &&
          rs.changes == 0 && rs.targets == 0 && rs.regions == 0 && rs.whole_fills == 0 &&
          rs.untracked == 0 && rs.contexts == 0 && rs.owner_pid == 0, "a read: nothing armed");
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

    /* BUSY: the bits are armed only while no Direct3D context is open and no
     * Glide program holds the board - a run keeps one layout. A read, and a
     * request that changes nothing, are always answered */
    fake_contexts = 2;
    CHECK(arm(&v5, VCR_LAB_TILED_Z) == VCR_LABR_BUSY && rs.bits == 0 && g_vcr_lab == 0 &&
          rs.changes == 0 && rs.contexts == 2 && rs.owner_pid == 0,
          "a context open: BUSY, nothing armed");
    CHECK(rd(&v5) == sizeof rs && rs.result == VCR_LABR_OK && rs.contexts == 2,
          "a read while busy: answered");
    CHECK(arm(&v5, 0) == VCR_LABR_OK && g_vcr_lab == 0 && rs.changes == 0, "0 -> 0 while busy");
    fake_contexts = 0;
    v5.exclusive_pid = 777;
    CHECK(arm(&v5, VCR_LAB_MASK) == VCR_LABR_BUSY && g_vcr_lab == 0 && rs.owner_pid == 777 &&
          rs.contexts == 0, "a Glide program holds the board: BUSY");
    v5.exclusive_pid = 0;
    CHECK(nlog == 0, "a refused change logs nothing");

    /* set 1: the Z tiled - one line, at WARN, the bits before and after */
    esc(&v5, VCR_LAB_MASK, VCR_LAB_TILED_Z, 0, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_OK && rs.bits == 1 && rs.before == 0 && rs.changes == 1 &&
          g_vcr_lab == 1, "set 1");
    CHECK(nlog == 1 && lg_code == VCR_EV_DD_ENGINE && lg_a == VCR_DDE_LAB && lg_b == VCR_LABE_BITS &&
          lg_c == 0 && lg_d == 1 && lg_lv == VCR_LV_WARN, "514/24: the bits");
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab0, 14);
    CHECK(t.aux_word == 0x8014u && t.col_word == 0, "the Z 20 tiles, the colour linear");
    CHECK(nlog == 2 && lg_a == VCR_DDE_LAB &&
          lg_b == (VCR_LABE_TARGET | VCR_LABT_LINEAR << 8 | VCR_LABT_TILED << 16 | 1u << 24) &&
          lg_c == 0x280000 && lg_d == 0x500000 && lg_lv == VCR_LV_INFO,
          "514/24: the target, context 1 (the handle ContextCreate gave)");
    CHECK(strncmp(lg_msg, "lab ctx 1 ", 10) == 0, "the text names context 1");
    /* every DP2 asks again: one line per context and target */
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab0, 14);
    CHECK(nlog == 2 && t.aux_word == 0x8014u, "the same target again: decided, not logged");
    t = tgt(0x500000 + 0x280000, 2560, 1280, 1024, 1, 0x500000);  /* the flip chain's other buffer */
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab0, 14);
    CHECK(nlog == 3, "another target of the context: logged");
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 2, lab1, 14);
    CHECK(nlog == 4 && (lg_b >> 24) == 2, "another context: logged, with its handle");
    rd(&v5);
    CHECK(rs.bits == 1 && rs.changes == 1 && rs.targets == 3 && rs.z_tiled == 3 && rs.rt_tiled == 0 &&
          rs.rt_refused == 0 && rs.z_refused == 0 && rs.regions == 1 && rs.last_why == 0 &&
          rs.untracked == 0, "the counters: three targets, one tiled buffer");
    CHECK(nlog == 4, "a read logs nothing");

    /* the CPU over the tiled Z [0x500000, 0x780000): warned once, counted */
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x501000, 128, 0);
    CHECK(nlog == 5 && lg_b == (VCR_LABE_CPU | VCR_LABW_LOCK << 8) && lg_c == 0x501000 &&
          lg_d == 128 && lg_lv == VCR_LV_WARN, "514/24: a Lock on the tiled Z");
    /* a fill of one value over all of it: the same bytes either way - noted
     * at INFO, counted apart, never a warning */
    VcrDdLabCpu(&v5, VCR_LABW_DEPTHFILL, 0x500000, 2560u * 1024u, 1);
    CHECK(nlog == 6 && lg_b == (VCR_LABE_CPU | VCR_LABW_DEPTHFILL << 8 | 1u << 16) &&
          lg_lv == VCR_LV_INFO, "a depth fill of one value over all of it: INFO");
    VcrDdLabCpu(&v5, VCR_LABW_BLT, 0x400000, 0x400000, 1);          /* a larger one around it */
    CHECK(nlog == 6, "the second: counted, not logged");
    /* ... but one value over PART of it leaves the rest's tiled bytes as they were */
    VcrDdLabCpu(&v5, VCR_LABW_DEPTHFILL, 0x500000, 2560u * 512u, 1);
    CHECK(nlog == 7 && lg_b == (VCR_LABE_CPU | VCR_LABW_DEPTHFILL << 8) && lg_lv == VCR_LV_WARN,
          "one value over half of it: a WARNING");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x500000, 2560u * 1024u, 0);
    VcrDdLabCpu(&v5, VCR_LABW_BLT, 0x280000, 2560u * 1024u, 0);     /* the linear colour */
    VcrDdLabCpu(&v5, VCR_LABW_BLT, 0x500000 - 16, 16, 0);           /* ends where the Z starts */
    VcrDdLabCpu(&v5, VCR_LABW_BLT, 0x500000 + 2560u * 1024u, 16, 0);/* starts where it ends */
    VcrDdLabCpu(&v3, VCR_LABW_LOCK, 0x500000, 16, 0);               /* another PDEV */
    VcrDdLabCpu(&v5, 0, 0x500000, 16, 0);
    VcrDdLabCpu(&v5, VCR_LABW_COUNT, 0x500000, 16, 0);
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x500000, 0, 0);                /* no bytes */
    CHECK(nlog == 7, "the rest counted, not logged");
    rd(&v5);
    CHECK(rs.warn[VCR_LABW_LOCK] == 2 && rs.warn[VCR_LABW_DEPTHFILL] == 1 && rs.warn[VCR_LABW_BLT] == 0 &&
          rs.warn[0] == 0 && rs.whole_fills == 2, "the warnings counted by kind, whole fills apart");

    /* set 3: both; a change starts the counters again, not `changes` */
    g_vcr_lab_writes = 7;                           /* as VcrDd3dTarget counts them */
    rd(&v5);
    CHECK(rs.writes_tiled == 7, "writes_tiled: what VcrDd3dTarget counted");
    esc(&v5, VCR_LAB_MASK, VCR_LAB_TILED_Z | VCR_LAB_TILED_RT, 0, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_OK && rs.bits == 3 && rs.before == 1 && rs.changes == 2 &&
          rs.targets == 0 && rs.warn[VCR_LABW_LOCK] == 0 && rs.regions == 0 && rs.writes_tiled == 0 &&
          g_vcr_lab_writes == 0 && rs.whole_fills == 0, "set 3: the last run's counts gone");
    CHECK(nlog == 8 && lg_b == VCR_LABE_BITS && lg_c == 1 && lg_d == 3, "514/24: 1 -> 3");
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab0, 14);
    CHECK(t.col_word == 0x8014u && t.aux_word == 0x8014u && nlog == 9,
          "both 20 tiles - and the context logs again after the change");
    /* the board decides, not the bits: armed on the V5, a target on a
     * Voodoo3's PDEV asks for nothing and stays linear */
    memset(lab0, 0, sizeof lab0);
    rd(&v5);
    n = rs.rt_refused + rs.z_refused;
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v3, &t, 0, 2560u * 1024u, 1, lab0, 14);
    CHECK(t.col_word == 0 && t.aux_word == 0, "a Voodoo3's target, armed: linear");
    CHECK(((lg_b >> 8) & 0xff) == VCR_LABT_LINEAR && ((lg_b >> 16) & 0xff) == VCR_LABT_LINEAR &&
          lg_lv == VCR_LV_INFO, "logged as linear: nothing asked");
    rd(&v5);
    CHECK(rs.rt_refused + rs.z_refused == n, "nothing asked, nothing refused");

    /* render to texture: a colour target that is a texture is refused - the
     * TMU samples it and TEXBLT copies it, both linearly; its Z is tiled */
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x01000000, 512, 256, 256, 1, 0x01100000);
    VcrDdLabTarget(&v5, &t, 1, 512u * 256u, 1, lab0, 14);
    CHECK(t.col_word == 0 && t.aux_word == 0x8004u, "a texture: linear; its Z: 4 tiles");
    CHECK(lg_lv == VCR_LV_WARN &&
          ((lg_b >> 8) & 0xff) == (VCR_LABT_REFUSED | VCR_TILED_WHY_TEXTURE),
          "logged at WARN with its reason");
    CHECK(strstr(lg_msg, "a texture") != NULL, "and its words");
    rd(&v5);
    CHECK(rs.rt_refused == 1 && rs.last_why == VCR_TILED_WHY_TEXTURE && rs.last_off == 0x01000000,
          "counted, the last refusal");
    /* the same surface, not a texture: tiled */
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x01000000, 512, 256, 256, 1, 0x01100000);
    VcrDdLabTarget(&v5, &t, 0, 512u * 256u, 1, lab0, 14);
    CHECK(t.col_word == 0x8004u, "a plain target of that shape: tiled");

    /* the refusals, each with its reason; a refused buffer stays linear */
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500010);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab0, 14);
    CHECK(t.col_word == 0x8014u && t.aux_word == 0, "a Z off its page: refused alone");
    CHECK(lg_lv == VCR_LV_WARN && ((lg_b >> 16) & 0xff) == (VCR_LABT_REFUSED | VCR_TILED_WHY_BASE),
          "logged at WARN with its reason");
    rd(&v5);
    CHECK(rs.z_refused == 1 && rs.last_why == VCR_TILED_WHY_BASE && rs.last_off == 0x500010 &&
          rs.last_pitch == 2560 && rs.last_rows == 1024, "last_refusal: the Z");
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x280000, 1600, 800, 600, 1, 0x500000);                 /* 800x600x16 */
    t.col_word = t.aux_word = 0xdeadu;      /* armed, the lab's verdict is the word */
    VcrDdLabTarget(&v5, &t, 0, 1600u * 600u, 1, lab0, 14);
    CHECK(t.col_word == 0 && t.aux_word == 0, "800x600x16: both refused - 0, never a word kept");
    rd(&v5);
    CHECK(rs.last_why == VCR_TILED_WHY_PITCH && rs.last_off == 0x280000, "pitch not n*128");
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x01800000, 3200, 1600, 1200, 1, 0x01c00000);           /* 1600x1200x16 */
    VcrDdLabTarget(&v5, &t, 0, 3200u * 1200u, 1, lab0, 14);
    CHECK(t.col_word == 0 && t.aux_word == 0, "1600x1200: a part tile row past a heap block");
    rd(&v5);
    CHECK(rs.last_why == VCR_TILED_WHY_HEIGHT, "rows not n*32");
    /* ... unless the allocation holds it: a Z surface 1216 rows tall */
    memset(lab0, 0, sizeof lab0);
    VcrDdLabTarget(&v5, &t, 0, 3200u * 1216u, 1, lab0, 14);
    CHECK(t.aux_word == (25u | 0x8000u) && t.col_word == 0, "the Z's 38 tile rows fit its block");
    /* its region is the 38 tile rows: one value over its 1200 rows leaves the
     * last tile row's pages as they were - a warning; over all 1216, whole */
    w = warns(&v5, VCR_LABW_DEPTHFILL);
    f = rs.whole_fills;
    VcrDdLabCpu(&v5, VCR_LABW_DEPTHFILL, 0x01c00000, 3200u * 1200u, 1);
    CHECK(warns(&v5, VCR_LABW_DEPTHFILL) == w + 1 && rs.whole_fills == f,
          "one value over the 1200 rows: WARN");
    VcrDdLabCpu(&v5, VCR_LABW_DEPTHFILL, 0x01c00000, 3200u * 1216u, 1);
    CHECK(warns(&v5, VCR_LABW_DEPTHFILL) == w + 1 && rs.whole_fills == f + 1,
          "over all 1216: the same bytes either way");

    /* the colour and the Z each by their own pitch: a 640x480 target over a
     * 1024x768 Z - and the warnings know the Z's own extent, 2048 x 480 */
    memset(lab0, 0, sizeof lab0);
    t = tgtz(0x02000000, 1280, 640, 480, 1, 0x02200000, 2048);
    VcrDdLabTarget(&v5, &t, 0, 2048u * 768u, 1, lab0, 14);
    CHECK(t.col_word == 0x800au && t.aux_word == 0x8010u, "10 tiles, and 16 tiles");
    w = warns(&v5, VCR_LABW_LOCK);
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x02200000 + 1280u * 480u, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w + 1, "inside the Z's 2048 x 480, past 1280 x 480");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x02200000 + 2048u * 480u, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w + 1, "past the Z's tiled rows: nothing");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x02000000 + 1280u * 480u, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w + 1, "past the colour's: nothing");

    /* the desktop as the target: its own pages, on every layout */
    n = 3200u * 1200u;
    board(&deskhi, 1, 1600, 1200, 3200, (64u << 20) - ((n + 0xfffu) & ~0xfffu));
    memset(lab0, 0, sizeof lab0);
    t = tgt((64u << 20) - ((n + 0xfffu) & ~0xfffu), 3200, 1600, 1200, 0, 0);
    VcrDdLabTarget(&deskhi, &t, 0, 0, 1, lab0, 14);
    CHECK(t.col_word == 0, "the desktop at the very top: no room for the last tile row");
    board(&deskpin, 1, 1600, 1200, 3200, 32u << 20);                /* Diag\DesktopOffset */
    memset(lab0, 0, sizeof lab0);
    t = tgt(32u << 20, 3200, 1600, 1200, 0, 0);
    VcrDdLabTarget(&deskpin, &t, 0, 0, 1, lab0, 14);
    CHECK(t.col_word == 0, "pinned, 32 MB above it: not the desktop's - refused");
    rd(&deskpin);
    CHECK(rs.last_why == VCR_TILED_WHY_HEIGHT && rs.last_off == (32u << 20), "rows not n*32");
    board(&deskvm, 1, 1600, 1200, 3200, 0);                         /* the VM: the heap above */
    memset(lab0, 0, sizeof lab0);
    t = tgt(0, 3200, 1600, 1200, 0, 0);
    VcrDdLabTarget(&deskvm, &t, 0, 0, 1, lab0, 14);
    CHECK(t.col_word == 0, "the desktop at 0, the heap from its next page: refused");
    board(&desk1k, 1, 1280, 1024, 2560, 32u << 20);                 /* whole tile rows */
    memset(lab0, 0, sizeof lab0);
    t = tgt(32u << 20, 2560, 1280, 1024, 0, 0);
    VcrDdLabTarget(&desk1k, &t, 0, 0, 1, lab0, 14);
    CHECK(t.col_word == 0x8014u, "1280x1024 pinned: its own bytes, tiled");
    /* its own pages run to the end of the page its last byte is on: 320x479
     * (5 tiles, 15 tile rows = 307,200) ends 640 bytes short of that page's
     * end - the desktop is tiled; a heap block of the same shape is not */
    board(&deskodd, 1, 320, 479, 640, 32u << 20);
    memset(lab0, 0, sizeof lab0);
    t = tgt(32u << 20, 640, 320, 479, 0, 0);
    VcrDdLabTarget(&deskodd, &t, 0, 0, 1, lab0, 14);
    CHECK(t.col_word == 0x8005u, "a part tile row inside the desktop's last page: tiled");
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x00100000, 640, 320, 479, 0, 0);
    VcrDdLabTarget(&deskodd, &t, 0, 0, 1, lab0, 14);
    CHECK(t.col_word == 0, "the same shape in the heap: pitch x rows, 640 bytes short");
    memset(lab0, 0, sizeof lab0);
    t = tgt(0x00100000, 3200, 1600, 1200, 0, 0);                    /* a back buffer: a heap block */
    VcrDdLabTarget(&deskpin, &t, 0, 0, 1, lab0, 14);
    CHECK(t.col_word == 0, "a buffer elsewhere: pitch x rows and nothing past");

    /* a record too small for any line: decided, uncounted - and untracked says so */
    rd(&v5);
    n = rs.untracked;
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 3, small, 3);
    CHECK(t.col_word == 0x8014u && t.aux_word == 0x8014u, "no room to record: decided");
    rd(&v5);
    CHECK(rs.untracked == n + 1, "untracked: the counts are short");
    /* a record with room for two targets: the third is decided, not counted */
    memset(two, 0, sizeof two);
    for (i = 0; i < 3; i++) {
        t = tgt(0x03000000 + i * 0x00400000, 2560, 1280, 1024, 1, 0x500000);
        VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 4, two, 6);
    }
    rd(&v5);
    CHECK(rs.untracked == n + 2 && two[1] == 2, "a full record: the third untracked");

    /* the region table: the same buffer drawn for more rows grows; full, the
     * oldest goes and untracked says the warnings may miss it */
    CHECK(arm(&v5, VCR_LAB_TILED_Z) == VCR_LABR_OK && rs.regions == 0 && rs.untracked == 0,
          "3 -> 1: the regions go with the counters");
    memset(lab2, 0, sizeof lab2);
    t = tgt(0x00100000, 2560, 1280, 512, 1, 0x00800000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab2, 14);
    w = warns(&v5, VCR_LABW_LOCK);
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x00800000 + 2560u * 600u, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w, "512 rows tiled: row 600 is not");
    t = tgt(0x00100000, 2560, 1280, 1024, 1, 0x00800000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab2, 14);
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x00800000 + 2560u * 600u, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w + 1 && rs.regions == 1, "1024 rows: one region, grown");
    for (i = 1; i < 17; i++) {
        memset(lab2, 0, sizeof lab2);
        t = tgt(0x00100000, 2560, 1280, 1024, 1, 0x00800000 + i * 0x00300000);
        VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab2, 14);
        if (i == 15) {
            rd(&v5);
            CHECK(rs.regions == 16 && rs.untracked == 0, "16 tiled buffers: every one known");
        }
    }
    rd(&v5);
    CHECK(rs.regions == 16 && rs.untracked == 1, "the 17th: one went, and it says so");
    w = warns(&v5, VCR_LABW_LOCK);
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x00800000, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w, "the oldest is the one that went");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x00800000 + 1 * 0x00300000, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w + 1, "the next oldest is still known");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x00800000 + 16 * 0x00300000, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w + 2, "and the newest");
    memset(lab2, 0, sizeof lab2);
    t = tgt(0x00100000, 2560, 1280, 1024, 1, 0x03c00000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab2, 14);
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x00800000 + 1 * 0x00300000, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w + 2 && rs.untracked == 2, "the 18th: the next oldest went");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x00800000 + 2 * 0x00300000, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w + 3, "the one after it stays");

    /* a destroyed surface leaves (Dd_DestroySurface): the memory it held is
     * handed out again only after that, and is no buffer of the lab's */
    rd(&v5);
    n = rs.regions;
    w = rs.warn[VCR_LABW_LOCK];
    VcrDdLabForget(&v3, 0x00800000 + 2 * 0x00300000);               /* another PDEV's */
    VcrDdLabForget(&v5, 0x00800000 + 2 * 0x00300000 + 0x1000);      /* not a base */
    rd(&v5);
    CHECK(rs.regions == n, "only the PDEV's own buffer at that base");
    VcrDdLabForget(&v5, 0x00800000 + 2 * 0x00300000);
    rd(&v5);
    CHECK(rs.regions == n - 1, "forgotten");
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x00800000 + 2 * 0x00300000, 16, 0);
    CHECK(warns(&v5, VCR_LABW_LOCK) == w, "a surface placed there later: no warning");
    n = rs.untracked;
    memset(lab2, 0, sizeof lab2);
    t = tgt(0x00100000, 2560, 1280, 1024, 1, 0x00800000 + 2 * 0x00300000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab2, 14);
    rd(&v5);
    CHECK(rs.regions == 16 && rs.untracked == n, "the freed slot is taken before any goes");

    /* armed, a context open: a change is BUSY, off is always taken */
    fake_contexts = 1;
    CHECK(arm(&v5, VCR_LAB_MASK) == VCR_LABR_BUSY && rs.bits == 1 && g_vcr_lab == 1 &&
          rs.regions == 16, "1 -> 3 with a context open: BUSY, the run's state kept");
    CHECK(arm(&v5, VCR_LAB_TILED_Z) == VCR_LABR_OK && rs.bits == 1, "1 -> 1: no change, no refusal");
    n = rs.changes;
    esc(&v5, VCR_LAB_MASK, 0, 0, sizeof(vcr_lab_req));
    CHECK(rs.result == VCR_LABR_OK && rs.bits == 0 && rs.before == 1 && rs.changes == n + 1 &&
          g_vcr_lab == 0, "set 0 with a context open: taken");
    CHECK(lg_b == VCR_LABE_BITS && lg_c == 1 && lg_d == 0 && lg_lv == VCR_LV_INFO, "514/24: 1 -> 0");
    fake_contexts = 0;
    n = nlog;
    t = tgt(0x280000, 2560, 1280, 1024, 1, 0x500000);
    VcrDdLabTarget(&v5, &t, 0, 2560u * 1024u, 1, lab1, 14);
    VcrDdLabCpu(&v5, VCR_LABW_LOCK, 0x500000, 16, 0);
    CHECK(t.col_word == 0 && t.aux_word == 0 && nlog == n, "off again: linear, silent");
    /* the same bits twice is not a change */
    esc(&v5, VCR_LAB_MASK, 0, 0, sizeof(vcr_lab_req));
    CHECK(rs.changes == 4 && nlog == n, "0 -> 0: no change");

    printf("%s %d checks, %d failed\n", fails ? "FAILED" : "ALL OK", checks, fails);
    return fails != 0;
}
"""


def _cc():
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("SKIPPED LOUDLY: no host C compiler - the lab's true source was not run")
    return cc


def _build_and_run(cc, src, exe, extra=()):
    r = subprocess.run([cc, "-std=c11", "-O0", "-g", "-Wall", "-Werror", *extra, str(src), "-o",
                        str(exe)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "ALL OK" in r.stdout, r.stdout + r.stderr


def test_the_lab_from_its_true_source(tmp_path):
    cc = _cc()
    disp = tmp_path / "display"
    disp.mkdir()
    (tmp_path / "include").symlink_to(INC)
    (tmp_path / "common").symlink_to(KMD / "common")
    shutil.copy(DISP / "vcrdd_lab.c", disp / "vcrdd_lab.c")      # the TRUE source
    shutil.copy(DISP / "vcrdd_3d.h", disp / "vcrdd_3d.h")        # the TRUE vcr3d_target
    (disp / "vcrdd.h").write_text(FAKE_VCRDD_H)
    (disp / "harness.c").write_text(HARNESS)
    _build_and_run(cc, disp / "harness.c", tmp_path / "harness")


# --- vcrdd_ddraw.c's lab helpers from their TRUE source -------------------------

FAKE_DDI = r"""
/* the host fake for vcrdd_ddraw.c's lab helpers (test_vcr_kmd_tiledlab.py):
 * the DirectDraw DDI fields they read, under the DDK's names and flag values
 * (ddraw.h, ddrawint.h), and the two lab entry points recorded */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int ULONG, DWORD;
typedef int LONG, BOOL;
typedef uintptr_t FLATPTR;
typedef struct { LONG left, top, right, bottom; } RECTL;
typedef struct { DWORD dwSize, dwFlags, dwFourCC, dwRGBBitCount; } DDPIXELFORMAT;
typedef struct {
    FLATPTR fpVidMem;
    LONG lPitch;            /* a compressed surface: its linear size */
    DWORD wHeight, wWidth;
    DDPIXELFORMAT ddpfSurface;
} DD_SURFACE_GLOBAL;
typedef struct { DWORD dwCaps; } DDSCAPS;
typedef struct { DD_SURFACE_GLOBAL *lpGbl; DWORD dwFlags; DDSCAPS ddsCaps; } DD_SURFACE_LOCAL,
    *PDD_SURFACE_LOCAL;
typedef struct {
    PDD_SURFACE_LOCAL lpDDDestSurface;
    RECTL rDest;
    PDD_SURFACE_LOCAL lpDDSrcSurface;
    RECTL rSrc;
    DWORD dwFlags;
    BOOL IsClipped;
} DD_BLTDATA, *PDD_BLTDATA;
typedef struct { ULONG bpp; } VCR_PDEV;
#define DDSCAPS_SYSTEMMEMORY        0x00000800
#define DDRAWISURF_HASPIXELFORMAT   0x00002000
#define DDPF_FOURCC                 0x00000004
#define DDBLT_ASYNC                 0x00000200
#define DDBLT_COLORFILL             0x00000400
#define DDBLT_KEYSRC                0x00008000
#define DDBLT_ROP                   0x00020000
#define DDBLT_WAIT                  0x01000000
#define DDBLT_DEPTHFILL             0x02000000
#define DDBLT_DONOTWAIT             0x08000000
#include "vcr_types.h"
#include "vcr_ioctl.h"

static int nc, nf;
static ULONG c_kind[8], c_off[8], c_bytes[8], c_uni[8], f_off[8];
void VcrDdLabCpu(VCR_PDEV *pd, ULONG kind, ULONG off, ULONG bytes, ULONG uniform)
{
    (void)pd;
    if (nc < 8) {
        c_kind[nc] = kind; c_off[nc] = off; c_bytes[nc] = bytes; c_uni[nc] = uniform;
    }
    nc++;
}
void VcrDdLabForget(VCR_PDEV *pd, ULONG off)
{
    (void)pd;
    if (nf < 8)
        f_off[nf] = off;
    nf++;
}
"""

DDI_MAIN = r"""
static int fails, checks;
#define CHECK(c, m) do { checks++; if (!(c)) { fails++; printf("FAIL line %d: %s\n", __LINE__, m); } } while (0)

static void surf(DD_SURFACE_LOCAL *l, DD_SURFACE_GLOBAL *g, ULONG off, LONG pitch, DWORD w, DWORD h,
                 DWORD caps)
{
    memset(l, 0, sizeof *l);
    memset(g, 0, sizeof *g);
    l->lpGbl = g;
    l->ddsCaps.dwCaps = caps;
    g->fpVidMem = off; g->lPitch = pitch; g->wWidth = w; g->wHeight = h;
}

static DD_BLTDATA blt(PDD_SURFACE_LOCAL d, PDD_SURFACE_LOCAL s, DWORD flags, LONG l, LONG t,
                      LONG r, LONG b)
{
    DD_BLTDATA p;
    memset(&p, 0, sizeof p);
    p.lpDDDestSurface = d; p.lpDDSrcSurface = s; p.dwFlags = flags;
    p.rDest.left = l; p.rDest.top = t; p.rDest.right = r; p.rDest.bottom = b;
    p.rSrc = p.rDest;
    return p;
}

/* one lab_blt, and what reached VcrDdLabCpu */
static void run(VCR_PDEV *pd, DD_BLTDATA *p)
{
    nc = nf = 0;
    lab_blt(pd, p);
}

int main(void)
{
    VCR_PDEV pd = { 16 };
    DD_SURFACE_GLOBAL gz, grt, gsys, gfcc, gpad, g32;
    DD_SURFACE_LOCAL z, rt, sys, fcc, pad, s32;
    DD_BLTDATA b;
    /* a 1024x768x16 Z (2048 bytes a row, no padding), a 1280x1024x16 colour */
    surf(&z, &gz, 0x500000, 2048, 1024, 768, 0);
    surf(&rt, &grt, 0x280000, 2560, 1280, 1024, 0);

    /* a depth fill of the whole surface: one call, every byte, one value */
    b = blt(&z, NULL, DDBLT_DEPTHFILL | DDBLT_WAIT, 0, 0, 1024, 768);
    run(&pd, &b);
    CHECK(nc == 1 && c_kind[0] == VCR_LABW_DEPTHFILL && c_off[0] == 0x500000 &&
          c_bytes[0] == 2048u * 768u && c_uni[0] == 1, "a whole depth fill: uniform");
    /* a part of it, a clip list, a padded row: not every byte */
    b = blt(&z, NULL, DDBLT_DEPTHFILL, 0, 0, 1024, 767);
    run(&pd, &b);
    CHECK(nc == 1 && c_uni[0] == 0, "one row short");
    b = blt(&z, NULL, DDBLT_DEPTHFILL, 1, 0, 1024, 768);
    run(&pd, &b);
    CHECK(nc == 1 && c_uni[0] == 0, "one column short");
    b = blt(&z, NULL, DDBLT_DEPTHFILL, 0, 0, 1024, 768);
    b.IsClipped = 1;
    run(&pd, &b);
    CHECK(nc == 1 && c_uni[0] == 0, "clipped");
    surf(&pad, &gpad, 0x900000, 2048 + 64, 1024, 768, 0);
    b = blt(&pad, NULL, DDBLT_DEPTHFILL, 0, 0, 1024, 768);
    run(&pd, &b);
    CHECK(nc == 1 && c_uni[0] == 0 && c_bytes[0] == 2112u * 768u, "a padded pitch: the padding is skipped");

    /* a colour fill of the whole surface: the destination alone, uniform -
     * whatever the source pointer holds */
    b = blt(&rt, &z, DDBLT_COLORFILL | DDBLT_WAIT | DDBLT_ASYNC | DDBLT_DONOTWAIT, 0, 0, 1280, 1024);
    run(&pd, &b);
    CHECK(nc == 1 && c_kind[0] == VCR_LABW_BLT && c_off[0] == 0x280000 &&
          c_bytes[0] == 2560u * 1024u && c_uni[0] == 1, "a whole colour fill: uniform, no source");
    /* a keyed or raster-op fill writes what it pleases */
    b = blt(&rt, NULL, DDBLT_COLORFILL | DDBLT_KEYSRC, 0, 0, 1280, 1024);
    run(&pd, &b);
    CHECK(nc == 1 && c_uni[0] == 0, "a keyed fill");
    b = blt(&rt, NULL, DDBLT_COLORFILL | DDBLT_ROP, 0, 0, 1280, 1024);
    run(&pd, &b);
    CHECK(nc == 1 && c_uni[0] == 0, "a ROP fill");
    /* a copy: the destination and the source, neither uniform */
    b = blt(&rt, &z, DDBLT_WAIT | DDBLT_ROP, 0, 0, 1024, 768);
    run(&pd, &b);
    CHECK(nc == 2 && c_kind[0] == VCR_LABW_BLT && c_off[0] == 0x280000 && c_uni[0] == 0 &&
          c_kind[1] == VCR_LABW_BLT && c_off[1] == 0x500000 && c_bytes[1] == 2048u * 768u &&
          c_uni[1] == 0, "a copy: both ends");
    /* a surface with its own pixel format: its own bytes per pixel */
    surf(&s32, &g32, 0xc00000, 4096, 1024, 768, 0);
    b = blt(&s32, NULL, DDBLT_COLORFILL, 0, 0, 1024, 768);
    run(&pd, &b);
    CHECK(nc == 1 && c_uni[0] == 0, "no pixel format: the desktop's 2 bytes - 4096 is padded");
    s32.dwFlags = DDRAWISURF_HASPIXELFORMAT;
    g32.ddpfSurface.dwRGBBitCount = 32;
    run(&pd, &b);
    CHECK(nc == 1 && c_uni[0] == 1, "32 bits its own: 4 x 1024 = 4096, whole");

    /* system memory is never the lab's: its fpVidMem is a pointer */
    surf(&sys, &gsys, 0x00500000, 2048, 1024, 768, DDSCAPS_SYSTEMMEMORY);
    b = blt(&sys, NULL, DDBLT_COLORFILL, 0, 0, 1024, 768);
    run(&pd, &b);
    CHECK(nc == 0, "a fill of system memory: nothing");
    b = blt(&rt, &sys, DDBLT_WAIT, 0, 0, 1024, 768);
    run(&pd, &b);
    CHECK(nc == 1 && c_off[0] == 0x280000, "a copy from system memory: the destination alone");
    nc = 0;
    lab_cpu(&pd, VCR_LABW_LOCK, &sys, 0);
    lab_cpu(&pd, VCR_LABW_LOCK, NULL, 0);
    CHECK(nc == 0, "a Lock of system memory, or of nothing: nothing");
    b = blt(NULL, NULL, DDBLT_COLORFILL, 0, 0, 16, 16);
    run(&pd, &b);
    CHECK(nc == 0, "no destination: nothing");

    /* a compressed surface: its "pitch" is its linear size */
    surf(&fcc, &gfcc, 0xa00000, 256 * 256 / 2, 256, 256, 0);
    gfcc.ddpfSurface.dwFlags = DDPF_FOURCC;
    gfcc.ddpfSurface.dwFourCC = 0x31545844;                         /* 'DXT1' */
    nc = 0;
    lab_cpu(&pd, VCR_LABW_LOCK, &fcc, 0);
    CHECK(nc == 1 && c_off[0] == 0xa00000 && c_bytes[0] == 256u * 256u / 2u,
          "a DXT1 256x256: 32 KB, not 32 KB x 256 rows");

    /* a destroyed surface leaves the lab's table: video memory only */
    nf = 0;
    lab_gone(&pd, &z);
    lab_gone(&pd, &sys);
    lab_gone(&pd, NULL);
    CHECK(nf == 1 && f_off[0] == 0x500000, "the Z forgotten; system memory and nothing are not");

    printf("%s %d checks, %d failed\n", fails ? "FAILED" : "ALL OK", checks, fails);
    return fails != 0;
}
"""


def test_the_ddraw_hooks_from_their_true_source(tmp_path):
    """What a Lock, a fill, a copy and a destroyed surface hand the lab:
    vcrdd_ddraw.c's lab_cpu / lab_fill_uniform / lab_blt / lab_gone (and
    vcrdd_d3d.c's FOURCC test) compiled from their TRUE source."""
    cc = _cc()
    dd = _read("display/vcrdd_ddraw.c")
    d3d = _read("display/vcrdd_d3d.c")
    parts = [_fn(d3d, "static DWORD surf_fcc(PDD_SURFACE_LOCAL s)"),
             _fn(d3d, "int VcrDdD3dIsFourCC(PDD_SURFACE_LOCAL s)"),
             _fn(dd, "static ULONG surf_bytespp(VCR_PDEV *pd, PDD_SURFACE_LOCAL s)"),
             _fn(dd, "static void lab_cpu(VCR_PDEV *pd, ULONG kind, PDD_SURFACE_LOCAL s, ULONG uniform)"),
             _fn(dd, "static ULONG lab_fill_uniform(VCR_PDEV *pd, PDD_BLTDATA p)"),
             _fn(dd, "static void lab_blt(VCR_PDEV *pd, PDD_BLTDATA p)"),
             _fn(dd, "static void lab_gone(VCR_PDEV *pd, PDD_SURFACE_LOCAL s)")]
    src = tmp_path / "ddi_harness.c"
    src.write_text(FAKE_DDI + "\n".join(parts) + DDI_MAIN)
    _build_and_run(cc, src, tmp_path / "ddi_harness", ("-I" + str(INC),))


# --- vcrctl lab's exit codes from their TRUE source -----------------------------

VCRCTL_MAIN = r"""
static int fails, checks;
#define CHECK(c, m) do { checks++; if (!(c)) { fails++; printf("FAIL line %d: %s\n", __LINE__, m); } } while (0)

/* the driver, as the test sets it: refuse the escape, or answer `answer` */
static int escapes, refuse;
static ULONG answer;
static vcr_lab_req got;
static int esc(ULONG code, void *in, int cin, void *out, int cout)
{
    vcr_lab_res *rs = (vcr_lab_res *)out;
    escapes++;
    if (code != VCR_ESC_LAB || cin != (int)sizeof got || cout != (int)sizeof *rs || refuse)
        return 0;
    memcpy(&got, in, sizeof got);
    memset(rs, 0, sizeof *rs);
    rs->size = sizeof *rs;
    rs->result = answer;
    return (int)sizeof *rs;
}
"""

VCRCTL_TAIL = r"""
static int lab(const char *a2, const char *a3, ULONG ans)
{
    char *argv[5] = { "vcrctl", "lab", (char *)a2, (char *)a3, NULL };
    int argc = a3 ? 4 : a2 ? 3 : 2;
    answer = ans;
    memset(&got, 0xcc, sizeof got);
    return cmd_lab(argc, argv);
}

int main(void)
{
    char *five[6] = { "vcrctl", "lab", "set", "1", "2", NULL };
    /* a read: mask 0, nothing changes */
    CHECK(lab(NULL, NULL, VCR_LABR_OK) == 0 && got.size == sizeof got && got.mask == 0 &&
          got.value == 0 && got.reserved == 0, "lab: a read, exit 0");
    /* a set: the whole word */
    CHECK(lab("set", "3", VCR_LABR_OK) == 0 && got.mask == VCR_LAB_MASK && got.value == 3,
          "lab set 3: exit 0");
    CHECK(lab("set", "0", VCR_LABR_OK) == 0 && got.mask == VCR_LAB_MASK && got.value == 0,
          "lab set 0: exit 0");
    /* the driver's refusals: never 0 */
    CHECK(lab("set", "1", VCR_LABR_NOT_VSA100) == 1, "not a VSA-100: exit 1");
    CHECK(lab("set", "1", VCR_LABR_BUSY) == 3, "BUSY: exit 3");
    CHECK(lab("set", "4", VCR_LABR_BAD_VALUE) == 2 && got.value == 4, "a bit outside: exit 2");
    CHECK(lab("set", "1", VCR_LABR_BAD_MASK) == 2, "BAD_MASK: exit 2");
    CHECK(lab("set", "1", VCR_LABR_BAD_SIZE) == 2, "BAD_SIZE: exit 2");
    CHECK(lab("set", "1", VCR_LABR_BAD_RESERVED) == 2, "BAD_RESERVED: exit 2");
    CHECK(lab("set", "1", 99) == 2, "an answer it does not know: exit 2, not 0");
    CHECK(lab(NULL, NULL, VCR_LABR_BUSY) == 3, "BUSY even for a read");
    /* the escape refused: not vcr-kmd, or one older than the lab */
    refuse = 1;
    CHECK(lab("set", "1", VCR_LABR_OK) == 1 && lab(NULL, NULL, VCR_LABR_OK) == 1,
          "the escape refused: exit 1");
    refuse = 0;
    /* a request the parser will not take never reaches the driver */
    escapes = 0;
    CHECK(lab("set", NULL, VCR_LABR_OK) == 2, "lab set: no value");
    CHECK(lab("set", "", VCR_LABR_OK) == 2, "lab set '': no value");
    CHECK(lab("set", "zz", VCR_LABR_OK) == 2, "lab set zz: not hex");
    CHECK(lab("set", "1x", VCR_LABR_OK) == 2, "lab set 1x: not all hex");
    CHECK(lab("frob", "1", VCR_LABR_OK) == 2, "lab frob 1: not a verb");
    CHECK(cmd_lab(5, five) == 2, "lab set 1 2: one value");
    CHECK(escapes == 0, "none of them asked the driver");

    printf("%s %d checks, %d failed\n", fails ? "FAILED" : "ALL OK", checks, fails);
    return fails != 0;
}
"""


def test_vcrctl_lab_exit_codes_from_their_true_source(tmp_path):
    """A script arming the lab reads vcrctl's exit code: 0 only when the
    driver did it; 1 not a VSA-100 or the escape refused; 2 a request the
    driver or the parser would not take; 3 BUSY. cmd_lab, lab_result,
    lab_why and fail compiled from their TRUE source, esc faked."""
    cc = _cc()
    ctl = _read("tools/vcrctl.c")
    parts = [_fn(ctl, "static int fail(const char *cmd, const char *why)"),
             _fn(ctl, "static const char *lab_result(ULONG r)"),
             _fn(ctl, "static const char *lab_why(ULONG w)"),
             _fn(ctl, "static int cmd_lab(int argc, char **argv)")]
    head = ("#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n"
            "typedef unsigned int ULONG;\n#include \"vcr_types.h\"\n#include \"vcr_ioctl.h\"\n")
    src = tmp_path / "vcrctl_lab.c"
    src.write_text(head + VCRCTL_MAIN + "\n".join(parts) + VCRCTL_TAIL)
    _build_and_run(cc, src, tmp_path / "vcrctl_lab", ("-I" + str(INC),))
