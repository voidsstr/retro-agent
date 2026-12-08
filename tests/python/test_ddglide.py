"""ddglide: System Shock 2's DirectX 6 calls translated to Glide 3 (voodoo-cleanroom/ddglide).

Measured on .124 (2026-12-07): SS2's opening tram ride at 1024x768x16 runs at
99.9 fps (the 100 Hz vsync cap) through ddglide on the Voodoo 5 6000's four
chips, against 32-33.5 fps through our Direct3D HAL - and the frame matches the
HAL's to a mean of 0.52/255 (evidence/run4). These tests pin what has to stay
true for that, and every fix the silicon forced:
  - it builds warning-free, exports the system ddraw.dll's whole table (22
    names, same ordinals; the Direct3D runtimes import five-six internal ones,
    so the off switch needs them), and imports neither ddraw.dll (it IS ddraw.dll in
    the game's folder) nor glide3x.dll (resolved at run time, so a box without
    Glide still loads it and passes everything to the real ddraw);
  - the real ddraw is loaded by full path, and Glide's own DirectDrawCreate
    calls (glide3x.dll imports ddraw.dll, i.e. us) go to it;
  - texture address 0 is a valid allocation (grTexMinAddress answers 0 with
    TEXUMA on .124 - the first build called every texture "memory full");
  - GetAvailableVidMem's free memory drops as textures are created (SS2 refuses
    a driver that "does not accurately report texture memory usage");
  - IDirect3D3::CreateMaterial works (SS2 gives up without its background
    material);
  - frame grabs go through the LFB read lock, which answers per chip in SLI
    (grLfbReadRegion returned four squashed bands).
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
DDG = REPO / "voodoo-cleanroom" / "ddglide"
CROSS = "i686-w64-mingw32-"


def _read(name):
    return (DDG / name).read_text(encoding="latin-1")


def _code(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _fn(src, sig):
    i = src.index(sig)
    return src[i:src.index("\n}\n", i) + 3]


MAIN = _code(_read("ddg_main.c"))
GLIDE = _code(_read("ddg_glide.c"))
DD = _code(_read("ddg_dd.c"))
SURF = _code(_read("ddg_surf.c"))
DEV = _code(_read("ddg_dev.c"))
HDR = _code(_read("ddg.h"))


def _glide_headers_present():
    mk = _read("Makefile")
    return any(Path(p).is_dir() for p in (
        DDG.parent / "build/retro3dfx-glide/glide3x/h5/glide3/src",
        Path.home() / "development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src",
    )) and "GLIDEINC" in mk


@pytest.fixture(scope="module")
def dll():
    if not shutil.which(CROSS + "gcc"):
        pytest.skip("SKIPPED LOUDLY: no i686-w64-mingw32-gcc - ddglide was NOT built or checked")
    if not _glide_headers_present():
        pytest.skip("SKIPPED LOUDLY: the Glide 3 h5 headers (voodoo-cleanroom/build/retro3dfx-glide) "
                    "are not on this host - ddglide was NOT built or checked")
    r = subprocess.run(["make", "-C", str(DDG), "-B", "out/ddraw.dll"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    warnings = [ln for ln in (r.stdout + r.stderr).splitlines() if "warning:" in ln]
    assert not warnings, "ddglide must build warning-free:\n" + "\n".join(warnings)
    out = DDG / "out" / "ddraw.dll"
    assert out.is_file()
    return out


def _objdump(path):
    return subprocess.run([CROSS + "objdump", "-p", str(path)], capture_output=True, text=True).stdout


# The system ddraw.dll's export table (XP SP3, read from .124's own file on
# 2026-12-07): ordinal -> name. Ours must be the same table.
XP_DDRAW_EXPORTS = {
    1: "AcquireDDThreadLock", 2: "CheckFullscreen", 3: "CompleteCreateSysmemSurface",
    4: "D3DParseUnknownCommand", 5: "DDGetAttachedSurfaceLcl", 6: "DDInternalLock",
    7: "DDInternalUnlock", 8: "DSoundHelp", 9: "DirectDrawCreate", 10: "DirectDrawCreateClipper",
    11: "DirectDrawCreateEx", 12: "DirectDrawEnumerateA", 13: "DirectDrawEnumerateExA",
    14: "DirectDrawEnumerateExW", 15: "DirectDrawEnumerateW", 16: "DllCanUnloadNow",
    17: "DllGetClassObject", 18: "GetDDSurfaceLocal", 19: "GetOLEThunkData", 20: "GetSurfaceFromDC",
    21: "RegisterSpecialCase", 22: "ReleaseDDThreadLock",
}
# What the Direct3D runtimes import from "ddraw.dll" (objdump -p of .124's
# d3dim.dll and d3dim700.dll). In the game's process that name is THIS DLL.
D3DIM_IMPORTS = {"AcquireDDThreadLock", "ReleaseDDThreadLock", "D3DParseUnknownCommand",
                 "DDInternalLock", "DDInternalUnlock"}
D3DIM700_IMPORTS = D3DIM_IMPORTS | {"CompleteCreateSysmemSurface"}


def _export_table(dll):
    dump = _objdump(dll)
    table = dump[dump.index("[Ordinal/Name Pointer] Table"):]
    table = table[:table.index("\n\n")]           # the export table ends at the first blank line
    return {int(o): n for o, n in
            re.findall(r"\+base\[\s*(\d+)\]\s+[0-9a-f]{4}\s+(\w+)\s*$", table, flags=re.M)}


def test_exports_are_the_system_ddraws_table_name_for_name_and_ordinal(dll):
    assert _export_table(dll) == XP_DDRAW_EXPORTS


def test_the_direct3d_runtimes_imports_are_exported(dll):
    """With only the nine public exports neither D3D runtime could load in the
    game's process, so with the translator OFF (ddglide.ini enable=0) System
    Shock 2 said "Your video card is not compatible with System Shock 2"
    (.124, 2026-12-07, evidence/run8_movie). With them it reaches its menu and
    the 3D view on the Direct3D HAL, D3DIM.DLL loaded (evidence/run9_passthrough)."""
    exported = set(_export_table(dll).values())
    assert D3DIM700_IMPORTS <= exported, D3DIM700_IMPORTS - exported
    assert D3DIM_IMPORTS <= exported


def test_the_internal_exports_jump_to_the_real_ddraw_untouched():
    fwd = _code(_read("ddg_fwd.c"))
    deff = _read("ddglide.def")
    internal = sorted(set(XP_DDRAW_EXPORTS.values()) - {
        "DirectDrawCreate", "DirectDrawCreateEx", "DirectDrawEnumerateA", "DirectDrawEnumerateExA",
        "DirectDrawEnumerateW", "DirectDrawEnumerateExW", "DirectDrawCreateClipper",
        "DllCanUnloadNow", "DllGetClassObject"})
    assert len(internal) == 13
    for name in internal:
        assert re.search(r"X\(\d+, %s\)" % name, fwd), name
        o = [k for k, v in XP_DDRAW_EXPORTS.items() if v == name][0]
        assert re.search(r"^\s*%s\s*=\s*ddg_fwd_%s\s+@%d\s*$" % (name, name, o), deff, flags=re.M), name
    # the thunk: target from the table, resolved on first use, then a plain jmp
    # (the caller's stack is passed on as built - no argument count assumed)
    assert "\\tjmp *%eax\\n" in fwd and "call _ddg_fwd_resolve" in fwd
    res = _fn(fwd, "FARPROC __cdecl ddg_fwd_resolve(unsigned i)")
    assert "ddg_real_ddraw()" in res and "GetProcAddress(m, fwd_name[i])" in res
    assert "ddg_fwd_proc[i] = p;" in res
    assert "LoadLibrary" not in fwd       # the real ddraw is loaded by ddg_real_ddraw (full path)


def test_it_imports_neither_ddraw_nor_glide(dll):
    dlls = sorted(n.lower() for n in re.findall(r"DLL Name: (\S+)", _objdump(dll)))
    assert "ddraw.dll" not in dlls, "it would import ITSELF from the game folder"
    assert not any(n.startswith("glide") for n in dlls), "Glide must be resolved at run time"
    assert dlls == ["gdi32.dll", "kernel32.dll", "msvcrt.dll", "user32.dll"], dlls


def test_the_real_ddraw_is_loaded_by_full_path():
    real = _fn(MAIN, "HMODULE ddg_real_ddraw(void)")
    assert "GetSystemDirectoryA(" in real and 'lstrcpyA(path + n, "\\\\ddraw.dll");' in real
    assert "LoadLibraryA(path)" in real
    assert 'LoadLibraryA("ddraw.dll")' not in MAIN


def test_only_the_games_own_image_gets_the_translator():
    """Glide (its exclusive-mode switch) and DirectShow's video renderers
    (VMR-7, the LG Video Renderer) call DirectDrawCreate themselves. Given the
    translator, the VMR drew into an emulated surface and releasing its object
    ended the game's Glide session mid-menu (.124, evidence/run18_apitrace)."""
    create = _fn(MAIN, "HRESULT WINAPI DirectDrawCreate(GUID *guid, LPDIRECTDRAW *out, IUnknown *outer)")
    route = create.index("if (!ddg_game_caller(ret) || !enabled())")
    assert route < create.index("ddg_dd_create(")
    assert "__builtin_return_address(0)" in create
    assert MAIN.count("if (!ddg_game_caller(ret) || !enabled())") == 4   # Create, EnumerateA/ExA, Clipper
    assert "if (ddg_glide_caller(ret) || !enabled())" not in MAIN
    gc = _fn(MAIN, "int ddg_game_caller(const void *ret)")
    assert "GetModuleHandleA(NULL)" in gc and "OptionalHeader.SizeOfImage" in gc
    rel = _fn(DD, "static ULONG dd_release(ddg_dd *dd)")
    assert "if ((dd->coop & DDSCL_EXCLUSIVE) || left <= 0)" in rel    # a renderer's object never ends the session
    assert "InterlockedIncrement(&g_dd_live);" in DD


