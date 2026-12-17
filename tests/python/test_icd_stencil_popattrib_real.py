"""voodoo-cleanroom ICD 0.1.94 (fork retro3dfx-gl, branch retro3dfx-093-fixes2):
glPopAttrib of the stencil and enable groups once GL_EXT_stencil_two_side is
advertised, run through the REAL Mesa 6.2 code of the fork.

0.1.93 advertises GL_EXT_stencil_two_side (to doom3*.exe, or every process
under RETROGL_EMULATE=all), and Mesa 6.2's GL_STENCIL_BUFFER_BIT pop restored
face 0 only, through the setters, which write the ACTIVE face: with GL_BACK
active the saved front state went into the back face, and the front face, the
active face and the two-side enable were not restored (the 0.1.93 audit). The
fix restores both faces, the active face and the enable (main/attrib.c, gated
on the extension), the enable group carries the two-side enable too, and the fx
driver's stencil hooks raise FX_NEW_STENCIL on every call while the extension is
on: they compared with the LAST call, which may have been for the other face, so
a front face restored to the values the back face was last set to never reached
the card (fxsetup.c fxDDStencilFunc / Mask / Op).

This test compiles the fork's own main/attrib.c, stencil.c, enable.c and
imports.c natively, extracts the three hooks VERBATIM from fxsetup.c, and runs
tests/native/harness/icd_stencil_popattrib_real.c three times:
  new    the fixed attrib.c and hooks: every check passes;
  old    0.1.93 r10's attrib.c and hooks (fork 26d6ee5): the pop checks fail;
  mixed  the fixed attrib.c with 0.1.93's hooks: the card check fails - the
         hook change is needed, not decoration.
Skips loudly when no fork clone carries the fix, or there is no host C compiler.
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
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_stencil_popattrib_real.c"
OLD = "26d6ee5"   # fork master = ICD 0.1.93 r10
ATTRIB = "src/mesa/main/attrib.c"
SETUP = "src/mesa/drivers/glide/fxsetup.c"
MESA_SOURCES = ("stencil", "enable", "imports")
HOOKS = ("fxDDStencilFunc", "fxDDStencilMask", "fxDDStencilOp")

POP_CHECKS = (
    "GL_STENCIL_BUFFER_BIT pop restores the BACK face",
    "GL_STENCIL_BUFFER_BIT pop restores the FRONT face",
    "GL_STENCIL_BUFFER_BIT pop restores the active face",
    "GL_STENCIL_BUFFER_BIT pop restores the two-side enable",
    "GL_ENABLE_BIT pop restores the two-side enable",
)
CARD_CHECK = "after the pop the card draws with the restored front state"
ALWAYS_CHECKS = (
    "GL_STENCIL_BUFFER_BIT pop raises no GL error",
    "without the extension: face 0 restored and on the card, as Mesa 6.2 did",
)


def _fork():
    for c in CANDIDATES:
        f = c / ATTRIB
        if f.is_file() and "_mesa_ActiveStencilFaceEXT(stencil->ActiveFace" in f.read_text(errors="replace"):
            return c
    pytest.skip("no retro3dfx-gl clone whose main/attrib.c restores both stencil faces (ICD 0.1.94 "
                "auditfix) - the real-Mesa pop test did NOT run")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the real-Mesa pop test did NOT run")
    return cc


def _func(src, name):
    """the whole definition of `name` (return type on the line before, or on the same
    line) - never a prototype"""
    pats = (r"(?m)^(?:static\s+)?[A-Za-z_][\w \t\*]*\n%s\s*\(" % re.escape(name),
            r"(?m)^(?:static\s+)?(?:[A-Za-z_]\w*[ \t]+\**)+%s\s*\(" % re.escape(name))
    for pat in pats:
        for m in re.finditer(pat, src):
            i, depth = m.end(), 1
            while depth:
                depth += {"(": 1, ")": -1}.get(src[i], 0)
                i += 1
            if not src[i:].lstrip().startswith("{"):
                continue
            j = src.index("{", i) + 1
            depth = 1
            while depth:
                depth += {"{": 1, "}": -1}.get(src[j], 0)
                j += 1
            return src[m.start():j]
    raise AssertionError(f"{name}: no definition found")


def _git_show(fork, path):
    r = subprocess.run(["git", "-C", str(fork), "show", f"{OLD}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    fork, cc = _fork(), _cc()
    out = tmp_path_factory.mktemp("popattrib")
    inc = ["-I", str(fork / "include"), "-I", str(fork / "src/mesa"), "-I", str(fork / "src/mesa/main"),
           "-I", str(fork / "src/mesa/glapi"), "-I", str(fork / "src/mesa/math")]
    flags = ["-O0", "-w", "-std=gnu99", "-fcommon"]
    objs = []
    for s in MESA_SOURCES:
        o = out / f"{s}.o"
        r = subprocess.run([cc, *flags, "-c", *inc, str(fork / f"src/mesa/main/{s}.c"), "-o", str(o)],
                           capture_output=True, text=True)
        assert r.returncode == 0, f"Mesa {s}.c did not build natively:\n{r.stderr[-2000:]}"
        objs.append(str(o))

    new_attrib = (fork / ATTRIB).read_text(errors="replace")
    new_setup = (fork / SETUP).read_text(errors="replace")
    old_attrib, old_setup = _git_show(fork, ATTRIB), _git_show(fork, SETUP)

    def variant(name, attrib_src, setup_src):
        d = out / name
        d.mkdir()
        (d / "attrib.c").write_text(attrib_src)
        (d / "popattrib_extract.inc").write_text(
            "/* generated from the fork's fxsetup.c - do not edit */\n"
            + "\n\n".join(_func(setup_src, h) for h in HOOKS) + "\n")
        ao = d / "attrib.o"
        r = subprocess.run([cc, *flags, "-c", *inc, str(d / "attrib.c"), "-o", str(ao)],
                           capture_output=True, text=True)
        assert r.returncode == 0, f"{name}: attrib.c did not build natively:\n{r.stderr[-2000:]}"
        exe = d / "popattrib"
        r = subprocess.run([cc, *flags, "-I", str(d), *inc, str(HARNESS), str(ao), *objs, "-o", str(exe),
                            "-lm", "-Wl,--unresolved-symbols=ignore-all"], capture_output=True, text=True)
        assert r.returncode == 0, f"{name}: the harness did not build:\n{r.stderr[-3000:]}"
        return subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)

    res = {"new": variant("new", new_attrib, new_setup)}
    if old_attrib is not None and old_setup is not None:
        res["old"] = variant("old", old_attrib, old_setup)
        res["mixed"] = variant("mixed", new_attrib, old_setup)
    return res


def _lines(run, line):
    return [ln for ln in run.stdout.splitlines() if line in ln]


def test_every_check_passes_on_the_fixed_source(runs):
    new = runs["new"]
    assert new.returncode == 0, new.stdout + new.stderr
    assert "PASSED: 0 failure(s)" in new.stdout, new.stdout


@pytest.mark.parametrize("line", POP_CHECKS + (CARD_CHECK,) + ALWAYS_CHECKS)
def test_each_check_ran_and_passed(runs, line):
    hits = _lines(runs["new"], line)
    assert hits, f"check not run: {line}\n{runs['new'].stdout}"
    assert all(h.startswith("ok ") for h in hits), "\n".join(hits)


@pytest.mark.parametrize("line", POP_CHECKS + (CARD_CHECK,))
def test_the_0193_source_fails_the_pop_checks(runs, line):
    if "old" not in runs:
        pytest.skip(f"the fork clone has no {OLD} (0.1.93 r10) - the old-source run did NOT happen")
    hits = _lines(runs["old"], line)
    assert hits and all(h.startswith("FAIL ") for h in hits), \
        "the harness must see the 0.1.93 defect here:\n" + ("\n".join(hits) or runs["old"].stdout)


@pytest.mark.parametrize("line", ALWAYS_CHECKS)
def test_what_0193_got_right_it_still_gets_right(runs, line):
    if "old" not in runs:
        pytest.skip(f"the fork clone has no {OLD} (0.1.93 r10) - the old-source run did NOT happen")
    hits = _lines(runs["old"], line)
    assert hits and all(h.startswith("ok ") for h in hits), "\n".join(hits) or runs["old"].stdout


def test_the_hook_change_is_needed_with_the_fixed_pop(runs):
    """the fixed attrib.c with 0.1.93's hooks: Mesa holds the restored front
    face, the card does not"""
    if "mixed" not in runs:
        pytest.skip(f"the fork clone has no {OLD} (0.1.93 r10) - the mixed run did NOT happen")
    mixed = runs["mixed"]
    for line in POP_CHECKS:
        hits = _lines(mixed, line)
        assert hits and all(h.startswith("ok ") for h in hits), "\n".join(hits) or mixed.stdout
    hits = _lines(mixed, CARD_CHECK)
    assert hits and all(h.startswith("FAIL ") for h in hits), "\n".join(hits) or mixed.stdout
