# mglx changelog

One entry per build that matters, newest first, each with its version (`mglx 0.1.N`), what
changed and what the runs showed (plan section 5.1). An entry for a build that ran on `.243`
gives the md5 of the `mglx.dll` that ran there. A build that did not reach `.243` says so in
its heading and gives no md5: its bytes carry HEAD's short hash (`+` while `minigl/` has
uncommitted changes), so every commit changes the md5, and only a DLL that ran on the box
pins one.

No build has reached `.243` yet.

## F7: x87 bodies for the unpacked colour layouts - 2026-12-23 - host and Wine only, NOT on `.243`, no build number yet

Built with `tools/pkttime/build.sh` (`make dll` inside it): `mglx 0.1.1`, 145,408 bytes, and
`audit.py` reads 368 exports, KERNEL32 15, USER32 5, GLIDE2X 39. No md5: nothing here ran on
`.243`. Evidence: `voodoo2/results/f7_1223/` (README.md, WHY.md, plan_243.md).

- **New: `src/emit_x87u.S`**, three bodies under emit_x87.S's contract: `mgl_pkt_x87_10` (X Y R
  G B A Z Wb S0 T0, the colour floats copied as bits), `mgl_pkt_x87_a9` and `mgl_pkt_x87_a7` (the
  9- and 7-word layouts whose colour word is the alpha float). **Opt-in:** `pk_choose` uses them
  only under `MGLX_EMIT=asmu`. The default and `asm` run what they ran before. Without
  `emit_x87u.S` in `src/`, `emit_pkt.c` compiles to the object HEAD `410d521d` gave.
- [V] Their words are the C body's on demo1's 19,160 recorded calls in five `MGLX_EMIT` settings,
  on 3,445 edge cases, and under Wine (pkttime `checku` and `traceu`, `verdict=PASS`). Six
  mutants are each caught.
- [I] By the P5 model and plan c's measured factors, the 10-word body would take 405-418 clocks
  a vertex on `.243` against the C body's 807.7, and the bodies would save 21.3-22.3 % of the
  reference frame (about 20.0-20.9 % once the FIFO bus is counted). A prediction, not a timing.
- Two reviews returned 12 findings, all right, all acted on (the README there lists them). The
  drain moves two words at a time in x87 wait clocks; two unpaired FXCHs are gone; the TRIS loop
  compares a pointer. NOP fill (6 lines before `x87_10`, 25 before `a9`) keeps the bodies' loops
  out of the per-call code's code-cache sets, by the model; it holds while the link order holds,
  and it moves the default's code in `mglx.dll` too. `run243.py --ux` leaves the chat client
  running and, if pkttime never finishes, keeps the box held.
- This replaces the "Open decision: the unpacked x87 body is NOT written" below. The decision to
  make `asmu` the default waits for `voodoo2/results/f7_1223/plan_243.md` to run on `.243`.
- Tests: `tests/python/test_mglx_f7_bodies.py` (new); `test_minigl_pkttime.py` still green.

## Review fixes, round 2 - 2026-12-23 - host and Wine only, NOT on `.243`, no build number yet

Built with `make dll` from a clean `minigl/` (the md5 the `.243` plans pin is in
`voodoo2/plans/*.json`; this entry names no md5 until a build has run on `.243`). The DLL's
code changed in one place: the probe below. The rest is the lane's tools and tests.

- **`MGLX_TRANSPORT=2`: the zero-packet probe** (review R1 4). mglx looks the transport up,
  calls it and checks it as step C does (ABI, size, every member), logs one line - `pkt: step
  B - MGLX_TRANSPORT=2 (probe): transport ABI 1, 44 bytes, flags .., serial .., paramMask ..,
  cullStripHdr .., vertexBytes .., fifoRoom .., fifoPtr .., CMDFIFO mode as step C needs;
  nothing written` - and stays at step B: `em.tp` stays 0, so no packet can be written.
  [V] `test_minigl_packet.c` (23 checks). Its plan is `voodoo2/plans/xport2_probe.json`, its
  verdict `voodoo2/tools/probejudge.py`. NOT RUN on `.243`.
- **The NULL-member test covers all eight members** (review R2 7): each of `fifoPtr`,
  `fifoRoom`, `cullStripHdr`, `paramMask`, `vertexBytes`, `stateSerial`, `makeRoom`, `forget`
  set to 0 in turn gives `!!! pkt: step B - the transport has a NULL member` and step B.
