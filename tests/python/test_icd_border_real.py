"""voodoo-cleanroom ICD 0.1.109 (candidate, fork retro3dfx-gl branch retro3dfx-0109-border):
a BORDERED texture image keeps its interior instead of being refused - RUN on the host.

Found by the NV10 / DOOM 3 stage 2 work (voodoo-cleanroom/docs/remaining-work.md, "bordered
texture"): fxddtex.c fxIsTexSupported returned GL_FALSE for any image with Border > 0, so
fxDDTexImage2D (and fxDDTexImage1D, which calls it) did _mesa_problem and returned - the level
kept no texels and no format, and a draw with it lost its texture. Glide has no border texels.
0.1.109 does what Mesa's later drivers without hardware borders do (Gallium's st_TexImage
strip_texture_border, core Mesa's Const.StripTextureBorder): fxStripTexBorder re-points the
unpack state at the first interior texel and re-initialises the level as an unbordered level
of the interior size, before anything else looks at it.

This test exports the fork's tree at the candidate PIN and at its parent BASE (the 0.1.108
integration) from the clone's object store (its checkout, index and refs are never touched),
compiles Mesa 6.2's texture core and the TRUE drivers/glide fxddtex.c, fxcube.c, fxdd.c,
fxtris.c, fxtexman.c natively, and runs tests/native/harness/icd_border_real.c over each:

  - PIN: every case (a 2D RGBA image, one inside a wider client row (GL_UNPACK_ROW_LENGTH),
    a 64x1 interior the 8:1 aspect rescale widens, a GL_LUMINANCE source at alignment 1, a 1D
    image) is stored, formatted, with Border 0 and the interior's size, its texels the
    interior's exactly, and the level byte for byte what an UNBORDERED upload of the interior
    makes (fields, Glide format, scale, texels); the caller's unpack state is untouched;
  - BASE (the old value): the same calls leave the level with no texels and no format, Border
    still 1 and the bordered width - the bug.
  - mutants of PIN must FAIL: the strip removed (the old refusal), SkipRows not advanced, the
    level's fields not re-initialised, and a 1D image stripped vertically too.

Skips LOUDLY when no fork clone holds the commits, or there is no host C compiler.
NOT RUN ON SILICON: the stored level is the driver's; what the card samples is the box's
question.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
from test_icd_cubeface_real_driver import fxt1_host_port  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CLONES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl", fss.MAIN_CR / "build/retro3dfx-gl")
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_border_real.c"

PIN = "b27a0b492a3c0f8fa4ea8eb7b0473465bbbd4ab8"   # retro3dfx-0109-border: fxStripTexBorder
BASE = "15a6742d316f4e704d1d498f260a1e7c0ed22c19"   # retro3dfx-0108-int: ICD 0.1.108-int
EXPORT_PATHS = ("src/mesa", "include", "glide3/include")
MESA_SOURCES = ("texstore", "image", "convolve", "imports", "texformat", "teximage", "texobj",
                "colortab", "hash", "texcompress", "texcompress_fxt1", "texcompress_s3tc")
DRIVER_SOURCES = ("fxddtex", "fxcube", "fxdd", "fxtris", "fxtexman")
CASES = ("2d_rgba_10x10", "2d_rgba_18x10_rowlen24", "2d_rgba_66x3_rescaled",
         "2d_lum_10x6_align1", "1d_rgba_34")
# the interior each case's bordered image has (border 1; a 1D image has no vertical border)
INTERIOR = {"2d_rgba_10x10": (8, 8), "2d_rgba_18x10_rowlen24": (16, 8),
            "2d_rgba_66x3_rescaled": (64, 1), "2d_lum_10x6_align1": (8, 4), "1d_rgba_34": (32, 1)}
BORDERED = {"2d_rgba_10x10": (10, 10), "2d_rgba_18x10_rowlen24": (18, 10),
            "2d_rgba_66x3_rescaled": (66, 3), "2d_lum_10x6_align1": (10, 6), "1d_rgba_34": (34, 1)}


def clone():
    for c in CLONES:
        if (c / ".git").exists() and all(fss.has_ref(c, r) for r in (PIN, BASE)):
            return c
    pytest.skip("no retro3dfx-gl clone holds %s (retro3dfx-0109-border) and %s - the host run "
                "of the bordered-texture fix did NOT run" % (PIN[:7], BASE[:7]))


def cc():
    c = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not c:
        pytest.skip("no host C compiler - the host run of the bordered-texture fix did NOT run")
    return c


def build_and_run(tree, out, mutate=None):
    """compile `tree`'s Mesa texture core + driver files and the harness in `out`; run it.
    `mutate(text) -> text` rewrites fxddtex.c first (a mutant)."""
    out.mkdir(parents=True, exist_ok=True)
    m = tree / "src/mesa"
    inc = ["-I", str(out), "-I", str(tree / "include"), "-I", str(m), "-I", str(m / "main"),
           "-I", str(m / "glapi"), "-I", str(m / "math"), "-I", str(m / "tnl"),
           "-I", str(m / "shader"), "-I", str(m / "swrast"), "-I", str(m / "drivers/glide"),
           "-I", str(tree / "glide3/include")]
    flags = ["-O0", "-w", "-std=gnu99", "-fcommon", "-fno-pie", "-DFX"]
    (out / "texcompress_fxt1_host.c").write_text(
        fxt1_host_port((m / "main/texcompress_fxt1.c").read_text(errors="replace")))
    if mutate:
        src = (m / "drivers/glide/fxddtex.c").read_text(errors="replace")
        (out / "fxddtex_mut.c").write_text(mutate(src))
    objs = []
    for d, names in (("main", MESA_SOURCES), ("drivers/glide", DRIVER_SOURCES)):
        for s in names:
            o = out / f"{s}.o"
            if s == "texcompress_fxt1":
                c = out / "texcompress_fxt1_host.c"
            elif s == "fxddtex" and mutate:
                c = out / "fxddtex_mut.c"
            else:
                c = m / d / f"{s}.c"
            r = subprocess.run([cc(), *flags, "-c", *inc, str(c), "-o", str(o)],
                               capture_output=True, text=True)
            assert r.returncode == 0, f"{d}/{s}.c did not build natively:\n{r.stderr[-2000:]}"
            objs.append(str(o))
    exe = out / "border_real"
    r = subprocess.run([cc(), *flags, *inc, str(HARNESS), *objs, "-o", str(exe), "-lm", "-no-pie",
                        "-Wl,--unresolved-symbols=ignore-all"], capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build:\n{r.stderr[-3000:]}"
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)


def facts(run):
    got = {}
    for ln in run.stdout.splitlines():
        if ln.startswith("fact "):
            parts = ln.split()
            got[parts[1]] = {k: int(v) for k, v in (p.split("=") for p in parts[2:])}
    return got


@pytest.fixture(scope="module")
def trees(tmp_path_factory):
    c = clone()
    base = tmp_path_factory.mktemp("border_trees")
    return {ref: fss.export_tree(c, ref, base / ref[:12], EXPORT_PATHS) for ref in (PIN, BASE)}


@pytest.fixture(scope="module")
def pin_run(trees, tmp_path_factory):
    return build_and_run(trees[PIN], tmp_path_factory.mktemp("border_pin"))


@pytest.fixture(scope="module")
def base_run(trees, tmp_path_factory):
    return build_and_run(trees[BASE], tmp_path_factory.mktemp("border_base"))


def test_pin_harness_passes(pin_run):
    assert pin_run.returncode == 0, pin_run.stdout[-4000:] + pin_run.stderr[-2000:]
    assert "PASSED: 0 failure(s)" in pin_run.stdout


@pytest.mark.parametrize("case", CASES)
def test_a_bordered_image_keeps_its_interior(pin_run, case):
    f = facts(pin_run).get(case)
    assert f, f"case {case} did not run:\n{pin_run.stdout[-3000:]}"
    iw, ih = INTERIOR[case]
    assert f["stored"] == 1 and f["formatted"] == 1, f
    assert f["border"] == 0 and (f["width"], f["height"]) == (iw, ih), f
    assert (f["width2"], f["height2"]) == (iw, ih), f
    assert f["interior_bad"] == 0, f
    assert f["same_as_unbordered"] == 1, f


def test_the_rescaled_case_really_rescales(pin_run):
    # 64x1 is past Glide's 8:1 aspect limit: the stored level is 64x8 (adjust2DRatio ran on
    # the re-pointed unpack state, and still matches an unbordered upload of the interior)
    f = facts(pin_run)["2d_rgba_66x3_rescaled"]
    assert (f["mml_w"], f["mml_h"]) == (64, 8) and f["same_as_unbordered"] == 1, f


@pytest.mark.parametrize("case", CASES)
def test_the_old_driver_refused_it(base_run, case):
    """the old value: 15a6742 leaves a bordered level without texels or a format"""
    f = facts(base_run).get(case)
    assert f, f"case {case} did not run on the base:\n{base_run.stdout[-3000:]}"
    assert f["stored"] == 0 and f["formatted"] == 0, f
    assert f["border"] == 1 and (f["width"], f["height"]) == BORDERED[case], f
    assert f["interior_bad"] == -1 and f["same_as_unbordered"] == 0, f
    # an unbordered upload worked on the old tree too (the harness's self-checks)
    assert "PASSED: 0 failure(s)" in base_run.stdout


def _m_nostrip(s):
    s, n = re.subn(r"if \(border > 0 && \(target == GL_TEXTURE_1D \|\| target == GL_TEXTURE_2D\)\)",
                   "if (0)", s)
    assert n == 1
    return s


def _m_norows(s):
    s, n = re.subn(r"own->SkipRows \+= b;", ";", s)
    assert n == 1
    return s


def _m_noreinit(s):
    s, n = re.subn(r"_mesa_init_teximage_fields\(ctx, target, texImage, \*width, \*height, 1, 0, "
                   r"internalFormat\);", "texImage->Border = 0;", s)
    assert n == 1
    return s


def _m_1d_vertical(s):
    s, n = re.subn(r"if \(target != GL_TEXTURE_1D\) \{", "if (1) {", s)
    assert n == 1
    return s


@pytest.mark.parametrize("name,mutate", [("nostrip", _m_nostrip), ("norows", _m_norows),
                                         ("noreinit", _m_noreinit),
                                         ("1d_vertical", _m_1d_vertical)])
def test_mutants_fail(trees, tmp_path_factory, name, mutate):
    run = build_and_run(trees[PIN], tmp_path_factory.mktemp(f"border_mut_{name}"), mutate)
    got = facts(run)
    good = all(
        run.returncode == 0 and c in got and got[c]["stored"] == 1 and got[c]["border"] == 0
        and (got[c]["width"], got[c]["height"]) == INTERIOR[c] and got[c]["interior_bad"] == 0
        and got[c]["same_as_unbordered"] == 1 for c in CASES)
    assert not good, f"mutant {name} passed every case - the test would not catch it:\n" \
                     f"{run.stdout[-3000:]}"
