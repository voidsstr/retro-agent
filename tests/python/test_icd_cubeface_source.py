"""voodoo-cleanroom ICD 0.1.94: RETROGL_CUBEMAP=face (fork retro3dfx-gl, branch
retro3dfx-094-cube: src/mesa/drivers/glide/fxcube.h + fxcube.c, hooks in
fxdd.c, fxtris.c, fxvb.c, fxsetup.c, fxddtex.c, fxapi.c, fxcaps.h).

0.1.93 dropped every draw that samples a cube map other than DOOM 3's DOT3 bump
pattern (skies, reflections). "face" draws them on the card: each face is ALSO
stored as a hidden 2D texture, and each triangle is drawn with its directions'
face as a projective 2D texture, split along the face boundaries when they
disagree, binned per face. tests/native/test_icd_cubeface.c proves the
decisions (fxcube.h); this file ties them to the TRUE source in the fork
clone: the pin, the switch word and its marker, the build list, the order of
the classification (the DOT3 pattern first, unchanged), the fallback that
becomes a counted drop, the render routing and its guards, the texture hooks
and the lifetime of the hidden textures, the counters and their log line.
Skips loudly when no fork clone carries fxcube.h.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
PIN = ROOT / "tests" / "native" / "fxcube_pin.h"
NATIVE = ROOT / "tests" / "native"
# fork retro3dfx-094 as integrated, before the final review's fixes (the
# release candidate be8b587e was built from it)
PRE_REVIEW = "43b2e84ea44650e14a3c54584c221da3e3ef5a91"


def _glide_dir():
    d = next((p for p in CANDIDATES if (p / "fxcube.h").is_file()), None)
    if d is None:
        pytest.skip("no retro3dfx-gl clone carrying fxcube.h (branch retro3dfx-094-cube) - "
                    "the ICD 0.1.94 RETROGL_CUBEMAP=face source checks did NOT run")
    return d


def _read(name):
    return (_glide_dir() / name).read_text(errors="replace")


def _func_body(src, name):
    m = re.search(r"\b%s\s*\([^;{]*\)\s*\{" % re.escape(name), src)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def _code(src):
    """src without comments: a call named only in a comment is not a call"""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _strings(src):
    return re.findall(r'"((?:[^"\\\n]|\\.)*)"', _code(src))


def test_the_pin_is_the_fork_header_byte_for_byte():
    d = _glide_dir()
    assert PIN.read_bytes() == (d / "fxcube.h").read_bytes(), \
        "tests/native/fxcube_pin.h differs from the fork's fxcube.h - copy it again"


def test_face_is_a_word_of_the_switch_and_the_default_is_the_releases():
    """0.1.94-0.1.98: the default is skip. 0.1.99 (fork ae3ddc0, user decision
    2026-12-18): the default is the value "doom3" - face inside RETROGL_EMULATE's
    scope, skip outside it (fxdoom3.h fxcm_active; tests/native/
    test_icd_cubeface_default.c runs the decision). Which release the clone is
    comes from its HISTORY (icd_fork_history.FACEDEFAULT), so a 0.1.99+ clone that
    lost the new default fails here instead of passing as an old one."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import icd_fork_history as ifh

    d3 = _read("fxdoom3.h")
    parser = _func_body(d3, "fxcm_mode")
    assert 'fxdm_word(e, "face")' in parser and "mode = FXCM_FACE;" in parser
    assert 'fxdm_word(e, "skip")' in parser, "skip must stay a value a user can write"
    assert re.search(r"#define FXCM_FACE\s+2\b", d3)
    caps = _strings(_read("fxcaps.h"))
    assert "RETROGL_CAP:RETROGL_CUBEMAP=face" in caps
    assert "RETROGL_DEFAULT:RETROGL_CUBEMAP=face" not in caps, \
        "face is DOOM 3's default, not every process's: the default is the value doom3"
    state = ifh.at_or_after(_glide_dir(), ifh.FACEDEFAULT)
    if state is None:
        pytest.skip("the clone's history cannot be read: which RETROGL_CUBEMAP default it "
                    "should have was NOT checked")
    if not state:
        assert re.search(r"int mode = FXCM_SKIP, k = 1;", parser), "0.1.94-0.1.98: the default is skip"
        assert "RETROGL_DEFAULT:RETROGL_CUBEMAP=skip" in caps
        return
    assert re.search(r"int mode = FXCM_DOOM3, k = 1;", parser), "0.1.99: the default is doom3"
    assert re.search(r"fxdm_unset\(e\)\s*\|\|\s*fxdm_word\(e, \"doom3\"\)\)\s*mode = FXCM_DOOM3;",
                     parser), "unset and \"doom3\" are the default"
    assert re.search(r"#define FXCM_DOOM3\s+3\b", d3)
    active = _code(_func_body(d3, "fxcm_active"))
    assert re.search(r"if \(cfg == FXCM_DOOM3\)\s*return in_scope \? FXCM_FACE : FXCM_SKIP;\s*"
                     r"return cfg;", active), "doom3 = face in scope, skip outside; else as written"
    assert "RETROGL_CAP:RETROGL_CUBEMAP=doom3" in caps
    assert "RETROGL_DEFAULT:RETROGL_CUBEMAP=doom3" in caps
    assert "RETROGL_DEFAULT:RETROGL_CUBEMAP=skip" not in caps
    # the driver runs in the RESOLVED mode, against the scope read just before it
    rs = _code(_func_body(_read("fxsetup.c"), "fxDoom3ReadSwitches"))
    assert re.search(r'fxcm_cfg = fxcm_mode\(getenv\("RETROGL_CUBEMAP"\), &fxcm_known\);\s*'
                     r"fxcm_mode_cur = fxcm_active\(fxcm_cfg, fxem_scope\);", rs)
    assert rs.index("fxem_scope = fxem_in_scope(") < rs.index("fxcm_active(")


