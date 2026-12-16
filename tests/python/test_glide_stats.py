"""Our h5 Glide's FX_GLIDE_STATS (fork voidsstr/retro3dfx-glide, branch
retro3dfx-stats off 104fa84, 2026-12-15; clean-room lane).

FX_GLIDE_STATS=<file> makes the h5 Glide append ONE line of JSON per fullscreen
session (grSstWinOpen .. grSstWinClose; at DLL_PROCESS_DETACH if never closed):
mode, frames, wall clock, and totals + per-frame averages of triangles by path,
software culls, vertices and vertex bytes, command-FIFO bytes (exact across
wraps), MakeRoom / swap-throttle / grFinish waits in rdtsc cycles and ms,
texture downloads, _grValidateState calls and status reads - for the whole
session and, as "steady", for its longest run of frames without a texel
download (the timed demo, not the level load). It is the measurement behind the
Quake III 1024x768x32 card/bus-bound question (97.5 fps against GamersNexus'
115.5).

tests/native/test_glide_stats.c pins the accounting helpers value by value.
This file pins what that cannot see:

- the line is JSON a real parser accepts, its per-frame averages are the
  totals over the frames, the triangle partition adds up, and the steady block
  is the demo's alone - for a simulated session (load, demo, menu) built
  through the same helpers the hooks call;
- OFF MEANS OFF: every hook outside gstats.c is compiled only under
  `#if GLIDE_STATS`; the session flag is set in exactly one place, after the
  process-environment read and the file's open; FX_GLIDE_STATS is read with
  plain getenv (never hwcGetenv's registry fallback); every hot-path hook is
  one test of _grStatsOn - in the source AND in the i686 object code
  (grDrawTriangle keeps its tail call into the setup proc; MakeRoom's poll
  loop gains no instruction);
- ON: only the counted GC is counted (GR_STATS_GC), a lost context is the
  setup proc's own test, the file is written with WriteFile on a handle opened
  at the session's start (no C runtime file I/O, so nothing under the loader
  lock at DLL_PROCESS_DETACH takes a CRT lock), and a failure leaves a
  glidestats.err;
- gstats.o imports nothing the DLL did not already import;
- every edited file still compiles for i686 in both h5 variants, with no
  warning in the stats code.

Where the fork source comes from: the fork clone's working tree when it has
gstats.h (this worktree's voodoo-cleanroom/build/, else the main tree's;
GLIDE_STATS_TEST_VENDORED=1 skips that step);
otherwise base 104fa84 - which every clone of the fork has, it is the Glide
.124 runs - read from a clone's object store, plus the change vendored at
voodoo-cleanroom/patches/h5-glide-stats/. So these checks run on every
checkout, not only where the unmerged branch is checked out, and
test_the_vendored_copies_are_the_fork_branch pins the vendored files to the
branch wherever the branch is present. With no clone at all they SKIP loudly.
The i686 checks skip loudly without the mingw cross compiler. A missing host C
compiler FAILS: the JSON would go unchecked.

A clone on retro3dfx-pixstats (this change + the card's pixel counters,
tests/python/test_glide_pixstats.py) is a live tree too: every check here runs
on it, so the counters cannot break STATS unseen; only the vendored-copy
comparison goes through the branch tip in its object store instead, since its
working tree is this change plus more.
"""
import atexit
import functools
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CR = REPO / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
VENDOR = CR / "patches" / "h5-glide-stats"
PATCH = VENDOR / "h5-glide-stats.patch"
VENDORED_H = VENDOR / "gstats.h"
NATIVE = REPO / "tests" / "native"
GSRC = "glide3x/h5/glide3/src"
I686 = shutil.which("i686-w64-mingw32-gcc")
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")
NM = shutil.which("i686-w64-mingw32-nm")
GIT = shutil.which("git")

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


# ---- where the fork source is ------------------------------------------------------------

def _patch_header():
    """base and tip commits named in the vendored patch's header."""
    head = PATCH.read_text(encoding="latin-1").split("\ndiff --git ", 1)[0]
    base = re.search(r"^base ([0-9a-f]{40})\b", head, re.M)
    tip = re.search(r"^tip ([0-9a-f]{40})\b", head, re.M)
    assert base and tip, f"{PATCH}: the header must name 'base <sha>' and 'tip <sha>'"
    return base.group(1), tip.group(1)


def _clones():
    seen = []
    for p in (CR, MAIN_CR):
        c = p / "build/retro3dfx-glide"
        if (c / ".git").exists() and c.resolve() not in seen:
            seen.append(c.resolve())
            yield c


def _has_commit(clone, sha):
    if not GIT:
        return False
    return subprocess.run([GIT, "-C", str(clone), "cat-file", "-e", sha + "^{commit}"],
                          capture_output=True).returncode == 0


@functools.lru_cache(maxsize=None)
def _live_tree():
    """A fork clone whose working tree has the stats code. GLIDE_STATS_TEST_VENDORED=1
    ignores it: every check then runs on base + the vendored patch, as on a
    checkout without the branch."""
    if os.environ.get("GLIDE_STATS_TEST_VENDORED"):
        return None
    for c in _clones():
        if (c / GSRC / "gstats.h").is_file():
            return c / "glide3x/h5"
    return None


