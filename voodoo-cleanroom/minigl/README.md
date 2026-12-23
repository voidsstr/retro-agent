# mglx - an open MiniGL for the Voodoo 2

mglx is our own OpenGL MiniGL for the 3dfx Voodoo 2. It drives the card through Glide 2:
3dfx's stock `glide2x.dll` or the lane's own fork. Quake II comes first. The target box is
`.243`: a Pentium 166 (P54C: no MMX, CMOV, FCOMI or SSE), Windows 98 SE and one 12 MB
Voodoo 2.

It is clean-room code under the MIT licence, in this public repository: see
[`CLEANROOM.md`](CLEANROOM.md) before writing a line of it, and `LICENSE` at the
repository root. The plan, with every decision and open question, is
[`../docs/v2-minigl-plan.md`](../docs/v2-minigl-plan.md). That document calls this tree
`mgl/` and the Voodoo 2 lane `v2/` (`voodoo-cleanroom/voodoo2/`).

**Status (2026-12-22): milestone 1 integrated, not yet on a Voodoo.** Every module of WP3 to
WP7 is in, and `make` builds the full DLL: 368 exports at 3dfx's ordinals, 58 of them
implemented and 310 loud stubs, no C runtime, audited. WP8's step C (the FIFO packets) is
in: the C emitter (`src/emit_pkt.c`, section Step C) and the x87 loops for the 7- and 9-word
layouts (`src/emit_x87.S`), which write the C emitter's words bit for bit on the host.
Step C runs only over a Glide that exports the fork's transport: over 3dfx's
`glide2x.dll` or g2rec's fake one, every draw goes through step B. It has run only on the
host: the host unit tests, the built DLL's step C in the PE harness over a fake transport,
the mglsmoke smoke test under Wine over g2rec's fake Glide, and Quake II's own renderer
playing demo1 under Wine with `MGLX_STRICT=1` and no stub reached (section Test). No build
has run on a Voodoo; `CHANGELOG.md` says so in each entry.

## Build

The toolchain is the lane's: mingw `i686-w64-mingw32-gcc` 13, at `-march=pentium` with no
C runtime (plan section 5.2).

```bash
cd voodoo-cleanroom/minigl
make                 # bump .buildnum, build every module into out/mglx.dll (fails, naming
                     # them, while a module of WP3-WP7 is missing; WP8's step C is optional)
make dll             # the same without bumping .buildnum; BUILDNUM= and OUT= may be given
make dll BUILDNUM=7 OUT=/tmp/x   # another number, another directory (the tests do this)
make PARTIAL=1       # every module that exists, the rest loud stubs (work in progress)
make SKELETON=1      # dll.c, log.c and mem.c only: every GL and wgl export a loud stub
make audit           # audit.py on out/mglx.dll
make check           # tests/python/test_minigl_build.py
```

- `make`, `make SKELETON=1` and `make PARTIAL=1` increment `.buildnum` first; `make dll`
  never does. The version is `mglx 0.1.N` (`VERSION` + `.buildnum`), a series of its own:
  the MesaFX ICD's `voodoo-cleanroom/VERSION` is a different 0.1.N.
- Outputs go to `out/` (gitignored): `mglx.dll` (stripped, the one that ships),
  `mglx.dll.full` (with symbols, for `icdprof.py` and the x87 audit), `mglx.def`,
  `stubs.c`, `libglide2x.a`.
