"""voodoo-cleanroom ICD 0.1.105 candidate RETROGL_COMPACT2: the compaction hands
Mesa EXACTLY 0.1.104's draws, run as the TRUE code of both (fork retro3dfx-gl,
src/mesa/tnl/t_array_api.c).

RETROGL_TNL_COMPACT (0.1.92+) compacts every unlocked glDrawElements: it finds the
index range and the unique vertices, then draws through Mesa's own range path,
rebases the arrays to the smallest index, or gathers the vertices it uses into
scratch. On .124 DOOM 3's timedemo spent 8.05 % of its samples there (perf_1221/
d3stk). The candidate (branch retro3dfx-0105-compact2) does the same work in fewer
passes over memory - one pass for the range, the unique count and the one-chunk
numbering, a gather that copies every array in prefetched blocks, and only the
enabled arrays saved - and must keep every draw byte-identical. RETROGL_COMPACT2=0
runs 0.1.104's function, kept verbatim under another name.

This test reads BOTH regions verbatim with `git show` - 0.1.104's from 372aa8a
(retro3dfx-0104, the build of c8a1f86d), the candidate's from its branch
retro3dfx-0105-compact2 (local or origin/, whichever holds 75bdf70 - the
counters [3]/[4] on top of the 0.1.105-compact2 build tag 472d311, the build of
aef9f5ec; else 75bdf70 itself) - compiles them natively against the
candidate's own Mesa headers (exported from it; the headers are the same at
both refs) into three translation units (0.1.104, the candidate, the candidate
with RETROGL_COMPACT2=0) and runs tests/native/harness/icd_compact2_real.c over
them. Every draw's every call to _tnl_draw_range_elements (mode, nverts, count,
every element, the reuse-key arguments, every array's fields and its nverts
elements, and the rest of ctx->Array), answer, counters, scratch sizes and
allocations are compared byte for byte, and all of ctx->Array after each draw
against itself before it. The candidate's own counters (tnl_compact2_n: gathers
drawn from the one pass's numbering / chunk by chunk, passes re-run after the map
grew, draws whose numbering Mesa's range path or a REBASE threw away, and their
indices) are not in 0.1.104, so each draw's five deltas are checked against a
model of the draw instead. The draws: ~37,000 random ones (1,500 scenarios, with
vertex-buffer sizes 3000, 1000, 999, 300, 96, 50, 33), DOOM 3's vertex layout
(60-byte interleaved vertices, a separate light vector, 16-byte shadow-volume
positions, client memory and buffer objects, from 0 and from a base), the map
growing in every way (an index past it first, in the middle, last, two past it,
its last entry, a wrap at the restart, a failing grow at either block, other
modes, past 4M), every subset of the 14 arrays beside the position at every
element size from 1 to 32 bytes, an unknown array type at each of the 15
places, empty and one-index draws cold and warm, every primitive mode past the
vertex-buffer size, the 4M limit, the generation wrap, and every allocation of
six scenarios failed in turn - ~92,000 draws in all.

Then it MUTATES the candidate and checks the harness notices: a different vertex
order, a stale stamp in the chunk loop, an array left unrestored, a REBASE off by
one, a wrong gather size, a different map grow, a generation wrap without its
clear, the 4M limit moved or checked after the grow, a restart that keeps its
count, grows for the wrong index or draws after a failed grow, the arrays'
scratch grown in another order, an unknown type let through, one-chunk numbering
up to the vertex-buffer size, a disabled array or ctx->Array's state touched, a
dropped counter, and a thrown numbering not counted on a REBASE, counted for a
draw the pass did not number, for a gather or for a declined draw, or counted by
its unique vertices, all FAIL; three prefetch-only changes PASS.

It reads the refs from a clone's object store and never its checkout, so it
runs whatever branch the clones are on - and SKIPS LOUDLY when no clone has both
(fetch the fork) or there is no host C compiler.
"""
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CLONES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl",
          fss.MAIN_CR / "build/retro3dfx-gl")
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_compact2_real.c"
BASE_REF = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"   # retro3dfx-0104: ICD 0.1.104 (c8a1f86d)
CAND_BRANCH = "retro3dfx-0105-compact2"
CAND_PIN = "75bdf70ad3eecc18ba99825c391d8da734dab5c4"   # its counters [3]/[4]: the DLL aef9f5ec
API = "src/mesa/tnl/t_array_api.c"
HEADERS = ("include", "src/mesa/main", "src/mesa/glapi", "src/mesa/math")
SCENARIOS = 1500                              # the full run's random scenarios
MUTANT_SCENARIOS = 300


