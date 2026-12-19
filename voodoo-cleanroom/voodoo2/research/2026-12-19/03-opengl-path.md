# Survey 3 of 4: which OpenGL path the Voodoo 2 on .243 should use

This stage was host-only and read-only. I made no connection to .243, .124 or the 86Box VMs, and changed nothing in the repo or the fork clones. The one file I took from a VM was read out of a backup disk image the VMs do not use: `~/retro-vm/86box/vm98/w98.img.pre-ipx-2026-10-01`. From it I copied Win98 SE's system DLLs to `/tmp/claude-1000/s/853737761776/scratchpad/w98dll/` with `mcopy` and checked every candidate's imports against their export tables.

## Recommendation

**Keep (a), 3dfx's MiniGL over our cvg `glide2x`, as the OpenGL path on .243.** Put the performance and quality work into our Glide 2, which is the layer we own under it.

Neither the MesaFX ICD (b) nor the vintage SGL ICD (c) can beat the MiniGL in the Quake-engine titles on a P166:
- .243 is CPU-bound. Quake II runs 24-25 fps, and 800x600 costs nothing.
- Both ICDs carry a full general-purpose OpenGL pipeline per vertex. The MiniGL is a thin translation layer written for Quake.

Two more release-era 3dfx renderers should join the baseline the user asked us to beat:
- **MiniGL 1.45** (ships in HalfLife1).
- **3dfx's own Voodoo 2 OpenGL ICD, `3dfxvgl.dll` 1.0.0.508**. It is in the 3.02.02 kit and was not on anyone's list.

Working interpretation, to state in the docs: our open Voodoo 2 stack must beat 3dfx's release-era Voodoo 2 drivers on the same box (.243), in the 1998-99 review benchmarks, at equal or better image quality. For OpenGL, the bar is the best 3dfx OpenGL renderer for each title, run over 3dfx's 3.02.02 Glide.

## 1. What the staged OpenGL titles ship, and how each launcher picks it

Share: `/mnt/retro-share/Files/Games-Library/`. Searches were case-insensitive.

| Title | 3dfx GL file | md5 | Version resource / link date | glide2x imports | How the .243 launcher selects it |
|---|---|---|---|---|---|
| Quake1 | `VOODOO/OPENGL32.DLL` (142,848 B) | `332ee07bf420eae26476223be1cbab1d` | "3Dfx OpenGL 1.1 For Quake(TM)", 1.1.0.1, linked 1997-12-19 | 53 | `Q1V640.BAT` / `Q1V800.BAT` / `Q1HIPV` / `Q1ROGV`: `start /w VOODOO\GLQUAKE.EXE -width W -height H -bpp 16`. The DLL in the exe's own folder wins. `VOODOO\GLQUAKE.EXE` md5 is `bcf40493…` |
| Quake2Win9x | `3dfxgl.dll` | same `332ee07b…` | same | 53 | `Play Quake II - Voodoo.bat` writes `baseq2\fleetres.cfg` with `vid_ref gl`, `gl_driver "3dfxgl"`, `gl_mode 3`, then runs `quake2.exe +set s_khz 22`. `ref_gl.dll` md5 is `b6d33427…` |
| Quake2Complete | `3dfxgl.dll` | same `332ee07b…` | same | 53 | Win9x Voodoo launchers for The Reckoning and Ground Zero (`+set game xatrix/rogue`). Same mechanism as Quake2Win9x |
| HexenII | `VOODOO/OPENGL32.DLL` | same `332ee07b…` | same | 53 | `Play Hexen II - Voodoo.bat`: `VOODOO\GLH2.EXE -width 640 -height 480 -bpp 16 -heapsize 32768`, exe-folder DLL |
| HexenII (parked, never loaded) | `Glroot-3dfx-minigl/opengl32.dll` (126,464 B) | `914847f5f901d552797df0a259bc0e5a` | 1.1.0.1, linked 1997-08-26 | 46, no fog | – |
| HalfLife1 | `3dfxgl.dll` and `gldrv/3dfxgl.dll` (137,728 B) | `d3d7c67f2004431488d03b801804c601` | **"3Dfx MiniGL 1.45"**, linked 1998-10-29 | 52 (adds `grLfbReadRegion`, drops `grLfbLock`) | `Play Half-Life - Voodoo.bat`: `HLV9X.REG` first, then `hl.exe -gl -gldrv 3dfxgl.dll -w 640 -h 480` |
| SiNGold | `3dfxgl.dll` (137,728 B) | `226edb2549982e019c8d8246990da448` | 1.1.0.1 "For Quake", linked 1998-10-21. Same strings as 1.45 (`FX_GLIDE_ALLOC_COLOR`, `QGL_GRAB_*`) | 52 | `Play SiN - Voodoo.bat` writes `base\fleetres.cfg` (`gl_driver 3dfxgl`, `gl_mode 3`, `gl_picmip 0`, `con_texmode 2`) plus `+set` on the command line |

