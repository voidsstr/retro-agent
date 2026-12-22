"""voodoo-cleanroom ICD 0.1.94: RETROGL_TNL_REUSE - the transformed positions of
one draw reused by the next draw of the same vertices with the same transform
(fork retro3dfx-gl, branch retro3dfx-094-reuse: src/mesa/tnl/t_reuse.h, used by
tnl/t_array_api.c, tnl/t_vb_vertex.c, main/bufferobj.c and the fx driver).

tests/native/test_icd_tnlreuse.c proves the decisions in t_reuse.h. This file
ties them to the TRUE source in the fork clone: the pinned header; the switch
read once with the others and its capability markers; that the off path runs
nothing new (every arm sits behind tnl_reuse_mode > 0); which draws arm a key
and from which position source (the ORIGINAL array for a rebased or gathered
draw); every input of the vertex stage in tnlr_arm; the hit check first in the
vertex stage's compute branch, the exact replay (clip codes from the copy taken
after the user clip test, before the clipper), Mesa's own replay untouched; the
data generation at every buffer write path; the log lines. Skips loudly when no
fork clone carries tnl/t_reuse.h.

Review fixes (2026-12-16) pinned here too: "doom3" keys only in RETROGL_EMULATE's
scope (tnlr_active after fxem_scope); the counters are per context and 64-bit
(TNLcontext reuse_n, printed with tnlr_u64_dec - no global, no %lu); the data
generation is 64-bit and lives in main/retrogen.h (no main/ file includes tnl/).

RETROGL_TNL_REUSE is an EXPERIMENT that measured no gain on .124 (2026-12-16):
it exists only on fork branch retro3dfx-094-reuse. If the release is built from
retro3dfx-094-compactfix instead (the audit fixes without the switch), this file,
tests/native/test_icd_tnlreuse.c and its two pins describe code no shipped DLL
carries - impl-tnlreuse.md section 12.4 lists what to remove then. Which clone
runs these checks is decided by its git HISTORY (icd_fork_history.py REUSE: fork
08ba675 an ancestor, or a commit carrying its subject), not by t_reuse.h being
there, so a merge that LOSES the switch's files fails here instead of skipping.
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import icd_fork_history as ifh  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa"))
PIN = ROOT / "tests" / "native" / "t_reuse_pin.h"
PIN_GEN = ROOT / "tests" / "native" / "retrogen_pin.h"


def _mesa():
    d, why = ifh.pick_clone(CANDIDATES, ifh.REUSE,
                            exists=lambda p: (p / "tnl" / "t_array_api.c").is_file(),
                            probe=lambda p: (p / "tnl" / "t_reuse.h").is_file())
    if d is None:
        pytest.skip(f"no retro3dfx-gl clone carries {ifh.REUSE['name']} by its git history "
                    f"({why}) - the ICD 0.1.94 reuse source checks did NOT run")
    return d


def _read(rel):
    return (_mesa() / rel).read_text(errors="replace")


def _func_body(src, name):
    m = re.search(r"\b%s\s*\([^;{]*\)\s*\{" % re.escape(name), src)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def _strings(src):
    """C string literals, comments removed."""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    src = re.sub(r"//[^\n]*", "", src)
    return re.findall(r'"((?:[^"\\\n]|\\.)*)"', src)


def _code(src):
    """src without comments (a call named in a comment is not a call)."""
    return re.sub(r"/\*.*?\*/", "", src, flags=re.S)


def test_the_pin_is_the_fork_header_byte_for_byte():
    d = _mesa()
    assert PIN.read_bytes() == (d / "tnl" / "t_reuse.h").read_bytes(), \
        "tests/native/t_reuse_pin.h differs from the fork's tnl/t_reuse.h - copy it again"
    assert PIN_GEN.read_bytes() == (d / "main" / "retrogen.h").read_bytes(), \
        "tests/native/retrogen_pin.h differs from the fork's main/retrogen.h - copy it again"


def test_the_switch_is_read_once_with_the_others_and_defaults_off():
    setup = _read("drivers/glide/fxsetup.c")
    body = _func_body(setup, "fxDoom3ReadSwitches")
    m = re.search(r'fxtnlr_cfg\s*=\s*tnlr_mode\(getenv\("RETROGL_TNL_REUSE"\),'
                  r'\s*&fxtnlr_known\);\s*tnl_reuse_mode\s*=\s*tnlr_active\(fxtnlr_cfg,'
                  r'\s*fxem_scope\);', body)
    assert m, "the value, then whether this process keys (doom3: RETROGL_EMULATE's scope)"
    scope = body.index("fxem_scope = fxem_in_scope(")
    assert scope < m.start(), "the scope must be known before \"doom3\" is decided"
    assert re.search(r"^int fxtnlr_cfg = TNLR_OFF;", setup, re.M)
    assert re.search(r"^extern int fxtnlr_cfg;", _read("drivers/glide/fxdrv.h"), re.M)
    # a driver that never sets it never gets it: <= 0 is off everywhere
    api = _read("tnl/t_array_api.c")
    assert re.search(r"^int tnl_reuse_mode = -1;", api, re.M)
    hdr = _read("tnl/t_reuse.h")
    mode = _func_body(hdr, "tnlr_mode")
    assert "int mode = TNLR_OFF" in mode, "an unknown value must mean off"


def test_the_capability_markers_are_values_the_parser_knows():
    caps = [s for s in _strings(_read("drivers/glide/fxcaps.h"))
            if "RETROGL_TNL_REUSE" in s]
    assert set(caps) == {"RETROGL_CAP:RETROGL_TNL_REUSE=0",
                         "RETROGL_CAP:RETROGL_TNL_REUSE=doom3",
                         "RETROGL_CAP:RETROGL_TNL_REUSE=1",
                         "RETROGL_DEFAULT:RETROGL_TNL_REUSE=0"}, caps
    words = set(re.findall(r'tnlr_word\(e, "([^"]*)"\)',
                           _func_body(_read("tnl/t_reuse.h"), "tnlr_mode")))
    for m in caps:
        assert m.split("=", 1)[1] in words, m


def test_the_off_path_arms_nothing():
    """Every tnlr_arm call and every disarm in t_array_api.c sits behind
    `if (tnl_reuse_mode > 0)`; the vertex stage's reuse block too."""
    api = _code(_read("tnl/t_array_api.c"))
    lines = api.splitlines()
    calls = [i for i, ln in enumerate(lines) if re.search(r"\btnlr_arm\s*\(ctx,", ln)]
    assert len(calls) == 2, f"expected 2 arm sites (range elements, DrawArrays), got {len(calls)}"
    for i in calls:
        assert re.search(r"if \(tnl_reuse_mode > 0\)", lines[i - 1]), lines[i]
    disarms = [i for i, ln in enumerate(lines) if "tnl->reuse.armed = 0;" in ln]
    assert len(disarms) == 2
    for i in disarms:
        assert re.search(r"if \(tnl_reuse_mode > 0\)", lines[i - 1]), lines[i]
        assert "RunPipeline" in lines[i - 2], "the disarm follows the pipeline run"
    vert = _func_body(_read("tnl/t_vb_vertex.c"), "run_vertex_stage")
    first = vert[vert.index("if (stage->changed_inputs) {"):]
    stmt = _code(first).split("{", 1)[1].lstrip()
    assert stmt.startswith("if (tnl_reuse_mode > 0) {"), \
        "the reuse block must be the first thing the compute branch does, behind the switch"


