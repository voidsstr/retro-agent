# ICD 0.1.107-nv10, NV10 stage S2: every draw under combiners classified and counted, and `RETROGL_NV10_TRACE`

> **NV10 stage S3 (2026-12-23) is in this folder too.** The fork's head is now `b7a040f`, and the
> DLL is `opengl32_retail_v0.1.107-nv10_aed1d79c.dll`. In S3, P1, A and P3/P5 are drawn with
> programs of their own, P2 is drawn as the DOT3 pass with a white primary, and the palette has one
> owner. Its record is the section [NV10 stage S3](#nv10-stage-s3-2026-12-23-the-programs-and-the-palette-owner)
> at the end, and its logs are in `logs/s3/`. Everything between here and that section is S2's
> record and is unchanged.
>
> **The S3 review (2026-12-23) follows it.** A review of `b7a040f` found five things. The fork's
> head is now `7e8a6e2`, one comment, and the DLL is `opengl32_retail_v0.1.107-nv10_65630394.dll`,
> which is `aed1d79c` but for its time stamps. The record is the section
> [NV10 stage S3 review](#nv10-stage-s3-review-2026-12-23), after S3's, and its logs are in
> `logs/s3fix/`. In S3's own section, deviations 7, 8 and 11 and one unproven item carry the
> review's corrections, each marked.
>
> **This README is the stage-2 record (2026-12-23).** The integration checked S2, S0e and S3
> against the final head `7e8a6e2` and the final DLL `65630394`. It re-ran every test, and S0e's
> live check on a new DOOM 3 run of the final DLL. It changed no fork code. The summary of the
> whole stage is the section
> [NV10 stage 2: the integration](#nv10-stage-2-the-integration-2026-12-23), at the very end:
> what each track built, the live counts, every test and mutation count, the findings, the
> deviations, and what stays unproven. Its logs are in `logs/integ/`.

Clean-room lane. This is our MesaFX ICD fork `retro3dfx-gl`; the target is DOOM 3's NV10 back end on the
Voodoo 5 6000 in `.124`. Date: 2026-12-22.

**Host and Wine only. Nothing here ran on silicon.** No fleet box was contacted, nothing was
pushed, and nothing in retro-agent was committed. The DLLs in this folder must never be committed.

- **Design:** `voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md`. Section 7, row S2, is the
  contract. The detail is in section 5.1 (the trace and the totals line), 5.4 (the matcher) and 5.5
  (the defined fallbacks).
- **S2 in one line:** the matcher of section 5.4 classifies every draw under combiners, and the
  kind and the reason are counted. A draw is still drawn by S1's defined fallback, because S2 puts
  no program on the card (that is S3). `RETROGL_NV10_TRACE=<file>` records every combiner call and
  every draw.
- **Fork:** three commits on `retro3dfx-0107-nv10`, after S1's head `cff1231`. None is pushed.
  - **`c0b482e`** "NV10 S2: the matcher, fxnvmatch.h (pure C, host-pinned)"
  - **`883994f`** "NV10 S2: every draw under combiners classified and counted; RETROGL_NV10_TRACE"
  - **`436316a`** "NV10 S2 review: K is every glClear, not a frame mark; S1's counters printed
    again" (the branch head; see [Review fixes](#review-fixes-2026-12-22))
- **DLL:** `opengl32_retail_v0.1.107-nv10_16d935a0.dll`, the candidate.
  - md5 `16d935a01413855e0319abebc65cb59e`, 3,027,029 bytes, built from `436316a`.
  - It replaces `opengl32_retail_v0.1.107-nv10_eb55aa08.dll` (md5
    `eb55aa08114678eb11d70e9ec78c7787`, built from `883994f`), which stays in this folder for the
    record. Once addresses are masked, the two differ in one function, `fxnvDestroy` (the totals line).
  - The build tag is `0.1.107-nv10`, as S1's DLL (`3451e92b`). The md5 tells them apart, and so do
    the log lines: S2's say "S2: every draw under combiners is classified".
- **Unset path.** With `RETROGL_NV10` unset (or `0`, `off`, or an unknown word), the ICD is
  0.1.105's:
  - the extension string is byte-identical;
  - the Glide recording of the ARB path is hash-identical;
  - `C:\retrogl.log` is the same.

  Proved under Wine against 0.1.105's DLL `a73eb2b5`, in [the Wine matrix](#the-wine-matrix).

## Review fixes (2026-12-22)

A review of `883994f` and its DLL `eb55aa08` answered "fix", with three findings. Each one was
checked again, fixed, and given a test that fails on the old code; each test was mutation-checked.
The fork gained one commit, `436316a`, and the DLL is now `16d935a0`.

| finding | checked again | fix | test (fails on the old code) |
|---|---|---|---|
| **F1 (major).** Six one-line mutants of the key and liveness code in `fxnvmatch.h` (R1, R2, R5, R6, R7, R8) survived all 15 native tests. | **Holds.** Against the 15 tests, R1, R2 and R5-R8 survive, and so do K7, K8, K10d, K13, K17, K21, K30 and K31 of a wider round of key mutants. | **Tests only.** `fxnvmatch.h` is right; the tests did not reach it. | `test_icd_nv10_match.c` gains `equal_keys_give_equal_answers_on_random_walks` (20,000 random states, each with a random mask: no two with one key get different answers) and `each_field_a_kind_turns_on_moves_the_key` (eight pairs that differ in one field a kind reads, the six witnesses among them: the keys differ). Round 2 kills M 36/36, R 17/17 and K 24/24; the 3 controls and 3 documented equivalents survive (`logs/mutation/native_mutants_round2.*`). |
| **F2 (nit).** This README called `K` "the frame mark". `nvt_Clear` writes `K` for every `glClear`, and DOOM 3 clears the stencil alone (`0x400`) for each shadowed light. | **Holds.** `nvt_Clear` puts no condition on the mask: the code was right and the words were wrong. A parser that split frames at every `K` would split DOOM 3's frames per light. | The fork's comments (`fxnvdraw.c`), the `K` row below, and how a parser finds a view. The S2 probe now clears the stencil alone once a frame. | `test_s2r_k_is_written_for_every_clear` pins `nvt_Clear`'s body and the comments, and `test_s2r_the_readme_documents_k_as_every_clear` fails on the old row. The Wine checker wants one stencil-only `K` per frame; DLL mutant D17 (a `K` only for colour or depth clears) is killed. |
| **F3 (nit).** S1's counters `fxnv_zero`, `fxnv_unknown` and `fxnv_softdrop` were still counted and printed by nothing. `fxdd.c` labels every R/G/B draw under combiners `FXD3_WHY_NV_UNKNOWN`, a COLOR one too. | **Holds.** At `883994f` no code reads the three: S2 moved the totals line from `fxapi.c` to `fxnvdraw.c` and left them out. | `fxnvDestroy`'s totals line ends with them again, each named for what it counts. `fxdrv.h` says in a comment what the label means: dropped by S1's colour-mask rule, whatever the kind. `fxdd.c` is left alone, as the later merge with `0106-quality` conflicts there. | `test_s2r_s1s_counters_are_printed_where_they_are_counted`: in S1 they are read in `fxapi.c`, in S2 nowhere, and after the fix once each in `fxnvDestroy`. `test_s2r_the_review_commit_changes_only_what_it_says` checks the rest, the whole note included. The Wine checker matches them against the `D` lines and against S1's own DLL on the same probe; DLL mutants D18-D20 are killed. |

**What `436316a` changes.** Two files, and nothing else. `test_s2r_the_review_commit_changes_only_what_it_says`
checks this, with the string literals compared too:
- `fxnvdraw.c`: comments, and in `fxnvDestroy` the totals line's format and its last three
  arguments. Every other function and the text between them are unchanged.
- `fxdrv.h`: one comment change, the note on `FXD3_WHY_NV_UNKNOWN` added to S1's comment; no code.
- `fxdd.c`, `fxsetup.c` and `fxtris.c` are untouched. The merge with `0106-quality` gives the same
  two conflicts as before ([below](#the-merge-with-retro3dfx-0106-quality)).

**What the probe and checker gained.** `tools/nv10s2_probe.c` and `tools/nv10s2_check.py`:
- **A stencil-only clear, once a frame.** Each frame clears `0x4500` first and the stencil alone
  (`0x400`) halfway, as DOOM 3 does before a shadowed light. The checker requires exactly one
  stencil-only `K` per frame, and one `K` with the depth bit per frame plus the setup's.
- **A soft drop.** The case "S2 colour, two-sided stencil" is a colour program under a two-sided
  stencil while colour is written. The stencil rule raises `FX_FALLBACK_STENCIL` (`0x8`) before the
  combiners are looked at. `fxtris.c` converts the bit, and the draw writes R, G and B, so it is
  dropped (`why=soft act=drop soft=1`). Before this case the soft-drop counters were 0 in every run.
- **S1's counters, crossed two ways.** Against the `D` lines: `fxnv_unknown` plus `fxnv_softdrop`
  is the `act=drop` lines; `fxnv_softdrop` is those with `soft=1`; `fxnv_zero` lies between 1 and the
  number of `act=zero` draws, since it counts checks and not draws. Against S1's own DLL on the same
  probe (`f` against `s1f`, and `s2t` against `s2s1`), all four of S1's numbers must match, with one
  exception. On the S2 probe, S1's `soft` reads one less than S2's conversions: the bordered-texture
  draw's `0x80` comes from a texture rule that S2 runs for NV draws and S1 never did (see
  [Deviations](#deviations-from-the-design)). The checker subtracts exactly those draws.

## What S2 changes

| file | change |
|---|---|
| `drivers/glide/fxnvmatch.h` (new, `c0b482e`) | **The matcher of section 5.4.** It is pure C: its one include is `fxnv10.h`, guarded, with no Mesa, GL or Glide type. Pinned byte for byte by `tests/native/fxnvmatch_pin.h`. |
| `drivers/glide/fxnvdraw.c` (new, `883994f`) | **The driver side.** `fxnvClassify`, `fxnvNoteFallback`, `fxnvInstall`, `fxnvDestroy`, the pipeline wrapper `fxnv_run`, the trace and the totals line. Our own code, MIT. |
| `drivers/glide/fxdd.c` | **`fx_check_IsInHardware`:** `fxnvClassify(ctx)` opens the NV block. S1's `FXD3S_NV_ZERO` exit before the texture rules is gone. Seven rules gain the exemption ` && !FXD3S_IS_NV(fxMesa->d3state)` as their last conjunct (table below). **`fxDDInitExtensions`:** `fxnvInstall(ctx, advertised)` is the last statement of the `fxnv10_installs()` block. The build-tag line is untouched. |
| `drivers/glide/fxtris.c` | `fxCheckIsInHardware`: `fxnvNoteFallback(ctx, newfallback, act)` inside S1's conversion, before `newfallback` is cleared |
| `drivers/glide/fxapi.c` | `fxMesaDestroyContext`: `fxnvDestroy(fxMesa)` where `fxnv10_installs()`, in the place of S1's totals line |
| `drivers/glide/fxdrv.h` | `FXD3S_IS_NV(st)`, which is `((st) == FXD3S_NV_ZERO)` (S3 adds the program states). Also the context's last member, `struct fxnvm_ctx *nvm`, and the four prototypes. |
| `src/mesa/Makefile.mgw` | `drivers/glide/fxnvdraw.c` in the `FX=1` source list (the ICD is built with `FX=1`) |

**Not changed:**
- `fxnv10.h` (S1's state and S1's rule);
- `fxsetup.c`;
- `main/nvcombine.c` and the rest of core Mesa.

### The matcher (`fxnvmatch.h`)

The steps are the design's, in its order:

1. **Needed outputs, from the colour mask.** A pass that writes alpha only needs final G. A pass
   that writes any of R, G and B but not alpha needs final A-D. A mask with both, or with nothing,
   is `unknown`: no form writes both.
2. **Liveness.** It walks back from those outputs:
   - each register to the **last** stage output that wrote it;
   - `E_TIMES_F` makes E and F live;
   - `SPARE0_PLUS_SECONDARY` makes SPARE0 and the secondary colour live;
   - a mux makes SPARE0's alpha live, as the stage reads it.

   A live read of a value the spec leaves undefined makes the program `unknown`, even behind a
   factor of 0. Those are SPARE1, SPARE0's RGB and the secondary colour's alpha, each before a
   stage writes it. A texture register is not one of them: read only through a factor of 0 it
   folds away, where `nvref.h` gives NaN for a disabled unit.
3. **Expressions,** built in an arena with a range on every node:
   - ops: number, leaf, mapping, product, sum, dot, scale and bias, clamp, `1 - x` and mux;
   - every stage output gets the `[-1, 1]` clamp;
   - a clamp folds away only when the range provably stays inside it, at both ends;
   - products and sums are flattened, sorted and folded (×1, ×0, +0, numbers);
   - the final combiner's RGB is limited to 1;
   - `SPARE0_PLUS_SECONDARY` is clamped to `[0, 1]` while `COLOR_SUM_CLAMP_NV` is on.
4. **Compare** with the five canonical forms, which are built by the same functions.
   `COLOR`'s V is one of `PRIMARY`, `1 - PRIMARY` or 1.
5. **Cache,** keyed by structure (`fxnvm_classify`):
   - **The key** is 36 words (`FXNVM_KEYW`). Word 0 holds the mask, the number of general
     combiners and the colour-sum clamp (when it is live). Each of the 4 portions (2 stages, RGB
     and alpha) has 7 words: its 3 outputs (register, scale, bias, dot or mux flags) and its 4
     inputs (register, mapping, component). The last 7 words are the final inputs. A dead output
     or input is 0, and constants are never in it.
   - The hash is FNV-1a. A hit compares the whole key, not the hash.
   - **8 entries,** replaced round-robin.
   - The last decision is kept while the state's serial and the mask hold. `lookups` counts key
     computations and `misses` counts full matches.

**Kinds:**

| kind | program | needs on unit 0 | needs on unit 1 |
|---|---|---|---|
| `falloff` | P1 | 2D | nothing |
| `bump_l` | P2 | 2D | cube |
| `spec` | P4 | 2D | cube |
| `amb` | A | 2D | 2D |
| `color` (`modulate`, `inverse`, `ignore`) | P3 and P5 | 2D | 2D |
| `unknown` | none of the forms | - | - |

**The reason** (`why`), per draw (`fxnvm_targets`, then `fxnvNoteFallback`):

| reason | meaning |
|---|---|
| `s2` | Recognised, and the units hold what the kind reads. S3 would draw this program; S2 still takes S1's rule. |
| `form` | `unknown`: no canonical form under this mask |
| `unit0` | Recognised, but unit 0 is not a 2D texture |
| `unit1` | Recognised, but unit 1 is not what the kind reads: a cube for `bump_l` and `spec`, 2D for `amb` and `color` |
| `soft` | The draw raised a software-fallback bit under combiners, and S1's rule converted it (section 5.5's `soft`). This replaces the reason above. |

### Per draw, under combiners

1. **`fx_check_IsInHardware`** runs the render-mode and stencil checks first, unchanged. Then the NV
   block:
   - `fxnvClassify` decides the kind and the reason, in the place of `fxd3_classify`. That stays the
     `else` branch and is never asked under combiners, so a cube on unit 1 under a leftover
     `MODULATE` is no longer face mode.
   - S1's rule follows: a draw that writes R, G or B is dropped (`FXD3S_SKIP`). Any other draw is
     `FXD3S_NV_ZERO`: drawn untextured with source alpha 0.
2. **The texture rules.** A dropped draw has already returned. For the others, the frame-buffer
   checks run as before (draw buffer, blend, logic op, colour mask). The texture rules follow, and
   seven of them exempt the NV state:

   | # | rule | returns | exempt under combiners |
   |---|---|---|---|
   | 1 | unit 0 holds neither 1D nor 2D | `TEXTURE_MAP` | **yes** (P1-P5 never put a cube on unit 0, but an unknown program may) |
   | 2 | `fxcb_unit_served` (a `COMBINE` the Napalm cannot set) | `TEXTURE_ENV` | **yes** (a leftover environment) |
   | 3 | unit 1 holds neither 1D nor 2D | `TEXTURE_MAP` | **yes** (P2 and P4's normalisation cube) |
   | 4 | Voodoo 1, two TMUs: unit 0 `BLEND` with unit 1 on or a non-default environment colour | `TEXTURE_ENV` | **yes** |
   | 5 | unit 0's base level has a border | `TEXTURE_BORDER` | no: converted, counted `soft` |
   | 6 | Voodoo 1, two TMUs: unit 1 `BLEND` | `TEXTURE_ENV` | **yes** |
   | 7 | unit 1's base level has a border | `TEXTURE_BORDER` | no: converted, counted `soft` |
   | 8 | two TMUs, both units on, no combine extension, the environments differ and unit 0's is neither `MODULATE` nor `REPLACE` | `TEXTURE_MULTI` | **yes** |
   | 9 | one TMU, two units on | `TEXTURE_MULTI` | no: converted, counted `soft` |
   | 10 | one TMU, Voodoo 1: unit 0 `BLEND` | `TEXTURE_ENV` | **yes** |

   Each exemption is the **last** conjunct, so no other draw pays for it. The `#if 0` block's
   `TEXTURE_MULTI` rule is dead code and is left alone.
3. **`fxCheckIsInHardware`** (`fxtris.c`). Any bit that is still raised is converted by S1's rule,
   and never taken:
   - `fxnvNoteFallback` records the raw bits, `soft`, and the reason `soft`;
   - a draw that returned before the NV block (the render mode, the stencil) is classified there.

   `FX_FALLBACK_RENDER_MODE` (feedback and select) is kept, as S1 keeps it. It draws no fragments
   and is counted as `rm`.
4. **`fxnv_run`** wraps the TNL module's `RunPipeline` (`fxRunPipeline`). It counts each pipeline
   run under combiners and writes the trace's records.
   - A draw that the TNL module cuts into pieces counts once per piece.
   - It is hooked only by `fxnvInstall`, and only where the extension is advertised or the trace is
     open.

**With `RETROGL_NV10` unset, nothing new runs:**
- `fxnvInstall` and `fxnvDestroy` sit behind `fxnv10_installs()`, which is false there.
- `fxnvClassify` and `fxnvNoteFallback` sit behind `NVCombine.enabled`, which only an advertised
  extension can set (S1).
- `fxnv_run` is never hooked, the trace switch is never read and no memory is allocated.
- `tests/python/test_icd_nv10_source.py` checks each of these in the source.

## `RETROGL_NV10_TRACE`: the trace, format v1

`RETROGL_NV10_TRACE=<file>` is off by default. It is read once per process, by the first
`fxnvInstall`, and **only where `RETROGL_NV10` names a mode**. With the switch unset the trace
variable is never read: no file and no log line (Wine arm `ut`).

- **The cap.** `RETROGL_NV10_TRACE_MB=<n>` caps the file at n MB, for n from 1 to 4000. Unset or any
  other value gives 256. At the cap, one `T` line ends the trace.
- **The log.** `C:\retrogl.log` says `nv10: RETROGL_NV10_TRACE=<file> - every combiner call and
  every draw is traced (format v1), at most <n> MB`. A file that cannot be opened is logged with
  `could not be opened for writing - NO TRACE`, and nothing else changes (Wine arm `s2bad`).
- **Traced where the extension is installed but not advertised.** The trace then lists the calls,
  each with its `INVALID_OPERATION`, and the draws, none of them under combiners (arms `fot` and
  `s2ot`).
- **Tracing changes no draw.** Arm `s2t` and arm `s2` have the same Glide stream.

**Text.** The file is plain text, one record per line.
- Line ends are `\r\n`: the Windows C runtime's text mode. Strip the `\r`.
- The first line is the header:

  ```
  # retrogl nv10 trace v1 - exe <exe>, RETROGL_NV10=<mode>, at most <n> MB (icdnv10s2/README.md)
  ```

  `<exe>` is the host program's file name and `<mode>` is `flat`, `ratio`, `fold` or `nospec`.
- Every other line is `<tag> <seq> <body>`. `<seq>` is a decimal count from 0, one per record,
  across all tags (`T` too).
- A body never holds a newline. A body longer than 4,095 characters is cut there, which no record
  reaches: an `S` line with every field at its longest (every texgen plane, both texture
  matrices, two-sided stencil) is about 2,000.

**Numbers.**
- A float is printed with `%.9g`, which gives the float back exactly. A double is printed with
  `%.17g`.
- Windows' C runtime writes three-digit exponents (`2.3283064365386963e-010`). A parser must accept
  two and three digits.

**The cap counts the characters that `fprintf` returns.** The `\r` the C runtime adds to each line
end is not counted. The file therefore ends a little past the cap: the last record, the `T` line,
and one byte per line. A 1 MB cap gave a 1,053,405-byte file (arm `s2cap`).

| record | written | fields |
|---|---|---|
| `# retrogl nv10 trace v1 - exe <exe>, RETROGL_NV10=<mode>, at most <n> MB (icdnv10s2/README.md)` | once, first | the header |
| `X <seq> install context <c> advertised <0\|1>` | `fxnvInstall`: a context was created (`fxMesaCreateContext`, through `fxDDInitExtensions`) | `<c>`: the context's number, from 0 in the order the trace first sees it (16 numbers: a 17th context and later ones all read 15; a context created at a destroyed one's address gets its number); whether the extension is advertised in it |
| `X <seq> context <c>` | before a record whose context is not the last record's | the context of the records that follow. The next draw repeats its `S` and `N` lines. |
| `X <seq> destroy context <c>` | `fxnvDestroy` | the file is flushed |
| `C <seq> <call> <arguments> [-> <values>] err=<error> chg=<0\|1>` | after each traced call returns | see [C records](#c-records) |
| `K <seq> Clear 0x<mask>` | after every `glClear`, whatever its mask | the mask in hex: `0x4500` for colour, depth and stencil, `0x400` for the stencil alone. Not a frame mark: DOOM 3 clears the stencil alone before each shadowed light, and depth with stencil at the start of each view, of which a frame may hold several (mirrors, cameras). A parser splits views at a `K` whose mask has the depth bit (`0x100`); the trace records no swap. The file is flushed. |
| `S <seq> <state>` | before a `D`, when the GL state it records differs from the context's last `S` | see [S records](#s-records) |
| `N <seq> <program>` | before a `D` under combiners, when the combiner state differs from the last `N` | see [N records](#n-records) |
| `D <seq> n=<draw> nv=<0\|1> kind=<kind> var=<v> why=<reason> act=<action> key=<hash> raw=0x<bits> soft=<0\|1> look=<n> miss=<n> fb=0x<bits> d3=<state> mask=<rgba> serial=<n> prims=<n> count=<n> verts=<n>` | once per pipeline run, under combiners or not | see [D records](#d-records) |
| `T <seq> truncated: RETROGL_NV10_TRACE_MB=<n> reached, nothing after this line is traced` | once, when the cap is reached | the last line; the file is flushed |

### C records

**Which calls are traced.** While the file is open, every context's Exec table wraps these entry
points:
- the 13 entry points (7 setters and 6 getters);
- `glEnable`, `glDisable` and `glIsEnabled`, with a record for `GL_REGISTER_COMBINERS_NV` only;
- the four `glGet*v`, with a record for the six NV parameters only: `REGISTER_COMBINERS`,
  `CONSTANT_COLOR0` and `CONSTANT_COLOR1` (4 values each), `MAX_GENERAL_COMBINERS`,
  `NUM_GENERAL_COMBINERS` and `COLOR_SUM_CLAMP`;
- `glPopAttrib`, with a record only when it changed the combiner state;
- `glClear`, which gives the `K` record.

**Display lists.**
- The Save table's getters are wrapped too, because they run at once while a list compiles.
- A setter compiled into a list is traced when the list runs, in the form the list replays: `fv`
  or `f` for the parameters.

| call | arguments |
|---|---|
| `CombinerParameterfvNV`, `CombinerParameterivNV` | `<pname> <v>[,<v>,<v>,<v>]`: 4 values for the two colours, 1 otherwise, `NULL` for a null pointer |
| `CombinerParameterfNV`, `CombinerParameteriNV` | `<pname> <v>` |
| `CombinerInputNV` | `<stage> <portion> <variable> <input> <mapping> <usage>` |
| `CombinerOutputNV` | `<stage> <portion> <ab> <cd> <sum> <scale> <bias> <abDot> <cdDot> <mux>` |
| `FinalCombinerInputNV` | `<variable> <input> <mapping> <usage>` |
| `GetCombinerInputParameterfvNV`, `...ivNV` | `<stage> <portion> <variable> <pname> -> <value>` |
| `GetCombinerOutputParameterfvNV`, `...ivNV` | `<stage> <portion> <pname> -> <value>` |
| `GetFinalCombinerInputParameterfvNV`, `...ivNV` | `<variable> <pname> -> <value>` |
| `Enable`, `Disable` | `GL_REGISTER_COMBINERS_NV` |
| `IsEnabled` | `GL_REGISTER_COMBINERS_NV -> GL_TRUE\|GL_FALSE` |
| `GetBooleanv`, `GetIntegerv`, `GetFloatv`, `GetDoublev` | `<pname> -> <v>[,<v>,<v>,<v>]` |
| `PopAttrib` | none |

**Spelling.**
- An enum is printed by its GL name: the NV enums, `GL_FOG`, `GL_BLUE`, `GL_ALPHA`, `GL_RGB` and
  `GL_TEXTURE0_ARB` to `GL_TEXTURE3_ARB`.
- A register argument of 0 is `GL_ZERO`, and a scale or bias of 0 is `GL_NONE`.
- The three flags are `GL_TRUE` or `GL_FALSE`; any other value is printed in decimal.
- Anything unnamed is `0x%04X`.
- An `iv` getter's value is spelled by what its pname answers: a register, a flag, a scale or bias,
  or an enum.

**`-> <values>`** is a getter's answer.
- It is written only when the call left no error and none was pending before it.
- After an error the record reads `-> -`.
- With an error already pending it reads `-> ?`: GL keeps the first error, so the call's own
  cannot be told, and the trace never calls `glGetError`.

**`err=`** is the error the call left: `GL_NO_ERROR`, `GL_INVALID_ENUM`, `GL_INVALID_VALUE`,
`GL_INVALID_OPERATION` or `0x%04X`. It is `err=?` when an error was already pending.

**`chg=1`** means the combiner state's serial moved: the call really changed something. A call that
changes nothing reads `chg=0`.

Examples (arm `s2t`):

```
C 2 Enable GL_REGISTER_COMBINERS_NV err=GL_NO_ERROR chg=1
C 5 GetIntegerv GL_NUM_GENERAL_COMBINERS_NV -> 1 err=GL_NO_ERROR chg=0
C 634 CombinerParameterfNV GL_NUM_GENERAL_COMBINERS_NV 0.49999997 err=GL_INVALID_VALUE chg=0
C 642 GetDoublev GL_CONSTANT_COLOR1_NV -> 1,2.3283064365386963e-010,0.5,0 err=GL_NO_ERROR chg=0
```

### S records

An `S` line holds the GL state that section 2 of the design and S0e compare. The fields come in
this order, separated by single spaces:

- `blend=<on|off>,<srcRGB>,<dstRGB>,<srcA>,<dstA>,<equation>`
- `mask=<r|-><g|-><b|-><a|->`
- `depth=<on|off>,<func>,<write 0|1>`
- `stencil=<on|off>,<func>,<ref>,0x<value mask>,0x<write mask>,<fail>,<zfail>,<zpass>`, then
  `stencil.back=` in the same form when two-sided stencil is on, then `twoside=<0|1>`
- `alpha=<on|off>,<func>,<ref>`
- `cull=<on|off>,<face>`
- for unit 0, then unit 1:
  - `u<n>=<target>,<environment>`. The target is the unit's enabled target: `off`, `1d`, `2d`,
    `3d`, `cube`, `rect` or `other`.
  - for each enabled texgen coordinate, `u<n>.<s|t|r|q>=<obj:p,p,p,p | eye:p,p,p,p | sph | refl |
    nrm>`. An eye plane is the stored one, as transformed at `glTexGen`.
  - when the unit's texture matrix is not the identity (Mesa's `_TexMatEnabled`),
    `u<n>.mat=<16 floats, column-major>`.
- `tc0=`, `tc1=` and `col=`: an array is `off`, or `on,<size>,<type>,<stride>,<byte stride>`
- `cur.col=`, `cur.tc0=` and `cur.tc1=`: the current colour and texture coordinates, 4 floats each

GL names drop the `GL_` prefix: `ONE`, `DST_ALPHA`, `LEQUAL`, `MODULATE`, `COMBINE` and so on.

**The primary colour.** It is the current colour (`cur.col`) when the colour array is off. When the
array is on, only its format is recorded, not its values.

Example (arm `s2t`):

```
S 12 blend=off,ONE,ZERO,ONE,ZERO,FUNC_ADD mask=rgba depth=on,LEQUAL,1 stencil=off,ALWAYS,0,0xff,0xff,KEEP,KEEP,KEEP twoside=0 alpha=off,ALWAYS,0 cull=off,BACK u0=off,MODULATE u1=off,MODULATE tc0=off tc1=off col=off cur.col=0,0.5,1,0.25 cur.tc0=0,0,0,1 cur.tc1=0,0,0,1
```

### N records

An `N` line holds the whole combiner state, in this order:

```
num=<n> clamp=<0|1> c0=<4 floats> c1=<4 floats> s0rgb=<A>;<B>;<C>;<D>;<out> s0a=... s1rgb=... s1a=... fin=<A>;<B>;<C>;<D>;<E>;<F>;<G>
```

- An input is `<register>/<mapping>/<usage>`, in the C records' spelling.
- `<out>` is `<ab>,<cd>,<sum>,<scale>,<bias>,<abDot>,<cdDot>,<mux>`.
- Both general stages are always written, whatever `num` says; stage 1 is dead when `num=1`.
- The constants are stored clamped to [0, 1]. A NaN constant is stored as 0, where `nvref.h` keeps
  the NaN (S1's cross-track note).

### D records

A `D` line holds one pipeline run, under combiners or not.

| field | value |
|---|---|
| `n` | the draw's number, from 0, per process, across all contexts |
| `nv` | 1 if the combiners were on |
| `kind` | `falloff`, `bump_l`, `spec`, `amb`, `color` or `unknown` |
| `var` | `color`'s V: `modulate`, `inverse` or `ignore`. `-` for every other kind. |
| `why` | `s2`, `form`, `unit0`, `unit1` or `soft` |
| `act` | what the draw got: `zero` (untextured with source alpha 0, `FXD3S_NV_ZERO`), `drop` (`FXD3S_SKIP`), `rm` (feedback or select: the render-mode fallback, no fragments), `sw` (a software fallback taken, which must never happen under combiners), `hw` (drawn by the ICD as before: combiners off), or `?` (a draw under combiners that would have been `hw`, which must never happen) |
| `key` | 8 hex digits: the hash of the structural key. The same key means the same live structure under the same mask. |
| `raw` | the software-fallback bits `fx_check_IsInHardware` returned for the draw, before S1's conversion. The bits are 0x1 `TEXTURE_MAP`, 0x2 `DRAW_BUFFER`, 0x4 `SPECULAR`, 0x8 `STENCIL`, 0x10 `RENDER_MODE`, 0x20 `LOGICOP`, 0x40 `TEXTURE_ENV`, 0x80 `TEXTURE_BORDER`, 0x100 `COLORMASK`, 0x200 `BLEND` and 0x400 `TEXTURE_MULTI`. |
| `soft` | 1 if S1's rule converted a raised bit (section 5.5's `soft`) |
| `look`, `miss` | the context's classifier counts so far: key computations and full matches. Successive lines give each draw's share. |
| `fb` | the fallback the draw really took, after the conversion |
| `d3` | the ICD's draw state: 0 `NONE`, 1 `DOT3`, 2 `SKIP`, 3 `DOT3V`, 4 `CUBE`, 5 `NV_ZERO` |
| `mask` | the colour mask, `r`, `g`, `b` and `a` or `-` |
| `serial` | the combiner state's serial at the draw |
| `prims`, `count`, `verts` | the run's primitives, the sum of their counts and its vertices |

**What is not known is written `-`:**
- every classifier field of a line with `nv=0` (`kind var why key raw soft look miss`);
- the same fields of a line with `nv=1` in a context whose matcher memory could not be allocated.
  The totals line counts those draws as `unclassified`.

Examples (arm `s2t`):

```
D 13 n=0 nv=0 kind=- var=- why=- act=hw key=- raw=- soft=- look=- miss=- fb=0x0 d3=0 mask=rgba serial=2 prims=1 count=2622 verts=480
D 63 n=12 nv=1 kind=amb var=- why=s2 act=zero key=43af4266 raw=0x0 soft=0 look=1 miss=1 fb=0x0 d3=5 mask=---a serial=15 prims=1 count=378 verts=252
D 79 n=13 nv=1 kind=color var=modulate why=s2 act=drop key=c164b025 raw=0x0 soft=0 look=2 miss=2 fb=0x0 d3=2 mask=rgb- serial=25 prims=1 count=378 verts=252
D 586 n=55 nv=1 kind=falloff var=- why=s2 act=rm key=f0e4df95 raw=0x10 soft=0 look=33 miss=9 fb=0x10 d3=0 mask=---a serial=200 prims=1 count=414 verts=96
```

## The `nv10 totals` line

`C:\retrogl.log` gets this line at each context's destruction, once the extension has been
advertised in the process. The counts are process-wide, as S1's.

```
nv10 totals: RETROGL_NV10=flat (S2: classified, drawn by S1's rule - no program on the card yet) - 41 draw(s) under combiners: falloff 9, bump_l 5, spec 4, amb 2, color 16 (modulate 12, inverse 2, ignore 2), unknown 5; why: s2 31, form 5, unit0 1, unit1 1, soft 3; drawn with source alpha 0 22, dropped 18, feedback/select 1, to software 0 (must be 0), other 0 (must be 0), unclassified 0; unknown programs (first 8): a37e2494 x3, 2b7fad53 x1, 07c751d2 x1; classifier: 36 lookup(s), 11 miss(es); soft 3 (draws with a software-fallback bit under combiners, converted, never taken; 1 of those dropped; 3 conversion(s)); S1's counters: 22 check(s) ending in source alpha 0, 17 draw(s) dropped by S1's colour-mask rule (they write R, G or B, whatever their kind), 1 dropped after a software-fallback bit
```

This one is arm `s2t`'s, and the checker proves it equals the sum of the trace's `D` lines.

- **Draws** are pipeline runs under combiners.
- **Per kind and per reason:** the counts above.
- **Per action:** `zero`, `drop`, `rm`, `sw` and `?`. The last two must be 0.
- **`unclassified`:** draws in a context without the matcher's memory.
- **Unknown programs:** the first 8 hashes, each with its draw count. Draws of later unknown
  programs are added as `(+n draw(s) of later ones)`.
- **The classifier:** lookups and misses, from the destroyed contexts.
- **`soft`:** draws (pipeline runs), and how many of those were dropped. `conversion(s)` is S1's
  `fxnv_soft`, counted per `fxCheckIsInHardware` call.
- **S1's counters** (since `436316a`), as S1's own line had them:
  - `fxnv_zero`: checks that ended in source alpha 0, one per `fxCheckIsInHardware` call, so a
    draw validated once counts once however many pipeline runs it takes;
  - `fxnv_unknown`: draws dropped by S1's colour-mask rule (`FXD3_WHY_NV_UNKNOWN`). The name is
    S1's: since S2 the draw has a kind, and a `color` draw is counted here too;
  - `fxnv_softdrop`: draws dropped after a converted software-fallback bit (`FXD3_WHY_NV_SOFT`).
  The last two add up to `dropped`.

**Not on the line yet.** The design's section 5.1 also names incoherent-H and incoherent-L counts,
culled interactions, skipped P5s, palette downloads per owner, and P2 draws with a white primary.
All of those need S3's programs.

## Tests

All tests are run on the dev host. Native tests are built into scratch the way `tests/run_all.sh`
builds them; `tests/run_all.sh` was not run as a whole, by the step's rule.

| test | command | result |
|---|---|---|
| **S2 matcher** (new) | `gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs tests/native/test_icd_nv10_match.c -lm -o <scratch>/t && <scratch>/t` | **17/17**, 0 warnings (15 before the review) |
| S1 state (rerun) | the same for `tests/native/test_icd_nv10_state.c` | 14/14, 0 warnings |
| S0b `nvref` (rerun) | the same for `tests/native/test_nvref.c` | 17/17, 0 warnings |
| **Source and DLL** (extended) | `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest tests/python/test_icd_nv10_source.py -p no:cacheprovider -rA` | **30 passed, 0 skipped**: S1's 14, S2's 10 and the review's 6 (`logs/tests/pytest.txt`) |
| **Wine matrix** (new) | `bash voodoo-cleanroom/tools/nv10s2_wine.sh <this DLL> <outdir> <0.1.105 DLL a73eb2b5> <S1 DLL 3451e92b>` | **34 arms, every check passes**: `RESULT: PASS` (`logs/wine/results.txt`) |

**Run the whole file, not a `-k` selection.** The first full run after the review failed one of
S1's tests, `test_the_s1_zero_setup_says_what_each_combine_gives`: the review's section had defined
a second top-level `_comments`, which replaced S1's helper of that name for the whole module. The
review's helper is now `_comment_text`, no top-level name is defined twice, and the whole file
passes. Runs filtered with `-k` had not shown it.

### `tests/native/test_icd_nv10_match.c`: the matcher against `nvref.h`

**What it includes.** It includes the shared clone's `fxnvmatch.h`
(`voodoo-cleanroom/build/retro3dfx-gl`) when that checkout has one, and otherwise
`fxnvmatch_pin.h`. The shared clone stays on `retro3dfx-0105-texround`, so today it is the pin. The pin is the fork's file byte for byte, and `test_icd_nv10_source.py` checks
that. It always includes `nvref.h` (S0b). Every setter goes to both the ICD's state (`fxnv10.h`) and
`nvref`, so a state the ICD accepts is the state nvref evaluates.

Every test asserts the new value and the old (or buggy) one:

| test | new value | old value |
|---|---|---|
| `header_under_test` | 36 key words, 8 cache entries | - |
| `the_five_programs_give_their_kinds` | A, P1-P5 and the three P3 variants give `amb`, `falloff`, `bump_l`, `color`, `spec` and `color` with each V. A changed mask gives `unknown`. | S1 had no classifier: every one of them would be `unknown` |
| `each_program_after_any_other_keeps_its_kind` | each program after every other one (leftover state) keeps its kind | - |
| `each_claim_equals_nvref_on_random_inputs` | the matcher's claim (kind and V) computes nvref's value on 400 random fragments per pair. Constants are fresh and never NaN. 1,250 fragments have a dot above 1. | the unclamped `BUMP_L`, `max(0, dot)`, differs on 237 of 4,000 (by up to 1.7); `SPEC` squaring without `max(0)` differs on 2,369 |
| `dead_arguments_keep_the_kind_and_the_key` | 2,140 dead single-field changes, each one GL accepts: the kind and the key are kept, and nvref confirms the value does not move | a key over the whole program moves on all 2,140 |
| `live_arguments_change_the_kind` | 20 live changes the design names: `unknown`, and the key moves | nvref disagrees with the old kind on the changed state |
| `every_claim_on_changed_programs_is_sound` | 21,000 two-field random changes: 14,613 claims, 0 wrong (nvref agrees with each) | a naive matcher without liveness and ranges is wrong on 1,892 |
| `seven_keys_a_constant_keeps_the_key_a_mask_moves_it` | one frame's 17 passes give 7 keys. A changed constant keeps the key and a changed mask moves it. | - |
| `replaying_a_frame_misses_only_on_first_sight` | 4 frames, 68 lookups, 7 misses, all in frame 1 | a serial-keyed cache misses all 68 |
| `the_cache_answers_as_the_matcher` | the cache's answer equals a fresh match, mask changes included | - |
| `old_face_mode_under_combiners_new_hook_gives_the_kind` | combiners on, a cube on unit 1 under `MODULATE`: the hook gives `bump_l` (P2) or `spec` (P4) | `fxd3_classify` (`fxcube_pin.h`) returns `FXD3S_CUBE`, face mode |
| `the_targets_each_kind_reads` | each kind's unit-0 and unit-1 rule, and the names | - |
| `other_spellings_and_pseudo_registers` | `E_TIMES_F`, `SPARE0_PLUS_SECONDARY`, the mux select, an undefined read behind a zero factor (`unknown`), and the colour-sum clamp in the key | a matcher that folds `0 × undefined` away claims `COLOR` where nvref gives NaN |
| `a_hash_match_alone_is_no_hit` | a planted entry under the same hash with another key: a miss, and the true kind | a cache that trusts the hash answers the planted `spec` |
| `the_builder_keeps_what_a_value_can_cross` | the builder's range rules, checked directly: a clamp kept when either end can cross, a dot's range of ±3, `UNSIGNED_INVERT` folding -1 to 1, numbers compared by value, the final RGB limited to 1, `SPARE0_PLUS_SECONDARY` clamped while the clamp is on, an alpha `BLUE` read is the blue component | each slip's own answer |
| `equal_keys_give_equal_answers_on_random_walks` (review F1) | 20,000 random states, each a walk of random setter calls and a random mask (seed `0x1D872B41`; a walk GL refuses is drawn again): 4,104 distinct keys, and no two states with one key get a different kind or variant | three old keys, each with one field left out (an input's `BLUE`, the cd output's dot flag, the sum output's A and B): 136, 19 and 9 clashes, and in each some of the first 40 hand a kind nvref says is wrong |
| `each_field_a_kind_turns_on_moves_the_key` (review F1) | eight pairs that differ in one field, the review's six witnesses (R1, R2, R5-R8) and K13 and K31: X has its kind and nvref computes X's form, Y is `unknown` and nvref says it is not that form; the keys differ in exactly the words the field reaches; the cache answers both, in either order, as the matcher does | the key without the field is equal for each pair, and would hand Y the kind of X |

### `tests/python/test_icd_nv10_source.py`: the S2 part

The S2 part needs `c0b482e` and `883994f`, and the review's part `436316a`; on a clone without them
it **skips loudly**, as the S1 part does.

| test | what it checks |
|---|---|
| `test_s2_the_commits_change_what_they_say_and_nothing_else` | the parents, the files each commit changes, the one Makefile line, the build-tag line equal to S1's, and `fxsetup.c` and `fxnv10.h` untouched |
| `test_s2_the_pin_is_the_forks_fxnvmatch_h_and_the_new_files_are_ours` | the pin equals the fork's file, one guarded include, no Mesa or GL type, an MIT statement and no GPL text |
| `test_s2_every_new_reference_is_where_it_is_pinned` | every NV reference in the driver, by file and function, equals S1's map plus S2's named changes. Old value: at S1's head the wider pattern finds S1's map exactly. |
| `test_s2_the_classifier_sits_where_section_5_4_puts_it` | `fxnvClassify` opens the NV block, `fxd3_classify` stays the `else`, it runs after the render-mode and stencil tests, S1's exit is gone, nothing else in the function moved, and `FXD3S_IS_NV` is `NV_ZERO` only |
| `test_s2_each_exemption_is_the_last_conjunct_of_the_seven_rules_the_design_names` | every `return FX_FALLBACK_*` rule of the function, with its condition: the seven exempt ones as the last conjunct, the others unchanged from S1 |
| `test_s2_the_hooks_run_only_under_combiners_or_where_the_switch_installed_them` | each new call site, the guard around it, the one new `RunPipeline` assignment, the trace's `getenv` only in `fxnvInstall`, `nvm` last in the context and allocated only there |
| `test_s2_the_totals_line_and_the_trace_records_are_the_documented_ones` | the tags the writer emits (X, C, K, S, N, D, T) and the header equal this README's table. The totals line names every count. |
| `test_s2_the_dll_carries_the_build_the_trace_and_no_sse2` | the DLL's strings and symbols, and no SSE2 instruction in any of its 6,047 functions |
| `test_s2_the_dll_imports_and_exports_what_0_1_105_does` | 195 imports and 966 exports, equal to 0.1.105's |
| `test_s2_the_evidence_folder_holds_what_its_md5sums_say` | this folder's `MD5SUMS`, which names both S2 DLLs |
| `test_s2r_the_review_commit_changes_only_what_it_says` | `436316a`'s parent is `883994f`; it changes `fxnvdraw.c` and `fxdrv.h` only (not `fxdd.c` or `fxsetup.c`); `fxdrv.h`'s code is unchanged and its one comment change is the note on `FXD3_WHY_NV_UNKNOWN`, whole, after S1's comment; in `fxnvdraw.c` every block but `fxnvDestroy`, literals included, is unchanged, and the totals line gains exactly S1's three counters at its end |
| `test_s2r_s1s_counters_are_printed_where_they_are_counted` | where the three counters are read, per function: `fxapi.c` at S1's head, nowhere at `883994f` (the old value), `fxnvDestroy` at `436316a`; as many conversions as arguments, `%lu` for the three; the three increments in `fxtris.c` at every head |
| `test_s2r_k_is_written_for_every_clear` | `nvt_Clear`'s body, strings included, at both heads: one `K` for every clear, no condition on the mask, and the one `K` writer; the comments no longer say frame mark |
| `test_s2r_the_readme_documents_k_as_every_clear` | this README's `K` row says every `glClear`, `0x400`, the depth bit and no swap; the old row fails the same check |
| `test_s2r_the_dll_carries_s1s_counters_and_no_sse2` | `16d935a0` passes every check `eb55aa08` does, carries the new totals line once (`eb55aa08` has no "S1's counters:"), and has the same functions as `eb55aa08` |
| `test_s2r_the_dll_imports_and_exports_what_0_1_105_does` | `16d935a0`'s 195 imports and 966 exports, equal to 0.1.105's |

### The Wine matrix

**The harness.** `voodoo-cleanroom/tools/nv10s2_wine.sh` runs Wine 8 in the `retro-wine:bookworm`
image, over a **recording** fake `glide3x` generated by `tools/glide3rec_gen.py`. The harness
patches the generated copy:
- `grLfbLock`, `grLfbReadRegion` and `grLfbUnlock` are counted, so a software span is seen;
- `grGet` answers `GR_VIEWPORT` with the 640x480 screen (see [Bugs](#bugs-found-for-other-tracks)).

**The arms.** The checker is `tools/nv10s2_check.py`.
- It runs S1's arms (`tools/nv10_probe.c`) with S2's totals line.
- It adds `ut`, `ft`, `fot` and `s1f`.
- It adds the arms of `tools/nv10s2_probe.c`: `s2t`, `s2`, `s2ot`, `s2s1`, `s2u`, `s2r`, `s2bad` and
  `s2cap`.

**The run.**
- Binaries: ICD `16d935a0`, the reference 0.1.105 `a73eb2b5`, S1's `3451e92b`.
- This is the review's run (`NV10S2_RUN=4102`), with the probe and checker as they now stand. The
  first run, on `eb55aa08`, passed with the checks of the time and is replaced here.
- All 34 arms exit 0 (`logs/wine/run.log`), and the checker says `RESULT: PASS`
  (`logs/wine/results.txt`). In detail:

- **Unset path = 0.1.105:**
  - `u`/`r`, `uo`/`ro`, `u3`/`r3`, `u`/`rf` and `s2u`/`s2r` have byte-identical extension strings
    (1,432, 1,364 and 1,062 bytes).
  - Every Glide stream is equal: vertex and state hashes, and every draw's state line.
  - `C:\retrogl.log` is equal, once the `nv10` line and the per-run values are taken out.
  - `n0`, `noff`, `nbad` and `ut` equal `u`.
  - `ut` (the trace switch set, `RETROGL_NV10` unset) writes no file and no log line.
- **Installed, not advertised:** in `fo`, `fc`, `fd`, `f3`, `fot` and `s2ot`, all 13 entry points
  raise `INVALID_OPERATION` and write nothing.
- **S1's 17 draws under combiners** (`ft`): the kind, reason, action and bits are as expected.
  - The totals equal the `D` lines: 17 draws, 17 lookups, 9 misses, soft 1, 1 conversion.
  - `f`, `n1`, `non`, `nratio`, `nfold` and `nnospec` give the same totals.
  - S1's counters on `f`'s line equal S1's own DLL's line (`s1f`): zero 8, dropped 8, soft 1,
    soft drops 0.
  - All six advertised modes and `s1f` (S1's DLL) give one Glide stream.
- **The trace lists exactly the probe's calls** (`s2t`): 674 calls (669 `C` and 5 `K`), each with
  its arguments, error and `chg`, and 59 `D` lines. Each `D` line has the expected kind, reason,
  action, bits and units. Every `N` line is the checker's model of the state.
- **`K` is every clear.** The 5 `K` lines are 3 with the depth bit (the setup's and one per frame)
  and 2 stencil-only `0x400` (one per frame).
- **The classifier.** `s2t` makes 36 lookups and 11 misses. Frame 0 misses on its 7 keys, and
  frame 1 misses nothing.
- **Every counter is exercised.** `s2t` draws every kind, every `color` variant, every reason and
  `zero`, `drop` and `rm` at least once, and one soft drop. To software: 0.
- **S1's counters** on `s2t`'s line equal the `D` lines: zero 22 (22 draws drawn so), dropped by
  the colour-mask rule 17, plus 1 soft drop, makes the 18 dropped. Against S1's DLL on the same
  probe (`s2s1`): zero 22, dropped 17 and soft drops 1 match. S1's soft is 2, against S2's 3
  conversions, because only S2 raises the bordered texture's `0x80` (see
  [Review fixes](#review-fixes-2026-12-22)).
- **The cases the design's S2 row names.** Each one below gives `fallback` 0, `soft` 0, and Glide
  triangles or a counted drop, never a software span:
  - an unknown alpha-only program with a cube on unit 1 under leftover `MODULATE`, `REPLACE` and
    `ADD` environments;
  - an unknown RGB program;
  - P2 and P4 with the cube on unit 1.

  The bordered-texture and two-buffer cases are converted (`raw` 0x80 and 0x2, `soft` 1), and feedback
  stays `rm`. The colour program under a two-sided stencil is converted and dropped (`raw` 0x8,
  `why=soft act=drop`).
- **S2 draws nothing new, and tracing changes nothing.**
  - `s2s1` (S1's DLL), `s2` (untraced) and `s2bad` (unopenable trace) give the same streams as each
    other and as `s2t`: 54 steps, 1,431 draws, and the same 59 Glide `DRAW` lines.
  - `s2bad` logs "NO TRACE".
- **The cap** (`s2cap`): `RETROGL_NV10_TRACE_MB=1` over 60 frames. The file is cut at 1,053,405
  bytes by one `T` line (the last). 853 draws under combiners are counted, 299 of them traced.

**The design's S2 Wine case.** The case is an unknown program with a cube on unit 1 under leftover
`MODULATE`, `REPLACE` and `ADD` environments:
- The DLL keeps `fxMesa->fallback` at 0 and `soft` at 0, and the recorder sees triangles.
- The design's buggy value is a hook without the unit-1 exemption, which returns
  `FX_FALLBACK_TEXTURE_MAP`. Mutant D1 is that hook, and the checker kills it: `raw=0x1` and
  `soft=1` on P2, P4 and the cube cases.

## Mutation

Every new test was run against mutants of the code it guards. Every mutant was killed but the
controls and the documented equivalents, and every test fails under at least one mutant.

### After the review (round 2)

- **Native** (`logs/mutation/native_mutants_round2.py`, `.txt`), against the 17 tests: round 1's 36
  `M` mutants, 17 `R` mutants (the review's R1-R8 among them) and 27 `K` mutants of the key and the
  liveness code. **M 36/36, R 17/17 and K 24/24 killed.** The 3 controls (C1, C2, R0) survive as
  they must, and so do 3 documented equivalents:
  - K2: GL refuses two outputs of one portion naming one register, so the order a writer is looked
    for in cannot matter;
  - K10: `SCALE_BY_TWO`, `SCALE_BY_FOUR` and `SCALE_BY_ONE_HALF` never separate two kinds (the one
    form with a scale, `SPEC`, needs `SCALE_BY_TWO` with `BIAS_BY_NEGATIVE_ONE_HALF`, which GL
    refuses with the other two). No scale against any of them is killed (K10b, K10c, K10d);
  - K25: the live words carry the number of general combiners.

  `logs/mutation/key_equiv_probe.c` (`.txt`) measured those claims: K10 and K25 over 200,000
  random walks, and K31 over 61.8 million output changes (every witness of K31 reads a value
  nothing wrote, which is why the native test pins it with an explicit pair). Each of the 17 tests
  fails under at least one mutant; the table is at the end of the log.
  - **Against the 15 tests before the fix** (`native_mutants_round2_before.txt`, the same
    mutants): R1, R2 and R5-R8 survive, as the review said, and so do K7, K8, K10d, K13, K17, K21,
    K30 and K31.
- **DLL under Wine** (`logs/mutation/dll_mutants_round2.py`, `.txt`): **21 mutants, 21 killed; the
  control D0 passes.** D0 equals the shipped DLL once the three time fields are zeroed (round 2's
  check zeroes all three; round 1's missed the export directory's). D1-D16 are round 1's, made at
  `436316a`; the new ones:

  | mutant | killed by |
  |---|---|
  | D17 `K` written only for a clear with the colour or depth bit | the stencil-only clears missing from the trace: after `glClear 0x400` the probe finds an `S` line where its `K` belongs |
  | D18 `fxnv_unknown` and `fxnv_zero` swapped on the totals line | S1's counters against the `D` lines (zero 17, against the 22 draws drawn so) and against S1's DLL |
  | D19 `fxnv_softdrop` printed as 0 | the soft-drop counter never exercised, and S1's DLL says 1 |
  | D20 `fxtris.c` counts a soft drop as a colour-mask drop | the colour-mask drops 18 against 17, the soft drops 0 |
  | Dold the S2 DLL `eb55aa08` itself, through the new probe and checker | its totals line has no S1 counters, so the checker reads no totals line (`0 S2 'nv10 totals' lines`) |
- **Python** (`logs/mutation/py_mutants_round2.py`, `.txt`): **54 mutants, 54 killed.** Each of the
  16 tests (S2's 10 and the review's 6) fails under at least one of them; the table is at the end of
  the log.
  - Y1-Y28 are round 1's. Y23-Y27 run against `eb55aa08` and, as Y23r-Y27r, against `16d935a0`.
  - Z1-Z19 are new: the review commit's text through the tests' own reader at `436316a` (the
    totals line back to S2's, two counters swapped, one printed twice, a `%lu` dropped, `K` only for
    colour or depth, the `K` format, a code change in `fxdrv.h`, the note cut, removed or reversed,
    the comment back to "frame mark", a code change outside and inside `fxnvDestroy`, an extra
    increment in `fxtris.c`); git reporting `fxsetup.c` changed; the README's `K` row (S2's row, and
    without `0x400`); the review's DLL (its totals string, `eb55aa08` in its place, a function
    renamed in its symbol table); and `MD5SUMS` without it.
  - **The first run of this round left Z8 alive** (the note losing its first sentence): the test
    pinned only the middle of the note. It now pins the whole note as the one comment change in
    `fxdrv.h`, and Z8b (the note removed) and Z8c (the note saying the opposite) were added.

### Before the review (round 1)

- **Native** (`logs/mutation/native_mutants.py`, `.txt`): 36 mutants of `fxnvmatch_pin.h` against
  `test_icd_nv10_match.c`, compiled the `run_all.sh` way. **36 of 36 killed**, and the 2 controls
  survive as they must. C2 is a documented equivalent: `key[0]` without the colour mask, which the
  live words already carry. Each of the 15 tests fails under at least one mutant; the table is at
  the end of the log.
  - **The first round left 14 alive**, mostly in the builder's range rules and in the key's
    completeness. Two tests were killed by nothing. The test gained:
    - the key check on every live change;
    - the `E_TIMES_F`, mux-select and undefined-read cases;
    - `a_hash_match_alone_is_no_hit`;
    - `the_builder_keeps_what_a_value_can_cross`;
    - `each_claim_equals_nvref_on_random_inputs` now holds the matcher's own claim to nvref, where
      before it held the expected kind;
    - M36 and M37 as new mutants.
- **DLL under Wine** (`logs/mutation/dll_mutants.py`, `.txt`): **16 mutants, 16 killed; the control D0 passes.**
  Each mutant is the fork at `883994f` with one change, built with the same script and flags, run
  through the whole Wine matrix and judged by the checker. D0 is the unmutated rebuild. Each one
  below names what the checker saw first:

  | mutant | killed by |
  |---|---|
  | D1 the unit-1 target exemption removed: the design's buggy hook, `FX_FALLBACK_TEXTURE_MAP` for P2 and P4's cube | `raw=0x1 soft=1` on every P2 and P4 draw, in `ft` and `s2t` |
  | D2 the unit-0 target exemption removed | the cube-on-unit-0 case converted (`soft`), `why unit0` never drawn |
  | D3 the `fxcb_unit_served` exemption removed | the leftover `COMBINE` case converted (`raw=0x40`) |
  | D4 the classifier not called from `fx_check_IsInHardware` | every draw `unknown`, the reasons `-`, the totals wrong |
  | D5 `fxtris.c`'s hook removed: no bits, no `soft` | the border and two-buffer cases `soft=0`, conversions without soft draws |
  | D6 the trace's `chg` flag inverted | the model's `chg` against the trace's, on every call |
  | D7 S1's exit back before the texture rules | the border case not converted |
  | D8 a serial-keyed cache: emptied before every lookup | a miss where the cache holds the key: frame 0's repeated programs and every pass of frame 1 |
  | D9 the unknown programs' hashes not kept | the totals' `unknown programs` reads `none` |
  | D10 `fxnvInstall` outside `fxnv10_installs` | `ut`: a trace file and a log line with `RETROGL_NV10` unset |
  | D11 draws outside combiners counted | the totals exceed the `D` lines; `other` non-zero |
  | D12 `RETROGL_NV10_TRACE_MB` ignored | `s2cap`: no `T` line, 3 MB written |
  | D13 the mask's alpha bit read as R | the alpha-only programs `unknown` |
  | D14 the render-mode early return keeps the last draw's decision | the feedback case reads the previous draw's `color` |
  | D15 `glCombinerInputNV` not traced | the serial's moves and the trace's `chg=1` lines disagree; the `N` lines differ from the model |
  | D16 the `N` line written once per context | an `N` line missing where the model needs one |

  **Round 1** had 14 mutants (D1-D14) and the checker before its fix, and is kept as
  `logs/mutation/dll_mutants_round1.txt`. D4 was killed there only because the checker crashed on
  a `D` line reading `why=-`. The checker now reports such a line as a failure, D15 and D16 were
  added, and the whole round was run again.
- **Python** (`logs/mutation/py_mutants.py`, `.txt`): **28 mutants, 28 killed.** Each of the 10 S2 tests fails under at least one of
  them; the table is at the end of the log. The mutants are:
  - Y1-Y20: the fork's text, fed to the tests through their own reader at the S2 commits;
  - Y21: a stale pin;
  - Y22: the README losing a record's row;
  - Y23-Y27: the DLL, each copy with its own md5 so the test reaches the check aimed at. They are
    S1's DLL, the trace header string, one `movss` made `movsd`, an import renamed and an export
    renamed;
  - Y28: a file changed after `MD5SUMS` was written, against a passing control folder.

## Build

- **Script:** `voodoo-cleanroom/build/cand-nv10/build-mesafx-retail.sh` with `DRVSUFFIX=-nv10`.
- **Flags:** the shipping flags, `-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse`.
- **Source:** the fork at `436316a` (the review's head).
- **Build tag:** `0.1.107-nv10`. The script raises `cand-nv10/.buildnum` from 106 to 107 for
  the tag; it was put back to 106 afterwards, as found.
- **Warnings:** 543, as S1's build, S2's and 0.1.105's. Per file the counts equal 0.1.105's: the new
  and changed files add none.
- **Imports:** 195, equal to 0.1.105's: GDI32 17, KERNEL32 43, msvcrt 52, USER32 16, glide3x 67.
  The new code needs no new import: `getenv`, `fopen`, `fprintf`, `fflush`, `fclose` and
  `_vsnprintf` were already imported.
- **Exports:** 966, equal to 0.1.105's.
- **SSE2:** none in any of the 6,047 functions (410,332 instructions; `objdump -d`, the S1 test's
  rule).
- **Against `eb55aa08`:** the same 7,003 text symbols. Once every address is masked, one function
  differs, `fxnvDestroy`: a larger stack frame and three more arguments for its totals line.
- **The DLL:** `opengl32_retail_v0.1.107-nv10_16d935a0.dll`, copied from `cand-nv10/out/`. It is
  untracked and must never be committed. The build also rewrites 160 files the fork tracks (its
  `.o` files, `libglide3x.a`, `lib/opengl32.dll`); they were restored, and the fork's tree is clean.
- **Reproducibility:** Yes, apart from three time fields.
  - `dll_mutants_round2.py`'s D0 rebuilt `436316a` in a fresh copy, 12 minutes later. Its md5 is
    `853e0c1e`, and 7 bytes differ.
  - The 7 bytes are in three fields: the COFF header's TimeDateStamp, the PE CheckSum and the
    export directory's TimeDateStamp.
  - With those three zeroed, both DLLs are md5 `bfe20be2a8604e69f155ad361a7a6306` (`logs/build.txt`).
  - D0 also passed the whole Wine matrix.
- **`eb55aa08`** (from `883994f`) was built and checked the same way; `logs/build.txt` keeps that
  record below the new one (its D0: `ca930ff4`, zeroed `87955485`).

## The merge with `retro3dfx-0106-quality`

```
git -C voodoo-cleanroom/build/cand-nv10/build/retro3dfx-gl merge-tree --write-tree HEAD origin/retro3dfx-0106-quality
```

At the review's head `436316a` the answer is the tree `a9cfaf7a` and **two conflicts, one hunk
each**, in `fxdd.c` and `fxsetup.c`. They are the same two that S2's `883994f` and S1's `cff1231`
give, so neither S2 nor the review made the merge worse. (A tree id depends on the conflict labels,
which are the names on the command line: `HEAD` and `436316a` give different ids for the same
merge, and the log has both.)

- **`fxdd.c`:** the build-tag line. `0.1.107-nv10` meets `0.1.106-quality`. The blobs are the same
  as at `883994f`; the review does not touch `fxdd.c`.
- **`fxsetup.c`:** the include block. `#include "fxd3psse.h"` (0.1.105 candidate) meets
  `#include "fxlodbias.h"` (0.1.106 I4). Neither S2 nor the review touches `fxsetup.c`.
- **The review's two files merge cleanly.** `fxnvdraw.c` is new on this branch and is taken as it
  is. `fxdrv.h` auto-merges: 0106-quality adds two members to the context far from S2's lines, the
  merged file keeps the review's note, and `nvm` stays the context's last member.

The log is `logs/mergetree.txt`.

## Deviations from the design

- **The matcher is in `fxnvmatch.h`, not in `fxnv10.h`.** The step's brief allows a header of its
  own. `fxnv10.h` is S1's, and S1's tests pin it byte for byte.
- **Deferred to S3.** S2 draws no program, so these per-draw decisions are not made yet:
  - the cube's kind, that unit 1 really holds the normalisation cube (section 5.4's "and the cube's
    kind");
  - `spec`'s check for a 3- or 4-component cube;
  - `bump_l`'s `SKIP`, `DOT3` and `DOT3V` decision (paletted map or not, `RETROGL_DOT3=skip`);
  - the per-kind states `FXD3S_NV_FALLOFF`, `NV_SPEC`, `NV_AMB` and `NV_COLOR`.

  Today `FXD3S_IS_NV` covers `NV_ZERO` only, and every NV draw that is not dropped is `NV_ZERO`.
- **The texture rules apply to NV draws again.** S1 sent every draw it kept (`NV_ZERO`) past all of
  them. S2 runs them for those draws with the seven exemptions, so a border or a second unit on
  one TMU still raises its bit. `fxtris.c` then converts that bit, which is counted `soft`, as
  section 5.5 says. A dropped draw still returns before them, as in S1.
- **Classified in two places.** A draw is also classified in `fxtris.c` when
  `fx_check_IsInHardware` returned before the NV block (the render mode, the stencil), so that
  draw has a kind too.
- **Counts are per pipeline run, not per `glDrawElements`.** A draw the TNL module splits counts
  once per piece. `soft` is counted per draw, beside S1's per-check `conversion(s)`.
- **The trace is read only where `RETROGL_NV10` names a mode.** The design says "off by default";
  this also keeps the unset path at 0.1.105's.
- **Display lists are traced when they run, not when they are compiled.** A compiled setter's
  record is written when the list runs, in the form it replays.
- **S1's Wine checker fails on S2's DLL by design.** It expects S1's totals line. The S2 harness
  re-runs S1's arms with S2's expectations instead.

## Unproven

- **Nothing ran on silicon.** Every proof here is a host test or Wine over a recording fake Glide.
- **DOOM 3 has never run with this DLL.** The live fixture (S0e) will be the first trace of the real
  game.
- **How a parser finds a view is from research, not a trace.** The `K` row's rule (a view starts at
  a clear with the depth bit; a stencil-only clear is a shadowed light's) comes from the renderer
  research (r01, section 3). The probe clears the way it says; no trace of the real game has been
  split this way yet.
- **The soft-drop case is synthetic.** The colour program under a two-sided stencil was built to
  reach `FXD3_WHY_NV_SOFT`; nothing shows DOOM 3 draws that.
- **`fxnv_zero` is bounded, not checked exactly, against the `D` lines.** It counts checks, not
  draws: the checker holds it between 1 and the number of `act=zero` draws, and equal to S1's own
  DLL on the same probe.
- **S0e has not parsed this format yet.** The format is documented above and checked against a
  probe; nothing else reads it so far.
- **Four exemptions and one converted rule are never reached under Wine.** The extension is
  advertised only where cube maps and DOT3 exist. Under Wine that is the Voodoo 5 configuration
  (two TMUs, the combine extension), so no draw under combiners reaches these rules, and they are
  pinned only in the source test:
  - the two Voodoo 1 `BLEND` rules (4 and 6);
  - `!HaveCmbExt` (8);
  - the one-TMU rules: `MULTI` (9, converted) and `BLEND` (10).
- **The counts were never seen under a real frame.** The design's ~7 keys per frame are
  reproduced in a host replay and a two-frame probe only.
- **The trace's cost** on a real frame (about 4,000 passes) was not measured. The trace is a
  diagnostic, and the cap bounds its file.
- **Three spellings of the trace never occur in a probe run.** They are `err=?`, `-> ?` and an
  unnamed error (`err=0x%04X`). The probe drains the GL error before every traced call, so these
  are known from the source only.

## Bugs found for other tracks

- **`tools/glide3rec_gen.py`: the generated `grGet` writes only `params[0]`.**
  - `GR_VIEWPORT` (0x26) therefore leaves the ICD's screen size as stack garbage ("Voodoo Screen:
    6811492x2" under `MESA_FX_INFO`), and swrast clips every software span away.
  - **Consequence:** S1's `tools/nv10_wine.sh` "no LFB use" checks prove nothing.
  - **Workaround:** `nv10s2_wine.sh` patches its generated copy to answer 0, 0, 640, 480. The
    generator itself is not ours to change in this step.
- **A bordered `glTexImage2D` is refused by `fxIsTexSupported`,** which leaves the image with a null
  texture format. The probe's border case needs only the image's `Border`, which rule 5 reads, so
  it is unaffected. What the ICD does with such a texture outside combiners was not examined.

## Proposed rows for `tests/README.md`

This step does not edit that file; these are the rows to add.

Native list:

```
    test_icd_nv10_match.c  MesaFX ICD 0.1.107-nv10 candidate, NV10 stage S2: the matcher
                          (fxnvmatch.h or fxnvmatch_pin.h) against S0b's nvref.h - the five
                          programs' kinds, dead and live arguments, the clamped forms on random
                          inputs, the structural cache, the old face-mode classification; equal
                          keys give equal answers on random walks, and each field a kind reads
                          moves the key (the S2 review's F1)
```

Fix-to-test table:

```
| **voodoo-cleanroom ICD 0.1.107-nv10 candidate, NV10 stage S2: every draw under combiners classified by the matcher of section 5.4 and counted (kind, reason, soft, cache misses, the first 8 unknown hashes, and S1's counters again), still drawn by S1's rule; `RETROGL_NV10_TRACE`, whose `K` line is every `glClear` whatever its mask, not a frame mark (fork `retro3dfx-0107-nv10` `c0b482e`..`883994f`, review fixes `436316a`, on S1's `cff1231`; DLL `16d935a0`, superseding `eb55aa08`; 2026-12-22; host and Wine only, NOT RUN ON SILICON; `vcr-kmd/evidence/perf_1222/icdnv10s2/README.md`)** (clean-room lane). The review (verdict "fix") found six one-line mutants of the key and liveness code (R1, R2, R5-R8) alive under the 15 matcher tests - the code was right, and two new tests kill them; the trace's `K` line documented as the frame mark, though every `glClear` writes one and DOOM 3 clears the stencil alone before each shadowed light (comments fixed in `436316a`, and the probe now clears `0x400` once a frame); and S1's three counters still counted but printed by nothing (back on the totals line in `436316a`). The first S2 DLL `eb55aa08` is superseded | ICD (`drivers/glide/fxnvmatch.h`, `fxnvdraw.c`, `fxdd.c`, `fxtris.c`, `fxapi.c`, `fxdrv.h`, `Makefile.mgw`) | `native/test_icd_nv10_match.c` (17, `fxnvmatch_pin.h` = the branch's fxnvmatch.h byte for byte; mutants M 36/36, R 17/17, K 24/24, 3 controls and 3 documented equivalents survive) + `python/test_icd_nv10_source.py` (the S2 part, 10 tests, and the review's `test_s2r_*`, 6; skips loudly without the commits; 54/54 mutants) + `voodoo-cleanroom/tools/nv10s2_wine.sh` + `tools/nv10s2_probe.c` + `tools/nv10s2_check.py` (34 arms with 0.1.105's and S1's DLLs; 21/21 DLL mutants killed) |
```

## Files

**This folder:**
- `README.md`.
- `MD5SUMS`, which lists this folder's files.
- `opengl32_retail_v0.1.107-nv10_16d935a0.dll`: the candidate, built from `436316a`. Untracked,
  never commit it.
- `opengl32_retail_v0.1.107-nv10_eb55aa08.dll`: S2's DLL before the review, built from `883994f`,
  kept for the record. Untracked, never commit it.
- `logs/build.txt`: the commits, the build, the DLL's checks and the reproducibility check, for
  `16d935a0` and, below it, for `eb55aa08`.
- `logs/mergetree.txt`: the merge check against `retro3dfx-0106-quality` at the review's head (with
  `HEAD` and with `436316a`), at `883994f` and at `cff1231`, with both conflict hunks.
- `logs/tests/`: `test_icd_nv10_match.txt`, `test_icd_nv10_state.txt`, `test_nvref.txt` and
  `pytest.txt`, each with its command.
- `logs/wine/`: the Wine run on `16d935a0` (`NV10S2_RUN=4102`), with the probe and checker as they now
  stand; it replaces the first run on `eb55aa08`.
  - `results.txt` is the checker's verdict, `run.log` each arm's exit code, and `harness.txt` the
    whole harness log.
  - Every arm's `.out` (the probe) and `.icdlog` (`C:\retrogl.log`).
  - The traces `s2t`, `ft`, `fot` and `s2ot`.
  - `s2cap.out` and `s2cap.trace` as digests (md5, size, head and tail).
  - `dumps.md5`: the md5, lines and bytes of each arm's Glide stream.
  - `binaries.md5`, `icd.md5`, `ref.md5`, `s1.md5` and `glide3rec_ids.txt`.
- `logs/mutation/`: `native_mutants`, `dll_mutants` and `py_mutants`, each a `.py` with its `.txt`
  log, and `dll_mutants_round1.txt` (before the review); `native_mutants_round2`,
  `dll_mutants_round2` and `py_mutants_round2`, each a `.py` with its `.txt` log,
  `native_mutants_round2_before.txt` (round 2's native mutants against the 15 tests before the fix)
  and `key_equiv_probe.c` with its `.txt` (after the review).

**Elsewhere, untracked in retro-agent and not committed (this step's rule):**
- `tests/native/fxnvmatch_pin.h`
- `tests/native/test_icd_nv10_match.c`: 17 tests since the review
- `tests/python/test_icd_nv10_source.py`: the S2 part and the review's part, on S1's tracked file
- `voodoo-cleanroom/tools/nv10s2_probe.c`
- `voodoo-cleanroom/tools/nv10s2_wine.sh`
- `voodoo-cleanroom/tools/nv10s2_check.py`

## NV10 stage S3 (2026-12-23): the programs and the palette owner

Clean-room lane, in our MesaFX ICD fork `retro3dfx-gl`. **Host and Wine only. Nothing here ran on
silicon.** No fleet box was contacted, nothing was pushed, and nothing in retro-agent was
committed. The DLL must never be committed.

- **Contract:** design section 7, row S3. Section 3.2 has the programs and their exactness,
  section 4.2 P2's first-order model, section 5.4 the rules under combiners, and section 5.6 the
  palette owner.
- **S3 in one line:** the draws the matcher (S2) names P1, A and P3/P5 now have Glide programs
  of their own. P2 is drawn as 0.1.105's DOT3 pass with a white primary colour. Every table that
  goes into the texture palette, DOT3's or A's, goes through one record. P4 and unknown programs
  still take S1's rule (`NV_ZERO`), because P4 is S4's and S5's work. In S3, A stands in for P4 in
  the palette-owner tests.
- **Fork:** one commit on `retro3dfx-0107-nv10`, after S2's review head `436316a`. It is not pushed.
  - **`b7a040f`** "NV10 S3: P1, A and P3/P5 drawn with programs of their own, P2 as the DOT3 pass
    with a white primary, the palette owner". It touches 10 files (+1041 −43). It was the branch
    head until the review's `7e8a6e2`, a comment, followed it.
- **DLL:** `opengl32_retail_v0.1.107-nv10_aed1d79c.dll`.
  - md5 `aed1d79c01380289a1157257e473418b`, 3,035,232 bytes, built from `b7a040f`.
  - The build tag is `0.1.107-nv10`, the same as S1's and S2's. The md5 tells them apart, and so
    does the log: S3's totals line says "S3: P1, P2, A and P3/P5 drawn by programs of their own",
    and an `nv10 programs:` line follows it.
- **Unset path.** With `RETROGL_NV10` unset, the ICD is 0.1.105's. This was proved under Wine
  against 0.1.105's DLL `a73eb2b5`, in both `RETROGL_DOT3` modes:
  - the extension string is byte-identical;
  - the Glide recording of the ARB path is hash-identical, for S1's probe, the S3 probe's 10 ARB
    cases and the d3pal probe's 14 steps;
  - `C:\retrogl.log` is the same, once the nv10 lines, pids and handles are taken out.

  The same holds with `RETROGL_NV10=flat` while no program enables the combiners (arms `f3`,
  `f3d`, `pf` and `pfd`). The new work on a path a game reaches with the switch unset runs only at
  state changes, never per vertex or per pixel:
  - one compare in `fx_emit_units` (`FXD3S_IS_NV`) each time the vertex format is chosen;
  - one compare of the old and new state in `fxCheckIsInHardware`;
  - one `FXD3S_IS_NV` test in `fxSetupTexture_NoLock`;
  - the false `NVCombine.enabled` and kind-tag tests in the DOT3 palette code.

### What S3 changes

- **`fxnvhw.h`** (new, 506 lines). It is pure C, and the host test compiles it as
  `tests/native/fxnvhw_pin.h`. It holds:
  - which state each kind gets (`fxnvh_state`);
  - each state's program, as data (`fxnvh_program`): the colour and alpha combines of TMU1, TMU0
    and the frame buffer;
  - A's table (`fxnvh_amb_build`) and the unpaletted A's constant (`fxnvh_ambv_c`);
  - the texture units each state's vertices carry (`fxnvh_emit_units`);
  - the palette owner's keys and rules (`FXNVH_PAL_*`, `fxnvh_saved_key`, `fxnvh_dot3_key`,
    `fxnvh_owns_unit0`).
- **`fxnvsetup.h`** (new, 243 lines, included by `fxsetup.c`).
  - It applies a program (`fxnvSetupTexture_NoLock`), sends A's table through the record
    (`fxnv_amb_ensure`) and gives P2's combine (`fxnv_p2_comb`).
  - Its compile-time checks (`FXNV_CHK`) tie every Glide number and driver state that
    `fxnvhw.h` mirrors to the real one. A wrong mirror fails the build.
- **`fxnvdraw.c`:**
  - `fxnvHwState`: the state of a draw, from the matcher's kind and then the textures it reads;
  - `fxnvEmitUnits`;
  - the counters, and an `nv10 programs:` line after the totals line.
- **`fxdd.c`:** `fx_check_IsInHardware` takes the state from `fxnvHwState`, where S1's colour-mask
  rule was. The combine-extension rule (an environment the board cannot combine) is now skipped
  whenever the combiners are on, as design section 5.4 says. S2 skipped it for the NV states only,
  which would have left P2 (`FXD3S_DOT3`, no NV state) under it and sent P2 to software.
- **`fxsetup.c`:**
  - `fxSetupTexture_NoLock` sends a program state to `fxnvSetupTexture_NoLock`; `NV_ZERO` keeps
    S1's setup;
  - the palette owner is in `fxd3_palette_for_setup` and `fxd3PaletteForDraw`;
  - a vertex-mode P2 render start that finds no light gets a white colour array.
- **`fxsetup.h`:** while the combiners are on, P2's unit-0 combine is 0.1.105's DOT3 pass with the
  environment read as MODULATE by white (`fxnv_p2_comb`).
- **`fxvb.c`:**
  - `fx_emit_units` takes the program states from `fxnvEmitUnits` and every other state as 0.1.105
    does;
  - `fxnvVertexUnits` chooses the vertex format again when the state changed and the units differ.
- **`fxtris.c`:** `fxCheckIsInHardware` calls `fxnvVertexUnits` when the state changed and no
  fallback did.
- **`fxdrv.h`:**
  - four states: `NV_FALLOFF` 6, `NV_AMB` 7, `NV_AMBV` 8 and `NV_COLOR` 9;
  - `FXD3S_IS_NV`;
  - three context members after S2's `nvm`: `d3palDot3Key`, `d3palNvLq[3]` and `nvSerial`, which
    is the last.
- **`fxapi.c`:** the `ADVERTISED` log line names S3.

### The programs

Where a program reads two textures, unit 0's texture is on TMU1 and unit 1's on TMU0. TMU1 is
upstream and feeds TMU0, as in Mesa's own two-TMU setup.

- **P1** (`NV_FALLOFF`): G = TEX0.a. The texture's TMU passes its own alpha, and the frame buffer
  writes it. **Exact.**
- **A, bump map paletted** (`NV_AMB`): G = max(0, clamp(exp C0 · exp TEX0)) × TEX1.a.
  - TMU1 reads unit 0's bump map through A's table, which holds each normal's term with C0.
  - TMU0 multiplies unit 1's falloff by TMU1.
  - **Within 4 LSB.**
- **A, bump map unpaletted** (`NV_AMBV`): DOOM 3's `_flat`, or any other unpaletted map.
  - The falloff TMU's constant alpha is the flat normal's (128, 128, 255) term with C0.
  - **Faithful for `_flat`** (under 1 LSB). Any other map is drawn with the lighting but without
    its bump detail, as the design says.
- **P3/P5** (`NV_COLOR`): rgb = TEX0 × V × TEX1 × C1.
  - TMU1 = TEX0 × C1, with C1 as TMU1's constant colour.
  - TMU0 = TEX1 × TMU1.
  - The frame buffer multiplies by V: the iterated colour (MODULATE), its inverse (INVERSE,
    `c_invert`) or nothing (IGNORE).
  - **Within 3 LSB.**
- **P2** (`DOT3` and `DOT3V`): 0.1.105's DOT3 pass, with its unit-0 environment read as MODULATE by
  a white primary colour. The combiners replace the environment, and P2's program reads TEX0 and
  TEX1, never the primary colour.
  - Draw mode: the TMU passes the palette's value. **Within 4 LSB.**
  - Vertex mode (the default `RETROGL_DOT3`): 0.1.105's MODULATE by the per-vertex term, doubled.
    **Within a derived 10 LSB** (see the deviations).
  - Under combiners it is bit for bit its ARB twin, the same draw with combiners off.

**Why A's table is not the DOT3 table with 255 × C0 as the light.** That builder rounds the light
and the term to bytes, and the 6666 download then drops two more bits. With TMU0's truncating
multiply, the result strays up to 5.2 LSB from GL's. `fxnvh_amb_build` keeps the light at 1/32768
and gives each entry the 6-bit value nearest the exact term, so less than 3.5 LSB is left. The
native test measures 3.261 LSB at worst; a byte-light table would give 5.546.

### The palette owner (section 5.6)

h5 Glide sends a palette download to every TMU, so the board holds one table. Every table goes
through one record (`d3palInHw`, `d3palKey`, `d3palSrc`, `d3palGen`, `d3palHw`):

- An NV table's key is its kind tag without `FXD3P_KEY_VALID`, so no DOT3 key ever matches it.
  A's light is kept beside the key at full precision (`d3palNvLq`) and compared whole.
- When an NV table replaces a DOT3 table, the last DOT3 key is saved (`d3palDot3Key`).
- A P2 setup that finds an NV table sends nothing, and marks the table unknown.
  - Its render start sends the draw's own key, as 0.1.105's does.
  - A render start that finds no light sends the saved key.
  - So each P2 sends one table, and no P2 draws on an NV table.
- An NV kind that reads unit 0 through an NV table (A) gets no global-palette restore at its setup.

The design's sequences, checked under Wine by content in both `RETROGL_DOT3` modes, with A for P4:

- **P2 (flat key), A, P2 (flat key)** sends 3 tables, and the last one is P2's. The buggy value
  (the record left on the flat key, so the last P2 keeps A's table) is DLL mutant D13, and it is
  killed.
- **P2, P2 with one key** sends 1 table.
- **A P2 with no light after A** sends the last DOT3 key.
- **No NV kind** sends the global palette back.

### Tests

**Native: `tests/native/test_icd_nv10_hw.c`.** 14 tests, 14 passed, 0 warnings
(`logs/s3/tests/test_icd_nv10_hw.txt`).

```
gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs tests/native/test_icd_nv10_hw.c -lm -o <scratch>/test_icd_nv10_hw
```

- It compiles `tests/native/fxnvhw_pin.h`, a byte-for-byte copy of the fork's `fxnvhw.h` at
  `b7a040f` (md5 `8492c4175ec0cc3581f1c8658c9b1e13`).
- It runs every program through the r04 section 4.1 integer model and compares the result with
  `tests/native/nvref.h`. Each test also asserts the old or buggy value.

| test | asserts (new value; old or buggy value) |
|---|---|
| `header_under_test` | the pin is the fork's header; the mirrors' numbers |
| `each_kind_gets_its_state` | every kind's state for every texture shape; S1's rule for P4 and unknown programs |
| `the_units_each_state_emits` | the coordinates each state's vertices carry |
| `p1_is_exact` | 0.000 LSB; local and other swapped gives 255 |
| `a_paletted_is_within_4_lsb` | 3.261 LSB; a byte-light table gives 5.546 |
| `a_on_flat_is_exact` | 0.996 LSB (faithful) |
| `a_unpaletted_is_the_flat_normals_term` | the constant is the flat normal's term, not the texel alpha |
| `p3_p5_are_within_3_lsb` | 2.817 / 2.753 / 2.100 LSB (modulate / inverse / ignore) |
| `p2_draw_mode_is_within_4_lsb` | 3.498 LSB |
| `p2_vertex_mode_is_the_first_order_model` | section 4.2's model, 7.494 LSB where the ratio fits |
| `p2_reads_no_primary_colour` | P2's result does not move with the primary colour |
| `the_constants` | C1 rounded, A's constant `ceil(256 t / 255) - 1` (200 for DOOM 3's vector) |
| `the_contract_mutations_fail` | each design mutation exceeds its bound (local/other, iterated alpha, halved and wrong-vector tables) |
| `the_palette_owner` | the four sequences above, and the buggy record of each |

S1's, S2's and S0b's native tests, built and run the same way, still pass:
`test_icd_nv10_state.c` 14/14, `test_icd_nv10_match.c` 17/17 and `test_nvref.c` 17/17, all with 0
warnings. S3 does not touch their headers (`logs/s3/tests/`).

**Python: `tests/python/test_icd_nv10_source.py`.** S3 adds 16 tests (`test_s3_*`) to the file
that S1 and S2 extended. On a clone without `b7a040f` they skip, loudly. The whole file runs 46
tests, and all 46 pass (`logs/s3/tests/pytest.txt`).

- **The commit:** it changes the 10 files it names and nothing else, and its parent is `436316a`.
  The scanner that finds what each function changed is itself tested.
- **The pin and the new files:** the pin is the fork's `fxnvhw.h`. The new files carry no GPL
  text.
- **The mirrors:** every number `fxnvhw.h` mirrors has its `FXNV_CHK` in `fxnvsetup.h`.
- **The unset path:** every new reference is where it is pinned, behind a test that is false with
  `RETROGL_NV10` unset:
  - `NVCombine.enabled`;
  - an NV state, which only `fxnvHwState` or the conversion under combiners sets;
  - a kind tag in the palette record, which only A's setup writes.
- **The wiring:**
  - the draw state comes from `fxnvh_state` where S1's rule was;
  - the combine-extension rule is skipped on `NVCombine.enabled`;
  - P2's combine is 0.1.105's DOT3 pass with combiners off;
  - the vertices carry the state's units;
  - the new states and context members come last;
  - the `nv10 programs:` line prints what it counts.
- **The DLL:**
  - it carries the programs' strings and no SSE2;
  - its imports (195) and exports (966) equal 0.1.105's;
  - the Wine verdict on it is PASS.
- **This folder:** `MD5SUMS` lists S3's files, and each one matches its md5.

**Wine: `voodoo-cleanroom/tools/nv10s3_wine.sh`.** It runs with `tools/nv10s3_probe.c`,
`tools/nv10s3_check.py` and `tools/nv10s3_eval.c`, over the recording fake Glide. The run has 18
arms, and the verdict is **RESULT: PASS** (`NV10S3_RUN=36`, `logs/s3/wine/results.txt`).

```
bash voodoo-cleanroom/tools/nv10s3_wine.sh <aed1d79c.dll> <outdir> voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll
```

- **The unset path:** every "same" line holds. The arms are `u1`/`r1`, `u1d`/`r1d`, `u3`/`r3`,
  `u3d`/`r3d`, `f3`, `f3d`, and the d3pal probe's `pu`, `pud`, `pf` and `pfd` against `pr` and
  `prd`.
- **`s3v` and `s3d`** (`RETROGL_NV10=flat`, `--nv`; the vertex and draw modes):
  - **Programming:** all 30 draws under combiners hold their kind's program. That covers the
    combines and which call set them, the TMUs' textures, TMU1's constant C1, the blend, the colour
    mask, and the vertex layout's ST0/ST1.
  - **The palette record:** the sequences above.
  - **The ICD's own counts:**
    - 30 draws classified, none to software and none unknown;
    - one converted by S1's rule (O7's stencil);
    - drawn: p1 1, a 10, a unpaletted 2, p3/p5 4, p2 12.
  - **End to end:** the recorded Glide state (combines, constants, palettes by content, blend) and
    the probe's own texels and vertex values go through the r04 section 4.1 integer model, and the
    result is compared with `nvref` on the GL program. The recorder keeps palettes but not texel
    content, so the probe prints the texels it uploaded.

| kind | bound | worst, vertex mode (`s3v`) | worst, draw mode (`s3d`) |
|---|---|---|---|
| P1 | exact | 0 | 0 |
| A, paletted | 4 LSB | 2.94 | 2.94 |
| A, `_flat` | exact (under 1 LSB) | 0.95 | 0.95 |
| P3/P5 | 3 LSB | 2.87 | 2.87 |
| P2, light constant over the draw | 4 LSB (draw); 10, derived (vertex) | 8.84 | 3.49 |
| P2, any light | its ARB twin | equal on every texel and vertex | equal |

**Corrected by the review:** the vertex mode's 10 LSB holds only where the halved ratio fits. S3's
light never reached the region where it clamps, and there P2 draws 2z, up to 191 LSB off GL (255
with a flat term under 32). The review's table is in [its section](#nv10-stage-s3-review-2026-12-23).

- **Two state changes the S3 wiring answers.** These were added after the first DLL mutation
  round:
  - **O6**, P2 under an environment the board cannot combine (unit 1: `ADD_SIGNED` of two
    `ONE_MINUS_SRC_COLOR` operands, scale 2). It is drawn as P2 with p2c's table, equal to its
    ARB twin.
  - **O7:** A; then the same A sent to S1's rule by a two-sided stencil change alone, whose
    vertices drop ST1; then A again, with ST0 and ST1 back. The probe loads
    `glActiveStencilFaceEXT` and the stencil calls for it.

### Mutation

- **Native** (`logs/s3/mutation/native_mutants_s3.py` and `.txt`): 35 mutants of `fxnvhw.h`, all
  35 killed. The 3 controls (no edit, a comment, an equivalent bound) survive, as they must. Each
  of the 14 tests is killed by at least one mutant.
- **DLL** (`logs/s3/mutation/dll_mutants_s3.py` and `.txt`). Each mutant is the fork at `b7a040f`
  with one regression. It is built as the shipping DLL in a tree of its own, then run through all
  18 arms, and the checker must answer FAIL.
  - **Round 1** (`dll_mutants_s3_round1.txt`): 30 mutants, 28 killed. D25 (the combine-extension
    exemption back on the NV states) and D29 (the vertex units not chosen again on a state change)
    survived, because no probe case reached them. The probe then gained O6 and O7.
  - **Round 2** (`dll_mutants_s3.txt`): 30 mutants, all 30 killed. D25 is killed by O6: P2
    under that environment went to S1's rule. D29 is killed by O7: S1's draw kept A's ST1.
  - In both rounds, D0 (the control, rebuilt from `b7a040f`) passed. It equals the shipped DLL
    once the PE and export time stamps and the checksum are zeroed. Dold, S2's DLL `16d935a0`,
    is killed.
  - The design's mutations are all there:
    - local and other swapped: D1-D3;
    - the shift dropped: D4;
    - the palette halved: D5;
    - A's palette built from the wrong vector: D6, D7;
    - iterated alpha left in a combine: D8, D9;
    - a non-white primary on P2: D10-D12;
    - the palette owner's buggy values: D13-D18.

    D19-D30 guard the rest of the wiring. There is no D28: the numbering has a gap.
- **Python** (`logs/s3/mutation/py_mutants_s3.py` and `.txt`): 54 mutants run against the 16 S3
  tests:
  - W1-W35: the fork's source, or git's answers about it;
  - H1-H3: the tests' own scanner;
  - B1-B6: the DLL;
  - V1-V8: the Wine verdict;
  - M1, M2: `MD5SUMS`.

  The rounds:
  - **Round 1** (`py_mutants_s3_round1.txt`): 53 killed. W21 survived: it checks a
    mirror against the wrong state, and the mirror test matched a prefix. The test now
    matches whole names, and asserts that the old substring match is fooled.
  - **Round 2** (`py_mutants_s3.txt`): all 54 killed. Each of the 16 tests is killed by
    at least one mutant.

### Build

- **Script and flags:** `voodoo-cleanroom/build/cand-nv10/build-mesafx-retail.sh`,
  `DRVSUFFIX=-nv10`, with the shipping flags `-O2 -ffast-math -march=pentium3 -mtune=pentium4
  -mfpmath=sse`. The build tag is `0.1.107-nv10`; `.buildnum` was put back to 106 afterwards.
- **Warnings:** 543 (87 distinct), equal to S2's build of `436316a`.
- **Imports:** 195, equal to 0.1.105's: GDI32 17, KERNEL32 43, msvcrt 52, USER32 16, glide3x 67.
- **Exports:** 966, equal to 0.1.105's.
- **SSE2:** none in any of the 6,052 functions (411,649 instructions).
- **Reproducibility:** each DLL mutation round's D0 rebuilt `b7a040f` in a fresh tree. Both
  builds are the shipped DLL apart from the three time and checksum fields (zeroed md5
  `fe19dd6ac66f45ba995c35530176e8b6` all three).
- **The fork's tree:** the build rewrites the fork's tracked objects. They were restored, and the
  tree is clean.
- **Log:** `logs/s3/build.txt`.

### The merge with `retro3dfx-0106-quality`

```
git -C voodoo-cleanroom/build/cand-nv10/build/retro3dfx-gl merge-tree --write-tree HEAD origin/retro3dfx-0106-quality
```

At `b7a040f` the answer is the tree `2c1ddb6b`, exit 1, with **two conflicts, one hunk each**.
They are the same two as at S2's `436316a` (tree `a9cfaf7a`):

- **`fxdd.c`:** the build-tag line, where `0.1.107-nv10` meets `0.1.106-quality`.
- **`fxsetup.c`:** the include line, where `fxd3psse.h` meets `fxlodbias.h`.

S3's other edits to `fxdd.c` and `fxsetup.c` merge cleanly, and `fxdrv.h` and `fxsetup.h`
auto-merge. The log is `logs/s3/mergetree.txt`.

### Deviations from the design

1. **The unpaletted A uses the falloff TMU's constant alpha.** The design sets every vertex's
   alpha to c in the render start and multiplies by iterated alpha. S3 puts c in TMU0's constant
   alpha instead. That is one register write per draw and no rewrite of the colour array, and no
   combine reads iterated alpha (one of the design's mutations to fail).
   - c is `ceil(256 t / 255) - 1`, so the multiply never falls a whole LSB below GL's value. For
     DOOM 3's vector (0.5, 0.115, 0.8925) that is 200, the design's value.
2. **A's table keeps the light at 1/32768.** It does not use the draw-mode builder with 255 × C0
   as the light texel: that builder misses the 4 LSB bound (5.2-5.5 LSB, see above).
3. **The TMUs are swapped from the design's table.** For A and for P3/P5, unit 0's texture is on
   TMU1 and unit 1's on TMU0; the design's table has them the other way round. This is the
   driver's fixed two-unit mapping of coordinates (`fxvb.c`: TMU0 takes unit 1's, TMU1 unit 0's),
   with TMU1 upstream. The products are the same and stay within their bounds. A's table is one
   palette either way, because h5 Glide sends it to both TMUs.
4. **P2's white primary comes from its program in the draw mode.** The program does not read the
   primary colour. In the vertex mode the per-vertex term already replaces the colour array, and a
   render start with no light gets a white array (`fxnv_p2_white`). Non-white P2 draws are counted
   on their own (`fxnv_p2tint`, on the `nv10 programs:` line), never in `fxd3_tinted`.
5. **"`_flat`: exact" is checked as faithful.** It is checked as under 1 LSB against GL's real
   value (0.95), not as equal to GL's rounded byte. The program's floor multiply gives one of the
   two neighbouring bytes.
6. **An unpaletted A other than `_flat` is checked at the flat normal.** That is what the program
   draws. Against GL on the map's own normals, the bump detail is missing (up to 200 LSB, reported
   and not claimed). This is the design's defined fallback.
7. **P2's 4 LSB bound holds in the draw mode only.** In the vertex mode (the default
   `RETROGL_DOT3`), a constant light gives up to 8.84 LSB, from 0.1.105's own vertex-mode DOT3
   pass. The derived bound is under 10 LSB:
   - the halved ratio is rounded and cut to 6 bits;
   - the multiply's floor is then doubled;
   - the byte term adds the rest.

   P2 under combiners is bit for bit its ARB twin, so this is no S3 regression.

   **Corrected by the review (F1):** that bound holds only where the halved ratio fits. Where it
   clamps (a normal lit more than twice as strongly as the flat normal) P2 draws 2z, and with a
   flat term under 32 the term is floored there too: up to 191 and 255 LSB off GL, measured
   natively. The Wine probe's light never reached that region; the review's cubes `cg` and `cb` do
   (203 and 163 LSB). Both regions are now asserted, and the code is unchanged: see
   [the S3 review](#nv10-stage-s3-review-2026-12-23).
8. **P2 with a light that varies over the draw is checked against its ARB twin.** Under Wine it is
   bit for bit its ARB twin. The native test checks the program against section 4.2's first-order
   model (`p2_vertex_mode_is_the_first_order_model`). The Wine check does not evaluate section 4.2
   on the recorded state itself.

   **Changed by the review:** the Wine check now does. For each P2 draw with a constant light it
   computes section 4.2's table from the probe's palette and the light texel and compares it with
   the table the card holds, and in the vertex mode it checks that every vertex's alpha is the flat
   term (13 of 13 draws in each mode).
9. **P3/P5 are checked over the first 256 texels of the colour texture.** The probe builds those
   256 so that they take every value in every channel. All of the light texture is checked.
10. **The harness checks more than the design's hash.** The Wine check reads the vertex layout's
    ST0/ST1 on every draw and has the two state-change cases O6 and O7. The native model refuses a
    colour source in an alpha unit (an h5 Glide alpha combine gives zero for one). The Wine
    evaluator is still lenient there; the programming check covers it instead.
11. **No TNL-reuse test.** Design section 5.6 (the TNL-reuse row) and section 8 (risk 9) ask for an
    S3 Wine test that the reuse key includes the NV kind, "because P4 rewrites TMU1's coordinates".
    S3 has no such test, for two reasons:
    - no S3 program rewrites a coordinate (P4 is S5's);
    - `t_reuse.h` reuses only the vertex stage's positions, clip coordinates and clip codes, and
      every texture coordinate is emitted again on every pass.

    The test belongs with P4, in S5.

    **Done in the review (F2):** two Wine arms with the reuse on (`s3vr`, `s3dr`) and three cases
    under a moved modelview (O9). The Glide stream equals the arms without reuse byte for byte,
    while 49 of 52 draws reuse the positions. A rerun with P4 drawn by its own program is still
    S4's and S5's.

### Observations (not bugs)

- **An ARB DOT3 draw after an NV A draw runs on TMU1.** A's setup leaves the bump map resident on
  TMU1, and Mesa's single-TMU setup follows the texture's TMU (`whichTMU`). The result is exact:
  the classic pass on TMU0 is BLEND/ONE, which equals the other input. This is 0.1.105's residency
  behaviour.
- **The d3pal probe's context address is 8 bytes off 0.1.105's** (`00c90f90` against `00c90f98`).
  S2's DLL `16d935a0` shows the same address, so the difference comes from the S1/S2 heap layout.
  The checker normalises the `screen=` field that prints it.

### Unproven

- **Silicon.** Nothing ran on the Voodoo 5 6000: not the programs, the constants (does TMU1's
  constant reach the C slot as r04 section 4.2 says?), nor the broadcast palette.
- **`MESA_FX_POINTCAST` per-TMU palettes.** S3 assumes h5 Glide's broadcast (one table).
- **Speed.** The extra downloads and setups are counted, not timed.
- **The picture.** No frame was rendered or looked at; the integer model stands in for it.
- **P4** stays on S1's rule until S4 and S5.
- **Which unit's coordinates feed each TMU.** The probe uses the same st on both units, so a swap
  of the two TMUs' coordinates would not show.
- **DOOM 3 itself.** It never ran on this DLL. The probe's programs are the design's extraction
  of NV10's.
- **The TNL-reuse interplay** was not tested (deviation 11). With the defaults it does nothing:
  `RETROGL_TNL_REUSE` is off, and it keys only buffer-object vertices, which DOOM 3 does not get
  by default (`RETROGL_VBO`). **Review:** now tested under Wine for P1, A, P2 and P3/P5; with P4
  it is still unproven.

### Bugs found for other tracks

None.

### Proposed rows for `tests/README.md`

This step does not edit that file; these are the rows to add. **Superseded by the S3 review's
rows**, [at the end](#proposed-rows-for-testsreadmemd-after-the-review).

Native list:

```
    test_icd_nv10_hw.c     MesaFX ICD 0.1.107-nv10 candidate, NV10 stage S3: the hardware
                          programs (fxnvhw.h or fxnvhw_pin.h) through the r04 section 4.1 integer
                          model against S0b's nvref.h - P1 exact, A within 4 LSB (_flat faithful),
                          P3/P5 within 3, P2 within 4 (draw mode) or section 4.2's model (vertex
                          mode); A's table and constant; each design mutation fails; the palette
                          owner's sequences and their buggy records
```

Fix-to-test table:

```
| **voodoo-cleanroom ICD 0.1.107-nv10 candidate, NV10 stage S3: P1, A and P3/P5 drawn by Glide programs of their own, P2 as 0.1.105's DOT3 pass with a white primary, one owner for the texture palette (fork `retro3dfx-0107-nv10` `b7a040f`, on S2's `436316a`; DLL `aed1d79c`; 2026-12-23; host and Wine only, NOT RUN ON SILICON; `vcr-kmd/evidence/perf_1222/icdnv10s2/README.md`, section S3)** (clean-room lane). With RETROGL_NV10 unset the extension string, the ARB path's Glide recording and the log equal 0.1.105's. The first DLL mutation round left D25 (the combine-extension exemption) and D29 (the vertex units on a state change) alive, so the probe gained O6 and O7. The first Python round left W21 alive (a mirror test that matched a prefix), so that test now matches whole names | ICD (`drivers/glide/fxnvhw.h`, `fxnvsetup.h`, `fxnvdraw.c`, `fxdd.c`, `fxsetup.c`, `fxsetup.h`, `fxvb.c`, `fxtris.c`, `fxdrv.h`, `fxapi.c`) | `native/test_icd_nv10_hw.c` (14, `fxnvhw_pin.h` = the branch's fxnvhw.h byte for byte; 35/35 mutants, 3 controls survive) + `python/test_icd_nv10_source.py` (the S3 part, 16 tests; skips loudly without the commit; 54/54 mutants) + `voodoo-cleanroom/tools/nv10s3_wine.sh` + `tools/nv10s3_probe.c` + `tools/nv10s3_check.py` + `tools/nv10s3_eval.c` (18 arms with 0.1.105's DLL; 30/30 DLL mutants in the second round) |
```

### Files (S3)

**This folder:**
- `opengl32_retail_v0.1.107-nv10_aed1d79c.dll`: S3's candidate, built from `b7a040f`. It is
  untracked; never commit it.
- `logs/s3/build.txt`: the commit, the build, the warnings, the DLL's checks and the
  reproducibility check.
- `logs/s3/mergetree.txt`: the merge check at `b7a040f`, its two hunks, and the same check before
  the commit.
- `logs/s3/tests/`: `test_icd_nv10_hw.txt`, `test_icd_nv10_state.txt`,
  `test_icd_nv10_match.txt`, `test_nvref.txt` and `pytest.txt`, each with its command.
- `logs/s3/wine/`: the Wine run on `aed1d79c` (`NV10S3_RUN=36`).
  - `results.txt` is the checker's verdict, `run.log` each arm's exit code, and `harness.txt`
    the whole harness log.
  - Every arm's `.out` (the probe) and `.icdlog` (`C:\retrogl.log`); the d3pal arms are in
    `d3pal/`.
  - `eval_in.txt` and `eval_out.txt`: the integer model's input and output.
  - `dumps.md5`: the md5, lines and bytes of each arm's Glide stream.
  - `binaries.md5`, `icd.md5`, `ref.md5` and `glide3rec_ids.txt`.
- `logs/s3/mutation/`:
  - `native_mutants_s3.py` with its `.txt`;
  - `dll_mutants_s3.py` with `dll_mutants_s3.txt` (round 2) and `dll_mutants_s3_round1.txt`;
  - `py_mutants_s3.py` with `py_mutants_s3.txt` (round 2) and `py_mutants_s3_round1.txt`.

**Elsewhere in retro-agent, none of it committed (this step's rule):**
- `tests/native/fxnvhw_pin.h`
- `tests/native/test_icd_nv10_hw.c`
- `tests/python/test_icd_nv10_source.py`: the S3 part, on S1's tracked file and S2's additions
- `voodoo-cleanroom/tools/nv10s3_probe.c`
- `voodoo-cleanroom/tools/nv10s3_wine.sh`
- `voodoo-cleanroom/tools/nv10s3_check.py`
- `voodoo-cleanroom/tools/nv10s3_eval.c`

## NV10 stage S3 review (2026-12-23)

A review of `b7a040f` and its DLL `aed1d79c` answered "fix", with five findings: one major, one
minor and three nits. Each was checked again, and all five hold. One is a claim the code does not
meet (F1), one is a missing test (F2), and three are wording (F3-F5); F5 also had no end-to-end
case. The fork gained one commit, a comment, and the DLL is now `65630394`.

**Host and Wine only. Nothing here ran on silicon.** No fleet box was contacted, nothing was
pushed, and nothing in retro-agent was committed.

- **Fork:** `7e8a6e2` "NV10 S3 review: the global-palette restore is skipped for A alone
  (comment)", on `b7a040f`. It changes one comment in `fxnvsetup.h`, three lines for three, so no
  `__LINE__` moves. It is the branch head and is not pushed.
- **DLL:** `opengl32_retail_v0.1.107-nv10_65630394.dll`.
  - md5 `6563039410fea0b77eb179e002dc3e67`, 3,035,232 bytes, built from `7e8a6e2`. It is
    untracked; never commit it.
  - It differs from S3's `aed1d79c` in 6 bytes: the PE header's time stamp, its checksum and the
    export directory's time stamp. With those zeroed, both are `fe19dd6ac66f45ba995c35530176e8b6`
    (`logs/s3fix/build.txt`).
- **Unset path.** Proved again on this DLL against 0.1.105's `a73eb2b5`, in both
  `RETROGL_DOT3` modes, with the same "same" lines as S3's run (below).

### The findings

| finding | checked again | fix | test (fails on the old code) |
|---|---|---|---|
| **F1 (major).** In the vertex mode (`RETROGL_DOT3=vertex`, the default, so the mode DOOM 3 runs), P2 under a constant light is not within 4 LSB of GL, as the S3 row (design line 870) and design line 464 say. The test was fitted to the code: a 10 LSB bound, and the region where the ratio clamps measured but never asserted. The Wine probe's light never reached that region. | **Holds.** P2 is section 4.2's model bit for bit, and the model is off GL in two regions. Natively, over 3,000 random lights: where the halved ratio fits, the worst is 7.494 LSB (612,697 samples); where it clamps, 191.000 (64,935); with a flat term under 32, 255.000 (90,368). Under Wine, two light texels that reach the clamp: `cg` (250, 128, 140), flat term 26, worst 203.0 LSB, and `cb` (250, 140, 150), flat term 46, worst 163.0. The draw mode gives 3.49 and 3.41 on the same cubes. It is not a regression: every P2 equals its ARB twin, 0.1.105's DOT3 pass, in both modes. | **The tests and the claims; no code change.** This is the review's option (a). The code is 0.1.105's vertex-mode DOT3 pass, and it stays. The design's wording is the coordinator's to change ([below](#design-amendments-proposed-for-the-coordinator)). Option (b) was not done: draw a P2 whose light is constant over the draw from the draw-mode table. It needs a per-draw test that the light is constant, it makes P2 differ from its ARB twin, and DOOM 3's point lights rarely give a constant light over a draw. It stays open for the coordinator. | `p2_vertex_mode_is_the_first_order_model` now asserts each region. It is section 4.2's model bit for bit everywhere. Where the ratio fits, every sample is within the arithmetic's own bound (3.5 × 2z/256 + 3), and the worst is under 10 **and over 4**, the old claim. Where it clamps, the result is exactly 2z (at most 255), and the worst is over 100, so the old 10 LSB bound fails there. With a flat term under 32 the worst is over 200. Pins: `cg`'s normal facing the light draws 52 where GL gives 237.85, `cb`'s 92 where GL gives 245.78, and `cb`'s flat normal 46 where GL gives 46.06. Under Wine, the probe gains `p2g` and `p2b` with their ARB twins. The checker wants at least 100 LSB there in the vertex mode and at most 4 in the draw mode. It now also evaluates section 4.2 on the recorded state (deviation 8). |
| **F2 (minor).** Design line 734 and risk 9 ask for an S3 Wine test that the TNL-reuse key includes the NV kind. S3 had none and deferred it to S5 without a design change. | **Holds:** no S3 file mentioned reuse. Why the key needs no NV kind for S3's programs, from `tnl/t_reuse.h`: the key holds the position source (a buffer object, its offset, the first vertex and the buffer's data generation) and everything the vertex stage computes from. That is the modelview-projection as bits (`tnlr_key_transform`, lines 269-270, after a `memset`), the modelview when eye coordinates are needed, the enabled clip planes and the FPU's rounding controls, plus the viewport map and the render mode. A hit hands on only the clip coordinates, the projected coordinates and the clip codes. Texgen, the driver's emit of colours and texture coordinates, clipping and rasterisation run on every draw. | **A test now.** Two Wine arms with the reuse on, `s3vr` and `s3dr` (`RETROGL_TNL_REUSE=1 RETROGL_VBO=1`; the vertex and draw modes), and three cases under a moved modelview (O9: P1 and A under a modelview moved by (0.25, 0, 0), then P2 under main's modelview again). A rerun with P4 drawn by its own program is S4's and S5's; the design rows are the coordinator's. | `s3vr` and `s3dr` must equal `s3v` and `s3d` byte for byte: the probe's output (54 CASE lines) and the Glide stream (19,748 lines). The ICD's reuse totals must say 52 draws keyed, 49 reused (12,348 vertices) and 3 transformed (the first draw, O9's moved P1, and O9's P2 back under main's modelview), with none dropped. The extension string must be `s3v`'s plus `GL_ARB_vertex_buffer_object` alone. DLL mutant R3 (the key without the modelview-projection) passes S3's harness and fails this one: it reuses 51, and the streams differ. |
| **F3 (nit).** The palette-owner sequences that the contract names with P4 were tested with A standing in for P4. | **Holds**, and S3 says so: in S3, P4 stays on S1's rule and has no table (`FXNVH_PAL_SPEC` is reserved). | **Reported.** S4 and S5 must rerun O1 and O3 with P4 drawn by its own program, and the S3 row should say "A for P4" (coordinator). | None in S3. The checker's palette-record line still says "A for P4". |
| **F4 (nit).** The brief puts the `fxsetup.c` conflict with `0106-quality` in the switch-reading block. | **Holds.** At `7e8a6e2`, `merge-tree --write-tree HEAD origin/retro3dfx-0106-quality` gives tree `96b8ed94`, exit 1, with two conflicts of one hunk each. In `fxdd.c` it is the build-tag line (lines 1659-1663). In `fxsetup.c` it is the include line (lines 47-51: `#include "fxd3psse.h"` against `#include "fxlodbias.h"`). The same two hunks are there at `b7a040f`, `436316a` and `cff1231`. | **Reported** to the coordinator: whoever merges should expect the include-line conflict. | `logs/s3fix/mergetree.txt`. When a commit is named on the command line, the conflict markers carry its name, so the tree id differs from a run that names `HEAD`. For example, `b7a040f` gives `005ca419` when named and `2c1ddb6b` as `HEAD`. |
| **F5 (nit).** Design section 5.6 and the fork's comment say there is no global-palette restore "for the NV kinds"; the code skips it for A alone. No P3/P5 case had a paletted colour texture. | **Holds.** `fxnvh_owns_unit0` is `st == FXNVH_ST_NV_AMB`. A P3/P5 whose unit-0 texture is paletted keeps 0.1.105's restore (`fxsetup.c`, lines 742-748). | The fork's comment says "A alone" now (`7e8a6e2`). The design's wording is the coordinator's ([below](#design-amendments-proposed-for-the-coordinator)). | Native: `the_palette_owner` gains a paletted P3 after a DOT3 table and after A's (`rec_p3_setup`), with the buggy record of a P3 counted as an owner (no restore). Under S3's test, mutant V1 (P3/P5 said to own unit 0's table) failed only `each_kind_gets_its_state`; now `the_palette_owner` fails too. Wine: O8 is P2, a paletted P3, A, and a paletted P3 again. Each P3 sends the global palette back alone, after a DOT3 table and after A's, and draws within 3 LSB against that palette as the card holds it (6666). DLL mutants R1 (P3/P5 an owner) and R2 (the restore skipped for every NV state, as the design's words say) pass S3's harness and fail this one. |

### What `7e8a6e2` changes

One comment, in `fxnvsetup.h` (`fxnvSetupTexture_NoLock`), three lines for three:

```
-       * moves them into that order). A: the record says "no DOT3 table" for
-       * the setup, so it restores no global palette (design 5.6: none for an
-       * NV kind) - its own table goes next */
+       * moves them into that order). A alone (fxnvh_owns_unit0): the record says
+       * "no DOT3 table" for the setup, so no global palette goes back - its own
+       * table goes next. P3/P5 keep 0.1.105's restore for a paletted texture */
```

`test_s3fix_the_commit_is_one_comment_in_fxnvsetup_h` checks it:
- the commit changes one file, and its parent is `b7a040f`;
- no function and no file-scope line changes, the code is the same once comments are stripped,
  and the line count is kept;
- the new wording is there once and the old wording is gone;
- the comment says what the code does: the hide is on `fxnvh_owns_unit0` alone, which is
  `{ return st == FXNVH_ST_NV_AMB; }`;
- `fxnvhw.h` is unchanged since S3, and the pin is still the fork's file;
- the added lines carry no GPL text.

### What the probe, the checker and the tests gained

- **`tools/nv10s3_probe.c`:**
  - two light cubes, `cg` (250, 128, 140) and `cb` (250, 140, 150);
  - the cases `p2g` and `p2b`, with their ARB twins `p2g_arb` and `p2b_arb`;
  - O8 (`o8_p2`, `o8_p3pal`, `o8_a`, `o8_p3pal2`): a P3 whose unit-0 texture is the probe's
    paletted bump map, after a DOT3 table and after A's;
  - O9 (`o9_p1m`, `o9_am`, `o9_p2`): P1 and A under a modelview moved by (0.25, 0, 0), then P2
    under main's modelview again. A reuses P1's positions across the kind change; P1 and P2 each
    transform afresh.
- **`tools/nv10s3_wine.sh`:** the arms `s3vr` and `s3dr`, which are `s3v` and `s3d` with
  `RETROGL_TNL_REUSE=1 RETROGL_VBO=1`. There are 20 arms in all.
- **`tools/nv10s3_check.py`:**
  - the clamped cubes' check: at least 100 LSB from GL in the vertex mode (`CLAMPLIM`), and at
    most 4 in the draw mode;
  - section 4.2's model on the recorded state. Each constant-light P2 draw must hold the table the
    model gives for its light texel, computed from the probe's palette; in the vertex mode, every
    vertex's alpha must be the flat term (on the normalisation cube, the light's own normalised z:
    220 for `p2n1`, whose texel's z is 225);
  - the restore check: each paletted P3 sends the global palette back, alone, and reads it;
  - the reuse comparison and the reuse totals;
  - O8's P3 evaluated against the palette as the card holds it (6666). The error against the
    palette's own 8 bits is reported (4.96 LSB) and not claimed.
- **`tests/native/test_icd_nv10_hw.c`:** the region asserts and pins of
  `p2_vertex_mode_is_the_first_order_model`, and the paletted-P3 sequences of
  `the_palette_owner` (`rec_p3_setup`). It still has 14 tests.
- **`tests/python/test_icd_nv10_source.py`:** five tests, `test_s3fix_*`:
  - `the_commit_is_one_comment_in_fxnvsetup_h` (above);
  - `the_dll_is_s3s_but_for_the_time_stamps`: the DLL checks S3 had (programs' strings, no SSE2,
    imports and exports equal to 0.1.105's), and every byte that differs from `aed1d79c` is a
    time stamp or the checksum;
  - `the_wine_run_passed_on_this_dll`: the verdict on this DLL, the review's cases and arms by
    name and by bound, and S3's verdict on `aed1d79c` with none of them (the old value);
  - `the_harness_runs_the_reviews_cases`: the cubes, cases, arms and bounds in the three tools;
  - `the_evidence_folder_lists_the_reviews_files`: `MD5SUMS` lists the review's files, and each
    matches.

  Without `7e8a6e2` (or without the tools) they skip, loudly.

### Results

**Native.** Built as `tests/run_all.sh` builds them, each with 0 warnings (`logs/s3fix/tests/`):
`test_icd_nv10_hw.c` 14/14, `test_icd_nv10_state.c` 14/14, `test_icd_nv10_match.c` 17/17 and
`test_nvref.c` 17/17. The P2 lines of `test_icd_nv10_hw`:

```
    P2 draw mode, constant light: worst 3.498 LSB
    P2 vertex mode, constant light: the ratio fits (612697): worst 7.494 LSB; the ratio clamps (64935): 191.000; a flat term under 32 (90368): 255.000
    cg (250, 128, 140), z 26: the normal facing the light 52, GL 237.85
    cb (250, 140, 150), z 46: the normal facing the light 92, GL 245.78
    cb, the flat normal: 46, GL 46.06
```

**Python.** The whole file has 51 tests (S3's 46 and the review's 5), and all 51 pass
(`logs/s3fix/tests/pytest.txt`).

**Wine.** `NV10S3_RUN=201`: 20 arms, every one rc 0, in 134 s; the verdict is **RESULT: PASS**
(`logs/s3fix/wine/results.txt`).

```
NV10S3_RUN=201 bash voodoo-cleanroom/tools/nv10s3_wine.sh <65630394.dll> <outdir> voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll
```

- **The unset path:** every "same" line holds. That is `u1`/`r1`, `u1d`/`r1d`, `u3`/`r3`,
  `u3d`/`r3d`, `f3`, `f3d`, and the d3pal probe's `pu`, `pud`, `pf` and `pfd` against `pr` and
  `prd`. The S3 probe's ARB cases are 12 now (`p2g_arb` and `p2b_arb` were added), and their
  stream (4,180 lines) is byte for byte 0.1.105's.
- **`s3v` and `s3d`:**
  - all 39 draws under combiners hold their kind's program (S3: 30);
  - P2 holds section 4.2's table on 13 of 13 constant-light draws;
  - the palette record holds every sequence, O8's restore among them;
  - the ICD's own counts are 39 draws classified, none to software or unknown, and one converted
    by S1's rule (O7's stencil). Drawn: p1 2, a 12, a unpaletted 2, p3/p5 6, p2 16.
- **`s3vr` and `s3dr`:** byte for byte `s3v` and `s3d`, with 49 of 52 draws reused (12,348
  vertices) and 3 transformed.

| kind | bound | worst, vertex mode (`s3v`) | worst, draw mode (`s3d`) |
|---|---|---|---|
| P1 | exact | 0 | 0 |
| A, paletted | 4 LSB | 2.94 | 2.94 |
| A, `_flat` | exact (under 1 LSB) | 0.95 | 0.95 |
| P3/P5 | 3 LSB | 2.87 | 2.87 |
| P3, unit 0 paletted (O8) | 3 LSB, against the palette as the card holds it | 2.76 | 2.76 |
| P2, light constant over the draw, the ratio fits | 4 LSB (draw); 10, derived (vertex) | 8.84 | 3.49 |
| P2, light constant over the draw, the ratio clamps (`cg`, `cb`) | 4 LSB (draw); at least 100 from GL, section 4.2's 2z (vertex) | 203.0, 163.0 | 3.49, 3.41 |
| P2, any light | its ARB twin | equal on every texel and vertex | equal |

**Build** (`logs/s3fix/build.txt`):
- the script, flags and tag are S3's;
- 543 warnings (87 distinct), the same counted lines as S3's build;
- imports: 195, equal to 0.1.105's (GDI32 17, KERNEL32 43, msvcrt 52, USER32 16, glide3x 67);
- exports: 966, equal to 0.1.105's. The review counted 968, but the export directory's own count
  is `0x3c6` (966) in both DLLs, and so is its address table;
- SSE2: none in any of the 6,052 functions (411,649 instructions);
- the fork's 160 tracked build outputs were restored and 6 untracked objects removed, so the tree
  is clean; `.buildnum` is back at 106.

### Mutation

- **Native** (`logs/s3fix/mutation/native_mutants_s3fix.py` and `.txt`): 8 mutants of the
  headers the test compiles, all killed in the tests they were aimed at:
  - V1 and V2 (F5): P3/P5 said to own unit 0's table; A's unpaletted state taken for the owner
    in A's place;
  - V3-V6 (F1): the shift 2; the ratio not clamped (it wraps); the flat term floored at 16; the
    ratio clamped at 1.5;
  - G1 and G2: the GL reference broken.

  The 4 controls survive: no edit, a comment, an equivalent rewrite, and the ratio clamped at 252
  (the same 6-bit entry as 255). The same mutants against S3's version of the test
  (`native_mutants_s3fix_s3test.txt`, the test kept as `test_icd_nv10_hw_s3.c`) show what the
  review adds: V1 fails `each_kind_gets_its_state` alone there. V3-V6 fail both versions, because
  both compare the code with section 4.2's model bit for bit; what F1 changes in the native test
  is what it claims about GL, region by region.
- **DLL** (`logs/s3fix/mutation/dll_mutants_s3fix.py` and `.txt`). Each mutant is the fork at
  `7e8a6e2` with one regression, built as the shipping DLL in a tree of its own. Each is run
  through the whole matrix twice: the review's harness (20 arms) and S3's (18 arms, its tools kept
  in `mutation/s3harness/`).
  - **R1** (F5): `fxnvh_owns_unit0` true for P3/P5 too;
  - **R2** (F5): the global-palette restore skipped for every NV state;
  - **R3** (F2): the reuse key without the modelview-projection.

  The review's harness kills all three; S3's passes all three. D0, the control, passes both, and
  equals the shipped DLL once the time stamps and the checksum are zeroed. 211 s.
- **Checker** (`logs/s3fix/mutation/check_mutants_s3fix.py` and `.txt`), on the official run's
  output. K1-K8 are copies of `nv10s3_check.py` with one expectation changed: the clamp bound,
  section 4.2's model (floor 16, clamp 1.5), the iterated alpha, the reuse token and totals, the
  restore, and O9's downloads. K9-K11 are copies of the run's output with one fact changed: a line
  of the reuse arm's stream, the reuse totals, and O8's palette download. All 11 fail, each with a
  FAIL line that names what was changed. K0 (nothing changed) passes. A first run of the script
  ran the checker in the run's folder itself and overwrote its `results.txt`; the folder was
  restored from this folder's copy, and the script now copies the folder for every mutant.
- **Python** (`logs/s3fix/mutation/py_mutants_s3fix.py` and `.txt`): 37 mutants, all killed, and
  each of the 5 tests is killed by at least one.
  - W1-W10: the commit, the comment and the pin;
  - H1, H2: the tests' own helpers;
  - B1-B3: the DLL;
  - V1-V12: the Wine verdict;
  - T1-T6: the harness;
  - M1-M4: `MD5SUMS`.

  The controls pass: B0 (the DLL with only its time stamp changed, against the DLL test) and M0
  (a folder whose `MD5SUMS` lists every file).

### Design amendments proposed (for the coordinator)

This step does not edit the design. Proposed wording:

- **Section 3.2, P2's exactness cell (line 269).** Add: "In the vertex mode (`RETROGL_DOT3=vertex`,
  the default), a light that is constant over the draw gives section 4.2's model bit for bit. That
  is under 10 LSB of GL where the halved ratio fits (7.5 measured), and 2z where it clamps: a
  normal lit more than twice as strongly as the flat normal, or a flat term under 32, up to 191
  and 255 LSB. The draw mode is within 4 LSB."
- **Section 4.2 (line 464).** Replace "The result is exact where L is constant over the draw, or
  where the normal is flat" with: "Where L is constant over the draw, the result is this model's.
  In the draw mode that is within 4 LSB of GL. In the vertex mode it is under 10 LSB where the
  halved ratio fits, and it is clamped at the ratio 2 (2z) beyond that and floored at a flat term
  of 32, so a strongly lit normal or a grazing light reads up to 191 and 255 LSB low. 0.1.105's
  vertex DOT3 pass is the same."
- **Section 7, the S3 row (line 870).** Replace "P2 within 4 LSB where L is constant over the draw,
  and equal to §4.2's first-order model elsewhere" with: "P2 equal to its ARB twin in both modes;
  where L is constant over the draw, within 4 LSB in the draw mode, and in the vertex mode equal to
  §4.2's model (under 10 LSB of GL where the ratio fits, 2z where it clamps; both asserted)". In
  the same row, say "A for P4 until S4/S5" for the palette-owner sequences (F3), and replace "no
  global-palette restore for an NV kind" with "no global-palette restore for A; a paletted P3/P5
  keeps it" (F5).
- **Section 5.6 (lines 764-765, F5).** Replace "The global-palette restore is skipped for the NV
  kinds: their unit-0 texture is sourced with an NV table, never with the global palette" with:
  "The global-palette restore is skipped for A alone (`fxnvh_owns_unit0`): its unit-0 texture is
  sourced with an NV table. A paletted P3/P5 colour texture is sourced with the global palette and
  keeps 0.1.105's restore."
- **Section 5.6, the TNL-reuse row (line 734), and risk 9 (line 937), F2.** Replace "its key must
  include the NV kind, because P4 rewrites TMU1's coordinates. Test in S3" and "The key includes
  the NV kind; S3 Wine test" with: "A hit hands on only the vertex stage's outputs (clip
  coordinates, projected coordinates and clip codes). Texgen and the driver's emit of colours and
  texture coordinates run on every draw, so no program needs an NV kind in the key while its
  coordinates are made after the vertex stage (S3 review: arms `s3vr`/`s3dr`, byte-equal streams,
  49 of 52 draws reused). S4/S5 rerun the arms with P4 drawn by its own program."
- **The coordination brief (F4).** The `fxsetup.c` conflict with `0106-quality` is the include
  line, not the switch-reading block.
- **Option (b) of F1 is still open.** It would draw a coherent-light P2 from the draw-mode table
  under combiners. The ARB arm would stay 0.1.105's, but P2 would no longer equal its ARB twin.

### Unproven (after the review)

- **Silicon**, **the picture**, **speed** and **DOOM 3 itself**, as for S3.
- **P4:** the palette-owner sequences with a real G table (F3), and the reuse arms with P4's own
  coordinates. Both are S4's and S5's.
- **The reuse arms run on the probe's own buffer objects.** DOOM 3 gets buffer objects only with
  `RETROGL_VBO` set, and it never ran with the reuse on.
- **The vertex mode's accuracy on real lights.** The clamp region was reached with chosen light
  texels; how often DOOM 3's grazing lights reach it was not measured.

### Files (S3 review)

**This folder:**
- `opengl32_retail_v0.1.107-nv10_65630394.dll`: the review's candidate, built from `7e8a6e2`. It
  is untracked; never commit it.
- `logs/s3fix/build.txt`: the commit and its diff, the build, the warnings, the DLL's checks, and
  the byte comparison with `aed1d79c`.
- `logs/s3fix/mergetree.txt`: the merge check at `7e8a6e2` with its two hunks, and the same at
  `b7a040f`, `436316a` and `cff1231`.
- `logs/s3fix/tests/`: `test_icd_nv10_hw.txt`, `test_icd_nv10_state.txt`,
  `test_icd_nv10_match.txt`, `test_nvref.txt` and `pytest.txt`, each with its command.
- `logs/s3fix/wine/`: the Wine run on `65630394` (`NV10S3_RUN=201`), laid out as S3's
  `logs/s3/wine/`: `results.txt`, `run.log`, `harness.txt`, every arm's `.out` and `.icdlog`
  (`d3pal/` for the d3pal arms), `eval_in.txt`, `eval_out.txt`, `dumps.md5`, `binaries.md5`,
  `icd.md5`, `ref.md5` and `glide3rec_ids.txt`.
- `logs/s3fix/mutation/`:
  - `native_mutants_s3fix.py` with `native_mutants_s3fix.txt`, and `native_mutants_s3fix_s3test.txt`
    against S3's test, kept as `test_icd_nv10_hw_s3.c`;
  - `dll_mutants_s3fix.py` with its `.txt`, and S3's harness in `s3harness/`
    (`nv10s3_probe.c`, `nv10s3_check.py`, `nv10s3_wine.sh`);
  - `check_mutants_s3fix.py` with its `.txt`;
  - `py_mutants_s3fix.py` with its `.txt`.

**Elsewhere in retro-agent, none of it committed (this step's rule):** the same seven files as S3's
list, changed by the review:
- `tests/native/test_icd_nv10_hw.c`: the P2 regions and the paletted-P3 sequences
  (`tests/native/fxnvhw_pin.h` is unchanged)
- `tests/python/test_icd_nv10_source.py`: the review's part, at the end
- `voodoo-cleanroom/tools/nv10s3_probe.c`, `nv10s3_wine.sh` and `nv10s3_check.py`
  (`nv10s3_eval.c` is unchanged)

### Proposed rows for `tests/README.md` (after the review)

This step does not edit that file; these rows replace S3's.

Native list (after `test_icd_nv10_state.c` and S2's `test_icd_nv10_match.c`):

```
    test_icd_nv10_hw.c     MesaFX ICD 0.1.107-nv10 candidate, NV10 stage S3 and its review: the
                          hardware programs (fxnvhw.h or fxnvhw_pin.h) through the r04 section 4.1
                          integer model against S0b's nvref.h - P1 exact, A within 4 LSB (_flat
                          faithful), P3/P5 within 3, P2 within 4 in the draw mode; in the vertex
                          mode (the default) P2 is section 4.2's model bit for bit: under 10 LSB of
                          GL where the ratio fits, 2z where it clamps (each region asserted, and
                          the old 4 LSB claim false); A's table and constant; each design mutation
                          fails; the palette owner's sequences (A alone skips the global-palette
                          restore, a paletted P3 gets it) and their buggy records
```

Fix-to-test table:

```
| **voodoo-cleanroom ICD 0.1.107-nv10 candidate, NV10 stage S3 and its review: P1, A and P3/P5 drawn by Glide programs of their own, P2 as 0.1.105's DOT3 pass with a white primary, one owner for the texture palette (fork `retro3dfx-0107-nv10` `b7a040f` and the review's `7e8a6e2`, a comment, on S2's `436316a`; DLL `65630394`, S3's `aed1d79c` but for its time stamps; 2026-12-23; host and Wine only, NOT RUN ON SILICON; `vcr-kmd/evidence/perf_1222/icdnv10s2/README.md`, sections S3 and S3 review)** (clean-room lane). With RETROGL_NV10 unset the extension string, the ARB path's Glide recording and the log equal 0.1.105's. The review found that P2 in the default vertex mode is section 4.2's model and not within 4 LSB of GL: up to 7.5 LSB where the ratio fits, and 2z where it clamps (up to 191 LSB, and 255 where the flat term is under 32). That is 0.1.105's DOT3 pass, equal to its ARB twin, so the code stays and both regions are asserted. The review also added the TNL-reuse arms (a byte-equal Glide stream, 49 of 52 draws reused) and a paletted P3 that gets the global palette back while A alone does not (the fork's comment corrected) | ICD (`drivers/glide/fxnvhw.h`, `fxnvsetup.h`, `fxnvdraw.c`, `fxdd.c`, `fxsetup.c`, `fxsetup.h`, `fxvb.c`, `fxtris.c`, `fxdrv.h`, `fxapi.c`; `tnl/t_reuse.h` read, not changed) | `native/test_icd_nv10_hw.c` (14, `fxnvhw_pin.h` = the branch's fxnvhw.h byte for byte; S3's 35/35 mutants and the review's 8/8, controls survive) + `python/test_icd_nv10_source.py` (S3's part 16 tests, 54/54 mutants; the review's 5 tests, 37/37; they skip loudly without the commits) + `voodoo-cleanroom/tools/nv10s3_wine.sh` + `tools/nv10s3_probe.c` + `tools/nv10s3_check.py` + `tools/nv10s3_eval.c` (20 arms with 0.1.105's DLL; DLL mutants 30/30 for S3 and 3/3 for the review, all 3 passed by S3's harness; checker mutants 11/11) |
```

## NV10 stage 2: the integration (2026-12-23)

This section is the stage-2 record. It closes S2, S0e and S3, with their reviews, against the
final fork head and the final DLL. Clean-room lane. **Host, Wine and Docker only. Nothing here ran
on silicon.** No fleet box was contacted, nothing was pushed, and nothing in retro-agent was
committed. Its logs are in `logs/integ/`, and `MD5SUMS` lists them.

- **The final fork head is `7e8a6e2`** on `retro3dfx-0107-nv10`. It is not pushed, and its tree is
  clean. It is five commits after S1's `cff1231`: 12 files, +3513 −48.

  | commit | what |
  |---|---|
  | `c0b482e` | S2: the matcher, `fxnvmatch.h` (pure C, host-pinned) |
  | `883994f` | S2: every draw under combiners classified and counted; `RETROGL_NV10_TRACE` |
  | `436316a` | S2 review: `K` is every `glClear`, not a frame mark; S1's counters printed again |
  | `b7a040f` | S3: P1, A and P3/P5 drawn with programs of their own, P2 as the DOT3 pass with a white primary, the palette owner |
  | `7e8a6e2` | S3 review: the global-palette restore is skipped for A alone (a comment) |

- **The integration changed no fork code**, so there is no new build. No bug against S2's or S3's
  code was still open at `7e8a6e2` ([below](#bugs-reported-against-s2-and-s3-checked-again-at-7e8a6e2)).
  What the integration changed is on the test side: S0e's checker, its reducer and its tests,
  which could not read S3's trace.
- **The final DLL is `opengl32_retail_v0.1.107-nv10_65630394.dll`**, the S3 review's: md5
  `6563039410fea0b77eb179e002dc3e67`, 3,035,232 bytes, built from `7e8a6e2`. Its build record is
  `logs/s3fix/build.txt`:
  - imports: 195, equal to 0.1.105's (GDI32 17, KERNEL32 43, msvcrt 52, USER32 16, glide3x 67);
  - exports: 966;
  - no SSE2.

  It is untracked; never commit it.
- **DOOM 3 ran on this DLL**, under Wine (runs 71 and 72). That closes S3's unproven item
  "DOOM 3 itself" off the card, not on it.
- **Unset path, proved again on this DLL** under Wine against 0.1.105's `a73eb2b5`. Every "same"
  line of the three Wine harnesses holds:
  - the extension string is byte-identical (1432 bytes);
  - the ARB path's Glide recording is hash-identical (S1's probe, the S3 probe's ARB cases and the
    d3pal probe, in both `RETROGL_DOT3` modes);
  - `C:\retrogl.log` is the same once the nv10 lines, the `RETROGL_NV10` caps markers, pids and
    handles are taken out.

### What each track built

| track | in the fork | outside it (retro-agent, untracked or uncommitted) | record |
|---|---|---|---|
| **S2** and its review | The matcher of design section 5.4 (`fxnvmatch.h`). Every draw under combiners is classified (kind, reason, soft), traced (`RETROGL_NV10_TRACE`, format v1) and counted on the `nv10 totals` line. Draws are still drawn by S1's rule. | `tests/native/test_icd_nv10_match.c` and `fxnvmatch_pin.h`; `tools/nv10s2_wine.sh`, `nv10s2_probe.c` and `nv10s2_check.py`; the S2 part of `tests/python/test_icd_nv10_source.py` | this README, from the top |
| **S0e** and its review | none | `tools/nv10s0e_d3wine.sh` (DOOM 3 1.3 under Wine 8 in Docker, on our ICD over the recording fake Glide), `tools/nv10_trace_check.py` (the S0e row as 12 checks), `tools/nv10_trace_reduce.py`, `tools/fixtures/nv10_live_demo1.trace`, `tests/python/test_nv10_trace.py` | `logs/s0e/README.md` |
| **S3** and its review | Glide programs for P1, A (paletted, `_flat` and the other unpaletted maps) and P3/P5. P2 is drawn as 0.1.105's DOT3 pass with a white primary. One owner for the texture palette (`fxnvhw.h`, `fxnvsetup.h`). | `tests/native/test_icd_nv10_hw.c` and `fxnvhw_pin.h`; `tools/nv10s3_wine.sh`, `nv10s3_probe.c`, `nv10s3_check.py` and `nv10s3_eval.c`; the S3 part of `test_icd_nv10_source.py` | the sections [NV10 stage S3](#nv10-stage-s3-2026-12-23-the-programs-and-the-palette-owner) and [S3 review](#nv10-stage-s3-review-2026-12-23) |
| **The integration** | none | S0e's checker, reducer and tests taught S3's acts; a second live fixture, `tools/fixtures/nv10_live_demo1_s3.trace`, from the final DLL; three tests at the end of `test_icd_nv10_source.py` | this section |

### Bugs reported against S2 and S3, checked again at `7e8a6e2`

Every finding any track raised against S2's or S3's code was checked again on the final head and
the final DLL:

| reported by | finding | at `7e8a6e2` |
|---|---|---|
| the S2 review | F1: six mutants of the key and liveness code survived; F2: `K` documented as the frame mark; F3: S1's counters printed by nothing | fixed in `436316a`. Its tests pass on the final head (`test_s2r_*`, and the matcher's 17/17). The totals line of run 71 ends with S1's counters. |
| the S3 review | F1: P2 in the vertex mode is not within 4 LSB where the ratio clamps; F2: no TNL-reuse test; F3: P4's palette sequences tested with A; F4: the `fxsetup.c` conflict is the include line; F5: the restore is skipped for A alone | F5 fixed in `7e8a6e2` (a comment). F1 and F2 answered with tests (the code stays 0.1.105's DOT3 pass); F3 and F4 reported. S3's Wine harness passes on the final DLL with the review's arms and bounds. F1's option (b) and F3 are still open (coordinator, S4/S5). |
| S0e and its review | No bug in S2's ICD code. S0e's review's findings were in its own tools, tests and record (F1-F6, all fixed there). The deviations it measured are in the design, not the ICD (below). | nothing to fix in the fork |
| **the integration** | S0e's checker failed every draw S3 gives a program: run 71 on the final DLL failed `kinds` 257,665 times ("act=p1 under combiners"), once for each P1, P2 and P3/P5 draw in the trace | fixed in the checker, not in the fork. It is S0e's tool, written against S2's two acts. [Below](#s0es-tools-taught-s3s-acts). |

Two bugs S2 found in other code still hold. Neither is S2's or S3's:
- `tools/glide3rec_gen.py`'s generated `grGet` writes only `params[0]`, so `GR_VIEWPORT` leaves
  three ints of stack garbage. The S2 and S3 Wine harnesses patch their own copies.
- `fxIsTexSupported` (`fxddtex.c`, line 940) refuses any image with a border, which leaves a
  bordered `glTexImage2D` with no texture format.

### S0e's tools taught S3's acts

S0e wrote its checker against S2's DLL, where a draw under combiners is drawn with source alpha 0
(`act=zero`, state 5) or dropped (`act=drop`, state 2). S3 writes a program's act on each `D`
line: `p1` (state 6), `p2` (1), `p2v` (3), `a` (7), `av` (8) or `p35` (9). The checker as S0e left
it (md5 `6511edc5...`) failed every one of them. On run 71 that was 257,665 failures, all of them
P1, P2 and P3/P5 draws (`logs/integ/check_run71_asis.txt`, `.json`). Every other check passed.

What changed (`logs/integ/s0e_tools.diff`; the checker is now md5 `755a4030...`):
- **`kinds`:** a program's act passes only on its own kind: `p1` on falloff, `p2` and `p2v` on
  bump_l, `a` and `av` on amb, `p35` on color. Each act must be in its own state (`fxdrv.h`: zero 5,
  drop 2, `p1` 6, `a` 7, `av` 8, `p35` 9, `p2` 1, `p2v` 3). `rm` (feedback or select) passes in any
  state. S1's other acts are judged as before. The report gains an "acts by kind" line.
- **`totals`:** the totals line names its stage, and the checker knows S2's and S3's acts.
  - An S2 line beside a program act in the trace fails, and so does a stage it does not know.
  - An S3 line needs the `nv10 programs` line after it. Each program's count there is compared
    with the trace's draws of that act: equal in a complete trace, at most in a capped one.
  - The line must add up:
    - the kinds plus unclassified equal the draws;
    - the variants equal color;
    - the reasons plus unclassified equal the draws;
    - S1's acts plus unclassified plus the programs equal the draws.
- **`last_totals()`:** one reader of the run's log for the checker and the reducer. It returns
  the last `nv10 totals` line and the first `nv10 programs` line after that one.
- **The reducer** writes the programs line into the fixture as a comment beside the totals line.
  `--allow-missing` names the features a capped trace ends before; the fixture lists them on a line
  of their own, and an unknown name is refused.
- **`tests/python/test_nv10_trace.py`:** 237 tests, all passing. S0e's review left 209. Its
  helpers now write each act's own state and an S2 stage. The file's docstring says what the 28
  new tests pin.

**The S3 live fixture.** `tools/fixtures/nv10_live_demo1_s3.trace` (317,527 bytes, md5
`58c266cfd231fc47b8daef1040ddfc6d`) is a cut of run 71's trace (`logs/integ/reduce_run71.txt`):
- 6 windows, 278 `D` lines, 82 of them under combiners;
- acts by kind: falloff `p1` x19, bump_l `p2` x13 and `p2v` x6, color `p35` x31, spec `zero` x13;
- run 71's totals and programs lines, as comments;
- the checker passes it on all 12 checks.

It covers 15 of the reducer's 17 features, because the 1000 MB trace ends at view 131. The two it
names are `shadow_between` and `split`, which the S2 fixture (from S0e's 4000 MB run 3) still
covers. It holds no game data and no key. The tests check the same for both fixtures.

**Mutation** (`logs/integ/mutation/trace_check_mutants.py` and `.txt`). It ran in a scratch copy
of the tools, tests and fixtures; the worktree was never mutated. 26 mutants, **26 killed**:
- K1-K7: the kind and state rules;
- T1-T13: the stage gate, the programs line and its reader, the comparisons and the four sums;
- P1: the programs line's fields swapped;
- O1: the report's line;
- R1-R4: the reducer.

The unmutated copy passes 235 and skips 2. The 2 read `logs/s0e/`, which the copy does not hold.

### What S0e established about DOOM 3 under Wine

From `logs/s0e/README.md` (runs 1-5, S2's DLL `16d935a0`), and rechecked here on the final DLL:
- **It runs.** DOOM 3 1.3's `timedemo demo1` runs under Wine 8, in a container with no network,
  on our ICD over the recording fake Glide, with `RETROGL_NV10=flat` and `+set r_renderer nv10`.
  With `wait 2300` the whole demo runs, 2148 frames (S0e's run 3, runs 71 and 72). The fps under
  Wine (13.0, 17.3 and 21.0) says nothing about the card.
- **The quit.** DOOM 3 1.3 under Wine often hangs in its quit: S0e's runs 1, 2, 4 and 5, among
  them the control arm (run 2, Wine's own opengl32), so the hang is not the ICD's. The totals line
  is written when a context is destroyed, and the runs reach it with `vid_restart`. S0e's run 3
  and runs 71 and 72 then quit cleanly (rc 0).
- **The programs equal S0a's retail fixture.** Drawn are P1, P2, P3/P5 (B ignored) and P4. A, and
  P3/P5's modulate and inverse variants, are never drawn in demo1.
- **The GL state equals design section 2**, with measured deviations:
  - the translucent list's depth function is `LEQUAL`, not `LESS`;
  - P4's unit-1 array is 16 bytes a vertex, under a GL stride of 0 or 16;
  - the blend per pass (P1: blend on, `ONE, ZERO`, where the design says blend off: the same
    result);
  - unit 0's `st` array is a 60-byte vertex or a packed 8-byte array (44 % of P2 draws);
  - the alpha test is off;
  - 70 draws of more than 3000 indices are split in two by Mesa.

  No blend light and no fog light were traced.
- **The primary colour at every traced P2 is `0,0,0,1`**, the depth fill's black (run 3: 260,975
  of 260,975; run 71: 65,229 of 65,229).
- **A pending GL error** comes in 8 of run 3's views, most likely DOOM 3's own `glScissor` with a
  negative size. It costs those views their `err=` judgement and nothing else.

### The classifier's kinds and counts, live

The whole run, from the last `nv10 totals` and `nv10 programs` lines of each run's `retrogl.log`.
Each log holds 9 totals lines: 5 from the contexts DOOM 3 opens and closes at start (0 draws),
then 4 equal ones from `vid_restart` on. Every draw under combiners had `why=s2`. In every run,
unknown, unclassified, soft and to-software were 0:

| kind (pass) | S0e run 3, S2's DLL: draws, act | run 71, the final DLL: draws | run 71: drawn as |
|---|---|---|---|
| falloff (P1) | 912,669, zero | 912,387 | `p1` 912,387 |
| bump_l (P2) | 912,669, zero | 912,387 | `p2` 804,986 + `p2v` 107,401 |
| spec (P4) | 800,017, zero | 799,739 | zero 799,739 (S1's rule: P4 is S4's) |
| amb (A) | 0 | 0 | `a` 0, `av` 0 |
| color (P3/P5) | 1,706,792 (all `ignore`), drop | 1,706,233 (all `ignore`) | `p35` 1,706,233 |
| **all** | **4,332,147** | **4,330,746** | 81.5 % by S3's programs |

- **Run 71's classifier:** 4,326,664 lookups and 4 misses.
- **Run 71's programs line:**
  - texture setups: `p1` 912,327, `p3/p5` 1,702,331, `p2` 804,926;
  - A's table: sent 0, kept 0;
  - DOT3 setups that found an NV table: 0;
  - P2 draws whose primary colour is not white: 898,363. P2 reads no primary colour, so these are
    counted, not drawn differently.
- **Per draw, in the traced part** (run 71: 131 views, 319,971 draws under combiners;
  `logs/integ/run71_check.txt`):
  - falloff `p1` x65,229;
  - bump_l `p2` x62,712 and `p2v` x2,517;
  - color `p35` x127,207;
  - spec `zero` x62,306.

  The programs drawn were P1, P2, P3/P5 (ignore) and P4. Never drawn: A, P3/P5 modulate and
  P3/P5 inverse.
- **The whole-run counts vary from run to run, with the same DLL.** Run 72 repeats run 71: the
  same DLL, the same cfg and a 1 MB trace. It counted 4,331,768 draws, 1,022 more than run 71.
  So the 1,401 between S0e's run 3 and run 71 is no finding about S3. The lines count everything
  the process drew under combiners up to `vid_restart`, not only the demo's 2148 frames. Why the
  count varies was not established.

**Run 71** (`logs/integ/run71_*`):
- the final DLL, read back from the tree;
- container `nv10s2-s0e-71`, `wait 2300;vid_restart;wait 120;quit`;
- a 1000 MB trace: 1,052,803,346 bytes, md5 `8b8945a9...`, 4,227,231 lines, capped at view 131 of
  the demo's frames.

The trace was not kept. Its digest is `run71_trace_digest.txt`, and the 1000 MB cap (S0e's run 3
had 4000) keeps it inside this host's `/tmp` quota.

```
voodoo-cleanroom/tools/nv10s0e_d3wine.sh copy <workdir>
NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' voodoo-cleanroom/tools/nv10s0e_d3wine.sh \
  <65630394.dll> <workdir>/d3 <workdir> 71 2300 1000
python3 -I voodoo-cleanroom/tools/nv10_trace_check.py <workdir>/run71/nv10.trace \
  --totals <workdir>/run71/retrogl.log --json logs/integ/run71_check.json
```

The checker gives **RESULT: PASS on all 12 checks**: format, errors, programs, replay, kinds,
state, lists, p2colour, blendlight, foglight, lightlike and totals. The totals line's stage is S3,
and its programs line is parsed and equals the trace's acts within the cap.
- Records: C 3,193,811, D 375,065, K 2,041, N 319,971, S 336,326, X 15, T 1.
- 1,774 stencil-only clears.
- 205,860 calls made with an earlier error pending, the first at seq 2,426,093.

Run 72 (`run72_*`, the same with `72 2300 1`) passes too.

### Every test, against the final head and DLL

| test | result | log |
|---|---|---|
| `tests/native/test_nvref.c` | 17/17, 0 warnings | `logs/integ/tests/test_nvref.txt` |
| `tests/native/test_icd_nv10_state.c` | 14/14, 0 warnings | `test_icd_nv10_state.txt` |
| `tests/native/test_icd_nv10_match.c` | 17/17, 0 warnings | `test_icd_nv10_match.txt` |
| `tests/native/test_icd_nv10_hw.c` | 14/14, 0 warnings | `test_icd_nv10_hw.txt` |
| `tests/python/test_icd_nv10_source.py` | 54 passed: S1 14, S2 10, S2 review 6, S3 16, S3 review 5, the integration 3 | `pytest.txt` |
| `tests/python/test_nv10_trace.py` | 237 passed | `pytest.txt` |
| `tests/python/test_nvxref.py`, `test_nvspec_model.py` | 10 and 8 passed | `pytest.txt` |
| `tools/nv10s3_wine.sh` (`NV10S3_RUN=7301`) | **RESULT: PASS**, 20 arms, 152 s | `logs/integ/wine_s3_harness.txt` |
| `tools/nv10s2_wine.sh` (`NV10S2_RUN=7201`, with S1's `3451e92b`) | RESULT: FAIL, by design: 928 FAIL lines, every one explained, 126 s | `wine_s2_harness.txt` |
| `tools/nv10_wine.sh` (S1's) | RESULT: FAIL, by design: 78 FAIL lines, every one explained, 123 s | `wine_s1_harness.txt` |
| S0e's live check, run 71 on the final DLL | **RESULT: PASS**, 12 checks | `run71_check.txt` |
| the same, run 72 | RESULT: PASS | `run72_check.txt` |

Each native test is built as `tests/run_all.sh` builds it:
`gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs <test>.c -lm`, into scratch.
`tests/run_all.sh` was not run as a whole, by this step's rule.

**S1's and S2's Wine checkers fail on S3's DLL by design.** They expect S1's rule (a colour draw
dropped, any other drawn with source alpha 0), and S1's or S2's totals and log lines. S3 draws
programs. `logs/integ/tools/wine_fail_classes.py` puts every FAIL line in a class whose cause is
that. The result is `wine_fail_classes.txt`: **0 unexplained of 1,006**. The S2 harness's lines:

| lines | class |
|---|---|
| 462 | a colour draw S2 dropped was drawn (`p35`) |
| 334 | a draw S2 drew with source alpha 0 was drawn by a program |
| 49, 35 | S1's checker: an RGB-writing draw drawn; a draw that is not S1's zero setup |
| 26 | a `D` line's act and state are a program's |
| 11 | the log line is S3's |
| 3 | the totals line names S3 |
| 2 | A ambient differs between S1's DLL and S3's (`av`), and only that step |
| 2 | the act values S2's checker does not name |
| 2 | S2's trace walk stops after 25 problems and reports the rest of the trace |
| 1 | the `ft` arm's classification: kind, variant, why, raw bits and soft are S2's; only the act differs |
| 1 | the `DRAW` lines of `s2s1` and `s2` differ |

S1's harness: 42 RGB-writing draws drawn, 30 draws that are not the zero setup, and 6 lines where
S1's checker wants S1's totals line and finds S3's.

The probe's `s2t` trace, compared line by line with S2's own (`logs/wine/s2t.trace` against
`logs/integ/wine_s2/s2t.trace`): 823 lines each. 797 are equal, and 25 differ only in `act=` and
`d3=`. The other one is `D 577`, the probe's step "S2 colour, front and back". Under S2 it was
`why=s2 raw=0x0 soft=0`, dropped by S1's colour-mask rule before the frame-buffer tests. Under S3 the
colour program reaches the draw-buffer test (`FX_FALLBACK_DRAW_BUFFER`, `0x2`), and `fxtris.c`
converts it and drops it: `why=soft raw=0x2 soft=1`, still `act=drop`. That is section 5.5's
defined fallback. DOOM 3 never reached it: run 71's totals line counts no draw under combiners
with a fallback bit (`soft 0`).

### The merge with `retro3dfx-0106-quality`

`git -C voodoo-cleanroom/build/cand-nv10/build/retro3dfx-gl merge-tree --write-tree HEAD
origin/retro3dfx-0106-quality` (`logs/integ/mergetree.txt`):
- `HEAD` is `7e8a6e2`, `origin/retro3dfx-0106-quality` is `455aae9b`, and the merge base is
  `372aa8af`;
- tree `96b8ed94`, exit 1;
- exactly two conflicts, one hunk each:
  - `fxdd.c`, lines 1659-1663: the build tag, `"[voodoo-cleanroom 0.1.107-nv10]"` against
    `"[voodoo-cleanroom 0.1.106-quality]"`;
  - `fxsetup.c`, lines 47-51: the include line, `#include "fxd3psse.h"` against
    `#include "fxlodbias.h"`. Both includes are needed: keep both.
- `fxdrv.h` and `fxsetup.h` merge cleanly.

This is the contract's expectation: conflicts only in `fxdd.c` (the tag) and `fxsetup.c`.

### Mutation, every stage

| what | mutants | log |
|---|---|---|
| S2 native (the matcher) | M 36/36, R 17/17, K 24/24 killed; 3 controls and 3 documented equivalents survive | `logs/mutation/native_mutants_round2.txt` |
| S2 DLL | 21/21 | `logs/mutation/dll_mutants_round2.txt` |
| S2 Python | 54/54 | `logs/mutation/py_mutants_round2.txt` |
| S0e (checker, reducer, harness, tests, README) | 173/173 real mutants; 2 controls survive | `logs/s0e/mutation.log` |
| S3 native | 35/35; 3 controls survive | `logs/s3/mutation/native_mutants_s3.txt` |
| S3 DLL | 30/30 (round 1: 28/30) | `logs/s3/mutation/dll_mutants_s3.txt` |
| S3 Python | 54/54 | `logs/s3/mutation/py_mutants_s3.txt` |
| S3 review | native 8/8 (4 controls survive); DLL 3/3 by the review's harness (S3's own harness passed all three); checker 11/11; Python 37/37 | `logs/s3fix/mutation/` |
| the integration: S0e's tools taught S3 | 26/26 | `logs/integ/mutation/trace_check_mutants.txt` |
| the integration: the three source tests | 25/25; the real folder and a control copy pass unmutated | `logs/integ/mutation/source_integ_mutants.txt` |

### Deviations from the design, stage 2

The stage's deviations, each with its track's own record:
- **S2** ([Deviations](#deviations-from-the-design)):
  - the matcher has a header of its own;
  - the per-kind states are S3's;
  - the texture rules run for NV draws, with seven exemptions;
  - a draw can be classified in two places;
  - the counts are per pipeline run;
  - the trace runs only with a mode;
  - display lists are traced as they run.
- **S0e** (`logs/s0e/README.md`, measured): the translucent list's `LEQUAL`; P4's 16-byte unit-1
  array under a GL stride of 0 or 16; the blend per pass; the split `st` arrays; the alpha test
  off; the split draws; the settings and the cap.
- **S3** ([Deviations](#deviations-from-the-design-1)), 1-11, with the review's corrections:
  - P2 in the vertex mode is section 4.2's model (under 10 LSB where the ratio fits, 2z where it
    clamps), not within 4 LSB;
  - the TMU swap;
  - A's constant alpha;
  - the TNL-reuse test came in the review, without P4.
- **The integration:**
  - **S0e's tools were changed by this step, not by S0e.** S0e's record (`logs/s0e/`) is
    untouched and describes the tools as S0e left them; `logs/integ/s0e_tools.diff` is the
    change.
  - **The live re-run's trace is capped at 1000 MB**, against S0e's 4000. It covers 131 views,
    where S0e's run 3 covered 681.
  - **The S3 fixture adds to the S2 fixture and does not replace it**, because it lacks two
    features.

### Unproven

- **Silicon.** Nothing ran on the Voodoo 5 6000. Not the programs, not TMU1's constant in the C
  slot, not the broadcast palette, and no palette order under per-draw downloads.
- **The picture.** No frame was rendered or looked at. The integer model and the recorded Glide
  state stand in for it.
- **Speed.** Nothing was timed. The Wine fps is a recording fake Glide's.
- **Specular.** P4 is still on S1's rule, drawn with source alpha 0 (799,739 draws in run 71), so a
  stage-2 DLL draws DOOM 3 without specular highlights. P4 is S4's and S5's.
- **Live coverage:**
  - A, P3/P5's modulate and inverse, blend lights and fog lights never ran live (demo1 has none);
  - the frames after run 71's cap (view 131) are covered by the totals line alone;
  - S0e's run 3 (681 views) covered S2's DLL, not S3's.
- **P2's vertex-mode accuracy on real lights.** The clamp region (up to 191 and 255 LSB off GL) was
  reached with chosen light texels. How often DOOM 3's lights reach it was not measured.
- **`MESA_FX_POINTCAST` per-TMU palettes**, and which unit's coordinates feed each TMU.
- **The TNL reuse with P4's own coordinates**, and the palette-owner sequences with a real P4
  table.
- **Why the whole-run counts vary between runs.**
- **The programs line's count of P2 draws whose primary colour is not white** (898,363 of 912,387
  in run 71, 898,565 of 912,592 in run 72) was not reconciled with the trace, where every traced
  P2 has the depth fill's black. P2 reads no primary colour, so the count changes no pixel.
- **The merge with `0106-quality`** was only computed with `merge-tree`, never built or tested.

### What stage 3 (S4, S5) and the `.124` gate (S6) need first

- **Land stage 2.** The files listed below, and the `tests/README.md` rows, go in one commit, and
  the fork branch `retro3dfx-0107-nv10` is pushed: this step pushed nothing. The design amendments
  the S3 review proposed go in first: P2's vertex mode in sections 3.2, 4.2 and 7; the restore
  wording in section 5.6; the TNL-reuse row and risk 9; "A for P4" in the S3 row. With them go
  the deviations S0e measured, into section 2:
  - the translucent list's `LEQUAL`;
  - P4's unit-1 array (16 bytes a vertex under a GL stride of 0 or 16);
  - P1's blend.
- **S4 (P4 `flat`):**
  - **P4's unit-1 array.** TMU1's projective coordinates must read the array as it is live: 4
    floats, 16 bytes a vertex, whatever the GL stride says.
  - **The palette owner.** `FXNVH_PAL_SPEC` is reserved in `fxnvhw.h`. P4's G table is the third
    table through the owner. S3 review F3: O1 and O3 rerun with P4 drawn by its own program.
  - **The reuse arms.** S3 review F2: `s3vr` and `s3dr` rerun with P4's coordinates.
  - **The checkers.** `tools/nv10_trace_check.py` must learn S4's act and state, its stage, and
    its field of the `nv10 programs` line (`PROGRAM_ACTS`, `D3_OF_ACT`, `STAGE_ACTS`, `PROGRAMS`).
    Until it does, the live check fails on S4's DLL, as S0e's did on S3's. `nv10s3_check.py`
    expects spec drawn with source alpha 0, so S4 needs its own expectations or harness. S1's and
    S2's harnesses already fail by design.
  - **The weight.** P4 is the largest pass still on S1's rule: 18.5 % of draws under combiners
    (799,739 of 4,330,746 in run 71).
- **S5 (P4 `ratio`)** needs S4's table, coordinates and owner. Its host tests are those of design
  section 7. Its counters (the design's S5 row) need a live run like run 71, with the checker
  taught S5's acts.
- **S6 (the `.124` gate):**
  - **When.** The operator schedules it with the benchmark queue idle. At this writing `.124` runs
    the ICD 0.1.106 gate.
  - **The candidate** first takes `0106-quality` if 0.1.106 ships: the two hunks above, with both
    includes kept. It then needs `bash tests/run_all.sh` green with stage 2's tests landed.
  - **Arms A and B** (switch unset, `flat` with `arb`) could run on this DLL. Arm C (`flat`, nv10)
    needs S4, or it shows no specular. Arms D and E (`ratio`) need S5. Arm F (`fold`) needs the
    `fold` mode, which the design's stage table puts in S7's levers, after S6: a point for the
    coordinator.
  - **The GeForce2 reference box** needs the operator's go-ahead and a fresh read of
    `docs/fleet-inventory.md`, because cards move.
  - **Captures.** `g_stopTime` must be checked on 1.3 for still captures, and `vcrctl fbshot
    --clut` needs `Diag\ClutRead = 1`.

### Files (the integration)

**This folder, `logs/integ/`:**
- `run71_copy.txt`: the harness's copy step.
- `run71_harness.txt`, `run71_run.txt`, `run71_run.sh`, `run71_wine.out`, `run71_qconsole.log`,
  `run71_retrogl.log` and `run71_trace_digest.txt`: run 71.
- `run71_check.txt` and `.json`: today's checker on run 71.
- `check_run71_asis.txt` and `.json`: S0e's checker, unchanged, on run 71.
- `reduce_run71.txt`: the S3 fixture's cut.
- `run72_harness.txt`, `run72_run.txt`, `run72_qconsole.log`, `run72_retrogl.log`,
  `run72_trace_digest.txt` and `run72_check.txt`: run 72.
- `wine_s1_harness.txt`, `wine_s2_harness.txt` and `wine_s3_harness.txt`: the three Wine
  harnesses on the final DLL.
- `wine_s2/s2t.trace`: the `s2t` arm's trace.
- `tools/wine_fail_classes.py` and `wine_fail_classes.txt`: every FAIL line of S1's and S2's
  harnesses, classified.
- `mergetree.txt`: the merge check with its two hunks.
- `s0e_tools.diff`: S0e's checker, reducer and test, and `test_icd_nv10_source.py`'s three new
  tests, each as a diff from the version before the integration, with both md5s.
- `tests/`: the four native tests' output and `pytest.txt`.
- `mutation/`:
  - `trace_check_mutants.py` and `.txt`;
  - `source_integ_mutants.py` and `.txt`.
- `keyscan.txt`: the key scan.

**Elsewhere in retro-agent, none of it committed:**
- `voodoo-cleanroom/tools/nv10_trace_check.py` and `nv10_trace_reduce.py`, changed;
- `voodoo-cleanroom/tools/fixtures/nv10_live_demo1_s3.trace`, new;
- `tests/python/test_nv10_trace.py`, changed;
- `tests/python/test_icd_nv10_source.py`: the integration's three tests, at the end.

**The key file.** The game copy, `base/doomkey` included, lived in this step's scratch workdir. It
was deleted after the runs. The key file was never printed. `keyscan.txt` covers every file in
`logs/integ/`, the two fixtures, the changed tools and the tests, and has 0 hits.

### Proposed rows for `tests/README.md` (the whole of stage 2)

This step does not edit that file. These rows replace the rows S2 and the S3 review proposed: one
fix-to-test row for the whole stage, and two native-list entries, after S1's
`test_icd_nv10_state.c`.

Native list:

```
    test_icd_nv10_match.c  MesaFX ICD 0.1.107-nv10 candidate, NV10 stage S2: the matcher
                          (fxnvmatch.h or fxnvmatch_pin.h) against S0b's nvref.h - the five
                          programs' kinds, dead and live arguments, the clamped forms on random
                          inputs, the structural cache, the old face-mode classification; equal
                          keys give equal answers on random walks, and each field a kind reads
                          moves the key (the S2 review's F1)
    test_icd_nv10_hw.c     MesaFX ICD 0.1.107-nv10 candidate, NV10 stage S3 and its review: the
                          hardware programs (fxnvhw.h or fxnvhw_pin.h) through the r04 section 4.1
                          integer model against S0b's nvref.h - P1 exact, A within 4 LSB (_flat
                          faithful), P3/P5 within 3, P2 within 4 in the draw mode; in the vertex
                          mode (the default) P2 is section 4.2's model bit for bit: under 10 LSB of
                          GL where the ratio fits, 2z where it clamps (each region asserted, and
                          the old 4 LSB claim false); A's table and constant; each design mutation
                          fails; the palette owner's sequences (A alone skips the global-palette
                          restore, a paletted P3 gets it) and their buggy records
```

Fix-to-test table:

```
| **voodoo-cleanroom ICD 0.1.107-nv10 candidate, NV10 stage 2 (S2, S0e and S3, their reviews, and the integration): every draw under combiners classified by section 5.4's matcher, counted and traced (`RETROGL_NV10_TRACE`); P1, A and P3/P5 drawn by Glide programs of their own, P2 as 0.1.105's DOT3 pass with a white primary, one owner for the texture palette; P4 still on S1's rule (fork `retro3dfx-0107-nv10` `c0b482e`..`7e8a6e2` on S1's `cff1231`; DLL `65630394`; DOOM 3 1.3 `timedemo demo1` traced under Wine 8 in Docker on that DLL; 2026-12-22/23; host, Wine and Docker only, NOT RUN ON SILICON; `vcr-kmd/evidence/perf_1222/icdnv10s2/README.md`, the integration section last)** (clean-room lane). With RETROGL_NV10 unset the extension string, the ARB path's Glide recording and the log equal 0.1.105's. The S2 review found six live matcher mutants, `K` documented as the frame mark though every `glClear` writes one, and S1's counters printed by nothing (`436316a`). S0e's review found 6 faults in its own tools, tests and record, all fixed. The S3 review found P2 in the default vertex mode is section 4.2's model, not within 4 LSB of GL: up to 7.5 LSB where the ratio fits and 2z where it clamps (191 LSB, 255 under a flat term of 32), which is 0.1.105's DOT3 pass, so both regions are asserted and the code stays; it added the TNL-reuse arms and corrected the restore comment (`7e8a6e2`). The integration found S0e's checker failing every program draw of the final DLL (257,665 `kinds` failures in run 71) and taught it S3's acts, states and `nv10 programs` line; run 71 then passes all 12 checks: 4,330,746 draws under combiners, 81.5 % drawn by S3's programs, unknown, unclassified and soft 0. Whole-run counts differ by about 1,000 draws between identical runs | ICD (`drivers/glide/fxnvmatch.h`, `fxnvhw.h`, `fxnvsetup.h`, `fxnvdraw.c`, `fxdd.c`, `fxsetup.c`, `fxsetup.h`, `fxtris.c`, `fxvb.c`, `fxapi.c`, `fxdrv.h`, `Makefile.mgw`) and the S0e tools | `native/test_icd_nv10_match.c` (17, `fxnvmatch_pin.h` = the branch's fxnvmatch.h byte for byte; mutants M 36/36, R 17/17, K 24/24) + `native/test_icd_nv10_hw.c` (14, `fxnvhw_pin.h`; 35/35 and the review's 8/8) + `python/test_icd_nv10_source.py` (S2 10 + 6, S3 16 + 5, the integration 3; mutants 54/54, 54/54, 37/37, 25/25; skips loudly without the commits or the evidence) + `python/test_nv10_trace.py` (237; mutants S0e 173/173, the integration 26/26) + `voodoo-cleanroom/tools/nv10s2_wine.sh` + `tools/nv10s2_probe.c` + `tools/nv10s2_check.py` (34 arms; 21/21 DLL mutants) + `tools/nv10s3_wine.sh` + `tools/nv10s3_probe.c` + `tools/nv10s3_check.py` + `tools/nv10s3_eval.c` (20 arms, PASS on the final DLL; DLL mutants 30/30 and 3/3, checker 11/11) + `tools/nv10s0e_d3wine.sh` + `tools/nv10_trace_check.py` + `tools/nv10_trace_reduce.py` + `tools/fixtures/nv10_live_demo1.trace` + `tools/fixtures/nv10_live_demo1_s3.trace` |
```
