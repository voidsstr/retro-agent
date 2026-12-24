"""vcr-kmd Direct3D HAL (display/vcrdd_d3d.c + vcrdd_3d.c) - the traps.

Proven on the 86Box Voodoo3 test bed with d3dprobe render, windowed AND
fullscreen, 26/26 each (2026-09-26) - the same matrix XP's in-box Voodoo3
driver passes on the same emulated card. Each invariant failed a run first:

- XP does NOT move video memory between the surfaces of a flip chain. The
  surfaces keep their memory and the runtime re-targets rendering with DP2
  SETRENDERTARGET by surface HANDLE - and a complex surface is named by its
  ROOT only in CreateSurfaceEx: every attached surface has to be found through
  the attach lists (a ring, for a flip chain). Without the walk the back
  buffer's handle is unknown: fullscreen drew every other frame into the front
  buffer (d3dprobe fullscreen 18/26).
- On NT a Direct3D texture's DD_SURFACE_LOCAL does NOT carry
  DDRAWISURF_HASPIXELFORMAT although ddpfSurface is filled (a 64x64 R5G6B5
  managed texture: dwFlags 0). Trusting the flag refused every texture
  (tex/modulate/bigtex drew the diffuse colour).
- the render target is read from the surface at every call, never cached.
- the DP2 walk parses every DX7 opcode, bounds-checked, and hands anything
  else to the runtime's parse-unknown callback.
- float arithmetic only in vcrdd_3d.c, the one object built with the x87,
  always inside EngSave/RestoreFloatingPointState.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
D3D = (KMD / "display" / "vcrdd_d3d.c").read_text()
E3D = (KMD / "display" / "vcrdd_3d.c").read_text()
MK = (KMD / "Makefile").read_text()
DD = (KMD / "display" / "vcrdd_ddraw.c").read_text()


def func(src, sig):
    i = src.index(sig)
    return src[i:src.index("\n}\n", i)]


def test_a_complex_surface_is_named_through_its_attach_lists():
    ex = func(D3D, "static DWORD APIENTRY Dd_CreateSurfaceEx(")
    assert "name_surface(p->lpDDLcl, p->lpDDSLcl)" in ex
    walk = func(D3D, "static void name_surface(")
    assert "lpAttachList" in walk and "lpAttached" in walk
    assert "seen[k] != a->lpAttached" in walk          # a flip chain is a ring
    assert "handle_set(l, cur->lpSurfMore->dwSurfaceHandle, cur)" in walk


def test_the_pixel_format_is_trusted_without_the_flag():
    f = func(D3D, "static int has_pixfmt(")
    assert "ddpfSurface.dwRGBBitCount" in f
    tex = func(D3D, "static BOOL tex_view(")
    assert "has_pixfmt(s)" in tex
    assert "DDRAWISURF_HASPIXELFORMAT))" not in tex


def test_the_render_target_is_read_at_every_call():
    dp2 = func(D3D, "static DWORD APIENTRY D3d_DrawPrimitives2(")
    assert "target_of(c);" in dp2
    clr = func(D3D, "static DWORD APIENTRY D3d_Clear2(")
    assert "target_of(c);" in clr
    # and SETRENDERTARGET resolves handles, loudly when it cannot
    assert "SETRENDERTARGET: no surface for handle" in D3D


def test_every_dx7_opcode_is_parsed_or_handed_to_the_runtime():
    walk = func(D3D, "static HRESULT walk(")
    for op in ("RENDERSTATE", "TEXTURESTAGESTATE", "TRIANGLELIST", "TRIANGLESTRIP",
               "TRIANGLEFAN", "INDEXEDTRIANGLELIST", "INDEXEDTRIANGLELIST2",
               "INDEXEDTRIANGLESTRIP", "INDEXEDTRIANGLEFAN", "TRIANGLEFAN_IMM",
               "LINELIST_IMM", "POINTS", "LINELIST", "LINESTRIP", "INDEXEDLINELIST",
               "INDEXEDLINELIST2", "INDEXEDLINESTRIP", "UPDATEPALETTE", "SETRENDERTARGET",
               "CLEAR", "TEXBLT", "EXT"):
        assert f"case D3DNTDP2OP_{op}:" in walk, op
    sizes = func(D3D, "static ULONG rec_size(")
    for op in ("VIEWPORTINFO", "WINFO", "SETPALETTE", "ZRANGE", "SETMATERIAL", "CREATELIGHT",
               "SETTRANSFORM", "STATESET", "SETPRIORITY", "SETTEXLOD", "SETCLIPPLANE"):
        assert f"case D3DNTDP2OP_{op}:" in sizes, op
    assert "g_parse_unknown((LPVOID)hdr, &next)" in walk
    assert "D3DNTERR_COMMAND_UNPARSED" in walk
    # every read is bounded by the command length
    assert walk.count("NEED(") >= 20


def test_floats_live_in_one_object_behind_the_fpu_bracket():
    assert "$(filter-out -mgeneral-regs-only,$(KCFLAGS)) -c display/vcrdd_3d.c" in MK
    assert "vcrdd_3d.c" not in MK.split("DD_SRC  :=")[1].split("\n\n")[0]
    dp2 = func(D3D, "static DWORD APIENTRY D3d_DrawPrimitives2(")
    assert dp2.index("EngSaveFloatingPointState(") < dp2.index("walk(&w,") < \
        dp2.index("EngRestoreFloatingPointState(")
    assert "float" not in re.sub(r"/\*.*?\*/", "", D3D, flags=re.S).replace("floats", "")


def test_the_triangle_protocol_of_the_setup_unit():
    t = func(E3D, "BOOL VcrDd3dTriangle(")
    # first vertex, BEGIN; second and third, DRAW
    assert t.index("V3D_SBEGINTRICMD") < t.index("V3D_SDRAWTRICMD")
    assert t.count("V3D_SDRAWTRICMD") == 2


def test_a_destroyed_surface_leaves_the_handle_table():
    assert "VcrDdD3dSurfaceGone(p->lpDDSurface);" in DD
    assert "DDHAL_SURFCB32_DESTROYSURFACE" in DD


def test_a_mipmap_chain_is_one_block_from_directdraws_heap():
    """The TMU finds level n by adding the sizes of the larger levels to the
    base: a chain must be ONE block, packed back to back. On XP the runtime
    creates every level with its own CreateSurface (measured: seven calls for a
    64x64 D3D8 texture, DDSD_MIPMAPCOUNT 7 on each), so the driver allocates
    from DirectDraw's own heap - the VIDEOMEMORY array it filled in
    DrvGetDirectDrawInfo, whose lpHeap DirectDraw sets - and marks what it owns.
    Without DDSCAPS_MIPMAP Unreal's D3DDrv stops: "Failed to preallocate
    initial textures, 4x4: DDERR_NOMIPMAPHW"."""
    dd = (KMD / "display" / "vcrdd_ddraw.c").read_text()
    assert "pd->pvmList = vm;" in dd
    assert "if (VcrDdD3dCreateMipChain(pd, p))" in dd
    assert "if (VcrDdD3dFreeMipChain(pd, p->lpDDSurface))" in dd
    mk = func(D3D, "int VcrDdD3dCreateMipChain(")
    assert "HeapVidMemAllocAligned(vm, mip_offset(w0, h0, levels), 1, &al, &pitch)" in mk
    assert "s->lpGbl->fpVidMem = base + mip_offset(w0, h0, k);" in mk
    assert "!vm->lpHeap" in mk                     # no heap: the runtime places it
    fr = func(D3D, "int VcrDdD3dFreeMipChain(")
    assert "VidMemFree(" in fr and "MIP_TOP" in fr
    assert "DDSCAPS_MIPMAP;" in D3D                # advertised


def test_fog_table_on_w_and_vertex_fog_through_a_synthetic_w():
    """The Voodoo fog unit only reads W (a 64-entry table indexed by 1/W,
    common/vcr_fog.c). D3D table fog fills the table from FOGSTART/END/DENSITY;
    D3D vertex fog - the factor in the specular alpha, which is how every
    pre-transformed and every runtime-lit vertex arrives - loads a ramp and
    sends a synthetic 1/W per vertex. d3dprobe fogtable/fogvertex: 6/6 on the
    86Box Voodoo3."""
    e3d = (KMD / "display" / "vcrdd_3d.c").read_text()
    st = func(e3d, "BOOL VcrDd3dState(")
    assert "vcr_fog_table(" in st and "V3D_FOGTABLE + 4 * i" in st
    assert "memcmp(pd->fog_loaded, r->fog_table" in st       # loaded once per change
    assert "vcr_fog_ramp_oow(1.0f - (float)sa * (1.0f / 255.0f))" in e3d
    cr = func(D3D, "static void compute_regs(")
    assert "D3DRENDERSTATE_FOGTABLEMODE" in cr and "c->fog_vertex = 1;" in cr
    assert "$(OUT)/vcr_fog.o: common/vcr_fog.c" in MK        # floats: the FPU object


def test_a_texture_the_cpu_wrote_is_flushed_before_the_tmu_samples_it():
    """The runtime uploads managed textures by Lock + CPU writes (no TEXBLT,
    measured), and the TMU's texture cache does not see LFB writes: a new
    texture reusing an old one's address sampled the OLD texels (d3dprobe
    tex2add: grey instead of green). Unlock/TEXBLT flag the surface; before a
    draw samples it, Glide's download-coherency sequence runs (2D NOP,
    texBaseAddr away and back, nopCMD - the silicon's need) plus one dword
    written back through the texture port (86Box's cache watches that).
    Also: CreateSurfaceEx with fpVidMem 0 is the DESTROY notice."""
    e3d = (KMD / "display" / "vcrdd_3d.c").read_text()
    fl = func(e3d, "BOOL VcrDd3dTexFlush(")
    assert "~base & 0x00fffff0u" in fl and "V3D_NOPCMD" in fl
    # the port offset is from the texture's LINEAR base: the register value on
    # every Banshee/Voodoo3 (lin = base), the unmunged one on the VSA-100 path
    assert "pd->pjRegs + 0x600000 + (addr - lin)" in fl and "!pd->no_texport" in fl
    assert "ULONG lin = pd->tex_ext ? vcr_tex_unmunge(base) : base;" in fl
    dd = (KMD / "display" / "vcrdd_ddraw.c").read_text()
    assert "VcrDdD3dTexWritten(p->lpDDSurface);" in func(dd, "static DWORD APIENTRY Dd_Unlock(")
    pr = func(D3D, "static BOOL prepare(")
    assert "g_tex_writes != c->tex_writes_seen" in pr and "flush_written(c, c->tex_surf0);" in pr
    ns = func(D3D, "static void name_surface(")
    assert "!cur->lpGbl->fpVidMem" in ns and "handle_forget(NULL, cur)" in ns
    mp = (KMD / "miniport" / "vcrmp.h").read_text()
    assert "#define VCR_DD_MAP_LEN      0xa00000" in mp


def test_vertex_colour_is_floats_unless_d3dfastsetup_packs_it():
    """The vertex builder feeds the setup unit as 3dfx's h5 Glide does (built
    GLIDE_PACKED_RGB=0): sRed/sGreen/sBlue/sAlpha as floats 0..255, and the
    four register offsets are Glide's h3regs.h. (The .124 gouraud failure this
    was first written for was PARMADJUST - see
    test_the_colour_path_always_carries_parmadjust.) Since 2026-12-07 the
    packed sARGB is the OTHER branch of the same builder, taken only with
    Diag\\D3DFastSetup bit 0 (G58 part A; this test replaced
    test_vertex_colour_goes_to_the_setup_unit_as_floats_not_packed_sargb, whose
    "V3D_SARGB is never written" is now "only under d->packed"):
    (old) the four float writes with their expressions, in the else of
    if (d->packed); (fixed) one sARGB write of the raw argb - no shift, no mask -
    inside it, and d->packed set only by vtx_plan() from VCR_FS_PACKED."""
    src = (KMD / "display" / "vcrdd_3d.c").read_text()
    body = src[src.index("static ULONG vertex_seq("):src.index("static BOOL emit(")]
    code = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    packed = code[code.index("if (d->packed) {"):code.index("} else {")]
    floats = code[code.index("} else {"):code.index("if (sm & SM_Z)")]
    assert re.findall(r"wu\(&q, V3D_SARGB, (\w+)\);", packed) == ["argb"]
    assert "if (sm & (SM_RGB | SM_A))" in packed
    assert code.count("V3D_SARGB") == 1
    for reg, expr in (("V3D_SRED", r"\(argb >> 16\) & 0xff"), ("V3D_SGREEN", r"\(argb >> 8\) & 0xff"),
                      ("V3D_SBLUE", r"argb & 0xff"), ("V3D_SALPHA", r"argb >> 24")):
        assert re.search(rf"wf\(&q, {reg}, \(float\)\(?{expr}\)?\);", floats), reg
        assert reg not in packed
    regs = (KMD / "include" / "vcr_3dregs.h").read_text()
    for name, off in (("SRED", 0x270), ("SGREEN", 0x274), ("SBLUE", 0x278), ("SALPHA", 0x27c),
                      ("SARGB", 0x26c)):
        assert re.search(rf"#define V3D_{name}\s+0x{off:x}\b", regs), name
    assert "NOT used" not in regs[regs.index("#define V3D_SARGB"):regs.index("#define V3D_SRED")]
    plan = func(D3D, "static void vtx_plan(")
    assert "w->d.packed = (fast & VCR_FS_PACKED) != 0;" in plan
    assert len(re.findall(r"\bd\.packed\s*=[^=]", D3D)) == 1


def test_the_colour_path_always_carries_parmadjust():
    """On the V5 6000's VSA-100 silicon (.124, 2026-09-26) every DECREASING
    parameter iterated as a constant: d3dprobe gouraud read fffb00 at the green
    corner and ff00ff at the blue one (red falling from its first vertex stayed
    ff), gouraudb the same with blue first - while rising channels were right
    and 86Box reproduced none of it. 3dfx's h5 Glide starts every context with
    fbzColorPath = SST_PARMADJUST (gsst.c) and never clears it; compute_regs
    now sets it on every fbzColorPath the HAL writes."""
    src = (KMD / "display" / "vcrdd_d3d.c").read_text()
    assert re.search(r"r->fbzColorPath = color_path\(c, tex\) \| CP_PARMADJUST;", src)
    assert len(re.findall(r"r->fbzColorPath = ", src)) == 1
    regs = (KMD / "include" / "vcr_3dregs.h").read_text()
    assert re.search(r"#define CP_PARMADJUST\s+\(1u << 26\)", regs)


RTFMT = KMD / "include" / "vcr_rtfmt.h"


def test_32bpp_targets_are_vsa100_only_and_refused_on_voodoo3():
    """32 bpp Direct3D render targets (X8R8G8B8, with a 24+8 Z) exist on the
    VSA-100 only: its renderMode[1:0] = 2 is 3dfx's h5 Glide's SST_RM_32BPP
    (gsst.c _grRenderMode), and in 32 bpp the aux buffer is 32 bits a pixel
    (gglide.c: "the depth buffer is 24bpp"). The Banshee/Voodoo3 3D engine is
    16 bpp only, so there the caps offer none and a 32 bpp target is refused -
    never drawn into memory laid out for another depth. A colour/Z size
    mismatch is refused on both (no aux-format bit exists). Before this the
    HAL offered DDBD_16 alone and windowed D3D on the V5 6000's 32 bpp
    desktop failed CreateDevice with 0x8876086c. VSA-100 half UNPROVEN on
    silicon until d3dprobe render --full --bpp 32 passes on the card - and
    OFF unless the miniport's Diag\\D3D32 = 1 (the first argument of
    vcr_rt_format is "32 bpp allowed": pd->rt32 = napalm AND the switch;
    test_d3d32_is_a_default_off_switch)."""
    import shutil, subprocess, tempfile
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        import pytest
        pytest.skip("no host C compiler")
    prog = r'''
#include <stdio.h>
#include "vcr_rtfmt.h"
int main(void) {
    /* napalm, rt bits, z bits -> format */
    printf("%u %u %u %u %u %u %u %u %u %u\n",
        vcr_rt_format(0, 16, 16), vcr_rt_format(0, 16, 0),
        vcr_rt_format(0, 32, 0),  vcr_rt_format(0, 32, 32),     /* Voodoo3: refused */
        vcr_rt_format(1, 32, 32), vcr_rt_format(1, 32, 0),
        vcr_rt_format(1, 32, 16), vcr_rt_format(1, 16, 32),     /* 32/16 refused; 16 on a 32-bit Z = 16 */
        vcr_rt_format(1, 16, 16), vcr_rt_format(1, 24, 0));
    printf("%x %x %x %x\n", vcr_rt_rendermode(VCR_RT_16), vcr_rt_rendermode(VCR_RT_32),
        vcr_rt_zmax(VCR_RT_16), vcr_rt_zmax(VCR_RT_32));
    return 0;
}
'''
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "t.c"
        c.write_text(prog)
        exe = Path(d) / "t"
        subprocess.run([cc, "-Wall", "-Werror", "-I", str(KMD / "include"), str(c), "-o", str(exe)],
                       check=True)
        out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout.split("\n")
    # (1, 16, 32) = 16: a 16 bpp target draws 16/16 in a 32-bit Z's rows -
    # Rainbow Six's DX6 pick on .124 (2026-11-08); 32 bpp over a 16-bit Z stays refused
    assert out[0].split() == ["16", "16", "0", "0", "32", "32", "0", "16", "16", "0"]
    # renderMode: 16 bpp = 0, 32 bpp = 2 (SST_RM_32BPP), RGBA write enables bits 17..20
    assert out[1].split() == ["1e0000", "1e0002", "ffff", "ffffff"]

    e3d = (KMD / "display" / "vcrdd_3d.c").read_text()
    tg = func(e3d, "BOOL VcrDd3dTarget(")
    # the writes come from vcr_3dseq.h (register by register in
    # tests/native/test_vcr_kmd_d3dseq.c): renderMode behind napalm, 32 bpp
    # behind rt32, strides in BYTES
    assert "vcr_3d_target_seq(pd->napalm, pd->rt32, t->fmt," in tg
    assert "if (!n)\n        return FALSE;" in tg                  # refused: no write at all
    seq = (KMD / "include" / "vcr_3dseq.h").read_text()
    ts = func(seq, "static __inline unsigned vcr_3d_target_seq(")
    assert "if (!vcr_rt_programmable(napalm && rt32, fmt))" in ts
    assert ts.index("if (napalm) {") < ts.index("V3D_RENDERMODE")
    assert "vcr_rt_rendermode(fmt)" in ts and "BS_LINEAR_STRIDE(rt_pitch)" in ts
    # Z spans the aux buffer: 16 bits, or 24 at 32 bpp - iterated and cleared
    # (2026-12-07: written into the vertex builder's list, vertex_seq - G48/G58)
    assert "wf(&q, V3D_SVZ, p[2] * d->z_scale);" in e3d
    assert "t->fmt == VCR_RT_32 ? 16777215.0f : 65535.0f" in func(e3d, "void VcrDd3dDrawTarget(")
    assert "z * 16777215.0f + 0.5f" in func(e3d, "BOOL VcrDd3dClear(")

    to = func(D3D, "static ULONG target_of(")
    assert "vcr_rt_format(c->pd->rt32, rtb, zb)" in to
    assert to.index("if (fmt == VCR_RT_REFUSED)") < to.index("t->rt_off =")   # refused: empty
    cc_ = func(D3D, "static DWORD APIENTRY D3d_ContextCreate(")
    assert "DDERR_INVALIDPIXELFORMAT" in cc_ and 'target_refused(&g_ctx[i], bits, "ContextCreate")' in cc_
    assert '"%s refused: %u bpp target with a %u-bit Z on %s"' in D3D
    walk = func(D3D, "static HRESULT walk(")
    assert "VcrDd3dDrawTarget(&w->d, &c->target);" in walk
    assert "w->drawable || (c->target.rt_off" not in walk          # a refused switch stops drawing
    hal = func(D3D, "void VcrDdD3dHalInfo(")
    assert "d->dwDeviceRenderBitDepth = DDBD_16 | (pd->rt32 ? DDBD_32 : 0);" in hal
    # the Z depths follow the Z list, which follows the RENDER depths:
    # DDBD_16 always, DDBD_32 beside it where 32 bpp is armed
    assert "ULONG zl = vcr_rt_zlist(pd->rt32);" in hal
    assert "((zl & VCR_ZL_D16) ? DDBD_16 : 0) |" in hal
    assert "((zl & (VCR_ZL_D24X8 | VCR_ZL_D24S8)) ? DDBD_32 : 0)" in hal
    assert "d->dwDeviceZBufferBitDepth = zbd;" in hal
    assert "hal->ddCaps.dwZBufferBitDepths = zbd;" in hal
    info = func(D3D, "int VcrDdD3dDriverInfo(")
    assert "vcr_rt_zlist(pd->rt32)" in info                        # D16 alone on a Voodoo3
    assert "dwStencilBitMask = 0xff000000;" in info and "0x00ffffff" in info
    can = func(DD, "static DWORD APIENTRY Dd_CanCreateSurface(")
    assert "!pd->rt32" in can and "DDSCAPS_ZBUFFER" in can and "DDERR_INVALIDPIXELFORMAT" in can


