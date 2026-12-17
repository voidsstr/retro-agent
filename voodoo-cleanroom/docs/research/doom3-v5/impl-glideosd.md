# impl-glideosd: `FX_GLIDE_OSD`, an on-screen statistics panel in our h5 Glide

**Lane: clean-room** (`voodoo-cleanroom/`), the h5 (Voodoo 4/5) Glide fork
`voidsstr/retro3dfx-glide`, branch **`retro3dfx-osd`**, head `60f2a0e` (`6b8968e` + `7889f81` + the
review fixes `60f2a0e`, section 11) on top of `104fa84` (the build `.124` runs, `system32\glide3x.dll`
md5 `0fa2da0a`). Implements r10 row **R14** ("On-screen statistics: Off / Frame rate / Full") and r13
C1's recommendation (a Glide on-screen dashboard drawn before the swap, plus one configurable hotkey).
**This branch's own DLL never ran on silicon; its code did, inside Glide 094.** Glide 094's C build
`d2c099dc` (`.124`'s `system32\glide3x.dll` since 2026-12-16) carries this overlay, and its round 2
(2026-12-16 23:45 to 12-17 00:28) drew it in Quake II, Quake III and DOOM 3 - [`vcr-kmd/evidence/perf_1216/glide094/README.md`](../../../vcr-kmd/evidence/perf_1216/glide094/README.md),
"Round 2"; the measured costs are in section 4. The build to test on its own was the C variant `glide3x_h5_osd.dll`, md5
`6de3cc7d60dfb870dec143f9fb29e4c6` (section 7) - **not** 7889f81's `cad72fe6`, whose hotkey cannot be
driven by `UIKEY` and whose capability table the panel cannot fully read.

## 1. What it does

A small translucent panel in a corner of the screen, drawn by Glide at every
`grBufferSwap`, so it appears in every Glide game **and** every OpenGL game on our
MesaFX ICD (the ICD renders through Glide).

| switch | values | default |
|---|---|---|
| `FX_GLIDE_OSD` | absent / `0` / `off`: off. `fps` (or `1`): the frame rate. `full` (or `2`): the frame rate, average and longest frame time, triangles per frame, texture downloads per frame (count and KB), chips / SLI units / AA samples, the mode. Anything else: off, and the log says so | off |
| `FX_GLIDE_OSD_KEY` | a Windows virtual-key code, decimal or `0x` hex, 1-254, that shows/hides the panel (polled once per swap with `GetAsyncKeyState` - both of its bits, so a press and release between two swaps counts too; one toggle per press). `0`/absent: no key | no key |
| `FX_GLIDE_OSD_POS` | `tl` / `tr` / `bl` / `br`: the corner | `tl` |

All three are read once, in `_GlideInitEnvironment`, through `GETENV` = `hwcGetenv`:
the process environment, then `HKCU` and `HKLM` `<glide key>` - so the 3dfx Control
Panel can store them as **Glide rows** (and an `HKCU\Environment` value or a launcher
`set` overrides the registry). Values are matched without case and around blanks.

The `full` panel at 1024x768 (scale 2, 222x112 px at 8,8):

```
FPS 147.9
MS 6.8 MAX 12.1
TRI 23456
TEX 3 12KB
CHIPS 4 SLI 4 AA 1
1024X768X16
```

`fps` is the first line alone. The numbers are averages over a 500 ms window (the
text is rebuilt when a window closes, so it holds still long enough to read); `MAX`
is the longest frame of the window; until the first window closes the values read
`--.-`. Upper case only (a 5x7 font of our own, ASCII 32-95; lower case is drawn as
upper case). The glyph size follows the screen height: scale 1 below 600 lines,
2 to 949, 3 to 1299, 4 above.

## 2. How it draws, and why not through the LFB

At `grBufferSwap` - after every chip has been selected
(`_grChipMask(SST_CHIP_MASK_ALL_CHIPS)`), after 3dfx's own logo plug, and before the
swap-pending wait, the buffer rotation and the swap command - `_grOsdSwap` queues:

1. the registers it changes (one packet-4 group of `fbzColorPath`, `alphaMode`,
   `fbzMode`, `clipLeftRight`, `clipBottomTop`; the guard-band pair
   `clipLeftRight1/BottomTop1` when `FX_GLIDE_GBC` is on, as `_grValidateState` writes
   it; `fogMode`, `stencilMode` and the FBI `combineMode` **only when the game's value
   would change the drawing**; a `nopCMD` before a texturing transition, Glide's own
   rule in `_grValidateState`);
2. `c0/c1` = the panel colour, one fan for the panel; `c0/c1` = the text colour, one
   fan per text rectangle. Each fan is a packet-3 `kSetupFan` of 4 vertices carrying
   x,y only (no colour, depth, W or texture parameters) - the form 3dfx's `_grTriFill`
   uses;
3. the same registers again with **Glide's own shadow values** (`gc->state.shadow.*`).

The drawing state: colour and alpha from `c0` (no texture), blended
`SRC_ALPHA / ONE_MINUS_SRC_ALPHA` with the destination alpha kept (`ZERO / ONE`), no
depth test or write, no stencil, no fog, no chroma key, no stipple, no alpha test, the
clip opened to the full screen. Kept from the game: the y origin, dither, the
2-pixel-per-clock setup, the column-band field, renderMode (not written at all).
With the lower-left origin (MesaFX sets it) every row edge is sent mirrored
(`y -> h - y`), so the panel is upright in the same screen corner.

**The game's software state (`gc->state`) is never written** and no Glide state entry
point is called (no `grGlideGetState/SetState`, whose restore changes the chip mask
and leaves the coordinate-space procs stale). The restore is exact because, in a
non-AA session outside an LFB lock, every register the overlay touches has
hardware == shadow: `_grValidateState` and `grGlideSetState` write the shadows, and
every other writer (`_grTriFill`, the clears, `gaa.c`) restores before it returns. The
only exception, `_grLfbLock`'s `fbzMode`, is skipped (a frame with an LFB lock held
across the swap is not drawn). A register whose state is still *invalid* (set by the
game after its last draw) is restored to the old value the hardware holds, and the
game's next draw validates the new one as it would have anyway.

