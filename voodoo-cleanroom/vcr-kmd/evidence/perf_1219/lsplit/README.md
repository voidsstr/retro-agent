# ICD candidate `RETROGL_LIGHTSPLIT` on `.124` (2026-12-19, clean-room lane)

ICD work-queue item B1, step 2: the driver change. Step 1 was the host model,
`tests/native/test_d3_lightterm_split.c` (commit `fcfc4b53`).

**The defect.** In `RETROGL_DOT3=vertex` (the default), DOOM 3's light term max(0, n·l) is computed
once per vertex from the normalisation cube. The chip interpolates that term linearly across the
triangle, while full OpenGL normalises the light vector per pixel. On a big wall near a light, the
two part: the host model reads 0.727 of the reference over the lit area, and DOOM 3 on the V5
read 0.73 / 0.93 / 0.85 at three lit spots.

**The change.** Fork `retro3dfx-gl` branch `retro3dfx-0100-lightsplit`, commit `0f9ba30` on 0.1.99
(`7018a68`). `fxlsplit.h` holds the decisions and `fxlsplit.c` the driver glue. Each edge of a
vertex-mode DOT3 triangle is judged from its own two vertices. It is cut at its screen midpoint
when it is 8 px or longer and either the two terms differ by more than 0.25 or the term at the
midpoint is more than 0.05 off their mean. Cutting goes two levels at most, and the triangle
across the edge decides alike, so there are no T-junctions. Each new vertex gets the term of its
own (perspective-correct) light vector, and so does each clip vertex.

Only a draw that is cut leaves the fast path. A cut triangle is drawn whole first, then its pieces
over it: LEQUAL, 256 depth steps nearer (`FXCF_SPLIT_BIAS`), depth writes off, as the face
binner's split pieces are. These draws are refused and drawn as 0.1.99 drew them: a blend that
reads the destination, an alpha test, a stencil write, a depth test the pieces could change, and
multipass. `RETROGL_LIGHTSPLIT=0` is 0.1.99.

Test build `opengl32_retail_v0.1.100ls1.dll`, md5 `684ac267`, stamped `[voodoo-cleanroom
0.1.100-lsplit1]`. Tests: `tests/native/test_icd_lightsplit.c` (9) runs the decisions;
`tests/python/test_icd_lightsplit_source.py` (11) ties them to the fork's source.

## How it was run

`run_lsplit.sh`, cfg 5 (4 chips, no AA), 32 bpp, vsync off, one clean `safe-reboot.py` boot:

- **round A** (`round_ls/`): this DLL as the system ICD. DOOM 3 640x480 bump A-B-A-B with the
  switch at 0 and 1, then 1024x768 A-B. Every DOOM 3 arm runs
  `image_useNormalCompression 1`, `RETROGL_DOT3PAL=fast` and `RETROGL_TNL_REUSE=0`, and states
  the switch. Quake III and Quake II run one cell each; the switch cannot reach them.
- **d3**: `d3shots_ls.py` captures DOOM 3 demo1 frames 300, 600 ... 2100 with the switch at 0 and
  at 1, keeping `C:\retrogl.log`. Its `lightsplit totals:` line counts what was cut.
  `cmp_ls.py` compares both arms with the llvmpipe reference
  (`../../perf_1217/d3ref/ref`) and writes `sheets/`.
- **round B** (`round_099ref/`): 0.1.99 (`b28e5e02`) in the same boot for Quake III and Quake II,
  as the games' `retrogl.dll` (it does NOT put 0.1.99 back as the system ICD - see the verdict).

## Results - revision 1: it cut nothing

DOOM 3 timedemo demo1, fps (2,148 frames):

| cell | switch | 640x480 | 1024x768 |
|---|---|---|---|
| warm-up | 1 | 11.8 | |
| A | 0 | 12.0 | 9.5 |
| B | 1 | 12.0 | 9.5 |
| A | 0 | 12.1 | |
| B | 1 | 12.0 | |

