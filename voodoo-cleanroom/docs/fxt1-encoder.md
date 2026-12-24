# FXT1 encoder (ICD 0.1.98, clean-room lane)

**Status (2026-12-24): on `.124` since 2026-12-17, in every ICD since 0.1.98.**
The change is fork `retro3dfx-gl` branch `retro3dfx-098-fxt1` (`5dbd112` on
0.1.97 `972c3b9`); with the build tag `c52be77` it went into fork master. It ran
on `.124` on 2026-12-17 (`vcr-kmd/evidence/perf_1217/icd098/`): the test build
`44e5ba3d` in one cfg 5 boot against 0.1.97, then the release `c5816ebb` (fork
master `c52be77`), which became the system ICD at 12:51. On the card the glass t
bias went from -0.026 to 0.000, and speed and load time stayed 0.1.97's
("Speed" below; `CHANGELOG.md`, 0.1.98). The fork refs read on 2026-12-24 have
`5dbd112` in master's head `0faa1de` (0.1.100, `.124`'s system ICD `aa5b20e2`
since 2026-12-20) and in every later release branch: `retro3dfx-0104` `372aa8a`,
`retro3dfx-0105` `b42ed8d`, `retro3dfx-0106` `88d45a2` and `retro3dfx-0107-nv10`
`6406e7a`. 0.1.106-quality (`retro3dfx-0106-quality` `455aae9`) also fixes the
FXT1 fetch row, the block-rounded width in every texel fetch; its gate passed on
2026-12-23 and it is not deployed (`README.md` §15.1).

*As first written (2026-12-17):* fork `retro3dfx-gl` branch `retro3dfx-098-fxt1`
(`5dbd112` on 0.1.97 `972c3b9`). Measured on the host only; not yet run on
hardware. Test DLL: `voodoo-cleanroom/out/opengl32_retail_v0.1.98-fxt1test.dll`
(md5 `44e5ba3d5d10f77c7316c4dc979566a0`, 2,883,590 bytes; built with
`build-mesafx-retail.sh` in a scratch copy, so `.buildnum` was not bumped).
Against a 0.1.97 build made the same way it has the same imports (190) and
exports (967), 0 SSE2+ instructions (`tools/pe_compare.py`), and no new
compiler warning.

## What was wrong

The ICD stores every S3TC request as FXT1 (`RETROGL_TEXCOMPRESS=game`, the
default), and under `force` every plain RGB/RGBA level too. The encoder is
Mesa 6.2's (`src/mesa/main/texcompress_fxt1.c`). For an opaque block it uses
MIXED0: two 4x4 microtiles, each with two RGB endpoints and four levels
(the endpoints and the 1/3 and 2/3 points). Mesa picked each microtile's endpoints like this:

* the texels with the lowest and highest value in **one** channel, the one
  with the largest variance (`fxt1_variance`);
* **truncated** to 5 bits (`>> 3`);
* indices from a projection onto that line, not from the decoded palette.

A microtile whose colour changes in two channels at once (any 2D gradient)
loses the second channel. The d3ref uvid face (R = column ramp, G = row
ramp) came back with G constant down each 4-texel column (in 0/4/8/12, out
0/0/0/0): mean G error -5.35 of 255. On `.124` that was DOOM 3's -0.026
green bias on its cube faces. The truncation also left every real texture
1 to 2.5 levels dark in R and B.

## The new encoder (`fxt1e_*`, between `FXT1E-BEGIN` and `FXT1E-END`)

For each microtile (MIXED) or each 8x4 block (HI):

1. **Endpoints on the principal axis.** The encoder computes the covariance
   of the texels' colours from exact integer sums. It finds the main axis
   with four power iterations, starting from the column of largest variance.
   The endpoints are the extreme projections on that axis, clamped to 0..255.
2. **Rounded, not truncated.** Each endpoint takes the code that the decoder
   expands nearest to it (`_rgb_scale_5` / `_rgb_scale_6`). MIXED0 green
   has 6 bits. The green-LSB rule says col1's LSB is `glsb` and col0's is
   `glsb ^ (the first texel's index >> 1)`. The encoder meets it exactly:
   when the bit is wrong, it swaps the endpoints and inverts the indices
   (t -> 3-t). The decoded palette is the same either way. MIXED1 keeps its
   5:6 green: col0 has 5 bits there.
