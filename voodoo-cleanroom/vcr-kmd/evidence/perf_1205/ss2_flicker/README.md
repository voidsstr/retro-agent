# System Shock 2 flicker on `.124`: Direct3D drew into the buffer still on screen (2026-12-05/06)

User report, 2026-12-05: *"system shock 2 which is running on the voodoo 5 6000 computer - it
renders slow and polygons are flickering - fix all of that"*. All rows are **vcr-kmd** (clean-room
lane): our miniport + display DLL with its DX7 D3D HAL, on the Voodoo 5 6000, one chip for D3D.
SS2 is the staged retail tree at 1024x768x16. The CRT runs at 100 Hz.

## Cause

`Dd_Flip` (`display/vcrdd_ddraw.c`) returns once the new start address is written; the chip
shows the new front at the **next** retrace. Until then the old front (`pd->flip_from`) is
still on the screen, and it is exactly the buffer a double-buffered DX6 game draws its next
frame into. `Dd_Lock` and `Dd_Blt` already answered "still drawing" for it. `DrawPrimitives2`
and `Clear2` drew straight in.

SS2 starts each frame with the station walls and draws the tram car and the signs after them.
So for up to one refresh per frame the screen showed the walls painted over the car.
`live_2/b01.png` (03:05) is such a frame.

| evidence | what it shows |
|---|---|
| `ring_before_fix.tsv`, the user's 11.6 h session (old vcrdd e8fb8d88) | `flips 948844: retrace 3512, deadline 945331`. Nothing ever waited for a flip before drawing. 4,744,220 DP2 (5/frame), ~1057 triangles/frame, 0 clears |
| `ring_A2_wait_off.tsv`, new vcrdd 566b0a02, `D3DSafe=3` (wait OFF) | 21.72 fps (1296 frames / 59.67 s in game); `flips 1296: retrace 5, deadline 1290` |
| `ring_B_wait_on.tsv`, same DLL, `D3DSafe=0x13` (wait ON) | 19.16 fps (1154 / 60.20 s); `flips 1154: retrace 1111, deadline 43`; **`3D waits for a flip 1151`**, longest 9911 us, total 6.92 s, capped 0 |

**1151 of 1154 frames** found their first draw aimed at the buffer still being scanned out.
Without the wait, each of them drew over the visible image. That is the flicker.

## Fix

Diag `D3DSafe` **bit 4** = `VCR_D3DSAFE_FLIPWAIT` (vcr-kmd commit 5ec3c20c, off unless armed;
`.124` is armed, `D3DSafe=0x13`). `flip_check()` runs once per DP2/Clear2 call and target,
before the first 3D write. It waits on `flip_done()` (the retrace that latches the flip, or the
deadline) under a 100 ms cap. The rule is in `include/vcr_flip.h`, and the tests are listed in
`tests/README.md`.

**The cost is real:** -11.8 % fps here (21.72 → 19.16), the price of correct double buffering
with vsync. While the flip is pending, the CPU and the chip (drained by the flip) both idle, on
average 6.0 ms a frame. Getting it back needs work that overlaps CPU and GPU: the command FIFO
(G47) and the vendor's `swapbufferCMD` flips. SS2's slowness itself is fill on one chip
(`../../ss2_1204/INDEX.md` §2): tiled targets (the tiled lab) and four-chip SLI are the routes.

## Screenshots cannot show this flicker

`SCREENSHOT` reads GDI's primary memory, which is one buffer of the flip chain. It is the back
buffer on every other frame, so both arms' captures alternate complete and half-drawn frames
(`montage_A2_vs_B_run.png`: luma 23.7 complete, 30.1 / 35.7 partial). The counters are the
measurement; the user's eyes are the confirmation.

## Files

- `arm_*.log`: each arm's log, from `tools/arm.sh <tag> 60` (launch through the staged
  launcher, New Game, Start, 60 s of the tram ride, 6 shots, ESC, Quit to Main Menu, Quit, the
  ring).
- `ring_*.tsv`: the rings.
- `tools/fpsring.py`: in-game fps from the triangles at 1057 per frame.
- `box_config/`: SS2's `cam.cfg` / `shock.cfg` and the Diag values as found.
- `deploy/`: the install of 566b0a02.
- `q_*`: the user's session closed through SS2's own menu before the deploy.
- Arm `A_wait_off` (the first, at `LogLevel=3`) wrapped the ring. `deploy_box.py` resets
  LogLevel to 3, and SS2 floods DEBUG. It is kept only as a log; `A2` is the clean arm.
- Both arms ran with DAEMON Tools' `daemon.exe` running, as it does at every boot here.

## What tiled render targets would give SS2: the tiled buffer lab in the game itself (2026-12-06)

These are LAB numbers. Master c61ae05c carries the lab (vcrdd 27ffa4bc), with `D3DSafe=0x13` (the
flip wait on) and `vcrctl lab set 3`: colour and Z tiled, armed at the desktop. The run is the
same `tools/arm.sh` sequence (`arm_L3_lab_tiled.log`, `ring_L3_lab_tiled.tsv`,
`lab_after_L3.json`). The picture scans out scrambled; the frame rate is real.

| arm | buffers | frames | fps |
|---|---|---|---|
| B (above) | linear | 1154 | 19.16 |
| **L3** | **colour + Z tiled** | **2040** | **~33.9** |

The L3 ring wrapped (`deploy_box.py` resets LogLevel to 3), so its in-game span comes from the
script's own timestamps. Start-to-ESC was 71 s, as in A2 and B, whose in-game spans measured
59.7 / 60.2 s. Frames = 2,156,366 triangles / 1057 = 2040, which equals its 2040 flips.
**+77 %**, with the flip wait still paid (2036 waits, 7.5 s).

What the lab also counted: **6118 CPU Locks over the tiled buffers** (about 3 per frame), no 2D
Blt and no depth fill. SS2 writes into its chain surfaces with the CPU every frame (its HUD), so
any product design for tiled targets must hand a Lock the finished image.
