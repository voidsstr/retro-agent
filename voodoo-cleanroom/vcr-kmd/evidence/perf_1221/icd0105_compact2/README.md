# icd0105_compact2: ICD 0.1.105 candidate RETROGL_COMPACT2 (clean-room lane, 2026-12-22)

**Result: the candidate is complete on the host. It hands Mesa exactly 0.1.104's draws on every
one of 91,758 draws, and the DLL in this folder (`aef9f5ec`, built from `75bdf70`) is the code
those tests check.** Its speed and its pixels on `.124` have NOT been measured; that is the job of
the 0.1.105 release gate.

Two reviews:
- **The first** found that the first build (`a3ae636`, DLL `73ab8da8`) had no prefetch in its
  gather at all. GCC 13 had deleted every call to the function that issues them. Fixed in
  `e4ab146`.
- **The second** found a false claim in this README. It said the existing compaction tests
  "of the same code all passed", but they had run against the texround clone, not COMPACT2.
  Against COMPACT2, four of them failed. Those four modules now read both trees and pass on both
  (see "The existing compaction tests, on both trees"). The second review also asked for a
  counter of the numbering the candidate throws away (`75bdf70`) and for wider address patterns
  in the source test. Both are done.

## What the candidate does

0.1.93's RETROGL_TNL_COMPACT compacts every unlocked `glDrawElements`. It finds the index range
and the vertices the list uses, then takes one of three ways:
- Mesa's own zero-based range path;
- REBASE: every array pointed at the smallest index;
- GATHER: the used vertices copied into scratch and drawn in chunks under the vertex-buffer size.

`tnl_compact2_drawelements` (`src/mesa/tnl/t_array_api.c`, fork `voidsstr/retro3dfx-gl`, branch
`retro3dfx-0105-compact2`) does the same work with fewer passes over memory:

- one pass over the indices finds min, max and the unique count. For a gather drawn in one chunk
  it also numbers the vertices in first-occurrence order, but only into scratch that already
  holds the list, so every scratch grow happens where 0.1.104 makes it;
- an index past the map ends that pass. 0.1.104's 4M-vertex limit and its map grow (the same
  size, for the largest index) follow, and the pass runs again on the grown map;
- the way taken, and the chunking, are 0.1.104's decisions on the same numbers. A gather in
  several chunks numbers chunk by chunk, as 0.1.104 does;
- the gather copies every enabled array in blocks of 32 vertices. It prefetches the next block's
  source vertices with `prefetcht0`, an SSE1 instruction. Arrays whose elements sit in the same
  vertex share one prefetch stream. 0.1.94's inline copies for 4, 8, 12 and 16 bytes are kept;
- only the enabled arrays are saved and put back, once per draw. 0.1.104 saved all 15.

