"""v56k_tune.set_cvars: the per-box game tuning edits the games' own config files.

Quake II writes CRLF; the first version of the line pattern ended at `$`
without allowing the CR, read every Quake II cvar as missing and would have
APPENDED a duplicate of each (caught by the dry run, 2026-10-02)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("v56k_tune", ROOT / "scripts" / "benchmarks" / "v56k_tune.py")
tune = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tune)


def test_crlf_lines_are_changed_in_place_and_keep_their_cr():
    text = 'set gl_ext_palettedtexture "1"\r\nset gl_texturemode "GL_LINEAR_MIPMAP_NEAREST"\r\n'
    new, ch = tune.set_cvars(text, tune.Q2)
    assert ch == [("gl_ext_palettedtexture", "1", "0"), ("gl_texturemode", "GL_LINEAR_MIPMAP_NEAREST", tune.TRILINEAR)]
    assert new == 'set gl_ext_palettedtexture "0"\r\nset gl_texturemode "GL_LINEAR_MIPMAP_LINEAR"\r\n'


def test_missing_cvar_is_appended_with_the_files_own_verb():
    new, ch = tune.set_cvars('seta r_picmip "2"\n', {"r_picmip": "0", "r_vertexLight": "0"})
    assert new == 'seta r_picmip "0"\nseta r_vertexLight "0"\n'
    new, _ = tune.set_cvars('set vid_ref "gl"\r\n', {"gl_texturemode": tune.TRILINEAR})
    assert new.endswith('set gl_texturemode "GL_LINEAR_MIPMAP_LINEAR"\r\n')


def test_a_tuned_file_changes_nothing():
    once, _ = tune.set_cvars('set gl_ext_palettedtexture "1"\r\n', tune.Q2)
    twice, ch = tune.set_cvars(once, tune.Q2)
    assert ch == [] and twice == once


def test_renderer_values_with_spaces_and_brackets_round_trip():
    r = tune.RENDERER_FMT.format(ver="0.1.82")
    text = 'seta r_lastValidRenderer "Mesa Glide v0.62 Voodoo5 6000 (tm) [voodoo-cleanroom 0.1.80]"\n'
    new, ch = tune.set_cvars(text, {"r_lastValidRenderer": r})
    assert new == f'seta r_lastValidRenderer "{r}"\n' and len(ch) == 1


def test_torque_prefs_are_edited_in_place():
    text = ('$pref::Video::resolution = "800 600 16";\r\n'
            '$pref::Video::disableVerticalSync = 1;\r\n'
            '$pref::Video::profiledRenderer = "Mesa Glide v0.62 Voodoo5 6000 (tm) [voodoo-cleanroom 0.1.80]";\r\n')
    want = {"$pref::Video::resolution": "1280 960 32", "$pref::Video::disableVerticalSync": "0",
            "$pref::Video::profiledRenderer": tune.RENDERER_FMT.format(ver="0.1.82"),
            "$pref::Video::safeModeOn": "1"}
    new, ch = tune.set_torque(text, want)
    assert '$pref::Video::resolution = "1280 960 32";\r\n' in new
    assert '$pref::Video::disableVerticalSync = "0";\r\n' in new
    assert '[voodoo-cleanroom 0.1.82]";\r\n' in new
    assert new.endswith('$pref::Video::safeModeOn = "1";\r\n') and len(ch) == 4
    again, ch2 = tune.set_torque(new, want)
    assert ch2 == [] and again == new


def test_tribes2_tuning_keeps_safe_mode_on():
    """safeModeOn makes Torque recreate its GL context on a resolution change;
    with 0, Tribes 2 kept a 640x480 context under a 1280x960 desktop, our
    kernel ended the Glide session at the mode set, and the screen stayed
    black (.124, 2026-10-02)."""
    assert tune.T2["$pref::Video::safeModeOn"] == "1"


def test_the_pinned_renderer_follows_the_icds_own_format(tmp_path):
    """0.1.83 moved the build tag to GL_VERSION, so the renderer string games
    remember stopped changing with every build. The pin must match the
    DEPLOYED ICD either way - a wrong pin is exactly the "new card" reset."""
    old = b"..Mesa %s v0.62 %s%s [voodoo-cleanroom 0.1.82]\x00.."
    new = b"..Mesa %s v0.62 %s%s\x00..1.2 Mesa..[voodoo-cleanroom 0.1.83]\x00"
    assert tune.renderer_from_dll(old) == "Mesa Glide v0.62 Voodoo5 6000 (tm) [voodoo-cleanroom 0.1.82]"
    assert tune.renderer_from_dll(new) == "Mesa Glide v0.62 Voodoo5 6000 (tm)" == tune.RENDERER_STABLE
    import pytest
    with pytest.raises(SystemExit):
        tune.renderer_from_dll(b"AmigaMerlin Mesa Glide v0.63")          # not ours
    with pytest.raises(SystemExit):
        tune.renderer_from_dll(b"Mesa %s v0.99 [voodoo-cleanroom 0.1.90]")   # a format it does not know


# --- texture compression (2026-12-15) -----------------------------------------
# The user's decision: "default to compressed, but allow me to change it in the
# 3dfx tool". Our ICD stores an S3TC/DXTn request as FXT1, Quake III +6%. The
# preset this replaces wrote r_ext_compressed_textures "0" into all seven id
# Tech 3 configs - and in Jedi Academy and SoF II SP that name does not exist.

def _row(suffix):
    hits = [w for p, w in tune.TUNING if p.lower().endswith(suffix.lower())]
    assert len(hits) == 1, (suffix, len(hits))
    return hits[0]


# config -> what its engine needs to ASK for compressed textures (None: a line
# the engine does not know, removed), read out of each binary on the share
TEXCOMP_WANT = {
    r"Quake3-TeamArena\baseq3\q3config.cfg": {"r_ext_compressed_textures": "1", "r_ext_compress_textures": None},
    r"\base\jaconfig.cfg": {"r_ext_compress_textures": "1", "r_ext_compressed_textures": None},
    r"\base\jampconfig.cfg": {"r_ext_compress_textures": "1", "r_ext_compressed_textures": None},
    r"\base\sof2sp.cfg": {"r_tf_solid_compressed": "GL_COMPRESSED_RGBA_DXT5",
                          "r_tf_alpha_compressed": "GL_COMPRESSED_RGBA_DXT5",
                          "r_ext_compressed_textures": None},
    r"\base\mp\sof2mp.cfg": {"r_ext_compressed_textures": "1"},
    r"\main\wolfconfig.cfg": {"r_ext_compressed_textures": "1"},
    r"\main\wolfconfig_mp.cfg": {"r_ext_compressed_textures": "1"},
    r"%APPDATA%\Quake3\baseq3\q3config.cfg": {"r_ext_compressed_textures": "1"},
    r"%APPDATA%\Quake3\missionpack\q3config.cfg": {"r_ext_compressed_textures": "1"},
}

# config -> the binary that reads it, in the staged library
TEXCOMP_EXE = {
    r"Quake3-TeamArena\baseq3\q3config.cfg": "Quake3-TeamArena/quake3.exe",
    r"\base\jaconfig.cfg": "JediAcademy/jasp.exe",
    r"\base\jampconfig.cfg": "JediAcademy/jamp.exe",
    r"\base\sof2sp.cfg": "SoldierOfFortune2/SoF2.exe",
    r"\base\mp\sof2mp.cfg": "SoldierOfFortune2/sof2mp.exe",
    r"\main\wolfconfig.cfg": "ReturnToCastleWolfenstein/WolfSP.exe",
    r"\main\wolfconfig_mp.cfg": "ReturnToCastleWolfenstein/WolfMP.exe",
    r"%APPDATA%\Quake3\baseq3\q3config.cfg": "Quake3-TeamArena/ioquake3.x86.exe",
    r"%APPDATA%\Quake3\missionpack\q3config.cfg": "Quake3-TeamArena/ioquake3.x86.exe",
}


def test_every_id_tech_3_config_asks_for_compressed_textures_by_its_own_engines_name():
    for suffix, want in TEXCOMP_WANT.items():
        row = _row(suffix)
        for name, value in want.items():
            assert name in row and row[name] == value, (suffix, name, row.get(name, "<absent>"))
    # the shared preset carries no compression name: each engine's comes from its table
    assert not any("compress" in k or k.startswith("r_tf_") for k in tune.Q3HQ)
    # and nothing asks for compression OFF any more
    for path, wanted in tune.TUNING:
        for k, v in wanted.items():
            if "compress" in k.lower() and v is not None:
                assert v != "0", (path, k)


def test_the_desktop_quake_iii_shortcuts_ioquake3_get_the_default_too(monkeypatch):
    """The user plays Quake III and Team Arena from the desktop shortcuts, and
    those run ioquake3 (FLEETGL.BAT on a box without a Voodoo 2), whose config
    is %APPDATA%\\Quake3\\<mod>\\q3config.cfg - .124's said "0" (ioquake3's own
    default) on both. Only compression: ioquake3 has no r_lastValidRenderer,
    and its other settings are its own. %APPDATA% is the agent's, asked on
    the box; anything but a path is not resolved (those rows are skipped)."""
    import asyncio
    for mod in ("baseq3", "missionpack"):
        assert _row(rf"%APPDATA%\Quake3\{mod}\q3config.cfg") == {"r_ext_compressed_textures": "1"}
    assert all(p.startswith(tune.APPDATA) for p, _ in tune.IOQ3)
    for out, want in ((r"C:\Documents and Settings\Administrator\Application Data" + "\r\n",
                       r"C:\Documents and Settings\Administrator\Application Data"),
                      ("%APPDATA%\r\n", None), ("", None), ("ERR timeout", None)):
        async def call(host, cmd, payload=None, raw=False, timeout=60, out=out):
            assert cmd == "EXEC cmd /c echo %APPDATA%"
            return out
        monkeypatch.setattr(tune, "call", call)
        assert asyncio.run(tune.resolve_appdata("x")) == want, out
    import inspect
    src = inspect.getsource(tune.amain)
    assert "path = path.replace(APPDATA, appdata)" in src and "%APPDATA% not resolved" in src


def test_a_name_the_engine_does_not_have_is_removed_whole():
    """None removes every line that sets the name, line ending and all, and
    only that name: r_ext_compress_textures is Jedi Academy's REAL switch."""
    text = ('seta r_picmip "0"\r\nseta r_ext_compressed_textures "0"\r\n'
            'seta r_ext_compress_textures "1"\r\nseta r_ext_compress_lightmaps "0"\r\n')
    new, ch = tune.set_cvars(text, tune.TC_RAVEN)
    assert new == 'seta r_picmip "0"\r\nseta r_ext_compress_textures "1"\r\nseta r_ext_compress_lightmaps "0"\r\n'
    assert ch == [("r_ext_compressed_textures", "0", None)]
    again, ch2 = tune.set_cvars(new, tune.TC_RAVEN)
    assert ch2 == [] and again == new
    q3, ch3 = tune.set_cvars(text, tune.TC_Q3)
    assert q3 == 'seta r_picmip "0"\r\nseta r_ext_compressed_textures "1"\r\nseta r_ext_compress_lightmaps "0"\r\n'
    assert ("r_ext_compress_textures", "1", None) in ch3
    tail, _ = tune.set_cvars('seta r_picmip "0"\nseta r_ext_compressed_textures "0"', {"r_ext_compressed_textures": None})
    assert tail == 'seta r_picmip "0"\n'                                   # the last line, no newline
    none, ch4 = tune.set_cvars('seta r_picmip "0"\n', {"r_ext_compressed_textures": None})
    assert ch4 == [] and none == 'seta r_picmip "0"\n'                    # absent: nothing to do