What the engines ask for (from strings):
- Quake II `ref_gl.dll`, SiN `ref_gl.dll`, GLQuake and Half-Life `hw.dll` all probe `GL_SGIS_multitexture`, so they draw lightmapped surfaces in one pass on two TMUs. Half-Life also probes `GL_ARB_multitexture`.
- `GLH2.EXE` (Hexen II) has no multitexture probe. It is two-pass on every renderer and uses `3DFX_set_global_palette`.
- Quake II and SiN set gamma through `putenv("SSTV2_GAMMA=%f")`, which Glide reads when it opens the screen. Our cvg `glide2x` reads `SSTV2_GAMMA`, `SSTV2_RGAMMA/GGAMMA/BGAMMA`, so gamma is a Glide-layer feature on this path.
- Every MiniGL advertises only `GL_SGIS_multitexture`, `GL_EXT_paletted_texture`, `GL_EXT_shared_texture_palette`, `WGL_EXT_swap_control` and `3DFX_set_global_palette`. None of them has a LOD-bias or trilinear control.

**A release-era OpenGL renderer nobody has used yet:** `/mnt/retro-share/Files/Drivers/3DFX/Win9x/voodoo2-30202-fleet/3DFXVGL.DLL`.
- md5 `5ba4c7d7cdee3e0c7fd49187c4a0cc8c`, 1,298,432 B, version 1.0.0.508, linked 2000-01-17. The kit readme calls it "OpenGL Driver Version 1.0.0.0508 ICD".
- It imports `glide3x.dll` (58 functions), not glide2x.
- It advertises `GL_SGIS_multitexture`, `GL_ARB_multitexture`, the paletted-texture pair, `GL_EXT_compiled_vertex_array`, `GL_EXT_texture_env_combine`, `GL_EXT_point_parameters` and `GL_3DFX_gamma_control`. It also contains strings for CPU-specific paths ("Generic/MMX", "3DNow!", `__GL_FORCE_MMX`).
- It exports both the `Drv*` ICD entry points and the full `gl*`/`wgl*` set, so Quake II can load it directly with `gl_driver 3dfxvgl`.
- `VOODOO2.INF` copies it to the system folder (DefaultDestDir 11) but has no `OpenGLDrivers` registration.
- None of its imports is missing on Win98 SE.

## 2. The options

### (a) 3dfx MiniGL over our glide2x (what runs today)

- **Feasibility: proven on .243.** Fork `voodoo2` `38d0bfc` + `83ca6d9`, Quake II demo1 25.2 fps against 24.0 on stock 3.02.02 (`voodoo2/results/q2.csv`).
  - The MiniGL has no P6 instructions. A static scan found one `fcmovb`, which is data inside `.text`, not code.
  - None of its imports is missing on Win98 SE.
  - Our `glide2x` is built `-march=pentium` and passes `build-v2.sh audit()`.
  - The Glide that was proven on hardware (`.claude/worktrees/voodoo2-lane/voodoo-cleanroom/voodoo2/out/glide2x_v2.dll`, md5 `5d3297983df684a6486d046025ec0870`) carries a mingw `.tls` directory and still loads on Win98 through the MiniGL. That retires "mingw TLS breaks LoadLibrary on 9x" as a risk for the other options too.
- **CPU per frame:** the 41 ms Quake II frame (24.4 fps) is game, MiniGL and Glide together. **How it splits is unmeasured.**
- **Image quality:**
  - Single-pass dual-TMU multitexture (SGIS) and 8-bit paletted textures: yes.
  - Gamma: through Glide's `SSTV2_GAMMA`.
  - 16-bit dither and the output filter: Glide owns both. Our threshold is 0x180c18, not yet judged by eye.
  - LOD bias: Glide's `grTexLodBiasValue` (`glide2x/cvg/glide/src/gtex.c:646`) exists, but there is no `SSTV2_*` environment override for it in our cvg Glide. Adding one would give every MiniGL title a LOD-bias control.
  - Trilinear: no evidence the MiniGL does it. Not verified.
- **What's left to do:** everything lives in our Glide. Cut its CPU cost per draw call and state change (the box is CPU-bound), and add quality controls (LOD bias, refresh, dither) as environment or registry values. The MiniGL itself remains 3dfx's closed binary.

