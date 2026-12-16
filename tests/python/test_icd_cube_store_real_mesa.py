"""voodoo-cleanroom ICD 0.1.93 r10: the cube-face store, run through the REAL Mesa
6.2 texture store (fork retro3dfx-gl).

The 0.1.93 audit found that every cube face was stored with the RGBA
format's own StoreImage and the face's BASE format: a GL_RGB8 face (DOOM 3's
32x32 normalisation cube in every configuration, and its 2x2 ambient cube
under image_useNormalCompression 1) was squashed into 3/4 of each row with
the last quarter never written. The source-text tests passed throughout,
because none of them ever stored a face. This one does: it compiles the
fork's own main/texstore.c, image.c, convolve.c, imports.c, texformat.c and
teximage.c natively, extracts fxcm_store (fxddtex.c) and fxcm_sample, the
FXCM_KIND block, fxcmForget and fxcm_kind (fxsetup.c) VERBATIM from the true
source, and runs tests/native/harness/icd_cubestore_real.c over them: DOOM 3's
two cubes recognised (NORM, CONST), every colour base expanded the GL way, a
sub-image exact, a re-specified cube classified again - and the 0.1.93 call
shown WRONG on the same data, so the harness provably sees the defect.

Skips loudly when no fork clone carries fxcm_store, or there is no host C
compiler (about 1.5 s to build).
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl"))
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_cubestore_real.c"
MESA_SOURCES = ("texstore", "image", "convolve", "imports", "texformat", "teximage")


def _fork():
    for c in CANDIDATES:
        if "fxcm_store(" in (c / "src/mesa/drivers/glide/fxddtex.c").read_text(errors="replace") \
                if (c / "src/mesa/drivers/glide/fxddtex.c").is_file() else False:
            return c
    pytest.skip("no retro3dfx-gl clone whose fxddtex.c has fxcm_store (ICD 0.1.93 r10+) - "
                "the real-Mesa cube store test did NOT run")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the real-Mesa cube store test did NOT run")
    return cc


def _func(src, name):
    """the whole definition of static/plain function `name`, from its return type line"""
    m = re.search(r"(?m)^(?:static\s+)?[A-Za-z_][\w \*]*\n%s\s*\(" % re.escape(name), src)
    assert m, f"{name} not found"
    i = src.index("{", m.end())
    depth = 1
    i += 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def _extract(fork):
    glide = fork / "src/mesa/drivers/glide"
    tex = (glide / "fxddtex.c").read_text(errors="replace")
    setup = (glide / "fxsetup.c").read_text(errors="replace")
    block_start = setup.index("#define FXCM_KIND_ANY")
    kind = _func(setup, "fxcm_kind")
    block = setup[block_start:setup.index(kind) + len(kind)]
    for need in ("fxcm_kind_obj", "fxcm_kinds", "fxcmForget"):
        assert need in block, f"{need} must sit between the FXCM_KIND block and fxcm_kind"
    return "\n\n".join(("/* generated from the TRUE source - do not edit */",
                        "static unsigned long fxcm_faces, fxcm_big;",
                        _func(tex, "fxcm_store"), _func(setup, "fxcm_sample"), block))


@pytest.fixture(scope="module")
def harness_run(tmp_path_factory):
    fork, cc = _fork(), _cc()
    out = tmp_path_factory.mktemp("cubestore")
    (out / "cubestore_extract.inc").write_text(_extract(fork))
    inc = ["-I", str(out), "-I", str(fork / "include"), "-I", str(fork / "src/mesa"),
           "-I", str(fork / "src/mesa/main"), "-I", str(fork / "src/mesa/glapi"),
           "-I", str(fork / "src/mesa/math"), "-I", str(fork / "src/mesa/drivers/glide")]
    flags = ["-O0", "-w", "-std=gnu99", "-fcommon"]
    objs = []
    for s in MESA_SOURCES:
        o = out / f"{s}.o"
        r = subprocess.run([cc, *flags, "-c", *inc, str(fork / f"src/mesa/main/{s}.c"), "-o", str(o)],
                           capture_output=True, text=True)
        assert r.returncode == 0, f"Mesa {s}.c did not build natively:\n{r.stderr[-2000:]}"
        objs.append(str(o))
    exe = out / "cubestore"
    r = subprocess.run([cc, *flags, *inc, str(HARNESS), *objs, "-o", str(exe), "-lm",
                        "-Wl,--unresolved-symbols=ignore-all"], capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build:\n{r.stderr[-3000:]}"
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    return run


def test_every_check_of_the_real_store_passes(harness_run):
    assert harness_run.returncode == 0, harness_run.stdout + harness_run.stderr
    assert "PASSED: 0 failure(s)" in harness_run.stdout, harness_run.stdout


@pytest.mark.parametrize("line", [
    "normalisation cube (32x32x6 GL_RGB8): every byte the GL expansion",
    "fxcm_kind(normalisation cube) = NORM",
    "fxcm_kind(2x2 ambient cube) = CONST",
    "a re-specified cube is classified again (fxcmForget)",
    "GL_RGB8 7x5 face", "GL_LUMINANCE8 7x5 face", "GL_LUMINANCE8_ALPHA8 7x5 face",
    "GL_ALPHA8 7x5 face", "GL_INTENSITY8 7x5 face", "GL_RGBA8 7x5 face",
    "GL_RGB8 sub-image 3x2 at (2,1)",
    "the 0.1.93 store (base GL_RGB into _mesa_texstore_rgba) is wrong here",
])
def test_each_check_ran_and_passed(harness_run, line):
    hits = [ln for ln in harness_run.stdout.splitlines() if line in ln]
    assert hits, f"check not run: {line}\n{harness_run.stdout}"
    assert all(h.startswith("ok ") for h in hits), "\n".join(hits)