- **"Streams: SAME" above is the C triangle setup's.** The fork's oracle runs
  `_trisetup_nogradients` (C); `glide2x_v2.dll` uses the asm setup. [I] they agree packet for
  packet: not compared. An asm-against-C packet diff is a precondition of the first step C run
  (`voodoo2/gate.py`'s step C record, `asm_diff`).
- **`pkttime` names its run** (review R2 8): a fifth argument, a nonce (letters and digits, at
  most 16), and the recording's md5 (`tools/pkttime/pktmd5.h`, CRT-free; [V] equal to md5sum
  for every size 0 to 100,000 bytes) go into a `run nonce=.. recording_bytes=.. recording_md5=..`
  line in both reports. `run243.py` checks both and refuses a report from an earlier run.
- **`run243.py`** (review R2 8 and 4): uploads in 1 MiB chunks and joins them on the box
  (`copy /b`), checks each upload's size with DIRLIST, deletes the old reports first, refreshes
  its deployhold before every wait, stops `RETRO_CHAT.EXE` before the LAUNCH (PROCKILL, as
  `voodoo2/v2run.py` does) and starts it again in its `finally`.
- **The `.243` plans hold every mglx run at step B by the environment** (review R2 1):
  `MGLX_TRANSPORT=0` and `FX_V2_CMD_TRANSPORT=0` on every mglx cell, the probe aside; the
  step C plans are refused unless attended. That is the lane's (`voodoo2/README.md`).

## Step C under unpacked colour; pkttime - 2026-12-23 - host and Wine only, NOT on `.243`, no build number yet

Built with `make dll`, which does not bump `.buildnum`: `mglx 0.1.1`, 133,120 bytes, and
`audit.py` reads 368 exports, KERNEL32 15, USER32 5, GLIDE2X 39. No md5: nothing here ran on
`.243`. The DLL's code changed in one log line only. Since fork `3184842`/`e2706dd`, our Glide 2
sends the iterated colour unpacked (`GLIDE_PACKED_RGB=0`), and `.243` runs that build. This
entry measures what that does to step C.

- **The NULL transport's log line names all three causes.** They are: no window open,
  `SSTV2_CMDFIFO_NOHOLES` or `SSTV2_CMDFIFO_DIRECT` set (fork `9d82302` refuses unless the
  CMDFIFO mode is 0x300), or `FX_V2_CMD_TRANSPORT=0`. Before, it named NOHOLES only.
  `mgl_transport.h` says the same. `test_minigl_packet.c` and `test_minigl_build.py` pin the line.
- **g2rec's fake transport models the unpacked fork by default:** R, G, B and A are float
  words, and bit 28 is clear. `G2REC_XPORT_PACKED=1` gives the packed form. Its 768 layouts
  equal the fork's packet oracle in both forms. `voodoo2/tools/pktref_build.sh` builds the oracle
  in either form and writes nothing into the fork checkout.
- **The Wine harnesses use the unpacked form.** mglsmoke's new mode `pktu` draws over it; the
  scene's layout is then 10 words, and the C body writes it. `q2pkt.sh` runs unpacked by default
  (`Q2PKT_COLOUR=packed` for the other form) and writes the packet mix (`tools/pktcost.py mix`).
- **demo1's mix, unpacked** (q2pkt, frames 115-802):

  | layout | words | body | share of the vertices |
  |---|---|---|---|
  | X Y R G B A Z Wb S0 T0 | 10 | C | 77.0 % |
  | X Y A Z Wb S0 T0 S1 T1 | 9 | x87 | 21.8 % |
  | X Y Wb S0 T0 | 5 | C | 1.2 % |

  A frame holds 717.5 packets and 3776.1 vertices. Streams: SAME. Step B against step C: the
  9 known non-convex polygons differ, as in the packed form (XFAIL).
- **New: `tools/pkttime`, `tools/pktcost.py` and `tools/p5model.py`** (`tools/README.md`).
  `pkttime.exe` runs the DLL's own step C objects over recorded demo1 batches into memory,
  timed with RDTSC. It is P54C-safe, has no C runtime, and imports only Windows 95 names.
  Under Wine its checks PASS: the C and x87 bodies write the same words for all 19,160 batches.
