# ICD 0.1.107-nv10, NV10 stage S4: P4 in the flat mode, the true lobe read from H

2026-12-23. Clean-room lane (`voodoo-cleanroom/`): our MesaFX 6.2.2 OpenGL ICD (fork
`voidsstr/retro3dfx-gl`, MIT) over our h5 Glide 3. The target is the Voodoo 5 6000 in `.124`
(Athlon XP: SSE1 and 3DNow!, no SSE2).

**Host, Wine and Docker only. NOT RUN ON SILICON.** Every claim about the picture below comes from
the integer model in `tools/nv10s4_eval.c` and `tests/native/test_icd_nv10_spec.c`. It stays a
model until the `.124` gate, which is S6, not this stage. No fleet box was contacted.

## In one paragraph

Before S4, every mode drew DOOM 3's specular exponent pass P4 by S1's rule: untextured, with source
alpha 0, so the specular term added nothing. P4 itself is `dst.a = min(1, 2 F dst.a)` with
`F = max(0, 2 clamp(2x-1)^2 - 1)`, and x is the half-angle cosine. S4 draws P4 in the flat mode
(`RETROGL_NV10=flat`, and `1`/`on`) with the true lobe:
- an 8-bit table of the lobe over H's tangent plane, read projectively from H;
- TMU0 passes the table's alpha;
- the game's own `DST_ALPHA, SRC_ALPHA` blend, writing alpha only, does the doubling.

The ratio, fold and nospec modes keep S1's rule until S5.

The flat mode is design section 3.4's approximation. It reads the lobe of a flat normal and never
samples the bump map (unit 0). It is exact for flat normal maps. On bumpy maps it is about twice
too bright at the highlight centre and has nothing past 31.4 degrees; the ratio mode (S5) is the
answer for those. Every "within the bound" below compares against `nvref` running DOOM 3's P4
program for a flat normal map (unit 0 the exact +Z normal, `tools/nv10s4_eval.c`). On a bumpy map
the flat mode is, by design, the approximation above.

With `RETROGL_NV10` unset the DLL is 0.1.105 on every unset Wine arm (S1's, S3's and S4's probes
and the d3pal probe, each with and without the dump):
- the extension string;
- the ARB path's Glide recording, byte for byte;
- `C:\retrogl.log`, beyond the one `nv10: mode 0` line and the six caps markers.

Through the recorded Glide state, every flat-mode P4 sample is within the lobe's bound plus 2 LSB
of the `nvref.h` reference: worst 3.000 LSB, against 5.02. DOOM 3 1.3's `demo1` under Wine drew all
799,808 of its spec draws with the lobe, and the trace checker passes the run.

**[review]** The S4 review (next section) supersedes S4's commit and DLL with `6406e7a` and
`26623b36`. In the code:
- TMU0's scale is the lobe's for a P4 draw alone (R1);
- P4's render start no longer sits in 0.1.105's `fxCheckTexSizes` (R4);
- P4's arrays belong to the context (R3).

It also explains DOOM 3's 7,864 render starts with no TMU0 scale (R2).

The re-run on `26623b36` holds every result above. Run 43 drew all 799,610 of its spec draws with
the lobe; whole-run counts differ by about 1,000 draws between identical runs. Every flat-mode P4
sample is also within the model's own error: 3.02 + 0.5 LSB, and 0.68 + 0.5 where F > 0.1 (R8).

## The S4 review (2026-12-23): eight findings, all resolved or carried to S6

A reviewer passed S4 with eight findings, all "nit", R1-R8. Each was re-verified first. All eight
held. Six were fixed with a test that fails on S4 and passes now, R5 is a design-doc amendment for
the coordinator, and R7 is carried to the `.124` gate (S6) because no host can test it.

**The review supersedes S4's commit and DLL.** S4's sections below are kept. Where the review
changed what they say, they carry a **[review]** note.

### The commit, the DLL, the merge

    6406e7aecc838a8dfbc6796dea9b67caf8bd4db6  NV10 S4 review: P4's render start in front of fxCheckTexSizes, its scale put back, its arrays per context

- Parent `97ad2f9` (S4), branch `retro3dfx-0107-nv10`. Not pushed: the coordinator pushes.
- 4 files, +107 / -65:
  - `fxnvsetup.h`: the render start, the scale's save and restore, the per-context arrays;
  - `fxdrv.h`: six members after S4's `nvLobe[4]`, at the struct's end;
  - `fxnvdraw.c`: `fxnv_run` calls the restore, 4 lines;
  - `fxvb.c`: -5, S4's hook removed.
- `fxnvspec.h`, the pinned header, is not touched. The native tests and the pin stand as S4 left
  them.
- **The DLL** is `opengl32_retail_v0.1.107-nv10_26623b36.dll`:
  - md5 `26623b36a70aae11c9b9b8530ebeac0d`, 3,039,823 bytes, untracked;
  - imports the same 195 names as 0.1.105 and exports the same 966;
  - 6,057 functions and 412,301 instructions, none SSE2;
  - warnings: the same 87 counted lines as S4's build;
  - built from a `git archive` of `6406e7a` in scratch, so the fork's tree stays clean.

  `logs/review/build.txt` holds the record. S4's `2f1a1a9c` stays in this folder, because the
  review's old-value checks read it.
- **`_fxCheckTexSizes` is the S3 review's DLL instruction for instruction (72).** It is 0.1.105's
  except for two displacements into `GLcontext`, which S1's `mtypes.h` moved by 8 bytes
  (`swtnl_context` 94164 to 94172, measured with `offsetof` from each tree's headers). S4's version
  had 79 instructions.
- **The merge with 0.1.106 still has one conflict:** `fxdd.c`'s build tag (`logs/review/mergetree.txt`).
  - `fxnvsetup.h`, `fxnvdraw.c` and `fxvb.c` come out of the merge exactly as HEAD has them.
  - `fxdrv.h` merges on its own. 0.1.106's I4 field lands at merged line 639 and the review's
    members at 683-694.

### The findings

**R1 held: S4 left the lobe's scale in TMU0 for good.**
- **The defect.** S4's no-scale branch wrote the lobe's `sScale` into `fxMesa->s0scale` and never
  put it back. The next P4 render start found that scale and was not counted: the probe's new
  `p4noscale2`. Any later draw that reached the vertex emit before a `_NEW_TEXTURE` re-read would
  have used it too; no draw in the probe does (see "What Wine can see").
- **The fix.** At each draw, a P4 render start does four things:
  - saves TMU0's scale, once per draw (`nvP4Scale`, `nvP4Put`);
  - sets the lobe's scale;
  - writes `fxnvs_coord`'s coordinates unscaled (S4's pre-multiplication by
    `sScale x inv_s0scale` is gone);
  - lets `fxnv_run` put the scale back after the pipeline (`fxnvSpecDrawn`).
