# LAN-priority titles on .124, 2026-12-04/05 (clean-room lane: vcr-kmd + h5 Glide 07c96fd9 + ICD 0.1.84)

Box: V5 6000, 4-chip analog SLI. CPU back at **2004 MHz** (it had dropped to 1503 MHz
after a BIOS reset; the user restored it). Desktop 1024x768x32@100, so FLEETRES hands
every title 1024x768. Vsync is ON machine-wide (`FX_GLIDE_SWAPINTERVAL=1`, the user's
choice since 2026-10-03).

## Timedemos (lan_check.py, 1024x768)

| title | vsync on (box default) | triple-buffered, vsync on (`FX_GLIDE_ALLOC_COLOR=3`) | vsync off for the run (`--env FX_GLIDE_SWAPINTERVAL=0`) |
|---|---|---|---|
| Quake III (four.dm_68) | 67.0 | 67.2 | **93.3** |
| Quake II (demo1) | 99.6 | 99.4 | **155.0** |
| CS 1.6 (cs16_bench.dem) | 49.0 | 35.3 | **60.5** |

- With vsync on at 100 Hz, double buffering quantises: CS 1.6's 49.0 is 100/2, and
  Quake II is pinned at the refresh. The vsync-off column is what the stack can do.
- **Triple buffering is no gain** (Q3 and Q2 unchanged, CS 1.6 worse). The setting was
  put back to `-1` and read back.
- September baseline at 1280x960x32 (vsync off then): Q3 84.7, Q2 138.5, CS 93.1.
- **CS 1.6 varies a lot from run to run on this box** (255 MB RAM; hl.exe alone uses
  ~169 MB, so it pages). Best of 3 (`cs16_best3/`): vsync on 63.0 / 73.4 / **77.0**;
  vsync off 50.1 / 83.4 / **88.5**. The 49.0 and 60.5 above are single runs, not a
  regression. The best vsync-off run is within 5% of September's 93.1.
- `--env K=V` is new in lan_check.py: it puts `set K=V` into that run's launcher batch
  only and records it as `extra_env` in the row. The box's settings are not touched.

## Shots

- Q3, Q2, CS 1.6, UT99 and GLQuake render (`20261204_234703/`). GLQuake's frames look
  dark because hardware gamma is not in a screenshot.
- RA2 reaches its main menu.
- Turok 2: see the Turok 2 section below.

## Jedi Knight DF2 "plays in a weird window" (evidence ../jk_1205/)

There were two causes, both in the staged tree's registry. The driver is not at fault.

1. `viewSize` was 5, the game's default. That gives a shrunken, bordered 3D view with the
   HUD in the corners. The slider's maximum, saved by a clean Quit, is `0A 00 00 00`.
2. `displayMode` is an INDEX into the game's own mode list. On .124 it was 41, which is
   1280x1024x16: a 5:4 mode on a 4:3 CRT.

JKMODE.EXE (provisioning/patches/jk-helper) ran on Windows for the first time here.

- Its list matches the game's: index 41 is 1280x1024x16.
- It wrote 36 (1024x768x16) and read the value back.
- The game then ran a level fullscreen at **1024x768x16@100**.

The agent's GDI screenshot of the in-game D3D frame is black, because our driver
page-flips. So the picture itself has not been seen.

The game ignores ALT+F4. Ending it with PROCKILL restores the desktop, but the game
saves its settings only through Quit -> Yes.

## Multiplayer soak, 60 s each against the host's servers (`soak/20261205_001702/`)

