# Return to Castle Wolfenstein on the V5 6000: where Wicked3D's lead comes from (2026-12-19)

**Clean-room lane.** RtCW is the one OpenGL title where a third-party ICD clearly beats ours. Wicked3D GL
(Metabyte, `gl\openglv5.dll`) read 117.9 fps in September against our 101 at 1024x768x16. This folder
measures where those 17 fps go. **The short answer: the CPU work in our ICD, about 1.4 ms a frame.** The
gap is not in Glide, not in vcr-kmd, and not in the fill: Wicked3D over OUR Glide reproduces its September
number, and at 32 bpp, where the card is the limit, the two ICDs tie.

Every round ran on `.124` in ONE clean `safe-reboot.py` boot (cfg 5: 4 chips, no AA, vsync off,
`FX_GLIDE_SWAPINTERVAL=0`), with `retro-autodeploy` held off the box for each round. The demo was RtCW
1.4 MP `timedemo wolfbench.dm_60` (421 frames).

| part | file | md5 |
|---|---|---|
| our ICD 0.1.99 (system ICD, `retroicd.dll`) | `perf_1218/icd099/opengl32_retail_v0.1.99.dll` | `b28e5e02` |
| our h5 Glide 094 C (`system32\glide3x.dll`) | - | `d2c099dc` |
| our h5 Glide 094 C + counters (beside the game: the `allours` and `openglv5ours` lanes) | `glide3x_h5_094stats.dll` (fork `retro3dfx-094g-stats` `0a391c6`) | `6f7937a6` |
| vcr-kmd | `vcrmp.sys` / `vcrdd.dll` | `a47e964c` / `f8364ee6` |
| Wicked3D GL (2001-11-12, 352,256 B, **not in this repo**) | `<RtCW>\gl\openglv5.dll` | `5f6c5004` |

## How RtCW picks its driver (and what that did to the records)

On a 3dfx card RtCW 1.4 never uses `r_glDriver`. `r_glIgnoreWicked3D 0` loads `gl/openglv5.dll` by name
(Wicked3D). `r_glIgnoreWicked3D 1` loads `opengl32`, which is the registered ICD: ours. `.124`'s own
configs say 1, so **a player on `.124` gets our ICD.** Wicked3D is only a yardstick here.

The bench used to name the registered ICD on every row of a title without its own `icd_path`. So the
seven `rtcw:openglv5` rows in `round_rtcw_w3d/` say `icd_md5 b28e5e02`, while their game logs say
`GL_VENDOR: METABYTE/WICKED3D`. **Those rows' `icd_md5` column is wrong; the logs are the evidence.**
`v56k_bench.py` now names a driver a game loads by name as the file `LoadLibrary` finds: the game's
folder first, then `system32` (`by_name_icd`, `gl_load_name`). The `round_rtcw_w3o/` rows carry
`5f6c5004`. That round's `glide3x_md5` reads `-`: the lane staged its Glide in `prepare()`, after the
sidecar had hashed the drivers. It now stages it in `identify()`. The engine column of those rows names
the Glide (`6f7937a6`), and only that build writes the `gs_w3o*.jsonl` files below. Tests:
`test_a_driver_loaded_by_name_is_the_file_on_the_row_not_the_registered_icd`,
`test_the_wicked3d_over_our_glide_lane_stages_its_glide_before_it_is_hashed`.

## Results (fps, 1024x768 unless stated)

`bic` means `r_textureMode GL_LINEAR_MIPMAP_NEAREST` + `r_ext_compressed_textures 1`. That is the bilinear
pair Wicked3D was published with (see "Trilinear" below for why it is also the only like-for-like setting).

**Round 1, `round_rtcw/` (21:37), our ICD + our Glide:**

| cell | 16 bpp | 32 bpp |
|---|---|---|
| stock config (trilinear asked), 1024x768 | 100.3 / 100.3 (repeat) | 65.1 |
| + compressed textures | 101.0 | 67.8 |
| 32 bpp colour, `r_texturebits 16` | - | **81.4** |
| 800x600 / 640x480 | 101.6 / 103.0 | - |
| the stats Glide (`allours` lane), counters off / on | 100.6 / 100.7 | 67.5 |

**A-B round, `round_rtcw_ab/` (22:00):**

