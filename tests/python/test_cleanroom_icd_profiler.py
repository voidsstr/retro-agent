"""voodoo-cleanroom ICD 0.1.67: the opt-in render-thread sampler (fxprof.c).

The V5 6000 is CPU-bound with four chips (Quake II ~215 fps at 640x480 and at
320x240 alike), and XP ships no profiler, so the ICD samples its own render
thread when RETROGL_PROF names an output file. Two properties matter enough to
pin:

* it is INERT unless asked for - a benchmark row must never carry a sampler;
* while the render thread is suspended the sampler calls only kernel entry
  points and a static table. A malloc, a printf or a loader call there can
  wait on a lock the suspended thread holds, and the game deadlocks.

The host half, scripts/benchmarks/icdprof.py, names the functions.
"""
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / "voodoo-cleanroom" / "patches" / "mesafx-voodoo2-icd.patch"


def _hunk(name):
    text = PATCH.read_text(errors="replace")
    m = re.search(rf"^diff --git a/{re.escape(name)} .*?(?=^diff --git |\Z)", text, re.S | re.M)
    assert m, f"{name} is not in the ICD patch"
    return m.group(0)


def _added(hunk):
    return "\n".join(l[1:] for l in hunk.splitlines() if l.startswith("+") and not l.startswith("+++"))


def test_sampler_is_inert_unless_retrogl_prof_is_set():
    src = _added(_hunk("src/mesa/drivers/glide/fxprof.c"))
    start = src.split("fxProfStart(void)", 1)[1].split("\n}", 1)[0]
    assert 'getenv("RETROGL_PROF")' in start
    assert start.index('getenv("RETROGL_PROF")') < start.index("CreateThread")


def test_sampler_loop_touches_nothing_that_takes_a_user_mode_lock():
    src = _added(_hunk("src/mesa/drivers/glide/fxprof.c"))
    loop = src.split("prof_main(LPVOID unused)", 1)[1].split("\n}", 1)[0]
    add = src.split("prof_add(DWORD eip)", 1)[1].split("\n}", 1)[0]
    for body in (loop, add):
        for banned in ("malloc", "printf", "fopen", "rgl_log", "LoadLibrary", "GetModuleFileName",
                       "VirtualQuery", "new ", "realloc"):
            assert banned not in body, f"{banned} inside the sampling path"
    assert "SuspendThread" in loop and "ResumeThread" in loop and "GetThreadContext" in loop


def test_hooks_are_where_the_render_thread_and_exit_are():
    wgl = _added(_hunk("src/mesa/drivers/glide/fxwgl.c"))
    api = _added(_hunk("src/mesa/drivers/glide/fxapi.c"))
    assert "fxProfStart();" in wgl and "fxProfFrame();" in wgl
    assert "fxProfStop();" in api
    mk = _hunk("src/mesa/Makefile.mgw")
    assert "+\tdrivers/glide/fxprof.c \\" in mk


def _icdprof():
    sys.path.insert(0, str(ROOT / "scripts" / "benchmarks"))
    spec = importlib.util.spec_from_file_location("icdprof", ROOT / "scripts" / "benchmarks" / "icdprof.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_icdprof_names_functions_in_our_modules_and_totals_the_rest():
    ip = _icdprof()
    text = ("# retrogl fxprof v1 samples=10 idle=5 dropped=0\n"
            "6fc825f8 4 6fc80000 C:\\Games\\Quake2Complete\\glide3x.dll\n"
            "6fcb09a4 3 6fc80000 C:\\Games\\Quake2Complete\\glide3x.dll\n"
            "0040120a 3 00400000 C:\\Games\\Quake2Complete\\quake2.exe\n")
    hdr, rows = ip.parse_profile(text)
    assert hdr == {"samples": 10, "idle": 5, "dropped": 0}
    tables = {"glide3x.dll": [(0x25f0, "_grGlideInit@0"), (0x309a0, "_hwcIdleHardwareWithTimeout")]}
    total, per_mod, per_fn = ip.summarize(rows, tables)
    assert total == 10
    assert per_mod["glide3x.dll"] == 7 and per_mod["quake2.exe"] == 3
    assert per_fn["glide3x.dll!_grGlideInit@0"] == 4
    assert per_fn["glide3x.dll!_hwcIdleHardwareWithTimeout"] == 3
    assert per_fn["quake2.exe!?"] == 3
    assert "70.0 %" in ip.report(hdr, rows, tables)


def test_icdprof_reads_the_frame_gated_header_and_still_reads_the_old_one():
    """A candidate ICD with RETROGL_PROF_FRAME (0.1.101-cull1, 2026-12-19) adds
    frame_ms/frames_kept/frames_long to the header line: it keeps only the
    samples of frames that took at most frame_ms, so RtCW's loading screens no
    longer count as busy. The old header must keep parsing to the same dict."""
    ip = _icdprof()
    hdr, _ = ip.parse_profile("# retrogl fxprof v1 samples=812 idle=4100 dropped=0 frame_ms=30"
                              " frames_kept=421 frames_long=9\n")
    assert hdr == {"samples": 812, "idle": 4100, "dropped": 0,
                   "frame_ms": 30, "frames_kept": 421, "frames_long": 9}
    hdr, _ = ip.parse_profile("# retrogl fxprof v1 samples=10 idle=5 dropped=0\n")
    assert hdr == {"samples": 10, "idle": 5, "dropped": 0}


def test_icdprof_exports_name_addresses_by_the_dlls_own_export_table():
    """--exports (2026-12-20): kernel32's TlsGetValue was 3.4% of an RtCW frame
    on .124 and read as `kernel32.dll!?` until the export table was consulted;
    on .243 the MiniGL, DirectSound and kernel32 have no symbols either. The
    reader is checked against nm on a DLL built here: two exports, one of them
    forwarded (a forward has no code, so it must not become a symbol)."""
    import shutil
    import subprocess
    import tempfile
    ip = _icdprof()
    cc = shutil.which("i686-w64-mingw32-gcc")
    nm = shutil.which("i686-w64-mingw32-nm")
    if not cc or not nm:
        import pytest
        pytest.skip("mingw i686 toolchain absent - --exports NOT checked")
    with tempfile.TemporaryDirectory() as d:
        c, defs, dll = Path(d) / "t.c", Path(d) / "t.def", Path(d) / "t.dll"
        c.write_text("__declspec(dllexport) int alpha(int x) { return x * 3 + 1; }\n"
                     "__declspec(dllexport) int beta(int x) { return x - 7; }\n"
                     "int __stdcall DllMain(void *h, unsigned r, void *p) { return 1; }\n")
        defs.write_text("EXPORTS\n alpha\n beta\n gamma = kernel32.GetTickCount\n")
        r = subprocess.run([cc, "-shared", "-O1", "-o", str(dll), str(c), str(defs)],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        data = dll.read_bytes()
        nmout = subprocess.run([nm, str(dll)], capture_output=True, text=True).stdout
    ex = ip.pe_exports(data)
    names = {n for _, n in ex}
    assert names == {"export:alpha", "export:beta"}, ex
    import struct
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    want = {m.group(2): int(m.group(1), 16) - base
            for m in re.finditer(r"^([0-9a-f]+) T _(alpha|beta)$", nmout, re.M)}
    assert {n[7:]: rva for rva, n in ex} == want
    rows = [(base + want["beta"] + 2, 5, base, "t.dll"), (base + want["alpha"], 1, base, "t.dll")]
    _, _, per_fn = ip.summarize(rows, {"t.dll": ex})
    assert per_fn["t.dll!~beta"] == 5 and per_fn["t.dll!~alpha"] == 1