def _clone():
    """(clone, the candidate's ref): the branch, local or origin/, when it holds the pin (it
    may have moved on), else the pin itself"""
    for c in CLONES:
        if not ((c / ".git").exists() and fss.has_ref(c, BASE_REF)):
            continue
        for ref in (CAND_BRANCH, "origin/" + CAND_BRANCH, CAND_PIN):
            if fss.has_ref(c, ref) and fss.has_ref(c, CAND_PIN) and \
                    fss.is_ancestor(c, CAND_PIN, ref):
                return c, ref
    pytest.skip(f"no retro3dfx-gl clone has both {BASE_REF[:8]} and {CAND_PIN[:8]} (git -C "
                f"<clone> fetch origin) - the RETROGL_COMPACT2 exactness test did NOT run")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the RETROGL_COMPACT2 exactness test did NOT run")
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
    """t_array_api.c from the switch to the end of tnl_compact_drawelements (in the
    candidate: the dispatcher, after 0.1.104's function and the new passes)"""
    start = api.index("int tnl_compact_mode = -1;")
    body = _func(api, "tnl_compact_drawelements")
    end = api.index(body) + len(body)
    assert start < api.index(body), "the switch must come before the function"
    return api[start:end]


TU = """/* generated by tests/python/test_icd_compact2_real_mesa.py from the TRUE source
 * ({ref}:src/mesa/tnl/t_array_api.c, the RETROGL_TNL_COMPACT region){note} - do not edit */
#include <string.h>
#include "glheader.h"
#include "imports.h"
#include "mtypes.h"
#define tnl_compact_mode   {p}_tnl_compact_mode
#define tnl_compact_n      {p}_tnl_compact_n
#define tnl_compact_idx    {p}_tnl_compact_idx
#define tnl_compact_uniq   {p}_tnl_compact_uniq
#define tnl_compact_range  {p}_tnl_compact_range
#define tnl_compact2_mode  {p}_tnl_compact2_mode
#define tnl_compact2_n     {p}_tnl_compact2_n
void _tnl_draw_range_elements(GLcontext *ctx, GLenum mode, GLuint max_index,
                              GLsizei index_count, GLuint *indices,
                              const struct gl_client_array *pos, GLuint first,
                              const GLuint *src);
{region}

typedef char {p}_sixteen_arrays[(TNLC_NARR == 16) ? 1 : -1];

GLboolean {p}_compact(GLcontext *ctx, GLenum mode, GLsizei count, const GLuint *ind)
{{
   return tnl_compact_drawelements(ctx, mode, count, ind);
}}
void {p}_modes(int compact, int compact2)
{{
   tnl_compact_mode = compact;
   {set2}
}}
/* end of a scenario: every scratch block back to the allocator, all forgotten */
void {p}_release(void)
{{
   int k;
   _mesa_free(tnlc.stamp);
   _mesa_free(tnlc.map);
   _mesa_free(tnlc.src);
   _mesa_free(tnlc.elts);
   for (k = 0; k < TNLC_NARR; k++)
      _mesa_free(tnlc.data[k]);
   memset(&tnlc, 0, sizeof tnlc);
   memset(tnl_compact_n, 0, sizeof tnl_compact_n);
   tnl_compact_idx = tnl_compact_uniq = tnl_compact_range = 0;
   {reset2}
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
void {p}_counters2(unsigned long long *out)
{{
   {get2}
}}
void {p}_setgen(unsigned g)
{{
   tnlc.gen = g;
}}
unsigned {p}_getgen(void)
{{
   return tnlc.gen;
}}
void {p}_scratch(unsigned *out)
{{
   int k;
   out[0] = tnlc.eltsize;
   out[1] = tnlc.mapsize;
   out[2] = tnlc.srcsize;
   for (k = 0; k < TNLC_NARR; k++)
      out[3 + k] = tnlc.datasize[k];
}}
"""

BASE_EXTRA = dict(set2="(void) compact2;", reset2="",
                  get2="out[0] = out[1] = out[2] = out[3] = out[4] = 0;")
CAND_EXTRA = dict(set2="tnl_compact2_mode = compact2;",
                  reset2="memset(tnl_compact2_n, 0, sizeof tnl_compact2_n);",
                  get2="out[0] = tnl_compact2_n[0]; out[1] = tnl_compact2_n[1]; "
                       "out[2] = tnl_compact2_n[2]; out[3] = tnl_compact2_n[3]; "
                       "out[4] = tnl_compact2_n[4];")


