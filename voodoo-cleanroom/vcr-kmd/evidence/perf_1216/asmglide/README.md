# The asm triangle-setup Glide, built from the deployed commit (2026-12-16)

Clean-room lane. **Built and checked offline; NOT yet run on silicon.** The A/B on `.124` is the
lead's (plan below; design note `voodoo-cleanroom/docs/research/doom3-v5/impl-asmglide.md`).

The article's "faster Glide3" item (r13 section D1) needs an asm Glide from the commit the box runs.
The only one there was, the main tree's `voodoo-cleanroom/out/glide3x_h5_x86.dll` (`bcdf0b6d`,
2026-09-25), is fork `c41b50d`: it predates `5439bb8` (the error callback survives `grGlideInit`,
unmap by the mapping's PID), `d161bd4` (partial-row `min_s`), AA-TRACE, SLIAA-GUARD and
`104fa84` (SAMEMODE-TRUECOLOR); its exports match the deployed DLL's but its imports do not (no
`FlushFileBuffers`, `_fileno`, `_get_osfhandle` - AA-TRACE's flushed trace).

## What was built

Fork `voidsstr/retro3dfx-glide` at **`104fa84`** (`origin/glide-devel-sezero`), unchanged - no
fork branch was needed. `.124`'s `system32\glide3x.dll` is `0fa2da0a`, the C variant of that
commit (proved below).

```bash
cd voodoo-cleanroom
PATH=<retro-agent>/voodoo-cleanroom/build/nasm-install/bin:$PATH ./build-stack.sh --h5-only
```

`--h5-only` (added to `build-stack.sh` here) builds only the two h5 variants with the full run's
arguments: `H5ARGS = CROSS=i686-w64-mingw32- FX_GLIDE_HW=h5 FXGASM_CROSS=1` + the `HOSTFIX` /
`LDFIX` / `DTFIX` overrides + `OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3
-mfpmath=sse`; the asm variant adds `USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1` (no `USE_SSE2`);
each variant from `make clean`, then `dual_abi_relink` (`-static-libgcc`, every
`grFoo`/`grFoo@N`/`_grFoo@N`/`_grFoo` spelling). mingw gcc 13 (`13-win32`), binutils 2.45, nasm
2.16.03. 17 s for both.

| file | md5 | bytes | what |
|---|---|---|---|
| `glide3x_h5_x86.dll` | `08255677c6f3727912633e094385eb32` | 1,090,044 | 3dfx's asm triangle setup + 3DNow!/MMX/SSE specialisations chosen by CPUID |
| `glide3x_h5.dll` | `fc681e11adb52f65840e9aeaaef6d755` | 1,028,030 | C triangle setup - the same code as the deployed `0fa2da0a` |

A second build gives the same bytes except the link time and the PE checksum (6 and 7 bytes).

## The C build is the deployed DLL

The md5 differs (`fc681e11` vs `0fa2da0a`) for three reasons and no other:

1. **The image base.** The relink runs with `--enable-auto-image-base`, and ld derives the base
   from a hash of the OUTPUT PATH: `0x61500000 + ((strhash(path) << 16) & 0x0FFC0000)`. This
   checkout's path gives `0x66cc0000`; the deployed DLL was linked at
   `<session scratchpad>/gbuild/104fa84/src/glide3x/h5/lib/glide3x.dll`, which gives `0x6f6c0000`.
   The formula reproduces all four bases seen (`relink_vs_deployed.txt`). Every absolute address
   in the code and data moves with the base (17,491 bytes differ in the raw files).
2. **The link time**, written twice (COFF header and export directory).
3. **The PE checksum**, which covers both.

Proof, two independent ways:

- `relink_vs_deployed.txt` - the C variant's objects relinked by `relink_at_base.sh` exactly as
  `dual_abi_relink` links them, with only `-Wl,--image-base=0x6f6c0000` added: **9 bytes differ
  from `0fa2da0a`, all in the link time and the checksum.** Code, data, imports, exports,
  relocations and DWARF are byte-identical.
- `check_c_vs_deployed.txt` - the shipped `glide3x_h5.dll` relocated in memory to `0x6f6c0000`
  (its own `.reloc`, `tools/glide_dll_check.py --same-code`): every loaded section identical, the
  headers identical apart from base/time/checksum, and the 6,936 DWARF bytes that differ (the
  static CRT/libgcc objects' debug info holds absolute addresses and is never loaded) all differ by
  exactly the base delta `0x08a00000`.

So the deployed Glide IS `104fa84` built with `build-stack.sh`'s arguments, and an A/B against it
compares exactly the triangle-setup variant.

## The asm build against the C build

- **Exports**: 392, the same names AND ordinals (`check_asm.txt`).
- **Imports**: the C build's plus three msvcrt entries, `_setjmp3`, `longjmp`, `signal` - the
  SIGILL-guarded feature probe of `cpuid.c`, which only the asm build compiles.
- **Every import of both is exported by XP SP3** (kernel32, user32, gdi32, advapi32 and msvcrt
  from `scripts/3dfx/3dfxctl/xp_exports/`; ddraw from `voodoo-cleanroom/tools/xp_exports/ddraw.dll.txt`,
  extracted here from the fleet image's `I386/DDRAW.DL_`, 5.03.2600.5512); none by ordinal;
  subsystem 4.0; `.tls` 8 bytes in both, as in the deployed DLL.
- **Sections**: `.text` 0x48e90 -> 0x4d350, `.data` 0x6f0 -> 0x910, `.rdata` 0xfc24 -> 0xfd64,
  `.reloc` 0x2c08 -> 0x2df4; same section set.
- **Instruction sets** (`tools/glide_dll_check.py`, every instruction of every code section):

  | | C (`fc681e11`) | asm (`08255677`) |
  |---|---|---|
  | 3DNow! / 3DNow!+ | 0 | 89 (`femms` 28, `pfmul` 40, `pfsub` 6, `pfrcp`/`pfrcpit1`/`pfrcpit2` 2 each, `pswapd` 1, ...) |
  | MMX / MMX-ext | 0 / 0 | 451 / 2 (`pminsw`) |
  | SSE1 | 2,756 | 3,054 |
  | `cpuid` | 0 | 5 |
  | **needs SSE2 or later** | **0** | **1: `xorpd %xmm0,%xmm0` in `_check_feature`** |

  That one instruction is `cpuid.c`'s `TEST_SSE2` probe, reached only through
  `has_feature(_CPU_FEATURE_SSE2)`, which `_cpuid()` calls only when CPUID.1:EDX bit 26 (SSE2) is
  set - never on the Athlon XP. Both builds also carry 8 `tzcnt` (`F3 0F BC`) in mingw-w64's
  gdtoa (`__trailz_D2A`, `__d2b_D2A`, `__strtodg`): gcc's `rep bsf`, which a CPU without BMI1
  runs as BSF; the deployed DLL has the same 8 and runs on the box.
- **The asm's struct offsets**: the `FXGASM_CROSS=1` headers generated for this build
  (`fxgasm_104fa84_asm.h`, `fxinline_104fa84_asm.h`) equal, value for value (65 offsets, 4
  constants: `kTriProcOffset 0x9558`, `kTLSOffset 0x8`, `kLostContextOffset 0x96e4`), the output
  of `fxgasm.c` compiled for i686 and RUN on `.124` on 2026-09-25 (`fxgasm_box_run_20260925.h`,
  `fxinline_box_run_20260925.h`; fork `c41b50d`). `GrGC` (fxglide.h) has not changed since
  `839143c`.
- **What changed in the triangle path since the asm build last ran on the box (`c41b50d`)**:
  nothing - no fork commit touches `gxdraw.c`, `gdraw.c`, `xdraw2/3.asm`, `xdrawtri.asm`,
  `xos.inc`, `gstrip.c`, `distrip.c` or `gaa.c`. The fork's work is in init, minihwc, `gtexdl.c`
  (partial rows) and the C TLS accessor.

## What runs on the Athlon XP

`gpci.c` `_GlideInitEnvironment`: `_cpuid()` (only under `GL_X86`) reports MMX, 3DNow!,
3DNow!+, MMX+ and SSE - not SSE2. The selection then runs in source order MMX, SSE, 3DNow!, SSE2,
so **3DNow! is installed last and wins**:

| Glide entry (what our ICD calls) | C build | asm build on the Athlon XP |
|---|---|---|
| `grDrawTriangle` | `gdraw.c` -> `_trisetup_Default_*` -> `_internal_trisetup` | `xdrawtri.asm` (GC from `[fs:18h]+tlsOffset`, lost-context check, `jmp [gc+0x9558]`) -> **`_trisetup_3DNow_win_cull_valid`** (`_win_nocull_valid`, `_win_cull_invalid`, `_win_nocull_invalid` by cull mode and state) |
| `grDrawVertexArray(GR_TRIANGLES)`, `...Contiguous(GR_TRIANGLES)` | `_grDrawTriangles_Default` | **`_grDrawTriangles_3DNow`** |
| strips and fans | `_grDrawVertexList` | **`_grDrawVertexList_3DNow_Window`** (clip coords `_Clip`) |
| texture downloads (all but the narrowest mip levels) | `_grTexDownload_Default_*` | **`_grTexDownload_3DNow_MMX`** |

The SSE procs (`_trisetup_SSE_*`, `_grDrawTriangles_SSE`) are built in and never selected here.
`FX_GLIDE_NO_CPU_EXTENSIONS=1` (asm build only; the C build never reads it) forces the plain x86
asm: `_trisetup_Default_*` from `xdraw2.asm`, `_grDrawTriangles_Default`, `_drawvertexlist`.

## Risks

1. **TLS index >= 64.** The asm path reads the GC from the TEB's 64 inline slots
   (`[fs:18h] + 0xE10 + 4*index` on XP). `initThreadStorage()` reports an index >= 64 through
   `GrErrorCallback`, but our ICD's callback returns and Glide carries on, so the first triangle
   would jump through garbage. `.124` has handed out low indices (h3 measured 18). The guard exists
   on the local, unpushed branch `retro3dfx-tls64-guard` (`1ac2d04`, over `0401004`): port it to
   `104fa84` before the asm build becomes the system Glide. It is not in this build, which is
   `104fa84` exactly.
2. **Not this build on silicon.** The `c41b50d` asm build rendered Quake II and III on `.124`, one
   chip and four (cfg 5), 0 failed cells: Quake II 221.9 -> 225.5 fps (+1.6 %) and Quake III
   133.2 -> 133.8 (+0.5 %) at 320x240 on one chip, within 3 % (noise) at four chips
   (`voodoo-cleanroom/README.md` section 13.3, `docs/v56k-benchmark-plan.md` 2026-09-25).
3. **Gain is small by construction.** In Quake III 1024x768x32 cfg 5 Glide is 33.3 % of the
   render thread but `_internal_trisetup` only 7.0 % (`perf_1215/prof/`); in DOOM 3 640x480 the
   triangle submission is 9.3 % (r07). Much of that time is stores into the write-combined FIFO,
   which 3DNow! does not shorten.
4. Image base `0x66cc0000` vs the deployed `0x6f6c0000`: no per-frame effect (same RVAs and
   alignment; a rebase costs load time only).

## How to A/B it on `.124`

`system32\glide3x.dll` is the deployed C build (`0fa2da0a`) and **stays untouched**: the asm arm
is a game-local `glide3x.dll` beside the game exe, which v56k_bench's `allours` lanes stage from
`V56K_CLEANROOM_GLIDE` (md5 read back), remove again in the next `retrogl` cell and at the end of
each run. The `retrogl` lanes load system32's Glide. Same ICD in both arms (game-local
`retrogl.dll` for Quake II/III, `system32\retroicd.dll` for DOOM 3 - both from
`V56K_CLEANROOM_ICD`).

`run_ab.sh` + `cells_ab.json` (**not run**): one clean safe-reboot round (`v56k_aa_round.py
--cfg 5`), 4 chips no AA, 32-bit, vsync off; A-B-A-B at 640x480 (the CPU-bound size), one pair at
1024x768, and one asm arm with `FX_GLIDE_NO_CPU_EXTENSIONS=1`:

- **Quake III** 1.32c `demo four` timedemo (`quake3:retrogl` vs `quake3:allours`, uncompressed
  textures);
- **Quake II** timedemo (`quake2:retrogl` vs `quake2:allours`);
- **DOOM 3** `timedemo demo1 usecache`, Low spec (`doom3v5:retrogl` vs `doom3v5:allours`:
  `DOOM3_V5.exe` is the only DOOM 3 lane that stages a game-local Glide; for the stock exe the
  system32 file would have to be swapped - back it up, verify its md5, restore `0fa2da0a` after);
- two profiled Quake III cells (`*_prof`, `RETROGL_PROF`) - not for fps.

What proves it worked:

1. Each `allours` row names our h5 glide3x md5 `08255677` (game-local) - the Quake II/III ones
   with an api column ending `-x86` - and each `retrogl` row names `0fa2da0a` (system32).
2. `icdprof.py` on `prof_q3_x86.txt` (`--dll glide3x.dll=glide3x_h5_x86.dll`) shows Glide time
   in `__trisetup_3DNow_*`, `__grDrawTriangles_3DNow@12` / `__grDrawVertexList_3DNow_Window@20`
   and their labels, and **no `_internal_trisetup`**; `prof_q3_c.txt` shows `_internal_trisetup`
   as before (7.0 % at 1024x768 on 2026-12-15).
3. The fps: asm minus C at 640x480 beyond the pair-to-pair spread (Quake III's A0/A1 read 107.8 /
   108.4 at 1024x768 on 2026-12-15). Expected 0 to +3 %, largest in Quake II at 640x480.
4. The frames: the 3DNow! setup copies the vertices and only computes the cull sign, so a matched
   frame should be pixel-identical - `run_ab.sh` ends with `v56k_shots.py --stack retrogl` and
   `--stack allours` (Quake III, Quake II, 640x480x32, the engine's own lossless capture at a fixed
   demo frame, same boot); a difference is a finding. (`d3shots_093.py` pins no Glide: DOOM 3's
   frames would need the system32 swap.)
5. Nothing broke: no `TLS index higher than 64` or other fatal Glide error in the ICD's log, the
   maplog (`C:\RETRO_AGENT\cr\maplog.txt`) shows clean unmaps, no failed cell.
6. Afterwards: no `glide3x.dll` left in `C:\Games\Quake3-TeamArena`, `C:\Games\Quake2Complete`
   or `C:\Games\Doom3` (`DIRLIST`), and `system32\glide3x.dll` still `0fa2da0a`.

Decision: the asm build is worth deploying only if it beats the C build beyond the noise with
identical frames - and then only after the TLS64 guard is ported to it.

## Files

| file | what |
|---|---|
| `glide3x_h5_x86.dll`, `glide3x_h5.dll`, `MD5SUMS` | the two builds |
| `check_c_vs_deployed.txt`, `check_asm.txt` | `tools/glide_dll_check.py` output |
| `relink_vs_deployed.txt`, `relink_at_base.sh` | the forced-base relink and the script that made it |
| `fxgasm_104fa84_asm.h`, `fxinline_104fa84_asm.h` | the asm offsets this build was assembled with |
| `fxgasm_box_run_20260925.h`, `fxinline_box_run_20260925.h` | `fxgasm.c` run on `.124`, 2026-09-25 |
| `cells_ab.json`, `run_ab.sh` | the A/B round (not run) |

Tests: `tests/python/test_h5_glide_asm_build.py`.
