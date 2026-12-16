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

#endif /* H5PARTIALROW_H */
