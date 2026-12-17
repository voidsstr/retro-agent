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

<!-- filled in from the V5 runs -->

## Files

- `harness/`: `Dockerfile`, `run_ref.sh`, `run_spots.sh`, `spots.cfg`, `hell1_b.cfg`, `mkcubesets.py`,
  `cubesets/zz<set>.pk4` and `cubesets.md5`.
- `ref/`: the 21 reference frames. `cubesets/ref_<set>_640x480_<i>.png`: the reference with each cube
  set, frames 1400-1700.
- `spots/`: the five viewpoint references and their skip | face | reference sheets.
- `cmp_glass.py`, `cmp_frames.py`, `band_1700.py`, `strip_1700.py`, `cmp_spots.py`,
  `cmp_hell1_b.py`, `cubemap_st.py`, and their outputs in `out/`.
- `logs/`: DOOM 3's `qconsole.log` for the demo, the faceid demo and the viewpoints.
- `d3shots_cubesets.py`, `run_cubesets_v5.sh`, `v5/` (the V5's cube-set runs).
