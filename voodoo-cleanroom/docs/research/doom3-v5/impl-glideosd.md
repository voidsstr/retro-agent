# impl-glideosd: `FX_GLIDE_OSD`, an on-screen statistics panel in our h5 Glide

**Lane: clean-room** (`voodoo-cleanroom/`), the h5 (Voodoo 4/5) Glide fork
`voidsstr/retro3dfx-glide`, branch **`retro3dfx-osd`**, head `7889f81` (`6b8968e` + `7889f81`) on top of
`104fa84` (the build `.124` runs, `system32\glide3x.dll` md5 `0fa2da0a`). Implements
r10 row **R14** ("On-screen statistics: Off / Frame rate / Full") and r13 C1's
recommendation (a Glide on-screen dashboard drawn before the swap, plus one
configurable hotkey). **Not yet run on silicon.**

## 1. What it does

A small translucent panel in a corner of the screen, drawn by Glide at every
`grBufferSwap`, so it appears in every Glide game **and** every OpenGL game on our
MesaFX ICD (the ICD renders through Glide).

| switch | values | default |
|---|---|---|
| `FX_GLIDE_OSD` | absent / `0` / `off`: off. `fps` (or `1`): the frame rate. `full` (or `2`): the frame rate, average and longest frame time, triangles per frame, texture downloads per frame (count and KB), chips / SLI units / AA samples, the mode. Anything else: off, and the log says so | off |
| `FX_GLIDE_OSD_KEY` | a Windows virtual-key code, decimal or `0x` hex, 1-254, that shows/hides the panel (polled once per swap with `GetAsyncKeyState`, one toggle per press). `0`/absent: no key | no key |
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
  upstream).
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

Estimate (not measured): `fps` < 1 % of a frame at 100+ fps; `full` ~1-3 %. The FIFO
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
They are in the DLL image (`strings`), logged once per process, and exist in no other
literal of the h5 sources (tested). A later Glide switch adds its markers to the same
table.

## 6. Risks

1. **Unproven on silicon.** Every register write and packet is one Glide already sends
   (`_grValidateState`'s groups and chip fields, `_grTriFill`'s fan), but this sequence
   at swap time has never run on `.124`.
2. **The no-parameter fan.** `_grTriFill`'s fan form is compiled out upstream
   (`TWO_TRI_FILL 0`); its compiled form is a 3-vertex packet with the same zero
   parameter mask. If the 4-vertex fan misbehaves, `osdFans` switches to two
   independent triangles (`SSTCP_PKT3_BDDBDD`, 6 vertices) at +12 bytes a rectangle.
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
8. A game that runs **AA** shows no panel - by design; the session line says why.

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

The asm variant adds `USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1` (nasm on `PATH`).
Built from `7889f81` (2026-12-16): C variant `glide3x_h5_osd.dll` md5
`cad72fe6352ad25b4dcf1db13c426e1d`; asm variant `glide3x_h5_osd_x86.dll` md5
`355abd0a4a33a0cf76e5e1fe68535798` (a rebuild differs only by the PE timestamp).
Both: imports (105 C / 108 asm) and the 393 export names identical to the same
variant built from 104fa84; no new compiler warning; no SSE2 instruction.

## 8. Tests

