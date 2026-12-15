"""ICD 0.1.87 RETROGL_STRIPS (voodoo-cleanroom MesaFX, fork retro3dfx-gl):
the fork's sources against this repo's tests.

- voodoo-cleanroom/icd-src/fxstrips.h is a byte-identical copy of the fork's
  src/mesa/drivers/glide/fxstrips.h; tests/native/test_icd_strips.c compiles
  the copy, so the two must not drift.
- OFF MEANS OFF: the default renderer fx_render_triangles_elts_batched is the
  0.1.86 text, fxDDInitTriFuncs installs it as before and replaces it with
  fxStripsRenderTriangles only when fxStripsInit() says so, at the first
  context; the variable is read once, in fxStripsInit.
- The glue runs: tests/native/harness/icd_strips_glue.c is compiled with the
  fork's REAL fxstrips.c against the fork's Mesa and Glide headers (-DFX) and
  a recording grDrawVertexArray, and run with RETROGL_STRIPS=1, 2, unset, "0",
  "3" and "yes".

The fork is a gitignored clone under voodoo-cleanroom/build/; on a checkout
without it - or with a clone older than 0.1.87 - this SKIPS, loudly: it cannot
check what is not there."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FORK = ROOT / "voodoo-cleanroom" / "build" / "retro3dfx-gl"
GLIDE = FORK / "src" / "mesa" / "drivers" / "glide"
VENDORED = ROOT / "voodoo-cleanroom" / "icd-src" / "fxstrips.h"
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_strips_glue.c"

# fxtris.c fx_render_triangles_elts_batched as of ICD 0.1.86 (fork 64f9764) -
# the renderer RETROGL_STRIPS unset keeps, which 0.1.87 must not touch
BATCHED_0186 = """
static void fx_render_triangles_elts_batched( GLcontext *ctx, GLuint start,
                                              GLuint count, GLuint flags )
{
   fxMesaContext fxMesa = FX_CONTEXT(ctx);
   GrVertex *vertptr = fxMesa->verts;
   const GLuint * const elt = TNL_CONTEXT(ctx)->vb.Elts;
   static void *ptrs[FX_ELT_CHUNK];
   GLuint j = start;
   GLuint end = start + (count - start) / 3 * 3;
   (void) flags;

   fxRenderPrimitive( ctx, GL_TRIANGLES );

   while (j < end) {
      GLuint n = (end - j > FX_ELT_CHUNK) ? FX_ELT_CHUNK : (end - j);
      GLuint i;
      for (i = 0; i < n; i++)
         ptrs[i] = vertptr + elt[j + i];
      grDrawVertexArray(GR_TRIANGLES, n, ptrs);
      j += n;
   }
}
"""


def _fork_file(name):
    p = GLIDE / name
    if not (GLIDE / "fxstrips.h").exists():
        pytest.skip(f"ICD fork not cloned at {FORK}, or older than 0.1.87 "
                    "(no fxstrips.h) - RETROGL_STRIPS NOT checked")
    return p.read_text(encoding="latin-1")


def _norm(s):
    return re.sub(r"\s+", " ", s).strip()


def _function(src, header_regex):
    m = re.search(header_regex + r".*?\n\}\n", src, re.S)
    assert m, header_regex + " not found"
    return m.group(0)


def test_vendored_header_is_the_forks_byte_for_byte():
    _fork_file("fxstrips.h")
    assert (GLIDE / "fxstrips.h").read_bytes() == VENDORED.read_bytes(), (
        "voodoo-cleanroom/icd-src/fxstrips.h differs from the fork's - the "
        "native test would be testing code the ICD does not run")


def test_default_renderer_is_the_0186_one_and_stays_installed():
    tris = _fork_file("fxtris.c")
    batched = _function(tris, r"static void fx_render_triangles_elts_batched\(")
    assert _norm(batched) == _norm(BATCHED_0186), "the default renderer changed"

    init = _function(tris, r"void fxDDInitTriFuncs\( GLcontext \*ctx \)\n\{")
    first = init[init.index("if (firsttime) {"):init.index("firsttime = 0;")]
    code = re.sub(r"/\*.*?\*/", "", first, flags=re.S)
    steps = [_norm(s) for s in code.split(";") if s.strip()]
    assert steps[-2:] == [
        "fx_render_tab_elts[GL_TRIANGLES] = fx_render_triangles_elts_batched",
        "if (fxStripsInit(fxRenderPrimitive)) "
        "fx_render_tab_elts[GL_TRIANGLES] = fxStripsRenderTriangles",
    ], steps
    # nowhere else may install it (one install path, at the first context)
    assert tris.count("= fxStripsRenderTriangles") == 1


def test_the_variable_is_read_once_in_fxStripsInit():
    strips = _fork_file("fxstrips.c")
    assert len(re.findall(r'getenv\("RETROGL_STRIPS"\)', strips)) == 1
    init = _function(strips, r"\nint\nfxStripsInit\(")
    assert 'getenv("RETROGL_STRIPS")' in init
    assert "fxs_mode_from_env(e)" in init
    render = _function(strips, r"\nvoid\nfxStripsRenderTriangles\(")
    assert "getenv" not in render


def test_the_makefile_builds_it():
    _fork_file("fxstrips.c")
    mk = (FORK / "src" / "mesa" / "Makefile.mgw").read_text(encoding="latin-1")
    assert re.search(r"drivers/glide/fxstrips\.c", mk), "fxstrips.c is not built"


@pytest.fixture(scope="module")
def glue(tmp_path_factory):
    _fork_file("fxstrips.c")
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the RETROGL_STRIPS glue NOT exercised")
    d = tmp_path_factory.mktemp("icd_strips_glue")
    inc = [FORK / "include", FORK / "src" / "mesa", FORK / "src" / "mesa" / "main",
           FORK / "src" / "mesa" / "glapi", FORK / "src" / "mesa" / "math",
           FORK / "src" / "mesa" / "tnl", FORK / "src" / "mesa" / "shader",
           FORK / "src" / "mesa" / "swrast", FORK / "src" / "mesa" / "swrast_setup",
           GLIDE, FORK / "glide3" / "include"]
    exe = d / "glue"
    subprocess.run([cc, "-std=gnu99", "-O1", "-DFX", *[f"-I{p}" for p in inc],
                    "-o", str(exe), str(HARNESS), str(GLIDE / "fxstrips.c")],
                   check=True, capture_output=True, text=True)
    return exe


def _run(exe, tmp_path, value):
    env = dict(os.environ)
    env.pop("RETROGL_STRIPS", None)
    if value is not None:
        env["RETROGL_STRIPS"] = value
    r = subprocess.run([str(exe)], cwd=tmp_path, env=env, capture_output=True,
                       text=True, timeout=120)
    log = tmp_path / "C:\\retrogl.log"   # what fopen("C:\\retrogl.log") makes here
    return r, (log.read_text() if log.exists() else None)


@pytest.mark.parametrize("value,mode", [("1", 1), ("2", 2)])
def test_glue_draws_the_input_triangles(glue, tmp_path, value, mode):
    r, log = _run(glue, tmp_path, value)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.startswith(f"mode {mode}\n")
    assert "OK: 0 failure(s)" in r.stdout
    assert f"STRIPS: RETROGL_STRIPS={value} -> " in log
    assert f"STRIPS mode={mode} over 600 frames" in log


@pytest.mark.parametrize("value", [None, "", "0"])
def test_glue_off_is_off_and_silent(glue, tmp_path, value):
    r, log = _run(glue, tmp_path, value)
    assert r.returncode == 0 and r.stdout == "mode 0\n", r.stdout + r.stderr
    assert log is None, "an unset/0 RETROGL_STRIPS wrote to C:\\retrogl.log"


@pytest.mark.parametrize("value", ["3", "yes", "1 "])
def test_glue_junk_is_off_and_says_so(glue, tmp_path, value):
    r, log = _run(glue, tmp_path, value)
    assert r.returncode == 0 and r.stdout == "mode 0\n", r.stdout + r.stderr
    assert 'only "1" or "2" switch it on' in (log or "")
