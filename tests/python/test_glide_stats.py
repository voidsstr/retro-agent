"""Our h5 Glide's FX_GLIDE_STATS (fork voidsstr/retro3dfx-glide, branch
retro3dfx-stats off 104fa84, 2026-12-15; clean-room lane).

FX_GLIDE_STATS=<file> makes the h5 Glide append ONE line of JSON per fullscreen
session (grSstWinOpen .. grSstWinClose; at DLL_PROCESS_DETACH if never closed):
mode, frames, wall clock, and totals + per-frame averages of triangles by path,
software culls, vertices and vertex bytes, command-FIFO bytes (exact across
wraps), MakeRoom / swap-throttle / grFinish waits in rdtsc cycles and ms,
texture downloads, _grValidateState calls and status reads. It is the
measurement behind the Quake III 1024x768x32 card/bus-bound question (97.5 fps
against GamersNexus' 115.5).

tests/native/test_glide_stats.c pins the accounting helpers value by value.
This file pins what that cannot see:

- the line is JSON a real parser accepts, its per-frame averages are the
  totals over the frames, and the triangle partition adds up - for a
  simulated session built through the same helpers the hooks call;
- OFF MEANS OFF: every hook outside gstats.c is compiled only under
  `#if GLIDE_STATS`; the session flag is set in exactly one place, after the
  process-environment read; FX_GLIDE_STATS is read with plain getenv (never
  hwcGetenv's registry fallback); the hot-path hooks are one test of
  _grStatsOn - checked in the source AND in the i686 object code
  (grDrawTriangle keeps its tail call into the setup proc);
- gstats.o imports nothing the DLL did not already import (QueryPerformance*
  through GetProcAddress, no printf family, no strrchr);
- every edited file still compiles for i686 in both h5 variants.

Reads the fork clone under voodoo-cleanroom/build/ (gitignored; the main
tree's when a worktree has none) and SKIPS loudly when it has no gstats.h.
The i686 checks skip loudly without the mingw cross compiler. A missing host
C compiler FAILS: the JSON would go unchecked.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

CR = Path(__file__).resolve().parents[2] / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
TREE = next((p / "build/retro3dfx-glide/glide3x/h5" for p in (CR, MAIN_CR)
             if (p / "build/retro3dfx-glide/glide3x/h5/glide3/src/gstats.h").is_file()), None)
SRC = TREE / "glide3/src" if TREE else None
I686 = shutil.which("i686-w64-mingw32-gcc")
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")
NM = shutil.which("i686-w64-mingw32-nm")

# glide3x/h5/glide3/src/Makefile.mingw CDEFS for a release h5 build, plus
# build-stack.sh's OPTFLAGS (as tests/python/test_h5_glide_trace.py)
CDEFS = ("-D__WIN32__ -DFX_DLL_ENABLE -DHWC_ACCESS_DDRAW=1 -DHWC_EXT_INIT=1 -DGLIDE_ALT_TAB=1 "
         "-DBETA=1 -DHWC_MINIVDD_HACK=1 -DWIN40COMPAT=1 -DWINXP_ALT_TAB_FIX=1 "
         "-DWINXP_SAFER_ALT_TAB_FIX=1 -DNEED_MSGFILE_ASSIGN -UWINNT -DGLIDE3 -DGLIDE3_ALPHA "
         "-DGLIDE_HW_TRI_SETUP=1 -DGLIDE_INIT_HWC -DGLIDE_PACKED_RGB=0 "
         "-DGLIDE_PACKET3_TRI_SETUP=1 -DGLIDE_TRI_CULLING=1 -DUSE_PACKET_FIFO=1 "
         "-DGLIDE_CHECK_CONTEXT -DH3 -DFX_GLIDE_H5_CSIM=1 -DFX_GLIDE_NAPALM=1 "
         "-DGLIDE_PLUG -DGLIDE_SPLASH").split()
OPT = "-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse".split()
VARIANTS = {"c": ["-DGLIDE_USE_C_TRISETUP"],                              # what .124 runs
            "x86": ["-DGL_AMD3D", "-DGL_MMX", "-DGL_SSE", "-DGL_X86"]}
HOOKED = ("distate.c", "distrip.c", "ditex.c", "fifo.c", "gaa.c", "gdraw.c", "gglide.c",
          "glfb.c", "gpci.c", "gsst.c", "gtexdl.c")


def _need_tree():
    if TREE is None:
        pytest.skip("retro3dfx-glide clone without glide3x/h5/glide3/src/gstats.h (branch "
                    "retro3dfx-stats) - FX_GLIDE_STATS was NOT checked")


def _src(name):
    _need_tree()
    return (SRC / name).read_text(encoding="latin-1")


def _host_cc():
    for cand in (os.environ.get("CC"), "gcc", "cc", "clang"):
        if cand and shutil.which(cand):
            return cand
    return None


def _blank(text):
    """text with comments and string/char literals blanked (offsets kept)."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif text[i] in "\"'":
            j = i + 1
            while j < n and text[j] != text[i]:
                j += 2 if text[j] == "\\" else 1
            j += 1
        else:
            i += 1
            continue
        for k in range(i, min(j, n)):
            if out[k] != "\n":
                out[k] = " "
        i = j
    return "".join(out)


