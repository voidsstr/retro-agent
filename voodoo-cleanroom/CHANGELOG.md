# voodoo-cleanroom ICD changelog (MesaFX fork)

> The dated overview of every change — ICD, Glide, display driver, tooling —
> with its current status is in [`README.md` §15](README.md#15-change-history--optimizations-fixes-and-changes-with-dates).
> This file is the detailed per-version log of the OpenGL ICD.

Versioning: `VERSION` (MAJOR.MINOR) + auto-incrementing `.buildnum` → `0.1.N`,
injected into `GL_RENDERER` so logs and benchmarks self-document. The stamp is
`[voodoo-cleanroom 0.1.N]` from 0.1.32 on (2026-07-21); earlier builds stamped
`[retro3dfx 0.1.N]` — not to be confused with the vintage lane's
`[retro3dfx 0.2.x+]` SGL ICD. One functional change per version. Every benchmark row in the
specpicks DB (`retro_benchmark_runs`) carries a `driver_stack` JSON naming the
exact composition of all three layers, and `driver_version` = the ICD version.

## 2027-01-02 — the 85 Hz refresh A/B on `.124`: INVALID, the box left the network during A1 (no ICD change)

Remaining-work item 6. The record defines the A/B in `vcr-kmd/evidence/perf_1216/quincunx/README.md` and
`docs/research/v5-1219/02-speed-aa.md` R2(c)/R7: at 1024x768 our ICD opens Glide at the highest rate the
driver lists (100 Hz on the CPD-G200). Does pinning 85 Hz (15 % less scan-out) give fill rate back?
`vcr-kmd/evidence/perf_0102/refresh85/` has the step: A = the ICD's own pick, B = `FX_GLIDE_REFRESH_RATE=85`
in each game's process environment, A1 B1 A2 B2 in one boot, cfg 5, vsync off. The judged cell is Quake
III 1024x768x32, PASS at B >= A x 1.02. The rules were committed before the run (`dec663ef`). The Quincunx
half (cfg 7) needs the AAF Glide and is not in it.
**Run 11:33-11:51: INVALID (I1).** After A1's first two UT99 cells (65.3, 65.28 fps, this morning's
value), `.124` dropped off the network at 11:50: no agent, no SMB, no ARP reply. The temperature
watchdog's last reading was 44.6 C and it sent no SHUTDOWN. The cause is unproven. B never ran, and
nothing persistent was written, so the stack should read as found on return (`readback_on_return.sh`).
The box needs a person. The A/B question stays open.

## 0.1.106-wbuf16 candidate — `RETROGL_WBUFFER=1`, the chip's W-buffer at 16 bpp (2027-01-02, built; first .124 capture INVALID - views without distance, see perf_0102/wbuf16)

**The user's decision (2027-01-02):** build a W-buffer depth mode for 16-bit colour, OPT-IN (default
off). It will be judged by hardware captures on `.124` and a later comparison against llvmpipe.
**Version name:** a suffixed candidate on 0.1.106. 0.1.107 to 0.1.111 are already taken.

**Fork:** branch `retro3dfx-0107-wbuf16`, on 0.1.106 `88d45a2`:
- `a151e70`: the source change.
- `20d4630`: the tag `[voodoo-cleanroom 0.1.106-wbuf16]`.

**The change.**
- New header `fxwbuf.h`. It holds the switch, the applicability rule and the polygon-offset level, all pure
  logic, pinned by the tests. The switch follows the RETROGL_* pattern: unset or `0` gives the Z-buffer,
  `1` gives the W-buffer. An unknown value is logged and 0 applies.
- The switch applies only to a context with 16-bit depth, 15/16-bit colour and no AA, with Glide at
  16 bpp. Every other context keeps the Z-buffer. Each context creation logs
  `wbuffer: RETROGL_WBUFFER=<n> (fxwbuf.h) - <the mode, or why not>`.
- `fxapi.c` decides it, and `fxdd.c` sets `grDepthBufferMode(GR_DEPTHBUFFER_WBUFFER)` at context init.
  The chip's W iterator takes the vertex `oow` (1/w, always set by `fxvbtmp.h`).
- `fxsetup.c` re-issues the depth mode whenever the fog-coordinate source changes. Glide chooses between
  the W iterator and the float-Z-from-Q path only inside `grDepthBufferMode`, and `grVertexLayout` does
  not update it.
- `fxtris.c`: under W, polygon offset is given to the chip as `grDepthBiasLevel`, round(factor + units),
  clamped to 16 bits, fill mode only. Mesa's software offset moves `ooz`, which W never reads.
- `fxcaps.h` carries `RETROGL_CAP:RETROGL_WBUFFER=0/1` and `RETROGL_DEFAULT:RETROGL_WBUFFER=0`.
- No GPL code was copied. The Glide source was read to understand it, and nothing more.

**How it differs from GL (documented in `fxwbuf.h`):**
- glDepthRange is ignored, so id Tech 3's weapon hack is inert and the gun may cut into walls.
- Polygon offset is approximate: its units are W-float steps.
- `glClearDepth` strictly between 0 and 1 is stored as a W-float.
- Depth readback and swrast fallbacks see the raw W-float.
- Orthographic drawing (w = 1) puts everything at one depth, and w < 1 saturates.
- DOOM 3's split bias would be in W steps, but DOOM 3 runs at 32 bpp, where the switch never applies.

**Build:** `voodoo-cleanroom/vcr-kmd/evidence/perf_0102/wbuf16/build_wbuf16.sh plain`, the shipping recipe
(mingw gcc-13, `-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse`, no PGO).
- Output: `opengl32_retail_v0.1.106-wbuf16_584e701b.dll`, md5 `584e701bb8005cf5d671eda99e1ad0a5`,
  2,943,177 bytes, in `~/.retro-fleet/v5-builds/icd_wbuf16/` (not in git).
- The build is reproducible, and its 543 warnings are the same as 0.1.106's.
- Every icdcheck passes: tag, 966 exports, 195 imports, 0 SSE2, Athlon XP ISA, PE fields.
- The same script's `ref106` mode rebuilds 0.1.106 `8b5f1da7` byte for byte.

**Host evidence:** `tests/native/test_icd_wbuf16.c` (6 tests).
- The far-plane model: near 4, far 8192, two planes 2 units apart, 500 to 8000 units. Z16 fights at more
  than 3/4 of the distances. W never does.
- Near the eye, Z is the finer of the two.
- No llvmpipe harness runs our ICD on the host, so the host evidence is this model.
- `tests/python/test_icd_wbuf16_source.py` pins the fork's source. `test_icd_caps_source.py` registers
  the new switch.

**Hardware: not yet.** The step is prepared in `vcr-kmd/evidence/perf_0102/wbuf16/`:
- Z against W, the same DLL.
- Frozen `fbshot --clut` frames at 16 bpp in Quake III, RtCW and Quake II, plus fps.
- The decision rules were written first, and include a LOOK rule.
- The step puts `5599d4d2` back at the end.
- Only its `DRY=1` mode has run.

## 0.1.107 — `RETROGL_TRILINEAR=dither` is the default (2027-01-02; DEPLOYED on `.124` 11:19 as 0.1.107-pgo124h `db0685a6`)

**The user's decision (2027-01-02):** the chip's LOD dither becomes the default for every GL
`*_MIPMAP_LINEAR` texture. It costs 1.5 % to 8.6 % on `.124` (perf_1219/trilin, 0.1.101-cull3) and
removes the hard mip line. Up to 0.1.106 it was opt-in (`RETROGL_TRILINEAR=dither`).

**Version name.** Candidate builds already carry the number with a suffix: 0.1.107-nv10, -nv10s5,
0.1.108-int, -defer, 0.1.109-border, 0.1.110-c36 and 0.1.111-nv10memo. This is the first UNSUFFIXED
0.1.107. It is 0.1.106 plus this one change, and none of those candidates is in it.

**Fork:** branch `retro3dfx-0107-trilin`, on 0.1.106 `88d45a2`:
- `2a99f6b` is the source change.
- `832dfc1` is the tag `[voodoo-cleanroom 0.1.107]`.

**The change.**
- `fxtrilin.h` `fxtri_mode()` now reads the switch with `fxdm_onoff`: it is on unless the value is an
  off word. Up to 0.1.106 it used `fxdm_offon`, which was off unless the value was an on word.
- `FXTRI_DEFAULT` = `FXTRI_DITHER`.
- `fxcaps.h` carries `RETROGL_DEFAULT:RETROGL_TRILINEAR=dither`.
- `fxtris.c` starts `fxtri_mode_cur` at 1.
- The creation log's unknown-value note reads `[unknown value: dither applies]`.

**Opt-out:** `RETROGL_TRILINEAR=0` (or `off`, `no`, `false`) is 0.1.106's nearest mip level. An unknown
value is the default, and the log names it.

**Every function keeps its source line.** `fxtri_mode` stays on line 36 of `fxtrilin.h`, and every `.c`
keeps its line count. gcc's `-fprofile-use` checks a function's line checksum as well as its cfg
checksum. The first PGO build moved `fxtri_mode` to line 46 and failed with
`-Werror=coverage-mismatch`.

**Builds.** Made with `vcr-kmd/evidence/perf_0102/icd0107trilin/build_0107.sh`, gcc 13, 0.1.106's flags.
The DLLs are in `~/.retro-fleet/v5-builds/icd0107trilin/`, not in git.

| build | md5 | notes |
|---|---|---|
| 0.1.106 rebuilt (`ref106`) | `8b5f1da7` | byte-identical to the release, so the recipe and tree are proven |
| 0.1.107 plain | **`82b30ae8`** | 2,940,986 B, reproducible, every check passes |
| 0.1.107-pgo124h | **`db0685a6`** | 3,289,708 B, pgo124h's PGO+LTO recipe |

**Profile reuse.** The pgo124h build reused 0.1.106's `.124` profile (`perf_1223/icd0106pgo/pgo_124.tar.xz`).
gcc accepted it with 0 coverage mismatches, 0 missing profiles or functions and 0 corrupted counts. That
profile was trained under the nearest-mip default, so the dither-only branches are laid out cold. They
are setup-time code. If the gate shows a cost there, retrain on `.124`. The plain build is the fallback.

**Tests.**
- `tests/native/test_icd_trilin_default.c` checks five things:
  - the new default;
  - the opt-out;
  - the on words;
  - an unknown value;
  - 0.1.106's parser kept verbatim, where unset meant nearest.
  It runs over `fxtrilin_pin.h`. The 0.1.106 header fails 3 of the 5.
- `tests/python/test_icd_trilin_default_source.py` checks the pin against the branch and checks every
  changed line.

