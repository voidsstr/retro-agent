"""g2shot: the frame-capture proxy that lets ANY Glide 2 DLL be photographed on the Voodoo 2
(2026-12-21, Voodoo 2 lane, voodoo-cleanroom/voodoo2/tools/g2shot, and v2run.py --stage).

Why it exists: three 3dfx MiniGL builds (1.45, 1.48, SiN's) drew magenta stripes over Quake II's
damage tint on OUR Glide 2 in the same three frames, where Quake II's own MiniGL did not. Whose
bug that is depends on what 3dfx's own Glide draws in those frames - and only our Glide carried a
frame capture (FX_V2_SHOT). g2shot is a glide2x.dll whose every export jumps into the renamed 3dfx
DLL (G2STOCK.DLL, a static import), except grBufferSwap, which photographs the back buffer first.

What must hold:
- the capture writes the same BMP our Glide's v2shot.h writes, byte for byte, so frames compare
  pixel for pixel - the 565 widening and the header are checked against v2shot.h's own code;
- the generator refuses a list that lacks the four functions the proxy calls itself;
- the stubs jump through dlltool's slot name (__imp_ + "_" + the .def name) - the first build
  referenced one underscore too few and every stub was unresolved;
- v2run.py --stage refuses a name that would replace the game's own drivers, a path, a non-DLL.
"""
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
G2 = V2 / "tools" / "g2shot"