| cell | fps |
|---|---|
| reference A / B | 100.9 / 100.5 |
| `RETROGL_EAGER_TEX=1` A / B | 100.9 / 100.6 |
| bilinear (`GL_LINEAR_MIPMAP_NEAREST`) | 100.7 |
| `bic` / `bic` + `EAGER_TEX` | 100.8 / 101.5 |
| `bic` 800x600 / 640x480 | 103.7 / 104.7 |
| 32 bpp reference / `EAGER_TEX` | 65.6 / 65.9 |

**Wicked3D over our system Glide 094 C, `round_rtcw_w3d/` (22:14):**

| cell | fps |
|---|---|
| Wicked3D, stock config (trilinear) / repeat | 106.5 / 106.4 |
| Wicked3D `bic` / repeat | **118.0** / 117.6 |
| Wicked3D `bic` 800x600 / 640x480 | 122.6 / 123.8 |
| Wicked3D, 32 bpp | 65.3 |
| ours `bic` (same boot) | **101.4** |

**Demo-only round, `round_rtcw_dq/` (22:23):** `nextdemo quit` ends the session at the demo's end, so the
profile and the counters see no menu frames.

| cell | fps |
|---|---|
| `bic` warm / measured / repeat | 101.1 / 101.2 / 95.7 (one slow read, no note; the repeats either side read 101) |
| `bic` without `nextdemo` | 101.0 |
| `FX_GLIDE_SWAPPENDINGCOUNT=3` 1024x768 / 640x480 | 101.1 / 105.0 |
| profiled (`RETROGL_PROF`) 16 bpp / 640x480 / 32 bpp | 99.9 / 103.0 / 68.9 |
| stats Glide 16 / 32 bpp | 100.6 / 68.0 |

**Wicked3D over OUR stats Glide, `round_rtcw_w3o/` (22:43)**, the new lane `rtcw:openglv5ours`:

| cell | fps |
|---|---|
| warm | 113.6 |
| `bic` / repeat | **117.6 / 117.9** |
| `bic`, counters on | 118.2 |
| trilinear (stock config), counters on | 106.2 |
| 32 bpp, counters on | 66.2 |
| ours `bic` (same boot, system Glide) | 101.3 |

## What the counters say (per frame, steady state, demo only)

From `gs_rtcw16q.jsonl` / `gs_rtcw32q.jsonl` (ours) and `gs_w3o16q.jsonl` / `gs_w3o32q.jsonl` /
`gs_w3otri.jsonl` (Wicked3D), all counted by the same Glide build:

| | ours 16 | Wicked3D 16 | ours 32 | Wicked3D 32 | Wicked3D trilinear |
|---|---|---|---|---|---|
| steady fps | 102.1 | 117.8 | 74.3 | 71.8 | 106.2 |
| triangles submitted | 9693 | 7356 | 9693 | 7366 | 7365 |
| ... through vertex arrays | 9148 | 0 | 9148 | 0 | 0 |
| ... through `grDrawTriangle` | 181 | 7356 | 181 | 7366 | 7365 |
| ... as fans | 364 | 0 | 364 | 0 | 0 |
| culled by Glide (backface) | 2302 (2275) | 0 | 2302 (2275) | 0 | 0 |
| vertices sent | 21809 | 22068 | 21809 | 22098 | 22096 |
| triangle packets | 7209 | 7356 | 7209 | 7366 | 7365 |
| vertex bytes | 700 KB | 708 KB | 700 KB | 709 KB | 709 KB |
| FIFO room waits | 0.1 ms | 0.3 ms | 2.7 ms | 5.6 ms | 1.1 ms |
| status reads | 18 | 60 | 209 | 599 | 164 |
| register validations | 80 | 110 | 80 | 116 | 116 |

Both send 32.1 bytes a vertex. The Glide window is 1024x768 @ 100 Hz for ours and **1152x864 @ 60 Hz** for
Wicked3D (next section). The engine drives both ICDs the same way: one `glDrawElements` per surface,
compiled vertex arrays, two-texture multitexture, 16-bit textures, picmip 0. Their logs list the same
extension choices.

## Findings

