# The asm-setup Glide for the `.124` A/B, built from the deployed commit (2026-12-16)

Clean-room lane. **Built and checked offline; NOT yet run on silicon.** The A/B on `.124` is the
lead's (plan below; design note `voodoo-cleanroom/docs/research/doom3-v5/impl-asmglide.md`).

The article's "faster Glide3" item (r13 section D1) needs an asm Glide from the commit the box runs.
The only one there was, the main tree's `voodoo-cleanroom/out/glide3x_h5_x86.dll` (`bcdf0b6d`,
2026-09-25), is fork `c41b50d`: it predates `5439bb8` (the error callback survives `grGlideInit`,
unmap by the mapping's PID), `d161bd4` (partial-row `min_s`), AA-TRACE, SLIAA-GUARD and
`104fa84` (SAMEMODE-TRUECOLOR).

**Second pass, after an independent review (same day).** The first version (commit `bedbe9fe`)
shipped `104fa84`'s asm build unchanged (`08255677`). The review found that the A/B is not the
triangle setup alone, that the TLS guard it called "unpushed" was on GitHub and should be in the
A/B DLL, that `run_ab.sh` carried on after a failed round, an asm-only endless loop in a texture
download, and that nothing on the box said which CPU path ran. Now:

- the asm DLL comes from fork branch **`retro3dfx-asm-104fa84`** (`c40e526`) = `104fa84` + three
  commits: **TLS64-GUARD** (`1ac2d04` cherry-picked unchanged), **PARTIALROW-4BIT** (the loop),
  **CPU-PATH** (one line per process naming the routines installed). `compare_commits.txt`: it is
  the reviewed `104fa84` asm build plus exactly 5 changed objects;
- the section "Everything that differs" lists every routine the asm build runs instead of the C
  build's, with the titles that reach it;
- `run_ab.sh` stops at the first failed step, in two stages (DOOM 3 separate and supervised), with
  `ab_check.py` checks before and after each round.

## What is here

| file | md5 | bytes | fork commit | what |
|---|---|---|---|---|
| `glide3x_h5_x86.dll` | `15408d0389a32ad51eb856784e1fac8a` | 1,091,721 | `c40e526` (`retro3dfx-asm-104fa84`) | **the A/B's asm arm**: 3dfx's asm triangle setup + 3DNow!/MMX/SSE routines chosen by CPUID |
| `glide3x_h5.dll` | `fc681e11adb52f65840e9aeaaef6d755` | 1,028,030 | `104fa84` | the C build: the same code as `.124`'s `system32\glide3x.dll` `0fa2da0a` (the A/B's C arm) - kept to prove that and to symbolise the C arm's profile |

`BUILT_FROM` records the commits (the tests read the fork sources AT them). The asm build reviewed
first, `104fa84` unchanged (`08255677`), is in this directory's history (commit `bedbe9fe`);
`compare_commits.sh` rebuilt it byte-for-byte in code.

## What was built

```bash
cd voodoo-cleanroom      # with build/retro3dfx-glide on branch retro3dfx-asm-104fa84 (c40e526)
PATH=<retro-agent>/voodoo-cleanroom/build/nasm-install/bin:$PATH ./build-stack.sh --h5-only
```