- `tests/native/test_h5_glide_osd.c` (26 checks, the true `gosd.h`/`gcaps.h` from the
  checkout's fork clone, else the byte-identical pins `gosd_pin.h`/`gcaps_pin.h`):
  every glyph and 20,000 random 5x7 bitmaps covered exactly once by their rectangles;
  a frame's rectangle list rendered into a buffer with the card's coverage rule equals
  its text pixel for pixel in every corner at seven modes and scales 1-4, inside the
  panel, inside the screen, no text pixel drawn twice; the lower-left origin's mirrored
  rows land on the same screen pixels; the switch parsers (the panel's values and
  junk); AA refusal; the frame gate's order; the hotkey edge; the statistics window
  (fps, frame times, per-frame counters, wrap, reset, a timer going back, no timer);
  the text lines and their 24-column cap; the register values and which game
  registers are touched; the clip words; the FIFO cost; the capability markers parse
  to their switches. 17 mutants of `gosd.h` are each caught.
- `tests/python/test_h5_glide_osd.py`: the pins = the fork; every line added to a
  104fa84 file is marked `[retro3dfx OSD]` and deleting the marked lines gives 104fa84
  back byte for byte; each hook in its function and order (after the plug, before the
  swap; before `TRISETUP`; the open on the success path; the close first); the
  switches through `GETENV`; no LFB access, no `gc->state` write, no Glide state call;
  every register set is restored from its shadow, in Glide's own packet forms; the AA
  refusal precedes any drawing; nothing new imported; the markers live in `gcaps.h`
  only and match the parsers; the docs name the switches.

## 9. Hardware test plan for `.124` (the lead runs it)

Setup: V5 6000 on vcr-kmd, ICD 0.1.93, 4-chip SLI, no AA. Keep the deployed
`system32\glide3x.dll` (md5 `0fa2da0a`) as `glide3x_104fa84.dll` for rollback; copy
`glide3x_h5_osd.dll` over `system32\glide3x.dll` with no Glide program running (no
reboot: a user-mode DLL); confirm the md5 on the box. Set the switches in the game's
launcher `.bat` (`set FX_GLIDE_OSD=...`) - the agent's `LAUNCH` keeps its own stale
environment - and `set RETRO_GLIDE_MAPLOG=C:\vcr\glidemap.log` for the log lines.

1. **Off is the old Glide.** No `FX_GLIDE_OSD*` anywhere (environment, `REGREAD` of the
   HKCU/HKLM glide key). Quake III 1.32c timedemo 1024x768x32, 3 runs on the new DLL and
   3 on `0fa2da0a`: the same fps within run-to-run noise; screenshot has no panel; the
   map log has no OSD line.
2. **`fps`**: `FX_GLIDE_OSD=fps`, Quake II 1024x768x16 (our ICD + our Glide).
   `SCREENSHOT 0` after ~5 s: a dark translucent box at the top-left (8,8), 114x22 px,
   yellow `FPS nnn.n`; the value within ~5 % of the timedemo's own fps. Map log:
   `OSD session ... drawn (timer QueryPerformanceCounter, scale 2, panel 102x22 at 8,8, 17
   rectangles in the first text)` (the first text is `FPS --.-`).
3. **`full` + SLI bands**: `FX_GLIDE_OSD=full`, same game: six lines; `CHIPS 4 SLI 4 AA 1`;
   `1024X768X16`; `TRI` plausible and steady; `TEX` 0 in play, non-zero at level load;
   `MAX` >= `MS`. Zoom the 222x112 panel: every row of every glyph present - the panel
   spans several SLI bands, so a chip that did not draw shows as missing stripes.
4. **DOOM 3** with `full`: `TRI` in the tens of thousands (the indexed path, counted
   only by this build's `GR_OSD_TRI`); stencil shadows, bump passes and the HUD
   unchanged with the panel on (toggle with the key and compare live): wrong
   colours/untextured geometry/missing shadows in the next frame would mean a
   register not restored.
5. **Cost**: Quake III timedemo off / `fps` / `full`, 3 runs each: expect `fps` < 1 %,
   `full` < 3 %. Record the totals line's FIFO bytes.
6. **Hotkey**: `FX_GLIDE_OSD_KEY=145` (Scroll Lock; or `122` F11 if the agent's `UIKEY`
   has no Scroll Lock): `UIKEY` once -> screenshot without the panel; again -> with it;
   totals `2 key toggles`.
7. **Corner and origin**: `FX_GLIDE_OSD_POS=br` -> bottom-right. In an OpenGL game
   (lower-left origin) the panel must be upright at the chosen corner; mirrored or at
   the opposite edge = the flip is wrong.
8. **Totals**: after quitting, `OSD totals (close)`: `drawn` = `swaps` minus the hidden
   frames, `front/texbuf/lfb/masked` 0 for these games (a non-zero `lfb` names a game
   that holds an LFB lock across the swap).
9. Optional, only under the AA rules (one config per clean safe-reboot boot):
   `SSTH3_SLI_AA_CONFIGURATION=7` + `FX_GLIDE_OSD=fps` -> no panel, session line
   `REFUSED - anti-aliasing`. The refusal happens before anything is written.

**What proves it worked**: steps 2-4 screenshots show the panel with correct text and an
unchanged game image around it, step 1 shows off = old, step 5's cost is within the
estimate, step 8's totals are clean. Rollback: copy `glide3x_104fa84.dll` back.

## 10. Control Panel rows (proposed; the lead adds them)

| label | variable | store | choices (value, marker) | help |
|---|---|---|---|---|
| On-screen statistics | `FX_GLIDE_OSD` | Glide key (`CTL_ST_GLIDE`) | Off (absent, default) / Frame rate (`fps`, `RETRO3DFX_CAP:FX_GLIDE_OSD=fps`) / Full statistics (`full`, `RETRO3DFX_CAP:FX_GLIDE_OSD=full`) | A small panel in a corner of every Glide and OpenGL game: the frame rate, or with Full also frame time, triangles and texture downloads per frame and the chips/SLI/AA mode. CPU: about 2 µs a frame plus a text rebuild twice a second; card: 35 (frame rate) to ~316 (full) tiny rectangles and ~40 register writes after the game's last draw, 1.3-11.4 KB of FIFO a frame. Not drawn under anti-aliasing. Experimental. |
| Statistics hotkey | `FX_GLIDE_OSD_KEY` | Glide key | None (absent, default) / Scroll Lock (`145`) / F11 (`122`) / Pause (`19`), each `RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*` | Shows and hides the panel in game. Polled once a frame: no cost. Pick a key the game does not use. |
| Statistics corner | `FX_GLIDE_OSD_POS` | Glide key | Top left (absent, default) / Top right (`tr`) / Bottom left (`bl`) / Bottom right (`br`), each `RETRO3DFX_CAP:FX_GLIDE_OSD_POS=<value>` | Where the panel sits. No cost difference. |

`HKCU\Environment` works as well (hwcGetenv reads the environment first); the Glide key
reaches programs the agent starts, which keep a stale environment.
