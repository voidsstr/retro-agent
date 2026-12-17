"""h5 Glide PARTIALROW-TEXBYTES (fork voidsstr/retro3dfx-glide, branch retro3dfx-asm-104fa84,
merged into the 094g integration retro3dfx-094g; 094g final review 2026-12-16; clean-room lane,
NOT run on silicon - it changes a statistic, not a packet).

grTexDownloadMipMapLevelPartialRowExt (glide3/src/gtexdl.c) counted what it downloaded as
`(max_s-min_s) * (max_t - t + 1) * 4` after converting min_s to BYTES and setting max_s in
DWORDS: a row starting past about a quarter of its level added a NEGATIVE amount to the FxU32
gc->stats.texBytes. Our ICD sends every sub-rectangle narrower than its level this way, a row a
call (fxtexman.c fxTMReloadSubRect, ICD 0.1.74+: Quake II's dynamic lightmaps), and the overlay
(FX_GLIDE_OSD=full, gosd.c) shows texBytes per frame through gosd_delta32, which reads a counter
that went backwards as a grResetTriStats - so round 2's Quake II panel would have read hundreds
of KB, then ~135,000 KB a frame, for 4. Upstream code (koolsmoky 2007), in 104fa84 too.

The fix counts the dwords handed to the download routine, `max_s * (max_t - t + 1) * 4`, as
grTexDownloadMipmapLevelPartial does. This test runs the function's "Do the download" block
EXTRACTED VERBATIM from the true gtexdl.c (the fork clone's working tree when it carries the
fix, else the fix commit read from a clone's object store) and the same block of the commit
before it (b11235b, the asm tip the integration merged first), side by side, in
tests/native/harness/h5_partialrow_texbytes.c: the fixed counter adds exactly 4 x the dwords
sent on every row of every level, the old block sends exactly the same packets (only the
counter differs), the old counter is shown wrong (the review's witness: a 16-texel 16 bpp row
at s0=48 added -352), and through the overlay's own gosd_stats_frame the fixed counter reads
TEX 4 KB a frame where the old one read garbage. Skips loudly without a clone that has the
commits, or without a host C compiler.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide"))
HARNESS = ROOT / "tests" / "native" / "harness" / "h5_partialrow_texbytes.c"
GOSD_PIN = ROOT / "tests" / "native" / "gosd_pin.h"
SRC = "glide3x/h5/glide3/src"
GTEXDL = f"{SRC}/gtexdl.c"
PRH = f"{SRC}/h5partialrow.h"
GOSD = f"{SRC}/gosd.h"
# retro3dfx-asm-104fa84: the fix, and the commit before it (merged into retro3dfx-094g first)
FIX = "57fed0aee060da4f32ffa3c4e14b3fddae106c04"
OLD = "b11235b"
FIXED_LINE = "gc->stats.texBytes += max_s * (max_t - t + 1) * 4;"
OLD_LINE = "gc->stats.texBytes += (max_s-min_s) * (max_t - t + 1) * 4;"
ENTRY = "GR_EXT_ENTRY(grTexDownloadMipMapLevelPartialRowExt"
GIT = shutil.which("git")


def _clones():
    for c in CANDIDATES:
        if (c / ".git").exists():
            yield c


def _show(commit, rel):
    if GIT is None:
        return None
    for c in _clones():
        r = subprocess.run([GIT, "-C", str(c), "show", f"{commit}:{rel}"], capture_output=True)
        if r.returncode == 0:
            return r.stdout.decode("latin-1")
    return None


def _function(src):
    """grTexDownloadMipMapLevelPartialRowExt's whole text: its entry to the next GR_ entry"""
    assert ENTRY in src, "grTexDownloadMipMapLevelPartialRowExt is not in gtexdl.c"
    fn = src.split(ENTRY, 1)[1]
    return fn.split("\nGR_", 1)[0]


def _block(src):
    """the function's `/* Do the download */ { ... }` block, verbatim (brace-matched)"""
    fn = _function(src)
    assert fn.count("/* Do the download */") == 1, "one download block in the function"
    i = fn.index("{", fn.index("/* Do the download */"))
    depth, j = 0, i
    while True:
        depth += {"{": 1, "}": -1}.get(fn[j], 0)
        j += 1
        if depth == 0:
            return fn[i:j]


def _sources():
    """(fixed gtexdl.c, its h5partialrow.h, where from) - the fork clone's working tree when it
    carries the fix, else the fix commit from a clone's object store"""
    for c in _clones():
        p = c / GTEXDL
        if p.is_file():
            text = p.read_text(encoding="latin-1")
            if ENTRY in text and FIXED_LINE in _function(text):
                return text, (c / PRH).read_text(encoding="latin-1"), f"working tree {c}"
    fixed, prh = _show(FIX, GTEXDL), _show(FIX, PRH)
    if fixed is None or prh is None:
        pytest.skip(f"no retro3dfx-glide clone carries the PARTIALROW-TEXBYTES fix ({FIX[:7]}) in its "
                    "working tree or object store - the counter was NOT checked")
    return fixed, prh, f"commit {FIX[:7]}"


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the partial-row counter was NOT checked")
    return cc


