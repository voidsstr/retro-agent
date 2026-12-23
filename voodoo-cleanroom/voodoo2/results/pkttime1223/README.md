# pkttime1223 - step C's packet mix under unpacked colour, and what an x87 body for it would buy

TASK B, 2026-12-23. Clean-room Voodoo 2 lane, mglx (`voodoo-cleanroom/minigl`, MIT).
Everything here ran on the dev host: under Wine, and through a timing model.
**Nothing here ran on .243.** [V] = measured or checked here. [I] = inferred.

Since fork `3184842`/`e2706dd`, our Glide 2 sends the iterated colour **unpacked**
(`GLIDE_PACKED_RGB=0`). Quake II's frames then equal 3dfx's in every pixel (`results/iter1222`).
mglx's x87 packet bodies only take the PACKED 7- and 9-word layouts. This folder answers
three questions:

1. Which packet layouts does demo1 write when the colour is unpacked?
2. What do mglx's emitter bodies cost, per layout?
3. Does an x87 body for the dominant unpacked layout pay?

## 1. The layout mix [V]

`minigl/wine/q2pkt.sh`, Quake II demo1 at 640x480 under Wine, mglx at step C. g2rec's fake
transport models the unpacked fork; that is its default now (`G2REC_XPORT_PACKED=1` gives the
packed form). It decodes every packet. The oracle is the fork's own `fork_pktref_seq`, built with
`GLIDE_PACKED_RGB=0` by `voodoo2/tools/pktref_build.sh` (`q2pkt_build.txt`). The mix covers the
688 timedemo frames (115-802), from `pktcost.py mix` (`mix.txt`, `mix.json`).

| paramMask | words | vertex words | body as built | vertices a frame | share |
|---|---|---|---|---|---|
| `0x0000bc00` | 10 | X Y R G B A Z Wb S0 T0 | C | 2907.1 | 77.0 % |
| `0x0002b800` | 9 | X Y A Z Wb S0 T0 S1 T1 | x87 | 824.7 | 21.8 % |
| `0x0000a000` | 5 | X Y Wb S0 T0 | C | 44.0 | 1.2 % |
| `0x0000b800` | 7 | X Y A Z Wb S0 T0 | x87 | 0.3 | 0.0 % |

- A frame holds 717.5 packets, 3776.1 vertices and 37,432.7 FIFO words.
- **The 10-word layout is the packed 7-word layout's twin.** Packed, it is `0x1000bc00`
  (X Y ARGB Z Wb S0 T0), which the x87 body takes. Unpacked, 77 % of the vertices go to the C body.
- The 9-word layout has no RGB, so the colour form does not change it. It stays on the x87 body.

The same run's verdicts (`q2pkt_verdicts.txt`):

| check | result |
|---|---|
| health (no `!!!` line, every run rc 0) | PASS |
| streams: runC = runCc = runCv (493,662 packets in 688 frames, md5 `947f3f59...`) | SAME |
| tris: step B against step C, 20 frames | DIFFERS: the 9 known regions, each a polygon that is not convex on screen (XFAIL, as in the packed form) |

## 2. What the bodies cost

`minigl/tools/pkttime` (MIT). `pkttime.exe` links the DLL's own objects: `emit_pkt.c.o`,
`emit_x87.S.o`, `xform.c.o` and `mem.c.o`. `test_minigl_pkttime.py` checks that each function's
code is the same as in `mglx.dll`. It runs recorded demo1 batches through those functions.
They write into a memory FIFO behind a fake transport.

The recording: 20 frames (300-303, 400-403, ..., 700-703), 19,160 batches, 722 transforms
(`recorder_mglx.log`). There are four passes:

| pass | colour | body |
|---|---|---|
| UA | unpacked | as built |
| UC | unpacked | C everywhere (`MGLX_EMIT=c`) |
| PA | packed | as built |
| PC | packed | C everywhere (`MGLX_EMIT=c`) |

### Under Wine, timed with RDTSC (`time_wine.txt`, `tsc_wine.txt`)

**These clocks are the dev host's (GenuineIntel family 6 model 198), NOT a P54C's.**
Clocks a vertex, the minimum of 3 repeats:

| pass | all layouts | 10/7-word layout | 9-word layout |
|---|---|---|---|
| UA | 119.5 | 125.7 (10 words) | 91.9 |
| UC | 112.9 | 111.5 (10 words) | 122.3 |
| PA | 71.8 | 73.4 (7 words) | 65.4 |
| PC | 84.9 | 84.7 (7 words) | 87.5 |

- `check` (`check_wine.txt`): every pass writes the same words for every batch, and every return
  and count equals the recording. **PASS** [V].