def _gen():
    spec = importlib.util.spec_from_file_location("g2gen", G2 / "gen.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def v2():
    sys.path.insert(0, str(V2))
    sys.path.insert(0, str(ROOT / "scripts" / "benchmarks"))
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("v2run", V2 / "v2run.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:  # pragma: no cover
        pytest.skip(f"v2run.py does not import here ({e}) - NOT checked")
    return m


def test_the_export_list_is_glide2_and_names_what_the_proxy_calls():
    names = _gen().load(G2 / "exports.txt")
    assert len(names) == 163                       # 3dfx's 3.02.02 glide2x.dll, md5 33688d39
    for n in ("_grBufferSwap@4", "_grLfbReadRegion@28", "_grSstScreenWidth@0", "_grSstScreenHeight@0",
              "_grSstWinOpen@28", "_grDrawTriangle@12", "_grGlideShutdown@0"):
        assert n in names


def test_generator_refuses_a_list_without_the_functions_it_calls(tmp_path):
    g = _gen()
    p = tmp_path / "e.txt"
    p.write_text("_grDrawTriangle@12\n_grSstWinOpen@28\n")
    with pytest.raises(SystemExit):
        g.load(p)
    p.write_text("_grBufferSwap@4\n_grLfbReadRegion@28\n_grSstScreenWidth@0\n_grSstScreenHeight@0\n"
                 "not a name\n")
    with pytest.raises(SystemExit):
        g.load(p)


def test_stubs_use_dlltools_slot_names_and_swap_is_ours():
    g = _gen()
    names = g.load(G2 / "exports.txt")
    s = g.stubs(names)
    assert "jmp\t*__imp___grDrawTriangle@12" in s      # __imp_ + "_" + "_grDrawTriangle@12"
    assert "jmp\t*__imp____pciFetchRegister@16" in s   # a name that already starts with "__"
    assert "_grBufferSwap@4" not in s                  # swap is not a stub
    d = g.proxy_def(names)
    assert "    _grBufferSwap@4 = g2s_swap@4" in d
    assert sum(1 for l in d.splitlines() if " = g2s_" in l) == 163
    sd = g.stock_def(names)
    assert 'LIBRARY "G2STOCK.DLL"' in sd and sd.count("\n_") == 163


def test_proxy_reads_the_back_buffer_before_calling_3dfxs_swap():
    c = (G2 / "g2shot.c").read_text()
    body = c.split("g2s_swap(int interval)", 1)[1]
    assert body.index("g2s_capture(n)") < body.index("g2s_real_swap(interval)")
    assert re.search(r"g2s_real_read\(GR_BUFFER_BACKBUFFER, 0, 0, w, h, w \* 2UL, g2s_px\)", c)
    assert '__asm__("__imp___grBufferSwap@4")' in c
    # no C runtime, and nothing loaded inside DllMain
    assert "malloc" not in c and "LoadLibrary" not in c
    dm = c.split("DllMain(", 1)[1]
    assert set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", dm.split("return TRUE", 1)[0])) <= {
        "HINSTANCE", "DWORD", "LPVOID", "void", "if", "DisableThreadLibraryCalls"}


def test_bmp_matches_our_glides_v2shot_byte_for_byte():
    cc = shutil.which("gcc")
    if not cc:
        pytest.skip("gcc absent - g2shot's BMP NOT checked")
    sys.path.insert(0, str(ROOT / "tests" / "python"))
    import fork_source_support as fss
    fork, _, why = fss.v2_fork(ROOT)
    if fork is None:
        pytest.skip(why + " - g2shot vs v2shot NOT checked")
    v2shot = fork / "swlibs" / "fxmisc" / "v2shot.h"
    c = (G2 / "g2shot.c").read_text()
    # the proxy's row conversion and header, lifted out of g2s_capture into a host function
    conv = re.search(r"(for \(x = 0; x < w; x\+\+\) \{.*?\n                \})", c, re.S).group(1)
    hdr = re.search(r"(for \(i = 0; i < 54; i\+\+\) hdr\[i\] = 0;.*?g2s_put32\(hdr, 42, 2835UL\);)", c, re.S).group(1)
    put32 = re.search(r"(static void\ng2s_put32.*?\n\})", c, re.S).group(1)
    rowb = re.search(r"(static unsigned long g2s_row_bytes[^\n]*)", c).group(1)
    drv = r"""
#include <stdio.h>
#include <string.h>
#include "%s"
%s
%s
static void proxy_row(const unsigned short *src, unsigned long w, unsigned char *d0) {
    unsigned long x, rb = g2s_row_bytes(w); unsigned char *d = d0;
    %s
    while (d < d0 + rb) *d++ = 0;
}
static void proxy_hdr(unsigned char *hdr, unsigned long w, unsigned long h) {
    unsigned long rb = g2s_row_bytes(w); int i;
    %s
}
int main(void) {
    unsigned short px[7]; unsigned char a[64], b[64], ha[54], hb[54]; unsigned long w; int i, bad = 0;
    for (i = 0; i < 7; i++) px[i] = (unsigned short)(0x1234u * (unsigned)(i + 1) ^ 0xf81fu);
    px[0] = 0xffff; px[1] = 0;
    for (w = 1; w <= 7; w++) {
        memset(a, 0xaa, sizeof a); memset(b, 0x55, sizeof b);
        v2shot_565_row(px, w, a); proxy_row(px, w, b);
        if (memcmp(a, b, v2shot_row_bytes(w))) bad++;
        v2shot_bmp_header(ha, w, 3); proxy_hdr(hb, w, 3);
        if (memcmp(ha, hb, 54)) bad++;
    }
    printf("%%d\n", bad); return 0; }
""" % (v2shot, rowb, put32, conv, hdr)
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "t.c"
        src.write_text(drv)
        exe = Path(d) / "t"
        r = subprocess.run([cc, "-O1", "-w", str(src), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout.strip()
    assert out == "0"


def test_v2run_stage_accepts_g2stock_and_refuses_the_games_drivers(v2, tmp_path):
    dll = tmp_path / "GLIDE2X.DLL"
    dll.write_bytes(b"MZ" + bytes(62))
    name, data, src = v2.extra_stage("G2STOCK.DLL=%s" % dll)
    assert name == "G2STOCK.DLL" and data[:2] == b"MZ" and src == str(dll)
    for bad in ("glide2x.dll", "GLIDE3X.DLL", "3dfxgl.dll", "ref_gl.dll", "gamex86.dll", "..\\x.dll",
                "C:\\x.dll", "toolongname.dll", "x.exe"):
        with pytest.raises(ValueError):
            v2.extra_stage("%s=%s" % (bad, dll))
    with pytest.raises(ValueError):
        v2.extra_stage("G2STOCK.DLL")                 # no file
    txt = tmp_path / "x.txt"
    txt.write_bytes(b"hello")
    with pytest.raises(ValueError):
        v2.extra_stage("G2STOCK.DLL=%s" % txt)        # not a DLL
