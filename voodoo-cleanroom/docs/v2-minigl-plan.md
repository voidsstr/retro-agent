# An open MiniGL for the Voodoo 2 — `mglx` (plan)

**Lane:** clean-room (`voodoo-cleanroom`), Voodoo 2 on `.243`: Pentium 166 P54C (no MMX, CMOV,
FCOMI or SSE; RDTSC present), Windows 98 SE, DirectX 7, Intel 430HX, 128 MB with
`MaxPhysPage=4000` (Windows stays in the L2-cached 64 MB), one Voodoo 2 12 MB (4 MB frame
buffer, 2 x 4 MB texture), Cirrus 2D card with pass-through.
**Code:** `voodoo-cleanroom/minigl/` (MIT). The Glide side is our fork
`voidsstr/retro3dfx-glide`, branch `voodoo2-g3` (GPL).
**Status 2026-12-22:** milestone 1 is built (`minigl/`, mglx 0.1.1: steps A and B, commit
45623054; the runner side, 3f0fbdd7) and runs under Wine; nothing has run on `.243`. **WP8
(step C)** is built and integrated on the host and under Wine only: the fork's transport
(branch `voodoo2-g3-xport`), `emit_pkt.c` with the validator, the x87 loops of `emit_x87.S`,
g2rec's transport (fake mode decodes and checks every packet; proxy mode forwards), mglsmoke's
step C modes, and Quake II's demo1 compared step B against step C (`minigl/wine/q2pkt.sh`,
`voodoo2/tools/pktdiff.py`): the step C streams agree, and the triangles agree but for 9
clipped polygons that are not convex on screen (`minigl/CHANGELOG.md`, an open decision). Not
done for WP8: the VM step C (§6.3 step 4) and everything on `.243`; the plans are
prepared (`voodoo2/plans/xport_inert.json`, `xport_inert_shot.json`, `mglx_gate_c.json`,
`mglx_shot_c.json`), NOT RUN.
**Status 2026-12-21:** plan only. Nothing is built. Written from three independent design
readings (API subset, performance, picture quality; `docs/research/v2-minigl-1221/`) and checked against the files in §2.2.
An adversarial review on 2026-12-21 corrected it in place; what it changed and what it left
open is at the end of the file ("Review (2026-12-21)").

Numbers marked *(estimate)* are modelled or assumed. Every other number names its run or file.

Short forms used below:

| short | full path |
|---|---|
| `v2/` | `voodoo-cleanroom/voodoo2/` |
| `mgl/` | `voodoo-cleanroom/minigl/` (new) |
| `fork/` | `voodoo-cleanroom/build/v2fork-7ab0eb368d6d/glide2x/cvg/` (read-only export of fork `7ab0eb3`) |
| 332ee07b, 226, 1.45, 1.48 | 3dfx's MiniGL builds in `v2/out/minigl/`: `q2_3dfxgl.dll` (`332ee07b`, Quake II's own), `mgl226.dll` (`226edb25`, SiN), `mgl145.dll` (`d3d7c67f`, Half-Life), `mgl148.dll` (`4cfb7da7`, Kingpin) |

Glide builds: the readings worked from glide2x `12edd324` (fork `7ab0eb3`). The lane's
current build is `79b8644c` (fork `9b594e6`, `v2/out/BUILD.txt`, 2026-12-21T23:45:43Z), which
adds the `grLfbReadRegion` fix. 332ee07b imports `grLfbLock`/`grLfbUnlock`, not
`grLfbReadRegion`, so its demo path should not change; the gate measures both arms on one file
anyway. glide3x_v2 is now `318596e2`.

## 1. Goal and the go/no-go gate

### 1.1 Goal

Replace 3dfx's closed MiniGL (`3dfxgl.dll`) on the Voodoo 2 lane with our own, `mglx`. It must
be:
- our own code, MIT, in this public repo (§2);
- faster than 3dfx's MiniGL on the P166;
- at least as good in picture: pixel-identical to 3dfx's MiniGL in the shot cells.

### 1.2 Why there is room

`.243` is CPU-bound: 800x600 runs as fast as 640x480 (`v2/results/batch_20261221-171846_q2q1221`,
25.0/25.0 against 25.1/24.4 fps, sound on). Where the time goes, from the sampling profiler
`FX_V2_PROF`. All runs are Quake II demo1 640x480 over our glide2x `12edd324`. The figures are
shares of in-gate samples, recomputed from each `prof.txt` for this plan. fps under the sampler
are not timings.

| profile (`v2/results/`) | conditions | fps under sampler | MiniGL | `ref_gl` | our glide2x | `quake2.exe` | winmm | kernel32 |
|---|---|---|---|---|---|---|---|---|
| `20261221-144629_o2_prof` (332ee07b) | sound on, before MaxPhysPage | 19.1 | 33.8 % | 32.2 % | 17.1 % | 10.3 % | 3.5 % | 3.0 % |
| `20261221-175230_p_q2` (332ee07b) | sound off, cached box | 25.6 | 37.3 % | 35.5 % | 19.5 % | 3.7 % | 3.4 % | 0.6 % |
| `20261221-175335_p_k148` (1.48) | sound off, cached box | 26.9 | 34.7 % | 37.4 % | 20.0 % | 3.6 % | 3.6 % | 0.6 % |
| `20261221-175440_p_s226` (226) | sound off, cached box | 24.6 | 37.2 % | 34.5 % | 21.1 % | 3.6 % | 3.0 % | 0.5 % |

In `p_q2`, our Glide's 19.5 % splits as follows (nearest-symbol attribution with
`scripts/benchmarks/icdprof.py`):
- the asm triangle setup: the `_trisetup_cull_argb@12` family is about 10.3 % and
  `_trisetup_cull@12` about 4.1 %, about 14.4 % together;
- the 16-bit texture download (`__grTexDownload_Default_16_WideS`, the dynamic lightmaps) is
  2.5 %.

So the MiniGL plus Glide's triangle setup are about 52 % of the frame. A MiniGL sets both: its
own cost, and how many Glide calls it makes and in which form.

The task that commissioned this plan gives these as black-box facts already measured about
3dfx's MiniGL. This plan uses them only as cost numbers. Our designs below are textbook designs,
not derived from them.
- `glColor4f` costs about 60 instructions with store/reload pairs.
- The clipper is recursive over 5 planes with an fdiv per intersection (about 5.3 %).
- Vertices are processed one by one in immediate mode (12.6 % + 4.1 %).
- Every polygon leaves as separate `grDrawTriangle` calls. Per frame that is 3,662 calls:
  2,412 drawn, 1,250 culled by Glide's software cull, 56,870 FIFO words (39.1M triangle words
  over demo1). These are the VM's `V2FANSTAT` counts over demo1's 688 frames
  (`v2/results/20261220-100924_vm-fanstat`, `-101536_vm-fanstat-patterns`).
- `glArrayElement` is one of the 16-byte export entries (§4.1).

The same task carried an earlier estimate of +10-20 % fps for an open MiniGL.

### 1.3 Milestone 1 and the gate

**M1** is Quake II 3.20 demo1 on `.243`, mglx over our glide2x.

| check | pass condition | measured by |
|---|---|---|
| speed | median(mglx) ≥ 1.08 × median(332ee07b), and every mglx run is faster than every 332ee07b run | one `v2/v2batch.py --reboot` batch: same glide2x file for both arms, 640x480x16, sound off, a warm-up run, then 5 runs per arm interleaved ABBA (§6.5) |
| pixels | every clean frame of every shot window: 0 differing pixels outside the cursor mask | dense shot windows, two runs per build, frames matched by content (§6.6) |
| correctness | no `!!! STUB` or `!!! UNSUPPORTED` line in the mglx log; no `!!!` check from `v2run.py`; no dialog left open (`WINLIST`, class `#32770`); `qconsole.log` reports `688 frames` for demo1; the game folder is put back, and `config.cfg` names 3dfxgl again (§6.5) | `results.json`, `mglx.log`, `qconsole.log` |
| sound on | mglx is not slower than 332ee07b in one A/B pair with sound on | the same batch |

