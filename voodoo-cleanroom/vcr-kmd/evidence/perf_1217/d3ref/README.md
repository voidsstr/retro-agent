# DOOM 3 on a full OpenGL, as the reference for the V5's cube maps (2026-12-17, clean-room lane)

Two questions were open after `../../perf_1216/facesky/` and `../d3sky/`, and both needed a picture
of what DOOM 3 *should* draw, which the V5 cannot give:

- **Frame 1700's band.** facesky found a lighter vertical band at the left edge of a glass pane in
  `RETROGL_CUBEMAP=face` and could not tell a cube-face seam from that face's content. It was the
  one thing holding `face` back as 0.1.96's default.
- **`hell1_b`'s red quad**: a uniform (199, 0, 10) quadrilateral over most of d3sky's `hell1_b` sky,
  in every arm and both vertex-buffer settings.

So this folder renders the same frames with a complete OpenGL: Mesa's **llvmpipe** under Wine. It has
real cube maps, with the face chosen per pixel. DOOM 3 runs its own command line on it, and the
results are compared with the V5's frames.

## 1. The harness (`harness/`)

| | |
|---|---|
| image | `harness/Dockerfile`: the fleet's `retro-wine:bookworm` plus the i386 Mesa GL packages, built as `retro-wine-gl:bookworm` |
| Wine | 8.0 (Debian `8.0~repack-4`), 32-bit prefix, Xvfb, `--network none` |
| GL | Mesa 22.3.6 (`libgl1-mesa-dri:i386 22.3.6-1+deb12u2`), llvmpipe (LLVM 15.0.6, 256 bits), "4.5 (Compatibility Profile)" |
| game | DOOM 3 1.3, the staged tree, copied to a local folder and checked by md5 (a run that read it from the NAS died on `Couldn't reopen Z:\d3\base\pak001.pk4`) |
| renderer | `r_renderer arb` - "using ARB renderSystem", the backend DOOM 3 chooses on our ICD ("ARB2 path disabled") |
| vertices | `r_useVertexBuffers 0`, where ICD 0.1.95's default leaves DOOM 3 ("Vertex cache is SLOW") |
| frames | facesky's: demo1, 640x480, `image_useNormalCompression 1`, 21 x (`wait 100`, `screenshot`), so shot *n* is demo frame *n* x 100 |

`harness/run_ref.sh` plays the demo (`ref/ref_640x480_<i>.png` are its 21 frames, index *i* =
frame (*i* + 1) x 100). `harness/run_spots.sh` with `harness/spots.cfg` visits d3sky's five
viewpoints at 1024x768 with `r_skipParticles 1`, as d3sky did. Two reference runs differ by a mean
of 0.062 outside the glass (a few pixels reach 27).

What it took, each of which cost a run:

- **The CD key.** DOOM 3 reads it from `<fs_savepath>/base/doomkey`; without it the main menu asks
  for a key and the timedemo never starts. The harness copies the file inside the container. Nothing
  prints it.
- **Not `s_noSound 1`.** With it DOOM 3 loads no sound samples, and the demo's recorded sound
  commands then read a NULL sample: `idSoundSample::LengthIn44kHzSamples`, `DOOM3.exe+0xe8f40`, a
  crash. The container has no audio device, so DirectSound fails at init and DOOM 3 runs silent.
- **Screenshots from the back buffer read back black**: all 21 of 21 frames had a maximum of 0.
  `r_frontBuffer 1` makes the read see the frame, and the demo runs at 35.1 fps instead of 28.2.
- **But a `map` game drawn into the front buffer stalls after the load.** The main thread sleeps in a
  futex, llvmpipe's threads sit idle, and the display stays on the splash. So the viewpoints run with
  `r_frontBuffer 0` and the X display captured every 5 s (`XCAP=1`), and the 1024x768 client area
  is cut out of the 1280x1024 screen at (7, 45).
- **The cfg's early `wait`s drain while a map loads under Wine.** With one `wait` after `map` the
  shot came from the spawn point, and `god`/`noclip` never printed. Four `wait 300`s fix it.
  `com_fixedTic 1` broke the sequencing outright: the map never loaded.

## 2. Frame 1700's band is content, not a seam