def test_glides_own_directdraw_calls_and_a_disabled_translator_go_to_the_real_ddraw():
    create = _fn(MAIN, "HRESULT WINAPI DirectDrawCreate(GUID *guid, LPDIRECTDRAW *out, IUnknown *outer)")
    assert "__builtin_return_address(0)" in create
    en = _fn(MAIN, "static int enabled(void)")
    assert 'GetEnvironmentVariableA("DDGLIDE"' in en
    assert 'GetPrivateProfileIntA("ddglide", "enable", 1, ini)' in en
    assert "if (g_enabled && !ddg_glide_load())" in en
    caller = _fn(GLIDE, "int ddg_glide_caller(const void *ret)")
    assert "p >= GL.dll_lo && p < GL.dll_hi" in caller


def test_texture_address_zero_is_a_valid_allocation():
    find = _fn(GLIDE, "static int tm_find(FxU32 bytes, FxU32 *out)")
    assert "*out = at;" in find and "return 1;" in find
    alloc = _fn(GLIDE, "FxU32 ddg_tm_alloc(ddg_surf *s, FxU32 bytes)")
    assert "while (!tm_find(bytes, &at))" in alloc
    assert "return ~0u;" in alloc
    assert "if (addr == ~0u)" in SURF
    # the old test that took address 0 for "no room" is gone
    assert "while (!(at = tm_find(bytes)))" not in GLIDE


