# impl-d3palspeed - ICD 0.1.94 (experimental): the DOT3 palette made cheap

Clean-room lane. Fork `voidsstr/retro3dfx-gl`, branch `retro3dfx-094-palette` (on fork master
`975be02` = ICD 0.1.93 r8). Switch `RETROGL_DOT3PAL`, default `fast`. **Not yet run on hardware.**
Built from fork `c1c575c`: `opengl32_retail.dll` stamped 0.1.94, md5
`75e5f43fa10adba355a4ee87269ebf13` (`vcr-kmd/evidence/perf_1216/d3palspeed/opengl32_retail_v0.1.94_d3pal.dll`).

## Why

On `.124` (V5 6000, 4 chips no AA, Athlon XP 2400+ = 2.0 GHz, DOOM 3 `timedemo demo1 usecache`,
2,148 frames) ICD 0.1.93 r8 read **11.3 fps** with bump mapping on (`image_useNormalCompression 1`,
the palette path) against **12.1 fps** with DOOM 3's default normal maps (the per-vertex term
alone, no palette) - the palette path cost 7 %. The ICD's totals for the bump-on run: **794,785
DOT3 draws with 790,099 palette downloads** - 370 palettes built and sent per frame, because the
light texel changes from draw to draw.

What 0.1.93 did per palette (read in its object code, `fxsetup.o` `_fxd3_download`):

- extracted each source entry's three bytes and computed `2c - 255` (9 ALU ops an entry);
- `fxd3_dot8`: three `imul`, the `/255` already a magic multiply (`mul 0x80808081`), but a
  data-dependent branch on the sign of the sum;
- vertex mode (the default): `(n x 255 + z) / (2z)` - a **`divl` per entry**, ~40 cycles on the K7
  divider, which is not pipelined.

Estimate: ~45-65 cycles an entry, **~11,500-16,500 cycles (5.8-8.3 us) a palette** on the box; x 368
palettes = 2.1-3.1 ms of an 88.6 ms frame (2.4-3.5 %). The download then costs Glide 256 entry
conversions plus 288 FIFO words (32 groups of 8 + headers).

## What changed (`fxd3pal.h`, pure C; `fxsetup.c` `fxd3_ensure`)

`RETROGL_DOT3PAL` = unset / `fast` / `1` / `on` (the default):

1. **Decode each source palette once.** `2c - 255` per channel into `int n[256][4]`, in a 4-slot
   cache keyed by the table's address and `fxd3p_gen`, a generation bumped by every palette change
   (`fxDDTexPalette`, both the global and the per-texture branch), every texture deletion
   (`fxDDTexDel`: a freed palette's address can come back) and every context teardown. DOOM 3
   reads all its normal maps through ONE shared palette, so it decodes once a process.
2. **Build an entry with integer multiplies only, bit-exact.** The same sum `s` as `fxd3_dot8`,
   clamped to `[0, 65025]` (branch-free: `cmov`), rounded by `x/255 = (x + 1 + (x >> 8)) >> 8`
   (exact for every `x` in `[0, 65534]`; the builders pass at most `65152`); the ratio by ONE
   reciprocal per palette, `m = ceil(2^32 / 2z)`, `v = (N x m) >> 32` (one `mul`), exact because
   `N <= 65280` and the reciprocal's excess `e < 2z <= 510` keep `N x e < 2^32`. The compiled loop
   (`fxd3_ensure`, mingw gcc 13, `-march=pentium3`) is ~38 instructions an entry with no division
   and no branch.
3. **A flat palette is keyed without its light texel.** A draw whose light vectors disagree
   (`fxd3_coherent` false: a skinned model, each vertex in its own tangent frame) gets every entry
   1.0 whatever its light texel AND whatever the source table (0.1.93's own builder; tested). 0.1.93
   keyed it by the texel anyway, so a run of such draws (DOOM 3's player hand and weapon: several
   surfaces x every light) sent the same all-1.0 table once per draw. Now the run shares one.
4. **A palette the table already holds at the card's precision is not sent again.** Glide's 6666
   download keeps the top six bits of each channel (h5 `gtexdl.c` `_grTexDownloadPaletteExt`, the
   same at the box's `104fa84` and the clone's `e767d89`), so the driver keeps the entries it last
   SENT (`fxMesa->d3palHw`, valid while `d3palInHw`) and skips a download whose entries equal them
   under `0xFCFCFCFC`.

The card samples the same table 0.1.93 sent, entry for entry. Two things are now right that were
not: a texture's own palette changed in place reaches its DOT3 palette (0.1.93 kept the table it had
built from the old entries while the key matched - the generation now moves), and
`gl3DfxSetPaletteEXT` (the legacy 3Dfx palette entry point) clears `d3palInHw`.

`RETROGL_DOT3PAL=0` / `off` / `ref`: 0.1.93's code - its check and `fxd3_download`, unchanged (the
function is kept as the reference) - for an A/B in one boot.
`RETROGL_DOT3PAL=nodl`: **measurement only** - as `fast`, but a palette is sent only into a table
that holds no DOT3 palette; every later draw keeps a stale one, so the bump shading is WRONG.
`fast` against `nodl` in one boot is what the remaining downloads cost (CPU, bus and card).

