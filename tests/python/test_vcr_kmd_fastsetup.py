"""vcr-kmd: the Direct3D vertex diet - Diag\\D3DFastSetup (designs G48 + G58
parts A and B, 2026-12-07, clean-room lane; landed default off, run on silicon
2026-12-08; since 2026-12-23 an ABSENT value is VCR_FS_DEFAULT = 0x11 - bits
0 and 4, never the credit - and a value that is present is used as it is, so
an explicit 0 is the proven transport).

2026-12-23, why 0x11 became the default: System Shock 2 +1.8 % and
pixel-exact on .124 (evidence/fastsetup_boots), then Counter-Strike: Source
v34's timedemo +5.2 % - 4.47 fps against 4.25, three clean boots A/B/A2,
every B run above every A run, d3dprobe's exactness set 12/12 alike, 37.55 ->
28.03 setup words a triangle (evidence/perf_1223/css_fs). The read and its
default run here from their TRUE source on the host (VcrDiagGet against a
model of ZwQueryValueKey), beside the read as it was.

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

The 2026-12-07 review (three reviewers) added: a zero take claims only what
its read saw (one foreign burst is one miss, not two); the reserve follows
pciInit0 - every other user of the chip marks it stale and the next refill
reads it again (h5 Glide's hwcInitVideo rewrites the mark from
SST_PCI_LOWTHRESH); the credit runs only where every take fits above the whole
reserve (full >= reserve + 12), else it is refused or turned off, logged; 513
what 35 counts the words emit() really wrote; vcrctl info reports the latched
word; and d3dprobe iterexact checks the packed colour and alpha exactly.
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
DDC = _read("display/vcrdd.c")
ESC = _read("display/vcrdd_escape.c")
D2D = _read("display/vcrdd_2d.c")
E3D = _read("display/vcrdd_3d.c")
D3H = _read("display/vcrdd_3d.h")
D3D = _read("display/vcrdd_d3d.c")
MPC = _read("miniport/vcrmp.c")
MPH = _read("miniport/vcrmp.h")
README = _read("README.md")


# ---- the switch ---------------------------------------------------------------------------

def test_the_switch_is_one_boot_time_word_absent_is_the_default():
    # read once, at boot, in VcrFindAdapter - default VCR_FS_DEFAULT since
    # 2026-12-23 (0 before) - and only passed on
    fa = MPC[MPC.index("static VP_STATUS NTAPI VcrFindAdapter("):]
    fa = fa[:fa.index("hwinfo(x);")]
    assert 'x->d3dfastsetup = VcrDiagGet(L"D3DFastSetup", VCR_FS_DEFAULT);' in fa
    reads = sum(_code(f.read_text(encoding="latin-1")).count('L"D3DFastSetup"')
                for f in (KMD / "miniport").glob("*.c"))
    assert reads == 1, reads
    # the OLD default is gone: no read of it with 0, anywhere in the miniport
    mp = _code("".join(f.read_text(encoding="latin-1") for f in (KMD / "miniport").glob("*.[ch]")))
    assert not re.search(r'VcrDiagGet\(L"D3DFastSetup",\s*0\s*\)', mp)
    # the miniport names no bit: its one VCR_FS_ is the default it reads with,
    # at that read - the display DLL alone acts on the bits
    assert re.findall(r"VCR_FS_\w+", mp) == ["VCR_FS_DEFAULT"]
    assert "ULONG     d3dfastsetup;" in MPH
    fill = _code(_fn(MPC, "static void fill_info("))
    assert "v->d3d_fastsetup = x->d3dfastsetup;" in fill
    # an APPENDED vcr_info field, after the log gate's (and since 2026-12-22
    # followed only by Diag\\D3DCmdFifo's, G47)
    info = IOH[IOH.index("typedef struct vcr_info {"):IOH.index("} vcr_info;")]
    fields = [ln.split() for ln in _code(info).splitlines() if ln.strip().endswith(";")]
    assert fields[-3:] == [["vcr_u32", "log_send;"], ["vcr_u32", "d3d_fastsetup;"],
                           ["vcr_u32", "d3d_cmdfifo;"]]
    # no vcr_info flag bit for it (the M0.1 rule: switch words are fields)
    assert "FASTSETUP" not in "".join(re.findall(r"#define VCR_INFO_F_\w+[^\n]*", IOH)).upper()


# ---- the read itself, from its TRUE source, on the host (2026-12-23) ------------------------

DIAGGET = r'''
/* VcrDiagGet (miniport/vcrmp_log.c) and the D3DFastSetup read
 * (miniport/vcrmp.c VcrFindAdapter), taken from the TRUE source by
 * tests/python/test_vcr_kmd_fastsetup.py, against a model of the Diag key
 * that answers as ZwQueryValueKey(KeyValuePartialInformation) does: a value
 * that is not there - STATUS_OBJECT_NAME_NOT_FOUND; one whose data does not
 * fit - the header, as much data as fits and STATUS_BUFFER_OVERFLOW, an ERROR
 * (NTSTATUS is a 32-bit LONG: 0x80000005 is negative). Beside them the read
 * as it was until 2026-12-23, default 0, frozen here */
#include <stdio.h>
#include <stddef.h>
#include <string.h>
#include <wchar.h>
#include "vcr_ioctl.h"          /* VCR_FS_*, VCR_FS_DEFAULT: the true header */

typedef unsigned int ULONG;      /* 32 bits, as on the target */
typedef int LONG;
typedef LONG NTSTATUS;
typedef unsigned char UCHAR;
typedef unsigned short USHORT;
typedef void *HANDLE;
typedef const wchar_t *PCWSTR;
typedef struct { USHORT Length, MaximumLength; PCWSTR Buffer; } UNICODE_STRING;
/*@TYPES@*/
#define REG_SZ               1
#define REG_BINARY           3
#define REG_DWORD            4
#define REG_DWORD_BIG_ENDIAN 5
#define REG_QWORD           11

static int fails, g_irql, g_open_fails, g_present, g_opens, g_closes;
static ULONG g_type, g_len;
static UCHAR g_data[64];
#define CHECK(c) do { if (!(c)) { printf("FAIL %d: %s\n", __LINE__, #c); fails++; } } while (0)

static HANDLE diag_open(void) { if (g_open_fails) return NULL; g_opens++; return (HANDLE)&g_opens; }
static int KeGetCurrentIrql(void) { return g_irql; }
static void RtlInitUnicodeString(UNICODE_STRING *u, PCWSTR s)
{ u->Buffer = s; u->Length = (USHORT)(wcslen(s) * 2); u->MaximumLength = (USHORT)(u->Length + 2); }
static NTSTATUS ZwQueryValueKey(HANDLE h, UNICODE_STRING *n, ULONG cls, void *out, ULONG len, ULONG *got)
{
    VCR_KEY_VALUE_PARTIAL *kv = out;
    ULONG head = (ULONG)offsetof(VCR_KEY_VALUE_PARTIAL, Data), room;
    if (!h || cls != VCR_KeyValuePartialInformation || wcscmp(n->Buffer, L"D3DFastSetup") || !g_present)
        return (NTSTATUS)0xC0000034u;                   /* STATUS_OBJECT_NAME_NOT_FOUND */
    *got = head + g_len;
    if (len < head)
        return (NTSTATUS)0xC0000023u;                   /* STATUS_BUFFER_TOO_SMALL */
    kv->TitleIndex = 0; kv->Type = g_type; kv->DataLength = g_len;
    room = len - head;
    memcpy((UCHAR *)out + head, g_data, room < g_len ? room : g_len);
    return room < g_len ? (NTSTATUS)0x80000005u : 0;    /* STATUS_BUFFER_OVERFLOW : SUCCESS */
}
static NTSTATUS ZwClose(HANDLE h) { (void)h; g_closes++; return 0; }

/*@FUNCS@*/

struct ext { ULONG d3dfastsetup; };
static ULONG read_now(void)
{ struct ext X, *x = &X; X.d3dfastsetup = 0xdeadbeefu;
  /*@READ@*/
  return x->d3dfastsetup; }
/* the read until 2026-12-23 (vcrmp.c, frozen): an absent value was 0 */
static ULONG read_old(void)
{ struct ext X, *x = &X; x->d3dfastsetup = VcrDiagGet(L"D3DFastSetup", 0); return x->d3dfastsetup; }

static void absent(void) { g_present = 0; }
static void put(ULONG type, const void *p, ULONG len)
{ g_present = 1; g_type = type; g_len = len; memset(g_data, 0, sizeof g_data); memcpy(g_data, p, len); }
static void dword(ULONG v) { put(REG_DWORD, &v, 4); }
static void sz(const char *s)               /* UTF-16LE, with its terminator, as regedit stores it */
{ UCHAR b[64]; ULONG i, n = (ULONG)strlen(s); memset(b, 0, sizeof b);
  for (i = 0; i < n; i++) b[2 * i] = (UCHAR)s[i];
  put(REG_SZ, b, (n + 1) * 2); }

int main(void)
{
    static const UCHAR none[4] = { 0, 0, 0, 0 }, be11[4] = { 0, 0, 0, 0x11 };
    static const UCHAR q5[8] = { 0, 0, 0, 0, 5, 0, 0, 0 };
    /* the default itself, from the true header: bits 0 + 4, never the credit */
    CHECK(VCR_FS_DEFAULT == 0x11u && VCR_FS_DEFAULT == (VCR_FS_PACKED | VCR_FS_W1SHARE));
    CHECK((VCR_FS_DEFAULT & (VCR_FS_CREDIT | VCR_FS_VERIFY | VCR_FS_NORESERVE)) == 0);
    CHECK((VCR_FS_DEFAULT & ~VCR_FS_IMPLEMENTED) == 0 && (VCR_FS_DEFAULT & VCR_FS_RESERVED) == 0);

    /* ABSENT: the default now; 0 before */
    absent(); CHECK(read_now() == 0x11u); CHECK(read_old() == 0);
    printf("ABSENT %x %x\n", read_now(), read_old());
    /* PRESENT: exactly as it is - an explicit 0 turns it off */
    dword(0); CHECK(read_now() == 0); CHECK(read_old() == 0);
    printf("DWORD0 %x\n", read_now());
    dword(0x11); CHECK(read_now() == 0x11u);
    printf("DWORD11 %x\n", read_now());
    dword(0x13); CHECK(read_now() == 0x13u);
    dword(0x02); CHECK(read_now() == 0x02u);        /* the credit only when asked for */
    dword(0xffffffffu); CHECK(read_now() == 0xffffffffu);
    /* any type: the first 4 bytes of a value of 4-12 bytes */
    sz("0"); CHECK(read_now() == 0x30u);             /* 4 bytes: bits 4 + 5 */
    sz("19"); CHECK(read_now() == 0x00390031u);
    sz("0x11"); CHECK(read_now() == 0x00780030u);    /* 10 bytes */
    sz("00000"); CHECK(read_now() == 0x00300030u);   /* 12 bytes: the most that fits */
    put(REG_BINARY, none, 4); CHECK(read_now() == 0);
    put(REG_QWORD, q5, 8); CHECK(read_now() == 0);   /* its low dword */
    put(REG_DWORD_BIG_ENDIAN, be11, 4); CHECK(read_now() == 0x11000000u);
    /* ...and every value it cannot read reads as ABSENT: the default now,
     * where it was 0 - too short, too long, no key, not at PASSIVE */
    sz(""); CHECK(read_now() == 0x11u); CHECK(read_old() == 0);             /* 2 bytes */
    put(REG_BINARY, none, 3); CHECK(read_now() == 0x11u); CHECK(read_old() == 0);
    put(REG_BINARY, none, 0); CHECK(read_now() == 0x11u);
    sz("000000"); CHECK(read_now() == 0x11u); CHECK(read_old() == 0);       /* 14 bytes: overflow */
    printf("LONG %x %x\n", read_now(), read_old());
    dword(0); g_open_fails = 1; CHECK(read_now() == 0x11u); CHECK(read_old() == 0); g_open_fails = 0;
    g_irql = 2; CHECK(read_now() == 0x11u); g_irql = 0;
    CHECK(read_now() == 0);                          /* the explicit 0 again, once it can be read */
    CHECK(g_opens > 0 && g_opens == g_closes);       /* every key it opened, closed */
    printf("PASSED: %d failure(s)\n", fails);
    return fails != 0;
}
'''


def _diagget_program():
    log = _read("miniport/vcrmp_log.c")
    get = _fn(log, "ULONG VcrDiagGet(PCWSTR name, ULONG dflt)")
    m = re.search(r'\n\s*(x->d3dfastsetup = VcrDiagGet\(L"D3DFastSetup", [^;\n]+\);)', MPC)
    assert m, "vcrmp.c: no D3DFastSetup read"
    t = re.search(r"typedef struct \{\n\s+ULONG TitleIndex, Type, DataLength;\n\s+UCHAR Data\[1\];\n"
                  r"\} VCR_KEY_VALUE_PARTIAL;", MPH)
    assert t, "vcrmp.h: no VCR_KEY_VALUE_PARTIAL"
    consts = [re.search(rf"#define {name}\s+[^\n]+", MPH).group(0)
              for name in ("VCR_KeyValuePartialInformation", "VCR_PASSIVE_LEVEL")]
    return (DIAGGET.replace("/*@TYPES@*/", "\n".join([t.group(0)] + consts))
            .replace("/*@FUNCS@*/", "/* ---- miniport/vcrmp_log.c: VcrDiagGet */\n" + get)
            .replace("/*@READ@*/", "/* ---- miniport/vcrmp.c VcrFindAdapter */\n  " + m.group(1)))


def test_the_read_absent_is_0x11_and_an_explicit_0_is_off(tmp_path):
    """VcrDiagGet and VcrFindAdapter's D3DFastSetup read, compiled from their
    TRUE source on the host against a model of ZwQueryValueKey, beside the
    read as it was (default 0). Absent -> 0x11 (it was 0); REG_DWORD 0 -> 0;
    0x11 -> 0x11; 0x13 -> 0x13; any type -> its first 4 bytes when it holds
    4-12; a value it cannot read (2 or 3 bytes, 14, no key, above PASSIVE)
    reads as absent, so it is 0x11 now where it was 0. Skips loudly without a
    host compiler."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - VcrDiagGet's D3DFastSetup default was NOT run")
    src = tmp_path / "diagget.c"
    src.write_text(_diagget_program())
    exe = tmp_path / "diagget"
    r = subprocess.run([cc, "-std=gnu11", "-O0", "-g", "-Wall", "-I", str(KMD / "include"), str(src),
                        "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, f"the VcrDiagGet harness did not build:\n{r.stderr}"
    assert "warning" not in r.stderr, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    out = r.stdout + r.stderr
    assert r.returncode == 0 and "PASSED: 0 failure(s)" in out and "FAIL " not in out, out
    got = dict(ln.split(" ", 1) for ln in out.splitlines()
               if ln.split(" ", 1)[0] in ("ABSENT", "DWORD0", "DWORD11", "LONG"))
    assert got == {"ABSENT": "11 0", "DWORD0": "0", "DWORD11": "11", "LONG": "11 0"}, got


def test_the_bits_are_allocated_once_in_the_table():
    # perf.md P3's order; G58 part C's 7 reserved, G49 part A's 2 and part B's
    # 3 built (2026-12-24, both default off, independent) with their test-only
    # 8; defined in vcr_ioctl.h alone and documented in its M0.1 table
    bits = dict((n, int(v, 16)) for n, v in re.findall(r"#define (VCR_FS_\w+)\s+(0x[0-9a-f]+)u\b", IOH))
    assert bits == {"VCR_FS_PACKED": 0x01, "VCR_FS_CREDIT": 0x02, "VCR_FS_STRIP": 0x04,
                    "VCR_FS_AUTOSTRIP": 0x08, "VCR_FS_W1SHARE": 0x10, "VCR_FS_VERIFY": 0x20,
                    "VCR_FS_NORESERVE": 0x40, "VCR_FS_PRUNE": 0x80, "VCR_FS_NOGUARD": 0x100}
    table = IOH[IOH.index("Diag\\D3DFastSetup  ONE DWORD"):IOH.index("*   lab ")]
    for bit, name in ((0, "VCR_FS_PACKED"), (1, "VCR_FS_CREDIT"),
                      (2, "VCR_FS_STRIP - strip and fan continuation \\(G49 part A"),
                      (3, "VCR_FS_AUTOSTRIP - autostrip of indexed lists \\(G49 part B"),
                      (4, "VCR_FS_W1SHARE"),
                      (5, "VCR_FS_VERIFY"), (6, "VCR_FS_NORESERVE"), (7, "VCR_FS_PRUNE, reserved"),
                      (8, "VCR_FS_NOGUARD - TEST ONLY")):
        assert re.search(rf"bit {bit}\s+{name}", table), name
    assert "bits 9-31     free" in table and "bits 8-31" not in table
    # bits 2 and 3 are built OFF by default: the table says so, and so do the masks
    assert table.count("default OFF, host-proven, NOT yet run on") == 2
    assert "independent of bit 2" in table and "TRIANGLELIST is never autostripped" in table
    assert re.search(r"#define VCR_FS_RESERVED\s+\(VCR_FS_PRUNE\)\n", IOH)
    impl = re.search(r"#define VCR_FS_IMPLEMENTED\s+\(([^)]*)\)", IOH).group(1)
    assert set(re.findall(r"VCR_FS_\w+", impl)) == {
        "VCR_FS_PACKED", "VCR_FS_CREDIT", "VCR_FS_W1SHARE", "VCR_FS_VERIFY", "VCR_FS_NORESERVE",
        "VCR_FS_STRIP", "VCR_FS_AUTOSTRIP", "VCR_FS_NOGUARD"}
    # the default (2026-12-23): bits 0 and 4 by NAME, never a literal, never
    # the credit - and the table says absent is it, an explicit 0 is off, and
    # what absent was before
    assert re.search(r"#define VCR_FS_DEFAULT\s+\(VCR_FS_PACKED \| VCR_FS_W1SHARE\)\n", IOH)
    entry = table[:table.index("Diag\\D3DCmdFifo")]     # this switch's entry, not the next one's
    assert "ABSENT = VCR_FS_DEFAULT = 0x11" in entry and "until then absent = 0." in entry
    assert "used exactly as it is: 0 =" in entry and "absent = 0 = every bit" not in entry
    assert "reads as\n *                   ABSENT: the default, not 0" in entry
    defined = re.compile(r"#\s*define\s+(VCR_FS_\w+)")
    files = [f for part in ("include", "miniport", "display", "common", "tools")
             for f in (KMD / part).rglob("*.[ch]")] + list((REPO / "tests" / "native").glob("*.[ch]"))
    elsewhere = [(f.name, m) for f in files if f.name != "vcr_ioctl.h"
                 for m in defined.findall(f.read_text(encoding="latin-1"))]
    assert not elsewhere, elsewhere
    # 513 what 33-37, the next free one documented past them
    # (38-40: tiled targets; 41-44: the handle table; 45-50: G49's census, 2026-12-23;
    # 51-52: G49 part A, 53-54: G49 part B, 2026-12-24)
    assert "33-37: Diag\\D3DFastSetup" in IOH and "next free 513 what 55" in IOH
    assert "53-54: G49 part B" in IOH
    # the Diag table says what a REG_SZ would read as (VcrDiagGet takes any
    # 4-byte value), and the code comment says where the ignored bits are
    assert 'a REG_SZ "19" would read as 0x00390031' in IOH
    assert "33) has b = the bits armed and c = the word as read, so c & ~b names every" in IOH
    assert "carries it in d" not in IOH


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
    assert "ULONG fast = pd->g2d_ok ? word & VCR_FS_IMPLEMENTED : 0, refused = 0;" in arm
    assert "if (!(fast & VCR_FS_CREDIT))\n        fast &= ~(VCR_FS_VERIFY | VCR_FS_NORESERVE);" in arm
    # any chip: no napalm gate on the arming (the mark's WIDTH is per chip -
    # h5 0x1f, h3 0x0f: the offsets test computes both from the GPL headers)
    mark = _code(_fn(D2D, "static ULONG fifo_mark(VCR_PDEV *pd)"))
    assert "pd->d3d_fast = fast;" in arm
    assert "(pd->napalm ? VCR_PI0_LOWTHRESH_H5 : VCR_PI0_LOWTHRESH_H3)" in mark
    assert mark.count("rd(") == 1 and "rd(pd, VCR_R_PCIINIT0)" in mark
    assert not re.search(r"if \([^)]*napalm", arm)
    # pciInit0 read ONLY with the credit armed (and a reserve wanted), once
    pci = arm.index("fifo_mark(pd)")
    guard = arm.rfind("if (", 0, pci)
    assert arm[guard:pci].startswith("if ((fast & VCR_FS_CREDIT) && !(fast & VCR_FS_NORESERVE))")
    assert arm.count("rd(") == 0 and arm.count("fifo_mark(") == 1
    # ... and only where the credit can run: every take above the whole
    # reserve (vcr_cr_fits) - else REFUSED, the rest of the word kept, logged
    # at WARN with the learned free count in the line
    fits = arm.index("if ((fast & VCR_FS_CREDIT) && !vcr_cr_fits(&pd->cr)) {")
    assert pci < fits < arm.index("pd->d3d_fast = fast;")
    assert "fast &= ~(VCR_FS_CREDIT | VCR_FS_VERIFY | VCR_FS_NORESERVE);\n        refused = 1;" in arm
    assert "VcrDd(refused ? VCR_LV_WARN : VCR_LV_INFO, VCR_EV_DD_D3D, 33, fast, word, pd->cr.reserve," in arm
    assert "pd->cr.stale = 0;" in arm
    # the mark is read in exactly two places, both credit-only: the arming and
    # the re-read after a stale mark
    callers = sorted(f.name + ":" + m for f in (KMD / "display").glob("*.c")
                     for m in re.findall(r"static \w+ (\w+)\([^)]*\)\n\{(?:(?!\n\}\n).)*?fifo_mark\(",
                                         _code(f.read_text(encoding="latin-1")), re.S))
    assert callers == ["vcrdd_2d.c:credit_follow", "vcrdd_2d.c:fast_arm"], callers
    assert sum(_code(f.read_text(encoding="latin-1")).count("VCR_R_PCIINIT0")
               for f in (KMD / "display").glob("*.c")) == 1
    # every write to d3d_fast in the display DLL: cleared, armed, and the
    # credit turned off when a re-read mark no longer fits
    sets = sorted((f.name, m.group(0)) for f in (KMD / "display").glob("*.c")
                  for m in re.finditer(r"\bd3d_fast\s*(=[^=]|\|=|&=|\+\+)[^;]*;",
                                       _code(f.read_text(encoding="latin-1"))))
    assert sets == [("vcrdd_2d.c", "d3d_fast &= ~(VCR_FS_CREDIT | VCR_FS_VERIFY | VCR_FS_NORESERVE);"),
                    ("vcrdd_2d.c", "d3d_fast = 0;"), ("vcrdd_2d.c", "d3d_fast = fast;")], sets
    # appended LAST to the PDEV, after the profile counters (and since
    # 2026-12-22 followed only by the Direct3D command FIFO's state, G47)
    pdev = DDH[DDH.index("typedef struct VCR_PDEV {"):DDH.index("} VCR_PDEV;")]
    fields = [ln.split() for ln in pdev.splitlines() if ln.strip().endswith(";")]
    assert fields[-6:] == [["ULONG", "prof_on;"], ["vcr_prof", "prof;"], ["ULONG", "d3d_fast;"],
                           ["vcr_credit", "cr;"], ["ULONG", "vtx_sent;"], ["vcr_cf", "cf;"]]


# ---- the proven path, with the switch 0 ----------------------------------------------------

def test_every_3d_room_check_goes_through_one_function():
    code = _code(E3D)
    assert "VcrDdRoom(" not in code
    # the same n as the proven driver at every site (G48 1.1: each over-reserves)
    asks = re.findall(r"VcrDd3dRoom\(pd, ([^)]+)\)", code)
    assert asks == ["n > 7 ? n : 7", "12", "8", "4", "5", "4", "3", "3", "2", "n", "0", "1", "7",
                    "n - i < 8 ? n - i : 8"], asks
    # ... and none above VCR_CR_TAKE_MAX, the take vcr_cr_fits keeps above the
    # whole reserve (finding 3 of the 2026-12-07 review): the numbers, the
    # target's max(n, 7) with n <= VCR_3D_TARGET_MAX, the baseline's 8 - and
    # the bare "n" is emit's proven-path ask, never made with the credit armed
    take_max = int(re.search(r"#define VCR_CR_TAKE_MAX\s+(\d+)u", FCH).group(1))
    target_max = int(re.search(r"#define VCR_3D_TARGET_MAX\s+(\d+)", _read("include/vcr_3dseq.h")).group(1))
    nums = [int(a) for a in asks if a.isdigit()]
    assert take_max == 12 and max(nums) == take_max, (take_max, nums)
    assert max(target_max, 7) <= take_max and 8 <= take_max
    em = _code(_fn(E3D, "static BOOL emit(VCR_PDEV *pd, const vcr_regw *w, ULONG n)"))
    off_block = em[em.index("if (!(pd->d3d_fast & VCR_FS_CREDIT)) {"):em.index("if (pd->d3d_fast & VCR_FS_VERIFY)")]
    assert "VcrDd3dRoom(pd, n)" in off_block and em.count("VcrDd3dRoom(pd, n)") == 1
    # and only the 3D emitters call it
    for f in (KMD / "display").glob("*.c"):
        if f.name in ("vcrdd_3d.c", "vcrdd_2d.c"):
            continue
        assert "VcrDd3dRoom(" not in _code(f.read_text(encoding="latin-1")), f.name


def test_the_proven_vertex_path_is_unchanged_with_the_switch_off():
    emit = _code(_fn(E3D, "static BOOL emit(VCR_PDEV *pd, const vcr_regw *w, ULONG n)"))
    off = emit[emit.index("if (!(pd->d3d_fast & VCR_FS_CREDIT)) {"):]
    off = off[:off.index("return TRUE;\n    }") + len("return TRUE;\n    }")]
    # the proven block, plus ONE store gated on an armed word (513 what 35's
    # count of what was written): with D3DFastSetup 0 and D3DFeat bit 1 clear
    # not even that store runs
    assert re.sub(r"\s+", " ", off) == (
        "if (!(pd->d3d_fast & VCR_FS_CREDIT)) { if (!VcrDd3dRoom(pd, n)) return FALSE; "
        "for (i = 0; i < n; i++) w3(pd, w[i].off, w[i].val); "
        "if (pd->d3d_fast || pd->prof_on) pd->vtx_sent += n; return TRUE; }")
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
                                     "w->d.packed = (fast & VCR_FS_PACKED) != 0;")]
    assert order == sorted(order)
    # the payload is no longer the PLAN (vwords, 2026-12-07 review): 513 what 35
    # counts what emit() wrote, so the plan's own word count is gone
    assert "vwords" not in plan and "vwords" not in _code(D3H)
    assert "f.tmu_own_w = 0;" in plan and "f.wfbi_is_rhw = !w->d.fog_vertex;" in plan
    # prepare(): after the texture-coordinate and fog edits, right before the
    # state send - the only place sm/packed/vwords are written
    prep = _code(_fn(D3D, "static BOOL prepare(dp2walk *w)"))
    assert prep.index("w->d.fog_vertex = c->fog_vertex && w->d.spec_off;") < \
        prep.index("vtx_plan(w);") < prep.index("VcrDd3dState(c->pd, &c->regs)")
    assert prep.index("c->regs.setupMode &= ~(SM_W0 | SM_ST0 | SM_W1 | SM_ST1);") < prep.index("vtx_plan(w);")
    for field in ("sm", "packed"):
        writers = [m.group(0) for m in re.finditer(rf"\bd\.{field}\s*=[^=]", _code(D3D))]
        assert len(writers) == 1, (field, writers)
        assert re.search(rf"\bd->{field}\s*=[^=]", _code(E3D)) is None, field
    assert "ULONG sm;" in D3H and "ULONG packed;" in D3H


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
    assert "vcr_cr_reserve_stale(&pd->cr);" in reset and "pd->cr.full = pd->g2d_fifo_full;" in reset
    # every other USER of the chip marks the reserve stale (drop + re-read the
    # mark at the next refill): each HWCEXT request - a Glide session; h5
    # Glide's hwcInitVideo rewrites pciInit0's mark from SST_PCI_LOWTHRESH -
    # a register poke, DrvAssertMode either way, and the engine reset above.
    # Stores only: the mark is read by the credit's refill, never here
    hwc = _code(_fn(ESC, "static void hwc(VCR_PDEV *pd, const vcr_hwc_req *rq, vcr_hwc_res *rs, ULONG cjOut)"))
    assert hwc.index("vcr_cr_reserve_stale(&pd->cr);") < hwc.index("switch (rq->which)")
    esc = _code(_fn(ESC, "ULONG APIENTRY DrvEscape("))
    reg = esc[esc.index("case VCR_ESC_REG:"):esc.index("case VCR_ESC_PCI:")]
    assert reg.index("vcr_cr_reserve_stale(&pd->cr);") < reg.index("IOCTL_VCR_REG")
    am = _code(_fn(DDC, "BOOL APIENTRY DrvAssertMode("))
    assert am.index("vcr_cr_reserve_stale(&pd->cr);") < am.index("if (bEnable)")
    stale_sites = sorted((f.name, n) for f in (KMD / "display").glob("*.c")
                         for n in [_code(f.read_text(encoding="latin-1")).count("vcr_cr_reserve_stale(")]
                         if n)
    # (vcrdd_cmdfifo.c, 2026-12-22: the Direct3D command FIFO's failure path
    # resets the engine through the miniport, as G01's reset does - its
    # bookkeeping inline, because DrvAssertMode reaches it and G01's
    # VcrDdEngineWasReset must stay out of DrvAssertMode's reach)
    assert stale_sites == [("vcrdd.c", 1), ("vcrdd_2d.c", 1), ("vcrdd_cmdfifo.c", 1),
                           ("vcrdd_escape.c", 2)], stale_sites
    fail = _code(_fn(_read("display/vcrdd_cmdfifo.c"), "static void cf_fail("))
    assert fail.index("IOCTL_VCR_RESET_ENGINE") < fail.index("vcr_cr_reserve_stale(&pd->cr);") < \
        fail.index("pd->cr.full = pd->g2d_fifo_full;") < fail.index("g_vcr_eng_resets++;")
    # the header's helper: a drop, then the flag - stores only
    st = _code(_fn(FCH, "static __inline void vcr_cr_reserve_stale(vcr_credit *c)"))
    assert re.sub(r"\s+", " ", st).strip().endswith("{ vcr_cr_drop(c); c->stale = 1; }")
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
    # a stale mark is read again AFTER the charge and BEFORE the first status
    # read; a credit that can no longer run takes the proven path from there
    follow = room.index("if (pd->cr.stale && !credit_follow(pd))\n        return room_loop(pd, n, &pd->cr);")
    assert room.index("vcr_cr_charge(&pd->cr, n)") < follow < room.index("for (i = 0; i < SPIN_CAP; i++)")
    cf = _code(_fn(D2D, "static BOOL credit_follow(VCR_PDEV *pd)"))
    assert cf.index("pd->cr.stale = 0;") < cf.index("fifo_mark(pd)")
    assert "if (!(pd->d3d_fast & VCR_FS_NORESERVE))\n        pd->cr.reserve = fifo_mark(pd);" in cf
    assert "ok = vcr_cr_fits(&pd->cr);" in cf
    assert "pd->d3d_fast &= ~(VCR_FS_CREDIT | VCR_FS_VERIFY | VCR_FS_NORESERVE);\n        vcr_cr_drop(&pd->cr);" in cf
    assert "if (!ok || pd->cr.reserve != was)" in cf      # logged only when something changed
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
    assert "credit %s, reserve %u, full %u" in armed            # the learned free count: why a refusal
    worst = 0
    for fast in range(0x80):
        for cred in ("ON", "off", "REFUSED"):
            for rsv in (0, 9, 31):
                for full in (0, 9, 31):
                    s = armed % (fast, cred, rsv, full, "ON" if fast & 0x20 else "off",
                                 "ON" if fast & 1 else "off", "ON" if fast & 0x10 else "off")
                    worst = max(worst, len(s))
    assert worst <= width, worst
    big = 4294967295
    assert len(fmt_of(D3D, 34) % (32, big, big, big, big)) <= width
    assert len(fmt_of(D3D, 35) % (32, big, big, 0x73)) <= width
    assert len(fmt_of(D2D, 36) % (4, big, 31, big, 31)) <= width
    follow = fmt_of(D2D, 37)
    for tail in ("the reserve follows the mark", "credit OFF, the proven path"):
        assert len(follow % (31, 31, 31, tail)) <= width, tail
    # the five codes are used once each, past the profile report's 28-32
    for what in (33, 34, 35, 36, 37):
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
    # the payload: what emit() WROTE (pd->vtx_sent, finding 8 of the 2026-12-07
    # review - it was the plan, 3 x (vwords + 1)), taken around each triangle
    # by both triangle paths - a give-up part-way included - saturating
    pl = _code(_fn(D3D, "static void payload(dp2walk *w, ULONG before)"))
    assert "ULONG add = w->c->pd->vtx_sent - before;" in pl and "0xffffffffu - add" in pl
    for f in ("static void tri(", "static const UCHAR *imm_tri("):
        body = _code(_fn(D3D, f))
        assert body.index("sent = w->c->pd->vtx_sent;") < body.index("VcrDd3dTriangle(") < \
            body.index("payload(w, sent);")
        assert body.index("prepare(w)") < body.index("sent = w->c->pd->vtx_sent;")
    em = _code(_fn(E3D, "static BOOL emit(VCR_PDEV *pd, const vcr_regw *w, ULONG n)"))
    assert em.count("pd->vtx_sent +=") == 4 and "pd->vtx_sent += i;" in em
    # nothing else moves it
    movers = sorted(f.name for f in (KMD / "display").glob("*.c")
                    if re.search(r"vtx_sent\s*(\+=|=[^=])", _code(f.read_text(encoding="latin-1"))))
    assert movers == ["vcrdd_3d.c"], movers


