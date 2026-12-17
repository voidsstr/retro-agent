# impl-d3palspeed - ICD 0.1.94 (experimental): the DOT3 palette made cheap

Clean-room lane. Fork `voidsstr/retro3dfx-gl`, branch `retro3dfx-094-palette`, two commits on fork
master `26d6ee5` (= ICD 0.1.93 r10): `3c5398e` (the palette work, first written on r8 as `c1c575c` and
rebased) and `c1395e9` (the four open audit findings of the palette path, and a cheaper per-vertex
loop). Switch `RETROGL_DOT3PAL`, default `fast`. **Not yet run on hardware.**
Built from `c1395e9`: `opengl32_retail.dll` stamped 0.1.94, md5 `d473a9a61fc9233c34803a95d934462b`,
2,831,576 bytes (`vcr-kmd/evidence/perf_1216/d3palspeed/opengl32_retail_v0.1.94_d3pal.dll`).
(The first build, `75e5f43f` from `c1c575c` on r8, was never run and is superseded.)

## Why

On `.124` (V5 6000, 4 chips no AA, Athlon XP 2400+ = 2.0 GHz, DOOM 3 `timedemo demo1 usecache`)
ICD 0.1.93 r10 (round 6, `vcr-kmd/evidence/perf_1215/doom3_093/`) reads **11.6 fps** with bump mapping
on (`image_useNormalCompression 1`, the palette path) against **12.4 fps** with DOOM 3's default normal
maps (the per-vertex term alone, no palette): the palette path costs 6.5 %. Its totals for one demo1
run: **903,336 DOT3 draws, 795,867 of them with a palette, 791,959 palette downloads** - the light
texel changes from draw to draw, ~370 palettes built and sent a frame - and 107,469 drawn with the
per-vertex term alone. Every one of the 903,336 runs the per-vertex loop.

What 0.1.93 did per palette (read in its object code, `fxsetup.o` `_fxd3_download`):

- extracted each source entry's three bytes and computed `2c - 255` (9 ALU ops an entry);
- `fxd3_dot8`: three `imul`, the `/255` already a magic multiply (`mul 0x80808081`), but a
  data-dependent branch on the sign of the sum;
- vertex mode (the default): `(n x 255 + z) / (2z)` - a **`divl` per entry**, ~40 cycles on the K7
  divider, which is not pipelined.

Estimate: ~45-65 cycles an entry, **~11,500-16,500 cycles (5.8-8.3 us) a palette** on the box; x 370
palettes = 2.1-3.1 ms of an ~86 ms frame (2.4-3.5 %). The download then costs Glide 256 entry
conversions plus 288 FIFO words (32 groups of 8 + headers).

And per DOT3 draw, per VERTEX (vertex mode, `_fxd3PaletteForDraw`, the normalisation cube): ~45
instructions - the light vector spilled to the stack (its address went to the cube sampler on the
third cube kind), the array size and the cube kind re-tested, four floats stored (R, G, B = 1.0 every
time, then the alpha), the counters reloaded from the stack.

## What changed

### The palette (`fxd3pal.h` `fxd3p_prepare`, `fxsetup.c` `fxd3_ensure`) - `RETROGL_DOT3PAL=fast`

