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


# ---- mglx (WP10, docs/v2-minigl-plan.md 4.4, 5.3, 6.5): known by its RT_VERSION ----------------
# mglx's personalities print 3dfx's renderer strings byte for byte (DN2), so "Voodoo(tm)" cannot
# tell it from 332ee07b. v2run.py reads the staged file's VS_VERSIONINFO instead (ProductName mglx,
# FileVersion 0.1.N.0) and holds the run to the log that version writes.
import json  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import struct  # noqa: E402
import subprocess  # noqa: E402


def _node(key, value=b"", vtype=0, children=(), vlen=None):
    """one VS_VERSIONINFO node: wLength, wValueLength, wType, szKey, padding, Value, padding,
    Children - each child padded to 32 bits, as windres lays them out"""
    k = key.encode("utf-16-le") + b"\0\0"
    head = 6 + len(k)
    body = b"\0" * ((-head) % 4) + value
    if children:
        body += b"\0" * ((-(head + len(body))) % 4)
        for c in children:
            body += c + b"\0" * ((-len(c)) % 4)
    total = head + len(body)
    return struct.pack("<HHH", total, len(value) if vlen is None else vlen, vtype) + k + body


def _string(name, text):
    v = (text + "\0").encode("utf-16-le")
    return _node(name, v, 1, vlen=len(text) + 1)


def version_dll(product, fixed=(0, 1, 7, 0), file_version="0.1.7.0", lead=b"MZ" + bytes(301)):
    ms, ls = (fixed[0] << 16) | fixed[1], (fixed[2] << 16) | fixed[3]
    ffi = struct.pack("<13I", 0xFEEF04BD, 0x10000, ms, ls, ms, ls, 0x3F, 0, 4, 2, 0, 0, 0)
    table = _node("040904B0", children=[_string("FileDescription", "a test DLL"),
                                        _string("FileVersion", file_version),
                                        _string("ProductName", product)], vtype=1)
    sfi = _node("StringFileInfo", children=[table], vtype=1)
    vfi = _node("VarFileInfo", children=[_node("Translation", struct.pack("<HH", 0x409, 1200))], vtype=1)
    return lead + _node("VS_VERSION_INFO", ffi, 0, children=[sfi, vfi]) + bytes(64)


def test_mglx_is_known_by_its_rt_version_not_its_name(v2):
    assert v2.mglx_version(version_dll("mglx")) == "mglx 0.1.7"
    # the version is the FIXED file version's first three fields: 0.1.12 is not 0.1.1
    assert v2.mglx_version(version_dll("mglx", (0, 1, 12, 0), "0.1.12.0")) == "mglx 0.1.12"
    # an odd file offset changes nothing: the nodes align from the node, not the file
    assert v2.mglx_version(version_dll("mglx", lead=b"MZ" + bytes(302))) == "mglx 0.1.7"
    # another product's resource, none at all, or a near miss is not mglx
    assert v2.mglx_version(version_dll("3Dfx Interactive OpenGL")) is None
    assert v2.mglx_version(version_dll("mglx2")) is None
    assert v2.mglx_version(b"MZ" + bytes(4000)) is None
    fixed, strings = v2.version_info(version_dll("mglx"))
    assert fixed == (0, 1, 7, 0) and strings["ProductName"] == "mglx" and strings["FileVersion"] == "0.1.7.0"


