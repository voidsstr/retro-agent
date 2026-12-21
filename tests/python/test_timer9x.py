"""scripts/fleet/win9x/timer9x.c - the per-call cost of the Win32 timers on a Win9x box.

Written 2026-12-21 for `.243`: every Quake II profile of the Voodoo 2 lane put 3.4-3.6 % of the
render thread on WINMM.DLL+0x62ca, the return of Windows 98 SE's timeGetTime VxDCall(0x04420000).
timer9x times each timer call alone with RDTSC. Pinned here: it builds CRT-free for a P5 (no
CMOV/MMX/SSE, which a Pentium 166 does not have), it imports only DLLs Windows 98 resolves (one
unresolved import kills a 9x process at load with no message), and every timeBeginPeriod is
paired with a timeEndPeriod, so a run cannot leave the box's timer rate changed.
"""
import os
import re
import shutil
import subprocess

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO, "scripts", "fleet", "win9x", "timer9x.c")


def _code():
    """the source with comments and string literals removed: only calls count"""
    s = re.sub(r"/\*.*?\*/", "", open(SRC).read(), flags=re.S)
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', s)


def test_timer_rate_is_always_put_back():
    s = _code()
    assert s.count("timeBeginPeriod(") == 1 and s.count("timeEndPeriod(") == 1
    body = s[s.index("if (timeBeginPeriod(1) == TIMERR_NOERROR)"):]
    body = body[:body.index("else emit(")]
    assert "timeEndPeriod(1);" in body, "the end must sit inside the branch the begin succeeded in"


def test_it_writes_nothing_but_its_output_file():
    s = _code()
    for banned in ("RegSetValue", "RegCreateKey", "DeleteFile", "_outp", "outb", "__outbyte",
                   "DeviceIoControl", "WritePrivateProfile", "MoveFile", "CopyFile"):
        assert banned not in s, banned
    assert s.count("CreateFileA(") == 1


def test_it_builds_for_a_p5_and_imports_only_what_win98_has(tmp_path):
    cc, od = shutil.which("i686-w64-mingw32-gcc"), shutil.which("i686-w64-mingw32-objdump")
    if not cc or not od:
        pytest.skip("no mingw - timer9x was NOT built")
    exe = tmp_path / "t.exe"
    subprocess.run([cc, "-O1", "-march=i586", "-mwindows", "-nostdlib", "-e", "_start@0", "-Wall",
                    "-o", str(exe), SRC, "-lkernel32", "-luser32", "-lwinmm", "-lgcc", "-s"],
                   check=True)
    dump = subprocess.run([od, "-p", str(exe)], capture_output=True, text=True, check=True).stdout
    assert {d.lower() for d in re.findall(r"DLL Name: (\S+)", dump)} == \
        {"kernel32.dll", "user32.dll", "winmm.dll"}
    dis = subprocess.run([od, "-d", str(exe)], capture_output=True, text=True, check=True).stdout
    assert not re.search(r"\bcmov|%xmm|%mm[0-7]\b", dis), "an instruction a Pentium 166 lacks"
