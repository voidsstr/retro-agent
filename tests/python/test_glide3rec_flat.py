"""GLIDE3REC_FLAT=1: the recording fake glide3x's mode for ICD 0.1.108-defer's RETROGL_DEFER (clean-room
lane, our evidence tools: voodoo-cleanroom/tools/glide3rec_gen.py and glide3pal_gen.py, MIT as the ICD).

RETROGL_DEFER=<bytes> (lever D) splits a long GR_TRIANGLES list into a head it makes at once and a tail it
holds. The strict recorders hash every grDrawVertexArray call's header, so they cannot compare a run with
the lever on against one with it off: in perf_1224/icd0108/logs/defer/wine/cmp_W1_W7_strict.txt, 31 of
the nv10s5 harness's 42 arms DIFFER. With GLIDE3REC_FLAT=1 (exactly "1", read once), both recorders
leave a GR_TRIANGLES grDrawVertexArray's header out of the vertex hash, and fold the state in only at the
first draw after a state call, together with the vertex count that draw starts at. Every probe that says
lever D draws what 0.1.108-int draws rests on that mode, so here, for each recorder, compiled natively
from what its generator emits and driven by a small C program:

  (a) unset (or any value but "1"), the recorder is the old one: every scenario hashes as the generator
      at its last commit (glide3rec_gen.py 845cfa79, glide3pal_gen.py 4fc1926e) hashes it;
  (b) the old recorder sees the split - the old value - and FLAT does not: a list of 6 vertices and the
      same 6 vertices as two lists of 3 hash the same, and calls are still counted;
  (c) FLAT still sees what lever D must not change: a list made after a state call it should precede
      (the vertex count at the fold differs), a changed vertex, a split strip (strips keep their
      headers), a grDrawTriangle in place of a list; the palette recorder also folds its texture state
      at each step's first draw.

GLIDE3REC_FLAT_TOOLS=<dir> tests the two generators in <dir> instead of the repo's (the mutation check:
perf_1224/icd0108/logs/tools/glide3rec_flat_mutants.py). Nothing here starts Wine or touches a box.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(os.environ.get("GLIDE3REC_FLAT_TOOLS") or (ROOT / "voodoo-cleanroom" / "tools"))
ICD = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/tnlreuse_1216/opengl32_retail_v0.1.94_tnlreuse_dfce8fe3.dll"
# each generator's last commit before the FLAT mode (unchanged between this worktree's base and master)
OLD = {"rec": ("845cfa79da1fded68fb9057ecd5b1519947b0620", "glide3rec_gen.py", "glide3rec.c"),
       "pal": ("4fc1926ebca3005b8b169130a3e18761db0d7512", "glide3pal_gen.py", "glide3pal.c")}

# the two drivers: the generated recorder #included, a vertex layout of XY (8 bytes) and Q (4), 12
# vertices, and one scenario per run (argv[1]); each report() prints one line of key=value
DRIVER_HEAD = r"""
#include <stdio.h>
#include <string.h>
#include "%s"
typedef struct { float x, y, q, pad; } V;
static V v[12];
static void *p[12];
static int info[4] = { 8, 8, 0, 5 };
static unsigned table[256];
#define DVA(mode, n, first) grDrawVertexArray((mode), (n), &p[first])
#define T(a, b, c) grDrawTriangle(p[a], p[b], p[c])
"""
DRIVER_REC = r"""
#define STATE() (void) grDepthMask(1)
#define PAL() STATE()
static void report(void)
{
   unsigned long long hh, ss;
   unsigned long nv, nc, nd;
   stubrec_report(&hh, &nv, &nc);
   stubrec_state(&ss, &nd);
   printf("h=%016llx sh=%016llx nv=%lu nc=%lu nd=%lu\n", hh, ss, nv, nc, nd);
}
"""
DRIVER_PAL = r"""
#define STATE() grTexSource(0, 0x1000, 3, info)
#define PAL() grTexDownloadTable(0x2, table)
static void report(void)
{
   unsigned long long vv, tt;
   unsigned long nv, nc, dl;
   palrec_report(&vv, &tt, &nv, &nc, &dl);
   printf("h=%016llx sh=%016llx nv=%lu nc=%lu dl=%lu\n", vv, tt, nv, nc, dl);
}
"""
DRIVER_MAIN = r"""
int main(int argc, char **argv)
{
   const char *s = argc > 1 ? argv[1] : "";
   int i;
   for (i = 0; i < 12; i++) {
      v[i].x = (float) i; v[i].y = (float) (2 * i + 1); v[i].q = 1.0f; v[i].pad = 0.0f;
      p[i] = &v[i];
   }
   for (i = 0; i < 256; i++)
      table[i] = 0x010101u * (unsigned) i;
   grVertexLayout(0x01, 0, 1);              /* GR_PARAM_XY */
   grVertexLayout(0x04, 8, 1);              /* GR_PARAM_Q */
   if (!strcmp(s, "one")) DVA(6, 6, 0);                               /* GR_TRIANGLES */
   else if (!strcmp(s, "split")) { DVA(6, 3, 0); DVA(6, 3, 3); }      /* lever D's head and tail */
   else if (!strcmp(s, "moved_ok")) { DVA(6, 6, 0); STATE(); T(6, 7, 8); }
   else if (!strcmp(s, "split_ok")) { DVA(6, 3, 0); DVA(6, 3, 3); STATE(); T(6, 7, 8); }
   else if (!strcmp(s, "moved_bad")) { DVA(6, 3, 0); STATE(); DVA(6, 3, 3); T(6, 7, 8); }
   else if (!strcmp(s, "pal_ok")) { DVA(6, 6, 0); PAL(); T(6, 7, 8); }
   else if (!strcmp(s, "pal_bad")) { DVA(6, 3, 0); PAL(); DVA(6, 3, 3); T(6, 7, 8); }
   else if (!strcmp(s, "vchanged")) { v[4].x += 0.5f; DVA(6, 6, 0); }
   else if (!strcmp(s, "strip_one")) DVA(4, 6, 0);                    /* GR_TRIANGLE_STRIP */
   else if (!strcmp(s, "strip_split")) { DVA(4, 3, 0); DVA(4, 3, 3); }
   else if (!strcmp(s, "tri")) T(0, 1, 2);
   else if (!strcmp(s, "list")) DVA(6, 3, 0);
   else if (!strcmp(s, "two_steps")) { DVA(6, 6, 0); report(); DVA(6, 6, 0); }
   else { fprintf(stderr, "unknown scenario %s\n", s); return 2; }
   report();
   return 0;
}
"""
SCENARIOS = ("one", "split", "moved_ok", "split_ok", "moved_bad", "pal_ok", "pal_bad", "vchanged",
             "strip_one", "strip_split", "tri", "list", "two_steps")
KINDS = ("rec", "pal")


def _generate(gen, out):
    r = subprocess.run(["python3", "-I", str(gen), str(ICD), str(out)], capture_output=True, text=True,
                       timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]


def _build(src_dir, kind):
    c = src_dir / OLD[kind][2]
    assert c.is_file(), f"the generator wrote no {c.name}"
    drv = src_dir / "drv.c"
    drv.write_text(DRIVER_HEAD % c.name + (DRIVER_REC if kind == "rec" else DRIVER_PAL) + DRIVER_MAIN)
    exe = src_dir / "drv"
    r = subprocess.run([shutil.which("cc"), "-O1", "-w", "-D__stdcall=", "-D__cdecl=", "-o", str(exe),
                        str(drv)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    return exe


@pytest.fixture(scope="module")
def drivers(tmp_path_factory):
    """{(kind, 'new'|'old'): driver exe}"""
    for tool in ("i686-w64-mingw32-objdump", "cc", "git"):
        if not shutil.which(tool):
            pytest.skip(f"no {tool} - the FLAT recorder checks did NOT run")
    if not ICD.is_file():
        pytest.skip(f"{ICD} is absent - the FLAT recorder checks did NOT run")
    if not (ROOT / ".git").exists():
        pytest.skip("this checkout is not a git work tree - the old generators cannot be read, NOT checked")
    work = tmp_path_factory.mktemp("glide3rec_flat")
    out = {}
    for kind, (rev, gen, _) in OLD.items():
        old_src = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:voodoo-cleanroom/tools/{gen}"],
                                 capture_output=True, text=True)
        if old_src.returncode != 0:
            pytest.skip(f"commit {rev[:8]} is not in this clone - the old {gen} was NOT compared")
        (work / "old").mkdir(exist_ok=True)
        (work / "old" / gen).write_text(old_src.stdout)
        for age, g in (("new", TOOLS / gen), ("old", work / "old" / gen)):
            d = work / f"{kind}-{age}"
            d.mkdir()
            _generate(g, d)
            out[(kind, age)] = _build(d, kind)
    return out


def run(exe, scenario, flat=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GLIDE3REC_")}
    if flat is not None:
        env["GLIDE3REC_FLAT"] = flat
    r = subprocess.run([str(exe), scenario], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (scenario, r.stderr)
    lines = r.stdout.splitlines()
    return [dict(kv.split("=", 1) for kv in ln.split()) for ln in lines]


def one(exe, scenario, flat=None):
    res = run(exe, scenario, flat)
    assert len(res) == (2 if scenario == "two_steps" else 1), res
    return res[-1]


# ---- (a) unset is the old recorder ----------------------------------------------------------------
@pytest.mark.parametrize("kind", KINDS)
def test_unset_or_any_other_value_is_the_old_recorder(drivers, kind):
    new, old = drivers[(kind, "new")], drivers[(kind, "old")]
    for s in SCENARIOS:
        want = run(old, s)
        assert run(new, s) == want, s                      # unset: the old hashes and counts
        for other in ("0", "", "true", "11", " 1"):          # only exactly "1" turns it on
            assert run(new, s, other) == want, (s, other)
        assert run(old, s, "1") == want, s                 # the old recorder has no such mode
    # and "1" does turn it on: the split scenario is where the two differ
    assert run(new, "split", "1") != run(old, "split")


# ---- (b) the split ------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", KINDS)
def test_the_old_recorder_sees_the_split_and_flat_does_not(drivers, kind):
    new, old = drivers[(kind, "new")], drivers[(kind, "old")]
    a, b = one(old, "one"), one(old, "split")
    assert a["h"] != b["h"], "the old recorder hashes the list headers - the split must show there"
    assert a["sh"] != b["sh"]                              # a second draw folds the state again
    a, b = one(new, "one", "1"), one(new, "split", "1")
    assert (a["h"], a["sh"], a["nv"]) == (b["h"], b["sh"], b["nv"]), (a, b)
    assert (a["nc"], b["nc"]) == ("1", "2")                # the calls are still counted
    # lever D's correct stream (split, then the state call) is the unsplit one; strictly it is not
    a, b = one(new, "moved_ok", "1"), one(new, "split_ok", "1")
    assert (a["h"], a["sh"]) == (b["h"], b["sh"]), (a, b)
    a, b = one(old, "moved_ok"), one(old, "split_ok")
    assert a["h"] != b["h"] and a["sh"] != b["sh"]


# ---- (c) what FLAT must still see -----------------------------------------------------------------
@pytest.mark.parametrize("kind", KINDS)
def test_flat_sees_a_list_made_after_a_state_call_it_precedes(drivers, kind):
    new = drivers[(kind, "new")]
    for ok, bad in (("moved_ok", "moved_bad"), ("pal_ok", "pal_bad")):
        a, b = one(new, ok, "1"), one(new, bad, "1")
        assert a["h"] == b["h"], "the same vertices in the same order - only the state hash can tell"
        assert a["sh"] != b["sh"], f"{bad}: a list made after the state call it precedes does not show"
    # the palette recorder's PAL() is a palette download, its STATE() a texture source; the state
    # recorder's PAL() is the same state call as STATE()
    if kind == "rec":
        assert one(new, "pal_bad", "1") == one(new, "moved_bad", "1")


@pytest.mark.parametrize("kind", KINDS)
def test_flat_still_sees_vertices_strips_and_triangles(drivers, kind):
    new = drivers[(kind, "new")]
    assert one(new, "one", "1")["h"] != one(new, "vchanged", "1")["h"], "a changed vertex"
    assert one(new, "strip_one", "1")["h"] != one(new, "strip_split", "1")["h"], "strips keep their headers"
    assert one(new, "tri", "1")["h"] != one(new, "list", "1")["h"], "grDrawTriangle keeps its header"
    # the same holds unset (the old recorder sees each too)
    old = drivers[(kind, "old")]
    for a, b in (("one", "vchanged"), ("strip_one", "strip_split"), ("tri", "list")):
        assert one(old, a)["h"] != one(old, b)["h"], (a, b)


def test_the_palette_recorder_folds_its_state_at_each_steps_first_draw(drivers):
    new, old = drivers[("pal", "new")], drivers[("pal", "old")]
    for exe, flat in ((new, "1"), (new, None), (old, None)):
        s1, s2 = run(exe, "two_steps", flat)
        assert s1 == s2, (flat, s1, s2)                   # a fresh step hashes as the first did
        assert s1["sh"] != "%016x" % 1469598103934665603, "the step folded no texture state at all"
