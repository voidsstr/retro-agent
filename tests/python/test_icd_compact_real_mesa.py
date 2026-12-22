"""voodoo-cleanroom ICD 0.1.94: RETROGL_TNL_COMPACT's scratch grows, run as the TRUE
code over a failing, quarantining allocator (fork retro3dfx-gl,
src/mesa/tnl/t_array_api.c).

The 0.1.93 audit (major, confirmed): Mesa 6.2's _mesa_realloc (main/imports.c)
frees the old block even when its malloc fails, and returns NULL. The
compaction's four grows - tnlc_grow (the index list, the gather's source list),
tnlc_grow_map (stamp, then map) and the gather's per-array data - returned
GL_FALSE on NULL but kept the freed pointer and its old size, so the next draw
that fitted wrote into freed memory and the next grow freed it a second time.
The compaction is on by default in every OpenGL process. 0.1.94 gives the grows
C realloc's contract (tnlc_realloc: on failure the old block is untouched).

This test extracts the whole compaction region of t_array_api.c VERBATIM
(tnl_compact_mode .. tnl_compact_drawelements) into two translation units -
the region as it is, and the same region with only the grows calling
_mesa_realloc again (0.1.93's grows) - plus _mesa_realloc verbatim from
main/imports.c, compiles them natively against the fork's own Mesa headers and
runs tests/native/harness/icd_compact_real.c over them: five failure
scenarios on both (the fixed code falls back, then draws exactly with no freed
block touched; the old code is shown writing a freed block / freeing one
twice on the same data), plus exactness of every path and element size (the
0.1.94 inline gather copy) and the sums counting only compacted draws (that they
are 64-bit is a declaration: test_icd_audit_reuse_source.py).

It runs on either fork branch that carries the fixes: retro3dfx-094-reuse (with
RETROGL_TNL_REUSE: the region's draws hand _tnl_draw_range_elements the reuse
key's three extra arguments) and retro3dfx-094-compactfix (the same fixes
without the reuse switch: five arguments, widened by SHIM5 to the harness's
eight).

It also runs on the 0.1.105 candidate RETROGL_COMPACT2 (fork branch
retro3dfx-0105-compact2), whose region holds TWO compaction bodies behind a
dispatcher - 0.1.104's, renamed tnl_compact_drawelements_0104, and
tnl_compact2_drawelements - with one data grow each (five grows). There the
harness is built and run twice, with tnl_compact2_mode = 0 (0.1.104's body) and
= 1 (the candidate's), every check must pass in both runs, and each run must
show it drew through the body it names (the candidate's own counters, printed
at exit: untouched with 0, counting with 1); the [old] variant puts all five
grows back on _mesa_realloc.

Which clone it runs on is decided by the clone's git HISTORY, not by looking
for the fix (icd_fork_history.py): a clone at or after fork 6caafb4 / 56d102b
runs it, so a later merge that puts the grows back on _mesa_realloc FAILS here
(the region no longer has the four tnlc_realloc grows) instead of skipping - the
review of 2026-12-16 found the old gate (`tnlc_realloc(` in the file) skipped
this whole test when the fix was reverted. Skips loudly for a clone before the
fix (fork master, 0.1.93 r10), or when there is no host C compiler.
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
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_compact_real.c"
REL_093 = "26d6ee5"   # fork master = ICD 0.1.93 r10: the grows with _mesa_realloc
CAND2 = "75bdf70ad3eecc18ba99825c391d8da734dab5c4"   # 0.1.105 candidate RETROGL_COMPACT2 (2 bodies)


def _fork():
    api = "src/mesa/tnl/t_array_api.c"
    c, why = ifh.pick_clone(
        CANDIDATES, ifh.AUDIT_FIXES, exists=lambda c: (c / api).is_file(),
        probe=lambda c: "tnlc_realloc(" in (c / api).read_text(errors="replace"))
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone is at or after {ifh.AUDIT_FIXES['name']} by its "
                    f"git history ({why}) - the real-compaction test did NOT run")
    return c


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the real-compaction test did NOT run")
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


def _region(api):
    """t_array_api.c from the switch to the end of tnl_compact_drawelements"""
    start = api.index("int tnl_compact_mode = -1;")
    body = _func(api, "tnl_compact_drawelements")
    end = api.index(body) + len(body)
    assert start < api.index(body), "the switch must come before the function"
    return api[start:end]


def _bodies(region):
    """the compaction's bodies: tnl_compact_drawelements (0.1.92 .. 0.1.104, and the 0.1.105
    texround candidate), or - in a tree with the 0.1.105 candidate RETROGL_COMPACT2, where that
    name dispatches - 0.1.104's renamed tnl_compact_drawelements_0104 and
    tnl_compact2_drawelements"""
    if re.search(r"^tnl_compact2_drawelements\s*\(", region, re.M):
        return ("tnl_compact_drawelements_0104", "tnl_compact2_drawelements")
    return ("tnl_compact_drawelements",)


def _grows(region):
    """the scratch grows: tnlc_grow's one, tnlc_grow_map's two (stamp, map) and one data grow
    per compaction body - four, or five with RETROGL_COMPACT2"""
    return 3 + len(_bodies(region))


def _old(region):
    """the region with 0.1.93's grows: tnlc_realloc gone, its calls (the four grows, five with
    RETROGL_COMPACT2's second body) _mesa_realloc"""
    helper = _func(region, "tnlc_realloc")
    out = region.replace(helper, "")
    n, want = out.count("tnlc_realloc("), _grows(region)
    assert n == want, f"expected the {want} grows to call tnlc_realloc, found {n}"
    return out.replace("tnlc_realloc(", "_mesa_realloc(")