- Every build runs `audit.py` before its DLL replaces `out/mglx.dll`: exports, imports, no
  runtime, the CPU and x87 audits, the version. A DLL that fails it never sits in `out/`.
  A full build's line reads `audit.py: ok - 368 exports, imports KERNEL32.DLL 15, USER32.DLL
  5, GLIDE2X.DLL 39, ...` (KERNEL32's 15 include `GetModuleHandleA` and `GetProcAddress`,
  step C's transport lookup).
- WP8's two files are optional. With both the build says `0 fallback(s)`. Without
  `src/emit_x87.S` it says `2 fallback(s), not built: emit_x87.S`: its two loops are loud
  fallbacks that nothing calls, because the Makefile compiles `emit_pkt.c` with
  `MGL_EMIT_X87=0` while the file is absent (and recompiles it when that changes). A tree
  without `src/emit_pkt.c` still builds: `not built: emit_pkt.c emit_x87.S`, each load's log
  says `build: emit_pkt.c not built - step C off`, and every draw goes through step B.
- `audit.py` also checks the functions of `emit_x87.S` on their own: no call and no software
  interrupt (the body contract calls nothing), and nothing that reads, writes or resets the
  x87 control word or environment (`fldcw`, `fnstcw`, `fldenv`, `fninit`, `fnsave`, ...):
  `mgl_flush` sets PC24 and the loops keep it. `fnstsw` is allowed.
- Two builds of one tree are byte-identical, wherever `OUT` is (`--no-insert-timestamp`, the
  build date is HEAD's commit date, `strip` under `SOURCE_DATE_EPOCH=0`, and the link runs
  inside `OUT`: ld orders the import directory by the import library's path, so a path that
  named `OUT` made the bytes depend on it). The version resource carries HEAD's short hash
  and a `+` while `minigl/` has changes HEAD lacks, so a commit changes the md5.
- The source files are found by wildcard (`src/*.c`, `src/*.S`). A module that defines a
  name `exports.txt` still calls `stub` fails at the link with a duplicate definition: give
  the name its owner in `exports.txt` in the same change.

## Test

Everything here runs on the dev host; nothing needs a Voodoo, a fleet box or a VM.

**Host unit tests** (plan section 6.1). `tests/run_all.sh` compiles each
`tests/native/test_minigl_*.c` on its own (`cc -std=c11 -O0 -g -Wall -I tests/native
-I tests/native/stubs <file> -lm`); each includes the modules it tests: `clear` (lfb.c,
WP7), `clip`, `xform`, `flush` and `vcolor` (WP5), `clipwin`, `color`, `combine`, `ident`
and `matrix` (WP4), `texconv` and `texmem` (WP6), `wgl` (WP3), `log` (WP0), `probefmt`
(WP2's probe format), `packet` (WP8: `emit_pkt.c` over the real `vtx.c`, `xform.c`,
`clip.c` and `emit_api.c`, a fake transport with a memory FIFO and a recording fake of
Glide's draw calls; it also compiles the asm hook, with stand-in bodies).

**Python tests**, from the repository root:

```bash
python3 -m pytest -q -p no:cacheprovider tests/python/test_minigl_build.py \
    tests/python/test_minigl_probe.py tests/python/test_minigl_x87_xform.py \
    tests/python/test_minigl_x87_emit.py tests/python/test_minigl_wine.py \
    tests/python/test_minigl_pkttime.py
MGLX_WINE=1 MGLX_Q2WINE=1 MGLX_Q2PKT=1 python3 -m pytest -q -p no:cacheprovider \
    tests/python/test_minigl_wine.py          # the Wine runs (docker; minutes)
```

- `test_minigl_build.py`: the clean-room tripwire, `exports.txt` and the ownership rules, the
  builds (exports, imports, audit, version, reproducibility; SKIPS loudly without mingw),
  `src/mgl_glide.h` against the Glide 2 fork's headers (SKIPS loudly without the fork), and
  the DLL in a 32-bit PE harness (`tests/native/harness/minigl_pe_x86.c`, fake KERNEL32)
  calling every export with its own byte count. The same harness also plays a Voodoo 2's
  `glide2x.dll` with the fork's transport over a 128-dword memory FIFO, so the normal build's
  own step C runs on the host: nine batches go through it, and every packet must be the
  header `src/mgl_transport.h` gives over the vertices step B hands Glide for the same batch,
  with nothing written past the committed end at any Glide call, `forget()` before step B
  draws, the x87 control word and stack untouched, the same words at PC24, under
  `MGLX_VALIDATE=1`, `MGLX_EMIT=asm` (the harness's 5-word layout is not one the x87 loops
  take, so the C emitter writes it) and without V2TC, and step B draw for draw when the
  transport is off, absent, NULL or another ABI. mgl_transport.h's three header forms are
  checked, by value, against the same forms written in the fork's `cvgdefs.h` fields.
- `test_minigl_x87_emit.py`: step C's x87 loops against the C emitter, in a 32-bit host
  process (the mingw objects converted to ELF, as `test_minigl_x87_xform.py` does): 16,000
  random and adversarial batches (huge, tiny and denormal values, w' a float denormal, every k
  from 1 to 15 and every stop, odd strip starts and continuations), 800 batches whose first
  vertex sits on a side plane's or a W bound's rounding edge, and 91 calls outside the
  contract, word for word and cursor for cursor; then 2,755 cases of the real `mgl_emit_pkt`
  under each `MGLX_EMIT` value over a transport that traces every FIFO write (nothing before
  room is reserved, nothing read back, each header after its words), and `audit.py`'s checks
  on the object.
  `test_minigl_build.py` checks that the DLL's base relocations cover every absolute address
  in the x87 loops.
- `test_minigl_probe.py`: WP2's probe (`probe/`); `MGLPROBE_WINE=1` runs it under Wine.
- `test_minigl_x87_xform.py`: the transform and colour scale under the x87 control words.
- `test_minigl_wine.py`: WP9's harness. Without Wine it checks the scripts (everything stays
  in the container), mglsmoke's GL constants against mingw's headers, its call signatures
  against `exports.txt`, that it builds with no warning, and that `q2wine.sh` compares the
  packets. `MGLX_WINE=1` runs `run.sh`, `MGLX_Q2WINE=1` runs `q2wine.sh`, `MGLX_Q2PKT=1`
  runs `q2pkt.sh` (it also needs the fork checkout with the packet oracle,
  `voodoo-cleanroom/build/v2fork-xport2`); each SKIPS loudly when not asked for or when a tool
  is missing. Since WP8's integration g2rec's fake Glide offers the transport, so mglx draws
  step C under Wine by default (`pkt: step C - transport ABI 1, ...` in its log) and
  `MGLX_TRANSPORT=0` gives step B.
- `test_minigl_pkttime.py`: the tools in `tools/` (`tools/README.md`): the mix, the report
  format, the cost and its decision, the P5 model's rules, `run243.py` against a fake agent,
  and that `pkttime.exe` runs the same code as `mglx.dll`, function by function.
- The lane's tools that read mglx's output have their own: `test_g2rec.py`,
  `test_g2rec_xport.py` (g2rec's transport) with `tests/native/test_g2rec_xport.c`,
  `test_pktdiff.py` (`voodoo2/tools/pktdiff.py`), `test_mglspy.py`, `test_g2diff.py`,
  `test_shotmatch.py`, `test_v2_gate.py`, `test_v2_gate_stepb.py` (no step C on silicon) and
  the `test_v2run_*.py` set.

**Under Wine, over g2rec's fake Glide: `wine/run.sh`** (plan section 6.3, WP9). It builds
mglx (`make dll`), g2rec's FAKE `glide2x.dll` (`voodoo2/tools/g2rec/build.sh`: it logs every
Glide call and answers it itself) and `wine/mglsmoke.exe`, and runs them in docker image
`retro-wine-gl:bookworm` (Wine 8; Xvfb inside the container; `--network none`).

```bash
bash voodoo-cleanroom/minigl/wine/run.sh [outdir]   # default out/wine/ (gitignored)
MGLX_DLL=/path/to/mglx.dll bash voodoo-cleanroom/minigl/wine/run.sh   # test a given build
```

mglsmoke loads mglx three times. Each time it draws two frames of Quake II's shapes with
the GL calls Quake II's renderer makes: the 2D setup, R_Clear's depth-only clear with
`GL_DEPTH_TEST` off, world polygons with lightmap multitexture, a lightmap
`glTexSubImage2D` between two draws of that lightmap, a clipped triangle, the sky as
`GL_QUADS`, an alias model as a strip and a fan (with the weapon's depth range), a sprite,
300 particles in one `glBegin(GL_TRIANGLES)`, an alpha surface, R_PolyBlend's full-screen
quad with texturing off, and the 2D (a picture, console text, a fill). Then it reads both
logs and checks, step by step: that every vertex Glide got is where GL's arithmetic puts it
(position to 0.05 pixel, depth, 1/w and each used TMU's s/w and t/w to a few parts in a
million, the colour bit for bit); the state each
draw ran under (which TMUs the combine reads and which texture each holds, depth, blend,
alpha test); the clear rule (a model of Glide 2's masks says what each `grBufferClear`
wrote, and for Quake II's clear the last `grDepthMask` comes after the last
`grColorMask`); that the lightmap's rows reach TMU 1 at once, between its two draws; every
texel level by md5; the swap, the window hook, the x87 control word at every Glide call,
and the teardown. No STUB or UNSUPPORTED line may appear but the six it causes on purpose
(three unknown `wglGetProcAddress` names, a second pixel format, two stubs). The `strict`
mode runs the same frame under `MGLX_STRICT=1` and must end with exit code 3 at the first
stub; `strictcheck` reads what that left. `main` runs with `MGLX_TRANSPORT=0` (its checks
read step B's Glide calls), and `strict` with `G2REC_XPORT=0` (the fake refuses the
transport, so mglx's fallback to step B is exercised; `strictcheck` checks the log says so).

Three more modes draw step C over the fake's transport: `pkt` (the emitters as built, so the
x87 loops for the 7-word layout), `pktc` (`MGLX_EMIT=c`) and `pktv` (`MGLX_VALIDATE=1`, with
vertex continuation live). Each draws the same scene: a 40-vertex strip (a start of 15, then
continuations: packets split at 15), a 20-vertex fan, 12 independent triangles (packets of
15, 15 and 6 vertices), a strip that twists (its back faces culled, the strip started again
at an odd triangle with the sign flipped), one with zero-area triangles (started again at an
even one), 9 independent triangles whose fifth crosses the screen's left edge (triangles
0-3 in a packet, then the clipped polygon and triangles 5-8 through step B, in GL's order),
and two strips with an LFB lock between them (no packet while it is held). The checks read
g2rec's decoded packets: every triangle in GL's order and winding, the commands and counts,
the layout, and g2rec's own transport alarms (none). The three modes' packet streams must
then be identical word for word (`pkt_streams.txt`).
Exit 0 = `main rc=0` with `RESULT pass=N fail=0`, `strict rc=3`, `strictcheck rc=0`, the
three step C modes each `rc=0` with `RESULT pass=N fail=0`, and one packet stream.

2026-12-22, mglx 0.1.1: 116 checks and 3 strict checks passed. Five deliberately broken
builds were each caught by the check named for the fault: the clear's two masks swapped,
the clear without its depth enable, `glTexSubImage2D` not sent at once, a strip's odd
triangles in the wrong order, a stray UNSUPPORTED line in `glColor4ubv`.

2026-12-22, WP8's integration (mglx 0.1.1 with step C, host and Wine only): 117 main checks,
4 strict checks and 45 step C checks (15 in each of `pkt`, `pktc` and `pktv`) passed; the
three packet streams are one (155 lines). Four deliberately broken copies were each caught.

**Quake II under Wine: `wine/q2wine.sh`.** `quake2.exe` and its own `ref_gl.dll`, with
`+set gl_driver mglx` (the minidriver path), play `demo1.dm2` as a timedemo over mglx and
g2rec's fake Glide, twice, under `MGLX_STRICT=1`. The Quake II tree is copied from the
staged library (`Q2DIR`, default the share's `Quake2Win9x`, read only); `3dfxgl.dll` is
never copied. Each run must reach the timedemo's result line, exit 0, leave no `!!!` line in
mglx's log or in g2rec's (g2rec's transport checks write theirs there), and end its Glide
session at `grGlideShutdown`; the two runs must then agree call for call and, since the runs
draw step C, packet word for packet word (g2rec's `hash=` is left out: it covers the frames
before the timedemo, where the console's cursor follows the wall clock).

```bash
bash voodoo-cleanroom/minigl/wine/q2wine.sh [outdir]   # default out/q2wine/ (about 200 MB of Quake II)
```

2026-12-22, mglx 0.1.1: PASS. Both runs played the demo to its end (688 frames, 802 swaps)
with no stub and no UNSUPPORTED argument, and their streams agree: 212,747 lines, 44,082
vertices, 959 texel hashes. Left out of that comparison: the texels of the one texture
`glTexSubImage2D` updates, Quake II's dynamic lightmap. The game creates it from an
uninitialised array, so its bytes differ in every run (`q2wine.sh` says where; its test
checks that everything else is compared). This is Wine with a fake Glide: it says nothing
about the pixels a Voodoo draws, and nothing about speed.

2026-12-22, WP8's integration (step C): PASS. The two runs agree: 209,652 lines, 3,334
vertices as Glide calls (step C's fallback), 5,832 packets, 959 texel hashes.

**Step B against step C: `wine/q2pkt.sh`** (WP8). Quake II's demo1 over mglx and g2rec's fake
Glide four times, each under `MGLX_STRICT=1`: `runB` (`MGLX_TRANSPORT=0`, step B: Glide calls),
`runC` (step C as built), `runCc` (`MGLX_EMIT=c`) and `runCv` (`MGLX_VALIDATE=1`, vertex
continuation live). Three verdicts, in `verdicts.txt`:

- `health`: each run exits 0 and reaches the timedemo's line, no `!!!` line in either log, and
  each step C run's g2rec decoded the packets and vertices mglx's summary counts;
- `streams`: `voodoo2/tools/pktdiff.py stream` - the three step C runs' packet streams, word for
  word, over every timedemo frame (from frame 115: the 114 frames before the timedemo draw the
  console, whose cursor blinks by the wall clock, so they differ between any two runs);
- `tris`: `pktdiff.py tris` - step B's Glide calls and step C's packets reduced to one
  per-frame triangle list (strips and fans unrolled in GL's winding, every vertex's words in
  the layout in force), for frames 300-303, 400-403, 500-503, 600-603 and 700-703. Step B's
  calls are turned into packet words by the fork's packet oracle, run as a black box
  (`fork_pktref_seq`, built from `voodoo-cleanroom/build/v2fork-xport2`); `pktdiff.py`'s top
  comment says why that is not circular. A fan or polygon that step C sends partly as packets
  and step B clips whole has the same outline and other inner edges: such a region is
  accepted only when both sides have one orientation and the same boundary, and is counted.

```bash
bash voodoo-cleanroom/minigl/wine/q2pkt.sh [outdir]   # default out/q2pkt/ (about 1.1 GB of logs)
```

2026-12-22 (mglx 0.1.1 with step C, host and Wine only): `health PASS`, `streams SAME` - 688
frames, 493,662 packets, 3,091,591 lines, md5 `8961111165f112ba23c4ef440873f8ac` for the
asm emitter, the C emitter and the validated run alike - and `tris DIFFERS`: 44,021
triangles in step B, 44,015 in step C, 62 re-triangulated regions accepted, and 9 regions
that differ (frames 400-403 and 702). In each of the 9, step B's side is one clipped polygon
that is not convex on screen: Quake II's own vertices make a concave outline there (a turn of
-457 square pixels at (279.6, 29.1) in frame 400, others under 0.005). GL leaves such a
polygon undefined, and mglx culls each fan triangle on its own, so the two steps, which fan
from different vertices, keep different triangles. Which way to go is an open decision
(`CHANGELOG.md`); `test_minigl_wine.py` marks it XFAIL and fails any other difference.

## Run

On `.243` (plan section 5.3, WP10): `voodoo-cleanroom/voodoo2/v2run.py --gl-driver mglx
--gl-dll ../minigl/out/mglx.dll` stages the DLL game-local as `mglx.dll` and starts Quake II
with `+set gl_driver mglx`. mglx is never named `3dfxgl.dll` or `opengl32.dll`, and never
written into the staged library, until it has passed the gate and the user decides.

Off the box, the Wine runs above are the way to run it: `wine/run.sh` for mglsmoke,
`wine/q2wine.sh` and `wine/q2pkt.sh` for Quake II. They keep every log in their output folder:
mglx's log (`mglx_<mode>.log`, `run<n>/mglx.log`), g2rec's (`g2rec_<mode>.log`,
`run<n>/g2rec.log`), what the programs printed, and Quake II's `qconsole.log`.

**Step C's gate on `.243` is prepared, NOT RUN** (plan sections 1.3 and 6.5;
`voodoo2/plans/`, each plan's `why` says how to run it). In this order:

1. Before any step C run on silicon, a clean step C in the 86Box VM (plan section 6.4, step 4:
   `fifoscan`/`vmsup` decode mglx's packets, `MGLX_VALIDATE=1` clean, no CMDFIFO error, with
   `MGLX_CULL=sw` and `MGLX_HDRFIRST=1`). 86Box executes CMDFIFO words in the order they arrive
   (it has no hole counting), so the header-last order would show it the header slot's stale
   word: the VM runs with the header stored first and proves the packets' contents, not the
   store order. That silicon accepts header-last, including a packet at fifoStart right after a
   makeRoom wrap, is Q25, observed on the attended first `.243` run (step 3). Not done: WP8's
   integration ran on the host and under Wine only.
2. `xport_inert.json` (fps) and `xport_inert_shot.json` (pixels, read by `shotmatch.py
   --batch`): Quake II's own MiniGL 332ee07b over the lane's `out/glide2x_v2.dll` against the
   xport build (`results/xport2_1223/out/glide2x_v2.dll`, md5 `91c78e4a...`: fork
   `voodoo2-g3-xport2` `2c02e4c`, the deployed `e2706dd` plus the transport; it sends the colour
   unpacked, so mglx's packets with iterated RGB take the C body). Section 6.5's check
   that a glide2x with the transport is inert for a MiniGL that does not use it: fps within
   about 1 %, every window pixel-equal. No mglx run, so no step C.
3. `mglx_gate_c.json`, with `v2batch.py --reboot`, attended: a 332ee07b warm-up and a step C
   run with `MGLX_VALIDATE=1` (neither a timing), then A B T T B A A B T T B A A B T with sound
   off - A 332ee07b, B mglx as built (step C), T the same mglx.dll at `MGLX_TRANSPORT=0` (step
   B) - all over the xport build, the twelve pins of 6.5 in every cell, then a sound-on pair and
   `z_restore`. `voodoo2/gate.py` judges A against B as the 1.3 gate does, reports T beside it,
   and holds each mglx run to the step its arm stands for by its own log (`pkt: step C` and
   packets for B, `pkt: step B - MGLX_TRANSPORT=0` and none for T, one set of switches in every
   timing).
4. `mglx_shot_c.json`: `mglx_shot.json`'s windows over the xport build, so mglx's frames are
   step C's (over the old file mglx draws step B); its verdicts go to `gate.py --shots`. Its
   first cell is the same validated step C run, so the first step C run on silicon is a
   validated one whichever of 3 and 4 runs first.

Also prepared, NOT RUN (TASK B, 2026-12-23):

5. `xport2_inert.json` (fps) and `xport2_inert_shot.json` (pixels, `shotmatch.py --batch`): the
   same inert check under the MiniGL `.243` really runs, Kingpin's 1.48 (`4cfb7da7`, staged as
   `mgl148`). R is the lane's `out/glide2x_v2.dll` (`cff8df2d`), X the xport2 build. Ten timed
   runs R X X R R X X R R X with sound off, then ten with the launcher's sound. Pass: every
   window pixel-equal, and X's median within R's spread. No mglx run. `voodoo2/tools/inertjudge.py`
   judges the fps half; `gate.py` does not judge this batch.
6. `mglx_gate.json` (the step B M1 gate) runs 1.48 as an extra arm M:
   A B M M B A A B M M B A A B M. M is reported (its median, mglx / 1.48, 332ee07b / 1.48),
   never judged.
7. `tools/pkttime/run243.py --go` (plan c): `pkttime.exe` on `.243`. It runs step C's emitter
   bodies into memory: no Glide, no packet to the card (`tools/README.md`).

**No step C on silicon before 1, and then only attended (3 and 4).** Every other `.243` mglx
run draws step B, over a glide2x without the transport. On the command line `voodoo2/gate.py` REFUSES a batch whose mglx logs
do not prove that no packet was written (no `pkt: step C` line, the summary's pkt counters 0),
and so for every `--other-batch` (the shot and load batches). `tools/shotmatch.py --batch`
refuses such a window. `--step-c` lifts both, for 3 and 4 only (`v2run.mglx_packet_proof`;
`tests/python/test_v2_gate_stepb.py`).

Build mglx with step C into `out/` first (`make dll`): the `out/mglx.dll` in this tree on
2026-12-22 is from before step C.

## Step C (WP8)

Plan section 9.1 is the contract; `src/emit_pkt.c`'s top comment spells out how this file
keeps it, and `src/mgl_pkt.h` declares what the x87 loops share with it.

- **The transport.** After every `grSstWinOpen` (`wglCreateContext`) mglx asks
  `GetProcAddress(GetModuleHandleA("glide2x.dll"), "_fxV2XGetTransport@4")` for ABI 1 and keeps
  what it returns until `grSstWinClose`. The log says which step runs:
  `pkt: step C - transport ABI 1, flags 0x1 (vertex continuation live: forget() after mglx's
  packets), emitter x87 for the 7- and 9-word layouts, c for the rest, validator off` (or
  `emitter c (MGLX_EMIT=c)`, or `c (emit_x87.S not built)`), or `pkt: step B - <why>`
  (`MGLX_TRANSPORT=0`, no export, NULL, another ABI or size, a NULL member).
- **What it writes.** One packet 3 per run of vertices: independent triangles as BDDBDD (a
  multiple of 3, at most 15), strips and fans as a start of at most 15 vertices and
  continuations of at most 15, each quad as a fan of 4. An odd strip start flips the cull
  sign (bit 24) and its continuations keep it. The vertex words are Glide's layout:
  `*paramMask`, `*cullStripHdr` and `*vertexBytes`, read at each `mgl_validate`.
- **Never abandoned.** Every vertex is tested (outcode, W, x/y and Z limits, the R8 texture
  limit) before its first word is written; the header goes last; `*fifoPtr` and
  `*fifoRoom` move once per packet; nothing is written past the committed end. When a
  vertex cannot be sent, room runs out or the state serial moves, the batch's packets end
  at the last whole triangle (no packet, when that happens before the first) and step B
  draws the rest (`vtx.c`): a strip from the triangle after the last one sent, with its
  parity; a fan from vertex 0 and the last vertex sent; triangles and quads from the first
  one not sent. A layout that changed without a new serial sends the whole batch to step B.
  No Glide call is made with a packet open, nothing is sent under an LFB lock, and with V2TC
  set `forget()` comes before the next `grDraw*`.
- **Step B instead, for the whole batch:** a flat-shaded strip or fan with several colours,
  `GL_FRONT_AND_BACK` culling, a layout that names a TMU no unit draws through (an
  untextured scene needs Glide's untextured layout), and mglx's own culling with Glide's
  cull bit set. Each but `GL_FRONT_AND_BACK` (step B drops those triangles anyway) is logged
  once per attach.
- **The x87 loops** (`emit_x87.S`) take the 7- and 9-word layouts (X Y C Z Wb S0 T0
  [S1 T1], C being A, ARGB or PRGB) for triangles, strips and fans that are not flat-shaded,
  through the body contract in `emit_pkt.c`'s top comment; quads, flat runs and every other
  layout go to the C emitter, and `MGLX_EMIT=c` keeps the C emitter for all. They compute
  what `xform.c` and the C emitter compute, in the same order at PC24, so their words are
  the same bits. Each vertex's words go to the FIFO while the next vertex is computed, spread
  between its x87 instructions; a triangle's words are written only once it is kept. Their
  P54C schedule and per-loop instruction counts and clock estimates (about 181 clocks a
  vertex for the 7-word layout and 204 for the 9-word one: estimates from the P5 timing
  tables, not measured) are in the file's top comment.
  What a packet's last vertices leave held is **not** spread: no later vertex has x87 work
  to hide it in, so the loop stores it back to back on the way out (the flush) - the last
  triangle's 3 records for independent triangles and for a new strip or fan, 1 for a
  continued one: 21 or 27 words (7- or 9-word layout), about 159 or 204 clocks at 7.56 a
  word, for a start or triangles packet, 7 or 9 words (about 53 or 68) for a continued one.
  Over demo1's mix that is about 16,200 of a frame's 28,711 FIFO words and about 0.12M
  clocks a frame, against about 0.03M if those words could be spread (WP8 review). A start's
  could shrink to 1 or 2 records by draining two records a vertex once two are pending
  (about 0.03-0.04M clocks a frame back) at the cost of a second copy of each fast vertex,
  about 1 KB a layout on an 8 KB code cache; that waits for `.243` to time the loops (the
  open decision in `CHANGELOG.md`, WP8 review). `test_minigl_x87_emit.py` holds the loops
  to this schedule: no store run longer than 2 but a call's last, and the last no more
  than the records above.
  The run's fixed state - the matrix, the side planes in order, the W bounds and depth
  planes, the texture scales and slot offsets, the R8 limits, the colour word's masks - is
  prepared once per state in `mgl_pkt_prep` (`emit_pkt.c`: `pk_prep_for`, made again when
  `mgl_fold` moves `c->xf_serial` or a texture scale, the TMU map or the layout changes;
  under `MGLX_VALIDATE=1` checked at every batch and logged `!!!` when it was stale), so a
  call's setup and exit are 97-116 instructions, 225-267 before (WP8 review).
- **`emit_x87u.S` (plan F7, only under `MGLX_EMIT=asmu`)** adds three bodies under the same
  contract and for the same forms:
  - the unpacked 10-word layout (X Y R G B A Z Wb S0 T0): Quake II's models and particles;
  - the 9-word layout whose colour word is the alpha float (X Y A Z Wb S0 T0 S1 T1): its
    lightmapped world;
  - the 7-word layout of that kind. In demo1 only the sky uses it, and the sky is quads, which
    stay in C.

  Their words are the C emitter's on demo1's 19,160 recorded calls and on 3,445 edge cases
  (`tests/python/test_mglx_f7_bodies.py`). They are not the default until they are timed on
  .243 (`voodoo2/results/f7_1223/plan_243.md`, and `WHY.md` there).

  **2026-12-23, after F7's review.** Two reviews of the bodies returned 12 findings, and all 12
  were right. Each vertex now drains its record two words at a time, in clocks where the x87
  work waits. Two FXCHs that could not pair are gone, and the TRIS loop ends on a pointer
  compare. 6 and 25 lines of NOP fill move the bodies so that, by the model, their loops no
  longer share code-cache sets with the per-call code that runs beside them. That holds only
  while the link order holds. 120 edge cases were added for TMU 1's R8 limit. By the P5 model
  and plan c's measured factors, the 10-word body would take 405-418 clocks a vertex on .243
  against the C body's 808, and the bodies would save about 21-22 % of the reference frame,
  about 20-21 % in game once the FIFO bus is counted. That is a prediction: nothing here has
  run on a P5. `voodoo2/results/f7_1223/README.md` has the findings and the evidence.
- **Under unpacked colour** (the fork since `3184842`/`e2706dd`, which `.243` runs), 77 % of
  demo1's packet vertices are the 10-word layout X Y R G B A Z Wb S0 T0, and it goes to the C
  body. The 9-word layout (21.8 %) keeps the x87 body. By the P5 model, an x87 body for the
  10-word layout would save 0.41M clocks a frame, 7.5 % of `.243`'s frame. Plan c's run on
  `.243` said it pays, and F7 wrote it (`emit_x87u.S`, above), opt-in under `MGLX_EMIT=asmu`
  until `.243` times it: `tools/README.md`, `voodoo2/results/pkttime1223/`,
  `voodoo2/results/f7_1223/`. The 0.41M was the model alone. F7's estimate scales the model by
  plan c's measured factors and sets it against the C body's measured 807.7 clocks a vertex:
  1.13-1.17M clocks a frame for the 10-word body (`voodoo2/results/f7_1223/README.md`,
  section 5). It is still a prediction.

## The log

- `mglx.log` beside the DLL, or `MGLX_LOG`. `MGLX_LOG=off` writes nothing.
- The first line of each load: `mglx 0.1.N <git hash> <commit date> personality=<p> exe=<name>`.
- A load appends (Quake II's `vid_restart` reloads the DLL; the second load must not erase
  the first). **A runner deletes the log before a run it judges.** A log that is full when a
  load opens it starts again.
- `!!! STUB <name>` on the first call of a stub, `!!! UNSUPPORTED <what> 0x<value>` on the
  first unsupported argument. Every call is counted and the summary (at `wglDeleteContext`
  and at unload) lists each again with its count. `v2run.py` fails a run whose log holds
  either word.
- `MGLX_LOG_MAX` (262144) caps the file. The last 8 KB are kept for `!!!` lines and the summary.
  A log that dropped lines says so: `!!! log truncated at ...` when ordinary lines reach that
  reserve, and `!!! log full at ...` as its last line when even a `!!!` line no longer fits.

## Switches (plan section 4.12)

All are environment variables, read with `GetEnvironmentVariableA` when the first log line
is written or at `wglCreateContext`, and listed in the log's `switches:` line.

| switch | default | effect |
|---|---|---|
| `MGLX_LOG` | `mglx.log` beside the DLL | log path; `off` = no log |
| `MGLX_LOG_MAX` | 262144 | log size cap in bytes (at least 4096) |
| `MGLX_STRICT` | 0 | 1: the first STUB or UNSUPPORTED event ends the process, exit code 3 |
| `MGLX_TRANSPORT` | 1 | 0: step B even when the fork offers the transport. 2: the probe - look the transport up, check it as step C does, log one `pkt: step B - MGLX_TRANSPORT=2 (probe): ...` line, and stay at step B (no packet) |
| `MGLX_VALIDATE` | 0 | 1: each step C packet is built in a private buffer, every header field and word range checked, and copied to the FIFO only if it passes; a failure writes nothing, logs `!!! pkt: step C validator: ...`, raises UNSUPPORTED and turns step C off until the next `wglCreateContext`. Also makes the x87 loops' prepared state (`mgl_pkt_prep`) again at every batch and compares it with the kept one: a difference logs `!!! pkt: MGLX_VALIDATE: the asm's prepared state was stale ...` once and uses the new one |
| `MGLX_HDRFIRST` | 0 | 1: each step C packet is staged whole and stored header FIRST, then its words in address order - for the 86Box VM, which has no CMDFIFO hole counting (plan section 6.4, step 4). It proves the packets' contents, not silicon's header-last order (Q25), and stores every word back to back, so never a timing: `gate.py` refuses one. Logged only when set (`hdrfirst=1` in the `switches:` line and on the `pkt: step C` line) |
| `MGLX_EMIT` | the x87 loops when built | `c`: the C emitter only; `asm`: the x87 loops for the 7- and 9-word layouts; `asmu` (plan F7, opt-in): those, plus `emit_x87u.S`'s bodies for the unpacked 10-word layout and the 7- and 9-word layouts whose colour word is the alpha float. Read by `emit_pkt.c` at each `wglCreateContext`: not in the `switches:` line; the `pkt: step C` line names the emitter |
| `MGLX_IDENT` | 0 | 1: `GL_VERSION` gets ` [mglx 0.1.N]` |
| `MGLX_PERSONALITY` | by exe name | 332, 226, 145 or 148 (plan section 4.4; M1 implements 332) |
| `MGLX_IGNORE_ACTIVATE` | 0 | 1: no window subclass |
| `MGLX_CULL` | the emitters' default | `sw` or `hw` (plan section 4.7) |
| `MGLX_GUARD` | 0 | the guard band in pixels |
| `MGLX_FARCLIP` | 1 | 0: no far-plane clipping |
| `MGLX_D1` .. `MGLX_D8` | 0 | the quality options D1-D8 of plan section 7.2 (bits of `mgl_sw.opt`) |

## Who writes what

`src/mgl.h` is the contract between the modules: every shared struct, constant and
prototype, with the owner of each block. After WP0 one owner reviews every change to it.
`exports.txt` says which file implements each exported name; this table must say the same
(`tests/python/test_minigl_build.py` compares them). Everything not listed under a file is
a loud stub in milestone 1.

| file | package | what | exported names (milestone 1) | wglGetProcAddress names |
|---|---|---|---|---|
| `dll.c` | WP0 | DllMain, DllInitialize | DllInitialize | - |
| `log.c` | WP0 | the log, its cap, STUB/UNSUPPORTED lines, the switches, the counters, the formatter | - | - |
| `mem.c` | WP0 | memcpy, memset, memmove, memcmp; mgl_alloc/mgl_free; string helpers | - | - |
| `wgl.c` | WP3 | pixel format, context, swap and the swap interval, wglGetProcAddress (through mgl_ext_lookup), mgl_ctx_destroy | wglChoosePixelFormat, wglCreateContext, wglDeleteContext, wglDescribePixelFormat, wglGetCurrentContext, wglGetCurrentDC, wglGetProcAddress, wglMakeCurrent, wglSetPixelFormat, wglSwapBuffers | wglSwapIntervalEXT |
| `window.c` | WP3 | the window subclass, activation, the LoadLibraryA pin | - | - |
| `state.c` | WP4 | GL state, the Glide state cache, dirty bits, mgl_validate, glGetFloatv's non-matrix pnames (mgl_state_getf) | glAlphaFunc, glBlendFunc, glCullFace, glDepthFunc, glDepthMask, glDisable, glEnable, glGetError, glPolygonMode, glScissor, glShadeModel, glTexEnvf | - |
| `matrix.c` | WP4 | stacks, matrix operations, glGetFloatv (its matrix pnames; the rest through mgl_state_getf), mgl_fold | glDepthRange, glFrustum, glGetFloatv, glLoadIdentity, glLoadMatrixf, glMatrixMode, glOrtho, glPopMatrix, glPushMatrix, glRotatef, glScalef, glTranslatef, glViewport | - |
| `ident.c` | WP4 | personalities and strings (pure) | glGetString | - |
| `combine.c` | WP4 | texenv to Glide's combine arguments (pure) | - | - |
| `vtx.c` | WP5 | glBegin/glEnd, vertex attributes, the slot buffer, mgl_flush | glBegin, glColor3f, glColor3fv, glColor4f, glColor4fv, glColor4ubv, glEnd, glTexCoord2f, glVertex2f, glVertex3f, glVertex3fv | glSelectTextureSGIS, glMTexCoord2fSGIS, glMTexCoord2fvSGIS |
| `xform.c` | WP5 | transform, outcodes, window mapping (pure) | - | - |
| `clip.c` | WP5 | Sutherland-Hodgman in clip space (pure) | - | - |
| `emit_api.c` | WP5 | steps A and B | - | - |
| `emit_pkt.c` | WP8 | step C: the C emitter and the MGLX_VALIDATE validator (optional) | - | - |
| `emit_x87.S` | WP8 | step C: the x87 strip, fan and triangle loops (optional; declared in WP8's `src/mgl_pkt.h`) | - | - |
| `tex.c` | WP6 | texture objects, uploads, binds, the palette | glBindTexture, glDeleteTextures, glTexImage2D, glTexParameterf, glTexSubImage2D | glColorTableEXT, gl3DfxSetPaletteEXT |
| `texconv.c` | WP6 | format conversion (pure; declared in WP6's `src/mgl_tex.h`) | - | - |
| `texmem.c` | WP6 | the TMU allocator and LRU (pure; declared in `src/mgl_tex.h`) | - | - |
| `lfb.c` | WP7 | glClear, glDrawBuffer, glFinish, glReadPixels | glClear, glClearColor, glDrawBuffer, glFinish, glReadPixels | - |

Three choices here go beyond a literal reading of the plan. The first two are each a
one-word change in `exports.txt` (and the matching line of `src/mgl.h`) if the mgl.h owner
decides otherwise:
- Every wgl name is wgl.c's, `wglSwapIntervalEXT` included: it stores the interval in
  `c->wg.swap_interval`, and `wglSwapBuffers` passes it to `grBufferSwap`. Plan section 9.2
  lists "the swap interval" under WP7; the interval only ever reaches the swap call, which is
  wgl.c's (plan section 5.1).
- `glGetFloatv` is matrix.c's (plan section 5.1), though WP4 as a whole owns it: matrix.c
  answers the pnames it holds and asks state.c's `mgl_state_getf` for the rest.
- An interface inside one package (tex.c with texconv.c and texmem.c; emit_pkt.c with
  emit_x87.S) lives in that package's own header, `src/mgl_tex.h` or `src/mgl_pkt.h`, with
  `@owner` blocks that `gen_exports.py` reads; `src/mgl.h` holds only what crosses packages.

Elsewhere in this tree: `probe/` is WP2's probe, `wine/` WP9's harness (`wine/q2pkt.sh` is
WP8's), `replay/` WP14's
replayer (optional). `exports.txt` also feeds WP1's `mglspy`.

## Files of WP0

| file | what |
|---|---|
| `exports.txt` | the 368 exported names with their stack pops and ordinals, and the six extension names, each with its owner; a source file |
| `gen_exports.py` | `exports.txt` + `src/mgl.h` -> `out/mglx.def` and `out/stubs.c` (stubs, fallbacks, `mgl_ext_lookup`) |
| `glide2x.def` | the 56 Glide 2 functions mglx imports, all in 3dfx's stock `glide2x.dll` |
| `audit.py` | the checks of a built DLL |
| `mglx.rc` | the version resource |
| `src/mgl.h` | the contract (the package headers `src/mgl_tex.h` and `src/mgl_pkt.h` are WP6's and WP8's) |
| `src/mgl_glide.h` | our declaration of the Glide 2 subset (checked against the fork's headers by the test) |
| `src/mgl_transport.h` | the FIFO transport ABI 1 and the packet 3 header fields (step C) |
| `src/dll.c`, `src/log.c`, `src/mem.c` | the entry point; the log, switches and counters; the C runtime functions and the heap |
