#!/usr/bin/env python3
"""
v56k_tune.py - apply the per-box game tuning for .124 (Voodoo 5 6000, our
clean-room stack, Athlon XP 2 GHz) to the games' OWN config files.

Every file here is per-box state the game writes itself - none of them is in
the staged library (checked 2026-10-02), so GAMESYNC never puts them back, and
a re-image loses them: re-run this afterwards. Re-run it after every ICD
update as well: id Tech 3 games remember the GL renderer string in
r_lastValidRenderer, our ICD's string carries its build number, and a game that
sees a "new card" resets its graphics to the low "recommended" preset (found
2026-10-02: RtCW at r_picmip 2 with vertex lighting, SoF2 at r_picmip 3 behind
a "New Video card detected" box). This script writes r_lastValidRenderer from
the ICD that is actually deployed. From ICD 0.1.83 the build tag is in
GL_VERSION and the renderer string is the same for every build, so after one
re-run on 0.1.83 a later ICD update no longer resets these games.

Since 2026-12-15 every id Tech 3 title here ASKS FOR COMPRESSED TEXTURES, each
by its own engine's switch (see TC_ID / TC_RAVEN / TC_SOF2SP): the user's
decision, after Quake III measured +6% with our ICD storing S3TC as FXT1. That
includes the desktop's "Quake III Arena" and "Team Arena" shortcuts, which run
ioquake3 with its config in %APPDATA% (IOQ3, resolved through the agent). The
3dfx Control Panel's Texture compression row is where that is switched back to
full quality (RETROGL_TEXCOMPRESS, read by ICD 0.1.89+).

The V5 bench does not undo this: v56k_bench.py (and v56k_shots, v56k_repro_q3)
keeps each config its Quake III / RtCW runs write - q3config.cfg, the
fleetres.cfg the staged autoexec execs, wolfconfig_mp.cfg, wolfconfig.cfg -
and puts it back byte for byte after every run, read back, with a keep file
(<config>.v56kkeep) on the box until it is back. A keep file this script finds
is a bench run that never got that far: the file is restored from it, and the
keep file removed, before it is tuned. benchmark_runner.py's Quake III puts the
player's q3config.cfg back the same way. NOT covered: lan_check.py --cvar - a
value it sets stays in the game's config.

Idempotent: a value already right is not rewritten. Each file is backed up
once, beside itself, as <name>.pretune, before its first change. The answer
says, per file, what changed - "0 changed" on a tuned box.

    python3 scripts/benchmarks/v56k_tune.py --host 192.168.1.124 [--dry-run]
"""
import argparse
import asyncio
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from client.retro_protocol import RetroConnection  # noqa: E402

SECRET = "retro-agent-secret"
G = r"C:\Games"
TRILINEAR = "GL_LINEAR_MIPMAP_LINEAR"
# the renderer string is built at run time from Glide's board name; the build
# tag comes from the deployed DLL (see renderer_string)
RENDERER_FMT = "Mesa Glide v0.62 Voodoo5 6000 (tm) [voodoo-cleanroom {ver}]"   # ICD <= 0.1.82
RENDERER_STABLE = "Mesa Glide v0.62 Voodoo5 6000 (tm)"                          # ICD >= 0.1.83
RENDERER = object()       # placeholder value: "the deployed ICD's renderer string"

# Quake II engine: full-colour textures instead of the 8-bit paletted upload,
# trilinear filtering. Their config.cfg uses `set`.
Q2 = {"gl_ext_palettedtexture": "0", "gl_texturemode": TRILINEAR}
# id Tech 3: the full-quality preset - full-size 32-bit textures, lightmaps,
# trilinear. Texture compression is per engine (below).
Q3HQ = {"r_picmip": "0", "r_texturebits": "32", "r_colorbits": "32", "r_vertexLight": "0",
        "r_textureMode": TRILINEAR, "r_subdivisions": "4",
        "r_lastValidRenderer": RENDERER}

