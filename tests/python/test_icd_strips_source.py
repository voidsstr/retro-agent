"""voodoo-cleanroom ICD 0.1.102 candidate: RETROGL_STRIPS, opt-in (fork retro3dfx-gl, branch
retro3dfx-0102-strips: src/mesa/drivers/glide/fxstrip.h, hooks in fxtris.c, fxsetup.c, fxapi.c,
fxdrv.h; clean-room lane, 2026-12-20).

fx_render_triangles_elts_batched sends every indexed GL_TRIANGLES chunk to Glide as
GR_TRIANGLES. With RETROGL_STRIPS on, the chunk is cut into runs by fxstrip.h's builder: chains of
triangles that share edges the way a strip's do go as GR_TRIANGLE_STRIP, the rest as lists, in
the chunk's order. tests/native/test_icd_strips.c proves the builder and the switch (fxstrip.h,
pinned here byte for byte); this file ties them to the TRUE source in the fork clone:

* the pin is the fork's fxstrip.h, and the header includes nothing (pure index arithmetic);
* the switch is read once per context with fxstrip_mode, and the setting and the totals are
  logged;
* OFF IS 0.1.101: with the strip block taken out, the batched renderer is 0.1.101-cull3's
  (fork c5ffa25) token for token - the list and RETROGL_CULL paths are untouched;
* the strip path runs only with the switch on and RETROGL_CULL off, builds each chunk with
  FX_ELT_CHUNK as its cap and static arrays sized for a chunk, and sends a strip run as
  GR_TRIANGLE_STRIP and a list run as GR_TRIANGLES;
* the table that holds the renderer is installed only at raster index 0 - no flat shading, so
  a strip's rotated triangles cannot show a different provoking vertex.

Skips loudly when no fork clone is at or after the change (icd_fork_history.STRIPS).
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
PIN = ROOT / "tests" / "native" / "fxstrip_pin.h"
BASE = "c5ffa25"   # ICD 0.1.101-cull3 candidate: the renderer the off path must be


def _glide_dir():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import icd_fork_history as ifh

    d, why = ifh.pick_clone(CANDIDATES, ifh.STRIPS, exists=lambda p: (p / "fxtris.c").is_file(),
                            probe=lambda p: (p / "fxstrip.h").is_file())
    if d is None:
        pytest.skip("no retro3dfx-gl clone at or after the RETROGL_STRIPS change (" + why + ") - "
                    "the ICD 0.1.102 RETROGL_STRIPS source checks did NOT run")
    return d


def _read(name):
    return (_glide_dir() / name).read_text(errors="replace")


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


def _tokens(src):
    return re.findall(r"[A-Za-z_]\w*|\d+\w*|\S", _code(src))


def test_the_pin_is_the_forks_header_and_the_header_includes_nothing():
    header = (_glide_dir() / "fxstrip.h").read_bytes()
    assert header == PIN.read_bytes(), \
        "tests/native/fxstrip_pin.h is not the fork's fxstrip.h byte for byte - copy it again"
    assert not re.search(r"^\s*#\s*include", header.decode("latin-1"), re.M), \
        "fxstrip.h must stay pure (the host test compiles it with no Mesa or Glide headers)"


def test_the_switch_is_read_once_and_the_setting_and_totals_are_logged():
    setup = _code(_read("fxsetup.c"))
    reads = re.findall(r'getenv\("RETROGL_STRIPS"\)', setup)
    assert len(reads) == 1, "RETROGL_STRIPS must be read in exactly one place"
    assert re.search(r'fxstrip_min\s*=\s*fxstrip_mode\(getenv\("RETROGL_STRIPS"\),\s*&fxstrip_known\)',
                     setup), "the switch is fxstrip_mode's answer, with its known flag"
    for f in ("fxtris.c", "fxapi.c", "fxdd.c", "fxvb.c", "fxddtex.c"):
        assert "RETROGL_STRIPS\")" not in _code(_read(f)), f"{f} reads RETROGL_STRIPS a second time"
    api = _code(_read("fxapi.c"))
    assert re.search(r'rgl_log\("strips: RETROGL_STRIPS=%d%s \(fxstrip.h\)', api), \
        "the setting is logged at context creation"
    assert re.search(r"if\s*\(fxstrip_min\)\s*rgl_log\(\"strip totals:", api), \
        "the totals are logged at exit when the switch was on"
    drv = _code(_read("fxdrv.h"))
    assert re.search(r"extern int fxstrip_min, fxstrip_known;", drv)


def test_off_is_the_0101_renderer_token_for_token():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fork_source_support as fss

    root = _glide_dir().parents[3]
    if not fss.has_ref(root, BASE):
        pytest.skip(f"{root} has no commit {BASE}: the off path was NOT compared with 0.1.101-cull3")
    base = _func(fss.show(root, BASE, "src/mesa/drivers/glide/fxtris.c"),
                 "fx_render_triangles_elts_batched")
    now = _func(_read("fxtris.c"), "fx_render_triangles_elts_batched")
    start = now.index("if (fxstrip_min && cm == FXCULL_DISABLE) {")
    stop = now.index("} else if (cm == FXCULL_DISABLE) {", start)
    off = now[:start] + now[stop + len("} else "):]
    assert _tokens(off) == _tokens(base), \
        "with the strip block taken out, the batched renderer must be 0.1.101-cull3's exactly"


def test_the_strip_path_runs_only_on_and_without_cull_and_sends_each_run_its_way():
    body = _code(_func(_read("fxtris.c"), "fx_render_triangles_elts_batched"))
    assert re.search(r"if\s*\(fxstrip_min && cm == FXCULL_DISABLE\)\s*\{", body), \
        "the strip path runs only with the switch on and RETROGL_CULL off"
    block = body[body.index("if (fxstrip_min && cm == FXCULL_DISABLE)"):
                 body.index("} else if (cm == FXCULL_DISABLE) {")]
    assert re.search(r"static unsigned sidx\[FX_ELT_CHUNK\];", block), "indices: one chunk"
    assert re.search(r"static fxstrip_run sruns\[FX_ELT_CHUNK / 3\];", block), "runs: one a triangle"
    assert re.search(r"fxstrip_build\(elt \+ j,\s*\(int\) \(n / 3\),\s*fxstrip_min,\s*FX_ELT_CHUNK,"
                     r"\s*sidx,\s*&nidx,\s*sruns\)", block), \
        "the builder gets the chunk's triangles, the switch's length and the pointer array's size"
    assert re.search(r"grDrawVertexArray\(GR_TRIANGLE_STRIP,\s*c,\s*ptrs\)", block), \
        "a strip run goes to Glide as GR_TRIANGLE_STRIP"
    assert re.search(r"grDrawVertexArray\(GR_TRIANGLES,\s*c,\s*ptrs\)", block), \
        "a list run goes to Glide as GR_TRIANGLES"
    assert re.search(r"const int c = sruns\[r\]\.strip \? sruns\[r\]\.count : 3 \* sruns\[r\]\.count;",
                     block), "a strip run is count vertices, a list run count triangles"
    assert "grDrawTriangle" not in block
    assert re.search(r"#define FX_ELT_CHUNK 768\b", _read("fxtris.c")), \
        "the static arrays are sized from FX_ELT_CHUNK; a change of it must be looked at here"


def test_the_renderer_is_installed_only_at_raster_index_0():
    src = _code(_read("fxtris.c"))
    assert re.search(r"fx_render_tab_elts\[GL_TRIANGLES\]\s*=\s*fx_render_triangles_elts_batched;", src)
    uses = re.findall(r"PrimTabElts\s*=\s*fx_render_tab_elts;", src)
    choose = _func(_read("fxtris.c"), "fxDDChooseRenderState")
    assert re.search(r"if \(index == 0\) \{\s*tnl->Driver\.Render\.PrimTabVerts = fx_render_tab_verts;"
                     r"\s*tnl->Driver\.Render\.PrimTabElts = fx_render_tab_elts;", _code(choose)), \
        "fx_render_tab_elts is chosen at index 0 only (no FX_FLAT_BIT)"
    # the one other site is RETROGL_LIGHTSPLIT's fx_tabs_index0 ("the render tables of index 0"),
    # used for a candidate, which fxDDChooseRenderState admits only without raster flags
    sites = [m.start() for m in re.finditer(r"PrimTabElts\s*=\s*fx_render_tab_elts;", src)]
    assert len(uses) == len(sites) == 2, "a new place installs fx_render_tab_elts: is it index 0?"
    tabs0 = _code(_func(_read("fxtris.c"), "fx_tabs_index0"))
    assert "PrimTabElts = fx_render_tab_elts;" in tabs0 and "rast_tab[0]" in tabs0
    assert re.search(r"lsCandidate = .*?!\(flags & \(ANY_FALLBACK_FLAGS \| ANY_RASTER_FLAGS",
                     _code(choose), re.S), "a light-split candidate has no raster flags (no flat shading)"
