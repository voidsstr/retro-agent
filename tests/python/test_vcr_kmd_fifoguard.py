"""vcr-kmd: the stale command FIFO guard (G01, d3d-plan M1.1) - default OFF, not
yet run on silicon.

The failure, measured on .124: a Glide close that skips Glide's own "disable the
CMD fifo" (minihwc.c hwcRestoreVideo's idle branch) - a close on a chip that is
not idle, or after the context was lost (the 2026-12-04 stability campaign:
every Quake III Team Arena and UT 436 close, GLQuake's quit menu) - or a killed
game leaves Glide's command FIFO ON and merely parked (cmdFifo0 baseSize 0x1fe,
status 0x1f: idle). From then on every Direct3D triangle, sent PIO through the
setup unit, is dropped while clears still draw (d3dprobe 9/40, 2026-11-12), and
a mode set does not cure it - it resets the engine only when the chip is BUSY;
`vcrctl reset-engine` does.

The decision is include/vcr_fifoguard.h (tests/native/test_vcr_kmd_fifoguard.c).
The allocation - Diag\\D3DSafe bit 0, vcr_info.d3dsafe, IOCTL 0xa10, VCR_ESC_FIFO,
events 309/406/514 - is include/vcr_ioctl.h M0.1 (tests/native/test_vcr_kmd_abi.c).
This file pins the halves around them:

- OFF MEANS OFF: with Diag\\D3DSafe absent or 0 the drivers' register traffic is
  the proven driver's. Every site tests the switch, and the display DLL's check
  returns before its first register read - run below: no read, no IOCTL, at
  every site.
- The trigger is the OWNER'S EXIT - its own unmap, and the miniport's liveness
  check of every Glide mapping slot - never the display reset, DrvAssertMode,
  the timer or HwResetHw: an alt-tab away from a LIVE fullscreen Glide game
  makes those too.
- The cure writes chip 0 only, and only on VCR_FG_RESET: cmdFifo1 off (the
  engine reset stops only cmdFifo0), then the proven engine reset, read back.
- A live owner, SLI/AA or failed resets refuse, and Direct3D then refuses or
  skips VISIBLY (ContextCreate, DP2, Clear2, SETRENDERTARGET) rather than draw
  nothing.
- Review round 1 (2026-12-04): the allocation table is enforced (one owner per
  D3DSafe bit, per reserved code, per 514 'what'); the Glide slot table never
  forgets a LIVE process - a full table of live ones refuses the new map; the
  guard is unreachable from the display reset by any CALL PATH, not only in
  the literal bodies; and the per-call FIFO verdict and the re-send after a
  reset run on the host.
- Review round 3 (2026-12-04): UNARMED, a full table of live Glide programs
  still grants the new map (slot 0 forgotten, event 403, as on origin/master) -
  only the armed guard refuses; unmapped slaves are not read and vcrctl says
  "read":false instead of an enabled FIFO; 309's b and 514/2's c/d are pinned
  with distinct cmdFifo0/cmdFifo1 words.
- Review round 2 (2026-12-04): a process object that is SIGNALED is gone
  whatever its exit code (an ExitProcess(259) zombie read STATUS_PENDING and
  was an owner for good); a give-up ends when ANY check finds both FIFOs off -
  a QUERY too, and the display DLL tells the miniport so (its own both-off
  check asked nothing); the mode set's own GUARD is shown to write; the drain
  before a GUARD, the relearn, the escape's RESET_FAILED and a short IOCTL
  answer run on the host; d3dprobe perf flushes its RESULT before the release.

The miniport's and the display DLL's guard functions are compiled from their
TRUE source on the host - copied out of vcrmp_hw.c, vcrmp_map.c and vcrdd_2d.c at
test time, with the registers, the kernel and the IOCTL faked - and run. They
skip LOUDLY without a host C compiler.
"""
import asyncio
import json
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
INC = KMD / "include"
TOOLS = KMD / "tools"
sys.path.insert(0, str(TOOLS))

import d3dprobe_run  # noqa: E402  (imports the client; nothing here connects anywhere)


@pytest.fixture(autouse=True)
def _nothing_connects(monkeypatch):
    """d3dprobe_run imports the agent client and its tests drive the runner's
    own main path against a fake agent: an attempt to open a socket from here
    is recorded and FAILS the test, rather than reaching a box (the V5 6000
    is in a stability campaign, and these tests are offline by design)."""
    tried = []

    def refuse(what):
        def boom(*a, **k):
            tried.append(what)
            raise OSError(f"network blocked in the G01 tests ({what})")
        return boom

    async def aboom(*a, **k):
        tried.append("open_connection")
        raise OSError("network blocked in the G01 tests (open_connection)")
    monkeypatch.setattr(socket.socket, "connect", refuse("connect"))
    monkeypatch.setattr(socket.socket, "connect_ex", refuse("connect_ex"))
    monkeypatch.setattr(socket, "create_connection", refuse("create_connection"))
    monkeypatch.setattr(asyncio, "open_connection", aboom)
    yield
    assert not tried, f"a test tried to reach the network: {tried}"


def _read(rel):
    return (KMD / rel).read_text(encoding="latin-1")


def _code(src):
    """the C without its comments - a pin must hold in the code, not in prose -
    and without the blanks a trailing comment leaves at the end of its line"""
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


def _case(src, label):
    """one `case X:` of a switch, up to the next case or default label"""
    i = src.index(label)
    m = re.compile(r"\n\s*(case \w+:|default:)").search(src, i + len(label))
    return src[i:m.start() if m else len(src)]


_WRITE_OPS = r"(?:<<|>>|[-+*/%&|^])?=(?!=)"


def _writes(code, name):
    """every line of code that WRITES `name` - a variable, or a member after
    . or -> - by =, by any compound assignment (|= ^= += <<= ...) or by ++/--
    on either side; each line stripped. A read (==, !=, <=, a shift, an
    argument) is not a write."""
    pat = re.compile(rf"(?:\+\+|--)\s*(?:\w+\s*(?:->|\.)\s*)*\b{name}\b"
                     rf"|\b{name}\b(?:\s*\[[^\]\n]*\])?\s*(?:\+\+|--|{_WRITE_OPS})")
    out = []
    for m in pat.finditer(code):
        a = code.rfind("\n", 0, m.start()) + 1
        b = code.find("\n", m.end())
        out.append(code[a:b if b >= 0 else len(code)].strip())
    return out


_DEF = re.compile(r"^(?![ \t#])[^\n;{}()=]*?\b(\w+)\(([^;{}]*?)\)\s*\n\{\n", re.M)


def _defs(part):
    """name -> body (comments stripped) of every function defined in
    vcr-kmd/<part>/*.c: the call graph's nodes"""
    out = {}
    for f in sorted((KMD / part).glob("*.c")):
        code = _code(f.read_text(encoding="latin-1"))
        for m in _DEF.finditer(code):
            out.setdefault(m.group(1), code[m.end():code.index("\n}\n", m.end() - 2)])
    return out


def _calls(defs, body):
    """the functions of defs that body calls"""
    return {n for n in re.findall(r"\b(\w+)\s*\(", body) if n in defs}


def _callers(defs, name):
    return sorted(f for f, body in defs.items() if re.search(rf"\b{name}\s*\(", body))


def _reach(defs, roots, stop=()):
    """every function reachable from roots by calls; a function in stop is
    reached but not entered"""
    seen, todo = set(), list(roots)
    while todo:
        f = todo.pop()
        if f in seen or f not in defs:
            continue
        seen.add(f)
        if f not in stop:
            todo += _calls(defs, defs[f])
    return seen


MPC = _read("miniport/vcrmp.c")
MPH = _read("miniport/vcrmp.h")
HW = _read("miniport/vcrmp_hw.c")
MAP = _read("miniport/vcrmp_map.c")
DDC = _read("display/vcrdd.c")
DDH = _read("display/vcrdd.h")
E2D = _read("display/vcrdd_2d.c")
ESC = _read("display/vcrdd_escape.c")
D3D = _read("display/vcrdd_d3d.c")
D3H = _read("display/vcrdd_3d.h")
IOC = _read("include/vcr_ioctl.h")
FG = _read("include/vcr_fifoguard.h")
CTL = _read("tools/vcrctl.c")
PROBE = _read("tools/d3dprobe.c")

# the guard's entry points: none may appear where a LIVE game's alt-tab arrives
GUARD_CALLS = ("VcrFifoGuard", "VcrFifoGuardKernel", "IOCTL_VCR_FIFO_GUARD", "VcrGlideLiveOwners",
               "VcrDdFifoGuard", "VcrDdEngineWasReset", "fifo_quiesce")


# ---- the switch -------------------------------------------------------------------------

def test_the_switch_is_one_boot_time_word_off_by_default():
    """Diag\\D3DSafe is read once at boot, default 0, and reaches the display DLL
    as an appended vcr_info FIELD - not the design's flag 0x8000, which eight
    designs claimed (d3d-plan note a). D3DFeat (the feature word, read since
    2026-12-06 for bit 0, tiled render targets) is read the same way, once,
    default 0, and only passed on."""
    assert 'x->d3dsafe = VcrDiagGet(L"D3DSafe", 0);' in MPC
    assert MPC.count('VcrDiagGet(L"D3DSafe"') == 1
    assert 'x->d3dfeat = VcrDiagGet(L"D3DFeat", 0);' in MPC
    reads = sum(_code(f.read_text(encoding="latin-1")).count('L"D3DFeat"')
                for f in (KMD / "miniport").glob("*.c"))
    assert reads == 1, reads
    integ = (REPO / "tests" / "python" / "test_vcr_kmd_integration.py").read_text()
    assert re.search(r'^NEW_DIAG = \{[^}\n]*"D3DSafe": "0"', integ, re.M)   # a NEW switch, off
    fill = _code(_fn(MPC, "static void fill_info("))
    assert "v->d3dsafe = x->d3dsafe;" in fill and "v->d3dfeat = x->d3dfeat;" in fill
    assert re.search(r"#define VCR_D3DSAFE_FIFO\s+0x1u\b", IOC)
    info = IOC[IOC.index("typedef struct vcr_info {"):IOC.index("} vcr_info;")]
    assert "vcr_u32 d3dsafe;" in info and "vcr_u32 d3dfeat;" in info
    assert "D3DSAFE" not in re.sub(r"VCR_D3DSAFE_FIFO", "", "".join(
        re.findall(r"#define VCR_INFO_F_\w+[^\n]*", IOC)))              # no flag bit for it
    # the display DLL arms from that field only, through VCR_INFO_HAS (an older
    # miniport's shorter vcr_info arms nothing), and starts every PDEV disarmed
    init = _code(_fn(E2D, "void VcrDd2dInit("))
    assert "safe = VCR_INFO_HAS(info, d3dsafe) ? info.d3dsafe : 0;" in init
    assert "pd->fifo_guard = (safe & VCR_D3DSAFE_FIFO) ? 1 : 0;" in init
    assert init.index("pd->fifo_guard = 0;") < init.index("IOCTL_VCR_INFO")
    # EVERY write to the switch, in any form - =, a compound assignment (|=,
    # ^=, +=, ...), ++/-- - anywhere in the drivers and tools is one of these
    # (review round 1: a `pd->fifo_guard |= 1` passed the old `=`-only scan)
    writes = []
    for part in ("miniport", "display", "common", "tools", "include"):
        for f in sorted((KMD / part).glob("*.[ch]")):
            code = _code(f.read_text(encoding="latin-1"))
            writes += [(f.name, w) for name in ("d3dsafe", "d3dfeat", "fifo_guard")
                       for w in _writes(code, name)]
            if part == "display":
                writes += [(f.name, w) for w in _writes(code, "safe")]
    assert sorted(writes) == sorted([
        ("vcrmp.c", 'x->d3dsafe = VcrDiagGet(L"D3DSafe", 0);'),
        ("vcrmp.c", "v->d3dsafe = x->d3dsafe;"),
        # the feature word (2026-12-06): read and passed on, the same two writes
        ("vcrmp.c", 'x->d3dfeat = VcrDiagGet(L"D3DFeat", 0);'),
        ("vcrmp.c", "v->d3dfeat = x->d3dfeat;"),
        ("vcrdd_2d.c", "pd->fifo_guard = 0;"),
        ("vcrdd_2d.c", "safe = VCR_INFO_HAS(info, d3dsafe) ? info.d3dsafe : 0;"),
        ("vcrdd_2d.c", "pd->fifo_guard = (safe & VCR_D3DSAFE_FIFO) ? 1 : 0;")]), writes
    # the scan itself sees every form of a write, and no read
    probe = ("a->fifo_guard |= 1;\nb.fifo_guard ^= 2;\nfifo_guard += 1;\n++p->fifo_guard;\n"
             "fifo_guard--;\nx->fifo_guard <<= 1;\nfifo_guard[0] = 3;\n"
             "if (fifo_guard == 1 || fifo_guard != 2 || fifo_guard <= 3) f(fifo_guard << 1);\n"
             "vcr_fifo_guard(1);\nr.fifo_guard_x = 1;\n")
    assert len(_writes(probe, "fifo_guard")) == 7
    # the miniport's own switch test: the decision's armed, and the mode set's else-if
    fg = _code(_fn(HW, "VP_STATUS VcrFifoGuard("))
    assert "armed = (x->d3dsafe & VCR_D3DSAFE_FIFO) || rq->where == VCR_FG_AT_TOOL;" in fg
    # a request the kernel builds itself can never arm itself as the operator's
    kern = _code(_fn(HW, "ULONG VcrFifoGuardKernel("))
    assert "rq.where = where == VCR_FG_AT_TOOL ? 0 : where;" in kern
    # ... and it is a GUARD - a QUERY there (or no op: 0 is QUERY) would answer
    # "a GUARD would reset" and write nothing (review round 2; the miniport
    # harness below runs it and sees the cure's writes)
    assert "rq.op = VCR_FG_OP_GUARD;" in kern
    assert kern.index("VideoPortZeroMemory(&rq, sizeof rq);") < kern.index("rq.op = VCR_FG_OP_GUARD;") < \
        kern.index("VcrFifoGuard(x, &rq, sizeof rq, &rs);")


def test_the_allocation_table_is_the_one_place_and_holds_its_reservations():
    """d3d-plan note a, review round 1: every D3DSafe/D3DFeat bit, reserved
    code and event-514 'what' is defined in include/vcr_ioctl.h M0.1 and
    nowhere else. Each D3DSafe define is one bit no other has - G03's bit 1,
    G02's bits 2, 3 and 7 included, which the table used to call free - and
    the native ABI test's list holds every one of them. 0xa11, escape +13 and
    event 804 belong to G02 alone. Every 514 call site NAMES its 'what', so a
    code given two meanings is a duplicate-case compile error in
    tests/native/test_vcr_kmd_abi.c (G02.md had numbered its own 2-10)."""
    defined = re.compile(r"#\s*define\s+(VCR_D3DSAFE_\w+|VCR_D3DFEAT_\w+|VCR_DDE_\w+|VCR_RESERVED_\w+)")
    files = [f for part in ("include", "miniport", "display", "common", "tools", "compat")
             for f in (KMD / part).rglob("*.[ch]")] + list((REPO / "tests" / "native").glob("*.[ch]"))
    assert len(files) > 20
    elsewhere = [(f.name, m) for f in files if f != INC / "vcr_ioctl.h"
                 for m in defined.findall(f.read_text(encoding="latin-1"))]
    assert not elsewhere, elsewhere
    # one bit each, distinct, and every one in the native test's list
    bits = re.findall(r"#define (VCR_D3DSAFE_\w+)\s+(0x[0-9a-fA-F]+)u\b", IOC)
    assert {n for n, _ in bits} >= {"VCR_D3DSAFE_FIFO", "VCR_D3DSAFE_BASELINE", "VCR_D3DSAFE_RECOVER",
                                    "VCR_D3DSAFE_REPORT", "VCR_D3DSAFE_FAULT"}
    seen = 0
    for name, v in bits:
        v = int(v, 16)
        assert v and not v & (v - 1), f"{name} is not one bit"
        assert not seen & v, f"{name} reuses a bit"
        seen |= v
    abi = (REPO / "tests" / "native" / "test_vcr_kmd_abi.c").read_text()
    listed = abi[abi.index("TEST(every_d3dsafe_bit_has_one_owner)"):]
    listed = listed[:listed.index("};")]
    for name, _ in bits:
        assert name in listed, f"{name} is missing from the native test's list"
    # the reserved codes: no IOCTL, escape or event of another name takes them
    fns = [(n, int(c, 16)) for n, c in re.findall(r"#define (IOCTL_VCR_\w+)\s+VCR_CTL\((0x[0-9a-fA-F]+)\)", IOC)]
    assert len(fns) >= 17 and len({c for _, c in fns}) == len(fns)
    assert all(n == "IOCTL_VCR_ENGINE_LOST" for n, c in fns if c == 0xa11), fns
    escs = [(n, int(o)) for n, o in re.findall(r"#define (VCR_ESC_\w+)\s+\(VCR_ESC_BASE \+ (\d+)\)", IOC)]
    assert len(escs) >= 12 and len({o for _, o in escs}) == len(escs)
    assert all(n == "VCR_ESC_ENGINE_FAULT" for n, o in escs if o == 13), escs
    events = re.findall(r"VCR_EVENT\((VCR_EV_\w+),\s*(\d+),", _read("include/vcr_events.h"))
    assert len(events) > 60 and len({c for _, c in events}) == len(events)
    assert all(n == "VCR_EV_ENGINE_LOST" for n, c in events if c == "804"), events
    # every 514 call site names an implemented 'what' - never a bare number,
    # never a code reserved for an item that has not landed
    g01 = {"VCR_DDE_ARMED", "VCR_DDE_FG_ASKED", "VCR_DDE_FG_CTX_REFUSED", "VCR_DDE_FG_SKIPPED",
           "VCR_DDE_FG_CTX_GONE", "VCR_DDE_FG_STALL_RESET"}
    used = []
    for part in ("miniport", "display", "common", "tools"):
        for f in (KMD / part).glob("*.c"):
            used += [m.strip() for m in
                     re.findall(r"VCR_EV_DD_ENGINE,\s*([^,]+),", _code(f.read_text(encoding="latin-1")))]
    g03 = {"VCR_DDE_G03_RESIDUE"}            # G03 landed (integration 2026-12-05)
    # the tiled buffer lab (measurement only, display/vcrdd_lab.c): its ONE call
    # site, lab_log - every lab line goes through it
    lab = {"VCR_DDE_LAB"}
    assert len(used) == 9 and set(used) == g01 | g03 | lab, used
    # ... and each NAME one code of its own, below the reserved ranges, which
    # follow one another up to the next free code (the native test's switch
    # makes a clash a compile error; this says which name took which code)
    dde = {n: int(v) for n, v in re.findall(r"#define (VCR_DDE_\w+)\s+(\d+)u\b", IOC)}
    codes = {n: v for n, v in dde.items() if not n.endswith(("_FIRST", "_LAST", "_NEXT_FREE"))}
    assert set(codes) == g01 | g03 | lab, codes
    assert sorted(codes[n] for n in g01) == list(range(1, 7)), codes
    # G03's what is the first of its own reserved range, never one of G02's
    assert codes["VCR_DDE_G03_RESIDUE"] == dde["VCR_DDE_G03_FIRST"], codes
    assert max(codes[n] for n in g01) < dde["VCR_DDE_G02_FIRST"] <= dde["VCR_DDE_G02_LAST"] < \
        dde["VCR_DDE_G03_FIRST"] <= dde["VCR_DDE_G03_LAST"] < dde["VCR_DDE_NEXT_FREE"], dde
    # the lab's what is past both reserved blocks - never inside G02's or G03's -
    # and the next free one follows it
    assert dde["VCR_DDE_G03_LAST"] < codes["VCR_DDE_LAB"] == dde["VCR_DDE_NEXT_FREE"] - 1, dde
    # the armed line names the bits this build ignores
    init = _code(_fn(E2D, "void VcrDd2dInit("))
    assert re.search(r"VCR_EV_DD_ENGINE, VCR_DDE_ARMED, safe, feat,\s*safe & ~VCR_D3DSAFE_IMPLEMENTED,", init)


