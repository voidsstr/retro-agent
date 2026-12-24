"""voodoo-cleanroom ICD 0.1.108-defer, lever D (call deferral), RUN on the host: the fork's own
driver over a recording Glide (fork retro3dfx-gl, branch retro3dfx-0108-defer, pinned 736d51c:
413c1b2 + the review repair that gives glFlush a driver hook).

RETROGL_DEFER=<bytes> holds the last Glide draws of an eligible pipeline run in a delay line,
so the CPU can transform the next run while the chip still has work (perf_1223/rtlevers/
interleave/README.md, "Call deferral"). It is correct only if (1) every draw is made, in the
same order, with the same vertex bytes it would have had, and (2) no other Glide call - a
state change, a clear, a swap, an LFB lock, a texture download, a query - ever runs while a
draw is held. This test RUNS the true driver to check both: it exports the fork's tree at a
commit (git archive from the clone's object store - its working tree, index and refs are never
touched), compiles drivers/glide/fxtris.c, fxsetup.c, fxdd.c, fxapi.c, fxtexman.c, fxddspan.c,
fxglidew.c, fxvb.c and Mesa's tnl/t_vb_render.c, main/imports.c and main/image.c natively, and
links tests/native/harness/icd_defer_real.c over them with a Glide whose every entry point is
generated from the fork's own glide.h (and the extension table from its fxg.h). Each sequence
writes its Glide stream - every draw flattened into triangles, lines and points, each vertex a
hash of the bytes the vertex layout tells Glide to read at the moment of the call - and every
stub counts a call made while the line holds calls.

  - every sequence (compiled-array locks with several passes, unlocked draws, draws just under
    and just over 1,880 B, one and two clipped polygons in the held tail, two primitives in one
    buffer, a texture download / sub-rect download / clear / swap / LFB span read / glReadPixels
    / glFinish right after a deferring draw, make-current and destroy with calls held, flat
    shading (render_index != 0), a primitive over 768 elements, triangles then lines, the
    non-indexed path, a 32-bit context, 200 frames, strips and the software cull, glFlush and a
    make-current to no context right after a deferring draw, and a draw at the 16384 clamp that
    fills the line's stores) gives the
    SAME stream at RETROGL_DEFER unset and 940, with no call made while calls are held, and the
    integration (fork 15a6742, no deferral) gives that stream too;
  - the eligibility edge: 22 triangles (1,848 B) and, with culling, 29 (1,856 B x 0.762) are
    never held; 23 and 30 are; nothing is held at render_index != 0 or on the non-indexed path;
  - after glFlush (_mesa_Flush calls only Driver.Flush, which makes no Glide call) and after a
    make-current to no context, nothing is held; the pre-repair 413c1b2 (Driver.Flush = NULL)
    leaves the last call held after glFlush (the old value);
  - fullstore at RETROGL_DEFER=16384: the 256-vertex copy store wraps while older calls have
    drained (fxdf_compact re-points held pointers at moved copies) and overflows (the FULL
    flush); every sequence's delay-line counters (holds, drains, splits, copies, each flush
    site) are the recorded ones at 940 and at 16384, so a line that stops draining fails;
  - fxdf_draw_ok is 0 after every fxRunPipeline;
  - thirteen mutants of the candidate must FAIL: no flush at fxRunPipeline's entry; no copy of
    a held clipped polygon; held calls left on the batched function's static pointer array;
    deferral at render_index != 0; no flush before a swap; no flush before an LFB lock; no
    gate before the partial-row texture download; Driver.Flush NULL again; fxdf_compact not
    re-pointing moved copies; no FULL flush before a call the full line cannot take;
    fxdf_draw_ok left set after the pipeline; a line that never drains; no flush in
    fxMesaMakeCurrent;
  - RETROGL_TEST_WDEPTH=1 changes only grDepthBufferMode and RETROGL_TEST_WHITE=1 only the
    combine and constant-colour calls; FX_PROFILE changes no Glide call; the switches read as
    documented (unset/0/garbage = off, clamped at 16384; a knob only for exactly "1");
  - the kcyc_vtx timer (fork 413c1b2) times every vertex-stage run, also in a second context;
    the commit before it (33b83ec) timed only the first one.

Skips LOUDLY when no fork clone holds the pinned commits, when the fork has no Glide headers,
or when there is no host C compiler. Evidence: voodoo-cleanroom/vcr-kmd/evidence/perf_1224/
icd0108/logs/defer/tests/. NOT RUN ON SILICON: the stream equality is the driver's; what the
chip makes of it is the box's question (perf_1224/defer124).
"""
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CLONES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl", fss.MAIN_CR / "build/retro3dfx-gl")
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_defer_real.c"

PIN = "736d51c3e57cdb8fc6b701e7f28aee34a8a62da7"    # retro3dfx-0108-defer head: D + B0 + knobs + kcyc fix + glFlush
PREV = "413c1b29eac9ee605f6567d3a9146f972a2ca95a"   # the same before the review repair (Driver.Flush = NULL)
KOLD = "33b83ecc0cf0b1f989e5aab3364e13d10989412d"   # the same before the kcyc_vtx fix
BASE = "15a6742d316f4e704d1d498f260a1e7c0ed22c19"   # the 0.1.108 integration: no deferral
EXPORT_PATHS = ("src/mesa", "include", "glide3/include")

DRIVER = ("fxtris", "fxsetup", "fxdd", "fxapi", "fxtexman", "fxddspan", "fxglidew", "fxvb")
MESA = ("main/imports", "main/image", "tnl/t_vb_render")

SEQS = ("cva2", "cva2state", "unlocked", "under22", "over23", "under29c", "over30c", "clip1",
        "clip2", "twoprims", "after_texdl", "after_subrect", "after_clear", "after_swap",
        "after_lfb", "after_readpixels", "after_finish", "after_dither", "makecurrent", "destroy", "flat",
        "bigprim", "trislines", "verts", "ctx32", "frames", "grid", "gridcull", "after_glflush",
        "makecurrent_null", "fullstore")
NEVER_HELD = ("under22", "under29c", "flat")
# every other sequence holds at 940 (each has a deferring draw)
HELD = tuple(s for s in SEQS if s not in NEVER_HELD)