| title | verdict | note |
|---|---|---|
| RtCW MP | **renders, joined** (harness said FAIL) | played mp_base with Omni-Bot bots and wrote four shots; `rtcw/rtcw_soak.jpg` is one of them. The server runs `fs_game omnibot`, so the client writes to `omnibot\screenshots` while the harness looked in `main\`. Fixed in lan_check (`serve_mod`), with a test. |
| Soldier of Fortune | FAIL: "Please insert the SOF CD" | Not the driver. .124 has three disc drives: D: (Generic DVD-ROM SCSI) holds **SYSTEMSHOCK2** from the SS2 work, E: (WinCDEmu) holds SOF, F: holds JEDIACAD_1. SoF's CD token reads MCI cdaudio, whose default device is the first CD drive. Likely cause, **unproven**: the SS2 disc on D: was left mounted on purpose. |
| SoF II MP | PASS | |
| Jedi Academy MP | PASS | |
| Deathmatch Classic | PASS | |
| TFC | PASS | |

## Turok 2 (`turok2/`)

The launcher (T2-Glide3 v1.0) renders cleanly. START GAME opens Glide in 4-chip SLI.

- **The Glide renderer ignores the staged resolution.** `config.ned`'s `VideoD3D`
  rows (1024x768, 32-bit) apply only to `Video_D3D.dll`. `Video_3DFx.dll` reads a
  `[glide]` section in `turok2.ini` (`Resolution`, `Refresh`, `Width`, `Height`,
  `WaitForVRetrace`...), and the staged ini has none. Without it the game opens at the
  built-in default `0x7` = GR_RESOLUTION_640x480. The ring shows the result:
  `mode 73: 640x480x16@60` (`ring_t2.txt`).
- With `[glide] Resolution=0xc Refresh=0x6 Width=1024 Height=768` added by hand on .124
  only, the game set **1024x768@100** (`ring_t2_glide1024.txt`, mode 52). It exited
  cleanly to 1024x768x32@100, and the ini kept the section.
- The frame itself has not been seen. GDI capture of a Glide-owned framebuffer reads
  noise (`t2_30s.png`: the launcher's window over garbage). That is a capture limit,
  not corruption.
- **Not in the library yet.** The values need to be per box: a resolution and refresh
  the monitor supports, which FLEETRES knows. So it belongs in the Turok 2 launcher
  (stage-fleetres.py), not in a staged constant. The next GAMESYNC of .124 puts the
  library's ini back.

## Jedi Knight / MotS: staged and published 2026-12-05

- On master: dfc627bf and its parents. Published with `stage-fleetres.py` (14 files,
  each read back). `--check` gives 317 current, and the validator passes.
- **The staged launcher on .124:** the registry was reset to the broken state
  (displayMode 41, viewSize 5), then the published files were copied in and
  install.reg merged, giving viewSize 0A. `Play Jedi Knight.bat` ran JKMODE
  (`../jk_1205/JKMODE_staged_launcher.LOG`: displayMode=36), and the game ran
  **1024x768x16@100** in a 1024x768 window rect.
- **.186 (PENTIUM-D-PC, Win7):** the fix loop was run. Purge (checked with `if exist`),
  then GAMESYNC RESET+START: done, 54/118 (64 gated), failed_files 0,
  gameres_verify_wrong 0. Both shortcuts are back, and the tree has JKMODE + the new
  launcher + viewSize 0A. JKMODE correctly **REFUSED**: the box's GTX 1650 is in
  **Code 43** (VIDEODIAG), so DirectDraw offers no 3D device, only Ramp/RGB emulation
  (`../jk_1205/JKMODE_186.LOG`). The game falls back to software 640x480x8. That box's
  NVIDIA driver is broken. It is not the staging.
- .243 (Win98) has JK gated by an operator override, and the new launcher is
  `min_os win2k` anyway.

## 4 chips on, FSAA off: checked 2026-12-05 (`3dfxctl_report_1205.txt`)

The user asked for all four chips enabled and FSAA off. **That is already how the box is set,
so nothing was changed.**

- `3dfxctl /report`: Voodoo5 6000, **4 chips (Glide told 4)**, 64 MB per chip.
  `SSTH3_SLI_AA_CONFIGURATION` = **5** (4-chip SLI, no AA) in
  `Services\3dfxvs\Device0\glide`, the only key our Glide reads.
  `Diag\SliAA` = 0, so the kernel refuses any AA request. `overrides found: 0`: no HKCU/env
  override, and no staged launcher sets an SLI/AA value (case-insensitive grep of the library's
  `.bat` files).
- `sli_chips 0` at the desktop is expected. SLI is enabled when Glide opens and torn down when
  it closes.
- In-game proof from the rings: every `SLI_AA_REQUEST` enable logged this session reads
  **`4 chips, analog 1, sample 0`** (Turok 2, the Q3/Q2/CS runs). sample 0 = no AA.
  - The disable lines print garbage for analog/bpp (`analog 543515497`). The log formatter
    reuses stale arguments on a disable. That is cosmetic, not a mode.
- Not covered: Direct3D titles render on the D3D HAL, which is single-chip by design in
  vcr-kmd. SLI applies to Glide and to OpenGL through our ICD.

## Quake III, System Shock 2, Jedi Knight: screenshots and frame rates (2026-12-05 afternoon)

Same stack as above (vcr-kmd vcrmp fda1b8c9 / vcrdd 95678704, h5 Glide 07c96fd9, ICD 0.1.84),
4-chip SLI cfg 5, AA off, vsync on.

### Quake III: colours are right on the monitor output (`q3_recheck/`)

> **CORRECTION 2026-12-14 - this section's verdict is WITHDRAWN.** Neither capture below can see
> a colour fault: the engine shot reads the rendered frame, and `fbshot --probe` decodes the
> scanned-out MEMORY raw - at 15-32 bpp it never read or applied the colour table (CLUT) the DAC
> uses, and `--probe` reads no CLUT at all. "As sent to the monitor" was wrong, and so was the
> "fixed" told to the user that day. The fault was never root-caused; the user reported it again
> on 12-11 ("the splash screen's colors are all mixed up"). The ring of these very runs shows
> every 1024x768 Quake III session over a 1024x768x8 PDEV (Glide's same-mode hack), the setup of
> the most likely cause: `../colours_1214/README.md`.
- `lan_check` shot + timedemo: PASS, **67.1 fps** at 1024x768 fullscreen (vsync on; 93.3 off,
  above). Engine shots `20261205_135523/q3/`.
- An engine screenshot is read back from the frame the engine drew, so a colour fault in the
  SCANOUT (gamma/CLUT) would not show in it. So the scanned-out frame was read too:
  `vcrctl fbshot --probe` (vcrprobe.sys, no escape, no GDI; `start /high`) during a looping
  `demo four`. **`q3_scanout_1.png` is Quake III's scanned-out memory, decoded raw (NOT what the
  monitor got - see the correction above): normal colours, not a negative.** `q3_scanout_2.png` is the desktop: `start /high` opened a console that took the
  focus and ioquake3 minimised (use `start /min` next time). The game then ran its scripted `quit`
  and the desktop came back at 1024x768x32@100.
- The inverted colours the user saw at the start were not reproduced on this stack, in the
  engine's frame or at the scanout.

### System Shock 2 straight after Quake III (`ss2/`)
- Staged launcher, new game, 64.9 s in the opening tram ride. GDI frames
  `afterq3_04_ingame_*.png` match the clean reference (`../ss2_1204/compare/`, left panel). The
  G03 "lightmaps only" state that Quake II leaves did not occur after Quake III.
- **21.81 fps** at 1024x768x16@100 (`ring_afterq3.tsv`: 1416 flips, 1,496,882 triangles). As
  measured on 12-04, the frame time is GPU fill on one chip through the HAL's linear buffers
  (`../ss2_1204/INDEX.md` §2).

### Jedi Knight (`jk/`)
- Staged launcher, then the player OK, Single Player, New Game, skip the cutscene: the level runs
  **fullscreen 1024x768x16@100**, the 3D view at full size.
- The game's own F12 (`JSHOT%03d.BMP`; SCREENSHOT is control function 40, bound to DIK 88 =
  F12) writes the frame it rendered: `jk_ingame_000.png`, `_001`, `_sbb0`. GDI also caught one
  (`jk_09_gdi.png`).
- **Textures were point-sampled** in every frame, and every combine in the ring logged
  textureMode `..09` (no MIN/MAG filter bit). Cause: **our HAL read only texture STAGE states**,
  and a DirectX 5 game sets its filter with `D3DRENDERSTATE_TEXTUREMAG/MIN`. Fixed on branch
  `worktree-d3dlegacy` (`include/vcr_legacyrs.h`, set_rs). Not yet on silicon.
- `bSysBackbuffer` A/B, same scene: 1 = 1392 flips / 62.4 s = **22.3 fps**
  (`ring_jk_sysbb1.tsv`, including two F12 saves); 0 = 1230 / 53.7 s = **22.9 fps**
  (`ring_jk_sysbb0.tsv`). No difference. `bSysBackbuffer` is left at 0. About 280 triangles a
  frame, so Jedi Knight is fill-bound like SS2.

## Driver d3dsafe + DX5 filter fix on .124 (2026-12-05 evening, `d3dsafe/`)

Installed with `deploy_box.py install` (DRVUPDATE, then safe-reboot; activation checked). The new
build is vcrmp **a89cd341** and vcrdd **e8fb8d88**: the G01 stale command FIFO guard, the G03
Direct3D baseline, and the DX5 legacy texture states. The md5s were read back from system32. The
previous driver is kept on the box in `C:\vcr\prev_95678704`, and AmigaMerlin is in `C:\vcr\am31`.
`Diag\D3DSafe`=3. The boot ring says `armed: Diag\D3DSafe 3 (stale command FIFO guard ON, D3D
baseline ON)`. Boot 77 was good: 4 chips, 1024x768x32@100. LogLevel was put back to 2 after the
deploy tool set it to 3.

- **Quake II** timedemo: **99.6 fps**, unchanged (`q2/`).
- **System Shock 2 straight after Quake II, no `reset-engine`:** full textures. This is the
  sequence that drew lightmaps only (G03) on the old driver.
  - `ss2/ss2_afterq2_vs_reference.png`: left is after Q2 on the new driver, right is the clean
    reference after Q3.
  - The ring shows 1418 flips and 1,497,830 triangles, the same as the 21.8 fps reference run
    (1416 / 1,496,882). Its start time is lost because the ring wrapped at LogLevel 3.
  - 5668 baselines were emitted, err/wrn 0.
- **Jedi Knight:** bilinear-filtered textures. Every combine logs textureMode `08241a0f`. The old
  driver logged `08241a09`, with no MIN/MAG filter bit.
  - `jk/jk_filter_before_after.png`: left is this morning's F12 frame, right is tonight's. Both are
    the same crop, scaled 2x nearest.
  - The game's F12 frames are `jk_ingame_bilinear_00*.png`.
  - **22.1 fps** (2452 flips / 110.9 s, `ring_jk_bilinear.tsv`), the same as point-sampled
    (22.3-22.9). Filtering costs nothing; the frame time is fill on one chip.
