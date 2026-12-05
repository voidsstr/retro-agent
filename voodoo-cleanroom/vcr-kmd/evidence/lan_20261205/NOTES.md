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
  CS 1.6 today is lower than that even with vsync off; not yet explained.
- `--env K=V` is new in lan_check.py: it puts `set K=V` into that run's launcher batch
  only and records it as `extra_env` in the row. The box's settings are not touched.

## Shots

- Q3, Q2, CS 1.6, UT99 and GLQuake render (`20261204_234703/`). GLQuake's frames look
  dark because hardware gamma is not in a screenshot.
- RA2 reaches its main menu.
- Turok 2 stopped at its windowed launcher. It was never tested in-game.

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
