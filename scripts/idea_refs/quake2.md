# Quake II mods for the idea builder

Read-only in the sandbox:
- `/ref/quake2/baseq2/` - the host server's `baseq2` (pak0.pak, pak1.pak, pak2.pak, game.so, server.cfg)
- `/ref/quake2/3zb2/` - the bot mod's data (3ZBConfig.cfg, 3ZBMAPS.LST)
- `/ref/quake2/players/` - the player models and skins the retro PCs have, as loose
  files: `male/`, `female/`, `cyborg/`, `crakhor/`, each with `tris.md2`, skins
  `<skin>.pcx` + icons `<skin>_i.pcx`, weapon models `w_*.md2` and sounds

A mod here is ASSETS AND CONFIGS ONLY (no game code). The mod folder you name in
DEPLOY.json `game.mod` becomes `<moddir>/` next to `baseq2/` on the server and on
every retro PC. Anything in it overrides the file of the same path in baseq2.
Generate every binary asset (PCX, MD2, WAV, PAK) with a Python script in your
workspace, run it from the plan's build command, and never ship an unmodified
file from the paks: the builder blocks a byte-for-byte copy.

All numbers are little-endian. Python: `struct`.

## PAK (read the game's files)
Header: `"PACK"`, int dir_offset, int dir_length. The directory holds
`dir_length // 64` entries of: char name[56] (NUL padded, forward slashes),
int file_offset, int file_length.

    import struct
    def pak_files(path):
        with open(path, "rb") as f:
            magic, off, size = struct.unpack("<4sii", f.read(12))
            f.seek(off); d = f.read(size)
            for i in range(0, size, 64):
                name = d[i:i+56].split(b"\0")[0].decode()
                fo, fl = struct.unpack("<ii", d[i+56:i+64])
                yield name, fo, fl

pak0.pak has the weapon models and `pics/colormap.pcx`; the player models are loose in
`/ref/quake2/players/`.

## The palette
Every 8-bit image uses the game palette: the LAST 768 bytes of
`pics/colormap.pcx` (after a 0x0C byte), 256 RGB triples. Pick indices by the
nearest colour in that palette. Index 255 is transparent in some images; avoid it
in skins.

## PCX (8-bit skins and icons)
128-byte header: manufacturer 0x0A, version 5, encoding 1, bits_per_pixel 8,
xmin, ymin, xmax, ymax (shorts; xmax = width-1), hres, vres (shorts, 72), 48
bytes of zero, reserved 0, color_planes 1, bytes_per_line (short, = width,
rounded up to even), palette_type (short 1), 58 zero bytes. Then the image, row
by row, RLE: a byte >= 0xC0 is a run, count = byte & 0x3F, followed by the value;
a value >= 0xC0 must be written as a run of 1 (0xC1, value). After the image:
0x0C and the 768-byte palette.

## Player skins
`players/male/<skin>.pcx` and `players/female/<skin>.pcx` skin the stock models
(`players/<model>/tris.md2` in pak0). Read an original skin's size from its PCX
header (e.g. `players/male/grunt.pcx`) and make yours the same size so the UV
map fits. Recolouring an original by palette ranges (skin tones to yellow, the
shirt to white, the trousers to blue ...) keeps the UV layout right; a recolour
is a new file. Each skin also needs a 32x32 scoreboard icon
`players/<model>/<skin>_i.pcx`. A player picks it with `+set skin male/<skin>`.

## MD2 (models: a donut weapon)
Header, 17 ints (68 bytes): ident `"IDP2"`, version 8, skinwidth, skinheight,
framesize, num_skins, num_xyz, num_st, num_tris, num_glcmds (number of INTS),
num_frames, ofs_skins, ofs_st, ofs_tris, ofs_frames, ofs_glcmds, ofs_end.
- skins: num_skins x char[64], the PCX path (e.g. `models/weapons/v_rocket/skin.pcx`)
- st: num_st x (short s, short t) in skin PIXELS
- tris: num_tris x (short xyz[3], short st[3])
- frames: num_frames x { float scale[3], float translate[3], char name[16],
  num_xyz x (byte x, byte y, byte z, byte normal_index) };
  framesize = 40 + 4 * num_xyz; vertex = byte * scale + translate
