# mglspy - what the game asks of its MiniGL

`mglspy.dll` is an OpenGL MiniGL shim for Quake II-era games on the Voodoo 2. It exports the
368 names of `voodoo-cleanroom/minigl/exports.txt` at their ordinals, logs every call the
**game** makes with its arguments and data, and forwards the call unchanged to the next MiniGL
(`MGLSPY_NEXT`, default `MGLNEXT.DLL` beside it). It logs nothing the MiniGL answers: it is the
game's side of the boundary only (plan `voodoo-cleanroom/docs/v2-minigl-plan.md` section 6.3).

It is what tells us which GL calls, states and data a demo window really uses - the input to
mglx's design questions and to `../shotmatch.py`'s coverage check.

```
bash voodoo-cleanroom/voodoo2/tools/mglspy/build.sh [outdir]    # -> <outdir>/mglspy.dll
```

Everything else - the build rules and audit, staging through `v2run.py`, the environment
variables (`MGLSPY_LOG`, `MGLSPY_FRAMES`, `MGLSPY_OUTSIDE`, `MGLSPY_NEXT`, ...), the log format
and what mglspy adds to it (`.ae`, `.arr`, the `wglGetProcAddress` stubs, `!!! MISSING`,
`!!! UNRECORDED`) - is shared with g2rec and written once, in
[`../g2rec/README.md`](../g2rec/README.md).

Files here:

| file | what it is |
|---|---|
| `glsigs.txt` | the signature table: 368 exports plus the six extension names, each with its stack pop, class and argument types; `gen.py` checks it against `minigl/exports.txt` at every build |
| `mkglsigs.py` | made `glsigs.txt` from mingw-w64's public-domain `GL/gl.h` plus hand-written rows (`DllInitialize`, `Glmf*`, `glDebugEntry`, `wgl*`, the extension names); a test holds the table to its output, so an edit to one goes into the other |
| `mglspy_hooks.h` | mglspy's part of the shared recorder: forwarding, the extension stubs, the client state it follows to size data |
| `build.sh` | generates, compiles, links and audits the DLL |

Tests: `tests/python/test_mglspy.py`.
