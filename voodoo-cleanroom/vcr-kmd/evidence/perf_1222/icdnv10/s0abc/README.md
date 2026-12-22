# DOOM 3 NV10, steps S0a, S0b and S0c: the retail calls, a reference, the specular model

Clean-room lane (our MesaFX ICD over our h5 Glide; the target is the Voodoo 5 6000 in `.124`).
Design: `voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md`, section 7.
Date: 2026-12-22, the first round and then the round that answers the adversarial review.
**Host only.** No box was contacted, no driver was built, and nothing here ran on silicon or under
Wine. S0 does not touch the ICD fork.

This folder is `icdnv10/s0abc/`. Everything else in `icdnv10/` belongs to the S1 track: its
`README.md`, `MD5SUMS`, `logs/` and the DLL. S1's `MD5SUMS` pins its own `README.md` by md5, and
`tests/python/test_icd_nv10_source.py::test_the_evidence_folder_holds_what_its_md5sums_say` checks
that pin. So this track edited neither file. The S0 section for `icdnv10/README.md` is the last
section of this file, ready to append (see "Landing").

## What was made

| step | file | what |
|---|---|---|
| S0a | `voodoo-cleanroom/tools/nvxref.py` (Python, pefile + capstone) | Reads the retail `DOOM3.exe` 1.3 in place on the share and never copies it. It resolves the seven `wglGetProcAddress` pointers with the call-first rule and finds the interaction function through two anchors that must agree. It walks each call's pushes backwards through jump-target predecessors, and groups each pass's calls into alternatives and loop members. It prints the listing and records the md5. `--json` writes the fixture; `--check` compares against it. Unchanged in the review round. |
| S0a | `voodoo-cleanroom/tools/fixtures/nv10_retail_calls.json` | Enum arguments only (`<ptr>` for pointer arguments), with no addresses and no code bytes. Passes A, P1, P2, P4 and P3/P5, in code order. It lives beside its tool, as `provisioning/patches/jk-helper/fixtures/` does; `tests/` keeps no data fixtures. Unchanged. |
| S0a | `tests/python/test_nvxref.py` (10 tests) | The fixture holds enums only, and equals design section 2. The live exe equals the fixture byte for byte, and Appendix B's addresses hold; this test skips **loudly** without the share or pefile/capstone. On synthetic code it checks the method rules: the shared-push predecessor walk, the region bound, the call-first pointer rule, the refusals, and (new in the review round) that a call on a loop's break path is not a loop member. It also checks that `test_nvref.c`'s C transcription equals the fixture. |
| S0b | `tests/native/nvref.h` | A float reference of `GL_NV_register_combiners`. It is our own code, written from the spec text, version 1.7 (NVIDIA date 2007-02-01). It covers the register set (Table .1), the texel formats (Table .2), the 8 mappings, both general stages, the final combiner, the initial state (Tables .5 and .6) and the setter errors. Undefined values are NaN, and a state the spec rejects is never evaluated. Review round: `CombinerParameterfvNV(NUM_GENERAL_COMBINERS)` now checks the float before converting it. |
| S0b | `tests/native/test_nvref.c` (17 tests) | Every mapping at -1, 0, 1/2, 1 and (new) 1.5. Bias then scale, and the clamp. Dot replication, and dot plus sum. The mux sense and its incoming SPARE0. Portions reading the incoming set, and (new, `t_general_component_usage`) ALPHA and BLUE component usage. The number of stages, the final formula and the pseudo-registers (new: UNSIGNED_INVERT of a sum above 1). Tables .1, .2, .5 and .6, and undefined reads. The errors (new: ab == sum, and the count from a float). DOOM 3's retail A, P1, P2 and P4 run from the fixture, and P4 gives the design's F at 0-31.4 degrees. |
| S0c | `voodoo-cleanroom/tools/nvspec_model.py` (Python + numpy) | Appendix C's model, seeded. It adds a dense, seedless table error and a pooled estimator over many 256-normal sets. Unchanged in the review round. |
| S0c | `tests/python/test_nvspec_model.py` (8 tests) | f at the design's angles; the lobe rule and f_75. `CHOSEN_SIZE`, the pipeline's table sizes and each lobe's table error at its size. The ratio product truncated to 8 bits (new). The coherent energy table and the 50.4-75 degree rows. Why a single normal set cannot carry them, and the incoherent table. It skips **loudly** without numpy. |

