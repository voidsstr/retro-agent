## Glide's buffered-frames setting (no AA, Quake III, 32-bit)

`FX_GLIDE_SWAPPENDINGCOUNT` is how many swaps the CPU may run ahead of the card. The box's Glide registry key holds 1 (the old 3dfx Control Panel's "Maximum Buffered Frames"); the Glide source's own default is 3. Same boot, same build, the setting the only difference (passB_cfg5).

| cell | 1 (the box's key) | 3 (Glide's default) | change |
|---|--:|--:|--:|
| 640x480x32 | 144.7 | 147.1 | +1.7% |
| 800x600x32 | 140.4 | 141.6 | +0.9% |
| 1024x768x32 | 121.8 | 122.1 | +0.2% |