def _compaction_bodies(api):
    """the compaction's bodies: tnl_compact_drawelements (0.1.92 .. 0.1.104, and the 0.1.105
    texround candidate), or - in a tree with the 0.1.105 candidate RETROGL_COMPACT2 (fork branch
    retro3dfx-0105-compact2), where that name dispatches - 0.1.104's renamed
    tnl_compact_drawelements_0104 and tnl_compact2_drawelements"""
    if re.search(r"^tnl_compact2_drawelements\s*\(", api, re.M):
        return ("tnl_compact_drawelements_0104", "tnl_compact2_drawelements")
    return ("tnl_compact_drawelements",)


def test_only_an_unlocked_range_arms_and_from_the_original_array():
    api = _code(_read("tnl/t_array_api.c"))
    bodies = _compaction_bodies(api)
    dre = _func_body(api, "_tnl_draw_range_elements")
    locked = dre.index("if (ctx->Array.LockCount)")
    other = dre.index("else {", locked)
    assert dre.index("tnlr_arm(ctx, pos, first, src)") > other, \
        "a locked range (Mesa's own replay) must not arm"
    # the callers: locked ranges pass no source; the range paths the GL array;
    # the compaction the ORIGINAL array (saved[0]) with the rebase's first
    # vertex or the gather's source list
    assert api.count("count, ui_indices, NULL, 0, NULL )") == 2, "both locked callers"
    assert len(re.findall(r"&ctx->Array\.Vertex, 0, NULL\s*\)", api)) == 2 + len(bodies), \
        "Mesa's own range paths (DrawRangeElements, DrawElements, each compaction body's branch 0)"
    for b in bodies:
        assert len(re.findall(r"&ctx->Array\.Vertex, 0, NULL\s*\)", _func_body(api, b))) == 1, b
    assert re.search(r"tnlc_draw\(ctx, mode, range, count, tnlc\.elts, a, na, saved, "
                     r"&saved\[0\], minv, NULL\);", api), "the rebase keys on its first vertex"
    assert re.search(r"tnlc_draw\(ctx, mode, nv, \(GLsizei\) n, tnlc\.elts, a, na, saved, "
                     r"&saved\[0\], 0,\s*tnlc\.src\);", api), "the gather keys on its source list"
    draw = _func_body(api, "tnlc_draw")
    assert draw.index("_tnl_draw_range_elements(ctx, mode, nverts, count, elts, pos, first, src)") \
        < draw.index("*a[k] = saved[k];"), "the arrays are restored after the draw"
    if "tnl_compact2_drawelements" in bodies:
        # RETROGL_COMPACT2 draws itself: the same keys from the same ORIGINAL array - saved[0] is
        # the first ENABLED array, the position (tnlc_arrays lists it first, and the candidate
        # declines a draw without one) - and the enabled arrays put back after each draw
        c2 = _func_body(api, "tnl_compact2_drawelements")
        assert _func_body(api, "tnlc_arrays").split("{", 1)[1].split(";")[1].strip() == \
            "a[n++] = &ctx->Array.Vertex"
        head = c2[:c2.index("n = (GLuint) count;")]
        assert "!ctx->Array.Vertex.Enabled" in head and "return GL_FALSE;" in head
        calls = re.findall(r"_tnl_draw_range_elements\(([^;]*)\);", c2)
        assert [re.sub(r"\s+", " ", c) for c in calls] == [
            "ctx, mode, maxv + 1, count, (GLuint *) ind, &ctx->Array.Vertex, 0, NULL",
            "ctx, mode, range, count, elts, &saved[0], minv, NULL",
            "ctx, mode, uniq, count, tnlc.elts, &saved[0], 0, tnlc.src",
            "ctx, mode, nv, (GLsizei) m, elts, &saved[0], 0, src"], \
            "the rebase keys on its first vertex, each gather on its source list"
        reb = c2[c2.index("tnl_compact_n[1]++;"):]
        reb = reb[:reb.index("return GL_TRUE;")]           # the rebase, to its return
        assert reb.count("tnlc_put_back(") == 1 and reb.index("&saved[0], minv, NULL);") \
            < reb.index("tnlc_put_back(ea, saved, ne);"), "the rebase restores after its draw"
        gat = c2[c2.index("tnl_compact_n[2]++;"):]           # the gather, to the end
        assert gat.count("tnlc_put_back(") == 1 and max(
            gat.index("&saved[0], 0, tnlc.src);"), gat.index("&saved[0], 0, src);")) \
            < gat.index("tnlc_put_back(ea, saved, ne);"), "the gather restores after its draws"
    da = _func_body(api, "_tnl_DrawArrays")
    assert "tnlr_arm(ctx, &ctx->Array.Vertex, j - minimum, NULL)" in da
    assert da.index("_tnl_vb_bind_arrays( ctx, j - minimum, j + nr )") \
        < da.index("tnlr_arm(ctx, &ctx->Array.Vertex, j - minimum, NULL)"), \
        "a chunk arms after its bind (vb.Count is the chunk's)"