def _tu(p, ref, region, extra, note=""):
    return TU.format(p=p, ref=ref, region=region, note=note, **extra)


# the counter block (75bdf70) on Mesa's range path and in a REBASE
_COUNT = ("      if (numbered) {           /* the one pass numbered for nothing */\n"
          "         tnl_compact2_n[3]++;\n         tnl_compact2_n[4] += n;\n      }\n")

# (name, the text once in the candidate's region, its replacement, the harness must FAIL)
MUTATIONS = [
    ("map order: the one pass's vertices numbered last to first",
     "         tnlc_gather2(g, ne, pf, npf, tnlc.src, uniq);\n",
     "         {\n"
     "            GLuint j_, t_;\n"
     "            for (j_ = 0; j_ < uniq / 2; j_++) {\n"
     "               t_ = tnlc.src[j_];\n"
     "               tnlc.src[j_] = tnlc.src[uniq - 1 - j_];\n"
     "               tnlc.src[uniq - 1 - j_] = t_;\n"
     "            }\n"
     "            for (j_ = 0; j_ < n; j_++)\n"
     "               tnlc.elts[j_] = uniq - 1 - tnlc.elts[j_];\n"
     "         }\n"
     "         tnlc_gather2(g, ne, pf, npf, tnlc.src, uniq);\n", True),
    ("a stale stamp: the chunk loop keeps the one pass's generation",
     "            gen = tnlc_next_gen();\n", "", True),
    ("an array left unrestored: the last enabled one",
     "   for (e = 0; e < ne; e++)\n      *ea[e] = saved[e];\n",
     "   for (e = 0; e + 1 < ne; e++)\n      *ea[e] = saved[e];\n", True),
    ("REBASE off by one",
     "         elts[i] = ind[i] - minv;\n", "         elts[i] = ind[i] - minv + 1;\n", True),
    ("a gather size: 12-byte elements copied as 8",
     "         case 12: TNLC_GATHER2(12); break;", "         case 12: TNLC_GATHER2(8); break;",
     True),
    ("the map grown one vertex larger than 0.1.104 grows it",
     "      if (!tnlc_grow_map(maxv + 1))\n         return GL_FALSE;\n      tnl_compact2_n[2]++;",
     "      if (!tnlc_grow_map(maxv + 2))\n         return GL_FALSE;\n      tnl_compact2_n[2]++;",
     True),
    ("the generation wrap without its clear",
     "   if (++tnlc.gen == 0) {\n      for (i = 0; i < tnlc.mapsize; i++)\n"
     "         tnlc.stamp[i] = 0;\n      tnlc.gen = 1;\n   }\n   return tnlc.gen;",
     "   if (++tnlc.gen == 0)\n      tnlc.gen = 1;\n   (void) i;\n   return tnlc.gen;", True),
    ("the 4M-vertex limit raised to 8M",
     "#define TNLC_VMAX (1u << 22)", "#define TNLC_VMAX (1u << 23)", True),
    ("a restarted pass that keeps the aborted pass's unique count",
     "      minv = ~0u;\n      maxv = 0;\n      uniq = 0;\n      if (numbered) {",
     "      minv = ~0u;\n      maxv = 0;\n      if (numbered) {", True),
    ("a restarted counting pass (not numbering) that keeps the aborted pass's unique count",
     "   for (;;) {\n      GLuint *const stamp = tnlc.stamp;\n      gen = tnlc_next_gen();\n"
     "      vlim = tnlc.mapsize < TNLC_VMAX ? tnlc.mapsize : TNLC_VMAX;\n      minv = ~0u;\n"
     "      maxv = 0;\n      uniq = 0;\n      if (numbered) {\n",
     "   uniq = 0;\n   for (;;) {\n      GLuint *const stamp = tnlc.stamp;\n"
     "      gen = tnlc_next_gen();\n"
     "      vlim = tnlc.mapsize < TNLC_VMAX ? tnlc.mapsize : TNLC_VMAX;\n      minv = ~0u;\n"
     "      maxv = 0;\n      if (numbered) {\n         uniq = 0;\n", True),
    ("a counter: the one-chunk gather's chunk not counted",
     "         tnl_compact_n[4]++;\n         tnl_compact2_n[0]++;\n",
     "         tnl_compact2_n[0]++;\n", True),
    ("a restart's failed map grow drawn anyway (0.1.104 declines)",
     "      if (!tnlc_grow_map(maxv + 1))\n         return GL_FALSE;\n      tnl_compact2_n[2]++;",
     "      if (!tnlc_grow_map(maxv + 1))\n         continue;\n      tnl_compact2_n[2]++;", True),
    ("the 4M-vertex limit checked after the map grew",
     "      if (maxv >= TNLC_VMAX)\n         return GL_FALSE;\n"
     "      if (!tnlc_grow_map(maxv + 1))\n         return GL_FALSE;\n",
     "      if (!tnlc_grow_map(maxv + 1))\n         return GL_FALSE;\n"
     "      if (maxv >= TNLC_VMAX)\n         return GL_FALSE;\n", True),
    ("a restart that grows the map for the index that stopped the pass, not the largest",
     "      for (i = 0; i < n; i++) {\n         const GLuint v = ind[i];\n"
     "         if (v < minv) minv = v;\n         if (v > maxv) maxv = v;\n      }\n"
     "      if (maxv >= TNLC_VMAX)",
     "      maxv = ind[i];\n      if (maxv >= TNLC_VMAX)", True),
    ("the arrays' scratch grown in the reverse order",
     "      for (e = 0; e < ne; e++) {\n         const GLuint kk = ek[e];",
     "      for (e = ne; e-- > 0; ) {\n         const GLuint kk = ek[e];", True),
    ("an unknown array type let through when it is the last array",
     "      if (!tnlc_type_size(a[k]->Type))\n         return GL_FALSE;\n      ea[ne] = a[k];",
     "      if (!tnlc_type_size(a[k]->Type) && k + 1 != na)\n         return GL_FALSE;\n"
     "      ea[ne] = a[k];", True),
    ("one-chunk numbering up to the vertex-buffer size, not its last whole triangle",
     "   numbered = (mode != GL_TRIANGLES || n <= (lim / 3) * 3)",
     "   numbered = (mode != GL_TRIANGLES || n <= lim)", True),
    ("a disabled array's pointer moved by a REBASE",
     "      tnl_compact_n[1]++;\n      tnl_compact_idx += n;\n      tnl_compact_uniq += uniq;\n"
     "      tnl_compact_range += range;\n" + _COUNT + "      _tnl_draw_range_elements(ctx, "
     "mode, range, count, elts, &saved[0], minv, NULL);",
     "      for (k = 0; k < na; k++)\n         if (!a[k]->Enabled)\n"
     "            a[k]->Ptr = (const GLubyte *) a[k]->Ptr + 1;\n"
     "      tnl_compact_n[1]++;\n      tnl_compact_idx += n;\n      tnl_compact_uniq += uniq;\n"
     "      tnl_compact_range += range;\n" + _COUNT + "      _tnl_draw_range_elements(ctx, "
     "mode, range, count, elts, &saved[0], minv, NULL);", True),
    ("a counter: a REBASE's thrown numbering not counted",
     "      tnl_compact_range += range;\n" + _COUNT
     + "      _tnl_draw_range_elements(ctx, mode, range, count, elts, &saved[0], minv, NULL);",
     "      tnl_compact_range += range;\n"
     "      _tnl_draw_range_elements(ctx, mode, range, count, elts, &saved[0], minv, NULL);",
     True),
    ("a counter: the range path counted whether or not the pass numbered",
     _COUNT + "      _tnl_draw_range_elements(ctx, mode, maxv + 1,",
     "      {\n         tnl_compact2_n[3]++;\n         tnl_compact2_n[4] += n;\n      }\n"
     "      _tnl_draw_range_elements(ctx, mode, maxv + 1,", True),
    ("a counter: the thrown numbering's unique vertices counted, not its indices",
     "         tnl_compact2_n[4] += n;\n      }\n      _tnl_draw_range_elements(ctx, mode, maxv + 1,",
     "         tnl_compact2_n[4] += uniq;\n      }\n"
     "      _tnl_draw_range_elements(ctx, mode, maxv + 1,", True),
    ("a counter: a gather from the one pass's numbering counted as thrown",
     "         tnl_compact2_n[0]++;\n",
     "         tnl_compact2_n[0]++;\n         tnl_compact2_n[3]++;\n"
     "         tnl_compact2_n[4] += n;\n", True),
    ("a counter: a numbered draw declined for an unknown array type counted as thrown",
     "      if (!tnlc_type_size(a[k]->Type))\n         return GL_FALSE;\n      ea[ne] = a[k];",
     "      if (!tnlc_type_size(a[k]->Type)) {\n         if (numbered) {\n"
     "            tnl_compact2_n[3]++;\n            tnl_compact2_n[4] += n;\n         }\n"
     "         return GL_FALSE;\n      }\n      ea[ne] = a[k];", True),
    ("ctx->Array's state touched by a one-chunk gather",
     "         tnl_compact2_n[0]++;\n",
     "         tnl_compact2_n[0]++;\n         ctx->Array.NewState |= 0x40000000u;\n", True),
    ("prefetch only: every array its own stream",
     "         if (nhi - nlo < sb) {  /* one vertex holds both */",
     "         if (0) {  /* one vertex holds both */", False),
    ("prefetch only: no prefetch at all",
     "#define TNLC_PREFETCH(addr) __builtin_prefetch((const void *) (addr))\n",
     "#define TNLC_PREFETCH(addr) ((void) (addr))\n", False),
    ("prefetch only: the block being copied instead of the next",
     "         tnlc_prefetch(pf, npf, src, j1, nv - j1 > TNLC_BLK ? j1 + TNLC_BLK : nv);\n",
     "         tnlc_prefetch(pf, npf, src, j0, j1);\n", False),
]


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    (clone, cand_ref), cc = _clone(), _cc()
    out = tmp_path_factory.mktemp("compact2")
    base_api = fss.show(clone, BASE_REF, API)
    cand_api = fss.show(clone, cand_ref, API)
    r = subprocess.run(["git", "-C", str(clone), "diff", "--quiet", BASE_REF, cand_ref, "--",
                        *HEADERS], capture_output=True)
    assert r.returncode == 0, (f"the Mesa headers differ between {BASE_REF} and {cand_ref}: "
                               "both regions are compiled against one set, so they must not")
    hdr = fss.export_tree(clone, cand_ref, out / "hdr", HEADERS)
    base, cand = _region(base_api), _region(cand_api)
    tus = {"base": _tu("base", BASE_REF, base, BASE_EXTRA),
           "cand": _tu("cand", cand_ref, cand, CAND_EXTRA),
           "coff": _tu("coff", cand_ref, cand, CAND_EXTRA,
                       ", run with RETROGL_COMPACT2=0")}
    inc = ["-I", str(hdr / "include"), "-I", str(hdr / "src/mesa"),
           "-I", str(hdr / "src/mesa/main"), "-I", str(hdr / "src/mesa/glapi"),
           "-I", str(hdr / "src/mesa/math")]
    flags = ["-O2", "-w", "-std=gnu99", "-fcommon"]

    def obj(name, text, extra=()):
        src = out / f"{name}.c"
        src.write_text(text, encoding="latin-1")
        o = out / f"{name}.o"
        r = subprocess.run([cc, *flags, *extra, *inc, "-c", str(src), "-o", str(o)],
                           capture_output=True, text=True)
        assert r.returncode == 0, f"{name} did not build:\n{r.stderr[-3000:]}"
        return o

    def link(name, objs, extra=()):
        exe = out / name
        r = subprocess.run([cc, *flags, *extra, *map(str, objs), "-o", str(exe)],
                           capture_output=True, text=True)
        assert r.returncode == 0, f"{name} did not link:\n{r.stderr[-3000:]}"
        return exe

    harness = obj("harness", HARNESS.read_text())
    objs = {k: obj(f"compact2_{k}", v) for k, v in tus.items()}
    exe = link("compact2", [harness, *objs.values()])
    return dict(out=out, cand=cand, base=base, obj=obj, link=link, harness=harness, objs=objs,
                exe=exe, cc=cc, flags=flags, inc=inc, tus=tus, cand_ref=cand_ref)