def test_free_video_memory_drops_as_textures_are_created():
    vid = _fn(DD, "static HRESULT WINAPI dd4_GetAvailableVidMem(")
    assert "pool > ddg_vidmem_used ? pool - ddg_vidmem_used : 0" in vid
    create = _fn(SURF, "HRESULT ddg_surf_create(ddg_dd *dd, const DDSURFACEDESC2 *in, ddg_surf **out)")
    assert "ddg_vidmem_used += s->vid_bytes;" in create
    assert "ddg_vidmem_used += p->mip->vid_bytes;" in create
    free_ = _fn(SURF, "static void surf_free(ddg_surf *s)")
    assert "ddg_vidmem_used -=" in free_


def test_create_material_works():
    mat = _fn(DD, "static HRESULT WINAPI d3_CreateMaterial(")
    assert "ddg_mat_create(m)" in mat and "DDERR_UNSUPPORTED" not in mat
    assert "static DWORD mat_color(D3DMATERIALHANDLE h)" in DEV
    assert "clear(p->dev, n, r, f, mat_color(p->bg), 1.0f)" in DEV


def test_vertices_match_the_hal():
    conv = _fn(DEV, "static void convert(ddg_dev *d, const fvf_info *f, const BYTE *src, DWORD n, gv *out)")
    # Direct3D's pixel centre is the integer, the Voodoo's +0.5 (vcrdd_3d.c VcrDd3dDrawInit);
    # sx = sy = 1 unless Glide renders above the game's mode
    assert "o->x = p[0] * sx + 0.5f;" in conv and "o->y = p[1] * sy + 0.5f;" in conv
    assert "float z = p[2] * zs;" in conv
    # vertex fog rides a synthetic fog W while each TMU keeps the real rhw
    assert "o->q = vcr_fog_ramp_oow(" in conv and "o->q0 = o->q1 = rhw;" in conv
    state = _fn(DEV, "static void apply_state(ddg_dev *d)")
    assert "D3DCULL_CCW ? GR_CULL_NEGATIVE" in state


