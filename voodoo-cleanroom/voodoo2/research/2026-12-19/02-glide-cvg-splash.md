# Voodoo 2 lane, Survey 2 of 4: the Glide sources, the splash, FXMEMMAP, speed and frame capture

This was read-only on the host. I did not connect to .243 or the VMs, and I did not edit, build or commit in the shared dirs. To test whether things build, I exported fork commit `83ca6d9` with `git archive` into my scratchpad and built it there. Those trial builds are evidence of buildability only, and the scratchpad is deleted when the session ends.

**Working interpretation (copy this into the docs):** our open Voodoo 2 stack must beat 3dfx's own release-era Voodoo 2 drivers (the 3.02.02 kit) on the same box, .243. That means cvg Glide 2 and Glide 3, our own splash, and the best OpenGL path. The comparison uses the 1998-99 review benchmarks that the stack can run, at equal or better image quality. Published 1998-99 numbers are context only unless the review used a comparable CPU.

**Most important findings:**
1. A P54C-safe Glide 3 for cvg builds with the same fixes and passes the instruction audit.
2. Our Glide 2 already contains 3dfx's logo art, and the existing V5 splash DLL would crash a P54C.
3. Compiling our splash into Glide is the only design that keeps 3dfx art off the screen.
4. FXMEMMAP.VXD is required, its source exists, and the toolchain to build it is installed.
5. Profile before optimising: the Glide side of a frame can probably gain only about 3-10%.

## 1. The Glide sources (fork branch `voodoo2`)

**Fork state.** Branch `voodoo2` is at `83ca6d9`, on top of `38d0bfc`, based on `0401004`, and is pushed (`origin/voodoo2`). The shared worktree `voodoo-cleanroom/build/retro3dfx-glide-v2` has untracked build output in it:
- `glide2x/cvg/lib/glide2x.dll`, md5 `5d3297983df684a6486d046025ec0870`, 505,928 B, from 2026-12-05 01:32
- `glide.res`, `glide2x.def`, `glide2x_us.def`

That DLL is the same file as `.claude/worktrees/voodoo2-lane/voodoo-cleanroom/voodoo2/out/glide2x_v2.dll`, which its BUILD.txt records as "38d0bfc +uncommitted". I could not find the `83ca6d9` build the CSV calls `4c30be68` anywhere on the host, though I did not search exhaustively.

**What `build-v2.sh` builds today:**
- `glide2x_v2.dll`: `USE_X86=1`, `FXGASM_CROSS=1`, `-march=pentium -mtune=pentium -D__USE_MINGW_ANSI_STDIO=0`, relinked with `_grFoo@N` aliases, then audited.
- `glide2x_v2_c.dll`: the C triangle setup, as the A/B control.
- Glide 3 (`g3()`) is built only when `V2_GLIDE3=1`, and it is not relinked or audited.

The builds are not reproducible: there is no `--no-insert-timestamp`, so every build gets a new md5. They are also not stripped (the .debug sections are present): ours is 505,928 B against 3dfx's 226,304 B.

**Glide 3 for cvg, as the tree stands.** It fails at the first step. The host `fxgasm.exe` is compiled with `gcc -m32` and there is no 32-bit libc (`bits/libc-header-start.h` is missing). Even with one, it would run as the wrong program on this host. The tree is also missing every fix:
- `glide3x/cvg/init` is the original 3dfx init with 64-bit-portability edits only.
- There is no `p5math`, no `fxgasm_cross.sh` and no `V2TRACE`.
- `fxhal.h` GET/SET are still plain lvalues.

