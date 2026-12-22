# mglprobe - the MiniGL probe (WP2)

`mglprobe.exe` is our own Win32 OpenGL 1.1 program for MiniGL drivers: mglx, and 3dfx's
builds when an observer runs it against them (decision DN1; that runs under WP11, never in this
package). It loads a MiniGL **by file name** with `LoadLibrary` and `GetProcAddress`, as
Quake II loads its `gl_driver`. It calls every wgl function through the DLL's own exports and
the extension functions through the DLL's own `wglGetProcAddress`. It sets up the window,
pixel format and context in Quake II's order, then runs a fixed, numbered list of cases. Each
case draws known geometry in a known state and reads the result back with `glGetString`,
`glGetFloatv` and `glReadPixels`. Everything goes into one plain-text results file, plus raw
RGB dumps (not PNG) that a host script can diff byte for byte.

The probe works from the OpenGL 1.1 specification's rules and nothing more. Where a MiniGL may
do something else, the probe does not guess or judge: it records what it reads back. A `want`
field next to a reading is what OpenGL 1.1 gives. Where the plan leaves the rule open until 3dfx
is observed, the source says `/* until observed: Qn */`. The Glide side of each case (the
`grTexCombine` arguments, the `guFog*` table, ...) is g2rec's to record (plan section 8.2).
The probe only drives the GL calls that produce it.

Plan: [`../../docs/v2-minigl-plan.md`](../../docs/v2-minigl-plan.md), the WP2 row of the
package table and section 8.2 (the questions Q1-Q24). Clean-room rules:
[`../CLEANROOM.md`](../CLEANROOM.md). MIT licence.