- **By the P5 model, an x87 body for the 10-word layout would pay:** it saves 0.41M clocks a
  frame, 7.5 % of `.243`'s frame (the rule is 3 %). The model also puts the emitter as built at
  2.43M clocks a frame, against the plan's 0.90M for step C.
- **Open decision: the unpacked x87 body is NOT written.** Plan F7 says to measure on the P54C
  first. The model reads the 9-word body 34 % over its hand estimate. Plan (c),
  `tools/pkttime/run243.py`, times the bodies on `.243` (prepared, NOT RUN). Write the body if
  `pktcost.py cost` with `.243`'s rates says at least 3 %. Evidence:
  `voodoo2/results/pkttime1223/`.
- **Every `.243` mglx run must prove that it wrote no packet** (the lane's tools, not the DLL).
  `voodoo2/gate.py` refuses a batch whose mglx logs show a `pkt: step C` line or a nonzero pkt
  counter. It checks every `--other-batch` the same way, and `shotmatch.py --batch` refuses such
  a window; `--step-c` lifts both, for the attended step C plans only. `mglx_gate.json` now runs
  Kingpin's MiniGL 1.48 as arm M, reported and never judged. Prepared, NOT RUN: the
  `xport2_inert*.json` plans (judged by `voodoo2/tools/inertjudge.py` and `shotmatch.py`) and
  `run243.py`.
- Tests: `test_minigl_pkttime.py` (new); `test_minigl_wine.py` (`pktu`); `test_g2rec_xport.py`
  and `test_g2rec_xport.c` (both colour forms); `test_minigl_packet.c` and `test_minigl_build.py`
  (the NULL line); `test_v2_gate_stepb.py` (new: the packet proof, arm M, the inert judge).

## WP8 review fixes - 2026-12-23 - host and Wine only, NOT on `.243`, no build number yet

Built with `make dll`, which does not bump `.buildnum`: `mglx 0.1.1`, 133,120 bytes, and
`audit.py` reads 368 exports, KERNEL32 15, USER32 5, GLIDE2X 39. No md5: nothing here ran on
`.243`. The adversarial review of WP8 step C made nine findings outside the fork (`minigl/`,
its tests, the plan); each was checked against the code first, and each new check was shown
to fail on the old code, or on a broken copy, in a scratch copy of the tree.

- **The x87 loops' setup re-derived the run's state at every call (MEDIUM).** The matrix, the
  side planes in order, the W bounds and depth planes, the texture scales and slot offsets of
  the TMU map, the R8 limits, the colour word's masks and the flags were built into the stack
  frame by every call, about 1,100 a frame. They are now `mgl_pkt_prep` (`mgl_pkt.h`:
  `MglPktPrep`, 156 bytes), made by `emit_pkt.c` (`pk_prep_build`, the setup's derivation step
  for step) and kept by `pk_prep_for` until `mgl_fold` moves the new `c->xf_serial`, or the
  texture scales, the TMU map, the layout's words and sources or the R8 limits change (compared
  as values; `mgl_pkt_attach`/`detach` start again). The loops read it by absolute address (base
  relocations, as for the C code's globals) and keep only the call's own fields in the frame. A
  call's setup and exit went from 225-267 instructions to 97-116 (single-stepped in the host
  test), and the object's code from 9,504 bytes to 7,312, under the P54C's 8 KB code cache. In
  demo1 under Wine the block was made 23,553 times in 802 frames, 29 a frame; a kept one costs
  the C side about 60 instructions a batch to check, so the net is about 0.07-0.09M clocks a
  frame *(estimate)*. `MGLX_VALIDATE=1` makes it again at every batch and logs `!!! pkt:
  MGLX_VALIDATE: the asm's prepared state was stale` once if the kept one differed: the
  validated demo1 run logged none. New counter `pkt_preps` in the summary. Two parts of the
  review's fix were not taken, deliberately: the TRIS triangle count stays an integer division
  by 3 (a multiply) in the setup (once a call, about 70 such calls a frame; passing it would
  change `MglPktRun`), and the C body does not read the block - it stays the independent
  reference the loops are compared with word for word, and reading the block would make that
  test check the block against itself. Tests: `test_minigl_x87_emit.py` (31 probes of the key:
  made again exactly when an input changes, kept otherwise, a stale block caught under the
  validator; the setup's cost held to 120 instructions, which the old loops fail at 225-267;
  every batch of the parity test runs on a block made for it) and `test_minigl_matrix.c`
  (`mgl_fold` moves the serial). Caught in scratch copies: the texture scales left out of the
  key, the serial left out, an attach that kept the block, the validator's rebuild switched off,
  a wrong constant in the block (the parity test), and an `mgl_fold` that did not move the
  serial (`test_minigl_matrix`).
