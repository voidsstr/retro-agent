"""The DirectX prerequisite of a staged title (agent 1.103.0).

The user, 2026-12-15: "make sure that when half life is installed it also
installs the right direct x version - this computer needs direct x 6".
requires.json carries "min_directx" (the registry Version form) and
"directx_redist" (a folder under <library>/_redist/ holding redist.txt);
GAMESYNC runs it on a box below the minimum (agent/shared/dxprereq.h).

What this pins:
  * the validator fails a requirement no box could ever satisfy - a missing or
    unparsable redist.txt, a redist older than the floor, a run line naming a
    file that is not there - because each would deploy a title that silently
    never gets its DirectX;
  * the validator and the agent accept the SAME version strings and the SAME
    redist.txt (the C header is compiled and asked).
  * gamesync.c calls the prerequisite after install.reg and before the
    shortcut, and reports it in GAMESYNC STATUS.
  * the redist runs agent/tools/dxcore.exe, never DXSETUP.EXE. Measured in the
    Win98 SE build VM 2026-12-15: DX 6.1's DXSETUP answers "/silent" with -1
    and installs nothing (the first run line), and its only silent word,
    "unattendedcore", installs and then calls ExitWindowsEx(EWX_REBOOT) - the
    VM started shutting down mid-sync. dxcore.exe makes the same DirectSetup
    call and never restarts: dx_installed=1, dx_reboot_pending=true, registry
    4.06.02.0436, the Cirrus and SB16 drivers byte-identical before/after.
"""
import importlib.util
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))

spec = importlib.util.spec_from_file_location(
    "vsl", os.path.join(REPO, "scripts", "validate-staged-library.py"))
vsl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vsl)

RD61 = ("# DirectX 6.1 redistributable\r\n"
        "version\t4.06.02.0436\r\n"
        "run\tDIRECTX\\DXCORE.EXE\r\n"
        "max_os\twin9x\r\n")


def make_lib(tmp_path, redist_text=RD61, with_exe=True):
    r = tmp_path / "_redist" / "DirectX61"
    (r / "DIRECTX").mkdir(parents=True)
    (r / "redist.txt").write_text(redist_text, newline="")
    if with_exe:
        (r / "DIRECTX" / "dxcore.exe").write_bytes(b"MZ")   # case differs on purpose
    return str(tmp_path)


def test_a_good_requirement_passes(tmp_path):
    lib = make_lib(tmp_path)
    req = {"min_directx": "4.06.02.0436", "directx_redist": "DirectX61"}
    assert vsl.directx_problems(lib, req) == []
    assert vsl.directx_problems(lib, {}) == []
    # a floor with no redist is allowed (logged on the box, nothing to run)
    assert vsl.directx_problems(lib, {"min_directx": "4.06.02.0436"}) == []


@pytest.mark.parametrize("req,needle", [
    ({"min_directx": "DirectX 6"}, "registry form"),
    ({"min_directx": "6"}, "registry form"),
    ({"directx_redist": "DirectX61"}, "without min_directx"),
    ({"min_directx": "4.06.02.0436", "directx_redist": "..\\Halo2"}, "plain folder"),
    ({"min_directx": "4.06.02.0436", "directx_redist": "DirectX7"}, "missing"),
    ({"min_directx": "4.07.00.0700", "directx_redist": "DirectX61"}, "below"),
])
def test_bad_requirements_fail(tmp_path, req, needle):
    lib = make_lib(tmp_path)
    probs = vsl.directx_problems(lib, req)
    assert probs and needle in probs[0], probs


def test_missing_setup_exe_fails(tmp_path):
    lib = make_lib(tmp_path, with_exe=False)
    probs = vsl.directx_problems(lib, {"min_directx": "4.06.02.0436",
                                       "directx_redist": "DirectX61"})
    assert probs and "does not exist" in probs[0]


def test_unparsable_redist_fails(tmp_path):
    lib = make_lib(tmp_path, redist_text="version\t4.06.02.0436\r\nrun\t..\\X.EXE\r\n")
    probs = vsl.directx_problems(lib, {"min_directx": "4.06.02.0436",
                                       "directx_redist": "DirectX61"})
    assert probs and "does not parse" in probs[0]


CASES_VER = ["4.06.02.0436", "4.09", "6.1", "", "4", "4.06.02.0436 beta",
             "DirectX 6", "4..1", "4.06.02.0436.1"]