# ---- 32 bpp hardening before any deploy (critic plan step 4, 2026-09-27) ----------
# None of this has run on silicon; the register sequences are pinned write by
# write in tests/native/test_vcr_kmd_d3dseq.c. These check the wiring.

E2D = (KMD / "display" / "vcrdd_2d.c").read_text()
ESC = (KMD / "display" / "vcrdd_escape.c").read_text()
MPC = (KMD / "miniport" / "vcrmp.c").read_text()
IOH = (KMD / "include" / "vcr_ioctl.h").read_text()
SEQ = (KMD / "include" / "vcr_3dseq.h").read_text()
RT = (KMD / "include" / "vcr_rtfmt.h").read_text()
PROBE = (KMD / "tools" / "d3dprobe.c").read_text()


def code(src):
    return re.sub(r"/\*.*?\*/", "", src, flags=re.S)


def test_every_32bpp_target_disables_stencil_and_16bpp_stays_the_proven_sequence():
    """(a) stencilMode (0x1e4) / stencilOp (0x1e8) were written NOWHERE in
    vcr-kmd, and at 32 bpp the aux buffer's top byte is live stencil: a
    Glide/OpenGL session's stencil state would fail or rewrite every D3D
    pixel. Every 32 bpp target now writes both 0 right after renderMode (the
    vendor V5 HAL does it per context and per clear), and the FIFO wait covers
    its 9 writes. A 16 bpp target has no stencil byte and keeps the sequence
    it was proven with on .124 - 4a9793b wrote the pair on every VSA-100
    target, which was new traffic on the default lane (review 2026-09-27).
    zaColor[31:24] is SST_ZACOLOR_ALPHA - the old comments called it the
    stencil clear."""
    ts = func(SEQ, "static __inline unsigned vcr_3d_target_seq(")
    napalm = ts[ts.index("if (napalm) {"):ts.index("w[n].off = V3D_COLBUFFERADDR;")]
    assert "V3D_RENDERMODE" in napalm and "V3D_STENCILMODE; w[n++].val = 0;" in napalm \
        and "V3D_STENCILOP;   w[n++].val = 0;" in napalm
    assert napalm.index("V3D_RENDERMODE") < napalm.index("if (fmt == VCR_RT_32) {") < \
        napalm.index("V3D_STENCILMODE") < napalm.index("V3D_STENCILOP")
    regs = (KMD / "include" / "vcr_3dregs.h").read_text()
    assert re.search(r"#define V3D_STENCILMODE\s+0x1e4\b", regs)
    assert re.search(r"#define V3D_STENCILOP\s+0x1e8\b", regs)
    tg = func(E3D, "BOOL VcrDd3dTarget(")
    # 16 bpp: 7 as ever, 32 bpp: 9 - through VcrDd3dRoom since 2026-12-07, the
    # 3D emitters' entry: VcrDdRoom's loop unless D3DFastSetup bit 1 is set
    assert "VcrDd3dRoom(pd, n > 7 ? n : 7)" in tg
    assert "#define VCR_3D_TARGET_MAX   9" in SEQ
    # the wrong claim is gone from both places, and the right one is stated
    assert "the stencil of a 24+8 aux buffer, cleared to 0" not in E3D
    assert "SST_ZACOLOR_ALPHA" in func(E3D, "BOOL VcrDd3dClear(")
    assert "clears put\n *                      (stencil << 24) | depth" not in RT
    assert "zaColor[31:24] is NOT the stencil clear value" in RT
    assert "STENCIL IS NOT SUPPORTED" in RT
    # stencil clears stay dropped, and the caps claim none
    assert "D3DCLEAR_STENCIL" not in code(func(D3D, "static void clear_rects("))
    assert "dwStencilCaps" not in code(D3D) or "dwStencilCaps = 0" in code(D3D)


def test_the_z_list_follows_the_render_depths_not_the_desktop():
    """(b) GUID_ZPixelFormats lists the Z of every render depth offered: D16
    always, D24X8 + D24S8 beside it with Diag\\D3D32. 4a9793b followed the
    desktop and dropped D16 at a 32 bpp desktop with the switch armed - but
    DDBD_16 render is kept there for the proven 16 bpp fullscreen device made
    from .124's 32 bpp desktop, and the D3D8 runtime checks that device's Z
    against the list it read at the desktop mode, before the switch. A pair
    of the wrong sizes is refused by ContextCreate before any write."""
    info = func(D3D, "int VcrDdD3dDriverInfo(")
    z = info[info.index("geq(&p->guidInfo, &zpf)"):info.index("geq(&p->guidInfo, &misc2)")]
    assert "ULONG zl = vcr_rt_zlist(pd->rt32);" in z
    assert "pd->bpp" not in code(z)                                 # not by the desktop
    for flag in ("VCR_ZL_D16", "VCR_ZL_D24X8", "VCR_ZL_D24S8"):
        assert f"if (zl & {flag})" in z, flag
    assert "answer(p, &z, sizeof(DWORD) + z.n * sizeof(DDPIXELFORMAT));" in z
    assert "z.n = pd->napalm ? 3 : 1;" not in z                    # 5be6a59's napalm-only list
    zl = func(RT, "static __inline unsigned vcr_rt_zlist(")
    assert "return VCR_ZL_D16 | (rt32 ? (VCR_ZL_D24X8 | VCR_ZL_D24S8) : 0u);" in zl
    assert "desktop_bpp" not in zl
    hal = func(D3D, "void VcrDdD3dHalInfo(")
    assert "pd->bpp" not in code(hal)
    # d3dprobe's caps comment states the same expectation
    assert "D16 must\n         * stay a format at a 32 bpp desktop" in PROBE


def test_d3d32_is_a_default_off_switch():
    """(c) .124's desktop is 32 bpp, so once DDBD_32 is offered every
    windowed D3D client there takes the never-run 32 bpp path. Diag\\D3D32
    (default 0) withholds it: no DDBD_32, no 32-bit Z, no 32-bit Z surface,
    and a 32 bpp target is refused like on a Voodoo3. The flag is POSITIVE,
    so a miniport that predates it never arms it."""
    assert 'x->d3d32 = VcrDiagGet(L"D3D32", 0);' in MPC
    assert "(x->d3d32 ? VCR_INFO_F_D3D32 : 0)" in MPC
    assert re.search(r"#define VCR_INFO_F_D3D32\s+0x10\b", IOH)
    flags = [int(v, 16) for v in re.findall(r"#define VCR_INFO_F_\w+\s+(0x[0-9a-f]+)", IOH)]
    assert len(flags) == len(set(flags)), "two Diag flags share a bit"
    assert "pd->rt32 = pd->napalm && (info.flags & VCR_INFO_F_D3D32) ? 1 : 0;" in E2D
    # nothing offers 32 bpp on napalm alone any more
    assert "pd->napalm ? DDBD_32" not in D3D
    assert "vcr_rt_format(c->pd->napalm" not in D3D
    can = func(DD, "static DWORD APIENTRY Dd_CanCreateSurface(")
    assert "!pd->rt32 &&" in can and "!pd->napalm &&" not in can


def test_target_validation_refuses_what_it_cannot_draw():
    """(d) VcrDd3dTarget refuses any format but 16 (or 32 where allowed) on
    every chip - 5be6a59 wrote renderMode 16 bpp for a REFUSED target on a
    VSA-100. target_of refuses a Z that does not fit (no video-memory offset,
    pitch short of a row / unaligned / past the stride field, smaller than
    the target), and depth follows the TARGET's Z: with depth keyed on the
    surface pointer, a Z the target had no offset for tested and wrote the
    aux buffer at offset 0."""
    to = func(D3D, "static ULONG target_of(")
    assert "why = vcr_rt_zcheck(fmt, c->rt->lpGbl->wWidth, c->rt->lpGbl->wHeight, c->zb != NULL," in to
    assert to.index("vcr_rt_zcheck(") < to.index("t->fmt = fmt;")
    assert "z_vid = in_vidmem(c->zb);" in to
    assert "z_off = z_vid ? (ULONG)c->zb->lpGbl->fpVidMem : 0;" in to
    assert "c->target_why = why;" in to
    # the target's own pitch obeys the Z's rule, at the one place every
    # caller (ContextCreate, SETRENDERTARGET, DP2, Clear2) goes through
    assert "why = vcr_rt_rtcheck(fmt, c->rt->lpGbl->wWidth, (ULONG)c->rt->lpGbl->lPitch);" in to
    assert to.index("vcr_rt_rtcheck(") < to.index("vcr_rt_zcheck(") < to.index("t->fmt = fmt;")
    rc = func(RT, "static __inline unsigned vcr_rt_rtcheck(")
    assert "rt_pitch < width * bytes || (rt_pitch & 0xfu) || rt_pitch > 0x3fffu" in rc
    c2 = code(func(D3D, "static DWORD APIENTRY D3d_Clear2("))
    dp2 = code(func(D3D, "static DWORD APIENTRY D3d_DrawPrimitives2("))
    rule = "(c->target.rt_pitch & 0xf) == 0;"
    assert rule in c2 and rule in dp2                              # Clear2 = DP2's drawable rule
    tr = func(D3D, "static void target_refused(")
    assert "VCR_RT_WHY_RTPITCH" in tr and "VCR_EV_DD_D3D, 17," in tr
    zc = func(RT, "static __inline unsigned vcr_rt_zcheck(")
    assert "if (!z_vid)\n        return VCR_RT_WHY_ZOFF;" in zc
    assert "z_pitch < width * bytes || (z_pitch & 0xfu) || z_pitch > 0x3fffu" in zc
    assert "z_w < width || z_h < height" in zc
    cr = code(func(D3D, "static void compute_regs("))
    assert "if (c->target.z_on && c->rs[D3DRENDERSTATE_ZENABLE] == D3DZB_TRUE)" in cr
    assert "c->zb &&" not in cr
    pr = func(RT, "static __inline int vcr_rt_programmable(")
    assert "fmt == VCR_RT_16 || (fmt == VCR_RT_32 && rt32)" in pr
    # a Z refusal is logged with its reason (event 513, what 15)
    tr = func(D3D, "static void target_refused(")
    assert "VCR_EV_DD_D3D, 15, c->target_why" in tr
    ev = (KMD / "include" / "vcr_events.h").read_text()
    assert "15 target Z refused" in ev and "16 armed" in ev and "17 target pitch refused" in ev


def test_video_memory_offset_zero_is_a_place_not_none():
    """The DirectDraw heap starts at video-memory offset 0 whenever the
    desktop sits at the top (vcrdd_ddraw.c heap_range; .124's recorder says
    "heap 0-1aff000"), so offset 0 is an address a surface could have.
    (Reconciled 2026-09-28: HeapVidMemAllocAligned answers 0 for a failed
    allocation, so the heap manager hands the block at 0 out and loses it -
    include/vcr_ddheap.h - rather than leaving a surface there; the rule
    stands as a defence.) 4a9793b tested the Z's OFFSET: a Z at 0 was refused at ContextCreate
    (DDERR_INVALIDPIXELFORMAT) where the proven HAL drew with it, and depth
    and the Z clear were gated on z_off != 0. The target itself was gated on
    rt_off != 0 in all three drawable tests (pre-existing). Now: a Z exists
    when z_on says so (attached, in video memory, fitting), a target when fmt
    says so - never a zero test on an offset. A Z NOT in video memory is
    still refused."""
    hdr = (KMD / "display" / "vcrdd_3d.h").read_text()
    assert "ULONG z_on;" in hdr and "OFFSET 0 IS A PLACE" in hdr
    assert "z_off 0: none" not in hdr
    to = code(func(D3D, "static ULONG target_of("))
    assert "t->z_on = c->zb && z_vid;" in to
    assert "t->z_pitch = t->z_on ? z_pitch : 0;" in to
    assert "t->z_pitch = z_off ? z_pitch : 0;" not in to
    assert "z_vid, z_pitch, z_w, z_h);" in to                      # the flag, not the offset
    zc = func(RT, "static __inline unsigned vcr_rt_zcheck(")
    assert "unsigned z_set, unsigned z_vid, unsigned z_pitch," in zc
    assert "!z_off" not in code(zc)
    # depth, the Z clear and every drawable test key on the flags
    cr = code(func(D3D, "static void compute_regs("))
    assert "c->target.z_on &&" in cr and "c->target.z_off &&" not in cr
    clr = code(func(E3D, "BOOL VcrDd3dClear("))
    assert "if ((what & VCR3D_CLEAR_Z) && t->z_on)" in clr and "t->z_off)" not in clr
    body = code(D3D)
    assert body.count("c->target.fmt && (c->target.rt_pitch & 0xf) == 0;") == 1   # SETRENDERTARGET
    assert body.count("!c->pd->exclusive_pid && c->target.fmt &&") == 2          # DP2, Clear2
    assert "c->target.rt_off &&" not in body
    # ContextCreate's log names where the first surfaces landed, and whether
    # the Z is in use (offset 0 would otherwise read as "none")
    cc = func(D3D, "static DWORD APIENTRY D3d_ContextCreate(")
    assert 'g_ctx[i].target.z_on ? "" : " (none)"' in cc

