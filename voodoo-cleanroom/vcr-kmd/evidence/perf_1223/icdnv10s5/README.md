# ICD 0.1.107-nv10s5, NV10 stage S5: P4 in the ratio mode

Dates: 2026-12-23 and 24. Lane: clean-room (`voodoo-cleanroom/`), our MesaFX 6.2.2 OpenGL ICD (fork
`voidsstr/retro3dfx-gl`, MIT) over our h5 Glide 3. The target is the Voodoo 5 6000 in `.124`
(Athlon XP 2400+ at 2004 MHz, SSE1 but no SSE2).

**This ran on the host, under Wine and in Docker only. It has NOT RUN ON SILICON.** Every claim
below about the picture comes from an integer model of the Glide state that the ICD recorded
(`tests/native/test_icd_nv10_ratio.c`, `tools/nv10s5_eval.c`). It stays a model until the `.124`
gate, which is S6. No fleet box was contacted and nothing was written to the share. No other stage's
evidence folder was edited.

The design is `voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md`. This stage follows
section 3.5 (P4 as proposed), 4.4-4.6 (H and the spread), 5.6, 6.2, 6.4 (the cull), Appendix C, the
review notes, and the S5 row of section 7. This README replaces the "NOT DONE" note that was here.
`partial/` is kept unchanged: it is the work of an implementer who died during the stage (see "The
partial work").

**This record includes the S5 review round (2026-12-24).** The reviewer passed S5 at `5f1b383` (DLL
`828d3c0a`) with four findings. Two were fixed in the code, one in this README, and one was deferred
to S6 (see "The S5 review"). The fork head is now `30e2152` and **the DLL is `f4cc1a6b`**. Every
host test, the Wine arms and the live DOOM 3 run were run again on it. Where a number below comes
from the pre-review build, the text says so.

## In brief

DOOM 3's specular exponent pass is P4. Before S5, `RETROGL_NV10=ratio` drew P4 by S1's rule:
untextured, with source alpha 0, so the specular term added nothing. S5 draws P4 in the ratio mode
as section 3.5 proposes. The decision is made once for each GL call (`glDrawElements` or
`glDrawRangeElements`), from that call's own index list:

- **The F = 0 cull (section 6.4).** If no used normal of the bump map can light any H in the call,
  P4 is not drawn. The COLOR draws that follow on the same call key (P5) are also skipped, until
  the next draw that writes alpha. The skip is part of the cull, not an option: a culled P4 leaves
  dst.a at P1/P2's N.L rather than 0, so a P5 drawn after it would add specular that is not there.
- **The ratio** applies when the bump map is paletted, every referenced H is within 10 degrees of
  H0, H0 is within 75 degrees of z, and there are two TMUs. It draws the narrowest lobe c with
  f_c(z.H0) >= 1/2 at x2, or the 75-degree lobe at x4 when H0 is between 50.38 and 75 degrees. This
  is multiplied by G_k = f(N_k.H0) / f_c(z.H0), taken from the bump map's palette: a 6666 table whose
  top six bits are round(63 G / s).
- **The effective lobe** applies when the map is paletted but incoherent, when H0 is beyond 75
  degrees, or when there is only one TMU. It also applies to every unpaletted map other than
  `_flat`. It draws a table for the map's class (median tilt 10, 20, 30 or 40 degrees) on one TMU.
  Each class table is 256x256 over that class's own half-width (since the review; before it they
  were 64x64 over tan 80).
- **`_flat`** keeps S4's true lobe, with G = 1.

With `RETROGL_NV10` unset, the DLL behaves as 0.1.105 on every unset Wine arm. The extension string
and the ARB path's Glide recording match byte for byte, and `C:\retrogl.log` matches once pids,
handles and the nv10 lines that 0.1.105 does not write are taken out. The unset arms also match S4's
DLL byte for byte, with pids and handles masked. With `RETROGL_NV10=flat` the DLL behaves as S4's on
S5's flat arms, and S4's own harness passes on it.

Under Wine, each of S5's 30 cases (25 of them P4) gets the mapping that the rule gives. At every
judged vertex, the recorded pipeline equals the rule's integer model. For every culled draw, `nvref`
gives F = 0 at every pair of used normal and referenced H. The same harness fails on the first build
(made before the hook fix), on S4's DLL, and on S5's pre-review DLL `828d3c0a` (at the class
tables).

The live run used DOOM 3 **1.3.1** demo1 under Wine. The staged tree has been 1.3.1 since
2026-12-23 21:14, so this is not S4's 1.3. S5's trace checker passes, with unknown 0 and soft 0.
These figures are run 7's, on the review's DLL. Run 1, on the pre-review DLL `828d3c0a`, is within
about 1,000 draws of it:
- The rule decided 799,684 P4 calls and culled 26,483 of them (3.3 %). Section 6.4 guessed 10-30 %
  and said S5 would measure it. The culls skipped 26,565 P5 runs with them.
- The drawn P4s had 759,472 render starts:
  - 39,065 (5.1 %) take the ratio;
  - 717,854 (94.5 %) take the effective lobe, 701,853 of them because H spreads more than 10
    degrees across the call;
  - 2,553 take `_flat`.

## The S5 review: four findings

The reviewer passed S5 at `5f1b383` with two minor findings and two nits. Each was checked again
before anything changed.

**1. The class tables could not resolve their peaks (minor). FIXED in `30e2152`.**
- **Re-verified.** At the design's 64x64 over [-tan 80, tan 80]^2 a texel is 2 tan 80 / 64 = 0.18
  wide in the plane. At the axis that is about 10 degrees. The bilinear read at a class's peak
  averages texels centred 7.1 degrees off it. Measured with the shipped coordinates
  (`the_class_tables_resolve_their_peaks`): the 10-degree class read 13.45 LSB low at its peak and
  the 20-degree class 6.22 LSB low (-6.99 and -3.20 on average over 0-20 degrees). Before the
  review, `end_to_end_effective` ran class 1 alone, so it never saw class 0.
- **The fix.** Each class table is 256x256 over [-R_c, R_c]^2, with R_c = tan(min(theta_c + 3, 80)):
  the lobes' own rule from section 3.5. theta_c is the last angle at which the class's 255 E is 0.5
  or more: 49, 70.5, 89.5 and 90 degrees. So R_c is tan 52, tan 73.5, tan 80 and tan 80, and the
  effective draw's k is 1 / (2 R_c) for its class. The builder computes one octant (8,256 of the
  65,536 texels, since E depends on u^2 + v^2 alone) and writes its eight mirror images.
- **The result.** Every class reads within 0.53 LSB of its curve at 0-15 degrees and wherever E >
  0.1. The 0-20 degree mean is within 0.08 LSB. Section 3.5 holds the lobes to 0.7 LSB where F >
  0.1, and the test holds the classes to the same. 128x128 is not enough: its 20- and 30-degree
  classes read 0.80 and 0.92 LSB off (native mutant N50).
- **Tests.** The new `the_class_tables_resolve_their_peaks` checks every class at 0-80 degrees
  against 255 E(theta), with the 64x64 tables as the old value. `end_to_end_effective` now runs all
  four classes. The "0.34 LSB" figure in the first README was for class 1 alone; it is corrected
  under Results. Appendix C's oracle (`tools/nvspec_model.py`) still builds 64x64 tables and is not
  changed (Deviation 11).

**2. The cull test could not see the margin (minor). FIXED (a test, no code change).**
- **Re-verified.** Mutant Mb2, a 1-degree margin, passed every behavioural test. The cull test
  modelled the cube as an 8-bit texel of each exact direction, which is a cube of unlimited
  resolution. It never modelled the 32x32 faces' bilinear blends and edge clamps, which are what the
  margin is for. So only the constant pins killed Mb2.
- **The fix.** `the_cull_against_doom3s_cube` models DOOM 3's 32x32 normalisation cube as GL reads
  it: face selection, bilinear filtering and the edge clamp. Each texel is rounded to 8 bits, and in
  a second model truncated. The test sweeps 2,840 H along the faces' edges, corners included. Each
  H is paired with normals that bring a cube read near f's cut-off, and `nvref` is asked whether a
  culled pair is lit. `cd_lit`, which the random cull test uses, now reads the 32x32 cube too.