The three panes facesky flagged, defaults (`skip`) and `face` against the reference
(`out/compare_glass.txt`, `out/glass_<frame>.png`; facesky's V5 frames, ICD 0.1.94):

| frame | V5 defaults | V5 face | reference | defaults from reference | face from reference |
|---|---|---|---|---|---|
| 1400 | 10.1 | 20.2 | 24.4 | 14.3 | **4.9** |
| 1500 | 13.0 | 28.5 | 29.6 | 16.7 | **2.5** |
| 1700 | 14.4 | 25.2 | 31.2 | 18.5 | **7.4** |

The first three columns are each frame's mean level in the region. `face` draws the reflection full
OpenGL draws. The defaults leave the panes dark.

**The band is in the reference too** (`out/band_1700.txt`, `out/band_1700_x4.png`). The lighter
columns at x 450-461 are there, with the same steps at x 436 and 450/451 in both. It is the scene.

Over whole frames (`out/compare_frames.txt`):

- Frames 400 and 500 (no glass) are within 0.67 and 0.95 of the reference in both arms.
- `face` is the nearer at 1000-1700; at 1100, 12.2 % of the pixels are nearer by more than 8 levels
  and 0.9 % farther.
- At 600, 800 and 1200 the defaults are the nearer, but only where `face` is *darker*. Face mode cannot
  do that, because its stage only adds light. That is facesky's run-to-run drift between two
  captures.
- 1800-2100 are identical in both arms.

What remains is one strip (`strip_1700.py`, `out/strip_1700.txt`; means over rows 200-329):

- At x 458-470, `face` adds 3.8 to 10.4 levels to the defaults where the reference adds 14.3 to
  21.3 to its no-reflection frame.
- Left of it, x 450-456, the two agree: 8 to 19 against 6 to 19.
- Right of the pane's frame, x 478 on, `face` adds 65-83 % of what the reference does.

These are two V5 captures (defaults and `face`) set against two reference renders. The V5's
cube-set runs (section 4) measure the same thing within one ICD and one frame set.

Section 4 traces the strip to one cube face.

## 3. d3sky's five viewpoints, and `hell1_b`'s red quad

`cmp_spots.py`, `out/compare_spots.txt`, `spots/ref_<spot>.png` (the reference) and
`spots/cmp_<spot>.png` (skip | face | reference). The V5 frames are d3sky's ICD 0.1.95 `skip95` and
`face95`; `delta1_a`'s skip frame is the retest's `skip95d1`. For each viewpoint, the reference is
the display capture nearest the face frame. "Sky" means the pixels where `face` and `skip` differ by
more than 8 levels:

| viewpoint | frame: skip from reference | frame: face from reference | sky share | sky: skip | sky: face |
|---|---|---|---|---|---|
| `hell1_a` | 5.68 | **2.85** | 45.5 % | 9.45 | **4.06** |
| `hell1_b` | 4.91 | **2.01** | 36.9 % | 11.63 | **4.07** |
| `commoutside_a` | 11.49 | **2.06** | 27.0 % | 36.52 | **1.40** |
| `mc_underground_a` | 13.95 | **3.31** | 29.4 % | 37.53 | **1.35** |
| `delta1_a` | 43.26 | **3.86** | 72.6 % | 57.31 | **3.79** |

Every sky `face` draws is the reference's sky, to within 1.35-4.07 levels. `skip` leaves it black,
9-57 levels away.

**The red quad is DOOM 3's own** (`cmp_hell1_b.py`, `out/compare_hell1_b.txt`,
`out/cmp_hell1_b.png`):

- The reference draws it with 341,827 pixels of exactly (199, 0, 10), 341,817 of them where the V5's
  341,843 are.
- Outside it, `face` is 2.0 from the reference and `skip` 8.9.

The material is not named: `r_showSurfaceInfo 1` (`harness/hell1_b.cfg`) put no readable label into
the capture.

## 4. Which cube face, which texel

A reflection's colour mixes the cube's texel with the vertex colour and the destination alpha, so one
frame cannot say which face and texel a pixel read. `harness/mkcubesets.py` builds four replacement
cube sets as a pk4 (`harness/cubesets/zz<set>.pk4`, md5s in `harness/cubesets.md5`), each face
coloured to be read back:

- `faceid`: each face one solid colour (+X red, -X cyan, +Y green, -Y magenta, +Z blue, -Z yellow);
- `uvid`: R = s, G = t inside the face, B = 51 x the face index;
- `black` and `white`: the reflection's zero and its full strength.

DOOM 3's glass adds `src x dst_alpha`, so `(<set> - black) / (white - black)` removes the vertex
colour and the destination alpha (`cubemap_st.py`). A pixel is read only where `white - black` is at
least 12 in every channel and white is not clipped. Both sides run the same frames: the reference
with `ENVSET=<set>` (`cubesets/ref_<set>_640x480_<i>.png`), the V5 with `d3shots_cubesets.py`
(`v5/<tag>_<set>_640x480_<i>.png`, one ICD per tag, untimed, no AA, no reboot).