# TEXTURE COMPRESSION: ON, by the user's decision (2026-12-15: "default to
# compressed, but allow me to change it in the 3dfx tool"). The VSA-100 cannot
# sample S3TC, but our ICD advertises GL_S3_s3tc and
# GL_EXT_texture_compression_s3tc and stores every S3TC/DXTn request as FXT1,
# the chip's own compressed format (fxddtex.c, FX_COMPRESS_S3TC_AS_FXT1_HACK).
# Measured on .124: Quake III demo four 1024x768x32 on 4 chips, 108.0-108.4 fps
# uncompressed, 114.4/114.9 compressed (+6%). The 3dfx Control Panel's Texture
# compression row (OpenGL tab; "Off - full-quality textures" writes
# RETROGL_TEXCOMPRESS=0 to HKCU\Environment) makes the ICD store these
# requests uncompressed again without touching these files - from ICD 0.1.89;
# 0.1.86, on .124 when this was written, does not read it. (The comment this
# replaces said "the VSA-100 has FXT1, not the S3TC these ask for" and turned
# compression off - wrong for our ICD.)
#
# Each engine's own switch, read out of its binary on the share (2026-12-15).
# The names differ, and a name an engine does not have is a line that does
# nothing: this preset wrote r_ext_compressed_textures into the Jedi Academy
# and SoF II SP configs from 2026-10-02, and neither binary has that cvar
# (.124's Jedi Academy soak, 2026-12-05, logged "...using
# GL_EXT_texture_compression_s3tc" under the preset's "0").
#  * Quake III 1.32c, SoF II MP, RtCW SP + MP: r_ext_compressed_textures
#    (ARCHIVE|LATCH; quake3.exe registers it "0", sof2mp.exe, WolfSP.exe and
#    WolfMP.exe "1").
#  * Jedi Academy SP + MP: Raven's spelling, r_ext_compress_textures (default
#    "1"); jasp.exe/jamp.exe have no r_ext_compressed_textures.
#  * SoF II SP (SoF2.exe): no switch at all. An image the engine marks
#    compressible is uploaded in r_tf_solid_compressed / r_tf_alpha_compressed,
#    whose own defaults are the UNcompressed GL_SOLID_FORMAT / GL_ALPHA_FORMAT -
#    and on a box SoF II SP has profiled, what its Voodoo5 profile left there:
#    the "Redetecting settings due to video card change" path runs
#    therest.pk3 scalability/card_voodoo5.cfg (GL_RENDERER has "voodoo5"),
#    which sets GL_RGB4_S3TC / GL_RGBA4. They get SoF II MP's own defaults,
#    GL_COMPRESSED_RGBA_DXT5 (our ICD stores DXT5 as FXT1 too), the canonical
#    name in SoF2.exe's format table that the engine writes back (it needs
#    ARB_texture_compression and EXT_texture_compression_s3tc, which our ICD
#    lists), so a tuned file stays tuned.
#  * ioquake3 (IOQ3): the desktop's "Quake III Arena" and "Team Arena"
#    shortcuts start ioquake3.x86.exe on .124 (FLEETGL.BAT switches to retail
#    quake3.exe only for a Voodoo 2's 3dfxvgl.dll at 800x600 or less), which
#    keeps its config in %APPDATA%\Quake3\<mod>\q3config.cfg and registers
#    r_ext_compressed_textures "0" (ARCHIVE|LATCH) - so the user's default did
#    not reach the game the user plays until these rows. Compression only:
#    ioquake3 has no r_lastValidRenderer, and its other settings are its own.
#    It asks for GL_COMPRESSED_RGBA_S3TC_DXT1_EXT for an opaque texture, which
#    our ICD stores as FXT1 like any S3TC request.
#    The q3config.cfg row is retail quake3.exe 1.32c's: its own "retail 1.32c"
#    shortcut, and the V5 bench.
# A None value REMOVES a line: the names an engine does not have, left in its
# config by the old preset (and by v56k_bench's misspelled fleetres.cfg line).
TC_ID = {"r_ext_compressed_textures": "1"}
TC_Q3 = {**TC_ID, "r_ext_compress_textures": None}
TC_RAVEN = {"r_ext_compress_textures": "1", "r_ext_compressed_textures": None}
TC_SOF2SP = {"r_tf_solid_compressed": "GL_COMPRESSED_RGBA_DXT5",
             "r_tf_alpha_compressed": "GL_COMPRESSED_RGBA_DXT5",
             "r_ext_compressed_textures": None}