@pytest.fixture(scope="module")
def full_run(build):
    t0 = time.monotonic()
    r = subprocess.run([str(build["exe"]), str(SCENARIOS)], capture_output=True, text=True,
                       timeout=600)
    r.elapsed = time.monotonic() - t0
    return r


def test_every_draw_equals_0104s(full_run):
    assert full_run.returncode == 0, full_run.stdout[-6000:] + full_run.stderr[-3000:]
    assert re.search(r"^PASSED: 0 failure\(s\) in \d+ check\(s\)$", full_run.stdout, re.M), \
        full_run.stdout[-6000:]


def test_the_run_is_large_enough(full_run):
    """the random draws and their time, for the report; at least 20,000 draws"""
    m = re.search(r"^random draws: (\d+) in (\d+) scenario\(s\), ([\d.]+) s \(([\d.]+) s with "
                  r"the fixed and swept ones: (\d+) draws in all", full_run.stdout, re.M)
    assert m, full_run.stdout[-3000:]
    assert int(m.group(1)) >= 20000 and int(m.group(5)) > int(m.group(1)), m.group(0)
    print(m.group(0))


@pytest.mark.parametrize("line", [
    "the 4M-vertex limit and the generation wrap",
    "failing mallocs: every one of the",
    "every call the candidate handed _tnl_draw_range_elements",
    "RETROGL_COMPACT2=0 equals 0.1.104's byte for byte",
    "every array's every field after each draw is what it was before it",
    "the scratch: no freed block written",
    "covered: ", "covered: every primitive mode drawn", "covered: every element size gathered",
    "covered: stride-0 arrays gathered", "covered: the generation counter wrapped",
    "met an injected malloc failure", "covered: the candidate drew",
    "the candidate's tnl_compact2_n, draw by draw, is the model",
    "DOOM 3-like draws: ", "the map growing: ", "empty and one-index draws: ",
    "every primitive mode past the vertex-buffer size: ",
    "every subset of the 14 arrays beside the position",
    "an unknown array type at each of the 15 places: ",
])
def test_each_check_ran_and_passed(full_run, line):
    hits = [ln for ln in full_run.stdout.splitlines() if line in ln]
    assert hits, f"check not run: {line}\n{full_run.stdout[-3000:]}"
    assert all(h.startswith("ok ") for h in hits), "\n".join(hits)