**The q trap, first.** Without a fix, the reference reads the opposite face wherever q < 0. llvmpipe
divides a cube-map lookup by q (`harness/cubeq.c`, `out/cubeq.txt`: (1, .1, .1) with q = -1 reads
-X), which the spec says it must not. DOOM 3's ARB reflection stage loads the transposed modelview
as the texture matrix, which puts the eye-space world origin into the q row, so q is negative over
much of a reflection. `harness/d3noq.dll` (source `d3noq.c`, built by `mkd3noq.sh`, rebuilt
byte-identical `d9bb4bc1`) zeroes that q row for cube-map draws only. DOOM 3 imports its `gl*`
functions statically, and `r_glDriver` only makes it LoadLibrary the DLL, so the shim hooks the
EXE's import slot for `glDrawElements` (`cubeq.c` case 2 shows each route). Every reference here
was rendered through it; `ref_qdiv/` keeps frame 1700 rendered without it (plain and with each cube set).

**Frame 1700, the glass** (`cmp_cubesets.py`, `strip_lookup.py`; region x 440-500, rows 160-320):
on ICD 0.1.95 the V5 samples the right face at x 448-457, but at x 458-475 it shows **+Y at half
the reference's weight** where the reference shows **-X**: 24.0 against 55.4. Half the weight means
one of two layers is missing. DOOM 3 draws this twosided glass twice, front copy and back copy
(seq 3894 and 3895 among the demo's cube draws), and adds both. The back copy's -X reflection is the
one that never reaches the screen. The next section shows why.

## 5. The missing layer: split pieces fail the depth test (fixed in ICD 0.1.96 and 0.1.97)

`glass.mtr`'s stages, in order: a `heatHaze` on `_currentRender` (which makes the surface
post-process), `makealpha` (writes depth, GL_LEQUAL), then the cube reflection, which DOOM 3 draws
GL_LEQUAL **with depth writes on** (post-process stages keep them). Face mode splits a triangle that
spans faces into pieces, and a piece gets its z from new vertices. Under an exact GL_LEQUAL against
the depth `makealpha` just wrote, a piece that comes out a few steps behind fails. 0.1.94/0.1.95
relaxed a piece (drawn `FXCF_SPLIT_BIAS` nearer, depth writes off) only under GL_EQUAL without
depth writes.

**The replay proves the mechanism.** `d3dump`'s record of the demo (`dumpcube.py`) holds every cube
draw's vertices, matrices and state. `replay_cube.py` feeds draws 3894/3895 through the **true
binner** (`harness/cubereplay.c`: the fork's `fxcube.c`, `fxsetup.c` and Mesa compiled natively, a
Glide recorder) and rasterises both what OpenGL draws and what the binner hands the chip:

| replay | -X px: GL / binner | pixels whose faces differ |
|---|---|---|
| 0.1.95, each draw against the others only (`out/replay1700`) | 3247 / 3247 | 0 |
| 0.1.95, each draw's own triangles first as a depth pass (`--prior`, `out/replay1700p`) | 3247 / 2972 | **275** |
| 0.1.96 (fork `58dc8dc`), `--prior` (`out/replay1700fix`) | 3247 / 3247 | **0** |

**ICD 0.1.96** (fork `58dc8dc`, `../icd096/`): a piece is relaxed under GL_EQUAL (writes on or off)
and under GL_LEQUAL without writes. Under GL_LEQUAL **with** writes and no alpha test or stencil
writes, each split triangle is first drawn **whole, depth only**. This writes the depth the
unsplit triangle would have left; then the pieces are drawn relaxed. An alpha test (it decides
which fragments write) or stencil writes (they would happen twice) keep the exact test, and
GL_LESS is never relaxed. On `.124` (totals of the last context: 72,515 split triangles drawn whole
first) the glass's -X went from 676 px to 1,014 of the reference's 2,506. The gap at x 458-475
stayed.

**The rest is the chip's own setup.** The replay rasterises each piece's z plane exactly. The
chip computes a thin sliver's z gradients in its own fixed point, so across a sliver the plane can
miss the whole triangle's depth by more than 16 steps. The same build with `FXCF_SPLIT_BIAS` 256
(`out/bias256_1700.txt`, a throwaway build, `../icd096/opengl32_retail_v0.1.96_bias256.dll`):

