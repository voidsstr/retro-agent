MINIGL, VOODOO 2 LANE (.243): PICTURE QUALITY AND CORRECTNESS
This covers the checklist with a reason for each rule, where we can beat 3dfx, the proof plan, and what I read.

KEY POINTS
1. Both MiniGLs drive the same Glide (our glide2x.dll 12edd324) on the same board. A frame's pixels are therefore fixed by the Glide call stream: state calls, vertex floats, texel, palette and fog-table bytes, and their order.
   - Parity means reproducing 3dfx's stream.
   - It is proved twice: first by diffing a Glide call log in the VM, then with FX_V2_SHOT on .243.
   - The pass mark on .243 is 0 differing pixels outside a noise mask, built from two runs of 3dfx's own MiniGL.
2. What decides pixels and is still unknown is 3dfx's mapping from GL input to Glide output: format choice and rounding, alpha reference, colour conversion, vertex snap and transform arithmetic, clip planes, depth mapping, polygon offset, fog W scale, TMU assignment and readback. We measure these black-box with our own probe and call log, never from its code.
3. Getting the vertex floats exactly right is the hardest parity item. Every speed trick in transform or submission must keep them, or be shown on .243 not to change pixels.
4. The identity strings (renderer, extensions) choose code paths inside the games. They must be byte-exact for each replaced build.
5. The biggest free quality win is texround on 16-bit conversions. GLQuake gains most, Q2 gains on lightmaps and alpha textures. It must not be used for HL while gl_dither is 1.
6. Gamma, dither, the video filter and the CLUT belong to Glide. Parity mode touches none of them. Improving them means changing our Glide, judged by eye.

0. WHAT DECIDES PARITY
- 3dfx's MiniGL imports none of these: grGammaCorrectionValue, grDitherMode, grTexLodBiasValue, grTexNCCTable, grTexDetailControl, grAADraw*, grChromakey*, grTexMaxAddress, grDrawPolygon.
- Under it, those features stay at Glide's grSstWinOpen defaults (gsst.c ~1400-1465):
  - fbzMode RECTCLIP|ZBIAS|DRAWBUFFER_BACK; blend ONE/ZERO;
  - alpha test ALWAYS with reference 0; depth off, LESS, mask off, bias 0; cull off;
  - grDitherMode(4x4); fog off; textureMode SEQ_8_DOWNLD; mipmap-dither hint 0; clip = the screen; gamma 1.3.
- Rule: in parity mode our MiniGL calls none of those either.
- Every "observe" below means a new black-box run of 3dfx's DLL, recorded at an API boundary. The clean-room rule names "existing measurements"; the plan owner should confirm that new black-box runs are allowed. No 3dfx code is read in any of them.

A. TEXTURES
A1. GL_MAX_TEXTURE_SIZE is 256, and the aspect ratio is at most 8:1.
- Why: the TMU's largest level is GR_LOD_256, and its aspect codes run from 8x1 to 1x8 (tLOD lod_aspect and lod_s_is_wider).
  - GLQuake and Hexen II force gl_max_size 256 when GL_RENDERER starts with "3dfx".
  - HL's valve/hw/3Dfx*.cfg sets gl_max_size 256, and Q2 clamps to 256 itself.
- For a larger or wider texture from any other caller, observe 3dfx (probe) and match.
- If we handle more than 8:1 ourselves: tile the short axis up to 8:1 and scale that axis in the per-texture S/T multiplier. This is exact under REPEAT; for CLAMP, pad with the edge row. Never resample.

A2. Mip chains: GL levels 0..n become one Glide mipmap (largeLod..smallLod).
- Glide keeps the aspect down the chain (8x1, 4x1, 2x1, 1x1), which equals GL's chain.
- An incomplete chain under a mipmap min filter disables texturing in GL. Observe what 3dfx does and match.
- Why: a wrong chain shows as wrong-level texels at a distance.
- Q2 and GLQuake upload full chains (GL_MipMap). Lightmaps and 2D pics are single-level.

A3. Internal-format mapping. Parity means 3dfx's choice for each GL internal format (observe the format argument of its downloads). Expected mapping:
- 3, GL_RGB, RGB8, RGB5 -> RGB_565. Used by Q2 lightmaps, GLQuake solid textures, HL 24-bit textures.
- 4, GL_RGBA, RGBA8, RGBA4 -> ARGB_4444. Used by Q2 alpha textures (fences, conchars, particle) and GLQuake alpha textures. Confirm, because 1555 is possible.
- RGB5_A1 -> ARGB_1555.
- GL_COLOR_INDEX8_EXT -> P_8 with the shared palette, lossless. Q2 solid textures and cinematics take this path, because 3dfx advertises the shared palette and gl_ext_palettedtexture defaults to 1. Hexen II also uses it.
- GL_LUMINANCE -> INTENSITY_8 (spec: RGB = I, A = FF, which is exactly GL luminance), lossless. GLQuake and Hexen II lightmaps use it.
- GL_INTENSITY -> ALPHA_8 (spec: alpha replicated into RGB, which is exactly GL intensity), lossless.
- GL_ALPHA -> ALPHA_8, with the combine taking colour from the fragment (in GL, C = Cf).
- GL_LUMINANCE_ALPHA -> ALPHA_INTENSITY_88, lossless.
- Never use NCC/YIQ: 3dfx never loads an NCC table.
- Why: 8-bit formats need no rounding decision. Only 565, 4444 and 1555 lose bits, so that is where parity and quality are both decided.