def test_the_glide_release_resets_3d_state_and_keeps_the_owner_on_failure():
    """(e) A Glide client that dies without grSstWinClose leaves chipMask,
    aaCtrl (the AA state behind the V5 6000 wedges), an extended/2PPC combine
    and stencil state on chip 0 for the next D3D user. At HWCRLSEXCLUSIVE,
    after RESTORE_MODE (whose mode set turns SLI off), a VSA-100 with
    Diag\\Reset3D = 1 writes vcr_3dseq.h's reset through the bounded PCI-FIFO
    path - for the OWNER's release only, and only while D3D is on. Default
    OFF: it has not run on silicon. And when RESTORE_MODE fails the owner is
    KEPT - the desktop mode is not back, SLI may still be on - so the 2D
    engine, DirectDraw and D3D stay off the chip until DrvAssertMode(TRUE)
    clears it, and says the owner DID release (restore_failed) rather than
    "never released".

    Third review (2026-09-27): a release from a process that is NOT the
    owner, while there is one, is refused BEFORE RESTORE_MODE (no mode set
    under a live client's command stream - pre-existing, and 4a9793b's reset
    rode on it for any pid); a release with no owner restores the mode as it
    always has and resets nothing; and DrvAssertMode(TRUE) - which cannot
    tell a killed owner from an alt-tabbed live one - no longer resets at
    all. So the ONE reset call site is the owner's own release, after a
    SUCCESSFUL mode set."""
    rel = ESC[ESC.index("case VCR_HWC_HWCRLSEXCLUSIVE:"):ESC.index("case VCR_HWC_UNMAP_MEMORY:")]
    body = code(rel)
    # the non-owner refusal comes first and writes nothing
    guard = "if (pd->exclusive_pid && pid != pd->exclusive_pid) {"
    assert body.index(guard) < body.index("IOCTL_VCR_RESTORE_MODE") < body.index("if (rc) {") < \
        body.index("VcrDdGlideReset3d(pd, &detail)") < body.index("pd->exclusive_pid = 0;")
    refused = body[body.index(guard):body.index("}", body.index(guard))]
    assert "break;" in refused and "VCR_EV_HWC_EXCLUSIVE, 4, pid, pd->exclusive_pid" in refused
    for never in ("VcrIoctl", "RESTORE_MODE", "VcrDdGlideReset3d", "exclusive_pid = 0",
                  "resStatus = VCR_HWC_OK"):
        assert never not in refused, never                        # no mode set, nothing written
    fail = body[body.index("if (rc) {"):body.index("}", body.index("if (rc) {"))]
    assert "break;" in fail and "exclusive_pid = 0" not in fail   # the owner is kept
    assert "pd->restore_failed = rc;" in fail                     # ... and why
    assert body.count("pd->exclusive_pid = 0;") == 1
    # the owner's own release only
    assert "if (pd->reset3d && pd->exclusive_pid && pid == pd->exclusive_pid) {" in body
    assert body.count("VcrDdGlideReset3d(") == 1
    assert "a release with no exclusive owner" in body            # no owner: logged, not reset
    assert body.index("pd->exclusive_pid = 0;") < body.index("pd->restore_failed = 0;")
    setx = code(ESC[ESC.index("case VCR_HWC_HWCSETEXCLUSIVE:"):ESC.index("case VCR_HWC_HWCRLSEXCLUSIVE:")])
    assert "pd->restore_failed = 0;" in setx                      # a new session starts clean
    assert "restore_failed" in (KMD / "display" / "vcrdd.h").read_text()
    # the reset: switches first, then the pre-check (reads only), THEN writes
    rs = code(func(E2D, "ULONG VcrDdGlideReset3d("))
    assert "if (!pd->reset3d || pd->d3d_disabled || !pd->napalm || !pd->pjRegs || !pd->g2d_ok)" in rs
    assert rs.index("return VCR_R3D_OFF;") < rs.index("run = idle_before_write(pd, &s);") < \
        rs.index("cmd = rd(pd, VCR_CMD_BASESIZE0);") < rs.index("why = vcr_3d_reset_blocked(run, cmd);") \
        < rs.index("if (why) {") < rs.index("n = vcr_3d_glide_reset_seq(w);") < rs.index("wr(pd, V3D_BASE")
    pre = rs[:rs.index("n = vcr_3d_glide_reset_seq(w);")]
    assert "wr(" not in pre and "VcrDdRoom(" not in pre           # nothing written before the gate
    assert "if (run >= VCR_IDLE_READS)\n        cmd = rd(pd, VCR_CMD_BASESIZE0);" in rs
    assert "VcrDdRoom(pd, n - i < 8 ? n - i : 8)" in rs            # bounded, in FIFO-sized chunks
    assert "wr(pd, V3D_BASE + w[i].off, w[i].val);" in rs          # chip 0's window only
    assert "VcrDd2dSync(pd);" in rs
    assert "return pd->g2d_ok ? VCR_R3D_DONE : VCR_R3D_GAVEUP;" in rs
    # the pre-check is VcrDd2dSync's idle, not a new one - and VcrDd2dSync
    # itself is untouched (test_vcr_kmd_2d.py pins its text)
    ib = func(E2D, "static ULONG idle_before_write(")
    assert "i < SPIN_CAP && run < VCR_IDLE_READS" in ib             # bounded
    assert "run = vcr_idle_run(s, pd->g2d_fifo_full, run);" in ib
    assert "give_up(" not in ib                                    # a refusal, not accel off
    sync = func(E2D, "void VcrDd2dSync(")
    assert "(s & ST_BUSY) || (s & ST_FIFO_FREE) < pd->g2d_fifo_full" in sync and "idle < 3" in sync
    ir = func(SEQ, "static __inline unsigned vcr_idle_run(")
    assert "(status & VCR_STATUS_BUSY) || (status & VCR_STATUS_FIFOLEVEL_MASK) < fifo_full" in ir
    assert re.search(r"#define VCR_IDLE_READS\s+3u", SEQ)
    assert re.search(r"#define ST_BUSY\s+\(1u << 9\)", E2D) and \
        re.search(r"#define ST_FIFO_FREE\s+0x1fu", E2D)
    vr = (KMD / "include" / "vcr_regs.h").read_text()
    assert re.search(r"#define VCR_STATUS_BUSY\s+\(1u << 9\)", vr)
    assert re.search(r"#define VCR_STATUS_FIFOLEVEL_MASK\s+0x1f\b", vr)
    assert re.search(r"#define VCR_CMD_BASESIZE0\s+\(VCR_MB0_CMDAGP \+ 0x24\)", vr)
    assert re.search(r"#define VCR_CMDFIFO_EN\s+\(1u << 8\)", SEQ)
    gate = func(SEQ, "static __inline unsigned vcr_3d_reset_blocked(")
    assert gate.index("VCR_R3D_BUSY") < gate.index("VCR_R3D_CMDFIFO")
    # a Glide client KILLED without releasing: DrvAssertMode(TRUE) clears its
    # owner after the mode set, as it always has - and does NOT reset: it
    # cannot tell a killed owner from an alt-tabbed live one
    amsrc = func((KMD / "display" / "vcrdd.c").read_text(), "BOOL APIENTRY DrvAssertMode(")
    am = code(amsrc)
    assert "VcrDdGlideReset3d" not in am
    assert "if (stale && pd->reset3d)" in am and "NOT reset: it cannot be shown to be gone" in am
    assert "ULONG stale = pd->exclusive_pid, failed = pd->restore_failed;" in am
    assert "its RESTORE_MODE had failed" in am and "never released" in am
    assert am.index("if (stale && failed)") < am.index("never released")
    assert am.count("pd->restore_failed = 0;") == 1
    assert 'x->reset3d = VcrDiagGet(L"Reset3D", 0);' in MPC
    assert "(x->reset3d ? VCR_INFO_F_RESET3D : 0)" in MPC
    assert "pd->reset3d = pd->napalm && (info.flags & VCR_INFO_F_RESET3D) ? 1 : 0;" in E2D
    gs = func(SEQ, "static __inline unsigned vcr_3d_glide_reset_seq(")
    order = [gs.index(r) for r in ("V3D_CHIPMASK", "V3D_SLICTRL", "V3D_NOPCMD", "V3D_COMBINEMODE",
                                   "V3D_AACTRL", "V3D_STENCILMODE", "V3D_STENCILOP")]
    assert order == sorted(order)
    assert "w[n].off = V3D_CHIPMASK;    w[n++].val = VCR_3D_CHIPMASK_ALL;" in gs
    assert re.search(r"#define VCR_3D_CHIPMASK_ALL\s+0xffffffffu", SEQ)
    assert "w[n].off = V3D_SLICTRL;     w[n++].val = 0;" in gs     # 0 only: SLI stays the miniport's
    assert "V3D_RENDERMODE" not in gs
    regs = (KMD / "include" / "vcr_3dregs.h").read_text()
    for name, off in (("COMBINEMODE", 0x208), ("SLICTRL", 0x20c), ("AACTRL", 0x210),
                      ("CHIPMASK", 0x214)):
        assert re.search(rf"#define V3D_{name}\s+0x{off:x}\b", regs), name
    assert re.search(r"#define VCR_3D_AACTRL\s+\(VCR_MB0_3D \+ 0x210\)", vr)   # the miniport agrees
    ev = (KMD / "include" / "vcr_events.h").read_text()
    assert "4 release refused, not the owner - no mode set" in ev
    assert "3 Glide 3D state reset: c=result (0 off/not run 1 reset 2 chip not idle 3 command FIFO on" in ev


def test_the_register_offsets_are_computed_from_the_gpl_header():
    """Every offset the new writes use, re-computed with offsetof() over the
    GPL h5 h3regs.h SstRegs - the rule vcr_3dregs.h states. Skips LOUDLY when
    the retro3dfx-glide clone is absent (run build-stack.sh). Since
    2026-12-04 also every command FIFO register and status bit the stale
    FIFO guard reads or writes (vcr_fifoguard.h, G01): both CmdFifo blocks of
    SstCRegs, the baseSize bits and CMD0/CMD1_BUSY. And what the Direct3D
    baseline (G03, vcr_3d_d3d_baseline_seq) writes that nothing wrote before
    - chromaRange, clip rectangle 1, the TMU0|TMU1 chip field its nopCMDs and
    TMU chromaRange go to (h3defs.h SST_TMU/SST_CHIP) - and every bit its
    residue read judges (vcr_3d_residue_found). Since 2026-12-07 (the vertex
    diet review, Diag\\D3DFastSetup) also the triangle setup unit - every
    register sSetupMode .. sBeginTriCMD, sARGB among them, and every
    SST_SETUP_* bit against vcr_3dregs.h's SM_* - and pciInit0's offset and
    low-water mark field (SST_PCI_LOWTHRESH, its shift and its WIDTH, the
    credit's reserve), computed against the GPL h3 header (Banshee/Voodoo3)
    AND the h5 one (VSA-100): the vertex path and the credit run on both."""
    import shutil, subprocess, tempfile
    import pytest
    main_cr = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
    glide = next((p / "build/retro3dfx-glide" for p in (REPO / "voodoo-cleanroom", main_cr)
                  if (p / "build/retro3dfx-glide/glide3x/h5/incsrc/h3regs.h").is_file()), None)
    cc = shutil.which("gcc") or shutil.which("cc")
    if glide is None or not cc:
        pytest.skip("retro3dfx-glide clone or host compiler absent - offsets NOT re-computed")
    prog = r"""
#include <stdio.h>
#include <stddef.h>
#include "3dfx.h"
#include "h3regs.h"
#include "h3defs.h"
#include "vcr_3dseq.h"
#include "vcr_fifoguard.h"
#define P(f, v) printf("%s %d\n", #f, (int)(offsetof(SstRegs, f) == (v)))
#define Q(n, e) printf("%s %d\n", n, (int)(e))
int main(void) {
    P(renderMode, V3D_RENDERMODE); P(stencilMode, V3D_STENCILMODE); P(stencilOp, V3D_STENCILOP);
    P(colBufferAddr, V3D_COLBUFFERADDR); P(auxBufferStride, V3D_AUXBUFFERSTRIDE);
    P(combineMode, V3D_COMBINEMODE); P(sliCtrl, V3D_SLICTRL); P(aaCtrl, V3D_AACTRL);
    P(chipMask, V3D_CHIPMASK); P(nopCMD, V3D_NOPCMD); P(zaColor, V3D_ZACOLOR);
    /* the Direct3D baseline (G03): what it writes that nothing wrote before,
     * the chip field of its TMU writes, and the bits its residue read judges */
    P(chromaRange, V3D_CHROMARANGE); P(clipLeftRight1, V3D_CLIPLEFTRIGHT1);
    P(clipBottomTop1, V3D_CLIPBOTTOMTOP1); P(fbzMode, V3D_FBZMODE);
    Q("SST_TMU(0)", (long)SST_TMU(0, 0) == V3D_TMU0);
    Q("SST_TMU(1)", (long)SST_TMU(0, 1) == V3D_TMU1);
    Q("SST_TMU(0) | SST_TMU(1)", ((long)SST_TMU(0, 0) | (long)SST_TMU(0, 1)) == V3D_TMU01);
    Q("SST_CHIP(TMU0|TMU1 = 6)", (long)SST_CHIP(0, 6) == V3D_TMU01);
    Q("SST_RM_ENGUARDBAND", SST_RM_ENGUARDBAND == RM_GUARDBAND);
    Q("SST_RM_DITHER_ROTATION", SST_RM_DITHER_ROTATION == RM_DITHER_ROTATION);
    Q("SST_STENCIL_ENABLE", SST_STENCIL_ENABLE == STM_ENABLE);
    Q("SST_STENCIL_WMASK", SST_STENCIL_WMASK == STM_WMASK);
    Q("SST_ENCHROMAKEY", SST_ENCHROMAKEY == FZ_CHROMAKEY);
    Q("SST_ENSTIPPLE", SST_ENSTIPPLE == FZ_STIPPLE);
    Q("SST_ENSTIPPLEPATTERN", SST_ENSTIPPLEPATTERN == FZ_STIPPLEPATTERN);
    /* the Glide 3D reset's pre-check (vcr_3dseq.h) and its chip mask */
    Q("cmdFifo0.baseSize", offsetof(SstCRegs, cmdFifo0.baseSize) + VCR_MB0_CMDAGP == VCR_CMD_BASESIZE0);
    Q("SST_CMDFIFOEN", SST_CMDFIFOEN == VCR_CMDFIFO_EN);
    Q("SST_BUSY", SST_BUSY == VCR_STATUS_BUSY);
    Q("SST_PCIFIFO_FREE", SST_PCIFIFO_FREE == VCR_STATUS_FIFOLEVEL_MASK);
    Q("SST_CHIP_MASK_ALL_CHIPS", SST_CHIP_MASK_ALL_CHIPS == VCR_3D_CHIPMASK_ALL);
    /* the stale command FIFO guard (vcr_fifoguard.h, G01): both CmdFifo blocks */
    Q("sizeof(CmdFifo)", sizeof(CmdFifo) == VCR_CMDFIFO_STRIDE);
    Q("cmdFifo0.baseAddrL", offsetof(SstCRegs, cmdFifo0.baseAddrL) + VCR_MB0_CMDAGP == VCR_CMD_BASEADDR(0));
    Q("cmdFifo0.baseSize(n)", offsetof(SstCRegs, cmdFifo0.baseSize) + VCR_MB0_CMDAGP == VCR_CMD_BASESIZE(0));
    Q("cmdFifo0.readPtrL", offsetof(SstCRegs, cmdFifo0.readPtrL) + VCR_MB0_CMDAGP == VCR_CMD_READPTRL0);
    Q("cmdFifo0.aMin", offsetof(SstCRegs, cmdFifo0.aMin) + VCR_MB0_CMDAGP == VCR_CMD_AMIN0);
    Q("cmdFifo0.aMax", offsetof(SstCRegs, cmdFifo0.aMax) + VCR_MB0_CMDAGP == VCR_CMD_AMAX0);
    Q("cmdFifo0.depth", offsetof(SstCRegs, cmdFifo0.depth) + VCR_MB0_CMDAGP == VCR_CMD_DEPTH0);
    Q("cmdFifo0.holeCount", offsetof(SstCRegs, cmdFifo0.holeCount) + VCR_MB0_CMDAGP == VCR_CMD_HOLES0);
    Q("cmdFifo1.baseAddrL", offsetof(SstCRegs, cmdFifo1.baseAddrL) + VCR_MB0_CMDAGP == VCR_CMD_BASEADDR(1));
    Q("cmdFifo1.baseSize", offsetof(SstCRegs, cmdFifo1.baseSize) + VCR_MB0_CMDAGP == VCR_CMD_BASESIZE1);
    Q("cmdFifo1.readPtrL", offsetof(SstCRegs, cmdFifo1.readPtrL) + VCR_MB0_CMDAGP == VCR_CMD_READPTRL(1));
    Q("cmdFifo1.aMin", offsetof(SstCRegs, cmdFifo1.aMin) + VCR_MB0_CMDAGP == VCR_CMD_AMIN(1));
    Q("cmdFifo1.aMax", offsetof(SstCRegs, cmdFifo1.aMax) + VCR_MB0_CMDAGP == VCR_CMD_AMAX(1));
    Q("cmdFifo1.depth", offsetof(SstCRegs, cmdFifo1.depth) + VCR_MB0_CMDAGP == VCR_CMD_DEPTH(1));
    Q("cmdFifo1.holeCount", offsetof(SstCRegs, cmdFifo1.holeCount) + VCR_MB0_CMDAGP == VCR_CMD_HOLES(1));
    Q("SST_CMDFIFOAGP", SST_CMDFIFOAGP == VCR_CMDFIFO_AGP);
    Q("SST_HOLECNTDISABLE", SST_HOLECNTDISABLE == VCR_CMDFIFO_HOLES_OFF);
    Q("SST_BASEADDRL", SST_BASEADDRL == VCR_CMDFIFO_ADDR_MASK);
    Q("SST_BASESIZE inside the 8-bit pages field", (SST_BASESIZE & ~VCR_CMDFIFO_PAGES_MASK) == 0);
    Q("SST_FBI_BUSY", SST_FBI_BUSY == VCR_STATUS_FBI_BUSY);
    Q("SST_TMU_BUSY", SST_TMU_BUSY == VCR_STATUS_TMU_BUSY);
    Q("SST_GUI_BUSY", SST_GUI_BUSY == VCR_STATUS_GUI_BUSY);
    Q("SST_CMD0_BUSY", SST_CMD0_BUSY == VCR_STATUS_CMD0_BUSY);
    Q("SST_CMD1_BUSY", SST_CMD1_BUSY == VCR_STATUS_CMD1_BUSY);
    return 0;
}
"""
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "o.c"
        c.write_text(prog)
        exe = Path(d) / "o"
        subprocess.run([cc, "-I", str(glide / "glide3x/h5/incsrc"), "-I", str(glide / "swlibs/fxmisc"),
                        "-I", str(KMD / "include"), str(c), "-o", str(exe)], check=True)
        out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout
    bad = [ln for ln in out.split("\n") if ln and not ln.endswith(" 1")]
    assert not bad, bad
    # the vertex diet (Diag\\D3DFastSetup, G48/G58): the setup unit's registers
    # and bits, and pciInit0's low-water mark - h3 AND h5, each its own width
    setup = r"""
#include <stdio.h>
#include <stddef.h>
#include "3dfx.h"
#include "h3regs.h"
#include "h3defs.h"
#include "vcr_3dregs.h"
#include "vcr_regs.h"
#define P(f, v) printf("%s %d\n", #f, (int)(offsetof(SstRegs, f) == (v)))
#define Q(n, e) printf("%s %d\n", n, (int)(e))
int main(void) {
    P(sSetupMode, V3D_SSETUPMODE); P(sVx, V3D_SVX); P(sVy, V3D_SVY); P(sARGB, V3D_SARGB);
    P(sRed, V3D_SRED); P(sGreen, V3D_SGREEN); P(sBlue, V3D_SBLUE); P(sAlpha, V3D_SALPHA);
    P(sVz, V3D_SVZ); P(sOowfbi, V3D_SOOWFBI); P(sOow0, V3D_SOOW0); P(sSow0, V3D_SSOW0);
    P(sTow0, V3D_STOW0); P(sOow1, V3D_SOOW1); P(sSow1, V3D_SSOW1); P(sTow1, V3D_STOW1);
    P(sDrawTriCMD, V3D_SDRAWTRICMD); P(sBeginTriCMD, V3D_SBEGINTRICMD);
    Q("SST_SETUP_RGB", SST_SETUP_RGB == SM_RGB); Q("SST_SETUP_A", SST_SETUP_A == SM_A);
    Q("SST_SETUP_Z", SST_SETUP_Z == SM_Z); Q("SST_SETUP_Wfbi", SST_SETUP_Wfbi == SM_WFBI);
    Q("SST_SETUP_W0", SST_SETUP_W0 == SM_W0); Q("SST_SETUP_ST0", SST_SETUP_ST0 == SM_ST0);
    Q("SST_SETUP_W1", SST_SETUP_W1 == SM_W1); Q("SST_SETUP_ST1", SST_SETUP_ST1 == SM_ST1);
    Q("SST_SETUP_FAN", SST_SETUP_FAN == SM_FAN);
    Q("SST_SETUP_EN_CULLING", SST_SETUP_EN_CULLING == SM_CULL);
    Q("SST_SETUP_CULL_NEGATIVE", SST_SETUP_CULL_NEGATIVE == SM_CULL_NEGATIVE);
    Q("SST_SETUP_DIS_PINGPONG", SST_SETUP_DIS_PINGPONG == SM_NO_PINGPONG);
    Q("pciInit0", offsetof(SstIORegs, pciInit0) == VCR_R_PCIINIT0);
    Q("SST_PCI_LOWTHRESH_SHIFT", SST_PCI_LOWTHRESH_SHIFT == VCR_PI0_LOWTHRESH_SHIFT);
    Q("SST_PCI_LOWTHRESH", SST_PCI_LOWTHRESH == (VCR_LT_MASK << VCR_PI0_LOWTHRESH_SHIFT));
    return 0;
}
"""
    for chip, mask in (("h3", "VCR_PI0_LOWTHRESH_H3"), ("h5", "VCR_PI0_LOWTHRESH_H5")):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "s.c"
            c.write_text(setup)
            exe = Path(d) / "s"
            subprocess.run([cc, f"-DVCR_LT_MASK={mask}", "-I", str(glide / f"glide3x/{chip}/incsrc"),
                            "-I", str(glide / "swlibs/fxmisc"), "-I", str(KMD / "include"), str(c),
                            "-o", str(exe)], check=True)
            out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout
        lines = [ln for ln in out.split("\n") if ln]
        assert len(lines) == 33, (chip, lines)
        bad = [ln for ln in lines if not ln.endswith(" 1")]
        assert not bad, (chip, bad)