def test_sof2_sp_takes_its_compressed_slots_from_sof2_mp():
    """SoF2.exe has no on/off switch: an image the engine marks compressible
    is uploaded in r_tf_solid_compressed / r_tf_alpha_compressed, which default
    to the uncompressed GL_SOLID_FORMAT / GL_ALPHA_FORMAT (SoF2.exe's own
    Cvar_Get, 2026-12-15). SoF II MP ships both as GL_COMPRESSED_RGBA_DXT5."""
    text = 'seta r_tf_solid_compressed "GL_SOLID_FORMAT"\nseta r_tf_alpha_compressed "GL_ALPHA_FORMAT"\n'
    new, ch = tune.set_cvars(text, tune.TC_SOF2SP)
    assert new == ('seta r_tf_solid_compressed "GL_COMPRESSED_RGBA_DXT5"\n'
                   'seta r_tf_alpha_compressed "GL_COMPRESSED_RGBA_DXT5"\n')
    assert len(ch) == 2


def test_sof2_sp_full_quality_is_its_formats_not_names_it_does_not_have():
    """SoF2.exe has no r_texturebits and no r_vertexLight, so the preset's
    lines did nothing there (they are removed); SoF II SP's Voodoo5 profile
    (therest.pk3 scalability/card_voodoo5.cfg, run when the renderer changes)
    left its uncompressed, lightmap and cinematic formats at 16-bit
    GL_RGB5 / GL_RGBA4 - they get SoF II MP's own defaults, 32-bit."""
    row = _row(r"\base\sof2sp.cfg")
    assert row["r_texturebits"] is None and row["r_vertexLight"] is None
    assert {k: row[k] for k in ("r_tf_solid_uncompressed", "r_tf_alpha_uncompressed",
                                "r_tf_lightmap", "r_tf_cinematic")} == {
        "r_tf_solid_uncompressed": "GL_RGB8", "r_tf_alpha_uncompressed": "GL_RGBA8",
        "r_tf_lightmap": "GL_RGB8", "r_tf_cinematic": "GL_RGB8"}
    profile = ('seta r_texturebits "32"\nseta r_vertexLight "0"\nseta r_tf_solid_uncompressed "GL_RGB5"\n'
               'seta r_tf_alpha_uncompressed "GL_RGBA4"\nseta r_tf_lightmap "GL_RGB5"\n'
               'seta r_tf_cinematic "GL_RGB5"\n')
    new, _ = tune.set_cvars(profile, tune.SOF2SP_HQ)
    assert new == ('seta r_tf_solid_uncompressed "GL_RGB8"\nseta r_tf_alpha_uncompressed "GL_RGBA8"\n'
                   'seta r_tf_lightmap "GL_RGB8"\nseta r_tf_cinematic "GL_RGB8"\n')


