"""vcr-kmd: the log gate (d3d-plan G52 part A, 2026-12-07).

System Shock 2 sent ~145 DEBUG events a frame (one per texture bind) through
VcrDd: each was formatted and IOCTL'd into the miniport, which then discarded
it at LogLevel 2 - 0.7-2.2 ms of a ~30 ms frame on .124 (the transport review,
evidence/perf_1207). The miniport reads LogLevel once at boot and nothing
changes it after, so it hands the display DLL that level (vcr_info.log_send)
and VcrDd drops an event above it BEFORE formatting or the IOCTL. The ring's
content is exactly what it was. Diag\\LogGate = 0 hands over TRACE instead
(send everything, the old behaviour); an older miniport sends no field and
the DLL keeps sending everything.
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


IOH = _code(_read("include/vcr_ioctl.h"))
MPLOG = _code(_read("miniport/vcrmp_log.c"))
MPC = _code(_read("miniport/vcrmp.c"))
DDLOG = _code(_read("display/vcrdd_log.c"))
D2D = _code(_read("display/vcrdd_2d.c"))


def test_the_level_is_read_once_at_boot_and_never_changed():
    # the premise of dropping early: nothing writes g_log_level after VcrLogCreate
    # exactly two writes: the static initializer and the boot read
    writes = re.findall(r"\bg_log_level\s*=[^=][^;]*;", MPLOG)
    assert sorted(w.strip() for w in writes) == sorted([
        "g_log_level = VCR_LV_DEBUG;",
        'g_log_level = VcrDiagGet(L"LogLevel", VCR_LV_DEBUG);']), writes
    # ...and the ring still filters by it, so a DLL that sends everything is fine
    assert "if (!g_ring || r->level > g_log_level)" in MPLOG


def test_the_miniport_hands_over_its_level_or_trace_when_the_gate_is_off():
    assert 'g_log_gate = VcrDiagGet(L"LogGate", 1);' in MPLOG
    acc = _fn(MPLOG, "ULONG VcrLogSendMax(void)")
    assert "return g_log_gate ? g_log_level : VCR_LV_TRACE;" in acc
    assert "v->log_send = VcrLogSendMax();" in MPC
    # appended to vcr_info after the D3D switch words - and since 2026-12-07
    # followed by Diag\\D3DFastSetup's word (G48/G58), appended after it, and
    # since 2026-12-22 by Diag\\D3DCmdFifo's (G47)
    info = IOH[IOH.index("typedef struct vcr_info {"):IOH.index("} vcr_info;")]
    fields = [ln.split() for ln in info.splitlines() if ln.strip().endswith(";")]
    assert fields[-5:] == [["vcr_u32", "d3dsafe;"], ["vcr_u32", "d3dfeat;"], ["vcr_u32", "log_send;"],
                           ["vcr_u32", "d3d_fastsetup;"], ["vcr_u32", "d3d_cmdfifo;"]]


def test_vcrdd_drops_before_formatting_and_before_the_ioctl():
    vcrdd = _fn(DDLOG, "void VcrDd(ULONG level, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d,")
    gate = vcrdd.index("if (level > g_vcr_log_send)")
    assert gate < vcrdd.index("vcr_vsnprintf(")
    assert gate < vcrdd.index("VcrIoctl(g_hDriver, IOCTL_VCR_LOG_WRITE")
    # the dropped branch returns at once (counted, nothing else)
    drop = vcrdd[gate:vcrdd.index("}", gate)]
    assert "g_vcr_log_dropped++;" in drop and "return;" in drop
    # until the miniport answers, everything is sent
    assert "ULONG  g_vcr_log_send = VCR_LV_TRACE;" in DDLOG


def test_the_dll_learns_the_gate_from_the_first_info_and_only_if_present():
    assert "if (VCR_INFO_HAS(info, log_send))\n            g_vcr_log_send = info.log_send;" in D2D
    # learned in the same block that reads the switch words, i.e. after the query
    assert D2D.index("IOCTL_VCR_INFO") < D2D.index("g_vcr_log_send = info.log_send;")
