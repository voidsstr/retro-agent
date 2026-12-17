"""voodoo-cleanroom ICD 0.1.95: Mesa 6.2's edge-flag import, run as the TRUE
array_cache/ac_import.c + ac_context.c + math/m_translate.c
(fork retro3dfx-gl d966fc8, ac_import.c reset_edgeflag).

The defect (found by the ICD 0.1.95 review, 2026-12-17; in every build of this
ICD up to 0.1.94): glEdgeFlagPointer stores its array with Mesa's private type
GL_BOOLEAN = 0x9999 (main/varray.c), and tnl/t_array_import.c asks the array
cache for GL_UNSIGNED_BYTE. The types differ, so _ac_import_edgeflag copies
through _math_trans_1ub, whose table (indexed by TYPE_IDX = type & 0xf = 9) was
zeroed by init_translate_raw and never filled there: a NULL call for every
edge-flag array drawn while polygons are not GL_FILL (t_context.c adds the edge
flag to the render inputs only then). 0.1.95 reads a GL_BOOLEAN array as the
unsigned bytes it is. DOOM 3 draws no edge flags; this is for any application
that draws wireframe with an edge-flag array (a modeller, a CAD viewer).

tests/native/harness/icd_edgeflag_real.c is compiled twice against the fork's
own headers:

  new  the fork's ac_import.c: a packed, an interleaved and an offset edge-flag
       array each give back every vertex's own flag, and the application's
       array keeps its own type;
  old  ICD 0.1.94's ac_import.c (fork 867a435): the same imports must FAULT
       (the NULL call) - proof the harness reaches the defect at all.

Which clone it runs on is decided by the clone's git HISTORY
(icd_fork_history.py VBOGUARD_REVIEW), so a later merge that loses the fix FAILS
here instead of skipping. Skips loudly when no clone is at or after the fix,
when there is no host C compiler, or (the old variant only) when the clone's
history lacks the 0.1.94 release.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import icd_fork_history as ifh  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl"))
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_edgeflag_real.c"
IMPORT = "src/mesa/array_cache/ac_import.c"
REL_094 = "867a435"   # fork master = ICD 0.1.94: the import without the fix
CASES = ("packed (stride 0)", "interleaved (stride 4)", "packed, from vertex 10")


def _fork():
    c, why = ifh.pick_clone(
        CANDIDATES, ifh.VBOGUARD_REVIEW, exists=lambda c: (c / IMPORT).is_file(),
        probe=lambda c: "EdgeFlag.Type == 0x9999" in (c / IMPORT).read_text(errors="replace"))
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone is at or after {ifh.VBOGUARD_REVIEW['name']} by its "
                    f"git history ({why}) - the real edge-flag import test did NOT run")
    return c


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the real edge-flag import test did NOT run")
    return cc


def _build_and_run(fork, cc, out, variant, source):
    src = out / f"ac_import_{variant}.c"
    src.write_text(source)
    inc = []
    for d in ("include", "src/mesa", "src/mesa/main", "src/mesa/glapi", "src/mesa/math",
              "src/mesa/array_cache"):
        inc += ["-I", str(fork / d)]
    exe = out / f"edgeflag_{variant}"
    mesa = fork / "src" / "mesa"
    r = subprocess.run([cc, "-O0", "-w", "-std=gnu99", "-fcommon", *inc,
                        f"-DVARIANT_{variant.upper()}", f'-DVARIANT="{variant}"',
                        str(HARNESS), str(src), str(mesa / "array_cache" / "ac_context.c"),
                        str(mesa / "math" / "m_translate.c"), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"the {variant} harness did not build:\n{r.stderr[-3000:]}"
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    fork, cc = _fork(), _cc()
    out = tmp_path_factory.mktemp("edgeflag")
    res = {"new": _build_and_run(fork, cc, out, "new",
                                 (fork / IMPORT).read_text(errors="replace"))}
    r = subprocess.run(["git", "-C", str(fork), "show", f"{REL_094}:{IMPORT}"],
                       capture_output=True, text=True)
    res["old"] = _build_and_run(fork, cc, out, "old", r.stdout) if r.returncode == 0 else None
    return res


def test_every_check_of_the_fixed_import_passes(runs):
    r = runs["new"]
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASSED: 0 failure(s)" in r.stdout, r.stdout
    assert not [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL")], r.stdout


@pytest.mark.parametrize("line", [
    *[f"[new] {c}: imported without a fault (signal 0)" for c in CASES],
    "[new] edge flags of Mesa's GL_BOOLEAN, stride 0, from vertex 0: each vertex its own flag "
    "(0 wrong, StrideB 1)",
    "[new] edge flags of Mesa's GL_BOOLEAN, stride 4, from vertex 0: each vertex its own flag "
    "(0 wrong, StrideB 1)",
    "[new] edge flags of Mesa's GL_BOOLEAN, stride 0, from vertex 10: each vertex its own flag "
    "(0 wrong, StrideB 1)",
    "[new] stride 0: the application's array keeps its own type",
    "[new] stride 4: the application's array keeps its own type",
])
def test_each_check_ran_and_passed(runs, line):
    hits = [ln for ln in runs["new"].stdout.splitlines() if line in ln]
    assert hits, f"check not run: {line}\n{runs['new'].stdout}"
    assert all(h.startswith("ok ") for h in hits), "\n".join(hits)


@pytest.mark.parametrize("case", CASES)
def test_0194_calls_the_null_translate_function(runs, case):
    """The old variant must FAULT on the same imports, or the new variant's
    survival proves nothing: the harness would not be reaching the NULL call."""
    r = runs["old"]
    if r is None:
        pytest.skip(f"the clone's git history has no {REL_094} - the 0.1.94 variant did NOT run")
    assert r.returncode == 0, r.stdout + r.stderr
    line = f"[old] {case}: 0.1.94 calls the NULL translate function (signal 11)"
    hits = [ln for ln in r.stdout.splitlines() if line in ln]
    assert hits and all(h.startswith("ok ") for h in hits), f"{line}\n{r.stdout}"


def test_the_old_variant_is_0194s_file():
    """The 'old' translation unit is the release's file: no retyping in it."""
    fork = _fork()
    r = subprocess.run(["git", "-C", str(fork), "show", f"{REL_094}:{IMPORT}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"the clone's git history has no {REL_094} - the 0.1.94 variant did NOT run")
    assert "0x9999" not in r.stdout and "_math_trans_1ub(" in r.stdout