**Why triangles and not an LFB write** (the task allowed both):

- an LFB write is not ordered against the command FIFO, so each frame would pay a
  `grFinish` - the CPU waits for the card to finish the frame (`_grLfbLock`'s idle
  lock; what `_grShamelessPlug` pays). Triangles are ordered after the game's own
  for free and cost no synchronisation;
- triangles reach every chip of an SLI board exactly as the game's do (each chip draws
  its own bands); an LFB write depends on the kernel's SLI LFB snoop setup;
- no texture memory is needed (a Glide application owns all of it).

**Anti-aliasing: the session is refused** (any sample count above 1, on any number of
chips), before anything is drawn, and the session line says so. Under AA Glide writes
`fogMode` per chip (the dither rotation, `distate.c`), which a broadcast restore would
flatten; and nothing of this path has been tried on a multi-chip AA board (an LFB
*read* froze it; this path does no LFB access, but it is unproven there). Lifting the
refusal later means: leave `fogMode` alone under AA (skip a frame with fog on), and a
supervised AA run.

Frames not drawn (counted by reason in the totals line): hidden with the key; the game
renders to the front buffer; the game renders into a texture (`tbext`); an LFB lock is
held across the swap; colour writes are masked (`renderMode` RGB write masks).
Windowed Glide returns from `grBufferSwap` before the hook.

## 3. The counters

- **Frame time / fps**: `QueryPerformanceCounter` (taken through `GetProcAddress` - not
  a glide3x import) read at each swap; `GetTickCount` if the counter is missing. The
  first swap of a session only starts the clock (the time before it is loading).
- **Triangles per frame**: Glide's own `gc->stats.trisProcessed` - arrays (`count/3`),
  strips and fans (`count-2`), the AA path. The **asm** triangle setup counts every
  `grDrawTriangle` already (`xdraw2.asm`, `STATS 1`); the **C** triangle setup - the
  build `.124` runs - never did, and our ICD's indexed path (DOOM 3's) is one
  `grDrawTriangle` per triangle. So in a `full` session, and only then, the C
  `grDrawTriangle` counts it (`GR_OSD_TRI`, one test of `_grOsdTriCount`, placed before
  `TRISETUP` so the setup stays a tail call). Counted = submitted (culled ones
  included). The overlay's own fans are not counted (they bypass the counted paths).
  Side effect while `full` is on: `grGet(GR_STATS_TRIANGLES_IN)` returns the complete
  count in the C build, as it always did in the asm build.