def test_the_caps_log_line_holds_the_whole_table():
    """The caps line at context creation joined the table into a 1024-byte
    buffer and stopped when it was full: 0.1.93's table is 1,257 bytes, so the
    tail of it never reached C:\\retrogl.log. This track widened the buffer to
    2048; the auditfix group's fxrlog.h rgl_log_list (the whole table on ONE
    line, no buffer at all) fixed the same defect and is what the 0.1.94
    integration keeps (test_icd_doom3_source.py RUNS it over the true table).
    Asserted here: rgl_log_list carries the caps line, no caps buffer is left."""
    api = _code(_read("fxapi.c"))
    assert 'rgl_log_list("caps: ", rgl_caps);' in _func_body(api, "fxMesaCreateContext"), \
        "the caps line must go through rgl_log_list"
    assert not re.search(r"\bchar\s+caps\s*\[", api), "a fixed-size caps buffer is back"

def test_the_marker_table_still_fits_the_panels_capability_list():
    """[0.1.94 cube] "face" adds a marker. The 3dfx Control Panel collects an
    ICD's markers into CTL_CAPS_MAX bytes (scripts/3dfx/3dfxctl/ctl_logic.h
    ctl_caps_collect: each whole string and its NUL, then the list's final NUL)
    and on overflow drops the WHOLE list, silently (the 0.1.93 audit's panel
    group) - every value the ICD declares would then read as not implemented.
    Built 21ecaae: 39 markers, 1,292 bytes, the same list the panel's scan of
    the DLL finds (0.1.93 r10: 38, 1,259)."""
    caps = [s for s in _strings(_read("fxcaps.h")) if s.startswith(("RETROGL_CAP", "RETROGL_DEFAULT:"))]
    assert "RETROGL_CAP:RETROGL_CUBEMAP=face" in caps
    assert len(set(caps)) == len(caps), "a marker declared twice is counted twice by the panel"
    m = re.search(r"#define CTL_CAPS_MAX (\d+)",
                  (ROOT / "scripts/3dfx/3dfxctl/ctl_logic.h").read_text(errors="replace"))
    assert m, "the panel's capability-list size moved"
    used = sum(len(s) + 1 for s in caps) + 1
    assert used <= int(m.group(1)), \
        f"{len(caps)} markers need {used} bytes, the panel's list holds {m.group(1)}: it would drop them all"


