"""voodoo-cleanroom ICD 0.1.94 cube path, RUN on the host (fork retro3dfx-gl, branch
retro3dfx-094-cube): the driver's own texture code over the real Mesa 6.2 core.

The 0.1.93 r10 lesson was that source-text tests cannot see a store that puts
the wrong bytes in memory - only running the store can. This test runs the
whole cube path the same way: it compiles the fork's Mesa core
(main/texstore.c, image.c, convolve.c, imports.c, texformat.c, teximage.c,
texobj.c, colortab.c, hash.c, texcompress.c, texcompress_fxt1.c,
texcompress_s3tc.c) and the TRUE driver files drivers/glide/fxddtex.c,
fxcube.c, fxdd.c, fxtris.c and fxtexman.c natively, extracts fxsetup.c's
cube-kind block (fxcm_sample, FXCM_KIND, fxcmForget, fxcm_kind) verbatim, and
runs tests/native/harness/icd_cubeface_real.c over them:

  - EVERY base format (23 internal formats: RGBA/RGB in 8/4/5/1-bit and generic
    forms, L, LA, A, I, and the S3TC/FXT1 requests): the system copy of each
    cube face (the DOT3 lookups') is GL's expansion byte for byte, and each
    hidden 2D face texture (RETROGL_CUBEMAP=face, what the card samples) holds
    exactly what a 2D texture given the same call holds and decodes to GL's
    expansion within its stored format; a mip level and a sub-image too;
  - the four audit findings, each by behaviour: a NULL-specified face filled by
    sub-images reaches the lookups (DOOM 3's normalisation cube built that way
    is recognised); a deleted cube is freed - heap back to baseline - in the
    default mode and in face mode, and forgotten by the kind cache;
    fx_check_IsInHardware survives a DOT3 cube whose levels start at 1 (run in
    a child: 0.1.93 died of SIGSEGV); a cube bind that makes a draw DOT3 - or a
    face draw whose faces are already in step - raises the texture setup in
    fxCheckIsInHardware;
  - a compressed face keeps its dimensions only (never zeroed texels).

Every one of the audit checks FAILS against the pre-fix fork (78d7cc3: 0.1.94
cubeface on r10: 16 of the 210 checks), and the palette check against 6639574
(the audit fixes without the palette guard: 1 of 210) - the runs are recorded in
the commits that added the checks. Mesa 6.2's FXT1 codec is compiled from a host port
(fxt1_host_port: its 32-bit words stay 32 bits on this LP64 host, as they are
on the box); everything else is the fork's file as it is.
Skips loudly when no fork clone carries fxcube.c, no Glide headers are found,
or there is no host C compiler.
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
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_cubeface_real.c"
MESA_SOURCES = ("texstore", "image", "convolve", "imports", "texformat", "teximage", "texobj",
                "colortab", "hash", "texcompress", "texcompress_fxt1", "texcompress_s3tc")
DRIVER_SOURCES = ("fxddtex", "fxcube", "fxdd", "fxtris", "fxtexman")


def _fork():
    for c in CANDIDATES:
        if (c / "src/mesa/drivers/glide/fxcube.c").is_file():
            return c
    pytest.skip("no retro3dfx-gl clone carrying fxcube.c (ICD 0.1.94 cube branch) - "
                "the host run of the cube path did NOT run")


def _glide_include(fork):
    for d in (fork / "glide3/include", ROOT / "voodoo-cleanroom/out/sdk/include",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/out/sdk/include")):
        if (d / "glide.h").is_file():
            return d
    pytest.skip("no Glide 3 headers (fork glide3/include or voodoo-cleanroom/out/sdk/include) - "
                "the host run of the cube path did NOT run")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the host run of the cube path did NOT run")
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


def fxt1_host_port(src):
    """main/texcompress_fxt1.c for an LP64 host. Mesa 6.2's FXT1 codec uses
    `unsigned long` both as a 32-bit word (`encoded += 4` per 128-bit block) and
    as a pointer-sized integer (`unsigned long code = (unsigned long)texture`).
    On the box (ILP32 Win32, i686 mingw) both are 32 bits; on this x86_64 host
    a long is 64, so the encoder writes every block twice as long - past the
    level it was given (found by AddressSanitizer: a 16x16 FXT1 level written
    8 bytes beyond its 136-byte allocation). The port gives each use the width
    it has on the box: the pointer integers become uintptr_t, every other
    `unsigned long` a GLuint - the mapping test_icd_fxt1_codec_host.py makes
    for the same codec. Nothing else changes."""
    ptr = ((r"\(unsigned long\)cc\b", "(uintptr_t)cc", 1),
           (r"\(unsigned long\)texture\b", "(uintptr_t)texture", 1),
           (r"\bunsigned long code\b", "uintptr_t code", 5),
           (r"\(\*decode_1\[\]\) \(unsigned long,", "(*decode_1[]) (uintptr_t,", 1))
    for pat, rep, want in ptr:
        src, n = re.subn(pat, rep, src)
        assert n == want, f"FXT1 host port: {pat!r} matched {n} time(s), expected {want} - " \
                          "the codec changed; review the port"
    src, n = re.subn(r"\bunsigned long(?! long)\b", "GLuint", src)
    assert n >= 30, f"FXT1 host port: only {n} 32-bit words found"
    assert not re.search(r"\bunsigned long(?! long)\b", src)
    return "#include <stdint.h>\n" + src


def _extract(fork):
    return _extract_src((fork / "src/mesa/drivers/glide/fxsetup.c").read_text(errors="replace"))


def _extract_src(setup):
    """the cube-kind block of fxsetup.c's text `setup` (test_icd_cubeface_raster_real.py
    also extracts it from an older commit's text)"""
    block_start = setup.index("#define FXCM_KIND_ANY")
    kind = _func(setup, "fxcm_kind")
    block = setup[block_start:setup.index(kind) + len(kind)]
    for need in ("fxcm_kind_obj", "fxcm_kinds", "fxcmForget"):
        assert need in block, f"{need} must sit between the FXCM_KIND block and fxcm_kind"
    return "\n\n".join(("/* generated from the TRUE fxsetup.c - do not edit */",
                        _func(setup, "fxcm_sample"), block))