**The bar today *(estimate)*.** 332ee07b over our glide2x reads 29.0-29.5 fps with sound off:
- `v2/results/batch_20261221-165820_mgl1221`: 29.2 and 29.0;
- `batch_20261221-162224_mpp1221b`: 29.4 and 29.5;
- `batch_20261221-173315_tc1221`: mean 29.17 (3dfx's Glide: 29.10).

So +8 % is about 31.6 fps. The real bar is computed from the 332ee07b runs of the gate batch
itself.

**What +8 % takes *(estimate)*.**
- At 29.3 fps a frame is 166 MHz / 29.3 = 5.67M clocks.
- The MiniGL plus Glide's triangle setup are about 52 % of it (`p_q2` shares), about 2.93M clocks.
- +8 % means removing about 0.42M clocks per frame. So MiniGL plus setup must fall to about
  2.51M, a cut of 14 %.
- If Glide's setup stays as it is (step A, §3.2), the MiniGL alone must be about 20 % cheaper
  than 3dfx's.

**Checkpoints and stop rules.**
- **G-A, after step A** (the parity build). Stop and profile before step B if either holds:
  - mglx is more than 5 % slower than 332ee07b on `.243` (below about 27.8 fps, *estimate*);
  - its Glide call stream does not match 3dfx's in the VM (§6.4).
- **G-C, the M1 gate.** If speed or pixels fail, stop:
  - write what was measured into this file and `v2/README.md`;
  - ask the user;
  - start no later milestone.
- A pixel residue that cannot be removed is never accepted silently. It becomes decision
  **DN3** (§8.3).

**Margin.** The cost model (§3.3) gives +25-35 % as the planning figure and +14 % in its
pessimistic case *(estimates)*. A gate at +8 % leaves room for the model to be wrong. That holds
only if the bus time Glide's setup hides today does not stay with step C. If it does, the middle
case falls to about +24 % and the pessimistic case to about +8 %, on the gate itself (§3.3, "If
the bus is exposed"). WP13's reading says which applies, before WP8 builds the asm loops.

## 2. Clean-room record

### 2.1 Rules

These rules bind every work package.
- mglx is our own code, MIT, in the public retro-agent repo.
- Allowed reading:
  - the Voodoo 2 spec r1.16 (bitsavers `Voodoo2_Spec_r1.16_199912.pdf`) and the OpenGL 1.1 spec;
  - our own Glide fork (GPL);
  - id Software's GPL Quake II, Quake and Hexen II sources on GitHub, only to learn which GL
    calls, states and extensions the games make;
  - the export tables, import tables, strings and version resources of binaries;
  - black-box behaviour inferred from measurements (§2.4).
- Not allowed:
  - opening anything under `/home/voidsstr/development/retro-3dfx/"3dfx Driver Code"/` that holds
    3dfx OpenGL, MiniGL or LIBGL source (`SWLIBS/OPENGL`, `SWLIBS/3DFXGL`, `LIBGL` or similar);
  - disassembling 3dfx's MiniGL to reproduce its algorithms;
  - copying id's code;
  - copying GPL Glide code into mglx's MIT files.
- The four 3dfx builds in `v2/out/minigl/` are for black-box comparison only. Never commit them
  and never copy code from them. `out/` is gitignored (`voodoo-cleanroom/.gitignore:2`).

### 2.2 What was read for this plan

| source | what was taken from it | read by |
|---|---|---|
| Voodoo 2 spec r1.16 (pdftotext copy in the workflow scratch dir) | packet 3 header and word order (§11.3); hole counting (11.3.1.2); sSetupMode bits (5.69: the ping-pong inversion "happens during triangle strips"); S/T formats (5.3); clip registers (5.22); fbzColorPath, fogMode, alphaMode, fbzMode, clutData, textureMode, tLOD; texture port (§10, §12.2) | perf, quality; the synthesis re-read 5.69 and the packet 3 field table |
| OpenGL 1.1 | texenv table, alpha test, provoking vertex, mip-level rule, clamps, clip volume. Taken from knowledge, not re-read: check each rule against the 1.1 text while implementing | quality, perf |
| our Glide 2 fork (`fork/`, read-only) | `glide.h` (GrVertex layout, `GLIDE3_VERTEX_LAYOUT` only under `GLIDE3`), `glidesys.h`, `fxglide.h`, `gglide.c` (`_grUpdateTriPacketHdr`, `grClipWindow`), `gdraw.c` (`grDrawPolygonVertexList`, `grDrawPoint`), `xdraw2.asm`/`.inc`, `gsst.c` (grSstWinOpen defaults, GETENV uses), `gtex.c`, `ditex.c`, `gtexdl.c`, `xtexdl.c`, `digutex.c`, `distate.c`, `glfb.c`, `gpci.c`, `fifo.c`, `diglide.c`, `guclip.c`, `incsrc/cvgdefs.h`, `init/gamma.c`, `parse.c`, `video.c`, `sli.c`, `info.c`, `util.c`, `sst1init.h`; `swlibs/newpci/pcilib/fxvxd.c`; `swlibs/fxmisc/v2prof.h` | all three; synthesis |
| our Glide 3 fork (cvg) | `diget.c`: the `_grCommandTransportInfoExt2` transport | perf |
| id GPL Quake II `ref_gl` | which GL calls, states and extensions: `gl_rmain`, `gl_rmisc`, `gl_image`, `gl_draw`, `gl_rsurf`, `gl_mesh`, `gl_light`, `gl_warp`, `gl_model`, `qgl_win`, `glw_imp`, `gl_local.h` | subset, perf, quality; synthesis (`qgl_win.c` QGL_Init and `gl_rmain.c` R_BeginFrame, for the gamma putenv) |
| id GPL WinQuake GL, H2W | `gl_draw`, `gl_vidnt`, `gl_rsurf`, `gl_rmain`; the H2 lightmap code | subset, quality |
| the four 3dfx MiniGL builds | export and import tables, strings, version resources, PE headers (`objdump -p`). No disassembly | all three; synthesis (the export name sets are equal in all four; the export address layout; entry points; image bases) |
| staged titles (read-only share) | import tables of `quake2.exe`, `ref_gl.dll` (Q2, SiN, Kingpin) and `hw.dll`; strings; HL's `valve/hw/3Dfx*.cfg`; staged autoexecs; the Quake2Win9x tree listing | subset, quality; synthesis |
| mingw `libopengl32.a` | 368 decorated names (`@N`): 367 shared with 3dfx's table, plus `wglSwapMultipleBuffers` | synthesis |
| lane material | `v2/README.md`, `v2/out/BUILD.txt`, `v2/research/2026-12-19/01-03`, `v2/plans/*.json`, the results named in this file, `v2/v2run.py`, `v2/v2batch.py`, `v2/tools/g2shot`, `voodoo-cleanroom/tools/g2on3_wine`, the `tests/` patterns, `docs/glide2-h5-plan.md`, `docs/remaining-work.md`, `voodoo-cleanroom/CHANGELOG.md` (0.1.105 texround) | all three; synthesis |
| profiles | `scripts/benchmarks/icdprof.py`, nearest-export attribution of sampled addresses | synthesis |
| review (2026-12-21) | Quake II's GPL `ref_gl` and `win32` again, our fork's state, clear, cull and polygon code, the spec's hole counting and clamp bits; listed in "Review (2026-12-21)" at the end | the review |

About attribution: a line such as "~glScissor 18.2 %" means the sampled addresses fell after the
`glScissor` export entry, inside an internal function. It says where time went, not what the
code does. Nobody read that code.

### 2.3 What was not read or done

- No file under `/home/voidsstr/development/retro-3dfx/"3dfx Driver Code"/` was opened, nor any
  other 3dfx OpenGL, MiniGL or LIBGL source.
- No 3dfx MiniGL was disassembled.
- No fleet box or VM was contacted for this plan. No repository file other than this one was
  written. No process was killed.
- Two traps in this repo's own docs:
  - `v2/research/2026-12-19/03-opengl-path.md` line 101 suggests starting from 3dfx's leaked
    LIBGL. This plan rejects that.
  - `v2/README.md` names the vintage SGL ICD's `VC_CACHE.C`. Implementers must not open it.
- A correction: the performance reading's "3dfx's build exports 737 symbols" counted each
  `objdump` line twice. The export table holds 368 names.

### 2.4 New black-box runs — decision DN1

Most parity questions (§8.2) need new black-box runs of 3dfx's MiniGL:
- its Glide call stream, logged by our own recording glide2x (WP1);
- its GL input, logged by our own GL shim or by the games' own `gl_log 1` (Q2, SiN, Kingpin and
  HL carry id's QGL logger);
- its answers to our own probe program (WP2).

None of these reads or disassembles 3dfx code. The lane has done this before: `V2FANSTAT` counted
3dfx MiniGL's call patterns at the Glide boundary, and `v2/tools/g2shot` photographed 3dfx's
Glide.

The rule speaks of behaviour inferred from *existing* measurements. New runs stretch that wording,
so this is decision **DN1** for the user. The recommendation is yes.
- **If yes:**
  - Observers run the instruments and write `voodoo-cleanroom/docs/v2-minigl-observed.md`. It
    holds tables of GL input against Glide output, and nothing else.
  - Implementers code from that document, the GL spec and the Voodoo 2 spec.
  - Optional extra hygiene: observers and implementers are different agents.
- **If no:** mglx is written from the GL 1.1 spec and corrected from pixel diffs alone. Parity is
  then unlikely, and the pixel gate will probably need DN3.

### 2.5 How the tree enforces it

- `mgl/CLEANROOM.md` repeats §2.1-2.4 for implementers.
- `tests/python/test_minigl_build.py` has a tripwire over `mgl/`. It fails on:
  - the vintage SGL ICD's identifiers (`__glSST`, `SST_`-named source files);
  - SGI's 1991-1997 copyright line;
  - `UNPUBLISHED PROPRIETARY`;
  - the Glide licence header. Our fork's files carry the `3DFX GLIDE GENERAL PUBLIC LICENSE`,
    which is 3dfx's own licence, not the GNU GPL;
  - the internal labels of the fork's triangle asm (`tsuDataList`, `curTriSize`, `packCol`,
    `intArea`, `zArea`, from `xdraw2.asm`/`.inc`). An emitter adapted from `xdraw2` then fails the
    build.
- `emit_x87.S` (WP8) is written from the spec's packet 3 tables (§11.3) and the ABI in §9.1. Its
  author does not open `xdraw2.asm`, `xdraw2.inc` or `xdraw2.S` while writing it. The performance
  reading did read them, which is why this rule is written down.
- The GPL boundary:
  - mglx declares the Glide API itself in `mgl/src/mgl_glide.h`: types, constants, prototypes,
    the GrVertex layout. Interface values are facts. No GPL text is copied.
  - A host test compares every constant and offset with the fork's headers at test time.
  - The GPL half of the transport lives in the fork (WP8).

## 3. Architecture

### 3.1 The options

| option | how vertices reach the chip | for | against |
|---|---|---|---|
| **(a)** public Glide 2 | `grDrawTriangle`, `grDrawPolygonVertexList`, `grTexDownloadMipMapLevelPartial` | runs on 3dfx's stock glide2x and on ours; the same Glide as 3dfx's MiniGL, so an A/B changes one thing; no GPL change | Glide's per-triangle setup stays (about 14 % of the `p_q2` frame); Glide 2 has no strip call |
| **(b)** Glide 2 plus one private glide2x export | mglx writes packet-3 strips and fans straight into the CMDFIFO through `fxV2XGetTransport` | removes Glide's setup and its per-vertex colour repack: about 154 clocks per vertex against 3dfx's 503 *(estimate)* | needs our glide2x (falls back to (a) on stock); about 50 GPL lines in the fork; a packet error can hang the board |
| **(c)** Glide 3 (`glide3x_v2`) public API | `grDrawVertexArrayContiguous`, strips, fans | strips and fans in the API | 3dfx's MiniGL exists only for glide2x, so an A/B would change two things; Glide 3 applies state lazily; far less running time on `.243` |
| **(c')** Glide 3 with `_grCommandTransportInfoExt2` | the transport our glide3x already has (`v2/README.md`, COMMAND_TRANSPORT) | about as fast as (b) *(estimate)*; no new GPL code | as (c); over 3dfx's stock glide3x only the slower public API is available |

### 3.2 Decision: Glide 2, in three steps inside M1

Each step keeps the one before it as its fallback.

| step | what | why |
|---|---|---|
| **A** | Public Glide 2 only, with the same Glide call pattern as 3dfx's: one `grDrawTriangle` per triangle, Glide's software cull, `grTexDownloadMipMapLevelPartial` rows. | Call-stream parity: our Glide log can be diffed against 3dfx's exactly, and pixels follow from the stream. The speed comes from the MiniGL side alone (vertex path, colour, clip). Ends at checkpoint G-A. |
| **B** | Public Glide 2 with `grDrawPolygonVertexList` for GL polygons, fans and quads (one fan packet each, Glide's C loop). Strips and triangles stay on `grDrawTriangle`. This is the performance reading's option (a). | Fewer Glide calls with no GPL change. It still runs on stock glide2x. |
| **C** | The private transport `fxV2XGetTransport` (ABI 1) and our own packet emitters: a C emitter for every layout, and x87 asm emitters for the 7- and 9-word layouts. | Removes Glide's per-triangle setup. Falls back to B by itself when the export is absent or `MGLX_TRANSPORT=0`. |

- If step B already passes G-C, the gate is recorded for B. Step C then continues as a speed step
  and is gated again; it must keep the pixels equal too.
- Not in M1:
  - `fxV2XTexDownloadRect` (the performance reading's phase 2b). It waits for a trace of the real
    lightmap row traffic.
  - A texture-bind export. `grTexSource` is 0.8 % of the `o2_prof` frame, so it could save at
    most about 1 %.
- (c') stays as the hedge if the Glide 2 transport cannot be made safe.

**Why Glide 2:**
- 3dfx's MiniGL uses the same Glide, so the gate measures the MiniGL alone.
- Glide 2 applies state eagerly (`GR_FLUSH_STATE` is empty in our fork). `paramMask`,
  `cullStripHdr` and the vertex size are therefore valid as soon as a state call returns, which
  the transport needs.
- Every MiniGL title on the lane already uses glide2x, and our glide2x has the running time on
  `.243`.
- Steps A and B also run on 3dfx's stock 3.02.02 glide2x, so mglx never needs our Glide to work.

**Other decisions:**
- glide2x is a static import, as in 3dfx's builds.
  - Every imported name must be one of the 163 exports of 3dfx's stock glide2x
    (`v2/tools/g2shot/exports.txt`), so steps A and B load on stock Glide.
  - The transport is looked up with `GetProcAddress(GetModuleHandleA("glide2x.dll"),
    "_fxV2XGetTransport@4")`. If it is absent, mglx uses step B.
- Glide opens in `wglCreateContext`, so a failure returns NULL and Quake II reports it. If the
  observed call log shows 3dfx opening Glide elsewhere, follow it (Q5).
- State is validated lazily. GL calls set dirty bits, and `glBegin` applies only what changed,
  through the public Glide state calls.
- Modules split into two kinds:
  - pure "decide" code: no Win32 and no Glide calls, so host tests can include it (the
    `agent/shared/*.h` pattern);
  - thin "apply" code that calls Glide.
- Parity mode calls none of the Glide functions 3dfx's MiniGL does not import:
  `grGammaCorrectionValue`, `grDitherMode`, `grTexLodBiasValue`, `grTexNCCTable`,
  `grTexDetailControl`, `grAADraw*`, `grChromakey*`, `grLfbWriteRegion`. The one exception is
  step B's `grDrawPolygonVertexList`. It sets no state.

### 3.3 The cost model (performance reading; every number here is an estimate)

**Workload per frame** at 640x480: about 5,860 vertices (likely range 5,800-7,200) and about 900
glBegin/glEnd pairs. The call counts are measured in the VM (`V2FANSTAT`, §1.2); the split into
vertices is inferred.

**Clocks per vertex:**

| clocks per vertex | 3dfx | ours, step C (as planned; see "As built" below) |
|---|---|---|
| vertex processing | 189 | 82 |
| clip test and clipper | 60 | 9 (the slow path; the test sits inside the divide) |
| API, begin/end, state | 133 | 58 |
| Glide triangle setup | 121 | 5 (FIFO stalls), if the bus stays hidden; up to about 50 if it does not (below) |
| **total** | **503** | **154** (up to about 200) |

**MiniGL plus Glide triangle setup, per frame:**

| build | clocks per frame |
|---|---|
| 3dfx | 2.95M (from `o2_prof` shares of a sound-on frame) |
| ours, step A | not modelled: our GL layer with Glide's per-triangle setup as today; between 3dfx's and step B's; G-A measures it |
| ours, step B (the readings' option (a)) | about 1.40M (0.24M of it strips through `grDrawTriangle`, 0.21M Glide's C polygon loop) |
| (c), Glide 3 public API | about 1.18M |
| (c'), Glide 3 transport | about 0.90M |
| step C, staged-copy variant | about 1.08M |
| ours, step C | about 0.90M as planned; **about 1.9-2.4M as built** (WP8 review, "As built" below) |
| ours, step C, bus exposed (upper estimate, below) | about 1.20M (as planned) |

**Speed-up on demo1** (today 29.3 fps sound off, 25.05 sound on):

| case | assumption | sound off | sound on |
|---|---|---|---|
| base | profile shares exact, ours as modelled | 45.9 fps (+57 %) | 36.2 (+45 %) |
| middle | 85 % of the shares, ours × 1.25 | 38.7 (+32 %) | 31.6 (+26 %) |
| pessimistic | 70 % of the shares, ours × 1.5 | 33.5 (+14 %) | 28.1 (+12 %) |
| step B only, middle / pessimistic | | 34.6 / 30.3 (+18 % / +3.4 %) | – |
| step C, bus exposed: base / middle / pessimistic | ours 1.20M; the factors apply to the 0.90M only | 42.4 / 36.2 / 31.6 (+45 % / +24 % / +8 %) | – |

- Step B alone may fail the gate in the pessimistic case. Step C is what makes +8 % likely, if
  the bus stays hidden. If it does not, the pessimistic case lands on the gate.
- The planning figure is +25-35 % with sound off. **Re-based on the WP8 build below (WP8 review,
  2026-12-23): about +11 % to +23 % in the base case, and the middle and pessimistic cases no
  longer clear the gate** *(estimate)*.

**As built (WP8, re-based by the WP8 review, 2026-12-23)** *(estimate: instruction counts from
the built object, clocks from the P5 timing tables, workload from Quake II's demo1 under Wine -
nothing here has been timed on `.243`)*. The 154 clocks a vertex above was a design target. The
x87 loops as built (`minigl/src/emit_x87.S`, its top comment) cost more:
- one vertex, transformed, tested, packed and stored: about 181 clocks (7-word layout) and 204
  (9-word), against the 82 + 9 planned for "vertex processing" and "clip test". The loops do
  the work the plan put there, at the instruction counts the schedule needs (200 and 222).
- a triangle: about 40 clocks of control for independent triangles, 26 for a strip or fan once
  continued, 61-68 with mglx's own cull test (on in Quake II: `MGLX_CULL` default).
- a packet's end: the records still held are stored back to back, because no later vertex has
  x87 work to hide them in - 21 or 27 words for a start or a triangles packet, about 159 or
  204 clocks at 7.56 a word, 7 or 9 words for a continued one. §9.1's rules hold the backlog:
  the header goes last, and a vertex that might be abandoned (its triangle not yet past the
  cull test) is never written. The open decision on draining two records a vertex is in
  `minigl/CHANGELOG.md` (WP8 review).
- a call: its setup and exit, 97-116 instructions since the prepared state (`mgl_pkt_prep`,
  WP8 review; 225-267 before), plus the C wrapper's check of that state, about 60
  instructions a batch.

Demo1's step C workload, per timedemo frame (Wine, `q2pkt.sh`, 688 frames; g2rec's packet
logs and mglx's counters): 717.5 packets (456.9 7-word starts with 2,029.7 vertices, 69.7
independent-triangle packets with 876.6, 179.6 9-word starts with 824.3, about 11
continuations), 28,711 FIFO words, about 1,050-1,180 calls of the loops, about 1,200
triangles culled by mglx, and the prepared state made 29 times a frame (23,553 in 802 frames).

| per frame, step C's x87 loops | clocks |
|---|---|
| vertices written, about 3,750 | about 0.69M |
| vertices of culled triangles, transformed and never written: about 1,900 (the glVertex calls less the vertices written and those of the other paths; 1,200-2,400) | about 0.22-0.45M |
| triangle control and the cull test, about 3,100 triangles (1,900 kept, 1,200 culled) | about 0.2M |
| packet ends stored back to back (about 16,200 of the 28,711 words) | about 0.12M |
| call setup and exit, and the C side's check of the prepared state | about 0.12M (0.19M before the prepared state) |
| **the loops** | **about 1.3-1.6M** |
| the rest of mglx: the API, `mgl_flush`, `emit_pkt.c`'s C around the loops, step B's fallbacks (the batches step C refuses, about 410 a frame, and the clipped polygons, about 115, through Glide; mglx's counters over the run's 802 frames) | about 0.55-0.8M |
| **mglx as a whole** | **about 1.9-2.4M** (the plan's step C: 0.90M) |

Against the +8 % bar (§1.3: 2.95M today, 0.42M to remove) the as-built mglx must stay under
about 2.53M in the base case, 1.67M in the middle case (85 % of the shares, ours × 1.25) and
1.09M in the pessimistic one (70 %, ours × 1.5):
- base: passes, about 32.4-35.9 fps (+11 % to +23 %);
- middle: about 26.9-30.0 fps (-8 % to +2 %): fails;
- pessimistic: about 23.0-25.7 fps (-21 % to -12 %): fails, slower than 332ee07b.

What the model leaves out, all of which add: an FXCH right after an FSTP (about 4 clocks a
vertex), branch-target-buffer misses on the loops' `jmp *F_RET`, code cache misses (the two
layouts' loops are 7.3 KB of the P54C's 8 KB code cache), and, before the WP8 review, the
colour clamp's stubs on every channel at exactly 0 or 255 (all 567,365 9-word vertices of
demo1 had alpha 255, and 72 % of the 7-word ones; about 0.02-0.03M a frame the model never
counted, gone since the review).

So the next step is a measurement, not more asm: an RDTSC timing build of these loops on
`.243` (per call, per vertex, the packet ends, the C wrapper), then `mglx_gate_c.json` against
332ee07b. Until then the planning figure above is the base case's, and the gate may fail (§1.3,
G-C: stop, record, ask).

**Under unpacked colour (TASK B, 2026-12-23)** *(the mix measured under Wine; clocks from a
P5 model over a trace of the real code - nothing here has been timed on `.243`)*. Since fork
`3184842`/`e2706dd` our Glide 2 sends the colour unpacked, as 3dfx's 3.02.02 does. The 7-word
layout above (X Y ARGB Z Wb S0 T0) is then X Y R G B A Z Wb S0 T0, 10 words, and no x87 loop
takes it.
- demo1's step C vertices (Wine, `q2pkt.sh`, 688 frames): 77.0 % 10-word (the C body), 21.8 %
  9-word (x87), 1.2 % 5-word (C). A frame: 717.5 packets, 3,776 vertices, 37,433 FIFO words.
- The timing build asked for above exists: `minigl/tools/pkttime` runs the DLL's own step C
  objects over recorded demo1 batches into memory, with RDTSC. Under Wine its checks pass. Its
  instruction trace, replayed by `minigl/tools/p5model.py` on a P5 (Intel tables, pairing, AGI,
  BTB, all L1 hits, the FIFO at 7.56 clocks a word), gives `mgl_emit_pkt` and everything it
  calls, per frame:

  | case | clocks a frame |
  |---|---|
  | as built | about 2.43M |
  | the C body everywhere | about 2.64M |
  | an x87 loop for the 10-word layout too | about 2.02M |
  | the packed form as built (for scale) | about 1.99M |

- That model reads the 9-word loop at 273 clocks a vertex, against the 204 above, and the
  7-word one at 185 (181 above). A 10-word loop would save about 0.41M clocks a frame by it:
  7.5 % of `.243`'s 30.2 fps frame, over the 3 % bar `pktcost.py` sets.
- **Not written yet:** F7. `minigl/tools/pkttime/run243.py` (plan c) timed the bodies on `.243` on
  2026-12-23. With those rates `pktcost.py cost` says it PAYS: x87 bodies for every unpacked layout
  save 581,317 clocks a frame (10.6 %). The emitter as built costs 2.83M clocks a frame, 51.4 % of the
  30.2 fps frame (`voodoo2/results/mglx1223/pkttime/`).
  Evidence: `voodoo-cleanroom/voodoo2/results/pkttime1223/`.

**If the bus is exposed** *(estimate)*. The "5" in the clocks-per-vertex table assumes the FIFO
stores cost step C almost nothing. Nothing measured says so.
- 3dfx's 121 clocks of Glide setup per vertex are the asm setup's 14.4 % of the `p_q2` frame,
  about 0.82M clocks. They pay for 56,870 FIFO words a frame (2,412 drawn triangles, 23.6 words
  each) and the 1,250 triangles Glide culls.
- If the setup's own instructions cost about 60 clocks per vertex sent (7,236 sends, about 0.43M)
  and about 30 per culled triangle (about 0.04M), the rest, about 0.35M or 6 clocks per word,
  can be bus time hidden inside those 121 clocks.
- Step C still writes about 48,000 words a frame: about 5,860 vertices at 7 or 9 words, plus
  about 1,000 headers. With hardware culling, back faces still cost their words, where Glide's
  software cull sends none. (As built, with mglx's own cull on: 28,711 words a frame in demo1
  under Wine - WP8 review.)
- At 6 clocks per exposed word that is about 0.3M clocks a frame, or about 50 per vertex, that
  step C keeps. The P5's write buffers are a few entries deep, so a vertex's 7-9 stores issued
  back to back can stall even when the average rate is under the bus limit. The emit loop
  spreads them between FP instructions, and WP13 times both patterns.
- WP13's reading on `.243` settles it before WP8 builds the asm loops. If the exposed cost is
  near this bound, step C's value is the instructions it removes, and the gate's margin is gone
  in the pessimistic case.
- **WP13's reading, `.243`, 2026-12-22** (P54C 166 MHz, 430HX; `glide2x_v2.dll` `9e3a84c6`, fork
  `deaaaa4`; `voodoo-cleanroom/voodoo2/results/20261222-100457_fiforate/trace.log`, two passes
  that agree):
  - Back to back: **7.56 clocks a word**, the same with the chip idle and behind four full-screen
    clears. So the bus sets the rate (about 88 MB/s), not the chip's FIFO.
  - Spread between FP instructions: **7.73 clocks a word over 6.09 clocks of x87 work alone, so a
    store exposes 1.64 clocks.** The P5 overlaps the PCI write with the FP work.
  - **So the pessimistic bound above does not hold for a spread loop.** Step C's ~48,000 words cost
    about 0.08M clocks a frame exposed, not 0.3M. Issued back to back they would cost about 0.36M.
    The emit loop's store spreading (WP8) is therefore what step C's margin rests on. Keep the
    stores between FP instructions, and never batch a vertex's words at the end.
  - Quake II ran at 29.6 fps in that run, the same as without the switch (the self-test runs
    once, at the open).
- After the speed-up, 640x480 stays CPU-bound: about 41 of the card's 90 Mpix/s. 800x600 (about
  64) may become fill-bound.

**What the model rests on.**
- It was built on `o2_prof` (sound on, before MaxPhysPage). The three later `prof1221` profiles
  (sound off, cached box) give the same picture: MiniGL 34.7-37.3 %, glide2x 19.5-21.1 %.
- A measured calibration: the vertex continuation cut the FIFO triangle words by a third in the
  VM's count, and still lost 5.0-5.6 % on the cached `.243` (`batch_20261221-173315_tc1221`).
  On the P5 the instructions per vertex set the pace, not the FIFO words. The model is built on
  that.
  - The calibration does not separate the two costs. The continuation also added instructions per
    triangle, so a loss shows only that the words it saved were worth less than the instructions
    it added. At the 6 clocks per word allowed above, the saved third is worth about 2 % of the
    frame, which the added instructions could hide. WP13 measures the per-word cost directly.

**Hot-path design** (performance reading §4; WP5 and WP8 own it):
- A 64-slot vertex buffer, transformed at flush.
- One folded matrix M = depth range · viewport · projection · modelview.
  - It is rebuilt in double precision at the next glBegin after a change: about 150 clocks,
    about 100 times a frame. Under Quake II's PC24 that needs its own PC53 (§3.4); otherwise
    every product is rounded to 24 bits whatever the C type says.
  - Z' = A·row2 + B·row3 with A = 65535(f−n)/2 and B = 65535(f+n)/2, so `glDepthRange` and
    gl_ztrick's reversed ranges are exact.
- The projection is classified when it is loaded:
  - frustum: W = −z_eye, and near and far are integer tests on W's bits;
  - orthographic: no divide (2D);
  - anything else: the generic, slow test.
- Colour is converted at the `glColor` call.
- x87 precision PC24 with round-to-nearest inside the flush only, restored on every exit. Quake
  II already runs every frame at PC24 (§3.4), so under Q2 this is the caller's own word. mglx
  then only checks it (`fnstcw` and a compare) instead of loading it twice. Under a caller at
  another precision it is used only if it leaves the floats or the pixels unchanged (§3.4).
- The divide for vertex i+1 overlaps integer work only. The P5's FDIV (19 clocks at PC24, 33 at
  PC53, 39 at PC64) blocks every later FP instruction, an `fst` or `fstp` included. So vertex i's
  values are stored with FSTP before the `fdiv` issues. While it runs, they move into the FIFO
  with integer `mov`s, next to the near/far tests on W's bits.