A4. 16-bit conversion rounding.
- Parity means 3dfx's function, observed for all 256 inputs per channel and per format.
- Expect truncation. Valve's shipped valve/hw/3Dfx.cfg says: "Stochastically dither 24-bit images since the driver will truncate them to 565".
- Quality option: texround (D1). Its tables carry over unchanged, because the Voodoo 2 expands every 16-bit format by MSB replication, the same expansion texround was built for:
  - 565: R = {r[4:0],r[4:2]}, G = {g[5:0],g[5:4]} (the spec prints r[5:4], a typo);
  - 4444: each nibble times 17;
  - 1555: 5-bit replication, and the alpha bit times 8.
- Where texround bites:
  - GLQuake: every world and skin texture, because it takes its 24-bit path under 3dfx's extension string (see C12);
  - Q2: lightmaps and alpha textures only;
  - Hexen II: alpha textures only;
  - HL: all its 24-bit textures, but HL pre-dithers for truncation (gl_dither 1). Rounding on top shifts that dither by about half a step, so keep truncation for HL unless measured.

A5. Palettes.
- glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT) and gl3DfxSetPaletteEXT (3DFX_set_global_palette, named in Hexen II's glh2.exe strings) both go to grTexDownloadTable(GR_TEXTABLE_PALETTE).
- Glide broadcasts the palette to both TMUs as 24-bit RGB (gtexdl.c), so this path is exact.
- P_8 has no palette alpha (A = FF). A paletted texture with alpha needs AP_88 or expansion.
- Q2 swaps the shared palette for cinematics and back. The palette is global in GL too, so this is exact.
- Per-texture palettes (GL_EXT_paletted_texture, which 3dfx also advertises) collide with the single hardware palette. HL prints "Found paletted texture extension." and has a gl_palette_tex cvar. Observe whether 3dfx reloads the palette on every bind or expands the texture, and match. This is also a speed question.

A6. Coordinates, LOD and aspect encoding.
- GL size maps to largeLod, smallLod, aspect and the s-wider bit.
- GL [0,1] s,t maps to Glide texel-space S/W and T/W, on the 256-based range of the texture's aspect.
- These must give bit-identical sow/tow values to 3dfx's (observe): the scale, any half-texel offset, whether perspective is on when w = 1 (2D), and the wrap/clamp bits.
- Why: one ulp moves bilinear weights by an LSB. Under NEAREST it moves a whole texel at a boundary (Q2's conchars use NEAREST, gl_draw.c:41-42).
- GL_CLAMP maps to the TMU's edge clamp. GL 1.1's border blend cannot be done here, and it only produces dark seams; 3dfx cannot do it either.

A7. Mip selection and LOD bias.
- Parity: bias 0, since 3dfx never calls grTexLodBiasValue.
  - *_MIPMAP_NEAREST -> GR_MIPMAP_NEAREST;
  - no mipmap filter -> GR_MIPMAP_DISABLE;
  - *_MIPMAP_LINEAR -> observe.
- Measure whether the TMU floors lambda. GL's NEAREST_MIPMAP rule rounds it: level = ceil(lambda + 0.5) - 1. The TMU is the same under both stacks, so this only matters for D4 and D5.
- Our Glide has a bug to fix before any option uses a bias:
  - _grTexFloatLODToFixedLOD (ditex.c:366) truncates (v + 0.125)/0.25 toward zero;
  - so negative biases land a quarter step high: -0.5 becomes -0.25, and -0.3 becomes 0;
  - fix it with floor and add a host test. The 4.2 signed range is -8 to +7.75.

A8. LOD dither.
- The textureMode tloddither bit adds +0.375 to the LOD on average (spec), so it blurs unless the bias compensates. Use -0.25 or -0.5; -0.375 cannot be encoded.
- Glide enables it only for GR_MIPMAP_NEAREST_DITHER, with grHints(GR_HINT_ALLOW_MIPMAP_DITHER) or FX_GLIDE_LOD_DITHER, and it never compensates (gtex.c:679-800).
- Parity: off. Option: D4.

A9. Trilinear.
- On one TMU it takes two passes: double fill and double triangle submission, on a CPU-bound P166.
- On two TMUs it takes one pass, but only with the texture split odd/even across both TMUs (Glide _grTexCheckTriLinear).
  - That collides with SGIS multitexture, which puts the base texture on one TMU and the lightmap on the other.
  - It also doubles texture residency.
- No staged config asks for trilinear: Q2 and SiN vm_hw_high use LINEAR_MIPMAP_NEAREST, SiN low/mid use GL_NEAREST, and GLQuake defaults to LINEAR_MIPMAP_NEAREST.
- Rule: if a title asks, do what 3dfx does (observe). Never make it a default.

A10. Texture memory: 4 MB per TMU; the framebuffer has its own 4 MB.
- Residency is per TMU. The SGIS unit-to-TMU assignment must be 3dfx's (observe), because it also fixes combine operand order (A11).
- Allocator rules:
  - start addresses aligned to 8 bytes;
  - no level, and no whole mipmap sent by grTexDownloadMipMap, may cross 0x200000 inside a TMU (Glide's rule; guTexAllocateMemory bumps to 0x200000);
  - the bottom comes from grTexMinAddress, sizes from grTexTextureMemRequired and grTexCalcMemRequired (3dfx imports these, but not grTexMaxAddress).
- Eviction: LRU per TMU, with frame stamps.
  - Never draw with an evicted or half-sent texture. Garbage texels are the most visible failure possible.
  - Reusing memory mid-frame is safe only if downloads and triangles share one in-order command stream. Verify that on the Voodoo 2 before relying on it; otherwise defer the reuse.
- glTexImage2D on a resident texture invalidates every TMU copy.
- glTexSubImage2D (Q2 and GLQuake dynamic lightmaps):
  - convert only the dirty rectangle, from a shadow copy;
  - send whole rows with grTexDownloadMipMapLevelPartial, which is row-based and which 3dfx imports;
  - update every resident copy.
- Q2 cinematics upload a 256x256 paletted frame every frame. Reuse one slot for it.

A11. Texture environment to combine units.
- Implement GL 1.1's REPLACE, MODULATE, DECAL and BLEND table for each base format (RGB, RGBA, L, LA, I, A).
- Cases the titles hit:
  - Q2 world surfaces: unit 0 REPLACE plus unit 1 MODULATE (the lightmap);
  - GLQuake multitexture: unit 1 GL_BLEND on an L8 lightmap, which gives Cf(1 - Ct) with env colour 0 (gl_rsurf.c 452/554);
  - Q2 particles: MODULATE with the vertex colour;
  - REPLACE on an RGB texture keeps the fragment's alpha.
- Hardware arithmetic: the chip multiplies by (8-bit factor + 1) and truncates (spec).
  - So white times c is exact, and MODULATE by white equals REPLACE bit for bit.
  - But other x (local + 1) and local x (other + 1) can differ by 1 LSB.
- So which texture sits on which TMU, and which operand is "local", must match 3dfx. Observe the arguments of grTexCombine, grColorCombine and grAlphaCombine.

B. GAMMA AND COLOUR
B1. Gamma belongs to Glide, and parity mode never touches it.
- On .243 the registry values SSTV2_RGAMMA, GGAMMA and BGAMMA are 1.30. That makes Glide's multiplier 1.30/1.3 = 1.0.
- grSstWinOpen then calls grGammaCorrectionValue(1.3) (gsst.c:1532), so display gamma is 1.3 under both MiniGLs.
- Never combine a grGammaCorrectionValue call with SSTV2_GAMMA. Glide multiplies every request by userGamma/1.3 (init/gamma.c), so the two stack.

B2. Games set the board gamma through the environment.
- Q2, SiN and Kingpin putenv SSTV2_GAMMA and SST_GAMMA from vid_gamma. In Q2, g = 3.6 - 2 x vid_gamma, which is 1.6 at the default.
- HL's hw.dll carries the strings SSTV2_GAMMA=%f, SSTH3_GAMMA=%f and SST_GAMMA=%f, and has a 3dfxgamma cvar.
- All four are linked with a static CRT: they import SetEnvironmentVariableA, and none imports msvcrt. So the value reaches the process environment.
- Glide reads that environment once per load (gamma.c's calledBefore). The value therefore shows only after a renderer restart. When the renderer is loaded once, the putenv lands after Glide has already read the environment.
- Our mingw Glide reads through msvcrt.dll's getenv. Its copy of the environment may be stale if msvcrt.dll stays loaded across the reload, so vid_gamma may never apply on our Glide at all.
- This affects BOTH MiniGLs, since they share the Glide. The fix belongs in the Glide fork (D9).

B3. Dither.
- Parity: never call grDitherMode.
- grSstWinOpen calls grDitherMode(4x4), which becomes 2x2 with no alpha-blend dither subtraction, because SSTH3_ALPHADITHERMODE defaults to 1 (gpci.c:787-797, gglide.c:1556-1591).
- The dither is in the framebuffer, so FX_V2_SHOT sees it. Any dither difference fails the pixel proof.

B4. The video path belongs to Glide. It is identical for both MiniGLs and invisible to FX_V2_SHOT, which reads the back buffer before the CLUT and the filter. It covers:
- CLUT gamma: 33 entries, the 5 MSBs index, the 3 LSBs interpolate, and entries must be monotonic;
- video dither subtraction (fbiInit2 bit 0);
- the RGB-delta output filter (maxRgbDelta): 0x180c18 in our Glide against 0x080408 in 3dfx's Glide, overridable with SSTV2_VIDEO_FILTER_THRESHOLD.

These differ only from the original all-3dfx stack. They need eyes, because there is no analog capture.

Suspected bug in our Glide's sst1InitGammaRGB:
- CLUT entry 32 is written as 0 for any normal gamma. GAMMA_COMP_FLOOR is inverted: it gives 0xFF only for an input of 0, which I checked by compiling the macro on the host.
- All three channels of that entry are also shifted into the RED field.
- If the chip interpolates top values toward entry 32, the top of each channel darkens (for example, 6-bit green 63 is index 31 with fraction 4/8).
- Nobody has reported magenta whites, so it is unproven. Eye test E7 decides it.

B5. Vertex colours.
- GL clamps colours to [0,1] at each vertex; Glide wants floats in 0..255.
- Our Glide is built with GLIDE_PACKED_RGB=1 (Makefile.mingw:109). It clamps values above 255 to 255 and below 0 to 0, then packs with a bias trick that rounds by the caller's x87 rounding mode (fxglide.h RGBA_COMP).
- Rule: send 255 x c, and k/255 must come back as exactly k. Q2's Draw_Fill sends c/255.0, and a truncating cast turns 254.99998 into 254.
- Parity: observe 3dfx for every k. Otherwise use the GL-exact conversion.

B6. Iterated colour and depth wrap instead of saturating.
- Glide never sets fbzColorPath bit 28 (SST_RGBAZ_CLAMP, cvgdefs.h:534; used nowhere in the glide2x sources or headers).
- So an iterator that passes 0xFF (colour) or 0xFFFF (Z) wraps, by the spec's formula.
- Keep vertex values in range, and keep the depth mapping clear of the 0 and 65535 edges, unless 3dfx's own z scale shows otherwise (observe).

B7. Flat shading.
- GL_FLAT is Q2's default; its alias models switch to SMOOTH (gl_mesh.c:755).
- Flat shading uses the provoking vertex's colour. In GL 1.1 that is the last vertex of an independent triangle, vertex i+2 in strips and fans, and the first vertex of a GL_POLYGON.
- Send that colour to all three vertices.

B8. Alpha test: glAlphaFunc maps to grAlphaTestFunction plus an 8-bit reference.
- Q2's GREATER 0.666 is 169.83 on the 8-bit scale.
- Whether that becomes 170 or 169 decides if 4444 alpha level 170 (10 x 17, which mip averaging produces) passes. That is the edge of every Q2 grating.
- Parity: 3dfx's conversion (observe).
- GL-exact (D2): GREATER and LEQUAL use floor(255 x ref); GEQUAL and LESS use ceil(255 x ref); EQUAL and NOTEQUAL only ever match exact values.

B9. Blending (GL 1.1 has add only).
- ZERO, ONE, SRC_ALPHA and ONE_MINUS_SRC_ALPHA map directly.
- So do DST_COLOR and ONE_MINUS_DST_COLOR as source factors, and SRC_COLOR and ONE_MINUS_SRC_COLOR as destination factors. In the spec, A_COLOR means destination colour as a source factor and source colour as a destination factor.
- SRC_ALPHA_SATURATE maps to factor 0xF.
- DST_ALPHA maps to ONE and ONE_MINUS_DST_ALPHA to ZERO, and GL_ALPHA_BITS reports 0. There are no alpha planes while depth buffering (fbzMode bit 18 excludes bit 4), and GL defines destination alpha as 1 when there are none.
- HL's 3Dfx cfgs turn on gl_overbright and gl_spriteblend. Capture HL's blend calls with the GL shim (E2) and confirm the mapping.

B10. Fog.
- Kingpin has a gl_fog cvar, and HL loads the glFog* functions. Q2, Q1 and H2 do not fog.
- GL fog maps to the 64-entry table indexed by 1/W (fogMode), built with guFogGenerateExp, Exp2 or Linear plus grFogTable and grFogColorValue. 3dfx imports all of these.
- Glide always ORs in fog dither and fog zones.
- The table depends on the W scale sent as oow. Match 3dfx's oow scale and its guFog* arguments (observe), and log the table bytes.

C. GEOMETRY
C1. Pixel centres.
- grDrawPoint (gdraw.c 146-205) truncates to pixel (X,Y) and draws a small triangle with its top-left corner at (X+0.5, Y+0.5).
- That triangle covers the pixel only if the hardware samples at the half-integer point. So Glide samples at half-integers, which is GL's convention.
- GL window coordinates therefore go to Glide unchanged, apart from the y flip. Any extra offset is wrong unless 3dfx applies one (observe its 2D vertices).

C2. Y origin.
- 3dfx imports grSstOrigin, so it probably uses a lower-left origin.
- With fbzMode bit 17 set, the chip flips y using the swap value in fbiInit3. Our init writes that value as height - 1 (init/video.c:322).
- The text cannot settle whether GL row 0 lands on the bottom scanline, or whether the clip flip is H - y or H - 1 - y.
- Prove it with one-row scissors and 1-pixel quads at y = 0 and y = H - 1, against 3dfx.

C3. The clip rectangle is the scissor intersected with the viewport.
- clipLeftRight and clipLowYHighY include left/low and exclude right/high.
- They are always top-origin. The spec's "Important Note" says that with a bottom origin you set them to "the number of scan lines ... minus the desired Y".
- Our grClipWindow clamps to the screen and writes min/max without a flip (gglide.c:1079), so the MiniGL must do the flip.
- Where errors would show: Q2 at reduced view sizes, the menu player model (RDF_NOWORLDMODEL uses scissor plus clear), and HUD edges.

C4. Clipping and coordinate range.
- x and y are 12.4 fixed point, about ±2048 pixels. Anything outside wraps into garbage. Nothing at w <= 0 may reach Glide.
- Clip geometrically:
  - at the near plane, always;
  - at the far plane, because Z would wrap (B6);
  - at a guard band inside ±2048.
- Leave the screen edges to the clip rectangle: it is pixel-exact, free, and GL-ideal, because each triangle keeps its own gradients.
- Every extra clip vertex perturbs gradients, so parity needs 3dfx's clip planes. Observe which triangles it splits.
- Never reorder draws. With blending, equal-depth LEQUAL ties and the ztrick, draw order is visible on screen.

C5. Vertex snap and transform arithmetic.
- Snap x and y to 1/16 pixel, independent of the game's x87 precision and rounding control. Quake engines change the control word, and Glide's own guclip.c trick (add and subtract 2^19) only works in single precision.
- Parity needs 3dfx's vertex values. Observe whether it snaps, and how.
- Pixel-exact parity needs vertex floats that are essentially bit-identical.
  - My estimate: with one ulp of difference, about 0.05-0.1% of coordinates round to a different 1/16 at 640x480.
  - That moves edges and gradients in a few triangles every frame.
- So derive 3dfx's transform order and precision black-box: feed the probe known matrices and vertices, read the Glide floats out, and compare them with candidate formulas.
- Re-check every speed trick in the transform with the call-log diff.

C6. Depth.
- Use the Z-buffer if 3dfx does (observe grDepthBufferMode). A W-buffer cannot honour glDepthRange, which these all need:
  - Q2's weapon hack, glDepthRange(min, min + 0.3 x range) (gl_mesh.c:714);
  - gl_ztrick: 0 in Q2; 1 in GLQuake, Hexen II and HL's 3Dfx cfgs. It alternates frames between [0, 0.49999] LEQUAL and [1, 0.5] GEQUAL, with no depth clear;
  - GLQuake's r_mirroralpha.
- ooz is 65535 x zw, or the inverse with inverted compare functions. The scale, offset, rounding and inversion must all match 3dfx (observe). The two ztrick halves meet at 32767.8 and 32767.5 in 16 bits.
- glClearDepth maps the same way. Q2 uses near 4, far 4096.

C7. glPolygonOffset maps to grDepthBiasLevel.
- grDepthBiasLevel is a constant 16-bit bias with no slope term. Glide keeps ENZBIAS on, at 0.
- HL's 3Dfx cfgs set gl_polyoffset 4 for decals.
- Map the sign and size as 3dfx does (observe pairs in the probe). The wrong sign hides decals; too large a bias shows them through walls.

C8. Culling.
- Use hardware grCullMode or software culling, whichever 3dfx uses (observe).
- A software area test with a different sign or epsilon drops or adds slivers.
- A lower-left origin flips the winding.

C9. The 2D/HUD path.
- glOrtho(0, w, h, 0), with quads at integer coordinates.
- Q2's scrap sub-rectangles are inset by 0.01 texel. conchars use NEAREST; Draw_StretchRaw uses LINEAR.
- With C1 and A6 exact, a 1:1 pic is an exact copy under both filters.
- If 3dfx blurs or shifts it, parity copies that, and D6 is the fix.

C10. Particles.
- Without point parameters, Q2 draws textured GL_TRIANGLES:
  - an 8x8 dot texture, texcoords 0.0625/1.0625 with REPEAT;
  - MODULATE, blend SRC_ALPHA/ONE_MINUS_SRC_ALPHA;
  - depth mask off, colour from glColor4ubv.
- Never advertise GL_EXT_point_parameters, or Q2 switches to GL_POINTS.

C11. glReadPixels (F11 is bound to screenshot in the staged Q2 autoexec).
- Read the buffer 3dfx reads: observe the grLfbLock / grLfbReadRegion arguments. GL's default for double buffering is BACK.
- Convert 565 to 888 by MSB replication, so 31 becomes 255.
- Post-processing differs by build:
  - 332ee07b has QGL_GRAB_GAMMA, which is opt-in;
  - 1.45, 1.48 and 226 have QGL_GRAB_NO_GAMMA, NO_SUBDITHER, NO_FILTER and NO_PROCESS, which are opt-out. So by default those builds bake gamma, dither subtraction and the filter into screenshots.
- Match each build's behaviour (observe on a known framebuffer).

C12. Identity strings are correctness, not cosmetics.
- Values to report:
  - GL_VENDOR "3Dfx Interactive Inc."; GL_VERSION "1.1";
  - GL_RENDERER per replaced build: "3Dfx Interactive Voodoo(tm)" for 332ee07b, "...Voodoo^2(tm)" for 1.45, 1.48 and 226;
  - GL_EXTENSIONS byte-exact, including the trailing space. Under 332ee07b, Q2 logged "3DFX_set_global_palette WGL_EXT_swap_control GL_EXT_paletted_texture GL_EXT_shared_texture_palette GL_SGIS_multitexture ". Capture each build's string.
- Why:
  - point parameters switch Q2's particles to GL_POINTS, and compiled vertex arrays change Q2's path;
  - dropping GL_EXT_shared_texture_palette moves GLQuake into its 8-bit upload path, because its test is inverted;
  - GLQuake and Hexen II cap textures at 256 when the renderer says "3dfx";
  - GLQuake's texture gamma is 1.0 when the renderer has "Voodoo" or the vendor has "3Dfx", and 0.7 otherwise (brighter textures);
  - Q2 lowercases the renderer and looks for "voodoo" and "rush" to choose its gamma path;
  - HL picks hw/3DfxVoodoo1.cfg or 3DfxVoodoo2.cfg from "Voodoo(tm)" or "Voodoo^2" (inferred from hw.dll's strings).
- So: one binary with a per-title personality, holding the strings, the grab defaults, and any mapping the probes show differs between builds.

D. WHERE WE CAN BEAT 3DFX AT NO SPEED COST
Each item is an option, off by default (parity). It is turned on only after its fps on .243 and its shots are recorded.
- D1. texround for 565, 4444 and 1555. This is the biggest sure gain.
  - PSNR: 31.85 -> 34.35 dB for 4-bit channels, 37.92 -> 40.52 for 5-bit, 44.15 -> 46.30 for 6-bit.
  - Worst error drops from 15/7/3 to 8/4/2, and truncation's value-dependent bias is gone.
  - These figures are from V5 lane 0.1.105, measured on the host and not yet run on silicon.
  - GLQuake gains on every texture, Q2 on lightmaps and alpha textures, Hexen II on alpha textures. Not for HL while gl_dither is 1.
  - The cost is at upload only: three 256-byte tables, which fit the P54C's 8 KB data cache. Measure Q2's dynamic-lightmap path, the one upload that happens every frame.
- D2. GL-exact alpha reference per compare function (B8). Free; it matters only if 3dfx rounds differently.
- D3. GL-exact colour conversion and clamping (B5). Free; it matters only if 3dfx truncates.
- D4. LOD dither with a -0.25 or -0.5 bias (A7, A8).
  - The spec says dithered mipmapping with bilinear filtering is "almost indistinguishable from full trilinear". It costs no CPU.
  - Glide's comment warns of a performance hit, which would be on the TMU side. .243 is CPU-bound (3dfx MiniGL 33.8%, ref_gl 32.2%, Glide 17.1% of the frame), so it is likely free. Measure it.
  - It needs the ditex.c fix first.
- D5. GL-correct nearest-level selection, with a +0.5 bias if the TMU floors lambda. Less shimmer but slightly softer, so it stays an option: it changes the familiar look.
- D6. Exact 2D pixel and texel centres (C1, C9). Free; it matters only if 3dfx blurs or shifts HUD pics.
- D7. glReadPixels with MSB replication, so white reads as 255 (C11). Free.
- D8. 8-bit alpha where 16 bits allow it: AI88 for LUMINANCE_ALPHA, AP88 for paletted sources with alpha. Same TMU bandwidth as 4444, plus a palette lookup at upload. An option.
- D9. Changes in our Glide fork that lift BOTH MiniGLs (not MiniGL code):
  - read the environment with GetEnvironmentVariableA in myGetenv (init/parse.c), so vid_gamma and 3dfxgamma apply after a restart, as on the original stack;
  - fix CLUT entry 32 if E7 confirms the bug;
  - try 4x4 dither with subtraction (SSTH3_ALPHADITHERMODE=3) and the 0x080408 filter threshold, judged by eye only.

Not candidates:
- trilinear: two passes on one TMU, and split TMUs collide with SGIS;
- a W-buffer: it breaks the glDepthRange tricks;
- edge AA: grAADraw* costs CPU;
- any extension 3dfx lacks.

E. PROOF PLAN
E1. Two levels, in this order: first the Glide call stream (exact, cheap, deterministic in the VM), then pixels on .243.

E2. Instruments. All are our own code and observe only API boundaries; nothing reads or disassembles 3dfx code. There is a precedent: V2FANSTAT already counts 3dfx MiniGL's call patterns at the Glide boundary.
- (a) FX_V2_CALLS in our Glide fork. It logs:
  - every gr*/gu* call with its arguments;
  - full GrVertex floats as hex;
  - the format, LOD, aspect, address and md5 (with an optional dump) of every texel, palette and fog-table download.
  It numbers frames the same way FX_V2_SHOT counts swaps, and has a frame filter to keep runs cheap. A call-log run is not a timing run.
- (b) An optional GL-side pass-through shim that logs each title's GL calls, i.e. its input to the MiniGL. Probes can then replay exact inputs, and HL, SiN and Kingpin usage becomes known without their sources.
- (c) mglprobe.exe, our own GL 1.1 program. It loads any MiniGL by name, runs fixed cases, and logs both sides. The cases are the open questions:
  - format choice and conversion per internal format: 256-step ramps per channel, plus every 16-bit code;
  - per-texture palettes; incomplete chains; textures over 256 or over 8:1;
  - texcoord scale, offsets and clamp bits;
  - alpha reference for each function and value;
  - colour conversion for every k, as floats and bytes, including out-of-range values;
  - vertex snap and transform arithmetic, using known matrices;
  - clip planes and the guard band; the origin and scissor edge rows;
  - depth mode, ooz scale, inversion and clear value;
  - polygon offset pairs;
  - fog modes, to their guFog* arguments and table bytes;
  - texenv by base format, to the combine arguments and TMU assignment;
  - blend factors; culling;
  - mip-level boundaries with colour-coded levels, which reveals the TMU's lambda rule;
  - glReadPixels on a known framebuffer.
  Run the probe against all four 3dfx builds. The result is our own mapping table for each build, and the implementation is written to it.

E3. The iteration loop.
1. In the 86Box VM (W98BUILD, agent at 127.0.0.1:19930), run the probe and Q2 demo1 under 3dfx's MiniGL and under ours.
2. Diff the FX_V2_CALLS logs, normalising addresses and handles. Texture placement may differ; the texel content behind every draw may not.
3. Compare the logs as a sequence of (state, triangle with its three vertices), not call by call, because a faster MiniGL may batch into fans or strips.
4. Then diff the VM pixels. Packet forms matter here:
   - on .243 they do not change pixels (frames 150-800 of the continuation builds matched pixel for pixel);
   - 86Box can differ by 1 LSB on y ties for some packet forms (the _tc builds), so judge those differences on .243.
5. Then move to .243.

E4. The pixel proof on .243, which is the arbiter.
- Capture FX_V2_SHOT at swaps 150, 350, 550 and 750, plus every 50th swap of demo1. The 332ee07b cells already exist in results/20261221-171252_shot_q2/.
- The noise mask is the set of pixels that differ between two runs of 3dfx's own MiniGL. Known sources: the cursor blink at swap 150 and random blood particles at 800.
- Pass means 0 differing pixels outside the mask, in every shot of every title.
- Report the differing-pixel count and the maximum per-channel delta for each shot.
- A residue on edges whose vertex floats differ by ulps is a failure to fix (match the arithmetic, C5), not noise. Accepting any residue must be a recorded decision.

E5. Titles. Test each against the MiniGL its own tree ships; md5 the tree's copy.
- Quake2Win9x and Quake2Complete: 332ee07b.
- SiN: 226edb25. Its shot run produced no frames, so fix that first.
- Kingpin: 4cfb7da7. Exercises fog.
- HL and CS: d3d7c67f. Exercises decals, ztrick, overbright and per-texture palettes.
- GLQuake and Hexen II: 332ee07b, via VOODOO\OPENGL32.DLL. Exercises ztrick, L8 lightmaps, SGIS GL_BLEND and 3DFX_set_global_palette.

Use timedemos where they exist: Q2 demo1 (3.20, sound off), GLQuake demos 1-3, an HL demo. Otherwise use a fixed map, view and swap number. Run at 640x480 with the staged configs.

E6. Host unit tests. They are compiled from the MiniGL's own code, and each asserts both the parity value and the GL/quality value.
- Conversion tables for every format and every input. Parity equals the observed 3dfx table. texround is the nearest code under replication, with ties going low, gated on PSNR and worst-case error.
- The 1/16 snap under all four x87 rounding modes and all three precision modes.
- Scissor/viewport to clip window: both origins; edges at 0, 1, H-1 and H; empty rectangles.
- Ortho/viewport to window coordinates of pixel corners; texel centres for 1:1 pics.
- Depth range to ooz for [0,1], the ztrick pair and the weapon hack; nothing below 0 or above 65535 (B6).
- Alpha reference per function; the k/255 round trip for every k; out-of-range clamping.
- LOD-bias encoding: floor for negative values. This test belongs in the Glide fork, with the ditex.c fix.
- Allocator: the 2 MB rule, 8-byte alignment, and the eviction invariants (no bound texture overwritten; respecify invalidates both TMUs).
- Tiling past 8:1 is equivalent under REPEAT and CLAMP.
- The texenv/blend to Glide-argument table, taken from the probe.
- Identity strings byte-exact for each personality.
- Near-plane and guard-band clipping: every emitted vertex inside 12.4, none at w <= 0.

E7. Eye tests at .243. No capture can replace them; they need the user's eyes.
- Full-screen bars of green 56-63 and red/blue 28-31, on our Glide against a build with CLUT entry 32 fixed.
- Filter threshold 0x180c18 against 0x080408.
- Dither 2x2 against 4x4 with subtraction.
- The look of D4 and D5.

E8. Shot, call-log and profile runs are never timings. fps comes from separate clean runs (sound off, three runs), reported beside each option.

F. WHAT I READ
- The Voodoo 2 spec r1.16 (bitsavers Voodoo2_Spec_r1.16_199912.pdf, through pdftotext):
  - the feature list and matrix, texture formats, and the dithering/gamma overview;
  - vertex and S/T formats (5.3), fbzColorPath (5.17), fogMode (5.18), alphaMode (5.19), fbzMode (5.20), clip (5.22), maxRgbDelta (5.48);
  - fbiInit2 and fbiInit3, clutData (5.67), textureMode (5.86), tLOD (5.87), and 12.4-12.5.
- Our Glide fork (GPL, ours), from the read-only export:
  - gtex.c, ditex.c, gtexdl.c, digutex.c, gglide.c, gdraw.c, guclip.c, gsst.c, gpci.c, distate.c, glfb.c;
  - fxglide.h, glide.h, cvgdefs.h, Makefile.mingw;
  - init/gamma.c, init/parse.c, init/video.c, init/sli.c.
- id's GPL sources, only to learn which GL calls and states the games make; no code copied:
  - Q2 ref_gl: gl_rmisc, gl_rmain, gl_image, gl_draw, gl_rsurf, gl_mesh, gl_light;
  - WinQuake GL: gl_draw, gl_vidnt, gl_rsurf, gl_rmain;
  - H2W: gl_draw, gl_vidnt, and the lightmap code.
- Staged titles on the share, read-only:
  - import tables (objdump -p) of Quake2Win9x ref_gl.dll and quake2.exe, HL hw.dll, and the Kingpin and SiN ref_gl.dll;
  - strings of HL hw.dll and of the Kingpin and SiN ref_gl.dll;
  - HL's valve/hw/3Dfx.cfg, 3DfxVoodoo1.cfg and 3DfxVoodoo2.cfg;
  - the staged autoexecs of Q2, SiN, Quake1 and Hexen II;
  - the md5 of HL's two 3dfxgl.dll copies (d3d7c67f).
- Lane material:
  - voodoo-cleanroom/voodoo2/README.md;
  - the results folders (vm-fanstat, shot_q2, the batch logs);
  - the research/2026-12-19 notes;
  - voodoo-cleanroom/CHANGELOG.md (the 0.1.105 texround entry).
- The OpenGL 1.1 rules used here come from my knowledge of the spec, not a re-read this session: the texenv table, alpha test, provoking vertex, mip-level rule, colour clamp, destination alpha without planes, and GL_CLAMP. Check each against the 1.1 text when implementing.
- 3dfx's MiniGL is known here only from:
  - its import, export and string tables and version resources;
  - Q2's console log under it;
  - the lane's measurements;
  - Valve's config text.
- I opened no 3dfx OpenGL/MiniGL source (nothing under retro-3dfx "3dfx Driver Code") and disassembled nothing.
- I contacted no fleet machine or VM, edited or committed nothing in any repository, and killed no process. My only writes are the spec copy and one macro test under /tmp/claude-1000/s/853737761776/scratchpad/minigl/quality/.

G. PATHS
- Glide fork export: /home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/build/v2fork-7ab0eb368d6d/glide2x/cvg/ (glide/src/gglide.c, gtex.c, ditex.c, gdraw.c, guclip.c, gsst.c, gpci.c, fxglide.h; incsrc/cvgdefs.h; init/gamma.c, init/parse.c, init/video.c)
- Spec text: /tmp/claude-1000/s/853737761776/scratchpad/minigl/quality/spec/v2spec.txt (the pdf is beside it)
- CLUT macro check: /tmp/claude-1000/s/853737761776/scratchpad/minigl/quality/t/gcf.c
- Lane README: /home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/voodoo2/README.md
- 332ee07b shot cells: /home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/voodoo2/results/20261221-171252_shot_q2/
- Q2 console log under 3dfx's MiniGL: /home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/voodoo2/results/20261220-101536_vm-fanstat-patterns/qconsole.log
- texround: /home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/CHANGELOG.md (0.1.105)
- HL 3Dfx configs: /mnt/retro-share/Files/Games-Library/HalfLife1/valve/hw/3Dfx.cfg (also 3DfxVoodoo1.cfg and 3DfxVoodoo2.cfg)
- Comparison MiniGLs (never commit, never copy from): /home/voidsstr/development/retro-agent/.claude/worktrees/q2once/voodoo-cleanroom/voodoo2/out/minigl/
