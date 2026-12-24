# ICD 0.1.108-int: 0.1.106 and NV10 S5 in one candidate (clean-room lane, 2026-12-24)

**NOT RUN ON SILICON.** Everything here ran on the dev host: the mingw build, the objdump checks, the
fork's own code compiled natively, the repo's Wine harnesses in Docker, and DOOM 3 1.3.1 under Wine in
Docker. No fleet box and no VM was contacted, and nothing was written to the share. This is the
candidate the next `.124` session can run. Its speed and picture on the Voodoo 5 6000 are unmeasured.

| | |
|---|---|
| lane | clean-room: our MesaFX 6.2.2 OpenGL ICD (fork `voidsstr/retro3dfx-gl`, MIT) over our h5 Glide 3 |
| fork branch | `retro3dfx-0108-int` (not pushed by this phase) |
| fork commit | `15a6742d316f4e704d1d498f260a1e7c0ed22c19`, a merge with two parents. The first is `30e2152` (`retro3dfx-0108-nv10s5`, ICD 0.1.107-nv10s5, NV10 S5). The second is `88d45a2` (`retro3dfx-0106`, ICD 0.1.106). Merge base `b42ed8d` (ICD 0.1.105). |
| DLL | `opengl32_retail_v0.1.108-int_2a627af5.dll`, md5 `2a627af581df26de0f240320f9d9705a`, 3,059,590 bytes. It sits in this folder (not committed: `.gitignore` `*.dll`) and in `~/.retro-fleet/v5-builds/icd0108/`; the copy was md5-checked. |
| GL_VERSION | `1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.108-int]` |
| GL_RENDERER | unchanged: `Mesa Glide v0.62 Voodoo5 (tm)` on a V5, from fxapi.c's sprintf, whose text is the same at all four refs. id Tech 3 and Torque reset their graphics when this string changes. |
| `RETROGL_NV10` unset | behaves as 0.1.106 (`88d45a2`, DLL `8b5f1da7`): `GL_NV_register_combiners` is not advertised (section "4a") |
| `RETROGL_NV10=flat` / `=ratio` | S4's and S5's P4 paths, as on S5's DLL `f4cc1a6b` (sections "4b" and "4d") |

The next performance lever is call deferral, lever D (`perf_1223/rtlevers/README.md` sections 1 and
3.1-3.3). It is built on this candidate as 0.1.108-defer (fork `retro3dfx-0108-defer`, DLL `171734cf`
since the review repair; `6ed90f9e` before it), off unless `RETROGL_DEFER` is set, and tested on the host
only: section "Lever D" below, and "D9" for the repair. The `.124` steps
that would time it are in `../defer124/`, dry-run only and not armed.

## Integration

### 1. The build tree, proved before the merge (`logs/build/b1_30e2152.txt`)

The tree is `voodoo-cleanroom/build/cand-0108/` (gitignored), with these contents:

- Copied from `cand-nv10s5`: only what `build-mesafx-retail.sh` reads. That is `VERSION`, `.buildnum`,
  the script, `glide-implib/libglide3x_h5_icd.dll.a` and the six `out/sdk/include/*.h` headers. The
  script stops with FATAL without the headers. Every copy is md5-equal to its source, and the log
  lists both sides. No DLL, object or other `out/` file was copied.
- The fork: a new git worktree of the shared clone at `cand-0108/build/retro3dfx-gl`, on branch
  `retro3dfx-0108-int`, created at `30e2152`.

The first build was `30e2152` unchanged, run with `DRVSUFFIX=-nv10s5` and the shipping flags of the
script: `-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse`, with `make clean` first.

- The result is `83c122e7`, 3,058,335 bytes. It is S5's `f4cc1a6b` in the way S5's `logs/build.txt`
  compares a rebuild.
- Normalised, both DLLs have md5 `63d330ab4c065f70e1ef1d8818c5a2a5` (`logs/tools/penorm.py` zeroes the
  COFF time stamp, the PE checksum and the export time stamp).
- Exactly 6 raw bytes differ, and all 6 are in those three fields: 0x88-0x89, 0xd8-0xd9 and
  0x21b404-0x21b405.
- Import md5 `8a3216ff` on both (195 names). No function differs. 543 warnings (87 distinct), the same
  lines as S5's build.

After every build in this folder:

- `.buildnum` was put back.
- The fork's 160 tracked build outputs were restored with `git checkout -- .`.
- Its 6 new untracked objects were removed.

`git status` showed 0 lines each time.

### 2. The merge (`logs/merge/merge.txt`)

- `git merge-tree --write-tree` at `30e2152` against `origin/retro3dfx-0106` gives one conflict, in
  `fxdd.c`, as S5's `logs/mergetree.txt` predicted.
- `git merge --no-ff --no-commit origin/retro3dfx-0106` stopped on the same conflict, at line 1659,
  the build tag: `"[voodoo-cleanroom 0.1.107-nv10s5]"` against `"[voodoo-cleanroom 0.1.106]"`. It
  was resolved to `"[voodoo-cleanroom 0.1.108-int]"`.
- `fxdrv.h`, `fxsetup.c` and `fxsetup.h` merged with no conflict.
- The commit message names both parents and every resolution, and says why the NV paths get I4's
  rule through the two Napalm wrappers.

| paths changed from `b42ed8d` | count | in the merge |
|---|---|---|
| by the NV10 line only (`30e2152`) | 22 | `30e2152`'s blob, each one |
| by 0.1.106 only (`88d45a2`): `fxddtex.c`, `fxlodbias.h`, `fxwgl.c`, `main/texcompress_fxt1.c` | 4 | `88d45a2`'s blob, each one |
| by both: `fxdd.c`, `fxdrv.h`, `fxsetup.c`, `fxsetup.h` | 4 | `git merge-file` of the three texts gives the merge's file. For fxdd.c it does so once its one conflict, the two tags, is replaced by the 0.1.108-int line. |
| any other | 0 | `git diff --name-only b42ed8d 15a6742` is exactly the union |

The last two rows are checked by the new test
(`test_int_every_path_is_one_lines_change_and_the_tag_is_the_one_conflict`). `logs/tools/mergecheck.py`
makes the same check hunk by hunk (`logs/merge/merge.txt`). Every path reads `ok` except fxdd.c, which
differs by the tag line alone. Ancestry: `30e2152`, `88d45a2`, `455aae9`, `61e0fb9`, `6406e7a` and
`b42ed8d` are all ancestors of the merge.

### 3. The tag

The build tag was chosen the way the earlier lines chose theirs:

- `build-mesafx-retail.sh` builds `DRVVER = VERSION.(buildnum+1)DRVSUFFIX`, but its sed refreshes only
  a tag made of digits and dots. So the suffixed tag is committed in fxdd.c.
- The build ran with `.buildnum` 107 and `DRVSUFFIX=-int` (BUILD 108), and the script's tag check found
  the committed tag. 0.1.107-nv10s5 was built the same way, with 106 and `-nv10s5`.
- `fxDDGetString` builds GL_VERSION as Mesa's own version string, a space and `rgl_build_tag`. Its text
  is identical at `b42ed8d`, `88d45a2`, `30e2152` and `15a6742` (checked by
  `test_int_the_build_tag_is_the_integrations_and_gl_renderer_did_not_change`, with fxapi.c's renderer
  sprintf).
- The DOOM 3 runs' qconsole logs read `GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.108-int]`.
  S5's run 7 reads `... 0.1.107-nv10s5]`. Both read `GL_RENDERER: Mesa Glide v0.62 Voodoo5 (tm)`.

### 4. The build (`logs/build/m1_15a6742.txt`)

The merge `15a6742` was built in the same tree with `DRVSUFFIX=-int`. The script printed
`== driver version: 0.1.108-int ==` and rc 0, and the build took 31.7 s. The output is 3,059,590
bytes with md5 `2a627af5`, and the archive copy was md5-checked.

### 4e. Imports, exports, SSE2, the x87 control word (`logs/build/m1_15a6742.txt`, `logs/build/imports_8a3216ff.txt`, `logs/build/exports_caba8641.txt`)

