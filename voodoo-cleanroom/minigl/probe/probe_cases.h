/* SPDX-License-Identifier: MIT */
/*
 * probe_cases.h - mglprobe's case table. Part of mglx (voodoo-cleanroom/minigl), MIT licence.
 *
 * One row per case, run in this order:
 *   C(id, questions, topics, risky, title)
 *   id         a C identifier; the case function is case_<id> in mglprobe.c
 *   questions  the plan's open questions it answers (v2-minigl-plan.md section 8.2), "none" if none
 *   topics     the plan's WP2 list items it covers (README.md maps each item to its topic)
 *   risky      1: may crash or wedge a MiniGL; runs only with -risky or when named by -only
 *   title      what the case does
 * Every results file starts with one casedef line per row, so a run describes itself.
 * tests/python/test_minigl_probe.py checks that the rows cover every question and every
 * item of the plan's WP2 row. Keep each row on one line.
 *
 * readbuf comes before every case that reads pixels back: it decides the read mode.
 */
#ifndef MGLPROBE_CASES_H
#define MGLPROBE_CASES_H

#define PROBE_CASES(C) \
  C(ident, "none", "strings,defaults", 0, "identity strings, limits and the default state") \
  C(procaddr, "Q22", "procaddr", 0, "the names wglGetProcAddress answers, against the export table") \
  C(readbuf, "Q17", "readpixels,readbuf", 0, "which buffer glReadPixels reads before and after a swap; sets the read mode") \
  C(readconv, "Q17", "readpixels,read-format,read-stride", 0, "565 to 888 expansion of glReadPixels, other formats, pack alignment") \
  C(readknown, "Q17", "readpixels,readpixels-known", 0, "glReadPixels on a frame of exactly known pixels") \
  C(origin, "Q2", "origin", 0, "1-pixel rows and pixels at y=0 and y=H-1 in both 2D conventions, viewport offsets") \
  C(scissor, "Q2", "scissor", 0, "one-row and one-column scissors, empty and off-window scissors") \
  C(cull, "Q3", "cull", 0, "culling per glCullFace, glFrontFace and projection convention") \
  C(fancull, "Q21,Q13", "fan-cull,provoking", 0, "cull sign and flat colour of fans, strips, polygons, quads and quad strips") \
  C(triorder, "Q13", "triangulation", 0, "triangulation order of quads, quad strips and polygons, smooth-shaded") \
  C(xform, "Q12", "xform", 0, "matrix operations with known inputs, read back with glGetFloatv, and points through them") \
  C(snap, "Q12", "snap", 0, "edges at sixteenth-pixel offsets: pixel centres and vertex snap") \
  C(clip, "Q13", "clip-near,clip-far,clip-sides,guard-band,polyblend", 0, "near, far and side planes, R_PolyBlend's quad, the guard band") \
  C(depth, "Q1", "depth-mode,depth-scale,depth-invert,depth-clear", 0, "depth resolution, ortho depth, the clear value, depth ranges and inversion") \
  C(clear, "Q23", "clear-forms", 0, "each clear form with the depth test on and off, then a known draw") \
  C(depthoff, "Q24", "depth-off", 0, "a quad with the depth test off, then a test-on quad behind it") \
  C(polyoffset, "none", "poly-offset", 0, "polygon-offset pairs, flat and sloped") \
  C(texenv, "Q8", "texenv,tmu", 0, "texenv mode by base format, and SGIS two-unit combinations") \
  C(texunit_off, "Q8", "tex-unit-off,tmu", 0, "GL_TEXTURE_2D off on unit 0 and on unit 1") \
  C(fmt_ramp, "Q9", "fmt-ramp", 0, "0-255 ramps per channel through every internal format") \
  C(fmt_codes, "Q9", "fmt-codes", 0, "every 16-bit texel code of 565, 4444 and 1555") \
  C(pal_tex, "Q9", "palette", 0, "shared and per-texture palettes, gl3DfxSetPaletteEXT, a palette change between draws, a 2x2 level packed tightly") \
  C(mip_incomplete, "Q9", "mip-incomplete", 0, "incomplete mipmap chains") \
  C(mip_levels, "Q9", "mip-levels", 0, "colour-coded mip levels at the selection boundaries") \
  C(texcoord, "Q12", "texcoord-scale,texcoord-offset,texcoord-clamp", 0, "texture-coordinate scale per aspect, half-texel offsets, repeat and clamp") \
  C(tex_big, "Q18", "tex-big,tex-aspect", 1, "textures over 256 texels and over 8:1") \
  C(texorder, "Q19", "tex-overwrite", 0, "a texture overwritten between two draws: after a large draw, on unit 1, respecified") \
  C(alpharef, "Q10", "alpha-ref", 0, "the alpha test per compare function and reference value, three texture formats") \
  C(color, "Q11", "color-k,color-range", 0, "colour conversion for every k, as floats and as bytes, out of range included") \
  C(dither, "Q11", "dither", 0, "GL_DITHER on and off") \
  C(blend, "none", "blend", 0, "every source and destination blend factor") \
  C(fog, "none", "fog", 0, "fog modes with their start, end, density and colour")

#endif /* MGLPROBE_CASES_H */
