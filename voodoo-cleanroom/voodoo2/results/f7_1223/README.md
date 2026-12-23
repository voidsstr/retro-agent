# F7: x87 bodies for the unpacked colour layouts (mglx, Voodoo 2 lane, 2026-12-23)

Clean-room lane. mglx is our own MiniGL (`voodoo-cleanroom/minigl`, MIT). The target box is
`.243`: a Pentium P54C at 166 MHz, with no MMX, on Win98 SE.

**Host and Wine only. Nothing here ran on a P5.** No step of F7 contacted `.243` or any other fleet
box. The `.243` timing is prepared in `plan_243.md` and has not run. `.243` has been dark since
plan c's reboot step (`../mglx1223/README.md`, "Box state").

Tags:
- **[M]** measured: a test or a Wine run on this host, a count read from the built code or the
  trace, or a figure from plan c's run on `.243` (`../mglx1223/pkttime/`).
- **[I]** inferred: every clock from the P5 model (`minigl/tools/p5model.py`), every estimate,
  and every statement of why the P54C does something.

`WHY.md` has the full analysis. `MANIFEST.md` has every md5 and the command behind every file.

## 1. What F7 is

- mglx's step C writes Glide 2's CMDFIFO packets itself, through the transport our Glide 2 fork
  exports. Every vertex goes through an emitter body.
- `.243`'s Glide 2 (fork `e2706dd`, `glide2x.dll` `cff8df2d`) sends the vertex colour unpacked: R,
  G, B and A as four floats. Under it, Quake II demo1's packet vertices are 77.0 % the 10-word
  layout X Y R G B A Z Wb S0 T0 (paramMask 0x0000bc00), 21.8 % the 9-word lightmapped layout, and
  1.2 % a 5-word one [M] (`../pkttime1223/`).
- Before F7, only the packed 7- and 9-word layouts had x87 bodies (`emit_x87.S`). The 10-word
  layout went through the C body. On `.243` the C body cost 807.7 clocks a vertex, and emit_x87.S's
  9-word body 551.2 [M] (plan c, `../mglx1223/pkttime/243_time.txt`).
- Plan c's verdict on an unpacked x87 body was "PAYS - write" (`../mglx1223/README.md`).
- F7 is that item: x87 bodies for the unpacked layouts, the 10-word layout first. Every word must
  equal the C body's: the C body is the oracle. F7 also explains, by Agner Fog's P5 rules, why a
  vertex costs 550-800 clocks on the P5.

## 2. What was built

**Three bodies in `minigl/src/emit_x87u.S` (new, MIT):**

| body | layout | words a vertex | the words |
|---|---|---|---|
| `mgl_pkt_x87_10` | 0x0000bc00 | 10 | X Y R G B A Z Wb S0 T0 |
| `mgl_pkt_x87_a9` | 0x0002b800 | 9 | X Y A Z Wb S0 T0 S1 T1 |
| `mgl_pkt_x87_a7` | 0x0000b800 | 7 | X Y A Z Wb S0 T0 |

- **The contract is emit_x87.S's** [M]: cdecl; EBX, ESI, EDI and EBP preserved; called at PC24,
  round to nearest, all exceptions masked; the control word never read or written; the x87 stack
  empty on entry and on exit; nothing called. `audit.py` checks the object as it checks
  emit_x87.S's.
- **The transform is emit_x87.S's**, operation for operation. Only the colour differs:
  - `x87_10` copies the four colour floats as bits;
  - `a9` and `a7` copy the alpha float's bits. emit_x87.S computes, clamps and packs a colour word,
    and these layouts then mask it away.
- **Each vertex is built in a stage record on the stack.** A record reaches the FIFO only after
  its vertex and its triangle are accepted. Since the review, the record is drained two words at a
  time, in clocks where x87 work waits.