CASES_RD = [RD61, "version\t4.06.02.0436\n", "run\tX.EXE\n",
            "version\t4.06.02.0436\nrun\t..\\..\\X.EXE\n",
            "version\t4.06.02.0436\nrun\tC:\\X.EXE\n",
            "version\t4.06.02.0436\nrun\tX.EXE /d ..\n"]


def _c_answers(tmp_path):
    cc = shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler")
    src = tmp_path / "probe.c"
    esc = lambda s: s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n") \
                     .replace("\r", "\\r").replace("\t", "\\t")
    body = ['#include <stdio.h>', '#include "%s"' % os.path.join(
        REPO, "agent", "shared", "dxprereq.h"), "int main(void){unsigned v[4];dx_redist_t r;"]
    for s in CASES_VER:
        body.append('printf("%%d\\n", dx_ver_parse("%s", v));' % esc(s))
    for s in CASES_RD:
        body.append('printf("%%d\\n", dx_redist_parse("%s", &r));' % esc(s))
    body.append("return 0;}")
    src.write_text("\n".join(body))
    exe = tmp_path / "probe"
    subprocess.run([cc, "-std=c11", "-o", str(exe), str(src)], check=True)
    return [int(x) for x in subprocess.run([str(exe)], capture_output=True, text=True,
                                           check=True).stdout.split()]


def test_validator_and_agent_agree(tmp_path):
    c = _c_answers(tmp_path)
    py = [1 if vsl.dx_ver(s) is not None else 0 for s in CASES_VER] + \
         [1 if vsl.dx_redist_parse(s) is not None else 0 for s in CASES_RD]
    assert c == py


def test_gamesync_runs_it_between_reg_merge_and_shortcut():
    src = open(os.path.join(REPO, "agent", "src", "gamesync.c"), encoding="latin-1").read()
    i_reg = src.index("gs_merge_reg(dst, titles[i]);")
    i_dx = src.index("gs_directx_prereq(library, dst, titles[i], &dx_reboot)")
    i_lnk = src.index("gs_make_game_shortcut(dst, titles[i]);", i_reg)
    assert i_reg < i_dx < i_lnk
    assert '\\"dx_installed\\":%d,\\"dx_failed\\":%d,\\"dx_reboot_pending\\":%s,' in src
    # it never reboots the box itself
    fn = src[src.index("static int gs_directx_prereq("):i_reg]
    assert "ExitWindowsEx" not in fn and "InitiateSystemShutdown" not in fn


# ---------------------------------------------------------------- DXCORE.EXE
DXCORE_C = os.path.join(REPO, "agent", "tools", "dxcore.c")
DXCORE_EXE = os.path.join(REPO, "agent", "tools", "dxcore.exe")
SHARE_RD = "/mnt/retro-share/Files/Games-Library/_redist/DirectX61"


def pe_imports(path):
    """{DLL (upper): set(function names)} from a PE32's import directory."""
    import struct
    f = open(path, "rb").read()
    pe = struct.unpack_from("<I", f, 0x3C)[0]
    assert f[pe:pe + 4] == b"PE\0\0"
    nsec = struct.unpack_from("<H", f, pe + 6)[0]
    optsz = struct.unpack_from("<H", f, pe + 20)[0]
    opt = pe + 24
    secs = [struct.unpack_from("<8sIIII", f, opt + optsz + 40 * i) for i in range(nsec)]

    def off(rva):
        for _n, vs, va, rs, ra in secs:
            if va <= rva < va + max(vs, rs):
                return rva - va + ra
        raise ValueError(hex(rva))
    out = {}
    d = struct.unpack_from("<I", f, opt + 96 + 8)[0]
    while True:
        ilt, _ts, _fc, name, iat = struct.unpack_from("<IIIII", f, off(d))
        if not name:
            return out
        dll = f[off(name):].split(b"\0")[0].decode().upper()
        fns = out.setdefault(dll, set())
        j = 0
        while True:
            e = struct.unpack_from("<I", f, off(ilt or iat) + 4 * j)[0]
            if not e:
                break
            fns.add("#%d" % (e & 0xFFFF) if e & 0x80000000 else
                    f[off(e) + 2:].split(b"\0")[0].decode())
            j += 1
        d += 20


