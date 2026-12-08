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
| ddglide, vsync off | 131.6 |
| **ddglide defaults since 2026-12-08: rendered at 1280x960, 32 bpp** | **85** (the 85 Hz cap at 1280x960); 110.7 vsync off |

The defaults (`render=auto`, `color32=1`) draw the game's 1024x768 at the largest
same-aspect mode this CRT shows at 85 Hz or better, 1280x960, in 32 bpp
(`evidence/run16_defaults`, `run21_review_fixes`, and the final build in `run23_final_build`:
menus, difficulty screen, intro movie, tram at 84.9-85.3 fps, every edge row and column drawn,
clean quit).

**Thief Gold 1.37** uses the same renderer and runs through the same DLL:
- at 640x480x16 (`evidence/run22_thiefgold`): menus, briefing movie, loadout, and Lord Bafford's
  Manor at 119.6-120.5 fps (the 120 Hz cap), HUD as on our Direct3D HAL
  (`t31_mission_lockshadow.png` against `h04_mission_hal.png`);
- at 1024x768 (`evidence/run25_thief_1024`): the Manor drawn at **1280x960x32, 84.0-85.3 fps**
  (the 85 Hz cap), its Lock-drawn HUD (5,280 game pixels a frame) through the scaled shadow:
  every shield and the light gem in place, no key colour anywhere
  (`r05_mission_1280x960x32.png`). Its Video menu lists 400x300 to 1024x768 (`r09_resolution.png`),
  and "Character Detail" is a Low/High toggle (`character_detail 1` in `cam.cfg`, `r11`).

**Staged since 2026-12-08** (`evidence/run26_thief_staged`): `Games-Library\ThiefGold\ddglide\ddraw.dll` and the same launcher hook as SS2's; the library `CAM.CFG` also sets `character_detail 1`, and the agent's GAMERES (1.101.3) writes `game_screen_size` per box. Proven by purge + GAMESYNC on .186 and .110 (`state=done`, `failed_files=0`, 118/118 titles, a second sync wrote 0 files and changed 0 values; no DLL beside `THIEF.EXE` where vcr-kmd is not running), and on .124 with the library files placed by hand (no GAMESYNC there during the campaign): the launcher put the DLL in place and the Manor drew at 1280x960x32, 84-85 fps.

**SS2's own gameplay HUD has not been seen through the translator:** the Earth prologue that a
New Game reaches shows none (`evidence/run24_gameplay_hud`), and the Von Braun is a long walk
away. It is drawn by the same Dark Engine 2D code as Thief's, which is verified at both 1:1 and
1280x960x32 above.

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
| exports, log, routing (only the game's own image gets the translator), crash handler | `ddg_main.c` |
| `apitrace=1`: COM, DLL, file and registry calls logged through hot patches | `ddg_trace.c` |
| the system ddraw's other 13 exports (the Direct3D runtimes' imports), forwarded untouched | `ddg_fwd.c` |
| the Glide session (open/close at the game's mode, best refresh from the driver's list), texture memory (first fit, LRU eviction, TEXUMA), gamma, frame grabs | `ddg_glide.c` |
| IDirectDraw / 2 / 4 + IDirect3D3 | `ddg_dd.c` |
| surfaces v1-v4, IDirect3DTexture2, IDirectDrawGammaControl, palette, clipper | `ddg_surf.c` |
| IDirect3DDevice3, IDirect3DViewport3, IDirect3DMaterial3 | `ddg_dev.c` |

**The flip chain.** The primary is Glide's front buffer, the back buffer is Glide's back
buffer, and Flip is `grBufferSwap`. A Lock of either hands the game a game-size 565 shadow,
not Glide's memory (see "Rendering above the game's mode" for how it reaches the screen). That
is needed at 1:1 too: the Dark Engine writes its Lock-drawn HUD at a pitch of width x 2,
whatever `lPitch` says, and Glide's LFB stride is 8,192 bytes. On a raw LFB lock Thief Gold's
health bar landed near row 72, four times, 128 rows apart, as 4-chip SLI stores a broadcast
write in every chip (`evidence/run22_thiefgold/t29_mission_640.png`); a shadow's pitch is
width x 2. `lockshadow=0` hands out the raw LFB lock again (565, no pixel pipeline).

**The menus.** A 1:1 16 bpp session that has never flipped is a 2D menu, drawn by locking
the primary. There the primary gets a **mirror**: a game-size copy of the screen in system
memory, holding the real pixels. The game draws into it, and at Unlock the rows of the pages
it wrote (`GetWriteWatch`) go to the front buffer. The game's own reads of its menu (a
software cursor saving the background under it) see real pixels, where a front-buffer read
in 4-chip SLI returns squashed tiled bands (`evidence/run22_thiefgold/t08_frontgrab.png`), and
a frame grab of a menu is exact. The first Flip ends it. `menumirror=0` turns it off.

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

