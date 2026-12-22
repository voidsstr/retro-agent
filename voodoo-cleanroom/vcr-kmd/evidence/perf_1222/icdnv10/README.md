# ICD 0.1.107-nv10, NV10 stage S1: `GL_NV_register_combiners` state behind `RETROGL_NV10`

Clean-room lane. This is our MesaFX ICD fork `retro3dfx-gl`; the target is DOOM 3's NV10 back end on the
Voodoo 5 6000 in `.124`. Date: 2026-12-22.

**Host and Wine only. Nothing here ran on silicon.** No fleet box was contacted, nothing was
pushed, and nothing in retro-agent was committed. The built DLL sits in this folder and must never
be committed.

- Design: `voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md`. Section 7 row S1 is the
  contract; the detail is in sections 5.1-5.5 and Appendix A.
- S1 in one line: core state, the 13 entry points, enable, get, attrib, dlist and the errors, with
  the extension gated. There is no classifier yet, so every draw under combiners takes the defined
  fallback of section 5.5.
- `s0abc/` in this folder belongs to the S0a-S0c track (the retail fixture, `nvref.h`, the specular
  model). It is not this step's. `README.md`, `MD5SUMS`, `logs/` and the DLL are this step's.

**Reviewed** (adversarial review, 2026-12-22, verdict "fix": one major, two minor and three nit
findings, F1-F6). Every finding held when checked again.
- F1 was a real ICD defect: `COLOR_SUM_CLAMP_NV` started FALSE, and the spec says TRUE. It is
  fixed in **`ab396af`**.
- F6 was a wrong comment, fixed in `638ce20`. F2-F5 were gaps in the tests, now closed.
- One more ICD defect, which the review did not name: `NUM_GENERAL_COMBINERS_NV` given as the float
  0.49999997 was accepted as 1, where it rounds to 0 and must raise `INVALID_VALUE`. It is fixed
  in **`cff1231`**.
- The DLL is rebuilt from `cff1231`: **`3451e92b`**. The first build, `d4048c97`, is removed from
  this folder.

See [The review](#the-review-2026-12-22-what-it-found-and-what-changed).

## The review (2026-12-22): what it found and what changed

The review's verdict was "fix". For each finding: what was checked, what changed, the test that
fails on the reviewed code and passes now, and the mutants that prove that test.

- **F1, major: confirmed. `COLOR_SUM_CLAMP_NV` started FALSE.** The spec's New State table gives
  it the initial value True; `fxnv_init` set 0.
  - **Fixed in `ab396af`** (`fxnv10.h`: the value and its comment). In the DLL it is one
    instruction in `__mesa_nvcombine_install`, where `fxnv_init` is inlined: `movl $0x0` became
    `movl $0x1` (`logs/build.txt`).
  - **Tests.** The native `the_initial_state_is_the_specs_table` now wants 1, read directly and
    through the modelled `glGetBooleanv`, and asserts that the reviewed init read 0. The Wine
    probe's `SAFE` line (every query before any combiner call) now wants `clamp=1/0` in all six
    advertised modes.
  - **Old against new.** The new native test fails on `bfda3c6`'s header in 4 tests (the clamp,
    and the rounding below), and the reviewed test fails on `cff1231`'s header in 3, where it
    pinned the old value (`logs/review/native_newtest_on_bfda3c6_header.txt`,
    `native_reviewedtest_on_cff1231_header.txt`). The new probe and checker fail the reviewed DLL,
    `d4048c97`, in every advertised mode, on this and the rounding and on nothing else
    (`logs/review/wine_newchecker_on_d4048c97.txt`).
  - **Mutants killed:** N37 (native), W19 and W20 (Wine), and the reviewer's R1 re-anchored.