Every test asserts a new value and an old one. 0.1.105 has no NV_register_combiners, so the old values are:
- readings the spec's revision history corrected: the mux sense, the initial B variable, fog alpha, the fog-usage error, the deleted dot-and-sum error;
- slips an implementation makes: bias after scale, a missing clamp, an unreplicated dot, writing before reading, undefined read as 0;
- for S0c, the first draft's figures: one 64x64 size and its 31.4-degree table error, and G clipped at 2;
- in the review round, the review's surviving mutants (below), each pinned as the old value it gives.

## Commands and results (`tests.log`, 2026-12-22 17:32)

    cd tests && python3 -m pytest python/test_nvxref.py python/test_nvspec_model.py -p no:cacheprovider -o addopts= -v -rfEs
        18 passed (10 + 8). The share was mounted, so the live-exe tests ran; nothing skipped.
    gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs tests/native/test_nvref.c -lm -o $SCRATCH/test_nvref && $SCRATCH/test_nvref
        0 warnings; 17/17 tests passed
    the same build with -fsanitize=undefined,float-cast-overflow -fno-sanitize-recover=all
        17/17, no runtime error
    the new tests over nvref.h as it was before the review (md5 838d542afbf1742e502c328a951d813f)
        plain build: 16/17, t_setter_errors fails (0x1.fffffep-2 accepted as 1)
        UBSan build: aborts in t_setter_errors, "nan is outside the range of representable values of type 'int'"
    python3 voodoo-cleanroom/tools/nvxref.py --check voodoo-cleanroom/tools/fixtures/nv10_retail_calls.json
        rc 0, "fixture matches"
    DOOM3.exe, read in place: md5 7cd77c22b38c223ef1047083e374875a, 5,832,704 bytes

`tests/run_all.sh` needs no change. It builds every `tests/native/test_*.c` with the flags above
(its line 64), and its pytest run (lines 18-21, from `tests/`) collects `tests/python/test_*.py`.
`tests.log` lists the 18 collected Python tests.

Re-run at 17:41, with the sources unchanged since 17:32 (the md5s in `MD5SUMS`): the same results,
and S1's `tests/python/test_icd_nv10_source.py` passed beside them (31 Python tests in all). That
file's md5 check of S1's folder does not cover `s0abc/`. At 17:45 one of S1's tests failed while
S1 was changing its pin (see "Cross-track notes"); S0's tests do not depend on it. The whole
`tests/run_all.sh` was not run here: other sessions build into the same `tests/.obj` at the same
time. It is the coordinator's gate after the rebase.

## The adversarial review (2026-12-22) and what was done

The review's verdict was "fix", with 11 findings: 5 minor and 6 nits. Each one was re-checked before
anything changed, and all 11 hold. Two details of the review do not: F5's suggested second test
case breaks the spec, and F10's evidence describes the old file wrongly (see each row). The findings
carry no ids; F1-F11 is their order in the review.