| file | what |
|---|---|
| `mglprobe.c` | startup, options, output, the read and frame machinery, the case runner |
| `case_info.c` | cases `ident`, `procaddr` |
| `case_fb.c` | frame-buffer cases: `readbuf` to `polyoffset` |
| `case_tex.c` | texture cases: `texenv` to `texorder` |
| `case_px.c` | per-fragment cases: `alpharef`, `color`, `dither`, `blend`, `fog` |
| `probe_cases.h` | the case table (one row per case, in run order) |
| `probe_gl.h` | our own GL 1.1 declarations and the table of every function the probe calls |
| `probe_fmt.h` | the results-format writer and MD5: pure C, also compiled by the host test |
| `probefmt.py` | the host-side reader and writer of the results format and raw dumps |
| `build.sh` | the build (its own: `../Makefile` is WP0's and does not build the probe) |

## Build

```bash
bash voodoo-cleanroom/minigl/probe/build.sh [outdir]   # default outdir: minigl/out/probe
```

mingw `i686-w64-mingw32-gcc` 13, `-march=pentium -mfpmath=387`, no MMX or SSE and no C runtime.
The entry point is `probe_start`; `memset` and `memcpy` are the probe's own. The static
imports are `KERNEL32.dll` and `USER32.dll` only: OpenGL comes from the DLL under test, and
GDI32's pixel-format functions are looked up by name. The build fails if the exe:
- has a compiler warning (`-Werror`);
- contains an instruction a P54C lacks (CMOV, FCOMI, MMX, SSE, SYSENTER, UD2);
- imports another DLL or any `...W` function;
- is not a Windows 4.0 GUI program, which Windows 98's loader requires.

Two builds of one tree are byte-identical. Outputs: `mglprobe.exe` (stripped, the one to run),
`mglprobe.exe.full` (symbols) and `build.txt` (the imports and the audit result).

## Run

```
mglprobe.exe [dll] [options]
```

| option | default | what |
|---|---|---|
| `dll` | `3dfxgl.dll` | the MiniGL, by file name (searched like Quake II's `LoadLibrary`); a path containing `\`, `/` or `:` loads with `LOAD_WITH_ALTERED_SEARCH_PATH` |
| `-o <prefix>` | `mglprobe` | output prefix: `<prefix>.txt`, `<prefix>_calls.txt`, `<prefix>_<case>_<k>.raw` |
| `-only a,b` | all | run only these case ids (a risky case named here runs) |
| `-skip a,b` | none | skip these case ids (`skipped why=option`) |
| `-from id` | first | start at this case |
| `-risky` | off | also run cases marked risky (they may crash or wedge a MiniGL) |
| `-calls n` | 1 | 0: no call log |
| `-dump n` | 1 | 0: record the md5 of large reads, write no `.raw` files |
| `-fpu 24\|53\|64\|keep` | 24 | x87 precision set before each case (Quake II runs at 24 bits); `keep` leaves it |
| `-mode WxH` | 640x480 | window size (at least 640x480) |
| `-windowed` | off | an overlapped window instead of Quake II's topmost popup |
| `-cds` | off | `ChangeDisplaySettings` to the mode first, as Quake II does fullscreen |
| `-pfd gdi\|dll` | by name | pixel format through GDI32 or the DLL's `wgl*PixelFormat`; default: GDI when the DLL name contains `opengl32` (Quake II's rule) |
| `-swapinterval n` | leave | call `wglSwapIntervalEXT(n)` after the context is current |
| `-readmode back\|front` | measured | read the back buffer before the swap, or the front one after it; default: what case `readbuf` finds |
| `-pause ms` | 100 | front mode: wait after a swap before reading |
| `-m1` | off | call milestone-1 functions only (`exports.txt` owners); a case needing more records `skip why=m1` |
| `-sentinel n` | 1 | 1: every read is done twice, into buffers prefilled with `a5` and `5a`; 0: once |
| `-watchdog s` | 120 | a case running longer is recorded as `hang` and the probe exits 4 |
| `-sync n` | 1 | `FlushFileBuffers` on the results file after every case |
| `-list` | off | write the header and the case table, load nothing, exit 0 |

Exit codes: 0 done; 2 the results file cannot be created; 3 crash (an exception, recorded);
4 hang (the watchdog); 5 fatal (a probe limit, recorded); 10 `LoadLibrary` failed; 11 the DLL
lacks `wglCreateContext`, `wglMakeCurrent`, `wglSwapBuffers` or `glGetString`; 12 no window;
13 no context; 14 `wglMakeCurrent` failed. A run that did not finish has no `done` record.

### Running it under Wine on the host

The `retro-wine-gl:bookworm` image has Wine 8 with a 32-bit prefix and i386 Mesa (llvmpipe).
Run there, the probe is checked against a faithful software GL with 8 bits per channel.
Run it in its own container with no network; its Xvfb lives and dies with the container:

```bash
mkdir w && cp out/probe/mglprobe.exe w/
cat > w/run.sh <<'EOF'
#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" WINEPREFIX=/tmp/home/wp32 WINEARCH=win32 DISPLAY=:7 HOME=/tmp/home
mkdir -p /tmp/home/wp32; Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2; wineboot -i >/dev/null 2>&1
cd /w && wine mglprobe.exe opengl32.dll -o 'Z:\w\r'; echo "rc=$?"
EOF
chmod +x w/run.sh
docker run --rm --init --network none --user "$(id -u):$(id -g)" -v "$PWD/w:/w" retro-wine-gl:bookworm /w/run.sh
```

`MGLPROBE_WINE=1 python3 -m pytest -q -p no:cacheprovider tests/python/test_minigl_probe.py`
does this and checks the output (below). Measured 2026-12-22, against Wine's opengl32:
- every case ends `ok`, except `texunit_off` and `pal_tex`, which skip because Wine has no SGIS
  or paletted textures;
- every read writes exactly its pixel bytes, never the row padding, and nothing past `need`;
- every colour row reads back k for k = 0..255, the `blend` cells are within 1 of the OpenGL
  want, and all fog rows match it exactly;
- llvmpipe tests alpha against a reference that rounds a half step down, which is the Q10 tie
  the probe exists to see.

Against the mglx skeleton (`make dll SKELETON=1 OUT=<dir>` in `minigl/`; `make dll` never
bumps `.buildnum`), the probe resolves all 85 core and wgl names, and the run ends at
`ctx rc=p:00000000` with exit code 13. mglx's own log counts the same four stubbed calls that
the probe's call log records.

## Results format 1

The results file `<prefix>.txt` and the call log `<prefix>_calls.txt` share one line grammar.
Lines are printable ASCII and end in CR LF. Each line is one record:

```
line    = tag *( SP item ) CRLF
tag     = [A-Za-z][A-Za-z0-9_-]*
item    = key "=" value / value
key     = [a-z_][a-z0-9_]*
value   = scalar *( "," scalar )          ; no scalar at all: an empty list
scalar  = quoted / typed / int / word
quoted  = DQUOTE *( printable but DQUOTE and "\" / "\\" / "\"" / "\x" 2hex ) DQUOTE
typed   = "x:" 8hex / "e:" 4*8hex / "f:" 8hex / "d:" 16hex / "p:" 8hex / "h:" *2hex / "m:" 32hex
int     = "-"? digits                     ; decimal, no leading zeros, never "-0"
word    = [A-Za-z_][A-Za-z0-9_.+-]*
```

| scalar | meaning |
|---|---|
| `x:0000007f` | an unsigned 32-bit value, 8 hex digits |
| `e:0de1` | a GL enum: 4 hex digits, more only when needed (`e:0000`, `e:8370`, `e:10000`) |
| `f:3f800000` | an IEEE single, its bits. Floats are never written in decimal: the probe runs at 24-bit x87 precision, and a decimal would itself round |
| `d:3ff0000000000000` | an IEEE double, its bits |
| `p:6c800000` | an address |
| `h:00ff40` | bytes, in order; `h:` alone is zero bytes |
| `m:<32 hex>` | an MD5 |
| `"..."` | text that is not a word; `\\`, `\"`, and `\xHH` for any byte outside 0x20-0x7e |
| `12`, `-3` | a decimal integer |
| `ok`, `src_alpha`, `r5+b5_bits3-4` | a word |

Hex digits are lower case. A key may repeat, and the order of items is part of the record.
`key=` followed by a space or the end of the line is an empty list. A sequence of values
(pixels, codes, steps) is a comma list or an `h:` byte string; a size is two ints (`tex=64,64`).

### Records, in the order a run writes them

| tag | keys | what |
|---|---|---|
| `MGLPROBE` | `1` (bare) | first line: results format 1 |
| `probe` | `version exe size md5 cmdline` | the probe itself |
| `opt` | `dll out w h windowed cds pfd fpu calls dump sentinel readmode pause m1 risky watchdog only skip from` | every option as parsed |
| `warn` | `what [v]` | `unknown-option` (and `v=` the list), `pixel-format-not-set` |
| `casedef` | `n id q topics risky title` | one per case table row, before anything runs: the run describes itself |
| `fpu` | `start` | the x87 control word at startup |
| `err` | `what name file n gle reason v case tag at e` | a failure, by `what=`: `registerclass gle`, `createwindow gle`, `gdi32-pixelformat`, `loadlibrary name gle`, `no-wgl-entry-points`, `dump-open file gle`, `swap n gle` (`wglSwapBuffers` failed), `fatal reason v case`, `line-overflow tag` (a record too long for the line buffer: it is replaced by this one). Inside a case, a GL error is `at e`: `at=` names the step, and `at=case-start` lists the errors left over before the case began |
| `dll` | `role path base size md5 pe_time image` | the MiniGL as loaded |
| `load` | `found missing decorated` | the core and wgl names resolved by `GetProcAddress` (a `decorated` name was found only as `_name@n`) |
| `cds` | `w h ret` | `ChangeDisplaySettings` (with `-cds`) |
| `win` | `w h style exstyle client windowed hwnd hdc` | the window |
| `pfd` | `path index set describe gle flags color alpha depth stencil fields` | the pixel format asked for (`path=asked`), then as chosen through `gdi` or `dll`; `fields` lists all 26 PIXELFORMATDESCRIPTOR fields |
| `ctx` | `rc gle` | `wglCreateContext` |
| `current` | `ok gle rc dc` | `wglMakeCurrent`, and what `wglGetCurrent*` say |
| `ext` | `name p` | each extension function, from the DLL's `wglGetProcAddress`; `gl3DfxSetPaletteEXT`, when that name gives NULL, once more as `3DFX_set_global_palette`, the extension's own name (the one 3dfx's builds carry) |
| `module` | `role path base size md5 pe_time image` | each Glide or opengl32 DLL loaded in the process (`role` = its name) |
| `swapint` | `n ret` | `wglSwapIntervalEXT` (with `-swapinterval`) |
| `case` | `n id` | a case starts (also in the call log) |
| `skipped` | `id why` | a case not run: `option`, `risky`, `abort` |
| `in` | case-specific | a case's inputs: what it draws or asks, in its own keys |
| `res` | case-specific | a case's readings, with `want...` fields where OpenGL 1.1 decides |
| `skip` | `[sub] why needs` | the case or a sub-test did not run: `why=missing` (the DLL lacks a function) or `why=m1` (`-m1`) |
| `note` | `what` | an observation that changes how later cases read (`readmode-unclear`) |
| `str` | `name e p same err [len] v` | `glGetString`: `same` = two calls returned one pointer; `v=null`, `v=bad` or the text |
| `get` | `fn e n over err v` | `glGetFloatv` (`fn=f`), `glGetIntegerv` (`fn=i`), `glGetBooleanv` (`fn=b`): read twice into differently prefilled buffers; `n` values written among the first 16, `over` written beyond |
| `isen` | `e v err` | `glIsEnabled` |
| `export` | `name p` | `GetProcAddress` on the DLL for one name |
| `proc` | `name p export inmod same err` | `wglGetProcAddress(name)` against the export of that name; `inmod` = the pointer lies in the DLL |
| `proc2` | `name same` | two `wglGetProcAddress` calls for one name agree |
| `tex` | `id level ifmt w h fmt md5 err` | a `glTexImage2D` the case made, with the md5 of the bytes it passed |
| `texsub` | `id level rect fmt md5 err` | a `glTexSubImage2D` |
| `frame` | `n swaps tag tries mode` | a frame ended: its number, the swap count, the frame tag read back, extra reads needed, the read mode |
| `swap` | `n why` | a swap outside a frame (no tag) |
| `px` | `label frame rect fmt type align bytes need over err v wm` | a read of at most 64 pixels and 1024 bytes, inline: `v` the bytes, `wm` a bitmask of the bytes the driver wrote |
| `dump` | `label frame rect fmt type align bytes need over err md5 file` | a larger read: its md5 and its `.raw` file (`file=none` with `-dump 0`) |
| `end` | `id status frames ms fpucw errs missing refused outside` | a case ended. `status`: `ok`, `partial` (a function was missing or refused), `skip`, `skip-m1`, and on abnormal ends `crash`, `hang`, `fatal`. `frames` = first,last frame; `fpucw` = the control word before and after; `errs` = GL errors left over; `outside` = pixels the case looked up outside its own reads: a probe bug, which must be 0 |
| `endcase` | `id` | the case's last line (also in the call log) |
| `crash` | `case code addr module offset in_call seq` | an exception: where it happened and in which GL call |
| `hang` | `case s in_call seq` | the watchdog fired |
| `close` | `makecurrent_null deletecontext releasedc destroywindow` | teardown |
| `free` | `ok` | `FreeLibrary` |
| `done` | `rc cases frames swaps calls ms abort listed` | the run finished; with `-list`, `done listed=1` alone |

Reads (`px` and `dump`): `rect` is x,y,w,h in window coordinates (y up), `fmt` and `type` the
`glReadPixels` arguments, `align` the pack alignment. `need` is the byte count OpenGL defines
for the request: rows padded to the alignment, the last row unpadded. `bytes` counts the bytes
in `need` that the driver wrote; `over` counts bytes it wrote past `need`, which OpenGL
forbids. With `-sentinel 1` each read is done twice, and a byte counts as written when both
buffers agree on it. With `-sentinel 0` a byte counts when it is not `a5`.

The call log holds `call <seq> <name> <args...>` before each GL or wgl call and
`ret <seq> <name> <value>` after each call that returns one, in the same scalars. Its `case`,
`frame`, `swap`, `endcase` and `crash` lines are copies of the results file's, so the two line
up. Both files are written through 64 KB buffers. These are flushed at the end of every case
(the results file also with `FlushFileBuffers` under `-sync 1`), on a crash, and when the
watchdog fires, unless a write was in progress at that moment.

### The `res` records of the per-fragment cases

| case | `res` keys |
|---|---|
| `alpharef` | `src env func ref refname n iv want want_ref match nonwhite pass`. One record per cell. The cell draws 256 alpha values (16v+u). `pass` is a 256-bit mask of the alphas whose fragment passed, and `iv` its runs as first,last pairs. `want` is the same for OpenGL 1.1, comparing against the reference converted to 8 bits rounding to nearest, ties up (`want_ref`; until observed: Q10). `src` is `alpha8`, `lumalpha`, `rgba`, `vertex_f` or `vertex_ub`. The reference as the driver stores it is the `get` after each `in sub=getref` |
| `color` | `sub=k`: one channel row of k = 0..255 through one `glColor*` form (`f3 f4 f3v f4v ub4v ub3 ub4 ub3v`). `v` is the byte read per k, `others` counts the other channels being non-zero, and `steps` lists the k where the read value changes. `want_steps` is where OpenGL 1.1's 5- or 6-bit code changes, rounding to nearest, ties up (until observed: Q11). `sub=range`: out-of-range and between-code floats (`in` gives their bits). `sub=alpha`: the alpha test with the reference equal to the fragment's own k. `sub=alpha_range` and `sub=ramp` (smooth shading) |
| `dither` | `sub in dither distinct lo hi tile`: a 16x16 block of one colour with dither off and on. `distinct` counts the different colours, `lo` and `hi` are the bytes per channel, `tile` the 4x4 pixels at (4,4). Also `sub=ramp` and `sub=clear` |
| `blend` | `set src dst err v want_ad1`: every GL 1.1 factor pair on two known colour sets. `want_ad1` is OpenGL 1.1 with destination alpha 1 (a frame buffer without alpha planes). Then `sub=invalid`: factors 1.1 allows only on the other side, and a bogus enum, each followed by `get` of the blend state |
| `fog` | `sub mode start end density proj x v want`: one row of 16 eye distances (`x`) per fog setting: off, linear, linear reversed, exp, exp2, under Quake II's frustum and under glOrtho, plus a fog-colour row. `sub=floor`: a sloped floor read as one column |

## Raw dumps

`<prefix>_<case>_<k>.raw` holds one read: a header line, then exactly `need` bytes as
`glReadPixels` returned them. Rows run bottom-up and are padded to the pack alignment (`stride`
bytes apart). The last row is unpadded (`rowbytes`).

```
MGLPROBE-RAW 1 case=<id> label=<word> frame=<n> rect=x,y,w,h fmt=e:.. type=e:.. align=<n> stride=<n> rowbytes=<n> need=<n>\r\n
```

The header follows the results grammar. The `dump` record carries the md5 of the data bytes,
so a dump can be checked against its record. Window pixel (wx, wy) is at
`(wy - y) * stride + (wx - x) * bpp`.

## The frame tag

Every frame ends with a tag at the top right: a black box at x in [W-144, W) and y in
[H-16, H). It holds 18 white-or-black cells, 8x8, at x = W-144+8j and y in [H-12, H-4).
Cells 0 and 17 are always white. Cell j (1..16) is bit 16-j of the frame number. The probe
reads the tag back along row H-8 (the `frame` record's `tag`: -1 if a marker cell is not
white, -2 if a cell is neither). A capture taken outside the driver (FX_V2_SHOT in our
glide2x) can therefore be matched to its frame. Cases draw below y = H-24.

## Cases

`probe_cases.h` is the table; this copy is checked against it by the test.

<!-- cases -->
| n | id | questions | topics | risky | what |
|---|---|---|---|---|---|
| 1 | `ident` | none | strings,defaults | 0 | identity strings, limits and the default state |
| 2 | `procaddr` | Q22 | procaddr | 0 | the names wglGetProcAddress answers, against the export table |
| 3 | `readbuf` | Q17 | readpixels,readbuf | 0 | which buffer glReadPixels reads before and after a swap; sets the read mode |
| 4 | `readconv` | Q17 | readpixels,read-format,read-stride | 0 | 565 to 888 expansion of glReadPixels, other formats, pack alignment |
| 5 | `readknown` | Q17 | readpixels,readpixels-known | 0 | glReadPixels on a frame of exactly known pixels |
| 6 | `origin` | Q2 | origin | 0 | 1-pixel rows and pixels at y=0 and y=H-1 in both 2D conventions, viewport offsets |
| 7 | `scissor` | Q2 | scissor | 0 | one-row and one-column scissors, empty and off-window scissors |
| 8 | `cull` | Q3 | cull | 0 | culling per glCullFace, glFrontFace and projection convention |
| 9 | `fancull` | Q21,Q13 | fan-cull,provoking | 0 | cull sign and flat colour of fans, strips, polygons, quads and quad strips |
| 10 | `triorder` | Q13 | triangulation | 0 | triangulation order of quads, quad strips and polygons, smooth-shaded |
| 11 | `xform` | Q12 | xform | 0 | matrix operations with known inputs, read back with glGetFloatv, and points through them |
| 12 | `snap` | Q12 | snap | 0 | edges at sixteenth-pixel offsets: pixel centres and vertex snap |
| 13 | `clip` | Q13 | clip-near,clip-far,clip-sides,guard-band,polyblend | 0 | near, far and side planes, R_PolyBlend's quad, the guard band |
| 14 | `depth` | Q1 | depth-mode,depth-scale,depth-invert,depth-clear | 0 | depth resolution, ortho depth, the clear value, depth ranges and inversion |
| 15 | `clear` | Q23 | clear-forms | 0 | each clear form with the depth test on and off, then a known draw |
| 16 | `depthoff` | Q24 | depth-off | 0 | a quad with the depth test off, then a test-on quad behind it |
| 17 | `polyoffset` | none | poly-offset | 0 | polygon-offset pairs, flat and sloped |
| 18 | `texenv` | Q8 | texenv,tmu | 0 | texenv mode by base format, and SGIS two-unit combinations |
| 19 | `texunit_off` | Q8 | tex-unit-off,tmu | 0 | GL_TEXTURE_2D off on unit 0 and on unit 1 |
| 20 | `fmt_ramp` | Q9 | fmt-ramp | 0 | 0-255 ramps per channel through every internal format |
| 21 | `fmt_codes` | Q9 | fmt-codes | 0 | every 16-bit texel code of 565, 4444 and 1555 |
| 22 | `pal_tex` | Q9 | palette | 0 | shared and per-texture palettes, gl3DfxSetPaletteEXT, a palette change between draws, a 2x2 level packed tightly |
| 23 | `mip_incomplete` | Q9 | mip-incomplete | 0 | incomplete mipmap chains |
| 24 | `mip_levels` | Q9 | mip-levels | 0 | colour-coded mip levels at the selection boundaries |
| 25 | `texcoord` | Q12 | texcoord-scale,texcoord-offset,texcoord-clamp | 0 | texture-coordinate scale per aspect, half-texel offsets, repeat and clamp |
| 26 | `tex_big` | Q18 | tex-big,tex-aspect | 1 | textures over 256 texels and over 8:1 |
| 27 | `texorder` | Q19 | tex-overwrite | 0 | a texture overwritten between two draws: after a large draw, on unit 1, respecified |
| 28 | `alpharef` | Q10 | alpha-ref | 0 | the alpha test per compare function and reference value, three texture formats |
| 29 | `color` | Q11 | color-k,color-range | 0 | colour conversion for every k, as floats and as bytes, out of range included |
| 30 | `dither` | Q11 | dither | 0 | GL_DITHER on and off |
| 31 | `blend` | none | blend | 0 | every source and destination blend factor |
| 32 | `fog` | none | fog | 0 | fog modes with their start, end, density and colour |
<!-- /cases -->

Every frame starts from the same base state: OpenGL's initial state, with
`glOrtho(0, W, 0, H, -1, 1)` so that a vertex at (x, y) lands on window pixel (x, y). The frame
is cleared to black with the depth test on, then the test is turned off. Only milestone-1
functions put the state back, except where a case used another function, which then undoes its
own change. Case `readbuf` runs before every case that reads pixels, because it decides which
buffer they read.

## The plan's WP2 list, item by item

The WP2 row of the plan names the questions Q1-Q3, Q8-Q13, Q17, Q19 and Q21-Q24, and a list of
items. The quality reading's E2c list is written into the plan because that reading lives only
in a session scratchpad. The test reads both from the plan. It fails if a question has no
case, if an item below is missing or its wording drifts from the plan, or if a topic here names
no case.

<!-- wp2-items -->
| plan item (verbatim) | topics | cases |
|---|---|---|
| format-conversion ramps and every 16-bit code | fmt-ramp,fmt-codes | fmt_ramp, fmt_codes |
| per-texture palettes | palette | pal_tex |
| incomplete mip chains | mip-incomplete | mip_incomplete |
| textures over 256 and over 8:1 | tex-big,tex-aspect | tex_big |
| the texture-coordinate scale, offsets and clamp bits | texcoord-scale,texcoord-offset,texcoord-clamp | texcoord |
| the alpha reference per compare function and value | alpha-ref | alpharef |
| the colour conversion for every k, out of range included | color-k,color-range | color |
| vertex snap and transform arithmetic with known matrices | snap,xform | snap, xform |
| the clip planes (near, far, the four sides) and the guard band | clip-near,clip-far,clip-sides,guard-band | clip |
| origin and scissor edge rows | origin,scissor | origin, scissor |
| the depth mode, ooz scale, inversion and clear value | depth-mode,depth-scale,depth-invert,depth-clear | depth |
| each clear form, with the depth test on and off | clear-forms | clear |
| the depth test off, then a quad behind | depth-off | depthoff |
| polygon-offset pairs | poly-offset | polyoffset |
| fog modes to `guFog*` arguments and table bytes | fog | fog (the probe drives the modes; g2rec records the `guFog*` side) |
| texenv by base format to the combine arguments and the TMU assignment | texenv,tmu | texenv, texunit_off (g2rec records the combine arguments) |
| GL_TEXTURE_2D off on unit 0 and on unit 1 | tex-unit-off | texunit_off |
| blend factors | blend | blend |
| culling | cull | cull |
| mip-level boundaries with colour-coded levels | mip-levels | mip_levels |
| `glReadPixels` on a known frame buffer | readpixels-known | readknown |
| a texture overwritten between two draws | tex-overwrite | texorder |
<!-- /wp2-items -->

The row ends "Run against all four 3dfx builds". That is DN1 work for the observer (WP11),
with this probe unchanged.

## Reading results on the host

```python
import sys; sys.path.insert(0, "voodoo-cleanroom/minigl/probe")
import probefmt
r = probefmt.parse_results("r.txt")           # strict: a line that breaks the grammar raises
for cid in r.order:
    c = r.cases[cid]
    print(cid, c.status, len(c.res()))
cell = r.cases["alpharef"].res(src="alpha8", env="replace", func="e:0204", refname="half")[0]
print(cell.val("want_ref"), cell["iv"], cell.one("pass").value)   # 128 [...] b'...'
raw = probefmt.read_raw("r_color_1.raw")      # header fields + the bytes; raw.pixel(x, y)
```

`format_line(parse_line(line)) == line` for every line the probe writes, so two runs can be
compared record by record and re-written without loss. Floats come back from their bits
(`Typed.value`), never through a decimal.

## Tests

`tests/python/test_minigl_probe.py` (from the repo root:
`python3 -m pytest -q -p no:cacheprovider tests/python/test_minigl_probe.py`):
- **build**: `build.sh` succeeds, builds byte-identically twice and writes nothing into this
  directory. Read from the PE itself, the exe imports KERNEL32 and USER32 only, has no
  instruction a P54C lacks, and is a Windows 4.0 GUI program. It SKIPS loudly without mingw.
- **coverage**: every question and every item of the plan's WP2 row has a case, the items word
  for word. Each item's topics name exactly the cases listed beside it. This README's case table
  is `probe_cases.h`, as the compiler sees it, and every case has its function.
- **format**: `probefmt.py` round-trips a synthetic results file holding every scalar form and
  edge case, and refuses 25 kinds of malformed line. A host build of `probe_fmt.h` writes exactly
  what `probefmt.py` writes for the same values, and its MD5 agrees with hashlib for 0 to 300
  bytes. Every `rec()` and `mark()` format in the sources yields grammatical lines and is passed
  the number of arguments its conversions take. Every tag and key the sources write is in the
  record table above.
- **tables**: every `GL_` constant in `probe_gl.h` equals mingw's `GL/gl.h` and `GL/glext.h`.
  The function table agrees with `../exports.txt` on stack bytes and milestone-1 ownership, and
  the probe calls every name mglx implements in milestone 1.
- **Wine** (opt-in, `MGLPROBE_WINE=1`; SKIPS loudly otherwise): the probe runs against Wine's
  opengl32 in `retro-wine-gl:bookworm`, and the output is checked as described above (two more
  runs check `-list` and a missing DLL). Set `MGLPROBE_DLL=<path>` to run it against another DLL,
  such as an mglx build; the test then checks only the form of the output.

`tests/native/test_minigl_probefmt.c` (run by `tests/run_all.sh`) checks the C writer on its own:
the RFC 1321 test vectors and every padding boundary, and each conversion against the line it
must write and the line a bug would write.