- **The result.** At the shipped 2-degree margin the cull takes none of the 78,278 pairs whose cube
  reads come near the cut-off, lit or not. With a 1-degree margin it would cull 530 lit pairs under
  the rounded cube (0 under the truncated one), and the old continuous model sees none of them. In
  this sweep a 1.25-degree margin still culls 82 lit pairs, and at 1.3 nothing is culled. Mutants
  N51 (1 degree, the reviewer's Mb2) and N52 (1.25) are now killed by this test, not only by the
  pins. The header's comment cites the sweep, and the margin stays 2.

**3. The decision's CPU cost (nit). REJECTED for S5, deferred to S6 as the finding allows.** The
reviewer pointed at H0's double-precision 1/sqrt per sample and the G builder's two `FLDCW` per
entry, against section 6.2's budget. The figures are this README's own estimates (1.8-3.6 µs a call,
12-17 µs a G table), and both are real costs. They were not changed now because:
- **Nothing here measures them.** S6 measures on `.124`, which is where a change would show.
- **Each cheaper form changes bits that the tests pin.** RSQRTSS is an approximation whose result
  differs between Intel and AMD parts, so the host could not reproduce the Athlon's H0. A
  single-precision `sqrtss` H0 is exact but gives a different H0, and so other G bytes near a
  rounding edge. `cvtss2si` and `lrint` follow the current rounding mode: half-even by default,
  which turns 32.5 into 32 where round() gives 33, and a game that changes the mode changes the
  bytes. The mode-free SSE1 conversion, `cvttss2si`, needs the value in single precision, which again
  moves bytes. Every one of these needs the G tables re-derived against the oracle and the pins
  rewritten. That is a change for when S6 can show it is worth it.
- **The review's own change** costs nothing per frame. Each class table is built once per process
  (about 1.0-1.7 ms a class [I]) and holds 64 KB of TMU0 memory, 256 KB for the four (see "CPU
  cost").

**4. Per-map tables against the classes were never measured (nit). FIXED in this README.**
Section 3.5 says "S5 measures whether per-map tables are worth their cost", and S5 did not. That is
now Deviation 10. The live run says how the classes are used: classes 0 and 1 serve 337,025 and
323,826 of the 717,854 effective render starts (92 %). Whether a map's own table would be worth about
1 M evaluations of f per map (section 3.5's estimate) needs DOOM 3's per-map index histograms set
against pictures. That is S6's to judge.

## The S5 row, item by item

**H0 over indices, not slots.** The old value is a garbage slot that moves `fxd3_mean_dir`'s mean.
- Checked by: native `h0_samples_indices_not_slots`; Wine `r_garb`.
- Result: taken over the array's slots, H0 is 47.73 degrees from z, a garbage read. Over the index
  list it is 17.99 degrees, which gives `r_l0`'s decision and G table.

**The spread pass over every referenced vertex.**
- Checked by: native `the_spread_pass_sees_every_referenced_vertex`; Wine `r_band`.
- Result: a far H at a vertex that the 32 samples miss is seen.

**The lobe pick, with the x4 rule above 50.4 degrees, at 50, 50.4, 55, 70 and 76 degrees.** The old
value is G clipped at 2 at 70 degrees.
- Checked by: native `the_lobe_pick`, which also checks the oracle's pick at 16 angles.
- Result: the pick equals `nvspec_model.py`'s `pick_lobe`, and the x4 edge is 50.38 degrees. At 70
  degrees, G clipped at 2 loses at least 15 LSB.

**The 6-bit-aware ratio builder.** G <= 2 at x2 and G <= 4 at x4; G = 1 is encoded as 0x80 or 0x40.
- Checked by: native `the_g_bytes`, `the_g_table_against_the_oracle`.
- Result: the entries are the oracle's 'proposed' ones, read back as the board reads them. Appendix
  C's truncating 'model' rule reads other entries (the old value).

**Effective-lobe classes.**
- Checked by: native `the_effective_classes`, `the_class_tables_resolve_their_peaks` (the review);
  Wine `r_farB`.
- Result: E(0) and the curve are within 1 LSB of the oracle. Each 256x256 table is within 1 LSB per
  texel of the oracle's curve sampled at the same texel centres. Each class reads within 0.53 LSB of
  its curve at 0-15 degrees; the pre-review 64x64 tables read 13.45 LSB low at class 0's peak.
  `r_farB` gets class 2 and `r_far` class 0.

**The cull never fires where `nvref` gives F > 0.** The row asks for draws of 33-500 vertices, with
the far H unsampled, with small mip levels, with index 255, with a zero and a NaN H, and with an
unpaletted map other than `_flat`.
- Checked by: native `the_cull_never_fires_where_nvref_lights`, `the_cull_against_doom3s_cube` (the
  review), `an_unpaletted_map_is_never_culled`; Wine `r_far`, `r_mip`, `r_nan`, `r_zero`,
  `r_unpal78`, `r_band`, `r_cull`, `r_cull2`, `r_flat78`.
- Result: 53,369 `nvref` checks in the culled draws, none lit. Each old rule culls draws that `nvref`
  lights (table below). Through the 32x32 cube no culled pair is lit; a 1-degree margin would cull
  530 lit pairs.

**The P5 partner skip and its state machine.**
- Checked by: native `the_partner_skip`; Wine `k_p5`, `k_p5b`, `k_p5o`, `k_aw`, `k_p5a`, `k_p5c`;
  the `test_sm_*` and `test_s5skip_*` tests in `tests/python/test_nv10s5_trace.py`.
- Result: a culled P4 has both of its P5s skipped. A P5 of another count is drawn. An alpha writer
  ends the skip, and so does a colour clear.

**Counters.**
- Checked by: the `nv10 ratio:` line, which both checkers read, and
  `test_s5_the_ratio_line_prints_what_the_checkers_read`.
- Result: the counts on the Wine and live lines add up.

**End to end.** The integer model of the recorded ratio and effective draws, with the doubling
blend, must equal Appendix C's model of the same mode within 1 LSB per pixel.
- Checked by: native `end_to_end_ratio`, `end_to_end_effective` (all four classes since the
  review); Wine `r5`, `r5d`, `r5r`.
- Result: the ratio is 0 LSB off at source and destination. The effective lobe is 1 LSB off at the
  source and 2 LSB at the destination (Deviation 6).

## The commits

The fork is `.../build/cand-nv10s5/build/retro3dfx-gl`, a git worktree of the shared clone in the
`q2once` worktree. The shared clone stays on `retro3dfx-0105-texround` at `088f007`. The commits are
on branch `retro3dfx-0108-nv10s5`, on top of the S4 review's `6406e7a`. They are not pushed; the
coordinator pushes.

    2dfbe4ad6b7c19e04d1205b114ac821314adddcc  NV10 S5: P4 in the ratio mode - H0 over the index list,
        the F = 0 cull and the P5 partner skip, the lobe set with the x2 / x4 G table, the effective
        lobe's classes
    5f1b383595394e51f4797a88d69e46680d6d2566  NV10 S5: keep the ratio mode's driver hooks across a
        make-current
    30e2152ed39d0e1c6881d18470a3c057a2f945ab  NV10 S5 review: the effective lobe's class tables
        256 x 256 over a per-class half-width   (the head)

- `2dfbe4a` changes 8 files, +2,032 / -93:
  - `fxnvratio.h` is new (+936, pure C);
  - `fxnvsetup.h` +698 / -78, `fxnvdraw.c` +364 / -8, `fxdrv.h` +23 / -1, `fxtris.c` +8 / -4;
  - one line each in `fxdd.c` (the build tag), `fxvb.c` (the partial's `ctx` argument) and
    `fxsetup.c` (`fxnv_culled`).
- `5f1b383` changes 3 files:
  - `fxdd.c` +3: one pointer test at the end of `fxSetupDDPointers`;
  - `fxdrv.h` +1;
  - `fxnvdraw.c` +17 / -6.
- `30e2152` (the review) changes 2 files, +57 / -30:
  - `fxnvratio.h` +55 / -28: `FXNVR_CLASS_SIZE` 256. `fxnvr_R_eff` and `fxnvr_k_eff` become
    `fxnvr_class_deg`, `fxnvr_R_cls` and `fxnvr_k_cls`. `fxnvr_class_table` takes the class and
    builds one octant. The header comment states the class tables' deviation and cites the cube sweep.
    The file is now 963 lines, with 40 functions (39 before);
  - `fxnvsetup.h` +2 / -2: the builder gets the class, and the effective draw's k comes from it.
- These files are not touched: `fxddtex.c`, `fxsetup.h`, `fxapi.c`, `fxnv10.h`, `fxnvmatch.h`,
  `fxnvhw.h`, `fxnvspec.h` and the Makefiles. `test_s5_the_commits_change_their_files_and_no_other`
  checks all three commits' file sets through git, and pins the review's two-line change to
  `fxnvsetup.h`.
- The fork's tree is clean (`git status` prints 0 lines), and `cand-nv10s5/.buildnum` is back at 106.

## The DLL

- **File:** `opengl32_retail_v0.1.107-nv10s5_f4cc1a6b.dll`, md5
  `f4cc1a6b857671ebb929ab5fbad2334a`, 3,058,335 bytes, built from the review's `30e2152`. It is
  untracked (`.gitignore`: `*.dll`) and must never be committed. The build record is
  `logs/build.txt`; its last section is the review's build. S5's pre-review DLL, `828d3c0a` (from
  `5f1b383`), is no longer in this folder; it is the old value of the review's Wine run 15 and live
  run 1.
- **Build:** made in `voodoo-cleanroom/build/cand-nv10s5` by that tree's own
  `build-mesafx-retail.sh`, with `DRVSUFFIX=-nv10s5` and the shipping flags `-O2 -ffast-math
  -march=pentium3 -mtune=pentium4 -mfpmath=sse`. Its tag is `[voodoo-cleanroom 0.1.107-nv10s5]`.
  - The script writes the candidate's own `cand-nv10s5/out/opengl32_retail.dll`, and the DLL was
    copied from there.
  - No other build's `out/` or objects were copied in, and `voodoo-cleanroom/out/` was never written.
  - After each build, `.buildnum` went back to 106 and the fork's tracked build outputs (160 paths)
    were restored. The 6 new untracked objects were removed.
- **Imports:** the same 195 names as 0.1.105's `a73eb2b5`, the S4 review's `26623b36` and S5's
  first `828d3c0a`: GDI32 17, KERNEL32 43, msvcrt 52, USER32 16, glide3x 67. The sorted named
  imports from `objdump -p` have md5 `8a3216ffc4bb6f20d06d9b86bdce3648` for S4's DLL and both of
  S5's.
- **Exports:** the same 966 names.
- **No SSE2:** 6,078 functions and 416,086 instructions, with no SSE2 instruction in any function.
- **Against `828d3c0a`, function by function** (mnemonics, addresses aside), only one function
  changed: `_fxnvSetupTexture_NoLock` went from 1,291 to 1,344 instructions (+53). That is the class
  table's build and the effective draw's k, both inlined there. `_fxSetupTexture_NoLock` differs by
  one alignment no-op, because it follows that function and its start moved (from 0x634c7d03 to
  0x634c7e44). No function was added or removed: the three new helpers are static inline and
  inlined.
- **Warnings:** 543 in all, 87 distinct. These are the same counted lines as S4's and the S4
  review's builds, so S5 and its review add none.
- **Five builds were made:**
  - `0ea633ca`, from `2dfbe4a`. It loses the hooks at the first make-current. It is kept out of this
    folder, and its Wine verdict is `logs/wine/s5_results_old_dll_0ea633ca.txt`.
  - `789329e0`, from the working tree with the hook fix.
  - `828d3c0a`, from the committed `5f1b383`: S5's DLL before the review.
  - `952a7e77`, from the review's working tree.
  - `f4cc1a6b`, from the committed `30e2152`: THE DLL.

  `789329e0` and `828d3c0a` are equal once the COFF and export time stamps and the PE checksum are
  zeroed; both then hash to `9e3adba897f6d727050a7b85650c453c`. `952a7e77` and `f4cc1a6b` are equal
  the same way; both hash to `63d330ab4c065f70e1ef1d8818c5a2a5`, and their raw bytes differ at
  0x88, 0xd8, 0xd9 and 0x21b404 alone.

## The merge with 0.1.106

```
git -C <fork> fetch -q origin && git -C <fork> merge-tree --write-tree HEAD origin/retro3dfx-0106
```

`origin/retro3dfx-0106` is `88d45a2`. The merge was run after each commit (`logs/mergetree.txt`) and
again for this record. At the head `30e2152` it exits 1, with tree
`35f4f2fa3f232b2c0b3cccff30d584d8525f90cc`; at `5f1b383` the tree was
`2ad74ada5be630f2152596692a89fe0e966761e6`.

- The **only** conflict is `fxdd.c`'s build tag, `0.1.107-nv10s5` against `0.1.106`. This is known
  and acceptable. Its stage-2 blob is the same as at `5f1b383`, because the review touched no file
  that 0.1.106 touches.
- `fxsetup.c`'s include line does not conflict. `fxdrv.h`, `fxsetup.c` and `fxsetup.h` auto-merge.
- `5f1b383`'s hook line merges cleanly at the end of the merged `fxSetupDDPointers`
  (`logs/mergetree.txt` shows it).
- The review's two files merge as the head's own blobs.

## The partial work: kept and replaced

The dead implementer's work (`partial/`, base `6406e7a`) was checked against the design one function
at a time, then kept where it was right and fixed where it was not.

- **`fxnvratio.h`** (799 lines). At `5f1b383`, 32 of its 35 functions were kept as they were: the
  code is identical once comments are stripped.
  - The kept functions cover: the P4 rule; H's classes; the index list; `fxnvr_mean` (H0 through the
    index list); `fxnvr_spread`; the cull's t; the pick; the G byte, table, key and keep; the program;
    the class curve, table and pick; the analysis; and the partner-skip state machine.
  - Its constants are kept: 32 samples, 10 degrees, the 2-degree margin, 89, 75, 1/16, the span
    limit and index 255.
- **Fixed:**
  - `fxnvr_beta_max`. The partial skipped index 255 by its number and returned 180 degrees (never
    cull) for a zero-length entry. It now skips an entry by its LENGTH: an entry that cannot light
    any H up to 1.01 long. So a real normal stored at index 255 counts. An entry longer than 1 has
    its tilt widened by the extra angle it lights at (Deviation 3).
  - `fxnvr_decide`. It gains S4's zero corner: unit 1 is not the normalisation cube, or there are
    fewer than 3 coordinates.
  - `fxnvr_flat_texel`. The test is the same, now written with a named tolerance
    (`FXNVR_FLAT_TOL`).
- **New:**
  - `fxnvr_g_read`: the board's 8-bit read of a 6-bit entry.
  - `fxnvr_lit_deg`: the angle within which a normal of length l lights.
  - `fxnvr_class_pick_e0`: the pick against cached E(0)s.
  - `fxnvr_decide_tex`: for a run with no readable call, its texture's mapping, never culled.

  The header comment was rewritten, with each deviation stated where it is made. The file was 936
  lines at `5f1b383`.
- **Changed again by the review (`30e2152`):** `fxnvr_class_table`, one of the 32 kept functions,
  now builds a 256x256 table over its class's half-width. The partial's `fxnvr_R_eff` and
  `fxnvr_k_eff`, two more of them, became the per-class `fxnvr_class_deg`, `fxnvr_R_cls` and
  `fxnvr_k_cls`. So 29 of the partial's 35 functions are now as it wrote them, 4 are changed and 2
  are gone, and the file holds 40 functions in 963 lines.
- **`fxvb.c`:** the partial's one line (`fxnvEmitUnits(ctx, ...)`) is kept as it was.
- **`fxddtex.c`:** the partial's 5 lines are **replaced**. They set `ti->nvrGen++` where texels
  change and freed `ti->nvrTex`, fields that no header declared, which is one reason the partial did
  not build. S5 does not touch `fxddtex.c`. Instead, `fxnvdraw.c` wraps the context's `TexImage2D`,
  `TexSubImage2D`, the two compressed variants and `DeleteTexture`, plus `Clear` for the partner
  skip. This keeps the ratio mode's state out of the shared texture code and off the unset path. S5
  declares `nvrTex` as the last member of `tfxTexInfo` and `nvr` as the last member of the context.
- **Everything else is new.** The partial never wrote the setup in `fxnvsetup.h`, the draw path, the
  partner skip and counters in `fxnvdraw.c`, the tests or the harness.

## What the code does

### The decision (`fxnvdraw.c` `nvr_DrawElements`, `fxnvsetup.h` `fxnvr_decide_now`)

In the ratio mode, the context's `DrawElements` and `DrawRangeElements` entries are replaced. Each
call records its index pointer, type and count, and its vertex pointer and stride; together these
are the call key. It also records unit 1's array, which holds H. The first P4 run of a call decides
for every run of that call: Mesa may draw one call in several pipeline runs. The decision takes the
first match in this order:

1. Unit 1 is not DOOM 3's normalisation cube, or there are fewer than 3 coordinates: S4's zero
   corner.
2. **Cull**, when all of these hold: the call was recorded; the map is paletted or `_flat`; no H is
   bad; and every referenced H lies within t = min(theta0 - beta_max - 33.4, 89) degrees of H0.
3. The map is `_flat`: S4's true lobe.
4. Any other unpaletted map: the effective lobe, class 1 (20 degrees).
5. Incoherent (some referenced H is more than 10 degrees from H0, or there is no direction): the
   effective lobe.
6. H0 is beyond 75 degrees: the effective lobe.
7. There is no second TMU: the effective lobe.
8. **The ratio**.

Some runs have no readable call: `glBegin`, `glDrawArrays`, a display list, texgen or a texture
matrix on unit 1, a vertex program, an H array that runs past its buffer, or an index span of 2^20
or more (or a mask that cannot grow). Such a run takes its texture's mapping and is never culled.

The decision is taken in the hardware check (`fxnvHwState`, which `fxCheckIsInHardware` runs when
the GL state changes). A culled run returns `FXD3S_SKIP`, before T&L and before the texture units
are set up. That path leaves the state flags set, so the next run is checked again.

### H0 and the spread pass (`fxnvratio.h`)

- **`fxnvr_range` and `fxnvr_mark`** find the index list's range and fill a byte mask of the
  vertices it references. The mask grows per context, never per call. At a span of 2^20 or more
  there is no mask, and the run is decided as one with no readable call.
- **`fxnvr_mean`** computes H0 = normalize(sum normalize(H_i)) over at most 32 samples, at positions
  k n / 32 **of the index list**. It never samples the slots, which DOOM 3 leaves holding stack
  garbage where no index names them. The ARB path's `fxd3_mean_dir` samples slots and is not
  changed here.
- **`fxnvr_spread`** visits every masked vertex once. It tests the angle rather than computing it:
  with d = H0.H, an H passes angle t when d >= 0 and d^2 >= cos^2(t) |H|^2. One pass covers both the
  10-degree coherence test and the cull's t.
  - An H fails both tests and stops the pass if it is zero (every component under 2^-50), or if a
    component is Inf, NaN or at least 2^60. This is tested on the float's bits, because
    `-ffast-math` may assume there is no NaN.
  - The pass also stops once both tests have failed. So the "bad H" counter undercounts, though the
    decision is the same either way.

### The cull, beta_max and the partner skip

- **`fxnvr_beta_max`** is computed per map, at its first use after every image specification. It is
  the largest tilt of any palette entry that ANY mip level uses and that can light some H, where H
  is up to 1.01 long: the longest texel the normalisation cube gives. An entry longer than 1 is
  widened. For `_flat`, beta_max is its texels' largest tilt.
- **The 2-degree margin** over 31.4 covers the cube's texel length, which takes 0.9 of the 2
  degrees (`fxnvr_lit_deg(1.0)` = 32.3 degrees). Since the review, a model of DOOM 3's 32x32 cube
  backs the rest, its bilinear blends and edge clamps. In that test's sweep a 1.25-degree margin
  still culls lit pairs and a 1.3-degree one culls none (`the_cull_against_doom3s_cube`).
- **A culled P4** is a run that is not drawn: `FXD3S_SKIP`, with `FXD3_WHY_NV_CULL` = 10, written to
  the trace as `act=cull` with d3 state 2. It arms the skip with its call key.
  - A COLOR run with that key is not drawn either.
  - The skip ends at the next run that writes alpha, or at a colour clear under an alpha mask.
  - A COLOR run with another key or count is drawn.
- **Re-specified textures.** `nvr_TexImage2D` and its siblings clear a texture's facts, so a map
  given new texels is decided again (Wine `r_resp1`, `r_sub1`).

### The ratio (`fxnvsetup.h` `fxnvr_setup_ratio`, `fxnvRatioRenderStart`, `fxnvr_g_ensure`)

- **The setup** is 0.1.105's two-texture Napalm setup, with unit 1's texture swapped for the lobe:
  **G (the bump map, P_8) on TMU1, upstream, and the lobe (ALPHA_8) on TMU0, downstream** (Deviation
  1).
- **The program** (`fxnvr_program`):
  - TMU1 passes its palette's alpha, G / s.
  - TMU0 multiplies its lobe's alpha by that, with the x2 or x4 shift.
  - The frame buffer takes the texture alpha.
  - The game's `DST_ALPHA, SRC_ALPHA` blend on alpha does the doubling.
- **The G table** (`fxnvr_g_table`) has 256 entries G_k = f(N_k.H0) / f_c(z.H0), clamped at the
  shift. Where f_c is under 1/16, G_k is 1 (Appendix C's rule). Each byte is `round(63 G / s) << 2`
  in every channel, from the DOT3 palette cache's decoded normals. G = 1 is stored as 0x80 at x2 and
  0x40 at x4. The board reads `(v6 << 2) | (v6 >> 4)`, which gives 130 and 65.
- **Sending it.** The table goes out with `grTexDownloadTableExt(GR_TMU1,
  GR_TEXTABLE_PALETTE_6666_EXT)` at the run's render start, through the shared palette record
  (`d3palKey` and the rest, design 5.6). It is kept, not re-sent, when the record already holds that
  key, source, generation and H0.

### The effective lobe and its classes

- **Each class** is a table of E(theta): the azimuth mean of f(N.H) over a Rayleigh tilt law with
  median 10, 20, 30 or 40 degrees, capped at 70 (Deviation 2).
  - The curve has 181 points at 0.5-degree steps. It is made by quadrature once per process per
    class: 140 tilt bins plus the cap, by 64 azimuths.
  - The table (since the review) is 256x256 ALPHA_8 over [-R_c, R_c]^2, with R_c = tan 52, tan
    73.5, tan 80 and tan 80 for classes 0-3. That is the lobes' rule tan(min(theta_c + 3, 80)), where
    theta_c is the last angle at which the class's 255 E is 0.5 or more. Its texel centres are the
    lobes' ((i + 0.5) step - R_c), and its outer ring is 0 (Deviation 11).
  - The bytes are built once per process for each class. One octant, 8,256 of the 65,536 texels, is
    computed and written to its eight mirror images. Each context makes the table into a hidden
    texture at its first use.
  - The effective draw's coordinates use k = 1 / (2 R_c) for its class: S4's coordinate setup with
    the class's k.
- **The pick.** A paletted map takes the class whose E(0) is nearest its own. The map's E(0) comes
  from its base level's index histogram, with index 255 not counted. An unpaletted map takes class 1.

### Counters and log lines

- **The mode line.** In the ratio mode only, `nv10: ratio mode - P4 by its call (...)` follows the
  mode line.
- **The ratio line.** In the ratio mode only, `nv10 ratio:` follows the `nv10 p4` line at the end of
  every context. It prints all 35 counters (`FXNVR_NC`):
  - the ratio by lobe, and x4; the effective lobe by class and by reason; `_flat`; the zero corner;
    no table;
  - culled calls, culled runs and P5 runs skipped, with their sum set against the two independent
    cull counts (`fxnvdraw.c`'s, and `fxtris.c`'s `fxnv_culled`); skips ended; colour runs armed
    with no call;
  - decisions from the call, with the indices and vertices read; bad H; spans too big; decisions
    from the texture alone; later runs of a decided call;
  - G tables sent and kept; class tables made; texture scans;
  - ratio setups on the wrong TMUs and with a bump map not stored P_8, both of which must be 0; P4
    setups outside a draw.
- **Its counts are of render starts.** One render start can serve several runs of the same mapping.
  The `nv10 p4` line's `drawn` counts every drawn P4 run, of every mapping.
- **The other lines** (totals, programs and p4) keep S4's text (Deviation 8).

### The unset and flat paths

- **Unset.** The new instructions are:
  - one `if (fxMesa->nvr)` at the end of `fxSetupDDPointers`, which runs at context creation and at
    each make-current, never in a draw;
  - in `fxRunPipeline`'s skip counters, one `>= FXD3_WHY_NV_UNKNOWN` compare in place of S4's two
    `==` compares, so a cube-map skip makes one compare fewer.

  No draw path that a game reaches does new work.
- **Flat.** `fxMesa->nvr` is NULL outside the ratio mode. So the flat mode meets a NULL test in
  `fxnvHwState`, `fxnvEmitUnits`, `fxnv_p4_start` and `fxnvSetupTexture_NoLock`, and nothing else.

## The hook bug, found by the Wine run (`5f1b383`)

`fxMesaMakeCurrent` runs `fxSetupDDPointers`. That assigns `ctx->Driver.Clear`, `TexImage2D`,
`TexSubImage2D`, the two compressed variants and `DeleteTexture` again, after the ratio mode had
hooked them at the context's creation. So from the first make-current on, the ratio mode lost its
six hooks:

- A `glClear` no longer ended the partner skip, so in Wine `k_p5c` had its P5 skipped.
- A texture given new texels kept its old facts. So the old decision culled `r_resp1` and `r_sub1`,
  whose new texels the rule draws (0 draws, not 1).

The fix moves the six hooks into `fxnvRatioHooks`. It keeps the first original and replaces only
that, so a second call is safe. `fxSetupDDPointers` calls it at its end when the ratio mode is on.

The first build's Wine verdict is the old value (`logs/wine/s5_results_old_dll_0ea633ca.txt`). It
fails exactly those three cases in all three ratio arms, plus the ratio line's far count (3 < 5).
Its unset and flat arms are still S4's DLL's.

## Results

### Host: `tests/native/test_icd_nv10_ratio.c` (new), 24/24, 0 warnings (`logs/tests/native_ratio.txt`)

The test is built and run the way `tests/run_all.sh` builds every `tests/native/test_*.c`. It had 22
tests at `5f1b383` (`logs/tests/native_ratio_5f1b383.txt`); the review added
`the_class_tables_resolve_their_peaks` and `the_cull_against_doom3s_cube`, and rewrote
`the_effective_classes` and `end_to_end_effective`.
- It reads `tests/native/fxnvratio_pin.h`, which is byte for byte the fork's `fxnvratio.h` at
  `30e2152` (md5 `a8a4c805ae22b3970b368e1b96d59889`; at `5f1b383` it was `b0d08834...`).
- It checks against three references:
  - the design's host model `tools/nvspec_model.py` (its numbers exported once: `logs/model/`);
  - `tests/native/nvref.h`, running DOOM 3's P4 program;
  - the r04 integer datapath.
- Every test asserts both the new value and the old one.

The cull test runs 800 random draws, 100 per scenario. Each draw has 33-500 vertices, with H 0.5 to
2 long and the index list shuffled:

| scenario (100 draws each) | culled | of the rest, an old rule culls | of those, `nvref` lights |
|---|---|---|---|
| plain | 79 | 0 | 0 |
| the far H at an index the 32 samples miss | 0 | 91 (the sampled alpha) | 91 |
| a small mip level's entry that the base level does not use | 0 | 100 (beta_max from the base level) | 100 |
| a real normal at index 255 | 0 | 100 (255 skipped by number) | 100 |
| a zero or NaN H | 0 | 85 (the H left out) | 85 (the H is undefined) |
| an entry longer than 1 | 0 | 100 (tilt alone) | 100 |
| `_flat` | 100 | 0 | 0 |
| the far H at the cull's edge | 50 | 50 | 50 |

Across the culled draws there were 53,369 `nvref` checks, and none was lit. A far H 0.3 degrees
inside the cull's edge is culled 50 times out of 50, so the rule does not over-refuse either. Since
the review, each of those checks also reads the H through the 32x32 cube.

**Through DOOM 3's cube** (`the_cull_against_doom3s_cube`, the review's finding 2): 2,840 H in the
last half texel of the 32x32 faces' edges (0.02 to 0.49 texel inside, 48 places along each edge of
the five faces above the surface), at 34-88 degrees from z. Each H is paired with a normal in its
azimuth 31.9 to 34.9 degrees short of it, in 0.25-degree steps, and with that normal's neighbouring
texels. 78,278 of the pairs have a cube read that comes near f's cut-off.
- At the 2-degree margin none of them is culled, so no culled pair is lit under either encoding
  (texels rounded, or truncated).
- With a 1-degree margin the cull would take 530 lit pairs through the rounded cube, 0 through the
  truncated one, and 0 under the old continuous model, which is why that model could not see it.
- The same test was run against copies of the pin with other margins (`logs/tests/probes/
  margin_sweep.txt`). A 1.0-degree margin culls 606 pairs, 530 of them lit (rounded cube). 1.2 and
  1.25 cull 102, 82 of them lit. 1.3, 1.35, 1.4 and 1.5 cull none, so in this sweep the edge lies
  between 1.25 and 1.3 degrees.

End to end, through the recorded program and the doubling blend, over 9 destination alphas (0, 1,
31, 64, 127, 128, 200, 254, 255):

- **Ratio:** 11,200 pixels over 14 angles, 3,453 of them lit. One angle is beyond 75 degrees in
  float, so it takes the effective lobe.
  - E1 is against Appendix C's model of the same mode in the same datapath: 0 LSB at source and
    destination.
  - E2 is against Appendix C's literal output: -2..+2 at x2 and -3..+2 at x4, inside the derived
    bound (below).
  - The mean error against exact F is 4.75 LSB. The old values were 40.78 for S4's flat lobe and
    39.62 for S1's zero.
- **Effective, all four classes** (since the review): 10,800 pixels, 2,700 a class. H0 takes 9
  directions from 0 to 89 degrees, each spread by 3 to 15 degrees. 2,427 pixels are off by 1.
  - E1 is against the oracle's curve tabled at the same 256x256 and R_c: 1 LSB at the source and 2
    LSB at the destination (Deviation 6). E2 is 2, inside its bound of 2.
  - The mean error against the class's E is 0.53 LSB, and the mean E is 54.1 LSB. By class: 0.25,
    0.21, 0.62 and 1.04 LSB. The old value, S4's flat lobe on the same pixels, is 62.73.
  - Inside 5 degrees of the axis, by class: 0.46, 0.25, 0.74 and 0.47 LSB. The old 64x64 tables over
    tan 80 give 11.08, 5.48, 2.43 and 0.31 there.
  - **Class 3's 1.04 comes from beyond 80 degrees.** Its 659 pixels there read the outer ring, 0,
    where the class's E is still 2.0 to 5.5 LSB; their mean error is 3.17 LSB, and the other 2,041
    pixels' is 0.36. Class 2 has the same edge at a smaller E (0.87 beyond 80, 0.54 inside). The cap
    at tan 80 is the lobes' rule, and the pre-review tables had the same edge (see Unproven). This
    split, and E at the half-widths, come from two probes kept in `logs/tests/probes/`
    (`split.txt`, `edge.txt`).
  - **The pre-review "0.34 LSB" was class 1 alone**, 4,800 pixels against a table of the same
    64x64 size, so it could not show the blur at classes 0 and 1. The sentence it stood in is
    replaced by the figures above.
- **Classes** against the oracle:
  - E(0) is 0.833149 / 0.494977 / 0.282051 / 0.174774 (oracle 0.832694 / 0.495994 / 0.285330 /
    0.174339).
  - The curves are within 0.30, 0.26, 0.84 and 0.21 LSB. 255 E stays at 0.5 or more out to 49,
    70.5, 89.5 and 90 degrees, so the half-widths are 52, 73.5, 80 and 80.
  - The 256x256 tables are within 1 LSB per texel of the oracle's curve tabled the same way: 10,300,
    1,396, 2,360 and 2,764 of the 65,536 texels differ. At 64x64 it was 48, 28, 156 and 172 of
    4,096.
- **The tables at their peaks** (`the_class_tables_resolve_their_peaks`), read as TMU0 reads them,
  against 255 E(theta) at 0-80 degrees in 0.25-degree steps and 32 azimuths:

  | class (E(0)) | max error, 0-15 deg | where E > 0.1 | mean, 0-20 deg | old 64x64 over tan 80 |
  |---|---|---|---|---|
  | 0 (212.5 LSB) | 0.47 | 0.49 | -0.04 | 13.45 / 13.45 / -6.99 |
  | 1 (126.2) | 0.53 | 0.53 | -0.08 | 6.22 / 6.22 / -3.20 |
  | 2 (71.9) | 0.41 | 0.52 | -0.07 | 1.92 / 1.92 / -0.93 |
  | 3 (44.6) | 0.48 | 0.48 | +0.02 | 0.60 / 0.60 / -0.33 |

### Python (`logs/tests/python.txt`)

- **`tests/python/test_icd_nv10_source.py`, the S5 section** (10 `test_s5_*` tests). They check:
  - the commits and their file sets;
  - that the pin equals the fork's header, and that the new code is ours;
  - that the ratio state exists only in the ratio mode;
  - that every new reference is where it is pinned;
  - that the ratio line's format is what both checkers read;
  - the DLL: its tag, no SSE2, its imports and exports;
  - the Wine verdicts and the live run's verdicts;
  - this folder against `MD5SUMS`.

  Each test skips loudly when what it reads is absent. The review rewrote them for its commit and
  DLL. They now pin the third commit's parent and files and its two-line `fxnvsetup.h` change, the
  pin at `30e2152` (40 functions: the three per-class ones in, `fxnvr_R_eff` and `fxnvr_k_eff`
  out), and the DLL `f4cc1a6b`. They hold Wine run 14's verdict with run 12's table sums as the old
  value, and run 15's FAIL lines for `828d3c0a`. They hold live run 7, with run 1's decisions as the
  old value.
- **`tests/python/test_nv10s5_trace.py`** (new, 34 tests). These cover:
  - the trace checker's ratio-mode acts (`test_s5acts_*`);
  - the partner skip (`test_s5skip_*`) and its state machine (`test_sm_*`);
  - the ratio line's identities (`test_s5ratio_*`);
  - the reducer;
  - the live fixture (S5's checker passes it, S4's fails it);
  - S4's flat fixture, with S4's verdicts.
- **The run on the review's tree, with `test_nv10_trace.py` beside them:** 372 tests; 354 passed,
  16 skipped, 2 failed. (At `5f1b383`: 354 passed, 17 skipped, 1 failed;
  `logs/tests/python_5f1b383.txt`.)
  - S5's own tests: 34/34 in the trace file. In the S5 section 7 passed, 2 skipped and 1 failed.
  - The two DLL tests skip their old-value halves, because no checkout holds the reference DLLs
    (they are never committed). With the scratch copies given (`logs/tests/run_dlltests.py`), both
    PASS.
  - The `MD5SUMS` test failed, as it must: when `logs/tests/python.txt` was written, the folder
    still held the pre-review `MD5SUMS`, which names no `f4cc1a6b`. It was run again once the new
    `MD5SUMS` existed, and passed; that run's result is at the end of `logs/tests/python.txt`.
  - **The other failure is not S5's** (see "Other code").
- **Native neighbours:** all 172 `tests/native/test_*.c`, built and run from the worktree root as
  `run_all.sh` does them, pass.

### Wine: `tools/nv10s5_wine.sh`, run 14 (`logs/wine/`)

Run 14 used the review's DLL `f4cc1a6b`, with every arm. Run 12 ran the same arms on S5's
pre-review DLL `828d3c0a`; its files are kept in `logs/wine/s5_828d3c0a/`. The two runs' verdict
files differ in two lines only: the ICD md5 on each verdict's first line, and `r_farB`'s two
class-table sums (16,940 and 4,468 at 64x64, against 276,732 and 1,403,716 at 256x256). The three
kept `C:\retrogl.log` files differ in their pids alone. Each run was judged by its own build's rule:
run 12 asked for 64x64 tables at tan 80's k, and run 14 asks for each class's 256x256 table at its
own k. The figures below are run 14's, and run 12's were the same.

**S3's and S4's arms, judged by their own checkers.** These checkers now read the build tag from
`NV10_ICD_TAG`, and their defaults are unchanged.
- `s3_results.txt` PASS, with 24 "same" lines. The reference arms (`r1`, `r3`, `pr` and their DOT3
  twins) are 0.1.105's DLL.
  - S1's probe, unset (`u1`, `u1d`): the extension string (1,432 bytes), its 8 steps and the dumps
    (5,788 and 5,411 lines) are 0.1.105's, byte for byte.
  - S3's 12 ARB cases, unset (`u3`, `u3d`) and flat (`f3`, `f3d`): the 4,180-line dump is 0.1.105's
    byte for byte. The extension string is too when unset; when flat it is 0.1.105's plus
    `GL_NV_register_combiners` alone.
  - The d3pal probe's 14 steps, unset and flat (`pu`, `pf`, `pud`, `pfd`), are 0.1.105's.
  - In every arm above, `C:\retrogl.log` (62 or 64 lines) is 0.1.105's once the nv10 lines, the
    RETROGL_NV10 caps markers, pids and handles are taken out.
  - The flat mode's ARB cases (`s3v`, `s3d`) record as the unset run's do, and TNL reuse (`s3vr`,
    `s3dr`) records as the flat mode does.
- `s4_results.txt` PASS at `NV10_STAGE=s5`, with 15 "same" lines.
  - S4's 15 ARB cases, unset (`u4`, `u4d`) and flat (`f4`, `f4d`): the 10,631-line dump is 0.1.105's
    byte for byte. Unset, `C:\retrogl.log` (62 lines) is 0.1.105's byte for byte once pids and
    handles are out, apart from the one `nv10: mode 0 ... (0.1.105)` line and the six caps markers.
    Flat, it is 0.1.105's once the nv10 lines and caps markers are out too.
  - `RETROGL_NV10=1` matches the flat mode byte for byte: the probe's output, the 61,909-line dump
    and the log. Fold and nospec match the flat mode in every case before S4's, and TNL reuse matches
    it in the probe's output and the dump.
  - Its `s4rat` arm (S4's cases in the ratio mode) is judged by S5's checker at this stage.

**S5's arms** (`s5_results.txt` PASS):
- `u5` = `ou5`: unset, this DLL against S4's. They match on the probe's output (bar its ICD line),
  the 8,355-line dump (every draw, vertex, palette and level) and `C:\retrogl.log`, byte for byte
  with pids, handles and the screen size masked. `f5` = `of5` matches the same way in the flat mode
  (62,172 lines).
- `r5`, `r5d` (DOT3 draw) and `r5r` (TNL reuse, VBOs) cover all 30 cases:
  - culled: `r_flat78`, `r_cull`, `r_cull2`, `r_resp0`, `r_sub0`;
  - skipped: `k_p5`, `k_p5b`;
  - drawn: `k_p5o`, `k_p5a`, `k_p5c`;
  - decided again and drawn: `r_resp1`, `r_sub1`;
  - every other P4 drawn as the rule decides: ratio 8, effective 11, `_flat` 1.

  For each draw, the harness checks the game's blend and mask, the combines over every input pair,
  the layout, TMU0's table byte for byte, the G table, TMU1's map and every vertex's coordinates.
  End to end over 9 destination alphas, the recorded pipeline equals the rule's integer model at
  6,190 vertices. Not judged: 1,368 vertices on a TMU1 texel edge, 1 with q <= 0, and 1 with a NaN
  H.
- Against `nvref`'s exact P4 at the lit vertices (F > 0.02, destination 255; reported, not bounded),
  as mean / max LSB, with the old value (the flat mode's lobe) in brackets. `r_keep`, `r_garb` and
  `k_aw` share `r_l0`'s geometry and give its numbers.
  - `r_l0`: 4.46 / 34.9 (36.14 / 203.5)
  - `r_l1`: 13.46 / 31.5 (46.21 / 113.5)
  - `r_l2`: 2.34 / 28.7 (229.84 / 255)
  - `r_l3`: 3.09 / 34.9 (227.77 / 255)
  - `r_x4`: 2.99 / 37.6 (212.53 / 255)
- The old rules are named, case by case:
  - `r_mip` (a normal tilted 70 degrees toward H in its small mip levels alone) is culled by a
    beta_max over the base level alone. `r_far` (that normal at index 255) is culled by a beta_max
    over entries 0-254. Both of those beta_max values are 9.91 degrees, and `nvref` lights each draw
    at 252 of 2,268 pairs.
  - `r_nan` and `r_zero`: a bad H left out of the spread pass culls them.
  - `r_garb`: the slot mean.
- `r_band`: its farthest referenced H is 35.71 degrees from H0, past the cull's t of 34.70 but inside
  36.70. It is drawn (incoherent) and not culled, while `nvref` gives F = 0 at all 2,016 pairs. The
  margin refuses that cull.
- `o5`: S4's DLL in the ratio mode draws all 30 cases, every P4 by S1's rule (the old value).
- The ratio line:
  - x2 by lobe 4/1/1/1, x4 1;
  - effective 8/2/1/0 (incoherent 4, beyond 75 5, unpaletted 2, one TMU 0);
  - `_flat` 1;
  - culled calls 5, runs 5, P5 skipped 2, equal to the cull counts 7 and 7; skips ended 5;
  - bad H 2; G sent 7, kept 1; class tables 3; wrong TMUs 0; not P_8 0.

The verdict was written by the final checker from the run's own files (`logs/wine/commands.txt`).
The probe and the checkers did not change in the review. `tools/nv10s5_eval.c` changed in two lines
(304-305): it passes the class to the table builder and prints the class's own k. It is built
against the pin, so its rule is the review's, and the checker compares what TMU0 reads with the
side, k and bytes that the eval prints.

**Run 15**, the review's old value: S5's pre-review DLL `828d3c0a`, on S5's arms, judged by the same
checker. FAIL, with 33 FAIL lines: the 11 effective draws in each of `r5`, `r5d` and `r5r`. Each
reads "TMU0 reads a 64x64 format 2 table (...), not the rule's 256x256". All of them but `r_farB`,
whose class 2 keeps tan 80, also have their coordinates at the old k. Its ratio, `_flat` and culled
cases, its unset and flat arms and its ratio line pass as before
(`logs/wine/s5_results_old_dll_828d3c0a.txt`, `run15_old_dll_828d3c0a.log`).

**Run 13**, the first build `0ea633ca` on S5's arms: FAIL, as described above. That verdict was
written with the pre-review eval; under the review's eval it would fail at the class tables too, as
run 15 shows for `828d3c0a`.

### DOOM 3 1.3.1 demo1, live (`logs/d3/`)

`tools/nv10s5_d3wine.sh` runs a copy of S0e's harness with exactly four changes
(`logs/d3/commands.txt`). The run used Wine in Docker, the recording fake Glide, `r_renderer nv10`,
and 2,300 frames followed by `vid_restart`, with the trace capped at 1,000 MB. Every run exited rc 0
after about 155 s.

| run | DLL | mode | draws under combiners (whole run) | S5's checker | S4's checker | Wine fps |
|---|---|---|---|---|---|---|
| 1 | S5 `828d3c0a` | ratio | 4,330,654 | PASS | FAIL (kinds x64,397, totals) | 17.0 |
| 2 | S5 | flat | 4,330,267 | PASS | PASS | 17.2 |
| 3 | S4 `26623b36` | flat | 4,330,553 | PASS | PASS | 17.3 |
| 4 | S4 | ratio | 4,332,388 | FAIL (kinds x62,321, s5ratio) | PASS | 17.4 |
| 5 | S5 | ratio | 4,329,492 | PASS | FAIL (kinds x64,392, totals) | 17.0 |
| 6 | S4 | ratio | 4,331,680 | FAIL (kinds x62,323, s5ratio) | PASS | 17.4 |
| **7** | **review `f4cc1a6b`** | **ratio** | **4,330,799** | **PASS** | FAIL (kinds x64,414, totals) | 17.1 |
| 8 | review | flat | 4,331,744 | PASS | PASS | 17.2 |

Runs 1-6 were made before the review; runs 7 and 8 after it, with the same harness and checkers
and a fresh copy of the game (`logs/d3/d3batch3.sh`).

- **Run 7 is the run.** Unknown, soft, to software and unclassified are all 0. Every check passes:
  format, errors, programs, replay, kinds, state, lists, p2colour, blendlight, foglight, lightlike,
  totals, s5acts, s5skip and s5ratio.
- **Per draw, in the capped trace** (319,985 draws under combiners):
  - 62,325 spec draws: 60,236 drawn by the ratio mode's P4 and 2,089 culled;
  - 127,219 colour draws: 125,130 drawn and 2,089 culled.

  Every culled colour draw was judged as the whole call armed by its culled P4, and every skip ended
  at an alpha writer.
- **The whole run** (the totals line):
  - P4 (spec) draws 799,749, of which 773,266 were drawn (the p4 line) and 26,483 culled;
  - P4 render starts 759,472 (the ratio line): the ratio, the effective lobe and `_flat`.
- **Run 7's ratio line** (run 1's in brackets):
  - the ratio, x2 by lobe 3,721 / 3,273 / 5,797 / 6,230 (3,721 / 3,255 / 5,795 / 6,243), and x4
    20,044 (20,046);
  - the effective lobe by class 337,025 / 323,826 / 47,148 / 9,855 (337,006 / 323,855 / 47,122 /
    9,872); incoherent 701,853, beyond 75 16,001, unpaletted 0, one TMU 0;
  - `_flat` 2,553; zero corner 0; no table 0;
  - culled calls 26,483 (26,481), culled runs 26,483 and P5 runs skipped 26,565, for 53,048 in all;
    the two cull counts are 53,048 and 53,048; skips ended 26,483;
  - decisions from the call 799,684 (799,656), with indices 93,187,200 and vertices 30,920,553; bad
    H 202; spanning too much 0; from the texture 0; later runs of a decided call 0;
  - G tables sent 39,065 (39,060), kept 0; class tables 4; texture scans 212; wrong TMUs 0; not P_8
    0; setups outside a draw 0.
- **What the review changed, live.** The class tables' texels and the effective draws' k changed,
  and no decision did. Run 7's decisions are run 1's within the run-to-run variance. The Wine arms
  judge the tables and coordinates themselves (runs 14 and 15).
- **Run 5 repeats run 1:** culled calls 26,472, P5 skipped 26,554. Whole-run counts move by about
  1,000 draws between identical runs. So no test asserts a whole-run count, only the identities
  within a run and the per-draw facts. `test_s5_the_live_run_passes_s5s_trace_check_and_fails_s4s`
  holds run 7's decisions within max(50, x/1000) of run 1's.
- **The old values.**
  - S4's checker fails the ratio runs on kinds (`act=p4` and `act=cull` in the ratio mode) and on
    its totals sum, which does not know about culled runs.
  - S5's checker fails S4's DLL in the ratio mode: on kinds, because P4 is drawn by S1's rule, and
    on s5ratio, because there is no ratio line.
  - The flat runs pass both checkers.
- **Which checker made which verdict.** Runs 1, 6, 7 and 8 were checked by the final
  `nv10s5_trace_check.py`. Runs 2-5 were checked by earlier versions of it, which differ only in
  wording and in a rule that cannot fire in their mode (`logs/d3/commands.txt`). S4's checker never
  changed.
- **The fixture.** `tools/fixtures/nv10_live_demo1_s5.trace` (319,197 bytes) is run 1's trace,
  reduced by `tools/nv10s5_trace_reduce.py`. Like the full trace, it passes S5's checker and fails
  S4's, and `tests/python/test_nv10s5_trace.py` checks it. The review kept it. The trace checkers
  judge each draw's kind, act and GL state, and the review changed none of those: run 7's trace
  passes the same checks. The reducer, the checkers and the trace tests are unchanged too. Every
  full trace was deleted after its checks; `logs/d3/traces.txt` keeps their sizes and md5s. Run 7's
  was key-scanned first (see "Keys").
- **Frame rates.** The Wine figures come from a software stack over a recording fake Glide on the dev
  host. They say nothing about `.124`.

## Mutation (`logs/mutation/`, each script beside its log)

Every new test is killed by at least one mutant. The review re-ran the native and Python sets and
added DLL mutants for what it changed. The trace set did not need a re-run: the reducer, the
checkers and their tests did not change.

- **`native_mutants_s5.py`**, against `test_icd_nv10_ratio.c` with mutants of the pin: **56/56**
  killed, and all 24 tests are killed (`native_mutants_s5.txt`). N0, the unmutated pin, passes. At
  `5f1b383` it was 48/48 over 22 tests (`native_mutants_s5_5f1b383.txt`). An earlier run, whose log
  was not kept, left N39 (H0 as the plain sum of the samples) and N40 (the coherence test without
  H's length) alive, because H0 and the spread pass were tested with unit H only. Long-H cases were
  added, and N48 was written.
  - The review's eight: N49, the class tables at 64x64 (the design's size) over the per-class
    half-widths; N50, at 128x128; N51, a 1-degree margin (the reviewer's Mb2); N52, 1.25 degrees;
    N53, one of the octant's eight mirror writes left out; N54, class 1 back at tan 80; N55, class
    0 cut at 45 degrees, where its E is still lit; N56, the widest half-width tan 75.
  - N51 and N52 are killed by `the_cull_against_doom3s_cube` as well as by the pins (finding 2).
    N49 and N50 are killed by `the_class_tables_resolve_their_peaks` and `end_to_end_effective`.
  - A 1.3-degree margin was not run as a mutant. No behavioural test here could see it, because the
    sweep culls nothing at 1.3, so only the pins hold the margin at 2.
- **`dll_mutants_s5.py`**, against the Wine harness with mutated DLLs built from `5f1b383`: 10/11
  killed. D0, the unmutated rebuild, passes.
  - The first run killed 8 of 11 (`dll_mutants_s5_first_run.txt`). D7 (every paletted map in class
    0), D9 and D11 (no cull margin) survived. `r_farB` and `r_band` were added, and they kill D7 and
    D11.
  - **D9 (G sent to TMU0) survives, and is equivalent.** The ICD routes `grTexDownloadTableExt`
    through `fake_grTexDownloadTableExt`, which drops the TMU unless `MESA_FX_POINTCAST` is set, and
    nothing sets it. The recorder has no Ext entry either. So which TMU holds G is invisible to
    every test here (see Unproven).
  - **The review's three, built from `30e2152`, are all killed** (`dll_mutants_s5_review.txt`), and
    its D0 control, which is the shipped DLL once time stamps and checksum are masked, passes:
    - D12, the effective draw's k back at tan 80 for every class: 30 FAIL lines (coordinates);
    - D13, every class table built over tan 80 with the class's own k: 30 FAIL lines (tables);
    - D14, the class tables at 64x64: 33 FAIL lines.
  - D1-D11 were not rebuilt on `30e2152`: none of the code they mutate changed in the review, and
    D12-D14 cover what did.
- **`trace_mutants_s5.py`**, against `test_nv10s5_trace.py` with mutants of the trace checker and the
  reducer: 40/40 killed, and all 34 tests are killed. T0, the tools as they are, passes. An earlier
  run, whose log was not kept, left T14, T22 and T29 alive. The tests were extended, and T39 and T40
  were added.
- **`py_mutants_s5.py`**, against the 10 S5 source tests: **55/55** killed, and all 10 tests are
  killed (`py_mutants_s5.txt`; at `5f1b383` 43/43, `py_mutants_s5_5f1b383.txt`).
  - Its mutants cover source edits, the git file sets, the pin, the DLL, the Wine and live verdicts,
    the trace and Wine checkers' line formats, and this folder.
  - The review added twelve. The review's code undone: W13 (64x64), W14 (the old k), W15 (every
    class over tan 80), W16 (another file changed). Its git facts: G3, G4. The pin and DLL: P2 (a
    stale pin), B4 (`828d3c0a` in place of `f4cc1a6b`). Its verdicts: L8, V11-V13.
  - B4 is killed only by the Wine and live tests. The DLL content tests cannot tell two S5 builds
    apart, because both carry S5's tag and no SSE2.
  - The two controls survive as they must: B0, a rebuilt DLL, and M0, a whole folder.

## CPU cost: an ESTIMATE from the code, against section 6.2

**Nothing here was measured on `.124`.** These figures are [I]: inferred from the loops in the
source and in the compiled DLL, with approximate K7 cycle costs at 2.0 GHz.
- Double-precision work runs on the x87 under `-march=pentium3 -mfpmath=sse`, and `FSQRT` and
  `FDIV` are not pipelined there.
- The counts are run 1's; run 7's (799,684 decisions, 39,065 G tables) give the same figures.
  demo1 is 2,148 frames, so 799,656 decided P4 calls is about 372 a frame.
- The average call reads 116.5 indices and 38.7 referenced vertices.
- The review (finding 3) asked for the two largest items, H0's 1/sqrt and the G table's `FLDCW`, to
  be cut. They were left for S6 to measure; "The S5 review" gives the reasons.

**Per P4 call: about 1.8-3.6 µs, or 0.7-1.3 ms a frame.** §6.2's own figures come to under 2 µs a
call at these sizes. §6.3 budgets 0.6-1.4 ms a frame for the matcher and the spread pass together,
and the matcher's share of that (0.2-0.6 ms, §6.2) is S2's and already paid. So the decision costs
more than the design's share for it, mainly because of H0's double-precision square roots.
- **Index range and mask** (2 passes over the index list, plus a `memset` of the span): about 3-6 ns
  an index for both passes, so 0.35-0.7 µs a call. §6.2 gives "1-2 ns per index" for the mask.
- **H0** (up to 32 samples; each is an index read, the H check and a double-precision 1/sqrt on the
  x87): about 70-110 cycles a sample, so 1.1-1.8 µs a call. §6.2 gives "under 1 µs".
- **The spread pass** walks the span's mask. Each referenced vertex is about 50 compiled
  instructions: the H check, two dot products and two squared compares, in SSE single precision.
  That is 10-18 ns a vertex, so up to 0.4-0.7 µs a call. §6.2 gives "about 7 ns", and 1 µs at 60
  vertices. When no cull is possible, the pass stops at the first H beyond 10 degrees, so an
  incoherent call often reads fewer vertices. This estimate counts them all.
- **The decision** (an `acos`, the pick, the cull's cos^2): 0.15-0.4 µs.

**Per G table sent: about 12-17 µs, or 0.22-0.31 ms a frame.**
- The compiled loop is about 50-60 x87 instructions an entry. The double-to-int conversion switches
  the rounding mode twice per entry (`FLDCW`), so it is about 60-100 cycles an entry: 8-13 µs for 256
  entries.
- On top of that come a 1 KB copy and the download, which §6.1 puts at about 4 µs.
- Run 1 had 39,060 sends (run 7: 39,065), about 18 a frame. §6.3 assumed about 5 µs on every P4,
  which is 2 ms a frame; in practice only the 5.1 % that take the ratio send one.

**Costs that are not per frame:**
- The effective lobe adds nothing over S4's flat mode: the same setup and coordinates (with its
  class's k), a resident class table and no palette.
- A class curve takes at most 181 x 141 x 64 = 1.63 M evaluations of f: up to 15-35 ms, once per
  process for each class. The run used 4 classes, so this is up to about 0.14 s in all. It falls at
  the first draw that uses each class, so on `.124` it may show as a one-off hitch.
- **A class table (the review's 256x256)**, once per process per class: 8,256 texels computed. In
  the compiled loop each texel is about 95 instructions: two `FSQRT`, an `FDIV`, an `FPATAN`, two
  double-to-int conversions with an `FLDCW` pair each, and the eight mirror stores. That is about
  250-400 cycles a texel and 2-3.3 M cycles a class, so **about 1.0-1.7 ms a class [I]**. The
  pre-review 64x64 tables computed 3,844 texels, about half that. The table is built at the same
  first draw as the curve. Each context then copies its 64 KB into a hidden texture.
- **Memory:** the four tables' bytes are 256 KB of static data in the DLL (its BSS; the file did not
  grow). Each context's four hidden textures hold up to 256 KB more. On the board each resident
  class takes 64 KB of TMU0, 256 KB for the four, where the pre-review build took 16 KB. Run 7
  made the same 4 class tables and the same 5 TMU0 lobe downloads as run 1, so no new eviction
  showed under Wine. The board's memory is unmeasured.
- A texture scan (every level's indices, the base level's histogram, beta_max) runs at a map's first
  use after each image specification: 212 scans in the whole run.

**Saved by the cull: at most 0.43-0.74 ms a frame.**
- Run 1 did not draw 26,481 P4s, and skipped 26,563 P5 runs (run 7: 26,483 and 26,565).
- At §6.2's own costs (P4 20-35 µs, P5 15-25 µs), that is 0.9-1.6 s over the demo.
- A culled run ends before T&L (`fxtris.c`), so most of a pass is saved. The GL call and the array
  setup are not.
- §6.4 guessed "perhaps 10-30 %"; the measured rate is 3.3 % of P4 calls.

**Net against S4's flat mode: about +0.15 to +1.2 ms a frame [I]**, which is 0.2-1.5 % of the 82.6
ms ARB frame at 640x480 (§6.1). The costs are 0.9-1.65 ms (the decision and the G tables), less the
0.43-0.74 ms the cull saves.
- The flat mode's own cost against ARB (§6.3's +15-25 ms for the passes) is unchanged by S5 and
  still unmeasured.
- With the cull firing on 3.3 % of calls rather than 10-30 %, §6.3's "cull fires" row (9.4-10.7 fps)
  does not apply to demo1. Its "no levers" row (9.2-10.2 fps at 640x480) is the nearer one. That row
  is the design's inference too, not a measurement.
- Two levers are not taken (the review's finding 3, deferred to S6):
  - H0's normalisations in single precision with SSE1, and the G table's conversion through SSE1
    `cvttss2si` (no `FLDCW`), would cut the two largest items. Both change bytes that the pinned
    tests check against the oracle. `RSQRTSS` would also make the result depend on the CPU maker,
    and `cvtss2si` on the rounding mode the game leaves set.
  - The chips' side is not estimated: the ratio draws use both TMUs, and the culled draws save fill.

## Deviations from the design

1. **The TMUs.** Section 3.5 puts the lobe on TMU1 and G on TMU0. The two-texture Napalm setup puts
   unit 0's texture (the bump map, which carries G) on TMU1, and unit 1's (here the lobe) on TMU0,
   as S3's A program has it. So G is upstream and the lobe downstream. The product and its shift
   are the same. The effective lobe and `_flat`'s lobe are on TMU0 alone (S4's path).
2. **The classes.** The design builds each class from the shared palette, weighted by a tilt law.
   Here each class is the law itself: E(theta) is the azimuth mean of f(N.H) over a Rayleigh tilt law
   (medians 10, 20, 30 and 40 degrees, capped at 70 as in the design's model), by quadrature with
   0.5-degree tilt bins and 64 azimuths.
   - An azimuth mean depends on a normal's tilt alone, so the palette's azimuths drop out, and the
     law is the limit of a dense palette. No palette is read, so a map with its own palette gets the
     same classes.
   - Each class's table is 256x256 over its own half-width (Deviation 11).
   - A map takes the class whose E(0) is nearest its own, as the design says.
3. **beta_max by length.** Section 6.4 (3) says beta_max covers every mip level's indices "without
   the null entry 255". Here an entry is left out when its LENGTH means it can light no H, not
   because of its number. DOOM 3's null normal, (128, 128, 128), is 0.0068 long.
   - So a map that stores a real normal at index 255 is not culled wrongly: the S5 row's "maps that
     use index 255".
   - An entry longer than 1 counts, with its tilt widened by the extra angle it lights at.
   - Both changes can only refuse a cull.
4. **The x4 edge is 50.38 degrees.** The pick decides by f_c(z.H0) >= 1/2, so the edge is where the
   75-degree lobe's f_c is 1/2: 50.3756 degrees. The design's "50.4" is that value rounded. At 50.4
   the pick is x4, and at 50 it is x2.
5. **The partner skip's key** is the call's vertex pointer, vertex stride, index pointer, index type
   and count. This is stricter than the design's "the same vertex and index pointers": a COLOR draw
   of another count is drawn (`k_p5o`).
6. **The effective lobe's destination is within 2 LSB, not 1.** The S5 row asks for 1 LSB per pixel
   end to end. The source is within 1 LSB. The game's blend computes dst.a' = 2 src dst / 255, so a
   one-LSB step of the source can move the destination by up to 2. The ratio meets the row exactly
   (0 and 0).
7. **E2's bound is derived, not 1 LSB** (below). Appendix C's literal model truncates after the
   shift, with the table's read unrounded. The board rounds the read and multiplies in 8 bits before
   the shift. E1 compares like with like, and it is the S5 row's check.
8. **The log lines.** Three lines keep S4's text: the mode line, the totals line ("S4: ... P4 in the
   other modes, by S1's rule") and the p4 line ("the flat mode's true lobe"). This keeps the unset
   and flat logs byte for byte S4's, and S4's checker still parses them. In the ratio mode those
   words are stale. The `nv10 ratio:` line says what the ratio mode did.
9. **Runs with no readable call** take their texture's mapping and are never culled. The design
   decides per call and does not say what a run without one gets. This choice can only refuse a
   cull. DOOM 3's demo1 had none (`from the texture 0`).
10. **Per-map tables were not measured** (the review's finding 4). Section 3.5 says "S5 measures
    whether per-map tables are worth their cost", and S5 did not. It used the four class tables only,
    which the design names as the first version.
    - What S5 can say: in demo1, classes 0 and 1 serve 337,025 and 323,826 of the 717,854 effective
      render starts (92 %), classes 2 and 3 serve 47,148 and 9,855, and no map is unpaletted.
    - A map's own table would cost about 1 M evaluations of f at its first incoherent P4 (section
      3.5's estimate). It would take 4 KB at the design's 64x64, or 64 KB at 256x256, the size the
      classes turned out to need (finding 1).
    - Whether it is worth that needs DOOM 3's per-map index histograms set against pictures. The ICD
      computes each map's histogram, but nothing logs it. That is S6's to judge, on `.124`.
11. **The class tables are 256x256 over a per-class half-width** (the review's finding 1). Section
    3.5 sizes a map's table at 64x64, and S5's pre-review build made the class tables that size, over
    [-tan 80, tan 80]^2.
    - At that size a texel is 10 degrees wide at the axis, and the read at a class's peak averages
      texels 7 degrees off it: 13.45 LSB low for the 10-degree class.
    - Here each class takes the lobes' half-width rule R_c = tan(min(theta_c + 3, 80)), with theta_c
      the last angle where its 255 E is 0.5 or more: tan 52, tan 73.5, tan 80 and tan 80. Every class
      then reads within 0.53 LSB of its curve where E > 0.1, inside section 3.5's 0.7.
    - Appendix C's oracle, `tools/nvspec_model.py`, still builds 64x64 tables and was not changed; the
      test tables the oracle's curve at the ICD's size instead. Its "effective lobe" rows are the
      design's model, not this table.
    - The tables cost 256 KB of TMU0 in all, against 16 KB at 64x64.

### E2's bound

Our datapath gives src = s floor(A), with A = e (T + 1) / 256. Here e is the G byte as read, T =
round(Tf) is the table read rounded, and s is the shift (2 or 4). Appendix C's literal output is
q = floor(s B), with B = e Tf / 255. With the same e and table, T = Tf + d and |d| <= 1/2:

    A - B = e ((d + 1) / 256 - Tf / (255 x 256)),   and Tf / (255 x 256) is in [0, 1/256]
    so A - B is in e [d / 256, (d + 1) / 256], which for e <= 255 is in [-0.498, 1.494].
    s floor(A) is in (sA - s, sA], floor(sB) in (sB - 1, sB], so
    src - q is in (s (A - B) - s, s (A - B) + 1).

At s = 2 that interval is (-2.996, 3.988), so the difference is -2..+3. At s = 4 it is (-5.99,
6.98), so -5..+6.
- Both values are clamped at 255 afterwards. A monotone clamp that moves neither value past the
  other keeps the difference inside the same interval.
- The measured -2..+2 (x2) and -3..+2 (x4) sit inside.
- The derivation assumes the same G byte and the same table. The test also compares our table and
  our encoding with the oracle's, and E1 bounds those differences.

## Other code: what S5 found but did not change

- **S0e's harness test has failed since the library's DOOM 3 became 1.3.1.**
  - `tests/python/test_nv10_trace.py::test_harness_copy_makes_the_tree_a_run_accepts` asserts that
    the staged `Games-Library/Doom3/DOOM3.exe` is retail 1.3 (md5 `7cd77c22...`).
  - The tree was replaced by 1.3.1 on 2026-12-23 between 21:14 and 21:26, after S4's runs:
    `DOOM3.exe` is now `aeb70394...`, with a new `gamex86.dll`, `game01-03.pk4` and `pak008.pk4`, and
    `version.inf` ExtVersion 1.3.1.
  - The test fails the same way in any checkout that can read the share. S5 changed neither it nor
    `tools/nv10s0e_d3wine.sh`, whose copy step refuses 1.3.1 by md5.
  - `tools/nv10s5_d3wine.sh` runs a generated copy that accepts 1.3.1.
  - Whether S0e's harness should accept 1.3.1, and whether S6 measures 1.3 or 1.3.1, is the
    coordinator's call.
- **The ARB path's `fxd3_mean_dir` samples slots, not indices** (the S5 row's old value). DOOM 3
  leaves stack garbage in slots that no index names, so the ARB DOT3 path's mean light vector can be
  moved by it: in `r_garb`, the slot mean puts H0 at 47.73 degrees from z, against 17.99 over the
  index list. It is not changed, because the unset path must stay 0.1.105.
- **The palette TMU is invisible** (D9 above). Unless `MESA_FX_POINTCAST` is set, the ICD's
  `fake_grTexDownloadTableExt` drops the TMU and calls `grTexDownloadTable`, and the recorder has no
  `grTexDownloadTableExt` entry. By the code (not seen on silicon), a G table that Glide broadcasts
  also lands in TMU0's palette. The lobe there (ALPHA_8) does not read it, and the shared record then
  holds G's key, so a later paletted texture sends its own palette again.

## Unproven

- **The silicon.** Nothing ran on it. The picture is an integer model until S6.
- **The 6666 table on the VSA-100.** These are modelled (r04 section 4.1), not seen: the read-back
  `(v6 << 2) | (v6 >> 4)`, the x4 shift on the downstream combine, and G on TMU1 with the lobe on
  TMU0. The broadcast of G to both TMUs (D9) is untested anywhere.
- **The quality of demo1 in the ratio mode.**
  - In demo1, 94.5 % of the P4 render starts take the effective lobe. 92.4 % of all of them do so
    because H spreads more than 10 degrees across the call. So the ratio's accuracy reaches about
    5 % of the P4 draws.
  - Whether a wider coherence angle, or splitting incoherent draws (§6.4's quality lever), is worth
    it is for S6 to judge from pictures.
  - The effective lobe's error against its class's E (0.53 LSB, all four classes) is not its error
    against a real bump map's exact F. A map whose tilts do not follow its class's Rayleigh law is
    off by more, and nothing here measures how much more.
- **The effective lobe beyond 80 degrees.** The class tables stop at tan 80, the lobes' cap. Class
  3's E is still 2.0 to 5.5 LSB there and class 2's 0.5 to 1.8 (`logs/tests/probes/edge.txt`), and
  both read 0. So a grazing H loses its last few LSB of specular. The pre-review 64x64 tables had
  the same edge. A wider table for those two classes would cost resolution at the peak. Whether the
  grazing loss shows is for S6's pictures.
- **DOOM 3 1.3 against 1.3.1.** The live runs used 1.3.1. The cull decision depends only on the
  game's own H arrays, index lists and bump maps, so the 3.3 % should carry over to `.124` on 1.3.1.
  1.3 is no longer on the share and was not run.
- **Two small counts are not traced**, and both look like calls that Mesa drew in more than one
  pipeline run:
  - 65 drawn P4 runs have no decision of their own: 773,266 drawn + 26,483 culled = 799,749 P4 runs,
    against 799,684 decisions (run 7; run 1 had 773,240 + 26,481 = 799,721 against 799,656, also
    65). They had no texture setup either (setups 773,201 = decisions - culled calls). A later run of
    a call that follows a drawn run with no state change skips the hardware check, so it is drawn
    with the state already set up and counts nothing. This is not new in S5: the flat mode shows the
    same gap on S4's DLL (run 3: 799,700 drawn against 799,638 texture setups, 62) and on S5's
    pre-review DLL (run 2: 66).
  - 82 more P5 runs were skipped than P4s were culled: 26,565 against 26,483 in run 7, and the same
    82 in runs 1 (26,563 against 26,481) and 5 (26,554 against 26,472). A skipped run leaves the
    state flags set, so each later run of a split P5 call is checked and skipped again.

  Both readings fit every identity the checker asserts. In the capped trace, no culled call was cut
  into parts. A consecutive P4 call with exactly the same GL state would also take the previous
  call's decision (its G table, and no cull), but DOOM 3 changes state between interactions, and
  that case is not known to occur.
- **Per-draw coverage of the live run.** The trace was capped. The per-draw checks covered 62,325
  spec and 127,219 colour draws in run 7; the rest is checked only through the ratio and totals
  lines.
- **Several contexts at once.** The hooks now survive a make-current. DOOM 3 made and destroyed nine
  contexts in turn in runs 1 and 7, and every draw under combiners was in the sixth. No run had two
  contexts alive at once. The class tables' bytes are built once per process and shared, and each
  context makes its own textures from them. How that behaves with two contexts alive is untested.
- **The cull's margin** covers the cube's texel by argument (`fxnvr_lit_deg`) and, since the review,
  in a model of DOOM 3's 32x32 cube read at 8 bits. There, a margin of 1.3 degrees or more culls
  none of the sweep's pairs (a larger margin culls a subset of what a smaller one does), and the
  margin is 2. The model assumes the texels hold the exact normalised direction, rounded or
  truncated. What the game's own cube texels hold, and what the board's filtering does between
  them, was not measured.
- **Performance.** Nothing was measured; the cost section is an estimate from the code.

## Rows for tests/README.md (not edited here)

`tests/run_all.sh` needs no change.
- Its native loop compiles and runs every `tests/native/test_*.c` (`gcc -std=c11 -O0 -g -Wall -I
  tests/native -I tests/native/stubs <src> -lm`), so it picks up `test_icd_nv10_ratio.c` by itself.
- pytest collects every `tests/python/test_*.py` (`tests/pytest.ini`: `testpaths = python`), so it
  picks up `test_nv10s5_trace.py` by itself.
- `run_all.sh` itself was not run in this stage. The coordinator runs it before landing.

For the native list, after `test_icd_nv10_spec.c`:

```
    test_icd_nv10_ratio.c  MesaFX ICD 0.1.107-nv10s5 candidate, NV10 stage S5: P4 in the ratio mode
                          (fxnvratio.h or fxnvratio_pin.h) - H0 through the index list (a garbage
                          slot moves the slot mean, not H0), the spread pass over every referenced
                          vertex, the lobe pick (x4 from 50.38 degrees; old: G clipped at 2 at 70),
                          the 6-bit G table (G = 1 is 0x80 / 0x40) against tools/nvspec_model.py,
                          beta_max over every level and by length, the classes against the oracle
                          and their 256x256 tables over a per-class half-width (each class's peak
                          read within 0.53 LSB; old: 64x64 over tan 80, 13.45 LSB low), the F = 0
                          cull never where nvref lights (800 random draws; each old rule culls lit
                          ones) nor through DOOM 3's 32x32 cube (old: a 1-degree margin culls 530
                          lit pairs), end to end within 1 LSB of Appendix C's model of the same mode
                          (effective, all four classes: destination 2), the partner skip
```

For the fix-to-test table:

| fix | where | test |
|---|---|---|
| **voodoo-cleanroom ICD 0.1.107-nv10s5 candidate, NV10 stage S5: P4, DOOM 3's specular pass, in the ratio mode (`RETROGL_NV10=ratio`), decided per GL call from its index list - H0 over the indices (not the slots), the spread pass over every referenced vertex, the F = 0 cull (beta_max over every mip level, by length; the 2-degree margin; never with a bad H or an unpaletted map other than `_flat`) with the P5 partner skip, the ratio (lobes 31.4/45/60/75 at x2, 75 at x4 from 50.38 degrees, a 6-bit G table on TMU1), the effective lobe's four classes, each a 256x256 table over its own half-width (the S5 review); the ratio mode's driver hooks kept across a make-current (fork `retro3dfx-0108-nv10s5` `30e2152` on `5f1b383` on `2dfbe4a` on the S4 review's `6406e7a`; DLL `f4cc1a6b`; DOOM 3 1.3.1 demo1 under Wine: S5's trace checker passes, 26,483 of 799,684 P4 calls culled; 2026-12-24; host, Wine and Docker only, NOT RUN ON SILICON; `vcr-kmd/evidence/perf_1223/icdnv10s5/README.md`)** (clean-room lane) | ICD (`drivers/glide/fxnvratio.h` new, `fxnvsetup.h`, `fxnvdraw.c`, `fxdrv.h`, `fxtris.c`, `fxdd.c`, `fxvb.c`, `fxsetup.c`) and the S5 tools | `native/test_icd_nv10_ratio.c` (24, `fxnvratio_pin.h` = the branch's fxnvratio.h byte for byte; 56/56 mutants) + `python/test_icd_nv10_source.py` (S5 10 `test_s5_*`; 55/55 mutants; skips loudly without the commits, the DLLs or the evidence) + `python/test_nv10s5_trace.py` (34; 40/40 mutants) + `voodoo-cleanroom/tools/nv10s5_wine.sh` + `tools/nv10s5_probe.c` + `tools/nv10s5_check.py` + `tools/nv10s5_eval.c` (S3's and S4's arms and S5's 30 cases, PASS on `f4cc1a6b`; S4's DLL, the first build and S5's pre-review `828d3c0a` fail; DLL mutants 10/11 and the review's 3/3, the survivor a labelled equivalent) + `tools/nv10s5_trace_check.py` + `tools/nv10s5_trace_reduce.py` + `tools/nv10s5_d3wine.sh` + `tools/fixtures/nv10_live_demo1_s5.trace` |

## Files

### This folder

- `opengl32_retail_v0.1.107-nv10s5_f4cc1a6b.dll` (untracked; the review's DLL) and `.gitignore`
  (`*.dll`). S5's pre-review DLL `828d3c0a` is no longer here.
- `README.md` and `MD5SUMS`. `MD5SUMS` lists every other file here; check it with
  `md5sum -c MD5SUMS` from this folder.
- `partial/`: the dead implementer's work, unchanged. It holds `BASE`, `fxnvratio.h` (md5
  `91dcc326...`) and `s5_partial_tracked.diff`.
- `logs/build.txt` and `logs/mergetree.txt`.
- `logs/model/`: `s5_model_export.py` and its `.txt` (the oracle's numbers), and
  `s5_model_cdata.py` (their C form for the native test).
- `logs/wine/`:
  - the verdicts: `s3_results.txt`, `s4_results.txt` and `s5_results.txt` (run 14, on
    `f4cc1a6b`), `s5_results_old_dll_828d3c0a.txt` (run 15) and `s5_results_old_dll_0ea633ca.txt`
    (run 13);
  - the logs: `run14.log`, `run15_old_dll_828d3c0a.log` and `run13_old_dll_0ea633ca.log`;
  - the `C:\retrogl.log` files of run 14's ratio arm, unset arm and S4's unset arm;
  - `s5_828d3c0a/`: run 12's verdicts, log and `retrogl.log` files, on S5's pre-review DLL;
  - `commands.txt`.
- `logs/d3/`:
  - the eight live runs: `run<n>_run.txt`, `_harness.log`, `_qconsole.log`, `_retrogl.log`,
    `_check.txt/.json` and `_s4checker.txt/.json`;
  - `copy.log`, `d3batch.sh`, `d3batch2.sh` and `d3batch3.sh` (the review's runs 7 and 8);
  - `reduce_run1.txt`, `fixture_s5check.txt` and `fixture_s4check.txt`;
  - `traces.txt` and `commands.txt`.
- `logs/mutation/`: the four scripts and their logs. `dll_mutants_s5_review.txt` is the review's DLL
  run. `native_mutants_s5_5f1b383.txt` and `py_mutants_s5_5f1b383.txt` are those sets' runs before
  the review, and `dll_mutants_s5_first_run.txt` is the DLL set's first run, before `r_farB` and
  `r_band` were added.
- `logs/tests/`: `native_ratio.txt`, `python.txt` and `run_dlltests.py`, and the pre-review
  `native_ratio_5f1b383.txt` and `python_5f1b383.txt`. `logs/tests/probes/` holds the review's
  three probes: `edge.c` and `edge.txt` (E at the half-widths), `split.diff` and `split.txt` (the
  effective error split at 80 degrees), and `margin_sweep.txt` (the cube test at other margins).
- `logs/keyscan.txt`.

### Elsewhere in the worktree (untracked or modified; the coordinator commits)

New files, with md5s (the review changed the first, second and sixth; before it they were
`b0d08834...`, `3b5803ad...` and `99dfdd5e...`):
- `tests/native/fxnvratio_pin.h` `a8a4c805ae22b3970b368e1b96d59889`
- `tests/native/test_icd_nv10_ratio.c` `7f1ba314c3bb01650e8bbecdc47d3716`
- `tests/python/test_nv10s5_trace.py` `8c98c184996d25f5b2e14cf9bf4acaa8`
- `voodoo-cleanroom/tools/nv10s5_probe.c` `cdfa2a1f502fb4fdffe16b21f2305a44`
- `voodoo-cleanroom/tools/nv10s5_check.py` `f67b824f7be57b5ea8b1e559c75b78a5`
- `voodoo-cleanroom/tools/nv10s5_eval.c` `8a051e4e17a53c159c2861f72f01588b`
- `voodoo-cleanroom/tools/nv10s5_wine.sh` `2be2270e3d21c15ef9cbcfd29673f4f3`
- `voodoo-cleanroom/tools/nv10s5_trace_check.py` `3b76dd12b985d02cf7f2f53ed19c1254`
- `voodoo-cleanroom/tools/nv10s5_trace_reduce.py` `580a3f689247d84a2e74463bcae151ff`
- `voodoo-cleanroom/tools/nv10s5_d3wine.sh` `577564a5584704969b64d740e70fe7e6`
- `voodoo-cleanroom/tools/fixtures/nv10_live_demo1_s5.trace` `7b49a2b45b19f71981f5594ae3f4b2b0`

Modified files:
- `tests/python/test_icd_nv10_source.py` (md5 `95ee671339f41df47e7e3909dc5abd33`): the S5 section
  (10 tests), at its end. The review rewrote it for `30e2152` and `f4cc1a6b`.
- `voodoo-cleanroom/tools/nv10s3_check.py` and `nv10s4_check.py`: the build tag now comes from
  `NV10_ICD_TAG`, and `NV10_STAGE=s5` makes S4's checker leave s4rat to S5's. Their defaults are
  unchanged, so S3's and S4's own runs read as before.

Used and unchanged: `voodoo-cleanroom/tools/nv10_trace_check.py` (S4's checker, `eca44bf9...`),
`nv10_trace_reduce.py`, `nv10s0e_d3wine.sh` and `nv10s4_wine.sh`.

## Re-running

From the worktree root:

```
gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs tests/native/test_icd_nv10_ratio.c -lm -o <scratch>/t && <scratch>/t
python3 -m pytest -p no:cacheprovider tests/python/test_icd_nv10_source.py -k s5 tests/python/test_nv10s5_trace.py
python3 <this folder>/logs/tests/run_dlltests.py tests/python <dir with 0.1.105's a73eb2b5 and S4's 26623b36>
NV10S5_RUN=<n> bash voodoo-cleanroom/tools/nv10s5_wine.sh <this DLL> <outdir> <S4's 26623b36 DLL> <0.1.105's a73eb2b5 DLL>
bash voodoo-cleanroom/tools/nv10s5_d3wine.sh copy <workdir>
NV10S0E_ARM=icd NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' \
    bash voodoo-cleanroom/tools/nv10s5_d3wine.sh ratio <this DLL> <workdir>/d3 <workdir> <n> 2300 1000
python3 -I voodoo-cleanroom/tools/nv10s5_trace_check.py <workdir>/run<n>/nv10.trace --totals <workdir>/run<n>/retrogl.log
rm -rf <workdir>     # the copy holds base/doomkey
```

The mutation scripts take a scratch directory first. `py_mutants_s5.py` also takes four DLLs:
0.1.105's, the S4 review's, `0ea633ca` and `828d3c0a` (S5's pre-review build). `dll_mutants_s5.py`
takes the S4 review's and 0.1.105's DLLs, then the ids to run (`D0 D12 D13 D14` for the review's).

## Keys

- The DOOM 3 key file was never printed, never copied into the repo and never committed.
- The scratch game copy (`d3w`, made by the harness's `copy` step from the read-only staged tree)
  held `base/doomkey`. It served the six live runs before the review. It was **deleted on
  2026-12-24**, right after the first key scan, along with its traces and run folders.
- **The review made a second copy** the same way for runs 7 and 8: 19 files, each md5-equal to its
  source (`logs/d3/commands.txt`). Run 7's trace was key-scanned and then deleted at 08:43:39Z, and
  run 8's was deleted after its checks. The copy, with its `base/doomkey`, was **deleted at
  2026-12-24T08:46:14Z**.
- A search of S5's scratch directory afterwards found no `doomkey`, `xpkey*` or `*.pk4`
  (case-insensitive), and no `nv10s5` container is left. Two things outside it were left alone,
  because S5 did not make them: `~/.cache/d3ref-doom3/base/doomkey` (another session's, 2026-12-17),
  and four small `zz*.pk4` test packs in another task's folder of the session scratchpad (also
  2026-12-17).
- Each container (`nv10s5-d3-<n>`, run with `--rm`) copied the key into its own Wine prefix. The
  prefix went with the container, and so did the `xpkey` the game wrote there.
- The run logs list the names and sizes of the save folder's files (`doomkey`, `xpkey`), not their
  contents.
- `logs/keyscan.txt` records four scans with S0e's `keyscan_s0e.py`. Each searches for every
  8-character window of the key. All four print counts only.
  - The first scan read the scratch copy's key, before that copy was deleted. It covered this whole
    folder, the new and changed tools and tests, and the fixture.
  - The second, S5's final scan before the review, covered the same files. It read the staged tree's
    `base/doomkey` in place on the read-only share, copying nothing; the harness's copy step had
    checked the scratch copy md5-equal to that file.
  - The third read the same key in place, over run 7's full trace and four of its logs, before the
    trace was deleted.
  - The fourth, the review's final scan, read the same key in place over the same set as the first
    two: this whole folder (now with the review's logs and probes), the S5 tools, the fixture and the
    tests, 141 files. It ran last, when only its own result and `MD5SUMS` were still to be
    written.
  - `logs/keyscan.txt` gives each scan's counts and hits.