# the Glide entry points the harness writes by hand (draws, layout, queries, the LFB)
HAND = {"grDrawTriangle", "grDrawVertexArray", "grDrawVertexArrayContiguous", "grAADrawTriangle",
        "grDrawLine", "grDrawPoint", "grVertexLayout", "grReset", "grGet", "grGetString",
        "grGetProcAddress", "grQueryResolutions", "grTexMinAddress", "grTexMaxAddress",
        "grTexTextureMemRequired", "grTexCalcMemRequired", "grLfbLock", "grLfbUnlock",
        "grLfbReadRegion", "grSstWinOpen"}
PTR_TYPES = ("GrErrorCallbackFnc_t", "GrProc")
SWITCH_VARS = re.compile(r"^(RETROGL_|FX_|MESA_|GLIDE|TDFX_|SST_|SSTV2_|SSTH3_)")

FAKE_WINDOWS_H = """/* host fake (tests/python/test_icd_defer_real.py): the few Win32 names
 * fxapi.c / fxrlog.h use; none is reached by a sequence */
#ifndef FAKE_WINDOWS_H
#define FAKE_WINDOWS_H
#include <stdio.h>
#include <stdint.h>
typedef void *HANDLE;
typedef void *HWND;
typedef uintptr_t UINT_PTR;
typedef unsigned long DWORD;
typedef int BOOL;
#define WINAPI
static inline DWORD GetTickCount(void) { return 0; }
static inline BOOL FlushFileBuffers(HANDLE h) { (void) h; return 1; }
static inline long _get_osfhandle(int fd) { (void) fd; return 0; }
static inline BOOL IsWindowVisible(HWND h) { (void) h; return 1; }
static inline HWND GetForegroundWindow(void) { return 0; }
#define _fileno fileno
#endif
"""


# ---------------------------------------------------------------------------------------------
# the fork, the compiler
# ---------------------------------------------------------------------------------------------
def clone():
    """the first clone whose object store holds every pinned commit, else a loud skip"""
    for c in CLONES:
        if (c / ".git").exists() and all(fss.has_ref(c, r) for r in (PIN, KOLD, BASE)):
            return c
    pytest.skip("no retro3dfx-gl clone holds the 0.1.108-defer commits %s / %s / %s "
                "(branch retro3dfx-0108-defer is local: build/cand-0108 of the icd0108 "
                "worktree) - the host run of lever D did NOT run" % (PIN[:7], KOLD[:7], BASE[:7]))


def cc():
    c = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not c:
        pytest.skip("no host C compiler - the host run of lever D did NOT run")
    return c


def export(root, ref, work):
    tree = fss.export_tree(root, ref, Path(work) / ("tree-" + ref[:12]), EXPORT_PATHS)
    if not (tree / "glide3/include/glide.h").is_file():
        pytest.skip(f"fork {ref[:7]} has no glide3/include/glide.h - the host run did NOT run")
    return tree


# ---------------------------------------------------------------------------------------------
# the recording Glide, generated from the fork's own headers
# ---------------------------------------------------------------------------------------------
def _args(argtext):
    """[(decl, name, kind)] of a C parameter list; kind 'u' scalar, 'f' float, 'p' pointer"""
    a = " ".join(argtext.split())
    if a in ("", "void"):
        return []
    out = []
    for i, part in enumerate(x.strip() for x in a.split(",")):
        m = re.match(r"^(.*?)\b(\w+)\s*(\[\s*\])?$", part)
        words = re.findall(r"\w+", part)
        if not m or len(words) < 2 or m.group(2) in ("const", "unsigned", "signed"):
            name, decl = f"a{i}", f"{part} a{i}"
        else:
            name, decl = m.group(2), part
        typ = decl[: decl.rfind(name)]
        if "*" in part or "[" in part or any(t in typ for t in PTR_TYPES):
            kind = "p"
        elif re.search(r"\b(float|FxFloat|double)\b", typ):
            kind = "f"
        else:
            kind = "u"
        out.append((decl, name, kind))
    return out


def _body(name, args, ret):
    lines = [f'   rec_begin("{name}");']
    for _decl, n, kind in args:
        lines.append({"u": f"   rec_u((unsigned long) ({n}));", "f": f"   rec_f({n});",
                      "p": f"   rec_p((const void *) ({n}));"}[kind])
    lines.append("   rec_end();")
    r = ret.strip()
    if r != "void":
        if "*" in r or r == "GrProc":
            lines.append("   return NULL;")
        elif r == "GrContext_t":
            lines.append("   return 1;")
        elif r == "FxBool":
            lines.append("   return FXTRUE;")
        else:
            lines.append("   return 0;")
    return "\n".join(lines)


def glide_protos(glide_h):
    t = re.sub(r"/\*.*?\*/", " ", glide_h, flags=re.S)
    return [(" ".join(m.group(1).split()), m.group(2), m.group(3))
            for m in re.finditer(r"FX_ENTRY\s+([^;{}()]+?)\s+FX_CALL\s+(gr\w+)\s*\(([^;]*?)\)\s*;",
                                 t, flags=re.S)]


def gen_glide_rec(glide_h):
    protos = glide_protos(glide_h)
    names = {n for _r, n, _a in protos}
    missing = HAND - names
    assert not missing, f"glide.h lost entry points the harness writes by hand: {sorted(missing)}"
    out = ["/* generated by tests/python/test_icd_defer_real.py from the fork's glide.h */"]
    for ret, name, args in protos:
        if name in HAND:
            continue
        a = _args(args)
        decl = ", ".join(d for d, _n, _k in a) or "void"
        out.append(f"FX_ENTRY {ret} FX_CALL\n({name})({decl})\n{{\n{_body(name, a, ret)}\n}}\n")
    return "\n".join(out), protos


def ext_members(fxg_h):
    i = fxg_h.index("struct tdfx_glide {")
    body = re.sub(r"/\*.*?\*/", " ", fxg_h[i:fxg_h.index("};", i)], flags=re.S)
    return [(" ".join(m.group(1).split()), m.group(2), m.group(3))
            for m in re.finditer(r"([\w][\w\s\*]*?)\s*\(\s*FX_CALL\s*\*\s*(\w+)\s*\)\s*\(([^;]*)\)\s*;",
                                 body)]