def test_the_mode_set_keeps_its_busy_reset_and_checks_only_on_its_else():
    """The proven line - reset a chip that is still busy - is untouched; the
    guard is the else of it, so it only ever sees an idle chip, and only with
    the bit set."""
    vp = _code(_fn(HW, "static VP_STATUS voodoo_program("))
    assert ('    if (!VcrHwWaitIdle(x, 0, 200000))\n'
            '        VcrHwResetEngine(x, 0, "busy at mode set");\n'
            '    else if (x->d3dsafe & VCR_D3DSAFE_FIFO)\n'
            '        VcrFifoGuardKernel(x, VCR_FG_AT_MODESET);\n') in vp
    calls = []
    for f in (KMD / "miniport").glob("*.c"):
        calls += [(f.name, m) for m in re.findall(r"VcrFifoGuardKernel\([^;{]*\);",
                                                 _code(f.read_text(encoding="latin-1")))]
    assert calls == [("vcrmp_hw.c", "VcrFifoGuardKernel(x, VCR_FG_AT_MODESET);")]
    # the caller's VcrSliOff ran before it: the decision sees SLI/AA as the mode
    # set left it
    sm = _code(_fn(HW, "VP_STATUS VcrHwSetMode("))
    assert sm.index('VcrSliOff(x, "mode set");') < sm.index("voodoo_program(x, &m)")


def test_no_guard_where_an_alt_tab_from_a_live_game_arrives():
    """The display reset, DrvAssertMode, the timer and HwResetHw all run while
    a fullscreen Glide game is ALIVE (alt-tab away, then back) - a reset there
    would cut a live game's command stream. The trigger is the owner's exit."""
    places = {
        "IOCTL_VIDEO_RESET_DEVICE": _code(_case(MPC, "case IOCTL_VIDEO_RESET_DEVICE:")),
        "VcrTimer": _code(_fn(MPC, "static VOID NTAPI VcrTimer(PVOID ext)")),
        "HwResetHw": _code(_fn(MPC, "static BOOLEAN NTAPI VcrResetHw(")),
        "VcrHwResetToVga": _code(_fn(HW, "void VcrHwResetToVga(")),
        "DrvAssertMode": _code(_fn(DDC, "BOOL APIENTRY DrvAssertMode(")),
    }
    for where, body in places.items():
        for call in GUARD_CALLS:
            assert call not in body, (where, call)
    # what DrvAssertMode(TRUE) does do when armed: forget the fog table (the
    # mode set may have reset the engine) - no register read or write
    am = places["DrvAssertMode"]
    armed = am[am.index("if (pd->fifo_guard)"):]
    # ... and mark the PDEV to tell the miniport, at its next check that reads
    # both FIFOs off, that a give-up the mode set's own GUARD may have left is
    # over (review round 2) - two field writes, no call
    assert armed.startswith("if (pd->fifo_guard) {\n            pd->fog_valid = 0;\n"
                            "            pd->fg_tell = 1;\n        }\n")
    assert am.index("ok = VcrDdSetMode(pd);") < am.index("if (pd->fifo_guard)")


def test_no_call_path_leads_from_a_reset_to_the_guard():
    """Review round 1: the literal bodies above are not enough - a helper they
    call could reach the guard. So every caller of each guard entry point is
    pinned, and nothing the display reset (IOCTL_VIDEO_RESET_DEVICE), the
    timer, HwResetHw, VcrSliOff or sli_video_reset can reach by ANY chain of
    calls is a guard function, the engine reset or a mode set (the mode set's
    else-if is a guard site). On the display side DrvAssertMode reaches the
    guard only through the 2D give-up at a command-stream stall, where a live
    fullscreen game's exclusive hold answers OWNED before any IOCTL (run in
    the display harness below)."""
    mp = _defs("miniport")
    assert len(mp) > 150
    for name, want in (("VcrFifoGuard", ["VcrFifoGuardKernel", "VcrStartIO"]),
                       ("VcrFifoGuardKernel", ["voodoo_program"]),
                       ("VcrGlideLiveOwners", ["VcrFifoGuard"]),
                       ("vcr_proc_alive", ["VcrGlideLiveOwners", "proc_find"]),
                       ("VcrHwResetEngine", ["VcrFifoGuard", "VcrStartIO", "voodoo_program"]),
                       ("voodoo_program", ["VcrHwSetMode"])):
        assert _callers(mp, name) == want, (name, _callers(mp, name))
    assert [f for f, body in mp.items() if "IOCTL_VCR_FIFO_GUARD" in body] == ["VcrStartIO"]
    reset_case = _code(_case(MPC, "case IOCTL_VIDEO_RESET_DEVICE:"))
    assert _calls(mp, reset_case) == {"VcrSliOff", "VcrHwResetToVga"}
    roots = _calls(mp, reset_case) | {"VcrTimer", "VcrResetHw", "VcrHwResetToVga", "VcrSliOff",
                                      "sli_video_reset"}
    assert roots <= set(mp)
    reached = _reach(mp, roots)
    assert len(reached) > len(roots)
    assert not reached & {"VcrFifoGuard", "VcrFifoGuardKernel", "VcrGlideLiveOwners", "vcr_proc_alive",
                          "VcrHwResetEngine", "voodoo_program", "VcrHwSetMode", "VcrStartIO"}, \
        sorted(reached)
    for f in reached:
        for call in GUARD_CALLS:
            assert call not in mp[f], (f, call)
    dd = _defs("display")
    assert len(dd) > 150
    for name, want in (("VcrDdFifoGuard", ["D3d_ContextCreate", "fifo_blocked", "give_up", "hwc"]),
                       ("fifo_blocked", ["D3d_Clear2", "D3d_DrawPrimitives2", "walk"]),
                       ("VcrDdEngineWasReset", ["VcrDdFifoEscape", "VcrDdFifoGuard"]),
                       ("fifo_quiesce", ["VcrDdFifoEscape", "VcrDdFifoGuard"]),
                       ("fg_ask", ["VcrDdFifoGuard", "fg_tell_off"]),
                       ("fg_tell_off", ["VcrDdFifoGuard"]),
                       ("VcrDdFifoEscape", ["DrvEscape"])):
        assert _callers(dd, name) == want, (name, _callers(dd, name))
    reached = _reach(dd, {"DrvAssertMode"}, stop=("give_up",))
    assert {"VcrDd2dSync", "give_up", "VcrDdSetMode"} <= reached
    assert not reached & {"VcrDdFifoGuard", "fg_ask", "fifo_quiesce", "VcrDdEngineWasReset",
                          "VcrDdFifoEscape", "fifo_blocked", "fg_log", "fg_tell_off"}, sorted(reached)
    assert re.findall(r"VcrDdFifoGuard\([^;]*?\)", dd["give_up"]) == ["VcrDdFifoGuard(pd, VCR_FG_AT_STALL)"]


# ---- the miniport -----------------------------------------------------------------------

def test_the_liveness_check_never_trusts_the_stored_eprocess():
    """A slot's EPROCESS may be freed pool by now: it is only ever COMPARED.
    The process is looked up again by pid, judged by object, create time,
    signal state and exit status, and the lookup's reference is dropped on
    every path. Review round 2: the signal state - a wait with a ZERO timeout,
    a test - is what catches a process that exited with code 259, which IS
    STATUS_PENDING."""
    alive = _code(_fn(MAP, "static ULONG vcr_proc_alive("))
    order = [alive.index(s) for s in (
        "if (KeGetCurrentIrql() != VCR_PASSIVE_LEVEL)\n        return VCR_PROC_ALIVE;",
        "PsLookupProcessByProcessId((HANDLE)(ULONG_PTR)p->pid, &ep) >= 0 && ep;",
        "if (found) {",
        "same_object = ep == p->eprocess;",
        "same_ctime = PsGetProcessCreateTimeQuadPart(ep) == p->created;",
        "exit_pending = PsGetProcessExitStatus(ep) == VCR_STATUS_PENDING;",
        "zero.QuadPart = 0;",
        "signaled = KeWaitForSingleObject(ep, VCR_WAIT_EXECUTIVE, VCR_KERNEL_MODE, FALSE, &zero) ==\n"
        "                   VCR_STATUS_SUCCESS;",
        "ObfDereferenceObject(ep);",
        "return vcr_proc_verdict(found, same_object, same_ctime, exit_pending, signaled);")]
    assert order == sorted(order)
    assert alive.count("ObfDereferenceObject(") == 1
    # a test, never a wait: the one KeWaitForSingleObject in the miniport is
    # this one, on the lookup's object, with the zero timeout set right before
    waits = []
    for f in (KMD / "miniport").glob("*.c"):
        waits += [(f.name, m) for m in re.findall(r"KeWaitForSingleObject\([^;]*;",
                                                 _code(f.read_text(encoding="latin-1")))]
    assert len(waits) == 1 and waits[0][0] == "vcrmp_map.c", waits
    assert _writes(alive, "QuadPart") == ["zero.QuadPart = 0;"]
    assert "LARGE_INTEGER zero;" in alive
    assert re.search(r"NTSTATUS NTAPI KeWaitForSingleObject\(PVOID Object, ULONG WaitReason, CHAR WaitMode,"
                     r"\s+BOOLEAN Alertable, PLARGE_INTEGER Timeout\);", MPH)
    for name, val in (("VCR_STATUS_SUCCESS", r"\(\(NTSTATUS\)0x00000000L\)"), ("VCR_WAIT_EXECUTIVE", "0"),
                      ("VCR_KERNEL_MODE", "0")):
        assert re.search(rf"#define {name}\s+{val}(?:\s|$)", MPH, re.M), name
    # no kernel call is ever handed a stored EPROCESS, anywhere in the miniport
    for f in (KMD / "miniport").glob("*.c"):
        src = _code(f.read_text(encoding="latin-1"))
        assert not re.search(r"\b(?:Ps|Ob|Ke|Mm)\w*\([^;]*->eprocess", src), f.name
        assert "PsGetProcessCreateTimeQuadPart(p->eprocess)" not in src
    assert re.search(r"#define VCR_STATUS_PENDING\s+\(\(NTSTATUS\)0x00000103L\)", MPH)
    assert "LONG_PTR __attribute__((fastcall)) ObfDereferenceObject(PVOID Object);" in MPH
    # the three new imports exist on XP SP3 (check_imports.py reads this list)
    exports = (TOOLS / "xp_exports" / "ntoskrnl.exe.txt").read_text().split()
    for name in ("PsLookupProcessByProcessId", "PsGetProcessExitStatus", "ObfDereferenceObject",
                 "PsGetProcessCreateTimeQuadPart", "KeWaitForSingleObject"):
        assert name in exports, name
    # the slot table the answer carries covers every slot there is
    assert "VCR_STATIC_ASSERT(fg_slots_cover_procs, VCR_MAX_PROCS <= VCR_FG_MAX_SLOTS);" in MAP
    # a GUARD forgets dead slots, a QUERY forgets nothing
    assert "rs->owners = VcrGlideLiveOwners(x, guard, rs);" in _code(_fn(HW, "VP_STATUS VcrFifoGuard("))


def test_the_miniport_writes_only_on_a_reset_decision_and_only_chip_0():
    fg = _code(_fn(HW, "VP_STATUS VcrFifoGuard("))
    cure = fg[fg.index("if (guard && r == VCR_FG_RESET) {"):
              fg.index("} else if (guard && r != VCR_FG_NOTHING && r != VCR_FG_NO_BUS) {")]
    # every write is in the cure, to chip 0: cmdFifo1 off FIRST, then the reset
    assert re.findall(r"VcrWr\([^;]*;", fg) == ["VcrWr(x, 0, VCR_CMD_BASESIZE1, 0);"]
    assert re.findall(r"VcrHwResetEngine\([^;]*;", fg) == [
        'VcrHwResetEngine(x, 0, "stale command FIFO");']
    order = [cure.index(s) for s in (
        "if (vcr_fifo_on(bs1))", "VcrWr(x, 0, VCR_CMD_BASESIZE1, 0);",
        'idle = VcrHwResetEngine(x, 0, "stale command FIFO");',
        "rs->basesize_after[0] = VcrRd(x, 0, VCR_CMD_BASESIZE0);",
        "rs->basesize_after[1] = VcrRd(x, 0, VCR_CMD_BASESIZE1);",
        "r = vcr_fifo_after_reset(rs->basesize_after[0], rs->basesize_after[1], idle);")]
    assert order == sorted(order)
    # the slaves are read, never written; nothing is read off a non-Voodoo backend
    assert "rs->slave_basesize[c - 1] = VcrRd(x, c, VCR_CMD_BASESIZE0);" in fg
    assert fg.index("x->backend != VCR_HW_VOODOO") < fg.index("VcrRd(")
    # StartIO: the request copied out of the shared buffer first; only a short
    # ANSWER buffer fails the IOCTL itself
    io = _code(_case(MPC, "case IOCTL_VCR_FIFO_GUARD:"))
    assert io.index("NEED_OUT(sizeof(vcr_fifo_guard_res));") < io.index("VideoPortMoveMemory(&rq,") < \
        io.index("st = VcrFifoGuard(x, &rq, inlen, (vcr_fifo_guard_res *)rp->OutputBuffer);") < \
        io.index("info = sizeof(vcr_fifo_guard_res);")
    assert "inlen < sizeof rq ? inlen : sizeof rq" in io
    # the WHOLE answer goes back, every time - the display DLL takes anything
    # shorter as no answer (fg_ask; run short in the display harness below),
    # so `info = 0` here would block Direct3D on every FIFO that is on
    # (review round 2)
    assert _writes(io, "info") == ["info = sizeof(vcr_fifo_guard_res);"]


def test_a_give_up_ends_when_any_check_finds_both_fifos_off():
    """Review round 2: VCR_FG_MAX_FAILS failed resets stop the writes (GAVE_UP)
    "until a check finds both FIFOs off" - but the display DLL decides "both
    off" from its own two reads and asks nothing, and the miniport ended the
    count only on a GUARD's NOTHING. So a give-up outlived its FIFO and
    refused every later stale FIFO. Now the count is kept by ONE rule for
    every request (vcr_fifo_fails_next: a QUERY's NOTHING ends it too), and
    the display DLL tells the miniport - one QUERY - when it may hold a count:
    after an answer that carried one, a new PDEV, a DrvAssertMode(TRUE). Both
    halves run on the host below."""
    fg = _code(_fn(HW, "VP_STATUS VcrFifoGuard("))
    assert "x->fg_fails = vcr_fifo_fails_next(x->fg_fails, r, wrote);" in fg
    assert fg.index("r = vcr_fifo_after_reset(") < fg.index("x->fg_fails = vcr_fifo_fails_next(") < \
        fg.index("rs->fails = x->fg_fails;")
    # the ONE write to the count in the whole miniport
    writes = []
    for f in (KMD / "miniport").glob("*.c"):
        writes += [(f.name, w) for w in _writes(_code(f.read_text(encoding="latin-1")), "fg_fails")]
    assert writes == [("vcrmp_hw.c", "x->fg_fails = vcr_fifo_fails_next(x->fg_fails, r, wrote);")], writes
    fn = _code(FG[FG.index("static __inline unsigned vcr_fifo_fails_next("):])
    fn = fn[:fn.index("\n}\n")]
    assert "if (ran)\n        return result == VCR_FG_RESET ? 0u : fails + 1u;" in fn
    assert "return result == VCR_FG_NOTHING ? 0u : fails;" in fn
    # the display DLL: the tell is a QUERY - it can never write - made only
    # from a local NOTHING with the PDEV's mark set; every answer resets the
    # mark from the miniport's own count
    g = _code(_fn(E2D, "ULONG VcrDdFifoGuard("))
    blk = g[g.index("    if (r != VCR_FG_RESET) {"):g.index("        return r;\n    }\n")]
    assert "if (vcr_fifo_tell_off(r, pd->fg_tell))\n            fg_tell_off(pd, &rq, &rs, where, bs0, bs1);" in blk
    assert "pd->fg_tell = rs.fails != 0;" in g
    assert g.index("pd->fg_owner = rs.owner_pid;") < g.index("pd->fg_tell = rs.fails != 0;") < \
        g.index("VcrDdEngineWasReset(pd, rs.result == VCR_FG_RESET);")
    tell = _code(_fn(E2D, "static void fg_tell_off("))
    assert "rq->op = VCR_FG_OP_QUERY;" in tell and "GUARD" not in tell
    assert "pd->fg_tell = fg_ask(pd, rq, rs, bs0, bs1) && rs->fails != 0;" in tell
    ti = _code(FG[FG.index("static __inline unsigned vcr_fifo_tell_off("):])
    assert "return local == VCR_FG_NOTHING && tell != 0;" in ti[:ti.index("\n}\n")]
    ex = _code(_fn(E2D, "ULONG VcrDdFifoEscape("))
    assert "if (got >= sizeof *rs)\n        pd->fg_tell = rs->fails != 0;" in ex
    assert ex.index("pd->fg_tell = rs->fails != 0;") < ex.index("if (got < sizeof *rs || (!guard && !held))")
    init = _code(_fn(E2D, "void VcrDd2dInit("))
    assert init.index("pd->fifo_guard = (safe & VCR_D3DSAFE_FIFO) ? 1 : 0;") < \
        init.index("pd->fg_tell = pd->fifo_guard;")
    # every write to the mark, anywhere in the display DLL
    writes = []
    for f in sorted((KMD / "display").glob("*.c")):
        writes += [(f.name, w) for w in _writes(_code(f.read_text(encoding="latin-1")), "fg_tell")]
    assert sorted(writes) == sorted([
        ("vcrdd.c", "pd->fg_tell = 1;"),
        ("vcrdd_2d.c", "pd->fg_tell = fg_ask(pd, rq, rs, bs0, bs1) && rs->fails != 0;"),
        ("vcrdd_2d.c", "pd->fg_tell = 1;"),
        ("vcrdd_2d.c", "pd->fg_tell = 1;"),
        ("vcrdd_2d.c", "pd->fg_tell = rs.fails != 0;"),
        ("vcrdd_2d.c", "pd->fg_tell = rs->fails != 0;"),
        ("vcrdd_2d.c", "pd->fg_tell = pd->fifo_guard;")]), writes
    assert "ULONG       fg_tell;" in DDH