Quake III and Quake II, 1024x768x32, same boot (the switch cannot reach them): Quake III 134.1
(warm-up) and 134.2 against 0.1.99's 133.4 and 133.9; Quake II 170.9 and 173.4 against 170.5 and
173.6. The bench names this build `voodoo-cleanroom unknown` in its rows: its version reader takes
only a numeric `0.1.N` stamp, so the md5 above is the build's name.

**The counters say why.** `shots/ls1_retrogl.log`, the last `lightsplit totals:` line (the counters
are per process; DOOM 3 closes two contexts at start-up before the one that plays the demo):

    0 vertex-mode DOT3 draw(s) cut where their light term needed it, 905207 drawn as 0.1.99 drew them
    (a blend or alpha test, a stencil write, a depth test the pieces could change, a multipass)

Every DOT3 draw was refused for its blend. DOOM 3's ARB bump pass (`RB_ARB_DrawInteraction`) is
`GL_DST_ALPHA, GL_ZERO` with only the alpha written: it multiplies the falloff the pass before it
stored in the destination alpha. Revision 1 drew a cut triangle whole and then its pieces over it,
which is right only for a draw that overwrites, so it refused every blend that reads the destination,
and its comment had assumed the bump pass was `ONE, ZERO`.

Frames (`cmp_ls1.txt`, `sheets/cmp_*.png`; lit = the shot's brightness over the reference's lit
pixels, 1.0 = the reference). With nothing cut, the two arms are the same build: frames 600, 1200
and 1500 differ by run-to-run drift (a light's flicker, the timedemo's frame timing), and nothing
anywhere is a speck:

| frame | lit, switch 0 | lit, switch 1 | pixels changed > 8 | specks |
|---|---|---|---|---|
| 300 | 0.705 | 0.704 | 0.00 % | 0 |
| 600 | 0.688 | 0.322 | 25.59 % | 0 |
| 900 | 0.878 | 0.879 | 0.00 % | 0 |
| 1200 | 0.877 | 0.868 | 3.21 % | 0 |
| 1500 | 0.860 | 1.060 | 4.28 % | 0 |
| 1800 | 0.616 | 0.616 | 0.00 % | 0 |
| 2100 | 0.738 | 0.738 | 0.00 % | 0 |

**Verdict: rejected as a no-op.** Round B staged 0.1.99 only as the games' `retrogl.dll` (the bench
stages no system ICD for Quake III / Quake II), so the run left `684ac267` as the box's system ICD;
0.1.99 was put back by hand after the run (UPLOAD, read back `b28e5e02`). `run_lsplit2.sh` ends with
`restore_icd.py` for that.

A second defect, latent because nothing was cut: Mesa 6.2's clipper rebuilds every clipped
primitive's new vertices from `VB->Count` (`t_vb_cliptmp.h`, `LastClipped = Count`). Revision 1 kept
a clipped polygon's pieces in a batch drawn later, so they would have drawn the NEXT clipped
primitive's vertices.

## Revision 2: every pixel drawn once

Fork commit `b102002` (on revision 1), test build `opengl32_retail_v0.1.100ls2.dll`, md5 `725ed4b5`,
stamped `[voodoo-cleanroom 0.1.100-lsplit2]`.

- **No underlay.** A triangle is drawn whole or as its pieces, never both, so any blend is right.
- **Only an edge two triangles share is cut.** The draw's triangles are gathered (up to 512) and their
  long edges filed in an edge set. An edge is cut only when exactly one triangle runs it each way
  round, both facing the same way and both at least 2 px high over their longest edge. The chip
  rounds a midpoint off the edge's line; across a shared edge the other triangle rounds the same
  midpoint, so the pixels in between only change hands. Outline and silhouette edges, an edge two
  triangles run the same way (a fin, a doubled face) and a thin triangle's edges stay whole.
- **The refusals** are the walk count (two-sided stencil, colour sum), the depth plan (now also
  `GL_ALWAYS` with depth writes), colour writes, alpha test and the arrays. The blend is not asked.
- **Clip vertices are copied** out of the VB as their polygon arrives.
- **The totals line** names each refusal reason and counts the set's shared and outline edges.