def test_d3dprobe_noz_and_the_depth_stencil_caps_report():
    """(f) --noz (EnableAutoDepthStencil FALSE) lets the first 32 bpp step
    on silicon run renderMode + the colour fastfill with no aux buffer write
    at all: clears drop D3DCLEAR_ZBUFFER (with no Z it fails the whole Clear)
    and ztest is skipped. caps answers, with no device and no mode switch,
    how the runtime maps the HAL's Z list: CheckDeviceFormat and
    CheckDepthStencilMatch of D24X8 / D24S8 / D16 for X8R8G8B8 and R5G6B5,
    and CheckDeviceType of a fullscreen HAL device in each."""
    assert 'else if (!strcmp(a, "--noz")) g_noz = 1;' in PROBE
    assert "pp.EnableAutoDepthStencil = !g_noz;" in PROBE
    assert "D3DCLEAR_TARGET | (g_noz ? 0 : D3DCLEAR_ZBUFFER)" in func(PROBE, "static int frame_begin(")
    zt = PROBE[PROBE.index('!strcmp(t, "ztest")'):]
    assert zt.index("if (g_noz) {") < zt.index("frame_begin(0)")
    assert '\\"noz\\":%d' in PROBE
    main = PROBE[PROBE.index("int main("):]
    caps = main[main.index('if (!strcmp(mode, "caps")) {'):main.index("/* a device: windowed")]
    for f in ("D3DFMT_D24X8", "D3DFMT_D24S8", "D3DFMT_D16", "D3DFMT_X8R8G8B8", "D3DFMT_R5G6B5"):
        assert f in caps, f
    assert "IDirect3D8_CheckDepthStencilMatch(d3d, 0, D3DDEVTYPE_HAL, zrt[i].f," in caps
    assert "IDirect3D8_CheckDeviceType(d3d, 0, D3DDEVTYPE_HAL, zrt[i].f, zrt[i].f," in caps
    assert '"z24x8"' in caps and "zmatch" in caps
    # one key per name: "hal" is already GetDeviceCaps' HRESULT
    assert re.findall(r'\\"(\w+)\\":\{', caps).count("hal") == 0
    assert '\\"hal_fullscreen\\":{' in caps
    # caps makes no device and switches nothing
    assert "CreateDevice" not in code(caps) and "vcr_pace_before_switch" not in caps


def test_d3dprobe_zfmt_asks_for_a_depth_format_the_hal_must_refuse():
    """--zfmt d24s8 on a 16 bpp device is how an application asks a
    Banshee/Voodoo3 (or a VSA-100 without Diag\\D3D32) for a Z the HAL does
    not have - the refusal case of the 32 bpp track, run on the 86Box bed
    2026-09-27. The asked format replaces d3dprobe's own pick AFTER that pick
    and BEFORE CreateDevice; an unknown name, or one with --noz, is refused
    before any device or switch; a failed CreateDevice says which formats
    were asked. d3dprobe_run passes --zfmt only when given: today's command
    line is unchanged."""
    import argparse
    import sys
    main = PROBE[PROBE.index("int main("):]
    assert 'else if (!strcmp(a, "--zfmt") && v) {' in main
    for name, fmt in (("d16", "D3DFMT_D16"), ("d24x8", "D3DFMT_D24X8"), ("d24s8", "D3DFMT_D24S8")):
        zn = func(PROBE, "static D3DFORMAT zfmt_named(")
        assert f'if (!strcmp(v, "{name}"))\n        return {fmt};' in zn
    bad = main.index("if (bad_zfmt || (g_zfmt != D3DFMT_UNKNOWN && g_noz)) {")
    assert bad < main.index("Direct3DCreate8(") < main.index("IDirect3D8_CreateDevice(")
    pick = main.index("pp.AutoDepthStencilFormat = z32[k];")
    force = main.index("pp.AutoDepthStencilFormat = g_zfmt;")
    assert pick < force < main.index("IDirect3D8_CreateDevice(")
    fail = main[main.index("if (FAILED(hr)) {\n        say(\"RESULT {\\\"mode\\\":\\\"%s\\\",\\\"error\\\":\\\"CreateDevice"):]
    fail = fail[:fail.index("return 2;")]
    assert '\\"zfmt\\":%u' in fail and '\\"fmt\\":%u' in fail
    sys.path.insert(0, str(KMD / "tools"))
    sys.path.insert(0, str(REPO))
    import d3dprobe_run
    ns = argparse.Namespace(mode="render", res="640x480", bpp=16, frames=200, full=False,
                            novsync=False, tests="")
    assert d3dprobe_run.lab_args(ns, "L") == "render --res 640x480 --bpp 16 --frames 200 --log L"
    ns.zfmt = "d24s8"
    assert d3dprobe_run.lab_args(ns, "L").endswith(" --zfmt d24s8")
    run = (KMD / "tools" / "d3dprobe_run.py").read_text()
    assert 'choices=("d16", "d24x8", "d24s8")' in run


def test_d3dprobe_run_passes_noz_and_refuses_it_before_anything_connects(monkeypatch, capsys):
    """Plan step 16's first 32 bpp step on silicon is `render --noz` (the
    colour path alone), and d3dprobe.exe has had --noz since the 32 bpp track
    - but d3dprobe_run.py could not ask for it (a tool gap from the plan
    checklist, 2026-09-27). It now passes --noz through; the command line is
    unchanged without it; and --noz with --zfmt (which d3dprobe refuses, but
    only after the upload) or with caps (no device) is refused before any
    connection."""
    import argparse
    import asyncio
    import sys
    sys.path.insert(0, str(KMD / "tools"))
    sys.path.insert(0, str(REPO))
    import d3dprobe_run
    base = dict(mode="render", res="640x480", bpp=32, frames=200, full=True, novsync=False,
                tests="", zfmt=None, noz=False)
    ns = argparse.Namespace(**base)
    assert d3dprobe_run.lab_args(ns, "L") == \
        "render --res 640x480 --bpp 32 --frames 200 --log L --full"          # as before
    ns.noz = True
    assert d3dprobe_run.lab_args(ns, "L") == \
        "render --res 640x480 --bpp 32 --frames 200 --log L --full --noz"
    assert d3dprobe_run.arg_refusal(ns) is None
    # the flag d3dprobe.exe itself parses
    assert 'else if (!strcmp(a, "--noz")) g_noz = 1;' in PROBE

    async def no_box(*a, **k):
        raise AssertionError("a refused run connected to the box")
    monkeypatch.setattr(d3dprobe_run, "call", no_box)
    monkeypatch.setattr(d3dprobe_run, "call_st", no_box)
    for extra, why in (({"zfmt": "d24s8"}, "--noz with --zfmt"),
                       ({"mode": "caps", "full": False}, "--noz with caps")):
        a = argparse.Namespace(**dict(base, noz=True, host="127.0.0.1", port=19920, timeout=180,
                                      tool="x", test_bed=True, **extra))
        assert why in d3dprobe_run.arg_refusal(a)
        assert asyncio.run(d3dprobe_run.main_async(a)) == 2
        out = capsys.readouterr().out
        assert '"refused": true' in out and why in out
    # and argparse knows the flag
    run = (KMD / "tools" / "d3dprobe_run.py").read_text()
    assert 'ap.add_argument("--noz", action="store_true",' in run


def test_d3dprobe_fill_mode_is_opt_in_and_refused_when_it_cannot_mean_it(monkeypatch, capsys):
    """perf --fill L (2026-12-04): System Shock 2 on .124 measured GPU-fill
    bound - 12.71 fps at 166.8 MHz, 11.33 at 149.7 (fps x0.891 for clock
    x0.898), ~9.8 core clocks a screen pixel at 1280x1024
    (evidence/ss2_1204/INDEX.md) - and the existing perf scene's triangles
    are degenerate slivers, so nothing measured textured pixels per clock.
    The fill mode draws L quads that cover the back buffer exactly once each
    (mpix_s = L*w*h*fps). It is opt-in: without --fill the command line is
    byte-for-byte today's. A Z test with no depth buffer, a fill outside perf,
    or a fill option without --fill is refused before anything connects - and
    d3dprobe.exe refuses the same before any device or mode switch."""
    import argparse
    import asyncio
    import sys
    sys.path.insert(0, str(KMD / "tools"))
    sys.path.insert(0, str(REPO))
    import d3dprobe_run
    base = dict(mode="perf", res="1280x1024", bpp=16, frames=100, full=True, novsync=True,
                tests="", zfmt=None, noz=False, fill=None, tex=1, zt=False, blend=False,
                point=False, minify=1)
    ns = argparse.Namespace(**base)
    assert d3dprobe_run.lab_args(ns, "L") == \
        "perf --res 1280x1024 --bpp 16 --frames 100 --log L --full --novsync"   # as before
    assert d3dprobe_run.arg_refusal(ns) is None
    ns.fill, ns.zt = 8, True
    assert d3dprobe_run.lab_args(ns, "L") == ("perf --res 1280x1024 --bpp 16 --frames 100 --log L"
                                              " --full --novsync --fill 8 --tex 1 --zt")
    assert d3dprobe_run.arg_refusal(ns) is None
    ns.tex, ns.minify, ns.blend, ns.point = 2, 4, True, True
    assert d3dprobe_run.lab_args(ns, "L").endswith(" --fill 8 --tex 2 --minify 4 --zt --blend --point")
    refused = [
        dict(fill=None, zt=True),                       # an option without the mode
        dict(fill=None, tex=2),
        dict(fill=4, mode="render"),                    # fill outside perf
        dict(fill=65), dict(fill=-1),                   # 0-64 layers
        dict(fill=4, tex=3), dict(fill=4, minify=0), dict(fill=4, minify=17),
        dict(fill=4, zt=True, noz=True),                # a Z test with no depth buffer
    ]
    for over in refused:
        assert d3dprobe_run.arg_refusal(argparse.Namespace(**{**base, **over})), over

    async def no_box(*a, **k):
        raise AssertionError("a refused run connected to the box")
    monkeypatch.setattr(d3dprobe_run, "call", no_box)
    monkeypatch.setattr(d3dprobe_run, "call_st", no_box)
    rc = asyncio.run(d3dprobe_run.main_async(argparse.Namespace(**{**base, "fill": 4, "zt": True,
                                                                     "noz": True})))
    assert rc != 0 and "--zt with --noz" in capsys.readouterr().out

    # d3dprobe.exe: the flags it parses, its own refusal before any device,
    # the rate it reports, and that a fill run never reaches the old scene
    for flag in ('"--fill") && v) { g_fill = atoi(v);', '"--tex") && v) { g_fill_tex = atoi(v);',
                 '"--minify") && v) { g_fill_minify = atoi(v);', '"--blend")) g_fill_blend = 1;',
                 '"--zt")) g_fill_zt = 1;', '"--point")) g_fill_point = 1;'):
        assert flag in PROBE, flag
    main = func(PROBE, "int main(")
    refuse = main.index("(g_fill_zt && g_noz)")
    assert refuse < main.index("Direct3DCreate8(") < main.index("IDirect3D8_CreateDevice(")
    fill = func(PROBE, "static int perf_fill(")
    assert "(double)L * w * h * f / dt / 1e6" in fill
    # each quad covers the back buffer exactly once: pixel centres -0.5 .. w-0.5
    assert "float x0 = -0.5f, y0 = -0.5f, x1 = (float)w - 0.5f, y1 = (float)h - 0.5f;" in fill
    assert main.index('if (!strcmp(mode, "perf") && g_fill >= 0) {') < \
        main.index("IDirect3DTexture8 *tx = checker(64, 0xffff0000, 0xff0000ff);")


def test_vertices_get_the_half_pixel_centre_offset():
    # D3D pixel centres are integers, the Voodoo samples at +0.5 (3dfx's H5
    # HAL: pixelOffset 0.5, PIXELCENTER=1 by default). With 0 a 1:1 texture
    # sampled texel (x+1, y+1) everywhere - d3dprobe rgb565_decode1 failed
    # 1024/1024 on .124 and UT2003's fonts were noise (2026-11-08).
    init = func(E3D, "void VcrDd3dDrawInit(")
    assert "d->xy_bias = 0.5f;" in init
    # vertex() is the builder vertex_seq() since 2026-12-07 (G48/G58)
    vtx = func(E3D, "static ULONG vertex_seq(")
    assert "p[0] + d->xy_bias" in vtx and "p[1] + d->xy_bias" in vtx


def test_every_texture_is_placed_16_byte_aligned_by_the_driver():
    # DirectDraw's linear heap places surfaces on 4-byte boundaries and
    # texBaseAddr holds bits 25:4, so a texture at ...4 is sampled from 4
    # bytes before it: UT2003's single-level DXT5 font pages at 0x91d6b4 /
    # 0x93d6b4 drew as coloured noise on .124 (2026-11-08). Single levels go
    # through the chain allocator (HeapVidMemAllocAligned, 16) like chains;
    # render-target textures keep DirectDraw's placement.
    f = func(D3D, "static int mipchain_ext(")
    assert "(DDSCAPS_TEXTURE | DDSCAPS_MIPMAP)) !=" not in f
    assert "!(top->ddsCaps.dwCaps & DDSCAPS_TEXTURE)" in f
    assert "DDSCAPS_SYSTEMMEMORY | DDSCAPS_3DDEVICE" in f
    assert "al.dwStartAlignment = 16;" in f and "HeapVidMemAllocAligned(" in f


# ---- G03: the Direct3D baseline (Diag\D3DSafe bit 1) -------------------------------------
# Design: voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/designs/G03.md section 4.2,
# adapted to the M0.1 allocation table (include/vcr_ioctl.h): the switch is bit 1 of the
# ONE Diag\D3DSafe word the miniport already hands the display whole in vcr_info.d3dsafe -
# no VCR_INFO_F_ flag of its own (the design's VCR_INFO_F_D3DBASE was superseded) - and
# its events are 514 what 1 (the shared "armed" line) and what 7 (the residue read).
# The sequence itself is pinned write for write, against a register-file model, in
# tests/native/test_vcr_kmd_d3dseq.c; these pin where and when the driver writes it.

E3H = (KMD / "display" / "vcrdd_3d.h").read_text(encoding="latin-1")
DDH = (KMD / "display" / "vcrdd.h").read_text(encoding="latin-1")
DISPLAY = sorted((KMD / "display").glob("*.[ch]"))
# what only vcr_3dseq.h's two sequences (the Glide release reset and the D3D baseline)
# may write. G51 (Direct3D SLI) takes over chipMask and sliCtrl and finds every writer here
BASELINE_ONLY = ("V3D_COMBINEMODE", "V3D_SLICTRL", "V3D_CHIPMASK", "V3D_AACTRL",
                 "V3D_CHROMARANGE", "V3D_TMU01", "VCR_3D_CHIPMASK_ALL")
CLIP1 = ("V3D_CLIPLEFTRIGHT1", "V3D_CLIPBOTTOMTOP1")
# vcrdd_3d.c's writers of chip 0's 3D registers that the HAL draws with -
# the last three G49 part A's (D3DFastSetup bit 2, 2026-12-24, default off)
HAL_WRITERS = ("VcrDd3dTarget", "VcrDd3dState", "VcrDd3dClear", "VcrDd3dTriangle",
               "VcrDd3dTexFlush", "VcrDd3dStripStart", "VcrDd3dStripNext", "VcrDd3dSetupMode")


def ccode(src):
    """the C without comments, // comments or the blanks a trailing comment leaves"""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    src = re.sub(r"//[^\n]*", "", src)
    return re.sub(r"[ \t]+\n", "\n", src)


def defn(src, sig):
    """the function DEFINED by sig (a line starting with it) through its closing brace"""
    m = re.search(r"^" + re.escape(sig), src, re.M)
    assert m, f"no definition starting with {sig!r}"
    return src[m.start():src.index("\n}\n", m.start()) + 3]


def c_functions(src):
    """{name: comment-free text, definition line to closing brace} of every function"""
    s = ccode(src)
    out = {}
    for m in re.finditer(r"^(?:static\s+)?(?:[A-Za-z_]\w*\s+)+\**\s*(\w+)\s*\([^;{]*\)\s*\{",
                         s, re.M):
        out[m.group(1)] = s[m.start():s.index("\n}\n", m.start()) + 3]
    return out


def calls(body, name):
    return len(re.findall(r"(?<![\w>.])" + re.escape(name) + r"\s*\(", body))


def at(body, pattern):
    """where a regex first matches in body - asserted to match"""
    m = re.search(pattern, body)
    assert m, f"{pattern!r} not found"
    return m.start()


def in_order(body, *patterns):
    """each regex found, and in this order"""
    pos = [at(body, p) for p in patterns]
    assert pos == sorted(pos), list(zip(patterns, pos))