**Gate (RUN 2027-01-02 02:32-04:24: VALID, NOT-PASS):** the picture rules passed (the dither reaches the
chip, q3 A/B 146,630 px; the opt-out is 0.1.106's frame, 0 px) and the dither costs nothing measurable in
the trilinear cells. Quake II x32 fell 8.05 % (161.2 vs 175.3) under a rule that assumed it asks for no
trilinear. It does: `.124`'s archived `config.cfg` sets `gl_texturemode GL_LINEAR_MIPMAP_LINEAR`. The plain
builds lose the same (`perf_0102/q2attrib/`: P7 vs P6 -6.64 %), so this is the dither's own cost in Quake II,
inside the known 1.5-8.6 % band. It is not a build fault.
`vcr-kmd/evidence/perf_0102/icd0107trilin/` A/Bs 0.1.106-pgo124h `5599d4d2`
against 0.1.107-pgo124h `db0685a6`, and against it with `RETROGL_TRILINEAR=0`. It runs the smoke and
trilinear cells and compares frozen frames. The frames should show that the dither reaches the chip, and
that the opt-out gives 0.1.106's picture. Its README holds the decision rules.

**Deploy: DEPLOYED 2027-01-02 11:19 (step 3).**
- Step 1, `perf_0102/deploy0107/` (05:39-06:11), ROLLED BACK: two bilinear cells missed floors from an
  earlier boot by 0.1 fps.
- Step 2, `perf_0102/deploy0107b/` (06:57-09:07), paired A1 B1 A2 B2 in one boot. Every floor was met:
  - Quake II x32 -8.03 % (175.2 vs 161.1), against the 10 % trilinear allowance;
  - Quake III x16 +0.02 %, x32 -0.59 %;
  - RtCW x16 +3.2 %;
  - TSE +0.2 %;
  - UT99 Glide control +0.1 %.

  It was still INVALID on I6: one RtCW baseline run read 94.5 against 106, and A1/A2 were 5.3 % apart.
  It ROLLED BACK.
- Step 3, `perf_0102/deploy0107c/` (09:09-11:19), the same step run again unchanged: **PASS**.
  - Quake II x32 -8.61 % (175.3 vs 160.2), against the 10 % trilinear allowance;
  - RtCW x16 +1.14 %;
  - Quake III x16 -0.32 %, x32 +0.29 %;
  - TSE -0.05 %;
  - UT99 Glide control -0.11 %;
  - CS 1.6 +25.6 % (reported only, noisy).

  Every census site (system32 `retroicd.dll`, and `retrogl.dll` in Quake2Complete, Quake3-TeamArena and
  RtCW) now reads `db0685a6`. system32 `glide3x.dll` stays 094k `1a9c053b`. The box was checked as found.
  Rollback: `~/.retro-fleet/v5-builds/deploy0107c-backup` (`5599d4d2`), or `icd_sites.py rollback`.
  Opt out per game: `RETROGL_TRILINEAR=0`.

## 2027-01-02 - ICD 0.1.106-pgo124h + Glide 094k are `.124`'s system drivers (clean-room lane)

- User decision 2026-12-29 (remaining-work items 1 and 15). `deploy0106pgo` ran 2027-01-02 00:32-01:04 with the
  CPU back at 2004 MHz (FSB 133): smoke round **14 of 14 cells, every floor met**, every row recording the
  deployed pair. `system32\glide3x.dll` = 094k C `1a9c053b`; `system32\retroicd.dll` and the game-local
  `retrogl.dll` in Quake2Complete, Quake3-TeamArena and RtCW = `5599d4d2`, each read back.
- Smoke cells (1024x768, cfg 5, no AA): TSE x32 54.2, RtCW x16 105.0, Quake III x16 164.3 / x32 122.2,
  UT99 Glide 65.4, Quake II x32 175.2, CS 1.6 107.8.
- The 2026-12-31 run is INVALID (CPU at 1503 MHz after a cooler failure) and rolled back; kept in
  `vcr-kmd/evidence/perf_1229/deploy0106pgo/run_1231_invalid/`.
- Rollback: the census backup `~/.retro-fleet/v5-builds/deploy0106pgo-backup` (0.1.100 `aa5b20e2`) + 094g `d2c099dc`.


## 0.1.111-nv10memo candidate — the NV10 classifier's program memo, `RETROGL_NV10MEMO=1`, default OFF (2026-12-25, built; host only, NOT RUN ON SILICON, not deployed)

Fork branch `retro3dfx-0111-nv10memo`: `8d2970f` on 0.1.108-int `15a6742` (`drivers/glide/fxnvmatch.h`:
the memo and the cache entries' generation; `fxnvdraw.c`: the switch, read once, and its two log lines;
`fxdd.c`: the tag). Built **`3dd4688d`** (3,063,372 bytes, stamped `[voodoo-cleanroom 0.1.111-nv10memo]`,
GL_RENDERER unchanged, the same 195 imports and 966 exports as 0.1.108-int `2a627af5`, no SSE2 function,
no function with more fldcw/ldmxcsr than the base; `~/.retro-fleet/v5-builds/icd0111nv10memo/`, MD5SUMS,
README.txt and dllcheck.txt beside it). Built by hand from `git archive 8d2970f` in a scratch copy with
`build-mesafx-retail.sh`'s steps; `out/` not written.

**Why.** S6's profile of the ratio mode (`vcr-kmd/evidence/perf_1225/icd0108s6/prof_d.txt`) spends
2.97 % of its samples in `fxnvClassify` + `fxnvm_mark_read`. DOOM 3 sets the combiner program before every
pass, so the serial+mask fast path never answers. Each S6 run did 4.33 M lookups for 4 misses, every one
walking the liveness, building the 36-word key and hashing it (about 1.8 us a classify on `.124`).

**What.** With `RETROGL_NV10MEMO=1`, step 0 of `fxnvm_classify` compares the program (its stages and final
combiner, without constants or serial) and the mask against 16 memos. Each memo names a cache slot and
that slot's generation. Every write of a cache entry bumps its generation, in both modes, so a memo
answers only while its entry still holds the key it was made for: the answer is the key path's. Unset,
0 or garbage: 0.1.108-int's classifier, and the memo is never entered. The ICD logs `nv10 memo:
RETROGL_NV10MEMO=<n>` at install and `nv10 memo totals:` (hits, made, stale) at destroy.

**Expected:** +2 to +3 % fps on DOOM 3's ratio mode (8.42 to about 8.64) [model, untested on silicon].
On the host a classify of DOOM 3's five-pass stream costs 145.5 ns off and about 20 ns on.

**Tests:** `tests/python/test_icd_nvmemo_real.py` runs the fork's own `fxnvmatch.h` at `8d2970f` and
`15a6742` through `tests/native/harness/icd_nvmemo_real.c`. The streams are doom3, constants, evict (13
programs over 8 entries), random and random2. Off = the base's digests; on = the same answer and the
same cache state after every classify, and every memo hit's key equal to its entry's. 7 mutants RED.

**The `.124` step** is written, dry-run (DRY RUN OK) and UNARMED: `vcr-kmd/evidence/perf_1225/nv10memo/`
(O = memo off, M = on, ABBA x2, pictures o/m/o2, about 1 h 35 min; PASS >= +1.5 % with every M run above
O's median, the same counters and 0 px; NO-GO under +1 %).

## 0.1.110-c36 candidate — a constant colour on the two-unit draws of one colour, `RETROGL_C36=1`, default OFF (2026-12-25, built; host only, NOT RUN ON SILICON, not deployed)

**Measured on `.124` 2026-12-25: NO-GO** (RtCW x16 -0.11 %, Quake III x16 +0.08 %, frames identical; `vcr-kmd/evidence/perf_1225/c36/`). Not a default; the switch stays off.

Fork branch `retro3dfx-0110-c36`: `dd2420c` on the 0.1.109-border candidate `b27a0b4`
(`drivers/glide/fxc36.h` new; `fxdrv.h`, `fxsetup.c`, `fxsetup.h`, `fxtris.c`; the log lines in
`fxapi.c`, the tag in `fxdd.c`). Built **`94245806`** (3,064,100 bytes, stamped
`[voodoo-cleanroom 0.1.110-c36]`, GL_RENDERER unchanged, the same 195 imports and 966 exports as
0.1.109-border, no SSE2 function, no function with more fldcw/ldmxcsr than the base;
`~/.retro-fleet/v5-builds/icd0110c36/`, MD5SUMS and README.txt beside it).

**Why.** Lever 5 of `vcr-kmd/evidence/perf_1223/rtlevers/` (README 3.4/3.5,
`bytes/README.md` s.6): when no colour or alpha combine reads the iterated colour, Glide's
`_grUpdateParamIndex` stops sending PARGB, 4 of a two-unit vertex's 36 bytes. Quake III's and
RtCW's lightmapped world is drawn rgbGen identity, every vertex white. The A8 test knob
(`RETROGL_TEST_WHITE`, the same 12.6 % of the FIFO bytes, picture wrong by design) bought RtCW x16
+3.26 % and Quake III x16 +2.08 % on `.124`, so by the contract C36 is the next ICD build.

**What.** With `RETROGL_C36=1`, `fxRunPipeline` scans the draw's byte colour array (the deferred
`ColorUB` the pipeline already hands Glide) before the texture setup. When the draw is two-unit
(both TMUs, MODULATE / REPLACE / DECAL / ADD on each unit) and every vertex carries one RGBA, the
setup takes that colour from the constant register: on the Napalm path the unit that read
ITRGB/ITALPHA reads TMU_CCOLOR/TMU_CALPHA with `grConstantColorValueExt` on that TMU (the per-TMU
register, so the colour combine's GL_BLEND/combine constant is untouched); on the classic path the
combine's local becomes GR_COMBINE_LOCAL_CONSTANT with `grConstantColorValue`. **It changes the
colour mode only inside a texture setup that is pending anyway** (a bind, the one-unit <-> two-unit
change). Two counted exceptions, the only state work C36 adds: a later draw of another colour
rewrites the register (`c36_revalued`), and a draw that is not one colour while the constant is in
force redoes the setup with the iterated colour (`c36_forced`). Never served: GL_BLEND or
GL_COMBINE on a unit, lighting, a colour sum (its second pass draws the secondary colour through
PARGB), a float colour array, a one-unit draw, a fallback, a vertex program, the d3state skip and
the NV10 paths. Unset, `0` or a garbage value is 0.1.109-border's driver call for call. The log
says `c36: RETROGL_C36=...` at context creation and `c36 totals: ...` at destroy.

**Cost, measured on the host.** On Napalm the Quake III-shaped streams make 10 more combine calls
over 24 setups (the iterated TMU's pair now differs between the one-unit and two-unit setups, so
the state shadow drops fewer) and one constant write while the colour stays; no validation. On
the classic path each two-unit setup writes the register and two more combine calls.

**Tests.** `tests/python/test_icd_c36_real.py` (+ `tests/native/harness/icd_c36_real.c`): the
fork's real driver over a recording Glide that models the combine state and Glide's PARGB rule,
22 sequences on the Napalm path and 19 on the classic. Off = `b27a0b4`'s stream; on draws the same
vertices; every draw's combine reads the same values (an iterated read = the colour of a draw of
one colour); PARGB dropped exactly on the two-unit draws of one colour; validations on = off +
forced + revalued, 0 added in every stream whose draws all had a setup pending; the counters
recorded; 9 mutants caught. **Not run on silicon**; no `.124` step was written for it (the cells
would be RtCW x16, Quake III x16/x32 and TSE x32, ABBA `RETROGL_C36=0/1` on one DLL, frames
d0/d1/d0r 0 px, modelled on `perf_1224/defer124/`).

## 0.1.109-border candidate — a bordered texture image keeps its interior instead of being refused (2026-12-24, built; host only, NOT RUN ON SILICON, not deployed)

Fork branch `retro3dfx-0109-border`: `b27a0b4` on the 0.1.108 integration `15a6742`
(`drivers/glide/fxddtex.c` only). Built **`95002e67`** (3,059,590 bytes, stamped
`[voodoo-cleanroom 0.1.109-border]`, the same 195 imports as 0.1.108-int (`8a3216ff`), no SSE2;
`~/.retro-fleet/v5-builds/icd0109border/`, MD5SUMS beside it).

**Why.** Found by the NV10 / DOOM 3 stage 2 work. `fxIsTexSupported` returns GL_FALSE for any
image with `Border > 0` (Glide has no border texels), so `fxDDTexImage2D` - and
`fxDDTexImage1D` and swrast's `glCopyTexImage2D`, which reach it - called `_mesa_problem` and
returned. The level kept no texels and no format, and a draw with it lost its texture. Mesa
6.2 upstream has the same refusal.

**What.** `fxStripTexBorder` does what Mesa's later drivers without hardware borders do
(Gallium's `st_TexImage` `strip_texture_border`, later core Mesa's
`Const.StripTextureBorder`). A copy of the unpack state is pointed at the first interior
texel: `SkipPixels` and (2D) `SkipRows` + border, and `RowLength` = the bordered width when the
caller left it 0. The width (and a 2D image's height) loses 2 x border, and the level's fields
are set again as an unbordered level of the interior size. The format choice, the 8:1 rescale,
the store, the generate-mipmap chain (which now gets border 0) and the download all see an
ordinary level. The alternative, keeping the border and letting `FX_FALLBACK_TEXTURE_BORDER`
draw in software, is exact GL and a software rasterizer on a Pentium III for every draw with
that texture.

**GL semantics given up.**
- GL_CLAMP with GL_LINEAR blends with the BORDER TEXELS at an edge; here it samples the edge
  texel, as GL_CLAMP_TO_EDGE does. That is what this driver already did for an unbordered
  GL_CLAMP: `GL_TEXTURE_BORDER_COLOR` is "TO DO" in `fxDDTexParam` and GL_CLAMP /
  GL_CLAMP_TO_BORDER map to `GR_TEXTURECLAMP_CLAMP`. GL_REPEAT and GL_CLAMP_TO_EDGE never
  sample the border, so they lose nothing.
- `glGetTexLevelParameter` reads `GL_TEXTURE_BORDER` 0 and `GL_TEXTURE_WIDTH`/`HEIGHT` the
  interior size; `glGetTexImage` returns the interior.
- A later `glTexSubImage`/`glCopyTexSubImage` that reaches into the border (an offset of -1,
  or past the interior) is refused by Mesa's own bounds check with GL_INVALID_VALUE, because
  the level's Border is 0 now. One inside the interior lands where it should: Mesa adds the
  Border (now 0) to the offsets.
- A mip chain that mixes bordered and unbordered levels, incomplete in GL, becomes complete.
- Cube faces are untouched (their path returns before the strip).

**Tests.** `tests/python/test_icd_border_real.py` (16) runs the true `fxddtex.c` over Mesa
6.2's texture core on the host, exported at `b27a0b4` and at `15a6742`. Five cases: 2D RGBA, a
wider client row, a 64x1 interior that the 8:1 rescale widens to 64x8, a GL_LUMINANCE source at
alignment 1, and 1D. In each, the candidate stores exactly what an unbordered upload of the
interior stores. The base stores nothing (the old value). Four mutants are RED: the strip
removed, SkipRows not advanced, the fields not re-initialised, and a 1D image stripped
vertically.

## 0.1.105 candidate — `RETROGL_TEXROUND`: 16-bit texels rounded for the texture unit's MSB replication, not truncated (2026-12-21, built; its gate on `.124` passed the same day, not deployed)

Fork branch `retro3dfx-0105-texround`: `54b8096` (sources) and `088f007` (the build stamp), on
0.1.104 `372aa8a`. Built **`d5f799ba`** (2,932,009 bytes, stamped 0.1.105, no SSE2,
`vcr-kmd/evidence/perf_1221/icd0105tr/opengl32_retail_v0.1.105tr.dll`).

**Why.** Mesa's `PACK_COLOR_565`, `_4444` and `_1555` keep the top bits of each 8-bit channel.
The VSA-100's texture unit expands a 4/5/6-bit channel back to 8 bits by MSB replication
(`{c[4:0], c[4:2]}` for 5 bits), and so does Mesa's own fetch. Truncation followed by
replication is a contrast stretch: dark channels come back too dark, bright ones too bright
(mean bias -4/+4 at 4 bits, -2/+2 at 5, -1/+1 at 6), and the worst error is 15/7/3.

**What.** `main/texround16.h` stores the code whose expansion is nearest the source, the lower
code on a tie, through three 256-byte tables filled once. It covers the three formats this
driver chooses for 16-bit textures (`fxDDChooseTextureFormat`): 565, 4444 and 1555. That
includes the driver's own mipmap generator, which stores through the same packers.
- PSNR over the 256 inputs: 31.85 -> 34.35 dB (4-bit), 37.92 -> 40.52 (5-bit), 44.15 -> 46.30
  (6-bit); the worst error falls to 8/4/2.
- Unchanged: the byte-swapped `_REV` branches, the memcpy paths, and ARGB1555's alpha bit
  (any alpha above 0 is opaque, as before).
- The cost is one table read per channel instead of a shift and a mask, paid once per texel
  stored, never per frame.

**Switch.** `RETROGL_TEXROUND`, read in `fxDoom3ReadSwitches` with `fxdm_onoff`: on unless 0
or an off word. Mesa core defaults it off, so only this driver turns it on. Logged at context
start. Not declared in `fxcaps.h` until the release.

**Tests.** `native/test_icd_texround.c` (5: replication checked against its own definition,
nearest for every 8-bit value at 4/5/6 bits, the first input where rounding and truncation part,
the quoted figures, the table fill; rounding replaced by truncation fails 3 of them, checked) and
`python/test_icd_texround_source.py` (8, true source; `icd_fork_history.TEXROUND`).

**Gate on `.124`, 2026-12-21 21:30-21:47: passed** (`vcr-kmd/evidence/perf_1221/icd0105tr/`).
Speed, the switch on against `RETROGL_TEXROUND=0`, in Quake III at `r_texturebits 16`: equal
(1024x768x16 155.07 against 155.10 fps; 800x600x16 -0.39 %, inside the box's spread there).
Picture, `vcrctl fbshot --clut`, the same frozen frame each way: 3.32 dB nearer the
32-bit-texture reference with a 32 bpp framebuffer, 2.06 dB with a 16 bpp one.

## 0.1.104 — `RETROGL_UBCOLOR` on by default: a byte colour array goes into the vertex as its own bytes; the 0.1.101-0.1.103 candidates' switches and the stack profiler ride along, off (2026-12-21, built; its release gate on `.124` passed the same day, not deployed)

Fork `retro3dfx-0104`, three commits on the stacked candidates:
- `a83861e` merges 0.1.100-stkprof (`e257237`, `RETROGL_PROF_STACK`) onto 0.1.103-ubcolor1
  (`dfcd559`). The ubcolor branch already carries 0.1.101-cull3 (`RETROGL_CULL`,
  `RETROGL_TRILINEAR=dither`, `RETROGL_PROF_FRAME`) and 0.1.102-strips1 (`RETROGL_STRIPS`).
- `59f5184` makes `RETROGL_UBCOLOR` default on (`fxdm_onoff`). It also declares CULL,
  TRILINEAR, STRIPS and UBCOLOR in `fxcaps.h`, which the candidates had not done, so the 3dfx
  Control Panel can see them.
- `372aa8a` is the build tag.

Built **`c8a1f86d`** (2,930,718 bytes, stamped 0.1.104,
`vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll`). The DLL has no SSE2.

**What changes for a game.**
- Quake III-engine games hand every draw a `GL_UNSIGNED_BYTE` colour array. The colours now go
  into the Glide vertex as bytes, where 0.1.100 converted each to four floats and the emit packed
  them back.
- That round trip returns the byte it started from for all 256 values
  (`tests/native/test_icd_ubcolor.c`), so the picture cannot change.
- The bytes are used only when the emit alone reads the colours (`fxubcol_accept`). Lighting, a
  vertex program, a software fallback, feedback mode and DOOM 3's own render states still get
  the floats.
- `RETROGL_UBCOLOR=0` (or `off`, `no`, `false`) gives back 0.1.100's path.
- Every other new switch is off unless set.

**Measured as the candidate** (`perf_1220/ubcolor/`, cfg 5, interleaved, the same DLL with the
switch on and off):

| title | gain |
|---|---|
| Quake III 1024x768x16 | +2.8 % |
| RtCW 1024x768x16 | +2.9 % |
| RtCW 640x480x16 | +4.7 % |
| Serious Sam TSE | about +1.5 % |
| Quake II, CS 1.6 | equal (they never reach the path) |
| DOOM 3 | equal (chain 6 in `perf_1220/`: the 3.4 % it lost with both switches on was STRIPS alone) |

The frozen Quake III frames were identical at 16 and 32 bpp.

**Gate** (`perf_1221/icd0104/run_gate.sh`, queued after the Glide 094i gate in
`perf_1221/chain_1221.sh`):
- the default against `RETROGL_UBCOLOR=0` from the same DLL in Quake III 16/32, RtCW
  1024x768 and 640x480, Quake II, DOOM 3, CS 1.6 and TSE (the last two on the system ICD);
- three runs of 0.1.100 itself;
- frozen frames of 0.1.104 on, 0.1.104 off and 0.1.100, which must be the same frame.

**Ran on `.124` as 0.1.104 in that gate on 2026-12-21 and passed** (`vcr-kmd/evidence/perf_1221/icd0104/`):
Quake III 1024x768x16 +2.8 % and Serious Sam TSE +1.8 % against the same DLL with the switch off,
every other title equal, the 32 bpp frames identical. **Not deployed: `.124` still runs 0.1.100
(`aa5b20e2`)**; the deploy is `perf_1221/deploy0104/`, the user's decision.

**Tests.**
- `test_icd_ubcolor.c` asserts the new default. Against the 0.1.103 header it fails 3 of its 4
  tests (checked).
- `test_icd_caps_source.py` registers the four switches' parsers and accepts a parser spread
  over two headers. Bad markers fail it (`STRIPS=99`, `TRILINEAR=bogus`, `UBCOLOR=maybe`,
  checked).
- The pins are `fxubcol_pin.h` and `fxcaps_pin.h`.
- `fork_source_support.PENDING_ICD_PIN_REF` is `origin/retro3dfx-0104`: a clone still on
  0.1.97-0.1.100 is judged at that branch until the release moves the main tree's clone.

## 0.1.100 — `RETROGL_LIGHTSPLIT=1` (opt-in): DOOM 3's per-vertex light term cut where the chip interpolates it badly; unset is 0.1.99's draw (2026-12-19)

Fork `retro3dfx-0100-lightsplit` off 0.1.99's `7018a68`: revisions 1-4 (`0f9ba30`, `b102002`,
`0b1b4e1`, `f2d7ec2`), `d9b2ed2` (the switch made opt-in), `4488b57` (build tag), `0faa1de`
(capability markers). Built **`aa5b20e2`** (2,900,821 bytes, stamped 0.1.100,
`vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll`). A first build without the
markers, `dc30592d`, was made as "0.1.100" and never ran anywhere. ICD queue item B1.

**What it does.** In `RETROGL_DOT3=vertex`, the default, DOOM 3's light term max(0, z/|L|) is
computed at each vertex and carried in the vertex alpha, and the chip interpolates it linearly. On a
big triangle near a light that reads 0.73 of the per-pixel value over a lit wall. With the switch on,
such a triangle is cut at perspective-correct edge midpoints, at most two levels, and every new
vertex, and every clip vertex, gets the term of its own light vector. Only an edge two triangles of
the draw share is cut, and nothing is drawn under the pieces, so every pixel is drawn exactly once
and DOOM 3's `GL_DST_ALPHA, GL_ZERO` bump pass is cut too.

**Why opt-in.** On `.124` (Athlon XP 2400+, four chips, no AA, 32-bit, demo1) the picture is
closer to the full-OpenGL reference (`perf_1217/d3ref/`) on every frame that does not drift
between captures (300, 900, 1800, 2100), with the floor and walls lit as the reference lights them
and no seam, crack or speck. It costs DOOM 3 12.0 → 10.6 fps at 640x480 (-11.7 %) and 9.5 → 9.0
at 1024x768 (-5.3 %), and three revisions did not move that:

| revision | what changed | DOOM 3 640x480, off → on |
|---|---|---|
| 1 `0f9ba30` | drew the whole triangle under its pieces | cut nothing: DOOM 3's bump pass reads the destination |
| 2 `b102002` | exact coverage: only shared edges cut, nothing under the pieces | 12.0 → 10.6 |
| 3 `0b1b4e1` | only a candidate edge filed or asked about; a shared midpoint's term computed once | 12.0 → 10.6 |
| 4 `f2d7ec2` | the edge set's range sized to the draw, grown as it fills | 12.0 → 10.6 |

Revision 3's profile put about 44 % of the extra time in the light split's own functions and the
rest, most likely, in the chip drawing 38 % more triangles (inferred, not measured). The set's
probe misses that revision 4 removed were about 8 % of it, worth at most 0.1 fps, and that is what
revision 4 measured. So it ships as a quality switch: `RETROGL_LIGHTSPLIT=1` in DOOM 3's
environment. The 3dfx Control Panel has no row for it yet.

**Unset is 0.1.99.** `fxdoom3.h` `fxdm_offon` turns it on only for an on word (`1`, `on`, `yes`,
`true`); unset, an off word and any other value are off, the last logged as unknown. Against
revision 4's test build (`1cb0d68b`), 5,955 of 5,958 functions are instruction-identical. The
others are the switch reader `fxDoom3ReadSwitches` and two the compiler split out differently
(`fxdm_off_word`, `tnlv_vbo_mode.constprop`); `fxSetupShadowReset` differs by one alignment
no-op. Revision 4's gate measured its off arm at 0.1.99's 12.0 and 9.5 fps. Against 0.1.99:
the same 190 imports and 967 exports, no SSE2 instruction (`tools/pe_compare.py`).
`fxcaps.h` declares `RETROGL_LIGHTSPLIT=0`, `=1` and the default `0`.

**On `.124`, 2026-12-20: run, and deployed** (`vcr-kmd/evidence/perf_1219/icd0100/`). One clean
boot, cfg 5, 32-bit; a start-up GAMESYNC finished before the first cell and the autodeploy hold
kept it quiet after:
- DOOM 3 640x480, switch unset: 12.1 / 12.1 fps (0.1.99: 12.1). With `RETROGL_LIGHTSPLIT=1`:
  10.6.
- DOOM 3 1024x768, unset: 9.5.
- Quake III 1024x768x32: 133.9. Quake II 1024x768x32: 173.3.
- **0.1.100 is `.124`'s system ICD since 02:28** (`retroicd.dll` read back `aa5b20e2`), and every
  game-local `retrogl.dll` is the same DLL.
- Fork master was fast-forwarded `7018a68` → `0faa1de`. Rollback is 0.1.99 `b28e5e02`.

**Tests:**
- `tests/native/test_icd_lightsplit.c` (15): the cut per edge, the edge set, exact coverage under a
  model of the chip's rasterizer, revisions 3 and 4 cutting exactly what revision 2 cut.
- `tests/native/test_icd_doom3.c`: `fxdm_offon`'s cases, against `fxdm_onoff`'s default-on ones.
- `tests/python/test_icd_lightsplit_source.py` (14): the switch read with `fxdm_offon`, and the
  hooks, judged in the fork source (`icd_fork_history.LIGHTSPLIT`).
- `tests/python/test_icd_caps_source.py`: the three markers are words the parser reads.

Evidence: `vcr-kmd/evidence/perf_1219/lsplit/README.md` (every revision, the pictures, the
profiles).

## Candidate, not released — `RETROGL_TEXREVAL` (2026-12-19, rejected on `.124`)

Fork branch `retro3dfx-texgen`: `c4bbd9e` (the change) and `db9b3d2` (the hold update moved above
the skip block's counter chain, same behaviour). Off 0.1.99's `7018a68`; fork master is unchanged.
Test build `49bc99d3`, stamped `[voodoo-cleanroom 0.1.100-texreval2]`. `.buildnum` stays 99, so the
next release is still 0.1.100.

**The idea.** Mesa raises `_NEW_TEXTURE` for a `glTexGen` plane change and for `glActiveTexture`,
and `fxRunPipeline` then reruns `fxCheckIsInHardware`, `fxDDChooseRenderState` and
`fxChooseVertexState`. `fxtexreval.h` skipped them when nothing they read had changed: a snapshot of
the texture attribute segments they read, a stamp moved by eleven driver hooks, and holds for the
fog, program, render-mode, point and polygon bits.

**Measured on `.124`, one boot, cfg 5, 32 bpp, A-B-A-B:** DOOM 3 640x480 bump 11.8 / 11.8 fps with
the switch at 0 and at 1, 1024x768 9.5 / 9.5; Quake III 1024x768 compressed 132.8 / 132.6 against
132.6 / 132.6; Quake II 1024x768 167.2 / 167.3 against 167.0 / 167.5. The keep rule was +1.5 % in
DOOM 3.

**Why.** The candidate's own counters, DOOM 3 demo1, 2,148 frames: 3.3 million hardware checks, of
which 6,749 were skipped (0.2 %, about three a frame). The updates DOOM 3 makes nearly always change
something the validations read. Quake III's frames were identical and Quake II's differed only in one
animated model's pose. DOOM 3's frames differed at low level. Captures drift between two runs of one
build there, and no same-arm repeat was taken, so whether the switch moves a pixel is not
established. Evidence and the candidate's tests: `vcr-kmd/evidence/perf_1219/icd100/`.

## 0.1.99 — `RETROGL_CUBEMAP` defaults to `doom3`: DOOM 3's skies and reflections drawn face by face without setting anything (2026-12-18; `.124`'s system ICD from 11:05 the same day)

Fork `retro3dfx-099-facedefault` `ae3ddc0` (the change) + `7018a68` (build tag), off 0.1.98's
`c52be77`; fork master since 2026-12-18. Built **`b28e5e02`** (2,884,130 bytes, stamped 0.1.99,
`vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll`). User decision 2026-12-18.

**Measured on `.124`, one boot, against 0.1.98, bench defaults (`RETROGL_CUBEMAP` unset in both):**
DOOM 3 640x480x32 with bump mapping 12.1 / 12.1 fps (0.1.98: 12.1 / 12.1); Quake III 1024x768x32
with compressed textures 133.4 (0.1.98: 133.5). DOOM 3's own ICD log reads `RETROGL_CUBEMAP=doom3
(face: in RETROGL_EMULATE's scope)` and `4510 cube draw(s) drawn on the card face by face`; Quake
II and III read `skip: not in RETROGL_EMULATE's scope`. Face mode is free here; its picture was
settled in 0.1.96-0.1.98 (`perf_1217/d3ref/`). Evidence: `vcr-kmd/evidence/perf_1218/icd099/`.

**The change.** `fxdoom3.h` `fxcm_mode` reads an unset `RETROGL_CUBEMAP` (or the new word `doom3`)
as `FXCM_DOOM3`; 0.1.93-0.1.98 read it as `skip`. The new `fxcm_active(cfg, in_scope)` turns that
into the mode the driver runs in: `face` inside `RETROGL_EMULATE`'s scope, `skip` outside it. The
scope is the one `RETROGL_VBO=doom3` already uses: by default an image called `doom3*.exe`.
`fxsetup.c` `fxDoom3ReadSwitches` keeps the value as written in `fxcm_cfg` and the resolved mode in
`fxcm_mode_cur`, so no other line of the driver changed. An explicit `skip`, `face` or `0` is taken
as written, in every process, as before - `RETROGL_CUBEMAP=skip` gives a DOOM 3 run 0.1.98's
picture. `fxcaps.h` declares `RETROGL_CAP:RETROGL_CUBEMAP=doom3` and makes it the default (52
markers). The `doom3:` log line names the value and what it resolved to.

Other games are unchanged: outside the scope no cube map is offered, and the default resolves to
`skip`. With `RETROGL_EMULATE=all` every process is in the scope and gets face mode by default,
the same rule as `RETROGL_VBO`.

**Why now.** Face mode's glass matches a full-OpenGL reference since 0.1.97, and 0.1.98's FXT1
encoder removed the texel offset that was still open (`vcr-kmd/evidence/perf_1217/d3ref/`). It
costs about 0.1 fps at 640x480 and nothing at 1024x768 (`perf_1217/icd097/`), and it draws the
sky the skip default leaves black (`perf_1217/d3sky/`).

**Build check:** `tools/pe_compare.py` against 0.1.98's DLL: the same 190 imports and 967 exports,
0 SSE2 instructions.

**Run on `.124` on 2026-12-18** (`vcr-kmd/evidence/perf_1218/icd099/`, one boot, cfg 5, `b28e5e02`):
DOOM 3 640x480x32 12.1 fps like 0.1.98, Quake III 1024x768x32 133.4 against 133.5. With nothing set
the DOOM 3 log reads `RETROGL_CUBEMAP=doom3 (face: in RETROGL_EMULATE's scope)` and
`cubeface totals: ... 4510 cube draw(s) drawn on the card face by face`. It was `.124`'s system ICD
from 11:05 that day until 0.1.100 (`aa5b20e2`) replaced it on 2026-12-20 02:28 (`perf_1219/icd0100/`).

**3dfx Control Panel 2.4.6** goes with it: the cube map row's default choice reads "On - DOOM 3
draws skies/reflections face by face (default)", "skip" is a value it can write, and the help says
face is DOOM 3's default since ICD 0.1.99 and that older ICDs skip.

**Tests:**
- `tests/native/test_icd_cubeface_default.c` (6/6): the default value, the whole decision from the
  image name through `RETROGL_EMULATE` (DOOM 3 face, every other game skip, an explicit value
  overriding), and the old default it replaced.
- `tests/native/test_icd_doom3.c`, `test_icd_cubeface.c`: the default per release.
- `tests/python/test_icd_cubeface_source.py`: the parser, `fxcm_active`, the markers and the call
  order in `fxDoom3ReadSwitches`, judged by the clone's history (`icd_fork_history.FACEDEFAULT`).
- Panel: `tests/native/test_3dfxctl_logic.c`
  `t_the_cube_map_row_says_face_is_doom3s_default_since_0_1_99`,
  `tests/python/test_3dfxctl_panel.py::test_the_committed_exe_carries_the_2_4_6_cube_map_row`.

## 0.1.98 — a new FXT1 encoder: textures DOOM 3 and Quake III ask to compress no longer lose green (2026-12-17; `.124`'s system ICD from 12:51 the same day)

Fork `retro3dfx-098-fxt1` `5dbd112` (the change, `src/mesa/main/texcompress_fxt1.c` only) + `c52be77`
(build tag), fork master. Built **`c5816ebb`** (2,883,590 bytes, stamped 0.1.98,
`vcr-kmd/evidence/perf_1217/icd098/`). Design, metrics and switch: [`docs/fxt1-encoder.md`](docs/fxt1-encoder.md).

**The defect.** Mesa 6.2's FXT1 encoder chose a block's endpoints along the one channel that varies
most (ties go to red) and truncated them to 5 bits. A colour that varies in two channels lost the
other one. The visible case was DOOM 3's glass reflections. DOOM 3 asks for S3TC, and the ICD stores
that as FXT1 (`RETROGL_TEXCOMPRESS=game`). On the cube faces green came back constant down each
4-texel column (host round trip: green -5.35/255 on average, red -0.45). On the card that made a
-0.026 t offset across the glass, which `RETROGL_TEXCOMPRESS=0` removes entirely
(`vcr-kmd/evidence/perf_1217/d3ref/`).

**The new encoder:**
- endpoints along each block's principal colour axis, rounded to the nearest code;
- the green-LSB rule met by swapping the endpoints;
- each texel takes the nearest entry of the decoded palette, then one least-squares refit;
- each block takes the best of MIXED0, HI and CHROMA.

Alpha blocks are encoded exactly as before. `RETROGL_FXT1ENC=mesa` restores 0.1.97's bytes;
`=fast` is a cheaper middle setting.

**Measured:**
- **Host:** nine DOOM 3 and Quake III textures go from 34.04 to 37.90 dB PSNR. The per-channel bias
  goes from -1 to -2.5 down to within 0.26 of zero.
- **On the card** (frame 1700, 27,296 pixels): the glass t bias goes from -0.026 to 0.000, and the
  error at the -X face edge from -0.157 to -0.024. Ordinary frames show no block artefacts.
- **Speed and load time, the same boot as 0.1.97** (`icd098/round_098*`, `load_cost.txt`). Encoding
  costs 12.6x Mesa's on the host, but that does not show in load time:

| | 0.1.98 | 0.1.97 |
|---|---|---|
| DOOM 3 640x480 bump | 12.2 / 12.1 fps | 12.2 / 12.2 |
| DOOM 3 1024x768 | 9.6 | 9.6 |
| face mode | 12.0 | 12.1 |
| Quake III 1024x768x32, compressed textures | 134.3 / 133.8 | 133.4 / 133.6 |
| DOOM 3 load (cell wall time minus demo time) | 102-111 s | 96-114 s |
| Quake III load | 32 s | 31 s |

The release build (`round_098_final`) read 12.2 (DOOM 3) and 134.2 / 133.8 (Quake III).

**Tests:**
- `tests/native/test_fxt1_encoder.c` (8/8): the uvid bias is under 1.0, which the old encoder fails at
  -5.35. Every mode's reported error equals what Mesa's decoder decodes.
- `tests/python/test_fxt1_encoder_pin.py`: the pinned copy equals the fork.

## 0.1.97 — `RETROGL_CUBEMAP=face`: split pieces drawn 256 depth steps nearer, not 16 - the chip sets up a thin sliver's z plane in its own fixed point (2026-12-17; on `.124` the same day)

Fork `retro3dfx-096-cubedepth` `bf613f8` (the change) + `972c3b9` (build tag), fork master. Built
**`bfe7079f`** (2,875,583 bytes, stamped 0.1.97, `vcr-kmd/evidence/perf_1217/icd097/`). Face mode only;
the default (`skip`) never enters this code.

0.1.96 passed the host replay exactly and still left holes on the chip. The replay rasterises each
piece's z plane in float; the chip computes a thin sliver's gradients in its own fixed point, so
across the sliver its depth can miss the whole triangle's by far more than 16 steps. Bracketed on
`.124` against the llvmpipe reference (`vcr-kmd/evidence/perf_1217/d3ref/README.md` section 5):

| `FXCF_SPLIT_BIAS` | frame 1700 glass: -X px (reference 2,506) | frame 1400 pane: +X px (reference 3,412) |
|---|---|---|
| 16 (0.1.96) | 1,014 | 2,954 (two black wedges) |
| 64 | 2,303 | 3,398 |
| 256 (a test build of 0.1.96) | 2,487 | 3,403 |
| 256: the 0.1.97 release, `bfe7079f` | 2,592 | 3,403 |

No frame of the demo shows a reflection through a nearer surface at 256. 256 steps of the 24-bit Z is
1.5e-5 of its range. Tests: `tests/native/test_icd_cubeface.c` pins 256..1024, and
`test_icd_cubeface_source.py::test_the_bias_check_fails_on_0_1_96s_header` (0.1.96's header fails
exactly that check).

**Timed on `.124` against 0.1.94 in one boot** (`vcr-kmd/evidence/perf_1217/icd097/`): DOOM 3
640x480 bump mapping 12.2 / 12.2 fps (0.1.94 11.7 / 11.7), 1024x768 9.6 (9.5); face mode 12.1 / 12.1
and 9.6; Quake III 1024x768x32 122.1 / 122.0 (121.8 / 121.9). **`.124`'s system ICD since 09:57 on
2026-12-17.** Face mode stays opt-in: a t offset of about two texels in the glass is open
(`vcr-kmd/evidence/perf_1217/d3ref/` section 5).

## 0.1.96 — `RETROGL_CUBEMAP=face`: a split piece passes where an earlier pass of the same surface holds its depth - under GL_LEQUAL too, with a depth-only pass of the whole triangle where the draw writes depth (2026-12-17; on `.124` the same day)

Fork `retro3dfx-096-cubedepth` `58dc8dc` (the fix) + `4e2927c` (build tag), fast-forwarded to fork
master. Built **`f88de619`** (2,875,583 bytes, stamped 0.1.96, `vcr-kmd/evidence/perf_1217/icd096/`).
Face mode only.

**Found** with the llvmpipe reference (`vcr-kmd/evidence/perf_1217/d3ref/`). DOOM 3's glass draws
`makealpha` (GL_LEQUAL, depth writes) and then its cube reflection GL_LEQUAL **with depth writes on**
(post-process stages keep them). Face mode splits a triangle that spans faces; a piece gets its z
from new vertices and, under the exact test against `makealpha`'s depth, fails wherever it comes out
a few steps behind. 0.1.94/0.1.95 relaxed a piece only under GL_EQUAL without depth writes. The true
binner replayed over draws 3894/3895 (`harness/cubereplay.c`) loses 275 -X px on 0.1.95 and none here.

**The rules** (`fxcube.h` `fxcf_relax`/`fxcf_prime`): relaxed (LEQUAL `FXCF_SPLIT_BIAS` nearer, depth
writes off) under GL_EQUAL with or without depth writes and under GL_LEQUAL without them. Under
GL_LEQUAL **with** depth writes and no alpha test or stencil writes, each split triangle is first
drawn whole, depth only (colour writes off; the draw's own test, writes and bias - the depth the
unsplit triangle would have left), then its pieces relaxed. An alpha test (it decides which fragments
write) or stencil writes (they would happen twice) keep the exact test; GL_LESS and the other
functions are never relaxed. The chip's state goes through `fxcf_chip_state` (own / relaxed / priming)
and back through the driver's own `fxSetupDepthTest`/`fxSetupColorMask`. New in the cubeface totals:
`N split triangle(s) drawn whole first, depth only`.

**On `.124`** (demo1, the four cube sets): 72,515 split triangles drawn whole first; frame 1700's glass
-X 676 -> 1,014 px of the reference's 2,506, the same face 72.4 -> 78.0 %. The rest was the bias
(0.1.97). Tests: `tests/native/test_icd_cubeface.c` (the rules against the old one, every depth state),
the real-driver raster harness cases I-O (0.1.95 fails exactly the five GL_LEQUAL checks), the source
tests.

## 0.1.95 — the release: the vertex-buffer guard (no draw reads past the end of a buffer object) and `RETROGL_VBO` (default `doom3`: DOOM 3 is not offered vertex buffers) - DOOM 3 died in 0.1.94 at two outdoor viewpoints (2026-12-17; on `.124` the same day: no crash, DOOM 3 12.1-12.2 fps against 11.7, Quake III unchanged)

Fork branch `retro3dfx-095-vboguard` on fork master `867a435` (0.1.94): `eac2117` (the guard and the
switch) and `d966fc8` (the review's fixes). **Released 2026-12-17:** fork master fast-forwarded to
`d966fc8`, and the main tree's clone moved to it. Built **`67f20412`** (2,874,528 bytes, stamped 0.1.95,
`vcr-kmd/evidence/perf_1217/icd095/`). The whole story, with the crash dumps, the screenshots and the
viewpoints: `vcr-kmd/evidence/perf_1217/d3sky/README.md`.

**The crash.** Capturing DOOM 3's cube-mapped skies on `.124`, 0.1.94 died at `commoutside` and
`mc_underground` in both cube-map arms - once in the compaction's gather (`retroicd+0x94555`,
`TNLC_GATHER(4)`), once in Mesa's colour import (`retroicd+0x8b9fa`, `_trans_4_GLubyte_4f_raw`).
DOOM 3's ARB interaction path (GPL `draw_arb.cpp` `RB_ARB_DrawInteraction`) binds the light's LIGHTING
cache (12 bytes a vertex) for its texcoord pointer and then sets the vertex-colour pointer to
`&ac->color` - offset 56 at stride 60 in the AMBIENT cache - without binding that cache. With
`GL_ARB_vertex_buffer_object` the colour is an offset into the lighting cache's buffer: read from the
wrong data (the rainbow-tinted terrain of every 0.1.94 DOOM 3 capture) and, past the vertex
`48000 / 60 = 800`, from beyond the store. With `r_useVertexBuffers 0` DOOM 3 passes real pointers:
no crash, the right colours.

**The guard** (every process; `tnl/t_array_api.c`, decisions in `tnl/t_vboguard.h`): before a draw reads
its vertices, every enabled conventional array in a buffer object is checked against the buffer's size,
in 64 bits (Mesa's own `_MaxElement` is set when the pointer is, wraps to ~4 billion for an offset
already past the end, and is read only under `CheckArrayBounds`). An array that would read past its
buffer reads its current value for that draw - flushed first, Mesa's loopback rebuilt, the array put
back at every way out - and a draw whose positions would is dropped. Process totals and the first
event of each kind go to `C:\retrogl.log` (`vbo guard: FIRST ...`, `vbo guard totals: ...`).

**`RETROGL_VBO`** (`doom3` default, `1`/`all`, `0`/`none`): `doom3` withholds
`GL_ARB_vertex_buffer_object` inside `RETROGL_EMULATE`'s scope, so DOOM 3 keeps its vertex cache in
its own memory, where its colour pointer is a real pointer into the right cache. `1` offers it to
every process (0.1.94's behaviour, now with the guard), `0` to none. With vertex buffers withheld
`RETROGL_TNL_REUSE` can key nothing (it keys only buffer-object vertices), and the creation log says so.

**The review** (2026-12-17: three reviewers, a 41-mutant run) found two bugs in `eac2117`, fixed in
`d966fc8`: (1) Mesa's glDrawRangeElements range path imports `[0, end]` whatever the indices are, and
the guard checked `max(end, largest index)` - so a legal `glDrawRangeElements(0, 900)` over a 900-vertex
buffer whose indices all lie in `[0, 899]` was dropped. With an array in a buffer object the range path
now reads `[0, the largest index]`: exact, nothing read past the store; a largest index too big for one
vertex buffer takes the loopback; client-only draws keep Mesa's `end + 1`. (2) `glEdgeFlagPointer`
stores Mesa's private `GL_BOOLEAN` (`0x9999`), which the guard sized 0 - every edge-flag array in a
buffer object read the current flag. And Mesa 6.2's own import of that type (`array_cache/ac_import.c`)
called `_math_trans_1ub_tab[9]`, a NULL, for every edge-flag array drawn with unfilled polygons, in
every build of this ICD up to 0.1.94: a `GL_BOOLEAN` array is now read as the unsigned bytes it is.

**Tests:** `tests/native/test_icd_vboguard.c`, `tests/python/test_icd_vboguard_source.py`,
`tests/python/test_icd_vboguard_real_mesa.py` (the whole `t_array_api.c` compiled natively over stores
that end at an unmapped page: DOOM 3's colour pointer on eleven array paths and the review's scenes
X1-X10 and Y1-Y3; 0.1.94's file faults on every DOOM 3 draw and X1-X10, and `eac2117` fails exactly
X6, X9, Y1, Y2 and Y3), `tests/python/test_icd_edgeflag_real_mesa.py` (the true `ac_import.c`;
0.1.94's faults on the NULL call).

**On `.124`** (`vcr-kmd/evidence/perf_1217/d3sky/run_095.sh`, cfg 5 = 4 chips, no AA; section 6 of
that README):

- *The defaults, both cube-map arms:* no crash at either of 0.1.94's two crash viewpoints. `face` took
  all five viewpoints - `delta1_a` for the first time, its sky drawn through the glass where the mask
  predicts it - and quit cleanly. `skip`'s frames match 0.1.94's with `r_useVertexBuffers 0` (identical
  at `hell1_a` and `mc_underground_a`); then DOOM 3 ended by itself right after `delta1` loaded - no
  fault, no Dr. Watson entry, a normal context teardown in our log. Not yet explained; it is retested
  with memory logging (`run_delta1.sh`), queued.
- *`RETROGL_VBO=1`* (vertex buffers offered, the guard the only thing between DOOM 3's colour pointer
  and a fault): four of four, no crash. The guard's first event is the bug itself - `the colour array of
  a draw reading vertices 0..166 needed 10020 bytes of buffer object 827, which holds 2004` (167
  vertices at the ambient cache's stride of 60, against the lighting cache's 12) - and 10,850 draws read
  the current colour; none were dropped. The blend borders on the vertex-coloured terrain still come
  out wrong (3.3 % of the `commoutside_a` frame against the default), which is why `doom3` stays the
  default.
- *Timedemo cells* against 0.1.94 in the same boot (`round_095/`, `round_095_ref094/`, 03:28 to
  04:03; DOOM 3 demo1 with bump mapping, `image_useNormalCompression 1`, `RETROGL_DOT3PAL=fast`,
  `RETROGL_TNL_REUSE=0`; Quake III `four` at 1024x768x32):

  | cell | 0.1.95 | 0.1.94 |
  |---|---|---|
  | DOOM 3 640x480x32 | 12.1 / 12.1 / 12.2 (the first is the round's warm cell) | 11.7 (warm cell) |
  | DOOM 3 640x480x32, `RETROGL_VBO=1` | 11.7 | - |
  | DOOM 3 1024x768x32 | 9.6 | (9.5 on 12-16, `perf_1216/icd094`) |
  | Quake III 1024x768x32 | 121.5 (warm) / 121.9 / 122.0 | 121.3 (warm) / 121.9 / 121.9 |

  The default is faster in DOOM 3 at 640x480: 12.1 against 11.7 warm cell for warm cell (3.4 %), 12.1
  and 12.2 measured. Offering vertex buffers again (`=1`) gives back 0.1.94's 11.7, so the gain is DOOM 3
  keeping its vertices in its own memory, not the guard. The same boot had one 0.1.94 DOOM 3 cell; on
  12-16 0.1.94 read 11.6 in all four of its 640x480 bump cells and 9.4/9.5 at 1024x768
  (`perf_1216/icd094`). Quake III draws from client memory and is unchanged. The box's system ICD read
  back 0.1.94 (`679f8c11`) after both rounds; 0.1.95 becomes the system ICD after the box's queue.

## 0.1.94 — the release: the 0.1.93 audit's fixes in every DOOM 3 run, `RETROGL_DOT3PAL` (default `fast`), `RETROGL_CUBEMAP=face` and `RETROGL_TNL_REUSE` opt-in - four tracks integrated (2026-12-16; on `.124` the same day: at parity with r10)

Fork branch `retro3dfx-094` on fork master `26d6ee5` (0.1.93 r10): `retro3dfx-093-fixes2` (`46f8330`),
`retro3dfx-094-reuse` (`6caafb4`), `retro3dfx-094-palette` (`c1395e9`) and `retro3dfx-094-cube` (`21ecaae`)
merged in that order (`396356a`, `3eadc45`, `76c8d91`, `34b2604`), then `c055c72` and `43b2e84` (the log
lines printf-checked; the release candidate `be8b587e`), then the final review's three fixes (`6477f2c`,
`539789a`, `867a435`). Built **`679f8c11`** (2,867,356 bytes, stamped 0.1.94,
`vcr-kmd/evidence/perf_1216/icd094/`). The four entries below are the tracks' own, unchanged; this one
says what the release is, what the merge itself changed, what the final review fixed, and what is known
about it. Design note and the `.124` plan: `docs/research/doom3-v5/impl-icd094.md`.

**The release is fork master `867a435`** (a fast-forward of `26d6ee5`) **and the DLL `679f8c11`**,
landed on retro-agent master with the 3dfx Control Panel 2.4.2 (`3dfxctl.exe` `aa48849f`), which lists
this build's 47 capability markers. It ran on `.124` on the day (below); the run ended with r10 put back
as `.124`'s system ICD, so `.124` was switched to 0.1.94 after the landing (its system ICD since
2026-12-16 22:40).

**Measured on `.124`** (2026-12-16, one boot; V5 6000, cfg 5 = 4 chips, no AA, 32-bit, our vcr-kmd and
h5 Glide `0fa2da0a`, the ICD as the system ICD; stock DOOM 3 1.3 `timedemo demo1 usecache`, Low spec;
`vcr-kmd/evidence/perf_1216/icd094/README.md`). Round A on 0.1.94, round B on r10 in the same boot,
fps:

| cell | 0.1.94 `679f8c11` | r10 `def82204` |
|---|---|---|
| DOOM 3 640x480, bump mapping ON (`image_useNormalCompression 1`), `RETROGL_DOT3PAL=fast` (default), A-B-A-B | 11.6 / 11.6 | 11.6 |
| same, `RETROGL_DOT3PAL=0` (0.1.93's palette policy), A-B-A-B | 11.5 / 11.5 | - |
| same, `RETROGL_DOT3PAL=nodl` (a measurement: the picture is wrong) | 11.8 | - |
| DOOM 3 640x480, bump pass skipped (`RETROGL_DOT3=skip`) | 13.5 | 13.3 |
| DOOM 3 640x480, DOOM 3's default normal maps | 12.4 | 12.4 |
| DOOM 3 1024x768, bump ON, `fast` / `0` | 9.5 / 9.4 | 9.4 |
| Quake III `four` 1024x768x32 | 121.6 (warm 121.1) | 122.1 (warm 122.1) |

Round C, 0.1.94 again: `RETROGL_CUBEMAP=face` A-B-A-B against the defaults at 640x480 11.6 / 11.6 /
11.6 / 11.6, at 1024x768 9.4 (face) against 9.5. So: **at parity with r10** (every DOOM 3 arm within
0.2 fps, Quake III 0.4 % under, inside the 121.1-122.1 this cell has read on the 0.1.93 builds); the
palette speed-up is +0.1 fps at both resolutions with 5.6 % fewer palette downloads (747,427 against
791,379 over the demo) and `nodl` (188 downloads) gains only 0.2 fps more - the palette is no longer
where the frame goes; face mode costs nothing at 640x480. Every cell completed and every DOOM 3 context
in the captures' logs was destroyed cleanly. The six matched-frame captures' counters: `caps:` one
line of 47 markers; `0 dropped (a unit-0 env, colour mask or lighting ...)` - DOOM 3's bump pass
passes the vertex-mode gate; `0 point/line run(s)` in ~254,000 two-sided stencil draws (the review's
fix); `0 left to the per-triangle path` of ~339,000 constant offsets; `fast` sends = builds - built
but not sent; `RETROGL_TNL_REUSE=doom3` reused 1,846,524 of 3,557,153 keyed draws (not re-timed:
`perf_1216/tnlreuse/` measured no gain); face mode:

    cubeface totals: RETROGL_CUBEMAP=face - 4512 cube draw(s) drawn on the card face by face (2606 in submission order: a blend whose order matters), 320114 triangle(s), 99172 of them split along the face boundaries into 209754 piece(s), 164305 face texture switch(es), 0 split batch(es) drawn LEQUAL 16 steps nearer under GL_EQUAL, 0 time(s) the bins were drawn early, under the triangles' cull mode and depth bias, as a draw went on from triangles to points or lines; 282 face level(s) stored as hidden 2D textures, 0 left stale; dropped: 0 draw(s) whose faces were not all stored, 0 flat/two-side-lit/offset/unfilled/stippled, 0 needing software for another reason, 0 whose vertex layout did not carry the cube's unit where its TMU reads it, 0 of a paletted cube with the shared palette off (its faces do not carry its palette), 0 point/line(s), 0 triangle(s) without a face texture

**Face mode's picture is not yet proven.** The captured frames (300 / 900 / 1500 of demo1) show no
sky; `face` is pixel-identical to `reuse` at frame 300 and within 4 levels of the defaults at 900, and
at 1500 differs from the defaults by more than 8 levels only inside one window at the right edge, where
it adds a light sheen they do not draw - most likely a glass reflection, the first on screen. Looked at
once since, by eye (the lead, 2026-12-16 ~23:00, that frame at the capture's 640x480): the glass
reflection, with no visible seams or holes at that size - one frame, against no reference picture. A
capture of the sky and of large glass is still to do; `RETROGL_CUBEMAP` stays `skip` by default.
*Since (2026-12-16 23:41, `vcr-kmd/evidence/perf_1216/facesky/`):* every 100th frame of demo1 (21
frames, 640x480, by eye) - face mode's only visible change is glass, at frames 1400, 1500 and 1700,
the last a large interior window; demo1 never goes outdoors, so the sky is still unchecked.

**Switches** (every one read once in `fxDoom3ReadSwitches`, logged at context creation, counted at
destruction, declared in `fxcaps.h`; 47 capability markers):

| switch | values | default | in 0.1.94 |
|---|---|---|---|
| `RETROGL_DOT3PAL` | `fast`, `0` (0.1.93's builders and download policy), `nodl` (MEASUREMENT: a wrong picture) | `fast` | new (palette track) |
| `RETROGL_CUBEMAP` | `0`, `skip`, `face` | `skip` | `face` new (cube track) |
| `RETROGL_TNL_REUSE` | `0`, `doom3` (only in `RETROGL_EMULATE`'s scope), `1` | `0` | new (reuse track; measured no gain on `.124`) |
| `RETROGL_EMULATE`, `RETROGL_DOT3`, `RETROGL_STENCIL2S`, `RETROGL_ZBIAS`, `RETROGL_TNL_COMPACT`, `RETROGL_AA_LOD_BIAS` | as 0.1.93 | `doom3`, `vertex`, `1`, `1`, `1`, none | the audit fixes below change what some of them do, no default |

**What a default DOOM 3 run gets that 0.1.93 r10 did not:** the DOT3 palette built from cached decoded
normals in integer arithmetic (bit-exact to 0.1.93's builders), a flat palette keyed without its light
texel, no resend of a palette the table holds at 6666 precision, a cheaper per-vertex loop (exact); a
dropped DOT3/cube draw returning before its texture units are set up; a constant (stride-0) light vector
treated as one light; a texture's own palette changed in place reaching its DOT3 palette; deleted cube
maps freed; a NULL-specified cube face given storage; the vertex-mode DOT3 state gate (DOOM 3's bump pass
passes it); two-sided stencil and the depth bias per raster primitive; `glPopAttrib` of both stencil
faces. Every OpenGL process: `RETROGL_TNL_COMPACT`'s use-after-free on a failed grow fixed and its sums
64-bit; SUBTRACT/ADD_SIGNED with a ONE_MINUS Arg1 mapped exactly; `RETROGL_ZBIAS` on triangles only
and never where Glide scales the bias x256; two log lines corrected.

**What the merge itself changed** (each found while merging, each with a test that fails on the code
before it - `tests/python/test_icd094_merge_source.py`):

- **One drop reason, two codes.** The auditfix and cube tracks both took `d3why` 4 (a DOT3 state
  `fxd3_state_served` refuses / `FXD3_WHY_CF_NOTREADY`), so the merged skip block of `fxRunPipeline`
  would have counted one as the other. Auditfix's reason is now `FXD3_WHY_D3_UNSERVED` (7); the skip
  block - where the reuse track moved it, before `fxSetupFXUnits` - counts each of the seven reasons in
  its own counter; the cube's `FXD3S_CUBE && !cfRasterOK` drop stays after `fxDDChooseRenderState`.
- **The `doom3 totals` line carries 22 counters** from three tracks (auditfix: dropped states, tinted
  colours, point/line runs, inexact biases; cube: NULL faces, cubes freed, setups raised), and nothing
  checked that conversions and arguments still lined up: `rgl_log`/`rgl_sync` (`fxrlog.h`) and the
  `rgl_log_x`/`rgl_sync_x` declarations in `fxdd.c`, `fxddtex.c` and `fxcube.c` are now
  `format(printf, 1, 2)`. The merged tree has no `-Wformat` warning; the object code of the seven files
  is identical with and without the attribute (`objdump -d`).
- **The caps line.** Three tracks fixed 0.1.93's 1 KB cut of the `caps:` line three ways (a multi-line
  loop, a 2 KB buffer, `rgl_log_list`); the release keeps auditfix's `fxrlog.h rgl_log_list` - the whole
  table on ONE line, no buffer - and the others' shape checks ask for it.
- **Log lines kept from every track**: `doom3: RETROGL_DOT3PAL=`, the zbias line, `tnl reuse:`,
  `aa lod bias:` (auditfix's), `caps:`; at destruction `doom3 totals`, `combine totals`, `d3pal
  totals`, `cubeface totals`, `tnl reuse totals`, `tnl compact totals`.
- **The per-vertex scratch** grows through `fxd3pal.h fxd3p_col_grow` (the palette track's), not the
  reuse track's realloc-to-NULL: both fix the same audit finding; the first also keeps R, G, B = 1.0.

**The final review** (an adversarial read of `43b2e84`; every fix with a test that fails when built
over `43b2e84`, design note section 3b):
- **`RETROGL_CUBEMAP=face` drew its bins under another primitive's raster state** (the cube track's
  binner x the auditfix group's per-primitive cull mode and depth bias). Mesa batches glBegin/glEnd
  pairs and display lists into one vertex buffer; a face draw whose buffer went on from triangles to
  lines or points drew every binned triangle at the render finish with culling OFF and the depth bias 0
  (back faces drawn, a constant polygon offset lost), and under GL_EQUAL a split piece after the line
  lost its 16-step relax. `fxRasterPrimitive` now draws the bins (`fxcube.c fxcfLeaveTriangles`) before
  the raster primitive leaves GL_TRIANGLES, the relax taken back first; counted in `cubeface totals`
  (`N time(s) the bins were drawn early`, 0 for DOOM 3's single-primitive draws). The track's entry
  below ("Bins per face are drawn at the render finish") reads: and before a face draw's triangles give
  way to points or lines.
- **`face`: a split edge was cut at the same bits only when both triangles indexed the same vertices.**
  The cut end was the lower ELEMENT INDEX; glDrawArrays, immediate mode, the compaction's gather chunks
  and two draws reach an edge through separate copies, cut from opposite ends (t against 1 - t: a crack
  or a double hit). `fxcube.h fxcf_first` orders the endpoints by their values. (The track's entry's "a
  shared original edge cut at bit-identical points" is now true for those too.)
- **`RETROGL_STENCIL2S` counted point/line runs that never happened**: `fxs2Begin` runs before the
  first PrimitiveNotify and judged the previous draw's raster class, so a triangles-only split after
  lines/points counted one (`fxs2_prims`, the `0 point/line run(s)` the `.124` plan reads; the auditfix
  probe's S2+S3 read 8 for 4). It now programs that class only when the draw's first primitive is it
  (`fxsetup.c fxs2_first_class`); the pixels never changed.
- The merge's own guard (`tests/python/test_icd094_merge_source.py`) now pins every drop reason and every
  label of the `doom3`/`cubeface totals` lines to its own counter (two counters trading places passed
  every test), and is gated on its clone's git history - it looked for a name its first check guards and
  otherwise read the shared clone, passing on the wrong tree.

**Built** `679f8c11` (`be8b587e` before the review): against r10 `def82204` the imports gain
`msvcrt!memcmp` (the reuse track's), the exports are identical (967), no SSE2 instruction, the build's
284 warnings the same set; against `be8b587e` imports and exports identical, `.text` 4,288 bytes
smaller (`fxRasterPrimitive`, which now calls into `fxcube.c`, is no longer inlined at its 80 call
sites - `fxRenderPrimitive` and the unfilled-polygon branches of the rasterizer templates: `fxtris.o`
102,484 -> 97,708 bytes; it runs only when a draw's raster primitive changes).
**Off-box, on the built DLL** (`wine_be8b587e/`; `wine_679f8c11/` for the reviewed build, with
`auditfix_wine.sh`'s new S2+S3 check: 4 point/line runs, `be8b587e` read 8): `auditfix_wine.sh`,
`d3pal_wine.sh` and `tnlreuse_wine.sh` all PASS against r10 - every auditfix check, `fast` = `0` at every draw with r10's
stream but for the two fixed steps (vertex-mode downloads 20 against 26), reuse off/on the same vertex
stream and Glide state as each other and as r10 (under `RETROGL_DOT3=skip` only a palette no draw
samples differs). The first runs of the last two FAILED: the probes drew their DOT3 bump passes with
R, G and B written, which auditfix's gate rightly drops in the vertex mode; DOOM 3 writes alpha alone,
and the probes now do too.

**Known before `.124`:**
- **The 3dfx Control Panel's list overflows**: 47 markers need 1,561 bytes, panel 2.3.0 (the published
  one) holds 1,536 and then offers NO gated choice. Publish panel 2.4.x (`worktree-panel24`, 8,192
  bytes) before this ICD reaches a box where the panel is used. `test_icd_caps_fit_panel.py` and the
  cube track's fit check fail on master until panel 2.4.x lands there (they pass with its
  `ctl_logic.h`, checked); panel 2.4.x's own `tests/native/fxcaps_pin.h` must then be re-pinned to this
  `fxcaps.h`. **At the landing:** panel 2.4.2 landed with this release, both fit checks pass, the pin
  is re-pinned to `867a435`'s `fxcaps.h` and `fork_source_support.PENDING_MARKERS` lost the three
  0.1.94 ICD markers. The share still carries panel 2.3.0 - and the agent's `fxpanel_ensure` copies the
  share's panel onto every 3dfx box - until a 2.4.x panel is published: now 2.4.3 (`b68ca3ac`, 2.4.2
  with the Cube maps help saying what face mode did on `.124`), its on-box checks first
  (`scripts/3dfx/3dfxctl/DEPLOY.md`).
- `RETROGL_CUBEMAP=face` under a 16-bit context Glide promoted to 32 bpp (`FX_GLIDE_BPP=32`: the
  auditfix group found Glide's depth bias is then x256): the face binner's GL_EQUAL relax of
  `FXCF_SPLIT_BIAS` (16) steps becomes 4,096 - not changed (opt-in mode, unusual setup; not on `.124`'s
  32-bit modes).
- Nothing of it had run on silicon - it has since: `.124`, 2026-12-16, above.

## 0.1.94 auditfix (experimental, NOT yet on hardware) — the 0.1.93 audit's "auditfix" group fixed: two-sided stencil and the depth bias per raster primitive, the bias never where Glide scales it, SUBTRACT/ADD_SIGNED with a ONE_MINUS Arg1, the vertex-mode DOT3 gate, the two-sided stencil pop, two log lines (2026-12-16)

Fork branch `retro3dfx-093-fixes2` on fork master `26d6ee5` (0.1.93 r10). Every finding of the 0.1.93
audit's auditfix group (`docs/research/doom3-v5/audit-0.1.93.md`; 12 confirmed, several the same defect
found twice), each fixed in the smallest change, with a test that fails on 0.1.93 r10. No new switch:
each change makes an existing one (`RETROGL_STENCIL2S`, `RETROGL_ZBIAS`, `RETROGL_DOT3`) do what it
already promised, and a game that never reaches the state renders exactly as before.

- **Two-sided stencil: a point or a line takes the FRONT state, once.** The split programmed the back
  state for the whole of walk 1 and walk 2 re-drew everything with the front state, but Glide never
  culls a point or a line: under front INCR_WRAP / back DECR_WRAP a covered pixel ended at +0 instead
  of +1, and at -1 under `glCullFace(GL_FRONT)` (the only walk, back state). Now `fxdoom3.h`
  `fxs2_prim_face` per raster primitive (`fxsetup.c fxs2ProgramForPrim`, from `fxs2Begin` once the walk
  is known - a draw that starts with the class the last one ended with notifies no change - and from
  `fxtris.c fxRasterPrimitive`): triangles the back state as before, a point or a line a write mask of
  0 in walk 1 (the split runs only with no depth or colour writes, so it changes nothing) and the front
  state in the only walk. DOOM 3's shadow volumes are triangles: the same Glide calls. Counted
  (`point/line run(s)` in `doom3 totals`).
- **`RETROGL_ZBIAS`: triangles only, and not for stippled/smooth polygons.** The chip adds its bias to
  every pixel, and 0.1.93 left the level on for the whole render state, so GL_LINES/GL_POINTS drawn
  under a constant fill offset were pulled toward the viewer (GL offsets polygons only); and a
  stippled or smooth polygon - swrast draws it through the LFB, which the bias never reaches - lost its
  offset altogether. Now the level reaches triangles only (`fxzb_level_for`, `fxSetupZBias` at every
  raster primitive change, as the cull mode) and `TRI_FALLBACK` keeps the 0.1.92 template
  (`fxzb_applies` soft_tris).
- **`RETROGL_ZBIAS` never where Glide scales the bias.** Our h5 Glide's `grDepthBiasLevel` (as 3dfx's)
  multiplies the level by 256 when `forced32BPP` is set, and `grSstWinOpen` sets it only for a 16-bit
  open (RGB565/ARGB1555, AA or not) that `FX_GLIDE_BPP=32` (environment, HKCU or the 3dfx key)
  promoted to ARGB8888; nothing scales the vertex Z, so a 16-bit visual's Z stays in [0, 65535] and one
  GL unit became 256 steps (a decal's -600: -153,600). The ICD's 32-bit formats open ARGB8888 (never
  forced) and a windowed surface context never sets it, so `.124`'s 32-bit modes are not affected (its
  registry holds `FX_GLIDE_BPP` 16, which Glide ignores); a 16-bit context (a game's 16-bit format, or
  `RETROGL_COLOR16=1` on a 16-bit display) under `FX_GLIDE_BPP=32` is. Now `fxzb_exact`: Glide's depth
  read back after the open (`grGet(GR_BITS_DEPTH)`); a 16-bit visual on a 32-bit buffer (or an unknown
  depth) keeps the template, logged at context creation and counted (`left to the per-triangle path`).
  Dividing the level by 256 is not a fix (offsets under 128 units would vanish); the Glide-side root
  fix (x256 for a W-buffer only) is left to the Glide lane.
- **GL_SUBTRACT / GL_ADD_SIGNED with a ONE_MINUS operand on Arg1** were computed as if it were plain
  (SUBTRACT 0.8 - (1 - 0.3): 0.5, not 0.1). `fxcb_sub_addsigned` gives both operand modes and the output
  inversion: SUBTRACT `(-A) + B` for two ONE_MINUS operands, `1 - ((1-A) + (1-B))` (inverted) unscaled,
  `(A - 1/2) + (B - 1/2)` scaled (one 8-bit step low before the scale); ADD_SIGNED `(A - 1/2) + (1 - B)`,
  and `1 - ((A - 1/2) + B)` for two ONE_MINUS operands unscaled (one step high); ADD_SIGNED of two
  ONE_MINUS operands scaled has no setting and goes to software (`FX_FALLBACK_TEXTURE_ENV`, counted in
  `combine totals`). A plain Arg1: unchanged.
- **The vertex-mode DOT3 gate.** `RETROGL_DOT3=vertex` is right only for unit 0 MODULATE, no lighting
  and no R/G/B writes (the palette holds half a ratio, only the alpha combine doubles it, the iterated
  colour is white); `fxd3_classify` checked none of it. Now `fxd3_state_served` (draw mode: MODULATE or
  REPLACE, any mask): anything else is dropped before T&L (`why 4`, counted), as a cube draw the
  emulation cannot do. The primary colour is per draw: a DOT3 draw whose colour is not white is drawn
  as if white and counted. DOOM 3's bump pass passes all of it.
- **`glPopAttrib` with `GL_EXT_stencil_two_side`.** Mesa 6.2 restored face 0 through the setters, which
  write the ACTIVE face: with GL_BACK active the saved front state went into the back face, and the
  front, the active face and the two-side enable were not restored. Now (`main/attrib.c`, only while
  the extension is advertised) both faces, the active face and the enable, and the enable group carries
  the two-side enable too. The fx stencil hooks compared with the LAST call, which may have been the
  other face's: a front face restored to the values the back face was last set to never reached the
  card. With the extension advertised every hook call raises `FX_NEW_STENCIL` (Mesa calls a hook only
  on a change); without it, the old test call for call.
- **Two log lines.** `aa lod bias:` said `FX_LOD_BIAS is set and wins` for any value, the panel's
  `Neutral - 0` included, while `FX_LOD_BIAS=0` is the same as unset and the AA bias was forced: the
  line now reports what `fxForcedLodBias` decides (the behaviour is kept). `caps:` joined the table
  into a 1 KB buffer and stopped at the first marker that did not fit - 7 of 38 never reached the log
  (`RETROGL_AA_LOD_BIAS -1.0` on, every `RETROGL_TNL_COMPACT` marker): now one line through
  `fxrlog.h rgl_log_list`, no buffer.

**Not fixed here:** swrast-drawn primitives (polygon stipple/smooth, line stipple, smooth points) inside
a two-sided split are still rasterized in both walks with a stale facing - moot today, because the fx
driver's software stencil WRITES are unimplemented stubs (`fxddspan.c fxWriteStencilSpan` /
`fxWriteStencilPixels`, `XXX todo`), so swrast cannot change the stencil at all (a separate, older
defect, also behind every two-sided state the split sends to software).

**Tests:** `native/test_icd_doom3.c` (+6, every decision with its 0.1.93 value; 12 mutations killed),
`python/test_icd_doom3_source.py` (+8, all failing on 0.1.93 r10), `python/test_icd_auditfix_walk_real.py`
(the walk and the bias RUN with the true source; 0.1.93 r10 shows the audit's +0 / -1 / -600),
`python/test_icd_stencil_popattrib_real.py` (the fork's own attrib.c/stencil.c/enable.c; 0.1.93 fails 6
of 8 checks, and the fixed pop with 0.1.93's hooks leaves the card stale).
## 0.1.94 (experimental) — `RETROGL_TNL_REUSE` (measured on `.124`: no gain, stays off), and the 0.1.93 audit's "reuse" group fixed (NOT yet on hardware) (2026-12-16)

Fork branch `retro3dfx-094-reuse` on fork master `26d6ee5` (0.1.93 r10): `08ba675` the feature,
`ffbf107` its review fixes, `6caafb4` the audit fixes. Built `dfce8fe3` (stamped 0.1.94).
**The audit fixes alone** - the same changed lines, no reuse switch - are fork branch
`retro3dfx-094-compactfix` `56d102b` on r10, built `b7ee55df` (Wine: r10's vertex stream), for a
release that drops the switch. Design note, judgements and numbers:
`docs/research/doom3-v5/impl-tnlreuse.md` sections 10-12.

- **`RETROGL_TNL_REUSE` (default off).** A draw that transforms the same buffer-object vertices
  with the same transform, clip planes and viewport as the draw just before it reuses that draw's
  clip coordinates, projected coordinates and clip codes (the clip codes as the clip test left
  them: Mesa's clipper ORs bits into them). The key holds every input of the vertex stage as
  bits; a buffer object takes a fresh 64-bit data generation (`main/retrogen.h`) at creation and
  at every write path. DOOM 3's second and third light-interaction passes are the target
  (research r07 T4a, r14). Values: `0` (default), `doom3` = on only where `RETROGL_EMULATE`
  applies (a value left in `HKCU\Environment` cannot touch another title), `1` = every process.
  Counters are 64-bit and per context; `C:\retrogl.log` says what was reused at each context's
  end. Expected: about +1.5-3 % in DOOM 3 with bump mapping. **Measured on `.124` (build
  `79ebc029`, `vcr-kmd/evidence/perf_1216/tnlreuse/`): no gain** - 640x480 bump ON 11.1 / 11.1
  fps off against 11.0 / 11.1 on (A-B-A-B), 1024x768 9.4 against 9.4, Quake III 121.4 against
  121.8 (never keyed). That run did not keep `C:\retrogl.log`, so how often it reused on the card
  is unrecorded. It stays off by default.
- **Fixed (audit, major): a failed grow left a freed block in use.** Mesa 6.2's `_mesa_realloc`
  frees the old block even when its malloc fails; `RETROGL_TNL_COMPACT`'s four scratch grows
  (on by default in every OpenGL process since 0.1.93) kept the freed pointer and its old size,
  so the next draw that fitted wrote into freed memory and the next grow freed it twice. Now
  `tnlc_realloc` (C realloc's contract), and `fxd3PaletteForDraw` drops its pointer on failure.
- **Fixed: the compaction's sums wrapped** (32-bit, about an hour of DOOM 3): 64-bit, printed as
  doubles (no `%llu` in the Windows 98 / XP msvcrt), counted only for draws really compacted.
- **The gather copies 4/8/12/16-byte elements inline** (it called `_mesa_memcpy` per vertex per
  array). Same bytes.
- **A dropped DOT3/cube draw returns before its texture units are set up.** It used to run
  `fxSetupFXUnits` first: its normal map downloaded when not resident and stamped as just used
  (ranking it above textures that ARE drawn when the texture manager evicts), its combine and
  blend state sent. The state is left pending for the next draw that is drawn. The panel's DOT3
  and cube-map help no longer say a dropped draw costs no CPU work.
- **Not changed, with numbers** (impl note 11): one chunk for big gathered `GL_TRIANGLES` draws
  (7,612 extra pipeline runs in a DOOM 3 demo1 run of 1,182,595 gathered draws, r10 bump ON, and not exact
  for the per-run DOT3 palette), a cost model for range-path vs gather (the compaction measured
  neutral on `.124`), a small-draw floor (no fleet title sends that pattern), dropping a skipped
  draw at dispatch (skip mode ran 13.3 fps with the per-index loopback and with the compaction).

**Off-box evidence** (`vcr-kmd/evidence/tnlreuse_1216/`): under Wine, over a recording fake
glide3x, the vertex stream sent to Glide is the same bits with reuse off, on and `doom3`, over
22 steps on a Voodoo3-like board and 26 with DOOM 3's paths on a Napalm-like one; the ICD's
totals equal the probe's expectation; and with reuse unset this build sends the identical VERTEX
stream as the 0.1.93 r10 release (`def82204`), with `RETROGL_DOT3=skip` too. **Since the second
review the recorder also hashes the effective Glide state each draw sees** (state calls, enables,
texture sources by format and LOD, palettes and the fog table by content; the first runs hashed
vertices only, so a stale state left by a dropped draw could not have shown): the state is the
same bits too - reuse off/on/`doom3`, and this build or `b7ee55df` against r10 - except with
`RETROGL_DOT3=skip`, where the palette differs from draw 1926 of 2095 to the end: r10 downloaded
the DROPPED paletted normal map's palette during its setup, 0.1.94 does not; checked draw by
draw, none of those 170 draws has a paletted texture source, and everything else is equal
(`wine_state_*/`). On `.124`: look at the paletted surfaces drawn right after dropped bump passes
in the `RETROGL_DOT3=skip` captures (impl note 12.3).

- **Second review (2026-12-16).** (1) The guards of the audit fixes ran only where
  `t_array_api.c` contained `tnlc_realloc(`, so taking the fix out again made them SKIP (31
  passed, 46 skipped, 0 failed): they now ask the fork clone's git history
  (`tests/python/icd_fork_history.py`), and the same revert FAILS (3 failed + 38 errors). (2) The
  3dfx Control Panel holds the ICD's capability markers in 1536 bytes (panel 2.3.0, the published
  one) and keeps none on an overflow: this branch alone needs 1395, but merged with the palette
  and cube tracks 1561 - every gated choice would vanish from the panel. Land
  `retro3dfx-094-compactfix` (1425 with both) or publish panel 2.4.x (8192, keeps what fit)
  first; `tests/python/test_icd_caps_fit_panel.py` fails such a landing. If compactfix lands, the
  `RETROGL_TNL_REUSE` bullet above and its tests describe an unlanded experiment: impl note 12.4
  lists what to drop.

**Tests:** `native/test_icd_tnlreuse.c` + `native/t_reuse_pin.h` + `native/retrogen_pin.h`,
`python/test_icd_tnlreuse_source.py`, `python/test_icd_compact_real_mesa.py` (the compaction region
of `t_array_api.c` run verbatim over a failing, quarantining allocator; 0.1.93's grows shown
wrong on the same data), `python/test_icd_audit_reuse_source.py`, `python/test_icd_doom3_source.py`,
`python/test_icd_fork_history.py` (+ the helper `python/icd_fork_history.py`: the guards gated on
the fork's history, a revert shown failing end to end), `python/test_icd_caps_fit_panel.py` (the
capability table against the panel's list).
## 0.1.94 (experimental, NOT yet on hardware) — `RETROGL_DOT3PAL`: the DOT3 palette made cheap, and the 0.1.93 audit's "palette" group fixed (2026-12-16)

Fork branch `retro3dfx-094-palette` on fork master `26d6ee5` (0.1.93 r10): `3c5398e` the feature,
`c1395e9` the audit fixes and the per-vertex loop. Built `d473a9a6` (stamped 0.1.94;
`vcr-kmd/evidence/perf_1216/d3palspeed/`). Design note, proofs and the hardware plan:
`docs/research/doom3-v5/impl-d3palspeed.md`.

- **`RETROGL_DOT3PAL` (default `fast`).** On `.124` (r10) the palette path ran 6.5 % below the
  per-vertex-only path (11.6 against 12.4 fps) with 791,959 palette downloads in 795,867 palette
  draws, and 0.1.93's vertex-mode builder did a hardware division per entry. `fast`: each source
  palette's normals decoded once (a 4-entry cache keyed by the table's address and a generation that
  every palette change, texture deletion and context teardown bumps); an entry built with integer
  multiplies only (x/255 = (x + 1 + (x >> 8)) >> 8, the ratio by one reciprocal per palette) -
  bit-exact to 0.1.93's builders, proven over every value they can be given; a flat palette (light
  vectors that disagree) keyed without its light texel, so a run of them shares one download; a
  palette the table already holds at the card's 6-bit precision not sent again. `0` = 0.1.93's
  builders and download policy for an A/B; `nodl` = a measurement (no download while a DOT3 palette
  is in the table - a wrong picture on purpose).
- **Fixed (audit, every mode):** a constant (stride-0) light vector - a unit whose texcoord array is
  off - was "no light" (the draw kept another surface's palette and got no per-vertex term); a
  texture's own palette rewritten in place, or a freed texture's palette address handed out again,
  kept a stale DOT3 palette while the key matched (the generation is now compared in `0` too, and
  the dead `d3palSerial` is gone); a failed grow of the per-vertex scratch left a freed block in use
  (`_mesa_realloc` frees it when it fails - now a new block first, the old one freed on success); the
  flat palette was re-sent for every incoherent draw (`fast`).
- **Exact, every mode:** the per-vertex loop writes the alpha alone (R, G, B are 1.0 from the
  allocation) and tests the array size and the cube kind once per draw (~27 instructions a vertex
  against ~45; `rsqrtss` kept, pinned by a code-generation test). Also: `gl3DfxSetPaletteEXT` clears
  the in-table flag; the `caps:` log line no longer drops its tail past 1 KB.

**Off-box evidence** (`vcr-kmd/evidence/perf_1216/d3palspeed/wine_d473a9a6/`,
`tools/d3pal_wine.sh`): under Wine, over a recording fake glide3x that hashes the vertex bytes and,
at every draw call, the palette table as the card would hold it, `fast`, `fast` named and `0` give
the card the same vertices and table at every draw in both `RETROGL_DOT3` modes, and the 0.1.93 r10
release's except at the two fixed cases; `nodl` differs (the check sees a stale palette); downloads
20 against 26 (vertex mode). Rebuilt from `c1395e9` by a second agent: the same bytes but the time
stamps and the checksum.

**Tests:** `native/test_icd_d3palspeed.c` + `native/fxd3pal_pin.h`, `native/test_icd_doom3.c`
(+1: the stride-0 light) + `native/fxdoom3_pin.h`, `python/test_icd_d3palspeed_source.py`,
`python/test_icd_doom3_source.py`.

## 0.1.94 cube track (experimental, NOT yet on hardware) — `RETROGL_CUBEMAP=face`: DOOM 3's skies and reflections drawn on the card face by face (default stays `skip`), and the 0.1.93 audit's cube findings fixed in every mode (2026-12-16)

Fork branch `retro3dfx-094-cube` on fork master `26d6ee5` (0.1.93 r10): `78d7cc3` the face mode,
`6639574` the four audit fixes of the cube path (and the face slot taken from `fxd3_emit_units`),
`21ecaae` the palette guard. Built `779a0d0a` (stamped 0.1.94, `vcr-kmd/evidence/perf_1216/cubeface/`).
Design note, cost and the `.124` plan: `docs/research/doom3-v5/impl-cubeface.md` (research `r03` T1/T2).
This entry was written at the 0.1.94 integration (the track left it to it).

- **`RETROGL_CUBEMAP=face` (new value; default `skip` = 0.1.93 r10).** 0.1.93 samples a cube map
  only inside DOOM 3's DOT3 pattern and DROPS every other cube draw before T&L - skies, glass
  reflections, item shells: about 4,750 draws in the 1024x768 bump-on `timedemo demo1` on `.124`.
  In face mode every cube face level is ALSO stored as a hidden 2D texture through the ordinary 2D
  path (format, compression, every mip level; texture memory only at its first face draw), and a
  draw whose one unit holds a complete cube (the other nothing or a 1D/2D texture, no DOT3 combine,
  no two-sided walk, no colour-sum pass) becomes `FXD3S_CUBE`: its triangles go to a face binner
  (`fxcube.c`). Per triangle (`fxcube.h`): all three directions on one face - drawn as it is with
  that face's projective coordinates (s_h, t_h, q), so the chip's per-pixel divide gives ARB table
  3.21's lookup at the perspective-correct direction; directions on different faces - split along
  the face boundaries (Sutherland-Hodgman, a shared original edge cut at bit-identical points), each
  piece drawn with its own face: exact per pixel, no extra fill. Bins per face are drawn at the
  render finish, at most six texture switches a draw when the state makes the order irrelevant
  (additive blends, modulate, an opaque depth test with writes), else in submission order. A split
  piece under `GL_EQUAL` with depth writes off is drawn `GL_LEQUAL` `FXCF_SPLIT_BIAS` (16) steps
  nearer, restored after. Not drawn, counted: points and lines, flat shading, two-sided lighting,
  a software polygon offset, unfilled or stippled/smooth polygons, and anything needing software
  (never sent to swrast). Cost: well under 1 ms of a ~80 ms DOOM 3 frame (estimate); a second
  system copy of every cube face.
- **Fixed, every mode (the 0.1.93 audit's cube group):** every deleted cube leaked
  (`fxDDTexDel` returned before `_mesa_delete_texture_object` for an object with no `tfxTexInfo` -
  every cube - so the object, its face images and its stored faces stayed; DOOM 3 purges its level
  cubes at each map load): now freed and forgotten by the cube-kind cache, counted (`cube
  object(s) freed`). A face specified with NULL pixels got no storage, so the sub-images that fill
  it never reached the DOT3 lookups: now zeroed storage (`fxcm_keep`), counted. A NULL dereference
  in `fx_check_IsInHardware` for a DOT3 cube unit with no level-0 image: the border test reads the
  base level. A cube bind, face upload or cube `glTexParameter` changed `d3state` with no texture
  setup: `fxCheckIsInHardware` raises `FX_NEW_TEXTURING` itself (`fxd3_resetup`), counted.
- **Found by RUNNING the driver (`21ecaae`):** a paletted cube's hidden faces carry its indices but
  not its palette, so with the shared palette off a face draw would read empty tables (black): such
  a draw is dropped and counted (`fxcf_palette_ok`); under `GL_SHARED_TEXTURE_PALETTE_EXT` it is a
  face draw.
- **Logged and counted:** the creation line says `RETROGL_CUBEMAP=face`; `cubeface totals:` at
  destruction (draws drawn, in submission order, triangles, splits and pieces, face switches, relaxed
  batches, hidden levels and stale ones, and every drop by reason); `doom3 totals` gains the NULL
  faces, the cube objects freed and the setups raised. Marker `RETROGL_CAP:RETROGL_CUBEMAP=face`.

**Tests:** `native/test_icd_cubeface.c` (16) + `native/fxcube_pin.h`, `native/test_icd_doom3.c`
(`fxcm_keep`, `fxd3_resetup`), `python/test_icd_cubeface_source.py`, and
`python/test_icd_cubeface_real_driver.py` with `native/harness/icd_cubeface_real.c`: the fork's
Mesa core and its true `fxddtex.c`/`fxcube.c`/`fxdd.c`/`fxtris.c`/`fxtexman.c` RUN natively - 23
internal formats and colour index byte for byte in both copies, every audit fix by behaviour (16
checks fail on `78d7cc3`, 1 on `6639574`, all pass on `21ecaae`, clean under AddressSanitizer).

## 0.1.93 r10 — the two DOT3 defects of 0.1.93, fixed: the normal map sampled at its own coordinates, cube faces stored whole (2026-12-16)

Fork `retro3dfx-093-fixes` (`d67d4fe` r9 + `26d6ee5` r10 on 0.1.93's `975be02`), landed on fork
master; built `def82204` (stamped 0.1.93). Found by an adversarial audit of 0.1.93 (five reviewers,
every finding independently verified: 40 confirmed, 5 refuted).

- **The bump detail came from the light vector, not the surface (r9).** A DOOM 3 bump draw has both GL
  units enabled (unit 0 the paletted normal map, unit 1 the normalisation cube), so
  `fxChooseVertexState` swapped the sources (`tmu_source {1,0}`) and emitted unit 1's light vector on
  ST0 - which the normal map, drawn single-TMU, samples - times a stale scale (the cube has no
  DriverData). The palette lookup read the map at `(L.x, L.y)`. Now `fxdoom3.h` `fxd3_emit_units`: a
  palette DOT3 draw emits unit 0's coordinates only, a per-vertex DOT3 draw (drawn untextured) none,
  every other draw what GL enabled.
- **Cube faces were stored garbled (r10).** `fxcmStoreFace` and the cube branch of
  `fxDDTexSubImage2D` called the face TexFormat's own store (`_mesa_texstore_rgba`) with the BASE
  format, which copies `components(base)` bytes per texel of an image already expanded to four: DOOM
  3's GL_RGB8 32x32 normalisation cube (every configuration) was squashed into 3/4 of each row and its
  last quarter never written, so the per-vertex light term and the palette's light texel read
  misplaced or uninitialised texels, and `fxcm_kind` never recognised the normalisation or one-colour
  cube (r8's shortcut never fired). Now `fxcm_store`: Mesa's 32-bit store into rgba8888_rev, which
  expands every colour base the GL way into the same R,G,B,A bytes. A (re)specified face drops the
  cube's cached kind (`fxcmForget`), and `doom3 totals` counts the kinds classified.

**Measured** (`.124`, one boot, `vcr-kmd/evidence/perf_1215/doom3_093/` round 6): bump mapping ON
(`image_useNormalCompression 1`) 11.6 fps at 640x480 (r8 in the same boot 11.3), 9.4 at 1024x768;
`RETROGL_DOT3=draw` 12.0; DOOM 3's default normal maps 12.4 (r8 12.1) - the log reads `cube objects
classified 1 normalisation`. The captures show the relief where the surfaces model it.

**Tests:** `native/test_icd_doom3.c` (`fxd3_emit_units`, the buggy choice pinned),
`python/test_icd_doom3_source.py` (the emit mask, both cube stores),
`python/test_icd_cube_store_real_mesa.py` (the cube store through the REAL Mesa store, mutation-checked).

## 0.1.93 — DOOM 3 on the stock exe: cube maps + DOT3 + two-sided stencil emulated, constant polygon offset in hardware, glDrawElements without the per-index loopback, AA-only LOD bias, capability markers (2026-12-15)

**Why.** DOOM 3 1.3 refuses to start without `GL_ARB_texture_cube_map` and
`GL_ARB_texture_env_dot3` (`R_CheckPortableExtensions`), and the VSA-100 has
neither: no cube sampler, and combiners that work per channel - nothing sums
R+G+B, so no dot product. 0.1.92 ran DOOM 3 only through a patched exe
(`DOOM3_V5.exe`, the start check skipped), which never draws the bump pass, and
the game was CPU-bound (12.7 fps at 640x480, software T&L 43 % of the frame).
The user asked for the features DOOM 3 needs, the ReinventFX article's feature
set, and the right balance of work between the 2 GHz CPU and the 4-chip card.
Research: `docs/research/doom3-v5/` (r01-r14; r14 is our own GL trace of one
frame).

**What it is.** Fork branch `retro3dfx-093` on 0.1.92's `a82c7e1`, landed on fork
master as `975be02` (built `d72360b1`; the hardware rounds ran r1, r4-r8 - each
build's md5 is in `vcr-kmd/evidence/perf_1215/doom3_093/README.md`). Every
feature has a switch, read once at the first board open (`fxdoom3.h`), logged
at context creation, counted in the context totals, and declared as capability
markers for the 3dfx Control Panel (`fxcaps.h`):

- `RETROGL_EMULATE` (default `doom3`): which process sees the emulated
  extensions - an image named `doom3*.exe` by default, `all`, or none. Every
  other game keeps 0.1.92's extension string.
- `RETROGL_DOT3` (default `vertex`): `GL_ARB_texture_env_dot3` (+ the EXT name).
  DOOM 3's bump pass (unit 1: COMBINE `DOT3_RGBA` of a cube texture and
  PREVIOUS; unit 0: the normal map) is drawn in ONE hardware pass: unit 0's
  palette is replaced, for that draw, by GL's DOT3 formula applied to every
  palette normal and the cube texel at the draw's mean light direction, in the
  palette's alpha (ARGB 6666), so the TMU's palette lookup IS the dot product.
  The CPU work is 256 dot products when the light texel changes, plus one
  ~1 KB palette download; the card does the rest. Exact where the light vector
  is constant over a draw (DOOM 3's ambient cube), one direction per surface
  for point lights. That one direction per draw (`draw`, the first builds)
  rendered DOOM 3's player hand and weapon BLACK on `.124`: on a curved,
  skinned model every vertex's light vector is in its own tangent frame, their
  mean is short and points nowhere, and N.L came out ~0 for the whole model.
  So the default, `vertex` (r6), splits the product: per VERTEX the light's
  cosine on the flat normal (the cube sampled at that vertex's own light
  vector) goes into the iterated alpha; per DRAW the palette holds each
  normal's term as a RATIO to the flat normal's, halved, and the combine
  doubles their product back (room for bumps facing the light more than the
  surface). A draw whose light vectors disagree (mean length under 1/2) gets a
  flat palette, the per-vertex term lighting it alone. The hand is lit again.
  The per-vertex cube lookup cost 6 % of the frame (r6: 11.3 fps against 12.0
  for one direction per draw), so r8 computes the term without one when the
  cube is DOOM 3's normalisation cube (max(0, z/|v|)) or one colour on every
  face (the ambient cube: one term per draw), told by sampling four directions
  once per texture object.
  DOOM 3 sends paletted normal maps only with `image_useNormalCompression 1`.
  A DOT3 draw on an UNPALETTED normal map - DOOM 3's generated flat one (12 %
  of the bump draws on `.124`), or every map under the game's default
  `image_useNormalCompression 2` - is drawn untextured with the per-vertex
  term as its alpha (r7): exact for the flat map, and without the cvar the
  game still gets per-vertex lighting instead of none. `draw` drops such a draw
  (it has no per-vertex term). `skip` drops every DOT3 draw before T&L.
- `RETROGL_CUBEMAP` (default `skip`): `GL_ARB_texture_cube_map`. Faces are kept
  in system memory (level 0, RGBA8, at most 256 x 256) for the DOT3 lookup and
  never reach texture memory; a draw that samples a cube map any other way
  (skies, reflections) is dropped before T&L.
- `RETROGL_STENCIL2S` (default on): `GL_EXT_stencil_two_side`, hardware
  stencil only. A two-sided draw is transformed ONCE and walked twice over the
  same vertices (Mesa's multipass hook): GL back faces with the back stencil
  state, then front faces with the front state, the card culling the other
  facing each time. Exact when the faces' stencil updates commute (ALWAYS/NEVER,
  full write mask, KEEP/INCR_WRAP/DECR_WRAP, no depth or colour writes -
  DOOM 3's shadow volumes); any other two-sided state goes to software. The
  stencil state is now read from Mesa per face (the hooks used to keep
  whichever face was set last), and a stencil clear uses the front write mask.
- `RETROGL_ZBIAS` (default on, every process): `glPolygonOffset(0, units)` -
  every offset DOOM 3 sets - is the chip's depth bias (`grDepthBiasLevel`, one
  unit = one depth step, which is what Mesa's software offset adds), so shadow
  volumes and decals keep the batched path.
- `RETROGL_TNL_COMPACT` (default on, every process; `tnl/t_array_api.c`):
  Mesa 6.2 sent a `glDrawElements` whose largest index is 3000 or more, or not
  below the index count, through `glArrayElement` per INDEX - every shared
  vertex transformed once per reference. DOOM 3's light-culled interactions and
  capless shadow volumes are that case. A dense referenced range is rebased
  (arrays pointed at the first vertex, no copy); a sparse one is gathered into
  compact arrays in whole-triangle chunks under the vertex-buffer size.
- `RETROGL_AA_LOD_BIAS` (default none): a texture LOD bias forced only while
  the context renders with anti-aliasing (`auto` = -0.5, or a number in
  [-2, 0]); a non-zero `FX_LOD_BIAS` still wins (`0` is the same as unset - corrected in
  0.1.94, whose log line says so too).
- Without a switch: `glPrioritizeTextures` no longer raises `_NEW_TEXTURE`
  when the driver has no priority hook (DOOM 3 calls it ~2,800 times a frame);
  the Napalm combine maps `SUBTRACT` and `ADD_SIGNED` and passes Arg0 through
  for any other mode instead of sending uninitialised structs to Glide.

**Measured** on `.124` (V5 6000, 4 chips no AA, 32-bit, Athlon XP 2400+,
`timedemo demo1 usecache`, Low spec, one clean boot per round,
`vcr-kmd/evidence/perf_1215/doom3_093/`):

| arm (stock `DOOM3.exe` unless named) | 640x480 | 1024x768 |
|---|---|---|
| 0.1.92, `DOOM3_V5.exe` (start check patched out: no bump pass; other boots) | 12.7 | 10.7 |
| 0.1.93 r1, `DOOM3_V5.exe`, `RETROGL_EMULATE=0` (0.1.92's path + depth bias + priority fix) | 12.9 (12.8 with `RETROGL_ZBIAS=0`) | - |
| **0.1.93, bump pass skipped** (`RETROGL_DOT3=skip`) | **13.3** | **11.0** |
| **0.1.93, bump mapping ON** (`image_useNormalCompression 1`) | **12.1** | **9.7** |
| skipped / bump ON with `r_useTwoSidedStencil 0` | 12.9 / 11.7 | - |
| skipped / bump ON with `RETROGL_TNL_COMPACT=0` | 13.3 / 12.0 | - |
| **r8 (the release), bump pass skipped** | **13.2** | - |
| **r8, bump mapping ON, `vertex`** (`image_useNormalCompression 1`) | **11.3** | **9.5** |
| **r8, DOOM 3's default normal maps** (no cvar: per-vertex lighting alone) | **12.1** | - |
| r6, bump ON, `draw` (one light direction per draw) / `vertex` | 12.0 / 11.3 | - / 9.5 |

The first rows are round 2 (build r4, one light direction per draw); the r8 rows
are round 5, the r6 row round 4 - each a single boot. Same boot (round 2):
two-sided stencil **+3.1 % / +3.4 %**; bump mapping costs 9 % at
640x480 and 12 % at 1024x768, and with it on the stock exe runs within 5 % of what
0.1.92 did without it. The stock exe reports `...using GL_ARB_texture_cube_map`,
`...using GL_ARB_texture_env_dot3`, `...using GL_EXT_stencil_two_side`,
`ARB path ENABLED (ACTIVE)` and `Using two sided stencil`. The ICD's totals for the
bump-on 1024x768 run: 794,785 DOT3 draws with 790,099 palette downloads (the light
texel changes from draw to draw), 107,406 dropped because DOOM 3 had not palettized
that normal map, 36 cube faces stored, 4,750 sky/reflection draws dropped, 253,373
two-sided draws walked twice over one transform. **Compaction measured nothing**
(13.3 / 13.3, 12.1 / 12.0) although it handled 1.8 million draws with no per-index
loopback left: Mesa's own range path already took most of DOOM 3's draws, so the
loopback it removes was a small share - the estimate (+4.5-7 %) was wrong. It stays
on: same picture (see the captures), no cost.

**The first build advertised nothing.** Its extension block sat inside
`fxDDInitExtensions`' `#if 0` region (the `EXT_cull_vertex` anchor), so DOOM 3
printed `GL_ARB_texture_cube_map not found` while `C:\retrogl.log` said the
process GETS the emulated extensions. A text-only source check passed it; the
check now strips `#if 0` regions first. r2 (`8ad8425d`) fixed it.

Tests: `tests/native/test_icd_doom3.c` (15) + `fxdoom3_pin.h`,
`tests/python/test_icd_doom3_source.py` (12); the panel's in
`tests/native/test_3dfxctl_logic.c` and `tests/python/test_3dfxctl_*.py`.

## 0.1.92 — `RETROGL_TEXCOMPRESS=force`: a plain RGB/RGBA texture is stored as FXT1 too, except while the game updates it in place (2026-12-15, opt-in; review fix the same day: a reload is not an update in place; measured on `.124` the same day: +9 to +31 % without AA)

**Why.** On this card anti-aliasing multiplies the memory traffic per pixel, and
FXT1 textures cut it. Quake III's own compressed request (stored as FXT1 since
0.1.86) on `.124`, 4 chips, 32-bit:
- without AA, +6 % (0.1.89: 109.7 → 116.7 fps at 1024x768);
- at 2x/4x/8x AA, +25-27 % (1024x768: 61.7 → 77.3, 32.9 → 41.8, 12.9 → 16.3;
  800x600: 93.0 → 118.5, 46.8 → 59.0, 24.1 → 30.5;
  `vcr-kmd/evidence/perf_1215/aa_rounds/` `cfg6-8_*` against `passB_cfg6-8_*`).

But Quake II, Counter-Strike 1.6 and most titles never ask for compression, so
game mode never compresses their textures. A 2026 project (ReinventFX, a
CPU-side "glide3x HSR" on VSA-100 cards) lists "FXT1 now forceable" among its
gains; this is ours, in the ICD, opt-in.

**What it is.** Fork branch `retro3dfx-092`, commits `3200a5f` and `a82c7e1`
(the review fix, below) on 0.1.91's `841ae17`. `RETROGL_TEXCOMPRESS` gains a
third word:
- unset / `1` / `game`: 0.1.91 exactly (the decision is 0.1.91's field for
  field, and no new code runs - below);
- `0` / `off`: 0.1.91's off;
- `force`: game mode for every compressed request, and on a Voodoo4/5 a PLAIN
  RGB or RGBA request of a 2D texture is stored as FXT1 too -
  `GL_COMPRESSED_RGB_FXT1_3DFX` / `GL_COMPRESSED_RGBA_FXT1_3DFX`, compressed,
  exactly as game mode stores an S3TC request;
- any other value: the default, named in the `texcompress:` line (which now
  lists `force` among the words). `2` is not a word: `force` is.

Eligible: the 18 plain formats of Mesa's `_mesa_base_tex_format` RGB and RGBA
groups (3, 4, `GL_RGB`, `GL_RGBA`, `GL_R3_G3_B2`, `GL_RGB4`..`GL_RGB16`,
`GL_RGBA2`..`GL_RGBA16`, `GL_RGB5_A1`, `GL_RGB10_A2`) - never alpha, luminance,
intensity, colour index or depth; a 2D texture on a Voodoo4/5 (a 1D one is kept,
FXT1 is 2D only); a size Mesa's FXT1 encoder takes (every power-of-two level
does, so this refuses nothing today); and a texture the game does not update in
place, stored one way throughout. Decided in the same pure helper,
`fxtexcomp.h` `fxtc_teximage()`, which gains a force input (`fxtc_lvl`):
`fxDDTexImage2D` fills it only in force mode on a Voodoo4/5 and passes NULL
otherwise, and with NULL the answer is `fxtc_compressed()` - the 0.1.91
decision, kept intact - field for field.

**Not a texture the game updates in place.** Mesa 6.2 cannot update an FXT1
level in place correctly. It refuses a `glTexSubImage2D` / `glCopyTexSubImage2D`
into a compressed level unless its offsets are multiples of 4 and its size a
multiple of 4 or the whole level (`teximage.c` `subtexture_error_check` /
`copytexsubimage_error_check`: `GL_INVALID_OPERATION` / `GL_INVALID_VALUE`, the
update is lost). What it lets through, its FXT1 store encodes as whole 8x4
blocks from the block it rounds the offset down to (`texstore_rgb_fxt1`; its
`ASSERT(dstXoffset % 8 == 0)` is compiled out of this build). Built from the
fork and run on the host, a 4x4 update 4 texels in rewrote texels it was never
given (`test_icd_fxt1_codec_host.py`). And re-encoding per update costs CPU:
Quake II re-fills its dynamic lightmap every frame a dynamic light shows. So,
in force mode only:
- **three wrappers in the context's execute table** (`fxddtex.c`
  `fxtcForceInstall`, called from `fxMesaCreateContext` only when the mode is
  force on a Voodoo4/5; every caller of `glTexSubImage2D` reaches them - the
  DLL's own exports, the ICD table `fxicd.c` hands opengl32,
  `wglGetProcAddress`, display-list execution). A `glTexSubImage2D` /
  `glCopyTexSubImage2D` that writes a forced level of the bound 2D texture
  turns EVERY forced level of that texture back to uncompressed (flushing what
  was drawn with it first), BEFORE Mesa checks the call. The call then meets a
  plain level, exactly as in 0.1.91. A call Mesa refuses anyway (inside
  `glBegin`/`glEnd`, a bad level, nothing to write) passes untouched;
- **turning a level back** (`fxtc_unforce_level`): `fxDDChooseTextureFormat`'s
  choice for the request that made it (internal format, source format/type,
  all recorded), filled with the level's FXT1 texels decoded - the picture the
  card showed - and stored without a second pass of the pixel transfer
  operations. IntFormat, IsCompressed, CompressedSize, TexFormat, both fetch
  functions and the Glide format are what 0.1.91 gives that `glTexImage2D`.
  The texture leaves texture memory and Mesa re-tests its completeness;
- **a `glCopyTexImage2D`** (a texture drawn from the framebuffer) **and a
  same-size re-specification of a forced level within 64 SwapBuffers of its
  previous one** (a cinematic re-uploaded every frame - Quake II's
  `Draw_StretchRaw`) are stored as asked and turn the texture's other forced
  levels back. Quake II's cinematic texture is encoded once, not once a frame;
- the texture is then marked (`tfxTexInfo.fxtcInplace`) and kept uncompressed
  **while the game keeps writing it**. Every write renews the mark. A
  specification more than 64 swaps after the texture's last write is a reload,
  decided afresh, so it can be FXT1 again (the review fix below). The first
  build never forced a marked texture again until it was deleted. Quake II
  deletes no lightmap page, so from the second map of a session no page was
  FXT1. Corrected claim: **a Quake II lightmap page is FXT1 from each map
  load** until the game writes it in place. Per the 3.20 ref_gl source (not
  re-read here), that happens when a switchable light changes the page. One
  dynamic-lightmap texture, re-filled every frame a dynamic light or an
  animated light style shows, goes back at the first such frame. The first
  build's sentence here ("goes back at its first dynamic light") held only for
  the first map;
- **forced whole or not at all** (`fxtc_peers`). Mesa's completeness test
  compares each level's texel format with the base level's
  (`texobj.c`), so a level stored another way turns the texture's forced
  levels back first: an alpha/luminance/compressed request, a
  `glCompressedTexImage2D`, RGB beside RGBA (two FXT1 formats where 0.1.91 had
  one 8888), a 565 choice beside an 8888 one. A texture is therefore complete
  exactly when 0.1.91 makes it complete. A random-sequence model of
  uploads, updates, copies and precompressed levels (96,000 steps) holds this
  after every step.

**Review fix (fork `a82c7e1`): a reload is not an update in place.** Same
version: the first 0.1.92 build (`8b4be19e`, from `3200a5f`) never ran on
hardware, and this one replaces it.
- **The finding.** The first build marked a texture "updated in place" at ANY
  same-size re-specification of a forced level, and never forced a marked
  texture again. Quake II re-specifies every lightmap page at each map load:
  `LM_UploadBlock`'s `glTexImage2D` of `TEXNUM_LIGHTMAPS+n`, 128x128, format
  3. It never deletes a page.
- **What the review's harness showed** (the true header, with the inputs
  `fxDDTexImage2D` computes). A page never written in place was FXT1 on map 1,
  kept as "same-size re-upload" on map 2, and kept as "inplace" from map 3. A
  page with one `glTexSubImage2D` on map 1 was "inplace" from map 2. None of it
  reached the log. A single-level texture has no other level to turn back, so
  its turn-back line was never written. GLQuake-lineage renderers that keep
  fixed `lightmap_textures` names take the same path (GoldSrc derives from
  GLQuake; not checked here).
