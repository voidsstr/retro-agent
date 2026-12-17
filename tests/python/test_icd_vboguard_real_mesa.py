"""voodoo-cleanroom ICD 0.1.95: the vertex-buffer guard, run as the TRUE
t_array_api.c over buffer objects whose stores end at a PROT_NONE megabyte
(fork retro3dfx-gl, src/mesa/tnl/t_array_api.c + t_vboguard.h).

The defect (2026-12-17, .124, ICD 0.1.94): DOOM 3's ARB interaction path
(draw_arb.cpp RB_ARB_DrawInteraction) sets its vertex-colour pointer -
&ac->color, offset 56 at stride 60 in the AMBIENT cache - while the light's
LIGHTING cache (12 bytes a vertex) is the bound buffer. Our software T&L read
that store past its end, and DOOM 3 died at two outdoor viewpoints: in the
compaction's gather and in Mesa's colour import. Evidence:
voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3sky.

This test compiles the WHOLE t_array_api.c natively against the fork's own Mesa
headers, three times, with tests/native/harness/icd_vboguard_real.c supplying
what the file calls outside itself (the array import, the pipeline, the
glArrayElement loopback - each reading exactly what Mesa reads), and drives it
through _tnl_DrawElements / _tnl_DrawArrays / _tnl_DrawRangeElements:

  new      the file as it is: the DOOM 3 draw on every array path (gather,
           rebase, Mesa's range path with and without the compaction, the
           per-index loopback, 16-bit indices, chunked and small glDrawArrays,
           glDrawRangeElements in range and beyond a vertex buffer) does not
           fault, gives every vertex its own position, st and light vector and
           the CURRENT colour, counts once, names the first event, rebuilds
           the loopback's functions after the switch and the restore, and
           leaves the arrays byte for byte as they were; positions past their
           buffer draw and read nothing; arrays in range and client arrays are
           untouched; a store-less buffer, an offset past the end (where Mesa's
           own bound wraps), the exact boundary and a 64-bit sum are right;
           and a current colour still held in the vertex module is flushed
           before the gather copies it;
           - and the 0.1.95 review's scenes: X1-X10 (a packed array, a
           straddling last element, a restore's count, client positions,
           texture unit 3, glDrawRangeElements' end past every index (X6) and
           past its buffer (X9), a 3001-vertex fan, the loopback's cached
           functions, a negative first) and Y1-Y3 (an in-range edge-flag array
           of Mesa's GL_BOOLEAN left alone, an index past end read and checked,
           a largest index too big for one vertex buffer kept on the loopback);
  old      ICD 0.1.94's file (fork 867a435): the same draws must FAULT - proof
           the harness sees the defect at all (X1-X10 included);
  noflush  the file without the guard's FLUSH_CURRENT: the gather must copy
           the STALE colour - proof the flush is needed;
  eac2117  the first 0.1.95 build (its t_array_api.c AND t_vboguard.h): it must
           fail exactly X6, X9, Y1, Y2 and Y3 - the review's findings - and
           pass everything else.

Which clone it runs on is decided by the clone's git HISTORY
(icd_fork_history.py VBOGUARD_REVIEW), so a later merge that loses the guard or
its review fixes FAILS here instead of skipping; a tree being worked on (the
fixes in the file, uncommitted) runs too. Skips loudly when no clone is at or after the guard,
when there is no host C compiler, or (the old variant only) when the clone's
history lacks the 0.1.94 release.
"""
import os
import re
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
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_vboguard_real.c"
API = "src/mesa/tnl/t_array_api.c"
REL_094 = "867a435"   # fork master = ICD 0.1.94: the draws without the guard
REL_095A = "eac2117"  # the first 0.1.95 build: the guard before its review fixes
GUARD_H = "src/mesa/tnl/t_vboguard.h"
FLUSH_LINE = "FLUSH_CURRENT(ctx, 0);          /* the switched arrays read the current values */"