def test_d3d_baseline_is_a_default_off_switch_written_once_per_call():
    """G03. Measured on .124: after an OpenGL title System Shock 2's Direct3D
    drew only its lightmaps. The HAL draws through 3D state it never writes -
    combineMode, chipMask, sliCtrl, aaCtrl, the chroma ranges, stencil at
    16 bpp, clip rectangle 1 - so whatever wrote it last is what it draws
    with. With Diag\\D3DSafe bit 1 on a VSA-100, every DrawPrimitives2/Clear2
    call that DRAWS writes vcr_3dseq.h's 22 before its first 3D write.
    DEFAULT OFF and not yet run on silicon: unarmed, baseline() returns at its
    first test - no register read, no write, nothing logged - and the HAL's
    traffic is the proven driver's (the native model pins it write for write;
    the true-source run below shows it)."""
    # the switch: bit 1 of the ONE boot-time word the miniport reports whole
    assert 'x->d3dsafe = VcrDiagGet(L"D3DSafe", 0);' in MPC
    assert "v->d3dsafe = x->d3dsafe;" in MPC
    mp = "".join(ccode(p.read_text(encoding="latin-1"))
                 for p in sorted((KMD / "miniport").glob("*.[ch]")))
    assert "VCR_D3DSAFE_BASELINE" not in mp            # the display alone acts on bit 1
    assert re.search(r"#define VCR_D3DSAFE_BASELINE\s+0x2u\b", IOH)
    bits = [int(v, 16) for v in re.findall(r"#define VCR_D3DSAFE_\w+\s+(0x[0-9a-fA-F]+)u?\b", IOH)]
    assert len(bits) >= 2 and len(bits) == len(set(bits)), "two D3DSafe switches share a bit"
    assert all(b and b & (b - 1) == 0 for b in bits), "a D3DSafe switch is one bit"
    # the allocation table: bit 1 is taken and IMPLEMENTED (no longer one of
    # G01's reservations); 514 what 16 (VCR_DDE_G03_RESIDUE) is G03's
    assert re.search(r"bit 1\s+VCR_D3DSAFE_BASELINE - ", IOH)
    assert re.search(r"#define VCR_D3DSAFE_IMPLEMENTED\s+\(VCR_D3DSAFE_FIFO \| VCR_D3DSAFE_BASELINE \|"
                     r"\s*\\\s*VCR_D3DSAFE_FLIPWAIT\)", IOH)
    assert "VCR_D3DSAFE_BASELINE" not in re.search(r"#define VCR_D3DSAFE_RESERVED[^\n]*\n[^\n]*", IOH).group(0)
    assert re.search(r"#define VCR_DDE_G03_RESIDUE\s+16u", IOH)
    # no flag of its own: VCR_INFO_F_D3DBASE was the design's, the word replaced it
    for src in (IOH, MPC, E2D, D3D, E3D):
        assert "D3DBASE" not in ccode(src)
    # the display arms it - cleared first, so a failed IOCTL leaves it off; VSA-100 only
    init = ccode(defn(E2D, "void VcrDd2dInit("))
    arm = "pd->d3d_base = pd->napalm && (safe & VCR_D3DSAFE_BASELINE) ? 1 : 0;"
    assert init.index("pd->d3d_base = 0;") < init.index("IOCTL_VCR_INFO") < \
        init.index("safe = VCR_INFO_HAS(info, d3dsafe) ? info.d3dsafe : 0;") < init.index(arm)
    sets = sorted((p.name, m.group(0)) for p in DISPLAY
                  for m in re.finditer(r"\bd3d_base\s*=[^=][^;]*;", ccode(p.read_text(encoding="latin-1"))))
    assert sets == sorted([("vcrdd_2d.c", "d3d_base = 0;"), ("vcrdd_2d.c", arm[4:])]), sets
    # ... and says so in the shared "armed" line (514 what 1), whichever bits are on
    assert r'"armed: Diag\\D3DSafe %x (stale command FIFO guard %s, D3D baseline %s), "' in init
    assert 'pd->d3d_base ? "ON" : "off"' in init
    # appended LAST to the PDEV: no older field moves
    pdev = ccode(DDH[DDH.index("typedef struct VCR_PDEV {"):DDH.index("} VCR_PDEV;")])
    # d3d_base, then the flip wait's two fields and tiled targets' switch
    # (2026-12-06), then the profile counters' switch and counters (D3DFeat
    # bit 1, 2026-12-07), then the vertex transport's bits, FIFO credit and
    # written-words count (D3DFastSetup, G48/G58, 2026-12-07), then the
    # Direct3D command FIFO's state (D3DCmdFifo, G47, 2026-12-22), each
    # appended LAST in turn
    assert [ln.split() for ln in pdev.splitlines() if ln.strip().endswith(";")][-10:] == \
        [["ULONG", "d3d_base;"], ["ULONG", "flip_wait;"], ["vcr_flip_rtwait", "rtwait;"],
         ["ULONG", "trt;"], ["ULONG", "prof_on;"], ["vcr_prof", "prof;"],
         ["ULONG", "d3d_fast;"], ["vcr_credit", "cr;"], ["ULONG", "vtx_sent;"],
         ["vcr_cf", "cf;"]]
    fns = c_functions(D3D)
    # once per CALL: the walk is cleared at every DP2 and Clear2, and a context's
    # counters at its ContextCreate; only baseline() writes `based` and them
    walk = ccode(D3D[D3D.index("typedef struct dp2walk {"):D3D.index("} dp2walk;")])
    assert re.search(r"\bint\s+based;", walk)
    for entry in ("D3d_DrawPrimitives2", "D3d_Clear2"):
        e = fns[entry]
        assert e.index("memset(&w, 0, sizeof w);") < e.index("w.c = c;") < e.index("w.drawable =")
    assert "memset(&g_ctx[i], 0, sizeof g_ctx[i]);" in fns["D3d_ContextCreate"]
    assert re.search(r"ULONG\s+baselines, residue_read;", ccode(D3D))
    for name in ("based", "baselines", "residue_read"):
        writers = sorted(f for f, b in fns.items() if re.search(rf"(->|\.){name}\s*(=[^=]|\+\+)", b))
        assert writers == ["baseline"], (name, writers)
    # baseline(): the off test FIRST - unarmed, or already done in this call - with
    # nothing before it but declarations: no read, no write, no call
    bl = fns["baseline"]
    off = re.search(r"\n    if \(([^\n]*)\)\n        return TRUE;", bl)
    assert off and {t.strip() for t in off.group(1).split("||")} == {"!c->pd->d3d_base", "w->based"}
    assert "(" not in bl[bl.index("{") + 1:off.start()]
    # one attempt per call (based set BEFORE the write), the residue read once per
    # context and BEFORE the writes, a failure is FALSE, the count after success
    in_order(bl[off.end():], r"w->based = 1;", r"if \(!c->residue_read\) \{",
             r"c->residue_read = 1;", r"if \(VcrDd3dResidue\(c->pd, v\)\)",
             r"if \(!VcrDd3dBaseline\(c->pd\)\)\s+return FALSE;", r"c->baselines\+\+;")
    assert bl.count("return FALSE;") == 1
    # the residue is log-only: one WARN, 514 what 16, judged on the values the HAL never leaves
    assert "found = vcr_3d_residue_found(v[0], v[1], v[2], v[4], v[5]);" in bl
    assert re.search(r"if \(found\)\s+VcrDd\(VCR_LV_WARN, VCR_EV_DD_ENGINE, VCR_DDE_G03_RESIDUE, found,", bl)
    # where: prepare() - after the drawable test, before the G01 re-send, the texture
    # flush, the target and the state - and clear_rects(), before its target
    pr = fns["prepare"]
    in_order(pr, r"if \(!w->drawable\)\s+return FALSE;", r"if \(!baseline\(w\)\)\s+return FALSE;",
             r"g_vcr_eng_resets != c->eng_resets_seen", r"flush_written\(c, c->tex_surf0\);",
             r"VcrDd3dTarget\(c->pd, &c->target\)", r"VcrDd3dState\(c->pd, &c->regs\)")
    cr = fns["clear_rects"]
    in_order(cr, r"if \(!w->drawable \|\| !what\)\s+return;",
             r"if \(baseline\(w\) &&\s+VcrDd3dTarget\(c->pd, &c->target\) &&\s+VcrDd3dClear\(")
    assert {f: calls(b, "baseline") for f, b in fns.items()
            if f != "baseline" and calls(b, "baseline")} == {"prepare": 1, "clear_rects": 1}
    # ... and those two cover every 3D write the HAL makes: each writer is reached only
    # through them, the texture flush only from inside prepare(), a triangle only after it
    reach = sorted(f for f, b in fns.items() if any(calls(b, w) for w in HAL_WRITERS))
    assert reach == ["clear_rects", "flush_written", "imm_tri", "prepare", "strip_a",
                     "strip_a_end", "strip_b", "strip_b_end", "tri"], reach
    # G49 part A (bit 2): its vertices only after prepare() succeeded, and the
    # fan bit put back only for a primitive whose vertices went - so after it
    sa, se = fns["strip_a"], fns["strip_a_end"]
    assert calls(sa, "prepare") == 1 and "if (!prepare(w)) {" in sa
    assert sa.index("cp->live = 0;") < sa.index("if (!prepare(w)) {") < sa.index("cp->live = 1;")
    assert sa.index("cp->live = 1;") < min(sa.index("VcrDd3dStripStart("), sa.index("VcrDd3dStripNext("))
    assert not calls(sa, "VcrDd3dSetupMode") and not calls(se, "prepare")
    assert se.index("if (!cp->live)\n        return;") < se.index("VcrDd3dSetupMode(")
    assert sorted(f for f, b in fns.items() if re.search(r"cp->live = 1;", b)) == ["strip_a", "strip_b"]
    assert {f: calls(b, "strip_a_end") for f, b in fns.items()
            if f != "strip_a_end" and calls(b, "strip_a_end")} == {"walk": 4} == \
        {f: calls(b, "strip_a") for f, b in fns.items() if f != "strip_a" and calls(b, "strip_a")}
    # G49 part B (bit 3) the same way: prepare() once, at the first triangle in
    # range, before any vertex; the fan bit put back only for a list it took
    sb, sbe = fns["strip_b"], fns["strip_b_end"]
    assert calls(sb, "prepare") == 1 and "if (!prepare(w)) {" in sb
    assert sb.index("cp->live = 0;") < sb.index("if (!prepare(w)) {") < sb.index("cp->live = 1;")
    assert sb.index("cp->live = 1;") < min(sb.index("VcrDd3dStripStart("), sb.index("VcrDd3dStripNext("))
    assert not calls(sb, "VcrDd3dSetupMode") and not calls(sbe, "prepare")
    assert sbe.index("if (!cp->live)\n        return;") < sbe.index("VcrDd3dSetupMode(")
    assert {f: calls(b, "strip_b_end") for f, b in fns.items()
            if f != "strip_b_end" and calls(b, "strip_b_end")} == {"walk": 2} == \
        {f: calls(b, "strip_b") for f, b in fns.items() if f != "strip_b" and calls(b, "strip_b")}
    assert [f for f, b in fns.items() if f != "flush_written" and calls(b, "flush_written")] == \
        ["prepare"]
    assert "|| !prepare(w))\n        return;" in fns["tri"]
    # (imm_tri returns before the triangle when prepare() fails - since
    # 2026-12-07 it reads the written-words count between the two)
    assert "if (!prepare(w))\n        return v2;" in fns["imm_tri"]
    for f in ("tri", "imm_tri"):
        assert fns[f].index("prepare(w)") < fns[f].index("VcrDd3dTriangle(")
    # nothing else in the display driver calls a HAL writer, the baseline or the read
    for p in DISPLAY:
        if p.suffix != ".c" or p.name in ("vcrdd_d3d.c", "vcrdd_3d.c"):
            continue                                    # (the headers declare them)
        c = ccode(p.read_text(encoding="latin-1"))
        for w in HAL_WRITERS + ("VcrDd3dBaseline", "VcrDd3dResidue"):
            assert not calls(c, w), (p.name, w)
    assert [f for f, b in fns.items() if calls(b, "VcrDd3dBaseline") or calls(b, "VcrDd3dResidue")] \
        == ["baseline"]
    # the writer: the sequence for THIS chip, at most 8 PCI FIFO entries asked for at
    # once (Reset3D's proven chunking), into chip 0's 3D window; nothing on a Voodoo3
    vb = ccode(defn(E3D, "BOOL VcrDd3dBaseline("))
    assert "vcr_regw w[VCR_3D_BASE_MAX];" in vb
    assert "ULONG n = vcr_3d_d3d_baseline_seq(pd->napalm, w), i;" in vb
    # (the room check is VcrDd3dRoom since 2026-12-07 - the 3D emitters' entry,
    # VcrDdRoom's loop with D3DFastSetup bit 1 clear; each chunk asks for
    # exactly the writes it makes, so under the credit it is one take)
    assert vb.index("if (!n)\n        return TRUE;") < vb.index("VcrDd3dRoom(")
    assert "if ((i & 7) == 0 && !VcrDd3dRoom(pd, n - i < 8 ? n - i : 8))\n            return FALSE;" in vb
    assert vb.index("w3(pd, w[i].off, w[i].val);") < vb.index("pd->g2d_busy = 1;")
    assert "*(volatile ULONG *)(pd->pjRegs + V3D_BASE + off) = v;" in defn(E3D, "static void w3(")
    assert "return *(volatile ULONG *)(pd->pjRegs + V3D_BASE + off);" in defn(E3D, "static ULONG r3(")
    # the residue read: refuses a given-up engine, syncs, refuses a sync that failed or
    # that the G01 guard cured with a reset - then six reads, and it writes nothing
    rs = ccode(defn(E3D, "BOOL VcrDd3dResidue("))
    order = [rs.index(s) for s in ("ULONG resets = g_vcr_eng_resets;",
                                   "if (!pd->g2d_ok)\n        return FALSE;", "VcrDd2dSync(pd);",
                                   "if (!pd->g2d_ok || g_vcr_eng_resets != resets)\n        return FALSE;",
                                   "v[0] = r3(pd, V3D_RENDERMODE);")]
    assert order == sorted(order)
    assert re.findall(r"v\[(\d)\] = r3\(pd, (V3D_\w+)\);", rs) == [
        ("0", "V3D_RENDERMODE"), ("1", "V3D_FBZMODE"), ("2", "V3D_STENCILMODE"),
        ("3", "V3D_STENCILOP"), ("4", "V3D_CLIPLEFTRIGHT1"), ("5", "V3D_CLIPBOTTOMTOP1")]
    assert not calls(rs, "w3") and not calls(rs, "VcrDdRoom")


def test_only_the_two_vcr_3dseq_sequences_write_what_the_baseline_owns():
    """Design 4.2's grep, and the G51 hand-over: chipMask, sliCtrl,
    combineMode, aaCtrl and the chroma ranges (and the TMU0|TMU1 chip field)
    are written by vcr_3dseq.h's two sequences - the Glide release reset and
    the Direct3D baseline - and by nothing else in the display driver.
    chipMask = ALL and sliCtrl = 0 are right only while Direct3D draws on
    chip 0 alone: G51 (Direct3D SLI) must REPLACE baseline writes 1-2, and
    this is where it finds every writer. Clip rectangle 1 is written by the
    baseline alone and READ by the residue read alone."""
    for p in DISPLAY:
        c = ccode(p.read_text(encoding="latin-1"))
        for name in BASELINE_ONLY:
            assert not re.search(rf"\b{name}\b", c), (p.name, name)
        for name in CLIP1:
            n = len(re.findall(rf"\b{name}\b", c))
            assert n == (1 if p.name == "vcrdd_3d.c" else 0), (p.name, name, n)
    rs = ccode(defn(E3D, "BOOL VcrDd3dResidue("))
    for name in CLIP1:
        assert f"r3(pd, {name})" in rs
    # in vcr_3dseq.h: inside the two sequences and nowhere else (their #defines aside)
    seq = ccode(SEQ)
    reset = defn(seq, "static __inline unsigned vcr_3d_glide_reset_seq(")
    base = defn(seq, "static __inline unsigned vcr_3d_d3d_baseline_seq(")
    rest = re.sub(r"^#define[^\n]*", "", seq.replace(reset, "").replace(base, ""), flags=re.M)
    for name in BASELINE_ONLY + CLIP1:
        assert not re.search(rf"\b{name}\b", rest), name
    for name in ("V3D_CHIPMASK", "V3D_SLICTRL", "V3D_COMBINEMODE", "V3D_AACTRL"):
        assert name in reset and name in base, name
    for name in ("V3D_TMU01", "V3D_CHROMARANGE") + CLIP1:
        assert name in base, name
    # sliCtrl is only ever written 0 there: SLI stays the miniport's (G51 changes that)
    assert re.findall(r"V3D_SLICTRL;\s+w\[n\+\+\]\.val = (\w+);", seq) == ["0", "0"]
    # each sequence has one caller in the display driver
    disp = {p.name: ccode(p.read_text(encoding="latin-1")) for p in DISPLAY}
    for fn, where in (("vcr_3d_d3d_baseline_seq", "vcrdd_3d.c"),
                      ("vcr_3d_glide_reset_seq", "vcrdd_2d.c")):
        assert {k: calls(v, fn) for k, v in disp.items() if calls(v, fn)} == {where: 1}, fn
    # and chip 0's 3D window is written only through w3() and the release reset's
    # one loop: a direct write of a baseline register cannot hide behind V3D_BASE
    used = {k: len(re.findall(r"\bV3D_BASE\b", v)) for k, v in disp.items()}
    assert {k: n for k, n in used.items() if n} == {"vcrdd_3d.c": 2, "vcrdd_2d.c": 1}, used
    assert "wr(pd, V3D_BASE + w[i].off, w[i].val);" in ccode(defn(E2D, "ULONG VcrDdGlideReset3d("))


def test_the_hal_never_leaves_what_the_residue_read_flags():
    """The residue read (log-only, 514 what 16) flags renderMode bit 21/25,
    fbzMode bits 1/2/12, a stencil enable or write mask and clip rectangle 1:
    state the HAL never leaves, so another Direct3D context never trips it.
    It is also why the baseline need not write fbzMode or renderMode: the HAL
    writes both WHOLE (state, target) before it draws, and never with those
    bits - compute_regs never sets the chroma key or stipple (design 4.2)."""
    cr = ccode(defn(D3D, "static void compute_regs("))
    st = re.findall(r"r->fbzMode\s*(\|?=)\s*([^;]*);", cr)
    assert st and st[0] == ("=", "FZ_RECTCLIP | FZ_RGBWRITE"), st     # written whole first
    for op, rhs in st:
        assert not re.search(r"FZ_CHROMAKEY|FZ_STIPPLE|<<|\b0x|\b\d+u?\b", rhs), rhs
    assert "w3(pd, V3D_FBZMODE, r->fbzMode);" in ccode(defn(E3D, "BOOL VcrDd3dState("))
    clr = ccode(defn(E3D, "BOOL VcrDd3dClear("))
    assert "mode = FZ_RECTCLIP" in clr and not re.search(r"FZ_CHROMAKEY|FZ_STIPPLE", clr)
    # the bits the read judges belong to vcr_3dseq.h's rule, not to anything the HAL writes
    for p in DISPLAY:
        c = ccode(p.read_text(encoding="latin-1"))
        for name in ("FZ_CHROMAKEY", "FZ_STIPPLE", "FZ_STIPPLEPATTERN", "RM_GUARDBAND",
                     "RM_DITHER_ROTATION", "STM_ENABLE", "STM_WMASK"):
            assert not re.search(rf"\b{name}\b", c), (p.name, name)
    # renderMode: the target writes vcr_rt_rendermode's value whole, depth and RGBA only
    assert "w[n].off = V3D_RENDERMODE;  w[n++].val = vcr_rt_rendermode(fmt);" in SEQ
    rm = ccode(defn(RT, "static __inline unsigned vcr_rt_rendermode("))
    assert "return (fmt == VCR_RT_32 ? RM_32BPP : RM_16BPP) | RM_RGBA_WRITE;" in rm
    # the rule itself, the four classes and their bits
    rf = ccode(defn(SEQ, "static __inline unsigned vcr_3d_residue_found("))
    for cond, flag in (("stencilmode & (STM_ENABLE | STM_WMASK)", "VCR_3D_RES_STENCIL"),
                       ("clip_lr1 || clip_bt1", "VCR_3D_RES_CLIP1"),
                       ("rendermode & (RM_GUARDBAND | RM_DITHER_ROTATION)", "VCR_3D_RES_RENDER"),
                       ("fbzmode & (FZ_CHROMAKEY | FZ_STIPPLE | FZ_STIPPLEPATTERN)", "VCR_3D_RES_FBZ")):
        assert f"if ({cond})\n        f |= {flag};" in rf, flag


def test_the_baseline_events_are_allocated_and_fit_the_ring():
    """514 is the display DLL's engine event, one id by 'what' (vcr_ioctl.h's
    table): what 1 is the shared "armed" line - it now names the baseline as
    well as the FIFO guard - and what 7 the residue read. Every what the
    display logs is documented in vcr_events.h and below the table's next
    free. A ring message keeps 95 characters (VCR_LOG_MSG_LEN 96): the armed
    line, rendered here from the source's own format, must fit whole."""
    ev = (KMD / "include" / "vcr_events.h").read_text()
    e514 = re.search(r'VCR_EVENT\(VCR_EV_DD_ENGINE,\s*514,\s*"([^"]*)"\)', ev).group(1)
    dde = {n: int(v) for n, v in re.findall(r"#define (VCR_DDE_\w+)\s+(\d+)u\b", IOH)}
    used = set()
    for p in DISPLAY:
        used |= {dde[n] for n in re.findall(r"VCR_EV_DD_ENGINE,\s*(VCR_DDE_\w+),",
                                            ccode(p.read_text(encoding="latin-1")))}
    nxt = int(re.search(r"next free what (\d+)", IOH).group(1))
    assert 16 in used and max(used) < nxt, (used, nxt)
    for what in used:
        assert re.search(rf"(\(|; ){what} ", e514), what
    assert "16 the D3D baseline's residue read" in e514
    assert "bit 1 D3D baseline" in e514
    log_h = (KMD / "include" / "vcr_log.h").read_text()
    width = int(re.search(r"#define VCR_LOG_MSG_LEN\s+(\d+)", log_h).group(1)) - 1
    init = defn(E2D, "void VcrDd2dInit(")
    lit = r'"(?:[^"\\]|\\.)*"'
    block = re.search(r"VCR_EV_DD_ENGINE, VCR_DDE_ARMED, safe, feat,\s*safe & ~VCR_D3DSAFE_IMPLEMENTED,"
                      r"\s*(?:/\*.*?\*/\s*)?((?:" + lit + r"\s*)+),", init, re.S)
    assert block, "the armed line's format"
    fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', block.group(1))).replace("\\\\", "\\")
    assert fmt.count("%") == 4
    for safe in (0x1, 0x2, 0x3):
        for base in ("ON", "off"):
            text = fmt % (safe, "ON" if safe & 1 else "off", base, 0)
            assert len(text) <= width, text
            assert text.endswith("Diag\\D3DFeat 0"), text


