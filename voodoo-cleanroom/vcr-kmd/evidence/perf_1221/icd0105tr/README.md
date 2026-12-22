# ICD 0.1.105 candidate `RETROGL_TEXROUND` on `.124` - PASSED (2026-12-21, clean-room lane)

**16-bit textures are now rounded, not truncated, and on the Voodoo 5 6000 that brings Quake III's
16-bit-texture frames 2.1-3.3 dB closer to the 32-bit-texture reference at the same speed.**

Candidate `opengl32_retail_v0.1.105tr.dll` (`d5f799ba`, not committed - the host keeps it beside this
file) is fork `voidsstr/retro3dfx-gl` branch `retro3dfx-0105-texround` (`54b8096` sources, `088f007`
build tag) on 0.1.104 `372aa8a`. The host tests are `tests/native/test_icd_texround.c` (the
fix-to-test row in `tests/README.md` gives the arithmetic).

**What changes.** Mesa's `PACK_COLOR_565`/`_4444`/`_1555` keep the top bits of each 8-bit channel.
The VSA-100 expands a 16-bit texel back by MSB replication, so a kept code returns as a contrast
stretch: dark channels too dark, bright ones too bright. TEXROUND stores, for each channel, the code
whose MSB-replicated expansion is nearest to the 8-bit source. It runs where a texture is stored,
never per frame. `RETROGL_TEXROUND=0` restores 0.1.104's truncating packers.

## The gate (`run_gate.sh`, 21:30-21:47)

One clean cfg 5 boot (four chips, no AA) through `v56k_aa_round.py`. The candidate was staged
beside `quake3.exe` only; system32's ICD stayed 0.1.100. Before and after, `box_state.py` read the
box as found: ICD `aa5b20e2` system-wide and game-local, Glide `d2c099dc`, no game-local `glide3x.dll`.

### Speed: equal, as it must be

Quake III `demo four`, compression off, 16 bpp (the bench pins `r_texturebits` to the depth, so
every texture and lightmap goes through a 16-bit packer). Arms interleaved, one warm-up each.

| mode | TEXROUND on (default) | off (`RETROGL_TEXROUND=0`) | on/off |
|---|---|---|---|
| 1024x768x16 | 154.8 / 155.4 / 155.0 = **155.07** | 154.6 / 155.4 / 155.3 = **155.10** | -0.02 % |
| 800x600x16 | 155.1 / 155.4 = **155.25** | 155.8 / 155.9 = **155.85** | -0.39 % |

- 800x600 reads on 0.4 % below off in both pairs. That is inside this box's spread at that mode:
  the warm-up, which also ran with TEXROUND on, read 156.1. The packers do not run during the
  timedemo's frames; Quake III uploads its textures and lightmaps while the level loads.
- Both modes run at ~155 fps, so Quake III is CPU-bound here, at 800x600 as at 1024x768.

### Picture: closer to the 32-bit reference at both depths

`trishot.py` froze demo four at frame 300 (no HUD) and took two `vcrctl fbshot --clut` captures per
label (what the monitor gets). Labels:
- **ref**: `r_texturebits 32`, ARGB8888 textures, no 16-bit packing.
- **on**: `r_texturebits 16`.
- **off**: `r_texturebits 16` with `RETROGL_TEXROUND=0`.

`trpsnr.py` compares only the rows that every label held steady across its two captures (a frozen
demo still flips).

| framebuffer | rows compared | PSNR on vs ref | PSNR off vs ref | mean error R/G/B, on | mean error R/G/B, off | on and off differ |
|---|---|---|---|---|---|---|
| 32 bpp | 706 of 768 | **43.23 dB** | 39.90 dB | -0.43 / -0.29 / -0.60 | -1.64 / -0.78 / -2.05 | 67.1 % of pixels |
| 16 bpp | 722 of 768 | **37.27 dB** | 35.21 dB | -0.22 / -0.26 / -0.19 | -1.33 / -0.74 / -1.34 | 18.3 % of pixels |

- **+3.32 dB at 32 bpp and +2.06 dB at 16 bpp**, and the truncation's dark bias is gone: the mean
  error falls from -2.0 to -0.6 in blue and from -1.6 to -0.4 in red.
- At 16 bpp the framebuffer's own dithering limits how close any arm can get. That is why the
  gain is smaller there and fewer pixels change.
- The fetched ICD log holds only the last cell's block (the bench deletes `C:\retrogl.log` at
  every cell), and that cell was an off arm: `blocks with TEXROUND off: 1`. The on and off frames
  differ in 67 % and 18 % of their pixels, so the switch did act. Had no texture reached a 16-bit
  packer, the two would be identical.

## Verdict

**Pass.** A picture fix with no speed cost. It goes into the 0.1.105 release with whichever of the
other 0.1.105 candidates pass their gates:
- `../icd0105_d3sse`: DOOM 3's DOT3 palettes in SSE;
- `../icd0105_xstrips`: exact strips.

The release is then gated as one DLL before it replaces 0.1.100/0.1.104.

## Files

- `run_gate.sh`, `cells_tr.json`, `trpsnr.py`: the gate.
- `run_gate.log`: its output.
- `round_tr/`: per-cell logs, `round.json` and the cfg 5 ring.
- `round_tr.log`: the round's own log.
- `icdlog_tr.log`: the last cell's ICD log.
- `shots/t{32,16}_{ref,on,off}/`: the captures (`fb1.png`, `fb2.png`, `game.log`, `run.json`).
- `trishot_*.log`: one log per capture.
- `trpsnr.txt`: the picture table.
- `box_state_before.txt`, `box_state_after.txt`.