# ---- the display DLL --------------------------------------------------------------------

def test_off_returns_before_the_first_register_read():
    g = _code(_fn(E2D, "ULONG VcrDdFifoGuard("))
    assert re.match(r"ULONG VcrDdFifoGuard\(VCR_PDEV \*pd, ULONG where\)\n\{\n"
                    r"(?:    (?:vcr_fifo_guard_req|vcr_fifo_guard_res|ULONG) [^;\n]*;\n)*"
                    r"    if \(!pd->fifo_guard \|\| !pd->pjRegs\)\n"
                    r"        return VCR_FG_NOTHING;\n", g), "the switch is not the first statement"
    assert g.index("return VCR_FG_NOTHING;") < re.search(r"\brd\(", g).start()
    fb = _code(_fn(D3D, "static int fifo_blocked("))
    # only its two declarations come first - no statement, no read (review
    # round 1: the old pattern let any statement sit before the switch); the
    # display harness runs it unarmed too
    assert re.match(r"static int fifo_blocked\(dp2walk \*w, ULONG where\)\n\{\n"
                    r"(?:    (?:vcr_d3dctx \*c = w->c|ULONG r);\n)*"
                    r"    if \(!c->pd->fifo_guard\)\n        return 0;\n", fb)
    # EVERY call into the check, so a new one cannot slip in unswitched
    sites = []
    for f in (KMD / "display").glob("*.c"):
        for m in re.finditer(r"VcrDdFifoGuard\((\w+(?:->pd)?), (\w+)\)", _code(f.read_text(encoding="latin-1"))):
            sites.append((f.name, m.group(2)))
    assert sorted(sites) == sorted([("vcrdd_escape.c", "VCR_FG_AT_UNMAP"),
                                    ("vcrdd_d3d.c", "VCR_FG_AT_CONTEXT"),
                                    ("vcrdd_d3d.c", "where"),            # fifo_blocked
                                    ("vcrdd_2d.c", "VCR_FG_AT_STALL")]), sites
    assert "if (pd->fifo_guard)\n            VcrDdFifoGuard(pd, VCR_FG_AT_UNMAP);" in _code(ESC)
    assert "if (pd->fifo_guard) {\n        fg = VcrDdFifoGuard(pd, VCR_FG_AT_CONTEXT);" in _code(D3D)
    gu = _code(_fn(E2D, "static void give_up("))
    assert gu.index("vcr_fifo_stall_recoverable(pd->fifo_guard, status, pd->fifo_recoveries) &&") < \
        gu.index("VcrDdFifoGuard(pd, VCR_FG_AT_STALL) == VCR_FG_RESET")
    sr = _code(FG[FG.index("static __inline unsigned vcr_fifo_stall_recoverable("):])
    sr = sr[:sr.index("\n}\n")]
    assert "if (!armed || status == 0xffffffffu || n >= VCR_FG_MAX_RECOVERIES)\n        return 0;" in sr
    assert "fg_logged[16];" in DDH                        # the harness below fakes the same size


def test_the_owner_s_own_unmap_is_the_trigger_and_a_query_comes_first():
    """Site A (the 12-04 lost-context close): Glide's views are released at
    process exit with cmdFifo0 on. The owner's own UNMAP_MEMORY is the one
    request that may pass its own exclusive ownership; the miniport then
    counts what else is alive."""
    un = _code(_case(ESC, "case VCR_HWC_UNMAP_MEMORY:"))
    assert un.index("IOCTL_VCR_UNMAP_GLIDE") < un.index("VcrDdFifoGuard(pd, VCR_FG_AT_UNMAP);")
    g = _code(_fn(E2D, "ULONG VcrDdFifoGuard("))
    assert "if (pd->exclusive_pid && !(where == VCR_FG_AT_UNMAP && pid == pd->exclusive_pid)) {" in g
    order = [g.index(s) for s in (
        "r = vcr_fifo_guard(1, bs0, bs1, 0, 0, 0);", "if (pd->exclusive_pid &&",
        "rq.op = VCR_FG_OP_QUERY;", "if (!fg_ask(pd, &rq, &rs, bs0, bs1))",
        "if (rs.result == VCR_FG_RESET) {", "fifo_quiesce(pd);", "rq.op = VCR_FG_OP_GUARD;",
        "VcrDdEngineWasReset(pd, rs.result == VCR_FG_RESET);")]
    assert order == sorted(order)
    assert "if (where != VCR_FG_AT_STALL)\n            fifo_quiesce(pd);" in g
    # Glide's other requests never ask: the exclusive grab and release are the
    # live session's own
    for case in ("case VCR_HWC_HWCSETEXCLUSIVE:", "case VCR_HWC_HWCRLSEXCLUSIVE:"):
        assert "VcrDdFifoGuard" not in _code(_case(ESC, case)), case


def test_contextcreate_refuses_visibly_before_it_takes_a_slot():
    cc = _code(_fn(D3D, "static DWORD APIENTRY D3d_ContextCreate("))
    order = [cc.index(s) for s in (
        "if (pd->fifo_guard) {", "fg = VcrDdFifoGuard(pd, VCR_FG_AT_CONTEXT);",
        "if (vcr_fifo_blocked(fg)) {", "VCR_EV_DD_ENGINE, VCR_DDE_FG_CTX_REFUSED, fg,",
        "p->ddrval = DDERR_SURFACEBUSY;", "return DDHAL_DRIVER_HANDLED;",
        "for (i = 0; i < MAX_CTX && g_ctx[i].in_use; i++)",
        "g_ctx[i].eng_resets_seen = g_vcr_eng_resets;")]
    assert order == sorted(order)


def test_every_drawable_decision_checks_the_fifo_once_per_call():
    """d3d-plan note c: once per DrawPrimitives2 call and per Clear2 call, and
    at all THREE drawable decisions - SETRENDERTARGET included, which can make
    a call drawable that began undrawable. Never per triangle."""
    d3d = _code(D3D)
    for orig, new in (
        ("w.drawable = c->pd->g2d_ok && !c->pd->exclusive_pid && c->target.fmt &&\n"
         "                 (c->target.rt_pitch & 0xf) == 0;\n",
         "    w.drawable = w.drawable && !fifo_blocked(&w, VCR_FG_AT_DP2);"),
        ("w.drawable = c->pd->g2d_ok && !c->pd->exclusive_pid && c->target.fmt &&\n"
         "                 (c->target.rt_pitch & 0xf) == 0;\n",
         "    w.drawable = w.drawable && !fifo_blocked(&w, VCR_FG_AT_CLEAR2);"),
        ("w->drawable = c->pd->g2d_ok && !c->pd->exclusive_pid &&\n"
         "                                  c->target.fmt && (c->target.rt_pitch & 0xf) == 0;\n",
         "                    w->drawable = w->drawable && !fifo_blocked(w, VCR_FG_AT_SETRT);")):
        assert d3d.count(new) == 1, new
        assert d3d.count(orig + new) == 1, new       # right after the decision it narrows
    # the existing drawable pins (test_vcr_kmd_d3d.py) still hold: one
    # SETRENDERTARGET decision, two DP2/Clear2 ones - the check is a new line
    assert d3d.count("c->target.fmt && (c->target.rt_pitch & 0xf) == 0;") == 1
    assert d3d.count("!c->pd->exclusive_pid && c->target.fmt &&") == 2
    assert len(re.findall(r"\bfifo_blocked\(", d3d)) == 4          # 3 decisions + the definition
    fb = _code(_fn(D3D, "static int fifo_blocked("))
    assert fb.index("if (w->fifo_checked)\n        return w->fifo_skip;") < \
        fb.index("w->fifo_checked = 1;") < fb.index("r = VcrDdFifoGuard(c->pd, where);")
    for fn in ("static DWORD APIENTRY D3d_DrawPrimitives2(", "static DWORD APIENTRY D3d_Clear2("):
        body = _code(_fn(D3D, fn))
        assert body.index("memset(&w, 0, sizeof w);") < body.index("fifo_blocked(&w,"), fn
    assert "fifo_blocked" not in _code(_fn(D3D, "static BOOL prepare("))


def test_after_a_reset_every_context_sends_its_state_again():
    """The pin is on G01's OWN block - the texture-flush block below it has a
    `w->prepared = 0;` too, which an index() over the whole function finds
    when G01's is deleted (review round 1). The behaviour itself runs on the
    host: test_prepare_runs_on_the_host."""
    pr = _code(_fn(D3D, "static BOOL prepare("))
    g01 = re.search(r"\n    if \(g_vcr_eng_resets != c->eng_resets_seen\) \{\n(.*?)\n    \}\n", pr, re.S)
    assert g01 and g01.group(1).split("\n") == ["        c->eng_resets_seen = g_vcr_eng_resets;",
                                               "        w->prepared = 0;"]
    assert pr.count("w->prepared = 0;") == 2           # G01's and the texture flush's
    assert pr.index("if (!w->drawable)\n        return FALSE;") < g01.start() < \
        pr.index("if (g_tex_writes != c->tex_writes_seen) {") < pr.index("if (w->prepared && !c->dirty)")
    ew = _code(_fn(E2D, "void VcrDdEngineWasReset("))
    for s in ("pd->fog_valid = 0;", "pd->g2d_busy = 0;", "g_vcr_eng_resets++;",
              "if (idle && pd->pjRegs) {"):
        assert s in ew, s


def test_the_2d_stall_recovery_is_guarded_capped_and_otherwise_todays_give_up():
    gu = _code(_fn(E2D, "static void give_up("))
    rec = gu[:gu.index("VcrDd(VCR_LV_ERROR, VCR_EV_DD_2D, 9,")]
    assert "pd->fifo_recoveries++;" in rec and "return;" in rec and "g2d_ok" not in rec
    tail = gu[gu.index("VcrDd(VCR_LV_ERROR, VCR_EV_DD_2D, 9,"):]
    assert '"2D engine %s (status %08x) - acceleration off for this PDEV"' in tail
    assert "pd->g2d_ok = 0;" in tail
    assert re.search(r"#define VCR_FG_MAX_RECOVERIES\s+3u?\b", FG)


def test_the_escape_and_the_tools():
    """vcrctl fifo / fifo --guard and d3dprobe reach the guard through
    VCR_ESC_FIFO only. While a Glide program holds the board a GUARD becomes a
    QUERY, and both answer OWNED where a GUARD would reset."""
    assert re.search(r"case VCR_ESC_FIFO:[^\n]*\n\s*return TRUE;", _fn(ESC, "static BOOL supported("))
    assert "return VcrDdFifoEscape(pd, cjIn, pvIn, cjOut, pvOut);" in _code(ESC)
    ex = _code(_fn(E2D, "ULONG VcrDdFifoEscape("))
    for s in ("rq.where = VCR_FG_AT_TOOL;", "held = pd->exclusive_pid != 0;",
              "if (rq.op == VCR_FG_OP_GUARD && held)\n            rq.op = VCR_FG_OP_QUERY;",
              "if (held && rs->result == VCR_FG_RESET) {", "rs->result = VCR_FG_OWNED;"):
        assert s in ex, s
    # vcrctl
    main = _code(_fn(CTL, "int main("))
    assert 'else if (!strcmp(cmd, "fifo"))\n        rc = cmd_fifo(argc, argv);' in main
    fifo = _code(_fn(CTL, "static int cmd_fifo("))
    assert 'rq.op = guard ? VCR_FG_OP_GUARD : VCR_FG_OP_QUERY;' in fifo
    assert "n = esc(VCR_ESC_FIFO, &rq, sizeof rq, &rs, sizeof rs);" in fifo
    printed = fifo + _fn(CTL, "static void fifo_status_json(") + _fn(CTL, "static void fifo_regs_json(")
    for key in ("cmdfifo", "slaves", "slots", "owners", "resets", "fails", "refusals",
                "cmd0_busy", "cmd1_busy", "window", "readptr", "amin", "amax", "depth", "holes"):
        assert f'\\"{key}\\"' in printed, key
    assert "fifo [--guard]" in CTL[:CTL.index("#include")]                # the usage block
    # review round 3: a slave the miniport never mapped prints "read":false
    # and nulls - never "on":true off a 0xffffffff - and all ones is null too
    assert "if (c > rs.slaves_read)" in fifo
    assert '\\"read\\":false,\\"basesize\\":null,\\"on\\":null' in fifo
    assert 'bs == 0xffffffffu ? "null" : vcr_fifo_on(bs)' in fifo
    # d3dprobe: read before the device and after its release, skipped silently
    # on a driver that does not answer; the fifo test is never a default
    q = _code(_fn(PROBE, "static int fifo_query("))
    assert q.index("QUERYESCSUPPORT") < q.index("ExtEscape(dc, VCR_ESC_FIFO,")
    assert "rq.op = VCR_FG_OP_QUERY;" in q and "VCR_FG_OP_GUARD" not in q
    pm = _code(_fn(PROBE, "int main("))
    assert pm.index("g_fifo_ok = fifo_query(&g_fifo_before);") < pm.index("Direct3DCreate8(")
    assert pm.rindex("release_device()") < pm.rindex("fifo_after_checks();") < \
        pm.rindex("cmdfifo_json()")
    default = re.search(r'\*tests = "([^"]+)"', PROBE).group(1).split(",")
    assert "fifo" not in default and "clear" in default
    assert '!strcmp(t, "fifo")' in PROBE


def test_every_d3dprobe_result_after_the_first_read_carries_the_fifo():
    """Review round 1: the RESULT of a run whose device release the pace gate
    refused - the LAST line, the one the host reads - carried no "cmdfifo", so
    a run over a stale FIFO was judged as if the driver had no guard. Every
    RESULT made after the "before" read carries it now, and a device that was
    never released says "after":null: nothing is read under a held device."""
    snr = _code(_fn(PROBE, "static void say_not_released("))
    assert "cmdfifo_json()" in snr and 'say("RESULT' in snr
    rel = _code(_fn(PROBE, "static int release_device("))
    refusal = re.search(r"\n    if \(g_full && !vcr_pace_before_switch\(\)\) \{\n(.*?)\n    \}\n", rel, re.S)
    assert refusal and [ln.strip() for ln in refusal.group(1).split("\n") if ln.strip()] == \
        ["g_fifo_after_read = 1;", "g_fifo_after_ok = 0;", "return 0;"]
    assert rel.index(refusal.group(0)) < rel.index("IDirect3DDevice8_Release(g_dev);")
    cj = _code(_fn(PROBE, "static const char *cmdfifo_build("))
    assert 'if (!g_fifo_ok)\n        return "";' in cj and ',\\"after\\":null}' in cj
    # the read of "after" is asked for, never made by a RESULT flushed while
    # the device is up (review round 2: perf's pre-release RESULT)
    assert "if (read_after && fifo_after()) {" in cj and cj.count("fifo_after(") == 1
    assert "return cmdfifo_build(1);" in _code(_fn(PROBE, "static const char *cmdfifo_json("))
    assert "return cmdfifo_build(0);" in _code(_fn(PROBE, "static const char *cmdfifo_json_held("))
    fa = _code(_fn(PROBE, "static int fifo_after("))
    assert "if (!g_fifo_after_read) {" in fa      # the refusal's mark is never read over
    # main: from the first read on, every RESULT carries it - in its own
    # arguments, or in the g_json the js() right before it finished
    pm = _code(_fn(PROBE, "int main("))
    first = pm.index("g_fifo_ok = fifo_query(&g_fifo_before);")
    assert 'say("RESULT' in pm[:first]                  # --pace / --zfmt: before it, none
    said = 0
    for m in re.finditer(r'\bsay\("RESULT [^;]*?\);', pm[first:]):
        stmt = m.group(0)
        if "cmdfifo_json()" not in stmt and "cmdfifo_json_held()" not in stmt:
            assert stmt == 'say("RESULT %s", g_json);', stmt
            js = list(re.finditer(r"\bjs\([^;]*?\);", pm[first:first + m.start()]))
            assert js and "cmdfifo_json()" in js[-1].group(0), stmt
        said += 1
    # 10: perf --scene setup (G47 5.3, 2026-12-22) says its numbers twice like
    # the plain perf - before the release ("after":null) and after it; 12:
    # perf --prim (G49 section 6, 2026-12-24) the same pair
    assert said == 12, said
    for fn in ("perf_setup", "perf_prim"):
        assert re.search(r'int rc = ' + fn + r'\(id\.Description, \(int\)pp\.BackBufferWidth, '
                         r'\(int\)pp\.BackBufferHeight\);\s+if \(!rc\)\s+say\("RESULT %s%s\}", g_json, '
                         r'cmdfifo_json_held\(\)\);\s+if \(!release_device\(\)\) \{\s+say_not_released\("perf"\);',
                         pm), fn
    # the two partial RESULTs of a refused release, then why: the LAST line
    for tail in ('say("RESULT %s%s}", g_json, cmdfifo_json_held());\n        if (!release_device()) {\n'
                 '            say_not_released("perf");',
                 'say("RESULT %s", g_json);\n        say_not_released("render");'):
        assert tail in pm, tail
    # review round 2: perf flushes its numbers BEFORE the release - the step
    # that can hang the machine - as f2fa99ea did, "after" null and nothing
    # read under the live device; then again with "after" once it is gone.
    # held() is used there and nowhere else
    perf = pm[pm.index('if (!strcmp(mode, "perf")) {'):]
    perf = perf[:perf.index("return g_focus_lost ? 5 : 0;")]
    assert perf.index('say("RESULT %s%s}", g_json, cmdfifo_json_held());') < perf.index("release_device()") < \
        perf.index('say("RESULT %s%s}", g_json, cmdfifo_json());')
    assert perf.index("release_device()") > perf.index("dt = now_s() - t0;")
    # held() is used there, by perf --scene setup's same pair (G47 5.3) and by
    # that scene's own error RESULT, said with the device still up - nowhere else
    setup = pm[pm.index('if (!strcmp(mode, "perf") && g_scene_setup) {'):]
    setup = setup[:setup.index('if (!strcmp(mode, "perf") && g_fill >= 0) {')]
    assert setup.index('say("RESULT %s%s}", g_json, cmdfifo_json_held());') < \
        setup.index("release_device()") < setup.index('say("RESULT %s%s}", g_json, cmdfifo_json());')
    ps = _code(_fn(PROBE, "static int perf_setup("))
    assert ps.count("cmdfifo_json_held()") == 1 and "cmdfifo_json()" not in ps
    # ... and by perf --prim's pair and its own error RESULT (G49, 2026-12-24)
    prim = pm[pm.index('if (!strcmp(mode, "perf") && g_prim) {'):]
    prim = prim[:prim.index('if (!strcmp(mode, "perf") && g_scene_setup) {')]
    assert prim.index('say("RESULT %s%s}", g_json, cmdfifo_json_held());') < \
        prim.index("release_device()") < prim.index('say("RESULT %s%s}", g_json, cmdfifo_json());')
    pp = _code(_fn(PROBE, "static int perf_prim("))
    assert pp.count("cmdfifo_json_held()") == 1 and "cmdfifo_json()" not in pp
    assert pm.count("cmdfifo_json_held()") == 3 and PROBE.count("cmdfifo_json_held(") == 6