# SoF II SP's full quality is its FORMATS: SoF2.exe has no r_texturebits and no
# r_vertexLight (every other title here has both), so the preset's lines did
# nothing there and are removed; its uncompressed, lightmap and cinematic
# formats get SoF II MP's own defaults (sof2mp.exe's Cvar_Get), 32-bit - the
# Voodoo5 profile above leaves them at 16-bit GL_RGB5 / GL_RGBA4.
SOF2SP_HQ = {"r_texturebits": None, "r_vertexLight": None,
             "r_tf_solid_uncompressed": "GL_RGB8", "r_tf_alpha_uncompressed": "GL_RGBA8",
             "r_tf_lightmap": "GL_RGB8", "r_tf_cinematic": "GL_RGB8"}
# ioquake3's configs, under the agent's own %APPDATA% (the console user's: the
# agent starts from the Run key at logon). A path the box cannot resolve is
# skipped, said.
APPDATA = "%APPDATA%"
IOQ3 = [
    (rf"{APPDATA}\Quake3\baseq3\q3config.cfg", TC_ID),
    (rf"{APPDATA}\Quake3\missionpack\q3config.cfg", TC_ID),
]

# Tribes 2 (Torque) profiles the renderer the same way: a renderer string it
# has not seen re-applies its defaults - found at 800x600x16, vertex lighting,
# vsync disabled. Its prefs are TorqueScript lines. safeModeOn STAYS 1: it is
# what makes Torque destroy and recreate the GL context when it changes the
# resolution, and our fullscreen ICD needs exactly that - with 0, Tribes 2 made
# its context at 640x480, switched the desktop to 1280x960 under it, our kernel
# ended the Glide session at the mode set, and the screen stayed black
# (2026-10-02).
T2 = {"$pref::Video::resolution": "1280 960 32", "$pref::Video::safeModeOn": "1",
      "$pref::Video::disableVerticalSync": "0", "$pref::Interior::VertexLighting": "0",
      "$pref::Video::profiledRenderer": RENDERER, "$pref::Video::defaultsRenderer": RENDERER}

TUNING = [
    (rf"{G}\Tribes2\GameData\Classic\prefs\ClientPrefs.cs", T2),
    (rf"{G}\Quake2Complete\baseq2\config.cfg", Q2),
    (rf"{G}\Quake2Complete\xatrix\config.cfg", Q2),
    (rf"{G}\Quake2Complete\rogue\config.cfg", Q2),
    (rf"{G}\Quake2Complete\ctf\config.cfg", Q2),
    (rf"{G}\SiNGold\base\players\blade\config.cfg", Q2),
    (rf"{G}\SiNGold\2015\players\blade\config.cfg", Q2),
    (rf"{G}\SoldierOfFortune\user\config.cfg", {"gl_texturemode": TRILINEAR}),
    (rf"{G}\Quake3-TeamArena\baseq3\q3config.cfg", {**Q3HQ, **TC_Q3}),
    (rf"{G}\JediAcademy\base\jaconfig.cfg", {**Q3HQ, **TC_RAVEN}),
    (rf"{G}\JediAcademy\base\jampconfig.cfg", {**Q3HQ, **TC_RAVEN}),
    (rf"{G}\SoldierOfFortune2\base\sof2sp.cfg", {**Q3HQ, **SOF2SP_HQ, **TC_SOF2SP}),
    (rf"{G}\SoldierOfFortune2\base\mp\sof2mp.cfg", {**Q3HQ, **TC_ID}),
    (rf"{G}\ReturnToCastleWolfenstein\main\wolfconfig.cfg", {**Q3HQ, **TC_ID}),
    (rf"{G}\ReturnToCastleWolfenstein\main\wolfconfig_mp.cfg", {**Q3HQ, **TC_ID}),
] + IOQ3


