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
**    count reaches exactly zero: from an odd max_s (4 bytes for max_s = 1)
**    they never do, and the copy runs on through the command FIFO until
**    something faults.
**
** The rule: an ODD max_s of a 4-bit level goes to the Default proc of column
** 1, _grTexDownload_Default_4_8 - a C routine in the C, 3DNow!, MMX and SSE2
** tables alike, one dword a row at base + 4*t: for max_s = 1 the same packets
** the C build's _grTexDownload_Default_4_WideS sent. Level widths are powers of
** two (_grMipMapHostWHCmp4Bit, _grMipMapHostWHDXT), so the only odd max_s that
** occurs is 1; a larger odd one would get one dword a row - short, but never
** an endless FIFO write.
**
** It stays a COLUMN of the dispatch table rather than a direct call to
** _grTexDownload_Default_4_WideS on purpose: while the context is lost
** (fifo.c, gsst.c) texDownloadProcs is the null table, whose column 1 is
** _grTexDownload_null - a direct call would write into the FIFO of a lost
** context.
**
** An even max_s keeps its column, and every 8/16/32-bit row keeps its column,
** so the uncompressed partial rows our MesaFX ICD sends (fxtexman.c
** fxTMReloadSubRect; it never sends a compressed level this way) run exactly
** what they ran before (tests/native/test_h5_partialrow_4bit.c, exhaustive).
** (_grTexDownload_SSE2_128, four dwords a step, loops on max_s = 2 and on
** about half the uncompressed rows too: there is no SSE2 build - USE_SSE2
** needs this function's column choice reworked first.)
*/
#ifndef H5PARTIALROW_H
#define H5PARTIALROW_H

static __inline unsigned long
h5PartialRowWidthSel(unsigned long formatSel, unsigned long widthSel,
                     unsigned long max_s)
{
  if (formatSel == 0 && widthSel > 1 && (max_s & 1))
    return 1;
  return widthSel;
}

/*
** [retro3dfx PARTIALROW-32BIT] H9 (voodoo-cleanroom README 16.1): which
** download routine a 32-bit partial row of two dwords uses.
**
** For an uncompressed level grTexDownloadMipMapLevelPartialRowExt aligns
** min_s down to 64 bits (an even texel at 32 bpp), rounds a width above one
** texel up to an even count, and still picks the column as width >> 1. A
** 32-bit row that is two texels wide after the alignment - two texels at an
** even s, or ONE texel at an odd s (aligned down to s - 1) - therefore went
** to column 1, and column 1 of the 32-bit row is _grTexDownload_Default_32_1
** in every table (C, 3DNow!, MMX, SSE2): ONE dword a row. The second texel
** was never sent - for an odd-s single texel, the very texel the caller
** changed - and stayed stale in texture memory. Our MesaFX ICD sends every
** sub-rectangle narrower than its level this way, a row a call (fxtexman.c
** fxTMReloadSubRect): Quake II's dynamic lightmaps at 32 bpp.
**
** The rule: a 32-bit row of two dwords goes to column 2, the routine the
** whole-level download (grTexDownloadMipmapLevelPartial: widthSel = width at
** 32 bpp) sends a level two texels wide with - _grTexDownload_Default_32_WideS
** in the C table, _grTexDownload_3DNow_MMX or _grTexDownload_MMX in the asm
** build's (two dwords a step, so one step): ONE packet-5 of two dwords at the
** address column 1 used. Still a column of the table, so a lost context gets
** the null table's routine. Every other row keeps its column: one dword (an
** even-s single texel) stays in column 1, four or more dwords were already in
** columns 2..4, and 8/16-bit and compressed rows (formatSel != 3) are not
** touched. A 32-bit row is never an odd count above one: the width is rounded
** up to even and only clamped to an even distance from an even min_s
** (tests/native/test_h5_partialrow_32bit.c, exhaustive).
*/
static __inline unsigned long
h5PartialRow32WidthSel(unsigned long formatSel, unsigned long widthSel,
                       unsigned long max_s)
{
  if (formatSel == 3 && max_s == 2)
    return 2;
  return widthSel;
}

#endif /* H5PARTIALROW_H */
