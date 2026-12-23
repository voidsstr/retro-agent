# ICD candidate 0.1.106-quality: I4, I5, I7, I8, I10, the FXT1 fetch row, the double cull. Gate RAN 2026-12-22 23:25 - 2026-12-23 01:09: PASSED (`PROBLEMS: none`)

**Lane:** clean-room (`voodoo-cleanroom/`), our MesaFX ICD on the Voodoo 5 6000 in `.124`. This is **not** the vintage SGL ICD.
**Status:** the gate ran in the `.124` queue and passed ([Result](#result-2026-12-23-0109)). Quake II reads 0.45 % slower in every pair; that is reported, not judged, and is the first thing the 0.1.106 merge looks at.
**Reviewed** (adversarial review, 2026-12-22, verdict "fix"). Its one major finding, I4's fallback bias on the Voodoo 2 and 3, is fixed in **`455aae9`**, and the DLL is rebuilt from it: **`7cc87709`**. The first build, `9d55b460`, is removed from this folder. The gate was rewritten so the box is put back however it ends. See [The review](#the-review-2026-12-22-what-it-found-and-what-changed).

## Result (2026-12-23 01:09)

`q106sum.py` exit 0, `PROBLEMS: none` (`q106sum.txt`). One clean cfg 5 boot (4 chips, no AA), arm A = 0.1.104
(`c8a1f86d`), arm B = 0.1.106-quality (`7cc87709`), rounds A B A, all over system32's Glide 094g (`d2c099dc`).
The box was put back as found (`box_state_after.txt`).

| verdict | result |
|---|---|
| 1. cells | every timed cell on its round's ICD: 12 + 2 + 2 (A), 20 + 3 + 3 (B), 12 + 2 + 2 (A) |
| 3. logs (I7) | no line repeated 100 times and no process past 400 lines; the most is DOOM 3's 143 lines (0.067 a frame). No `lodbias:` line anywhere: none of these titles sets a LOD bias, so I4 changes nothing for them by default |
| 4. frames | **B-specific 0 px** in Quake III 1024x768x32 and x16 and RtCW 1024x768x16. The control (`FX_LOD_BIAS=1`) differs by 10,388 px, so the comparison could see a bias change |
| I4 under a forced bias | `q3a32L` against `q3b32L`, both with `FX_LOD_BIAS=1`: 168,049 px differ over 733 rows (reported only). 0.1.104's two-TMU passes kept whatever bias a TMU last had; 0.1.106 gives both TMUs the forced bias |

**Speed (reported only; none of the fixes is meant to change it):**

| title | 0.1.104 runs | 0.1.106-quality runs | mean B-A |
|---|---|---|---|
| Quake II 1024x768x32 | 173.6 173.8 / 173.6 173.3 | 173.0 172.7 172.7 172.8 | **-0.45 %**, every pair -0.29 to -0.63 % |
| Quake III 1024x768x16 | 156.2 156.4 / 156.3 156.8 | 156.7 157.2 156.9 156.6 | +0.27 % |
| Quake III 1024x768x32 | 122.3 122.3 / 122.3 122.2 | 122.3 122.4 122.4 122.4 | +0.08 % |
| RtCW 1024x768x16 | 100.7 101.7 / 98.5 101.1 | 102.2 102.6 102.8 99.1 | +1.19 % (pairs -1.98 to +4.37 %: noise) |
| Serious Sam TSE | 50.3 / 50.1 | 50.3 50.4 | +0.30 % |
| DOOM 3 640x480x32 | 11.9 / 11.9 | 11.9 11.9 | 0 |

- **Quake II's -0.45 % is small and consistent:** all four B runs (172.7-173.0) are below all four A runs
  (173.3-173.8), and A ran on both sides of B. Two changes in this branch can cost a CPU-bound title:
  - **I4 now runs its rule at every texture setup**: two `fxSetupLodBias` calls per two-TMU setup, about 20 cycles
    each. In the default configuration they always end in "nothing to write". Quake II rebinds a lightmap or a
    texture for nearly every surface.
  - **I4's three context fields sit in the middle of `tfxMesaContext`** (after `haveGlobalPaletteTexture`), so
    every field after them moved.
  - Which one it is is not measured. The 0.1.106 merge (0.1.105 + this branch) answers both: a one-flag early exit
    in `fxSetupLodBias` for a context with no application bias, no forced bias and nothing written yet, and the
    fields moved to the end of the struct. Its gate measures Quake II against 0.1.105.
- **Forced closes:** DOOM 3 after all 7 of its runs and TSE after 4 of 7 (the bench's 10 s close allowance, in
  the q2once copy of the bench). The rounds after them (`main_b`, `main_a2`) show no general slowdown; compare
  retro-3dfx FINDINGS 2026-12-22 23:40.

## The build

| | |
|---|---|
| base | ICD **0.1.104**: fork `voidsstr/retro3dfx-gl`, branch `retro3dfx-0104`, `372aa8a` (DLL `c8a1f86d`, `perf_1221/icd0104`) |
| branch | **`retro3dfx-0106-quality`** (local, **not pushed**), worktree `voodoo-cleanroom/build/cand-quality/build/retro3dfx-gl`, clean |
| commits | one per fix, each parent the previous: `18e4f5d` I5, `2e8d051` I8, `aad56e2` I10, `4ee3ce5` FXT1, `48e89ad` I4, then `aeb95f4` the build tag (`fxdd.c` `[voodoo-cleanroom 0.1.104]` -> `[voodoo-cleanroom 0.1.106-quality]`, its own commit), then `de2357b`, an I4 follow-up that only moves two comments (below), then **`455aae9`** (the branch head), the review's I4 finding (`fxdrv.h`, `fxlodbias.h`, `fxsetup.c`: +70 -25). In all, 8 files, +313 -60, every one `.c`/`.h`. No binary was committed. The tracked binaries the build dirtied were put back. The build tag did not change, so the rebuild needed no new tag commit |
| the DLL's source | **`455aae9`**. The first build (`9d55b460`, removed) came from `aeb95f4`. `de2357b` moves the comments of `fxSetupSingleTMU_NoLock`'s and `fxSetupDoubleTMU_NoLock`'s signatures from between `)` and `{` to before the `)`, on the same lines: another source test (`test_icd_d3palspeed_source.py`) finds a definition as `)` then `{` and could not find the two functions. `fxsetup.o` compiled with the build's flags was **byte-identical** before and after it (md5 `ced216f6`). `test_icd_quality_source.py` checks that follow-up has the same C tokens and line count |
| build | `build-mesafx-retail.sh` from `voodoo-cleanroom/build/cand-quality/`, with `DRVSUFFIX=-quality`. That tree's own `.buildnum` is 106; the main tree's is untouched. mingw gcc-13, the shipping flags (`-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse`). Rebuilt the same way from `455aae9` after the review |

| DLL (this folder, never committed) | md5 | bytes |
|---|---|---|
| `opengl32_retail_v0.1.106-quality_7cc87709.dll` | `7cc87709b664f8ea484494c02dc07ad9` | 2,931,398 (0.1.104: 2,930,718) |

The first build, `opengl32_retail_v0.1.106-quality_9d55b460.dll` (`9d55b460ab924561dfc16ca457a67251`, also 2,931,398 bytes, built from `aeb95f4`), is **removed**: it carries the I4 defect the review found.

- **Imports:** `objdump -p` lists the same **195** imports as 0.1.104's `c8a1f86d`: GDI32 17, KERNEL32 43, msvcrt 52, USER32 16, glide3x 67. There is no new dependency. (This README first said 206 for `9d55b460`; recounted, `9d55b460` has the same 195.)
- **SSE2:** none anywhere in the DLL. All 5,967 functions (394,135 instructions) were disassembled. The Athlon XP 2400+ has SSE1 and 3DNow!, no SSE2. The classifier's own self-test tells SSE1 from SSE2 (`test_the_sse2_check_knows_sse2_from_sse1`). The function `455aae9` changed, `fxSetupLodBias`, uses only SSE1 scalar floats (`movss`, `comiss`, `subss`, `minss`, `xorps`, `movups`).
- **Contents:**
  - `strings` finds `[voodoo-cleanroom 0.1.106-quality]` and the new `lodbias:` log line.
  - `i686-w64-mingw32-nm` shows every changed function:
    - `fxSetupLodBias`, `fxSetupSingleTMU_NoLock`, `fxSetupDoubleTMU_NoLock.constprop.0` and `fxDDTexEnv` (I4);
    - `fx_sh_grColorCombineExt.constprop.0`, `fx_sh_grAlphaCombineExt.constprop.0` and `fx_sh_grTexCombineExtPair` (I5);
    - `fxDDTexImage2D` (I8);
    - `rgl_unsubclass`, `wglCreateContext@4` and `wglDeleteContext@4` (I10);
    - `fetch_rgb_fxt1`, `fetch_rgba_fxt1` and Mesa's four `fetch_texel_2d_*_fxt1` (FXT1).
  - `fx_trace_tex` and `fxt1_fetch_width` have no symbol: they are inlined.

## The review (2026-12-22): what it found and what changed

The review's verdict was "fix". Each finding, what was done, and where it is tested:

- **I4, major: confirmed.** `FXLB_GLIDE_DEFAULT` 0.5 is only the h5 Glide's open value. The cvg (Voodoo 2) and h3 (Banshee, Voodoo 3) Glides open every TMU at 0.0 and write the bias raw. So after every shadow reset the first build wrote +0.5 in the **default** configuration on those boards, where 0.1.104 wrote nothing.
  - **Fixed in `455aae9`:** rule 3 is the board's own open-time bias, and a context that asks for no bias writes none (details under I4 below).
  - **Tests:** the new true-code harness `test_icd_lodbias_real.py` (Voodoo 3 and Voodoo 5), the rewritten `test_icd_lodbias_rule.c` and `test_icd_quality_source.py`, all mutation-checked.
  - The DLL was rebuilt: `7cc87709` replaces `9d55b460`.
- **The gate, minor: confirmed**, each part shown on the reviewed file by a test that runs it.
  - The EXIT trap only ran `restore_icd.py`, which refuses while a game that loads the ICD runs, and it neither waited for nor closed the game. It never ran `box_state.py`.
  - A SIGTERM or SIGHUP to the process group killed `v56k_aa_round`, `v56k_bench` and `trishot` with no `finally`.
  - A SIGTERM to `run_gate.sh` alone ran the trap while the round kept going.
  - The end path swapped the trap to release-only before its final restore.
  - **Rewritten:** `put_back`, `CLEANED` and the signal handling are described under [The gate](#the-gate-run_gatesh-written-dry-run-not-armed). **Test:** `tests/python/test_icd0106q_gate.py`, mutation-checked.
- **The I4 rule test, minor: confirmed.** `test_icd_lodbias_rule.c` re-implemented the setup paths and hard-coded h5's 0.5, which is how the defect got past it. It was rewritten with a per-board model, and the true-code harness now runs the fork's own setup code.
- **I10, minor: half right.**
  - The `hWNDSubclassed != hWnd` guard was untested.
  - It is **not** reachable "through a second context on the same window": `wglCreateContext` returns NULL before the guard while a context is live. It is reachable only by re-entrancy, from the create's own activation pump. The evidence, with line numbers, is under I10 below.
  - Scenarios 8 and 9 now reach the guard, and its two mutants fail.
  - `rgl_unsubclass` restoring `hWNDOldProc` unconditionally, with another module's procedure on top, is 0.1.104's behaviour unchanged. Scenario 10 pins it.
  - **No code change.**

## The bugs: was each one still there, the fix, the test, the mutation check

Each was first checked against the base source (`372aa8a`).

### I4: one LOD-bias rule, and the application's own bias wins. Was present; fixed in `48e89ad`, and again in `455aae9` after the review (`de2357b` moves comments only)

**At `372aa8a` there were three rules, and they disagreed:**

- `fxddtex.c` `fxDDTexEnv` (lines 281-289) wrote the application's `GL_TEXTURE_LOD_BIAS_EXT` straight to **both** TMUs, whichever unit it was set on.
- `fxsetup.c` `fxSetupSingleTMU_NoLock` (lines 1430-1433 and 1474-1476) then wrote the forced bias (`FX_LOD_BIAS`, or `RETROGL_AA_LOD_BIAS` under AA) at every setup when it was non-zero. So the forced bias won over the application's.
- `fxSetupDoubleTMU_NoLock` wrote **no** bias. A multitextured pass therefore drew with whatever the last write had left on each TMU.

**The fix:**

- `fxlodbias.h` `fxlb_pick` is the one rule:
  1. the unit's own application bias, once the application has set one in this context (clamped as before);
  2. else the forced bias, when it is non-zero;
  3. else the bias the TMU's **own board's** Glide opened it with (`fxlb_open_bias`). `grSstWinOpen`'s `assertDefaultState` writes **0.5** on a Voodoo 4/5 (h5 `gsst.c` lines 993 and 1015) and **0.0** on every other board: h3 `gsst.c` 649 and 661 (Banshee, Voodoo 3), cvg `gsst.c` 1493, 1506 and 1516 (Voodoo 2), sst1 `gsst.c` 966, 976 and 986. The board test is the ICD's own Napalm test, `fxMesa->type >= GR_SSTTYPE_Voodoo4`, as in `fxdd.c`, `fxapi.c` and `fxddtex.c`.
- `fxSetupLodBias` applies the rule. It is now the only `grTexLodBiasValue` caller in the ICD, and it is called from every TMU setup: the single path's pointcast and split branches, and both TMUs of the double path, each with the GL unit whose texture that TMU samples. The Napalm `fxsetup.h` copies are included.
- A per-TMU shadow skips a write that would repeat the last one. `fxSetupShadowReset` fills it with 0xff at the two points that reset it: the board open, and `grGlideSetState` in `fxMesaMakeCurrent`.
- **No write in the default configuration** (`455aae9`). Until the context has written a bias (`lodBiasWritten`, a per-context flag in `fxdrv.h`; the context is CALLOC'd, so it starts false), `fxlb_changed` reads the reset fill as the board's open-time bias. Both reset points leave exactly that value in the TMUs then, so rule 3 finds it already there: **a context that asks for no bias sends no `grTexLodBiasValue` at all, as 0.1.104.** Once the context has written one, the fill means "unknown" and the next setup writes, because `grGlideSetState` may have put back a bias it wrote. So rule 3's value is only ever written to put a TMU back after another unit's bias.
- `fxDDTexEnv` now only marks the unit (`lodBiasSet[2]`) and logs `lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT %g on unit %u ...` once per unit per context.

**What the review found in the first build (I4 as committed in `48e89ad`; DLL `9d55b460`, built from `aeb95f4`), confirmed:** rule 3 was `FXLB_GLIDE_DEFAULT` = 0.5, the h5 Glide's open value, on every board, and the shadow's reset fill always let it through. So the first build wrote 0.5 to every TMU after every shadow reset, in the **default** configuration. On a Voodoo 4/5 that is the value already there: a write 0.1.104 does not make, no TMU wrong. On a Voodoo 2 or 3, whose Glide opens the TMUs at 0.0, it is **half a mip level blurrier than 0.1.104 on every title**. The flag is per context, not global, because the exported fxMesa API allows two contexts and `fxMesaMakeCurrent` restores the other one's Glide state, bias included (scenario 5 of the harness below).

**Kept as before:**

- An application whose first call sets the bias to 0 never reaches the driver: Mesa's `glTexEnv` returns early on an unchanged value. That TMU keeps its open-time bias, exactly as at `372aa8a`.
- The per-object `glTexParameter(GL_TEXTURE_LOD_BIAS)` is still read by no path of this driver. That is a separate finding, left alone.

**What it changes in pictures:**

- **Nothing**, unless the application sets `GL_TEXTURE_LOD_BIAS_EXT` itself or a bias is forced. The default configuration sends 0.1.104's Glide calls: no bias write at all. The bench blanks `FX_LOD_BIAS` and `RETROGL_AA_LOD_BIAS`.
- When it is set, the multitextured passes change by design: each TMU gets its own unit's bias, not the last one written.

**Tests:**

- **`tests/native/harness/icd_lodbias_real.c` + `tests/python/test_icd_lodbias_real.py`** (new with the review): the **true** code, extracted verbatim from the fork at each commit. That is `fxsetup.c`'s `fxShadow`, `fxSetupShadowReset`, `fxForcedLodBias`, `fxSetupLodBias` and both TMU setups, `fxddtex.c`'s `fxDDTexEnv`, `fxapi.c`'s `fxMesaCurrentCtx` and `fxMesaMakeCurrent`, and `fxlodbias.h`. It runs over a model of Glide's bias registers (the board open, `grTexLodBiasValue`, `grGlideGetState`/`SetState`): six scenarios on a Voodoo 3 and on a Voodoo 5 (the default configuration, an application bias on one unit, a forced bias with the application's on top, AA's forced bias, two contexts through the fxMesa API, random streams). **8 tests, pass.**
  - `455aae9`: every check passes on both boards, and the default configuration's Glide call stream is 0.1.104's.
  - `de2357b` (the first build's source): fails exactly the review's finding. On the Voodoo 3 the default configuration's TMUs hold 0.5, not the 0.0 the board opened them with; on the Voodoo 5 it writes the 0.5 already there.
  - `372aa8a`: the default configuration right, the I4 defects wherever a bias is asked for.
  - **Mutations:** the test builds two mutants itself, and both must fail: the reset fill read as the open bias even after the context wrote one (scenario 5), and h5's 0.5 as every board's open bias (scenario 2 on the Voodoo 3). Eight more, run on scratch copies (the reset fill never read as the open bias, `FXLB_OPEN_OTHER` 0.5, rule 3 returning 0.5, the written flag never set, the board test inverted, the double path's units swapped, `fxDDTexEnv` marking no unit, the forced bias ignored): **all killed.**
- **`tests/native/test_icd_lodbias_rule.c`** (rewritten with the review): **12 tests, pass.** A per-board model (Glide opens at 0.5 on h5, at 0.0 elsewhere) over `tests/native/fxlodbias_pin.h`, a byte copy of `455aae9`'s header (`test_i4_the_native_pin_is_the_candidates_header` keeps them equal). The first version of this test re-implemented the setup paths and hard-coded h5's 0.5, which is how the defect got past it.
  - Default configuration, 5,000 random steps of single, split and double setups with state restores (`fxMesaMakeCurrent`) between them: `grTexLodBiasValue` calls 0 (0.1.104), 80 (the first build: its writes after the shadow resets), 0 (`455aae9`), on both boards. On the Voodoo 3 the first build leaves both TMUs at 0.5; the board opened them at 0.
  - Random streams, wrong TMU biases: Voodoo 3: 58,136 (0.1.104), 734 (the first build), 0 (`455aae9`). Voodoo 5: 57,672, 0, 0.
  - **Mutations:** `FXLB_OPEN_OTHER` 0.5, the open bias inverted, the fill never read as the open bias, the fill read as it even after a write, rule 3 returning 0.5, the forced bias before the application's, the upper clamp at max, the shadow never skipping: **8, all killed.**
- `tests/python/test_icd_quality_source.py` `test_i4_every_tmu_bias_goes_through_the_one_rule` reads the true source at `372aa8a`, at the first build and at `455aae9`.
  - Writes: `{fxDDTexEnv 2, fxSetupSingleTMU_NoLock 3}` before, `{fxSetupLodBias 1}` in both builds.
  - It pins the exact body of `fxSetupLodBias` in both builds (the first build's as the record of the finding), and that `fxlb_open_bias`, `fxlb_pick` and `fxlb_changed` are each called once, there. `lodBiasWritten` is declared once in `fxdrv.h` and used only in `fxSetupLodBias`.
  - It checks the call sequence after every `grTexMipMapMode`. It checks the units each caller passes: `textureset`, and `1, 0` for the double path, whose `tObj0` is `Unit[1]`. It checks the shadow and its reset, and the CALLOC'd context (`lodBiasSet` starts false).
  - `test_i4_the_native_pin_is_the_candidates_header`: the pin is `455aae9`'s header; the first build's had `FXLB_GLIDE_DEFAULT 0.5f`, `455aae9`'s has `FXLB_OPEN_NAPALM 0.5f` and `FXLB_OPEN_OTHER 0.0f`.

### I5: the classic combine shadows go stale behind an Ext combine. Present only with `RETROGL_EXT_SHADOW=0`; fixed in `18e4f5d`

**At `372aa8a`:** the three Ext wrappers in `fxsetup.c` dropped the classic shadows only inside `if (fxst_on > 0)`. Those are `fx_sh_grColorCombineExt` (line 320, memsets at 334-335), `fx_sh_grAlphaCombineExt` (342, memsets at 355-356) and `fx_sh_grTexCombineExtPair` (365, memset at 388).

- With the switch on (the default since 0.1.88) they were dropped.
- With `RETROGL_EXT_SHADOW=0` an Ext call changed the combine registers and left the classic shadow claiming the old state. The next classic `grColorCombine`/`grAlphaCombine`/`grTexCombine` with the shadowed arguments was then skipped. One example is TMU0's passthrough after a multitextured pass.

**The fix:** the memsets run whether the switch is on or off.

**What it changes in pictures:** nothing in the default configuration. The harness shows the default stream is call-for-call identical: hash `85e1991de29a3881`, 64,210 calls in both builds.

**Tests:** `tests/native/harness/icd_extshadow_classic_real.c` and `tests/python/test_icd_extshadow_classic_real.py` compile the **true** wrappers of both commits. 5 tests, pass.

- The old source fails all 5 shadow-off scenarios. A random run diverged in 13,834 of 60,000 calls.
- **Mutations:** a control passes unchanged. Each of these fails 2 tests:
  - `TexCombineExtPair` dropping the shadow only with the switch on;
  - the same done to `ColorCombineExt`;
  - `AlphaCombineExt` keeping `sh_ccomb`.

  **All 3 killed.**

The existing `tests/native/test_icd_statetex.c` still models the switch-off defect as `SYS_TODAY` and still passes. It models the shipped ICD, which has the defect until 0.1.106 ships.

### I7: the C:\retrogl.log writes per frame. None by default, before or after; no code change

**Static check:** `tests/python/test_icd_quality_source.py` `test_i7_the_icd_writes_no_log_line_per_frame_by_default` lists every `rgl_log`, `rgl_log_x` and `rgl_log_list` call in the driver, by function.

- Each call is either init or teardown (`LOG_INIT`), gated by a counter or a once flag (`LOG_GATED`, and each gate is checked to enclose its call), or in `rgl_first_entry` / `fx_vboguard_note` (once each).
- The `rgl_sync*` lines return unless `RETROGL_SYNCTRACE` is set. No file outside the glide driver logs.
- The candidate adds one gated line, `fxDDTexEnv`'s `lodbias:` (once per unit per context).

**On hardware, from earlier gates' logs** (`q106sum.py --logs` on the copies in `../../perf_1221/icd0104/` and `../../perf_1221/icd0105_xstrips/`, re-read 2026-12-22), a process writes 43-146 lines whatever its frame count. No line repeats more than 3 times.

| process | build | lines |
|---|---|---|
| Quake III timedemo, 1,260 frames | 0.1.105-xstrips | 55 (0.044 a frame) |
| Quake III frozen-frame shots (thousands of frames of one scene), 7 processes | 0.1.105-xstrips | 54-56 |
| RtCW (timedemo and shots), 4 processes | 0.1.105-xstrips | 43-58 |
| DOOM 3, 2,148 frames | 0.1.104 / 0.1.105-xstrips | 143 / 146 (0.068 a frame) |
| TSE, 7 processes each | 0.1.104 / 0.1.105-xstrips | 43-55 / 43-57 |
| CS 1.6, 7 processes | 0.1.104 | 54-55 |

The spread within a title is a graceful close against a forced one: a forced close loses the exit lines.

**This gate measures it again on 0.1.106:**

- the Quake III 16-bit timedemo block left after each main round, against the frozen-frame blocks of the Quake III shots;
- DOOM 3 and TSE in both arms.

**Crash-safe lines:** none of the init/teardown lines was removed or gated.

**Tests:** the static check above. **Mutations:**
- an ungated `rgl_log_x` in `fxDDTexImage2D`: fails;
- the cubeface gate widened (`fxcf_stale <= 4` -> `>= 0`): fails;
- the Glide-error counter gate removed: fails;
- `rgl_sync`'s level check removed: fails.

### I8: getenv read once. `FX_TRACE_TEX` was read per call; fixed in `2e8d051`

**At `372aa8a`:** `fxDDTexImage2D` called `getenv("FX_TRACE_TEX")` twice per `glTexImage2D` (`fxddtex.c` lines 1868 and 1888).

**The fix:** `fx_trace_tex()` reads it once into a static.

**The SGIS shim** (`fx_glSelectTextureSGIS`) has cached its read since 0.1.72. The test pins that.

**Every other getenv in the ICD** is listed by function and is either init-time or read once:

| kind | where |
|---|---|
| init-time (`ENV_INIT`) | context create/destroy, `wglCreateContext`, `fxDDInitExtensions`, `fxWinOpen`, ... |
| read once behind a static (`ENV_ONCE`), each guard checked by its text | `fxForcedLodBias`, `fxDoom3ReadSwitches`, `fxSetupShadowReset` (`fxst_on < 0`), `fxPartialRowExt`, `rgl_sync_level`, ... |

**Outside scope, unchanged:** core Mesa's `_mesa_error` and `_mesa_warning` (`main/imports.c`) read `MESA_DEBUG` on every call. Those are error paths only, but a title that raises a GL error every frame pays one getenv per error.

**Tests:** `test_i8_fx_trace_tex_is_read_once` and `test_i8_every_getenv_the_icd_makes_is_once_or_read_once`. **Mutations:**
- `getenv("FX_TRACE_TEX")` put back in `fxDDTexImage2D`: both fail;
- the SGIS shim's once-guard removed: fails;
- `rgl_sync`'s level check removed: fails.

### I10: give the window procedure back to the window it was taken from. Was present; fixed in `aad56e2`

**At `372aa8a`:** `wglCreateContext` subclassed `WindowFromDC(hdc)` (`fxwgl.c` lines 449-463). `wglDeleteContext` restored on `WindowFromDC(hDC)` (line 622). That was a different window, or none, when the DC no longer maps to the subclassed one. A failed create kept the subclass.

**The fix:**

- `static HWND hWNDSubclassed` remembers the window.
- `rgl_unsubclass()` restores the procedure on that window (only if it still exists) and forgets it. It runs at the delete and after a failed create.
- A create on a new window first gives the old one back.

**Tests:** `tests/native/harness/icd_unsubclass_real.c` and `tests/python/test_icd_unsubclass_real.py` compile the **true** `fxwgl.c` functions against a Win32 model. **11 scenarios, 7 tests, pass.** Scenarios 8-11 were added with the review.

- The old source passes S1, S5, S7, S8, S10 and S11. It fails S2, S3, S4, S6 and S9: `WindowFromDC` lies, the create fails, or a nested create moves to another window.
- **The review called the `hWNDSubclassed != hWnd` guard untested and "reachable through a second context on the same window". The first half is right, the second is not.** The guard was the one survivor of the first mutation run. A second context never reaches it, because `wglCreateContext` returns NULL at `if (ctx)` (`fxwgl.c` line 470), before the guard (line 493), while a context is live:
  - `ctx` is set only at the end of a successful create (line 621);
  - it is cleared only in `wglDeleteContext` (line 663), right after its `rgl_unsubclass()` (line 661);
  - a failed create calls `rgl_unsubclass()` too (line 629).

  So outside a create that is still running, `hWNDSubclassed` is NULL at the guard. The one way there is re-entrancy. The create's own activation pump (`PeekMessage`/`DispatchMessage`, lines 561-573) dispatches to the game's window procedure, which may call `wglCreateContext` again.
  - **Scenario 8** (the same window) reaches the guard. Without it the nested create takes the subclass off a window the ICD still records as subclassed.
  - **Scenario 9** (another window) reaches the guard's `rgl_unsubclass`.
  - No code change was needed.
- **Scenario 10 pins a behaviour that was already there; it is not endorsed.** With another module's procedure on top of `__wglMonitor` at the delete, `rgl_unsubclass` puts the game's own procedure back and drops the one on top. 0.1.104 does the same. Making that chain-safe needs `SetWindowSubclass` or window properties: a new import, out of scope.
- **Scenario 11:** that module takes itself off by putting back what it saved, our `__wglMonitor`, and the game creates a context again. The `oldProc != __wglMonitor` test keeps `__wglMonitor` from becoming its own previous procedure.

**Mutations, all killed:**
- restoring on `WindowFromDC`;
- no liveness check;
- a failed create keeps the subclass;
- never clearing the remembered window;
- **the `hWNDSubclassed != hWnd` guard removed or inverted** (the first run's survivor): scenario 8, a permanent mutant in the test;
- the guard's `rgl_unsubclass` removed: scenario 9, permanent;
- the `oldProc != __wglMonitor` test removed: scenario 11, permanent;
- not remembering the window, the delete's or the failed create's `rgl_unsubclass` removed.

### FXT1 fetch row: the block-rounded width in every texel fetch. Was present; fixed in `4ee3ce5`

**At `372aa8a`:** `fxt1_decode_1` finds a texel's block as `(j/4)*(width/8) + i/8`, but a level is stored at `ceil(width/8)` blocks per block row. For a level narrower than 8 texels and taller than 4, the true width reads rows 4 and below from the first block row. Two fetch sets passed the true width:

- the driver's `fetch_rgb_fxt1` and `fetch_rgba_fxt1` (`fxddtex.c` lines 1129 and 1143, `mml->width`);
- Mesa's four `fetch_texel_2d_*_fxt1` (`main/texcompress_fxt1.c` lines 181-217, `texImage->Width`).

`fxtc_unforce_level` (line 1563) already passed the rounded width.

**The fix:** both sets pass `(w + 7) & ~7`. The driver uses `fxtc_fxt1_row_width`; Mesa uses `fxt1_fetch_width`.

**What it changes in pictures:** only the software fallback and the readback paths. The hardware path is untouched.

**A correction:** the CHANGELOG (lines 1190-1192) says the driver's `fetch_rgb_fxt1` serves `glGetTexImage`. It does not. `_mesa_GetTexImage` calls `texImage->FetchTexelf` (`main/teximage.c` lines 2030 and 2059), and the driver replaces only `FetchTexelc` (`fxddtex.c` lines 2131 and 2429). So a compressed level reads back through **Mesa's** float fetches, which this fix also corrects. `retro-3dfx/FINDINGS.md` (lines 1995-1998) names the decoder, not the driver's fetch, and is right.

**Not fixed, pre-existing:** the >8:1 aspect `wScale`/`hScale` issue.

**Tests:** `tests/native/harness/icd_fxt1_fetch_real.c` and `tests/python/test_icd_fxt1_fetch_real.py` compile the true six fetches of both commits. 3 tests, pass.

- It runs every power-of-two level from 1 to 64 a side.
- The old source is wrong exactly on the levels narrower than 8 and taller than 4, and right on all others: 72 = 6 fetches x 12 level shapes (width 1, 2 or 4 by height 8, 16, 32 or 64).

**Mutations:** each of these fails:
- one Mesa fetch on the true width (the test names `mesa_f_rgb`);
- the driver's rgba fetch on the true width (it names `fx_rgba`);
- no rounding;
- rounding to 4.

### "Independent triangles are culled twice": explained, documented, NOT changed

**The double cull is the h5 Glide's, not the ICD's.**

- **Where:** h5 Glide 094i (`voodoo-cleanroom/build/retro3dfx-glide-094i`, `2b5366c`), `glide3x/h5/glide3/src`.
- **The software cull:** `GLIDE_TRI_CULLING=1` (`Makefile.mingw` line 114) culls independent triangles in software (`gxdraw.c` `_grTriCull`, line 430).
- **The chip culls again:**
  - The C triangle setup (`GLIDE_USE_C_TRISETUP`, the `_c` builds such as 094i `877684c2`) then sends the triangle with `TRI_STRIP_BEGIN` (`gxdraw.c` line 512), which ORs in `cullStripHdr` (`fxcmd.h` lines 1035-1041). The cull bit is still set there, so the chip tests the triangle again.
  - The 094 TRILIST `_grDrawTriangleList` does the same: `_grTriCullTest` per triangle, with `cullStripHdr`.
- **Only the asm path's `triPacketHdr` culls once:** its cull bit is cleared (`gglide.c` lines 4803-4811: "turn off the hw culling so we're consistent").

**No exact and cheaper fix exists:**

- The chip's re-test costs no CPU and no FIFO byte.
- Dropping the software test would send every back face over the bus. In Quake III that is 1,566 a frame (`../../perf_1215/opt_round1/gstats_q3.jsonl`, as `../../perf_1221/icd0105_xstrips/README.md` reads it).
- Clearing the cull bit in the C path should change no pixel, since every triangle that reaches the chip has already passed the same test. It is not expected to save time either. Neither is measured.
- Any change would belong in the Glide fork, not the ICD.

**The ICD's own CPU cull (`RETROGL_CULL`) stays opt-in.** It was rejected as a speed win (`docs/v56k-benchmark-plan.md`). `test_the_icd_culls_only_under_retrogl_cull_and_that_code_did_not_change` pins it:
- `fxcull_on = 0` by default, set only from `RETROGL_CULL`;
- `fxcull.h` and `fxtris.c` untouched by the branch.

The mutation (`fxcull_on = 1` by default) fails it.

### `tests/python/test_icd_quality_source.py`: the branch itself

**12 tests, pass.** Besides those above, they check:
- the commit chain and each commit's files (each touches only what it says; the build-tag commit is one line; `455aae9`'s parent is `de2357b` and it touches only `fxdrv.h`, `fxlodbias.h` and `fxsetup.c`; every changed path is `.c`/`.h`, so no `.o` was committed);
- the source scanner's attribution of calls to functions (macros with braces, initialisers, declarations, function-pointer parameters, comments, char literals);
- the DLL's md5 (`7cc87709`), tag, symbols, no SSE2 and imports;
- this folder's `MD5SUMS`.

Since the review the content checks (I4, I7, I8, the cull) read `455aae9`, the source of the DLL, not the stamp `aeb95f4`. They give the same answers at both for everything but I4's three files, and I4's own test pins both builds.

**12 mutants (Q1-Q11, Q13), applied by the implementer at the stamp through a pytest plugin that patches the source reader: all killed.** The control passes. Two more on the follow-up commit's `fxsetup.c`: a changed token (`unit` -> `unit2`) and an added line. Both are killed, by the token check and the line-count check. Those were not re-run against `455aae9`.

**7 more for the review's changes, applied at `455aae9` the same way: all killed** (the control passes 12/12):
- QR1, the Napalm test widened to the Voodoo 3; QR2, the written flag never set; QR3, the reset fill always read as the open bias; QR6, the open bias not passed to `fxlb_pick`: the I4 test fails;
- QR4, `FXLB_OPEN_OTHER` 0.5 in the header: the pin test fails;
- QR5, the flag cleared in `fxMesaCreateContext` too: the I4 test fails (`lodBiasWritten` used outside `fxSetupLodBias`);
- QR7, the head commit named as `de2357b`: the chain test fails.

## The test runs (2026-12-22, this worktree, clones as they are now)

Re-run after the review, with every change above in place.

- **Native:** all 19 `tests/native/test_icd_*.c`, built exactly as `run_all.sh` builds them (`gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs ... -lm`). **19/19 binaries pass, 238/238 tests, no compiler warnings.** That includes `test_icd_lodbias_rule`, rewritten with the review (12).
- **Python:** `python3 -m pytest tests/python/test_icd*.py -p no:cacheprovider` (44 files, other candidates' new tests in this worktree included). **929 passed, 1 skipped, 0 failed.** The skip is `test_icd_caps_source.py`'s pending-pin check, which was already there: this checkout reads its own clone, not the main tree's.
  - This candidate's own files: **72 passed**. `test_icd0106q_gate.py` 37, `test_icd_quality_source.py` 12, `test_icd_lodbias_real.py` 8, `test_icd_unsubclass_real.py` 7, `test_icd_extshadow_classic_real.py` 5, `test_icd_fxt1_fetch_real.py` 3.
- **With the candidate as the clone.** A scratch repo root whose `voodoo-cleanroom/build/retro3dfx-gl` is the candidate worktree at **`455aae9`**, everything else this tree's. It ran the same ICD Python tests plus `test_cleanroom_glide_error_callback.py` and `test_cleanroom_heap_span_arrays.py`. It got **924 passed, 4 failed, 9 skipped**; this tree's own clone (`088f007`) passes all of them but the 1 skip (929 + 7 passed).
  - 8 of the skips are `test_icd_texround_source.py`. The candidate sits on 0.1.104, so it has no RETROGL_TEXROUND.
  - The 4 failures are the ones the fixes must change, the same 4 as at `de2357b`. They are listed below.
  - Before `de2357b`, a fifth failure, `test_icd_d3palspeed_source.py`, came from the comment placement. `de2357b` removed it.
- **Existing tests left as they are**, because they pin today's checkout. Each must change once 0.1.106 is the shipped build:
  - `tests/python/test_icd_lodbias_default.py`, both tests. They assert `fxForcedLodBias(fxMesa)` twice, the `fx_default_lodbias` / `fx_default_lodbias1` `!= 0.0f` writes and `fxDDTexEnv`'s direct `grTexLodBiasValue(GR_TMU0, bias)`. All of these are gone in 0.1.106: `fxForcedLodBias` has one caller, `fxSetupLodBias`, the one writer (I4).
  - `tests/python/test_icd_statetex_source.py::test_each_wrapper_is_one_test_then_the_old_call_when_off`. Its `fx_sh_grTexCombineExtPair` tail regex wants the two Glide calls right after the `if (fxst_on > 0)` block. 0.1.106 drops the classic shadow there, `memset(&fxShadow.sh_tcomb, 0xff, sizeof(fxShadow.sh_tcomb));`, whatever the switch (I5).
  - `tests/python/test_icd_build_tag_source.py::test_gl_version_is_mesas_answer_plus_the_tag` takes only a digits tag. The release build tag must be `[voodoo-cleanroom 0.1.106]`, as for earlier candidates.
  - `tests/native/test_icd_statetex.c` still passes, but it names the switch-off defect `SYS_TODAY`.
- **Integration:** `git merge-tree` of `455aae9` (and before it `de2357b`: the same answer) with the 0.1.105 branch (`retro3dfx-0105`, `b42ed8d`) finds two conflicts, both trivial: the `#include` line both added at the same place in `fxsetup.c` (keep `fxd3psse.h` and `fxlodbias.h`), and the build tag in `fxdd.c`. `retro3dfx-0105-d3sse` gives the same two. With `retro3dfx-0105-texround`, `-xstrips` and `-compact2`, only the tag conflicts.

## The gate (`run_gate.sh`): written, dry-run, NOT armed

**Arms:**
- **A** = ICD 0.1.104 `c8a1f86d` (the release; `perf_1221/icd0104`).
- **B** = the candidate `7cc87709` (built from `455aae9`).

Each round is one `v56k_aa_round.py` process. Every cell's `v56k_bench` inherits its environment, `V56K_CLEANROOM_ICD` included, so the arm changes between **rounds**. The gate is A B B A at round level: nine rounds in one cfg 5 boot (4 chips, no AA). `checks/mkcells.py` writes the cells.

| round | arm | cells |
|---|---|---|
| `main_a1` (makes the clean boot through `v56k_aa_round.py`'s safe-reboot) | A | Quake II 1024x768x32, RtCW 1024x768x16 (bilinear + compressed + `nextdemo quit`), Quake III 1024x768x32 and x16 (compression off): each a warm-up + 2. Quake III 16-bit is last, so the round's ICD log is a timedemo of known length |
| `d3_a1` | A | DOOM 3 640x480x32 (`--max-run 1800`, normal compression), warm-up + 1 |
| `tse_a1` | A | Serious Sam TSE 1024x768x32, warm-up + 1. TSE stages no ICD, so `restore_icd.py --want` first installs the arm as the system ICD and reads it back |
| `main_b`, `d3_b`, `tse_b` | B | the same, with + 4 / + 2 / + 2 |
| `main_a2`, `d3_a2`, `tse_a2` | A | the same, with + 2 / + 1 / + 1 |

**Staging:** the Quake lanes stage the arm as each game's `retrogl.dll`; RtCW and DOOM 3 stage it as the system ICD. `C:\retrogl.log` is cleared before every round and fetched after it.

**Pairing:** `q106sum.py` pairs a1-b1 ... a4-b4. A's runs sit on both sides of B's, so a slow drift largely cancels. It does not cancel exactly. Estimated from earlier gates' cell times, `main_b` starts about 24 min after `main_a1`, and `main_a2` about 37 min after `main_b`.

**Frozen frames:** `trishot.py`, through `xshot.py`'s 60 s close so the exit lines survive, at demo frame 300, no HUD, two `fbshot --clut` captures per label. Each label gets its own ICD log.

| label | arm | what |
|---|---|---|
| `q3a32` `q3b32` `q3a32r` | A B A | Quake III 1024x768x32 |
| `q3a16` `q3b16` `q3a16r` | A B A | Quake III 1024x768x16 |
| `rta16` `rtb16` `rta16r` | A B A | RtCW 1024x768x16, `--texmode GL_LINEAR_MIPMAP_NEAREST` |
| `q3a32L` | A | the **control**: A with `FX_LOD_BIAS=1`. Against `q3a32` it must differ, or the comparison is blind and gives no verdict |
| `q3b32L` | B | the **I4 pair**: against `q3a32L`, both forced. 0.1.104's two-TMU passes kept whatever bias each TMU had last; 0.1.106 gives both TMUs the forced bias. Reported, not judged: whether 0.1.104 left a TMU at 0.5 in the frozen frame is unknown |

**Expected differences:**
- **Speed:** none. None of the fixes is meant to move the speed. In the default configuration `455aae9` sends no bias write at all, as 0.1.104 (the first build sent one per TMU after each shadow reset). I8 removes two getenvs per `glTexImage2D`.
- **Frames:** the same frame in all three triples, unless B's own log prints `lodbias:`, meaning the title sets `GL_TEXTURE_LOD_BIAS_EXT` itself. Then its multitextured passes may differ by design (I4), and `q106sum.py` reports that instead of failing.
- **Which titles set it:** unknown. The Serious Engine has an OpenGL texture LOD-bias variable: TFE's config in `../../gametune_1001/serioussam_preset/tfe_library_fix/` holds `ogl_fTextureLODBias=(FLOAT)0`. TSE's value was not read. An application's first 0 never reaches the driver, so an engine that keeps it at 0 prints nothing.
- The DOOM 3 and TSE logs (both arms) answer this either way. Their pictures are not compared: `trishot.py` drives only Quake III and RtCW.

**`q106sum.py` makes the verdicts:**
1. Every timed cell on its round's ICD (`results.csv` `icd_md5`) and on the box's system Glide.
2. The speed pairs.
3. Per process: lines, bytes, frames where known, the most repeated line, and every `lodbias:` line. I7 fails at a line repeated 100 times or more than 400 lines in one process. A `lodbias:` line in an A process fails, since 0.1.104 cannot print it.
4. The frames. Over the rows that are **exactly** stable in all three labels:
   - B-specific = the pixels where B differs from **both** A shots while the two A shots agree. It must be 0.
   - Each shot's game log must name its arm's build.
   - The control must differ.
5. Exit 1 on anything missing or wrong.

`framecmp.py` still runs for continuity with earlier gates.

**Why "exactly" stable, a finding about `framecmp.py`:** its flip-row test compares the **luma** of the difference (`convert("L")`), so a row that changed only in blue by a few steps counts as stable. The xstrips gate's "58 px of row 19 differ between two runs of one build" (`perf_1221/icd0105_xstrips`, `q3o32` against `q3o32b`) is exactly this.
- Row 19 of `q3o32` differs **between its own two captures**: 58 pixels, blue `0x12` against `0x14`.
- So it is a flip row, not a frozen frame that fails to repeat.
- With an exact test that row drops out, and the 32-bit x-against-o comparison there reads 0 px.

**Box state:** `box_state.py` decides which state the box is in at the start:
- **0100:** 094g `d2c099dc` + ICD 0.1.100 `aa5b20e2`;
- **0104:** 094i `877684c2` + ICD 0.1.104 `c8a1f86d`, i.e. after `deploy0104`.

Anything else stops the gate. Both arms run over the system Glide found; it is never written. The `deployhold` holds the box for 300 min.

**The box goes back however the gate ends** (rewritten after the review; the reviewed file is `checks/run_gate.pre-review.txt`). `put_back` does three things:
1. `games_gone.py` (new) waits up to 300 s for every game that loads the ICD to leave (`doom3`, `quake3`, `quake2`, `ioquake3.x86`, `hl`, `unrealtournament`, `wolfmp`, `wolfsp`, `doom3_v5`, `serioussam`). A round or shot cut short leaves its game running, and `restore_icd.py` refuses while one of its six runs. A game that stays is asked to close with `WM_CLOSE` (`taskkill` without `/f`) and given 120 s more. It is **never forced**. Exit 0 = none running, 1 = a game stays (named, with the command that finishes the job), 2 = the agent did not answer.
2. Only then `restore_icd.py --local` puts the ICD found back, as the system ICD and every game-local copy. Up to three tries, each after `games_gone.py` again, 60 s apart. While a game stays, the ICD is not touched, and the gate says so.
3. Then `box_state.py` reads the box. Its output goes to `box_state_after.txt`, and it must read the box as found.

The end path runs `put_back` **before** it marks the gate `CLEANED` (the sibling `glide094k` gate's pattern). The EXIT trap runs it whenever the gate ends before that: a failed round, a refused step, a signal. Then it releases the hold. The exit status is 1 if the box was not put back as found.

**Signals.** Every step that talks to the box after the hold runs in its **own session** (`run_step`: `setsid env --default-signal=INT`), so a signal to the gate's process group or terminal never reaches one directly.
- SIGINT, SIGTERM, SIGHUP, SIGUSR1, SIGUSR2 and SIGALRM to the gate, or to its group, stop the running step **the way it stops cleanly**: SIGINT to the step's own group. `v56k_aa_round`, `v56k_bench` and `trishot` take that as an asyncio cancel and run their `finally` blocks: disarm, the ring, closing the game.
- The gate waits for that: `GATE_STOP_WAIT`, 180 s by default. Then it sends a second SIGINT and waits 60 s, then SIGTERM and waits 20 s, saying each. Only then does it put the box back.
- Those six, while the box is being put back, are reported and ignored. Only SIGKILL stops that, and SIGKILL leaves the box as it is.
- USR1, USR2 and ALRM are handled because, untrapped, bash 5.3 runs the EXIT trap at once for them, with the step still running, and a second one during the trap ends bash outright. Measured on the dev host.
- A signal that was ignored when the gate started cannot be trapped by bash: SIGINT in an async job of a non-interactive shell, SIGHUP under `nohup`. Sent to the gate's group, it then changes nothing. The steps never see it (their own sessions), and the gate runs to its end and puts the box back there. Tested.
- Any other signal bash ends on (PIPE, XCPU, XFSZ, VTALRM, ...) also makes bash run the EXIT trap at once. The trap stops the running step the same way and then puts the box back; mid put-back, the put-back starts over. Then bash ends with that signal, and the trap's banner says so. Measured, and tested with SIGPIPE, SIGXCPU and SIGVTALRM sent to the gate mid-round and mid-restore.

What the reviewed gate did instead, each shown by a test that runs it:
- a SIGTERM to the group killed the round with no `finally`;
- a SIGTERM to `run_gate.sh` alone restored the ICD while the round's bench was still running;
- the end path swapped the trap to release-only before its final restore, so a signal there cut the restore off and nothing read the box.

**The test, `tests/python/test_icd0106q_gate.py`**, runs the real `run_gate.sh` in a scratch repo. `python3` is replaced by a shell recorder that logs every call and the session it ran in. A round or a shot named in `SHIM_FAKE_*` runs a real-Python fake shaped like the tool it stands for (`asyncio.run`, `subprocess.run` of an asyncio child, `finally` blocks logged). No recorder or fake opens a socket. Signals are sent to the gate's group or to `run_gate.sh` alone, at a chosen recorded line.
- It covers: the full run, both box states, a failed round, a game that stays, a failed restore tried again, a box not as found, a refused hold; INT, TERM, HUP, USR1 and ALRM to the group mid-round; TERM to the gate alone; INT and HUP ignored when the gate started; an interrupted shot; one, two and three signals during the put-back and during the last `box_state.py`; PIPE, XCPU and VTALRM mid-round and VTALRM mid-restore; every box step in its own session; the dry run; `games_gone.py`'s decisions; this README.
- The harness starts the gate with SIGINT and SIGHUP at their defaults, whatever pytest inherited. One run of this suite, started inside a `( ... & )` subshell, inherited SIGINT ignored, and the SIGINT case then timed out. That was the harness, not the gate.
- It also runs the reviewed file, `checks/run_gate.pre-review.txt`, and shows each finding on it.
- **Mutations** (scratch copies of `run_gate.sh`, every case per mutant): see [the gate's mutation check](#the-gates-mutation-check).

**Run it with stdout to a file.** A reader that goes away (a closed `| tee`) is not handled: the next echo ends the gate through SIGPIPE, the EXIT trap's own first echo ends that, and the box is not put back.

**Time:** about 2 h 15 min (58 cells, warm-ups included, and 11 shots), plus up to about 23 min in `put_back` if a game will not leave (three tries of up to 7 min, 60 s apart). A round that does not finish ends the gate; the box is still put back and checked.

**Dry run** (`DRY_RUN=1`, `checks/dryrun.log`, for both `DRY_STATE=0104` and `0100`): **exit 0 both times. Nothing talked to the box.**
- Every Python step the dry run executes runs under `checks/guard.py`, which blocks any socket, child process or exec.
- Every step that would talk to the box is printed instead of run.
- **Each round's plan** (`v56k_aa_round.py --dry-run`) has as many bench runs as its cells file: 12 / 2 / 2 / 20 / 3 / 3 / 12 / 2 / 2.
- **`checks/icdpick.py`** shows `v56k_bench` would stage exactly the arm's DLL: `c8a1f86d` `0.1.104`, or `7cc87709` `0.1.106-quality`. The downgrade guard allows it over 0.1.100, 0.1.104 and 0.1.106-quality. Without `V56K_CLEANROOM_ICD`, the bench would stage this checkout's `out/` build (0.1.105, `d5f799ba`), and `icdpick.py` refuses that (re-checked after the review: exit 1).
- **`games_gone.py --selftest`** under the guard: 11 checks of every wait and close decision against a simulated box, ok. The `put_back` plan and the EXIT trap's release are printed.
- **`trishot.py` (through `xshot.py`)** accepts every option the shots pass.
- **`framecmp.py`** runs on the xstrips gate's real frames.
- **`q106sum.py` on a synthetic good set** (`checks/mksyn.py`): real 0.1.104 results rows, real ICD logs, and the xstrips gate's real frozen frames, with only the md5s and build tags rewritten. It exits 0:
  - the repeat noise is not called a difference;
  - the planted `lodbias:` exemption is reported;
  - the control sees 7 px.
- **`q106sum.py` on seven planted faults:** it reports all seven and exits 1.
- `bash -n run_gate.sh`: ok.
- The first dry run failed every round's plan. `v56k_aa_round.py` refuses a cells file whose first cell for a title does not end in `_warm`, and the warm-ups were named `<title>_warm_<round>`. `checks/mkcells.py` now names them `<title>_warm`.

**To arm it (coordinator only):** decide its place relative to `deploy0104` in `../../perf_1221/QUEUE.txt`. Either box state works. Then create `READY` here.

### The gate's mutation check

**19 mutants** of `run_gate.sh`, each a scratch copy run against every case of `test_icd0106q_gate.py` that runs the gate: 26 cases, each parameter set on its own. The tests on the reviewed file and the dry run are left out. **18 killed, 1 equivalent.**

| mutant | killed by (cases failing) |
|---|---|
| the steps not in their own session (no `setsid`) | 19, e.g. a signal to the group mid-round |
| the steps left with SIGINT ignored (no `--default-signal=INT`) | 10: they ignore the stop |
| one `wait` in `run_step` | 1: three signals during one put-back step (a second restore would start beside the first) |
| the step stopped with SIGTERM first | 10: no `finally` ran |
| the EXIT trap without `put_back` | 13 |
| no `games_gone.py` | 15 |
| `games_gone.py`'s answer ignored | 1: a game that stays |
| no `box_state.py` at the end | 20 |
| no second restore try | 2 |
| the end path's put-back not made quiet | 4 |
| `CLEANED` set before the end path's put-back | 1: an untrapped signal mid-restore (the EXIT trap would only release the hold) |
| `on_signal` not back on the gate's own output | 5: the gate's messages land in the round's log |
| the quiet trap's message into the step's file | 1: a signal during the last `box_state.py` |
| `icdlog.py fetch` outside `run_step` | 1: every box step in its own session |
| the EXIT trap release-only once the end path starts (the reviewed shape) | 13 |
| no USR1 trap | 1 |
| the quiet trap without USR1/USR2/ALRM | 2 |
| `on_exit` without `stop_child` | 4: PIPE, XCPU or VTALRM mid-round, VTALRM mid-restore |

The two cases for a signal ignored when the gate started were added after that matrix ran and were checked on their own. Without `setsid` the SIGINT case fails: the group's SIGINT reaches the round. The SIGHUP case is a characterization, and no mutant of the gate changes it: every child inherits the ignored SIGHUP.

**Equivalent:** `on_signal` without its own `stop_child`. `on_exit` stops the step anyway, the same way. Only the label in the message changes (`SIGTERM:` against `the gate is ending:`).

Earlier runs of this check had more survivors, and each got a test:
- `run_step` with one `wait` survived the first run. The three-signals test was added for it.
- `on_exit` without `stop_child`, and `CLEANED` set before the end path's put-back, survived the next one. Both looked equivalent, because no trapped signal can reach those paths. But bash also runs the EXIT trap for a signal the gate does not trap, so both were real. The PIPE, XCPU and VTALRM tests were added for them.

## Files

| file | what |
|---|---|
| `opengl32_retail_v0.1.106-quality_7cc87709.dll`, `MD5SUMS` | the candidate, built from `455aae9` (dev host only). The first build `9d55b460` is removed |
| `run_gate.sh` | the gate (not armed), rewritten after the review |
| `games_gone.py` | `put_back`'s first step: waits for the games that load the ICD to leave, asks one that stays to close (`WM_CLOSE`), never forces; `--selftest` |
| `checks/run_gate.pre-review.txt` | the gate as reviewed (md5 `2fc0a7cfec15baa87597ed1dfd1790a2`), kept because `test_icd0106q_gate.py` shows its faults on it |
| `cells_<round>.json` (9), `checks/mkcells.py` | the cells and their generator |
| `q106sum.py` | the gate's table and verdicts (reads files only); `--logs` for any copies of the ICD's log |
| `checks/guard.py` | a copy of `perf_1221/glide094j_copyplan/checks/guard.py`, plus a two-line note on where it came from |
| `checks/icdpick.py`, `checks/mksyn.py`, `checks/dryrun.log` | the dry run's ICD-choice check, the synthetic sets, the dry-run output (regenerated after the review) |

The tests live in the repo's `tests/`: `tests/python/test_icd_quality_source.py`, `tests/python/test_icd0106q_gate.py`, `tests/python/test_icd_lodbias_real.py` + `tests/native/harness/icd_lodbias_real.c`, `tests/native/test_icd_lodbias_rule.c` + `tests/native/fxlodbias_pin.h`, `tests/python/test_icd_unsubclass_real.py` + `tests/native/harness/icd_unsubclass_real.c`, and the other fixes' harnesses named above.

## Unproven

- **Every hardware claim:** speed equal, the frames identical, the logs.
- **Whether any title sets `GL_TEXTURE_LOD_BIAS_EXT`,** and so where I4 changes a frame. The I4 pair may show 0 px: 0.1.104's forced bias may already have reached both TMUs through single-texture setups before the frozen frame.
- **DOOM 3, Quake II and TSE frames** are not compared, only their logs.
- **DOOM 3's bias.** It may use the per-object bias, which no path reads.
- **I4 on a Voodoo 2 or 3.** The review's finding and its fix are proven on the true code over a model of Glide's registers (h3/cvg open the TMUs at 0.0: their `gsst.c`), not on a Voodoo 2 or 3. The gate runs only on the V5 6000, where the open value is 0.5 and the first build's extra writes changed no TMU.
- **The gate's put-back on the box.** `put_back`, the signal handling and `games_gone.py` are tested on the host with every box step recorded or faked; none has run against `.124`. `games_gone.py`'s close is `taskkill` without `/f` through the agent, the same as `v56k_bench`'s `graceful_kill`.
- **The gate's host needs** `setsid` and `env --default-signal` (util-linux, and coreutils 8.31+ or uutils as here); it checks for both and refuses to start without them. SIGKILL to the gate stops it with the box as it is and the hold unreleased (the hold expires after 300 min). A stdout reader that goes away is not handled (above).
- **FXT1:** the software fallback and `glGetTexImage` were never exercised on the box. The >8:1 aspect scaling issue is pre-existing and not fixed.
- **The I10 guard in a real game.** It is reached only when a game creates a context from inside its own window procedure, during the create's activation pump. Whether any title does that is unknown.
- **The implementer's quality-test mutants** (Q1-Q11, Q13) were run at the stamp `aeb95f4` and not again at `455aae9`. The review's QR1-QR7 were run at `455aae9`.
- **Core Mesa's per-error `MESA_DEBUG` getenv** is unmeasured.
