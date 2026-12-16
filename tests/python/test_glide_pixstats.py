"""Our h5 Glide's FX_GLIDE_STATS pixel counters ([retro3dfx PIXSTATS]; fork
voidsstr/retro3dfx-glide, branch retro3dfx-pixstats = retro3dfx-stats 04f57c2
+ the counters, base 104fa84; 2026-12-15; clean-room lane).

With FX_GLIDE_STATS=<file> set, the h5 Glide reads the VSA-100's own pixel
counters - fbiPixelsIn, fbiChromaFail, fbiZfuncFail, fbiAfuncFail,
fbiPixelsOut: five 24-bit registers per chip, the ones grGet(GR_STATS_PIXELS_*)
reads on the master alone - on EVERY chip, when the session starts and at
every counted swap, and writes them into the session's JSON line ("pixels":
totals, per-frame averages, z_fail/pixels_in, pixels per screen sample, each
chip's totals; and again inside "steady"). It answers how much of the fill the
card spends on pixels the depth test throws away - the most a hidden-geometry
culler in Glide (ReinventFX's "HSR") could save on this card.

tests/native/test_glide_pixstats.c pins the accounting value by value. This
file pins the SHAPE - the registers are read at the session's start and at the
counted swap and nowhere else, only while a session counts, and never written
- the line through a JSON parser, and that with FX_GLIDE_STATS unset the DLL
is 104fa84's code path call for call:

- compiled out (-DGLIDE_STATS=0, __LINE__ neutralised), every object of the
  C-trisetup Glide is 104fa84's byte for byte - code, data, relocations - and
  gstats.o is empty: the whole change sits in `#if GLIDE_STATS` regions;
- compiled in (the shipping build), every function calls exactly what it
  called in 104fa84 apart from calls into the stats code, and Glide reaches
  the stats code from 04f57c2's hook sites alone: the per-frame ones are
  behind `_grStatsOn` (the source checks here and in test_glide_stats.py),
  the four session edges (open, reopen, close, DLL detach) are calls that
  return at once while FX_GLIDE_STATS is unset; _grStatsOn is set only after
  FX_GLIDE_STATS was read (test_glide_stats.py). The counters added no call
  path: both of their reads sit inside gstats.c functions that only run while
  a session counts.

Where the fork source comes from: a fork clone whose gstats.h carries the
[retro3dfx PIXSTATS] marker (this worktree's voodoo-cleanroom/build/, else the
main tree's; GLIDE_PIXSTATS_TEST_VENDORED=1 skips that step); otherwise base
104fa84 - which every clone of the fork has - plus the change vendored at
voodoo-cleanroom/patches/h5-glide-pixstats/. The object-level proofs always
compile base + the vendored patch (no build artifacts), which
test_the_vendored_copies_are_the_fork_branch pins to the branch wherever a
clone has it. With no clone at all the source checks SKIP loudly; without the
mingw cross compiler the i686 checks SKIP loudly; a missing host C compiler
FAILS.
"""
import atexit
import functools
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CR = REPO / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
VENDOR = CR / "patches" / "h5-glide-pixstats"
PATCH = VENDOR / "h5-glide-pixstats.patch"
VENDORED_H = VENDOR / "gstats.h"
STATS_VENDORED_H = CR / "patches" / "h5-glide-stats" / "gstats.h"
NATIVE = REPO / "tests" / "native"
GSRC = "glide3x/h5/glide3/src"
MARK = "[retro3dfx PIXSTATS]"
I686 = shutil.which("i686-w64-mingw32-gcc")
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")
NM = shutil.which("i686-w64-mingw32-nm")
GIT = shutil.which("git")

# glide3x/h5/glide3/src/Makefile.mingw CDEFS for a release h5 build, plus
# build-stack.sh's OPTFLAGS (as test_glide_stats.py)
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
# the C sources of the C-trisetup DLL (Makefile.mingw GLIDE_OBJECTS + gxdraw)
C_OBJECTS = ("fifo distate gstrip distrip diget gsplash g3df gu gpci diglide disst ditex gsfc "
             "gbanner gerror gaa gdraw gglide glfb gsst gtex gtexdl gstats xtexdl_def gxdraw "
             "gthread winsurf").split()


# ---- where the fork source is ------------------------------------------------------------

def _patch_header():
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
    """A fork clone whose working tree is on the pixel-counter branch."""
    if os.environ.get("GLIDE_PIXSTATS_TEST_VENDORED"):
        return None
    for c in _clones():
        h = c / GSRC / "gstats.h"
        if h.is_file() and MARK in h.read_text(encoding="latin-1"):
            return c / "glide3x/h5"
    return None


def _archive(sha, tmp):
    for c in _clones():
        if not _has_commit(c, sha):
            continue
        arch = subprocess.run([GIT, "-C", str(c), "archive", "--format=tar", sha,
                               "glide3x/h5", "glide3x/swlibs", "swlibs"], capture_output=True)
        assert arch.returncode == 0, arch.stderr.decode(errors="replace")
        subprocess.run(["tar", "-x", "-C", str(tmp)], input=arch.stdout, check=True)
        return True
    return False


STALE_TREE_HOURS = 6


def _sweep_stale(prefix, root=None, max_age_h=STALE_TREE_HOURS):
    """Remove this prefix's trees left by earlier runs that were KILLED: atexit
    never runs on SIGKILL, and a suite run under `timeout -s KILL` on the loaded
    dev host leaves its 28 MB tree in /tmp - which is tmpfs, i.e. RAM. 2026-12-16:
    48 such trees (1.4 GB) had piled up across this file and test_glide_stats.py
    while swap was full. Only our own uid's dirs, and only ones far older than
    any test run, so a concurrent run's tree is never touched. Returns the count."""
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


def _tmpdir(prefix):
    _sweep_stale(prefix)
    tmp = Path(tempfile.mkdtemp(prefix=prefix))
    atexit.register(shutil.rmtree, tmp, True)
    return tmp


@functools.lru_cache(maxsize=None)
def _base_tree():
    """base 104fa84 alone, from any clone's object store."""
    base, _ = _patch_header()
    tmp = _tmpdir("glide_pixstats_base_")
    return tmp / "glide3x/h5" if _archive(base, tmp) else None


