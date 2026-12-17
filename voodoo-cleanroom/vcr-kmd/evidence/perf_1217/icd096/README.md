# ICD 0.1.96 - face mode's split pieces under GL_LEQUAL (clean-room lane, 2026-12-17)

`opengl32_retail_v0.1.96.dll` - md5 **`f88de619681049deabfc30484dc81614`**, 2,875,583 bytes, stamped
`[voodoo-cleanroom 0.1.96]`, built by `build-mesafx-retail.sh` from fork `voidsstr/retro3dfx-gl` branch
`retro3dfx-096-cubedepth` **`4e2927c`** = 0.1.95 (`d966fc8`) + `58dc8dc` (the fix) + `4e2927c` (the
build tag). What it fixes and how it was found: [`../d3ref/README.md`](../d3ref/README.md) section 5;
the per-version log: `voodoo-cleanroom/CHANGELOG.md`.

The change touches only `RETROGL_CUBEMAP=face` (`fxcube.c`/`fxcube.h`, the totals line in `fxapi.c`).
The default (`skip`) never enters that code, so with the defaults 0.1.96 draws what 0.1.95 draws.

No SSE2 instruction in the disassembly (`i686-w64-mingw32-objdump -d`: 0 matches for the SSE2 mnemonics,
3,279 for four SSE1 ones, so the scan can see SSE). `.124`'s Athlon XP has SSE, not SSE2.

Run on `.124` 2026-12-17 in the four cube sets of `../d3ref/` (untimed screenshots, no AA, no reboot):
the last context's totals read 4,554 cube draws, 100,793 triangles split, 160,549 split batches relaxed
and **72,515 split triangles drawn whole first, depth only** - the new path ran.

`opengl32_retail_v0.1.96_bias256.dll` (`68c926f7737744bc198d94b37f15bfd6`) is an EXPERIMENT, not a
release: the same source with `FXCF_SPLIT_BIAS` 256 instead of 16, to test whether 16 depth steps are
too few for a sliver on the chip (`../d3ref/README.md` section 5).