def test_the_sanitized_run_is_clean(build):
    """the same harness under AddressSanitizer + UBSan (a smaller run): no read or
    write outside a block, no use of a freed one, no undefined arithmetic"""
    probe = subprocess.run([build["cc"], "-fsanitize=address,undefined", "-x", "c", "-",
                            "-o", str(build["out"] / "probe")], input="int main(void){return 0;}",
                           capture_output=True, text=True)
    if probe.returncode:
        pytest.skip("the host compiler has no AddressSanitizer - the sanitized run did NOT run")
    san = ["-fsanitize=address,undefined", "-fno-sanitize=pointer-overflow",
           "-fno-sanitize-recover=all", "-g"]
    objs = [build["obj"](f"san_{k}", v, san) for k, v in build["tus"].items()]
    h = build["obj"]("san_harness", HARNESS.read_text(), san)
    exe = build["link"]("compact2_san", [h, *objs], san)
    env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=0",
               UBSAN_OPTIONS="print_stacktrace=1")
    r = subprocess.run([str(exe), "300"], capture_output=True, text=True, timeout=900, env=env)
    assert r.returncode == 0 and "PASSED: 0 failure(s)" in r.stdout, \
        r.stdout[-3000:] + r.stderr[-6000:]
    assert "runtime error" not in r.stderr and "AddressSanitizer" not in r.stderr, r.stderr[-6000:]