| # | finding | verdict | what changed | test | mutants |
|---|---|---|---|---|---|
| F1 (minor) | No test pins the per-lobe table sizes; `pinned` hardcoded its own keys | holds | test only | `test_table_error_per_lobe_at_its_chosen_size` asserts `CHOSEN_SIZE == {31.4: 64, 45: 64, 60: 128, 75: 128}`. It also checks that `Model().table(c)` has that shape, and builds `pinned` from `CHOSEN_SIZE`. Old value: 64x64 for every lobe, the first draft. A model asked for it does build it, and there the 60- and 75-degree lobes break section 3.5's 0.70 LSB where F > 0.1 (1.00 and 2.00 LSB). | Z17, Z18, Z19 (the review's) and Z22 (tables ignore their size) are killed. All four survive the pre-review tests. |
| F2 (minor) | Appendix C's "truncated to 8 bits" is not pinned; rounding passes | holds | test only | new `test_ratio_output_truncates_to_8_bits`. 100 x 130 x 2 / 255 gives 101 (rounding: 102); 3 x 128 x 1 / 255 gives 1 (rounding: 2). 255 x 130 x 2 is clamped to 255, and an exact quotient stays exact. Over 20,000 seeded fractional products, truncation drops [0, 1) LSB; rounding moves over 40 % of them up, by as much as 1/2 LSB. | Z1 (the review's) and Z1c (no clamp) are killed. Z1 survives the pre-review tests; Z1c was already killed by the coherent table. |
| F3 (minor) | ALPHA usage on an RGB portion is untested | holds | test only | new `t_general_component_usage`. A stage's RGB A = C0 with ALPHA usage gives (.6, .6, .6) (old: C0.rgb, (.1, .2, .3)), and RGB usage gives C0.rgb. On the alpha portion ALPHA gives .6 and BLUE .3. Through `nvr_eval`, the initial final combiner gives (.7, .7, .7) (old: (.2, .3, .4)). Spec v1.7 lines 678-690. | R3 is killed, and survives the pre-review tests. |
| F4 (minor) | ab == sum is not tested | holds | test only | `t_setter_errors`: CombinerOutputNV with ab == sum (SPARE0 on RGB, SPARE1 on alpha) is INVALID_OPERATION and changes nothing (spec lines 1372-1374). A hand-built state with ab == sum fails `nvr_state_check` and is not evaluated, so `out` is untouched. ab alone is legal. Old: accepted. | R11 is killed, and survives the pre-review tests. |
| F5 (minor) | UNSIGNED_INVERT's upper clamp is untested | holds; the suggested final-A case does not | test only | `t_mappings_table4` gains e = 1.5 for all eight mappings: UINV gives 0, old -0.5. `t_final_pseudo_registers`, csc off: (.8, .3, .1) + (.6, .2, .05) = (1.4, .5, .15) through UINV gives (0, .5, .85), old R -0.4, which shows because fcoc has no lower clamp (spec lines 937-940). The review proposed reading the sum through final **A**, but A may not take SPARE0_PLUS_SECONDARY_COLOR: that is INVALID_OPERATION (spec lines 896-898 and 1381-1383), and nvref refuses it. The test reads the sum through **D**. | R20 is killed by both tests, and survives the pre-review tests. |
| F6 (nit) | Float NUM_GENERAL_COMBINERS: rounding not pinned; `(int) floorf(p + 0.5f)` is UB for NaN or out-of-range | holds; the UB is real (UBSan, above) | `nvr_parameterfv` refuses a float outside [0.5, 2.5), NaN and infinities included, BEFORE converting. The reading (nearest integer, a half up) is marked [I] in the header. | `t_setter_errors`: 0.5, 0.6, 1.4, 1.6 and 2.4 give 1, 1, 1, 2 and 2. 0.4, -1, 2.5, 2.6, NaN, +-inf, +-1e30, 2^31 and 3.0 are refused and change nothing. 0x1.fffffep-2 (0.49999997, nearest integer 0) is refused; the pre-review code's float add rounded it up to 1 and accepted it. Old (truncation, the review's R12): 1.6 gave 1, 0.5 and 0.6 were refused, and 2.5 and 2.6 were accepted. No DOOM 3 impact: the game uses CombinerParameteriNV. | R12, R12g (the check removed, i.e. the pre-review code, UBSan build), R12g-plain (the same, plain build, killed by 0x1.fffffep-2), R12n (a check NaN slips through, UBSan) and R12u (no upper bound, UBSan) are killed. R12n-plain survives as expected: on x86-64, (int) NaN is INT_MIN, which is refused by accident, and only UBSan can see it. |
| F7 (nit) | The loop guard `src in cfg.forward_reach(a)` is untested | holds | test only | new `test_synthetic_loop_member_must_reach_the_back_edge`. A loop has a call on its break path, lying between the header and the back edge in address order. The fv call in the body is a loop member and the break call is not (old rule: both). On the retail exe the guard changes nothing; the fixture reproduces without it. | Y6 is killed, and survives the pre-review tests. |
| F8 (nit) | The clip2 bound at 70 degrees ended at 0.66, so it admitted the design's figure | holds | test only | `test_wide_angle_rows`: 0.45 <= clip2 <= 0.65, and not in 0.66-0.69. Every pool measured gives 0.47-0.63. | `clip2_band_probe.log` runs 34 variants of the model and its tilt law. None of the 16 code variants puts clip2 at 70 degrees in (0.65, 0.66]. Three tilt-law medians do (18.35, 18.4 and 18.45 degrees, against 19.6), but the same test's x4 bounds refuse all three anyway. The tightening is therefore checked by **value injection**: ZINJ puts the design's 0.66 at 70/2. The new test kills it; the pre-review test accepts it. |
| F9 (nit) | README figures do not match the logs they cite, and disagree with the docstring | holds; all four mismatches were confirmed | documentation | The table below, and the test's docstring and comments, now name the source of every figure: this test's pool, `nvspec_model.log`'s 200-set pool, the three 200-set pools, all nine pools, or single sets. | - |
| F10 (nit) | `md5sum -c MD5SUMS` fails inside the folder (repo-relative paths) | holds, though the review's evidence is wrong in detail. The old file mixed two bases: its sources were repo-relative, its evidence files were bare names relative to this folder, and its two input lines are not md5sum lines. Inside `s0abc/` the sources and inputs were "No such file" but the evidence files resolved. From the repo root it was the other way round, and `README.md` hashed the repo's own README. No single directory could check it whole. | `MD5SUMS` | Every path is now relative to this folder, and the two inputs sit on `#` lines. `cd voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10/s0abc && md5sum -c MD5SUMS` gives every entry OK. | - |
| F11 (nit) | Landing hazard: `icdnv10/` holds S1's DLL, which is not git-ignored | holds (`git check-ignore` exits 1) | none (a process rule) | The coordinator stages explicit paths only; see "Landing". | - |

