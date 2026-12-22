# mglx changelog

One entry per build that matters, newest first, each with its version (`mglx 0.1.N`), what
changed and what the runs showed (plan section 5.1). An entry for a build that ran on `.243`
gives the md5 of the `mglx.dll` that ran there. A build that did not reach `.243` says so in
its heading and gives no md5: its bytes carry HEAD's short hash (`+` while `minigl/` has
uncommitted changes), so every commit changes the md5, and only a DLL that ran on the box
pins one.

No build has reached `.243` yet.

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