def _draw_arity(region):
    """How many arguments the region hands _tnl_draw_range_elements: 8 in a tree
    with RETROGL_TNL_REUSE (branch retro3dfx-094-reuse: the key's position
    source), 5 in one without it (0.1.93, or branch retro3dfx-094-compactfix:
    the audit fixes alone). Every call must agree."""
    counts = set()
    i = region.find("_tnl_draw_range_elements(")
    while i >= 0:
        j = i + len("_tnl_draw_range_elements(")
        depth, args = 1, 1
        while depth:
            c = region[j]
            if c in "([":
                depth += 1
            elif c in ")]":
                depth -= 1
            elif c == "," and depth == 1:
                args += 1
            j += 1
        counts.add(args)
        i = region.find("_tnl_draw_range_elements(", j)
    assert len(counts) == 1 and counts <= {5, 8}, f"the region's draw calls take {sorted(counts)} arguments"
    return counts.pop()


# the harness's _tnl_draw_range_elements takes the reuse tree's eight arguments
# (it reads only the first five); a tree without the reuse switch calls it with
# five, so its calls are widened with the arguments the reuse tree passes for
# "no key" - the same function, the same five values
SHIM5 = ("#define _tnl_draw_range_elements(c, m, n, k, i) "
         "_tnl_draw_range_elements(c, m, n, k, i, NULL, 0, NULL)\n")


TU = """/* generated by tests/python/test_icd_compact_real_mesa.py from the TRUE source
 * (src/mesa/tnl/t_array_api.c, the RETROGL_TNL_COMPACT region){note} - do not edit */
#include <string.h>
#include "glheader.h"
#include "imports.h"
#include "mtypes.h"
#define tnl_compact_mode  {p}_tnl_compact_mode
#define tnl_compact_n     {p}_tnl_compact_n
#define tnl_compact_idx   {p}_tnl_compact_idx
#define tnl_compact_uniq  {p}_tnl_compact_uniq
#define tnl_compact_range {p}_tnl_compact_range
#define tnl_compact2_mode {p}_tnl_compact2_mode
#define tnl_compact2_n    {p}_tnl_compact2_n
void _tnl_draw_range_elements(GLcontext *ctx, GLenum mode, GLuint max_index,
                              GLsizei index_count, GLuint *indices,
                              const struct gl_client_array *pos, GLuint first,
                              const GLuint *src);
{shim}
{region}

GLboolean {p}_compact(GLcontext *ctx, GLenum mode, GLsizei count, const GLuint *ind)
{{
   return tnl_compact_drawelements(ctx, mode, count, ind);
}}
void {p}_reset(int mode)
{{
   memset(&tnlc, 0, sizeof tnlc);       /* forget, never free: a quarantine */
   memset(tnl_compact_n, 0, sizeof tnl_compact_n);
   tnl_compact_idx = tnl_compact_uniq = tnl_compact_range = 0;
   tnl_compact_mode = mode;
   {set2}
}}
void {p}_counters(unsigned long long *out)
{{
   int i;
   for (i = 0; i < 5; i++)
      out[i] = tnl_compact_n[i];
   out[5] = tnl_compact_idx;
   out[6] = tnl_compact_uniq;
   out[7] = tnl_compact_range;
}}
void {p}_scratch(unsigned *out)
{{
   out[0] = tnlc.eltsize;
   out[1] = tnlc.mapsize;
   out[2] = tnlc.srcsize;
}}
{report}"""