def gen_ext_rec(fxg_h):
    members = ext_members(fxg_h)
    assert len(members) >= 27, f"struct tdfx_glide: only {len(members)} members parsed"
    out = ["/* generated by tests/python/test_icd_defer_real.py from the fork's fxg.h */"]
    hook = ["static void\next_rec_hook(struct tdfx_glide *g)\n{"]
    for ret, name, args in members:
        a = _args(args)
        decl = ", ".join(d for d, _n, _k in a) or "void"
        out.append(f"static {ret} FX_CALL\next_{name}({decl})\n{{\n{_body(name, a, ret)}\n}}\n")
        hook.append(f"   g->{name} = ext_{name};")
    hook.append("}\n")
    return "\n".join(out + hook), members


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------
def _flags(tree, out):
    m = tree / "src/mesa"
    inc = ["-I", str(out / "inc"), "-I", str(out / "fakewin"), "-I", str(tree / "include"),
           "-I", str(m), "-I", str(m / "main"), "-I", str(m / "glapi"), "-I", str(m / "math"),
           "-I", str(m / "tnl"), "-I", str(m / "shader"), "-I", str(m / "swrast"),
           "-I", str(m / "drivers/glide"), "-I", str(tree / "glide3/include")]
    return ["-O0", "-g", "-w", "-std=gnu99", "-fcommon", "-fno-pie", "-DFX"], inc


def _compile(compiler, flags, inc, src, obj):
    r = subprocess.run([compiler, *flags, "-c", *inc, str(src), "-o", str(obj)],
                       capture_output=True, text=True)
    return src, r


def build(tree, out, reuse=None, only=None, compiler=None):
    """compile `tree`'s driver + Mesa files into `out` and link the harness. reuse: a previous
    build's dir whose objects stand for every file not in `only` (a mutant of one file)"""
    compiler = compiler or cc()
    out = Path(out)
    (out / "inc").mkdir(parents=True, exist_ok=True)
    (out / "fakewin").mkdir(parents=True, exist_ok=True)
    (out / "fakewin/windows.h").write_text(FAKE_WINDOWS_H)
    (out / "fakewin/io.h").write_text("/* host fake */\n")
    glide_h = (tree / "glide3/include/glide.h").read_text(errors="replace")
    fxg_h = (tree / "src/mesa/drivers/glide/fxg.h").read_text(errors="replace")
    (out / "inc/glide_rec.inc").write_text(gen_glide_rec(glide_h)[0])
    (out / "inc/glide_ext_rec.inc").write_text(gen_ext_rec(fxg_h)[0])
    flags, inc = _flags(tree, out)
    m = tree / "src/mesa"
    srcs = [m / "drivers/glide" / f"{s}.c" for s in DRIVER] + [m / f"{s}.c" for s in MESA]
    jobs, objs = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(12, os.cpu_count() or 4)) as ex:
        for s in srcs:
            obj = out / (s.stem + ".o")
            objs.append(obj)
            if reuse is not None and (only is None or s.stem not in only):
                shutil.copy2(Path(reuse) / obj.name, obj)
                continue
            jobs.append(ex.submit(_compile, compiler, flags, inc, s, obj))
        for j in jobs:
            src, r = j.result()
            assert r.returncode == 0, f"{src} did not build natively:\n{r.stderr[-3000:]}"
    exe = out / "icd_defer_real"
    r = subprocess.run([compiler, *flags, *inc, str(HARNESS), *map(str, objs), "-o", str(exe),
                        "-lm", "-no-pie", "-Wl,--unresolved-symbols=ignore-all"],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build:\n{r.stderr[-4000:]}"
    return exe


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not SWITCH_VARS.match(k)}
    env.update({k: str(v) for k, v in extra.items()})
    return env


def run(exe, outdir, env, *args, timeout=300):
    """run the harness; returns (proc, {seq: {field: value}})"""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    p = subprocess.run([str(exe), *(args or (str(outdir),))], cwd=str(outdir), env=env,
                       capture_output=True, text=True, timeout=timeout)
    seqs = {}
    for ln in p.stdout.splitlines():
        if ln.startswith("SEQ "):
            parts = ln.split()
            seqs[parts[1]] = dict(kv.split("=", 1) for kv in parts[2:] if "=" in kv)
    return p, seqs


def ev(outdir, seq):
    return (Path(outdir) / f"{seq}.ev").read_text()


# ---------------------------------------------------------------------------------------------
# mutants of the candidate (each must FAIL its sequence at 940)
# ---------------------------------------------------------------------------------------------
def _edit(text, old, new, label):
    assert text.count(old) == 1, f"mutant {label}: the code it edits moved ({text.count(old)} hits)"
    return text.replace(old, new)


def _m_pipe(tris):
    return _edit(tris, "   if (fxdf_n)\n      fxdf_flush_site(FXDF_K_PIPE);\n", "", "no-pipe-flush")


def _m_nocopy(tris):
    i = tris.index("fxdf_is_clipvert(const void *v)\n{")
    j = tris.index("}", i)
    return tris[:i] + "fxdf_is_clipvert(const void *v)\n{\n   (void) v;\n   return 0;\n" + tris[j:]


def _m_static(tris):
    # the call record keeps the caller's array instead of its own copy of the pointers
    t = _edit(tris, "   int bytes;               /* its expected packet bytes */\n} fxdf_call_t;",
              "   int bytes;               /* its expected packet bytes */\n"
              "   void *const *src;\n} fxdf_call_t;", "static-ptrs")
    t = _edit(t, "   c->bytes = bytes;\n", "   c->bytes = bytes;\n   c->src = src;\n", "static-ptrs")
    return _edit(t, "(grDrawVertexArray)(c->mode, c->count, &fxdf_ptr[c->off]);",
                 "(grDrawVertexArray)(c->mode, c->count, (void *) c->src);", "static-ptrs")


def _m_index(tris):
    return _edit(tris, "#define FXDF_HOLD_OK(fxMesa) (fxdf_draw_ok && (fxMesa)->render_index == 0)",
                 "#define FXDF_HOLD_OK(fxMesa) (fxdf_draw_ok)", "render-index")


def _drop_macro(h, name):
    t, n = re.subn(r"(?m)^#define %s\(\.\.\.\).*\n" % name, "", h, count=1)
    assert n == 1, f"mutant: fxdefer.h no longer has the {name} gate macro"
    return t


def _m_swap(h):
    return _drop_macro(h, "grBufferSwap")


def _m_lfb(h):
    return _drop_macro(h, "grLfbLock")


def _m_texdl(texman):
    return _edit(texman, "   FXDF_GATE(FXDF_K_TEXDL);\n", "", "texdl-gate")


