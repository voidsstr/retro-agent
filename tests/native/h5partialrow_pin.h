/*
** h5partialrow.h - [retro3dfx PARTIALROW-4BIT] which download routine a
** partial-row texture download of a 4-bit (FXT1, DXT1) level uses.
**
** Pure C with no Glide types, so the retro-agent repo's
** tests/native/test_h5_partialrow_4bit.c compiles THIS file.
**
** grTexDownloadMipMapLevelPartialRowExt (gtexdl.c) picks the routine as
** texDownloadProcs[formatSel][widthSel] with widthSel = width >> 1 for every
** format. For the 4-bit compressed formats `width` is the whole level's
** width and max_s = width >> 3, clamped to 1, so the smallest levels (width 4
** for DXT1, width 8 for FXT1 and DXT1) reach columns 2..4 with max_s = 1:
**  - C build (glide3x_h5.dll): column 2..4 is _grTexDownload_Default_4_WideS,
**    which loops s < max_s and sends one dword a row - bounded;
**  - asm build (USE_X86, glide3x_h5_x86.dll): column 2..4 is
**    _grTexDownload_3DNow_MMX (an Athlon) or _grTexDownload_MMX (a Pentium
**    III), xtexdl.asm. Both copy TWO dwords a step and stop when the byte
**    count reaches exactly zero: from max_s * 4 = 4 bytes it never does, and
**    the copy runs on through the command FIFO until something faults.
**    (_grTexDownload_SSE2_128, four dwords a step, would do the same with
**    max_s = 2 - there is no SSE2 build, but the rule below covers it too.)
**
** The full-level download (gtexdl.c, grTexDownloadMipMapLevelPartial)
** already chooses widthSel = width >> 3 - the dword count - for these
** formats. Here the column is capped at max_s, AFTER its clamp to 1: max_s 1
** goes to column 1, _grTexDownload_Default_4_8 in every table, one dword a
** row at the address the C build's WideS wrote - the same bytes (column 0,
** the full-level choice for a 4-wide DXT1 level, would send a whole 4x4
** block instead). max_s 2 and 4 go to columns 2 and 4, which hold the same
** routine as before in the C, 3DNow! and MMX tables (and an even-sized one
** in the SSE2 table). Every other format keeps its column unchanged,
** so the 8/16/32-bit partial rows our MesaFX ICD sends (fxtexman.c
** fxTMReloadSubRect; it never sends a compressed level this way) run exactly
** what they ran before.
*/
#ifndef H5PARTIALROW_H
#define H5PARTIALROW_H

static __inline unsigned long
h5PartialRowWidthSel(unsigned long formatSel, unsigned long widthSel,
                     unsigned long max_s)
{
  if (formatSel == 0 && widthSel > max_s)
    return max_s;
  return widthSel;
}

#endif /* H5PARTIALROW_H */
