# Glide 094g - the h5 Glide integration build (2026-12-16)

Clean-room lane. **Nothing here has run on silicon.** Built and checked offline by the Glide
integrator (no hardware access); the `.124` plan, every switch and the hazards are in the design
note [`docs/research/doom3-v5/impl-glide094.md`](../../../../docs/research/doom3-v5/impl-glide094.md).

## What it is

Fork `voidsstr/retro3dfx-glide`, branch **`retro3dfx-094g`** at
`b9f3343858b30eb432ec58d6e83a23b32254f2a3` (pushed), from `104fa84` - the code of `.124`'s
`system32\glide3x.dll` (md5 `0fa2da0a`):

| commit | what |
|---|---|
| `d3281cd` | TLS64-GUARD: `1ac2d04` cherry-picked (the same patch as the asm track's `383140a`) |
| `275ef0a` | merge of `retro3dfx-osd` `60f2a0e` - `FX_GLIDE_OSD`, the on-screen statistics |
| `f277403` | merge of `retro3dfx-quincunx` `1addbe8` - the AA resolve filters (`FX_GLIDE_AA_FILTER`, `_AA_LOD_BIAS`, `_AA8_ROOKS`) |
| `4e66757` | merge of `retro3dfx-asm-104fa84` `7af6bd5` - PARTIALROW-4BIT (+ r2), CPU-PATH |
| `34482ec` | ONE `RETRO3DFX_CAPS` table for the whole build (`gcaps.h`; `hwcaaf.c`'s own table removed; the AA log's caps lines no longer drop markers) |
| `b9f3343` | comments only (a marker named without quotes) |

No merge conflicted. Deleting the overlay's and the AA filters' marked lines from every file they
share with `104fa84` gives the asm tip `7af6bd5` back byte for byte
(`tests/python/test_h5_glide_094g.py`).

## Files

| file | md5 | what |
|---|---|---|
| `glide3x_h5_094g_c_56e37cb1.dll` | `56e37cb1ab868309a01b2a5ed1ba109d` | C triangle setup (the `.124` lane today). Deploy as `system32\glide3x.dll`; keep `0fa2da0a` as the rollback |
| `glide3x_h5_094g_x86_d6aaea31.dll` | `d6aaea312c1acaf7d1f11046ad560c92` | 3dfx's asm triangle setup + 3DNow!/MMX/SSE chosen by CPUID: the asm arm of `run_ab_094g.sh`, staged game-local |
| `vcrctl_094g_38d545ab.exe` | `38d545ab6f7fc7f05301e6d495fedd99` | `vcr-kmd/tools/vcrctl.c` with `aafilter` (the Quincunx track's change), the Makefile's command line; the same code as `../quincunx/vcrctl_aaf_60094656.exe` (4 bytes differ: link time and checksum). Deploy as `C:\vcr\vcrctl_aaf.exe` |

Also here: `MD5SUMS`, `BUILT_FROM` (the fork commit, the variants' build flags),
`check_094g.txt` (`tools/glide_dll_check.py` on both DLLs), `cpu_paths_094g.txt` (the asm build's
MMX/3DNow! routines), `run_ab_094g.sh` (the asm-vs-C A/B of this pair), `cells_094g_off.json`
(round 1: off = old) and `cells_094g_osd.json` (round 2: the overlay).

## What was checked (offline)

- **Build:** `voodoo-cleanroom/build-stack.sh --h5-only` (the same H5ARGS as a full run: `-O2
  -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse`, `FXGASM_CROSS=1`, the dual-ABI
  relink) from a clean checkout of `b9f3343`. 95 warnings over both variants, all in 3dfx's own
  code; none in `gosd.c`, `gcaps.h`, `gaaf.c`, `hwcaaf.c`, `h5aafilter.h` or `h5partialrow.h`.
- **Exports:** 392, names and ordinals equal to `104fa84`'s build (`../asmglide/glide3x_h5.dll`
  `fc681e11`) in both variants.
- **Imports:** the C variant's are `fc681e11`'s exactly; the asm variant's are the asm track's
  `44c63e2e`'s exactly (the C set + `_setjmp3`, `longjmp`, `signal` - the CPUID probe). Every one
  exported by XP SP3.
- **Instruction sets:** the C variant has no SSE2, MMX, 3DNow! or CPUID; the asm variant's only
  SSE2 instruction is the CPUID-guarded probe (`_check_feature xorpd %xmm0,%xmm0`), never reached
  on the Athlon XP; its MMX/3DNow! routines are the asm track's 17, instruction for instruction
  (`cpu_paths_094g.txt`).
- **The capability table:** one `RETRO3DFX_CAPS 1`, 29 markers, every one a whole NUL-delimited
  string that the 3dfx Control Panel's scanner (`ctl_logic.h ctl_caps_collect`) collects; the
  plain merge would have shipped two tables.
- **Each track's code in its build:** the overlay's and the AA filters' log formats in both; the
  TLS64 message for the asm setup, the CPU-PATH line and `FX_GLIDE_NO_CPU_EXTENSIONS` in the asm
  variant only.

Tests: `tests/native/test_h5_glide_094g.c`, `tests/python/test_h5_glide_094g.py`, and the
tracks' own tests (`test_h5_glide_osd.*`, `test_h5_aafilter.c`, `test_h5_glide_aafilter.py`,
`test_h5_partialrow_4bit.c`, `test_h5_glide_asm_*.py`, `test_vcr_kmd_aafilter.c`) run against
this integration.

## Rollback

With no Glide program running, copy the saved `0fa2da0a` back over `system32\glide3x.dll` and read
its md5 back. A game-local `glide3x.dll` left beside a game exe shadows system32 - delete it.
