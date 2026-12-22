# sliband: the SLI band height on four chips (2026-12-21, `.124`, clean-room lane)

**Result: the default band is right, so nothing changes.** Our h5 Glide picks 32-line bands
(log2 5) at 768 lines or more and 16-line bands below that (`glide3/src/gsst.c`, "Automagic SLI
band height"). Against those defaults, 16 lines (4) is the same speed, and 8 lines (3) is
1.1-1.8 % slower in Quake III 32-bit, while RtCW 16-bit gains 0.7 %, inside its noise. This is
research item R2 (b) in `voodoo-cleanroom/docs/research/v5-1219/02-speed-aa.md`, measured for
the first time.

## What was run

`run_round.sh`, cfg 5 (four chips, no AA), on its own clean boot inside the queue
(`queue_main_1221b.sh`). The stack was our ICD 0.1.100 (`aa5b20e2`, game-local) over
system32's 094g (`d2c099dc`). `FX_GLIDE_SLI_BAND_HEIGHT` (log2, clamped 1..5) was set in the
game's own environment; `hwcGetenv` reads that before the Glide keys. vcr-kmd programs whatever
band height the open asks for (`vcrmp_sli.c`). The arms ran 5 4 3 3 4 5 after a warm-up run.
`box_state_before.txt` and `box_state_after.txt` both read as found.

## Results (fps)

| cell | 5 (32 lines, the default here) | 4 (16 lines) | 3 (8 lines) |
|---|---|---|---|
| Quake III 1024x768x32 | 121.8 / 121.4 | 122.4 / 121.9 | 120.2 / 120.4 |
| Quake III 1280x1024x32 | 79.7 / 79.8 | 79.7 / 79.6 | 78.3 / 78.3 |
| RtCW 1024x768x16 | 101.3 / 101.2 | 101.2 / 101.2 | 102.1 / 101.9 |

Warm-ups: 122.0, 79.9, 96.8.

Smaller bands spread each frame more evenly across the four chips. Larger bands keep more of
a triangle's texels on one chip. On this board the second effect wins in Quake III at 32-bit.
The RtCW 16-bit gain at 8 lines is about 0.8 fps, too small to change a default on its own,
and it would cost Quake III more.

## The picture

`trishot` froze one Quake III frame per arm (frame 300, 32-bit) through `vcrctl fbshot`, and
`framecmp` compared them (`framecmp.txt`, `shots/`). A band height moves no pixel, only which
chip draws it.
- Arm 4 against arm 5: 0 pixels differ in 742 compared rows.
- Arm 3 against arm 5: 136 pixels differ in 3 of 743 rows (0, 392 and 397).

Rows a flip may have raced were left out of both comparisons. Arm 3 is not adopted, so those
three rows were not pursued.
