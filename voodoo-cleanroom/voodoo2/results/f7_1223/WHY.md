# F7: x87 bodies for the unpacked colour layouts, and why a vertex costs 550-800 clocks

Clean-room lane, Voodoo 2. The box is `.243`: a Pentium P54C at 166 MHz on Win98 SE. mglx is
`voodoo-cleanroom/minigl`, our own MIT MiniGL. This is plan item F7, 2026-12-23. It is the open item
plan c left: `../mglx1223/README.md` says the unpacked x87 body "PAYS - write" it.

**Host and Wine only. Nothing in this folder contacted a fleet box.** The `.243` timing is prepared
in `plan_243.md` and has not run.

**Reviewed the same day.** Two reviews returned 12 findings. All 12 were right, and this text
has their changes. `README.md` lists each finding and what changed. The evidence as it was
reviewed is kept unchanged in `before_review/`.

Tags:
- **[M]** measured. That means a test or a Wine run on this host, a count read from the built code
  or from the trace, or a figure from plan c's `.243` run (`../mglx1223/pkttime/`).
- **[I]** inferred. That covers every clock figure from `minigl/tools/p5model.py`, which applies
  the Pentium's published timing rules (Intel's tables and Agner Fog's P5 notes) to the real traced
  instruction stream; it is arithmetic, not a timing of a P54C. It also covers every estimate, and
  every statement of why the P54C does something.

## Summary

- **Built.** `minigl/src/emit_x87u.S` holds three bodies:

  | body | layout | words a vertex | the words |
  |---|---|---|---|
  | `_mgl_pkt_x87_10` | 0x0000bc00 | 10 | X Y R G B A Z Wb S0 T0 |
  | `_mgl_pkt_x87_a9` | 0x0002b800 | 9 | X Y A Z Wb S0 T0 S1 T1 |
  | `_mgl_pkt_x87_a7` | 0x0000b800 | 7 | X Y A Z Wb S0 T0 |

  They are wired into `pk_choose`, `pk_layout`'s asm id and `pk_prep_build`. They run only under
  `MGLX_EMIT=asmu` (opt-in). The default and `MGLX_EMIT=asm` are unchanged: the same bodies, and
  the same words [M]. The 5-word 0x0000a000 layout gets no body [I]. Its batches are 4-vertex
  GL_QUADS (the HUD) [M], its vertices 0.8 % of demo1's and its cost 0.4 % of the reference
  frame, and a body for it would also need the QUADS form, which no asm body has.
- **Equivalence [M].**
  - Every word, return and cursor field matches the C body's on demo1's 19,160 recorded calls, in
    five `MGLX_EMIT` environments, and on 3,445 edge cases.
  - pkttime's `checku` and `traceu` pass under Wine.
  - Six mutants each fail the test: three change one instruction, two put back the first build's
    two drain faults, and one makes the TMU 1 check use TMU 0's limit.
- **Why 550-800 [I] (the counts are [M]).** pkttime's figure is everything `mgl_emit_pkt` spends on a
  layout's calls, divided by the vertices those calls write. That includes calls that write
  nothing. The cost is not one transform:
  - **10-word C path.** 17 % goes on calls that send nothing, 14 % on per-call work, and the rest
    on the vertices themselves, about 460 model clocks each. Of that, `mgl_xform` takes 209,
    limited by floating-point latency, with the divide mostly waited out. `pk_put` takes 168: a
    loop over the 10 words whose branches the model mispredicts 10 times a vertex (31 clocks),
    with 10 AGIs.
  - **9-word x87 body.** 24 % goes on refused calls (42 % of the layout's calls are refused, and
    step B redoes them), and 20 % on per-call work, because a call that emits writes only about
    4.6 vertices. Its vertex loop is about 280.
- **The model's gap [M/I].** Plan c's "11-17 %" compared whole frames. Per layout, `.243`
  measured 10-19 % above this build's model. One correction brings the 7-, 9- and 10-word rows to
  10-15 %: the traced sample has more vertices a call than the recording. The 5-word rows stay
  16.5-18 % above, on 5 traced calls. The rest is not explained (section 4). It is not the code
  cache for the C path: in the exe `.243` ran, the model gives the 10-word C path almost no
  code-cache misses. (Before the review, this section read the code cache off F7's own build,
  which is not that exe.)