| frame 1700 glass | -X | +Y | -Y | x 458-475: -X share, weight |
|---|---|---|---|---|
| reference | 2506 | 891 | 2652 | 77 %, 55.4 |
| 0.1.95 (bias 16) | 676 | 2346 | 2532 | 4 %, 24.0 |
| 0.1.96 (bias 16) | 1014 | 2048 | 2599 | 17 %, 28.1 |
| 0.1.96, bias 256 | **2487** | **906** | **2647** | **76 %, 54.8** |

`out/glass_1700_white_ref_095_096_b256.png` (the white set: reference | 0.1.95 | 0.1.96 | bias 256)
shows the dark strip narrowing and then gone. `out/bias_1400_ref_16_256.png`: at frame 1400 bias 16
leaves two black wedges in another pane, and bias 256 fills them as the reference does. Across all
21 frames (`out/bias256_sidefx.txt`), bias 256 is brighter than bias 16 only at 1100, 1200, 1400
and 1700. 1400 and 1700 are those panes. 1200 is the 1,360 px by which the two bias-16 runs already
differ (a flickering light), and 1100 is 73 px. No frame shows a reflection through a nearer
surface.

**Bracketed at 64** (`../icd096/opengl32_retail_v0.1.96_bias64.dll`, `6565809f`; `out/bias_1700_1400.txt`
has all five rows for both panes): frame 1700's glass -X **2,303**, x 458-475 weight 50.7; frame
1400's pane +X 3,398 of the reference's 3,412 (bias 16: 2,954, 256: 3,403). 64 closes most of the
gap and 256 the rest, so **ICD 0.1.97 ships 256** (`../icd097/`). How far the chip's error can reach
is not measured beyond these two panes; 256 steps of the 24-bit Z is 1.5e-5 of its range.

**Still open:** at x 448-458 of frame 1700 the V5's t differs from the reference's by about 0.1-0.15
on the same face (`out/strip_lookup_1700_095_vs_096.txt`). That is a texture-coordinate difference,
not depth, and is untouched by the bias.

**Measured per pixel on 0.1.97** (the uvid set `cs97_uvid_*`, captured after the timing run,
09:51-09:55; `out/st_perpixel_1700.txt` for 0.1.96, `out/st_perpixel_1700_097.txt` for 0.1.97). Only
pixels where both sides read the same face are compared, 27,354 at frame 1700:
- **s agrees** (median 0.000 to -0.001 wherever the texture is minified by 2 texels/pixel or less).
- **t is lower on the V5 by about 0.03 everywhere** (median -0.029 to -0.033 at those gradients; on
  -X 0.04 at x 458-474), and by 0.13-0.21 at x 448-454 on -X. So it is not a mip level effect: that
  would move s as well.
- The replay of the binner itself (`out/replay1700fix/replay.txt`) matches OpenGL's (s, t) exactly
  (max |diff| 0.0000 on every face both draw). So the offset arises after the binner: in the face
  texture's upload or its t scale (`fxcube.c` scales by the ordinary 2D `sScale`/`tScale`), or in the
  chip's sampling. Not yet located. A t-only shift of about two texels of a 64-texel face is small
  on the screen, and it is why face mode stays off by default for now.

**Channel or axis?** (`uvidsw`, the uvid set with R and G swapped - `harness/mkcubesets.py`; captured
on `.124` 10:17-10:22, `logs/cubesets_v5_097_uvidsw.log`, `run_cubesets_v5_097.sh` with
`SETS=uvidsw`; `out/st_swap_1700_097.txt`). Over the 27,528 pixels both sides put on the same face:
- uvid (R = s, G = t): V5 minus reference s +0.000, t -0.026;
- uvidsw (R = t, G = s): s -0.024, t -0.000.
**The frame-wide offset follows the GREEN CHANNEL, not the t axis:** the coordinates are right; the
V5 returns green about 2.5 % of full scale low. Since DOOM 3 uploads its images S3TC-compressed
and the ICD stores those as FXT1 (`RETROGL_TEXCOMPRESS=game`, the default), the compressed store is
the first suspect; it would tint every compressed texture, not only the glass. Being tested with
`RETROGL_TEXCOMPRESS=0` (`run_uvid_nocomp.sh`).
**The large error at x 448-455 on -X does follow the axis:** t -0.156 with uvid, -0.028 (only the
green part) with uvidsw.