1. **The 16-bit gap is our ICD's CPU path.** The FIFO traffic is the same: 700 against 708 KB of
   vertices and 7209 against 7356 packets. Ours never waits on the FIFO (0.1 ms a frame), so nothing
   downstream of the ICD is full. Wicked3D gets the same work through about 1.4 ms faster a frame
   (8.5 ms against 9.8). Lower resolutions do not close the gap (640x480: 104.7 against 123.8), which
   is what a CPU-bound driver looks like. Our profile of the demo-only run (`prof_rtcw16q.report.txt`)
   puts 58 % of samples in the game, 16 % in Glide (`_internal_trisetup` 8.3 %) and 14 % in our ICD
   (`emit_wgt0` 1.9 %, the clip test 1.2 %, colour unpack 0.9 %, the SSE transform 0.8 %), plus 6.7 % in
   `ntdll`. The profiler counts loading-screen swaps as busy time (its idle test is "no swap in 100 ms"),
   so the shares include load time. Use them as an order, not as a budget.
2. **Wicked3D culls on the CPU and draws triangle by triangle.** It sends only front faces (7356) through
   `grDrawTriangle`. We hand Glide all 9693 through vertex arrays and Glide's setup discards 2302 of them,
   2275 as backfaces. That costs us roughly a quarter more setup work for triangles that are never drawn.
   **This is the first optimisation lead:** cull backfaces in the ICD before the triangles are emitted,
   which Mesa's TNL already knows how to do for a pipeline stage. It is untested.
3. **At 32 bpp the two ICDs tie (65.3-66.2 against 65.1-68.9): the card is the limit.** The cost is the
   textures, not the framebuffer. `r_texturebits 16` at 32-bit colour reads 81.4 against 65.1. The
   32-bit downloads all happen at load: 118 MB against 55.5 MB in 16-bit. The last download is on
   frame 91 (frame 76 at 16 bpp), and nothing is downloaded during the timed frames. An earlier reading
   of round 1 ("32-bit textures thrash during the demo") was wrong. It counted menu frames after the
   demo, which is why the demo-only round exists.
4. **Trilinear: our ICD gives bilinear on the V5.** `fxddtex.c` maps `GL_LINEAR_MIPMAP_LINEAR` to
   `GL_LINEAR_MIPMAP_NEAREST` whenever the combine extension is present (the V5), following dBorca's
   comment that Napalm cannot do single-pass trilinear with its combiners set the way Mesa sets them.
   That is why trilinear is free for us (100.3 stock against 100.7 bilinear) and costs Wicked3D 10 %
   (106.4 against 118.0). Its texture downloads do not change with it: 673 mip-map downloads, 2947
   levels, 49.2 against 49.0 MB. **`.124`'s own RtCW config asks for trilinear, so players there get
   bilinear.** That is an image-quality gap to close, and the reason the speed comparison above uses
   `bic` on both sides.

   **What Wicked3D's trilinear is: the chip's LOD dither, not a blend of two levels.** Read from its
   code (`gl/openglv5.dll`, preferred base 0x10000000):
   - `glTexParameter(GL_TEXTURE_MIN_FILTER)` (0x10014027) stores a Glide mip-map mode in the texture's
     record (table 0x100737fc, 372 bytes a texture, field +0x1c). A `*_MIPMAP_LINEAR` filter gets
     `GR_MIPMAP_NEAREST_DITHER` (2), a `*_MIPMAP_NEAREST` one `GR_MIPMAP_NEAREST` (1).
   - The state flush (0x100023ed / 0x100024cd) hands that to `grTexMipMapMode(tmu, mode, FXFALSE)` on
     each TMU. It never sets `lodBlend`.
   - `grTexSource` is always called with `evenOdd = 3` (both level sets), so there is no odd/even
     split.
   - At context creation it calls `grEnable(GR_ALLOW_MIPMAP_DITHER)` (0x10029f1c). Without that call our
     Glide ignores the dither request (`gtex.c`: `if (gc->state.allowLODdither)`).
   - `HKLM\Software\Metabyte` `WickedGL_MipMap_Dither` (0x1002a4c9) chooses the mode. Absent or 0
     dithers trilinear requests only, 1 dithers every mip-mapped filter, and 2 never dithers
     and skips the `grEnable`.

   So each pixel takes one bilinear sample from a level chosen by a dithered LOD, and the visible line
   where the mip level changes becomes a stippled band. Our ICD already makes the same `grEnable` call
   (`fxdd.c`) and would only need the mapping. 3dfx's own SGL ICD did what ours does (`SST_TEX.C`:
   `GL_LINEAR_MIPMAP_LINEAR: /* XXXshui unsupported by sst */` -> `GR_MIPMAP_NEAREST`). **Under
   multi-sample AA the question goes away:** our Glide replaces both modes with its sub-sample LOD
   dither (`FX_GLIDE_LOD_SUBSAMPLE_DITHER`, on by default), which blends two levels in the AA resolve.
   Candidate `RETROGL_TRILINEAR=dither` (ICD 0.1.101-cull2) gives a non-AA trilinear request
   Wicked3D's mode. Its pictures and cost are in [`../trilin/`](../trilin/).