# RETROGL_COMPACT2's region: which body each run draws through (the dispatcher's switch, set by
# every reset), and - at exit - the candidate's own counters, which only its body moves
SET2 = "tnl_compact2_mode = HARNESS_COMPACT2;"
REPORT = """#include <stdio.h>
__attribute__((destructor)) static void
{p}_compact2_report(void)
{{
   printf("[{p}] RETROGL_COMPACT2=%d tnl_compact2_n %llu %llu %llu\\n", tnl_compact2_mode,
          tnl_compact2_n[0], tnl_compact2_n[1], tnl_compact2_n[2]);
}}
"""


@pytest.fixture(scope="module")
def harness_runs(tmp_path_factory):
    """[(label, the run)]: one run, or with RETROGL_COMPACT2's two bodies one per body"""
    fork, cc = _fork(), _cc()
    out = tmp_path_factory.mktemp("compact")
    api = (fork / "src/mesa/tnl/t_array_api.c").read_text(errors="replace")
    region = _region(api)
    shim = SHIM5 if _draw_arity(region) == 5 else ""
    two = len(_bodies(region)) == 2

    def extra(p):
        return dict(set2=SET2 if two else "", report=REPORT.format(p=p) if two else "")
    (out / "compact_fixed.c").write_text(TU.format(p="fixed", region=region, note="", shim=shim,
                                                   **extra("fixed")))
    (out / "compact_old.c").write_text(TU.format(
        p="old", region=_old(region), note=", with 0.1.93's _mesa_realloc grows", shim=shim,
        **extra("old")))
    imports = (fork / "src/mesa/main/imports.c").read_text(errors="replace")
    (out / "compact_realloc.inc").write_text(
        "/* generated from the TRUE source (main/imports.c) - do not edit */\n"
        + _func(imports, "_mesa_realloc") + "\n")
    inc = ["-I", str(out), "-I", str(fork / "include"), "-I", str(fork / "src/mesa"),
           "-I", str(fork / "src/mesa/main"), "-I", str(fork / "src/mesa/glapi"),
           "-I", str(fork / "src/mesa/math")]
    flags = ["-O0", "-w", "-std=gnu99", "-fcommon"]
    runs = []
    for label, defs in ((("RETROGL_COMPACT2=0", ["-DHARNESS_COMPACT2=0"]),
                         ("RETROGL_COMPACT2=1", ["-DHARNESS_COMPACT2=1"])) if two else (("", []),)):
        exe = out / ("compact" + label.replace("RETROGL_COMPACT2=", "_c2_"))
        r = subprocess.run([cc, *flags, *defs, *inc, str(HARNESS), str(out / "compact_fixed.c"),
                            str(out / "compact_old.c"), "-o", str(exe)],
                           capture_output=True, text=True)
        assert r.returncode == 0, f"the harness did not build {label}:\n{r.stderr[-3000:]}"
        runs.append((label, subprocess.run([str(exe)], capture_output=True, text=True,
                                           timeout=120)))
    return runs


def test_the_clone_still_has_the_fix():
    """The clone is at or after the fix by its history, so the four grows MUST go
    through tnlc_realloc: a tree that lost it (a merge or a rebase that took
    0.1.93's _mesa_realloc grows back) fails here by name, not only as an error
    of the harness fixture below."""
    region = _region((_fork() / "src/mesa/tnl/t_array_api.c").read_text(errors="replace"))
    code = re.sub(r"/\*.*?\*/", " ", region, flags=re.S)       # a comment may name it
    assert "tnlc_realloc(" in code and "_mesa_realloc(" not in code, \
        ("the compaction region grows with _mesa_realloc although the clone's history holds "
         "the fix (6caafb4 / 56d102b): the use-after-free on a failed grow is back")
    helper = _func(code, "tnlc_realloc")
    assert code.replace(helper, "").count("tnlc_realloc(") == _grows(code), \
        "the four grows (five with RETROGL_COMPACT2's second body)"
    for fn, n in (("tnlc_grow", 1), ("tnlc_grow_map", 2), *((b, 1) for b in _bodies(code))):
        assert _func(code, fn).count("tnlc_realloc(") == n, fn