def test_the_key_holds_every_input_of_the_vertex_stage():
    arm = _func_body(_code(_read("tnl/t_array_api.c")), "tnlr_arm")
    for needle in ("ctx->Array.LockCount", "ctx->VertexProgram._Enabled", "pos->Enabled",
                   "b->Pointer != NULL", "b->Name", "b->RetroGen", "b->Data", "pos->Ptr",
                   "pos->StrideB", "pos->Size", "pos->Type", "tnl->vb.Count",
                   "ctx->_ModelProjectMatrix.m", "ctx->_ModelProjectMatrix.type",
                   "ctx->_NeedEyeCoords", "ctx->ModelviewMatrixStack.Top->m",
                   "ctx->ModelviewMatrixStack.Top->type", "tnl->NeedNdcCoords",
                   "ctx->Transform.ClipPlanesEnabled", "ctx->Transform._ClipUserPlane",
                   "ctx->Viewport._WindowMap.m", "ctx->RenderMode", "tnlr_fpenv(&x87, &sse)",
                   "tnlr_key_clear(&p->key)"):
        assert needle in arm, needle
    assert arm.index("tnlr_key_clear(&p->key)") < arm.index("tnlr_key_source(")
    assert arm.index("p->armed = 0;") < arm.index("tnlr_nokey("), "disarmed before any refusal"
    fp = _func_body(_read("tnl/t_array_api.c"), "tnlr_fpenv")
    assert "fnstcw" in fp and "stmxcsr" in fp


