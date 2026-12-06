# Tiled render targets through private shadows on `.124`: System Shock 2 +50 %, d3dprobe all green (2026-12-06)

**Lane:** clean-room (vcr-kmd). **Switch:** `Diag\D3DFeat` bit 0 (`VCR_D3DFEAT_TILEDRT`, off unless
armed; `.124` runs `D3DFeat=1`). **Code:** branch `worktree-d3d-tiledrt`:
- `include/vcr_tiledrt.h`: which copy each use needs;
- `display/vcrdd_trt.c`: the shadow table and the copies;
- hooks in `vcrdd_d3d.c` (target, per-call draw use) and `vcrdd_ddraw.c` (Flip / Lock / Blt / destroy);
- `VcrDd2dCopyTiled` in `vcrdd_2d.c`;
- the miniport reads `D3DFeat`.

**What it does.** The 3D engine draws a flip-chain buffer, and the Z beside it, into a private
TILED shadow: 4 KB aligned, from DirectDraw's own heap. One 2D copy brings the surface's
linear block current before the video processor (a Flip), the CPU (a Lock) or the 2D engine
(a Blt) looks at it. The 2D engine reads a tiled source with `SSTG_IS_TILED` and the stride in
tiles. One copy also brings the shadow current again after a CPU or 2D write. The scan-out,
the desktop, Lock and Blt are unchanged. The tiled buffer lab
(`../tiledlab/`) showed tiled colour + Z fill 2.2x faster on one VSA-100.

| run | build | `D3DFeat` | result |
|---|---|---|---|
| SS2 `TA_off` | vcrdd cff74175 | 0 | 1274 frames, ~21.2 fps; flip wait 1270 times |
| SS2 `TB_on` | vcrdd cff74175 | 1 | **2023 frames / 63.34 s = 31.93 fps**; 3 shadows, 2022 resolves, 2022 unresolves, 0 failed; no flip waits |
| d3dprobe `render --full 640x480x16` | cff74175 | 1 | 40/40; 3 shadows, 15 resolves |
| d3dprobe `render --full 1024x768x32` | cff74175 | 1 | 40/40 |
| d3dprobe `render` (windowed) | cff74175 | 1 | **2/42**: only the Z had a shadow (the colour buffer, not a flip chain, stayed linear) |
| d3dprobe windowed / 640x480x16 / 1024x768x32 | **a7b6c907** (the Z only beside a tiled colour buffer) | 1 | **42/42, 40/40, 40/40** |
| SS2 `TC_on` | a7b6c907 | 1 | 2043 frames in ~58-60 s (~34-35 fps; the ring wrapped at LogLevel 3, so the span is the script's); 2042 resolves / unresolves, 0 failed |

**+50 % in SS2** against the same driver unarmed, and +67 % against yesterday's 19.16. The frame
is correct. All six in-game captures of `TB_on` are whole frames (luma 23.7 each): the linear
blocks are only ever written by a whole-frame copy. Without shadows, half the captures caught
the back buffer half drawn. **The flip wait no longer fires**, because drawing never touches
memory the screen may show. The copies were exactly the host test's prediction for SS2's
frame (3D, ~3 HUD Locks, flip): one resolve and one unresolve a frame.

**What the windowed failure taught:** the VSA-100 did not draw a tiled Z beside a LINEAR colour
buffer; Glide never mixes the two either. The Z is now tiled only with a tiled colour buffer.
A Z that has a shadow but is drawn linear is treated as a 2D write (`trt_check`).

Not yet covered: other D3D titles with the feature on (Jedi Knight, UT2003/2004, Halo, Max
Payne), alt-tab and mode changes mid-game, and 4-chip SLI (G51 S2), which needs the packed
per-chip layout.