# Per-box REGISTRY values: (root, key, name, REG_DWORD value).
# Descent 3: PreferredRenderer 2 = OpenGL through our ICD (verified on .124
# 2026-10-02, user: "level runs fine"). The staged launcher sets it at every
# launch on a box whose screen the 3dfx card drives (stage-fleetres.py
# d3_renderer) - GAMESYNC's install.reg merge puts 3 (Direct3D) back - so this
# row only makes the box right before the next launch. NOT here, on purpose:
#  * RS_resolution - the launcher's -Width/-Height adds a custom entry and the
#    game saves ITS index (7 on .124); a table index from outside is wrong.
#  * RS_bitdepth - D3's OpenGL renderer hard-codes a 16-bit mode
#    (legacy/renderer/opengl.cpp: dmBitsPerPel = 16, the bit_depth line
#    commented out); the ICD log showed colDepth 16 with RS_bitdepth 32.
#  * PredefDetailSetting - main.exe applies a preset 0-3 OVER the per-option
#    values at startup; 4 = custom keeps them. .124 holds the user's own maxed
#    detail (pixel error 0, terrain distance 200), so it must stay 4.
REG = [
    ("HKLM", r"Software\Outrage\Descent3", "PreferredRenderer", 2),
]


async def apply_registry(host, dry_run):
    import json
    changed = 0
    for root, key, name, value in REG:
        try:
            vals = {v["name"]: v.get("data") for v in
                    json.loads(await call(host, f"REGREAD {root} {key}")).get("values", [])}
        except ValueError:
            print(f"  -- {root}\\{key}: not on the box - skipped")
            continue
        if vals.get(name) == value:
            print(f"  ok {root}\\{key}\\{name} = {value}")
            continue
        print(f"  ~~ {root}\\{key}\\{name}: {vals.get(name)!r} -> {value}")
        changed += 1
        if not dry_run:
            await call(host, f"REGWRITE {root} {key} {name} REG_DWORD {value}")
            back = {v["name"]: v.get("data") for v in
                    json.loads(await call(host, f"REGREAD {root} {key}")).get("values", [])}
            if back.get(name) != value:
                raise SystemExit(f"{root}\\{key}\\{name}: REGWRITE did not land (read back {back.get(name)!r})")
    return changed


def set_torque(text, wanted):
    """TorqueScript prefs: `$pref::A::b = "value";`. Same contract as set_cvars;
    a missing pref is appended, the value always quoted."""
    changes = []
    out = text
    nl = "\r\n" if "\r\n" in text else "\n"
    for name, value in wanted.items():
        pat = re.compile(r'(?im)^([ \t]*)' + re.escape(name) + r'([ \t]*=[ \t]*)"?([^";\r\n]*)"?;[ \t]*(?=\r?$)')
        m = pat.search(out)
        if m:
            if m.group(3) == value:
                continue
            out = out[:m.start()] + f'{m.group(1)}{name}{m.group(2)}"{value}";' + out[m.end():]
            changes.append((name, m.group(3), value))
        else:
            if out and not out.endswith(("\n", "\r")):
                out += nl
            out += f'{name} = "{value}";{nl}'
            changes.append((name, None, value))
    return out, changes