# ---- d3dprobe_run: a stale FIFO is a failure that names itself ----------------------------

def _side(s0, s1="0", on=None, owners=0):
    """one side of d3dprobe's "cmdfifo", as fifo_obj() prints it"""
    if on is None:
        on = int(bool(int(s0, 16) & 0x100 or int(s1, 16) & 0x100))
    return {"size0": s0, "size1": s1, "on": on, "status": "0000001f", "readptr0": "0002f624",
            "result": 0, "owners": owners, "owner_pid": 0, "resets": 0, "fails": 0, "refusals": 0}


def test_d3dprobe_run_reports_a_fifo_still_on_as_not_a_hal_result():
    on, off = _side("1fe"), _side("0")
    stale = d3dprobe_run.stale_cmdfifo({"cmdfifo": {"before": on, "after": on}})
    assert stale.startswith("STALE COMMAND FIFO (G01) - not a HAL result")
    assert "1fe" in stale
    assert d3dprobe_run.stale_cmdfifo({"cmdfifo": {"before": on, "after": None}})   # not read after
    assert d3dprobe_run.stale_cmdfifo({"cmdfifo": {"before": _side("0", "1fe"), "after": _side("0", "1fe")}})
    assert d3dprobe_run.stale_cmdfifo({"cmdfifo": {"before": on, "after": _side("zz", on=0)}})  # unreadable = on
    # on before and cleared by the guard: a HAL result; never on: nothing to say;
    # no "cmdfifo" (another driver, an older vcr-kmd): judged as before
    assert d3dprobe_run.stale_cmdfifo({"cmdfifo": {"before": on, "after": off}}) is None
    assert d3dprobe_run.stale_cmdfifo({"cmdfifo": {"before": off, "after": on}}) is None
    assert d3dprobe_run.stale_cmdfifo({"pass": 40}) is None
    assert d3dprobe_run.stale_cmdfifo("not a dict") is None
    a = type("A", (), {"mode": "render", "tests": "", "full": False})()
    assert d3dprobe_run.exit_code(a, {"pass": 40, "fail": 0,
                                      "cmdfifo": {"before": on, "after": on}}) == 1
    assert d3dprobe_run.exit_code(a, {"pass": 40, "fail": 0,
                                      "cmdfifo": {"before": on, "after": off}}) == 0
    # a device whose release the pace gate refused: "after" null - judged by
    # "before" alone, never as a driver without the guard (review round 1)
    held = {"mode": "render", "error": "device not released: pace floor never passed - the mode is"
            " left for the exit hold", "cmdfifo": {"before": on, "after": None}}
    stale = d3dprobe_run.stale_cmdfifo(held)
    assert stale and stale.startswith("STALE COMMAND FIFO (G01)") and "not read after it" in stale
    assert d3dprobe_run.exit_code(a, held) == 1
    held["cmdfifo"]["before"] = off
    assert d3dprobe_run.stale_cmdfifo(held) is None


def test_d3dprobe_run_fails_the_run_end_to_end(monkeypatch, tmp_path, capsys):
    """Through the runner's own main path, against the monitor-safety suite's
    fake agent (nothing connects): the banner, the error and exit 1."""
    from test_vcr_kmd_monitor_safety import _lab
    import argparse
    ns = argparse.Namespace(host="h", port=9898, mode="render", res="800x600", bpp=16, frames=10,
                            full=False, novsync=False, tests="", timeout=180,
                            tool=r"C:\vcr\vcrctl.exe", verbose=False)
    fifo = {"before": {"size0": "1fe", "size1": "0", "on": 1, "owners": 0},
            "after": {"size0": "1fe", "size1": "0", "on": 1, "owners": 0}}
    log = "RESULT " + json.dumps({"mode": "render", "pass": 9, "fail": 31, "cmdfifo": fifo}) + "\n"
    rc, box, res = _lab(monkeypatch, tmp_path / "stale", capsys, "d3dprobe_run", "", log,
                        info={"ok": False}, ns=ns)
    assert rc == 1 and res["stale_cmdfifo"].startswith("STALE COMMAND FIFO (G01)")
    assert res["error"].startswith("STALE COMMAND FIFO (G01) - not a HAL result")
    fifo["after"] = {"size0": "0", "size1": "0", "on": 0, "owners": 0}
    log = "RESULT " + json.dumps({"mode": "render", "pass": 40, "fail": 0, "cmdfifo": fifo}) + "\n"
    rc, box, res = _lab(monkeypatch, tmp_path / "cured", capsys, "d3dprobe_run", "", log,
                        info={"ok": False}, ns=ns)
    assert rc == 0 and "stale_cmdfifo" not in res and "error" not in res
    # a refused release (review round 1): the checks as they stood, then, LAST,
    # why - both with the FIFO read before the run and "after" null. The
    # runner reads the last line: still a stale FIFO, and still not released
    on = {"size0": "1fe", "size1": "0", "on": 1, "owners": 0}
    part = {"mode": "render", "pass": 9, "fail": 31, "cmdfifo": {"before": on, "after": None}}
    last = {"mode": "render", "error": "device not released: pace floor never passed - the mode is"
            " left for the exit hold", "cmdfifo": {"before": on, "after": None}}
    log = "RESULT " + json.dumps(part) + "\nRESULT " + json.dumps(last) + "\n"
    rc, box, res = _lab(monkeypatch, tmp_path / "held", capsys, "d3dprobe_run", "", log,
                        info={"ok": False}, ns=ns)
    assert rc == 1 and "not read after it" in res["stale_cmdfifo"]
    assert res["error"].startswith("STALE COMMAND FIFO (G01) - not a HAL result")
    assert "device not released" in res["error"] and "pace floor never passed" in res["halt"]
    last["cmdfifo"]["before"] = {"size0": "0", "size1": "0", "on": 0, "owners": 0}
    log = "RESULT " + json.dumps(part) + "\nRESULT " + json.dumps(last) + "\n"
    rc, box, res = _lab(monkeypatch, tmp_path / "held_clean", capsys, "d3dprobe_run", "", log,
                        info={"ok": False}, ns=ns)
    assert rc == 1 and "stale_cmdfifo" not in res and "device not released" in res["error"]


# ---- the true source, run on the host -----------------------------------------------------

