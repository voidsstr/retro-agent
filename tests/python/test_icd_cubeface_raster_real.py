"""voodoo-cleanroom ICD 0.1.94 review (fork retro3dfx-gl, branch retro3dfx-094): the
RETROGL_CUBEMAP=face binner draws its triangles under the TRIANGLES' raster state,
RUN on the host with the driver's own code.

The final review of the 0.1.94 integration found the auditfix group's per-raster-
primitive state (fxtris.c fxRasterPrimitive -> fxsetup.c fxSetupCull: culling for
GL_TRIANGLES only; fxSetupZBias: no depth bias for points and lines) and the cube
track's face binner (which holds a draw's triangles and draws them later) in
conflict: Mesa batches consecutive glBegin/glEnd pairs - and display lists - into
one vertex buffer with several primitives, so a face draw whose buffer went on
from triangles to points or lines drew EVERY binned triangle at the render finish
with culling off and no depth bias (back faces drawn, a constant polygon offset
lost), and under GL_EQUAL the split pieces after the line lost their
FXCF_SPLIT_BIAS (the relax stayed "on" while the bias under it changed). The
integration note called the interaction sound; no test drew through it.

This test compiles the fork's Mesa core and tnl/t_vb_render.c (Mesa's own render
tables) with the TRUE drivers/glide fxddtex.c, fxcube.c, fxdd.c, fxtris.c and
fxtexman.c (the recipe of test_icd_cubeface_real_driver.py), extracts fxsetup.c's
fxSetupZBias and fxSetupCull verbatim, and runs
tests/native/harness/icd_cubeface_raster_real.c: whole vertex buffers through
Render.Start / the render tables / Render.Finish, the chip's cull mode, depth bias
and depth function recorded at every draw. It builds the same harness over the
integration as reviewed (fork 43b2e84: every driver file it compiles, every glide header and
fxsetup.c's functions from that commit - one self-consistent driver, so a later
change to fxdrv.h's structures cannot make the comparison lie) and requires the
defect checks to FAIL there - so the harness provably sees the defect - and every
other check to pass on both.

[0.1.96] A split piece's depth state (harness cases I-O): a piece's depth comes
from new vertices and may miss, by a few steps, the depth an earlier pass of the
same surface stored. 0.1.94/0.1.95 relaxed a piece (LEQUAL FXCF_SPLIT_BIAS nearer)
only under GL_EQUAL without depth writes, so DOOM 3's post-process glass - its
reflection drawn GL_LEQUAL WITH depth writes right after its "makealpha" stage
wrote the same depth - lost the reflection of its split triangles (demo1 frame
1700 on .124; the replay of that frame's dumped draws through the true binner
with the makealpha pass in front of each, voodoo-cleanroom/vcr-kmd/evidence/
perf_1217/d3ref/replay_cube.py --prior, lost 275 of the 3247 pixels of that
layer). Now a piece is relaxed under GL_EQUAL and GL_LEQUAL with depth writes
off, and a GL_LEQUAL draw that writes depth first draws each split triangle
whole, depth only. The harness records each draw's depth and colour writes too,
and this test builds it a third time, over 0.1.95 (fork d966fc8), where the
checks of that change must FAIL and every other check pass.

Skips loudly when no fork clone carries fxcube.c, no Glide headers are found, or
there is no host C compiler; the 43b2e84 and d966fc8 halves skip loudly on their
own when the clone's history lacks that commit.
"""
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_icd_cubeface_real_driver as recipe  # noqa: E402  (the cube harness's build recipe)

ROOT = HERE.parents[1]
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_cubeface_raster_real.c"
GLIDE = "src/mesa/drivers/glide"
# fork retro3dfx-094 as integrated, before the final review's fixes (built be8b587e)
PRE_REVIEW = "43b2e84ea44650e14a3c54584c221da3e3ef5a91"
# ICD 0.1.95 as released, before the split pieces' GL_LEQUAL depth rule
PRE_LEQUAL = "d966fc8"
DRIVER_FILES = tuple(f"{s}.c" for s in recipe.DRIVER_SOURCES) + ("fxsetup.c",)

