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
optional and not written yet, so the DLL draws through step B. It has run only on the host:
the host unit tests, the mglsmoke smoke test under Wine over g2rec's fake Glide, and Quake
II's own renderer playing demo1 under Wine with `MGLX_STRICT=1` and no stub reached (section
Test). No build has run on a Voodoo; `CHANGELOG.md` says so in each entry.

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
  A full build's line reads `audit.py: ok - 368 exports, imports KERNEL32.DLL 13, USER32.DLL
  5, GLIDE2X.DLL 39, ...`.
- While WP8's `src/emit_pkt.c` and `src/emit_x87.S` do not exist the build says `not built:
  emit_pkt.c emit_x87.S`, each load's log says `build: emit_pkt.c not built - step C off`,
  and every draw goes through step B.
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
(WP2's probe format).

**Python tests**, from the repository root:

```bash
python3 -m pytest -q -p no:cacheprovider tests/python/test_minigl_build.py \
    tests/python/test_minigl_probe.py tests/python/test_minigl_x87_xform.py \
    tests/python/test_minigl_wine.py
```

- `test_minigl_build.py`: the clean-room tripwire, `exports.txt` and the ownership rules, the
  builds (exports, imports, audit, version, reproducibility; SKIPS loudly without mingw),
  `src/mgl_glide.h` against the Glide 2 fork's headers (SKIPS loudly without the fork), and
  the DLL in a 32-bit PE harness (`tests/native/harness/minigl_pe_x86.c`, fake KERNEL32)
  calling every export with its own byte count.
- `test_minigl_probe.py`: WP2's probe (`probe/`); `MGLPROBE_WINE=1` runs it under Wine.
- `test_minigl_x87_xform.py`: the transform and colour scale under the x87 control words.
- `test_minigl_wine.py`: WP9's harness. Without Wine it checks the scripts (everything stays
  in the container), mglsmoke's GL constants against mingw's headers, its call signatures
  against `exports.txt`, and that it builds with no warning. `MGLX_WINE=1` runs `run.sh`,
  `MGLX_Q2WINE=1` runs `q2wine.sh`; each SKIPS loudly when not asked for.
- The lane's tools that read mglx's output have their own: `test_g2rec.py`,
  `test_mglspy.py`, `test_g2diff.py`, `test_shotmatch.py` and the `test_v2run_*.py` set.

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
stub; `strictcheck` reads what that left. Exit 0 = `main rc=0` with `RESULT pass=N fail=0`,
`strict rc=3`, `strictcheck rc=0`.

2026-12-22, mglx 0.1.1: 116 checks and 3 strict checks passed. Five deliberately broken
builds were each caught by the check named for the fault: the clear's two masks swapped,
the clear without its depth enable, `glTexSubImage2D` not sent at once, a strip's odd
triangles in the wrong order, a stray UNSUPPORTED line in `glColor4ubv`.

**Quake II under Wine: `wine/q2wine.sh`.** `quake2.exe` and its own `ref_gl.dll`, with
`+set gl_driver mglx` (the minidriver path), play `demo1.dm2` as a timedemo over mglx and
g2rec's fake Glide, twice, under `MGLX_STRICT=1`. The Quake II tree is copied from the
staged library (`Q2DIR`, default the share's `Quake2Win9x`, read only); `3dfxgl.dll` is
never copied. Each run must reach the timedemo's result line, exit 0, leave no `!!!` line,
and end its Glide session at `grGlideShutdown`; the two runs must then agree call for call.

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

## Run

On `.243` (plan section 5.3, WP10): `voodoo-cleanroom/voodoo2/v2run.py --gl-driver mglx
--gl-dll ../minigl/out/mglx.dll` stages the DLL game-local as `mglx.dll` and starts Quake II
with `+set gl_driver mglx`. mglx is never named `3dfxgl.dll` or `opengl32.dll`, and never
written into the staged library, until it has passed the gate and the user decides.

Off the box, the two Wine runs above are the way to run it: `wine/run.sh` for mglsmoke and
`wine/q2wine.sh` for Quake II. Both keep every log in their output folder: mglx's log
(`mglx_<mode>.log`, `run<n>/mglx.log`), g2rec's (`g2rec_<mode>.log`, `run<n>/g2rec.log`),
what the programs printed, and Quake II's `qconsole.log`.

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
| `MGLX_TRANSPORT` | 1 | 0: step B even when the fork offers the transport |
| `MGLX_VALIDATE` | 0 | 1: re-parse every step C packet |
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

Elsewhere in this tree: `probe/` is WP2's probe, `wine/` WP9's harness, `replay/` WP14's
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