**The whole export table, for the off switch.** The DLL exports all 22 of the system
`ddraw.dll`'s entry points under the same names and ordinals. The Direct3D runtimes import
five or six internal ones (`d3dim.dll`: AcquireDDThreadLock, ReleaseDDThreadLock,
D3DParseUnknownCommand, DDInternalLock, DDInternalUnlock; `d3dim700.dll` also
CompleteCreateSysmemSurface), and in the game's process "ddraw.dll" is this DLL. With only
the nine public exports the off switch gave the real DirectDraw and no Direct3D: SS2 said
"Your video card is not compatible with System Shock 2" (`evidence/run8_movie`). Verified
fixed on `.124` (`evidence/run9_passthrough`).

**Swap interval.** `swapinterval=0|1` in the same ini forces the swap interval for
benchmarks (it also overrides `FX_GLIDE_SWAPINTERVAL` in-process). By default the game's
own choice stands, which is vsync.

**Rendering above the game's mode.** `render=auto` (the default) or an explicit
`render=WxH`, with `render_from=1024x768` (the default), opens Glide above the game's mode
whenever the game sets 1024x768. Auto takes the largest Glide resolution with the game's
aspect that the driver lists at >= min(85 Hz, the game mode's own best rate): 1280x960@85 on
`.124`'s CRT, not 1600x1200@70 or 5:4 1280x1024. `render=off` keeps the game's own mode.
`color32=1` (the default; `0` turns it off) opens that same in-game session in ARGB 8888 with a
24-bit Z where the board reports PIXEXT; the menus stay 16 bpp. The game is still told its
own mode, and every game-space coordinate is mapped into the larger one:
- vertex x and y (`x * sx + 0.5`: the pixel-centre bias goes on after the scale, so render
  column and row 0 are drawn);
- the viewport clip, Clear rects and colour fills, at integer edges rounded up
  (`ceil(x * render / game)`), exact at 1:1, so a rect ending at the game's last column
  ends at the render's last column and two rects that meet in game space meet on screen.

A Lock of the front or back buffer cannot hand out Glide's memory, because its rows are the
wrong size. The game gets a game-size 565 shadow filled with a key colour (magenta, F81F)
instead. At Unlock every pixel that is no longer the key is drawn into Glide's buffer as the
block of render pixels it covers, run by run.

Reading a frame back for each Lock is far too slow. SS2 locks its back buffer three times a
frame and in the tram ride writes nothing: the locks pace the game (`lockdiag`,
`evidence/run11_lockdiag`). So a read of the shadow sees the key. Only READONLY locks and the
sources of copies and GetDC are read back from the card.

The render size must be a resolution the driver lists at the session's depth (32 bpp for a
`color32` session, else 16), and Glide must open it, or the game's own mode is used. The
refresh rate is the best that list gives for the size.

**API trace.** `apitrace=1` hot-patches COM (CoInitialize/Ex, CoCreateInstance,
CoGetClassObject), DLL loads, opens of movie-ish files, registry probes and MCI, and logs each call
with its caller. It is how the cutscene fault was found. A diagnostic: never leave it on.

**Lock diagnostics.** `lockdiag=N` compares every frame-buffer Lock of every Nth in-game frame
before and after, and logs how many pixels changed and where. It costs two full LFB reads per
Lock and slows the game, so it is never a setting to leave on. Menus are not sampled: they
never flip, and sampling them made SS2's menu too slow for a click.

## Deployment

The staged library carries the DLL as `Games-Library\SystemShock2\ddglide\ddraw.dll`. The
staged launcher's pre-launch hook decides per box:
- where our kernel driver runs (`sc query vcrmp` says RUNNING), it copies the DLL beside
  the game;
- everywhere else it deletes any copy, so SS2 keeps that box's own Direct3D.

Spec: `provisioning/discmount/specs/SystemShock2.json`. Thief Gold carries the same two
lines in its hand-written `Games-Library\ThiefGold\Play Thief Gold.bat`, beside its own
`ddglide\ddraw.dll` (2026-12-08).

## Diagnostics

- **The log:** `C:\RETRO_AGENT\ddglide.log`. It records every DirectDraw/D3D object, mode,
  surface and state combination the first times they occur, an fps line every 256 frames,
  and every call the translator does not implement (`UNIMPLEMENTED`).
- **A frame:** create `C:\RETRO_AGENT\ddglide.shot`. The next swap, or the next Unlock of
  the primary in the menus, writes `C:\RETRO_AGENT\ddglide_NNN.bmp` (in the menus from the
  mirror, so it is exact). A GDI screenshot of a fullscreen Glide session shows the desktop's
  memory, not the frame: at 640x480 a Dark Engine menu appears offset by 57,344 pixels and
  everything below row ~390 is missing.