def test_the_readme_and_the_tests_readme_say_it():
    row = next(ln for ln in README.splitlines() if ln.startswith("| `D3DFastSetup` |"))
    # 2026-12-08 the bits ran on .124 (evidence/fastsetup_boots): the row says
    # so, with the verdict - 0x11 the pixel-exact candidate, the credit off
    assert "default OFF" in row and "RUN ON SILICON 2026-12-08" in row
    assert "evidence/fastsetup_boots" in row and "0x11" in row and "keep bit 1 off" in row
    for s in ("0x02", "0x13", "0x22", "513 what 33", "pciInit0",
              # the 2026-12-07 review: boot D split, how C is judged, the
              # preconditions, and the value type
              "0x03", "D1", "D2", "frame time", "REG_DWORD", "0x00390031", "SST_PCI_LOWTHRESH",
              "vcrctl reg 4", "513 what 37", "REFUSED", "iterexact"):
        assert s in row, s
    # 2026-12-23: the row LEADS with the default and why; "default OFF" stays
    # only as the dated history after it
    assert row.split(" | ")[2].startswith("**DEFAULT 0x11 SINCE 2026-12-23 (absent = `VCR_FS_DEFAULT`")
    for s in ("an explicit 0 turns it off", "REG_DWORD 0", "Counter-Strike: Source v34's timedemo ran 5.2% "
              "faster with 0x11 (4.47 fps against 4.25", "every B run above every A run",
              "37.55 -> 28.03", "evidence/perf_1223/css_fs", "The default is the MINIPORT's"):
        assert s in row, s
    assert row.count("default OFF") == 1
    assert row.index("DEFAULT 0x11 SINCE") < row.index("**Until 2026-12-23: default OFF (absent = 0).")
    assert "Not for `D3DFastSetup` since\n2026-12-23**: deleting it arms its default, 0x11" in README
    tr = (REPO / "tests" / "README.md").read_text()
    assert "native/test_vcr_kmd_fifocredit.c" in tr and "native/test_vcr_kmd_vtxplan.c" in tr
    assert "python/test_vcr_kmd_fastsetup.py" in tr
    trow = next(ln for ln in tr.splitlines() if ln.startswith("| **vcr-kmd D3D: the vertex diet"))
    assert "0x11 the DEFAULT since 2026-12-23" in trow and "DEFAULT OFF, NOT YET RUN ON SILICON" not in trow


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
#include "vcr_cmdfifo.h"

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
    ULONG vtx_sent;
    vcr_cf cf;
} VCR_PDEV;
/*@TYPES@*/