def test_fxcube_c_is_built():
    mk = (_glide_dir().parents[1] / "Makefile.mgw").read_text(errors="replace")
    fx = mk[mk.index("ifeq ($(FX),1)\nDRIVER_SOURCES"):]
    fx = fx[:fx.index("else")]
    assert "drivers/glide/fxcube.c" in fx, "fxcube.c is not in the FX driver sources"


def test_the_dot3_pattern_is_decided_first_and_face_only_after_it():
    cl = _code(_func_body(_read("fxdd.c"), "fxd3_classify"))
    dot3 = cl.index("return FXD3S_DOT3;")
    face = cl.index("fxcm_mode_cur == FXCM_FACE")
    assert dot3 < cl.index("return FXD3S_DOT3V;") < face, "the DOT3 pattern must stay first"
    blk = cl[face:]
    for need in ("fxcf_cube_unit(", "!fxMesa->s2split", "!NEED_SECONDARY_COLOR(ctx)",
                 "fxcfReady(ctx", "return FXD3S_CUBE;", "FXD3_WHY_CF_NOTREADY"):
        assert need in blk, need
    assert blk.index("fxcfReady(ctx") < blk.index("return FXD3S_CUBE;")
    # [0.1.94 review] a paletted cube with the shared palette off is refused
    # BEFORE the readiness check (its faces do not carry its palette: black)
    pal = blk.index("fxcf_palette_ok(")
    assert pal < blk.index("fxcfReady(ctx"), "the palette test must come before a face draw is decided"
    assert re.search(r"fxcf_palette_ok\(cb && cb->Format == GL_COLOR_INDEX,\s*"
                     r"ctx->Texture\.SharedPalette\)", blk), "paletted = the BASE image's format"
    assert "FXD3_WHY_CF_PALETTE" in blk[pal:blk.index("fxcfReady(ctx")]
    # skip mode (the default) keeps 0.1.93's answer: why 3
    assert cl.rstrip().endswith("*why = 3;\n   return FXD3S_SKIP;\n}") or \
        re.search(r"\*why = 3;\s*return FXD3S_SKIP;\s*\}\s*$", cl)


def test_only_the_face_draws_cube_unit_escapes_the_texture_map_fallback():
    chk = _code(_func_body(_read("fxdd.c"), "fx_check_IsInHardware"))
    assert re.search(r"!\(fxMesa->d3state == FXD3S_CUBE && fxMesa->cfUnit == 0\)", chk)
    assert re.search(r"!\(fxMesa->d3state == FXD3S_CUBE && fxMesa->cfUnit == 1\)", chk)
    # both exceptions guard the FX_FALLBACK_TEXTURE_MAP returns they relax
    for unit in ("0", "1"):
        i = chk.index(f"fxMesa->cfUnit == {unit})")
        assert chk.index("return FX_FALLBACK_TEXTURE_MAP;", i) - i < 200


def test_a_face_draw_needing_software_is_dropped_never_sent_there():
    ck = _code(_func_body(_read("fxtris.c"), "fxCheckIsInHardware"))
    conv = ck.index("fxMesa->d3state == FXD3S_CUBE")
    assert ck.index("fx_check_IsInHardware( ctx )") < conv < ck.index("fxMesa->fallback = newfallback;")
    blk = ck[conv:ck.index("fxMesa->fallback = newfallback;")]
    assert "fxMesa->d3state = FXD3S_SKIP;" in blk and "FXD3_WHY_CF_SOFT" in blk
    assert "newfallback = 0;" in blk


