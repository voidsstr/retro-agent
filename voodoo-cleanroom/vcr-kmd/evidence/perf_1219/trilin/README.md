# RETROGL_TRILINEAR=dither on the Voodoo 5 6000 (.124) - inert in cull2, real in cull3 (2026-12-19/20)

**Clean-room lane.** ICD candidate 0.1.101-cull2 (`opengl32_retail_v0.1.101cull2.dll`, md5
`7d7a37e3`, fork `voidsstr/retro3dfx-gl` branch `retro3dfx-0101-cull`; not committed here) over our
h5 Glide in system32 (094g, `d2c099dc`), vcr-kmd, cfg 5 (4 chips, no AA), no reboot between cells.

`RETROGL_TRILINEAR=dither` (the candidate's `fxtrilin.h`) asks for a GL `*_MIPMAP_LINEAR` texture to
be drawn with the chip's LOD dither - `GR_MIPMAP_NEAREST_DITHER`, which is how Wicked3D's RtCW ICD
draws trilinear - instead of 0.1.100's nearest mip level.

## 0.1.101-cull3: the dither reaches the chip, and costs 1.5-8.6% (2026-12-20 01:16-01:35)

Candidate 0.1.101-cull3 (`opengl32_retail_v0.1.101cull3.dll`, md5 `36a5455b`, fork
`retro3dfx-0101-cull` `c5ffa25`; not committed here) adds one call to fxdd.c, after the `#if 0`:
`if (fxtri_mode_cur == FXTRI_DITHER) grEnable(GR_ALLOW_MIPMAP_DITHER);`. `fxDoom3ReadSwitches()`
reads the mode in `fxDDInitExtensions`, which runs before that point. Everything else is cull2.
`run_trilin4.sh`: pictures (`shots4/`) first, then cells `cells_trilin4.json` (`round_trilin4/`),
then 0.1.99 (`b28e5e02`) put back in system32 and Quake III's folder, read back OK.

**The frames now differ** (`../../perf_1220/trilist/framecmp.py`, rows stable in each label):

| frames, nearest mip vs dither | pixels that differ | rows |
|---|---|---|
| Quake III `demo four`, 300 frames in, 32 bpp | 151,395 | 704 of 737 |
| Quake III, 16 bpp | 81,254 | 668 of 749 |
| RtCW `wolfbench` first frame, 16 bpp | 29,393 | 533 of 733 |

What it does to the picture, Quake III at 32 bpp, the floor in front of the stairs: with the nearest
mip level the floor's texture changes level along a hard line across the floor; with the dither that
line is gone, and the change is spread over a band of fine stipple. That is the chip's LOD dither,
the trilinear Wicked3D asks for.

| cell (1024x768, `GL_LINEAR_MIPMAP_LINEAR`) | nearest mip, A / B | dither, A / B | cost |
|---|---|---|---|
| RtCW 16 bpp (warm-up 101.4) | 101.7 / 100.5 | 99.0 / 98.3 | **-2.4%** |
| RtCW 32 bpp | 66.4 / 66.7 | 61.4 / 60.3 | **-8.6%** |
| Quake III 32 bpp (warm-up 131.9) | 133.8 / 133.7 | 131.6 / 132.0 | **-1.5%** |

RtCW at 32 bpp is the fill-bound cell (texel reads, `../rtcw/README.md`), and the dither costs most
there. The 11% of 2026-12-15 (`FX_GLIDE_LOD_DITHER=1`, every texture) was measured at 108.2 fps
against today's 133.8 for the same cell, so the two are not set side by side.

**So it stays opt-in.** `RETROGL_TRILINEAR=dither` now does what it says; whether the mip band is
worth 1.5-8.6% is the user's decision. It ships only with a regression test that pins the
`grEnable` to dither mode.

## cull2's verdict: inert - the "free" speed result measured nothing

**In both games the nearest-mip and dither frames are bit-identical** in every row the two captures
of each agree on (a row that differs between a label's own two captures is a flip race and is left
out):

| frames compared | 32 bpp | 16 bpp |
|---|---|---|
| Quake III `demo four`, frozen after 300 timedemo frames (`shots3/`) | 0 pixels differ, 730 rows | 0 pixels differ, 739 rows |
| RtCW `wolfbench`, frozen on its first frame (`shots2/`) | 0 pixels differ, 717 rows | 0 pixels differ, 739 rows |

**Why.** Our h5 Glide's `grTexMipMapMode` (gtex.c, `case GR_MIPMAP_NEAREST_DITHER`) sets the chip's
`SST_TLODDITHER` bit only while `gc->state.allowLODdither` is on, and `grSstWinOpen` turns it off
(gsst.c: `grDisable(GR_ALLOW_MIPMAP_DITHER)`). Only `grEnable(GR_ALLOW_MIPMAP_DITHER)`,
`grHints(GR_HINT_ALLOW_MIPMAP_DITHER, ...)` or `FX_GLIDE_LOD_DITHER` turn it on, and the last one
dithers every texture, not only the `*_MIPMAP_LINEAR` ones. Our ICD's `grEnable` is under `#if 0` in
fxdd.c ("do we want dither? It just looks bad..."), which is 3dfx's and Mesa's own choice. So the
candidate selected `GR_MIPMAP_NEAREST_DITHER`, and Glide drew it as `GR_MIPMAP_NEAREST`.

**What real LOD dither costs.** On 2026-12-15 the 3dfx Control Panel's "MIP Map Dithering"
(`FX_GLIDE_LOD_DITHER=1` in the HKLM Glide key, every texture dithered) cost Quake III **11%** at
1024x768x32 (97.5 fps against 108.2 without it). That is recorded at `GLIDE_SETTING_KEYS` in
`scripts/benchmarks/v56k_bench.py`. A dither applied only to `*_MIPMAP_LINEAR` requests costs up to
that.

So `RETROGL_TRILINEAR=dither` must **not** become the default on this evidence. Before it can be
measured, the candidate has to call `grEnable(GR_ALLOW_MIPMAP_DITHER)` after `grSstWinOpen`, only in
dither mode. Then this round runs again, speed and pictures together. Whether Wicked3D-style
trilinear is worth paying about 10% for is a decision for the user.

## Speed round (`round_trilin/`, 2026-12-20 00:00-00:08)

`v56k_aa_round.py --cfg 5 --no-reboot --no-shots`, cells `cells_trilin.json`, RtCW with
`r_ext_compressed_textures 1`, both games with `r_textureMode` as the row says.

| cell | texture mode | RETROGL_TRILINEAR | fps |
|---|---|---|---|
| RtCW 1024x768x16 warm-up | LINEAR_MIPMAP_LINEAR | - | 101.2 |
| RtCW 1024x768x16 | LINEAR_MIPMAP_LINEAR | - | 101.3, 101.7 |
| RtCW 1024x768x16 | LINEAR_MIPMAP_LINEAR | dither | 101.7, 101.3 |
| RtCW 1024x768x16 | LINEAR_MIPMAP_NEAREST (bilinear) | - | 101.7 |
| RtCW 1024x768x32 | LINEAR_MIPMAP_LINEAR | - | 68.2 |
| RtCW 1024x768x32 | LINEAR_MIPMAP_LINEAR | dither | 69.8 |
| Quake III 1024x768x32 warm-up | LINEAR_MIPMAP_LINEAR | - | 132.8 |
| Quake III 1024x768x32 | LINEAR_MIPMAP_LINEAR | - | 133.5 |
| Quake III 1024x768x32 | LINEAR_MIPMAP_LINEAR | dither | 133.7 |

The dither and nearest rows are the same rendering, so they measure the bench's own spread: about
±0.4 fps at 101, and 1.6 fps between the two single 32 bpp cells.

## The pictures, and what the capture tool learned

`trishot.py` freezes a demo, photographs what the monitor gets twice 3 s apart (`vcrctl fbshot
--clut`), and records whether the two captures agree.

- **Round 1 (`shots/`)** could not be judged. RtCW's bench demo opens on the scoreboard, which
  covers most of the ground. One capture (`ours_near16`) caught the main menu after a "Disconnected
  from server". The Wicked3D frames are 1152x864, with the game's 1024x768 in the lower left
  (finding 5 in `../rtcw/README.md`).
- **Round 2 (`shots2/`)** set `cg_draw2D 0`, a retry on a disconnect, `game.png` (the lower-left
  crop of a frame larger than the requested mode, i.e. Wicked3D's), and an isolated-row tolerance
  (`still_rows`: the flip race leaves single rows from the next frame). **The scoreboard stays:**
  `wolfbench` is a spectator's demo, and `cg_draw2D 0` does not take that scoreboard away.
- **Round 3 (`shots3/`)** uses Quake III instead: `--title quake3` replaces the bench's `bench.cfg`
  with one that plays `demo four`, waits N timedemo frames (`--at 300`) and freezes it, with no HUD
  and no FPS counter. `--at N` does the same for RtCW (`+wait N +timedemo 0 +cl_freezeDemo 1`),
  but 200 frames in is still the scoreboard (`shots3/probe_at200`).

`../lsplit/restore_icd.py` read Quake III's copy at `C:\Games\Quake3\retrogl.dll`, a folder that
does not exist on .124 ("unreadable (error 3)"). Quake III is `C:\Games\Quake3-TeamArena`
(`Quake3.root` in v56k_bench), so that copy kept whatever the last round staged: the candidate
`7d7a37e3`. Fixed on 2026-12-20, and 0.1.99 (`b28e5e02`) was put back there and read back.