def test_dxcore_never_restarts_the_box():
    src = open(DXCORE_C, encoding="latin-1").read()
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith(("*", "/*")))
    for bad in ("ExitWindowsEx", "InitiateSystemShutdown", "EWX_", "ExitWindows("):
        assert bad not in code, bad
    imps = pe_imports(DXCORE_EXE)
    allfns = set().union(*imps.values())
    assert not {"ExitWindowsEx", "ExitWindows", "InitiateSystemShutdownA"} & allfns
    # DXSETUP's unattended call, from the shared (tested) header
    assert "setup(NULL, NULL, DX_DSETUP_FLAGS_UNATTENDED_CORE)" in code
    assert "setcb(answer)" in code and "dx_setup_answer(reason, msgtype)" in code


def test_dxcore_imports_only_what_windows_95_has():
    imps = pe_imports(DXCORE_EXE)
    assert set(imps) == {"KERNEL32.DLL", "USER32.DLL"}, imps
    assert imps["USER32.DLL"] == {"wsprintfA"}
    assert imps["KERNEL32.DLL"] <= {
        "CloseHandle", "CreateFileA", "ExitProcess", "GetLastError",
        "GetModuleFileNameA", "GetProcAddress", "GetTempPathA", "LoadLibraryA",
        "SetErrorMode", "SetFilePointer", "WriteFile", "lstrcatA", "lstrcpyA",
        "lstrlenA"}, imps["KERNEL32.DLL"]


def test_the_committed_dxcore_exe_is_its_source(tmp_path):
    import hashlib, re, shlex
    cc = shutil.which("i686-w64-mingw32-gcc")
    if not cc:
        pytest.skip("no i686-w64-mingw32-gcc")
    src = open(DXCORE_C, encoding="latin-1").read()
    m = re.search(r"\* Build .*?\n( \*   i686-w64-mingw32-gcc.*?)\n \* \(", src, re.S)
    assert m, "dxcore.c no longer states its build line"
    line = " ".join(l.strip(" *\\") for l in m.group(1).splitlines())
    args = shlex.split(line)
    assert "-Wl,--no-insert-timestamp" in args
    out = tmp_path / "dxcore.exe"
    args[args.index("-o") + 1] = str(out)
    args = [a if a != "dxcore.c" else DXCORE_C for a in args]
    subprocess.run(args, check=True, cwd=os.path.dirname(DXCORE_C))
    md5 = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()
    assert md5(out) == md5(DXCORE_EXE), "agent/tools/dxcore.exe is not what dxcore.c builds"


def _share_redist():
    if not os.path.isfile(os.path.join(SHARE_RD, "redist.txt")):
        pytest.skip("the share is not mounted (/mnt/retro-share)")
    return SHARE_RD


def test_the_share_redist_runs_dxcore_not_dxsetup():
    import hashlib
    rd = _share_redist()
    r = vsl.dx_redist_parse(open(os.path.join(rd, "redist.txt"), encoding="latin-1").read())
    assert r, "share redist.txt does not parse"
    prog = r["run"].split()[0]
    assert prog.upper() == "DIRECTX\\DXCORE.EXE", r["run"]
    assert "DXSETUP" not in r["run"].upper()
    pub = os.path.join(rd, "DIRECTX", "DXCORE.EXE")
    md5 = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()
    assert md5(pub) == md5(DXCORE_EXE), "the published DXCORE.EXE is not the committed build"
    # it needs DSETUP.DLL beside it, exactly where DXSETUP looks first
    assert os.path.isfile(os.path.join(rd, "DIRECTX", "DSETUP.DLL"))


def test_dxsetup_really_restarts_after_unattendedcore():
    """The measurement this design rests on, read from the binary itself: the
    command word, the push of DirectSetup flags 0x40010000, and an
    ExitWindowsEx import. If the redist is ever swapped for another DXSETUP,
    this says whether the reason still holds."""
    rd = _share_redist()
    exe = os.path.join(rd, "DIRECTX", "DXSETUP.EXE")
    blob = open(exe, "rb").read()
    assert b"unattendedcore" in blob
    assert b"silent" not in blob.lower()
    assert b"\x68\x00\x00\x01\x40" in blob            # push 0x40010000
    assert "ExitWindowsEx" in pe_imports(exe).get("USER32.DLL", set())