- **Predicted on `.243` [I].**

  | body | predicted, clocks a vertex | today on `.243` (plan c) |
  |---|---|---|
  | `x87_10` | 405-418 | 807.7 (the C body) |
  | `a9` | 489-505 | 551.2 (emit_x87.S's 9-word body) |

  The emitter's frame would cost about 1.60-1.66M clocks against 2.83M as built. That saves
  21.3-22.3 % of the reference frame (3dfx's MiniGL 1.48: 5,496,689 clocks, 30.2 fps). Like
  pkttime's figures, these leave out the FIFO's bus, which the model says would take back about
  1.3 points in game (section 5).
- **What the review changed in the code [I clocks, M words].** The drain now moves two words at a
  time in clocks where an x87 instruction waits, two FXCHs that could not pair are gone, and the
  TRIS loop compares a pointer. The straight line went from 159 to 142 clocks (`x87_10`), 175 to
  162 (`a9`) and 152 to 141 (`a7`). The words are the same.
- **Placement [I].** NOP fill, 6 lines before `x87_10` and 25 before `a9`, takes the model's
  code-cache reloads to 0 lines a call for both bodies, in pkttime.exe and in mglx.dll (`a9` had
  21.0 as first built and 5.9 after it was put ahead of `a7`; `x87_10` had 3.0). The fill is
  never run.
- **The default stays as it is** until `plan_243.md` has run on `.243` and passed.

## 1. What was built

**Dispatch [M] (`emit_pkt.c` `pk_choose`, under `MGLX_EMIT=asmu` only).**
- `MGL_PKT_ASM_10` goes to `x87_10`.
- `MGL_PKT_ASM_7` and `MGL_PKT_ASM_9` go to `a7` and `a9` when the layout's third word is
  `MGL_PKT_SRC_A` (the alpha float), and to emit_x87.S's `x87_7` and `x87_9` otherwise.
- All three apply only to a run with no flat colour (`MGL_PKT_FLAT_NONE`) and a form other than
  QUADS, the condition emit_x87.S's bodies already have.
- A flat-shaded GL_TRIANGLES batch whose every whole triangle has one colour is sent as smooth
  (`pk_tris_uniform`). The words are identical either way: `pk_put`'s colour slot only chooses
  where the colour comes from. Quake II's particles are such batches.
- Everything else goes where it went before.
- `pk_read_emit` accepts `asmu`. The log line names the emitter set.
- `pk_layout` sets the asm id `MGL_PKT_ASM_10` in every mode, but only `asmu` acts on it; the
  default and `asm` send that layout to the C body as before. The comment on `asm_id` now says so
  (it named only the 7- and 9-word ids before the review).
- Without `emit_x87u.S` in `src/` (`MGL_EMIT_X87U=0`), `emit_pkt.c` compiles to the same object,
  byte for byte, as HEAD 410d521d's `emit_pkt.c` (`host/x87u0_vs_head.txt`). The test checks
  that `MGL_EMIT_X87U=0` gives the same code as a build without the macro.

**The contract [M].** It is emit_x87.S's contract, unchanged:
- cdecl; EBX, ESI, EDI and EBP preserved;
- called at PC24 and round to nearest, with every exception masked;
- the control word never read or written, and the x87 stack empty on entry and on exit.

Rejected vertices, culls, `kmax`, strip parity and the cursor are handled exactly as the C body
handles them: each vertex is built in a stage record on the stack and drained only once it is
accepted. Calls outside the contract stop with nothing written. The transform is emit_x87.S's,
which follows `mgl_xform`'s operations. Section 2's tests are what show the words are the C
body's.

What is new is the colour:
- `x87_10` copies the slot's four colour floats as bits. They are 0..255 floats, so no clamp is
  applied.
- `a9` and `a7` copy the alpha float's bits. emit_x87.S's bodies compute four colour sums, clamp
  and pack them, and then mask the packed word away, because `P_AMASK` is 0 for these layouts.

**The vertex loop, as the review left it [M code, I clocks].**
- The record a vertex drains is moved two words at a time: two loads into EAX and EDX, then two
  stores. Each pair sits in clocks where an x87 instruction waits for a result or for the divide.
  As first built, each word was a load and then a store of the same register, and the two cannot
  pair (Agner Fog: the second instruction of a pair may not read a register the first one
  writes).
- Two FXCHs came right after an integer store and an `fstp`, where a P5 FXCH cannot pair. They are
  gone: two `faddp` now add into the right stack slot, and the side planes are stored in stack
  order. The planes are only ORed together, so the slot each one lands in does not matter.
- The TRIS loop compares its pointer with an end pointer on the stack. It used to decrement a
  counter in memory, a 3-clock read-modify-write each vertex.

Sizes [M]: `emit_x87u.S.o` .text is 10,640 bytes: 9,648 bytes of code for the three bodies, as
before the review, and 992 bytes of fill (31 lines; section 4). `emit_x87.S.o` is 7,312 and
`emit_pkt.c.o` 10,640.

**The straight line of one vertex [M counts, I clocks]** (`model/fastpath.txt`, `tools/fastpath.py`).
This is the path where the vertex is accepted, the previous record is drained, nothing is culled,
and the path ends at the indirect jump to the next step. It is timed warm by p5model.py's rules.

| body | instructions (x87 / integer) | pairs | clocks | FP stall | FXCH (paired free) | FDIV shadow / wait | loads / stores (FIFO) | branches |
|---|---|---|---|---|---|---|---|---|
| `x87_10` | 173 (88 / 85) | 52 | 142 | 3 | 15 (15) | 19 / 0 | 76 / 30 (10) | 10 |
| `a9` | 182 (96 / 86) | 51 | 162 | 9 | 15 (15) | 18 / 0 | 81 / 28 (9) | 12 |
| `a7` | 161 (88 / 73) | 45 | 141 | 7 (2 of them the divide) | 15 (15) | 16 / 2 | 70 / 24 (7) | 10 |
| emit_x87.S `x87_9` | 222 (116 / 106) | 54 | 206 | 10 | 23 (18) | 34 / 0 | 99 / 32 (9) | 16 |
| emit_x87.S `x87_7` | 200 (107 / 93) | 50 | 184 | 10 | 22 (18) | 34 / 0 | 88 / 28 (7) | 14 |

- Before the review: `x87_10` 175 instructions, 44 pairs, 159 clocks; `a9` 175 clocks; `a7` 152
  (`before_review/model/fastpath.txt`).
- `a7`'s divide is now 2 clocks short of covered. `x87_10` and `a9` still wait 0.
- Six vertices back to back, with every drain store a FIFO word at 7.56 clocks, take 852, 972
  and 846 clocks: the same as with no bus. No drain store waits for a write buffer
  (`model/backtoback.txt`, `tools/backtoback.py`).
- The sink path (a vertex with no record to drain) is as long and as fast as the drain path. Its
  stores go to the stack, not to the FIFO.
- `a9` does `x87_9`'s work minus the colour: 40 fewer instructions and 44 fewer clocks. 31 of
  those clocks were there before the review: the packed colour word 0x0002b800 throws away. The
  other 13 come from the review's changes to the drain and the FXCHs.

## 2. Equivalence

**Host harness [M]** (`host/harness.txt`; `tests/python/test_mglx_f7_bodies.py`).
- `emit_pkt.c`, `xform.c`, `emit_x87.S` and `emit_x87u.S` are built by i686-w64-mingw32-gcc with
  the DLL's CFLAGS, turned into ELF, and run as x87 code at PC24 on this host.
- All 19,160 recorded batches are replayed through `mgl_emit_pkt`. A further 12 hand-built
  batches pin the dispatch rule.
- This ran under `MGLX_EMIT` set to `c`, `asmu`, `ASMU`, `asm` and unset. Every pass gave
  `words_bad=0 abi_bad=0 outside_bad=0 res_bad=0 disp_bad=0 rec_bad=0` over 850,640 words,
  14,192 packets, 85,445 vertices, 8,096 refusals and 20,431 culls.
- Under `asmu`, `x87_10` ran 17,612 times for 13,600 batches, `a9` 5,437 times for 5,372 batches,
  and 188 batches stayed in C.
- Under the default and `asm`, no emit_x87u.S body ran: `x87_9` ran 5,437 times and 13,788
  batches went through C.

**Under Wine [M]** (`wine/checku.txt`, `wine/traceu.txt`).
- pkttime's `checku` runs the four plain passes and pass UX (`MGLX_EMIT=asmu`) over the
  recording.
- It hashes every call's words and compares them across passes and with the recorded returns and
  counts.
- Result: `recorded_ret_mismatch=0 recorded_count_mismatch=0 passes_disagree=0 words_differ=0
  verdict=PASS`.
- `traceu` (every 50th call single-stepped) also ends `verdict=PASS`, with 5,102,558 steps.

**Edge cases [M]** (part 2 of the test; `host/harness.txt` ECOUNT/EBODY/ECOLOUR). There are
3,445 cases with `bad=0 gbad=0`. Each one checks the C body's k, its words, nothing past them (the
guard words), its cursor and the ABI. The cases cover:
- w just above and below the near bound and W_MIN, and negative and denormal w;
- every reason the C body rejects a vertex: 5,370 outside the view, 90 with 1/w out of range, 676
  past the XY limit, 992 and 956 past the R8 limits of TMU 0 and TMU 1, and 3,298 and 2,074
  depths out of range;
- 2,237 reduced kmax, with kmax 1..15 for every body, and strips, fans and triangles with culls
  either way round;
- colours, for `x87_10`: exactly 0 (3,099), 1.0 (1,583) and 255.0 (1,626), plus infinities,
  quiet and signalling NaNs, denormals and negatives;
- texture coordinates at k + 0.5 texels, and products that are exact PC24 ties.
  `test_texture_products_that_tie_round_to_even_in_both_bodies` checks that the words hold the
  round-to-even result, and that rounding half up would have given another word;
- **added after the review:** 120 cases, 40 a body, with R8 textures on TMU 1 only (r8tmus = 2).
  There TMU 1 has a limit and TMU 0 has none, so the two limits differ. A TMU 1 coordinate is past
  or at the limit, or special. Before these, no case could tell the two limits apart.

**Mutants [M]** (`host/mutants.txt`). Each mutant is emit_x87u.S with one change. The run must
fail at the word the change spoils, and each one does. The counts below are edge cases and
batches, not words:

| mutant | edge cases wrong | demo1 batches wrong (asmu) | dispatch batches wrong |
|---|---|---|---|
| B read from G's slot | 1,094 | 7,338 | 5 |
| alpha read from B's slot | 1,140 | 0 | 2 |
| T1 scaled by S1's scale | 599 | 0 | 0 |
| the last drain pair after the XY test (a fault of the first build, put into today's drain) | 219 | 0 | 0 |
| ORTHO's rows never drain words 0 and 1 (the other fault of the first build) | 510 | 0 | 0 |
| `_h1`, the TMU 1 check of the one-TMU bodies (`x87_10`, `a7`), uses TMU 0's limit (from the review; `a9` tests S1 and T1 in its main path) | 41; 0 without the 120 new cases | 0 | 0 |

The `c`, `default` and `asm` passes stay at 0 for every mutant, because they never run these
bodies.

**What the recording cannot see [M].**
- Every 0x0002b800 slot carries b = a = 255.0, and TMU 1's two texture scales are equal. That is
  why a wrong alpha source or T1 scale passes demo1.
- No demo1 vertex is refused by the XY test or drawn ORTHO. The two faults of the first build
  were found by the edge cases alone.
- `mgl_emit_pkt` never gives a body two different R8 limits: `pk_setup` sets r8tmus to the mapped
  units, and a prep with no unit on TMU 0 is refused. So the `_h1` mutant gives the same words on
  every input mglx can produce [I]. The contract allows it, so the edge cases now test it.
- `a7` never runs on demo1: all 12 sky-box calls are GL_QUADS, outside every asm body. It is
  proven by the edge cases only.

## 3. Why a vertex costs 550-800 clocks

### 3.1 What pkttime's number is

For each call, pkttime keeps the fastest of its repeats [M]. For a layout, it sums those minima
over **every** call, refused and all-culled ones included, and divides by the vertices those calls
wrote (`../mglx1223/README.md`). The input is warm, and the FIFO is cached memory with no bus.

So the figure divides three costs by the vertices written:
- the calls `mgl_emit_pkt` refuses (returns 0, so step B redoes them);
- the calls that write no packet (every triangle culled);
- the calls that emit: a per-call share plus a cost for each vertex.

**[I]** The P5 model's split (`model/split.txt`, `tools/split.py`; every 50th call traced; model
clocks over the vertices written):

| layout, body | all in | refused calls | no-packet calls | per-call share | per vertex (marginal) |
|---|---|---|---|---|---|
| 10 words, C (as built) | 681.6 | 19.4 (2.9 %) | 99.1 (14.5 %) | 97 (918 a call) | 466 |
| 10 words, `x87_10` | 346.0 | 8.6 (2.5 %) | 64.4 (18.6 %) | 84 (790 a call) | 189 |
| 9 words, emit_x87.S `x87_9` (as built) | 496.6 | 117.3 (23.6 %) | 0 | 100 (460 a call) | 279 |
| 9 words, `a9` | 445.1 | 109.9 (24.7 %) | 0 | 99 (454 a call) | 236 |
| 9 words, C | 785.7 | 210.3 (26.8 %) | 0 | 108 (496 a call) | 467 |

Before the review, `x87_10` read 370.5 all in (207 a vertex) and `a9` 461.0 (249 a vertex)
(`before_review/model/split.txt`).

The 9-word layout is Quake II's lightmapped world, drawn as GL_POLYGON. Of the recording's 5,372
calls, 2,280 are refused [M]: each holds a vertex the emitter cannot send (one outside the view,
for instance [I]), and step B handles the polygon instead. A refused
call costs `x87_9` about 716 model clocks and C 1,348 (`model/reweight.txt`), and none of that
work is kept. The calls that emit write 4.6 vertices each in the traced sample, 4.7 in the
recording [M], so a per-call cost of about 460 is about 100 a vertex. Counting the refused calls
too, the layout's calls write 2.7 vertices each.

### 3.2 The C path, 10 words: where 682 model clocks go [I] (counts [M])

These are per vertex written, all in, over the 272 traced calls (`model/counts.json`, `tools/p5count.py`):

| function | clocks | instructions | pairs | AGI clk | x87 | FP stall clk | FXCH (paired) | FDIV (shadow / wait clk) | loads / stores (FIFO) | branches (taken, mispredicted = clk) |
|---|---|---|---|---|---|---|---|---|---|---|
| `mgl_xform` | 325.3 | 233.0 | 34.5 | 0.5 | 134.5 | 91.7 | 17.6 (7.4) | 1.3 (4.0 / 20.2) | 75.7 / 41.5 | 19.0 (13.1, 0.3 = 0.8) |
| `pk_put` | 167.8 | 161.5 | 49.5 | 10.0 | 0 | 0 | 0 | 0 | 50.0 / 15.0 (10) | 35.5 (18.0, 9.9 = 30.8) |
| `pk_vok` | 70.2 | 90.6 | 33.9 | 1.7 | 0 | 0 | 0 | 0 | 27.4 / 8.6 | 17.1 (5.1, 1.6 = 4.9) |
| `mgl_emit_pkt` | 50.5 | 52.7 | 16.5 | 4.0 | 0.9 | 0 | 0 | 0 | 18.4 / 10.1 | 10.5 (4.1, 0.6 = 2.1) |
| `pk_body_c` | 42.2 | 47.2 | 16.4 | 1.5 | 2.4 | 1.5 | 0.3 (0.3) | 0 | 12.2 / 9.9 | 10.2 (5.2, 0.6 = 2.0) |
| `pk_keep_t` | 25.6 | 24.4 | 7.4 | 0.5 | 8.8 | 4.8 | 1.7 (1.5) | 0 | 9.2 / 3.2 | 1.8 (1.2, 0.4 = 1.2) |
| **total** | **681.6** | **609.3** | **158.2** | **18.3** | **146.5** | **98.0** | **19.6 (9.2)** | **1.3 (4.0 / 20.2)** | **192.9 / 88.3 (10)** | **94.2 (46.8, 13.4 = 41.8)** |

The total breaks down as 681.6 = 451.1 issue clocks + 98.0 FP stall + 41.8 mispredicts + 18.3
AGIs + 72.3 for instructions longer than one clock. The 451.1 is the 609.3 instructions less the
158.2 that pair. The FP stall includes the 20.2 the first x87 instruction after each divide waits.

A fit of each function's clocks against the vertices written, over the traced calls that were
not refused (`slope_by_group` in `model/counts.json`), gives 454.3 a vertex:

| function | clocks | notes |
|---|---|---|
| `mgl_xform` | 208.8 | 147 instructions and 21 pairs; 62.4 FP stall, 14.2 of it after the divide |
| `pk_put` | 168.1 | 161 instructions for 10 words: 35 branches, 10 mispredicted (31.1 clk), 10 AGIs |
| `pk_vok` | 36.9 | |
| `pk_body_c` | 33.7 | |
| `mgl_emit_pkt` | 8.0 | |
| `pk_keep_t` | -1.2 | its cost goes with the call, not the vertex |

**Why [I], by the P5 rules:**
- **`mgl_xform` is limited by latency, not by issue.** It is a separate pass over the batch, one
  vertex at a time. FMUL and FADD results take 3 clocks, FMUL issues every 2, and gcc's x87 code
  has too few independent chains to cover that: 62 of its 209 clocks are FP stalls. FXCH pairs
  only 7 times in 18.
- **The perspective divide is not overlapped.** An FDIV takes 19 clocks at PC24. In `mgl_xform`
  about 3 of them are covered by other work and about 15 are waited (4.0 and 20.2 clocks a vertex
  written, over 1.35 divides a vertex written). The x87 bodies put 16-34 clocks of other work
  after each divide, so little or nothing waits for it.
- **`pk_put` is a loop over the words** (`emit_pkt.c`). A word from the vertex is one load. The four
  colour words go through a switch. Per vertex, the model mispredicts these
  (`model/branches.txt`):
  - the switch's indirect jump, 4 times in 4: the P54C predicts an indirect jump to its last target,
    and R, G, B and A each go to a different case;
  - the test that sends a word to the switch, 4 times in 10: its 2-bit counter takes two words to
    turn each time the words change from vertex to colour and back, so R, G, Z and Wb miss;
  - the loop's exit once, and `pk_put`'s return 0.9 times (the built code calls it from 20 places,
    and a strip's or a fan's calls come from different ones).

  That is 10 mispredicts, at 3 clocks each (4 in the V pipe). Each word also loads its source
  index and then uses it in an address; the model's 10 AGIs a vertex fit that pattern, one a word.
- **Every word is loaded twice and stored once** (its source index, its value), on top of
  `pk_vok`'s tests and `pk_keep_t`'s texture limit, each in its own function with its own loads
  of the run's state.

### 3.3 emit_x87.S's 9-word body as built: where 497 model clocks go [I] (counts [M])

These are per vertex written, all in, over the 107 traced calls:

| function | clocks | instructions | pairs | AGI clk | x87 | FP stall clk | FXCH (paired) | FDIV (shadow / wait clk) | loads / stores (FIFO) | branches (taken, mispredicted = clk) |
|---|---|---|---|---|---|---|---|---|---|---|
| `mgl_pkt_x87_9` | 340.4 | 356.9 | 90.8 | 2.2 | 148.9 | 17.4 | 28.0 (21.9) | 1.2 (41.4 / 0) | 156.4 / 57.4 (9.0) | 33.3 (9.0, 2.3 = 8.1) |
| `mgl_emit_pkt` | 127.6 | 130.7 | 44.3 | 10.7 | 1.9 | 0 | 0 | 0 | 49.9 / 19.3 | 29.5 (10.5, 1.9 = 7.1) |
| `pk_prep_for`, `pk_prep_build` | 28.7 | 31.2 | 10.3 | 0.5 | 0.2 | 0 | 0 | 0 | 16.3 / 3.2 | 7.9 (1.9, 0.1 = 0.5) |
| **total** | **496.7** | **518.8** | **145.4** | **13.3** | **151.0** | **17.4** | **28.0 (21.9)** | **1.2 (41.4 / 0)** | **222.6 / 79.9 (9.0)** | **70.7 (21.3, 4.4 = 15.7)** |

The total breaks down as 496.7 = 373.4 issue + 17.4 FP stall + 15.7 mispredicts + 13.3 AGIs +
76.8 longer instructions.

The FIFO column counts the stores that reach the FIFO [M]: 9.0 a vertex written, the 9 words of
each vertex sent. A vertex with no record before it drains into a sink on the stack instead
(EDI then points there); those stores stay in the cache and never use a write buffer. As first
written, the count took every store through EDI and read 16.6 a vertex, which made the bus's cost
a word look half what it is (review finding p5-bus-per-word-counts-sink; `pktcost.FifoStores` now
follows where EDI points). The bus clocks themselves did not change.

The body's own marginal is 272.9 a vertex, against 206 on its straight line. The difference is
work off the straight line:
- the triangle's cull test and its bookkeeping;
- the back-to-back flush of the records still undrained when a packet ends;
- the 5 % of input vertices that are never written.

`model/offpath.txt` measures this off-line work for the new bodies [M]. For `a9`, 73 of its 258
instructions a vertex written run off the straight line. The biggest parts are the end-of-packet
copy loop (about 16 instructions) and the cull test with its bookkeeping (about 15). For `x87_10`
it is 62 of 258, and its copy loop is about 9.

So, by the model's split (section 3.1), `x87_9`'s 551 clocks a vertex on `.243` [M] are about:
- 24 % refused calls;
- 20 % per-call work in the calls that emit: about 460 model clocks a call, spread over the 4.6
  vertices such a call writes;
- 56 % the vertices themselves, about 279 model clocks each. The model puts about 31 of the 206
  clocks of the straight line into packing a colour word that 0x0002b800 then throws away.

### 3.4 The new bodies, by the same counts [I] (counts [M])

| layout, body | all in | issue | FP stall | mispredict | AGI | longer instructions | instructions / pairs | loads / stores | branches |
|---|---|---|---|---|---|---|---|---|---|
| 10 w, `x87_10` (UX) | 346.0 | 269.2 | 10.5 | 9.4 | 5.8 | 51.0 | 386.6 / 117.4 | 167.3 / 68.1 | 41.2 |
| 9 w, `a9` (UX) | 445.1 | 330.2 | 16.2 | 15.0 | 13.3 | 70.3 | 472.0 / 141.8 | 201.4 / 75.1 | 67.0 |
| 9 w, `x87_9` (UA) | 496.7 | 373.4 | 17.4 | 15.7 | 13.3 | 76.8 | 518.8 / 145.4 | 222.6 / 79.9 | 70.7 |
| 9 w, C (UC) | 785.8 | 524.8 | 117.9 | 27.9 | 24.2 | 90.9 | 703.9 / 179.0 | 238.2 / 109.0 | 99.4 |
| 10 w, C (UA) | 681.6 | 451.1 | 98.0 | 41.8 | 18.3 | 72.3 | 609.3 / 158.2 | 192.9 / 88.3 | 94.2 |

- `x87_10` replaces `mgl_xform`, `pk_vok`, `pk_keep_t`, `pk_body_c` and `pk_put` with one pass.
  Its all-in cost is 51 % of the C path's (54 % before the review).
- `a9` changes only the vertex, by 52 model clocks a vertex (36 before the review). The refused
  calls and the per-call path cost what they did, so all in it is 90 % of `x87_9`.

## 4. Reconciling the model with `.243`

**[M] plan c's `.243` rates** (`../mglx1223/pkttime/243_time.txt`), against the model:
- "sample" is the traced every-50th call, as `model/p5u.txt` reports it.
- "recording" is the same model fitted per kind of call and summed over every call of the
  recording (`model/reweight.txt`, `tools/reweight.py`).

| pass, layout, body | `.243` [M] | model, sample [I] | factor | model, recording [I] | factor |
|---|---|---|---|---|---|
| UA 10 w, C | 807.7 | 681.6 | 1.185 | 710.9 | 1.136 |
| UC 10 w, C | 808.5 | 679.9 | 1.189 | 709.0 | 1.140 |
| PC 7 w packed, C | 793.3 | 673.3 | 1.178 | 702.5 | 1.129 |
| PA 7 w packed, `x87_7` (and C) | 594.7 | 519.9 | 1.144 | 532.7 | 1.116 |
| UA 9 w, `x87_9` | 551.2 | 496.7 | 1.110 | 488.8 | 1.128 |
| PA 9 w, `x87_9` | 562.3 | 495.7 | 1.134 | 487.8 | 1.153 |
| UC 9 w, C | 863.6 | 785.8 | 1.099 | 782.8 | 1.103 |
| PC 9 w, C | 863.0 | 786.0 | 1.098 | 783.0 | 1.102 |
| 5 w, C (4 passes) | 544.4-546.5 | 461.0-467.8 | 1.165-1.182 | the same (5 traced calls, the recording's 4.00 a call) | 1.165-1.182 |

Plan c's "11-17 % above the model" compared whole frames (`../mglx1223/README.md`): as built
2.83M against 2.43M, all C 3.09M against 2.64M, and packed 2.22M against 1.99M. That model is plan
c's own trace, with the 9-word body's bus term in. Per layout, against this build's trace, the
factors run from 1.098 to 1.189 [I].

**One correction.** The traced sample is not the recording [M]. For the 10-word layout it
averages 5.73 vertices written a call where the recording averages 5.17. So the C path's large
per-call and no-packet costs weigh less in the sample.

Summed over the recording's own calls (1,442 refused, 4,362 with no packet and 7,796 emitting),
the model's 10-word figures rise [I]:
- the C path from 681.6 to 710.9;
- `x87_10` from 346.0 to 362.7.

That closes about a quarter of the C path's gap: in pass UA, from 126 to 97 clocks a vertex [I].
After it, every 7-, 9- and 10-word row is 10-15 % above the model. The 5-word rows are 16.5-18 %
above, but that rests on 5 traced calls.

**What the model leaves out [I]** (`p5model.py` says so in its header): cache and TLB misses, the
data cache's bank conflicts, misaligned access, and prefetch and decode effects. The remaining
10-15 % is not identified. Three candidates were checked:

- **Prefixes: not the cause.**
  - By Agner Fog's P5 notes, a prefix byte costs a decode clock, and the 0F escape of anything
    but a near Jcc counts as one.
  - The traced code has no operand-size, segment or repeat prefix [M] (`model/prefix.txt`). Its
    0F instructions other than Jcc (`setcc`, `imul r,r/m`) number 0.75-4.8 a vertex written [M].
  - The model already charges `setcc` 2 clocks and `imul` 9, so at most about 5 clocks a vertex
    are missing here [I].
- **Data misses: not in the measurement.** pkttime repeats each call back to back and keeps the
  fastest run [M]. The input slots, the stack frame and the prepared state are warm by then, and
  pkttime reads the FIFO lines into the cache before each call (the P54C allocates a line only on
  a read miss). Cold input is a separate effect: plan c's first runs cost 21-29 % more [M].
- **The code cache: it does not explain the C path's gap [I].**
  - The P54C's code cache is 8 KB, 2-way, with 128 sets of 32-byte lines. `tools/icache.py` runs
    each traced call's instruction addresses through that cache twice and counts the second run's
    misses: lines that cannot all stay because three or more share a set.
  - In the exe `.243` ran, plan c's (`model/icache_planc.txt`), the 10-word C path misses 0.2
    lines a call (0.03 a vertex written), the packed `x87_7` 0.2 (0.03), `x87_9` 5.0 (1.89) and the
    9-word C path 3.0 (1.15).
  - So the 10-word C path has the largest factor and almost no misses, and `x87_7` has no misses
    and a factor close to `x87_9`'s. At 10-20 clocks a line, `x87_9`'s misses would be 19-38
    clocks a vertex, more than the whole difference between its factor and `x87_7`'s. Either a
    miss costs less than that here, or other costs differ between the bodies. What a miss costs
    on `.243` was never measured.
  - **Corrected after the review.** This section first read these counts off F7's own build. That
    build is not the exe `.243` ran: it adds the new bodies to the link, which moves the code
    after them. There the C path missed 14.4 lines a call and `x87_9` 0.5, and the text called the
    code cache a plausible part of the C rows' gap. On plan c's exe that does not hold.
- **Not counted at all [I]:**
  - bank conflicts: the U and V pipes reading the same 4-byte bank in one clock, one clock each;
  - the BTB's real size and organisation: it holds 256 entries, and one traced call takes 37-84
    distinct branches [M] (`model/branches.txt`), so the count fits, but set conflicts were not
    modelled;
  - any FXCH or pairing condition beyond those the model applies.

**Where the new bodies sit in the code cache [I], and what changed.**
- As first built (`x87_10`, then `a7`, then `a9`), `a9`'s vertex loop fell in the same sets as
  `mgl_emit_pkt`'s and `pk_prep_for`'s per-call code: three lines to a set. The model reloaded
  21.0 lines a call (8.0 a vertex) against `x87_9`'s 0.5
  (`before_review/model/icache_before_reorder.txt`). Putting `a9` ahead of `a7` gave 5.9 a call,
  and `x87_10` had 3.0 (`before_review/model/icache.txt`).
- The review showed that moving `a9` 30 or 31 lines further gives 0 (finding p5-a9-c2-placement).
  A search over both gaps, on a scratch build of the reviewed code before any fill, found that
  5-7 lines before `x87_10`, with 30-31 in all before `a9`, give 0 for both. That build and its
  search were not kept. `emit_x87u.S` now has 6 lines of NOP fill before `x87_10` and 25 before
  `a9`. The model gives 0.0 lines a call for both bodies, in pkttime.exe and in mglx.dll
  (`model/icache.txt`). The fill is never run; `audit.py` accepts a one-byte NOP in a body (it
  refuses `int3` there).
- The same search on this build (`tools/fillsearch.py`, `model/fillsearch.txt`: up to 3 lines
  more or less in each gap) finds the same set: 0 for both bodies only at one line less or more
  before `x87_10` with 30-31 in all before `a9`. So the margin is about one line:
  - code that grows by one 32-byte line ahead of the bodies gives `a9` 0.03 lines a call; two
    lines give 0.25, and `x87_10` 0.04;
  - code that shrinks by two lines ahead of them gives `x87_10` 2.96 lines a call and `a9`
    2.78.
- The fill moves the code after it as well:
  - In pkttime.exe the model's C path now misses 0.0 lines a call (10- and 9-word) and 6.0
    (5-word), against 14.4, 15.9 and 13.0 before the fill. The next `.243` run times its UA and UC
    rows with this placement, not with plan c's.
  - In mglx.dll, the 10-word C path, which the default still runs in game, misses 6.5 lines a
    call. It was 2.0 in plan c's build and 28.4 as F7 was first built. `x87_9` there misses 0.5
    (5.9 in plan c's build) and the 5-word quads 16.0 (9.0). Over a frame of the mix that is about
    650 more line loads than plan c's build: 2,300 more for the 10-word C path, 1,700 fewer for
    `x87_9` and 80 more for the quads. At 10-20 clocks a line that is 0.1-0.2 % of the reference
    frame. In game the game's own code shares the cache, so this warm-repeat count is only a
    guide.
- The fill holds only while the objects keep their places and sizes in the link: the Makefile's
  `SRC` order, and pkttime's `build.sh`. Code added or removed before the bodies moves them. Run
  `tools/icache.py` again after such a change.

## 5. Per-body estimates for `.243` [I]

The model's figures over the recording are multiplied by the factors the existing **x87** bodies
measured, with no bus, as pkttime measures. The low factor is `x87_7`'s (1.116), the central one
is `x87_9`'s (1.128), and the high one is `x87_9`'s packed pass (1.153). Before the review the low
factor was the C 9-word row's (1.103), the lowest in the table but not an x87 body's (finding
p5-low-factor).

| body | model, recording | low | central | high | compared with, on `.243` [M] |
|---|---|---|---|---|---|
| `x87_10` | 362.7 | 405 | 409 | 418 | the C body, 807.7: 0.50-0.52 of it |
| `a9` | 437.8 | 489 | 494 | 505 | `x87_9`, 551.2: 0.89-0.92 of it |
| `a7` | - | - | - | - | never runs on demo1, so no rate; its straight line is 141 clocks against `x87_7`'s 184 |

Before the review: `x87_10` 428-447 and `a9` 500-523.

- **`a9` and the code cache.** Before the fill, `a9` had about 2 more code lines a vertex to
  reload than `x87_9`. At 10-20 clocks a line that could have taken most of its lead. With the
  fill the model gives `a9` 0 misses and `x87_9` 0.5 a call in the same pkttime.exe. If `.243` still measures `a9` at or above `x87_9`, the
  right step is to keep `x87_9` for that layout under `asmu`, not to change the body.
- **The emitter a frame.** That is each layout's rate times its vertices in the `q2pkt-u` mix
  (`../pkttime1223/mix.json`: 2,907.1 ten-word, 824.7 nine-word and 44.0 five-word vertices a
  frame), with the 5-word layout at its measured 545.0, against plan c's `cost243.json`
  (`model/frame.txt`, made by `tools/frame.py`):

  | | clocks a frame | share of the reference frame |
  |---|---|---|
  | as built [M] | 2,826,631 | 51.4 % |
  | `asmu`, low [I] | 1,603,614 | saves 22.3 % |
  | `asmu`, central [I] | 1,620,600 | saves 21.9 % |
  | `asmu`, high [I] | 1,655,986 | saves 21.3 % |

  By body, `x87_10` saves 1.13-1.17M clocks a frame (20.6-21.3 %) and `a9` 38,000-52,000
  (0.7-0.9 %).
- **Plan c's speed gate [I].** mglx as a whole must stay under about 2.53M clocks a frame. The
  emitter at 1.60-1.66M would leave 0.87-0.93M for the rest of mglx, which the plan puts at
  0.55-0.8M. On these numbers the base case could pass. As built, the emitter alone (2.83M) is
  over the bar, and plan c's estimate for x87 bodies everywhere (2.25M) left 0.28M.
- **Not in these figures:**
  - the CMDFIFO's bus. Plan c put it at 1.1-5.1 % of the frame from the words alone, the same
    for every body. The model does not charge every body the same [I]. The C path's FIFO stores
    are far enough apart for the write buffers to hide them: 0 clocks a vertex. `x87_10` waits
    25.1 a vertex and both 9-word x87 bodies 33.0 (`model/p5u.txt`, clk/v+bus less clk/v); the
    review's changes did not move these. All of it is the flush at the end of a packet (section 7).
    Under `asmu` that is about 73,000 clocks a frame more than as built, 1.3 % of the reference
    frame, all of it the 10-word layout's. In game, the saving would then be about 1.3 points less
    than these figures: about 20.0-20.9 %. `plan_243.md` sets its thresholds with this in;
  - cold input: first runs cost 21-29 % more;
  - step B's cost for refused calls.

## 6. Under Wine: a sanity ratio only

**The host is not a P5** [M]: an Intel Core Ultra 9 285K, family 6 model 198, with 8 P-cores and
16 E-cores. Its clocks say nothing about the P54C's.

pkttime `timeu` (3 reps a call) was run three times in docker `mglxf7-9`, pinned to P-core 6
(`wine/timeu_p6_*.txt`). The three runs agree within 1.9 % on every row. Clocks a vertex
written, from the second run (`wine/timeu_p6_1.txt`, the one `wine/tsc_wineu.txt` reads):

| layout | UA (as built) | UC (all C) | PA (packed) | PC | UX (`asmu`) |
|---|---|---|---|---|---|
| 10 w (7 w packed) | 83.9 | 83.8 | 73.7 | 85.1 | 56.9 |
| 9 w | 66.1 | 86.9 | 65.8 | 86.4 | 57.5 |
| 5 w | 46.3 | 45.2 | 45.2 | 45.0 | 44.9 |

| ratio | Wine [M] | `.243` prediction [I] |
|---|---|---|
| `x87_10` / C | 0.68-0.69 | 0.50-0.52 |
| `a9` / `x87_9` | 0.87-0.88 | 0.89-0.92 |
| `a9` / C | 0.66-0.67 | - |

The direction agrees. An out-of-order core with a modern branch predictor runs the C path far
better than a P5, so the ratios are not the same. The review's changes did not move the Wine
figures (UX 56.9 and 57.4 before them, `before_review/wine/`): such a core does not care whether a
load and a store pair.

**Unpinned runs [M].** This build's one unpinned run (`mglxf7-8`, `wine/unpinned/timeu.txt`)
read like the pinned ones: pass UA 79.7, UX 57.4. Before the review, unpinned runs read pass UA at 79.8 in one run and
116.8-116.9 in the next two, for the same code, while UX stayed at 56.5-57.1
(`before_review/wine/unpinned/`). The likeliest cause [I] is a process that started on an E-core
and was moved to a P-core later; the TSC counts at a fixed rate. That is why the pinned runs are
the ones used.

## 7. What the code can remove [I]

**Done in F7, under `asmu`:**
1. **The C path for the 10-word layout.** This removes:
   - the separate `mgl_xform` pass, limited by latency, with an un-overlapped divide;
   - `pk_put`'s word loop with its 10 mispredicts;
   - `pk_vok`, `pk_keep_t` and `pk_body_c`.

   In the model that is 711 → 363 a vertex over the recording (682 → 346 on the sample), about
   1.01M model clocks a frame.
2. **The colour packing a 9-word vertex throws away** (`a9`): 206 → 162 on the straight line
   with the paired drain, 51 a vertex all in over the recording (489 → 438; 52 on the sample).
3. **From the review:** the drain in the clocks where x87 work waits and the two FXCHs that could
   not pair take 17, 13 and 11 clocks off the three straight lines (159 → 142, 175 → 162,
   152 → 141). With the TRIS loop's pointer compare as well, `x87_10` and `a9` lose 25.3 and 15.7
   a vertex all in over the recording (24.5 and 15.8 on the sample;
   `before_review/model/reweight.txt`).
4. **The code-cache conflicts of the new bodies:** `a9` 21 → 5.9 → 0 lines a call, `x87_10`
   3.0 → 0, by placement alone.

**What is left, by its size in the model.** These are model clocks a frame under `asmu`: the
recording's calls (`model/reweight.txt`) with the fits of `model/split.txt`, scaled to the mix's
vertices. The bus row is the model's write-buffer estimate (`model/p5u.txt`, clk/v+bus less
clk/v), which pkttime cannot see. Only part of each cost can be removed.

| cost | model clocks a frame | share of the reference frame | what could remove some of it |
|---|---|---|---|
| per-call work of the 10-word calls that emit (664-790 a call) | 214,000-255,000 | 3.9-4.6 % | a shorter path through `mgl_emit_pkt` and `pk_prep_for` for a call in the state of the last one |
| 10-word calls that send nothing, every triangle culled (4,362 calls, about 1,198 each) | 216,000 | 3.9 % | transforming only x, y and w until a triangle survives the cull, and the rest after |
| the FIFO's bus in game (25.1 a 10-word vertex, 33.0 a 9-word one; not in pkttime's figures) | about 100,000 | 1.8 % | well under half of it (below) |
| refused 9-word calls (2,280 calls, about 671 each; step B then redoes them, at a cost pkttime does not see) | 87,000 | 1.6 % | handing the transformed vertices to step B, or deciding earlier that a polygon needs clipping |
| per-call work of the 9-word calls that emit (363-454 a call, over 4.7 vertices) | 64,000-80,000 | 1.2-1.5 % | as for the 10-word calls; or more than one polygon a call, which changes how mglx hands batches to step C |
| refused 10-word calls (1,442 calls, about 541 each) | 32,000 | 0.6 % | as for the 9-word ones |
| the vertex's closing indirect jump (`jmp *F_RET`), mispredicted 0.62 times a vertex written in `x87_10` | about 6,000 | 0.1 % | nothing cheap: one copy of the vertex code per call site adds code that runs cold in game |
| code-cache conflicts in what stays in C (in `mglx.dll`: the 10-word C path 6.5 lines a call, the 5-word quads 16) | not sized | - | placing the objects in the link, checked with `tools/icache.py` |
| the straight line's own stalls (`x87_10` 3 FP-stall clocks, `a9` 9, `a7` 7 of which 2 wait for the divide) | small | - | - |

**The bus is the flush, and most of it stays (review finding p5-flush-remedy-overstated).**
- The drain's stores inside the loop never wait (section 1). All of the stall is in the flush:
  when a packet ends, the records not yet drained go out back to back.
- Over the traced 10-word calls the model's 39,102 bus clocks split 11,020 for TRIS packets (62
  packets, 178 a packet) and 28,082 for strip and fan packets (174 packets, 161 a packet)
  [I; `model/flush.txt`: `tools/flush.py` runs `p5model` with and without
  `pktcost.FifoStores` and splits the calls by whether they ran the TRIS loop].