def _m_glflush(dd):
    return _edit(dd, "   ctx->Driver.Flush = fxDDFlush;", "   ctx->Driver.Flush = NULL;", "glflush-null")


def _m_noreloc(tris):
    return _edit(tris, """      for (k = 0; k < fxdf_p1; k++) {
         const char *v = (const char *) fxdf_ptr[k];
         if (v >= lo && v < hi)
            fxdf_ptr[k] = (void *) ((GrVertex *) fxdf_ptr[k] - vo);
      }
""", "      (void) lo; (void) hi; (void) k;\n", "compact-noreloc")


def _m_nofull(tris):
    return _edit(tris, "         fxdf_flush_site(FXDF_K_FULL);\n", "", "no-full-flush")


def _m_drawok(tris):
    return _edit(tris, "      fxdf_draw_ok = 0;\n", "", "draw-ok-kept")


def _m_nodrain(tris):
    return _edit(tris, "   while (fxdf_n >= 2 && fxdf_bytes - fxdf_call[fxdf_c0].bytes >= fxdf_budget) {",
                 "   while (0) {", "no-drain")


def _m_mcflush(api):
    return _edit(api, """    * context that is current now */
   fxdf_flush_ctx();
""", """    * context that is current now */
""", "makecurrent-flush")


# (label, file it edits, edit, the sequences that must catch it, what the contract calls it,
#  the configuration it runs in)
MUTANTS = (
    ("no_pipe_flush", "fxtris.c", _m_pipe, ("cva2", "unlocked"),
     "no flush at fxRunPipeline's entry", "c940"),
    ("no_clip_copy", "fxtris.c", _m_nocopy, ("clip2",),
     "no copy of a held clipped polygon", "c940"),
    ("static_ptrs", "fxtris.c", _m_static, ("twoprims",),
     "held calls on the batched function's static ptrs", "c940"),
    ("render_index", "fxtris.c", _m_index, ("flat",),
     "deferral at render_index != 0", "c940"),
    ("no_swap_flush", "fxdefer.h", _m_swap, ("after_swap",),
     "no flush before a swap", "c940"),
    ("no_lfb_flush", "fxdefer.h", _m_lfb, ("after_lfb", "after_readpixels"),
     "no flush before an LFB lock", "c940"),
    ("no_texdl_gate", "fxtexman.c", _m_texdl, ("after_subrect",),
     "no gate before the partial-row download (fxtexman.c, called through a pointer)", "c940"),
    ("glflush_null", "fxdd.c", _m_glflush, ("after_glflush",),
     "Driver.Flush NULL again: glFlush leaves the last calls held (413c1b2's fault)", "c940"),
    ("compact_noreloc", "fxtris.c", _m_noreloc, ("fullstore",),
     "fxdf_compact moves the copies but not the held pointers to them", "c16384"),
    ("no_full_flush", "fxtris.c", _m_nofull, ("fullstore",),
     "no FULL flush: a call the full line cannot take is made ahead of the held ones", "c16384"),
    ("draw_ok_kept", "fxtris.c", _m_drawok, ("cva2",),
     "fxdf_draw_ok left set after the pipeline run", "c940"),
    ("no_drain", "fxtris.c", _m_nodrain, ("fullstore",),
     "the delay line never drains its oldest calls", "c16384"),
    ("no_makecurrent_flush", "fxapi.c", _m_mcflush, ("makecurrent_null",),
     "no flush in fxMesaMakeCurrent (a make-current to no context makes no Glide call)", "c940"),
)

# the delay line's counters on a SEQ line: what the line did, call by call
COUNTER_KEYS = ("holds", "drains", "splits", "elig", "copies", "held_at_end", "f_pipe", "f_state",
                "f_draw", "f_clear", "f_swap", "f_lfb", "f_texdl", "f_flush", "f_ctx", "f_query",
                "f_full")


def counters(seqrec):
    return {k: seqrec[k] for k in COUNTER_KEYS}


# every sequence's counters at the pinned head, in COUNTER_KEYS' order (recorded 2026-12-24 from
# fork 736d51c; logs/defer/tests/icd_defer_real_runs.txt has the SEQ lines they come from).
# At 16384 only fullstore is eligible; at 940 fullstore drains 388 of its 401 holds and never
# fills the line, at 16384 it drains 98 of 400 and reaches the FULL flush once.
RECORDED_RAW = {
    "c940": {
        "cva2": "3 0 3 3 0 0 2 0 0 0 1 0 0 0 0 0 0",
        "cva2state": "3 0 3 3 0 0 2 0 0 0 1 0 0 0 0 0 0",
        "unlocked": "4 0 4 4 0 0 3 0 0 0 1 0 0 0 0 0 0",
        "under22": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "over23": "2 0 2 2 0 0 1 0 0 0 1 0 0 0 0 0 0",
        "under29c": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "over30c": "2 0 2 2 0 0 1 0 0 0 1 0 0 0 0 0 0",
        "clip1": "5 0 3 3 4 0 2 0 0 0 1 0 0 0 0 0 0",
        "clip2": "7 0 3 3 8 0 2 0 0 0 1 0 0 0 0 0 0",
        "twoprims": "2 1 2 1 0 0 0 0 0 0 1 0 0 0 0 0 0",
        "after_texdl": "2 0 2 2 0 0 0 0 0 0 1 0 1 0 0 0 0",
        "after_subrect": "2 0 2 2 0 0 0 0 0 0 1 0 1 0 0 0 0",
        "after_clear": "2 0 2 2 0 0 0 1 0 0 1 0 0 0 0 0 0",
        "after_swap": "2 0 2 2 0 0 0 0 0 0 2 0 0 0 0 0 0",
        "after_lfb": "2 0 2 2 0 0 0 0 0 0 1 1 0 0 0 0 0",
        "after_readpixels": "2 0 2 2 0 0 0 0 0 0 1 1 0 0 0 0 0",
        "after_finish": "2 0 2 2 0 0 0 0 0 0 0 0 0 2 0 0 0",
        "after_dither": "2 0 2 2 0 0 0 2 0 0 0 0 0 0 0 0 0",
        "makecurrent": "3 0 3 3 0 0 0 0 0 0 1 0 0 0 2 0 0",
        "destroy": "2 0 2 2 0 0 0 0 0 0 0 0 0 0 2 0 0",
        "flat": "0 0 0 2 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "bigprim": "3 1 3 2 0 0 1 0 0 0 1 0 0 0 0 0 0",
        "trislines": "2 0 2 2 0 0 0 0 1 0 1 0 0 0 0 0 0",
        "verts": "2 0 2 3 0 0 1 0 0 0 1 0 0 0 0 0 0",
        "ctx32": "3 0 3 3 0 0 1 1 0 0 1 0 0 0 0 0 0",
        "frames": "600 0 400 400 400 0 200 0 0 0 200 0 0 0 0 0 0",
        "grid": "3 0 3 3 0 0 2 0 0 0 1 0 0 0 0 0 0",
        "gridcull": "3 0 3 3 0 0 2 0 0 0 1 0 0 0 0 0 0",
        "after_glflush": "2 0 2 2 0 0 0 0 0 0 0 0 0 2 0 0 0",
        "makecurrent_null": "2 0 2 2 0 0 0 0 0 0 1 0 0 0 1 0 0",
        "fullstore": "401 388 1 2 600 0 1 0 0 0 1 0 0 0 0 0 0",
    },
    "c16384": {
        "cva2": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "cva2state": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "unlocked": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "under22": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "over23": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "under29c": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "over30c": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "clip1": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "clip2": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "twoprims": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "after_texdl": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "after_subrect": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "after_clear": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "after_swap": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "after_lfb": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "after_readpixels": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "after_finish": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "after_dither": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "makecurrent": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "destroy": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "flat": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "bigprim": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "trislines": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "verts": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "ctx32": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "frames": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "grid": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "gridcull": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "after_glflush": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "makecurrent_null": "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0",
        "fullstore": "400 98 0 1 600 0 1 0 0 0 0 0 0 0 0 0 1",
    },
}
RECORDED = {cfg: {q: dict(zip(COUNTER_KEYS, v.split())) for q, v in d.items()}
            for cfg, d in RECORDED_RAW.items()}


