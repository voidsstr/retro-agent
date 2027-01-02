# 3dfx Control Panel (`3dfxctl.exe`) — what it controls, build, deploy, verify

A Win32 settings panel for a 3dfx card that knows **which driver stack** drives
it, writes only values that stack reads, and applies them **without a reboot**.

| lane | detected by | writes |
|---|---|---|
| **our stack** (clean-room: `vcr-kmd` kernel pair + our h5 Glide + our MesaFX ICD) — the V5 6000 in `.124` | the display driver answers `VCR_ESC_INFO` (`include/vcr_ioctl.h`) | the Glide registry key, the user environment, 4 kernel `Diag` switches, the desktop refresh, **the graphics clock** (live, through the driver's `VCR_ESC_CLOCK`) |
| **vintage** (`3dfxvs`: retro-3dfx H5 source / AmigaMerlin) | `Services\3dfxvs` exists and the primary adapter is a 3dfx | `...\3dfxvs\Device0`, `\D3D`, `\glide` — the first 3dfxctl's rows, unchanged |

`3dfxctl.exe /vcr` or `/vintage` forces a lane (testing only);
`3dfxctl.exe /report FILE` writes what the panel sees and exits (for the agent);
`3dfxctl.exe /startup` is the logon half of "use this clock again" (no window, below).

Tabs: **Overview** (driver stack, monitor, presets, alerts) · **3D & Glide** ·
**Anti-aliasing & SLI** · **OpenGL** · **Display & 2D** · **Clock** (2.1.0; only
when the driver answers `VCR_ESC_CLOCK` for a Voodoo) · **Advanced** (where
settings live, overrides found elsewhere, driver details, the panel's log). A
header shows the card, chips, memory per chip (and the 256/128 MB VBIOS mode),
the desktop mode and refresh, SLI and AA state and the graphics clock, refreshed
every 2 s. Every
control has a tooltip and a "when it applies" tag. Presets (Maximum quality /
Maximum speed / Driver defaults) only fill the tabs; nothing is written until
**Apply** / **OK**. Every write is read back and listed in an Apply summary
and in `3dfxctl.log` beside the exe.

## Our stack: every setting, where it lives, who reads it, when

Line numbers: our h5 Glide fork `glide-devel-sezero` @ `e767d89` (the
SLIAA-GUARD build on `.124`, `voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/`),
our MesaFX ICD 0.1.75 (`voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/`),
`voodoo-cleanroom/vcr-kmd/` at this commit. `tests/python/test_3dfxctl_settings.py`
re-checks every name against these sources.

**Where our Glide reads the registry** (`minihwc/minihwc.c` `hwcGetenv` 9547-9594,
`getRegPath` 1403-1409): the process environment first, then
`HKCU\<key>`, then `HKLM\<key>`, text values only, where `<key>` is
`SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide` **if
`Services\3dfxvs\Device0` exists** (it does on `.124`: AmigaMerlin's service key
is still there) and `...\Services\banshee\Device0\glide` otherwise. The panel
decides the key the same way and says which on the Overview tab. It writes
`HKLM`; a copy in `HKCU\<key>` or the environment **wins**, and the panel shows
such overrides in red and can remove them. Our ICD reads its own settings with
plain `getenv()` only — never the registry — so those live in the user
environment (`HKCU\Environment`).

| control | writes | read by | takes effect |
|---|---|---|---|
| Vertical sync | `HKCU\Environment` `FX_GLIDE_SWAPINTERVAL` = absent / 0 / 1 / 2 | ICD `fxapi.c:761` (getenv); Glide `gpci.c:1868` → `gglide.c:2749` (grBufferSwap) | games started from the desktop / Start menu after Apply ¹ |
| Frames queued ahead | `HKCU\Environment` `FX_GLIDE_SWAPPENDINGCOUNT` = absent / 0-3 | ICD `fxapi.c:744`; Glide `gpci.c:1887` → `gglide.c:2762` | same ¹ |
| Fullscreen refresh rate | `HKLM\<key>` `FX_GLIDE_REFRESH` = absent (Auto) / a rate the driver lists | Glide `minihwc.c:4675` (`hwcInitVideo`, every board open; a rate the mode lacks falls back to the driver default, `win_mode.c:297-350`) | next game launch |
| Mipmap dithering | `HKLM\<key>` `FX_GLIDE_LOD_DITHER` = absent / 1 | Glide `gpci.c:1850` → `gtex.c:2549` | next game launch |
| 16-bit alpha blending | `HKLM\<key>` `SSTH3_ALPHADITHERMODE` = absent / 3 | Glide `gpci.c:1837` → `gglide.c:3900` (dither subtraction; off at 32 bpp) | next game launch |
| 16-bit video filter | `HKLM\<key>` `SSTH3_OVERLAYMODE` = absent / 2 / 3 / -1 | Glide `minihwc.c:4978` (`hwcInitVideo`) | next game launch |
| Glide gamma | `HKLM\<key>` `SSTH3_RGAMMA`, `SSTH3_GGAMMA`, `SSTH3_BGAMMA` (one value to all three; absent = 1.00) | Glide `gpci.c:1895-1897` → `gsst.c:2425` (at board open) | next game launch |
| Lock gamma to the Glide gamma | `HKLM\<key>` `FX_GLIDE_USE_APP_GAMMA` = absent / 0 | Glide `gpci.c:1899` → `gsst.c:3718, 3755, 3811` | next game launch |
| Skip the 3dfx splash plugin | `HKCU\Environment` `FX_GLIDE_NO_PLUGIN` = absent / 1 (only offered when `3dfxspl3.dll` is installed) | Glide `gsst.c:1162` (getenv, exactly "1") | same ¹ |
| SLI / anti-aliasing | `HKLM\<key>` `SSTH3_SLI_AA_CONFIGURATION` (see AA below) + `Diag\SliAA` | Glide `gpci.c:1770` (`h5SliAaConfigEnv`, `minihwc/h5sliaa.h:33`); ICD `fxapi.c:579` via `grGetRegistryOrEnvironmentStringExt` = `hwcGetenv` (`diget.c:969`); kernel `vcrmp_multi.c:253` (`sli_aa_allowed`, every SLI/AA request) | next game launch |
| OpenGL gamma | `HKCU\Environment` `FX_GAMMA` (absent = 1.30) | ICD `fxapi.c:858` | same ¹ |
| OpenGL dithering | `HKCU\Environment` `FX_DITHER` = absent (4x4) / 0 (2x2) | ICD `fxapi.c:876` | same ¹ |
| Texture sharpness | `HKCU\Environment` `FX_LOD_BIAS` = absent (-0.5) / -1.0 / 0 / 0.5 | ICD `fxsetup.c:566, 612` | same ¹ |
| Texture compression (2.2.0) | `HKCU\Environment` `RETROGL_TEXCOMPRESS` = absent ("Game decides", the default: a game's compressed internal format - S3TC/DXTn, legacy S3TC, FXT1 - is stored compressed, S3TC/DXTn as FXT1, as 0.1.86 did) / 0 ("Off - full-quality textures": stored as plain GL_RGB/GL_RGBA) / force ("Force - plain textures compressed too", 2.3.0: ICD 0.1.92+ also stores a plain RGB/RGBA 2D texture a game did not ask to compress as FXT1 - not alpha, luminance or intensity textures, nor one the game keeps updating; offered only where an installed ICD declares it ³) | ICD **0.1.89+** (fork master `676acf3`): `fxsetup.c` `fxSetupShadowReset` → `fxtc_mode(getenv("RETROGL_TEXCOMPRESS"))` (`fxtexcomp.h`; "0"/"off" in either case, blanks ignored), read once at the first board open; applied in `fxddtex.c` `fxDDTexImage2D` (`fxtc_teximage`). The extension strings stay advertised and data that arrives pre-compressed (`glCompressedTexImage2D`) is stored as it arrives, in both modes. **0.1.86/0.1.88 do not read it**: the panel searches the system ICD **and every game-local copy of ours** (`retrogl.dll` in a game folder) for the name and says on the row which of them ignore it ² | same ¹ |
| Real 16-bit colour (2.3.0) | `HKCU\Environment` `RETROGL_COLOR16` = absent / 1 | ICD **0.1.90+** `fxcolor16.h` `fxc16_switch`, applied ONLY in the ICD's own `wglChoosePixelFormat` when the display mode the game runs in is 16-bit or less (its own setting, or a desktop it keeps): a game that loads our driver by name and lets it choose the pixel format (Quake II `gl_driver retrogl`, whose 24-bit request becomes RGB565 with a 16-bit Z and no stencil). A game through Windows' `opengl32` (DOOM 3, CS 1.6, UT99 OpenGLDrv, ioquake3) or one that picks its own format (Quake III) gets what it asks for either way; `color16:` in `C:\retrogl.log` says which | same ¹ |
| DOOM 3-class features (2.3.0): who gets them, DOT3 bump mapping, cube maps, two-sided stencil, constant polygon offset in hardware, texture sharpness under AA, indexed geometry | `HKCU\Environment` `RETROGL_EMULATE` / `RETROGL_DOT3` / `RETROGL_CUBEMAP` / `RETROGL_STENCIL2S` / `RETROGL_ZBIAS` / `RETROGL_AA_LOD_BIAS` / `RETROGL_TNL_COMPACT`; every value but the default gated ³. **2.4.0:** the cube map row's "On - skies and reflections drawn on the card, face by face" = `face` (ICD 0.1.94, fork branch `retro3dfx-094-cube` `fxcube.h`). Run on `.124` (`voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/`, `perf_1216/facesky/`, `perf_1217/d3sky/`): 4,512 cube draws in demo1 on the card, none dropped, as fast as the default; glass reflections, and at four sky viewpoints the sky the default leaves black. One band at a pane's edge may be a cube-face seam, so it is not the default. **2.4.6:** that band was a depth fault (fixed in ICD 0.1.96/0.1.97) and the last texel offset was FXT1 (0.1.98), so ICD **0.1.99** makes face DOOM 3's default (`RETROGL_CUBEMAP` absent = `doom3`, `fxdoom3.h` `fxcm_active`); the row's default choice says so, and "On - for bump mapping only; skies/reflections not drawn" writes `skip` | ICD **0.1.93+** `fxdoom3.h`, read once at the first board open (`fxsetup.c` `fxDoom3ReadSwitches`) | same ¹ |
| Reuse transformed vertices across passes (2.4.0, experimental) | `HKCU\Environment` `RETROGL_TNL_REUSE` = absent (off) / doom3 (only where `RETROGL_EMULATE` applies) / 1 (every OpenGL game), both gated ³ | ICD **0.1.94** (fork branch `retro3dfx-094-reuse`): `tnl/t_reuse.h` `tnlr_mode`, read in `fxDoom3ReadSwitches`. Measured on `.124` with `=1` (`voodoo-cleanroom/vcr-kmd/evidence/perf_1216/tnlreuse/`): no gain in DOOM 3 at 640x480 or 1024x768 - off by default, in no preset. It keys vertex-buffer draws only (`TNLR_NOKEY_CLIENT`), so under ICD 0.1.95's default (the next row) DOOM 3 has nothing to key; the 0.1.95 ICD's reuse log says so | same ¹ |
| Vertex buffers (2.4.4) | `HKCU\Environment` `RETROGL_VBO` = absent (ICD default `doom3`: `GL_ARB_vertex_buffer_object` withheld where `RETROGL_EMULATE` applies, an image called `doom3*.exe` by default) / 1 (offered to every OpenGL game, DOOM 3 too) / 0 (offered to none), both gated ³. The ICD also takes `all` and `none`; the panel writes the digits | ICD **0.1.95** (fork branch `retro3dfx-095-vboguard` `d966fc8`): `tnl/t_vboguard.h` `tnlv_vbo_mode`, read in `fxsetup.c`. DOOM 3 sets its colour pointer for one vertex cache while another is bound; with `=1` the guard gives each such draw its current colour (10,850 draws on `.124`, none dropped), which stops 0.1.94's crash but leaves the terrain blends wrong (`voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3sky/`). Timedemo there: 12.1 and 12.2 fps by default, 11.7 with `=1` (640x480x32, bump mapping). In no preset | same ¹ |
| On-screen statistics, its hotkey and corner (2.4.0, experimental; 3D & Glide tab) | `HKLM\<key>` `FX_GLIDE_OSD` = absent (off) / fps / full; `FX_GLIDE_OSD_KEY` = absent (none) / 145 Scroll Lock / 122 F11 / 19 Pause; `FX_GLIDE_OSD_POS` = absent (top left) / tr / bl / br - all gated on our Glide's markers ³ | our h5 Glide, fork branch `retro3dfx-osd` (`glide3/src/gosd.c` `_grOsdEnv`, through `GETENV` = `hwcGetenv`, at `grGlideInit`); Glide and our-ICD OpenGL games; never drawn under anti-aliasing. Its values ask for NO confirmation (2.4.2 review: considered and left so - they are listed only once an OSD-capable Glide is installed and the group says "experimental"). Run on `.124` in Glide 094's round 2 (`voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/`, unattended, cfg 5, no AA): `fps` cost nothing measurable in Quake III and 0.39 % in Quake II, `full` 1.4 % and 2.1 % (about 0.12 ms a frame); the panel is in the engines' own screenshots, `FX_GLIDE_OSD_POS=br` included. The hotkey (`FX_GLIDE_OSD_KEY`) has not been tried by hand. Since 2.4.4 the help gives those costs | next game launch |
| AA edge filter (Quincunx), AA texture sharpening, 8x rook sample pattern (2.4.0, experimental; AA tab) | `HKLM\<key>` `FX_GLIDE_AA_FILTER` = absent (stock) / qx_sharp / qx_smooth; `FX_GLIDE_AA_LOD_BIAS` = absent / auto / -0.25 / -0.5 / -0.75 / -1.0 / -1.5 / -2.0; `FX_GLIDE_AA8_ROOKS` = absent / 1 - all gated ³. Any written value, `0` and `stock` included, arms the filter hooks (`hwcaaf.c` `hwcAafEnv`), so the default is always the DELETED value | our h5 Glide, fork branch `retro3dfx-quincunx` (`minihwc/hwcaaf.c`, `hwcGetenv`, at every board open). The filter needs 4x AA on four chips (cfg 7) or 2x on two (cfg 3); any other setting is refused and the refusal is logged in `C:\glideaa.log`. Act only while a game renders with AA (the row above). **2.4.1:** their values are listed only while "Allow EXPERIMENTAL anti-aliasing modes" is ticked, a new one asks for the AA confirmation (Apply refuses one without it), removing one never asks, and "Disarm AA now" deletes them (HKLM and HKCU Glide keys, read back) - a filter writes never-run slave-chip scaler registers at the next AA open. NOT yet run on hardware | next game launch |
| Desktop refresh rate | the display mode (`ChangeDisplaySettingsEx`, `CDS_UPDATEREGISTRY`), only rates the driver lists for the current resolution/depth, none when the list is not filtered by the monitor | vcr-kmd mode set | **now**: one paced switch, a 15 s keep-or-revert dialog, read back (current, saved, and the driver's `cur_hz`) |
| Text / Pattern fills / Straight lines on the 2D engine | `HKLM\...\Services\vcrmp\Diag` `Accel2DText` / `Accel2DPattern` / `Accel2DLine` = absent / 1 (REG_DWORD) | kernel `vcrmp.c:436-438` (`fill_info`, answering `IOCTL_VCR_INFO`, `vcrmp.c:741-747`) → display `vcrdd_2d.c:446-448` (`VcrDd2dInit`, called from `DrvEnableSurface`, `vcrdd.c:524`) | **now**: two paced switches (below), confirmed from the driver's `VCR_ESC_2D_STATS` |
| Graphics clock (the Clock tab) | nothing in the registry: `VCR_ESC_CLOCK` SET/RESTORE, 133-200 MHz, presets Stock / 150 / 175 / 183 | vcr-kmd `vcrmp_clock.c` `VcrCoreClock` (the master chip, <= 5 MHz steps, read back); every SLI enable copies it to the other chips (`vcrmp_sli.c` `init_slave`) | **now**: one press of Set; an overclock asks to be kept and goes back by itself after 15 s; chips 1-3 at the next game start |

¹ The environment is per process and copied from the parent: Explorer re-reads
it on the `WM_SETTINGCHANGE("Environment")` the panel broadcasts, so a game you
start from the desktop or the Start menu after Apply gets it. A program started
by something that was already running — **the retro agent's `LAUNCH`/`EXEC`
included** — keeps that parent's old environment until the parent restarts.

² **Texture compression** (the user, 2026-12-15: *"default to compressed, but
allow me to change it in the 3dfx tool"*). Reviewed and corrected the same day
(the help and this note had stated `.124` facts its own logs contradict).

- **What it changes, measured on `.124`** - Quake III 1.32c `demo four`,
  1024x768x32, 4 chips, vsync off, mipmap dithering off, `v56k_bench.py --titles
  quake3:retrogl` (a game-local ICD) with `--cvar r_ext_compressed_textures=1`
  against `=0`: ICD **0.1.89**, the first that reads this row, 116.7 fps
  compressed and 109.7 uncompressed (109.0 warm-up;
  `voodoo-cleanroom/vcr-kmd/evidence/perf_1215/icd089/summary.txt`). 0.1.86,
  which stores the same way and has no reader: 114.4/114.9 against 108.0-108.4.
  A compressed texture is FXT1 (lossy, 4 bits a texel); how it LOOKS against
  "Off" was **not measured** - no matched screenshots yet - so the help says
  "lossy", not "softer".
- **"Game decides" and "Off" change only a game that asks for compression**
  ("Force", below, reaches every game). Each game's own
  default (the cvar names read out of the staged binaries; the defaults from
  first-run configs): Jedi Academy (`r_ext_compress_textures` "1"), Return to
  Castle Wolfenstein SP/MP and SoF II multiplayer (`r_ext_compressed_textures`
  "1") ask; Quake III - retail 1.32c and the desktop's ioquake3,
  `r_ext_compressed_textures` "0" - and SoF II single player (no such switch;
  its `r_tf_*_compressed` formats default to uncompressed ones) do not. A box's
  saved configs can differ either way. On `.124` the tune on master
  (`scripts/benchmarks/v56k_tune.py`, `Q3HQ`) writes `r_ext_compressed_textures
  "0"` into RtCW's and SoF II's configs, so RtCW logged "compressed textures:
  disabled" there
  (`voodoo-cleanroom/vcr-kmd/evidence/lan_20261205/soak/20261205_001702/rtcw/rtcw_soak.log`)
  while Jedi Academy, whose cvar that tune misspells, logged "enabled". The "1" values come from `.145`/`.240` captures
  (`.claude/evidence-1080p/review-jka-sof2-rtcw/`), not from `.124`.
- **The user's "default to compressed" is NOT delivered for Quake III from its
  desktop icon** - OPEN, it needs a decision. That shortcut runs ioquake3
  (`FLEETGL.BAT` switches to retail `quake3.exe` only for a Voodoo 2's
  `3dfxvgl.dll`), which keeps `r_ext_compressed_textures` "0" in
  `%APPDATA%\Quake3\baseq3\q3config.cfg`, a file no tune touches; its run on
  `.124` logged "compressed textures: disabled"
  (`voodoo-cleanroom/vcr-kmd/evidence/perf_1215/baseline_shortcut/20261215_005045/q3/q3_timedemo.log`).
  Since 2.3.0 the row's **Force** can: ICD 0.1.92+ (`fxtexcomp.h` `FXTC_FORCE`)
  also stores the plain RGB/RGBA textures of a game that does not ask as FXT1
  (+3 to +35 % on 0.1.92, `voodoo-cleanroom/vcr-kmd/evidence/perf_1215/forcefxt1/`;
  level loads may take longer, not measured), offered where an installed ICD
  declares it ³. The other route is still open: the Quake III / Team Arena
  launchers writing `seta r_ext_compressed_textures "1"` into `fleetres.cfg` on
  Voodoo4/5 boxes (a fix in the staged library).
- **Which ICD reads it.** A row only the ICD reads is judged against every ICD a
  game may load: the system ICD (`OpenGLDrivers\<name>\Dll`) and each copy of
  ours a game loads by name from its own folder - `retrogl.dll` one folder down
  in `C:\Games` / `D:\Games` (Quake II's `gl_driver`, Quake III's `r_glDriver`
  "retrogl"; the bench stages them; on `.124` Quake III 1.32c ran a 0.1.89 copy
  over the 0.1.86 system ICD on 2026-12-15). Every name our ICD reads is a
  `getenv()` literal in the DLL, so it must be there as a **whole C string** -
  the name, then a NUL - or the row says that ICD ignores it: an orange note on
  the row and in `/report`, which also lists every copy it judged as a
  `game-local ICD:` line. A log line that only mentions the name (0.1.89 has two,
  followed by "=") does not count. The byte before the name is not judged: in
  both builds two of the 49 getenv names (FX_TRACE_TEX, MESA_CODEGEN) sit right
  after a pointer table ending in 0x63 'c'. Run over the real DLLs with the
  panel's own code: 0.1.86 (97ac2aae) ignores the row, 0.1.89 (d1bcbea3) does not,
  and 0.1.89 with its getenv literal blanked out (log lines kept) is said to
  ignore it - the first 2.2.0 build stayed silent there. A copy that is not ours
  (no `voodoo-cleanroom` tag) and no ICD found prove nothing and say nothing.
- **Apply** writes, reads back and broadcasts like every environment row, and
  adds a `[WARN]` per ICD that ignores the row **only when it wrote a value**
  ("Off"): "Game decides" deletes the value, the default an old ICD already gives.
- **Presets:** Maximum quality turns compression off (its button says "full
  textures" - the panel author's choice, not in the user's brief; confirm with
  the user); **Maximum speed asks for Force** where an installed ICD offers it
  and otherwise leaves it to the game (2.4.0: 2.3.0's Maximum speed DELETED a
  chosen Force - Quake III -11 to -31 %); Driver defaults deletes the value.
  **On `.124` (0.1.93 r10 declares Force) Maximum speed therefore turns on lossy
  FXT1 storage of EVERY OpenGL game's plain textures** - DOOM 3, CS 1.6 and UT99
  included, none measured with Force, nor its level-load cost (r10 5.2) - while
  its button says "no vsync, deeper frame queue": since 2.4.2 the status line
  says so when the preset fills it in ("it also FORCES lossy FXT1 compression of
  every OpenGL game's plain textures - the picture and the level-load time are
  not measured in DOOM 3, CS or UT99"; `ctl_preset_says`, also in `3dfxctl.log`).
  Measure DOOM 3's load time and picture under Force before relying on it.
- **The bench does not follow the panel:** every `v56k_bench.py` launch batch
  states the panel's environment rows (`BENCH_ENV`: vsync off, the rest unset),
  so a row measures the stack default unless the cell sets `--env
  RETROGL_TEXCOMPRESS=0`, which is tagged on the row; `versions.json` records it
  as `launch_env`. Since 2.4.0 it also SETS the gated Glide-KEY rows to one
  blank (`GLIDE_KEY_PINS`): `hwcGetenv` answers the environment before the Glide
  key, and our Glide reads an all-blank value as unset - so a run renders the
  build's own default whatever the panel left in the key (an unset name would
  let the key's value through; a default word would arm the AA filter hooks).
  One log line differs: the OSD build takes a set name as set whatever its
  value (`gosd.c` `osdCopy`), so with the blanks every Glide process logs one
  `glide3x h5 OSD (init): FX_GLIDE_OSD=" " -> 0 ...` line (hwcTrace and the
  `RETRO_GLIDE_MAPLOG` file) and draws nothing - an "off" check looks for the
  ABSENCE of a `glide3x h5 OSD session:` line, not of every OSD line. The
  AA-filter build logs nothing for a blank.
  An AA-filter round passes `--env FX_GLIDE_AA_FILTER=qx_sharp` (tagged); a
  value only in the Glide key never reaches a bench run. **Since 2.4.1 the
  campaign says so:** for each of these names the box holds with a real value
  (the HKLM or - since 2.4.2, `hwcGetenv`'s per-user half - the HKCU Glide key
  `SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`, either environment)
  and the cell does not arm, it logs
  `!!! NOT APPLIED: <name> is set (...), but every launch blanks it` and records
  it in `versions.json` as `glide_key_blanked` (`glide_key_values_blanked`; `None`
  and `!!! NOT CHECKED` when nothing Glide reads could be read). **Since 2.4.2
  `v56k_shots.py` and `v56k_repro_q3.py` say it too** - they build their launch
  from the same `bench_env()` and took the blanks silently.
  **The quincunx and OSD tracks' hw plans set their switches in the Glide key**
  (`impl-quincunx.md`, `impl-glideosd.md` on their branches): run their rounds
  with the value per cell - in a `v56k_aa_round.py` cell, the extra args
  `["--env", "FX_GLIDE_AA_FILTER=qx_sharp"]` (likewise `FX_GLIDE_AA_LOD_BIAS`,
  `FX_GLIDE_AA8_ROOKS`, `FX_GLIDE_OSD`) on EVERY cell, the `*_warm` ones too.
  **Since 2.4.2 the round carries that value on to its screenshots**
  (`shots_env_plan`): until then the shots took only `--shots-env`, so a
  Quincunx round's shots were stock AA beside cells whose `C:\glideaa.log` said
  ACTIVE. Cells that disagree on one of these names (some armed, some not, or
  two values) stop the round before its reboot until `--shots-env
  NAME=<value>` decides for the shots (`NAME= ` = the stock path); a
  `!!! NOT APPLIED` line from a cell or the shots goes into `round.json`. Before
  accepting a round, check that it really armed: `open: ACTIVE` in
  `C:\glideaa.log` for a filter, a `glide3x h5 OSD session:` line in the Glide
  map log for the statistics.

³ **Capability markers: a value is offered only where the DLL a game loads
declares it** (2.3.0 for our ICD, 2.4.0 for our h5 Glide; research
`voodoo-cleanroom/docs/research/doom3-v5/r10` section 4). A value newer than its
row - Force, the DOOM 3-class values, the cube faces, vertex reuse, every value
of the 2.4.0 Glide rows - carries the marker its reader must declare: our ICD's
`RETROGL_CAP:<VAR>=<value>` (fork `fxcaps.h`, ICD 0.1.93+), our Glide's
`RETRO3DFX_CAP:<VAR>=<value>` (fork `gcaps.h` / `hwcaaf.c`), `=*` for any value
of the documented type (a key code). The panel collects them in one pass over
each image - a whole C string, a NUL or binary data before it, a NUL after it,
each marker once, up to 8,192 bytes - from **every image a game may load for
that reader**: the system ICD and each `retrogl.dll` copy of ours in a game
folder; `system32\glide3x.dll` and each game-local `glide3x.dll` of ours (one
that carries a `RETRO3DFX_` literal; AmigaMerlin's or a wrapper is not judged)
- in the game folder and, since 2.4.1, in its `Bin\` and `System\` folders
(`ctl_game_dll_subdirs`): a game loads glide3x.dll from its EXE's folder, and
the bench stages ours in Serious Sam's `Bin\`.
Each gated value is then **all / some** (offered), **none** (every image read
lists its values and lacks this one: not implemented there) or **unknown**
(no image read lists it - an older build declares nothing, e.g. ICD 0.1.92
implements force and declares nothing - or none could be read); none and
unknown are not offered (fail-closed). What the panel says about it:
- on the row: a STORED value an image lacks, naming the image and what can be
  said - "does not implement it: a game that loads it gets the default
  instead" (an image that lists its values: orange) or "declares no values (an
  older build): whether a game that loads it honours "<value>" cannot be told"
  (grey; 2.4.0 said "gets the default" of these too - of ICD 0.1.92, which
  implements Force; `ctl_gated_note`, 2.4.1); the values not listed and why; an
  image whose list overflowed the panel's (`3dfxctl.log` names it);
- in `/report`: a `caps:` line under each image (`(none declared - ...)`, the
  markers, or OVERFLOW) and an `offered: <value>(all|some) ...; not offered:
  <value>(none|unknown) ...` line under each gated row;
- in the Apply summary: a `[WARN]` per image that lacks a value it WROTE;
- an ICD the NAME check proved does not read the row at all (a game-local
  0.1.86 copy and RETROGL_TEXCOMPRESS / RETROGL_CUBEMAP) counts as implementing
  none of its values (2.4.2, `ctl_image_caps`: a listed, empty list - NONE, not
  "cannot be told"), and only the name check speaks of it: its "does not read
  <NAME>" note and [WARN], not a second, contradicting value note (2.4.1 said
  "whether it honours ... cannot be told" of the same copy);
- the presets never write a gated value no installed image offers (it becomes
  the row's default, and the status line says so).

### "Without reboot", group by group

- **Glide registry values**: read by Glide at `grGlideInit`
  (`_GlideInitEnvironment`, `diglide.c:349`) or at each board open
  (`hwcInitVideo`) — the next game you start. No reboot.
- **Environment values**: the next game started from the desktop / Start menu
  (¹). No reboot, no logoff.
- **`Diag\SliAA`**: read at every SLI/AA request — the next Glide/OpenGL game.
- **`Diag\Accel2D*`**: read when the display driver builds a new surface.
  **A same-mode `ChangeDisplaySettingsEx(CDS_RESET)` is NOT one** — measured on
  XP SP3 with vcr-kmd in the QEMU test bed (2026-09-28): the recorder showed
  only `DrvAssertMode(FALSE/TRUE)`, no `DrvEnableSurface`, so the switches were
  never read. So on Apply the panel passes through another mode the driver
  lists **at the same resolution** (nearest lower refresh, else nearest higher,
  else the other of 16/32 bpp) and back: two switches through
  `tools/vcr_pace.h` (≥ 3 s apart, box-wide lock), the first as a temporary
  `CDS_FULLSCREEN` mode (so XP reverts it if the panel dies). The recorder then
  showed `DrvEnablePDEV` + `DrvEnableSurface` at the pass-through mode and again
  at the original one. If no such mode exists, or a Glide program holds the
  display, nothing is switched and the summary says the switches apply at the
  next mode change (a fullscreen game starting or ending) or the next boot.
- **Desktop refresh**: applied at once (one paced switch), 15 s to keep it.
- **Graphics clock**: applied at once on the Clock tab's own **Set** button (the
  bottom Apply/OK never touch it). Chip 0 moves the moment Set is pressed; chips
  1-3 are given chip 0's clock at every game start on all four chips - between
  games they idle at their reset word (0x0C01) or the last game's clock, and the
  tab says which. Refused while a 3D game holds the card (the driver refuses as
  well: `VCR_CLOCK_R_EXCLUSIVE`).
- Nothing the panel offers needs a reboot. Boot-time switches are not offered.

### The Clock tab - live, kept or put back, and "use this clock again"

- **Range 133-200 MHz** (the driver takes 120-219): below is nothing worth
  having, above it the 4-chip board's memory - which runs from the same clock -
  is a fifth past its rating. The value label shows what the PLL really gives
  (`vcr_clock.h`, the driver's own rule): 150 -> 149.7 MHz.
- **An overclock goes back by itself.** Above stock (`ctl_clock_confirm`) a
  topmost "keep this clock?" counts down 15 s with **Go back** as the default
  button, then sets the previous clock again (RESTORE if that was stock). Stock
  and below never ask - that is the direction a person goes to get away from a
  problem. **Stock** ends on the VBIOS's exact word, not a recomputed one.
- **"Use this clock again after Windows restarts"** (off by default) saves the
  card's clock in `HKLM\SOFTWARE\3dfxctl` `StartupClock`, stamped with Windows'
  own record of its last orderly shutdown (`HKLM\SYSTEM\CurrentControlSet\
  Control\Windows` `ShutdownTime` -> `StartupSeen`), and adds
  `HKLM\...\Run\3dfxctlClock` = `"<exe>" /startup`. At logon `/startup`
  re-applies the clock **only if Windows' stamp moved since** - i.e. the session
  that ran the clock ended in a clean shutdown - and consumes the stamp BEFORE the
  clock moves, so a crash in the next session is caught the same way. If the stamp
  did not move (a crash, a lock-up, the power) or either stamp is missing, it
  forgets the saved clock, removes the Run value, and leaves a note the Clock tab
  shows ("Last logon: NOT re-applied: ..."). Equality only, never order: `.124`'s
  clock resets after a power loss. **A logon is not a boot:** the Run value fires
  at a logoff/logon too, with the stamp unmoved - so when the card STILL RUNS the
  saved clock (its word is the saved clock's; the VBIOS puts its own back at every
  power-on) `/startup` does nothing at all. The first 2.1.0 build judged that
  case a crash, forgot the saved clock and wrote that the card was at stock. Measured on `.124`: an agent REBOOT through
  `safe-reboot.py` writes `ShutdownTime` too (04:50:56 and 05:01:18 UTC, two
  reboots). A clock set later while the box is ticked is saved only once KEPT.

### Anti-aliasing (experimental — read this)

`SSTH3_SLI_AA_CONFIGURATION` as the panel offers it on the V5 6000 (4 chips):

| value | mode | status on `.124` |
|---|---|---|
| 5 (or absent / 2) | SLI, all four chips | validated: fill 1124.6 Mpix/s = AmigaMerlin, Quake II 201 fps @640x480 (2026-09-26) |
| 0 | single chip | validated: Quake II 146.8 fps, whole stack ours (2026-09-26) |
| 6 | 2x AA | EXPERIMENTAL: runs since the kernel's AA fix of 2026-09-30 (Quake II, Quake III, UT 436); the ghost / double image of 2026-09-27 was very likely the setup window, not the AA output (`aa_supervised_0929`); Glide treats 6 exactly as 3 |
| 7 | 4x AA | EXPERIMENTAL: **froze the whole PC** in Glide's open on 2026-09-26, before the kernel's AA fix of 2026-09-30; since it, runs in Quake II, Quake III, UT 436 and Counter-Strike 1.6 |
| 8 | 8x AA | EXPERIMENTAL: froze on 2026-09-30, before that day's kernel fix; since it, runs in Quake II, Quake III and UT 436 |
| 1 | single chip + 2x AA | **never offered**: refused by our guarded Glide on > 2 chips; an unguarded Glide froze `.124` with it |
| 3, 4 | 2-chip AA values | **never offered on 4 chips**: our ICD renders without AA (`fxapi.c:589-606`) while Glide forces AA (`h5sliaa.h:33-58`) — 6/7 mean the same to both |

The 6/7/8 rows were brought up to date on 2026-12-24. The fix was `cfgAALfbCtrl` READ_EN on the
master chip pair (vcr-kmd, deployed 2026-09-30 16:43). Evidence:
`voodoo-cleanroom/vcr-kmd/evidence/glidelab/aa_vendor_0930/` and `aa_multigame_0930/`, the
unattended rounds in `perf_1215/aa_rounds/` and UT 436 in `perf_1219/g2on3_gates/aa/`. Since
2026-12-15, AA runs unattended only through `scripts/benchmarks/v56k_aa_round.py`, one setting
per clean boot (CLAUDE.md). What is still unproven, among it the kernel's AA safety net (shown
only on the 86Box bed) and every two-chip shape: `voodoo-cleanroom/docs/remaining-work.md`, "AA".
**The panel's own AA texts followed in the source only, and ship with the next panel build**
(see "Source only" under Build). The committed 2.4.6 still shows the AA history as it stood
in September: 4x froze, 2x drew a ghost, 8x never ran (its strings).

AA modes are **not listed** until "Allow EXPERIMENTAL anti-aliasing modes" is
ticked, which shows a warning (the freeze and ghost history - in the source since
2026-12-24 also what has run since the kernel's AA fix, and that its refusals are
proven only in an emulator, so someone must be at the PC - and every
`glide3x.dll` without our `RETRO3DFX_SLIAA_GUARD` in the system folder and
`C:\Games\*`, `D:\Games\*`) whose **default button is No**. Choosing an AA
mode and pressing Apply writes the value **and** arms the kernel's AA kill
switch `Diag\SliAA = 1`; choosing SLI / single chip / default deletes
`Diag\SliAA`. "Disarm AA now" deletes it at once. No preset selects AA, the
confirmation is asked again every session, and an armed switch turns the header
red. Hidden overrides of the chip mode (`FX_GLIDE_AA_SAMPLE`,
`FX_GLIDE_NUM_CHIPS` in the environment or either Glide key) are shown and can
be removed. 2-chip boards get 0/2 and 3/4, a 1-chip board 0 and 1 — both
unproven on our stack and labelled so.

### Deliberately not offered (and pinned by the tests)

- **Boot-time kernel switches** `D3D32`, `Reset3D`, `AllowPoke`, `Accel2D`,
  `D3D`, `TexPortFlush` (read once in FindAdapter — a reboot each) and the
  **diagnostics** `SliPersistAll`, `SliAAVendorRecipe`, `SliAAReadback`,
  `FlipDeadline`, `DebugPort`, `EdidFilter`, `Ddc`, `Mon*`, `Disable` … The
  panel's writer refuses every Diag name but the four; it deletes values,
  never a key (that key holds the phase history and the kill switches).
- `FX_GLIDE_LOD_BIAS`: only offsets a game's own `grTexLodBiasValue()` call
  (`gtex.c:2455`) — for most Glide games it does nothing.
- `SSTH3_GRXCLOCK` / `SSTH3_MEMCLOCK`: read, but the PLL programming is compiled
  out of the Windows build (`HWC_ACCESS_DDRAW=1`, the `#if` at `minihwc.c:2360`).
  The clock is offered on the Clock tab instead, through the driver.
- `Diag\CoreClock`: the driver's clock kill switch - the panel never writes it.
- `FX_GLIDE_ANALOG_SLI`: forced to 1 on a 4-way board (`h5sliaa.h` `h5SliAaAnalog`).
- `FX_GLIDE_NO_SPLASH`: on Win32 `grSplash` draws only through `3dfxspl3.dll`;
  "Skip the splash plugin" (`FX_GLIDE_NO_PLUGIN`) is the switch that works.
- `FX_GLIDE_SLI_BAND_HEIGHT`: changes the SLI request the kernel programs; never measured.
- `FX_GLIDE_AA_TOGGLE_KEY` & co.: switch AA live, past every gate.
- ICD compatibility switches (`FX_NO_PALETTED_TEXTURE`, `FX_SGIS_MULTITEXTURE`,
  `FX_NO_MULTITEXTURE`): per-game workarounds belong in the title's launcher,
  not machine-wide.

## Build

```bash
cd scripts/3dfx/3dfxctl
make            # i686-w64-mingw32-gcc, static, GUI; resources via windres
```
Imports only kernel32, user32, gdi32, advapi32, comctl32 and msvcrt — every
name checked against the real XP SP3 export tables in `xp_exports/`
(`tests/python/test_3dfxctl_panel.py`); `uxtheme.dll` is loaded at run time.
The comctl32 v6 manifest (XP visual styles) and the icon (`make icon` →
`make_icon.py`, our own artwork in BMP entries XP and Win9x read) are resources.
**The committed 2.4.6 exe still carries the old icon resource, 3dfx's logo**:
`3dfxctl.ico` became our picture on 2027-01-02 and reaches the exe at the next
build, which takes a new number. Rebuilds when
`vcr_pace.h` or `vcr_ioctl.h` change.

**A new binary gets a new number.** `CTL_VERSION` (`3dfxctl.c`: the title bar,
`/report`, the Apply summary) and the `VERSIONINFO` block in `3dfxctl.rc` (file
Properties) say the same version - `check_pe` fails a build where they differ
(2.1.2 and 2.2.0 shipped with the block still at 2.1.1). Once a build is on the
share, the next different build bumps the version: the 2.2.0 review fixes were
built as **2.2.1** because 2.2.0 (md5 `7862c191`, 429,057 bytes) is the one
published to `Utility\Retro Automation\3dfx\` (2026-12-15, 10:34); 2.2.1's
import list is that build's (158 names, same six DLLs). 2.2.1 is built and
committed, NOT published. **2.4.0** (2026-12-16: the 2.3.0 audit's seven findings,
the Glide rows and ICD 0.1.94's values; md5 `4fd5d80a`, 159 imports - one new,
gdi32 `GetTextExtentPoint32A`, for the two-line labels) is built and committed,
NOT published - nothing in it has run on a box yet; its `/report` and its tabs
under Wine are in `evidence/20261216_wine/`. **2.4.1** (2026-12-16, the review of
2.4.0: the stored-value note in two kinds, the AA quality rows behind the AA
confirmation and removed by Disarm, the game-local Glide in `Bin\`/`System\`;
`push_3dfxctl.py` publishes only with `--share`) is built and committed, NOT
published - its import list is 2.4.0's (159 names). **2.4.2** (2026-12-16, the
review of 2.4.1; md5 `aa48849f`, 459,716 bytes, the same 159 imports): an ICD
the name check proved does not read a row (a game-local 0.1.86 and
`RETROGL_TEXCOMPRESS` / `RETROGL_CUBEMAP`) counts as implementing none of its
values - `ctl_image_caps` gives it a listed, empty list - so a cube `face`
that every ICD reading the row lacks is "not implemented" (NONE) rather than
"declares no values ... or could not be read", and the row note and Apply's
[WARN] no longer say "cannot be told" of a copy the line before says does not
read the row (`ctl_image_named`: the name check's note and [WARN] cover it);
the AA confirmation names the AA quality settings it unlocks; Maximum speed's
status line says it forces FXT1 in every OpenGL game (`ctl_preset_says`);
`push_3dfxctl.py --share` never reports an unverified publish as one. Built
and committed, NOT published, not run on a box; its `/report` under Wine with
the review's images is in `evidence/20261216_wine/report_2.4.2.txt`.

**2.4.3** (2026-12-16; md5 `b68ca3ac`, 460,228 bytes, the same 159 imports)
changes one text, the Cube maps help (`ctl_logic.h`, the `RETROGL_CUBEMAP`
row). 2.4.2's ended "Face by face: ICD 0.1.94+, not yet run on this board."
2.4.3's says what face mode did on `.124` under ICD 0.1.94 on 2026-12-16. From
`voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/`: in DOOM 3's demo1 it drew
4,512 cube draws on the card, none dropped, as fast as the default (11.6 fps at
640x480 both ways). From `perf_1216/facesky/` (every 100th frame of demo1, the
defaults against face mode): it adds glass reflections the default leaves out
(frames 1400, 1500 and 1700), and one band at a pane's edge may be a cube-face
seam, not settled. demo1 has no sky, so none has been seen, and face mode is not
the default. It never says "all" the cube draws: the defaults count 4,752
dropped before T&L, while face mode counts a draw when it starts rendering,
after T&L, so the two counts are not of the same draws (what the 240 between
them are: `perf_1216/icd094/README.md`). It also never says "no visible seams",
because of the band. The design's estimate that 2.4.2 carried ("about a thousand
triangles a frame, well under a millisecond") is gone: the run measured the
cost. Built and committed, NOT published, not run on a box. **2.4.3 is the build
the on-box checks below are for**: 2.4.2's were never run, and the two differ
only in this text. Under Wine (`evidence/20261217_wine/`) its `/report` is
2.4.2's except for the first line (`report_2.4.2.txt`, `report_2.4.3.txt`), and
the tooltip shows the whole help (982 characters, the panel's longest; Wine's
tooltip shows at most 1,023, and `t_every_help_fits_its_tooltip` holds every
row's help within that).

**2.4.4** (2026-12-17; md5 `797f969f`, 461,793 bytes, the same 159 imports) is
for ICD 0.1.95 (fork master `d966fc8`). It adds one row, **Vertex buffers**
(`RETROGL_VBO`), the OpenGL tab's last, in a group of its own, "OpenGL
compatibility": absent = the ICD's default `doom3` (DOOM 3, where
`RETROGL_EMULATE` applies, is not offered `GL_ARB_vertex_buffer_object`),
"Every OpenGL game, DOOM 3 too - its blends come out wrong" = `1`, "No game" =
`0`, both gated ³, in no preset (Driver defaults deletes it). It is not marked
experimental: the default and `1` both ran on `.124`
(`voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3sky/`). Its help says why DOOM 3
goes without (its own code sets a colour pointer for one vertex cache while
another is bound), what `1` does there (the ICD's guard gives each such draw its
current colour - 10,850 draws, none dropped - and the blends stay wrong) and the
timedemo (12.1 and 12.2 fps by default, 11.7 offered). Three helps change:
**Reuse transformed vertices** says 0.1.95's default leaves it nothing to key in
DOOM 3 (it keys vertex-buffer draws only; the 0.1.95 ICD's reuse log says the
same) - 1,008 characters, now the panel's longest, so on-box step 2 checks that
tip; **Cube maps** says what face mode drew at the sky viewpoints (the sky the
default leaves black, at four of them), the band still not settled, so face mode
is still not the default; **On-screen statistics** gives what it cost on `.124`
(Glide 094 round 2, `perf_1216/glide094`) in place of "Not yet run on this
board." The bench pins `RETROGL_VBO` unset in every launch (`ICD_ENV_PINS`), so
a value the panel left in `HKCU\Environment` never rides into a run. Built and
committed, NOT published, not run on a box. Under Wine
(`evidence/20261217_wine244/`): its `/report` is 2.4.3's plus the version line
and the new row (both its values not offered - there is no ICD to read there),
and the Reuse and Vertex buffers tooltips hold their whole helps.

**Text a later build changes:** 2.4.4's Cube maps help says one band at a pane's
edge may be a cube-face seam; when a reference render of `perf_1216/facesky`'s
frame 1700 settles it, the help says what it showed. The AA edge filter, AA
texture sharpening and 8x rook pattern helps still say they have not run on this
board; the Quincunx filter has since run on `.124` (rounds B and C, 2026-12-16,
the user watching; their evidence and the user's verdict on the CRT are not yet
landed), and those helps say what the rounds showed once they are. The
statistics hotkey (`FX_GLIDE_OSD_KEY`) has not been tried by hand. Each change
comes in a rebuild with a new version number; 2.4.4 keeps its text.

**Source only, ships with the next panel build (2026-12-24).** These are the AA warnings:

- the confirmation (`aa_confirm`);
- the mode list's evidence for 6/7/8 (`ctl_aa_describe`);
- the chip-mode help (`CTL_ID_AA`);
- the comments that carried September's history.

They now say what ran on `.124` after the kernel's AA fix of 2026-09-30, and they keep a
warning wherever a risk remains:

- the freezes before that fix are still named;
- the kernel's AA refusals are proven only in an emulator, so the confirmation still asks for
  someone at the PC;
- the scan for Glide DLLs without the SLI/AA guard stays;
- the two-chip modes still say they never ran;
- the AA quality settings ran on `.124` (`perf_1216/quincunx`) with no verdict on their picture
  recorded.

The tests pin the new text (`t_aa_modes_are_listed_only_when_allowed`,
`test_the_confirmation_is_explicit_and_defaults_to_no`,
`test_the_aa_confirmation_names_the_quality_settings_and_speed_says_force`). Nothing was built
or published, and `CTL_VERSION` stays 2.4.6: the committed `3dfxctl.exe` is 2.4.6's and shows
the old text until the next build, which takes a new number.

## The agent deploys it (agent 1.94.0+)

Every XP/2000 box with a present Banshee/Voodoo3/4/5 gets `3dfxctl.exe` and
`fxpanel.ico` copied from the share's `Files\Utility\Retro Automation\3dfx\` at
agent start, plus a "3dfx Control Panel" desktop shortcut wearing that icon
that GAMESYNC keeps. **The icon is our own artwork** (user decision
2027-01-02: 3dfx's logo is a trademark): `make_icon.py` draws it from code - a
chip with a waveform on its die, green on black, preview
`fxpanel_preview.png` - and writes `fxpanel.ico` and the identical
`3dfxctl.ico` (the exe's resource): 16/32/48 px, 8- and 24-bit BMP images.
Agents up to 1.107.x deployed `3dfxlogo.ico`, 3dfx's logo from AmigaMerlin
3.1's `Driver Setup.exe`; the next agent copies `fxpanel.ico` instead,
rewrites a shortcut that still names the old file, and deletes the retired
`C:\RETRO_AGENT\3dfxlogo.ico` once `fxpanel.ico` is in place. **Publish
`fxpanel.ico` to the share before that agent release.** To ship a new build:
`make`, then publish BOTH files there (`push_3dfxctl.py <ip> --share` does it
through a box's Z: and reads both back through `/mnt/retro-share`, or
`sharewrite.py put`); each box picks it up at its next agent start.
`FxPanelBoot` in `HKLM\Software\RetroAgent` says what the last start did.

**Publishing is explicit (2.4.1).** Until 2.4.1 `push_3dfxctl.py <ip> --deploy`
ALSO published to the share unless `--no-share` was given - so testing a build
on one box sent it, unverified, to every applicable box at its next agent
start. Now only `--share` publishes. **And the agent takes a test build back:**
`fxpanel_ensure` copies whenever the box's `C:\RETRO_AGENT\3dfxctl.exe` differs
from the share's in size or write time, so a build deployed to one box lasts
until that box's next agent start (any reboot - every safe-reboot of an AA
round). A test window therefore holds the box:

```bash
python3 scripts/3dfx/3dfxctl/push_3dfxctl.py <ip> --deploy --hold  # FxPanel=0, read back
python3 scripts/3dfx/3dfxctl/push_3dfxctl.py <ip> --report         # before EACH step
python3 scripts/3dfx/3dfxctl/push_3dfxctl.py <ip> --release        # the test is over
python3 scripts/3dfx/3dfxctl/push_3dfxctl.py <ip> --share          # verified: the fleet
```

`--hold` writes `HKLM\Software\RetroAgent\FxPanel` = REG_DWORD 0 (the agent's
off switch: `FxPanelBoot` then reads `off (...)`) and reads it back;
`--release` removes that VALUE with `reg delete ... /v FxPanel /f` and reads the
key back - never `REGDELETE`, which deletes the whole `Software\RetroAgent` key.
Every report the script prints is checked against the exe's own VERSIONINFO
(`3dfx Control Panel <version> report`, exit 3 when the box runs another
build); after `--deploy` without `--hold` it says loudly when the share holds
another build. **A publish that cannot be read back is not reported as one
(2.4.2, the review of 2.4.1):** 2.4.1 printed "copied, NOT verified" and then
the PUBLISHED banner, exit 0, when the host's `/mnt/retro-share` could not be
read. Now `--share` refuses before anything is copied while that mount is not
readable, unless `--unverified` is given; then - or when a read-back fails
part-way - the run ends with `PUBLISHED - NOT VERIFIED`, exit 4. Tests:
`tests/python/test_push_3dfxctl.py`.

## Deploy to `.124` and verify (the owning session; nothing here was run on `.124`)

Preconditions: the V5 6000 on vcr-kmd, the user at the box (the panel is for a
person; AA must never be armed unattended — see the memory note "AA tests need
the user at the box").

1. **Install** (no display or driver change) and **hold** it there for the
   test (2.4.1: the agent would otherwise put the share's build back at the
   box's next agent start; nothing is published without `--share`):
   ```bash
   python3 scripts/3dfx/3dfxctl/push_3dfxctl.py 192.168.1.124 --deploy --hold
   ```
   It sets `FxPanel`=0 (read back), refuses while a `3dfxctl.exe` runs there, UPLOADs, copies to
   `C:\RETRO_AGENT\3dfxctl.exe`, **DOWNLOADs it back and compares md5**, makes
   "3dfx Control Panel" shortcuts in the All Users Start Menu and on the All
   Users desktop (icon from the exe; GAMESYNC sweeps desktop `.lnk`s it did
   not write, so the desktop one lasts until the next GAMESYNC run — the Start
   Menu one stays), and prints `3dfxctl.exe /report`. Check the report says
   `lane: vcr-kmd (our stack)`, 4 chips, 64 MB per chip, the Glide key
   (`...\3dfxvs\Device0\glide` on `.124`), `system glide3x.dll` guard state,
   `Diag\SliAA: absent`, and lists the current values (the vendor panel left
   `FX_GLIDE_REFRESH=75` and `SSTH3_SLI_AA_CONFIGURATION=5` there).
2. **Look at it**: the user opens it from the Start Menu (or `LAUNCH
   C:\RETRO_AGENT\3dfxctl.exe`, then `SCREENSHOT 0`). Check the header (card,
   `4 x VSA-100, 64 MB each = 256 MB (the 256 MB VBIOS mode)`, desktop mode, SLI
   idle, AA off), each tab, the tooltips, and that the Advanced tab's override
   list is what `/report` said. Among the tooltips, hold the pointer on the
   OpenGL tab's Reuse transformed vertices across passes list: its help is the
   panel's longest (1,008 characters), only Wine's comctl32 has shown it, and on
   XP it must end "(Vertex buffers, below): nothing to key." - a tip cut short
   there means XP's tooltip holds less than Wine's 1,023 characters, and the
   longer helps need shortening. (Up to 2.4.3 this step named the Cube maps
   help, then the longest.)
3. **Glide values** (e.g. Mipmap dithering on, 16-bit video filter "4x1",
   Glide gamma 1.20) → Apply. Verify the post-condition, not the summary:
   `REGREAD HKLM SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide` →
   `FX_GLIDE_LOD_DITHER=1`, `SSTH3_OVERLAYMODE=2`, `SSTH3_RGAMMA/GGAMMA/BGAMMA=1.20`.
   Then a Glide app reads them at its next start: a glidelab run
   (`voodoo-cleanroom/vcr-kmd/tools/glidelab_run.py 192.168.1.124 fill --cfg 5 ...`)
   or Quake II — the gamma is visible; `glidelab_run.py --collect` reads every
   Glide registry location back.
4. **Environment values** (Vertical sync On, OpenGL gamma, …) → Apply. Verify
   `REGREAD HKCU Environment` (as the console user). To see them in a game,
   start it **from the desktop icon** (`UICLICK` on it) — an agent `LAUNCH`
   inherits the agent's old environment (¹). Vsync On: a Quake II timedemo from
   the desktop icon is capped near the refresh rate (e.g. ≤ 85 fps at 85 Hz)
   instead of ~170-200. **Texture compression** (²): open the OpenGL tab - an
   ICD older than 0.1.89 as the system ICD or as a game's own `retrogl.dll` puts
   an orange note on the row naming it (`/report`: its NOTE, and a
   `game-local ICD:` line per copy); with 0.1.89+ everywhere there is none.
   Off → Apply: `REGREAD HKCU Environment` shows `RETROGL_TEXCOMPRESS=0`, and the
   summary carries a `[WARN]` only if an installed ICD lacks the reader. Then
   start any OpenGL game from its desktop icon (`UICLICK` - not `LAUNCH`, ¹),
   quit it and `DOWNLOAD C:\retrogl.log`: ICD 0.1.89+ writes `texcompress:
   RETROGL_TEXCOMPRESS=off - ...` at every context creation. Game decides →
   Apply deletes the value (no `[WARN]`), and the next game's line reads `=game
   - ...`. What it costs is measured with the bench, not from the desktop: the
   desktop Quake III (ioquake3) never asks for compression, so Off changes
   nothing there. `v56k_bench.py --titles quake3:retrogl --resolutions 1024x768
   --depths 32 --configs 5 --cvar r_ext_compressed_textures=1` against the same
   plus `--env RETROGL_TEXCOMPRESS=0` (0.1.89: 116.7 against 109.7 fps).
5. **2D switches** (Text on the 2D engine) → Apply. Expect the monitor to
   re-sync twice, ≥ 3 s apart (paced). The summary must say `[OK] display
   passed through ... and is back at ...` and `[OK] the driver now reports text
   ON`. Cross-check: `REGREAD HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag`
   → `Accel2DText=1`; `vcrctl log` shows `DrvEnableSurface` twice around the
   Apply; `C:\vcr\lastswitch.dat` was stamped. Turn it off again the same way.
   (A vcr-kmd older than the switch reports `[UNCONFIRMED]`/"predates this
   switch" instead — that is the honest answer, not a failure of the panel.)
6. **Desktop refresh**: pick another listed rate → Apply → the keep-or-revert
   dialog; let it count down and check `DISPLAYCFG get` is back at the old rate,
   then repeat and press Keep. Never pick a rate the driver does not list (the
   panel cannot).
7. **AA — only with the user at the box, per the v56k plan**: tick "Allow
   EXPERIMENTAL", read the warning, Yes; pick 2x AA → Apply; verify
   `SSTH3_SLI_AA_CONFIGURATION=6` and `EXEC reg query
   HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag /v SliAA` → `0x1`; the
   header is red. Then choose SLI → Apply (or "Disarm AA now") and verify
   `SliAA` is **gone** (`reg query` says it cannot find the value) and the value
   is 5. Never `REGDELETE` the Diag key.
8. **Clock** (the Clock tab; verified on `.124` 2026-09-29, evidence
   `evidence/20260929/`): Cool 150 -> Set: the message quotes the word read back
   (0000f929) and `C:\vcr\vcrctl.exe clock` agrees; Quick 175 -> Set -> leave the
   "keep this clock?" alone: 15 s later the card reads the old clock again; again
   and **Keep it**: it stays (0000da1d); Stock -> Set: 0000e721 exactly. Tick "use
   this clock again": `REGREAD HKLM SOFTWARE\3dfxctl` shows `StartupClock` and
   `StartupSeen` = Windows' current `ShutdownTime`, and the Run value exists.
   `EXEC C:\RETRO_AGENT\3dfxctl.exe /startup` in the SAME session must do
   NOTHING (the card still runs the clock: a logon, not a boot) - all three values
   stay. To see the crash path without crashing: `vcrctl clock restore` (the card
   back at the VBIOS's word, as after a reset), then `/startup`: the stamp has not
   moved, so the three values are gone and `StartupClockLast` says "NOT re-applied:
   Windows did not shut down cleanly ...". Across a real `safe-reboot.py` it must
   say "re-applied ..." and the card read the clock.
   Leave the box at Stock with the box unticked.
9. `DOWNLOAD C:\RETRO_AGENT\3dfxctl.log` — every change the panel made, with
   its read-back and pace-gate result.

Rollback: delete `C:\RETRO_AGENT\3dfxctl.exe` and the two shortcuts; the
values it wrote are listed in `3dfxctl.log` ("Driver defaults" removes every
value it manages).

## Vintage lane

The first 3dfxctl's 14 rows (clock, vsync Glide/D3D, refresh override, desktop
and Glide gamma LUTs with the desktop wash-out clamp, SLI/AA, band height,
overlay filter, alpha dither, LOD bias, FIFO size, tiling, verbose log) against
`...\3dfxvs\Device0` (`REG_DWORD`/`REG_BINARY`), `\D3D` (`SSTH3_*`) and `\glide`
(`FX_GLIDE_*`), with that driver's own "boot / mode set / game start" rule.
Only their names are checked against the vintage H5 tree (the W2K driver spells
its `SSTH3_` names as `RK_PREFIX"..."`); their readers were not re-audited in
this change. Its AA values also need the experimental confirmation.

## Tests

`tests/native/test_3dfxctl_logic.c` (the table and every decision, true source;
section 8 the texture-compression row and its help, the presets' values, the
table's group order, the installed-ICD check - a name counts only as a whole C
string - and Apply's `[WARN]` only for a value it wrote; section 9, 2.4.0: an
image without a capability list is "unknown", the images lacking a value named,
Maximum speed's Force through the gate, the 8,192-byte list with the ICD's real
table, a marker after binary data, the Glide values gated on Glide images, the
2.4.0 rows),
`tests/python/test_3dfxctl_settings.py` (every name against the Glide / ICD /
kernel source that reads it - the texture-compression row FAILS against an ICD
source without its reader, e.g. a clone older than fork master 676acf3),
`tests/python/test_3dfxctl_panel.py` (pace gate,
Diag writes, AA gating, XP imports, manifest, icon, a fresh build; the
`/report` line of the new row, checked against `.124`'s real 2.1.2 report; the
game-local ICD copies judged like the system ICD; the scan raises no "no disk"
dialog), `tests/python/test_v56k_bench.py::test_every_launch_states_the_panels_environment_rows`
(the bench states every environment row of this table),
`tests/python/test_3dfxctl_clock.py` (the Clock tab: the escape only, the range,
keep-or-revert, the logon re-apply's stamp order),
`tests/python/test_icd_caps_source.py` (2.4.0: every marker a value its parser
reads, every value the panel gates declared by the build that implements it -
fork branches read through `tests/python/fork_source_support.py` - none a declared
default, `tests/native/fxcaps_pin.h` byte-identical) and
`tests/python/test_v56k_bench.py::test_every_launch_blanks_the_panels_gated_glide_key_rows`
+ `::test_a_glide_key_value_the_pins_blank_is_said_not_silently_dropped` (2.4.1),
`tests/python/test_push_3dfxctl.py` (2.4.1: nothing published without `--share`,
`--hold`/`--release`, the report's version; a fake agent, no network). 2.4.1's
native additions: `t_a_stored_value_an_older_build_may_implement_is_not_said_to_get_the_default`,
`t_the_aa_quality_rows_are_listed_and_written_only_with_the_aa_confirmation`,
`t_a_games_own_glide_is_looked_for_where_its_exe_is`. 2.4.2's (the review of
2.4.1): native `t_an_icd_that_does_not_read_the_row_does_not_implement_its_values`,
`t_maximum_speed_says_it_forces_fxt1_compression`;
`tests/python/test_3dfxctl_panel.py::test_the_committed_exe_carries_the_2_4_2_fixes`,
`::test_the_aa_confirmation_names_the_quality_settings_and_speed_says_force`;
`tests/python/test_push_3dfxctl.py::test_a_publish_that_cannot_be_read_back_is_never_reported_as_published`;
the bench side in `tests/python/test_v56k_aa_round.py` (the cells' Glide-key
switches reach the shots, a disagreement stops the round before its reboot,
NOT APPLIED reaches round.json, the shots and the repro say the blanks) and
`tests/python/test_v56k_bench.py::test_the_per_user_glide_key_glide_reads_is_recorded_and_said`.
2.4.3's (the cube map help): native
`t_the_cube_map_help_says_what_face_mode_did_on_this_board` (what ran and what
the frames showed, 2.4.2's words gone, no "all" and no "no visible seams" in any
case, face mode still not the default and no preset writes it),
`t_every_help_fits_its_tooltip` (every row's help within the 1,023 characters
Wine's tooltip shows) and
`tests/python/test_3dfxctl_panel.py::test_the_committed_exe_carries_the_2_4_3_cube_map_help`
(the whole help in the binary).
2.4.4's (ICD 0.1.95's Vertex buffers): native
`t_the_vertex_buffer_row_offers_only_what_icd_0_1_95_declares` (the row's tab,
store, reader and flags; absent = the ICD's default, `1` and `0` gated on their
markers, no explicit `doom3`; both offered where a 0.1.95-shaped image declares
them, not implemented where a 0.1.94-shaped one declares a list without them -
and that image does not read the row; Driver defaults deletes it, the other
presets keep it; the help's measured claims, and none it cannot make);
`t_every_help_fits_its_tooltip` now also pins WHICH row's help is the longest
and how it ends; the 2.4.0 and 2.4.3 tests pin the Reuse, Cube maps and
statistics texts;
`tests/python/test_3dfxctl_panel.py::test_the_committed_exe_carries_the_2_4_4_rows`
(the four helps whole in the binary, the new values and labels, the old words
gone, the version 2.4.4) and
`::test_the_on_box_tooltip_check_names_the_longest_help` (on-box step 2 names
the longest help's row, its length and its last words);
`tests/python/test_v56k_bench.py::test_every_launch_pins_the_icds_texture_storage`
(`RETROGL_VBO` pinned unset).
Evidence from the QEMU test bed: `evidence/`.