- **Opt-in.** `emit_pkt.c`'s `pk_choose` sends a layout to these bodies only under
  `MGLX_EMIT=asmu`. The default and `MGLX_EMIT=asm` run the bodies they ran before and write the
  same words [M].
- Under `asmu`, a flat-shaded GL_TRIANGLES batch whose every triangle has one colour is sent as
  smooth (`pk_tris_uniform`). The words are the same [M]. Quake II's particles are such batches.
- Without `emit_x87u.S` in `src/`, `emit_pkt.c` compiles to the same object, byte for byte, as
  HEAD 410d521d's (`host/x87u0_vs_head.txt`, md5 `0ee5a8ff` all three ways) [M].
- The 5-word layout (0x0000a000, the HUD) gets no body. Its batches are GL_QUADS, which no asm body
  takes, and on `.243` it costs 0.4 % of the reference frame [M].
- Size [M]: `emit_x87u.S.o` .text is 10,640 bytes, 9,648 of code and 992 of NOP fill (section 7,
  finding 7).

**Around the bodies:**
- `mgl_pkt.h`: `MGL_PKT_ASM_10`; the prep's layout word and its TMU 1 flag for layout 10.
- `Makefile`: `MGL_EMIT_X87U=1` when `src/emit_x87u.S` is built, with its own stamp.
- `audit.py`: `emit_x87u.S` is a hot file and an asm-body file.
- `tools/pkttime/pkttime.c`: pass UX (`MGLX_EMIT=asmu`), and the modes `checku`, `timeu` and
  `traceu`.
- `tools/pkttime/build.sh`: links `emit_x87u.S.o` when the tree has it.
- `tools/pkttime/run243.py`: `--ux`.
- `tools/pktcost.py`: reads pass UX, prints what the bodies save, and counts FIFO words with
  `FifoStores`. `tools/p5model.py`: lets that counter follow state across instructions.

**Binaries (not in git), in `minigl/out/pkttime_f7r/`:** `pkttime.exe` `ec926a6d` (53,248 bytes)
and `mglx.dll` `d564843a` (145,408 bytes, git `410d521d+`). A rebuild into a scratch folder at the
same HEAD gave the same md5 for both, for the recorder and for the objects [M]. mglx.dll's md5
changes with the git hash, which `log.c` prints; pkttime.exe does not link `log.c`.

## 3. The equivalence proof [M]

**Host harness** (`tests/python/test_mglx_f7_bodies.py`; `host/harness.txt`). The DLL's objects,
built by mingw with the DLL's flags, run as x87 code on this host at PC24.
- demo1's 19,160 recorded calls are replayed through `mgl_emit_pkt` under `MGLX_EMIT=c`, `asmu`,
  `ASMU`, `asm` and unset. 12 hand-built batches pin the dispatch rule. All five passes end the
  same way; this is `asmu`'s line:

      PASS env=asmu attached=1 batches=19160 abi_bad=0 outside_bad=0 res_bad=0 words_bad=0 disp_bad=0 rec_bad=0 words=850640 pkts=14192 verts=85445 refused=8096 culled=20431 ...

- Under `asmu`, `x87_10` ran 17,612 times and `a9` 5,437 times. `a7` never runs on demo1: its 12
  sky calls are GL_QUADS. Only the edge cases prove it.
- 3,445 edge cases call each body next to the C body: its k, its words, guard words past them,
  its cursor and the ABI. They cover the near bound, every reason the C body rejects a vertex,
  kmax 1 to 15, culls either way round, colours from 0 to past 255 (NaNs and infinities included,
  copied as bits), and texture products that are exact PC24 ties:

      EDGE cases=3445 bad=0 gbad=0

- Six mutants of `emit_x87u.S` (`host/mutants.txt`) are each caught: 1,140, 1,094, 599, 219, 510
  and 41 edge cases wrong. The `c`, default and `asm` passes stay at 0 for all six. Two of the
  mutants put back faults of the first build, which only the edge cases found.
- pytest, rerun for this README: `19 passed in 4.20s`.