def build_mutant(tree, work, base_build, label, fname, fn):
    """a copy of the candidate's tree with one edit; only the files it reaches are rebuilt"""
    mtree = Path(work) / f"mtree-{label}"
    if mtree.exists():
        shutil.rmtree(mtree)
    # drivers/glide copied (the edit, and the quoted includes beside it); the rest linked
    keep = Path("src/mesa/drivers/glide")
    for parent in (Path("."), Path("src"), Path("src/mesa"), Path("src/mesa/drivers")):
        (mtree / parent).mkdir(parents=True, exist_ok=True)
        for child in sorted((tree / parent).iterdir()):
            rel = parent / child.name
            if rel == keep:
                shutil.copytree(child, mtree / rel)
            elif rel not in (Path("src"), Path("src/mesa"), Path("src/mesa/drivers")) \
                    and child.name != ".export-of":
                os.symlink(child, mtree / rel)
    p = mtree / "src/mesa/drivers/glide" / fname
    p.write_text(fn(p.read_text(errors="replace")))
    only = DRIVER if fname.endswith(".h") else (Path(fname).stem,)
    return build(mtree, Path(work) / f"mbuild-{label}", reuse=base_build, only=only)


# ---------------------------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return tmp_path_factory.mktemp("icd_defer_real")


@pytest.fixture(scope="module")
def trees(work):
    root = clone()
    return {ref: export(root, ref, work) for ref in (PIN, BASE, KOLD, PREV)}


@pytest.fixture(scope="module")
def exes(trees, work):
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ref: ex.submit(build, trees[ref], work / f"build-{ref[:12]}") for ref in trees}
        return {ref: f.result() for ref, f in futs.items()}


CONFIGS = {
    "c0": {},
    "c940": {"RETROGL_DEFER": 940},
    "c16384": {"RETROGL_DEFER": 16384},
    "c940prof": {"RETROGL_DEFER": 940, "FX_PROFILE": 1},
    "c0prof": {"FX_PROFILE": 1},
    "strips0": {"RETROGL_STRIPS": 1},
    "strips940": {"RETROGL_STRIPS": 1, "RETROGL_DEFER": 940},
    "cull0": {"RETROGL_CULL": 1},
    "cull940": {"RETROGL_CULL": 1, "RETROGL_DEFER": 940},
    "wdepth": {"RETROGL_TEST_WDEPTH": 1},
    "white": {"RETROGL_TEST_WHITE": 1},
    "white940": {"RETROGL_TEST_WHITE": 1, "RETROGL_DEFER": 940},
}
BASE_CONFIGS = ("c0", "c0prof", "strips0", "cull0")


@pytest.fixture(scope="module")
def runs(exes, work):
    """{(build, config): (proc, seqs, outdir)} - build 'pin', 'base' or 'prev' (413c1b2)"""
    todo = [("pin", c) for c in CONFIGS] + [("base", c) for c in BASE_CONFIGS] \
        + [("prev", "c0"), ("prev", "c940"), ("prev", "c16384")]
    res = {}

    def one(bc):
        b, c = bc
        exe = {"pin": exes[PIN], "base": exes[BASE], "prev": exes[PREV]}[b]
        out = work / f"run-{b}-{c}"
        p, seqs = run(exe, out, clean_env(**CONFIGS[c]))
        return bc, (p, seqs, out)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for bc, r in ex.map(one, todo):
            res[bc] = r
    return res


def _ok(r):
    p, seqs, _out = r
    assert p.returncode == 0, p.stdout[-4000:] + p.stderr[-3000:]
    assert "DONE sequences=%d" % len(SEQS) in p.stdout, p.stdout[-3000:] + p.stderr[-2000:]
    assert set(seqs) == set(SEQS), sorted(set(SEQS) ^ set(seqs))
    return seqs


# ---------------------------------------------------------------------------------------------
# the stream, unchanged
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("pair", [("c0", "c940"), ("c0", "c16384"), ("c0", "c940prof"), ("c0", "c0prof"),
                                  ("strips0", "strips940"), ("cull0", "cull940"),
                                  ("white", "white940")])