#define DEPTH 31u
#define MARK 10u
#define TRMAX 65536
enum { T_W = 1, T_R = 2 };
typedef struct { int k; ULONG off, val; } tr_ent;
static tr_ent tr[TRMAX];
static int ntr;
static ULONG used, period, tick, stalled, nzone, minfree, reg_pciinit0, zmark;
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
 * empty entries than the mark the chip HOLDS (zmark: MARK unless a case moves
 * it, as h5 Glide's SST_PCI_LOWTHRESH does) is one the chip would RETRY */
static void w3(VCR_PDEV *pd, ULONG off, ULONG v)
{ ULONG fr = DEPTH - used; (void)pd;
  if (fr < minfree) minfree = fr;
  if (fr < zmark) nzone++;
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

/* the Direct3D command FIFO's entry points (Diag\\D3DCmdFifo, vcrdd_cmdfifo.c,
 * 2026-12-22): with cf all zero - the switch absent, as in every case here -
 * the hooks in VcrDdRoom, VcrDd3dRoom and VcrDd3dTriangle never call them */
static int cf_calls;
static BOOL VcrDdCfDisarm(VCR_PDEV *pd, ULONG why) { (void)pd; (void)why; cf_calls++; return FALSE; }
static BOOL VcrDdCfStageRoom(VCR_PDEV *pd, ULONG n) { (void)pd; (void)n; cf_calls++; return FALSE; }
static BOOL tri_pk3(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b, const UCHAR *c)
{ (void)pd; (void)d; (void)a; (void)b; (void)c; cf_calls++; return FALSE; }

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
  reg_pciinit0 = 0x01841328u; zmark = MARK; }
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
/* the pciInit0 reads in the trace (the credit's low-water mark) */
static int marks(void)
{ int i, n = 0; for (i = 0; i < ntr && i < TRMAX; i++) n += tr[i].k == T_R && tr[i].off == VCR_R_PCIINIT0;
  return n; }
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
        CHECK(P.vtx_sent == 0);                          /* nothing armed: not even the count */
        if (!pers[per]) CHECK(count(T_R) == 3 * 64);     /* three reads a triangle */
      }
    /* ... and a reserve marked stale changes nothing there: the off path
     * never reads pciInit0 (the mark is the credit's alone) */
    for (st = 0; st < 3; st++) {
        vcr3d_draw d; int t, ok = 1;
        run_old(st, 1, 1, 3, 64); keep();
        world(0, 3); draw_of(&d, st, 1, 1); vcr_cr_reserve_stale(&P.cr);
        for (t = 0; t < 64 && ok; t++) ok = VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2));
        CHECK(ok && same_all() && P.cr.stale == 1);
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
    CHECK(P.vtx_sent == 64u * 33u);                      /* 513/35 counts what was written */
    printf("DIET_2STAGE %d %d %d %d\n", nref - 3 * 64, 3 * 64, count(T_W), count(T_R));

    /* 6b. the DEFAULT since 2026-12-23, VCR_FS_DEFAULT = 0x11 (what the
     * miniport hands over for an absent Diag value): packed colour and TMU1's
     * W from W0 on the proven transport - the same writes as 0x13, the reads
     * of the proven path (one a vertex on a chip that keeps up), and never a
     * pciInit0 read, because the credit is not in it */
    CHECK(VCR_FS_DEFAULT == (VCR_FS_PACKED | VCR_FS_W1SHARE));
    for (st = 0; st < 3; st++) for (fog = 0; fog < 2; fog++) for (dif = 0; dif < 2; dif++)
      for (per = 0; per < 3; per++) {
        run_old(st, fog, dif, pers[per], 64); keep();
        CHECK(run_new(VCR_FS_DEFAULT, st, fog, dif, pers[per], 64));
        CHECK(same_writes(1, 1));
        CHECK(marks() == 0);          /* the model world sets the mark; fast_arm leaves the
                                       * default's reserve 0 (section 10, ARMED_DEFAULT) */
        CHECK((int)P.cr.reads == count(T_R));
        CHECK(P.vtx_sent == (ULONG)count(T_W));
        if (!pers[per]) CHECK(count(T_R) == 3 * 64);
      }
    run_old(2, 0, 1, 0, 64); keep();
    CHECK(run_new(VCR_FS_DEFAULT, 2, 0, 1, 0, 64));
    CHECK(!(C.regs.setupMode & SM_W1) && (C.regs.setupMode & SM_W0));
    printf("DEFAULT_2STAGE %d %d %d %d\n", nref - 3 * 64, 3 * 64, count(T_W), count(T_R));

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
    world(0, 0); P.cr.stale = 1; fast_arm(&P, VCR_FS_CREDIT | VCR_FS_PACKED | VCR_FS_W1SHARE);
    CHECK(P.d3d_fast == 0x13u && P.cr.reserve == 10 && P.cr.full == DEPTH && P.cr.stale == 0);
    CHECK(count(T_R) == 1 && tr[0].off == VCR_R_PCIINIT0);
    CHECK(nlogs == 1 && lg[0].code == VCR_EV_DD_D3D && lg[0].a == 33 && lg[0].b == 0x13u &&
          lg[0].c == 0x13u && lg[0].d == 10 && lg[0].lv == VCR_LV_INFO);
    CHECK(strcmp(lg[0].msg, lg[0].full) == 0);
    printf("ARMED %s\n", lg[0].msg);
    /* the default word (2026-12-23): armed whole, no pciInit0 read, one INFO */
    world(0, 0); fast_arm(&P, VCR_FS_DEFAULT);
    CHECK(P.d3d_fast == VCR_FS_DEFAULT && count(T_R) == 0 && P.cr.reserve == 0);
    CHECK(nlogs == 1 && lg[0].code == VCR_EV_DD_D3D && lg[0].a == 33 && lg[0].b == 0x11u &&
          lg[0].c == 0x11u && lg[0].d == 0 && lg[0].lv == VCR_LV_INFO);
    printf("ARMED_DEFAULT %s\n", lg[0].msg);
    /* the reserved bit (7 since 2026-12-24, G58 part C; bit 3 is G49 part B's
     * now) arms nothing, VERIFY nothing without the credit, NOGUARD nothing
     * without bit 2 or 3 - and the word as read is in the line */
    world(0, 0); fast_arm(&P, VCR_FS_PACKED | VCR_FS_W1SHARE | VCR_FS_VERIFY | VCR_FS_NOGUARD | 0x80);
    CHECK(P.d3d_fast == 0x11u && count(T_R) == 0 && P.cr.reserve == 0);   /* no credit: no read */
    CHECK(nlogs == 1 && lg[0].c == (VCR_FS_PACKED | VCR_FS_W1SHARE | VCR_FS_VERIFY | 0x180u));
    /* bit 2 (G49 part A, default off): armed, and a second line says so -
     * the first one unchanged; with bit 8 the S/W guard is off (test only) */
    world(0, 0); fast_arm(&P, VCR_FS_PACKED | VCR_FS_W1SHARE | VCR_FS_VERIFY | 0x84);
    CHECK(P.d3d_fast == 0x15u && count(T_R) == 0 && P.cr.reserve == 0);
    CHECK(nlogs == 2 && lg[0].a == 33 && lg[0].b == 0x15u && lg[0].c == 0xb5u);
    CHECK(lg[1].code == VCR_EV_DD_D3D && lg[1].a == 52 && lg[1].b == 0x15u && lg[1].c == 0xb5u &&
          lg[1].d == 1 && lg[1].lv == VCR_LV_INFO);
    printf("ARMED_STRIP %s\n", lg[1].msg);
    world(0, 0); fast_arm(&P, VCR_FS_DEFAULT | VCR_FS_STRIP | VCR_FS_NOGUARD);
    CHECK(P.d3d_fast == 0x115u && nlogs == 2 && lg[1].a == 52 && lg[1].d == 0);
    printf("ARMED_NOGUARD %s\n", lg[1].msg);
    /* bit 3 (G49 part B, default off, independent of bit 2): armed, its own
     * line after the first; bit 8 with bit 3 alone is armed too */
    world(0, 0); fast_arm(&P, VCR_FS_PACKED | VCR_FS_W1SHARE | VCR_FS_VERIFY | 0x88);
    CHECK(P.d3d_fast == 0x19u && count(T_R) == 0 && P.cr.reserve == 0);
    CHECK(nlogs == 2 && lg[0].a == 33 && lg[0].b == 0x19u && lg[0].c == 0xb9u);
    CHECK(lg[1].code == VCR_EV_DD_D3D && lg[1].a == 54 && lg[1].b == 0x19u && lg[1].c == 0xb9u &&
          lg[1].d == 1 && lg[1].lv == VCR_LV_INFO);
    printf("ARMED_AUTOSTRIP %s\n", lg[1].msg);
    world(0, 0); fast_arm(&P, VCR_FS_DEFAULT | VCR_FS_AUTOSTRIP | VCR_FS_NOGUARD);
    CHECK(P.d3d_fast == 0x119u && nlogs == 2 && lg[1].a == 54 && lg[1].d == 0);
    printf("ARMED_AUTONOGUARD %s\n", lg[1].msg);
    world(0, 0); fast_arm(&P, VCR_FS_DEFAULT | VCR_FS_STRIP | VCR_FS_AUTOSTRIP);
    CHECK(P.d3d_fast == 0x1du && nlogs == 3 && lg[0].a == 33 && lg[1].a == 52 && lg[2].a == 54 &&
          lg[1].d == 1 && lg[2].d == 1);
    world(0, 0); P.g2d_ok = 0; fast_arm(&P, VCR_FS_STRIP);
    CHECK(P.d3d_fast == 0 && nlogs == 1);                              /* an engine that is off */
    world(0, 0); fast_arm(&P, VCR_FS_CREDIT | VCR_FS_NORESERVE);
    CHECK(P.d3d_fast == 0x42u && P.cr.reserve == 0 && count(T_R) == 0);
    world(0, 0); P.g2d_ok = 0; fast_arm(&P, 0xffffffffu);
    CHECK(P.d3d_fast == 0 && count(T_R) == 0);                         /* an engine that is off */
    world(0, 0); P.napalm = 0; reg_pciinit0 = (0x1fu << 2) | 0x100u;  /* Voodoo3: bits 5:2 */
    fast_arm(&P, VCR_FS_CREDIT);
    CHECK(P.cr.reserve == 0xf);
    world(0, 0); reg_pciinit0 = 0xffffffffu;                           /* a dead bus: 31 */
    fast_arm(&P, VCR_FS_CREDIT | VCR_FS_VERIFY | VCR_FS_PACKED);
    /* 31 < 31 + 12: the credit is REFUSED - never a reserve cut below the
     * mark - the rest of the word kept, a WARN that says why */
    CHECK(P.cr.reserve == 31 && P.d3d_fast == VCR_FS_PACKED);
    CHECK(nlogs == 1 && lg[0].lv == VCR_LV_WARN && lg[0].b == VCR_FS_PACKED && lg[0].d == 31);
    CHECK(strstr(lg[0].msg, "credit REFUSED, reserve 31, full 31") != NULL);
    printf("REFUSED %s\n", lg[0].msg);
    /* ... and the draws go on, on the proven path: a read a vertex, no give-up */
    { vcr3d_draw d; int t, ok = 1; draw_of(&d, 2, 0, 1); ntr = 0;
      for (t = 0; t < 4 && ok; t++) ok = VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2));
      CHECK(ok && nzone == 0 && give_ups == 0 && count(T_R) == 4 * 3 && count(T_W) == 4 * 36); }
    /* a free count learned SHORT (21: the FIFO was not empty at the learn)
     * with the right mark: refused too - cut, it would leave 9 empty on a
     * take of 12, one under the mark (finding 3 of the 2026-12-07 review) */
    world(0, 0); P.g2d_fifo_full = 21; fast_arm(&P, VCR_FS_CREDIT | VCR_FS_W1SHARE);
    CHECK(P.d3d_fast == VCR_FS_W1SHARE && P.cr.full == 21 && P.cr.reserve == 10);
    CHECK(strstr(lg[0].msg, "credit REFUSED, reserve 10, full 21") != NULL && lg[0].lv == VCR_LV_WARN);
    world(0, 0); P.g2d_fifo_full = 22; fast_arm(&P, VCR_FS_CREDIT);  /* 22 = 10 + 12: it runs */
    CHECK(P.d3d_fast == VCR_FS_CREDIT && lg[0].lv == VCR_LV_INFO);
    /* every word through bit 8, both chips, every mark: the ring keeps every
     * line whole - bit 2's line (52) is there exactly with bit 2, bit 3's (54)
     * exactly with bit 3, and NOGUARD armed exactly with one of them */
    { ULONG word, lwm; int worst = 0, i;
      for (word = 0; word < 0x200; word++) for (lwm = 0; lwm < 32; lwm += 9) {
        world(0, 0); reg_pciinit0 = lwm << 2; fast_arm(&P, word);
        CHECK(nlogs == 1 + ((word & VCR_FS_STRIP) != 0) + ((word & VCR_FS_AUTOSTRIP) != 0));
        CHECK(((P.d3d_fast & VCR_FS_NOGUARD) != 0) ==
              ((word & VCR_FS_NOGUARD) && (word & (VCR_FS_STRIP | VCR_FS_AUTOSTRIP))));
        for (i = 0; i < nlogs && i < 16; i++) {
          CHECK(strcmp(lg[i].msg, lg[i].full) == 0);
          if ((int)strlen(lg[i].full) > worst) worst = (int)strlen(lg[i].full); } }
      printf("ARMED_WORST %d\n", worst); }

    /* 11. the mark MOVED (h5 Glide's hwcInitVideo rewrites pciInit0's mark
     * from SST_PCI_LOWTHRESH, capped at 15, and nothing restores it): marked
     * stale - by an HWCEXT request, DrvAssertMode, a poke or an engine reset -
     * the next refill reads pciInit0 ONCE, before its first status read, and
     * the reserve follows: on a slow chip no write meets fewer than 15 empty.
     * Old-buggy (the mark read once per PDEV): the same run, the reserve
     * still 10, writes into the new retry zone */
    { vcr3d_draw d; int t, ok, k, nmark;
      for (k = 0; k < 2; k++) {
        world(0, 4); fast_arm(&P, VCR_FS_CREDIT); draw_of(&d, 2, 0, 1); nlogs = 0;
        for (t = 0; t < 8; t++) VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2));
        reg_pciinit0 = (reg_pciinit0 & ~(0x1fu << 2)) | (15u << 2); zmark = 15;
        if (k) vcr_cr_reserve_stale(&P.cr); else vcr_cr_drop(&P.cr);   /* k 0: the old build */
        ntr = 0; nzone = 0; minfree = DEPTH; ok = 1;
        for (t = 0; t < 200 && ok; t++)
          ok = VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2));
        nmark = marks();
        CHECK(ok && give_ups == 0);
        if (k) {
          CHECK(nmark == 1 && tr[0].k == T_R && tr[0].off == VCR_R_PCIINIT0);
          CHECK(P.cr.reserve == 15 && P.cr.stale == 0 && nzone == 0 && minfree >= 15);
          CHECK(nlogs == 1 && lg[0].a == 37 && lg[0].b == 10 && lg[0].c == 15 && lg[0].lv == VCR_LV_WARN);
          CHECK(strcmp(lg[0].msg, lg[0].full) == 0 && strstr(lg[0].msg, "follows") != NULL);
          printf("MOVED %s\n", lg[0].msg);
        } else {
          CHECK(nmark == 0 && P.cr.reserve == 10 && nzone > 0);
          printf("MOVED_OLD_ZONE %lu\n", (unsigned long)nzone);
        }
      }
      /* stale with the mark where it was: one read of it, first, nothing
       * logged, and the triangle's status reads what they always are */
      world(0, 0); fast_arm(&P, VCR_FS_CREDIT); nlogs = 0; ntr = 0;
      vcr_cr_reserve_stale(&P.cr);
      CHECK(VcrDd3dTriangle(&P, &d, vx(0), vx(1), vx(2)));
      CHECK(tr[0].off == VCR_R_PCIINIT0 && marks() == 1 && nlogs == 0 && P.cr.reserve == 10);
      CHECK(count(T_R) - 1 == (3 * 15 + 20) / 21);
      /* and not again without a new mark: a plain drop (the next call's
       * entry) refills from status reads alone */
      vcr_cr_drop(&P.cr); ntr = 0;
      CHECK(VcrDd3dTriangle(&P, &d, vx(3), vx(4), vx(5)));
      CHECK(marks() == 0 && count(T_R) == (3 * 15 + 20) / 21); }

    /* 12. a re-read the credit cannot run with any more - a mark moved above
     * 19, or a free count learned short at an engine reset: the credit goes
     * OFF for the PDEV, logged, and the draw goes on on the proven path */
    { vcr3d_draw d; int t, ok = 1;
      world(0, 3); fast_arm(&P, VCR_FS_CREDIT | VCR_FS_VERIFY | VCR_FS_PACKED); draw_of(&d, 2, 0, 1);
      nlogs = 0;
      CHECK(VcrDd3dTriangle(&P, &d, vx(0), vx(1), vx(2)));
      P.cr.full = 21; P.g2d_fifo_full = 21; vcr_cr_reserve_stale(&P.cr);   /* VcrDdEngineWasReset */
      for (t = 1; t < 32 && ok; t++) ok = VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2));
      CHECK(ok && give_ups == 0 && P.d3d_fast == VCR_FS_PACKED && P.cr.credit == 0);
      CHECK(nlogs == 1 && lg[0].a == 37 && lg[0].d == 21 && strstr(lg[0].msg, "credit OFF") != NULL);
      CHECK(strcmp(lg[0].msg, lg[0].full) == 0);
      printf("OFF %s\n", lg[0].msg);
      /* the next triangles are the proven transport: a status read a vertex
       * (on a chip that keeps up), the mark never read again */
      period = 0; used = 0; ntr = 0; vcr_cr_reserve_stale(&P.cr);
      CHECK(VcrDd3dTriangle(&P, &d, vx(9), vx(10), vx(11)));
      CHECK(count(T_R) == 3 && marks() == 0 && count(T_W) == 3 * 12); }

    /* 13. VCR_FS_VERIFY on a slow chip (one entry per 7 accesses) and ONE
     * foreign burst that leaves 3 empty: exactly ONE miss. Old-buggy (the zero
     * take claimed the whole reserve on a FIFO below it): the first take
     * after it counted the same event again - 2 */
    { vcr3d_draw d; int t;
      world(VCR_FS_CREDIT | VCR_FS_VERIFY, 7); draw_of(&d, 1, 0, 1);
      for (t = 0; t < 20; t++) CHECK(VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2)));
      CHECK(P.cr.misses == 0);
      used = DEPTH - 3;                                  /* the burst */
      for (t = 20; t < 40; t++) CHECK(VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2)));
      CHECK(P.cr.misses == 1 && nlogs == 1 && give_ups == 0);
      printf("BURST_MISSES %lu\n", (unsigned long)P.cr.misses); }

    /* 14. 513/35's count is the writes: packed without the credit (0x11 -
     * the proven transport, armed word), with it (0x13) and the profile
     * counters alone; nothing with both off (section 1) */
    { static const ULONG fw[3] = { 0x11u, 0x13u, 0u }; int k, t;
      for (k = 0; k < 3; k++) {
        vcr3d_draw d; world(fw[k], 3); P.prof_on = fw[k] == 0; draw_of(&d, 2, 1, 1); ntr = 0;
        for (t = 0; t < 16; t++) CHECK(VcrDd3dTriangle(&P, &d, vx(3 * t), vx(3 * t + 1), vx(3 * t + 2)));
        CHECK((int)P.vtx_sent == count(T_W));
        CHECK(P.vtx_sent == 16u * 3u * (vcr_vtx_words(d.sm, d.packed) + 1u));
      } }

    /* 15. Diag\\D3DCmdFifo absent (cf all zero): not one call into it, in any
     * case above - the traffic compared write for write is the direct path's */
    CHECK(cf_calls == 0);
    CHECK(!P.cf.on && !P.cf.armed && !P.cf.staging);

    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''