LIB = "/mnt/retro-share/Files/Games-Library"


def test_every_name_the_tune_writes_is_in_that_games_own_binary():
    """The guard that would have caught the preset this replaces: a cvar the
    binary does not register is a line that does nothing - EVERY name, not
    only compression's (SoF2.exe has no r_texturebits and no r_vertexLight) -
    and a value the format table does not know is refused. A name the tune
    REMOVES must be one the engine does not have. Reads the staged binaries."""
    import os
    import pytest
    if not os.path.isdir(LIB):
        pytest.skip(f"SKIPPED LOUDLY: {LIB} is not mounted - the tune's cvar names were "
                    f"NOT checked against the games' own binaries")
    for suffix, rel in TEXCOMP_EXE.items():
        exe = os.path.join(LIB, rel)
        if not os.path.isfile(exe):
            pytest.skip(f"SKIPPED LOUDLY: {exe} absent - not checked")
        data = open(exe, "rb").read().lower()
        for name, value in _row(suffix).items():
            there = _has_string(data, name)
            if value is None:
                assert not there, f"{rel} DOES have {name} - removing it would undo a real setting"
            else:
                assert there, f"{rel} has no {name}: writing it does nothing"
                if isinstance(value, str) and value.startswith("GL_"):
                    assert _has_string(data, value), f"{rel} knows no format {value}"