def test_a_real_windres_resource_reads_the_same(v2, tmp_path):
    # the layout above is ours; windres's is the one mglx.rc will be built with
    windres, cc = shutil.which("i686-w64-mingw32-windres"), shutil.which("i686-w64-mingw32-gcc")
    if not windres or not cc:
        pytest.skip("mingw windres/gcc absent - the real RT_VERSION layout NOT checked")
    (tmp_path / "v.rc").write_text(
        '1 VERSIONINFO\nFILEVERSION 0,1,9,0\nPRODUCTVERSION 0,1,9,0\nBEGIN\n BLOCK "StringFileInfo"\n'
        ' BEGIN\n  BLOCK "040904B0"\n  BEGIN\n'
        '   VALUE "FileDescription", "mglx - open MiniGL for the Voodoo 2 (Glide 2)"\n'
        '   VALUE "FileVersion", "0.1.9.0"\n   VALUE "ProductName", "mglx"\n'
        '   VALUE "LegalCopyright", "MIT"\n  END\n END\n BLOCK "VarFileInfo"\n BEGIN\n'
        '  VALUE "Translation", 0x409, 1200\n END\nEND\n')
    (tmp_path / "d.c").write_text("int mglx_test_symbol;\n")
    subprocess.run([windres, str(tmp_path / "v.rc"), "-O", "coff", "-o", str(tmp_path / "v.o")], check=True)
    subprocess.run([cc, "-shared", "-o", str(tmp_path / "d.dll"), str(tmp_path / "d.c"), str(tmp_path / "v.o")],
                   check=True)
    data = (tmp_path / "d.dll").read_bytes()
    assert v2.mglx_version(data) == "mglx 0.1.9"
    assert v2.version_info(data)[1]["FileDescription"] == "mglx - open MiniGL for the Voodoo 2 (Glide 2)"


def test_the_3dfx_minigl_builds_are_not_mglx(v2):
    # the four 3dfx builds the plans stage (out/minigl, gitignored): none may pass for mglx
    have = sorted((V2 / "out" / "minigl").glob("*.dll")) if (V2 / "out" / "minigl").is_dir() else []
    if not have:
        pytest.skip("voodoo2/out/minigl absent - the 3dfx builds NOT checked")
    for p in have:
        assert v2.mglx_version(p.read_bytes()) is None, p.name


def test_the_built_mglx_carries_its_version(v2):
    dll = ROOT / "voodoo-cleanroom" / "minigl" / "out" / "mglx.dll"
    if not dll.is_file():
        pytest.skip("minigl/out/mglx.dll not built - its RT_VERSION NOT read")
    assert re.fullmatch(r"mglx 0\.1\.\d+", v2.mglx_version(dll.read_bytes()) or ""), \
        "v2run.py would not know the built mglx.dll for mglx"


# ---- --pin: the plan 6.5 renderer cvars, where an early +set acts ------------------------------

PLAN_PINS = {"gl_ext_multitexture": "1", "gl_ext_palettedtexture": "1", "gl_ext_swapinterval": "1",
             "gl_ext_compiled_vertex_array": "1", "gl_ext_pointparameters": "1", "gl_vertex_arrays": "0",
             "gl_finish": "0", "gl_texturemode": "GL_LINEAR_MIPMAP_NEAREST",
             "gl_texturealphamode": "default", "gl_texturesolidmode": "default", "gl_modulate": "1",
             "gl_shadows": "0"}


def test_the_pins_are_the_plans_twelve(v2):
    assert dict(v2.MGLX_PINS) == PLAN_PINS and len(v2.MGLX_PINS) == 12
    assert "vid_gamma" not in dict(v2.MGLX_PINS)     # left alone (CLUT only)


def test_the_pins_cannot_go_on_the_command_line(v2):
    # why --pin exists: as --cvar the twelve make a game line COMMAND.COM would cut
    line = "quake2.exe " + v2.game_args("mglx", 3, [("s_initsound", "0")] + list(v2.MGLX_PINS))
    assert len(line) > 126
    with pytest.raises(ValueError, match="127"):
        v2.run_bat("E:\\GAMES\\Quake2Win9x", "quake2.exe", line[len("quake2.exe "):], None, "", "", [])


@pytest.mark.parametrize("bad", ["gl_finish", "=1", "1gl=1", 'gl_finish="1"', "gl_finish=1;quit",
                                 "gl_finish=", "gl_finish= 1", "gl_finish=1\r\nquit", "gl finish=1"])