1. **Decode each source palette once.** `2c - 255` per channel into `int n[256][4]`, in a 4-slot
   cache keyed by the table's address and `fxd3p_gen`, a generation bumped by every palette change
   (`fxDDTexPalette`, both the global and the per-texture branch), every texture deletion
   (`fxDDTexDel`: a freed palette's address can come back) and every context teardown. DOOM 3
   reads all its normal maps through ONE shared palette, so it decodes once a process.
2. **Build an entry with integer multiplies only, bit-exact.** The same sum `s` as `fxd3_dot8`,
   clamped to `[0, 65025]` (branch-free: `cmov`), rounded by `x/255 = (x + 1 + (x >> 8)) >> 8`
   (exact for every `x` in `[0, 65534]`; the builders pass at most `65152`); the ratio by ONE
   reciprocal per palette, `m = ceil(2^32 / 2z)`, `v = (N x m) >> 32` (one `mul`), exact because
   `N <= 65280` and the reciprocal's excess `e < 2z <= 510` keep `N x e < 2^32`. ~38 instructions an
   entry with no division and no branch.
3. **A flat palette is keyed without its light texel.** A draw whose light vectors disagree
   (`fxd3_coherent` false: a skinned model, each vertex in its own tangent frame) gets every entry
   1.0 whatever its light texel AND whatever the source table (0.1.93's own builder; tested). 0.1.93
   keyed it by the texel anyway, so a run of such draws sent the same all-1.0 table once per draw
   (an open finding of the 0.1.93 audit). Now the run shares one; the totals count those keeps.
4. **A palette the table already holds at the card's precision is not sent again.** Glide's 6666
   download keeps the top six bits of each channel (h5 `gtexdl.c` `_grTexDownloadPaletteExt`, the
   same at the box's `104fa84` and the clone's `e767d89`; the download broadcasts to both TMUs -
   `GLIDE_POINTCAST_PALETTE` is not defined - so one in-table flag is right), so the driver keeps the
   entries it last SENT (`fxMesa->d3palHw`, valid while `d3palInHw`) and skips a download whose
   entries equal them under `0xFCFCFCFC`.

`RETROGL_DOT3PAL=0` / `off` / `ref`: 0.1.93's builders (`fxd3_download`, unchanged) and its download
policy - for an A/B in one boot. It shares one fix with `fast`: the generation (below).
`RETROGL_DOT3PAL=nodl`: **measurement only** - as `fast`, but a palette is sent only into a table
that holds no DOT3 palette; every later draw keeps a stale one, so the bump shading is WRONG.

### The four open findings of the 0.1.93 audit (`wf2/audit_palette.json`), fixed (`c1395e9`)

| finding | the fix | test that fails on the old code |
|---|---|---|
| `fxdoom3.h` `fxd3_mean_dir`: a **stride-0** light vector (Mesa's constant vector - a unit whose texcoord array is disabled reads the current texcoord) was "no light": the draw kept the previous draw's palette and got no per-vertex term | stride 0 = one sample (`count = 1`); a negative stride is still refused, a zero vector still "no light"; the per-vertex term of a constant vector is computed once; counted (`with one constant light vector`) | `native/test_icd_doom3.c` `a_constant_light_vector_is_one_light_not_none` (6 checks fail on 0.1.93's header) |
| **stale DOT3 palette after a per-texture palette change in place**, and the same at a freed `tfxTexInfo` whose address comes back; `d3palSerial` written, never read | the generation is compared in EVERY mode: `fast` had it (`3c5398e`), `=0` now checks through `fxd3p_keep(..., 0)` (0.1.93's key and address, plus the generation) and stores it after `fxd3_download`; `d3palSerial` deleted | `native/test_icd_d3palspeed.c` `the_reference_mode_compares_the_generation_too` (0.1.93's check shown stale on the same sequence; the 500-step random run proves `=0` never stale); `python/test_icd_d3palspeed_source.py` `test_ensure_composes_...`, `test_no_serial_is_kept_that_nothing_reads` |
| **`fxd3_col_data` realloc failure**: `_mesa_realloc` frees the old block even when the allocation fails, and 0.1.93 kept the pointer and size - the next smaller draw wrote freed memory and handed it to the vertex emit, a later grow freed it twice | `fxd3pal.h` `fxd3p_col_grow`: a NEW block first (filled with 1.0), the old one freed only on success; a failure keeps the old block live (that draw skips its per-vertex term); nothing copied (the contents are dead); a size past 2^28 entries refused | `native/test_icd_d3palspeed.c` `the_scratch_never_keeps_a_freed_block` (the audit's 1800/2900/1500/3300 sequence with a failing allocator; 0.1.93's grow shown leaving a freed block and double-freeing it); `python/...` `test_the_scratch_grows_without_a_realloc` |
| **the flat palette re-downloaded for every incoherent draw** | (`fast`, `3c5398e`) keyed without its texel and source; counted (`N of them a flat palette`) | `native/...` `a_run_of_flat_draws_shares_one_download` (0.1.93's model sends 10, `fast` 1); `python/...` `test_a_flat_draw_is_counted_and_keyed_without_its_texel` |

The audit's other suggestion for the stride-0 case - one term for the draw instead of one per vertex -
is in (`fxd3p_vertex_terms`, `stride == 0`). DOOM 3 is not expected to hit the stride-0 or the
per-texture cases (its unit-1 light vectors are an array; its normal maps share one palette): the
round should read `0 with one constant light vector` and `0 kept the last palette`.

### The per-vertex loop (`fxd3pal.h` `fxd3p_vertex_terms`, `fxsetup.c` `fxd3PaletteForDraw`)

Exact, so no switch (the same values reach the card), in every `RETROGL_DOT3PAL` mode:

- the alpha alone is written per vertex: R, G and B of the scratch are 1.0 from its allocation
  (`fxd3p_col_grow` fills the block) and nothing else writes it (pinned by
  `test_the_per_vertex_loop_writes_the_alpha_alone`: only `fxd3PaletteForDraw` writes the scratch;
  the emit, `fxvbtmp.h`, only reads `VB->ColorPtr[0]`; the clip interpolation writes `ColorPtr[1]`);
- the array size and the cube kind are tested once per draw, not per vertex, and the light vector
  stays in registers (the per-vertex cube lookup of an unrecognised cube keeps its own loop);
- 0.1.93's expression for the normalisation cube, `z / (float) sqrt((double) |v|^2)` when `z > 0` and
  `|v|^2 > 1e-12`, is unchanged; `-ffast-math` compiles it to `rsqrtss` + one Newton step in both
  builds, the same instruction sequence (`rsqrtss`, `mul`, `mul`, `add -3`, `mul -0.5`, `mul`, `mul z`,
  the sum of squares associated `(x^2 + y^2) + z^2` in both), so the values are identical on the box.

Measured in the object code (mingw gcc 13, the ICD's flags): the NORM path is **~27 instructions a
vertex against ~45**. One trap found on the way: moved into the helper, the lit branch looked cold to
GCC and it emitted **`sqrtss` + `divss`** - both unpipelined on the K7, ~35 cycles a vertex, several
times slower than `rsqrtss`. `__builtin_expect` on the lit test puts `rsqrtss` back; a source test
compiles `fxsetup.c` with the ICD's flags and fails if `fxd3PaletteForDraw` loses `rsqrtss`
(mutation-checked: without `__builtin_expect` it fails).

What I looked at and left alone, exact-or-nothing:

- **`fxd3_mean_dir`** normalises up to 32 samples with `(float)(1.0 / sqrt((double) l2))` - x87
  `fsqrt` + `fdiv` at double precision, ~2,000 cycles a draw, ~0.4 % of a frame. A float `rsqrtss`
  changes the mean's last bits, which can move the selected cube texel or the coherence test at a
  boundary - not exact. Left.
- **Partial palette downloads** (only the changed 8-entry groups): even two ADJACENT texels of DOOM
  3's 32 x 32 normalisation cube differ in 68 of 256 entries and 17 of 32 groups at 6-bit precision
  (3.3 % of adjacent pairs identical - those the 6666 comparison catches). Not worth the Glide calls.
- **Quantising the light texel** to share palettes between draws would cut downloads further but
  changes the picture (an approximation: off by default behind its own switch, if ever). `nodl`
  says first whether the downloads are worth that.

## CPU versus card

| | 0.1.93 r10 | 0.1.94 `RETROGL_DOT3PAL=0` | 0.1.94 `fast` (default) |
|---|---|---|---|
| CPU per palette build (vertex mode) | ~45-65 cycles an entry (a `divl` each), 5.8-8.3 us | the same | ~13-15 cycles an entry (no division, no branch), ~1.8 us |
| downloads | one per light-texel change | the same (+ one after a source change: the stale fix) | minus every flat-run repeat and every equal-at-6-bit repeat (counted) |
| per-vertex term (NORM cube) | ~45 instructions a vertex | ~27 | ~27 |
| card | one 256-entry palette write per download | the same | the same table, fewer writes |

Host-measured builder ratio (dev host, x86-64 - only the ratio): vertex-mode builder 0.609 -> 0.209
us a palette (2.9x), draw-mode 0.298 -> 0.145 us (2x); the K7's slower divider should make the
vertex-mode gain larger there. **Expected on `.124`**: `fast` above `=0` by about 2 % in the bump-on
cells (the palette build and the saved downloads); BOTH above r10 by whatever the per-vertex loop was
worth - it runs on all 903,336 DOT3 draws, so DOOM 3's default normal maps (no palette at all) should
gain the same way, which is the only thing that changes outside the palette path.

## Risks

- **The 6-bit skip trusts `d3palInHw`.** Every call site that writes the palette table is pinned by
  `test_every_other_writer_of_the_table_clears_the_in_table_flag`. A table lost without the driver
  knowing (a Glide context loss) would also have fooled 0.1.93's key check, but now matters for more
  draws (flat runs).
- **The scratch's white R, G, B are an invariant, not a write.** If anything but `fxd3PaletteForDraw`
  ever wrote `fxd3_col_data`, a vertex colour could go non-white. Pinned by a source test (nothing
  else names the scratch; only that function assigns into it).
- **`rsqrtss` depends on GCC's block-frequency guess.** Pinned by the code-generation test (needs
  the mingw cross compiler; it skips loudly without it).
- **The generation is global**: any palette change, texture deletion or context teardown makes the
  next DOT3 draw rebuild - `fast` then finds the table equal at 6666 precision and sends nothing;
  `=0` sends it (one extra download per burst). Cheap unless a game deletes textures every frame
  (DOOM 3 does not during a timedemo; the totals say).
- **The equality claim rests on Glide's 6666 conversion** (top six bits), source-tested against our
  h5 Glide when a Glide clone is present.
- **`nodl` renders wrong on purpose.** It is in `fxcaps.h` (every value is declared) but should not
  be offered by the panel.
- **Memory**: the decode cache holds 16 KB (4 x 256 x 16 bytes), the context 1 KB more (`d3palHw`).

## Off the box: the compiled DLL under Wine - PASS

The host tests prove the arithmetic and model the table; they do not run the compiled DLL, and the
per-vertex loop's claim (the same bytes as r10) rests on code generation. So a second agent ran the
DLL itself (`d473a9a6`) under Wine over a recording fake glide3x: `tools/d3pal_wine.sh` builds
`tools/glide3pal_gen.py`'s fake (a Voodoo5 with no hardware that hashes, per step, the vertex bytes
the ICD sends and, at every draw call, the palette table as the card would hold it after h5 Glide's
6666 conversion, with the table type and the TMUs' texture sources) and `tools/d3pal_probe.c`
(14 steps of DOOM 3-shaped DOT3 draws: coherent light vectors with the texel repeating and
changing, a run of incoherent draws, an ordinary paletted draw between, the one-colour ambient
cube, a cube sampled per vertex, a 2-component light vector, an unrelated texture deleted between
two equal draws, and the two 0.1.93 defects - a constant light vector and a texture palette
rewritten in place). Result (`vcr-kmd/evidence/perf_1216/d3palspeed/wine_d473a9a6/`):

- `fast`, `fast` named and `0` give the card the same vertices and the same table at every draw,
  in both `RETROGL_DOT3` modes;
- against the r10 release every step is the same, vertices included, except the two fixed cases,
  which differ as they must - so the rewritten per-vertex loop sends r10's bytes on the compiled
  code, for the normalisation cube (`rsqrtss`), the one-colour cube, the per-vertex cube lookup, a
  2-component vector and incoherent draws;
- `nodl` differs in the table at 12 of 14 steps and not in the vertices (the comparison sees a
  stale palette);
- downloads: vertex mode `fast` 20 / `0` 26 (the flat run 1 / 5; after a texture deletion 1 / 2,
  r10 1), draw mode 24 / 26; the ICD's totals agree, and its `caps:` log is two lines ending with
  the `RETROGL_DOT3PAL` default.

It shows what the card would be sent and hold; it says nothing about speed, a real board or Glide.
Rerun it on any rebuild: `bash voodoo-cleanroom/tools/d3pal_wine.sh <icd.dll> <outdir>
vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll` (exit 0 = pass).

## How the lead tests it on `.124`

Box and method as round 6 (`vcr-kmd/evidence/perf_1215/doom3_093/README.md`): cfg 5 (4 chips no AA),
our whole stack (vcr-kmd, our h5 Glide `0fa2da0a`), stock `DOOM3.exe` 1.3, `timedemo demo1 usecache`,
Low spec, 32-bit, vsync off, one clean safe-reboot. Ready to run (not run - no hardware here):
`vcr-kmd/evidence/perf_1216/d3palspeed/` (`run_d3pal.sh`, `cells_d3pal.json`,
`cells_d3pal_r10ref.json`, the DLL). It follows the order of the lead's own `run_r10.sh` and
`tnlreuse/run.sh`: rounds first, captures after, the release put back last. Three traps it handles
(the first version of this plan had all three):

- **Round B must be allowed to downgrade.** Round A leaves 0.1.94 as `system32\retroicd.dll`, and
  `v56k_bench.py` `guard_icd_downgrade` refuses to stage the older r10 (0.1.93) over it unless
  `V56K_ALLOW_ICD_DOWNGRADE=1` - the script sets it for round B only.
- **Every bump arm names its value** (`--env RETROGL_DOT3PAL=fast` / `0` / `nodl`): the bench's
  `ICD_ENV_PINS` does not carry `RETROGL_DOT3PAL`, so an unset arm would inherit whatever the agent's
  environment holds. `fast` and unset are the same mode (`fxd3p_mode`, tested).
- **The ICD's totals are not in the rounds.** The bench deletes `C:\retrogl.log` before every cell
  (`stage_icd`) and keeps no copy; the captures (`d3shots_093.py`) download it after each run, so the
  `d3pal totals:` of the `fast`, `0` and `nodl` arms come from `shots/d3pal_*_retrogl.log`, split per
  DOOM 3 process by `perf_1215/doom3_093/split_retrogl.py` (it now keeps the `d3pal totals:` line).
  The captures put back the copy `d3shots_093.py` keeps beside itself (in the main tree an old 0.1.93
  r4), so the script ends by staging r10 (`def82204`) as the system ICD and reading it back.

Round A, this ICD, one clean boot:

| cell | res | args (all `--max-run 1800`) | expect |
|---|---|---|---|
| `d3_warm` | 640x480 | `--cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=fast` | warm-up |
| `d3_bump_640_ref` | 640x480 | `--cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=0` | r10's 11.6 + the per-vertex gain |
| `d3_bump_640_fast` | 640x480 | `--cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=fast` | **> ref, ~+2 %** |
| `d3_bump_640_nodl` | 640x480 | `--cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=nodl` | the remaining downloads' cost (upper bound of what quantising could win) |
| `d3_bump_640_ref2` | 640x480 | as `_ref` | within 0.1 of `_ref` (drift check) |
| `d3_bump_640_fast2` | 640x480 | as `_fast` | within 0.1 of `_fast` |
| `d3_default_640` | 640x480 | none | r10's 12.4 + the per-vertex gain (no palette path) |
| `d3_bump_1024_ref` | 1024x768 | as `_ref` | r10's 9.4 + |
| `d3_bump_1024_fast` | 1024x768 | as `_fast` | > ref |

Round B, the r10 ICD (`def82204`), the same boot (`--no-reboot`, `V56K_ALLOW_ICD_DOWNGRADE=1`):
`d3_r10_warm`, `d3_r10_bump_640`, `d3_r10_default_640` - the per-vertex loop's own gain is round A's
`ref`/`default` against these.

Then the matched-frame captures (frames 300/900/1500) of `fast`, `0` and `nodl`, moved into
`d3palspeed/shots/`, and r10 back as the system ICD.

What to look at:

1. **fps**: `fast` above `ref` in both pairs (A-B-A-B) and at 1024x768; `ref` and `default` at or
   above round B's r10 numbers.
2. **The ICD's totals** (`shots/d3pal_totals.txt`, written by the script; the last three DOOM 3
   blocks are the `fast`, `0` and `nodl` captures): each block's `doom3: RETROGL_DOT3PAL=...` names
   the arm. In `fast`: `D source palette(s) decoded` a handful; `S built but not sent` and the
   `N of them a flat palette` keeps are what the new keys saved; `P sent` below `0`'s downloads by
   about those two. In `0`: `B built` = `P sent`. Both: `0 with one constant light vector`, and
   `doom3 totals` still `0 kept the last palette`.
3. **`caps:`** spans two lines and ends with `RETROGL_DEFAULT:RETROGL_DOT3PAL=fast`.
4. **The picture**: `fast` and `0` must match each other and round 6's `r10_bump_*` (by eye: the
   demo drifts a few frames between runs; `compare_shots.py`), the hand and weapon lit; `nodl`
   visibly WRONG (stale bump shading) - proof the switch reaches the driver.

**What proves it worked**: `fast` > `ref` at 640x480 (both pairs) and 1024x768, fewer `P sent` than
`0` with the flat-keep and 6-bit counts accounting for the difference, captures indistinguishable
from `0`, and round A's `ref`/`default` not below round B's r10. If `fast` = `ref` within noise, the
palette build was never the bottleneck the estimate says and `nodl` shows how much of the remaining
gap is the downloads.

**Landing beside the other 0.1.94 tracks** (fork branches on the same `26d6ee5`; checked with
`git merge-tree`): `retro3dfx-094-reuse` (`6caafb4`) conflicts in `fxsetup.c` - both fixed the
per-vertex scratch's grow; keep this branch's `fxd3p_col_grow` (the old block stays live on a failed
allocation, where `6caafb4`'s fix drops it), and its `test_icd_audit_reuse_source.py`
`test_the_dot3_per_vertex_array_keeps_no_freed_pointer` (which looks for `_mesa_realloc(fxd3_col_data`)
must then accept `fxd3p_col_grow` - this track's `test_the_scratch_grows_without_a_realloc` and the
native `the_scratch_never_keeps_a_freed_block` cover the same finding; `fxcaps.h` and the two
`fxapi.c` log blocks - keep both sides; and the caps-log loop, which both fixed - either. With
`retro3dfx-094-cube` (`6639574`) only `fxapi.c` conflicts: keep the cube branch's longer
`doom3 totals` argument list and add this branch's `d3pal totals` block after it.

## Files

- fork `retro3dfx-094-palette` (`3c5398e`, `c1395e9` on `26d6ee5`): `src/mesa/drivers/glide/fxd3pal.h`
  (new: the palette builders, the cache, `fxd3p_prepare`, `fxd3p_vertex_terms`, `fxd3p_col_grow`),
  `fxdoom3.h` (`fxd3_mean_dir` stride 0), `fxsetup.c` (`fxd3_ensure`, both call sites, the per-vertex
  loop, the switch read, the counters), `fxddtex.c` (generation bumps, `d3palSerial` gone),
  `fxapi.c` (log lines, totals, teardown bump, `gl3DfxSetPaletteEXT`, the caps lines), `fxdrv.h`
  (include, `d3palGen`, `d3palHw[256]`, externs, `d3palSerial` gone), `fxcaps.h` (markers).
- retro-agent: `voodoo-cleanroom/tools/d3pal_wine.sh`, `d3pal_probe.c`, `glide3pal_gen.py` (the
  off-box check above; evidence `wine_d473a9a6/`),
  `tests/native/test_icd_d3palspeed.c` (22) + `tests/native/fxd3pal_pin.h`,
  `tests/native/test_icd_doom3.c` (+1: the stride-0 light) + `tests/native/fxdoom3_pin.h`,
  `tests/python/test_icd_d3palspeed_source.py` (19), `tests/python/test_icd_doom3_source.py`
  (`RETROGL_DOT3PAL` in its getenv/marker checks when the clone carries `fxd3pal.h`), this note,
  `vcr-kmd/evidence/perf_1216/d3palspeed/` (the DLL, cells, run script - not run).
- The tests compile the TRUE source from this checkout's fork clone: in a checkout whose clone is
  still at `26d6ee5` the stride-0 test fails and the pin tests say "copy it again" - land the fork
  branch and update the shared clone together with this branch.