# ---- G03, the true source run on the host ---------------------------------------------------

G03_HARNESS = r'''
/* G03, the Direct3D baseline, from its TRUE source - vcrdd_3d.c's
 * VcrDd3dBaseline and VcrDd3dResidue, vcrdd_d3d.c's baseline(), prepare(),
 * clear_rects() and ctx_free() and the structs they use, pasted in below by
 * the test. Faked: chip 0's 3D registers (w3/r3), the PCI FIFO (VcrDdRoom),
 * the 2D sync, the HAL's own target/state/clear writers and the log - which
 * formats with the driver's own vcr_vsnprintf, into a ring-sized buffer. */
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include "vcr_fmt.c"
#include "vcr_log.h"
#include "vcr_events.h"
#include "vcr_3dseq.h"

typedef unsigned int ULONG;
typedef unsigned int DWORD;
typedef unsigned char UCHAR;
typedef int BOOL;
typedef void *PVOID;
typedef void *PDD_SURFACE_LOCAL;
typedef void *PDD_DIRECTDRAW_LOCAL;
typedef struct { int left, top, right, bottom; } RECTL;
#define TRUE 1
#define FALSE 0
#define D3DCLEAR_TARGET 0x1u
#define D3DCLEAR_ZBUFFER 0x2u
#define D3DCLEAR_STENCIL 0x4u
#define D3DTSS_TEXCOORDINDEX 11
/*@CONSTS@*/

typedef struct VCR_PDEV {
    ULONG napalm, d3d_base, g2d_ok, g2d_busy, flip_wait, trt, prof_on;
    struct { unsigned long tris; } prof;    /* D3DFeat bit 1 (2026-12-07): tri() counts */
} VCR_PDEV;
/*@TYPES@*/

ULONG g_vcr_eng_resets;
static ULONG g_tex_writes;
static vcr_d3dctx g_ctx[MAX_CTX];

/* the trace: every register access and transport call, in order */
enum { T_W = 1, T_R, T_ROOM, T_SYNC, T_TARGET, T_STATE, T_CLEAR, T_FLUSH, T_FLIPWAIT };
typedef struct { int k; ULONG off, val; } tr_ent;
static tr_ent tr[256];
static int ntr;
static void tr_add(int k, ULONG off, ULONG val)
{ if (ntr < 256) { tr[ntr].k = k; tr[ntr].off = off; tr[ntr].val = val; } ntr++; }
static int count(int k) { int i, n = 0; for (i = 0; i < ntr && i < 256; i++) n += tr[i].k == k; return n; }

/* chip 0's six readable registers, as the last writer left them */
static ULONG reg_rm, reg_fbz, reg_stm, reg_sto, reg_lr1, reg_bt1;
static void w3(VCR_PDEV *pd, ULONG off, ULONG v) { (void)pd; tr_add(T_W, off, v); }
static ULONG r3(VCR_PDEV *pd, ULONG off)
{ (void)pd; tr_add(T_R, off, 0);
  switch (off) {
  case V3D_RENDERMODE: return reg_rm;
  case V3D_FBZMODE: return reg_fbz;
  case V3D_STENCILMODE: return reg_stm;
  case V3D_STENCILOP: return reg_sto;
  case V3D_CLIPLEFTRIGHT1: return reg_lr1;
  case V3D_CLIPBOTTOMTOP1: return reg_bt1; }
  return 0xdeadbeefu; }

/* the PCI FIFO: every request traced; the room_fail_at-th one gives up -
 * acceleration off, as give_up() does without the G01 guard. The 3D
 * emitters' entry, VcrDd3dRoom (2026-12-07, D3DFastSetup/G48: VcrDdRoom's
 * loop with bit 1 clear, which is what this harness measures) */
static int room_calls, room_fail_at;
static BOOL VcrDd3dRoom(VCR_PDEV *pd, ULONG n)
{ tr_add(T_ROOM, n, 0);
  if (!pd->g2d_ok) return FALSE;
  if (++room_calls == room_fail_at) { pd->g2d_ok = 0; return FALSE; }
  return TRUE; }
/* the 2D sync: gives up (acceleration off), or the G01 guard cures it with a reset */
static int sync_fails, sync_resets;
static void VcrDd2dSync(VCR_PDEV *pd)
{ tr_add(T_SYNC, 0, 0);
  if (!pd->g2d_busy) return;
  if (sync_fails) pd->g2d_ok = 0;
  if (sync_resets) g_vcr_eng_resets++;
  pd->g2d_busy = 0; }
/* the HAL's own writers: one trace entry each, nothing on a given-up engine */
static BOOL VcrDd3dTarget(VCR_PDEV *pd, const vcr3d_target *t)
{ (void)t; if (!pd->g2d_ok) return FALSE; tr_add(T_TARGET, 0, 0); return TRUE; }
static BOOL VcrDd3dState(VCR_PDEV *pd, const vcr3d_regs *r)
{ (void)r; if (!pd->g2d_ok) return FALSE; tr_add(T_STATE, 0, 0); return TRUE; }
static BOOL VcrDd3dClear(VCR_PDEV *pd, const vcr3d_target *t, ULONG what, ULONG argb, ULONG zbits,
                         const RECTL *r, ULONG n)
{ (void)t; (void)argb; (void)zbits; (void)r; (void)n;
  if (!pd->g2d_ok) return FALSE; tr_add(T_CLEAR, what, 0); return TRUE; }
static void flush_written(vcr_d3dctx *c, PDD_SURFACE_LOCAL s) { (void)c; if (s) tr_add(T_FLUSH, 0, 0); }
/* Diag\\D3DFeat bit 0 (2026-12-06): tiled targets' DRAW use - unarmed, nothing */
static void trt_check(dp2walk *w) { (void)w; }
static void VcrDdTrtCtxGone(VCR_PDEV *pd, ULONG ctx) { (void)pd; (void)ctx; }
/* Diag\\D3DFeat bit 1 (2026-12-07): the profile report at a context's end - unarmed, nothing */
static void VcrDdProfLog(VCR_PDEV *pd, const char *at) { (void)pd; (void)at; }
/* Diag\\D3DFastSetup (2026-12-07, G48/G58): the context's FIFO/payload lines
 * (unarmed: nothing) and the vertex plan (unarmed: compute_regs' bits as they
 * are) - this harness measures the unarmed driver and the G03 writes */
static void fast_log(vcr_d3dctx *c) { (void)c; }
static void vtx_plan(dp2walk *w) { (void)w; }
/* Diag\\D3DSafe bit 4 (2026-12-06): the flip wait, traced where it is asked */
static void VcrDdFlipWaitTarget(VCR_PDEV *pd, ULONG off) { (void)pd; tr_add(T_FLIPWAIT, off, 0); }
static void compute_regs(vcr_d3dctx *c) { c->dirty = 0; }
static void VcrDd3dTexScale(vcr3d_draw *d, ULONG w, ULONG h) { (void)d; (void)w; (void)h; }
static void VcrDd3dTexScale1(vcr3d_draw *d, ULONG w, ULONG h) { (void)d; (void)w; (void)h; }
static void EngFreeMem(PVOID p) { (void)p; }

/* the log: every entry kept - as the ring keeps it (msg), and whole (full) */
typedef struct { ULONG lv, code, a, b, c, d; char msg[VCR_LOG_MSG_LEN]; char full[512]; } log_ent;
static log_ent lg[8];
static int nlogs;
static void VcrDd(ULONG lv, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...)
{ va_list ap; log_ent *e = &lg[nlogs < 8 ? nlogs : 7];
  e->lv = lv; e->code = code; e->a = a; e->b = b; e->c = c; e->d = d;
  va_start(ap, fmt); vcr_vsnprintf(e->msg, sizeof e->msg, fmt, ap); va_end(ap);
  va_start(ap, fmt); vcr_vsnprintf(e->full, sizeof e->full, fmt, ap); va_end(ap);
  nlogs++; }

/*@FUNCS@*/

static int fails;
#define CHECK(c) do { if (!(c)) { printf("  FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
static VCR_PDEV P;
static vcr_d3dctx *C;
static dp2walk W;
static vcr_regw want[VCR_3D_BASE_MAX + 2];
static ULONG nwant;
static const RECTL R8 = { 0, 0, 8, 8 };

static void new_call(void)              /* what DP2 and Clear2 do at entry */
{ memset(&W, 0, sizeof W); W.c = C; W.drawable = 1; }
static void world(ULONG napalm, ULONG armed, int ctx)
{ memset(&P, 0, sizeof P); P.napalm = napalm; P.d3d_base = armed; P.g2d_ok = 1; P.g2d_busy = 1;
  memset(g_ctx, 0, sizeof g_ctx); C = &g_ctx[ctx]; C->pd = &P; C->dirty = 1;
  g_vcr_eng_resets = 0; g_tex_writes = 0; ntr = 0; nlogs = 0; room_calls = room_fail_at = 0;
  sync_fails = sync_resets = 0; reg_rm = reg_fbz = reg_stm = reg_sto = reg_lr1 = reg_bt1 = 0;
  new_call(); }
static void glide_left(void)            /* a Glide session's residue (design 4.4's stencil class) */
{ reg_rm = 0x003e0002u; reg_fbz = 0x00020733u; reg_stm = 0x01ffff00u; reg_sto = 0x00000222u;
  reg_lr1 = 0x80000280u; reg_bt1 = 0x000001e0u; }
/* the baseline in the trace from i: room for 8, 8, 6 - never more than 8 at
 * once - and vcr_3dseq.h's 22 writes in order. The index after it, or -1 */
static int baseline_at(int i)
{ ULONG k;
  for (k = 0; k < nwant; k++) {
    if ((k & 7) == 0) {
      ULONG ask = nwant - k < 8 ? nwant - k : 8;
      if (i >= ntr || tr[i].k != T_ROOM || tr[i].off != ask) return -1;
      i++;
    }
    if (i >= ntr || tr[i].k != T_W || tr[i].off != want[k].off || tr[i].val != want[k].val) return -1;
    i++;
  }
  return i; }

int main(void)
{
    int i, n0;
    char old[256];
    nwant = vcr_3d_d3d_baseline_seq(1, want);
    CHECK(nwant == VCR_3D_BASE_MAX && want[0].off == V3D_CHIPMASK);

    /* 1. OFF MEANS OFF (the default), on a VSA-100 with every residue there
     * is: the proven driver's traffic - target and state, a clear's target
     * and clear - and not one sync, register read, write or room request
     * more; nothing logged, nothing counted */
    world(1, 0, 2); glide_left();
    CHECK(prepare(&W) == TRUE);
    CHECK(ntr == 2 && tr[0].k == T_TARGET && tr[1].k == T_STATE);
    CHECK(prepare(&W) == TRUE && ntr == 2);
    clear_rects(&W, D3DCLEAR_TARGET, 0x000040u, 0, &R8, 1);
    CHECK(ntr == 4 && tr[2].k == T_TARGET && tr[3].k == T_CLEAR);
    new_call();
    CHECK(prepare(&W) == TRUE && ntr == 6 && tr[4].k == T_TARGET && tr[5].k == T_STATE);
    CHECK(count(T_SYNC) == 0 && count(T_R) == 0 && count(T_W) == 0 && count(T_ROOM) == 0);
    CHECK(nlogs == 0 && C->baselines == 0 && C->residue_read == 0 && W.based == 0);
    /* ... and its context-gone line is the one it always was, byte for byte */
    C->dp2s = 5; C->tris = 7; C->clears = 1; C->unparsed = 0; C->tex_flushes = 3;
    ctx_free(C);
    vcr_snprintf(old, sizeof old, "context %u gone: %u DrawPrimitives2, %u triangles, %u clears, "
                 "%u unparsed, %u texture flushes", 3u, 5u, 7u, 1u, 0u, 3u);
    CHECK(nlogs == 1 && strcmp(lg[0].msg, old) == 0);
    printf("UNARMED_GONE %s\n", lg[0].msg);

    /* 2. a Banshee/Voodoo3: an empty sequence - no room asked, nothing written,
     * nothing queued (and vcrdd_2d.c never arms it there) */
    world(0, 1, 0); P.g2d_busy = 0;
    CHECK(VcrDd3dBaseline(&P) == TRUE && ntr == 0 && P.g2d_busy == 0);

    /* 3. ARMED, a context's first call, a Glide session's residue on chip 0:
     * the sync, the six reads, THEN the 22 writes in three chunks, THEN the
     * HAL's own target and state - and one WARN naming what was found, its
     * text whole in the ring */
    world(1, 1, MAX_CTX - 1); glide_left();
    CHECK(prepare(&W) == TRUE);
    CHECK(ntr >= 7 && tr[0].k == T_SYNC && tr[1].k == T_R && tr[6].k == T_R);
    CHECK(tr[1].off == V3D_RENDERMODE && tr[2].off == V3D_FBZMODE && tr[3].off == V3D_STENCILMODE &&
          tr[4].off == V3D_STENCILOP && tr[5].off == V3D_CLIPLEFTRIGHT1 && tr[6].off == V3D_CLIPBOTTOMTOP1);
    i = baseline_at(7);
    CHECK(i == 7 + 3 + VCR_3D_BASE_MAX);
    CHECK(i > 0 && ntr == i + 2 && tr[i].k == T_TARGET && tr[i + 1].k == T_STATE);
    CHECK(P.g2d_busy == 1);                         /* the sync emptied it; the writes queued */
    CHECK(C->baselines == 1 && C->residue_read == 1 && W.based == 1);
    CHECK(nlogs == 1 && lg[0].lv == VCR_LV_WARN && lg[0].code == VCR_EV_DD_ENGINE && lg[0].a == VCR_DDE_G03_RESIDUE);
    CHECK(lg[0].b == (VCR_3D_RES_STENCIL | VCR_3D_RES_CLIP1 | VCR_3D_RES_RENDER | VCR_3D_RES_FBZ));
    CHECK(lg[0].c == MAX_CTX && lg[0].d == 0x01ffff00u);
    CHECK(strcmp(lg[0].msg, lg[0].full) == 0);
    printf("RESIDUE %s\n", lg[0].msg);
    /* the rest of the SAME call: no second baseline and no second read - a
     * prepared triangle writes nothing, a clear and the triangle after it
     * only what they always wrote */
    n0 = ntr;
    CHECK(prepare(&W) == TRUE && ntr == n0);
    clear_rects(&W, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER, 0, 0, &R8, 1);
    CHECK(ntr == n0 + 2 && tr[n0].k == T_TARGET && tr[n0 + 1].k == T_CLEAR &&
          tr[n0 + 1].off == (VCR3D_CLEAR_COLOR | VCR3D_CLEAR_Z));
    CHECK(prepare(&W) == TRUE && ntr == n0 + 4 && tr[n0 + 2].k == T_TARGET && tr[n0 + 3].k == T_STATE);
    CHECK(C->baselines == 1 && nlogs == 1 && count(T_SYNC) == 1 && count(T_R) == 6);

    /* 4. the NEXT call: the baseline again - what ran between two calls may
     * have rewritten it - but the residue is read once per context */
    new_call(); ntr = 0;
    CHECK(prepare(&W) == TRUE);
    i = baseline_at(0);
    CHECK(i == 3 + VCR_3D_BASE_MAX && ntr == i + 2 && tr[i].k == T_TARGET && tr[i + 1].k == T_STATE);
    CHECK(count(T_SYNC) == 0 && count(T_R) == 0 && nlogs == 1 && C->baselines == 2);

    /* 5. a Clear2 that draws: the baseline before its target. A call whose
     * clear draws nothing (stencil only) or that cannot draw writes nothing -
     * not even the baseline */
    new_call(); ntr = 0;
    clear_rects(&W, D3DCLEAR_TARGET, 0, 0, &R8, 1);
    i = baseline_at(0);
    CHECK(i == 3 + VCR_3D_BASE_MAX && ntr == i + 2 && tr[i].k == T_TARGET && tr[i + 1].k == T_CLEAR);
    CHECK(C->baselines == 3);
    new_call(); ntr = 0;
    clear_rects(&W, D3DCLEAR_STENCIL, 0, 0, &R8, 1);
    CHECK(ntr == 0 && W.based == 0 && C->baselines == 3);
    new_call(); W.drawable = 0; ntr = 0;
    CHECK(prepare(&W) == FALSE);
    clear_rects(&W, D3DCLEAR_TARGET, 0, 0, &R8, 1);
    CHECK(ntr == 0 && W.based == 0 && C->baselines == 3);

    /* 6. the context-gone line, armed: the baseline count right after the
     * triangles - what a host script parses there is unchanged - and the
     * count is whole in the ring even at the largest numbers. (The ring keeps
     * 95 characters: armed, the tail - texture flushes, then unparsed and
     * clears as the counts grow - falls off it, as real runs' already did) */
    C->dp2s = 5; C->tris = 7; C->clears = 1; C->unparsed = 0; C->tex_flushes = 3; C->baselines = 4;
    nlogs = 0; ctx_free(C);
    CHECK(nlogs == 1 && strcmp(lg[0].full, "context 32 gone: 5 DrawPrimitives2, 7 triangles, "
                                          "4 baselines, 1 clears, 0 unparsed, 3 texture flushes") == 0);
    CHECK(strncmp(lg[0].msg, lg[0].full, strlen(lg[0].msg)) == 0);
    CHECK(strstr(lg[0].msg, "gone: 5 DrawPrimitives2, 7 triangles, 4 baselines, ") != NULL);
    printf("ARMED_GONE %s\n", lg[0].msg);
    printf("ARMED_GONE_FULL %s\n", lg[0].full);
    world(1, 1, MAX_CTX - 1);
    C->dp2s = C->tris = C->baselines = 0xffffffffu;
    nlogs = 0; ctx_free(C);
    CHECK(nlogs == 1 && strstr(lg[0].msg, "context 32 gone: 4294967295 DrawPrimitives2, 4294967295 "
                                          "triangles, 4294967295 baselines") == lg[0].msg);
    printf("ARMED_GONE_MAX %s\n", lg[0].msg);

    /* 7. a chip nothing foreign touched: read, nothing to say */
    world(1, 1, 0);
    reg_rm = 0x001e0002u; reg_fbz = FZ_RECTCLIP | FZ_RGBWRITE | FZ_DEPTH | FZ_ZFUNC(1) | FZ_ZAWRITE;
    CHECK(prepare(&W) == TRUE && count(T_R) == 6 && nlogs == 0);
    CHECK(C->residue_read == 1 && C->baselines == 1);

    /* 8. the sync gave up (acceleration off): nothing read, nothing logged;
     * the baseline's first room request fails, prepare() draws nothing, the
     * rest of the call writes nothing - and the read is not tried again */
    world(1, 1, 0); glide_left(); sync_fails = 1;
    CHECK(prepare(&W) == FALSE);
    CHECK(count(T_SYNC) == 1 && count(T_R) == 0 && count(T_W) == 0 && count(T_TARGET) == 0);
    CHECK(nlogs == 0 && C->residue_read == 1 && C->baselines == 0 && W.based == 1);
    CHECK(prepare(&W) == FALSE && count(T_W) == 0 && count(T_TARGET) == 0 && count(T_STATE) == 0);
    new_call();
    CHECK(prepare(&W) == FALSE && count(T_SYNC) == 1 && count(T_R) == 0);

    /* 9. the sync was cured by the G01 guard's engine reset: what the chip
     * holds then is no one's evidence - nothing read or logged - but the
     * baseline is written and the call draws */
    world(1, 1, 0); glide_left(); sync_resets = 1;
    CHECK(prepare(&W) == TRUE);
    CHECK(tr[0].k == T_SYNC && count(T_R) == 0 && nlogs == 0);
    i = baseline_at(1);
    CHECK(i == 1 + 3 + VCR_3D_BASE_MAX && ntr == i + 2 && tr[i].k == T_TARGET && tr[i + 1].k == T_STATE);
    CHECK(C->baselines == 1 && C->residue_read == 1);

    /* 10. the PCI FIFO never made room for the second chunk: 8 writes, the
     * engine given up, FALSE before the target - and nothing more in that
     * call, triangle or clear */
    world(1, 1, 0); room_fail_at = 2;
    CHECK(prepare(&W) == FALSE);
    CHECK(count(T_W) == 8 && count(T_ROOM) == 2 && count(T_TARGET) == 0 && count(T_STATE) == 0);
    CHECK(C->baselines == 0 && W.based == 1 && P.g2d_ok == 0);
    CHECK(prepare(&W) == FALSE && count(T_W) == 8 && count(T_TARGET) == 0);
    clear_rects(&W, D3DCLEAR_TARGET, 0, 0, &R8, 1);
    CHECK(count(T_W) == 8 && count(T_CLEAR) == 0 && C->clears == 0);

    /* Diag\\D3DSafe bit 4, the flip wait (2026-12-06): asked ONCE per call,
     * before the call's first trace entry of any kind; never when unarmed */
    world(1, 1, 0);
    C->target.rt_off = 0x123400u;
    CHECK(prepare(&W) && prepare(&W) && prepare(&W));
    CHECK(count(T_FLIPWAIT) == 0);                       /* unarmed: never asked */
    world(1, 1, 0);
    P.flip_wait = 1;
    C->target.rt_off = 0x123400u;
    CHECK(prepare(&W) && prepare(&W) && prepare(&W));
    CHECK(count(T_FLIPWAIT) == 1 && tr[0].k == T_FLIPWAIT && tr[0].off == 0x123400u);
    n0 = ntr;
    clear_rects(&W, 0x1u, 0, 0, &R8, 1);                 /* the same call: not asked again */
    CHECK(count(T_FLIPWAIT) == 1 && ntr > n0);
    new_call();                                          /* the next call asks again */
    ntr = 0;
    clear_rects(&W, 0x1u, 0, 0, &R8, 1);
    CHECK(count(T_FLIPWAIT) == 1 && tr[0].k == T_FLIPWAIT && count(T_CLEAR) == 1);
    new_call();
    ntr = 0;
    W.drawable = 0;                                      /* a call that draws nothing asks nothing */
    CHECK(!prepare(&W));
    clear_rects(&W, 0x1u, 0, 0, &R8, 1);
    CHECK(ntr == 0);
    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''

G03_FUNCS = (("display/vcrdd_3d.c", ("BOOL VcrDd3dBaseline(", "BOOL VcrDd3dResidue(")),
             # ctx_free logs G49's census (2026-12-23) through census_log, and
             # parts A's and B's (2026-12-24) through strip_a_log and
             # strip_b_log - which write nothing here: these contexts drew no
             # triangle, neither part sent one
             ("display/vcrdd_d3d.c", ("static ULONG cs_sat(", "static ULONG cs_x3(",
                                      "static void census_log(", "static void strip_a_log(",
                                      "static void strip_b_log(",
                                      "static void ctx_free(", "static BOOL baseline(",
                                      "static void flip_check(", "static BOOL prepare(",
                                      "static void clear_rects(")))
G03_TYPES = (("display/vcrdd_3d.h", ("vcr3d_target", "vcr3d_regs", "vcr3d_draw")),
             ("display/vcrdd_d3d.c", ("vcr_d3dctx", "dp2walk")))
G03_CONSTS = (("display/vcrdd_d3d.c", ("MAX_CTX", "RS_MAX", "TSS_MAX",
                                       "TEXREFUSE_LOGGED",     # ctx_free's refusal summary (2026-12-23)
                                       # census_log's families (G49, 2026-12-23)
                                       "VCR_CS_S", "VCR_CS_F", "VCR_CS_IL", "VCR_CS_IL2",
                                       "VCR_CS_IS", "VCR_CS_IF", "VCR_CS_IMM",
                                       "VCR_CS_FAMILIES")),
              ("display/vcrdd_3d.h", ("VCR3D_CLEAR_COLOR", "VCR3D_CLEAR_Z")),
              # the 514 'what' names (G01's allocation table; integration 2026-12-05)
              ("include/vcr_ioctl.h", ("VCR_DDE_FG_CTX_GONE", "VCR_DDE_G03_RESIDUE")))


def _g03_program():
    funcs, types, consts = [], [], []
    for rel, sigs in G03_FUNCS:
        src = (KMD / rel).read_text(encoding="latin-1")
        funcs += [f"/* ---- {rel}: {sig.strip('(')} */\n" + defn(src, sig) for sig in sigs]
    for rel, names in G03_TYPES:
        src = (KMD / rel).read_text(encoding="latin-1")
        for name in names:
            m = re.search(r"typedef struct " + name + r" \{.*?\n\} " + name + ";", src, re.S)
            assert m, f"{rel}: no struct {name}"
            types.append(f"/* ---- {rel}: {name} */\n" + m.group(0))
    for rel, names in G03_CONSTS:
        src = (KMD / rel).read_text(encoding="latin-1")
        consts += [re.search(rf"#define {name}\s+[^\n]+", src).group(0) for name in names]
    return (G03_HARNESS.replace("/*@CONSTS@*/", "\n".join(consts))
            .replace("/*@TYPES@*/", "\n".join(types)).replace("/*@FUNCS@*/", "\n".join(funcs)))


def test_the_baseline_runs_from_its_true_source_on_the_host(tmp_path):
    """The driver's own baseline(), prepare(), clear_rects(), ctx_free(),
    VcrDd3dBaseline and VcrDd3dResidue, compiled for the host around a traced
    register file: OFF writes and reads nothing a proven driver did not;
    ARMED, each call that draws writes the 22 (8+8+6 room requests) before
    its target, the residue is read once per context BEFORE the writes and
    logged once, a failed sync reads nothing, a FIFO that never made room
    stops the call - and the texts fit the ring. Skips loudly without a host
    compiler."""
    import shutil, subprocess
    import pytest
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the G03 baseline's true source was NOT run")
    src = tmp_path / "g03.c"
    src.write_text(_g03_program())
    exe = tmp_path / "g03"
    r = subprocess.run([cc, "-std=c11", "-O0", "-g", "-Wall", "-I", str(KMD / "include"),
                        "-I", str(KMD / "common"), str(src), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"the G03 harness did not build:\n{r.stderr}"
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    out = r.stdout + r.stderr
    assert r.returncode == 0 and "PASSED: 0 failure(s)" in out and "FAIL " not in out, out
    got = dict(ln.split(" ", 1) for ln in out.splitlines()
               if ln.split(" ", 1)[0] in ("UNARMED_GONE", "ARMED_GONE", "ARMED_GONE_FULL",
                                          "ARMED_GONE_MAX", "RESIDUE"))
    # the context-gone line feeds the fps evidence (fpsring.py's parse): armed or not,
    # dp2s and triangles are where it reads them
    fps = re.compile(r"gone: (\d+) DrawPrimitives2, (\d+) triangles")
    assert fps.search(got["UNARMED_GONE"]).groups() == ("5", "7")
    assert fps.search(got["ARMED_GONE"]).groups() == ("5", "7")
    assert fps.search(got["ARMED_GONE_MAX"]).groups() == ("4294967295", "4294967295")
    # armed, the line is the unarmed one with ", N baselines" after the triangles
    assert got["ARMED_GONE_FULL"].replace(" 4 baselines,", "") == \
        got["UNARMED_GONE"].replace("context 3 ", "context 32 ")
    assert got["ARMED_GONE_FULL"].startswith(got["ARMED_GONE"])
    assert got["RESIDUE"].endswith("clip1 80000280/1e0") and len(got["RESIDUE"]) <= 95


def test_d3dprobe_run_forwards_a_pace_budgets_it_and_refuses_one_past_the_max(monkeypatch, capsys):
    """G03 review round 1 (2026-12-04): residue_ab.py paced its steps at 5 s
    but each d3dprobe step's own switch pair (CreateDevice in, Release out)
    waited only vcr_pace.h's 3 s floor. d3dprobe_run.py --pace MS (milliseconds,
    master's unit and d3dprobe.exe's; integration 2026-12-05) now passes
    d3dprobe.exe --pace <ms> (never below the floor), the EXECW budgets the
    longer holds, a pace past VCR_PACE_MAX_MS is refused before anything
    connects - and without --pace the command line and budget are today's."""
    import argparse
    import asyncio
    import sys
    sys.path.insert(0, str(KMD / "tools"))
    sys.path.insert(0, str(REPO))
    import d3dprobe_run
    import mode_sweep as ms
    base = dict(mode="render", res="640x480", bpp=16, frames=200, full=True, novsync=False,
                tests="residue", zfmt=None, noz=False, timeout=180)
    ns = argparse.Namespace(**base)                       # no pace attribute at all
    today = "render --res 640x480 --bpp 16 --frames 200 --log L --full --tests residue"
    assert d3dprobe_run.lab_args(ns, "L") == today
    assert d3dprobe_run.exec_budget(ns, True) == ms.execw_budget(2, 180)
    ns.pace = None                                        # argparse's default
    assert d3dprobe_run.lab_args(ns, "L") == today
    assert d3dprobe_run.arg_refusal(ns) is None
    ns.pace = 5000
    assert d3dprobe_run.lab_args(ns, "L") == today + " --pace 5000"
    assert d3dprobe_run.exec_budget(ns, True) == ms.execw_budget(2, 180, 5.0)
    assert d3dprobe_run.exec_budget(ns, True) > ms.execw_budget(2, 180)
    ns.pace = 1000                                         # raised to the floor, never below
    assert d3dprobe_run.lab_args(ns, "L") == today + f" --pace {int(ms.PACE_FLOOR_S * 1000)}"
    # d3dprobe.exe takes --pace in ms through vcr_pace_parse_ms
    assert 'else if (!strcmp(a, "--pace") && v) {' in PROBE

    async def no_box(*a, **k):
        raise AssertionError("a refused run connected to the box")
    monkeypatch.setattr(d3dprobe_run, "call", no_box)
    monkeypatch.setattr(d3dprobe_run, "call_st", no_box)
    for bad in (ms.PACE_MAX_S * 1000 + 1, -1, float("nan"), float("inf")):
        a = argparse.Namespace(**dict(base, pace=bad, host="127.0.0.1", port=19920,
                                      tool="x", test_bed=True))
        assert "REFUSED" in d3dprobe_run.arg_refusal(a)
        assert asyncio.run(d3dprobe_run.main_async(a)) == 2
        assert '"refused": true' in capsys.readouterr().out



# --- Diag\D3DSafe bit 4: Direct3D waits out a pending flip (2026-12-06) -------------
# System Shock 2 on .124 flickered: Dd_Flip returns once the start address is
# written, the chip shows the new front at the next retrace, and the HAL drew
# the next frame straight into the OLD front - still on the screen until then.
# Lock and Blt already refused that surface (flip_from); DP2 and Clear2 did not.

def test_the_flip_wait_is_d3dsafe_bit_4_and_implemented():
    assert re.search(r"#define VCR_D3DSAFE_FLIPWAIT\s+0x10u\b", IOH)
    assert re.search(r"bit 4\s+VCR_D3DSAFE_FLIPWAIT - ", IOH)
    assert "VCR_D3DSAFE_FLIPWAIT" not in re.search(
        r"#define VCR_D3DSAFE_RESERVED[^\n]*\n[^\n]*", IOH).group(0)
    # the miniport passes the word through untouched; only the display acts on it
    mp = "".join(ccode(p.read_text(encoding="latin-1"))
                 for p in sorted((KMD / "miniport").glob("*.[ch]")))
    assert "VCR_D3DSAFE_FLIPWAIT" not in mp
    init = ccode(defn(E2D, "void VcrDd2dInit("))
    arm = "pd->flip_wait = (safe & VCR_D3DSAFE_FLIPWAIT) ? 1 : 0;"
    # cleared before the IOCTL, so a failed IOCTL (or an older miniport) leaves it off
    assert init.index("pd->flip_wait = 0;") < init.index("IOCTL_VCR_INFO") < \
        init.index("safe = VCR_INFO_HAS(info, d3dsafe) ? info.d3dsafe : 0;") < init.index(arm)
    sets = sorted((p.name, m.group(0)) for p in DISPLAY
                  for m in re.finditer(r"\bflip_wait\s*=[^=][^;]*;",
                                       ccode(p.read_text(encoding="latin-1"))))
    assert sets == sorted([("vcrdd_2d.c", "flip_wait = 0;"), ("vcrdd_2d.c", arm[4:])]), sets


def test_every_3d_write_into_a_target_asks_the_flip_first():
    fns = c_functions(D3D)
    chk = fns["flip_check"]
    # once per call and target, and unarmed it calls nothing
    assert chk.index("if (w->flip_ok)") < chk.index("w->flip_ok = 1;") < \
        chk.index("if (w->c->pd->flip_wait)") < \
        chk.index("VcrDdFlipWaitTarget(w->c->pd, w->c->target.rt_off);")
    # prepare(): after the drawable test, before the G03 baseline and every write
    prep = fns["prepare"]
    assert prep.index("if (!w->drawable)") < prep.index("flip_check(w);") < \
        prep.index("if (!baseline(w))") < prep.index("VcrDd3dTarget(c->pd, &c->target)")
    # clear_rects(): before the baseline and the clear
    clr = fns["clear_rects"]
    assert clr.index("if (!w->drawable || !what)") < clr.index("flip_check(w);") < \
        clr.index("baseline(w)") < clr.index("VcrDd3dClear(")
    # a new target is checked too: SETRENDERTARGET clears the per-call answer
    walk = ccode(D3D[D3D.index("case D3DNTDP2OP_SETRENDERTARGET:"):
                     D3D.index("case D3DNTDP2OP_CLEAR:")])
    assert walk.index("target_of(c);") < walk.index("w->flip_ok = 0;")
    # every walk starts unchecked: DP2 and Clear2 clear the walk
    for entry in ("D3d_DrawPrimitives2", "D3d_Clear2"):
        assert "memset(&w, 0, sizeof w);" in fns[entry]
    walkdef = ccode(D3D[D3D.index("typedef struct dp2walk {"):D3D.index("} dp2walk;")])
    assert re.search(r"\bint\s+flip_ok;", walkdef)
    # nothing else writes the target behind the check: every VcrDd3dTarget /
    # VcrDd3dClear call sits in prepare() or clear_rects()
    for name, body in fns.items():
        if "VcrDd3dTarget(" in body or "VcrDd3dClear(" in body:
            assert name in ("prepare", "clear_rects"), name


def test_the_wait_is_flip_dones_rule_bounded_and_counted():
    w = ccode(func(DD, "void VcrDdFlipWaitTarget("))
    # armed and on screen, or nothing at all - not even a vblank read
    assert w.index("if (!pd->flip_wait || !vcr_flip_target_on_screen(&pd->flip, off, pd->flip_from))") \
        < w.index("flip_done(pd)")
    # the same completion rule as Flip/Lock/Blt, under a 100 ms cap
    assert "while (!flip_done(pd))" in w
    assert re.search(r"qpc\(\) - t0 > f / 10", w)
    assert "vcr_flip_rtwait_note(&pd->rtwait, qpc() - t0, capped);" in w
    # logged with the flip counters, once per session, then cleared
    log = ccode(func(DD, "static void flip_stats_log("))
    assert log.index("vcr_flip_rtwait_any(&pd->rtwait)") < log.index("VCR_EV_DD_DDRAW, 16,") < \
        log.index("vcr_flip_rtwait_reset(&pd->rtwait);") < log.index("vcr_flip_stats_reset(s);")
    # the rule itself is the header's: a pending flip, the front it replaces
    flip_h = (KMD / "include" / "vcr_flip.h").read_text()
    assert re.search(r"return s->pending && target == from;", flip_h)
    # no other what-16 on the DirectDraw event: one meaning per code
    assert len(re.findall(r"VCR_EV_DD_DDRAW, 16,", "".join(
        p.read_text(encoding="latin-1") for p in DISPLAY))) == 1


# ---- G49 part A: strips and fans continued on the chip (Diag\D3DFastSetup bit 2) ----------
# Design evidence/d3dplan_1112/designs/G49.md 7.2, adapted to the plumbing as
# built (2026-12-24): fast_arm arms the bit, strip_a()/strip_a_end() drive the
# chip, VcrDd3dStripStart/Next/SetupMode emit. Default OFF; host-proven by
# tests/python/test_vcr_kmd_strip_a.py (the register stream, both ways), NOT
# yet run on silicon.

D2D = (KMD / "display" / "vcrdd_2d.c").read_text(encoding="latin-1")
CASES = ("S", "F", "IS/IF", "IMM")


def _fs_bits():
    """the VCR_FS_* words of vcr_ioctl.h, evaluated"""
    defs = dict(re.findall(r"^#define (VCR_FS_\w+)\s+(0x[0-9a-fA-F]+)u", IOH, re.M))
    vals = {k: int(v, 16) for k, v in defs.items()}
    for name in ("VCR_FS_IMPLEMENTED", "VCR_FS_RESERVED", "VCR_FS_DEFAULT"):
        expr = re.search(rf"^#define {name}\s+\((.*?)\)\n", IOH, re.M | re.S).group(1)
        vals[name] = 0
        for part in re.split(r"\s*\|\s*\\?\s*", expr.strip()):
            vals[name] |= vals[part.strip()]
    return vals


def _seq(body, *patterns):
    """each regex found AFTER the one before it (a repeated pattern is a new match)"""
    pos = 0
    for pat in patterns:
        m = re.compile(pat).search(body, pos)
        assert m, f"{pat!r} not found after offset {pos}"
        pos = m.end()


def _walk_cases():
    walk = defn(D3D, "static HRESULT walk(")
    body = walk[walk.index("        case D3DNTDP2OP_TRIANGLESTRIP: {"):
                walk.index("        case D3DNTDP2OP_LINELIST_IMM:")]
    return ccode(body)


def test_strip_continuation_is_a_default_off_d3dfastsetup_switch():
    fs = _fs_bits()
    assert fs["VCR_FS_STRIP"] == 0x04 and fs["VCR_FS_AUTOSTRIP"] == 0x08 and fs["VCR_FS_NOGUARD"] == 0x100
    # bits 2 (part A) and 3 (part B, 2026-12-24) are built; NONE of them is in the absent value
    assert fs["VCR_FS_STRIP"] & fs["VCR_FS_IMPLEMENTED"] and fs["VCR_FS_NOGUARD"] & fs["VCR_FS_IMPLEMENTED"]
    assert fs["VCR_FS_AUTOSTRIP"] & fs["VCR_FS_IMPLEMENTED"] and not fs["VCR_FS_AUTOSTRIP"] & fs["VCR_FS_RESERVED"]
    assert fs["VCR_FS_DEFAULT"] == 0x11 and not fs["VCR_FS_DEFAULT"] & (
        fs["VCR_FS_STRIP"] | fs["VCR_FS_AUTOSTRIP"] | fs["VCR_FS_NOGUARD"])
    assert not fs["VCR_FS_IMPLEMENTED"] & fs["VCR_FS_RESERVED"]
    assert re.search(r"#define VCR_FS_NOGUARD\s+0x100u\s+/\* bit 8, TEST ONLY", IOH)
    # the miniport reads the one DWORD, absent = VCR_FS_DEFAULT, and hands it over
    fa = ccode(defn(MPC, "static VP_STATUS VcrFindAdapter(")) if "static VP_STATUS VcrFindAdapter(" in MPC \
        else ccode(MPC)
    assert 'x->d3dfastsetup = VcrDiagGet(L"D3DFastSetup", VCR_FS_DEFAULT);' in fa
    assert "v->d3d_fastsetup = x->d3dfastsetup;" in ccode(MPC)
    # fast_arm: the IMPLEMENTED bits only, NOGUARD nothing without STRIP or
    # AUTOSTRIP, the 52 line only with STRIP and the 54 line only with
    # AUTOSTRIP - so a word without bits 2 and 3 arms what it always did
    arm = ccode(defn(D2D, "static void fast_arm("))
    assert "ULONG fast = pd->g2d_ok ? word & VCR_FS_IMPLEMENTED : 0, refused = 0;" in arm
    assert arm.index("if (!(fast & (VCR_FS_STRIP | VCR_FS_AUTOSTRIP)))\n        fast &= ~VCR_FS_NOGUARD;") < \
        arm.index("pd->d3d_fast = fast;")
    assert re.search(r"if \(fast & VCR_FS_STRIP\)\s+VcrDd\(VCR_LV_INFO, VCR_EV_DD_D3D, 52,", arm)
    assert re.search(r"if \(fast & VCR_FS_AUTOSTRIP\)\s+VcrDd\(VCR_LV_INFO, VCR_EV_DD_D3D, 54,", arm)
    # who reads the bits: fast_arm and strip_a (STRIP), fast_arm and strip_b
    # (AUTOSTRIP), fast_arm and st_big (NOGUARD)
    readers = {}
    for p in DISPLAY:
        for name, body in c_functions(p.read_text(encoding="latin-1")).items():
            for bit in ("VCR_FS_STRIP", "VCR_FS_NOGUARD", "VCR_FS_AUTOSTRIP"):
                if re.search(rf"\b{bit}\b", body):
                    readers.setdefault(bit, set()).add(name)
    assert readers == {"VCR_FS_STRIP": {"fast_arm", "strip_a"},
                       "VCR_FS_AUTOSTRIP": {"fast_arm", "strip_b"},
                       "VCR_FS_NOGUARD": {"fast_arm", "st_big"}}, readers
    # strip_a: the bit is the FIRST thing it asks - unarmed it touches nothing
    sa = ccode(defn(D3D, "static ULONG strip_a("))
    body = sa[sa.index("{") + 1:]
    stmts = [s.strip() for s in body.split(";") if s.strip()]
    assert stmts[:5] == ["vcr_d3dctx *c = w->c", "VCR_PDEV *pd = c->pd", "vcr_strip_step o",
                         "ULONG k, r, sent, trips = 0, next = n", "cp->live = 0"], stmts[:5]
    assert stmts[5] == "if (!(pd->d3d_fast & VCR_FS_STRIP))\n        return 0", stmts[5]
    # strip_b the same: bit 3 the first thing it asks
    sbb = ccode(defn(D3D, "static ULONG strip_b("))
    body = sbb[sbb.index("{") + 1:]
    stmts = [s.strip() for s in body.split(";") if s.strip()]
    assert stmts[:6] == ["vcr_d3dctx *c = w->c", "VCR_PDEV *pd = c->pd", "vcr_strip_step o",
                         "ULONG i, q, r, fan0, smode, id[3], before = 0, trips = 0, next = n",
                         "unsigned yk[3]", "cp->live = 0"], stmts[:6]
    assert stmts[6] == "if (!(pd->d3d_fast & VCR_FS_AUTOSTRIP))\n        return 0", stmts[6]
    sb = ccode(defn(E3D, "static ULONG st_big("))
    assert sb.index("if (pd->d3d_fast & VCR_FS_NOGUARD)\n        return 0;") < sb.index("vcr_strip_big(")


def test_with_the_switch_off_the_walk_is_the_old_expansion():
    """each part A case still holds today's loop, from wherever strip_a()
    says - 0 unarmed, so the loop is the base build's - and strip_a_end()
    after it; the triangle sequence and the vertex builder are unchanged"""
    cases = _walk_cases()
    for start, old in (
            ("for (i = strip_a(w, &cp, n, s, NULL, NULL); i < n; i++) {",
             "if (i & 1)\n                    tri(w, s + i + 1, s + i, s + i + 2);"),
            ("for (i = strip_a(w, &cp, n, s, NULL, NULL); i < n; i++) {",
             "tri(w, s, s + i + 1, s + i + 2);"),
            ("for (i = strip_a(w, &cp, n, s, p, NULL); i < n; i++) {",
             "tri(w, b, a, cc);"),
            ("for (i = strip_a(w, &cp, n, 0, NULL, v); i < n && w->stride; i++) {",
             "imm_tri(w, v, v + (i + 1) * w->stride, v + (i + 2) * w->stride);")):
        assert start in cases and old in cases, (start, old)
        assert cases.index(start) < cases.index(old, cases.index(start))
    assert len(re.findall(r"for \(i = strip_a\(", cases)) == 4
    assert cases.count("strip_a_end(w, &cp);") == 4
    # part B's two (bit 3): IL's absolute indices (8-byte records, base 0) and
    # IL2's start + relative ones (6-byte records), then today's tri() loop
    for start, old in (
            ("for (i = strip_b(w, &cp, n, p, 8, 0); i < n; i++) {",
             "tri(w, rw(p + i * 8), rw(p + i * 8 + 2), rw(p + i * 8 + 4));"),
            ("for (i = strip_b(w, &cp, n, p, 6, s); i < n; i++) {",
             "tri(w, s + rw(p + i * 6), s + rw(p + i * 6 + 2), s + rw(p + i * 6 + 4));")):
        assert start in cases and old in cases, (start, old)
        assert cases.index(start) < cases.index(old, cases.index(start))
    assert len(re.findall(r"for \(i = strip_b\(", cases)) == 2
    assert cases.count("strip_b_end(w, &cp);") == 2
    # nothing else of the cases' loops changed: strip_a()/strip_b() replaced by
    # 0 and their ends dropped, each loop starts at 0
    old_style = re.sub(r"strip_[ab]\(w, &cp, n, [^;]*?\)", "0", cases)
    old_style = old_style.replace("strip_a_end(w, &cp);\n", "").replace("strip_b_end(w, &cp);\n", "")
    assert len(re.findall(r"for \(i = 0; i < n(?: && w->stride)?; i\+\+\) \{", old_style)) >= 6
    # one triangle: BEGIN after the first vertex, DRAW after the other two, all through vertex_seq/emit
    t = ccode(defn(E3D, "BOOL VcrDd3dTriangle("))
    assert t.count("vertex_seq(") == 3 and t.count("emit(") >= 3
    in_order(t, r"vertex_seq\(d, a, V3D_SBEGINTRICMD", r"vertex_seq\(d, b, V3D_SDRAWTRICMD",
             r"vertex_seq\(d, c, V3D_SDRAWTRICMD")
    assert "V3D_SSETUPMODE" not in t


def test_the_strip_emitter_follows_the_setup_unit_protocol():
    st = ccode(defn(E3D, "static ULONG st_vertex("))
    # sSetupMode only when asked, and only in FRONT of the vertex's payload
    assert st.index("if (smode != VCR3D_NO_MODE) {") < st.index("w[0].off = V3D_SSETUPMODE;") < \
        st.index("return n + vertex_seq(d, v, cmd, w + n);")
    start = ccode(defn(E3D, "ULONG VcrDd3dStripStart("))
    _seq(start, r"st_vertex\(d, a, V3D_SBEGINTRICMD, smode, w\)", r"emit\(pd, w, n\)",
         r"st_vertex\(d, b, V3D_SDRAWTRICMD, VCR3D_NO_MODE, w\)", r"emit\(pd, w, n\)",
         r"st_vertex\(d, c, V3D_SDRAWTRICMD, VCR3D_NO_MODE, w\)", r"emit\(pd, w, n\)",
         r"pd->g2d_busy = 1;", r"return big \? VCR3D_ST_BIG : VCR3D_ST_OK;")
    assert start.count("if (!emit(pd, w, n))\n        return VCR3D_ST_FAIL;") == 3
    assert start.count("st_big(pd, w, n)") == 3 and "vcr_regw w[VCR_VTX_SEQ_MAX + 1];" in start
    nxt = ccode(defn(E3D, "ULONG VcrDd3dStripNext("))
    # one vertex and DRAW; past the guard NOTHING is written
    assert nxt.count("st_vertex(") == 1 and "st_vertex(d, v, V3D_SDRAWTRICMD, smode, w)" in nxt
    in_order(nxt, r"if \(st_big\(pd, w, n\)\)\s+return VCR3D_ST_RESTART;", r"emit\(pd, w, n\)",
             r"pd->g2d_busy = 1;")
    assert "vcr_regw w[VCR_VTX_SEQ_MAX + 1];" in nxt
    sm = ccode(defn(E3D, "BOOL VcrDd3dSetupMode("))
    assert "w[0].off = V3D_SSETUPMODE;" in sm and "return emit(pd, w, 1);" in sm
    # sSetupMode's writers in vcrdd_3d.c: the state send, st_vertex, SetupMode
    fns = c_functions(E3D)
    assert sorted(f for f, b in fns.items() if "V3D_SSETUPMODE" in b) == \
        ["VcrDd3dSetupMode", "VcrDd3dState", "st_vertex"]
    # the same builder and transport as a triangle
    assert calls(fns["st_vertex"], "vertex_seq") == 1 and calls(fns["VcrDd3dTriangle"], "vertex_seq") == 3
    # the guard: the four texture-coordinate words of the vertex built, by vcr_strip_big
    sb = fns["st_big"]
    for reg in ("V3D_SSOW0", "V3D_STOW0", "V3D_SSOW1", "V3D_STOW1"):
        assert reg in sb, reg
    assert "vcr_strip_big(w[i].val)" in sb


def test_flat_and_wireframe_take_the_old_path():
    ok = ccode(defn(D3D, "static int strip_ok("))
    for s in ("c->rs[D3DRENDERSTATE_SHADEMODE] != D3DSHADE_FLAT", "fill != D3DFILL_POINT",
              "fill != D3DFILL_WIREFRAME"):
        assert s in ok, s
    begin = ccode(defn(D3D, "static void cs_a_begin("))
    assert "!strip_ok(c) ? VCR_CS_A_STATE : !in_range ? VCR_CS_A_RANGE : VCR_CS_A" in begin
    # strip_a takes only VCR_CS_A (strip_ok and every vertex in range), with
    # the command FIFO off and something to draw
    sa = ccode(defn(D3D, "static ULONG strip_a("))
    assert "if (pd->cf.on || pd->cf.armed || cp->part != VCR_CS_A || !n || !w->stride)\n        return 0;" in sa
    # prepare() once, before any vertex; a failed one is today's tri(0)
    in_order(sa, r"if \(!prepare\(w\)\) \{", r"cp->live = 1;", r"cp->mode = c->regs.setupMode;",
             r"VcrDd3dStripStart\(")
    assert re.search(r"if \(!prepare\(w\)\) \{\s*vcr_strip_break\(&cp->st\);\s*return 1;\s*\}", sa)
    # strip_b takes only VCR_CS_B (cs_b_begin: strip_ok), the command FIFO off
    bb = ccode(defn(D3D, "static void cs_b_begin("))
    assert "cs_begin(c, cp, strip_ok(c) ? VCR_CS_B : VCR_CS_B_STATE);" in bb
    sb = ccode(defn(D3D, "static ULONG strip_b("))
    assert "if (cp->part != VCR_CS_B || pd->cf.on || pd->cf.armed || !n || !w->stride)\n        return 0;" in sb
    # an index out of range is skipped as tri() skips it, BEFORE prepare();
    # prepare() at the first in range, culling as the state it sent
    _seq(sb, r"if \(id\[0\] >= w->nverts \|\| id\[1\] >= w->nverts \|\| id\[2\] >= w->nverts\) \{",
             r"vcr_strip_break\(&cp->st\);", r"continue;", r"if \(!cp->live\) \{",
             r"if \(!prepare\(w\)\) \{", r"cp->live = 1;", r"cp->mode = c->regs.setupMode;",
             r"cp->cull = \(cp->mode & SM_CULL\) != 0;", r"fan0 = cp->st.fan;",
             r"for \(q = 0; q < 3; q\+\+\)\s*yk\[q\] = VcrDd3dStripY\(&w->d, w->vb \+ id\[q\] \* w->stride\);",
             r"vcr_strip_tri\(&cp->st, id\[0\], id\[1\], id\[2\], cp->cull, yk, &o\);")
    # the y-tie rule's keys (2026-12-24 review): the sVy word vertex_seq writes for the same
    # vertex - the same expression, in the FPU file - in the planner's own type; the census's
    # shadow passes none (it sees no vertex)
    assert re.search(r"^    unsigned yk\[3\];", sb, re.M)
    sy = ccode(defn(E3D, "ULONG VcrDd3dStripY("))
    assert "x.f = ((const float *)v)[1] + d->xy_bias;" in sy and "return x.u;" in sy
    assert "wf(&q, V3D_SVY, p[1] + d->xy_bias);" in ccode(defn(E3D, "static ULONG vertex_seq("))
    assert "vcr_strip_tri(&cp->st, a, b, cc, cp->cull, NULL, &o);" in ccode(defn(D3D, "static void cs_b_tri("))
    # a failed prepare(): today's loop draws the list from triangle i + 1 (its
    # tri(i) is the one that failed), the census's planner single for them
    assert re.search(r"if \(!prepare\(w\)\) \{\s*vcr_strip_break\(&cp->st\);\s*cp->st\.single = 1;"
                     r"\s*return i \+ 1;\s*\}", sb)
    assert "id[q] = base + rw(t + i * rec + q * 2);" in sb


def test_a_fan_restores_ssetupmode_before_the_next_primitive():
    cases = _walk_cases()
    # every part A case: its loop, then strip_a_end, then the census's end
    for fam in ("VCR_CS_S", "VCR_CS_F", "fan ? VCR_CS_IF : VCR_CS_IS", "VCR_CS_IMM"):
        end = cases.index(f"cs_a_end(c, &cp, {fam});")
        assert cases.rindex("strip_a_end(w, &cp);", 0, end) > cases.rindex("for (i = strip_a(", 0, end), fam
    se = ccode(defn(D3D, "static void strip_a_end("))
    in_order(se, r"if \(!cp->live\)\s+return;", r"if \(!cp->st\.fan\)\s+return;",
             r"if \(!VcrDd3dSetupMode\(pd, cp->mode\)\)\s+w->prepared = 0;", r"payload\(w, sent\);")
    sa = ccode(defn(D3D, "static ULONG strip_a("))
    # the fan bit on top of the state's own word, never another bit changed
    assert "smode = !o.set_mode ? VCR3D_NO_MODE : o.fan ? cp->mode | SM_FAN : cp->mode;" in sa
    assert sa.count("SM_FAN") == 1
    # part B: each list case, its loop, then strip_b_end, then the census's end
    for fam in ("VCR_CS_IL", "VCR_CS_IL2"):
        end = cases.index(f"cs_b_end(c, &cp, {fam});")
        assert cases.rindex("strip_b_end(w, &cp);", 0, end) > cases.rindex("for (i = strip_b(", 0, end), fam
    sbe = ccode(defn(D3D, "static void strip_b_end("))
    in_order(sbe, r"if \(!cp->live\)\s+return;", r"if \(vcr_strip_close\(&cp->st\)\) \{",
             r"cp->modes\+\+;", r"if \(!VcrDd3dSetupMode\(pd, cp->mode\)\)\s+w->prepared = 0;",
             r"payload\(w, before\);")
    sb = ccode(defn(D3D, "static ULONG strip_b("))
    assert "smode = o.set_mode ? cp->mode | (o.fan ? SM_FAN : 0) : VCR3D_NO_MODE;" in sb
    assert sb.count("SM_FAN") == 1
    # a RESTART wrote nothing - its mode write neither - so the chip keeps the
    # fan bit it had: the planner is told so, and strip_b_end puts it back
    _seq(sb, r"fan0 = cp->st.fan;", r"vcr_strip_tri\(", r"if \(r == VCR3D_ST_RESTART\) \{",
             r"vcr_strip_break\(&cp->st\);", r"cp->st.fan = fan0;", r"cp->st.single = 1;",
             r"next = i;")
    # a FAIL may have stopped part-way through its step, its mode write sent or
    # not: the fan bit counts as on when the chip had it OR the step set it, so
    # strip_b_end writes the state's word back. A recovered stall (g2d_ok)
    # hands the rest to today's loop, single; a give-up leaves it there
    _seq(sb, r"if \(r == VCR3D_ST_FAIL\) \{", r"vcr_strip_break\(&cp->st\);", r"cp->st.fan \|= fan0;",
             r"if \(pd->g2d_ok\) \{", r"cp->st.single = 1;", r"next = i \+ 1;", r"\}", r"break;")


def test_the_census_is_logged_at_context_gone():
    fns = c_functions(D3D)
    cf = fns["ctx_free"]
    in_order(cf, r"census_log\(c\);", r"strip_a_log\(c\);", r"strip_b_log\(c\);")
    assert [f for f, b in fns.items() if f != "strip_a_log" and calls(b, "strip_a_log")] == ["ctx_free"]
    assert [f for f, b in fns.items() if f != "strip_b_log" and calls(b, "strip_b_log")] == ["ctx_free"]
    log = fns["strip_a_log"]
    assert re.search(r"if \(c->st_live_prims\)\s+VcrDd\(VCR_LV_INFO, VCR_EV_DD_D3D, 51,", log)
    assert re.search(r"if \(c->au_live_prims\)\s+VcrDd\(VCR_LV_INFO, VCR_EV_DD_D3D, 53,",
                     fns["strip_b_log"])
    # nothing logs per primitive or per triangle (perf-07)
    for f in ("strip_a", "strip_a_end", "st_vtx", "cs_a_count", "strip_b", "strip_b_end",
              "cs_b_count"):
        assert not calls(fns[f], "VcrDd"), f
    for f in ("VcrDd3dStripStart", "VcrDd3dStripNext", "VcrDd3dSetupMode", "st_vertex", "st_big"):
        assert not calls(c_functions(E3D)[f], "VcrDd"), f
