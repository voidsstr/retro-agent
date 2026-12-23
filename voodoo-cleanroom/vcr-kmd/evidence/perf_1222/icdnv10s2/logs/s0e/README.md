# NV10 stage S0e: the live fixture (DOOM 3 demo1 traced on S2's DLL)

2026-12-23, clean-room lane (voodoo-cleanroom ICD 0.1.107-nv10, stage 2). Host, Wine and Docker
only: no fleet box was contacted and nothing ran on silicon. The contract is the S0e row of section 7 in
`voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md`:

> The trace's programs equal S0a's. Its `GL_State` bits and texgen equal §2, including the
> translucent list's `LESS` and stencil `ALWAYS`, and the blend light's unit-1 T of 0. The primary
> colour at each P2 is recorded (expected: the depth fill's black).

This folder belongs to S0e. `../../README.md` and `../../MD5SUMS` belong to S2 and S0e did not change them.
Everything here is listed in `MD5SUMS` (this folder's own).

## What ran

| | |
|---|---|
| ICD | S2's `../../opengl32_retail_v0.1.107-nv10_16d935a0.dll`: md5 `16d935a01413855e0319abebc65cb59e`, 3,027,029 bytes, fork `retro3dfx-0107-nv10` head `436316a`. It was used as is, never rebuilt, and each run read its md5 back from the tree (`run*_run.txt`). |
| game | DOOM 3 1.3: `DOOM3.exe` (md5 `7cd77c22b38c223ef1047083e374875a`), `version.inf` and all 15 files of `base\`, from the staged tree `/mnt/retro-share/Files/Games-Library/Doom3/`. They were copied after a free-space check, and every file was checked md5-equal to the share (`game_tree_md5.txt`, which leaves out the key file's hash). Where the copy lived is in "Where the game copy and the traces lived" below. |
| harness | `voodoo-cleanroom/tools/nv10s0e_d3wine.sh`: container `nv10s2-s0e-<n>`, image `retro-wine-gl:bookworm` (`d1b913d86a3c`), `--network none`, Wine 8. The ICD is the tree's `opengl32.dll` (DOOM3.exe imports its GL from OPENGL32.dll). The tree's `glide3x.dll` is the recording fake glide3x from `tools/glide3rec_gen.py`, patched as S2's `nv10s2_wine.sh` patches it (`recorder_gen.txt`; each run's recorder md5 is in its `run.txt`). |
| settings | `RETROGL_NV10=flat` and `RETROGL_NV10_TRACE`; `+set r_renderer nv10 +set image_useNormalCompression 1`; 640x480 windowed, `r_swapInterval 0`, `r_useVertexBuffers 0`, `com_machineSpec 0`; `+timedemo demo1 +exec s0e.cfg`. The full command line is in `run1_harness.txt`. |

| run | arm | cfg (`s0e.cfg`) | trace cap | how it ended | the demo's timing line |
|---|---|---|---|---|---|
| 1 | ICD | `wait 100`, `quit` | 4000 MB | hung in its quit and was killed at 330 s (rc 137); the trace was cut with no T line | 101 frames, 20.6 s, 4.9 fps |
| 2 | control: no ICD, Wine's opengl32 on llvmpipe, `r_renderer arb` | `wait 100`, `quit` | - | hung in its quit and was killed | 101 frames, 7.2 s, 14.1 fps |
| 3 | ICD | `wait 2300`, `vid_restart`, `wait 120`, `quit` | 4000 MB | **exit 0 after 195 s**; the totals line was written at `vid_restart` | **2148 frames, 165.4 s, 13.0 fps** |
| 4 | ICD, `MESA_DEBUG=1` | `wait 300`, `vid_restart`, `wait 60`, `quit` | 1 MB | the totals line was written, then the game hung in its quit and was killed 605 s after the timing line | 361 frames, 22.7 s, 15.9 fps |
| 5 | ICD; the review's harness (F5): `copy`, then a run on that copy | `wait 30`, `vid_restart`, `wait 10`, `quit` | 1 MB | the totals line was written, then the game hung in its quit and was killed 35 s after the timing line (`NV10S0E_QUITWAIT=30`) | 41 frames, 7.5 s, 5.4 fps |

Runs 1 and 2 show that DOOM 3 1.3 under Wine 8 hangs in its quit on both arms, so the hang is not the ICD's
(`run1_bt_*.txt`, `run2_hang_bt.txt`, `run4_hang_bt.txt`, `run5_hang_bt.txt`). The totals line is written
only when a GL context is destroyed. Runs 3, 4 and 5 therefore destroy it with `vid_restart` before the quit.

Run 5 came after the review. It checks that the fixed harness still runs:
- `copy` made its tree in the scratch folder (`run5_copy.txt`). The 17 files have the same md5s as runs
  1-4's copy (`game_tree_md5.txt`).
- The run accepted that tree. Its 1 MB trace is **byte-identical to run 4's** (md5
  `4d9ca5f9eb1dca98665803862f84c4d6`, `run5_trace_digest.txt` and `trace_digests.txt`), so the harness
  change did not change what a run records.
- Today's checker passes it on all 12 checks, with its totals line (`check_run5.txt`: 53,185 draws under
  combiners in the run, 321 in the trace).
- The workdir was deleted afterwards, the key file with it.

### Where the game copy and the traces lived (review F4)

Runs 1-4 did not use the scratch folder this work was given
(`/tmp/claude-1000/s/853737761776/scratchpad/nv10s2/s0e`). They used a folder in the home directory
instead:
- `/home/voidsstr/.cache/nv10s2-s0e/d3`: the game copy, **the key file `base/doomkey` included**;
- `/home/voidsstr/.cache/nv10s2-s0e/work`: the runs' outputs, among them the traces (0.78 GB, 4.2 GB
  and 1 MB for runs 1, 3 and 4) and run 3's per-draw table (66 MB).

Why was not written down. The likely reason is space: `/tmp` is a tmpfs with a per-user quota, and
run 3's trace alone was 4.2 GB. That reason is unproven.

All of `/home/voidsstr/.cache/nv10s2-s0e` was deleted when S0e finished. The review found it gone, and
it is still gone. Each run's container also copied the key file into its own Wine prefix
(`C:\d3save\base\doomkey`, `run<N>_run.sh`), inside the container; `--rm` removed it with the
container. The key file was never printed, and nothing kept here holds it ("The key file" below).

Run 5, after the review, used the scratch folder (`.../nv10s2/s0e/run5work`) and was deleted the same
way.

## The S0e row, against run 3's trace

`check_run3.txt`: **PASS on all 11 checks, with the totals**. The trace is 16,831,574 lines: C
12,678,479, D 1,531,195, K 6,790, N 1,272,186, S 1,342,907, X 15 and T 1. It holds 681 views, and its
4000 MB cap ends it at seq 16,831,572 (the T line).

`check_run3.txt` was made by the checker as it stood before the review (md5 `50f0bcad...`). The
review's fixes added one check, `lightlike` (review F2); they changed no rule the 11 apply. The traces
are deleted, so the runs cannot be checked again. Their reports list every draw with combiners off that
has texgen, and `lightlike` can only report a row with object- or eye-linear texgen. No row has any
(`lightlike_runs.txt`): the only such texgen is the reflection cube map's (`refl`).

- **Programs equal S0a's.** The checker takes each program to run from one
  `CombinerParameteriNV(NUM_GENERAL_COMBINERS)` to the next. Every program the game set equals one pass
  of S0a's `tools/fixtures/nv10_retail_calls.json`. Drawn: P1 x260,975, P2 x260,975, P3/P5 (B
  ignored) x503,288, P4 x247,017. P3/P5 was also set 1,163 times with no draw after it, and the loop
  call (`CombinerParameterfvNV GL_CONSTANT_COLOR1_NV`) came 503,260 times.
  - **A, P3/P5 modulate and P3/P5 inverse were never drawn.** The totals line says amb 0, modulate 0
    and inverse 0 for all 2148 frames, so demo1 never uses them.
- **`GL_State` bits and texgen equal §2.** All 1,272,255 draws under combiners were checked against
  their pass's state:
  - blend, including the equation and the alpha factors;
  - colour mask;
  - depth test, writes and function;
  - stencil test and one-sidedness (the stencil function: the lists check, next);
  - alpha test;
  - the units' targets, texgen and texture matrices;
  - arrays;
  - the current coordinates §2 names.

  Not judged: the cull state (§2 sets none, and the S records carry it unjudged) and a list's stencil
  reference, masks and operations (review F3).
  - Lists: list ALWAYS x8,249, list GEQUAL x7,848, translucent ALWAYS x2,391 (50,999 draws).
  - **The translucent list's depth function is `LEQUAL`, not `LESS`** (deviation 1 below).
  - **The stencil is `ALWAYS` in every list drawn with `LEQUAL`.** The checker names a list by its
    depth function alone: `EQUAL` is a light's list, `LEQUAL` the translucent list. So a translucent
    list drawn with `EQUAL` would be counted as an unshadowed light's list, where `ALWAYS` is allowed,
    and would pass. The GL state cannot tell those apart (review F2; pinned by
    `test_lists_known_limit_a_translucent_list_drawn_equal_is_a_lights_list`).
  - P1 reads T = 0.5 from unit 0's current coordinate. P3/P5's unit 1 has texgen S, T, Q object-linear.
    P4's unit-1 array is 4 floats, 16 bytes a vertex.
- **The blend light's unit-1 T of 0: not live.** There is no blend light and no fog light in the
  681 traced views (`blend lights, unit-1 current: none; fog lights, depth: none`). Their rules are
  exercised only by synthetic records in the test, so they are unproven live.
  - The checker names these lights by the very state their rules judge: unit 1's texgen S and unit
    0's texgen S, T, Q for a blend light; the fog blend and unit 0's texgen S, T for a fog light. A
    light that lost part of that state used to be named nothing and pass.
  - Since the review, the `lightlike` check fails such a draw (review F2): combiners off, colour
    written, object- or eye-linear texgen on a unit, and neither light. The runs have none
    (`lightlike_runs.txt`, run 5 and the fixture).
- **Primary colour at each P2: recorded.** All 260,975 P2 draws have `0,0,0,1`, the depth fill's black,
  as the design expected.
- **S2's kind for every draw:** falloff 260,975, bump_l 260,975, spec 247,017 and color 503,288 (all
  `ignore`).
  - `why=s2` on all of them, and unknown 0, soft 0, unclassified 0.
  - `act=zero` (source alpha 0 under the game's blend) for P1, P2 and P4 (768,967 draws), and `act=drop`
    for P3/P5 (503,288). This is flat mode: S1's rule, with no program on the card yet.
  - Run 3's per-draw table is summarised in `trace_digests.txt`.
- **The totals line covers the whole run** (all 2148 frames): 4,332,147 draws under combiners.
  - By kind: falloff 912,669, bump_l 912,669, spec 800,017, amb 0, color 1,706,792 (modulate 0,
    inverse 0, ignore 1,706,792).
  - unknown 0, soft 0, to software 0, other 0, unclassified 0, unknown programs none.
  - The traced part's counts are all at or below it, which is the rule for a capped trace.
- **Replay:** the 1,272,186 N lines agree with the effects of the traced calls (20,746,718 fields
  compared). `chg=` was judged on 12,678,472 calls; on the other 7 the state was not yet known.
- **Errors:** no combiner call raised a GL error itself. 205,962 calls (1.6 %) were made with an earlier
  error pending (`err=?`), all in 8 views (see "The pending error" below).

Run 1 (`check_run1.txt`, no totals) and run 4 (`check_run4.txt`, with its totals) pass the same way.
Run 5 (`check_run5.txt`) passes all 12 of today's checks.
`check_run1_totals.txt` **fails x9, which is right for a killed run.** Run 1 never destroyed its last
context, so the last totals line in its log belongs to an init probe context with 0 draws. A killed run
has no usable totals.

## Deviations from the design, measured

1. **The translucent list's depth function is `GL_LEQUAL`, not `LESS`**: 2,391 lists in run 3. The
   checker accepts `LEQUAL` there (`TRANSLUCENT_DEPTH`), and a test fails if it is changed back to the
   design's `LESS`. **The fog-light caps** (§2.8, "`LESS`") are taken to map the same way, so the fog
   check accepts `EQUAL` or `LEQUAL`. No fog light was traced, so that half is inference, not
   measurement.
2. **P4's unit-1 array:** the design says GL stride 0. Live, the GL stride is 0 in 134,239 draws and 16
   in 112,778, and it is 16 bytes a vertex every time. The checker judges the byte stride.
3. **The blend in force per pass** (`facts_run3.txt`):
   - P1: blend on, `ONE, ZERO`, FUNC_ADD (the design says "blend off (ONE, ZERO)"; the result is the same).
   - P2: `DST_ALPHA, ZERO`.
   - P3/P5: `DST_ALPHA, ONE`.
   - P4: `DST_ALPHA, SRC_ALPHA`.
4. **Unit 0's `st` array:** §2.1 names the vertex array's stride 60. Live, 115,334 of the 260,975 P2
   draws (44 %) use a separate packed 8-byte `st` array; the rest use the 60-byte vertex struct. P3/P5
   and P4 split the same way (`check_run3.txt`, array strides).
5. **The alpha test is off in every draw under combiners** (`facts_run3.txt`).
6. **70 application draws of more than 3000 indices are traced as two D records each**
   (`facts_run3.txt`: consecutive D records under combiners with one serial, and each pair's counts sum
   past 3000). The cause is Mesa's array-lock limit. Both halves count as draws.
7. **Settings and coverage:** windowed 640x480, `r_useVertexBuffers 0`, `com_machineSpec 0`. The
   4000 MB cap covers 681 views of the 2148 frames; only the totals line covers the rest. The totals
   line was reached through `vid_restart`, because the quit hangs.

## The pending error

`pending_error_episodes.txt`: `err=?` comes in episodes, each confined to one view. The trace does not
show what clears the error; a `glGetError` it does not record is the likely cause.

- Runs 1 and 3 both have the same 7 episodes, in views 87, 88, 89, 92, 93, 94 and 95.
- Run 3 has one more, in view 644 (102 calls).
- In run 4 (`MESA_DEBUG=1`, 361 frames of the same demo), Mesa reported 7 `GL_INVALID_VALUE in
  glScissor` errors during the demo. The other user errors (glTexParameter, glGetIntegerv) come at
  start-up, before any combiner call.

So the pending error is most likely DOOM 3's own `glScissor` with a negative size, which GL ignores. This
is not proven call by call, because the trace records only combiner calls. It costs those 8 views their
`err=` judgement and nothing else.

## The reduced fixture

`voodoo-cleanroom/tools/fixtures/nv10_live_demo1.trace` is 297,481 bytes and 1,250 lines.
`tools/nv10_trace_reduce.py` made it from run 3's trace (`reduce.txt`).

- **What it holds:** 7 windows that keep the original sequence numbers:
  - light segments from their clear;
  - single lists;
  - a segment tail;
  - one view segment.

  Together they cover all 17 of the reducer's features. Two examples: two stencil lists with a shadow
  between them, and a translucent list.
- **Records:** X 15, C 792, S 144, N 84, K 5, D 198 (82 of them under combiners), T 1. The fixture
  carries its run's totals line as a comment.
- **What was scrubbed to `-`:** texgen planes, texture matrices, any current colour or coordinate that
  is not `0,0,0,1`, `0,0.5,0,1`, `1,1,1,1` or `0,0,0,0`, N's constant colours, and the vector setters'
  values.
- **What remains:** enums, state bits, counts and sequence numbers. There is no game data and no key.
- **Checker:** today's passes it on all 12 checks, totals included (`check_fixture.txt`).

## The review and its fixes (2026-12-23)

The review returned **fix** with six findings. Each was re-verified before it was fixed, and each holds.
The fixes change the checker, the reducer, the harness, the test and this folder. They change no ICD
code and no fork, so there is no new DLL.

| | finding | re-verified | fix | pinned by |
|---|---|---|---|---|
| F1, major | The state rules were mostly unpinned: 38 of the review's 41 mutants survived | yes: 38 of 41 survive the tests as the review saw them (`review_reverify.log`) | tests only. Each rule is perturbed alone and must fail with its own message, once: on window 4 of the fixture (65 rows), on synthetic A and P3/P5 modulate and inverse windows the run never drew, and in a synthetic window that draws the live state first, so the verdict cache keyed by `SIG_KEYS` is tested too | `test_state_one_rule_at_a_time`, `test_state_signature_holds_every_field_a_rule_reads`, `test_state_a_one_rule_at_a_time`, `test_state_a_synthetic_window_passes`, `test_state_p3p5_vertex_colour_variants`, `test_programs_a_constant_color0_is_the_ambient_vector`, `test_lists_fail_on_a_draw_outside_enable_disable`, `test_lists_a_one_sided_shadow_is_a_shadow_too`, and new cases in `test_p2colour_is_the_depth_fills_black`, `test_blend_light_unit1_t_is_zero` and `test_fog_light_depth_equal_or_the_caps`. All 41 of the review's mutants are killed now (`mutation.log`) |
| F2, minor | A list and a light are named by the state they are judged by. A translucent list drawn `EQUAL` passes as a light's list; a light that lost part of its state is named nothing and passes | yes (`review_probes.txt`, before) | the list limit is stated (above, and in the checker's docstring). The new `lightlike` check fails a draw with combiners off that writes colour with object- or eye-linear texgen and is neither light | `test_lightlike_reports_a_light_that_lost_the_state_naming_it` (6 cases), `test_lightlike_leaves_the_runs_reflections_and_shadows_alone`, `test_lists_known_limit_a_translucent_list_drawn_equal_is_a_lights_list` |
| F3, minor | The README said cull is checked; nothing reads it | yes: cull, the stencil reference and the stencil write mask all pass changed (`review_probes.txt`) | the claim is gone. Cull, and a list's stencil reference, masks and operations, are stated as not judged (§2 sets no cull) | `test_state_what_a_rule_does_not_read_passes`, `test_s0e_readme_says_what_is_judged_and_where_the_scratch_lived` |
| F4, minor | The game copy, key file included, and the traces lived outside the scratch folder; the README said "a local folder" | yes: `/home/voidsstr/.cache/nv10s2-s0e`, deleted | stated, with both paths, in "Where the game copy and the traces lived" | the README test |
| F5, nit | The harness changed any tree it was given; the only guard refused `/mnt` and `/run/user` | yes, by reading it | `copy` makes the tree inside the workdir, checks every file and writes a marker naming the workdir last. A run and `check` refuse any other tree before writing anything: outside the workdir (symlinks resolved), no marker, another workdir's marker, another `DOOM3.exe`. Run 5 used it | `test_harness_refuses_a_tree_its_copy_step_did_not_make`, `test_harness_copy_refuses_before_it_writes`, `test_harness_copy_makes_the_tree_a_run_accepts` |
| F6, nit | No licence line in the checker and the reducer | yes | "Our own code (MIT, as the ICD)." | `test_s0e_tools_say_they_are_our_own_mit_code` |

## Tests

- `cd tests && python3 -m pytest -p no:cacheprovider python/test_nv10_trace.py`: **209 passed**, in 48
  test functions (`pytest_test_nv10_trace.txt`). Before the review: 43 tests in 30 functions; the
  review's fixes added 18 functions and new cases in three.
  - The tests run the checker on the fixture and on perturbed copies, each of which must fail its own
    check.
  - They run the harness's refusals, which never reach Docker.
  - They run its copy step on stand-in trees. One test copies the share's `DOOM3.exe`; without the
    share it skips, saying so.
- The neighbours this work reads or adds files next to: S2's `test_icd_nv10_source.py` (it checks
  `../../MD5SUMS`), and S0a's `test_nvxref.py` and `test_nvspec_model.py`: **48 passed**
  (`pytest_neighbours.txt`). `test_icd_nv10_source.py` ran as it stands in the worktree, where another
  session has changes to it that are not committed; S0e did not touch it.
- **Mutation, round 2** (`mutate_s0e.py`, log `mutation.log`; round 1, before the review, in
  `mutation_round1.log`): 175 mutants.
  - Round 1's 61: C1-C49, K1-K2 and R1-R10.
  - The review's own 41: A1-A37 and B1-B4.
  - 73 new ones for the findings:
    - the state signature (S1-S10), the blend rules (BL1-BL6), the arrays (AR1-AR12), the A and P1
      rules (AU1-AU9), the depth function (DF1), the colour variants (V1) and the ambient vector
      (AC1-AC3);
    - `lightlike` and the list naming (L1-L8, LK1), and what is not judged (CU1-CU3);
    - the harness (H1-H11), the licence lines (LI1-LI3), this README (D1-D3) and `MD5SUMS` (M1-M2).
  - **All 173 real mutants are killed, and both controls survive. Every one of the 48 test functions
    is killed by at least one mutant.** The review's 41 are all killed; 3 were before the fixes.
  - A first try of this round left S4 and S5 alive. Window 4's P2 and P4 states are the first of their
    signature in the fixture, so the changed state had no clean verdict in the cache to reuse, and the
    rows passed for the wrong reason. `test_state_signature_holds_every_field_a_rule_reads` was added
    for that: it draws the live state first and the changed one second. It is the only test that kills
    S4, S5, S8 and S10.
  - H6, H7 and H10 are killed only by `test_harness_copy_makes_the_tree_a_run_accepts`, which needs
    the share's `DOOM3.exe` (the copy step refuses any other). Without the share it skips, and nothing
    kills them.
  - The log's input line for `MD5SUMS` names this folder as it stood when the run started. The
    README's numbers, the pytest logs, `keyscan.txt` and `mutation.log` itself were written after it.
  - Both rounds run pytest with no bytecode cache. The first try of round 1 ran with it on: a mutant and
    its predecessor have the same size and mtime second, so stale `.pyc` files charged mutants with
    other mutants' kills.

## The key file

The key file was never printed, and nothing here holds it. `keyscan_s0e.py` searched every file in this
folder, the fixture, the checker, the reducer, the harness and the test. It looked for every 8-character
window of each run in the key file that is not an English word, with dashes, spaces and case ignored.
- Before the review, with runs 1-4's copy of the key file: **0 hits in 43 files**. An exact search also
  matched one ordinary English word from the key file's text, but that word appears in code written
  without the key too.
- After the fixes, with run 5's copy, just before it was deleted: **0 hits** in every file this folder
  holds and the five outside it (`keyscan.txt`).

## Files

| file | what |
|---|---|
| `run<N>_run.txt`, `run<N>_harness.txt` | each run's inputs (md5s), settings and outcome |
| `run<N>_qconsole.log` | DOOM 3's console log (the demo's timing line) |
| `run<N>_retrogl.log` | the ICD's log (`C:\retrogl.log`; the `nv10 totals` lines); runs 1, 3, 4 and 5 |
| `run<N>_wine.out`, `run<N>_run.sh` | Wine's output (run 4: Mesa's user errors) and the in-container script |
| `run1_bt_all.txt`, `run1_bt_main.txt`, `run2_hang_bt.txt`, `run4_hang_bt.txt`, `run5_hang_bt.txt` | winedbg backtraces of the hung quits |
| `run5_copy.txt` | run 5's copy step: its output, its md5 list (the key file's hash not recorded) and the marker |
| `run5_trace_digest.txt` | run 5's trace: md5, size, records per tag, first and last line (the trace is not kept) |
| `recorder_gen.txt` | the recording glide3x's generation line |
| `game_tree_md5.txt` | runs 1-4's game copy against the share (the key file's hash left out) |
| `check_run1.txt`, `check_run1_totals.txt`, `check_run3.txt`, `check_run3.json`, `check_run4.txt` | the checker before the review (md5 `50f0bcada43a339db44d9f4ac285d68c`) on the full traces |
| `check_run5.txt`, `check_fixture.txt` | today's checker on run 5's trace and on the reduced fixture |
| `lightlike_runs.txt`, `lightlike_runs_s0e.py` | what `lightlike` can find in runs 1, 3 and 4's recorded tables: nothing |
| `trace_digests.txt` | runs 1, 3 and 4's traces (md5, size, records per tag, a scrubbed head and tail) and run 3's per-draw table in counts; the traces themselves are not kept (run 3: 4.2 GB) |
| `facts_run3.txt`, `facts_s0e.py` | split draws, the alpha test and the blend per pass, measured on run 3's full trace |
| `pending_error_episodes.txt`, `errep_s0e.py` | the `err=?` episodes and run 4's Mesa errors |
| `reduce.txt` | the reducer's report for the fixture |
| `review_reverify.log` | the review's 41 mutants against the tests as the review saw them: 38 survive |
| `review_probes.txt` | the review's probes (cull, stencil, list naming, lights), before and after the fixes |
| `pytest_test_nv10_trace.txt`, `pytest_neighbours.txt` | the test runs |
| `mutate_s0e.py`, `mutation.log`, `mutation_round1.log` | the mutation runs (round 2, and round 1 before the review) |
| `keyscan_s0e.py`, `keyscan.txt` | the key scan and its counts after the fixes |
| `gather_s0e.py` | the script that copied runs 1-4's logs, ran the checker and wrote the digests |

## To repeat it

The harness makes its own copy of the staged tree and runs only on that copy (review F5). Use a local
disk with about 2 GB free for the copy, plus the trace's cap (run 3: 4.2 GB). The copy holds the key file:
delete the workdir when you are done.

```
W=<workdir>
voodoo-cleanroom/tools/nv10s0e_d3wine.sh copy $W        # $W/d3, checked file by file, and its marker
T=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10s2/opengl32_retail_v0.1.107-nv10_16d935a0.dll
NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' \
  voodoo-cleanroom/tools/nv10s0e_d3wine.sh $T $W/d3 $W 3 2300 4000
python3 -I voodoo-cleanroom/tools/nv10_trace_check.py $W/run3/nv10.trace \
  --totals $W/run3/retrogl.log
python3 -I voodoo-cleanroom/tools/nv10_trace_reduce.py $W/run3/nv10.trace \
  --totals $W/run3/retrogl.log --out <fixture>
rm -rf $W
```

Run 5's line, a 1-minute smoke run: `NV10S0E_CFG='wait 30;vid_restart;wait 10;quit' NV10S0E_QUITWAIT=30
voodoo-cleanroom/tools/nv10s0e_d3wine.sh $T $W/d3 $W 5 40 1`.

DOOM 3's timedemo is deterministic: run 5's 1 MB trace is byte-identical to run 4's. But the reducer
chooses its windows from the trace it is given, so a new run need not produce the same fixture bytes.
The fixture here is the one checked in.

## What stays unproven

- **Live coverage gaps:**
  - The ambient pass A, and P3/P5's modulate and inverse variants. demo1 never draws them; their rules
    are pinned on synthetic records only.
  - The blend light (its unit-1 T of 0) and fog lights. None were in the traced views; their checks
    run only on synthetic records.
  - `lightlike` has never seen a live draw it reports. Runs 1, 3 and 4 were checked before it existed;
    their recorded tables say it would find nothing there (`lightlike_runs.txt`), but they were not
    re-run (the traces are deleted). Run 5 and the fixture were checked with it.
  - The fog caps' depth mapping (deviation 1).
- **What the GL state cannot show:** a translucent list drawn with `EQUAL` reads as a light's list
  (review F2). The cull state, and a list's stencil reference, masks and operations, are not judged.
- **Frames past the cap:** the trace holds 681 views of the demo's 2148 frames. Everything after the
  cap is covered only by the totals line, not by the state, program or list checks.
- **Other settings:** vertex buffers on, another machine spec, other maps and demos.
- **The pending error's exact call.**
- **Why runs 1-4 used `/home/voidsstr/.cache`** (review F4): the reason was not written down.
- **Silicon:** nothing here ran on it. Flat mode puts no combiner program on the card, so the trace shows
  what DOOM 3 sends and what S2 classifies, not what the card would render.