def test_render_routing_and_its_drop_come_before_tnl():
    tris = _read("fxtris.c")
    crs = _code(_func_body(tris, "fxDDChooseRenderState"))
    cube = crs.index("fxMesa->d3state == FXD3S_CUBE")
    assert crs.index("fxSetupZBias(") < cube, "the depth bias decides the offset flag first"
    assert cube < crs.index("tnl->Driver.Render.Points = rast_tab")
    blk = crs[cube:crs.index("tnl->Driver.Render.Points = rast_tab")]
    assert "fxMesa->cfRasterOK = !(flags & (TRI_FALLBACK | ANY_RASTER_FLAGS));" in blk
    assert "fxcfInstallRender(ctx);" in blk and "fxMesa->render_index = FX_CUBE_BIT;" in blk
    run = _code(_func_body(tris, "fxRunPipeline"))
    drop = run.index("!fxMesa->cfRasterOK")
    assert drop < run.index("_tnl_run_pipeline"), "the drop must come before T&L"
    assert "fxcf_noraster++" in run[drop:drop + 120]
    for why, ctr in (("FXD3_WHY_CF_NOTREADY", "fxcf_notready++"), ("FXD3_WHY_CF_SOFT", "fxcf_soft++"),
                     ("FXD3_WHY_CF_PALETTE", "fxcf_paletted++")):
        i = run.index(why)
        assert ctr in run[i:i + 80], why
    fin = _code(_func_body(tris, "fxRenderFinish"))
    assert fin.index("fxcfRenderFinish( ctx )") < fin.index("_swrast_flush( ctx )")
    assert "FX_CUBE_BIT" in fin
    inst = _code(_func_body(_read("fxcube.c"), "fxcfInstallRender"))
    for hook in ("Triangle", "Quad", "ClippedPolygon", "Points", "Line", "ClippedLine"):
        assert f"tnl->Driver.Render.{hook} = fxcf_" in inst, hook
    assert "_tnl_render_tab_verts" in inst and "_tnl_render_tab_elts" in inst


def test_the_render_start_wraps_the_interp_the_projective_switch_left():
    start = _code(_func_body(_read("fxvb.c"), "fxCheckTexSizes"))
    i = start.index("fxcfRenderStart(ctx)")
    assert start.rindex("tnl->Driver.Render.Interp = setup_tab") < i, \
        "the binner must wrap the interp AFTER the PTEX switch replaced it"
    assert "FX_CUBE_BIT" in start[start.rindex("if", 0, i):i]
    cube = _read("fxcube.c")
    rs = _code(_func_body(cube, "fxcfRenderStart"))
    assert "fxcf.next = tnl->Driver.Render.Interp;" in rs
    assert "tnl->Driver.Render.Interp = fxcf_interp;" in rs
    assert rs.index("fxcf.next = tnl->Driver.Render.Interp;") < rs.index(
        "tnl->Driver.Render.Interp = fxcf_interp;")
    rf = _code(_func_body(cube, "fxcfRenderFinish"))
    assert "tnl->Driver.Render.Interp = fxcf.next;" in rf
    assert "fxMesa->new_state |= FX_NEW_TEXTURING;" in rf, \
        "the chip holds the last face: the next draw must set its textures up"
    # [0.1.94 review] the finish draws the bins through the same function the
    # raster-primitive change uses; it gives the chip back the draw's own depth
    # test and colour mask (a split piece's relax, a prime's colour writes off)
    assert "fxcf_flush_bins(ctx);" in rf
    fb = _code(_func_body(cube, "fxcf_flush_bins"))
    assert "if (fxcf.chip != FXCF_OWN)\n      fxcf_chip_state(ctx, FXCF_OWN);" in fb
    # [0.1.96] the relax and the prime are decided once per draw from the
    # depth state AND the alpha test and stencil writes (fxcube.h's rules)
    rs2 = _code(_func_body(cube, "fxcfRenderStart"))
    assert re.search(r"fxcf\.relax = fxcf_relax\(ztest, ctx->Depth\.Mask, ctx->Depth\.Func,\s*"
                     r"ctx->Color\.AlphaEnabled, swrite\)", rs2), "the relax rule's inputs"
    assert re.search(r"fxcf\.prime = fxcf_prime\(ztest, ctx->Depth\.Mask, ctx->Depth\.Func,\s*"
                     r"ctx->Color\.AlphaEnabled, swrite\)", rs2), "the prime rule's inputs"
    # the whole triangles go down (depth only) BEFORE the pieces they were split into
    fl = _code(_func_body(cube, "fxcf_flush"))
    assert "FXCF_PRIME" in fl and "FXCF_PRIMING" in fl and "fxcf_primed += n / 3;" in fl


