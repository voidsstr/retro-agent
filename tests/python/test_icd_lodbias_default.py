"""voodoo-cleanroom ICD 0.1.86: the forced LOD bias is OFF by default.

0.1.11 added a -0.5 "sharpening" LOD bias for the Voodoo3's bilinear + nearest
mip path and re-applied it at EVERY texture setup (src/mesa/drivers/glide/
fxsetup.c, both the two-TMU and the single-TMU block). On the Voodoo 5 6000 it
cost fill: an A/B/A on .124 (4 chips, 1024x768x32, vsync off, 2026-12-06,
evidence vcr-kmd/evidence/perf_1205/lodbias_ab) read RtCW 52.5 / 63.6 / 52.2
and Quake III 94.0 / 97.5 / 94.1 fps with -0.5 / 0 / -0.5. It also overwrote an
application's own GL_TEXTURE_LOD_BIAS_EXT (fxddtex.c fxDDTexEnv) at every setup.

Read from the TRUE source of the fork clone (gitignored; skips loudly when the
clone is absent). Old-buggy value: `: -0.5f;` as both defaults.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))


def _glide_dir():
    d = next((p for p in CANDIDATES if (p / "fxsetup.c").is_file()), None)
    if d is None:
        pytest.skip("retro3dfx-gl clone absent - the ICD LOD-bias default NOT checked")
    return d


def test_both_forced_bias_defaults_are_zero():
    src = (_glide_dir() / "fxsetup.c").read_text(encoding="latin-1")
    reads = re.findall(r'getenv\("FX_LOD_BIAS"\);\s*\n\s*(\w+)\s*=\s*e \? \(float\) atof\(e\) : ([-0-9.]+f);',
                       src)
    # ICD 0.1.93: ONE reader, fxForcedLodBias, serves the two-TMU and the
    # single-TMU block (it adds RETROGL_AA_LOD_BIAS, only while AA renders)
    assert len(reads) == 1, reads
    assert src.count("fxForcedLodBias(fxMesa)") == 2, "both blocks must ask the one reader"
    assert all(default == "0.0f" for _, default in reads), reads
    assert "-0.5f" not in src                          # the old default, anywhere


def test_a_zero_bias_writes_nothing_so_the_applications_bias_stands():
    d = _glide_dir()
    src = (d / "fxsetup.c").read_text(encoding="latin-1")
    # each block calls grTexLodBiasValue only for a non-zero forced value
    for var in ("fx_default_lodbias", "fx_default_lodbias1"):
        m = re.search(r"if \(" + var + r" != 0\.0f\)\s*\{?\s*\n\s*grTexLodBiasValue\(", src)
        assert m, var
    # and the application's own bias still reaches the TMUs
    tex = (d / "fxddtex.c").read_text(encoding="latin-1")
    assert re.search(r"if \(pname == GL_TEXTURE_LOD_BIAS_EXT\)[\s\S]{0,300}grTexLodBiasValue\(GR_TMU0, bias\);",
                     tex)
