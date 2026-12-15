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
        "run\tDIRECTX\\DXSETUP.EXE /silent\r\n"
        "max_os\twin9x\r\n")


def make_lib(tmp_path, redist_text=RD61, with_exe=True):
    r = tmp_path / "_redist" / "DirectX61"
    (r / "DIRECTX").mkdir(parents=True)
    (r / "redist.txt").write_text(redist_text, newline="")
    if with_exe:
        (r / "DIRECTX" / "dxsetup.exe").write_bytes(b"MZ")   # case differs on purpose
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