Host proof, `tests/native/test_icd_lightsplit.c` (11 tests): a model of the chip's rasterizer (1/16 px
vertices, pixel centres, the top-left rule) over a warped mesh and 189 lights counts 0 pixels covered
differently in one set, in two sets, with culling off and with doubled triangles. Revision 1's rule
gives 219, a rule blind to facing 7, and one that does not count filings 78. Nine header mutations
each fail it; 19 source mutations each fail `tests/python/test_icd_lightsplit_source.py` (13 tests).

`run_lsplit2.sh` runs the same gate on the same cells (`round_ls2/`, `shots/ls2_*`,
`round_099ref2/`) and ends with `restore_icd.py`, which puts 0.1.99 back as the system ICD.

### Revision 2's results: a better picture, 11.7 % slower

One clean cfg 5 boot, 18:06-19:02.

| cell | `RETROGL_LIGHTSPLIT=0` | `=1` | change |
|---|---|---|---|
| DOOM 3 640x480x32, A-B-A-B | 12.0, 12.0 | 10.6, 10.6 | -11.7 % |
| DOOM 3 1024x768x32 | 9.5 | 9.0 | -5.3 % |
| Quake III 1024x768x32 | 0.1.99: 133.4, 133.8 | 133.0, 133.8 | 0 |
| Quake II 1024x768x32 | 0.1.99: 170.1, 172.6 | 170.3, 173.1 | 0 |

The `lightsplit totals` line of the switch-1 picture run (`shots/ls2_1_retrogl.log`, demo1 to frame
2100) shows the cut reaching DOOM 3 this time:

- 905,027 vertex-mode DOT3 draws cut, none refused for any reason;
- 26,266,504 triangles in 909,088 edge sets (29 a set), long edges 16,552,988 shared and 23,236,659
  outline;
- 4,051,156 triangles (15 %) cut into 14,011,542 pieces, with 9,960,386 midpoint vertices; 349,878
  piece batches drawn relaxed; 5,159,908 clip vertices given their own term; 0 triangles the gather
  could not hold.

