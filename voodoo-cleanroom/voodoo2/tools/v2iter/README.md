# v2iter: the iterated-colour and FPU black-box test for a Voodoo 2 Glide

`V2ITER.EXE` draws one fixed scene with FRACTIONAL vertex colours through any
`glide2x.dll` or `glide3x.dll` on a Voodoo 2. It reads every frame back with
`grLfbReadRegion` and logs the x87 FPU control and status words around every
Glide call that might touch them. It was written on 2026-12-22 to settle why
Quake II's vertex-lit models and particles came out one 565 step darker in red
and green on our Glide 2 than on 3dfx's 3.02.02. The answer and the evidence
are in [`../../results/iter1222/`](../../results/iter1222/README.md).

It is ours (MIT) and uses no 3dfx code or header, like its sibling
[`../v2dither`](../v2dither/README.md):
- the entry points are found with `GetProcAddress` by their stdcall-decorated
  names (`_grFoo@N`);
- the constants are the documented Glide API values, written out in `v2iter.c`;
- 3dfx's DLLs are only loaded and called, never disassembled.

## What it does

`V2ITER <2|3> <tag>`

1. Logs the control word Windows started it with, then sets `0x027F` (what an
   MSVC program starts with: 53-bit precision, round to nearest, all
   exceptions masked).
2. Builds the whole scene ONCE, before any DLL is loaded, so every DLL and
   every frame is handed bit-identical floats. Four colour modes are made from
   the same vertices:
   - `exact`: the fractional colours as computed;
   - `model`: R, G and A with the fraction dropped by the "+2^15, keep bits
     8-15" float trick and B rounded by "+2^23, keep bits 0-7" (what a
     packed-colour triangle setup does);
   - `round`: every channel to the nearest whole number;
   - `floor`: every channel down.

   A whole number reaches the chip unchanged through any Glide, so a DLL's
   `exact` frame against its own `model`/`round`/`floor` frames says what it
   does with a fraction.
3. Loads the DLL, logs its path and size, and logs `fnstcw`/`fnstsw` after
   `LoadLibrary`, `grGlideInit`, `grSstQueryHardware` (Glide 2),
   `grSstSelect`, `grSstWinOpen`, the state calls, the texture download, the
   first `grDrawTriangle`, the first `grBufferSwap`, `grSstWinClose` and
   `grGlideShutdown`, and before, after drawing and after reading every frame.
4. Draws 21 frames at 640x480 (15 until v2iter 3, 2026-12-23). Each frame
   resets the clip window, clears to black, sets its dither mode and the x87
   control word, draws, waits for the chip and reads the back buffer. Frames
   0-14 draw scene A (triangles); frames 15-20 draw scene B (points and
   lines, below). Scene B is built after scene A from the same random
   sequence, so frames 0-14 are v2iter 2's, pixel for pixel: the log's
   `scene A vertices=2520 ops=1160 fnv exact=9719755c` line is v2iter 2's
   whole-scene line.

| frame | control word | dither | colours |
|---|---|---|---|
| 0 | inherited (whatever the DLL left) | 4x4 | exact |
| 1 | 0x027F | 4x4 | exact |
| 2 | 0x027F | 2x2 | exact |
| 3 | 0x027F | off | exact |
| 4, 5, 6 | 0x027F | off | model, round, floor |
| 7 | 0x027F | 4x4 | model |
| 8, 9 | 0x007F (24-bit, nearest) | off, 4x4 | exact |
| 10, 11 | 0x0C7F (24-bit, chop) | off, 4x4 | exact |
| 12 | 0x037F (64-bit, nearest) | off | exact |
| 13 | 0x0E7F (53-bit, chop) | off | exact |
| 14 | 0x027F | off | exact (a repeat of frame 3) |
| 15 | 0x027F | off | exact, scene B |
| 16 | 0x027F | 4x4 | exact, scene B |
| 17, 18 | 0x027F | off | model, round, scene B |
| 19 | 0x0C7F (24-bit, chop) | off | exact, scene B |
| 20 | 0x027F | off | exact, scene B (a repeat of frame 15) |

The scene:

| rows | what |
|---|---|
| 0-127 | the comb: 32 rows of 640-px gradients whose start colours carry a different fraction per row and channel. With dither off, where each row steps to the next 565 value pins its start value to a fraction of a step. |
| 128-255 | 192 triangles in six shapes: long and thin both ways, tiny, medium, large, and unsnapped sub-pixel. Random fractional colours. Five shapes are snapped the way Glide programs do (+3*2^18). |
| 256-383 | five columns: textured modulate (colour = iterated x texture, as Quake II's alias models draw), the same with iterated alpha and `SRC_ALPHA`/`ONE_MINUS_SRC_ALPHA`, the same with `ONE`/`ONE`, untextured blended "particles", and a whole-number textured control |
| 384-447 | the alpha comb: white with an iterated alpha 64+f .. 96+f over black |
| 448-479 | flat values a hair either side of every R/B 565 step, out-of-range values (255.5, 255.999, 256, 300, -0.5, -10), a whole-number Gouraud control, and the 256 byte colours after a GL-style k/255*255 round trip |

Scene B, points (`grDrawPoint`) and lines (`grDrawLine`), which a Glide
sends through its own code, not the triangle setup. All untextured, iterated
colour:

| rows | what |
|---|---|
| 0-95 | 48 horizontal Gouraud lines at y = 2k + 0.5 with the comb's colours and fractions |
| 96-191 | 96 lines in every direction, a third of them 2-10 px long, random fractional colours, snapped |
| 192-287 | 3,840 points on a 4-px grid, random fractional colours |
| 288-319 | points in blocks a hair either side of the 565 steps (v - 0.5, -0.25, -0.001, +0.001, +0.25, +0.5; grey and green), and the out-of-range values 255.5, 255.999, 256, 300, -0.5, -10 in all three channels and in R, G and B alone |
| 320-351 | lines with the same out-of-range colours, flat and as gradients that run out of the range and back |
| 352-415 | lines with iterated fractional alpha over grey, `SRC_ALPHA`/`ONE_MINUS_SRC_ALPHA` |
| 416-479 | points with random fractional colour and alpha over grey, the same blend |

Output beside the exe: `<tag>.LOG`, and `<tag><nn>.RAW` per frame (a 32-byte
header `V2I1`, api, frame, control word, dither, colour mode (scene in bits
8-15 since v2iter 3), read ok, FNV-1a, then 640x480 RGB 565).

## Build

```bash
bash build.sh          # -> out/V2ITER.EXE
```

Mingw builds it with `-march=pentium`, with no C runtime, importing only
KERNEL32 and USER32. The build fails if any of these is found:
- an instruction a P54C lacks;
- another import;
- a Glide name outside 3dfx 3.02.02's export list (`../g2shot/exports.txt`) and
  the four Glide 3-only calls.

## Run it on a Win98 box

```bash
python3 v2iter_run.py --host 192.168.1.243 --out <dir> \
    --run g2_3dfx:2:system: \
    --run g2_ours:2:<path to glide2x.dll>: \
    --watch 'E:\GAMES\Quake2Win9x\glide2x.dll'
```

`v2iter_run.py` is a copy of `../v2dither/v2dith_run.py` with this exe's
names. A run is `LABEL:API:DLL:ENV`:
- `system` stages nothing, so the SYSTEM folder's Glide loads;
- a path is put beside the exe as `glide<API>x.dll` (read back by md5 first)
  and deleted after the run.

It keeps the Win9x rules (one connection, closed gracefully; `LAUNCH` through a
short `.BAT`; `DOWNLOAD` to read; nothing started while a dialog is up; a
faulted program is never killed). It deletes its scratch folder (`E:\V2ITER`)
at the end, and records the Glide registry keys, any `voodoo2.ini` and the
`--watch` files before and after.

## Compare

```bash
python3 v2iter_compare.py --raw <dir>/raw --ref g2_3dfx --rep g2_3dfx_b \
    --test g2_ours --json compare.json --png png
```

Per frame it reports:
- the pixels each `--test` run differs from `--ref`, by region, and per channel
  how many went up or down;
- whether 3dfx's frames repeat (`--rep`, and frame 14 against frame 3,
  frame 20 against frame 15);
- scene B's frames by scene B's regions (`REGIONS_B`).

Per DLL it reports:
- which whole-number frame its fractional frame equals;
- what each control word changed;
- each comb row's effective start value next to the value the program sent;
- the FPU log.