- No float-to-int conversion is a C cast in a hot path. gcc's x87 code for `(int)f` is `fnstcw`,
  two `fldcw` (about 8 clocks each) and a `fistp`, about 20 clocks. Use the 2^23 magic add (as
  Glide's own colour pack does, `fxglide.h` `RGBA_COMP`) or an inline `fistp` under the flush's
  round-to-nearest. `audit.py` counts `fldcw` per hot function (§5.2).
- Packets are reserved whole, vertex words are written in address order, and the header is
  written last. This is legal with hole counting, which our glide2x relies on; it never writes
  `cmdFifoBump`.
  - The corollary: a packet with any vertex word written is never abandoned. Until its header is
    written, the header address is a hole, and command processing stops there (spec 11.3.1.2:
    the read pointer never passes aMin while the hole count is above zero). Abandoned, the packet
    leaves one of two faults: the hole is never filled and the chip waits for good, or a later
    write fills it and the chip runs the stale words behind it as commands. So every reason to
    refuse a packet is checked before its first store (§9.1, `mgl_emit_pkt`).
- The clipper (Sutherland-Hodgman in clip space) sits in a cold section.
- A guard band G starts at 0, which clips x and y like 3dfx's; it is swept later.
- Hot code is about 2.2-2.5 KB of the 8 KB I-cache. It shares that cache with `ref_gl`'s loops
  and, in steps A and B, with Glide's setup.
- The 8 KB D-cache does not allocate a line on a write miss. 64 slots (3 KB) plus 64 `MglWin`
  (84 bytes each with a two-TMU `GrVertex`, about 5.4 KB) are more than all of it. So steps A
  and B transform and emit in groups that stay resident. The group size is a WP5 measurement
  (perf M6).

### 3.4 Speed against parity

Pixel parity needs vertex floats essentially bit-identical to 3dfx's. The quality reading puts it
at one ulp moving about 0.05-0.1 % of coordinates to another 1/16 pixel at 640x480 *(estimate)*.
Several speed tricks change those floats: PC24, a folded double-precision matrix, another
multiplication order for texture coordinates.

The rule:
1. Step A reproduces the arithmetic that 3dfx's stream shows (DN1 observation, §8.2).
2. Each speed trick is then checked by the call-log diff in the VM: are the floats still
   bit-identical?
3. If the floats change, the trick stays only if it still passes the `.243` pixel check (§6.6).
4. Otherwise it is dropped, or the residue is recorded for DN3.

Matrices read back by `glGetFloatv(GL_MODELVIEW_MATRIX)` feed Quake II's own maths, so
`glRotatef`, `glFrustum` and the multiply order must match as well. Transcendentals (`fsin`/`fcos`
against a CRT `sin`) can differ between CPUs. So floats are compared on one machine only, and
`.243` is the arbiter.

**Quake II's own precision.** Quake II's main loop calls `_controlfp(_PC_24, _MCW_PC)` before
every frame (`win32/sys_win.c`, WinMain). So every GL call reaches the MiniGL at PC24, and 3dfx's
MiniGL computes at PC24 under Quake II unless it loads its own control word (Q7). Three things
follow:
- PC24 in the flush is the Quake II parity default, not a speed trick. The §3.4 rule matters for
  callers at another precision (M2 and later titles).
- C that is meant to compute in double, such as the matrix fold, computes with a 24-bit mantissa
  under Quake II unless it loads PC53 itself. The fold loads PC53 only if the observed matrices
  (Q12) show 3dfx's are double; otherwise it keeps the caller's word.
- An exact-float test must run at the caller's PC24. The host's SSE build of the pure modules
  (L0) cannot give those bits, so exact-float assertions live in the L0b x87 harness (§6.2). The
  Wine and VM runs inherit PC24 from Quake II itself, and `mglsmoke` sets it before its frame.

## 4. Milestone 1 scope

### 4.1 Export table

- **368 names**, as in all four 3dfx builds (their name sets are equal):
  - 337 `gl*`, including `glDebugEntry`;
  - 24 `wgl*`;
  - 6 `Glmf*`;
  - `DllInitialize`.
- Ordinal base 1, no forwarders, undecorated names in the table. The internal DLL name is
  `OPENGL32.dll`, as in 3dfx's builds (GLQuake and Hexen II import by that name, M2).
- Stack pops (stdcall `@N`): 367 names and their `@N` are in mingw's
  `/usr/lib/gcc/i686-w64-mingw32/13-win32/../../../../i686-w64-mingw32/lib/libopengl32.a`.
  - `DllInitialize@12` is added by hand. The pop assumes DllMain's signature. In 3dfx's builds
    it is an ordinary export, not the entry point (332ee07b: RVA 0x2240, entry 0xECE0).
  - mingw also lists `wglSwapMultipleBuffers`, which 3dfx does not export; leave it out.
  - Examples: `glBegin@4`, `glEnd@0`, `glVertex3fv@4`, `glColor4f@16`, `glColor4ubv@4`,
    `glReadPixels@28`, `glTexImage2D@36`, `glTexSubImage2D@36`.
- `mgl/exports.txt` holds the list with `@N`. `mgl/gen_exports.py` makes `mglx.def` and
  `stubs.c` from it. The full list, with the 58 M1 implementations marked, is Appendix A.
- What the export table shows about 3dfx's builds:
  - a run of 16-byte entries from RVA 0x1000: 302 entries in 332ee07b, 301 in 226 and 1.45,
    300 in 1.48. An entry that size cannot do real work itself; what each holds was not
    inspected. The run includes `glGetError`, `glGenTextures`, `glDeleteTextures`, `glHint`,
    `glPolygonMode`, `glArrayElement`, `glDrawArrays`, `glIsEnabled`, `glFlush`,
    `glReadBuffer`, `glFrontFace` and `glTexParameteri`, in all four builds;
  - version resources: 332ee07b is "3Dfx OpenGL 1.1 For Quake(TM)" 1.1.0.1 (1997-12-19,
    142,848 bytes), 226 is 1.4 (1998-10-21), 1.45 (1998-10-29), 1.48 (1999-03-07).
- Quake II's QGL table asks for 357 names, and 3dfx exports 355 of them. The two misspelt names
  (`glGetLevelParameterfv`/`iv`) come back NULL, as with 3dfx, and are never called.

### 4.2 Implemented in M1: 58 names

| group | names |
|---|---|
| 47 gl | glAlphaFunc glBegin glBindTexture glBlendFunc glClear glClearColor glColor3f glColor3fv glColor4f glColor4fv glColor4ubv glCullFace glDeleteTextures glDepthFunc glDepthMask glDepthRange glDisable glDrawBuffer glEnable glEnd glFinish glFrustum glGetError glGetFloatv glGetString glLoadIdentity glLoadMatrixf glMatrixMode glOrtho glPolygonMode glPopMatrix glPushMatrix glReadPixels glRotatef glScalef glScissor glShadeModel glTexCoord2f glTexEnvf glTexImage2D glTexParameterf glTexSubImage2D glTranslatef glVertex2f glVertex3f glVertex3fv glViewport |
| 10 wgl | wglChoosePixelFormat wglSetPixelFormat wglDescribePixelFormat wglCreateContext wglMakeCurrent wglDeleteContext wglSwapBuffers wglGetProcAddress, plus wglGetCurrentContext and wglGetCurrentDC (trivial; M2 needs them) |
| 1 | DllInitialize (returns TRUE, logs) |

- Off Quake II's default path, or trivial:
  - `glFinish` (gl_finish 0); `glScissor` (player-setup menu only); `glColor3fv` (the null
    model); `glScalef` (left-handed weapon); `glReadPixels` (screenshot);
  - `glPolygonMode`: FILL only;
  - `glGetError`: always 0, as 3dfx's 16-byte entry suggests. Errors are logged instead, never
    raised.
- Names for `wglGetProcAddress`, which returns non-NULL for exactly these seven (six functions;
  the last two names give the same one):

| name | stack pop | use |
|---|---|---|
| `wglSwapIntervalEXT` | `@4` | WGL_EXT_swap_control |
| `glColorTableEXT` | `@24` | GL_EXT_paletted_texture with the shared palette |
| `glSelectTextureSGIS` | `@4` | GL_SGIS_multitexture |
| `glMTexCoord2fSGIS` | `@12` | GL_SGIS_multitexture |
| `glMTexCoord2fvSGIS` | `@8` | GL_SGIS_multitexture (GLQuake, HL) |
| `gl3DfxSetPaletteEXT` | `@4` | 3DFX_set_global_palette, by the function's own name. None of 3dfx's four builds holds a "SetPaletteEXT" string, so they most likely do not answer it; mglx keeps it (until observed: Q22) |
| `3DFX_set_global_palette` | `@4` | the same function under the extension's name, which 3dfx's four builds hold among the names their `wglGetProcAddress` knows and which Hexen II asks for. It must be non-NULL because the extension is advertised; Hexen II stops with a Sys_Error otherwise. In `exports.txt` an `#alias` line, not a row (review 2026-12-22: the table had only the function's name, so Hexen II got NULL) |

- Every other name returns NULL with one log line. ARB and point-parameter names are always NULL.
  Which names 3dfx's `wglGetProcAddress` answers is checked with the probe (Q22); its table's
  strings also hold `gl3DfxNullExt`, which mglx does not advertise and answers NULL.

### 4.3 Stubs, and how failure shows

- The other 310 exports are stubs, generated from `exports.txt`. Each one:
  - pops the right number of bytes (`@N`), so a call never corrupts the stack;
  - returns 0, FALSE or NULL;
  - writes `!!! STUB <name>` to the log on its first call;
  - counts every call. The counts are written at `wglDeleteContext` and at DLL detach.
- A stub never shows a dialog and never reports silent success.
- `MGLX_STRICT=1` (Wine and VM only) ends the process with exit code 3 after flushing the log,
  so a test cannot pass over a stub.
- Implemented functions log once per unsupported argument with `!!! UNSUPPORTED <what> <value>`:
  an unknown `glEnable` cap, a non-FILL polygon mode, an unknown texture format, a
  `wglGetProcAddress` miss.
- `v2run.py` (WP10) and the Wine tests fail any run whose log holds either line.

### 4.4 Identity strings and personalities

| string | value, byte-exact |
|---|---|
| GL_VENDOR | `3Dfx Interactive Inc.` |
| GL_RENDERER | `3Dfx Interactive Voodoo(tm)` for the 332ee07b personality; `3Dfx Interactive Voodoo^2(tm)` for 226, 1.45 and 1.48 |
| GL_VERSION | `1.1` |
| GL_EXTENSIONS | `3DFX_set_global_palette WGL_EXT_swap_control GL_EXT_paletted_texture GL_EXT_shared_texture_palette GL_SGIS_multitexture ` (one trailing space) |

**Decision DN2, taken in this plan: the strings stay byte-exact.** The games choose code paths
from them:
- Q2, SiN and Kingpin lowercase the renderer and look for `voodoo` without `rush`
  (GL_RENDERER_VOODOO).
- Q1 needs the prefix `3dfx` or the word `Glide` for gl_max_size 256; H2 needs the prefix `3dfx`.
- HL picks `hw/3DfxVoodoo1.cfg` or `3DfxVoodoo2.cfg` from `Voodoo(tm)` or `Voodoo^2`.
- Q1 and HL search for `GL_SGIS_multitexture ` with the trailing space.
- An added ARB_multitexture moves HL and Kingpin off SGIS. point_parameters moves Q2's particles
  to GL_POINTS. compiled_vertex_array changes Q2's path. Without shared_texture_palette, GLQuake
  switches its 8-bit upload path on (its test is inverted).
- The games `strcpy` GL_RENDERER into 1000- and 1024-byte buffers.
- `v2/v2run.py` checks the renderer against `MINIGL_RENDERERS` and flags anything else with `!!!`.

**How mglx stays identifiable:**
- its RT_VERSION (`mglx 0.1.N`);
- the first line of its log;
- opt-in `MGLX_IDENT=1`, which appends ` [mglx 0.1.N]` to GL_VERSION (the ICD has carried its
  build in GL_VERSION since 0.1.83).

The renderer string cannot prove which DLL drew a run, but the log can (§6.5).

**Personality.** A table per build holds the strings, the colour-buffer count, the readback
defaults, and any mapping the probes show to differ between builds.
- Buffers, already measured by our Glide's `grSstWinOpen ok:` trace line (`v2/README.md`,
  `plans/lfb1221.json`): 332ee07b opens 640x480 with 2 colour buffers and 1 aux; 226, 1.45 and
  1.48 open 3 colour buffers and 1 aux. A triple-buffered personality needs glide2x `79b8644c`
  or later, because the older build corrupted frames when the third buffer was read back.
- It is chosen by exe name: `quake2.exe`, `glquake.exe` and `glh2.exe` → 332; `sin.exe` → 226;
  `kingpin.exe` → 148; `hl.exe` → 145.
- `MGLX_PERSONALITY=332|226|145|148` overrides it. The choice is always logged.
- M1 implements and tests 332 only.

### 4.5 The wgl contract (Quake II)

Q2's init order, from its GPL source (`qgl_win.c`, `glw_imp.c`) and the subset reading:
1. QGL_Init `putenv`s `SSTV2_GAMMA` and `SST_GAMMA` (g = 2·(0.8 − (vid_gamma − 0.5)) + 1, 1.6 at
   vid_gamma 1). Then it calls `LoadLibrary(gl_driver)` and `GetProcAddress` for every QGL name.
   A driver name without `opengl32` makes it a minidriver, so Q2 calls the DLL's own `wgl*`
   pixel-format functions.
2. ChangeDisplaySettings (fullscreen, 16 bpp). Then the window: class `Quake 2`,
   `WS_POPUP|WS_VISIBLE`, `WS_EX_TOPMOST`, at 0,0. Then `GetDC`.
3. `wglChoosePixelFormat` must be non-zero. Q2 asks DRAW_TO_WINDOW, SUPPORT_OPENGL and
   DOUBLEBUFFER, RGBA, 24 colour bits, 32 depth bits. mglx returns 1.
4. `wglSetPixelFormat` must return TRUE.
5. `wglDescribePixelFormat` fills in 16 colour bits (565), 16 depth bits, double buffer, no
   stereo, and returns 1. Q2 prints `GL PFD: color(16-bits) Z(16-bit)`.
6. `wglCreateContext` must be non-NULL. mglx opens Glide here:
   - `grGlideInit`, `grSstQueryHardware`, `grSstSelect(0)`;
   - `grSstWinOpen` at the client size from `GetClientRect(WindowFromDC(hdc))`, with 2 colour
     buffers and 1 aux buffer, as 332ee07b does (its trace reads `640x480, 2 colour buffer(s),
     1 aux`).
   - On failure it returns NULL, logs a line, and shuts Glide down again.
7. `wglMakeCurrent(hdc, ctx)` returns TRUE.
8. VerifyDriver: the lowercased renderer must not be `gdi generic`.
9. R_Init: four `glGetString` calls, the extension probes, the default state, the uploads.

**Resolution.** The M1 sizes are 640x480 (`gl_mode 3`, the bench) and 800x600 (`gl_mode 4`, one
Voodoo 2's maximum). Any client size Glide 2 names and the board can open is accepted. Any other
size is refused with a log line, never with a silent fallback.

**Refresh, colour format and origin** follow what 3dfx passes (Q4). Until that is observed, the
refresh is `GR_REFRESH_60Hz`, the CRT-safe value. Glide's own `SSTV2_SCREENREFRESH` override
still applies.

**Per frame:**
- R_BeginFrame calls `wglSwapIntervalEXT` when gl_swapinterval changed (v2run's `bench.cfg`
  sets 0), then `glDrawBuffer(GL_BACK)`.
- GLimp_EndFrame calls `glGetError`, then `wglSwapBuffers`.
- `wglSwapBuffers` makes exactly one `grBufferSwap(interval)` and returns TRUE. FALSE would make
  Q2 Sys_Error.
- That per-frame `glDrawBuffer(GL_BACK)` (GLimp_BeginFrame) calls `grRenderBuffer` only when the
  buffer changes. GL_FRONT is accepted (Q2's `gl_drawbuffer GL_FRONT`; GLQuake draws to it while
  loading, M2). GL_BACK_LEFT and GL_BACK_RIGHT come only with stereo, which mglx never reports.
- The `glGetString` results stay valid for the context's life, the `MGLX_IDENT` buffer
  included: Q2 keeps the pointers in `gl_config` and prints them again on `gl_strings`.

**Shutdown and vid_restart:**
- Q2's order is `wglMakeCurrent(NULL, NULL)`, `wglDeleteContext`, `ReleaseDC`, `DestroyWindow`,
  `ChangeDisplaySettings(0, 0)`, `FreeLibrary`.
- `wglDeleteContext` must leave nothing behind: `grSstWinClose`, `grGlideShutdown`, every
  texture freed, the window procedure restored.
- `wglMakeCurrent(NULL, NULL)` and `wglDeleteContext` return TRUE; Q2 prints an error line
  otherwise.
- vid_restart repeats everything in the same process, so Glide must close and reopen cleanly.
  It also unloads the DLL (R_Shutdown → QGL_Shutdown → `FreeLibrary`, `qgl_win.c`), and glide2x
  with it when nothing else holds it. The next load starts from fresh statics, and Glide runs
  its initialisation again (it re-reads its variables through msvcrt's copy of the environment,
  §4.10).
  On `.243`, 3dfx's exit runs grSstWinClose → sst1InitShutdown → grGlideShutdown → glide2x
  DllMain PROCESS_DETACH.

**DllMain** calls DisableThreadLibraryCalls and nothing else.
- At attach: no Glide call and no file I/O. GLQuake and Hexen II load the DLL before any window
  exists.
- At detach after `FreeLibrary` with a live context: log the summary and close Glide.
- At process exit (`lpReserved` non-NULL): flush the log only. Never call Glide there, because
  glide2x may already be detached.

**The window.**
- What the binaries show: 3dfx's builds import `WindowFromDC`, `GetClientRect`,
  `Get/SetWindowLongA`, `CallWindowProcA`, `GetActiveWindow` and `grSstControl`, and carry the
  string `GL_IGNORE_ACTIVATE`.
- The inference: they subclass the game window to switch the pass-through on activation.
- mglx does the same:
  - it subclasses at `wglCreateContext`;
  - on `WM_ACTIVATEAPP` it calls `grSstControl(GR_CONTROL_DEACTIVATE / ACTIVATE)`;
  - at `wglDeleteContext` it restores the old procedure, but only if its own is still the
    installed one; otherwise it logs and leaves it;
  - when it has to leave it, mglx pins itself with one `LoadLibraryA` of its own path. Then the
    game's `FreeLibrary` cannot unmap a window procedure that is still being called. Q2
    destroys its window before `FreeLibrary`; later titles may not;
  - `MGLX_IGNORE_ACTIVATE=1` turns all of this off.

**The video menu is keyed on the DLL name.** Q2's Video menu (`win32/vid_menu.c`) knows only
`3dfxgl`. With `gl_driver mglx` it shows "default OpenGL", and its apply sets `gl_driver
opengl32`, which is Windows' own OpenGL. So an mglx run never changes a mode through the menu; it
uses `+set gl_mode`, as v2run does. The gamma path is not affected: QGL_Init puts the gamma into
the environment before every load, whatever the DLL is called. Shipping as `3dfxgl.dll` (DN4)
removes the difference.

**Environment.**
- mglx reads its own switches with `GetEnvironmentVariableA`, once, at `wglCreateContext`, and
  logs them. It has no CRT.
- It sets no Glide variable in M1.
- 3dfx's builds import `SetEnvironmentVariableA` and carry `SST_DUALHEAD=1` (1.48 does not).
  Our fork reads `SST_DUALHEAD` in `swlibs/newpci/pcilib/fxvxd.c:169` through msvcrt `getenv`.
  When it is absent, the fork uses the auto-switching pass-through call (`GETLINEARADDR_AUTO`).
  Whether 3dfx sets it, and when, is Q14.

### 4.6 State (Quake II)

| GL | Quake II's use | Glide |
|---|---|---|
| `glBlendFunc` + GL_BLEND | SRC_ALPHA / ONE_MINUS_SRC_ALPHA; ZERO / SRC_COLOR (non-SGIS path only); ONE / ONE (not default) | `grAlphaBlendFunction` (rgb factors; alpha factors as observed) |
| `glAlphaFunc` + GL_ALPHA_TEST | GREATER 0.666 (2D, alias models, sprites) | `grAlphaTestFunction`, `grAlphaTestReferenceValue`. 0.666 is 169.83 on the 8-bit scale, so 169 or 170 is a parity question (Q10) |
| depth | LEQUAL; mask toggled; `glDepthRange` (0,1) and the weapon's (0,0.3); cleared every frame (gl_ztrick 0) by a depth-only `glClear` issued while GL_DEPTH_TEST is off (see `glClear` below); GL_DEPTH_TEST off for all 2D and for R_PolyBlend | `grDepthBufferMode` (Z unless observed otherwise, Q1), `grDepthBufferFunction`, `grDepthMask`; the range folded into the matrix. GL_DEPTH_TEST off means no depth test and no depth write (GL 1.1). So mglx turns Glide's depth test off and also sends `grDepthMask(FALSE)`, and re-applies the GL depth mask when the test comes back on. The spec does not say whether the chip writes the aux buffer with the depth enable clear and the write mask set; which form 3dfx uses is Q24 |
| `glClear`, `glClearColor` | every frame `glClear(GL_DEPTH_BUFFER_BIT)` at the end of R_BeginFrame, after its 2D setup turned GL_DEPTH_TEST off (`gl_rmain.c` R_Clear); `glClear(GL_COLOR_BUFFER_BIT)` in R_SetPalette; colour and depth inside a scissor for the player-setup model (R_SetupFrame, RDF_NOWORLDMODEL), also with the depth test off | `grBufferClear` clears depth only while fbzMode has both the depth enable and the aux write mask, and colour only with the RGB write mask (`fork/glide/src/gglide.c` grBufferClear). And `grColorMask(x, FALSE)` with the depth enable clear also drops the aux write mask. A clear that follows the GL state into Glide therefore clears nothing at all. So glClear sends, in this order: `grDepthBufferMode` (the context's mode, even while GL depth test is off); `grColorMask(colour bit and GL colour mask, FALSE)`; `grDepthMask(depth bit and GL depth mask)` last; the clip window = the scissor box while GL_SCISSOR_TEST is on, else the whole window, never the viewport; then `grBufferClear(colour, 0, depth clear value)`; then the cached state goes back. 3dfx's sequence and clear value: Q1, Q23 |
| `glEnable`/`glDisable(GL_TEXTURE_2D)`, per unit (`glSelectTextureSGIS`) | unit 0 off: R_PolyBlend (3D, the damage and pickup tints), Draw_Fill, Draw_FadeScreen, the null model, beams, shells, point particles. Unit 1 on and off around every multitextured world and brush-model pass (`GL_EnableMultitexture`, `gl_image.c`) | an input of the combine table, not a separate switch: unit 0 off gives colour only (iterated or constant colour, no TMU, no s/t in the vertex); unit 1 off gives one TMU; both on give the two-TMU entry (Q8). It also changes `paramMask`, and so step C's layout |
| GL_CULL_FACE, `glCullFace` | GL_FRONT in 3D, GL_BACK for the left-handed weapon, off in 2D | step A: `grCullMode` with Glide's software cull; the sign depends on the y origin |
| texenv | unit 0 REPLACE plus unit 1 MODULATE (world); MODULATE (alias, warps, alpha surfaces, particles) | `grTexCombine` per TMU, `grColorCombine`, `grAlphaCombine`, from the observed table (Q8) |
| `glShadeModel` | FLAT by default, SMOOTH for alias models | flat: the provoking vertex's colour on all three vertices. In GL 1.1 that is the last vertex of an independent triangle, vertex i+2 in strips and fans, the last vertex of each independent quad (4i) and of each quad-strip quad (2i+2), and the first vertex of a polygon. The rule holds across a flush split (§9.1) |
| matrices | 2D `glOrtho(0, w, h, 0, -99999, 99999)`; 3D `glFrustum` near 4, far 4096; `glGetFloatv(GL_MODELVIEW_MATRIX)`; stacks at least 2 deep, PROJECTION too | folded at glBegin; stacks 32 (modelview) and 4 (projection) |
| `glScissor` + GL_SCISSOR_TEST | player-setup menu only | `grClipWindow` = scissor ∩ viewport, flipped to the top origin (our `grClipWindow` does not flip, `gglide.c:1079`) |
| `glEnable(GL_SHARED_TEXTURE_PALETTE_EXT)` (0x81FB) | yes | accepted; no Glide call |

- Never used by Q2: polygon offset, fog, stencil, colour mask, clip planes, lighting, texgen,
  line width, point size, non-FILL modes, `glClearDepth`, `glFrontFace`, display lists,
  `glDrawPixels`, GL_CLAMP. If called, each is logged once.
- Glide state stays at `grSstWinOpen`'s defaults (`fork/glide/src/gsst.c`):
  - fbzMode RECTCLIP + ZBIAS + DRAWBUFFER_BACK (lines 1428-1431);
  - dither: `grSstWinOpen` asks for 4x4 (line 1461). With `SSTH3_ALPHADITHERMODE` at its
    default 1 (`gpci.c:789`), our `grDitherMode` (`gglide.c:1556`) sets 2x2 without alpha dither
    subtraction instead;
  - fog off;
  - gamma 1.3 (`gsst.c:1532`, `-DGLIDE_DEFAULT_GAMMA=1.3f` in `Makefile.mingw`); `.243`'s
    registry holds `SSTV2_R/G/BGAMMA` = 1.30.
- Our Glide 2 applies state eagerly: `GR_FLUSH_STATE()` is empty (`fxglide.h:420`), and
  `distate.c`, the lazy Glide 3 copy in the same tree, is not in `Makefile.mingw`'s object list.
- Parity mode never calls `grDitherMode`, `grGammaCorrectionValue` or `grTexLodBiasValue`.

### 4.7 Primitives and culling

| GL | step A | step B | step C |
|---|---|---|---|
| GL_TRIANGLES | `grDrawTriangle` each | same | BDDBDD packets, up to 5 triangles each |
| GL_TRIANGLE_STRIP, GL_QUAD_STRIP | `grDrawTriangle` each, in GL winding | same | strip packets; ping-pong handles the winding |
| GL_TRIANGLE_FAN, GL_POLYGON | `grDrawTriangle` (v0, vi, vi+1), in the order 3dfx's stream shows (Q13) | `grDrawPolygonVertexList` | fan packets: BDDDDD, then DDDDDD every 15 vertices |
| GL_QUADS (2D pics and console text; in 3D the sky box, sprites and R_PolyBlend's full-screen quad, which crosses all four side planes) | two triangles each, as observed | `grDrawPolygonVertexList` per quad | one 4-vertex fan per quad |
| GL_POINTS, GL_LINES, GL_LINE_STRIP | `grDrawPoint` / `grDrawLine` (debug cvars only in Q2) | same | same |

Culling in steps B and C is Q3 and Q21.
- Two ways:
  - hardware cull bits through `cullStripHdr`;
  - a software test in mglx: one area test per planar polygon, per triangle elsewhere.
- What is known:
  - The spec (5.69) says the ping-pong inversion "happens during triangle strips".
  - Whether the real chip also flips in fan mode is not verified.
  - 86Box flips in fan mode too (`v2/README.md`, vertex continuation section).
  - With culling on, our Glide's `cullStripHdr` has ping-pong enabled (`gglide.c`
    `_grUpdateTriPacketHdr`).
- A software test with a different epsilon or operation order than Glide's drops or adds slivers.
- The switch is `MGLX_CULL=sw|hw`. The default is set from `.243` shots.
- What the two settings mean (steps B and C; step A always uses `grCullMode` with Glide's
  software cull, as 3dfx does, Q3):
  - `sw`: mglx keeps `grCullMode(GR_CULL_DISABLE)` and culls every triangle and polygon itself,
    before any Glide call or packet. It uses the arithmetic of our Glide's own software cull
    (`GLIDE_TRI_CULLING`; a formula is a fact, the GPL text is not copied), so step A's pixels do
    not move. Leaving Glide's cull mode on is not `sw`: `grDrawPolygonVertexList` takes its
    header from `cullStripHdr` (`gdraw.c`), so step B would then cull in the chip, ping-pong
    included.
  - `hw`: `grCullMode(sign)`. `grDrawTriangle` still culls in software (our fork removes the
    hardware cull bit from `triPacketHdr`), while fans, strips and step C packets cull in the
    chip. The back faces then still cost their FIFO words (§3.3).

### 4.8 Clipping

- The near plane is always clipped. Nothing at w ≤ 0 reaches Glide.
- x and y are 12.4 fixed point in the chip (±2048). The parity start is G = 0: clip geometrically
  against the four side planes. `grClipWindow` also cuts at the screen edge. R_PolyBlend's quad
  (§4.6) crosses all four, so it is in every test that clips.
- **The far plane is a parity question, not a rule.** The plane set follows what 3dfx's stream
  shows at our Glide boundary: does geometry beyond the far plane reach Glide, and with what ooz
  (Q13)?
  - Until that is observed, WP5 clips the far plane behind a switch (`MGLX_FARCLIP=1`, the GL
    rule).
  - §1.2's "5 planes" is a cost fact, not a design input (§1.2 says so). With near and the four
    sides it would leave no far plane, so it may point to the answer, but only the observation
    decides.
- Whatever the plane set, every ooz mglx sends lies inside 0..65535, with a margin.
  - Glide never sets `SST_RGBAZ_CLAMP` (fbzColorPath bit 28; it is in `incsrc/cvgdefs.h` and set
    nowhere in `glide/src`). With it clear the Z iterator wraps: an integer part of -1 becomes 0,
    exactly 65536 becomes 65535, and anything else keeps its low 16 bits (spec, fbzColorPath
    bit 28).
  - So a vertex past the far plane, sent unclipped in Z mode, would draw at near depth.
  - The margin covers the iterator's start at the first pixel centre.
  - The depth mode itself is Q1. A W-buffer would change all of this.
- The slow path is Sutherland-Hodgman in clip space, in a cold section. Its intersection
  arithmetic must match 3dfx's (Q13).
- Never reorder draws. With blending, LEQUAL ties and the ztrick, draw order shows on screen.
- After M1, the guard band is swept over G = 0, 32, 128, 512 and the maximum, reading pixelsIn
  from `grSstPerfStats`. The maximum with a 16-pixel margin is 1,391 (x) and 1,551 (y) at
  640x480 *(estimate)*.

### 4.9 Textures

| GL internal format | Q2's use | Glide format | notes |
|---|---|---|---|
| `GL_COLOR_INDEX8_EXT` (0x80E5) | walls, skins, skies, the cinematic | `GR_TEXFMT_P_8` with the shared palette | lossless |
| 3 / GL_RGB from RGBA | lightmaps, 128x128 | RGB_565 | rounding as observed; expect truncation (Q9) |
| 4 / GL_RGBA when any alpha < 255 | fences, conchars, the particle | ARGB_4444; confirm against 1555 (Q9) | rounding as observed |
| GL_LUMINANCE, GL_INTENSITY, GL_ALPHA, GL_LUMINANCE_ALPHA, RGB5_A1 | M2 titles | INTENSITY_8, ALPHA_8, ALPHA_8, AI_88, ARGB_1555 | never NCC: 3dfx never loads an NCC table |

**Sizes and mip chains.**
- Power-of-two sizes, at most 256, down to 1x1. The aspect is at most 8:1; Q2 does not clamp it,
  so the paks are scanned for exceptions (Q18).
- GL levels 0..n become one Glide mipmap. 2D pics, the scrap, skies and lightmaps use level 0
  only.
- An incomplete chain under a mipmap filter does what 3dfx does (observed).

**Names.**
- 0 is the cinematic: a 256x256 P8 texture specified again every frame. It reuses one TMU slot.
- 1024-1151 are lightmaps, 1152 is the scrap, 1153 and up are images, up to about 2200.
  `glGenTextures` is never called.
- A direct table covers names up to 4095. Larger names go to a hash, with a log line.

**Filters, LOD and wrap.**
- Defaults are LINEAR_MIPMAP_NEAREST / LINEAR; conchars use NEAREST.
- *_MIPMAP_NEAREST maps to GR_MIPMAP_NEAREST, no mip filter to GR_MIPMAP_DISABLE, and
  *_MIPMAP_LINEAR as observed. The LOD bias stays 0.
- Q2 always uses REPEAT. GL_CLAMP maps to the TMU's edge clamp.

**Texture coordinates.**
- GL's [0,1] maps to Glide's 256-based range of the aspect. The scale, any offset and the
  multiply order must give bit-identical sow/tow (Q12).
- The TMU holds s/w and t/w as 14.18 fixed point (spec 5.3; `v2spec.txt` lines 1046-1070).
  - Shift s and t by whole repeats only for a primitive whose sow or tow would leave that range
    (R8). The shift changes the floats against 3dfx's, so other primitives are never shifted,
    unless 3dfx's stream shows it shifts them too (Q12).
  - In Q2's 3D the range is reached only close to the near plane. With oow = 1/w and near 4,
    oow ≤ 1/4 there, so |s| up to about 128 repeats of a 256-wide texture fits. The shift is rare.
    A scale on oow (Q12) moves this bound with it.

**Palette.** `glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT)` maps to
`grTexDownloadTable(GR_TEXTABLE_PALETTE)`, which Glide broadcasts to both TMUs (`gtexdl.c:232`). Q2
swaps the palette for cinematics and back.

**Memory.**
- Each TMU has 4 MB of its own.
- Start addresses are 8-byte aligned, and no level or mipmap crosses 0x200000. The base comes
  from `grTexMinAddress`, and the sizes from `grTexTextureMemRequired` and
  `grTexCalcMemRequired`. The top comes from `grSstQueryHardware`'s TMU RAM, because 332ee07b
  does not import `grTexMaxAddress`.
- Eviction is LRU per TMU with frame stamps.
- Never draw with an evicted or half-sent texture.
- Reuse memory mid-frame only after the in-order property is verified (Q19). Until then, defer
  the reuse.
- A sub-image update is never deferred or batched past a later draw.
  - Q2 overwrites regions of the dynamic lightmap page between draws in mid-frame (`gl_rsurf.c`,
    the multitexture path: `GL_MBind` unit 1, then `glTexSubImage2D`, then the surface). GL
    requires each draw to see the texels as they were when it was issued.
  - Our glide2x keeps the command order: its downloads are packet 5 writes into the same CMDFIFO
    as the triangles (`fxglide.h` `FIFO_LINEAR_WRITE_BEGIN`).
  - mglx keeps it by sending each update where the game issues it, as 3dfx's stream shows (Q20).
  - What stays open (Q19) is stock glide2x, and whether a texel write can overtake a triangle the
    chip is still drawing.
- `glTexImage2D` invalidates every TMU copy.
- The unit-to-TMU assignment follows 3dfx (Q8), because it also fixes the combine operand order.

**Host shadows.** Every level is kept in host memory in its Glide format, for eviction and for
sub-image updates. The peak is logged (R10).

**Sub-image updates (lightmaps).**
- Convert the dirty rectangle into the 16-bit shadow.
- Send whole rows with `grTexDownloadMipMapLevelPartial`, as 3dfx can (it imports it).
- Update every resident copy.
- After M1, if the trace shows the row traffic matters, a rectangle export follows. A 17-row
  update of a 128-wide lightmap costs 1,130 words as rows and 195 as an 18x17 rectangle.

### 4.10 Gamma, dither, video

All of these belong to Glide, and mglx calls none of the functions for them.
- **Gamma.** Games set the board gamma through the environment:
  - Q2 does it in QGL_Init before `LoadLibrary`, and again in R_BeginFrame when vid_gamma
    changes; the new value takes effect after a vid_restart.
  - Glide reads the variable once per load.
  - Our Glide reads it through the C runtime: `init/gamma.c:112` `GETENV("SSTV2_GAMMA")` →
    `sst1InitGetenv` → `myGetenv` (`init/parse.c:1058`) → `getenv`. A runtime's environment
    table is a copy taken when that runtime starts, so it can miss a later `putenv` from the
    game's own runtime (unverified on `.243`). That affects both MiniGLs; the fix is D9 in the
    fork.
- **Dither:** Glide's grSstWinOpen default.
- **Video:** the CLUT, video dither subtraction and the output filter.
- `FX_V2_SHOT` reads the back buffer before the CLUT and the filter, so none of these can change
  the pixel gate. Judging them needs eyes (§7.2, E7).

### 4.11 Screenshots (`glReadPixels`)

- Q2 calls `glReadPixels(0, 0, w, h, GL_RGB, GL_UNSIGNED_BYTE)` and writes a bottom-up TGA (F11
  in the staged autoexec).
- mglx reads the buffer 3dfx reads and converts 565 to 888 the way 3dfx does (Q17).
  - 332ee07b imports `grLfbLock`/`grLfbUnlock`; the other builds use `grLfbReadRegion`.
  - Until observed: the back buffer, as GL specifies for a double-buffered context.
- 332ee07b's gamma grab is opt-in (`QGL_GRAB_GAMMA`), so M1 does no post-processing.
- This is not on the gate path.

### 4.12 Switches

All are read once at `wglCreateContext` with `GetEnvironmentVariableA` and logged.

| switch | default | effect |
|---|---|---|
| `MGLX_LOG` | `mglx.log` beside the DLL | log path; `off` disables it. v2run sets `C:\V2\mglx.log` |
| `MGLX_LOG_MAX` | 262144 | log size cap in bytes; a `log truncated` line marks the cap |
| `MGLX_STRICT` | 0 | 1: the first stub or unsupported call ends the process (Wine and VM only) |
| `MGLX_TRANSPORT` | 1 | 0: step B even when the export exists |
| `MGLX_VALIDATE` | 0 | 1: step C copies each packet to a ring and parses it again, and makes the x87 loops' prepared state again at every batch to check the kept one (WP8 review) |
| `MGLX_HDRFIRST` | 0 | 1: step C stores each packet's header first, then its words in address order - the 86Box VM's order (§6.4 step 4), never a timing or silicon's; logged only when set |
| `MGLX_IDENT` | 0 | 1: ` [mglx 0.1.N]` on GL_VERSION |
| `MGLX_PERSONALITY` | by exe name | 332, 226, 145 or 148 |
| `MGLX_IGNORE_ACTIVATE` | 0 | 1: no window subclass |
| `MGLX_CULL` | from the `.243` shots | `sw` or `hw` (steps B and C) |
| `MGLX_GUARD` | 0 | guard band in pixels (after M1) |
| `MGLX_FARCLIP` | 1 | 0: no far-plane clip (§4.8; until Q13 is observed) |
| D1-D8 option switches | off | §7.2 |

The log never writes a line per frame. It writes one-time lines and the counters at the end, so
it cannot change a timing.

## 5. Files, build, versioning

### 5.1 Layout

Line counts are estimates.

```
voodoo-cleanroom/minigl/
  README.md            what it is; build, test, run
  CLEANROOM.md         §2 for implementers
  VERSION              0.1
  .buildnum            N; incremented by every build
  CHANGELOG.md         one entry per build that reached .243, with its md5
  Makefile
  exports.txt          the 368 names with @N (made once from mingw's libopengl32.a plus
                       DllInitialize@12, then reviewed; a source file from then on)
  gen_exports.py       exports.txt -> out/mglx.def, out/stubs.c
  glide2x.def          the glide2x names mglx calls, decorated as in v2/tools/g2shot/exports.txt
  audit.py             CPU audit, import and export checks of the built DLL
  mglx.rc              RT_VERSION
  src/
    mgl.h             200  context, vertex slot, module interfaces (WP0)
    mgl_glide.h       150  our declarations of the Glide 2 subset (WP0)
    mgl_transport.h    40  FxV2XTransport, ABI 1 (WP0)
    dll.c              60  DllMain, DllInitialize
    log.c             100  log file, caps, STUB and UNSUPPORTED lines, counters
    mem.c              50  memcpy, memset, memmove, memcmp; heap wrappers
    wgl.c             280  pixel format, context, swap, GetProcAddress
    window.c          100  subclass, activation
    state.c           350  GL state, dirty bits, validation at glBegin
    matrix.c          220  stacks, operations, glGetFloatv, fold, projection class
    ident.c            60  personalities and strings (pure)
    combine.c         150  texenv -> Glide combine arguments (pure)
    vtx.c             220  glBegin/glEnd, glVertex/Color/TexCoord, buffer, flush dispatch
    xform.c           120  transform, outcodes, window mapping (pure)
    clip.c            180  Sutherland-Hodgman in clip space (pure)
    emit_api.c        180  steps A and B
    emit_pkt.c        250  step C: C emitter and validator (pure core)
    emit_x87.S        350  step C: 7- and 9-word strip, fan and BDDBDD loops
    tex.c             400  objects, uploads, binds, palette
    texconv.c         150  format conversion (pure)
    texmem.c          180  allocator, LRU (pure)
    lfb.c              90  glReadPixels
  probe/mglprobe.c         WP2
  wine/                    WP9
  replay/mglreplay.c       WP14 (optional)
  out/                     gitignored (voodoo-cleanroom/.gitignore:2 matches minigl/out/):
                           mglx.dll, mglx.dll.full, mglx.def, stubs.c, libglide2x.a
```

The hand-written DLL source is about 4,000 lines *(estimate)*: steps A and B about 3,400, and
step C about 600 (`emit_pkt.c`, `emit_x87.S`). Tools and tests add about 3,500 lines *(estimate)*
outside the DLL (WP1, WP2, WP9, WP10 and the test files).

Elsewhere:
- `v2/tools/g2rec/`, `v2/tools/g2diff.py` and `v2/tools/shotmatch.py` (WP1);
- `v2/plans/mglx_*.json` and `v2/gate.py` (WP10);
- `tests/native/test_minigl_*.c` and `tests/python/test_minigl_*.py`;
- the transport export in the fork (WP8);
- `voodoo-cleanroom/docs/v2-minigl-observed.md` (WP11).

### 5.2 Makefile

- `CROSS ?= i686-w64-mingw32-`: gcc 13, the lane's toolchain.
- CFLAGS:
  `-std=gnu11 -O2 -march=pentium -mtune=pentium -mfpmath=387 -mno-mmx -mno-sse -mno-sse2
  -mno-3dnow -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables
  -fno-ident -Wall -Wextra -Werror=frame-larger-than=2048`.
- `emit_x87.S` goes through the same gcc (`-x assembler-with-cpp`).
- Link:
  - `-shared -nostdlib -e _DllMain@12 -Wl,--no-insert-timestamp -Wl,--image-base,0x6C800000
    out/mglx.def -lgcc -lkernel32 -luser32 out/libglide2x.a`;
  - `libglide2x.a` is made with `dlltool -m i386 -d glide2x.def`, from our own list, not from
    the GPL headers.
- The image base:
  - 332ee07b and Q2's `ref_gl.dll` both ask for 0x10000000; our glide2x asks for 0x6D200000
    (size 0x141000). These were read from the PE headers for this plan.
  - mglx takes a fixed base clear of those (0x6C800000 is a choice, not a measurement) and keeps
    `.reloc`.
- After the link:
  - `SOURCE_DATE_EPOCH=0` `strip -s` writes `out/mglx.dll`;
  - `out/mglx.dll.full` keeps the symbols for `icdprof.py`.
- `make check` runs `tests/python/test_minigl_build.py`.
- No CRT surprises:
  - mglx links no CRT; `mem.c` supplies the four mem* functions gcc may emit;
  - no stack frame over 2 KB, so no `___chkstk_ms`; large buffers are static or on the heap;
  - no TLS; no msvcrt.

**The imports mglx may have** (`audit.py` fails anything else):

| DLL | names |
|---|---|
| KERNEL32.dll | DisableThreadLibraryCalls, GetEnvironmentVariableA, GetModuleHandleA, GetModuleFileNameA, GetProcAddress, LoadLibraryA (only for the pin in §4.5), CreateFileA, WriteFile, SetFilePointer, FlushFileBuffers, CloseHandle, GetProcessHeap, HeapAlloc, HeapFree, GetTickCount, ExitProcess (only for `MGLX_STRICT`); optional QueryPerformanceCounter and QueryPerformanceFrequency |
| USER32.dll | WindowFromDC, GetClientRect, GetWindowLongA, SetWindowLongA, CallWindowProcA, wsprintfA |
| glide2x.dll | the `_gr*@N` and `_gu*@N` names in `glide2x.def`; each must be in `v2/tools/g2shot/exports.txt` |

- No GDI32, msvcrt, ntdll or advapi32.
- Every KERNEL32 and USER32 name above is in the Windows 95 API set. The build test checks them
  against that list. A missing import kills the process at load on Win98 with no message.
- **CPU audit:** the disassembly of `mglx.dll` must not contain `cmov`, `fcomi`/`fucomi`, MMX or
  SSE registers, `sysenter` or `ud2` (the regex of `v2/build-v2.sh` and `v2/tools/g2shot`).
- **x87 audit:** `audit.py` counts `fldcw` and `fnstcw` per function in `mglx.dll.full`. The hot
  loops of `vtx.c`, `xform.c`, `emit_api.c`, `emit_pkt.c` and `emit_x87.S` hold none. Each flush
  holds at most one save-and-restore pair (§3.3).
- **Reproducible:** two builds give the same md5.

### 5.3 Name, staging, version

- **Name.** The output is `mgl/out/mglx.dll`. `v2run.py --gl-driver mglx --gl-dll
  ../minigl/out/mglx.dll` stages it game-local as `mglx.dll`, starts Q2 with `+set gl_driver
  mglx`, and puts the game folder back afterwards.
- **Not 3dfxgl.dll yet.** It is never named `3dfxgl.dll` or `opengl32.dll`, and never written
  into the staged library, until it has passed the gate and the user decides. Then it goes
  through the staged-game fix loop (CLAUDE.md). `v2run.py` already refuses to stage a
  `--gl-dll` under either name (`GL_DLL_REFUSED`, `v2run.py:82`).
- **Version.** mglx's version is `mglx 0.1.N`, from `mgl/VERSION` and `mgl/.buildnum`. It is a
  series of its own: `voodoo-cleanroom/VERSION` and `.buildnum` (now 0.1.105) belong to the
  MesaFX ICD. The `mglx` prefix is always written, so the two 0.1.N series cannot be confused.
- **RT_VERSION:** FileVersion 0.1.N.0, ProductName `mglx`, FileDescription `mglx - open MiniGL
  for the Voodoo 2 (Glide 2)`, LegalCopyright MIT.
- **The first log line:** `mglx 0.1.N <git short hash> <build date> personality=<p> exe=<name>`.

## 6. Test plan

There are four levels, L0 to L3. A change moves up one level at a time and never reaches `.243`
first.

### 6.1 L0: host unit tests (`tests/native/test_minigl_*.c`)

- `tests/run_all.sh` compiles every `tests/native/test_*.c` with
  `$CC -std=c11 -O0 -g -Wall -I$NAT -I$NAT/stubs <src> -lm`, using `munit.h`.
- The tests `#include` the true source from `../../voodoo-cleanroom/minigl/src/`. It is tracked,
  so no pinned copy is needed. Only the pure modules are included.
- Each test cites its module and the row of `v2-minigl-observed.md` it encodes. Where parity and
  GL differ, it asserts both values.

| test | asserts |
|---|---|
| `test_minigl_matrix.c` | rotate/translate/scale/frustum/ortho products against hand values; stack depth and underflow; `glGetFloatv` column-major layout; projection classification |
| `test_minigl_xform.c` | pixel corners to window coordinates; the y origin; depth range to ooz in 0..65535, the weapon range (0, 0.3), GLQuake's ztrick pair (0, 0.49999) and (1, 0.5); outcodes; nothing at w ≤ 0 accepted |
| `test_minigl_clip.c` | near, far and side planes; every emitted vertex inside 12.4; no w ≤ 0; the polygon order kept |
| `test_minigl_color.c` | glColor conversion: k/255 comes back as k for every k; out-of-range clamp; the alpha reference per compare function (the 169.83 case); the provoking vertex |
| `test_minigl_clipwin.c` | scissor ∩ viewport to `grClipWindow`: both origins, edges 0, 1, H−1 and H, empty rectangles |
| `test_minigl_texconv.c` | every format and every input: the observed parity table and texround (D1); MSB-replication expansion |
| `test_minigl_texmem.c` | 8-byte alignment; nothing across 0x200000; LRU; nothing bound in this frame is evicted; specifying a texture again invalidates both TMUs |
| `test_minigl_combine.c` | texenv × base format × which units have GL_TEXTURE_2D on, to Glide combine arguments and `paramMask` (the observed table); unit 0 off gives colour only |
| `test_minigl_clear.c` | the Glide sequence for every GL clear: depth only with GL_DEPTH_TEST off (Q2's every frame), colour only, both inside a scissor, the GL depth mask off. Asserted against a small model of the fbzMode bits each Glide call sets: the depth enable, the aux write mask, the RGB mask, and `grColorMask`'s side effect with the depth enable clear. The clear must reach the bits `grBufferClear` tests; the clip window is the scissor box or the whole window, never the viewport; the cached state comes back |
| `test_minigl_flush.c` | splits on whole primitives (3 for triangles, 4 for quads, 2 for quad strips); strip parity and the fan centre kept across a split; one 12,288-vertex GL_TRIANGLES batch (Q2 draws all particles in one glBegin, up to 4,096); the flat-shading provoking vertex across a split |
| `test_minigl_packet.c` | step C, into a fake transport in host memory: header bits checked against `cvgdefs.h` values; word order per paramMask; room and wrap; restart parity; fan, strip and BDDBDD; the validator rejects bad packets. The §9.1 contract: a refused primitive writes no word and leaves `fifoPtr` alone; a vertex that fails late ends the packet at the vertex before it, with a header counting exactly the words written and no word past them; a changed state serial or a NULL transport refuses before the first store |
| `test_minigl_ident.c` | strings byte-exact per personality; selection by exe name |

These run in under a second, with no hardware.

These are host builds (x86-64, SSE arithmetic). They assert decisions, integers and tolerances.
An assertion on float bits belongs in L0b (§6.2), which runs the DLL's own x87 code at the
caller's PC24, as Quake II sets it (§3.4).

### 6.2 L0b: the built code on the host (`tests/python/`)

- **`test_minigl_x87.py`** follows the pattern of `tests/native/harness/icd_d3palsse_x86*.c` and
  `tests/python/test_icd_d3palsse_source.py`:
  - mingw-compile the module, then `objcopy -I pe-i386 -O elf32-i386`;
  - link it with a host `-m32 -ffreestanding -fno-builtin -fno-pie` driver
    (`ld -m elf_i386 -nostdlib`) and run it;
  - it SKIPs loudly when the tools are missing.
  - It asserts:
    - the asm emitters produce the same words as the C emitter for random and edge vertices;
    - the x87 control word is restored on every exit, and the x87 stack is empty after each call;
    - snapping and colour packing give the same bits under all four rounding modes and three
      precision controls of the caller;
    - the pure modules' float results (transform, clip intersections, ooz, colour) give the bits
      §3.4 requires, with the caller at PC24 as Quake II runs, and at PC53;
    - no hot function loads the control word inside a loop (the x87 audit of §5.2, run on the
      object file).
- **`test_minigl_build.py`** asserts:
  - 368 exports, with names and stack pops matching `exports.txt` and `libopengl32.a`; the
    internal name `OPENGL32.dll`;
  - the imports are within §5.2's list, and the glide imports are within
    `v2/tools/g2shot/exports.txt`;
  - the CPU audit passes; there is no msvcrt, no TLS, no `___chkstk_ms`;
  - RT_VERSION carries `mglx 0.1.N`, and two builds give the same md5;
  - the constants and GrVertex offsets in `mgl_glide.h` equal the fork's `glide.h`, `glidesys.h`
    and `cvgdefs.h`. GrVertex is x, y, z, r, g, b, ooz, a, oow at 0-8, then `tmuvtx[2]` of
    sow, tow, oow; GLIDE_NUM_TMU is 2. The test SKIPs loudly without the export tree;
  - the clean-room tripwire (§2.5).
- `bash tests/run_all.sh` runs the L0 C tests in its section [2] and these Python tests in its
  section [1] (pytest over `tests/`).

### 6.3 L1: Wine, over a recording glide2x

The pattern is `voodoo-cleanroom/tools/g2on3_wine`: a generated recording fake DLL plus a smoke
exe, run in docker `retro-wine:bookworm` under `timeout`. It passes only on
`^RESULT pass=[1-9][0-9]* fail=0$`.

**The fake glide2x** is WP1's `g2rec` in fake mode; one signature table serves both modes.
- It records every call with its arguments, and vertex floats as hex.
- Its canned answers:
  - `grSstQueryHardware`: one Voodoo 2, 2 TMUs, 4 MB each;
  - `grSstWinOpen`: TRUE;
  - `grLfbLock`: a fake buffer;
  - `grTexMinAddress` and the memory sizes;
  - `grBufferNumPending`: 0.

**`mgl/wine/mglsmoke.c`** is our own Win32 program. It makes a window and DC, then runs three
cycles of:
1. `LoadLibrary("mglx.dll")`, `GetProcAddress` for all 368 names and for the six extension
   names;
2. the pixel-format calls, `wglCreateContext`, `wglMakeCurrent`;
3. the four `glGetString` calls, compared byte for byte;
4. a scripted frame, with the control word at PC24 as Quake II sets it: a 2D quad, a textured
   fan, a P8 texture with a palette, a lightmap `glTexSubImage2D` between two draws of that
   lightmap, a multitexture fan, a clipped triangle. Then Quake II's own frame shapes: a
   depth-only `glClear` with GL_DEPTH_TEST off; an untextured R_PolyBlend quad (GL_TEXTURE_2D
   off, blend on, depth test off) that crosses all four side planes; and one GL_TRIANGLES batch
   of 300 triangles, more than one 64-slot buffer;
5. `wglSwapBuffers`, `wglDeleteContext`, `FreeLibrary`.

It then checks the recorded stream:
- one `grBufferSwap` per `wglSwapBuffers`;
- one `grSstWinOpen` per context;
- `grSstWinClose` and `grGlideShutdown` at `wglDeleteContext`;
- no Glide call during DllMain;
- a called stub writes `!!! STUB` and returns 0;
- `wglGetProcAddress` is non-NULL for the six function names of §4.2 (the host tests check the
  seventh name, `3DFX_set_global_palette`);
- before every `grBufferClear` made for a GL clear with the depth bit, the depth buffer mode is
  enabled, and the last `grDepthMask` comes after the last `grColorMask` and equals the GL depth
  mask. The clip window is the scissor box or the whole window;
- the untextured quad goes out with no TMU in the combine and no s/t in the vertex;
- the lightmap update sits between its two draws, in the order it was issued;
- the 300 triangles arrive whole and in order.

**`mgl/wine/q2wine.sh`** runs Quake II demo1 under Wine, mglx over the fake g2rec.
- It uses a scratch copy of `/mnt/retro-share/Files/Games-Library/Quake2Win9x` (`pak0.pak`
  184 MB, `pak1.pak` 13 MB, the exe and DLLs) for each run.
- Command line: `+set vid_fullscreen 0 +set s_initsound 0 +set vid_ref gl +set gl_driver mglx`,
  then the timedemo of demo1. `MGLX_STRICT=1`.
- Xvfb runs inside the container, with `--network none`. The host display `:23` is never used.
- It passes when all of these hold:
  - demo1 ends (`qconsole.log`);
  - no STUB or UNSUPPORTED line;
  - one swap per frame;
  - the step C validator is clean;
  - two runs record the same stream, apart from the known variation.

**With DN1:** the same Q2 run with 332ee07b gives a reference stream for `g2diff.py`. Under Wine
it is a call-stream reference only, never a pixel or float reference: the CPU and `fsin` differ
from the P54C.

**`tests/python/test_minigl_wine.py`** runs both, and SKIPs loudly when docker or the image is
missing. It takes minutes, and pytest in `run_all.sh` [1] collects every `tests/python` file, so
it runs only when `MGLX_WINE=1` is set and otherwise SKIPs with that reason. Run it before every
VM step.

### 6.4 L2: the 86Box VM

**Access.**
- W98BUILD has a Voodoo 2. Its agent is on `127.0.0.1:19930` (`v2run.py --port 19930`).
- Never use port 19931 or display `:23`; they belong to another VM.
- Run the VM under `v2/tools/vmsup.py` through `systemd-run` (CPUQuota 200 %, MemoryMax 2G), as
  `v2/README.md` describes.
- Book it in `docs/remaining-work.md`'s Running table first; another session uses it.

**Steps:**
1. **Load test.** mglx over our glide2x; demo1 runs to the end; the log proves the build; no
   STUB line; `WINLIST` shows no `#32770`.
2. **Call-log diff** (the 3dfx side needs DN1).
   - Stage `g2rec` in proxy mode in front of our glide2x:
     `--dll v2/tools/g2rec/out/glide2x.dll --stage G2NEXT.DLL=v2/out/glide2x_v2.dll`.
   - Run once under 332ee07b and once under mglx, frame-filtered.
   - `g2diff.py` compares sequences of (state, drawn triangle).
   - Target for step A: identical, apart from addresses, handles, texture placement, and the
     draws that also differ between two 332ee07b runs.
   - Those exceptions are written down as `g2diff.py`'s normalisation rules in the WP1 README
     before the first diff, each with the reason it is allowed. A rule added later, to make a diff
     pass, needs the same reason in writing.
3. **VM pixels** with `FX_V2_SHOT`. 86Box can differ by 1 LSB on y ties for some packet forms
   (the `_tc` result in `v2/README.md`), so packet-form differences are judged on `.243`.
   86Box also flips the cull sign inside fans, so steps B and C run with `MGLX_CULL=sw` in the
   VM; `hw` is judged on `.243` only (Q21).
4. **Step C**, with `MGLX_HDRFIRST=1`. 86Box's Voodoo 2 has no CMDFIFO hole counting (spec
   11.3.1.2): `vid_voodoo.c` stores a CMDFIFO word and counts it (`cmdfifo_depth_wr++`), and the
   FIFO thread reads words in address order as soon as the count moves (`vid_voodoo_fifo.c`,
   `cmdfifo_get`) - it runs the words in the order they arrive. mglx stores a packet's vertex
   words first and its header last (§9.1), so 86Box would parse the header slot's stale word:
   0, a packet-0 NOP, on the first lap; later a vertex's X as a header. (Read in the local
   86Box source, `~/retro-vm/86box/`, by the WP8 review, 2026-12-23; the review read MAME's
   `command_fifo::write`, whose below-aMin branch also releases the unwritten word, the same
   way.) `MGLX_HDRFIRST=1` makes mglx build each packet whole in its validator's ring and store
   the header first, then the words in address order, so in the VM:
   - `fifoscan`/`vmsup` snapshots decode mglx's packets; `MGLX_VALIDATE=1` is clean; no CMDFIFO
     error. That proves the packets' CONTENTS - the counts, the layout, the wrap.
   - It does not prove the store order silicon gets. That silicon accepts header-last, including a
     packet at fifoStart right after makeRoom's wrap, is Q25, observed on the first attended
     `.243` run (§6.5).
   - The other way, spec 11.3.1.2's hole counting added to the local 86Box, was not taken: it
     changes an emulator another session's VMs share, and 86Box's own CMDFIFO path is then no
     longer the one being trusted. It stays open.
5. **Eviction.** Set `SSTV2_TMU_MEMSIZE` lower (our Glide reads it in `init/info.c:296` and
   `607`). The picture must stay correct.
6. **Restart and activation.** Three vid_restarts in one run. One alt-tab: the pass-through must
   return to the 2D card.
7. **Sound on.** One run with sound.

VM fps decide nothing. 86Box charges little for sequential PCI writes (`v2/README.md`).

### 6.5 L3: `.243`

**Coordinate first.**
- `.243` is shared; book it in `docs/remaining-work.md`.
- `v2batch.py` holds autodeploy and waits for GAMESYNC to be idle.
- A reboot happens only through `--reboot`, which uses `safe-reboot.py`.

**Every run** uses:
`v2run.py --host 192.168.1.243 --game-dir E:\GAMES\Quake2Win9x --dll out/glide2x_v2.dll
--dll3 keep --cvar s_initsound=0 --gl-driver mglx --gl-dll ../minigl/out/mglx.dll [--shots ...]`.
Plan paths are relative to `v2/`; `v2batch.py` makes existing ones absolute.

**Both arms pin the renderer cvars this plan assumes**, as early `+set`s through `--cvar`. They are
`CVAR_ARCHIVE` (`ref_gl/gl_rmain.c` R_Register), so `.243`'s `baseq2\config.cfg` decides them
otherwise, and nobody has read that file.
- The pins: `gl_ext_multitexture 1`, `gl_ext_palettedtexture 1`, `gl_ext_swapinterval 1`,
  `gl_ext_compiled_vertex_array 1`, `gl_ext_pointparameters 1`, `gl_vertex_arrays 0`,
  `gl_finish 0`, `gl_texturemode GL_LINEAR_MIPMAP_NEAREST`, `gl_texturealphamode default`,
  `gl_texturesolidmode default`, `gl_modulate 1`, `gl_shadows 0`. (`vid_gamma` is left alone:
  it reaches only the environment and the CLUT, which the shots do not see.)
- Why they matter: with `gl_ext_multitexture 0` the world is drawn in two passes;
  `gl_vertex_arrays 1` sends the alias models through `glArrayElement`, which is a stub in M1;
  a trilinear `gl_texturemode` takes the `*_MIPMAP_LINEAR` mapping that is still unobserved;
  `gl_finish 1` adds a `glFinish` to every frame.
- An early `+set` is applied again after `config.cfg`, so it wins. The staged `autoexec.cfg`
  sets none of these (read for this review). It execs `fleetkey.cfg` (key binds) and
  `fleetres.cfg`, which nothing writes for this title: GAMERES has no Quake2Win9x rule and the
  title stages no FLEETRES payload.
- WP10 also DOWNLOADs `baseq2\config.cfg` into the batch folder before the first run. Its
  `config.cfg` backup and restore covers both arms, because Q2 writes the pinned values back at
  quit.

**The first step-C run on `.243` is attended.**
- A packet error hangs the board, and a Win9x box frozen in a full-screen Glide program needs a
  person ("Recovery on Win9x needs a person" in CLAUDE.md).
- So the first one runs after WP13's reading and a clean VM step C, with `MGLX_VALIDATE=1`, and
  with the user told beforehand.
- It is also the first run of the header-last store order: the VM ran header first (§6.4 step 4).
  It answers Q25 - the log reaching the end of the demo with no hang, and a packet at fifoStart
  after a wrap in it (mglx's `pkt` counters and `MGLX_VALIDATE`'s clean log).

**WP10 adds to `v2run.py`, for a `--gl-dll` run of mglx:**
- set `MGLX_LOG=C:\V2\mglx.log`;
- fetch the log with DOWNLOAD, never with EXEC `type` (the Win98 rule in CLAUDE.md); it is capped
  at 256 KB;
- require its first line to carry the version string found in the staged file (read on the
  host). If it is missing, the run gets `!!! mglx was staged and no log came back`;
- mark the run unverified on any STUB or UNSUPPORTED line.
- Note: `v2run.py` has uncommitted changes from another session. WP10 builds on whatever is
  committed by then.

**Plans** (`v2/plans/`):

| plan | cells | purpose |
|---|---|---|
| `mglx_m1load.json` | one 332ee07b cell, one mglx cell, no shots | does it load and run on silicon |
| `mglx_shot.json` | per window: 332ee07b twice, mglx twice. Windows: swaps 140-160, 340-365 and 540-565 with the default splash (as `mglshot1221.json`), and 245-276 with `FX_GLIDE_NO_SPLASH=1` (as `tgt1221.json` and `lfb1221.json`). One more window at 800x600 (`gl_mode 4`, the other M1 size: the clip window and the 12.4 ranges change with it). One window per run; about 30 MB of BMPs per run on C: (more at 800x600) | the pixel gate; not timings |
| `mglx_gate.json` | `--reboot`; a warm-up 332ee07b cell (`"timing": false`); then A B B A A B B A A B (5 each); then one sound-on pair | the speed gate |
| optional, separate batches | 1.48 (`mgl148`, the fastest 3dfx build: 30.2-30.6 in `mgl1221`); mglx with `MGLX_TRANSPORT=0`; mglx on stock glide2x (`--dll stock`); one 800x600 A/B pair (the gate stays 640x480) | context, and proof of the fallbacks |

- **Every plan ends with a `z_restore` cell** (`--gl-driver 3dfxgl`, `"timing": false`), as
  `plans/mgl1221.json` does. Quake II saves `gl_driver` into `baseq2\config.cfg` at every clean
  quit, and `v2run.py` does not put that file back. After a last mglx run the player's next
  start would ask for an `mglx.dll` that is no longer there. WP10 also makes `v2run.py` back up
  and restore `config.cfg` around a `--gl-dll` run; the `z_restore` cell stays as the check.

- **`v2/gate.py`** reads the batch's `summary.json` and the shot verdicts, then prints PASS or
  FAIL with the numbers: both medians, the ratio, min(B) against max(A), and the pixel table.
- **A new glide2x for step C** (the transport export) is first checked inert under 332ee07b:
  fps within about 1 % of the old build, and shots pixel-equal. Only then does the gate run both
  arms on it.
- **Profiles** of mglx (`--prof`, perf M6) check the clocks per vertex. They are never timings.

### 6.6 Frame comparison

Swap numbers do not name demo frames. Level-load swaps depend on timing (`mgl1221`), and with
`FX_GLIDE_NO_SPLASH` our glide2x's frame n is 3dfx Glide's n+1 (`lfb1221`). Quake II also draws
some content at random: two runs differ in blood particles (`lfb1221`: up to 333 pixels more
than 8 apart, all in particles) and in the console cursor's blink (36 pixels at swap 150). So:
1. Capture the same dense window of consecutive swaps in four runs: 332ee07b twice (R1, R2) and
   mglx twice (M1, M2).
2. Match by content. For each frame, take the frame of the other run within ±3 swaps that has
   the fewest differing pixels. The best match must be unique, with the second best clearly
   worse. Otherwise the cell is reported as ambiguous, not passed.
3. Classify each matched frame. **Clean:** R1 and R2 differ in nothing but the cursor blink,
   which is masked. **Noisy:** R1 and R2 differ anywhere else (particles).
4. **Pass:** in every clean frame, M1 and M2 equal R1 outside the cursor mask, pixel for pixel.
   Each window must hold at least 20 clean frames. Together the windows must show all of these,
   or more windows are added:
   - the world, an alias model, the weapon, the HUD and a 2D picture;
   - a damage or pickup tint (R_PolyBlend: untextured, blended, clipped on four sides);
   - a water or warp surface and an alpha surface;
   - the sky;
   - a sprite or a beam;
   - a dynamically lit surface (lightmap sub-image updates in mid-frame);
   - console or notify text.
   The gate does not pass while any item is missing from the windows' combined coverage.
   `shotmatch.py` reports which items each window covers, from the mglspy log of that window.
5. Noisy frames are reported, never passed: the differing pixels of M1 against R1, next to those
   of R2 against R1. A count well above R2's, or a difference outside the particles, is looked
   at by a person.
6. A difference found only between builds can still be the game's. Quake II may draw some frames
   from real frame time, and mglx changes the frame times (unverified; R20). Before calling it a
   mglx defect, compare that frame's GL input in both runs with mglspy (WP1; it records the
   game's calls only). The same input with different pixels is mglx's. Different input is the
   game's, and the frame counts as noisy.
7. Report per frame: differing pixels, the largest channel delta, bounding boxes.
8. A residue along edges whose vertex floats differ by ulps is a defect to fix (match the
   arithmetic). It is not noise.

`v2/tools/shotmatch.py` does steps 1-5 and 7 (WP1), with host tests on synthetic frames. Existing
332ee07b references: `v2/results/20261221-171252_shot_q2/` (swaps 150, 350, 550 and 750) and
`v2/results/batch_20261221-174525_mglshot1221`. The gate captures its own 332ee07b frames in the
same batch anyway.

**What this method cannot see, and the replay that would.** A noisy frame is never passed, so
particles are never checked, nor any content that follows real frame time. WP14 (optional, §9.2)
closes that gap:
- mglspy records the game's GL input for a window once, texture data included;
- our own replay program feeds the same stream into each MiniGL on `.243`;
- every replayed frame is then clean, particles included.
The 3dfx side of a replay is a DN1 run.

## 7. Later milestones

### 7.1 Titles

Each title is tested against the MiniGL its own tree ships; md5 the tree's copy.

| milestone | title (3dfx build it ships) | what it adds |
|---|---|---|
| M2 | GLQuake (332ee07b, as `OPENGL32.DLL`) | the `OPENGL32.DLL` file name and 50 static imports. Beyond M1: glColor3ubv, glHint, glReadBuffer, wglGetCurrentContext/DC, glBindTexture through GetProcAddress. GDI's ChoosePixelFormat/SetPixelFormat/SwapBuffers forwarding to our wgl exports. GL_BLEND texenv on unit 1 over L8 lightmaps (Cf(1−Ct), env colour 0). glTexSubImage2D GL_LUMINANCE row ranges. The ztrick: glDepthRange (1, 0.5) with GEQUAL and no depth clear. Blends ZERO / ONE_MINUS_SRC_COLOR and ONE / ONE (dlight fans). glScalef in the alias modelview. glDrawBuffer(GL_FRONT) while loading. Renderer prefix `3dfx`. Needs a GLQuake timedemo runner (demos 1-3); `v2run.py` runs Quake II only. The biggest quality win is texround (D1) on every texture |
| M3 | Hexen II (332ee07b) | 3DFX_set_global_palette (`gl3DfxSetPaletteEXT`); internal format 1 with GL_COLOR_INDEX against that palette; blend ONE_MINUS_SRC_ALPHA / SRC_ALPHA; `glAlphaFunc(GL_ALWAYS, 0)`; GL_CLAMP set between glBegin and the first glVertex (what 3dfx does there is unmeasured, so do not reject state calls inside Begin/End without checking); a whole-lightmap glTexImage2D every frame; the ztrick; no multitexture |
| M4 | SiN (226) | the 226 personality (renderer `Voodoo^2`); detail textures, env maps, portals, 8-bit luminance uploads, the GL_EXT_texture_palette branch; `grLfbReadRegion` screenshots; 3 colour buffers (glide2x `79b8644c` or later). SiN 1.11's timedemo runs at 11.6-12.0 fps (`v2/results/sin.csv`). The quality reading says a SiN shot run produced no frames; no such run is under `v2/results/`, so check that first |
| M5 | Kingpin (1.48) | the ARB-first probe stays on SGIS with the 3dfx string; fog through `guFog*`, `grFogTable` and `grFogColorValue` with 3dfx's oow scale; `grTexMaxAddress`; detail textures |
| M6 | Half-Life and CS 1.6 (1.45) | the QGL path with `-gldrv`; `glPolygonOffset` to `grDepthBiasLevel` (gl_polyoffset 4; sign and size observed); the ztrick; overbright and spriteblend blends; per-texture palettes (GL_EXT_paletted_texture against one hardware palette); SSTV2_GAMMA; no texround while gl_dither is 1 |

### 7.2 Quality beyond 3dfx's (quality reading D)

Every option is off by default. It is turned on only after its fps on `.243` and its shots have
been recorded.

| option | what | expected |
|---|---|---|
| D1 texround | the nearest 16-bit code under MSB replication, ties low | PSNR 31.85 → 34.35 dB (4-bit channels), 37.92 → 40.52 (5-bit), 44.15 → 46.30 (6-bit); worst error 15/7/3 → 8/4/2. Host figures from the V5 lane's 0.1.105, not yet run on silicon. Not for HL while gl_dither is 1 |
| D2 | GL-exact alpha reference per compare function | matters only if 3dfx rounds otherwise |
| D3 | GL-exact colour conversion and clamp | as D2 |
| D4 | LOD dither with a −0.25 or −0.5 bias | needs the floor fix in the fork first: `_grTexFloatLODToFixedLOD` truncates toward zero (`ditex.c:366`) |
| D5 | GL's nearest-level selection (+0.5 bias if the TMU floors λ) | less shimmer, slightly softer |
| D6 | exact 2D pixel and texel centres | only if 3dfx shifts HUD pics |
| D7 | `glReadPixels` with MSB replication | white reads 255 |
| D8 | AI88 and AP88 for alpha | 8-bit alpha at the same bandwidth |
| D9 (Glide fork) | `GetEnvironmentVariableA` in myGetenv; CLUT entry 32 (the inverted `GAMMA_COMP_FLOOR` in `sst1InitGammaRGB`, if eye test E7 confirms it); 4x4 dither with subtraction and filter threshold 0x080408, judged by eye | lifts both MiniGLs |

E7 eye tests at `.243` need the user's eyes; no capture replaces them:
- full-screen bars of green 56-63 and red/blue 28-31;
- filter threshold 0x180c18 against 0x080408;
- dither 2x2 against 4x4 with subtraction;
- the look of D4 and D5.

### 7.3 Speed after M1

Each of these is its own arm:
- the guard-band sweep (perf M5);
- `GL_EXT_compiled_vertex_array` with a real `glArrayElement`. It changes a Q2 setting. It is
  worth about 0.15-0.28M clocks per frame *(estimate)*;
- 800x600, which may become fill-bound after the speed-up;
- `fxV2XTexDownloadRect`.

### 7.4 Not candidates

- Trilinear: two passes on one TMU, and split TMUs collide with SGIS.
- A W-buffer: it breaks the `glDepthRange` tricks.
- Edge AA: it costs CPU.
- Any extension 3dfx lacks.

## 8. Risks, open questions, decisions

### 8.1 Risks, most severe first

| # | risk | how it is answered |
|---|---|---|
| R1 | Pixel parity needs bit-identical vertex floats (§3.4) | step A plus DN1 observation of the transform, clip, snap and colour arithmetic; `g2diff` on floats in the VM; `.243` shots |
| R2 | Speed tricks change the floats | the rule in §3.4: keep a trick only with bit-identical floats or equal `.243` shots; otherwise drop it or ask (DN3) |
| R3 | Hardware culling in fans and strips is unverified: ping-pong in fan mode, the cull sign against the y origin, BDDBDD. 86Box flips in fan mode | probe cases on `.243` and in the VM (Q3, Q21); `MGLX_CULL`; the default comes from the `.243` shots |
| R4 | The CMDFIFO write rate on the 430HX was unknown. **Measured 2026-12-22 (WP13, `.243`): 7.56 clocks a word back to back, 1.64 exposed when spread over x87 work (§3.3).** At about 15 clocks per dword the loop becomes bus-bound, about +0.17M clocks per frame *(estimate)*. Below that limit, bus time that Glide's setup hides today can still stay with step C: up to about 0.3M clocks a frame, which puts the pessimistic case on the gate (§3.3, "If the bus is exposed") | WP13's self-test before WP8 commits to the asm loops; WP13 times back-to-back and spread stores |
| R5 | A packet error hangs the board: a wrong count, a layout that differs from paramMask, writing past the room, the wrap, a Glide call with a packet open. And 86Box cannot test the header-last order: it has no hole counting and runs words in arrival order (§6.4 step 4), so the VM runs `MGLX_HDRFIRST=1` and proves the packets' contents only | the stateSerial; `MGLX_VALIDATE`; host packet tests; asm equal to C; 86Box with `fifoscan` first (header first); `.243` only after the VM is clean, the first run attended (Q25) |
| R6 | The cost model is wrong: shares come from attribution, and the clocks per vertex are modelled | G-A gives a measured number early; an mglx profile (perf M6); the stop rules |
| R7 | DN1 is refused | a GL-spec implementation plus pixel diffs; expect DN3 |
| R8 | s/w and t/w overflow the 14.18 range on repeating textures | shift s and t by whole repeats only for a primitive that would overflow, since the shift changes the floats (§4.9, Q12); a host test; long repeating surfaces inside the shot windows |
| R9 | TMU memory: garbage texels, half-sent textures, mid-frame reuse; a lightmap sub-image update moved past a later draw | the texmem invariants in host tests; a VM run with `SSTV2_TMU_MEMSIZE` lowered; updates sent in program order (§4.9); Q19 |
| R10 | Host memory on a box with 64 MB in use (texture shadows) | the peak is logged and measured in the VM and on `.243` |
| R11 | The Win98 loader kills the process at load, with no message, if one import is missing | the import list test; the first load in the VM |
| R12 | vid_restart, window-subclass teardown, detach order at exit | the three-cycle Wine smoke test; three vid_restarts in the VM; no Glide call at process-exit detach |
| R13 | Gamma environment staleness in our Glide (msvcrt `getenv`) | not mglx's; D9 in the fork. `FX_V2_SHOT` is pre-gamma, so the gate is unaffected |
| R14 | Swap numbering differs between runs and builds | content matching (§6.6) |
| R15 | `.243` and the VM are shared with other sessions | book them in `docs/remaining-work.md`; `v2batch.py` holds autodeploy |
| R16 | Contamination from this repo's docs (research note 03 line 101; README's `VC_CACHE.C`) | `CLEANROOM.md` names both; the tripwire test |
| R17 | GPL text in MIT files | our own declarations in `mgl_glide.h`; values checked against the fork at test time; the transport's GPL half stays in the fork |
| R18 | 800x600 may become fill-bound after the speed-up | the gate is 640x480; 800x600 is measured separately |
| R19 | Transcendental and x87 results differ between CPUs (the Wine host, the 86Box host, the P54C) | floats are compared on one machine only; `.243` is the arbiter |
| R20 | Quake II's own frames are not fully repeatable: random particles, the cursor blink, and possibly content that depends on real frame time, which a faster MiniGL changes (unverified) | clean and noisy frames are told apart with two runs per build; a difference only between builds is checked against the frame's GL input (§6.6) |
| R21 | A batch leaves Quake II asking for `mglx`: `config.cfg` keeps the last `gl_driver` and `v2run.py` does not restore it | a `z_restore` cell ends every plan; WP10 adds a `config.cfg` backup and restore (§6.5) |
| R22 | A GL clear mapped call for call clears nothing. Q2's every-frame depth clear comes with GL_DEPTH_TEST off, and `grBufferClear` skips depth without the depth enable and the aux write mask. The next frame's world then fails LEQUAL wherever the last frame was nearer: a picture that is wrong and still looks plausible | the clear sequence of §4.6; `test_minigl_clear.c`; the mglsmoke stream rule; the L1 clear rule; Q23 |
| R23 | Depth beyond the far plane wraps instead of clamping: Glide never sets fbzColorPath bit 28, so an ooz over 65535 keeps its low 16 bits and draws in front | near plane always; far plane behind `MGLX_FARCLIP` until Q13 is observed; every ooz kept inside 0..65535 (§4.8) |
| R24 | x87 precision follows the caller: Quake II runs at PC24, so arithmetic written as double rounds to 24 bits, and a host test on SSE asserts other bits than the DLL computes | §3.4 "Quake II's own precision"; exact-float tests in L0b at PC24; Q7 extended |
| R25 | The renderer cvars this plan assumes are archived in `.243`'s unread `config.cfg` (`gl_ext_multitexture`, `gl_vertex_arrays`, `gl_texturemode`, ...). One unexpected value changes the GL stream, or reaches an M1 stub | both arms pin them (§6.5); WP10 downloads the file first |

### 8.2 Open questions

Most need DN1, meaning observation of 3dfx's MiniGL at our own API boundaries: g2rec in the VM
and on `.243`, mglprobe, the GL shim, `gl_log 1`. The results go into
`voodoo-cleanroom/docs/v2-minigl-observed.md`.

| # | question | instrument |
|---|---|---|
| Q1 | Z or W depth buffer; the ooz scale, offset and rounding; the clear value; the ooz of vertices near and beyond the far plane | g2rec: `grDepthBufferMode` arguments, vertex ooz and oow; `fifoscan` masks (bit 12 against bit 14) |
| Q2 | The y origin; does the clip flip use H−y or H−1−y | g2rec `grSstOrigin`, `grClipWindow`; probe: one-row scissors and 1-pixel quads at y = 0 and H−1 |
| Q3 | Culling: Glide's software cull or hardware, and the sign | g2rec `grCullMode`; probe |
| Q4 | The `grSstWinOpen` arguments: refresh, colour format, origin. Resolution and buffers are already in our Glide's trace (§4.4) | g2rec |
| Q5 | Where Glide is opened, and how many clears and swaps happen at context creation | g2rec, with the GL shim's timestamps |
| Q6 | `grHints`: the STW hint, FPU precision | g2rec |
| Q7 | The x87 control word when 3dfx calls Glide, against the word Quake II hands it (PC24, §3.4): does 3dfx's MiniGL load its own? | g2rec: `fnstcw` at entry, sampled; mglspy: `fnstcw` at GL entry, sampled |
| Q8 | The combine arguments and the TMU assignment per texenv | g2rec `grTexCombine`, `grColorCombine`, `grAlphaCombine`; probe |
| Q9 | The texture format per internal format, and the 16-bit rounding | g2rec texel md5 and dumps; probe ramps and every 16-bit code |
| Q10 | The alpha-reference conversion | probe, per compare function and value |
| Q11 | The colour conversion for every k, as floats and as bytes, out of range too | probe |
| Q12 | Vertex snap and transform arithmetic, including glRotatef, glFrustum and the texture-coordinate multiply order | probe: known matrices, then glGetFloatv readback; g2rec vertex hex |
| Q13 | Clip planes and the intersection arithmetic; whether the far plane is clipped (geometry beyond 4096 reaching Glide, and with what ooz); the triangulation order of fans, polygons and quads | g2rec triangle sequences; probe: a quad crossing the far plane, another crossing all four side planes (R_PolyBlend's shape) |
| Q14 | `SST_DUALHEAD`: does 3dfx set it, and when | g2rec logs both environment views (GetEnvironmentVariableA and msvcrt getenv) at `grGlideInit` |
| Q15 | `grBufferNumPending` throttling; the default swap interval | g2rec call and return sequence |
| Q16 | Does `glDeleteTextures` free memory (TMU addresses reused after a level change). Its export is one of the 16-byte entries in every build (§4.1): a hint, not an answer | g2rec addresses |
| Q17 | The `glReadPixels` buffer and conversion | probe on a known frame buffer |
| Q18 | Q2 textures wider than 8:1 | a host scan of the paks |
| Q19 | Do texture downloads and triangles share one in-order stream mid-frame, on stock glide2x too, and can a texel write overtake a triangle the chip is still drawing. Our fork sends downloads as packet 5 in the same CMDFIFO, so the command order holds there; Q2's dynamic lightmaps depend on the answer in M1 (§4.9). Answer it before WP6 is integrated | probe in the VM and on `.243`: overwrite a texture that was just drawn, then draw again; a large triangle drawn just before the overwrite |
| Q20 | The lightmap row traffic per frame | g2rec row ranges of `grTexDownloadMipMapLevelPartial` |
| Q21 | Does the real chip flip the cull sign in fan mode | probe on `.243` and in 86Box |
| Q22 | Which names 3dfx's `wglGetProcAddress` answers | probe |
| Q23 | 3dfx's Glide sequence for each GL clear: depth only with the depth test off, colour only, both inside a scissor; the clip window and the depth clear value it uses; what it puts back afterwards | g2rec call sequence around `grBufferClear`; probe: each clear form, then a known draw |
| Q24 | How 3dfx maps GL_DEPTH_TEST off: `GR_CMP_ALWAYS` with the depth buffer on, or the depth buffer off; with or without `grDepthMask(FXFALSE)`. The spec does not say whether the chip writes the aux buffer with the depth enable clear and the write mask set | g2rec `grDepthBufferMode`, `grDepthBufferFunction`, `grDepthMask` around 2D; probe on `.243`: a quad with the test off, then a test-on quad behind it (the second shows only if the first wrote no depth) |
| Q25 | Does the chip accept mglx's store order: every vertex word of a packet, then its header last, relying on hole counting (spec 11.3.1.2) - including a packet at fifoStart right after makeRoom's wrap. 86Box cannot say (no hole counting; §6.4 step 4); not a DN1 question | the first attended step C run on `.243` (§6.5): demo1 to its end with `MGLX_VALIDATE=1`, no hang, wraps counted |

Without DN1, Q1-Q17, Q21-Q22 and Q23-Q24 can only be approached through the GL 1.1 spec and
pixel diffs on `.243`. A diff shows that something differs, not why. Q25 is about the chip, not
3dfx's MiniGL: `.243` answers it without DN1.

The results file `v2-minigl-observed.md` keeps one row per answered question: the Q number, the
run id and batch folder, the GL input (the probe case or demo window), the Glide output observed
(g2rec excerpt or summary), the md5 of 3dfx's MiniGL and of the glide2x used, and the date.

### 8.3 Decisions for the user

| | decision | recommendation |
|---|---|---|
| DN1 | allow new black-box runs of 3dfx's MiniGL, logged at our own boundaries (g2rec, GL shim, mglprobe, `gl_log`), under Wine, in the VM and on `.243` | yes: no 3dfx code is read or disassembled; precedents are `V2FANSTAT` and `g2shot` |
| DN2 | the identity strings stay 3dfx's, byte-exact | taken in this plan, because the games need them (§4.4); mglx's identity is in RT_VERSION, the log, and `MGLX_IDENT` |
| DN3 | accept a measured pixel residue, if one remains | ask, with the numbers; the default is no |
| DN4 | after a passed gate, ship mglx as `3dfxgl.dll` in Quake2Win9x | the user's call; through the staged-game fix loop |

## 9. Work packages

### 9.1 The shared interfaces (fixed by WP0 in `mgl/src/mgl.h`)

These are listed here so that WP3-WP8 can start together. After WP0, one owner reviews every
change to `mgl.h`.

```c
/* one vertex slot, filled by glVertex*: 48 bytes */
typedef struct MglSlot {
    float x, y, z;              /* object space */
    float s0, t0, s1, t1;       /* GL texture coordinates per unit */
    float r, g, b, a;           /* colour already scaled to 0..255 by the observed conversion */
    float pad;
} MglSlot;

/* a vertex after the transform (steps A and B; the clipper's input and output): 84 bytes */
typedef struct MglWin {
    float cx, cy, cz, cw;       /* M's output before the divide (homogeneous, M as §3.3 folds it), for the clipper */
    GrVertex v;                 /* window coordinates in Glide 2's GrVertex (mgl_glide.h; 2 TMUs, 60 bytes) */
    FxU32 out;                  /* outcodes; 0 = inside */
    FxI32 slot;                 /* index of its MglSlot; -1 for a vertex the clipper made */
} MglWin;

/* the folded transform, rebuilt by mgl_fold when dirty; read by xform.c and clip.c */
typedef struct MglXf {
    float m[16];                /* the folded M of §3.3: depth range · viewport · projection · modelview */
    int   kind;                 /* MGL_XF_ORTHO (no divide), MGL_XF_PERSP (W = −z_eye), MGL_XF_GENERIC */
    float wnear, wfar;          /* MGL_XF_PERSP: the near and far planes as W (4 and 4096 in Q2) */
    float px0, px1, py0, py1;   /* the four side planes in M's space (x' = px0·w' ...): the viewport edges,
                                   y already flipped to Glide's origin (Q2), widened by the guard band */
    float za, zb;               /* A and B of §3.3, so the clipper can state the far plane in M's space */
    float ts[2][2];             /* per unit: GL s,t to Glide's 256-based range of the bound texture's aspect (Q12) */
    float guard;                /* the guard band G in pixels (§4.8) */
    int   farclip;              /* MGLX_FARCLIP (§4.8) */
} MglXf;

void mgl_flush(MglCtx *c, int prim, const MglSlot *s, int n, int last);   /* vtx.c */
FxU32 mgl_xform(const MglXf *xf, const MglSlot *in, int n, MglWin *out); /* xform.c, pure: OR of outcodes */
int  mgl_clip(const MglXf *xf, const MglSlot *s, const MglWin *in, int n,
              MglWin *out, int cap);                                       /* clip.c, pure */
void mgl_emit_api(MglCtx *c, int prim, MglWin *v, int n);                  /* emit_api.c: steps A, B */
int  mgl_emit_pkt(MglCtx *c, int prim, const MglSlot *s, int n);           /* step C: vertices sent; 0 = none written, use step B */
void mgl_validate(MglCtx *c);          /* state.c: apply dirty state to Glide, at glBegin */
void mgl_fold(MglCtx *c);              /* matrix.c: rebuild c->xf when dirty */
int  mgl_tex_ready(MglCtx *c, int unit); /* tex.c: resident, current, grTexSource issued */
void mgl_log(const char *fmt, ...);    /* log.c (wsprintfA format) */
void mgl_stub(const char *name);       /* log.c: "!!! STUB", counted */
void mgl_unsupported(const char *what, FxU32 value);
```

- `MglCtx` holds one block per module (gl state, matrices, folded transform, vertex buffer,
  textures, wgl, emitter) and a dirty word with named bits. There is one context at a time, on
  one thread.
- The colour is stored as floats so that step A hands Glide exactly the values 3dfx's stream
  shows. The performance reading packed it into ARGB at the `glColor` call instead. Step C packs
  at emit time, with round-to-nearest and a clamp, which is what Glide's `RGBA_COMP_CLAMP` does
  under round-to-nearest. WP8 measures both ways; if packing at the call is clearly faster, the
  slot gains a packed copy through the `mgl.h` owner.

**`mgl_flush` and a full buffer.** `last` is 0 when the 64 slots fill inside one glBegin/glEnd,
and 1 at glEnd. A flush with `last = 0` sends only whole primitives and carries over what the next
batch needs, so that no triangle is lost, doubled or turned over:
- GL_TRIANGLES: a multiple of 3 (63), the rest carried. Q2 draws every particle in one glBegin,
  up to 4,096 triangles (`ref_gl/gl_rmain.c` GL_DrawParticles; MAX_PARTICLES in
  `client/ref.h`).
- GL_QUADS: a multiple of 4. GL_QUAD_STRIP: an even count, with the last two carried.
- GL_TRIANGLE_STRIP: the last two vertices carried, with the parity. In step C an odd restart
  flips the ping-pong bit (1<<24), so the winding and the hardware cull sign are unchanged.
- GL_TRIANGLE_FAN and GL_POLYGON: vertex 0 and the last vertex carried.
- Flat shading uses the provoking vertex of the original primitive (§4.6), not of the split.
  `test_minigl_flush.c` checks all of this.

**`mgl_clip`.** It interpolates, before the divide, the undivided attributes: s and t of each
unit, the colour, and cx..cw. It reads them from the slots through `MglWin.slot`, and keeps the
vertices it makes in its own scratch type with those fields. Only the output gets the divide. The
planes are stated in M's space (`MglXf`), and which space and operation order give 3dfx's floats
is Q13. Under flat shading every output vertex gets the provoking vertex's colour.

**`mgl_emit_pkt`: never abandon a packet.** The hole counting that lets the header go last
(spec 11.3.1.2) makes a packet that has any vertex word written impossible to take back (§3.3).
So:
- it returns 0 only when it has written nothing: no word, `fifoPtr` unchanged. The packet-wide
  reasons to refuse are checked before the first store: the transport present, the state serial
  unchanged since `mgl_validate`, the layout and vertex size as expected, room for the whole
  packet (after `makeRoom`);
- a vertex's own tests (the W tests, the outcodes) run before its first word is stored. A vertex
  that fails them ends the packet before it, so a packet only ever ends between vertices, and no
  word is ever stored past the committed end. A stray word there would sit inside the region the
  hole counter releases, and the chip would run it as the next header;
- once a vertex is written, the packet is ended with a valid header counting exactly the vertices
  written, `fifoRoom` and `fifoPtr` are committed, and the count is returned. The caller sends the
  rest through step B and the clipper, from the first vertex not sent, carrying over as above;
- under `MGLX_VALIDATE=1` the validator re-reads the committed packet against the layout before
  the next one.

**The transport (`mgl_transport.h`, ABI 1).** It is written down here because the performance
reading that proposed it exists only in a session scratchpad. The fork's half is GPL (WP8,
about 50 lines); `mgl_transport.h` is our own MIT declaration of the same layout.

```c
#define FXV2X_ABI 1
typedef struct FxV2XTransport {
    FxU32   abi;                  /* FXV2X_ABI */
    FxU32   size;                 /* sizeof(FxV2XTransport) */
    FxU32 **fifoPtr;              /* &gc->cmdTransportInfo.fifoPtr: the next FIFO dword */
    FxI32  *fifoRoom;             /* &gc->cmdTransportInfo.fifoRoom: bytes left before makeRoom */
    const FxU32 *cullStripHdr;    /* sMode<<22 | paramMask | 3, cull, sign and ping-pong as Glide set them */
    const FxU32 *paramMask;       /* bits [21:10] plus the packed-colour bit 28 */
    const FxI32 *vertexBytes;     /* &_GlideRoot.curVertexSize = (2 + parameters) * 4 */
    const FxU32 *stateSerial;     /* incremented in _grUpdateParamIndex and _grUpdateTriPacketHdr */
    FxU32   flags;                /* bit 0: the vertex continuation (V2TC) is built in and live */
    void (FX_CALL *makeRoom)(FxI32 bytes); /* if (fifoRoom < bytes) _FifoMakeRoom(...); may wrap */
    void (FX_CALL *forget)(void);          /* V2TC_FORGET(); a no-op unless V2TC is built in */
} FxV2XTransport;
FX_ENTRY const FxV2XTransport * FX_CALL fxV2XGetTransport(FxU32 abiWanted);
```

- It returns NULL when `abiWanted` is not 1, before `grSstWinOpen`, when the init code
  left the CMDFIFO without hole counting in memory - `SSTV2_CMDFIFO_NOHOLES` or
  `SSTV2_CMDFIFO_DIRECT` set (the header-last order needs hole counting; fork `9d82302`
  refuses unless the CMDFIFO mode is 0x300) - or when `FX_V2_CMD_TRANSPORT=0`.
- The pointers are invalid after `grSstWinClose`. mglx fetches them again after every
  `grSstWinOpen`.
- Never call Glide with a packet open. Never emit while an LFB lock is held.
- Reserve the whole packet first (`makeRoom`, then re-read `fifoPtr`). Write the vertex words in
  address order and the header last. Never write a vertex that might be abandoned, and never move
  `fifoPtr` back.
- If `flags` bit 0 is set, call `forget()` before the next public `grDraw*` call.
- Headers (k = vertices in the packet, at most 15):
  - strip start: `cullStripHdr | k<<6 | 1<<3` (BDDDDD); an odd restart XORs 1<<24; a fan adds
    1<<22;
  - continuation: `cullStripHdr | fan<<22 | k<<6 | 2<<3` (DDDDDD);
  - independent triangles: `cullStripHdr | 1<<25 | k<<6 | 0` with k = 3m (BDDBDD).
- A packet is 1 + k·N words, N = `*vertexBytes / 4`. The values are checked against
  `cvgdefs.h` at test time (`test_minigl_packet.c`), never copied from it.

### 9.2 The packages

| WP | content | inputs | outputs | tests | size *(estimate)* | needs |
|---|---|---|---|---|---|---|
| **WP0** skeleton and contracts | the `mgl/` tree; a DLL that loads with 368 loud stubs | this plan; mingw `libopengl32.a`; `v2/tools/g2shot/exports.txt`; the fork headers (for the value test) | Makefile, VERSION, .buildnum, CHANGELOG.md, README.md, CLEANROOM.md, exports.txt, gen_exports.py, glide2x.def, audit.py, mglx.rc, `mgl.h`, `mgl_glide.h`, `mgl_transport.h`, dll.c, log.c, mem.c | `test_minigl_build.py` | 650 incl. generator | – (first) |
| **WP1** Glide-boundary instruments | `v2/tools/g2rec/`: signature table, `gen.py` → `g2rec.c`, `build.sh`; proxy mode (forwards to `G2NEXT.DLL`, staged with `--stage`) and fake mode (canned answers). It logs calls with arguments, vertex floats as hex, texel/palette/fog md5 (optional dumps), `fnstcw` at entry, both environment views at `grGlideInit`, frame numbers and a timestamp at each `grBufferSwap` (slow frames, R20), a frame filter `G2REC_FRAMES`, a path (E: on `.243`) and a size cap. `v2/tools/mglspy/`: a GL shim with the 368 exports (generated from `mgl/exports.txt`) and the six extension names, staged with `--gl-dll`; it logs the game's GL calls and arguments, frame-filtered, and forwards them to the MiniGL named by `MGLSPY_NEXT`. It logs nothing that 3dfx's MiniGL returns unless DN1 allows it. `v2/tools/g2diff.py` (normalised (state, drawn triangle) sequences, frame alignment by content, a noise list learned from two reference runs). `v2/tools/shotmatch.py` (§6.6) | `v2/tools/g2shot` (proxy pattern), `tools/g2on3_wine/gen_g3rec.py` (recorder pattern), `fork/glide/src/glide.h` for the signatures | the four tools and a log-format README | `tests/python/test_g2rec.py` (exports equal `exports.txt`, stack pops, imports {G2NEXT.DLL, KERNEL32, USER32} in proxy mode, the g2shot audit); `test_mglspy.py` (368 exports and pops equal `mgl/exports.txt`); `test_g2diff.py`, `test_shotmatch.py` on synthetic data | 1,200 | – |
| **WP2** probe | `mgl/probe/mglprobe.c`: our own GL 1.1 program. It loads a MiniGL by name (LoadLibrary and GetProcAddress, like Q2), runs fixed cases, reads results back (glGetFloatv, glReadPixels) and leaves the Glide side to g2rec. Cases: Q1-Q3, Q8-Q13, Q17, Q19, Q21-Q24, and this list (the quality reading's E2c list, written down here because that reading exists only in a session scratchpad): format-conversion ramps and every 16-bit code; per-texture palettes; incomplete mip chains; textures over 256 and over 8:1; the texture-coordinate scale, offsets and clamp bits; the alpha reference per compare function and value; the colour conversion for every k, out of range included; vertex snap and transform arithmetic with known matrices; the clip planes (near, far, the four sides) and the guard band; origin and scissor edge rows; the depth mode, ooz scale, inversion and clear value; each clear form, with the depth test on and off; the depth test off, then a quad behind; polygon-offset pairs; fog modes to `guFog*` arguments and table bytes; texenv by base format to the combine arguments and the TMU assignment; GL_TEXTURE_2D off on unit 0 and on unit 1; blend factors; culling; mip-level boundaries with colour-coded levels; `glReadPixels` on a known frame buffer; a texture overwritten between two draws. Run against all four 3dfx builds | this plan | the probe and its case list | builds clean; runs against mglx under Wine (self-consistency) | 600 | – (its 3dfx runs need DN1) |
| **WP3** wgl, context, window | §4.5 | §4.5; WP0 | wgl.c, window.c, dll.c's detach | mglsmoke cycles (L1); VM vid_restart and alt-tab (L2) | 380 | WP0 |
| **WP4** state, matrices, combine, strings | §4.4, §4.6; the observed tables. The Glide state cache models the fbzMode bits each call sets, `grColorMask`'s side effect included (§4.6, `glClear`); GL_TEXTURE_2D per unit is a combine input; GL_DEPTH_TEST off also sends `grDepthMask(FXFALSE)` until Q24 says otherwise | WP0; WP11 tables when available | state.c, matrix.c, combine.c, ident.c; glGetString, glGetFloatv, glGetError | `test_minigl_matrix.c`, `_clipwin.c`, `_combine.c` (texture enables too), `_ident.c`, `_color.c` (alpha reference) | 800 | WP0 |
| **WP5** immediate mode, transform, clip, API emitters (steps A, B) | §4.7, §4.8; the `mgl_flush`, `mgl_clip` and `MglXf` contracts of §9.1; the near plane always and the far plane behind `MGLX_FARCLIP`; `MGLX_CULL` as §4.7 defines it; no float-to-int C casts in hot code (§3.3) | WP0 | vtx.c, xform.c, clip.c, emit_api.c | `test_minigl_xform.c`, `_clip.c` (R_PolyBlend's quad; a quad across the far plane; ooz never outside 0..65535), `_flush.c`, `_color.c` (k round trip, provoking vertex); exact floats in L0b at PC24; the L1 stream checks | 750 | WP0 |
| **WP6** textures | §4.9; sub-image updates sent where the game issues them, never deferred past a later draw | WP0 | tex.c, texconv.c, texmem.c; glColorTableEXT, gl3DfxSetPaletteEXT | `test_minigl_texconv.c`, `_texmem.c`; the mglsmoke order check; the VM eviction run | 730 | WP0; Q19 answered before integration |
| **WP7** frame-buffer operations | glClear by the sequence of §4.6 (the depth buffer mode, `grColorMask(colour, FXFALSE)`, `grDepthMask` last, the clip window = the scissor box or the whole window, `grBufferClear`, then the cached state back through state.c), glClearColor, glDrawBuffer, glFinish, glReadPixels, the swap interval | §4.5, §4.6, §4.11 | lfb.c and the clear/draw-buffer entries | `test_minigl_clear.c`; the mglsmoke clear rule; probe readback | 180 | WP0; WP4's state cache |
| **WP8** transport and packet emitters (step C) | fork (GPL): `fxV2XGetTransport` (ABI 1), stateSerial increments in `_grUpdateParamIndex` and `_grUpdateTriPacketHdr`, the `FX_V2_CMD_TRANSPORT=0` switch, a fork test like `tests/python/test_voodoo2_cmd_transport.py`. mglx (MIT): emit_pkt.c (C emitter for every layout; the `MGLX_VALIDATE` validator), emit_x87.S (7- and 9-word loops). emit_x87.S is written from the spec and the ABI without opening `xdraw2.*` (§2.5). Stores are spread between FP instructions, FSTPs before each `fdiv` (§3.3) **Status 2026-12-22:** built and integrated on the host and under Wine (tests `test_minigl_packet.c`, `test_minigl_x87_emit.py`, `test_g2rec_xport.*`, `test_pktdiff.py`, the Wine opt-ins of `test_minigl_wine.py`); the VM step and `.243` not yet (status at the top). **2026-12-23 (TASK B):** the NULL transport's log line names all three causes; under the unpacked colour the fork now sends, 77 % of demo1's vertices take the C body, and an x87 loop for their 10-word layout waits for `pkttime` on `.243` (§3.3, "Under unpacked colour") | §3, §9.1 (the transport ABI and the `mgl_emit_pkt` contract), the spec's packet 3 (§11.3) | the export, the emitters | `test_minigl_packet.c`, `test_minigl_x87.py`; VM `fifoscan`; `.243` only after the VM is clean, and the first `.243` run attended (§6.5) | 650 (50 GPL + 600 MIT) | WP0; integrates after WP5; WP13 first |
| **WP9** Wine harness | `mgl/wine/`: mglsmoke.c, q2wine.sh, run.sh; `tests/python/test_minigl_wine.py` | the g2on3_wine pattern; WP1's fake mode | the harness | itself; SKIPs loudly without docker | 500 | WP1 (fake mode); WP0 for a DLL to run |
| **WP10** runner, plans, gate | `v2run.py` support for mglx (log, proof, STUB check, a `config.cfg` backup and restore around a `--gl-dll` run, and a DOWNLOAD of `baseq2\config.cfg` into the batch folder before the first run) with cases in `tests/python/test_v2run_gl_dll.py` and `test_v2run_proves_its_driver.py`; plans `mglx_m1load.json`, `mglx_shot.json` (with the 800x600 window), `mglx_gate.json`, each arm with the §6.5 cvar pins; `v2/gate.py` with tests; the shot windows' content coverage (§6.6) | §6.5, §6.6 | the runner changes, plans, gate | the named tests; a test that both arms of every plan carry the same pins | 280 | – |
| **WP11** observation | runs g2rec, the probe, the GL shim and `gl_log` against 332ee07b (and later the other builds) under Wine (call streams only), in the VM and on `.243` | WP1, WP2, DN1 | `voodoo-cleanroom/docs/v2-minigl-observed.md`: Q1-Q24, each with the run that answered it, in the row format of §8.2 | – (it produces data) | doc | WP1, WP2, DN1 |
| **WP12** integration and gate | Wine → VM → `.243` load → shots → step A and G-A → step B → step C → G-C | everything | results in `v2/README.md`, this file's status, `docs/remaining-work.md` | §6 | – | all |
| **WP13** FIFO write rate | fork: `FX_V2_FIFORATE` times 16k packet-0 NOPs at `grSstWinOpen` with RDTSC, back to back and spread across FP work, and logs it with V2TRACE. Its reading says how much of step C's estimate in §3.3 holds ("If the bus is exposed") | perf M0 | the self-test and one `.243` reading | a fork test of the switch | 150 | – (before WP8's asm) |
| **WP14** GL-stream replay (optional, off the critical path) | mglspy records one shot window's GL calls with their data (texture uploads included) into a file; `mgl/replay/mglreplay.c`, our own Win32 program, replays it into any MiniGL by name and photographs the frames through the same `FX_V2_SHOT` path. Then every frame of a window is clean, particles and frame-time-dependent content included (§6.6), and the two MiniGLs' frame times can be compared on identical input | WP1 (mglspy) | the record format, the replayer | a host test that a recorded and replayed synthetic stream is identical in g2rec's fake mode | 450 | WP1; its 3dfx runs need DN1 |

### 9.3 Order and size

- WP0 comes first. It is small and blocks the DLL packages.
- After WP0, WP3, WP4, WP5, WP6 and WP7 run in parallel. WP8 starts in parallel against
  `mgl.h` and integrates after WP5.
- WP1, WP2, WP9, WP10 and WP13 do not depend on WP0's code and can start at once. mglspy (WP1)
  takes only `mgl/exports.txt` from WP0. WP14 is optional and follows WP1.
- WP13's reading comes before WP8 builds its asm loops, and Q19 is answered before WP6 is
  integrated.
- WP11 needs WP1, WP2 and DN1. Its tables feed WP4, WP5 and WP6. Until they exist, those packages
  implement the GL 1.1 rule and mark every such choice `/* until observed: Qn */`, so the
  observation replaces it in one place.
- WP12 needs everything.
- M1's DLL is about 4,000 lines *(estimate)* (WP0 and WP3-WP8). Tools and tests are about 3,500
  more, plus about 450 for the optional WP14.

## 10. Summary

**Decisions.**
- mglx is an open MiniGL over **Glide 2**, built in three steps inside M1:
  - A: public calls with 3dfx's call pattern, for parity;
  - B: `grDrawPolygonVertexList` for polygons, fans and quads (the readings' option (a));
  - C: a private glide2x transport export, with packet emitters in C and x87 asm.
  Each step falls back to the one before. Glide 3 with its existing transport (c') is the hedge.
- The gate: Quake II demo1 on `.243`, +8 % fps over 332ee07b on the same glide2x in one
  interleaved batch, and zero differing pixels in every clean frame of content-matched dense
  shot windows (two runs per build, random particles handled as noise). Stop and ask if it
  fails. G-A checks step A first.
- Exports: all 368 names of 3dfx's table. 58 are implemented in M1, the other 310 are loud stubs
  (`!!! STUB`, counted, `MGLX_STRICT`). The identity strings stay 3dfx's, byte-exact (DN2); our
  identity is in RT_VERSION and the log.
- Build: mingw i686, `-march=pentium -mtune=pentium -O2`, no MMX/SSE, no CRT, imports limited to
  named KERNEL32/USER32 functions and stock-glide2x names. The output is `mglx.dll`, staged
  game-local with `--gl-driver mglx`, and never `3dfxgl.dll` before it wins. Versioned
  `mglx 0.1.N`. Every batch ends with a `z_restore` cell.
- Tests: host unit tests and a built-code x87 harness; Wine over a recording glide2x; the 86Box VM
  on 19930; then `.243` through `v2run.py --gl-driver mglx --gl-dll` and `v2batch.py` plans.
- For the user: DN1 (new black-box observation runs; recommended yes) and DN3 (any pixel
  residue). DN4 (shipping) comes after the gate.

**Work packages.**
- WP0: skeleton and contracts (first).
- WP1: g2rec, mglspy, g2diff, shotmatch.
- WP2: the probe.
- WP3: wgl and window.
- WP4: state, matrices, combine, strings.
- WP5: vertex path and clipping (steps A and B).
- WP6: textures.
- WP7: frame-buffer operations.
- WP8: the transport and the packet emitters (step C).
- WP9: the Wine harness.
- WP10: runner, plans, gate.
- WP11: observation (needs DN1).
- WP12: integration and gate.
- WP13: the FIFO write-rate self-test.
- WP14: GL-stream replay (optional).

## Appendix A. The 368 exports

The table holds 368 names. The 58 marked `*` are implemented in M1; the rest are loud stubs.
Stack pops are in `mgl/exports.txt` (WP0).

```
DllInitialize* GlmfBeginGlsBlock GlmfCloseMetaFile GlmfEndGlsBlock GlmfEndPlayback GlmfInitPlayback
GlmfPlayGlsRecord glAccum glAlphaFunc* glAreTexturesResident glArrayElement glBegin* glBindTexture*
glBitmap glBlendFunc* glCallList glCallLists glClear* glClearAccum glClearColor* glClearDepth
glClearIndex glClearStencil glClipPlane glColor3b glColor3bv glColor3d glColor3dv glColor3f* glColor3fv*
glColor3i glColor3iv glColor3s glColor3sv glColor3ub glColor3ubv glColor3ui glColor3uiv glColor3us
glColor3usv glColor4b glColor4bv glColor4d glColor4dv glColor4f* glColor4fv* glColor4i glColor4iv
glColor4s glColor4sv glColor4ub glColor4ubv* glColor4ui glColor4uiv glColor4us glColor4usv glColorMask
glColorMaterial glColorPointer glCopyPixels glCopyTexImage1D glCopyTexImage2D glCopyTexSubImage1D
glCopyTexSubImage2D glCullFace* glDebugEntry glDeleteLists glDeleteTextures* glDepthFunc* glDepthMask*
glDepthRange* glDisable* glDisableClientState glDrawArrays glDrawBuffer* glDrawElements glDrawPixels
glEdgeFlag glEdgeFlagPointer glEdgeFlagv glEnable* glEnableClientState glEnd* glEndList glEvalCoord1d
glEvalCoord1dv glEvalCoord1f glEvalCoord1fv glEvalCoord2d glEvalCoord2dv glEvalCoord2f glEvalCoord2fv
glEvalMesh1 glEvalMesh2 glEvalPoint1 glEvalPoint2 glFeedbackBuffer glFinish* glFlush glFogf glFogfv
glFogi glFogiv glFrontFace glFrustum* glGenLists glGenTextures glGetBooleanv glGetClipPlane glGetDoublev
glGetError* glGetFloatv* glGetIntegerv glGetLightfv glGetLightiv glGetMapdv glGetMapfv glGetMapiv
glGetMaterialfv glGetMaterialiv glGetPixelMapfv glGetPixelMapuiv glGetPixelMapusv glGetPointerv
glGetPolygonStipple glGetString* glGetTexEnvfv glGetTexEnviv glGetTexGendv glGetTexGenfv glGetTexGeniv
glGetTexImage glGetTexLevelParameterfv glGetTexLevelParameteriv glGetTexParameterfv glGetTexParameteriv
glHint glIndexMask glIndexPointer glIndexd glIndexdv glIndexf glIndexfv glIndexi glIndexiv glIndexs
glIndexsv glIndexub glIndexubv glInitNames glInterleavedArrays glIsEnabled glIsList glIsTexture
glLightModelf glLightModelfv glLightModeli glLightModeliv glLightf glLightfv glLighti glLightiv
glLineStipple glLineWidth glListBase glLoadIdentity* glLoadMatrixd glLoadMatrixf* glLoadName glLogicOp
glMap1d glMap1f glMap2d glMap2f glMapGrid1d glMapGrid1f glMapGrid2d glMapGrid2f glMaterialf glMaterialfv
glMateriali glMaterialiv glMatrixMode* glMultMatrixd glMultMatrixf glNewList glNormal3b glNormal3bv
glNormal3d glNormal3dv glNormal3f glNormal3fv glNormal3i glNormal3iv glNormal3s glNormal3sv
glNormalPointer glOrtho* glPassThrough glPixelMapfv glPixelMapuiv glPixelMapusv glPixelStoref
glPixelStorei glPixelTransferf glPixelTransferi glPixelZoom glPointSize glPolygonMode* glPolygonOffset
glPolygonStipple glPopAttrib glPopClientAttrib glPopMatrix* glPopName glPrioritizeTextures glPushAttrib
glPushClientAttrib glPushMatrix* glPushName glRasterPos2d glRasterPos2dv glRasterPos2f glRasterPos2fv
glRasterPos2i glRasterPos2iv glRasterPos2s glRasterPos2sv glRasterPos3d glRasterPos3dv glRasterPos3f
glRasterPos3fv glRasterPos3i glRasterPos3iv glRasterPos3s glRasterPos3sv glRasterPos4d glRasterPos4dv
glRasterPos4f glRasterPos4fv glRasterPos4i glRasterPos4iv glRasterPos4s glRasterPos4sv glReadBuffer
glReadPixels* glRectd glRectdv glRectf glRectfv glRecti glRectiv glRects glRectsv glRenderMode glRotated
glRotatef* glScaled glScalef* glScissor* glSelectBuffer glShadeModel* glStencilFunc glStencilMask
glStencilOp glTexCoord1d glTexCoord1dv glTexCoord1f glTexCoord1fv glTexCoord1i glTexCoord1iv
glTexCoord1s glTexCoord1sv glTexCoord2d glTexCoord2dv glTexCoord2f* glTexCoord2fv glTexCoord2i
glTexCoord2iv glTexCoord2s glTexCoord2sv glTexCoord3d glTexCoord3dv glTexCoord3f glTexCoord3fv
glTexCoord3i glTexCoord3iv glTexCoord3s glTexCoord3sv glTexCoord4d glTexCoord4dv glTexCoord4f
glTexCoord4fv glTexCoord4i glTexCoord4iv glTexCoord4s glTexCoord4sv glTexCoordPointer glTexEnvf*
glTexEnvfv glTexEnvi glTexEnviv glTexGend glTexGendv glTexGenf glTexGenfv glTexGeni glTexGeniv
glTexImage1D glTexImage2D* glTexParameterf* glTexParameterfv glTexParameteri glTexParameteriv
glTexSubImage1D glTexSubImage2D* glTranslated glTranslatef* glVertex2d glVertex2dv glVertex2f*
glVertex2fv glVertex2i glVertex2iv glVertex2s glVertex2sv glVertex3d glVertex3dv glVertex3f*
glVertex3fv* glVertex3i glVertex3iv glVertex3s glVertex3sv glVertex4d glVertex4dv glVertex4f glVertex4fv
glVertex4i glVertex4iv glVertex4s glVertex4sv glVertexPointer glViewport* wglChoosePixelFormat*
wglCopyContext wglCreateContext* wglCreateLayerContext wglDeleteContext* wglDescribeLayerPlane
wglDescribePixelFormat* wglGetCurrentContext* wglGetCurrentDC* wglGetDefaultProcAddress
wglGetLayerPaletteEntries wglGetPixelFormat wglGetProcAddress* wglMakeCurrent* wglRealizeLayerPalette
wglSetLayerPaletteEntries wglSetPixelFormat* wglShareLists wglSwapBuffers* wglSwapLayerBuffers
wglUseFontBitmapsA wglUseFontBitmapsW wglUseFontOutlinesA wglUseFontOutlinesW
```

## Review (2026-12-21)

An adversarial review checked this plan against Quake II's GPL source, our Glide fork and the
Voodoo 2 spec, and corrected it in place. No 3dfx OpenGL or MiniGL source was opened, nothing
was disassembled, and no fleet box or VM was contacted.

**Read for the review:**
- Quake II's GPL release (`id-Software/Quake-2` @372afde), only for the calls, states and
  cvars the game uses: `ref_gl/gl_rmain.c`, `gl_rmisc.c`, `gl_image.c`, `gl_draw.c`,
  `gl_rsurf.c`, `gl_mesh.c`, `gl_light.c`, `gl_warp.c`; `win32/glw_imp.c`, `qgl_win.c`,
  `vid_menu.c`, `sys_win.c`; `client/ref.h`.
- Our fork at `7ab0eb3` (`fork/glide/src`): `gglide.c` (grBufferClear, grColorMask,
  grDepthBufferMode, grDepthMask, grClipWindow, grCullMode, `_grUpdateTriPacketHdr`), `gdraw.c`,
  `fxglide.h`, `gtexdl.c`, `gtex.c`, `gutex.c`, `ditex.c`, `fpu.c`, `diglide.c`, `glfb.c`,
  `gsst.c`, `gpci.c`, `glide.h`, `glidesys.h`, `init/util.c`, `incsrc/cvgdefs.h`,
  `Makefile.mingw`. Of `xdraw2.inc`, only its licence header and label names.
- The Voodoo 2 spec r1.16: the packet 3 header bits, hole counting (11.3.1.2), the fbzColorPath
  bit 28 wrap rules, the fbzMode bits.
- The share's `Quake2Win9x\baseq2` listing and its `autoexec.cfg`; `scripts/fleet/stage-fleetres.py`
  and `agent/shared/gameres.h` (whether anything writes that title's `fleetres.cfg`);
  `v2/v2run.py` lines 176-206; the three design readings.
- For the tripwire's reach: grep counts of mentions of 3dfx's GL source paths in this lane's
  docs. None of those files was opened.

**What changed:**
1. `glClear` (§4.6, WP7, R22, Q23, new tests). Q2's every-frame depth clear comes with
   GL_DEPTH_TEST off. Mapped call for call onto our Glide, it clears nothing. The sequence is now
   specified, and the host test, the mglsmoke rule and a probe case check it.
2. GL_TEXTURE_2D per unit (§4.6, WP4) had no mapping. The untextured draws are R_PolyBlend,
   Draw_Fill, Draw_FadeScreen, beams, shells and the null model.
3. Depth test off now means no depth writes as well (§4.6, Q24).
4. GL_QUADS also reach 3D: the sky box, sprites and R_PolyBlend. Quads now have a provoking-vertex
   rule (§4.6, §4.7).
5. §4.8 rewritten:
   - the near plane is always clipped;
   - the far plane is a parity question behind `MGLX_FARCLIP`;
   - every ooz stays inside 0..65535, because Z wraps without fbzColorPath bit 28 (R23; Q1 and
     Q13 extended);
   - the "as 3dfx's 5-plane clipper does" design rule is gone. With "near and far always" it made
     six planes against five, and §1.2 limits those facts to cost numbers.
6. Lightmap sub-image updates stay in program order (§4.9, WP6, R9). Q19 is extended and now
   comes before WP6's integration.
7. Texture coordinates are shifted only where 14.18 would overflow (§4.9, R8).
8. Cost model (§3.3, §1.3, R4). Nothing measured supports the "5 (FIFO stalls)" row. A bus-exposed
   case now gives +45 / +24 / +8 %, the pessimistic case on the gate, and the tc1221
   calibration's confound is noted. WP13's reading now comes before WP8's asm.
9. x87 (§3.3, §3.4, R24, Q7 extended):
   - Quake II runs every frame at PC24 (`_controlfp(_PC_24, _MCW_PC)`);
   - FDIV overlaps only integer work;
   - no C float-to-int casts in hot code;
   - exact-float tests move to L0b at PC24, with an x87 audit in §5.2;
   - the D-cache arithmetic is corrected.
10. wgl (§4.5):
    - `glDrawBuffer` comes every frame;
    - `glGetString` pointers stay valid;
    - `wglMakeCurrent(NULL, NULL)` and `wglDeleteContext` return TRUE;
    - `FreeLibrary` runs at vid_restart;
    - mglx pins itself when the subclass cannot be removed (`LoadLibraryA` added to the imports);
    - Q2's video menu is keyed on the DLL name: modes come from `+set`, never from the menu.
11. `MGLX_CULL=sw|hw` is defined (§4.7). `sw` keeps Glide's cull mode off, since
    `grDrawPolygonVertexList` would otherwise cull in the chip.
12. `.243` runs (§6.5, R25, WP10):
    - both arms pin the archived renderer cvars, and `config.cfg` is downloaded before the first run;
    - the first step-C run is attended;
    - an 800x600 shot window is added, and an optional 800x600 A/B pair.
13. Frame comparison (§6.6, new WP14):
    - the gate needs a content-coverage list for the shot windows;
    - a note says what the method cannot see;
    - an optional GL-stream replay closes that gap.
14. Tests (§6.1-§6.3, WP2):
    - new `test_minigl_clear.c` and `test_minigl_flush.c`, and the packet contract in
      `test_minigl_packet.c`;
    - mglsmoke runs at PC24 and draws Q2's own frame shapes;
    - the E2c case list is written into WP2;
    - g2diff's rules are written down before the first diff.
15. Interfaces (§9.1):
    - new: `MglWin.slot` and `MglXf`; `mgl_clip` now takes the slots;
    - `mgl_flush`'s carry-over rules;
    - `mgl_emit_pkt`'s never-abandon contract;
    - the transport ABI, written out. Until now it existed only in a session scratchpad.
16. Clean room (§2.5, WP8):
    - the tripwire also fails on the Glide licence header and on `xdraw2`'s internal labels;
    - `emit_x87.S` is written without opening `xdraw2.*`.
17. The row format of `v2-minigl-observed.md` (§8.2).

**Not resolved:**
- The CMDFIFO cost per word on `.243`, and with it step C's range (+8 to +45 %): WP13 decides it.
- Whether 3dfx clips the far plane, its ooz mapping, and Z or W (Q1, Q13): these need DN1.
- Whether the chip writes the aux buffer with the depth enable clear and the write mask set
  (Q24). Silicon is untested here; the plan avoids the case.
- `.243`'s `config.cfg`: not read, since no fleet contact was allowed. The pins keep it out of the
  gate, not out of normal play.
- Whether a texel write can overtake a triangle the chip is still drawing, and stock glide2x's
  download order (Q19).
- The cull sign in fan mode on the real chip (Q21, as before).
- 3dfx's own control word under Quake II (Q7). If 3dfx loads PC53, step A's parity needs that
  too.
- Room in the I-cache beside `ref_gl` and the game: only the mglx profile (perf M6) can tell.
- The three design readings are in the repo since 2026-12-21, as the readers returned them:
  `docs/research/v2-minigl-1221/gl-subset.json` (the API subset), `fastpath.md` (performance:
  `perf M0`, `M5`, `M6`) and `quality.md` (picture quality: "quality reading D", the E2 cases).
  The plan carries what the work packages need from them (the transport ABI, the E2c case list).
