# ddglide - System Shock 2 on Glide (all four chips of the Voodoo 5 6000)

**Lane:** clean-room. **What:** a `ddraw.dll` that sits beside System Shock 2's engine and
translates its DirectX 6 calls (IDirectDraw4, IDirectDrawSurface4, IDirect3D3,
IDirect3DDevice3, pre-transformed vertices, two texture stages) into Glide 3 calls on our
h5 `glide3x.dll`.

## Why

The user asked for SS2 "on OpenGL, as that is usually faster". On this card OpenGL is
fast because of the Glide under it:
- a command FIFO in memory;
- tiled buffers scanned out directly;
- 4-chip SLI.

Our Direct3D HAL has none of the three yet. Two findings settled the route:
- **SS2 has no OpenGL or Glide renderer.** Neither the retail Dark Engine (`lgd3d\d6*`, DirectX 6) nor NewDark (D3D9) has one.
- **No existing D3D-to-OpenGL layer runs on our GL 1.2 ICD.** DXGL needs GL 2.0 and FBOs. WineD3D 1.7.52 needs a second GL context and answers every Lock with `glReadPixels`.

Pre-transformed D3D vertices map almost one to one onto Glide's, so the translator drives
Glide directly. It skips Mesa: 2-4 ms less CPU per frame, and Glide's LFB lock gives the
HUD a direct pointer.

Research and the frame profile behind this: `vcr-kmd/evidence/perf_1207/prof/README.md`.

## Result on `.124`

SS2's opening tram ride, 1024x768x16, vsync at 100 Hz, Athlon XP 2400+.

| path | fps |
|---|---|
| our Direct3D HAL, one chip, tiled targets (build P2) | 32.3 (33.5 steady) |
| **ddglide over Glide, 4-chip SLI (cfg 5)** | **99.9** (the 100 Hz cap) |

The frame matches the HAL's to a mean absolute difference of 0.52/255, with 100 % of
pixels within 8 levels (`evidence/run4/r4_10_game.png` against
`vcr-kmd/evidence/perf_1207/prof/P2_loggate_run_1.png`).

The session had:
- 5,316 frames;
- 1,056 triangles and ~510 draws per frame;
- 43 texture downloads (530 KB) and 0 evictions;
- no unimplemented call and a clean exit (`evidence/run4/ddglide.log`).

## How it works

| piece | file |
|---|---|
| exports, log, routing to the real ddraw, crash handler | `ddg_main.c` |
| the Glide session (open/close at the game's mode, best refresh from the driver's list), texture memory (first fit, LRU eviction, TEXUMA), gamma, frame grabs | `ddg_glide.c` |
| IDirectDraw / 2 / 4 + IDirect3D3 | `ddg_dd.c` |
| surfaces v1-v4, IDirect3DTexture2, IDirectDrawGammaControl, palette, clipper | `ddg_surf.c` |
| IDirect3DDevice3, IDirect3DViewport3, IDirect3DMaterial3 | `ddg_dev.c` |

**The flip chain.** The primary is Glide's front buffer, the back buffer is Glide's back
buffer, and Flip is `grBufferSwap`. A Lock of either is a raw LFB lock (565, no pixel
pipeline). In SLI the owning chip answers each line, so the menus, drawn straight into
the primary, and the HUD work on four chips.

**Textures.** Each texture keeps a system-memory image. It is downloaded at its first use
after a change and evicted LRU when the pool fills.

**Stages.** Two stages run as Glide's chain: stage 0's texture on TMU1, stage 1's on TMU0,
which combines it with TMU1 (base x lightmap). The diffuse colour joins in the FBI.

**Vertex fog.** It rides a synthetic fog W while each TMU keeps the true 1/w, as our HAL
does (`vcr-kmd/include/vcr_fog.h`).

**Routing.** `glide3x.dll` imports `ddraw.dll`, which in SS2's process is this DLL. Calls
whose return address lies inside `glide3x.dll` go to the system's real ddraw, loaded by full
path. Glide uses DirectDraw for its own exclusive-mode switch.

**Off switches.** All of the following send every call to the real ddraw, and SS2 runs on
the Direct3D HAL as before:
- `ddglide.ini` beside the DLL with `[ddglide] enable=0`;
- the environment variable `DDGLIDE=0`;
- a box without a loadable `glide3x.dll`.

**Swap interval.** `swapinterval=0|1` in the same ini forces the swap interval for
benchmarks (it also overrides `FX_GLIDE_SWAPINTERVAL` in-process). By default the game's
own choice stands, which is vsync.

## Deployment

The staged library carries the DLL as `Games-Library\SystemShock2\ddglide\ddraw.dll`. The
staged launcher's pre-launch hook decides per box:
- where our kernel driver runs (`sc query vcrmp` says RUNNING), it copies the DLL beside
  the game;
- everywhere else it deletes any copy, so SS2 keeps that box's own Direct3D.

Spec: `provisioning/discmount/specs/SystemShock2.json`.

## Diagnostics

- **The log:** `C:\RETRO_AGENT\ddglide.log`. It records every DirectDraw/D3D object, mode,
  surface and state combination the first times they occur, an fps line every 256 frames,
  and every call the translator does not implement (`UNIMPLEMENTED`).
- **A frame:** create `C:\RETRO_AGENT\ddglide.shot`. The next swap, or the next Unlock of
  the primary in the menus, writes `C:\RETRO_AGENT\ddglide_NNN.bmp`. A GDI screenshot of a
  fullscreen Glide session shows the desktop's memory, not the frame.
- **Tools:** `tools/ddg_run.py stage|unstage|log|shot|state`, and `tools/winsnoop.exe <pid>`
  (`make tools/winsnoop.exe`),
  which prints a dialog's text when no screenshot can show it. That is how SS2's
  texture-memory complaint was read.

## Not yet covered

- Alt-tab during play.
- Cutscene movies (`LGVID.AX` draws with GDI).
- Colour-keyed textures (SS2 does not use them).
- Resolutions above 1024x768.
- Other Dark Engine titles (Thief Gold uses the same renderer).
- 32-bit colour (Glide's PIXEXT can render it; the retail game asks for 16).

The DLL in the library (`Games-Library\SystemShock2\ddglide\ddraw.dll`, 2026-12-07) is
124,416 bytes, md5 `efe022e6c06cd4f625e0e9edfe8a6260`, built from this tree with `make`.

Tests: `tests/python/test_ddglide.py`.