### (b) Our MesaFX ICD (fork master `7018a68`, 0.1.99) built for P5/Win98, over cvg glide3x

- **Imports:** the newest built ICD (`voodoo-cleanroom/out/opengl32_retail_v0.1.98-fxt1test.dll`) has none missing on Win98 SE. It uses `GetAncestor`, `IsDBCSLeadByteEx`, `SuspendThread`, `GetThreadContext` and TLS through `TlsAlloc` (`glapi/glthread.c:200`). I checked that the exports exist, not that they behave correctly on 9x.
- **Instructions:** the current build cannot run on a P54C.
  - It contains 1,017 CMOV/FCOMI and 37,769 SSE instructions.
  - `Makefile.mgw` at `7018a68` hard-codes `-march=$(CPU) -mfpmath=sse` with a comment that it requires pentium3 or newer.
  - `build-mesafx-retail.sh` pins `CPU=pentium3`.
  - A P5 build needs `-march=pentium -mfpmath=387`, msvcrt stdio, and `build-v2.sh`'s audit. `X86=1` asm would need `x86/gen_matypes.exe` run for the target, which is the same host-offset trap fxgasm had. Leave it off.
- **Glide 3 is not ready.** The P5 fixes (`volatile` MMIO GET/SET, bounded idle spin, MTRR guard, `p5math.c`, cross-built fxgasm) are in `glide2x/cvg` only. `glide3x/cvg/incsrc/fxhal.h:110-116` still has plain `#define GET(s) s`, the exact `grSstQueryBoards` hang Glide 2 had. `build-v2.sh g3()` says "not yet relinked/audited for P5". The September `out/glide3x_cvg.dll` has 2,840 SSE instructions.
- **CPU per frame: too high on a P166.**
  - Measured on .171 (Pentium 4 2.8 GHz, 0.1.60): Mesa T&L was about 15.2 M cycles per Quake II frame, 4,728 vertices at roughly 3,200 cycles each (`OPTIMIZATIONS-VOODOO2.md`).
  - At equal cycle counts that is 91 ms per frame on a 166 MHz part. At an optimistic 0.3x it is still about 27 ms, before Quake II's own game code.
  - The whole MiniGL frame is 41 ms. Estimate: 5-12 fps against 24. This is an estimate: P54C and P4 cycle costs do not transfer, and the P4 number includes the P4's memory latency.
- **Image quality is the best on paper:** ARB plus SGIS single-pass multitexture, `EXT_texture_lod_bias`, `WGL_3DFX_gamma_control`, paletted textures, and a full GL that can run titles the MiniGL cannot. On SGIS: it has been on by default since 0.1.75 (`fxdd.c:1974`). On 2026-09-25 three causes of the old single-pass slowdown were found in the ICD and fixed (`retro-3dfx/FINDINGS.md`). So the .171 "57.2 → 32.0 with SGIS" figure in `voodoo-cleanroom/README.md` §17.2 and §5.4 is stale.
- **What's left to do:** port the P5 fixes to Glide 3, build a P5 ICD, and then the per-vertex speed problem remains.
- **Verdict:** not as a MiniGL replacement in Quake-engine games on .243. One cheap experiment is still worth running for data: `FX_PROFILE` uses RDTSC, which the P54C has, so a single run would turn the estimate above into a measurement.

### (c) The vintage SGL ICD (`retro-3dfx`, `3dfx Driver Code/SWLIBS/OPENGL/GLIDE3X`), MSVC-built

- **Binary checked:** `retro-3dfx/optimized/deployed-133-v56k-20260811/3dfxogl.dll`, ICD 0.5.0, md5 `24b12e2905ec8685cfa7539c2831996d`, 708,608 B.
  - No P6 code. Two `movups` hits are data.
  - None of its imports is missing on Win98 SE. No TLS directory.
  - All 48 of its `glide3x` imports exist in our cvg `glide3x`.
  - Napalm features (CombineExt, `grSstWinOpenExt`) are fetched through `grGetProcAddress` with a fallback.
- **Multitexture:** it does advertise `GL_SGIS_multitexture` when the board has two TMUs (`SST/sst_export.c:780-790`, `SST_MTEX.C`, 1,708 lines). It has no ARB multitexture; the 0.1.4 single-pass ARB experiment drew at half brightness.
- **CPU per frame:** unknown. It is SGI's sample-implementation pipeline, so heavyweight. The .143 profiling (T&L 0.1% of the frame) was on a fast CPU and does not transfer.
- **Image quality:** paletted textures and SGIS. LOD bias and gamma unknown.
- **What's left to do:**
  - Same Glide 3 P5 port as (b).
  - Wine + VC6 toolchain rebuild.
  - The 0.5.0 source is lost; 0.4.0 is recoverable with `git show 850620f^:<path>`.
  - It has never run on a Voodoo 2 or on Win98.
