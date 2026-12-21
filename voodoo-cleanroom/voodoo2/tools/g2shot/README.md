# g2shot — photograph what ANY Glide 2 draws on the Voodoo 2

Our Glide 2 can capture its own frames (`FX_V2_SHOT`, see `../../README.md`), and 3dfx's
3.02.02 `glide2x.dll` cannot. So until 2026-12-21 a picture fault seen over ours had nothing to
be compared with: "3dfx's Glide does the same" and "only ours does it" looked identical.

`g2shot` is a `glide2x.dll` that is only a doorway. Each of its 163 exports — the exact list
3dfx's 3.02.02 exports, `exports.txt` — is a one-instruction stub, `jmp *[IAT slot]`, into the
real Glide renamed **`G2STOCK.DLL`** beside it (a static import, so Windows loads it with the
proxy). The one exception is `grBufferSwap`: at the swaps listed in `FX_V2_SHOT_SWAPS` it reads
the back buffer through the real `grLfbReadRegion` and writes `<FX_V2_SHOT>_<n>.bmp`, the same
24-bit BMP our Glide's `v2shot.h` writes (565 widened by bit replication), then calls the real
swap. Pictures from the two compare pixel for pixel.

## Use (through `v2run.py`)

```
python3 v2run.py --host 192.168.1.243 --game-dir E:\GAMES\Quake2Win9x \
    --dll tools/g2shot/out/glide2x.dll \
    --stage G2STOCK.DLL=/mnt/retro-share/Files/Drivers/3DFX/Win9x/voodoo2-30202-fleet/GLIDE2X.DLL \
    --env FX_GLIDE_NO_SPLASH=1 --shots 245,246,247 --gl-driver mgl148 --gl-dll out/minigl/mgl148.dll
```

- `--stage NAME=FILE` puts any extra DLL beside the game for the run and takes it away after.
  It refuses the names that would replace the game's own drivers (`glide2x.dll`, `glide3x.dll`,
  `3dfxgl.dll`, `3dfxvgl.dll`, `opengl32.dll`, `ref_gl.dll`, `ref_soft.dll`, `gamex86.dll`), a
  path, a name longer than 8.3 and anything that is not a PE file.
- **Turn the splash off in both runs** (`FX_GLIDE_NO_SPLASH=1`). Our Glide counts its own
  splash's swaps; 3dfx's splash runs inside its DLL, where the proxy never sees it.
- **Numbering:** with the splash off, our frame n was 3dfx's frame n+1 in Quake II (matched by
  content: 0 pixels apart by more than 8, the rest dither). Match frames by content before
  comparing; the swap number alone does not name a demo frame.
- The trace (`FX_V2_TRACE`) says `g2shot: proxy for <path of G2STOCK.DLL>` at the first swap
  and one line per capture — the proof that 3dfx's Glide drew the run.
- `G2STOCK.DLL` is 3dfx's file and is never committed; neither is anything in `out/`.

## Build

`bash build.sh` → `out/glide2x.dll`. It generates the stubs (`gen.py`, which refuses a list
that lacks the four functions the proxy calls itself), links against an import library made
from `exports.txt`, and fails unless:

- no instruction a P54C lacks is in the DLL (CMOV, FCOMI, MMX, SSE…);
- its exports are exactly `exports.txt`;
- it imports only `G2STOCK.DLL`, `KERNEL32.DLL` and `USER32.DLL`, and from `G2STOCK.DLL`
  exactly the 163 names.

No C runtime; `DllMain` does nothing but `DisableThreadLibraryCalls`.

## What it found first (2026-12-21, `.243`)

MiniGL 1.45, 1.48 and SiN's drew magenta bands over every third frame of Quake II's damage flash
on our Glide 2. Through `g2shot`, 3dfx's 3.02.02 drew all 32 frames of the same window clean
(`plans/tgt1221.json`). The fault was ours: `grLfbReadRegion` changed the buffer allocation
before the chip had finished the frame. See `../../README.md`, "the stripes".

Test: `tests/python/test_g2shot.py`.