3. **Indices from the decoded palette.** Each texel takes the nearest of the
   decoded levels. The levels use the decoder's own integer arithmetic:
   `LERP(3,...)`, MIXED1's `(a+b)/2`, `LERP(6,...)`. HI projects onto its
   7 levels and then compares the nearest one with its two neighbours.
4. **One refinement pass.** The encoder refits the endpoints by least squares
   from those indices. It then tries a +-1 code change per channel, which is
   exact because the error separates by channel once the indices are fixed.
   Then it picks new indices. The result is kept only if the error drops. A
   fit whose error is already 1 or less per texel skips this pass.
5. **The mode is chosen per block,** by the lowest decoded error:
   * an opaque block: MIXED0, HI or CHROMA.
     * HI is one 7-level line over all 32 texels. It is tried when MIXED0
       leaves a summed squared error above 64. Its refinement runs only if
       its first fit comes within 1.5x of the MIXED0 error.
     * CHROMA is four free 5:5:5 colours. It is tried only on a block of at
       most four distinct colours, where it is exact up to the rounding.
   * a block with transparent-black texels: MIXED1 or HI.

**What stays as it was:**

* **The alpha semantics.** Transparent black (all four bytes 0) stays
  transparent black. Every other texel of these modes decodes opaque.
* **True-alpha blocks.** A block with any texel below `255 - ALPHA_TS` still
  goes to Mesa's ALPHA1 encoder, and the output is byte-identical (the
  `rgba_truealpha` row below).
* **All-transparent blocks.** These still get Mesa's exact bytes.
* **The decoder.** It is not touched.

**Switch:** `RETROGL_FXT1ENC` is read once from the process environment.
It is case-insensitive and ignores blanks.

* `mesa` gives Mesa's encoder, with output byte-identical to 0.1.97.
* `fast` skips the refinement and HI.
* Anything else, or unset, runs the full encoder.

`-DFXT1_MESA_ENCODER` builds Mesa's encoder only.

The block is C89 and float-only, with no sqrt, so it needs no SSE2. It is
64-bit clean: the block is assembled in 32-bit words and stored byte by
byte. That is what lets the host test compile it verbatim.

## Metrics (host, 2026-12-17)

**How this was measured:**

* Both encoders are the same fork file, built i686 with the ICD's flags
  (`-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse`) and run
  under `retro-wine:bookworm`.
* Both are decoded by Mesa's decoder.
* Each error is decoded minus source, in levels of 255.
* PSNR is over RGB.
* The real textures were read **read-only** from the share:
  * DOOM 3: `pak002.pk4` and `pak004.pk4`;
  * Quake III: `baseq3/pak0.pk3`.
* Images larger than 1 Mpix were scaled to 1024 wide (cyberdemon 2048 ->
  1024, hellsky2 -> 1024x636).
* RGB input.

Reproduce with `bash voodoo-cleanroom/tools/fxt1bench/run.sh <outdir>`. The
raw output of this run is in `voodoo-cleanroom/tools/fxt1bench/results-2026-12-17/`.