**Under Wine** (docker `retro-wine-gl:bookworm`; `wine/checku.txt`, `wine/traceu.txt`).
pkttime's `checku` runs the four plain passes and pass UX over the recording. It hashes every
call's words and compares them across passes and with the recorded returns and counts:

    pass UX emit=asmu colour=unpacked calls=19160 refused=8096 vertices=85445 packets=14192 fifo_words=850640 culled=20431 ...
    check recorded_ret_mismatch=0 recorded_count_mismatch=0 passes_disagree=0 words_differ=0 makeroom_inside_a_call=0 bang_lines=0 first_bad_batch=-1 verdict=PASS
    END

`traceu` single-steps every 50th call:

    trace calls=1920 steps=5102558 every=50 child_exit=0 seconds=372 index=Z:\w\demo1u.trace.idx verdict=PASS

## 4. Why a vertex costs 550-800 clocks

**What pkttime's number is [M].** For each call, pkttime keeps the fastest of its repeats. For a
layout, it sums those over every call, refused and all-culled calls included, and divides by the
vertices written. So the figure spreads three costs over the vertices: calls that are refused,
calls that write no packet, and the per-call work of the calls that do.

**The model [I].** `p5model.py` applies the P5's published timing rules (Intel's tables, Agner
Fog's P5 notes) to the real instruction stream, traced every 50th call. It is arithmetic, not a
timing. Its split, in model clocks a vertex written (`model/split.txt`):

| layout, body | all in | refused calls | no-packet calls | per-call share | per vertex |
|---|---|---|---|---|---|
| 10 words, C | 681.6 | 19.4 (2.9 %) | 99.1 (14.5 %) | 97 | 466 |
| 9 words, emit_x87.S `x87_9` | 496.6 | 117.3 (23.6 %) | 0 | 100 | 279 |
| 10 words, F7 `x87_10` | 346.0 | 8.6 (2.5 %) | 64.4 (18.6 %) | 84 | 189 |
| 9 words, F7 `a9` | 445.1 | 109.9 (24.7 %) | 0 | 99 | 236 |

**The 10-word C path, 807.7 on `.243`.** About 17 % goes on calls that send nothing and about 14 %
on per-call work. The rest is the vertex, about 454-466 model clocks [I]:
- `mgl_xform`, 209: a separate pass, limited by latency. FMUL and FADD results take 3 clocks, and
  gcc's x87 code has too few independent chains to cover them: 62 of the 209 are FP stalls, and
  FXCH pairs 7 times in 18. The 19-clock FDIV is mostly waited out.
- `pk_put`, 168: a loop over the 10 words. That is 161 instructions and 35 branches, 10 of them
  mispredicted (31 clocks), and 10 AGIs. The colour switch's indirect jump goes to a different case
  for each colour word, and the P5 predicts an indirect jump to its last target.
- `pk_vok` 37, `pk_body_c` 34, `mgl_emit_pkt` 8.

**emit_x87.S's 9-word body, 551.2 on `.243`.** By the model: 24 % refused calls (42 % of this
layout's calls are refused, and step B redoes them), 20 % per-call work (a call that emits writes
about 4.6 vertices), and 56 % the vertex, about 279 model clocks. About 31 of the 206 clocks of
its straight line pack a colour word this layout throws away [I].

**The model against `.243` [M/I].**
- Per layout, `.243` [M] measured 10-19 % above this build's model [I].
- The traced sample has more vertices a call than the recording. Summed over the recording's own
  calls, the 7-, 9- and 10-word rows sit 10-15 % above the model (`model/reweight.txt`).
- The rest is not explained. Prefixes add at most about 5 clocks a vertex (`model/prefix.txt`).
  Data misses are not in pkttime's measurement, which keeps the fastest warm repeat.
- The code cache does not explain the C path's gap: in the exe `.243` ran, the model gives the
  10-word C path 0.2 reloads a call (`model/icache_planc.txt`). What a miss costs on `.243` was
  never measured.