- **F2, minor: confirmed. The test's model of Push/PopAttrib was not Mesa's.** The code was right,
  but the native test restored in its own order and never popped `GL_TEXTURE_BIT` alone, so the
  reviewer's R6 (a restore that keeps the current enable) survived.
  - **The model now follows `attrib.c`.** PushAttrib prepends its nodes: ENABLE, then TEXTURE,
    then the NV node. PopAttrib walks from the head, so the NV node is restored first
    (`fxnv_restore` with commit 0, the flush, commit 1) and `pop_enable_group` runs last.
  - A `GL_TEXTURE_BIT|GL_ENABLE_BIT` pop after a program change and a disable bumps the serial
    once and flushes once.
  - A `GL_TEXTURE_BIT` pop alone brings the enable back too: the spec lists it under
    "texture/enable". The Wine probe gained the same check, `pop texture only`.
  - **Mutants killed:** N44 (the reviewer's R6) and W21.
- **F3, minor: confirmed. Three spec errors had no test row.** These are FOG with ALPHA usage on
  the alpha portion, and final G given `E_TIMES_F` or `SPARE0_PLUS_SECONDARY` (each
  `INVALID_OPERATION`). The code was right.
  - **Tests.** Three rows were added to the native error table (60 rows). The Wine probe checks
    the same three and that G is left unchanged.
  - **A cross-check against S0b's reference.** `fxnv10_h_agrees_with_s0bs_reference` runs the same
    calls through `fxnv10.h` and through `tests/native/nvref.h` and compares every answer and
    every state. That file is the S0a-S0c track's, md5 `dd1c062b89eaf21083c26da6e5800256` when
    this ran. The two differ only where they choose differently on purpose (section 10, item 9),
    and the cross-check leaves exactly those out. Without `nvref.h` it prints NOT RUN, checks
    nothing and passes, and the other 13 tests run as before
    (`logs/review/native_without_nvref.txt`).
  - **Mutants killed:** N38, N39 and N40 (the reviewer's R2, m21 and R7) and W22.
- **F4, nit: confirmed. The python test checked the start of the S1 conversion only.** In
  `fxCheckIsInHardware` (`fxtris.c`) it pinned the block's first statements, so
  `newfallback = 0;` was unpinned. The reviewer's Q6 (a converted fallback still taken: swrast
  under combiners) survived.
  - **Test.** The whole block is pinned, and so is the `fxMesa->fallback = newfallback;` that
    takes its result.
  - **Mutants killed:** P27 (Q6), P28 and P29. The reviewed test lets Q6 and P28 survive
    (`logs/review/py_old_new.txt`, part A).
- **F5, nit: confirmed. Three getters were untested.** `cdDot` and `muxSum` read back as given
  (the reviewer's R3 and R4) and a `COLOR_SUM_CLAMP_NV` getter that answers the enable (R5) all
  survived. The code was right.
  - **Tests.** `getters_round_trip` covers all three. The Wine probe gained `clamp=0 under
    combiners` and `out dots and mux read 1`.
  - **Mutants killed:** N41, N42, N43 and W24.
- **F6, nit: confirmed. The zero setup's comment was wrong.** It said "(A + B) * C + D with every
  operand zero, C not inverted: 0". The colour combine passes the iterated RGB (A = ITRGB, C = 1 -
  0), which is never written, because the draw's mask writes no R, G or B. Only alpha is 0. This
  README's section 3 said the same wrong thing. The code was right.
  - **Fixed in `638ce20`**, comments only. The python test checks that the code is unchanged.
  - **Test.** `test_the_s1_zero_setup_says_what_each_combine_gives` pins the three comments, each
    before its call, and states `bfda3c6`'s single comment as the old one.
  - **Mutants killed:** P30-P33. On `bfda3c6`, the new test fails in this test and in no other
    (`logs/review/py_old_new.txt`, part C).
- **One more, not a review finding: a float `NUM_GENERAL_COMBINERS_NV` rounded wrongly at one
  value.** `fxnv_round_count` was `(int) (v + 0.5f)`. For v = 0x1.fffffep-2 (0.49999997) the sum
  rounds to 1.0f in float, so it answered 1 and the call was accepted. GL rounds a float given for
  an integer parameter to the nearest integer, which is 0 here, and 0 is `INVALID_VALUE`.
  - **Fixed in `cff1231`.** The function truncates, then rounds on the float itself (halves away
    from zero).
  - **Proof.** `logs/review/roundcount_exhaustive.{py,txt}` runs all 2^32 float bit patterns: the
    new function equals exact rounding everywhere, and the old one is wrong at exactly two,
    0x1.fffffep-2 and its negative.
  - **Tests.** In the native `num_general_two_is_accepted_three_rejected`, `nextafterf(0.5f, 0)`
    is `INVALID_VALUE` and changes nothing; the reviewed rounding answered 1. The cross-check's
    sweep of 60,021 floats agrees with `nvref.h` everywhere, and the reviewed rounding would
    differ at that one value. The Wine probe gained `num.f=0.49999997 INVALID_VALUE` and `...
    changed nothing`.
  - **Mutants killed:** N45-N47, W23, and the reviewer's R12 (truncation) re-anchored.
- **Rebuilt.** The DLL was rebuilt from `cff1231`: `3451e92b` replaces `d4048c97`. Only two
  functions differ between them, the two above (`logs/build.txt`). Imports, exports, warnings and
  SSE2 are unchanged, and the Wine smoke passes on it.
- **The reviewer's own native mutants, rerun on the new test.** 16 are killed. R8 and R13 survive,
  as designed: they are the controls C1 and C2 (section 9). R1 and R12 cannot apply, because their
  anchors are the two lines the fixes replaced; re-anchored with the same intent, both are killed
  (`logs/review/reviewer_native_mutants_rerun.txt`). On the reviewed test 8 survived: R2-R8 and
  R13.

## 1. The fork

| | |
|---|---|
| worktree | `voodoo-cleanroom/build/cand-nv10/build/retro3dfx-gl` (gitignored), a `git worktree` of the shared clone `voodoo-cleanroom/build/retro3dfx-gl` |
| branch | `retro3dfx-0107-nv10`, **not pushed** |
| base | `b42ed8d` = `retro3dfx-0105`, ICD 0.1.105's build tag |
| head | `cff1231c2bfc342711e9a413a3587c18b22ef056`. The build tag is `bfda3c6`; the review's three fixes sit after it |
| change | 18 files, +1776 / -3 (`logs/build.txt`) |
| shared clone | left on `retro3dfx-0105-texround` `088f007`, with no local changes (checked after every step) |

| commit | what |
|---|---|
| `6dbb0bc` | `drivers/glide/fxnv10.h`, new, MIT, pure C (752 lines here, 777 at the head). It holds the state (`struct fxnv_state`, 452 bytes, its serial last), the spec's initial state, every setter's validation with a `commit`/`changed` pair, the getters, Push/Pop helpers (`fxnv_same`, `fxnv_restore`), the constant clamp, the `RETROGL_NV10` words, the scope rule and the S1 fallback rules. The native test runs this header. |
| `f48f18b` | `main/nvcombine.c` + `.h`, new, MIT. These are the 13 entry points (Appendix A); `_mesa_nvcombine_get`; `_mesa_nvcombine_install` (Exec + Save); and display lists (4 new opcodes, getters run at once). It also adds `GLcontext.NVCombine` as the **last** member (`mtypes.h`), the extension's row **OFF** (`extensions.c`) and the `sources` entry. |
| `9a658bc` | `enable.c` (set-enable and `IsEnabled`), `get.c` (all four forms: `REGISTER_COMBINERS_NV`, `NUM_GENERAL_COMBINERS_NV`, `COLOR_SUM_CLAMP_NV`, `CONSTANT_COLOR0/1_NV`, `MAX_GENERAL_COMBINERS_NV`) and `attrib.c` (the enable with `GL_ENABLE_BIT` and `GL_TEXTURE_BIT`, the whole state with `GL_TEXTURE_BIT`). |
| `0a13b3c` | `RETROGL_NV10` is read once in `fxDoom3ReadSwitches`. The entry points are installed only when it names a mode; the extension is enabled only in `RETROGL_EMULATE`'s scope with cube maps and DOT3. Also the `nv10: mode <m>, scope <exe>` log line and the `fxcaps.h` markers. |
| `2691858` | The S1 fallback: a draw under combiners that writes R, G or B is dropped; any other draw is drawn untextured with source alpha 0 (`FXD3S_NV_ZERO`). A software-fallback bit under combiners is converted, never taken. Also the `nv10 totals:` line. |
| `bfda3c6` | `fxdd.c`: the build tag `[voodoo-cleanroom 0.1.107-nv10]`. The first DLL, `d4048c97`, was built from this commit; it is withdrawn. |
| `ab396af` | Review F1: `fxnv_init` starts `COLOR_SUM_CLAMP_NV` TRUE, as the spec's New State table says (`fxnv10.h`). |
| `638ce20` | Review F6: the comments in `fxSetupTextureNvZero_NoLock` say what each combine gives (`fxsetup.c`, comments only). |
| `cff1231` | `fxnv_round_count` rounds a float `NUM_GENERAL_COMBINERS_NV` on the float itself, so 0.49999997 is 0 and `INVALID_VALUE` (`fxnv10.h`). The DLL, `3451e92b`, is built from this commit. |

**Licence.** The new files carry the MIT permission notice and no GPL text. `test_icd_nv10_source.py`
checks this, and mutant P26 proves the check. DOOM 3's source was not opened.

## 2. The switch, the scope, the log

| `RETROGL_NV10` | S1 |
|---|---|
| unset, `0`, `off`, an unknown word | Nothing is installed: the 13 dispatch slots stay Mesa's no-op, as in 0.1.105. An unknown word is logged as unknown. |
| `flat`, `ratio`, `fold`, `nospec`, `1`, `on` | The 13 entry points are installed. The extension is advertised when in scope. Every mode is the same S1 behaviour, advertised plus fallback, until S4/S5 give the modes their meaning. |

- **Scope.** The extension is advertised only when all three hold:
  - `fxem_scope` holds (the process is in `RETROGL_EMULATE`'s scope);
  - `ARB_texture_cube_map` is on (`RETROGL_CUBEMAP`);
  - `ARB_texture_env_dot3` is on (`RETROGL_DOT3`; this needs the combine extension, so never on a
    Voodoo 3).
- **Installed but not advertised.** Every one of the 13 calls raises `GL_INVALID_OPERATION` and
  changes nothing (section 5.3's last row).
- **Logs** (from the Wine run, `C:\retrogl.log`):
  - unset: `nv10: mode 0, scope nv10_probe.exe (in RETROGL_EMULATE's scope) - GL_NV_register_combiners not advertised, none of its entry points installed (0.1.105) (fxnv10.h)`
  - `flat`: `nv10: mode flat, scope nv10_probe.exe (in RETROGL_EMULATE's scope) - GL_NV_register_combiners ADVERTISED. S1, no classifier yet: ...`
  - out of scope: `... not advertised (out of scope); its entry points raise GL_INVALID_OPERATION`
  - unknown word: `nv10: mode 0 [unknown value: 0 applies], ...`
  - at exit, only where the extension was advertised: `nv10 totals: RETROGL_NV10=flat (S1, no classifier) - unknown: 8 combiner state(s) drawn with source alpha 0, 8 draw(s) dropped (they write R, G or B); soft 1 (...; 0 of those draws dropped)`
- **Markers** in `fxcaps.h`: `RETROGL_CAP:RETROGL_NV10=0|flat|ratio|fold|nospec` and
  `RETROGL_DEFAULT:RETROGL_NV10=0`.

## 3. The S1 fallback (section 5.5, without a classifier)

1. **`fx_check_IsInHardware` (`fxdd.c`).** The NV block sits where section 5.4 puts the matcher:
   after the render-mode and stencil tests, and in place of the cube/DOT3 classification (an
   `if`/`else` around it).
   - If the colour mask writes R, G or B, the draw is dropped: `FXD3S_SKIP`, `FXD3_WHY_NV_UNKNOWN`,
     counted `fxnv_unknown`.
   - Otherwise the draw is `FXD3S_NV_ZERO`. It still passes the frame-buffer tests and skips the
     texture tests.
2. **`fxCheckIsInHardware` (`fxtris.c`).** Any software-fallback bit that remains under combiners
   is converted, never taken, because swrast has no combiners. The one exception is
   `FX_FALLBACK_RENDER_MODE`: feedback and select draw no fragments. The conversion is a drop if
   the mask writes R, G or B (`FXD3_WHY_NV_SOFT`, counted `fxnv_softdrop`), else `FXD3S_NV_ZERO`.
   Each conversion is counted `fxnv_soft`.
3. **`fxSetupTextureNvZero_NoLock` (`fxsetup.c`).** The colour combine passes the iterated RGB,
   which is never written (the draw's mask writes no R, G or B). The alpha combine is all zero,
   so source alpha is 0. Until the review (F6), this line and the code's comment said "iterated
   RGB times zero". The code was always as described here.
   - On a board with the combine extension it uses the `*Ext` calls; otherwise the classic calls.
   - Under the game's own blend this gives 0 for ONE,ZERO, for DST_ALPHA,ZERO and for
     DST_ALPHA,SRC_ALPHA, so the light adds nothing.
   - `fxChooseVertexState` (`fxvb.c`) treats `FXD3S_NV_ZERO` like `FXD3S_DOT3V`: untextured, no
     texture coordinates emitted.
4. **The totals line** gives the S1 counts only. `fxnv_zero` counts state validations, not draws.

## 4. `RETROGL_NV10` unset is 0.1.105

**Why nothing new can happen with the switch unset:**
- `fxnv10_installs(FXNV_OFF)` is false, so `_mesa_nvcombine_install` never runs. The 13 slots keep
  `generic_noop`: no error, nothing changes, as in 0.1.105.
- The extension's row is OFF. This driver never calls `_mesa_enable_sw_extensions` or
  `_mesa_enable_1_3_extensions`; only x11, gdi, ggi and osmesa do. So the flag stays 0.
- `glEnable`, `glIsEnabled` and the four `glGet` forms check the flag first. Off, they raise
  0.1.105's `INVALID_ENUM`, with the same text, and write nothing.
- `GLcontext` is calloc'd, so `NVCombine.enabled` is 0. Every new per-validation test is
  therefore false.

**Measured.** Under Wine, over the recording fake Glide (`logs/wine/results.txt`):

| comparison | what was equal |
|---|---|
| unset (u) vs 0.1.105 (r) | the extension string byte for byte (1432 bytes, 61 names); 8 steps and 367 draws, with equal vertex hashes, equal state hashes and every per-draw Glide state line |
| out of scope (uo/ro) | as above: 1364 bytes, 203 draws |
| Voodoo 3 board (u3/r3) | as above: 1062 bytes, 208 draws |
| `flat` given to 0.1.105 (u/rf) | as above |
| `0`, `off`, `bogus` (n0, noff, nbad) | each equals unset |
| `retrogl.log` vs 0.1.105's | equal (64/60/62/64 lines) once the `nv10` line, the NV10 caps markers, pids, handles and addresses are taken out |
| the DLL against 0.1.105's | the same 195 imports (GDI32 17, KERNEL32 43, msvcrt 52, USER32 16, glide3x 67), the same 966 exports, no SSE2 (`logs/build.txt`) |

**What is still new on those paths (honest list).** These are executed with the switch unset, are
always false there, and change no behaviour. `test_icd_nv10_source.py`'s `NVREFS` pins each per
function.
- `fx_check_IsInHardware`: one `NVCombine.enabled` test and one `d3state == FXD3S_NV_ZERO` compare.
- `fxCheckIsInHardware`: one `else if (NVCombine.enabled)`.
- `fxSetupTexture_NoLock`: one compare.
- `fxChooseVertexState`: one `||` compare.
- `fxRunPipeline`: two compares in the skip-reason chain, reached only on a skipped draw.
- `PushAttrib`: a byte store (`RegisterCombiners`) and a flag test. `pop_enable_group`: one flag
  test.
- New case labels in the enable, `IsEnabled`, four Get, `PopAttrib` and `execute_list` switches.
- Layout:
  - the display-list opcodes after the insertion point move by 4;
  - `GLcontext` grows by 452 bytes, at its end;
  - `gl_extensions` members after `NV_point_sprite` move by one byte;
  - `gl_enable_attrib` grows by one byte.
- At load: one more `getenv` and its parse. At context creation: the `nv10:` log line. The `caps:`
  line gains the NV10 markers.

None of this runs per vertex. The task's literal "no new code on any path a game reaches" is
therefore met in behaviour only (see section 10).

## 5. The build

```
cd voodoo-cleanroom/build/cand-nv10 && MESA_LOG=$PWD/mesa.log DRVSUFFIX=-nv10 bash build-mesafx-retail.sh
```

- **Script.** `build-mesafx-retail.sh` is cand-quality's, paths aside. It runs `make clean` and
  then the retail build that links the AmigaMerlin glide3x import lib.
- **Flags** for every file: `-Wall -O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse`.
- **Output.** Rebuilt from `cff1231` after the review:
  `cand-nv10/out/opengl32_retail_v0.1.107-nv10.dll`, 2,961,916 bytes, md5
  `3451e92b4f4d5f73b2e266a05eb8fe4d`. `GL_VERSION` is `1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.107-nv10]`.
  That tree's `.buildnum` was set back first, so the rebuild carries the first build's version.
- **Copy here.** `opengl32_retail_v0.1.107-nv10_3451e92b.dll`, the same bytes. Never commit it.
- **Withdrawn: the first build, `d4048c97`** (built from `bfda3c6`), is removed from this folder.
  - The rebuild differs from it in two functions only, both where `fxnv10.h` is inlined:
    `__mesa_nvcombine_install` (the clamp's initial value, one instruction) and `_nvc_param`
    (`fxnv_round_count`, 190 to 196 instructions).
  - The fixes add no import, no export, no warning and no SSE2: 195 imports and 966 exports, as
    0.1.105's.
- **Warnings.** 543, against 0.1.105's 543 built by the same script. The (file, message) lists,
  with line:column removed, are identical, so the build adds 0 warnings. `main/nvcombine.c` has
  none.
- **The build was then undone in the worktree.** The make touched 160 tracked files and left 5 new
  `.o`. Only my worktree was restored: the 160 checked out, the 5 removed. Its `git status` is
  empty. The shared clone was never built.

## 6. The new tests

| test | count | what it checks |
|---|---|---|
| `tests/native/test_icd_nv10_state.c` | 14 | Runs the true `fxnv10.h` when the checkout's clone has it, else `tests/native/fxnv10_pin.h` (the branch's `fxnv10.h` byte for byte). Covers each spec error with nothing changed; "2 accepted, 3 rejected"; the edges the spec allows; a no-change call returning before any flush; constants clamped to [0, 1] (NaN and -0 to 0); getters round-tripping; push and pop (serial + 1, constants, NUM, clamp); the switch's words; the scope rule; S1's fallback and conversion; the exe name. Since the review: the clamp starting TRUE (F1); a float `NUM` rounded on the float, so 0.49999997 is `INVALID_VALUE`; push and pop in `attrib.c`'s order, including a `GL_TEXTURE_BIT` pop alone (F2); the three spec errors F3 found untested; dots and mux read back as 1, and the clamp's getter (F5); and a cross-check against S0b's `nvref.h` when that file is present (F3). **Old values:** 0.1.105, where the extension is absent, its slots are no-ops, and the pnames are `INVALID_ENUM`. Where 0.1.105 has nothing to compare, the buggy reading the design rejects (a literal limit that refuses 2, unclamped constants, a flush per call, a pop that rewinds the serial, swrast under combiners). For the review's fixes, the reviewed build's own values (`bfda3c6`: the clamp 0, 0.49999997 accepted as 1). |
| `tests/python/test_icd_nv10_source.py` | 14 | Reads the commits from any clone that has them and skips loudly without them. Checks that each commit changes what it says and nothing else, the review's three included (`ab396af` one value, `638ce20` comments only, `cff1231` one function); that the pin equals the fork's header and the new files are MIT; that every new reference sits where it is pinned; that the extension and the entry points are enabled only by the switch; that each entry point checks the extension first and a no-change call returns before the flush; that the code a game reaches tests only what the switch alone can set, with the whole S1 conversion block and the statement that takes its result pinned (F4); the zero setup, and its comments (F6); that the switch is read once and its markers are words it reads; the SSE2 scanner; the DLL's build tag, log line and lack of SSE2; that the DLL imports and exports what 0.1.105's does; and that this folder matches `MD5SUMS`. |
| `voodoo-cleanroom/tools/nv10_wine.sh` + `tools/nv10_probe.c` | 22 arms | The real DLL under Wine 8 (`retro-wine:bookworm`), over `tools/glide3rec_gen.py`'s recording fake glide3x. Arms: u, f, n1, non, nratio, nfold, nnospec, n0, noff, nbad, uo, fo, uc, fc, ud, fd, u3, f3, and 0.1.105's r, rf, ro, r3. See section 7. |

## 7. The Wine smoke

Command:
```
bash voodoo-cleanroom/tools/nv10_wine.sh <this DLL> <outdir> voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll
```
Result, on the rebuilt DLL `3451e92b`: **`RESULT: PASS`, rc 0** (`logs/wine/results.txt`, `run.log`,
and every arm's `.out` and `.icdlog`; the binaries it ran are listed by md5 in
`logs/wine/binaries.md5`). The first build's run, with the 55 checks of the time, also passed.

- **Phase A, before any combiner call.** f and the five other modes equal u: 8 steps, 367 draws.
- **Phase B, the probe's version of DOOM 3's passes in section 2's GL state.**
  - Sequences: A, P1, P2, P3 (modulate, inverse, ignore), P4 and P5, plus the translucent list's
    P1-P5. All 16 `SEQ` lines report `err=0`.
  - All 13 names resolve: `wglGetProcAddress` matches the driver's export (`PROCS 13/13`).
  - All 64 `CHECK`s pass: setter forms, getters, every spec error, `NUM` 2/3, Begin/End,
    Push/PopAttrib and display lists. The review added nine:
    - the clamp read back 0 under combiners once set to 0 (F5);
    - `NUM` from 0.49999997 is `INVALID_VALUE`, and changes nothing;
    - the dots and the mux read back as 1 (F5);
    - FOG with ALPHA usage on the alpha portion; final G given `E_TIMES_F`, and given
      `SPARE0_PLUS_SECONDARY` (each `INVALID_OPERATION`), and G unchanged after them (F3);
    - a `GL_TEXTURE_BIT` pop alone brings back both the program and the enable (F2).
  - The `SAFE` line, every query before any combiner call, reads `clamp=1/0` in all six
    advertised modes: the spec's TRUE, no error (F1). The reviewed DLL `d4048c97` reads `clamp=0/0`.
    The new probe and checker fail it in all six modes on exactly that line and on `NUM`
    0.49999997 (`logs/review/wine_newchecker_on_d4048c97.txt`).
  - Drawn with source alpha 0: A, P1, P2 bump.L and P4 bump.H, their translucent forms, and an
    alpha-only unknown program.
  - No draw added: every RGB pass (P3, P5 and the RGB unknown) and feedback.
  - The ICD's totals line agrees: 8 drawn with source alpha 0, 8 dropped, soft 1 (0 dropped).
- **Set but not advertised** (fo out of scope, fc no cube maps, fd no DOT3, f3 Voodoo 3): the
  string and every draw equal unset's. All 13 entry points raise `GL_INVALID_OPERATION` and write
  nothing.
- **Every mode is S1's.** n1, non, nratio, nfold and nnospec each equal f: 28 steps, 837 draws.
- **Not kept:** the per-draw dumps (22 files, 4.1 MB). Their md5, line count and size are in
  `logs/wine/dumps.md5`, and a rerun makes them again.

## 8. Test runs

Native tests were built as `run_all.sh` builds them: `gcc -std=c11 -O0 -g -Wall -I tests/native -I
tests/native/stubs <test> -lm`. Python: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest
tests/python/test_icd*.py -p no:cacheprovider -q -rfEs`. That is every `test_icd*.py` (45 files)
and every `tests/native/test_icd_*.c` (20).

Run again after the review, with this folder's files frozen while the suites ran:

| run | the ICD clone | native | python |
|---|---|---|---|
| in tree | the shared clone, `088f007` | 20 binaries, 252/252, 0 warnings (`test_icd_nv10_state` on the pin, its cross-check run) | 944: 943 passed, 0 failed, 1 skipped |
| control root (a scratch copy of `tests/`) | the shared clone, `088f007` | identical | identical: 0 tests differ |
| candidate root (the same copy) | this branch, `cff1231` | 20 binaries, 252/252, 0 warnings (`test_icd_nv10_state` on the true source) | 944: 935 passed, **8 failed**, 1 skipped |
| candidate root + the expected changes below | `cff1231` | - | 944: 942 passed, 1 failed (the build tag), 1 skipped |

- **The counts against the first round.** That round had 251 native tests and 943 python: 941
  passed and 2 skipped in the tree, and the same 8 candidate failures. The review added one native
  test (the cross-check) and one python test (the F6 comments). The second skip of the first
  round, the `MD5SUMS` check before that file existed, is gone: the check now runs and passes.
- **The one skip** is in every run: `test_icd_caps_source.py:329` (330 with the expected
  changes). The checkout reads its own `retro3dfx-gl` clone, not the main tree's, so it does not
  check whether the main tree's clone is past the pending pin.
- **The cross-check, in both runs:** 8,187,192 validation calls with 4 units, 0 differ. With 2
  units, 33,364 differ, and every one is a `TEXTURE2`/`TEXTURE3` this header refuses on purpose.
  `NUM_GENERAL_COMBINERS_NV` over 60,021 floats: 0 differ. The reviewed rounding would differ at
  one, 0x1.fffffep-2.
- **The 8 candidate failures are the same 8 as the first round's**, and the expected changes turn
  7 of them into passes (`logs/tests/compare.txt`). The review's fixes changed no other test's
  expectation.
- **Logs** are in `logs/tests/`: `*.summary.txt`, `*.pytest.txt`, `cand_expected.pytest.txt` and
  `compare.txt` (per-test outcomes, made by `compare.py` from the runs' junit XML). `mkroot.py`
  and `runall.sh` made the scratch roots and ran the suites.
- **The first round's logs are not kept.** This round's replaced them; their numbers are in the
  first bullet.

**Existing tests that change expectation when the clone moves to `retro3dfx-0107-nv10`.** These
are the 8 failures. The exact changes are in `logs/tests/expected_test_changes.diff`; I verified
them in the candidate root only and did not apply them to the tree.

1. `test_icd094_merge_source.py`:
   - `test_every_drop_reason_has_its_own_code_and_its_own_counter`
   - `test_the_reason_check_fails_on_the_textual_merge`
   - `test_the_reason_check_fails_on_two_reasons_trading_counters`
   - and, through the same check, `test_icd_fork_history.py::test_the_merge_guards_fail_on_a_release_tree_that_lost_a_counter`

   `FXD3_WHY_NV_UNKNOWN` is set in `fxdd.c` `fx_check_IsInHardware`, which the reason scan does
   not read (it reads `fxd3_classify` and `fxtris.c`). `SKIP_COUNTERS` is also a closed table.
   **Change:** scan `fxdd.c`'s `fxMesa->d3why =` too, and add `FXD3_WHY_NV_UNKNOWN: fxnv_unknown`
   and `FXD3_WHY_NV_SOFT: fxnv_softdrop`.
2. `test_icd_caps_source.py::test_every_icd_marker_is_a_value_its_parser_reads`: there is no
   `PARSERS` row for the new switch. **Change:** add
   `"RETROGL_NV10": ("fxnv10.h", "fxnv10_mode", r'fxnv10_word\(e, "([^"]*)"\)')`.
3. `test_icd_caps_source.py::test_the_pin_is_the_forks_fxcaps_byte_for_byte`.
   - **Cause:** `tests/native/fxcaps_pin.h` is still 0.1.104's (`origin/retro3dfx-0104`, the
     pending pin). This branch is past that pin, not behind it.
   - **Change:** copy the branch's `fxcaps.h` again. The copy also brings 0.1.105's TEXROUND,
     D3PALSSE and COMPACT2 markers.
4. `test_icd_doom3_source.py::test_a_dot3_draw_emits_only_the_normal_maps_coordinates`. The
   regex pins `fxd3_emit_units(..., d3state == FXD3S_DOT3V)`, and this branch adds a comment plus
   `|| d3state == FXD3S_NV_ZERO`. **Change:** strip `/* */` comments from the body, and allow
   that one optional `||` term.
5. `test_icd_build_tag_source.py::test_gl_version_is_mesas_answer_plus_the_tag` takes a
   digits-only tag. A release would carry `[voodoo-cleanroom 0.1.107]`. This one stays failing for
   a candidate by design.

**Which changes are tied to the move.** The same diff was also applied to a copy whose clone is
the unchanged shared clone (`logs/tests/ctl_expected5.txt`: 66 tests, 61 passed, 4 failed, 1
skipped; run again after the review with the same result).
- The doom3 change and the `PARSERS` row hold on both clones.
- The `SKIP_COUNTERS` rows and the re-copied caps pin fail on `088f007`. They must land together
  with the move of the clone.

## 9. Mutation checks

Each new test was run against plausible regressions. Every mutant must make it fail.

| test | mutants | killed | file |
|---|---|---|---|
| `test_icd_nv10_state.c`: one bug in a copy of the pin, compiled as `run_all.sh` does, in a tree where the true source cannot resolve (`nvref.h` copied beside it, so the cross-check runs in every mutant) | 54, plus 2 controls | **54**; both controls survive, as they must | `logs/mutation/native_mutants.{py,txt}` |
| `test_icd_nv10_source.py`: one regression in one fork file, applied to every ref after 0.1.105 whose text carries it and fed through the test's own reader, or a stale pin | 40 | **40** | `logs/mutation/py_mutants.{py,txt}` |
| `nv10_wine.sh`'s checker: one regression written into a copy of the final run's outputs (the rebuilt DLL's run) | 24 | **24** | `logs/mutation/wine_mutants.{py,txt}` |
| the reviewer's own 20 native mutants, rerun on the new test | 18 apply | **16**; R8 and R13 are the controls C1 and C2 and survive; R1 and R12, re-anchored, killed | `logs/review/reviewer_native_mutants_rerun.txt` |

- **Each `.txt` lists every mutant and what killed it**, and also the unmutated baseline.
- **The review round's mutants:**
  - native N37-N54: the mutants the review names (R1-R7, R9, R11, R14, R15, R17, R19, R20 and
    m21), each written again on the fixed header, and three rounding mutants (N45, the reviewed
    rounding itself, and N46-N47);
  - python P27-P33, plus the reviewer's own Q1-Q8, run again as written;
  - Wine W19-W24.
- **The controls must survive, and do.** C1 is the reviewer's R8: it appends `&& 1`, a no-op. C2
  is R13: a re-enable commit bumps the serial. The ask-then-commit protocol never reaches that
  path, because the ask answers "no change" and the commit never runs. A harness that killed
  either would be failing on something other than the mutation.
- **In the first round, two mutants first survived, and each exposed a gap that was then
  closed. A third was never applied:**
  - **N36** survived: `fxnv_same` ignored the constants. The push/pop test now checks that the
    constants, NUM and the clamp come back.
  - **W10** survived: a loose `nv10:` line in 0.1.105's log was not caught. The checker now fails
    a reference log with any `nv10` line, and strips the `nv10` lines from candidate logs only.
  - **P22** was never applied: its anchor text did not occur in the source. With a corrected
    anchor it is killed.
- **Rerunning:**
  - `native_mutants.py` and `py_mutants.py` take an output directory.
  - `wine_mutants.py` needs a finished `nv10_wine.sh` run and the checker extracted from the
    script. Edit `S`, `SRC` and `CHK` at its top.

## 10. Deviations from the design, and decisions it leaves open

1. **Dispatch ("option S").**
   - **Design:** the 13 entry points always in the exec table; section 5.3 makes every call while
     the extension is off an `INVALID_OPERATION`.
   - **Here:** they are installed (Exec and Save) only when `RETROGL_NV10` names a mode.
   - **Effect:** with the switch unset, a call is 0.1.105's silent no-op. `INVALID_OPERATION`
     applies when the switch is set but the extension is not advertised.
   - **Why:** the task requires unset to be 0.1.105 for everything a game can reach.
2. **Where the state lives.** `struct fxnv_state` is defined in `drivers/glide/fxnv10.h` (pure C,
   so the host test runs the real rules) and embedded as `GLcontext`'s last member, so
   `mtypes.h` includes a driver header. The design describes the state as held per context by
   `main/nvcombine.c`.
3. **Unset is not byte-for-byte 0.1.105's code.** The always-false tests and layout changes in
   section 4 run with the switch unset. The `nv10:` log line is written at every context creation,
   and the `caps:` line carries the NV10 markers. The design asks for these lines; the task's
   "no new code" is met in behaviour only.
4. **The totals line carries S1's counts only.** Section 5.1's per-kind counts, program hashes,
   incoherent-vector counts, cull and skip counts, palette owners, white-primary count and cache
   misses come with S2-S5. `fxnv_zero` counts state validations, not draws. The line is written
   only in a process where the extension was advertised.
5. **`RETROGL_NV10_TRACE` is not implemented.** It is the recorder of section 5.1 and belongs with
   S0e's live fixture.
6. **`FX_FALLBACK_RENDER_MODE` is the one fallback left to Mesa under combiners.** Feedback and
   select draw no fragments. Section 5.5 says "anything that would reach swrast: never". This
   path produces vertices, not pixels.
7. **Placement.** The S1 block sets `FXD3_WHY_NV_UNKNOWN` in `fx_check_IsInHardware` (`fxdd.c`),
   in place of the cube/DOT3 classification and not inside `fxd3_classify`. That is why the merge
   test's reason scan changes expectation (section 8).
8. **`fxvb.c` is touched.** `FXD3S_NV_ZERO` goes into `fxd3_emit_units`' untextured slot, so an S1
   draw emits no texture coordinates. The design does not name this file.
9. **Decisions the design leaves open.** Each is pinned by the native test.
   - A signed mapping given to the final combiner is `INVALID_ENUM`: its table has only the two
     unsigned mappings.
   - A sum output is allowed together with dot products. This follows the spec's later revision,
     which deleted that error; S0b's `nvref.h` reads it the same way.
   - Constants are clamped by bit tests, because the ICD is built with `-ffast-math`. NaN and -0
     become 0, and 1.0 or more becomes 1.
   - A texture register is valid only below the context's unit count.
   - A float `NUM_GENERAL_COMBINERS_NV` rounds to the nearest integer, halves away from zero, on
     the float itself. A non-finite value, or one of 1000 or more in size, is `INVALID_VALUE`.
   - S0b's `nvref.h` chooses differently in three places, on purpose. With two texture units,
     `TEXTURE2`/`TEXTURE3` are `INVALID_ENUM` here. A NaN constant is 0 here, and -0.0 is stored
     as +0.0 (the bit-test clamp). The cross-check leaves exactly these out.
   - Push/Pop saves the state in a private node kind (`0x40000000`), only while the extension is
     on. A pop that changes nothing touches nothing; a pop that changes something flushes and
     bumps the serial.

## 11. Integration

`git merge-tree` (the trivial form, which writes nothing) against the other open 0.1.105/0.1.106
branches, run again at `cff1231` (the same counts as at `bfda3c6`):

| branch | conflict hunks with this branch | 0.1.105's own |
|---|---|---|
| `retro3dfx-0105-texround` `088f007` | 1 | 0 |
| `retro3dfx-0105-d3sse` `3e1020c` | 1 | 1 |
| `retro3dfx-0105-compact2` `75bdf70` | 1 | 1 |
| `retro3dfx-0105-xstrips` `24232e6` | 2 | 2 |
| `retro3dfx-0106-quality` `455aae9` | 2 | 2 |

Every conflict is one of two kinds:
- the build tag line (`fxdd.c` `rgl_build_tag`);
- a conflict 0.1.105 itself already has with that branch (xstrips: the texround log line in
  `fxapi.c`; quality: an `#include` line in `fxsetup.c`).

None is in NV10 code.

## 12. Not proven

- **Anything on silicon.** It never ran on `.124`, the Voodoo 5 6000, or any real Glide; only on
  the recording fake under Wine.
- **DOOM 3 itself.** It never ran on this build; the probe imitates its passes from section 2 and
  `nv10_retail_calls.json`. It is unknown whether DOOM 3 picks NV10 with this extension string, or
  how the game looks or runs. S1 draws no lighting at all: there is no classifier until S2, and no
  hardware programs until S3-S5.
- **Speed.** Not measured. The cost of the always-false tests is argued, not timed.
- **Other loaders and features.** Not checked: the real XP or 9x loaders (Wine's only); AA and SLI;
  the palette owner and the DOT3 interplay of section 5.6.
- **The NV1x behaviours the design marks [I].** For example, "2 accepted" matching what NV1x
  drivers do. They are taken from the design and not observed on an NV1x board. The same holds
  for the review's fixes: the initial clamp and the rounding follow the spec and GL's rule, not a
  measurement.
- **The cross-check is two readings of one spec.** `fxnv10.h` and S0b's `nvref.h` agree, but
  neither was measured against NV1x hardware. The cross-check also needs `tests/native/nvref.h`,
  which is the S0a-S0c track's file and is untracked like this track's. Without it the test
  prints NOT RUN and checks the rest.
- **Wine is not Windows XP.** Every DLL run here was under Wine 8, over a recording fake Glide.

## 13. Files

**Created in retro-agent (untracked, not committed):**
- `tests/native/fxnv10_pin.h`
- `tests/native/test_icd_nv10_state.c`
- `tests/python/test_icd_nv10_source.py`
- `voodoo-cleanroom/tools/nv10_wine.sh`
- `voodoo-cleanroom/tools/nv10_probe.c`
- this folder's `README.md`, `MD5SUMS`, `logs/` and the DLL. `logs/review/` holds the review
  round's evidence: the old-against-new runs, the exhaustive rounding proof, the reviewer's own
  mutants before and after (with the reviewer's script, `reviewer_run_mutants.py`, copied byte
  for byte), the native test built without `nvref.h`, and the new checker on the reviewed DLL.

**Not this track's, but used by it:** `tests/native/nvref.h` (S0b's reference, untracked). The
native test's cross-check reads it when present, and the native mutation harness copies it beside
each mutant.

**Created outside the tree:** `voodoo-cleanroom/build/cand-nv10/`. It holds `VERSION`,
`.buildnum`, `build-mesafx-retail.sh`, `glide-implib/`, `out/`, `mesa.log` and the fork worktree
(gitignored).

**Rows for `tests/README.md`.** That file was not edited, as the task required. `run_all.sh` needs
no change: it globs `tests/native/test_*.c` and runs pytest over `tests/python`. Rows to add:

- native list:
  ```
      test_icd_nv10_state.c  MesaFX ICD 0.1.107-nv10 candidate, NV10 stage S1: GL_NV_register_combiners'
                            state (the colour-sum clamp starts TRUE), every spec error (nothing changes),
                            2 accepted / 3 rejected and a float NUM rounded on the float, clamped
                            constants, getters, push/pop in attrib.c's order, the RETROGL_NV10 words
                            and scope, S1's fallback, and a cross-check against S0b's nvref.h when
                            present (fxnv10.h or fxnv10_pin.h)
  ```
- fix-to-test table:
  ```
  | **voodoo-cleanroom ICD 0.1.107-nv10 candidate, NV10 stage S1: `GL_NV_register_combiners` behind `RETROGL_NV10` (opt-in; unset = 0.1.105), no classifier yet - every draw under combiners takes section 5.5's fallback (fork `retro3dfx-0107-nv10` `6dbb0bc`..`cff1231` on 0.1.105 `b42ed8d`, DLL `3451e92b`, 2026-12-22; host and Wine only, NOT RUN ON SILICON; `vcr-kmd/evidence/perf_1222/icdnv10/README.md`)** (clean-room lane). The adversarial review (verdict "fix") found `COLOR_SUM_CLAMP_NV` starting FALSE where the spec's New State table says TRUE (fixed in `ab396af`), a wrong comment in the S1 zero setup (`638ce20`) and four test gaps (Push/PopAttrib not modelled in `attrib.c`'s order, three spec errors with no row, a prefix-only pin of the S1 conversion, three getters), all closed; `NUM_GENERAL_COMBINERS_NV` given as the float 0.49999997 was accepted as 1 (it rounds to 0: `INVALID_VALUE`), fixed in `cff1231` and proved over all 2^32 floats. The first DLL `d4048c97` is withdrawn | ICD (`main/nvcombine.c/.h`, `enable.c`, `get.c`, `attrib.c`, `dlist.c`, `extensions.c`, `mtypes.h`; `drivers/glide/fxnv10.h`, `fxsetup.c`, `fxdd.c`, `fxtris.c`, `fxvb.c`, `fxapi.c`, `fxdrv.h`, `fxcaps.h`) | `native/test_icd_nv10_state.c` (14, `fxnv10_pin.h` = the branch's fxnv10.h byte for byte, cross-checked against S0b's `native/nvref.h` when present; fails on `bfda3c6`'s header in 4; 54/54 mutants, 2 controls survive) + `python/test_icd_nv10_source.py` (14, the commits through git, skips loudly without them; 40/40 mutants) + `voodoo-cleanroom/tools/nv10_wine.sh` + `tools/nv10_probe.c` (the DLL under Wine over the recording fake glide3x, 22 arms with 0.1.105's, 64 checks; fails the reviewed DLL on the clamp and the rounding only; 24/24 checker mutants) |
  ```

`MD5SUMS` lists this folder's own files: the DLL and the text, `s0abc/` excluded.
`test_icd_nv10_source.py::test_the_evidence_folder_holds_what_its_md5sums_say` checks it.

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
