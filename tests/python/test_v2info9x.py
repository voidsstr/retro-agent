"""scripts/fleet/win9x/v2info9x.c - what a glide2x.dll tells a MiniGL about the Voodoo 2 board.

Written 2026-12-21 for `.243`: three 3dfx MiniGLs (1.45, 1.48, SiN's) drew magenta stripes over
Quake II's damage flash on our Glide 2 and Quake II's own MiniGL did not; whether our Glide reports
texture memory differently from 3dfx's 3.02.02 is one question that answers. Pinned here: it builds
CRT-free for a P5 and imports only what Windows 98 resolves (one unresolved import kills a 9x
process at load with no message); it writes nothing but its output file; it never installs,
configures or pokes a register; the 3dfx splash is off before Glide loads; and every path that
opened Glide shuts it down, so a failed run cannot leave the board held.
"""
import os
import re
import shutil
import subprocess

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO, "scripts", "fleet", "win9x", "v2info9x.c")


def _code():
    """the source with comments and string literals removed: only calls count"""
    s = re.sub(r"/\*.*?\*/", "", open(SRC).read(), flags=re.S)
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', s)


def test_it_writes_nothing_but_its_output_file_and_touches_no_hardware():
    s = _code()
    for banned in ("RegSetValue", "RegCreateKey", "DeleteFile", "_outp", "outb", "__outbyte",
                   "DeviceIoControl", "WritePrivateProfile", "MoveFile", "CopyFile", "__asm__",
                   "grSstControl", "grSstPassthru", "pciSet", "SetupDi"):
        assert banned not in s, banned
    assert s.count("CreateFileA(") == 1


def test_splash_off_before_glide_loads_and_glide_is_found_the_normal_way():
    raw = open(SRC).read()
    assert raw.index('SetEnvironmentVariableA("FX_GLIDE_NO_SPLASH", "1")') < raw.index('LoadLibraryA("glide2x.dll")')
    # a bare name: beside the exe first, then SYSTEM - never a hard-coded path
    assert re.findall(r'LoadLibraryA\("([^"]+)"\)', raw) == ["glide2x.dll"]


def test_every_path_after_init_shuts_glide_down():
    s = open(SRC).read()
    after = s[s.index("    init();"):]
    exits = [m.start() for m in re.finditer(r"ExitProcess\(", after)]
    assert len(exits) >= 3
    for e in exits:
        # each exit after init has a shut() just before it (the success path: wclose, shut)
        assert "shut();" in after[max(0, e - 200):e], after[max(0, e - 200):e + 20]


def test_builds_crt_free_for_a_p5_with_only_win98_imports(tmp_path):
    cc = shutil.which("i686-w64-mingw32-gcc")
    objdump = shutil.which("i686-w64-mingw32-objdump")
    if not cc or not objdump:
        pytest.skip("mingw absent - v2info9x build NOT checked")
    exe = tmp_path / "v2info9x.exe"
    r = subprocess.run([cc, "-O1", "-march=i586", "-mwindows", "-nostdlib", "-fno-builtin",
                        "-e", "_start@0", "-Wall", "-Werror", "-o", str(exe), SRC,
                        "-lkernel32", "-luser32", "-s"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    p = subprocess.run([objdump, "-p", str(exe)], capture_output=True, text=True).stdout
    dlls = sorted(set(re.findall(r"DLL Name: (\S+)", p)))
    assert [d.upper() for d in dlls] == ["KERNEL32.DLL", "USER32.DLL"], dlls
    d = subprocess.run([objdump, "-d", str(exe)], capture_output=True, text=True).stdout
    for op in ("cmov", "xmm", "%mm", "fcomi", "sysenter"):
        assert op not in d, op
