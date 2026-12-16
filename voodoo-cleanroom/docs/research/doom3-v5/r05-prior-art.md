# r05 - Prior art: DOOM 3 (and other "too new" games) on Voodoo 4/5, and everything public about ReinventFX

Researched 2026-12-15 by research agent r05 (key `r05-prior-art`). Research only: no repository other than
this file was changed and nothing was run on the fleet. Public binaries were downloaded into the session
scratch area and examined statically (strings, `objdump`, symbol tables); none was executed.

**Evidence tags.** **FACT** = read in a primary source (source code, a disassembly, a dated post, a
measurement file). **INFERENCE** = my reasoning from facts. Confidence: **H** high, **M** medium, **L** low.
Forum quotes were read through a fetch tool and are verbatim as returned (the tool sometimes shortens them).

**Not reachable on 2026-12-15:** vogons.org (TCP connection refused all day), anandtech.com articles (the site
now redirects to its forums), web.archive.org (refused by the fetch tool; not worked around), Guru3D,
Beyond3D, HardForum and doomwiki.org (HTTP 403). Anything that rests only on a search-engine snippet of
those pages is marked **L**.

Local paths used below:
- `D3GPL/` = `github.com/id-Software/DOOM-3` @ `a9c49da` (`neo/...`)
- `DOOM3.exe` = the staged retail 1.3 binary `/mnt/retro-share/Files/Games-Library/Doom3/DOOM3.exe`
  (5,832,704 B, md5 `7cd77c22b38c223ef1047083e374875a`, `version.inf` ExtVersion=1.3)
- `ours/` = our MesaFX 6.2.2 fork `/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl`
  (HEAD `a82c7e1`, ICD 0.1.92)
- `ev/` = `/home/voidsstr/development/retro-agent/.claude/worktrees/v5-hw1214/voodoo-cleanroom/vcr-kmd/evidence/perf_1215`
- `PDF` = `/home/voidsstr/Desktop/3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3.pdf`
  (HotHardware, 2026-11-25, 11 pages)

---

## 1. Summary - what in the prior art changes the plan

1. **Retail `DOOM3.exe` 1.3 draws each shadow volume in ONE pass with two-sided stencil whenever the ICD
   offers `GL_EXT_stencil_two_side` (or `GL_ATI_separate_stencil`). The GPL source does not**: id removed
   that path together with depth-fail ("Carmack's reverse") before the 2011 release, so reading the GPL code
   gives the wrong answer. FACT H (disassembly, section 2.4; sibling report r06 reached the same result
   independently). On our stack the frame trace r14 counted 40,026 of 128,259 triangles in shadow volumes,
   every one drawn twice (r14 lines 13-17). **Emulating the extension on the VSA-100 has working prior
   art**: MesaFX 6.3.0.1 (Daniel Borca, from the 2005-02-15 prerelease) and MesaFX 7.4.4 (2026) switch the
   Glide stencil op per triangle by its facing (sections 5.3, 7). This is the cheapest large CPU saving the
   prior art points to.
2. **Every earlier run of DOOM 3 on a VSA-100 got past the start check by advertising
   `GL_ARB_texture_cube_map` + `GL_ARB_texture_env_dot3` and then not drawing them** - Borca's `mesafx_d3`
   (2004) and Dolicanin's decompiled 3dfx ICD with `FX_GL_FAKE_EXTENSIONS=1` (2026). The game then still
   sends its DOT3 pass, which costs a full transform and fill and produces wrong lighting. Our 2-byte exe
   patch lets the game skip that pass itself (flat but correct lighting, one pass fewer per interaction).
   FACT H for the mechanisms (binary analysis 3.2, source 5.2); the comparison is INFERENCE H.
3. **Published DOOM 3 speeds on VSA-100 are in our band.** 2004, V5 5500 + "Athlon 2400" + `mesafx_d3`:
   `timedemo 1` **18 fps (2 chips) / 11 fps (1 chip)** at 800x600 Medium **with shadows off**. 2005,
   x86-secret, V5 6000 + Athlon XP 2800+: "about 5-10 fps" at 640x480 minimum. Borca (2004): "pretty TCL
   limited on 6k". Ours: 12.7 / 12.4 / 10.7 fps (640/800/1024) at Low **with shadows on**. Nobody published a
   VSA-100 DOOM 3 figure above ~20 fps without turning shadows off. FACT M (forum posts) / H (ours).
4. **HSR on VSA-100 has a history of not being what it says.** 3dfx's own "Hidden Surface Removal"
   (`FX_GL_HSR`, beta driver 1.04.01, December 2000) is, in the 2026 decompilation of 3dfx's ICD, a branch
   triggered by the number of pending buffer swaps that **does not draw** the locked triangle batch (FACT M
   for the decompiled code; that it dropped geometry is INFERENCE M) - which fits its reported artifacts and
   its large gains under FSAA. MesaFX 7.4.4's 2026 HSR experiment was not conservative and was removed after
   three months. Our pixel-exact culler is correct and loses 4-20 % (ev/reinventfx). ReinventFX's +27 % was
   shown on a fill-bound 2-chip 5500 with an unstated CPU, without image-correctness evidence.
5. **"Forceable FXT1" is old prior art**: 3dfx's own V5 INF (2000) has "Legacy Texture Compression"
   (`FX_GL_COMPRESS_LEGACY_TEXTURES`, on by default), KoolSmoky's Glide (2002) compressed legacy textures to
   FXT1 on the fly, and MesaFX 6.1.0.5 (June 2004) mapped S3TC to FXT1 by default. Our measured forced-FXT1
   gains (+9 % to +35 %, ev/forcefxt1) are consistent with that history. FACT H.
6. **DOT3 on hardware without a dot-product combiner has real prior art outside 3dfx**: the PS2 GS
   (Breugelmans 2002; Mikkelsen/IO Interactive 2004: signed per-channel products through palettes and
   blending, R+G+B summed by a framebuffer post-filter, 2 passes unnormalised or 4 normalised), and
   "palettized normal map" lighting. The VSA-100 has some of the pieces (8-bit palettized textures with a
   palette per TMU, signed combine operand modes, subtractive blending) - see section 9. FACT H for the prior
   art; feasibility on VSA-100 is INFERENCE M, quality INFERENCE L.
7. **The DX7-class quality bar is NV10 (GeForce2 / GeForce4 MX)**: bump-mapped diffuse plus a low-exponent
   specular, five passes per light, via register combiners and a normalization cube map (Carmack .plan
   2003-01-29: "NV10 (full featured, five rendering passes, no vertex programs)"; "ARB (minimum extensions,
   no specular highlights, no vertex programs)"). FACT H.
8. **ReinventFX: one public source.** HotHardware's 2026-11-25 interview is the only thing found: no code,
   binaries, repository, video or forum thread. Its own chart names its OpenGL stack - **"MesaFX 6.3.0.1 ·
   glide3x HSR 0.16e, level C"** - i.e. Daniel Borca's 2004-05 ICD over a modified Glide; its 3DMark2001 SE
   screenshot reads **Pixel Shader N/A, DOT3 Bump Mapping N/A**. FACT H (what is public); that nothing else
   exists is M (Facebook/Discord posts are not indexed; the interviewer mentions "posts regarding HSR and
   Pixel Shaders").
9. **A more transparent 2026 project exists**: Nejc Dolicanin (VOGONS "Dolenc") - the "3dfx Wide driver"
   for Windows 98, MesaFX 7.4.4, and a decompilation of 3dfx's own OpenGL ICD 1.0.0.0761 that runs DOOM 3 with
   `FX_GL_FAKE_EXTENSIONS=1`. Its public code shows what 3dfx's ICD did (SSE/3DNow! generated-code fast
   path, guard band, z-cull, HSR) and a 2026-11-15 fix that gives **untextured drawing two pixels per
   clock** - relevant to DOOM 3's depth pre-fill and shadow passes. FACT H.

---

## 2. DOOM 3 ground truth that any VSA-100 port must meet

### 2.1 The minimum extension set (1.0 through 1.3.1)

- **FACT H.** `R_CheckPortableExtensions` reads `GL_ARB_multitexture`, `GL_ARB_texture_env_combine`,
  `GL_ARB_texture_cube_map` and `GL_ARB_texture_env_dot3` (`D3GPL/renderer/RenderSystem_init.cpp:337-362`) and
  calls `common->Error(#str_06780)` unless all four are present (`:526-530`). dhewm3 (2026-11-09, `505c5c8`)
  keeps the identical check (`dhewm3 RenderSystem_init.cpp:549-552`).
