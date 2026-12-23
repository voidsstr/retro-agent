# ICD candidate 0.1.106 = 0.1.105 + 0.1.106-quality, plus a LOD-bias early exit. Gate written and dry-run, NOT armed

Clean-room lane, 2026-12-23. Our MesaFX ICD for the Voodoo 5 6000 in `.124`.

- **What it is:** ICD 0.1.105 (the release candidate) merged with the 0.1.106-quality fixes (I4, I5, I8, I10, the FXT1 fetch row).
- **What is new in it:** one commit on the merge. `fxSetupLodBias` returns at once for a TMU that no bias has touched, and the I4 fields move into struct padding.
- **Why:** the 0.1.106-quality gate read Quake II **-0.45 % against 0.1.104 in every pair**. This build removes the two suspects in the merge's own code.
- **No speed win is claimed.** Nothing here ran on `.124`. The gate below measures it.
- **The gate is written and dry-run. It is NOT armed:** there is no `READY` file and no queue line. This worktree's `scripts/benchmarks/v56k_bench.py` was replaced with master's at 03:33 (not by this job), and the dry run was repeated with it. To arm it: add the queue line, then `READY`. The queue line (relative to `perf_1221`) is:

      ../perf_1223/icd0106 ../perf_1223/icd0106/run_gate.sh

## What 0.1.106 is

| | |
|---|---|
| base | `retro3dfx-0105` **`b42ed8d`**, ICD 0.1.105, DLL `a73eb2b5` (`perf_1221/icd0105`) |
| merged | `retro3dfx-0106-quality` **`455aae9`**, the 0.1.106-quality candidate, DLL `7cc87709` (`perf_1222/icd0106q`). Merge base `372aa8a` (0.1.104) |
| merge commit | **`61e0fb9`** (`61e0fb9826dcb4d25c180ff5b690e4a1278efe38`), a real merge: parents `b42ed8d` and `455aae9` |
| exit commit | **`88d45a2`** (`88d45a2226304b65c39b60d6ea65a8cdf878f81a`): the early exit and the field placement. 3 files, +74 -12 |
| branch | `retro3dfx-0106` on `voidsstr/retro3dfx-gl` (MIT, Mesa). The candidate tree is `voodoo-cleanroom/build/cand-0106/` (gitignored) |
| build | the candidate tree's own `build-mesafx-retail.sh` and `.buildnum` (105, so build 106): mingw `i686-w64-mingw32-gcc` 13, `-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse`. Never the main tree's `out/` |
| tag | `[voodoo-cleanroom 0.1.106]` |
| DLL | `opengl32_retail_v0.1.106_8b5f1da7.dll`, md5 **`8b5f1da7c7a72098219d5c37441ffd48`**, **2,941,498 bytes**. In this folder, never committed (`MD5SUMS`) |

## The merge: two one-line conflicts, both resolved so each parent's line stays

Everything else merged with no conflict. Checked: the merged tree's diff from `b42ed8d` equals `372aa8a..455aae9`, and its diff from `455aae9` equals `372aa8a..b42ed8d`, except for these two lines.

**`fxsetup.c`, the include list.** 0.1.105 added `fxd3psse.h` and 0.1.106-quality added `fxlodbias.h` after the same line. (The conflict is this include line, not a switch block.) Both stay, `fxd3psse.h` first:

```
@@@ -44,7 -44,7 +44,8 @@@
  #include "fxstrip.h"    /* [retro3dfx 0.1.102 candidate] RETROGL_STRIPS */
 +#include "fxd3psse.h"   /* [retro3dfx 0.1.105 candidate] RETROGL_D3PALSSE */
+ #include "fxlodbias.h"  /* [retro3dfx 0.1.106 I4] the LOD bias rule */
```

**`fxdd.c`, the build tag.** Each parent named itself. The merge names 0.1.106:

```
- static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.105]";
 -static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.106-quality]";
++static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.106]";
```

## Quake II's cost: what was done about it

The 0.1.106-quality gate (A = 0.1.104, B = 0.1.106-quality) read Quake II 1024x768x32 slower in all four pairs: **-0.35, -0.63, -0.52, -0.29 %, mean -0.45 %**. B's mean was 0.77 fps under A's, beyond A's own spread of 0.50. The other titles were level or faster: DOOM 3 +0.00 %, Quake III 16-bit +0.27 %, 32-bit +0.08 %, RtCW +1.19 % (pairs -1.98 to +4.37 %), TSE +0.30 % (`perf_1222/icd0106q/q106sum.txt`). That gate had no Counter-Strike. Two things in 0.1.106-quality's own code could cost time per texture setup. Both are addressed. Whether either was the cost is **not known**.

### 2a. The early exit in `fxSetupLodBias`