**Settled: it is all the FXT1 store** (`run_uvid_nocomp.sh`: uvid, white and black again with
`RETROGL_TEXCOMPRESS=0`, 10:24-10:39, `logs/uvid_nocomp_097.log`, tag `cs97nc`;
`out/st_nocomp_1700_097.txt`). Over 27,336 pixels:
- textures stored as FXT1 (the default): median s +0.000, t -0.026;
- stored uncompressed: s +0.004, **t +0.000**; and at -X x 448-455 t -0.157 becomes **-0.006**.
Face mode's coordinates are right, including at the face edge. The whole offset was Mesa 6.2's FXT1
encoder (`texcompress_fxt1.c` MIXED0): it chooses a block's endpoints along the one channel that
varies most (ties go to red), truncates them to 5 bits, and on this face returns green constant
down each 4-texel column (host round trip: green -5.35/255 mean, red -0.45). That loss is not
specific to face mode: it hits every FXT1-compressed texture. A better encoder is in progress
(fork branch `retro3dfx-098-fxt1`), and face mode is a candidate for DOOM 3's default in the same
release.

**The release, on `.124`** (`../icd097/opengl32_retail_v0.1.97.dll`, `bfe7079f`; `run_cubesets_v5_097.sh`,
tag `cs97`; `out/verify_097.txt`): totals of the last context 160,549 split batches drawn LEQUAL 256
steps nearer, 72,515 split triangles drawn whole first. Frame 1700's glass -X **2,592** of the
reference's 2,506 (x 458-475 weight 56.1 against 55.4); frame 1400's pane +X 3,403 of 3,412. On the
white set, 0.1.97 is brighter than 0.1.96 at the two panes (frames 1400, 1700) and at frames 200 (519
px) and 1300 (5,111 px). Both of those are lighting, not glass: at 1300 the whole back room is lit in
this run and dark in the two before it, the flickering lights that already made two bias-16 runs
differ by 1,360 px at frame 1200.

## Files

- `harness/`: `Dockerfile`, `run_ref.sh`, `run_spots.sh`, `spots.cfg`, `hell1_b.cfg`, `mkcubesets.py`,
  `cubesets/zz<set>.pk4` and `cubesets.md5`; `cubeq.c` + `run_cubeq.sh` (llvmpipe's q division);
  `d3noq.c`/`.def`/`.dll` + `mkd3noq.sh` (the q-row shim); `cubereplay.c` (the true binner, natively).
- `ref/`: the 21 reference frames. `cubesets/ref_<set>_640x480_<i>.png`: the reference with each cube
  set, frame indices 5, 9, 10, 13, 14 and 16 (frames 600, 1000, 1100, 1400, 1500, 1700).
  `ref_qdiv/`: frame 1700 without the shim.
- `spots/`: the five viewpoint references and their skip | face | reference sheets.
- `cmp_glass.py`, `cmp_frames.py`, `band_1700.py`, `strip_1700.py`, `cmp_spots.py`,
  `cmp_hell1_b.py`, `cubemap_st.py`, and their outputs in `out/`.
- `logs/`: DOOM 3's `qconsole.log` for the demo, the faceid demo and the viewpoints.
- `d3shots_cubesets.py`, `run_cubesets_v5.sh`, `run_cubesets_v5_096.sh`, `_096b256.sh`, `_096b64.sh`,
  `_097.sh`, `v5/` (the V5's cube-set runs, tagged `cs95`, `cs96`, `cs96b256`, `cs96b64`, `cs97`).
- `cmp_cubesets.py`, `strip_lookup.py` (the face and texel per pixel; `V5TAG` picks the run),
  `dumpcube.py` + `replay_cube.py` (section 5's replay; `out/replay1700*`).

**The new FXT1 encoder on the card (0.1.98-fxt1test, fork `retro3dfx-098-fxt1` `5dbd112`, DLL
`44e5ba3d`; `run_uvid_fxt1e.sh`, 11:16-11:32, tag `cs98e`; `out/st_fxt1e_1700_098.txt`).**
Measured over 27,296 pixels, with textures stored as FXT1 as by default:

| | median s | median t | mean \|dt\| | -X x 448-455 t |
|---|---|---|---|---|
| 0.1.97, Mesa 6.2 encoder | +0.000 | -0.026 | 0.073 | -0.157 |
| 0.1.97, uncompressed | +0.004 | +0.000 | 0.076 | -0.006 |
| 0.1.98-fxt1test, new encoder | +0.000 | **+0.000** | **0.051** | -0.024 |

The bias is gone. The edge error is down to a sixth of 0.1.97's. The mean error is lower even than
the uncompressed run; that comparison mixes runs, so read it as "at least as good". What remains is
the load-time cost of a slower encoder (`../icd098/`).