def test_two_stages_chain_stage0_on_tmu1_and_stage1_on_tmu0():
    state = _fn(DEV, "static void apply_state(ddg_dev *d)")
    assert "d->tmu_stage[1] = 0;" in state and "d->tmu_stage[0] = 1;" in state
    assert "ddg_tex_bind(d->tex[0], GR_TMU1)" in state and "ddg_tex_bind(d->tex[1], GR_TMU0)" in state


def test_frame_grabs_read_through_the_lfb_lock_not_readregion():
    snap = _fn(GLIDE, "void ddg_glide_snapshot(GrBuffer_t which)")
    assert "G.grLfbLock(GR_LFB_READ_ONLY, which" in snap
    assert "grLfbReadRegion(" not in snap


def test_a_crash_closes_the_glide_session_and_shows_no_dialog():
    crash = _fn(MAIN, "static LONG WINAPI crash_filter(EXCEPTION_POINTERS *e)")
    assert 'ddg_glide_close("crash")' in crash
    inst = _fn(MAIN, "static void install_crash_filter(void)")
    assert "SEM_NOGPFAULTERRORBOX" in inst and "SetUnhandledExceptionFilter(crash_filter)" in inst


def test_glide_opens_at_the_drivers_best_refresh_never_a_constant():
    ref = _fn(GLIDE, "static GrScreenRefresh_t refresh_of(DWORD w, DWORD h, DWORD *hz_out)")
    assert "EnumDisplaySettingsA(NULL, i, &dm)" in ref
    # at the SESSION's depth: a color32 session's desktop is 32 bpp (review 2026-12-08)
    assert "dm.dmBitsPerPel == g_mode_bpp" in ref
    assert "g_mode_bpp = (ddg_color32 && w == ddg_render_from_w && h == ddg_render_from_h) ? 32 : 16;" in GLIDE


# ---- rendering above the game's mode (ddglide.ini render=) ------------------------------------

def _rx(x, w, gw):
    """ddg.h ddg_rx: a game-space edge in render space (integer, rounded UP)."""
    return (x * w + gw - 1) // gw


