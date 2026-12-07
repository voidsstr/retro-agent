# System Shock 2 on `.124`: where the Direct3D frame goes (2026-12-07)

**Lane:** clean-room (vcr-kmd). **Switches:** `Diag\D3DFeat=3` (bit 0 tiled render targets, bit 1
the new profile counters), `D3DSafe=0x13`, `LogLevel=2`. **Box:** Athlon XP 2400+ (2.0 GHz), Voodoo 5
6000, one chip for Direct3D, CRT 1024x768 @100 Hz with vsync. **Scene:** the standard arm
(`tools/arm.sh`: New Game, Start, 60 s of the opening tram ride at 1024x768x16).

## Why

SS2's game thread spent **77 % of its time in kernel mode, i.e. inside this driver, and 17 % in the
game itself** (wmic `Win32_Thread` over 20 s in a level; 16.1 h kernel against 3.3 h user over the
20 h the title had been left open). Nothing said which part of the driver.

## What was built

- **`Diag\D3DFeat` bit 1, frame profile counters** (`include/vcr_prof.h`): rdtsc around the PCI FIFO
  room waits (`VcrDdRoom`), the engine idle waits (`VcrDd2dSync`), the tiled shadows' copies, Lock,
  Flip and the D3D calls. Reported every 256 accepted flips as 513 what 28-32. Log-only.
- **The log gate (d3d-plan G52 part A):** the miniport hands its boot-time `LogLevel` to the DLL
  (`vcr_info.log_send`), and `VcrDd` drops an event above it before formatting or the IOCTL.
  `Diag\LogGate=0` restores the old behaviour.
- `tools/prof.py` turns a ring dump into per-frame milliseconds.

## Results

| build | frames | fps (all) | steady ms/frame | D3D calls | FIFO waits | copies (2/frame) | Locks | outside the driver |
|---|---|---|---|---|---|---|---|---|
| P1: profile only (vcrdd e7d984a9) | 2061 | 31.94 | 30.2 | 21.9 ms | 3.7 ms, 3,900 status reads | 3.7 ms | 1.9 ms (3/frame) | 6.4 ms |
| P2: + log gate | 2085 | 32.34 | 29.8 | 21.5 ms | 3.4 ms | 3.7 ms | 1.9 ms | 6.4 ms |

`ring_P1_prof.tsv`, `ring_P2_loggate.tsv`; `arm_P1_prof.log`, `arm_P2_loggate.log` hold the
per-window tables. The last window of each run includes the ESC menu.

**The log gate** dropped ~210 events a frame (53,600-54,000 per 256 frames) that used to be formatted
and IOCTL'd only for the miniport to discard them. That is worth ~0.4 ms a frame (+1.3 %).

## What the split says

- **The frame is mostly the programmed-I/O transport, not the chip's fill.** Of the 21.5 ms inside
  the D3D calls, only ~3.4 ms is spent spinning for FIFO room and ~1.85 ms is one shadow copy. The
  remaining ~16 ms is the CPU pushing ~43,000 single uncached register writes a frame (up to 15 per
  vertex, colour as four floats) over the bus to chip 0, about 0.37 us each.
- **Caveat:** the chip retries PCI writes once fewer than 10 FIFO entries are free (`pciInit0`
  low-water mark, d3d-plan G48 §2.1), and `VcrDdRoom` only guarantees the vertex's own entries. Part
  of the ~16 ms can therefore be the CPU stalled on retried writes while the chip is busy. G48's
  credit with the low-water reserve moves every such wait into the measured spin.
- **The two tiled shadow copies cost 3.7 ms a frame**, almost all of it the idle waits around them.
- **The game and the D3D runtime need ~6.4 ms a frame**: the 2 GHz CPU is not what limits SS2.

## Next

The vertex diet (G48 credit + G58 packed colour) cuts writes per two-stage triangle from 45 to 33
and status reads roughly in half. Then strips and fans (G49), the command FIFO (G47), copy-free
flips and 4-chip SLI. The research behind this order is summarised in
`docs/v56k-benchmark-plan.md` (resume point 2026-12-07).
