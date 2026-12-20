"""voodoo-cleanroom ICD 0.1.100: RETROGL_LIGHTSPLIT, opt-in (fork retro3dfx-gl, branch
retro3dfx-0100-lightsplit: src/mesa/drivers/glide/fxlsplit.h + fxlsplit.c, hooks in fxtris.c,
fxvb.c, fxsetup.c, fxapi.c, fxdd.c, fxdrv.h, Makefile.mgw; ICD queue item B1 step 2).

In RETROGL_DOT3=vertex DOOM 3's light term is computed at each vertex and the chip interpolates
it; on a big triangle near a light that reads 0.73 of the per-pixel reference over a lit wall.
The light split cuts such a triangle at its edge midpoints, each edge decided from its own two
vertices, and gives every new vertex - and every clip vertex - the term of its own light vector.
Revision 2 (0.1.100-lsplit2) draws every pixel exactly once: only an edge two gathered triangles
share is cut, nothing is drawn under the pieces, so DOOM 3's GL_DST_ALPHA, GL_ZERO bump pass -
which revision 1 refused, cutting nothing on .124 - is cut. Revision 3 (0.1.100-lsplit3) cuts
exactly what revision 2 cut at less cost: only a candidate edge (fxls_edge_cand, a square-root free
bound) is filed or asked about, a triangle with none goes straight to the draw's own batch, and a
shared edge's midpoint term is computed once. Revision 4 (0.1.100-lsplit4) cuts exactly what
revision 3 cut: the edge set probes a range sized to the draw (the 64 KB set's random probes were
1,235 of the light split's 7,014 profile samples on .124) and grows with every edge kept, so only
the largest range ever draws a set early - where revision 3 drew it.
tests/native/test_icd_lightsplit.c proves the decisions (fxlsplit.h, pinned here byte for byte);
this file ties them to the TRUE source in the fork clone: the switch and its default, the build
list, who is a candidate and that a candidate keeps the fast path, that only a draw the render
start accepts gets the split's tables and that the finish gives index 0's back, the refusals
(none of them a blend), the gather into an edge set and its flushes, that a triangle is drawn
whole or as its pieces and never both, the clip vertices copied out of the VB, the terms flag
reset per draw, the clip interpolation wrapped and unwrapped, the counters and their log line,
the arrays freed with the context. Skips loudly when no fork clone carries fxlsplit.h.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
PIN = ROOT / "tests" / "native" / "fxlsplit_pin.h"


def _glide_dir():
    """The clone to check, chosen by its HISTORY (icd_fork_history.LIGHTSPLIT) or by carrying
    fxlsplit.h: a clone at or after the change that lost the file FAILS below instead of
    skipping as an old one; a clone before it (fork master 0.1.99) skips loudly."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import icd_fork_history as ifh

    d, why = ifh.pick_clone(CANDIDATES, ifh.LIGHTSPLIT, exists=lambda p: (p / "fxsetup.c").is_file(),
                            probe=lambda p: (p / "fxlsplit.h").is_file())
    if d is None:
        pytest.skip("no retro3dfx-gl clone at or after the RETROGL_LIGHTSPLIT change (" + why + ") - "
                    "the ICD 0.1.100 RETROGL_LIGHTSPLIT source checks did NOT run")
    return d


def _read(name):
    return (_glide_dir() / name).read_text(errors="replace")


def _code(src):
    """src without comments: a call named only in a comment is not a call"""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _func_body(src, name):
    src = _code(src)
    # a DEFINITION: the name opens its line (after a return type, if any) and its parameter
    # list runs straight into the body - a call inside a macro or a statement never does
    m = re.search(r"^[\w \t\*]*\b%s\s*\([^;{}#]*\)\s*\{" % re.escape(name), src, flags=re.M)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def _at(s, sub):
    """where sub is in s - a failed assertion naming it, never a bare ValueError"""
    i = s.find(sub)
    assert i >= 0, f"{sub!r} is not in the source where this check expects it"
    return i


def _squash(s):
    return re.sub(r"\s+", "", s)