| check | `2a627af5` (the merge) | `8b5f1da7` (0.1.106) | `f4cc1a6b` (S5) |
|---|---|---|---|
| named imports, md5 of the sorted `<dll> <name>` list (S5's method, `logs/tools/impmd5.sh`) | `8a3216ffc4bb6f20d06d9b86bdce3648`, 195 names (GDI32 17, glide3x 67, KERNEL32 43, msvcrt 52, USER32 16) | the same | the same |
| exports | 966, sorted-list md5 `caba86416543c92755bbe703f544f66f` | the same | the same |
| SSE2 (tests/python/test_icd_nv10_source.py's `_sse2`) | none in 6,081 functions / 416,238 instructions | - | - |
| fldcw / ldmxcsr | 604 in 58 functions | 4 functions have fewer | the same, function for function |

The four functions with more fldcw/ldmxcsr than 0.1.106 all belong to the NV10 line, and each has
f4cc1a6b's count:

- `__mesa_GetIntegerv@8`: 82 -> 84
- `_fxnv_lobe`: 0 -> 2
- `_fxnvr_g_ensure`: 0 -> 2
- `_fxnvSetupTexture_NoLock`: 0 -> 12

So the merge adds no new fldcw or ldmxcsr anywhere. `a73eb2b5` (0.1.105) and `26623b36` (S4) have the
same import md5.

Every differing function is attributed to one parent, checked function by function with
`logs/tools/funcdiff.py` (alignment padding stripped):

- **Merge against S5's DLL: 21 functions differ.**
  - 19 also differ between 0.1.106 and 0.1.105: those are 0.1.106's changes.
  - The other two are the Ext combine wrappers `_fx_sh_grColorCombineExt` and
    `_fx_sh_grAlphaCombineExt`. They are I5's changes. The proof: the merge was built again with I5's
    fxsetup.c hunks (`18e4f5d`) reverted in the working tree. That build, `5c73d620` (not kept),
    restores both wrappers and `_fx_sh_grTexCombineExtPair` to f4cc1a6b's exact code
    (`logs/tools/i5attr.py`). The tree was then restored, and `git status` showed 0 lines.
- **Merge against 0.1.106's DLL: 161 functions differ.** All of them are inside S5-against-0.1.105's
  162, so every one is an NV10 change.

### 4a. `RETROGL_NV10` unset: the merge does what 0.1.106 does (`logs/wine/`)

The probes are the repo's Wine harnesses, the arms that leave `RETROGL_NV10` unset:

- S5's `tools/nv10s5_wine.sh`, which also runs S3's and S4's arms: `u1 u1d u3 u3d pu pud u4 u4d u5`.
- `tools/tnlreuse_wine.sh`: `v3off v3on v3d3 d3off d3on d3skip`.

Each probe records two things:

- `.out` files: its vertex and state hashes.
- `.dump` files: tools/glide3rec_gen.py's recording glide3x writes, for every draw, its vertices and
  the effective Glide state. Each state call is recorded with its last arguments, including
  `grTexLodBiasValue` per TMU.

Three runs were compared:

- `R1`: the merge.
- `R4`: 0.1.106 `8b5f1da7` under the 9 unset arms alone, on a harness copy whose only edits are
  `HERE`, `TAG=0.1.106`, the container names and S5's arms cut to `u5` (`logs/wine/gen/gen_R4.txt`).
  `NV10S4_ARMS` limited S3's and S4's arms to the unset ones. Its checkers therefore print FAIL for
  every arm it did not run (`FAIL r5: no output (the arm did not run)`, `R4 rc=1`), and only its 9 arms
  are used.
- `R8`: 0.1.106 `8b5f1da7` again, under all 42 arms (`logs/wine/gen/gen_R8.txt`: the same edits as R1's
  copy, with `TAG=0.1.106`), run at 10:50:54Z-10:52:09Z. Its 9 unset arms are byte-equal to R4's,
  out and dump (`logs/wine/cmp_R4_R8.txt`).

`logs/tools/armcmp.py` masks only these values: the ICD line, pid, window handles, screen size and the
recorder's load address.

| what | merge against 0.1.106 | log |
|---|---|---|
| vertex and state hashes (`.out` without its ICD line) | **equal** in all 9 arms | `logs/wine/cmp_R1_R4.txt`, `logs/wine/arms_md5.txt` |
| recorder dumps | **equal** in all 7 arms that record one (the 2 `d3pal` arms record no dump) | the same |
| extension string (the probe's EXTSTR line) | **byte-identical**: md5 `2717a965da2ffc202cc8659e4508babc`, 1,441 bytes, in u1, u3, u4 and u5 of both runs, and in R2's u3 (S5's DLL) and r3 (0.1.105) | `logs/wine/extstr.txt` |
| tnlreuse probe: the merge `R5`, 0.1.106 `R6`, 0.1.105 `R7` | `.out` and dumps **equal** in all 6 arms of all three | `logs/wine/cmp_R5_R6.txt`, `logs/wine/arms_md5.txt` |
| `C:\retrogl.log` | equal except the build tag and two NV10 lines, listed below | `logs/wine/logdelta.txt` |

The retrogl.log is **not** byte-equal apart from the tag. Besides the tag, it carries S5's own two
unset-mode lines:

- the `nv10: mode 0, scope <exe> ... GL_NV_register_combiners not advertised, none of its entry points
  installed (0.1.105) (fxnv10.h)` line;
- six NV10 caps markers in the `RETROGL_CAPS` line: `RETROGL_CAP:RETROGL_NV10=0`, `=flat`, `=fold`,
  `=nospec` and `=ratio`, and `RETROGL_DEFAULT:RETROGL_NV10=0`.

These are exactly the lines S5's DLL adds to 0.1.105's log in the same arms. For all 8 S3/S4 arms and
all 3 tnlreuse arms, `logs/tools/logdelta.py` prints a line of the form "the same as R2/s4h/u1 against
R2/s4h/r1: True".
`s5/u5` has no 0.1.105 counterpart among S5's arms (its `ou5` is S4's DLL, which already has the
line), so its pair compares false, as expected.

`tnlreuse_wine.sh`'s own verdict line reads `FAILED: d3on: the ICD's totals are not the probe's
expectation; ...`. This is **pre-existing**:

- The identical line appears on the merge, on 0.1.106 and on 0.1.105 `a73eb2b5` (R7, run only to date
  it).
- Every STEP line of all three runs is `ok`.
- Its recordings are equal across the three DLLs.

It was not investigated further.

### 4b. `RETROGL_NV10=flat` and `=ratio`: S4's and S5's arms on the merge (`logs/wine/`)

Two runs used the same 42 arms, in parallel, 09:51:44Z-09:54:39Z:

- `R1`: S5's harness on the merge. The copy's only changes are `HERE`, `TAG=0.1.108-int` and the
  container names (`logs/wine/gen/gen_R1.txt`).
- `R2`: the same harness on S5's `f4cc1a6b`.

Results:

- **R1**: `nv10s3_check`, `nv10s4_check` and `nv10s5_check` each print `RESULT: PASS` on
  `2a627af5`, and `R1 rc=0`.
- **R2**: the same three PASS on `f4cc1a6b`.
- **R1 against R2** (`logs/wine/cmp_R1_R2.txt`):
  - all 42 `.out` files equal once the ICD line is set aside;
  - all 36 recorder dumps equal (the 6 `d3pal` arms record none);
  - all 42 masked logs equal.

  So no recording of any arm differs from S5's DLL. I4's per-TMU LOD-bias rule, I5, I8, I10 and the
  FXT1 fetch row change nothing these probes record, the effective per-draw LOD bias included. No
  0.1.106 change needs attributing here.
- **The old value, 0.1.106 under the same 42 arms (R8)**: every arm ran (42 `rc=0` lines, no "did not
  run"), and all three checkers print `RESULT: FAIL` (`R8 rc=1`) for what the NV10 code does:
  - nv10s3_check: `FAIL f3: the extension string is not 0.1.105's plus GL_NV_register_combiners`
    (and f3d); s3v and s3d record only the ARB cases, not S3's combiner cases; s3vr and s3dr miss the
    reuse totals S3's draws give;
  - nv10s4_check: the same for f4/f4d, s4v, s4d, s4fold and s4nos (S4's P4 cases missing) and
    s4vr/s4dr; and the unset u4/u4d logs lack the "not advertised" line and the six caps markers an
    NV10 build writes (`lines [], markers []`);
  - nv10s5_check: `FAIL r5: no CASE r_l0` and every other ratio case of r5 and r5d, `FAIL r5: no "nv10
    ratio" line` (and r5d, r5r and s4rat), `f5 vs of5 (RETROGL_NV10=flat): not S4's`, and
    `u5 vs ou5 (unset): not S4's` (its log, for the same reason as u4's).

  Against the merge (`logs/wine/cmp_R1_R8.txt`: `36 out/dump difference(s)`), exactly 20 arms record
  something else, all of them S3's, S4's and S5's probes with `RETROGL_NV10` set. In the 16 arms that
  also draw through the combiners (`--nv`), the `.out` and the dump both differ. In the 4 that do not
  (f3, f3d, f4, f4d), only the `.out` differs, in its first two lines, and the dump is equal. Those lines
  are the extension string and `NVEXT 1` on the merge against `NVEXT 0` on 0.1.106.
  These record the same: the 9 unset arms, the d3pal probe's pf/pfd (`RETROGL_NV10=flat`, but that
  probe records no extension string and draws no combiner) and the 11 reference arms (0.1.105, S4's
  DLL). The flat arms' extension string on 0.1.106 is its unset string (`2717a965`, 1,441 bytes); on
  the merge it is `a1b07caf` (1,466 bytes), with GL_NV_register_combiners added
  (`logs/wine/extstr.txt`).

A draw-level comparison of DOOM 3 is not possible. Each trace is a capture of a timed demo, cut off at
1,000 MB, and two runs of one DLL differ. The DOOM 3 result is in section "4d".

### 4c. The pins and the 0.1.106-quality tests

**Every ICD pin in `tests/native` that names a fork file equals the merged file byte for byte**
(`logs/tests/pins.txt`: each pin's md5 at 0.1.105, 0.1.106, S5 and the merge):

- 14 pins neither line changed. They are equal at 0.1.105, 0.1.106, S5 and the merge: `fxcolor16`,
  `fxcube`, `fxd3pal`, `fxd3pal_sse` (fxd3psse.h), `fxdoom3`, `fxlsplit`, `fxstatetex`, `fxstrip`,
  `fxtexcomp`, `fxubcol`, `retrogen`, `texround16`, `t_reuse` and `t_vboguard`.
- 5 NV pins: `fxnv10`, `fxnvhw`, `fxnvmatch`, `fxnvratio` and `fxnvspec` (S5 = merge, absent at
  0.1.106).
- `fxlodbias_pin.h` (0.1.106 = merge, absent at S5).
- The LOD-bias exit's `fxlbexit_pin.h`. Its fxsetup.c part (1,445 chars) and its fxDDTexEnv part (711
  chars) are the merge's text. S5 has no `fxSetupLodBiasRule`, and its fxDDTexEnv text differs.
- The FXT1 encoder block in `fxt1e_pin.h` is verbatim in the merged `texcompress_fxt1.c`, which is
  0.1.106's file.

Two pins are tied to other refs by design and are left so: `fxcaps_pin.h` (372aa8a's, per
test_icd_caps_source.py) and `fxstrip_exact_pin.h` (0.1.102's).

**The 0.1.106-quality harnesses pass at the merge and fail at S5 the way the old code fails.** The
tests' own harnesses were run at the merge beside their own refs; no existing test was edited. The
values are in `logs/tests/quality_harnesses.txt` (`logs/tools/qharness.py`, through the new test's
helpers); the new test asserts the relations.

| change | harness | at the merge | at S5 (`30e2152`), the old value |
|---|---|---|---|
| I4 | `test_icd_lodbias_real`'s setup paths, extracted by `test_icd0106_lodbias_exit` (2 boards x 6 scenarios) | 12 runs, 0 failures. Every run's Glide call stream (hash and count) and its bias writes equal `455aae9`'s and `88d45a2`'s. | 0.1.105's setup paths (S5 has no fxlodbias.h): 10 of 12 runs fail, exactly the checks `OLD_WRONG` lists, and every stream equals 0.1.104's (`372aa8a`). |
| I5 | `test_icd_extshadow_classic_real` | 0 failures. Streams on (`85e1991de29a3881`, 64,210) and off (`f61e353aec3cc24b`, 67,588) equal 18e4f5d's. | 6 failures (5 "shadow off" cases and the off random stream: 13,834 of 60,000 steps diverged). The off stream `6dd85b2cc1cc663a` (62,932) is 0.1.104's; the on stream is the merge's. |
| I10 | `test_icd_unsubclass_real` | 11 of 11 scenarios pass | scenarios 2, 3, 4, 6 and 9 fail, each on the checks `OLD_WRONG` names, as 0.1.104 does |
| FXT1 fetch row | `test_icd_fxt1_fetch_real` | 0 bad fetches of 294 (6 fetch functions, 49 sizes each) | 72 bad: 12 per fetch, at widths 1, 2 and 4 and heights 8 to 64, exactly where the width is under 8 and the height over 4 |
| I8 | the getenv call sites (the new test) | `fxDDTexImage2D` reads `FX_TRACE_TEX` through `fx_trace_tex` (once) | 2 direct getenv calls |

The call sites (`grTexLodBiasValue`, getenv, `rgl_log`) were counted per function at all four refs
(`test_int_the_lod_bias_env_and_log_sites_are_both_lines_and_nothing_else`). The merge's change from
each parent is exactly the other line's change from 0.1.105. `grTexLodBiasValue` has one writer in the
merge, `fxSetupLodBiasRule`. S5, like 0.1.105, writes it 5 times from two functions (`fxDDTexEnv` 2,
`fxSetupSingleTMU_NoLock` 3).

### 4d. DOOM 3 1.3.1 demo1 under Wine, `RETROGL_NV10=ratio`, on the merge (`logs/d3/`)

The run used S5's `tools/nv10s5_d3wine.sh`, copied with only `HERE` and its container name changed
(`logs/wine/gen/gen_d3.txt`); the batch scripts are `logs/d3/d3batch.sh` and `d3batch2.sh`. It ran in Docker image `retro-wine-gl:bookworm` on a scratch copy of the
staged tree: 19 files, each checked equal to its source (`logs/d3/copy.log`, `logs/d3/tree_md5.txt`).
The exe is `DOOM3.exe` 1.3.1 (`aeb70394`).

Run 1 used S5's run 7 configuration: `wait 2300;vid_restart;wait 120;quit`, 2,300 frames and a 1,000 MB
trace cap. DOOM 3 exited rc 0 after 155 s (`logs/d3/run1_run.txt`).

- **S5's trace checker: `RESULT: PASS`**, 15 of 15 checks (`logs/d3/run1_check.txt` / `.json`).
- **S4's checker fails it on `kinds` and `totals`**, as it fails S5's run 7: it does not know the ratio
  mode's culls (`logs/d3/run1_s4checker.*`).
- The ratio line against S5's run 7 (`f4cc1a6b`) is shown below. Every count is within the
  run-to-run tolerance S5's test accepts, `max(50, n/1000)`. The class tables and every zero field are
  the same.

| ratio line | merge, run 1 | S5, run 7 | difference |
|---|---|---|---|
| P4 calls | 799,771 | 799,684 | +87 (tolerance 799) |
| culled calls = culled runs | 26,477 | 26,483 | -6 |
| P5 partner skips | 26,559 | 26,565 | -6 |
| x2 by lobe l0-l3 | 3,721 / 3,270 / 5,791 / 6,267 | 3,721 / 3,273 / 5,797 / 6,230 | 0 / -3 / -6 / +37 |
| x4 | 20,036 | 20,044 | -8 |
| effective by class e0-e3 | 337,039 / 323,912 / 47,134 / 9,849 | 337,025 / 323,826 / 47,148 / 9,855 | +14 / +86 / -14 / -6 |
| incoherent / beyond 75 | 701,951 / 15,983 | 701,853 / 16,001 | +98 / -18 |
| `_flat`, bad H, scans, classes | 2,553, 202, 212, 4 | the same | 0 |
| one TMU, unpaletted, zero corner, no table, misplaced, not P8, out of run | 0 | 0 | 0 |
| draws (totals line) | 4,331,237 | 4,330,799 | +438 |

More relations from run 1 (`logs/d3/run1_check.txt`):

- culled runs + P5 skips = 26,477 + 26,559 = 53,036, and both cull counts the checker reads say 53,036;
- spec - culled = the p4 line (799,836 - 26,477 = 773,359);
- colour - skipped = p35 (1,706,427 - 26,559 = 1,679,868);
- in the trace (cut off at 1,000 MB): 2,087 culled spec draws and 2,087 culled colour draws, all 2,087
  judged, each skip ended by an alpha writer.

The log has `nv10 ratio: P4 render starts` and S5's mode line. It has **no `lodbias:` line**, so DOOM 3
never set `GL_TEXTURE_LOD_BIAS_EXT` on unit 0 or 1. The ICD writes that line the first time an
application sets the bias on unit 0 or 1 of a context (fxddtex.c `fxDDTexEnv`, through `rgl_log`,
which no switch turns off). The log's `aa lod bias:` line reads `RETROGL_AA_LOD_BIAS=0 - this context
renders 1 sample(s): no bias forced`. So I4's rule had no bias to hand to a TMU in this run.

**Run 2** was `RETROGL_NV10=flat`, with S5's run 8 configuration (the same cfg line as run 1,
`logs/d3/run2_run.txt`). S5's checker and S4's checker both pass, as on S5's run 8.

- The p4 line equals the spec total, 799,689, and no draw was culled.
- Draws: 4,330,494 against run 8's 4,331,744.
- retrogl.log has `nv10: mode flat, scope DOOM3.exe` and no ratio line.

Neither qconsole has a `guid` line (0 hits, case-insensitive), so nothing needed redacting.

### The context layout (`logs/layout.txt`)

`struct tfxMesaContext` was measured with `perf_1223/icd0106/checks/ctxlayout.py`. It uses the ICD
build's compiler, flags and includes, reads the offsets from the probe's assembly and checks them
against the probe's DWARF.

| ref | sizeof / align | members |
|---|---|---|
| 0.1.105 | 2828 / 4 | 111 |
| 0.1.106 | 2828 / 4 | 113 |
| 0.1.107-nv10s5 | 2968 / 4 | 123 |
| 0.1.108-int | 2968 / 4 | 125 |

- Against S5: 0 members move. Two are added in the padding after `fsaa` (2576): `lodBiasSet` at 2577
  (2 bytes) and `lodBiasWritten` at 2579 (1 byte).
- Against 0.1.106: 0 members move. The 12 NV members are added after them, at 2828-2967, in S5's
  order; `nvr` (2964) stays last.

## The tests (`logs/tests/python.txt`) and the mutation check (`logs/mutation/`)

`tests/python/test_icd_0108_int_source.py` is new and has 15 tests. Each asserts the new value and the
old one. Each skips LOUDLY when the clone or a commit, the DLL or the reference DLLs, a compiler or the
evidence it reads is absent. It covers:

- the merge's parents, base and ancestry;
- the paths, the merge-file reproduction and the one conflict;
- the tag, fxDDGetString and the renderer sprintf;
- every pin and the fxcaps.h markers, the LOD-bias exit's pin and the FXT1 block;
- the three call-site deltas;
- the layout;
- the I4, I5, I10 and FXT1 harnesses at the merge and at S5;
- the DLL: tag, both lines' strings, the imports and exports lists, no SSE2, and the fldcw count;
- the DLL against `8b5f1da7` and `f4cc1a6b`, found by md5 where they live;
- the Wine records (R8 included), the DOOM 3 records, the pin and harness logs and this folder's
  MD5SUMS.

The test runs were (`logs/tests/python.txt`, with both commands):

- **The new file alone (`-vv`, as tests/pytest.ini carries `-q`): 15 passed.**
- **The new file with the 18 ICD test files around it: 473 passed, 105 skipped, 1 failed.**
  - The failure is pre-existing: `test_nv10_trace.py::test_harness_copy_makes_the_tree_a_run_accepts`
    pins DOOM3.exe 1.3 (`7cd77c22`), while the library has carried 1.3.1 (`aeb70394`) since
    2026-12-23. S5's README records the same.
  - The same 18 files before this phase gave 458 passed, 105 skipped and the same 1 failure
    (`logs/tests/before.txt`; that output has no totals line, so it was counted from its progress
    characters). The new file added 15 passes.

**Mutation check: 55 mutants, 55 killed, and every one of the 15 tests fails under at least one**
(`logs/mutation/py_mutants_0108.py`, run 11:03:50Z-11:05:35Z; output `py_mutants_0108.txt`, with the
failing line of every kill and the mutants each test fails under). The mutants are:

- git's answers;
- the fork's text at the merge: the tag, I4's rule, I5's wrapper, fxwgl.c, the FXT1 file, the
  renderer, fxnvratio.h, fxcaps.h, an I8 site, an NV10 log line and a common pin's file;
- three pins;
- three layouts (the I4 fields moved, 0.1.106's layout, two same-size members swapped);
- seven DLL cases (S5's DLL, an import, an export, the tag, an SSE1 movss made SSE2 movsd, an fldcw
  made fnstcw, the reference finder);
- twelve Wine-evidence edits (four of them on R8, the old value: 0.1.106 passing a checker, its ratio
  arm recording the merge's draws, an unset arm differing in `cmp_R1_R8`, and its flat arm advertising
  GL_NV_register_combiners), nine DOOM 3-evidence edits and five MD5SUMS edits, plus one control that
  must pass.

A skip never counts as a kill, and the unmutated run passes all 14 tests the mutants run (the
MD5SUMS test runs in its own group, against the control copy).

## Lever D: 0.1.108-defer, call deferral (`logs/defer/`)

**NOT RUN ON SILICON.** Lever D was built on this candidate and tested on the dev host only: the mingw
build, the objdump checks, the true driver compiled natively under a recording Glide, the repo's Wine
harnesses in Docker and DOOM 3 1.3.1 under Wine in Docker. No fleet box and no VM was contacted, and
nothing was written to the share. The `.124` steps that time it, section 3.3's steps A and B, are in
`../defer124/`. They are dry-run only and not armed. Every command is in `logs/defer/commands.txt`.

| | |
|---|---|
| lane | clean-room: our MesaFX 6.2.2 OpenGL ICD (fork `voidsstr/retro3dfx-gl`, MIT) over our h5 Glide 3 |
| fork branch | `retro3dfx-0108-defer` (not pushed): four commits on the integration head `15a6742` |
| fork head | `736d51c3e57cdb8fc6b701e7f28aee34a8a62da7` (the review repair, D9, on `413c1b2`) |
| DLL | `opengl32_retail_v0.1.108-defer_171734cf.dll`, md5 `171734cf0ecc54e0d6f1af1066cc3512`, 3,093,590 bytes (D9). It sits in this folder (not committed) and in `~/.retro-fleet/v5-builds/icd0108/`; the copy was md5-checked. It supersedes `6ed90f9e` (`413c1b2`), which D2-D7 describe. |
| GL_VERSION | `1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.108-defer]`; GL_RENDERER unchanged |
| no switch set | the Glide stream of 0.1.108-int (`2a627af5`), call for call, in every probe and harness run (D3, D5) |

### D1. The commits

| commit | what it does |
|---|---|
| `e80328b` | **`RETROGL_DEFER=<bytes>`**: off when unset or 0, clamped at 16,384; the contract's value is 940. It also adds **B's step-0 counters** under `FX_PROFILE` and the two byte-slope test knobs, **`RETROGL_TEST_WDEPTH=1`** and **`RETROGL_TEST_WHITE=1`**, each on only for exactly `1`. 10 files, +1,083 / -9. |
| `33b83ec` | **The debug build, `make FXDF_CHECK=1`** (new `fxdfchk.c`, `Makefile.mgw`, a hook in `fxtris.c`). Every `glide3x.dll` slot of the DLL's own import table, and every pointer `grGetProcAddress` hands back, goes through a trampoline. It counts each Glide call made while calls are held. The release Makefile does not compile `fxdfchk.c`, and a release rebuild at `33b83ec` has `ca101663`'s code and data (D2). |
| `736d51c` | **glFlush makes what is held** (the review repair, D9). `fxdd.c`'s `fxDDFlush`, set as `Driver.Flush`, which was NULL; `fxdefer.h`'s comment. 2 files, +16 / -2. |
| `413c1b2` | **The `kcyc_vtx/f` counter.** It read 0 on all 24 B0 lines of DOOM 3 run 12 (D6). Mesa 6.2's vertex stage points `stage->run` at a new function on its first run, which took the timer out. The timer now puts itself back after such a call, and `fxDDDestroyFxMesaContext` forgets the stage. Counters only. |

How the delay line works (`fxtris.c`, `fxdefer.h`):

- **What is held.** A draw is eligible when its GL_TRIANGLES primitives are expected to send at least
  twice the budget. It then holds its last calls, at least `<bytes>` of expected packets, in a delay
  line of `grDrawVertexArray` and `grDrawTriangle` calls with its own pointer array. The oldest call is
  made as soon as the rest still hold the budget. A long list call is split, so that only its tail is
  held.
- **Where it never holds.** At `render_index` != 0; on the non-indexed path
  (`grDrawVertexArrayContiguous`, which is only gated); in fallback; in feedback or select; in
  multipass; in a DOOM 3-class DOT3 palette or skip state; for a light-split candidate; and for a
  clipped polygon of more than 32 vertices.
- **Clipped polygons.** A held clipped polygon's clip-made vertices are copied aside, because the next
  clip rewrites those slots.
- **The gate.** `fxdefer.h` is included at the end of `fxg.h`. It defines a function-like macro for each
  of the 64 `grFoo` the ICD imports (its other three Glide imports are `guFogGenerate*`), and the macro
  makes what is held first. `fxRunPipeline`'s entry, make-current and context destruction flush. The
  extension pointers get flushing thunks, and the partial-row download (`fxtexman.c`) and the windowed
  surface calls (`fxwindow.c`) are gated by hand.
- **The log.** `FX_PROFILE` adds a DEFER line per 100 frames, and totals at context destruction.

`fxdrv.h` is not touched, so `struct tfxMesaContext` keeps the integration's layout (section "The context
layout"). The delay line's state is in `fxtris.c`'s globals, not in the context. It is per process, so
its totals add up over every context a process makes (D6).

Compiler warnings: the eight changed `.c` files have the same warnings at `413c1b2` as at `15a6742`, and
`fxdfchk.c` has none (`logs/defer/build/warnings_413c1b2_vs_15a6742.txt`). Before `e80328b` was
committed, one new warning each in `fxtris.c` and `fxapi.c` was found and fixed.

### D2. The DLLs (`logs/defer/build/`)

| DLL | md5 | bytes | from | role |
|---|---|---|---|---|
| `opengl32_retail_v0.1.108-defer_171734cf.dll` | `171734cf0ecc54e0d6f1af1066cc3512` | 3,093,590 | `736d51c`, `DRVSUFFIX=-defer`, the shipping flags | **the candidate** (D9) |
| `opengl32_retail_v0.1.108-defer_6ed90f9e.dll` | `6ed90f9eb0ec3c10bf6cd2e34f2d779c` | 3,093,543 | `413c1b2`, `DRVSUFFIX=-defer`, the shipping flags | superseded by `171734cf` (glFlush left calls held). D2-D7 ran on it. |
| `opengl32_retail_v0.1.108-defer_ca101663.dll` | `ca10166353b7080132fdfbef8525485f` | 3,093,496 | `e80328b` | superseded. Wine batch 1 and DOOM 3 runs 11-12 ran on it. |
| `opengl32_retail_v0.1.108-defercheck_9f63b38a.dll` | `9f63b38ac6aa5d37715516045b19f80c` | 3,100,289 | `33b83ec`, `make FXDF_CHECK=1`, tag `0.1.108-defercheck` | debug, never shipped |
| `..._defercheckm1_1109a27e.dll` | `1109a27ea09d14db1a65d76fcd679ab5` | 3,100,289 | the debug tree with `grFlush`'s gate removed | the debug check's mutant (scratch only, deleted) |

The first three are in this folder (not committed) and in the archive.

On `6ed90f9e`:

- **Imports.** 195 named imports, the integration's set exactly (`impmd5` `8a3216ff` for both).
- **Exports.** 966, the integration's.
- **No SSE2** instruction in any function.
- **The x87 control word.** 604 `fldcw`/`ldmxcsr` in 58 functions. No function has more than it has in
  `2a627af5`.
- **Against `ca101663`.** Three functions differ (`fxDDDestroyFxMesaContext`, `fxb0_time_vertex_stage`,
  `fxb0_vtx_timed`) and one is new (`fxb0_forget_vertex_stage`), all from `413c1b2`
  (`fdiff_6ed90f9e_vs_ca101663.txt`).
- **The debug build** `9f63b38a` adds one import, msvcrt `_stricmp` (196 in all), and against
  `ca101663` the six `fxdf_chk_*` functions. It has no SSE2 either, and no function with more
  `fldcw`/`ldmxcsr` than `2a627af5` (`dllcheck_9f63b38a.txt`).
- **pecmp.** `ca101663` against a release rebuild at `33b83ec` differs only in the build-time fields, so
  the debug commit changes nothing in the release build. The two negative controls are DIFFERENT:
  release against debug (the sizes), and debug against its mutant (37,553 ranges outside the build-time
  fields).

### D3. The true driver on the host (`tests/python/test_icd_defer_real.py`, `logs/defer/tests/`)

(As at `413c1b2`, before the review repair; D9 has the test as it is now: 31 sequences, 13 mutants.)

The test exports the fork's tree with `git archive`. It compiles the driver files and the Mesa files they
need natively. It links them with `tests/native/harness/icd_defer_real.c` over a Glide generated from the
fork's own `glide.h`. Each of 28 sequences writes its Glide stream: every draw flattened into triangles,
lines and points, each vertex a hash of the bytes the layout tells Glide to read at the moment of the call.
Every stub counts a call made while the line holds calls. The 15 configurations are:

- at `413c1b2`: unset, 940, 940 + `FX_PROFILE`, `FX_PROFILE`, strips at 0 and 940, the software cull at 0
  and 940, WDEPTH, WHITE, WHITE + 940;
- at `15a6742`: unset, `FX_PROFILE`, strips, cull.

The run is in `icd_defer_real_runs.txt`. **`pytest -v`: 315 passed** (`pytest_defer_real.txt`). It shows:

- **The same stream.** Every sequence gives the same stream at unset and at 940, with no call made while
  calls are held. The integration gives that stream too.
- **The eligibility edge.** The harness's vertex is 28 bytes, and twice the budget is 1,880 B. A list of
  22 triangles (1,848 B) is never held and 23 (1,932 B) are. With Glide culling (x 0.762), 29 triangles
  (1,856 B) are not held and 30 (1,920 B) are. Nothing is held at `render_index` != 0 or on the
  non-indexed path.
- **The knobs and `FX_PROFILE`.** WDEPTH changes only `grDepthBufferMode`, and WHITE only the combine and
  constant-colour calls. `FX_PROFILE` changes no Glide call. The switches read as documented.
- **The `kcyc_vtx` timer** times 10 of 10 vertex-stage runs at `413c1b2`, and 5 of 5 in a second
  context. At `33b83ec` it timed 1 of 10 and 1 of 5.
- **Seven mutants of the driver fail**, each on its own sequences:
  - no flush at `fxRunPipeline`'s entry;
  - no copy of a held clipped polygon;
  - held calls on the batched function's static pointers;
  - deferral at `render_index` != 0;
  - no flush before a swap;
  - no flush before an LFB lock;
  - no gate before the partial-row download.

### D4. The source (`tests/python/test_icd_defer_source.py`)

(As at `413c1b2`, before the review repair; D9 has the test as it is now.)

**47 passed** (`pytest_defer_source.txt`; the census it prints is `icd_defer_source.txt`). The file reads
the fork at `413c1b2` and, for the old value, at `15a6742`. It checks:

- the three commits;
- the 17 driver files the build compiles;
- that the gate names each of the 64 imported `grFoo`, and that `fxg.h` brings it to every file but the
  Glide wrapper;
- **after the preprocessor**, that every Glide call the build compiles is the gate's expansion. At
  `413c1b2` every file's calls are `gated`; at `15a6742` they are `bare`;
- that every extension call goes through a pointer the hook wraps;
- the reviewed exceptions, each with its reason:
  - 9 bare calls: `fxg.c`'s three fakes, reached only through hooked pointers; the extension table's
    fill (`tdfx_hook_glide`, 30 `grGetProcAddress` calls); and the delay line's own five calls
    (`fxdf_make`, `fxdf_push`, `fxdf_hold_array`);
  - 5 pointers: the partial-row download's `row` (`fxtexman.c`) and the four windowed surface calls
    (`fxwindow.c`);
- that the switches come from the environment only and default off, that each knob reaches only its own
  calls, and that no launcher, generator or panel sets them;
- the release DLL (D2);
- the evidence: no switch means nothing is held and nothing is logged, the counters change no Glide call,
  each knob changes only its calls in the recorded streams, and this folder's MD5SUMS.

The launcher search is `git grep --untracked` over the scripts, the agent, `voodoo-cleanroom/tools` and
the top-level build scripts, `:(glob)voodoo-cleanroom/*.sh`. Without `:(glob)`, git's `*` crosses `/`.
The search then reaches this folder's probe scripts and `run_step.sh`, which set `RETROGL_DEFER` on
purpose, so the test would have failed once they were committed. The test asserts both: the old pathspec
reaches `run_step.sh` and the new one does not. It also asserts that the search reaches a build script
and the tools, so it cannot pass by finding nothing.

Twenty-seven planted faults (23 in the sources, 4 after the preprocessor) must each be named by the check
that guards against them, and all are. **Mutation check of the test file: 54 mutants, 54 RED**
(`logs/defer/mutants/source_test_mutants.txt`; the driver is `logs/tools/defer_source_mutants.py`). Two of
the 54 are the search's pathspecs without `:(glob)` and without the tools.

### D5. The Wine probes (`logs/defer/wine/`, `debug/`, `knobs/`)

The repo's nv10s5 Wine harness (42 arms) and tnlreuse harness (9 arms) ran in copies whose only changes
are a container name and the switches passed in (`wine/gen_*.txt`, `knobs/gen_*.txt`). Each `*t` run is
the tnlreuse twin of the run before it.

**The recorder's GLIDE3REC_FLAT=1 mode** (`voodoo-cleanroom/tools/glide3rec_gen.py` and `glide3pal_gen.py`,
uncommitted in this worktree):

- The strict recorder hashes every `grDrawVertexArray` call's header. D splits a long GR_TRIANGLES list
  into a head and a held tail, so D on and D off cannot compare equal there.
- FLAT leaves the GR_TRIANGLES list header out of the vertex hash, and folds the state in only at the
  first draw after a state call, with the vertex count that draw starts at. A draw that moved across a
  state call, or vertices that changed, still show. Only exactly `1` turns it on.
- **`tests/python/test_glide3rec_flat.py` (new): 9 passed** (`logs/defer/tests/pytest_glide3rec_flat.txt`).
  It compiles both recorders natively from what their generators emit for the tnlreuse DLL. It does this
  for this worktree's generators and for their last commits (`845cfa79`, `4fc1926e`). Then it drives
  them through 13 scenarios:
  - unset, or set to anything but `1`, every scenario hashes as the old recorder hashes it;
  - under FLAT, a list of 6 vertices and its split into 3 + 3 hash the same;
  - under FLAT, these still differ: a list made after a state call it should precede, a changed vertex,
    a split strip, and a triangle in place of a list.
- **Its mutation check: 15 mutants of the two generators, 15 RED**
  (`logs/defer/mutants/glide3rec_flat_mutants.txt`, driver `logs/tools/glide3rec_flat_mutants.py`). The
  mutants are made in scratch copies, and the worktree's generators were md5-equal before and after.
- `tests/python/test_glide3rec_state.py` passes too.
- In Wine, V1 (`6ed90f9e`, no switch, the new recorder unset) equals the integration phase's own
  recordings, which were made with the old recorder: R1 on 42 of 42 arms and R5 on 9 of 9 (`armref`).

| run | DLL | switches | recorder | against | result |
|---|---|---|---|---|---|
| W1, W1t | `ca101663` | none | strict | W2 (`2a627af5`) | every out and dump EQUAL: 42 arms and 3,420 hash fields; 9 arms and 436 |
| W7, W7t | `ca101663` | 940 | strict | W1 | 31 of 42 and 6 of 9 arms DIFFER: the strict recorder sees the split (the comparison can fail) |
| W4, W4t | `ca101663` | 940 | FLAT | W3 (`2a627af5`, FLAT) | EQUAL; 20 and 144 lines with another `calls=` (the split) |
| W6, W6t | `ca101663` | `DEFER=1` | FLAT | W3 | EQUAL |
| X1, X2 (+t) | `9f63b38a` | 940; 1 | FLAT | W3 | EQUAL. The check line of every candidate arm: `0 made while calls were held` |
| M1, M1t | `1109a27e` | 940 | FLAT | W3 | 27 of 42 and 6 of 9 arms DIFFER. The check counts 4-23 calls made while held, the first `_grFlush@0` |
| V1, V1t | `6ed90f9e` | none | strict | W2; the integration's R1 and R5 | EQUAL; 42/42 and 9/9 arms equal to the integration phase's own recordings |
| V2, V3 (+t) | `6ed90f9e` | 940; 940 + `FX_PROFILE` | FLAT | W3 | EQUAL |
| K1, K2, K3 (+t) | `6ed90f9e` | WDEPTH; WHITE; both | strict | V1 | only the knob's own calls change (below) |

The negative controls fail, as they must:

- armref of V2 (flat) against R1: 0 of 42 arms equal;
- knobcmp of K1 with WHITE's ids, and of K2 with WDEPTH's id: FAIL;
- the debug mutant M1 (above).

The batch-2 runs, made before `33b83ec` was committed, are superseded (`debug/superseded_batch2.txt`).

**The knobs** (`knobs/knob_*.txt`). The vertex hashes and the call and draw counts are equal; only the
state hash moves, and only these state calls change:

- **WDEPTH**: only `grDepthBufferMode` (recorder id 21), in 3,066 slots (nv10s5) and 11,958 (tnlreuse).
- **WHITE**, in the nv10s5 arms: `grTexColorCombineExt` and `grTexAlphaCombineExt` (ids 6 and 7, 2,155
  slots each), `grConstantColorValueExt` (8, 3,906), `grColorCombineExt` (36, 724) and
  `grAlphaCombineExt` (37, 570).
- **WHITE**, in the tnlreuse arms: ids 6 and 7 (650 each), `grAlphaCombine` and `grColorCombine` (10 and
  14, 5,589 each), and 36 and 37 (6,229 each).
- **Both** (K3): the union, and nothing else.
- The classic `grConstantColorValue` (id 16) is allowed for WHITE but was never reached by these probes.

### D6. DOOM 3 1.3.1 demo1 under Wine (`logs/defer/d3/`)

The runs used S5's `tools/nv10s5_d3wine.sh`, copied with its container renamed and `-e RETROGL_DEFER -e
FX_PROFILE` added (`logs/defer/wine/gen_d3.txt`). The batch scripts are `d3/d3defer.sh` and `d3defer2.sh`.
Each run used the integration's run 1 configuration: `RETROGL_NV10=ratio`,
`wait 2300;vid_restart;wait 120;quit`, 2,300 frames and a 1,000 MB trace cap. The scratch game copy was
checked file by file against the staged tree (`d3/copy.log`, `d3/tree_md5.txt`).

| run | DLL | switches | DOOM 3 | S5's checker | against the integration's run 1 (`d3cmp`) |
|---|---|---|---|---|---|
| 11 | `ca101663` | `RETROGL_DEFER=940` | rc 0 after 155 s | PASS, 15 of 15 | 69 fields, all within |
| 12 | `ca101663` | 940 + `FX_PROFILE=1` | rc 0 after 155 s | PASS | all within |
| 13 | `6ed90f9e` | 940 | rc 0 after 155 s | PASS | all within |
| 14 | `6ed90f9e` | 940 + `FX_PROFILE=1` | rc 0 after 155 s | PASS | all within |

- `d3cmp` reads the ratio, totals, programs and p4 lines of `retrogl.log`. Each count must be within
  S5's run-to-run tolerance, `max(50, n/1000)`, and a zero must stay zero (`logs/tools/d3cmp.py`).
- **Negative control:** run 11 against the integration's flat run 2 has 40 of 69 fields OUT.
- **S4's checker** fails all four on `kinds` and `totals`, as it fails the integration's run 1: it does
  not know the ratio mode's culls.
- **D engaged.** Each run logged 9 switch lines and 9 totals lines, one per context DOOM 3 made. The
  totals are per process, and in all four runs the first five read 0, the sixth to eighth are equal,
  and the ninth adds 240 deferrals. So the ninth line is the run's total. Run 13's reads 139,867
  deferrals (132,290 KB held), 1,613,162 holds, 1,158,495 drained, 168,702 splits, 150,380 eligible
  runs and 2,389,589 copied vertices. The flushes by site, pipe 139,764, state 101 and swap 2 (every
  other site 0), add up to the deferrals.
- **The counter fix.** Run 12's 24 B0 lines all read `kcyc_vtx/f=0`. Run 14's read 2,151 at f=100 and
  1,684 at f=200, and none reads 0, so the fix shows in the game too.
- **Keys.** Each run's trace and four logs were key-scanned with S0e's `keyscan_s0e.py`, against the
  share's `base/doomkey` read in place, counts only: 5 files, 0 hits each (`d3/keyscan_run1*.txt`). Each
  1 GB trace was deleted right after its run, at 13:10:13Z, 13:14:32Z, 13:42:12Z and 13:45:30Z
  (`d3/traces.txt`). The scratch game copy, with its key file and `.pk4` files, was deleted at
  13:51:15Z, and no container was left (`d3/cleanup.txt`). No log has a `guid` line.

### D7. The `.124` steps (`../defer124/`)

Section 3.3's steps A and B are written as a gate folder:

- **Step A**: 9 rounds, 99 pieces (83 timed cells), 10 frames, about 2 h 25 min.
- **Step B**: 1 round, 21 pieces, about 29 min.

Each has its plan, cells, frames, decisions (`defsum.py`, section 3.4) and refusals. **Neither is armed:**
there is no `READY` file, and the two queue lines are documented in its README, not added.

- **The dry run** (`checks/dryrun.sh`, under `perf_1223/icd0106/checks/guard.py`, which fails any check
  that opens a connection or starts a process) ended `DRY RUN OK` for both steps:
  - A: 109 steps (99 pieces and 10 frames), 99 of 99 planned bench lines carrying their arm's switches;
  - B: 21 steps, 21 of 21;
  - `defsum.py` on all six synthetic sets (three per step), as `mksyn_def.py` expects;
  - `put_back`'s decisions in 20 cases.
- **Where it ran.** The step needs tools that landed on `master` after this worktree's base (`98f7e2d1`,
  39 commits behind `995ff447`). So the dry run ran in a scratch tree: `git archive origin/master` of the
  folders it reads, plus the step folder and the three DLLs. `dryrun_a.txt` and `dryrun_b.txt` name that
  tree's paths.
- **`tests/python/test_defer124_step.py`: 16 tests.** In the scratch tree (`DEFER124_TREE=<tree>`) all 16
  pass. In this worktree 10 pass and the 6 `defsum.py` tests skip loudly, because `pgosum.py` is not in
  the worktree's base.
- **Mutation check: 30 mutants, 30 RED** (`logs/defer/mutants/defer124_test_mutants.txt`, driver
  `logs/tools/defer124_test_mutants.py`). It ran in the scratch tree, never in a checkout, and that
  tree's copy of the step folder (337 files there) was identical (md5) before and after.

### D8. What lever D's evidence does not show

- Nothing ran on silicon: there is no frame rate, no picture and no counter from the card.
- D ran under Wine in the repo's probes and in DOOM 3 only. Quake III, RtCW, TSE and Quake II have not
  run with it.
- The model's expected gains (RtCW +1.6..+2.5 %, Quake III +0.7..+1.2 %) are untested.
- A1's `glidelab` is not built (contract 3.1 item 4, 3.2 test 5), so B's decision waits for it.
- The FLAT recorder mode is new and uncommitted in this worktree. Its own test covers 13 small
  scenarios; the game-scale evidence for it is the Wine comparisons above.
- The step folder's dry run passed in a scratch tree, not in this worktree.
- The step deviates from the contract in two places, explained in its README:
  - its frames are triples (10 captures) rather than 1 + 1;
  - A0 runs `c0` and `c940` (counters on) where the contract lists `d0`.
- Step B2 is not planned.
- glFlush's fix is proven on the host (D9). No Wine probe and no DOOM 3 run calls glFlush with
  something held: DOOM 3's FLUSH site reads 0 in runs 15 and 16, as in 13 and 14. A front-buffer
  application on the card is untested.

### D9. The review repair (`logs/repair/`)

**NOT RUN ON SILICON.** A review of lever D and this folder made three findings. All three were right
and are fixed here, on the host only. Every command is in `logs/repair/commands.txt`. No finding was
about the integration, so `retro3dfx-0108-int` stays `15a6742` and nothing was rebased or merged. The
fix is one commit on `retro3dfx-0108-defer`: `736d51c`, on `413c1b2`.

**1. Git ignored both build-log folders** (`logs/build/`, 4 files; `logs/defer/build/`, 12 files). The
line `build/` in `voodoo-cleanroom/.gitignore` matched them. A normal `git add` of `perf_1224` would have
committed none of them, while MD5SUMS listed all 16 and the tests read them.
- **The fix:** this folder's `.gitignore` is now `*.dll` and `!build/`.
- **The check:** `git check-ignore -v` now names only the DLLs. `git add --dry-run` of `perf_1224`
  lists 20 `/build/` paths, against 0 before: the 16 and `logs/repair/build/`'s 4. It lists no `.dll`.
- **The test** (`tests/python/test_icd_0108_int_source.py`, which pinned `.gitignore` to `*.dll` alone)
  now asserts `*.dll` and `!build/`. A new helper builds a scratch repo laid out as this one, with this
  checkout's `voodoo-cleanroom/.gitignore`, and asks git which files it ignores:
  - with the new lines, only the DLL;
  - with the old `*.dll` alone, `logs/build/` and `logs/defer/build/` too (the old value).
  - In this checkout, a build log is not ignored and a DLL is.
  Two `.gitignore` mutants (the old file, and `!build/` alone) are RED
  (`logs/repair/mutants/int_gitignore_mutants.txt`), and the file was put back md5-equal.

**2. glFlush did not make the held calls.**
- **The cause.** Mesa 6.2's `_mesa_Flush` (`main/context.c`) calls only `ctx->Driver.Flush`, and the
  driver set it to NULL. So with `RETROGL_DEFER` on, an eligible run's last calls stayed held after
  glFlush until the ICD's next Glide call. An application that draws to the front buffer, or draws and
  then idles, never saw them. glFinish was right already, because `fxDDFinish`'s `grFlush` is gated.
- **The fix (`736d51c`).** `fxDDFlush` makes what is held (`fxdf_flush_site(FXDF_K_FLUSH)` when
  `fxdf_n`) and makes no Glide call of its own; `Driver.Flush = fxDDFlush`. With the switch unset
  nothing is ever held, so it does nothing. `fxdefer.h`'s FXDF_K_FLUSH comment no longer says glFlush
  reaches `grFlush`.
- **The DLL `171734cf`.** It was a full build: 171 compile lines, as for `6ed90f9e`
  (`logs/repair/build/mesa_build_171734cf.log.gz`). It has `6ed90f9e`'s 195 named imports (`8a3216ff`)
  and 966 exports, and no SSE2. Its `fldcw`/`ldmxcsr` count is 604 in 58 functions, none more than
  `2a627af5` (`dllcheck_171734cf.txt`).
- **Against `6ed90f9e`.** One function is new, `_fxDDFlush`, and no function's code differs once
  addresses and constants are normalised (`fdiff_171734cf_vs_6ed90f9e.txt`). The one store that changed
  is a constant, so `driver_flush_store.txt` shows it raw: `fxSetupDDPointers` writes
  `movl $0x634b07f3,0x158(%ebx)` (`_fxDDFlush`) where `6ed90f9e` wrote `movl $0x0,0x158(%ebx)`. It also
  shows `_fxDDFlush`'s six instructions: test `fxdf_n`, return, or tail-call `fxdf_flush_site(7)`.

**3. Three paths no test reached:**
- the line's full store and its compaction;
- `fxdf_draw_ok` after the pipeline;
- the explicit make-current flush.

Five driver mutants of the reviewer's had passed all 28 sequences. The harness
(`tests/native/harness/icd_defer_real.c`) now has:
- **`fullstore`**, run at `RETROGL_DEFER=16384`, the clamp. It is one eligible draw of 400 triangles.
  Part A alternates triangles with one vertex past the right plane (a 4-vertex fan, 112 B, two copies)
  with inside ones (84 B, no copy). The line drains before the 256-vertex copy store is full, so
  `fxdf_compact` moves live copies and must re-point their held pointers. Part B is 200 triangles with
  two vertices out (84 B, two copies each). 195 calls hold the budget, with 390 copies, so the store
  overflows even after compaction and the FULL flush is taken.
  - It needed three designs. In the first, a third of the "clipped" triangles were not clipped
    (x + 1.2 stays inside at the left grid columns), and FULL was never reached. In the second,
    compaction ran only with nothing to move (vo 0). A debug copy of `fxtris.c` printing every push
    showed both, and the third compacts with vo 56, 24, 10, 6 and 2 and reaches FULL once.
- **`after_glflush`**: a deferring draw, `Driver.Flush` as `_mesa_Flush` calls it, then a probe, which
  is a violation if anything is still held.
- **`makecurrent_null`**: a deferring draw, `fxMesaMakeCurrent(NULL)`, which makes no Glide call, then
  the probe. It shows the explicit `fxdf_flush_ctx()` is needed, which `makecurrent` cannot: there the
  gated `grSstSelect` flushes anyway.
- **a `fxdf_draw_ok` probe** after every `fxRunPipeline` (a violation if it is not 0).
- **`VBSIZE` 2048** (was 1200), for `fullstore`'s 600 clip-made vertices. The 28 old sequences' streams
  are unchanged: 420 of 420 SEQ lines shared with `logs/defer/tests/icd_defer_real_runs.txt` have equal
  hash, events, tris and viol (`logs/repair/tests/old_sequences_unchanged.txt`).

`tests/python/test_icd_defer_real.py` now pins `736d51c` and builds `413c1b2` for the old value. It runs
`c16384` beside the other configurations. The test asserts every sequence's delay-line counters (holds,
drains, splits, eligible runs, copies, held at the end and each flush site) against values recorded from
`736d51c`, at 940 and at 16384, so a line that stops draining fails even where its stream is equal.

- **`pytest -v`: 390 passed** (`logs/repair/tests/pytest_defer_real.txt`). The run is
  `logs/repair/tests/icd_defer_real_runs.txt`: 31 sequences, 16 configurations at `736d51c`, 4 at
  `15a6742`, and 3 at `413c1b2`.
- **glFlush.** At `736d51c` `after_glflush` has `viol=0` and two FLUSH-site flushes. At `413c1b2`, the old
  value, it has `viol=2`, the first `glFlush left 1 call(s) held`, and no FLUSH-site flush. Against the
  recorded counters `413c1b2` differs in exactly two sequences: `after_glflush`, and `after_finish`,
  whose trailing glFlush makes one FLUSH-site flush there and two at `736d51c`.
- **`fullstore` at 16384:** 400 holds, 98 drained, 600 copies, one FULL flush. At 940 it drains 388 of
  401 and never fills the line. No other sequence is eligible at 16384.
- **Thirteen driver mutants fail**, each on its own sequences (`icd_defer_real_runs.txt`, end):

| mutant | what it breaks | config | how it is caught |
|---|---|---|---|
| `glflush_null` | `Driver.Flush` NULL again (`413c1b2`'s fault) | 940 | `after_glflush`: stream differs, viol 2 |
| `compact_noreloc` | `fxdf_compact` moves copies, not the pointers to them | 16384 | `fullstore`: stream differs |
| `no_full_flush` | no FULL flush: the call is made ahead of the held ones | 16384 | `fullstore`: stream differs, viol 123 |
| `draw_ok_kept` | `fxdf_draw_ok` left set after the run | 940 | `cva2`: viol 3 (the probe) |
| `no_drain` | the drain loop is `while (0)` | 16384 | `fullstore`: stream EQUAL, counters differ |
| `no_makecurrent_flush` | no `fxdf_flush_ctx()` in `fxMesaMakeCurrent` | 940 | `makecurrent_null`: viol 1 |
| the seven of D3 | as there | 940 | as there |

  `no_drain` is caught by the counters alone: a line that never drains makes the same calls in the
  same order, only later. It still fills and flushes.

`tests/python/test_icd_defer_source.py` now pins `736d51c`. It checks a chain of four commits and the DLL
`171734cf` (6,134 functions, 421,879 instructions, `_fxDDFlush` among them; the old value is `6ed90f9e`,
which passes the same rules without it). It also checks the runs log in `logs/repair/tests/`.

- **New check `check_glflush`:** `Driver.Flush` is `fxDDFlush`, which makes what is held and calls no
  Glide function, and `fxdefer.h` does not claim glFlush reaches `grFlush`. At `413c1b2` and `15a6742`
  it reports `Driver.Flush is set to ['NULL']`. `fxDDFinish` keeps its gated `grFlush` at both refs of
  the branch.
- **Two new planted faults** (the hook gone, and the hook calling `grFlush`). All 29 are caught
  (`logs/repair/tests/icd_defer_source.txt`). Against `logs/defer/tests/icd_defer_source.txt` the census
  is the same but for fxdd.c's line numbers (+14) and the glflush lines.
- **Pytest:** 50 passed (`logs/repair/tests/pytest_defer_source.txt`).
- **Its mutation check:** 59 RED (see "The mutation checks" below).

**The Wine probes on `171734cf`** (batch 5, `logs/repair/wine/batch5.sh`). The harnesses were batch 4's
`nv10s5_wine_knob.sh` and `tnlreuse_wine_knob.sh` (`logs/defer/knobs/`), copied verbatim. armref compares
the per-arm md5s (out-without-ICD and dump):

| run | switches | recorder | against | result |
|---|---|---|---|---|
| Y1, Y1t | none | strict | V1, V1t (`6ed90f9e`); the integration's R1, R5 | 42/42 and 9/9 equal to both |
| Y2, Y2t | 940 | FLAT | V2, V2t (`6ed90f9e`; V2 = W3, the integration, D5) | 42/42 and 9/9 equal |
| Y3, Y3t | 940 + `FX_PROFILE` | FLAT | V3, V3t | 42/42 and 9/9 equal |
| negative control | | | Y2 against R1 | 0/42 equal |

Each run's checker verdicts are batch 4's line for line. Y1 passes the three checkers. Y2 and Y3 fail
them as V2 and V3 do (the FLAT recorder). Y1t's tnlreuse verdict is V1t's pre-existing `d3on` FAILED.

**DOOM 3 1.3.1 demo1 on `171734cf`, runs 15 and 16** (`logs/repair/d3/`). These are runs 13 and 14's
configurations: ratio, 940, and 940 + `FX_PROFILE`, with batch 6ed90f9e's harness copy
(`logs/defer/d3/nv10s5_d3wine_defer.sh`) verbatim. A fresh scratch game copy was used; its tree md5s
are in `tree_md5.txt`, the key file's not recorded.

| run | DOOM 3 | S5's checker | `d3cmp` against the integration's run 1 | against 6ed90f9e's run |
|---|---|---|---|---|
| 15 | harness rc 0 | PASS | 69 fields, all within | run 13: all within |
| 16 | harness rc 0 | PASS | 69 fields, all within | run 14: all within |

- Negative control: run 15 against the integration's flat run 2 has 40 of 69 fields OUT.
- S4's checker fails both on kinds and totals, as before.
- Run 15's last totals line has 139,871 deferrals, against run 13's 139,867. Its flushes are pipe
  139,768, state 101 and swap 2, adding up to the deferrals, and its FLUSH site is 0: DOOM 3's demo
  never calls glFlush with anything held.
- **Keys:** 5 files with 0 hits per run (`keyscan_run15.txt`, `keyscan_run16.txt`). The traces were
  deleted at 18:43:04Z and 18:46:21Z (`traces.txt`). The scratch game copy was deleted at 18:47:17Z, and
  no container was left (`cleanup.txt`). No log has a `guid` line.

**The `.124` steps (`../defer124/`)** now name `171734cf`:
- the DLL table, `run_step.sh`, `defsum.py`, `checks/icdpick_def.py`, `checks/mkcells_def.py`,
  `checks/mksyn_def.py` and `tests/python/test_defer124_step.py`;
- the archive's `MD5SUMS` (`~/.retro-fleet/v5-builds/icd0108/`), which lists it.

The dry run ran again, in a scratch tree of `git archive 995ff447`: the same base as before, so the DLL
is the only change. It ended `DRY RUN OK` for both steps. Against the old outputs, the new
`dryrun_a.txt` and `dryrun_b.txt` differ only in four ways: the DLL's name and md5, the "copied in"
lines for the three DLLs (this tree had none), the scratch HOME's name, and the PID of a host process
the step's pre-check lists. The step's `MD5SUMS` was regenerated by its README's recipe (37 lines,
`md5sum -c --ignore-missing` passes). `test_defer124_step.py`: 16 passed in the scratch tree; in this
worktree 10 passed and 6 skipped loudly, as before.

**The mutation checks, again:**
- `test_defer124_step.py`: 30 RED, 0 not proven (`logs/repair/mutants/defer124_test_mutants.txt`). The
  scratch tree's step folder, 337 files, was identical before and after.
- `test_icd_defer_source.py`: **59 RED, 0 not proven** (`logs/repair/mutants/source_test_mutants.txt`,
  driver `logs/tools/defer_source_mutants_repair.py`). The 54 of D4 are there, plus five new ones:
  - `check_glflush` blinded, once for each of its two planted faults;
  - glFlush's test, run against each of those two faults;
  - the superseded `6ed90f9e` put in as the release.
  `glide3rec_gen.py` read `262b2884...` before and after.
- `test_icd_defer_real.py`: its 13 driver mutants are its own mutation check (above).
- `test_icd_0108_int_source.py` (its `.gitignore` check changed): the integration phase's driver, run
  from a copy (`logs/repair/mutants/py_mutants_0108_repair.py`, output beside it), gives **55 mutants,
  55 killed**, the M0 control passing, and every test killed. `logs/mutation/` keeps the integration's
  own run. Its in-checkout `git check-ignore` runs only when the folder is inside the checkout, since
  the driver's M0 control reads a copy of the folder elsewhere. Plus the two `.gitignore` mutants above.

## Keys

DOOM 3's `base/doomkey` is the CD key file. It was handled as follows:

- It was never printed, never copied out of the scratch game copy, and never committed. The same
  applies to the `xpkey` file and every `.pk4`.
- Both traces and four logs of each run were key-scanned before the traces were deleted
  (`logs/d3/keyscan_trace*.txt`: 5 files, 0 hits each). The scanner is S0e's `keyscan_s0e.py`, which
  reports counts only.
- Run 1's trace was deleted at 10:04:11Z and run 2's after its checks.
- The scratch game copy was deleted at 2026-12-24T10:07:58Z. No container was left (`logs/d3/cleanup.txt`).
- `logs/keyscan.txt` holds the scans of this folder and of the new test file, the last one run after
  everything else was final.
- Lever D's DOOM 3 runs 11-14 were handled the same way (section D6): every trace and four logs of each
  run key-scanned, 5 files and 0 hits each (`logs/defer/d3/keyscan_run1*.txt`); the traces deleted at
  13:10:13Z, 13:14:32Z, 13:42:12Z and 13:45:30Z; the scratch game copy deleted at 13:51:15Z, with no
  container left (`logs/defer/d3/cleanup.txt`).
- `logs/defer/keyscan.txt` holds lever D's last scan: this folder, `../defer124/` and lever D's four test
  files and harness, run after everything else was final.
- The review repair's DOOM 3 runs 15 and 16 were handled the same way (section D9): 5 files and 0 hits
  each (`logs/repair/d3/keyscan_run1{5,6}.txt`); the traces deleted at 18:43:04Z and 18:46:21Z; the
  scratch game copy deleted at 18:47:17Z, with no container left (`logs/repair/d3/cleanup.txt`).
  `logs/repair/keyscan.txt` is the repair's last scan of this folder, `../defer124/` and the changed
  test files and harness, run after everything else was final.

## What this does not show

- Nothing ran on silicon. There is no `.124` gate for this DLL (lever D's steps in `../defer124/` run
  0.1.108-defer, not `2a627af5`), no frame rate and no picture.
- The unset `retrogl.log` is not byte-equal to 0.1.106's apart from the tag: it has the NV10 line's two
  unset-mode lines, the same delta S5 has over 0.1.105 (section "4a").
- DOOM 3 was compared by its checkers and decision counts, not draw for draw (sections "4b" and
  "4d").
- `tnlreuse_wine.sh` reports FAILED on 0.1.105, 0.1.106 and the merge alike, and that was not
  investigated (section "4a").
- The existing tests are unchanged. The integration ref is checked beside their refs in the new file.
- One neighbouring test fails, before this phase and after it alike:
  `test_nv10_trace.py::test_harness_copy_makes_the_tree_a_run_accepts` still pins DOOM 3 1.3's exe.
- For lever D, see section D8.

## Files

- `README.md`: this file.
- `MD5SUMS`: over every committed file here.
- `.gitignore`: `*.dll`, and `!build/`, which takes back the `build/` line of `voodoo-cleanroom/.gitignore`
  for the three build-log folders here (section D9, finding 1).
- `logs/commands.txt`: every command, in order.
- `logs/build/`:
  - `b1_30e2152.txt`: step 2, the build tree;
  - `m1_15a6742.txt`: the merge's build and the DLL checks;
  - `imports_8a3216ff.txt` and `exports_caba8641.txt`: the lists.
- `logs/merge/merge.txt`.
- `logs/layout.txt`.
- `logs/wine/`:
  - `R1`, `R2`, `R4`-`R8` `.log` / `.start` / `.end` (R7 has no start or end file);
  - `arms_md5.txt`: every arm's out, out-without-ICD and dump md5, and the tag its ICD line names;
  - `cmp_*.txt`, `logdelta.txt` and `extstr.txt`;
  - `gen/`: the harness copies' exact edits.
- `logs/d3/`: both runs' check, checker, run, harness, retrogl and qconsole logs, the batch scripts,
  the copy and tree records, the key scans, the trace records and the cleanup.
- `logs/tools/`: the scripts these logs came from.
- `logs/tests/`:
  - `python.txt`: the test runs;
  - `quality_harnesses.txt`: the four 0.1.106-quality harnesses' values;
  - `pins.txt`: every pin's md5 at the four refs;
  - `before.txt`: the 18 neighbouring files before this phase.
- `logs/mutation/`.
- `logs/keyscan.txt`.
- `logs/defer/`, lever D's (section "Lever D"):
  - `commands.txt`: every command of the phase, in order;
  - `build/`: the build logs, `dllcheck`, `fdiff`, `pecmp` and its negative controls, the import check,
    the warnings and the Mesa build log (`.gz`);
  - `wine/`: batches 1 and 4 (W1-W7, V1-V3 and their twins): the scripts, `.log` / `.start` / `.end`,
    `arms_md5*.txt`, `cmp_*.txt`, `armref_*.txt` and the harness copies' edits (`gen_*.txt`);
  - `debug/`: the debug build's probes X1, X2 and M1 and their twins, the check lines, and the
    superseded batch 2;
  - `knobs/`: K1-K3 and their twins, `knob_*.txt` with the negative controls, and the scripts;
  - `d3/`: runs 11-14, each with its `retrogl.log`, `qconsole.log`, run script and checker results,
    the `d3cmp` comparisons, the batch scripts, the copy and tree records, the key scans, the trace
    records and the cleanup;
  - `tests/`: the harness runs, the source census and the three pytest logs;
  - `mutants/`: the three mutation checks;
  - `keyscan.txt`.
- `logs/tools/`: also lever D's own scripts: `defercmp.py`, `armref.py`, `knobcmp.py`, `d3cmp.py`,
  `pecmp.py`, `fdiff2.py`, `defer_source_mutants.py`, `defer124_test_mutants.py` and
  `glide3rec_flat_mutants.py`, and the repair's `defer_source_mutants_repair.py`.
- `logs/repair/`, the review repair's (section D9):
  - `commands.txt`: every command of the repair, in order;
  - `build/`: `dllcheck_171734cf.txt`, `fdiff_171734cf_vs_6ed90f9e.txt`, `driver_flush_store.txt` and the
    Mesa build log (`.gz`);
  - `tests/`: the harness run, the source census, the two pytest logs, `old_sequences_unchanged.txt` and
    `final_runs.txt`;
  - `wine/`: batch 5 (Y1-Y3 and their twins): the script, `.log` / `.start` / `.end`, `arms_md5_batch5.txt`
    and `armref_*.txt`;
  - `d3/`: runs 15 and 16 as `logs/defer/d3/` has 13 and 14, with the `d3cmp` comparisons;
  - `mutants/`: the two mutation checks run again;
  - `keyscan.txt`.