**What 0.1.106-quality did.** I4 made `fxSetupLodBias` the one writer of the LOD bias. It ran the whole rule at every texture setup, twice for a two-TMU setup: `fxlb_open_bias`, `fxForcedLodBias`, `fxlb_pick` and the shadow compare. It did that even for a context that never sets a bias and so never writes one. 0.1.105 ran none of that on the double-TMU path.

**What 0.1.106 does.** `fxSetupLodBias` is now an inline test of one pointer per TMU:

```c
static __inline void
fxSetupLodBias(fxMesaContext fxMesa, GrChipID_t tmu, GLuint unit)
{
   if (tmu < 2 && fxShadow.sh_lbidle[tmu] == (void *) fxMesa)
      return;
   fxSetupLodBiasRule(fxMesa, tmu, unit);   /* 0.1.106-quality's body, noinline */
}
```

- **When it is set.** `fxSetupLodBiasRule` sets `sh_lbidle[tmu] = fxMesa` only after a run that wrote nothing, in a context with **no application bias on either unit, no forced bias (FX_LOD_BIAS or the AA bias), and no bias written** in that context. Then the rule picks the open bias whatever unit the TMU samples, and the TMU's shadow already holds it. Every later run would write nothing and change nothing.
- **When it is dropped.** Any bias write, to any TMU, by any context. `fxSetupLodBiasChanged()`, which `fxDDTexEnv` calls when the application sets a bias. The shadow reset's `memset(0xff)`, at a board open, a context switch and a context creation.
- **What it costs.** One load, one compare and a branch per setup, instead of the rule.
- **Why one pointer per TMU, not one flag per context.** A per-context flag was tried first and is **not equivalent**. It skips the rule's reset-to-open step for a TMU not set up yet. After the context's first write, that TMU's next setup then writes the open bias again: one extra `grTexLodBiasValue`. The native test below catches that design.

**In the DLL** (`objdump -d`, 8b5f1da7). The test is inlined into every setup path. `0x63596ca0` and `0x63596ca4` are `fxShadow.sh_lbidle[0]` and `[1]`.

| setup path | the exit as built |
|---|---|
| split texture, `fxSetupSingleTMU_NoLock` | 2 exits: `cmp 0x63596ca0,%edi` and `cmp 0x63596ca4,%edi` |
| point-cast single TMU | 1 exit: `cmp 0x63596ca0(,%esi,4),%edi` at `634bfa10`, after `cmp $0x1,%esi; jle` (the `tmu < 2` test) |
| two-TMU, `fxSetupDoubleTMU_NoLock.constprop.0` | 2 exits: `cmp 0x63596ca0(,%edi,4),%eax` then a call; `cmp 0x63596ca0(,%esi,4),%eax` then a tail `jmp _fxSetupLodBiasRule` |

`fxSetupLodBias` has no symbol (inlined). `fxSetupLodBiasRule` is 98 instructions, SSE1 only. `fxSetupLodBiasChanged` is 3.

**The equivalence proof: `tests/native/test_icd_lodbias_exit.c`.** It compiles BOTH versions' text verbatim from the fork (`tests/native/fxlbexit_pin.h`, which `tests/python/test_icd0106_lodbias_exit.py` generates and holds to the fork byte for byte). It drives them in lockstep over a model of their callers and compares every `grTexLodBiasValue` call (TMU and float bits) after every event.