def _compile_and_run(tmp_path, name, program):
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the G01 guard's true source was NOT run")
    src = tmp_path / f"{name}.c"
    src.write_text(program)
    exe = tmp_path / name
    r = subprocess.run([cc, "-std=c11", "-O0", "-g", "-Wall", "-I", str(INC), str(src), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"{name} did not build:\n{r.stderr}"
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    out = r.stdout + r.stderr
    assert r.returncode == 0 and "PASSED" in out and "FAIL" not in out.replace("RESET_FAILED", ""), out
    return out


MP_FUNCS = (("miniport/vcrmp_map.c", ("static ULONG vcr_proc_alive(", "static const char *proc_gone_why(",
                                      "static VCR_PROC *proc_find(", "static ULONG map_user(",
                                      "VP_STATUS VcrMapGlide(", "ULONG VcrGlideLiveOwners(")),
            ("miniport/vcrmp_hw.c", ("static void fg_read(", "static const char *fg_what(",
                                     "VP_STATUS VcrFifoGuard(", "ULONG VcrFifoGuardKernel(")))

MP_HARNESS = r'''
/* the miniport half of the stale command FIFO guard, from its TRUE source
 * (vcrmp_map.c, vcrmp_hw.c - pasted in below by the test), with chip
 * registers, processes and the log faked */
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include <stdint.h>
#include "vcr_ioctl.h"
#include "vcr_events.h"
#include "vcr_fifoguard.h"

typedef unsigned int ULONG;
typedef void *PVOID;
typedef void *HANDLE;
typedef int NTSTATUS;
typedef long long LONGLONG;
typedef intptr_t LONG_PTR;
typedef uintptr_t ULONG_PTR;
typedef unsigned char UCHAR;
typedef unsigned char BOOLEAN;
typedef char CHAR;
typedef ULONG VP_STATUS;
#define TRUE 1
#define FALSE 0
#define NO_ERROR 0
#define ERROR_NOT_ENOUGH_MEMORY 8
#define VIDEO_MEMORY_SPACE_MEMORY 0x00
#define VIDEO_MEMORY_SPACE_USER_MODE 0x02
#define VIDEO_MEMORY_SPACE_P6CACHE 0x08
/*@CONSTS@*/

typedef union { struct { ULONG LowPart; int HighPart; }; LONGLONG QuadPart; } PHYSICAL_ADDRESS;
typedef PHYSICAL_ADDRESS LARGE_INTEGER;
typedef struct {
    ULONG pid; PVOID eprocess; LONGLONG created; ULONG nva;
    PVOID va[2 + 4 * (VCR_MAX_CHIPS - 1)];
    vcr_glide_map map;
} VCR_PROC;
typedef struct {
    ULONG backend, nchips, sli_chips, d3dsafe;
    ULONG fg_resets, fg_fails, fg_refusals, fg_memo[4];
    VCR_PROC procs[VCR_MAX_PROCS];
    struct { PHYSICAL_ADDRESS mmio_phys, lfb_phys; } chip[VCR_MAX_CHIPS];
    ULONG lfb_len, glide_chips;
} VCR_EXT;

static void VideoPortZeroMemory(void *p, ULONG n) { memset(p, 0, n); }

/* chip registers: a sparse file per chip, every access counted */
typedef struct { ULONG off, val; } REG;
static REG regf[4][32];
static int nreg[4], nreads, nslave_reads, nwrites, sim_idle, sim_reset_clears0;
static char wlog[256];
static ULONG getr(ULONG c, ULONG off)
{ for (int i = 0; i < nreg[c]; i++) if (regf[c][i].off == off) return regf[c][i].val; return 0; }
static void setr(ULONG c, ULONG off, ULONG v)
{ for (int i = 0; i < nreg[c]; i++) if (regf[c][i].off == off) { regf[c][i].val = v; return; }
  regf[c][nreg[c]].off = off; regf[c][nreg[c]++].val = v; }
static ULONG VcrRd(VCR_EXT *x, ULONG chip, ULONG off)
{ if (chip >= x->nchips) return 0xffffffffu; nreads++; nslave_reads += chip > 0;
  if (chip >= x->glide_chips && chip > 0) return 0xffffffffu;   /* an unmapped slave: all ones */
  return getr(chip, off); }
static void VcrWr(VCR_EXT *x, ULONG chip, ULONG off, ULONG v)
{ char t[48]; if (chip >= x->nchips) return; nwrites++; setr(chip, off, v);
  snprintf(t, sizeof t, "W%u:%x=%x;", chip, off, v); strcat(wlog, t); }
static ULONG VcrHwResetEngine(VCR_EXT *x, ULONG chip, const char *why)
{ char t[16]; (void)x; (void)why; snprintf(t, sizeof t, "RESET%u;", chip); strcat(wlog, t); nwrites++;
  if (sim_reset_clears0) setr(chip, VCR_CMD_BASESIZE0, 0);
  return sim_idle; }

/* the log; the last event 406 kept apart (a map logs after it) */
static int last_lv, last_code, n406, n403;
static ULONG last_a, last_b, last_c, last_d, l406_a, l406_b, l406_c, l406_d;
static char last_msg[256];
#define VLOG(lv, code, a, b, c, d, ...) hlog((lv), (code), (ULONG)(a), (ULONG)(b), (ULONG)(c), (ULONG)(d), __VA_ARGS__)
static void hlog(int lv, int code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...)
{ va_list ap; va_start(ap, fmt); vsnprintf(last_msg, sizeof last_msg, fmt, ap); va_end(ap);
  last_lv = lv; last_code = code; last_a = a; last_b = b; last_c = c; last_d = d;
  if (code == VCR_EV_USER_UNMAP) n403++;
  if (code == VCR_EV_GLIDE_GONE) { n406++; l406_a = a; l406_b = b; l406_c = c; l406_d = d; } }

/* processes: a stored EPROCESS that is not one of these objects is a pointer
 * nobody may follow - of() then dereferences NULL and the run dies. signaled
 * = the process object is signaled: the process has terminated */
#define NSIMP 16
typedef struct { ULONG pid; int exists; char obj; LONGLONG ctime; NTSTATUS exit; int refs, signaled; } SIMP;
static SIMP simp[NSIMP];
static int nlookups;
static UCHAR sim_irql;
static NTSTATUS PsLookupProcessByProcessId(HANDLE pid, PVOID *out)
{ nlookups++; for (int i = 0; i < NSIMP; i++) if (simp[i].exists && simp[i].pid == (ULONG)(ULONG_PTR)pid)
  { simp[i].refs++; *out = &simp[i].obj; return 0; } return (NTSTATUS)0xC000000D; }
static SIMP *of(PVOID ep) { for (int i = 0; i < NSIMP; i++) if (ep == &simp[i].obj) return &simp[i]; return NULL; }
static LONGLONG PsGetProcessCreateTimeQuadPart(PVOID ep) { return of(ep)->ctime; }
static NTSTATUS PsGetProcessExitStatus(PVOID ep) { return of(ep)->exit; }
static LONG_PTR ObfDereferenceObject(PVOID ep) { return --of(ep)->refs; }
/* the signal test: a wait that must never wait - a ZERO timeout, kernel mode,
 * not alertable, Executive - on an object the caller holds a reference to
 * (the lookup's); anything else is counted in bad_waits */
static int nwaits, bad_waits;
static NTSTATUS KeWaitForSingleObject(PVOID obj, ULONG reason, CHAR mode, BOOLEAN alertable, LARGE_INTEGER *timeout)
{ SIMP *p = of(obj); nwaits++;
  if (!timeout || timeout->QuadPart != 0 || reason != 0 || mode != 0 || alertable || !p || p->refs < 1)
      bad_waits++;
  return p && p->signaled ? 0 : 0x102; }
static HANDLE PsGetCurrentProcessId(void) { return (HANDLE)(ULONG_PTR)777; }
static UCHAR KeGetCurrentIrql(void) { return sim_irql; }
static char freed_pool;                     /* a stored EPROCESS of a process long gone */

/* the process asking for a Glide map (pid 777), and VideoPortMapMemory: every
 * view handed out counted */
static PVOID cur_ep;
static PVOID PsGetCurrentProcess(void) { return cur_ep; }
static int nmaps;
static VP_STATUS VideoPortMapMemory(VCR_EXT *x, PHYSICAL_ADDRESS pa, ULONG *len, ULONG *inio, PVOID *va)
{ (void)x; (void)pa; (void)len; (void)inio; nmaps++;
  *va = (PVOID)(ULONG_PTR)(0x10000000u + 0x100000u * (ULONG)nmaps); return NO_ERROR; }

/*@FUNCS@*/

static int fails;
#define CHECK(c) do { if (!(c)) { printf("  FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
static VCR_EXT X;
static void world(void)
{ memset(&X, 0, sizeof X); memset(regf, 0, sizeof regf); memset(nreg, 0, sizeof nreg); memset(simp, 0, sizeof simp);
  X.backend = VCR_HW_VOODOO; X.nchips = 1; sim_idle = 1; sim_reset_clears0 = 1; sim_irql = 0;
  nlookups = 0; n406 = 0; n403 = 0; nwaits = 0; nreads = nwrites = nslave_reads = 0; wlog[0] = 0; last_lv = -1; last_msg[0] = 0;
  setr(0, VCR_R_STATUS, 0x1f); }
static void fifo(ULONG bs0, ULONG bs1)
{ setr(0, VCR_CMD_BASESIZE0, bs0); setr(0, VCR_CMD_BASESIZE1, bs1); setr(0, VCR_CMD_READPTRL(0), 0x2f624); }
static vcr_fifo_guard_res call(ULONG op, ULONG where, ULONG rqlen)
{ vcr_fifo_guard_req rq; vcr_fifo_guard_res rs; VP_STATUS st;
  memset(&rq, 0, sizeof rq); rq.size = sizeof rq; rq.op = op; rq.where = where; rq.pid = 100;
  nreads = nwrites = 0; wlog[0] = 0; last_lv = -1; memset(&rs, 0xcc, sizeof rs);
  st = VcrFifoGuard(&X, &rq, rqlen, &rs); CHECK(st == NO_ERROR); CHECK(rs.size == sizeof rs); return rs; }
static void proc(int s, ULONG pid, LONGLONG ct, NTSTATUS ex)
{ simp[s].exists = 1; simp[s].pid = pid; simp[s].ctime = ct; simp[s].exit = ex; }
static void slot(int i, ULONG pid, PVOID ep, LONGLONG ct, ULONG nva)
{ X.procs[i].pid = pid; X.procs[i].eprocess = ep; X.procs[i].created = ct; X.procs[i].nva = nva; }
/* a board to map, and the asking process (pid 777) alive as simp[15] */
static void mapworld(void)
{ X.chip[0].mmio_phys.QuadPart = 0xe0000000; X.chip[0].lfb_phys.QuadPart = 0xd0000000;
  X.lfb_len = 0x1000000; X.glide_chips = 1; proc(15, 777, 7777, VCR_STATUS_PENDING);
  cur_ep = &simp[15].obj; nmaps = 0; }
static int refs_balanced(void)
{ for (int i = 0; i < NSIMP; i++) if (simp[i].refs) return 0; return 1; }

int main(void)
{
    vcr_fifo_guard_res r;
    vcr_glide_map m;
    const ULONG Q = VCR_FG_OP_QUERY, G = VCR_FG_OP_GUARD, RQ = sizeof(vcr_fifo_guard_req);
    char want[64];
    int i;
    ULONG k;

    /* a short request, an unknown op, another backend: not one register */
    world(); fifo(0x1fe, 0);
    r = call(G, VCR_FG_AT_DP2, RQ - 1); CHECK(r.result == VCR_FG_BAD_REQUEST && nreads == 0 && nwrites == 0);
    r = call(2, VCR_FG_AT_DP2, RQ); CHECK(r.result == VCR_FG_BAD_REQUEST && nreads == 0 && nwrites == 0);
    world(); X.backend = VCR_HW_BOCHS; r = call(G, VCR_FG_AT_TOOL, RQ);
    CHECK(r.result == VCR_FG_NOT_VOODOO && nreads == 0 && nwrites == 0);

    /* unarmed: on and ownerless, and still nothing written - a refusal */
    world(); fifo(0x1fe, 0); r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_UNARMED && nwrites == 0 && X.fg_refusals == 1 && r.refusals == 1);
    CHECK(r.fifo[0].basesize == 0x1fe && r.fifo[0].readptr == 0x2f624 && r.basesize_after[0] == 0x1fe);
    /* ... and the mode set's own request cannot arm itself as the operator's */
    world(); fifo(0x1fe, 0); CHECK(VcrFifoGuardKernel(&X, VCR_FG_AT_TOOL) == VCR_FG_UNARMED && nwrites == 0);

    /* armed QUERY over a dead owner's slot: "a GUARD would reset" - nothing
     * written, nothing forgotten, no counter moved, the slot reported dead */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0x1fe); slot(0, 42, &freed_pool, 5, 3);
    r = call(Q, VCR_FG_AT_TOOL, RQ);
    CHECK(r.result == VCR_FG_RESET && nwrites == 0 && X.procs[0].pid == 42 && r.forgotten == 0 && n406 == 0);
    CHECK(X.fg_resets == 0 && X.fg_fails == 0 && X.fg_refusals == 0);
    CHECK(r.nslots == 1 && r.slot[0].pid == 42 && r.slot[0].views == 3 &&
          r.slot[0].verdict == VCR_PROC_GONE_NONE && r.slot[0].forgotten == 0);
    CHECK(strstr(last_msg, "would reset") != NULL);

    /* armed GUARD: cmdFifo0 on only - the engine reset alone, on chip 0 */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0); r = call(G, VCR_FG_AT_MODESET, RQ);
    CHECK(r.result == VCR_FG_RESET && strcmp(wlog, "RESET0;") == 0 && X.fg_resets == 1 && X.fg_fails == 0);
    CHECK(r.basesize_after[0] == 0 && r.basesize_after[1] == 0 && r.fifo[0].basesize == 0x1fe);
    CHECK(last_lv == VCR_LV_WARN && last_code == VCR_EV_FIFO_GUARD);
    /* both on: cmdFifo1 off FIRST, then the reset (d3d-plan note d) */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0x1fe); r = call(G, VCR_FG_AT_DP2, RQ);
    snprintf(want, sizeof want, "W0:%x=0;RESET0;", (unsigned)VCR_CMD_BASESIZE1);
    CHECK(r.result == VCR_FG_RESET && strcmp(wlog, want) == 0);
    /* review round 3: 309's b packs BOTH baseSize words, cmdFifo1 << 16 */
    CHECK(last_code == VCR_EV_FIFO_GUARD && last_b == (0x1feu | 0x1feu << 16) && last_c == 0x2f624);
    /* cmdFifo1 alone on: the same cure - and b says it was cmdFifo1 */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x0fe, 0x100); r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_RESET && strcmp(wlog, want) == 0);
    CHECK(last_code == VCR_EV_FIFO_GUARD && last_b == (0x0feu | 0x100u << 16) && last_d == 0);
    /* ... and a refusal's line packs them the same way */
    world(); fifo(0x0fe, 0x100); r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_UNARMED && last_code == VCR_EV_FIFO_GUARD && last_b == (0x0feu | 0x100u << 16));

    /* resets that do not take: RESET_FAILED twice, then GAVE_UP with nothing
     * written - the operator's TOOL included - until a GUARD finds both off */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0); sim_idle = 0;
    r = call(G, VCR_FG_AT_DP2, RQ); CHECK(r.result == VCR_FG_RESET_FAILED && X.fg_fails == 1 && last_lv == VCR_LV_ERROR);
    fifo(0x1fe, 0); r = call(G, VCR_FG_AT_DP2, RQ); CHECK(r.result == VCR_FG_RESET_FAILED && X.fg_fails == 2);
    fifo(0x1fe, 0); r = call(G, VCR_FG_AT_DP2, RQ); CHECK(r.result == VCR_FG_GAVE_UP && nwrites == 0);
    r = call(G, VCR_FG_AT_TOOL, RQ); CHECK(r.result == VCR_FG_GAVE_UP && nwrites == 0);
    r = call(Q, VCR_FG_AT_TOOL, RQ);                    /* a QUERY that finds one on keeps it */
    CHECK(r.result == VCR_FG_GAVE_UP && X.fg_fails == 2 && r.fails == 2 && nwrites == 0);
    fifo(0, 0); r = call(G, VCR_FG_AT_DP2, RQ); CHECK(r.result == VCR_FG_NOTHING && X.fg_fails == 0 && nwrites == 0);
    /* review round 2: a QUERY that finds both off ends a give-up too - the
     * display DLL's both-off report (vcr_fifo_tell_off) is a QUERY, and its
     * own checks that read both off ask nothing. Before, the count stayed 2
     * and the NEXT stale FIFO - a different Glide close - was refused GAVE_UP */
    fifo(0x1fe, 0); r = call(G, VCR_FG_AT_DP2, RQ); CHECK(r.result == VCR_FG_RESET_FAILED && X.fg_fails == 1);
    fifo(0x1fe, 0); r = call(G, VCR_FG_AT_DP2, RQ); CHECK(r.result == VCR_FG_RESET_FAILED && X.fg_fails == 2);
    fifo(0x1fe, 0); r = call(G, VCR_FG_AT_DP2, RQ); CHECK(r.result == VCR_FG_GAVE_UP && X.fg_fails == 2);
    k = X.fg_resets; fifo(0, 0); r = call(Q, VCR_FG_AT_CLEAR2, RQ);
    CHECK(r.result == VCR_FG_NOTHING && X.fg_fails == 0 && r.fails == 0 && nwrites == 0 && X.fg_resets == k);
    CHECK(last_lv == VCR_LV_WARN && strstr(last_msg, "count ends") && strstr(last_msg, "fails 2 -> 0"));
    r = call(Q, VCR_FG_AT_CLEAR2, RQ);                  /* nothing left to end: a repeat, at TRACE */
    CHECK(r.result == VCR_FG_NOTHING && last_lv == VCR_LV_TRACE && !strstr(last_msg, "count ends"));
    sim_idle = 1; fifo(0x1fe, 0); r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_RESET && strcmp(wlog, "RESET0;") == 0 && X.fg_fails == 0 && X.fg_resets == k + 1);
    /* a reset whose read-back still shows cmdFifo0 on */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0); sim_reset_clears0 = 0;
    r = call(G, VCR_FG_AT_UNMAP, RQ); CHECK(r.result == VCR_FG_RESET_FAILED && r.basesize_after[0] == 0x1fe);

    /* a LIVE owner: OWNED, nothing written, its slot kept, the reference dropped */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0);
    proc(0, 500, 1111, VCR_STATUS_PENDING); slot(0, 500, &simp[0].obj, 1111, 3);
    r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_OWNED && nwrites == 0 && r.owners == 1 && r.owner_pid == 500);
    CHECK(simp[0].refs == 0 && X.procs[0].pid == 500 && r.nslots == 1 && r.slot[0].verdict == VCR_PROC_ALIVE);
    CHECK(last_code == VCR_EV_FIFO_GUARD && last_a == (VCR_FG_AT_DP2 | VCR_FG_OWNED << 8) &&
          last_b == 0x1fe && last_c == 0x2f624 && last_d == 500);

    /* four dead owners - no such process, its pid reused by another object, a
     * zombie, the same object under another create time - and a slot with no
     * view: a GUARD forgets the four (event 406 each), keeps the viewless one,
     * balances every reference, then resets */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0);
    slot(0, 42, &freed_pool, 7, 3);                                         /* no such process */
    proc(1, 600, 2222, VCR_STATUS_PENDING); slot(1, 600, &freed_pool, 2222, 3);  /* pid reused */
    proc(3, 700, 3333, 0); slot(2, 700, &simp[3].obj, 3333, 5);             /* exited: a zombie */
    proc(4, 800, 4444, VCR_STATUS_PENDING); slot(3, 800, &simp[4].obj, 1, 2);  /* other create time */
    proc(5, 900, 5555, VCR_STATUS_PENDING); slot(4, 900, &simp[5].obj, 5555, 0);  /* no view: no owner */
    r = call(G, VCR_FG_AT_UNMAP, RQ);
    CHECK(r.result == VCR_FG_RESET && r.owners == 0 && r.forgotten == 4 && n406 == 4);
    CHECK(X.procs[0].pid == 0 && X.procs[1].pid == 0 && X.procs[2].pid == 0 && X.procs[3].pid == 0);
    CHECK(X.procs[4].pid == 900);
    CHECK(simp[1].refs == 0 && simp[3].refs == 0 && simp[4].refs == 0 && simp[5].refs == 0);
    CHECK(r.nslots == 5 && r.slot[0].verdict == VCR_PROC_GONE_NONE && r.slot[1].verdict == VCR_PROC_GONE_REUSED &&
          r.slot[2].verdict == VCR_PROC_GONE_EXITED && r.slot[3].verdict == VCR_PROC_GONE_REUSED &&
          r.slot[4].views == 0 && r.slot[4].forgotten == 0);
    CHECK(r.slot[0].forgotten && r.slot[1].forgotten && r.slot[2].forgotten && r.slot[3].forgotten);

    /* review round 2: a process that EXITED WITH CODE 259 - STILL_ACTIVE,
     * which IS STATUS_PENDING - is gone too: its object is signaled. A QUERY
     * says so and keeps the slot, a GUARD forgets it (406, verdict EXITED)
     * and resets; the signal test was a zero-timeout wait on the object the
     * lookup referenced. The same process NOT signaled is a live owner */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0);
    proc(0, 610, 6100, VCR_STATUS_PENDING); simp[0].signaled = 1; slot(0, 610, &simp[0].obj, 6100, 3);
    CHECK(VCR_STATUS_PENDING == 259);
    r = call(Q, VCR_FG_AT_TOOL, RQ);
    CHECK(r.result == VCR_FG_RESET && r.owners == 0 && nwrites == 0 && X.procs[0].pid == 610 && n406 == 0);
    CHECK(r.nslots == 1 && r.slot[0].verdict == VCR_PROC_GONE_EXITED && !r.slot[0].forgotten && nwaits == 1);
    r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_RESET && strcmp(wlog, "RESET0;") == 0 && r.forgotten == 1 && X.procs[0].pid == 0);
    CHECK(n406 == 1 && l406_a == 610 && l406_b == 3 && l406_c == VCR_PROC_GONE_EXITED && l406_d == 0);
    CHECK(refs_balanced() && nwaits == 2);
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0);
    proc(0, 610, 6100, VCR_STATUS_PENDING); slot(0, 610, &simp[0].obj, 6100, 3);
    r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_OWNED && nwrites == 0 && r.owners == 1 && r.slot[0].verdict == VCR_PROC_ALIVE);
    CHECK(X.procs[0].pid == 610 && refs_balanced() && nwaits == 1);
    /* signaled with any other exit code: gone, by either test */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0);
    proc(0, 611, 6110, 0); simp[0].signaled = 1; slot(0, 611, &simp[0].obj, 6110, 3);
    r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_RESET && r.forgotten == 1 && l406_c == VCR_PROC_GONE_EXITED && refs_balanced());

    /* a live owner NOT in slot 0 - slot 0 empty, the owner in slot 2: the
     * walk goes on past an empty slot (review round 1: a break there passed) */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0);
    proc(0, 510, 1, VCR_STATUS_PENDING); slot(2, 510, &simp[0].obj, 1, 3);
    r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_OWNED && nwrites == 0 && r.owners == 1 && r.owner_pid == 510);
    CHECK(r.nslots == 1 && r.slot[0].pid == 510 && X.procs[2].pid == 510 && refs_balanced());
    /* a live owner first, three dead ones, a second live owner after them: the
     * walk goes on past a live owner too - the dead are forgotten (406 each),
     * both live ones counted, the first named */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0);
    proc(0, 520, 1, VCR_STATUS_PENDING); slot(0, 520, &simp[0].obj, 1, 3);
    slot(1, 42, &freed_pool, 7, 3);                                         /* no such process */
    proc(1, 600, 2222, VCR_STATUS_PENDING); slot(2, 600, &freed_pool, 2222, 2);  /* pid reused */
    proc(2, 700, 3333, 0); slot(3, 700, &simp[2].obj, 3333, 1);             /* a zombie */
    proc(3, 530, 5, VCR_STATUS_PENDING); slot(4, 530, &simp[3].obj, 5, 2);
    r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_OWNED && nwrites == 0 && r.owners == 2 && r.owner_pid == 520);
    CHECK(n406 == 3 && r.forgotten == 3 && r.nslots == 5 && refs_balanced());
    CHECK(X.procs[0].pid == 520 && X.procs[1].pid == 0 && X.procs[2].pid == 0 && X.procs[3].pid == 0 &&
          X.procs[4].pid == 530);
    /* a DEAD process's slot with no view (its map failed, then it died): no
     * owner; a QUERY reports it and keeps it, a GUARD forgets it (406, d=0)
     * - before review round 1 it sat in the table for good */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0); slot(2, 44, &freed_pool, 9, 0);
    r = call(Q, VCR_FG_AT_TOOL, RQ);
    CHECK(r.result == VCR_FG_RESET && X.procs[2].pid == 44 && n406 == 0 && r.nslots == 1 &&
          r.slot[0].views == 0 && r.slot[0].verdict == VCR_PROC_GONE_NONE && !r.slot[0].forgotten);
    r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_RESET && X.procs[2].pid == 0 && r.forgotten == 1 && r.slot[0].forgotten);
    CHECK(n406 == 1 && l406_a == 44 && l406_b == 0 && l406_c == VCR_PROC_GONE_NONE && l406_d == 0);

    /* proc_find, a FULL slot table of LIVE Glide programs: none is evicted -
     * the guard would then reset under it - and the new map is refused,
     * nothing mapped (review round 1: the old path forgot procs[0] blindly) */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; mapworld();
    for (i = 0; i < VCR_MAX_PROCS; i++) {
        proc(i, 500 + i, 100 + i, VCR_STATUS_PENDING); slot(i, 500 + i, &simp[i].obj, 100 + i, 2);
    }
    memset(&m, 0xcc, sizeof m);
    CHECK(VcrMapGlide(&X, &m) == ERROR_NOT_ENOUGH_MEMORY && m.status == 1 && m.base0 == 0 && m.base1 == 0);
    CHECK(nmaps == 0 && n406 == 0 && last_code == VCR_EV_USER_MAP && last_lv == VCR_LV_ERROR && last_a == 777);
    for (i = 0; i < VCR_MAX_PROCS; i++)
        CHECK(X.procs[i].pid == (ULONG)(500 + i) && X.procs[i].eprocess == &simp[i].obj && X.procs[i].nva == 2);
    CHECK(refs_balanced());
    /* ... so every one of them still owns the FIFO: nothing written */
    fifo(0x1fe, 0); r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_OWNED && r.owners == VCR_MAX_PROCS && nwrites == 0 && refs_balanced());
    /* review round 3: the SAME full table of live programs with the guard
     * UNARMED (Diag\D3DSafe absent): nothing acts on the table, so the map is
     * granted as on origin/master - slot 0 forgotten (event 403), never refused */
    world(); mapworld();
    for (i = 0; i < VCR_MAX_PROCS; i++) {
        proc(i, 500 + i, 100 + i, VCR_STATUS_PENDING); slot(i, 500 + i, &simp[i].obj, 100 + i, 2);
    }
    memset(&m, 0xcc, sizeof m);
    CHECK(VcrMapGlide(&X, &m) == NO_ERROR && m.status == 0 && m.base0 && m.base1 && nmaps == 2);
    CHECK(X.procs[0].pid == 777 && X.procs[0].eprocess == cur_ep && X.procs[0].nva == 2);
    CHECK(n403 == 1 && n406 == 0 && X.procs[1].pid == 501 && X.procs[7].pid == 507 && refs_balanced());
    /* ... and unarmed with a dead slot, that one still goes first, not slot 0 */
    world(); mapworld();
    for (i = 0; i < VCR_MAX_PROCS; i++) {
        proc(i, 500 + i, 100 + i, VCR_STATUS_PENDING); slot(i, 500 + i, &simp[i].obj, 100 + i, 2);
    }
    slot(5, 42, &freed_pool, 7, 3);
    CHECK(VcrMapGlide(&X, &m) == NO_ERROR && X.procs[5].pid == 777 && X.procs[0].pid == 500);
    CHECK(n403 == 0 && n406 == 1 && refs_balanced());
    /* a full table with dead slots: the FIRST dead one - views or none - goes
     * to the new program (406, d=1), the live ones and the later dead one stay */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; mapworld();
    for (i = 0; i < VCR_MAX_PROCS; i++) {
        proc(i, 500 + i, 100 + i, VCR_STATUS_PENDING); slot(i, 500 + i, &simp[i].obj, 100 + i, 2);
    }
    slot(3, 43, &freed_pool, 9, 0);                     /* dead, no view: its map had failed */
    slot(6, 42, &freed_pool, 7, 3);                     /* dead, with views */
    CHECK(VcrMapGlide(&X, &m) == NO_ERROR && m.status == 0 && m.base0 && m.base1 && nmaps == 2);
    CHECK(X.procs[3].pid == 777 && X.procs[3].eprocess == cur_ep && X.procs[3].created == 7777 &&
          X.procs[3].nva == 2 && X.procs[3].map.base0 == m.base0);
    CHECK(n406 == 1 && l406_a == 43 && l406_b == 0 && l406_c == VCR_PROC_GONE_NONE && l406_d == 1);
    CHECK(X.procs[0].pid == 500 && X.procs[6].pid == 42 && X.procs[7].pid == 507 && refs_balanced());
    /* asked again by the same live process: the same answer, no new view */
    CHECK(VcrMapGlide(&X, &m) == NO_ERROR && nmaps == 2 && m.base0 == X.procs[3].map.base0);
    /* ... and a full table whose only dead slot held views: that one */
    world(); mapworld();
    for (i = 0; i < VCR_MAX_PROCS; i++) {
        proc(i, 500 + i, 100 + i, VCR_STATUS_PENDING); slot(i, 500 + i, &simp[i].obj, 100 + i, 2);
    }
    proc(7, 507, 100 + 7, 0);                           /* slot 7's process exited: a zombie */
    CHECK(VcrMapGlide(&X, &m) == NO_ERROR && X.procs[7].pid == 777 && X.procs[0].pid == 500);
    CHECK(n406 == 1 && l406_a == 507 && l406_b == 2 && l406_c == VCR_PROC_GONE_EXITED && l406_d == 1);
    CHECK(refs_balanced());
    /* a free slot: no liveness question at all */
    world(); mapworld(); proc(0, 500, 100, VCR_STATUS_PENDING); slot(0, 500, &simp[0].obj, 100, 2);
    nlookups = 0;
    CHECK(VcrMapGlide(&X, &m) == NO_ERROR && X.procs[1].pid == 777 && nlookups == 0 && n406 == 0);

    /* above PASSIVE_LEVEL nothing is looked up - or waited on: every slot with a view is an owner */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0); slot(0, 42, &freed_pool, 7, 3); sim_irql = 2;
    r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_OWNED && nlookups == 0 && X.procs[0].pid == 42 && nwrites == 0 && r.forgotten == 0);
    CHECK(nwaits == 0);

    /* SLI/AA live: SLI, nothing written; the slaves are read, never written */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; X.nchips = 4; X.glide_chips = 4; X.sli_chips = 4; fifo(0x1fe, 0);
    setr(1, VCR_CMD_BASESIZE0, 0x11); setr(3, VCR_CMD_BASESIZE0, 0x33);
    r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_SLI && nwrites == 0 && r.nchips == 4 && r.sli_chips == 4);
    CHECK(r.slave_basesize[0] == 0x11 && r.slave_basesize[1] == 0 && r.slave_basesize[2] == 0x33);
    CHECK(r.slaves_read == 3 && nslave_reads == 3);
    /* review round 3: slaves the miniport never MAPPED (Diag\Sli=0, a failed
     * placement: glide_chips 1 on a 4-chip board) are not read - an unmapped
     * slave reads all ones, which vcrctl showed as an enabled FIFO */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; X.nchips = 4; X.glide_chips = 1; fifo(0, 0);
    r = call(Q, VCR_FG_AT_TOOL, RQ);
    CHECK(r.result == VCR_FG_NOTHING && r.nchips == 4 && r.slaves_read == 0 && nslave_reads == 0);
    CHECK(r.slave_basesize[0] == 0 && r.slave_basesize[1] == 0 && r.slave_basesize[2] == 0);
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; X.nchips = 4; X.glide_chips = 0; fifo(0, 0);
    r = call(Q, VCR_FG_AT_TOOL, RQ); CHECK(r.slaves_read == 0 && nslave_reads == 0);
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; X.nchips = 2; X.glide_chips = 2; fifo(0, 0);
    setr(1, VCR_CMD_BASESIZE0, 0x1ff); r = call(Q, VCR_FG_AT_TOOL, RQ);
    CHECK(r.slaves_read == 1 && r.slave_basesize[0] == 0x1ff && nslave_reads == 1);
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; X.nchips = 4; X.glide_chips = 4; X.sli_chips = 4; fifo(0x1fe, 0);
    X.sli_chips = 0; r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_RESET && strcmp(wlog, "RESET0;") == 0);      /* chip 0 only */

    /* a dead read: NO_BUS, nothing written, not a refusal */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0xffffffffu, 0); r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_NO_BUS && nwrites == 0 && X.fg_refusals == 0);

    /* the operator's TOOL arms without D3DSafe; the mode set's request with it */
    world(); fifo(0x1fe, 0); r = call(G, VCR_FG_AT_TOOL, RQ); CHECK(r.result == VCR_FG_RESET);
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0);
    CHECK(VcrFifoGuardKernel(&X, VCR_FG_AT_MODESET) == VCR_FG_RESET && (last_a & 0xff) == VCR_FG_AT_MODESET);
    /* review round 2: and it is a GUARD - the cure ran, chip 0 only (a QUERY
     * would answer RESET too, "a GUARD would reset", and write nothing) */
    CHECK(strcmp(wlog, "RESET0;") == 0 && X.fg_resets == 1 && last_lv == VCR_LV_WARN);
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0x1fe);
    CHECK(VcrFifoGuardKernel(&X, VCR_FG_AT_MODESET) == VCR_FG_RESET && strcmp(wlog, want) == 0 && X.fg_resets == 1);
    /* ... and it carries no pid of a Glide program, as asked: the mode set's */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0, 0);
    CHECK(VcrFifoGuardKernel(&X, VCR_FG_AT_MODESET) == VCR_FG_NOTHING && nwrites == 0 && X.fg_resets == 0);

    /* the log: a repeat - or the same answer at another site - drops to TRACE */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0x1fe, 0);
    proc(0, 500, 1111, VCR_STATUS_PENDING); slot(0, 500, &simp[0].obj, 1111, 3);
    r = call(G, VCR_FG_AT_DP2, RQ); CHECK(last_lv == VCR_LV_INFO);
    r = call(G, VCR_FG_AT_DP2, RQ); CHECK(last_lv == VCR_LV_TRACE);
    r = call(G, VCR_FG_AT_CLEAR2, RQ); CHECK(last_lv == VCR_LV_TRACE);
    r = call(G, VCR_FG_AT_TOOL, RQ); CHECK(last_lv == VCR_LV_INFO);         /* the operator's: never */

    /* both off: the normal case - reads only, nothing else */
    world(); X.d3dsafe = VCR_D3DSAFE_FIFO; fifo(0, 0); r = call(G, VCR_FG_AT_DP2, RQ);
    CHECK(r.result == VCR_FG_NOTHING && nwrites == 0 && r.status_before == 0x1f && r.status_after == 0x1f);

    /* every signal test in this run was a test, never a wait */
    CHECK(bad_waits == 0);

    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''


def _mp_program():
    funcs = []
    for rel, sigs in MP_FUNCS:
        src = _read(rel)
        funcs += [f"/* ---- {rel}: {sig.strip('(')} */\n" + _fn(src, sig) for sig in sigs]
    consts = "\n".join(re.search(rf"#define {name}\s+[^\n]+", MPH).group(0)
                       for name in ("VCR_PASSIVE_LEVEL", "VCR_MAX_PROCS", "VCR_STATUS_PENDING",
                                    "VCR_STATUS_SUCCESS", "VCR_WAIT_EXECUTIVE", "VCR_KERNEL_MODE"))
    consts += "\n" + re.search(r"#define NT_CURRENT_PROCESS\s+[^\n]+", MAP).group(0)
    return MP_HARNESS.replace("/*@CONSTS@*/", consts).replace("/*@FUNCS@*/", "\n".join(funcs))


def test_the_miniport_half_runs_on_the_host(tmp_path):
    out = _compile_and_run(tmp_path, "fg_miniport", _mp_program())
    assert "PASSED: 0 failure(s)" in out


DD_FUNCS = ("static void give_up(", "static ULONG fifo_free_when_empty(", "static void fifo_quiesce(",
            "void VcrDdEngineWasReset(", "static const char *fg_where(", "const char *VcrDdFifoAnswer(",
            "static void fg_log(", "static int fg_ask(", "static void fg_tell_off(",
            "ULONG VcrDdFifoGuard(", "ULONG VcrDdFifoEscape(")

DD_HARNESS = r'''
/* the display DLL half of the stale command FIFO guard, from its TRUE source
 * (vcrdd_2d.c - pasted in below by the test), with the registers, the
 * miniport's IOCTL and the log faked */
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include <stdint.h>
#include "vcr_ioctl.h"
#include "vcr_events.h"
#include "vcr_fifoguard.h"
#include "vcr_fifocredit.h"
#include "vcr_cmdfifo.h"

typedef unsigned int ULONG;
typedef unsigned int DWORD;
typedef void *PVOID;
typedef void *HANDLE;
typedef unsigned char *PUCHAR;
typedef uintptr_t ULONG_PTR;
/*@CONSTS@*/

/* cr: the Direct3D FIFO credit (D3DFastSetup bit 1, G48, 2026-12-07) - give_up
 * and VcrDdEngineWasReset drop it; stores only, no register traffic */
typedef struct VCR_PDEV {
    HANDLE hDriver;
    PUCHAR pjRegs;
    ULONG  exclusive_pid;
    ULONG  g2d_ok, g2d_busy, g2d_fifo_full, g2d_ops;
    ULONG  fog_valid;
    ULONG  fifo_guard, fifo_recoveries, fg_bs, fg_owner, fg_logged[16], fg_tell;
    vcr_credit cr;
    vcr_cf cf;      /* the Direct3D command FIFO (D3DCmdFifo, G47, 2026-12-22) */
} VCR_PDEV;
ULONG g_vcr_eng_resets;
ULONG VcrDdFifoGuard(VCR_PDEV *pd, ULONG where);

/* chip 0's registers: both baseSize words, and the status - scripted: the
 * st_seq reads in order, then reg_status for good. Every read counted, the
 * status reads (nst) apart */
static ULONG reg_status, reg_bs0, reg_bs1, st_seq[128];
static int nreads, nst, st_len, st_pos;
static unsigned char regs_window[16];
static void script(const ULONG *seq, int n)
{ memcpy(st_seq, seq, (size_t)n * sizeof *seq); st_len = n; st_pos = 0; }
static ULONG rd(VCR_PDEV *pd, ULONG off)
{ (void)pd; nreads++;
  if (off == VCR_CMD_BASESIZE(0)) return reg_bs0;
  if (off == VCR_CMD_BASESIZE(1)) return reg_bs1;
  if (off != 0) return 0;
  nst++;
  return st_pos < st_len ? st_seq[st_pos++] : reg_status; }

/* the log; the HAL's "skipped" line (514/4) counted apart */
static int nlogs, last_lv, last_code, n514_4;
static ULONG last_a, last_b, last_c, last_d;
static void VcrDd(ULONG lv, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...)
{ char m[512]; va_list ap; va_start(ap, fmt); vsnprintf(m, sizeof m, fmt, ap); va_end(ap);
  nlogs++; last_lv = (int)lv; last_code = (int)code; last_a = a; last_b = b; last_c = c; last_d = d;
  if (code == VCR_EV_DD_ENGINE && a == VCR_DDE_FG_SKIPPED) n514_4++; }

/* the miniport, as IOCTL_VCR_FIFO_GUARD answers: what each op says, and every
 * request kept, with how many scripted status reads had been made by then
 * (asked_st). mp_fail = n: the n-th request and every later one fail;
 * mp_short: a whole answer written, a SHORT byte count returned. mp_fails is
 * the miniport's failed-reset count, in every answer; a QUERY that finds
 * both FIFOs off ends it (vcr_fifo_fails_next). mp_real: the miniport's own
 * rules - vcr_fifo_guard on these registers, a cure that clears them when
 * mp_cure_ok, vcr_fifo_after_reset, vcr_fifo_fails_next */
static int nioctl, mp_fail, mp_short, mp_real, mp_cure_ok;
static ULONG mp_query, mp_guard, mp_owner, mp_fails;
static vcr_fifo_guard_req asked[8];
static int asked_st[8];
static DWORD VcrIoctl(HANDLE h, DWORD code, PVOID in, DWORD cin, PVOID out, DWORD cout, DWORD *got)
{ vcr_fifo_guard_res *rs = (vcr_fifo_guard_res *)out; vcr_fifo_guard_req rq; ULONG r, ran = 0;
  (void)h; memset(&rq, 0, sizeof rq);
  if (code != IOCTL_VCR_FIFO_GUARD) return 87;
  if (in) memcpy(&rq, in, cin < sizeof rq ? cin : sizeof rq);
  if (nioctl < 8) { asked[nioctl] = rq; asked_st[nioctl] = st_pos; }
  nioctl++;
  if (mp_fail && nioctl >= mp_fail) return 31;
  memset(rs, 0, cout);
  rs->size = sizeof *rs;
  rs->fifo[0].basesize = reg_bs0;
  rs->fifo[1].basesize = reg_bs1;
  if (cin < sizeof rq || rq.op > VCR_FG_OP_GUARD) {
      r = VCR_FG_BAD_REQUEST;
  } else if (mp_real) {
      r = vcr_fifo_guard(1, reg_bs0, reg_bs1, 0, 0, mp_fails);
      if (rq.op == VCR_FG_OP_GUARD && r == VCR_FG_RESET) {
          ran = 1;
          if (mp_cure_ok)
              reg_bs0 = reg_bs1 = 0;
          r = vcr_fifo_after_reset(reg_bs0, reg_bs1, (unsigned)mp_cure_ok);
      }
      mp_fails = vcr_fifo_fails_next(mp_fails, r, ran);
  } else if (rq.op == VCR_FG_OP_QUERY && !vcr_fifo_on(reg_bs0) && !vcr_fifo_on(reg_bs1)) {
      r = VCR_FG_NOTHING;
      mp_fails = 0;
  } else {
      r = rq.op == VCR_FG_OP_GUARD ? mp_guard : mp_query;
  }
  rs->result = r;
  rs->owner_pid = mp_owner;
  rs->fails = mp_fails;
  if (got) *got = mp_short ? sizeof *rs - 4 : sizeof *rs;
  return 0; }
static ULONG cur_pid;
static HANDLE EngGetCurrentProcessId(void) { return (HANDLE)(ULONG_PTR)cur_pid; }

/*@FUNCS@*/

/* the Direct3D HAL's per-call check - vcrdd_d3d.c fifo_blocked, TRUE source,
 * on its TRUE types (vcrdd_3d.h, vcr_d3dctx, dp2walk) */
typedef unsigned char UCHAR;
typedef void *PDD_DIRECTDRAW_LOCAL;
typedef void *PDD_SURFACE_LOCAL;
/*@D3DTYPES@*/
static vcr_d3dctx g_ctx[MAX_CTX];
/*@D3D@*/

static int fails;
#define CHECK(c) do { if (!(c)) { printf("  FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
static VCR_PDEV P;
static void world(ULONG armed, ULONG bs0, ULONG bs1)
{ memset(&P, 0, sizeof P); P.pjRegs = regs_window; P.fifo_guard = armed; P.g2d_ok = 1; P.g2d_fifo_full = 31;
  P.fog_valid = 1; P.g2d_busy = 1; reg_status = 0x1f; reg_bs0 = bs0; reg_bs1 = bs1;
  nreads = 0; nst = 0; st_len = st_pos = 0; nioctl = 0; mp_fail = 0; mp_short = 0; mp_real = 0; mp_cure_ok = 1;
  mp_query = mp_guard = VCR_FG_RESET; mp_owner = 0; mp_fails = 0; cur_pid = 100;
  nlogs = 0; last_lv = -1; n514_4 = 0; g_vcr_eng_resets = 0; memset(asked, 0, sizeof asked);
  memset(asked_st, 0xff, sizeof asked_st);
  memset(g_ctx, 0, sizeof g_ctx); g_ctx[0].pd = g_ctx[1].pd = &P; }
/* a DrawPrimitives2 / Clear2 call begins: its walk is zeroed (as DP2 and Clear2 do) */
static dp2walk W;
static dp2walk *walk(int ctx) { memset(&W, 0, sizeof W); W.c = &g_ctx[ctx]; return &W; }

static const ULONG SITES[] = { VCR_FG_AT_UNMAP, VCR_FG_AT_MODESET, VCR_FG_AT_CONTEXT, VCR_FG_AT_DP2,
                               VCR_FG_AT_STALL, VCR_FG_AT_CLEAR2, VCR_FG_AT_SETRT };

int main(void)
{
    vcr_fifo_guard_req rq;
    vcr_fifo_guard_res rs;
    ULONG i, n, k;

    /* OFF MEANS OFF: a stale FIFO on, and at every site not one register read,
     * no IOCTL, no log - the proven driver's traffic */
    for (i = 0; i < sizeof SITES / sizeof SITES[0]; i++) {
        world(0, 0x1fe, 0x1fe);
        CHECK(VcrDdFifoGuard(&P, SITES[i]) == VCR_FG_NOTHING);
        CHECK(nreads == 0 && nioctl == 0 && nlogs == 0 && P.fog_valid == 1 && g_vcr_eng_resets == 0);
        /* ... and a PDEV marked to tell the miniport (fg_tell): still nothing */
        world(0, 0, 0); P.fg_tell = 1;
        CHECK(VcrDdFifoGuard(&P, SITES[i]) == VCR_FG_NOTHING && nreads == 0 && nioctl == 0 && nlogs == 0);
    }
    /* and the 2D give-up is today's: engine off, nothing read, nothing asked */
    world(0, 0x1fe, 0); give_up(&P, 2, 0xa1f);
    CHECK(P.g2d_ok == 0 && nreads == 0 && nioctl == 0 && P.fifo_recoveries == 0);
    /* no register window: nothing either */
    world(1, 0x1fe, 0); P.pjRegs = NULL;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NOTHING && nreads == 0 && nioctl == 0);

    /* armed, both off - the normal case: two reads, nothing else */
    world(1, 0, 0);
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NOTHING && nreads == 2 && nioctl == 0 && nlogs == 0);
    /* the Direct3D command FIFO armed (Diag\\D3DCmdFifo, G47): cmdFifo0 on
     * is OURS - the guard answers NOTHING before its first read, at every
     * site, however the FIFO reads, and never asks or resets */
    { static const ULONG SITES2[] = { VCR_FG_AT_DP2, VCR_FG_AT_CLEAR2, VCR_FG_AT_CONTEXT,
                                      VCR_FG_AT_STALL, VCR_FG_AT_UNMAP };
      int i;
      for (i = 0; i < (int)(sizeof SITES2 / sizeof SITES2[0]); i++) {
          world(1, 0x1fe, 0); P.cf.armed = 1; P.exclusive_pid = 0;
          CHECK(VcrDdFifoGuard(&P, SITES2[i]) == VCR_FG_NOTHING && nreads == 0 && nioctl == 0 &&
                nlogs == 0 && g_vcr_eng_resets == 0);
      } }
    /* a dead read is not an enabled FIFO: nothing asked */
    world(1, 0xffffffffu, 0);
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NO_BUS && nioctl == 0);

    /* a Glide program holds the board: OWNED with no IOCTL - except at that
     * program's OWN unmap, which asks: QUERY, then GUARD, then forgets */
    world(1, 0x1fe, 0); P.exclusive_pid = 555;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_OWNED && nioctl == 0 && P.fg_owner == 555);
    CHECK(nlogs == 1 && last_code == VCR_EV_DD_ENGINE && last_a == 2 && last_b == (VCR_FG_AT_DP2 | VCR_FG_OWNED << 8));
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_OWNED && nlogs == 1);  /* once per site and answer */
    /* review round 3: 514/2's c is the PACKED pair (cmdFifo0 | cmdFifo1 << 16)
     * and d the owner pid - two different words, so a dropped shift or c and
     * d swapped both fail */
    { ULONG keep = cur_pid; world(1, 0x1fe, 0x100); P.exclusive_pid = 555;
      CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_OWNED && nioctl == 0 && nlogs == 1);
      CHECK(last_code == VCR_EV_DD_ENGINE && last_a == 2 && last_b == (VCR_FG_AT_DP2 | VCR_FG_OWNED << 8));
      CHECK(last_c == (0x1feu | 0x100u << 16) && last_d == 555);
      world(1, 0x1fe, 0); P.exclusive_pid = 555; cur_pid = keep;
      CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_OWNED && nlogs == 1); }
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_UNMAP) == VCR_FG_OWNED && nioctl == 0);  /* another process's unmap */
    cur_pid = 555;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_UNMAP) == VCR_FG_RESET);
    CHECK(nioctl == 2 && asked[0].op == VCR_FG_OP_QUERY && asked[1].op == VCR_FG_OP_GUARD);
    CHECK(asked[0].where == VCR_FG_AT_UNMAP && asked[0].pid == 555 && asked[0].excl_pid == 555);
    CHECK(P.fog_valid == 0 && P.g2d_busy == 0 && g_vcr_eng_resets == 1);

    /* the miniport's QUERY says a live mapping owns it: no GUARD, no quiesce, no reset */
    world(1, 0x1fe, 0); mp_query = VCR_FG_OWNED; mp_owner = 600;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_CLEAR2) == VCR_FG_OWNED);
    CHECK(nioctl == 1 && nreads == 2 && P.fg_owner == 600 && P.fog_valid == 1 && g_vcr_eng_resets == 0);
    /* ownerless: the QUERY's RESET is followed by our own drain, then the GUARD */
    world(1, 0x1fe, 0x1fe); reg_status = 0x1f;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET && nioctl == 2 && nreads > 2);
    CHECK(g_vcr_eng_resets == 1 && P.fog_valid == 0 && P.fg_bs == (0x1feu | 0x1feu << 16));
    /* cmdFifo1 ALONE on (cmdFifo0 parked off, 0x0fe): the decision counts it,
     * at a DP2 and at the owner's own unmap, and fg_bs carries both words
     * (review round 1) */
    world(1, 0x0fe, 0x100);
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET && nioctl == 2);
    CHECK(asked[0].op == VCR_FG_OP_QUERY && asked[1].op == VCR_FG_OP_GUARD && g_vcr_eng_resets == 1);
    CHECK(P.fg_bs == (0x0feu | 0x100u << 16));
    world(1, 0x0fe, 0x100); P.exclusive_pid = 555; cur_pid = 555;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_UNMAP) == VCR_FG_RESET && nioctl == 2);
    CHECK(asked[0].where == VCR_FG_AT_UNMAP && asked[1].op == VCR_FG_OP_GUARD && g_vcr_eng_resets == 1);
    CHECK(P.fg_bs == (0x0feu | 0x100u << 16));
    /* ... and an all-ones cmdFifo1 is a dead bus, not an enabled FIFO */
    world(1, 0, 0xffffffffu);
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NO_BUS && nioctl == 0);
    /* at a 2D stall that wait has just run out: no drain before the GUARD */
    world(1, 0x1fe, 0); n = 0;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_STALL) == VCR_FG_RESET && nioctl == 2);
    n = nreads;
    CHECK(n == 2 + 64);                         /* the two baseSize reads + the free count relearnt */
    /* a reset that ran and failed still forgets what the PDEV knew, but
     * learns no free count off a chip that did not go idle */
    world(1, 0x1fe, 0); mp_guard = VCR_FG_RESET_FAILED; P.g2d_fifo_full = 7; reg_status = 0x1f;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET_FAILED && P.fog_valid == 0 && g_vcr_eng_resets == 1);
    CHECK(P.g2d_fifo_full == 7);
    /* no answer from the miniport with a FIFO on is a blocking answer, logged once */
    world(1, 0x1fe, 0); mp_fail = 1;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET_FAILED && nlogs == 1 && P.fg_logged[0]);
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_CLEAR2) == VCR_FG_RESET_FAILED && nlogs == 1 && g_vcr_eng_resets == 0);
    CHECK(vcr_fifo_blocked(VCR_FG_RESET_FAILED) && vcr_fifo_blocked(VCR_FG_OWNED) && !vcr_fifo_blocked(VCR_FG_RESET));
    CHECK(P.fg_tell == 1);              /* what the miniport counts is unknown: tell it later */
    CHECK(last_lv == VCR_LV_ERROR && last_b == (VCR_FG_AT_DP2 | VCR_FG_RESET_FAILED << 8));
    /* the QUERY answered, the GUARD did not: the same, and no reset noted */
    world(1, 0x1fe, 0); mp_fail = 2;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET_FAILED && nioctl == 2 && nlogs == 1);
    CHECK(asked[1].op == VCR_FG_OP_GUARD && P.fg_tell == 1 && g_vcr_eng_resets == 0 && P.fog_valid == 1);

    /* ---- review round 2: an answer SHORTER than a vcr_fifo_guard_res is no
     * answer - with a FIFO on a blocking one, logged once, never acted on.
     * (The miniport always sends the whole one: info = sizeof, pinned.) */
    world(1, 0x1fe, 0); mp_short = 1;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET_FAILED && nioctl == 1 && nlogs == 1 && P.fg_logged[0]);
    CHECK(asked[0].op == VCR_FG_OP_QUERY && g_vcr_eng_resets == 0 && P.fog_valid == 1 && P.fg_tell == 1);
    CHECK(last_lv == VCR_LV_ERROR && last_b == (VCR_FG_AT_DP2 | VCR_FG_RESET_FAILED << 8));
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_CLEAR2) == VCR_FG_RESET_FAILED && nioctl == 2 && nlogs == 1);
    world(1, 0x1fe, 0); mp_short = 1;
    CHECK(fifo_blocked(walk(0), VCR_FG_AT_DP2) == 1 && n514_4 == 1 && g_ctx[0].fifo_skipped == 1);
    CHECK(W.fifo_skip == 1 && g_vcr_eng_resets == 0);

    /* ---- review round 2: the drain before a GUARD, on a scripted status ----
     * FBI busy, TMU busy, 2D busy, then the PCI FIFO one short of full, then
     * quiet: at every site but a 2D stall the QUERY goes before any status
     * read and the GUARD only once all five have been read; the relearn after
     * the reset is 64 more. At a 2D stall the wait has just run out: no drain,
     * the GUARD at once */
    {
        static const ULONG BUSY[] = { 0x9f, 0x11f, 0x41f, 0x1e, 0x1f };
        static const ULONG AT[] = { VCR_FG_AT_DP2, VCR_FG_AT_UNMAP, VCR_FG_AT_CONTEXT, VCR_FG_AT_CLEAR2,
                                    VCR_FG_AT_SETRT };
        for (i = 0; i < sizeof AT / sizeof AT[0]; i++) {
            world(1, 0x1fe, 0); script(BUSY, 5);
            if (AT[i] == VCR_FG_AT_UNMAP)
                P.exclusive_pid = cur_pid = 555;    /* the owner's own unmap */
            CHECK(VcrDdFifoGuard(&P, AT[i]) == VCR_FG_RESET && nioctl == 2);
            CHECK(asked[0].op == VCR_FG_OP_QUERY && asked[0].where == AT[i] && asked_st[0] == 0);
            CHECK(asked[1].op == VCR_FG_OP_GUARD && asked_st[1] == 5);
            CHECK(nst == 5 + 64 && P.g2d_fifo_full == 31 && g_vcr_eng_resets == 1);
        }
        world(1, 0x1fe, 0); script(BUSY, 5);
        CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_STALL) == VCR_FG_RESET && nioctl == 2);
        CHECK(asked_st[0] == 0 && asked_st[1] == 0 && nst == 64);
        /* the miniport's QUERY refuses (a live mapping): no drain at all */
        world(1, 0x1fe, 0); script(BUSY, 5); mp_query = VCR_FG_OWNED;
        CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_OWNED && nioctl == 1 && nst == 0);
        /* the operator's GUARD drains as well; a QUERY reads no status at all */
        world(0, 0x1fe, 0); script(BUSY, 5);
        memset(&rq, 0, sizeof rq); rq.size = sizeof rq; rq.op = VCR_FG_OP_GUARD;
        CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs && nioctl == 1);
        CHECK(asked[0].op == VCR_FG_OP_GUARD && asked_st[0] == 5 && nst == 5 + 64 && g_vcr_eng_resets == 1);
        world(0, 0x1fe, 0); script(BUSY, 5); rq.op = VCR_FG_OP_QUERY;
        CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs && nioctl == 1 && nst == 0);
        /* ... and a GUARD turned QUERY (a Glide program holds the board): none */
        world(0, 0x1fe, 0); script(BUSY, 5); P.exclusive_pid = 555; rq.op = VCR_FG_OP_GUARD;
        CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs && nioctl == 1 && nst == 0);
    }
    /* the relearn alone: the MOST of 64 status reads - not the last, not the
     * first - and 64 reads of 0 keep the count the PDEV had; not idle, nothing read */
    {
        ULONG mix[64];
        for (i = 0; i < 64; i++)
            mix[i] = 0x203;                     /* busy, 3 free */
        mix[10] = 0x1c;                         /* 28: the most */
        mix[63] = 0x05;                         /* the last read: 5 */
        world(1, 0, 0); P.g2d_fifo_full = 7; script(mix, 64);
        VcrDdEngineWasReset(&P, 1);
        CHECK(nst == 64 && st_pos == 64 && P.g2d_fifo_full == 28);
        CHECK(P.fog_valid == 0 && P.g2d_busy == 0 && g_vcr_eng_resets == 1);
        world(1, 0, 0); P.g2d_fifo_full = 7; reg_status = 0x200;   /* busy, 0 free, every read */
        VcrDdEngineWasReset(&P, 1);
        CHECK(nst == 64 && P.g2d_fifo_full == 7 && g_vcr_eng_resets == 1);
        world(1, 0, 0); P.g2d_fifo_full = 7;
        VcrDdEngineWasReset(&P, 0);
        CHECK(nst == 0 && P.g2d_fifo_full == 7 && P.fog_valid == 0 && g_vcr_eng_resets == 1);
    }

    /* ---- review round 2: telling the miniport a give-up is over ----
     * a PDEV marked fg_tell that reads both off makes ONE QUERY at that site,
     * with the pids - reads only, no status read - and an answer with no
     * count left ends the telling; unmarked, nothing is asked */
    world(1, 0, 0); P.fg_tell = 1; P.exclusive_pid = 555;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_CLEAR2) == VCR_FG_NOTHING && nioctl == 1 && nreads == 2 && nst == 0);
    CHECK(asked[0].op == VCR_FG_OP_QUERY && asked[0].where == VCR_FG_AT_CLEAR2 && asked[0].size == sizeof rq);
    CHECK(asked[0].pid == 100 && asked[0].excl_pid == 555);
    CHECK(P.fg_tell == 0 && nlogs == 0 && g_vcr_eng_resets == 0 && P.fog_valid == 1);
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NOTHING && nioctl == 1 && nreads == 4);
    /* every answer carries the count: one that still holds it marks the PDEV */
    world(1, 0x1fe, 0); mp_query = VCR_FG_GAVE_UP; mp_fails = 2;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_GAVE_UP && nioctl == 1 && P.fg_tell == 1);
    reg_bs0 = 0;                                /* the FIFO goes off: a Glide program closed again */
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NOTHING && nioctl == 2 && asked[1].op == VCR_FG_OP_QUERY);
    CHECK(mp_fails == 0 && P.fg_tell == 0);
    world(1, 0x1fe, 0); mp_guard = VCR_FG_RESET_FAILED; mp_fails = 1;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET_FAILED && P.fg_tell == 1);
    world(1, 0x1fe, 0); P.fg_tell = 1;          /* a reset that worked: count 0, nothing to tell */
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET && P.fg_tell == 0);
    /* a tell nobody answers: logged once (both off - nothing blocked), and the
     * telling ends - never an IOCTL per call */
    world(1, 0, 0); P.fg_tell = 1; mp_fail = 1;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NOTHING && nioctl == 1 && P.fg_tell == 0);
    CHECK(nlogs == 1 && P.fg_logged[0] && last_lv == VCR_LV_ERROR &&
          last_b == (VCR_FG_AT_DP2 | VCR_FG_NOTHING << 8));
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NOTHING && nioctl == 1 && nlogs == 1);
    /* a dead read is not "both off": nothing told */
    world(1, 0xffffffffu, 0); P.fg_tell = 1;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NO_BUS && nioctl == 0 && P.fg_tell == 1);
    /* END TO END on the miniport's own rules: two resets that fail, a
     * give-up, the FIFO off - this PDEV's both-off check tells - then a NEW
     * stale FIFO is reset. Before review round 2 the give-up outlived the
     * FIFO it was about and refused the new one GAVE_UP */
    world(1, 0x1fe, 0); mp_real = 1; mp_cure_ok = 0;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET_FAILED && mp_fails == 1 && P.fg_tell == 1);
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET_FAILED && mp_fails == 2 && g_vcr_eng_resets == 2);
    n = nioctl;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_GAVE_UP && nioctl == n + 1 && mp_fails == 2);
    CHECK(P.fg_tell == 1 && g_vcr_eng_resets == 2);
    reg_bs0 = 0; n = nioctl;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_CLEAR2) == VCR_FG_NOTHING && nioctl == n + 1);
    CHECK(mp_fails == 0 && P.fg_tell == 0);
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NOTHING && nioctl == n + 1);
    reg_bs0 = 0x1fe; mp_cure_ok = 1;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_RESET && reg_bs0 == 0 && mp_fails == 0);
    CHECK(P.fg_tell == 0 && g_vcr_eng_resets == 3);
    /* ... a mode set's own GUARD may give up where this PDEV cannot see it:
     * DrvAssertMode(TRUE) marks the PDEV (pinned), and the mark alone tells */
    world(1, 0x1fe, 0); mp_real = 1; mp_fails = 2;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_GAVE_UP);
    reg_bs0 = 0; P.fg_tell = 1; n = nioctl;
    CHECK(VcrDdFifoGuard(&P, VCR_FG_AT_DP2) == VCR_FG_NOTHING && nioctl == n + 1 && mp_fails == 0);

    /* the 2D stall: a command-stream stall the guard cures keeps the engine,
     * three times per PDEV; the fourth - or one the guard refuses, or a stall
     * that is not the command stream's - is today's give-up */
    world(1, 0x1fe, 0);
    for (i = 0; i < 3; i++) {
        nioctl = 0; give_up(&P, 2, 0xa1f);
        CHECK(P.g2d_ok == 1 && P.fifo_recoveries == i + 1 && nioctl == 2);
    }
    nioctl = 0; give_up(&P, 2, 0xa1f); CHECK(P.g2d_ok == 0 && nioctl == 0);
    world(1, 0x1fe, 0); give_up(&P, 1, 0x21f); CHECK(P.g2d_ok == 0 && nioctl == 0);   /* busy, not CMD */
    world(1, 0x1fe, 0); mp_query = VCR_FG_OWNED; give_up(&P, 2, 0xa1f);
    CHECK(P.g2d_ok == 0 && P.fifo_recoveries == 0);
    /* a command-stream stall while a Glide program holds the board - the one
     * path from the display reset (DrvAssertMode's 2D) to the guard: OWNED
     * before any IOCTL, nothing reset under the game, today's give-up */
    world(1, 0x1fe, 0); P.exclusive_pid = 555; give_up(&P, 2, 0xa1f);
    CHECK(nioctl == 0 && nreads == 2 && P.g2d_ok == 0 && P.fifo_recoveries == 0);
    CHECK(g_vcr_eng_resets == 0 && P.fog_valid == 1 && P.fg_owner == 555);

    /* ---- the HAL's check, once per call (review round 1) ----
     * unarmed: answers 0 before anything - no read, no IOCTL, no log, and the
     * walk is not even marked checked */
    world(0, 0x1fe, 0x1fe);
    CHECK(fifo_blocked(walk(0), VCR_FG_AT_DP2) == 0 && fifo_blocked(&W, VCR_FG_AT_SETRT) == 0);
    CHECK(nreads == 0 && nioctl == 0 && nlogs == 0 && !W.fifo_checked && !W.fifo_skip);
    CHECK(g_ctx[0].fifo_skipped == 0 && g_ctx[0].fifo_logged == 0);
    /* armed: every answer the guard can give - RESET and RESET_FAILED as a
     * GUARD's (a reset ran), the rest as the QUERY's - the call is skipped
     * for exactly OWNED, SLI, RESET_FAILED, GAVE_UP and NO_BUS; NOTHING,
     * RESET, UNARMED, BAD_REQUEST and NOT_VOODOO draw as today. One
     * VcrDdFifoGuard per call: a later decision in it (SETRENDERTARGET)
     * reads and asks nothing new */
    {
        static const ULONG V[] = { VCR_FG_NOTHING, VCR_FG_RESET, VCR_FG_OWNED, VCR_FG_SLI, VCR_FG_UNARMED,
                                   VCR_FG_RESET_FAILED, VCR_FG_GAVE_UP, VCR_FG_NO_BUS, VCR_FG_BAD_REQUEST,
                                   VCR_FG_NOT_VOODOO };
        int nskip = 0;
        for (i = 0; i < sizeof V / sizeof V[0]; i++) {
            int skip = V[i] == VCR_FG_OWNED || V[i] == VCR_FG_SLI || V[i] == VCR_FG_RESET_FAILED ||
                       V[i] == VCR_FG_GAVE_UP || V[i] == VCR_FG_NO_BUS;
            int ran = V[i] == VCR_FG_RESET || V[i] == VCR_FG_RESET_FAILED;
            nskip += skip;
            world(1, 0x1fe, 0);
            if (ran)
                mp_guard = V[i];
            else
                mp_query = V[i];
            CHECK(fifo_blocked(walk(0), VCR_FG_AT_DP2) == skip);
            CHECK(W.fifo_checked == 1 && W.fifo_skip == skip && g_ctx[0].fifo_skipped == (ULONG)skip);
            CHECK(n514_4 == skip && nioctl == (ran ? 2 : 1) && g_vcr_eng_resets == (ULONG)ran);
            CHECK(vcr_fifo_blocked(V[i]) == (unsigned)skip);
            n = nioctl; k = nreads;
            CHECK(fifo_blocked(&W, VCR_FG_AT_SETRT) == skip && fifo_blocked(&W, VCR_FG_AT_SETRT) == skip);
            CHECK(nioctl == n && nreads == k && g_ctx[0].fifo_skipped == (ULONG)skip && n514_4 == skip);
        }
        CHECK(nskip == 5);
    }
    /* no answer from the miniport, a local dead read: both skip */
    world(1, 0x1fe, 0); mp_fail = 1;
    CHECK(fifo_blocked(walk(0), VCR_FG_AT_CLEAR2) == 1 && n514_4 == 1);
    world(1, 0xffffffffu, 0);
    CHECK(fifo_blocked(walk(0), VCR_FG_AT_DP2) == 1 && nioctl == 0 && n514_4 == 1);
    /* 514/4 once per CONTEXT: a context's every skipped call is counted and
     * only its first logged; another context logs its own, numbered */
    world(1, 0x1fe, 0); mp_query = VCR_FG_OWNED; mp_owner = 600;
    CHECK(fifo_blocked(walk(0), VCR_FG_AT_DP2) == 1 && n514_4 == 1);
    CHECK(last_a == VCR_DDE_FG_SKIPPED && last_b == VCR_FG_AT_DP2 && last_c == VCR_FG_OWNED && last_d == 1);
    CHECK(fifo_blocked(walk(0), VCR_FG_AT_CLEAR2) == 1 && n514_4 == 1 && g_ctx[0].fifo_skipped == 2);
    CHECK(fifo_blocked(walk(1), VCR_FG_AT_SETRT) == 1 && n514_4 == 2 && g_ctx[1].fifo_skipped == 1);
    CHECK(last_a == VCR_DDE_FG_SKIPPED && last_b == VCR_FG_AT_SETRT && last_c == VCR_FG_OWNED && last_d == 2);
    CHECK(g_ctx[0].fifo_skipped == 2 && g_ctx[0].fifo_logged == 1 && g_ctx[1].fifo_logged == 1);

    /* VCR_ESC_FIFO: every request is the operator's (TOOL), with the pids */
    world(0, 0x1fe, 0); memset(&rq, 0, sizeof rq); rq.size = sizeof rq; rq.op = VCR_FG_OP_QUERY;
    rq.where = VCR_FG_AT_DP2;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs);
    CHECK(asked[0].where == VCR_FG_AT_TOOL && asked[0].pid == 100 && rs.result == VCR_FG_RESET);
    CHECK(g_vcr_eng_resets == 0 && nlogs == 0);         /* a QUERY: nothing to note */
    /* a GUARD, unarmed, nobody holding the board: drained, asked, and the PDEV
     * forgets what it knew - armed or not, the chip WAS reset */
    world(0, 0x1fe, 0); rq.op = VCR_FG_OP_GUARD;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs);
    CHECK(asked[0].op == VCR_FG_OP_GUARD && rs.result == VCR_FG_RESET && g_vcr_eng_resets == 1 && P.fog_valid == 0);
    /* a Glide program holds the board: a GUARD goes as a QUERY, and both
     * answer OWNED where a GUARD would have reset */
    world(0, 0x1fe, 0); P.exclusive_pid = 555; rq.op = VCR_FG_OP_GUARD;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs);
    CHECK(asked[0].op == VCR_FG_OP_QUERY && asked[0].excl_pid == 555 && rs.result == VCR_FG_OWNED);
    CHECK(rs.owner_pid == 555 && g_vcr_eng_resets == 0 && P.fog_valid == 1);
    world(0, 0x1fe, 0); P.exclusive_pid = 555; rq.op = VCR_FG_OP_QUERY;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs && rs.result == VCR_FG_OWNED);
    /* a short request goes through as it came, for the miniport to refuse;
     * a short answer buffer never reaches it */
    world(0, 0x1fe, 0);
    CHECK(VcrDdFifoEscape(&P, 4, &rq, sizeof rs, &rs) == sizeof rs && rs.result == VCR_FG_BAD_REQUEST);
    world(0, 0x1fe, 0);
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs - 1, &rs) == 0 && nioctl == 0);

    /* review round 2: the operator's GUARD whose reset ran and FAILED - the
     * PDEV forgets what it knew (the chip WAS reset), learns no free count
     * off a chip that did not go idle, and says so */
    world(0, 0x1fe, 0); mp_guard = VCR_FG_RESET_FAILED; P.g2d_fifo_full = 7;
    memset(&rq, 0, sizeof rq); rq.size = sizeof rq; rq.op = VCR_FG_OP_GUARD;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs);
    CHECK(rs.result == VCR_FG_RESET_FAILED && g_vcr_eng_resets == 1 && P.fog_valid == 0 && P.g2d_fifo_full == 7);
    CHECK(P.g2d_busy == 0 && nlogs == 1 && last_lv == VCR_LV_ERROR &&
          last_b == (VCR_FG_AT_TOOL | VCR_FG_RESET_FAILED << 8));
    /* ... and one that worked relearns the count */
    world(0, 0x1fe, 0); P.g2d_fifo_full = 7;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs);
    CHECK(rs.result == VCR_FG_RESET && g_vcr_eng_resets == 1 && P.g2d_fifo_full == 31);
    /* a SHORT answer is handed back as it came and nothing in it is acted on */
    world(0, 0x1fe, 0); mp_short = 1; rq.op = VCR_FG_OP_GUARD;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs - 4 && nioctl == 1);
    CHECK(g_vcr_eng_resets == 0 && P.fog_valid == 1 && P.fg_tell == 0 && nlogs == 0);
    world(0, 0x1fe, 0); mp_short = 1; mp_fails = 2; P.exclusive_pid = 555;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs - 4 && P.fg_tell == 0 && nlogs == 0);
    /* every whole answer, a QUERY's too, tells this PDEV the miniport's count */
    world(0, 0x1fe, 0); mp_fails = 2; rq.op = VCR_FG_OP_QUERY;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs && rs.fails == 2 && P.fg_tell == 1);
    mp_fails = 0;
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs && P.fg_tell == 0);
    world(0, 0, 0); P.fg_tell = 1; mp_fails = 2;        /* both off: the miniport ends it and says so */
    CHECK(VcrDdFifoEscape(&P, sizeof rq, &rq, sizeof rs, &rs) == sizeof rs && rs.result == VCR_FG_NOTHING);
    CHECK(mp_fails == 0 && P.fg_tell == 0);

    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''