| image | size | mean signed R / G / B old | new | RMSE R / G / B old | new | PSNR old | new | encode ms/Mpix old | new | factor |
|---|---|---|---|---|---|---|---|---|---|---|
| uvid64 | 64x64 | -0.45 / -5.35 / -2.00 | -0.14 / +0.08 / -2.00 | 2.77 / 7.07 / 2.00 | 2.76 / 3.95 / 2.00 | 35.00 | **38.55** | 4.0 | 48.9 | 12.31 |
| grad_rgb_diag | 256x256 | +0.00 / +0.00 / -0.78 | -0.15 / -0.20 / -0.19 | 3.14 / 1.48 / 2.99 | 1.35 / 1.09 / 1.26 | 39.68 | **46.30** | 3.9 | 42.3 | 10.87 |
| grad_grey_h | 256x256 | +0.00 / +0.00 / +0.00 | -0.43 / -0.45 / -0.43 | 3.14 / 1.48 / 3.14 | 1.07 / 0.82 / 1.07 | 39.49 | **48.20** | 3.9 | 48.9 | 12.42 |
| grad_bilinear | 256x256 | -1.85 / +0.00 / -0.15 | -0.04 / -0.15 / -0.12 | 3.25 / 1.48 / 2.89 | 1.26 / 1.17 / 1.40 | 39.65 | **45.98** | 4.1 | 44.0 | 10.80 |
| noise_full | 256x256 | -0.14 / -0.65 / -0.89 | +0.00 / -0.00 / -0.00 | 66.90 / 66.97 / 67.56 | 52.41 / 52.35 / 52.40 | 11.59 | **13.75** | 4.9 | 63.2 | 12.96 |
| grad+noise8 | 256x256 | -0.66 / -0.23 / -1.43 | +0.18 / +0.05 / -0.47 | 2.89 / 1.85 / 2.37 | 1.85 / 1.55 / 1.59 | 40.50 | **43.68** | 4.8 | 59.3 | 12.47 |
| rgba_cutout | 256x256 | +0.00 / -0.09 / +1.50 | -0.16 / -0.09 / +0.70 | 2.72 / 1.96 / 1.73 | 1.19 / 1.11 / 1.57 | 41.37 | **45.79** | 3.9 | 38.6 | 9.88 |
| rgba_truealpha | 256x256 | +0.00 / -0.01 / +1.99 | +0.00 / -0.01 / +1.99 | 3.14 / 3.15 / 2.00 | 3.14 / 3.15 / 2.00 | 39.13 | **39.13** | 5.8 | 5.7 | 0.99 |
| d3_cyberdemon | 1024x1024 | -1.72 / -0.80 / -1.90 | -0.06 / -0.07 / -0.05 | 4.15 / 3.05 / 3.99 | 2.59 / 2.22 / 2.47 | 36.63 | **40.42** | 4.6 | 59.5 | 12.87 |
| d3_deadimp_d | 256x256 | -2.03 / -0.91 / -2.37 | -0.20 / -0.14 / +0.08 | 4.23 / 3.05 / 4.10 | 2.54 / 2.13 / 2.30 | 36.47 | **40.79** | 4.7 | 60.9 | 13.04 |
| d3_deadimp_local | 256x256 | -0.02 / -0.04 / -1.69 | -0.04 / -0.04 / +0.04 | 13.31 / 12.44 / 11.32 | 9.67 / 9.48 / 7.89 | 26.28 | **29.00** | 4.6 | 55.1 | 12.02 |
| d3_r2panel_d | 128x256 | -1.44 / -0.98 / -3.06 | -0.02 / -0.05 / -0.06 | 6.00 / 4.03 / 6.59 | 4.29 / 2.80 / 3.96 | 33.09 | **36.67** | 4.7 | 60.3 | 12.86 |
| d3_bluetex1a | 256x256 | -1.01 / -0.77 / -2.33 | -0.04 / -0.04 / -0.05 | 5.35 / 3.91 / 5.18 | 3.82 / 2.82 / 3.37 | 34.40 | **37.60** | 4.7 | 62.6 | 13.42 |
| d3_hellsky2 | 1024x636 | -1.46 / -0.59 / -1.02 | -0.14 / -0.10 / -0.13 | 3.05 / 1.51 / 2.07 | 1.44 / 1.05 / 0.99 | 40.89 | **46.72** | 3.6 | 33.5 | 9.21 |
| q3_basewall01 | 256x256 | -1.92 / -0.68 / -2.07 | -0.01 / -0.16 / +0.08 | 5.16 / 4.20 / 5.04 | 3.03 / 2.76 / 2.92 | 34.47 | **38.86** | 4.7 | 61.5 | 13.13 |
| q3_atech1_a | 256x256 | -2.49 / -1.05 / -1.38 | -0.20 / -0.26 / -0.01 | 9.48 / 7.24 / 8.01 | 6.26 / 4.81 / 5.83 | 29.75 | **33.06** | 4.5 | 59.6 | 13.28 |
| q3_shinymetaldoor | 512x512 | -1.74 / -0.67 / -1.83 | -0.19 / -0.08 / +0.03 | 5.36 / 4.07 / 5.08 | 3.44 / 2.86 / 3.33 | 34.38 | **37.98** | 4.7 | 62.0 | 13.20 |