def test_the_edge_mapping_is_exact_at_one_to_one_and_covers_the_render_size():
    hdr = _read("ddg.h")
    assert "((LONGLONG)x * (LONG)GL.w + (LONG)GL.gw - 1) / (LONG)GL.gw" in hdr
    assert "((LONGLONG)y * (LONG)GL.h + (LONG)GL.gh - 1) / (LONG)GL.gh" in hdr
    for gw, w in ((1024, 1024), (1024, 1280), (1024, 1600), (640, 1280), (800, 1024)):
        assert _rx(0, w, gw) == 0 and _rx(gw, w, gw) == w
        spans = [_rx(x + 1, w, gw) - _rx(x, w, gw) for x in range(gw)]
        assert sum(spans) == w and min(spans) >= 1            # every game pixel owns >= 1 render pixel
        if w == gw:
            assert all(s == 1 for s in spans)
        # every integer edge agrees with the vertex mapping (x * s + 0.5, centres at j + 0.5,
        # left edges inclusive): a D3D edge at game x starts at render ceil(x * w / gw)
        from fractions import Fraction
        for x in range(gw + 1):
            first = -(-Fraction(x * w, gw) // 1)            # ceil
            assert _rx(x, w, gw) == first, (gw, w, x)


def test_vertices_clips_and_clears_are_mapped_into_render_space():
    conv = _fn(DEV, "static void convert(ddg_dev *d, const fvf_info *f, const BYTE *src, DWORD n, gv *out)")
    # the +0.5 goes on AFTER the scale: a primitive from x=0 covers render column 0 (review 2026-12-08)
    assert "o->x = p[0] * sx + 0.5f;" in conv and "o->y = p[1] * sy + 0.5f;" in conv
    assert "const float sx = GL.scaled ? GL.sx : 1.0f, sy = GL.scaled ? GL.sy : 1.0f;" in conv
    state = _fn(DEV, "static void apply_state(ddg_dev *d)")
    assert "ddg_rx((LONG)v->dwX)" in state and "ddg_ry((LONG)(v->dwY + v->dwHeight))" in state
    clr = _fn(DEV, "static HRESULT clear(ddg_dev *d, DWORD n, const D3DRECT *r, DWORD flags, DWORD color, float z)")
    assert "ddg_rx(r[i].x1)" in clr and "ddg_ry(r[i].y2)" in clr
    fill = _fn(SURF, "static HRESULT do_fill(ddg_surf *d, const RECT *dr, DWORD color, int depth)")
    assert "ddg_rx(r.left)" in fill and "ddg_ry(r.bottom)" in fill
    # the game is told ITS mode, never the render size
    assert "mode_desc(d, GL.gw, GL.gh, 16, GL.hz);" in DD


def test_glide_opens_at_the_render_size_only_for_the_configured_mode_and_a_listed_one():
    op = _fn(GLIDE, "int ddg_glide_open(HWND hwnd, DWORD w, DWORD h)")
    assert "w == ddg_render_from_w && h == ddg_render_from_h" in op
    assert "res_of(ddg_render_w, ddg_render_h) == GR_RESOLUTION_NONE" in op
    assert "!mode_listed(ddg_render_w, ddg_render_h)" in op     # a CRT shows nothing the driver omits
    assert "GL.scaled = w != gw || h != gh;" in op
    assert "sscanf(" not in MAIN                                 # mingw links its own (50 KB)
    assert 'GetPrivateProfileStringA("ddglide", "render", "auto", v, sizeof v, ini);' in MAIN


def test_a_scaled_lock_hands_out_a_keyed_shadow_and_draws_only_what_changed():
    lock = _fn(SURF, "static HRESULT surf_lock(ddg_surf *s, RECT *r, DDSURFACEDESC2 *d, DWORD flags)")
    assert "if (scaled_screen(s))" in lock and "G.grFinish();" in lock
    assert "(flags & DDLOCK_READONLY) ? shadow_read(s) : shadow_get(s)" in lock
    assert "pitch = (LONG)s->sd.dwWidth * 2;" in lock
    up = _fn(SURF, "static void shadow_upload(ddg_surf *s)")
    assert "row[gx] = (WORD)SHADOW_KEY;" in up                   # back to key once drawn
    assert "rw[k] == SHADOW_KEY2" in up                           # all-key rows skipped two pixels at a time
    assert "lfb_put565((BYTE *)li.lfbPtr + ry * li.strideInBytes + rx0 * 2, rbuf, n);" in up
    unl = _fn(SURF, "static HRESULT surf_unlock(ddg_surf *s)")
    assert "shadow_upload(s);" in unl and "shadow_rekey(s);" in unl
    assert "#define SHADOW_KEY  0xF81Fu" in SURF
    # Glide closing drops every shadow (the next session may be another size)
    assert "ddg_surf_drop_shadows();" in _fn(GLIDE, "void ddg_glide_close(const char *why)")


def test_lockdiag_never_samples_the_menus():
    """The menus never flip, so GL.swaps stays 0 and `swaps % N == 0` held for
    every menu Lock: two full LFB reads each slowed SS2's menu to a frame a
    second and the agent's clicks were lost (.124, evidence/run11_lockdiag)."""
    beg = _fn(SURF, "static void diag_begin(ddg_surf *s)")
    assert "GL.swaps == 0 ||" in beg


def test_color32_opens_the_in_game_mode_in_8888_with_a_24_bit_z():
    op = _fn(GLIDE, "int ddg_glide_open(HWND hwnd, DWORD w, DWORD h)")
    oc = _fn(GLIDE, "static GrContext_t open_ctx(HWND hwnd, DWORD w, DWORD h, int want32, DWORD *hz)")
    assert 'G.grGetProcAddress("grSstWinOpenExt")' in oc and "GR_PIXFMT_ARGB_8888,\n                           2, 1)" in oc
    assert "ddg_color32 && gw == ddg_render_from_w && gh == ddg_render_from_h" in op   # menus stay 16 bpp
    assert "GL.zmax = GL.c32 ? 16777215.0f : 65535.0f;" in op          # MesaFX: DepthMaxF of a 24-bit Z
    assert "if (!ctx)\n        ctx = G.grSstWinOpen(" in oc             # 16 bpp if PIXEXT says no
    conv = _fn(DEV, "static void convert(ddg_dev *d, const fvf_info *f, const BYTE *src, DWORD n, gv *out)")
    assert "o->ooz = z < 0 ? 0 : z > zs ? zs : z;" in conv
    clr = _fn(DEV, "static HRESULT clear(ddg_dev *d, DWORD n, const D3DRECT *r, DWORD flags, DWORD color, float z)")
    assert "z * GL.zmax" in clr
    # the game's 565 view of an 8888 buffer is a shadow, read back converted
    assert "return (GL.scaled || GL.c32 || ddg_lockshadow) && on_glide(s) &&" in SURF
    # ...and at 1:1 16 bpp by default: the Dark Engine writes its Lock-drawn HUD at a pitch of
    # width x 2 whatever lPitch says - Thief Gold's health bar landed near row 72, four times,
    # 128 rows apart, on Glide's 8192-byte LFB stride (.124, evidence/run22_thiefgold)
    assert 'GetPrivateProfileIntA("ddglide", "lockshadow", 1, ini)' in MAIN
    rd = _fn(SURF, "static WORD *shadow_read(ddg_surf *s)")
    assert "((p >> 8) & 0xf800) | ((p >> 5) & 0x07e0) | ((p >> 3) & 0x001f)" in rd
    snap = _fn(GLIDE, "void ddg_glide_snapshot(GrBuffer_t which)")
    assert "bpp = GL.c32 ? 4 : 2" in snap and "hd.m[0] = GL.c32 ? 0x00ff0000 : 0xf800;" in snap


def test_565_to_8888_shadow_conversion_round_trips():
    """shadow_read's 8888 -> 565 is the inverse of the hardware's 565 -> 8888
    bit replication for every 565 value."""
    def to8888(v):
        r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
        return 0xff000000 | (((r << 3) | (r >> 2)) << 16) | (((g << 2) | (g >> 4)) << 8) | ((b << 3) | (b >> 2))
    def to565(p):
        return ((p >> 8) & 0xf800) | ((p >> 5) & 0x07e0) | ((p >> 3) & 0x001f)
    assert all(to565(to8888(v)) == v for v in range(65536))


# .124's driver mode list at 16 bpp (GAMERES on 2026-12-07: the Sony CPD-G200's EDID-filtered list,
# each resolution at its best rate)
MODES_124 = {(320, 240): 85, (400, 300): 85, (512, 384): 85, (640, 480): 120, (800, 600): 120,
             (1024, 768): 100, (1152, 864): 100, (1280, 960): 85, (1280, 1024): 85, (1600, 1200): 70,
             (720, 576): 100, (960, 720): 75, (320, 200): 85, (640, 400): 85, (720, 480): 85,
             (1600, 1024): 85, (1280, 720): 60, (1280, 800): 60, (1360, 768): 60, (1440, 900): 60}
AUTO_CANDIDATES = [(1600, 1200), (1280, 1024), (1280, 960), (1152, 864), (1024, 768), (960, 720), (800, 600)]


def _pick_auto(gw, gh, modes):
    """ddg_glide.c pick_auto, line for line."""
    floor_hz = modes.get((gw, gh), 0)
    if floor_hz > 85 or floor_hz < 60:
        floor_hz = 85
    for w, h in AUTO_CANDIDATES:
        if w <= gw or h <= gh or w * gh != h * gw:
            continue
        if modes.get((w, h), 0) >= floor_hz:
            return w, h
    return None


def test_render_auto_is_the_default_and_picks_the_largest_same_aspect_mode_at_85_hz():
    src = _code(_read("ddg_glide.c"))
    pick = _fn(src, "static int pick_auto(DWORD gw, DWORD gh, DWORD *rw, DWORD *rh)")
    assert ("{ 1600, 1200 }, { 1280, 1024 }, { 1280, 960 }, { 1152, 864 }, { 1024, 768 },\n"
            "        { 960, 720 }, { 800, 600 },") in pick
    assert "if (floor_hz > 85 || floor_hz < 60)" in pick
    assert "if (w <= gw || h <= gh || w * gh != h * gw)" in pick and "if (hz >= floor_hz)" in pick
    assert "ddg_render_auto = 1;" in MAIN and 'GetPrivateProfileIntA("ddglide", "color32", 1, ini)' in MAIN
    # .124 (measured 2026-12-07): the game's 1024x768@100 -> 1280x960@85, NOT 1600x1200@70 (a 70 Hz CRT
    # flickers) and NOT 1280x1024 (5:4 would stretch a 4:3 game)
    assert _pick_auto(1024, 768, MODES_124) == (1280, 960)
    assert _pick_auto(800, 600, MODES_124) == (1280, 960)
    assert _pick_auto(1600, 1200, MODES_124) is None                 # nothing bigger: the game's own mode
    # a 60 Hz LCD: the floor follows the game mode's own best rate
    lcd = {(1024, 768): 60, (1280, 960): 60, (1600, 1200): 60, (1920, 1080): 60}
    assert _pick_auto(1024, 768, lcd) == (1600, 1200)


def test_review_fixes_2026_12_08():
    """The adversarial review of the scaler and 32 bpp change (workflow, 5 lenses x 3 refuters)."""
    free_ = _fn(SURF, "static void surf_free(ddg_surf *s)")
    assert "shadow_free(s);" in free_                         # BLOCKER: freed surface left in g_shadowed
    up = _fn(SURF, "static void shadow_upload(ddg_surf *s)")
    assert "lfb_put565(" in up and "memcpy(" not in up         # no byte stores into the LFB
    put = _fn(SURF, "static void lfb_put565(BYTE *dst, const WORD *src, LONG n)\n{")
    assert "volatile DWORD" in put and "volatile WORD" in put
    assert "shadow_rekey(s);" in up                           # a refused write lock leaves no stray pixels
    rd = _fn(SURF, "static WORD *shadow_read(ddg_surf *s)")
    assert "return NULL;" in rd                               # never an all-key frame passed off as real
    lock = _fn(SURF, "static HRESULT surf_lock(ddg_surf *s, RECT *r, DDSURFACEDESC2 *d, DWORD flags)")
    assert "DDG_KIND_ZBUF && on_glide(s) && (GL.scaled || GL.c32)" in lock and "DDERR_UNSUPPORTED" in lock
    oc = _fn(GLIDE, "static GrContext_t open_ctx(HWND hwnd, DWORD w, DWORD h, int want32, DWORD *hz)")
    assert 'strstr(post, " PIXEXT ")' in oc and "G.grSstWinClose(ctx);" in oc   # no 8888 on a non-Napalm board
    op = _fn(GLIDE, "int ddg_glide_open(HWND hwnd, DWORD w, DWORD h)")
    assert "if (!GL.ctx && (w != gw || h != gh))" in op        # a refused render size falls back to the game's mode
    assert "GL.open && GL.gw == gw && GL.gh == gh && GL.hwnd == hwnd" in op
    state = _fn(DEV, "static void apply_state(ddg_dev *d)")
    assert "(GL.c32 ? 8 * 256 : 8)" in state and "lvl < -32768 ? -32768 : lvl" in state   # ZBIAS for a 24-bit Z
    fold = _fn(DEV, "static DWORD fold_dest_alpha(DWORD b)")
    assert "D3DBLEND_DESTALPHA" in fold and "return D3DBLEND_ONE;" in fold
    assert "b = fold_dest_alpha(b);" in _fn(DEV, "static GrAlphaBlendFnc_t blend_src(DWORD b)")
    assert "b = fold_dest_alpha(b);" in _fn(DEV, "static GrAlphaBlendFnc_t blend_dst(DWORD b, DWORD src)")


def test_bias_after_scale_covers_render_column_zero():
    """A quad from game x=0 must cover render pixel 0 (centre 0.5) - the Voodoo
    fills a pixel whose centre is inside, left edge inclusive."""
    for s in (1.0, 1.25, 1.5625):
        left = 0 * s + 0.5                                     # o->x for game x = 0
        assert left <= 0.5                                     # render column 0 covered
        right = 1024 * s + 0.5                                 # game x = 1024 (the right edge)
        assert right > 1024 * s - 0.5                          # the last render column covered


def test_the_2d_menus_get_a_full_content_mirror():
    """A 1:1 16 bpp session that has never flipped is a 2D menu drawn by locking
    the primary. The mirror makes the game's own menu reads see real pixels (a
    front-buffer read in 4-chip SLI returns squashed tiled bands) and makes a menu
    grab exact - it showed Thief Gold's whole main menu (Intro and Quit side by side
    at y=421) and its objectives screen's buttons, which the GDI view cannot reach
    (.124, evidence/run22_thiefgold)."""
    ms = _fn(SURF, "static int mirror_screen(const ddg_surf *s)")
    assert "ddg_menumirror && !GL.scaled && !GL.c32 && GL.open && GL.swaps == 0" in ms
    assert "s->kind == DDG_KIND_PRIMARY" in ms
    lock = _fn(SURF, "static HRESULT surf_lock(ddg_surf *s, RECT *r, DDSURFACEDESC2 *d, DWORD flags)")
    assert lock.index("if (mirror_screen(s))") < lock.index("} else if (scaled_screen(s))")
    assert "s->lock_shadow = 3;" in lock
    unl = _fn(SURF, "static HRESULT surf_unlock(ddg_surf *s)")
    assert "if (s->lock_shadow == 3) {\n        mirror_upload(s);" in unl
    up = _fn(SURF, "static void mirror_upload(ddg_surf *s)")
    assert "p_GetWriteWatch(DDG_WRITE_WATCH_FLAG_RESET" in up and "lfb_put565(" in up
    get = _fn(SURF, "static WORD *mirror_get(ddg_surf *s)")
    assert "s->shadow[i] = 0;" in get                          # Glide clears to black at every open
    fill = _fn(SURF, "static HRESULT do_fill(ddg_surf *d, const RECT *dr, DWORD color, int depth)")
    assert "d->shadow_mirror && mirror_screen(d)" in fill      # a colour fill keeps the mirror the screen
    snap = _fn(GLIDE, "void ddg_glide_snapshot(GrBuffer_t which)")
    assert "ddg_menu_mirror(&mw, &mh)" in snap and "goto have_pixels;" in snap
    assert 'GetPrivateProfileIntA("ddglide", "menumirror", 1, ini)' in MAIN