def _func(text, header):
    """The body of the C function whose definition contains `header`."""
    s = text.index(header)
    b = _blank(text)
    o = b.index("{", s)
    depth = 0
    for i in range(o, len(b)):
        depth += {"{": 1, "}": -1}.get(b[i], 0)
        if depth == 0:
            return text[o:i + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


# ---- the line is JSON, and it adds up ------------------------------------------------

DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define GRST_IMPLEMENTATION
#include "gstats.h"

#define FSTART 0x10000000UL

/* A session built through the helpers the hooks call: per frame 300 direct
 * grDrawTriangle calls (one in ten backfacing), a 60-vertex GR_TRIANGLES
 * array (20 triangles, each then through grDrawTriangle), a 22-vertex strip,
 * a quad fan, one MakeRoom wait of 3 polls; a FIFO wrap every 7th frame;
 * 64 KB of texels in frame 1 only; the throttle spins on odd frames. */
int main(int argc, char **argv)
{
    static GrStatsState s;
    static char line[GRST_LINE_MAX];
    grst_report r;
    int i, k, n;
    const int frames = atoi(argv[1]);

    memset(&r, 0, sizeof(r));
    r.end = "close"; r.exe = "quake3.exe"; r.trisetup = "c"; r.pid = 4242;
    r.year = 2026; r.month = 12; r.day = 15; r.hour = 1; r.minute = 2; r.second = 3;
    r.width = 1024; r.height = 768; r.bpp = 32; r.aaSamples = 1; r.chips = 4;
    r.sli = 4; r.buffers = 3; r.refreshHz = 75; r.fifoSize = 0xFF000;
    r.tscHz = 2000000000ULL; r.tscHzSession = 2000001000ULL;
    s.tscOk = 1;
    grst_fifo_start(&s, FSTART + 0x400);
    for (i = 0; i < frames; i++) {
        for (k = 0; k < 300; k++)
            grst_tri_result(&s, (k % 10 == 0) ? -1 : 1, 1, 36);
        grst_vertex_array(&s, GRST_MODE_TRIANGLES, 60, 36, 0);
        for (k = 0; k < 20; k++)
            grst_tri_result(&s, 1, 1, 36);
        grst_vertex_array(&s, GRST_MODE_TRIANGLE_STRIP, 22, 36, 0);
        grst_vertex_array(&s, GRST_MODE_TRIANGLE_FAN, 4, 36, 0);
        grst_room_wait(&s, 50000, 3, 0);
        if (i % 7 == 0)
            grst_fifo_wrap(&s, FSTART + 0xFF000 - 8, 0, FSTART);
        if (i == 0)
            grst_texels(&s, 65536);
        grst_swap_wait(&s, 20000, (unsigned long) (i & 1));
        grst_frame_end(&s);
    }
    r.wallUs = (grst_u64) frames * 10256;
    r.fifoBytes = grst_fifo_total(&s, FSTART + 0x8000);
    grst_session_end(&s);
    n = grst_format_line(line, sizeof(line), &r, &s);
    if (n < 0)
        return 3;
    fwrite(line, 1, (size_t) n, stdout);
    return 0;
}
"""


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    _need_tree()
    cc = _host_cc()
    assert cc, ("no host C compiler (tried $CC, gcc, cc, clang) - the FX_GLIDE_STATS line "
                "would go unparsed; install one rather than skipping")
    d = tmp_path_factory.mktemp("gstats")
    (d / "driver.c").write_text(DRIVER)
    exe = d / "driver"
    r = subprocess.run([cc, "-std=c11", "-O1", "-Wall", "-Werror", f"-I{SRC}",
                        str(d / "driver.c"), "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    return exe


METRICS = set("""
tris_total tris_drawtri tris_array tris_strip tris_fan tris_other tris_other_polygon
tris_other_aa tris_culled tris_culled_backface tris_culled_zero_area tris_lost_context
verts tri_packets vertex_bytes points lines
fifo_bytes fifo_wraps fifo_room_waits fifo_room_spins fifo_room_polls
fifo_room_wait_cycles fifo_room_wait_ms
swap_waits swap_polls swap_wait_cycles swap_wait_ms
idle_waits idle_busy_polls idle_wait_cycles idle_wait_ms
texdl_mipmap texdl_level texdl_partial texdl_rowext texdl_table texdl_table_partial
texdl_table_ext texdl_table_partial_ext texdl_tiled texdl_texel_bytes texdl_table_loads
texdl_table_bytes
validate_state validate_regs status_reads lfb_locks
""".split())
SCALARS = set("""
glide_stats end exe pid start trisetup width height bpp aa_samples chips sli buffers
refresh_hz fifo_size frames seconds fps tsc tsc_hz tsc_hz_session
fifo_ptr_backwards fifo_wedge_breaks swap_wedge_breaks idle_wedge_breaks
texdl_frames texdl_last_frame texdl_max_frame_bytes
""".split())


def _line(exe, frames):
    r = subprocess.run([str(exe), str(frames)], capture_output=True)
    assert r.returncode == 0, r
    raw = r.stdout
    assert raw.endswith(b"\n") and raw.count(b"\n") == 1, "one line"
    assert all(b < 0x80 for b in raw), "ASCII"
    return raw, json.loads(raw)


def test_the_line_is_json_and_every_per_frame_value_is_total_over_frames(driver):
    frames = 1260
    raw, j = _line(driver, frames)
    assert j["glide_stats"] == 1 and j["end"] == "close" and j["exe"] == "quake3.exe"
    assert j["frames"] == frames and j["trisetup"] == "c" and j["tsc"] is True
    assert (j["width"], j["height"], j["bpp"], j["chips"], j["sli"], j["fifo_size"]) == \
        (1024, 768, 32, 4, 4, 0xFF000)
    metrics = {k: v for k, v in j.items() if isinstance(v, dict)}
    # the schema the analysis tooling reads: a change here is a format change
    assert set(metrics) == METRICS, (sorted(set(metrics) - METRICS), sorted(METRICS - set(metrics)))
    assert set(j) - set(metrics) == SCALARS, sorted((set(j) - set(metrics)) ^ SCALARS)
    for k, v in metrics.items():
        assert set(v) == {"total", "per_frame"}, k
        assert abs(v["per_frame"] - v["total"] / frames) <= 0.001 + 1e-9, (k, v)
    # wall clock 1260 x 10256 us
    assert j["seconds"] == round(frames * 10256 / 1e6, 3)
    assert abs(j["fps"] - frames / (frames * 10256 / 1e6)) <= 0.001


def test_the_triangle_partition_vertices_and_bytes_add_up(driver):
    frames = 30
    _, j = _line(driver, frames)
    t = lambda k: j[k]["total"]  # noqa: E731
    assert t("tris_drawtri") == 300 * frames            # the array's 20 are not direct calls
    assert t("tris_array") == 20 * frames
    assert t("tris_strip") == 20 * frames and t("tris_fan") == 2 * frames
    assert t("tris_other") == t("tris_other_polygon") + t("tris_other_aa") == 0
    assert t("tris_total") == t("tris_drawtri") + t("tris_array") + t("tris_strip") + \
        t("tris_fan") + t("tris_other")
    assert t("tris_culled") == t("tris_culled_backface") == 30 * frames
    sent = (270 + 20) * frames
    assert t("verts") == 3 * sent + (22 + 4) * frames
    assert t("tri_packets") == sent + (2 + 1) * frames  # 22 vertices = two 15-vertex packets
    assert t("vertex_bytes") == sent * (4 + 3 * 36) + frames * ((2 * 4 + 22 * 36) + (4 + 4 * 36))
    wraps = len(range(0, frames, 7))
    assert t("fifo_wraps") == wraps
    assert t("fifo_bytes") == (0xFF000 - 8 - 0x400) + (wraps - 1) * (0xFF000 - 8) + 0x8000
    assert j["fifo_ptr_backwards"] == 0
    assert t("fifo_room_waits") == t("fifo_room_spins") == frames
    assert t("fifo_room_polls") == 3 * frames
    assert j["fifo_room_wait_ms"]["total"] == round(50000 * frames / 2e9 * 1000, 3)
    assert t("swap_waits") == frames // 2 and t("swap_polls") == frames + frames // 2
    assert (j["texdl_frames"], j["texdl_last_frame"], j["texdl_max_frame_bytes"]) == (1, 1, 65536)
    assert t("texdl_texel_bytes") == 65536


def test_a_session_without_frames_says_null_not_a_division(driver):
    _, j = _line(driver, 0)
    assert j["frames"] == 0 and j["seconds"] is None and j["fps"] is None
    assert all(v["per_frame"] is None for v in j.values() if isinstance(v, dict))


# ---- off means off ----------------------------------------------------------------------

STATS_REF = re.compile(r"\b(_grStats\w*|grst_\w+|GRST_\w+|GR_STATS_ON)\b")


def _if_stats_lines(text):
    """Line numbers (1-based) inside an `#if GLIDE_STATS` region, nesting kept."""
    inside, stack = set(), []
    for no, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if re.match(r"#\s*if(n?def)?\b", s):
            stack.append(bool(re.match(r"#\s*if\s+GLIDE_STATS\b", s)))
        elif re.match(r"#\s*endif\b", s):
            if stack:
                stack.pop()
        elif any(stack):
            inside.add(no)
    return inside


@pytest.mark.parametrize("name", HOOKED)
def test_every_hook_outside_gstats_c_is_compiled_only_with_GLIDE_STATS(name):
    text = _src(name)
    blank = _blank(text)
    inside = _if_stats_lines(text)
    refs = [no for no, line in enumerate(blank.splitlines(), 1) if STATS_REF.search(line)]
    assert refs, f"{name}: no [retro3dfx STATS] hook found"
    stray = [no for no in refs if no not in inside]
    assert not stray, f"{name}: stats code outside #if GLIDE_STATS at lines {stray}"
    # and no #else under GLIDE_STATS: off must compile to exactly today's code
    assert not re.search(r"#\s*if\s+GLIDE_STATS\b(?:(?!#\s*endif).)*#\s*else", text, re.S), name


def test_the_session_flag_is_set_in_one_place_after_the_environment_read():
    c = _src("gstats.c")
    b = _blank(c)
    assert len(re.findall(r"_grStatsOn\s*=\s*1\s*;", b)) == 1
    opn = _func(c, "\n_grStatsOpen(GrGC *gc)")
    ob = _blank(opn)
    assert ob.index("grstEnabled()") < ob.index("_grStatsOn = 1;")
    assert re.search(r"if \(!gc \|\| !grstEnabled\(\)\)\s*return;", ob)
    # the end clears it before anything else runs (nothing below is counted)
    fin = _blank(_func(c, "\ngrstFinish(const char *end)"))
    assert fin.index("_grStatsOn = 0;") < fin.index("grst_fifo_total(")
    # every other assignment to _grStatsOn is a clear
    assert all(m.group(1) == "0" for m in re.finditer(r"_grStatsOn\s*=\s*(\w+)\s*;", b)
               if m.group(1) != "1")


def test_FX_GLIDE_STATS_is_read_once_from_the_process_environment_only():
    c = _src("gstats.c")
    en = _func(c, "\ngrstEnabled(void)")
    assert 'getenv("FX_GLIDE_STATS")' in en and "GETENV(" not in en and "hwcGetenv" not in en
    assert re.search(r"if \(grstEnv < 0\)", en), "read once"
    assert "static int          grstEnv = -1;" in c
    for name in HOOKED:
        assert "FX_GLIDE_STATS" not in _blank(_src(name)), name
    # an empty value is off, a value past MAX_PATH is off AND said
    assert "if (e && *e) {" in en and "STATS OFF" in en


def test_the_hot_paths_test_the_flag_once():
    g = _blank(_src("gdraw.c"))
    # grDrawTriangle: one test, the off branch is today's call
    assert re.search(r"if \(GR_STATS_ON\(\)\)\s*_grStatsDrawTriangle\(gc, a, b, c\);\s*"
                     r"else\s*#endif\s*TRISETUP\(a, b, c\);", g)
    d = _blank(_src("distrip.c"))
    assert len(re.findall(r"if \(GR_STATS_ON\(\)\)\s*grst_vertex_array\(", d)) == 2
    f = _blank(_src("fifo.c"))
    # MakeRoom: the flag only on a pass about to poll the card, once
    assert "if ((roomToReadPtr < blockSize) && GR_STATS_ON()) {" in f
    assert f.count("GR_STATS_ON()") == 3          # poll loop, noHW reset, wrap
    assert "gc->stats.fifoStalls++;" in f         # Glide's own counters are untouched


def test_the_fifo_wrap_banks_before_the_pointer_goes_back():
    f = _src("fifo.c")
    mr = _func(f, "\n_grCommandTransportMakeRoom(const FxI32 blockSize")
    i_bank = mr.index("grst_fifo_wrap(&_grStats, (grst_uptr) gc->cmdTransportInfo.fifoPtr,")
    i_reset = mr.index("gc->cmdTransportInfo.fifoPtr = gc->cmdTransportInfo.fifoStart;")
    assert i_bank < i_reset
    # the autoBump branch stores its jump dword without advancing the pointer
    assert "gc->cmdTransportInfo.autoBump ? (unsigned long) sizeof(FxU32) : 0UL" in mr
    # the session's begin and ends: a successful fullscreen open; the close
    # before its own flush; a re-open of a counted GC (lost-context recovery)
    # BEFORE the open re-inits the FIFO pointer the session marked; detach
    s = _src("gsst.c")
    assert s.count("_grStatsOpen(gc);") == 1
    assert s.count('_grStatsClose(gc, "close");') == 1
    assert s.count('_grStatsClose(gc, "reopen");') == 1
    # (sliced by the closing comments: these bodies brace across #else arms)
    op = s[s.index("GR_EXT_ENTRY(grSstWinOpenExt"):s.index("} /* grSstWinOpenExt */")]
    assert op.index('_grStatsClose(gc, "reopen");') < \
        op.index("gcFifo->fifoPtr  = gcFifo->fifoStart;") < op.index("_grStatsOpen(gc);")
    cl = s[s.index("GR_ENTRY(grSstWinClose"):s.index("} /* grSstWinClose */")]
    assert cl.index('_grStatsClose(gc, "close");') < cl.index("grFlush();")
    p = _blank(_src("gpci.c"))
    assert p.index("_grStatsDetach();") < p.index("grGlideShutdown();")


def test_gstats_is_in_the_mingw_object_list():
    mk = _src("Makefile.mingw")
    objs = mk[mk.index("GLIDE_OBJECTS = \\"):mk.index("ifeq ($(USE_DRAWTRI_ASM),1)")]
    assert re.search(r"^\s*gstats\.o \\$", objs, re.M)


# ---- i686: compiles, imports nothing new, one test on the hot path ------------------------


def _need_i686():
    _need_tree()
    if not (I686 and OBJDUMP and NM):
        pytest.skip("i686-w64-mingw32-gcc/objdump/nm absent - the h5 sources were NOT compiled")


@pytest.fixture(scope="module")
def stubdir(tmp_path_factory):
    """fxinline.h is generated by the build (fxgasm); the C triangle setup
    compiles none of its offsets into code, so a stub does for a compile."""
    d = tmp_path_factory.mktemp("gstats_inc")
    (d / "fxinline.h").write_text(
        "#ifndef __FX_INLINE_H__\n#define __FX_INLINE_H__\n"
        "#define kTriProcOffset 0x9558UL\n#define kInternalFogTableEntryCount 0x40\n"
        "#define kTLSOffset 0x8UL\n#define kLostContextOffset 0x96e4UL\n#endif\n")
    return d


def _flags(variant, stubdir):
    inc = [SRC, TREE / "incsrc", TREE / "minihwc", stubdir,
           TREE.parent / "swlibs/fxmisc", TREE.parent / "swlibs/newpci/pcilib",
           TREE.parent / "swlibs/fxmemmap", TREE.parent / "swlibs/texus2/lib"]
    return ["-m32", "-Wall"] + [f"-I{p}" for p in inc] + CDEFS + VARIANTS[variant] + OPT


@pytest.mark.parametrize("variant", sorted(VARIANTS))
@pytest.mark.parametrize("name", HOOKED + ("gstats.c",))
def test_the_edited_sources_compile_for_i686(name, variant, stubdir):
    _need_i686()
    r = subprocess.run([I686] + _flags(variant, stubdir) + ["-fsyntax-only", str(SRC / name)],
                       cwd=SRC, capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, r.stderr[-3000:]
    assert "gstats" not in r.stderr, r.stderr[-3000:]        # no new warning from the stats


def _obj(name, stubdir, tmp_path):
    out = tmp_path / (name + ".o")
    r = subprocess.run([I686] + _flags("c", stubdir) + ["-c", str(SRC / name), "-o", str(out)],
                       cwd=SRC, capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, r.stderr[-3000:]
    return out


def _disasm(obj, symbol):
    d = subprocess.run([OBJDUMP, "-dr", "--no-show-raw-insn", str(obj)],
                       capture_output=True, text=True, check=True).stdout
    m = re.search(r"^[0-9a-f]+ <" + re.escape(symbol) + r">:\n(.*?)(?:\n\n|\Z)", d, re.S | re.M)
    assert m, symbol
    return m.group(1)


def test_grDrawTriangle_off_is_one_flag_test_and_keeps_its_tail_call(stubdir, tmp_path):
    _need_i686()
    body = _disasm(_obj("gdraw.c", stubdir, tmp_path), "_grDrawTriangle@12")
    assert body.count("__grStatsOn") == 1, body
    assert "__grStatsDrawTriangle" in body, body
    # the setup proc is still reached by an indirect tail jump, as before
    assert re.search(r"\bjmp\s+\*%e[a-z]x\b", body), body
    # and nothing of the accounting is inlined into it
    assert "__grStats\n" not in body and "rdtsc" not in body


def test_the_vertex_arrays_test_the_flag_once(stubdir, tmp_path):
    _need_i686()
    obj = _obj("distrip.c", stubdir, tmp_path)
    for sym in ("_grDrawVertexArray@12", "_grDrawVertexArrayContiguous@16"):
        assert _disasm(obj, sym).count("__grStatsOn") == 1, sym


# what the DLL already imports (objdump -p of the deployed 104fa84 build), as
# gstats.o names them, plus libgcc's 64-bit division (static, -static-libgcc)
ALLOWED_UNDEFINED = {
    "_getenv", "_strlen", "_strcpy", "_memset", "_memcpy", "_fopen", "_fwrite", "_fclose",
    "__imp__GetModuleHandleA@4", "__imp__GetProcAddress@8", "__imp__Sleep@4",
    "__imp__GetTickCount@0", "__imp__GetCurrentProcessId@0", "__imp__GetModuleFileNameA@12",
    "__imp__GetLocalTime@4", "__imp__OutputDebugStringA@4",
    # libgcc.a's 64-bit division, linked in statically (-static-libgcc): no import
    "___udivdi3", "___umoddi3", "___udivmoddi4", "___divdi3", "___moddi3", "___divmoddi4",
}


def test_gstats_o_imports_nothing_the_dll_did_not(stubdir, tmp_path):
    _need_i686()
    obj = _obj("gstats.c", stubdir, tmp_path)
    und = subprocess.run([NM, "-u", str(obj)], capture_output=True, text=True,
                         check=True).stdout.split()
    und = {u for u in und if u != "U"}
    assert und <= ALLOWED_UNDEFINED, sorted(und - ALLOWED_UNDEFINED)
    # QueryPerformance* exist only as GetProcAddress names
    c = _src("gstats.c")
    assert '"QueryPerformanceCounter"' in c and '"QueryPerformanceFrequency"' in c
    assert not re.search(r"\bQueryPerformance\w+\s*\(", _blank(c))