def test_each_face_is_set_up_through_the_ordinary_path():
    setup = _read("fxsetup.c")
    st = _code(_func_body(setup, "fxSetupTexture_NoLock"))
    assert re.search(r"if \(fxMesa->d3state == FXD3S_CUBE && !fxMesa->cfFaceSetup\)\s*return;", st)
    assert st.index("FXD3S_CUBE") < st.index("fxMesa->HaveCmbExt")
    face = _code(_func_body(setup, "fxSetupTextureFace"))
    for need in ("u->_Current = face;", "u->_ReallyEnabled = TEXTURE_2D_BIT;",
                 "fxMesa->cfFaceSetup = GL_TRUE;", "fxSetupTexture_NoLock(ctx);",
                 "fxMesa->cfFaceSetup = GL_FALSE;", "u->_Current = cur;",
                 "u->_ReallyEnabled = enabled;"):
        assert need in face, need
    assert face.index("fxMesa->cfFaceSetup = GL_TRUE;") < face.index("fxSetupTexture_NoLock(ctx);") \
        < face.index("fxMesa->cfFaceSetup = GL_FALSE;") < face.index("u->_Current = cur;")
    flush = _code(_func_body(_read("fxcube.c"), "fxcf_flush"))
    # the face draw is the LAST draw (a prime bin, depth only, goes down first, untextured)
    assert flush.index("fxSetupTextureFace(") < flush.rindex("grDrawVertexArrayContiguous(")
    assert "FX_grHints(GR_HINT_STWHINT, FXCF_HINT)" in flush
    assert "ti->sScale" in flush and "ti->tScale" in flush


def test_the_faces_are_stored_after_0_1_93s_copy_and_only_in_face_mode():
    tex = _read("fxddtex.c")
    ti = _code(_func_body(tex, "fxDDTexImage2D"))
    blk = ti[ti.index("if (fxcm_is_face(target))"):]
    blk = blk[:blk.index("return;")]
    assert blk.index("fxcmStoreFace(") < blk.index("fxcm_mode_cur == FXCM_FACE") \
        < blk.index("fxcfTexImage("), "the DOT3 copy first, then the hidden face, in face mode"
    sub = _code(_func_body(tex, "fxDDTexSubImage2D"))
    assert re.search(r"fxcm_mode_cur == FXCM_FACE && pixels\)\s*fxcfTexSubImage\(", sub)
    cti = _code(_func_body(tex, "fxDDCompressedTexImage2D"))
    assert re.search(r"fxcm_mode_cur == FXCM_FACE\)\s*fxcfCompressedTexImage\(", cti)
    cts = _code(_func_body(tex, "fxDDCompressedTexSubImage2D"))
    assert re.search(r"fxcm_mode_cur == FXCM_FACE\)\s*fxcfCompressedTexSubImage\(", cts)
    dl = _code(_func_body(tex, "fxDDTexDel"))
    assert dl.index("fxcfCubeDeleted(ctx, tObj)") < dl.index("if (!ti)"), \
        "a cube has no driver data: its faces must go before the no-ti branch frees the object"
    assert "tObj->Target == GL_TEXTURE_CUBE_MAP_ARB" in dl