So the chip draws about 38 % more triangles. The loss is 11 ms a frame at 640x480. Spread over the
12,200 triangles a frame these draws carry (26.3 million over the timedemo's 2,148 frames), that is
about 0.9 us a triangle. On the host, revision 2's decision alone costs 8-37 ns a triangle, against
0.2-0.5 ns for 0.1.99's pointer loop (`fx_render_triangles_elts_batched`; table below). On a
Pentium III that is likely most of the 0.9 us, with the extra pieces the smaller part; revision 3's
gate profiles both switch positions to measure it. The loss is half as large at 1024x768, likely
because the chip's longer fill hides more of the CPU work.

`cmp_ls2.txt` (`cmp_ls.py shots ../../perf_1217/d3ref/ref ls2_0 ls2_1 cmp2_`), against the llvmpipe
reference:

| frame | mean difference, 0 -> 1 | lit area, 0 -> 1 | changed | specks |
|---|---|---|---|---|
| 300 | 6.53 -> 5.35 | 0.706 -> 0.798 | 13.73 % | 0 |
| 600 | 6.75 -> 12.00 | 0.687 -> 0.308 | 26.21 % | 0 |
| 900 | 5.00 -> 4.30 | 0.879 -> 0.909 | 4.84 % | 0 |
| 1200 | 4.32 -> 3.34 | 0.892 -> 0.889 | 11.15 % | 0 |
| 1500 | 2.70 -> 4.19 | 0.904 -> 0.889 | 11.86 % | 0 |
| 1800 | 8.85 -> 8.54 | 0.616 -> 0.637 | 0.99 % | 0 |
| 2100 | 7.04 -> 6.05 | 0.738 -> 0.812 | 8.62 % | 0 |

Revision 1 is the control for drift: it cut nothing, yet frames 600, 1200 and 1500 changed by 25.59,
3.21 and 4.28 % between its two runs (the capture lands on a slightly different moment). On the four
frames that did not drift - 300, 900, 1800, 2100 - revision 2 is closer to the reference on every
one, in mean difference and in lit area, with no specks. `sheets/cmp2_300.png` and `cmp2_2100.png`
show the floor and the left wall brighter, as the reference has them, and no seam, crack or bleed.

**Verdict: the picture is better and the cost is too high.** Kept as the design; revision 3 is the
same cut for less.

## Revision 3: the same cuts for less

Fork commit `0b1b4e1` (on revision 2), test build `opengl32_retail_v0.1.100ls3.dll`, md5 `4178176f`,
stamped `[voodoo-cleanroom 0.1.100-lsplit3]`. It cuts exactly what revision 2 cuts and does less to
prove it:

- **Only a candidate edge is filed or asked about** (`fxls_edge_cand`): a long edge whose light
  vectors part by more than 0.09604 rad. Along an edge the light vector stays a positive mix of its
  ends, and the term moves no faster than the direction turns. So the midpoint's term lies within
  theta/2 of the ends' mean, plus 1/510 for the bytes. A narrower edge can pass neither
  `FXLS_SPREAD` nor `FXLS_RISE`. The test is square-root free; vectors of no length, and ones long
  enough to overflow the products, are always asked about.
- **Triangles are sorted as they arrive.** The long edges come from the positions first; the light
  vectors are read only when one is long. A triangle with no candidate edge, or no area, goes
  straight to the draw's own batch: nobody cuts it, and it changes no neighbour's cut.
- **The decide reuses the gather's work**: its candidates and facing, and each shared edge's midpoint
  term, computed once and kept in the edge's slot for the triangle across. A slot holds key,
  generation, term and flags together, so a probe reads one cache line.

Host proof, `tests/native/test_icd_lightsplit.c` (14 tests). Revision 2's filing and decisions are
kept in the test as the reference. Over 600 random meshes (cells 5-120 px, light vectors turned per
vertex like a curved surface's, perspective, folds, doubled, empty and thin triangles) and 183,634
triangles, revision 3's pieces are revision 2's byte for byte, 18,392 cut. 48 % of the triangles go
straight to the own batch, and the set holds 210,012 edges where revision 2 filed 483,672. The filter
never refuses an edge the full test cuts over 400,000 edges swept around the bound, up to opposite
vectors. It refuses every edge under 0.0955 rad and asks about every one over 0.0962. The coverage
model still counts 0 pixels covered differently. Every mutation tried fails a test:
- the bound angle 1.5 % or 9 % too wide;
- a negative dot product treated as narrow;
- either guard removed;
- the products associated so the two ends answer differently;
- the term cache never read;
- an edge left out of the long-edge mask.

The redundant spread test was dropped: a mutation of it survived, and it cannot change an answer.

Host micro-benchmark (`lsbench5.c` in the session scratchpad: the fork's header on a 640x480 grid
under one point light, ns a triangle; 0.1.99's loop costs 0.2-0.5 ns; cuts identical in every row):

| cell, light height, twist | revision 2 | revision 3 | revision 3's share of the extra cost |
|---|---|---|---|
| 4 px, 40, 0 | 7.7 | 1.8 | 21 % |
| 8 px, 40, 0 | 26.7 | 7.6 | 27 % |
| 16 px, 40, 0 | 36.4 | 14.3 | 38 % |
| 32 px, 40, 0 | 28.3 | 22.1 | 78 % |
| 64 px, 40, 0 | 29.5 | 31.8 | 108 % |
| 16 px, 200, 0 | 27.7 | 9.4 | 33 % |
| 16 px, 40, 0.5 | 25.6 | 19.8 | 77 % |
| 32 px, 40, 0.5 | 36.5 | 38.1 | 104 % |
| 8 px, 300, 0.3 | 25.1 | 7.1 | 27 % |

Small triangles get much cheaper; big ones near a light do not, since nearly all their edges are
candidates. `run_lsplit3.sh` gates it on `.124`: DOOM 3 A-B-A-B at 640x480, A-B at 1024x768, both
switch positions under the ICD's sampling profiler (`prof_ls3_*`), Quake III and Quake II once, the
switch-1 pictures (`shots/ls3_1_*`), then 0.1.99 restored.

(Revision 3's results are filled in as its run finishes.)