def _sweep_stale(prefix, root=None, max_age_h=6):
    """Remove this prefix's trees left by earlier runs that were KILLED (atexit
    never runs on SIGKILL; /tmp is tmpfs, i.e. RAM - 2026-12-16 found 48 leaked
    28 MB trees here and in test_glide_pixstats.py). Own uid, older than any
    test run, never a symlink. Returns the count. Same rule as test_glide_pixstats."""
    import time
    root = Path(root or tempfile.gettempdir())
    cutoff, n = time.time() - max_age_h * 3600, 0
    for p in root.glob(prefix + "*"):
        try:
            st = p.lstat()
            if p.is_dir() and not p.is_symlink() and st.st_uid == os.getuid() \
                    and st.st_mtime < cutoff:
                shutil.rmtree(p, ignore_errors=True)
                n += 1
        except OSError:
            continue
    return n


@functools.lru_cache(maxsize=None)
def _patched_tree():
    """base (from any clone's object store) + the vendored patch, in a temp dir."""
    base, _ = _patch_header()
    for c in _clones():
        if not _has_commit(c, base):
            continue
        _sweep_stale("glide_stats_tree_")      # trees of earlier runs that were killed
        tmp = Path(tempfile.mkdtemp(prefix="glide_stats_tree_"))
        atexit.register(shutil.rmtree, tmp, True)
        arch = subprocess.run([GIT, "-C", str(c), "archive", "--format=tar", base,
                               "glide3x/h5", "glide3x/swlibs", "swlibs"], capture_output=True)
        assert arch.returncode == 0, arch.stderr.decode(errors="replace")
        subprocess.run(["tar", "-x", "-C", str(tmp)], input=arch.stdout, check=True)
        # outside any repository, so git apply patches the files under cwd
        env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tmp.parent))
        r = subprocess.run([GIT, "apply", "--whitespace=nowarn", str(PATCH)], cwd=tmp,
                           env=env, capture_output=True, text=True)
        assert r.returncode == 0, f"the vendored patch no longer applies to {base}: {r.stderr}"
        return tmp / "glide3x/h5"
    return None


@functools.lru_cache(maxsize=None)
def _tree():
    t = _live_tree() or _patched_tree()
    if t is None:
        pytest.skip("no retro3dfx-glide clone with base 104fa84 (voodoo-cleanroom/build/"
                    "retro3dfx-glide, this worktree's or the main tree's) - FX_GLIDE_STATS's "
                    "hook sites were NOT checked")
    return t


def _srcdir():
    return _tree() / "glide3/src"


def _src(name):
    return (_srcdir() / name).read_text(encoding="latin-1")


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


# ---- the vendored copies are the fork branch ----------------------------------------------

def test_the_vendored_copies_are_the_fork_branch():
    """voodoo-cleanroom/patches/h5-glide-stats/ = base + the branch's change; its
    gstats.h = the one the patch creates (what test_glide_stats.c compiles on a
    checkout without the branch), and both = the branch wherever it is present."""
    pt = _patched_tree()
    if pt is None:
        pytest.skip("no retro3dfx-glide clone has base 104fa84 - the vendored patch was "
                    "NOT checked against the fork")
    assert (pt / "glide3/src/gstats.h").read_bytes() == VENDORED_H.read_bytes(), \
        "the vendored gstats.h is not the one the vendored patch creates - regenerate both"
    touched = re.findall(r"^diff --git a/(\S+) b/", PATCH.read_text(encoding="latin-1"), re.M)
    assert touched and all(t.startswith("glide3x/h5/") for t in touched), touched
    live = _live_tree()
    _, tip = _patch_header()
    # a clone on retro3dfx-pixstats holds this change plus the pixel counters
    # (test_glide_pixstats.py): compared below through the tip it descends from
    if live is not None and "[retro3dfx PIXSTATS]" in (live / "glide3/src/gstats.h").read_text(
            encoding="latin-1"):
        live = None
    if live is not None:
        root = live.parent.parent
        differ = [t for t in touched if (root / t).read_bytes() != (pt.parent.parent / t).read_bytes()]
        assert not differ, (f"the fork clone at {root} differs from base + the vendored patch in "
                            f"{differ}: regenerate voodoo-cleanroom/patches/h5-glide-stats/ "
                            f"(see the patch header)")
        return
    for c in _clones():
        if _has_commit(c, tip):
            for t in touched:
                blob = subprocess.run([GIT, "-C", str(c), "show", f"{tip}:{t}"],
                                      capture_output=True, check=True).stdout
                assert blob == (pt.parent.parent / t).read_bytes(), (tip, t)
            return
    pytest.skip(f"no clone has the branch tip {tip[:7]} (git fetch origin retro3dfx-stats) - "
                "the vendored patch was checked to apply, not against the branch")