def set_cvars(text, wanted):
    """Return (new_text, changes). A cvar line keeps its own verb (seta/set);
    a missing cvar is appended as `seta` (`set` in a file that never uses
    seta - Quake II's config.cfg). A value of None REMOVES every line that
    sets the cvar, line ending and all - for a name the engine does not have,
    which an earlier preset wrote and the engine keeps writing back (a `seta`
    of an unknown name makes an archived user cvar)."""
    changes = []
    out = text
    verb_default = "seta" if re.search(r"(?m)^\s*seta\s", text) else "set"
    nl = "\r\n" if "\r\n" in text else "\n"
    for name, value in wanted.items():
        # a line ends at \r?\n: stop BEFORE the \r so a CRLF file keeps its CR
        # (Quake II writes CRLF; without this its every cvar read as missing)
        pat = re.compile(r'(?im)^([ \t]*)(seta|set)([ \t]+)' + re.escape(name) +
                         r'([ \t]+)"?([^"\r\n]*?)"?[ \t]*(?=\r?$)')
        m = pat.search(out)
        if value is None:
            # the whole name: r_ext_compress_textures must never take
            # r_ext_compressed_textures with it, or the reverse
            gone, n = re.subn(r'(?im)^[ \t]*(?:seta|set)[ \t]+' + re.escape(name) +
                              r'(?:[ \t][^\r\n]*)?(?:\r?\n|\Z)', "", out)
            if n:
                changes.append((name, m.group(5) if m else "", None))
                out = gone
            continue
        if m:
            if m.group(5) == value:
                continue
            out = out[:m.start()] + f'{m.group(1)}{m.group(2)}{m.group(3)}{name}{m.group(4)}"{value}"' + out[m.end():]
            changes.append((name, m.group(5), value))
        else:
            if out and not out.endswith(("\n", "\r")):
                out += nl
            out += f'{verb_default} {name} "{value}"{nl}'
            changes.append((name, None, value))
    return out, changes


async def call(host, cmd, payload=None, raw=False, timeout=60):
    c = RetroConnection(host, 9898)
    await c.connect(SECRET, timeout=15)
    try:
        st, data = await (c.send_command(cmd, timeout=timeout, binary_payload=payload)
                          if payload is not None else c.send_command(cmd, timeout=timeout))
        return data if raw else data.decode("latin-1", "replace")
    finally:
        await c.close()


def renderer_from_dll(dll):
    """The GL_RENDERER the ICD in `dll` reports, read off its own format
    string: up to 0.1.82 "Mesa %s v0.62 %s%s [voodoo-cleanroom x.y.z]", from
    0.1.83 "Mesa %s v0.62 %s%s" (the tag moved to GL_VERSION)."""
    m = re.search(rb"\[voodoo-cleanroom (\d+\.\d+\.\d+)\]", dll)
    if not m:
        raise SystemExit("system32\\retroicd.dll carries no [voodoo-cleanroom x.y.z] tag - not our ICD?")
    if re.search(rb"Mesa %s v0\.62 %s%s \[voodoo-cleanroom ", dll):
        return RENDERER_FMT.format(ver=m.group(1).decode())
    if b"Mesa %s v0.62 %s%s\x00" in dll:
        return RENDERER_STABLE
    raise SystemExit("system32\\retroicd.dll: unrecognised GL_RENDERER format - not pinning a guess")


async def renderer_string(host):
    """The deployed system ICD's GL_RENDERER (renderer_from_dll)."""
    dll = await call(host, r"DOWNLOAD C:\WINDOWS\system32\retroicd.dll", raw=True, timeout=120)
    return renderer_from_dll(dll)