def build_and_run(fork, out, cc=None):
    """compile the fork's Mesa core + driver files and the harness in `out`; run it"""
    cc = cc or _cc()
    out.mkdir(parents=True, exist_ok=True)
    (out / "cubeface_extract.inc").write_text(_extract(fork))
    m = fork / "src/mesa"
    inc = ["-I", str(out), "-I", str(fork / "include"), "-I", str(m), "-I", str(m / "main"),
           "-I", str(m / "glapi"), "-I", str(m / "math"), "-I", str(m / "tnl"),
           "-I", str(m / "shader"), "-I", str(m / "swrast"), "-I", str(m / "drivers/glide"),
           "-I", str(_glide_include(fork))]
    flags = ["-O0", "-w", "-std=gnu99", "-fcommon", "-fno-pie", "-DFX"]
    (out / "texcompress_fxt1_host.c").write_text(
        fxt1_host_port((m / "main/texcompress_fxt1.c").read_text(errors="replace")))
    objs = []
    for d, names in (("main", MESA_SOURCES), ("drivers/glide", DRIVER_SOURCES)):
        for s in names:
            o = out / f"{s}.o"
            c = out / "texcompress_fxt1_host.c" if s == "texcompress_fxt1" else m / d / f"{s}.c"
            r = subprocess.run([cc, *flags, "-c", *inc, str(c), "-o", str(o)],
                               capture_output=True, text=True)
            assert r.returncode == 0, f"{d}/{s}.c did not build natively:\n{r.stderr[-2000:]}"
            objs.append(str(o))
    exe = out / "cubeface_real"
    r = subprocess.run([cc, *flags, *inc, str(HARNESS), *objs, "-o", str(exe), "-lm", "-no-pie",
                        "-Wl,--unresolved-symbols=ignore-all"], capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build:\n{r.stderr[-3000:]}"
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)


@pytest.fixture(scope="module")
def harness_run(tmp_path_factory):
    fork = _fork()
    return build_and_run(fork, tmp_path_factory.mktemp("cubeface_real"))


def test_every_check_of_the_host_run_passes(harness_run):
    assert harness_run.returncode == 0, harness_run.stdout[-6000:] + harness_run.stderr[-2000:]
    assert "PASSED: 0 failure(s)" in harness_run.stdout, harness_run.stdout[-6000:]


BASES = ("GL_RGBA8", "GL_RGB8", "GL_RGBA:", "GL_RGB:", "GL_RGBA4", "GL_RGB5_A1", "GL_RGB5:",
         "GL_R3_G3_B2", "GL_LUMINANCE8:", "GL_LUMINANCE:", "GL_LUMINANCE8_ALPHA8",
         "GL_LUMINANCE4_ALPHA4", "GL_ALPHA8", "GL_ALPHA:", "GL_INTENSITY8", "GL_INTENSITY:",
         "GL_COMPRESSED_RGB_S3TC_DXT1_EXT", "GL_COMPRESSED_RGB_FXT1_3DFX",
         "GL_COMPRESSED_RGBA_FXT1_3DFX")


@pytest.mark.parametrize("fmt", BASES)
def test_both_copies_of_a_face_are_right_for_every_base_format(harness_run, fmt):
    hits = [ln for ln in harness_run.stdout.splitlines() if fmt in ln]
    assert any("system copy of every face is GL's expansion" in h for h in hits), \
        f"{fmt}: the system copy check did not run\n" + "\n".join(hits)
    assert any("hidden face holds what a 2D texture of the same call holds" in h for h in hits), \
        f"{fmt}: the hidden face check did not run"
    assert all(h.startswith("ok ") for h in hits), "\n".join(hits)


@pytest.mark.parametrize("line", [
    "NULL-specified GL_RGB8 faces get zeroed storage",
    "whole-face sub-images reach the system copy",
    "normalisation cube built by NULL + sub-images is recognised",
    "the 6 NULL faces are counted",
    "glCompressedTexImage2D faces keep their dimensions only",
    "RETROGL_CUBEMAP default (skip): glDeleteTextures of a 64x64 cube frees it",
    "RETROGL_CUBEMAP=face: glDeleteTextures of a 64x64 cube frees it",
    "cube-kind cache no longer names the freed object",
    "cube object(s) freed",
    "without reading the missing level 0",
    "raises FX_NEW_TEXTURING itself",
    "a pending setup is not raised (or counted) twice",
    "the sky cube bound again with its faces in step: the face draw raises the setup itself",
    "a GL_COLOR_INDEX8 cube: 6 paletted hidden faces, the system copy dimensions only",
    "GL_COLOR_INDEX8: every hidden face holds what a 2D texture of the same call holds",
    "whose own palettes are empty",
    "a paletted cube with the shared palette off is dropped",
    "with GL_SHARED_TEXTURE_PALETTE_EXT on it is a face draw",
    "a complete sky cube alone on unit 0 is a face draw in hardware",
])
def test_each_audit_check_ran_and_passed(harness_run, line):
    hits = [ln for ln in harness_run.stdout.splitlines() if line in ln]
    assert hits, f"check not run: {line}\n{harness_run.stdout[-4000:]}"
    assert all(h.startswith("ok ") for h in hits), "\n".join(hits)
