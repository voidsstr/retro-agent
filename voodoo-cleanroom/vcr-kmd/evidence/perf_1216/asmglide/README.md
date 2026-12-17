# The asm-setup Glide for the `.124` A/B, built from the deployed commit (2026-12-16)

Clean-room lane. **Built and checked offline; NOT yet run on silicon.** The A/B on `.124` is the
lead's (plan below; design note `voodoo-cleanroom/docs/research/doom3-v5/impl-asmglide.md`).

The article's "faster Glide3" item (r13 section D1) needs an asm Glide from the commit the box runs.
The only one there was, the main tree's `voodoo-cleanroom/out/glide3x_h5_x86.dll` (`bcdf0b6d`,
2026-09-25), is fork `c41b50d`: it predates `5439bb8` (the error callback survives `grGlideInit`,
unmap by the mapping's PID), `d161bd4` (partial-row `min_s`), AA-TRACE, SLIAA-GUARD and
`104fa84` (SAMEMODE-TRUECOLOR).

**Second pass, after an independent review (same day).** The first version (commit `2fb4f01b`;
the review read it as `bedbe9fe`, before a rebase) shipped `104fa84`'s asm build unchanged
(`08255677`). The review found that the A/B is not the triangle setup alone, that the TLS guard it
called "unpushed" was on GitHub (it was: `retro3dfx-tls64-guard` = `1ac2d04`) and should be in the
A/B DLL, that `run_ab.sh` carried on after a failed round, an asm-only endless loop in a texture
download, and that nothing on the box said which CPU path ran. Now:

- the asm DLL comes from fork branch **`retro3dfx-asm-104fa84`** (**`b11235b`**, pushed) = `104fa84`
  + five commits: **TLS64-GUARD** (`1ac2d04` cherry-picked unchanged), **PARTIALROW-4BIT** and its
  **r2** (the loop), **CPU-PATH** (one line per process naming the routines installed),
  **LFB-DSTALIGN** (third pass, below). `compare_commits.txt`: it is the reviewed `104fa84` asm
  build plus exactly 6 changed objects;
- the section "Everything that differs" lists every routine the asm build runs instead of the C
  build's, with the titles that reach it;
- `run_ab.sh` stops at the first failed step, in two stages (DOOM 3 separate and supervised), with
  `ab_check.py` checks before and after each round, and prints the read-only commands they send.

**Third pass, after a second review (same day).** The Glide changes were found correct; the harness
was not safe enough to run unattended, and one pre-existing asm-only defect was found:

- **the round itself now stops after a failed cell.** `v56k_aa_round.py` never read a cell's
  `v56k_bench` exit status: after `THE BOARD IS WEDGED` (exit 4) it launched every remaining cell on
  that board and returned 0 (shown offline on these cells: the first asm cell wedges, 15 more run, 8
  on the asm DLL). A wedge now stops it always; `run_ab.sh` passes `--stop-on-cell-failure`, so ANY
  failed cell (a non-zero exit, a timeout, no fps) stops it - exit 10, nothing more launched;
- **the ICD is checked.** The lanes OVERWRITE their ICD file whenever its md5 differs from `ICD` -
  Quake II/III's game-local `retrogl.dll`, DOOM 3's `system32\retroicd.dll`, the system ICD of every
  OpenGL title - and the only guard compares version tags, which every 0.1.93 build r1..r10 shares.
  The preflight refuses a box file that is not `ICD` (`ALLOW_ICD_RESTAGE=1` for a re-stage meant);
  `post` requires every lane to hold exactly `ICD`;
- **each attempt starts empty**: an earlier `ab_<stage>/` is moved aside to `ab_<stage>.prev-...`
  (`results.csv` appends, and a failed capture left the previous attempt's frame to be compared);
- **`STAGE_OK` names what passed** - the host, the asm DLL's md5, the ICD's md5 - and the doom3
  stage refuses any other;
- **a fetched profile must be this round's**: `report --prof` refuses one that is empty, has no
  samples, or is byte-identical to the file the box held before the round (preflight records it);
- **the plain-x86 cells run last**: that path has never run on silicon either (risk 2);
- **LFB-DSTALIGN** (fork `b11235b`): the GCC versions of `MMX_DSTLINE4`/`FPU_DSTLINE4`
  (`grLfbWriteRegion`, 32 bpp, asm build only) tested `testl $1, %edi` where 3dfx's MSVC and Watcom
  versions test `edi, 4`, so a row starting at an odd pixel stored every 8 bytes 4 mod 8. Fixed in
  place: the A/B DLL `9f294b84` differs from `44c63e2e` in exactly those two immediates
  (`lfb_dstalign_vs_44c63e2e.txt`). Not reached by the A/B - our ICD never calls
  `grLfbWriteRegion` - but in the DLL that would become the system Glide (README 16.1 H11).

## What is here

| file | md5 | bytes | fork commit | what |
|---|---|---|---|---|
| `glide3x_h5_x86.dll` | `9f294b842689ca6cb54c1d2fa2fd3bf7` | 1,091,721 | `b11235b` (`retro3dfx-asm-104fa84`) | **the A/B's asm arm**: 3dfx's asm triangle setup + 3DNow!/MMX/SSE routines chosen by CPUID |
| `glide3x_h5.dll` | `fc681e11adb52f65840e9aeaaef6d755` | 1,028,030 | `104fa84` | the C build: the same code as `.124`'s `system32\glide3x.dll` `0fa2da0a` (the A/B's C arm) - kept to prove that and to symbolise the C arm's profile |

`BUILT_FROM` records the commits; `tests/python/test_h5_glide_asm_build.py` reads the fork sources
AS COMMITTED there (`git show <commit>:<path>`), compares blob ids against `104fa84`, and skips
loudly when no fork clone has the commit. The asm build reviewed first, `104fa84` unchanged
(`08255677`), is in this directory's history (commit `2fb4f01b`); `compare_commits.sh` rebuilt it
byte-for-byte in code. Two builds of `7af6bd5` were made: `f1288df8` (13:15) and `44c63e2e` (13:58,
the A/B DLL of the second pass); `glide_dll_check.py --same-code`: every section and the DWARF
identical. The third pass's `b11235b` build, `9f294b84` (16:27), differs from `44c63e2e` in two
`.text` bytes and nothing else but the link time and checksum (`lfb_dstalign_vs_44c63e2e.txt`).

## What was built

```bash
cd voodoo-cleanroom      # with build/retro3dfx-glide on branch retro3dfx-asm-104fa84 (b11235b)
PATH=<retro-agent>/voodoo-cleanroom/build/nasm-install/bin:$PATH ./build-stack.sh --h5-only
```

`--h5-only` builds only the two h5 variants with the full run's arguments: `H5ARGS =
CROSS=i686-w64-mingw32- FX_GLIDE_HW=h5 FXGASM_CROSS=1` + the `HOSTFIX` / `LDFIX` / `DTFIX` overrides
+ `OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse`; the asm variant adds
`USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1` (no `USE_SSE2`); each variant from `make clean`, then
`dual_abi_relink` (`-static-libgcc`, every `grFoo`/`grFoo@N`/`_grFoo@N`/`_grFoo` spelling). mingw
gcc 13 (`13-win32`), binutils 2.45, nasm 2.16.03. 16 s for both (2026-12-16 16:27). The same run's
C variant (`b91db44d`, not kept - it is `b11235b`'s C build, NOT the A/B's C arm) passed the same
checks: 392 exports = `fc681e11`'s, XP SP3 imports, no SSE2. (`make clean` deletes the fork's
tracked `glide3x/h5/glide3/src/glide.res`; restore it with `git checkout` after a build.)

The branch, over `104fa84` (`compare_commits.txt` lists the objects; it only ADDS lines, but for
LFB-DSTALIGN's two immediates changed in place):

| commit | files | what | cost |
|---|---|---|---|
| `383140a` TLS64-GUARD | `gthread.c`, `diglide.c` | `1ac2d04` (pushed as `retro3dfx-tls64-guard`, over `0401004`) cherry-picked unchanged. A TLS index the build cannot use withdraws every board: `grGlideInit` stops, `grGet(GR_NUM_BOARDS)` answers 0 and our ICD fails the context cleanly - instead of the asm reading the GC past the TEB's 64 inline slots | init only |
| `14c8192` PARTIALROW-4BIT, `7af6bd5` its r2 | `gtexdl.c`, new `h5partialrow.h` | `grTexDownloadMipMapLevelPartialRowExt` sends a 4-bit (FXT1/DXT1) row with an ODD dword count (`max_s` - 1 is the only odd count a level has) to column 1, `_grTexDownload_Default_4_8`, in every table: the MMX/3DNow! routines copy two dwords a step and with `max_s` 1 never stopped (below). A table column, not a direct call, so a lost context still gets the null routine. The C build sends the same packets as before (`_Default_4_WideS` with `max_s` 1 = one dword a row at `base + 4*t`); even counts and every 8/16/32-bit row - all our ICD sends - keep their column (`tests/native/test_h5_partialrow_4bit.c`, exhaustive). r1 capped the column at `max_s` instead, which also moved `max_s` 2 | one compare per partial-row call |
| `c40e526` CPU-PATH | `gpci.c`, `minihwc.c/.h` | the asm build ends `_GlideInitEnvironment` with one line to the opt-in `RETRO_GLIDE_MAPLOG`, e.g. `cpu: pid=N AuthenticAMD family 6 ... -> triangles 3DNow!, triangle arrays 3DNow!, strips/fans 3DNow!, texture downloads 3DNow!+MMX, LFB copies MMX`, names read back from the installed pointers. The C build compiles none of it (its `gpci.o` is byte-identical) | init only |
| `b11235b` LFB-DSTALIGN | `glfb.c` | the GCC `MMX_DSTLINE4`/`FPU_DSTLINE4` (`_grLfbWriteRegion` at 32 bpp; asm build only) test `$4, %edi` like 3dfx's MSVC (`test edi, 4`) and Watcom versions: `$1` never matched a dword-aligned LFB pointer, so the one-dword step that 8-aligns the destination never ran and a row at an odd pixel stored every `movq`/`fistpq` 4 mod 8. Two immediates in place (no line moved: the C build's `glfb.o` is unchanged). `tests/python/test_h5_lfb_dstalign.py` runs both macros from the commit in a 32-bit freestanding program with EFLAGS.AC set: exact rows and no misaligned access; `7af6bd5`'s raise #AC | none at cfg 5 (our ICD never calls `grLfbWriteRegion`) |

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

| path | C arm (`0fa2da0a` = `fc681e11`) | asm arm on the Athlon XP (`9f294b84`) | reached at cfg 5 by |
|---|---|---|---|
| `grDrawTriangle` entry | `gdraw.c`: GC by `TlsGetValue`, no lost-context test | `xdrawtri.asm`: GC from `[fs:18h]+tlsOffset`, skips the triangle while `*lostContext & 1`, `jmp [gc+0x9558]` | every title |
| triangle setup | `_trisetup_Default_*` -> `_internal_trisetup` (C) | **`_trisetup_3DNow_win_cull_valid`** / `_nocull_valid` / `_cull_invalid` / `_nocull_invalid` (`xdraw2.asm`) | every title |
| triangle arrays (`grDrawVertexArray[Contiguous](GR_TRIANGLES)`) | `_grDrawTriangles_Default` (C) | **`_grDrawTriangles_3DNow`** (`xdraw3.asm`) | every title (our ICD batches triangles this way) |
| strips and fans | `_grDrawVertexList` (`gstrip.c`) | **`_grDrawVertexList_3DNow_Window`** (`_Clip` unused: our ICD sends window coordinates) | every title |
| texture downloads | `_grTexDownload_Default_*` (C) | **`_grTexDownload_3DNow_MMX`** for rows of 2+ dwords; it writes a one-dword NULL packet first when the FIFO pointer is not 8-aligned, so the command stream is not byte-identical (`_grTexDownload_MMX`, the Pentium III routine, is built in and not selected here) | level loads; Quake II's dynamic lightmap patches every frame (`fxTMReloadSubRect` partial rows); DOOM 3's `_currentRender` |
| LFB reads (`grLfbReadRegion`) | dword loop | `MMX_SRCLINE` (`movq`); `FPU_SRCLINE` (x87 `fildll`/`fistpll`) without MMX | DOOM 3: `glCopyTexSubImage2D` reads spans through it (`_grLfbReadRegionOrigin` 1.9 % of the C profile, r01 / r07); not Quake's timedemos |
| LFB writes (`_grLfbWriteRegion`) | dword loop | `SET_LFB_STRAIGHT` + `MMX_DSTLINE2/4`; `FPU_DSTLINE2/4` without MMX (the 32-bit ones 8-aligned since LFB-DSTALIGN) | nothing: our ICD never calls `grLfbWriteRegion` (only `fxg.c`'s trace wrapper names it) |
| AA readback (`hwcAAReadRegion`, `hwcReadRegion565/1555/8888`, `hwcAAScreenShot`) | C | MMX | **not at cfg 5** (no AA) |
| lost context | noticed at the next FIFO make-room (`fifo.c`, `GLIDE_CHECK_CONTEXT`), then the null routines | as C, AND checked per call by `grDrawTriangle` and every 3DNow! routine | a window taking the focus mid-cell |
| CPU detection | none | `_cpuid` + `check_feature` (SIGILL/`setjmp` probes; imports `_setjmp3`, `longjmp`, `signal`) | init |
| the branch's five commits | - | above | init; one compare per partial row |

**What the frames prove.** The Quake shots (`v56k_shots.py`) are the engine's own `screenshot`:
`glReadPixels(GL_RGB, GL_UNSIGNED_BYTE)`, which at 32 bpp our ICD serves with
`fxDDReadPixels8888` (`fxdd.c`, the ICD the box runs) - `grLfbLock` and plain loads in the ICD;
`grLfbLock` has no `GL_X86` code (`glfb.c`), so the capture is the same code in both arms.
`grLfbReadRegion` is only Mesa's span path (`fxReadRGBASpan_ARGB8888`, `fxddspan.c`: a
`glCopyTexSubImage2D`, a `glReadPixels` with pixel-transfer state or another format). So a
difference between the arms' Quake frames comes from what was drawn, not from the capture. (The
review assumed the shots went through `grLfbReadRegion`; at 32 bpp with no transfer state they do
not.) DOOM 3's frames would need the system32 swap (`d3shots_093.py` pins no Glide) and are not
taken.

**What a delta means.** Quake III and II: the setup, the vertex arrays and lists, and (Quake II)
the lightmap patches. DOOM 3: the same plus the MMX LFB copy behind `glCopyTexSubImage2D`, so a
DOOM 3 delta cannot be credited to the triangle setup alone. The profiled Quake III cells say which
routines took the time (`ab_check.py report` lists each group of the table above, both arms).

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

  | | C (`fc681e11`) | asm (`9f294b84`) |
  |---|---|---|
  | 3DNow! / 3DNow!+ | 0 | 89 (`femms` 28, `pfmul` 40, `pfsub` 6, `pfrcp`/`pfrcpit1`/`pfrcpit2` 2 each, `pswapd` 1, ...) |
  | MMX / MMX-ext | 0 / 0 | 451 / 2 (`pminsw`) |
  | SSE1 | 2,756 | 3,054 |
  | `cpuid` | 0 | 5 |
  | **needs SSE2 or later** | **0** | **1: `xorpd %xmm0,%xmm0` in `_check_feature`** |

  That one is `cpuid.c`'s `TEST_SSE2` probe, reached only when CPUID.1:EDX bit 26 (SSE2) is set -
  never on the Athlon XP. Both builds carry 8 `tzcnt` (`F3 0F BC`, gcc's `rep bsf`) in mingw-w64's
  gdtoa, which runs as BSF without BMI1; the deployed DLL has the same 8.
- **The guard and the log line are in the A/B DLL**: its image holds the TLS64-GUARD message
  (`the asm triangle setup reads TLS slots 0-63 only`) and the CPU-PATH format; the first A/B DLL
  (`08255677`) and the C build hold neither (`test_h5_glide_asm_build.py`).
- **The asm's struct offsets** (`fxgasm_104fa84_asm.h`, `fxinline_104fa84_asm.h`) equal the output
  of `fxgasm.c` compiled for i686 and RUN on `.124` on 2026-09-25 (`fxgasm_box_run_20260925.h`):
  65 offsets, `kTriProcOffset 0x9558`, `kLostContextOffset 0x96e4`. At `b11235b` they are the
  same: `fxglide.h` and `fxgasm.c` have `104fa84`'s blob ids, and `compare_commits.sh` finds the 9
  nasm objects of the two commits identical but for nasm's COFF time stamp.
- **The triangle path since the asm build last ran on the box (`c41b50d`)**: no fork commit
  touches `gxdraw.c`, `gdraw.c`, `xdraw2/3.asm`, `xdrawtri.asm`, `xos.inc`, `gstrip.c`,
  `distrip.c` or `gaa.c`.

## What runs on the Athlon XP

`gpci.c` `_GlideInitEnvironment`: `_cpuid()` reports MMX, 3DNow!, 3DNow!+, MMX+ and SSE - not
SSE2. The selection runs in source order MMX, SSE, 3DNow!, SSE2, so **3DNow! is installed last and
wins** (table above). The SSE routines are built in and never selected here. The CPU-PATH line in
`C:\RETRO_AGENT\cr\maplog.txt` says so for every asm launch - the only record on the box, because
release builds compile `GDBG_INFO` out.

## Risks

1. **TLS index >= 64 - guarded now.** The asm reads the GC from the TEB's 64 inline slots
   (`[fs:18h] + 0xE10 + 4*index`). Without the guard `initThreadStorage()` only reported a larger
   index through the error callback, which our ICD's returns from. With TLS64-GUARD such a process
   gets no board: the cell fails visibly (the ICD log names `the asm triangle setup reads TLS slots
   0-63 only`) instead of crashing with Glide holding the screen. `.124` has handed out low
   indices (h3 measured 18).
2. **Not on silicon.** The `c41b50d` asm build rendered Quake II and III on `.124`, one chip and
   four (cfg 5), 0 failed cells: Quake II 221.9 -> 225.5 fps (+1.6 %) and Quake III 133.2 -> 133.8
   (+0.5 %) at 320x240 on one chip, within 3 % (noise) at four chips. That A/B (2026-09-25, commit
   `6180d437`) measured only the CPUID-dispatched 3DNow! path. **The plain-x86 path is new on
   silicon too**: `xdraw2.asm`/`xdraw3.asm` assembled without `GL_AMD3D` (`_trisetup_Default_*`,
   `_drawvertexlist`) and the x87 `fildll`/`fistpll` LFB copies have no record of ever running on
   `.124` - so `q3_x86noext_640` and `q2_x86noext_640` run LAST in the unattended quake stage, where a
   failure costs no other cell, and a failed cell stops the round (exit 10: nothing more is launched
   on that board; `v56k_aa_round.py --stop-on-cell-failure`). **No asm Glide has run DOOM 3**: its
   cells are a separate stage, run with someone at the box.
3. **A lost context reads as a speed-up.** The asm `grDrawTriangle` and the 3DNow! routines skip
   their work while `*lostContext & 1` (`_XPAltTabProc` sets it on `WM_ACTIVATEAPP(FALSE)`, a
   display change, minimise, hide or a style change); the C arm keeps drawing until its next FIFO
   make-room. A window that takes the focus mid-cell (a wizard, a console) makes an asm row fast
   with nothing drawn - and still plays every demo frame, so the frame count cannot show it.
   `ab_check.py report` calls an asm cell more than 5 % over its C pair SUSPECT and the script
   stops: check that cell's log and the agent log for a focus change before believing it. The
   bench's quiesce (the "Found New Hardware Wizard" close, the background-task kill list) stays.
4. **The 4-bit partial-row loop - fixed on the branch (r2).** Unreachable from our ICD (it sends no
   compressed level as sub-rows: `fxddtex.c` checks `!texImage->IsCompressed`), but any other
   caller of the extension with FXT1/DXT1 would have written through the FIFO without end. Recorded
   as README 16.1 H10.
5. **Known bug, both builds, not fixed here (README 16.1 H9).** A 32-bit partial row that is two
   texels wide after the 64-bit alignment - two texels at an even `s`, or ONE texel at an odd `s`
   - takes column 1, `_grTexDownload_Default_32_1`, which sends one texel. Fixing it in the asm arm
   alone would make the arms draw different frames, so it is left for its own change and A/B.
6. **An SSE2 build would loop on partial rows** (`_grTexDownload_SSE2_128` with `max_s` 2, and a
   16-wide 4-bit level): one more reason `USE_SSE2` stays out.
7. **The gain is small by construction.** Quake III 1024x768x32 cfg 5: Glide 33.3 % of the render
   thread, `_internal_trisetup` 7.0 %; DOOM 3 640x480: triangle submission 9.3 % (r07). Much of
   that time is stores into the write-combined FIFO, which 3DNow! does not shorten.
8. Image base `0x66cc0000` vs the deployed `0x6f6c0000`: no per-frame effect.
9. **A stopped round can leave the asm DLL beside a game exe.** `v56k_bench` removes the
   game-local `glide3x.dll` only when its cell list finishes; a cell that ends in exit 4 (wedged),
   3 (agent gone) or 5 leaves it there, and the round then stops (exit 10). Until someone deletes
   it, that game runs the asm Glide in normal play; the next preflight refuses while it is there,
   and `run_ab.sh`'s stop message names the read-only `ab_check.py post` that lists it.
10. **LFB-DSTALIGN is not exercised by this A/B.** Our ICD never calls `grLfbWriteRegion`; the
    fixed alignment step (one dword, then 8-aligned `movq`/`fistpq`) is 3dfx's MSVC code path, run
    here only by the freestanding harness of `test_h5_lfb_dstalign.py` - never on `.124`.

## How to A/B it on `.124`

`system32\glide3x.dll` is the deployed C build (`0fa2da0a`) and **stays untouched**: the asm arm is
a game-local `glide3x.dll` beside the game exe, which v56k_bench's `allours` lanes stage from
`V56K_CLEANROOM_GLIDE` (md5 read back) and remove again. The `retrogl` lanes load system32's
Glide. Same ICD in both arms (`V56K_CLEANROOM_ICD`; `.124` runs 0.1.93 r10, `def82204`) - and
**pass exactly the build the box runs**: the lanes overwrite Quake II/III's game-local
`retrogl.dll` and, in the doom3 stage, `system32\retroicd.dll` (every OpenGL title's ICD) with `ICD`
whenever the md5 differs, and their downgrade guard cannot tell one 0.1.93 build from another. The
preflight refuses a box file that is not `ICD`; `ALLOW_ICD_RESTAGE=1` makes that a warning, for a
re-stage that is meant.

**First, by hand if wanted, the switch check the preflight makes.** `FX_GLIDE_NO_CPU_EXTENSIONS`
is read by `hwcGetenv`: the process environment, then HKCU, then HKLM at the Glide key -
`SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide` when HKLM has `3dfxvs\Device0`, else the
`banshee` one. These are the read-only agent commands `ab_check.py preflight` sends (printed by
`ab_check.py commands`, which `run_ab.sh` runs first); none of them may show the value set to a
non-zero number:

```
REGREAD HKCU "SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
REGREAD HKCU "SYSTEM\CurrentControlSet\Services\banshee\Device0\glide"
REGREAD HKLM "SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
REGREAD HKLM "SYSTEM\CurrentControlSet\Services\banshee\Device0\glide"
REGREAD HKLM "SYSTEM\CurrentControlSet\Services\3dfxvs\Device0"
REGREAD HKCU "Environment"
REGREAD HKLM "SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
EXEC cmd /c set FX_GLIDE_NO_CPU_EXTENSIONS
```

(then `DOWNLOAD C:\WINDOWS\system32\glide3x.dll` for its md5, a `DIRLIST` of each game directory,
`DOWNLOAD C:\RETRO_AGENT\cr\maplog.txt`, a `DOWNLOAD` of each lane's ICD file and of the two
`C:\RETRO_AGENT\cr\prof_q3_*.txt` the profiled cells write). Then:

```bash
ICD=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll \
  bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh quake
ICD=<same> SUPERVISED=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh doom3
```

Each stage is one clean safe-reboot round (`v56k_aa_round.py --cfg 5`: 4 chips, no AA, 32-bit,
vsync off), and **every step's exit status is checked: the first failure stops the script**, so
nothing else touches the board after a refused or broken round. A stage starts from an EMPTY
directory: an earlier attempt's `ab_quake/` or `ab_doom3/` is moved aside, whole, to
`ab_<stage>.prev-<time>-<pid>/`.

0. `ab_check.py commands` prints the commands above (`commands.txt`).
1. `ab_check.py preflight` refuses when `FX_GLIDE_NO_CPU_EXTENSIONS` would read as on in the asm
   cells (the registry value `hwcGetenv` returns, a persisted-environment value, the agent's
   environment), when `system32\glide3x.dll` is not `0fa2da0a`, when a `glide3x.dll` already sits
   beside a game exe, or when a lane's ICD file is not `ICD` (absent included; `ALLOW_ICD_RESTAGE=1`:
   a warning); it warns about values Glide would not read and a game directory that lists nothing;
   it records the size of `maplog.txt` and the md5 of each `prof_q3_*.txt` already on the box.
2. the round (`cells_ab_quake.json` / `cells_ab_doom3.json`, `--stop-on-cell-failure`);
   `v56k_aa_round.py`'s own preflight (exit 4), its agent-gone (6) and AA-session (7) checks, and a
   FAILED CELL (10: `v56k_bench` exited non-zero - 4 = THE BOARD IS WEDGED -, timed out or printed
   no fps; nothing after it is launched): any non-zero exit stops, with that status. After a stop:
   safe-reboot the box, then the printed read-only `ab_check.py post` lists a `glide3x.dll` a
   stopped cell left beside a game exe (risk 9).
3. `ab_check.py post`: this round's part of `maplog.txt` (`maplog_ab.txt`), no `glide3x.dll` left
   in a game directory, `system32` still `0fa2da0a`, every lane's ICD exactly `ICD` (`post.json`).
4. `ab_check.py report` (`ab_report.txt`; exit 1 a check failed, 3 SUSPECT - both stop).
5. quake stage only, and only after all of the above passed: the two profiles (`icdprof.py
   --fetch --top 200`), the matched frames of both arms (`v56k_shots.py --stack retrogl` /
   `allours`, Quake III and II, 640x480x32, same boot), `post` again, and the full report - which
   judges each matched frame (item 6 below: identical, ROUNDING within `asm-rounding`, or a
   PROBLEM), and refuses a fetched profile that is empty, has no samples or is byte-identical to
   the file the box held before the round (`icdprof.py --fetch` writes an empty file and exits 0
   when there is none).
   `ab_quake/STAGE_OK` is written only when all of it passed, and names the host, the asm DLL's md5
   and the ICD's md5; the doom3 stage refuses without it, with any other host, DLL or ICD, and
   without `SUPERVISED=1`.

The stop-on-failure behaviour is tested without a box (`tests/python/test_h5_glide_asm_ab.py`:
`run_ab.sh` run with a stub interpreter; `ab_check.py` against a fake agent;
`tests/python/test_v56k_aa_round_stop.py`: the round's own `amain` over these cells, a real
subprocess per cell running a stub `v56k_bench.py`). Neither script had run against `.124` when
this was written; the Glide 094 pair's quake stage ran them there on 2026-12-16
(`../glide094/README.md`, "On `.124`").

The quake stage: Quake III 1.32c `demo four` timedemo (uncompressed textures) and Quake II
timedemo, A-B-A-B at 640x480 (the CPU-bound size), one pair at 1024x768, then `q3_c_prof` /
`q3_x86_prof` (`RETROGL_PROF`, 1024x768; not for fps), and LAST a plain-x86 cell each (never run on
silicon: a failure there costs no other cell). The DOOM 3 stage:
`timedemo demo1 usecache`, Low spec, `DOOM3_V5.exe` (the only DOOM 3 lane that stages a
game-local Glide), A-B-A-B at 640x480; its asm cells set `RETRO_GLIDE_MAPLOG` themselves (the
DOOM 3 lane does not).

## What proves it worked (`ab_check.py report` checks each)

1. Every cell produced fps, and each row's `glide3x_md5` is its arm's DLL: `retrogl` rows
   `0fa2da0a996f4bb8bb10dd0522aed02f`, `allours` rows this directory's `glide3x_h5_x86.dll`
   (`9f294b842689ca6cb54c1d2fa2fd3bf7`).
2. Every cell of a title played the same number of demo frames (every committed row so far:
   Quake III `demo four` 1260, Quake II 688, DOOM 3 `demo1` 2148); a cell that differs was cut short.
3. `maplog_ab.txt` has a `cpu:` line for every asm launch, each naming `triangles 3DNow!,
   triangle arrays 3DNow!, strips/fans 3DNow!, texture downloads 3DNow!+MMX, LFB copies MMX` -
   and for the plain-x86 cells `FX_GLIDE_NO_CPU_EXTENSIONS ... x86 asm, C, x86 asm, C, x87`.
4. The profiles: the asm one has Glide samples in `__trisetup_3DNow_*` and none in
   `_internal_trisetup`; the C one has `_internal_trisetup` (7.0 % at 1024x768 on 2026-12-15). The
   report lists both arms' shares of the setup, the `grDrawTriangle` entry, the triangle arrays,
   strips/fans, texture downloads and `_grLfbReadRegionOrigin`, to see where a difference came from.
5. fps per title and size: the asm mean against the C mean and the spread between the C cells.
   Expect 0 to +3 % where the CPU limits (640x480), about 0 where the card does. More than +5 %
   on an asm cell is SUSPECT (risk 3).
6. The Quake frames of the two arms: each matched frame is judged **identical**, **ROUNDING** or a
   **PROBLEM**. ROUNDING is the tolerance named `asm-rounding` (`ab_check.py` `SHOT_ROUNDING_*`):
   every differing pixel within 1 LSB in every channel AND at most 0.05 % of the frame (500 ppm:
   153 px at 640x480, 393 at 1024x768). Frames are judged only by a report run with `--shots` -
   the quake stage's last one; `run_ab.sh`'s first report and the doom3 stage's compare none - and
   that report names its rule on its `shots:` line: `shots: tolerance asm-rounding ...`, or
   `shots: EXACT ...` when identical frames were demanded. A ROUNDING frame is listed with its
   count, largest delta and bbox (PIL's, right/bottom exclusive; `ROUNDING:` lines, which the
   RESULT line counts) and is not a finding. Anything more is a PROBLEM, as before: one pixel 2
   apart, or 1-LSB changes on more of the frame than the cap. Why a tolerance: the two arms are
   different code for the same work - the asm arm's 3DNow!/MMX routines against the C build's
   compiled C, both in single precision (the C build's floats go through SSE, `-mfpmath=sse` in
   `build-stack.sh`) - and different code need not agree to the last bit: a few pixels one step
   apart is that signature, where a wrong texel, a moved edge or a bias is not. That is the
   likely reading, not a traced cause: which routine moved the pixels below has not been found
   (not xdraw3.asm's PFRCP reciprocals - they are in the clip-coordinate paths, and the ICD draws
   in window coordinates, `fxglidew.c`). The first round on silicon (the Glide 094 pair,
   `../glide094/ab_quake/`, 2026-12-16) measured the difference: Quake II's frame differed in 18
   of 307,200 pixels (59 ppm), 17 in one channel and one in two, every difference +1 in the asm
   arm, all on one small distant model; Quake III's in none. The cap is ~8x that. A bias every
   triangle carries, or a dither or gamma change, moves far more of the frame; a geometry or
   texture fault moves pixels by more than 1. What the tolerance cannot tell from rounding is a
   defect that moves at most that many pixels by exactly 1: `--exact-shots` (or `AB_EXACT_SHOTS=1
   ICD=<icd> bash run_ab.sh quake`, which reaches the report through the environment) demands
   identical frames.
7. Afterwards no `glide3x.dll` is left in a game directory, `system32\glide3x.dll` is still
   `0fa2da0a` and every lane's ICD is `ICD` (`post`); the two profiles are this round's.

Decision: the asm build is worth deploying only if it beats the C build beyond the noise with
identical frames (or frames within `asm-rounding`, item 6 - the lead's judgement of the Quake II
frame, 2026-12-16). As the system Glide it would also run every other Glide 3 title through the
routines above - a wider test than this A/B.

## Files

| file | what |
|---|---|
| `glide3x_h5_x86.dll`, `glide3x_h5.dll`, `MD5SUMS`, `BUILT_FROM` | the two builds and their commits |
| `check_c_vs_deployed.txt`, `check_asm.txt`, `cpu_paths.txt` | `tools/glide_dll_check.py` output |
| `relink_vs_deployed.txt`, `relink_at_base.sh` | the forced-base relink and the script that made it |
| `compare_commits.txt`, `compare_commits.sh` | the objects that differ between `104fa84` and the A/B commit, and the script |
| `lfb_dstalign_vs_44c63e2e.txt` | the A/B DLL before and after LFB-DSTALIGN: 11 bytes, two of them code (the immediates) |
| `fxgasm_104fa84_asm.h`, `fxinline_104fa84_asm.h` | the asm offsets this build was assembled with |
| `fxgasm_box_run_20260925.h`, `fxinline_box_run_20260925.h` | `fxgasm.c` run on `.124`, 2026-09-25 |
| `run_ab.sh`, `cells_ab_quake.json`, `cells_ab_doom3.json`, `ab_check.py` | the A/B (not run) and its checks |

Tests: `tests/python/test_h5_glide_asm_build.py` (build, source at the DLLs' commits, DLLs),
`tests/python/test_h5_glide_asm_ab.py` (`run_ab.sh`, `ab_check.py`, the cells),
`tests/python/test_h5_glide_asm_ab_shots.py` (the frame verdicts of item 6: the committed Glide 094
frames - Quake II ROUNDING, Quake III identical, the stage's report re-run RESULT OK - synthetic
frames at every edge, `--exact-shots` / `AB_EXACT_SHOTS`, the wrappers' report flags),
`tests/python/test_v56k_aa_round_stop.py` (the round stops after a failed cell),
`tests/native/test_h5_partialrow_4bit.c` (the partial-row column rule),
`tests/python/test_h5_lfb_dstalign.py` with `tests/native/harness/h5_lfb_dstline.c` (the LFB
row copies run, exact and 8-aligned).