def _d3d_types():
    """the TRUE types the HAL's G01 code runs on: vcrdd_3d.h's vcr3d_target,
    vcr3d_regs and vcr3d_draw; vcrdd_d3d.c's limits, vcr_d3dctx and dp2walk"""
    out = [re.search(rf"^typedef struct {n} \{{.*?^\}} {n};\n", D3H, re.S | re.M).group(0)
           for n in ("vcr3d_target", "vcr3d_regs", "vcr3d_draw")]
    out += [re.search(rf"^#define {n}\s+[^\n]+\n", D3D, re.M).group(0)
            for n in ("MAX_CTX", "RS_MAX", "TSS_MAX")]
    out += [re.search(rf"^typedef struct {n} \{{.*?^\}} {n};\n", D3D, re.S | re.M).group(0)
            for n in ("vcr_d3dctx", "dp2walk")]
    return "\n".join(out)


def _dd_program():
    funcs = [f"/* ---- vcrdd_2d.c: {sig.strip('(')} */\n" + _fn(E2D, sig) for sig in DD_FUNCS]
    consts = "\n".join(re.search(rf"#define {name}\s+[^\n]+", E2D).group(0)
                       for name in ("ST_FIFO_FREE", "SPIN_CAP"))
    hal = "/* ---- vcrdd_d3d.c: fifo_blocked */\n" + _fn(D3D, "static int fifo_blocked(")
    return (DD_HARNESS.replace("/*@CONSTS@*/", consts).replace("/*@FUNCS@*/", "\n".join(funcs))
            .replace("/*@D3DTYPES@*/", _d3d_types()).replace("/*@D3D@*/", hal))


