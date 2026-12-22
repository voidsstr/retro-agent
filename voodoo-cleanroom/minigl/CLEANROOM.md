# Clean-room rules for mglx

These rules bind everyone who writes code in `voodoo-cleanroom/minigl/`. They repeat
sections 2.1 to 2.5 of [`../docs/v2-minigl-plan.md`](../docs/v2-minigl-plan.md), written for
the implementer. They are not optional, and `tests/python/test_minigl_build.py` enforces the
part of them that a machine can check.

## 1. What mglx is

mglx is our own code, under the MIT licence, in this public repository (`LICENSE` at the
repository root; every source file starts with `SPDX-License-Identifier: MIT`). It must
stay ours: nothing in this tree may be copied from 3dfx's OpenGL code, from SGI's, from
id Software's GPL games, or from the GPL Glide fork.

## 2. What you may read

- The OpenGL 1.1 specification.
- The Voodoo 2 specification r1.16 (`Voodoo2_Spec_r1.16_199912.pdf`, bitsavers).
- Our Glide 2 fork, read-only (GPL): `voodoo-cleanroom/build/v2fork-<pin>/`, the pinned
  export, or the `retro3dfx-glide-v2` clone. **Except** the triangle asm `xdraw2.asm`,
  `xdraw2.inc` and `xdraw2.S`, which nobody writing mglx opens.
- id Software's GPL Quake II, Quake and Hexen II sources (GitHub `id-Software/Quake-2` and
  the others), **only** to learn which GL calls, states, extensions and cvars the games
  use. Never copy their code.
- The export tables, import tables, strings and version resources of binaries
  (`objdump -p`, `strings`), including 3dfx's.
- Behaviour measured at our own boundaries (section 4 below).
- This repository's own lane material: `voodoo-cleanroom/voodoo2/README.md`, its `tools/`
  and `results/`, the plan, the tests.

## 3. What you may not do

- Open anything under `/home/voidsstr/development/retro-3dfx/"3dfx Driver Code"/` that holds
  3dfx OpenGL, MiniGL or LIBGL source (`SWLIBS/OPENGL`, `SWLIBS/3DFXGL`, `LIBGL` and the
  like), or any other 3dfx OpenGL, MiniGL, LIBGL or SGL source anywhere.
- Disassemble a 3dfx DLL (3dfx's MiniGL above all) to learn or reproduce its algorithms.
- Copy id's code.
- Copy GPL Glide code or text into this tree. Interface facts (constant values, structure
  layouts, function signatures) are re-declared in our own words in `src/mgl_glide.h` and
  `src/mgl_transport.h`; a host test compares them with the fork's headers at test time.
- Commit, or copy code from, the four 3dfx MiniGL builds in `voodoo2/out/minigl/`. They
  exist only for black-box comparison, and `out/` is gitignored.

Two traps in this repository's own documents, named here so that you recognise them:
- `voodoo-cleanroom/voodoo2/research/2026-12-19/03-opengl-path.md`, line 101, suggests
  starting from 3dfx's leaked LIBGL. The plan rejects that. Do not follow it.
- `voodoo-cleanroom/voodoo2/README.md` names a source file of the vintage SGL ICD's vertex
  cache. Do not open that file.

## 4. Observing 3dfx's MiniGL: decision DN1 is yes

The user has authorised black-box observation of 3dfx's MiniGL at our own boundaries (plan
section 2.4, DN1 = yes):
- its Glide call stream, logged by our own recording glide2x (WP1's g2rec);
- its GL input, logged by our own GL shim (WP1's mglspy) or by a game's own `gl_log 1`;
- its answers to our own probe program (WP2).

None of these reads or disassembles 3dfx code. The observers (WP11) write
`voodoo-cleanroom/docs/v2-minigl-observed.md`: tables of GL input against Glide output and
nothing else. **Implementers code from that document, the GL specification and the Voodoo 2
specification.** Observers and implementers should be different agents.

Observation is not part of the build work: nobody writing a module runs a 3dfx MiniGL.
Where the plan says that a choice waits on an observation (Q1 to Q24, plan section 8.2),
implement the GL 1.1 rule and mark the place

```c
/* until observed: Qn */
```

so that the observation replaces it in one place.

## 5. How the tree enforces this

`tests/python/test_minigl_build.py` has a tripwire over every text file in this tree
(`out/` excepted). It fails on:
- the identifier prefix of the vintage SGL ICD, and source files named after its `SST_`
  prefix;
- SGI's 1991-1997 copyright line;
- the legend that marks SGI's source as unpublished and proprietary;
- the Glide licence header (the fork's files carry 3dfx's own Glide public licence, which
  is not the GNU GPL) and 3dfx's copyright line;
- the internal labels of the fork's triangle asm. The test spells them out; this file does
  not, so that the tripwire can scan it too. An emitter adapted from that asm fails the
  build.

Other rules for step C (WP8): `emit_x87.S` is written from the Voodoo 2 specification's
packet 3 tables (section 11.3) and the transport ABI in `src/mgl_transport.h` and plan
section 9.1. Its author does not open `xdraw2.*` while writing it. The plan's performance
reading did read those files, which is why the rule is written down.

The GPL boundary:
- mglx declares the Glide API itself in `src/mgl_glide.h`: types, constants, prototypes, the
  GrVertex layout. Interface values are facts; no GPL text is copied. The host test
  compares every constant, offset and stack pop with the fork's headers.
- The GPL half of the FIFO transport (`fxV2XGetTransport`) lives in the fork (WP8). mglx
  finds it with `GetProcAddress` at run time and never links it.
- `glide2x.def` lists only names that 3dfx's stock `glide2x.dll` exports, so mglx loads on
  either Glide.

If you are unsure whether a source may be read, do not read it: ask the mgl.h owner.