def test_a_pin_a_config_line_cannot_carry_is_refused(v2, bad):
    with pytest.raises(ValueError):
        v2.pin_spec(bad)


def test_a_pin_is_name_and_value(v2):
    assert v2.pin_spec("gl_texturemode=GL_LINEAR_MIPMAP_NEAREST") == ("gl_texturemode", "GL_LINEAR_MIPMAP_NEAREST")


def exec_cfg(files, name, cv):
    """Quake II's exec, as far as config files go: set lines in order, exec inserts the file there"""
    for line in files.get(name, b"").decode("latin-1").splitlines():
        line = line.split("//", 1)[0].strip()
        m = re.match(r'set\s+(\S+)\s+"?([^"]*)"?', line)
        if m:
            cv[m.group(1)] = m.group(2)
        elif line.startswith("exec "):
            exec_cfg(files, line.split()[1], cv)
    return cv


def test_the_pins_land_after_everything_config_cfg_says(v2):
    box = b'// generated by quake, do not modify\r\nbind w "+forward"\r\nset gl_ext_multitexture "0"\r\n' \
          b'set gl_texturemode "GL_LINEAR_MIPMAP_LINEAR"\r\nset gl_driver "3dfxgl"\r\n'
    pinned = v2.pinned_config(box)
    assert pinned.startswith(box), "the box's own config.cfg runs whole, first"
    files = {"config.cfg": pinned, v2.PINS_CFG: v2.pins_cfg(v2.MGLX_PINS)}
    cv = exec_cfg(files, "config.cfg", {})
    assert {k: cv[k] for k in PLAN_PINS} == PLAN_PINS
    assert cv["gl_driver"] == "3dfxgl"                  # the rest of config.cfg still applies
    # the wrong order - pins first, config.cfg after - is the bug the end placement prevents
    wrong = exec_cfg({"config.cfg": v2.pins_cfg(v2.MGLX_PINS) + box}, "config.cfg", {})
    assert wrong["gl_ext_multitexture"] == "0" and wrong["gl_texturemode"] == "GL_LINEAR_MIPMAP_LINEAR"


def test_a_config_with_no_final_newline_still_gets_its_own_exec_line(v2):
    pinned = v2.pinned_config(b'set gl_finish "1"')
    lines = pinned.decode().split("\r\n")
    assert lines[0] == 'set gl_finish "1"' and "exec " + v2.PINS_CFG in lines
    # glued on, the comment would end the set line and the exec would never be its own command
    assert b'"1"// v2run' not in pinned
    assert v2.pinned_config(None).decode().split("\r\n")[-2] == "exec " + v2.PINS_CFG


def test_config_cfg_must_fit_quake2s_command_buffer(v2):
    args = v2.game_args("mglx", 3, [("s_initsound", "0")])
    assert v2.config_fits(v2.pinned_config(b"x" * 7000), args)
    assert not v2.config_fits(v2.pinned_config(b"x" * 8100), args)   # exec would drop it whole


def test_the_pins_are_confirmed_from_quake2s_rewrite(v2):
    rewrite = ("// generated by quake, do not modify\r\n"
               + "".join('set %s "%s"\r\n' % kv for kv in v2.MGLX_PINS) + 'set gl_driver "mglx"\r\n').encode()
    assert v2.pin_checks(v2.MGLX_PINS, rewrite) == []
    held = rewrite.replace(b'set gl_finish "0"', b'set gl_finish "1"')
    got = v2.pin_checks(v2.MGLX_PINS, held)
    assert len(got) == 1 and "gl_finish=0 (config.cfg says 1)" in got[0]
    # no rewrite (no clean quit) or no file: nothing confirms them - never read as "held"
    assert "missing" in v2.pin_checks(v2.MGLX_PINS, None)[0]
    assert "still ours" in v2.pin_checks(v2.MGLX_PINS, v2.pinned_config(rewrite))[0]
    assert v2.pin_checks((), None) == []