@pytest.mark.parametrize("seq", SEQS)
def test_the_glide_stream_is_the_same_with_the_delay_line(runs, pair, seq):
    a, b = (runs[("pin", c)] for c in pair)
    sa, sb = _ok(a)[seq], _ok(b)[seq]
    ea, eb = ev(a[2], seq), ev(b[2], seq)
    assert int(sa["tris"]) > 0, f"{seq}: drew nothing"
    assert ea == eb, (f"{seq}: {pair[0]} and {pair[1]} differ - first difference at line "
                      f"{next(i for i, (x, y) in enumerate(zip(ea.splitlines() + [''], eb.splitlines() + [''])) if x != y)}")
    assert sa["viol"] == "0" and sb["viol"] == "0", (sa, sb)


@pytest.mark.parametrize("cfg", BASE_CONFIGS)
@pytest.mark.parametrize("seq", SEQS)
def test_the_integration_gives_the_candidates_stream(runs, cfg, seq):
    a, b = runs[("base", cfg)], runs[("pin", cfg)]
    _ok(a), _ok(b)
    assert _ok(a)[seq]["defer"] == "0" and _ok(b)[seq]["defer"] == "1"
    assert ev(a[2], seq) == ev(b[2], seq), f"{seq} under {cfg}: the base and the candidate differ"


def test_the_delay_line_holds_where_it_should(runs):
    s = _ok(runs[("pin", "c940")])
    held = {q: int(s[q]["holds"]) for q in SEQS}
    for q in HELD:
        assert held[q] > 0, f"{q}: nothing was held at 940 - the sequence tests nothing\n{s[q]}"
        assert s[q]["held_at_end"] == "0", s[q]
    for q in NEVER_HELD:
        assert held[q] == 0, f"{q}: held {held[q]} call(s) - it must not\n{s[q]}"
    # the edge: 23 and 30 (culled) are eligible runs, 22 and 29 are not
    assert int(s["over23"]["elig"]) > 0 and int(s["over30c"]["elig"]) > 0
    assert int(s["under22"]["elig"]) == 0 and int(s["under29c"]["elig"]) == 0
    # a held clipped polygon is copied aside; a held tail is split off a long list
    assert int(s["clip1"]["copies"]) > 0 and int(s["clip2"]["copies"]) > 0
    assert int(s["cva2"]["splits"]) > 0
    # the flushes came from the gate in front of the call that followed the draw (a clear's
    # first Glide call is fxDDClear's grDepthMask, a state call; glDisable(GL_DITHER) is
    # fxDDEnable's grDitherMode)
    for q, site in (("after_swap", "f_swap"), ("after_lfb", "f_lfb"), ("after_readpixels", "f_lfb"),
                    ("after_texdl", "f_texdl"), ("after_subrect", "f_texdl"),
                    ("after_clear", "f_state"), ("after_dither", "f_state"),
                    ("after_finish", "f_flush"), ("cva2", "f_pipe"), ("unlocked", "f_pipe"),
                    ("makecurrent", "f_ctx"), ("destroy", "f_ctx"), ("after_glflush", "f_flush"),
                    ("makecurrent_null", "f_ctx")):
        assert int(s[q][site]) > 0, f"{q}: no {site} flush\n{s[q]}"


def test_glflush_and_a_makecurrent_to_no_context_leave_nothing_held(runs):
    """_mesa_Flush calls only Driver.Flush; fxMesaMakeCurrent(NULL) makes no Glide call - after
    either, nothing may be held (the harness's held_after probe counts a violation)"""
    pin, prev = _ok(runs[("pin", "c940")]), _ok(runs[("prev", "c940")])
    for q in ("after_glflush", "makecurrent_null"):
        assert pin[q]["viol"] == "0" and int(pin[q]["holds"]) > 0, pin[q]
    # glFlush made both draws' held tails (two flushes from the FLUSH site, none from the next
    # pipeline run)
    assert pin["after_glflush"]["f_flush"] == "2" and pin["after_glflush"]["f_pipe"] == "0", \
        pin["after_glflush"]
    # the old value: 413c1b2 (Driver.Flush = NULL) leaves the tail held after each glFlush
    assert prev["after_glflush"]["viol"] == "2", prev["after_glflush"]
    assert prev["after_glflush"].get("first", "").startswith("glFlush_left_"), prev["after_glflush"]
    assert prev["after_glflush"]["f_flush"] == "0", prev["after_glflush"]
    # a make-current to no context already flushed at 413c1b2 (fxdf_flush_ctx); only the
    # no_makecurrent_flush mutant shows the probe can see it
    assert prev["makecurrent_null"]["viol"] == "0" and prev["makecurrent_null"]["f_ctx"] == "1"


def test_the_full_line_wraps_drains_and_flushes(runs):
    """fullstore at the 16384 clamp: every call held, the line drained, the copies made, the
    FULL flush reached; at 940 the same draw never fills the line"""
    s16 = _ok(runs[("pin", "c16384")])["fullstore"]
    assert s16["viol"] == "0" and s16["held_at_end"] == "0", s16
    assert counters(s16) == RECORDED["c16384"]["fullstore"], (counters(s16), RECORDED["c16384"]["fullstore"])
    assert int(s16["holds"]) == 400 and int(s16["copies"]) == 600 and int(s16["f_full"]) >= 1 \
        and int(s16["drains"]) > 0, s16
    s9 = _ok(runs[("pin", "c940")])["fullstore"]
    assert s9["f_full"] == "0" and int(s9["holds"]) > 0, s9
    # 16384 is the clamp: every other sequence's draws are too small to be eligible there
    others = _ok(runs[("pin", "c16384")])
    assert all(others[q]["elig"] == "0" for q in SEQS if q != "fullstore"), \
        {q: others[q]["elig"] for q in SEQS if others[q]["elig"] != "0"}


@pytest.mark.parametrize("cfg", ("c940", "c16384"))
def test_every_sequences_delay_line_counters_are_the_recorded_ones(runs, cfg):
    """holds, drains, splits, copies and every flush site, per sequence: a line that stops
    draining, splits differently or flushes from another site changes them even where the
    stream is the same"""
    s = _ok(runs[("pin", cfg)])
    got = {q: counters(s[q]) for q in SEQS}
    bad = {q: (got[q], RECORDED[cfg][q]) for q in SEQS if got[q] != RECORDED[cfg][q]}
    assert not bad, bad
    # the old value: 413c1b2 (Driver.Flush = NULL) differs exactly where the harness calls
    # Driver.Flush after a deferring draw - after_glflush (no FLUSH site; the tail went at
    # the next pipeline run instead) and after_finish's trailing glFlush (one FLUSH, not two)
    old = _ok(runs[("prev", cfg)])
    diff = sorted(q for q in SEQS if counters(old[q]) != RECORDED[cfg][q])
    assert diff == (["after_finish", "after_glflush"] if cfg == "c940" else []), diff
    if cfg == "c940":
        assert old["after_finish"]["f_flush"] == "1" and RECORDED[cfg]["after_finish"]["f_flush"] == "2"