5. **Wicked3D's picture on vcr-kmd is in the corner of a 1152x864 @ 60 Hz screen, and that is
   Wicked3D's own request.** `fbshot/w3d_1024x16/fbshot.png` (`vcrctl fbshot --clut`, 117.8 fps that run)
   shows the game's 1024x768 in the lower-left of a 1152x864 frame. The top 96 rows and the right 128
   columns hold old video memory. `vcrctl info` and `DISPLAYCFG` both read 1152x864x16 @ 60. In the
   ring (`round_rtcw_w3d/ring_cfg5.txt`) every Wicked3D start is RtCW's own `mode 120:
   1024x768x16@100`, then `mode 121: 1152x864x16@60` (`mode 189: 1152x864x32@60` at 32 bpp). At
   800x600 and 640x480, which its table has, it opens them at 60 Hz as well (`mode 78`, `mode 73`),
   where our ICD's sessions run at 100-120 Hz. The reason is in Wicked3D's own code (static reading of
   the DLL; addresses are at its preferred base `0x10000000`):
   - It sizes its Glide window as the larger of the window's client rectangle and the current desktop
     mode (`EnumDisplaySettingsA`).
   - It maps that size to a Glide resolution through a table (`0x10029120`) that has **no entry for
     1024x768, 1280x1024, 1600x1200 or 400x300**.
   - On a miss, the loop at `0x1002ad12` searches upward for the first size the table does have.
     1024x768 becomes 1152x864 (`GR_RESOLUTION_1152x864`).
   - It calls `grSstWinOpen` with `GR_REFRESH_60Hz` written into the call.

   So any Glide that honours the call it is given opens the same screen. Our ICD, in the same boot
   (`fbshot/ours_1024x16/`, 100.8 fps), drives 1024x768 @ 100 Hz edge to edge; the faint dark rows in that
   frame are the read racing the animated menu's flips. The fill work is like-for-like: Wicked3D renders
   the game's 1024x768 viewport and pays for its larger clears. No player sees this picture, because
   the configs choose our ICD.

## Tried, no gain

- `FX_GLIDE_SWAPPENDINGCOUNT=3`: 101.1 against 101.2 at 1024x768 and 105.0 against 104.7 at 640x480.
  Swap depth is not RtCW's limit (research item R5).
- `RETROGL_EAGER_TEX=1`: 100.9 / 100.6 against 100.9 / 100.5 at 16 bpp and 65.9 against 65.6 at 32 bpp.
- `nextdemo quit`: 101.2 with, 101.0 without. Ending the session early does not change the timedemo
  figure; it only keeps the counters and the profile clean.
- Compressed textures: +0.7 fps at 16 bpp and +2.7 at 32 bpp. That is the only setting change worth
  having here.

## Next

- CPU backface culling in the ICD before emit (finding 2), A-B on this demo at 16 bpp.
- A demo-only profile whose idle test can be set tighter than 100 ms, so loading screens drop out of the
  busy samples. Then find what calls `___mingw_pformat` (0.3 %) and what the 6.7 % in `ntdll` is.
- Real trilinear on the V5 when an application asks for it (finding 4), with an fbshot of a mip boundary
  as the quality evidence, A-B'd for its cost.

## Files

- `cells_rtcw*.json` and `run_rtcw*.sh`: each round's cells and the exact command (`v56k_aa_round.py`
  `--cfg 5 --no-reboot`).
- `round_rtcw*/`: per-cell game logs, `results.csv`, `versions.json` (the driver files each title really
  loaded) and the vcr-kmd ring.
- `gs_*.jsonl`: Glide counters (`FX_GLIDE_STATS`, pixel counting off). `prof_*.txt` and `*.report.txt`:
  the ICD profiler's raw output and its report.
- `fbshot/<label>/`: `vcrctl fbshot --clut` captures at the menu after a timed demo, with `run.json`.
  `w3d_fbshot.py` made them (it restores the game's configs and reads them back).
- `fetch_file.py`: downloads a file from the box. `glide3x_h5_094stats.dll` + `BUILT_FROM`: the counting Glide.