Logged at context creation (`doom3: RETROGL_DOT3PAL=fast (fxd3pal.h) - ...`), counted at
destruction:

```
d3pal totals: RETROGL_DOT3PAL=fast - K palette request(s) the table already held by key (nothing
built), B palette(s) built (D source palette(s) decoded), S built but not sent (the table held it
at 6666 precision), P sent (= the downloads above); F DOT3 draw(s) with the flat palette
```

Also fixed in passing (`fxapi.c`): the capability table (`fxcaps.h`) outgrew its single 1 KB
`caps:` log line in 0.1.93, and the loop BROKE OFF - `RETROGL_AA_LOD_BIAS=-1.5` onwards and all of
`RETROGL_TNL_COMPACT` never reached `C:\retrogl.log` (the r2 log ends at `=-1.0`). It now writes as
many `caps:` lines as it needs. The markers in the image (what the panel reads) were never affected.

## What I looked at and left alone

- **The per-vertex term needs nothing.** 0.1.93's `v[2] / (float) sqrt((double) l2)` already
  compiles to `rsqrtss` + one Newton step (`-ffast-math` narrows the double sqrt and turns the
  division into a reciprocal square root; read in `_fxd3PaletteForDraw`'s object code). The
  "rsqrtss + Newton" the task suggested is what the box already runs.
- **`fxd3_mean_dir`** normalises up to 32 samples with `(float)(1.0 / sqrt((double) l2))`, which
  compiles to x87 `fsqrt` + `fdiv` at double precision (~1 us a draw, ~0.4 % of a frame). A float
  `rsqrtss` would change the mean's last bits, which can move the selected cube texel or the
  coherence test at a boundary - not "within 1 for every entry". Left exact.
- **Partial downloads** (only the changed 8-entry groups): measured on DOOM 3's palette, even two
  ADJACENT texels of its 32 x 32 normalisation cube differ in 68 of 256 entries and 17 of 32 groups
  at 6-bit precision, the changed span averaging 188 entries (3.3 % of adjacent pairs are
  identical - those the 6666 comparison catches). Consecutive DOT3 draws are rarely that close. Not
  worth the extra Glide calls.
- **Quantising the light texel** to share palettes between draws would cut downloads further, but
  changes the picture (an approximation, so off by default behind its own switch). The `nodl` arm
  says first whether the downloads are worth that.

## CPU versus card

| | 0.1.93 (`RETROGL_DOT3PAL=0`) | 0.1.94 `fast` |
|---|---|---|
| CPU per palette build (vertex mode) | ~45-65 cycles an entry (a `divl` each) - 5.8-8.3 us | ~13-15 cycles an entry (no division, no branch) - ~1.8 us |
| CPU per frame (370 builds) | 2.1-3.1 ms | ~0.7 ms (+ ~1 us per decode, once) |
| downloads | one per light-texel change | the same, minus every flat-run repeat and every equal-at-6-bit repeat (counted) |
| card | one 256-entry palette write per download | the same table, fewer writes |

Host-measured (dev host, x86-64 - only the ratio, not the box's numbers): the vertex-mode builder
0.609 -> 0.209 us a palette (2.9x), the draw-mode builder 0.298 -> 0.145 us (2x); the K7's slower
divider should make the vertex-mode gain larger there. **Expected on `.124`: about +2 % (1.5-2.5
ms a frame) in the bump-on cells, more if the flat-run savings are large; no change anywhere else**
(the path runs only for `doom3*.exe` with `image_useNormalCompression 1`).

## Risks

- **The 6-bit skip trusts `d3palInHw`.** Every call site that writes the palette table is pinned by
  `test_every_other_writer_of_the_table_clears_the_in_table_flag` (the set of functions that call
  `grTexDownloadTable*`, and that each non-DOT3 one clears the flag or follows
  `fxd3_palette_for_setup`). A table lost without the driver knowing (a Glide context loss) would
  also have fooled 0.1.93's key check, but now matters for more draws (flat runs).
- **The generation is global**: any palette change, texture deletion or context teardown makes the
  next DOT3 draw rebuild (~1.8 us) - and the 6666 check then finds the table equal and sends
  nothing. Cheap unless a game deletes textures every frame (DOOM 3 does not during a timedemo).
- **The equality claim rests on Glide's 6666 conversion** (top six bits). True of our h5 Glide
  (`gtexdl.c`, source-tested when a Glide clone is present). Another Glide with a rounding 6666
  conversion would make two 6-bit-equal entries differ on the card by at most one 6-bit level -
  never more.
- **`nodl` renders wrong on purpose.** It is in `fxcaps.h` (every value is declared) but should not
  be offered by the panel.
- **The decode cache holds 16 KB** (4 x 256 x 16 bytes), the context 1 KB more (`d3palHw`).

## How the lead tests it on `.124`

Box and method as round 5 (`vcr-kmd/evidence/perf_1215/doom3_093/README.md`): cfg 5 (4 chips no
AA), our whole stack (vcr-kmd, our h5 Glide `0fa2da0a`), this ICD as the system ICD, stock
`DOOM3.exe` 1.3, `timedemo demo1 usecache`, Low spec, 32-bit, vsync off, one clean safe-reboot.
Ready to run (I did not run it - no hardware here): `vcr-kmd/evidence/perf_1216/d3palspeed/`
(`run_d3pal.sh`, `cells_d3pal.json`, the DLL). Before the round, add `"RETROGL_DOT3PAL": ""` to
`v56k_bench.py`'s `ICD_ENV_PINS` (I may not edit that file), so a panel value cannot leak into an
arm.

Cells, in this order (one boot):

| cell | res | args | expect |
|---|---|---|---|
| `d3_warm` | 640x480 | `--env RETROGL_DOT3=skip` | warm-up (13.1-13.3, as r5) |
| `d3_bump_640_ref` | 640x480 | `--cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=0` | **11.3** (= r8: same code) |
| `d3_bump_640_fast` | 640x480 | `--cvar image_useNormalCompression=1` | **> ref: ~11.5-11.6** |
| `d3_bump_640_nodl` | 640x480 | `--cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=nodl` | the downloads' cost (upper bound of what quantising could win) |
| `d3_bump_640_ref2` | 640x480 | as `_ref` | within 0.1 of `_ref` (drift check) |
| `d3_bump_640_fast2` | 640x480 | as `_fast` | within 0.1 of `_fast` |
| `d3_default_640` | 640x480 | none | **12.1** (unchanged: no palette path) |
| `d3_bump_1024_ref` | 1024x768 | as `_ref` | **9.5** (= r8) |
| `d3_bump_1024_fast` | 1024x768 | as `_fast` | > ref |

What to look at:

1. **fps**: `fast` above `ref` in both pairs (A-B-A-B), by about 2 %. `default` and `warm`
   unchanged from r5.
2. **`C:\retrogl.log`** after the round (`DOWNLOAD C:\retrogl.log`; `split_retrogl.py` splits it per
   DOOM 3 process - add `d3pal totals:` to its `keep` regex): per process the line
   `doom3: RETROGL_DOT3PAL=...` names the arm. In `fast`: `D source palette(s) decoded` is a handful
   (1 + one per DOOM 3 palette re-set/texture deletion burst), `S built but not sent` and the flat
   count are what the new keys saved, and `P sent` is BELOW `ref`'s downloads by about the
   flat-run repeats; `K + S` (nothing sent) >= ref's `K` (a generation bump turns a key-keep into a
   build that is then not sent). In `ref`: `B built` = `P sent` (0.1.93 builds only to send). The `doom3 totals:` downloads line is `P` in both.
3. **`caps:`** now spans two lines and ends with `RETROGL_DEFAULT:RETROGL_DOT3PAL=fast`.
4. **The picture**: matched-frame captures, `d3shots_093.py --tag d3pal_fast --icd <dll> --cvar
   image_useNormalCompression=1` and the same with `--env RETROGL_DOT3PAL=0 --tag d3pal_ref`, at the
   default waits (frames 300/900/1500). The bump shading must be the same as `ref` (and as r8's
   `r8_bump_*`), the hand and weapon lit; the demo drift means "same by eye", as in round 5. A
   `--env RETROGL_DOT3PAL=nodl` capture should look visibly WRONG (stale bump shading) - that proves
   the switch reaches the driver.

**What proves it worked**: `fast` > `ref` in both A-B pairs at 640x480 and at 1024x768, the totals
showing fewer `P sent` than `ref` with `S`/flat counts accounting for the difference, and captures
indistinguishable from `ref`. If `fast` = `ref` within noise, the build was never the bottleneck the
estimate says and `nodl` shows how much of the remaining 7 % is the downloads.

## Files

- fork `retro3dfx-094-palette`: `src/mesa/drivers/glide/fxd3pal.h` (new), `fxsetup.c`
  (`fxd3_ensure`, both call sites, the switch read, the counters), `fxddtex.c` (generation bumps),
  `fxapi.c` (log lines, totals, teardown bump, `gl3DfxSetPaletteEXT`, the caps lines), `fxdrv.h`
  (include, `d3palGen`, `d3palHw[256]`, externs), `fxcaps.h` (markers).
- retro-agent: `tests/native/test_icd_d3palspeed.c` (17) + `tests/native/fxd3pal_pin.h`,
  `tests/python/test_icd_d3palspeed_source.py` (14), `tests/python/test_icd_doom3_source.py`
  (`RETROGL_DOT3PAL` in its getenv/marker checks when the clone carries `fxd3pal.h`), this note,
  `vcr-kmd/evidence/perf_1216/d3palspeed/` (the DLL, cells, run script - not run).