def test_with_the_switch_unset_nothing_is_ever_held(runs):
    s = _ok(runs[("pin", "c0")])
    for q in SEQS:
        assert s[q]["holds"] == "0" and s[q]["budget"] == "0", s[q]


def test_the_strips_and_the_software_cull_were_exercised(runs):
    st = _ok(runs[("pin", "strips940")])
    cu = _ok(runs[("pin", "cull940")])
    plain = _ok(runs[("pin", "c940")])
    # RETROGL_STRIPS=1: the grid went as strips (held: whole strips), which the plain build
    # never sends
    assert int(st["grid"]["strips"]) > 0 and int(plain["grid"]["strips"]) == 0, (st["grid"], plain["grid"])
    assert int(st["grid"]["holds"]) > 0
    # RETROGL_CULL=1: the ICD dropped the back faces itself, and held what it sent
    assert int(cu["gridcull"]["tris"]) < int(plain["gridcull"]["tris"]), \
        "RETROGL_CULL=1 dropped no back face of the gridcull sequence"
    assert int(cu["gridcull"]["holds"]) > 0


# ---------------------------------------------------------------------------------------------
# the knobs, and the switches
# ---------------------------------------------------------------------------------------------
def _diff_calls(a, b):
    la, lb = a.splitlines(), b.splitlines()
    assert len(la) == len(lb), "the knob changed the NUMBER of Glide calls"
    return {x.split()[0] for x, y in zip(la, lb) if x != y} | {y.split()[0] for x, y in zip(la, lb) if x != y}


def test_wdepth_changes_only_the_depth_mode_call(runs):
    base, knob = runs[("pin", "c0")], runs[("pin", "wdepth")]
    _ok(base), _ok(knob)
    changed = set()
    for q in SEQS:
        changed |= _diff_calls(ev(base[2], q), ev(knob[2], q))
    assert changed == {"grDepthBufferMode"}, changed


WHITE_CALLS = {"grColorCombine", "grAlphaCombine", "grConstantColorValue", "grColorCombineExt",
               "grAlphaCombineExt", "grTexColorCombineExt", "grTexAlphaCombineExt",
               "grConstantColorValueExt"}


def test_white_changes_only_the_combine_and_constant_colour_calls(runs):
    base, knob = runs[("pin", "c0")], runs[("pin", "white")]
    _ok(base), _ok(knob)
    changed = set()
    for q in SEQS:
        changed |= _diff_calls(ev(base[2], q), ev(knob[2], q))
    assert changed and changed <= WHITE_CALLS, changed
    assert "grColorCombine" in changed or "grColorCombineExt" in changed, changed


@pytest.mark.parametrize("env,want", [
    ({}, "budget=0 wdepth=0 white=0"),
    ({"RETROGL_DEFER": "0"}, "budget=0 wdepth=0 white=0"),
    ({"RETROGL_DEFER": "940"}, "budget=940 wdepth=0 white=0"),
    ({"RETROGL_DEFER": "-5"}, "budget=0 wdepth=0 white=0"),
    ({"RETROGL_DEFER": "99999"}, "budget=16384 wdepth=0 white=0"),
    ({"RETROGL_DEFER": "abc"}, "budget=0 wdepth=0 white=0"),
    ({"RETROGL_TEST_WDEPTH": "1"}, "budget=0 wdepth=1 white=0"),
    ({"RETROGL_TEST_WDEPTH": "10"}, "budget=0 wdepth=0 white=0"),
    ({"RETROGL_TEST_WDEPTH": "true"}, "budget=0 wdepth=0 white=0"),
    ({"RETROGL_TEST_WHITE": "1"}, "budget=0 wdepth=0 white=1"),
    ({"RETROGL_TEST_WHITE": "on"}, "budget=0 wdepth=0 white=0"),
])
def test_the_switches_read_as_documented(exes, work, env, want):
    p, _ = run(exes[PIN], work / "switches", clean_env(**env), "--switches")
    assert p.returncode == 0, p.stderr
    assert f"SWITCHES {want}" in p.stdout, (env, p.stdout)
    # the integration has no switch at all
    pb, _ = run(exes[BASE], work / "switches-base", clean_env(**env), "--switches")
    assert "SWITCHES none" in pb.stdout, pb.stdout


def test_fx_profile_reports_the_delay_line_and_b0(runs):
    p = runs[("pin", "c940prof")][0]
    defer = [ln for ln in p.stdout.splitlines() if ln.startswith("LOG DEFER f=")]
    b0 = [ln for ln in p.stdout.splitlines() if ln.startswith("LOG B0 f=")]
    assert len(defer) >= 2 and len(b0) >= 2, p.stdout[-3000:]
    for ln in b0:
        kv = dict(x.split("=", 1) for x in ln.split()[2:] if "=" in x)
        assert int(kv["runs/f"]) > 0 and int(kv["elig/f"]) > 0, ln
        assert int(kv["kcyc_vtx/f"]) > 0, f"kcyc_vtx/f is 0 - the 33b83ec defect is back: {ln}"
    # without FX_PROFILE there is no report; with the switch unset no DEFER line
    assert "LOG B0" not in runs[("pin", "c940")][0].stdout
    assert "LOG DEFER" not in runs[("pin", "c0prof")][0].stdout
    assert any(ln.startswith("LOG B0") for ln in runs[("pin", "c0prof")][0].stdout.splitlines())


def test_the_vertex_stage_timer_times_every_run(exes, work):
    p, _ = run(exes[PIN], work / "kcyc", clean_env(FX_PROFILE=1), "--kcyc")
    assert "KCYC runs=10 timed=10 " in p.stdout and "second_context_runs=5 timed=5" in p.stdout, \
        p.stdout + p.stderr
    # the commit before the fix: the stage's init took the timer out after the first run
    po, _ = run(exes[KOLD], work / "kcyc-old", clean_env(FX_PROFILE=1), "--kcyc")
    assert "KCYC runs=10 timed=1 " in po.stdout, po.stdout + po.stderr


