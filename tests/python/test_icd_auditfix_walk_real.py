"""voodoo-cleanroom ICD 0.1.94 (fork retro3dfx-gl, branch retro3dfx-093-fixes2): the
two-sided stencil split and the per-primitive depth bias, RUN on the host with
the true source.

The 0.1.93 audit found two defects the source-text tests could not see, because
nothing ever drew through the walk:
  - inside a two-sided stencil split (RETROGL_STENCIL2S) GL_LINES and GL_POINTS
    were drawn with the BACK stencil state in walk 1 and again with the front
    one in walk 2 (+0 instead of +1 for front INCR_WRAP / back DECR_WRAP), or
    with the back state alone under glCullFace(GL_FRONT) (-1);
    EXT_stencil_two_side gives a point or a line the front state, once;
  - RETROGL_ZBIAS left the chip's depth bias on for every primitive, so lines
    and points drawn under a constant fill offset were pulled forward too; GL
    offsets polygons only.

This test extracts, VERBATIM from the fork, fxsetup.c's convertGLStencilOp,
fxs2ProgramFace, fxs2_cull_for, fxs2_first_class (0.1.94 review), fxs2Begin,
fxs2ProgramForPrim, fxMultipass_TwoSide, fxSetupZBias and fxSetupCull, and
fxtris.c's reduced_prim, fxRasterPrimitive and fxRenderPrimitive, and runs
tests/native/harness/icd_auditfix_walk.c over them: Mesa's render loop
(Render.Start, PrimitiveNotify per primitive, Render.Multipass) on a recording
"card". It then builds the SAME harness over 0.1.93 r10's source (fork 26d6ee5,
read with git) and requires the checks for the two defects to FAIL there - so the
harness provably sees them.

[0.1.94 review] fxs2Begin runs at the render start, before the draw's first
PrimitiveNotify, so it judged the PREVIOUS draw's last raster class: a
triangles-only split after a draw that ended in lines or points counted a
point/line run that never happened (fxs2_prims; the auditfix probe's S2+S3, 4
real runs, read 8 on the built DLL be8b587e). The harness is built a third time
over the integration as reviewed (fork 43b2e84) and the count checks must FAIL
there, while every pixel check passes on both.

Skips loudly when no fork clone carries fxs2ProgramForPrim, or there is no host C
compiler.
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
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_auditfix_walk.c"
OLD = "26d6ee5"   # fork master = ICD 0.1.93 r10, the release the audit read
# fork retro3dfx-094 as integrated, before the final review's fixes (built be8b587e)
PRE_REVIEW = "43b2e84ea44650e14a3c54584c221da3e3ef5a91"
SETUP = "src/mesa/drivers/glide/fxsetup.c"
TRIS = "src/mesa/drivers/glide/fxtris.c"
SETUP_FUNCS = ("convertGLStencilOp", "fxs2ProgramFace", "fxs2_cull_for", "fxs2_first_class",
               "fxs2Begin", "fxs2ProgramForPrim", "fxMultipass_TwoSide", "fxSetupZBias",
               "fxSetupCull")
# extracted only where the source has them (the review's own helper)
OPTIONAL_FUNCS = ("fxs2_first_class",)
TRIS_FUNCS = ("fxRasterPrimitive", "fxRenderPrimitive")

DEFECT_CHECKS = (
    "split, culling off: GL_LINES take the front state once (+1)",
    "split, culling off: GL_POINTS take the front state once (+1)",
    "split, GL_FRONT culled: GL_LINES/GL_POINTS take the front state (+1)",
    "split, a lines-only draw after lines: +1 (no primitive change notified)",
    "split, GL_FRONT culled, a points-only draw after points: +1",
    "zbias: GL_LINES drawn with no bias",
    "zbias: GL_POINTS drawn with no bias",
)
UNCHANGED_CHECKS = (
    "split, culling off: triangles unchanged (back face -1, front face +1)",
    "split, culling off: the one-sided front state is back after the draw",
    "split, GL_FRONT culled: back faces -1, front faces culled",
    "split, GL_BACK culled: one-sided front state (lines/points/front faces +1)",
    "zbias: triangles drawn with the level (-600)",
    "zbias: off again for every primitive",
)
# [0.1.94 review] fxs2_prims counts only runs that happened: these FAIL on the
# integration as reviewed (43b2e84) ...
PHANTOM_CHECKS = (
    "split, culling off: a triangles-only draw after lines/points counts no point/line run",
    "split, GL_FRONT culled: a triangles-only draw after lines/points counts no point/line run",
    "split, a points-only draw after lines: one run counted (+1)",
    "split, the auditfix probe's S2+S3 (6 split draws after a triangle draw): 4 point/line runs",
)
# ... and these pass there too: the pixels never depended on the count
REVIEW_UNCHANGED = (
    "split, culling off: a triangles-only draw after lines/points: back -1, front +1",
    "split, GL_FRONT culled: a triangles-only draw after lines/points: back -1, front culled",
    "split, a lines-only draw after lines: one run counted (+1)",
    "split, the auditfix probe's S3 pixels: lines/points +1, back -1, front culled",
)


def _fork():
    for c in CANDIDATES:
        f = c / SETUP
        if f.is_file() and "fxs2ProgramForPrim(" in f.read_text(errors="replace"):
            return c
    pytest.skip("no retro3dfx-gl clone whose fxsetup.c has fxs2ProgramForPrim (ICD 0.1.94 "
                "auditfix) - the two-sided walk / depth bias run did NOT happen")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the two-sided walk / depth bias run did NOT happen")
    return cc


def _func(src, name):
    """the whole definition of `name` - its return type on the line before, or on the
    same line (fxtris.c's style) - never a prototype"""
    pats = (r"(?m)^(?:static\s+)?[A-Za-z_][\w \t\*]*\n%s\s*\(" % re.escape(name),
            r"(?m)^(?:static\s+)?(?:[A-Za-z_]\w*[ \t]+\**)+%s\s*\(" % re.escape(name))
    for pat in pats:
        for m in re.finditer(pat, src):
            i, depth = m.end(), 1
            while depth:                       # to the matching ')'
                depth += {"(": 1, ")": -1}.get(src[i], 0)
                i += 1
            rest = src[i:].lstrip()
            if not rest.startswith("{"):
                continue                       # a prototype
            j = src.index("{", i) + 1
            depth = 1
            while depth:
                depth += {"{": 1, "}": -1}.get(src[j], 0)
                j += 1
            return src[m.start():j]
    raise AssertionError(f"{name}: no definition found")


def _extract(setup, tris, old=False, label=None):
    parts = ["/* generated from the %s source - do not edit */"
             % (label or ("0.1.93 r10" if old else "TRUE"))]
    m = re.search(r"static const GLenum reduced_prim\[GL_POLYGON\+1\] = \{[^}]*\};", tris)
    assert m, "fxtris.c: reduced_prim not found"
    parts.append(m.group(0))
    for name in SETUP_FUNCS:
        if old and name == "fxs2ProgramForPrim":
            assert "fxs2ProgramForPrim" not in setup, "0.1.93 has no fxs2ProgramForPrim"
            continue
        if name in OPTIONAL_FUNCS:
            if not re.search(r"\b%s\s*\(" % re.escape(name), setup):
                continue
            parts.insert(1, "#define HAVE_%s 1" % name.upper())
        parts.append(_func(setup, name))
    for name in TRIS_FUNCS:
        parts.append(_func(tris, name))
    return "\n\n".join(parts) + "\n"


def _build_and_run(fork, cc, out, setup, tris, old, label=None):
    out.mkdir(parents=True, exist_ok=True)
    (out / "auditfix_walk_extract.inc").write_text(_extract(setup, tris, old, label))
    glide = fork / "src/mesa/drivers/glide"
    exe = out / "walk"
    cmd = [cc, "-O0", "-w", "-std=gnu99", "-I", str(out), "-I", str(fork / "include"),
           "-I", str(glide)]
    if old:
        cmd.append("-DOLD_SOURCE")
    cmd += [str(HARNESS), "-o", str(exe)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build ({'old' if old else 'new'}):\n{r.stderr[-3000:]}"
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)


def _show(fork, rev):
    shows = [subprocess.run(["git", "-C", str(fork), "show", f"{rev}:{p}"], capture_output=True,
                            text=True) for p in (SETUP, TRIS)]
    return [s.stdout for s in shows] if all(s.returncode == 0 for s in shows) else None


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    fork, cc = _fork(), _cc()
    out = tmp_path_factory.mktemp("walk")
    new = _build_and_run(fork, cc, out / "new", (fork / SETUP).read_text(errors="replace"),
                         (fork / TRIS).read_text(errors="replace"), old=False)
    old = None
    src = _show(fork, OLD)
    if src:
        old = _build_and_run(fork, cc, out / "old", src[0], src[1], old=True)
    return new, old


@pytest.fixture(scope="module")
def prereview(tmp_path_factory):
    """the same harness over the integration as reviewed (43b2e84), or None"""
    fork, cc = _fork(), _cc()
    src = _show(fork, PRE_REVIEW)
    if not src:
        return None
    assert "fxs2_first_class" not in src[0], "43b2e84 is the source BEFORE the review's fix"
    return _build_and_run(fork, cc, tmp_path_factory.mktemp("walk_prereview"), src[0], src[1],
                          old=False, label="43b2e84 (the integration as reviewed)")


def test_every_check_passes_on_the_fixed_source(runs):
    new, _ = runs
    assert new.returncode == 0, new.stdout + new.stderr
    assert "PASSED: 0 failure(s)" in new.stdout, new.stdout


@pytest.mark.parametrize("line", DEFECT_CHECKS + UNCHANGED_CHECKS + PHANTOM_CHECKS + REVIEW_UNCHANGED
                         + ("fxs2_first_class: reduced_prim of the first non-empty primitive, -1 for none",))
def test_each_check_ran_and_passed(runs, line):
    new, _ = runs
    hits = [ln for ln in new.stdout.splitlines() if line in ln]
    assert hits, f"check not run: {line}\n{new.stdout}"
    assert all(h.startswith("ok ") for h in hits), "\n".join(hits)


@pytest.mark.parametrize("line", DEFECT_CHECKS)
def test_the_0193_source_fails_each_defect_check(runs, line):
    _, old = runs
    if old is None:
        pytest.skip(f"the fork clone has no {OLD} (0.1.93 r10) - the old-source run did NOT happen")
    hits = [ln for ln in old.stdout.splitlines() if line in ln]
    assert hits, f"check not run on the old source: {line}\n{old.stdout}"
    assert all(h.startswith("FAIL ") for h in hits), \
        "the harness must see the 0.1.93 defect here:\n" + "\n".join(hits)


@pytest.mark.parametrize("line", UNCHANGED_CHECKS)
def test_what_0193_got_right_it_still_gets_right(runs, line):
    _, old = runs
    if old is None:
        pytest.skip(f"the fork clone has no {OLD} (0.1.93 r10) - the old-source run did NOT happen")
    hits = [ln for ln in old.stdout.splitlines() if line in ln]
    assert hits and all(h.startswith("ok ") for h in hits), "\n".join(hits) or old.stdout


@pytest.mark.parametrize("line", PHANTOM_CHECKS)
def test_the_integration_as_reviewed_fails_each_phantom_count_check(prereview, line):
    if prereview is None:
        pytest.skip(f"the fork clone has no {PRE_REVIEW[:7]} - the pre-review run did NOT happen")
    hits = [ln for ln in prereview.stdout.splitlines() if line in ln]
    assert hits, f"check not run on 43b2e84: {line}\n{prereview.stdout}"
    assert all(h.startswith("FAIL ") for h in hits), \
        "the harness must see the phantom point/line run on 43b2e84:\n" + "\n".join(hits)


@pytest.mark.parametrize("line", DEFECT_CHECKS + UNCHANGED_CHECKS + REVIEW_UNCHANGED)
def test_the_integration_as_reviewed_passes_everything_else(prereview, line):
    if prereview is None:
        pytest.skip(f"the fork clone has no {PRE_REVIEW[:7]} - the pre-review run did NOT happen")
    hits = [ln for ln in prereview.stdout.splitlines() if line in ln]
    assert hits and all(h.startswith("ok ") for h in hits), "\n".join(hits) or prereview.stdout