- Host noise between runs is about 10 % [V]. The host runs the C body about as fast as the x87
  body. That says nothing about a P5 [I].

### The P5 model (`p5.txt`, `p5.json`)

`pkttime trace` single-steps every instruction of 1536 calls (4,337,540 steps; `trace_wine.txt`
PASS). `minigl/tools/p5model.py` replays them on an in-order two-pipe P5:

- the Intel timing tables, U/V pairing, AGI, FDIV at PC24;
- a 2-bit BTB;
- every access an L1 hit;
- the FIFO's two write buffers draining one word per 7.56 clocks (WP13).

It is an estimate from tables, not a timing. Clocks a vertex, all costs in:

| pass | 10/7-word layout | 9-word layout | 5-word layout |
|---|---|---|---|
| UA | 679.7 (C) | 523.8 (x87) | 464.4 |
| UC | 678.1 | 781.7 | 457.9 |
| PA | 529.0 (x87, 7 words) | 522.8 | 460.8 |
| PC | 671.6 | 781.9 | 457.9 |

Calibration against plan 3.3's hand estimates (the x87 bodies' own clocks):

| body | the model | by hand |
|---|---|---|
| 7 words | 184.7 a vertex | 181 a vertex |
| 9 words | 273 a vertex, 62-64 a call | 204 a vertex, 70-85 a call |

- The 9-word body is 34 % over its hand estimate, so the model and the estimates disagree [V].
- The 7-word fit also has an 866-clock intercept. Its batches include culled triangles, so that
  intercept is not a per-call cost [I].

**The twin** (`p5.txt`, last line). The asm takes 49.6 % of the 10-word layout's vertices in
their packed form. On those batches:

| what | clocks a vertex |
|---|---|
| C body, unpacked | 881.8 |
| x87 body, packed | 585.6 |
| an unpacked x87 body would save (3 colour words at 3.64 clocks taken off) | 141.4 |

`pktcost.py cost` estimates the same saving from the per-layout rates as 142.0.

## 3. The decision

The emitter's clocks a frame on the P54C at 166 MHz (`cost_p5.txt`). The reference frame is
5,496,689 clocks: .243 runs 30.2 fps with MiniGL 1.48 over `cff8df2d` (`results/iter1222`).

| case | clocks a frame | share of the reference frame |
|---|---|---|
| as built (UA) | 2,428,466 | 44.2 % |
| the C body everywhere (UC) | 2,636,243 | 48.0 % |
| an x87 body for every unpacked layout | 2,015,627 | 36.7 % |
| the packed form as built (PA, for scale) | 1,989,311 | 36.2 % |

- **By the P5 model, the unpacked 10-word x87 body pays:** it saves 412,839 clocks a frame,
  7.5 % of the reference frame. The rule (`pktcost.py`, `GAIN_SHARE`) is at least 3 %.
- With the host's RDTSC rates it saves 1.8 % and does not pay (`cost_wine.txt`). Those are not
  P54C clocks, and the host runs the C body about as fast as the asm.
- **It is NOT written.** Plan F7 says "measure on the P54C before more asm". The decision rests
  on a model the P54C has not confirmed:
  - The model reads the 9-word body 34 % over its hand estimate.
  - By this model, step C's emitter alone costs 2.0-2.4M clocks a frame, 2.2-2.7 times the
    plan's 0.90M. Whether step C beats step B on .243 at all is open.
  - Step C cannot run on .243 until the 86Box VM's clean step C, with the user present.
- **What settles it:** plan (c), `minigl/tools/pkttime/run243.py --go`, runs `pkttime.exe` on
  .243 (step C bodies into memory, no Glide, no packet to the card). Then:

      pktcost.py pkttime 243_time.txt --json tsc243.json
      pktcost.py cost mix.json tsc243.json --twins p5.json

  Write the body if that says at least 3 %. The run also calibrates the model against the P54C.

## Proven and not proven

| claim | status |
|---|---|
| demo1's unpacked mix (table 1) | [V] Wine, fake transport, the fork's oracle |
| step C's packets equal step B's converted calls, but for 9 non-convex polygons | [V] Wine |
| pkttime runs the DLL's own emitter code | [V] objdump comparison, `test_minigl_pkttime.py` |
| the four passes write identical words | [V] Wine, `check` PASS |
| P5 clocks (the model) | [I] the Intel tables over the real instruction stream; not timed |
| the decision | [I] from the model; waits for plan (c) on .243 |
| any figure from .243 | NOT RUN |

## Inputs (not committed; `minigl/out/` is gitignored)