def _has_string(data, s):
    """`s` as a whole C string in a binary (case-insensitive: `data` is
    lowercased) - ended by a NUL and not the tail of a longer identifier. The
    start is not always a NUL: WolfSP.exe keeps GL_LINEAR_MIPMAP_LINEAR right
    after a 0x80 byte."""
    import re
    return re.search(rb"(?<![a-z0-9_])" + re.escape(s.lower().encode()) + rb"\x00", data) is not None


def test_a_bench_keep_file_is_put_back_before_the_tune_and_removed(monkeypatch):
    """v56k_bench leaves <config>.v56kkeep while a run's settings are in the
    config; one still there is a run that never put them back. The tune puts
    the file back from it and removes it FIRST - tuning the leftovers would
    keep them, and the keep file left behind would have the next bench run
    restore the untuned copy over the tune. A torn one is never trusted."""
    import asyncio
    import re
    bench = tune._bench()
    cfg = r"C:\Games\Quake3-TeamArena\baseq3\q3config.cfg"
    keep = cfg + bench.KEEP_SUFFIX
    own = b'seta r_mode "4"\r\nseta r_ext_compressed_textures "1"\r\n'

    def box(files):
        calls = []

        async def call(host, cmd, payload=None, raw=False, timeout=60):
            calls.append(cmd)
            m = re.match(r'EXEC cmd /c if exist "(.+?)" \(echo V56K-KEEP-PRESENT\)', cmd)
            if m:
                return "V56K-KEEP-PRESENT" if m.group(1) in files else "V56K-KEEP-ABSENT"
            m = re.match(r'EXEC cmd /c del /f /q "(.+)"$', cmd)
            if m:
                files.pop(m.group(1), None)
                return ""
            if cmd.startswith("UPLOAD "):
                files[cmd[7:]] = payload
                return b"OK" if raw else "OK"
            if cmd.startswith("DOWNLOAD "):
                got = files.get(cmd[9:], b"Cannot open file")
                return got if raw else got.decode("latin-1")
            raise AssertionError(cmd)
        return call, calls

    def run(files, dry=False):
        call, calls = box(files)
        monkeypatch.setattr(tune, "call", call)
        return asyncio.run(tune.put_back_bench_keep("x", cfg, dry, bench)), calls

    files = {cfg: b'seta r_mode "-1"\r\nseta r_ext_compressed_textures "0"\r\n',
             keep: bench.keep_blob("q3config.cfg", own)}
    assert run(files)[0] == (True, None) and files == {cfg: own}
    # a dry run writes nothing and tunes what the file would hold
    files = {cfg: b"run", keep: bench.keep_blob("q3config.cfg", own)}
    got, calls = run(files, dry=True)
    assert got == (True, own) and files[cfg] == b"run" and keep in files
    assert not [c for c in calls if c.startswith(("UPLOAD", "EXEC cmd /c del"))]
    # torn: not trusted, nothing written, the config not tuned
    files = {cfg: b"run", keep: bench.keep_blob("q3config.cfg", own)[:-4]}
    assert run(files)[0] == (False, None) and files[cfg] == b"run" and keep in files
    # a config that was not there before the run: removed again, not tuned
    files = {cfg: b"run", keep: bench.keep_blob("q3config.cfg", None)}
    assert run(files)[0] == (False, None) and files == {}
    # no keep file: one look, go on
    files = {cfg: own}
    got, calls = run(files)
    assert got == (True, None) and len(calls) == 1
    import inspect
    src = inspect.getsource(tune.amain)
    assert src.index("await put_back_bench_keep(") < src.index('f"DOWNLOAD {path}"')