H_FUNCS = (("display/vcrdd_2d.c", ("static BOOL room_loop(", "BOOL VcrDdRoom(", "static void credit_miss(",
                                   "static ULONG fifo_mark(", "static BOOL credit_follow(",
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
                                          "ARMED", "ARMED_WORST", "REFUSED", "MOVED", "MOVED_OLD_ZONE",
                                          "OFF", "BURST_MISSES", "DEFAULT_2STAGE", "ARMED_DEFAULT",
                                          "ARMED_STRIP", "ARMED_NOGUARD", "ARMED_AUTOSTRIP",
                                          "ARMED_AUTONOGUARD"))
    # 64 two-stage triangles: 2880 writes - 192 reads before, ceil(2880/21) = 138 with the credit
    assert got["CREDIT_READS_2STAGE"].split() == ["138", "2880"]
    # 0x13: 2880 writes and 192 reads before; 2112 writes (33 a triangle) and 101 reads after
    assert got["DIET_2STAGE"].split() == ["2880", "192", "2112", "101"]
    assert got["ARMED"] == ("armed: D3DFastSetup 13 - credit ON, reserve 10, full 31, verify off, "
                            "sARGB ON, W1=W0 ON")
    # the default, 0x11 (2026-12-23): 0x13's writes, the proven path's reads
    # (one a vertex), and the line a box with no Diag value now logs
    assert got["DEFAULT_2STAGE"].split() == ["2880", "192", "2112", "192"]
    assert got["ARMED_DEFAULT"] == ("armed: D3DFastSetup 11 - credit off, reserve 0, full 31, verify off, "
                                    "sARGB ON, W1=W0 ON")
    assert got["REFUSED"] == ("armed: D3DFastSetup 1 - credit REFUSED, reserve 31, full 31, verify off, "
                              "sARGB ON, W1=W0 off")
    assert int(got["ARMED_WORST"]) <= 95
    assert got["ARMED_STRIP"] == "armed: D3DFastSetup bit 2 - strip and fan continuation, S/W guard on"
    assert got["ARMED_NOGUARD"] == ("armed: D3DFastSetup bit 2 - strip and fan continuation, "
                                    "S/W guard OFF (test only)")
    assert got["ARMED_AUTOSTRIP"] == "armed: D3DFastSetup bit 3 - autostrip of indexed lists, S/W guard on"
    assert got["ARMED_AUTONOGUARD"] == ("armed: D3DFastSetup bit 3 - autostrip of indexed lists, "
                                        "S/W guard OFF (test only)")
    assert got["MISS"].startswith("FIFO credit miss 1: status ")
    assert got["MOVED"] == "FIFO credit re-checked: reserve 10 -> 15, full 31 - the reserve follows the mark"
    assert int(got["MOVED_OLD_ZONE"]) > 0
    assert got["OFF"] == "FIFO credit re-checked: reserve 10 -> 10, full 21 - credit OFF, the proven path"
    assert got["BURST_MISSES"] == "1"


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


# ---- d3dprobe iterexact: the packed colour and alpha, exactly (finding 7, 2026-12-07) --------

ITX_HARNESS = r'''
/* tools/d3dprobe.c's iterexact arithmetic from its TRUE source: the exact
 * iterated value at the four corner pixels, and the CRC over a known frame */
#include <stdio.h>
typedef unsigned int DWORD;
#define Q0 32
#define Q1 224
static DWORD px(int x, int y) { return ((DWORD)(x * 7 + y * 13) & 0xffffffu) ^ ((DWORD)y << 16); }
/*@FUNCS@*/
int main(void)
{
    static const int at[4][2] = { { 0, 0 }, { ITX_S - 1, 0 }, { 0, ITX_S - 1 }, { ITX_S - 1, ITX_S - 1 } };
    int k, sh, f, v;
    for (k = 0; k < 4; k++)
        for (sh = 24; sh >= 0; sh -= 8) {
            v = iter_at(sh, at[k][0], at[k][1], &f);
            printf("V %d %d %d %d\n", k, sh, v, f);
        }
    printf("CRC %08lx\n", (unsigned long)quad_crc());
    return 0;
}
'''


def test_iterexact_is_explicit_and_wired():
    """d3dprobe iterexact: explicit (the 40/40 and 42/42 gates stay as they
    are), registered in run_test, blend and alpha test off for the colour
    frame, alpha test EQUAL with each corner's own value for the alpha frame,
    the render state put back, tolerance 0 at 32 bpp and 8 at 16, and a CRC32
    of each frame in the RESULT - the fingerprint boot A and boot D compare."""
    default = re.search(r'tests = "([^"]+)"', PROBE).group(1).split(",")
    assert "iterexact" not in default
    assert '} else if (!strcmp(t, "iterexact")) {' in PROBE and "        test_iterexact(t);\n" in PROBE
    it = _code(_fn(PROBE, "static void test_iterexact(const char *t)"))
    first, second = it.split("frame_end();", 1)
    assert "D3DRS_ALPHABLENDENABLE, FALSE" in first and "D3DRS_ALPHATESTENABLE, FALSE" in first
    for st in ("D3DRS_ALPHATESTENABLE, TRUE", "D3DRS_ALPHAFUNC, D3DCMP_EQUAL",
               "D3DRS_ALPHAREF, (DWORD)a[k]"):
        assert st in second, st
    restore = second[second.index("D3DRS_ALPHATESTENABLE, FALSE"):second.index("frame_end();")]
    assert "D3DRS_ALPHAFUNC, D3DCMP_ALWAYS" in restore and "D3DRS_ALPHAREF, 0" in restore
    assert second.count("quad_c(Q0, Q0, Q1, Q1, 0.5f, itx_c[0], itx_c[1], itx_c[2], itx_c[3]);") == 1
    assert "int tol = g_fmt == D3DFMT_X8R8G8B8 || g_fmt == D3DFMT_A8R8G8B8 ? 0 : 8;" in it
    assert it.count("expect(t, what, Q0 + at[k][0], Q0 + at[k][1], want[k], tol);") == 2
    assert it.count("quad_crc()") == 2
    assert '\\"at\\":\\"crc32\\",\\"pixels\\":%d,\\"rgb\\":\\"%08lx\\",\\"alpha\\":\\"%08lx\\"' in it
    assert "if (whole) g_pass++; else g_fail++;" in it       # a quad not read back whole fails
    head = PROBE[:PROBE.index("#include <windows.h>")]
    assert "iterexact" in head
    assert "iterexact" in README


def test_iterexact_expects_the_right_values_and_a_standard_crc(tmp_path):
    """iter_at and quad_crc, true source, on the host: every corner value is
    the exact plane value of its triangle in the strip - the top-left one its
    vertex, the other three one pixel in with a fraction in [1/8, 3/8] of a
    step (truncation and rounding agree, a setup error under 1/8 changes
    nothing) - the four colours and the four alphas all distinct, and the
    CRC is zlib's CRC-32, so an operator can check one with any tool. Skips
    loudly without a host compiler."""
    import zlib
    from fractions import Fraction
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - d3dprobe iterexact's arithmetic was NOT run")
    funcs = "\n".join([re.search(r"#define ITX_S \(Q1 - Q0\)", PROBE).group(0),
                       re.search(r"static const DWORD itx_c\[4\] = \{[^}]+\};", PROBE).group(0),
                       _fn(PROBE, "static int iter_at(int shift, int x, int y, int *frac)"),
                       _fn(PROBE, "static DWORD quad_crc(void)")])
    src = tmp_path / "itx.c"
    src.write_text(ITX_HARNESS.replace("/*@FUNCS@*/", funcs))
    exe = tmp_path / "itx"
    r = subprocess.run([cc, "-std=gnu11", "-O0", "-Wall", str(src), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "warning" not in r.stderr, r.stderr
    out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60, check=True).stdout
    corners = [int(x, 16) for x in re.search(r"itx_c\[4\] = \{([^}]+)\}", PROBE).group(1).split(",")]
    S = 192
    at = [(0, 0), (S - 1, 0), (0, S - 1), (S - 1, S - 1)]
    got = {}
    for ln in out.splitlines():
        if ln.startswith("V "):
            k, sh, v, f = map(int, ln.split()[1:])
            got[(k, sh)] = (v, f)
    vals = {}
    for k, (x, y) in enumerate(at):
        for sh in (24, 16, 8, 0):
            c0, c1, c2, c3 = ((c >> sh) & 255 for c in corners)
            if x + y < S:
                v = c0 + Fraction(c1 - c0, S) * x + Fraction(c2 - c0, S) * y
            else:
                v = c3 + Fraction(c3 - c2, S) * (x - S) + Fraction(c3 - c1, S) * (y - S)
            whole, frac = v.numerator // v.denominator, v - v.numerator // v.denominator
            assert got[(k, sh)] == (whole, frac * S), (k, sh, got[(k, sh)], v)
            if k == 0:
                assert frac == 0                                 # the vertex itself
            else:
                assert Fraction(1, 8) <= frac <= Fraction(3, 8), (k, sh, frac)
            vals[(k, sh)] = whole
    rgb = [vals[(k, 16)] << 16 | vals[(k, 8)] << 8 | vals[(k, 0)] for k in range(4)]
    alpha = [vals[(k, 24)] for k in range(4)]
    assert len(set(rgb)) == 4 and len(set(alpha)) == 4
    # a byte-order slip cannot pass: every reordering of a D3DCOLOR's four
    # bytes but the identity changes at least one corner
    import itertools
    for perm in itertools.permutations(range(4)):
        if perm == (0, 1, 2, 3):
            continue
        moved = [sum(((c >> (8 * perm[i])) & 255) << (8 * i) for i in range(4)) for c in corners]
        assert moved != corners, perm
    for c in corners:
        assert (c >> 24) not in ((c >> 16) & 255, (c >> 8) & 255, c & 255), hex(c)
    assert [f"{v:06x}" for v in rgb] == ["e82828", "11cf10", "1110cf", "b6b7b7"]
    assert alpha == [0x20, 0x97, 0xaf, 0x80]
    frame = b"".join((((x * 7 + y * 13) & 0xffffff) ^ (y << 16)).to_bytes(4, "little")
                     for y in range(32, 224) for x in range(32, 224))
    assert re.search(r"CRC ([0-9a-f]{8})", out).group(1) == f"{zlib.crc32(frame):08x}"


def test_vcrctl_info_reports_the_latched_word():
    """vcrctl info carries Diag\\D3DFastSetup as the miniport latched it at boot
    (finding 5): read back before a credit boot, null from a miniport older
    than the field - never a 0 that would read as "off"."""
    ctl = _code(_read("tools/vcrctl.c"))
    i = ctl.index("if (VCR_INFO_HAS(v, d3d_fastsetup))")
    block = ctl[i:i + 200]
    assert 'printf(",\\"d3d_fastsetup\\":%u", v.d3d_fastsetup);' in block
    assert 'printf(",\\"d3d_fastsetup\\":null");' in block
    assert ctl.index('"d3dsafe\\":null') < i < ctl.index("VCR_ESC_DD_STATS")
