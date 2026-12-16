"""CDFIND9.EXE - the disc finder the Voodoo 2 lane's disc launchers call
(agent/tools/cdfind9.c, 2026-12-16).

The launchers told each game where DAEMON Tools put its disc with constants
measured in the build VM (F:, CD unit 1); DT takes whatever letter was free
when it was installed, so on .243 they were a guess. CDFIND9 finds the CD-ROM
drive whose volume label is the disc's own and writes "set CDDRV=F" /
"set CDUNIT=01" for COMMAND.COM to CALL. Its decision is cdfindlogic.h, tested
natively (tests/native/test_cdfind.c); this file pins the PROGRAM: that the
committed exe is what its source builds, that it can run on .243 (a Pentium
P54C under Windows 98 SE - no CMOV, no MMX, nothing a 9x KERNEL32 lacks), and
the few things it must do in order.
"""
import hashlib
import os
import re
import shlex
import shutil
import subprocess

import pytest

from test_dxprereq import pe_imports

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO, "agent", "tools", "cdfind9.c")
EXE = os.path.join(REPO, "agent", "tools", "cdfind9.exe")
LOGIC = os.path.join(REPO, "agent", "tools", "cdfindlogic.h")


def _src():
    return open(SRC, encoding="latin-1").read()


def _build_line():
    m = re.search(r"\* Build .*?\n( \*   i686-w64-mingw32-gcc.*?)\n \* \(", _src(), re.S)
    assert m, "cdfind9.c no longer states its build line"
    return shlex.split(" ".join(l.strip(" *\\") for l in m.group(1).splitlines()))


def test_the_committed_cdfind9_exe_is_its_source(tmp_path):
    cc = shutil.which("i686-w64-mingw32-gcc")
    if not cc:
        pytest.skip("no i686-w64-mingw32-gcc - the committed exe was NOT rebuilt")
    args = _build_line()
    assert "-Wl,--no-insert-timestamp" in args and "-nostdlib" in args
    out = tmp_path / "cdfind9.exe"
    args[args.index("-o") + 1] = str(out)
    args = [a if a != "cdfind9.c" else SRC for a in args]
    subprocess.run(args, check=True, cwd=os.path.dirname(SRC))
    md5 = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()
    assert md5(out) == md5(EXE), "agent/tools/cdfind9.exe is not what cdfind9.c builds"


def test_cdfind9_imports_only_what_windows_95_has():
    imps = pe_imports(EXE)
    assert set(imps) == {"KERNEL32.DLL", "USER32.DLL"}, imps
    assert imps["USER32.DLL"] == {"wsprintfA"}
    assert imps["KERNEL32.DLL"] <= {
        "CloseHandle", "CreateFileA", "DeleteFileA", "ExitProcess", "GetCommandLineA",
        "GetDriveTypeA", "GetLogicalDrives", "GetTickCount", "GetVolumeInformationA",
        "SetErrorMode", "SetFilePointer", "Sleep", "WriteFile", "lstrcpyA",
        "lstrlenA"}, imps["KERNEL32.DLL"]
    # no CRT: gcc -Os turns a length loop into strlen, and a 4 KB frame into __chkstk
    names = set().union(*imps.values())
    assert not names & {"strlen", "memset", "memcpy", "__chkstk_ms"}


def test_cdfind9_runs_on_a_p54c():
    assert "-march=i586" in _build_line()
    od = shutil.which("i686-w64-mingw32-objdump")
    if not od:
        pytest.skip("no i686-w64-mingw32-objdump")
    dis = subprocess.run([od, "-d", EXE], capture_output=True, text=True, check=True).stdout
    bad = [l for l in dis.splitlines()
           if re.search(r"\t(cmov[a-z]*|fcmov[a-z]*|fcomip?|fucomip?|emms|movq|movd)\b|%x?mm[0-7]", l)]
    assert bad == [], "instructions a P54C does not have: %s" % bad[:5]


def test_cdfind9_never_leaves_a_stale_answer_and_never_asks_for_a_disk():
    """In order: critical errors off before any drive is touched (an EMPTY drive
    must fail quietly, not raise "There is no disk in the drive"); the old answer
    deleted before the scan (a stale .bat from the last game must never be
    CALLed); the answer written only on a match, and deleted again if writing it
    failed. The .bat is cdf_bat()'s text - one source for the native test and the
    program."""
    s = _src()
    body = s[s.index("void __cdecl cdfindStartup(void)"):]
    first = body.index("SetErrorMode(SEM_FAILCRITICALERRORS")
    assert first < body.index("scan()") and first < body.index("next_arg(")
    assert body.index("DeleteFileA(g_out);") < body.index("scan()")
    nf = body.index("if (hit < 0) {")
    assert body.index("ExitProcess(1);", nf) < body.index("CreateFileA(g_out", nf)
    assert "len = cdf_bat(g_bat, sizeof(g_bat), g_drives[hit].letter, unit);" in body
    assert '#include "cdfindlogic.h"' in s
    # the frame stays small: every large buffer is static
    assert not re.search(r"^\s+char\s+\w+\[(\d{4,}|[2-9]\d{2,})\]", body, re.M)


def test_the_launchers_get_the_unit_as_hex_for_a_regedit4_value():
    """CDUNIT is two hex digits so a launcher writes hex:%CDUNIT%,00,00,00 - the
    old hex:0%DTUNIT% form made 010 at unit 10."""
    logic = open(LOGIC, encoding="latin-1").read()
    assert 'static const char b[] = "\\r\\nset CDUNIT=";' in logic
    assert "hexd[(unit >> 4) & 15]" in logic and "hexd[unit & 15]" in logic
