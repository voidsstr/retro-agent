"""voodoo-cleanroom ICD 0.1.107: RETROGL_TRILINEAR=dither is the default (fork retro3dfx-gl,
branch retro3dfx-0107-trilin, 2a99f6b + the build tag 832dfc1, on 0.1.106 88d45a2; clean-room
lane, 2027-01-02, the user's decision). Built, not yet gated on hardware.

tests/native/test_icd_trilin_default.c proves the parser over its inputs against the pin; this
file ties the pin and the rest of the switch to the fork branch:

* tests/native/fxtrilin_pin.h is the branch's fxtrilin.h byte for byte;
* fxcaps.h declares RETROGL_DEFAULT:RETROGL_TRILINEAR=dither and still both CAP values (0, dither);
* fxtris.c starts fxtri_mode_cur at 1 (FXTRI_DITHER): a switch that is never read gives the default;
* fxdd.c still enables GR_ALLOW_MIPMAP_DITHER only in dither mode (cull3's fix), so 0 is the nearest
  mip level with no dither at all, as 0.1.106;
* fxapi.c's log names an unknown value as "dither applies";
* the change is the default and nothing else: past 88d45a2 the branch touches exactly these six
  files, and every .c keeps its line count and fxtri_mode its line (36) - the 0.1.106 PGO profile
  checks each function's source line, and a build that moved fxtri_mode was refused by gcc
  (perf_0102/icd0107trilin/README.md).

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
PIN = ROOT / "tests" / "native" / "fxtrilin_pin.h"
REF = "origin/retro3dfx-0107-trilin"
TIP = "832dfc1"          # the commit 0.1.107's DLLs were built from (the build tag on top)
BASE = "88d45a2"         # ICD 0.1.106
GL = "src/mesa/drivers/glide"
CHANGED = {f"{GL}/{f}" for f in ("fxapi.c", "fxcaps.h", "fxdd.c", "fxsetup.c", "fxtrilin.h", "fxtris.c")}


def _clone():
    for cr in (ROOT / "voodoo-cleanroom", fss.MAIN_CR):
        root = cr / "build" / "retro3dfx-gl"
        if (root / ".git").exists() and fss.has_ref(root, REF) and fss.has_ref(root, TIP):
            return root
    pytest.skip(f"no retro3dfx-gl clone holds {REF} ({TIP}) - fetch it "
                f"(git fetch origin retro3dfx-0107-trilin:refs/remotes/{REF}); the ICD 0.1.107 "
                f"RETROGL_TRILINEAR source checks did NOT run")


def _show(path, ref=TIP):
    return fss.show(_clone(), ref, path)


def test_the_branch_holds_the_built_commit():
    root = _clone()
    assert fss.is_ancestor(root, TIP, REF), f"{REF} no longer contains {TIP}, the commit 0.1.107 was built from"
    assert fss.is_ancestor(root, BASE, TIP), f"{TIP} does not descend from 0.1.106 ({BASE})"


def test_the_pin_is_the_branchs_header_byte_for_byte():
    assert PIN.read_bytes().decode("latin-1") == _show(f"{GL}/fxtrilin.h"), (
        "tests/native/fxtrilin_pin.h is not the branch's fxtrilin.h byte for byte - copy it again")


def test_the_header_says_the_default_is_the_dither():
    h = _show(f"{GL}/fxtrilin.h")
    assert "#define FXTRI_DEFAULT FXTRI_DITHER" in h
    assert "fxdm_onoff(e, known) == FXDM_ON ? FXTRI_DITHER : FXTRI_NEAREST" in h
    assert "fxdm_offon" not in fss.strip_comments(h), "the 0.1.106 opt-in parser is back"
    old = fss.show(_clone(), BASE, f"{GL}/fxtrilin.h")
    assert "fxdm_offon(e, known) == FXDM_ON" in old, "0.1.106's parser was the opt-in one"


def test_caps_declare_the_new_default_and_both_values():
    caps = _show(f"{GL}/fxcaps.h")
    assert '"RETROGL_DEFAULT:RETROGL_TRILINEAR=dither",' in caps
    assert "RETROGL_DEFAULT:RETROGL_TRILINEAR=0" not in caps
    assert '"RETROGL_CAP:RETROGL_TRILINEAR=0",' in caps
    assert '"RETROGL_CAP:RETROGL_TRILINEAR=dither",' in caps
    old = fss.show(_clone(), BASE, f"{GL}/fxcaps.h")
    assert '"RETROGL_DEFAULT:RETROGL_TRILINEAR=0",' in old


def test_the_mode_starts_at_the_default_and_the_dither_is_enabled_only_in_dither_mode():
    tris = _show(f"{GL}/fxtris.c")
    assert "int fxtri_mode_cur = 1, fxtri_known = 1;" in tris
    assert "int fxtri_mode_cur = 0," in fss.show(_clone(), BASE, f"{GL}/fxtris.c")
    dd = fss.strip_comments(_show(f"{GL}/fxdd.c"))
    assert "if (fxtri_mode_cur == FXTRI_DITHER)\n      grEnable(GR_ALLOW_MIPMAP_DITHER);" in dd
    # Mesa's own call stays under #if 0 ("do we want dither? It just looks bad..."); the gated one
    # is the only live one
    live = re.sub(r"#if 0\s+grEnable\(GR_ALLOW_MIPMAP_DITHER\);\s+#endif", "", dd)
    assert live != dd, "Mesa's #if 0 grEnable is gone - re-read fxdd.c"
    assert live.count("grEnable(GR_ALLOW_MIPMAP_DITHER)") == 1, "the dither must stay gated on the mode"
    setup = _show(f"{GL}/fxsetup.c")
    assert 'fxtri_mode_cur = fxtri_mode(getenv("RETROGL_TRILINEAR"), &fxtri_known);' in setup


def test_the_log_names_an_unknown_value_as_the_dither():
    api = _show(f"{GL}/fxapi.c")
    assert '" [unknown value: dither applies]"' in api
    assert "unknown value: 0 applies]\",\n         !fxMesa->HaveCmbExt" not in api


def test_only_the_default_changed_and_every_function_kept_its_line():
    root = _clone()
    rc, out = fss._git(root, "diff", "--name-only", BASE, TIP)
    assert rc == 0
    assert set(out.decode().split()) == CHANGED
    for f in CHANGED:
        if f.endswith(".c"):
            assert _show(f).count("\n") == fss.show(root, BASE, f).count("\n"), f"{f} changed its line count"

    def line_of(text):
        return next(i for i, ln in enumerate(text.splitlines(), 1) if ln.startswith("fxtri_mode(const char"))
    assert line_of(_show(f"{GL}/fxtrilin.h")) == line_of(fss.show(root, BASE, f"{GL}/fxtrilin.h")) == 36
    rc, out = fss._git(root, "diff", "-U0", f"{TIP}~1", TIP)
    changed = [ln for ln in out.decode("latin-1").splitlines() if ln[:1] in "+-" and ln[:3] not in ("+++", "---")]
    assert changed == ['-static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.106]";',
                       '+static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107]";']