def test_the_display_half_runs_on_the_host(tmp_path):
    out = _compile_and_run(tmp_path, "fg_display", _dd_program())
    assert "PASSED: 0 failure(s)" in out


# ---- prepare(): after a reset, every context sends its state again ------------------------

PREP_HARNESS = r'''
/* vcrdd_d3d.c prepare() from its TRUE source, on its TRUE types, with what
 * it sends faked and counted. The guard's engine reset (g_vcr_eng_resets)
 * takes the target and state the chip had; prepare_old is the same function
 * with G01's block cut out - the old-buggy value */
#include <stdio.h>
#include <string.h>
#include "vcr_3dregs.h"

typedef unsigned int ULONG;
typedef unsigned int DWORD;
typedef int BOOL;
typedef unsigned char UCHAR;
typedef void *PVOID;
typedef void *PDD_DIRECTDRAW_LOCAL;
typedef void *PDD_SURFACE_LOCAL;
#define TRUE 1
#define FALSE 0
#define D3DTSS_TEXCOORDINDEX 11
typedef struct VCR_PDEV { ULONG unused; } VCR_PDEV;
/*@TYPES@*/

ULONG g_vcr_eng_resets;
static ULONG g_tex_writes;

/* what prepare() sends, counted */
static int ntarget, nstate, ncompute, nflush, send_ok;
static BOOL VcrDd3dTarget(VCR_PDEV *pd, const vcr3d_target *t) { (void)pd; (void)t; ntarget++; return send_ok; }
static BOOL VcrDd3dState(VCR_PDEV *pd, const vcr3d_regs *r) { (void)pd; (void)r; nstate++; return send_ok; }
static void VcrDd3dTexScale(vcr3d_draw *d, ULONG w, ULONG h) { (void)d; (void)w; (void)h; }
static void VcrDd3dTexScale1(vcr3d_draw *d, ULONG w, ULONG h) { (void)d; (void)w; (void)h; }
static void compute_regs(vcr_d3dctx *c) { ncompute++; c->dirty = 0; }
static void flush_written(vcr_d3dctx *c, PDD_SURFACE_LOCAL s) { (void)c; (void)s; nflush++; }
/* G03's baseline (integration 2026-12-05): unarmed it returns TRUE at its
 * first test, which is the case this harness measures */
static BOOL baseline(dp2walk *w) { (void)w; return TRUE; }
/* the flip wait (Diag\\D3DSafe bit 4, 2026-12-06): unarmed it calls nothing,
 * which is the case this harness measures */
static void flip_check(dp2walk *w) { (void)w; }
/* tiled render targets (Diag\\D3DFeat bit 0, 2026-12-06): unarmed, nothing */
static void trt_check(dp2walk *w) { (void)w; }
/* the vertex plan (Diag\\D3DFastSetup bits 0/4, 2026-12-07): unarmed it leaves
 * compute_regs' bits as they are and sends nothing - the case measured here */
static void vtx_plan(dp2walk *w) { (void)w; }

/*@FUNCS@*/

static int fails;
#define CHECK(c) do { if (!(c)) { printf("  FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
static vcr_d3dctx C[2];
static dp2walk W[2];
/* a DrawPrimitives2 call begins: its walk zeroed (as DP2 does), drawable */
static void call(int i) { memset(&W[i], 0, sizeof W[i]); W[i].c = &C[i]; W[i].drawable = 1; }
static void boot(void)
{ memset(C, 0, sizeof C); g_vcr_eng_resets = 0; g_tex_writes = 0; call(0); call(1);
  ntarget = nstate = ncompute = nflush = 0; send_ok = 1; }

int main(void)
{
    /* a call's first triangle sends target + state, the rest nothing */
    boot();
    CHECK(prepare(&W[0]) && W[0].prepared == 1 && ntarget == 1 && nstate == 1);
    CHECK(prepare(&W[0]) && prepare(&W[0]) && ntarget == 1 && nstate == 1);
    /* the guard reset the engine in the middle of the call (a stall's
     * recovery, VCR_FG_AT_STALL): the next triangle sends both again, once */
    g_vcr_eng_resets++;
    CHECK(prepare(&W[0]) && ntarget == 2 && nstate == 2 && C[0].eng_resets_seen == 1);
    CHECK(prepare(&W[0]) && ntarget == 2 && nstate == 2);
    /* the OLD prepare - the true function with G01's block cut out - does not:
     * the chip draws on with the state the reset took */
    boot();
    CHECK(prepare_old(&W[0]) && ntarget == 1);
    g_vcr_eng_resets++;
    CHECK(prepare_old(&W[0]) && ntarget == 1 && nstate == 1);
    /* the notice is per CONTEXT: one context taking it leaves the other's */
    boot();
    CHECK(prepare(&W[0]) && prepare(&W[1]) && ntarget == 2);
    g_vcr_eng_resets++;
    CHECK(prepare(&W[1]) && ntarget == 3 && C[1].eng_resets_seen == 1 && C[0].eng_resets_seen == 0);
    CHECK(prepare(&W[0]) && ntarget == 4 && C[0].eng_resets_seen == 1);
    CHECK(prepare(&W[0]) && prepare(&W[1]) && ntarget == 4);
    /* an undrawable call sends nothing and does NOT take the notice: the
     * next drawable one still learns of the reset */
    boot(); CHECK(prepare(&W[0])); g_vcr_eng_resets++; W[0].drawable = 0;
    CHECK(!prepare(&W[0]) && ntarget == 1 && C[0].eng_resets_seen == 0);
    W[0].drawable = 1;
    CHECK(prepare(&W[0]) && ntarget == 2 && C[0].eng_resets_seen == 1);
    /* two resets before the next triangle: one re-send */
    boot(); CHECK(prepare(&W[0])); g_vcr_eng_resets += 2;
    CHECK(prepare(&W[0]) && ntarget == 2 && C[0].eng_resets_seen == 2);
    CHECK(prepare(&W[0]) && ntarget == 2);
    /* the texture-write block below G01's is today's: a write re-sends too */
    boot(); CHECK(prepare(&W[0])); g_tex_writes++;
    CHECK(prepare(&W[0]) && ntarget == 2 && nflush == 2 && C[0].tex_writes_seen == 1);
    /* a send that failed leaves the call unprepared: the next triangle tries again */
    boot(); send_ok = 0;
    CHECK(!prepare(&W[0]) && W[0].prepared == 0);
    send_ok = 1;
    CHECK(prepare(&W[0]) && W[0].prepared == 1 && ntarget == 2);

    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''


def _prep_program():
    pr = _fn(D3D, "static BOOL prepare(")
    old, n = re.subn(r"\n    if \(g_vcr_eng_resets != c->eng_resets_seen\) \{[^\n]*\n.*?\n    \}(?=\n)", "",
                     pr, count=1, flags=re.S)
    assert n == 1 and "eng_resets_seen" not in old and "g_vcr_eng_resets" not in old
    old = old.replace("static BOOL prepare(", "static BOOL prepare_old(", 1)
    funcs = ("/* ---- vcrdd_d3d.c: prepare */\n" + pr +
             "\n/* ---- prepare without G01's block: the old-buggy function */\n" + old)
    return PREP_HARNESS.replace("/*@TYPES@*/", _d3d_types()).replace("/*@FUNCS@*/", funcs)


def test_prepare_runs_on_the_host(tmp_path):
    """Review round 1: the pin on prepare() matched the texture flush's
    `w->prepared = 0;` when G01's was deleted. Here the TRUE prepare() runs,
    and so does the same function with G01's block cut out: after a reset the
    first sends target and state again and the second does not."""
    out = _compile_and_run(tmp_path, "fg_prepare", _prep_program())
    assert "PASSED: 0 failure(s)" in out