- **The colour clamp sent 0.0 and 255.0 to its stubs (LOW).** The fast path tested
  `bits - 1 < 255.0f's bits - 1`, so exactly 0.0 and exactly 255.0 - which pack right through
  the sums - took the out-of-line stubs. In demo1 every 9-word vertex (567,365 of 567,365) had
  alpha 255, and 72 % of the 7-word ones: each such channel paid the stub, a cost the clock
  estimates never counted (about 0.02-0.03M clocks a frame). The test is now `bits < 255.0f's
  bits + 1` and the stubs decide by the sign; the 4 `DECL`s are gone from each vertex (200 and
  222 instructions, from 204 and 226). Test: a channel of exactly 0 or 255 now costs what one
  inside the range costs (235 traced calls), and one outside still pays the stubs (131 of
  them); the old clamp fails it by 16-96 instructions a call. The words are unchanged (the
  parity test, and demo1's packet streams).
- **Nothing checked that the loops spread their stores (MEDIUM).** WP13 measured why it
  matters: 7.56 clocks a word back to back, 1.64 exposed when spread. The x87 test now
  single-steps 6,168 calls and finds every run of FIFO stores (stores each at most 8
  instructions after the one before: the P54C's two write buffers take two, a third waits for
  the bus): no run but a call's last is longer than 2, and the last holds at most the
  schedule's backlog - 3 records for independent triangles
  and a new strip or fan, 1 for a continued one (measured: 21 / 27 words and 7 / 9). A loop
  that never drained and one that stored each record's words together were both caught.
- **The packet's end is stored back to back (MEDIUM): stated, and an open decision.** No later
  vertex has x87 work to hide the last records in, so the exit stores them back to back: 21 or
  27 words (7- or 9-word layout), about 159 or 204 clocks, for a start or a triangles packet;
  7 or 9 words, about 53 or 68, for a continued one. Over demo1's mix that is about 16,200 of
  a frame's 28,711 FIFO words, about 0.12M clocks, against about 0.03M if they could be
  spread. Now in `emit_x87.S`'s header, `README.md` and plan section 3.3. **Open decision:**
  a start packet's backlog could be 1 or 2 records by draining two records a vertex once two
  are pending (about 0.03-0.04M clocks a frame back; independent triangles keep 3 - the last
  triangle's words cannot go before its cull test), at the price of a second copy of each fast
  vertex, about 1 KB a layout on the 8 KB code cache, which could lose more than it gains. A
  stage kept across calls would break the header-last order the chip's hole counting needs,
  and hardware culling (which would let words go before the cull test) is Q3's and Q21's to
  decide. Not changed: it waits for `.243` to time the loops.
- **The control word (LOW).** `mgl_flush` loads PC24 and round-to-nearest, and kept the
  caller's exception masks: the loops divide by a w the vertex's tests then reject, so a
  caller with the zero-divide or invalid exception unmasked would trap. `vtx.c` now masks all
  six inside the flush (`(cw & ~0x0F00) | 0x003F`) and gives the caller's word back.
  `test_minigl_x87_xform.py` runs the flush under callers with exceptions unmasked (0x007B,
  0x0072, 0x0272): every Glide call the flush makes runs at PC24, round to nearest, all six
  masked, and the caller gets its own word back. The old `vtx.c` fails it (a Glide call ran
  at 0x007B).
- **86Box has no CMDFIFO hole counting (MEDIUM).** The VM step (plan 6.4, step 4) would have
  shown 86Box a header slot still holding the last packet's word, because the loops store the
  header last. New switch `MGLX_HDRFIRST=1`: each packet is staged whole and stored header
  first, then its words in address order - for the VM only. It proves the packets' contents,
  not silicon's order (new Q25, observed on the first attended `.243` run), and stores every
  word back to back, so it is never a timing: `gate.py` refuses a timed run whose log says
  `hdrfirst=1`. Tests: the same words with and without it (`test_minigl_packet.c`, also under
  the validator), the store order traced (`test_minigl_x87_emit.py`, at least 60 packets,
  which a copy that stored header-last under the switch fails), and the gate's refusal
  (`test_v2_gate.py`). The README's "plan section 6.3" was 6.4.
- **No test culled a triangle inside a continuation packet (LOW).** `test_minigl_packet.c`
  now draws strips and fans whose one back-facing triangle sits inside a continuation, for
  both cull faces, both front faces, and through the C emitter and the loops' dispatch: the
  continuation ends at the last kept triangle and the next packet starts there (16 cases). A
  copy of `emit_pkt.c` that sent the packet after the cull as a continuation - the chip would
  join its vertex to two from before the culled triangle, a triangle not in the mesh - passed
  the 21 tests there were and fails this one.
- **The clean-room tripwire did not know the fork's C (LOW).** `test_minigl_build.py` now
  also fails on 15 identifiers and 2 prefixes of the fork's GPL C (listed in the test) in any
  code file under `minigl/`; the transport ABI's own field names stay allowed. Each pattern
  is tested on code that must trip it and code that must not, and the old tripwire missed a
  fork line put into a copy of `emit_pkt.c` that the new one finds.
- **The cost model (MEDIUM).** Plan section 3.3 is re-based on the loops as built: about
  1.3-1.6M clocks a frame for the loops and 1.9-2.4M for mglx as a whole, against the 0.90M
  planned. That passes the +8 % bar in the base case and fails it in the middle and
  pessimistic ones *(estimate)*. The next step is an RDTSC timing build on `.243`, then the
  gate, before more asm work.
- **Runs:** the 16 `tests/native/test_minigl_*.c` and `test_g2rec_xport.c` pass with `-Wall
  -Werror` (`test_minigl_packet` 23/23, `test_minigl_matrix` 11/11);
  `tests/python/test_minigl_*.py` with the g2rec, mglspy, g2diff, shotmatch, v2run, gate,
  transport and pktdiff tests: 514 passed, 6 skipped (the Wine opt-ins' four tests, mglprobe
  under Wine, and the fork transport test, whose `voodoo2/out` predates the pinned fork);
  `test_minigl_x87_emit.py` alone 11 passed. With `MGLX_WINE=1 MGLX_Q2WINE=1 MGLX_Q2PKT=1`,
  `test_minigl_wine.py`: 17 passed, 1 xfailed - mglsmoke, Quake II over mglx, and `q2pkt.sh`:
  health PASS; the three step C runs (x87, `MGLX_EMIT=c`, `MGLX_VALIDATE=1`) wrote the same
  493,662 packets over all 688 compared frames, md5 `8961111165f112ba23c4ef440873f8ac` - the
  integration's, so none of this changed a word; no `!!!` line in any run's log; and step B
  against step C still differs only in the 9 regions that are not convex on screen (XFAIL; the
  integration's open decision, below).

## WP8 step C integrated - 2026-12-22 - host and Wine only, NOT on `.243`, no build number yet

Built with `make dll`, which does not bump `.buildnum`: the DLL says `mglx 0.1.1`, and
`audit.py` reads 368 exports, KERNEL32 15, USER32 5, GLIDE2X 39. No md5: nothing here ran on
`.243`. Nothing in `src/` changed for the integration; what changed is everything around step
C that lets it be checked.

- **g2rec offers the transport** (`voodoo2/tools/g2rec/g2rec_xport.h`; 164 exports, the
  163 of 3dfx's glide2x plus `_fxV2XGetTransport@4`). Fake mode answers with a memory FIFO
  and decodes every committed packet into the log (`@pkt3`, `@pv`), with loud checks for a
  word past the committed end, a hole, a header that does not count the words written, the
  room, the layout, packets under an LFB lock and (`G2REC_XPORT_V2TC=1`) a draw after packets
  without `forget()`; its layout follows the state calls it logs, a rule of ours that stays
  until observed, checked against the fork's packet oracle for all 256 layouts and three cull
  modes. Proxy mode forwards to `G2NEXT.DLL` and logs it, so a spy run on the box draws step C
  as it would without g2rec. So under Wine mglx now draws step C by default, and
  `MGLX_TRANSPORT=0` gives step B. 56 native checks; 14 deliberately broken copies caught.
- **mglsmoke** gained `pkt`, `pktc` (`MGLX_EMIT=c`) and `pktv` (`MGLX_VALIDATE=1`, vertex
  continuation live): packets split at 15, an odd strip restart and an even one, a fan,
  independent triangles, a clipped polygon in the middle of a batch of triangles (packets
  before it, step B from it on), an LFB lock between two strips. 117 main checks, 4 strict
  checks and 45 step C checks passed; the three modes' packet streams are identical. Four
  deliberately broken copies caught.
- **Quake II under Wine.** `q2wine.sh` now compares the two runs' packets too: PASS, 5,832
  packets in its logged frames. The new `q2pkt.sh` plays demo1 four times (step B, step C, step
  C with `MGLX_EMIT=c`, step C validated) and `voodoo2/tools/pktdiff.py` compares them: the
  three step C runs wrote the same 493,662 packets over all 688 timedemo frames
  (`streams SAME`); every run is healthy; and step B's triangles against step C's, over 20
  frames, are the same but for **9 regions** (frames 400-403 and 702), next to 62
  re-triangulated regions that are accepted (`tris DIFFERS`).
- **The 9 regions: an open decision.** Each is one clipped `GL_POLYGON` whose outline is not
  convex on screen: Quake II's own vertices turn the wrong way there (by -457 square pixels
  at (279.6, 29.1) in frame 400; under 0.005 in five of the nine). GL leaves such a polygon
  undefined. mglx culls each fan triangle on its own (`MGLX_CULL` default, `sw`), and step C
  fans from GL's vertex 0 while step B fans from the clipper's first vertex, so they keep
  different slivers. Choices: send a `GL_POLYGON` that stops in its first packet to step B
  whole (step C's polygon split is marked `until observed: Q13` in `emit_pkt.c`); cull a
  planar polygon once, as plan section 4.7 says (the code culls per triangle); or accept the
  difference. Nothing was changed: it needs the owner of `emit_pkt.c` and `vtx.c`.
- **Colours on the card, a question for the gate.** The fork's report found `RGBA_COMP`
  (green and blue taken from red's sum) in every glide2x of the fork, the one on `.243` and the
  xport build included: `grDrawPolygonVertexList`, `grDrawPoint`, `grDrawLine` and the C
  triangle setup have it, and whether the asm triangle setup has it is not known. mglx's step C
  packets pack each component on its own (as the packet format defines the word), so on
  `.243` step B's polygons, fans and quads, and step C's fallback draws, may show colours
  step C's packets do not. `pktdiff.py` compares against the oracle's sequenced build
  (`fork_pktref_seq`) for that reason. Nothing under Wine can show it (g2rec's Glide is a
  fake); whether to fix it in the fork before the gate is the fork owner's call.
- **The gate on `.243` is prepared, not run** (`voodoo2/plans/`): `xport_inert.json` and
  `xport_inert_shot.json` (6.5's check that the xport glide2x is inert under 332ee07b: fps and
  pixels, no mglx), then `mglx_gate_c.json` - three arms over the xport glide2x, 332ee07b, mglx
  as built (step C) and mglx at `MGLX_TRANSPORT=0` (step B), ABBA mirrored over three, with the
  plan's 6.5 pins and an attended first step C run under `MGLX_VALIDATE=1` - and
  `mglx_shot_c.json` (step C's pixels). Before any of the step C plans: a clean step C in the
  86Box VM (6.3 step 4), not done here. `gate.py` reads the third arm by each run's environment
  and holds every mglx run to the step its own log names; `v2run.py`'s log reader records that
  step, the switches and the packet count.

## WP8 step C's x87 loops - 2026-12-22 - host and Wine only, NOT on `.243`, no build number yet

Built with `make dll`, which does not bump `.buildnum`. No md5: nothing here ran on `.243`.

- **New:** `src/emit_x87.S`, the x87 bodies `mgl_pkt_x87_7` and `mgl_pkt_x87_9` for the 7-
  and 9-word layouts (X Y C Z Wb S0 T0 [S1 T1]): independent triangles, strips and fans, not
  flat-shaded. `mgl_emit_pkt` hands them those runs unless `MGLX_EMIT=c`; quads, flat runs
  and every other layout stay with the C body. The build now says `0 fallback(s)`, and
  `pkt: step C` names the emitter `x87 for the 7- and 9-word layouts, c for the rest`.
  `src/mgl_pkt.h` gained `MglXf`'s and `MglSlot`'s offsets for the asm (`MGL_XFO_*`,
  `MGL_SLOT_*`), each held to `mgl.h` by a `_Static_assert`.
- **The schedule:** one vertex is the four transform rows two by two, the side planes and
  colour sums interleaved, the texture products, one divide with the integer tests in its
  shadow, the products by 1/w and the stores, with the previous vertex's words written to
  the FIFO between them. Counted from the disassembly: 204 instructions a vertex (7 words),
  226 (9 words). Estimated from the P5 timing tables, not measured: about 181 and 204
  clocks, none of them waiting for the FIFO's 7.56 clocks a word. The file's top comment has
  the rest. (WP8 review: that holds inside a packet only. A packet's last records are stored
  back to back on the way out, about 16,200 of demo1's 28,711 words a frame - the review's
  entry above.)
- **`audit.py`:** a new check on the functions of `emit_x87.S`: no call, no software
  interrupt, nothing that touches the x87 control word or environment. A `fnstcw` or a
  `call` put into a scratch copy each stopped `make dll`.
- **Host tests:** `test_minigl_x87_emit.py` runs both bodies against the C body in a 32-bit
  host process: 16,000 random and adversarial batches, 800 on a side plane's or a W bound's
  rounding edge and 91 calls outside the contract, bad = 0; then 2,755 cases of the real
  `mgl_emit_pkt` under each `MGLX_EMIT` value over a traced transport (746 of them through
  the x87 loops), bad = 0.
  `test_minigl_build.py` checks the new build lines and that every absolute address in the
  x87 loops is a base relocation of the DLL (a DLL with one of those relocations removed, or
  with no `.reloc`, fails it). Of 42 deliberately broken copies (of the asm, `emit_pkt.c`,
  `audit.py` and the test itself), 41 were caught. The one that survived changes nothing:
  `n >= 7` for `n == 7 || n == 9` in `pk_layout`, whose other conditions leave 8 and 10
  (TMU 1's W after T0) out anyway. Two needed new batches to be caught: side plane x0 tested
  against w' read back from its stored float (it differs only when w' is a float denormal
  and the vertex sits on that plane's rounding edge), and GENERIC's W floor moved to 2^-15
  (its edge batches had all stopped on a side plane, because GENERIC's W row has terms of
  its own; they are now placed in clip space).
- **Wine, over g2rec's fake Glide:** mglsmoke and Quake II's demo1 (twice, 688 frames, every
  logged frame the same) pass with the x87 loops linked in. g2rec exports no transport, so
  step C (C or x87) does not run there: these runs only show nothing else changed.

## WP8 step C in C - 2026-12-22 - host and Wine only, NOT on `.243`, no build number yet

Built with `make dll`, which does not bump `.buildnum`, so these DLLs still say 0.1.1; the
build that integrates this gets the next number. No md5: nothing here ran on `.243`.

- **New:** `src/emit_pkt.c` (step C's C emitter, the `MGLX_VALIDATE` validator, the
  transport lookup and its log lines) and `src/mgl_pkt.h` (what it shares with the x87 loops
  of `src/emit_x87.S`, not written yet). The Makefile compiles `emit_pkt.c` with
  `MGL_EMIT_X87=1` only once `src/emit_x87.S` exists. The build says `2 fallback(s), not
  built: emit_x87.S`; `audit.py` is clean, with KERNEL32 15 (`GetModuleHandleA` and
  `GetProcAddress` added).
- **What runs where:** step C runs only when `glide2x.dll` exports `_fxV2XGetTransport@4`
  and hands out ABI 1. 3dfx's Glide and g2rec's fake one do not, so on them mglx draws
  through step B exactly as 0.1.1 did, and the log says why.
- **Host tests:** the 16 `tests/native/test_minigl_*.c` pass with `-Wall -Werror`, the new
  `test_minigl_packet.c` with 21/21 tests. In the PE harness (`test_minigl_build.py`), the
  built DLL's own step C writes nine batches into a fake transport's 128-dword FIFO, which
  wraps three times. Every packet is the header `mgl_transport.h` gives over the vertices
  step B hands Glide. Nothing is written past `*fifoPtr` at any Glide call, `forget()` comes
  before each step B draw, and the x87 control word and stack are untouched. The same words
  come out at PC24, under `MGLX_VALIDATE=1`, `MGLX_EMIT=asm` and without V2TC. When makeRoom
  makes no room or moves Glide's serial, step B draws the rest of the batch. mgl_transport.h's
  header forms equal the fork's `cvgdefs.h` fields.
- **Broken builds:** 58 deliberately broken copies of `emit_pkt.c`, `mgl_transport.h` and
  `state.c` were each caught by the native test, the PE tests or `audit.py` (one `fldcw` in a
  hot file). One, dropping the W test, was caught by neither until its native case was
  rewritten: the old case's oow = +inf came with x = 0 x inf = NaN, so the x test refused
  that vertex first.
- **Wine, over g2rec's fake Glide (step B, step C built in):** mglsmoke passed 116 checks
  and 3 strict checks. Quake II played demo1 twice under `MGLX_STRICT=1`, 688 frames each,
  with no `!!!` line.

## mglx 0.1.1 - 2026-12-22 - host and Wine only, NOT on `.243`

No md5: this build has not run on `.243`. Built from the uncommitted tree it was 111,104
bytes.

The first build of the whole milestone-1 tree, by `make` (until now only `make SKELETON=1`
had built):

- **Modules:** WP0 (`dll.c`, `log.c`, `mem.c`), WP3 (`wgl.c`, `window.c`), WP4 (`state.c`,
  `matrix.c`, `ident.c`, `combine.c`), WP5 (`vtx.c`, `xform.c`, `clip.c`, `emit_api.c`),
  WP6 (`tex.c`, `texconv.c`, `texmem.c`), WP7 (`lfb.c`). WP8's step C (`emit_pkt.c`,
  `emit_x87.S`) is not written: every draw goes through step B, and each load's log says so.
- **The DLL:** 368 exports at 3dfx's ordinals, 58 implemented and 310 loud stubs, and the six
  `wglGetProcAddress` names. No C runtime. `audit.py` clean: imports KERNEL32 13, USER32 5,
  GLIDE2X 39, and the Pentium (P54C) and x87 audits pass.
- **Integration fixes:**
  - The Makefile now links inside `OUT`. ld orders the import directory by the import
    libraries' paths, so the same tree built into `out/` and into `/tmp` gave two md5s.
  - `tests/python/test_minigl_build.py`'s one-empty-module-per-owner test now includes the
    package headers (`src/mgl_tex.h`). Without them it failed on `tex.c`'s internal functions,
    which it calls.
  - Nothing else at the seams needed changing: no prototype mismatch, no double definition,
    no name without an owner or with two.
- **Host tests:** the 15 `tests/native/test_minigl_*.c` pass, and so do the Python tests of
  mglx and of the lane's tools that read its output.
- **Wine, mglsmoke over g2rec's fake Glide** (`wine/run.sh`, WP9): 116 checks and 3 strict
  checks pass. Five deliberately broken builds were each caught: the clear's masks swapped,
  the clear without its depth enable, `glTexSubImage2D` not sent at once, a strip's odd
  triangles in the wrong order, and a stray UNSUPPORTED line.
- **Wine, Quake II over mglx** (`wine/q2wine.sh`): Quake II's own `ref_gl.dll` with
  `gl_driver mglx` played `demo1.dm2` to its end twice under `MGLX_STRICT=1`: 688 timedemo
  frames, 802 swaps, no stub, no UNSUPPORTED argument. The two runs' Glide streams agree call
  for call. Only the dynamic lightmap's texels are left out of that comparison: Quake II
  creates that texture from uninitialised memory.
- **What this does not show:** any pixel a Voodoo draws, any speed, `.243`.
- **Open:**
  - Source rows are read 4-byte aligned (`GL_UNPACK_ALIGNMENT` 4, `src/mgl_tex.h`, "until
    observed: Q9"). Quake II never calls `glPixelStorei` and packs each paletted level tightly
    (`GL_BuildPalettedTexture` in id's `gl_image.c` writes width x height bytes). So in its 1-
    and 2-texel-wide levels (2x2, 1x2, 1x4, 2x4, 2x8: 89 of demo1's level downloads), mglx
    reads the second and later rows from the wrong bytes. GL requires that reading, and the
    observation of 3dfx's MiniGL decides.
  - `glColorMask`, `glIsEnabled` and `glGenLists` are loud stubs; demo1 calls none of them.