- glcmds: THE RENDERERS DRAW FROM THESE (the OpenGL renderers ignore `tris`):
  a list of ints: a count (positive = triangle strip, negative = fan), then
  count x { float s, float t (0..1), int vertex_index }, ... and a final 0.
  The simplest correct form is one strip of 3 per triangle: `3, s,t,i, s,t,i, s,t,i`.
  Write `tris`/`st` too (the software renderer uses them). normal_index 0 is fine.

Weapon models (override them in your mod folder):
- view models (what you hold): `models/weapons/v_<w>/tris.md2` for w in
  blast, shotg, shotg2, machn, chain, launch, rocket, hyperb, rail, bfg, handgr
- pickups on the floor: `models/weapons/g_<w>/tris.md2` for shotg, shotg2,
  machn, chain, launch, rocket, hyperb, rail, bfg
- **the game code plays animation frames by number**: give every replacement
  EXACTLY the original's num_frames (the builder refuses any other count):
  v_blast 56, v_shotg 40, v_shotg2 62, v_machn 50, v_chain 65, v_launch 66,
  v_rocket 55, v_hyperb 54, v_rail 62, v_bfg 59, v_handgr 49; every g_* is 1.
  Frames may all be the same donut (write the same vertices num_frames times,
  each frame 40 + 4*num_xyz bytes), or bob it slightly per frame.
- view models sit near the eye: the original's frames put the gun roughly at
  x 0..30 (forward), y -10..10, z -20..0 in model units; put the donut there.
- each model's skin: a PCX of its own (e.g. 64x64 pink frosting, brown dough),
  named in the MD2's skin list.

## Bots (the host server runs 3rd Zigock Bot II)
The server reads the bot list from `zb_path`, relative to the server folder. To
give the mod its own bots, ship `zb/3ZBConfig.cfg` and `zb/3ZBMAPS.LST` in the
mod folder (copy the FORMAT from `/ref/quake2/3zb2/`; the files must differ from
the originals) and put in your `server_cfg`:

    set zb_path "@@MODDIR@@/zb"
    set botlist "mybots"
    set autospawn 1

A `[mybots]` section in 3ZBConfig.cfg, one bot per line, TAB separated, every field
starting with a BACKSLASH (the line itself with two):

    \\Homer	\male	\homer		\0\7\5\5\7\1\7	\090\090\08\05	\1\1\1\1\0	\R\1

(copy the numbers from the `[fleet]` lines of `/ref/quake2/3zb2/3ZBConfig.cfg`; the last
`\1` makes "autospawn 1" spawn it). WRITE THIS FILE WITH write_file, as plain text: from a
Python string, `\0` `\7` become control bytes and the bots never appear (the builder refuses
such a file). In Python use a raw string `r"..."`.
Model and skin must be ones the clients have (male/female + your skins).

## Server config (`server_cfg`) and launcher
The builder writes the real server config; yours is included in it with rcon,
master, public, port, ip, map and exec lines removed. Set game rules there
(fraglimit, timelimit, dmflags, bots). The first map is DEPLOY.json `game.map`.

Text files in the mod folder may use `@@SERVER@@` (host:port of your mod
server), `@@HOST@@`, `@@PORT@@` and `@@MODDIR@@`; the builder fills them in.

The launcher (`game.launcher`, a .bat in the mod folder) is copied to the
`Quake2Complete` folder on each retro PC (Windows XP/7, cmd.exe). The boxes'
`quake2.exe` is in that folder. A launcher that gives each player a random skin:

    @echo off
    cd /d "%~dp0"
    set /a N=%RANDOM% %% 3
    set SKIN=male/alpha
    if "%N%"=="1" set SKIN=male/beta
    if "%N%"=="2" set SKIN=female/gamma
    start "" quake2.exe +set game @@MODDIR@@ +set skin %SKIN% +connect @@SERVER@@
    exit

`%RANDOM%` has ONE % on each side; `%%` is only the modulo operator. No parentheses in
file names, and none inside `if` blocks.

## Skins are UV atlases: recolour, do not draw
A skin is not a picture of the character: it is the model's unwrapped surface
(face, torso, arms, legs in separate patches - open the original to see it). A
flat or striped image makes a striped player. Start from the ORIGINAL skin's
pixels (`/ref/quake2/players/male/grunt.pcx`) and recolour them: map each
palette index to a new index by its colour (skin tones -> yellow, the shirt
colours -> the character's shirt, the legs -> their trousers), keeping the
shading (pick the new colour of the same brightness). Same for a weapon skin
(from pak0): recolour the gun's own skin to dough brown and frosting pink.