@pytest.fixture(scope="module")
def harness_run(tmp_path_factory):
    fixed, prh, origin = _sources()
    old = _show(OLD, GTEXDL)
    if old is None:
        pytest.skip(f"no clone has {OLD} - the old counter could not be run beside the fix: NOT checked")
    cc = _cc()
    out = tmp_path_factory.mktemp("texbytes")
    (out / "texbytes_new.inc").write_text("/* generated from the TRUE source (%s) - do not edit */\n%s\n"
                                          % (origin, _block(fixed)), encoding="latin-1")
    (out / "texbytes_old.inc").write_text("/* generated from %s - do not edit */\n%s\n" % (OLD, _block(old)),
                                          encoding="latin-1")
    (out / "h5partialrow.h").write_text(prh, encoding="latin-1")
    gosd = next((c / GOSD for c in _clones() if (c / GOSD).is_file()), GOSD_PIN)
    exe = out / "texbytes"
    r = subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wno-unused-label", "-I", str(out),
                        f'-DPR_HEADER="{out / "h5partialrow.h"}"', f'-DOSD_HEADER="{gosd}"',
                        str(HARNESS), "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build:\n{r.stderr[-3000:]}"
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600)
    return run, fixed, old


def test_the_prologue_the_harness_replicates_is_the_sources():
    """the harness replicates the lines before the block: `int max_t = t;` and `max_s++;`"""
    fixed, _, _ = _sources()
    fn = _function(fixed)
    pos = fn.index("int max_t = t;")
    assert fn.index("// We increment this\n  max_s++;", pos) < fn.index("/* Do the download */")
    assert "max_s" not in fn[fn.index("max_s++;") + 8:fn.index("/* Do the download */")]


MARK = "/* [retro3dfx PARTIALROW-TEXBYTES]"


def test_the_fix_is_that_line_and_its_comment_only():
    """the function's only texBytes line is the fixed one; with its marked comment taken out
    and the old line put back, the function is the commit before's, byte for byte - the
    download itself cannot have changed"""
    fixed, _, _ = _sources()
    fn = _function(fixed)
    assert re.findall(r"gc->stats\.texBytes \+=[^\n]*", fn) == [FIXED_LINE]
    old = _show(OLD, GTEXDL)
    if old is None:
        pytest.skip(f"no clone has {OLD} - NOT compared")
    assert re.findall(r"gc->stats\.texBytes \+=[^\n]*", _function(old)) == [OLD_LINE]
    assert fn.count(MARK) == 1
    i = fn.index(MARK)
    start = fn.rindex("\n", 0, i) + 1                       # the comment's whole lines
    end = fn.index("*/", i) + 2
    end = fn.index("\n", end) + 1
    assert fn[start:i].strip() == "" and fn[fn.index("*/", i) + 2:end].strip() == ""
    back = (fn[:start] + fn[end:]).replace(FIXED_LINE, OLD_LINE)
    assert back == _function(old)
    # and the rest of gtexdl.c is the commit before's
    whole = fixed.replace(fn, back)
    assert whole == old


def test_every_check_passes(harness_run):
    run, _, _ = harness_run
    assert run.returncode == 0, run.stdout[-4000:] + run.stderr
    assert run.stdout.rstrip().splitlines()[-1] == "PASSED: 0 failure(s)", run.stdout[-2000:]


@pytest.mark.parametrize("line", [
    "ok: the fixed counter adds 4 x the dwords sent on all ",
    "ok: the old block hands the download routine the same routine, address, dwords, rows and data",
    "witness 16 bpp: a 16-texel row at s0=48: fixed +32,",
    "witness 32 bpp: a 16-texel row at s0=48: fixed +64,",
    "ok: fixed counter through the overlay: ",
])
def test_each_check_ran(harness_run, line):
    run, _, _ = harness_run
    assert any(line in ln for ln in run.stdout.splitlines()), f"not run: {line}\n{run.stdout[-3000:]}"


def test_the_old_counter_is_shown_wrong(harness_run):
    """the check bites: the commit before the fix miscounts - the review's witness exactly, rows
    counted negative, and the overlay's TEX line reads garbage through gosd_delta32"""
    run, _, _ = harness_run
    out = run.stdout
    assert "witness 16 bpp: a 16-texel row at s0=48: fixed +32, old -352 (as FxU32 4294966944)" in out, out
    assert "witness 32 bpp: a 16-texel row at s0=48: fixed +64, old -704 (as FxU32 4294966592)" in out, out
    m = re.search(r"report: the old counter is wrong on (\d+) of (\d+) rows, negative on (\d+)", out)
    assert m and int(m.group(1)) > 0 and int(m.group(3)) > 0, out
    m = re.search(r"report: old counter through the overlay: (\d+) window\(s\), TEX KB a frame "
                  r"(\d+) (\d+) (\d+) (\d+) \.\.\., (\d+) window\(s\) not 4", out)
    assert m, out
    assert int(m.group(6)) == int(m.group(1)) > 50, "every window of the old counter is wrong"
    assert all(int(m.group(i)) != 4 for i in range(2, 6)), m.group(0)
