"""voodoo-cleanroom ICD 0.1.103 candidate: RETROGL_UBCOLOR, opt-in (fork retro3dfx-gl, branch
retro3dfx-0103-ubcolor: src/mesa/drivers/glide/fxubcol.h, hooks in tnl/t_array_import.c,
tnl/t_pipeline.c, tnl/t_context.h, tnl/t_vtx_exec.c, tnl/t_save_playback.c and the fx driver's
fxvbtmp.h, fxtris.c, fxsetup.c, fxdd.c, fxapi.c, fxdrv.h; clean-room lane, 2026-12-20).

Quake III-engine games hand every draw a GL_UNSIGNED_BYTE colour array. tnl converts it to floats
(math/m_translate.c, UBYTE_TO_FLOAT = i / 255.0f) and the emit packs each float back into a byte
(fxvbtmp.h fx_pack_ub). With RETROGL_UBCOLOR on, the bytes go into the vertex instead.
tests/native/test_icd_ubcolor.c proves the copy writes what the round trip wrote, for all 256
bytes, and the accept table (fxubcol.h, pinned here byte for byte). This file ties that to the
TRUE source in the fork clone:

* the pin is the fork's fxubcol.h, which includes nothing; the float path the native test copies
  (the table, the translate macro, fx_pack_ub and the emit's four pack lines) is still the
  source's;
* the switch is read once, with fxubcol_mode, reaches tnl only through ColorUBDefer, and the
  setting and the totals are logged;
* OFF IS 0.1.102: with ColorUBDefer false the deferral returns at its first test, so VB->ColorUB
  stays NULL, and every new path is behind VB->ColorUB;
* the deferral keeps the array cache's own pointer (never a copy) and leaves the COLOR0 input
  without data; _tnl_run_pipeline makes the floats before any stage unless the driver accepted
  the draw, and clears the acceptance at every run;
* fxRunPipeline decides from the state validated just above it, before the pipeline runs;
* the emit takes the bytes only while ColorPtr[0] is the deferral's vector;
* the immediate-mode and display-list binds clear the deferral;
* EVERY reader of the COLOR0 input vector is on a list, with the reason its floats exist
  whenever it runs - a new reader fails here until someone has looked at it.

Skips loudly when no fork clone is at or after the change (icd_fork_history.UBCOLOR).
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
PIN = ROOT / "tests" / "native" / "fxubcol_pin.h"
NATIVE = ROOT / "tests" / "native" / "test_icd_ubcolor.c"


def _glide_dir():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import icd_fork_history as ifh

    d, why = ifh.pick_clone(CANDIDATES, ifh.UBCOLOR, exists=lambda p: (p / "fxtris.c").is_file(),
                            probe=lambda p: (p / "fxubcol.h").is_file())
    if d is None:
        pytest.skip("no retro3dfx-gl clone at or after the RETROGL_UBCOLOR change (" + why + ") - "
                    "the ICD 0.1.103 RETROGL_UBCOLOR source checks did NOT run")
    return d


def _mesa():
    return _glide_dir().parents[1]          # src/mesa


def _read(name):
    """a file under drivers/glide, or under src/mesa when the name has a directory"""
    base = _mesa() if "/" in name else _glide_dir()
    return (base / name).read_text(errors="replace")


def _code(src):
    """src without comments: a call named only in a comment is not a call"""
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    return re.sub(r"//[^\n]*", " ", src)


def _func(src, name):
    """the body of the C function `name` (from its name to its closing brace at column 0)"""
    m = re.search(r"\n(?:static\s+)?(?:\w+\s+)+" + re.escape(name) + r"\s*\(", src)
    assert m, f"{name} not found"
    end = src.index("\n}\n", m.start())
    return src[m.start():end + 3]


def _ws(s):
    return re.sub(r"\s+", " ", s).strip()


def test_the_pin_is_the_forks_header_and_the_header_includes_nothing():
    header = (_glide_dir() / "fxubcol.h").read_bytes()
    assert header == PIN.read_bytes(), \
        "tests/native/fxubcol_pin.h is not the fork's fxubcol.h byte for byte - copy it again"
    assert not re.search(r"^\s*#\s*include", header.decode("latin-1"), re.M), \
        "fxubcol.h must stay pure (fxdrv.h includes it after fxdoom3.h; the host test does too)"
    drv = _code(_read("fxdrv.h"))
    assert drv.index('#include "fxdoom3.h"') < drv.index('#include "fxubcol.h"'), \
        "fxubcol_mode needs fxdoom3.h's fxdm_onoff first"


def test_the_float_path_the_native_test_copies_is_still_the_sources():
    native = NATIVE.read_text()
    # fx_pack_ub: the native test's copy is the fork's body, token for token
    src_body = _ws(_code(_func(_read("fxvbtmp.h"), "fx_pack_ub")).split("{", 1)[1])
    nat_body = _ws(_code(_func(native, "fx_pack_ub")).split("{", 1)[1])
    assert src_body == nat_body, "fx_pack_ub changed: copy it into tests/native/test_icd_ubcolor.c"
    # the table the conversion reads, and the macro that reads it for GL_UNSIGNED_BYTE
    assert "_mesa_ubyte_to_float_color_tab[i] = (float) i / 255.0F;" in _read("main/context.c")
    assert re.search(r"#define UBYTE_TO_FLOAT\(u\) _mesa_ubyte_to_float_color_tab\[\(unsigned int\)\(u\)\]",
                     _read("main/macros.h"))
    trans = _read("math/m_translate.c")
    ub = trans[trans.index("#define SRC_IDX TYPE_IDX(GL_UNSIGNED_BYTE)"):]
    ub = ub[:ub.index("#undef SRC_IDX")]
    assert re.search(r"#define TRX_4F\(f,n\)\s+UBYTE_TO_FLOAT\(PTR_ELT\(f,n\)\)", ub)
    assert re.search(r"#define TRX_4FC\(f,n\)\s+UBYTE_TO_FLOAT\(PTR_ELT\(f,n\)\)", ub)
    # the emit's float branch: the four lines old_emit models
    emit = _code(_func(_read("fxvbtmp.h"), "TAG(emit)"))
    assert re.search(r"FX_PACK_UBYTE\(v->pargb\[2\], col\[0\]\[0\]\);\s*"
                     r"FX_PACK_UBYTE\(v->pargb\[1\], col\[0\]\[1\]\);\s*"
                     r"FX_PACK_UBYTE\(v->pargb\[0\], col\[0\]\[2\]\);\s*"
                     r"if \(col_size == 4\) \{\s*FX_PACK_UBYTE\(v->pargb\[3\], col\[0\]\[3\]\);\s*"
                     r"\} else \{\s*v->pargb\[3\] = 255;", emit), \
        "the emit's float branch is what test_icd_ubcolor.c old_emit models"


def test_the_switch_is_read_once_reaches_tnl_one_way_and_is_logged():
    setup = _code(_read("fxsetup.c"))
    assert len(re.findall(r'getenv\("RETROGL_UBCOLOR"\)', setup)) == 1
    assert re.search(r'fxubcol_on\s*=\s*fxubcol_mode\(getenv\("RETROGL_UBCOLOR"\),\s*&fxubcol_known\)',
                     _code(_func(_read("fxsetup.c"), "fxDoom3ReadSwitches")))
    for f in ("fxtris.c", "fxapi.c", "fxdd.c", "fxvb.c", "fxddtex.c"):
        assert 'RETROGL_UBCOLOR")' not in _code(_read(f)), f"{f} reads RETROGL_UBCOLOR a second time"
    # tnl learns it only through ColorUBDefer, set from it after the switches are read
    sets = []
    for sub in ("tnl", "drivers/glide"):
        for p in sorted((_mesa() / sub).glob("*.[ch]")):
            for m in re.finditer(r"ColorUBDefer\s*=(?!=)", _code(p.read_text(errors="replace"))):
                sets.append(p.name)
    assert sets == ["fxdd.c"], f"ColorUBDefer is set in {sets}: only fxDDInitExtensions may"
    init = _code(_func(_read("fxdd.c"), "fxDDInitExtensions"))
    assert re.search(r"fxDoom3ReadSwitches\(\);.*?TNL_CONTEXT\(ctx\)->ColorUBDefer = fxubcol_on \? "
                     r"GL_TRUE : GL_FALSE;", init, re.S)
    assert re.search(r"CALLOC\( sizeof\(TNLcontext\) \)", _read("tnl/t_context.c")), \
        "the TNL context starts zeroed: ColorUBDefer and ColorUBAccept start false"
    assert re.search(r"int fxubcol_on = 0, fxubcol_known = 1;", _code(_read("fxtris.c")))
    api = _code(_read("fxapi.c"))
    assert re.search(r'rgl_log\("ubcolor: RETROGL_UBCOLOR=%d%s \(fxubcol.h\)', api)
    assert re.search(r'if \(fxubcol_on && fxMesa->glCtx && TNL_CONTEXT\(fxMesa->glCtx\)\) \{\s*'
                     r'const TNLcontext \*tnl = TNL_CONTEXT\(fxMesa->glCtx\);\s*rgl_log\("ubcolor totals:',
                     api), "the totals are logged when the switch was on"


def test_off_is_0102_the_deferral_returns_first_and_every_new_path_needs_colorub():
    defer = _code(_func(_read("tnl/t_array_import.c"), "_tnl_defer_color"))
    first = defer[defer.index("{") + 1:]
    first = first[first.index("if"):]
    assert _ws(first).startswith("if (!tnl->ColorUBDefer ||"), \
        "with the switch off the deferral must return before it touches anything"
    pipe = _code(_func(_read("tnl/t_pipeline.c"), "_tnl_run_pipeline"))
    assert re.search(r"if \(tnl->vb\.ColorUB && !tnl->ColorUBAccept\)\s*_tnl_vb_color_floats\( ctx \);", pipe)
    run = _code(_func(_read("fxtris.c"), "fxRunPipeline"))
    assert re.search(r"if \(TNL_CONTEXT\(ctx\)->vb\.ColorUB\) \{\s*fxubcol_facts f;", run)
    emit = _code(_func(_read("fxvbtmp.h"), "TAG(emit)"))
    assert re.search(r"if \(VB->ColorUB && VB->ColorPtr\[0\] == VB->ColorUBVec\) \{", emit)
    assert re.search(r"const GLubyte \*ubcol = NULL;", emit), "the byte branch starts off"


def test_the_deferral_keeps_the_caches_own_bytes_and_leaves_the_input_empty():
    defer = _code(_func(_read("tnl/t_array_import.c"), "_tnl_defer_color"))
    assert re.search(r"ctx->Array\.Color\.Type != GL_UNSIGNED_BYTE", defer)
    assert re.search(r"ctx->Array\.Color\.Size != 3 && ctx->Array\.Color\.Size != 4", defer)
    assert re.search(r"ub = _ac_import_color\(ctx, GL_UNSIGNED_BYTE, 0, 4, GL_FALSE, &is_writeable\);",
                     defer), "the request the array cache answers with its Raw array, not a copy"
    assert re.search(r"if \(!ub \|\| is_writeable \|\| ub->Type != GL_UNSIGNED_BYTE", defer), \
        "a copy (writeable) or another type is refused: the floats as before"
    assert re.search(r"ub->StrideB <= 0 \|\| !ub->Ptr\)\s*return GL_FALSE;", defer)
    assert re.search(r"VB->ColorUB = \(const GLubyte \*\) ub->Ptr;", defer)
    assert re.search(r"inputs->Color\.data = NULL;", defer)
    assert re.search(r"VB->ColorUBVec = &inputs->Color;", defer)
    bind = _code(_func(_read("tnl/t_array_import.c"), "_tnl_vb_bind_arrays"))
    reset = bind.index("VB->ColorUB = NULL;")
    assert reset < bind.index("_ac_import_range( ctx, start, end );"), \
        "every bind starts with no deferral"
    assert re.search(r"if \(inputs & _TNL_BIT_COLOR0\) \{\s*if \(!_tnl_defer_color\( ctx \)\)\s*"
                     r"_tnl_import_color\( ctx, 0, 0 \);\s*tmp->Color\.count = VB->Count;\s*"
                     r"VB->AttribPtr\[_TNL_ATTRIB_COLOR0\] = &tmp->Color;", bind)
    assert re.search(r"VB->ColorPtr\[0\] = VB->AttribPtr\[_TNL_ATTRIB_COLOR0\];", bind), \
        "ColorPtr[0] is the deferral's vector until a stage replaces it"
    floats = _code(_func(_read("tnl/t_array_import.c"), "_tnl_vb_color_floats"))
    assert re.search(r"if \(!VB->ColorUB\)\s*return;\s*VB->ColorUB = NULL;\s*VB->ColorUBVec = NULL;\s*"
                     r"_tnl_import_color\( ctx, 0, 0 \);\s*tnl->array_inputs\.Color\.count = VB->Count;",
                     floats), "the floats are the same import the bind would have made"


def test_the_floats_are_made_before_any_stage_unless_accepted_and_acceptance_never_lasts():
    pipe = _code(_func(_read("tnl/t_pipeline.c"), "_tnl_run_pipeline"))
    assert re.search(r"if \(!tnl->vb\.Count\) \{\s*tnl->ColorUBAccept = GL_FALSE;\s*return;", pipe)
    make = pipe.index("_tnl_vb_color_floats( ctx );")
    clear = pipe.index("tnl->ColorUBAccept = GL_FALSE;", make)
    loop = pipe.index("for ( ; s->run ; s++)")
    assert make < clear < loop, "made and acceptance cleared before the first stage runs"
    assert "t_array_import.h" in _read("tnl/t_pipeline.c")
    assert re.search(r"extern void _tnl_vb_color_floats\( GLcontext \*ctx \);",
                     _read("tnl/t_array_import.h"))


def test_fxrunpipeline_decides_from_the_validated_state_before_the_pipeline_runs():
    run = _code(_func(_read("fxtris.c"), "fxRunPipeline"))
    decide = run.index("fxubcol_facts f;")
    for before in ("fxCheckIsInHardware(ctx);", "fxSetupFXUnits(ctx);", "fxChooseVertexState(ctx);",
                   "fxMesa->new_gl_state = 0;", "fxcf_noraster++;"):
        assert run.index(before) < decide, f"the decision must follow {before}"
    assert decide < run.index("_tnl_run_pipeline( ctx );"), "and precede the pipeline"
    block = run[decide:run.index("TNL_CONTEXT(ctx)->ColorUBAccept =", decide)]
    for fact in (r"f\.on = fxubcol_on;", r"f\.packed = FX_PACKEDCOLOR;",
                 r"f\.fallback = fxMesa->fallback != 0;", r"f\.lighting = ctx->Light\.Enabled;",
                 r"f\.vprogram = ctx->VertexProgram\._Enabled;",
                 r"f\.render = ctx->RenderMode == GL_RENDER;", r"f\.d3state = \(int\) fxMesa->d3state;"):
        assert re.search(fact, block), f"fact missing or changed: {fact}"
    assert re.search(r"TNL_CONTEXT\(ctx\)->ColorUBAccept = fxubcol_accept\(&f\) \? GL_TRUE : GL_FALSE;", run)
    assert "ColorUBAccept = GL_TRUE" not in run, "acceptance comes only from fxubcol_accept"
    assert re.search(r"#define FX_PACKEDCOLOR 1\b", _read("fxglidew.h"))


def test_the_emit_takes_the_bytes_only_for_the_deferrals_vector():
    emit = _func(_read("fxvbtmp.h"), "TAG(emit)")
    code = _code(emit)
    assert re.search(r"if \(VB->ColorUB && VB->ColorPtr\[0\] == VB->ColorUBVec\) \{\s*ubcol = VB->ColorUB;\s*"
                     r"ubcol_stride = VB->ColorUBStride;\s*ubcol_size = VB->ColorUBSize;", code)
    assert re.search(r"if \(ubcol\)\s*ubcol \+= start \* ubcol_stride;", code), \
        "a partial emit starts at its first vertex"
    assert re.search(r"if \(ubcol\) \{\s*fxubcol_pack\(v->pargb, ubcol, ubcol_size\);\s*"
                     r"ubcol \+= ubcol_stride;", code)
    head = emit[:emit.index("const GLubyte *ubcol = NULL;")]
    assert head.rstrip().endswith("*/") or "#if FX_PACKEDCOLOR" in head[-400:], \
        "the byte branch exists only with packed colour"


def test_the_immediate_and_display_list_binds_clear_the_deferral():
    for f, fn in (("tnl/t_vtx_exec.c", "_tnl_vb_bind_vtx"),
                  ("tnl/t_save_playback.c", "_tnl_bind_vertex_list")):
        body = _code(_func(_read(f), fn))
        assert re.search(r"VB->ColorPtr\[0\] = VB->AttribPtr\[_TNL_ATTRIB_COLOR0\];\s*"
                         r"VB->ColorUB = NULL;\s*VB->ColorUBVec = NULL;", body), \
            f"{f} {fn} must clear the deferral where it points ColorPtr[0] at its own vector"


# Every file that READS the COLOR0 input vector - through VB->ColorPtr[0] or VB->AttribPtr[...]
# (a pointer copy into another VB field is not a read) - and why the floats exist whenever it
# runs. A new reader fails test_every_reader_of_the_colour_input_is_accounted_for.
READERS = {
    "drivers/glide/fxvbtmp.h": "the emit: the bytes only while ColorPtr[0] is the deferral's vector",
    "drivers/glide/fxsetup.c": "DOOM 3 render start (fxd3_primary_white): any d3state refuses",
    "tnl/t_vb_light.c": "lighting: ctx->Light.Enabled refuses",
    "tnl/t_vb_program.c": "a vertex program: ctx->VertexProgram._Enabled refuses",
    "tnl/t_vertex.c": "swrast_setup's vertex build, a software fallback: fxMesa->fallback refuses",
    "tnl/t_vertex_codegen.c": "the same build, generated: fxMesa->fallback refuses",
    "tnl_dd/t_dd_vbtmp.h": "another driver's emit template: no fx file includes it",
}


def _readers():
    found = {}
    vec = r"(?<![A-Za-z_])(?:ColorPtr\[0\]|AttribPtr\[[^\]]+\])"
    # a pointer stored into the VB (either side a VB vector pointer) is not a read of the data,
    # and neither is the member declaration
    assign = re.compile(r"(?:VB->)?" + vec + r"\s*=(?!=)[^;]*;"
                        r"|VB->\w+(?:\[[^\]]+\])?\s*=\s*VB->" + vec + r"\s*;"
                        r"|GLvector4f\s*\*\s*(?:ColorPtr|AttribPtr)\[\w+\]\s*;")
    use = re.compile(vec)
    for sub in ("tnl", "tnl_dd", "swrast_setup", "swrast", "drivers/glide"):
        for p in sorted((_mesa() / sub).glob("*.[ch]")):
            code = assign.sub(" ", _code(p.read_text(errors="replace")))
            hits = [ln.strip() for ln in code.splitlines() if use.search(ln)]
            if hits:
                found[f"{sub}/{p.name}"] = hits
    return found


def test_every_reader_of_the_colour_input_is_accounted_for():
    found = _readers()
    new = sorted(set(found) - set(READERS))
    gone = sorted(set(READERS) - set(found))
    assert not new, ("a new reader of the COLOR0 input vector - are its floats made when it runs? "
                     + "; ".join(f"{f}: {found[f][:2]}" for f in new))
    assert not gone, f"no longer read in {gone}: take it off READERS"
    for f in sorted((_glide_dir()).glob("*.[ch]")):
        assert "t_dd_vbtmp.h" not in _code(f.read_text(errors="replace")), \
            f"{f.name} includes tnl_dd/t_dd_vbtmp.h, which reads ColorPtr[0] with no deferral check"
    d3 = _code(_read("fxsetup.c"))
    for m in re.finditer(r"fxd3_primary_white\(VB->ColorPtr\[0\]", d3):
        before = d3[:m.start()]
        fn = re.findall(r"\n(?:static\s+)?(?:\w+\s+)+(\w+)\s*\([^;{]*\)\s*\{", before)[-1]
        assert fn.startswith("fxd3") or "doom3" in fn.lower() or "Dot3" in fn or "dot3" in fn, \
            f"fxd3_primary_white is read from {fn}: is that a DOOM 3 state (d3state != 0) path?"