# fail on 43b2e84, pass on the fixed fork
DEFECT_CHECKS = (
    "triangles then GL_LINES: the bins drawn culled (1) at the offset's bias (-600)",
    "triangles then GL_LINES: one early bin flush counted (fxcf_early)",
    "triangles then GL_POINTS: the bins drawn culled (1) at the offset's bias (-600)",
    "order-free, three bins then GL_LINES: every bin drawn culled (1) at the bias (-600)",
    "GL_EQUAL split pieces around a line: every run LEQUAL (3) at the bias -600 - FXCF_SPLIT_BIAS, culled",
    "GL_EQUAL around a line: one early flush counted",
    "no offset, triangles then GL_LINES: the bins drawn back-face culled (1)",
)
# pass on both
UNCHANGED_CHECKS = (
    "setup: a face draw on the binner, the offset taken by the chip's bias",
    "control: lines then triangles - the bins drawn culled (1) at the offset's bias (-600)",
    "control: a buffer ending with triangles flushes nothing early",
    "triangles then GL_LINES: after the draw the chip holds the bias and cull mode the driver cached",
    "the next buffer, triangles only (DOOM 3's shape): culled at the bias, nothing flushed early",
    "GL_EQUAL: the depth function and the bias are restored after the draw",
    "GL_EQUAL, no offset: every split run LEQUAL at -FXCF_SPLIT_BIAS, culled",
)
# [0.1.96] fail on d966fc8 (0.1.95), pass on the fixed fork
LEQUAL_CHECKS = (
    "GL_LEQUAL with depth writes: the split triangle drawn whole first, depth only - colour "
    "writes off, LEQUAL, depth writes on, the offset's bias (-600), culled",
    "GL_LEQUAL with depth writes: its two pieces after it, LEQUAL at the bias -600 - FXCF_SPLIT_BIAS with "
    "depth writes off",
    "GL_LEQUAL with depth writes under a blend: each split triangle's depth-only pass right "
    "before its own pieces",
    "GL_LEQUAL without depth writes: every split run LEQUAL at the bias -600 - FXCF_SPLIT_BIAS, no "
    "depth-only pass",
    "GL_EQUAL with depth writes: every split run LEQUAL at the bias -600 - FXCF_SPLIT_BIAS with depth "
    "writes off, no depth-only pass",
)
# [0.1.96] pass on d966fc8 and on the fixed fork
LEQUAL_UNCHANGED = (
    "GL_LEQUAL with depth writes: the one-face triangle (the first bin) at the draw's own "
    "LEQUAL, depth writes and bias",
    "GL_LEQUAL with depth writes: after the draw the chip holds the draw's own depth "
    "function, depth writes, colour writes and bias",
    "GL_LEQUAL with depth writes under a blend: after the draw the colour writes are the "
    "draw's own (RGB on, alpha off)",
    "GL_LEQUAL with depth writes and the alpha test: the split pieces keep the exact test, "
    "no depth-only pass",
    "GL_EQUAL with depth writes: the depth function, depth writes and bias restored after the "
    "draw",
    "GL_LESS with depth writes: the split pieces keep the exact test, no depth-only pass",
)


def _raster_extract(setup_src):
    return "\n\n".join(("/* generated from fxsetup.c - do not edit */",
                        recipe._func(setup_src, "fxSetupZBias"),
                        recipe._func(setup_src, "fxSetupCull"),
                        recipe._func(setup_src, "fxSetupDepthTest"),
                        recipe._func(setup_src, "fxSetupColorMask"))) + "\n"