# ---- the plans: plans/mglx_{m1load,shot,gate}.json ---------------------------------------------

MGLX_PLANS = ("mglx_m1load", "mglx_shot", "mglx_gate")
ARM_A = ["--gl-driver", "mgl332", "--gl-dll", "out/minigl/q2_3dfxgl.dll"]
ARM_B = ["--gl-driver", "mglx", "--gl-dll", "../minigl/out/mglx.dll"]
ARM_M = ["--gl-driver", "mgl148", "--gl-dll", "out/minigl/mgl148.dll"]     # Kingpin's MiniGL 1.48 (4cfb7da7)
HOLD_B = ["MGLX_TRANSPORT=0", "FX_V2_CMD_TRANSPORT=0"]                   # step B by the plan (2026-12-23)


def plan(name):
    return json.loads((V2 / "plans" / (name + ".json")).read_text())


def opts(args, flag):
    return [args[i + 1] for i, x in enumerate(args[:-1]) if x == flag]


def arm_of(args):
    if args[:4] == ARM_A:
        return "A"
    if args[:4] == ARM_B:
        return "B"
    if args[:4] == ARM_M:
        return "M"
    return None


@pytest.mark.parametrize("name", MGLX_PLANS)
def test_both_arms_of_every_plan_carry_the_same_pins(v2, name):
    p = plan(name)
    arms = {"A": [], "B": [], "M": []}
    for c in p["cells"][:-1]:
        a = arm_of(c["args"])
        assert a, (name, c["label"], "every cell but z_restore is an arm")
        pins = dict(v2.pin_spec(x) for x in opts(c["args"], "--pin"))
        assert pins == PLAN_PINS, (name, c["label"])
        assert len(opts(c["args"], "--pin")) == 12      # not one twice
        arms[a].append(pins)
    assert arms["A"] and arms["B"] and all(x == arms["A"][0] for x in arms["A"] + arms["B"])


@pytest.mark.parametrize("name", MGLX_PLANS)
def test_every_plan_is_v2batch_json_and_ends_with_z_restore(v2, name):
    text = (V2 / "plans" / (name + ".json")).read_text()
    p = json.loads(text)
    # the review of 2026-12-23: a step B plan, the md5 of every file it stages, the box it leaves
    assert list(p) == ["name", "why", "step", "md5", "box_final", "common", "cells"] and p["name"] == name
    assert p["step"] == "B" and p["box_final"]["glide2x.dll"] == "cff8df2dc0681bf6608c34b6b32f42da"
    assert text == json.dumps(p, indent=1), "the layout v2batch.py writes plan.json in"
    assert p["common"] == ["--game-dir", "E:\\GAMES\\Quake2Win9x"]
    z = p["cells"][-1]
    assert z["label"] == "z_restore" and z["timing"] is False
    assert z["args"][:2] == ["--gl-driver", "3dfxgl"] and "--gl-dll" not in z["args"] and "--pin" not in z["args"]
    assert [c["label"] for c in p["cells"]].count("z_restore") == 1
    labels = [c["label"] for c in p["cells"]]
    assert len(set(labels)) == len(labels)
    # v2batch.py finds a cell's run folder by "_<label>" at the end of its name
    assert not [a for a in labels for b in labels if a != b and a.endswith("_" + b)]


@pytest.mark.parametrize("name", MGLX_PLANS)
def test_every_cell_fits_command_com_and_stages_one_glide(v2, name):
    for c in plan(name)["cells"]:
        args = plan(name)["common"] + c["args"]
        cv = [tuple(x.split("=", 1)) for x in opts(args, "--cvar")]
        mode = (opts(args, "--mode") or ["640x480"])[-1]
        w, h = (int(x) for x in mode.split("x"))
        game = "quake2.exe " + v2.game_args(opts(args, "--gl-driver")[-1], v2.Q2_MODES[(w, h)], cv)
        assert len(game) <= 126, (c["label"], len(game))
        assert opts(args, "--dll") == ["out/glide2x_v2.dll"] and opts(args, "--dll3") == ["keep"], c["label"]
        if arm_of(c["args"]):
            sound = opts(args, "--cvar")
            assert sound in (["s_initsound=0"], ["s_khz=22", "s_primary=0"]), c["label"]


