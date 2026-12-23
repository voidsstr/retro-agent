# Counter-Strike: Source v34 on the Voodoo 5 6000 (`.124`, vcr-kmd D3D HAL), 2026-12-23

**Verdict: it runs.** CS:S v34 (Source 2006, build 3698) starts from the staged desktop launcher. It reaches
its menu fullscreen in about 30 s, loads maps and draws them, and quits cleanly through its own console. Source
picks **dxlevel 60**, its DirectX 6 fixed-function path. Valve's own Video Stress Test (`test_hardware`, the
menu's VIDEO STRESS TEST):

| mode | Video Stress Test, engine's "Average framerate" | ring, same frames |
|---|---|---|
| 640x480x32 @ 120 Hz | **28.82 fps** | 28.90 |
| 800x600x32 @ 120 Hz | **25.49 fps** | - |
| 1280x960x32 @ 85 Hz (what the staged launcher asks for on this CRT) | **14.64 fps** | 14.74 |

The operator asked: "would counter strike source run on our voodoo 5 6000 drivers?".

**In a real map it found a driver bug, now fixed.** A de_dust2 match with six bots (run 5) loaded and played, but
the world, the models and every glyph drew without their textures. The D3D HAL's surface-handle table had 4,096
fixed slots; de_dust2 names more than 6,000 surfaces, and every texture named after the table filled resolved to
nothing. With the fix (a table that grows, `include/vcr_htab.h`, deployed 16:09) the same match draws properly
(run 7): the walls, the crates, the sand, the player models, the radar and the HUD text. It plays at **4-5 fps**
at 800x600 with six bots, CPU-bound in the Direct3D runtime's software T&L and in the HAL's register writes.
Details in [In game](#in-game-de_dust2-with-bots) below.

**Stack** (clean-room lane; results belong to it):
- vcr-kmd kernel driver: miniport `vcrmp.sys`, display DLL `vcrdd.dll` and its DX7 D3D HAL.
- The Direct3D 9 runtime drives that DX7 DDI.
- One VSA-100 renders. Direct3D has no SLI on this driver (G51).
- Diag: `D3D32=1 D3DBigTex=7 D3DSafe=19 D3DFeat=3 SliAA=0`, no `D3DCmdFifo`.
- Box: Athlon XP 2400+ (2.0 GHz, no SSE2) and **255 MB RAM**, on agent 1.106.2. No AmigaMerlin code is
  in this path.

## Runs

| run | what | result | folder |
|---|---|---|---|
| 1 | `Play Counter-Strike Source v34.bat` (the desktop icon's path) | menu at 30 s, 5 min, no dialog; quit via the console | `css_run1_bat/` |
| 2 | `+map test_hardware` (no sv_cheats) | the flythrough ran but measured nothing: `bench_start` is a cheat in multiplayer | `css_run2_vst/` (NOTES.md) |
| 3 | `+sv_cheats 1 +map test_hardware`, 1280x960 @ 85 | **14.64 fps**; Source's results dialog says the same | `css_run3_vst1280/` |
| 4 | the same, 640x480 @ 120 | **28.82 fps** | `css_run4_vst640/` |
| 6 | the same, 800x600 @ 120 | **25.49 fps** | `css_run6_vst800/` |
| 5 | de_dust2, 6 bots, 800x600 @ 120 | played, **drawn untextured** (the handle-table bug); 4.25 fps | `css_run5_dust2_800/` |
| 7 | the same on the fixed driver (16:14), the MOTD closed by its OK button | **textured**; 3.4-4.6 fps | `css_run7_dust2_800_fix/` |

- Runs 3, 4 and 6 took no frames while the benchmark ran: one frame after it, then the console `exit`.
- Every run: the desktop came back at 1280x1024x32 @ 85 and no `#32770` dialog was left.
- `cstrike/console.log` is appended across runs; each folder holds the copy downloaded after its run.
- No `SourceBench.csv` was written (not in `cstrike\` nor the tree root). The engine's console line is the result.

## In game: de_dust2 with bots

### Run 5 (15:09, the deployed driver, f1b3673f)

`css_bots.py --name css_run5_dust2_800 --w 800 --h 600 --hz 120` (the arguments are in its `run.json`):

- **It played.** The map was up by the first frame (193 s after launch). The console log
  (`css_run5_dust2_800/console_after_run5.log`, downloaded after the run) shows the six bots joining and
  fighting, and the console `exit` shutting the server down cleanly.
- **The server's MOTD panel stayed up** over the view in all eight frames. The spectate keys reached the
  console (the same route closed the game), but nothing dismissed the panel.
- **Nothing drew its texture.** The world and the models are flat white and grey, and every glyph (the MOTD
  title, the OK button, `cl_showfps`) is a solid block (`css_run5_dust2_800_00.png`, `_04.png`; luma 76-255 in
  every frame). The menu and the stress test, earlier, were textured.

**Why: the D3D HAL's surface-handle table was full** (`ring_runs5to6.txt.xz`, read after the game exited):

- 114 `surface handle table full` warnings, for handles 6042-6155, and 16,215 `texture N refused: surf
  00000000` warnings for 134 distinct handles in 4717-6148, at 470 a second. They filled the 16,384-entry
  ring, which therefore holds only the last 35 s of the run.
- The table was a fixed 4,096-slot array (`MAX_HANDLES`). The runtime names every surface it creates
  (each texture, **each mip level**, system-memory copies, vertex buffers), and de_dust2 at dxlevel 60
  passes 6,000. A name the table refused resolved to NULL, and compute_regs drew that texture untextured.
  The design had been written on 11-12 (gap G42, `evidence/d3dplan_1112/designs/G42.md`); CS:S is the
  first title measured past the limit.
- The old table also cost time: a lookup of a refused handle scanned all 4,096 slots (twice per state
  computation), and every destroyed surface rebuilt the whole table.

**Where a frame went** (the one `prof` window left in the ring, 256 frames):

| | per frame |
|---|---|
| frame | **235.5 ms (4.25 fps)**, 14,006 triangles, 32.5 DrawPrimitives2 calls |
| inside the HAL's D3D calls | **85.7 ms**: FIFO room 10.2, syncs 3.5, log IOCTLs 1.3 (26,701 sent, 37,563 gated) |
| in flips | 3.4 ms |
| outside the HAL (Source, the runtime's software T&L, paging) | about 146 ms |

### The fix

`include/vcr_htab.h` (2026-12-23): the same (DirectDraw local, handle) key, linear probing from the handle's
Fibonacci hash, and a table that starts in the old static 4,096 slots and doubles in session pool
(`EngAllocMem`) up to 65,536 when it is half full - so it always has a free slot and lookups stay short.
A destroyed surface is removed by its own handle (Knuth's backward shift, no rebuild); a DirectDraw local is
removed in one in-place pass. If the pool refuses a growth, the table keeps working at its size, refuses
loudly and tries again 64 names later. The ring says what it did: `grew to N slots` (513/41), `could not
grow` (42), `full` (9), one summary of a context's texture refusals (43, and at most 32 refusal lines per
context), and the names a process left when it ended (44).

Tests: `tests/native/test_vcr_kmd_htab.c` (13 cases: de_dust2's 6,148 names resolve where the old table
refused 2,052 of them; the pool failing; every deletion shape; a model-checked random run with failing
allocations; 9 of 9 deliberate mutations caught) and `tests/python/test_vcr_kmd_htab.py` (the wiring).

With it, the two context fixes of the G42 design. A context keeps raw pointers to its bound textures for
`prepare()`'s flush, which runs before the handles are looked up again, and that flush writes the surface's
`dwReserved1`. Until now a destroyed texture stayed there (a write into freed session pool, latent; the review
raised it again because the growing table makes every texture of a big map bindable). Now a surface that leaves
the table leaves every context, and a re-named bound handle makes its context recompute first.

**Review** (workflow, two lenses, before the deploy): "deploy as is" from both. The table: an exhaustive search
of every state of 2-16-slot tables (up to 1.04 billion checked transitions) and a 153.6-million-operation
differential fuzz under ASan/UBSan found nothing; of 34 planted bugs the native test killed 28, and the two
realistic survivors (removal never shrinking the table, a shrink keeping its retry count) are now caught by two
new drain tests. The driver: every caller still runs under the DirectDraw lock at PASSIVE_LEVEL, a failed
`EngAllocMem` leaves a working table that refuses loudly, and the cached-pointer hazard above.

The deployed build is **f1b3673f plus this change only** (`vcrdd.dll` 52818d76, 140,670 B; `vcrmp.sys`
rebuilt from f1b3673f): f1b3673f rebuilt here gives code identical to the binaries that were on `.124`
(`objdump -d`, both files), so run 7 differs from run 5 by the handle table and the context fixes alone.
Install: `tools/deploy_box.py install --log-level 2` (`deploy/`), safe-reboot, back in 171 s, boot 198 good.
The previous display DLL is kept on the box as `C:\vcr\htab\vcrdd_f8364ee6.dll`.

### Run 7 (16:14, the fixed driver)

`css_bots.py --name css_run7_dust2_800_fix --w 800 --h 600 --hz 120 --load 180 --shots 8 --gap 12`, plus
`+sv_lan 1` and one click on the MOTD's OK button (`--ok`):

- **Everything draws its texture**: the MOTD's text and button (`css_run7_dust2_800_fix_motd.png`), the
  tunnel's brick and the CT model (`_00.png`), CT spawn's walls, crates, sand and sky, both models with their
  weapons, the radar and the HUD (`_05.png`). Luma 0-255 in every frame (run 5: never below 76).
- **The table** (`ring_run7.txt`): `grew to 8192 slots (2049 live)`, `grew to 16384 slots (4097 live)`, no
  `table full`, and at exit `local gone: 14 names forgotten, 0 left, peak 6116, 4096 slots` - the pool given
  back. The whole session wrote 465 ring entries (run 5's warnings filled 16,384 in 35 s).
- **Four textures are still refused** (handles 5466-5490, 532 refusals, 32 logged): DXT5, 128x8, mipmapped -
  a 16:1 aspect, where the VSA-100's texture unit stops at 8:1. The HAL reports `MaxTextureAspectRatio = 8`;
  Source creates them anyway. Nothing missing is visible in the frames; what they are is not known.
- Clean exit through the console; the desktop back at 1280x1024x32 @ 85; no dialog.

**Speed: the same as run 5, now with textures.** The driver's `prof` windows (256 frames each):

| | frame | inside the HAL | FIFO room | triangles / frame | HAL per triangle | status reads / frame |
|---|---|---|---|---|---|---|
| run 5 (old table) | 235.5 ms (4.25 fps) | 85.7 ms | 10.2 ms | 14,006 | 6.12 us | 42,597 |
| run 7, window 2 | 297.8 ms (3.36 fps) | 119.2 ms | 22.5 ms | 19,344 | 6.16 us | 79,960 |
| run 7, window 3 | 217.1 ms (4.61 fps) | 81.3 ms | 13.5 ms | 12,910 | 6.29 us | 51,970 |

(Window 1 includes the load and the MOTD.) The old table's scans and rebuilds were not a measurable part of the
HAL's time: it costs about 6.2 us per triangle either way, which is the register traffic of an uncached
write per vertex word into chip 0's FIFO. That is what the HAL's own command FIFO (G47, `Diag\D3DCmdFifo`,
built and default off, never run on silicon) is for, and this scene is its A/B. The other ~135 ms of a frame
is outside the HAL: Source and the Direct3D 9 runtime transforming every vertex on the Athlon XP.

## What Source chose (`HKCU\Software\Valve\Source\cstrike\Settings`, after run 1)

- `DXLevel_V1 = 60`, read with `VendorID 4634` (0x121A) and `DeviceID 9`.
- The lowest memory band, which RAM decides: `mat_picmip 2` and `r_rootlod 1`.
- `mat_forcehardwaresync 1`, `mat_vsync 0`, `mat_hdr_level 0`, `mat_bumpmap 0`, `mat_specular 1`.
- `r_shadowrendertotexture 0`, `r_waterforceexpensive 0`.
- The file is `css_run1_bat/reg_cstrike_Settings.json`. Values whose names look like key material were not read.

The DX6 path loads with the expected material errors: `LightmappedGeneric_dx8`, `ShatteredGlass`,
`ColorCorrection` and `Occlusion` are shaders a dxlevel-60 run does not have.

## Where a frame goes (the driver's own profile)

The numbers come from the flight recorder's per-256-frame `prof` entries
(`ring_runs2to4.txt` → `ring_profile_vst.txt`). They cover the stress test's 1,792 frames only:

| | 1280x960 | 640x480 |
|---|---|---|
| frame | 67.9 ms | 34.6 ms |
| inside the HAL's D3D calls | 28.3 ms (FIFO-room waits 8.2) | 8.0 ms (room 1.1) |
| in flips | 16.1 ms | 3.4 ms |
| **outside the HAL** (Source + the D3D9 runtime's software T&L) | **23.4 ms** | **23.2 ms** |

- **At 1280x960 the chip is the limit.** The CPU does about 43 ms of work and waits about 24 ms (room
  plus flip). The HAL-side time scales 3.9x for 4x the pixels: this is single-chip fill.
- **At 640x480 the CPU is the limit.** The 23 ms outside the HAL does not change with resolution. It is the
  ceiling on this box (about 43 fps) whatever the driver does. Hardware T&L is absent, so the runtime
  transforms every vertex on the Athlon XP.
- **800x600 gives 1.56x 640x480's pixels for 12 % fewer fps**, so it is the sensible resolution on this box.

The menu alone runs at 32.7-34.7 fps at 1280x960. About 55 % of each menu frame is spent waiting for FIFO room
behind full-screen blended layers (run 1's ring).

## Driver notes (for the D3D plan)

- **`SETRENDERTARGET (not drawn) refused: the Z buffer (pitch) does not fit a 32 bpp target`**: 5 times at
  startup. Source sets its render-target textures with the main 1280x960 Z buffer (pitch 5120). Nothing
  visible was missing at dxlevel 60. A higher dxlevel would need G17/G36 (render-target textures with their
  own depth).
- `context 1 residue: rm be05fe fbz 302f1 stencil 0/0 clip1 400/300 [found: clip1 render]`: once, at the
  first context.
- No ContextCreate refusal, no engine give-up, no freeze in about 40 minutes of D3D play over six launches.
- **Levers, by size:**
  - SLI for Direct3D (G51, XL) attacks the 1280x960 fill limit.
  - 2 px/clock for single-textured draws (G50).
  - The command FIFO (G47, built 2026-12-22, never run on silicon). It removes room waits and PIO stalls
    but not the 23 ms CPU floor.
  - More RAM (offered by the operator) moves dxsupport's memory band (picmip 1) and the loads.

## The gate and the library

- `.124` received the title through its TEST override (`scripts/gamegate/overrides.txt`). The rules refuse
  it on RAM (255 MB, needs 512) and one GPU level.
- **The test says it runs, so the override stays.** Its reason now carries these numbers.
- `requires.json` is unchanged; it is right for the rest of the fleet.