def test_every_check_of_the_real_compaction_passes(harness_runs):
    for label, run in harness_runs:
        assert run.returncode == 0, (label, run.stdout + run.stderr)
        assert "PASSED: 0 failure(s)" in run.stdout, (label, run.stdout)


SCENARIOS = ("S1 the index list (tnlc_grow elts)", "S2 the stamp map (tnlc_grow_map stamp)",
             "S3 the remap table after the stamp grew (tnlc_grow_map map)",
             "S4 a gathered array (data[k])", "S5 a grow after a failed grow (tnlc_grow elts again)")


@pytest.mark.parametrize("line", [
    *[f"{s}: the injected malloc failure hit the grow" for s in SCENARIOS],
    *[f"[fixed] {s} fails: that draw falls back" for s in SCENARIOS],
    *[f"[fixed] {s} fails: the next draws are compacted exactly" for s in SCENARIOS],
    *[f"[fixed] {s} fails: no freed block written, none freed twice" for s in SCENARIOS],
    *[f"[old] {s} fails: the 0.1.93 grow (_mesa_realloc) leaves a freed block" for s in SCENARIOS[:4]],
    f"[old] {SCENARIOS[4]}: the 0.1.93 grow frees the freed block a second time",
    "Mesa's own range path (dense, from 0): exact",
    "rebase (dense, from vertex 5000, positions in a buffer object): exact",
    "gather: 3f positions, 2f texcoords, 4ub colours (12/8/4 bytes) copied exactly",
    "gather: 4f positions, 3f texcoords (16/12 bytes inline), 3s normals",
    "gather: positions in a buffer object at an offset",
    "gather in chunks: 7500 indices as 3 runs of whole triangles",
    "gather: a sparse triangle strip whose vertices fit one vertex buffer",
    "a sparse strip over 3000 vertices is declined",
    "the draw counters: 1 range, 1 rebased, 5 gathered in 7 chunks",
    "the sums count the rebased and gathered draws only",
    "RETROGL_TNL_COMPACT=0 declines",
    "no block freed that the allocator never handed out",
])
def test_each_check_ran_and_passed(harness_runs, line):
    for label, run in harness_runs:
        hits = [ln for ln in run.stdout.splitlines() if line in ln]
        assert hits, f"check not run{' with ' + label if label else ''}: {line}\n{run.stdout}"
        assert all(h.startswith("ok ") for h in hits), (label, "\n".join(hits))


def test_each_run_drew_through_the_body_it_names(harness_runs):
    """With RETROGL_COMPACT2's two bodies, the =0 run must have drawn through 0.1.104's (the
    candidate's counters untouched, in both variants) and the =1 run through the candidate's
    (its gathers counted) - or the two runs would prove one body twice. A one-body tree runs
    once and prints no such counts. The number of runs is the tree's number of bodies, so a
    two-body tree can never be proven by one run."""
    region = _region((_fork() / "src/mesa/tnl/t_array_api.c").read_text(errors="replace"))
    if len(_bodies(region)) == 1:
        assert [label for label, _ in harness_runs] == [""], "a one-body tree runs once"
        assert "tnl_compact2_n" not in harness_runs[0][1].stdout
        return
    assert [label for label, _ in harness_runs] == ["RETROGL_COMPACT2=0", "RETROGL_COMPACT2=1"], \
        "a run per body"
    for label, run in harness_runs:
        mode = int(label[-1])
        for v in ("fixed", "old"):
            m = re.search(r"^\[%s\] RETROGL_COMPACT2=(-?\d+) tnl_compact2_n (\d+) (\d+) (\d+)$" % v,
                          run.stdout, re.M)
            assert m, (label, v, run.stdout[-2000:])
            n = [int(x) for x in m.groups()[1:]]
            assert int(m.group(1)) == mode, (label, v, m.group(0))
            if mode == 0:
                assert n == [0, 0, 0], f"{v}: the candidate's body ran under {label}: {m.group(0)}"
            else:
                assert n[0] + n[1] > 0, f"{v}: no gather through the candidate's body: {m.group(0)}"