**Glide 3 for cvg, ported in my scratch copy.** I made three changes:
1. Ran `git diff 38d0bfc^ 83ca6d9 -- glide2x/cvg/init glide2x/cvg/incsrc` with the paths rewritten to `glide3x/cvg`, and applied it with `patch -p1 -F3`. All 10 files applied: `fxhal.h` and `util.c` needed fuzz 2, and I checked both hunks landed in the right place.
2. Copied `glide2x/cvg/glide/src/fxgasm_cross.sh` and changed it to emit `kCurGCOffset` unconditionally and to add `kGCStateInvalid` (g3's `fxgasm -inline` prints both).
3. In `Makefile.mingw`, added `../../init/p5math.o` and the `FXGASM_CROSS` rule.

The result:
- It built (rc 0) with `OPTFLAGS=-O2 -ffast-math -march=pentium -mtune=pentium -D__USE_MINGW_ANSI_STDIO=0`, `-static-libgcc`, `-lmsvcrt` and `USE_X86=1` (xdraw2 + xdraw3).
- Output: `glide3x.dll`, 519,088 B, md5 `881f40917fad0cf3f56ceeea7edc71a8` (timestamped, not reproducible, pre-relink).
- Offsets: 65 `equ` lines. `kCurGCOffset` is 0x2C, `kTriProcOffset` 0x344, `kGCStateInvalid` 0x280, and fog table entries 0x40.
- Audit: only the allowed `_check_feature`, `_mark_section_writable` and `__GetPEImageBase` hits. The pseudo-reloc list is empty.
- Imports: kernel32, user32, advapi32 and msvcrt.
- Exports: every gr/gu function in 3dfx's 3.03 `GLIDE3X.DLL` (md5 `d3adeab7…`, 256,512 B) is present. Missing are 31 `pci*`/`pio*` tool exports, which no kit DLL imports.
- Every import that 3dfx's V2 OpenGL ICD (`3DFXVGL.DLL`) takes from glide3x is present.

Still missing for Glide 3:
- the `_`-alias relink (3dfx's glide3x exports `_grFoo@N`)
- `V2TRACE` in `gpci.c` / `gsst.c`
- the G3 bounds (section 4)
- folding it into `build-v2.sh`
- tests

Unverified: the cross offsets have no MSVC reference to check against, and the Glide 3 cvg asm path (`xdraw3.asm`) has never run on any hardware. The earlier `glide3x_cvg.dll` from `build-stack.sh` (845,530 B, P3/SSE) was never deployed either.

## 2. The splash

**How 3dfx's cvg Glide does it** (same code in g2 `gsst.c:1575-1638` and g3 `gsst.c:1528-1590`):
- It calls `LoadLibrary("3dfxspl2.dll")` (Glide 3: `"3dfxspl3.dll"`) and asks for `_fxSplashInit@24`, `_fxSplash@20`, `_fxSplashPlug@16` and `_fxSplashShutdown@0`.
- The new-style path is switched off in our fork: `if (didLoad & 0/* [dBorca] i am evil! harr-harr */)`. Only an old-style `_fxSplash@16` would ever be called.
- If neither runs, it falls back to the built-in `grSplash()`. In `gsplash.c` that is 3dfx's 3D logo and shield animation, with its art in `splshdat.c` (14,786 lines).
- `FX_GLIDE_NO_SPLASH` turns it off (`gpci.c:761`).
- The "shameless plug" is `_grShamelessPlug()` in `gbanner.c`. It draws a 3dfx logo bitmap from `banner.inc` and is called from `gglide.c:774` only when `FX_GLIDE_SHAMELESS_PLUG` is set.
- **So our cvg Glide 2/3 builds contain 3dfx logo art today.** On .243 our Glide 2 most likely plays the built-in 3dfx animation, because 3dfx's `3DFXSPL2.DLL` exports no `_fxSplash@16`. Not checked on the box.

**3dfx's kit plugins** are `3DFXSPL2.DLL` (md5 `b453996b…`) and `3DFXSPL3.DLL` (`28cb1868…`), 1,105,408 B each, new-style. They import glide2x/glide3x statically. Game-local copies are in the library: `UnrealGold/System/3DfxSpl2.dll` (`08a1b06f…`), and `Carmageddon2/3DfxSpl.dll`, `3DfxSpl2.dll` and `3DfxSpl3.dll`. LoadLibrary searches the game folder first, so **re-enabling plugin loading by those names would show their art in Unreal Gold and Carmageddon 2.**

**Our vcrsplash** (fork `b75f3e7`, on `425ebe4`, based on `cc72588`; files under `glide3x/h5/glide3/splash/`):
- It calls 15 Glide 3 functions: `grVertexLayout`, `grColorCombine`, `grAlphaCombine`, `grDisableAllEffects`, `grDepthMask`, `grDepthBufferFunction`, `grColorMask`, `grCullMode`, `grCoordinateSpace`, `grSstOrigin`, `grClipWindow`, `grRenderBuffer`, `grBufferClear`, `grBufferSwap` and `grDrawTriangle`.
- It resolves them by name at run time. On Win98 `GetModuleHandleExA` is absent, so it falls back to `GetModuleHandleA("glide3x.dll")`.
- cvg Glide 3 exports all 15 (checked against the trial .def).
- cvg Glide 2 lacks `grVertexLayout` and `grCoordinateSpace`. Its `grDrawTriangle@12` takes the fixed `GrVertex`: x, y, z, r, g, b, ooz, a, oow and `tmuvtx[3]`, 72 B.
- The art header `vcrsplash_art.h` is pure C, and its colours are 0-255 floats, which is also what Glide 2 uses.

**The shipped vcrsplash DLL would crash .243.** `3dfxspl3_vcrsplash_b75f3e7.dll` (md5 `ea54675ac092a7eee5f1091f837cc0c3`) is built `-march=pentium3` and contains **26 CMOV/FCOMI instructions**. Never put it on .243. Rebuilt in scratch with `-march=pentium -mtune=pentium` it has 0 (md5 `4a599c66be18b32d6e53016bc23b9e02`) and imports only kernel32. `tests/python/test_vcrsplash.py:149` currently requires `-march=pentium3`.

**Recommendation: compile the splash into cvg Glide 2 and Glide 3** rather than shipping a plugin:
- Replace `gsplash.c`'s `grSplash` body with a renderer over `vcrsplash_art.h`. In Glide 2 it fills `GrVertex` with x/y/r/g/b and snaps x,y to 1/16. In Glide 3 it uses `grVertexLayout`.
- Keep the `grGlideGetState`/`SetState` wrap, `FX_GLIDE_NO_SPLASH` and `grSplash(frame N)`. Clear depth to 0xFFFF on Glide 2.
- Delete the `LoadLibrary` block, take `splshdat.c` out of the link, and make `_grShamelessPlug` a no-op with `banner.inc` removed. Do this in both trees.
- Add a build check that fails if `splshdat`/`banner_data` symbols, or a byte signature of their arrays, appear in either DLL.

Why compiled in: no plugin from SYSTEM or a game folder can show 3dfx art, there is one DLL to deploy, and the same P5 flags and audit apply.

A plugin route also works: remove `& 0`, ship P5 builds of vcrsplash as `3dfxspl3.dll` plus a Glide 2 port as `3dfxspl2.dll`. It loses on the game-local shadowing above and on the SYSTEM copies.

Open questions:
- The art shows four tiles ("the four VSA-100s"). Keep it the same as the V5 or change it for the Voodoo 2 — your decision.
- GetTickCount granularity on Win98 has not been measured. If the animation steps visibly, use RDTSC or timeGetTime.

## 3. FXMEMMAP.VXD

**Required: yes.** `swlibs/newpci/pcilib/fxvxd.c:92` `pciInitialize9x` opens `\\.\FXMEMMAP.VXD`. If that fails, the error is `PCI_ERR_MEMMAPVXD` and no board is found. The pcilib uses:
- `GETLINEARADDR_AUTO` (MapPhysToLinear of BAR0)
- `DECREMENTMUTEX`
- `SETPASSTHROUGHBASE` (`gsst.c:1054`)
- `SETADDRPERM`
- `GETMSR`/`SETMSR`, unused on a P5 since the MTRR guard

PCI config access is direct `in`/`out` from ring 3. Our build defines `DIRECTX`, so the VxD version check is compiled out.

**The VxD does more than mapping memory.** On first map it hooks `VDD_Set_VMType`, `VDD_PIF_State` and `VMM_System_Control` (SET_DEVICE_FOCUS) to flip `fbiInit0` PASSTHRU between the VGA card and the Voodoo 2. It also registers a **CTRL+F9 hot key that toggles passthrough** (`FXMEMMAP.ASM:805-870`, `946`, `1021-1100`). That hot key is a possible keyboard recovery for a killed Glide game. Not verified on hardware, and I don't know whether the agent's synthetic UIKEY reaches VKD.

**Source:**
- Not in the GPL fork: `find -iname '*memmap*'` (case-insensitive) finds only `swlibs/fxmemmap/fxmemmap.h`.
- Present in `retro-3dfx/3dfx Driver Code/SWLIBS/FXMEMMAP/VXD/`: `FXMEMMAP.ASM`, 2,502 lines, MASM, rev 45 of 6/24/99, carrying the Glide GPL header. Also `MAKEFILE` (`ml -coff`, `link /vxd`), `VMM.INC`, `VKD.INC`, `VWIN32.INC` and `VXDTEST.C`.

**Toolchain: already installed.**
- `~/retro3dfx-toolchain/devtools/masm614/bin/ml.exe`
- `devtools/w9xddk/bin/LINK.EXE` and `bin/win98/ADRC2VXD.EXE`
- `inc/win98/VMM.INC`

The kit's binary is md5 `f100ce266dbfd1cc1ee3bde59c4462e3`, 8,104 B. Building our own copy only buys provenance: the VxD maps once at open and is not a speed lever. An original replacement (map, unmap, passthrough base, MSR refused, focus hooks) would be about 300-500 lines of asm. One worthwhile addition would be handing the monitor back to the VGA card when the owning process dies. **Recommendation: keep 3dfx's VxD**, as the lane rules require. Building it from source is optional and later.

## 4. Speed on a P166

**Where the time goes, on what we know.** Quake II 3.20 through 3dfx's MiniGL (`3dfxgl.dll`, 142,848 B, md5 `332ee07b…`) runs at 24-25 fps, about 41 ms or 6.8M cycles per frame. 800x600 runs as fast as 640x480, so the CPU is the limit.

The MiniGL imports 51 Glide 2 calls and draws with plain `grDrawTriangle` (no vertex-list calls), plus per-surface state calls: `grTexSource`, `grTexCombine`, `grColorCombine`, `grAlphaBlendFunction`, `grDepthBiasLevel`, `grConstantColorValue`. Lightmaps go through `grTexDownloadMipMapLevelPartial`. It advertises `WGL_EXT_swap_control`; `glquake_win9x_bench.py:177` sets `gl_swapinterval 0`.

Our hot paths:
- `grDrawTriangle` (`xdrawtri.asm` jumps through `kTriProcOffset`) into `_trisetup[_cull]` (`xdraw2.inc`). This is 3dfx's 1997 asm in koolsmoky's 2004 nasm conversion. Its only P5-specific mark is an AGI-avoiding `nop` at `xdraw2.inc:1046`. The MMX/3DNow! variants are compiled out.
- `GLIDE_PACKED_RGB=1` (g2) and `GLIDE_TRI_CULLING=1` are set.
- FIFO: `fifo.c` `_FifoMakeRoom` reads `cmdFifoReadPtr` over PCI only when the room runs out.
- Fences (`xchg`) run only at a swap or a FIFO wrap, not per triangle.
- Texture downloads use the C `_grTexDownload_Default_*` routines.

Measured A/B so far: demo1 25.2 against 24.0, but demo2 shows parity, and the run-to-run spread is about ±2%. The C triangle-setup build has never been benchmarked.

**G3 (the spins that never time out) in cvg** — none of these loops gives up:
- `fifo.c:574` `while (roomToReadPtr < blockSize)`
- `init/util.c:194` `sst1InitIdleLoop` (behind `grSstIdle`, via `IDLE_HW`)
- `util.c:208` `sst1InitPciFifoIdleLoop`
- `util.c:239` (FBI idle with NOP)
- `gglide.c:797` `while (grBufferNumPending() > 6)`
- the `video.c` vsync do/while loops

The same applies to the g3 tree. The only bounded loop is the one already fixed, `util.c:271-290`.

**Ranked candidates.** The gains are estimates; Glide's share of the frame has not been measured.

| # | Candidate | Expected effect on Quake II, .243 | Effort |
|---|---|---|---|
| 0 | `FX_V2_PROF`: RDTSC counters for cycles in Glide, FIFO stall cycles, swap waits, texture-download bytes and cycles, calls per entry point per frame, written at `grSstWinClose` | none by itself; it decides the rest | S |
| 1 | Skip state calls that change nothing (shadow state in the gr* state entries the MiniGL calls per surface) | 1-4% | M |
| 2 | P5 work on the triangle setup: remove the double jump in the dispatch, check packed vs float RGB on a P5 (float-to-int conversion cost against fewer PCI writes), pairing and fxch | 1-3% | M |
| 3 | Lightmap uploads: unrolled dword stores, fewer per-texel shifts | 0-3% (dynamic lights) | S |
| 4 | Fewer `HW_FIFO_PTR` PCI reads, larger command FIFO, plus the G3 bounds (for robustness) | 0-2% when CPU-bound | S |
| 5 | Host-bridge CPU-to-PCI write posting and bursting (a chipset setting, not driver code; read the host bridge ID with `PCISCAN` first) | unknown, possibly the biggest PCI-write lever | S to investigate |
| 6 | Compiler: `-O3`, `-fomit-frame-pointer`, strip | 0-1% | S |

My expectation is that the Glide side totals about 3-10% over stock. The engine and 3dfx's MiniGL make up the rest of the frame.

**The OpenGL path.** Keep 3dfx's MiniGL over our Glide 2 for the MiniGL games, and use the same MiniGL in both arms of every A/B. Our MesaFX ICD is not usable on .243 as built (`-march=pentium3 -mfpmath=sse`). It also lost on .171's 2.8 GHz P4 (57.2 against the MiniGL's 90.7). Scaling .171's 5.4 ms of transform for 4,728 vertices to a 166 MHz CPU suggests well under 10 fps here; that is an estimate. For games that link `opengl32`, candidates are 3dfx's `3DFXVGL.DLL` ICD (dated Jan 17 2000) over our glide3x, or a P5 build of the vintage SGL ICD from retro-3dfx (the same SGI codebase); measure both. Direct3D titles from the review suite (Forsaken, Incoming, 3DMark99) run on 3dfx's own D3D driver (`3DFX32V2.DLL`), which has no source here. They are outside "our stack" and should be stated as such.

**Quality.** These are available at no fps cost:
- 800x600 runs as fast as 640x480.
- Video filter threshold 0x180c18 (not yet judged by eye).
- Full-size 16-bit textures (SiN).
- `FX_GLIDE_LOD_DITHER`.

Both arms need identical sound settings (22 kHz costs 2-3%) and vsync off. Run at least 5 runs per arm, with a reboot between batches.

## 5. Frame capture for the test harness

**Design.** A header-only module in the style of `v2trace.h`, using only kernel32 (CreateFileA/WriteFile), hooked at the start of `grBufferSwap` in g2 and g3:
- `FX_V2_SHOT=<prefix>` and `FX_V2_SHOT_SWAPS=1,40,300`, counting swaps since `grSstWinOpen`. The splash's own swaps go through the same function, so they are counted too.
- Optional `FX_V2_SHOT_BUF=back|front` and `FX_V2_SHOT_MS`.
- When armed: idle the chip (bounded), call `grLfbReadRegion` (exported @28) one row at a time with 32-bit reads, convert RGB565 to 24-bit BMP written bottom-up, and save `<prefix>_<swap>.bmp`.
- Disarmed cost: one cached environment check at open, then one compare per swap.
- Armed cost: about 153,600 PCI reads per 640x480 frame, roughly 0.1-0.3 s (estimate). Never capture during a benchmark.

**Limits.** The capture is the framebuffer before the Voodoo 2's video filter and gamma table, the same class of limit as the V5's non-`--clut` capture. Say so in every result. A host-side model of the filter and gamma can approximate what reaches the monitor; label it as a model. For a pixel A/B against stock 3dfx Glide, a forwarding proxy `glide2x.dll` would capture the same way over either Glide (use explicit jump thunks; whether Win9x honours export forwarders is unverified).

**Before hardware.** The 86Box VM has a Voodoo 2 (4+4 MB) and a P166 CPU, so `vmshot.py` can photograph the emulated card's output during the splash and the VM will trap any P6 instruction.

## What I could not verify
- Anything on .243 or in the VMs, including which splash plays there today and whether the shipped .243 Glide matches any host file.
- Whether the Glide 3 cvg offsets and asm are correct; the trial build was never executed.
- GetTickCount granularity on Win98, the host bridge chipset, the CTRL+F9 hot key, and Glide's actual share of the frame.

## Recommended build plan
1. **Fork branch** `voodoo2-g3` from `83ca6d9`, in our own fork worktree:
   - Port to `glide3x/cvg` exactly as tested in scratch: the init patch, `fxgasm_cross.sh` with `kCurGCOffset` and `kGCStateInvalid`, `p5math.o`, the `FXGASM_CROSS` rule, plus `V2TRACE` in `gpci.c`.
   - Add the G3 bounds (`_FifoMakeRoom`, the three idle loops, the swap-pending wait, the vsync waits) in both trees, each logging a `V2TRACE` WEDGED line.
2. **Splash:** bring `vcrsplash_art.h` in from `b75f3e7` and render it compiled-in for Glide 2 (`GrVertex`) and Glide 3. Remove `splshdat.c`, `banner.inc` and the plugin `LoadLibrary` from both trees. Add the no-3dfx-art build check.
3. **Harness:** `FX_V2_SHOT` (capture) and `FX_V2_PROF` (RDTSC profile) in both trees.
4. **`build-v2.sh`:**
   - Build g2 asm, g2 C and g3 asm. Relink and audit all three, stripped, with `-Wl,--no-insert-timestamp`.
   - Record md5s in `BUILD.txt`.
   - Add `-march=pentium` to the splash/P5 audit, and update `test_vcrsplash.py` so it no longer pins `pentium3` for the V2 build.
5. **Tests:**
   - Extend `test_voodoo2_glide_fixes.py` to cover the g3 tree and the bounds.
   - Native tests for the GrVertex splash conversion (sharing `vs_frame`) and for the BMP writer (RGB565 to BGR24, bottom-up, padding).
   - A test that the built DLLs contain no 3dfx art.
6. **VM stage:** our Glide game-local, with the splash photographed by `vmshot` and `FX_V2_SHOT`. Exercise Glide 3 through `3DFXVGL` and a Glide 3 test program.
7. **.243 stage:**
   - Keep rollback copies and md5s of 3dfx's files; leave `FXMEMMAP.VXD` and the Voodoo 2 Windows driver alone.
   - Go game-local first: Quake II demo1, demo2 and crusher, SiN, GLQuake, Hexen II.
   - Prove the splash on the card with `FX_V2_SHOT`.
   - Run at least 5 runs per arm with reboots between batches, then the `FX_V2_PROF` profile, then optimisations in the order of the table guided by that profile. Only after that, the system-wide install.
