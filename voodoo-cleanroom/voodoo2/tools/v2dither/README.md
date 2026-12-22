# v2dither: the dither and blend black-box test for a Voodoo 2 Glide

`V2DITH.EXE` draws one fixed scene through any `glide2x.dll` or `glide3x.dll` on a
Voodoo 2. It reads every frame back with `grLfbReadRegion`, so 3dfx's own Glide
and ours can be compared pixel for pixel. It was written on 2026-12-22 to settle
what 3dfx's 3.02.02 does for each `grDitherMode` argument. The answer and the
evidence are in [`../../results/dither1222/`](../../results/dither1222/README.md).

It is ours (MIT) and uses no 3dfx code or header:
- The entry points are found with `GetProcAddress` by their stdcall-decorated
  names (`_grFoo@N`).
- The few constants are the documented Glide API values, written out in
  `v2dither.c`.
- 3dfx's DLLs are only loaded and called, never disassembled.

## What it draws

Each scene clears to black, draws, waits for the chip (`grSstIdle` /
`grFinish`) and reads the back buffer. Nothing is swapped.

| scene | grDitherMode |
|---|---|
| 0 | none: the DLL's own default after `grSstWinOpen` |
| 1 | `GR_DITHER_4x4` |
| 2 | `GR_DITHER_2x2` |
| 3 | `GR_DITHER_DISABLE` |
| 4 | `GR_DITHER_4x4` again, a control that must equal scene 1 |
| 5 | `GR_DITHER_2x2`, called again after every blend change |

The scene is built from 128x128 tiles:
- the 256 grey levels as flat 8x8 squares, which show the dither matrix;
- Gouraud gradients;
- `SRC_ALPHA` / `ONE_MINUS_SRC_ALPHA` layers;
- `ONE` / `ONE` glows 2 to 16 deep;
- `DST_COLOR` / `ZERO` lightmaps and `ONE_MINUS_DST_COLOR`;
- three tiles that blend 8 times in a way that leaves the destination unchanged
  in exact arithmetic (`ZERO`/`ONE`, alpha 0, adding black). These show whether
  the blend unit takes the dither back out first: the "alpha dither subtraction"
  bit.

Every vertex sits on a whole pixel and every colour slope is an integer over a
power of two. So no Glide's triangle setup has a rounding to disagree on.

## Build

```bash
bash build.sh          # -> out/V2DITH.EXE
```

Mingw builds it with `-march=pentium`, with no C runtime, importing only
KERNEL32 and USER32. The build fails if any of these is found:
- an instruction a P54C lacks;
- another import;
- a Glide name outside 3dfx 3.02.02's export list (`../g2shot/exports.txt`) and
  the four Glide 3-only calls.

## Run it on a Win98 box

```bash
python3 v2dith_run.py --host 192.168.1.243 --out <dir> \
    --watch 'E:\GAMES\Quake2Win9x\glide2x.dll' \
    --run g2_3dfx:2:system: \
    --run g2_ours:2:<path to glide2x.dll>: \
    --run g2_ours_m3:2:<path to glide2x.dll>:SSTH3_ALPHADITHERMODE=3
python3 v2dith_compare.py --raw <dir>/raw --ref g2_3dfx --runs <dir>/runs_*.json \
    --png <dir>/png > <dir>/compare.json
python3 v2dith_compare.py --table <dir>/compare.json
```

A run is `LABEL:API:DLL:ENV[;ENV]`.
- `system` stages nothing, so `C:\WINDOWS\SYSTEM`'s Glide loads.
- A path is copied beside the exe as `glide<API>x.dll` for that run only. It is
  read back by md5 first and deleted afterwards.
- Every run's batch clears `SSTH3_ALPHADITHERMODE` and `FX_GLIDE_NO_DITHER_SUB`
  before setting its own variables.
- The registry keys and `voodoo2.ini` files the Glides also read are recorded
  before and after, never changed.

Each run's log names the DLL that loaded (path and size), its version, and a
checksum (FNV-1a) of every frame.

The runner keeps the Win9x rules in `CLAUDE.md`:
- one connection, closed gracefully;
- no `EXEC`;
- `DOWNLOAD` to read;
- the `LAUNCH` line under 127 characters;
- a run starts only with no `V2DITH.EXE` running and no `#32770` dialog up;
- a program that leaves a dialog is never killed: the run stops and says so.

## Glide 3 needs a window

Glide 3's `grSstWinOpen` refuses `hWnd` 0 with a modal *"need to use a valid
window handle"*. 3dfx's does this and so does ours. On `.243` that dialog stopped
the first Glide 3 run until its OK button was pressed. For Glide 3, `V2DITH`
now opens a hidden 16x16 popup of its own. Glide 2 still passes 0.