| file | md5 |
|---|---|
| `out/q2pkt-u/mglx/mglx.dll` (q2pkt, mglx 0.1.1 at `24de96bc+`) | `4f43f64c0ad24b1094dbddc74b6256c6` |
| `out/q2pkt-u/g2rec/fake/glide2x.dll` (g2rec, fake mode) | `1e878fd9a7a34720c9079b22b9edfafb` |
| `out/q2pkt-u/runC/g2rec.log` (the mix's log) | `0b7f06ac506553b3373ba10a043f3990` |
| `out/pkttime2/pkttime.exe` | `ca0b19a059b23e5576d9bdc2430d2de8` |
| `out/pkttime2/mglx/mglx.dll` (mglx at `c03e7529+`, the code pkttime links) | `a0dcd3fc48d9ac7a6fe704efadd20332` |
| `out/pkttime2/mglx_rec.dll` (the recorder) | `85197d4e417eb2bd71788448c54dc97b` |
| `out/pkttime2/demo1.pktrec` (8,134,648 B) | `0aded9460720bfa5397b1ca2901c87df` |
| `out/pkttime2/demo1.trace` (17,368,592 B) | `b64938cac01bb879ebe052cf02834d4b` |

The two mglx builds differ in 9 bytes: the git id in the version line (`24de96bc+`,
`c03e7529+`) and the PE checksum [V] (`cmp -l`). HEAD moved between the runs. The later
`make dll` builds differ from them the same way [V]: `a7a42de4...` at `b4815918+`, and
`8ac027ef...` at `8c1d9ab9+` (9 bytes against `a0dcd3fc`).

### The clean rebuild (2026-12-23, review round 2)

`out/pkttime3` was built by `wine.sh` from a clean tree (mglx `3e915aa5`, no `+`). It is the
pkttime that `minigl/tools/pkttime/run243.py` sends to `.243`.

| file | md5 |
|---|---|
| `out/pkttime3/pkttime.exe` (40,960 B; the nonce and the recording's md5 in a `run` line) | `08d9bc25b3a1356d5a4858858dd77df0` |
| `out/pkttime3/mglx/mglx.dll` (the code pkttime links) = `minigl/out/mglx.dll`, which the plans pin | `a271cca022308f339e1bdb0dcb5aba29` |
| `out/pkttime3/mglx_rec.dll` (the recorder) | `70e65e24d1412c2bb9c99e7e5e0052db` |
| `out/pkttime3/demo1.pktrec` (8,134,648 B) | `e18f7e4a2d8376f62b61bed1e8691bc7` |
| `out/pkttime3/demo1.trace` | `98a521163bca7dd6d846285533082af4` |

What changed, and what did not:
- [V] The recording differs from `0aded946` in 9 bytes, offsets 37-45: the build stamp in its
  header (`c03e7529+` became `3e915aa5`) (`cmp -l`). The batches are byte for byte the same.
- [V] `check.txt` and `time.txt` give the same counts and words as `pkttime2`, but for the stamp,
  the new `run` line and the host clocks.
- [V] `pktcost.py p5` over each build's own disassembly and trace prints the same output, line for
  line. The trace differs only because `pkttime.exe` moved its code.
- [V] `wine.sh` ends `pkttime under Wine: PASS`. `test_minigl_pkttime.py` with
  `MGLX_PKTTIME_OUT=out/pkttime3`: 20 passed.
- Nothing here ran on `.243`.

## Reproduce (dev host, docker image `retro-wine-gl:bookworm`)

    M=voodoo-cleanroom/minigl
    sh $M/wine/q2pkt.sh $M/out/q2pkt-u            # the mix; Q2DIR, PKTREF_FORK: q2pkt.sh's header
    sh $M/tools/pkttime/wine.sh $M/out/q2pkt-u $M/out/pkttime2   # build, record, check, time, trace
    cd $M
    i686-w64-mingw32-objdump -d -M intel --insn-width=16 out/pkttime2/pkttime.full.exe \
        > out/pkttime2/pkttime.dis
    python3 tools/pktcost.py p5 out/pkttime2/pkttime.dis out/pkttime2/demo1.trace --json p5.json
    python3 tools/pktcost.py cost out/q2pkt-u/mix.json p5.json
    python3 tools/pktcost.py pkttime out/pkttime2/time.txt --json tsc_wine.json
    python3 tools/pktcost.py cost out/q2pkt-u/mix.json tsc_wine.json --twins p5.json

q2pkt.sh takes a few minutes. wine.sh's trace takes about 6 minutes (356 s here). The P5 run
takes about 4 s. Rerun on 2026-12-23 after the last change to `pktcost.py` and `p5model.py`:
every report in this folder came out the same, byte for byte but for the mix's log path [V].