## 5. The per-body estimate and the frame [I]

The model's figures over the recording, times the factors the existing x87 bodies measured on
`.243`: `x87_7`'s 1.116 (low), `x87_9`'s 1.128 (central) and `x87_9`'s packed pass 1.153 (high).
Made by `tools/frame.py` into `model/frame.txt`, against plan c's `cost243.json`.

| body | model, recording | predicted on `.243` | today on `.243` [M] |
|---|---|---|---|
| `x87_10` | 362.7 | 405-418 | 807.7, the C body: 0.50-0.52 of it |
| `a9` | 437.8 | 489-505 | 551.2, `x87_9`: 0.89-0.92 of it |
| `a7` | - | no rate: demo1 never sends it | - (its straight line is 141 model clocks, `x87_7`'s 184 [I]) |

**Per frame.** That is each layout's rate times its vertices in the `q2pkt-u` mix: 2,907.1
ten-word, 824.7 nine-word and 44.0 five-word vertices a frame, the last at its measured 545.0. The
reference frame is 3dfx's MiniGL 1.48 on `.243`: 5,496,689 clocks, 30.2 fps [M].

| | emitter clocks a frame | against the reference frame |
|---|---|---|
| as built, `cost243.json` [M] | 2,826,631 | 51.4 % of it |
| `asmu`, low | 1,603,614 | saves 22.3 % |
| `asmu`, central | 1,620,600 | saves 21.9 % |
| `asmu`, high | 1,655,986 | saves 21.3 % |

- `x87_10` saves 1.13-1.17M clocks a frame (20.6-21.3 %), `a9` 38,000-52,000 (0.7-0.9 %).
- pkttime has no FIFO bus. The model puts `x87_10`'s write-buffer wait at 25.1 clocks a vertex,
  the C path's at 0 and both 9-word x87 bodies' at 33.0. All of it is the flush at the end of a
  packet. Under `asmu` that is about 73,000 clocks a frame more, 1.33 % of the reference frame.
  In game the saving would be about 20.0-20.9 %.
- Plan c's speed gate keeps mglx as a whole under about 2.53M clocks a frame. The emitter at
  1.60-1.66M would leave 0.87-0.93M for the rest of mglx, which the plan puts at 0.55-0.8M. As
  built, the emitter alone (2.83M) is over the bar.
- Also left out: cold input (plan c's first runs cost 21-29 % more [M]) and step B's cost for
  refused calls.

## 6. The `.243` plan (prepared, NOT RUN)

`plan_243.md` has it in full. From `voodoo-cleanroom/minigl`:

    python3 tools/pkttime/run243.py out/pkttime_f7r --ux --host 192.168.1.243 --reps 5 --wait 150
    python3 tools/pkttime/run243.py out/pkttime_f7r --go --ux --host 192.168.1.243 --reps 5 --wait 150

- The first line is the dry run. It contacts nothing and prints the 12 steps in `plan/dryrun.txt`
  (rerun: the same bytes).
- The second uploads `pkttime.exe` (`ec926a6d`) and the recording (`e18f7e4a`) in 1 MiB pieces,
  launches `RUN.BAT` (`checku`, then `timeu` with 5 repeats), waits 150 s, fetches the reports and
  deletes every file. It sends no EXEC and no reboot, and with `--ux` no PROCKILL.
- **Before it:** a person brings `.243` back and can reach it during the run. run243 takes a
  30-minute deployhold.
- **The pass rule:**
  - A: run243 exits 0 (the nonce, the recording's md5, `family=5`, both u modes, a `pass UX` line).
  - B: `CHECK.TXT` reads `passes_disagree=0 words_differ=0 first_bad_batch=-1`. That is the words
    checked on the P54C itself.
  - C.1: the 10-word UX rate is at least 82 clocks below UA's. That is 3 % of the frame (56.7 a
    vertex) plus the 25.1 bus allowance. Predicted: 390-403 below.
  - C.2: `a9` is below `x87_9`. If not, the 9-word layout keeps `x87_9` under `asmu`.
  - C.3: pktcost's asmu line says at least 4.4 % (3.0 plus the 1.33 points of bus). Predicted:
    21.3-22.3 %.
  - D: the predicted bands, recorded but not judged.
- `MGLX_EMIT=asmu` stays opt-in until this has run and passed. A game run of mglx on `.243` comes
  before any change of the default.

## 7. The review: 12 findings, and what changed

Two reviews ran the same day: one for correctness (verdict pass, 2 findings) and one for the P5
(verdict fix, 10 findings). Each finding was checked against the code, the tests or the model
before anything changed. **All 12 were right.** The evidence as reviewed is kept in
`before_review/`.

| # | finding | severity | what it said | checked | what changed |
|---|---|---|---|---|---|
| 1 | `corr-h1-lim-mutant-survives` | nit | No edge case could tell TMU 1's R8 limit from TMU 0's in `_h1`, the TMU 1 check of the one-TMU bodies. A mutant using TMU 0's limit passed all 3,325 cases. | Right. That mutant still passes those 3,325 (`EDGE cases=3325 bad=0 gbad=0`). Nothing reachable was wrong: `mgl_emit_pkt` never gives a body two different limits. | 120 cases with R8 textures on TMU 1 only, 40 a body. The mutant now fails 41 cases, all in `x87_10` and `a7`. `a9` tests S1 and T1 in its main path. |
| 2 | `corr-stale-asmid-comment` | nit | The comment on `PkLayout.asm_id` named only the 7- and 9-word ids. | Right. Only the comment: `emit_pkt.c.o` is `ad340f2e` before and after. | The comment names `_10` and says only `asmu` acts on it. |
| 3 | `p5-run243-prockills-console-chat` | major | run243 PROCKILLed `RETRO_CHAT.EXE`. It is a console program, and on Win98 that orphans its DOS VM (`WINOA386.MOD`); Windows then will not shut down. | Right. The agent stopped killing it in 1.85.4 for this reason. `.243` had such an orphan at 06:50, before the reboot it did not come back from; plan c calls the orphan a weak candidate for that. | With `--ux` the chat client is left running, and the log says so. No PROCKILL. Without `--ux`, plan c's behaviour is unchanged (section 10). |
| 4 | `p5-giveup-releases-hold` | minor | With no `DONE.TXT` after the last wait, run243 restarted the chat client and released its hold while pkttime might still be running. | Right. | On that path it logs one WINLIST and one PROCLIST, closes and kills nothing, starts nothing, and keeps the hold for 720 minutes, the longest deployhold gives. A person releases it. |
| 5 | `p5-gate-ignores-bus` | minor | C.1 and C.3 judged pkttime rates, which have no FIFO bus, and only the asm body pays the flush's wait. | Right: the model gives `x87_10` 25.1 a vertex and the C path 0. | C.1's bar is 82 (56.7 + 25.1). C.3 needs at least 4.4 %. |
| 6 | `p5-drain-not-in-wait-slots` | minor | The comment said the drain sat in x87 wait clocks. The model said each word was a load and a dependent store that cannot pair, about 18 clocks a vertex. | Right. | Two loads, then two stores, placed where x87 work waits. With finding 8, the straight line went 159 → 142 clocks (`x87_10`), 175 → 162 (`a9`) and 152 → 141 (`a7`) [I]. Six vertices back to back still show no bus stall. |
| 7 | `p5-a9-c2-placement` | minor | `a9` shared code-cache sets with `mgl_emit_pkt` and `pk_prep_for`: 5.9 reloads a call against `x87_9`'s 0.5. C.2 could then fail for where the linker put it. | Right, by `tools/icache.py`. | 6 lines of NOP fill before `x87_10` and 25 before `a9`: 0 reloads a call for both, in pkttime.exe and in mglx.dll [I]. The margin is about one line (`model/fillsearch.txt`). |
| 8 | `p5-unpaired-fxch` | nit | Two FXCHs each vertex came after an integer store and an FSTP, where FXCH cannot pair. | Right. | The reviewer's rewrites: two `faddp` into the right slot, and the side planes stored in stack order. The words are the same. |
| 9 | `p5-flush-remedy-overstated` | nit | WHY said spacing the stores or draining two records a vertex would remove the bus. The stall is all in the exit flush, and neither reaches most of it. | Right: TRIS packets wait 178 bus clocks a packet and strip and fan packets 161, all in the flush (`model/flush.txt`). | Text only. `WHY.md` section 7 now says well under half can be recovered that way. |
| 10 | `p5-bus-per-word-counts-sink` | nit | pktcost counted the drain into the stack sink as FIFO words: 28,400 stores against 15,580 words written. | Right. | `pktcost.FifoStores` follows where EDI points. bus/wd reads 2.51 (`x87_10`) and 3.67 (the 9-word bodies), not 1.38 and 1.98. The bus clocks a vertex did not change. |
| 11 | `p5-loop-glue` | nit | Frame-slot read-modify-writes in the loops (`decl F_POS`, 3 clocks), and the vertex's `jmp *F_RET` mispredicted 0.62 times a vertex. | Right. | Partly. The TRIS loop compares a pointer with an end pointer instead of decrementing memory. The `F_RET` mispredict stays: one vertex copy per call site would add code that runs cold in game. It is about 6,000 clocks a frame (`WHY.md` section 7). The other per-triangle read-modify-writes stay too. |
| 12 | `p5-low-factor` | nit | The bands' low edge used the C 9-word row's factor (1.103), not an x87 body's. | Right. | The low factor is `x87_7`'s 1.116. |

The bands moved from 428-447 to 405-418 (`x87_10`) and from 500-523 to 489-505 (`a9`). Part of
that is the code changes and part is finding 12.

## 8. Tests run for this README

Each was run after the last change to any source, with its exit code 0. The last lines:

- `tests/python/test_mglx_f7_bodies.py` (new; 15 tests, 19 items): `19 passed in 4.20s`.
- Every mglx Python test file (`test_minigl_build`, `_x87_emit`, `_x87_xform`, `_probe`, `_wine`,
  `_pkttime` and `test_mglx_f7_bodies`): `177 passed, 6 skipped in 38.52s`. The six skips are the
  opt-in Wine and docker runs (`MGLPROBE_WINE`, `MGLX_WINE`, `MGLX_Q2WINE`, `MGLX_Q2PKT` twice,
  `MGLX_PKTTIME_OUT`), and each one names itself.
- `test_minigl_pkttime.py` and `test_mglx_f7_bodies.py` with
  `MGLX_PKTTIME_OUT=minigl/out/pkttime_f7r`, which checks this build's Wine reports:
  `40 passed in 6.86s`.
- 16 other Python test files that read mglx's files (`test_g2rec`, `test_g2rec_xport`,
  `test_glquake_win9x_bench`, `test_mglspy`, `test_pktdiff`, `test_q2_renderer_once`,
  `test_shotmatch`, `test_stage_win9x`, `test_v2_gate`, `test_v2_gate_stepb`, `test_v2run_gl_dll`,
  `test_v2run_hl`, `test_v2run_proves_its_driver`, `test_v56k_bench`,
  `test_voodoo2_cmd_transport`, `test_voodoo2_fiforate`): `943 passed, 2 skipped in 42.08s`. Both
  skips are `test_voodoo2_fiforate.py`'s check of a `voodoo2/out` built from another fork tree.
- The 17 native tests of mglx and the transport (`tests/native/test_minigl_*.c`,
  `test_g2rec_xport.c`), built as `tests/run_all.sh` builds them: all exit 0, for example
  `-- test_minigl_packet: 23/23 tests passed --` and `test_g2rec_xport: 79 passed, 0 failed`.
- `test_minigl_build.py` again, after the last edit to mglx's `README.md` and `CHANGELOG.md`. It
  reads the README's table of who writes what, and checks every file in `minigl/` for GPL text:
  `52 passed in 7.49s`.
- Not run here: the whole `tests/run_all.sh`. Other jobs have work in progress in this worktree.

## 9. Files

**Sources** (relative to the repo root; untracked = new):
- `voodoo-cleanroom/minigl/src/emit_x87u.S` (new), `src/emit_pkt.c`, `src/mgl_pkt.h`, `Makefile`,
  `audit.py`
- `voodoo-cleanroom/minigl/tools/pkttime/pkttime.c`, `tools/pkttime/build.sh`,
  `tools/pkttime/run243.py`, `tools/pktcost.py`, `tools/p5model.py`
- `voodoo-cleanroom/minigl/README.md`, `tools/README.md`, `CHANGELOG.md`
- `tests/python/test_mglx_f7_bodies.py` (new)

**This folder:**

| path | what it is |
|---|---|
| `README.md` | this overview and the review record |
| `WHY.md` | the analysis: what was built, equivalence, the 550-800 clocks, the model against `.243`, the estimates, what is left |
| `plan_243.md` | the `.243` run: preconditions, invocation, what it touches, the pass rule |
| `MANIFEST.md` | every md5, the build line, the command behind every file |
| `host/` | the host harness's lines, the mutants, the object comparison |
| `model/` | the P5 model's outputs (`p5u`, `split`, `reweight`, `frame`, `icache`, `fillsearch`, `flush`, ...) |
| `wine/` | the Wine runs (`checku`, `traceu`, pinned `timeu` and `time`, one unpinned `timeu`) and the docker scripts |
| `plan/` | the dry run and the `RUN.BAT` it would upload |
| `tools/` | the analysis scripts, MIT, each with a usage line |
| `before_review/` | the evidence as it was reviewed, unchanged; its `MANIFEST.md` has a header saying what has changed since |

**Binaries, not in git:** `voodoo-cleanroom/minigl/out/pkttime_f7r/` (gitignored), each with a hard
link named by its md5's first 8 hex digits. `out/pkttime_f7` is the build as reviewed; do not time
it.

## 10. Unproven

- **Nothing here ran on a P5.** Every clock figure is the model's, scaled by factors measured on
  other bodies. The words are proven on the host and under Wine, not on the P54C.
- **`.243` is dark.** The plan needs a person to bring it back.
- The model sits 10-15 % below `.243` for the existing bodies, and that gap is not explained. The
  factors may not carry over to the new bodies; plan D records whether they do.
- The fill that keeps the bodies out of the per-call code's cache sets has about one line of
  margin. Code added or removed ahead of the bodies in the link can undo it.
- The vertex's closing `jmp *F_RET` is still mispredicted 0.62 times a vertex, about 6,000 clocks
  a frame [I].
- The flush's bus wait, about 73,000 clocks a frame under `asmu`, is not in pkttime's figures, and
  most of it cannot be removed by draining faster [I].
- `a7` has no rate: demo1 never sends it.
- Wine is not a P5. Its ratios agree in direction only: `x87_10` is 0.68-0.69 of the C body there,
  against 0.50-0.52 predicted for `.243` (`WHY.md` section 6).
- F7 moved the code the default runs in mglx.dll. By the model the 10-word C path there reloads
  6.5 code lines a call, against 2.0 in plan c's build [I]. Its words are the same; its speed in
  game was not measured.
- Without `--ux`, run243 still stops and restarts the chat client, as plan c's run did.
  `test_minigl_pkttime.py` pins that behaviour, and that test is outside F7.
- `docs/v2-minigl-plan.md` (line 416, "Not written yet: F7") is outside F7's folders and still
  says F7 is not written.