def test_the_hidden_textures_live_on_the_eviction_list_and_die_with_the_context():
    cube = _read("fxcube.c")
    mk = _code(_func_body(cube, "fxcf_face_obj"))
    assert "_mesa_new_texture_object(ctx, 0, GL_TEXTURE_2D)" in mk, "name 0: never in the name table"
    assert "_mesa_save_texture_object(ctx, fo);" in mk, "the texture manager evicts from that list"
    fr = _code(_func_body(cube, "fxcf_free_face"))
    assert fr.index("_mesa_remove_texture_object(ctx, fo);") < fr.index("fxDDTexDel(ctx, fo);")
    img = _code(_func_body(cube, "fxcfTexImage"))
    assert img.index("fxst_eager = 0;") < img.index("fxDDTexImage2D(") < img.index("fxst_eager = eager;")
    dd = _read("fxdd.c")
    destroy = _code(_func_body(dd, "fxDDDestroyFxMesaContext"))
    assert destroy.index("fxcfFreeAll(fxMesa->glCtx);") < destroy.index("_tnl_DestroyContext")
    api = _code(_func_body(_read("fxapi.c"), "fxMesaDestroyContext"))
    assert api.index("fxDDDestroyFxMesaContext(fxMesa);") < api.index("_mesa_destroy_context("), \
        "the hidden faces must go while Mesa's shared texture list is whole"


def test_the_binner_uses_the_tested_decisions():
    cube = _code(_read("fxcube.c"))
    for fn in ("fxcf_face(", "fxcf_coords(", "fxcf_reject(", "fxcf_clip(",
               "fxcf_order_free(", "fxcf_relax("):
        assert fn in cube, fn
    tri = _code(_func_body(_read("fxcube.c"), "fxcf_tri"))
    # the fast path (one face) before the split, the split binned as key 2f+1
    assert tri.index("fxcf_room(ctx, f * 2, 3)") < tri.index("fxcf_split++")
    assert "fxcf_room(ctx, face * 2 + 1, 3)" in tri
    assert "rank[0] = e0;" in tri, "the element index is the edge order's tie-break"
    # [0.1.94 review] which end an original edge is cut from is decided by the
    # endpoints' VALUES (fxcf_first), never by the element index alone: the
    # same edge reaches the binner through separate vertex copies at other
    # indices (glDrawArrays, immediate mode, the compaction's gather chunks)
    edge = _code(_func_body(_read("fxcube.h"), "fxcf_edge_point"))
    assert "int lo = fxcf_first(rr[a], rr[b], rank[a], rank[b]) ? a : b;" in edge, \
        "the cut end must be chosen by the values (fxcf_first)"
    assert "rank[a] <= rank[b]" not in edge, "the element-index order is back"
    quad = _code(_func_body(_read("fxcube.c"), "fxcf_quad"))
    assert "fxcf_tri(ctx, e3, e0, e1);" in quad and "fxcf_tri(ctx, e3, e1, e2);" in quad, \
        "a quad as the fx path draws it (fan v3, v0, v1, v2): the depth pass's own triangles"


PRE_BIAS256 = "4e2927c"     # ICD 0.1.96: FXCF_SPLIT_BIAS 16