# ---------------------------------------------------------------------------------------------
# the mutants
# ---------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def mutant_runs(trees, exes, work, runs):
    res = {}

    def one(m):
        label, fname, fn, seqs, _what, cfg = m
        exe = build_mutant(trees[PIN], work, exes[PIN].parent, label, fname, fn)
        out = work / f"mrun-{label}"
        # its own sequences alone (a sequence's stream does not depend on what ran before:
        # test_a_sequence_alone_gives_the_stream_it_gives_in_the_full_run)
        p, s = run(exe, out, clean_env(**CONFIGS[cfg]), str(out), *seqs)
        return label, (p, s, out)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for label, r in ex.map(one, MUTANTS):
            res[label] = r
    return res


@pytest.mark.parametrize("seq,cfg", [(q, "c940") for q in (
    "cva2", "clip2", "twoprims", "flat", "after_subrect", "after_swap", "after_lfb",
    "after_readpixels", "frames", "ctx32", "after_glflush", "makecurrent_null", "unlocked")]
    + [("fullstore", "c16384")])
def test_a_sequence_alone_gives_the_stream_it_gives_in_the_full_run(exes, work, runs, seq, cfg):
    out = work / f"alone-{seq}-{cfg}"
    p, s = run(exes[PIN], out, clean_env(**CONFIGS[cfg]), str(out), seq)
    assert p.returncode == 0 and set(s) == {seq}, p.stdout[-2000:] + p.stderr[-2000:]
    assert ev(out, seq) == ev(runs[("pin", cfg)][2], seq)
    # and its counters (the mutants are judged on them too)
    assert counters(s[seq]) == counters(_ok(runs[("pin", cfg)])[seq])


@pytest.mark.parametrize("m", MUTANTS, ids=[m[0] for m in MUTANTS])
def test_every_mutant_fails(mutant_runs, runs, m):
    label, _f, _fn, seqs, what, cfg = m
    p, s, out = mutant_runs[label]
    good = runs[("pin", "c0")][2]
    goodc = _ok(runs[("pin", cfg)])
    caught = []
    for q in seqs:
        if q not in s:              # it crashed or stopped: caught, if the good build ran it
            caught.append(f"{q}: did not finish (rc {p.returncode})")
            continue
        differs = ev(out, q) != ev(good, q)
        cdiff = counters(s[q]) != counters(goodc[q])
        if differs or s[q]["viol"] != "0" or cdiff:
            caught.append(f"{q}: stream {'differs' if differs else 'equal'}, viol={s[q]['viol']}, "
                          f"counters {'differ' if cdiff else 'equal'}")
    assert caught, f"mutant '{what}' passed every check of {seqs} - the test cannot see it"


# ---------------------------------------------------------------------------------------------
# evidence: python3 tests/python/test_icd_defer_real.py <dir>   (every config's SEQ lines,
# every mutant's verdict; the same runs the tests make)
# ---------------------------------------------------------------------------------------------
def main(dest):
    import tempfile
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    root = None
    for c in CLONES:
        if (c / ".git").exists() and all(fss.has_ref(c, r) for r in (PIN, KOLD, BASE)):
            root = c
            break
    assert root, "no clone holds the pinned commits"
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as w:
        w = Path(w)
        trees = {ref: export(root, ref, w) for ref in (PIN, BASE, KOLD, PREV)}
        exes = {ref: build(trees[ref], w / f"build-{ref[:12]}") for ref in trees}
        log = [f"clone {root}", f"pin {PIN}", f"base {BASE}", f"kold {KOLD}", f"prev {PREV}"]
        for b, cfgs in (("pin", CONFIGS), ("base", BASE_CONFIGS), ("prev", ("c0", "c940", "c16384"))):
            for c in cfgs:
                p, seqs = run(exes[{"pin": PIN, "base": BASE, "prev": PREV}[b]], w / f"run-{b}-{c}",
                              clean_env(**CONFIGS[c]))
                log.append(f"== {b} {c} env={CONFIGS[c]} rc={p.returncode}")
                log += [ln for ln in p.stdout.splitlines() if ln.startswith(("SEQ", "DONE", "LOG"))]
        for name, ref, env, arg in (("kcyc pin", PIN, {"FX_PROFILE": 1}, "--kcyc"),
                                    ("kcyc kold", KOLD, {"FX_PROFILE": 1}, "--kcyc")):
            p, _ = run(exes[ref], w / name.replace(" ", "-"), clean_env(**env), arg)
            log.append(f"== {name}: " + p.stdout.strip())
        good = w / "run-pin-c0"
        for label, fname, fn, seqs, what, cfg in MUTANTS:
            exe = build_mutant(trees[PIN], w, exes[PIN].parent, label, fname, fn)
            out = w / f"mrun-{label}"
            pa, sa = run(exe, w / f"mrun-all-{label}", clean_env(**CONFIGS[cfg]))
            _pg, goodc = run(exes[PIN], w / f"good-{cfg}", clean_env(**CONFIGS[cfg]))
            hit = [q for q in SEQS
                   if q not in sa or ev(w / f"mrun-all-{label}", q) != ev(good, q) or sa[q]["viol"] != "0"
                   or counters(sa[q]) != counters(goodc[q])]
            p, s = run(exe, out, clean_env(**CONFIGS[cfg]), str(out), *seqs)
            log.append(f"== mutant {label} ({what}; {fname}; {cfg}) rc={p.returncode}")
            log.append(f"   all {len(SEQS)} sequences in one run (rc={pa.returncode}): it changes the "
                       f"stream or counters of, or breaks, {' '.join(hit) or 'none'}")
            log.append(f"   its own sequences alone:")
            for q in seqs:
                if q not in s:
                    log.append(f"   {q}: did not finish - CAUGHT")
                    continue
                differs = ev(out, q) != ev(good, q)
                cd = counters(s[q]) != counters(goodc[q])
                log.append(f"   {q}: stream {'DIFFERS' if differs else 'equal'} viol={s[q]['viol']} "
                           f"counters {'DIFFER' if cd else 'equal'} "
                           f"-> {'CAUGHT' if differs or s[q]['viol'] != '0' or cd else 'NOT CAUGHT'}")
            log += ["   " + ln for ln in p.stdout.splitlines() if ln.startswith("SEQ")]
        (dest / "icd_defer_real_runs.txt").write_text("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main(sys.argv[1])