- **Verdict:** more work than (b) and no advantage over the MiniGL. Not recommended.

### (d) Also found: 1996 3Dfx OpenGL source over Glide 2

`retro-3dfx/3dfx Driver Code/SWLIBS/3DFXGL/LIBGL` (46 files; the `.C` files alone total about 24k lines). It calls the Glide 2 API (`grDrawTriangle(&V->Glide)`) and reports renderer "3Dfx Interactive Voodoo(tm)". It has no extensions, no multitexture and no paletted textures (`GLGET.C:63-85`). It is not the 1997-98 MiniGL. It is only a starting point if we decide to write our own thin MiniGL, option (e) below.

## 3. How to measure it on .243 (for the .243 owner stage)

1. **Baseline matrix**, one batch per clean `safe-reboot.py` boot. Quake II demo1/demo2 at 640x480x16 and 800x600x16, `s_khz 22`, `gl_swapinterval 0`, using `scripts/benchmarks/glquake_win9x_bench.py --game quake2 --gl-driver <name>`. The runs:
   - `3dfxgl` (the 1997-12-19 MiniGL).
   - HL's MiniGL 1.45, staged under an 8.3 name such as `MGL145.DLL` with `--gl-driver mgl145`.
   - `3dfxvgl`, game-local copy from the kit, over the stock `glide3x` (`d3adeab7…`).
   
   All of these first over the stock `glide2x` (`33688d39…`), then over ours, game-local. GLQuake demo1-3 the same way through `VOODOO\` (MiniGL Q2 build against 1.45). Record every DLL's md5 per row. Keep LAUNCH lines under 127 characters.
2. **Where the frame goes.** Add a sampler to our `glide2x`: a thread started at `grGlideInit` that suspends the render thread about 1,000 times a second, reads its instruction pointer, and buckets it by module (quake2, ref_gl, gamex86, MiniGL, glide2x, dsound/kernel). This is the method that found the V5 single-pass bugs. Also compare Quake II `timerefresh` against `timedemo`, and run with `gl_ext_multitexture 0/1`, to separate game cost from renderer cost. **Decision gate:** if the MiniGL plus Glide take less than about 25% of the frame, writing our own MiniGL (e) cannot pay off, and the work stays in Glide.
3. **Optional (b) data point.** Build a P5 ICD and port the P5 fixes into Glide 3 (also needed for `3dfxvgl` over our Glide). Run Quake II once with `gl_driver retrogl` and `FX_PROFILE=1` at 320x240 and 640x480, to get the real Mesa cycles per vertex on the P54C.
4. **Image quality.** The `screenshot` command reads the frame buffer through `grLfbReadRegion`/`grLfbLock`, which is before the video filter. Use it for same-frame A/B (paletted vs not, LOD bias, dither). The video filter threshold and gamma still need eyes, or an analog capture we do not have.

## 4. What I could not verify

- How the 41 ms Quake II frame on .243 splits between game, MiniGL and Glide. Nobody has measured it.
- Whether `3DFXVGL.DLL` is actually in `C:\WINDOWS\SYSTEM` on .243, and whether it renders on a Voodoo 2 under Win98 at all.
- Whether any MiniGL does trilinear filtering or LOD bias. The strings show no controls.
- The P5 cost per vertex of either ICD. The (b) figure is an extrapolation from the P4.
- Win98 behaviour of the ICDs' imports. I only checked that the exports exist; Win9x has stubbed entry points.
- The static CMOV/SSE scans are disassembly greps; the hits I classed as data inside code were judged by context.

## 5. Stale docs for the doc stage

- `voodoo-cleanroom/README.md` §17.2: still says `.171`, and still blames the SGIS penalty on `glide3x`, which the 0.1.75 ICD fixes superseded.
- `voodoo-cleanroom/README.md` §5.4: the `SGIS_multitexture` row says "off, opt-in", but it has been on by default since 0.1.75 (`fxdd.c:1974`). §5.4 is outside the Voodoo 2 sections, so whoever owns it should make that edit.
- `voodoo2/README.md`: should say that Glide 3 cvg does not have the P5 fixes yet (`glide3x/cvg/incsrc/fxhal.h:110`).
