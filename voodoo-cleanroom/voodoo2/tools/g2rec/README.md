# g2rec, mglspy, g2diff, shotmatch: the instruments at mglx's two boundaries

mglx (`voodoo-cleanroom/minigl/`) has to do what 3dfx's Quake II MiniGL (332ee07b, the
reference) does at the two places anyone can see: the **Glide calls** it makes, and the
**pixels** that end up on the screen. These four tools are how that is checked (plan
`voodoo-cleanroom/docs/v2-minigl-plan.md` sections 6.3, 6.4 and 6.6, work package WP1):

| tool | what it is | where |
|---|---|---|
| **g2rec** | a `glide2x.dll` that logs every Glide 2 call and its data, then forwards it to the real Glide renamed `G2NEXT.DLL` (proxy mode), or answers it itself (fake mode, the Wine harness's Glide) | this folder |
| **mglspy** | an OpenGL MiniGL shim that logs what the **game** asks of its MiniGL, then forwards to the MiniGL renamed `MGLNEXT.DLL` | `../mglspy/` |
| **g2diff.py** | compares two g2rec logs as sequences of (state, drawn triangle) | `../g2diff.py` |
| **shotmatch.py** | compares four runs' captured frames (R1, R2 = the reference twice; M1, M2 = mglx twice) and writes the verdict `gate.py` reads | `../shotmatch.py` |

All four only observe. Nothing here is 3dfx's code, and none of it reads 3dfx's MiniGL: mglspy
sits on the game's side of the MiniGL and logs nothing the MiniGL answers (plan 6.3), and
g2rec sits below it, at the Glide calls, which is our own boundary.

## Contents

1. [Building](#building)
2. [Staging on the box](#staging-on-the-box)
3. [Environment variables](#environment-variables)
4. [The log format](#the-log-format)
5. [What is logged when](#what-is-logged-when)
6. [g2rec: Glide 2 specifics, and fake mode's answers](#g2rec-glide-2-specifics-and-fake-modes-answers)
   - [The transport](#the-transport) (`_fxV2XGetTransport@4`, mglx's step C)
7. [mglspy: OpenGL specifics](#mglspy-opengl-specifics)
8. [g2diff: usage and verdicts](#g2diff-usage-and-verdicts)
9. [g2diff: normalisation rules](#g2diff-normalisation-rules) (written before the first diff)
10. [shotmatch](#shotmatch)
11. [Limits](#limits)
12. [Tests](#tests)

## Building

```
bash voodoo-cleanroom/voodoo2/tools/g2rec/build.sh  [outdir]   # default tools/g2rec/out/
    -> <outdir>/glide2x.dll        proxy: logs, then forwards to G2NEXT.DLL
    -> <outdir>/fake/glide2x.dll   fake:  logs, then answers itself (no Voodoo)
bash voodoo-cleanroom/voodoo2/tools/mglspy/build.sh [outdir]   # default tools/mglspy/out/
    -> <outdir>/mglspy.dll
```

`out/` is gitignored everywhere under `voodoo-cleanroom/`. The toolchain is mingw
(`i686-w64-mingw32-*`) with the plan's section 5.2 flags: `-O2 -march=pentium -mtune=pentium`,
no C runtime (`-nostdlib`; kernel32 and user32 only), and
`-fno-tree-loop-distribute-patterns` so no loop becomes a `memcpy` call there is no runtime to
answer.

Each DLL is made from a **signature table** by `gen.py`:

- `sigs.txt` (g2rec, 163 rows): every export of 3dfx's glide2x 3.02.02
  (`../g2shot/exports.txt`) with its stack pop, call class, argument types and flags. g2rec
  exports one name more, 164 in all: our Glide 2 fork's private `_fxV2XGetTransport@4`
  ([The transport](#the-transport); `gen.py`'s `G2_EXTRA`), which is written by hand in
  `g2rec_xport.h` rather than generated, because it is not a call to record but an interface
  to answer.
- `../mglspy/glsigs.txt` (mglspy, 374 rows): the 368 exports of `minigl/exports.txt` at their
  ordinals, plus the six extension names a MiniGL hands out through `wglGetProcAddress`:
  `wglSwapIntervalEXT`, `glColorTableEXT`, `glSelectTextureSGIS`, `glMTexCoord2fSGIS`,
  `glMTexCoord2fvSGIS` and `gl3DfxSetPaletteEXT`. `mkglsigs.py` made it from mingw-w64's
  public-domain `GL/gl.h` and hand-written rows; a test holds the table to that script's output.

`gen.py` writes `<tool>.c` (the tables), `stubs.s` (one stub per export: push the index, save
the caller's x87 control word with `fnstcw`, call `rt_enter`), the `.def` files and, for fake
mode, `fakestubs.s`. The C side is shared: `rec_rt.h` (log file, number formatting with no FPU,
MD5, frame filter, environment views) and `rec_core.h` (entry and exit of every call); the
tool's own part is `g2rec_hooks.h` / `g2rec_fake.h` or `../mglspy/mglspy_hooks.h`.

### Signature tables

One row per export, `#` comments, blank lines ignored:

```
<export>@<pop> <class> <ret> [<name>:<type> ...] [!fake] [!through]
_grTexSource@16 state void tmu:e start:a evenOdd:x info:ti
glTexImage2D@36 tex void target:ge level:i internalformat:i width:i height:i border:i format:ge type:ge pixels:img
```

- `<export>` is the decorated name the DLL exports (`_grTexSource@16`; the log shows
  `grTexSource`), `<pop>` the bytes its `__stdcall` pops. `gen.py` refuses a table whose names
  or pops differ from the reference list, or whose argument sizes do not add up to the pop.
- `<class>`: `setup misc swap state tex draw lfb query`, and for mglspy also `geom` (a vertex
  call: logged as draw) and `attr` (a colour, normal or texture coordinate: draw inside
  `glBegin`/`glEnd`, state outside). See [What is logged when](#what-is-logged-when).
- `<ret>`: `void i u x b f p a u16 h ge`; g2rec logs a non-void return (except `f`) as `.ret`;
  mglspy never logs what comes back. A row that returns a float is never called through the
  recorder (the stub would lose `st(0)`); `gen.py` refuses one that would be.
- `!fake`: fake mode answers with a function in `g2rec_fake.h` (otherwise it returns 0).
  `!through`: the call comes back through the recorder even though nothing is logged from its
  return (g2rec's `grBufferSwap`, which advances the frame afterwards).

#### Argument types

| type | printed as | type | printed as |
|---|---|---|---|
| `i`, `c` | signed decimal | `p`, `img` | `p:` 8 hex digits (`img`: an image the tool hashes by the unpack rule) |
| `u`, `e`, `b` | unsigned decimal | `h` | `h:` 8 hex digits (a handle) |
| `x` | `0x` hex, no leading zeros | `a` | `a:` hex (a TMU address) |
| `ge` | a GL enum: `0x` and 4 hex digits (8 above `0xffff`) | `fn`, `out` | `fn:` / `o:` 8 hex digits |
| `u8`, `i8`, `u16`, `i16` | the low byte or word, in decimal | `s` | `s:"..."` |
| `f` | `f:` the float's bits | `v`, `vn`, `in` | `v`, `vn`, `in`, the data on `.v` / `.i` lines |
| `d` | `d:` the double's bits, high dword first (two stack dwords) | `ti` | `ti:small,large,aspect,fmt,p:data` |
| `arr:<e>:<n>` / `arr:<e>:@arg` | `[..]` inline, `n` elements or the count another argument holds (an `.md5 ... arr` line past 16) | `pv:<e>` | as `arr`, sized by the `pname` argument (`glFogfv`, `glTexParameterfv`-style calls) |
| `pfd` | `pfd:size=..,flags=..,type=..,color=..,alpha=..,accum=..,depth=..,stencil=..,aux=..,layer=..` | `raw` | 8 hex digits |

Element types `e` of `arr`/`pv`: `f d i u s us b ub`.

### The audit

`audit.py` fails the build when a DLL:

- holds an instruction a P54C lacks (CMOV, MMX/SSE registers, FCOMI/FUCOMI, SYSENTER, UD2):
  `.243` is a Pentium 166;
- holds any x87 instruction but the stubs' `fnstcw` (and, in fake mode, the one `flds` of
  `guFogTableIndexToW`'s canned answer): a recorder must not change the FPU state it records;
- does not export exactly the reference list (mglspy: each name at its ordinal), plus the names
  `--extra` gives (g2rec: `_fxV2XGetTransport@4`);
- imports from anything but `G2NEXT.DLL` (proxy only), `KERNEL32` and `USER32`. The transport
  is never imported: proxy mode looks it up in `G2NEXT.DLL` at its first call, so 3dfx's
  glide2x, which has no such export, still loads behind g2rec.

Both DLLs link at a fixed image base (g2rec `0x62a00000`, mglspy `0x62c00000`) with no
timestamp, so the bytes do not depend on where they were built.

## Staging on the box

Through `../../v2run.py` (paths relative to `voodoo-cleanroom/voodoo2/`):

```
# g2rec in front of our Glide 2 (or 3dfx's: --stage G2NEXT.DLL=<3dfx glide2x>)
python3 v2run.py ... --dll tools/g2rec/out/glide2x.dll --stage G2NEXT.DLL=out/glide2x_v2.dll \
    --env G2REC_LOG='C:\V2\g2rec.log' --env G2REC_FRAMES=340-365 --env G2REC_FRESH=1

# mglspy in front of a MiniGL (the game loads <gl-driver>.dll; the MiniGL is MGLNEXT.DLL)
python3 v2run.py ... --dll out/glide2x_v2.dll --gl-driver mglspy \
    --gl-dll tools/mglspy/out/mglspy.dll --stage MGLNEXT.DLL=../minigl/out/mglx.dll \
    --env MGLSPY_LOG='C:\V2\mglspy.log' --env MGLSPY_FRAMES=340-365 --env MGLSPY_FRESH=1
```

`--stage` takes a file on this host: mglx's build as above, or a host copy of the reference
MiniGL for the reference runs.

- **On `.243` put the log on E:** (`E:\V2\g2rec.log`, in a folder that exists: the recorder
  does not create one). C: is small there (433 MB free when last measured; v2run's game folder
  and its `C:\V2` are on it), and a window with `DUMP=1` can write `MAX` + `DUMP_MAX`, 512 MB
  by default. The examples above keep v2run's `C:\V2` for brevity.
- **v2run.py does not fetch these logs yet** (it fetches `mglx.log`, `trace.log` and the
  captures). Read them back with the agent's `DOWNLOAD`, never `EXEC type` on Win9x, and put
  an mglspy log in the run's result folder as `mglspy.log` for shotmatch to find.
- A spy in front of mglx is not "mglx's run" to v2run (`--gl-driver mglx` checks the staged
  DLL's `RT_VERSION`, and mglspy has none), so mglx's own proof (`MGLX_LOG`) is not collected
  in that run. Spy runs are for coverage and for g2diff's inputs, not for the verdict's pixels.
- Use `FX_GLIDE_NO_SPLASH=1` in every run that is compared with another: our Glide counts its
  splash's swaps, 3dfx's runs its splash inside the DLL.
- Keep a recorder out of any timed run. It adds work to every call.

## Environment variables

Every variable is read once, at the first call (never in `DllMain`). The prefix is `G2REC_`
for g2rec and `MGLSPY_` for mglspy.

| variable | meaning | default |
|---|---|---|
| `LOG` | the log file; `off`, `0` or `none` turns logging off. A path that cannot be opened (its folder does not exist) logs beside the DLL instead, with a `!!!` line naming it; only when that fails too is nothing logged | `g2rec.log` / `mglspy.log` beside the DLL |
| `FRESH` | `1`: the first session of a process truncates the log (later sessions append) | append |
| `FRAMES` | the frame window: `a-b,c,...`, at most 16 ranges. Frames count from 1 | every frame |
| `OUTSIDE` | what is logged outside the window: `none`, `state` or `all` | `state` |
| `MAX` | the most bytes the log file may hold (4096 or more) | 268435456 (256 MB) |
| `FLUSH` | `1`: write every line at once (slow; for a crash) | flush at each swap |
| `DUMP` | `1`: also write the bytes of every hashed block to `<LOG>.bin` | off |
| `DUMP_MAX` | the most bytes the dump may hold | 256 MB |
| `SESSION` | set by the tool itself: which load of the DLL this is in the process | |
| `XPORT` | g2rec: `0` refuses the transport (`_fxV2XGetTransport@4` returns NULL, logged), so the MiniGL falls back to step B | offered |
| `XPORT_WORDS` | g2rec fake mode: the memory FIFO's size in dwords | 4096 |
| `XPORT_V2TC` | g2rec fake mode: `1` sets the transport's flags bit 0 (Glide's vertex continuation live), so a draw after packets without `forget()` is an alarm | 0 |
| `XPORT_PACKED` | g2rec fake mode: `1` shows the packed colour form (one ARGB word, paramMask bit 28), the `GLIDE_PACKED_RGB=1` build; otherwise the unpacked form the deployed fork sends ([The transport](#the-transport)) | unpacked |
| `MGLSPY_NEXT` | the MiniGL to forward to: a bare name is looked for beside mglspy, a path is taken as given | `MGLNEXT.DLL` |

A value that does not parse is reported in the log as a `!!!` line, and the safe reading
applies: a bad `FRAMES` logs **no** window, never silently every frame; a bad `MAX` keeps the
default cap; a bad `OUTSIDE` means `state`.

`SESSION` lives in the process environment, which outlives the DLL, so a `vid_restart` that
unloads and reloads the Glide or the MiniGL starts session 2 in the same log, and frame
numbering starts again at 1. g2diff and shotmatch read one session (`--session`,
`--spy-session`).

## The log format

Plain ASCII, one line per record, CRLF line ends. A line longer than 4 KB is cut and ends in
` +trunc` (g2diff treats such a call as unknown, never as compared).

### Header (each session)

```
# g2rec 1 session=1 pid=4021 tick=88219 qpf=000000000012d687
# exe C:\GAMES\QUAKE2\QUAKE2.EXE
# dll C:\GAMES\QUAKE2\glide2x.dll
# log C:\V2\g2rec.log max=268435456 frames=340-365 outside=state dump=0 flush=0
# sigs md5=<md5 of sigs.txt> n=163 mode=proxy        (fake: mode=fake)
# next C:\GAMES\QUAKE2\G2NEXT.DLL                     (proxy only)
```

mglspy writes `# mglspy 1 ...`, `# sigs md5=... n=374 exports=368` and
`# next <path> loaded` (or `NOT LOADED error=<n>`, followed by a `!!!` line). The `# log`
path may contain spaces; read it with
`^# log (.*) max=(\d+) frames=(\S+) outside=(\S+) dump=(\d+) flush=(\d+)$`.

### Frames

Frame 1 is everything before the first buffer swap. After each swap returns:

```
@swap 1 interval=1 tick=91220 qpc=00000000a0b1c2d3 qpcx=00000000a0b1d001 cw=027f calls=812   (g2rec)
@swap 1 qpc=00000000a0b1c2d3 cw=027f calls=812                                               (mglspy)
```

`N` is the frame that just ended; `interval` is `grBufferSwap`'s argument; `tick` and `qpc` are
taken at the swap's entry, `qpcx` when it returned; `cw` is the x87 control word the caller had
at the swap; `calls` counts every call of the frame, logged or not. **The swap call itself has
no call line**: the `@swap` line stands for it.

`@window N` marks the start of a frame inside `FRAMES` (written at the start when frame 1 is in
it), `@window-end N` the last frame of a window.

### Calls

```
grTexSource 0 a:12000 0x3 ti:8,0,3,10,p:00a4c010
grDrawTriangle v v v
.v 43a00000 43700000 3f000000 437f0000 ... (15 floats)
```

The call's name, then one token per argument:

| token | argument |
|---|---|
| `123`, `-4` | integers, enums and booleans, in decimal |
| `0x1f` | a hex mask or bit field (Glide's `FxU32` masks) |
| `0x0de1` | a GL enum: 4 hex digits, 8 above `0xffff` |
| `f:3f800000` | a float, as its bits |
| `d:3ff0000000000000` | a double, as its bits, high dword first (`struct.unpack('>d', bytes.fromhex(h))`) |
| `p:0040a000`, `h:`, `fn:`, `o:`, `a:` | a pointer, a handle, a callback, an out pointer, a TMU address |
| `s:"text"` | a string (200 characters at most, a longer one ends `..."`; `\"`, `\\` and `\xNN` escaped) |
| `[3f800000,00000000,...]` | an inline array: floats as bits, integers in decimal, doubles as 16 hex digits |
| `[300]` | an array too long to inline (more than 16): its md5 follows on an `.md5 ... arr` line |
| `v`, `vn`, `in` | a Glide vertex, a vertex list, an index list: the vertices follow on `.v` lines |
| `ti:small,large,aspect,fmt,p:data` | a `GrTexInfo` |
| `pfd:size=..,flags=..,...` | a `PIXELFORMATDESCRIPTOR`: the fields a MiniGL decides on |
| `null`, `v:null`, ... | a null pointer |

The x87 control word is never assumed: g2rec and mglspy read it in the stub, before any of
their code runs, and log `@cw 027f frame=N at=<name>` whenever it differs from the last call's.

### Continuation lines (after the call they belong to)

| line | meaning |
|---|---|
| `.v x y z r g b ooz a oow s0 t0 w0 s1 t1 w1` | a Glide 2 vertex: 15 floats as bits (no leading zeros) |
| `.v +N not logged`, `.v bad-index I` | a vertex list longer than 64 vertices; an index past 65535 |
| `.i 0 1 2 ...` | the index list of `grDrawPolygonVertexList`-style calls |
| `.md5 <hex> n=<bytes> <note> [dump=<offset>]` | the md5 of data the call hands over; `dump=` is its offset in `<LOG>.bin` |
| `.md5 null`, `.md5 skipped <why>` | null data; data that could not be sized (said why) |
| `.hex <bytes> n=64 fog` | g2rec: the fog table, whole |
| `.ret <value>` | what came back (g2rec only) |
| `.out ...` | what a query filled in (g2rec only: `num_sst=`, `pixelsIn=`, `processed=`, `ptr=` ...) |
| `.ae I v:[..] c:[..] t:[..]` | mglspy: `glArrayElement(I)`'s values from each enabled array |
| `.arr v <md5> n=...`, `.arr v skipped ...` | mglspy: the md5 of the elements `glDrawArrays`/`glDrawElements` read from one array |

The md5 notes say how the data was sized, e.g.
`mip lods=0-8 aspect=3 fmt=5`, `lod=2 64x64x1 rows=0-63`, `pal 0-255`, `ncc`, `state`,
`lfbw 64x8x2`, `texsubimage2d 2x2 fmt=0x1908 type=0x1401 align=4 row=0 skip=0,0`.

### Other `@` lines and alarms

| line | meaning |
|---|---|
| `@env at grSstWinOpen` then `@env win32 ...`, `@env crt:<dll> ...` | the environment in two views, at `grGlideInit` and `grSstWinOpen` (below) |
| `@thread <tid> frame=N at=<name>` | a call from a different thread than the last one |
| `@cap bytes=N frame=F` | the log reached `MAX`; nothing more but the summary is written |
| `@end at=<why> frame=N calls=N lines=N capped=0|1 popbad=N` | the closing summary (at `grGlideShutdown`, `wglDeleteContext`, and at DLL detach) |
| `@cwseen 027f N` | each x87 control word seen, with its call count |
| `@count <name> N` | each function's call count, logged or not |
| `@xport get abi=N -> p:<ptr> ...` | g2rec: a `_fxV2XGetTransport@4` call and what was returned (proxy: forwarded to `G2NEXT.DLL`, or NULL and why) |
| `@xport layout serial=N paramIndex=0x.. paramMask=0x........ cullStripHdr=0x........ vertexBytes=N` | g2rec fake mode: the vertex layout in force, each time the state calls change it - in a step B run too, so a tool can convert step B's Glide calls with the layout step C saw |
| `@pkt3 hdr=0x........ cmd=tris|start|cont k=N words=N pmask=0x........ pc fan cull neg nopp [pad=N]`, then one `@pv` line of hex words a vertex | g2rec fake mode: one decoded packet 3 the MiniGL committed, in the window's frames, at the next Glide call (or `makeRoom`, `forget`) after it was committed |
| `@xport end at=<why> gets=N packets=N vertices=N words=N makeroom=N wraps=N forget=N hash=0x........ alarms=N` | g2rec fake mode: the session's transport totals, counted over every frame whether logged or not. `hash` is 32-bit FNV-1a over every committed word (headers and dummy words included) in commit order: two runs that must write the same packets can be compared with it, if nothing the game draws depends on the clock (Quake II's console cursor does: `minigl/wine/q2pkt.sh`) |
| `!!! <what> <detail>` | an alarm: always written while the log is open, whatever the filter says |

Alarms: a bad environment variable; g2rec's transport checks (`!!! XPORT ...`,
[The transport](#the-transport)); a `LOG` path that could not be opened (`!!! G2REC_LOG
E:\V2\g2rec.log could not be opened (error 3) - this log is beside the DLL instead`: the log
then sits at the default path, and its `# log` line names where it really is) or a dump file
that could not be opened (`!!! G2REC_DUMP ... - NO raw dump`); `POP` (the target popped a
different number of bytes than its export declares - a signature-table error); mglspy's `MISSING <name>` (the next MiniGL does
not export a name the game called; the call returns 0) and `UNRECORDED wglGetProcAddress
s:"<name>"` (a name mglspy does not record: calls through that pointer are not logged). g2diff
fails a log that carries a `!!!` line unless `--allow-alarms`.

The two environment views answer Q14 (does a MiniGL set `SST_DUALHEAD` before it opens Glide,
and how): `win32` is the process block (`SetEnvironmentVariableA`, and msvcrt's `_putenv`), a
`crt:<dll>` line is that C runtime's own copy (`_environ`, `getenv`). Variables starting `SST`,
`FX_`, `GLIDE`, `3DFX`, `MGL` and `MESA` are listed. A statically linked runtime's copy cannot
be seen from outside.

## What is logged when

Every row of a signature table has a class:

| class | examples | logged |
|---|---|---|
| setup, misc | `grGlideInit`, `grSstWinOpen`, `wglCreateContext`, `guFogGenerateExp` | always |
| swap | `grBufferSwap`, `wglSwapBuffers` | as the `@swap` line, always |
| state, tex | `grAlphaBlendFunction`, `grTexDownloadMipMap`, `glEnable`, `glTexImage2D` | inside the window, and outside it unless `OUTSIDE=none` |
| draw, lfb, query | `grDrawTriangle`, `grLfbLock`, `grSstScreenWidth`, `glVertex3f`, `glGetIntegerv` | inside the window (or with `OUTSIDE=all`) |
| attr (mglspy) | `glColor4f`, `glTexCoord2f`, `glNormal3f` | as draw between `glBegin` and `glEnd`, as state outside |

`OUTSIDE=state` is the default because g2diff replays the whole session's state: a texture
downloaded at level load and a blend function set three frames before the window decide what
the window's triangles look like.

## g2rec: Glide 2 specifics, and fake mode's answers

Data is sized the way Glide reads it, from the call's own arguments: a mipmap chain is every
level from large to small (`lod` 0 is 256 texels on the long side, the aspect shortens the
other, formats below 8 are one byte a texel); a partial download is its rows; a palette its
entries (4 bytes each); an NCC table 112 bytes; `grGlideGetState`'s block 312 bytes; an LFB
write its rows at its stride. The gu texture manager's mipmaps are followed so that
`guTexDownloadMipMap` can be sized too (`.md5 skipped mmid not allocated in this log` when the
allocation happened before the log started).

**Fake mode** (`out/fake/glide2x.dll`) records every call exactly as proxy mode does and then
answers it itself. It is the Glide of the Wine harness (plan 6.3), and it never claims to be
Glide: `grGlideGetVersion` answers `g2rec fake glide2x (no Voodoo)`. Its answers:

| call | answer |
|---|---|
| `grSstQueryHardware`, `grSstQueryBoards` | one board: `GR_SSTTYPE_Voodoo2`, 4 MB frame buffer, fbiRev 2, two TMUs of 4 MB (the 12 MB card `.243` has) |
| `grSstWinOpen` | success for every resolution; remembers its size |
| `grSstScreenWidth`/`Height` | that size (640x480 before any open) |
| `grSstVRetraceOn`, `grSstControl` | 1 |
| `grTexMaxAddress` | 4 MB - 8; `guTexMemQueryAvail`: 4 MB |
| `grTexCalcMemRequired`, `grTexTextureMemRequired` | each level rounded up to 8 bytes, summed - an **estimate**; mglx must work with whatever the real Glide answers |
| `grLfbLock` | a zeroed buffer of the remembered size, stride 2048 (16-bit) or 4096 (32-bit modes); `GR_LFBWRITEMODE_ANY` reads as 565, `GR_ORIGIN_ANY` as upper left. After a write lock, `grLfbUnlock` logs the md5 of what the caller wrote (`lfb written`) |
| `grLfbReadRegion` | zeros; `grLfbWriteRegion`: success, nothing stored |
| `grGlideGetState` | 312 zero bytes |
| `guFogGenerateExp`/`Exp2`/`Linear` | a zero table |
| `guFogTableIndexToW` | Glide 2's own answer, `2^(3+(i>>2)) / (8-(i&3))` rounded to a float once (an interface fact, so a fog table a GL builds from it under the fake is the one it builds on the board) |
| `grTriStats`, `grSstPerfStats` | zeros |
| `guTexAllocateMemory`, `guTexGetCurrentMipMap` | `GR_NULL_MIPMAP_HANDLE`: the fake has no gu texture memory |
| `guEndianSwapWords`/`Bytes` | the swap |
| every other call | returns 0 (`xor eax,eax; ret N` with the export's own pop) |

### The transport

Our Glide 2 fork exports `_fxV2XGetTransport@4` (ABI 1, interface:
`minigl/src/mgl_transport.h`): Glide's CMDFIFO pointer and room, the packet 3 header and
parameter mask of the vertex layout in force, a state serial, flags, and two callbacks
(`makeRoom`, `forget`). mglx's step C writes packet 3 triangles straight into the FIFO with it
(Voodoo 2 spec 11.3.6) and commits them by moving `*fifoPtr` and `*fifoRoom`.
`g2rec_xport.h` holds g2rec's side of it, in each mode:

- **Proxy mode forwards** - a decision, recorded here: the call goes to `G2NEXT.DLL`'s own
  export and its answer is passed back and logged (`@xport get`). A spy run on the box therefore
  runs mglx's step C exactly as it would without g2rec (it does not drop silently to step B),
  and the log says the triangles from then on are in the FIFO, not in the log. For every draw
  as a Glide call, run mglx with `MGLX_TRANSPORT=0`. Behind 3dfx's glide2x, which has no such
  export, the answer is NULL and mglx uses step B; the line says so.
- **Fake mode answers** with a memory FIFO (`XPORT_WORDS` dwords, filled with a canary) and
  decodes every committed packet into `@pkt3`/`@pv` lines at the next Glide call, so a packet
  sits in the log between the Glide calls around it. Every check is a `!!! XPORT` line: a word
  written past the committed end (the canary must survive in the 256 words after `*fifoPtr`);
  a hole (a canary inside a committed packet); where a header is due, a word that is not a
  packet 3 header, or a header counting more words than were committed; `*fifoRoom` not lowered
  by exactly the bytes committed; `*fifoPtr` outside the FIFO; a parameter mask that is not the
  layout's; packets committed while the LFB is locked; with `XPORT_V2TC=1`, a draw after
  packets with no `forget()`. `makeRoom` past the end wraps to the start.
- **The layout** (paramIndex, then paramMask, cullStripHdr and vertexBytes) follows the state
  calls the fake already logs: the colour, alpha and texture combine, the depth buffer and fog
  modes, the STW hint and the cull mode. That rule is ours, read from Glide 2's API, and it
  stays *until observed*: the fork's own computation could differ for the same calls. Its
  paramIndex-to-header half is checked against the fork's packet oracle (`fork_pktref_seq`,
  run as a black box) for all 256 paramIndex values and three cull modes
  (`tests/python/test_g2rec_xport.py`).
- **The colour form** (2026-12-23). The fake shows the unpacked form by default: R, G, B and A
  are each a float word, and paramMask bit 28 is clear. That is what the fork sends since
  `3184842`/`e2706dd` (`GLIDE_PACKED_RGB=0`), and `.243` runs that build.
  `G2REC_XPORT_PACKED=1` shows the packed form instead: one ARGB word whenever RGB is set, and
  bit 28. That is the `GLIDE_PACKED_RGB=1` build, the first transport branch's (`26b5243`). The
  `@xport get` line names the form. Both forms equal the oracle built the same way: all 768
  layouts, built by `voodoo2/tools/pktref_build.sh <fork> unpacked|packed <outdir>`, which
  checks the form it built and writes nothing into the fork checkout.

`voodoo2/tools/pktdiff.py` reads these lines: `tris` reduces a step B log and a step C log to
one per-frame triangle list, `stream` compares two step C logs' packets word for word.

## mglspy: OpenGL specifics

- **Forwarding.** The next MiniGL is loaded at the first call (never in `DllMain`). Each export
  is a tail stub: the MiniGL runs on the game's own stack frame. Only `wglSwapBuffers` (the
  frame counter) and `wglGetProcAddress` come back through mglspy, and neither logs what came
  back.
- **Extensions.** For a name mglspy records, `wglGetProcAddress` hands the game mglspy's own
  stub and makes the MiniGL's pointer that stub's target, so every call through the pointer is
  logged under the extension's name (`glMTexCoord2fSGIS 0x835e f:3f000000 f:3e800000`). The
  `wglGetProcAddress s:"glMTexCoord2fSGIS"` line itself is logged as a setup call. For an
  exported name, the stub keeps the next DLL's export of that name as its target (a MiniGL's
  `wglGetProcAddress` and its export of the same name are taken to be one function). A name
  mglspy does not record goes back untouched, with an `!!! UNRECORDED` line.
- **Client state is followed**, so data can be sized: `glPixelStore` unpacking (alignment, row
  length, skips) for every image call (`glTexImage2D`, `glTexSubImage2D`, `glColorTableEXT`,
  `glBitmap`, `glPolygonStipple`, `glDrawPixels`), and the vertex arrays (`gl*Pointer`,
  `glEnable`/`DisableClientState`, `glInterleavedArrays`, `glPush`/`PopClientAttrib`) for
  `glArrayElement` (`.ae`) and `glDrawArrays`/`glDrawElements` (`.arr`).
- **Nothing the MiniGL returns is logged** (`glGet*` answers, `glGetError`, the pixel format it
  chose). DN1 now allows observing 3dfx's MiniGL at our boundaries, but this tool keeps to the
  game's side; logging returns would be a change to this rule, written here first.

## g2diff: usage and verdicts

```
python3 g2diff.py diff  A.log B.log [--noise noise.json | --ref2 R2.log] [--json out.json]
                        [--window 3] [--offset auto|N] [--search 30] [--frames 340-365]
                        [--session N] [--session-b N] [--strict] [--allow-alarms] [--report 20]
python3 g2diff.py learn R1.log R2.log -o noise.json [--window 3] [--session N] [--session-b N]
python3 g2diff.py show  A.log [--frame N] [--session N] [--strict]
```

A is the reference (R1), B the build under test (mglx). Each log is replayed call by call: the
Glide state is followed from the session's first call, and every draw inside the window becomes
a list of **elements** - one per drawn triangle, clear, LFB access or splash - each carrying the
state that can still change its pixels. Two frames are the same when their element lists are
equal.

| verdict | exit | meaning |
|---|---|---|
| SAME | 0 | every compared frame equal, global state equal, no alarm |
| DIFFERS | 1 | a frame differs, global state differs, or a log carries a `!!!` line |
| INCOMPLETE | 3 | something could not be decided: nothing compared, an edge frame without an exact match, a draw whose texture one log knows only by its downloads, a `+trunc` line, a capped log, state the log cannot know |
| (error) | 2 | usage, or a file that is not a g2rec log |

`--session N` picks the session in both logs, `--session-b N` overrides it for B. `show`
prints one log's elements, for reading a frame by eye.

## g2diff: normalisation rules

These rules say what g2diff leaves out of the comparison or compares in another form, and the
reason each one is allowed. They were written before the first diff of mglx against the
reference (plan 6.4, review item 14); **a rule added later must be written here with its
reason in the same change**. Everything not named here is compared exactly: every argument of
every state call, every vertex float bit for bit (no epsilon), every clear value, every LFB
write's md5, and the order of the elements within a frame.

`--strict` turns off the masking rules - 5's culling, 6, 7 and 8 - and compares every state
value and every vertex field. Placement (rules 1-4) still applies, because without it no two
runs of the same driver would compare equal.

**1. Placement is not compared.** Pointers, handles, callbacks, out buffers and TMU addresses
keep only whether they were null. *Why:* where a buffer or a texture lives changes no pixel.
Two MiniGLs allocate texture memory in their own order and pass their own buffers; what is
there is compared by rule 2.

**2. A texture is identified by its content.** g2diff replays each TMU's memory: every
download writes its md5 (with `G2REC_DUMP=1`, its bytes) at the address Glide puts it, levels
packed from large to small with no gap between them, and a draw carries the content of the
texture its TMU samples, never the address. Partial downloads update the rows they cover.
*Why:* the same texels can be downloaded whole, per level or in rows, at any address; only the
bytes the TMU reads decide the pixels. Without the raw dump a level is known only by its
download history - a whole chain's md5 (`C`), or a whole write followed by partial updates
(`U`) - so two logs that downloaded the same texels in different call shapes cannot be proven
equal: that frame is INCOMPLETE ("record with `G2REC_DUMP=1`"), never SAME. A draw that
samples memory this log never saw written (`U?`, `?`) or that a later download overwrote is
flagged, and the frame cannot be passed.

**3. State is compared at each draw, not as a call sequence.** Each element carries the state
in force when it was drawn; the order, the timing and any repetition of the state calls are not
compared. *Why:* Glide draws with the state it holds at the draw. mglx may batch, defer, skip or
repeat state calls, and the pixels cannot tell.

**4. gu helpers become the gr state they set, and `grSstWinOpen` resets to Glide's defaults.**
`guColorCombineFunction` becomes the `grColorCombine` (and constant-colour delta) it stands
for, `guAlphaSource` its `grAlphaCombine`, `guTexCombineFunction` its `grTexCombine`,
`guTexSource` and `guMPTexSource` the mipmap's content (rule 2); `grSstWinOpen` puts every
state value back to the value Glide 2 documents after an open (texture memory is not reset).
*Why:* the same hardware state can be reached through the gu utility layer or through gr
calls, and a session's first frames depend on the defaults. The gu tables are interface facts,
re-declared in `g2diff.py`.

**5. Polygons are compared as triangle fans; triangles Glide does not draw are dropped.**
`grDrawPolygon` and `grDrawPolygonVertexList` become the fan (0, j, j+1) Glide 2 draws them
as. A triangle whose area, computed in single precision as Glide computes it, is zero, or that
`grCullMode` culls, is not an element (it is counted as dropped). Anti-aliased, planar and
clipped polygons stay whole (their edges depend on the whole polygon), and so do their culling
flags. *Why:* a quad sent as one polygon and as two triangles writes the same pixels; a culled
or zero-area triangle writes none.

**6. Dead state is masked.** A state value is left out of an element when it cannot change
that element's pixels: the combine inputs a combine function does not read (the factor of a
function without one, `other` under `local` only, a zero factor's whole product), the alpha
combine when nothing uses alpha (alpha test always, no source-alpha blend, no alpha buffer
writes), the combine and texture of a TMU the colour path does not reach, the depth function
and bias when depth is off, the chroma value when chroma keying is off, the alpha reference
under an always/never test, the fog colour and table when fog is off. *Why:* MiniGLs leave
different leftovers in state that no draw reads, and a difference there cannot be seen.

**7. Dead vertex fields are masked.** Of a vertex's 15 floats only those that reach the pixels
are compared: x and y always; r, g, b when the colour path reads iterated RGB (and not under
delta0); a when iterated alpha is read or fog comes from alpha; ooz with a z-buffer or z fog;
oow with a w-buffer or table fog; a TMU's s, t and w when that TMU is sampled. When Glide sends
only TMU 0's s and t, TMU 1 is compared with TMU 0's (the broadcast), and a TMU whose own w is
not sent is compared with the vertex's oow. *Why:* a MiniGL may fill fields the hardware never
reads, or leave them stale; comparing them would report differences no frame shows.

**8. The STW hint is compared by its effect, not its value.** `grHints(GR_HINT_STWHINT, mask)`
decides which s, t and w Glide sends to each TMU (rule 7); the mask itself is not an element's
state. *Why:* two masks that make Glide send the same fields draw the same pixels.

**9. Global calls are compared once per log, not per frame.** `grSstWinOpen`'s arguments,
`grGammaCorrectionValue`, every `grHints` type but the STW hint, `grGlideShamelessPlug`,
`grSstControl`, `grSstConfigPipeline`, `grSstVidMode` and `grSstSelect` are listed in order
and compared as one list; a difference is "GLOBAL state differs". *Why:* they set up the
session (mode, refresh, gamma, splash) rather than a draw, and may happen at different frames
in two runs.

**10. Frames are matched by content, not by swap number.** Each frame of A is matched to the
frame of B within `--window` (3) swaps of A's number plus the offset (estimated from content
over `--search` 30 swaps, or `--offset N`): an exact match wins; otherwise the most similar
(element kinds, textures and vertex positions in whole pixels), and the frame is compared with
it and reported DIFFERS whichever candidate is its true counterpart. A frame near B's window
edge with no exact match is EDGE and not compared (INCOMPLETE: compare the interior with
`--frames`, or log B with a wider window); a frame whose counterpart lies outside B's window is
`outside`. *Why:* our Glide counts its splash's swaps and 3dfx's does not, and a MiniGL that adds
or drops a swap at load shifts every later number; the swap number alone does not name a demo
frame.

**11. Noise learnt from two reference runs is left out.** `learn R1 R2` (or `--ref2`) compares
two runs of the reference; the element classes (kind, textures, blend, writes) and global keys
that differ between them are written to `noise.json`, and `diff` leaves those classes out and
counts them in the report. *Why:* what differs between two runs of the same driver says nothing
about mglx. The class is coarse - a whole class is excluded, not one triangle - and each frame's
row counts the elements that removed (`noise_a`, `noise_b`).

**12. Calls that draw nothing are not elements.** Queries, misc calls, texture and palette
downloads and state calls produce no element of their own; downloads matter through the
draws that sample them (rule 2), state through the draws that use it (rule 3). *Why:* only
what reaches the frame buffer is a frame's content. A MiniGL that queries more, or downloads a
texture at another frame, draws the same picture if its draws read the same texels.

**13. `grGlideGetState`/`grGlideSetState` restore g2diff's own snapshot.** A `SetState` of a
block an earlier `GetState` in the same log captured (the same md5) restores the replayed state
exactly. A block the log never captured marks the state "restored <md5>", which is compared as
it is: two logs restoring different unknown blocks differ, and a restore of an unknown block
cannot be followed further. *Why:* Glide's state block is opaque; g2diff can follow it only
through the snapshots it took itself.

## shotmatch

```
python3 shotmatch.py --r1 DIR --r2 DIR --m1 DIR --m2 DIR [--name NAME] [--frames A-B]
                     [--mask x,y,w,h ...] [--no-auto-cursor] [--offset N] [--window 3]
                     [--spy MGLSPY.LOG [--spy-offset N] [--spy-session N]]
                     [-o verdict.json] [--json]
python3 shotmatch.py --batch results/batch_<stamp>_mglx_shot [--root DIR] [--spy GROUP=LOG ...]
```

R1 and R2 are two runs of the reference MiniGL, M1 and M2 two runs of mglx. Each run is a
folder of frames the shot capture wrote: v2run.py's `shot_NNNN.png` or the raw `S_NNNN.bmp`,
`NNNN` being the swap. `--batch` reads a v2batch.py batch of `plans/mglx_shot.json`: the cells
labelled `r1_<g>`, `r2_<g>`, `m1_<g>`, `m2_<g>` form window `<g>`, other cells (`z_restore`)
are ignored, and a window with a role missing cannot pass.

What it does (plan 6.6, steps 1-5 and 7):

1. **The window** is every frame R1 captured (or `--frames A-B`). A window must be dense -
   consecutive swaps. A sparse capture (every 100th swap) has one candidate per frame and cannot
   tell a different demo frame from a defect: its inexact frames are ambiguous, with a `!!!`
   note.
2. **Matching by content.** For each R1 frame, each other run's frames within +-3 swaps
   (`--window`; plus `--offset`) are candidates; the one with the fewest differing pixels is the
   match. It is **unique** when it is exact, or when there are other candidates and every one
   that is a different image differs in at least 2 x best + 64 pixels (`--ratio`, `--floor`);
   otherwise **ambiguous** (a lone inexact candidate too, unless `--window 0` asked for matching
   by swap number alone), and the frame is neither passed nor failed. The run's offset is the most common difference among unique matches;
   a frame whose counterpart that offset puts outside the run's captured swaps, with no exact
   match, is an **edge** frame: reported, neither passed nor failed.
3. **Clean or noisy.** A frame is clean when R1 and R2 are equal outside the mask, noisy
   otherwise. The mask is the `--mask` boxes plus, unless `--no-auto-cursor`, the console
   cursor learnt from R1 against R2: a difference that is one cluster within 8x8 pixels
   (`--cursor-max`), seen at the same box in at least two frames (at most 16 boxes; more is not
   a cursor, and stops the run). A difference seen once is never masked. The mask applies to
   every comparison.
4. **The verdict.** A window passes when M1 and M2 equal R1 outside the mask in every clean
   frame, pixel for pixel; there are at least 20 clean frames (`gate.py` MIN_CLEAN); and no
   frame is ambiguous. A defect cannot hide between duplicate frames: an M frame that sits
   where a clean R1 frame's counterpart should be (by the run's offset), that no R1 frame chose,
   and that differs from every M frame that was chosen, makes that R1 frame ambiguous.
5. **Noisy frames** are reported, never passed or failed: M1's and M2's differing pixels next to
   R2's. A person must look when M's count is above 2 x R2's + 64 (`--review-ratio`,
   `--review-floor`), or when M differs in an 8-pixel tile not within one tile of where R2
   differs (`noisy_to_review`, and a `!!!` line in the text report).
7. **Detail.** Per frame and pair: the matched swap, differing pixels, the largest channel
   delta, and the boxes of the differing regions (8-pixel tiles joined when they touch,
   8-connected; at most 8 boxes, largest first; `[x, y, w, h, pixels]`).

Steps 6 and 8 are a person's (a defect's first frame, and its cause through g2diff and mglx's
log).

**Exit:** 0 every window passes; 1 a clean frame differs (FAIL); 3 no window fails but one
cannot pass (too few clean frames, an ambiguous frame, a frame that cannot be read or is not
the window's mode, a batch window with a role missing or unreadable: INSUFFICIENT); 2 usage, a
batch whose `summary.json` cannot be read, or (one window) a run folder that is not a folder.

### The verdict JSON (what `gate.py --shots` reads)

```json
{"verdict": "PASS", "coverage_missing": [],
 "windows": [{"name": "s340 340-365", "pass": true, "verdict": "PASS", "why": [],
              "clean_frames": 26, "noisy_frames": 0, "ambiguous_frames": 0, "edge_frames": 0,
              "differing_pixels": 0, "covers": ["world", "..."], "covers_clean": ["..."],
              "covers_frames": {"world": [340, 341]}, "coverage_source": "....log",
              "noisy_to_review": [], "mask": [[8, 48, 6, 6]],
              "mask_learnt": [{"box": [8, 48, 6, 6], "frames": [341, 343]}],
              "offsets": {"r2": 0, "m1": 0, "m2": 0}, "runs": {"r1": "..."}, "swaps": [340, 365],
              "size": [640, 480], "notes": [], "frames": [{"r1": 340, "kind": "clean", "pass": true,
              "r2": {"frame": 340, "pixels": 0, "...": "..."}, "m1": {}, "m2": {}}]}]}
```

`gate.py`'s `pixel_verdict` needs, per window, `pass`, `clean_frames`, `ambiguous_frames` and
`covers`, and that the windows together cover every item of its `COVERAGE` list; the rest is
for a person.

### shotmatch: coverage

`covers` lists the `COVERAGE` items the window's frames draw, read from an mglspy log of the
same demo (`--spy`, or a file matching `mglspy*.log` in one of the batch's run folders; in a
batch, `--spy GROUP=LOG`). Frame `n` of the window is spy frame `n + --spy-offset`; only frames
the log holds in full (in its window, or with `OUTSIDE=all`) count. Without a log, `covers` is
empty and the gate fails on it - unknown coverage is never assumed.

Each glBegin/glEnd is classified by the shape Quake II 3.20 gives that kind of draw (read from
id's GPL source for which GL calls it makes; the state is the spy's replay of `glEnable`,
`glMatrixMode`, `glOrtho`/`glFrustum`, `glDepthRange`, `glDepthMask`, `glColor*` and the
texture-unit selection). "A frustum" and "an ortho" mean a projection matrix made by one
`glFrustum` or `glOrtho` onto the identity, as Quake II's `R_SetupGL` and `R_SetGL2D` make them;
any other projection (a loaded matrix, a product) classifies nothing:

| item | under | shape |
|---|---|---|
| `world` | a frustum | `GL_POLYGON`, unit 0 textured, blend off (multitextured lightmapped surfaces, `GL_RenderLightmappedPoly`) |
| `alpha_surface` | a frustum | `GL_POLYGON` or `GL_TRIANGLE_FAN`, textured, blend on, colour alpha below 1 (`R_DrawAlphaSurfaces`) |
| `warp` | a frustum | `GL_TRIANGLE_FAN`, textured, no colour per vertex, no unit-1 coordinates (`EmitWaterPolys`) |
| `alias_model` | a frustum | `GL_TRIANGLE_STRIP` or `FAN` with a colour for every vertex (`GL_DrawAliasFrameLerp`) |
| `weapon` | a frustum | an alias model drawn with a depth range at most 0.31 of the widest seen (`RF_DEPTHHACK`'s 0.3) |
| `sky` | a frustum | `GL_QUADS`, textured, blend off, texture coordinates not all 0 or 1 (`R_DrawSkyBox`, clamped to 1/512..511/512) |
| `sprite_or_beam` | a frustum | `GL_QUADS` textured with corner coordinates (0/1) under alpha test or blend (`R_DrawSpriteModel`); or an untextured `GL_TRIANGLE_STRIP` with blend on, depth writes off and no colour per vertex (`R_DrawBeam`) |
| `polyblend` | a frustum | untextured `GL_QUADS`, blend on, depth test off, vertices at (10, +-100, +-100) (`R_PolyBlend`) |
| `dynamic_light` | a frustum | a `glTexSubImage2D` (lightmap update) |
| `console_text` | an ortho | a textured 8x8 `GL_QUADS` quad whose coordinates span 1/16 (`Draw_Char`) |
| `hud` | an ortho | any other textured quad up to 64x64 (`Draw_Pic`: icons, numbers) |
| `pic_2d` | an ortho | a textured quad larger than 64 on a side (`Draw_StretchPic`, the console background, the loading plaque) |

The tests check each item against a near miss (an alias model at the full depth range is not
the weapon; corner-coordinate quads with neither alpha test nor blend are not sprites; the
polyblend quad with depth test on is not the polyblend; an 8x8 quad with a 1/8 coordinate step
is HUD, not text; a `glTexSubImage2D` under an ortho is not a dynamic light). These are
heuristics for Quake II only; another game needs its own table.

## Limits

- **A recorder changes timing.** It formats every logged call and writes at each swap. Never
  time a run with g2rec or mglspy loaded; a timing-dependent fault may move or vanish.
- **Fake mode is not Glide.** Its answers are canned (above): LFB reads are zeros, memory
  sizes are estimates, `grGlideGetState` is zeros. A Wine harness run proves the calls, not the
  pixels.
- **mglspy cannot see inside the MiniGL**, by design: not the Glide calls (that is g2rec's
  side), not what it answered.
- **Static C runtimes**: a runtime linked into the game or the MiniGL keeps its own environment
  copy, which neither `@env` view can read.
- **The md5 is of what the call handed over**, sized from its arguments. Data a call reads
  beyond what its arguments say (a driver bug reading past an image) is not covered.
- **One log per process and DLL load**; several sessions append to one file. A log that hit
  `MAX` (`@cap`) is INCOMPLETE to g2diff.
- **shotmatch compares pixels exactly** (no tolerance) because both MiniGLs drive the same
  Glide and the same board: one different pixel in a clean frame is a FAIL. Dither is the same
  hardware's dither and needs no tolerance; if it ever does not repeat between two reference
  runs, the frame is noisy, not passed.

## Tests

| test | what it holds |
|---|---|
| `tests/python/test_g2rec.py` | the table is 3dfx's glide2x export list and `gen.py` refuses one that is not, or a float answer called through the recorder; fake mode's fog W table is Glide's formula; both DLLs pass the audit, which refuses each thing it exists to refuse; two builds are byte-identical; in the PE harness (`tests/native/harness/g2rec_pe_x86.c`, `tests/python/recorder_support.py`): every stub pops its bytes and keeps the caller's registers, the proxy forwards every argument bit for bit (also relocated), the log, fake mode's answers, the frame window, the switches, the size cap, the session counter, both environment views, the raw dump, control-word and thread lines; v2run stages `G2NEXT.DLL` |
| `tests/native/test_g2rec_xport.c`, `tests/python/test_g2rec_xport.py` | the transport (WP8 step C): fake mode's answers, the layout rule for each state, good packets decoded word for word, every `!!! XPORT` check raised by its bad case (a word past the end, a hole, no header, a short packet, an uncounted word, the room, a pointer outside, the mask, the LFB lock, V2TC), wrapping, the end line and its hash; the 768 layouts against the fork's oracle (SKIPS LOUDLY without the fork checkout); proxy mode forwards to `G2NEXT.DLL` and logs it |
| `tests/python/test_pktdiff.py` | `pktdiff.py`: strips, fans and independent triangles unrolled in GL's winding, the odd restart's sign flip, the cull bit, zero-area triangles, a continuation after a call, alarms, masked pointers and hashes, re-triangulated regions (accepted only with one orientation and a Glide fallback), every differing region listed, a polygon that is not convex named, `--frames`, `stream --from-frame` |
| `tests/python/test_mglspy.py` | 368 exports at their ordinals with pops equal to `minigl/exports.txt`'s; the audit; byte-identical builds; in the PE harness: pops and bit-for-bit forwarding, the next MiniGL loaded at the first call, nothing the MiniGL returns is logged, the log (extension calls through `wglGetProcAddress` included), the frame filter and vertex attributes, images hashed by the unpack rule, vertex arrays followed, a next DLL that lacks a name or is missing, the default log path; v2run stages `mglspy.dll` and `MGLNEXT.DLL` and refuses the game's own names |
| `tests/python/test_g2diff.py` | each normalisation rule with the value it gives and the value its absence would give; alignment, edges and ambiguity; noise; verdicts and exit codes |
| `tests/python/test_shotmatch.py` | matching, clean/noisy, the learnt cursor, edges, ambiguity (a sparse capture's lone candidates included), the reverse check, frames of another mode, step-7 boxes, coverage from synthetic and real mglspy logs (each item against a near miss, other projections), the batch folder, and `gate.py` reading the verdict |

The PE-harness tests need mingw and a 32-bit host gcc; without them they skip with a `!!!`
reason, never silently.
