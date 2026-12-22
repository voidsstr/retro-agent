"""v2run.py --gl-dll: another 3dfx MiniGL build, staged beside quake2.exe under its own 8.3 name,
is checked as MiniGL and never replaces the game's own drivers (2026-12-21, Voodoo 2 lane,
voodoo-cleanroom/voodoo2/v2run.py gl_dll_stage, run_checks family).

Why it exists: the staged library carries four different MiniGL builds - 332ee07b (Quake II's own),
226edb25 (SiN), d3d7c67f (Half-Life, "MiniGL 1.45") and 4cfb7da7 (Kingpin and MOHAA, "1.48") - and
which is fastest on the P166 has never been measured, here or in any period source the research
found. The runner could only load the game's own 3dfxgl.dll.

What it must not do:
- stage a build as 3dfxgl/3dfxvgl/opengl32 (it would replace the game's own driver for the run,
  and a MiniGL named 3dfxvgl would be judged against the ICD's renderer string);
- accept a name COMMAND.COM and Quake II cannot use (gl_driver is LoadLibrary'd as <name>.dll
  and must be an 8.3 stem);
- lose the run's evidence: a staged build is judged as MiniGL ("3Dfx Interactive Voodoo(tm)",
  over glide2x.dll), so a run that drew with something else still says so.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
MINIGL = "3Dfx Interactive Voodoo(tm)"
VGL = "3Dfx/Voodoo2/2 TMUs/4 MB/stand-alone (Jan 17 2000)"


@pytest.fixture(scope="module")
def v2():
    sys.path.insert(0, str(V2))
    sys.path.insert(0, str(ROOT / "scripts" / "benchmarks"))
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("v2run", V2 / "v2run.py")
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:  # pragma: no cover
        pytest.skip(f"v2run.py does not import here ({e}) - NOT checked")
    return m


@pytest.fixture
def dll(tmp_path):
    p = tmp_path / "3dfxgl.dll"
    p.write_bytes(b"MZ" + bytes(126))
    return p


def test_no_gl_dll_stages_nothing(v2):
    assert v2.gl_dll_stage("3dfxgl", "") is None


def test_a_build_is_staged_under_its_own_name(v2, dll):
    name, data, src = v2.gl_dll_stage("mgl145", str(dll))
    assert name == "mgl145.dll"
    assert data[:2] == b"MZ"
    assert src == str(dll)


@pytest.mark.parametrize("bad", ["3dfxgl", "3dfxvgl", "opengl32", "glide2x", "glide3x", "ref_gl"])
def test_the_games_own_names_are_refused(v2, dll, bad):
    with pytest.raises(ValueError):
        v2.gl_dll_stage(bad, str(dll))


@pytest.mark.parametrize("bad", ["mgl1450xx", "MGL145", "1mgl", "mgl-145", "mgl 145", "", "m.dll"])
def test_a_name_that_is_not_a_fresh_83_stem_is_refused(v2, dll, bad):
    with pytest.raises(ValueError):
        v2.gl_dll_stage(bad, str(dll))


def test_a_file_that_is_not_a_dll_is_refused(v2, tmp_path):
    p = tmp_path / "notes.txt"
    p.write_bytes(b"not a PE")
    with pytest.raises(ValueError):
        v2.gl_dll_stage("mgl145", str(p))


def test_a_staged_build_is_judged_as_minigl(v2):
    # the run drew with the staged MiniGL over our glide2x, which traced: nothing to say
    assert v2.run_checks("mgl145", MINIGL, {"glide2x.dll": True, "mgl145.dll": True}, True, 240,
                         family="3dfxgl") == []


def test_the_other_minigl_builds_renderer_is_minigl(v2):
    # 226edb25, d3d7c67f and 4cfb7da7 print "Voodoo^2" (mgl1221 on .243, 2026-12-21): still a MiniGL
    assert v2.run_checks("mgl148", "3Dfx Interactive Voodoo^2(tm)",
                         {"glide2x.dll": True, "mgl148.dll": True}, True, 240, family="3dfxgl") == []


def test_quake2s_own_minigl_is_1_48_and_says_voodoo2_tm(v2):
    # without --gl-dll the game's own 3dfxgl.dll is 1.48 (4cfb7da7) since 2026-12-21
    # (stage-win9x.py Q2_MINIGL): its "Voodoo^2" is the expected string ...
    assert v2.run_checks("3dfxgl", "3Dfx Interactive Voodoo^2(tm)", {"glide2x.dll": True}, True,
                         240) == []
    # ... and a "Voodoo(tm)" there is 332ee07b, a Quake II tree not synced since the change
    got = v2.run_checks("3dfxgl", "3Dfx Interactive Voodoo(tm)", {"glide2x.dll": True}, True, 240)
    assert len(got) == 1 and "another driver drew" in got[0]


def test_a_staged_build_that_did_not_draw_says_so(v2):
    # 3dfxvgl's renderer string on a --gl-dll MiniGL run: another driver drew it
    got = v2.run_checks("mgl145", VGL, {"glide2x.dll": True, "mgl145.dll": True}, True, 240,
                        family="3dfxgl")
    assert len(got) == 1 and "another driver drew" in got[0]


def test_a_staged_build_whose_glide_never_ran_says_so(v2):
    # our glide2x staged, trace asked for, none came back: the numbers are another Glide's
    got = v2.run_checks("mgl145", MINIGL, {"glide2x.dll": True, "mgl145.dll": True}, True, None,
                        family="3dfxgl")
    assert len(got) == 1 and "glide2x.dll" in got[0]


def test_without_the_family_the_new_name_proves_nothing(v2):
    # the old call (no family) knows no renderer for "mgl145" and so cannot catch the wrong
    # driver - the reason --gl-dll runs pass the family
    assert v2.run_checks("mgl145", VGL, {"glide2x.dll": True}, True, 240) == []