def test_the_vertex_stage_replays_exactly_what_its_compute_leaves():
    src = _read("tnl/t_vb_vertex.c")
    code = _code(src)
    vert = _func_body(code, "run_vertex_stage")
    block = vert[vert.index("if (tnl_reuse_mode > 0) {"):]
    assert block.index("tnlr_hit(&tnl->reuse, &store->reuse)") \
        < block.index("tnlr_note_compute(tnl, store)") \
        < block.index("TransformRaw"), "hit check, then record, then the compute"
    # the pointers the compute leaves are saved before its first early return
    cl = vert.index("_mesa_clip_tab[VB->ClipPtr->size]")
    save = vert.index("store->reuse_ndcptr = VB->NdcPtr;")
    first_ret = vert.index("if (store->andmask)", cl)
    assert cl < save < first_ret
    # the clip codes are copied after the user clip test, at the normal exit
    assert vert.index("usercliptab[") < vert.index(
        "_mesa_memcpy(store->reuse_codes, store->clipmask, VB->Count)")
    rep = _func_body(code, "tnlr_replay")
    assert rep.index("if (store->andmask)") \
        < rep.index("_mesa_memcpy(store->clipmask, store->reuse_codes, VB->Count)") \
        < rep.index("VB->ClipMask = store->clipmask"), \
        "an all-clipped draw returns first; the codes come back before they are handed on"
    assert "if (ctx->_NeedEyeCoords)" in rep, "eye coordinates only when the compute sets them"
    # Mesa's own replay (glLockArraysEXT) is upstream's, unchanged
    upstream = """   else {
      /* Replay the sideeffects.
       */
      VB->EyePtr = store->save_eyeptr;
      VB->ClipPtr = store->save_clipptr;
      VB->NdcPtr = store->save_ndcptr;
      VB->ClipMask = store->clipmask;
      VB->ClipAndMask = store->andmask;
      VB->ClipOrMask = store->ormask;
      if (store->andmask)
	 return GL_FALSE;
   }"""
    assert upstream in src, "the CVA replay branch must stay upstream's"
    dtr = _func_body(code, "dtr")
    assert "ALIGN_FREE( store->reuse_codes )" in dtr and "FREE( store->reuse.src )" in dtr