@functools.lru_cache(maxsize=None)
def _patched_tree():
    """base + the vendored patch, in a temp dir: what the object proofs compile."""
    base, _ = _patch_header()
    tmp = _tmpdir("glide_pixstats_tree_")
    if not _archive(base, tmp):
        return None
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tmp.parent))
    r = subprocess.run([GIT, "apply", "--whitespace=nowarn", str(PATCH)], cwd=tmp, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, f"the vendored patch no longer applies to {base}: {r.stderr}"
    return tmp / "glide3x/h5"


@functools.lru_cache(maxsize=None)
def _tree():
    t = _live_tree() or _patched_tree()
    if t is None:
        pytest.skip("no retro3dfx-glide clone with base 104fa84 (voodoo-cleanroom/build/"
                    "retro3dfx-glide, this worktree's or the main tree's) - the pixel "
                    "counters' read sites were NOT checked")
    return t


def _src(name, tree=None):
    return ((tree or _tree()) / "glide3/src" / name).read_text(encoding="latin-1")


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


def _all_sources(tree=None):
    t = tree or _tree()
    for d in ("glide3/src", "minihwc", "incsrc"):
        for p in sorted((t / d).glob("*.[ch]")):
            yield p


# ---- the vendored copies are the fork branch ----------------------------------------------

def test_the_vendored_copies_are_the_fork_branch():
    """patches/h5-glide-pixstats/ = base + the branch's change; its gstats.h = the
    one the patch creates; both = the branch wherever a clone has it."""
    pt = _patched_tree()
    if pt is None:
        pytest.skip("no retro3dfx-glide clone has base 104fa84 - the vendored patch was "
                    "NOT checked against the fork")
    assert (pt / "glide3/src/gstats.h").read_bytes() == VENDORED_H.read_bytes(), \
        "the vendored gstats.h is not the one the vendored patch creates - regenerate both"
    touched = re.findall(r"^diff --git a/(\S+) b/", PATCH.read_text(encoding="latin-1"), re.M)
    assert touched and all(t.startswith("glide3x/h5/") for t in touched), touched
    assert "glide3x/h5/glide3/src/diget.c" in touched and "glide3x/h5/glide3/src/gstats.c" in touched
    live = _live_tree()
    _, tip = _patch_header()
    if live is not None:
        root = live.parent.parent
        differ = [t for t in touched if (root / t).read_bytes() != (pt.parent.parent / t).read_bytes()]
        assert not differ, (f"the fork clone at {root} differs from base + the vendored patch in "
                            f"{differ}: regenerate voodoo-cleanroom/patches/h5-glide-pixstats/ "
                            f"(see the patch header)")
        return
    for c in _clones():
        if _has_commit(c, tip):
            for t in touched:
                blob = subprocess.run([GIT, "-C", str(c), "show", f"{tip}:{t}"],
                                      capture_output=True, check=True).stdout
                assert blob == (pt.parent.parent / t).read_bytes(), (tip, t)
            return
    pytest.skip(f"no clone has the branch tip {tip[:7]} (git fetch origin retro3dfx-pixstats) - "
                "the vendored patch was checked to apply, not against the branch")


def test_the_base_stats_change_is_inside_the_pixel_change():
    """The branch is retro3dfx-stats plus the counters: every file the STATS patch
    touches, the pixel patch touches too, and STATS' gstats.h functions are all
    still there (test_glide_stats.c compiles against this gstats.h where the
    clone is on this branch)."""
    stats_patch = CR / "patches/h5-glide-stats/h5-glide-stats.patch"
    if not stats_patch.is_file():
        pytest.skip("no vendored STATS patch in this checkout")
    stats = set(re.findall(r"^diff --git a/(\S+) b/", stats_patch.read_text(encoding="latin-1"), re.M))
    pix = set(re.findall(r"^diff --git a/(\S+) b/", PATCH.read_text(encoding="latin-1"), re.M))
    assert stats <= pix, sorted(stats - pix)
    old = set(re.findall(r"^(grst_\w+)\s*\(", STATS_VENDORED_H.read_text(), re.M))
    new = set(re.findall(r"^(grst_\w+)\s*\(", VENDORED_H.read_text(), re.M))
    assert old and old <= new, sorted(old - new)


def _native_run(tmp_path, extra=()):
    cc = _host_cc()
    assert cc, "no host C compiler (tried $CC, gcc, cc, clang)"
    exe = tmp_path / "t"
    r = subprocess.run([cc, "-std=c11", "-O0", "-Wall", "-Werror", *extra,
                        f"-I{NATIVE}", f"-I{NATIVE / 'stubs'}", str(NATIVE / "test_glide_pixstats.c"),
                        "-lm", "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    run = subprocess.run([str(exe)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-3000:]
    assert " passed --" in run.stdout, run.stdout[-500:]
    return run.stdout


def test_the_native_test_passes_on_the_vendored_header(tmp_path):
    assert "the vendored copy" in _native_run(tmp_path)


def test_the_native_test_passes_on_the_live_header(tmp_path):
    live = _live_tree()
    if live is None:
        pytest.skip("no fork clone on retro3dfx-pixstats - the native test ran on the vendored "
                    "copy only")
    h = live / "glide3/src/gstats.h"
    assert "the fork clone" in _native_run(tmp_path, (f'-DGPIXSTATS_TEST_LIVE="{h}"',))


# ---- the line is JSON, and it adds up ------------------------------------------------

DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define GRST_IMPLEMENTATION
#include "gstats.h"

#define FSTART 0x10000000UL
#define MS(x) ((grst_u64) (x) * 2000000ULL)

static unsigned long raw[GRST_PIX_CHIPS][GRST_PIX_REGS];

static void bump(unsigned int k, unsigned long in, unsigned long z, unsigned long a,
                 unsigned long out)
{
    raw[k][GRST_PIX_IN]  = (raw[k][GRST_PIX_IN] + in) & GRST_PIX_MASK;
    raw[k][GRST_PIX_Z]   = (raw[k][GRST_PIX_Z] + z) & GRST_PIX_MASK;
    raw[k][GRST_PIX_A]   = (raw[k][GRST_PIX_A] + a) & GRST_PIX_MASK;
    raw[k][GRST_PIX_OUT] = (raw[k][GRST_PIX_OUT] + out) & GRST_PIX_MASK;
}

/* The session _grStatsOpen / _grStatsSwapEnd make, through the same helpers:
 * mode argv[3] (0 none, 1 counters read, 2 FX_GLIDE_STATS_PIXELS=0), argv[4]
 * AA samples. LOAD frames of level load (1 MB of texels, 300 ms, a few
 * pixels), the DEMO (4 chips, each 196,608 pixels in a frame - one SLI
 * quarter of 1024x768 at depth complexity 1 - plus overdraw: chip k draws
 * 100,000 + 1,000k more and the depth test rejects 30% of what it draws, 10 ms
 * a frame), then ONE menu frame that uploads its art. */
int main(int argc, char **argv)
{
    static GrStatsState s;
    static char line[GRST_LINE_MAX];
    grst_report r;
    int i, n;
    unsigned int k;
    const int demo = atoi(argv[1]), load = atoi(argv[2]), mode = atoi(argv[3]);
    const unsigned long aa = (unsigned long) atoi(argv[4]);
    unsigned long p = FSTART + 0x400;
    grst_u64 t = MS(1);

    memset(&r, 0, sizeof(r));
    r.end = "close"; r.exe = "quake3.exe"; r.trisetup = "c"; r.pid = 4242;
    r.year = 2026; r.month = 12; r.day = 15; r.hour = 1; r.minute = 2; r.second = 3;
    r.width = 1024; r.height = 768; r.bpp = 32; r.aaSamples = aa; r.chips = 4;
    r.sli = 4; r.buffers = 2; r.refreshHz = 100; r.fifoSize = 0xFF000;
    r.tscHz = 2000000000ULL; r.tscHzSession = 2000001000ULL;
#ifdef GRST_PIX_REGS
    r.samplesPerChip = 1;
#endif
    s.tscOk = 1;
    for (k = 0; k < 4; k++)
        raw[k][GRST_PIX_IN] = 0xFF0000UL + 977 * k;     /* near the top: wraps early */
    grst_session_start(&s, p, t);
    if (mode == 1)
        grst_pix_start(&s, 4, raw, t, MS(40));
    else if (mode == 2)
        s.pixMode = GRST_PIXM_OFF;
    for (i = 0; i < load; i++) {
        grst_texels(&s, 1L << 20);
        for (k = 0; k < 4; k++)
            bump(k, 5000, 0, 0, 5000);
        p += 0x100;
        t += MS(300);
        grst_swap_wait(&s, 1000, 0);
        grst_pix_read(&s, raw, t);
        grst_frame_end(&s, p, t);
    }
    for (i = 0; i < demo; i++) {
        for (k = 0; k < 4; k++) {
            const unsigned long drawn = 196608UL + 100000UL + 1000UL * k;
            bump(k, drawn, drawn * 3 / 10, 100, drawn - drawn * 3 / 10 - 100);
        }
        grst_tri_result(&s, 1, grst_context_lost(1, 0), 36);
        p += 0x400;
        t += MS(10);
        grst_swap_wait(&s, 20000, 0);
        grst_pix_read(&s, raw, t);
        grst_frame_end(&s, p, t);
    }
    grst_texels(&s, 4096);                      /* the main menu */
    for (k = 0; k < 4; k++)
        bump(k, 7, 0, 0, 7);
    p += 0x80;
    t += MS(10);
    grst_swap_wait(&s, 1000, 0);
    grst_pix_read(&s, raw, t);
    grst_frame_end(&s, p, t);
    r.wallUs = (t - MS(1)) / 2000;
    r.fifoBytes = grst_fifo_total(&s, p);
    grst_session_end(&s);
    n = grst_format_line(line, sizeof(line), &r, &s);
    if (n < 0)
        return 3;
    fwrite(line, 1, (size_t) n, stdout);
    return 0;
}
"""

# the same session for the STATS-only header, which has no pixel functions
STATS_ONLY = (DRIVER.replace("    if (mode == 1)\n        grst_pix_start(&s, 4, raw, t, MS(40));\n"
                             "    else if (mode == 2)\n        s.pixMode = GRST_PIXM_OFF;\n", "")
              .replace("        grst_pix_read(&s, raw, t);\n", "")
              .replace("    grst_pix_read(&s, raw, t);\n", "")
              .replace("#define GRST_IMPLEMENTATION\n", "#define GRST_IMPLEMENTATION\n"
                       "#define GRST_PIX_CHIPS 4\n#define GRST_PIX_IN 0\n#define GRST_PIX_Z 2\n"
                       "#define GRST_PIX_A 3\n#define GRST_PIX_OUT 4\n#define GRST_PIX_MASK 0xFFFFFFUL\n"
                       "#define GRST_PIX_REGS_ 5\n")
              .replace("raw[GRST_PIX_CHIPS][GRST_PIX_REGS]", "raw[GRST_PIX_CHIPS][GRST_PIX_REGS_]")
              .replace("    unsigned long p = FSTART + 0x400;\n",
                       "    unsigned long p = FSTART + 0x400;\n    (void) mode;\n"))


def _build_driver(tmp, header_dir, source, name):
    cc = _host_cc()
    assert cc, ("no host C compiler (tried $CC, gcc, cc, clang) - the pixel line would go "
                "unparsed; install one rather than skipping")
    (tmp / f"{name}.c").write_text(source)
    exe = tmp / name
    r = subprocess.run([cc, "-std=c11", "-O1", "-Wall", "-Werror", f"-I{header_dir}",
                        str(tmp / f"{name}.c"), "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    return exe


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    return _build_driver(tmp_path_factory.mktemp("glide_pixstats_line"),
                         _tree() / "glide3/src", DRIVER, "driver")


def _line(exe, demo, load=3, mode=1, aa=1):
    r = subprocess.run([str(exe), str(demo), str(load), str(mode), str(aa)], capture_output=True)
    assert r.returncode == 0, r
    raw = r.stdout
    assert raw.endswith(b"\n") and raw.count(b"\n") == 1, "one line"
    assert all(b < 0x80 for b in raw), "ASCII"
    return raw, json.loads(raw)


PIX_METRICS = {"pixels_in", "chroma_fail", "z_fail", "a_fail", "pixels_out"}
PIX_SESSION = {"sampled", "chips", "samples_per_chip", "screen_samples", "scope", "reads",
               "wrap_unsure", "app_resets", "z_fail_ratio", "depth_complexity", "by_chip"} | PIX_METRICS
PIX_STEADY = {"sampled", "reads", "wrap_unsure", "app_resets", "z_fail_ratio",
              "depth_complexity"} | PIX_METRICS


def _demo_frame(k):
    drawn = 196608 + 100000 + 1000 * k
    z = drawn * 3 // 10
    return drawn, z, 100, drawn - z - 100


def test_the_pixel_block_is_json_and_every_per_frame_value_is_total_over_frames(driver):
    demo, load = 1260, 3
    _, j = _line(driver, demo, load)
    frames = load + demo + 1
    px = j["pixels"]
    assert set(px) == PIX_SESSION, sorted(set(px) ^ PIX_SESSION)
    assert px["sampled"] is True and px["chips"] == 4 and px["samples_per_chip"] == 1
    assert px["screen_samples"] == 1024 * 768
    assert "by_chip[0] is the master" in px["scope"] and "every chip summed" in px["scope"]
    assert px["reads"] == frames and px["app_resets"] == 0
    assert px["wrap_unsure"] == load           # the load's 300 ms frames, nothing else
    for m in PIX_METRICS:
        assert set(px[m]) == {"total", "per_frame"}, m
        assert abs(px[m]["per_frame"] - px[m]["total"] / frames) <= 0.001 + 1e-9, (m, px[m])
    # the board's totals are the chips' sums
    assert len(px["by_chip"]) == 4
    for m in PIX_METRICS:
        assert sum(c[m] for c in px["by_chip"]) == px[m]["total"], m
    want_in = sum(load * 5000 + demo * _demo_frame(k)[0] + 7 for k in range(4))
    assert px["pixels_in"]["total"] == want_in     # exact across ~30 wraps of each counter
    assert px["z_fail_ratio"] == round(px["z_fail"]["total"] / want_in, 4)
    assert px["depth_complexity"] == round(want_in / frames / (1024 * 768), 3)


def test_the_steady_block_is_the_demo_frames_pixels(driver):
    demo, load = 140, 3
    _, j = _line(driver, demo, load)
    st = j["steady"]
    assert (st["first_frame"], st["last_frame"], st["frames"]) == (load + 1, load + demo, demo)
    px = st["pixels"]
    assert set(px) == PIX_STEADY, sorted(set(px) ^ PIX_STEADY)
    assert px["reads"] == demo and px["wrap_unsure"] == 0 and px["app_resets"] == 0
    per = [_demo_frame(k) for k in range(4)]
    assert px["pixels_in"]["total"] == demo * sum(f[0] for f in per)
    assert px["z_fail"]["total"] == demo * sum(f[1] for f in per)
    assert px["a_fail"]["total"] == demo * 400
    assert px["pixels_out"]["total"] == demo * sum(f[3] for f in per)
    assert px["chroma_fail"]["total"] == 0
    # 30% of what was drawn, rejected by the depth test; 1.516 layers a sample
    assert px["z_fail_ratio"] == 0.3
    assert px["depth_complexity"] == round(sum(f[0] for f in per) / (1024 * 768), 3) == 1.516
    # the whole session's block carries the load and the menu too
    assert j["pixels"]["pixels_in"]["total"] > px["pixels_in"]["total"]


def test_aa_divides_by_every_sample_of_the_screen(driver):
    _, j = _line(driver, 30, 0, aa=4)
    assert j["pixels"]["screen_samples"] == 1024 * 768 * 4
    assert j["steady"]["pixels"]["depth_complexity"] == round(
        sum(_demo_frame(k)[0] for k in range(4)) / (1024 * 768 * 4), 3)


def test_switched_off_the_line_says_so_and_steady_has_no_block(driver):
    _, j = _line(driver, 30, 3, mode=2)
    assert j["pixels"] == {"sampled": False, "why": "FX_GLIDE_STATS_PIXELS=0"}
    assert "pixels" not in j["steady"]


def test_without_the_counters_set_up_the_line_is_the_base_stats_line(driver, tmp_path):
    """A session that never set the counters up (mode 0) writes the STATS line of
    04f57c2 byte for byte: the same session through the vendored STATS-only
    gstats.h."""
    raw, j = _line(driver, 50, 3, mode=0)
    assert "pixels" not in j and "pixels" not in j["steady"]
    base_exe = _build_driver(tmp_path, STATS_VENDORED_H.parent, STATS_ONLY, "stats_only")
    base = subprocess.run([str(base_exe), "50", "3", "0", "1"], capture_output=True, check=True).stdout
    assert raw == base


# ---- the shape: read at the session start and the counted swap, never written -------------

STATS_FIELD = re.compile(r"\bstats\s*\.\s*fbi(PixelsIn|ChromaFail|ZfuncFail|AfuncFail|PixelsOut)\b")


def _counter_reads(tree):
    """{file: [(function header line, register), ...]} for every use of the five
    counter registers in the h5 sources (comments and strings excluded)."""
    out = {}
    for p in _all_sources(tree):
        text = p.read_text(encoding="latin-1")
        b = _blank(text)
        for m in STATS_FIELD.finditer(b):
            out.setdefault(p.name, []).append((b.count("\n", 0, m.start()) + 1, m.group(1)))
    return out


def test_the_counters_are_read_where_104fa84_read_them_and_in_gstats_c_alone():
    base = _base_tree()
    if base is None:
        pytest.skip("no clone has base 104fa84")
    now, then = _counter_reads(_tree()), _counter_reads(base)
    # 104fa84: grGet's five cases in diget.c, and h3regs.h's declaration
    assert set(then) == {"diget.c", "h3regs.h"} or set(then) == {"diget.c"}, then
    assert [r for _, r in now["diget.c"]] == [r for _, r in then["diget.c"]], \
        "grGet(GR_STATS_PIXELS_*) is not the place the counters are read for FX_GLIDE_STATS"
    added = {f: v for f, v in now.items() if f not in then}
    assert set(added) == {"gstats.c"}, added
    g = _src("gstats.c")
    start = g.index("\ngrstPixRaw(GrGC *gc, unsigned int chips")
    end = g.index(_func(g, "\ngrstPixRaw(GrGC *gc, unsigned int chips"), start)
    end += len(_func(g, "\ngrstPixRaw(GrGC *gc, unsigned int chips"))
    lines = [ln for ln, _ in added["gstats.c"]]
    first, last = g.count("\n", 0, start) + 1, g.count("\n", 0, end) + 1
    assert len(lines) == 5 and all(first <= ln <= last for ln in lines), lines
    assert sorted(r for _, r in added["gstats.c"]) == sorted(
        ["PixelsIn", "ChromaFail", "ZfuncFail", "AfuncFail", "PixelsOut"])


def _call_sites(text, name):
    b = _blank(text)
    return [m.start() for m in re.finditer(r"\b" + re.escape(name) + r"\s*\(", b)]


def _function_of(text, pos):
    """The name of the function definition enclosing offset pos."""
    b = _blank(text)
    depth, start = 0, None
    for i, ch in enumerate(b[:pos]):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
    assert depth > 0 and start is not None, "not inside a function"
    head = b[:start].rstrip()
    m = re.search(r"(\w+)\s*\([^;{}]*\)\s*$", head, re.S)
    assert m, head[-200:]
    return m.group(1)


def test_the_counters_are_read_at_the_session_start_and_the_counted_swap_only():
    g = _src("gstats.c")
    sites = _call_sites(g, "grstPixRaw")
    defs = [s for s in sites if g[:s].rstrip().endswith("void")]
    calls = sorted(_function_of(g, s) for s in sites if s not in defs)
    assert len(defs) == 1, defs
    assert calls == ["_grStatsOpen", "_grStatsSwapEnd"], calls
    for p in _all_sources():
        if p.name in ("gstats.c", "gstats.h"):
            continue
        text = p.read_text(encoding="latin-1")
        for name in ("grstPixRaw", "grst_pix_read", "grst_pix_start"):
            assert not _call_sites(text, name), (p.name, name)
    h = _src("gstats.h")
    assert len(_call_sites(h, "grst_pix_read")) == 1 and len(_call_sites(h, "grst_pix_start")) == 1, \
        "gstats.h defines them and calls neither"


def _swap_read_problems(g):
    """What is wrong with the swap read in gstats.c (empty = nothing)."""
    out = []
    try:
        se = _blank(_func(g, "\n_grStatsSwapEnd(GrGC *gc, unsigned long spins)"))
    except (ValueError, AssertionError):
        return ["no _grStatsSwapEnd"]
    want = ["if (_grStats.pixMode == GRST_PIXM_ON) {",
            "grstPixRaw(gc, _grStats.pixChips, raw);",
            "grst_pix_read(&_grStats, raw, now);",
            "grst_frame_end(&_grStats,"]
    at = [se.find(w) for w in want]
    if min(at) < 0:
        out.append(f"missing {[w for w, a in zip(want, at) if a < 0]}")
    elif at != sorted(at):
        out.append("the read is not behind pixMode, or not before the frame-boundary snapshot")
    else:
        # the guard's block: from its '{' to the matching '}'
        o = at[0] + len(want[0]) - 1
        depth, close = 0, None
        for i in range(o, len(se)):
            depth += {"{": 1, "}": -1}.get(se[i], 0)
            if depth == 0:
                close = i
                break
        reads = [m.start() for m in re.finditer(r"\b(grstPixRaw|grst_pix_read)\s*\(", se)]
        if close is None or close > at[3]:
            out.append("the pixMode block does not close before the frame end")
        elif any(not (o < r < close) for r in reads):
            out.append("a counter read outside the pixMode block")
    for p in ("grstFinish(const char *end, int processExit)", "_grStatsClose(GrGC *gc, const char *end)",
              "_grStatsDetach(int processExit)", "_grStatsDrawTriangle(GrGC *gc,"):
        try:
            body = _blank(_func(g, "\n" + p))
        except (ValueError, AssertionError):
            continue
        if re.search(r"\bgrstPixRaw\s*\(|\bgrst_pix_read\s*\(", body):
            out.append(f"a counter read in {p.split('(')[0]}")
    return out


def test_the_swap_read_is_behind_the_session_and_before_the_frame_end():
    assert not _swap_read_problems(_src("gstats.c")), _swap_read_problems(_src("gstats.c"))


def test_the_swap_read_checker_fires_on_mutated_source():
    g = _src("gstats.c")
    assert not _swap_read_problems(g)
    early = g.replace("  grst_swap_wait(&_grStats, now - _grStats.swapT0, spins);\n",
                      "  grst_swap_wait(&_grStats, now - _grStats.swapT0, spins);\n"
                      "  grstPixRaw(gc, 4, 0);\n", 1)
    assert early != g and _swap_read_problems(early)
    late = g.replace("  grst_frame_end(&_grStats, (grst_uptr) gc->cmdTransportInfo.fifoPtr, now);\n}",
                     "  grst_frame_end(&_grStats, (grst_uptr) gc->cmdTransportInfo.fifoPtr, now);\n"
                     "  grst_pix_read(&_grStats, 0, now);\n}", 1)
    assert late != g and _swap_read_problems(late)
    fin = g.replace("  t1 = _grStats.tscOk ? grst_rdtsc() : 0;\n",
                    "  t1 = _grStats.tscOk ? grst_rdtsc() : 0;\n  grstPixRaw(gc, 4, 0);\n", 1)
    assert fin != g and _swap_read_problems(fin)


def test_the_swap_hook_runs_only_while_a_session_counts_its_gc():
    """_grStatsSwapEnd has one caller, grBufferSwap, behind `if (stOn)`; stOn is
    set only under `if (GR_STATS_GC(gc))`, all inside `#if GLIDE_STATS`."""
    sites = {p.name: _call_sites(p.read_text(encoding="latin-1"), "_grStatsSwapEnd")
             for p in _all_sources()}
    sites = {k: v for k, v in sites.items() if v}
    assert set(sites) == {"gglide.c", "gstats.c", "fxglide.h"}, sites
    assert len(sites["gglide.c"]) == 1
    gl = _src("gglide.c")
    b = _blank(gl)
    pos = sites["gglide.c"][0]
    entry = b.index("GR_ENTRY(grBufferSwap")
    nxt = re.search(r"\bGR_(?:EXT_|DI)?ENTRY\(", b[entry + 10:])
    assert entry < pos and (nxt is None or pos < entry + 10 + nxt.start()), "not in grBufferSwap"
    assert gl.count("\n", 0, pos) + 1 in _if_stats_lines(gl)
    assert re.search(r"if \(stOn\)\s*$", b[:pos]), "the call is behind stOn"
    sw = b[b.index("GR_ENTRY(grBufferSwap"):pos]
    sets = [m.start() for m in re.finditer(r"\bstOn\s*=\s*1\s*;", sw)]
    assert len(sets) == 1 and re.search(r"if \(GR_STATS_GC\(gc\)\) \{\s*$", sw[:sets[0]])
    assert re.search(r"int stOn = 0;", sw)


def test_the_first_read_comes_after_the_environment_and_the_files_open():
    g = _src("gstats.c")
    opn = _blank(_func(g, "\n_grStatsOpen(GrGC *gc)"))
    order = ["if (!gc || !grstEnabled())",
             "f = grstOpenAppend(grstPath);",
             "memset(&_grStats, 0, sizeof(_grStats));",
             "grst_session_start(&_grStats,",
             "if (grstPixOff()) {",
             "_grStats.pixMode = GRST_PIXM_OFF;",
             "_grStats.pixMode = GRST_PIXM_NOREGS;",
             "grstPixRaw(gc, chips, raw);",
             "grst_pix_start(&_grStats, chips, raw, grstT0,",
             "_grStatsOn = 1;"]
    at = [opn.find(w) for w in order]
    assert min(at) >= 0, [w for w, a in zip(order, at) if a < 0]
    assert at == sorted(at), "the first read is not where it belongs"
    # the read is skipped when FX_GLIDE_STATS_PIXELS=0 or nothing is mapped
    tail = opn[at[4]:at[9]]
    assert re.search(r"if \(grstPixOff\(\)\) \{\s*_grStats.pixMode = GRST_PIXM_OFF;\s*\} else \{", tail)
    assert re.search(r"if \(!chips\) \{\s*_grStats.pixMode = GRST_PIXM_NOREGS;\s*\} else \{", tail)
    # the rate bound needs a calibrated TSC, else wrap_unsure is null
    assert re.search(r"\(_grStats.tscOk && grstRep.tscHz\)\s*\?\s*grst_muldiv\(grstRep.tscHz, "
                     r"GRST_PIX_SAFE_US, 1000000\) : 0", tail)


WRITES = re.compile(r"\b(GR_SET\w*|SET|SET16|SETF|SET_FIFO|STORE\w*|REG_GROUP_\w+|GR_CAGP_SET|"
                    r"_grSstResetPerfStats|grReset|grSstResetPerfStats|_grChipMask|"
                    r"FIFO_LINEAR_WRITE_\w+)\s*\(")


def _register_writes(body):
    """What in a function body is not a plain READ of a counter register: every
    use of the register pointer `regs` must be GR_GET(regs->stats.fbi...), and
    nothing may be assigned through gc->."""
    out = []
    uses = len(re.findall(r"\bregs\s*->", body))
    reads = len(re.findall(r"=\s*GR_GET\(regs->stats\.fbi\w+\);", body))
    if uses != reads:
        out.append(f"{uses - reads} use(s) of the register block that are not a counter read")
    if re.search(r"\bgc->[^;=]*[^=!<>]=[^=]", body):
        out.append("an assignment through gc->")
    return out


def test_nothing_in_the_pixel_code_writes_to_the_card_or_resets_the_counters():
    g = _src("gstats.c")
    b = _blank(g)
    # no write, no reset, no nopCMD anywhere in gstats.c
    assert not WRITES.search(b), WRITES.search(b)
    assert "nopCMD" not in b
    raw = _blank(_func(g, "\ngrstPixRaw(GrGC *gc, unsigned int chips"))
    assert not _register_writes(raw), _register_writes(raw)
    for fn in ("\ngrstPixChips(GrGC *gc)", "\ngrstPixOff(void)", "\n_grStatsSwapEnd(GrGC *gc,"):
        body = _blank(_func(g, fn))
        assert not WRITES.search(body) and not _register_writes(body), fn


def test_the_write_checker_fires_on_mutated_source():
    g = _src("gstats.c")
    reset = g.replace("    raw[k][GRST_PIX_IN]     = GR_GET(regs->stats.fbiPixelsIn);",
                      "    raw[k][GRST_PIX_IN]     = GR_GET(regs->stats.fbiPixelsIn);\n"
                      "    GR_SET(BROADCAST_ID, regs, nopCMD, 1);", 1)
    assert reset != g and WRITES.search(_blank(reset))
    poke = _blank(_func(g.replace("    raw[k][GRST_PIX_IN]     = GR_GET(regs->stats.fbiPixelsIn);",
                                  "    regs->stats.fbiPixelsIn = 0;", 1),
                        "\ngrstPixRaw(GrGC *gc, unsigned int chips"))
    assert _register_writes(poke)
    clear = _blank(_func(g.replace("  if (!gc->sstRegs)\n    return 0;",
                                   "  if (!gc->sstRegs)\n    return 0;\n  gc->chipCount = 1;", 1),
                         "\ngrstPixChips(GrGC *gc)"))
    assert _register_writes(clear)
    assert _register_writes("  raw[k][0] = GR_GET(regs->stats.fbiPixelsIn);\n  x = regs->status;\n")


def test_FX_GLIDE_STATS_PIXELS_is_read_from_the_process_environment_only():
    g = _src("gstats.c")
    off = _func(g, "\ngrstPixOff(void)")
    assert 'grst_pix_env_off(getenv("FX_GLIDE_STATS_PIXELS"))' in off
    assert "GETENV(" not in _blank(off) and "hwcGetenv" not in _blank(off)
    for p in _all_sources():
        if p.name in ("gstats.c", "gstats.h"):
            continue
        assert "FX_GLIDE_STATS_PIXELS" not in p.read_text(encoding="latin-1"), p.name
    # read when a session starts, nowhere else
    assert len(_call_sites(g, "grstPixOff")) == 2           # the definition and one call
    assert _function_of(g, _call_sites(g, "grstPixOff")[1]) == "_grStatsOpen"


# ---- the app's own reset is counted, and changes nothing else -----------------------

def _reset_case(text):
    b = text[text.index("GR_DIENTRY(grReset"):]
    s = b.index("case GR_STATS_PIXELS:")
    return b[s:b.index("case GR_STATS_TRIANGLES:", s)]


def _strip_stats_regions(text):
    """text without its `#if GLIDE_STATS` regions (their #if/#endif lines and any
    conditional nested in them) - what the preprocessor keeps with GLIDE_STATS 0."""
    out, stack = [], []
    for line in text.splitlines(keepends=True):
        s = line.strip()
        inside = any(stack)
        if re.match(r"#\s*if(n?def)?\b", s):
            stack.append(inside or bool(re.match(r"#\s*if\s+GLIDE_STATS\b", s)))
            if stack[-1]:
                continue
        elif re.match(r"#\s*endif\b", s):
            if stack and stack.pop():
                continue
        elif inside:
            continue
        out.append(line)
    return "".join(out)


def test_the_region_stripper_keeps_what_the_preprocessor_keeps():
    text = ("a\n#if GLIDE_STATS\nb\n#ifdef X\nc\n#else\nd\n#endif\ne\n#endif\n"
            "#ifdef Y\nf\n#else\ng\n#endif\nh\n")
    assert _strip_stats_regions(text) == "a\n#ifdef Y\nf\n#else\ng\n#endif\nh\n"


def _hook_problems(text):
    """test_glide_stats.py's hook rules, for a file it does not list."""
    blank = _blank(text)
    inside = _if_stats_lines(text)
    ref = re.compile(r"\b(_grStats\w*|grst_\w+|GRST_\w+|GR_STATS_ON|GR_STATS_GC)\b")
    refs = [no for no, line in enumerate(blank.splitlines(), 1) if ref.search(line)]
    out = []
    if not refs:
        out.append("no hook found")
    stray = [no for no in refs if no not in inside]
    if stray:
        out.append(f"stats code outside #if GLIDE_STATS at lines {stray}")
    if re.search(r"#\s*if\s+GLIDE_STATS\b(?:(?!#\s*endif).)*#\s*else", text, re.S):
        out.append("an #else arm under #if GLIDE_STATS")
    if re.search(r"\bGR_STATS_ON\(\)", blank):
        out.append("a bare GR_STATS_ON() - the hook must test the counted GC")
    return out


def test_an_app_reset_is_counted_and_grReset_is_otherwise_104fa84s():
    d = _src("diget.c")
    assert not _hook_problems(d), _hook_problems(d)
    case = _reset_case(d)
    assert re.search(r"#if GLIDE_STATS\s*(/\*.*?\*/\s*)?if \(GR_STATS_GC\(gc\)\)\s*"
                     r"_grStats\.c\[GRST_PX_RESETS\]\+\+;\s*#endif\s*#if defined\(GLIDE3\) && "
                     r"\(GLIDE3_ALPHA\)\s*_grSstResetPerfStats\(\);", case, re.S), case
    base = _base_tree()
    if base is None:
        pytest.skip("no clone has base 104fa84 - grReset was not compared")
    assert _strip_stats_regions(d) == _src("diget.c", base), \
        "diget.c differs from 104fa84's outside its #if GLIDE_STATS region"


def test_the_hook_checker_fires_on_mutated_source():
    d = _src("diget.c")
    stray = d.replace("#if GLIDE_STATS\n    /* [retro3dfx PIXSTATS]", "#if 1\n    /* [retro3dfx PIXSTATS]", 1)
    assert stray != d and _hook_problems(stray)
    bare = d.replace("    if (GR_STATS_GC(gc))\n      _grStats.c[GRST_PX_RESETS]++;",
                     "    if (GR_STATS_ON())\n      _grStats.c[GRST_PX_RESETS]++;", 1)
    assert bare != d and _hook_problems(bare)


# ---- i686: compiles, imports nothing new, and OFF is 104fa84 call for call -----------------

def _need_i686():
    if not (I686 and OBJDUMP and NM):
        pytest.skip("i686-w64-mingw32-gcc/objdump/nm absent - the h5 sources were NOT compiled")
    if _patched_tree() is None or _base_tree() is None:
        pytest.skip("no clone has base 104fa84 - the h5 sources were NOT compiled")


@pytest.fixture(scope="module")
def stubdir(tmp_path_factory):
    """The build generates fxinline.h (fxgasm), fxgasm.h and fxbldno.h; the C
    triangle setup compiles none of fxinline.h's offsets into code, and
    fxbldno.h is Makefile.mingw's BUILD_NUMBER 40404."""
    d = tmp_path_factory.mktemp("glide_pixstats_inc")
    (d / "fxinline.h").write_text(
        "#ifndef __FX_INLINE_H__\n#define __FX_INLINE_H__\n"
        "#define kTriProcOffset 0x9558UL\n#define kInternalFogTableEntryCount 0x40\n"
        "#define kTLSOffset 0x8UL\n#define kLostContextOffset 0x96e4UL\n#endif\n")
    (d / "fxbldno.h").write_text("#define BUILD_NUMBER\t\t40404\n#define BUILD_NUMBER_STR\t\"40404\"\n")
    return d


def _flags(tree, variant, stubdir):
    inc = [tree / "glide3/src", tree / "incsrc", tree / "minihwc", stubdir,
           tree.parent / "swlibs/fxmisc", tree.parent / "swlibs/newpci/pcilib",
           tree.parent / "swlibs/fxmemmap", tree.parent / "swlibs/texus2/lib"]
    return ["-m32", "-Wall"] + [f"-I{p}" for p in inc] + CDEFS + VARIANTS[variant] + OPT


def _compile(tree, name, out, stubdir, variant="c", extra=()):
    """`name`.c of tree -> out, compiled as Makefile.mingw does it: from the source
    directory with the file's own name (so __FILE__ is "name.c" in every tree)."""
    r = subprocess.run([I686] + _flags(tree, variant, stubdir) + list(extra) +
                       ["-c", f"{name}.c", "-o", str(out)], cwd=tree / "glide3/src",
                       capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, (name, r.stderr[-3000:])
    return r.stderr


def _compile_all(tree, outdir, stubdir, extra=()):
    outdir.mkdir(parents=True, exist_ok=True)
    names = [n for n in C_OBJECTS if (tree / "glide3/src" / f"{n}.c").is_file()]

    def one(n):
        o = outdir / f"{n}.o"
        _compile(tree, n, o, stubdir, extra=extra)
        return n, o
    with ThreadPoolExecutor(max_workers=min(16, os.cpu_count() or 4)) as ex:
        return dict(ex.map(one, names))


def _dump(obj):
    """Everything in an object that the DLL gets from it: the disassembly with its
    relocations and every section's bytes."""
    d = subprocess.run([OBJDUMP, "-dr", "--no-show-raw-insn", str(obj)],
                       capture_output=True, text=True, check=True).stdout
    s = subprocess.run([OBJDUMP, "-s", "-r", str(obj)], capture_output=True, text=True,
                       check=True).stdout
    return d.split("\n", 3)[-1] + s.split("\n", 3)[-1]


@pytest.fixture(scope="module")
def objects(tmp_path_factory, stubdir):
    _need_i686()
    d = tmp_path_factory.mktemp("glide_pixstats_objs")
    nolines = ("-D__LINE__=0",)              # line numbers move with every inserted line
    return {"base": _compile_all(_base_tree(), d / "base", stubdir),
            "base_nl": _compile_all(_base_tree(), d / "base_nl", stubdir, nolines),
            "off_nl": _compile_all(_patched_tree(), d / "off_nl", stubdir,
                                   ("-DGLIDE_STATS=0",) + nolines),
            "on": _compile_all(_patched_tree(), d / "on", stubdir)}


def test_compiled_out_every_object_is_104fa84s_byte_for_byte(objects):
    """-DGLIDE_STATS=0: the whole change is `#if GLIDE_STATS` regions and
    declarations - every object is 104fa84's, code, data and relocations
    (__LINE__ is neutralised in both: an inserted line moves the line numbers
    GR_CHECK_SIZE and friends compile in), and gstats.o holds no code."""
    base, off = objects["base_nl"], objects["off_nl"]
    assert set(off) - set(base) == {"gstats"}, sorted(set(off) ^ set(base))
    differ = [n for n in base if _dump(base[n]) != _dump(off[n])]
    assert not differ, differ
    assert "<" not in _dump(off["gstats"]).split("Contents of section", 1)[0], \
        "gstats.o compiled out still has functions"


FUNC = re.compile(r"^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n\n[0-9a-f]+ <|\nDisassembly of section|\Z)",
                  re.S | re.M)
RELOC = re.compile(r"^\s+[0-9a-f]+: (?:DISP32|dir32|R_386_PC32|R_386_32)\s+(\S+)\s*$")


def _is_stats(sym):
    return sym.startswith(("__grStats", "_grst_"))


def _calls(obj):
    """{function: Counter((call|jmp, target))} - a target is the relocation's
    symbol, `indirect`, or for a call inside the object the callee's name."""
    d = subprocess.run([OBJDUMP, "-dr", "--no-show-raw-insn", str(obj)],
                       capture_output=True, text=True, check=True).stdout
    out = {}
    for m in FUNC.finditer(d):
        fn = re.sub(r"\.cold(\.\d+)?$", "", m.group(1))
        lines = m.group(2).splitlines()
        cnt = out.setdefault(fn, Counter())
        for i, ln in enumerate(lines):
            mm = re.search(r"\t(call|jmp)\s+(\S.*)$", ln)
            if not mm:
                continue
            op, arg = mm.groups()
            rel = RELOC.match(lines[i + 1]) if i + 1 < len(lines) else None
            if arg.startswith("*"):
                cnt[(op, "indirect")] += 1
            elif rel:
                cnt[(op, rel.group(1))] += 1
            elif op == "call":
                sym = re.search(r"<([^>+]+)", arg)
                cnt[(op, sym.group(1) if sym else "?")] += 1
    return out


def test_compiled_in_every_function_calls_what_104fa84s_did_call_for_call(objects):
    """The shipping build (GLIDE_STATS=1): in every function of every object, the
    calls other than those into the stats code (gstats.c's _grStats*, a grst_*
    helper gcc kept out of line) are 104fa84's - as a multiset, direct targets
    by symbol, indirect calls counted. With _grStatsOn clear none of the stats
    calls is reached, so the old code path runs call for call."""
    base, on = objects["base"], objects["on"]
    bad, compared = [], 0
    functions = sum(len(_calls(o)) for o in base.values())
    for n in base:
        cb, cp = _calls(base[n]), _calls(on[n])
        new = {f for f in set(cp) - set(cb) if not _is_stats(f)}
        assert not new, (n, sorted(new))
        for fn in set(cb) | set(cp):
            if _is_stats(fn):
                continue
            x = cb.get(fn, Counter())
            y = Counter({k: v for k, v in cp.get(fn, Counter()).items() if not _is_stats(k[1])})
            compared += 1
            if x != y:
                bad.append((n, fn, dict(x - y), dict(y - x)))
    assert compared == functions > 200, (compared, functions)   # every one of 104fa84's
    assert not bad, bad
    # and Glide calls into the stats code from the 04f57c2 hook sites alone: the
    # pixel counters added no call path (grReset's hook is an increment)
    into = {(n, fn, re.sub(r"\.(constprop|isra|part)\.\d+$", "", t))
            for n in on if n != "gstats" for fn, c in _calls(on[n]).items() if not _is_stats(fn)
            for _, t in c if _is_stats(t)}
    assert into <= STATS_CALL_SITES, sorted(into - STATS_CALL_SITES)
    assert {x for x in STATS_CALL_SITES if x[2].startswith("__grStats")} <= into, \
        sorted(STATS_CALL_SITES - into)


# Every call from Glide into gstats.c in the shipping build. The four session
# edges (open, reopen, close, DLL detach) are calls that return at once while
# FX_GLIDE_STATS is unset - no register read, no FIFO word (04f57c2's design,
# run on .124 as opt_round1 S0: 108.4 fps against 108.4 without the build);
# the rest are behind _grStatsOn. gcc may keep grst_vertex_array out of line.
STATS_CALL_SITES = {
    ("distrip", "_grDrawVertexArray@12", "_grst_vertex_array"),
    ("distrip", "_grDrawVertexArrayContiguous@16", "_grst_vertex_array"),
    ("gdraw", "_grDrawTriangle@12", "__grStatsDrawTriangle"),
    ("gglide", "_grBufferSwap@4", "__grStatsSwapEnd"),
    ("gpci", "_DllMain@12", "__grStatsDetach"),
    ("gsst", "_grSstWinClose@4", "__grStatsClose"),
    ("gsst", "_grSstWinOpenExt@32", "__grStatsClose"),
    ("gsst", "_grSstWinOpenExt@32", "__grStatsOpen"),
}


def test_the_call_checker_fires_on_a_changed_call():
    """_calls tells an extra call apart: the multiset test cannot only say yes."""
    _need_i686()
    tmp = _tmpdir("glide_pixstats_calls_")
    (tmp / "a.c").write_text("void g(void); void h(void); void f(void) { g(); }\n")
    (tmp / "b.c").write_text("void g(void); void h(void); void f(void) { g(); h(); }\n")
    objs = []
    for n in ("a", "b"):
        subprocess.run([I686, "-m32", "-O2", "-c", f"{n}.c", "-o", f"{n}.o"], cwd=tmp, check=True)
        objs.append(_calls(tmp / f"{n}.o"))
    assert objs[0]["_f"] != objs[1]["_f"]
    assert objs[1]["_f"][("jmp", "_h")] + objs[1]["_f"][("call", "_h")] == 1


def test_the_pixstats_sources_compile_for_i686_with_no_warning_in_their_code(stubdir, tmp_path):
    _need_i686()
    tree = _patched_tree()
    for variant in VARIANTS:
        for name in ("gstats", "diget"):
            err = _compile(tree, name, tmp_path / f"{name}_{variant}.o", stubdir, variant)
            text = _src(f"{name}.c", tree)
            stats_lines = _if_stats_lines(text) if name == "diget" else None
            for m in re.finditer(r"^(?P<f>[^\n:]+):(?P<l>\d+):\d+: (?:warning|error):", err, re.M):
                base, no = os.path.basename(m.group("f")), int(m.group("l"))
                assert base not in ("gstats.c", "gstats.h"), m.group(0)
                assert not (base == "diget.c" and no in stats_lines), m.group(0)


# what the DLL already imports (objdump -p of the deployed 104fa84 build, md5
# 0fa2da0a), as gstats.o names them, plus libgcc's 64-bit division (static)
ALLOWED_UNDEFINED = {
    "_getenv", "_strlen", "_strcpy", "_memset", "_memcpy",
    "__imp__GetModuleHandleA@4", "__imp__GetProcAddress@8", "__imp__Sleep@4",
    "__imp__GetTickCount@0", "__imp__GetCurrentProcessId@0", "__imp__GetModuleFileNameA@12",
    "__imp__GetLocalTime@4", "__imp__OutputDebugStringA@4",
    "__imp__CreateFileA@28", "__imp__CloseHandle@4", "__imp__FlushFileBuffers@4",
    "__imp__GetLastError@0",
    "___udivdi3", "___umoddi3", "___udivmoddi4", "___divdi3", "___moddi3", "___divmoddi4",
}


def test_gstats_o_imports_nothing_the_dll_did_not(objects):
    und = subprocess.run([NM, "-u", str(objects["on"]["gstats"])], capture_output=True, text=True,
                         check=True).stdout.split()
    und = {u for u in und if u != "U"}
    assert und <= ALLOWED_UNDEFINED, sorted(und - ALLOWED_UNDEFINED)