def test_the_native_test_passes_on_the_vendored_header(tmp_path):
    """run_all.sh compiles test_glide_stats.c against the live header when one is
    present; this compiles it against the vendored copy too."""
    cc = _host_cc()
    assert cc, "no host C compiler (tried $CC, gcc, cc, clang)"
    exe = tmp_path / "t"
    r = subprocess.run([cc, "-std=c11", "-O0", "-Wall", "-Werror", "-DGSTATS_TEST_VENDORED",
                        f"-I{NATIVE}", f"-I{NATIVE / 'stubs'}", str(NATIVE / "test_glide_stats.c"),
                        "-lm", "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    run = subprocess.run([str(exe)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-3000:]
    assert "the vendored copy" in run.stdout and " passed --" in run.stdout, run.stdout[-500:]


# ---- the line is JSON, and it adds up ------------------------------------------------

DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define GRST_IMPLEMENTATION
#include "gstats.h"

#define FSTART 0x10000000UL
#define WRAPAT (FSTART + 0xFF000 - 8)

/* A session built through the helpers the hooks call: LOAD frames of level
 * load (1 MB of texels each, a FIFO-full wait behind them, a FIFO wrap), then
 * the demo - per frame 300 direct grDrawTriangle calls (one in ten
 * backfacing), a 60-vertex GR_TRIANGLES array (20 triangles, each then through
 * grDrawTriangle), a 22-vertex strip, a quad fan, one MakeRoom wait of 3 polls,
 * a FIFO wrap every 7th frame, the throttle spinning on odd frames, 10 ms a
 * frame at 2 GHz - then ONE main-menu frame that uploads its art. */
int main(int argc, char **argv)
{
    static GrStatsState s;
    static char line[GRST_LINE_MAX];
    grst_report r;
    int i, k, n;
    const int demo = atoi(argv[1]), load = atoi(argv[2]);
    unsigned long p = FSTART + 0x400;
    grst_u64 t = 1000000;

    memset(&r, 0, sizeof(r));
    r.end = "close"; r.exe = "quake3.exe"; r.trisetup = "c"; r.pid = 4242;
    r.year = 2026; r.month = 12; r.day = 15; r.hour = 1; r.minute = 2; r.second = 3;
    r.width = 1024; r.height = 768; r.bpp = 32; r.aaSamples = 1; r.chips = 4;
    r.sli = 4; r.buffers = 3; r.refreshHz = 75; r.fifoSize = 0xFF000;
    r.tscHz = 2000000000ULL; r.tscHzSession = 2000001000ULL;
    s.tscOk = 1;
    grst_session_start(&s, p, t);
    for (i = 0; i < load; i++) {
        grst_texels(&s, 1L << 20);
        grst_room_wait(&s, 40000000, 40, 0);
        grst_fifo_wrap(&s, WRAPAT, 0, FSTART);
        p = FSTART + 0x100;
        t += 50000000;
        grst_swap_wait(&s, 1000, 0);
        grst_frame_end(&s, p, t);
    }
    for (i = 0; i < demo; i++) {
        for (k = 0; k < 300; k++)
            grst_tri_result(&s, (k % 10 == 0) ? -1 : 1, grst_context_lost(1, 0), 36);
        grst_vertex_array(&s, GRST_MODE_TRIANGLES, 60, 36, 0);
        for (k = 0; k < 20; k++)
            grst_tri_result(&s, 1, grst_context_lost(1, 0), 36);
        grst_vertex_array(&s, GRST_MODE_TRIANGLE_STRIP, 22, 36, 0);
        grst_vertex_array(&s, GRST_MODE_TRIANGLE_FAN, 4, 36, 0);
        grst_room_wait(&s, 50000, 3, 0);
        if (i % 7 == 0) {
            grst_fifo_wrap(&s, WRAPAT, 0, FSTART);
            p = FSTART;
        }
        p += 0x400;
        t += 20000000;
        grst_swap_wait(&s, 20000, (unsigned long) (i & 1));
        grst_frame_end(&s, p, t);
    }
    grst_texels(&s, 4096);                      /* the main menu */
    grst_tri_result(&s, 1, grst_context_lost(1, 0), 36);
    p += 0x80;
    t += 20000000;
    grst_swap_wait(&s, 1000, 0);
    grst_frame_end(&s, p, t);
    r.wallUs = (t - 1000000) / 2000;
    r.fifoBytes = grst_fifo_total(&s, p);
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
    src = _srcdir()
    cc = _host_cc()
    assert cc, ("no host C compiler (tried $CC, gcc, cc, clang) - the FX_GLIDE_STATS line "
                "would go unparsed; install one rather than skipping")
    d = tmp_path_factory.mktemp("glide_stats_line")
    (d / "driver.c").write_text(DRIVER)
    exe = d / "driver"
    r = subprocess.run([cc, "-std=c11", "-O1", "-Wall", "-Werror", f"-I{src}",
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
STEADY_SCALARS = {"first_frame", "last_frame", "frames", "seconds", "fps"}


def _line(exe, demo, load=3):
    r = subprocess.run([str(exe), str(demo), str(load)], capture_output=True)
    assert r.returncode == 0, r
    raw = r.stdout
    assert raw.endswith(b"\n") and raw.count(b"\n") == 1, "one line"
    assert all(b < 0x80 for b in raw), "ASCII"
    return raw, json.loads(raw)


def _fifo_model(demo, load):
    """the driver's FIFO pointer, as grst_fifo_total/peek count it: bytes at the
    end of the load and at the end of the demo."""
    wrapat, banked, mark, p = 0xFF000 - 8, 0, 0x400, 0x400
    for _ in range(load):
        banked += wrapat - mark
        mark, p = 0, 0x100
    start = banked + p - mark
    for i in range(demo):
        if i % 7 == 0:
            banked += wrapat - mark
            mark, p = 0, 0
        p += 0x400
    return start, banked + p - mark


def test_the_line_is_json_and_every_per_frame_value_is_total_over_frames(driver):
    demo, load = 1260, 3
    raw, j = _line(driver, demo, load)
    frames = load + demo + 1
    assert j["glide_stats"] == 1 and j["end"] == "close" and j["exe"] == "quake3.exe"
    assert j["frames"] == frames and j["trisetup"] == "c" and j["tsc"] is True
    assert (j["width"], j["height"], j["bpp"], j["chips"], j["sli"], j["fifo_size"]) == \
        (1024, 768, 32, 4, 4, 0xFF000)
    metrics = {k: v for k, v in j.items() if isinstance(v, dict) and k != "steady"}
    # the schema the analysis tooling reads: a change here is a format change
    assert set(metrics) == METRICS, (sorted(set(metrics) - METRICS), sorted(METRICS - set(metrics)))
    assert set(j) - set(metrics) - {"steady"} == SCALARS, sorted((set(j) - set(metrics)) ^ SCALARS)
    for k, v in metrics.items():
        assert set(v) == {"total", "per_frame"}, k
        assert abs(v["per_frame"] - v["total"] / frames) <= 0.001 + 1e-9, (k, v)
    st = j["steady"]
    st_metrics = {k: v for k, v in st.items() if isinstance(v, dict)}
    assert set(st_metrics) == METRICS, sorted(set(st_metrics) ^ METRICS)
    assert set(st) - set(st_metrics) == STEADY_SCALARS, sorted(set(st) - set(st_metrics))
    for k, v in st_metrics.items():
        assert abs(v["per_frame"] - v["total"] / st["frames"]) <= 0.001 + 1e-9, (k, v)
    # wall clock: load 25 ms, demo 10 ms, menu 10 ms a frame
    wall_us = (load * 50000000 + (demo + 1) * 20000000) // 2000
    assert j["seconds"] == round(wall_us / 1e6, 3)
    assert abs(j["fps"] - frames / (wall_us / 1e6)) <= 0.001


def test_the_steady_block_is_the_demo_alone(driver):
    """The longest download-free run is the demo: the load before it and the
    menu after it (both uploading) are outside it - and the whole-session
    per-frame numbers are visibly not the demo's."""
    demo, load = 140, 3
    _, j = _line(driver, demo, load)
    st = j["steady"]
    t = lambda k: st[k]["total"]  # noqa: E731
    assert (st["first_frame"], st["last_frame"], st["frames"]) == (load + 1, load + demo, demo)
    assert st["seconds"] == round(demo * 0.010, 3) and st["fps"] == 100.0
    assert t("texdl_texel_bytes") == 0 and t("fifo_room_wait_cycles") == 50000 * demo
    assert t("tris_drawtri") == 300 * demo and t("fifo_room_polls") == 3 * demo
    start, end = _fifo_model(demo, load)
    assert t("fifo_bytes") == end - start
    # the session's averages carry the load's 3 MB of uploads and its waits
    assert j["texdl_texel_bytes"]["total"] == 3 * (1 << 20) + 4096
    assert j["fifo_room_wait_cycles"]["per_frame"] > 2 * st["fifo_room_wait_cycles"]["per_frame"]
    assert (j["texdl_frames"], j["texdl_last_frame"]) == (load + 1, load + demo + 1)


def test_the_triangle_partition_vertices_and_bytes_add_up(driver):
    demo, load = 30, 0
    _, j = _line(driver, demo, load)
    st = j["steady"]          # no load: the run is the demo
    t = lambda k: st[k]["total"]  # noqa: E731
    assert st["frames"] == demo
    assert t("tris_drawtri") == 300 * demo            # the array's 20 are not direct calls
    assert t("tris_array") == 20 * demo
    assert t("tris_strip") == 20 * demo and t("tris_fan") == 2 * demo
    assert t("tris_other") == t("tris_other_polygon") + t("tris_other_aa") == 0
    assert t("tris_total") == t("tris_drawtri") + t("tris_array") + t("tris_strip") + \
        t("tris_fan") + t("tris_other")
    assert t("tris_culled") == t("tris_culled_backface") == 30 * demo
    assert t("tris_lost_context") == 0
    sent = (270 + 20) * demo
    assert t("verts") == 3 * sent + (22 + 4) * demo
    assert t("tri_packets") == sent + (2 + 1) * demo  # 22 vertices = two 15-vertex packets
    assert t("vertex_bytes") == sent * (4 + 3 * 36) + demo * ((2 * 4 + 22 * 36) + (4 + 4 * 36))
    wraps = len(range(0, demo, 7))
    assert t("fifo_wraps") == wraps
    start, end = _fifo_model(demo, 0)
    assert t("fifo_bytes") == end - start
    assert j["fifo_ptr_backwards"] == 0
    assert t("fifo_room_waits") == t("fifo_room_spins") == demo
    assert t("fifo_room_polls") == 3 * demo
    assert st["fifo_room_wait_ms"]["total"] == round(50000 * demo / 2e9 * 1000, 3)
    assert t("swap_waits") == demo // 2 and t("swap_polls") == demo + demo // 2


def test_a_session_without_frames_says_null_not_a_division(driver):
    _, j = _line(driver, 0, 0)
    assert j["frames"] == 1          # the menu frame alone, which uploads
    assert j["steady"] is None       # no whole frame without a download


# ---- off means off ----------------------------------------------------------------------

STATS_REF = re.compile(r"\b(_grStats\w*|grst_\w+|GRST_\w+|GR_STATS_ON|GR_STATS_GC)\b")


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


def _hook_problems(name, text):
    """What is wrong with the hook sites of one hooked file (empty = nothing)."""
    blank = _blank(text)
    inside = _if_stats_lines(text)
    refs = [no for no, line in enumerate(blank.splitlines(), 1) if STATS_REF.search(line)]
    out = []
    if not refs:
        out.append("no [retro3dfx STATS] hook found")
    stray = [no for no in refs if no not in inside]
    if stray:
        out.append(f"stats code outside #if GLIDE_STATS at lines {stray}")
    # no #else under GLIDE_STATS: off must compile to exactly today's code
    if re.search(r"#\s*if\s+GLIDE_STATS\b(?:(?!#\s*endif).)*#\s*else", text, re.S):
        out.append("an #else arm under #if GLIDE_STATS")
    # every hook tests the counted GC - grDrawTriangle's one GR_STATS_ON()
    # excepted, whose out-of-line call compares it
    bare = len(re.findall(r"\bGR_STATS_ON\(\)", blank))
    if bare != (1 if name == "gdraw.c" else 0):
        out.append(f"{bare} bare GR_STATS_ON() - every hook but grDrawTriangle's is GR_STATS_GC(gc)")
    return out


@pytest.mark.parametrize("name", HOOKED)
def test_every_hook_is_compiled_only_with_GLIDE_STATS_and_counts_only_its_GC(name):
    assert not _hook_problems(name, _src(name)), (name, _hook_problems(name, _src(name)))


def test_the_hook_checks_fire_on_mutated_source():
    """The checker above is not one that can only say yes."""
    good = _src("glfb.c")
    assert not _hook_problems("glfb.c", good)
    stray = good.replace("#if GLIDE_STATS\n  if (GR_STATS_GC(gc))\n    _grStats.c[GRST_LFB_LOCKS]++;",
                         "#if GLIDE_STATS\n#endif\n  if (GR_STATS_GC(gc))\n    _grStats.c[GRST_LFB_LOCKS]++;\n#if 0", 1)
    assert stray != good and _hook_problems("glfb.c", stray)
    bare = good.replace("if (GR_STATS_GC(gc))", "if (GR_STATS_ON())", 1)
    assert bare != good and _hook_problems("glfb.c", bare)
    els = good.replace("    _grStats.c[GRST_LFB_LOCKS]++;", "    _grStats.c[GRST_LFB_LOCKS]++;\n#else\n  ;", 1)
    assert els != good and _hook_problems("glfb.c", els)


def test_the_session_flag_is_set_in_one_place_after_the_environment_read_and_the_open():
    c = _src("gstats.c")
    b = _blank(c)
    assert len(re.findall(r"_grStatsOn\s*=\s*1\s*;", b)) == 1
    opn = _blank(_func(c, "\n_grStatsOpen(GrGC *gc)"))
    assert re.search(r"if \(!gc \|\| !grstEnabled\(\)\)\s*return;", opn)
    # the file is opened before anything is counted, and a failed open ends
    # it there - said, and no session
    i_open = opn.index("f = grstOpenAppend(grstPath);")
    fail = re.search(r"if \(f == INVALID_HANDLE_VALUE\) \{\s*grstFail\([^;]*\);\s*return;\s*\}", opn)
    assert fail and i_open < fail.start() < opn.index("memset(&_grStats") < opn.index("_grStatsOn = 1;")
    assert opn.index("grstFile = f;") < opn.index("_grStatsOn = 1;")
    assert opn.index("_grStatsGC = gc;") < opn.index("_grStatsOn = 1;")
    # the end clears it before anything else runs (nothing below is counted)
    fin = _blank(_func(c, "\ngrstFinish(const char *end, int processExit)"))
    assert fin.index("_grStatsOn = 0;") < fin.index("grst_fifo_total(")
    assert fin.index("_grStatsGC = NULL;") < fin.index("grst_fifo_total(")
    # every other assignment to _grStatsOn is a clear
    assert all(m.group(1) == "0" for m in re.finditer(r"_grStatsOn\s*=\s*(\w+)\s*;", b)
               if m.group(1) != "1")


def test_FX_GLIDE_STATS_is_read_once_from_the_process_environment_only():
    c = _src("gstats.c")
    en = _blank(_func(c, "\ngrstEnabled(void)"))
    raw = _func(c, "\ngrstEnabled(void)")
    assert 'getenv("FX_GLIDE_STATS")' in raw and "GETENV(" not in en and "hwcGetenv" not in en
    assert re.search(r"if \(grstEnv < 0\)", en), "read once"
    assert "static int          grstEnv = -1;" in c
    for name in HOOKED:
        assert "FX_GLIDE_STATS" not in _blank(_src(name)), name
    # quotes/blanks removed by grst_env_path; empty is off; too long is off AND said
    assert re.search(r"grst_env_path\(getenv\(\"FX_GLIDE_STATS\"\), grstPath, sizeof\(grstPath\)\)", raw)
    assert re.search(r"grstEnv = \(r > 0\);\s*if \(r < 0\)\s*grstFail\(", en)
    assert "MAX_PATH - STATS OFF" in raw


def test_a_failure_is_said_where_it_can_be_seen_and_never_by_creating_a_file_at_process_exit():
    c = _src("gstats.c")
    fail = _blank(_func(c, "\ngrstFail(const char *what, DWORD err, int noFiles)"))
    assert fail.index("OutputDebugStringA(msg);") < fail.index("if (noFiles)")
    assert re.search(r"if \(noFiles\)\s*return;", fail)
    assert re.search(r"if \(noFiles\)\s*return;", fail).start() < fail.index("grstOpenAppend(")
    assert '"glidestats.err"' in c and 'getenv("TEMP")' in c
    # the line itself: WriteFile on the handle opened with the session - no
    # C runtime file I/O anywhere in gstats.c (its locks and heap under the
    # loader lock are the DLL_PROCESS_DETACH hazard)
    b = _blank(c)
    assert not re.search(r"\b(fopen|fwrite|fclose|fprintf|fputs)\s*\(", b)
    for fn in ("WriteFile", "SetFilePointer", "QueryPerformanceCounter", "QueryPerformanceFrequency"):
        assert f'"{fn}"' in c and not re.search(r"\b" + fn + r"\s*\(", b), fn
    # DllMain says whether the process is exiting
    assert "_grStatsDetach(lpReserved != NULL);" in _blank(_src("gpci.c"))
    det = _blank(_func(c, "\n_grStatsDetach(int processExit)"))
    assert 'grstFinish("detach", processExit);' in _func(c, "\n_grStatsDetach(int processExit)")
    assert "processExit" in det


def test_the_hot_paths_test_the_flag_once():
    g = _blank(_src("gdraw.c"))
    # grDrawTriangle: one test, the off branch is today's call
    assert re.search(r"if \(GR_STATS_ON\(\)\)\s*_grStatsDrawTriangle\(gc, a, b, c\);\s*"
                     r"else\s*#endif\s*TRISETUP\(a, b, c\);", g)
    d = _blank(_src("distrip.c"))
    assert len(re.findall(r"if \(GR_STATS_GC\(gc\)\)\s*grst_vertex_array\(", d)) == 2
    f = _blank(_src("fifo.c"))
    # MakeRoom: the flag only on a pass about to poll the card, once
    assert "if ((roomToReadPtr < blockSize) && GR_STATS_GC(gc)) {" in f
    assert f.count("GR_STATS_GC(gc)") == 3        # poll loop, noHW reset, wrap
    assert "gc->stats.fifoStalls++;" in f         # Glide's own counters are untouched


def test_makeroom_counts_polls_from_glides_own_counter_and_keeps_no_local_of_ours():
    """The first version read MakeRoom's `checks` for the poll count, which made
    that dead variable live: one extra memory increment per read-pointer poll
    with stats OFF. Polls are now the advance of the always-on fifoStalls."""
    raw = _src("fifo.c")
    f = _blank(raw)
    lines = raw.splitlines()
    stats = "\n".join(_blank(lines[no - 1]) for no in sorted(_if_stats_lines(raw)))
    assert not re.search(r"\bchecks\b", stats), "the stats code must not read `checks`"
    assert "_grStats.roomStalls0 = gc->stats.fifoStalls;" in stats
    assert re.search(r"grst_room_polls\(\(unsigned long\) \(FxU32\) \(gc->stats.fifoStalls -\s*"
                     r"_grStats.roomStalls0\),\s*stuckPolls > 4000000UL\)", stats)
    # off, the one local is the flag
    assert not re.search(r"grst_u64\s+stT0", f) and not re.search(r"stChecks0", f)
    for name in ("gglide.c", "gsst.c"):
        assert not re.search(r"grst_u64\s+stT0", _blank(_src(name))), name


def test_a_lost_context_is_the_setup_procs_own_test_read_before_the_call():
    c = _src("gstats.c")
    dt = _blank(_func(c, "\n_grStatsDrawTriangle(GrGC *gc,"))
    i_gc = dt.index("if (gc != _grStatsGC) {")
    i_flag = dt.index("lostFlag = !gc->windowed && gc->lostContext && *gc->lostContext;")
    i_lost = dt.index("lost = grst_context_lost(gc->contextP, lostFlag);")
    i_call = dt.index("r = TRISETUP(a, b, c);")
    i_count = dt.index("grst_tri_result(&_grStats, r, lost, gc->state.vData.vSize);")
    assert i_gc < i_flag < i_lost < i_call < i_count
    # the flag is GR_BEGIN_NOFIFOCHECK_RET's own (fxglide.h, GLIDE_ALT_TAB)
    fx = _src("fxglide.h")
    m = fx[fx.index("#define GR_BEGIN_NOFIFOCHECK_RET(name,level)"):]
    m = m[:m.index("#define GR_BEGIN_NOFIFOCHECK_NORET")]
    assert "if (!(gc->windowed))" in m and "if (gc->lostContext)" in m and "if (*gc->lostContext)" in m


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
    assert p.index("_grStatsDetach(lpReserved != NULL);") < p.index("grGlideShutdown();")
    # the frame ends after the throttle, on the counted GC, with the pointer
    g = _blank(_src("gglide.c"))
    assert re.search(r"if \(GR_STATS_GC\(gc\)\) \{\s*stOn = 1;\s*_grStats.swapT0 = GRST_TSC\(\);", g)
    assert re.search(r"if \(stOn\)\s*_grStatsSwapEnd\(gc, swapSpins\);", g)


def test_gstats_is_in_the_mingw_object_list():
    mk = _src("Makefile.mingw")
    objs = mk[mk.index("GLIDE_OBJECTS = \\"):mk.index("ifeq ($(USE_DRAWTRI_ASM),1)")]
    assert re.search(r"^\s*gstats\.o \\$", objs, re.M)


# ---- i686: compiles, imports nothing new, one test on the hot path ------------------------


def _need_i686():
    _tree()
    if not (I686 and OBJDUMP and NM):
        pytest.skip("i686-w64-mingw32-gcc/objdump/nm absent - the h5 sources were NOT compiled")


@pytest.fixture(scope="module")
def stubdir(tmp_path_factory):
    """fxinline.h is generated by the build (fxgasm); the C triangle setup
    compiles none of its offsets into code, so a stub does for a compile."""
    d = tmp_path_factory.mktemp("glide_stats_inc")
    (d / "fxinline.h").write_text(
        "#ifndef __FX_INLINE_H__\n#define __FX_INLINE_H__\n"
        "#define kTriProcOffset 0x9558UL\n#define kInternalFogTableEntryCount 0x40\n"
        "#define kTLSOffset 0x8UL\n#define kLostContextOffset 0x96e4UL\n#endif\n")
    return d


def _flags(variant, stubdir):
    tree = _tree()
    inc = [_srcdir(), tree / "incsrc", tree / "minihwc", stubdir,
           tree.parent / "swlibs/fxmisc", tree.parent / "swlibs/newpci/pcilib",
           tree.parent / "swlibs/fxmemmap", tree.parent / "swlibs/texus2/lib"]
    return ["-m32", "-Wall"] + [f"-I{p}" for p in inc] + CDEFS + VARIANTS[variant] + OPT


DIAG = re.compile(r"^(?P<file>[^\n:]+):(?P<line>\d+):\d+: (?P<kind>warning|error):", re.M)


def _stats_diagnostics(stderr, compiled):
    """Diagnostics located in the stats code: gstats.c/gstats.h anywhere, or a
    line inside an `#if GLIDE_STATS` region of the compiled file or fxglide.h.
    By location, never by a substring of the message (a checkout path may
    contain anything)."""
    regions = {compiled: _if_stats_lines(_src(compiled)),
               "fxglide.h": _if_stats_lines(_src("fxglide.h"))}
    out = []
    for m in DIAG.finditer(stderr):
        base, no = os.path.basename(m.group("file")), int(m.group("line"))
        if base in ("gstats.c", "gstats.h") or no in regions.get(base, ()):
            out.append(m.group(0))
    return out


def test_the_stats_diagnostic_filter_finds_by_location_not_by_name():
    fake = ("/x/gstats_ws/fifo.c:12:3: warning: unused variable 'q' [-Wunused-variable]\n"
            "/y/glide3/src/gstats.h:40:1: warning: something\n")
    hits = _stats_diagnostics(fake, "fifo.c")
    assert hits == ["/y/glide3/src/gstats.h:40:1: warning:"], hits
    no = sorted(_if_stats_lines(_src("fifo.c")))[0]
    assert _stats_diagnostics(f"/a/b/fifo.c:{no}:5: warning: w\n", "fifo.c")


@pytest.mark.parametrize("variant", sorted(VARIANTS))
@pytest.mark.parametrize("name", HOOKED + ("gstats.c",))
def test_the_edited_sources_compile_for_i686(name, variant, stubdir):
    _need_i686()
    r = subprocess.run([I686] + _flags(variant, stubdir) + ["-fsyntax-only", str(_srcdir() / name)],
                       cwd=_srcdir(), capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, r.stderr[-3000:]
    assert not _stats_diagnostics(r.stderr, name), _stats_diagnostics(r.stderr, name)


def _obj(name, stubdir, tmp_path, extra=()):
    out = tmp_path / (name + "".join(extra).replace("=", "_").replace("-", "_") + ".o")
    r = subprocess.run([I686] + _flags("c", stubdir) + list(extra) + ["-c", str(_srcdir() / name),
                       "-o", str(out)], cwd=_srcdir(), capture_output=True, text=True, errors="replace")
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
    assert "__grStats\n" not in body and "rdtsc" not in body and "__grStatsGC" not in body


def test_the_vertex_arrays_test_the_flag_once(stubdir, tmp_path):
    _need_i686()
    obj = _obj("distrip.c", stubdir, tmp_path)
    for sym in ("_grDrawVertexArray@12", "_grDrawVertexArrayContiguous@16"):
        body = _disasm(obj, sym)
        assert body.count("__grStatsOn") == 1, sym
        assert body.count("__grStatsGC") == 1, sym


def _plain_increments(body):
    """increments of memory that is NOT _grStats (`incl`, `addl $0x1,`): Glide's
    own counters and loop variables."""
    lines = body.splitlines()
    n = 0
    for i, line in enumerate(lines):
        if re.search(r"\s(incl|addl\s+\$0x1,)\s", line):
            reloc = lines[i + 1] if i + 1 < len(lines) else ""
            if "R_386" in reloc and "__grStats" in reloc:
                continue
            n += 1
    return n


def test_makeroom_poll_loop_gains_no_instruction_with_stats_compiled_in(stubdir, tmp_path):
    """fifo.c with the stats compiled in has exactly the plain increments of
    fifo.c with -DGLIDE_STATS=0 (fifoStalls, stuckPolls, the bump counter):
    the first version's live `checks` was a fourth, once per poll."""
    _need_i686()
    on = _disasm(_obj("fifo.c", stubdir, tmp_path), "__grCommandTransportMakeRoom@12")
    off = _disasm(_obj("fifo.c", stubdir, tmp_path, ("-DGLIDE_STATS=0",)),
                  "__grCommandTransportMakeRoom@12")
    assert "__grStats" not in off
    assert _plain_increments(on) == _plain_increments(off) == 3, \
        (_plain_increments(on), _plain_increments(off))
    assert on.count("__grStatsOn") == 3          # the poll wait, the noHW reset, the wrap


# what the DLL already imports (objdump -p of the deployed 104fa84 build,
# md5 0fa2da0a), as gstats.o names them, plus libgcc's 64-bit division
# (static, -static-libgcc)
ALLOWED_UNDEFINED = {
    "_getenv", "_strlen", "_strcpy", "_memset", "_memcpy",
    "__imp__GetModuleHandleA@4", "__imp__GetProcAddress@8", "__imp__Sleep@4",
    "__imp__GetTickCount@0", "__imp__GetCurrentProcessId@0", "__imp__GetModuleFileNameA@12",
    "__imp__GetLocalTime@4", "__imp__OutputDebugStringA@4",
    "__imp__CreateFileA@28", "__imp__CloseHandle@4", "__imp__FlushFileBuffers@4",
    "__imp__GetLastError@0",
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
    # no C runtime file I/O: the DLL_PROCESS_DETACH write takes no CRT lock
    assert not und & {"_fopen", "_fwrite", "_fclose", "_fprintf", "_fflush"}, sorted(und)


def test_a_killed_runs_tree_is_swept_and_a_live_one_is_not(tmp_path):
    """2026-12-16: every suite run killed by `timeout -s KILL` left its 28 MB
    tree in tmpfs /tmp, because atexit does not run on SIGKILL - 48 had piled up
    (1.4 GB of RAM) while swap was full. The next run now removes trees older
    than any run; a fresh tree (a concurrent run's), another prefix and a
    symlink are left alone."""
    import time
    old = tmp_path / "glide_stats_tree_killedrun"
    fresh = tmp_path / "glide_stats_tree_liverun"
    other = tmp_path / "glide_pixstats_base_x"
    for d in (old, fresh, other):
        (d / "glide3x").mkdir(parents=True)
    link = tmp_path / "glide_stats_tree_link"
    link.symlink_to(old)
    ago = time.time() - 7 * 3600
    for d in (old, other):
        os.utime(d, (ago, ago))
    os.utime(link, (ago, ago), follow_symlinks=False)
    assert _sweep_stale("glide_stats_tree_", root=tmp_path) == 1
    assert not old.exists() and fresh.is_dir() and other.is_dir()
    assert link.is_symlink()
    # the old behaviour - nothing swept - is what filled /tmp
    assert _sweep_stale("glide_stats_tree_", root=tmp_path) == 0


def test_every_tree_maker_sweeps_first():
    """Both files make 28 MB trees; each maker must sweep its prefix first."""
    me = Path(__file__).read_text()
    pix = (Path(__file__).parent / "test_glide_pixstats.py").read_text()
    assert '_sweep_stale("glide_stats_tree_")' in me
    assert "def _tmpdir(prefix):\n    _sweep_stale(prefix)" in pix
