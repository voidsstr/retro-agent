"""voodoo-cleanroom/voodoo2/tools/pe_rebase_cmp.py: the same DLL linked at another base reads as the
same DLL, and a real change still shows (2026-12-24, Voodoo 2 lane tooling).

The V2 build links with --enable-auto-image-base inside the fork tree, so the image base - and
every absolute address, and the md5 - depends on the checkout's path: fork e2706dd rebuilt in a
new worktree gave bbb0a00f, not the deployed cff8df2d. The tool moves a candidate to the
reference's base with the candidate's own .reloc table. Moved that way, the rebuild IS cff8df2d,
and the grLfbReadRegion fix (fork efde34c) differs from it in two bytes: the displacement and the
PE checksum.

Built here from two tiny DLLs that import a kernel32 function and address a global by absolute
address, linked with mingw at two bases. pefile's relocate_image() image saved with write() would
call the second link different: write() stores pefile's adjusted import entries, and 84 bytes of
.idata differ (its __data__ matches). SKIPS loudly with no mingw or no pefile.
"""
import importlib.util
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[2] / "voodoo-cleanroom/voodoo2/tools/pe_rebase_cmp.py"
CC = shutil.which("i686-w64-mingw32-gcc")

SRC = r'''
#include <windows.h>
static volatile int g_count;
static const char *g_names[] = { "one", "two", "three" };
__declspec(dllexport) int __stdcall tick(int i) {
  g_count += (int)GetTickCount() & 1;                  /* an import, and a global by address */
  return g_count + (int)(g_names[i % 3][0]) + K;
}
BOOL WINAPI DllMain(HINSTANCE h, DWORD r, LPVOID p) { return TRUE; }
'''


def _tool():
    pytest.importorskip("pefile", reason="pefile absent - pe_rebase_cmp NOT checked")
    spec = importlib.util.spec_from_file_location("pe_rebase_cmp", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _dll(d, name, base, k):
    if not CC:
        pytest.skip("i686-w64-mingw32-gcc absent - pe_rebase_cmp NOT checked")
    sub = Path(d) / name                 # every link is "probe.dll": the export directory
    sub.mkdir()                          # records the file name, and a name is not a base
    c = sub / "probe.c"
    c.write_text(SRC.replace(" K;", " %d;" % k))
    out = sub / "probe.dll"
    r = subprocess.run([CC, "-O1", "-shared", "-s", str(c), "-o", str(out),
                        "-Wl,--image-base=%#x" % base, "-Wl,--no-insert-timestamp"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out.read_bytes()


def test_the_same_dll_at_another_base_is_identical_once_moved():
    t = _tool()
    with tempfile.TemporaryDirectory() as d:
        a = _dll(d, "a", 0x10000000, 7)
        b = _dll(d, "b", 0x20000000, 7)
        assert a != b                                    # the base alone changes the bytes
        moved, applied, diffs = t.compare(a, b)
        assert applied > 0
        assert diffs == [] and moved == a


def test_a_real_change_still_shows_after_the_move():
    t = _tool()
    with tempfile.TemporaryDirectory() as d:
        a = _dll(d, "a", 0x10000000, 7)
        c = _dll(d, "c", 0x20000000, 9)                  # one immediate changed
        moved, applied, diffs = t.compare(a, c)
        assert 1 <= len(diffs) <= 3                      # the immediate (and the PE checksum)
        assert any(r == 7 and m == 9 for _, r, m in diffs)


def test_the_cli_exit_codes_say_which_case_it_is():
    _tool()
    with tempfile.TemporaryDirectory() as d:
        pa, pb, pc = (Path(d) / n for n in ("a.dll", "b.dll", "c.dll"))
        pa.write_bytes(_dll(d, "a", 0x10000000, 7))
        pb.write_bytes(_dll(d, "b", 0x20000000, 7))
        pc.write_bytes(_dll(d, "c", 0x20000000, 9))
        run = lambda *x: subprocess.run(["python3", str(TOOL), *map(str, x)], capture_output=True, text=True)
        same, changed = run(pa, pb), run(pa, pc)
        assert same.returncode == 0 and "IDENTICAL" in same.stdout
        assert changed.returncode == 1 and "byte(s) differ after the move" in changed.stdout
        assert run(pa, Path(d) / "a" / "probe.c").returncode == 2   # not a PE / another size