- **The fix: an update in place is writes that keep coming.** The clock is
  `rgl_swaps`, the `wglSwapBuffers` counter `fxwgl.c` already keeps.
  `fxtexcomp.h`:
  - `FXTC_QUICK_SWAPS` = 64 and `fxtc_quick(age)`;
  - `fxtc_lvl.inplace_age`: swaps since the texture's last write;
  - `fxtc_lvl.respec_age`: swaps since the forced level's previous
    specification.
- **The rule.** A same-size re-specification of a forced level marks the
  texture only within the window, so a cinematic is still caught on its 2nd
  frame. A mark whose last write is older than the window expires
  (`fxtc_store.expire`; the caller clears it). The level is then decided as a
  new texture's, and is forced again (`fxtc_store.again`). Forced whole or not
  at all still holds: a mipmapped texture whose levels were turned back keeps
  meeting plain levels beside each one it re-specifies, so it stays
  uncompressed, as it did in the first build. Single-level textures (Quake II's
  and GLQuake's lightmap pages) and chains still forced when reloaded are the
  ones forced again.
- **The write times.** Each level keeps one: `tfxMipMapLevel.fxtcWriteSwap`, in
  force mode only. It is not kept in `tfxTexInfo`, whose size the 0.1.92 flag
  left unchanged (it took a padding byte), so no function outside force mode
  changes. It is stamped at every specification (`fxtc_force_apply`, the force
  block of `fxDDCompressedTexImage2D`). The sub-image wrapper stamps a write
  into a forced level, or into a texture carrying the mark, so the mark lives
  while such writes keep coming. `fxtc_force_inputs` reads the texture's
  newest write (this level's previous one, and every level holding an image)
  before `fxtc_force_apply` stamps the level.
- **Why 64.** A 15 Hz video stays a stream up to 960 frames a second, and Quake
  II's per-frame cinematic is 1 swap apart. 64 swaps is 0.37 s of Quake II at
  the 171 fps it read on `.124`, and no map is reloaded that soon in play. A
  reload that soon (`map base1; map base2` on one line) is kept uncompressed
  for that map and decided afresh at the next one.
- **The CPU bound.** A level re-specified at one size is FXT1-encoded once if
  its writes come within the window, and at most once per 65 swaps if they do
  not. Written by `glTexSubImage2D` instead, it is encoded once and decoded
  once, whatever the period. Unchanged from the first build: a texture
  re-specified at ALTERNATING sizes is not caught by either rule, and each of
  its specifications is encoded.
- **A swap counter that never moves** makes every age 0, and then the answer is
  `3200a5f`'s field for field. That would be a game presenting through no
  `wglSwapBuffers` of this DLL, for instance through the exported
  `wglSwapLayerBuffers`, which does not count.
- **After the fix,** the harness reads: both pages FXT1 at every map load
  ("again: a reload" from map 2), and one turn-back log line per in-place write
  that ended a forced page. `test_icd_texcompress.c`
  `quake2_lightmap_pages_are_fxt1_at_every_map_load` replays a three-map
  session (5,000 frames a map), with the dynamic lightmap re-filled and a page
  written in place once a map. Held still, its clock reproduces the review's
  result exactly.
- **The log.** The re-specified level's own turn-back is counted with the
  others and logged. A level forced again is counted (`fxtc_reforced`) and
  logged (the first 16 and every 256th):
  `texture N level L specified again S swap(s) after the texture's last write
  (more than 64: a reload, not an update in place) - stored as FXT1 again (#k)`.

**A decoder finding.** Mesa's `fxt1_decode_1(texture, width, i, j)` finds a
texel's block as `(j/4)*(width/8)+i/8`, while the encoder writes `ceil(w/8)`
blocks to a block row. So with the level's true width, a level narrower than 8
and taller than 4 (4x8, 2x16, 1x32 - the small mipmaps of a tall texture)
decodes row 4 and below from the first block row. Mesa's own codec, built on
the host, decodes 9 of the 36 power-of-two sizes up to 32 a side wrong that
way. Turning a level back hands the decoder the width rounded up to a block
(`fxtc_fxt1_row_width`), which decodes all of them right. The same flaw is in
the driver's FXT1 fetch functions (`fetch_rgb_fxt1`). Those are used only by
software fallbacks and `glGetTexImage`, for every compressed level since 0.1.86.
It is left as it is: unset must stay 0.1.91.

**What an application sees.** A forced level answers `glGetTexLevelParameter`
like an S3TC level stored as FXT1: `GL_TEXTURE_INTERNAL_FORMAT` reads the FXT1
format and `GL_TEXTURE_COMPRESSED` true. Once turned back, it reads what it
asked for. FXT1 is lossy at 4 bits a texel. With force, the lightmaps, HUD and
font textures a game never updates are compressed too, as the period drivers'
"force compression" options did. A texture the game re-uploads whole at the
same size within 64 swaps of the last upload is not forced again while the
re-uploads keep coming, even a static one. One re-uploaded a map later is
forced again.

**Cost.** Every forced level is FXT1-encoded when it is specified. Mesa's encoder
measured 0.36 ms for an RGB and 0.36-0.68 ms for an RGBA 256x256 level on the
dev host (0.17-0.33 us per 8x4 block). The decoder took 5.7 ns a texel, 0.37 ms
for a 256x256 level turned back. The Athlon XP in `.124` will be several times
slower; that is not measured. It is a level-load cost, plus one decode per
texture turned back. Since the review fix it is paid at every level load, not
only the first: a Quake II lightmap page costs one encode per map load, plus
one decode if the game then writes it in place.

**Log.**
- The context's `texcompress:` line names force.
- The first plain level force stores is logged as it happens, and so are the
  first 16 turn-backs and every 256th after (cause and level count:
  `texture N updated in place (glTexSubImage2D/glCopyTexSubImage2D) - 1 forced
  level(s) back to uncompressed`). Since the review fix this includes a
  texture whose only forced level is re-uploaded uncompressed as an update in
  place (`re-uploaded at the same size soon after its last upload`), and the
  first 16 levels forced again after a reload, and every 256th after. They go
  through `rgl_log_x` in `fxwgl.c` (`_vsnprintf`, already imported), because a
  game force-killed at its quit writes no totals.
- `texcompress totals` in force mode gives the levels forced (and how many of
  them were specified again more than 64 swaps after the texture's last
  write: a reload), the levels kept by reason (in place, framebuffer copy,
  same-size re-upload, mixed, 1D, size), the levels that went back to
  uncompressed and in how many turn-backs, and the compressed requests as
  game mode counts them.
- The other modes' lines are 0.1.91's.

**Unset = 0.1.91 call for call.**
- Every new path runs only under `fxtc_mode_cur == FXTC_FORCE`: the force inputs,
  the wrappers' installation, the old-state capture in `fxDDTexImage2D`, and the
  force-only block of `fxDDCompressedTexImage2D`. The level and texture flags are
  written only there (CALLOC zero otherwise). With the switch unset the context's
  execute table is the one Mesa built.
- Shown three ways:
  - the native test: every internal format value, with and without every force
    input, answers in the other modes as `fxtc_compressed()`;
  - the python test pins each guard and who calls each force function;
  - the binaries: after padding and in-function branch offsets are normalised,
    5,864 of 0.1.91's functions are instruction-for-instruction identical in
    0.1.92.
- The 5 that differ are the 5 whose source changed: `fxDDTexImage2D`,
  `fxDDCompressedTexImage2D`, `fxMesaCreateContext`, `fxMesaDestroyContext` and
  `fxSetupShadowReset`, where `fxtc_mode` is inlined with the new word.
- 7 functions are new: the three wrappers, `fxtcForceInstall`,
  `fxtc_before_subimage`, `fxtc_unforce_object` and `rgl_log_x`.
- The 0.1.91 compared is `841ae17` rebuilt here. It differs from `ecfe084e` only
  in the PE timestamp and checksum bytes.
- The review build compares the same way against `ecfe084e`: the same 5,864
  functions identical, the same 5 differ, the same 7 are new. Against the
  first 0.1.92 build (`3200a5f` rebuilt here, 6 bytes from `8b4be19e`: the
  timestamps and checksum), only the 5 functions the fix touches differ:
  `fxDDTexImage2D`, `fxDDCompressedTexImage2D`, `fxMesaDestroyContext`,
  `fxtc_before_subimage` and `fxtc_unforce_object`.

**3dfx Control Panel: not changed.** The Texture compression row cannot take a
third choice cleanly. The panel checks an ICD per setting NAME
(`ctl_icd_ignores`: the name as a whole C string in the DLL), and ICD 0.1.89-0.1.91
carry `RETROGL_TEXCOMPRESS` but read `force` as an unknown value, the default.
So with those ICDs installed, "Force" would apply, report [OK] and change
nothing - the failure the panel's table rule exists to prevent. A value-level
check needs a marker only an ICD that reads the value carries. `force\0` is not
one: 0.1.91 already holds that byte string as the tail of three mingw symbol
names. The panel's 2.2.1 source (the review fixes of the published 2.2.0) is
also not on master yet. Recorded, not built.

**Build.**
- `build-mesafx-retail.sh` with `.buildnum` 91 → 92 (the stamp is not
  committed), from `a82c7e1`: 2,800,034 bytes, md5
  **`e51a87e962ad687fa1c4f51a34ebc877`**, `GL_VERSION` carries
  `[voodoo-cleanroom 0.1.92]`. It replaces the first 0.1.92 build (`3200a5f`:
  2,798,465 bytes, md5 `8b4be19e790d613bdbd128d164e85715`, never run on
  hardware).
- `-march=pentium3 -mtune=pentium4 -mfpmath=sse` on all 167 compile lines.
- Rebuilt from the commit, the DLL differs from `e51a87e9` only in the PE
  timestamp and checksum bytes (7 bytes).
- The import table is identical to 0.1.91 `ecfe084e`: 188 imports (glide3x 66,
  GDI32 17, KERNEL32 39, msvcrt 50, USER32 16). The 966 exports are identical.
- No SSE2, SSE3, SSSE3 or SSE4 instruction (operand-based scan, the classes of
  `scripts/gamegate/isascan.py`, with the mingw objdump). The SSE1 count is
  62,852, the same as 0.1.91.
- No new compiler warning: 284 warnings, the same 81 distinct ones as 0.1.91
  built the same way (and as `3200a5f`, compared line for line without the
  line numbers).

**Hardware A/B (2026-12-15, `.124`, e51a87e9, 4 chips no AA, one clean boot, the same DLL in every
cell - `vcr-kmd/evidence/perf_1215/forcefxt1/`).** Unset against `force`:
- Quake II 1024x768x32 174.3 / 174.2 -> **190.6** (+9.4 %); real 16-bit (`RETROGL_COLOR16=1`) 219.5 -> 225.1
  (+2.6 %); 1600x1200x32 88.5 -> **104.5** (+18.1 %).
- Quake III 1024x768x32 uncompressed 121.6 -> **134.8** (+10.9 %) - above even the game's own S3TC
  request (133.2): force also reaches the lightmaps; 1600x1200x32 54.3 -> **70.9** (+30.6 %).
- Image: 35.4 dB PSNR on Quake II's (deterministic) demo-end frame, 0.19 % of pixels moved by more
  than 24 levels; lightmaps slightly blotchier, texture detail slightly softer, HUD intact.
- Under AA (each level its own clean boot): Quake II 32-bit 89.8 -> 107.1 at 2x (+19.3 %), 51.5 -> 63.9 at
  4x (+24.1 %); real 16-bit 124.6 -> 140.8 / 76.9 -> 92.5; Quake III uncompressed 61.7 -> 81.3 (+31.8 %)
  / 32.9 -> 44.3 (+34.7 %) - above its own S3TC request (77.3 / 41.8). `force_cfg6_2x/`, `force_cfg7_4x/`.
Still open from the plan below: a second map load in one Quake II session, Counter-Strike 1.6 and UT
(OpenGL).

Original operator plan:
- Install it as the system ICD and as the Quake II / Quake III `retrogl.dll`.
  With `RETROGL_TEXCOMPRESS=force`, `C:\retrogl.log` should show the force
  `texcompress:` line, the first forced level, and (Quake II) the
  dynamic-lightmap texture turned back at the first dynamic light.
- A/B unset against force: Quake II 1024x768x32 without AA and at 2x/4x/8x,
  Counter-Strike 1.6, Unreal Tournament (OpenGL). Quake III with
  `r_ext_compressed_textures 0` under force, against `1` under game.
- **The single-map A/B covers the first map load only.** That is `v56k_bench.py`
  Quake2's one `demomap demo1.dm2` (review finding). After the fix, every later
  load should start from the same state, but only a second load on hardware
  shows it. Run the same timedemo twice in one Quake II session. The second run
  should read like the first under force. Its load should log
  `specified again ... stored as FXT1 again` for the lightmap pages, and the
  totals should give a non-zero `(N of them specified again ...)`. Under the
  first 0.1.92 build, every page of that second run would have been
  uncompressed.
- Matched screenshots: lightmaps, HUD and font text under force, and Quake II's
  dynamic lights still lighting walls (the turn-back path).
- Note the level-load time.
- Unset should read as 0.1.91.

**Tests** (against a `retro3dfx-092` clone in this worktree):
- `tests/native/test_icd_texcompress.c` (22 tests since the review fix, true
  source):
  - the `force` words; `2` and `forced` are not;
  - unset is 0.1.91 whatever the force input: every format value with ten
    one-per-answer inputs, and `fxDDChooseTextureFormat`'s formats with all
    1,024 (the review fix added the two ages, each inside and outside the
    window);
  - force stores every plain RGB/RGBA format as FXT1 on a free level, and
    decides every other format exactly as game;
  - the reasons in their order, with unforce/mark;
  - every request in exactly one total;
  - the peers flags; the encoder sizes and the decoder width (against a literal
    copy of `fxt1_decode_1`'s addressing);
  - the forced-whole and completes-as-0.1.91 model (96,000 random steps);
  - Quake II lightmaps and cinematics, Quake III's scratch image, a mipmapped
    wall;
  - 9 deliberate header breaks each fail it;
  - review fix (4 new tests, the model gaining `rgl_swaps`):
    - `quake2_lightmap_pages_are_fxt1_at_every_map_load` (the review's harness,
      before and after);
    - `the_window_edges` (64 swaps in place, 65 a reload, the newest write of
      any level keeps the mark);
    - `an_fxt1_encode_at_most_once_per_window_per_level` (periods 0-192);
    - `a_frozen_swap_counter_is_the_first_0192_build_field_for_field` (against
      `ref_0192a_teximage`, a literal copy of `3200a5f`'s decision).
    The random-lives model also gains the clock (133 levels forced again
    after a reload in 96,000 steps). 11 header breaks each fail it.
- `tests/python/test_icd_texcompress_source.py` (23 tests):
  - pin == fork; 32 enums against the GL headers;
  - `fxtc_compressed()` is 0.1.91's `fxtc_teximage()` body (fork `841ae17`)
    statement for statement, the force fields' zeroing aside, and
    `fxtc_teximage()` returns it untouched outside force;
  - the native texel-format model == `fxDDChooseTextureFormat` with its
    source-format shortcuts removed;
  - the plain list == Mesa's groups;
  - the Mesa facts the design rests on (the compressed-level checks run before
    the driver; the FXT1 store's alignment ASSERT is compiled out; the decoder's
    addressing; the dispatch through `ctx->Exec`);
  - every force path guarded, and who calls each force function;
  - how a level goes back; the log lines;
  - 8 deliberate source breaks each fail it;
  - review fix (3 new tests):
    - `test_a_reload_is_told_from_an_update_in_place_by_the_swap_clock`:
      where each age is read and each write stamped, the order inputs →
      decision → stamp, the self count and the again log, and that only
      `wglSwapBuffers` writes `rgl_swaps`;
    - `test_the_native_model_takes_the_ages_as_the_driver_does`;
    - `test_the_first_0192_build_copy_is_fork_3200a5f`.
    13 source breaks each fail them.
- `tests/python/test_icd_fxt1_codec_host.py` (3, new): Mesa's own FXT1 codec,
  built from the clone on the host (32-bit `unsigned long` mapped to `uint32_t`
  / `uintptr_t`, nothing else). Encode → decode keeps a smooth image (41 dB)
  and a busy one (24 dB). Every power-of-two level up to 64 a side decodes right
  with the rounded width, and wrong with the true width exactly when it is
  narrower than 8 and taller than 4. A 4x4 update 4 texels in, through the FXT1
  store, rewrites texels it was not given.
- 0.1.91's statetex and color16 tests pass unchanged.

## 0.1.91 — 0.1.90 + the 0.1.89 review fixes: a game's generic `GL_COMPRESSED_RGB[A]` stored as FXT1 on a Voodoo4/5, every compressed request counted, `RETROGL_EXT_SHADOW` names a value it does not know (2026-12-15; build `ecfe084e` checked on `.124` the same day, 15:11-15:33, as the system ICD: `vcr-kmd/evidence/perf_1215/aa_rounds/run_icd091.log`)

**What it is.** Fork branch `retro3dfx-091`, commit `841ae17` = a merge of two
branches that both start at 0.1.89's `676acf3`:
- `retro3dfx-090` `d10bcc6` - 0.1.90, `RETROGL_COLOR16=1` (below; built and
  reviewed as `88cda2af`, opt-in);
- `retro3dfx-089` `eda63f9` - the review fixes of the first 0.1.89 build
  (`d1bcbea3`, the one that ran on `.124`).

`git merge-tree` of the two is clean: they touch `fxapi.c` / `fxsetup.c` /
`fxdrv.h` beside each other's hunks, not on them, and the merge commit changes
nothing of its own. **Why a new number:** one build of the review fixes was made
as a second "0.1.89" (`2358bd33`, `.buildnum` 88 again). It never shipped, and
the deployed and measured 0.1.89 is `d1bcbea3`. A different binary must not carry
that number, so the fixes reach a build here, on top of 0.1.90.

With every switch unset, 0.1.91 differs from 0.1.90 only where the review fixes
change something: a game that asks for the GENERIC compressed formats now gets
FXT1 (fix 1), `false` / `no` now turn the shadow off, and the log lines say more.
The paths Quake III and Quake II took on `.124` (specific compressed formats, the
shadow on, `RETROGL_COLOR16` unset) are unchanged.

**The review fixes** (fork `eda63f9`):
- **The generic `GL_COMPRESSED_RGB` / `GL_COMPRESSED_RGBA` of a 2D texture are
  stored as FXT1 on a Voodoo4/5 in the default mode.** Mesa's `FX_TC_NAPALM` block
  does exactly that, but it sat behind a macro no build ever defined, so a game
  asking for compression through `GL_ARB_texture_compression`'s generic formats -
  which this ICD advertises on a Voodoo4/5 - got uncompressed (32-bit) texels in
  both modes, and the log said nothing (every build up to 0.1.90). Serious Sam's
  "Compressed" texture quality (`tex_iNormalQuality` 3x) with its default "OpenGL
  wrapper" compression (`ogl_iTextureCompressionType 1`) asks exactly that
  (`GL_COMPRESSED_RGB_ARB` / `GL_COMPRESSED_RGBA_ARB` for textures of 64x64 and up,
  Croteam `Texture.cpp`). The staged TFE/TSE presets (`GLSettings\RAM.ini`) pick
  quality 0 or 11, which asks for no compression, and no bench or staging tool
  sets it. So the Serious Sam bench cells only change if `.124`'s own saved
  options chose "Compressed", which was not checked (no box contact).
  `fxDDTexImage2D` now makes the block's test at run time:
  `fxMesa->type >= GR_SSTTYPE_Voodoo4 && target == GL_TEXTURE_2D`. That is the
  board test the extensions are advertised under, and FXT1 is 2D only. The macro
  is gone from the code. `off` keeps them uncompressed, as before.
- **Every compressed request is counted.** `GL_COMPRESSED_ALPHA` / `_LUMINANCE` /
  `_LUMINANCE_ALPHA` / `_INTENSITY` (FXT1 has no such format; Mesa's block never
  mapped them) and a 1D texture's generic request stay uncompressed in both
  modes, and are now counted as `nofxt1`. Each compressed request lands in exactly
  one of stored / kept-by-`off` / `nofxt1`, and `texcompress totals` prints all
  three.
- **`RETROGL_EXT_SHADOW` names a value it does not know.** The off words are `0`,
  `off`, `false`, `no` (0.1.89 and 0.1.90: `0` and `off` only; 0.1.88 read every
  value but `1` as off, so `false` / `no` are off again). The on words are unset,
  empty, `1`, `on`, `true`, `yes`. Any other value is ON (the default), and the
  context's `statetex:` line now says so; it was silent. The line also names the
  off switch.
- **`texcompress:` reads `n/a` below a Voodoo4**, where no compression extension is
  advertised. Game mode's line names the generic formats it stores and the ones it
  does not.
- **Documented in `fxtexcomp.h`:**
  - what `off` changes for an application that queries a level it specified
    compressed: `GL_TEXTURE_COMPRESSED_IMAGE_SIZE` and `glGetCompressedTexImageARB`
    fail with `GL_INVALID_OPERATION` and leave the output untouched, as for any
    level not stored compressed;
  - that a PROXY query (`GL_PROXY_TEXTURE_2D`) describes the request in either
    mode. Mesa fills a proxy from the requested format, and the driver's TexImage
    never runs; a proxy only answers whether the size fits.
  - that the generate-mipmap and 1D "paths" never see a compressed format.
    `GL_SGIS_generate_mipmap` is advertised only below a Voodoo4, and Mesa refuses
    a specific compressed format for 1D, so the decision's idempotence is a guard,
    not a path.
- **Kept as it was, with the reason:**
  - The shadow stays ON by default. The 0.1.89 run repeated the measurement the
    evidence asked for before a default (109.7 on, 107.8 off).
  - The one place its output differs from off is deliberate. After an extended
    pair, TMU0's passthrough `grTexCombine` is re-sent, which corrects the stale
    0.1.52 classic shadow (`test_icd_statetex.c`
    `off_tmu1_texture_after_multitexture_keeps_tmu0_on_the_multitexture_combine`).
  - The matched-frame screenshot A/B is still the operator's open item.
  - `RETROGL_TEXCOMPRESS`'s own words are unchanged (`0`/`off`; empty/`1`/`game`).

**Log.** Every context writes:
- a `statetex:` line: the shadow and eager switches as read. It says
  `(on by default; 0/off/false/no = the 0.1.86 combine path)` when the shadow is
  on and `[off: the 0.1.86 combine path]` when it is off, and adds a note when the
  value was none of its words.
- a `texcompress:` line: the mode, `n/a` below a Voodoo4, and a note when the
  value was none of the words.
- 0.1.90's `color16:` line, unchanged.

At destroy, `texcompress totals` (when any compressed request was seen) gives the
levels stored compressed (FXT1), the requests kept uncompressed by `off`, and the
requests FXT1 has no form for. So an operator can tell from `C:\retrogl.log`
whether a switch did anything.

**Build.** `build-mesafx-retail.sh` with `.buildnum` 90 → 0.1.91 (the build stamps
`fxdd.c` `rgl_build_tag`; the stamp is not committed): 2,791,589 bytes, md5
**`ecfe084e28b6f271fca09499d09a2a05`**, `GL_VERSION` carries `[voodoo-cleanroom
0.1.91]`. `-march=pentium3 -mtune=pentium4 -mfpmath=sse` on every compile line.
- The import table is identical to 0.1.89 `d1bcbea3` and to 0.1.90 `88cda2af`:
  188 imports (glide3x 66, GDI32 17, KERNEL32 39, msvcrt 50, USER32 16). The 966
  exports are identical too.
- No SSE2 or SSE3 instruction (objdump mnemonic scan; none in 0.1.89 or 0.1.90
  either).
- No new compiler warning: 284 warnings, the same 81 distinct ones the
  `d10bcc6` and `eda63f9` sources give built the same way.

**Hardware (2026-12-15, `.124`, ecfe084e).** Run as the deployed ICD (game-local and system): Quake
III 1024x768x32 121.8 fps uncompressed and 133.7 with `r_ext_compressed_textures 1` in a clean boot;
in ONE boot against 0.1.89: 147.4 vs 147.6 (640x480x32) and 122.1 vs 122.1 (1024x768x32); Quake II
real 16-bit 219.7, 32-bit 174.3; Serious Sam TSE 43.5; RtCW 68.2 (`perf_1215/aa_rounds/icd091_cfg5`,
`icd_ab_089`, `icd_ab_091`). The fork's master is 841ae17 since then.

Original operator plan:
- Quake III 1024x768x32 should read as 0.1.89 did (109.7 uncompressed, 116.7
  with `r_ext_compressed_textures 1`): its paths are unchanged.
- Read the `statetex:` / `texcompress:` / `color16:` lines in `C:\retrogl.log`,
  which show what each run used.
- Optionally A/B Serious Sam TSE with its "Compressed" texture quality, the
  generic path this build stores as FXT1, against `RETROGL_TEXCOMPRESS=0`.
- 0.1.90's `RETROGL_COLOR16` A/B (below) applies unchanged.

Tests (run against a `retro3dfx-091` clone):
- `tests/native/test_icd_texcompress.c` (10 tests):
  - every internal format value 0..0xFFFF x mode x both inputs: game mode stores
    what the two 0.1.86 blocks stored with those inputs, and off never stores
    compressed;
  - every compressed request lands in exactly one total;
  - Serious Sam's generic requests;
  - the decision is idempotent.
- `tests/native/test_icd_statetex.c` (24 tests): the shadow default and its
  words, with the known flag, against 0.1.88's exactly-`1` rule.
- `tests/python/test_icd_texcompress_source.py`:
  - pin == fork;
  - enum values against `GL/gl.h` / `GL/glext.h`;
  - the format table against `fxDDChooseTextureFormat`'s cases;
  - Mesa's own lists, including the ARB generic list;
  - the 0.1.86 reference against fork 64f9764;
  - the call site: the run-time test equals the board test the extensions are
    advertised under, and `FX_TC_NAPALM` is gone;
  - the log lines.
- `tests/python/test_icd_statetex_source.py`: the read with `&fxst_known`, the
  unknown-value note, and `fxst_word` == `fxtc_word`.
- 0.1.90's `tests/native/test_icd_color16.c` and
  `tests/python/test_icd_color16_source.py`, unchanged, pass against the merge.

## 0.1.90 — `RETROGL_COLOR16=1`: a game on a 16-bit display gets a 16-bit colour buffer, as on the period ICDs (2026-12-15, opt-in; measured on `.124` the same day: real 16-bit Quake II 219.8 vs 174.2 fps 32-bit at 1024x768, +32-53 % under AA - `perf_1215/aa_rounds/passB_*`)

**What Quake II's "16-bit" rows really ran.** Quake II's `ref_gl` (3.20, and
every engine built on it) asks every ICD for one fixed pixel format: 24-bit
colour, 32-bit Z, `dwFlags` 0x25. `gl_bitdepth` never reaches that request. It
only sets the display depth (`ChangeDisplaySettings`, `dmBitsPerPel`), before the
pixel format is chosen. `fxwgl.c` `wglChoosePixelFormat` has always remapped a
24/32-bit request to 32-bit on a Voodoo 4/5 without looking at the display
(upstream MesaFX's "QUAKE2: 24+32" rule; 0.1.22 only changed its board test). So
the match landed on format #6 (ARGB8888, 24-bit Z, 8-bit stencil), and
`fxMesaCreateContext` opened the board `GR_PIXFMT_ARGB_8888`, or
`GR_PIXFMT_AA_n_ARGB_8888` under an AA config. The `.124` ICD trace reads
`REQUEST cColorBits=24 cDepthBits=32` -> `after card remap cColorBits=32
cDepthBits=24` -> `SELECTED pixelformat #6` -> `colDepth=32 -> pixFmt=5`.
154 of the campaign's 155 Quake II 16-bit logs print `using gl_bitdepth of 16`
and then `GL PFD: color(32-bits) Z(24-bit)`; the other logged no pixel format
(`scripts/benchmarks/results/`, gitignored, in the `v56k-bench` worktree).
- So every Quake II "x16" row measured on this ICD was a 32-bit render. That is
  why x16 equals x32 (1024x768 on `.124`: 174.0 / 173.8 fps). Every Quake II AA
  row was 32-bit AA as well.
- AmigaMerlin's Mesa ICD carries the same upstream remap, so its Quake II "x16"
  rows are 32-bit too, and the two ICDs stay like-for-like.
- Quake III really ran 16-bit. It builds its request from `r_colorbits` /
  `r_depthbits` and picks format #2 itself.
- A period ICD offered pixel formats that followed the display, and a MiniGL
  that opens Glide with `grSstWinOpen` gets RGB565 (h5 `gsst.c`). So the
  published 16-bit Quake II rows were RGB565 with a 16-bit Z, at half the
  frame-buffer traffic per pixel.

**`RETROGL_COLOR16=1`.** On a Voodoo 4/5, a 24/32-bit request is matched as a
16-bit one when the display the game is in has 16 bits per pixel or fewer
(1-16, read with `EnumDisplaySettingsA(ENUM_CURRENT_SETTINGS)` at the request;
a fullscreen game has already set its mode). The depth rule after the remap is
unchanged, so it then asks for a 16-bit Z. The match lands on #2 (RGB565, 16-bit
Z, double-buffered; #1 single-buffered), and the board opens
`GR_PIXFMT_RGB_565`, or `GR_PIXFMT_AA_2/4/8_RGB_565` under an
`SSTH3_SLI_AA_CONFIGURATION` AA config. The format the game is described is the
one it gets, so Quake II's own log then reads `GL PFD: color(16-bits) Z(16-bit)`.
One decision, `fxcolor16.h` `fxc16_color_bits()`, made where 0.1.89's remap line
stood.
- **Unchanged with the switch on:**
  - a display over 16 bpp, or one Windows cannot report: 32-bit as before, so a
    `gl_bitdepth 32` row stays 32-bit and the switch can be set for both rows;
  - a request that is not 24/32-bit (16-bit, or 0 "don't care");
  - a Voodoo 2/3 (16-bit only, as before);
  - a game that picks its format itself from `wglDescribePixelFormat` (Quake
    III), or one that reaches this ICD as the system ICD (Microsoft's opengl32
    matches over the six formats itself and never calls the remap). The six
    formats, `pfd_tablen`, `wglDescribePixelFormat`/`wglSetPixelFormat` and
    `fxicd.c` are untouched.
- **What a 16-bit context lacks, as on the period cards:** a request that also
  asks for destination alpha lands on #4 (ARGB1555, the 16-bit table's only alpha
  format). A request for stencil gets none, because the hardware has stencil only
  beside a 24-bit Z. The format the game is described says both.
- **The value:** `1`, with blanks around it ignored (a batch file's `set X=1 `
  keeps its trailing space). Unset, empty and `0` are off. Any other value is off
  too, and the log says it was not understood: an opt-in switch never turns on
  by accident.
- **Read once, at its first use:** the first 24/32-bit request, else the first
  context's log line (`fxsetup.c` `fxColor16Switch`, process environment only).
  The pixel format is chosen before `wglCreateContext` opens the board, so the
  first board open, where the other `RETROGL_*` switches are read, would be too
  late.
- **Off is 0.1.89, call for call:** the same single `fxMesaSelectCurrentBoard(0)`
  query, no display query (the remap asks for it only through
  `fxc16_needs_display()`), and no extra line in `wglChoosePixelFormat`'s log.
  The display is read with `EnumDisplaySettingsA`, which 0.1.89 already imports
  for `fxBestRefresh`, so the import table is unchanged.

**Log.** With the switch on, for a 24/32-bit request on a Voodoo 4/5,
`wglChoosePixelFormat` adds `RETROGL_COLOR16=1: the display is N bpp -> the
24-bit request is matched as 16-bit` (or 32-bit). Every
context writes a `color16:` line: `off`, or `1` with the requests it judged, the
ones it matched 16-bit and the last display depth, or `1, but no 24/32-bit
request has reached this ICD's wglChoosePixelFormat ... no effect`. This
context's own depth is the existing `colDepth=.. fsaa=.. -> pixFmt=..` line
(`GR_PIXFMT_RGB_565` = 3, `ARGB_1555` = 4, `ARGB_8888` = 5).

**Build.** Fork branch `retro3dfx-090`, commit `d10bcc6` on `676acf3` (0.1.89).
`build-mesafx-retail.sh` with `.buildnum` 89 -> 0.1.90 (the stamp is not
committed): 2,789,444 bytes, md5 `88cda2af6bf1469c7bd90bfa77e1baca`, `GL_VERSION`
tag `[voodoo-cleanroom 0.1.90]`.
- The import table is identical to 0.1.89's `d1bcbea3`: 188 imports from
  glide3x, GDI32, KERNEL32, msvcrt and USER32. The exports are identical too.
- No SSE2 instruction, by an objdump mnemonic scan that also counts the `*pd`/
  `*sd` forms and any integer SIMD on `%xmm`. It finds 0 in 0.1.89 and 0.1.90,
  and 26 in a `-march=pentium4` probe build.
- The same tree, toolchain and SDK headers first rebuilt 676acf3 byte-identical
  to `d1bcbea3` (PE link timestamps aside). The committed `d10bcc6` rebuilds
  byte-identical to the measured 0.1.90.

**Off-box check (Wine 8, `retro-wine:bookworm`; new `tools/pfprobe_wine.sh`).**
The built DLL's own `wglChoosePixelFormat` / `wglDescribePixelFormat` were driven
over a fake retail `glide3x.dll` that reports a Voodoo5 (`tools/pfprobe.c`,
`tools/glide3stub_gen.py`).
- On a 16-bpp display (Xvfb depth 16), Quake II's request gave #6 (32/24/8)
  unset, with `0` and with `yes`, and #2 (16/16/0) with `1` and `1 `.
- On a 32-bpp display it gave #6 either way.
- A 16/16 request gave #2 in every case, and a 32-bit + alpha + stencil request
  with `1` on 16 bpp gave #4 (ARGB1555).
- 0.1.89 (`d1bcbea3`) on the same probe chose the same format everywhere except
  those three switch-on, 16-bpp scenarios (#6 there), and with the switch off
  both builds wrote the same log lines.
- Wine refused `ChangeDisplaySettings` to another depth (`DISP_CHANGE_BADMODE`),
  so Quake II's own CDS route is for the hardware run. No context was created
  and no board was opened.

Evidence: `vcr-kmd/evidence/color16_1215/`.

**Hardware A/B (operator).**
- Quake II 1024x768 and 1600x1200, `gl_bitdepth 16`, `RETROGL_COLOR16=1`
  against unset. Read `GL PFD: color(16-bits) Z(16-bit)` in Quake II's log, and
  `pixFmt=3` and the `color16:` line in `C:\retrogl.log`.
- `gl_bitdepth 32` with the switch on must still read `color(32-bits)`.
- 16-bit AA through this ICD is new for Quake II: follow the AA rules, one AA
  config per clean safe-reboot boot.
- **Bench, not changed here:** `v56k_bench.py` `Quake2.verify_mode` checks
  `using gl_bitdepth of N`, which is the display depth. It needs to check the
  `GL PFD: color(N-bits)` line before a 16-bit row can be trusted.
- Every earlier Quake II "x16" row, on either ICD, is a 32-bit render. Relabel
  them, and never average them with rows that ran the switch.

Tests: `tests/native/test_icd_color16.c` (+ `fxcolor16_pin.h`) covers the switch
words, and off = 0.1.89 for every request x board x display depth. It checks
that on moves only a Voodoo 4/5 24/32-bit request on a 1-16 bpp display, from
32 to 16. Through a model of the table, the matcher and the board-open map, it
checks that Quake II's request opens `RGB_565` / `AA_n_RGB_565` only with the
switch and a 16-bit display. Eleven deliberate breaks of the header each fail
it. `tests/python/test_icd_color16_source.py` holds that model to the fork's
`pix[]`, matcher conditions, depth rule and `fxMesaCreateContext` switch. It
also checks the 0.1.89 remap at 676acf3, the call site, the one read of the
variable, the import guard, the log lines, and that the table and system-ICD
route are untouched. Ten deliberate breaks of the source each fail it.

## 0.1.89 — the state shadow on by default; compressed textures by default, switchable off with `RETROGL_TEXCOMPRESS` (2026-12-15; run on `.124` the same day)

**Run on `.124`** (commit 00573841, `vcr-kmd/evidence/perf_1215/icd089/`, `d1bcbea3`
as the system `retroicd.dll` and the Quake II/III `retrogl.dll`): Quake III
`demo four` 1024x768x32 **109.7** fps uncompressed, **116.7** compressed
(`r_ext_compressed_textures 1`), **107.8** with `RETROGL_EXT_SHADOW=0`; Quake II
1024x768x32 **171.3**. "Compressed textures by default" means: **a compressed
request is stored as FXT1 whenever the game makes one**; the ICD compresses
nothing nobody asked to compress. **This build's review fixes (fork `eda63f9`)
ship in 0.1.91**, not in a second 0.1.89 (one build of them, `2358bd33`, carried
this number and never shipped).

0.1.88 plus two defaults, from the measurements on `.124` (V5 6000, Quake III
`demo four`, 1024x768x32, 4 chips, vsync off, mipmap dithering off; the ICD arms
are `opt_round1/` in `vcr-kmd/evidence/perf_1215/`): 0.1.86's two arms read 107.8 /
108.4 fps (the review corrected "108.0-108.4": 108.0 was U0, 0.1.88 with both
switches off); 0.1.88 with `RETROGL_EXT_SHADOW=1` **109.7** (+1.3-1.6 %), with
`RETROGL_EAGER_TEX=1` 107.8 (no gain); Quake III asking for compressed textures
(`r_ext_compressed_textures 1`: `GL_RGB4_S3TC` for every opaque image, which this
ICD stores as FXT1) **114.4 / 114.9** against 108.2 uncompressed (+6 %;
`vcr-kmd/evidence/perf_1215/q3_compress/`). The user's call: "default to
compressed, but allow me to change it in the 3dfx tool". Fork branch
`retro3dfx-089`, commit `676acf3` = 64f9764 (0.1.86) + `baebcbc` + `583e3a8`
(0.1.88, fast-forwarded) + this change. It does NOT contain 0.1.87
(`RETROGL_STRIPS`, no gain, dropped).

**`RETROGL_EXT_SHADOW` is ON by default.** Off only when the value is `0` or `off`
(either case, the blanks around it ignored - a batch file's `set X=0 ` keeps its
trailing space); unset, empty, `1` and any other value are on
(`fxstatetex.h` `fxst_shadow_switch`, read once at the first board open from a
plain `getenv("RETROGL_EXT_SHADOW")`). `RETROGL_EXT_SHADOW=0` is the 0.1.86 combine
path, call for call, exactly as "unset" was in 0.1.88. **`RETROGL_EAGER_TEX` is
unchanged**: opt-in, on only for exactly `1`.

**`RETROGL_TEXCOMPRESS`** - how a `glTexImage1D/2D` (and a `glCopyTexImage`, which
swrast hands to `Driver.TexImage2D`) with a compressed internal format is stored.
One decision, `fxtexcomp.h` `fxtc_teximage()`, made in `fxDDTexImage2D` before the
texel format is chosen and the level allocated, where 0.1.86's two blocks stood
(`FX_COMPRESS_S3TC_AS_FXT1_HACK`, `FX_TC_NAPALM`):
- unset / `1` / `game` - **the default, and 0.1.86's storage exactly**: what the
  game asks for is honoured. A specific compressed format (Mesa's
  `is_compressed_format`: S3TC/DXTn, the legacy `GL_S3_s3tc` formats, FXT1) is
  stored compressed - S3TC/DXTn as FXT1 (Mesa carries an FXT1 encoder and no
  DXTn one), FXT1 as FXT1.
- `0` / `off` - each of those formats is stored as its **base format, `GL_RGB` /
  `GL_RGBA`**: that becomes the level's `IntFormat`, the format
  `fxDDChooseTextureFormat` gets and the format the generate-mipmap recursion
  uses, so the level is what a plain `GL_RGB` / `GL_RGBA` request makes
  (ARGB8888 on a Voodoo4/5 unless the source data is already packed 5-6-5 /
  4-4-4-4 / 1-5-5-5, exactly as for the plain request), with
  `GL_TEXTURE_COMPRESSED` false. The switch is meant to be set from the 3dfx
  Control Panel (2.2.0, built the same day, not yet published: "Texture
  compression" on the OpenGL tab, absent = game decides, `0` = off, written to
  `HKCU\Environment`).
- Unchanged in both modes: `glCompressedTexImage2D` / `glCompressedTexSubImage2D`
  (pre-compressed data is stored as it arrives), `fxDDChooseTextureFormat`, the
  extension strings (`GL_ARB_texture_compression`,
  `GL_3DFX_texture_compression_FXT1`, `GL_EXT_texture_compression_s3tc`,
  `GL_S3_s3tc` stay advertised on a Voodoo4/5, so a game takes the same path
  either way - only the storage changes), every uncompressed format, and a
  level's later `glTexSubImage` / `glCopyTexSubImage` (they follow the level as
  stored; an uncompressed level also gets 0.1.71's sub-row reloads).
- Words match in either case with blanks ignored; empty = unset; any other value
  means the default, and `C:\retrogl.log` says so.
- **Found while doing it:** `FX_TC_NAPALM` - "map `GL_COMPRESSED_RGB[A]` to FXT1 on
  Napalm" in `docs/README.3DFX` - is defined by no build (an undefined macro is 0
  in `#if`), so the generic ARB formats were never compressed here and are not
  in either mode (0.1.91 makes that test at run time: a Voodoo4/5 and a 2D
  texture). Only the specific formats are. So "compressed by default" means
  **compressed whenever the game asks for a specific format**: Quake III does only
  with `r_ext_compressed_textures 1` (a latched cvar the game's own config owns);
  the ICD never compresses a texture nobody asked to compress.
- **One consequence of `off`, by design:** a level `glTexImage2D` allocated with a
  compressed internal format is a `GL_RGB`/`GL_RGBA` level, so a
  `glCompressedTexSubImage2D` into it fails with `GL_INVALID_OPERATION` (Mesa wants
  the sub-image's format to equal the level's) instead of copying compressed
  blocks into uncompressed texels. In game mode the same already happens to every
  S3TC/DXTn level, which is stored and named as FXT1.

**Log.** Every context writes a `statetex:` line (the shadow and eager switches as
read, and `[off: the 0.1.86 combine path]` when the shadow is off) and a
`texcompress:` line (the mode, and a note when the value was none of the words);
at destroy, the shadow totals when it is on, the eager totals only when
`RETROGL_EAGER_TEX` is on, and `texcompress totals` - levels stored compressed /
compressed requests kept uncompressed - when any compressed request was seen. So
an operator can tell from `C:\retrogl.log` whether a switch did anything.

**Build.** `build-mesafx-retail.sh` with `.buildnum` 88 → 0.1.89 (the build stamps
`fxdd.c` `rgl_build_tag`; the stamp is not committed): 2,787,697 bytes, md5
`d1bcbea3b8768bfad998438def1b7481` (`GL_VERSION` carries `[voodoo-cleanroom
0.1.89]`). The import table is identical to the deployed 0.1.86 `retroicd.dll`
(`97ac2aae`): 188 imports from glide3x, GDI32, KERNEL32, msvcrt and USER32. No
SSE2 instruction (none in 0.1.86 either).

**Hardware A/B (operator).** Done for the two gains together (the run above):
116.7 fps with the shadow on and compression asked for, against 109.7 shadow-only
and 107.8 with neither; the `texcompress:` / `statetex:` lines in
`C:\retrogl.log` show what each run used. The 0.1.88 note still applies to the
shadow, now on by default: compare
screenshots of single-textured content (HUD, sky, models) with
`RETROGL_EXT_SHADOW=0` and without; if anything differs, repeat with
`FX_GLIDE_2PPC=-1`. The shadow's STW-hint part (`FX_grHints_NoLock`) also runs on
a Voodoo2/3 board, where it was not measured; `RETROGL_EXT_SHADOW=0` turns it off.
Tests: `tests/native/test_icd_texcompress.c` (every internal format value
0..0xFFFF x mode x both compile-time inputs: game mode equals the two 0.1.86
blocks, off never stores compressed, the decision is idempotent),
`tests/native/test_icd_statetex.c` (+ the shadow default, against 0.1.88's
exactly-`1` rule), `tests/python/test_icd_texcompress_source.py` (pin == fork; enum
values against `GL/gl.h`/`GL/glext.h`; the format table against
`fxDDChooseTextureFormat`'s cases; Mesa's own lists; the 0.1.86 reference
against fork 64f9764; the call site), `tests/python/test_icd_statetex_source.py`.

## 0.1.88 — RETROGL_EXT_SHADOW / RETROGL_EAGER_TEX, both opt-in (2026-12-15; this build measured on `.124` the same day)

Two switches for the card/bus-bound Quake III cell (1024x768x32, vsync off, 97.5
fps; the profile put ~17 % of render-thread samples in Glide waiting on the card).
Each is read once, at the first board open, and is ON only when set to exactly
`1`; unset (or any other value) the ICD makes the same Glide calls as 0.1.86, in
the same order with the same arguments - every site tests one int and falls
through to the old call. Fork branch `retro3dfx-statetex`, commits `baebcbc` +
`583e3a8` (the review fixes below; decisions in the new
`src/mesa/drivers/glide/fxstatetex.h`). The import table is identical to the
deployed 0.1.86 (188 imports, five DLLs); no SSE2. Built DLL: 2,786,038 bytes,
md5 `aef9b5086336e2e364b4569d6314dacd` (583e3a8 + the build's version stamp).

**`RETROGL_EXT_SHADOW=1`** - skip a repeated combine-extension call. Every
`glBindTexture` raises `FX_NEW_TEXTURING`, and on a Voodoo4/5 each texture setup
re-sent `grColorCombineExt`, `grAlphaCombineExt`, `grTexAlphaCombineExt` +
`grTexColorCombineExt` per TMU, `grConstantColorValueExt` (GL_BLEND / GL_COMBINE)
and `FX_grHints_NoLock`'s three `grVertexLayout` calls, even when only the
texture object changed. In our h5 Glide (104fa84) each one INVALIDATEs register
groups that `_grValidateState` rewrites into the command FIFO at the next draw
(fbzColorPath, combineMode, the TMU's textureMode/tLOD/tDetail through
`_grValidateTMUState`, two chip-mask writes, `_grUpdateParamIndex`) without
comparing with what the card holds. The wrappers skip a call whose arguments
equal the last ones that reached Glide; after a setup that only changed the
texture object, only `grTexSource` (and whichever 0.1.5-shadowed texture-mode
call actually changed) reaches Glide.
- The TMU pair is shadowed **as a pair**: TAC and TCC rebuild Glide's
  `tmuMaskShadow` (which forces an unused TMU's LOD to 1x1 and picks 2PPC), and
  only a whole TAC+TCC pair is a no-op when repeated.
- Dropped wherever Glide state changes behind it (every ICD call site was
  checked): board open and `grGlideSetState` (`fxSetupShadowReset`), a classic
  `grColorCombine` / `grAlphaCombine` (COMBINEEXT mode off), a classic
  `grTexCombine` (drops both TMUs' pairs), `grReset` + the direct layout calls in
  `FX_setupGrVertexLayout`. An extended call that reaches Glide drops the
  classic shadows it invalidates.
- That last rule fixes a **pre-existing defect, with the switch on only**: the
  0.1.52 classic `grTexCombine` shadow remembers TMU0's passthrough from the
  first TMU1-texture setup; a multitextured setup then puts TMU0 on an extended
  combine, and the next TMU1-texture setup skips the passthrough as "unchanged",
  leaving TMU0 modulating by a stale texture. Off, this is kept as it was.
- Test: `tests/native/test_icd_statetex.c` carries a model of the h5 Glide
  routines (fields, tmuMaskShadow/tactmuMask/tcctmuMask, passthrough flags) and
  checks the shadowed stream leaves Glide exactly as the unshadowed one over
  200k random ICD steps (and that a per-call TAC/TCC shadow would not).

**`RETROGL_EAGER_TEX=1`** - download a texture once its specification is done,
instead of at its first bind (inside a timedemo, a frame). The specification
hooks - after the unchanged `fxTexInvalidate` in `glTexImage1D/2D` (and
`glCopyTexImage` through swrast's `Driver.TexImage2D`), `glCompressedTexImage2D`,
and the `glTexParameter` changes that complete or re-shape a texture
(MIN_FILTER, BASE_LEVEL, MAX_LEVEL) - only NOTE the texture. Its download is
decided once, when the application moves on: another texture noted, a
`glBindTexture` of another texture (any target), or `SwapBuffers` (after the
swap). Then: only a Mesa-complete texture, with the placement
`fxSetupSingleTMU_NoLock` would choose (TMU0; without UMA, TMU1 when TMU0 has no
room), and only when a free range fits - it never evicts. It stays lazy for
`GL_SGIS_generate_mipmap`, LODblend (TMU split), the big-texture rescale hack,
and any level the download reads that holds no texels: each level carries
`tfxMipMapLevel.fxstTexels`, cleared by every (re)specification, set when a
`glTexImage`/`glCompressedTexImage` carried data or a sub-image covered the whole
level, so an allocate-only `glTexImage(NULL)` is never downloaded as garbage (and
its later `glTexSubImage` fills stay CPU-side, as when lazy). A pending texture
the first bind downloads first (`fxTMMoveInTM_NoLock`) or that is deleted
(`fxDDTexDel`) is forgotten; a context destroy drops it. `lastTimeUsed` /
`texBindNumber` are untouched.
- **Fixed after review (same 0.1.88):** the first build decided at every hook.
  `fxTexInvalidate` moves a resident texture out at every `glTexImage` while the
  untouched levels keep it complete, so re-specifying an N-level texture level
  by level downloaded the whole chain N times (9 x 349 KB for a 256x256 RGBA
  chain; the lazy path pays once, at the next bind), and every Quake III
  mipmapped image went down twice at load (its last level, then its
  MIN_FILTER). Coalesced, both are one download. It also took "has pixels" as
  TRUE in the `glTexParameter` hooks, so `glTexImage(NULL)` + MIN_FILTER
  downloaded uninitialised storage and made every later fill an immediate card
  upload. `tests/native/test_icd_statetex.c` keeps the first build as a mode of
  its texture-manager model and pins both: 9 vs 1 downloads, 2 vs 1 per Q3
  image, garbage sent vs not.
- **Not solved by this switch:** a texture first used as multitexture unit 0
  (Quake III's world base textures) is still moved out of TMU0 and downloaded
  again into TMU1 at that first multitextured bind - `fxSetupDoubleTMU_NoLock`
  forces unit 0 into TMU1 even under UMA, where both TMUs read one pool. Under
  UMA that move could be a relabel with no download; that is a change to the
  lazy path and needs its own switch and a hardware check. Measure first: the
  `STATETEX` line's "other uploads" over the first frames, switch on vs off.
- The cost, by design: every texture the application specifies and has room
  for goes down at specification time, used or not.

Diagnostics, only when a switch is on: a `statetex:` banner at context creation,
`statetex totals:` at destroy (calls issued/skipped per family; textures noted,
coalesced, decided and forgotten; eager loads and why the rest stayed lazy), and
with `FX_PROFILE=1` a `STATETEX` line every 100 frames in `C:\retrogl.log`
(issued/skipped; eager downloads; other uploads = whole textures moved in at a
bind plus sub-image reloads - the in-frame cost; the first line also holds the
level load).

**Off means off - what that covers.** Unset, every site is one load + test +
not-taken branch on a global int and then the 0.1.86 code: the same Glide calls
in the same order with the same arguments (`tests/python/test_icd_statetex_source.py`
inlines every wrapper and compares the stream with fork 64f9764's, argument for
argument). Two things are not byte-for-byte, neither of them a Glide call:
`tfxMipMapLevel` is one `GLboolean` larger (appended; never read or written
when off), and one PRE-EXISTING undefined-behaviour path: for a `GL_COMBINE`
mode the ICD does not handle (`GL_ADD_SIGNED`, `GL_SUBTRACT` - advertised through
`GL_ARB_texture_env_combine`), `fxSetupTextureEnvNapalm_NoLock`'s `default:`
branches leave `alphaComb`/`colorComb` fields uninitialised; 0.1.86 passed that
stack garbage by value, 0.1.88 reads it through the struct's address in
`fx_sh_grTexCombineExtPair`, so the garbage may differ (any rebuild can change
it). Fixing that is a separate change: initialising the fields alters the off
path.

**Hardware A/B (operator).** This build is fork `retro3dfx-statetex` on
64f9764 = 0.1.86; it does NOT contain 0.1.87 (`RETROGL_STRIPS`, branch
`retro3dfx-strips`, separate files). Label every row with the fork commit and
compare "neither switch" with 0.1.86 numbers. Same demo with neither, each,
then both. With `RETROGL_EXT_SHADOW=1` a texture-only rebind in single-texture
mode stops toggling 2PPC off and on (each tmuConfig invalidation did, with 12
NOPs and both TMUs rewritten) and reaches the card only through Glide's
immediate `grTexSource`/`grTex*Mode` writes, which in 2PPC mode address one TMU
and rely on the hardware's 2PPC broadcast (3dfx's own comment in distate.c) -
compare screenshots of single-textured content (HUD, sky, models) switch on vs
off; if anything differs, repeat with `FX_GLIDE_2PPC=-1` to separate 2PPC from
the shadow.

**Run on `.124` on 2026-12-15** (round 1 in `vcr-kmd/evidence/perf_1215/README.md`, `opt_round1/U0`-`U3`;
each arm's `results.csv` carries md5 `aef9b508`): Quake III 1024x768x32, neither switch 108.0 fps
against 0.1.86's 107.8 / 108.4, `RETROGL_EXT_SHADOW=1` 109.7, `RETROGL_EAGER_TEX=1` 107.8, both 109.4.
`RETROGL_EXT_SHADOW` is on by default since 0.1.89.
Tests: `tests/native/test_icd_statetex.c`, `tests/python/test_icd_statetex_source.py`.

## 0.1.86 — no forced LOD bias by default: RtCW +21.5%, Quake III +3.7% (2026-12-06)

`fxsetup.c` re-applied a -0.5 "sharpening" LOD bias at every texture setup, on
both the two-TMU and the single-TMU path. It was added for the Voodoo3's bilinear
+ nearest-mip path (0.1.11), and it overwrote an application's own
`GL_TEXTURE_LOD_BIAS_EXT`. On the Voodoo 5 6000 it cost fill. An A/B/A on `.124`
(4 chips, 1024x768x32, vsync off, ICD 0.1.84) with `FX_LOD_BIAS` unset / 0 /
unset read RtCW **52.5 / 63.6 / 52.2** fps and Quake III **94.0 / 97.5 / 94.1**.
The default is now 0: no bias is written, so the spec's mip choice and the
application's own bias stand. `FX_LOD_BIAS=<value>` still forces one.
0.1.86 on `.124` (system `retroicd.dll` 97ac2aae), with the deployed h5 Glide
07c96fd9: RtCW **63.9**, Quake III **97.5**. Evidence:
`vcr-kmd/evidence/perf_1205/lodbias_ab/`. Test:
`tests/python/test_icd_lodbias_default.py`. Fork commit: retro3dfx-gl
`opt/lod-bias` default 0.

## 0.1.85 — an `-mtune=athlon-xp` A/B build, not adopted (2026-10-03)

The same source as 0.1.84, scheduled for `.124`'s Athlon XP instead of the
Pentium 4 (`TUNE=athlon-xp bash build-mesafx-retail.sh`; the `-march=pentium3`
floor is unchanged). Quake III 1280x960: 76.8 / 76.8 against 76.7 / 76.8.
640x480 (CPU-bound): 122.2 / 122.2 against 121.5 / 121.3. TSE 640x480: 52.3
against 52.2. At most +0.6%, so `.124` stays on 0.1.84. Evidence:
`vcr-kmd/evidence/gametune_1001/icd_tune_athlonxp/`.

## 0.1.84 — Glide opens on the drawable's top-level window (2026-10-03)

Glide takes the screen with DirectDraw exclusive mode, and
`SetCooperativeLevel(DDSCL_EXCLUSIVE|DDSCL_FULLSCREEN)` refuses a WS_CHILD with
DDERR_INVALIDPARAMS (`0x80070057`). `grSstWinOpen` then fails with an empty
"non-fatal" error and no context is made.

Serious Sam TFE draws into a child of its own window when `ogl_bExclusive` is 0
(style `0x56000000`). Its own auto-adjust chose 0 on our ICD, and from then on
it exited about 20 s into every launch on `.124`. This was measured with a debug
h5 Glide instrumented to print the HRESULT and the window.

`wglCreateContext` now hands Glide `GetAncestor(hWnd, GA_ROOT)` when the
drawable is a child. That is also the window that gets the `WM_ACTIVATEAPP`
Glide's alt-tab handling watches. The drawable keeps the size, the subclassing
and the current-window bookkeeping, and `C:\retrogl.log` names the switch.

Verified on `.124`: TFE forced to `ogl_bExclusive=0` ran its demo at
**79.1 fps**, against 78.7 with an exclusive canvas. A regression sweep of eight
OpenGL titles followed (`gametune_1001/icd_0184_regression/`). The library also
gives TFE an exclusive canvas on 3dfx boxes (`stage-fleetres.py`,
`stage-serioussam.py`), so either fix alone suffices.

Deployed as `.124`'s `system32\retroicd.dll` (md5 `be518e43`; 0.1.83 is kept
as `retroicd_0183.bak`). Test: `tests/python/test_icd_child_window_source.py`.

## 0.1.83 — the build tag moves from GL_RENDERER to GL_VERSION (2026-10-03)

`GL_RENDERER` is now the same for every build (`Mesa Glide v0.62 Voodoo5 6000
(tm)` on the V5 6000). `GL_VERSION` is Mesa's own answer with the tag after it:
`1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.83]` (`fxdd.c` `rgl_build_tag`, refreshed
by `build-mesafx-retail.sh`, which now refuses a tag left in the renderer
string). The reason: id Tech 3 (`r_lastValidRenderer`) and Torque
(`$pref::Video::profiledRenderer`) remember the renderer string and drop to
their low graphics preset when it changes. So Quake III, RtCW, SoF II, Jedi
Academy and Tribes 2 reset after every driver update, and
`scripts/benchmarks/v56k_tune.py` had to re-pin them each time. A game that
parses GL_VERSION's leading `1.2` reads what it always read. Verified on `.124`:
RtCW logged both strings, and the bench row is attributed
`opengl-cleanroom-0.1.83` from GL_VERSION (`v56k_bench.cleanroom_tag_in_log`).
`v56k_tune.py` re-pinned the configs once, to the stable string. Fork commit
`9bebc67`. Deployed on `.124` as `system32\retroicd.dll` (md5 `7a843e42`;
0.1.82 kept as `retroicd_0182.bak`). Tests:
`tests/python/test_icd_build_tag_source.py`, plus the bench and tune tests.

## 0.1.82 — two colour buffers again; three only on request (2026-10-02)

`RETROGL_COLOR_BUFFERS=3` opens the board with three colour buffers, anything
else with two. 0.1.81's automatic third buffer under vsync is withdrawn, since it
measured no gain (below). The deployed system ICD on `.124` (`system32\retroicd.dll`,
md5 `0183eb85`; 0.1.80 kept as `retroicd_0180.bak`). Fork commit `234ef54`.
Test: `tests/native/test_icd_color_buffers.c` +
`tests/python/test_icd_color_buffers_source.py`.

## 0.1.81 — three colour buffers under vsync (2026-10-02, withdrawn in 0.1.82)

The ICD forces `FX_GLIDE_SWAPINTERVAL=0` (no vsync) unless the environment sets
it. Glide then applies that value over the game's own `r_swapInterval` /
`wglSwapIntervalEXT`, so one system variable decides vsync for every game. With
two buffers and vsync, a frame that misses an 85 Hz refresh waits for the
next one (42.5 fps). 0.1.81 opened three buffers whenever the variable asked
for vsync. **Measured on `.124` (Quake III demo four, 1280x960x32, cfg 5): vsync on
55.9 fps with two buffers, 56.0 with three; vsync off 65.0 / 64.7.** The swap
evidently still holds the command stream until the retrace, so the third
buffer never gets drawn into early. Evidence:
`vcr-kmd/evidence/gametune_1001/vsync_q3/`.

## 0.1.80 — QUIT-TRACE covers context creation (2026-09-30)

Diagnostic only, off by default. `RETROGL_SYNCTRACE=1` also flushes a line at
each step after the board open (gamma loaded, Mesa context, `fxTMInit`,
`grGlideGetState`, SUCCESS) and around `fxMesaMakeCurrent` /
`grGlideSetState` - the window in which 8x AA froze `.124` ~110 ms after
`winopen: done`. With it (and Glide's new level-2 AA write-lock trace) the
next 8x run showed the ICD takes no LFB write lock in game at all. Fork
commit `7c80e3e`; Glide's trace: retro3dfx-glide `0401004`.

## 0.1.79 — QUIT-TRACE: disk-flushed ICD steps, interleaved with Glide's trace (2026-09-30)

**Problem (Quake II at 2x AA on `.124`, the V5 6000):** the box froze hard at
quit, and `C:\retrogl.log` could not say where - `rgl_log` fcloses each line,
which reaches only the OS cache, and a hard-frozen PC never writes that back.
Glide's own trace (`FX_GLIDE_TRACE`) is disk-flushed but sees only Glide.

**Change (diagnostic only; off by default):** `RETROGL_SYNCTRACE=1` makes the
ICD write disk-flushed lines (`FlushFileBuffers`, `fxrlog.h rgl_sync`) for the
rare events - global/per-texture palette downloads, colour clears, texture
deletes, gamma ramps, context delete/destroy/close, ICD context calls - plus a
line every 300 swaps; after a colour clear or a palette download once 300
swaps have passed ("armed") it logs every swap, Flush and Finish too. `=2`
logs every swap from the start. The lines go into `FX_GLIDE_TRACE_FILE`
when that is set, so ONE file holds Glide's and the ICD's steps in the order
they ran. Off: one test per event. Source: fork `fb41979` (fxrlog.h, fxwgl.c,
fxdd.c, fxddtex.c, fxapi.c, fxicd.c).

**What it found:** Quake II's quit is last frame -> ~47 ms -> ~230 texture
deletes -> DrvReleaseContext/DrvDeleteContext -> fxMesaDestroyContext
(identity gamma, grSstWinClose); a colour clear + palette download happen at
every demo/map transition, not at quit. With it (and 0.1.80) the AA freezes
were pinned on the kernel's AA recipe: `cfgAALfbCtrl` READ_EN off on the
master chip pair (vcr-kmd; an earlier "base 0 overwrote Glide's command FIFO"
reading is withdrawn - no LFB writes happen in game) -
`vcr-kmd/evidence/glidelab/aa_vendor_0930/`.

## 0.1.78 — `wglGetProcAddress` never hands out a synthesized stub (2026-09-28)

**Problem (Deathmatch Classic on `.124`, the V5 6000):** WON Half-Life's
`hw.dll` asks for `glPNTrianglesiATI` (ATI TruForm) and calls it if the
pointer is non-NULL. We do not advertise `GL_ATI_pn_triangles`, but Mesa's
`_glapi_get_proc_address()` **synthesizes a dispatch stub at offset ~0** for
any unknown `gl*` name, and our `wglGetProcAddress` passed it on. DMC died
~20 s in with `eip 0x010c01d9` (a heap stub) called from `hw.dll+0x76d3c`
with `(0x87f2, 0x87f6)`; the crashed process then took DirectDraw exclusive at
640x480x16 and stranded the desktop.

**Fix (`fxwgl.c` wglGetProcAddress):** a name glapi has no dispatch offset for
answers NULL before glapi is asked, so no stub is ever made. Everything we
implement has an offset (static table or `_glapi_add_entrypoint`). Verified on
`.124`: DMC on a `dmc_dm2` listen server ran 15+ minutes, no Dr. Watson entry.

## 0.1.77 — `wglGetDeviceGammaRamp3DFX` reports the ramp in the DAC, never zeros (2026-09-28)

**Problem (found reading `sof2mp.exe` while chasing Soldier of Fortune II's
dark picture on `.124`):** the WGL_3DFX_gamma_control Get returned a static
table that stayed zero-filled until the game's first Set, while the DAC really
held our `FX_GAMMA` ramp (`fxapi.c`, default 1.3) or Glide's identity. id Tech
3 saves what Get returns as the "original" ramp (`WG_CheckHardwareGamma`,
sof2mp.exe 0x4de050) and loads it back first thing in `GLimp_Shutdown`
(0x4de330) — so every `vid_restart` and every quit loaded an **all-zero
colour table**, black until the next Set (or our identity restore at context
destroy, which does not run when `FX_GAMMA` = 1.0).

**Fix (`fxwgl.c`, `fxapi.c`):** the table tracks every ramp this ICD loads
(`fxWglNoteGamma()` at create and destroy, and every Set); before any, Get
reports identity. Not the cause of SoF2's steady-state darkness — that is the
engine's `r_overBrightBits` 0 default, fixed in the staged tree.

## 0.1.76 — the context-creation pump can no longer spin on WM_PAINT (2026-09-28)

**Problem (found on `.124`, the V5 6000, all-ours stack):** Unreal Tournament
436 through OpenGLDrv took **220 s** to start (`Log: Startup time`, against
10.7 s in an earlier `bench.log`). The driver's flight recorder showed nothing
at all for 195 s between UT's mode set and Glide's `grSstWinOpen`, and
`C:\retrogl.log` named the place: `wglCreateContext: activation pump
dispatched=46 paints-validated=87500081`. The 0.1.65 fix bounded the pump's
DISPATCHED messages at 256 and validated `WM_PAINT` instead of dispatching it,
but a validated paint did not count against anything - so a window whose paint
`ValidateRect` does not end spun the inner loop until something else cleared
it (here ~450,000 paints a second for 195 s; on another window, forever).

**Fix (`fxwgl.c` wglCreateContext):** a validated paint counts against the
pump's budget too - after `RGL_PUMP_PAINTS` (64) the pump stops. Safe for the
purpose the pump exists for (the idTech2 activation deadlock): `PeekMessage`
returns `WM_PAINT` only when no other message is queued, so every activation
message has been dispatched before the first paint is seen.

## 0.1.75 — Quake II single-pass multitexture is the default (2026-09-25)

`GL_SGIS_multitexture` is now advertised unless `FX_SGIS_MULTITEXTURE` starts
with `0` (it was opt-in since 0.1.57 because of the "wall" 0.1.71-0.1.74
removed). Measured all-ours on the V5 6000 with 0.1.74, the same build either
way:

| Quake II, fps | 1600×1200 | 1280×960 | 1024×768 | 800×600 | 640×480 |
|---|---|---|---|---|---|
| **1 chip, single-pass** | **25.3** | **40.0** | **63.6** | **101.1** | **147.9** |
| 1 chip, two-pass | 14.8 | 23.6 | 37.9 | 61.1 | 90.9 |
| 4 chips, single-pass | - | - | 176.3 | - | 197.5 |
| 4 chips, two-pass | - | - | 132.1 | - | 228.5 |

+63..71 % on one chip at every resolution, +33 % at 1024×768 on four; only
CPU-bound 640/800 on four chips favour two-pass, both near 200 fps. GoldSrc
also looks for the extension: Counter-Strike 1.6 through the system ICD is
unchanged (57.4 vs 57.7 at 1024×768, 122.9 vs 122.9 at 640×480, one chip),
with no crash. The runner now records which path each Quake II row ran, from
the engine's own `...using GL_SGIS_multitexture` line.

## 0.1.74 — a sub-row lightmap patch goes as sub-rows (2026-09-25)

After 0.1.71 a `glTexSubImage2D` sent only the changed ROWS, but whole rows:
a 16×16 lightmap patch on a 128-wide page still moved 16 × 128 texels, 8× what
changed, and that was 9 % of a single-pass Quake II frame. Glide has
`grTexDownloadMipMapLevelPartialRowExt` (one row, a column range), but the
3dfx source aligns its start with `min_s &= 2` (32-bit) - which keeps one bit
rather than clearing the low ones, so a patch at s = 16 was sent from s = 0.
Our h5 Glide fixes that (fork `d161bd4`) and advertises `RETRO3DFX_PARTIALROW`;
`fxTMReloadSubRect` uses the extension **only** when that token is present, so
over any other Glide nothing changes. `FX_NO_PARTIALROW=1` disables it.

Quake II single-pass, 4 chips: **1024×768 162.6 → 176.3**, **640×480 184.2 →
197.5**; two-pass unchanged (132.1 / 228.5). Pixel-identical to whole-row
uploads (0 of 307,200). Glide's download proc left the profile's top 16.

## 0.1.71 – 0.1.73 — Quake II's single-pass multitexture wall, found and taken down (2026-09-25)

Quake II with `GL_SGIS_multitexture` (opt-in, `FX_SGIS_MULTITEXTURE=1`) was the
open mystery of 0.1.57/0.1.58: a "fixed CPU wall" that made single-pass slower
than two-pass although every counter the old instrumentation had was the same.
It reproduced on the V5 6000, harder - **50.8 fps single-pass vs 213.2
two-pass** (640×480, 4 chips, all-ours) - and the 0.1.67 sampler named it in
one run. Three fixes, each pixel-identical on the box
(`icd_frame_compare.py`, 0 of 307,200 pixels differ against the fix switched
off), each with an env switch to undo it:

| build | fix | Q2 single-pass 1024×768 | 640×480 |
|---|---|---|---|
| 0.1.70 | — | 49.3 | 50.8 |
| **0.1.71** | `glTexSubImage2D` re-sent the **whole mip level**: `grTexDownload_Default_32_WideS` was **55 %** of all CPU. Quake II's single-pass path updates a dynamic lightmap with one small sub-image per lit surface per frame, and each re-sent a 128×128 32-bit page (64 KB, ×2 on both TMUs) through the command FIFO. Now only the changed rows (`fxTMReloadSubMipMapLevel`, rewritten: it had never run, used a Glide2-era LOD formula, and computed the first row in 16-bit units - half the offset for a 32-bit texture). `FX_FULL_TEXSUB=1` undoes it. | 108.2 | 116.5 |
| **0.1.72** | `fx_glSelectTextureSGIS` read `FX_SGIS_NO_CLIENTTEX` with `getenv` on **every call** - twice per surface. XP msvcrt's getenv is locale-aware (`MultiByteToWideChar`, `CompareStringA`, `GetVersionExW` per call): **~27 %** of the frame. Read once. | 152.4 | 172.2 |
| **0.1.73** | `glActiveTexture` / `glClientActiveTexture` flushed the buffered vertices on every unit switch, so each surface was its own trip through the TNL pipeline with the vertex format rebuilt (`_tnl_wrap_upgrade_vertex` 6.3 % vs 0.8 % two-pass). Selecting a unit changes no rendering state, so mark it dirty instead (`src/mesa/main/texstate.c`). `MESA_NO_LAZY_UNIT_SELECT=1` restores the flush. | **162.6** | **184.2** |

Two-pass, same builds: 132.1 at 1024×768; 640×480 rose from ~213-217 to
**228.5** (its dynamic lightmaps also go through `glTexSubImage2D`, now partial).

So at 1024×768 single-pass now **beats** two-pass (+23 %) and the stack's
Quake II there is **+26 %** over 0.1.68 (129.3). At 640×480 - CPU-bound on four
chips - two-pass still leads (228.5 vs 184.2): single-pass still pays for
per-surface lightmap uploads (full 128-texel rows for a small patch, 9 % of
the frame) and more pipeline runs. SGIS therefore stays opt-in until that gap
closes or a single-chip measurement says otherwise. The profiler also learned
to name functions in stripped system DLLs from their export tables
(`v56k_diag.pe_export_table`), which is what turned "17 % in msvcrt" into
"getenv".

## 0.1.70 — 0.1.69 reverted: identical to 0.1.68 (2026-09-25)

`fxtris.c` is byte-for-byte the 0.1.68 source again (checked against the 0.1.68
patch). See 0.1.69 for why.

## 0.1.69 — clipped-path triangle batching: pixel-identical, no measurable gain, REVERTED (2026-09-25)

A vertex buffer with ANY clipped vertex is rendered by Mesa's clip-aware
tables, which call `Render.Triangle` once per triangle - one `grDrawTriangle`
DLL call each (stub, indirect jump, triangle-setup prologue). The 0.1.67
profiler put triangle submission at ~10 % of a CPU-bound Quake III frame. The
plain render variant (`render_index` 0 only) now queues the vertex pointers
and sends a run as one `grDrawVertexArray(GR_TRIANGLES)`; quads queue as the
same two triangles as the fan they replaced.

Order is preserved: the clipped-polygon, points, lines, primitive-change,
multipass, pass-end and state-change paths all flush first, and the offset /
two-sided / unfilled / flat variants - which rewrite vertices in place around
each draw - never batch. `FX_NO_TRI_BATCH=1` turns it off.
`scripts/benchmarks/icd_frame_compare.py` checks pixel identity on the box.

**Result.** Pixel-identical: Quake II's last timedemo frame at 640×480 on four
chips, batching on vs off, 0 of 307,200 pixels differ (and the frame is a real
rendered frame, read back through the LFB under SLI). **Speed: nothing.**
Interleaved A/B ×2, cfg 5: Quake II 640×480 +0.4 %, 800×600 −0.5 %; Quake III
640×480 −0.2 %, 800×600 +0.1 %. The profiler says why: `grDrawTriangle` barely
moved (102 vs 96 samples) - Quake III's geometry already reaches Glide through
0.1.3's batched unclipped path, and the per-triangle cost that remains is
Glide's own triangle setup (`_internal_trisetup`, 6-7 %), paid per triangle on
every path. A change with no measurable benefit is not worth its ordering risk,
so 0.1.70 removes it; the pixel-compare harness stays.

## 0.1.68 — teardown breadcrumbs (2026-09-25)

Diagnostic only: `wglDeleteContext`, `fxMesaDestroyContext`, `fxCloseHardware`,
`cleangraphics` and `DllMain(DLL_PROCESS_DETACH)` each append a line to
`C:\retrogl.log`, and the detach line says whether the process is exiting or the
DLL is being `FreeLibrary`'d (an engine renderer restart). Their **absence** after a
run means the process was terminated, not exited - which is how it was found that
every Quake II benchmark cell had ended in a force-kill (the runner's
`nextserver` was wiped by `demomap`; fixed in `v56k_bench.py`). On our h5 Glide a
force-killed process never unmaps the board, and the display driver later hands
its dead mapping to whichever process reuses the PID.

## 0.1.67 — render-thread sampling profiler (`RETROGL_PROF`); Glide errors logged, never a hidden dialog (2026-09-25)

**Profiler.** `RETROGL_PROF=<file>` in the game's environment: at the first
`wglMakeCurrent` the calling thread becomes the target, and a TIME_CRITICAL
thread suspends it about once a millisecond, records `EIP` and resumes it. A
sample counts only while `wglSwapBuffers` ran in the last 100 ms (no loading
screens), and the histogram is written at exit as `eip count base module`
(`src/mesa/drivers/glide/fxprof.c`). While the target is suspended the sampler
calls only kernel entry points and a static table, so it cannot wait on a lock
the target holds; `winmm` is `LoadLibrary`'d, so the ICD gained no import.
Unset, it costs one store per swap. `scripts/benchmarks/icdprof.py` names the
functions from the unstripped DLLs. About 1 % of frame rate when on.

First profile - Quake III, 320×240, one chip (CPU-bound, 131 fps), all-ours
stack: `quake3.exe` 46.8 %, **our ICD 20.5 %**, **our Glide 17.3 %**, QVM code
6.9 %, ntdll 6.5 % (almost all `KiFastSystemCallRet`). In Glide, triangle
submission (`grDrawTriangle` + 3DNow! setup + `grDrawVertexArray`) is ~10.7 %;
in the ICD, vertex emit ~3.5 %, clipping ~3.2 %, ubyte→float colour
conversion 1.3 %, state changes ~2 %. No single hot spot.

**Glide error callback.** Glide's default callback reports a fatal error with
`MessageBox(NULL, …)` + `exit(1)`; behind a fullscreen window nobody can see the
box and the game waits forever. That was the intermittent Quake III "hang in
`grGlideInit`" on the V5 6000 (ntsd: `USER32!MessageBoxA` ←
`glide3x!_grErrorDefaultCallback`, text in minihwc's `errorString`, a refused
stale board mapping). `fxQueryHardware` now installs `fxGlideErrorCallback`
before `grGlideInit`: it logs `GLIDE FATAL ERROR: <text>` to `retrogl.log` and
returns, so Glide skips the board and the context fails cleanly. Our h5 Glide
keeps a pre-installed callback (fork `5439bb8`); AmigaMerlin's resets it, so
that lane behaves as before. The callback is cdecl (`GrErrorCallbackFnc_t` has
no `FX_CALL`).

## 0.1.66 — Mesa's span scratch arrays on the heap: SiN Gold runs (I12) (2026-09-24)

SiN Gold died of a **stack overflow** (`c00000fd`) inside our ICD: Dr Watson put
the fault in `___chkstk_ms`, and the return addresses on the raw stack map to
`fxDDTexImage2D` → `_mesa_texstore_argb8888` → `_mesa_make_temp_chan_image` →
`_mesa_unpack_color_span_chan`. That last function had an **80 KB stack frame**
(81,980 B): Mesa 6.2's per-span scratch arrays are `MAX_WIDTH` (4096) × 4 floats
plus indexes, declared on the stack. A Quake II-engine game already holds ~768 KB
of its own texture scratch on its 1 MB main-thread stack when it calls
`glTexImage2D`, so the upload ran it off the end — very likely the long-standing
I12 ("SiN stalls at GL init on our ICD").

Mesa already has a heap variant of `DEFARRAY`/`DEFMARRAY` (written for the classic
Mac's 32 KB stack); the Win32 FX build now selects it. Every declaring site was
checked for a matching `UNDEFARRAY` on each exit; the two `s_texture.c` crossbar
early returns did not have one and now do. Frames after: `_mesa_unpack_color_span_chan`
16,444 B, `_mesa_pack_rgba_span_chan` 76 B, `read_rgba_pixels` 32,888 B.

Verified on the V5 6000: SiN Gold starts and keeps running. Interleaved A/B
against 0.1.65 shows no cost (Quake II 1024×768 127.2–128.0 vs 127.9–128.3,
640×480 174–181 vs 173–175; Quake III level). Test:
`tests/python/test_cleanroom_heap_span_arrays.py`. 2,764,449 B.

The ICD patch is now regenerated by `tools/regen-icd-patch.sh`, which takes the
file list from `git status` of the fork clone. The list used to be typed by hand
and twice nearly dropped a new file.

## 0.1.65 — the activation pump is bounded: ioquake3 runs on the system ICD (2026-09-24)

`wglCreateContext` pumps the thread's messages before Glide takes the board (the
idTech2 `ref_gl` activation deadlock fix). Its inner loop was
`while (PeekMessage(...)) DispatchMessage(...)` with **no bound** — and `WM_PAINT`
is not a queued message: Windows synthesises it for as long as the window has an
update region. Loaded as the **system ICD**, Microsoft's `opengl32` subclasses
the window as well, and under SDL (ioquake3) the region never cleared: the game
sat inside `wglCreateContext` forever. Caught with `ntsd` on `.124`, twice:
`DispatchMessageA(WM_PAINT)` → `__wglMonitor` → `opengl32` hook → SDL's WndProc →
`EndPaint`.

Now `WM_PAINT` is validated instead of dispatched (the game repaints every frame
anyway), the pump dispatches at most 256 messages, a `WM_QUIT` is handed back with
`PostQuitMessage`, and `retrogl.log` records what the pump did. Verified on the
V5 6000: ioquake3 creates its 1024×768 context and runs; Quake II's staged
launcher (the case the pump exists for) still does.
Test: `tests/python/test_cleanroom_activation_pump.py`. 2,764,902 B.

## 0.1.64 — fullscreen refresh is the monitor's best again (I1; the lost 0.1.34, re-implemented) (2026-09-24)

`fxMesaCreateBestContext` passed `GR_REFRESH_60Hz` to every fullscreen game —
Glide programs the video timing itself, so nothing in Windows could raise it,
and a CRT flickered at 60 Hz. The 0.1.34 fix for exactly this was **lost from
every source** (README §15.4) while its native test kept passing, because the
test mirrors the logic instead of reading it. `fxBestRefresh()` is back, to the
letter of that test: env override (`FX_GLIDE_REFRESH_RATE` / `SSTV2_REFRESH_RATE` /
`MESA_FX_REFRESH`, Hz) else the highest rate the display driver enumerates for
W×H (0/1 Hz "default" sentinels ignored), snapped down to a `GR_REFRESH_*` timing;
below 60 or no answer → 60. New `tests/python/test_cleanroom_refresh_source.py`
reads the **patch**, so this cannot silently vanish a second time.

Verified on the V5 6000 (`.124`, cfg 2): 1024×768 → 100 Hz (`GR_REFRESH_100Hz`),
640×480 → 120 Hz; the board opens at both. Performance unchanged in an
interleaved A/B against 0.1.63 (Quake II 1024×768 129.0 vs 129.2–130.2;
640×480 210.0–211.9 vs 209.5). 2,764,496 B. Installed on `.124` as the system ICD
(`system32\retroicd.dll`; 0.1.63 kept as `retroicd_0.1.63.dll`).

## 0.1.63 — the DLL is also a Microsoft ICD (`Drv*` front end) (2026-09-24)

Until now the ICD could only be reached by games that load an OpenGL library
**by name** (Quake II `gl_driver`, Quake III / RtCW `r_glDriver`). Everything
that links the system `opengl32.dll` — Counter-Strike 1.6 / GoldSrc, UT99's
OpenGLDrv — never saw it, because `opengl32` is a KnownDLL on XP (a game-local
copy is ignored) and Microsoft's `opengl32` talks to an ICD only through `Drv*`
entry points and the 336-entry dispatch table `DrvSetContext` returns.

New `src/mesa/drivers/glide/fxicd.c` maps the 17 `Drv*` entry points one-for-one
onto the existing single-context `wgl*` layer (`fxwgl.c`) and hands back the
dispatch table in Microsoft's order, taken from Mesa's own
`drivers/windows/icd/icdlist.h`. The same DLL still works game-local by name.

Install as the system ICD (reversible — nothing is overwritten): copy the DLL to
`system32\retroicd.dll` and set `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\
OpenGLDrivers\<name>\DLL` = `retroicd.dll` (on `.124` `<name>` is `3dfx`, original
value `3dfxOGL.dll`). Use `reg.exe`: the agent's `REGWRITE` splits on the space
in "Windows NT".

Verified on the V5 6000 (`.124`, cfg 0): **Counter-Strike 1.6 runs** (119.9 fps
640×480, 63.4 at 1024×768, best of 3) — note Microsoft's pixel-format chooser
picks our 32-bit ARGB8888 format, so compare with AmigaMerlin's 32-bit rows
(119.5 / 63.1). **UT99 OpenGLDrv runs** (58.3 fps 800×600) — on AmigaMerlin's own
ICD it GPFs at init. Test: `tests/python/test_cleanroom_icd_frontend.py`.
2,763,236 B.

## 0.1.62 — Glide is shut down at process exit; first Voodoo 5 numbers (2026-09-24)

`fxCloseHardware` has kept Glide initialised across a context destroy since
0.1.31, so a `vid_restart` does not do `grGlideShutdown → grGlideInit` mid-flight
(which wedged the Voodoo 3). The same rule applied at **process exit**, so
`grGlideShutdown` was never called: the teardown was left to the OS. The exit
handler (`cleangraphics`) now sets `glbProcessExiting` and shuts Glide down
itself, including when the game already deleted its context before quitting.
`vid_restart` behaviour is unchanged. Test: `tests/native/test_icd_exit_shutdown.c`.

Found while chasing an intermittent dead board mapping in AmigaMerlin's
`grGlideInit` on the V5 6000 (`gc->ioRegs` unmapped → c0000005). **An
interleaved A/B on a fresh cfg 0 boot did not reproduce that fault with either
build** (0/10 each, identical fps: Quake II 90.0–90.6, Quake III 117.2–119.8),
so this is hygiene, not a proven cure — and the fault then struck 0.1.62 once
in the next 11 launches (retried; the next launch was clean). It lives below
the ICD. 2,757,177 B.

**The ICD runs on the Voodoo 5 6000** (`.124`, AmigaMerlin 3.1-R11 Glide + display
driver underneath, game-local `retrogl.dll`) — README I11 does not reproduce
with 0.1.61/0.1.62. Quake II beats AmigaMerlin's own Mesa 6.3 ICD in every cell
(4-chip 640×480: 209.8–221.5 vs 172.6–175.3); Quake III is level on one chip
and ahead on four at 1280×960 and below. Numbers in README §13.3.

## 0.1.61 — renderer re-stamp only (2026-09-04)

No code change: the build differs from 0.1.60 only in the version string. It
was built after the fork clone under `build/` was re-created from GitHub on
2026-09-04, and it is the current `out/opengl32_retail.dll` (2,757,140 B, md5
`bcf0b1bd…`). Like every build since 0.1.41 it **lacks 0.1.34 and 0.1.35**
(see the warning on that section below).

## 0.1.60 — -static-libgcc for the Glide lanes too, and where the hunt stands

`dual_abi_relink` / `dual_abi_relink2` now link with **`-static-libgcc`**. Our
`glide3x_cvg.dll` had picked up an import on `libgcc_s_dw2-1.dll`, which is not
present on the retro boxes — it would have failed `LoadLibrary` on first use
with no diagnostic beyond the game saying it could not load the driver, exactly
as the ICD did before 0.1.52. Caught by `objdump -p | grep "DLL Name"` while
staging it, *before* it ever ran.

`FX_PROFILE` also now times the immediate-mode `glBegin..glEnd` span, which the
pipeline timer never covered.

### The single-pass prize, quantified — and an earlier conclusion retracted

Ceiling tests on real hardware (Q2 demo1, 640×480, vsync off):

| configuration | fps | what it isolates |
|---|---|---|
| baseline, two-pass | 57.2 | — |
| **`r_fullbright 1`** (no lightmap pass) | **92.9** | the lightmap pass costs **6.72 ms = 38% of frame** |
| `gl_dynamic 0` | 57.6 | lightmap uploads are negligible |
| `r_drawentities 0` | 66.3 | entities cost 2.40 ms |
| `r_drawworld 0` | 206.6 | the world costs 12.64 ms |

**Single-pass rendering reaches 92.9 fps, past the stock MiniGL's 90.7.** So the
second pass is the whole prize — worth about +62%.

**Retraction:** 0.1.58 concluded the multitexture cost was in Quake II's code.
That is wrong. The stock MiniGL uses the *same* `GL_SGIS_multitexture` path
(its log says so, and it benchmarks 90.7 fps with multitexture active), so the
~24 ms is ours. Since then, measurement has eliminated every part of our DLL:
TNL pipeline 5.4 ms, immediate-mode accumulation 0.26 vs 0.29 ms, texture setup
~0, texture downloads 0, blocking swap 0, and the immediate-mode vertex size
identical at 4 floats in both modes.

What is left, and where to resume: **`glide3x.dll` itself, which has never been
instrumented.** It is a real suspect because the MiniGL links **glide2x**, not
glide3x — a different library with a different dual-TMU path. Testing that needs
our own cvg glide deployed, which is what the `-static-libgcc` fix above
unblocks.

## 0.1.58 — the multitexture cost is NOT in our driver (2026-08-29)

`FX_PROFILE=1` now instruments the whole frame — texture setup, the TNL
pipeline (cycles + vertex count), texture downloads, `grBufferSwap`, and
vertex-format fixups — and dumps every 100 frames to `C:\retrogl.log`.

Run against the single-pass multitexture regression, **every metric our driver
controls is identical between the fast and slow modes**:

| per frame | SGIS off (57.2 fps) | SGIS on (32.0 fps) |
|---|---|---|
| texture setup calls | 2 | 2 |
| pipeline runs | 75 | 75 |
| vertices | 4728 | 4716 |
| pipeline cycles | ~15.2 M | ~15.6 M |
| texture downloads | 0 | 0 |
| blocking swap cycles | 0 | 0 |
| vertex fixups / chooses | 5 / 7 | 5 / 7 |
| **frame time** | **17.5 ms** | **31.2 ms** |

And the penalty is a fixed CPU wall, not fill: multitexture sits at ~30.5 ms
per frame at **every** resolution (32.9 / 32.7 / 32.1 fps at 320×240 / 512×384 /
640×480, against 121.0 / 80.6 / 54.3 without it).

So ~14 ms per frame is spent somewhere our driver does not measure and does not
control — most plausibly in Quake II's own `ref_gl` multitexture path, which
does more per-frame CPU work than its two-pass path. **This is not our
optimisation to make**, which is the useful conclusion: it retires the largest
apparent opportunity in the stack.

**Seven theories, each implemented or switched and measured on hardware, none
of them the cause:** texture thrashing (`gl_picmip`, 16× less texture RAM),
`glClientActiveTextureARB`'s unconditional flush, per-vertex texcoord
submission, redundant `grTexCombine`, Mesa x86 vertex codegen, texture download
traffic, and vertex-format fixup thrash.

`GL_SGIS_multitexture` therefore stays behind `FX_SGIS_MULTITEXTURE`. Default
build unchanged at **57.2 fps**.

## 0.1.52 — robustness, shadowing, and five refuted optimisation theories (2026-08-29)

**`-static-libgcc` on the ICD link.** Any use of a libgcc helper — a 64-bit
divide is enough — silently adds an import on `libgcc_s_dw2-1.dll`, which is
not present on the retro boxes. The ICD then fails `LoadLibrary` and the game
reports only `could not load "retrogl"`, with nothing pointing at a missing
DLL. Hit while adding profiling counters; worth having permanently.

**`-march` and `-mtune` are separable** (`TUNE ?= $(CPU)`). They were welded to
one variable, so the ICD could not be scheduled for the CPU that runs it
without also raising the instruction-set floor and faulting on .124's Pentium
III. Now `-march=pentium3 -mtune=pentium4`. **Measured: exactly neutral**
(57.2 either way) — kept for the capability, not for a gain.

**`grTexCombine` is shadowed.** It was the one texture-state call the 0.1.5
Glide shadow missed, and on a 2-TMU part it is issued twice per bind. No
regression (57.2), no measurable gain — the profiler then explained why.

**`FX_PROFILE=1`** adds a per-frame counter/cycle dump to `C:\retrogl.log`.

### The 22 ms multitexture cost: five theories, all refuted

Enabling single-pass multitexture cuts per-pixel fill **65%** but adds ~22 ms
of fixed per-frame CPU. Each of these was implemented or switched and measured
on hardware, and none of them is the cause:

| theory | test | result |
|---|---|---|
| texture thrashing in a 4MB bank | `gl_picmip 0/1/2` (16× less texture RAM) | 34.0 → 34.1 fps. No. |
| `glClientActiveTextureARB` flush | skipped it | 32.0 → 32.9. No. |
| per-vertex texcoord submission | dropped the 2nd texcoord | 31.9 → 32.3. No. |
| redundant `grTexCombine` | shadowed it | profiler shows 0 issued/frame. No. |
| Mesa x86 vertex codegen | forced on and off | 30.2 vs 30.5. No. |

The profiler settles what it is *not*: **2 texture-setup calls per frame**, not
thousands, and ~0 cycles in setup. So the cost is not per-surface state at all.
It is flat against resolution (35.6 / 33.9 / 30.2 fps at 512×384 / 640×480 /
800×600), so it is per-frame or per-vertex CPU, still unattributed.

Worth continuing: our per-*pass* fill already beats the MiniGL
(2.55e-5 vs ~3.26e-5 ms/px), so single-pass is the only thing between us and
overtaking it — the model says ~127 fps if the 22 ms goes.

## 0.1.44 — stop advertising an extension we do not accelerate (2026-08-29)

`GL_EXT_point_parameters` is now **withdrawn by default** (`FX_POINT_PARAMS=1`
restores it). We advertised it; Mesa implements distance-attenuated points by
expanding each one into geometry, so an application that takes the extension
gets a *slower* path than its own fallback. 3dfx's MiniGL never advertised it —
Quake II logs `...GL_EXT_point_parameters not found` against the MiniGL and
`...using GL_EXT_point_parameters` against us, then draws its particles the
expensive way.

Measured on .171 (Q2 demo1, 640x480, vsync off, 4 runs per arm, same binary,
zero variance in both):

| | fps |
|---|---|
| advertised (old default) | 51.0 |
| **withdrawn (new default)** | **57.2** |

**+12.2%**, and it needs no env var to get it. Standing against the stock
MiniGL's 90.7: we move from 56% to **63%**.

## 0.1.42 — wglGetProcAddress consulted Mesa before us (2026-08-29)

`wglGetProcAddress` called `_glapi_get_proc_address()` **before** searching our
own `wgl_ext[]` table. Mesa's glapi does not fail on an unknown `gl*` name — it
**synthesizes a dispatch stub** — so it answered for `glSelectTextureSGIS` with
a stub wired to nothing, and the real implementation below it was never
reached. Quake II called that stub the instant multitexture engaged and the
demo1 timedemo stopped completing at all (>180s). Our table is now searched
first; everything we do not implement still falls through to glapi unchanged.

This is a correctness fix independent of SGIS: **any** entry point we add to
`wgl_ext[]` was previously unreachable if its name began with `gl`.

With the shim actually reachable, single-pass multitexture now runs to
completion — and is **slower**, which is a real result rather than a hang:

| config | fps |
|---|---|
| SGIS off (two-pass, shipped default) | **51.0** |
| SGIS on (single-pass) | **30.9** |
| stock 3dfx MiniGL | 90.7 (re-verified, was 91.1) |

So the missing extension was never the whole story. The suspected cause is
texture-bank placement on the split-TMU Voodoo 2: with multitexture engaged the
base-texture pool is confined to one 4MB bank, and Q2's working set then
thrashes. That is the next thing to fix; SGIS stays behind
`FX_SGIS_MULTITEXTURE` until it is a win.

## 0.1.41 — Voodoo 2 (cvg) lane: the stack runs on a Voodoo 2 (2026-08-29)

First execution of the clean-room stack on **Voodoo 2** silicon (.171, Pentium 4
2.8GHz, XP SP3, 12MB card = 4MB FB + 2 TMUs x 4MB). `GL_RENDERER` reports
`Mesa Glide v0.62 Voodoo2 [voodoo-cleanroom 0.1.41]` — MesaFX detects the chip
correctly via `GR_SSTTYPE_Voodoo2`.

- **New `cvg` build lanes** (`FX_GLIDE_HW=cvg`) for glide3x and glide2x →
  `out/glide3x_cvg.dll`, `out/glide2x_cvg.dll`, both dual-ABI. CVG is 3dfx's
  codename for the Voodoo 2; the vintage `retro-3dfx` tree cannot drive this
  card at all (its INFs cover DEV_0003/0005/0009/000B — no DEV_0002).
- **Fixed: the cvg relink emitted no DLL.** `dual_abi_relink` globbed only the
  chip directory, but glide3x/cvg links the SHARED `swlibs/newpci/pcilib`
  objects — `fxnt.c`, the NT layer that opens `\\.\GpdDev` (fxgpio.sys) and
  `\\.\MAPMEM` (fxptl.sys). The relink failed, gcc deleted its output, and the
  next `cp` aborted the script under `set -euo pipefail`. Both relink helpers
  now take an extra object dir.
- **No display driver needed.** A Voodoo 2 is a 3D-only passthrough card
  (Class=MEDIA), so the Intel 865G keeps 2D and `vcr-disp` is out of scope —
  this is the first box where the whole 3D stack can be ours without one.
- **`-mtune=pentium4`** for the cvg lane (`-march=pentium3` retained so one
  artifact still runs on .124's Pentium III).
- **GL_SGIS_multitexture: implemented but OPT-IN** (`FX_SGIS_MULTITEXTURE=1`),
  see `patches/mesafx-voodoo2-icd.patch`. Quake II predates
  ARB_multitexture and probes only the SGIS name, so the stock MiniGL gets
  single-pass lightmapping and we do not. Advertising SGIS does flip Q2 over
  (`...using GL_SGIS_multitexture` in qconsole.log) but the timedemo then never
  finishes (>180s vs 13.5s). Not root-caused, so it stays off by default.

**Measured** (Quake II demo1, 640x480, vsync OFF, 689 frames, zero variance):

| renderer | fps |
|---|---|
| stock 3dfx MiniGL (`3dfxgl`) | **91.1** |
| our MesaFX ICD (`retrogl`) | **51.0** |
| Intel 865G onboard (control) | 58.8 |

The MiniGL implements only what Quake needs; part of that gap is structural.
Closing the rest is the open work — the SGIS path above is the main lead.

## Stack composition legend

A "driver version" here is OUR OpenGL ICD (`retro3dfx-gl`, MesaFX 6.2 fork).
Until 0.1.6 every benchmark ran on a **hybrid** stack:

| Layer | 0.1.1–0.1.6 benchmarks | target (top-to-bottom ours) |
|---|---|---|
| XP display driver (kernel) | **AmigaMerlin 2.9** (retail) | our `3dfxvsm.sys`+`3dfxvs.dll` (deployed build from the private retro-3dfx repo) |
| glide3x.dll (3D HAL) | **AmigaMerlin retail** (`_grFoo@N` underscore ABI) | retro3dfx-glide (our sezero/glide fork) |
| OpenGL ICD (`retrogl.dll`) | **ours** — retro3dfx-gl vN | ours |

The hybrid required linking our ICD against the *retail* glide import lib
(`build-mesafx-retail.sh`); the all-ours stack uses the default
`build-stack.sh` link (our glide exports both `grFoo` and `grFoo@N`).

## Versions

### 0.1.1 — baseline (versioning introduced)
- **Change:** none functional; version stamp added to `GL_RENDERER`, buffer
  widened 64→96B for the marker.
- **Why:** benchmarks must self-document the driver build.
- **Results (Q3 1.32 `timedemo four`, 16bpp, P3-845/Voodoo3/XP, hybrid stack):**
  640x480 **53.7**, 800x600 50.4, 1024x768 **38.7** fps.
  With `FX_GLIDE_SWAPINTERVAL=0` env: 57.6 / — / 51.0.

### 0.1.2 — modern compiler codegen (fork `1bfd219`)
- **Change:** build flags `-march=$(CPU) -mfpmath=sse -DNDEBUG` (was
  `-mtune` only → gcc13 emitted pentiumpro **x87** for every C hot loop);
  `FX_PACK_UBYTE` branchless SSE color pack in `fxvbtmp.h` (7 sites) replacing
  `UNCLAMPED_FLOAT_TO_UBYTE` (store-forwarding stall + 2 branches/component);
  host-tool `gen_matypes` rule filters target-only flags (64-bit host gcc
  errors on `-march=pentium3`).
- **Why:** the audit found fxvb.o had **zero** SSE instructions; P3 has SSE1.
  After: 2729 SSE scalar ops in fxvb.o.
- **Result:** 640x480 54.2 (**+0.9%** vs 53.7). Honest read: most of the
  640x480 frame is Q3 engine + Glide, not our C loops.

### 0.1.3 — batched triangle submission (fork `3a4e790`)
- **Change:** `fx_render_vb_triangles` → one
  `grDrawVertexArrayContiguous(GR_TRIANGLES, ...)`; indexed path
  `fx_render_triangles_elts_batched` submits 768-vert pointer-array chunks via
  `grDrawVertexArray` instead of one `grDrawTriangle` DLL call **per triangle**.
- **Why:** cut DLL-boundary overhead (~1 call/tri on Q3 world geometry).
- **Result:** tuned-env 640x480 58.1 (**+0.9%** vs 57.6), 1024x768 51.2 (flat).
  Lesson: retail glide3x loops per-triangle internally, so only the call
  boundary was saved — smaller win than estimated.

### 0.1.4 — swap-default env injection (fork `424bd32`) — **INERT**
- **Change:** set `FX_GLIDE_SWAPINTERVAL=0` etc. via `_putenv` +
  `SetEnvironmentVariableA` before `grGlideInit` when the user hasn't.
- **Why:** make the measured +7%/+32% swap tuning a driver default.
- **Result:** no effect. Retail glide3x is static-CRT and snapshots the
  environment at **DLL load** — before any ICD code can run. Kept (harmless;
  correct for late env readers) but superseded by the machine-env deploy step.

### 0.1.5 — Glide state shadow cache (fork `204555d`)
- **Change:** TU-local shadow of `grTexClampMode/FilterMode/MipMapMode/
  TexSource/grAlphaCombine/grColorCombine` in `fxsetup.c`; identical calls
  skipped. Reset on `grSstWinOpen` and `grGlideSetState` (MakeCurrent).
- **Why:** every `glBindTexture` re-issued the full 8-10-call register set;
  Q3 rebinds per surface.
- **Result:** 640x480 54.9 no-env (**+0.7%** vs 54.2). Quality screenshot
  (in-engine glReadPixels, q3dm1): pristine — no regressions from 0.1.2-0.1.5.

### 0.1.6 — swap-interval env-read fix (fork `06497b2`)
- **Change:** read `FX_GLIDE_SWAPINTERVAL` from the **process env** with our
  CRT (`getenv`) instead of Glide's `grGetRegistryOrEnvironmentStringExt`;
  default 0 when unset.
- **Why:** bisect proved `FX_GLIDE_SWAPINTERVAL=0` alone = 51.3 @1024 (+32%);
  the other tuned vars were inert. Via Glide's reader, a system-wide
  `FX_GLIDE_SWAPINTERVAL=1` (planted by the 3dfx tools install) reached us.
- **Result:** still 38.7 @1024 — because the retail **glide3x itself** also
  reads the env var from its own load-time snapshot and **ignores the
  `grBufferSwap(interval)` argument**. No ICD-side code can override it.
  Machine-wide env (`HKLM\...\Session Manager\Environment`) is the working
  mitigation for the hybrid stack; on OUR glide3x the default is ours in code.

## Swap-interval saga (summary of findings)

1. Launcher env `FX_GLIDE_SWAPINTERVAL=0` → 51.3 fps @1024 (works; process
   env at creation is in every snapshot).
2. Runtime env injection from ICD (0.1.4) → inert (glide snapshots at DLL load).
3. Registry `Services\{3dfxvs,banshee,3Dfx}\Device0` → inert for this build.
4. ICD-side interval fix (0.1.6) → inert (glide ignores the swap argument).
5. Root cause of the "mystery vsync": the environment actually contains
   `FX_GLIDE_SWAPINTERVAL=1` system-wide (3dfx tools artifact) — glide honors
   it. Overwritten to 0 in `Session Manager\Environment` on .124.

## MILESTONE 2026-07-17 — all-retro3dfx stack live, beats AmigaMerlin

Our XP kernel display driver (deployed build from the private retro-3dfx repo)
replaced AmigaMerlin on .124 via SetupAPI (`deploy-3dfx-driver` skill). Desktop
2D at 1024x768x32@75 correct. Our glide3x build (underscore ABI) binds the
existing retail-linked MesaFX 0.1.6 without a rebuild. Q3 renders pristine
(in-engine screenshot parity with the hybrid baseline — mean pixel diff
4.1/255 = animation noise).

## Cumulative scoreboard (Q3 timedemo four 16bpp)

| Config | 640x480 | 1024x768 |
|---|---|---|
| HYBRID 0.1.1, env untouched (`SWAPINTERVAL=1` system-wide) | 53.7 | 38.7 |
| HYBRID 0.1.6, env untouched | 54.2 (+0.9%) | 38.7 |
| HYBRID 0.1.6 + `FX_GLIDE_SWAPINTERVAL=0` | ~58 (+8%) | ~51 (+32%) |
| **ALL-RETRO3DFX 0.1.6, no env tuning** | **58.8 (+9.5%)** | **51.3 (+32.6%)** |
| Era references (P3-850/933 + V3 3000, 3dfx ICD) | 75-91 | **44.3 — we beat this** |

The all-ours stack needs no tuning: our glide3x's swap defaults are sane in
code. At fillrate-bound 1024x768 we exceed the era's official 3dfx ICD
reference by ~16%.

Remaining CPU-side gap at 640x480 (~ -30%) is the target of the queued deep
work: SSE intrinsics vertex emit, SSE 4-wide cliptest (rcpps + Newton-Raphson
replacing serial x87 fdiv), end-to-end ubyte colors.

## Optimization campaign 2026-07-17 (0.1.7–0.1.11) — the "queued deep work", answered

The queued CPU-side work above was attempted as one fork branch per idea, each
A/B'd on `.124` (P3-845 Voodoo3) against the 58.8/51.3 baseline across the
resolution × quality grid, every run in specpicks. **Result: the vertex path is
already near-optimal — none of the fps optimizations merged.** This is a real,
useful finding, not a failure: the stack that already beat AmigaMerlin and the
era 3dfx ICD has little vertex headroom left on this card.

| Ver / branch | Change | 640x480 | Verdict |
|---|---|---|---|
| 0.1.7 `opt/lto` | `-O3 -funroll-loops` (was `-O2`) | 58.7 | **INERT** — the hot path is already SSE; `-O` can't remove the algorithmic cost. Not merged. |
| 0.1.8/0.1.9 `opt/sse-cliptest` | SSE 4-wide cliptest + `rcpps`+Newton perspective divide (transpose-load in 0.1.9) | 38.7 | **REGRESSION** — Josh Vanderhoof's hand-tuned x86-asm cliptest beats C intrinsics at the CPU-bound res. Renders correctly (4.5/255). Confirms the cliptest *is* a real hot-path lever — just already optimal. Dropped. |
| 0.1.10 `opt/sse-emit` | SSE `movaps` viewport emit (vs 3 scalar MACs) | 58.7 | **INERT** — emit is a negligible fraction of the frame. Renders identically (0.60/255). Not merged. |
| **0.1.11 `opt/lod-bias`** | **QUALITY: default `-0.5` texture LOD bias** | (quality) | **MERGE candidate** — sharpens textures on the V3 bilinear+nearest-mip path (classic 3dfx trick); `FX_LOD_BIAS` env-tunable. |

**Conclusion for the MesaFX/V3 lane:** the transform is SSE (`sse.c`), the
cliptest is tuned asm, the emit is small, and the V3 is single-TMU (no
multitexture single-pass lever, unlike the Voodoo5 lane). The remaining wins on
this card are **quality** (LOD bias) and higher-res/quality coverage, not vertex
fps. The 640x480 gap to the era P3-850/933 references is CPU-clock (845 MHz) +
engine, not driver inefficiency.

## Q2 support + game-integration findings 2026-07-18 (0.1.12–0.1.19)

**Quake II now runs on our MesaFX ICD** (was stock `3dfxgl` only). Root cause of
the prior green-screen / "driver stopped working" crash: `retrogl.dll` binds
`glide3x.dll`, and the Q2 dir shipped none, so the loader resolved an incompatible
build and `grSstWinOpen` faulted. Fix = stage the known-good retail `glide3x.dll`
(344064 B, AmigaMerlin) next to `quake2.exe`. Also added a window message-pump
before `grSstWinOpen` in `fxwgl.c` (harmless; a freshly-shown ref_gl window's
activation messages were queued). Full diagnosis: `retro3dfx/DEBUGGING-NOTES.md`.
- Q2 @640×480×16: **93.6 fps** on our ICD vs **75.7** stock 3dfxgl (+23%),
  and stable. Res sweep to Voodoo3 max: 640=93, 800=69, 960=51, 1024=47,
  1152=38, 1280=32, 1600×1200=20.8 fps.
- New env knobs (default OFF): `FX_NO_PALETTED_TEXTURE`, `FX_NO_MULTITEXTURE`
  (hide those extensions to force an engine onto the RGBA / single-texture path).

**Counter-Strike 1.6 (GoldSrc): not supported on our ICD** — architecture
mismatch (GoldSrc GDI-fullscreen-mode + render-into-desktop vs our Glide-exclusive
board grab). hl.exe exits after GL init. Runs on the stock `gldrv\3dfxgl.dll`
MiniGL. Not an extension issue (ruled out paletted + multitexture). Details in
DEBUGGING-NOTES.md.

**Q3 unchanged**: 57.9 fps @640 (tied with the 0.1.11 best); high-res sweep added
to 1600×1200 (22.9 fps). The V3 vertex/transform path remains near-optimal for fps.

## Refresh + cursor session 2026-08-03 (0.1.34–0.1.35)

> **⚠️ LOST (found 2026-09-23).** Neither change below exists in any source
> today — not in any `retro3dfx-gl` commit, not in `patches/`, not in either
> local clone. They were never committed. Builds 0.1.36 onward came from a fresh
> clone of the fork (the `cvg` worktree, 2026-08-28), and the main clone that
> may still have held them was re-created on 2026-09-04. Every build from 0.1.36
> to 0.1.61 opens fullscreen at 60 Hz and has no software cursor. `tests/native/test_fx_best_refresh.c` and
> `test_fx_cursor_overlay.c` still pass because they copy the logic. Restoring
> both is on the roadmap (README §17.3).

### 0.1.34 — fullscreen refresh: monitor-max instead of hardcoded 60Hz
- **Change:** `fxapi.c fxMesaCreateBestContext()` no longer hardcodes
  `GR_REFRESH_60Hz`. New `fxBestRefresh(w,h)`: env override
  (`FX_GLIDE_REFRESH_RATE` / `SSTV2_REFRESH_RATE` / `MESA_FX_REFRESH`, Hz), else
  the monitor's max refresh for that WxH from `EnumDisplaySettings`
  (EDID-filtered — can't exceed monitor caps), snapped DOWN to the nearest
  `GR_REFRESH_*` Glide has a timing for. If `grSstWinOpen` still rejects the
  rate, one retry at 60Hz (a bad rate degrades, never fails the context).
  `FX_GLIDE_REFRESH_RATE=60` restores the old behaviour.
- **Why:** Glide programs the video timing itself in fullscreen — GoldSrc's
  `-freq`, GDI mode sets, and XP's refresh dialogs are all bypassed, so every
  GL game ran at 60Hz on a 100Hz-capable monitor (.124 CS 1.6 verified 60→100Hz
  via retrogl.log: `grSstWinOpen ref=6`, open OK).
- **Test:** `tests/native/test_fx_best_refresh.c` (snap table mirror).

### 0.1.35 — fullscreen software cursor overlay (+ FX_DUMP_FRONT debug dump)
- **Change:** `fxapi.c fxDrawCursorOverlay()` — when `GetCursorInfo` says the
  cursor is showing, stamp a classic 11×19 arrow (black outline / white fill,
  transparent elsewhere) into the back buffer via `grLfbLock` right before
  `grBufferSwap`. Desktop→Glide coordinate scaling, full edge clipping,
  565/1555/8888 paths. `FX_CURSOR=0` disables. Gameplay hides the OS cursor, so
  the overlay costs nothing in-game. Also `fxDumpFrontBuffer()`:
  `FX_DUMP_FRONT=<path>` dumps the front buffer raw every 64th swap (GDI
  screenshots can't see Glide scanout; this is the remote verification path).
- **Why:** fullscreen Glide scanout never composites the GDI/hardware cursor
  plane — CS 1.6's GL menu pointer was invisible (D3D mode showed it). Verified
  on .124: front-buffer dump shows the arrow at the clicked position in the CS
  menu.
- **Test:** `tests/native/test_fx_cursor_overlay.c` (bitmap + stamp/clip mirror).

## glide2x bring-up session 2026-08-04 (Unreal Gold 3dfx renderer)

### glide2x: XP bring-up fixes + dual-ABI exports (fork 79ee51e)

> **⚠️ LOST (found 2026-09-23).** Fork commit `79ee51e` was never pushed: it is
> in neither local clone nor on GitHub, so the current `out/glide2x.dll` lacks
> these guards. The dual-ABI half (`dual_abi_relink2`, repo `809c567`) is intact.
> `tests/native/test_glide2x_mapboard_guards.c` copies the logic and still passes.
- **Problem:** selecting the 3dfx renderer in Unreal Gold (GOG) hard-wedged
  .124 — the GOG install ships **nGlide** as game-local `glide2x.dll`, whose
  failing grSstOpen attempts froze the chip (physical power cycle needed).
  Our own glide2x had never worked either: no `_grFoo@N` (MSVC) exports, and
  a GPF inside `grGlideInit`.
- **Fixes:**
  1. `build-stack.sh`: dual-ABI relink for glide2x (same as glide3x's) — the
     Glide2-era games are MSVC-linked and import `_grFoo@N`.
  2. `glide2x/h3/minihwc/minihwc.c` (fork 79ee51e): port of the verified
     glide3x XP fixes — GETLINEARADDR prime before ALLOCCONTEXT, zero-base /
     failed-escape guards in hwcMapBoard, plus clearing
     `linearInfo.initialized` on failure (Unreal's error callback doesn't
     exit; hwcInitRegisters' only defense is that flag).
- **Deployed:** game-local `Unreal Gold\System\glide2x.dll` (nGlide kept as
  `.nglide` backup), `system32\glide2x.dll` (2003-era copy kept as
  `.old2003`).
- **Verified on .124:** standalone Glide2 exerciser full pass (init → query →
  WinOpen → 60 swaps → close, desktop restored); Unreal Gold fullscreen Glide
  640x480x16 **@100Hz**, stable.
- **Operational rule (hard-won): NEVER `taskkill /f` a fullscreen Glide2
  game** — killing mid-FIFO-packet wedges the chip beyond the display
  driver's bounded waits (bus-level hang, physical power cycle). Exit via the
  game's own quit path.
- **Test:** `tests/native/test_glide2x_mapboard_guards.c`.