**Summary over the nine game textures:**

| setting | mean PSNR | gain over Mesa | encode time per Mpix | time vs Mesa |
|---|---|---|---|---|
| Mesa (`RETROGL_FXT1ENC=mesa`) | 34.04 dB | - | 4.5 ms | 1x |
| new encoder, full (the default) | 37.90 dB | +3.86 dB (range +2.72 to +5.83) | 57 ms | **12.6x** |
| `RETROGL_FXT1ENC=fast` | 36.04 dB | +2.00 dB (range +0.79 to +3.79) | 15.7 ms | **3.5x** |

The mean signed error per channel was -1.0 to -2.5 with Mesa's encoder. With
the new one it is within 0.26 on every game texture.

**Speed.**

* These times come from the host's CPU under wine, not from `.124`'s Athlon
  XP 2400+. Only the factor (about 12.6x Mesa's) carries over.
* DOOM 3 compresses at load, so its load time grows by about that factor of
  Mesa's FXT1 encode time. That is the encode share only, not the whole load.
  On the box (2026-12-17, `vcr-kmd/evidence/perf_1217/icd098/`, one boot) DOOM
  3 loaded in 102-111 s against 0.1.97's 96-114 s, and Quake III in 32 s against
  31 s.
* If the load time hurts, `RETROGL_FXT1ENC=fast` keeps about half the gain at
  3.5x.

**What each step gave.** These were measured natively on the host with the
same code, over the nine textures:

| encoder | gain | time vs Mesa |
|---|---|---|
| principal axis + rounding + decoded indices, MIXED only | +1.97 dB | 3.6x |
| + one refinement pass | +2.84 dB | 7.0x |
| + HI | +3.87 dB | about 13x |
| a second refinement pass | +0.07 dB | +30% time, not kept |
| general CHROMA k-means | +0.05 dB | about 7x more, so CHROMA is limited to blocks of four colours or fewer |

**What the new encoder does not fix:**

* **A constant channel that is not a 5-bit level.** The uvid face's B is 51,
  and the nearest 5-bit level is 49, so B stays at -2.00. A lerp level could
  hit 51 only for texels whose index the other channels already decide.
* **True-alpha blocks.** They still use Mesa's ALPHA1, which truncates; see
  `rgba_truealpha`. Improving it is possible but was left alone here so that
  the alpha output stays byte-identical.

## Checks

* **The host pin matches the fork's i686 build.**
  `tests/native/fxt1_mesa_pin.h` holds Mesa's decoder and its old MIXED0,
  made 64-bit clean (`tools/fxt1bench/xcheck.c`):
  * the pin's decoder agrees on 204,800 random blocks of every mode;
  * the pin's old encoder writes the same bytes as the fork's on every test
    texture when built with the same FP flags (with x87 it differs only at
    index rounding ties);
  * the new encoder's output decodes the same through both decoders.
* **`tests/native/test_fxt1_encoder.c`** (8 checks) runs on the verbatim pin
  `tests/native/fxt1e_pin.h`:
  * the uvid bias is under 1.0 in R and G, and Mesa's encoder fails the same
    bound at -5.35;
  * G RMSE and PSNR improve, and a bilinear gradient gains at least 3 dB with
    no channel biased;
  * on 4,000 random blocks, the error every mode function reports equals what
    Mesa's decoder decodes;
  * the transparent-black semantics hold;
  * true alpha is refused (left to ALPHA1), and an all-transparent block gets
    Mesa's bytes;
  * the green-LSB swap decodes right.

  Three seeded mutations fail it: no swap, a wrong alpha bit, a wrong colour
  field.
* **`tests/python/test_fxt1_encoder_pin.py`**: the pin equals the fork's
  block whenever a clone that carries it is present.
* **`tests/python/test_icd_fxt1_codec_host.py`** (0.1.92) still passes when
  built from this branch.