- **FACT H.** DOOM 3 1.0 already had it: Borca's August 2004 log on MesaFX showed
  `X..GL_ARB_texture_cube_map not found`, and a user's log ended in `ERROR: The current video card / driver
  combination does not support the necessary features` (3dfxzone MesaFX thread, page 38, posts #557, #560).
- **FACT H.** On our stack the stock 1.3 exe stops with the same error; `DOOM3_V5.exe` changes 2 bytes at file
  offset 0xaac51 (`38 1d` -> `eb 35`) so the cube-map compare jumps to the "all present" label
  (`ev/doom3/README.md:35-46`).

### 2.2 What the ARB back end does with and without DOT3

- **FACT H.** `RB_ARB_DrawInteraction` draws the light falloff into destination alpha, then - **only if**
  `glConfig.envDot3Available && glConfig.cubeMapAvailable` - a bump pass (unit 0 = bump map, unit 1 =
  normalization cube map addressed by the per-vertex tangent-space light vector, `GL_COMBINE_ARB` with
  `GL_DOT3_RGBA_ARB` into alpha), then diffuse x light projection blended by destination alpha
  (`D3GPL/renderer/draw_arb.cpp:80-262`, the test at `:153-154`, comment "we can't do bump mapping with
  standard calls, so skip it"). The ARB path has no specular stage at all.
- **FACT H (our measurement, r14).** Without the extensions: 812 surface-light pairs x 2 passes = 1,624
  draws, 65,408 triangles per frame (`docs/research/doom3-v5/r14-doom3-frame-gltrace.md:13`).
- **INFERENCE H.** With the extensions *advertised but not implemented* (the 2004 and 2026 prior art), each
  interaction gets a third pass (bump map plus an ignored cube-map unit with DOT3 replaced by MODULATE, see
  3.2 and 5.2), i.e. ~50 % more interaction triangles to transform and the destination alpha filled with a
  product the game did not ask for - the "wrong lighting" reports of 2004.

### 2.3 The other back ends and the NV10 reference

- **FACT H.** Back-end choice: `D3GPL/renderer/RenderSystem.cpp:545-580` (falls back to ARB, which the code
  calls "experimental"). NV10 needs `GL_NV_register_combiners` (`draw_nv10.cpp:639-647`); NV20 needs register
  combiners + `GL_ARB_vertex_program` + 4 texture units (`draw_nv20.cpp:849`); both are out of reach of the
  VSA-100, whose combine functions have no dot product (`retro3dfx-glide/glide3x/h5/glide3/src/glide.h:85-99`,
  Napalm `GR_CMBX_*`/`GR_FUNC_MODE_*` operands `g3ext.h:124-148`).
- **FACT H. NV10 passes per light** (`draw_nv10.cpp`): falloff -> alpha (`:212-239`); bump dot
  normalization-cube -> alpha (`:246-282`); for specular, bump dot half-angle cube, then
  `(x - 0.5) * 2` and a squared, re-biased term "to steepen the specular curve" (`:324-392`); diffuse/specular
  colour x light projection (`:415-512`). Diffuse + specular = five passes, all at 8-bit combiner precision.
- **FACT H.** Carmack's .plan of 2003-01-29: "ARB (minimum extensions, no specular highlights, no vertex
  programs)" ... "NV10 (full featured, five rendering passes, no vertex programs), NV20 (full featured, two or
  three rendering passes)" (`john-carmack-plan-archive/by_day/johnc_plan_20030129.txt`). 2002-02-11: "GF4-MX will
  still run Doom properly, but it will be using the NV10 codepath with only two texture units and no vertex
  shaders." 2003-01-29 also: with cube-map normalisation "we get on older generations of cards" a "pixelish
  blob" specular.
- **FACT H.** The NV10 technique is Kilgard's (NVIDIA, GDC 2000, "A Practical and Robust Bump-mapping Technique
  for Today's GPUs": DOT3 with a normalization cube map); the same deck lists the older techniques' faults
  ("prone to aliasing artifacts", "too expensive: many passes").
- **FACT L-M (NV10-class speed, period anecdotes).** HardOCP (July 2004, quoted on Slashdot) played on "a 1.5GHz
  Pentium 4 with a GeForce 4 MX440 ... surprisingly good gaming experience"; a Guru3D poster reported 22.2 fps
  average at 640x480 Low on a GeForce4 MX (snippet only); an AnandTech poster, GeForce4 Ti 4200 + Athlon XP
  1800+, 31.4 fps at 640x480 Low (snippet only). **INFERENCE M:** a hardware-T&L NV10 card ran DOOM 3 at
  roughly 1.5-1.8x our current speed *with* bump mapping and specular - the gap is the software T&L, not the
  fill rate.
- **FACT H (engine behaviour on "old cards").** `GetCardCaps` marks ARB/NV10/NV20/R200 as `oldCard`
  (`D3GPL/renderer/RenderSystem_init.cpp:2320-2323`); the defaults then turn off `g_decals`,
  `g_projectileLights`, `g_doubleVision`, `g_muzzleFlash`, and NV10/NV20 get `image_useNormalCompression 1`
  (`D3GPL/framework/Common.cpp:1517-1533`); Medium spec needs 128 MB video RAM and 384 MB system RAM
  (`Common.cpp:2743-2757`), so `.124` (255 MB) is Low.

### 2.4 The retail 1.3 shadow code is not the GPL shadow code

- **FACT H (GPL).** `r_useTwoSidedStencil` exists (default 1, "do stencil shadows in one pass with different ops
  on each side", `RenderSystem_init.cpp:69`) but is only read by the gfxInfo printout (`:1853-1860`); no GPL
  code calls `qglActiveStencilFaceEXT` or `qglStencilOpSeparateATI`. `RB_T_Shadow` always draws a volume twice
  with the culling flipped, and replaces depth-fail by a "patent-free work around" that preloads the stencil
  (`D3GPL/renderer/draw_common.cpp:1146-1165`).
- **FACT H (retail, disassembled here with `i686-w64-mingw32-objdump`).** In `DOOM3.exe` 1.3:
  - `0x4aa7e8`: `glConfig.twoSidedStencilAvailable` stored at `0x138b41e`, then
    `GetProcAddress("glActiveStencilFaceEXT")` stored at `0x138b358` (`0x4aa7ef-0x4aa7fc`);
    `glStencilOpSeparateATI` stored at `0x138b354` (`0x4aa859-0x4aa86b`).
  - `0x4bd485-0x4bd5a7` (`RB_T_Shadow`): `if (r_useTwoSidedStencil)` and two-sided available:
    `ActiveStencilFaceEXT(GL_BACK 0x405)`, `glStencilOp`, `ActiveStencilFaceEXT(GL_FRONT 0x404)`, `glStencilOp`,
    `glEnable(0x8910 = GL_STENCIL_TEST_TWO_SIDE_EXT)`, `GL_Cull(CT_TWO_SIDED)`, **one**
    `RB_DrawShadowElementsWithCounters`, `GL_Cull(CT_FRONT_SIDED)`, `glDisable(0x8910)`. Two operand orders
    appear: `(KEEP, KEEP, incr/decr)` (depth-pass) and `(KEEP, incr/decr, KEEP)` (depth-fail), selected by a
    flag (the "external" test).
  - `0x4bd5a8-0x4bd6be`: else, if `GL_ATI_separate_stencil`: `glStencilOpSeparateATI(GL_FRONT/GL_BACK, ...)`
    and one draw with culling off.
  - `0x4bd6bf-...`: else two draws (cull front, then back) - what our ICD gets today.
- **FACT M (corroboration).** Fabien Sanglard's DOOM 3 code notes quote a GLIntercept trace of "the original
  code": `glActiveStencilFaceEXT(GL_BACK) ... glEnable(GL_STENCIL_TEST_TWO_SIDE_EXT) glDisable(GL_CULL_FACE)` and
  one `glDrawElements` per volume, plus the Carmack's-reverse variant (`fabiensanglard.net/doom3/doom3_notes.txt`,
  lines ~546-577).
- **FACT H (dhewm3).** dhewm3 re-added depth-fail after the patent expired ("expired on 2019-10-13") and does one
  pass with `glStencilOpSeparate` (GL 2.0) or `glStencilOpSeparateATI` - not `GL_EXT_stencil_two_side`
  (`dhewm3 neo/renderer/draw_common.cpp:1385-1440`, `RenderSystem_init.cpp:488-503`).
- **INFERENCE H.** Exposing `GL_EXT_stencil_two_side` in our ICD turns 526 shadow draws / 40,026 triangles per
  frame (r14) into about 263 draws / 20,013 triangles of transform + clip + setup, with the same stencil fill.
  Stock DOOM 3 needs no patch for this; `r_useTwoSidedStencil 0/1` is a same-build A/B.

---

## 3. 2004-2005: DOOM 3 on Voodoo through MesaFX (Daniel Borca) - the main prior art

### 3.1 Timeline (3dfxzone.it forum; posts are dated on the site)

| date | who | what (verbatim fragments) | source |
|---|---|---|---|
| 2004-08-11 | dborca | "i know doom3 retail doesn't work" - "stuck somewhere in ChoosePixelFormat" | MesaFX thread p.37 #552 |
| 2004-08-13 | dborca | "I fixed the Doom3 startup error. It used to fail because Doom3 requested STEREO visual!"; then `X..GL_ARB_texture_cube_map not found` | p.38 #557 |
| 2004-08-19 | dborca | "doom3 really needs GL_ARB_texture_cube_map and GL_ARB_texture_env_dot3." "trying to emulate them in SW yields < 1FPS." | p.38 #563 |
| 2004-08-19 | ps47 | "how about null rendering for the cube maps and dot3?" | p.38 #565 |
| 2004-08-21 | dborca | "6.1.0.9 is out"; "there are two variations that can run doom3"; "looks like sh!t, but it looks"; only setting `MESA_CODEGEN=y`; "mesafx_d3 is pretty much a 'branch' and is not part of the mesa evloution" | p.38 #569 |
| 2004-08-22 | users | "there may not be bumpmapping, but it lookes quite good and runs quite fast" (sirkoz); "very noticeable\annoying graphical errors ... (textures & lighting)", flashlight beams not lighting the expected surfaces, "extremely whitish" skin, average "in the mid to high teens" on a V5 5500 (Voodoo5) | p.39 #576, #579 |
| 2004-08-23 | dborca | update fixes a crash in "Mars City Underground"; "the doom3 rendering pipeline ... needs massive fillrate, it also needs very fast TCL"; "pretty TCL limited on 6k (and probably 5k5)"; "i played with 2xFSAA enabled without a significant loss in speed" | p.39 #580 |
| 2004-08-23 | Amigamerlin | "800x600x32 Bit no AA on voodoo5 5500 Med detail with shadows disabled" - "good playability" | p.39 #581 |
| 2004-08-25 | r21vo | "putting a null rendering on cubemapping (as v5 it doesn't support) greatly increases performance." | p.40 #591 |
| 2004-08-31 | dborca | mesafx_d3 update: "you can play doom3 with r_useScissor enabled, which might gain you a few FPSs." | p.41 #600 |
| 2004-09-06 | dborca | "the regular mesafx does not run doom3"; the d3 DLL is "derived" work; "hacks ... possible only because doom3 uses a very special rendering technique" | p.41 #609 |
| 2004-09-13 | dborca | "the bright side is that d3 version got rid of the shadowing bugs." | p.41 #613 |
| 2004-09-09/17 | Voodoo5 | V5 5500, "Athlon 2400", ECS K7S5A Pro, 512 MB, "MesaFX Doom3 version", 800x600 medium, shadows off; time demo 1: "Both chips = 18fps", "single chip = 11fps" | topic 1332 |
| 2004-09-30 / 10-01 | Amigamerlin | V5 6000 (3700 rev A, BIOS 1.16), "Amigamerlin 3.1 + MesaFX 6.2.0.1", 800x600x32, 2xFSAA, medium; Fraps counter (28-30 visible in his shots); "Using NV20 Path in the.cfg files the framerate in certain zone are near the double"; one zone 22 fps internal vs 12 fps Fraps (cosworth6k: a Fraps problem) | topic 1320 |
| 2004-10-04 | dborca | no Voodoo 2 support "because doom3 was designed with stencil in mind." | MesaFX p.42 #623 |
| 2004-10-21 | dborca | "i used to play Doom3 on Athlon XP 1800+, Voodoo5 6000 2xFSAA." | p.45 #670 |
| 2005-05-23 | x86-secret | V5 6000, Athlon XP 2800+ (Barton), Amigamerlin 3.1 R6 + MesaFX 6.2.0.2: DOOM 3 "isn't really playable", ~5-10 fps at 640x480 all minimum, ~0.5 fps at maximum quality | x86-secret retro-test p.5, p.7 |
| ~2008 | Gold Leader | "I was used to using MesaFX 6.2.02 when Iw as trying out DOOM3 with my Voodoo5 6000" (posted 2022) | VoodooAlert |
| ? | VOGONS | "Back then we ran some benchmarks on a Voodoo 5 6000 in Doom 3...10fps max in 640x480 coupled with an Athlon XP 1800+"; a YouTube clip on V5 AGP "Ugly but with playable framerate" | VOGONS p=1076410 (snippet only, **L**) |

Notes. The "NV20 path" claim cannot be right as stated: NV20 needs register combiners and vertex programs
(2.3), so `r_renderer nv20` falls back to the best allowed path (`RenderSystem.cpp:565-580`); the speed
difference was a Fraps-versus-internal-counter disagreement (FACT H for the code, INFERENCE H for the
explanation).

### 3.2 What `mesafx_d3` changed - static analysis of the public binaries

Downloads (all from `vogonsdrivers.com/wrappers/files/OpenGL/Glide/MesaFx/`): `MesaFX-6.1.0.9-opengl32_d3.zip`
(`opengl32.dll` 2004-08-22 20:49 + `d3.bat`), `MesaFX-v06109d-opengl32_d3.zip`, `MesaFX-v06201-opengl32_d3.zip`
(`opengl32.dll` 2004-09-26), the regular `MesaFX-v06201.zip` (`opengl32.dll` 2004-09-15), and the four
`MesaX-6.3.0.1-prerelease_*` builds (2004-12-09, 2005-02-15, 2005-03-01_k2, 2005-05-14). The DLLs carry COFF
symbol tables, so functions can be compared by name.

- **FACT H.** `d3.bat` is two lines: `set MESA_CODEGEN=y` and `Doom3.exe +seta com_allowconsole 1`.
- **FACT H.** `fxDDInitExtensions` of every d3 build begins with `_mesa_enable_extension("GL_ARB_texture_cube_map")`
  and `("GL_ARB_texture_env_dot3")` (6.2.0.1 d3: `0x61fc5880`, `0x61fc588d`), and **omits**
  `GL_ARB_vertex_buffer_object` and the vertex-program extensions that the regular 6.2.0.1 enables.
- **FACT H.** The symbol sets of regular and d3 6.2.0.1 are identical except two depth-span helpers; of the
  functions whose size differs, `_fxCheckIsInHardware` shrinks from 400 to 48 bytes: in the d3 build it calls
  `fx_check_IsInHardware` and stores the result, and no longer switches rendering to the software rasteriser.
- **FACT H.** No fx-driver function in either build references `GL_DOT3_RGB(A)` (0x86AE/0x86AF); only Mesa core
  (`_update_texture_state`, swrast `texture_combine`) does.
- **FACT H (same driver lineage, our fork).** A unit whose enabled target is not 1D/2D makes
  `fx_check_IsInHardware` return `FX_FALLBACK_TEXTURE_MAP` (`ours/src/mesa/drivers/glide/fxdd.c:2128-2134`), and
  `fxSetupTexture_NoLock` programs only units with a 1D/2D target (`ours/.../fxsetup.c:1850-1877`).
- **INFERENCE M.** So `mesafx_d3` = "advertise, never fall back": the cube-mapped unit is simply not programmed
  (r21vo's "null rendering on cubemapping"), the DOT3 environment becomes whatever the Napalm combine setup
  makes of an unknown mode, and the bump pass is still transformed and filled. The "two variations" Borca
  mentioned were probably software emulation (<1 fps) and this hack.

### 3.3 Reported DOOM 3 numbers on VSA-100 (all prior art found)

| when | card / chips | CPU | stack | settings | result | metric | conf. |
|---|---|---|---|---|---|---|---|
| 2004-09 | V5 5500, 2 chips | "Athlon 2400" (board K7S5A Pro) | mesafx_d3 | 800x600, Medium, **shadows off** | **18 fps** | `timedemo 1` | M |
| 2004-09 | V5 5500, 1 chip | same | same | same | **11 fps** | `timedemo 1` | M |
| 2004-08 | V5 5500 | ? | mesafx_d3 6.1.0.9 | ? | "mid to high teens" | estimate | L |
| 2004-09/10 | V5 6000, 4 chips | ? | AM 3.1 + MesaFX 6.2.0.1 (d3) | 800x600x32, 2xFSAA, Medium | 28-30 in screenshots; one zone 22 (internal) / 12 (Fraps) | instantaneous | L |
| 2004-10 | V5 6000 | Athlon XP 1800+ | mesafx_d3 | 2xFSAA | "used to play" | - | L |
| 2005-05 | V5 6000 | Athlon XP 2800+ | AM 3.1 R6 + MesaFX 6.2.0.2 | 640x480, minimum | ~5-10 fps; ~0.5 fps at maximum | estimate | M |
| ? | V5 6000 | Athlon XP 1800+ | ? | 640x480 | "10fps max" | recollection | L |
| **2026-12-15 (ours)** | **V5 6000, 4 chips, no AA** | **Athlon XP 2400+** | **our ICD 0.1.91 + h5 Glide + vcr-kmd** | **Low, shadows on, no bump pass** | **12.7 / 12.4 / 10.7 fps** (640/800/1024) | `timedemo demo1 usecache` | H |

**INFERENCE M.** The 2004 V5 5500 row is the only like-for-like timedemo, on what is probably the same CPU
model (the K7S5A Pro takes Athlon XP up to 2400+/2600+). It ran with shadows off, Medium textures and one
extra (useless) pass per interaction; ours runs shadows on at Low without that pass. The 1-chip vs 2-chip
ratio (11 vs 18) shows that a 2-chip card was partly fill-bound at 800x600 even then; with 4 chips we are
CPU-bound (ev/doom3/README.md:47-49). Running ours once at 800x600 with `r_shadows 0` (and
`com_machineSpec 1` if memory allows) gives a direct check of our software T&L against 2004 MesaFX.

### 3.4 Lessons from 2004

- Emulating cube maps and DOT3 in software was rejected by Borca at "< 1FPS" (FACT H). A per-pixel software
  fallback is not a route on this CPU.
- Borca's diagnosis matches our profile: transform/clip ("TCL") is the limit on the 6000, and 2xFSAA was
  nearly free (FACT M; ours: ev/doom3/README.md:54-71).
- Borca's only tuning knob was `MESA_CODEGEN=y` (x86 code generation of the immediate-mode vertex path,
  `ours/src/mesa/tnl/t_context.c:85-91`; our team measured it as worth nothing in Quake II on a Voodoo 2).
  DOOM 3 spends ~3 % in the immediate-mode loopback here (ev/doom3/README.md:58), so the expected effect is
  small but it is a 1-line A/B.

---

## 4. Voodoo 2 and other low-end DOOM 3 runs (2004-2018)

- **FACT M.** "Doom3_Voodoo2_Patch_V1_0" by 3dfxzone user "Doom" (thread opened 2004-11-05): Athlon XP at
  2070 MHz, Voodoo 2 SLI, Windows 98SE, FastVoodoo2 4.5 beta2 MM, **WickedGL 3.02**; the patch lists "50%
  texture size", "32x32 minimal size", "AntidetectMode ON", "SupportW98 ON"; 800x600 Low (topic 1462).
  The 3dfxzone download page: "updates some Doom 3 components", "requires WickedGL and a speed cpu", Windows
  95/98/ME, 3.73 MB. A 2005 follow-up lists "MesaFX 6201, OglX 0.2" and posts 800x600 screenshots showing
  15 and 31 fps (topic 1636; the two images were viewed for this report). Reception: "There is no definition
  to anything there" (ArchAngelCD).
- **FACT M.** AnandTech forum, 2004-11-15: "No lighting support and 256x256 texture limit." (MercenaryForHire).
- **FACT L.** LGR ran DOOM 3 on Windows 98 with a 12 MB Voodoo 2 and a "Potato Patch" (PC Gamer article; date
  and method not retrieved).
- **INFERENCE M.** The Voodoo 2 route is the content-side extreme (smaller textures, cut shading, no
  stencil); ReinventFX's D3-4-V5 (section 8.4) is a hand-made version of the same idea for VSA-100.

---

## 5. 2026 open prior art: Nejc Dolicanin ("Dolenc" on VOGONS)

### 5.1 "3dfx Wide driver" (Windows 98, Voodoo 4/5)

- **FACT H.** Repository `github.com/NejcDolicanin/3dfx_Wide_driver_98` (created 2025-08-09, pushed 2026-12-07).
  README: "The driver can run Doom 3, set OpenGL to v1.5 and set an environment variable `set
  FX_GL_FAKE_EXTENSIONS=1` for the game to run", with a 1920x800 screenshot (`glide_20261124_003153`, viewed:
  flat lighting, shadows present, no bump detail; no fps shown).
- **FACT H.** v1.6 release (2026-11-26): "OpenGL Driver Version: 3dfx OpenGL RE-ICD (v1.0.0.0762)", Glide
  3.10.00.40409 "(Glide sourceForge project)", Glide2 as a glide2->glide3 wrapper; earlier releases shipped
  MesaFX 6.4.2 (v1.2) and MesaFX 7.4.4 (v1.3). The shipped `driver9x/3dfxogl.dll` contains the strings
  `FX_GL_FAKE_EXTENSIONS`, `GL_ARB_texture_env_combine GL_ARB_texture_cube_map GL_ARB_texture_env_dot3`,
  `FX_GL_HSR`, `FX_GL_ZCULL_ENABLE/FAR/NEAR`, `FX_GL_GUARDBAND_ENABLED`, `FX_GL_COMPRESS_LEGACY_TEXTURES`,
  `FX_GL_RGBA_S3TC_DXT1`, `FX_GL_TRILINEAR_ENABLED`, `FX_GL_VERSION` (`strings`, this report).
- **FACT H.** Its README states the 2-TMU trade-off plainly: "You either have Multitexturing OR single-pass
  Trilinear."

### 5.2 Decompiled 3dfx OpenGL ICD 1.0.0.0761 (`github.com/NejcDolicanin/3dfx_opengl_icd`, HEAD `fd9e315`)

"A decompilation of the 3dfx OpenGL ICD `3dfxOGL.dll` (1.0.0.0761, Voodoo 4/5) into maintainable C that
rebuilds with Visual C++ 6.0" (README). Created 2026-11-02. What it shows:

- **Fake extensions for DOOM 3** (FACT H). Commit `3a3f73c` (2026-11-24): "Advertise (falsely)
  GL_ARB_texture_env_combine, GL_ARB_texture_cube_map and GL_ARB_texture_env_dot3, with env var
  FX_GL_FAKE_EXTENSIONS=1. To get Doom3 to work." (`src/sst/sst_settings.c:280-284`). The policy in
  `src/gl/gl_newer.c:1-17`: cube maps are "accepted ... but not drawn"; `GL_DOT3_RGB(A)` combine is "taken as
  GL_REPLACE / GL_MODULATE so the call succeeds" (`:207-240`, DOT3 -> `GL_MODULATE` at `:236-239`). Same
  outcome as 2004's `mesafx_d3`.
- **3dfx's own HSR, as decompiled** (FACT M - a decompilation can be wrong; the README says the rebuild
  reproduces the original). `FX_GL_HSR` '1'..'4' map to `hsrLevel` 4..1 and set
  `grSetNumPendingBuffers(FX_GL_MIN_VERTEX_STRIDE, default 5)` (`src/sst/sst_settings.c:356-395`). In
  `__glsstim_DrawElements` (`src/sst/sst_varray.c:337-512`) HSR is considered only in fullscreen, when the
  previous frame had more than 5,000 indices; `level = grGetInteger(GR_PENDING_BUFFERSWAPS)`; when
  `level > hsrLevel` and the batch is a locked `GL_UNSIGNED_INT` triangle list, the loop copies only the
  triangles whose three window-z values are each below the previous triangle's into a scratch block of the
  context (`raw_38208`, used nowhere else) and returns: **that branch issues no draw**.
  **INFERENCE M.** 3dfx's "HSR" was a load-triggered geometry drop: it fired only when the CPU ran several
  frames ahead of a fill-bound card, which explains (a) why it needed `r_finish 0` ("you have to set
  r_finish 1 or gl_finish 1 or else it will go ugly and buggy" describes the reverse symptom), (b) "parts of
  the scene were missing" (PCGH), (c) the large gains under FSAA (section 6), and (d) Borca's 2004 verdict
  "HSR is a hoax".
- **Z-cull** (FACT M). `FX_GL_ZCULL_ENABLE/FAR/NEAR` (`sst_settings.c:142-158`) add near/far window-z
  trivial-reject planes to the generated triangle code in fullscreen with the default depth range
  (`src/sst/sst_lockedtri.c:60, 179-195`). Lossy by design (it drops geometry beyond chosen depths).
- **The fast path 3dfx shipped** (FACT M). `hwGenLockedTriangles` builds, per state combination, a routine that
  transforms locked arrays "SSE four at a time, 3DNow / x87 one at a time", computes clip and guard-band
  codes, trivially rejects, culls by window area, clips only when a code is set, and writes triangles
  straight into the command FIFO (`sst_lockedtri.c:63-75`). It requires locked arrays, no texgen, simple
  vertex formats (`sst_varray.c` `hwCanDrawLockedTriangles`). **INFERENCE H:** DOOM 3's ARB interactions use
  object-plane texgen and do not lock arrays, so even 3dfx's own fast path would not have applied; the
  lesson for us is the structure (guard band, generated per-state code, direct FIFO emission), not the path.
- **Two pixels per clock for untextured drawing** (FACT H). Commit `c1d8fe3` (2026-11-15): "Untextured drawing
  now uses 2PPC on Voodoo4/5. With no texture enabled the color was passed through both TMUs, so Glide never
  enabled 2 pixels per clock for it. Quakespasm 104 -> 112 fps (MesaFX 108)." **INFERENCE M:** DOOM 3's depth
  pre-fill (19,189 triangles) and shadow volumes (40,026) are untextured (r14 lines 14-15); our h5 Glide
  enables 2PPC only when the combine units do not require the TMUs
  (`retro3dfx-glide/glide3x/h5/glide3/src/distate.c:1514-1560`), so whether our ICD's untextured state really
  frees both TMUs is worth one check (MesaFX's 108 suggests it already does).

### 5.3 MesaFX 7.4.4 (`github.com/NejcDolicanin/MesaFX-7.4.4`, HEAD `53bbf81`, 2026-11-24)

- **Two-sided stencil** (FACT H). `fxdd.c:1869` enables `GL_EXT_stencil_two_side`; Mesa's triangle template
  documents `DO_TWOSTENCIL` as a "Gross hack for two-sided stencil" (`src/mesa/tnl_dd/t_dd_tritmp.h:43`) and,
  per triangle with `ctx->Stencil.TestTwoSide`, wraps the draw in `SETUP_STENCIL(facing)` /
  `UNSET_STENCIL(facing)` (`:303-336`, `:582-611`), which call `fxSetupStencilFace` (per-face
  `grStencilOpExt`/`grStencilFuncExt`/`grStencilMaskExt`, `fxsetup.c:1865`) and `fxSetupStencil` to restore.
  The 2005-05-14 MesaFX 6.3.0.1 binary has the same `_triangle_twostencil` (facing from the signed area, then
  `fxSetupStencilFace` -> `grDrawTriangle` -> `fxSetupStencil` for back faces).
- **The HSR experiment** (FACT H). Commit `38fa049d` (2026-04-18) "HSR experimentation for q3 engine games":
  16x16-pixel tiles holding the **minimum** `ooz` of drawn triangles, one test per triangle at the tile of its
  **centroid**, enabled when the exe contains "GetRefAPI" and "RE_BeginRegistration"; removed by `3961efdf`
  (2026-07-20) "Removed HSR experimentation". **INFERENCE H:** a tile's minimum depth of what was drawn does not
  prove the tile is covered, and testing one point of a triangle cannot prove the rest hidden - the test was
  not conservative, which is consistent with its removal.
- Other 2025-26 fx-driver work there (FACT H, commit list): texture residency on invalidate, streaming-texture
  detection and per-frame duplicate-upload suppression (for Soldier of Fortune), "Basic but safe last
  combine - skip", `GL_ADD_SIGNED_EXT`/`GL_SUBTRACT_EXT` in the combine path, single-pass trilinear that hides
  multitexturing.

---

## 6. HSR / hidden-geometry removal on VSA-100: the record

| who, when | mechanism | correctness | reported effect | conf. |
|---|---|---|---|---|
| 3dfx, beta 1.04.01, Dec 2000 (OpenGL ICD; `FX_GL_HSR` 1-4 = "Conservative / Non-Aggressive / Semi-Aggressive / Aggressive Tiling", 3dfx INF `3DFXVS.INF:672-681`) | decompiled: when pending swaps exceed a level, locked triangle batches are not drawn (5.2) | lossy; levels 3-4 "minor visual glitches", "parts of the scene were missing" | Quake III 1024x768x32 HQ, V5 5500: 81.3 -> 96.2 fps (HSR 4); HSR 2 89.0; with 2xFSAA HSR 2 68.4 vs HSR 4 88.6; 4xFSAA 38.0 vs 71.6 (AnandTech forum, 2000-11/12) | M (numbers from a forum thread) |
| dborca, 2004 | - | - | "HSR is a hoax" (3dfxzone topic 1112) | H (quote) |
| KoolSmoky, 2002 | - | - | "the changes in Glide3x may affect HSR performance in OpenGL, I haven't really focused on the issue" | H (quote) |
| MesaFX 7.4.4, Apr-Jul 2026 | centroid-tile min-Z cache | not conservative | removed | H |
| ReinventFX, Oct-Nov 2026 | "HGR - Hidden Geometry Removal", triangle merging, texture merging, strip/fan building, "aggressive hierarchal Z buffer relief", in "glide3x HSR 0.16e, level C" | **not shown** | SS TFE 1.05, V5 5500, 1024x768x16: 81.0 -> 103.2 fps (+27 %); Quake III instantaneous counter 85 vs ~148 (photo) | claims: H that they were made; effect: L |
| ours, 2026-12-15 | 32x32-tile depth grid, a triangle dropped only when provably behind fully covered tiles | pixel-exact (Quake II end frame bit-identical, 4 runs) | -4 % to -20 % without AA; break-even only fill-bound; 1.4-4 % of triangles wholly hidden while ~20 % of pixels fail Z | H (ev/reinventfx/README.md:117-159) |

Literature (FACT H): the hierarchical Z-buffer (Greene, Kass, Miller, SIGGRAPH 1993) culls *objects/nodes*
against a Z-pyramid; production CPU occlusion systems (Frostbite, GDC 2011 "Culling the Battlefield"; Intel's
software occlusion culling samples) rasterise a few large occluders into a **low-resolution** depth buffer and
test **bounding boxes**, not every triangle. **INFERENCE H:** per-triangle culling in the driver is the
expensive end of this design space; the prior art that works culls coarse objects with occluders the engine
chose. DOOM 3 already culls by portal areas and light scissors, so a driver-side culler has little left to
remove there.

---

## 7. MesaFX and the other community drivers - what existed before us

| item | date | relevant content | source | conf. |
|---|---|---|---|---|
| 3dfx V5 driver INF | DriverVer 10/13/2000 | "Legacy Texture Compression" `FX_GL_COMPRESS_LEGACY_TEXTURES` (default 1); HSR combo `FX_GL_HSR` 0-4; Z precision, LOD bias, force-16-bit textures | `retro-3dfx/3dfx Driver Code/H5/Win9x/DX/INF/Voodoo5/3DFXVS.INF:11, 665-681, 793-805` | H |
| KoolSmoky Glide 2.x/3.x | 2002-11 / 2003-01 | open Win32 Glide from the Linux source; Banshee..V5; S3TC (DXTC) textures on V4/V5; "legacy texture compression ... compresses to FXT1 on-the-fly"; T-buffer effects on all VSA cards; 3DNow!/MMX/SSE/SSE2 paths | `3dfx.retropc.se/info/readme-glide2609-2603.html` | H |
| MesaFX 6.1.0.5 | 2004-06-03 | "this S3TC->FXT1 hack (originally proposed by Kool)"; "since 6.1.0.5 release, S3TC->FXT1 is enabled by default" | MesaFX thread p.30 #435 | H |
| Borca's Glide + Mesa control panel | 2004-06-08/17 | temporal AA on Napalm (`FX_GLIDE_TAA_TOGGLE_KEY`), "TemporalAA over 2xFSAA for 1-chip cards" (6.1.0.7); MesaFX 6.1.0.7 "Added GL_ARB_vertex_buffer_object" | p.31-32 #443, #472 | H |
| `mesafx_d3` 6.1.0.9 / 6.2.0.1 | 2004-08-22 / 09-26 | cube map + DOT3 advertised, software fallback disabled, VBO/VP not exported | section 3.2 | H |
| MesaFX 6.3.0.1 prereleases | 2004-12-09 .. 2005-05-14 | from 2005-02-15: `GL_EXT_stencil_two_side` (per-triangle stencil switch); vertex programs behind `MESA_FX_ALLOW_VP`; no cube map/DOT3 | binary analysis | H |
| Amigamerlin 3.1 (R6..R11) | 2004-2005+ | driver pack; DOOM 3 testers paired it with MesaFX | topic 1320; x86-secret | M |
| SFFT (alpha 9 .. 1.5, 2008) | 2003-2008 | XP driver pack; a VOGONS user reports it may need SSE2 | Guru3D listings, VOGONS (snippets) | L |
| MesaFX 7.4.4 / Wide driver / RE-ICD | 2025-2026 | section 5 | GitHub | H |

**INFERENCE H.** For DOOM 3 on VSA-100, everything ReinventFX lists except pixel-shader emulation and the
"Quincunx" modes has a public predecessor: forced FXT1 (2000/2002/2004), two-sided stencil (2005),
fake-extension DOOM 3 start (2004/2026), HSR (2000, 2026), temporal/T-buffer AA variants (2000/2004).

---

## 8. ReinventFX and D3-4-V5 - everything public (as of 2026-12-15)

### 8.1 What exists

- **FACT H.** HotHardware, Marco Chiappetta, "3dfx Voodoo Graphics Reinvented 26 Years Later With AI And Doom 3",
  2026-11-25 (`hothardware.com/reviews/3dfx-voodoo-graphics-reinvented-26-years-later-with-ai-and-doom-3`; PDF
  pp. 1-11). Full-size images: `images.hothardware.com/contentimages/article/3639/content/` `big_3dfx-serious-sam-perf.jpg`,
  `big_3dfx-3dmrak-results.jpg`, `big_hsr-quake-3-performance-3dfx.jpg`, `big_3dfx-doom-3-screenshot.jpg`,
  `big_3dfx-doom-3-screenshot-2.jpg`, `big_3dfx-napalm-reinvent-fx.jpg` (splash "Napalm ReinventFX").
- **FACT H (negative).** Web searches for "ReinventFX", "Napalm ReinventFX", "D3-4-V5", "Charlie Johanskis",
  "Michele Pedini" + 3dfx, "Hidden Geometry Removal" + Voodoo returned only that article (name collisions
  aside). The article's "Doom3 Reinvented" link points to HotHardware's 2012 BFG-edition news item, not to the
  project (PDF link annotation). No GitHub repository, binary, video or forum thread was found. The interviewer
  says he had "seen posts regarding HSR and Pixel Shaders" - such posts were not found (probably
  Facebook/Discord, not indexed). Confidence that nothing else is public: M.

### 8.2 Claims, evidence shown, prior art

| claim (article) | evidence shown | prior art / remark |
|---|---|---|
| ReinventFX = new drivers for VSA-100 (Voodoo4/5), Windows XP, AI-assisted, begun "late October 2026" (Michele, p.9) | text | - |
| "HSR (or rather, HGR - Hidden Geometry Removal)", "triangle merging, texture merging, advanced strip-and-fan techniques", "aggressive hierarchal Z buffer relief" (pp.6-7) | SS chart, Quake III photo | 3dfx HSR 2000 (lossy); MesaFX 7.4.4 2026 (removed); ours (correct, slower) - section 6. "Hierarchical Z" on a chip without one can only be a CPU structure (INFERENCE H) |
| "drivers reach their full potential when paired with very powerful CPUs"; "at least two cores is the current minimum for some of the more fringe features" (pp.6, 8) | text | INFERENCE H: CPU-side culling/merging on another core; none of it is available on a single-core Athlon XP |
| "SSE1/2/3/4/4a optimizations" (p.8) | text | KoolSmoky 2002 (3DNow!/MMX/SSE/SSE2); 3dfx ICD (SSE/3DNow! codegen). Only SSE1/3DNow! exist on our CPU |
| "two-sided stencil"; "The full suite of stencil shadows is accelerated by ReinventFX" (pp.5, 8) | text | MesaFX 6.3.0.1 (2005) already has it, and ReinventFX names MesaFX 6.3.0.1 as its ICD (chart). Retail DOOM 3 uses it (2.4) |
| "FXT1 now forceable" (p.5) | text | 3dfx 2000, KoolSmoky 2002, MesaFX 2004 (section 7); ours 0.1.92 |
| pixel shader emulation: "Convert the shaders on the fly to a blended texture format the VSA-100 can put in the pipeline natively", via CPU SIMD (Charlie, p.5) | none; 3DMark shows "Pixel Shader N/A", "Advanced Pixel Shader N/A", "DOT3 Bump Mapping N/A" | closest prior art: texture-space/CPU-baked lighting (Quake's surface cache), PS2 DOT3 tricks - section 9 |
| AA "Quincunx Sharper" / "Quincunx Smoother", LOD -1/-2 (chart) | chart | no prior art found for Quincunx on VSA-100 (searched); 3dfx's T-buffer AA and Borca's temporal AA are the precedents |
| "a new Glide3 DLL ... a measurable 1.3 fps gain in Doom3" (Charlie, p.10) | text; base fps not given | - |
| dashboard (console menu: "1 = driver normale (niente HSR, niente dashboard)", "2 = dashboard, driver normale (l'HSR resta bloccat[o])", "3 = dashboard, HSR con rimozione (BLOC MAIUSC: ...)", 4-9 cut off) | 3DMark photo | Caps Lock appears to toggle the removal live |
| Direct3D: 3DMark2001 SE platform string "3dfx Voodoo5 (VSA-100) - VSA8 Direct3D 8 ..." | screenshot | what "VSA8" is (own D3D8 driver or wrapper) is not stated |

### 8.3 Their numbers, exactly as published

- **Serious Sam TFE 1.05 built-in benchmark, Voodoo5 5500**, 1024x768, 16-bit, Quality; demo "Centro Urbano
  Coop" (auto-demoMP0001, 138 s); "MesaFX 6.3.0.1 · glide3x HSR 0.16e, level C · lens flares off · LOD 0 unless
  noted". HSR on / off: No FSAA **103.2 / 81.0**; Quincunx Sharper 57.8 / 45.1; Quincunx Smoother 56.4 / 43.9;
  Smoother LOD -1 51.2 / 40.0; Smoother LOD -2 44.9 / 35.1; "+27-28% average HSR gain in all five
  configurations"; minimum fps with Quincunx Sharper 39.7 vs 32.9; LOD bias -1/-2 cost "-9% · -20%". (FACT H,
  chart image read at full resolution.)
- **Quake III**, photo of a monitor, two frames of the same view facing a wall: on-screen counters **85 fps** and
  **~148 fps** (third digit blurred: 146 or 148). An instantaneous counter, view chosen with nearly everything
  behind one wall - the best case for any occlusion test. No resolution, card or CPU given.
- **3DMark2001 SE 5,073 marks**, 1024x768x32, 24-bit Z, compressed textures, D3D software T&L, game detail Low:
  Car Chase 88.2/44.1, Dragothic 78.3/32.8, Lobby 91.0/48.0 fps; fill rate 340.7 / 626.2 MTexel/s; high poly
  10.9 / 7.3 MTri/s; vertex shader 23.8 fps; point sprites 1.0 MSprites/s; pixel shader, advanced pixel shader,
  DOT3, environment bump: N/A. The fill rates are 2-chip (V5 5500-class) numbers (FACT H; the 2-chip reading is
  also in ev/reinventfx/README.md:32-34). For scale, HWBot lists V5 5500 results of 2,139-4,596 marks (the
  highest from Dolicanin at 207 MHz; snippet, CPUs not retrieved, **L**).
- **Our counterparts** (ev/reinventfx): their SS demo on our stack 77.3 fps (1024x768x16, V5 6000, Athlon XP
  2400+, TFE v1.00); pixel counters: ~20 % of pixels fail Z, depth complexity 3.1-3.5.

### 8.4 D3-4-V5 ("Doom3 4 Voodoo5", Charlie Johanskis)

FACT H (article, pp.5-6, 9): "January 2027 for the base release"; "The shaders have been stripped and replaced
with fixed function calls"; "textures have been combined into a single layer containing all the details of
what used to be 3-8 layers"; "hand drawn details for nearly every surface"; particle effects remade; "The full
suite of stencil shadows is accelerated by ReinventFX and even cut alpha features like self-shadowing have
been re-enabled"; FXT1 forcing makes "HiDef/HiRes textures ... an option"; "one third as heavy, maybe even light
enough for AMD K6-2"; targets "older XP PCs, OSX PowerMacG5, MorphOS Amigas, Android", developed "strictly on
real Voodoo 5 hardware"; "an artistically optimized remake ... I'm masochistically writing in notepad!". Two
screenshots (monsters; baked, specular-looking texture detail; no HUD; resolution and fps not stated).

INFERENCE M: a remake that bakes lighting detail into single-layer textures and uses fixed-function calls does
not need cube maps or DOT3 at all, so it says nothing about running id's DOOM 3 1.3 on the card; its speed
cannot be compared with stock DOOM 3. The platform list (PowerMac G5, MorphOS, Android) points at a GPL-code
engine (dhewm3-like) rather than the retail exe - not stated.

### 8.5 Known vs unknown

Known (FACT H): the claims in 8.2, the three images, the MesaFX 6.3.0.1 + "glide3x HSR 0.16e" stack in the SS
chart, Pixel Shader / DOT3 N/A in D3D. Unknown: test CPU (the SSE4a mention suggests a 2007+ AMD CPU,
INFERENCE L), whether HSR output is pixel-identical, what "level C" means, how "pixel shader emulation" is
wired into GL or D3D, the D3-4-V5 engine base, any release.

---

## 9. Techniques suggested by the prior art - cost, quality, fit

Cost figures are estimates for a 2.0 GHz Athlon XP (SSE1 + 3DNow!, no SSE2, single core) unless measured;
frame figures use r14's frame (128,259 triangles, 2,508 draws, ~80 ms at ~12 fps).

**T1. Two-sided stencil emulation in the ICD** (prior art: MesaFX 6.3.0.1 2005, MesaFX 7.4.4 2026).
- How: expose `GL_EXT_stencil_two_side` (`glActiveStencilFaceEXT`, `GL_STENCIL_TEST_TWO_SIDE_EXT`); per
  triangle, after the facing is known from the signed area, program that face's stencil op. Better than the
  prior art (INFERENCE H): split each draw into a front-facing and a back-facing list and program the stencil
  twice per draw, not per triangle - DOOM 3 draws shadows with `glStencilFunc(GL_ALWAYS)` (`D3GPL/draw_common.cpp:1209`),
  depth writes off and `INCR_WRAP`/`DECR_WRAP` (with `GL_EXT_stencil_wrap`, which we expose), and wrapping
  increments/decrements commute, so the order of the two lists does not change the result.
- CPU: removes the second transform/clip/setup of every shadow volume: ~20,000 triangles and ~263 draws per
  r14 frame (~16 % of all triangles). Per-triangle switching adds ~2 stencil-register writes per back-facing
  triangle; bucketing makes that ~2 per draw.
- GPU: same stencil fill; FIFO -50 % of shadow geometry. Texture memory: none.
- Quality: identical (same stencil result). Fit: high - Mesa 6.2 core already tracks per-face stencil
  state (`ours/src/mesa/main/extensions.c:108,223`); only the fx driver path is missing.

**T2. "Advertise and don't draw" versus "let the game skip".**
- Prior art (2004, 2026): fake `GL_ARB_texture_cube_map` + `GL_ARB_texture_env_dot3`. Cost: +1 pass per
  interaction (r14: +812 draws, +~32,700 triangles of T&L, plus fill), wrong lighting.
- Ours: exe patch, game skips the pass. Quality: flat but correct. Keep ours; if a no-patch mode is ever
  wanted, the ICD can fake the extensions **and** detect the bump pass (cube map on unit 1 + DOT3 combine) and
  drop it, recovering the cost - INFERENCE M.

**T3. Forced FXT1 / S3TC->FXT1** (prior art 2000/2002/2004; measured by us). +9.4-30.6 % without AA, +13-35 %
with AA (ev/forcefxt1/README.md:9-37); 32-35 dB PSNR. CPU: one-time compression per upload. Fit: done in 0.1.92.

**T4. Hidden-geometry removal.** Prior art says: per-triangle culling costs more CPU than it saves unless the
card is far more fill-bound than ours (section 6). For DOOM 3 specifically (INFERENCE M): the passes are
light-scissored and depth-tested with `GL_EQUAL`/stencil, the depth pre-fill already removes hidden shading
work, and the bottleneck is transform. Not recommended beyond what exists.

**T5. Palettized normal maps for diffuse bump** (prior art: "Basic normal mapping can be implemented in any
hardware that supports palettized textures" - Wikipedia "Normal mapping"; PS2 palette tricks, Breugelmans
2002 via Mikkelsen 2004).
- How (INFERENCE M): quantise each normal map to 256 tangent-space normals (P8 + a palette of normals) at
  upload; per interaction take the light vector that DOOM 3 already sends per vertex (the unit-1 texcoords of
  the bump pass, tangent space), use its average over the draw, write palette[i] = max(0, N_i . L) * 255, and
  draw the bump pass as a P8 texture modulated into destination alpha - one hardware pass, no cube map.
- CPU: 256 dot products (~2-4 k cycles, ~1-2 µs) + a 256-entry palette download (~1 KB FIFO) per draw;
  one-time quantisation per texture at load (k-means on 64-256 K texels: tens of ms each).
- GPU: same pass count as the 2004 hack; P8 halves/quarters texture memory vs 16/32-bit; our h5 Glide turns
  2PPC off for palettized textures (`distate.c:1585`-area condition `|| palletizedTexture`).
- Quality vs DX8: per-pixel diffuse bump with 256 normals and one light direction per draw - correct for
  distant lights and small draws, wrong across large surfaces lit by a nearby light; no specular. Below NV10.
- Fit: medium - needs DOOM 3 to send the bump pass (faked extensions) and the ICD to recognise it.

**T6. PS2-style multi-pass DOT3 (Mikkelsen 2004).**
- How: write signed per-channel products N_c * L_c into R, G, B with MODULATE plus subtractive blending
  (positive/negative palettes), then a 2D post-filter adds R+G+B by reading the colour buffer as an 8-bit
  texture, then an intensity palette clamps and the result is multiplied into the light buffer; 2 passes
  unnormalised, 4 with per-pixel normalisation via a sphere-map lookup.
- VSA-100 fit (INFERENCE L): signed operands (`GR_FUNC_MODE_X_MINUS_HALF`, `NEGATIVE_X`), subtractive blend
  and P8 palettes exist; the channel-reinterpreting read of the colour buffer (the PS2 trick that makes R+G+B
  possible) has no direct equivalent and would need render-to-texture plus offset sampling.
- Cost: 2-4 geometry passes per light (each a full software T&L on our stack - the r14 interaction work
  would roughly double or triple) + full-screen post passes. Quality: near NV10 diffuse at 8 bits. Probably
  too expensive on this CPU without transformed-vertex reuse across passes.

**T7. Bake detail into the texture ("texture merging"; D3-4-V5; Quake's surface cache - Abrash, *Graphics
Programming Black Book* ch. 68 "Surface Caching", ch. 69 "Surface Caching with Hardware Assistance").**
- Offline/at load (INFERENCE M): when the bump pass is skipped, multiply the diffuse map once by a cavity term
  from its normal map (e.g. N.z, or N . a fixed "average light" direction) so relief stays visible under flat
  lighting. CPU: one dot product per texel at upload; GPU: free; quality: static relief, no per-light response;
  fit: high and cheap, purely in the ICD's texture upload for textures recognised as DOOM 3 diffuse maps.
- Run-time CPU texture-space lighting (what "pixel shader emulation into a blended texture" most plausibly is,
  INFERENCE L): compute per-texel N.L for a surface-light pair at reduced resolution and cache it while light
  and surface are static (most DOOM 3 lights do not move). ~5-20 cycles/texel with SSE1 -> 128x128 = 16 K
  texels ~0.04-0.16 ms per pair plus a 32 KB upload; dozens of pairs per frame are affordable only with
  caching.

**T8. 2PPC for untextured passes** (prior art: RE-ICD commit `c1d8fe3`). Free fill for DOOM 3's depth pre-fill
and shadow volumes if not already active; check, do not assume.

**T9. AA.** Prior art: 3dfx T-buffer (Carmack 2000-05-17: "nothing more than an accumulation buffer that is
averaged together during video scanout"; "subpixel jittering during rasterization ... can't reasonably be
emulated"), Borca's temporal AA (2004). ReinventFX's Quincunx variants have no public description.

**T10. DOOM 3 settings the 2004 players used.** Shadows off ("good playability"), Medium detail, 2xFSAA
"without a significant loss in speed", `r_useScissor 1` once Borca fixed it, `MESA_CODEGEN=y`. Useful as
diagnostics, not as a benchmark configuration.

---

## 10. Recommendations

1. **Implement `GL_EXT_stencil_two_side` in our ICD** (T1), bucketed by facing, and A/B with
   `r_useTwoSidedStencil 0/1` on `DOOM3_V5.exe` (no new exe patch needed). Port reference: MesaFX 7.4.4
   `t_dd_tritmp.h` `DO_TWOSTENCIL` + `fxSetupStencilFace`. Add `GL_ATI_separate_stencil` too if dhewm3 is ever
   used (it ignores the EXT extension).
2. **Reproduce the 2004 data point**: `timedemo demo1` at 800x600 with `r_shadows 0` (Medium if memory allows)
   to set our software T&L against 18 fps (V5 5500, 2004). Optionally run the public `mesafx_d3` 6.2.0.1 DLL
   once on `.124` with the stock exe as a period reference (expect one extra pass per interaction and no VBO).
3. **Keep the exe-side DOT3 skip**; do not copy the fake-extension approach unless the ICD also drops the bump
   pass (T2).
4. **Do not invest further in per-triangle HSR** for DOOM 3 (section 6); if ReinventFX publishes binaries,
   check their HSR for pixel-exactness before treating +27 % as a target.
5. **Cheap quality item**: cavity-modulated diffuse at upload (T7, offline part) to restore relief under flat
   lighting; measure the image, it costs no frame time.
6. **Check 2PPC** on untextured DOOM 3 passes (T8) with the Glide stats already in our fork.
7. **If bump mapping is pursued**, prototype T5 (palette DOT3) before T6; both need the bump pass, so they
   pair with a "fake extensions + recognise the pass" ICD mode and with transformed-vertex reuse.

## 11. Open questions

- Does `r_useTwoSidedStencil 1` on our ICD (once exposed) take the depth-fail branch often in demo1, and how
  much of the ~16 % triangle saving shows up as fps on this CPU?
- What exactly were Borca's "two variations that can run doom3"? (The d3 builds 6.1.0.9 and 6.1.0.9d both enable
  the fake extensions; their difference was not analysed.)
- Is the decompiled 3dfx HSR branch faithful to the original binary (a branch that draws nothing), or a
  decompilation artefact? Byte comparison of the rebuilt and original `3dfxogl.dll` around `__glsstim_DrawElements`
  would settle it.
- ReinventFX: CPU used, HSR correctness, how "pixel shader emulation" reaches GL/D3D, D3-4-V5 engine base.
- VOGONS threads (t=85416 "The Changeling 3dfx Voodoo 5 5500" p.6+, p=1076410) may hold Dolicanin's and
  others' DOOM 3 numbers; unreachable today.
- Does our ICD already enable 2PPC for untextured passes?

## 12. Sources

Primary, local:
- `PDF` (HotHardware 2026-11-25), pp. 1-11; images at full size from `images.hothardware.com/contentimages/article/3639/content/`.
- `D3GPL`: https://github.com/id-Software/DOOM-3/blob/a9c49da5afb18201d31e3f0a429a037e56ce2b9a/neo/renderer/RenderSystem_init.cpp (L69, L334-530, L1853-1860, L2320-2323), .../draw_arb.cpp (L80-262), .../draw_nv10.cpp (L212-512, L639-647), .../draw_nv20.cpp (L849), .../RenderSystem.cpp (L545-580), .../draw_common.cpp (L1053-1165, L1209), .../framework/Common.cpp (L1517-1533, L2736-2757).
- `DOOM3.exe` 1.3 retail, disassembly VA 0x4aa7e8-0x4aa86b, 0x4ac91f-0x4ac965, 0x4bd485-0x4bd739.
- `ours/src/mesa/drivers/glide/fxdd.c` L1906-2047 (extensions), L2128-2134 (cube map -> fallback); `fxsetup.c` L1840-1877; `tnl/t_context.c` L85-91; `main/extensions.c` L108, L223.
- `retro3dfx-glide/glide3x/h5/glide3/src/glide.h` L85-99, `g3ext.h` L124-148, `distate.c` L1448-1600.
- `retro-3dfx/3dfx Driver Code/H5/Win9x/DX/INF/Voodoo5/3DFXVS.INF` L11, L665-681, L793-805.
- `ev/doom3/README.md`, `ev/doom3/prof_doom3v5_640.report.txt`, `ev/reinventfx/README.md`, `ev/forcefxt1/README.md`.
- `docs/research/doom3-v5/r14-doom3-frame-gltrace.md` L13-19 (frame statistics); r06 (independent two-sided-stencil disassembly).

Primary, web:
- 3dfxzone MesaFX thread: https://www.3dfxzone.it/enboard/topic.asp?TOPIC_ID=358&whichpage=30 , =31, =32, =34, =37, =38, =39, =40, =41, =45 ; https://www.3dfxzone.it/enboard/index.php?topic=358.615
- 3dfxzone "Doom 3 on v6k": https://www.3dfxzone.it/enboard/topic.asp?TOPIC_ID=1320 (screens `https://www.3dfxzone.it/public/uploaded/amigamerlin/2004930111224_glide_20040930_072152.jpg` and siblings)
- 3dfxzone "Doom 3 Screen shots": http://www.3dfxzone.it/enboard/topic.asp?TOPIC_ID=1332
- 3dfxzone Voodoo 2 patch: https://www.3dfxzone.it/enboard/topic.asp?TOPIC_ID=1462 , https://www.3dfxzone.it/enboard/topic.asp?TOPIC_ID=1636 , https://www.3dfxzone.it/dir/3dfx/utilities/?objid=401
- 3dfxzone HSR thread: https://3dfxzone.it/enboard/topic.asp?TOPIC_ID=1112
- MesaFX binaries: https://www.vogonsdrivers.com/wrappers/files/OpenGL/Glide/MesaFx/
- x86-secret Voodoo 5 6000 retro-test (2005-05-23): http://www.x86-secret.com/articles/divers/v5-6000/v56kgb-5.htm , http://www.x86-secret.com/articles/divers/v5-6000/v56kgb-7.htm
- VoodooAlert (Gold Leader, 2022-01-16): https://voodooalert.de/board/forum/index.php?thread%2F25196-v2-sli-issues-a-friend-is-having%2F=
- AnandTech forum: https://forums.anandtech.com/threads/hsr-major-performance-improvement-in-beta-drivers-for-voodoo5s-in-gl.404820/ ; https://forums.anandtech.com/threads/voodoo-2-doom-3-screenshots-inside.1451107
- PCGH 3dfx retro special (2017-12-25): https://www.pcgameshardware.de/3dfx-Voodoo-Hardware-255488/Specials/3dfx-Voodoo-Retro-Special-1246582/
- KoolSmoky Glide readme: https://3dfx.retropc.se/info/readme-glide2609-2603.html
- Nejc Dolicanin: https://github.com/NejcDolicanin/3dfx_opengl_icd (HEAD fd9e315; commits 3a3f73c, c1d8fe3), https://github.com/NejcDolicanin/MesaFX-7.4.4 (HEAD 53bbf81; commits 38fa049d, 3961efdf), https://github.com/NejcDolicanin/3dfx_Wide_driver_98 (README, release v1.6)
- dhewm3: https://github.com/dhewm/dhewm3 (`505c5c8`, `neo/renderer/draw_common.cpp` L1385-1440, `RenderSystem_init.cpp` L488-503, L549-552)
- Carmack .plan archive: https://github.com/ESWAT/john-carmack-plan-archive/blob/a54fa358f6699d41fdccd4622a4826bb761dd375/by_day/johnc_plan_20030129.txt , johnc_plan_20020211.txt , johnc_plan_20020627.txt , johnc_plan_20000517.txt
- Fabien Sanglard, DOOM 3 notes: https://www.fabiensanglard.net/doom3/doom3_notes.txt
- Kilgard, GDC 2000: https://developer.download.nvidia.com/assets/gamedev/docs/GDC2K_gpu_bump.pdf
- Mikkelsen, "DOT3 Normal Mapping on the PS2" (2004): https://mmikk.github.io/papers3d/ps2_normalmapping.pdf
- Wikipedia, Normal mapping: https://en.wikipedia.org/wiki/Normal_mapping
- Greene, Kass, Miller 1993: https://www.cs.princeton.edu/courses/archive/spring01/cs598b/papers/greene93.pdf
- Frostbite, "Culling the Battlefield" (GDC 2011): https://www.ea.com/frostbite/news/culling-the-battlefield-data-oriented-design-in-practice ; Intel software occlusion culling: https://www.intel.com/content/www/us/en/develop/articles/software-occlusion-culling.html
- Abrash, Graphics Programming Black Book (ch. 68-69): https://www.jagregory.com/abrash-black-book/#surface-caching
- Slashdot (HardOCP quotes, 2004): https://games.slashdot.org/story/04/07/22/0111223/official-doom-3-benchmarks-released , https://games.slashdot.org/story/04/07/29/1653205/doom-3-hardware-guide-debuts

Snippet-only (pages unreachable, **L**): VOGONS p=1076410 / p=1076764 / t=85416; Guru3D "hardocp releases doom
iii ultimate hardware test" p.3; Beyond3D "Different rendering paths in Doom3"; HWBot V5 5500 3DMark2001 SE
submissions; PC Gamer / VGR on LGR's Windows 98 + Voodoo 2 video.