def test_the_old_variant_is_0193s_grows():
    """The 'old' translation unit must BE 0.1.93's grows, or showing it wrong
    proves nothing: its tnlc_grow and tnlc_grow_map are the release's text."""
    fork = _fork()
    r = subprocess.run(["git", "-C", str(fork), "show", f"{REL_093}:src/mesa/tnl/t_array_api.c"],
                       capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"the clone's git history has no {REL_093} - the old-variant check did NOT run")
    region = _region((fork / "src/mesa/tnl/t_array_api.c").read_text(errors="replace"))
    old = _old(region)
    for fn in ("tnlc_grow", "tnlc_grow_map"):
        assert _func(old, fn) == _func(r.stdout, fn), f"{fn} is not 0.1.93's"
    grow = re.compile(r"GLubyte \*q = \(GLubyte \*\) _mesa_realloc\(tnlc\.data\[k\], "
                      r"tnlc\.datasize\[k\], esz \* lim\);")
    assert grow.search(old) and grow.search(r.stdout), "the data grow is 0.1.93's"
    if len(_bodies(region)) == 2:
        # RETROGL_COMPACT2's own data grow, put back on _mesa_realloc too
        assert re.search(r"GLubyte \*q = \(GLubyte \*\) _mesa_realloc\(tnlc\.data\[kk\], "
                         r"tnlc\.datasize\[kk\], esz \* lim\);",
                         _func(old, "tnl_compact2_drawelements")), "the candidate's data grow"


def test_the_grows_follow_the_compaction_bodies():
    """_old() and the grow count follow the tree, read from git whatever the clone has checked
    out: the 0.1.105 candidate RETROGL_COMPACT2 has two bodies and five grows, all put back on
    _mesa_realloc; a body that lost its tnlc_realloc grow is refused, not run; 0.1.93 has one."""
    fork = _fork()

    def show(ref):
        r = subprocess.run(["git", "-C", str(fork), "show", f"{ref}:src/mesa/tnl/t_array_api.c"],
                           capture_output=True, text=True)
        if r.returncode:
            pytest.skip(f"the clone's object store has no {ref[:8]} - the bodies check did NOT run")
        return r.stdout
    c2 = _region(show(CAND2))
    assert _bodies(c2) == ("tnl_compact_drawelements_0104", "tnl_compact2_drawelements")
    assert _grows(c2) == 5
    old = _old(c2)
    assert "tnlc_realloc(" not in old and old.count("_mesa_realloc(") == 5
    grow = "(GLubyte *) tnlc_realloc(tnlc.data[kk], tnlc.datasize[kk], esz * lim);"
    assert c2.count(grow) == 1
    with pytest.raises(AssertionError, match="expected the 5 grows"):
        _old(c2.replace(grow, "(GLubyte *) _mesa_realloc(tnlc.data[kk], tnlc.datasize[kk], "
                              "esz * lim);"))
    assert _bodies(_region(show(REL_093))) == ("tnl_compact_drawelements",)


def test_the_draw_arity_follows_the_tree():
    """The shim is chosen from the region itself: five arguments in 0.1.93 r10
    (and in retro3dfx-094-compactfix), eight where RETROGL_TNL_REUSE keys the
    draws - so the harness runs the true code of whichever branch lands."""
    fork = _fork()
    api = (fork / "src/mesa/tnl/t_array_api.c").read_text(errors="replace")
    reuse = (fork / "src/mesa/tnl/t_reuse.h").is_file()
    assert _draw_arity(_region(api)) == (8 if reuse else 5)
    r = subprocess.run(["git", "-C", str(fork), "show", f"{REL_093}:src/mesa/tnl/t_array_api.c"],
                       capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"the clone's git history has no {REL_093} - the 0.1.93 arity check did NOT run")
    assert _draw_arity(_region(r.stdout)) == 5
    with pytest.raises(AssertionError, match="arguments"):
        _draw_arity("_tnl_draw_range_elements(a, b, c, d, e);\n_tnl_draw_range_elements(a, b, c, d, e, f, g, h);")