def test_the_pin_is_the_fork_header_byte_for_byte():
    d = _glide_dir()
    assert (d / "fxlsplit.h").is_file(), f"{d} is at or after the RETROGL_LIGHTSPLIT change and has no fxlsplit.h"
    assert PIN.read_bytes() == (d / "fxlsplit.h").read_bytes(), \
        "tests/native/fxlsplit_pin.h differs from the fork's fxlsplit.h - copy it again"


def test_the_switch_is_opt_in_and_unset_is_0199():
    """0.1.100 (the release): fxdm_offon - only an on word is FXDM_ON; unset, an off word and any
    other value are FXDM_OFF, the last logged unknown - so an unset RETROGL_LIGHTSPLIT is 0.1.99
    exactly (no candidate is made). The candidate builds read it with fxdm_onoff (unset = on)."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import icd_fork_history as ifh

    rd = _squash(_func_body(_read("fxsetup.c"), "fxDoom3ReadSwitches"))
    released = ifh.at_or_after(_glide_dir(), ifh.LIGHTSPLIT_OPTIN,
                               lambda: "fxdm_offon(getenv(\"RETROGL_LIGHTSPLIT\")" in _read("fxsetup.c"))
    if not released:
        # a candidate build (revisions 1-4, before d9b2ed2): unset was ON
        assert 'fxls_mode_cur=fxdm_onoff(getenv("RETROGL_LIGHTSPLIT"),&fxls_known);' in rd
        pytest.skip("the clone is a RETROGL_LIGHTSPLIT candidate (default on), before 0.1.100's opt-in "
                    "d9b2ed2 - the opt-in checks did NOT run")
    assert 'fxls_mode_cur=fxdm_offon(getenv("RETROGL_LIGHTSPLIT"),&fxls_known);' in rd
    assert 'fxdm_onoff(getenv("RETROGL_LIGHTSPLIT")' not in rd, "RETROGL_LIGHTSPLIT is default-on again"
    offon = _squash(_func_body(_read("fxdoom3.h"), "fxdm_offon"))
    assert "intmode=FXDM_OFF,k=1;" in offon and "if(fxdm_on_word(e))mode=FXDM_ON;" in offon
    assert "elseif(!(fxdm_unset(e)||fxdm_off_word(e)))k=0;" in offon
    assert "FXDM_ON" not in offon.replace("if(fxdm_on_word(e))mode=FXDM_ON;", ""), \
        "fxdm_offon turns the switch on somewhere other than for an on word"
    assert re.search(r"int\s+fxls_mode_cur\s*=\s*-1\s*,\s*fxls_known\s*=\s*1\s*;", _code(_read("fxlsplit.c")))
    api = _read("fxapi.c")
    assert 'fxls_known ? "" : " [unknown value: 0 applies]"' in api


def test_the_icd_build_compiles_the_light_split():
    mk = _read("../../Makefile.mgw")
    block = mk[_at(mk, "DRIVER_SOURCES = \\"):]
    block = block[:_at(block, "else")]
    assert "drivers/glide/fxcube.c \\" in block and "drivers/glide/fxlsplit.c" in block, \
        "fxlsplit.c is not in the ICD build's DRIVER_SOURCES (Makefile.mgw)"


def test_a_candidate_is_a_vertex_mode_dot3_state_and_keeps_the_fast_path():
    body = _func_body(_read("fxtris.c"), "fxDDChooseRenderState")
    reset = _at(body, "fxMesa->lsCandidate = GL_FALSE;")
    cube = _at(body, "if (fxMesa->d3state == FXD3S_CUBE)")
    assert reset < cube, "lsCandidate must be cleared before the face path can return"
    m = re.search(r"fxMesa->lsCandidate\s*=\s*(\(.*?\));", body[cube:], flags=re.S)
    assert m, "the candidate decision is missing"
    cond = _squash(m.group(1))
    for need in ("(fxMesa->d3state==FXD3S_DOT3||fxMesa->d3state==FXD3S_DOT3V)",
                 "fxd3_mode_cur==FXD3_VERTEX", "fxls_mode_cur==FXDM_ON",
                 "!(flags&(ANY_FALLBACK_FLAGS|ANY_RASTER_FLAGS|DD_POINT_SIZE|DD_POINT_ATTEN))"):
        assert need in cond, f"the candidate decision lacks {need}"
    after = body[cube + m.end():]
    nxt = _at(after, "if (flags & (ANY_FALLBACK_FLAGS|ANY_RASTER_FLAGS))")
    assert "return" not in after[:nxt], "a candidate must go on to the index-0 tables, not return"
    # the tables a candidate keeps are index 0's, and fx_tabs_index0 restores exactly those
    tabs = _squash(_func_body(_read("fxtris.c"), "fx_tabs_index0"))
    for line in ("tnl->Driver.Render.Points=rast_tab[0].points;",
                 "tnl->Driver.Render.Line=rast_tab[0].line;",
                 "tnl->Driver.Render.ClippedLine=rast_tab[0].line;",
                 "tnl->Driver.Render.Triangle=rast_tab[0].triangle;",
                 "tnl->Driver.Render.Quad=rast_tab[0].quad;",
                 "tnl->Driver.Render.PrimTabVerts=fx_render_tab_verts;",
                 "tnl->Driver.Render.PrimTabElts=fx_render_tab_elts;",
                 "tnl->Driver.Render.ClippedPolygon=fxFastRenderClippedPoly;"):
        assert line in tabs, f"fx_tabs_index0 lacks {line}"
    sq = _squash(body)
    assert "if(index==0){tnl->Driver.Render.PrimTabVerts=fx_render_tab_verts;" \
           "tnl->Driver.Render.PrimTabElts=fx_render_tab_elts;" \
           "tnl->Driver.Render.ClippedPolygon=fxFastRenderClippedPoly;" in sq, \
        "fxDDChooseRenderState's index-0 tables changed - fx_tabs_index0 must follow them"


def test_the_bit_is_its_own_and_never_indexes_the_raster_table():
    drv = _code(_read("fxdrv.h"))
    assert re.search(r"#define\s+FX_LSPLIT_BIT\s+0x40\b", drv)
    assert re.search(r"#define\s+FX_CUBE_BIT\s+0x20\b", drv)
    tris = _code(_read("fxtris.c"))
    assert re.search(r"#define\s+FX_MAX_TRIFUNC\s+0x20\b", tris)
    assert not re.search(r"rast_tab\[\s*fxMesa->render_index", tris), \
        "render_index may carry FX_LSPLIT_BIT: it must never index rast_tab"


def test_only_a_draw_the_render_start_accepts_gets_the_split_tables():
    tries = _squash(_func_body(_read("fxtris.c"), "fxlsTryRender"))
    assert "if(fxlsRenderStart(ctx)){fxlsInstallRender(ctx,rast_tab[0].points,rast_tab[0].line);" \
           "fxMesa->render_index|=FX_LSPLIT_BIT;}" in tries
    inst = _squash(_func_body(_read("fxlsplit.c"), "fxlsInstallRender"))
    for line in ("tnl->Driver.Render.Triangle=fxls_triangle;", "tnl->Driver.Render.Quad=fxls_quad;",
                 "tnl->Driver.Render.PrimTabVerts=_tnl_render_tab_verts;",
                 "tnl->Driver.Render.PrimTabElts=_tnl_render_tab_elts;",
                 "tnl->Driver.Render.ClippedPolygon=fxls_clipped_poly;"):
        assert line in inst, f"fxlsInstallRender lacks {line}"
    # the render start: after the palette set the terms and after the projective switch
    # chose the clip interpolation the wrapper wraps (run_render reads the tables after it)
    start = _func_body(_read("fxvb.c"), "fxCheckTexSizes")
    pal = _at(start, "fxd3PaletteForDraw(ctx);")
    proj = _at(start, "tnl->Driver.Render.Interp = setup_tab[fxMesa->SetupIndex].interp;")
    t = _at(start, "fxlsTryRender(ctx);")
    assert pal < t and proj < t
    assert _squash(start).count("if(fxMesa->lsCandidate)fxlsTryRender(ctx);") == 1
    assert "Render.Start = fxCheckTexSizes;" in _code(_read("fxtris.c"))


def test_the_finish_draws_the_batches_and_gives_index_0_back():
    fin = _squash(_func_body(_read("fxtris.c"), "fxRenderFinish"))
    assert "if(fxMesa->render_index&FX_LSPLIT_BIT){fxlsRenderFinish(ctx);fx_tabs_index0(ctx);" \
           "fxMesa->render_index&=~FX_LSPLIT_BIT;}" in fin
    raster = _squash(_func_body(_read("fxtris.c"), "fxRasterPrimitive"))
    assert "if((fxMesa->render_index&FX_LSPLIT_BIT)&&fxMesa->raster_primitive==GL_TRIANGLES" \
           "&&prim!=GL_TRIANGLES)fxlsLeaveTriangles(ctx);" in raster
    lsfin = _squash(_func_body(_read("fxlsplit.c"), "fxlsRenderFinish"))
    assert _at(lsfin, "fxls_flush(ctx);") < _at(lsfin, "tnl->Driver.Render.Interp=fxls.next;")
    assert "fxls.active=GL_FALSE;" in lsfin
    assert "fxls_flush(ctx);" in _squash(_func_body(_read("fxlsplit.c"), "fxlsLeaveTriangles"))


def test_the_render_start_refuses_what_it_cannot_cut():
    st = _func_body(_read("fxlsplit.c"), "fxlsRenderStart")
    sq = _squash(st)
    assert "fxls_own_n=fxls_pc_n=fxls_pool_n=fxls_pend_n=fxls_cv_n=0;" in sq
    assert "if(fxMesa->d3state!=FXD3S_DOT3&&fxMesa->d3state!=FXD3S_DOT3V)returnGL_FALSE;" in sq
    assert "if(!fxd3_vterms_norm||!tc||!tc->data||tc->size<3||!tc->stride){fxls_noterms++;" \
           "returnGL_FALSE;}" in sq
    assert "constintswrite=ctx->Stencil.Enabled&&ctx->Stencil.WriteMask[0]&&(ctx->Stencil.FailFunc[0]" \
           "!=GL_KEEP||ctx->Stencil.ZFailFunc[0]!=GL_KEEP||ctx->Stencil.ZPassFunc[0]!=GL_KEEP);" in sq
    assert "constintplan=fxls_depth_plan(ztest,ctx->Depth.Mask,ctx->Depth.Func,swrite);" in sq
    assert "constintwrgb=ctx->Color.ColorMask[RCOMP]||ctx->Color.ColorMask[GCOMP]" \
           "||ctx->Color.ColorMask[BCOMP];" in sq
    assert "constintwhy=fxls_refusal(fxMesa->s2split||tnl->Driver.Render.Multipass!=NULL,plan,wrgb," \
           "ctx->Color.AlphaEnabled);" in sq
    assert "if(why!=FXLS_WHY_CUT){fxls_why[why]++;returnGL_FALSE;}" in sq
    assert "fxls.relax=plan==FXLS_RELAX&&ztest?GL_TRUE:GL_FALSE;" in sq
    assert "if(VB->Size>FXLS_CV_BASE||!fxls_arrays(VB->Size)||tnl->Driver.Render.Interp==fxls_interp)" \
           "{fxls_why[FXLS_WHY_ARRAYS]++;returnGL_FALSE;}" in sq
    wrap = _at(sq, "fxls.next=tnl->Driver.Render.Interp;tnl->Driver.Render.Interp=fxls_interp;")
    assert _at(sq, "fxls.active=GL_TRUE;") > wrap
    # exact coverage is right under any blend: nothing in the light split asks for one
    # (revision 1 refused DOOM 3's GL_DST_ALPHA, GL_ZERO and cut nothing)
    for f in ("fxlsplit.c", "fxlsplit.h"):
        code = _code(_read(f))
        assert "Blend" not in code and "fxls_overwrites" not in code, \
            f"{f} asks for the blend again - the cut is exact coverage, right under any blend"


def test_triangles_are_gathered_into_an_edge_set_and_decided_at_a_flush():
    c = _read("fxlsplit.c")
    tri = _squash(_func_body(c, "fxls_tri"))
    assert "if(!fxls.active||e0>=fxls_size||e1>=fxls_size||e2>=fxls_size){fxls_now(ctx," in tri
    # revision 4: room is made by growing the set; only the largest range draws it first
    assert _at(tri, "if(!fxls_room(1))fxls_flush(ctx);") < _at(tri, "fxls_gather(ctx,e0,e1,e2);")
    assert "FXLS_SET_TRIS)fxls_flush" not in _squash(_code(c)), \
        "revision 3's fixed-size flush is back - a sized set would be drawn early"
    g = _squash(_func_body(c, "fxls_gather"))
    # revision 3: the long edges from the positions first, the light vectors only then, and a
    # triangle with no candidate edge (or no area) straight to the own batch, before the set
    assert _at(g, "cands=fxls_longs(&n0,&n1,&n2);") < _at(g, "fxls_node_l(g0,&n0);") \
        < _at(g, "cands=fxls_cands_of(&n0,&n1,&n2,cands);")
    assert "facing=cands?fxls_facing(n0.v,n1.v,n2.v):-1;" in g
    quick = _at(g, "if(facing<0){if(fxls_own_n+3>FXLS_OWN_MAX)fxls_draw(ctx);"
                   "fxls_own3((GrVertex*)n0.v,(GrVertex*)n1.v,(GrVertex*)n2.v);fxls_quick++;return;}")
    assert quick < _at(g, "if(fxls_pend_n==0)fxls_set_begin(&fxls_edges,fxls_draw_bits);") \
        < _at(g, "fxls_pend_n++;")
    assert _at(g, "fxls_pend_c[fxls_pend_n]=(unsignedchar)cands;") < _at(g, "fxls_pend_n++;")
    assert _at(g, "fxls_pend_f[fxls_pend_n]=(unsignedchar)facing;") < _at(g, "fxls_pend_n++;")
    assert "fxls_set_file_cands(&fxls_edges,g0,g1,g2,&n0,&n1,&n2,facing,cands);" in g
    assert "fxls_set_file(" not in g, "the gather files every long edge again (revision 2)"
    fl = _squash(_func_body(c, "fxls_flush"))
    assert fl == "staticvoidfxls_flush(GLcontext*ctx){fxls_decide(ctx);fxls_draw(ctx);fxls_cv_n=0;}" \
        or "fxls_decide(ctx);fxls_draw(ctx);fxls_cv_n=0;" in fl
    # a triangle is drawn whole or as its pieces, never both: nothing under the pieces
    dec = _squash(_func_body(c, "fxls_decide"))
    assert "fxls_start_levels_tm(&fxls_edges,e,n,fxls_pend_f[t],cands,lev,tm);" in dec
    assert "made=fxls_split_tm(&n0,&n1,&n2,lev,1,tm,&s);" in dec
    branch = dec[_at(dec, "made=fxls_split_tm("):]
    assert "if(made){" in branch and \
        "}elsefxls_own3(fxls_vert(fxMesa,e[0]),fxls_vert(fxMesa,e[1]),fxls_vert(fxMesa,e[2]));" in branch
    assert dec.count("fxls_own3(") == 1, "a triangle reaches the own batch some other way"
    assert "fxls_pend_n=0;" in dec
    # the batches: the draw's own with its depth state, then the pieces relaxed
    dr = _squash(_func_body(c, "fxls_draw"))
    assert _at(dr, "grDrawVertexArray(GR_TRIANGLES,fxls_own_n,fxls_own);") \
        < _at(dr, "if(fxls.relax){fxls_chip(ctx,GL_TRUE);fxls_relaxed++;}") \
        < _at(dr, "grDrawVertexArray(GR_TRIANGLES,fxls_pc_n,fxls_pc);")
    assert dr.endswith("fxls_pool_n=0;fxls_chip(ctx,GL_FALSE);}")


def test_a_set_begins_at_the_draw_s_range_and_grows_rather_than_fill_early():
    """Revision 4: the draw's triangles (before clipping) size its sets; a set that must hold more
    grows through the header's fxls_set_room (the code the native tests run against revision 3),
    and the next set begins at the grown range."""
    c = _read("fxlsplit.c")
    room = _squash(_func_body(c, "fxls_room"))
    assert "if(!fxls_pend_n){constunsignedintb=fxls_set_bits_for(k);if(b>fxls_draw_bits)" \
           "fxls_draw_bits=b;returnk<=(1u<<(fxls_draw_bits-3))?GL_TRUE:GL_FALSE;}" in room
    assert "grown=fxls_set_room(&fxls_edges,fxls_pend_n,k);" in room
    assert "if(grown>0){fxls_grown+=(unsignedlong)grown;fxls_draw_bits=fxls_edges.bits;}" in room
    assert room.endswith("returngrown>=0?GL_TRUE:GL_FALSE;}")
    start = _squash(_func_body(c, "fxlsRenderStart"))
    assert _at(start, "fxls_draw_bits=fxls_set_bits_for(fxls_draw_tris(VB));") \
        < _at(start, "fxls_l[i][0]=p[0];")
    tris = _squash(_func_body(c, "fxls_draw_tris"))
    for case in ("caseGL_POINTS:caseGL_LINES:caseGL_LINE_LOOP:caseGL_LINE_STRIP:break;",
                 "caseGL_TRIANGLES:t+=n/3;break;", "caseGL_QUADS:t+=(n/4)*2;break;",
                 "default:t+=n>2?n-2:0;break;"):
        assert case in tris, f"fxls_draw_tris lacks {case}"
    tot = _func_body(c, "fxlsLogTotals")
    assert "(revision 4)" in tot and "growth(s) to a bigger range" in tot and "fxls_grown" in tot
    h = _squash(_code(_read("fxlsplit.h")))
    # every probe stays in the set's range; a grow re-files what it kept at the new range
    assert h.count("constunsignedintmask=(1u<<s->bits)-1u;unsignedinti=fxls_slot(key,s->bits);") == 2
    assert "return(key*2654435761u)>>(32-bits);" in h
    assert "FXLS_SET_SIZE-1" not in h, "a probe wraps over the whole table again"
    grow = _squash(_func_body(_read("fxlsplit.h"), "fxls_set_grow"))
    assert _at(grow, "keep[n++]=s->slot[i];") < _at(grow, "fxls_set_begin(s,s->bits+1);") \
        < _at(grow, "s->slot[j]=keep[i];s->slot[j].gen=s->cur;")


def test_a_clipped_polygon_keeps_copies_of_its_clip_vertices():
    """Mesa's clipper makes every clipped primitive's new vertices from VB->Count again
    (t_vb_cliptmp.h, LastClipped = Count): a gathered triangle must hold copies, not slots."""
    c = _read("fxlsplit.c")
    cp = _squash(_func_body(c, "fxls_clipped_poly"))
    assert "for(i=0;i<n;i++)if(elts[i]>=count)fresh++;" in cp
    assert "if(!fxls.active||n>FXLS_POLY_MAX||fresh>FXLS_CV_MAX){" in cp
    flush = _at(cp, "if(!fxls_room(n-2)||fxls_cv_n+fresh>FXLS_CV_MAX){fxls_flush(ctx);"
                    "(void)fxls_room(n-2);}")
    copy = _at(cp, "fxls_cv[fxls_cv_n]=fxMesa->verts[elts[i]];")
    assert flush < copy, "the copies must go in after the flush that empties the store"
    for line in ("fxls_cvl[fxls_cv_n][0]=fxls_l[elts[i]][0];", "fxls_cvl[fxls_cv_n][2]=fxls_l[elts[i]][2];",
                 "g[i]=FXLS_CV_BASE+fxls_cv_n++;", "for(i=2;i<n;i++)fxls_gather(ctx,g[0],g[i-1],g[i]);"):
        assert line in cp, f"fxls_clipped_poly lacks {line}"
    assert "returng>=FXLS_CV_BASE?fxls_cv+(g-FXLS_CV_BASE):fxMesa->verts+g;" in _squash(_func_body(c, "fxls_vert"))
    assert "returng>=FXLS_CV_BASE?fxls_cvl[g-FXLS_CV_BASE]:fxls_l[g];" in _squash(_func_body(c, "fxls_lvec"))
    assert re.search(r"typedef\s+char\s+fxls_check_keys\[\s*FXLS_CV_BASE\s*\+\s*FXLS_CV_MAX\s*<=\s*"
                     r"FXLS_MAX_VERTS\s*\?\s*1\s*:\s*-1\s*\]\s*;", _code(c)), \
        "the compile-time check that a gather index fits an edge key is gone"
    arr = _squash(_func_body(c, "fxls_arrays"))
    assert "fxls_cv=(GrVertex*)ALIGN_MALLOC(FXLS_CV_MAX*sizeof(GrVertex),32);" in arr
    free_ = _squash(_func_body(c, "fxlsFreeAll"))
    assert "ALIGN_FREE(fxls_cv);fxls_cv=NULL;" in free_ and "FREE(fxls_cvl);fxls_cvl=NULL;" in free_


def test_the_terms_flag_is_set_for_this_draw_only():
    pal = _func_body(_read("fxsetup.c"), "fxd3PaletteForDraw")
    first = _at(pal, "fxd3_vterms_norm = 0;")
    assert "return" not in pal[:first], "the flag must be cleared before the palette can return"
    sq = _squash(pal)
    assert sq.count("fxd3_vterms_norm=") == 2, "the flag is written twice: cleared, then set once"
    assert "fxd3_vterms_norm=kind==FXCM_KIND_NORM&&stride&&tc->size>=3;" in sq
    # the palette runs for every DOT3 draw's render start, before the light split is tried
    start = _squash(_func_body(_read("fxvb.c"), "fxCheckTexSizes"))
    assert "if(fxMesa->d3state==FXD3S_DOT3||fxMesa->d3state==FXD3S_DOT3V)fxd3PaletteForDraw(ctx);" in start


def test_a_clip_vertex_gets_the_term_of_its_own_light_vector():
    sq = _squash(_func_body(_read("fxlsplit.c"), "fxls_interp"))
    assert _at(sq, "fxls.next(ctx,t,dst,out,in,force_boundary);") < _at(sq, "fxls_clipfix++;")
    assert "if(fxls.active&&dst<fxls_size&&out<fxls_size&&in<fxls_size)" in sq
    assert "fxls_l[dst][c]=fxls_l[out][c]+t*(fxls_l[in][c]-fxls_l[out][c]);" in sq
    assert "fxMesa->verts[dst].pargb[3]=fxls_pack(fxls_term(fxls_l[dst][0],fxls_l[dst][1],fxls_l[dst][2]));" in sq


def test_the_counters_reach_the_log_and_the_arrays_go_with_the_context():
    api = _code(_read("fxapi.c"))
    i = _at(api, "fxlsLogTotals();")
    guard = _squash(api[max(0, i - 200):i])
    assert guard.endswith("if(fxd3_mode_cur==FXD3_VERTEX&&fxls_mode_cur==FXDM_ON)")
    assert "extern void fxlsLogTotals(void);" in _code(_read("fxdrv.h"))
    tot = _func_body(_read("fxlsplit.c"), "fxlsLogTotals")
    assert '"lightsplit totals: RETROGL_LIGHTSPLIT=1' in tot
    args = _squash(tot[tot.rfind('"') + 1:])
    for c in ("fxls_draws", "fxls_why[FXLS_WHY_WALKS]", "fxls_why[FXLS_WHY_DEPTH]", "fxls_why[FXLS_WHY_RGB]",
              "fxls_why[FXLS_WHY_ATEST]", "fxls_why[FXLS_WHY_ARRAYS]", "fxls_noterms", "fxls_tris",
              "fxls_quick", "fxls_sets", "fxls_shared", "fxls_outline", "fxls_cut", "fxls_pieces", "fxls_mids",
              "fxls_relaxed", "FXCF_SPLIT_BIAS", "fxls_clipfix", "fxls_lost"):
        assert c in args, f"the totals line no longer prints {c}"
    fmt = tot[_at(tot, '"lightsplit totals'):tot.rfind('"')]
    assert len(re.findall(r"%l?[ud]", fmt)) == args.count(",") , "the totals line's formats and arguments differ"
    assert '"doom3: RETROGL_LIGHTSPLIT=%d%s (fxlsplit.h) - %s"' in api
    dd = _squash(_func_body(_read("fxdd.c"), "fxDDDestroyFxMesaContext"))
    assert _at(dd, "fxcfFreeAll(fxMesa->glCtx);") < _at(dd, "fxlsFreeAll();") \
        < _at(dd, "_tnl_DestroyContext(fxMesa->glCtx);")