- **Tools:** `tools/ddg_run.py stage|unstage|log|shot|state|launch|gdi|click|key`, and `tools/winsnoop.exe <pid>`
  (`make tools/winsnoop.exe`),
  which prints a dialog's text when no screenshot can show it. That is how SS2's
  texture-memory complaint was read.

## Not yet covered

- Alt-tab during play.
- Cutscene movies: fixed (2026-12-08). Two faults, both measured with `apitrace=1`:
  - **The staged tree.** The engine looks for a movie in the current folder, then a CD path it
    rewrites from `movie_path` (swapping the first three characters for its CD root, so
    `.\cutscenes` became `d:\utscenes`), then the exe folder - never `cutscenes\`. No movie
    started on any box. The AVIs now ship beside `shock2.exe` (`tests/python/test_ss2_cutscenes.py`).
  - **The translator.** DirectShow's renderers (quartz's VMR-7, the LG Video Renderer) call
    `DirectDrawCreate` themselves, and were handed the translator. Only the game's own image gets
    the translator now, and only an exclusive object, or the last one, ends the Glide session.
    The game draws the movie frames into the front buffer itself (`evidence/run19_movie_routing`).
- Colour-keyed textures (SS2 does not use them).
- Resolutions above 1024x768: done by rendering above the game's mode (`render=`, above). The
  retail engine itself takes only 640x480, 800x600 and 1024x768; `game_screen_size 1280 960` in
  `cam.cfg` falls back to 640x480 (`evidence/run10_1280x960`).
- 32-bit colour: done (`color32=1`, the default, where the board has PIXEXT).
- Reads through a normal Lock during play (every in-game session, since the 1:1 shadow is the
  default too). A normal Lock's shadow reads back as the key colour, which is why SS2's three
  write-nothing Locks a frame cost nothing; a game that reads its back buffer through a normal
  Lock would see magenta there (`lockshadow=0` gives a 1:1 16 bpp game the raw LFB back). READONLY Locks, Blt sources and GetDC
  read the real frame back, slowly. ReleaseDC, and a copy from the screen, rewrite the whole
  frame at the game's resolution. A Lock of the Z surface is refused: Glide's Z is render-size,
  and 24-bit at 32 bpp.
- Front-buffer reads in 4-chip SLI come back as four squashed bands (back-buffer reads do not).
  The menus never read the front buffer any more (the mirror holds their pixels); a READONLY
  Lock of the front buffer during play still would.
- Losing the screen to another program. The game saves and restores its frames, but the
  translator does not reopen Glide when the game regains focus; Glide's lost-context flag needs
  the kernel driver to set it.
- Other Dark Engine titles: Thief Gold runs (above). Its `movie_path` `.\MOVIES` is no trap:
  Thief 1.37 takes the path as written, and its briefing movie played (`evidence/run22_thiefgold/t04_skiptraining.png`). Thief II and the NewDark
  builds (D3D9) are not covered.

Review fixes (adversarial review, 2026-12-08):
- the +0.5 pixel-centre bias goes on after the scale, so render column and row 0 are drawn
  (verified: the old build left both black);
- a released surface frees its shadow (a use-after-free otherwise at the next Glide close);
- a render size Glide refuses falls back to the game's own mode;
- 8888 only where the opened board reports PIXEXT, else 16 bpp;
- `ZBIAS` scaled by 256 for a 24-bit Z;
- at 32 bpp the destination-alpha blend factors read as 1, as on the game's 565 target;
- shadow pixels reach the LFB in 16- and 32-bit stores only (no byte stores into a
  format-converting aperture).

Second round (2026-12-08):
- the scaled viewport, Clear and fill edges round up, so a rect's last render column and row
  are drawn;
- a primary created on a DirectDraw object that never set a mode takes the open session's game
  size;
- a shadow upload stops at the render size;
- the refresh rate and the auto pick are read from the mode list at the session's depth (the
  32 bpp list can differ from the 16 bpp one);
- `tools/ddg_run.py shot` refuses when an old grab survives its DELETE, rather than fetching it
  as the new frame.

The DLL in the library (`Games-Library\SystemShock2\ddglide\ddraw.dll`, published 2026-12-08
11:45 with `scripts/fleet/sharewrite.py`, read back through `/mnt`) is 150,016 bytes, md5
`205bc1050c3b18848d94440f62374683`, built from this tree with `make` - the binary run on `.124`
in `evidence/run23_final_build` and `run25_thief_1024`. A rebuild differs only in its PE and
export-directory time stamps and the checksum. The one it replaced (83e3bde8, 2026-12-07) is
commit 22867229's build.

Tests: `tests/python/test_ddglide.py`.