- **Texture downloads per frame / KB**: `gc->stats.texDownloads` / `texBytes` (every
  `grTexDownloadMipMapLevelPartial*` call; the tiled-texture path adds no bytes -
  upstream). **Until the 094g final review (fork `57fed0a`, PARTIALROW-TEXBYTES) the
  partial-ROW download counted `(max_s-min_s)*rows*4` with min_s in BYTES and max_s in
  DWORDS** - negative for a row past about a quarter of its level, which is every
  sub-rectangle our ICD sends that way (Quake II's lightmaps); `gosd_delta32` reads a counter
  that went backwards as a `grResetTriStats`, so `full`'s TEX line read hundreds, then
  ~135,000 KB a frame for 4. Only builds with that fix (the 094g pair `d2c099dc`/`dfc09847`)
  show a true TEX line.
- **Frames not drawn, by reason** (the 094g final review, fork `db99bd6`): a texture-buffer
  frame is `texbuf` - it was counted `front`, since tbext sets `curBuffer = 0xffffffff` -
  and the gate takes `curBuffer == backBuffer` alone: `|| num_buffers < 2` made a
  single-buffered swap right after leaving tbext (no draw since) a drawn frame.
- Counters are sampled at window edges; a 32-bit wrap is handled and an
  application's `grResetTriStats` reads as a restart from zero.
- The overlay's own triangles are booked in `gc->stats.othertrisDrawn` (two per
  rectangle, as `gaa.c`/`gdraw.c` book Glide's internal ones), so
  `grGet(GR_STATS_TRIANGLES_OUT)` (= `fbiTrianglesOut - othertrisDrawn`) still counts
  the game's alone. The card's **pixel** counters do include the panel's pixels - run
  `FX_GLIDE_STATS` pixel measurements (branch `retro3dfx-pixstats`) with the overlay off.
- **CHIPS / SLI / AA**: `gc->chipCount`, `gc->sliCount`, `gc->grPixelSample` (AA is
  always 1 when drawn). The mode line: `screen_width`, `screen_height`, bits per pixel.

## 4. Cost (CPU vs card)

**Off** (`FX_GLIDE_OSD` absent - the default):

- per swap: one load + test + not-taken branch of `_grOsdMode` (objdump: `mov
  _grOsdMode,%ebp; test; jne` to an out-of-line call);
- per `grDrawTriangle`, C triangle setup only: one load + test + branch of
  `_grOsdTriCount`; the setup is still reached by a tail `jmp` (objdump; putting the
  count after `TRISETUP` had turned it into a call + re-push, which is why it sits
  before);
- open/close: one test each; `_grOsdEnv()` at init: three `GETENV`s.
- Imports (105) and export names (393) identical to 104fa84's in both h5 variants; no
  new compiler warning; no SSE2.

**On** (per drawn frame):

| | CPU (Athlon XP 2400+) | card (VSA-100) |
|---|---|---|
| timer + key | one QPC (~1-2 µs on XP's ACPI timer) + one `GetAsyncKeyState` if a key is set | 0 |
| registers | 21-43 dwords written to the FIFO (84-172 bytes, `gosd_reg_bytes`) | ~40 register writes, 0-2 `nopCMD` pipeline flushes |
| text, `fps` | 35 fans at 1024x768 ("FPS 147.9" + panel) = 1,260 FIFO bytes | 70 tiny triangles; the panel blends 114x22 px |
| text, `full` | 309 fans = 11,124 FIFO bytes (write-combined: ~0.05-0.1 ms) | 618 tiny triangles; the panel blends 222x112 px (~25K px, ~3 % of one 1024x768 frame's pixels, split over the SLI chips) |
| text rebuild | twice a second: format + glyph rectangles (~300 x 2 small covers), microseconds | 0 |

**Measured (Glide 094 round 2, 2026-12-16/17, [`vcr-kmd/evidence/perf_1216/glide094/README.md`](../../../vcr-kmd/evidence/perf_1216/glide094/README.md)):** `fps` about 0.4 % in
Quake II at ~172 fps (three cells, 0.3 to 0.5 % each) and nothing measurable in Quake III at
~121 fps; `full` 1.4 % in Quake III and 2.1 % in Quake II, about 0.12 ms a frame; in DOOM 3
at 12 fps too small for one run to show. The session lines logged 34-35 rectangles (1,224-1,260
FIFO bytes) a drawn frame for `fps` and 303-313 (10,908-11,268 bytes) for `full`, plus 137-156
bytes of register writes.

Estimate (written before that measurement): `fps` < 1 % of a frame at 100+ fps; `full` ~1-3 %. The FIFO
bytes are the dominant term in `full`; they are measured exactly by the native test
and logged per session (`... rectangles a drawn frame (N FIFO bytes + M of register
writes)`).

## 5. Logging (Make failure visible)

No CRT in the line builder (safe from `DllMain`'s detach, which closes the session
through `grGlideShutdown`). Each line goes to `OutputDebugStringA`, to the opt-in
`RETRO_GLIDE_MAPLOG` file (CRLF, appended with `CreateFileA` + `WriteFile`) and to the
`FX_GLIDE_TRACE` step trace; `GDBG_INFO(80, ...)` at init like every Glide switch.

```
glide3x h5 OSD (init): FX_GLIDE_OSD="full" -> full, FX_GLIDE_OSD_KEY="145" -> 145, FX_GLIDE_OSD_POS=(absent) -> tl
glide3x h5 caps: RETRO3DFX_CAPS 1 RETRO3DFX_CAP:FX_GLIDE_OSD=0 ...
glide3x h5 OSD session: FX_GLIDE_OSD=full key 145 pos tl - 1024x768x16, 4 chip(s), SLI 4, 1 sample(s): drawn (timer QueryPerformanceCounter, scale 2, panel 222x112 at 8,8, 209 rectangles in the first text)
glide3x h5 OSD totals (close): 9876 swaps, 9876 drawn, hidden 0, front 0, texbuf 0, lfb 0, masked 0; 0 key toggles, 39 text rebuilds, 38 windows, 309 rectangles a drawn frame (11124 FIFO bytes + 140 of register writes)
```

An unknown value is named: `[not 0/off/fps/1/full/2: the overlay is OFF]`,
`[not a virtual-key code 1..254, decimal or 0x hex]`, `[not tl/tr/bl/br: top left]`;
a refused session: `REFUSED - anti-aliasing: the overlay stays off under AA (unproven
there)`.

**Capability markers** (`gcaps.h`, the start of the Glide `RETRO3DFX_CAPS` table, format
1 - the ICD's `fxcaps.h` rules with the `RETRO3DFX_` prefix): `RETRO3DFX_CAPS 1`,
`RETRO3DFX_CAP:FX_GLIDE_OSD=0|fps|full`, `RETRO3DFX_DEFAULT:FX_GLIDE_OSD=0`,
`RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*`, `RETRO3DFX_DEFAULT:FX_GLIDE_OSD_KEY=0`,
`RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tl|tr|bl|br`, `RETRO3DFX_DEFAULT:FX_GLIDE_OSD_POS=tl`.
They are **one array** (`r3dfx_caps_blob`, `__attribute__((used))`) that starts with a
NUL, puts one between every two markers and ends in two, so every marker is a whole
NUL-delimited C string wherever the linker places the array - the only form the 3dfx
Control Panel's scanner (`ctl_logic.h` `ctl_caps_collect`) collects. 7889f81 had them as
separate literals and the linker put `RETRO3DFX_CAP:FX_GLIDE_OSD=0` straight after
`gosd_frame_name`'s six-pointer table in both builds (the byte before it `0x62`, the image
base's high byte): the panel would have seen 11 of the 12. They are logged once per process
(a marker that would not fit the line starts a `caps (more):` line, none is cut) and exist
in no other literal of the h5 sources (tested). A later Glide switch adds its markers to
the same array, each as its own `"\0<marker>"` line.

## 6. Risks

1. **Unproven on silicon.** Every register write and packet is one Glide already sends
   (`_grValidateState`'s groups and chip fields, `_grTriFill`'s fan), but this sequence
   at swap time has never run on `.124`. **Passed (2026-12-16 23:52):** the first overlay
   cell of Glide 094 round 2 ran it unattended, and every overlay process of that round drew
   on every swap (`drawn` = swaps on every `OSD totals` line) - [`vcr-kmd/evidence/perf_1216/glide094/README.md`](../../../vcr-kmd/evidence/perf_1216/glide094/README.md).
2. **The no-parameter fan.** `_grTriFill`'s fan form is compiled out upstream
   (`TWO_TRI_FILL 0`); its compiled form is a 3-vertex packet with the same zero
   parameter mask. If the 4-vertex fan misbehaves, `osdFans` switches to two
   independent triangles (`SSTCP_PKT3_BDDBDD`, 6 vertices) at +16 bytes a rectangle
   (4 + 6 x 8 = 52 bytes against 4 + 4 x 8 = 36). Each half already runs upstream: the
   zero-parameter BDDBDD triangle in `_grTriFill`, 4-vertex BDDDDD fans in every MesaFX
   quad. This is the remaining silicon risk.
3. **TMUs stay configured** with the game's texture while the FBI ignores them
   (texturing off in `fbzColorPath` only) - the normal state of every untextured Glide
   draw; the TMUs may fetch with stale coordinates (bandwidth only).
4. **A register Glide writes behind its shadow** would be restored to the shadow. The
   audit found only `_grLfbLock`'s `fbzMode` (gated) and per-chip `fogMode` under AA
   (refused). A future change that adds such a writer must gate the overlay too.
5. **Guard-band clip registers**: written with the exact words Glide computes for a
   full-screen window, and only when Glide itself writes them (`FX_GLIDE_GBC`).
6. **Triangle counts** are submitted triangles, not drawn ones; with
   `FX_GLIDE_HSR` merged (another branch) the count stays "submitted".
7. **Merge**: the swap hook, the `gdraw.c` count and the `gpci.c` init line sit
   near `retro3dfx-hsr` / `retro3dfx-stats` hooks (different lines, adjacent hunks).
   The review's `git merge-tree`: conflicts with `retro3dfx-hsr` and `retro3dfx-pixstats`,
   merges cleanly with the TLS64 guard `1ac2d04`, `retro3dfx-quincunx` and the asm branch.
   `retro3dfx-quincunx` carries its own NUL-led `RETRO3DFX_CAPS` blob (`hwcaaf.c`, the AA
   filter's markers): a merged DLL holds two `RETRO3DFX_CAPS 1` headers, which the panel
   reads as one list, and both blobs satisfy this branch's "no marker literal without its
   NUL" test.
8. A game that runs **AA** shows no panel - by design; the session line says why.
9. **The hotkey's "pressed since" bit is shared.** `GetAsyncKeyState`'s low bit is cleared
   by ANY reader of that key (Win32's own caveat). A game that polls the same key with
   `GetAsyncKeyState` takes it first; then only a press still down at a swap is seen (a
   tap shorter than a frame can be missed). Pick a key the game does not read - Scroll
   Lock. A game that takes the keyboard exclusively may hide the key from
   `GetAsyncKeyState` altogether (not seen on the titles planned here; unmeasured).
10. **`FX_GLIDE_OSD*` in the HKLM glide key reaches every Glide program** - benchmarks
    included (1-3 % of a frame, and panel pixels in `FX_GLIDE_STATS`/PIXSTATS counts and
    in AA screenshots). Set the switches in a launcher `.bat`, and before any benchmark
    confirm none is set in the glide key or `HKCU\Environment`.

## 7. Build

```
# the C triangle-setup variant (what .124 runs), as voodoo-cleanroom/build-stack.sh builds it
G=<checkout>/voodoo-cleanroom/build/retro3dfx-glide        # branch retro3dfx-osd
ln -sfn ../swlibs $G/glide3x/swlibs
make -C $G/glide3x -f Makefile.mingw CROSS=i686-w64-mingw32- FX_GLIDE_HW=h5 FXGASM_CROSS=1 \
  'HOST_CFLAGS=$(filter-out -m32 -mcpu=% -mtune=% -DFX_DLL_ENABLE -DHWC_EXT_INIT=% -march=%,$(CFLAGS))' \
  'LDFLAGS=-shared -m32 -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias' \
  'DLLTOOL_FLAGS=--as-flags=--32 -m i386' 'OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse' clean all
# then build-stack.sh's dual_abi_relink (exports grFoo@N and _grFoo@N, -static-libgcc)
```

The asm variant adds `USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1` (nasm on `PATH`; this
host has none installed, the build-stack one is `voodoo-cleanroom/build/nasm-install/bin`
of the main tree).

**Built from `60f2a0e` (2026-12-16, the review fixes), in this worktree's
`voodoo-cleanroom/out/`:** C variant `glide3x_h5_osd.dll` md5
`6de3cc7d60dfb870dec143f9fb29e4c6` (1,051,931 bytes) - **the one to deploy**; asm variant
`glide3x_h5_osd_x86.dll` md5 `700c4f9ff53a540095d06c61c8ff802d` (1,114,969 bytes). Both: imports (105 C /
108 asm) and every export name identical to 7889f81's builds of the same variant (which
were identical to 104fa84's), the same warnings (48 C / 47 asm, none in `gosd.c`), no SSE2
instruction, `grDrawTriangle` still ends in its tail `jmp`, all 12 capability markers
whole NUL-delimited strings (7889f81's: 11). The earlier `7889f81` builds (C `cad72fe6`,
asm `355abd0a`) are superseded: do not deploy them.

**An md5 is reproducible only at the same absolute output path.**
`--enable-auto-image-base` derives the image base from the output file NAME as given to
the linker - here the absolute path of `<checkout>/voodoo-cleanroom/build/retro3dfx-glide/
glide3x/h5/lib/glide3x.dll` - so a rebuild in another checkout relocates the whole image
(the review's rebuild of 7889f81 elsewhere: ImageBase `0x681c0000` against `0x626c0000`,
18,353 bytes different, imports and exports identical). At the same path a rebuild still
differs in 6 bytes: the COFF and export-directory timestamps and the header checksum
(measured: 7889f81 rebuilt here = `ccfc1ec1`, against `cad72fe6`, those 6 bytes only). So
check a deployed file against the md5 of the FILE that was copied, and compare two
builds by imports, exports and disassembly, not by md5. **Re-checked 15:46 the same day:** the
fork clone's sources were touched (mutation runs, restored) after the 14:34 build, so both
variants were rebuilt clean from the committed `60f2a0e` tree at the same path; each rebuild
differs from the shipped `6de3cc7d` / `700c4f9f` in exactly those 6 bytes (COFF and
export-directory timestamps, header checksum) and nowhere else - the shipped files are
`60f2a0e`'s.

## 8. Tests

- `tests/native/test_h5_glide_osd.c` (31 tests, the true `gosd.h`/`gcaps.h` from the
  checkout's fork clone, else the byte-identical pins `gosd_pin.h`/`gcaps_pin.h`):
  every glyph and 20,000 random 5x7 bitmaps covered exactly once by their rectangles;
  a frame's rectangle list rendered into a buffer with the card's coverage rule equals
  its text pixel for pixel in every corner at seven modes and scales 1-4, inside the
  panel, inside the screen, no text pixel drawn twice; the lower-left origin's mirrored
  rows land on the same screen pixels; the switch parsers (the panel's values and
  junk); AA refusal; the frame gate's order; the hotkey through a model of Win32's
  async key state (a `UIKEY` press and release between two swaps toggles - 7889f81's
  high-bit-only edge, kept in the test, sees none; a held autorepeating key toggles
  once; a press from before the session does not toggle; a tap another reader took
  first is lost, as documented); the statistics window (fps, frame times, per-frame
  counters, wrap, reset, a timer going back, no timer); the text lines and their
  24-column cap; the register values and which game registers are touched (fogMode bit
  by bit against literal positions, `GOSD_FOG_OFF` = `0xF3F`); the clip words; the FIFO
  cost; the capability markers parse to their switches, and the panel's own scanner
  (`ctl_logic.h` `ctl_caps_collect`, true source) collects all 12 from the blob whatever
  bytes sit around it - and 11 from 7889f81's layout. 17 mutants of `gosd.h` were caught
  at 7889f81; the review's 23 left one survivor (the fog `A_BLEND_SUB` bit) - caught now,
  among 19 targeted mutants of the fixes (6 hotkey, 7 fog mask, 6 blob), every one caught.
- `tests/python/test_h5_glide_osd.py`: the pins = the fork; every line added to a
  104fa84 file is marked `[retro3dfx OSD]` and deleting the marked lines gives 104fa84
  back byte for byte; each hook in its function and order (after the plug, before the
  swap; before `TRISETUP`; the open on the success path; the close first); the
  switches through `GETENV`; no LFB access, no `gc->state` write, no Glide state call;
  every register set is restored from its shadow, in Glide's own packet forms; the AA
  refusal precedes any drawing; the hotkey passes both `GetAsyncKeyState` bits and is
  primed at the open; nothing new imported; the markers are one NUL-led blob in
  `gcaps.h` (no marker literal in the h5 sources without its own NUL) and match the
  parsers; **every built DLL here that carries them** (`voodoo-cleanroom/out/glide3x*.dll`,
  the clone's `lib/glide3x.dll`) has each as a whole NUL-delimited string and the
  panel's scanner, compiled from the checkout's `ctl_logic.h`, collects all 12 (it
  fails on 7889f81's `cad72fe6` and `355abd0a`); the docs name the switches and the
  plan's capture method.

## 9. Hardware test plan for `.124` (the lead runs it)

Setup: V5 6000 on vcr-kmd, ICD 0.1.93 r10, 4-chip SLI, no AA.

- **A clean `aaCtrl`.** Start from a clean boot (`scripts/fleet/safe-reboot.py`) in which no
  AA client has run: a killed AA client leaves per-chip vertex offsets behind (`aaCtrl`,
  rows 10-12 of the HSR review, up to 14/16 px a chip), which would shift the text per SLI
  band and read as a stripe defect in step 3.
- **No leftover switch.** `REGREAD` the HKLM and HKCU glide key and `HKCU\Environment`: no
  `FX_GLIDE_OSD*` (a stored value arms the overlay in every Glide program, benchmarks
  included). Set the switches in the game's launcher `.bat` only (`set FX_GLIDE_OSD=...`;
  the agent's `LAUNCH` keeps its own stale environment), with
  `set RETRO_GLIDE_MAPLOG=C:\vcr\glidemap.log` for the log lines - and remove any stored
  `FX_GLIDE_OSD*` again before the next benchmark.
- **Deploy the C variant built from `60f2a0e`**, md5 `6de3cc7d60dfb870dec143f9fb29e4c6` (not
  7889f81's `cad72fe6`): keep the deployed `system32\glide3x.dll` (md5 `0fa2da0a`) as
  `glide3x_104fa84.dll` for rollback, copy `glide3x_h5_osd.dll` over `system32\glide3x.dll`
  with no Glide program running (no reboot: a user-mode DLL), confirm the md5 on the box.
- **Judge every picture from the ENGINE's own screenshot**, not from the agent's GDI capture
  (`SCREENSHOT 0` is never evidence here): a Glide exclusive-fullscreen surface is exactly
  the case where what GDI hands back is not necessarily what was scanned out (`scripts/benchmarks/v56k_shots.py`'s
  header), so a GDI capture with no panel is not evidence that the overlay drew nothing, and
  one with a panel is not evidence it drew this frame. Use `v56k_shots.py`'s launchers
  (Quake II 3.20 `screenshot` -> TGA, Quake III 1.32c `screenshot`/`screenshotJPEG`) with the
  `FX_GLIDE_OSD*` switches in the launcher environment. **Expectation, from the engines'
  code paths (not yet measured):** both run `screenshot` when the console command executes,
  at the start of a frame and before that frame draws, so they read the back buffer as the
  previous swap left it - a frame that had the panel drawn into it before its own swap. The
  panel must therefore be in their captures (its text from an earlier frame). A capture
  that is taken after the frame is drawn and before its swap cannot hold the panel (it is
  drawn AT the swap): DOOM 3's `screenshot` renders its view for the capture, so whether
  the panel lands in DOOM 3's TGA is unknown - there its capture judges the game image, and
  a missing panel is not evidence either way. **Measured (Glide 094 round 2):** the panel is in
  every capture taken with the overlay on - Quake II's and Quake III's TGAs, and all three of DOOM 3's (six lines,
  `640X480X32`) - [`vcr-kmd/evidence/perf_1216/glide094/README.md`](../../../vcr-kmd/evidence/perf_1216/glide094/README.md).

1. **Off is the old Glide.** No `FX_GLIDE_OSD*` anywhere. Quake III 1.32c timedemo
   1024x768x32, 3 runs on the new DLL and 3 on `0fa2da0a`: the same fps within run-to-run
   noise; the engine capture has no panel; the map log has no OSD line.
2. **`fps`**: `FX_GLIDE_OSD=fps`, Quake II 1024x768x16 (our ICD + our Glide). Engine capture
   after ~5 s of play: a dark translucent box at the top-left (8,8), 114x22 px, yellow
   `FPS nnn.n`; the value within ~5 % of the timedemo's own fps. Map log: `OSD session ...
   drawn (timer QueryPerformanceCounter, scale 2, panel 102x22 at 8,8, 17 rectangles in the
   first text)` (the first text is `FPS --.-`).
3. **`full` + SLI bands** (needs the clean `aaCtrl` above): `FX_GLIDE_OSD=full`, same game,
   engine capture: six lines; `CHIPS 4 SLI 4 AA 1`; `1024X768X16` (measured: `1024X768X32` -
   Quake II asks the ICD for 24-bit colour, so the cell is 32-bit unless `RETROGL_COLOR16=1`); `TRI` plausible and
   steady; `TEX` 0 in play, non-zero at level load; `MAX` >= `MS`. Zoom the 222x112 panel:
   every row of every glyph present - the panel spans several SLI bands, so a chip that did
   not draw shows as missing stripes, and a text row shifted against its neighbours means a
   stale per-chip offset, not the overlay.
4. **DOOM 3** with `full` (the indexed path, counted only by this build's `GR_OSD_TRI`: `TRI`
   should read in the tens of thousands where a capture shows the panel). The restore check:
   DOOM 3's own matched-frame captures (the `d3shots_093.py` method) with the panel on and
   off must show the same game image - stencil shadows, bump passes, the HUD. Wrong colours,
   untextured geometry or missing shadows would mean a register not restored.
5. **Cost**: Quake III timedemo off / `fps` / `full`, 3 runs each: expect `fps` < 1 %,
   `full` < 3 %. Record the totals line's FIFO bytes.
6. **Hotkey**: `FX_GLIDE_OSD_KEY=145` (Scroll Lock - the agent's `UIKEY SCROLLLOCK`). Since
   `60f2a0e` the poll reads `GetAsyncKeyState`'s "pressed since" bit too, so a `UIKEY` -
   whose down and up are sent back to back and fall between two swaps - toggles it (7889f81
   saw none: it read the "down now" bit alone). The game need not receive the key. Quake II
   cfg with two screenshots ~10 s apart (Q2's `wait` is one frame: `wait` x N lines, as
   `v56k_shots.py` builds them), one `UIKEY SCROLLLOCK` between them: the first capture has
   the panel, the second not (or the panel of a frame before the toggle - the capture is of
   an earlier frame); after quitting the totals read `1 key toggles` and `hidden` > 0. Two
   UIKEYs: `2 key toggles`, the panel back. Scroll Lock's light changes too - harmless.
7. **Corner and origin**: `FX_GLIDE_OSD_POS=br` -> bottom-right in the engine capture. In an
   OpenGL game (lower-left origin) the panel must be upright at the chosen corner; mirrored
   or at the opposite edge = the flip is wrong.
8. **Totals**: after quitting, `OSD totals (close)`: `drawn` = `swaps` minus the hidden
   frames, `front/texbuf/lfb/masked` 0 for these games (a non-zero `lfb` names a game that
   holds an LFB lock across the swap).
9. **Skip unless an AA boot is planned anyway.** The AA refusal is proven offline and in the
   code - nothing is written before `osd.gc` is set, and the session is refused before that
   (`test_anti_aliasing_refuses_before_anything_is_drawn`) - so an AA session spent only on
   it adds that session's risk for no new fact. If one is run (one config per clean
   safe-reboot boot): `SSTH3_SLI_AA_CONFIGURATION=7` + `FX_GLIDE_OSD=fps` -> no panel,
   session line `REFUSED - anti-aliasing`.

**What proves it worked**: the engine captures of steps 2, 3 and 7 show the panel with correct
text and an unchanged game image around it, step 4's captures match with the panel on and off,
step 1 shows off = old, step 5's cost is within the estimate, steps 6 and 8's totals are
clean. Rollback: copy `glide3x_104fa84.dll` back.

## 10. Control Panel rows (proposed; the lead adds them)

| label | variable | store | choices (value, marker) | help |
|---|---|---|---|---|
| On-screen statistics | `FX_GLIDE_OSD` | Glide key (`CTL_ST_GLIDE`) | Off (absent, default) / Frame rate (`fps`, `RETRO3DFX_CAP:FX_GLIDE_OSD=fps`) / Full statistics (`full`, `RETRO3DFX_CAP:FX_GLIDE_OSD=full`) | A small panel in a corner of every Glide and OpenGL game: the frame rate, or with Full also frame time, triangles and texture downloads per frame and the chips/SLI/AA mode. CPU: about 2 µs a frame plus a text rebuild twice a second; card: 35 (frame rate) to ~316 (full) tiny rectangles and ~40 register writes after the game's last draw, 1.3-11.4 KB of FIFO a frame. Not drawn under anti-aliasing. Experimental. |
| Statistics hotkey | `FX_GLIDE_OSD_KEY` | Glide key | None (absent, default) / Scroll Lock (`145`) / F11 (`122`) / Pause (`19`), each `RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*` | Shows and hides the panel in game. Polled once a frame: no cost. Pick a key the game does not use (a game that reads the same key can take a quick tap first). |
| Statistics corner | `FX_GLIDE_OSD_POS` | Glide key | Top left (absent, default) / Top right (`tr`) / Bottom left (`bl`) / Bottom right (`br`), each `RETRO3DFX_CAP:FX_GLIDE_OSD_POS=<value>` | Where the panel sits. No cost difference. |

`HKCU\Environment` works as well (hwcGetenv reads the environment first); the Glide key
reaches programs the agent starts, which keep a stale environment. The panel's scanner must
learn the `RETRO3DFX_` prefixes before these rows can be gated on the markers (panel 2.4.0,
branch `worktree-panel24`, does); it then sees all 12 of `60f2a0e`'s markers - and would have
seen 7889f81's `FX_GLIDE_OSD=0` only through 2.4.0's binary-lookback rule, never through
2.3.0's NUL-before rule.

## 11. Review fixes (`60f2a0e`, 2026-12-16)

An independent review of `7889f81` (verdict: sound, no path that could hang or freeze the box)
found one major and four minor issues and a nit; all are fixed or corrected here.

| review finding | what was wrong | fix | test that fails on the old code |
|---|---|---|---|
| **major**: the hotkey missed a press and release between two swaps | `gosd_key_edge` read `GetAsyncKeyState`'s high bit ("down now") alone, once a swap; the agent's `UIKEY` sends down and up back to back (`agent/src/input.c` `send_key_press_ex`), and a tap shorter than a frame at ~10 fps is gone by the next swap: step 6 would have read `0 key toggles` from a DLL doing what it was written to do | `gosd_key_press`/`gosd_key_poll` take both bits (down-now edge, or up/up with "pressed since"); a held autorepeating key toggles once; the session open primes the state with one read (`gosd_key_prime`), dropping a low bit left from before the session | native `hotkey_*` (a model of Win32's async key state; 7889f81's edge kept in the test sees 0 of 2 `UIKEY`s); python `test_the_hotkey_reads_both_bits_and_is_primed_at_the_open`; 6 hotkey mutants caught |
| minor: `RETRO3DFX_CAP:FX_GLIDE_OSD=0` not a whole C string in both builds | separate literals; the linker put that one right after `gosd_frame_name`'s pointer table (byte before it `0x62`); the panel's 2.3.0 scanner takes a marker only after a NUL: it would have collected 11 of 12 | one NUL-led, NUL-separated array (`r3dfx_caps_blob`, `used`), walked by the log; a caps line that would overflow continues on a `caps (more):` line | native `the_panel_collects_every_marker_wherever_the_linker_puts_the_blob` / `the_panel_missed_one_marker_in_7889f81s_layout` (the panel's own `ctl_caps_collect`); python `test_the_built_dlls_declare_every_marker_as_a_whole_string` fails on `cad72fe6` and `355abd0a` (11 collected, the marker's 8 bytes before named), passes on `6de3cc7d`/`700c4f9f` |
| minor: the fog test passed a mutant without `A_BLEND_SUB` | `gosd_fogmode(0xffffffff)` was compared with `~GOSD_FOG_OFF`, which moves with the macro | every one of the 32 fogMode bits checked alone against literal positions; `GOSD_FOG_OFF` pinned to `0xF3F`; each blend-operation bit alone | 7 fog mutants caught (the review's survivor among them) |
| minor: the plan judged the panel from `SCREENSHOT 0` | GDI is the one capture not to trust on a Glide exclusive-fullscreen surface | section 9: engine screenshots (`v56k_shots.py`'s launchers), the expectation written down, a clean `aaCtrl`, AA step skipped unless an AA boot is planned, no stored switch during benchmarks | python `test_docs_name_the_switches` (the plan names `v56k_shots.py`; every `SCREENSHOT 0` line says it is never evidence) |
| minor: two figures | "a rebuild differs only by the PE timestamp" holds only at the same output path; the BDDBDD fallback costs +16 bytes a rectangle, not +12 | section 7 and risk 2 | - |
| nit: `GR_OSD_TRI` was an unbraced `if` | a dangling `else` hazard | `do { ... } while (0)`; same code (`grDrawTriangle` still ends in its tail `jmp`) | python `test_the_triangle_count_precedes_trisetup_in_the_c_path_only` |

Mutation check of the fixes: 19 targeted mutants of `gosd.h`/`gcaps.h` (6 hotkey, 7 fog mask,
6 blob), each caught by the native test; the unmutated source passes.

The findings log entries (`retro-3dfx/FINDINGS.md`: the hotkey's two bits, the linker's choice
of a separate literal's leading byte, the C setup's uncounted `grDrawTriangle`, code after
`TRISETUP`, `fogMode` per chip under AA, the same-path md5 rule - the review's item (i)) are on
the retro-3dfx branch **`findings-glideosd`** for the lead to land (`b22fd24`, rebased onto
retro-3dfx master `d1481cc`; it was `b04854e`).