`--h5-only` builds only the two h5 variants with the full run's arguments: `H5ARGS =
CROSS=i686-w64-mingw32- FX_GLIDE_HW=h5 FXGASM_CROSS=1` + the `HOSTFIX` / `LDFIX` / `DTFIX` overrides
+ `OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse`; the asm variant adds
`USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1` (no `USE_SSE2`); each variant from `make clean`, then
`dual_abi_relink` (`-static-libgcc`, every `grFoo`/`grFoo@N`/`_grFoo@N`/`_grFoo` spelling). mingw
gcc 13 (`13-win32`), binutils 2.45, nasm 2.16.03. 17 s for both.

The branch, over `104fa84` (`compare_commits.txt` lists the objects):

| commit | files | what | cost |
|---|---|---|---|
| `383140a` TLS64-GUARD | `gthread.c`, `diglide.c` | `1ac2d04` (pushed as `retro3dfx-tls64-guard`, over `0401004`) cherry-picked unchanged. A TLS index the build cannot use withdraws every board: `grGlideInit` stops, `grGet(GR_NUM_BOARDS)` answers 0 and our ICD fails the context cleanly - instead of the asm reading the GC past the TEB's 64 inline slots | init only |
| `14c8192` PARTIALROW-4BIT | `gtexdl.c`, new `h5partialrow.h` | `grTexDownloadMipMapLevelPartialRowExt` caps a 4-bit (FXT1/DXT1) level's column at its dword count: with `max_s` 1 the MMX/3DNow! routines looped forever (below). The C build's bytes are unchanged; 8/16/32-bit rows - all our ICD sends - keep their column (`tests/native/test_h5_partialrow_4bit.c`, exhaustive) | one compare per partial-row call |
| `c40e526` CPU-PATH | `gpci.c`, `minihwc.c/.h` | the asm build ends `_GlideInitEnvironment` with one line to the opt-in `RETRO_GLIDE_MAPLOG`, e.g. `cpu: pid=N AuthenticAMD family 6 ... -> triangles 3DNow!, triangle arrays 3DNow!, strips/fans 3DNow!, texture downloads 3DNow!+MMX, LFB copies MMX`, names read back from the installed pointers. The C build compiles none of it (its `gpci.o` is byte-identical) | init only |

## The C build is the deployed DLL

The md5 differs (`fc681e11` vs `0fa2da0a`) for three reasons and no other:

1. **The image base.** The relink runs with `--enable-auto-image-base`, and ld derives the base
   from a hash of the OUTPUT PATH: `0x61500000 + ((strhash(path) << 16) & 0x0FFC0000)`. This
   checkout's path gives `0x66cc0000`; the deployed DLL was linked at
   `<session scratchpad>/gbuild/104fa84/src/glide3x/h5/lib/glide3x.dll`, which gives `0x6f6c0000`.
   The formula reproduces all four bases seen (`relink_vs_deployed.txt`).
2. **The link time**, written twice (COFF header and export directory).
3. **The PE checksum**, which covers both.

Proof, two independent ways: `relink_vs_deployed.txt` (the C objects relinked by
`relink_at_base.sh` at `0x6f6c0000`: 9 bytes differ from `0fa2da0a`, all link time and checksum)
and `check_c_vs_deployed.txt` (`glide3x_h5.dll` relocated in memory to `0x6f6c0000`: every loaded
section identical; the 6,936 differing DWARF bytes all differ by exactly the base delta).

## Everything that differs between the arms

The A/B is **not** "C vs asm triangle setup". `GL_X86` (any asm build) runs `_cpuid()` and hands
the CPU's features to `minihwc` (`hwcSetCPUInfo`), and that switches C code the C build never
compiles. `cpu_paths.txt` (`tools/glide_dll_check.py --cpu-paths`) lists every routine with
MMX/MMX-ext/3DNow! instructions: 17 in the asm build, none in the C build.

| path | C arm (`0fa2da0a` = `fc681e11`) | asm arm on the Athlon XP (`15408d03`) | reached at cfg 5 by |
|---|---|---|---|
| `grDrawTriangle` entry | `gdraw.c`: GC by `TlsGetValue`, no lost-context test | `xdrawtri.asm`: GC from `[fs:18h]+tlsOffset`, skips the triangle while `*lostContext & 1`, `jmp [gc+0x9558]` | every title |
| triangle setup | `_trisetup_Default_*` -> `_internal_trisetup` (C) | **`_trisetup_3DNow_win_cull_valid`** / `_nocull_valid` / `_cull_invalid` / `_nocull_invalid` (`xdraw2.asm`) | every title |
| triangle arrays (`grDrawVertexArray[Contiguous](GR_TRIANGLES)`) | `_grDrawTriangles_Default` (C) | **`_grDrawTriangles_3DNow`** (`xdraw3.asm`) | every title (our ICD batches triangles this way) |
| strips and fans | `_grDrawVertexList` (`gstrip.c`) | **`_grDrawVertexList_3DNow_Window`** (`_Clip` unused: our ICD sends window coordinates) | every title |
| texture downloads | `_grTexDownload_Default_*` (C) | **`_grTexDownload_3DNow_MMX`** for rows of 2+ dwords; it writes a one-dword NOP packet first when the FIFO pointer is not 8-aligned, so the command stream is not byte-identical (`_grTexDownload_MMX`, the Pentium III routine, is built in and not selected here) | level loads; Quake II's dynamic lightmap patches every frame (`fxTMReloadSubRect` partial rows); DOOM 3's `_currentRender` |
| LFB reads (`grLfbReadRegion`) | dword loop | `MMX_SRCLINE` (`movq`); `FPU_SRCLINE` (x87 `fildll`/`fistpll`) without MMX | DOOM 3: `glCopyTexSubImage2D` reads spans through it (`_grLfbReadRegionOrigin` 1.9 % of the C profile, r01 / r07); not Quake's timedemos |
| LFB writes (`_grLfbWriteRegion`) | dword loop | `MMX_DSTLINE2/4`; `FPU_DSTLINE2/4` without MMX | nothing: our ICD never calls `grLfbWriteRegion` (only `fxg.c`'s trace wrapper names it) |
| AA readback (`hwcAAReadRegion`, `hwcReadRegion565/1555/8888`, `hwcAAScreenShot`) | C | MMX | **not at cfg 5** (no AA) |
| lost context | noticed at the next FIFO make-room (`fifo.c`, `GLIDE_CHECK_CONTEXT`), then the null routines | as C, AND checked per call by `grDrawTriangle` and every 3DNow! routine | a window taking the focus mid-cell |
| CPU detection | none | `_cpuid` + `check_feature` (SIGILL/`setjmp` probes; imports `_setjmp3`, `longjmp`, `signal`) | init |
| the branch's three commits | - | above | init; one compare per partial row |

**What the frames prove.** The Quake shots (`v56k_shots.py`) are the engine's own `screenshot`:
`glReadPixels(GL_RGB, GL_UNSIGNED_BYTE)`, which at 32 bpp our ICD serves with
`fxDDReadPixels8888` (`fxdd.c`) - `grLfbLock` and plain loads in the ICD, the same code in both
arms. `grLfbReadRegion` is only Mesa's span path (`fxReadRGBASpan_ARGB8888`, `fxddspan.c`: a
`glCopyTexSubImage2D`, a `glReadPixels` with pixel-transfer state or another format). So a
difference between the arms' Quake frames comes from what was drawn, not from the capture.
DOOM 3's frames would need the system32 swap (`d3shots_093.py` pins no Glide) and are not taken.

**What a delta means.** Quake III and II: the setup, the vertex arrays and lists, and (Quake II)
the lightmap patches. DOOM 3: the same plus the MMX LFB copy behind `glCopyTexSubImage2D`, so a
DOOM 3 delta cannot be credited to the triangle setup alone. The profiled Quake III cells say which
routines took the time.

**The plain-x86 arm (`FX_GLIDE_NO_CPU_EXTENSIONS=1`) uses no CPU extension anywhere**: the plain
x86 asm setup and strips (`_trisetup_Default_*` from `xdraw2.asm`, `_drawvertexlist`), the C
triangle arrays and texture downloads, and x87 LFB copies. It separates "the asm build with its
3DNow!/MMX routines" from "the asm build without them" - not 3DNow! setup from plain asm setup
alone. (The compiled C code keeps its `-march=pentium3` SSE1 scalar math in every arm.)

## The asm build: facts checked offline

- **Exports**: 392, the same names AND ordinals as the C build (`check_asm.txt`).
- **Imports**: the C build's plus `msvcrt` `_setjmp3`, `longjmp`, `signal` (cpuid.c's probe);
  every import of both is exported by XP SP3 (`scripts/3dfx/3dfxctl/xp_exports/`,
  `voodoo-cleanroom/tools/xp_exports/ddraw.dll.txt` from the fleet image's `DDRAW.DL_`
  5.03.2600.5512); none by ordinal; subsystem 4.0.
- **Instruction sets** (every instruction classified, `tools/glide_dll_check.py`):

  | | C (`fc681e11`) | asm (`15408d03`) |
  |---|---|---|
  | 3DNow! / 3DNow!+ | 0 | 89 (`femms` 28, `pfmul` 40, `pfsub` 6, `pfrcp`/`pfrcpit1`/`pfrcpit2` 2 each, `pswapd` 1, ...) |
  | MMX / MMX-ext | 0 / 0 | 451 / 2 (`pminsw`) |
  | SSE1 | 2,756 | 3,054 |
  | `cpuid` | 0 | 5 |
  | **needs SSE2 or later** | **0** | **1: `xorpd %xmm0,%xmm0` in `_check_feature`** |

  That one is `cpuid.c`'s `TEST_SSE2` probe, reached only when CPUID.1:EDX bit 26 (SSE2) is set -
  never on the Athlon XP. Both builds carry 8 `tzcnt` (`F3 0F BC`, gcc's `rep bsf`) in mingw-w64's
  gdtoa, which runs as BSF without BMI1; the deployed DLL has the same 8.
- **The asm's struct offsets** (`fxgasm_104fa84_asm.h`, `fxinline_104fa84_asm.h`; regenerated at
  `c40e526`: identical) equal the output of `fxgasm.c` compiled for i686 and RUN on `.124` on
  2026-09-25 (`fxgasm_box_run_20260925.h`): 65 offsets, `kTriProcOffset 0x9558`,
  `kLostContextOffset 0x96e4`.
- **The triangle path since the asm build last ran on the box (`c41b50d`)**: no fork commit
  touches `gxdraw.c`, `gdraw.c`, `xdraw2/3.asm`, `xdrawtri.asm`, `xos.inc`, `gstrip.c`,
  `distrip.c` or `gaa.c`.

## What runs on the Athlon XP

`gpci.c` `_GlideInitEnvironment`: `_cpuid()` reports MMX, 3DNow!, 3DNow!+, MMX+ and SSE - not
SSE2. The selection runs in source order MMX, SSE, 3DNow!, SSE2, so **3DNow! is installed last and
wins** (table above). The SSE routines are built in and never selected here. The CPU-PATH line in
`C:\RETRO_AGENT\cr\maplog.txt` now says so for every asm launch.

## Risks

1. **TLS index >= 64 - guarded now.** The asm reads the GC from the TEB's 64 inline slots
   (`[fs:18h] + 0xE10 + 4*index`). Without the guard `initThreadStorage()` only reported a larger
   index through the error callback, which our ICD's returns from. With TLS64-GUARD such a process
   gets no board: the cell fails visibly (the ICD log names `the asm triangle setup reads TLS slots
   0-63 only`) instead of crashing with Glide holding the screen. `.124` has handed out low
   indices (h3 measured 18).
2. **Not on silicon.** The `c41b50d` asm build rendered Quake II and III on `.124`, one chip and
   four (cfg 5), 0 failed cells: Quake II 221.9 -> 225.5 fps (+1.6 %) and Quake III 133.2 -> 133.8
   (+0.5 %) at 320x240 on one chip, within 3 % (noise) at four chips. **No asm Glide has run
   DOOM 3**: its cells are a separate stage, run with someone at the box.
3. **A lost context reads as a speed-up.** The asm `grDrawTriangle` and the 3DNow! routines skip
   their work while `*lostContext & 1` (`_XPAltTabProc` sets it on `WM_ACTIVATEAPP(FALSE)`, a
   display change, minimise, hide or a style change); the C arm keeps drawing until its next FIFO make-room. A
   window that takes the focus mid-cell (a wizard, a console) makes an asm row fast with nothing
   drawn. `ab_check.py report` calls an asm cell more than 5 % over its C pair SUSPECT and the
   script stops: check that cell's frames and the agent log before believing it.
4. **The 4-bit partial-row loop - fixed on the branch.** Unreachable from our ICD (it sends no
   compressed level as sub-rows: `fxddtex.c` checks `!texImage->IsCompressed`), but any other
   caller of the extension with FXT1/DXT1 would have written through the FIFO without end.
5. **Known bug, both builds, not fixed here (README 16.1 H9).** A 32-bit partial row that is two
   texels wide after the 64-bit alignment - two texels at an even `s`, or ONE texel at an odd `s`
   - takes column 1, `_grTexDownload_Default_32_1`, which sends one texel. Fixing it in the asm arm
   alone would make the arms draw different frames, so it is left for its own change and A/B.
6. **An SSE2 build would loop on partial rows** (`_grTexDownload_SSE2_128` with `max_s` 2): one
   more reason `USE_SSE2` stays out.
7. **The gain is small by construction.** Quake III 1024x768x32 cfg 5: Glide 33.3 % of the render
   thread, `_internal_trisetup` 7.0 %; DOOM 3 640x480: triangle submission 9.3 % (r07). Much of
   that time is stores into the write-combined FIFO, which 3DNow! does not shorten.
8. Image base `0x66cc0000` vs the deployed `0x6f6c0000`: no per-frame effect.

## How to A/B it on `.124`

`system32\glide3x.dll` is the deployed C build (`0fa2da0a`) and **stays untouched**: the asm arm is
a game-local `glide3x.dll` beside the game exe, which v56k_bench's `allours` lanes stage from
`V56K_CLEANROOM_GLIDE` (md5 read back) and remove again. The `retrogl` lanes load system32's
Glide. Same ICD in both arms (`V56K_CLEANROOM_ICD`).

```bash
ICD=<the ICD build .124 runs> bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh quake
ICD=<same> SUPERVISED=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh doom3
```

Each stage is one clean safe-reboot round (`v56k_aa_round.py --cfg 5`: 4 chips, no AA, 32-bit,
vsync off), and **every step's exit status is checked: the first failure stops the script**, so
nothing else touches the board after a refused or broken round:

1. `ab_check.py preflight` refuses when `FX_GLIDE_NO_CPU_EXTENSIONS` is set in the Glide key the
   asm Glide reads (`hwcGetenv`: environment, then HKCU, then HKLM at
   `SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`, or `...\banshee\...` without
   `3dfxvs\Device0`), when `system32\glide3x.dll` is not `0fa2da0a`, or when a `glide3x.dll`
   already sits beside a game exe; it records the size of `maplog.txt`.
2. the round (`cells_ab_quake.json` / `cells_ab_doom3.json`); `v56k_aa_round.py`'s own preflight,
   its agent-gone and AA-session checks: any non-zero exit stops.
3. `ab_check.py post`: this round's part of `maplog.txt` (`maplog_ab.txt`), no `glide3x.dll` left
   in a game directory, `system32` still `0fa2da0a`.
4. `ab_check.py report` (`ab_report.txt`; exit 1 a check failed, 3 SUSPECT).
5. quake stage only: the two profiles (`icdprof.py --fetch`), the matched frames of both arms
   (`v56k_shots.py --stack retrogl` / `allours`, Quake III and II, 640x480x32, same boot), `post`
   again, and the full report. `ab_quake/STAGE_OK` is written only when all of it passed; the
   doom3 stage refuses without it.

The quake stage: Quake III 1.32c `demo four` timedemo (uncompressed textures) and Quake II
timedemo, A-B-A-B at 640x480 (the CPU-bound size), one pair at 1024x768, a plain-x86 cell each,
then `q3_c_prof` / `q3_x86_prof` (`RETROGL_PROF`, 1024x768; not for fps). The DOOM 3 stage:
`timedemo demo1 usecache`, Low spec, `DOOM3_V5.exe` (the only DOOM 3 lane that stages a
game-local Glide), A-B-A-B at 640x480; its asm cells set `RETRO_GLIDE_MAPLOG` themselves (the
DOOM 3 lane does not).

## What proves it worked (`ab_check.py report` checks each)

1. Every cell produced fps, and each row's `glide3x_md5` is its arm's DLL: `retrogl` rows
   `0fa2da0a996f4bb8bb10dd0522aed02f`, `allours` rows this directory's `glide3x_h5_x86.dll`.
2. `maplog_ab.txt` has a `cpu:` line for every asm launch, each naming `triangles 3DNow!,
   triangle arrays 3DNow!, strips/fans 3DNow!, texture downloads 3DNow!+MMX, LFB copies MMX` -
   and for the plain-x86 cells `FX_GLIDE_NO_CPU_EXTENSIONS ... x86 asm, C, x86 asm, C, x87`.
3. The profiles: the asm one has Glide samples in `__trisetup_3DNow_*` and none in
   `_internal_trisetup`; the C one has `_internal_trisetup` (7.0 % at 1024x768 on 2026-12-15).
   Read `_grDrawTriangles_3DNow@12`, `_grDrawVertexList_3DNow_Window@20`,
   `_grTexDownload_3DNow_MMX@24` and `_grLfbReadRegionOrigin` beside them to see where a
   difference came from.
4. fps per title and size: the asm mean against the C mean and the spread between the C cells.
   Expect 0 to +3 % where the CPU limits (640x480), about 0 where the card does. More than +5 %
   on an asm cell is SUSPECT (risk 3).
5. The Quake frames of the two arms are pixel-identical; any difference is a finding.
6. Afterwards no `glide3x.dll` is left in a game directory and `system32\glide3x.dll` is still
   `0fa2da0a` (`post`).

Decision: the asm build is worth deploying only if it beats the C build beyond the noise with
identical frames. As the system Glide it would also run every other Glide 3 title through the
routines above - a wider test than this A/B.

## Files

| file | what |
|---|---|
| `glide3x_h5_x86.dll`, `glide3x_h5.dll`, `MD5SUMS`, `BUILT_FROM` | the two builds and their commits |
| `check_c_vs_deployed.txt`, `check_asm.txt`, `cpu_paths.txt` | `tools/glide_dll_check.py` output |
| `relink_vs_deployed.txt`, `relink_at_base.sh` | the forced-base relink and the script that made it |
| `compare_commits.txt`, `compare_commits.sh` | the objects that differ between `104fa84` and the A/B commit, and the script |
| `fxgasm_104fa84_asm.h`, `fxinline_104fa84_asm.h` | the asm offsets this build was assembled with |
| `fxgasm_box_run_20260925.h`, `fxinline_box_run_20260925.h` | `fxgasm.c` run on `.124`, 2026-09-25 |
| `run_ab.sh`, `cells_ab_quake.json`, `cells_ab_doom3.json`, `ab_check.py` | the A/B (not run) and its checks |

Tests: `tests/python/test_h5_glide_asm_build.py`, `tests/native/test_h5_partialrow_4bit.c`.