def test_every_buffer_write_path_takes_a_fresh_generation():
    bo = _code(_read("main/bufferobj.c"))
    assert '#include "retrogen.h"' in bo
    assert len(re.findall(r"^static unsigned long long retro_bufobj_gen;", bo, re.M)) == 1, \
        "ONE 64-bit counter"
    bump = "retro_gen_next(&retro_bufobj_gen)"
    init = _func_body(bo, "_mesa_initialize_buffer_object")
    assert init.index("_mesa_bzero") < init.index(bump), "a new object takes a fresh generation"
    data = _func_body(bo, "_mesa_BufferDataARB")
    assert data.index("(*ctx->Driver.BufferData)") < data.index(bump)
    sub = _func_body(bo, "_mesa_BufferSubDataARB")
    assert sub.index("(*ctx->Driver.BufferSubData)") < sub.index(bump)
    mp = _func_body(bo, "_mesa_MapBufferARB")
    assert mp.index("(*ctx->Driver.MapBuffer)") < mp.index(bump)
    un = _func_body(bo, "_mesa_UnmapBufferARB")
    assert un.index("bufObj->Pointer = NULL;") < un.index(bump)
    assert bo.count(bump) == 5
    mt = _read("main/mtypes.h")
    struct = mt[mt.index("struct gl_buffer_object {"):]
    struct = struct[:struct.index("};")]
    assert re.search(r"unsigned long long RetroGen;", struct), "the generation is 64-bit"
    key = _func_body(_read("tnl/t_reuse.h"), "tnlr_key_source")
    assert "tnlr_u64 gen" in key, "the key keeps all 64 bits of it"


def test_core_mesa_includes_nothing_from_tnl():
    """main/ is core Mesa and tnl/ a module on top of it: 0.1.94's first build had
    main/bufferobj.c include tnl/t_reuse.h for a three-line counter."""
    main = _mesa() / "main"
    for p in sorted(main.glob("*.[ch]")):
        src = _code(p.read_text(errors="replace"))
        assert not re.search(r'#\s*include\s*"(?:\.\./)?tnl/', src), f"main/{p.name} includes tnl/"
    assert "retro_gen_next" in _read("main/retrogen.h")
    assert "tnlr_gen_next" not in _read("tnl/t_reuse.h"), "one generation function, in main/"


def test_the_counters_are_per_context_and_64_bit():
    """0.1.94's first build counted in process-global 32-bit `unsigned long`s:
    DOOM 3 passes 2^32 reused vertices in about an hour and a half, and a
    vid_restart's totals line included the first context's draws."""
    ctxh = _read("tnl/t_context.h")
    tnl = ctxh[ctxh.index("typedef struct\n{\n   /* Driver interface."):]
    tnl = tnl[:tnl.index("} TNLcontext;")]
    assert "tnlr_u64 reuse_n[TNLR_N_NUM];" in tnl
    assert re.search(r"typedef unsigned long long tnlr_u64;", _read("tnl/t_reuse.h"))
    root = _mesa()
    for p in sorted(list(root.glob("tnl/*.[ch]")) + list(root.glob("drivers/glide/*.[ch]"))):
        code = _code(p.read_text(errors="replace"))
        assert "tnl_reuse_n" not in code, f"{p.name}: the process-global counters are gone"
    vtx = _code(_read("tnl/t_vb_vertex.c"))
    assert not re.search(r"^static GLuint tnlr_recent\[", vtx, re.M), "the recent table is per context"
    store = vtx[vtx.index("struct vertex_stage_data {"):]
    assert "GLuint reuse_recent[1024];" in store[:store.index("};")]
    for name in ("TNLR_N_HIT", "TNLR_N_HITVERTS", "TNLR_N_MISS", "TNLR_N_RECENT", "TNLR_N_RECENTV"):
        assert f"tnl->reuse_n[{name}]" in vtx, name
    api = _code(_read("tnl/t_array_api.c"))
    assert "tnl->reuse_n[TNLR_N_ARMED]++" in api
    assert "tnl->reuse_n[why == TNLR_NOKEY_CLIENT ? TNLR_N_CLIENT : TNLR_N_OTHER]++" in api


