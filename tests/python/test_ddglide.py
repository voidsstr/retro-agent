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


def test_glides_own_directdraw_calls_and_a_disabled_translator_go_to_the_real_ddraw():
    create = _fn(MAIN, "HRESULT WINAPI DirectDrawCreate(GUID *guid, LPDIRECTDRAW *out, IUnknown *outer)")
    route = create.index("if (ddg_glide_caller(ret) || !enabled())")
    assert route < create.index("ddg_dd_create(")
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
    # Direct3D's pixel centre is the integer, the Voodoo's +0.5 (vcrdd_3d.c VcrDd3dDrawInit)
    assert "o->x = p[0] + 0.5f;" in conv and "o->y = p[1] + 0.5f;" in conv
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
    assert "dm.dmBitsPerPel == 16" in ref