- A TRIS packet's last 3 records always go out together: a triangle is accepted only after its
  third vertex, so the drain rate cannot change that.
- Strip and fan packets average 4.4 vertices. Draining two records a vertex would cut their final
  backlog from 3 to 2 at 4 vertices, and to 1 only from 5. It would also put up to 20 words into
  a vertex of about 150 clocks, 151 bus clocks at 7.56 a word, which the model's "spread stores
  cost 0" cannot judge.
- So well under half of the bus row can be recovered this way. Before the review the table
  offered "spacing the stores between x87 work, or draining two records a vertex" as if either
  reached most of it; neither does.

## 8. Why the default is unchanged

The bodies write the C body's words on every input tested [M]. Their speed on a P54C, however, is
a prediction [I], and the gap in section 4 is not explained. `plan_243.md` measures it with
plan c's method and states the pass rule. `MGLX_EMIT=asmu` stays opt-in until that has run and
passed. Switching the default is then a small change in `pk_read_emit` or `pk_choose`, and
`tests/python/test_mglx_f7_bodies.py` and pkttime's `checku` already cover both settings. If
`.243` measures `a9` at or above `x87_9`, the 9-word layout keeps `x87_9` (section 5).

## 9. Limits

- `a7` has no rate and no recorded input. Only the edge cases prove it.
- 0x0000a000 has no body.
- pkttime's figures have no FIFO bus and no cold-cache cost.
- The model's clocks are estimates. Its code-cache counts are a model of an LRU cache, and what a
  miss costs on `.243` was not measured.
- The fill that gives the bodies 0 code-cache misses depends on where the linker puts them. It
  holds for this build's pkttime.exe and mglx.dll, with about one line to spare (section 4).
- pkttime.exe's code placement is not mglx.dll's. The emitter's own relative layout is the same in
  both; `mgl_xform`'s is not.
- F7 moves the code that the default runs in mglx.dll (section 4). Its words are the same; its
  speed in game was not measured.
- The `q2pkt-u` mix and the recording were made under Wine. The recording's 20 frames are not the
  mix's 688 (`../mglx1223/README.md`).

## 10. Files

`README.md` is the overview and the review record. The full index, the md5 sums and how to
rebuild every file are in `MANIFEST.md`.