## Mutation (`mutation.log`, `mutation_oldtests.log`, harness `mutate.py`)

Each mutant was applied to a copy in a mirror tree in the scratchpad; no worktree file was changed.
The C suite runs as `run_all.sh` builds it. A second C suite (`nvref_ub`) is the same build under
UBSan's `float-cast-overflow`, and an abort is charged to the test that was running.

**The full run, current tests:** 68 mutants. From the first round: 13 on nvxref.py, the fixture and
its C transcription in test_nvref.c (X1-X12, X12c), 22 on nvref.h (N1-N22) and 16 on
nvspec_model.py (S1-S16). The review round added 17: R3, R11, R12, R12g,
R12g-plain, R12n, R12n-plain, R12u and R20 on nvref.h; Y6 on nvxref.py; Z1, Z1c, Z17, Z18, Z19, Z22
and ZINJ on nvspec_model.py. **65 are killed, and every test is killed by at least one mutant.**
Three survive:
- **S12 (no zero outer ring)** is equivalent. R_c = tan(c + 3 degrees) puts every border texel past
  its lobe's cut-off, so the ring is 0 without the explicit write. For example, the 75-degree lobe
  at 128x128 has its border texel centre at 77.9 degrees.
- **S16 (GeForce2 F rounded, not truncated)** is equivalent. Appendix C's model rounds q to 1/255
  steps, so F = 2q - 1 is already on the 8-bit grid, and its "F truncated to 8 bits" step never acts.
- **R12n-plain** survives as expected. A range check that NaN slips through cannot be seen in a plain
  build on x86-64, where (int) NaN is INT_MIN and is refused by accident. Its UBSan run, R12n, is
  killed.

**The review's mutants over the pre-review tests** (`mutate.py --old-tests`, with the pre-review
test files, md5s in the log): 15 run, 14 survive. Z1c is the exception: the old coherent table
already killed it. This is the "fails on the old code" half for each finding.

## Design figures that did not reproduce

The tests pin this model's numbers. Where they differ from the design, the design figure is given
below and was not used in any test. Each figure names its source:
- **test pool**: the test's own pool, 64 sets on POOL_SEED 7;
- **200 sets**: `nvspec_model.log`, base 7;
- **the three 200-set pools** and **all nine pools**: `pool_spread.log`. These are six pools of
  64 sets on bases 7-12 and three of 200 sets on bases 7, 1000 and 20000. The 200-set pool on
  base 7 contains the 64-set pool on base 7, so the nine are not all independent;
- **single sets**: `nvspec_seed_sweep.log`, 31 sets of 256 normals.