def test_the_m1load_plan_is_one_cell_per_arm(v2):
    cells = plan("mglx_m1load")["cells"]
    assert [arm_of(c["args"]) for c in cells] == ["A", "B", None]
    assert all(c["timing"] is False and "--shots" not in c["args"] for c in cells)


def test_the_gate_plan_is_a_warmup_abbaabbaab_and_a_sound_pair(v2):
    # A B with the extra arm M (2026-12-23): A B M M B A A B M M B A A B M, then B A M with sound
    cells = plan("mglx_gate")["cells"]
    seq = [(arm_of(c["args"]), c.get("timing", True), opts(c["args"], "--cvar")) for c in cells[:-1]]
    assert seq[0] == ("A", False, ["s_initsound=0"])
    assert "".join(a for a, t, s in seq[1:16]) == "ABMMBAABMMBAABM"
    assert all(t is True and s == ["s_initsound=0"] for _, t, s in seq[1:16])
    assert [(a, t, s) for a, t, s in seq[16:]] == [("B", True, ["s_khz=22", "s_primary=0"]),
                                                   ("A", True, ["s_khz=22", "s_primary=0"]),
                                                   ("M", True, ["s_khz=22", "s_primary=0"])]
    assert all("--shots" not in c["args"] and "--mode" not in c["args"] for c in cells)
    assert "--reboot" in plan("mglx_gate")["why"]


def test_the_shot_plan_has_the_five_windows(v2):
    cells = plan("mglx_shot")["cells"][:-1]
    want = [("140-160", [], "640x480"), ("340-365", [], "640x480"), ("540-565", [], "640x480"),
            ("245-276", ["FX_GLIDE_NO_SPLASH=1"], "640x480"), ("340-365", [], "800x600")]
    assert len(cells) == 4 * len(want)
    for i, (rng, env, mode) in enumerate(want):
        lo, hi = (int(x) for x in rng.split("-"))
        group = cells[4 * i:4 * i + 4]
        assert [arm_of(c["args"]) for c in group] == ["A", "B", "A", "B"], rng   # r1 m1 r2 m2
        for c in group:
            assert c["timing"] is False and opts(c["args"], "--cvar") == ["s_initsound=0"]
            assert opts(c["args"], "--shots") == [",".join(map(str, range(lo, hi + 1)))], c["label"]
            want_env = env + (HOLD_B if arm_of(c["args"]) == "B" else [])
            assert opts(c["args"], "--env") == want_env and (opts(c["args"], "--mode") or ["640x480"]) == [mode]


@pytest.mark.parametrize("name", MGLX_PLANS)
def test_every_mglx_cell_holds_itself_at_step_b(v2, name):
    """the review of 2026-12-23 (R2 1): the plan does not lean on cff8df2d lacking the transport -
    every mglx cell sets both switches, which v2run.step_b_by_env reads as step B"""
    for c in plan(name)["cells"]:
        if arm_of(c["args"]) == "B":
            env = opts(c["args"], "--env")
            assert [e for e in env if e in HOLD_B] == HOLD_B, (name, c["label"])
            assert v2.step_b_by_env([tuple(e.split("=", 1)) for e in env]), (name, c["label"])


def test_the_332ee07b_arm_is_quake2s_own_minigl(v2):
    p = V2 / "out" / "minigl" / "q2_3dfxgl.dll"
    if not p.is_file():
        pytest.skip("voodoo2/out/minigl/q2_3dfxgl.dll absent - its md5 NOT checked")
    import hashlib
    assert hashlib.md5(p.read_bytes()).hexdigest() == "332ee07bf420eae26476223be1cbab1d"