def test_the_other_pipeline_runners_never_arm():
    for rel in ("tnl/t_vtx_exec.c", "tnl/t_save_playback.c", "tnl/t_pipeline.c"):
        assert "reuse" not in _read(rel), f"{rel} must run its pipeline unkeyed"
    ctxh = _read("tnl/t_context.h")
    assert '#include "t_reuse.h"' in ctxh
    tnl = ctxh[ctxh.index("typedef struct\n{\n   /* Driver interface."):]
    assert "struct tnlr_pending reuse;" in tnl[:tnl.index("} TNLcontext;")]


def test_the_switch_and_its_totals_are_logged():
    api = _read("drivers/glide/fxapi.c")
    code = _code(api)
    assert '#include "tnl/t_context.h"' in code, "TNL_CONTEXT for this context's counters"
    m = re.search(r'rgl_log\("tnl reuse: RETROGL_TNL_REUSE=%s%s - %s: %s \(tnl/t_reuse.h\)",'
                  r'\s*fxtnlr_cfg == TNLR_ON \? "1" : fxtnlr_cfg == TNLR_DOOM3 \? "doom3" : "0",'
                  r'\s*fxtnlr_known \?', code)
    assert m, "the creation line names the value"
    line = code[m.start():code.index(";", m.end())]
    assert "not in RETROGL_EMULATE's scope" in line, "a doom3 value out of scope says so"
    destroy = _func_body(code, "fxMesaDestroyContext")
    i = destroy.index('rgl_log("tnl reuse totals: RETROGL_TNL_REUSE=%s (this context)')
    assert i < destroy.index("fxDDDestroyFxMesaContext(fxMesa)"), \
        "logged while the tnl context (its counters) still exists"
    block = destroy[destroy.rindex("extern int tnl_reuse_mode;", 0, i):i]
    assert re.search(r"if \(tnl_reuse_mode > 0 && fxMesa->glCtx && TNL_CONTEXT\(fxMesa->glCtx\)\)",
                     block)
    assert "TNL_CONTEXT(fxMesa->glCtx)->reuse_n" in block
    totals = destroy[i:destroy.index("n[TNLR_N_RECENTV]));", i) + 20]
    fmt = "".join(re.findall(r'"((?:[^"\\\n]|\\.)*)"', totals[:totals.index("fxtnlr_cfg")]))
    assert "%lu" not in fmt and "%llu" not in fmt and "%I64" not in fmt, \
        "the counters are printed by tnlr_u64_dec, not by the CRT"
    for n in ("TNLR_N_ARMED", "TNLR_N_HIT", "TNLR_N_HITVERTS", "TNLR_N_MISS",
              "TNLR_N_CLIENT", "TNLR_N_OTHER", "TNLR_N_RECENT", "TNLR_N_RECENTV"):
        assert re.search(r"tnlr_u64_dec\(d\[\d\], n\[%s\]\)" % n, totals), n
    assert "dropped before the transform" in fmt and "COUNTS DISAGREE" in totals


def test_every_capability_marker_reaches_the_log():
    """The caps table passed 1024 bytes in 0.1.93 and the logging loop stopped at
    the first marker that did not fit - the tail was dropped without a word.
    This track fixed it with a loop that started the next "caps:" line; the
    auditfix group fixed the same defect with fxrlog.h rgl_log_list (the whole
    table on ONE line, no buffer), which the 0.1.94 integration keeps
    (test_icd_doom3_source.py RUNS it over the true table). Asserted here: the
    caps line goes through rgl_log_list and no fixed-size caps buffer is left."""
    api = _code(_read("drivers/glide/fxapi.c"))
    body = _func_body(api, "fxMesaCreateContext")
    assert 'rgl_log_list("caps: ", rgl_caps);' in body, "the caps line must go through rgl_log_list"
    assert not re.search(r"\bchar\s+caps\s*\[", api), "a fixed-size caps buffer is back"
    lst = _func_body(_code(_read("drivers/glide/fxrlog.h")), "rgl_log_list")
    assert "break" not in lst and not re.search(r"char\s+\w+\s*\[", lst), \
        "rgl_log_list must walk the whole list with no buffer"