def test_the_bias_check_fails_on_0_1_96s_header(tmp_path):
    """[0.1.97] tests/native/test_icd_cubeface.c's header check pins
    FXCF_SPLIT_BIAS at 256..1024 (16 and 64 left holes in DOOM 3's glass on
    .124, evidence perf_1217/d3ref). Built over 0.1.96's fxcube.h (4e2927c,
    bias 16) it must FAIL exactly that check - and nothing else, so 0.1.97
    changes the bias and nothing the other checks see."""
    d = _glide_dir()
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the failing-first run of the bias check did NOT run")
    old = {}
    for name in ("fxcube.h", "fxdoom3.h"):
        r = subprocess.run(["git", "-C", str(d), "show", f"{PRE_BIAS256}:src/mesa/drivers/glide/{name}"],
                           capture_output=True)
        if r.returncode:
            pytest.skip(f"the fork clone has no {PRE_BIAS256} - the failing-first run of the bias check did NOT run")
        old[name] = r.stdout
    assert b"#define FXCF_SPLIT_BIAS 16\n" in old["fxcube.h"], "4e2927c is the header BEFORE the change"
    w = tmp_path / "a" / "b"
    w.mkdir(parents=True)
    (w / "fxcube_pin.h").write_bytes(old["fxcube.h"])
    (w / "fxdoom3_pin.h").write_bytes(old["fxdoom3.h"])
    for name in ("munit.h", "test_icd_cubeface.c"):
        shutil.copy(NATIVE / name, w / name)
    exe = w / "t"
    r = subprocess.run([cc, "-std=c11", "-O0", "-Wall", "-I", str(w), str(w / "test_icd_cubeface.c"), "-lm",
                        "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
    out = run.stdout
    assert "pinned copies" in out, "the run did not take the 4e2927c header:\n" + out[-2000:]
    fails = [ln.strip() for ln in out.splitlines() if "[FAIL]" in ln]
    assert fails == ["[FAIL] header_under_test"], \
        "0.1.96's header must fail exactly the header check (its bias):\n" + out[-3000:]
    assert "at least 256 depth steps" in out + run.stderr, (out + run.stderr)[-2000:]


def test_the_separate_copies_check_fails_on_the_element_index_order(tmp_path):
    """[0.1.94 review] tests/native/test_icd_cubeface.c's
    a_shared_edge_through_separate_vertex_copies_is_cut_at_the_same_bits, built
    over the fork's fxcube.h as integrated (43b2e84: an original edge cut from
    the end with the lower ELEMENT INDEX), must FAIL - the check sees the defect
    - while every other check of that file still passes there. The two
    headers' fxdoom3.h are the same file; both come from 43b2e84."""
    d = _glide_dir()
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the failing-first run of the separate-copies check did NOT run")
    old = {}
    for name in ("fxcube.h", "fxdoom3.h"):
        r = subprocess.run(["git", "-C", str(d), "show", f"{PRE_REVIEW}:src/mesa/drivers/glide/{name}"],
                           capture_output=True)
        if r.returncode:
            pytest.skip(f"the fork clone has no {PRE_REVIEW[:7]} - the failing-first run of the "
                        "separate-copies check did NOT run")
        old[name] = r.stdout
    assert b"fxcf_first" not in old["fxcube.h"], "43b2e84 is the header BEFORE the fix"
    # two levels down: the test's own ../../voodoo-cleanroom/build include
    # (the true source) must resolve nowhere, so it takes the pins given here
    w = tmp_path / "a" / "b"
    w.mkdir(parents=True)
    (w / "fxcube_pin.h").write_bytes(old["fxcube.h"])
    (w / "fxdoom3_pin.h").write_bytes(old["fxdoom3.h"])
    for name in ("munit.h", "test_icd_cubeface.c"):
        shutil.copy(NATIVE / name, w / name)
    exe = w / "t"
    r = subprocess.run([cc, "-std=c11", "-O0", "-Wall", "-DOLD_HEADER", "-I", str(w),
                        str(w / "test_icd_cubeface.c"), "-lm", "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
    out = run.stdout
    assert "pinned copies" in out, "the run did not take the 43b2e84 header:\n" + out[-2000:]
    fails = [ln.strip() for ln in out.splitlines() if "[FAIL]" in ln]
    assert fails == ["[FAIL] a_shared_edge_through_separate_vertex_copies_is_cut_at_the_same_bits"], \
        "the element-index order must fail exactly the separate-copies check:\n" + out[-3000:]
    m = re.search(r"\((\d+) edges cut, (\d+) cut points on them, (\d+) mismatched\)", out)
    assert m and int(m.group(3)) > int(m.group(2)), \
        "most cut points of an edge reached through separate copies differ on 43b2e84:\n" + out[-2000:]


def test_the_counters_reach_the_totals_line_and_the_mode_its_log_line():
    cube = _code(_read("fxcube.c"))
    for ctr in ("fxcf_draws++", "fxcf_split++", "fxcf_switches++", "fxcf_tris++",
                "fxcf_pieces++", "fxcf_relaxed++", "fxcf_primed +=", "fxcf_levels++", "fxcf_prims"):
        assert ctr in cube, ctr
    api = _read("fxapi.c")
    tot = api[api.index("cubeface totals"):]
    tot = tot[:tot.index(");")]
    for ctr in ("fxcf_draws", "fxcf_split", "fxcf_switches", "fxcf_notready", "fxcf_noraster",
                "fxcf_soft", "fxcf_prims", "fxcf_lost", "fxcf_stale", "fxcf_layout",
                "fxcf_paletted", "fxcf_early", "fxcf_primed"):
        assert ctr in tot, ctr
    assert re.search(r'fxcm_mode_cur == FXCM_FACE \? "face"', api), \
        "the context-creation line must name the mode"


def test_the_bins_are_drawn_before_the_raster_primitive_leaves_triangles():
    """[0.1.94 review] The face binner holds triangles and draws them later;
    fxRasterPrimitive programs the cull mode and depth bias per raster primitive
    (culling and the bias for GL_TRIANGLES only). A face draw whose vertex
    buffer goes on from triangles to points or lines therefore draws its bins
    when the raster primitive LEAVES GL_TRIANGLES - before raster_primitive,
    fxSetupCull and fxSetupZBias change - and counts it (fxcf_early, in the
    cubeface totals). RUN by test_icd_cubeface_raster_real.py; this ties the
    call site."""
    tris = _code(_read("fxtris.c"))
    m = re.search(r"\bvoid\s+fxRasterPrimitive\s*\(\s*GLcontext[^;{)]*\)\s*\{", tris)
    assert m, "fxRasterPrimitive's definition (not the RASTERIZE macro's call)"
    rp = _func_body(tris[m.start():], "fxRasterPrimitive")
    leave = rp.index("fxcfLeaveTriangles( ctx );")
    assert leave < rp.index("fxMesa->raster_primitive = prim;") < rp.index("fxSetupCull(ctx);") \
        < rp.index("fxSetupZBias(ctx);"), "the bins must be drawn before the new primitive's state"
    guard = rp[:leave]
    assert re.search(r"if \(\(fxMesa->render_index & FX_CUBE_BIT\)\s*&& fxMesa->raster_primitive == "
                     r"GL_TRIANGLES && prim != GL_TRIANGLES\)\s*$", guard), \
        "only a face draw, only when the raster primitive leaves GL_TRIANGLES"
    cube = _read("fxcube.c")
    lt = _code(_func_body(cube, "fxcfLeaveTriangles"))
    assert re.search(r"if \(fxcf_flush_bins\(ctx\)\)\s*fxcf_early\+\+;", lt)
    fb = _code(_func_body(cube, "fxcf_flush_bins"))
    assert "if (!fxcf.cube)\n      return 0;" in fb, "outside a face draw it does nothing"
    assert "fxcf.runKey = -1;" in fb, "ordered: the run drawn is over"
    assert "extern void fxcfLeaveTriangles(GLcontext *ctx);" in _read("fxdrv.h")


def test_the_dot3_path_is_untouched():
    setup = _code(_read("fxsetup.c"))
    for fn in ("fxd3PaletteForDraw", "fxd3_palette_for_setup", "fxcm_sample", "fxcm_kind",
               "fxd3_download"):
        assert "fxcf" not in _func_body(setup, fn), fn
    store = _code(_func_body(_read("fxddtex.c"), "fxcmStoreFace"))
    assert "fxcf" not in store