| design | this model | where |
|---|---|---|
| 60-degree lobe, 128x128: worst 0.96 LSB | **0.84** (dense grid; sampled 0.84) | Appendix C table error. Every other lobe and size is within 0.07 LSB; where F > 0.1 all agree within 0.01. |
| x4 rule keeps 91-98 % from 55 to 70 degrees | **0.78-0.97** (test pool); 0.77-0.97 (200 sets); 0.74-0.97 (the three 200-set pools); 0.72-0.98 (all nine pools). At 70 degrees with a 2 / 8 degree spread: 0.88 / 0.78 (test pool), 0.87 / 0.77 (200 sets) | wide-angle table |
| G clipped at 2 keeps 66-69 % at 70 degrees | **0.63 / 0.55** (test pool); 0.62 / 0.55 (200 sets); 0.47-0.63 (all nine pools); one set, the committed seed, 0.49 / 0.47 | wide-angle table (the old value) |
| a 90-degree lobe and x4 "both keep 91-98 %" | the 90-degree lobe keeps **6-9 points more** than x4 at 70 degrees: 0.96 / 0.84 against 0.88 / 0.78 (test pool), and 0.96 / 0.83 against 0.87 / 0.77 (200 sets) | wide-angle table: a choice for S5 |
| the effective lobe at a fixed direction is 15-67 % too bright from 50 to 60 degrees | **too dim**: 3-16 % (test pool, energy 0.84-0.97); 5-16 % (200 sets, 0.84-0.95); 2-16 % (the three 200-set pools, 0.84-0.98); 1-23 % (all nine pools, 0.77-0.99). Single sets swing from 0.36 to 2.24 | wide-angle table |
| GeForce2 mean error 0.012-0.014 at 0-10 degrees | **0.006-0.011** (test pool and 200 sets alike) | coherent table |
| exact mean F per coherent cell (for example 0.022 at 50 degrees, 2-degree spread) | 0.032 (test pool), 0.033 (200 sets); single sets give 0.022-0.052 at coherent 50/2 | coherent table: the design's figures belong to one random set of 256 normals |