def _bench():
    """v56k_bench, for its keep-file format (the bench owns it)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("v56k_bench_for_tune", HERE / "v56k_bench.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def resolve_appdata(host):
    """The agent's own %APPDATA% (the console user's), or None when the box
    does not resolve it to a path."""
    out = (await call(host, "EXEC cmd /c echo %APPDATA%")).strip().splitlines()
    val = out[-1].strip() if out else ""
    return val if re.match(r"^[A-Za-z]:\\", val) and "%" not in val else None


async def put_back_bench_keep(host, path, dry_run, bench=None):
    """A keep file v56k_bench left beside `path` (<path>.v56kkeep) is a bench
    run that never put the config back: its copy is the box's own, and the
    file holds the run's settings. Put the file back from it, and remove it,
    BEFORE tuning - tuning the run's leftovers would keep them, and the keep
    file left behind would have the next bench run restore the untuned copy
    over the tune. Returns True to go on tuning `path` (in a dry run, from the
    bytes it would hold: the second value), False to leave it alone (said)."""
    bench = bench or _bench()
    keep = path + bench.KEEP_SUFFIX
    there = await call(host, f'EXEC cmd /c if exist "{keep}" (echo V56K-KEEP-PRESENT) '
                             f'else (echo V56K-KEEP-ABSENT)')
    if "V56K-KEEP-ABSENT" in there:
        return True, None
    if "V56K-KEEP-PRESENT" not in there:
        print(f"  !! {path}: could not tell whether the bench left {keep} "
              f"({there.strip()[-60:]!r}) - not tuned")
        return False, None
    ok, data = bench.parse_keep_blob(await call(host, f"DOWNLOAD {keep}", raw=True))
    if not ok:
        print(f"  !! {path}: the bench's keep file {keep}: {data} - not tuned; check {path} "
              f"by hand, then delete the keep file")
        return False, None
    what = "not there before the bench run" if data is None else f"{len(data)} bytes"
    if dry_run:
        print(f"  ~~ {path}: would be put back from the bench's keep file first ({what})")
        return data is not None, data
    if data is None:
        await call(host, f'EXEC cmd /c del /f /q "{path}"')
    else:
        await call(host, f"UPLOAD {path}", payload=data)
        if await call(host, f"DOWNLOAD {path}", raw=True) != data:
            raise SystemExit(f"{path}: the put-back from {keep} did not read back")
    await call(host, f'EXEC cmd /c del /f /q "{keep}"')
    if "V56K-KEEP-ABSENT" not in await call(
            host, f'EXEC cmd /c if exist "{keep}" (echo V56K-KEEP-PRESENT) else (echo V56K-KEEP-ABSENT)'):
        raise SystemExit(f"{keep}: could not be removed after the put-back - the next bench run "
                         f"would restore it over this tuning")
    print(f"  << {path}: put back from the bench's keep file ({what}), keep file removed")
    return data is not None, None


async def amain(args):
    rend = await renderer_string(args.host)
    print(f"deployed ICD renderer: {rend}")
    appdata = None
    if any(APPDATA in p for p, _ in TUNING):
        appdata = await resolve_appdata(args.host)
        print(f"the agent's %APPDATA%: {appdata or 'NOT RESOLVED - the ioquake3 rows are skipped'}")
    bench = _bench()
    total = 0
    for path, wanted in TUNING:
        if APPDATA in path:
            if not appdata:
                print(f"  -- {path}: %APPDATA% not resolved on the box - skipped")
                continue
            path = path.replace(APPDATA, appdata)
        go, pending = await put_back_bench_keep(args.host, path, args.dry_run, bench)
        if not go:
            continue
        want = {k: (rend if v is RENDERER else v) for k, v in wanted.items()}
        data = pending if pending is not None else await call(args.host, f"DOWNLOAD {path}", raw=True)
        text = data.decode("latin-1", "replace")
        if text.startswith("Cannot open file"):
            print(f"  -- {path}: not on the box ({text.strip()}) - skipped")
            continue
        editor = set_torque if path.lower().endswith(".cs") else set_cvars
        new, changes = editor(text, want)
        total += len(changes)
        if not changes:
            print(f"  ok {path}: 0 changed")
            continue
        for name, old, value in changes:
            print(f"  ~~ {path}: {name} {old!r} -> {'(line removed)' if value is None else repr(value)}")
        if args.dry_run:
            continue
        bak = path + ".pretune"
        if (await call(args.host, f"DOWNLOAD {bak}", raw=True)).startswith(b"Cannot open file"):
            await call(args.host, f"UPLOAD {bak}", payload=data)
        await call(args.host, f"UPLOAD {path}", payload=new.encode("latin-1"))
        back = (await call(args.host, f"DOWNLOAD {path}", raw=True)).decode("latin-1", "replace")
        if back != new:
            raise SystemExit(f"{path}: the upload did not land - read back differs")
    total += await apply_registry(args.host, args.dry_run)
    print(f"{'would change' if args.dry_run else 'changed'} {total} value(s)")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--dry-run", action="store_true")
    raise SystemExit(asyncio.run(amain(ap.parse_args())))


if __name__ == "__main__":
    main()