- **The Wine test.** The review's harness counts render starts with no TMU0 scale: s4v 3, s4d 2.
  S4's DLL counts 2 and 1, so the same harness fails it on exactly those two counts lines, and
  every other line is identical (`logs/wine_review/s4_results_old_dll_2f1a1a9c.txt`).
- **The DLL mutants.**
  - Killed: R1 (no restore), R9 (the lobe's scale not set) and R10 (`nvP4Put` never cleared).
  - Survived, equivalent: R2 (save at every render start). `run_render` calls the render start once
    per pipeline run, and `fxnv_run` restores after every run.
- **Source:** `test_s4r_tmu0s_scale_is_the_lobes_for_p4s_draw_alone`.
- **What Wine can see.** The count is the only effect Wine can observe. Every state change a later
  draw needs raises `_NEW_TEXTURE`, and `fxRunPipeline` then reads the scale again. The dumps from
  S4's DLL and from this one are byte-identical under the review's probe: all 14 S4 arms'
  (`logs/wine_review/dumps.md5` against `dumps_old_dll_2f1a1a9c.md5`). The persistent write was
  real, but no case the probe can make rendered it differently.

**R2 held: DOOM 3's 7,864 no-scale render starts did not have the probe's cause. Now the cause is
measured.**
- **How it was measured.** An instrumented DLL ran demo1 twice (`logs/r2/`):
  - the DLL: `1a787427`, which is `6406e7a` plus counters from `logs/r2/instrument.py`; scratch only.
    Its source tree equals `git archive 6406e7a` with `instrument.py` applied, every source file
    compared (`logs/r2/source_check.txt`);
  - run 41: flat;
  - run 42: `RETROGL_NV10` unset, `r_renderer arb`.
- **What the counters showed (run 41):**
  - Every one of the 7,864 render starts had its last TMU0 scale write in state 3, `FXD3S_DOT3V`:
    a P2 drawn per vertex, untextured.
  - All 107,407 of that state's `_NEW_TEXTURE` scale writes were 0. Each read `sScale` 0 from the
    draw's unpaletted normal map, which the vertex mode never validates because it draws it
    untextured. The counters did not record which texture that was; the design names DOOM 3's
    generated `_flat` map as one such map.
  - No other state wrote a 0.
- **On the unset path (run 42),** 0.1.105's own DOT3 vertex mode writes the same 107,405 zeros. It
  never draws TMU0 coordinates with them, so on that path the 0 is harmless.
- **The cause** is therefore 0.1.105's `FXD3S_DOT3V` path (Bugs, 2), not S1's rule.
- **The Wine reproduction.** The probe's `p2flat_v` is a P2 over an unpaletted 8x8 flat map, drawn
  per vertex. `p4afterv` straight after it adds one counted render start in s4v. In s4d the P2 is
  dropped (no palette), and `p4afterv` keeps the scale `p4ev_fill` left. In both, `p4afterv` is
  `p4span`'s draw, within the bound.
- **Tests:**
  - source: `test_s4r_dooms_p4_starts_with_no_tmu0_scale_follow_a_p2_drawn_per_vertex`;
  - checker mutants: KR6 and KR7.

**R3 held: P4's arrays were process-wide.** `fxnv_p4_vec`, `_zero`, `_cap` and `_zc` were
file-scope statics, so two contexts shared P4's coordinate array.
- **The fix.** They are now members of the context: `nvP4Vec`, `nvP4Zero`, `nvP4Cap` and `nvP4Zc`,
  with R1's `nvP4Scale` and `nvP4Put`. They start at 0 from the context's calloc and are freed by
  `fxnvSpecFree`.
- **The counters stay process-wide.** They are counts only, like S1-S3's.
- **Tests:** source `test_s4r_p4s_arrays_are_each_contexts_own` (the old value: S4's statics), and
  the DLL's symbols (no `_fxnv_p4_vec`).
- **Not testable in Wine,** which runs one context. Several contexts and threads are unproven.

**R4 held: S4 put work on every game's render start.** S4's hook added a `d3state` compare to
`fxCheckTexSizes`. In S4's DLL that is 7 more instructions, with two `cmp $0xa`.
- **The fix.** `fxCheckTexSizes` is 0.1.105's again, in source and in binary.
  - P4's texture setup puts `fxnv_p4_start` in front of `fxCheckTexSizes`, but only when
    `fxCheckTexSizes` is the render start, never over the software path's.
  - `fxnv_p4_start` takes itself out at the first render start of any other state.
- **Why the order holds.** `fxRunPipeline` runs `fxCheckIsInHardware`, whose leave-software block
  puts `fxCheckTexSizes` back, before `fxSetupFXUnits`. So a P4 right after a software draw finds
  `fxCheckTexSizes` and installs.
- **The new Wine case.** `s4_pre_sw` (`GL_FEEDBACK`, drawn in software, no draw recorded) then
  `p4sw`. `p4sw` is `p4span`'s draw.
- **The DLL mutants.**
  - Killed: R3, which installs from `fxnvHwState`, before the leave-software block puts
    `fxCheckTexSizes` back over it. `p4sw` then carries ST0 without Q0 and no finite
    coordinates.
  - Survived, equivalent in every output: R4 (never take itself out). The source test pins the
    uninstall: source mutant W3 is killed.
- **Source:** `test_s4r_p4s_render_start_goes_in_front_of_fxchecktexsizes_from_p4s_setup` and
  `test_s4r_the_unset_render_start_is_0_1_105s_code`.
- **Cost.** Nothing on the unset render start. Not measured anywhere else.

**R5 held, in the design doc.** The design says P4's lobe goes on TMU1 and is "pinned against
eviction". The build uses TMU0 (`tmu_source[0] = 1`), with no pin: the lobe is downloaded again
after an eviction, and that is counted.
- This stage does not edit the design. The amendment is a coordinator action, with the lines listed
  in the stage's report.
- S5 must revisit the choice, because the ratio mode puts the bump map on a TMU as well.

**R6 held: Wine had no case for an RGB-writing P4 or for eviction.**
- **(a) `p4rgb`.** P4's program and blend, with R, G, B and alpha all written.
  - The matcher calls it unknown, because no form writes alpha and R, G, B. S1's rule then drops it,
    in every mode.
  - DLL mutants R6 (the matcher letting alpha decide) and R7 (R6 and D22 together) are killed by
    it.
  - S4's D22 (`fxnvspec.h` without `!rgb`, here R5) is still equivalent through GL. Kind `SPEC`
    never arrives with `rgb` set, so it survives, labelled. Native N12 is its test.
- **(b) `p4ev_fill` then `p4evict`.** `p4ev_fill` is 136 new 4x4 RGBA textures on unit 1, drawn as
  two-texture draws so each goes on TMU0. They take all 128 of TMU0's slots in the recorder, and
  `p4evict` downloads the lobe again.
  - The record shows 2 downloads, records 55 and 213, and a fill texture took the first one's start.
  - DLL mutant R8 (no re-download) is killed.
  - DOOM 3's demo1 never evicted the lobe.

**R7 held, carried to S6.** Near and below the horizon, correctness depends on hardware no host can
test:
- the unbounded s/q clamp (`p4cross`, `p4far`);
- `SST_TCLAMPW` for Hz < 0 (`p4neg`);
- the texel-centre convention. The other convention is 8.9-9.3 LSB off, outside the bound.

The S6 plan on `.124`:
- draw `p4neg`, `p4cross`, `p4far` and `p4span`;
- capture each with `vcrctl fbshot --clut`;
- add a texel-centre A/B: two lobe tables half a texel apart, judged against `nvref` within
  3.02 + 2.

**R8 held: the end-to-end bound had room.** 3.02 + 2 LSB left 2 LSB over the run's worst 3.000, so
S4's checker mutant K33 (a 1.0 + 2 bound) survived.
- **The new tier.** The checker now also asks for the model's own error:
  - every sample within 3.02 + 0.5;
  - every lit sample (F > 0.1) within 0.68 + 0.5.

  These are lobe 0's dense and lit bilinear maxima, plus the rounding. 3.02 + 2 stays the design's
  outer bound.
- **The worst samples:**
  - `p4n`: 3.000, lit 1.012;
  - the `p4span` family: 2.150, lit 1.106;
  - `p4cross`: 2.433, lit 0.957.
- **The checker mutants.** K33, re-run as KR3, and KR1 (the GL side truncating) both survive S4's
  checker and are killed by the review's.

### A probe bug on the way

The review's first `s4_pre_sw` crashed the probe. `glFeedbackBuffer` and `glRenderMode` were never
loaded, because S3's `LOAD` list is its own. The review's cases now load them, and a missing one is
a RESULT error. The checker also requires the probe's `FEEDBACK s4_pre_sw` line to report more
than 0 values (KR5).

### The whole track, re-run on the review's DLL

- **Native.** The five NV10 tests all pass with 0 warnings (`logs/tests/native_review.txt`):
  - spec 8/8, state 14/14, match 17/17, hw 14/14, nvref 17/17;
  - each pin equals `6406e7a`'s header byte for byte.
- **Python.** 346 tests (`logs/tests/python_review.txt`):
  - `test_icd_nv10_source.py`: 78, which is S4's 66 plus the review's 12;
  - `test_nv10_trace.py`: 250;
  - `test_nvxref.py` and `test_nvspec_model.py`: 18.
- **Wine, run 9201.** All 34 arms exited 0, and both checkers say PASS (`logs/wine_review/`).
  - **Unset.** u4/u4d equal r4/r4d (0.1.105's DLL) byte for byte. That covers the S4 probe's 15 ARB
    cases, 10,631 dump lines, and `C:\retrogl.log`'s 62 lines beyond the one `nv10: mode 0` line and
    the six caps markers.
  - **S3's 20 arms:** S3's checker passes them on this DLL.
  - **P4.** 18 of 18 P4 draws hold P4's program and their coordinates.
  - **Reuse arms:** s4vr reused 209 of 218 draws, s4dr 208.
  - **The other modes:** every P4 draw is by S1's rule (>= 250 LSB).
  - **S4's DLL** under the same harness (run 9202) fails on R1's two counts lines and nothing else.
- **DOOM 3 1.3 demo1, run 43, on this DLL** (`logs/d3_review/`).
  - S4's trace checker: PASS. Its 62,313 checked spec draws are all `p4`.
  - p4 drawn 799,610, every spec draw. 1 table, 1 download, 0 outside TMU0, 0 at the zero corner.
  - 785,781 render starts. 7,864 found no TMU0 scale, the same count as S4's run 1. Whole-run
    counts vary between identical runs, so the test compares shares of P4 draws, never counts.
  - The scratch game copy and its `base/doomkey` were deleted after runs 41-43.
- **Merge-tree:** the one known conflict, as above.

### The review's mutation runs (`logs/mutation/*_review.*`)

- **DLL: 10 mutants and a control.** 7 killed (R1, R3, R6-R10). R2, R4 and R5 survive as labelled
  equivalents. The R0 control passes and equals the shipped DLL once the time stamps are zeroed.
- **Checker: 9 new mutants, 9 killed.** The 2 old ones (KR1 and KR3 against S4's checker) survive,
  as the finding says they should.
- **Source tests: 52 mutants, 52 killed.** They cover:
  - the fork's text;
  - git's answers;
  - the DLL;
  - the three Wine verdicts;
  - the harness;
  - the live run and the R2 runs;
  - `MD5SUMS`.

  Every one of the 14 tests fails under at least one, and the B0 control survives.

## The commit

Fork `.../build/cand-nv10/build/retro3dfx-gl`, branch `retro3dfx-0107-nv10`:

    97ad2f93784acfc352d18af13367b029396dcfea  NV10 S4: P4 in the flat mode - the true lobe, a projective table read from H

- Parent: `7e8a6e2` (the S3 review). Not pushed: the coordinator pushes.
- Changes: 6 files, +580 / -12. `fxnvspec.h` is new (258 lines, 15 `static __inline` functions,
  pure C). The rest are `fxnvsetup.h` +269, `fxnvdraw.c`, `fxdrv.h` +14, `fxapi.c` and `fxvb.c` +5.
- `fxdd.c`, `fxsetup.c`, `fxsetup.h`, `fxddtex.c`, `fxtris.c`, `fxnv10.h`, `fxnvmatch.h`,
  `fxnvhw.h` and `Makefile.mgw` are not touched. `tests/python/test_icd_nv10_source.py` asserts
  this through git.
- **[review]** Superseded by `6406e7a` on top of it. See "The S4 review".

## The DLL

`opengl32_retail_v0.1.107-nv10_2f1a1a9c.dll`:
- md5 `2f1a1a9c3f6ab832c1d106ccebfd989c`, 3,039,390 bytes.
- Untracked. Never commit it.
- Build record: `logs/build.txt`.

How it was built:
- Script: `voodoo-cleanroom/build/cand-nv10/build-mesafx-retail.sh`, `DRVSUFFIX=-nv10`.
- Flags: the shipping set, `-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse`.
- Tag: `[voodoo-cleanroom 0.1.107-nv10]`.
- `.buildnum` was put back to 106 afterwards.
- The fork's tracked build outputs were restored, so its tree is clean.

What it was checked against:
- **Imports:** the same 195 names as 0.1.105's `a73eb2b5` (GDI32 17, KERNEL32 43, msvcrt 52,
  USER32 16, glide3x 67).
- **Exports:** the same 966 names.
- **No SSE2:** 6,056 functions and 412,245 instructions, none of them SSE2.
- **Warnings:** 543 in all, 87 distinct, the same counted lines as the S3 review's build.
- **Rebuild:** a second build of the same tree equals this one once the PE and export time
  stamps and the checksum are zeroed.

**[review]** Superseded by `26623b36` (`logs/review/build.txt`). This DLL stays here for the
review's old-value checks.

## The merge with 0.1.106

```
git -C <fork> fetch -q origin && git -C <fork> merge-tree --write-tree HEAD origin/retro3dfx-0106
```

- `origin/retro3dfx-0106` is `88d45a2`. Exit 1, tree `6caeb85c`.
- One conflict: `fxdd.c`'s build tag, lines 1659-1663 of the merged file. It is known and
  acceptable: `0.1.107-nv10` against `0.1.106`.
- `fxdrv.h` auto-merges: 0.1.106's I4 fields go after `fsaa`, and S4's `nvLobe[4]` goes after
  S3's members.
- `fxsetup.c` and `fxsetup.h` auto-merge. S4 does not touch them.
- Run after the commit, and again for this record: the same tree both times. See
  `logs/mergetree.txt`.
- **[review]** Re-run after `6406e7a`: the same single conflict, tree `5384413c`
  (`logs/review/mergetree.txt`).

## What the code does

### The state (`fxnvspec.h` `fxnvs_state`)

P4's state, `FXD3S_NV_SPEC` (10), is produced only when all of these hold:
- the mode is flat;
- the draw has the combine extension;
- the matcher gives section 5.4's S2 shape (`why == s2`);
- the kind is `spec`;
- P4 writes no R, G or B.

Every other case takes S3's `fxnvh_state`, which is S1's rule for P4. An R, G or B-writing P4
stays dropped.

`fxnvHwState`, the only caller, runs only under combiners. Combiners exist only when
`RETROGL_NV10` advertises the extension.

### The tables (`fxnvs_table`, oracle `tools/nvspec_model.py`)

- The table: `T = round(255 f_c(1/sqrt(1+u^2+v^2)))` over `[-R_c, R_c]^2`.
- The half-width: `R_c = tan(min(c+3, 80) deg)`.
- Texel i's centre is at `(i + 1/2) 2R/n - R`. The outer ring is 0.
- Sizes: 64x64 for 31.4 and 45 degrees, 128x128 for 60 and 75.

The digests equal the oracle's:

| lobe | size | sum | FNV-1a | dense bilinear max (design) |
|---|---|---|---|---|
| 31.4 | 64 | 281644 | 50324d99 | 3.0197 LSB (2.98) |
| 45 | 64 | 259832 | 3d29e10d | 2.1875 (2.17) |
| 60 | 128 | 811644 | 68f612c1 | 0.8389 (0.96) |
| 75 | 128 | 412780 | 6cdbc3f1 | 0.6761 (0.68) |

The flat mode reads the 31.4-degree lobe only. It is built lazily, at a context's first flat P4,
as a hidden 64x64 `ALPHA_8` texture: `LINEAR`, `CLAMP_TO_EDGE`, no mipmaps. The flat mode never
reads the other three. They are tested natively against the oracle but never built by the ICD.

### The coordinates (`fxnvs_coord`, `fxnvSpecRenderStart`)

The render start (`fxvb.c` `fxCheckTexSizes`) replaces unit 1's coordinates (H, from DOOM 3's
array) with what follows. **[review]** The replacing is now done by `fxnv_p4_start`, a render start
that P4's texture setup puts in front of `fxCheckTexSizes`, which stays 0.1.105's (R4).

    s = Hx/(2R) + Hz/2,   t = Hy/(2R) + Hz/2,   r = 0,   q = Hz

- They are pre-multiplied by the lobe's `sScale` over TMU0's scale, because the vertex emit
  multiplies by TMU0's scale. **[review]** No longer. The render start makes TMU0's scale the
  lobe's for the draw and writes the coordinates unscaled. `fxnv_run` then puts the old scale back
  (R1).
- `TexCoordPtr[0]` is aliased to the same vector. 0.1.105's projective check reads that array
  (see Bugs).
- `s/q` and `t/q` are then the table position of `(Hx/Hz, Hy/Hz)` for any length of H.
- The coordinates are linear in H, so perspective-correct interpolation of `s, t, q` interpolates H.

Where H points away:
- **Hz < 0:** the TMU's W is negative. Glide sets `SST_TCLAMPW` with every texture source, which
  forces S = T = 0: the table's zero corner, F = 0.
- **Hz just above 0:** `s/q` is far outside the table, and the clamp reads the zero ring.

Both cases are unproven on silicon.

### The setup and the blend (`fxnv_p4_setup`)

- **Program:** P1's Glide program with the lobe as the texture
  (`fxnvh_program(FXNVH_ST_NV_FALLOFF, ...)`). TMU0 passes its texture's alpha, and the frame
  buffer takes the texture alpha.
- **Units:** the lobe goes on TMU0. Unit 1's coordinates ride in the vertex's first TMU slot
  (`tmu_source[0] = 1`), and P4's vertices carry ST0 and Q0 only.
- **Download:** 0.1.105's single-TMU Napalm setup, with unit 1's texture swapped for the lobe.
- **Eviction:** a lobe found outside TMU0 is moved out and downloaded again, and the download is
  counted.
- **Blend:** the game's `DST_ALPHA, SRC_ALPHA` with the alpha-only mask. The Wine check reads it
  off every P4 draw.
- **Palette:** none. The lobe is `ALPHA_8`, so the palette owner has no P4 table to send.
  `FXNVH_PAL_SPEC` is unused.

### Fallbacks and counters

A flat P4 reads the table's zero corner `(0, 0, 0, 1)`, which is source alpha 0, when:
- unit 1 is not the normalisation cube;
- unit 1 has fewer than 3 coordinates; or
- there is no table.

Each case is counted by reason.

A render start that finds TMU0's scale not above 0 takes the lobe's own scale and is counted (see
Deviations). S1's rule over a never-validated texture leaves that scale at 0, which is the probe's
`s4_pre_zero` then `p4noscale`.

**[review]** Every P4 render start now takes the lobe's scale for its own draw, and the scale is put
back once the draw is done. A start that finds no scale is still counted. DOOM 3's road to that 0 is
a P2 drawn per vertex (R2): the probe's `p2flat_v`, then `p4afterv`.

A new log line follows the programs line at every context destroy (`fxnvDestroy`):

    nv10 p4: drawn N (the flat mode's true lobe); texture setups; lobe tables made; lobe downloads
    into TMU0; setups that left it outside TMU0 (must be 0); render starts, of those at the
    table's zero corner by reason; render starts with no TMU0 scale

Nothing else changed in the totals line or the programs line:
- the totals line's text names S4;
- its arguments are S3's;
- the programs line is S3's.

### The unset path

Every new code path is behind P4's state, or behind `fxnv10_installs` for the lobes' free.
`tests/python/test_icd_nv10_source.py` pins every reference, caller and call site.

The one new instruction a game reaches with `RETROGL_NV10` unset is `fxvb.c`'s
`if (fxMesa->d3state == FXD3S_NV_SPEC)`. That is one compare per render start, and the Wine
arms show its output is 0.1.105's. See Deviations.

**[review]** Gone (R4). `fxCheckTexSizes` is 0.1.105's again in source, and in the binary it is the
S3 review's instruction for instruction. With `RETROGL_NV10` unset no P4 setup ever runs, so the
render start is 0.1.105's own. The review's other new call, the scale restore in `fxnv_run`, runs
only where `fxnv_run` is installed: with `RETROGL_NV10` advertised or traced (`fxnvdraw.c`). The
unset path never reaches it.

## Results

### Host: `tests/native/test_icd_nv10_spec.c` (new), 8/8, 0 warnings

`logs/tests/native_spec.txt`. It includes the pin `tests/native/fxnvspec_pin.h`, a byte-for-byte
copy of the fork's `fxnvspec.h`, and checks:
- the lobes and sizes;
- the tables: values, the 20-degree ring, the zero ring, the oracle's digests;
- each lobe's dense bilinear error bound;
- the coordinates for given H, including Hz <= 0 (the W clamp) and Hz just above 0;
- the state, units and program;
- end to end: 53,064 evaluations through the integer model against `nvref.h`, source alpha max
  2.000 LSB and destination 4.000 (S1's rule: 255.0; the other texel convention: 8.929);
- perspective interpolation of H.

Every test asserts both the new value and the old one (S1's rule, or the buggy one).

### Python: 316 tests

```
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest tests/python/test_icd_nv10_source.py tests/python/test_nv10_trace.py -p no:cacheprovider -rA
```

- **`test_icd_nv10_source.py`:** 66 tests. That is S1-S3 and the integration's 54, plus S4's 12.
  S4's skip loudly without the commit, the DLL or this folder.
- **`test_nv10_trace.py`:** 250 tests. That is S3's 237 plus 13 items of S4's.
- **Record:** `logs/tests/python.txt`. In that run the MD5SUMS test checked this folder's first
  `MD5SUMS`, written before `python.txt` existed. `MD5SUMS` was then rewritten to include
  `python.txt`, and S4's tests were run again against it: 12 passed.
- **To check this folder alone:**
  `python3 -m pytest tests/python/test_icd_nv10_source.py -k md5sums -p no:cacheprovider`.

The NV10 tests this stage did not change still pass (`logs/tests/neighbours.txt`):

| test | result |
|---|---|
| `test_icd_nv10_state.c` | 14/14 |
| `test_icd_nv10_match.c` | 17/17 |
| `test_icd_nv10_hw.c` | 14/14 |
| `test_nvref.c` | 17/17 |
| `test_nvxref.py` + `test_nvspec_model.py` | 18 passed |

### Wine: `tools/nv10s4_wine.sh`, run 3, 34 arms

All 34 arms exited 0, 09:17:38-09:20:54. **RESULT: PASS** from both checkers (`logs/wine/`).

S3's 20 arms on this DLL: `nv10s3_check.py` passes, 24 `same` lines (`s3_results.txt`).

S4's 14 arms (`s4_results.txt`):

**Unset path (u4/u4d against r4/r4d, i.e. 0.1.105's DLL):**
- the S4 probe's 15 ARB cases and the dump byte for byte: 10,631 lines, 5,292 vertices;
- `C:\retrogl.log`'s 62 lines byte for byte, beyond the one `nv10: mode 0` line and the six caps
  markers.

**Programming (s4v, s4d):**
- 14 of 14 P4 draws hold P4's program, the blend and the alpha-only mask;
- TMU0 clamped, bilinear, no mipmaps; ST0 and Q0 and nothing of TMU1;
- each reads the lobe as downloaded, `ALPHA_8` byte for byte = the oracle's digests.

**Coordinates (s4v, s4d):**
- 14 of 14 carry `((Hx/(2R) + Hz/2) x 256, (Hy/(2R) + Hz/2) x 256, Hz) x 1/w` of the probe's own
  H, relative error <= 7.5e-08;
- or the zero corner where unit 1 has 2 coordinates or a constant cube (p4h2, p4cc: source alpha
  0 at all 3,528 samples).

**Variants:** p4flat (unit 0 the flat map), p4h3 (H as 3 components), p4stale (TMU0's scale left
at a non-square texture's), p4noscale (left at 0), o1p4_p4, o3p4_p4 and p4m (the modelview moved)
are p4span's draw, H spanning 0-40 degrees. p4n is S1's H; p4neg is below the horizon, p4cross
crosses it, p4far is far outside the table.

**End to end, flat (s4v, s4d).** The recorded state and vertex values go through the integer
model and are compared against `nvref`, with the lobe's 3.02 bound plus 2 LSB:

| case | source alpha | destination |
|---|---|---|
| p4n | 3.000 | 6.000 |
| p4span and its variants | 2.150 | 4.301 |
| p4cross | 2.433 | 4.865 |
| p4neg, p4far | 0 (none lit) | 0 |

Each case is 3,528 samples. With no half-texel offset the error would reach about 9.29 LSB.

**Other modes (ratio, fold, nospec):** all 14 P4 draws are by S1's rule, the old behaviour. Every
lit case's worst sample is 254.4 to 255 LSB from `nvref` (the check asks >= 250). The probe's
counts there are `drawn with source alpha 0 16`, against 2 in the flat mode.

**F3:** the palette owner's sequences re-run with P4 drawn by its own program.
- O1 (P2 flat key, P4, P2 flat key) sends 1, 0, 0 tables. S3's A in P4's place sent 3.
- O3 (P2 K1, P4, P2 with no light) sends 1, 0, 0, and K1's table is kept.
- No P4 sends a table.

**F2:** the reuse arms re-run with P4's coordinates (`RETROGL_TNL_REUSE=1 RETROGL_VBO=1`).
- The output and the dump are equal, every vertex's s/w, t/w and q/w included.
- 71 of 75 draws reused the transformed positions, P4's included. 4 were transformed.

**`RETROGL_NV10=1`** equals `flat` byte for byte.

**Counts:** the ICD's own counts equal the probe's: 58 draws under combiners, spec 14; P4 drawn
14, one table made and downloaded once, never outside TMU0; one render start with no TMU0 scale.

### DOOM 3 1.3, demo1, live run 1 (`logs/d3/`)

The run:
- Wine in Docker (image `retro-wine-gl:bookworm`), on this DLL over the recording glide3x.
- `RETROGL_NV10=flat`, cfg `wait 2300;vid_restart;wait 120;quit`, exited rc 0 after 155 s.
- Trace capped at 1000 MB (1,052,803,470 bytes, not kept).
- Harness: a scratch copy of `tools/nv10s0e_d3wine.sh` that differs in two lines. `HERE` is fixed
  to this worktree, and the container is named `nv10s4-d3-1`.

The game copy, its `base/doomkey` included, was deleted after the run. See Keys.

**S4's trace checker:** PASS on all 12 checks (`run1_check.txt/.json`). Every one of the trace's
62,325 spec draws is `p4`, checked against design section 2's state.

**The whole run's lines add up within the run:**
- 4,331,097 draws under combiners;
- programs p1 912,459, p35 1,706,371, p2 805,055, p2v 107,404;
- p4 799,808: every spec draw;
- unknown, soft, zero and drop: 0.

**The p4 line:**
- texture setups 799,741;
- 1 table, downloaded once, 0 outside TMU0;
- 785,995 render starts, 0 at the zero corner;
- 7,864 with no TMU0 scale.

**The old value:** S3's checker fails the same run on `kinds` (62,325, every P4 draw) and
`totals` (stage S4 unknown).

**Fixture:** `tools/fixtures/nv10_live_demo1_s4.trace` (318,024 bytes, 6 windows, 82 draws under
combiners) is the reducer's output from this run, and the checker passes it.

## Mutation (`logs/mutation/`, scripts beside the logs)

**native: 23 mutants, 22 killed, 1 equivalent survivor.** Mutants of `fxnvspec_pin.h`, compiled
with the test as `run_all.sh` compiles it.
- N2, "the outer ring not zeroed", is equivalent: the formula is already 0 there for every lobe.
  The ring's nearest centres lie beyond each cut-off (33.98 > 31.4, 47.55 > 45, 62.82 > 60,
  77.91 > 75).
- N23, the ring written 255, is killed.
- Every TEST is killed by at least one mutant.

**DLL: 23 mutants, 22 killed.** Fork changes rebuilt into DLLs and run through the whole Wine
harness. D0, the control, passes and equals the shipped DLL once the time stamps are zeroed.
- D1, D3 and D5 crashed round 1's checker. After the checker fix (a NaN or missing coordinate now
  fails), round 2 kills them.
- D22, an RGB-writing P4 drawn with the lobe, survives: the probe has no such P4. Native N12 kills
  the same change.

**checker: 33 mutants, 32 killed.** Mutants of `nv10s4_check.py` against the final run's dumps.
K33 survives as labelled: a 1.0 + 2 bound is met exactly by this run's worst 3.000. K8 (0.5 + 2)
is killed.

**trace: 19 mutants, 19 killed.** Mutants of `nv10_trace_check.py`, `nv10_trace_reduce.py` and
the S4 fixture, against all of `test_nv10_trace.py`. The control passes 250.

**source tests: 45 mutants, 45 killed.** These cover the fork's text, git's answers, the pin, the
DLL, the Wine verdicts, the harness, the live run and `MD5SUMS`. Every S4 test fails under at least
one, and the B0 control survives.

## F1 option (b): not implemented

Option (b) of the S3 review's F1 would draw P2 in the vertex mode from a constant light when a
draw's light is constant. It is not implemented, for three costs:

1. **A per-draw test.** Every P2 draw would need a test that its light is constant over the draw:
   a walk over the draw's vertices, or the light's texgen, at every P2 render start.
2. **P2 would differ from its ARB twin.** P2 in the vertex mode is 0.1.105's DOT3 pass, so a
   special case would make the NV path draw what the ARB path does not.
3. **Rarely any benefit.** DOOM 3's lights are point lights, so the light vector is rarely constant
   over a draw. The test would cost on nearly every P2 draw and pay on almost none.

## Deviations from the design

1. **The lobe is on Glide TMU0, not TMU1.** Unit 1's coordinates ride in TMU0's vertex slot
   (`tmu_source[0] = 1`), as 0.1.105 lays out a single texture on unit 1. The design's "TMU1's
   s, t, q" are these. **[review]** R5: amending the design is a coordinator action, and S5 must
   revisit the choice.
2. **No eviction pin.** A lobe evicted from TMU0 is downloaded again at its next setup and counted.
   The live run downloaded it once. **[review]** The re-download now runs in Wine: `p4evict`, 2
   downloads (R6b).
3. **A render-start hook plus a `TexCoordPtr[0]` alias.** The hook is in `fxCheckTexSizes`. The
   alias is needed because 0.1.105's projective check reads unit 0's array (Bugs, 1).
   **[review]** It is no longer a hook in `fxCheckTexSizes`. P4's setup puts its own render start in
   front of that function (R4). The alias stays.
4. **The coordinates are pre-divided by TMU0's scale.** A stale scale of 0 takes the lobe's own
   (`fxnv_p4_noscale`). The design wrote s, t, q directly. The probe reproduces one cause of a 0
   scale (Bugs, 2). DOOM 3's 7,864 are unexplained. **[review]** The coordinates are no longer
   pre-divided: s, t and q are written as the design wrote them, with TMU0's scale the lobe's for
   the draw alone (R1). DOOM 3's 7,864 are explained (R2).
5. **Only lobe 0 is built, lazily.** The flat mode reads only that one. All four tables are in
   `fxnvspec.h` and tested natively.
6. **The palette owner's P4 table is unused (`FXNVH_PAL_SPEC`).** The lobe is `ALPHA_8`, so a P4
   sends no table. F3's sequences show that.
7. **The bound is 3.02 + 2 LSB, not 2.98 + 2.** 3.02 is lobe 0's measured dense bilinear maximum;
   the design's 2.98 is below it.
8. **Ratio and fold keep S1's rule for P4 until S5.** In nospec, S1's rule is the mode's meaning
   (P4 adds nothing). An RGB-writing P4 stays dropped in every mode.
9. **New code goes in a new header `fxnvspec.h` and a separate `nv10 p4` log line.** The totals and
   programs lines keep S3's format, so S3-era tools still parse them.
10. **The harness is new and S3's probe gained two hooks.** The new harness is `tools/nv10s4_*.{c,sh,py}`.
    The hooks are `NV10S3_ARB` and `NV10S3_THEN`, compiled out of S3's own build; S3's harness is
    unchanged. The probe also gained the `s4_pre_zero` and `p4noscale` cases.
11. **The trace checker judges at totals time.** A flat-mode spec draw that S4 would draw with the
    lobe but that was drawn by S1's rule is failed then, because the stage comes from the totals
    line.
12. **One compare per render start on the unset path.** The hook's compare runs on every render
    start, so with `RETROGL_NV10` unset the ICD does one load and compare more per render start
    than 0.1.105. Behaviourally the unset path is 0.1.105's, by every Wine arm. Folding the test
    into 0.1.105's existing DOT3 test would remove it; that was not done. **[review]** Removed
    (R4). The unset path's render start is 0.1.105's code.

## Bugs in other code

1. **`fxvbtmp.h` `check_tex_sizes` reads the wrong array** (0.1.105, pre-existing). It tests
   `TexCoordPtr[0]`, not the array `tmu_source[0]` names. With unit 1 riding in TMU0's slot, a
   projective unit-1 array would not switch the vertex format. S4 works around it with the alias.
2. **`fxtris.c` 1594-1602 leaves `s0scale` stale** (0.1.105, pre-existing). It updates TMU0's
   scale only on `_NEW_TEXTURE`, and only when the unit's texture has `DriverData`:
   - a cube map has none, so the scale stays stale;
   - a never-validated 2D texture has `sScale` 0, so an S1-rule draw over it sets the scale to 0.

   Whether an ARB draw in 0.1.105 meets the same stale scale is unproven. **[review]** R2 measured
   one case. In DOOM 3's demo1 on the unset ARB path (`logs/r2/run42_*`), 0.1.105's DOT3 vertex mode
   (`FXD3S_DOT3V`) sets TMU0's scale to 0 107,405 times, and never draws TMU0 coordinates while it
   is 0. On that path, in that run, the 0 is harmless.
3. **The design's 2.98 LSB is below lobe 0's measured dense bilinear maximum (3.0197).**

## Unproven

- **The silicon.** Nothing ran on it. The picture is an integer model until the `.124` gate (S6).
- **The texel-centre convention.** The tables use GL's centres. A TMU that samples without the
  half-texel offset would be off by up to about 9.3 LSB, outside the bound.
- **The hardware arithmetic.** The W clamp for Hz < 0 (`SST_TCLAMPW`), the TMU's bilinear
  precision and its rounding.
- **Eviction.** No run evicted the lobe, so the re-download path never ran. **[review]** It now
  runs in Wine (`p4evict`). DOOM 3 has not evicted it, and on silicon it is untried.
- **The 7,864 no-scale render starts.** Which cause makes DOOM 3 hit them is unknown, and whether
  the lobe's scale is right for them is shown only for the probe's case. **[review]** The cause is
  measured (R2) and reproduced (`p4afterv`, within the bound). The exact count is a whole-run
  figure, so the tests assert its share of P4 draws, never the number.
- **[review] Several contexts or threads (R3).** P4's arrays are now per context. Wine runs one
  context, so nothing has exercised two.
- **[review] The horizon on silicon (R7).** The s/q clamp, `SST_TCLAMPW` and the texel-centre
  convention wait for the S6 plan in "The S4 review".
- **`drawn - render starts`.** In the live run it is 13,813, taken to be pipeline runs with no
  vertices. Not traced. **[review]** Run 43: 13,829 of 799,610 (S4's run 1: 13,813 of 799,808).
  The review's render start, installed by P4's setup, reaches the same share of P4 draws as S4's
  hook did.
- **D22.** An RGB-writing P4 drawn with the lobe is covered only natively (N12). **[review]**
  Through GL it is equivalent: the matcher never gives kind `SPEC` with R, G or B written. Wine now
  shows that such a P4 is dropped (`p4rgb`).
- **Headroom.** The Wine run's worst is 3.000 LSB against the 5.02 bound, and native gives 2.000.
  **[review]** The checker now also asks for the model's own error, 3.02 + 0.5 and lit 0.68 + 0.5
  (R8).
- **Per-draw coverage of the live run.** The trace was capped: 62,325 of the 799,808 P4 draws were
  checked per draw; the rest only through the totals lines. Whole-run counts differ by about 1,000
  draws between identical runs, so only per-draw facts and identities within a run are asserted.
  **[review]** Run 43: 62,313 of 799,610.
- **NaN constants.** `nvref.h` keeps a NaN constant colour; the ICD stores 0. Comparisons exclude
  NaN constants.
- **Performance.** None was measured, including the unset path's one compare (Deviation 12).
  **[review]** That compare is gone. Nothing was measured in the review either.

## Rows for tests/README.md (not edited here)

`tests/run_all.sh` needs no change: its native loop compiles every `tests/native/test_*.c`, so it
picks up `test_icd_nv10_spec.c` by itself. **[review]** The review adds no native test: it changed
no header a native test pins. Its row below replaces S4's.

For the native list, after `test_icd_nv10_hw.c`:

```
    test_icd_nv10_spec.c   MesaFX ICD 0.1.107-nv10 candidate, NV10 stage S4: P4 in the flat mode
                          (fxnvspec.h or fxnvspec_pin.h) - the four lobe tables at their sizes
                          against tools/nvspec_model.py's digests, each lobe's bilinear bound, the
                          projective coordinates from H (Hz <= 0 through the W clamp), P4's state,
                          units and program, end to end through the integer model against nvref.h
                          within 3.02 + 2 LSB (S1's rule: 255), the other texel convention outside
```

For the fix-to-test table:

| fix | where | test |
|---|---|---|
| **voodoo-cleanroom ICD 0.1.107-nv10 candidate, NV10 stage S4 with its review: P4, DOOM 3's specular pass, drawn in the flat mode with the true 31.4-degree lobe (a 64x64 ALPHA_8 table read projectively from H on TMU0, the game's DST_ALPHA, SRC_ALPHA blend on alpha only); ratio/fold/nospec keep S1's rule. Review (R1-R8): TMU0's scale is the lobe's for a P4 draw alone and put back after it (R1), P4's render start goes in front of an unchanged 0.1.105 fxCheckTexSizes instead of a compare in it (R4), P4's arrays are per context (R3), DOOM 3's no-scale render starts traced to 0.1.105's DOT3 vertex mode (R2), Wine cases for an RGB-writing P4 and an evicted lobe (R6), the model's own error tier 3.02 + 0.5 / lit 0.68 + 0.5 (R8) (fork `retro3dfx-0107-nv10` `6406e7a` on S4's `97ad2f9` on the S3 review's `7e8a6e2`; DLL `26623b36`, S4's `2f1a1a9c` superseded; DOOM 3 1.3 demo1 under Wine: all 799,610 spec draws drawn with the lobe; 2026-12-23; host, Wine and Docker only, NOT RUN ON SILICON; `vcr-kmd/evidence/perf_1223/icdnv10s4/README.md`)** (clean-room lane) | ICD (`drivers/glide/fxnvspec.h` new, `fxnvsetup.h`, `fxnvdraw.c`, `fxdrv.h`, `fxapi.c`; `fxvb.c` back to 0.1.105's) and the S4 tools | `native/test_icd_nv10_spec.c` (8, `fxnvspec_pin.h` = the branch's fxnvspec.h byte for byte, unchanged by the review; 23 mutants, 22 killed, 1 equivalent) + `python/test_icd_nv10_source.py` (S4 12 + review 12 `test_s4r_*`; 45/45 and 52/52 mutants; skips loudly without the commits, the DLLs or the evidence) + `python/test_nv10_trace.py` (S4's p4 act/state/stage/line, 13 items; 19/19 mutants) + `voodoo-cleanroom/tools/nv10s4_wine.sh` + `tools/nv10s4_probe.c` + `tools/nv10s4_check.py` + `tools/nv10s4_eval.c` (34 arms with S3's, PASS on `26623b36`; S4's DLL fails exactly R1's counts; DLL mutants 22/23 at S4 and 7/10 at the review, every survivor a labelled equivalent; checker 32/33 at S4, the review's 9/9) + `tools/fixtures/nv10_live_demo1_s4.trace` |

## Files

### This folder

- `opengl32_retail_v0.1.107-nv10_26623b36.dll`: the review's DLL, the current one (untracked).
- `opengl32_retail_v0.1.107-nv10_2f1a1a9c.dll`: S4's DLL, superseded, kept for the old-value checks
  (untracked).
- `README.md` and `MD5SUMS`. `MD5SUMS` lists every other file here.
- **[review]** The review's files:
  - `logs/review/`: `build.txt`, `mergetree.txt`, and `harness.diff` (the probe's and the checker's
    changes against S4's);
  - `logs/wine_review/`: the two verdicts on this DLL, the harness's whole output, `dumps.md5` and
    `binaries.md5`, and the same harness on S4's DLL (`*_old_dll_2f1a1a9c.txt`, and its dumps'
    md5s in `dumps_old_dll_2f1a1a9c.md5`);
  - `logs/d3_review/`: run 43 (`run43_*`) and `commands.txt`;
  - `logs/r2/`: runs 41 and 42 on the instrumented DLL, plus `instrument.py`, `run_r2.sh`,
    `d3wine_r2.sh` (the harness copy with the `icdnt` and `icdarb` arms) and `source_check.txt`;
  - `logs/mutation/`: `dll_mutants_review`, `check_mutants_review` and `py_mutants_review`, each
    `.py` and `.txt`;
  - `logs/tests/`: `native_review.txt` and `python_review.txt`;
  - `logs/keyscan_review.txt`.
- `logs/build.txt` and `logs/mergetree.txt`.
- `logs/wine/`:
  - `s3_results.txt` and `s4_results.txt`, the two verdicts;
  - `harness.txt`, the harness's whole output;
  - `dumps.md5` (28 dumps) and `binaries.md5`, the run folder's files, which are not kept.
- `logs/d3/`: the live run.
  - `run1_harness.txt`, `run1_run.txt`, `run1_retrogl.log` and `run1_qconsole.log`;
  - S4's check, `run1_check.txt/.json`;
  - S3's check, `check_run1_s3checker.txt/.json`;
  - the fixture's reduction, `reduce_run1.txt`;
  - `commands.txt` and `keyscan.txt`.
- `logs/keyscan_final.txt`: the key scan over the finished folder.
- `logs/mutation/`: five scripts and their logs.
- `logs/tests/`: `native_spec.txt`, `python.txt` and `neighbours.txt`.

### Elsewhere in the worktree (untracked; the coordinator commits)

**New:**
- `tests/native/fxnvspec_pin.h` and `tests/native/test_icd_nv10_spec.c`;
- `voodoo-cleanroom/tools/nv10s4_probe.c`, `nv10s4_eval.c`, `nv10s4_check.py` and
  `nv10s4_wine.sh`;
- `voodoo-cleanroom/tools/fixtures/nv10_live_demo1_s4.trace`.

**Extended:**
- `voodoo-cleanroom/tools/nv10s3_probe.c`: the two hooks;
- `voodoo-cleanroom/tools/nv10_trace_check.py`: the p4 act and state, stage S4, the p4 line, the
  flat-mode rule;
- `voodoo-cleanroom/tools/nv10_trace_reduce.py`: it keeps the p4 line;
- `tests/python/test_nv10_trace.py`;
- `tests/python/test_icd_nv10_source.py`: the S4 section. **[review]** It also gains the review's 12
  `test_s4r_*` tests, and two S4 tests are updated: the harness's constants and the `MD5SUMS` list.
- **[review]** `voodoo-cleanroom/tools/nv10s4_probe.c` and `nv10s4_check.py` gain the review's cases
  and checks (`logs/review/harness.diff`).

## Re-running

From the worktree root:

```
gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs tests/native/test_icd_nv10_spec.c -lm -o <scratch>/t && <scratch>/t
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest tests/python/test_icd_nv10_source.py tests/python/test_nv10_trace.py -p no:cacheprovider
NV10S4_RUN=<n> bash voodoo-cleanroom/tools/nv10s4_wine.sh <this DLL> <outdir> voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll
```

The Wine run took 3 minutes 16 seconds. The DOOM 3 run:

```
bash voodoo-cleanroom/tools/nv10s0e_d3wine.sh copy <workdir>
NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' bash voodoo-cleanroom/tools/nv10s0e_d3wine.sh <this DLL> <workdir>/d3 <workdir> <n> 2300 1000
python3 voodoo-cleanroom/tools/nv10_trace_check.py <workdir>/run<n>/nv10.trace --totals <workdir>/run<n>/retrogl.log
rm -rf <workdir>     # the copy holds base/doomkey
```

Run 1 used a copy of the script with `HERE` fixed and the container named `nv10s4-d3-<n>`, as the
stage's rules name containers.

The mutation scripts take a scratch directory: `python3 logs/mutation/<name>.py <scratch>`.

**[review]**
- The Wine run is the same command on the review's DLL: run 9201, 1 minute 39 seconds of wall time
  (its log's first and last writes). Run 9202 put S4's DLL through the same harness, partly at the
  same time.
- Run 43 used the same DOOM 3 command, with the container named `nv10s4-finish-<n>`.
- Runs 41 and 42 used `logs/r2/run_r2.sh`. It needs a DLL built from `6406e7a` after
  `python3 logs/r2/instrument.py <tree>`, and `logs/r2/d3wine_r2.sh`'s `icdnt` and `icdarb` arms.
- The review's DLL is a `git archive` of `6406e7a`, built with cand-nv10's
  `build-mesafx-retail.sh` and `DRVSUFFIX=-nv10`.

## Keys

- The DOOM 3 key file was never printed, copied into the repo or committed.
- The scratch game copy, its `base/doomkey` included, was deleted after the run.
- The container (`--rm`, `nv10s4-d3-1`) took its Wine prefix and the expansion's key file with it.
- `logs/d3/keyscan.txt` scanned the run's evidence at the time.
- `logs/keyscan_final.txt` scans this whole folder, the new tools and tests, and the fixture once
  everything but `MD5SUMS` and `logs/tests/python.txt` was written. Those two are written after it,
  by `md5sum` and a pytest run.
- The final scan reads the key from the staged tree in place (`/mnt/retro-share`, read-only).
  Nothing is copied, and the scan prints counts only.
- **[review]** Runs 41 and 42 used one scratch game copy (`d3w`) and run 43 another (`d3f`), each
  made by the script's `copy` from the staged tree. Both were deleted, each with its `base/doomkey`;
  run 43's trace went with its copy. A search of the scratchpad for `doomkey*`, `xpkey*`, `*.pk4`
  and `nv10.trace` then found nothing. Each container (`--rm`, `nv10s4-finish-<n>`) took its Wine
  prefix with it.
- **[review]** The run logs list the game folder's file names and sizes (`doomkey`, `xpkey`), not
  their contents.
- **[review]** `logs/keyscan_review.txt` scans this whole folder and the review's changed tools and
  tests. It was taken once everything but `MD5SUMS` was written.