What did reproduce:
- f at every tabulated angle; the thresholds 21.1, 30.2, 40.3 and 50.4 degrees; and f_75 (0.2125 at 65 degrees, against the design's 0.213).
- Every table error except the one above. The old single-table figure is 2.81 / 0.55 LSB (design: 2.79 / 0.55 recomputed, 2.7 / 0.5 in the first draft). The 32x32 tables reach 5.8-5.9 and 7.0 LSB.
- The lobe set keeps 0.94-1.00 from 0 to 50 degrees, pooled (design: 91-100 %).
- The 31.4-degree-only column: 0.87 / 0.83 at 25 degrees, 0.28 / 0.40 at 30, then 0 (0.08 at 35 degrees with an 8-degree spread).
- The lobe set's mean errors, within 0.004.
- The incoherent table.

**Why pooled.** In any one normal set, the 60-70 degree cells rest on the two or three normals tilted
far enough towards H0. Over 31 sets, the x4 energy at 70 degrees with an 8-degree spread ranged from
0 to 1.07 (`nvspec_seed_sweep.log`). The test pins pools of 64 sets. Its tolerances cover the six
64-set pools and the three 200-set pools in `pool_spread.log` (made by `pool_spread.py`).

## Spec readings (nvref.h, marked [I] there)

- **NUM_GENERAL_COMBINERS.** The section text says a value below 1 or above MAX gives INVALID_VALUE.
  The Errors section says a value at or above MAX. nvref follows the section text, so 2 is accepted
  on NV1x. Design section 5.3 says "the spec text also rejects a value equal to the limit"; that is
  true of the Errors section only.
- **NUM_GENERAL_COMBINERS from a float** (review round). Table .3 makes the count a "positive
  integer" and the spec says nothing about floats. nvref rounds to the nearest integer, a half up.
  It refuses NaN, infinities and anything that rounds outside 1..MAX, and it checks the float before
  any conversion, so the float add in x + 0.5f can never round 0.49999997 up to 1.
  `ngc_xcheck.log` shows that floorf(x + 0.5f) is the exact half-up rounding for every one of the
  18,874,368 floats the check lets through.
- **Fog alpha with fog disabled.** The body says 1, and nvref follows it. The revision history
  (2000-04-04) says it should be zero.
- **A dot product with a sum output.** This is legal since the 2003-09-30 change, and the sum adds
  the dot outputs.
- **A final-combiner mapping other than UI or UINV.** The spec names no error, so nvref gives
  INVALID_ENUM by convention.
- **The stale issue text.** An issue still says the default state "modulates with texture 0". That
  was the table before 2000-10-31. The default now passes primary + secondary, and the test covers it.
- **P4's stage-1 RGB output.** It writes max(0, p) to PRIMARY.rgb from the initial inputs. The final
  D reads PRIMARY RGB through UI, so the result is the same with or without that output. It has no
  effect, but it is not absent: it is in the exe and in the fixture.

## Cross-track notes (S1 and later steps; nothing of S1's was changed)

- **S1's count conversion: it differed at one float, and S1 has since changed it.** The first run of
  `ngc_xcheck.c` (17:24, against S1's pin `tests/native/fxnv10_pin.h` at md5
  d853e51d51cf9e5198dabdd446124481, log `ngc_xcheck_s1pin_d853e51d.log`) found S1's
  `fxnv_round_count` computing `(int) (v + 0.5f)`. For 0x1.fffffep-2 (0.49999997) that float add
  gives 1.0, so the ICD accepted a count of 1 where the nearest integer is 0 and nvref refuses. It
  was the only disagreement over 2,164,260,877 floats. At 17:44 S1 changed the rule to decide on
  the float itself (`n = (int) v`, plus one when `v - n >= 0.5f`). The re-run against that pin
  (md5 fc795329fc088b3faacd5d6ec1b36fc0, log `ngc_xcheck.log`) has **0 disagreements** over
  2,164,260,878 floats: every float in [-4, 4] and 13 special values. The first run had 12
  special values; +0.0 was added after it, because the nextafterf walk steps from -0.0 straight
  to the smallest positive float. At 17:45 S1's own
  `test_icd_nv10_source.py::test_the_pin_is_the_forks_fxnv10_h_and_the_new_files_are_ours` failed,
  with that change still in progress. That is S1's to finish.
- **A NaN constant colour.** nvref keeps it as NaN, because it carries NaN through every clamp on
  purpose: a program that reads one shows NaN. S1's ICD stores 0 (`fxnv_clampf`). GL does not define
  NaN here. A later comparison of nvref against the ICD (S2's oracle use) must leave NaN constants
  out, or expect the difference.

## Unproven

- No independent reviewer has read the review round's changes: the guard in `nvref.h`, the five new
  or extended C checks, the new loop test, the ratio and size tests. They have had self-review, the
  mutation runs and the pre-review comparison.
- `nvref.h` is checked against the spec text only, not against NVIDIA hardware or another
  implementation. Its [I] readings, the float count rule among them, are interpretations.
- The float-to-int UB was shown with UBSan, gcc 15.2 on x86-64. The plain build that `run_all.sh`
  runs cannot see NaN reach the conversion (R12n-plain survives). What it can see is the
  0x1.fffffep-2 case.
- F8's tighter bound is checked by a value injection, not by a code mutant. No code variant puts
  clip2 at 70 degrees in (0.65, 0.66]. The three tilt-law medians that do are refused by the x4
  bounds anyway, so no variant found depends on the tighter bound alone.
- F7's guard is exercised on synthetic code only; on the retail exe it changes nothing.
- The fixture covers the combiner calls only. The GL state around them (texture environment, blend,
  colour mask) is S0e's job.
- The analysis covers the NV10 interaction function only. A second
  `glEnable(REGISTER_COMBINERS_NV)` site at 0x4c03a6, apparently the NV20 path, was noted and not analysed.
- The method was run on one exe, md5 `7cd77c22b38c223ef1047083e374875a`.
- The model's normals are synthetic: a Rayleigh tilt with a median of 19.6 degrees, isotropic. Three
  things are not known: DOOM 3's real palette, the real spread of H inside its draws, and the
  GeForce2's internal rounding. The numbers rank the options; they do not predict the picture.
- numpy's `Generator` streams may change between numpy releases. The tolerances cover pool-to-pool
  spread, but not a change in the algorithm itself.

## Files here

- `README.md`, `MD5SUMS`, `tests.log`.
- `nvxref_listing.log`: addresses and enum names only.
- `nvspec_model.log` + `nvspec_model.json` (200-set pools) and `nvspec_seed_sweep.log` (31 sets).
- `pool_spread.py` + `pool_spread.log`.
- `mutate.py` + `mutation.log` (the full run) + `mutation_oldtests.log` (the review's mutants over the
  pre-review tests).
- `ngc_xcheck.c` + `ngc_xcheck.log`: nvref against S1's current rule, and the rounding exactness.
  `ngc_xcheck_s1pin_d853e51d.log` is the first run, against S1's earlier pin.
- `clip2_band_probe.py` + `clip2_band_probe.log`: F8.

The spec text used is not in the repo, because the extension is NVIDIA Proprietary. Its md5 is in
`MD5SUMS`. Check this folder with:

    cd voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10/s0abc && md5sum -c MD5SUMS

## Landing (for the coordinator)

- Stage explicit paths only. Never stage `icdnv10/` as a whole: it holds S1's DLL, which is not
  git-ignored. The paths are the seven sources and this folder:
  - `voodoo-cleanroom/tools/nvxref.py`
  - `voodoo-cleanroom/tools/nvspec_model.py`
  - `voodoo-cleanroom/tools/fixtures/nv10_retail_calls.json`
  - `tests/native/nvref.h`
  - `tests/native/test_nvref.c`
  - `tests/python/test_nvxref.py`
  - `tests/python/test_nvspec_model.py`
  - `voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10/s0abc/` (text only)
- `icdnv10/README.md` is S1's and is pinned by S1's `MD5SUMS`. To carry the S0 section there, append
  the block below and update the `README.md` line in `icdnv10/MD5SUMS` in the same commit. Then run
  `tests/python/test_icd_nv10_source.py`.

## Track S0 section for `icdnv10/README.md` (to append there, with the four-space indent removed)

    ## Track S0 (S0a, S0b, S0c): the retail calls, the reference, the specular model

    Host only; nothing ran on silicon or under Wine, and the ICD fork is untouched. The detail is in
    `s0abc/README.md`, and the checksums in `s0abc/MD5SUMS`.

    - **Built.** `voodoo-cleanroom/tools/nvxref.py` reads the retail `DOOM3.exe` 1.3 in place (md5
      7cd77c22b38c223ef1047083e374875a) and writes `tools/fixtures/nv10_retail_calls.json`, which
      holds enum arguments only. `tests/native/nvref.h` is a float reference of
      `GL_NV_register_combiners`, written from the spec text v1.7.
      `voodoo-cleanroom/tools/nvspec_model.py` is Appendix C's specular model.
    - **Tests.** `tests/python/test_nvxref.py` (10; the live exe skips loudly without the share),
      `tests/native/test_nvref.c` (17, 0 warnings, clean under UBSan) and
      `tests/python/test_nvspec_model.py` (8). All pass. The mutation run has 68 mutants, 65 killed;
      the survivors are two equivalent mutants and one that only UBSan can see, and every test is
      killed by at least one mutant.
    - **Review.** The adversarial review had 11 findings and all hold. One fix in `nvref.h`: the
      float count is checked before conversion, removing undefined behaviour for NaN and out-of-range
      floats. The rest are tests that kill the review's surviving mutants (R3, R11, R12, R20, Y6, Z1,
      Z17-Z19), a value-injection check for the tightened clip2 bound, corrected figures and
      folder-relative `MD5SUMS`. F5's suggested final-A case breaks the spec (A cannot take
      SPARE0_PLUS_SECONDARY_COLOR), so the test reads the sum through D.
    - **For S1.** S1's first count rule, `(int) (v + 0.5f)`, accepted 0x1.fffffep-2 as a count of 1
      where nvref refuses it (`s0abc/ngc_xcheck_s1pin_d853e51d.log`). S1 changed the rule at 17:44,
      and against the new pin the two agree on every float in [-4, 4] (`s0abc/ngc_xcheck.log`). A
      NaN constant colour is still NaN in nvref and 0 in the ICD.
    - **Unproven.** nvref is checked against the spec text only, not against hardware. The model's
      normals are synthetic, so its energies rank options and do not predict the picture. Seven
      design figures did not reproduce, and the tests pin the model's own numbers. Only the NV10
      interaction function of one exe was analysed.
