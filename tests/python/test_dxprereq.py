r"""The DirectX prerequisite of a staged title (agent 1.103.0).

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
  * DXCORE 2 never runs DirectSetup from a network path. GAMESYNC starts it
    from \\192.168.1.122\..., and there DirectX 7's DirectSetup crashed in the
    redist's SETUPAPI.DLL (DXCORE) or returned at once (DX7's DXSETUP /silent)
    - while the same files from C:\DX7L installed 7.0 in ~50 s in the build VM
    and on .243 (2026-12-15). The 6.1 proof had run from a LOCAL test library
    (D:\MINILIB), so it never saw this. DXCORE copies such a folder to
    %TEMP%\DXCORE.TMP and runs the copy with /local.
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


dxm_spec = importlib.util.spec_from_file_location(
    "dxmanifest", os.path.join(REPO, "scripts", "fleet", "dxmanifest.py"))
dxm = importlib.util.module_from_spec(dxm_spec)
dxm_spec.loader.exec_module(dxm)


def make_lib(tmp_path, redist_text=RD61, with_exe=True, with_list=True):
    r = tmp_path / "_redist" / "DirectX61"
    (r / "DIRECTX" / "DRIVERS" / "ENG").mkdir(parents=True)
    (r / "redist.txt").write_text(redist_text, newline="")
    (r / "DIRECTX" / "DSETUP.DLL").write_bytes(b"MZdsetup")
    (r / "DIRECTX" / "DRIVERS" / "ENG" / "ATI.VXD").write_bytes(b"vxd")
    if with_exe:
        (r / "DIRECTX" / "dxcore.exe").write_bytes(b"MZ")   # case differs on purpose
    if with_list:
        (r / "DIRECTX" / "DXCORE.LST").write_bytes(dxm.build(str(r / "DIRECTX")))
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


def test_a_dxcore_redist_needs_a_current_manifest(tmp_path):
    """DXCORE 2 copies its folder off the share by DXCORE.LST and refuses to run
    without one - so the validator fails a redist without one, or with one that
    no longer matches the folder (DXCORE would refuse that too)."""
    req = {"min_directx": "4.06.02.0436", "directx_redist": "DirectX61"}
    assert vsl.directx_problems(make_lib(tmp_path / "a"), req) == []
    probs = vsl.directx_problems(make_lib(tmp_path / "b", with_list=False), req)
    assert probs and "no DXCORE.LST" in probs[0], probs
    lib = make_lib(tmp_path / "c")
    vxd = os.path.join(lib, "_redist", "DirectX61", "DIRECTX", "DRIVERS", "ENG", "ATI.VXD")
    open(vxd, "wb").write(b"a longer vxd")                 # the folder changed
    probs = vsl.directx_problems(lib, req)
    assert probs and "ATI.VXD is 3 bytes, the folder has 12" in probs[0], probs
    lib = make_lib(tmp_path / "d")
    open(os.path.join(lib, "_redist", "DirectX61", "DIRECTX", "NEW.DLL"), "wb").write(b"x")
    probs = vsl.directx_problems(lib, req)
    assert probs and "does not list NEW.DLL" in probs[0], probs


def test_the_manifest_round_trips(tmp_path):
    lib = make_lib(tmp_path)
    folder = os.path.join(lib, "_redist", "DirectX61", "DIRECTX")
    data = open(os.path.join(folder, "DXCORE.LST"), "rb").read()
    ents, (count, total) = dxm.parse(data)
    assert count == 3 and total == len(b"MZdsetup") + len(b"vxd") + len(b"MZ")
    assert ("DRIVERS\\ENG\\ATI.VXD", 3) in ents            # backslashes, as Windows
    assert all(not r.upper().endswith("DXCORE.LST") for r, _ in ents)
    assert data.endswith(b"end\t3\t%d\r\n" % total)
    with pytest.raises(ValueError, match="cut short"):
        dxm.parse(data[:data.rindex(b"end")])                # a truncated read
    assert dxm.check(folder) == []


LST_PATHS = ["DXCORE.EXE", "DRIVERS\\ENG\\ATI.VXD", "DRIVERS/ENG/ATI.VXD", "a b\\c d.txt",
             "", "\\ROOT.DLL", "/ROOT.DLL", "C:\\X.DLL", "..\\X.DLL", "A\\..\\X.DLL",
             "A\\.\\X.DLL", ".", "..", "A\\\\X.DLL", "A\\", "X*.DLL", "X?.DLL", 'X".DLL',
             "X<.DLL", "X|.DLL", "TAB\tX", "A" * 199, "A" * 200, "A" * 201, "...", "..A", "A..",
             "A\\B\\C\\D\\E.DLL", "A\\B\\C\\D\\E\\F.DLL", "A/B/C/D/E/F.DLL"]
LST_LINES = ["7053745\tdirectx.cab", "7053745\tdirectx.cab\r", "12\tDRIVERS/ENG/X.VXD",
             "", "# comment", "end\t9\t8020197", "end\t9\t8020197\r", "end\t9", "end\t9\t1x",
             "end 9 8020197", "x12\tA.DLL", "12 A.DLL", "12\t", "12\t..\\A.DLL",
             "4294967295\tA.DLL", "4294967296\tA.DLL", "\tA.DLL"]


def _c_lst_answers(tmp_path):
    cc = shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler")
    src = tmp_path / "lstprobe.c"
    esc = lambda s: s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\r", "\\r") \
                     .replace("\t", "\\t").replace("\n", "\\n")
    body = ['#include <stdio.h>', '#include "%s"' % os.path.join(
        REPO, "agent", "shared", "dxprereq.h"),
        "int main(void){unsigned long a,b;char *p;char buf[512];int k;"]
    for t in LST_PATHS:
        body.append('printf("P %%d\\n", dx_lst_path_ok("%s"));' % esc(t))
    for t in LST_LINES:
        body.append('strcpy(buf, "%s"); a=b=0; p=0; k=dx_lst_line(buf,&a,&b,&p);'
                    'printf("L %%d %%lu %%lu %%s\\n", k, k>0?a:0UL, k==2?b:0UL, k==1?p:"-");' % esc(t))
    body.append("return 0;}")
    src.write_text("\n".join(body))
    exe = tmp_path / "lstprobe"
    subprocess.run([cc, "-std=c11", "-Wall", "-Werror", "-o", str(exe), str(src)], check=True)
    return subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.splitlines()


def _py_lst_line(t):
    try:
        ents, (count, total) = dxm.parse((t + "\nend\t0\t0\n").encode("latin-1")) \
            if not t.startswith("end") else dxm.parse(t.encode("latin-1"))
    except ValueError:
        return "L -1 0 0 -"
    line = t[:-1] if t.endswith("\r") else t
    if not line or line.startswith("#"):
        return "L 0 0 0 -"
    if t.startswith("end"):
        return "L 2 %d %d -" % (count, total)
    return "L 1 %d 0 %s" % (ents[0][1], ents[0][0])


def test_the_agent_and_the_publisher_read_the_manifest_alike(tmp_path):
    c = _c_lst_answers(tmp_path)
    py = ["P %d" % (1 if dxm.path_ok(t) else 0) for t in LST_PATHS] + \
         [_py_lst_line(t) for t in LST_LINES]
    assert c == py
    # and both say what the depth rule says (DXCORE wipes its copy to 5 parts)
    assert dxm.SEGS_MAX == 5
    assert dxm.path_ok("A\\B\\C\\D\\E.DLL") and not dxm.path_ok("A\\B\\C\\D\\E\\F.DLL")
    h = open(os.path.join(REPO, "agent", "shared", "dxprereq.h")).read()
    assert "#define DX_LST_SEGS_MAX %d" % dxm.SEGS_MAX in h


def test_a_redist_txt_the_agent_will_not_read_fails(tmp_path):
    """gs_slurp(path, 4096) returns NOTHING for a bigger file, so comments that
    grow past 4 KB silently stop every DirectX install while the file still
    parses here. The validator measures what the agent reads."""
    g = open(os.path.join(REPO, "agent", "src", "gamesync.c"), encoding="latin-1").read()
    i = g.index('"%s\\\\redist.txt"')
    assert "gs_slurp(path, %d)" % vsl.DX_REDIST_READ_BYTES in g[i:i + 300]
    body = "version\t4.06.02.0436\r\nrun\tDIRECTX\\DXCORE.EXE\r\nmax_os\twin9x\r\n"
    req = {"min_directx": "4.06.02.0436", "directx_redist": "DirectX61"}
    pad = "# " + "x" * 76 + "\r\n"
    fits = pad * ((vsl.DX_REDIST_READ_BYTES - len(body)) // len(pad)) + body
    assert len(fits) <= vsl.DX_REDIST_READ_BYTES
    assert vsl.directx_problems(make_lib(tmp_path / "a", redist_text=fits), req) == []
    big = pad * (vsl.DX_REDIST_READ_BYTES // len(pad) + 1) + body
    probs = vsl.directx_problems(make_lib(tmp_path / "b", redist_text=big), req)
    assert probs and "reads NONE" in probs[0]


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
SHARE_REDISTS = {   # every redist on the share, and the version it must install
    "DirectX61": "4.06.02.0436",
    "DirectX7": "4.07.00.0700",   # the Voodoo 2 kit is a DX7 driver (.243, 2026-12-15)
}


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
        "lstrlenA",
        # DXCORE 2's local copy: every one of these is in Windows 95's KERNEL32
        "CopyFileA", "CreateDirectoryA", "CreateProcessA", "DeleteFileA",
        "FindClose", "FindFirstFileA", "FindNextFileA", "GetCommandLineA",
        "GetDriveTypeA", "GetExitCodeProcess", "RemoveDirectoryA",
        "SetFileAttributesA", "WaitForSingleObject",
        # ...and its resumable read (a dropped SMB session is error 55, not EOF)
        "ReadFile", "SetFileTime", "SetLastError", "Sleep"}, imps["KERNEL32.DLL"]


def test_dxcore_never_runs_directsetup_from_a_network_path():
    """The local-copy decision comes BEFORE DSETUP.DLL is loaded, the copy is
    started with /local (so it cannot copy itself again), and the child's
    exit code is what DXCORE returns - the agent logs it."""
    src = open(DXCORE_C, encoding="latin-1").read()
    body = src[src.index("void __cdecl dxcoreStartup"):]
    assert body.index("dx_needs_local_copy(dir, type)") < body.index('"\\\\DSETUP.DLL"')
    assert body.index("dx_cmdline_has_local(GetCommandLineA())") < body.index("dx_needs_local_copy(dir, type)")
    assert "GetDriveTypeA(root)" in body
    run = src[src.index("static DXC_NOINLINE DWORD run_from_local_copy"):src.index("void __cdecl dxcoreStartup")]
    assert '\" /local"' in run                       # the child's marker
    assert "GetExitCodeProcess(pi.hProcess, &code)" in run and "return code;" in run
    # the copy does not stay behind - every wipe reaches as deep as a listed path may go
    assert run.count("wipe_tree(") == run.count("wipe_tree(top, DX_LST_SEGS_MAX)") == 5
    # DX 6.1's DSETUP32 wants a folder called DirectX at its root (-8 otherwise,
    # measured 2026-12-15): the copy keeps the redist folder's own name (never a
    # drive root's "D:"), and the child runs INSIDE it - DX7's DSETUP.DLL reads
    # the current directory and its redist is flat
    assert "join(local, top, leaf)" in run
    assert "leaf[i] != ':'" in run and 'leaf = "DIRECTX";' in run
    assert "CreateProcessA(NULL, cmd, NULL, NULL, FALSE, 0, NULL, local, &si, &pi)" in run
    # Win98's network client drops long SMB reads from the NAS (error 55): on
    # .243 every GAMESYNC run, and in the first DXCORE 2 rehearsal mid-tree. A
    # failed read reopens and RESUMES; a failed attempt starts the copy again.
    cp = src[src.index("static DXC_NOINLINE int copy_file_resume"):src.index("static DXC_NOINLINE HANDLE find_first_retry")]
    assert "SetFilePointer(hs, (LONG)done, NULL, FILE_BEGIN)" in cp and "Sleep(3000)" in cp
    assert "++tries > DXC_RETRIES" in cp
    assert "ERROR_HANDLE_EOF" in cp            # 0 bytes before the end is not the end
    assert "attempt >= 3" in run
    assert "CopyFileA" not in src.split("void __cdecl dxcoreStartup")[0]
    # it copies exactly what DXCORE.LST lists - never by listing the share (the
    # second rehearsal's listing ended at 771 of 1,469 files and looked whole)
    assert "read_list(lst)" in run and "copy_listed(dir, local, &bytes)" in run
    assert "a folder listing over this link" in run          # no list: refuse
    lst = src[src.index("static DXC_NOINLINE int copy_listed"):src.index("/* DirectSetup cannot install")]
    assert "dx_lst_line(line, &a, &b, &path)" in lst
    assert "copy_file_resume(s, d, &fd)" in lst
    assert "FindNextFileA" not in lst                         # no listing in the copy
    assert "a != (unsigned long)n || b != (unsigned long)*bytes" in lst
    assert "the list is stale" in lst                         # share size != listed
    # no CRT: a frame over 4 KB would need __chkstk_ms, which nothing provides
    assert "__chkstk" not in set().union(*pe_imports(DXCORE_EXE).values())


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


def test_dxcore_runs_on_a_p54c():
    """DXCORE runs on .243, a Pentium P54C: no CMOV, no FCOMI, no MMX. A default
    i686 mingw build uses CMOV, and a probe built that way died there with
    c000001d (2026-12-15). The build line says -march=i586, and the committed exe
    carries no P6/MMX/SSE instruction."""
    import re
    src = open(DXCORE_C, encoding="latin-1").read()
    m = re.search(r"\* Build .*?\n( \*   i686-w64-mingw32-gcc.*?)\n \* \(", src, re.S)
    assert m and "-march=i586" in m.group(1)
    od = shutil.which("i686-w64-mingw32-objdump")
    if not od:
        pytest.skip("no i686-w64-mingw32-objdump")
    dis = subprocess.run([od, "-d", DXCORE_EXE], capture_output=True, text=True, check=True).stdout
    bad = [l for l in dis.splitlines()
           if re.search(r"\t(cmov[a-z]*|fcmov[a-z]*|fcomip?|fucomip?|emms|movq|movd)\b|%x?mm[0-7]", l)]
    assert bad == [], "instructions a P54C does not have: %s" % bad[:5]


def _share_redist(name="DirectX61"):
    rd = os.path.join(os.path.dirname(SHARE_RD), name)
    if not os.path.isfile(os.path.join(SHARE_RD, "redist.txt")):
        pytest.skip("the share is not mounted (/mnt/retro-share)")
    return rd


def _ci(folder, name):
    """A file in a Windows folder, found case-insensitively (or None)."""
    for n in os.listdir(folder):
        if n.lower() == name.lower():
            return os.path.join(folder, n)
    return None


@pytest.mark.parametrize("name", sorted(SHARE_REDISTS))
def test_the_share_redist_runs_dxcore_not_dxsetup(name):
    import hashlib
    rd = _share_redist(name)
    r = vsl.dx_redist_parse(open(os.path.join(rd, "redist.txt"), encoding="latin-1").read())
    assert r, "share redist.txt does not parse"
    assert r["version"] == SHARE_REDISTS[name], r
    assert r["max_os"] == "win9x", r
    prog = r["run"].split()[0]
    assert prog.upper() == "DIRECTX\\DXCORE.EXE", r["run"]
    assert "DXSETUP" not in r["run"].upper()
    pub = _ci(os.path.join(rd, "DIRECTX"), "DXCORE.EXE")
    assert pub, "no DXCORE.EXE in %s" % rd
    md5 = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()
    assert md5(pub) == md5(DXCORE_EXE), "the published DXCORE.EXE is not the committed build"
    # it needs DSETUP.DLL beside it, exactly where DXSETUP looks first
    assert _ci(os.path.join(rd, "DIRECTX"), "DSETUP.DLL")
    # and the list of what it copies, matching the folder as published
    assert dxm.check(os.path.join(rd, "DIRECTX")) == []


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


def test_gate_lint_knows_the_directx_prerequisite_keys(tmp_path, capsys):
    """min_directx / directx_redist are GAMESYNC's (agent 1.103.0,
    agent/shared/dxprereq.h), not the gate's - and the gate's lint called both
    "unknown key ... (ignored by both implementations)" on every title carrying
    one: 12 warnings on 2026-12-15, the noise that trains people to ignore a lint.
    It must still warn on a key that nothing reads."""
    import argparse
    import json
    import sys
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    from gamegate import gamegate
    t = tmp_path / "lib" / "HalfLife1"
    t.mkdir(parents=True)
    (t / "hl.exe").write_bytes(b"MZ")
    (t / "launch.txt").write_bytes(b"hl.exe\tHalf-Life\thl.exe\r\n")
    (t / "requires.json").write_text(json.dumps({
        "requirements_version": 1, "title": "HalfLife1", "min_directx": "4.07.00.0700",
        "directx_redist": "DirectX7", "min_glide_typo": 1}))
    gamegate.cmd_lint(argparse.Namespace(library=str(tmp_path / "lib")))
    out = capsys.readouterr().out
    assert "'min_directx'" not in out and "'directx_redist'" not in out
    assert "unknown key 'min_glide_typo'" in out     # a check that never fires is a lie
