"""voodoo-cleanroom ICD candidate 0.1.106-wbuf16: RETROGL_WBUFFER=1, the chip's W-buffer on a
16-bit depth, 16-bit colour context, OPT-IN (fork retro3dfx-gl, branch retro3dfx-0107-wbuf16,
a151e70 + the build tag 20d4630, on 0.1.106 88d45a2; clean-room lane, 2027-01-02, the user's
decision). Built, not yet on hardware (the capture step is
voodoo-cleanroom/vcr-kmd/evidence/perf_0102/wbuf16/).

tests/native/test_icd_wbuf16.c proves the switch, the applicability rule, the polygon-offset level
and the depth mapping over the pin; this file ties the pin and the rest of the switch to the branch:

* tests/native/fxwbuf_pin.h is the branch's fxwbuf.h byte for byte;
* fxcaps.h declares CAP 0 and 1 and RETROGL_DEFAULT:RETROGL_WBUFFER=0 (opt-in);
* the switch is read once with the others (fxsetup.c) and starts at the default (off);
* fxdd.c asks GR_DEPTHBUFFER_WBUFFER only when fxMesa->wbuffer, which fxapi.c sets from
  fxwb_applies AFTER the board open (Glide's depth bits are read back) and BEFORE
  fxDDInitFxMesaContext, and logs;
* fxSetupFog asks grDepthBufferMode again when the fog coordinate enters or leaves the layout -
  Glide decides the W-buffer's iterator (W, or float Z while GR_PARAM_FOG_EXT holds W) only inside
  that call (our h5 Glide gglide.c grDepthBufferMode reads state.vData.fogInfo.mode there);
* fxtris.c gives a W-mode polygon offset to the chip's bias (fxwb_offset_level) BEFORE the
  RETROGL_ZBIAS path - Mesa's template moves ooz, which a W-buffer never reads;
* past 88d45a2 the branch touches exactly these seven files, and the tag commit only the tag.

Reads the branch from this checkout's fork clone or the main tree's (voodoo-cleanroom/build/
retro3dfx-gl), whichever holds it; skips loudly when neither does.
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PIN = ROOT / "tests" / "native" / "fxwbuf_pin.h"
REF = "origin/retro3dfx-0107-wbuf16"
TIP = "20d4630"          # the commit 0.1.106-wbuf16's DLL (584e701b) was built from
SRC = "a151e70"          # the source change
BASE = "88d45a2"         # ICD 0.1.106
GL = "src/mesa/drivers/glide"
CHANGED = {f"{GL}/{f}" for f in ("fxapi.c", "fxcaps.h", "fxdd.c", "fxdrv.h", "fxsetup.c",
                                 "fxtris.c", "fxwbuf.h")}


def _clone():
    for cr in (ROOT / "voodoo-cleanroom", fss.MAIN_CR):
        root = cr / "build" / "retro3dfx-gl"
        if (root / ".git").exists() and fss.has_ref(root, REF) and fss.has_ref(root, TIP):
            return root
    pytest.skip(f"no retro3dfx-gl clone holds {REF} ({TIP}) - fetch it "
                f"(git fetch origin retro3dfx-0107-wbuf16:refs/remotes/{REF}); the ICD "
                f"0.1.106-wbuf16 RETROGL_WBUFFER source checks did NOT run")


def _show(path, ref=TIP):
    return fss.show(_clone(), ref, path)


def test_the_branch_holds_the_built_commit():
    root = _clone()
    assert fss.is_ancestor(root, TIP, REF), f"{REF} no longer contains {TIP}, the built commit"
    assert fss.is_ancestor(root, SRC, TIP) and fss.is_ancestor(root, BASE, SRC), \
        f"{TIP} does not sit on {SRC} on 0.1.106 ({BASE})"


def test_the_pin_is_the_branchs_header_byte_for_byte():
    assert PIN.read_bytes().decode("latin-1") == _show(f"{GL}/fxwbuf.h"), (
        "tests/native/fxwbuf_pin.h is not the branch's fxwbuf.h byte for byte - copy it again")


def test_the_switch_is_opt_in_and_declared():
    h = fss.strip_comments(_show(f"{GL}/fxwbuf.h"))
    assert "#define FXWB_DEFAULT FXWB_OFF" in h
    assert "fxdm_offon(e, known) == FXDM_ON ? FXWB_ON : FXWB_OFF" in h
    caps = _show(f"{GL}/fxcaps.h")
    for m in ("RETROGL_CAP:RETROGL_WBUFFER=0", "RETROGL_CAP:RETROGL_WBUFFER=1",
              "RETROGL_DEFAULT:RETROGL_WBUFFER=0"):
        assert f'"{m}",' in caps, m
    setup = _show(f"{GL}/fxsetup.c")
    assert "int fxwb_mode_cur = FXWB_DEFAULT, fxwb_known = 1;" in setup
    assert 'fxwb_mode_cur = fxwb_mode(getenv("RETROGL_WBUFFER"), &fxwb_known);' in setup


def test_the_depth_mode_follows_the_decision_made_after_the_open():
    dd = fss.strip_comments(_show(f"{GL}/fxdd.c"))
    assert ("grDepthBufferMode(fxMesa->wbuffer ? GR_DEPTHBUFFER_WBUFFER : GR_DEPTHBUFFER_ZBUFFER);"
            in dd)
    assert dd.count("grDepthBufferMode(") == 1
    old = fss.strip_comments(fss.show(_clone(), BASE, f"{GL}/fxdd.c"))
    assert "grDepthBufferMode(GR_DEPTHBUFFER_ZBUFFER);" in old   # 0.1.106: always Z
    api = _show(f"{GL}/fxapi.c")
    i_gbits = api.index("FxI32 gbits = FX_grGetInteger(GR_BITS_DEPTH);")
    i_dec = api.index("fxMesa->wbuffer = (GLboolean) (why == FXWB_USED);")
    i_init = api.index("if (!fxDDInitFxMesaContext(fxMesa)) {")
    assert i_gbits < i_dec < i_init, "the W-buffer must be decided after the open, before the init"
    assert re.search(r"fxwb_applies\(fxwb_mode_cur, \(int\) depthSize, \(int\) fxMesa->colDepth,\s+"
                     r"\(int\) gbits, \(int\) fxMesa->fsaa\)", api)
    assert 'rgl_log("wbuffer: RETROGL_WBUFFER=%d%s (fxwbuf.h)' in api
    assert '" [unknown value: 0 applies]"' in api[i_dec:i_dec + 800]


def test_fog_coordinate_layout_changes_reissue_the_depth_mode():
    setup = fss.strip_comments(_show(f"{GL}/fxsetup.c"))
    body = setup[setup.index("fxSetupFog(GLcontext * ctx)"):]
    body = body[:body.index("\nfxDDFogfv")]
    i_layout = body.rindex("grVertexLayout(GR_PARAM_FOG_EXT")
    i_re = body.index("grDepthBufferMode(GR_DEPTHBUFFER_WBUFFER);")
    assert i_layout < i_re, "the depth mode must be asked again after the fog layout is set"
    assert "if (fxMesa->wbuffer) {" in body
    assert "if (fe != fxMesa->wbFogExt) {" in body
    assert "fxMesa->wbFogExt = fe;" in body


def test_a_w_mode_offset_is_the_chips_bias_before_the_zbias_path():
    tris = fss.strip_comments(_show(f"{GL}/fxtris.c"))
    i_w = tris.index("if ((flags & DD_TRI_OFFSET) && fxMesa->wbuffer) {")
    i_z = tris.index("else if ((flags & DD_TRI_OFFSET) && fxzb_mode_cur == FXDM_ON")
    assert i_w < i_z
    w = tris[i_w:i_z]
    assert "fxwb_offset_level(ctx->Polygon.OffsetFactor, ctx->Polygon.OffsetUnits," in w
    assert "(flags & TRI_FALLBACK) != 0, &zlevel)" in w
    assert "zb = GL_TRUE;" in w and "flags &= ~DD_TRI_OFFSET;" in w and "fxwb_offsets++;" in w


def test_only_these_files_changed_and_the_tag_commit_is_the_tag():
    root = _clone()
    rc, out = fss._git(root, "diff", "--name-only", BASE, TIP)
    assert rc == 0
    assert set(out.decode().split()) == CHANGED
    rc, out = fss._git(root, "diff", "-U0", SRC, TIP)
    changed = [ln for ln in out.decode("latin-1").splitlines()
               if ln[:1] in "+-" and ln[:3] not in ("+++", "---")]
    assert changed == ['-static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.106]";',
                       '+static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.106-wbuf16]";']