def _fork():
    c, why = ifh.pick_clone(
        CANDIDATES, ifh.VBOGUARD_REVIEW, exists=lambda c: (c / API).is_file(),
        probe=lambda c: "ui_indices, &top)" in (c / API).read_text(errors="replace"))
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone is at or after {ifh.VBOGUARD_REVIEW['name']} by its git "
                    f"history ({why}) - the real vertex-buffer guard test did NOT run")
    return c


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the real vertex-buffer guard test did NOT run")
    return cc


def _code(src):
    return re.sub(r"/\*.*?\*/", " ", src, flags=re.S)


def _build_and_run(fork, cc, out, variant, source, header=None, checks=None):
    """header = that build's own t_vboguard.h: written beside its
    t_array_api.c and searched first, so both translation units see it.
    checks = which of the harness's check sets it runs (new/old/noflush;
    default: the variant's own name) - the eac2117 build runs the new set under
    its own label."""
    inc = []
    if header is not None:
        d = out / variant
        d.mkdir()
        (d / "t_vboguard.h").write_text(header)
        src = d / "t_array_api.c"
        inc += ["-I", str(d)]
    else:
        src = out / f"t_array_api_{variant}.c"
    src.write_text(source)
    for d in ("include", "src/mesa", "src/mesa/main", "src/mesa/glapi", "src/mesa/math",
              "src/mesa/tnl"):
        inc += ["-I", str(fork / d)]
    exe = out / f"vboguard_{variant}"
    r = subprocess.run([cc, "-O0", "-w", "-std=gnu99", "-fcommon", *inc,
                        f"-DVARIANT_{(checks or variant).upper()}", f'-DVARIANT="{variant}"',
                        str(HARNESS), str(src), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"the {variant} harness did not build:\n{r.stderr[-3000:]}"
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    fork, cc = _fork(), _cc()
    out = tmp_path_factory.mktemp("vboguard")
    new = (fork / API).read_text(errors="replace")
    res = {"new": _build_and_run(fork, cc, out, "new", new)}
    assert new.count(FLUSH_LINE) == 1, "the guard's own flush line (the noflush variant removes it)"
    res["noflush"] = _build_and_run(fork, cc, out, "noflush",
                                    new.replace(FLUSH_LINE, "/* (no flush: noflush variant) */"))
    r = subprocess.run(["git", "-C", str(fork), "show", f"{REL_094}:{API}"],
                       capture_output=True, text=True)
    res["old"] = _build_and_run(fork, cc, out, "old", r.stdout) if r.returncode == 0 else None
    a = subprocess.run(["git", "-C", str(fork), "show", f"{REL_095A}:{API}"],
                       capture_output=True, text=True)
    h = subprocess.run(["git", "-C", str(fork), "show", f"{REL_095A}:{GUARD_H}"],
                       capture_output=True, text=True)
    res["eac2117"] = (_build_and_run(fork, cc, out, "eac2117", a.stdout, h.stdout, "new")
                      if a.returncode == 0 and h.returncode == 0 else None)
    return res


def test_the_clone_has_the_guard_at_every_entry_point():
    """By its history the clone is at or after the guard, so all three entry
    points MUST run it: a merge that drops one fails here by name."""
    api = _code((_fork() / API).read_text(errors="replace"))
    for fn, call in (("_tnl_DrawArrays", "tnlv_guard("),
                     ("_tnl_DrawRangeElements", "tnlv_guard_elts("),
                     ("_tnl_DrawElements", "tnlv_guard_elts(")):
        m = re.search(r"\n%s\s*\(" % fn, api)
        assert m, fn
        body = api[m.start():api.index("\n}", m.start())]
        assert call in body, f"{fn} no longer runs the vertex-buffer guard"
        assert body.rstrip().endswith("tnlv_restore(ctx);"), f"{fn} must end by putting the arrays back"


def test_every_check_of_the_new_file_passes(runs):
    r = runs["new"]
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASSED: 0 failure(s)" in r.stdout, r.stdout
    assert not [ln for ln in r.stdout.splitlines() if ln.startswith(("FAIL", "xfail"))], r.stdout


DOOM3 = ("glDrawElements, compaction on: gathered",
         "glDrawElements, compaction on: rebased",
         "glDrawElements, compaction on: Mesa's own range path",
         "glDrawElements, compaction off: range path",
         "glDrawElements, compaction off: per-index loopback",
         "glDrawElements, 16-bit indices, gathered",
         "glDrawArrays, chunked range path",
         "glDrawArrays, small: loopback",
         "glDrawRangeElements, range path",
         "glDrawRangeElements, beyond a vertex buffer: loopback",
         "glDrawRangeElements, start above 0: loopback")
DROPS = ("glDrawElements", "glDrawArrays", "glDrawRangeElements")


XS = tuple(f"X{n}" for n in range(1, 11))
YS = ("Y1", "Y2", "Y3")
REVIEW_CHECKS = (
    "X1 a packed (stride 0) colour array past its buffer reads the current colour",
    "X2 a texcoord whose last element runs 4 bytes past its store reads its current value",
    "X3a after a switched draw the application's NEW colour pointer is drawn and kept",
    "X3b 40 switched draws in a row leave the arrays as set",
    "X4 client positions + a colour buffer past its end: the current colour",
    "X5 texture unit 3 past its buffer reads its current value",
    "X6 glDrawRangeElements end 2000 over indices <= 799: the range path reads vertices "
    "0..799, the buffer's colours, nothing counted (path range, 800 vertices)",
    "X7 a 3001-vertex fan: drawn and the arrays put back",
    "X8a in range through the loopback: the buffer's colours (path loopback)",
    "X8b past the lighting cache through the loopback: the current colour",
    "X8c in range again: the buffer's colours, 4 bytes each",
    "X9 glDrawRangeElements(0, 900) over a 900-vertex buffer, indices 0..899: drawn exactly, "
    "nothing counted (path range)",
    "X10 glDrawArrays(first -2) on a buffer: dropped, nothing read",
    "Y1 an edge-flag array (Mesa's GL_BOOLEAN) inside its buffer: the buffer's flags, nothing "
    "counted, nothing named",
    "Y2 glDrawRangeElements(0, 500) with indices to 899: the range path reads 0..899 (path "
    "range, 900 vertices)",
    "Y3 glDrawRangeElements(0, 100) with an index of 3999: the loopback, the current colour "
    "(path loopback)",
)


@pytest.mark.parametrize("line", [
    *[f"[new] {s}: no fault" for s in DOOM3],
    *[f"[new] {s}: drawn by the " for s in DOOM3],
    *[f"[new] {s}: every vertex got its own position, st and light vector, and the CURRENT "
      "colour" for s in DOOM3],
    *[f"[new] {s}: the arrays are put back byte for byte" for s in DOOM3],
    *[f"[new] {s}: counted once as an array past its buffer" for s in DOOM3],
    *[f"[new] {s}: the loopback's functions rebuilt after the switch and after the restore"
      for s in DOOM3],
    *[f"[new] {s}: the first event named: the colour array" for s in DOOM3],
    *[f"[new] positions past their buffer, {d}: {what}" for d in DROPS
      for what in ("nothing drawn, nothing read", "no array changed", "counted as dropped",
                   "the first event names the positions", "no fault")],
    "[new] every array inside its buffer: untouched, exact, nothing counted",
    "[new] a client colour array is never checked",
    "[new] all arrays in client memory: drawn, nothing checked",
    "[new] a colour buffer with no store reads the current colour",
    "[new] precondition: Mesa's own bound for that pointer wrapped",
    "[new] an offset already past the end of its buffer reads the current colour",
    "[new] the last colour ending on the store's last byte is read from the buffer",
    "[new] one vertex more and the whole draw reads the current colour",
    "[new] 65537 vertices of 64 KB against a 4 GB claim: dropped (64-bit sum)",
    "[new] precondition: the draw was gathered",
    "[new] a current colour still held in the vertex module: the gather copies the FLUSHED one",
    *[f"[new] {x}" for x in REVIEW_CHECKS],
    *[f"[new] {n} ran without a fault (signal 0)" for n in XS + YS],
])
def test_each_check_ran_and_passed(runs, line):
    hits = [ln for ln in runs["new"].stdout.splitlines() if line in ln]
    assert hits, f"check not run: {line}\n{runs['new'].stdout}"
    assert all(h.startswith("ok ") for h in hits), "\n".join(hits)


@pytest.mark.parametrize("line", [
    *[f"[old] {s}: 0.1.94 faults reading past the lighting cache (signal 11)" for s in DOOM3],
    *[f"[old] positions past their buffer, {d}: 0.1.94 faults (signal 11)" for d in DROPS],
    *[f"[old] {n}: 0.1.94 faults (signal 11)" for n in XS],
])
def test_0194_faults_on_every_path(runs, line):
    """The old variant must FAULT on the same draws, or the new variant's
    survival proves nothing: the harness would not be reading past the store."""
    r = runs["old"]
    if r is None:
        pytest.skip(f"the clone's git history has no {REL_094} - the 0.1.94 variant did NOT run")
    assert r.returncode == 0, r.stdout + r.stderr
    hits = [ln for ln in r.stdout.splitlines() if line in ln]
    assert hits and all(h.startswith("ok ") for h in hits), f"{line}\n{r.stdout}"


def test_the_old_variant_is_0194s_file(runs):
    """The 'old' translation unit is the release's file: no guard in it."""
    if runs["old"] is None:
        pytest.skip(f"the clone's git history has no {REL_094} - the 0.1.94 variant did NOT run")
    r = subprocess.run(["git", "-C", str(_fork()), "show", f"{REL_094}:{API}"],
                       capture_output=True, text=True)
    assert "tnlv_guard" not in r.stdout and "tnl_compact_drawelements(" in r.stdout


def test_without_its_flush_the_guard_hands_the_gather_a_stale_colour(runs):
    r = runs["noflush"]
    assert r.returncode == 0, r.stdout + r.stderr
    lines = r.stdout.splitlines()
    assert any(ln.startswith("ok ") and "without the guard's flush the gather copies the STALE"
               in ln for ln in lines), r.stdout
    assert any(ln.startswith("xfail ") and "the gather copies the FLUSHED one" in ln
               for ln in lines), r.stdout
    assert "PASSED: 0 failure(s)" in r.stdout


EAC2117_FAILS = {"X6", "X9", "Y1", "Y2", "Y3"}


def test_the_first_0195_build_fails_exactly_the_review_scenes(runs):
    """eac2117 checked glDrawRangeElements' [0, max(end, largest index)] - it
    gave X6 the current colour and DROPPED X9 - sized Mesa's GL_BOOLEAN edge
    flag 0 (Y1: the current flag, counted), and read past its own import for an
    index beyond end (Y2, Y3). Everything else it already did right: a scene
    that fails here for any other reason, or one of these that passes, means the
    scenes no longer separate the review's fixes from the first build."""
    r = runs["eac2117"]
    if r is None:
        pytest.skip(f"the clone's git history has no {REL_095A} - the eac2117 variant did NOT run")
    fails = [ln for ln in r.stdout.splitlines() if ln.startswith(("FAIL ", "xfail "))]
    names = set()
    for ln in fails:
        m = re.match(r"FAIL \[eac2117\] (X\d+|Y\d)[a-c]? ", ln)
        assert m, f"an unexpected failure on the first 0.1.95 build: {ln}"
        names.add(m.group(1))
    assert sum(ln.startswith("ok ") for ln in r.stdout.splitlines()) > 100, \
        f"the eac2117 build ran almost no checks:\n{r.stdout}"
    assert names == EAC2117_FAILS, (names, r.stdout)
    assert f"FAILED: {len(EAC2117_FAILS)} failure(s)" in r.stdout, r.stdout
