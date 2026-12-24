"""vcr-kmd Direct3D HAL: the surface handle table (2026-12-23).

The runtime names every surface with a small integer and the HAL keeps the
map (display/vcrdd_d3d.c handle_set/handle_get/handle_forget). It was a fixed
4096 slots; Counter-Strike: Source on de_dust2 names more than 6,000
surfaces, so on .124 every surface named after the table filled resolved to
nothing and the world drew white: 114 "surface handle table full" and 16,215
"texture N refused: surf 00000000" lines in one ring, handles 4717-6148
(vcr-kmd/evidence/perf_1223/css_v5). The table's logic is
include/vcr_htab.h, tested by tests/native/test_vcr_kmd_htab.c (it also
replays the old algorithm and asserts its refusals); this file pins how the
display DLL uses it.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"


def _read(rel):
    return (KMD / rel).read_text(encoding="latin-1")


def _code(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _fn(src, sig):
    i = src.index(sig)
    return src[i:src.index("\n}\n", i) + 3]


D3D = _read("display/vcrdd_d3d.c")
HT = _read("include/vcr_htab.h")


def test_the_fixed_table_is_gone():
    code = _code(D3D)
    assert '#include "../include/vcr_htab.h"' in D3D
    assert "MAX_HANDLES" not in code and "handle_ent" not in code
    assert "static handle_ent keep" not in code          # the 4096-entry rebuild copy
    assert re.search(r"#define HANDLES_BASE\s+4096\b", D3D)
    assert re.search(r"#define HANDLES_MAX\s+65536\b", D3D)
    assert "static vcr_hent g_h_base[HANDLES_BASE];" in D3D


def test_it_grows_into_session_pool_and_gives_it_back():
    alloc = _fn(D3D, "static void *h_alloc(")
    assert "EngAllocMem(FL_ZERO_MEMORY, bytes, VCRDD_TAG)" in alloc   # the table relies on zeroed memory
    assert "EngFreeMem(p)" in _fn(D3D, "static void h_free(")
    init = _fn(D3D, "static vcr_htab *ht(void)")
    assert "vcr_htab_init(&g_h, g_h_base, HANDLES_BASE, HANDLES_MAX, h_alloc, h_free, NULL)" in init
    # the header moves back into the static table once it holds everything
    settle = _fn(HT, "static void vcr_htab_settle(")
    assert "t->release(old, t->ctx)" in settle


def test_every_name_goes_through_the_table():
    assert "return (PDD_SURFACE_LOCAL)vcr_htab_get(ht(), l, h);" in _fn(
        D3D, "static PDD_SURFACE_LOCAL handle_get(")
    st = _fn(D3D, "static void handle_set(")
    assert "vcr_htab_set(t, l, h, s);" in st and "handle_log(t, h, cap, failed, refused);" in st
    # the three call sites that name, unname and drop a local are unchanged
    walk = _fn(D3D, "static void name_surface(")
    assert "handle_set(l, cur->lpSurfMore->dwSurfaceHandle, cur)" in walk
    assert "handle_forget(NULL, cur)" in walk
    assert "handle_forget(NULL, s);" in _fn(D3D, "void VcrDdD3dSurfaceGone(")
    assert "n = handle_forget(p->pDDLcl, NULL);" in _fn(D3D, "static DWORD APIENTRY Dd_DestroyDDLocal(")


def test_a_surface_goes_by_its_own_handle_then_by_a_sweep():
    fg = _code(_fn(D3D, "static ULONG handle_forget("))
    assert "return vcr_htab_remove_if(t, l, NULL);" in fg            # a whole DirectDraw local
    assert "vcr_htab_remove(t, s->lpSurfMore->dwSurfaceHandle, s)" in fg
    assert "s->lpSurfMore && s->lpSurfMore->dwSurfaceHandle" in fg   # no handle: never read it
    # the sweep runs only when the handle found nothing: no name outlives its surface
    assert "return n ? n : vcr_htab_remove_if(t, NULL, s);" in fg


def test_the_table_says_what_it_did_and_cannot_flood_the_ring():
    lg = _fn(D3D, "static void handle_log(")
    assert "VCR_EV_DD_D3D, 41," in lg and "VCR_EV_DD_D3D, 42," in lg and "VCR_EV_DD_D3D, 9," in lg
    # failures at 1, 2, 4, 8 ...: a pool that stays empty logs a handful of lines
    assert "!(t->grow_failed & (t->grow_failed - 1))" in lg
    assert "!(t->refused & (t->refused - 1))" in lg
    gone = _fn(D3D, "static void ctx_free(vcr_d3dctx *c)")
    assert "VCR_EV_DD_D3D, 43," in gone and "if (c->tex_refusals)" in gone
    cr = _fn(D3D, "static void compute_regs(vcr_d3dctx *c)")
    assert "if (c->tex_refusals++ < TEXREFUSE_LOGGED)" in cr
    assert cr.index("c->tex_refused = c->tex_handle;") < cr.index("if (c->tex_refusals++ < TEXREFUSE_LOGGED)")
    assert re.search(r"#define TEXREFUSE_LOGGED\s+32\b", D3D)
    assert "VCR_EV_DD_D3D, 44," in _fn(D3D, "static DWORD APIENTRY Dd_DestroyDDLocal(")


def test_the_new_codes_are_registered_and_used_once():
    ioh = _read("include/vcr_ioctl.h")
    # the pointer moved on past them: 45-50 went to G49's census (2026-12-23),
    # 51-52 to G49 part A and 53-54 to G49 part B (2026-12-24)
    assert "41-44: the surface handle table" in ioh and "next free 513 what 55" in ioh
    ev = _read("include/vcr_events.h")
    for what in ("41 handle table grew", "42 handle table could not grow",
                 "43 a context's texture refusals", "44 a DD local's surface names forgotten"):
        assert what in ev, what
    for what in (9, 41, 42, 43, 44):
        n = sum(len(re.findall(rf"VCR_EV_DD_D3D, {what},", _code(f.read_text(encoding="latin-1"))))
                for f in (KMD / "display").glob("*.c"))
        assert n == 1, what


def test_the_lines_fit_the_ring():
    # the ring keeps 95 characters; every %u given ten digits
    for what in (9, 41, 42, 43, 44):
        m = re.search(r"VCR_EV_DD_D3D, " + str(what) + r",[^\"]*?((?:\"[^\"]*\"\s*)+),", D3D, re.S)
        fmt = "".join(re.findall(r"\"([^\"]*)\"", m.group(1)))
        text = fmt.replace("%u", "4294967295")
        assert len(text) <= 95, (what, len(text), text)


def test_the_header_is_pure_and_keeps_a_free_slot():
    code = _code(HT)
    assert "#include <" not in code and "windows.h" not in code.lower()
    st = _fn(HT, "static int vcr_htab_set(")
    assert "if (t->live + 1 >= t->cap) {" in st          # the last free slot ends every probe
    assert (REPO / "tests" / "native" / "test_vcr_kmd_htab.c").exists()


def test_a_surface_that_leaves_the_table_leaves_every_context():
    """G42 Fix 1 and Fix 2 (2026-12-23, raised again by the table's review):
    prepare() flushes a context's cached bound-texture pointer (tex_surf0/1)
    BEFORE compute_regs looks the handle up again, and the flush writes the
    surface's dwReserved1 - so a destroyed surface must not stay cached, and a
    re-named bound handle must make the context recompute first."""
    code = _code(D3D)
    gone = _fn(code, "static void ctx_texture_gone(")
    assert "if (!c->in_use)" in gone
    for k in ("0", "1"):
        assert re.search(r"if \(c->tex_surf%s == s\) \{\s*c->tex_surf%s = NULL;\s*c->dirty = 1;" % (k, k), gone)
    # both ways a surface leaves the table: DdDestroySurface and the destroy notice
    assert "ctx_texture_gone(s);\n    handle_forget(NULL, s);" in _fn(code, "void VcrDdD3dSurfaceGone(")
    name = _fn(code, "static void name_surface(")
    assert re.search(r"if \(cur->lpGbl && !cur->lpGbl->fpVidMem\) \{\s*ctx_texture_gone\(cur\);"
                     r"\s*handle_forget\(NULL, cur\);", name)
    # a name or a notice for a bound handle: that context recomputes
    assert "ctx_handle_changed(l, cur->lpSurfMore->dwSurfaceHandle);" in name
    changed = _fn(code, "static void ctx_handle_changed(")
    assert "c->in_use && c->ddlcl == l" in changed
    assert "c->tex_handle == h || c->tex_handle1 == h" in changed
    assert "c->dirty = 1;" in changed
    # what Fix 1 relies on: a dirty context recomputes BEFORE the flush reads tex_surf0/1
    prep = _fn(code, "static BOOL prepare(")
    assert prep.index("if (c->dirty)\n            compute_regs(c);") < prep.index("flush_written(c, c->tex_surf0);")