| covered | how |
|---|---|
| both board kinds | a Voodoo 3 (Glide opens every TMU at 0.0) and a Voodoo 5 (0.5) |
| the forced bias | six configurations: none; FX_LOD_BIAS -0.5; FX_LOD_BIAS 0.5 (the Voodoo 5's open bias); AA with RETROGL_AA_LOD_BIAS -0.5 in both contexts or in one; AA with an AA bias of 0 |
| an application bias | `glTexEnv(GL_TEXTURE_LOD_BIAS_EXT)` on unit 0, 1 or 2 with 0.0, 0.5, 1.0, -0.5 or 9.0, before and after resets. Mesa calls the driver only when the value changes, and so does the model |
| shadow resets | the board-open reset; a context switch (`grGlideSetState` then the reset); a context destroyed and created again at the same address. Also a switch with NO reset, which the real code never does: the exit does not lean on it |
| one-TMU and two-TMU setups | single TMU0 or TMU1 for unit 0 or 1; a split texture (TMU0 then TMU1); two-TMU multitexture in both residency orders; a one-TMU board (unit 0 and TMU0 only) |
| inputs that are not constant | every value above changes mid-sequence: biases set and changed, forced bias per context, writes by the other context |
| sequences | every 4-event sequence of the two-TMU alphabet (27 events): **6,377,292**; every 6-event sequence of the one-TMU alphabet and of a two-TMU core: **12,000,000** each; 18,000 random sequences of 48 events; and the sequences that sink each wrong design |

Checked after every event: **equivalence** (the same calls, in order), **scope** (the rule ran at every setup of a context that is not idle), **fires** (in an idle context the rule runs once per TMU, then not again until a reset, a write or an application bias). Result: **PASSED**. Setups 13,993,135; exits fired 1,057,365; rule runs 12,935,770; `grTexLodBiasValue` calls 6,134,969 in each version. `test_icd0106_lodbias_exit.py` also runs the real setup paths of `88d45a2` through the `icd_lodbias_real.c` harness (12 runs, identical to `455aae9`'s).

### 2b. The struct layout

I4 declared `lodBiasSet[2]` and `lodBiasWritten` after `haveGlobalPaletteTexture`. The 2 bytes of padding there cannot hold 3. Measured with the build's own compiler and flags (`checks/ctxlayout.py`: `offsetof`/`sizeof` read back from the compiled assembly, checked against DWARF):

| | 0.1.105 `b42ed8d` | 0.1.106-quality `455aae9` (and the bare merge `61e0fb9`) | 0.1.106 `88d45a2` |
|---|---|---|---|
| `lodBiasSet[2]` | - | 1454 (line 22) | **2577** (line 40) |
| `lodBiasWritten` | - | 1456 (line 22) | **2579** (line 40) |
| members moved | - | **40**, +4 bytes each: `d3state` (1456 -> 1460) through `rendererString` (2732 -> 2736) | **0** |
| members onto another 64-byte line | - | **5**: `cfRasterOK`, `cfFaceSetup`, `lsCandidate`, `d3palInHw` (line 22 -> 23), `clipMinX` (39 -> 40) | **0** |
| `sizeof(struct tfxMesaContext)` | 2828 | 2832 | **2828** |

**Placement chosen:** the 3-byte hole after `fsaa` (offset 2577, line 40). The rule already reads that line: `fxForcedLodBias` reads `fsaa` (2576), and the rule reads `type` (2580) for the board's open bias. So the three new bytes add no line to the rule, and nothing of 0.1.105 moves. The holes in 0.1.105:

| offset | bytes | after |
|---|---|---|
| 1057 | 3 | `bgrOrder` |
| 1069 | 3 | `clearA` |
| 1329 | 3 | `snapVertices` |
| 1415 | 1 | `windowed` |
| 1454 | 2 | `haveGlobalPaletteTexture` |
| 2517 | 3 | `s2split` |
| 2526 | 2 | `zbiasOn` |
| 2533 | 3 | `zbiasExact` |
| 2577 | 3 | `fsaa` (used) |

`tests/python/test_icd0106_layout.py` pins it: no 0.1.105 member moves, `sizeof` stays 2828, and a scratch copy with the fields moved back into the middle fails.

### 2c. The rest of 0.1.106-quality's diff (`372aa8a..455aae9`), read for new per-draw, per-vertex or per-setup work

| claim | verdict | why |
|---|---|---|
| I5's memsets are shadow-off only | **confirmed** | the new `memset`s of the classic combine shadows (`18e4f5d`) are on the `RETROGL_EXT_SHADOW=0` path only. The default (shadow on) runs no new code |
| I8 is a speedup | **confirmed** | `2e8d051`: `getenv("FX_TRACE_TEX")` at every `glTexImage2D` becomes one static read. Upload path only |
| I10 is create/delete only | **confirmed** | `aad56e2` touches `wglCreateContext` and `wglDeleteContext` only |
| the FXT1 fetch row runs only for FXT1 texel fetches | **confirmed** | `4ee3ce5`: `fxt1_fetch_width` is called only in the four `fetch_texel_2d_*_fxt1` functions. Those run only when Mesa reads FXT1 texels itself: the software fallback and `glGetTexImage` |

- **I4 is the only new per-setup work**: two rule runs per double-TMU setup where 0.1.105 had none. The split and point-cast paths replaced 0.1.105's `fxForcedLodBias` call and compare with the rule. `fxDDTexEnv`'s bias block sets a flag and logs once. 88d45a2 cuts all of that to the exit above for an idle context.
- `fxdd.c` changed only the tag. No per-vertex change anywhere.

## The build and its checks

| check | result |
|---|---|
| compiler warnings (`mesa.log`) | 543, the same set as the 0.1.106-quality build's |
| imports, per DLL, against 0.1.105 `a73eb2b5` | identical: gdi32 17, glide3x 67, kernel32 43, msvcrt 52, user32 16 (195) |
| SSE2 | none, in 5,975 functions (`.124`'s Athlon XP has SSE1 only) |
| tag in the strings | `[voodoo-cleanroom 0.1.106]` present; `0.1.105` and `0.1.106-quality` absent |
| the I4 log line | present (`lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT ...`), absent from `a73eb2b5` |
| changed functions (`nm`) | new: `_fxSetupLodBiasRule`, `_fxSetupLodBiasChanged`. Every other symbol difference against 0.1.105 is inlining |

## Tests

**New tests (this candidate):**

| file | what | result |
|---|---|---|
| `tests/native/test_icd_lodbias_exit.c` + `tests/native/fxlbexit_pin.h` | the exit's equivalence proof (2a) | PASSED |
| `tests/python/test_icd0106_lodbias_exit.py` | generates and holds the pin to the fork, builds and runs the native test, runs the real setup paths, and the mutation check below | 18 passed |
| `tests/python/test_icd0106_layout.py` | 2b: nothing of 0.1.105 moves, `sizeof` 2828, and a field moved back into the middle is caught | 4 passed |
| `tests/python/test_icd0106_gate.py` | the DLL (md5, tag, I4 line, symbols, no SSE2, imports), the clone (both parents, the exit commit, the resolutions), and the gate (below) | see "The test runs" |

**Mutation check of the exit** (scratch copies of the pin, built and run by `test_icd0106_lodbias_exit.py`). All 8 caught:

| mutant | caught by |
|---|---|
| the exit fires with an application bias set | equivalence, scope |
| the exit fires after a bias was written (the write does not drop it) | equivalence, scope |
| the idle test leaves out `lodBiasWritten` | scope |
| the exit fires with a forced bias (the idle test leaves out `forced`) | scope |
| `fxDDTexEnv` does not drop the entries | equivalence, scope, fires |
| one flag for the whole context (the first design) | equivalence, fires |
| the exit never fires | fires |
| the reset keeps the entries (`-DFXLBX_RESET_KEEPS_IDLE`) | equivalence, fires |

Two of them (`lodBiasWritten` left out, `forced` left out) change no `grTexLodBiasValue` call in the model (the test's two `-DFXLBX_NO_SCOPE` runs show it). The scope check catches them anyway, because the exit is only meant for an idle context.

**Layout mutation:** the I4 fields moved back after `haveGlobalPaletteTexture` fail `test_icd0106_layout.py` (40 members moved).

### The test runs (2026-12-23, this worktree)

- **Native:** every `tests/native/test_icd_*.c` built as `run_all.sh` builds them (`gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs ... -lm`), except `test_icd_nv10_match.c` and `test_icd_nv10_hw.c` (another running job's files). **21/21 binaries pass, 252/252 counted tests plus the exit proof, no compiler warnings.**
- **Python, this checkout** (`python3 -m pytest tests/python/test_icd*.py -p no:cacheprovider`, its own clone `088f007` on `retro3dfx-0105-texround`, with every file of this folder final): **1170 passed, 1 skipped** in 7 min 20 s. The skip is `test_icd_caps_source.py`'s check of the main tree's clone, which this checkout does not read. The three `test_icd0106_*` files read the candidate tree themselves.
- **With the candidate as the clone.** A scratch root whose `voodoo-cleanroom/build/retro3dfx-gl` is the candidate at `88d45a2`, with this tree's tests as they stood at 02:09. The same ICD tests plus `test_cleanroom_glide_error_callback.py` and `test_cleanroom_heap_span_arrays.py`: **1104 passed, 4 failed, 1 skipped**.
  - `test_icd_caps_source.py::test_the_pin_is_the_forks_fxcaps_byte_for_byte` was already failing: it fails the same way with 0.1.105 `b42ed8d` as the clone. The pin waits on 0.1.105's own last verdicts and is not changed here.
  - The other 3 are the ones 0.1.106-quality's README lists as changing when 0.1.106 ships: `test_icd_lodbias_default.py` (both tests: `fxForcedLodBias` now has one caller and `fxDDTexEnv` no longer writes the bias) and `test_icd_statetex_source.py::test_each_wrapper_is_one_test_then_the_old_call_when_off` (I5's memset).
  - `test_icd_build_tag_source.py` passes: the tag is digits again.

## The gate (`run_gate.sh`): written, dry-run, NOT armed

**Arms:** **A** = ICD 0.1.105 `a73eb2b5` (`perf_1221/icd0105`, the release). **B** = 0.1.106 `8b5f1da7` (this folder).

`v56k_bench` reads `V56K_CLEANROOM_ICD` once per process, and `v56k_aa_round` hands its environment to every cell, so the arm changes between rounds. Twelve rounds, **A B A per title group**, in ONE clean cfg 5 boot (4 chips, no AA, through `v56k_aa_round`'s safe-reboot). `checks/mkcells.py` writes the cells and pieces.

**Run order:**

| # | round | arm | what | pieces |
|---|---|---|---|---|
| 1 | `cs_a1` | A | Counter-Strike 1.6 1024x768x32: 4 warm-ups + 2. Makes the clean boot | 1 |
| 2 | `cs_b` | B | Counter-Strike: 3 warm-ups + 4 | 1 |
| 3 | `cs_a2` | A | Counter-Strike: 3 warm-ups + 2 | 1 |
| | calibration | | `pagereads.py --calib after_cs` | |
| 4 | `main_a1` | A | Quake II 1024x768x32, RtCW 1024x768x16, Quake III 1024x768x32 and x16: each 1 warm-up + 2 | 5 |
| 5 | `main_b` | B | the same, each 1 warm-up + 4 | 7 |
| 6 | `main_a2` | A | the same, each 1 warm-up + 2 | 5 |
| 7 | `tse_a1` | A | Serious Sam TSE 1024x768x32: 1 warm-up + 1 | 1 |
| 8 | `d3_a1` | A | DOOM 3 640x480x32: 1 warm-up + 1 | 2 |
| 9 | `tse_b` | B | TSE: 1 warm-up + 2 | 1 |
| 10 | `d3_b` | B | DOOM 3: 1 warm-up + 2 | 3 |
| 11 | `tse_a2` | A | TSE: 1 warm-up + 1 | 1 |
| 12 | `d3_a2` | A | DOOM 3: 1 warm-up + 1 | 2 |
| | calibration | | `pagereads.py --calib after_d3` | |
| 13 | shots | A, B | `q3a32 q3b32 q3a32r`, `q3a16 q3b16 q3a16r`, `rta16 rtb16 rta16r`, then `q3a32L q3b32L` (FX_LOD_BIAS=1) | 11 |

- **Why this order.** Counter-Strike runs first: a forced close slows it for the rest of the boot (FINDINGS 2026-12-22 21:15). DOOM 3 and TSE, the titles the bench may force-close, run last. Each title group has A runs on both sides of B.
- **76 cells (48 timed, 28 warm-ups), 30 `v56k_aa_round` invocations, 11 shots.** Only the gate's very first piece may reboot; every later one passes `--no-reboot`.
- **Pieces.** Each round runs as pieces, one `v56k_aa_round --only <cells>` each. Counter-Strike and TSE are one piece. Quake II and RtCW share one, Quake III 16-bit is one. **Every Quake III 32-bit cell and every DOOM 3 cell is its own "P" piece**, so the page-read counter can be read right before and after it.
- **The system ICD.** Counter-Strike and TSE stage no ICD. Before each of their rounds, `games_gone.py` waits for every game that loads the ICD to leave, and `restore_icd.py --icd <arm> --want <md5>` installs the arm as the system ICD and reads it back. The Quake lanes stage the arm as each game's `retrogl.dll`; RtCW and DOOM 3 stage it as the system ICD.
- **The downgrade guard.** `v56k_bench` refuses to stage an ICD older than the one there. Staging 0.1.105 over 0.1.106 is a downgrade, so exactly the steps that need it run with `V56K_ALLOW_ICD_DOWNGRADE=1`: **`main_a2/q2rt`, `main_a2/q3_32_warm`, `shot:q3a32r`, `shot:q3a16r`, `shot:rta16r`**. `checks/icdpick.py --list` derives that list by replaying every stage against the bench's real guard, from both box states. The dry run checks each step's choice and the list.
- **The ICD log.** `C:\retrogl.log` is cleared before every round and fetched after it (`icdlog_<round>.log`). Each shot gets its own (`icdlog_shot_<label>.log`).
- **The shots.** `trishot.py` through `xshot.py` (60 s to close): demo frame 300, no HUD, two `vcrctl fbshot --clut` captures 3 s apart that must be identical. `gatebox.py alive` after each: a wedged board stops the gate.

**What `g106sum.py` judges** (exit 1 on anything missing or wrong):

1. **Cells.** Every timed cell has a row, status ok, the arm's ICD md5, the box's Glide md5, an fps and a time stamp.
2. **Speed.** Per title: B fails when `mean(A) - mean(B) > max(range(A), 0.1 fps)`. A must have runs before and after B. **Quake II also fails** when B is slower in every pair (a1-b1, ...) and the pairs' mean is -0.25 % or lower. 0.1.106-quality's real Quake II rows fail both rules (gap 0.77 > 0.50; every pair slower, mean -0.45 %). `test_icd0106_gate.py` runs that.
3. **Logs.** 0.1.106-quality's I7 rule: no process that wrote one line (digits folded) 100 times or more, or more than 400 lines (0.1.104 and 0.1.105 write 43-146 a process). And no `lodbias:` line from an A process: 0.1.105 cannot print it.
4. **Frames.** In each triple (A, B, A again), the pixels where B differs from both A shots, over the rows stable in all three: **0 in Quake III 32 and 16 bpp and RtCW 16 bpp**. The control (A against A with FX_LOD_BIAS=1) **must differ**, or the comparison is blind. The I4 pair (A and B, both with FX_LOD_BIAS=1) is reported. Each shot's game log must name its arm's build.
5. **Reported only:** the page reads and the DOOM 3 and TSE close times (below).

**Reported only: DOOM 3's memory.** `.124` has 255 MB RAM against DOOM 3's 384 MB minimum. `pagereads.py` reads XP's cumulative hard page-read counter (`wmic path Win32_PerfRawData_PerfOS_Memory get PageReadsPersec`, one short EXEC) right before and after every DOOM 3 cell and every Quake III 32-bit cell, into `pagereads.csv`. The bench's quiesce kills `wmiprvse.exe`, so the first read after it starts a new WMI provider and pays for that itself. The calibration reads three times with a `wmiprvse` kill between the first and second, so the cost of a read is known.

**Reported only: how long each DOOM 3 and TSE close took.** Master's `v56k_bench.py` (`3288fa10`, `73092078`) records no close duration. It gives DOOM 3 60 s to close and notes a forced close in the row. So `g106sum.py` computes it from each piece's kernel ring (`ring_cfg5.txt`), as the 23:40 FINDINGS entry did: for the game's process in the cell's time window, the board back (`SLI/AA off`), the desktop mode set, and Glide's views released. Measured on earlier rings: a clean DOOM 3 close releases its views 7.4 to 9.9 s after the board is back; a forced one has no release at all. **TSE releases its views 0.3 to 0.5 s after "Glide asked" even when force-killed**, so for TSE the ring cannot tell a clean close from a forced one: the bench's note says which.

### The box goes back as found, however the gate ends

From 0.1.106-quality's reviewed gate, kept whole:

- **The hold.** Before anything is written: the md5 and tag of every DLL, the plan files (`mkcells.py --check`), no evidence of an earlier run here, the box in one of the two states it can be in (`box_state.py`: 0.1.100 + Glide 094g, or 0.1.104 + 094i), and no `glide3x.dll` beside a game (`local_glides.py`). Then an autodeploy hold under the gate's own name (`perf_1221/icd0105/gatebox.py hold --by`), refreshed before every step and released by that name only.
- **`put_back`.** `games_gone.py` waits for every game that loads the ICD to leave and asks one that stays to close with WM_CLOSE, never forced. Then `restore_icd.py --local` puts the ICD found back as the system ICD and every game-local copy (three tries). Then `box_state.py` and `local_glides.py` read the box. The end path runs it before it marks the gate `CLEANED`. The EXIT trap runs it whenever the gate ends before that, then releases the hold.
- **Every step that talks to the box runs in its own session** (`run_step`: `setsid env --default-signal=INT`). A signal to the gate's process group never reaches it.
- **Signals.** INT, TERM, HUP, USR1, USR2 and ALRM end the running step the way it ends cleanly: SIGINT, which `v56k_aa_round`, `v56k_bench` and `trishot` take as an asyncio cancel and run their `finally` blocks for. The gate waits for it (`GATE_STOP_WAIT`, default 180 s; then a second SIGINT, then SIGTERM, each said) and only then puts the box back. During the put-back those six are reported and ignored. Any other signal bash ends on (PIPE, XCPU, VTALRM, ...) runs the EXIT trap at once, which stops the step the same way and puts the box back; then bash ends with that signal.
- **Run it with stdout to a FILE.** The queue does (`run_gate.log` in this folder). A closed `| tee` would end it through SIGPIPE.

### Time

About **2 h 20 min** (2 h 05 to 2 h 40), from 0.1.106-quality's gate (1 h 44 min for 58 cells and 11 shots) and its measured parts:

| part | estimate |
|---|---|
| Counter-Strike, with the one reboot (about 5 min) | 21 min |
| Quake II, RtCW, Quake III | 35 min |
| TSE | 28 min |
| DOOM 3 (master's bench gives it 60 s to close) | 38 min |
| shots | 15 min |
| page reads, calibration, system ICDs, put-back, the table | 4 min |

### The dry run (`DRY_RUN=1`, `checks/dryrun.log`, for `DRY_STATE=0104` and `0100`): exit 0 both times. Nothing talked to the box

- Every Python step the dry run executes runs under `checks/guard.py`, which blocks any socket, child process or exec.
- **Each piece's plan** through `v56k_aa_round.py --dry-run`: 30 plans, each with exactly the piece's cells as bench runs.
- **Each of the 41 steps' ICD choice and downgrade guard** (`checks/icdpick.py`, the bench's own `identify`/`prepare`/`stage_icd` and `guard_icd_downgrade` against a fake box that holds what the gate's earlier steps staged). The gate's steps are icdpick's plan in its order, and its `ALLOW` list is exactly the steps the guard would refuse.
- `games_gone.py --selftest` (11 checks) and `pagereads.py --selftest`.
- **`g106sum.py` on synthetic sets** built from earlier gates' real rows, logs, rings and frames (`checks/mksyn.py`): the good set gives `PROBLEMS: none`. The faults set plants ten faults and gets exactly twelve problem lines: a cell on the wrong ICD, a missing DOOM 3 row, 0.1.106-quality's real Quake II cost (both rules), a TSE gap, a `lodbias:` line from A, a per-frame log writer, a shot log naming the wrong build, B-specific pixels in Quake III 16 and RtCW 16, and a blind control.
- `g106sum.py --ring` on the d3redo's real ring: the clean close of pid 988 released its views +9.94 s after the board came back.
- `trishot.py --help` takes every option the shots pass; `framecmp.py` on the xstrips gate's real frames.
- **Which bench.** The dry run was first made with this worktree's older bench (02:49). The functions it leans on (`icd_downgrade`, `guard_icd_downgrade`, `_ver_tuple`, `cleanroom_version`, `_cleanroom_icd`) are byte-identical in that copy and master's (AST md5), and so are their call sites. At 03:33 master's copy was put in this worktree (md5 `54c0b054`, the same as `origin/master` and `73092078`). The dry run was repeated with it at 03:38: `checks/dryrun.log` is that run. Its output is the same as the first run's, line for line, apart from the clock.

### The gate's own tests (`tests/python/test_icd0106_gate.py`)

The real `run_gate.sh`, in a scratch repo, with `python3` replaced by a recorder. A round or shot named in `SHIM_FAKE_*` runs a real-Python fake shaped like the tool (asyncio, `subprocess.run` of an asyncio child, `finally` blocks logged). No recorder or fake opens a socket. It covers:

- the full run and both box states; a box in neither state; a Glide beside a game before (refused) and after (fails); earlier evidence; plan files that are not the plan; a refused hold; a hold lost mid-gate;
- a failed piece; a game that stays (the ICD is never touched under it); a game running before a system-ICD round; a failed restore tried again; a box not as found; a wedged board after a shot; a board whose health is unknown; a failed page read (reported, the gate goes on);
- **what each step runs with:** every piece and shot on its arm's DLL, `V56K_ALLOW_ICD_DOWNGRADE=1` exactly on the five steps, `--only` the pieces file's cells, `--no-reboot` on all but the first piece; the system ICD before every CS and TSE round; page reads around every P piece and nowhere else, the two calibrations; the hold refreshed before every step;
- INT, TERM, HUP, USR1 and ALRM to the group mid-round; TERM to the gate alone; INT and HUP ignored when the gate started; an interrupted shot; one and three signals during the put-back and one during the last `box_state.py`; PIPE, XCPU and VTALRM mid-round and VTALRM mid-restore; a second signal during the EXIT trap's put-back; every box step in its own session with SIGINT at its default;
- the dry run for both states; the speed rule on 0.1.106-quality's real Quake II rows and on made-up ones; icdpick's list for both states; the helpers' selftests; the DLL; the clone; this README.

**The gate's mutation check** (`checks/mutate.py`: each mutant a scratch copy of `run_gate.sh`, run against every case of `test_icd0106_gate.py` that runs the gate, `ICD0106_GATE_UNDER_TEST=<copy>`, stopping at the first failure).

**22 mutants, all killed** (`python3 checks/mutate.py`, 2026-12-23):

| mutant | the fault | first case that failed |
|---|---|---|
| `no-setsid` | a step runs in the gate's own session | `test_a_signal_to_the_gates_group_mid_round_ends_the_round_cleanly_then_puts_the_box_back` |
| `sigint-ignored` | a step starts with SIGINT ignored (no --default-signal) | `test_a_signal_to_the_gates_group_mid_round_ends_the_round_cleanly_then_puts_the_box_back` |
| `stop-with-term` | the running step is stopped with SIGTERM (no finally blocks) | `test_a_signal_to_the_gates_group_mid_round_ends_the_round_cleanly_then_puts_the_box_back` |
| `no-exit-trap` | no EXIT trap | `test_a_full_run_puts_the_box_back_before_it_is_marked_clean` |
| `no-term-trap` | SIGTERM untrapped | `test_a_signal_to_the_gates_group_mid_round_ends_the_round_cleanly_then_puts_the_box_back` |
| `cleaned-early` | the end path marks the gate CLEANED before it puts the box back | `test_a_signal_the_gate_does_not_trap_mid_put_back_starts_the_put_back_over` |
| `no-quiet-end` | a signal during the final put-back stops it | `test_a_signal_during_the_final_put_back_is_reported_and_the_restore_finishes` |
| `no-games-gone` | the put-back restores without waiting for the games | `test_a_full_run_puts_the_box_back_before_it_is_marked_clean` |
| `no-local-glides-after` | the put-back does not look for a Glide left beside a game | `test_a_full_run_puts_the_box_back_before_it_is_marked_clean` |
| `release-any` | the hold is released without its name | `test_a_full_run_puts_the_box_back_before_it_is_marked_clean` |
| `no-refresh` | the hold is not refreshed before a piece | `test_a_hold_lost_mid_gate_stops_it_and_the_box_still_goes_back` |
| `allow-wide` | the downgrade permission is given to a B piece too | `test_every_piece_and_shot_runs_on_its_arm_with_the_downgrade_permission_only_where_needed` |
| `allow-narrow` | a shot that needs the downgrade permission does not get it | `test_every_piece_and_shot_runs_on_its_arm_with_the_downgrade_permission_only_where_needed` |
| `no-tse-sysicd` | TSE rounds run on whatever system ICD is there | `test_a_full_run_puts_the_box_back_before_it_is_marked_clean` |
| `reboot-every-round` | every round's first piece may reboot | `test_every_piece_and_shot_runs_on_its_arm_with_the_downgrade_permission_only_where_needed` |
| `no-pagereads-after` | no page read after a P piece | `test_page_reads_bracket_every_p_piece_and_nothing_else` |
| `no-calib-d3` | no calibration after the DOOM 3 rounds | `test_page_reads_bracket_every_p_piece_and_nothing_else` |
| `no-probe` | no board check after a shot | `test_a_wedged_board_after_a_shot_stops_the_shots_and_puts_the_box_back` |
| `piece-fail-goes-on` | a failed piece does not end its round | `test_a_failed_piece_ends_the_gate_and_still_puts_the_box_back` |
| `no-evidence-check` | evidence of an earlier run is not refused | `test_evidence_of_an_earlier_run_is_refused_before_the_box_is_read` |
| `no-mkcells-check` | the plan files are not checked | `test_plan_files_that_are_not_the_plan_are_refused` |
| `arm-swap` | round main_b runs on A | `test_every_piece_and_shot_runs_on_its_arm_with_the_downgrade_permission_only_where_needed` |

## Files

| file | what |
|---|---|
| `run_gate.sh` | the gate |
| `g106sum.py` | the summary and verdict |
| `pagereads.py` | the page-read counter, read around a piece, and its calibration |
| `games_gone.py` | waits for the games that load the ICD; WM_CLOSE, never forced (0.1.106-quality's, with its docstring's first paragraph changed) |
| `cells_<round>.json`, `pieces_<round>.txt` | the plan (`checks/mkcells.py` writes both and `--check` compares) |
| `checks/icdpick.py` | each step's ICD choice against the bench's real guard; `--list` gives the downgrade steps |
| `checks/mksyn.py` | the synthetic good and faults sets for the dry run |
| `checks/ctxlayout.py` | the struct layout of any fork commit, measured with the build's compiler |
| `checks/guard.py` | blocks sockets, child processes and exec (0.1.106-quality's) |
| `checks/mutate.py` | the gate's mutation check |
| `checks/dryrun.log` | the dry run, both box states |
| `MD5SUMS` | the DLL's md5 (the DLL is never committed: it lives on the dev host only) |
| `opengl32_retail_v0.1.106_8b5f1da7.dll` | the candidate, NOT committed |

## Unproven

- **Speed.** No speed win is claimed. The exit saves the rule's run at every setup of an idle context; the layout puts 0.1.105's fields back where they were. Whether either was 0.1.106-quality's -0.45 % in Quake II is not known. The gate decides.
- **Counter-Strike's speed verdict is weak.** In the 0.1.105 gate, A ran 130.5 and 130.1 fps and then 88.5 and 93.4 in the same boot: a spread of 42 fps. B fails only beyond A's own spread, so a CS slowdown smaller than that would pass.
- **TSE's close times** from the ring cannot tell clean from forced (above). The bench's row note can.
- **The page reads** are reported, not judged. There is no threshold for DOOM 3's paging.
- **A third box state is refused.** If 0.1.105 is deployed to `.124` before this gate runs, `box_state.py` matches neither state and the gate does not run. It then needs a third state, and a new downgrade list.
- **The hold is 300 minutes from each refresh**, and it is refreshed before every piece and shot. A piece whose every cell ran to its 40-minute timeout would outlast it (main_b's Quake II and RtCW piece has 10 cells). No gate here has come close: a cell takes 1 to 3 minutes.
- **The three existing tests** that pin 0.1.105's LOD-bias code and I5's wrapper must change when 0.1.106 ships (they fail with the candidate as the clone, as expected). The `fxcaps.h` pin failure is older and not this candidate's.
- **Nothing here ran on `.124`.**