def _flags_and_inc(fork, extra):
    m = fork / "src/mesa"
    inc = ["-I", str(extra), "-I", str(fork / "include"), "-I", str(m), "-I", str(m / "main"),
           "-I", str(m / "glapi"), "-I", str(m / "math"), "-I", str(m / "tnl"),
           "-I", str(m / "shader"), "-I", str(m / "swrast"), "-I", str(m / "drivers/glide"),
           "-I", str(recipe._glide_include(fork))]
    return ["-O0", "-w", "-std=gnu99", "-fcommon", "-fno-pie", "-DFX"], inc


def _cc_obj(cc, flags, inc, src, obj):
    r = subprocess.run([cc, *flags, "-c", *inc, str(src), "-o", str(obj)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"{src} did not build natively:\n{r.stderr[-2000:]}"
    return str(obj)


def _common_objects(fork, cc, out):
    """the Mesa core and tnl/t_vb_render.c (no driver header in them) - built once
    for both runs"""
    m = fork / "src/mesa"
    flags, inc = _flags_and_inc(fork, out)
    (out / "texcompress_fxt1_host.c").write_text(
        recipe.fxt1_host_port((m / "main/texcompress_fxt1.c").read_text(errors="replace")))
    objs = []
    for s in recipe.MESA_SOURCES:
        c = out / "texcompress_fxt1_host.c" if s == "texcompress_fxt1" else m / "main" / f"{s}.c"
        objs.append(_cc_obj(cc, flags, inc, c, out / f"{s}.o"))
    objs.append(_cc_obj(cc, flags, inc, m / "tnl/t_vb_render.c", out / "t_vb_render.o"))
    return objs


def _run(fork, cc, common, out, srcdir):
    """build the driver files from srcdir (its own headers first on the include
    path, for the harness too), the extracts from srcdir's fxsetup.c, the harness;
    run it"""
    out.mkdir(parents=True, exist_ok=True)
    (out / "cubeface_extract.inc").write_text(recipe._extract_src(
        (srcdir / "fxsetup.c").read_text(errors="replace")))
    (out / "raster_extract.inc").write_text(_raster_extract(
        (srcdir / "fxsetup.c").read_text(errors="replace")))
    flags, inc = _flags_and_inc(fork, out)
    inc = ["-I", str(srcdir)] + inc
    objs = list(common)
    for s in recipe.DRIVER_SOURCES:
        objs.append(_cc_obj(cc, flags, inc, srcdir / f"{s}.c", out / f"{s}.o"))
    exe = out / "cubeface_raster"
    r = subprocess.run([cc, *flags, *inc, str(HARNESS), *objs, "-o", str(exe), "-lm", "-no-pie",
                        "-Wl,--unresolved-symbols=ignore-all"], capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build:\n{r.stderr[-3000:]}"
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)


def _run_at(fork, cc, common, out, commit, before_fix):
    """the harness over every driver file and glide header of `commit`; None when
    the clone's history lacks it. `before_fix(shows)` asserts the commit is from
    before the fix the run is there to see."""
    pdir = out / "src"
    pdir.mkdir(parents=True)
    ls = subprocess.run(["git", "-C", str(fork), "ls-tree", "--name-only", f"{commit}:{GLIDE}"],
                        capture_output=True, text=True)
    if ls.returncode:
        return None
    names = [n for n in ls.stdout.split() if n.endswith(".h")] + list(DRIVER_FILES)
    shows = {n: subprocess.run(["git", "-C", str(fork), "show", f"{commit}:{GLIDE}/{n}"],
                               capture_output=True) for n in names}
    if not all(sh.returncode == 0 for sh in shows.values()):
        return None
    for n, sh in shows.items():
        (pdir / n).write_bytes(sh.stdout)
    before_fix(shows)
    return _run(fork, cc, common, out / "run", pdir)


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    fork, cc = recipe._fork(), recipe._cc()
    out = tmp_path_factory.mktemp("cubeface_raster")
    common = _common_objects(fork, cc, out)
    new = _run(fork, cc, common, out / "new", fork / GLIDE)

    def pre_review(shows):
        assert b"fxcfLeaveTriangles" not in shows["fxtris.c"].stdout, "43b2e84 is BEFORE the fix"

    def pre_lequal(shows):
        assert b"fxcf_prime" not in shows["fxcube.h"].stdout, "d966fc8 is BEFORE the fix"

    pre = _run_at(fork, cc, common, out / "pre", PRE_REVIEW, pre_review)
    pre095 = _run_at(fork, cc, common, out / "pre095", PRE_LEQUAL, pre_lequal)
    return new, pre, pre095


def test_every_check_passes_on_the_fixed_fork(runs):
    new, _, _ = runs
    assert new.returncode == 0, new.stdout[-6000:] + new.stderr[-2000:]
    assert "PASSED: 0 failure(s)" in new.stdout, new.stdout[-6000:]


@pytest.mark.parametrize("line", DEFECT_CHECKS + UNCHANGED_CHECKS + LEQUAL_CHECKS
                         + LEQUAL_UNCHANGED)
def test_each_check_ran_and_passed(runs, line):
    new, _, _ = runs
    hits = [ln for ln in new.stdout.splitlines() if line in ln]
    assert hits, f"check not run: {line}\n{new.stdout[-4000:]}"
    assert all(h.startswith("ok ") for h in hits), "\n".join(hits)


@pytest.mark.parametrize("line", DEFECT_CHECKS)
def test_the_integration_as_reviewed_fails_each_defect_check(runs, line):
    _, pre, _ = runs
    if pre is None:
        pytest.skip(f"the fork clone has no {PRE_REVIEW[:7]} - the run over the integration as "
                    "reviewed did NOT happen")
    hits = [ln for ln in pre.stdout.splitlines() if line in ln]
    assert hits, f"check not run on 43b2e84: {line}\n{pre.stdout[-4000:]}"
    assert all(h.startswith("FAIL ") for h in hits), \
        "the harness must see the defect on 43b2e84:\n" + "\n".join(hits)


@pytest.mark.parametrize("line", UNCHANGED_CHECKS)
def test_the_integration_as_reviewed_passes_everything_else(runs, line):
    _, pre, _ = runs
    if pre is None:
        pytest.skip(f"the fork clone has no {PRE_REVIEW[:7]} - the run over the integration as "
                    "reviewed did NOT happen")
    hits = [ln for ln in pre.stdout.splitlines() if line in ln]
    assert hits and all(h.startswith("ok ") for h in hits), "\n".join(hits) or pre.stdout[-4000:]


@pytest.mark.parametrize("line", LEQUAL_CHECKS)
def test_0_1_95_fails_each_lequal_check(runs, line):
    """[0.1.96] the harness sees the defect: 0.1.95 drew a split piece at the exact
    GL_LEQUAL (and GL_EQUAL with depth writes), with no depth-only pass"""
    _, _, pre095 = runs
    if pre095 is None:
        pytest.skip(f"the fork clone has no {PRE_LEQUAL} - the run over 0.1.95 did NOT happen")
    hits = [ln for ln in pre095.stdout.splitlines() if line in ln]
    assert hits, f"check not run on {PRE_LEQUAL}: {line}\n{pre095.stdout[-4000:]}"
    assert all(h.startswith("FAIL ") for h in hits), \
        f"the harness must see the defect on {PRE_LEQUAL}:\n" + "\n".join(hits)


@pytest.mark.parametrize("line", DEFECT_CHECKS + UNCHANGED_CHECKS + LEQUAL_UNCHANGED)
def test_0_1_95_passes_everything_else(runs, line):
    _, _, pre095 = runs
    if pre095 is None:
        pytest.skip(f"the fork clone has no {PRE_LEQUAL} - the run over 0.1.95 did NOT happen")
    hits = [ln for ln in pre095.stdout.splitlines() if line in ln]
    assert hits and all(h.startswith("ok ") for h in hits), "\n".join(hits) or pre095.stdout[-4000:]