@pytest.fixture(scope="module")
def mutants(build):
    """each mutation applied to the candidate alone, built and run in parallel"""
    cand = build["cand"]

    def one(i):
        name, old, new, must_fail = MUTATIONS[i]
        assert cand.count(old) == 1, f"mutation {name!r}: its text is not once in the region"
        o = build["obj"](f"mut{i}_cand", _tu("cand", build["cand_ref"], cand.replace(old, new),
                                             CAND_EXTRA, f", MUTATED: {name}"))
        exe = build["link"](f"mut{i}", [build["harness"], build["objs"]["base"], o,
                                        build["objs"]["coff"]])
        args = [str(exe), str(MUTANT_SCENARIOS)] + (["0x0105C0DE2", "stop"] if must_fail else [])
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=300)
            return name, must_fail, r.returncode, r.stdout[-2500:]
        except subprocess.TimeoutExpired:
            return name, must_fail, "timeout", ""

    with ThreadPoolExecutor(max_workers=min(len(MUTATIONS), os.cpu_count() or 2)) as ex:
        return {res[0]: res for res in ex.map(one, range(len(MUTATIONS)))}


@pytest.mark.parametrize("name", [m[0] for m in MUTATIONS])
def test_a_mutation_is_caught_and_a_prefetch_change_is_not(mutants, name):
    _, must_fail, rc, out = mutants[name]
    if must_fail:
        assert rc not in (0, "timeout") and "FAIL" in out, \
            f"the harness did not notice the mutation {name!r} (rc {rc}):\n{out}"
    else:
        assert rc == 0 and "PASSED: 0 failure(s)" in out, \
            f"a prefetch-only change made the harness fail ({name!r}, rc {rc}):\n{out}"