The one pass numbers before it knows which way the draw takes. If the draw then goes to Mesa's
range path or a REBASE, that numbering is thrown away. Since `75bdf70` it is counted (see "The
second review").

**The switch is `RETROGL_COMPACT2`.** It is on by default. `0` or an off word runs
`tnl_compact_drawelements_0104`, which is 0.1.104's function with only its name changed.
`RETROGL_TNL_COMPACT=0` still switches the whole compaction off. `fxsetup.c` reads the switch
once, at the first board open, with the other DOOM 3 switches (`fxdm_onoff`, `fxdoom3.h`).
`fxapi.c` logs a `compact2:` line at context creation and a `compact2 totals:` line at context
close.

## Why: the measurement

`perf_1221/d3stk` profiled DOOM 3's timedemo on `.124`: 640x480x32, four chips, ICD 0.1.104 and
Glide 094i, 12.0 fps. Of the demo's 91,123 samples, 7,337 (**8.1 %**) were in
`tnl_compact_drawelements`. With clipping (6.7 %) that is 14.8 %, and no earlier candidate
touched either. The `a3ae636` commit message breaks the 8.1 % down as about 140 cycles an index:

| part | share of the 8.1 % |
|---|---|
| the min/max pass | ~20 % |
| the unique pass | ~22 % |
| the gather's second numbering pass | ~12 % |
| the per-array gathers | ~25 % |
| the 16-array save/restore | ~5 % |

That breakdown is the commit's own figure; it was NOT re-derived for this folder. No speed-up is
claimed here.

## The first review: GCC 13 deleted the prefetch

`a3ae636` was read against the contract:
- the same draws as 0.1.104;
- 0.1.104's code under `RETROGL_COMPACT2=0`;
- no new imports;
- SSE1 at most. The Athlon XP in `.124` has SSE1 and 3DNow!, no SSE2.

It met that contract except for one thing. `tnlc_prefetch` is a static function whose only effect
is `__builtin_prefetch`. GCC 13 (`i686-w64-mingw32-gcc (GCC) 13-win32`, the ICD's compiler) runs a
mod/ref analysis across functions. It found the function free of side effects and removed every
call to it. The `.isra` clone of `tnlc_gather2` dropped the prefetch arguments too. So the first
build carried exactly 0.1.104's prefetch instructions: one `prefetcht0` in the whole DLL and none
in the compaction. That build is DLL md5 `73ab8da8f94a4509a9ef4cbb0d69b3ad`, 2,936,170 bytes.

How that was pinned down:
- `-fno-ipa-modref` or `-fno-tree-dce` brings the 4 prefetches back. `-fno-ipa-pure-const`,
  `-fno-inline`, `-fno-ipa-sra`, `-fno-ipa-cp` and `-O1` do not;
- a reduced test case (a static prefetch-only loop and its caller) builds with no prefetch under
  mingw GCC 13. The host's GCC 15 keeps it.

The fix is `e4ab146`: under GCC, `tnlc_prefetch` is `__inline__ __attribute__((always_inline))`
(an empty macro elsewhere). `472d311` is the build tag, `[voodoo-cleanroom 0.1.105-compact2]` in
`fxdd.c`. A prefetch cannot change a result. The harness shows this too: its prefetch-only
mutations pass.

## The second review

**1. MAJOR, a false claim in this README: corrected.** The earlier version said these existing
tests "of the same code all passed": `test_icd_compact_real_mesa.py` 41,
`test_icd_tnlreuse_source.py` 13, `test_icd_audit_reuse_source.py` 7 and
`test_icd_doom3_source.py` 25. They did pass, but on the wrong code. Those modules read the fork
clone's working tree (`voodoo-cleanroom/build/retro3dfx-gl`), which is checked out on the texround
candidate (`088f007`). They never read COMPACT2.

Run against COMPACT2, the four modules gave 41 passed, 7 failed and 38 errors out of 86. Every
failure came from a test reading 0.1.104's one function by name, where COMPACT2 has a dispatcher
with two bodies behind it:
- `test_icd_compact_real_mesa.py`: `_old()` expected 4 `tnlc_realloc` grows and found 5, so its
  fixture failed (the 38 errors) and so did the grow checks;
- `test_icd_audit_reuse_source.py`: it counted 6 `tnlc_realloc(` in the region and expected 5.
  Its sums check read the dispatcher's body, and its gather check found no `switch (esz)` there;
- `test_icd_doom3_source.py`: `tnl_compact_mode == 0` is not in the dispatcher;
- `test_icd_tnlreuse_source.py`: it found 4 calls on Mesa's own range path and expected 3.

None of these was a defect in the candidate. The adapted modules apply the same checks to each
body, and both bodies pass them.

**2. MINOR, count the numbering the one pass throws away: done in `75bdf70`.** Evidence from
`perf_1221/icd0105_xstrips/icdlog_d3.log`, DOOM 3 through the xstrips candidate, whose
`t_array_api.c` is 0.1.104's byte for byte: of 3,532,372 draws, 1,727,679 went to Mesa's own range
path and 622,231 were rebased. That is 66.5 %.

The change: `tnl_compact2_n` grows from 3 to 5 entries.
- [3] counts the draws the one pass numbered that then went to the range path or a REBASE;
- [4] counts their indices.

The `compact2 totals:` line prints both: `... N draw(s) numbered by the one pass then went to
Mesa's range path or a rebase (M indices numbered for nothing)`. Only `t_array_api.c` and
`fxapi.c` change, and `test_icd_compact2_source.py` checks the commit token by token: two
counter blocks, the definition's size, the extern and the log line. The draws do not change; the
harness checks every stream against 0.1.104's again. How many DOOM 3 draws the pass really numbers
for nothing is what [3]/[4] will say in a `.124` log. It has not been measured.

**3. MINOR, the address patterns: done.** In `test_icd_compact2_source.py`, `ADDRESS` and `WHOLE`
now allow `(` after `&`, so `&(ctx->Array.Vertex)` and `&(ctx->Array)` are seen.
`test_the_patterns_find_every_spelling_of_an_address` pins both spellings. A planted
`&(ctx->Array.Vertex)` in a draw-path file now fails the touchers test, and the same plant passes
it under the old patterns. That shows the gap was real.

Branch `retro3dfx-0105-compact2` on `retro3dfx-0104` (`372aa8a`):

| commit | what |
|---|---|
| `a3ae636` | the candidate |
| `e4ab146` | the prefetch kept |
| `472d311` | the build tag |
| `75bdf70` | the thrown-numbering counter |

None of it is pushed.

**Pre-existing, in both paths, and not reachable in this ICD:** a vertex-buffer size under 3 with
`GL_TRIANGLES` makes the chunk step 0, so the chunk loop never ends. This ICD's vertex-buffer
size is `MAX_ARRAY_LOCK_SIZE` = 3000, set once in `context.c`, so it cannot happen.

## The host proof

**`tests/python/test_icd_compact2_real_mesa.py`** runs `tests/native/harness/icd_compact2_real.c`.
The test extracts the compaction region verbatim with `git show`, from 0.1.104 (`372aa8a`) and
from the candidate. The candidate is the branch, local or `origin/`, and must hold `75bdf70`.

It compiles three translation units: 0.1.104, the candidate, and the candidate with
`RETROGL_COMPACT2=0`. The harness supplies `_mesa_malloc`/`_mesa_free` and a recording
`_tnl_draw_range_elements`. For every draw it captures:
- everything the pipeline is handed: mode, nverts, count, every element and the reuse-key
  arguments;
- every array's fields, and its nverts elements as the pipeline reads them;
- the answer, the counters, the scratch sizes and every allocation.

All of `ctx->Array` is snapshotted before and after the draw: every field of the 15 client arrays
and the 16 generic ones, and every scalar. The candidate's stream and the `RETROGL_COMPACT2=0`
stream must both equal 0.1.104's byte for byte.

**New for `75bdf70`: the counters are checked against a model, draw by draw.** For each draw the
candidate's `tnl_compact2_n` deltas must be:
- [0]: a gather numbered by the one pass;
- [1]: a gather numbered chunk by chunk;
- [2]: a pass run again after the map grew;
- [3] and [4]: a draw the pass numbered and then drew on the range path or by a REBASE, with its
  indices.

The model's "numbered" is the candidate's own condition, evaluated on the scratch sizes read
before the draw. `RETROGL_COMPACT2=0` must count nothing.

The final run passed all 20 checks over 91,758 draws in 4.05 s on the dev host:

| scenario | draws | what it covers |
|---|---|---|
| random, 1,500 scenarios | 37,329 | counts up to past the vertex-buffer size (3000, 1000, 999, 300, 96, 50, 33); dense, offset, sparse, duplicated, sorted, reversed, mesh and subset lists; every mode; every element size and type; interleaved, separate and stride-0 arrays; buffer objects; locked ranges, vertex programs, no position array; injected malloc failures |
| DOOM 3's vertex layout | 320 (3,097,980 indices) | 60-byte interleaved vertices (position, st, normal, two tangents, colour) beside a separate 12-byte light vector, and 16-byte shadow-volume positions; 169 in client memory and 151 in a buffer object |
| the map growing | 19 | an index past the map first, in the middle and last, numbered and not; two past it; its last entry; a generation wrap at the restart; `GL_LINES`, `GL_POINTS`; past 4M; the restart's grow failing at its first and at its second block |
| empty and one-index draws | 90 | count 0 with and without a list, negative counts, one index at 0, 2999, 3000, 5000, 65535, 4M and 2^32-1; cold and warm scratch |
| every mode past the vertex-buffer size | 62 | one-chunk numbered 15, chunk by chunk 29, declined 18; triangle lists whose size is not a multiple of 3 |
| every array subset | 49,152 | all 16,384 subsets of the 14 arrays beside the position, each rebased, in several chunks and in one numbered chunk; every array at every element size from 1 to 32 bytes |
| an unknown array type | 132 | at each of the 15 places: 90 of 90 declined by both; disabled, never sized: 42 of 42 drawn |
| the 4M limit, the generation wrap | 48 | |
| failing mallocs, swept | 199 runs | every one of the 193 allocations of 6 scenarios failed in turn |

The results across all of them:
- 0 draws differed, for both the candidate and `RETROGL_COMPACT2=0`;
- 0 left `ctx->Array` changed;
- no freed block was written, freed twice or leaked.

Every way was covered: 7,425 declined, 3,301 range path, 28,083 rebased, 14,360 one-chunk gathers
and 5,443 several-chunk gathers (167,118 chunks). The candidate also covered 28,466 numbered
gathers, 24,483 chunk-by-chunk gathers and 35,758 restarts after a map grow.

The counter model held on every draw:
- 1,616 range-path draws and 7,440 rebased draws threw a numbering away: 6,300,337 indices
  across 9,056 draws;
- 22,328 range-path or rebased draws were not numbered and were not counted;
- 988 numbered draws were declined and were not counted;
- 0 draws were off the model.

The test also runs the same harness under AddressSanitizer and UBSan (300 scenarios,
`test_the_sanitized_run_is_clean`). It is clean on `75bdf70`, in every run of the module listed
here. If a run faults, the harness prints a FAIL line naming the variant, scenario and draw,
so a crashing mutant cannot look like a silent pass.

**The harness is mutation-checked by the test itself: 27 mutations.** Each is applied to the
candidate alone, then built and run.

All 24 that change behaviour are caught:
- a different vertex order;
- a stale stamp;
- an array left unrestored;
- REBASE off by one;
- a wrong gather size;
- the map grown one larger;
- the generation wrap without its clear;
- the 4M limit raised, or checked after the grow;
- a restart that keeps the aborted count, either always or only when counting;
- a restart growing for the index that stopped it;
- a failed restart grow drawn anyway;
- the arrays' scratch grown in reverse order;
- an unknown type let through;
- one-chunk numbering up to the vertex-buffer size;
- a disabled array moved by REBASE;
- `ctx->Array.NewState` touched;
- a dropped counter.

Five of the 24 are new for `75bdf70`, each a wrong counter:
- a REBASE's thrown numbering not counted;
- the range path counted whether or not the pass numbered;
- unique vertices counted instead of indices;
- a gather counted as thrown;
- a numbered draw declined for an unknown type counted as thrown.

All five fail at their first wrong draw. The 3 prefetch-only changes pass, as they must: no
prefetch, prefetching the current block, and one stream per array.

**`tests/python/test_icd_compact2_source.py`** (12 tests) ties that to the source and the DLL:

- each of the four commits changes only what it says. `75bdf70` is checked token by token, as
  described above;
- with the inserted block cut, the `_0104` name undone and the counter left out, `t_array_api.c`
  is 0.1.104's token for token. The dispatcher sends 0 to 0.1.104's code and anything else to the
  candidate, including -1 (a driver that never read the switch);
- the switch is read once with `fxdm_onoff`, behind the read-once guard, and assigned nowhere
  else. `fxdoom3.h` is byte-identical to the pin that `tests/native/test_icd_doom3.c` proves. The
  log line's externs match the definitions. The totals line prints `tnl_compact2_n` [0] to [4] in
  order, and nothing uses another index;
- nothing a draw runs writes a client array. The functions that write one, take one's address
  (with or without a parenthesis), or copy into the whole `ctx->Array` are pinned at both refs.
  That covers the GL entry points, context set-up, and `t_array_api.c`'s own guard and
  compaction. This is what makes saving only the enabled arrays equal to 0.1.104's save of all
  15;
- the mingw build of `75bdf70`'s `t_array_api.c` with the ICD's flags has no warning. Its gather
  prefetches with `prefetcht0`/`prefetchnta` only, and nothing in the object is SSE2;
- the DLL here: its `t_array_api` code is that object byte for byte, relocated fields aside. Its
  imports are 0.1.104's DLL's. It carries the build tag, the switch's name and the new totals
  text, and `MD5SUMS` matches.

The source test was mutation-checked in two rounds.

The first round ran 23 mutations against `472d311`, in a scratch clone with planted commit chains.
22 failed as they should, and the control passed.

The second round ran 11 mutations for the review fixes. Each fails exactly the test it should:
- the commit test and the switch test both fail for: a gather counted as thrown; `[4] += uniq`;
  the totals' last argument dropped; [3] printed twice; the extern left at [3];
- the commit test alone fails for an unrelated API line changed;
- the pattern self-test fails under the old patterns;
- a planted `&(ctx->Array.Vertex)` or `&(ctx->Array)` fails the touchers test;
- two controls show the old patterns miss the parenthesised address and still see the bare one.

With the test pointed at the superseded DLL `de3874ce`, the DLL test fails ("not what mingw builds
from 75bdf70").

## The existing compaction tests, on both trees

`test_icd_compact_real_mesa.py`, `test_icd_audit_reuse_source.py`, `test_icd_doom3_source.py` and
`test_icd_tnlreuse_source.py` now find the compaction's bodies. That is `tnl_compact_drawelements`
alone, or, in a tree that defines `tnl_compact2_drawelements`, 0.1.104's renamed `_0104` body and
the candidate's. Every per-body check runs on each body. On texround's tree their expectations
are unchanged.

- **compact_real_mesa:** the grows are 3 plus the number of bodies (5 on COMPACT2), counted per
  function.
  - The [old] variant puts all 5 back on `_mesa_realloc`, so the use-after-free guard still proves
    it can fail on both bodies.
  - On a two-body tree the harness is built and run twice, with `tnl_compact2_mode` 0 and 1, and
    every check must pass in both runs.
  - Each variant prints the candidate's counters at exit. The 0 run must leave them at 0 and the 1
    run must gather through the candidate. Measured: `9 7 9` for the fixed variant, `6 5 6` for
    [old].
  - The number of runs must equal the number of bodies the tree has.
  - New `test_the_grows_follow_the_compaction_bodies` reads `75bdf70` and 0.1.93 with `git show`,
    whatever the clone has checked out, so the two-body logic runs on every tree.
- **audit_reuse:** the grow count, the sums and the gather are checked per body. On COMPACT2 that
  includes `tnlc_gather2`'s inline 4/8/12/16 copies and its one `_mesa_memcpy` in the default
  case.
- **doom3:** the off switch and both guards are checked in each body. On COMPACT2 the dispatcher
  sends 0 to `_0104`, and `tnlc_put_back` runs after both the rebase and the gather.
- **tnlreuse:** one call on Mesa's own range path per body. On COMPACT2, the candidate's four
  draws key as 0.1.104's do: the range path on `&ctx->Array.Vertex`, the rebase on
  `&saved[0], minv`, the gathers on their source lists. Each restores after its draw, and
  `saved[0]` is the position array.

The COMPACT2 runs use a scratch repo root in the session scratchpad. Its entries are symlinks into
this worktree, except `tests/`, which is a copy of it, and `voodoo-cleanroom/build/retro3dfx-gl`,
which is a symlink to COMPACT2's worktree at `75bdf70`. The real clone was not switched; it stays
on `retro3dfx-0105-texround`.

| module | texround `088f007` (the suite as it runs) | COMPACT2 `75bdf70` |
|---|---|---|
| `test_icd_compact_real_mesa.py` | 43 passed (41 + 2 new) | 43 passed (two harness runs) |
| `test_icd_audit_reuse_source.py` | 7 passed | 7 passed |
| `test_icd_doom3_source.py` | 25 passed | 25 passed |
| `test_icd_tnlreuse_source.py` | 13 passed | 13 passed |
| `test_icd_compact2_real_mesa.py` | 50 passed | 50 passed |
| `test_icd_compact2_source.py` | 12 passed | 12 passed |
| all `tests/python/test_icd*.py` (39 files) | 786: 785 passed, 1 skipped, 0 failed | 786: 776 passed, 9 skipped, **1 failed** |

The texround skip is `test_icd_caps_source.py:322`, which checks the main tree's clone; a worktree
reads its own.

On COMPACT2:
- **The failure** is `test_icd_build_tag_source.py::test_gl_version_is_mesas_answer_plus_the_tag`.
  Its pattern accepts only `[voodoo-cleanroom N.N.N]`. Every parallel candidate's tag carries its
  name: `0.1.105-compact2`, `0.1.105-d3sse`, `0.1.105-xstrips3`, `0.1.106-quality`. Only
  texround's is a plain `0.1.105`. A release build tags without the suffix, and that module was
  not changed.
- **The 8 extra skips** are `test_icd_texround_source.py`, which needs a clone at or after
  RETROGL_TEXROUND. COMPACT2 branches from 0.1.104.

The adaptations were mutation-checked against COMPACT2. 22 mutants were planted through a read
override, so nothing on disk changed. All failed the test they should.
- **13 against the three source modules:**
  - the candidate's data grow back on `_mesa_realloc`;
  - its range path, or its gather before the decline, adding to the sums;
  - `tnlc_gather2` or the `_0104` gather copying with a call per vertex;
  - a locked range tried;
  - the dispatcher inverted;
  - the rebase not restoring, or restoring before its draw;
  - wrong reuse keys;
  - no position-array guard.
- **9 against compact_real_mesa:**
  - the candidate's REBASE off by one fails only the 1 run;
  - 0.1.104's REBASE off by one fails only the 0 run;
  - 0.1.93's freed-block bug, planted in the candidate's data grow alone, fails only the 1 run, at
    S4;
  - a dispatcher that never reaches the candidate, or one that is inverted, passes every harness
    check and fails only the body-naming test, which is why that test exists;
  - the switch never set, or a two-body tree run once, fails the body-naming test;
  - `_bodies()` blind to COMPACT2, or `_old()` converting only 4 grows, fails the grow tests.

## The build

| | |
|---|---|
| DLL | `opengl32_retail_v0.1.105-compact2_aef9f5ec.dll` (dev host only, never committed) |
| md5 | `aef9f5ec2381a4225d372b5627c3b5d2` |
| size | 2,936,675 bytes (0.1.104 `c8a1f86d`: 2,930,718) |
| version | `0.1.105-compact2`; `GL_VERSION` tag `[voodoo-cleanroom 0.1.105-compact2]` |
| source | fork branch `retro3dfx-0105-compact2` at `75bdf70` |
| compiler | `i686-w64-mingw32-gcc (GCC) 13-win32`, `-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse` |
| built by | the candidate root's own `build-mesafx-retail.sh`, `DRVSUFFIX=-compact2` |
| replaces | `de3874ce` (built from `472d311`), removed from this folder |

The candidate root's own `.buildnum` (`voodoo-cleanroom/build/cand-compact2/.buildnum`, not the
shared one) was set back to 104 before the build. That kept the script's stamp at
`0.1.105-compact2`, so `fxdd.c` did not change and no new build-tag commit was needed. The script
moved it to 105 again.

- **Imports:** the same 195 entries as 0.1.104's DLL (gdi32 17, glide3x 67, kernel32 43, msvcrt
  52, user32 16). No new DLL dependency.
- **No SSE2:** the source test's classifier finds none in the `t_array_api` object. A grep of the
  whole DLL's disassembly for 29 common SSE2 mnemonics finds none.
- **Prefetch:** DLL-wide, 5 `prefetcht0` (0.1.104: 1). The 3DNow! `prefetch` (31) and `prefetchw`
  (34) counts and the 1 `prefetchnta` are unchanged.
- **The counter is in the DLL:** its strings hold the new totals text.

## Tests run (2026-12-22, dev host)

| suite | result |
|---|---|
| the six compaction modules, both trees | see the table above: all passed on both |
| all `tests/python/test_icd*.py` | texround 786: 785 passed, 1 skipped; COMPACT2 786: 776 passed, 9 skipped, 1 failed (the build-tag pattern, above) |
| `tests/native/test_icd_*.c`, each built as `gcc -std=c11 -O0 -g -Wall -I tests/native -I tests/native/stubs <file> -lm` | 19 files, 237/237 passed, no warning |
| `test_v56k_bench.py` (mentions the compaction) | 175 passed |
| the harness directly, 1,500 scenarios | 20 of 20 checks, 91,758 draws |

## What is NOT proven

- **Speed on `.124`.** Nothing here measures whether the single pass and the blocked gather lower
  the 8.1 %, or what the prefetch adds or costs.
- **Pixels on `.124`.** The host proof shows that the same draws reach Mesa, and everything
  downstream is the same code. Nobody has looked at a frame.
- **The thrown numbering's real size.** `tnl_compact2_n` [3]/[4] are checked against a model on
  the host. They have never been read from a real DOOM 3 log, so how much of the one pass's
  numbering DOOM 3 throws away is not known. The 66.5 % above counts draws on those paths, not
  numbered ones.
- **The DLL's own machine code was never executed.** The proof ran the source as host GCC 15 builds
  it for x86-64. What ties it to the DLL is the byte comparison of the DLL against mingw's object
  of the same source. The host has no 32-bit C library and no Wine, so a 32-bit run was not
  possible. On widths: the candidate's copy and REBASE arithmetic is 0.1.104's own expressions.
  Only the prefetch helpers hold addresses in `unsigned long`, and a prefetch can neither fault
  nor change a result.
- **The switch at run time.** The source test shows how `RETROGL_COMPACT2` is read, and
  `test_icd_doom3.c` proves `fxdm_onoff`. But the DLL has not been started with the switch set
  either way, and the `compact2:` and `compact2 totals:` lines have not been seen in a real log.

## Files

- `opengl32_retail_v0.1.105-compact2_aef9f5ec.dll`: the candidate (dev host only).
- `MD5SUMS`: md5 of the DLL.
- `README.md`: this file.
